# drishti

**दृष्टि (drishti — sight, vision) — sovereign video codecs for AGNOS.**
One library, four codec families, pure [Cyrius](https://github.com/MacCracken/cyrius):
**no C, no FFI, no libav\*.** The video sibling of
[shravan](https://github.com/MacCracken/shravan) (audio codecs): one
repo, codec families as flat modules behind a single distlib bundle.

| Family | Lanes | Replaces | Modules |
|--------|-------|----------|---------|
| **AV1** | decode + encode | dav1d + rav1e | 44 × `src/av1_*.cyr` — **`make conformance` 9101 matched / 0 known-gap / 0 regressed**: every gated frame is BIT-EXACT vs libaom (`aomdec`; its lightfield decoder for tile lists), and libaom's invalid-stream corpus, and real non-conformant encoder output, are refused exactly where libaom refuses them, for the same reason. Every profile, bit depth (8/10/12) and chroma format; long GOPs; frame sizes from 1x1 up at 64x64 and 128x128 superblocks; superres; scaled references; scalable streams at every operating point; ALL 242 published libaom vectors; libaom, rav1e and SVT-AV1 streams; committed reproducers. Multi-tile, segmentation, delta-q/lf, palette, intra block copy, quantizer matrices, film grain, large-scale tile, operating points + `drop_obu`, all four warp forms, OBMC, compound/masked modes, the temporal-MV arc. No coding tool rejects |
| **H.264/AVC** | decode + encode | openh264 | `src/h264_nal.cyr`, `src/h264_ps.cyr` — bitstream/header layer |
| **H.265/HEVC** | decode only | libde265 | `src/h265_nal.cyr`, `src/h265_ps.cyr` — bitstream/header layer |
| **VP8/VP9** | decode + encode | libvpx | `src/vpx_bool.cyr`, `src/vp8.cyr`, `src/vp9.cyr` — bitstream/header layer |

The AV1 API a consumer calls, decode and encode: [`docs/api.md`](docs/api.md).

Per-module surface: [`docs/development/state.md`](docs/development/state.md). Only AV1 has
gone past the header layer so far — the other three are at their 0.7.0 baseline, awaiting
their arcs (0.9.x–0.11.x).

Shared core (`src/drishti.cyr`, `src/bits.cyr`, `src/ivf.cyr`): error
records + format sniff, an MSB-first bitreader/bitwriter with leb128 /
uvlc / exp-Golomb (the VLCs of all four families), and the IVF
test-bench container.

## Status — 0.8.10 (AV1: **drishti encodes video at a target bitrate and decides every coding tool by rate and distortion: pictures in, a standalone `.ivf` that `aomdec` and dav1d decode to exactly drishti's reconstruction, frame for frame**, at 64x64 and 128x128 superblocks, in every format drishti decodes, and lossless encodes back to the source byte for byte. The key frame chooses its partition tree, intra modes and luma transform by rate and distortion (0.8.7); every later picture is an inter frame with its motion searched and each block's mode and reference chosen by RD (0.8.8); an inter block may be intra, compound, inter-intra, OBMC or locally warped, with its filter and the partition tree searched, and every frame is deblocked, CDEF-filtered and restored at searched strengths (0.8.9). Since 0.8.10 rate control hits a target (VBR, CBR through a buffer, CQ with a floor), key frames come at an interval and at scene cuts decided by RD, the encoder's memory is bounded, screen content gets palettes and intra block copy, and natural motion gets eighth-sample vectors, the trellis, a local warp's refined vector and global motion (libaom's estimate, in IEEE doubles held bit for bit to libaom's compiled code). Against libaom 3.15.3, with every decision on, on the acceptance clips (natural pictures and a panned testsrc2, 176x144), it needs 36% and 71% fewer bytes than `aomenc --rt --cpu-used=8` for the same PSNR, and is +3.77% and −7.25% against `aomenc --cpu-used=8`, its good-quality speed 6 (gated, to within a point or two). **`make conformance` is 9101 matched / 0 KNOWN-GAP / 0 regressed / 0 skipped** — every hard decode case BIT-EXACT against libaom on every frame, with dav1d as a tiebreak. The gate is a standing matrix over every profile, bit depth (8/10/12) and chroma format (4:2:0, 4:2:2, 4:4:4, monochrome), GOPs to 90 frames with hidden frames and `show_existing_frame`, frame sizes from 1x1 up at both superblock sizes, superres and scaled references; it scores every frame of all 242 published libaom conformance vectors, libaom's invalid-stream corpus unit by unit, non-conformant libaom and SVT-AV1 output by its refusal code, streams from three encoders (libaom, rav1e, SVT-AV1), every sequence and frame header of the corpus rewritten to its exact bits, and every picture and clip drishti encodes, decoded by `aomdec` and dav1d frame for frame, with BD-rate checks on its decisions and against aomenc; it runs its cases side by side (about 106 minutes on 16 cores). Every coding tool decodes: quantizer matrices, film grain, intra block copy, large-scale tile, every operating point of a scalable stream, multi-tile, every segmentation feature, delta-q/lf, palette, compound/warp/OBMC/inter-intra, global motion. The decode path is hardened (0.8.5–0.8.6): the 8.2.4 exit and 8.2.6 symbol-range checks, the ends of every header and the `segment_id` range, a reconstruct guard on every block write, every allocation fault-injected, a streaming decoder at a fixed memory footprint, and corpus-guided fuzzing. drishti is correct, not fast: on one thread it decodes at 240 to 300 times dav1d's CPU time, and with every decision on it encodes at about a thousand to 2,600 times aomenc's, needing 17% and 45% fewer bytes than rav1e at its default speed (docs/benchmarks.md); 0.8.11 closes the AV1 arc. See docs/development/roadmap.md for the batched release plan through 0.8.11 — no "% done" is printed)

The bitstream/container/header layer of every family is built, spec-
derived, and adversarially tested (40,642 suite assertions + 7,429 fuzz
assertions, all green). The 0.7.x AV1 arc has reached its first
milestone — **profile-0 AV1 keyframes decode end-to-end to pixels, from raw
OBU bytes** — and the **in-loop filter layer is complete**: the **deblocking
loop filter** (`av1_deblock.cyr` — kernels + the whole-frame edge loop/driver),
the **CDEF** filter (`av1_cdef.cyr` — kernels + driver + the wired `cdef_idx`
read), and **loop restoration** (`av1_lr.cyr`, spec 7.17 — both **Wiener** +
**self-guided/SGR** kernels, the stripe-loop driver, the full `read_lr` bitstream
parse, and the `decode_tile` wiring) are all done and **chained** by the in-loop
filter pipeline (`av1_decode.cyr`, `av1_apply_loop_filters`), with **superres**
(spec 7.16) upscaling spliced in between CDEF and LR. The **frame-header filter
activation** step (`av1_lr_params_from_fh` + `av1_activate_intra_filters`) builds
the LR params and attaches the CDEF context straight from the parsed header.
The **tile-group OBU parser** (`av1_tile_group_parse`, spec 5.11.1) extracts each
tile's byte range (bounds-checked against hostile sizes), and the **frame-level
driver** (`av1_decode_frame`) ties it all together: from a parsed sequence + frame
header + the tile-group payload it assembles, decodes, and filters a keyframe
**all the way to pixels** — now for **multi-tile** frames (0.7.47–0.7.51) and
**use_superres** streams too. The **OBU-stream walk** (`av1_decode_obus`) closes the
loop: it parses the sequence + frame headers from raw OBU bytes and drives
`av1_decode_frame`, handling **both** the separate-OBU form (TD + sequence-header +
frame-header + tile-group OBUs) **and** the combined FRAME OBU (type 6 — the common
real-stream form; it byte-splits off the tile group per spec 5.10). A complete
keyframe bitstream decodes **from raw bytes all the way to pixels** — both forms
verified end-to-end, at 8/10/12-bit, single- and multi-tile, with or without
superres. **Inter prediction — every PRIMITIVE is in** (this section previously claimed "only
scaled-reference / BILINEAR MC remains"; both landed at 0.7.108/0.7.110, and the real remaining work is
not a primitive — see below): the leaf motion-compensation kernels (`av1_mc.cyr`: **Subpel_Filters**
0.7.57, **`put_8tap`** 0.7.58, **`emu_edge`** 0.7.59, each reference-confirmed against
dav1d) plus the **MC driver** (0.7.60), the **reference-frame buffer/DPB** + multi-frame
decode (`av1_dpb.cyr` 0.7.61), the complete **MV-prediction** arc (`av1_mv.cyr` 0.7.62–0.7.65),
the **complete inter mode-info bitstream-read layer** (`av1_intermode.cyr` 0.7.66–0.7.73), the
**MI-grid population** (0.7.74), **ALL the neighbour CDF contexts** (0.7.75–0.7.77), the **inter tile
decode** (0.7.84+), the three **motion modes** (LOCALWARP / GLOBALWARP / OBMC), the **temporal-MV arc**
(0.7.102–0.7.104), **inter-intra warp-blend** (0.7.105), **compound-global warp** (0.7.106), **BILINEAR**
(0.7.108) and **scaled-reference MC** (0.7.110). **As of 0.7.119 a MINIMAL inter frame decodes end-to-end
with witnessed motion** (single-ref, forward-only, degenerate/no-order-hint header) — the first time these
primitives ran from real bytes and moved pixels. What actually remains before a real `.ivf` decodes: the
**realistic order-hint header**, **compound / backward references** (needs `RefFrameSignBias`, never
derived), **cross-frame CDF inheritance**, the **intra-block fork** inside an inter frame, **segmentation**
and **delta-q/lf** — none of which is a "primitive." The honest, phased, checkable breakdown is in
[`docs/development/roadmap.md`](docs/development/roadmap.md) under **HONEST STATUS**.
The frame header, the entropy substrate, the shared YUV frame buffer, the
inverse transforms, the full intra-prediction layer, the dequantizer,
the reconstruct glue, the **coefficient reading loop** (with adaptive
CDFs), the block-decode CDF tables, the intra **mode-info reads**, the
**transform-size read**, the **transform-type derivation**, the
**residual driver**, the **partition tree**, and the **tile/frame loop**
(`decode_tile` driving a whole keyframe into a `DrFrame`) are in:

- **AV1** — OBU framing (parse / walk / write) + full-fidelity
  sequence-header parse + the complete uncompressed frame header
  (5.9.2, all frame types, cursor-true) with the reference-frame state
  machine (set_frame_refs, frame_size_with_refs, ref update) + the
  multi-symbol adaptive-CDF arithmetic (symbol) coder (spec 8.2,
  decoder + encoder) + the inverse transform block (spec 7.13: DCT /
  ADST / identity / WHT + the 2D driver) + the complete intra prediction
  layer (spec 7.11.2 + 7.11.5: DC / PAETH / SMOOTH + full directional with
  the intra edge filter/upsample + recursive filter-intra + chroma-from-
  luma, into the shared frame buffer) + the dequantizer (spec 7.12.2:
  Dc/Ac Qlookup + get_dc_quant/get_ac_quant) + the reconstruct process
  (spec 7.12.3: dequant → inverse transform → residual add → pixels) + the
  coefficient scan orders (spec 5.11.41: get_scan + the 32 scan tables) +
  the coefficient level contexts (spec 8.3.2: get_coeff_base_ctx / get_br_ctx)
  + all seven default coefficient CDF families (txb_skip / eob / dc_sign /
  coeff_base / coeff_br) + the coeffs() reading loop (spec 5.11.39: decode +
  inverse encode + the adaptive per-tile CDF context, round-trip tested) +
  the default non-coeff CDF tables (partition / mode / tx / CfL …) + the
  intra mode-info reads (spec 5.11.16 `intra_frame_mode_info`: skip / y+uv
  mode / CfL alphas / angle-delta / filter-intra, decode + inverse encode)
  with the shared block-size conversion tables + the intra transform-size
  read (spec 5.11.15 `read_tx_size`: the tx_depth split of Max_Tx_Size_Rect,
  decode + inverse encode) + the transform-type derivation (spec 5.11.48/40
  `compute_tx_type`: `intra_tx_type` read + `get_tx_set` + `Mode_To_Txfm`,
  spliced into the coeffs loop) + the residual driver (spec 5.11.34/36
  `residual()` / `transform_block()`: predict_intra → coeffs() → reconstruct()
  per tx block, with CfL + the BlockDecoded availability grid) — a transform
  block now decodes to pixels end-to-end — + the partition tree (spec 5.11.4/5
  `decode_partition` / `decode_block`: the recursive superblock partition + the
  per-block mode-info → tx-size → residual orchestration + MI grids, with a
  paired encode lane) + the tile/frame loop (spec 5.11.2 `decode_tile`: the
  superblock loop + CDF-context / symbol init, driving a whole keyframe into a
  `DrFrame`) — **a profile-0 AV1 keyframe decodes end-to-end to pixels** — + the
  **in-loop filter layer** (deblocking 7.14 / CDEF 7.15 / loop restoration 7.17,
  chained in `av1_apply_loop_filters`) + **superres** upscaling (spec 7.16) +
  **multi-tile** frames (frame-addressed MI grids + tile-group accumulation) +
  **8/10/12-bit** + **inter prediction** primitives complete (the MC kernels + driver, the DPB,
  the full MV-prediction + temporal-MV arc, all compound + inter-intra prediction, and all
  four warp forms + OBMC — every MC geometry, motion mode, compound/masked form, interpolation filter and reference geometry is in (scaled-reference MC wired 0.7.110, BILINEAR 0.7.108); inter FRAMES decode as of the 0.7.119-0.7.125 arc (the intra fork inside an inter frame 0.7.122/123, segmentation 0.7.125) and are BIT-EXACT vs `aomdec` as of 0.7.129; delta-q / delta-lf still reject the tile)
- **H.264** — Annex-B scan, NAL headers, emulation-prevention both
  directions, full SPS (incl. High-profile branch + crop math), PPS
- **H.265** — Annex-B scan, two-byte NAL headers, profile_tier_level,
  VPS/SPS/PPS with crop math and dimension-bomb guards
- **VP8/VP9** — the RFC 6386 boolean arithmetic coder (decoder AND
  encoder, bounds-hardened), VP8 frame framing + byte-exact writer,
  VP9 uncompressed header

AV1 decodes end-to-end to pixels, **keyframes and inter frames alike**, and
`make conformance` is **4664 matched / 0 known-gap / 0 regressed** against
`aomdec`, on every frame. The gate covers every profile, bit depth and chroma
format, long GOPs, frame sizes from 1x1 up, superres, scaled references,
scalable streams at every operating point, all 242 published libaom vectors,
streams from three encoders, and committed reproducers that run without
libaom. No coding tool rejects. Beyond it:
- the **encoder** is one keyframe so far (0.8.6–0.8.7): `av1_encode_keyframe`
  (`src/av1_enc.cyr`) codes any picture drishti decodes as a key frame, at
  64x64 or 128x128 superblocks, over a forward transform
  (`src/av1_ftx.cyr`, bit-exact with libaom's), a quantizer
  (`src/av1_fquant.cyr`) and header writers (`src/av1_hdrw.cyr`). Since
  0.8.7 it chooses its partition tree, each block's intra modes and its
  luma transform by rate and distortion (`src/av1_rd.cyr` and the symbol
  coder's estimator). Its `.ivf` decodes in `aomdec` and dav1d to exactly
  drishti's reconstruction, and lossless encodes to the source byte for
  byte. No inter frames and no rate control yet.

The honest, checkable breakdown, and why no "% done" is printed, is in
[`docs/development/roadmap.md`](docs/development/roadmap.md) under
**HONEST STATUS**.

The road to 1.0 is **one minor arc per codec**, in batched releases. AV1
ran **0.7.x** and closes in **0.8.x** (0.8.2 through 0.8.5 are out — the decode
batches — and the first five encode batches, 0.8.6 → 0.8.10; one left, 0.8.11). Then **0.9.x** is H.264, **0.10.x** H.265 and
**0.11.x** VP8/VP9, followed by a cross-family **audit** arc (0.12.x) and a
**freeze/documentation** arc (0.13.x) before the 1.0.0 close-out. Encode
lanes grow from the writer seeds already shipped. Full plan:
[`docs/development/roadmap.md`](docs/development/roadmap.md).

## Build

```sh
cyrius deps                                          # resolve stdlib deps into lib/
make build                                           # link-check (programs/smoke.cyr — exercises all families)
make test                                            # every tests/*.tcyr suite
make fuzz                                            # fuzz harness (tests/*.fcyr)
make bench                                           # benchmarks (tests/*.bcyr)
make dist                                            # regenerate dist/drishti.cyr
make conformance                                     # the external gate (needs aomenc/aomdec/ffmpeg/dav1d)
CONFORMANCE_LIST=1 scripts/conformance.sh            # list every case's name, running nothing
CONFORMANCE_ONLY='intercase .*_nat_' make conformance  # only the cases whose name matches (an extended regex)
CONFORMANCE_JOBS=1 make conformance                  # one case at a time (default: one per core)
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
- **Spec-first, multi-source** — every parse step is derived from the
  spec (sections cited inline) and cross-checked against multiple
  implementations, never ported from one. Citations:
  [`docs/sources.md`](docs/sources.md).
- **Trust no input byte** — encoded video is hostile data: every
  length checked, lying headers rejected, sticky error discipline
  throughout, fuzz-tested from day one at the container/VLC layer (tests/drishti.fcyr), and the AV1 decode path since 0.7.118 (tests/av1_decode.fcyr — mutated OBU streams into av1_decode_obus / av1_decode_stream).
  Fault-injected since 0.8.5: any allocation can be made to fail, and every failure must stop the
  decode with `DR_ERR_OOM` (`scripts/oom-sweep.sh`, `dr_alloc_sweep`). And memory-bounded: a streaming
  decoder serves each frame from an arena and a frame pool, so a long stream settles at a fixed footprint
  ([ADR 0002](docs/adr/0002-decoder-memory-frame-arena-and-pool.md)); a frame `av1_decoder_decode` returns is
  valid until the next call.

## License

GPL-3.0-only. The code drishti adapts from libaom, rav1e and dav1d, and those projects' licences, are
listed in [`NOTICE.md`](NOTICE.md).
