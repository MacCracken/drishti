# drishti — the API

This is drishti's public surface: what a consumer (tarang, tazama, jalwa, aethersafta) calls to decode AV1 and H.264 and to
encode them, to decode H.265, and to decode and encode VP8 and VP9. A release in brackets is the one that brought what it stands behind. Every function
named here is a plain Cyrius function in `dist/drishti.cyr`. The source
comment on each one is the full contract, and this page points at it. The ten loops below are compiled and run by
`tests/docs.tcyr`, which reads them out of this page. The [guide](guides/getting-started.md) starts from a new project.

H.265 [decodes](#decoding-h265-srch265_deccyr), and so do [VP8](#decoding-vp8-srcvp8_deccyr), which [encodes](#encoding-vp8-srcvp8_enccyr)
too, and [VP9](#decoding-vp9-srcvp9_deccyr), which [encodes](#encoding-vp9-srcvp9_enccyr) too. What follows is shared by all families unless it names one; then come [AV1's decoder](#decoding-av1-srcav1_dpbcyr) and
[encoder](#encoding-av1-srcav1_enccyr), and [H.264's](#decoding-h264-srch264_deccyr) [two](#encoding-h264-srch264_enccyr).

## Conventions

- **Linking.** Include `dist/drishti.cyr`, and call `alloc_init()` (the Cyrius standard library's) once before
  anything else. drishti builds its own tables on first use; `av1_tables_init()` builds all of AV1's up front when a
  caller wants an out-of-memory failure reported there rather than at the first frame (VP8's and
  VP9's are built by their `_new` calls, which then give 0).
- **Values.** Every function returns an `i64`, but those that give a text, `dr_err_name`, `h264_refusal_name`, `h265_err_name`, `h265_refusal_name`, `vp8_err_name` and `vp9_err_name`:
  theirs is a `cstring`, so that `println(dr_err_name(rc))` prints the words (0.9.8). A handle (decoder, encoder, frame,
  IVF reader) is a pointer, and 0 means none.
- **Errors.** A function that makes something returns it, or 0 with a `DR_ERR_*` code at `*out_err`. A function
  that does something returns `DR_OK` (0) or the code. The codes (`src/drishti.cyr`):

  | code | value | meaning |
  |---|---|---|
  | `DR_OK` | 0 | |
  | `DR_ERR_TRUNCATED` | 1 | the input ends before a field or payload completes |
  | `DR_ERR_BOUNDS` | 2 | a bad argument, or a field outside its range |
  | `DR_ERR_FORBIDDEN_BIT` | 3 | a forbidden or reserved bit set (an OBU header's `obu_forbidden_bit`, a NAL unit's `forbidden_zero_bit`) |
  | `DR_ERR_BAD_LEB128` | 4 | a leb128 longer than 8 bytes or past 32 bits (4.10.5) |
  | `DR_ERR_BAD_VLC` | 5 | a malformed variable-length code (a uvlc or Exp-Golomb overflow, no such codeword) |
  | `DR_ERR_BAD_HEADER` | 6 | a malformed container, OBU or NAL unit header: magic, sizes, ordering |
  | `DR_ERR_UNSUPPORTED` | 7 | a valid stream using something outside drishti's scope |
  | `DR_ERR_OVERSIZE` | 8 | a size past a sanity cap (a decompression bomb) |
  | `DR_ERR_OOM` | 9 | an allocation failed |
  | `DR_ERR_OTHER` | 99 | anything else |

  A null decoder or encoder, what the nine `_new` functions give when they fail, is refused and never followed (0.9.8):
  every call on one that returns a code returns `DR_ERR_BOUNDS`, the error accessors (`av1_decoder_error`,
  `h264_decoder_err`, `h264_encoder_err`, `h265_decoder_err`, `vp8_decoder_err`, `vp8_encoder_err`, `vp9_decoder_err`, `vp9_encoder_err`) included; one that makes something gives 0, with that code at `*out_err` where
  it has one; every other accessor gives 0, but those of an index, `h264_encoder_last_qp`, `vp8_encoder_last_q`, `vp9_encoder_last_q` and
  `vp9_encoder_last_ahead_q`, which give -1 as before a first picture (0 is an index). Frames, IVF readers and writers are not checked so.

  Each family has its own band of codes for errors that only it reports (`AV1_ERR_*`, `H264_ERR_*`, `H265_ERR_*`, `VP8_ERR_*`, `VP9_ERR_*`); the bands are
  listed in `src/drishti.cyr`. `dr_err_name(code)` is a code's name for a log, never 0: "unsupported feature" for 7,
  "AV1 error" and the like for a family's own.
- **Hostile input.** Every byte of a stream is checked before it is used. A stream that lies about a size, is
  truncated, or declares a huge frame is refused with an error, and never read out of bounds, crashed on or looped
  on. `make conformance` decodes libaom's invalid-stream corpus unit for unit as libaom does (one stream, where libaom
  and dav1d disagree, as dav1d does), and `make fuzz` mutates
  real streams. A stream that breaks a conformance requirement libaom and dav1d both refuse is refused with
  `AV1_ERR_BAD_FRAME`: an inter frame whose reference slots hold no frame, or a frame of another bit depth or chroma
  format; mismatched frame ids; a `show_existing_frame` of a frame that is not showable (0.8.12). Where the two
  decoders disagree, drishti decodes as dav1d does: a golomb prefix longer than 20 bits, a motion vector of 1 << 14,
  a frame larger than the sequence's maximum. For H.264 `make conformance-h264` holds 600 mutated streams to ffmpeg told
  to stop at any error, and for H.265 `make conformance-h265` 1,020 to HM, ffmpeg and libde265.
- **Damage.** No decoder here conceals: what breaks the syntax, a range or a rule drishti checks is an error, not a guess.
  But a stream of AV1, H.264, VP8 or VP9 carries no checksum, and damage that leaves it decodable is decoded. An H.265 stream may carry
  a hash of each picture, and `h265_decoder_set_check_hash` holds the pictures to it. One bit flipped in the coded picture
  data of a small stream, a new decode for each (`tests/docs.tcyr` holds the figures):

  | stream | flips | refused | other pictures, no error | no change |
  |---|---|---|---|---|
  | H.264, CAVLC, P slices (`cavlc-p-layers.264`): every bit | 7,752 | 4,851 | 2,890 | 11 |
  | H.264, CABAC, P slices (`cabac-p-weighted.264`): every bit | 7,384 | 7,311 | 48 | 25 |
  | H.265, P slices (`p-refs-amp.265`): every bit | 11,560 | 11,476 | 62 | 22 |
  | the same, its hashes asked for | 11,560 | 11,538 | 0 | 22 |
  | AV1 (`inter-6frame.ivf`, `srmin-24x24.ivf`): 400 bits of each, evenly spaced | 800 | 798 | 2 | 0 |
  | VP8 (`golden.ivf`): 4,000 bits, evenly spaced | 4,000 | 1,187 | 2,789 | 24 |
  | VP9 (`inter.ivf`), its frames' headers too: 4,000 bits, evenly spaced | 4,000 | 3,909 | 45 | 46 |

  (Every bit of the two AV1 streams, measured once: 106 of 26,352. CABAC with B slices is as CABAC with P: about 1 in
  140. VP8 ends no slice with a bit that must be there, and has next to no value that is forbidden: seven flips in ten are said
  by nothing. Of VP9's streams it goes by their size: over 16 small ones 90 bits in 100 are refused.) It is the formats' doing: of the pictures shown without an error, ffmpeg told to stop at any error shows the same
  for all 193 H.264 cases given to it, and `aomdec` and `dav1d` for all 106 of AV1. (A picture that is lost with its hash is
  not told by the hashes either.)

  **A frame of VP8 or VP9 that does not come is not said either.** Neither format numbers its frames. What follows is predicted from
  another picture than it should be, and comes out so, until something in it does not fit, or a key frame comes. Of streams made
  to survive a loss, as video calls send them (libvpx's error resilient mode), nothing ever does not fit. Each frame but the
  first left out, one at a time (`tests/docs.tcyr` holds the figures of the first five rows; the clips are libvpx's, 120 pictures with one key frame):

  | stream | left out | an error later on | other pictures, no error | the others as they were |
  |---|---|---|---|---|
  | VP8 (`golden.ivf`) | 8 | 2 | 5 | 1 |
  | VP8 (`altref.ivf`) | 24 | 7 | 10 | 7 |
  | VP9 (`inter.ivf`) | 7 | 6 | 0 | 1 |
  | VP9 (`altref.ivf`) | 23 | 22 | 0 | 1 |
  | VP9, error resilient (`resilient.ivf`) | 5 | 0 | 4 | 1 |
  | a clip in VP8, and in VP9 | 119, 119 | 102, 104 | 16, 14 | 1, 1 |
  | the same, error resilient | 119, 119 | 0, 0 | 118, 118 | 1, 1 |

  So who gets frames over a line that loses some must know it from there (RTP numbers its packets), and then call `vp8_decoder_reset` or
  `vp9_decoder_reset`: what comes is passed over up to the next key frame, which the sender is to be asked for
  (`vp8_encoder_force_key`, `vp9_encoder_force_key`; unless an interval is set, only the first picture and a new scene's are key frames). libvpx says no more of a loss.

  **What the H.264 decoder cannot know of at all**: the loss of pictures that are not references, however many
  (`frame_num` counts the others), of a whole number of MaxFrameNum reference pictures (16 at least), of the stream's
  last pictures, or, in a stream whose SPS allows gaps in `frame_num`, of reference pictures that nothing after them
  refers to (a temporal layer taken out: 8.2.5.2); an order count changed to another that is free, an IDR picture's to
  one that is not 0; a parameter set sent between two pictures that does not describe the slices after it; and a join of
  two encodes at a picture that is not an IDR picture. A transport that loses or damages bytes must say so itself. What H.265's shows and what
  it cannot is [a table](#where-an-h265-stream-does-not-come-whole).
- **Threads.** None, and not thread-safe: besides its tables, drishti keeps process-wide state (the arena and frame
  pool the current call allocates from, the encoder's trace counters), so every call into drishti comes from one
  thread at a time. Instances on that thread interleave freely: each decoder and encoder call switches to its own
  arena and pool and restores the caller's before it returns.
- **Memory.** Decoders and encoders allocate from arenas and frame pools of their own, sized by what they decode or
  code and reused from frame to frame ([ADR 0002](adr/0002-decoder-memory-frame-arena-and-pool.md),
  [ADR 0003](adr/0003-encoder-memory-the-decoders-arena-and-pool.md)). Nothing is freed one object at a time: an
  instance settles at a fixed footprint after its first few pictures: what its largest pictures need (while picture
  sizes keep growing, under twice that for AV1, about five times in the worst stream found for an H.264 decoder: ADR
  0002; an encoder's output buffer grows with its longest unit), however many OBUs, tiles or tile groups they carry; an encoder deciding scene
  cuts reaches it at the first cut trials it meets, which can come late in a clip (ADR 0003's amendment). **What a call returns is valid until the next
  call on the same instance**; to keep a picture copy it, with `dr_frame_copy` into a frame of your own that you use
  again, or with `dr_frame_clone`, which takes a new one from `alloc()` each time, for good (or for as long as an
  allocator of yours says: Your heap, below). Nothing drishti hands out is freed by the caller.
- **Your heap.** A program may send every `alloc()` to an allocator of its own for a while (`alloc_push(al)` …
  `alloc_pop()`, cyrius 6.7.19) and reuse that memory afterwards. drishti may be used inside such a scope (0.9.6):
  - its tables, built on first use, are the process's: they outlast the scope, and `alloc_reset()` too. They take one or
    two mappings of 2 MiB (two with AV1, one for the other families together);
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

A `DrFrame` holds 1 (monochrome) or 3 (Y, U, V) planes of 16-bit samples, so pictures of 8 to 12 bits share one
representation. Chroma planes carry the frame's subsampling: 4:2:0 is `subx = suby = 1`, 4:2:2 is `subx = 1,
suby = 0`, 4:4:4 is both 0.

| function | |
|---|---|
| `dr_frame_new(w, h, num_planes, subx, suby, bit_depth, border, &err)` | a new frame; `border` (0 to `DR_FRAME_MAX_BORDER`, 256) pads every plane edge (0 is fine for a caller's picture) |
| `dr_frame_new_within(most, w, h, room_w, room_h, num_planes, subx, suby, bit_depth, border, &err)` | the same with up to `most` samples a side, 65,536 (`DR_FRAME_WIDE_DIM`) at most, where `dr_frame_new` stops at 16384: for what VP9's encoder takes and its decoder may give. `room_w` and `room_h` are how large the planes are made: `w` and `h` once more |
| `dr_frame_width(f)`, `dr_frame_height(f)`, `dr_frame_num_planes(f)`, `dr_frame_bit_depth(f)`, `dr_frame_subx(f)`, `dr_frame_suby(f)` | its shape |
| `dr_frame_plane_width(f, p)`, `dr_frame_plane_height(f, p)`, `dr_frame_plane_stride(f, p)`, `dr_frame_plane_ptr(f, p)` | plane `p`'s visible size, its stride in samples, and the address of its sample (0, 0) |
| `dr_frame_get(f, p, x, y)`, `dr_frame_set(f, p, x, y, v)` | one sample (no bounds check: stay inside the plane) |
| `dr_frame_fill(f, p, v)` | every visible sample of plane `p` (not the border) |
| `dr_frame_plane_depth(f, p)` | plane `p`'s bits a sample: H.265 may code chroma with another depth than luma, which is `dr_frame_bit_depth`'s |
| `dr_frame_clone(f, &err)` | a copy of the visible samples in a new frame, the caller's for good; of any size a decoder gives |
| `dr_frame_copy(g, f)` | `f`'s visible samples and depths into `g`, a frame you have, which takes no memory (0.10.7): a player makes as many as it holds pictures, once. `DR_ERR_BOUNDS`, and `g` as it was, when its size, planes or subsampling are others: where sizes take turns, keep the frames of each for its return, for a new one is taken for good |

Samples are stored as little-endian `u16`: `load16(dr_frame_plane_ptr(f, p) + ((y * stride) + x) * 2)`. A frame
side past `DR_FRAME_MAX_DIM` (16384; VP9's decoder takes up to 65,536, by `dr_frame_new_within`) is `DR_ERR_OVERSIZE`; a border past `DR_FRAME_MAX_BORDER` (256) is `DR_ERR_BOUNDS`.

## What a file is (`src/drishti.cyr`, `src/nal.cyr`)

| function | |
|---|---|
| `dr_sniff(buf, len)` | `DR_SNIFF_IVF` for an IVF file (its first four bytes), `DR_SNIFF_ANNEXB` for an Annex B byte stream, H.264's or H.265's (a start code after any number of zero bytes), else `DR_SNIFF_UNKNOWN`. It looks at the front of the buffer only: a start code says nothing about what follows it |
| `dr_annexb_init(buf, len)`, `dr_annexb_next(scan, &unit, &size)`, `dr_annexb_err(scan)` | the NAL units of an Annex B byte stream, H.264's or H.265's: `DR_OK` and a unit inside `buf`, its header first, less the zeros behind it, or of 0 bytes where two start codes have nothing between them (pass over that one, as the decoders do); `DR_ANNEXB_END` when there is no more; `DR_ERR_BAD_HEADER` for a buffer with something in it and no start code. What stands before the first start code is passed over |
| `dr_rbsp_extract(buf, len, &rbsp, &rbsp_len)` | a unit's bytes behind its header (1 byte in H.264, 2 in H.265) without the emulation prevention, in a new buffer: what the parsers take |
| `dr_sniff_fourcc(buf, len)` | an IVF file's codec, its bytes 8 to 11 as a little-endian number: `DR_FOURCC_AV01`, `DR_FOURCC_VP80`, `DR_FOURCC_VP90` or any other; 0 for no IVF file, or one of under 12 bytes. `DR_FOURCC_AV01` is what `dr_ivf_writer_init` takes for AV1 |

## IVF (`src/ivf.cyr`)

IVF is the container libaom's and libvpx's tools read and write: a 32-byte header, then each frame (for AV1, one
temporal unit) behind a 12-byte header.

| function | |
|---|---|
| `dr_ivf_reader_init(buf, len, &err)` | a reader over a whole file in memory; `dr_ivf_reader_hdr(r)` is its header (`dr_ivf_hdr_width`, `_height`, `_fourcc`, `_tb_num`, `_tb_den`) |
| `dr_ivf_next_frame(r, &payload, &size, &pts)` | the next frame's payload, borrowed from the reader's buffer: `DR_OK`; `DR_IVF_END` (−1) at a clean end of the file; or a sticky error (`dr_ivf_reader_err(r)`: `DR_ERR_TRUNCATED`, `DR_ERR_OVERSIZE`) |
| `dr_ivf_writer_init(fourcc, w, h, tb_num, tb_den)`, `dr_ivf_write_frame(w, payload, size, pts)`, `dr_ivf_writer_finish(w, &len)` | a file built in memory; a `pts` counts ticks of `tb_num / tb_den` seconds: 1 and 30 for 30 pictures a second. It has 1 GiB at most (`DR_IVF_MAX_TOTAL`), half an hour of 5 Mbit/s: a frame that does not fit, or for which there is no memory, is `DR_ERR_OVERSIZE` or `DR_ERR_OOM`, and so is every later one (`dr_ivf_writer_err(w)`). The frames before it are not lost: `dr_ivf_writer_finish` gives the file up to there (0.11.10), and another writer takes the rest |

The frame count in an IVF header is advisory: the reader reads to the end of the buffer.

## Decoding AV1 (`src/av1_dpb.cyr`)

```cyrius
var err = 0;
var dec = av1_decoder_new(0);                      # 0: a fresh decoder with its own reference state
var r = dr_ivf_reader_init(file, file_len, &err);  # 0: no IVF file, or a header that lies; err says why
var tu = 0; var tu_len = 0; var pts = 0;
while ((r != 0) && (dr_ivf_next_frame(r, &tu, &tu_len, &pts) == DR_OK)) {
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

## Encoding AV1 (`src/av1_enc.cyr`)

```cyrius
var err = 0;
# qindex 100, blocks from 8x8, 64x64 superblocks, every decision
var enc = av1_encoder_new(100, AV1ENC_BLOCK_8X8, 0, 33554431, &err);
var k = 0;                                         # pictures: an array of count DrFrames (i64)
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
picture any conforming decoder outputs for it; pass 0 for `&recon` when it is not wanted (0.9.8), here and in the
one-shot calls.

| function | |
|---|---|
| `av1_encoder_set_qindex(enc, q)`, `av1_encoder_set_rc(enc, mode)` | the qindex between pictures; the mode: `AV1ENC_RC_FIXED` (the default), `_Q` (libaom's AOM_Q ladder), `_VBR`, `_CBR`, `_CQ` (these three only once `av1_encoder_set_bitrate` has set a target: before, `DR_ERR_BOUNDS`) |
| `av1_encoder_set_bitrate(enc, bps, fps_num, fps_den)`, `av1_encoder_set_q_range(enc, qmin, qmax)`, `av1_encoder_set_frames_left(enc, n)` | the rate controller's target (`bps` bits a second at `fps_num / fps_den` pictures a second, each 1..2^20; the bits a picture, `bps * fps_den / fps_num`, from 1 to 2^40, else `DR_ERR_BOUNDS` with the encoder as it was), its qindex range, and the pictures to come |
| `av1_encoder_set_buffer(enc, size_ms, initial_ms)` | CBR's buffer (6000 and 4000 until set) |
| `av1_encoder_set_key_interval(enc, n)`, `av1_encoder_force_key(enc)`, `av1_encoder_last_key(enc)` | key frames: an interval (0, none after the first), one forced, and whether the last picture was one (a container's sync sample) |
| `av1_encode_ivf(srcs, count, q, block_size, sb128, decide, &len, recons, &err)`, `av1_encoder_encode_ivf(enc, srcs, count, &len, recons, &err)` | a whole clip as a standalone IVF file, picture k at pts k: 30 pictures a second, or the frame rate given to `av1_encoder_set_bitrate` |
| `av1_encode_keyframe(src, q, block_size, sb128, decide, &len, &recon, &err)`, `av1_encode_keyframe_ivf(...)` | one picture as a key frame |
| `av1_encoder_count(enc)`, `av1_encoder_rc_trial(...)`, `av1_encoder_rc_recodes(enc)`, `av1_encoder_rc_recode(...)`, `av1_encoder_cut_trial(...)`, `av1_encoder_ibc_trial(...)`, `av1_encoder_intra_cells(...)` | what the encoder did that no stream shows: the rate controller's trial and recodes, a scene cut's and intra block copy's two attempts |

A refused call leaves the encoder as it was: a bad argument, a sample above the bit depth, a picture out of the first
one's format, a first picture no sequence header or key frame header can be made for, or an allocation failure before
the frame is coded (its frame header, its global motion estimate: `DR_ERR_OOM`, reported and not latched). That
includes what `av1_encoder_rc_recodes` / `av1_encoder_rc_recode`, `av1_encoder_last_ibc` and `av1_encoder_ibc_trial`
report about the last picture coded, and a retry codes the picture as if the refused call had not been made.
`av1_encoder_encode_ivf` checks every picture of a clip first (present, in its bit depth, in the format), so a clip it
refuses for its pictures leaves the encoder as it was, its rate controller not left told the clip's length (0.8.12).
Its first picture is a key frame whatever the encoder coded before, so every clip through one encoder is a file a
decoder opens (0.9.8). A clip that runs out of memory after pictures of it were coded is lost whole; unless the error
latched, the encoder goes on: the pictures to come are as many as before the call, and the same call again codes the clip.
The bits of the lost pictures stay counted: under a target the next clip is coded over or under it by as much.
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

## Decoding H.264 (`src/h264_dec.cyr`)

```cyrius
var err = 0;
var dec = h264_decoder_new();
var at = 0; var used = 0; var rc = DR_OK;
while ((rc == DR_OK) && (at < len)) {              # buf[0..len): an Annex B byte stream, or whole NAL units of one
    rc = h264_decoder_push_annexb(dec, buf + at, len - at, &used);
    at = at + used;                                # it stops where pictures are ready: take them, then go on
    var pic = h264_decoder_output(dec);
    while (pic != 0) { consume(pic); pic = h264_decoder_output(dec); }
}
h264_decoder_flush(dec);                           # the stream ends: the last picture finishes, the others come
var last = h264_decoder_output(dec);
while (last != 0) { consume(last); last = h264_decoder_output(dec); }
```

| function | |
|---|---|
| `h264_decoder_new()` | a streaming decoder, or 0 when memory runs out |
| `h264_decoder_push_annexb(dec, buf, len, &used)` | the NAL units of an Annex B buffer in order, until one leaves a picture ready, one fails, or the buffer ends: `used` is how far it came, always a whole unit, and on an error (0.10.7) where to go on after a reset: behind the unit that failed, or, where a slice showed macroblocks of the picture before it to be missing, behind that picture. A buffer ends on a unit's end: a unit cut in two is two damaged ones, and a buffer that begins with the rest of one, or inside a start code, is an error behind a picture's slice (`DR_ERR_BAD_HEADER`, 0.10.7; until then that rest was passed over in silence), but not at the start nor directly behind a flush, where another stream may begin: there what stands in front of the first start code is passed over, a picture with it when its own was cut. Two start codes with nothing between them are none. Of input that arrives in pieces push what stands before the last start code, and keep the rest ([the guide's `feed`](guides/getting-started.md#walkthrough-h264-that-arrives-in-pieces)) |
| `h264_decoder_push(dec, nal, len)` | one NAL unit, its header byte first, no start code, emulation prevention bytes still in (an MP4 sample's units, their length fields taken off; its parameter sets pushed first the same way) |
| `h264_decoder_output(dec)` | the next picture in output order, cropped, or 0. Valid until the next `h264_decoder_output`, push, flush or reset. Not to be written to: later pictures may be predicted from it |
| `h264_decoder_output_poc(dec)` | its picture order count |
| `h264_decoder_flush(dec)` | the stream ends here: the last picture is finished and every waiting one is ready. After it a new stream may be pushed |
| `h264_decoder_reset(dec)` | a decoder as new, for a seek or after an error, keeping its memory and its size limit. It forgets the parameter sets too: see Where a decode starts |
| `h264_decoder_sps(dec)` | the sequence parameter set the last slice decoded was under, 0 before the first; valid until the next push (0.9.8). What it says is read by the functions below, which need one: test for 0 first |
| `h264_decoder_set_frame_size_limit(dec, samples)` | refuse a picture of more luma samples as coded, `DR_ERR_OVERSIZE` (0, the default: the standard's own limit, 139,264 macroblocks) |
| `h264_decoder_err(dec)`, `h264_decoder_refusal(dec)`, `h264_refusal_name(r)` | the error that stopped it, and for `DR_ERR_UNSUPPORTED` which feature: a number and its name (a C string, for `println`). With `dec` 0 every call that returns a code gives `DR_ERR_BOUNDS`, `h264_decoder_err` too, and the others 0 (0.9.8) |

| of an SPS `s` | |
|---|---|
| `h264_sps_width(s)`, `h264_sps_height(s)` | the picture size, cropped: what `h264_decoder_output`'s pictures have |
| `h264_sps_timing_info_flag(s)`, `h264_sps_time_scale(s)`, `h264_sps_num_units_in_tick(s)`, `h264_sps_fixed_frame_rate(s)` | the frame rate, when the flag is 1: `time_scale / (2 * num_units_in_tick)` pictures a second |
| `h264_sps_aspect_ratio_idc(s)`, `h264_sps_sar_width(s)`, `h264_sps_sar_height(s)` | the shape of a sample: a row of Table E-1, listed below, or 255 and then the two numbers (0 otherwise); 0 when the stream does not say |
| `h264_sps_video_full_range(s)`, `h264_sps_colour_primaries(s)`, `h264_sps_transfer_characteristics(s)`, `h264_sps_matrix_coefficients(s)` | the range (1 full) and the colours, as Tables E-3 to E-5 number them; 0 and 2, 2, 2 (unspecified) when the stream does not say |
| `h264_sps_profile_idc(s)`, `h264_sps_level_idc(s)`, `h264_sps_max_num_reorder_frames(s)`, `h264_sps_max_dec_frame_buffering(s)` | what it declares; the last two are -1 when it does not |

Table E-1's shapes, width to height: 1 is 1:1, 2 12:11, 3 10:11, 4 16:11, 5 40:33, 6 24:11, 7 20:11, 8 32:11, 9 80:33,
10 18:11, 11 15:11, 12 64:33, 13 160:99, 14 4:3, 15 3:2, 16 2:1.

Output comes behind decoding: at a change of sequence the SPS can be the new one while pictures of the old one still come.

**What it decodes** (0.9.3): progressive, 8-bit, 4:2:0 streams of Constrained Baseline, Main and High: I, P and B
slices, CAVLC and CABAC, both transform sizes, scaling matrices, weighted prediction, long-term references. Every
picture of the 102 JVT conformance streams within that is JM's, bit for bit. **What it refuses**, on purpose, with
`DR_ERR_UNSUPPORTED` at the first slice that needs it, and a name: `interlaced`, `bit-depth` (above 8), `chroma-format`
(anything but 4:2:0), `lossless`, `fmo`, `aso`, `redundant`, `sp-si`, `data-partition`. It goes by the feature, not by
`profile_idc`. Of an MVC or SVC stream it decodes the base layer.

**Where a decode starts.** At an IDR picture (`nal_unit_type` 5), after the SPS and the PPS it names: for a new decoder
and for one reset alike. To seek, reset, push the parameter sets again, then the units from an IDR picture on:
`dr_annexb_init`, `dr_annexb_next` and `h264_nal_hdr_parse` walk a stream's units and give their types, as in the
guide's [`stream_size`](guides/getting-started.md#walkthrough-the-size-an-h264-stream-shows). A first slice of another
type is `H264_ERR_BAD_REF` (0.9.8), and without its parameter sets any slice is `H264_ERR_MISSING_PS`. The recovery
point of an open GOP, or of a stream refreshed by Intra macroblocks, is therefore no place to start: a stream whose only
IDR picture is its first can only be played from there. A flush keeps the references, and what follows it may be any
picture.

**When a picture comes.** In output order, by the standard's bumping (C.4.5.3): a picture is finished when the next
one's first slice arrives, and comes out once the buffer is full, at an IDR picture (or an mmco 5; but see below), or at
a flush. So after n access units at least the first n - 1 - `max_dec_frame_buffering` pictures are out: n - 2 with one
reference, and where the number is 0 as well, for the buffer holds a picture all the same (C.2), unless every picture is
an IDR one. Where it reads -1 the standard infers it (E.2.1): 0 for an intra profile, all IDR pictures, else as many
frames as the level holds, at most 16. Some streams code a number smaller than their reordering needs and
`max_num_reorder_frames` right: where an SPS codes the second, a picture the buffer gives up waits until more than that
many do (0.9.8), as in ffmpeg (count with the larger of the two numbers). A conforming stream's pictures wait as well,
up to that many access units longer than C.4.5.3 has them, and come in the same order. `h264_decoder_flush` after each
access unit gives each picture at once and keeps the references: right for a stream without reordering, such as
drishti's own encoder's, and for no other.

**A picture order count the standard forbids** is no error by itself. Pictures that share one come in decoding order (an
encoder that never sets it), and pictures whose counts fall below one already shown come in the order the buffer gives. A
B slice is refused, `H264_ERR_BAD_REF`, when two of its reference frames have the same count, or one has the slice's own,
and its lists depend on which comes first.

**Streams joined end to end** decode as one (0.9.8): each part begins with its parameter sets, which end the picture
before them even when the next slice header repeats that picture's, as two encoders' first IDR pictures do. The same
holds with nothing between the pictures (an MP4 track whose parameter sets are kept apart, every sample an IDR picture
of one `idr_pic_id`), but for one case: a picture whose first slice unit is byte for byte the one before's is taken for
that unit sent twice, and refused. Push an access unit delimiter between samples where that can happen. (Sent again with
other bytes, a slice at macroblock 0 after a whole picture is taken for another picture.)

**Errors stay.** A unit that fails or is refused stops the decoder: every later push returns the same code. A flush then
gives the pictures proven to come before the stop, by the stream's own `max_num_reorder_frames` and
`max_dec_frame_buffering` (one that codes the second too small may lack a picture among them), and
`h264_decoder_reset` begins again: push the parameter sets first, for it has forgotten them. Then, with `h264_decoder_push`,
go on with the next unit; but behind `H264_ERR_MISSING_MB` with the same slice once more: it is the next picture's first, and
was not decoded. A caller that never
takes its pictures is stopped with `DR_ERR_OVERSIZE` when 64 are ready, or when those ready hold more than 835,584 macroblocks, the
most one push can leave (0.9.8): never one that takes them after each access unit. Memory settles with the picture size
(the MEMORY paragraph of `src/h264_dec.cyr`). A hostile stream of a few hundred bytes may ask for the standard's largest
pictures: set a limit where that matters.

**Pictures a stream drops.** An IDR picture whose `no_output_of_prior_pics_flag` is 1 drops the pictures still waiting
when it comes, up to 16 of them, and nothing says so: C.4.4 has it so (ffmpeg shows them). A flush before its first slice
keeps them.

## Encoding H.264 (`src/h264_enc.cyr`)

```cyrius
var err = 0;
var enc = h264_encoder_new(26, H264ENC_DECIDE_ALL, &err);     # QP 26, every decision
h264_encoder_set_frame_rate(enc, 30, 1);                       # before the first picture
h264_encoder_set_key_interval(enc, 120);
h264_encoder_set_bitrate(enc, 2000000);                        # a target: leave both lines out for a fixed QP
h264_encoder_set_rc(enc, H264ENC_RC_VBR);
var k = 0;                                                     # pictures: an array of count DrFrames (i64)
while (k < count) {
    var au_len = 0; var recon = 0;
    var au = h264_encoder_encode(enc, pictures[k], &au_len, &recon, &err);
    if (au == 0) { break; }                                    # err says why; a failure while coding is sticky
    write_access_unit(au, au_len);                             # au and recon are valid until the next call
    k = k + 1;
}
```

`h264_encoder_new(qp, decide, &err)`: `qp` is 0..51, `decide` what the encoder weighs, by rate and distortion, bits of:

| bit | decision |
|---|---|
| `H264ENC_DECIDE_I16` 1, `_I4` 2, `_CHROMA` 4 | the Intra_16x16 mode; Intra_4x4 with each block's mode; the chroma mode |
| `H264ENC_DECIDE_P` 8 | P pictures between the key frames: skip, or a motion search to quarter samples over whole macroblocks. Without it every picture is a key frame |
| `H264ENC_DECIDE_PART` 16, `_SUB` 32 | 16x8, 8x16 and 8x8 partitions (needs 8), and those cut to 4x4 (needs 16) |

0 decides nothing: the plainest intra stream. **`H264ENC_DECIDE_ALL` (63) decides everything**, and takes about five times
the time of 8.

`h264_encoder_encode(enc, src, &len, &recon, &err)` codes the next picture: 8-bit, 4:2:0, both sides even, every one the
size of the first. It returns the access unit, Annex B, a key frame's with its SPS and PPS in front, and at `*recon`
(pass 0 when it is not wanted) the picture any conforming decoder shows for it. `src` may be the last call's `recon`.

| function | |
|---|---|
| `h264_encoder_set_frame_rate(enc, num, den)` | pictures a second, at most 300: the level is chosen for it, the VUI says it, a target is counted by it. Before the first picture; 30 for the level and a target when never called |
| `h264_encoder_set_refs(enc, n)` | reference pictures, 1 (the default) to 8, each searched. Before the first picture |
| `h264_encoder_set_qp(enc, qp)`, `h264_encoder_set_deblock(enc, on, alpha, beta)` | from the next picture on: the QP, and the loop filter with its two offsets (-6..6) |
| `h264_encoder_set_key_interval(enc, n)`, `h264_encoder_force_key(enc)`, `h264_encoder_last_key(enc)` | key frames, as AV1's: an interval (0, none after the first), one forced, and whether the last picture was one |
| `h264_encoder_set_bitrate(enc, bps)`, `h264_encoder_set_rc(enc, mode)` | rate control (0.9.7): a target of 300 bits to 800 Mb a second, then the mode: `H264ENC_RC_FIXED` (the default), `_VBR` (the target over the clip: what still pictures save, the next ones may spend), `_CBR` (through a buffer), `_CQ` (the target, never below the encoder's QP). Set the target before the first picture: the level is chosen to allow it, and later one past the level's MaxBR is refused (64 kb/s at level 1). Both may change between pictures; CBR's buffer keeps the bits it holds, up to its new size |
| `h264_encoder_set_qp_range(enc, qmin, qmax)`, `h264_encoder_set_frames_left(enc, n)`, `h264_encoder_set_buffer(enc, size_ms, initial_ms)` | the QPs it may choose; how many pictures are to come, told once (it counts down itself), which makes a short clip meet its target; CBR's buffer (6000 and 4000 until set) |
| `h264_encoder_level(enc)`, `h264_encoder_last_qp(enc)`, `h264_encoder_mbs(enc, k)`, `h264_encoder_count(enc)`, `h264_encoder_err(enc)` | the stream's `level_idc`; the last picture's QP (-1 before the first) and its macroblocks by kind; the pictures coded; the sticky error |
| `h264_encoder_over_level(enc)`, `h264_encoder_last_bare(enc)` | the pictures that took more bits than the level allows; whether the last one was coded with nothing in it (below) |
| `h264_encoder_rc_trial(...)`, `h264_encoder_rc_recodes(enc)`, `h264_encoder_rc_recode(...)` | what rate control tried that no stream shows |

**The stream** is Constrained Baseline: one CAVLC slice a picture, every picture a reference, output in coding order.
`level_idc` is the lowest that holds the picture size, the frame rate, the references and the target. ffmpeg, openh264 and
drishti decode it to the reconstruction, sample for sample (`make conformance-h264`; openh264 takes no level 6).

**The level's limits on bits** (A.3.1: MaxBR, MaxCPB, MinCR) hold for every picture rate control codes, and for the whole
stream when it codes from the first. A picture that would break one is coded again at a higher QP, past `qmax` when the
range has none that fits; and one that still would at QP 51 is coded *bare*: a P picture as the one before it again, a
key frame grey. `_CBR` treats its own buffer the same way for P pictures; a key frame that fits the level and not the
buffer is kept, and the pictures after it pay. At a fixed QP, a target set or not, nothing is promised:
`h264_encoder_over_level` says how many pictures broke a limit. The stream
carries no HRD parameters or SEI messages.

**What it does not do**: B pictures, CABAC and the 8x8 transform (Constrained Baseline has none), scene cuts of its own (a
new scene is a P picture of Intra macroblocks until `h264_encoder_force_key`), lookahead, a QP for each macroblock,
several slices or threads. It says nothing of the sample aspect ratio, the range or the colours, and has no setter for them:
a transcode has to carry what `h264_decoder_sps` gives beside the stream (AV1's encoder is the same). Refused calls leave the encoder as it was, `DR_ERR_BOUNDS`; a picture no level holds is
`DR_ERR_OVERSIZE`; a failure while a picture is coded is sticky. At equal quality it needs about a quarter fewer bits than
openh264's encoder and 4% to 12% fewer than x264 at `medium`, at 46 times x264's CPU time ([`docs/benchmarks.md`](benchmarks.md)).

## Decoding H.265 (`src/h265_dec.cyr`)

Main and Main 10 whole since 0.10.3: every conformance stream of version 1 comes out to its published MD5. Its loop is H.264's; its flush
is not, for it ends the stream ([When a picture comes](#when-an-h265-picture-comes)):

```cyrius
var dec = h265_decoder_new();
var at = 0; var used = 0; var rc = DR_OK;
while ((rc == DR_OK) && (at < len)) {              # buf[0..len): an Annex B byte stream, or whole NAL units of one
    rc = h265_decoder_push_annexb(dec, buf + at, len - at, &used);
    at = at + used;
    var pic = h265_decoder_output(dec);
    while (pic != 0) { consume(pic); pic = h265_decoder_output(dec); }
}
rc = h265_decoder_flush(dec);                      # what stopped it, or what the stream's end showed
var last = h265_decoder_output(dec);
while (last != 0) { consume(last); last = h265_decoder_output(dec); }
```

| function | |
|---|---|
| `h265_decoder_new()` | a streaming decoder, or 0 when memory runs out |
| `h265_decoder_push_annexb(dec, buf, len, &used)` | the NAL units of an Annex B buffer in order, until one leaves a picture ready, one fails, or the buffer ends: `used` is how far it came, and on an error where to go on ([below](#where-an-h265-stream-does-not-come-whole)). A buffer ends where a unit does, and the next begins with a start code: one that was cut within a unit, or within a start code, is an error, but not before a decode has begun (at the start, behind a flush): there what stands in front of the first start code is passed over, the first picture with it when its own was cut; but a buffer that holds something and no start code at all, the rest of a cut unit alone say, is `DR_ERR_BAD_HEADER` there too: go on as behind any error. Of input that arrives in pieces push what stands before the last start code, and keep the rest, as [the guide's `feed`](guides/getting-started.md#walkthrough-h264-that-arrives-in-pieces) does |
| `h265_decoder_push(dec, nal, len)` | one NAL unit, its two header bytes first, no start code, emulation prevention bytes still in (an MP4 sample's units, their length fields taken off; the track's parameter sets first, the same way) |
| `h265_decoder_output(dec)`, `h265_decoder_output_poc(dec)` | the next picture in output order (C.5.2), cropped, or 0, and its picture order count. Call it after each push until it gives 0: a caller that leaves its pictures there is stopped, `DR_ERR_OVERSIZE`, when 64 are ready or those ready hold more samples than 17 of the largest (18 of one size); the unit that met this was not read, and `used` is behind it, so to pause stop pushing. Its samples are 16 bits wide whatever their depth, which `dr_frame_plane_depth(pic, p)` gives for each plane: 8 to 10 bits, and chroma's may be another than luma's. Valid until the next `h265_decoder_output`, push, flush, resume or reset. Read it, do not write to it: later pictures may be predicted from its samples, which are not copied |
| `h265_decoder_set_tag(dec, tag)`, `h265_decoder_output_tag(dec)` | a number of yours, a sample's time say, for each picture that begins from then on, and that of the picture `h265_decoder_output` gave last (0.10.7); 0 at first and behind a reset. Push a sample at a time, each under its tag: the pictures of one buffer have the same. Go by it and not by counting: a picture may be decoded and never come out, or never be decoded (leading pictures where a decode starts, `pic_output_flag` 0, `no_output_of_prior_pics_flag`, those that wait when an end of sequence comes before a CRA picture, a sub-layer not asked for) |
| `h265_decoder_end_picture(dec)` | the picture pushed last is whole: it is finished at once and not when the next one begins, and the stream goes on (0.10.7) |
| `h265_decoder_flush(dec)` | the stream ends here: the last picture is finished, and every one that waits is ready. What is pushed after it begins with an IRAP picture; the parameter sets stay. It returns the decoder's error, or what `h265_decoder_passed` says |
| `h265_decoder_passed(dec)` | what is missing though nothing stopped the decoder, `DR_OK` for nothing (0.10.7): `H265_ERR_NO_IRAP` while no picture came that a decode can begin with, `H265_ERR_MISSING_PS` when one came whose parameter sets were not there (push an MP4 track's first), `H265_ERR_PICTURE_LOST` when the stream shows that a picture is missing which none of those that come needed. The flush says it once and forgets it, and `h265_decoder_err` stays `DR_OK` |
| `h265_decoder_resume(dec)` | go on in the same stream behind an error, from its next IRAP picture on (0.10.7): the error and the pictures are forgotten, the parameter sets stay |
| `h265_decoder_reset(dec)` | a decoder as new for another stream, with its memory, its size limit, its highest sub-layer and whether it checks hashes. It forgets the parameter sets too, which many streams send once, at their start |
| `h265_decoder_sps(dec)` | the sequence parameter set of the picture begun last, 0 before the first; valid until the next push. What it says is read by the functions below, which need one: test for 0 first |
| `h265_decoder_time_scale(dec)`, `h265_decoder_tick(dec)` | the first over the second is the clock ticks a second the stream counts by, from its SPS or its VPS; both 0 when neither says. That is the pictures a second of as good as every stream; one may say that a picture lasts several ticks (`elemental_duration_in_tc_minus1`, `vui_num_ticks_poc_diff_one_minus1`), which is not read |
| `h265_decoder_set_frame_size_limit(dec, samples)` | refuse a picture of more luma samples as coded, `DR_ERR_OVERSIZE`; 0, the default, for 142,606,336, the largest of any level that has a limit (7.2); a stream of level 8.5 may be larger, and wants a higher one. Whatever the limit, a picture of more than 16384 samples on a side (`DR_FRAME_MAX_DIM`) is `DR_ERR_OVERSIZE` at its SPS, though levels 6 and up allow more (A.4.1: 16,888 at 6 to 6.2, 25,328 at 6.3, 33,776 at 7 to 7.2). It bounds the decoder's memory: less than 245 bytes for each sample of it, 528 for each of a row, four times the longest NAL unit, and 2 MB, for a caller that takes its pictures after each push until there are none ([ADR 0002](adr/0002-decoder-memory-frame-arena-and-pool.md)); 1920x1088 is 523 MB at the very worst and 111 MB with a full buffer. Set it for streams you do not trust: a few KB may ask for the largest picture. It bounds the time as well: a picture costs by its samples, whatever its bytes: a skipped one of 1920x1088 is some 20 bytes and a thirtieth of a second, or, of units of 8x8 with SAO and weights, under 300 bytes and two to three times that; at the default limit 450 bytes take two seconds. A stream that asks for a picture buffer larger than any level's (855,638,016 luma samples, 2.57 GB) is refused so whatever the limit, and one whose pictures keep more than it asked for is `H265_ERR_BAD_SLICE` |
| `h265_decoder_set_highest_tid(dec, tid)` | decode the temporal sub-layers 0 to `tid` alone (HighestTid), for fewer pictures at less work; 6, the default, for all. A stream has `h265_sps_max_sub_layers_minus1(s) + 1` of them, by its SPS. A lower choice holds from the next picture that begins (0.10.7), a higher one from the next sequence, at once before the first picture and behind a flush: in a stream of open GOPs, whose CRA pictures begin none, flush in front of an IRAP picture to go back up. A reset leaves it. `DR_ERR_BOUNDS` outside 0 to 6 |
| `h265_decoder_set_check_hash(dec, on)`, `h265_decoder_output_checked(dec)`, `h265_decoder_hashes_checked(dec)` | on 1, hold every picture to the hash its encoder sent behind it, if it did (an MD5, a CRC or a checksum a component, D.3.20); 0, the default, does not look. A picture that is another is `H265_ERR_PICTURE_HASH` and does not come out: damage that nothing else in the stream shows. Whether the picture `h265_decoder_output` gave last was held to one: 0 when the stream has none of it, so ask before you rely on it. And how many were since the last reset, some of which may never come out. When an error comes before the last picture's hash, in a stream that had some, a flush leaves that picture out. Two different ones of a kind behind one picture are the same error: another picture was lost between them. A reset leaves the choice. x265 4.4 writes wrong CRCs (`--hash 2`) in chroma for pictures of more than one row of CTBs, and at times wrong hashes of every kind: for P and B pictures one CTB wide (64 samples or fewer), and with scaling lists from a file. Decode a stream of its that gives `H265_ERR_PICTURE_HASH` again without the check before you call it damaged |
| `h265_decoder_err(dec)`, `h265_decoder_refusal(dec)`, `h265_err_name(e)`, `h265_refusal_name(r)` | what stopped it, and for `DR_ERR_UNSUPPORTED` which feature |

| of an SPS `s` | |
|---|---|
| `h265_sps_width(s)`, `h265_sps_height(s)` | the picture size, cropped: what `h265_decoder_output`'s pictures have |
| `h265_sps_bit_depth_luma(s)`, `h265_sps_bit_depth_chroma(s)`, `h265_sps_max_sub_layers_minus1(s)` | the depths, and the temporal sub-layers less one |
| `h265_sps_sar_width(s)`, `h265_sps_sar_height(s)` | the shape of a sample, Table E.1 already looked up; 0 and 0 when the stream does not say (0.10.7) |
| `h265_sps_video_full_range(s)`, `h265_sps_colour_primaries(s)`, `h265_sps_transfer_characteristics(s)`, `h265_sps_matrix_coefficients(s)`, `h265_sps_chroma_sample_loc(s)` | the range (1 full), the colours as Tables E.3 to E.5 number them, and where chroma's samples lie (Figure E.1); 0, then 2, 2, 2 (unspecified), and 0 when the stream does not say (0.10.7) |
| `h265_sps_field_seq(s)` | 1: each picture is one field, half its frame's height, and comes out as one; the clock then counts fields. Which of the two it is stands in a message that is not read (0.10.7) |
| `h265_ptl_profile_idc(p)`, `h265_ptl_tier_flag(p)`, `h265_ptl_level_idc(p)`, `p` being `h265_sps_ptl(s)` | what it declares: the profile, the tier (1 High) and 30 times the level |

Output comes behind decoding: at a change of sequence the SPS can be the new one while pictures of the old one still come.

**What it decodes**: 4:2:0 of 8 to 10 bits with the tools of Main, Main Still Picture and Main 10, tiles, wavefronts and
dependent slice segments among them, and every temporal sub-layer or those the caller asks for; of a stream with layers the
base layer (a flush says `H265_ERR_NO_IRAP` of one that has no picture there). **What it refuses**, by name: `chroma-format`,
`bit-depth` (above 10), `range-extension`, `screen-content`, `profile-space`. It goes by the tool, not by the profile.

**What a stream may get wrong.** The standard forbids much that no sample rests on. A breach of it is an error here all the
same, for where something was lost such a rule is often the only sign of it. A start code that was hit leaves the next unit
behind a slice's stop bit (`H265_ERR_BAD_DATA`). Where two IDR pictures lost the halves that met, only the delimiter between
them tells (`H265_ERR_MISSING_CTB`). Where the SPS of another encode was lost, its pictures keep more than the old one's buffer
holds, or are of a sub-layer it does not have (`H265_ERR_BAD_SLICE`). A parameter set that cannot be read may be the one that
changed, under a number that was hit too (its own error, at once). HM, ffmpeg or libde265 play such streams, with wrong pictures
and no error. Let pass, for no loss shows in them: a VPS that cannot be read; values of the VUI and of the HRD parameters; a TSA
or STSA picture of TemporalId 0; one picture more than the SPS's buffer holds, waiting or kept together, as x265's streams of
three temporal layers have; and `diff_cu_qp_delta_depth` past the coding blocks' sizes, which x265 writes. A VPS, an SPS, an IRAP
picture or an end of sequence or bitstream above sub-layer 0 is `H265_ERR_TEMPORAL_ID`; a PPS may be of any.

### When an H.265 picture comes

In output order (C.5.2.2), once it is finished: when the next one's first slice segment arrives, so at least one access unit
late; or at an access unit delimiter, an end of sequence or bitstream, or the flush. Where access units arrive whole, push one,
its suffix SEI units with it, and then `h265_decoder_end_picture`: it is finished at once, and of a stream without reordering it
comes out. (A hash that is pushed behind that call is `H265_ERR_PICTURE_HASH` when hashes are checked, a slice segment
`H265_ERR_BAD_SLICE`.) Do not flush for this, as one may in H.264: here a flush ends the stream, its references are gone, and every
picture behind it is passed over up to an IRAP picture: `h265_decoder_passed` and the next flush say so (`H265_ERR_NO_IRAP`)
until that one comes, and nothing does from then on.

**To seek**, call `h265_decoder_resume`: the pictures are forgotten, and an error if one had stopped the decoder. (A flush does
not do for it: a picture that has begun and has slices to come is incomplete there, `H265_ERR_MISSING_CTB`, and that stays, as
any error from before does.) Push again the VPS, SPS and PPS units that stand last before the picture in the stream, for those
the decoder has are the ones that came last, which may be another part's; then push the units from an IRAP picture on. What
finds them: `dr_annexb_init`, `dr_annexb_next` and `h265_nal_hdr_parse(nal, len, &type, &layer, &tid)`;
`H265_NAL_VPS_NUT`, `H265_NAL_SPS_NUT`, `H265_NAL_PPS_NUT`; `h265_nal_is_irap(type)` with layer 0, and the highest bit of a slice
segment's third byte for a picture's first.

### Where an H.265 stream does not come whole

What comes out, what says that something is missing, and whether the decoder goes on (0.10.7). *Said* is what `h265_decoder_passed`
gives from then on and the next flush returns, once: it stops nothing. An error comes from the push, or from the flush when it is
the last picture's, and stays. Whatever comes out is right, but in the rows in *italics*, where only the hashes tell
(`h265_decoder_set_check_hash`): ask for them where runs of pictures may be lost.

| the stream | what comes | said, or the error |
|---|---|---|
| **A decode begins** (the start, or behind a flush, a reset or a resume) at an IDR, BLA or CRA picture | from that picture on, without the leading pictures that refer to what was before it (RASL, 8.1.3) | nothing |
| at another picture | from the next IDR, BLA or CRA picture on | nothing; `H265_ERR_NO_IRAP` while none has come |
| at an IRAP picture whose SPS or PPS is not there (without its VPS the clock alone is missing) | from the next one on that has them | said: `H265_ERR_MISSING_PS` |
| **An end of sequence** (EOS), then an IRAP picture | a new sequence. A CRA picture drops the pictures that wait for their turn, as C.5.2.2 has it: flush in its place, or before it, for those | nothing |
| an IDR or BLA picture whose `no_output_of_prior_pics_flag` is 1 | a new sequence; the pictures that wait are dropped, as the stream asks | nothing |
| an end of sequence, then another picture | what was before | error: `H265_ERR_BAD_SLICE` |
| **Another SPS** at an IDR or BLA picture | everything | nothing |
| at a CRA picture, of another content than before | everything but its RASL pictures: it is taken for another stream's | said, if it has some: `H265_ERR_PICTURE_LOST` |
| at a CRA picture, whose short-term reference picture sets alone differ (x265 `--multi-pass-opt-rps`) | everything | nothing |
| at any other picture, if only its clock or its level differs: it is another stream's | what was before | error: `H265_ERR_SPS_CHANGED` |
| **Two streams joined** at an IRAP picture, no end of sequence between | all of the first, then the second as where a decode begins | said, if RASL pictures were left out: `H265_ERR_PICTURE_LOST` |
| *joined at a CRA picture under the same SPS, ahead of all that was shown, and pictures of the order counts it needs are there* | *everything, the RASL pictures made of the other stream's* | *nothing* |
| *joined at one whose RADL pictures are not ahead of all that was shown, though it is; or that has the order count of a picture kept and never shown* | *everything, but the two streams' pictures in one order, by their counts; or what was before, when two have the same* | *nothing; or error: `H265_ERR_BAD_SLICE`* |
| **A picture is lost** that no other refers to | the others | nothing: no stream shows it |
| that a leading (RASL) picture refers to, one of its own kind too | the others, without that CRA picture's RASL pictures from there on | said: `H265_ERR_PICTURE_LOST` |
| that a later picture might have referred to (its reference picture set has it), and does not | the others | said: `H265_ERR_PICTURE_LOST` |
| that a later picture refers to | those before that one | error: `H265_ERR_MISSING_REF`; behind an IDR picture that is lost also `H265_ERR_BAD_SLICE`, when the next one's order count is still in the buffer |
| *an IDR or BLA picture is lost with so many others that those behind find pictures of the order counts they refer to in the sequence before: in closed groups of one length about as many as a group has, from almost any place but a group's start; or an IDR picture alone, directly behind a picture of the same order count; or, in any stream, as many pictures as an order count goes round (16 under 4 bits)* | *the others, those that refer to one that is gone made of the one that is there, and not always in order* | *nothing, or an error later* |
| *a parameter set that was sent again under its number, with another content, is lost* | *the others, read by the old one* | *nothing, or what its slices then do not make sense as: `H265_ERR_BAD_DATA` or `H265_ERR_BAD_SLICE` mostly* |
| a slice segment of a picture | those before that one | error: `H265_ERR_MISSING_CTB`, or the header's |
| a parameter set inside a sequence, under a number that is not there | what was before | error: `H265_ERR_MISSING_PS` |
| **The highest sub-layer** is lowered | from the next picture on none above it | nothing |
| it is raised | from the next sequence on: at once behind a flush, and never inside a stream of open GOPs | nothing |
| **An unsupported sequence** | what was before | error: `DR_ERR_UNSUPPORTED`, and `h265_decoder_refusal` |

**After an error** nothing more is decoded. What is ready then are the stream's first pictures in output order, none left out
that the stream shows is missing. A flush returns the error again and adds the whole pictures that still waited for their turn,
in order: before them, or between them, pictures that the stop lost may be missing, and who wants the unbroken beginning alone
takes what is ready and does not flush. So a stream that is cut short gives every picture it has whole. Nothing is concealed: a
picture that has the order count of one still in the buffer is `H265_ERR_BAD_SLICE` (a RASL picture is left out, with those
behind it, and said: `H265_ERR_PICTURE_LOST`). So is most of what is sent twice. But an IDR or BLA picture begins a sequence
again and comes out twice, and so does a picture that no other refers to once it has left the buffer: nothing is said. (A CRA
picture does so too, without its RASL pictures, if it has any, which is said.)

**To go on behind an error**: flush, and take what comes; `h265_decoder_resume`; then push from `used` on, which is behind the unit
that failed, or behind the picture that a later unit showed to be damaged (so it may be 0). With `h265_decoder_push` go on with
the next unit, but behind `H265_ERR_MISSING_CTB` and `H265_ERR_PICTURE_HASH` push the same one once more: it may be the next
picture's first, an IRAP picture's say, which showed this of the one before it and was not read; any other is passed over then.
So too behind the `DR_ERR_OVERSIZE` of pictures left untaken. The decoder begins at the next IRAP picture, with the parameter
sets it has.

## Decoding VP8 (`src/vp8_dec.cyr`)

The whole of RFC 6386 (0.11.0): each of the 62 streams libvpx is tested with gives the MD5 published for every picture.

```cyrius
var err = 0;
var dec = vp8_decoder_new();
var r = dr_ivf_reader_init(file, file_len, &err);  # 0: no IVF file, or a header that lies; err says why
var frame = 0; var frame_len = 0; var pts = 0;
while ((r != 0) && (dr_ivf_next_frame(r, &frame, &frame_len, &pts) == DR_OK)) {
    var pic = vp8_decoder_decode(dec, frame, frame_len, &err);
    if (vp8_decoder_err(dec) != DR_OK) { break; }  # refused: the error stays until vp8_decoder_reset
    if (pic != 0) { consume(pic); }                # 0 with DR_OK: this frame shows no picture
}
```

| function | |
|---|---|
| `vp8_decoder_new()` | a streaming decoder, or 0 when memory runs out |
| `vp8_decoder_decode(dec, buf, len, &err)` | one frame, whole, as an IVF frame or a WebM or Matroska block holds it: its picture, or 0. 0 with `DR_OK` is a frame that shows none (an altref picture, which later ones refer to: pass over it, whatever time its packet has), or one of no bytes, which an encoder that drops frames leaves: go on showing a copy of the picture before it (`dr_frame_clone`, `dr_frame_copy`), whose place this call may have taken. 0 with `VP8_ERR_NO_KEY_FRAME` (71) is a frame that came before any key frame: it is passed over and nothing stops, so a decode may begin anywhere. Any other error stops the decoder, and every later call says it again until a reset. The picture is 8 bits, 4:2:0, valid until the next `vp8_decoder_decode` or `vp8_decoder_reset`; read it, do not write to it: later pictures are predicted from its samples |
| `vp8_decoder_reset(dec)` | go on behind an error, or seek: the pictures are forgotten, and what comes, damaged or not, is passed over (`VP8_ERR_NO_KEY_FRAME`) up to the next key frame. Memory and the size limit stay |
| `vp8_decoder_err(dec)`, `vp8_err_name(e)` | what stopped it, `DR_OK` for nothing; and an error in words |
| `vp8_decoder_key_frame(dec)` | 1 when the frame decoded last was a key frame. Of one not decoded yet, the lowest bit of its first byte says it: 0 for a key frame |
| `vp8_decoder_scale_x(dec)`, `vp8_decoder_scale_y(dec)` | how the last key frame asks a player to scale its pictures up, across and down: 0 not at all, 1 by 5/4, 2 by 5/3, 3 by 2 (9.1). The decoder does not do it, nor does libvpx's |
| `vp8_decoder_set_frame_size_limit(dec, samples)` | refuse a key frame of more luma samples, `DR_ERR_OVERSIZE`, before memory is taken for it; 0, the default, for what the format allows, 16383x16383. Set it for streams you do not trust: thirty bytes may ask for the largest, whose four pictures are 3.2 GB. It bounds the decoder's memory: 12 bytes a luma sample of the picture in whole macroblocks for a stream of one size, less than 60 for any (a frame that has to grow leaves its old planes behind), and besides 2 for each macroblock and 208 for each of a row. And its time, for a picture costs by its samples and not by its bytes: a frame of 4 KB may ask for all of a 16383x16383 picture to be predicted anew, which takes seconds |

A key frame may change the size of the pictures; those that come have their own (`dr_frame_width`). What stops the decoder:
`DR_ERR_TRUNCATED` for a frame cut short (a partition that is not all there, or that ends before its macroblocks do),
`VP8_ERR_BAD_START_CODE` (70), `DR_ERR_BAD_HEADER` for a size of 0 or a reference that is none, `DR_ERR_UNSUPPORTED` for a version that has no meaning
(4 to 7), `DR_ERR_OVERSIZE`, `DR_ERR_OOM`, and `DR_ERR_BOUNDS` for a length below 0 or no buffer. libvpx shows a frame that ends early, zeros or other data read for what is missing,
and calls it corrupted when it was coefficients that ended; ffmpeg shows most of them and says nothing.

## Encoding VP8 (`src/vp8_enc.cyr`)

Since 0.11.5: a picture in, a frame out, which libvpx, ffmpeg and drishti decode to the encoder's own reconstruction, sample for sample
(`make conformance-vp8`); at a fixed quantizer, or at a target bitrate.

```cyrius
var err = 0;
var enc = vp8_encoder_new(40, VP8ENC_DECIDE_ALL, &err);  # index 40 of 0 to 127, every decision
vp8_encoder_set_bitrate(enc, 1500000);                   # a target: leave these lines out for a fixed index
vp8_encoder_set_rc(enc, VP8ENC_RC_VBR);
vp8_encoder_set_frames_left(enc, count);                 # where it is known
vp8_encoder_set_key_interval(enc, 150);
var k = 0;                                               # pictures: an array of count DrFrames (i64)
while (k < count) {
    var frame_len = 0; var recon = 0;
    var frame = vp8_encoder_encode(enc, pictures[k], &frame_len, &recon, &err);
    if (frame == 0) { break; }                           # err says why; a failure while coding is sticky
    write_frame(frame, frame_len);                       # frame and recon are valid until the next call
    k = k + 1;
}
```

`vp8_encoder_new(q, decide, &err)`: `q` is the quantizer index, 0 (the finest) to 127, `decide` what the encoder weighs, by rate and
distortion, bits of:

| bit | decision |
|---|---|
| `VP8ENC_DECIDE_Y` 1, `_SUB` 2, `_UV` 4 | the luma mode of an intra macroblock; B_PRED, each 4x4 block with a mode of its own; the chroma mode |
| `VP8ENC_DECIDE_LOOP` 8 | the loop filter's level, by trying levels from three eighths of the index, or from the last frame's, towards less error |
| `VP8ENC_DECIDE_P` 16 | inter frames between the key frames: a motion search to quarter samples in up to three pictures. Without it every frame is a key frame |
| `VP8ENC_DECIDE_SPLIT` 32 | a macroblock in two, four or sixteen pieces, each with a vector of its own (needs 16) |
| `VP8ENC_DECIDE_SCENE` 64 | a picture that came out intra, nearly all of it, as a key frame too, which it stays where that costs less: the first one of a scene (needs 16) |

0 decides nothing: the plainest stream of key frames. **`VP8ENC_DECIDE_ALL` (127) decides everything.**

`vp8_encoder_encode(enc, src, &len, &recon, &err)` codes the next picture: 8 bits, 4:2:0, 1 to 16383 samples a side, every one the size of
the first. It returns the frame's bytes, the payload of an IVF frame or of a WebM or Matroska block (drishti writes IVF:
`dr_ivf_writer_init`, with the FourCC `VP80`; the time a container wants with it is that of `src`, and whether it is a key frame says `vp8_encoder_last_key`), and at `*recon` (pass 0 when it is not wanted) the picture a decoder shows for it: read it, do
not write to it, for later ones are predicted from it.

| function | |
|---|---|
| `vp8_encoder_set_q(enc, q)` | the index from the next picture on |
| `vp8_encoder_set_bitrate(enc, bps)`, `vp8_encoder_set_rc(enc, mode)` | a target of `bps` bits a second (since 0.11.8), from the next picture on: of what was spent too little or too much before, two seconds' worth of the new one stays at most, or twelve pictures' where that is more, and what CBR's buffer holds. Then the mode: `VP8ENC_RC_FIXED` (the default: every frame at the encoder's index), `_VBR` (the target over the clip: what still pictures save, the next ones may spend), `_CBR` (the same through a buffer), `_CQ` (the target, with no plan below the encoder's index). Without a target the last three are refused. All may change between pictures |
| `vp8_encoder_set_frame_rate(enc, num, den)`, `vp8_encoder_set_frames_left(enc, n)` | how many pictures a second the target is counted by (30 until set; the stream does not say it), and how many are still to come, the next one among them: told, the target is met over the clip, for the plan, which looks two seconds ahead, knows its end; not told (0), a short clip comes out over its target |
| `vp8_encoder_set_q_range(enc, least, most)`, `vp8_encoder_set_buffer(enc, size_ms, initial_ms)` | the indices that the plan may choose, 0 to 127; through CBR's buffer a picture that does not fit at the last of them is tried past it; and that buffer, in milliseconds of the target: 6000, of which 4000 are there at the start, until set. A picture is planned to take half of what is in it at most, so one that holds no more than a picture's share lets half of the target through; of two pictures nine tenths |
| `vp8_encoder_last_q(enc)`, `vp8_encoder_last_bare(enc)`, `vp8_encoder_last_scene(enc, out)` | the last frame's index; whether it did not fit CBR's buffer at any index and is the last picture again; and whether it was weighed as the first of a new scene: then `out`, room for four `i64` (32 bytes, which are always written), has what it cost as an inter frame and as a key frame, the index of both, and the key frame's bits |
| `vp8_encoder_set_refs(enc, n)` | how many pictures a macroblock may be predicted from: 1, the last; 2, the golden one too, a new one every eight frames; 3, the default, altref too, the golden one before. Each is searched, and a decoder keeps all three anyway |
| `vp8_encoder_set_key_interval(enc, n)`, `vp8_encoder_force_key(enc)`, `vp8_encoder_last_key(enc)` | key frames: an interval (0, none after the first), the next one forced, and whether the last was one |
| `vp8_encoder_set_partitions(enc, n)` | 1, 2, 4 or 8 token partitions, which a decoder may read side by side (a picture that is the last one again has one) |
| `vp8_encoder_set_loop_filter(enc, level, sharpness)` | a level of 0 to 63, or -1, the default, for the encoder's own choice; a sharpness of 0 to 7 |
| `vp8_encoder_set_version(enc, v)` | 0, the default, to 3: simpler filters, less work for a decoder and less of a picture. Before the first picture only |
| `vp8_encoder_mbs(enc, k)`, `vp8_encoder_count(enc)`, `vp8_encoder_err(enc)` | the last frame's macroblocks by kind: `k` 0 intra by one mode, 1 B_PRED, 3 predicted by one vector, 4 by several, and of any of these 2 those without a coefficient, 5 those predicted from the golden picture, 6 from altref; the frames coded; the sticky error |

**A target.** The controller ([ADR 0004](adr/0004-rate-control-reservoir-plan-over-drishtis-own-rate-curves.md)) is the one AV1 and H.264 have, with a few rules of its own, one pass without a lookahead. The first
picture it is asked for is coded twice, once to measure the clip. Key frames are finer than its plan says, for what they have lasts where the scene stands still. Through CBR's buffer a picture that is too
large is coded again, coarser, and at the last index still too large it is not coded at all: it is the last picture again, in one token partition and as few bytes as that takes: 20 of a small picture, 40 at 512x384. So the buffer never runs dry, but where a key frame that has to be one (the first, a forced one, the
interval's) is larger than what it holds, or where it does not hold even those bytes. `vp8_encoder_rc_trial(enc, &q, &bits)` says what was coded to measure the clip, `vp8_encoder_rc_recodes(enc)` how often the last frame was given up as too large, and `vp8_encoder_rc_recode(enc, i, &q, &bits)` its attempt `i`.

**Every setting** but the version may change between any two pictures, and is for the next one coded (a mode of rate control asks for its target first); `make conformance-vp8` holds any two of them together, at every kind of size,
and changed in mid-stream (`matrix`), and `tests/vp8_enc.fcyr` draws them.

**How fast it is:** every decision weighed, some ten pictures of 352x288 a second ([`docs/benchmarks.md`](benchmarks.md)): a camera is faster. An encoder made with `VP8ENC_DECIDE_Y | VP8ENC_DECIDE_P`,
told one reference (`vp8_encoder_set_refs`) and a loop filter's level, takes three eighths of the instructions, for a fifth more bytes at the same index (eight pictures of `foreman` at 30).

**What it does not do** yet: frames that are not shown (altref pictures out of what is to come), segments, a lookahead, threads; [all of it](development/after-v1.md#vp8-and-vp9). The colour space and how a player is to scale
the pictures up are written as 0. A setting out of its range is `DR_ERR_BOUNDS` and leaves the encoder as it was, and so does a picture it does
not take; a failure while a picture is coded is sticky. A frame whose first partition would be longer than its size can say (2^19 - 1
bytes: tens of megapixels at a low index) is coded again with plainer modes until it is not, a key frame at last without the flags that
say which macroblocks have no coefficients, and one with a token partition too long (2^24 - 1 bytes) in one token partition; its
coefficients stay as fine as the index says. So every size there is can be coded.

## Decoding VP9 (`src/vp9_dec.cyr`)

All of it (0.11.3), in the four profiles: 8, 10 and 12 bits, 4:2:0, 4:2:2, 4:4:0 and 4:4:4. Each of the 314 streams libvpx is
tested with gives the MD5 published for every picture.

```cyrius
var err = 0;
var dec = vp9_decoder_new();
var r = dr_ivf_reader_init(file, file_len, &err);  # 0: no IVF file, or a header that lies; err says why
var chunk = 0; var chunk_len = 0; var pts = 0;
while ((r != 0) && (dr_ivf_next_frame(r, &chunk, &chunk_len, &pts) == DR_OK)) {
    var pic = vp9_decoder_decode(dec, chunk, chunk_len, &err);
    if (vp9_decoder_err(dec) != DR_OK) { break; }  # refused: the error stays until vp9_decoder_reset
    if (pic != 0) { consume(pic); }                # 0 with DR_OK: nothing in this chunk is to be shown
}
```

| function | |
|---|---|
| `vp9_decoder_new()` | a streaming decoder, or 0 when memory runs out |
| `vp9_decoder_decode(dec, buf, len, &err)` | one chunk, whole, as an IVF frame or a WebM or Matroska block holds it: a frame, or several with an index behind them (a superframe, Annex B). Its picture, or 0. 0 with `DR_OK` is a chunk that shows none (an altref picture by itself, which later ones refer to: pass over it, whatever time its packet has), or one of no bytes: go on showing a copy of the picture before it (`dr_frame_clone`, `dr_frame_copy`), whose place this call may have taken. 0 with `VP9_ERR_NO_KEY_FRAME` (77) is a chunk that came before any frame a decode can begin with: it is passed over and nothing stops, so a decode may begin anywhere. So is one that asks for a picture or probabilities from before the intra-only frame that reading began with, and what follows it up to the next such beginning, but nothing more where the missing picture was only to be shown again (0.11.10; until then an error). Of a chunk of several frames it is said only where none of them could be read: where a hidden one was, and the one to be shown was passed over, it is 0 with `DR_OK`. Any other error stops the decoder, and every later call says it again until a reset. The picture has 8, 10 or 12 bits (`dr_frame_bit_depth`) and the stream's chroma format (`dr_frame_subx`, `_suby`), and is valid until the next `vp9_decoder_decode` or `vp9_decoder_reset`; read it, do not write to it: later pictures are predicted from its samples |
| `vp9_decoder_reset(dec)` | go on behind an error, or seek: the pictures and the probabilities are forgotten, and what comes is passed over (`VP9_ERR_NO_KEY_FRAME`) up to the next key frame, or intra-only frame that begins its probabilities anew, as each one does that libvpx's encoder writes. Another intra-only frame is read by probabilities that a lost frame may have changed: libvpx goes on at it all the same, and shows what comes of it; drishti waits (0.11.4). An intra-only frame whose header is wrong is an error all the same. Memory and the size limit stay |
| `vp9_decoder_err(dec)`, `vp9_err_name(e)` | what stopped it, `DR_OK` for nothing; and an error in words |
| `vp9_decoder_key_frame(dec)` | 1 when there was a key frame in the chunk decoded last: a decode can begin at it. Of one not decoded yet its first byte `b` says it: `(b & 12) == 0` for a key frame, and in profile 3, where `(b & 48) == 48`, `(b & 6) == 0` |
| `vp9_decoder_render_width(dec)`, `vp9_decoder_render_height(dec)` | how large the picture that came out last asks to be shown (6.2.4), which may be another size than it has: an encoder that lowers its resolution for a while says the old one here. The decoder scales nothing, nor does libvpx's |
| `vp9_decoder_color_space(dec)`, `vp9_decoder_full_range(dec)` | that picture's colours, `VP9_CS_UNKNOWN` (0), `_BT_601`, `_BT_709`, `_SMPTE_170`, `_SMPTE_240`, `_BT_2020`, `_RESERVED`, `_RGB` (7); and 1 where its samples have the whole range |
| `vp9_decoder_set_frame_size_limit(dec, samples)` | refuse a frame of more luma samples, `DR_ERR_OVERSIZE`, before memory is taken for it; 0, the default, for 2^28, 16384x16384 (a side may have 65,536). Set it for streams you do not trust: a few bytes may ask for the largest, 800 MB a picture in 4:2:0 and 1.6 GB in 4:4:4. A picture is made in whole superblocks of 64x64, and a frame that is all edge is refused too, one whose superblocks have more than four times the limit's samples and more than 2^18: 65536x1, never one of 64 samples a side or more. It bounds the decoder's memory (0.11.4, [ADR 0002](adr/0002-decoder-memory-frame-arena-and-pool.md)). A stream of one size takes at most 32 bytes for each luma sample of the picture so made, 62 in 4:4:4: ten pictures and what is kept of their blocks, 67 MB for 1920x1080. Whatever sizes come, it is less than 140 and 272 of the largest picture's, 4 for each sample of its width, and 128 KB: 293 MB. And its time, for a picture costs by its samples and not by its bytes |

**Pictures change their size** at any frame, not at key frames alone, and those that come have their own (`dr_frame_width`).

**Of the layers of a scalable stream** the largest comes out. They lie in one chunk, each a frame that is to be shown, and of a chunk
the last such frame is given, as in libvpx (ffmpeg shows them all). Who wants the others gives the frames of the chunk one by
one: `vp9_superframe(buf, len, &frames, &err)` says where they are, up to eight pairs of `i64`, where each begins and how many
bytes it has. Without the index a chunk is one frame (B.4): layers put behind one another, as who receives RTP packets may have them, are
`VP9_ERR_BAD_BOOLS` here, where libvpx finds them all the same. Give them one by one, too.

What stops the decoder: `DR_ERR_TRUNCATED` for a frame cut short, or an index of a superframe that lies; `VP9_ERR_BAD_BOOLS` (81) for
entropy coded data that do not end as they must, which is what most damage comes to; `VP9_ERR_BAD_REF` (79) for a reference that has
another format, or a size that cannot be scaled to;
`VP9_ERR_BAD_BLOCK` (82), `VP9_ERR_BAD_MV` (83); `VP9_ERR_BAD_MARKER` (75), `VP9_ERR_BAD_SYNC` (76), `DR_ERR_BAD_HEADER`,
`DR_ERR_FORBIDDEN_BIT`; `DR_ERR_OVERSIZE`, `DR_ERR_OOM`, and `DR_ERR_BOUNDS` for a length below 0 or no buffer. (`VP9_ERR_NO_REF`, 78, and
`VP9_ERR_NO_PROBS`, 80, for a picture or probabilities that no frame left, do not come out: they are 77 here, for only behind an intra-only frame that
reading began with can they be.) In one thing drishti
is stricter than libvpx and ffmpeg: nothing but zeros may stand behind the entropy coded data, as the standard has it (9.2.3,
[`docs/sources.md`](sources.md)).

## Encoding VP9 (`src/vp9_enc.cyr`)

Since 0.11.6 key frames, since 0.11.7 pictures predicted from others: a picture in, a frame out, which libvpx, ffmpeg and drishti decode to the
encoder's own reconstruction, sample for sample (`make conformance-vp9`). Profile 0 (8 bits, 4:2:0), at a fixed quantizer or at a target bitrate.

```cyrius
var err = 0;
var enc = vp9_encoder_new(80, VP9ENC_DECIDE_ALL, &err);  # index 80 of 0 to 255, every decision
vp9_encoder_set_bitrate(enc, 1500000);                   # a target: leave these lines out for a fixed index
vp9_encoder_set_rc(enc, VP9ENC_RC_VBR);
vp9_encoder_set_frames_left(enc, count);                 # where it is known
vp9_encoder_set_tiles(enc, 2, 0);                        # four tiles across, where the picture is wide enough
var k = 0;                                               # pictures: an array of count DrFrames (i64)
while (k < count) {
    var frame_len = 0; var recon = 0;
    var frame = vp9_encoder_encode(enc, pictures[k], &frame_len, &recon, &err);
    if (frame == 0) { break; }                           # err says why; a failure while coding is sticky
    write_frame(frame, frame_len);                       # frame and recon are valid until the next call
    k = k + 1;
}
```

`vp9_encoder_new(q, decide, &err)`: `q` is the quantizer index (`base_q_idx`), 0 to 255. **0 loses nothing**: the picture comes back as it was.
`decide` is what the encoder weighs, by rate and distortion, bits of:

| bit | decision |
|---|---|
| `VP9ENC_DECIDE_PART` 1, `_SUB` 2 | how each square of 64 samples is divided, down to 8x8; and these into 8x4, 4x8 or 4x4, each part with a mode or a vector of its own |
| `VP9ENC_DECIDE_TX` 4 | the size of each block's transforms, 32x32 to 4x4 |
| `VP9ENC_DECIDE_Y` 8, `_UV` 16 | the mode of luma, and of chroma, of ten |
| `VP9ENC_DECIDE_LOOP` 32 | the loop filter's level, by trying levels from three sixteenths of the index on, towards less error of all three planes |
| `VP9ENC_DECIDE_P` 64 | blocks predicted from earlier pictures: from which one or two of three, by which vectors, to an eighth of a sample below index 200, through which of three filters, with a residue or without. Without this bit every frame is a key frame |
| `VP9ENC_DECIDE_FULL` 256 | not in `_ALL`: weigh every mode with every transform size, and look in every picture, not only where it seems worth it. Of a key frame it takes twice the time for some 0.6% of the bits |
| `VP9ENC_DECIDE_SCENE` 512 | a picture that came out intra, nearly all of it, as a key frame too, which it stays where that costs less: the first one of a scene (needs 64) |

0 decides nothing: blocks as large as they can be, the plainest stream there is. **`VP9ENC_DECIDE_ALL` (639) decides everything.** Any other bit is refused.

`vp9_encoder_encode(enc, src, &len, &recon, &err)` codes the next picture: 8 bits, 4:2:0, 1 to 65536 samples a side and at most 2^28 in all, every one the size of
the first. It returns the frame's bytes, the payload of an IVF frame or of a WebM or Matroska block (drishti writes IVF:
`dr_ivf_writer_init`, with the FourCC `VP90`; the time a container wants with it is that of `src`, and whether it is a key frame says `vp9_encoder_last_key`), and at `*recon` (pass 0 when it is not wanted) the picture a decoder shows for it: read it, do
not write to it.

`vp9_encoder_encode_ahead(enc, src, later, n, &len, &recon, &err)` is the same with a second picture, the one that will be shown `n` pictures behind `src`. It
is coded first and hidden, so that `src` and every picture until then can be predicted from what comes as from what has been; the two frames are one chunk, a
superframe. When its turn comes, hand it in as `src` like every other: it is then little more than a reference to what was coded (1 to 9% of those bytes in two clips of 352x288 at index
100; a larger part in smaller pictures and at coarser steps, and more than before where `vp9_encoder_set_ahead_q` made it coarser than the others). Whether this pays depends on
what is filmed: with one of every eight pictures coded so, a scan over a page took 12% fewer bits and a hand-held camera 9% more. It is left out where `src` becomes a key frame, where fewer than
three pictures may be referred to, and with the picture that measures the clip for a target set in mid-stream; `vp9_encoder_last_ahead` says whether it was coded.

**Looking ahead.** An encoder that is told to (since 0.11.8) chooses these pictures itself: `vp9_encoder_set_lookahead(enc, n)`, 3 to 16, before the first picture. Then it keeps copies of
the last `n - 1` pictures (in memory for `n`, 3 bytes a luma sample each), and what comes out is that many pictures late, but for the first frame, which comes at once. There is one frame for each picture, in their order: the one
that a call gives is the frame of picture `vp9_encoder_count(enc) - 1`, counted from 0, and has that one's time:

```cyrius
var err = 0;
var enc = vp9_encoder_new(80, VP9ENC_DECIDE_ALL, &err);
vp9_encoder_set_lookahead(enc, 8);                       # before the first picture
var k = 0;
while (err == DR_OK) {
    var src = 0;                                         # 0 where there are no more: it gives what it still holds
    if (k < count) { src = pictures[k]; }
    var frame_len = 0; var recon = 0;
    var frame = vp9_encoder_encode(enc, src, &frame_len, &recon, &err);
    if (frame != 0) { write_frame(frame, frame_len); }   # recon is the picture of this frame, not src's
    elif (k >= count) { break; }                         # all are out
    k = k + 1;
}
```

The last picture of every group of `n` is coded first, hidden. Eight is best of eight, twelve and sixteen; against none it saved some 12% of the bits over eight clips, at the same targets (0.11.8). A group ends sooner before a picture that is to be a
key frame, and with the last picture there is, and begins anew behind a key frame, also one that a scene makes, and behind the picture that measures the clip for a target set in mid-stream; of fewer than three pictures, and where the light changes over the group, as in
a fade, none is coded ahead. `vp9_encoder_force_key` is for the picture handed in next; what else is set, for the one coded next. `vp9_encoder_encode_ahead` is refused (`DR_ERR_BOUNDS`).
With a target a clip of a second or less may then end an eighth under it: none of the last pictures is made finer than the hidden one it refers to only because bits are left.

| function | |
|---|---|
| `vp9_encoder_set_q(enc, q)` | the index from the next picture on |
| `vp9_encoder_set_lookahead(enc, n)`, `vp9_encoder_held(enc)` | groups of `n` pictures, 3 to 16 (above); 0, the default: it holds nothing back. And how many pictures it holds now |
| `vp9_encoder_set_ahead_q(enc, q)` | at a fixed index, that of the pictures coded ahead of their turn; -1, the default: that of the others. With a target they are three quarters of a doubling of the step finer than the plan says |
| `vp9_encoder_set_bitrate(enc, bps)`, `vp9_encoder_set_rc(enc, mode)` | a target of `bps` bits a second (since 0.11.8), from the next picture on (while a picture coded ahead of its turn is still to be shown, one of up to an eighth more makes none finer than that one): of what was spent too little or too much before, two seconds' worth of the new one stays at most, or twelve pictures' where that is more, and what CBR's buffer holds. Then the mode: `VP9ENC_RC_FIXED` (the default: every frame at the encoder's index), `_VBR` (the target over the clip: what still pictures save, the next ones may spend), `_CBR` (the same through a buffer), `_CQ` (the target, with no plan below the encoder's index). Without a target the last three are refused. All may change between pictures |
| `vp9_encoder_set_frame_rate(enc, num, den)`, `vp9_encoder_set_frames_left(enc, n)` | how many pictures a second the target is counted by (30 until set; the stream does not say it), and how many are still to come, the next one among them, and those that a lookahead holds (`vp9_encoder_held`): told, the target is met over the clip, for the plan, which looks two seconds ahead, knows its end; not told (0), a short clip comes out over its target |
| `vp9_encoder_set_q_range(enc, least, most)`, `vp9_encoder_set_buffer(enc, size_ms, initial_ms)` | the indices that the plan may choose, 1 to 255; through CBR's buffer a picture that does not fit at the last of them is tried past it; and that buffer, in milliseconds of the target: 6000, of which 4000 are there at the start, until set. A picture is planned to take half of what is in it at most, so one that holds no more than a picture's share lets half of the target through; of two pictures nine tenths |
| `vp9_encoder_last_q(enc)`, `vp9_encoder_last_ahead_q(enc)`, `vp9_encoder_last_bare(enc)`, `vp9_encoder_last_scene(enc, out)` | the last frame's index, and that of the last one coded ahead of its turn; whether it did not fit CBR's buffer at any index and is the last picture again; and whether it was weighed as the first of a new scene: then `out`, room for four `i64` (32 bytes, which are always written), has what it cost as an inter frame and as a key frame, the index of both, and the key frame's bits |
| `vp9_encoder_set_refs(enc, n)` | how many pictures a block may be predicted from: 1, the last; 2, the golden one too: the last key frame, then a new one every four frames, but none while a picture coded ahead of its turn is still to be shown; 3, the default, altref too, which is the golden one before that, or such a picture. With three a block may take the mean of two, altref and one of the others. Each is searched, so fewer are faster |
| `vp9_encoder_set_key_interval(enc, n)`, `vp9_encoder_force_key(enc)`, `vp9_encoder_last_key(enc)` | key frames: an interval (0, none after the first), the next one forced, and whether the last was one |
| `vp9_encoder_set_tiles(enc, cols, rows)` | 2^cols tiles across (0 to 6), which a decoder may read side by side, and 2^rows down (0 to 2). There are as many across as the width has room for, four superblocks each at least (256 samples, but for what the picture's edge cuts off the last), and needs, 4096 samples each at most |
| `vp9_encoder_set_loop_filter(enc, level, sharpness)` | a level of 0 to 63, or -1, the default, for the encoder's own choice; a sharpness of 0 to 7. At index 0 there is no filter |
| `vp9_encoder_blocks(enc, k)`, `vp9_encoder_count(enc)`, `vp9_encoder_err(enc)` | the last frame's blocks: k 0 to 12 those of a size (4x4, 4x8, 8x4, 8x8 ... 64x64), 13 to 16 those with transforms of 4, 8, 16, 32, 17 those without a coefficient, 18 to 20 those predicted from the last picture, from the golden one, from altref alone, 21 those from two (each counted under the first of them, too); the pictures shown; the sticky error |

**A target.** The controller ([ADR 0004](adr/0004-rate-control-reservoir-plan-over-drishtis-own-rate-curves.md)) is the one AV1 and H.264 have, with a few rules of its own, one pass without a lookahead. The first
picture it is asked for is coded twice, once to measure the clip; where that one was coded ahead of its turn already, the one behind it is (0.11.10). Key frames are finer than its plan says, for what they have lasts where the scene stands still. Through CBR's buffer a picture that is too
large is coded again, coarser, and at the last index still too large it is not coded at all: a byte says that the last picture is shown again, and one that was to be coded ahead of its turn is left out. So the buffer never runs dry, but where a key frame that has to be one (the first, a forced one, the
interval's) is larger than what it holds, or where it does not hold that byte. `vp9_encoder_rc_trial(enc, &q, &bits)` says what was coded to measure the clip, `vp9_encoder_rc_recodes(enc, ahead)` how often the last frame, or with `ahead` 1 the one coded ahead of its turn with it, was given up as too large, and `vp9_encoder_rc_recode(enc, ahead, i, &q, &bits)` its attempt `i`.

**Every setting** but the lookahead may change between any two pictures, and is for the next one coded (a mode of rate control asks for its target first), but a target with up to an eighth more bits, which waits until a picture coded ahead of its turn is shown; `make conformance-vp9` holds any two of them together, at every kind of size, and
changed in mid-stream (`matrix`), and `tests/vp9_enc.fcyr` draws them.

**How fast it is:** every decision weighed, between one and two pictures of 352x288 a second ([`docs/benchmarks.md`](benchmarks.md)): this is for files, not for a camera. An encoder made with `VP9ENC_DECIDE_PART | VP9ENC_DECIDE_P` and
told one reference (`vp9_encoder_set_refs`) takes three tenths of the instructions, for a fifth more bytes at the same index; with `VP9ENC_DECIDE_P` alone and a loop filter's level of the caller's too a twentieth, for two and a half times the bytes
(eight pictures of `foreman` at 60).

**What it does not do** yet ([all of it](development/after-v1.md#vp8-and-vp9)): segments, pictures of another size than the first, 10 and 12 bits, 4:2:2, 4:4:0 and 4:4:4, threads. The colour
space is written as unknown. A setting out of its range is `DR_ERR_BOUNDS` and leaves the encoder as it was, and so does a picture it does
not take: another depth, format or size than it should have, a sample above 255. A first picture of more than 2^28 samples is
`DR_ERR_OVERSIZE` and stops it, as every failure while a picture is coded does.

## Where the contracts live

| topic | file |
|---|---|
| error codes and their names, what a file is, the allocator, `drishti_version` | `src/drishti.cyr` |
| frames | `src/frame.cyr` |
| IVF | `src/ivf.cyr` |
| the streaming decoder, its memory | `src/av1_dpb.cyr` (MEMORY), ADR 0002 |
| large-scale tile | `src/av1_lst.cyr` |
| the encoder, its decisions, rate control, key frames, memory | `src/av1_enc.cyr` (the header and THE ENCODER), ADR 0003, 0004, 0005 |
| the rate controller, shared by the families; AV1's, VP8's and VP9's steps and models | `src/rc.cyr`; `src/av1_rc.cyr`, `src/vp8_rate.cyr`, `src/vp9_rate.cyr` |
| global motion | `src/av1_enc_gm.cyr`, ADR 0006 |
| H.264's decoder: scope, output, memory | `src/h264_dec.cyr`; `src/h264_dpb.cyr` (references, output order) |
| H.264's encoder: what a stream may not hold, the costs, the stream, memory | `src/h264_enc.cyr`; `src/h264_enc_p.cyr`, `src/h264_me.cyr` (P pictures, the search) |
| H.264's rate control and the level's limits on bits | `src/h264_rate.cyr`, ADR 0004 |
| the parsers and writers of H.264's NAL units, parameter sets and slice headers | `src/h264_nal.cyr`, `src/h264_ps.cyr`, `src/h264_slice.cyr`, `src/h264_hdrw.cyr` |
| H.265's decoder: scope, where a picture ends, errors, memory | `src/h265_dec.cyr`; `src/h265_dpb.cyr` (references, output order) |
| how H.265's pictures are made | `src/h265_recon.cyr`; `src/h265_intra.cyr`, `src/h265_mv.cyr` (motion), `src/h265_inter.cyr` (prediction by it), `src/h265_itx.cyr`, `src/h265_deblock.cyr`, `src/h265_sao.cyr` |
| the parsers of H.265's NAL units, parameter sets, slice headers and picture hashes, and of the slices' data | `src/h265_nal.cyr`, `src/h265_ps.cyr`, `src/h265_slice.cyr`, `src/h265_sei.cyr`, `src/h265_hash.cyr`; `src/h265_cu.cyr`, `src/h265_residual.cyr`, `src/h265_cabac.cyr` |
| VP8's decoder: what a frame is, errors, memory | `src/vp8_dec.cyr`; `src/vp8.cyr` (a frame's first bytes), `src/vp8_hdr.cyr` (its header, and what lasts) |
| VP8's encoder: the decisions, the costs, memory | `src/vp8_enc.cyr`; `src/vp8_enc_p.cyr`, `src/vp8_me.cyr` (inter frames, the search), `src/vp8_ftx.cyr` (transforms, quantizer), `src/vp8_write.cyr` (what is written) |
| VP9's decoder: what a chunk is, errors, memory | `src/vp9_dec.cyr`; `src/vp9_hdr.cyr` (superframes, the headers, and what lasts) |
| VP9's encoder: the decisions, the costs, memory | `src/vp9_enc.cyr`; `src/vp9_enc_p.cyr`, `src/vp9_me.cyr` (inter frames, the search), `src/vp9_look.cyr` (looking ahead), `src/vp9_ftx.cyr` (transforms, quantizer, what a decoder has room for), `src/vp9_write.cyr` (what is written) |
| how VP9's pictures are made | `src/vp9_mode.cyr`, `src/vp9_mv.cyr` (modes, vectors), `src/vp9_token.cyr` (coefficients), `src/vp9_recon.cyr` (a block's samples); `src/vp9_inter.cyr`, `src/vp9_intra.cyr`, `src/vp9_itx.cyr`, `src/vp9_loop.cyr`; `src/vpx_bool.cyr` |
| how VP8's pictures are made | `src/vp8_mode.cyr` (modes and vectors), `src/vp8_token.cyr` (coefficients), `src/vp8_recon.cyr` (transforms, prediction), `src/vp8_loop.cyr` (the filter); `src/vpx_bool.cyr` |
