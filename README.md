# drishti

**दृष्टि (drishti — sight, vision) — sovereign video codecs for AGNOS.**
One library, four codec families, pure [Cyrius](https://github.com/MacCracken/cyrius):
**no C, no FFI, no libav\*.** The video sibling of
[shravan](https://github.com/MacCracken/shravan) (audio codecs): one
repo, codec families as flat modules behind a single distlib bundle.

| Family | Lanes | Replaces | Modules |
|--------|-------|----------|---------|
| **AV1** | decode + encode | dav1d + rav1e | 44 × `src/av1_*.cyr` — **closed at 0.8.11, audited and optimized at 0.8.12.** **`make conformance` 9311 matched / 0 known-gap / 0 regressed / 0 skipped** over both lanes. Decode: every gated frame bit-exact against libaom's `aomdec` (its lightfield decoder for tile lists), with dav1d as a tie-break. Encode: every picture and clip drishti codes decodes in `aomdec` and dav1d to exactly drishti's reconstruction |
| **H.264/AVC** | decode + encode | openh264 | 18 × `src/h264_*.cyr` — **Closed at 0.9.7, audited and optimized at 0.9.8. Decode: Constrained Baseline, Main and High bit-exact to JM. Encode: Constrained Baseline key frames and P pictures, 21.8% fewer bits than openh264's, to a target bitrate within the level's limits.** **`make conformance-h264` 1263 matched / 0 regressed / 0 skipped**: every JVT conformance vector's headers held to its own trace and to ffmpeg's; the CAVLC and CABAC slices (I, P and B) symbol by symbol to JM's decoder traces; every progressive vector's reference marking and both lists to a spec-literal port and to ffmpeg; all 102 in-scope streams bit-exact to JM's output, every other vector refused with its reason; 59 x264 / openh264 encodes where two decoders agree; 600 invalid streams held to ffmpeg; every header and CAVLC I and P slice of the corpus written back bit for bit; 205 streams of drishti's encoder, 96 geometries and 49 with a target among them, decoded to its reconstruction by ffmpeg, openh264 and drishti; its compression measured against openh264's |
| **H.265/HEVC** | decode only | libde265 | 17 × `src/h265_*.cyr` — **Closed and audited at 0.10.7. Main and Main 10 decode**: all 147 conformance streams of version 1 come out to their published MD5, and the reference decoder reads every bin and vector of their 51,189 slice segments and makes every picture, as constructed, deblocked and offset, the same (`make conformance-h265`). Hardened, and as fast as libde265 is without SIMD |
| **VP8/VP9** | decode + encode | libvpx | 14 × `src/vp8*.cyr`, `src/vpx_bool.cyr`, 20 × `src/vp9*.cyr` — **VP8 decodes since 0.11.0**: all of RFC 6386, each of the 62 streams libvpx is tested with to the MD5 published for every picture, and every bool the one libvpx reads (`make conformance-vp8`). **VP9 decodes since 0.11.3**, all four profiles, each of its 314 streams to the published MD5s and bool by bool as libvpx reads it (`make conformance-vp9`). **VP8 encodes since 0.11.5, VP9 since 0.11.7**, both to a reconstruction that others share; since 0.11.8 at a target bitrate too |

The API a consumer calls, AV1, H.264, VP8 and VP9, decode and encode, and H.265's decoder: [`docs/api.md`](docs/api.md). How fast it is:
[`docs/benchmarks.md`](docs/benchmarks.md). Per-module surface:
[`docs/development/state.md`](docs/development/state.md).

Shared core (`src/drishti.cyr`, `src/bits.cyr`, `src/nal.cyr`, `src/trace.cyr`, `src/ivf.cyr`, `src/frame.cyr`,
`src/metric.cyr`, `src/rc.cyr`): error codes and format sniffing, an
MSB-first bit reader and writer with leb128, uvlc and exp-Golomb (the VLCs of AV1, H.264 and H.265), the IVF container,
the shared YUV frame buffer, and the encoders' distances and rate controller.

## Status — 0.11.10: AV1, H.264, H.265, VP8 and VP9 closed and audited

**Decode.** Every profile, bit depth (8, 10, 12) and chroma format (4:2:0, 4:2:2, 4:4:4, monochrome); every coding
tool, film grain, superres, scaled references, scalable streams at every operating point, and large-scale tile; GOPs
to 90 frames with hidden frames, `show_existing_frame` and SWITCH frames; frame sizes from 1x1 up. All 242 published
libaom vectors decode bit-exact against `aomdec` on every frame, as do streams from libaom, rav1e and SVT-AV1 and the
committed reproducers under `tests/repro/`. libaom's invalid-stream corpus decodes unit for unit as libaom decodes it
(one stream, where libaom and dav1d disagree, as dav1d does). The decode path checks every input bound, fails cleanly
when an allocation fails (fault-injected), holds a fixed memory footprint, and is fuzzed with mutated real streams.

**Encode.** Pictures in, a standalone `.ivf` out, in every format and bit depth, at either superblock size, at any
size from 1x1 to the one-tile limit (4096 samples wide); lossless encodes come back as the source byte for byte. Rate
control hits a target (VBR, CBR through a buffer, CQ with a floor), and key frames come at an interval and at scene
cuts. By rate and distortion it decides partitions, intra modes, key-frame luma transforms, motion (to eighth
samples), references, intra blocks in inter frames, compound prediction and its types, inter-intra, OBMC and local
warp, the interpolation filter, the CDEF and loop restoration strengths, palettes, intra block copy and the trellis;
the deblocking levels by SSE and global motion by libaom's estimate, as libaom's good quality does. Deciding all of it
but intra block copy and scene cuts, on the acceptance clips it is **+3.77% and −7.25% BD-rate against
`aomenc --good --cpu-used=8`** and **−17.29% and −45.18% against rav1e** at its default speed.

**Audited.** 0.8.12 ran the first-party P(-1) pass over the closed line: 98 findings (88 from the audit, 9 from a
fresh review of its repairs, 1 from a check of the cut). 95 are repaired, each code repair with a test that failed
first; one is left as the user's decision, and two were left unchanged, one by design and one as measured too small
to matter. The report: [`docs/audit/2026-12-12-audit.md`](docs/audit/2026-12-12-audit.md).

**Not fast.** On one thread drishti decodes at 36 to 40 times dav1d's CPU time, and encodes, deciding all of that,
at 550 to 1,400 times aomenc's. 0.8.12 made one optimization pass (decode five to six and a half times fewer
instructions than 0.8.11, encode two to two and a half, every stream bit-exact); there are no threads and no SIMD.
The encoder's other limits (display order with no lookahead, one tile, no primary reference frame, inter frames at
the largest transform, no block under 8x8), and everything else not done or not measured, are listed under **HONEST
STATUS** in [`docs/development/roadmap.md`](docs/development/roadmap.md), which also says why no "% done" is printed.

