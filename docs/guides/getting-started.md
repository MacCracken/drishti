# Getting started with drishti

## Build

```sh
cyrius deps        # resolve stdlib deps into lib/
make build         # programs/smoke.cyr, a consumer of dist/drishti.cyr: every family answers
make test          # every tests/*.tcyr suite
make fuzz          # every tests/*.fcyr mutation harness
make test-h264     # one codec by itself, both kinds: -core -av1 -h264 -h265 -vp8 -vp9
make dist          # regenerate dist/drishti.cyr
make dist-check    # dist/drishti.cyr is current with src/ and whole (writes nothing)
```

## Consuming drishti

Consumers pull the single-file bundle from a tag:

```toml
[deps.drishti]
git = "https://github.com/MacCracken/drishti.git"
tag = "0.11.10"   # track the latest release tag
modules = ["dist/drishti.cyr"]
```

`cyrius deps` then writes `lib/drishti.cyr`, for the program to include, and with it the standard library modules the
bundle needs (`dist/drishti.deps` names them: `alloc`, `freelist`, `string`); your own `[deps].stdlib` lists what your
program uses besides. The bundle carries all four families. It needs cyrius 6.7.19 or newer: drishti calls the
allocation scopes that release added (since 0.9.6), and an older compiler refuses it for an undefined `alloc_pop`.
6.7.23 or newer is better: an older one warns that it ignores some ninety `#inline` marks, and what it builds decodes the
same pictures in more instructions (2% to 9% more with 6.7.22, about 60% to 70% with 6.7.19).

**[`docs/api.md`](../api.md) is the contract**: the calls that decode and encode AV1, H.264, VP8 and VP9, and decode H.265, each
with its loop, the frames and errors they give, and how long what they return is valid. Call `alloc_init()` once before any of them. What
follows here is a few small jobs around those loops. Every block of Cyrius below, and every one of api.md, is compiled
and run by `tests/docs.tcyr`, which reads it out of the page: change both together.

## Walkthrough: what an IVF file holds

IVF is the test-bench container for AV1 and VP8/VP9 streams (fourccs `AV01`, `VP80`, `VP90`):

```cyrius
# The codec of an IVF file (DR_FOURCC_AV01, _VP80, _VP90 or any other), its picture size, and its frames, counted: the
# header's own count is advisory. 0, with a DR_ERR_* code at out_err, for a file that lies or is cut short.
fn ivf_info(buf, len, out_w, out_h, out_frames, out_err): i64 {
    var r = dr_ivf_reader_init(buf, len, out_err);              # the 32-byte DKIF header
    if (r == 0) { return 0; }
    var hdr = dr_ivf_reader_hdr(r);
    store64(out_w, dr_ivf_hdr_width(hdr));
    store64(out_h, dr_ivf_hdr_height(hdr));
    var frames = 0; var payload = 0; var size = 0; var pts = 0;
    var rc = dr_ivf_next_frame(r, &payload, &size, &pts);       # a 12-byte header, then size bytes at payload
    while (rc == DR_OK) {
        frames = frames + 1;
        rc = dr_ivf_next_frame(r, &payload, &size, &pts);
    }
    if (rc != DR_IVF_END) { store64(out_err, rc); return 0; }
    store64(out_frames, frames);
    return dr_ivf_hdr_fourcc(hdr);
}
```

## Walkthrough: the size an H.264 stream shows

Annex B in, cropped display size out: the classic "what resolution is this stream" question.

```cyrius
# 1, with the display size of an Annex B stream's first SPS, or 0 with a DR_ERR_* or H264_ERR_* code at out_err.
fn stream_size(buf, len, out_w, out_h, out_err): i64 {
    var scan = dr_annexb_init(buf, len);                        # the NAL units, between 3- and 4-byte start codes
    if (scan == 0) { store64(out_err, DR_ERR_OOM); return 0; }
    var nal = 0; var nal_len = 0; var ref_idc = 0; var type = 0;
    var rc = dr_annexb_next(scan, &nal, &nal_len);
    while (rc == DR_OK) {
        if (nal_len == 0) { rc = dr_annexb_next(scan, &nal, &nal_len); continue; }   # two start codes, no unit between
        rc = h264_nal_hdr_parse(nal, nal_len, &ref_idc, &type);
        if ((rc == DR_OK) && (type == H264_NAL_SPS)) {
            # nal[0] is the NAL unit's header byte: the SPS begins after it (7.3.1), and its emulation prevention
            # bytes come out before it is read. Left in, that byte gives some streams a wrong size and no error.
            var rbsp = 0; var rbsp_len = 0;
            rc = dr_rbsp_extract(nal + 1, nal_len - 1, &rbsp, &rbsp_len);
            if (rc != DR_OK) { store64(out_err, rc); return 0; }
            var sps = h264_sps_parse(rbsp, rbsp_len, out_err);
            if (sps == 0) { return 0; }
            store64(out_w, h264_sps_width(sps));                # cropped
            store64(out_h, h264_sps_height(sps));
            return 1;
        }
        if (rc == DR_OK) { rc = dr_annexb_next(scan, &nal, &nal_len); }
    }
    if (rc == DR_ANNEXB_END) { rc = H264_ERR_MISSING_PS; }       # no SPS in it
    store64(out_err, rc);
    return 0;
}
```

## Walkthrough: H.264 that arrives in pieces

