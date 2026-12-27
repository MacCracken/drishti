# drishti — the AV1 API

This is drishti's public AV1 surface as of 0.8.12: what a consumer (tarang, tazama, jalwa, aethersafta) calls to decode
AV1 and to encode it. Every function named here is a plain Cyrius function in `dist/drishti.cyr`. The source comment
on each one is the full contract, and this page points at it.

Nothing here covers the other families. H.264 decodes since 0.9.3 (`h264_decoder_*`: the header of `src/h264_dec.cyr`
is its contract until this page takes it in, at the arc's close) and encodes since 0.9.4 (P pictures since 0.9.5)
(`h264_encoder_*`: `src/h264_enc.cyr`); H.265, VP8 and VP9 are later arcs (0.10.x, 0.11.x)
whose parsers alone exist.

## Conventions

- **Linking.** Include `dist/drishti.cyr`, and call `alloc_init()` (the Cyrius standard library's) once before
  anything else. drishti builds its own tables on first use; `av1_tables_init()` builds them all up front when a
  caller wants an out-of-memory failure reported there rather than at the first frame.
- **Values.** Every function returns an `i64`. A handle (decoder, encoder, frame, IVF reader) is a pointer, and 0
  means none.
- **Errors.** A function that makes something returns it, or 0 with a `DR_ERR_*` code at `*out_err`. A function
  that does something returns `DR_OK` (0) or the code. The codes (`src/drishti.cyr`):

  | code | value | meaning |
  |---|---|---|
  | `DR_OK` | 0 | |
  | `DR_ERR_TRUNCATED` | 1 | the input ends before a field or payload completes |
  | `DR_ERR_BOUNDS` | 2 | a bad argument, or a field outside its range |
  | `DR_ERR_FORBIDDEN_BIT` | 3 | a forbidden or reserved bit set (an OBU header's `obu_forbidden_bit`) |
  | `DR_ERR_BAD_LEB128` | 4 | a leb128 longer than 8 bytes or past 32 bits (4.10.5) |
  | `DR_ERR_BAD_VLC` | 5 | a malformed variable-length code (a uvlc overflow) |
  | `DR_ERR_BAD_HEADER` | 6 | a malformed container or OBU header: magic, sizes, ordering |
  | `DR_ERR_UNSUPPORTED` | 7 | a valid stream using something outside drishti's scope |
  | `DR_ERR_OVERSIZE` | 8 | a size past a sanity cap (a decompression bomb) |
  | `DR_ERR_OOM` | 9 | an allocation failed |
  | `DR_ERR_OTHER` | 99 | anything else |

  Each family has its own band of codes for errors that only it reports (`AV1_ERR_*` for AV1); the bands are listed
  in `src/drishti.cyr`.
- **Hostile input.** Every byte of a stream is checked before it is used. A stream that lies about a size, is
  truncated, or declares a huge frame is refused with an error, and never read out of bounds, crashed on or looped
  on. `make conformance` decodes libaom's invalid-stream corpus unit for unit as libaom does (one stream, where libaom
  and dav1d disagree, as dav1d does), and `make fuzz` mutates
  real streams. A stream that breaks a conformance requirement libaom and dav1d both refuse is refused with
  `AV1_ERR_BAD_FRAME`: an inter frame whose reference slots hold no frame, or a frame of another bit depth or chroma
  format; mismatched frame ids; a `show_existing_frame` of a frame that is not showable (0.8.12). Where the two
  decoders disagree, drishti decodes as dav1d does: a golomb prefix longer than 20 bits, a motion vector of 1 << 14,
  a frame larger than the sequence's maximum.
- **Threads.** None, and not thread-safe: besides its tables, drishti keeps process-wide state (the arena and frame
  pool the current call allocates from, the encoder's trace counters), so every call into drishti comes from one
  thread at a time. Instances on that thread interleave freely: each decoder and encoder call switches to its own
  arena and pool and restores the caller's before it returns.
- **Memory.** Decoders and encoders allocate from arenas and frame pools of their own, sized by what they decode or
  code and reused from frame to frame ([ADR 0002](adr/0002-decoder-memory-frame-arena-and-pool.md),
  [ADR 0003](adr/0003-encoder-memory-the-decoders-arena-and-pool.md)). Nothing is freed one object at a time: an
  instance settles at a fixed footprint after its first few pictures: what its largest pictures need (under twice that
  while picture sizes keep growing), however many OBUs, tiles or tile groups they carry; an encoder deciding scene
  cuts reaches it at the first cut trials it meets, which can come late in a clip (ADR 0003's amendment). **What a call returns is valid until the next
  call on the same instance**; copy it with `dr_frame_clone` to keep it. Nothing drishti hands out is freed by the
  caller.
- **Your heap.** A program may send every `alloc()` to an allocator of its own for a while (`alloc_push(al)` …
  `alloc_pop()`, cyrius 6.7.19) and reuse that memory afterwards. drishti may be used inside such a scope (0.9.6):
  - its tables, built on first use, are the process's: they outlast the scope, and `alloc_reset()` too. They take one or
    two mappings of 2 MiB (one for H.264 alone, two for AV1 or both);
  - a decoder, an encoder or an IVF writer belongs to the allocator that `alloc()` went to when it was made: the global
    heap outside any scope, the innermost scope's inside one. All it takes later comes from there, and so do the picture,
    the temporal unit and the reconstruction a call returns, whatever scope the call is in: none, the same one, or a
    further one inside it. This needs one of the sixteen scopes cyrius allows to be free;
  - so one made inside a scope must not be used once that scope's memory is reused;
  - what a call makes for you is taken where `alloc()` goes during that call: a frame from `dr_frame_new` or
    `dr_frame_clone`, an IVF reader, the file and the copied reconstructions of `av1_encoder_encode_ivf`, what the
    one-shot calls return;
  - `alloc_reset()` takes every decoder, encoder and frame. Make new ones after it.
  - A reference state of your own (`av1_dpb_new`) and the decoder over it belong in the same scope.
- **Error records.** `dr_err_new(code, detail)`, `dr_err(code)`, `dr_err_code(e)` and `dr_err_detail(e)` make and read
  the ecosystem's 16-byte error record (chitra's pattern, layout-compatible with mabda's `GpuErr`) for a consumer that
  wants one; drishti itself reports codes, as above.
- **Version.** `drishti_version()` returns `MAJOR * 1000000 + MINOR * 1000 + PATCH` (0.8.12 is 8012).

## Frames (`src/frame.cyr`)

A `DrFrame` holds 1 (monochrome) or 3 (Y, U, V) planes of 16-bit samples, so 8-, 10- and 12-bit pictures share one
representation. Chroma planes carry the frame's subsampling: 4:2:0 is `subx = suby = 1`, 4:2:2 is `subx = 1,
suby = 0`, 4:4:4 is both 0.

| function | |
|---|---|
| `dr_frame_new(w, h, num_planes, subx, suby, bit_depth, border, &err)` | a new frame; `border` (0 to `DR_FRAME_MAX_BORDER`, 256) pads every plane edge (0 is fine for a caller's picture) |
| `dr_frame_width(f)`, `dr_frame_height(f)`, `dr_frame_num_planes(f)`, `dr_frame_bit_depth(f)`, `dr_frame_subx(f)`, `dr_frame_suby(f)` | its shape |
| `dr_frame_plane_width(f, p)`, `dr_frame_plane_height(f, p)`, `dr_frame_plane_stride(f, p)`, `dr_frame_plane_ptr(f, p)` | plane `p`'s visible size, its stride in samples, and the address of its sample (0, 0) |
| `dr_frame_get(f, p, x, y)`, `dr_frame_set(f, p, x, y, v)` | one sample (no bounds check: stay inside the plane) |
| `dr_frame_fill(f, p, v)` | every visible sample of plane `p` (not the border) |
| `dr_frame_clone(f, &err)` | a copy of the visible samples, the caller's for good |

Samples are stored as little-endian `u16`: `load16(dr_frame_plane_ptr(f, p) + ((y * stride) + x) * 2)`. A frame
side past `DR_FRAME_MAX_DIM` (16384) is `DR_ERR_OVERSIZE`; a border past `DR_FRAME_MAX_BORDER` (256) is `DR_ERR_BOUNDS`.

## IVF (`src/ivf.cyr`)

IVF is the container libaom's and libvpx's tools read and write: a 32-byte header, then each frame (for AV1, one
temporal unit) behind a 12-byte header.

| function | |
|---|---|
| `dr_ivf_reader_init(buf, len, &err)` | a reader over a whole file in memory; `dr_ivf_reader_hdr(r)` is its header (`dr_ivf_hdr_width`, `_height`, `_fourcc`, `_tb_num`, `_tb_den`) |
| `dr_ivf_next_frame(r, &payload, &size, &pts)` | the next frame's payload, borrowed from the reader's buffer: `DR_OK`; `DR_IVF_END` (−1) at a clean end of the file; or a sticky error (`dr_ivf_reader_err(r)`: `DR_ERR_TRUNCATED`, `DR_ERR_OVERSIZE`) |
| `dr_ivf_writer_init(fourcc, w, h, tb_num, tb_den)`, `dr_ivf_write_frame(w, payload, size, pts)`, `dr_ivf_writer_finish(w, &len)` | a file built in memory |

The frame count in an IVF header is advisory: the reader reads to the end of the buffer.

## Decoding (`src/av1_dpb.cyr`)

```
var err = 0;
var dec = av1_decoder_new(0);                      # 0: a fresh decoder with its own reference state
var r = dr_ivf_reader_init(file, file_len, &err);
var tu = 0; var tu_len = 0; var pts = 0;
while (dr_ivf_next_frame(r, &tu, &tu_len, &pts) == DR_OK) {
    var pic = av1_decoder_decode(dec, tu, tu_len, &err);
    if (err != DR_OK) { break; }                   # refused: the error is latched (av1_decoder_error)
    if (pic != 0) { consume(pic); }                # 0 with DR_OK: this unit showed no picture
}
```

| function | |
|---|---|
| `av1_decoder_new(dpb)` | a streaming decoder (`dpb` 0 for its own reference state) |
| `av1_decoder_decode(dec, buf, len, &err)` | decode the OBUs in `buf` (a temporal unit, or any run of whole OBUs): the last frame they SHOW, or 0. The frame is the decoder's output after film grain, valid until the next call. An error is latched: later calls return it until `av1_decoder_reset` |
| `av1_decoder_reset(dec)` | a decoder as new (for a seek or a new stream), keeping its memory and settings |
| `av1_decoder_set_operating_point(dec, op)` | a scalable stream's operating point 0..31, from the next sequence header; only its layers are decoded |
| `av1_decoder_set_frame_size_limit(dec, max_pixels)` | refuse any frame larger than this with `DR_ERR_OVERSIZE` (0, the default, is `DR_FRAME_MAX_DIM` per side) |
| `av1_decoder_error(dec)`, `av1_decoder_count(dec)`, `av1_decoder_shown_count(dec)`, `av1_decoder_seq(dec)`, `av1_decoder_last_decoded(dec)` | its state |
| `av1_decoder_set_large_scale_tile(dec, on)`, `av1_decoder_set_anchor(dec, idx, frame)`, `av1_decoder_tile_list_count(dec)` | large-scale tile mode (7.3): with it on, `av1_decoder_decode` decodes tile list OBUs against the application's anchor frames (outside the mode a tile list is `DR_ERR_UNSUPPORTED`) |

A sequence header that changes starts a new coded video sequence (7.5): a frame still waiting for its tile groups is
dropped and every reference slot forgotten, its frame included, as dav1d does, and the new sequence's first frame
must be a key frame (shown or hidden) or an intra-only frame; an inter or switch frame, or `show_existing_frame`, is
`AV1_ERR_BAD_FRAME`. Later, an inter or switch frame naming a slot the new sequence has not refilled is
`AV1_ERR_BAD_FRAME`, and `show_existing_frame` of one is `DR_ERR_BAD_HEADER`.
A frame OBU whose header sets `show_existing_frame` is `AV1_ERR_BAD_FRAME` (5.10).

What the decoder covers: every profile, bit depth (8, 10, 12) and chroma format; every coding tool, film grain,
superres, scaled references, scalable streams at every operating point, and large-scale tile; every frame of all 242
published libaom vectors, bit-exact against `aomdec` (`make conformance`). It is slow: on one thread it takes 36 to 40
times dav1d's CPU time ([`docs/benchmarks.md`](benchmarks.md)).

## Encoding (`src/av1_enc.cyr`)

```
var err = 0;
var enc = av1_encoder_new(100, AV1ENC_BLOCK_8X8, 0, 33554431, &err);   # qindex 100, blocks from 8x8, 64x64
                                                                        # superblocks, every decision
var k = 0;
while (k < count) {
    var tu_len = 0; var recon = 0;
    var tu = av1_encoder_encode(enc, pictures[k], &tu_len, &recon, &err);
    if (tu == 0) { break; }                        # err says why; a failure while coding is sticky
    write_temporal_unit(tu, tu_len);               # tu and recon are valid until the next call
    k = k + 1;
}
```

`av1_encoder_new(base_q_idx, block_size, sb128, decide, &err)`:
- `base_q_idx` is 0..255. 0 codes the picture lossless.
- `block_size` is `AV1ENC_BLOCK_8X8`, `_16X16`, `_32X32`, `_64X64` or `_128X128` (with `sb128`). With a partition
  decision it is the smallest block the search reaches; without one, every block's size.
- `sb128` is 1 for 128x128 superblocks.
- `decide` is the decisions the encoder makes, bits of the `AV1ENC_DECIDE_*` set:

  | bit | decision |
  |---|---|
  | 1, 2, 4, 8, 16 (`ALL` 31) | the key frame's luma mode, chroma mode, luma transform size, transform types, and partition |
  | 32 | the inter frames' motion: the search, and each block's mode by RD |
  | 64 | the references: a LAST / LAST2 / LAST3 ring and GOLDEN, each block's by RD |
  | 128 | an inter frame's block may be intra |
  | 256 | the inter frames' partition tree |
  | 512, 32768 | compound prediction, and its types (distance-weighted, wedge, difference-weighted) |
  | 1024 | the interpolation filter |
  | 2048, 4096, 8192, 16384 | the deblocking levels, CDEF, loop restoration (self-guided), and its Wiener filter |
  | 65536, 131072 | inter-intra; the motion modes (OBMC, local warp) |
  | 262144 | a scene cut coded as a key frame, by RD |
  | 524288, 1048576 | palettes; intra block copy (screen content) |
  | 2097152 | eighth-sample motion vectors (below qindex 128) |
  | 4194304 | the trellis |
  | 8388608 | a local warp's NEWMV refined (with 131072) |
  | 16777216 | global motion |

  0 decides nothing: fixed DC prediction, zero motion. **33554431 decides everything.** Other values are refused.

`av1_encoder_encode(enc, src, &len, &recon, &err)` codes the next picture. It returns its temporal unit (a temporal
delimiter, a sequence header before a key frame, and the frame) with its length at `*len`. Every picture must have the
first one's format, and every visible sample within its bit depth, at most (1 << BitDepth) - 1: `dr_frame_set` stores
any 16-bit value, so the encoder checks, and refuses a picture with a sample above it with `DR_ERR_BOUNDS` before
anything changes (0.8.12). Every frame is coded as one tile, so a picture that needs more than one is refused with
`DR_ERR_UNSUPPORTED`: one wider than 4096 samples (MAX_TILE_WIDTH), or one with more superblocks than MAX_TILE_AREA
over a superblock's area (5.9.15): 2304 at 64x64 superblocks, 576 at 128x128. The rule counts whole superblocks, so
4032 x 2340 (63 x 37 = 2331 superblocks), though it has fewer samples than 4096 x 2304, is refused. `*recon` is the
picture any conforming decoder outputs for it.

| function | |
|---|---|
| `av1_encoder_set_qindex(enc, q)`, `av1_encoder_set_rc(enc, mode)` | the qindex between pictures; the mode: `AV1ENC_RC_FIXED` (the default), `_Q` (libaom's AOM_Q ladder), `_VBR`, `_CBR`, `_CQ` (these three only once `av1_encoder_set_bitrate` has set a target: before, `DR_ERR_BOUNDS`) |
| `av1_encoder_set_bitrate(enc, bps, fps_num, fps_den)`, `av1_encoder_set_q_range(enc, qmin, qmax)`, `av1_encoder_set_frames_left(enc, n)` | the rate controller's target (`bps` bits a second at `fps_num / fps_den` pictures a second, each 1..2^20; the bits a picture, `bps * fps_den / fps_num`, from 1 to 2^40, else `DR_ERR_BOUNDS` with the encoder as it was), its qindex range, and the pictures to come |
| `av1_encoder_set_buffer(enc, size_ms, initial_ms)` | CBR's buffer (6000 and 4000 until set) |
| `av1_encoder_set_key_interval(enc, n)`, `av1_encoder_force_key(enc)`, `av1_encoder_last_key(enc)` | key frames: an interval (0, none after the first), one forced, and whether the last picture was one (a container's sync sample) |
| `av1_encode_ivf(srcs, count, q, block_size, sb128, decide, &len, recons, &err)`, `av1_encoder_encode_ivf(enc, srcs, count, &len, recons, &err)` | a whole clip as a standalone IVF file |
| `av1_encode_keyframe(src, q, block_size, sb128, decide, &len, &recon, &err)`, `av1_encode_keyframe_ivf(...)` | one picture as a key frame |
| `av1_encoder_count(enc)`, `av1_encoder_rc_trial(...)`, `av1_encoder_rc_recodes(enc)`, `av1_encoder_rc_recode(...)`, `av1_encoder_cut_trial(...)`, `av1_encoder_ibc_trial(...)`, `av1_encoder_intra_cells(...)` | what the encoder did that no stream shows: the rate controller's trial and recodes, a scene cut's and intra block copy's two attempts |

A refused call leaves the encoder as it was: a bad argument, a sample above the bit depth, a picture out of the first
one's format, a first picture no sequence header or key frame header can be made for, or an allocation failure before
the frame is coded (its frame header, its global motion estimate: `DR_ERR_OOM`, reported and not latched). That
includes what `av1_encoder_rc_recodes` / `av1_encoder_rc_recode`, `av1_encoder_last_ibc` and `av1_encoder_ibc_trial`
report about the last picture coded, and a retry codes the picture as if the refused call had not been made.
`av1_encoder_encode_ivf` checks every picture of a clip first (present, in its bit depth, in the format), so a clip it
refuses for its pictures leaves the encoder as it was, its rate controller not left told the clip's length (0.8.12).
A failure while coding a picture is sticky: that call and every later one return it.

Each one-shot call (`av1_encode_keyframe`, `av1_encode_ivf`, `av1_encode_keyframe_ivf`) makes an encoder of its own,
and drishti's allocator never reclaims it: every call keeps a whole encoder's working set besides its output (about
1.7 MB at 16x16 and 3.2 MB at 352x288 deciding nothing, measured at 0.8.12). A call refused for its arguments (no
picture) is refused before the encoder is made and takes nothing. To code many pictures as independent key frames,
make one encoder and call `av1_encoder_force_key` before each `av1_encoder_encode`: the temporal units are
`av1_encode_keyframe`'s byte for byte, and the encoder's memory settles.

What the encoder covers: every format and bit depth drishti decodes, frame sizes from 1x1 to the one-tile limit at
both superblock sizes, lossless and lossy, rate control to a target, and every decision above. Every stream it codes
decodes in `aomdec` and dav1d to exactly its reconstruction, frame for frame (`make conformance`). It codes in display
order (no hierarchical GOP, no lookahead). Deciding everything but intra block copy and scene cuts (32243711), it needs fewer bytes than
rav1e at its default speed and is within a few percent of `aomenc --good`, at 550 to 1,400 times aomenc's CPU time
([`docs/benchmarks.md`](benchmarks.md)).

## Where the contracts live

| topic | file |
|---|---|
| error codes, the allocator, `drishti_version` | `src/drishti.cyr` |
| frames | `src/frame.cyr` |
| IVF | `src/ivf.cyr` |
| the streaming decoder, its memory | `src/av1_dpb.cyr` (MEMORY), ADR 0002 |
| large-scale tile | `src/av1_lst.cyr` |
| the encoder, its decisions, rate control, key frames, memory | `src/av1_enc.cyr` (the header and THE ENCODER), ADR 0003, 0004, 0005 |
| the rate controller, shared by the families; AV1's steps and model | `src/rc.cyr`; `src/av1_rc.cyr` |
| global motion | `src/av1_enc_gm.cyr`, ADR 0006 |