**H.264 (0.9.x, at openh264 parity: progressive 8-bit 4:2:0 Constrained Baseline, Main and High; interlaced coding,
other bit depths and chroma formats, FMO, ASO, redundant slices, SP / SI and data partitioning refused on purpose).**
It decodes I, P and B slices under CAVLC and CABAC: intra prediction, inter prediction (motion vectors of both lists,
direct prediction spatial and temporal, bi-prediction, quarter- and eighth-sample interpolation, explicit and implicit
weights), the 4x4 and 8x8 transforms under scaling matrices, the deblocking filter, reference pictures (marking with
every memory management operation, long-term references, the gaps in frame_num, both lists with their modifications),
picture order count of all three types and C.4's output-order buffer, output in order and cropped, through a streaming
API (`h264_decoder_push`, `_output`, `_flush`, `_reset`, `_set_frame_size_limit`). It is judged by `make
conformance-h264` against the JVT conformance suite of ITU-T H.264.1 (JM's traces and output), against a spec-literal
port and ffmpeg for its reference pictures, and against x264 and openh264 encodes where two decoders agree (ffmpeg
with openh264, or for B pictures with GStreamer's Vulkan decoder): every in-scope vector of the suite decodes every
frame bit-exact to JM. Its memory is bounded however long the stream, it is fuzzed with mutated real streams and
fault-injected, and it is scalar and single-threaded: it takes 3.5 to 5 times ffmpeg's CPU time on one
thread.

**Its encoder** (`h264_encoder_*`) codes Constrained Baseline, at a fixed QP or to a target bitrate (0.9.7: over the
clip, through a buffer, or above a quality floor, each picture within its level's limits on bits): key frames, and between
them P pictures from one to eight references. A motion search to quarter samples, P_Skip, every partition down to 4x4, Intra_16x16, Intra_4x4,
the chroma modes and I_PCM, every choice by rate and distortion with the bits counted by the writer itself, within the
level's limits on rate, picture buffer and motion vectors. Every stream of the gate decodes to the encoder's
reconstruction in ffmpeg, openh264 and drishti, and the choices equal an independent Python encoder's bit for bit. On five
clips at equal quality it needs 21.8% fewer bits than openh264 at its highest complexity and 6.9% fewer than x264 at
`medium`, all three with one reference (28.1% and 5.7% fewer with three, openh264 still with one); its intra pictures 3.6%
fewer than openh264's (`scripts/h264-bd.py`; the gate measures it against openh264 every time). It meets a
reachable target within 0.6% on steady footage, at 1.3 to 2.9 dB more than openh264 at the same bits
([`docs/benchmarks.md`](docs/benchmarks.md)). It is slow: 5.5 pictures a second at 352x288.

**H.265, decode.** Main and Main 10 decode (8 to 10 bits, 4:2:0), every conformance stream of version 1 bit-exact: I,
P and B slices with every tool of the two profiles, tiles, wavefronts and dependent slice segments, long-term
references and weighted prediction, through a streaming decoder (`h265_decoder_*`), all its temporal sub-layers or as
many as the caller asks for; of a stream with layers the base layer. 165 clips of x265's decode to what most of HM,
ffmpeg, libde265 and x265 itself make of them. What is out of scope is refused by name. It is hardened: fuzzed from
real seeds, its memory bounded by a proof, 1,020 damaged streams judged by three other decoders, and pictures held to
the hashes a stream carries when the caller asks. What comes of a stream that is cut, joined or has lost something
stands in a table that a suite plays ([`docs/api.md`](docs/api.md#where-an-h265-stream-does-not-come-whole)). It takes
as much CPU time as libde265 without its SIMD ([`docs/benchmarks.md`](docs/benchmarks.md)). There is no encoder:
H.265's is out of drishti's charter. 0.10.7 is its P(-1) pass: 129 findings in the audit and in the fresh review of
its repairs, 5 of them refuted ([the report](docs/audit/2026-12-29-h265-p1-audit.md)).

**VP8, decode.** Versions 0 to 3 with golden, altref and hidden pictures, segments, token partitions and both loop
filters, through a streaming decoder (`vp8_decoder_*`): a frame's bytes in, its picture out. Beside libvpx's own 62
streams, 2,012 drawn by a port of the RFC's text and 840 damaged ones are held to that port, to libvpx and to ffmpeg's
decoder; where those differ, or the RFC leaves something open, [`docs/sources.md`](docs/sources.md) says what is done
and why. A frame cut short is an error, not a guess. Since 0.11.4 the streams that libvpx is tested to refuse, files of several
streams, and 92 clips of vpxenc's, at each of its speeds and with each of its tools, are held in the same way.

**VP8, encode.** Since 0.11.5, and since 0.11.8 at a target bitrate (VBR, CBR, CQ) with key frames where scenes begin: key frames with every intra mode, inter frames with a motion search to quarter samples in up to
three pictures and macroblocks in up to sixteen pieces, each choice by rate and distortion (`vp8_encoder_*`). libvpx, ffmpeg and drishti decode
what it writes to its own reconstruction, over clips of every size and setting; a second encoder in Python, over the port of the RFC, judges the
choices themselves. Against two passes of `vpxenc --good --cpu-used=0` at the same targets it takes 1.1% fewer bits at equal quality, over eight clips of real footage.

**VP9, decode.** All four profiles, 8 to 12 bits, every chroma format: superframes with hidden and repeated pictures, one or
two references, also of another size, segments, tiles, lossless blocks, layered streams; through a streaming decoder
(`vp9_decoder_*`): a chunk's bytes in, its picture out. Each of the 314 streams libvpx is tested with gives the MD5 published
for every picture, and is held to libvpx bool by bool; so are 2,018 streams drawn by a port of the standard's text and 800
damaged ones, and they to that port too. A stream is held to the standard's rule that nothing but zeros stands behind entropy
coded data, which others do not ask for: of the bits of small streams 90 in 100 are noticed when they are turned, where 42
would be. Its memory has a bound with a proof (0.11.4, [ADR 0002](docs/adr/0002-decoder-memory-frame-arena-and-pool.md)), and 133 clips
of vpxenc's, in every profile, are judged by the port, libvpx and ffmpeg.

**VP9, encode.** Since 0.11.6 key frames, since 0.11.7 inter frames, since 0.11.8 a target bitrate (VBR, CBR, CQ) and key frames where scenes begin; in profile 0, index 0 losing nothing: superblocks divided from 64x64 down
to 4x4, transforms of every size, every intra mode, a motion search to eighths of a sample in up to three pictures, the mean of two of them, pictures coded
ahead of their turn and hidden, which ones it chooses itself where it may look ahead, tiles, each choice by rate and distortion (`vp9_encoder_*`). libvpx, ffmpeg and drishti decode what it writes to its own
reconstruction, over clips of every size and setting; a second encoder in Python, over the port of the standard, judges the choices themselves. Against two
passes of `vpxenc --good --cpu-used=0` at the same targets it takes 10.8% fewer bits at equal quality, over the same eight clips, where it looks ahead by groups of eight (`vp9_encoder_set_lookahead`).

**Gates at 0.11.10:** `make test` 114 suites, 140,702 assertions; `make fuzz` 7,546 assertions over nineteen harnesses; `make
conformance` 9311 matched / 0 known-gap / 0 regressed / 0 skipped; `make conformance-h264` 1263 matched / 0 regressed / 0
skipped; `make conformance-h265` 1400 matched / 0 regressed / 0 skipped; `make conformance-vp8` 600 matched / 0 regressed / 0 skipped;
`make conformance-vp9` 1126 matched / 0 regressed / 0 skipped; `make bench-vpx` 1.45 times libvpx's CPU time without SIMD for VP8
and 1.12 for VP9, of the 1.5 there may be.

What each family leaves out is listed in [`after-v1.md`](docs/development/after-v1.md); what the audit of each found, in [`docs/audit`](docs/audit/).

The road to 1.0 is **one minor arc per codec**, in batched releases. AV1 ran **0.7.x** (a conformance-clean decoder)
and closed in **0.8.x** (0.8.0 to 0.8.11: decode conformance-clean, encode round-trip-clean; then 0.8.12, the P(-1)
audit and optimization pass). **0.9.x** is H.264 (0.9.0 to 0.9.7: first pictures, Constrained Baseline, Main and
High, which finished the decoder, then the encoder's intra pictures, its P pictures, a toolchain and memory repair, and
rate control, which closed it; then 0.9.8, its P(-1) audit and optimization pass), then **0.10.x** H.265 (0.10.0: every header; 0.10.1: the I slices' data; 0.10.2: their pictures; 0.10.3: P and B slices, and all of Main and Main 10; 0.10.4: temporal sub-layers by choice, and x265's streams; 0.10.5: hardened; 0.10.6: twice as fast; 0.10.7: its P(-1) audit and optimization pass, which closed it), then **0.11.x** VP8/VP9 (0.11.0: VP8 decodes; 0.11.1: VP9 is read; 0.11.2: its key and intra-only pictures; 0.11.3: VP9 decodes; 0.11.4: both decoders hardened and fast; 0.11.5: VP8 encodes; 0.11.6: VP9 encodes key frames; 0.11.7: VP9 encodes; 0.11.8: both hit a target bitrate; 0.11.9: the family complete; 0.11.10: its P(-1) audit and optimization pass, which closed it), a
cross-family **audit** arc (0.12.x) and a **freeze/documentation** arc (0.13.x) before the 1.0.0 close-out. Full
plan: [`docs/development/roadmap.md`](docs/development/roadmap.md).

## Build

```sh
cyrius deps                                          # resolve stdlib deps into lib/
make build                                           # build and run programs/smoke.cyr, a consumer of dist/drishti.cyr
make test                                            # every tests/*.tcyr suite
make fuzz                                            # fuzz harness (tests/*.fcyr)
make test-h265                                       # one codec alone: -core -av1 -h264 -h265 -vp8 -vp9
make bench                                           # benchmarks (tests/*.bcyr)
make bench-codecs                                    # drishti against dav1d, aomdec, aomenc, rav1e (docs/benchmarks.md)
make bench-h264                                      # drishti against ffmpeg, x264, openh264 (docs/benchmarks.md)
make bench-h265                                      # drishti against libde265 and ffmpeg, and its bar
make bench-vpx                                       # VP8 and VP9 against libvpx without SIMD and ffmpeg, and their bar
make bench-vpx-encode                                # what a picture costs their encoders, beside vpxenc without SIMD
make dist                                            # regenerate dist/drishti.cyr
make dist-check                                      # dist/drishti.cyr is current with src/ and whole (writes nothing)
make conformance                                     # the external gate (needs aomenc/aomdec/ffmpeg/dav1d)
CONFORMANCE_LIST=1 scripts/conformance.sh            # list every case's name, running nothing
CONFORMANCE_ONLY='intercase .*_nat_' make conformance  # only the cases whose name matches (an extended regex)
CONFORMANCE_JOBS=1 make conformance                  # one case at a time (default: one per core)
make conformance-h264                                # H.264's gate (needs ffmpeg, x264, openh264; H264_CONF_ONLY picks cases)
make conformance-h265                                # H.265's (needs HM, ffmpeg, x265, libde265; H265_CONF_ONLY, _SECTIONS)
make conformance-vp8                                 # VP8's (needs libvpx by scripts/refs/vpx_ref.py, ffmpeg; VP8_CONF_ONLY, _SECTIONS)
make conformance-vp9                                 # VP9's (needs libvpx by scripts/refs/vpx_ref.py, ffmpeg; VP9_CONF_ONLY, _SECTIONS)
```

`make conformance` runs its cases side by side, each in a directory of its own,
and prints them in order, exactly as a serial run does. Never run it beside
`make test`.

Consumers (tarang, tazama, jalwa, aethersafta) pull `dist/drishti.cyr`
via a `[deps.drishti]` entry pointing at a git tag.

## Design

- **One repo, module-per-codec** — see
  [ADR 0001](docs/adr/0001-one-repo-module-per-codec.md) for why the
  five planned `drishti-*` repos collapsed into this one.
- **Spec-first, multi-source** — every parse and decode step is derived from the spec (sections cited inline) and
  cross-checked against several implementations, never ported from one. The encoder's decisions, which the spec leaves
  to the encoder, follow libaom's good-quality encoder; where drishti adapts libaom's code (and rav1e's, and dav1d's
  tables), [`NOTICE.md`](NOTICE.md) says so. Citations: [`docs/sources.md`](docs/sources.md).
- **Trust no input byte** — encoded video is hostile data: every length checked, lying headers refused, sticky
  errors throughout. Fuzzed: the container and VLC layer (`tests/drishti.fcyr`), the AV1 decode path
  (`tests/av1_decode.fcyr`, and mutated real streams in `tests/av1_corpus.fcyr`), the H.264 decoder (mutated real
  streams in `tests/h264_corpus.fcyr`), the header writers
  (`tests/av1_hdrw.fcyr`), all four encoders (`tests/av1_enc.fcyr`, `tests/h264_enc.fcyr`, `tests/vp8_enc.fcyr`, `tests/vp9_enc.fcyr`) and the header parsers of
  H.264, H.265 and VP8/VP9 (`tests/h264_headers.fcyr`, `tests/h265.fcyr`, `tests/vpx_bool.fcyr`, `tests/vp8_tag.fcyr`, `tests/vp9_hdr.fcyr`), and H.265's slice data and
  decoder (`tests/h265_data.fcyr`, `tests/h265_dec.fcyr`, and mutated real streams in `tests/h265_corpus.fcyr`), and
  VP8's decoder (mutated real streams in `tests/vp8_corpus.fcyr`), and VP9's (`tests/vp9_corpus.fcyr`).
  Fault-injected since 0.8.5: any allocation can be made to fail, and the call must stop with `DR_ERR_OOM` (`scripts/oom-sweep.sh`, `dr_alloc_sweep`). Memory-bounded:
  a streaming decoder or encoder serves each frame from an arena and a frame pool, so a long stream settles at a
  fixed footprint ([ADR 0002](docs/adr/0002-decoder-memory-frame-arena-and-pool.md),
  [ADR 0003](docs/adr/0003-encoder-memory-the-decoders-arena-and-pool.md)); what a call returns is valid until the
  next call on the same instance. A caller with untrusted streams should also set the largest frame it will accept
  (`av1_decoder_set_frame_size_limit`, and those of `h264_`, `h265_`, `vp8_` and `vp9_decoder_`): a few
  hundred bytes may otherwise ask for the largest picture the format allows.

## License

GPL-3.0-only. The code drishti adapts from libaom, rav1e and dav1d, and those projects' licences, are
listed in [`NOTICE.md`](NOTICE.md).