`h264_decoder_push_annexb` takes whole NAL units, and a piece from a network ends anywhere. Nothing marks a unit's end but
the next one's start code: so push up to the last start code there is, and keep the rest for when more has come.

```cyrius
# Decode what buf[0..have) holds of an Annex B stream, `last` 1 when nothing follows. Returns the bytes used: move
# the others to the front and read on behind them. h264_decoder_err(dec) says whether the stream stopped.
fn feed(dec, buf, have, last): i64 {
    var end = have;
    if (last == 0) {
        end = have - 3;                                         # the last 00 00 01: the unit after it may go on
        while ((end > 0) && (starts(buf, end) == 0)) { end = end - 1; }
        var z = end;                                            # of several with nothing between them the first
        while ((z > 0) && ((load8(buf + z - 1) == 0) || (starts(buf, z - 3) != 0))) {
            z = z - 1;
            if (load8(buf + z) == 1) { end = z - 2; }
        }
    }
    var at = 0; var used = 0; var rc = DR_OK;
    while ((rc == DR_OK) && (at < end)) {
        rc = h264_decoder_push_annexb(dec, buf + at, end - at, &used);
        at = at + used;                                         # it stops where a picture is ready: take it, go on
        take(dec);
    }
    if (last) { h264_decoder_flush(dec); take(dec); }           # the pictures still waiting
    return at;
}
fn take(dec): i64 {
    var pic = h264_decoder_output(dec);
    while (pic != 0) { consume(pic); pic = h264_decoder_output(dec); }
    return 0;
}
fn starts(buf, at): i64 {
    return (at >= 0) && (load8(buf + at) == 0) && (load8(buf + at + 1) == 0) && (load8(buf + at + 2) == 1);
}
```

## The size other streams declare

The other families answer the same question with a parser each, given the unit and not the file: AV1 `av1_seq_parse` over
a sequence header OBU's payload (`av1_obu_iter_init` and `av1_obu_next` walk the OBUs; `av1_seq_width` and `_height` are
the largest frame the sequence allows), H.265 `h265_sps_parse` (`dr_annexb_init` and `dr_annexb_next` find the units,
`h265_nal_hdr_parse` gives their types, `H265_NAL_SPS_NUT` this one's, and the header is two bytes: `dr_rbsp_extract(nal + 2, ...)`), VP8 `vp8_parse_frame_hdr` and VP9 `vp9_parse_uncompressed_header`
over a frame's data. `tests/docs.tcyr` calls each.

## Error discipline

A function that makes something returns it, or 0 with a `DR_ERR_*` or family error code at `*out_err`; one that does
something returns `DR_OK` or the code. The bit-level readers and writers latch their first error: what is read after it is
0, and what is written after it is nothing. Input is checked before it is used, and the parsers and decoders of all four
families are fuzzed with real streams mutated (`make fuzz`), so that a hostile stream is an error code and not a crash.
What no code can say, a damaged stream that still decodes, is under **Damage** in [`docs/api.md`](../api.md#conventions).

## Adding a feature

> **Read [`verification.md`](verification.md) first.** It is the loop below in detail,
> plus the failure modes that shipped green without it — circular tests, aliased
> fixtures, digest blindness, silently-shadowed names. Every one cost a real defect.

1. Pick the bite — [`../development/state.md`](../development/state.md)'s "Picking this
   up cold" block names the next task concretely; the arc plan is in
   [`../development/roadmap.md`](../development/roadmap.md).
2. Derive from the spec; cite sections inline; cross-check ≥2 implementations (AV1: dav1d and
   libaom; H.264: JM, ffmpeg, openh264, x264; H.265: HM, ffmpeg, libde265; VP8 and VP9: libvpx, ffmpeg), never port
   from one; extend
   [`../sources.md`](../sources.md).
3. Write a **spec-literal reference port** in [`../../scripts/refs/`](../../scripts/refs/)
   — transcribed from the spec *text*, never from the Cyrius — and generate the known
   answers from it. This is what keeps the oracle independent of the code.
4. Keep modules flat (no includes); wire new modules in `src/main.cyr` AND
   `cyrius.cyml [lib].modules`, dependency order; prefix every symbol with the family
   prefix. Grep for the name first: a duplicate only warns in the compiler, and is red in
   `make dup-check`.
5. Test, then **mutation-verify**: break the code on purpose, confirm the suite goes red,
   restore, confirm green and byte-identical. *A test you have not seen fail is not
   evidence.*
6. Run an adversarial review (a `Workflow` of refute-by-default slices) for anything
   non-trivial.
7. `make dist` to regenerate the bundle, then gate: `make test-all` (version-check, dist-check, dup-check,
   tools-test, build, programs, test, fuzz) and `make lint fmt-check vet`, reporting each exit code (`make build` compiles and
   runs the bundle's consumer, so the bundle must be current first). For whatever touches a decoder or an encoder, the
   family's cases of `make conformance`, `make conformance-h264`, `make conformance-h265`, `make conformance-vp8` or
   `make conformance-vp9` too: `CONFORMANCE_ONLY`, `H264_CONF_ONLY`, `H265_CONF_ONLY`, `VP8_CONF_ONLY` and `VP9_CONF_ONLY` pick them, and the whole gate runs at a release's cut.
8. Update CHANGELOG + `../development/state.md` + the roadmap.

See [`../adr/template.md`](../adr/template.md) when a non-trivial
design choice deserves an ADR.
