# drishti — Roadmap

> Milestone plan through v1.0. State lives in [`state.md`](state.md);
> this file is the sequencing — what ships, in what order.
>
> **Shape of the repo**: ONE repo, codec families as flat `[lib]`
> modules (the shravan model — [ADR 0001](../adr/0001-one-repo-module-per-codec.md)).
> The path to 1.0 is **one minor arc per codec**. Each family takes its
> line from the "bitstream/header layer" (all shipped at **0.7.0**) to
> **100%**: decode conformance-clean, plus encode round-trip-clean where
> encode is in charter. A cross-family **audit** arc and a
> **freeze/documentation** arc follow, then the 1.0.0 close-out.
>
> AV1 is the exception that set the rules below. It ran the whole 0.7.x
> line (132 releases) and closes in **0.8.x**, the live plan. The 0.7.x
> build log is kept as an appendix at the end of this file.

## How releases are cut — every arc, from 0.8.2 on

AV1 took 132 releases to reach a conformance-clean decoder because the unit of release was one
item. These rules exist so no arc does that again.

1. **A release is a BATCH** with ONE stated outcome. No release ships a single item.
2. **The outcome is the acceptance test.** A release is done when its outcome is demonstrable
   against a gate, not when its bullet list is ticked.
3. **AV1's cap.** AV1's close-out is capped at a dozen releases, 0.8.0–0.8.11: scope moves
   between its batches, and the count does not grow. Going past it is the user's decision,
   recorded in the CHANGELOG, never a silent extra
   patch.
4. **A bite is committed when it is finished and green** (gates run, witness in place), and work
   continues on the next bite of the same release. A bite is not a release.
5. **No new labels.** Findings are named for what BREAKS ("inter-frame symbol desync"), not with
   codes. The retired codes are decoded in the legend under § 0.8.x.
6. **The steps of a cut**, in their order, are in [`docs/guides/releasing.md`](../guides/releasing.md) (0.11.3).

## The path to 1.0 — minor arc per codec

| Arc | Owner | Target | Charter | Releases |
|-----|-------|--------|---------|----------|
| **0.7.x** | **AV1** | decode conformance-clean on the gate — **closed** | — | 0.7.0–0.7.131 (history) |
| **0.8.x** | **AV1** | decode + encode → 100% — **closed** | replaces dav1d + rav1e | 0.8.0–0.8.11, then 0.8.12 (the P(-1) pass, the user's decision) |
| **0.9.x** | **H.264/AVC** | decode + encode → openh264 parity (progressive 8-bit 4:2:0, Constrained Baseline / Main / High) — **closed** | replaces openh264 | 0.9.0–0.9.7, then 0.9.8 (the P(-1) pass, the user's decision) |
| **0.10.x** | **H.265/HEVC** | decode → 100% (Main and Main 10) — **closed** | replaces libde265 (encode out of charter) | 0.10.0–0.10.7, the last the P(-1) pass |
| **0.11.x** | **VP8/VP9** | decode + encode → 100% — **closed** | replaces libvpx | 0.11.0 (VP8 decodes), 0.11.1 (VP9 is read), 0.11.2 (its key and intra-only pictures), 0.11.3 (VP9 decodes), 0.11.4 (both decoders hardened and fast), 0.11.5 (VP8 encodes), 0.11.6 (VP9 encodes key frames), 0.11.7 (VP9 encodes), 0.11.8 (both hit a target bitrate), 0.11.9 (the family is complete) and 0.11.10, the P(-1) pass |
| **0.12.x** | **Audit** | cross-family security + correctness | find → adversarially verify → harden | — |
| **0.13.x** | **Freeze + docs** | API freeze, benchmarks, consumer | no behavior change | — |
| **1.0.0** | **Close-out** | clean cut, all criteria green | — | one |

Every arc after AV1 moved one minor later when AV1's close-out moved into 0.8.x (2026-11-13).

> **Why 0.7.0 as the baseline** (not 0.1.0): the shared substrate plus
> every family's full bitstream/container/header layer is a large,
> already-hardened surface (2,220 suite + 1,140 fuzz assertions) —
> "almost ready for v1, but not quite." The remaining distance is the
> per-codec decode/encode completion arcs below. Minor versions run
> past 9 by SemVer (`0.10.0 > 0.9.0`).

## v1.0 criteria (ecosystem standard)

- [ ] All four families at their charter target (AV1 dec+enc, H.264
      dec+enc, H.265 dec, VP8/VP9 dec+enc), each conformance-clean
      (decode) / round-trip-clean (encode) — arcs 0.8.x–0.11.x
- [ ] Security audit pass (`docs/audit/YYYY-MM-DD-audit.md`) — arc 0.12.x
- [ ] Public API frozen — `docs/api.md`, every exported symbol
      documented and tested — arc 0.13.x (AV1's surface documented
      since 0.8.11, H.264's since 0.9.7, H.265's since 0.10.2, VP8's
      and VP9's since 0.11.9)
- [ ] Benchmarks captured (`docs/benchmarks.md`) — arc 0.13.x (AV1's
      since 0.8.11, H.264's since 0.9.7, H.265's since 0.10.6, VP8's
      and VP9's since 0.11.9)
- [ ] At least one downstream consumer green (tarang / tazama / jalwa /
      aethersafta) — arc 0.13.x
- [ ] CHANGELOG complete from 0.7.0 onward

## 0.7.0 — baseline (done)

Shipped for all four families at once, so the arcs below start from a
common floor:

- **Shared core** (`dr_`): error record + per-family code bands, format
  sniff; MSB-first bitreader/bitwriter with sticky-error discipline;
  leb128 (AV1 4.10.5), uvlc (4.10.3), exp-Golomb ue/se (H.264 9.1 /
  H.265 9.2) — read AND write (the encode-lane seed); IVF read/write;
  the `dr_br_set_err` / `dr_bw_set_err` latch seam.
- **AV1**: OBU parse/walk/write + sequence-header parse (both paths).
- **H.264**: Annex-B scan, NAL headers, EPB both directions, full SPS
  (incl. High branch + crop) + PPS.
- **H.265**: strict Annex-B scan, two-byte NAL headers, profile_tier_level,
  VPS/SPS/PPS with crop math + dimension-bomb guard.
- **VP8/VP9**: the RFC 6386 boolean coder (decode + encode), VP8 framing
  + writer, VP9 uncompressed header.

## Shared substrate — grows *within* the arcs (demand-gated)

Not its own arc; these land inside whichever codec arc first needs them:

- **YUV frame-buffer / plane types** — **done (0.7.3)**: `src/frame.cyr`,
  the shared `DrFrame` planar-frame record (1/3 planes, 16-bit samples
  for 8/10/12-bit, subsampling, padding border, `dr_clip1`). Landed with
  the AV1 intra-decode milestone; VP8/H.26x reuse it.
- **Entropy-coder consolidation watch** — CABAC (H.264/H.265),
  multi-symbol adaptive-CDF (AV1), and the boolean coder (VP8/VP9) stay
  per-family until real overlap proves out. Do NOT unify speculatively.
- **Conformance-vector harness** — a shared runner lands with the first
  family's conformance sub-arc, then the others reuse it.
- **Container scope** — IVF is the test-bench container; MP4/WebM demux
  is out of scope for drishti (a future container lib's job).

---

## 0.7.x — AV1 to a conformance-clean decoder on the gate (closed: 0.7.0 → 0.7.131)

What the line delivered, measured: **`make conformance` is 33 matched / 0 KNOWN-GAP / 0 regressed
as of 0.7.129.** That covers all eight published libaom vectors, the generated corpus with and
without loop filters, the odd-MI geometries, the 128-superblock reproducers and a committed 6-frame
inter stream. Every case is bit-exact against `aomdec`, keyframes and inter frames alike.

0.7.130 and 0.7.131 were toolchain cuts (cyrius 6.4.78 → 6.6.2 → 6.6.20). No AV1 decode logic
changed after 0.7.129: 0.7.131 only reworded comments and re-indented files.

The build log is the **Appendix** at the end of this file, and the per-release detail is in
[`CHANGELOG.md`](../../CHANGELOG.md).

The unit was the problem, not the work. One item per release turned a large-but-finite job into
132 releases; the rules at the top of this file are the correction.

## 0.8.x — AV1 closed: decode + encode at charter, in a dozen releases (0.8.0 → 0.8.11)

**Closed at 0.8.11 (2026-12-07).** This was the plan of record. It replaced the 14-release plan
(0.7.129 → 0.7.142), whose release numbers went to toolchain cuts before any of its open batches
shipped. Only 0.7.129 of that plan was done. Everything else in it is here, consolidated from 13
open releases into 10.

**The charter does not change and nothing is deferred out of this line.** `0.8.x` = AV1 decode
conformance-clean **and** encode round-trip-clean, in twelve releases, 0.8.0 → 0.8.11. 0.8.0 and
0.8.1 were toolchain-only (cyrius 6.7.9, 6.7.18), so **ten batches remain, 0.8.2 → 0.8.11**. Four
close decode, and six build the encoder.

> ### HONEST STATUS as of 0.8.11 — the line is closed; read this before believing any "complete"
>
> **There is no single completion number, and this doc will not print one.** Through 0.7.x the metric was
> "patches remaining", and it went **~35–55 → ~15–30 → (real) ~90+**: it went UP as work got done, because it was
> lowballed the whole time, and "nearly done" persisted for ~60 releases. What follows is only what a gate checks
> (decodes / encodes / refuses / diverges), and what each gate does not cover.
>
> **DECODE — externally verified.** `make conformance` is **9311 matched / 0 KNOWN-GAP / 0 regressed / 0 skipped** at
> the 0.8.11 cut, its decode and encode cases together. Every hard case is BIT-EXACT against `aomdec` on every frame,
> key frames and inter frames alike, with dav1d as a tie-break; large-scale tile lists are scored against libaom's own
> `lightfield_tile_list_decoder`, and libaom's invalid-stream corpus unit by unit against `aomdec --keep-going`. The
> gate cannot score a non-run as a pass: a missing fixture fails, and skipped cases are counted (exit 2). It covers
> every profile, bit depth (8/10/12) and chroma format (4:2:0, 4:2:2, 4:4:4, monochrome); GOPs to 90 frames with hidden
> frames, `show_existing_frame` and SWITCH frames; frame sizes from 1x1 up at both superblock sizes; superres and scaled
> references; every coding tool (none is refused), film grain, large-scale tile and scalable streams at every operating
> point; all 242 published libaom vectors; streams from libaom, rav1e and SVT-AV1. The decode path checks its input (the
> 8.2.4 exit, the 8.2.6 symbol range, the 7.12.3 reconstruct guard, the ends of the headers, the `segment_id` range);
> fails cleanly at each allocation site the committed reproducers reach (fault-injected: 167 of the decode lane's 315
> sites, one stream at every allocation and the rest at sampled occurrences, while each suite sweeps its own module
> in-process); holds a fixed memory footprint; and is fuzzed from the corpus.
>
> **ENCODE — externally verified.** Every picture and clip drishti encodes in `make conformance` decodes in `aomdec` and
> dav1d to exactly drishti's reconstruction, frame for frame, and in drishti's own decoder too. The encoder cases cover
> every format at every bit depth, both superblock sizes, sizes from 1x1 up (the size sweep at 4:2:0 and 8 bits,
> deciding nothing and everything, 0.8.11 bite 1; the other formats at fixed sizes), every rate control mode (VBR, CBR,
> CQ), and key frames at an interval and at scene cuts; lossless encodes come back as the source byte for byte.
> `tests/av1_enc.fcyr` fuzzes the encoder with random configurations (0.8.11 bite 2). What it decides, by rate and
> distortion unless noted: the partition tree on key and inter frames; the intra modes (13 luma modes, filter intra,
> angle deltas, the chroma modes and CfL); on key frames, the luma transform size and type; the motion (a pattern search
> to quarter samples, eighth below qindex 128); the reference (a LAST / LAST2 / LAST3 ring and GOLDEN); intra blocks in
> inter frames; compound prediction and its types; inter-intra; OBMC and local warp, the warp's vector refined; the
> interpolation filter; the deblocking levels (by SSE, as libaom searches them); the CDEF and loop restoration
> (self-guided and Wiener) strengths; palettes; intra block copy; the trellis; global motion (by libaom's
> error-advantage test). Deciding all of it but intra block copy and scene cuts, against libaom 3.15.3 on the acceptance
> clips (gated): **+3.77% / −7.25% BD-rate against `aomenc --good --cpu-used=8`**, −36.25% / −70.84% against `aomenc
> --rt --cpu-used=8`; against rav1e at its default speed, −17.29% / −45.18% ([`docs/benchmarks.md`](../benchmarks.md)).
>
> **What is NOT done, or NOT measured — stated so that nothing above reads as more than it is:**
> - **Speed.** One optimization pass (0.8.12: decode five to six and a half times fewer instructions than 0.8.11,
>   encode two to two and a half), held bit-exact. On one thread drishti decodes at 36–40 times dav1d's CPU time and,
>   deciding everything, encodes at 550 to 1,400 times `aomenc --good`'s ([`docs/benchmarks.md`](../benchmarks.md)).
>   It has no threads and no SIMD.
> - **The encoder's frame structure:** pictures in display order; no hierarchical GOP, no alt-ref, no lookahead. A
>   `--lag-in-frames`-style lookahead was planned for 0.8.10 "if RC needs it", and not built. Told the clip's length,
>   VBR and CBR land within 2.3% of the target on natural pictures and 0.5% on synthetic pans over 64 pictures; CBR
>   on a stream whose length it is not told runs over, by up to +21% on natural pictures at a 6 s buffer (+3.6% at
>   250 ms). That untold case is where a lookahead would help.
> - **No primary reference frame:** every inter frame starts from the default CDFs and no past frame state; no
>   temporal motion vectors (`use_ref_frame_mvs` 0) and no skip mode.
> - **Transforms on inter frames:** every inter frame codes its blocks at the largest transform with DCT_DCT, intra
>   blocks in it included; the transform size and type are decided on key frames only, for luma.
> - **One tile:** every frame is coded as one tile, so a picture wider than 4096 samples or larger than the spec's
>   MAX_TILE_AREA is refused with `DR_ERR_UNSUPPORTED`.
> - **Not coded at all:** segmentation (so no adaptive quantization), delta-q / delta-lf, quantizer matrices, superres
>   or resized frames, film grain.
> - **The encoder's block shapes:** no extended partitions (HORZ_A / _B, VERT_A / _B, HORZ_4 / VERT_4) and no block
>   under 8x8; palettes and intra block copy are decided from 8x8 up.
> - **Its searches are libaom's good-quality speed 6, or simpler:** global motion of ROTZOOM models only; a NEWMV
>   searched once, by SAD on the simple prediction, and again only for a local warp.
> - **What the encoder measurements cover:** small pictures (the largest encoder case is 512x288) and short clips (at
>   most 64 pictures). Nothing measures large pictures or long clips.
> - **One open question, measured, and not charter work:** the trellis costs +1.31% BD-rate on the testsrc2 pan, where
>   libaom's own trellis gains −0.27%. Chroma takes most of the loss; the function is libaom's, block for block, and
>   the cause is not found.
> - **A gate measures its corpus, not the codec.** The CfL edge-chroma bug of 0.7.128 decoded wrongly on a green gate
>   until a stream exercised it; whatever the corpus does not exercise is not verified.

**Order of the batches.** The gate is hardened first, because every later outcome is measured by
it. Decode then widens in three steps: what a stock `aomenc` stream uses, then every stream shape,
then every tool. Decode closes on the full published corpus before encode starts.

#### Decode — 0.8.2 to 0.8.5

| Release | Outcome (the acceptance test) | Batched work |
|---|---|---|
| **0.8.2** (released 2026-11-13) | **No `DR_ERR_UNSUPPORTED` on a stock `aomenc` stream at any preset, on a gate that cannot score a non-run as a pass.** | **The gate first:** a missing fixture FAILS; a `skipped=` counter; a failed vector fetch is not a pass. Then per-superblock delta-q / delta-lf on both lanes; block-level lossless from `LosslessArray[segment_id]`; ~~temporal segmentation (`PrevSegmentIds` + the DPB-saved map), including the copied map and feature data~~ (done: `load_previous`, per-slot `SavedSegmentIds`, `seg_id_predicted`; libaom variance-AQ and realtime cyclic-refresh streams bit-exact); ~~the segment `SEG_LVL_ALT_LF_Y_V + i` filter-level add (7.14.5) and `read_skip`'s `SEG_LVL_SKIP` force (5.11.11)~~ (done: every segment feature is applied and segmentation gates nothing; libaom realtime ROI-skip streams bit-exact, committed as `tests/repro/roi-skip-*`); ~~the spatial-segmentation INTER divergence~~ (done: it was the intra-in-inter `tx_depth` context ignoring inter neighbours, not segmentation); ~~the cross-frame CDF-inheritance follow-ons (`context_update_tile_id` multi-tile save, the `disable_frame_end_update_cdf` witness, a show_existing KEY_FRAME re-saving the shown slot's CDF bundle into every slot)~~ (done: the context tile is snapshotted, the show_existing KEY re-saves its CDFs and gm params; libaom multi-tile and frame-parallel streams bit-exact); ~~bound the `av1_read_cdef` / `av1_write_cdef` fill loops, which are safe today only by the forced-partition invariant~~ (done: `av1_cdef_fill` clips to the grid, both lanes).; palette pulled in from 0.8.4 (done: `src/av1_palette.cyr`, both lanes) because libaom's default screen-content detector sets `allow_screen_content_tools` on ordinary content — the stock default encode now decodes bit-exact |
| **0.8.3** (released 2026-11-15) | **Real streams in every shape: a long GOP and the full geometry/format matrix decode bit-exact vs `aomdec`**, as a standing matrix in `make conformance`. | ~~GOPs beyond 4 frames, `show_existing_frame`, switch frames, the DPB under real refresh patterns~~ (done, bite 1: the streaming decoder `av1_decoder_*` lifts the harness's 9-frame cap, and nine libaom GOP cases — 90-frame default / lag-35 / 2-pass GOPs with hidden frames, `show_existing` and all eight refresh slots, repeated keyframes, realtime, error-resilient, SWITCH frames, no order hints, no motion-field MVs — are bit-exact on every frame; the published vectors are now scored on every frame, which exposed the `av1-1-b8-05-mv` frame 3 entropy desync, also seen at `--cpu-used=0`); the full 7.21 reference reload (a `show_existing` KEY frame: no encoder tried emits one — libaom `--enable-fwd-kf` included, and SVT-AV1's open GOP shows INTRA_ONLY frames instead, now gated as `svtopen_176x144` — so the KEY reload stays unit-witnessed); ~~multi-tile inter frames beyond the 0.8.2 coverage~~ (done across bites 3 and 6: superres at 4 tile columns and random resize at 2x2 tiles; ~~`AV1TILE_REF0S` missing from `av1_tile_share_grids`~~ fixed in 0.8.2; libaom 2-, 4- and 2x2-tile inter streams are gated bit-exact); ~~the odd-MI inter divergence with lookahead~~ (done, bite 2: the decode allocation covered the MI grid, not the superblock grid, so a bottom- or right-edge inter block's MC was trimmed to its in-grid extent, and 4 chroma rows or columns selected the 4-tap filter where the nominal size selects the 8-tap one; the same undersized allocation let a 128x128 intra block write up to 16 rows past the plane's border, a heap overflow. Allocating to the superblock grid fixes both; two committed reproducers and six generated odd-MI inter cases are gated, every one failing on the pre-fix decoder); ~~the entropy desync on `av1-1-b8-05-mv` frame 3 and `--cpu-used=0` streams~~ (done, bite 5: the `compound_idx` context's order-hint term, `fwd == bck` over the BLOCK's two references, was threaded in from the tile as a constant 0 since 0.7.77; now derived per block on both lanes, unclamped; the published vector's two frames are no longer known gaps); ~~superres~~ (done, bite 3: the 7.16 tap clamp is the MI-aligned width, so taps read the overhang columns; eight superres cases — fixed, random, 128-SB, odd, multi-tile, realtime, with LR, and resize + superres through a new variable-size judge — are gated, every one failing on the pre-fix decoder); ~~4:2:2 / 4:4:4 / monochrome end-to-end~~ (done at 8-bit, bite 4: they already decoded bit-exact — no decoder change — and are now a standing matrix: 13 generated cases over GOPs, realtime, screen content with chroma palettes, superres with chroma loop restoration, 128-SB and odd MI, three committed reproducers, and libaom's published `av1-1-b8-24-monochrome`, whose md5s checksum an I420 image with neutral chroma); ~~10/12-bit vs `aomdec`~~ (done, bite 7: no decoder change was needed — 19 generated cases at 10 and 12 bits over every format and the format-sensitive tools (superres + LR, resize, cpu-used 0, screen content, 128-SB, realtime, lossless), rav1e for the 12-bit 4:4:4 / 4:2:2 libaom cannot encode, three committed reproducers, and 8 published 10-bit vectors); ~~a dimension sweep (odd MI, non-multiple-of-8, superres, scaled refs) wired into the gate, not hand-run~~ (done, bite 6: 16 geometries from 1x1 to 257x31 at both superblock sizes, 10 scaled-reference cases — every fixed denominator class, 2x up and down, random sizes with 128-SB / tiles / lookahead / realtime / cpu-used 2 — and libaom's published `av1-1-b8-03-sizeup` / `sizedown`, remuxed from .mkv; it found OBMC's overlap still trimmed to the VISIBLE plane, the bite-2 odd-MI defect in the one MC path that fix had not reached) |
| **0.8.4** (released 2026-11-15) | **Every AV1 coding tool decodes; any reject left is deliberate and documented.** | ~~Screen content: intra block copy (5.11.7; palette moved to 0.8.2), as `--tune-content=screen` keyframes that use it still reject~~ (done, bite 3: an `allow_intrabc` intra frame decodes on the inter lane — `use_intrabc`, the displacement vector from `find_mv_stack` + `assign_mv`'s fallback, `is_mv_valid` enforced, prediction from the current frame read to the MI grid; 14 libaom screen-content cases and four reproducers gated bit-exact); ~~quantizer matrices (`using_qmatrix`, 7.12.3 step 1b, with the per-segment `SegQMLevel` of 5.9.2 — lossless segments use level 15)~~ (done, bite 1: `src/av1_qm.cyr` stores each level's fundamental matrices and expands them by the 9.5.2 subsampling, proven entry-for-entry against the spec table by `scripts/refs/qm_ref.py`, which also found libaom stores its table TRANSPOSED; both lanes apply them per transform block; the 4 `qmon` known gaps decode, and 13 more libaom / SVT-AV1 QM cases plus two committed reproducers are gated bit-exact); ~~film-grain synthesis (7.18.3, parsed and discarded today)~~ (done, bite 2: every `film_grain_params` element is kept with its conformance limits enforced, saved / loaded per slot for show_existing_frame and update_grain 0, and the output process synthesises the grain onto a copy, stripe by stripe; before it, grain streams decoded GRAIN-FREE with no error — 0/10 on both published grain vectors, now 10/10; 27 libaom / SVT-AV1 / rav1e grain cases and three reproducers gated); ~~scalability / operating-point select + `drop_obu`~~ (done, bite 5: it never rejected — every layer was decoded whatever the operating point, which equals libaom at point 0, so the published svc vectors already matched; `av1_decoder_set_operating_point` + `choose_operating_point`'s fall-back + 5.3.1's `drop_obu` in both OBU walks now decode any point; eight libaom `svc_encoder_rtc` configurations at every operating point in two packings, the published svc vectors at every point, and two reproducers gated bit-exact vs `aomdec --oppoint` with dav1d agreeing); ~~large-scale tile / `OBU_TILE_LIST`~~ (done, bite 4: `src/av1_lst.cyr` decodes a tile list OBU against application-supplied anchors — each entry's anchor bound to `ref_frame_idx[ 0 ]` in a scratch DPB, the tile decoded without CDF adaptation or filters and placed in raster order, the tile window's grid state reset per entry; every anchor and list of five libaom lightfield configurations and two reproducers gated bit-exact vs `lightfield_tile_list_decoder`) |
| **0.8.5** (released 2026-11-16) | **DECODE IS CONFORMANCE-CLEAN: the FULL published `aom-test-data` corpus decodes every frame bit-exactly**, and the decode path is fuzzed and fault-injected. | ~~The complete published corpus gated, every frame, not just keyframes~~ (done, bite 1: all 242 vectors of libaom's `test_vectors.cc` bit-exact on every frame with no decoder change — 217 newly gated, including all 128 quantizer and 100 size vectors — and the harness now also fails a frame output past the last md5 line); ~~libaom's invalid-stream corpus~~ (done, bite 2: the 23 streams of `invalid_file_test.cc`, header-normalised as libaom's test reads them — no crash or hang, and 21 match libaom unit for unit; it found two defects, held as known gaps until fixed: the 8.2.4 exit-process trailing-bit / zero-padding check, which drishti's exit never made (`invalid-oss-fuzz-10227`), and the superres minimum width, where libaom and dav1d take `max(formula, Min(16, UpscaledWidth))` (`invalid-oss-fuzz-10117`, and libaom's own superres encodes below 32 samples wide); `invalid-oss-fuzz-10779`'s final size-less OBU is a deliberate libaom / dav1d split where drishti matches dav1d); ~~the 8.2.4 exit-process padding check~~ (done, bite 4: the trailing bit and the zero padding are now enforced, so `invalid-oss-fuzz-10227` is refused as libaom and dav1d refuse it and the gate holds no known gap; the check exposed an encoder-lane bug — a test plan's zero coefficient at the EOB coded as coeff_base_eob -1, reading cdf[-1] — and the encoder now refuses any symbol outside [0, n)); ~~the superres minimum width (with small-width superres cases gated)~~ (done, bite 3: FrameWidth floored at `Min(16, UpscaledWidth)` and superres treated as scaling only when the widths differ, as libaom and dav1d both do; libaom's own superres encodes 8 to 30 samples wide now decode bit-exact, ten cases and two reproducers gated); ~~the `av1_sym_decode` symbol-range bound~~ (done, bite 5: 8.2.6's precondition — N > 1, `cdf[ N-1 ] == 1 << 15`, every entry read in `[0, 1 << 15]` — checked on every symbol in both lanes, `DR_ERR_BOUNDS` on a violation; a sweep of every suite and every gated stream satisfies it); ~~the 7.12.3 reconstruct guard~~ (done, bite 6: reconstruct and intra / CfL / palette prediction bound their write footprint by the plane's memory (`dr_frame_block_inside`) and refuse with `DR_ERR_BOUNDS`, and the intra lane now carries a transform block's error to the tile instead of dropping it; it found a test fixture writing 8 rows past its frame); ~~OOM fault injection~~ (done, bite 7: every `src/` allocation goes through `dr_alloc`, which can be made to fail at the k-th call; a per-site sweep of the committed reproducers — every allocation site the decode lane reaches, failed at its first, last and three spaced occurrences — is a `make conformance` section, and each suite sweeps its module's operations in-process with `dr_alloc_sweep`. It found ~45 unchecked allocations (most of them per-block or per-sample scratch, now persistent), crashes in lazily-built tables, and SILENT mis-decodes on OOM: a quantizer-matrix table built one byte low and cached, a lazily-built palette context read as "no palette", a skipped motion-field save and a dropped motion-field estimation (stale or missing temporal candidates), plus dropped and mislabelled errors on both lanes); ~~bound the decoder's memory~~ (done, bite 8: found in bite 7 — every decoded frame allocated ~35–60 bytes per pixel that nothing reclaimed. Now a streaming decoder serves each frame from an arena rewound at the next frame start and takes its frames from a pool swept there, the reference slots own copies of what they save, and only what outlives a frame is kept ([ADR 0002](../adr/0002-decoder-memory-frame-arena-and-pool.md)); every committed reproducer fed four times through one decoder takes no memory after its second pass and decodes bit-exact on every pass, under a poisoned arena, as a `make conformance` section; the returned frame is now valid until the next call); ~~corpus-guided fuzzing~~ (done, bite 10: `tests/av1_corpus.fcyr` mutates 18 committed reproducers — every coding tool, large-scale tile files through their anchors — with structure-aware operators and outcome-signature guidance, under oracles for crashes and hangs, reads outside the input (each unit fenced against a guard page), documented sticky codes, sane frames, and the same outcome with the decoder's memory poisoned and not; `make fuzz` runs a short campaign, `scripts/fuzz-campaign.sh` long ones. It found the frame size limit — new in the same bite, with `av1_decoder_reset` — escaped by a large-scale tile list's output frame, now checked); ~~restore the missing `scripts/refs/` MC generators~~ (done, bite 11: `mc_subpel_ref.py`, `mc_put8tap_ref.py` and `emu_edge_ref.py` replace the lost dav1d-only scratch ports, each transcribing the SPEC and dav1d and asserting them equal — the table halved from the spec's and equal to dav1d's entry for entry, the two-pass convolve equal to `put_8tap_c` on 6,108 blocks, the per-sample clamp equal to `emu_edge_c` on 186,624 fetches — and `bilinear_mc_ref.py` already re-derived the driver's; it found dav1d's H-only rounding constant untested, a mutation of it surviving every kernel case, now pinned by three boundary cases that catch every wrong value); ~~restore the still-missing motion-vector and superres `scripts/refs/` generators~~ (done, bite 12: `mv_ref.py` and `find_mv_stack_ref.py`, `upscale_filter_ref.py` and `superres_upscale_ref.py` — libaom's global-MV and lowering forms and dav1d's `resize_c`, geometry and filter table asserted equal to the spec, `find_mv_stack` spec-only with the corpus as its external check; no citation points at a lost generator any more. It found five Cyrius mutants surviving `tests/av1_mv.tcyr` — scan parity terms under fixtures that laid one MV over the cell a wrong probe would hit, and both compound extra-search combine branches no case took — now killed by decoys and three new cases; and the spec numbers of sorting / extra search / add extra MV candidate, cited rotated since 0.7.63); ~~settle the warp `LS_MAT` accumulator clamp against the instrumented libaom in `ref/` (whether it exists, and its bounds; `src/av1_mv.cyr` leaves it unmodelled)~~ (done, bite 9: none exists — libaom's `LS_MAT_MIN` / `MAX` are debug asserts compiled out of release builds, and the spec and dav1d bound nothing — and none is needed: `scripts/refs/warp_ls_bounds_ref.py` proves from the 7.10.4 geometry that every sum stays within 63% of libaom's asserted range for any stream, and that det is a multiple of 16, so the `divShift < 0` path where libaom's `int16_t` would wrap never runs; an assert-enabled, instrumented libaom over the whole corpus agrees, 44,206 estimations and 0 aborts); the two streams others refuse that drishti decodes — **carried to 0.8.6** at the cut (the acceptance outcome above held without it) |

#### Encode — 0.8.6 to 0.8.11

When this table was written (0.8.1), the `av1_encode_*` surface was a plan-replay bitstream WRITER. Every syntax
element had a working inverse, each round-trip tested, and everything that DECIDES was missing: forward transform,
quantiser, mode decision, motion search, rate control and header emission. 0.8.6 to 0.8.10 built all of it, and
0.8.11 closed the line. These were the biggest releases in the table, sized that way on purpose.

| Release | Outcome (the acceptance test) | Batched work |
|---|---|---|
| **0.8.6** (released 2026-11-18) | **drishti emits a standalone `.ivf` that `aomdec` DECODES**, at both superblock sizes. Ugly, intra-only, fixed-QP, but a real file from drishti alone. | ~~Forward transform (DCT/ADST/identity/WHT, the 7.13 inverses transposed)~~ (done, bite 2: `src/av1_ftx.cyr`, the spec's inverse transposed at the spec's 12-bit constants, the WHT by its exact inverse lifting; every 1D forward proven the exact transpose of the inverse in `scripts/refs/fwd_txfm_ref.py`, and bit-exact with libaom's own forward transform, compiled from `ref/`, on every kernel, all 193 legal (size, type) pairs and the lossless WHT once libaom's 10..13-bit cosines are set to 12); ~~quantiser + the `Qlookup` forward path~~ (done, bite 3: `src/av1_fquant.cyr`, the inverse of 7.12.3 at the decoder's own `get_dc_quant` / `get_ac_quant` steps and matrix weights: libaom's dead-zone B rule set in exact arithmetic, equal to libaom's own quantizer, compiled from `ref/`, wherever its 16-bit reciprocal divides exactly; lossless blocks pass through exactly); ~~sequence-header / frame-header / OBU / IVF WRITERS, so nothing is hand-built~~ (done, bite 4: `src/av1_hdrw.cyr`, each writer the exact inverse of its parser over the same record — all of 5.5, the 5.9.2 intra and shown-existing frame header (an inter frame's header is roadmap 0.8.8), the tile group and frame OBUs — refusing any record, uncoded fields included, that its parser would not read back word for word; every sequence and intra frame header of 471 corpus streams rewritten to its exact bits, and five streams the writers alone build decoded by drishti identically to `aomdec`, with dav1d agreeing); ~~a fixed partition + DC-mode intra encoder driving them~~ (done, bite 5: `src/av1_enc.cyr` — `av1_encode_keyframe` / `av1_encode_keyframe_ivf`, one key frame at a fixed square block size, DC_PRED everywhere, the largest transform, the bite-2/3 transform and quantizer, skip when the levels are zero; its reconstruction is the decoder's own code on the decoder's data, through one hook in `av1_transform_block`; ten ffmpeg pictures in every format and depth decode in `aomdec` and dav1d to drishti's output, and the lossless ones to the source file byte for byte); ~~the encode lane at 128x128 superblocks (`av1_tile_set_sb128` has never been called on an encode tile, so that path has never run)~~ (done, bite 6: the keyframe encoder takes `sb128` and `BLOCK_128X128` blocks, and six 128x128-superblock cases — each probe-checked for `use_128x128_superblock` — decode in `aomdec` and dav1d to drishti's output, the lossless ones to the source; the plan-driven `av1_encode_tile` ran its sbSize branch for the first time, with loop-restoration units at four per superblock); ~~**carried from 0.8.5 (decode):** find what dav1d 1.5.4 and libaom 3.14.1 detect in libaom-3.15.3 `--aq-mode=2 --cq-level=0` streams that drishti decodes without error, and likewise in an SVT-AV1 4.2.0 stream with chroma qindex offsets (`--enable-qm 1 --chroma-u-ac-qindex-offset 20 --chroma-v-ac-qindex-offset -30`, found 0.8.4) that `aomdec` refuses as "Corrupt frame detected" and dav1d refuses too, while drishti decodes its first frame~~ (done, bite 1: three checks decide them, and drishti now refuses every such stream at libaom's unit for libaom's reason. **New:** the ends of the headers, 5.3.4 `trailing_bits` and 5.3.5 `byte_alignment`, never looked at before; the SVT-AV1 frame headers fail them, as aomdec's "byte_alignment() is not all 0 bits" says (`AV1_ERR_BAD_TRAILING`). **New:** 6.10.8's `segment_id` range, which drishti used to CLAMP; some `--aq-mode=2` encodes break it, as aomdec's "Corrupted segment_ids" says (`AV1_ERR_BAD_SEGMENT_ID`). **Since 0.8.5 bite 4:** the tile exit process, which refuses the other `--aq-mode=2` encodes, so that half was already closed, unnoticed. A 90-stream sweep matched `aomdec` unit for unit, verdict and reason, and three committed reproducers gate one of each by its error code) |
| **0.8.7** (released 2026-11-19) | **Intra mode decision: drishti picks modes and the output is measurably better than fixed-DC** (PSNR at matched rate), still `aomdec`-clean. | ~~the distortion + rate estimators both need~~ (done, bite 1: `src/av1_rd.cyr` and the symbol coder's estimator — every writer run against it costs its symbols under the CDFs as they stand, within 0.05% of the coded length on seeded streams; the cost table correctly rounded at every p; libaom's key-frame RD multiplier and RDCOST in exact arithmetic); ~~intra mode search over the 13 Y modes + UV + CfL + angle deltas~~ (done, bite 2: `decide` on `av1_encode_keyframe`; each candidate a trial of the decoder's own residual pass, its rate from the estimator, its distortion the SSE; filter intra too; CfL's alphas searched per plane. Decide 0 is the 0.8.6 encoder byte for byte. 18 decided cases decode in aomdec and dav1d to drishti's reconstruction, and the new BD-rate section holds decided against fixed DC at -11.8%, -33.1% and -6.6%, every RD point dominating; it found the 0.8.6 encoder leaking the decoder's per-transform-block scratch, now from a block arena); ~~tx-size and tx-type decision~~ (done, bite 3: each luma transform block's type searched over its intra set inside the encode hook, its distortion the decoder's own reconstruction; every tx depth re-tried for the three cheapest luma candidates; the intra lane now records TxTypes as the spec's `coeffs( )` does, decode-neutral. BD-rate against fixed DC at decide 15: -14.9%, -56.9%, -21.6%, and -42.7% at 64x64 blocks, each gated inside its measured value); ~~a real partition search (RD-driven, not fixed)~~ (done, bite 4: `av1_enc_search` tries NONE / SPLIT / HORZ / VERT per square region against the estimator, restoring only the region's coefficient contexts and BlockDecoded cells between candidates, then codes the chosen tree with every block decided in full; a test-only self-check proves its state management exact. -31.7% against fixed DC on mandelbrot CIF, -9.9% / -3.3% against the best fixed block size, gated. It found drishti's decoder silently decoding 4:2:2 partitions with no chroma shape, now refused, `AV1_ERR_BAD_BLOCK`) |
| **0.8.8** (released 2026-12-01) | **An INTER frame drishti encoded decodes correctly**: motion estimation produces MVs that reconstruct. | ~~the inter frame header (5.9.2's reference, motion, skip-mode, global-motion and film-grain syntax), written against the reference state~~ (done, bite 1: `av1_frame_write_uncompressed_header` takes the reference state and writes INTER and SWITCH frames, every field coded against what the parser reads (the primary reference's deltas, features, models and grain), every derived field checked; `av1_fh_init_inter` for the encoder. Every inter frame header of the corpus rewritten bit-exact against the stream's reference state, with a census of the branches the corpus reaches gated — short signaling and TRANSLATION / AFFINE models reached only by the unit suite and the fuzz harness, since libaom emits none); ~~motion estimation (diamond/hex search, sub-pel refinement)~~ (done, bite 3: `AV1ENC_DECIDE_MOTION`, `av1_enc_motion_search` — a whole-sample eight-point pattern search from the zero vector and the NEWMV predictor, an exhaustive ±3 window around its best, then half- and quarter-sample refinement by the decoder's own MC; libaom's SAD per bit; BD-rate against zero motion -42.2% and -51.8% on scrolled clips, gated); ~~reference selection~~ (done, bite 4: `AV1ENC_DECIDE_REFS` — a ring of the three previous pictures in slots 0–2 (LAST / LAST2 / LAST3) and a GOLDEN picture in slot 3, the key frame then every 16th picture; each block tries every distinct reference with its own MV stack and motion search, by RD trials; BD-rate against motion alone -4.0% and -6.8% on scrolled clips, gated, and on an A B A B clip LAST2 holds the exact match: -65% at q60); ~~MV prediction reuse from the decode side~~ (done, bite 3: NEARESTMV / NEARMV take the decoder's own MV stack — `av1_enc_mv_stack`, 7.10.2 `find_mv_stack` on the tile's context — NEWMV is coded against its predictor, and each block's mode is chosen among GLOBALMV / NEARESTMV / NEARMV / NEWMV by RD trials at libaom's inter-frame multiplier); ~~the inter residual + skip decision~~ (done, bite 2: the inter frame encoder — `av1_encoder_new` / `av1_encoder_encode`, a key frame then shown inter frames off LAST_FRAME, every block GLOBALMV with its residual coded and skip where it quantizes to nothing; the reconstruction the decoder's own, through `av1_inter_predict` (lifted out of the inter block decoder) and an encoder hook in `av1_transform_block_inter`, the reference state the decoder's (`av1_frame_dec_finish`, `av1_dpb_update`); 13 drishti-encoded clips in `make conformance`, every format and depth, both superblock sizes, decode in `aomdec` and dav1d to drishti's reconstruction frame for frame, the lossless ones to the source) |
| **0.8.9** (released 2026-12-03) | **Full RDO across intra/inter, compound and motion modes.** Output is competitive enough to compare against `aomenc --cpu-used=8`. | Rate-distortion optimisation over the whole mode space (bite 1 done: ~~intra blocks in inter frames~~ — `AV1ENC_DECIDE_INTRA`, each inter frame block intra or inter by RD, the intra candidate decided by the key frame's luma and chroma searches and written in the inter frame's syntax; BD-rate against motion and references alone -4.9% / -1.9% on scrolled clips and -11.9% on a scene cut, gated; bite 2 done: ~~the partition search on inter frames~~ — `AV1ENC_DECIDE_INTER_PARTITION`, the key frame's search run on each inter superblock with the inter frame's block decisions, bounded within each node (exact: no tree changes); BD-rate against the same decisions in fixed 8x8 blocks, the best fixed size, -5.1% / -10.9% on 176x144 scrolled clips and -15.8% on a CIF one (-7.3% / -17.9% / -23.4% over the inter frames alone), gated; six to eight times the encode time of fixed 8x8 blocks; bite 3 done: ~~compound prediction~~ — `AV1ENC_DECIDE_COMPOUND`, each inter block of 8x8 or more may average a pair of its references (COMPOUND_AVERAGE), the pairs read_ref_frames codes over distinct frames, GLOBAL_GLOBAL / NEAREST_NEAREST / NEAR_NEAR and with the motion search NEW_NEW / NEAREST_NEW / NEW_NEAREST, by RD; BD-rate against motion and references alone -4.9% / -4.7% on scrolled clips, gated; bite 4 done: ~~interpolation-filter selection~~ — `AV1ENC_DECIDE_FILTER`, a SWITCHABLE frame and each block's filter (regular / smooth / sharp, one for both directions) by RD on the decided candidate; BD-rate against the regular filter -0.5% to -1.6%, gated; bite 5 done: ~~the deblocking level search~~ — `AV1ENC_DECIDE_LOOP_FILTER`, every frame's loop_filter_level[ 0..3 ] searched by SSE in libaom's av1_pick_filter_level shape, the decoder's own filter on each try; BD-rate against no deblocking -3.7% to -4.7% on 176x144 clips, -10.0% on CIF, -2.9% on a key frame alone, gated; bite 6 done: ~~the CDEF strength search~~ — `AV1ENC_DECIDE_CDEF`, every frame's cdef_params and each 64x64's cdef_idx searched in libaom's av1_cdef_search shape through the decoder's own CDEF, the tile coded with cdef_bits 0 from a symbol log the search replays with the chosen literals; BD-rate against no CDEF -9.7% to -20.4% on 176x144 clips, -5.7% on CIF, -1.7% on a key frame alone, gated; bite 7 done: ~~the loop-restoration search (self-guided)~~ — `AV1ENC_DECIDE_LOOP_RESTORATION`, every frame's lr_params and each unit's RESTORE_SGRPROJ set and weights searched in libaom's av1_pick_filter_restoration shape (speed 0, its unit-size loop), the box filters and the error the decoder's own, the units coded into the symbol-log replay at a marker per superblock; BD-rate against everything else -6.3% / -3.0% on 176x144 clips (-0.2% on mandelbrot, where CDEF took the gain), against nothing -8.7% to -11.8%, -0.3% on a key frame alone, gated; bite 8 done: ~~the Wiener restoration search and RESTORE_SWITCHABLE~~ — `AV1ENC_DECIDE_WIENER`, each unit's Wiener filter searched in libaom's search_wiener shape at its good-quality speed 0 (5x5 window; statistics, solve, rounding and score held to libaom's compiled pickrst.c), refined against the decoder's error, and with the self-guided filter each plane's type among NONE / WIENER / SGRPROJ / SWITCHABLE by RD; BD-rate alone against nothing -3.2% / -3.4%, added to the self-guided filter -0.5% / -0.7%, added to everything else -0.2% to -0.4% (0.0% on testsrc2, +0.2% on natural pictures whose key frame alone gains -1.0%), gated; bite 9 done: ~~the compound types (masked compound)~~ — `AV1ENC_DECIDE_COMPOUND_TYPE`, every compound candidate tried again as COMPOUND_DISTANCE, COMPOUND_WEDGE and COMPOUND_DIFFWTD in libaom's av1_compound_type_rd order, a masked type's mask picked through the decoder's own blend; BD-rate added to average compound -1.3% to -3.4%, added to everything else -0.75% to -3.0%, gated; bite 10 done: ~~inter-intra~~ — `AV1ENC_DECIDE_INTERINTRA`, every single-reference candidate of 8x8 to 32x32 tried again with smooth and wedge inter-intra in its best mode and wedge (libaom's av1_handle_inter_intra_mode), picked through the decoder's own blend; BD-rate added to motion and references -0.85% to -10.7%, added to everything else up to -4.6% (+0.03% on mandelbrot), gated; bite 11 done: ~~the OBMC / local warp motion modes~~ — `AV1ENC_DECIDE_MOTION_MODE`, every single-reference candidate tried again with OBMC and with LOCALWARP where read_motion_mode's gate lets the block take them (LOCALWARP only where the decoder's model warps), each a full trial, as libaom's motion_mode_rd; BD-rate added to motion and references -1.5% to -8.7% (natural pictures -8.66%), added to everything else -6.42% on natural pictures and -0.21% to +0.28% on synthetic clips, where the other inter tools and the in-loop filters already take the gain, gated). Every item listed for 0.8.9 is done, and the batch's acceptance is measured and gated: drishti deciding everything (`decide` 262143) beats `aomenc --rt --cpu-used=8` on every clip by 24–60% BD-rate and is within −3% to +31% of `aomenc --cpu-used=8` — libaom 3.15.3's good-quality usage, where speeds 6 to 9 code identically — +4.9% to +18.3% on natural pictures, −3.2% on mandelbrot; key frames alone at parity, most of the synthetic clips' gap palette and intra block copy (which drishti's encoder never codes), what remains inter coding of natural motion; a `make conformance` section holds the natural pictures and testsrc2 against both |
| **0.8.10** (released 2026-12-06) | **Rate control: a target bitrate is HIT** across CBR/VBR/CQ within tolerance, over a multi-frame clip. | ~~Rate control (CQ, VBR, CBR)~~ (VBR done, bite 3: [ADR 0004](../adr/0004-rate-control-reservoir-plan-over-drishtis-own-rate-curves.md) — `av1_encoder_set_bitrate` and `AV1ENC_RC_VBR`, one pass, integers only: rav1e's reservoir plan, trial encode, Bessel follower and 5/4 step limit over a quadratic rate model fitted to drishti's own curves, held in `make conformance` to `scripts/refs/rc_ref.py --replay` and to its target; CBR and CQ done, bite 4: libaom's leaky bucket with a hard limit, and a CQ floor, each held in `make conformance` to the replay, the buffer and the floor; corrected in bite 5, which found bites 3 and 4 had measured natural pictures on a garbled clip: the model refitted on the real ones, and CBR's buffer, which ran dry at real scene cuts through 250 ms, held by coding again a picture that would run it dry — over 64 pictures at 176x144 every target within 2.3% on natural pictures and 0.5% on synthetic pans, and no buffer dry through 6 s, 1 s or 250 ms); ~~GOP structure and keyframe placement~~ (done, bite 6: [ADR 0005](../adr/0005-scene-cuts-by-the-encoders-own-rd-comparison.md) — key frames after the first: `av1_encoder_set_key_interval`, `av1_encoder_force_key` (libaom's one-pass rules), each restarting what the encoder counts by picture, with a sequence header in front; and `AV1ENC_DECIDE_KEYFRAME`, a scene cut decided by the encoder's own RD comparison — an inter frame at least half intra coded again as a key frame at its qindex, the lower RD cost kept — gaining −5.90% BD-rate on a natural montage at decide 255 and −3.68% deciding everything, nothing tried on continuous motion; the rate controller counts the interval's key frames and treats a cut's as the inter frame it planned; held in `make conformance` to `scripts/refs/cut_ref.py`, aomdec started at a key frame, and the gate's count to the stream; no hierarchical GOP: drishti codes in display order); ~~the frame-level qindex ladder~~ (done, bite 2: each picture's qindex, `av1_encoder_set_qindex` between pictures, and `av1_encoder_set_rc` `AV1ENC_RC_Q`, libaom's one-pass AOM_Q ladder in exact integers, `src/av1_rc.cyr` — equal to libaom's double arithmetic at all 4,608 (level, factor, depth) cases, each frame's `base_q_idx` held to it in `make conformance`. MEASURED NOT TO PAY: against the flat qindex it costs drishti +5.3% / +3.3% BD-rate on 17-picture natural / testsrc2 clips and gains -12.4% on a mandelbrot pan, and libaom's own encoder the same way, +3.2% / +4.1% / -3.7%; the key frame's quarter step is all of the gain, the inter frames' pattern costs +4.2% to +7.8% everywhere — so `AV1ENC_RC_FIXED` stays the default and rate control starts from a flat qindex); ~~`--lag-in-frames`-style lookahead if RC needs it~~ (not built: told the clip's length, VBR and CBR land within 2.3% on natural pictures and 0.5% on synthetic pans over 64 pictures and CBR's buffer never runs dry; CBR not told the length runs over, up to +21% on natural pictures at a 6 s buffer, which is where a lookahead would help — recorded at the 0.8.11 close as a limit of the encoder's frame structure); ~~the encoder's memory bound (found 0.8.8: an encoder grows with every frame it codes, as the decoder did before 0.8.5 — ADR 0002's frame arena and frame pool on the encode side)~~ (done, bite 1: [ADR 0003](../adr/0003-encoder-memory-the-decoders-arena-and-pool.md) — each `av1_encoder_encode` call is scoped to the encoder's arena and frame pool, rewound and swept at the call's start with the reference slots' frames rooted; the sequence header and the block arenas are the encoder's; what a call returns is valid until the next call, and `av1_encode_ivf` copies its reconstructions (`dr_frame_clone`). An encoder grew 1.5 MB a frame at 176x144 deciding nothing and 7.7 to 28 MB deciding everything; a clip now settles by its sixth to eighth picture and takes nothing after, streams byte-identical. Held by a test section and by the encoder suites and `enc-check` running poisoned); the encoder's screen-content tools (found at 0.8.9's acceptance: drishti has decoded palette since 0.8.2 and intra block copy since 0.8.4 but codes neither, and they are most of its gap to `aomenc --cpu-used=8` on synthetic clips — testsrc2 +27.17%, +6.32% with aomenc's turned off): ~~palette (`palette_mode_info` 5.11.46, `palette_tokens` 5.11.49, both planes and the color cache) decided by RD on each block a screen-content frame allows~~ (done, bite 7: `AV1ENC_DECIDE_PALETTE` — each key frame's screen content tools by libaom's rule over its picture, inherited by its inter frames, and libaom's good-quality speed-6 palette search with each candidate an exact trial; on testsrc2 −48.11% BD-rate on a key frame alone and −27.20% deciding everything, and testsrc2 against `aomenc --cpu-used=8` now −7.93% (+27.17% at 0.8.9); held in `make conformance` to aomdec and dav1d, and a fix on the way: an inter block now stores `PaletteSizes` 0, as 5.11.5 says, where the inter partition search had left a palette candidate's), and ~~intra block copy (`use_intrabc` 5.11.7) with its displacement search — a per-frame choice too, since `allow_intrabc` turns the frame's deblocking, CDEF and loop restoration off — each gated by BD-rate against the encoder without it and by the acceptance section's synthetic bars re-set to what it then measures~~ (done, bite 8: `AV1ENC_DECIDE_INTRABC` — a key frame libaom's rule allows it on coded again with it and kept when its whole-picture RD cost is strictly lower, each block's vector from the reference, the source's cheapest exact match and a pattern search in each of libaom's two regions, each an exact trial; −30.30% BD-rate on a key frame with repeated icons, −3.19% on testsrc2 at 352x288, −0.36% at 176x144 where the superblock delay leaves little to copy, and nothing deciding everything on the panned 176x144 testsrc2 clip, where the key frame's trial keeps the frame without (its filters give more), so the acceptance against `aomenc --cpu-used=8` stays −7.93%; and a correction: `aomenc --cpu-used=8` searches no intra block copy, so 0.8.9's synthetic gap was palettes alone); the inter-frame gap on natural motion (found at 0.8.9's acceptance: drishti's inter frames of natural pictures trail `aomenc --cpu-used=8` by +5% to +18% BD-rate with key frames at parity and the frame structure ruled out): ~~measured first, against libaom with one departure at a time~~ (done, bite 9: `scripts/departures.py` — with every one of drishti's departures from its speed 6, libaom codes the acceptance clip +12.22% where drishti is +14.80%; given back one at a time to that libaom, over six natural clips, trellis is worth −2.86% on average, eighth-sample vectors −2.28%, a local warp's NEWMV searched again −1.41% (−3.32% on the acceptance clip), global motion −1.16% (−3.66% on a pan), the inter blocks' transform size and temporal MVs about −0.3% each, and extended partitions, 4x4 blocks and the dual filter nothing, libaom's speed 6 using none of them, nor OBMC or wedges; the two-start pattern search is no switch on libaom, whose speed 6 searches with an eight-point pattern too, and lies in the +2.66% left), then what the measurement names closed: ~~eighth-sample vectors~~ (done, bite 9: `AV1ENC_DECIDE_HP` — libaom's rule, below qindex 128, an eighth-sample step in the search, the half- and quarter-sample bests NEWMV trials too; −1.85% on the acceptance clip, −1.53% on soccer, −1.53% on a bus pan, −0.10% on the testsrc2 pan, less than on libaom, drishti's filter search buying some of what they give; the acceptance natural +12.53%, +0.77% from libaom with every departure), ~~trellis~~ (done, bite 10: `AV1ENC_DECIDE_TRELLIS` — libaom's FP quantizer and `av1_optimize_txb` on every transform block, in every RD trial, held to libaom's own compiled function on 3000 random blocks; −3.73% on the acceptance clip, −3.25% on a bus pan, −4.11% on soccer, more than libaom's own trellis gives on each — but +1.31% on the testsrc2 pan, where libaom's gains −0.27%: chroma takes the loss and the cause is open; libaom's speed-6 arrangement, the trellis on each block's final pass only, measured −1.54% / +0.66%), ~~a local warp's NEWMV searched again~~ (done, bite 11: `AV1ENC_DECIDE_WARP_REFINE` — libaom's `av1_refine_warped_mv` before a NEWMV's local warp is tried, its loop, variance, limits and `mv_err_cost` held to libaom's own code on 8101 cases, the refined vector kept by RD; −3.42% on the acceptance clip, −0.32% on a bus pan, −0.42% on soccer, −0.11% on the testsrc2 pan, what libaom's own refinement gives on each) and ~~global motion~~ (done, bite 12: `AV1ENC_DECIDE_GM` — libaom's good quality speed 6 estimate, DIS optical flow on a luma pyramid, FAST corners, RANSAC ROTZOOM and its error advantage test, transcribed in IEEE doubles in libaom's order ([ADR 0006](../adr/0006-global-motion-libaoms-estimate-in-ieee-doubles.md)) and held to libaom's own compiled code stage by stage; −1.20% on the acceptance clip, −2.78% on a bus pan, −0.55% on the testsrc2 pan, −14.69% on a turned and zoomed natural picture, about what libaom's own gives) — ~~with the acceptance section's natural-picture bar re-set to the result~~ (done after bite 12: every acceptance bar now the measured value rounded outward to a multiple of 5 — natural pictures +5% (was +25%; measured +3.77%) and −35% against real time (−36.25%), testsrc2 −5% (−7.25%) and −70% (−70.84%)). Left open at the cut, and at the 0.8.11 close: why the trellis costs +1.31% on the testsrc2 pan, where libaom's gains — a measured efficiency question, not charter work, recorded under HONEST STATUS. Done after bite 10: ~~`make conformance` filterable and parallel~~ (`CONFORMANCE_JOBS`, `CONFORMANCE_ONLY`, `CONFORMANCE_LIST`; a parallel run prints a serial run's lines) and ~~bite 10's full conformance run~~ (see `docs/development/state.md` Gates) |
| **0.8.11** (released 2026-12-07) | **AV1 CLOSES: round-trip clean on both lanes, documented, benchmarked, audited.** drishti encode → drishti decode AND drishti encode → `aomdec` are bit-exact across the full geometry/format matrix. | ~~The encode-lane conformance gate~~ (done: the encoder's sections of `make conformance`, where every picture and clip drishti encodes decodes in `aomdec` and dav1d to drishti's reconstruction frame for frame and, through `enc-check`, in drishti's own decoder; bite 1 added the decode lane's sixteen-size sweep at 4:2:0 and 8 bits and the formats no encoder case coded, so every format at every depth and every size class is covered, and the full run at the cut is its evidence); ~~encode-side fuzzing~~ (done, bite 2: `tests/av1_enc.fcyr`, 192 random configurations — random sizes from 1x1 to 48x48, every format, depth, superblock and block size, qindex, decision set, rate control and key-frame pattern, with refusals thrown mid-stream — every unit decoded by drishti to the encoder's reconstruction); ~~every geometry from 0.8.3 driven through the encoder~~ (done, bite 1: the decode sweep's sixteen sizes from 1x1 at both superblock sizes, deciding nothing and everything, and the formats no encoder case coded — 4:2:2 at 12 bits, monochrome at 10 and 12 — every stream decoded by aomdec and dav1d to drishti's reconstruction); ~~`docs/api.md` for the AV1 surface~~ (done, bite 3: conventions, frames, IVF, the decoder and the encoder, each contract checked against its source comment); ~~benchmarks (decode vs dav1d, encode vs rav1e / aomenc)~~ (done, bite 4: `docs/benchmarks.md`, `make bench-codecs` — decode 240–302x dav1d's CPU time on one thread; deciding everything −17.29% / −45.18% BD-rate against rav1e at its default speed and +3.77% / −7.25% against `aomenc --good`, at about a thousand to 2,600 times aomenc's CPU time); ~~CHANGELOG and state.md reconciled~~ (done, bite 5: with the roadmap, the README, `docs/api.md`, `docs/benchmarks.md`, `NOTICE.md`, the ADRs, the guides and `docs/sources.md`); ~~the arc-end audit run once against the closed line~~ (done, bite 5: four read-only agents over the public docs, the plan and state docs, the release notes and the source comments — overstated claims fixed in every doc, stale notes in about 30 modules and about 150 wrong spec citations fixed comment-only, three malformed streams moved from `DR_ERR_UNSUPPORTED` to the corrupt-frame codes libaom gives them, and a test that never reached the refusal it named) |

**What "complete" means here, so it cannot drift again.**
- DECODE: every vector in the full published corpus decodes every frame bit-exactly against
  `aomdec`; the geometry/format matrix is green; the decode path is fuzzed; no
  `DR_ERR_UNSUPPORTED` on a stock `aomenc` stream.
- ENCODE: drishti emits standalone streams that `aomdec` decodes bit-exactly, that round-trip
  through its own decoder bit-exactly, and that hit a target bitrate.

Both lanes, or the line does not close.

**Honesty about the back half.** Each encode batch is larger than any decode batch, and 0.8.9
(RDO) is the largest single release in the table. They are batched this way because the
alternative, one mode-decision heuristic per release, is exactly what produced 132 releases. If a
batch overruns, its overflow moves to a LATER batch, and the line still closes at 0.8.11. Going
past 0.8.11 is the user's decision, recorded in the CHANGELOG. **The user took it once, on 2026-12-12:
0.8.12 is a final P(-1) pass over the closed line** (audit, hardening, refactor, optimization, and the
repairs). Every valid stream decodes to the same frames as at 0.8.11 and every encode of a valid picture codes the
same bytes. What changed: what the decoder and the encoder refuse (the encoder's contract in `docs/api.md`:
out-of-depth samples, rate targets over 2^40 bits a picture, the writers' out-of-range values,
`av1_encoder_encode_ivf`'s whole-clip check), what the decoder keeps in memory, the core's frame and allocation caps,
the other families' header-layer fixes, and how fast both lanes run.

**Where the old plan's releases went**, so references to them in the CHANGELOG and `state.md`
still resolve:

| Old 0.7.x plan | Now |
|---|---|
| 0.7.130 (stock-stream rejects) | 0.8.2 |
| 0.7.131 (real GOP) + 0.7.132 (geometry/format matrix) | 0.8.3 |
| 0.7.133 (screen content) + 0.7.134 (film grain, scalability, large-scale tile) | 0.8.4 |
| 0.7.135 (full corpus + safety) | 0.8.5. Its harness hardening and cdef fill-loop bounds moved up to 0.8.2, and its encode-lane 128-SB coverage to 0.8.6. |
| 0.7.136 → 0.7.140 (encode) | 0.8.6 → 0.8.10 |
| 0.7.141 (round-trip clean) + 0.7.142 (line close) | 0.8.11 |

**Legend for the retired codes**, so the historical log and older source comments stay readable:
- the 128x128-superblock gate (E2a);
- inter-frame pixel drift (E2b), inter-frame symbol desync (E2c);
- the CDEF-grid heap overflow (E2d), the CfL edge-chroma bug (E2e);
- segmentation (D1), per-superblock delta-q / delta-lf (D2), loop-filter ref/mode deltas (D3),
  block-level lossless (D4);
- film-grain synthesis (D5), palette (D6), intra block copy (D7), scalability (D9),
  large-scale tile (D10), subsampling coverage (D11);
- encoder 128-SB coverage (G0), cdef fill-loop bounds (G0b), conformance-harness hardening (G0c),
  OOM fault injection (G1), corpus-guided fuzzing (G2), fixture hardening (G3);
- cross-frame CDF inheritance (C1), GOP integration (C3).

The conformance harness itself was Phase E1, the intra block inside an inter frame was C2, and
"E2" alone is the conformance-gap family as a whole.

## 0.9.x — H.264/AVC → openh264 parity (decode + encode; replaces openh264)

Baseline (0.7.0): NAL layer + parameter sets. Batched per § *How releases are cut*. Planned 2026-12-15.

**Scope, the user's decision (2026-12-15): openh264 parity.** Decode covers progressive, 8-bit, 4:2:0 streams of
the Constrained Baseline, Main and High profiles. Everything else is refused on purpose, documented, with
`DR_ERR_UNSUPPORTED` at the parameter set or slice that first needs it: interlaced coding (field pictures, MBAFF),
bit depths above 8, every chroma format but 4:2:0 (monochrome included), FMO, ASO and redundant slices, the Extended
profile's SP / SI slices and data partitioning, and the MVC / SVC extensions. Encode is Constrained Baseline,
openh264's encoder's default (it can code CABAC, temporal layers and long-term references too: § After v1.0).

**Budget, the user's (2026-12-15):** about a dozen batches, two dozen at most if needed. The table holds nine: one
(0.9.6) with no H.264 work, the last the closeout audit. A
batch that overruns moves its overflow to a later one.

**What "complete" means here, so it cannot drift.**
- DECODE: every in-scope vector of the JVT conformance suite (ITU-T H.264.1, its AVCv1 and FRExt folders) decodes
  every frame bit-exactly against the JM reference YUV it ships with; x264 and openh264 encodes of every in-scope
  shape decode bit-exactly wherever ffmpeg and openh264 (for B pictures, a Vulkan decoder) agree; every out-of-scope vector is refused with its
  documented code; the decode path is fuzzed, fault-injected and memory-bounded.
- ENCODE: drishti emits Constrained Baseline streams that ffmpeg and openh264 (which takes no level 6) decode
  bit-exactly to drishti's reconstruction, that round-trip through drishti's own decoder, and that hit a target bitrate.

**The references.** The spec is ITU-T H.264 (06/2026), fetched as a PDF into the gitignored `build/h264-spec/`. Every
JVT vector ships JM's decoded YUV and JM's syntax trace. The trace gives every syntax element's bit position, value
and length, an independent known answer for each parse step on the whole corpus.

| Release | Outcome (the acceptance test) | Batched work |
|---|---|---|
| **0.9.0** (released 2026-12-15) | **First pixels, on a gate that cannot lie: CAVLC I slices decode bit-exact.** Every frame of the in-scope all-intra vectors, and every leading intra picture of the other CAVLC vectors, matches JM's YUV; x264 and openh264 all-intra encodes match wherever ffmpeg and openh264 agree. | ~~**The gate first** (`make conformance-h264`): the JVT suite pinned by name and CRC32; JM's YUV judged frame by frame; generated cases judged only where two reference decoders agree; out-of-scope vectors listed with the refusal each must get; known gaps listed by frame, so a gap that starts matching fails; a skipped or unjudgeable case never a pass (exit 0 / 1 / 2). The parameter-set layer completed (VUI, the PPS tail, `pic_order_cnt_type` 1, the SPS / PPS store and activation, the scope refusals). The slice header (7.3.3) in full, checked against JM's trace on every slice of the corpus.~~ (done, bite 1: 206 streams pinned by sha256 and the readme's CRC32; every header element held to the vector's own trace (103 vectors, five trace formats) and to ffmpeg's (205); the decode held to a ratchet expectation per vector, which a case fails by doing better as well as worse; nine x264 / openh264 encodes judged where ffmpeg and openh264 agree. Today every in-scope stream is refused `not-yet` at its first slice, every out-of-scope one for its reason.) ~~Slice data and the macroblock layer of I slices (I_NxN, I_16x16, I_PCM), CAVLC (9.2)~~ (done, bite 2: CAVLC's tables read from the spec's own text by `scripts/refs/h264_cavlc_ref.py` and held to 434 of its known answers; every slice-data element of the corpus's CAVLC I slices held to JM's decoder traces, bit position, name and value — 2,034,765 in 204 slices of 10 vectors — and the 587 in-scope CAVLC I slices of 56 vectors parsed whole), ~~Intra_4x4 / Intra_16x16 / chroma prediction (8.3), scaling and the inverse transforms (8.5); the streaming decoder `h264_decoder_*` with cropped output~~ (done, bite 3: every piece held to `scripts/refs/h264_intra_ref.py`'s 1,024 known answers, 32 of them whole macroblocks; picture order count of all three types and C.4's output order (8.2.1, C.4.5.3, pulled forward from 0.9.1); five JVT vectors decode every frame bit-exact to JM, seven more their leading intra picture, and seven x264 / openh264 encodes match ffmpeg and openh264, cropping and slices among them. `constrained_intra_pred_flag` changes nothing in an I slice: it is checked with the inter macroblocks of 0.9.1), ~~the deblocking of intra edges (8.7)~~ (done, bite 4: held to `scripts/refs/h264_deblock_ref.py`'s 357 known answers, 32 of them whole pictures; four more JVT vectors decode every frame and 38 more their leading intra pictures; every in-scope CAVLC vector's intra pictures in front decode bit-exact to JM, and every generated all-intra encode matches ffmpeg and openh264). The cut (bite 5): three independent reviews in worktrees of their own; repaired a heap overrun in the deblocking tables' fill, a flush after a stop that could release a picture out of its place (now only what `max_num_reorder_frames` proves), a gate that passed a refusal case whose driver crashed, and a 910 MB picture from a 32-byte SPS (MaxFS now caps the area); 35 mutants from their findings, 34 killed by new witnesses, 1 equivalent. |
| **0.9.1** (released 2026-12-16) | **Constrained Baseline decodes conformance-clean**: every in-scope Baseline vector, and x264 / openh264 Baseline encodes, every frame. | ~~P slices: P_Skip, the P_L0 partitions and P_8x8 sub-macroblocks~~ (done, bite 1: parsed whole, every slice-data element of the corpus's CAVLC P slices held to JM's decoder traces), ~~motion vector prediction (8.4.1); constrained intra prediction beside inter macroblocks~~ (done, bites 1 and 3: Intra4x4PredMode, then the samples); ~~reference lists with modification (8.2.4); frame_num gaps, the sliding window, MMCO and long-term references (8.2.5); C.4's DPB fullness with the reference frames counted, and `no_output_of_prior_pics_flag`~~ (done, bite 2: list 0 of P slices and every marking held, on every progressive JVT vector, to a spec-literal port event for event and through it to ffmpeg's decoder; picture order count and the output order landed in 0.9.0 bite 3); ~~quarter-sample luma and eighth-sample chroma prediction (8.4.2); the boundary strengths of inter edges~~ (done, bite 3: every in-scope Baseline vector decodes every frame bit-exact to JM — 40 JVT vectors `all`, the decode section 206 / 206 — and 16 x264 / openh264 P encodes match ffmpeg and openh264; the interpolation held to `scripts/refs/h264_inter_ref.py`'s known answers). The cut (bite 4): three independent reviews in worktrees of their own; repaired an out-of-bounds read (an IDR picture coded as a non-reference picture kept the old references, and a P picture then predicted from a smaller frame), three resource bombs (gap inference O(gap) per picture, now the gap's last Max( max_num_ref_frames, 1 ) frames as ffmpeg; every picture of a buffer held until the push returned, now `out_used` and a cap of 64 waiting pictures; per-slice tables kept whole), a bite-2 regression of the end-of-stream flush, and a refs case with an empty trace skipped silently; 19 output-changing inter mutants the unit suites missed now killed by streams and witnesses (ffmpeg and openh264 agree on each). |
| **0.9.2** (released 2026-12-18) | **Main decodes conformance-clean**: every in-scope Main vector, and x264 Main encodes. | ~~CABAC (9.3)~~ for I and P slices (bite 1: the engine, every context's initialisation, residual_block_cabac and the I macroblock layer; the 9 CABAC intra JVT vectors decode every frame bit-exact to JM; bite 2: mb_skip_flag, the P mb_type / sub_mb_type, ref_idx and mvd with their neighbour contexts; 5 CABAC P vectors bit-exact; bite 3: B's elements, every B slice of the corpus held to JM's traces); B slices: ~~parsing and RefPicList1~~ (bite 3: both coders, 8.2.4.2.3's lists held to the refs port, which now derives PicOrderCnt itself), ~~direct spatial and temporal prediction, bi-prediction, B_8x8 (8.4.1.2)~~ (bite 4a: the 19 unweighted B vectors of the corpus bit-exact every frame; six x264 B encodes, CABAC and CAVLC, spatial and temporal, B pictures as references, judged by ffmpeg and the Vulkan decoder); ~~explicit weighted prediction of P slices~~ (bite 2: CVWP1 / 5 and CAWP1 / 5 bit-exact), ~~explicit and implicit weighted prediction of B slices (8.4.2.3)~~ (bite 4b: CVWP2 / 3 bit-exact, every in-scope Main vector `all`; crafted explicit tables for both lists and x264's implicit weights judged by ffmpeg and the Vulkan decoder). Bites: 1 CABAC and I slices, 2 CABAC P slices and explicit weighted P prediction, 3 B slices parsed with RefPicList1, 4a B pictures decode (direct, bi-prediction), 4b weighted B (implicit and explicit), 5 the cut (three independent reviews in worktrees of their own: no pixel-level deviation or reachable crash found; the evidence they found missing — a size limit whose removal would overrun a table, the co-located picture's list-1 motion, a long-term RefPicList1[ 0 ], direct_8x8_inference_flag 0, a frame's Min( top, bottom ) order count, range edges — now held by tests that kill each mutant; an I_PCM alignment bit of 1 refused). |
| **0.9.3** (released 2026-12-19) | **DECODE IS DONE: High decodes conformance-clean and the decoder is hardened.** The whole in-scope corpus decodes every frame; every out-of-scope vector is refused with its code. | ~~transform_size_8x8_flag, Intra8x8PredMode and the 8x8 residual in both entropy coders~~ (bite 1: parsed, every slice of the 22 High vectors, six of them held to their traces); ~~the 8x8 transform and Intra_8x8 prediction, scaling matrices with their fall-back rules (7.4.2.1.1, Table 7-2)~~ (bite 2: the 22 High vectors bit-exact to JM, every in-scope JVT vector whole); ~~invalid streams against ffmpeg and openh264; corpus-guided fuzzing; OOM injection~~ (bite 4: the invalid streams against ffmpeg alone, told to stop at any error); ~~the decoder's memory bound (ADR 0002's arena and pool) and the DPB held to A.3.1's MaxDpbMbs~~ (bite 3: every in-scope vector three times through one poisoned decoder, the third pass taking no memory); ~~the parse range checks the 0.9.0 review found pinned at one end or none~~ (bite 3: a sweep of every range check, 33 open ends found, 31 pinned, 2 equivalent); ~~a way for the gate to name a reference's first N frames~~ (done in 0.9.1 bite 3: the `first N` expectation); ~~second_chroma_qp_index_offset differing from chroma_qp_index_offset in an inter picture~~ (bite 2: FRExt_MMCO4_Sony_B, 3 and -2, and HPCAQ2LQ_BRCM_B, 0 and 2, bit-exact); ~~the speed of inter prediction (the 0.9.1 cut's review measured 3.4 s for 30 P frames of 640 x 368 against ffmpeg's 0.08 s on one thread: every fractional sample recomputes its half-sample intermediates)~~ (bite 5: 0.40 s; whole blocks predicted four samples at a time, and the deblocking filter, which cost more, deriving bS once a segment). The cut (bite 6): three independent reviews, on copies of their own: no decoding defect (3,099 random streams identical to ffmpeg, 164 more to the Vulkan decoder where ffmpeg departs), no reachable crash (every buffer between unreadable pages); repaired: a legal stream ending in zero bytes lost its last picture, 14 of 226 mutants no suite killed, and a gate that passed runs judging nothing. |
| **0.9.4** (released 2026-12-19) | **drishti emits an H.264 stream others decode**: Constrained Baseline intra pictures that ffmpeg and openh264 decode to drishti's reconstruction. | ~~The CAVLC writer; SPS / PPS / slice header writers, each the exact inverse of its parser~~ (bite 1: every SPS, 29,029 slice headers and 638 CAVLC I slices of the JVT corpus written back bit for bit, the gate's `rewrite` section); ~~forward transforms and the quantiser; intra mode and block decisions by RD~~ (bite 2: Intra_16x16, Intra_4x4, the chroma modes and I_PCM by RD with the writer's own bit counts; 31 streams decode to the reconstruction in ffmpeg, openh264 and drishti, the gate's `enc` section, and 46 equal an independent Python encoder's bit for bit). Bite 3 is speed (29% fewer instructions, the same bits). The cut (bite 4): three independent reviews in copies of their own; repaired: blocks at QP 49 - 51 whose inverse transform left 16 bits, which the spec forbids and real decoders show as another picture; A.3.1's shortest time between pictures in the level; a search that stopped too early; the last reconstruction as a source; writers that took records they promise to refuse. |
| **0.9.5** (released 2026-12-20) | **Inter frames others decode, measured against openh264's encoder**: P slices, with BD-rate against `h264enc` gated. | ~~The P macroblock writer~~ (bite 1: all 8,817 CAVLC P slices of the corpus written back bit for bit); ~~motion search, P_Skip, inter partitions, reference selection, RD mode decision~~ (bite 2: 30 more streams of the gate decode to the reconstruction in ffmpeg, openh264 and drishti, 50 sequences and six pieces of footage equal the independent Python encoder's bit for bit; 21.8% fewer bits than openh264 at its highest complexity, 6.9% fewer than x264 medium; the gate's `bd` section measures eleven BD-rates against `h264enc` and holds them); ~~the deblocking settings~~ (measured: no fixed pair of offsets is worth more than 0.15% over 0, 0, so they stay the caller's); the cut, three independent reviews, whose 17 unseen faults now each turn something red. |
| **0.9.6** (2026-12-24, toolchain and memory; no H.264 work) | **drishti works inside a caller's allocation scope.** | cyrius 6.7.24; the lazily built tables out of a scope's reach, and decoders, encoders and writers growing where they were made (ADR 0002's amendment). H.264's close moved to 0.9.7. |
| **0.9.7** (released 2026-12-27) | **H.264 CLOSES: a target bitrate hit, round-trip clean over the geometry matrix, documented, benchmarked, audited.** | ~~Rate control, with the level's limits on bits~~ (bite 1: AV1's controller becomes the core's, `src/rc.cyr`; bite 2: VBR, CBR and CQ over H.264's own fitted curves, each access unit within MaxBR, MaxCPB and MinCR, the gate's `rate` section replaying every QP and working Annex C's times out in exact fractions); ~~the encode-lane conformance matrix; encode fuzzing~~ (bite 3: 96 geometries, each with settings of its own; `tests/h264_enc.fcyr`); ~~`docs/api.md` for the H.264 surface; benchmarks against ffmpeg and openh264~~ (bite 4, x264 too); ~~the arc-end audit~~ (bite 5: four independent reviews, `docs/audit/2026-12-27-h264-arc-end.md`: no stream breaks the standard and no call crashes, but settings changed in mid-stream froze the picture or burst past CBR's buffer, a short buffer could stick at a fifth of its target, and the documents claimed more than was so; all repaired). |
| **0.9.8** (released 2026-12-28) | **The closed line audited, hardened and repaired: a P(-1) pass, as 0.8.12 was AV1's.** | ~~The first-party standard's hardening pass over all of `src/h264_*.cyr`, the shared core and AV1's changes since 0.8.12: find, refute, repair with a witness each, measure, review the repairs afresh~~ (done: 84 findings and 50 of the fresh review, `docs/audit/2026-12-28-h264-p1-audit.md`; H.264 decodes in 35% to 40% fewer instructions and encodes in 29% to 52% fewer, the same bytes). ~~What the two closed families still lack goes on this page~~ (done: [After v1.0](#after-v10--what-the-closed-families-leave-out)). |

## 0.10.x — H.265/HEVC → 100% (decode only; replaces libde265)

Baseline (0.7.0): NAL layer + parameter sets. Encode is explicitly OUT
of this family's charter (ADR 0001). Batched per § *How releases are
cut*.

**Scope, the user's decision (2026-12-27):** Main (its still pictures with it) and Main 10: 8 and 10 bits, 4:2:0.
Everything else is refused on purpose, by name, with `DR_ERR_UNSUPPORTED`, as H.264's is. The range extensions (4:2:2,
4:4:4, monochrome, 12 bits and more) come after v1.0: [below](#after-v10--what-the-closed-families-leave-out).

**Budget, the user's (2026-12-27):** about a dozen batches, the closeout audit (a P(-1) pass over the closed line)
among them. The table holds eight since 2026-12-28 and leaves four for what overruns.

**Agreed 2026-12-28.** The counts are measured: the 147 streams were fetched and probed, not estimated.

**What "complete" means here, so it cannot drift.**
- Every stream of the conformance suite for version 1 (ITU-T H.265.1, the JCT-VC folder `HEVC_v1`: 147 streams, 136 of
  8 bits and 11 of Main 10; 9,258 coded pictures, of which a decoder leaves out 23, RASL pictures where decoding begins)
  decodes bit-exactly to its published MD5, every picture in output order. All of them are in scope: there is no
  known-gap list at the end.
- x265 encodes of every in-scope shape decode bit-exactly wherever ffmpeg and libde265 agree.
- Every stream of the later versions' folders (170: `RExt` 49, `SCC` 15, `MV-HEVC` 9, `SHVC` 70, `3D-HEVC` 27) is
  refused by name or decodes, and `tests/h265/beyond.tsv` says which: 68 are refused; of the other layered ones the base
  layer decodes (units with nuh_layer_id above 0 are ignored, 7.4.2.2), but for two that have none; and two `RExt`
  streams, `GENERAL_8b_420` and `GENERAL_10b_420`, are of Main's tools alone and decode like any other.
- The decoder is fuzzed, fault-injected and memory-bounded, `docs/api.md` covers it, `docs/benchmarks.md` measures it.

**The references.** The standard is ITU-T H.265 (V11) (01/2026), read as H.264's is, from the gitignored
`build/h265-spec/`. The judges:
- **HM 20.0, the reference decoder**, built here by `scripts/refs/h265_hm.py` in the gitignored `ref/` (the user's
  decision, 2026-12-28; nothing of it is in the repository). It reproduces the published MD5 of all 147 streams. With the
  script's trace it names and gives every header element and every bin of the slice data, with the arithmetic decoder's
  range before and after: a known answer for each step of the parse, stronger than H.264's traces were.
- The published MD5 of each stream's whole output, and the decoded picture hash SEI message (D.3.20) in 102 of the 147:
  a known answer for each picture, in the stream itself.
- ffmpeg (145 of the 147) and libde265 (138), independent of HM, for the streams the suite does not have: x265's, damaged
  ones. ffmpeg refuses `TSUNEQBD_A` (luma of 10 bits, chroma of 9), and both stop at `VPSSPSPPS_A`, whose PPSs come
  before their SPSs. HM decodes both.

| Release | Outcome (the acceptance test) | Batched work |
|---|---|---|
| **0.10.0** (cut 2026-12-28) | **Every header read, on a gate that cannot lie.** Every parameter set, slice segment header and picture hash of the 147 streams equals HM's trace element by element, and ffmpeg's where it goes that far; every stream outside the scope is refused by name. | **The gate first** (`make conformance-h265`): the suite pinned by name and sha256, each release's expected streams listed, a skipped or unjudged case never a pass; then the slice segment header (7.3.6), the rest of the SPS and PPS (scaling lists, short-term reference picture sets, tiles, the VUI), the store of parameter sets with activation at the picture that uses them (7.4.2.4.2), access unit and picture boundaries, PicOrderCnt (8.3.1) and the reference picture set (8.3.2) as numbers. Moves to the core as H.265 first calls them: the emulation prevention, the trace, the parameter sets' own copies. |
| **0.10.1** (cut 2026-12-28) | **Every I slice of the suite parsed to its last bit**, every bin and range equal to HM's. | CABAC with H.265's contexts and initialisation (9.3); the coding quadtree, prediction and transform units, residual_coding( ) with sign data hiding, transform skip, cu_qp_delta, I_PCM, lossless blocks, SAO syntax (7.3.8). A spec-literal port in `scripts/refs/` gives the unit suites their known answers, held to HM first. Done with it, because "every I slice" has them: tiles, wavefronts and dependent slice segments (1,062 segments, 33 streams with one or more of the three); the filters across their edges came with 0.10.2, their P and B slices with 0.10.3. |
| **0.10.2** (cut 2026-12-28) | **First pixels: intra pictures bit-exact.** The 14 streams of I slices alone match their MD5, and every picture of I slices in the 147, 451 of them, is HM's as constructed, deblocked and offset. | The 35 intra modes with their reference smoothing (8.4.4); the transforms of 4 to 32 and the 4x4 DST, scaling lists (8.6); deblocking (8.7.2), SAO (8.7.3); the streaming API (`h265_decoder_*`, null handles, refusal reasons, as 0.9.8 left H.264's; the clock tick, from the VPS where the SPS has none: E.3.1). Done with it: tiles, wavefronts, dependent slices and the filters across their edges, 10 bits and unequal depths, all for I slices; and C.5.2's output order, which was 0.10.3's. constrained_intra_pred changes nothing where every unit is intra: the substitution takes any pattern of missing neighbours, and 0.10.3 says which. |
| **0.10.3** (cut 2026-12-28) | **Inter pictures: every stream of the suite bit-exact, 147 of 147** (85 were due). HM reads every bin and every vector of the 51,189 slice segments the same, and makes every picture the same as constructed, deblocked and offset. | P and B slices: their data (7.3.8.6, 7.3.8.9), merge with its parallel level, AMVP, the temporal candidate and the co-located motion store (8.5.3.2); asymmetric partitions; interpolation to quarter and eighth samples, default and explicit weights (8.5.3.3); constrained_intra_pred beside inter units; bS 1 and 0 (8.7.2.4). A port of the standard's text (`scripts/refs/h265_inter_ref.py`) judged by HM. **Done with it, because the clauses are one piece,** what three later releases were to bring: long-term pictures, list modification, CRA and BLA pictures with their RASL pictures dropped, an error for a missing reference (`H265_ERR_MISSING_REF`); tiles, wavefronts and dependent slice segments in P and B slices, pictures to 8440 samples a side, joined streams; 10 bits and unequal depths, and the base layers of MV-HEVC, SHVC and 3D-HEVC streams. |
| **0.10.4** (cut 2026-12-28) | **What the suite does not ask.** A caller says which temporal sub-layer is the highest to decode, and what comes out is HM's for each of the 42 lower choices the conformance streams have. x265's streams decode bit-exactly: 164 clips, each as most of HM, ffmpeg, libde265 and x265's own reconstruction have it. | HighestTid through the decoder, its picture buffer and output (8.1.1, clause 10, C.5.2.2): `h265_decoder_set_highest_tid`; the gate's section `layers`, and every lower choice of the 400 random orders. The gate's section `x265`: every preset at ten sizes, the tools one by one, temporal layers with each choice, 8 and 10 bits. |
| **0.10.5** (cut 2026-12-28) | **The decoder is hardened.** No crash, no unbounded work or memory; what is damaged is an error wherever the stream can show it. | The picture hash checked on request (D.3.20), the first family whose decoder can know a wrong picture; a flush behind a stop gives the whole pictures that waited; errors for what a damaged stream shows besides (7.4.2.2, 7.4.2.4.4). A corpus fuzzer with 17 real seeds; 1,020 damaged streams judged by HM, ffmpeg and libde265 (the gate's `damaged`); allocation failures one by one. ADR 0002's memory bound with a proof, held by every conformance stream. |
| **0.10.6** (cut 2026-12-29) | **Fast enough to use, and measured.** The bar, the user's (2026-12-28): at most 1.5 times libde265's CPU time without its SIMD (`dec265 --noaccel`) over the 147 streams, one thread. It takes 1.3. (Proposed was three times, which 0.10.5 met: 2.24.) | Exact changes alone: half the instructions, every picture the same. Four samples a word in the filters, the transform, SAO, deblocking and intra prediction; `scripts/h265-bench.py`, which holds the bar; `docs/benchmarks.md`. |
| **0.10.7** (cut 2026-12-29) | **H.265 closes: the P(-1) pass over the line.** No wrong picture of a conforming stream and no crash was found. What comes of a stream that is not whole follows one set of rules, stated in a table and played by a suite. It takes as much CPU time as libde265 without its SIMD. | Ten surfaces and two gaps audited, 96 findings, 5 of them refuted; the repairs reviewed afresh, 33 more ([the report](../audit/2026-12-29-h265-p1-audit.md)). Calls for a player: tags, a resume behind an error, a picture's end, what was passed over. 13% fewer instructions. What the family leaves out: [`after-v1.md`](after-v1.md), 15 items. |

**Why in this order.** Parsing comes a release before pixels because CABAC is H.265's only entropy coder: one wrong
context ruins everything after it, and a picture cannot say where. What the decoder is still to do comes before the
hardening, so that all of it is hardened, and the hardening before speed, so that what is made fast is already held.

**Renumbered by the user, 2026-12-28**, when 0.10.3 had brought what 0.10.4 to 0.10.6 were to: the little they had left is
0.10.4, and hardening, speed and the closeout, which were 0.10.7 to 0.10.9, are 0.10.5 to 0.10.7. Entries of CHANGELOG and
`state.md` up to 0.10.3 count as the first table did (references 0.10.4, tiles and wavefronts 0.10.5, Main 10 0.10.6).

## 0.11.x — VP8/VP9 → 100% (decode + encode; replaces libvpx)

Baseline (0.7.0): the boolean coder (decode + encode), VP8's frame tag, VP9's uncompressed header. Batched per § *How releases
are cut*. **Planned and agreed with the user 2026-12-29.**

**Scope, the user's decision (2026-12-29).** Decode: all of both formats: VP8's four versions; VP9's profiles 0 to 3 (8, 10 and
12 bits; 4:2:0, 4:2:2, 4:4:0, 4:4:4), references of another size, layered streams. Encode: VP8, and VP9's profile 0 (8 bits,
4:2:0); the other profiles go to [after v1.0](after-v1.md).

**What "complete" means here, so it cannot drift.**
- DECODE: each of libvpx's own 376 test streams (62 of VP8, 1,932 pictures; 314 of VP9, 4,876 pictures) gives the MD5 published
  for every one of its pictures. All of them are in scope: there is no known-gap list at the end. So do vpxenc's streams of
  every setting, wherever libvpx and ffmpeg agree; the 33 invalid streams end in an error or in pictures, never in a crash.
- ENCODE: libvpx and ffmpeg decode what drishti emits to drishti's reconstruction, at every size, and it hits a target bitrate.
  How good it has to be (set at 0.11.8): at the same targets as two passes of `vpxenc --good --cpu-used=0`, over eight clips of footage, no more bits
  at equal quality on average and for no clip a quarter more; the gates' sections `bd` hold both encoders to it.
- Both decoders are fuzzed, fault-injected and memory-bounded; `docs/api.md` covers them, `docs/benchmarks.md` measures them.

**The references.** RFC 6386 is VP8's standard (code as specification); the "VP9 Bitstream & Decoding Process Specification" v0.7
(2017-02-22) is VP9's. Both, and the streams (35 MB, each held to the sum in libvpx's `test/test-data.sha1`), are in the
gitignored `build/`. The judges, probed 2026-12-29, not estimated:
- **libvpx 1.17.0** (`vpxdec`): all 376. Built here by a script in the gitignored `ref/` as well (the user's decision; nothing of
  it is in the repository): with a trace of every bool it reads, a known answer for each step of the parse; and without
  SIMD, the yardstick for speed.
- **ffmpeg's own decoders**, which share nothing with it: all 376.

| Release | Outcome (the acceptance test) | Batched work |
|---|---|---|
| **0.11.0** (cut 2026-12-29) | **VP8 decodes: 62 of 62 streams to the MD5 of every picture**, and every bool is the one libvpx reads. | **The gate first** (`make conformance-vp8`), suites and CI jobs of VP8's own (each codec by itself). Then all of RFC 6386: the frame header, segments, probabilities, modes and vectors, tokens with their partitions; the two transforms, prediction in versions 0 to 3, both loop filters, the golden and altref pictures; the streaming decoder (`vp8_decoder_*`). |
| **0.11.1** (cut 2026-12-29) | **Every VP9 header, and every bool of the tiles, read as libvpx reads them**: 314 of 314 streams, line for line. | Superframes, both headers, the probabilities with their adaptation (8.4), partitions, modes, vectors with their candidates, segments, coefficients. `make conformance-vp9`. |
| **0.11.2** (cut 2026-12-29) | **VP9's key and intra-only pictures are bit-exact**, in every profile. | The transforms of 4 to 32 and the lossless one, ten intra modes, the loop filter, tiles, 10 and 12 bits, the other chroma formats. |
| **0.11.3** (cut 2026-12-30) | **VP9 decodes: 314 of 314 streams to the MD5 of every picture.** | Prediction by one and two pictures, the four filters, references of another size, hidden and repeated pictures, layered streams; what a player calls (`vp9_decoder_*`). |
| **0.11.4** (cut 2026-12-31) | **Both decoders are hardened and fast enough to use.** The bar, the user's (2026-12-29): at most 1.5 times libvpx's CPU time without its SIMD. | Invalid, joined and vpxenc's streams judged by both others; where VP9 goes on behind an error, decided; the memory bound with a proof, and a size limit that counts whole superblocks; four samples at a time in both decoders; `make bench-vpx`, which holds the bar. |
| **0.11.5** (cut 2026-12-31) | **drishti emits VP8 that others decode**: key frames and inter pictures, to its reconstruction. | The writers, held to libvpx's own streams written again; the forward transforms, derived from the inverse; motion search in up to three pictures; decisions by rate and distortion, judged by a second encoder over the RFC's port. |
| **0.11.6** (cut 2026-12-31) | **VP9 key frames that others decode**, to drishti's reconstruction. | VP9's writers, held to libvpx's own streams written again; the forward transforms, derived from the inverse, and the 16 bits a decoder has for them; how superblocks are divided, transform sizes and modes by rate and distortion, judged by a second encoder over the port of the standard; tiles; pictures without loss. |
| **0.11.7** (cut 2026-12-31) | **VP9 inter pictures that others decode**, to drishti's reconstruction. | Motion search over its 13 block sizes, to eighths of a sample; three references, and the mean of two; pictures coded ahead of their turn, hidden, in superframes; all of it judged by the second encoder. |
| **0.11.8** (released 2027-01-01) | **Both hit a target bitrate, and are measured against vpxenc**: VP8 1.0% fewer bits than its two passes, VP9 10.3%. | Rate control on `src/rc.cyr`, whose second user H.264 was; key frames where scenes begin; VP9 chooses by itself which pictures to code ahead of their turn; the bar for quality, in the gates. |
| **0.11.9** (cut 2027-01-01) | **The family closes**: round-trip clean over every geometry and setting, documented, benchmarked. | The matrix: every way a picture may end, any two values of any two settings together, settings that change in mid-stream; both encoders fuzzed; `docs/api.md` names every call, `docs/benchmarks.md` measures the encoders, `after-v1.md` lists what is left out. |
| **0.11.10** (cut 2027-01-01) | **The P(-1) pass over both lines, which closes the arc.** | As 0.8.12, 0.9.8 and 0.10.7 were: nine audits, three fresh reviews, every finding repaired or answered ([report](../audit/2027-01-01-vp8-vp9-p1-audit.md)); both encoders for 24 to 48% fewer instructions; rate control that comes to rest. |

**Why in this order.** Both decoders come before both encoders, so that players have them by the middle of the arc, and so that
hardening and speed are done once for the two. VP8 comes first: it is the smaller, and VP9 stands on the same coder.

## 0.12.x — Audit phase (cross-family)

No new features — a security + correctness pass over the whole,
now-complete codec surface, the standard AGNOS pattern (find →
adversarially verify reachability → harden):

- Untrusted-input hardening sweep across every decoder (all four
  families are now full decoders, not just header parsers): re-audit
  every entropy/transform/prediction loop bound, every allocation from
  a stream-derived size, every table index.
- Fuzz-corpus expansion to the decode paths (0.7.0 fuzzed the header
  layer; now the full decoders get corpora).
- A null buffer with a length: `av1_decoder_decode`, `vp8_decoder_decode` and `vp9_decoder_decode` say `DR_ERR_BOUNDS`,
  `h264_decoder_push_annexb` and `h265_decoder_push_annexb` read it (0.11.0's review). One rule for all.
- Allocation audit — allocation confined to `*_init` / one-shot setup;
  hot decode/encode paths allocation-free.
- The report: `docs/audit/YYYY-MM-DD-audit.md`, findings fixed/guarded,
  sound paths verified. Ticks the v1.0 security-audit criterion.

## 0.13.x — Freeze + documentation phase

No behavior change — close the remaining v1.0 criteria:

- **First, what the API still needs.** The freeze here is the 1.x API (the user, 2026-12-27). There are no consumers yet,
  so until it any call may change or go, and an audit's repair need not keep a bad contract. So the small items under
  "What a caller is offered" in [After v1.0](#after-v10--what-the-closed-families-leave-out) are gone through before
  the freeze, not after: those that would change an existing call or its meaning are taken here or dropped; those that
  only add a call can wait for a 1.x minor.
- **Then tarang.** The user ports it to drishti around this arc (2026-12-27): the first consumer, so the first real test
  of the API. What it finds in the way of using it is repaired before the freeze is final.
- **API freeze** — `docs/api.md`: every exported symbol documented,
  the stable 1.x surface declared, internals marked out-of-freeze;
  `STABILITY.md`.
- **Benchmarks** — `docs/benchmarks.md`: decode/encode throughput per
  family with methodology + reproduction (0.7.0's bitreader/VLC numbers
  extended to whole-frame decode).
- **Downstream consumer green** — at least one of tarang / tazama /
  jalwa / aethersafta (or a bundled `examples/` consumer) decoding a
  real stream through the public API.
- **CHANGELOG** complete + gap-free from 0.7.0; `SECURITY.md` current.

## 1.0.0 — close-out

The clean cut once 0.8.x–0.13.x are all green: no code change from the
last 0.13.x, all six v1.0 criteria met, `api.md` freeze in force for
the 1.x line (minors add only). drishti becomes a v1.0+ crate and moves
to the applications libs registry.

## After v1.0 — what the closed families leave out

The user's decision (2026-12-27): what AV1, H.264 and H.265 lack, its range extensions first, is on the roadmap to be
taken up after v1.0. [`after-v1.md`](after-v1.md) is the inventory, item by item: what drishti does today (file and
line), what the item is worth and to whom, and what defines it. Here are its names, (s)mall, (m)edium or (l)arge by the
shape of the code. Nothing below is promised or ordered beyond the sections; each batch is chosen with the user, under
§ *How releases are cut*. The small API items are gone through before 0.13.x freezes the API.

### H.265

- **Decoder:** **Range extensions (RExt)**, the user's first: 4:2:2 and 4:4:4 chroma, 12 bits and more, and their coding
  tools (cross-component prediction, chroma QP offset lists, transform skip up to 32x32, implicit and explicit RDPCM,
  extended precision, persistent Rice adaptation, CABAC bypass alignment), the still-picture and intra profiles that use
  them (l); Monochrome alone (m); Screen content coding (SCC): palette, intra block copy, adaptive colour transform (l);
  Upper layers: MV-HEVC, SHVC, 3D-HEVC, alpha (l); Making up what is missing: a lost reference picture, a lost part of one
  (m); Decoding less on purpose: IRAP or reference pictures alone, no deblocking, no SAO (s); Pictures more than 16384
  samples on a side (s); The default display window (s); Fields joined to frames, and which of the two a field is (m).
- **What a caller is offered:** What a picture that comes out is: its type, TemporalId, QP, and its own SPS (s); MP4's
  framing: length-prefixed units and the hvcC record (s); SEI messages by type (m); Pictures held without a copy, or put
  into the caller's memory; 8-bit planes (m).
- **Speed:** SIMD kernels, and threads: wavefronts, tiles, frames (l).
- **Evidence:** Streams of hardware encoders and devices in the gate, and a part of the gate in CI (m).

### AV1

- **Decoder:** All spatial layers of a scalable stream as output (s); The length-delimited stream format (Annex B),
  read and written (s); Film grain as a choice: off, or its parameters handed over (s); A strict decoding mode, and
  the audit's open decoding decisions (s); Going on after a damaged picture: resume at the next key frame, or
  conceal (m); Decoding less on purpose: key frames or reference frames only, chosen tiles, loop filters skipped,
  hidden frames shown (m); Pictures larger than 16384 samples a side (m).
- **Encoder:** Temporal motion vectors (s); Skip mode (s); Extended partitions (HORZ_A / _B, VERT_A / _B, HORZ_4,
  VERT_4) (s); A separate interpolation filter for each direction (the dual filter) (s); Chroma quantizer offsets
  (s); Still-picture streams (s); What the stream says of its pictures: colour, range, chroma position, render size,
  HDR metadata (s); Timing in the stream (s); Motion search beyond 64 samples (s); The whole motion vector candidate
  list (s); Global motion beyond rotation and zoom (s); Whole-sample motion vectors for screen content (s); The loop
  filters' finer controls (s); A least distance between key frames chosen at scene cuts (s); The remaining frame
  header switches the encoder never uses (s); Rate control with look-ahead or two passes, a peak rate, frame
  dropping (m); Probabilities and state carried from picture to picture (a primary reference frame) (m); Transform
  size and type on inter frames (and on intra block copies) (m); Blocks under 8x8 (m); Several tiles, and pictures
  past one tile's limit (m); Quantizer matrices (m); Superres, resized references, and a change of picture size
  within a stream (m); Film grain coded as parameters (m); A level and tier the stream states and keeps (m);
  Scalable encoding (temporal and spatial layers) (m); Intra-only frames, forward key frames, switch frames (m);
  Resilience to loss: error-resilient inter frames, gradual intra refresh, several tile groups, redundant headers,
  references of the caller's choice (m); Motion searched for the prediction it serves (OBMC, both halves of a
  compound, wedges, each filter) (m); Large-scale tile encoding and tile lists (m); A coding structure with
  look-ahead: hidden alt-ref pictures, a pyramid, backward references, temporal filtering (l); A quantizer for each
  block: segmentation, delta-q, delta-lf, adaptive quantization, a caller's region map (l); Tuning for the eye (l).
- **What a caller is offered:** Metadata OBUs handed to the caller (HDR light levels, mastering display, T.35 /
  HDR10+, timecode, scalability) (s); Colour description, level and tier through the API (s); What a shown picture
  is: render size, frame type, presentation time, layer (s); Every shown picture of a buffer (an output queue), and
  a raw OBU file cut into temporal units (s); The codec configuration record (av1C), the codecs string, and unit
  payloads fit for MP4 / WebM / AVIF (s); Encoder settings and reports H.264's encoder has (s); One-shot decode
  calls that give their memory back (s).
- **Speed:** Encoder speed levels, down to real time (l).
- **Evidence:** The encoder over many sizes in every format, as H.264's matrix does (s); Allocation failures at the
  decoder sites the gate does not reach (s); Large pictures and long clips (m); The Argon streams, and the syntax no
  stream here reaches (the full list) (m).

### H.264

- **Decoder:** Progressive pictures in a stream that allows fields (frame_mbs_only_flag 0, no field or MBAFF picture
  coded) (s); Monochrome (4:0:0) (s); Redundant coded slices, at least ignored (s); Auxiliary coded pictures (alpha)
  (s); Pictures more than 16384 samples on a side (s); Decoding less on purpose: key pictures or reference pictures
  only, the loop filter skipped (s); Bit depths above 8 (High 10, Progressive High 10, High 10 Intra) (m); 4:2:2
  chroma (High 4:2:2, High 4:2:2 Intra) (m); Baseline's error-resilience tools: slice groups (FMO) and arbitrary
  slice order (ASO) (m); The Extended profile: SP and SI slices, slice data partitioning (m); Concealment, and
  carrying on after a damaged or lost unit (m); Random access where there is no IDR picture (recovery point, open
  GOP, gradual refresh) (m); Film grain from the film grain characteristics SEI message (m); Interlaced: field
  pictures and picture-adaptive frame/field (PAFF) (l); Interlaced: macroblock-adaptive frame/field coding (MBAFF)
  (l); 4:4:4 (High 4:4:4 Predictive, High 4:4:4 Intra, CAVLC 4:4:4 Intra), separate colour planes and lossless
  macroblocks (l); Multiview coding (MVC: Stereo High, Multiview High) (l); Scalable coding (SVC: spatial, quality
  and temporal layers) (l).
- **Encoder:** Scene cuts found by the encoder (s); Weighted prediction of P pictures (s); More than eight reference
  pictures (s); A new size, frame rate or reference count in mid-stream (s); Pictures skipped to hold the bitrate
  (s); A peak rate of its own for VBR (maximum bitrate and buffer apart from the target) (s); Colour, range, aspect
  ratio and the display's side data in the stream (s); A mode for screen content (s); A more thorough motion search
  (s); Parameter sets as the caller wants them: their ids, and whether they are repeated (s); CABAC (m); The 8x8
  transform and Intra_8x8 (High profile) (m); Trellis quantisation (m); A QP for each macroblock: adaptive
  quantisation, and the caller's own QP map (m); Long-term references, and recovery from loss without a key frame
  (m); Several slices a picture: by count, by macroblocks, by bytes (m); Temporal layers and pictures that may be
  dropped (m); Periodic intra refresh, and key pictures that are not IDR pictures (m); HRD parameters, buffering SEI
  and filler for a strict CBR stream (m); Scaling matrices, a chroma QP offset, and psychovisual tuning (m); B
  pictures (l); Lookahead and macroblock-tree rate allocation (l); Spatial layers and simulcast from one input (l);
  Other formats: 4:2:2, 4:4:4, monochrome, 10 bits, lossless (l); Interlaced encoding (l).
- **What a caller is offered:** Low-delay output by max_num_reorder_frames (s); What the stream says about its
  pictures: colour, range, aspect ratio, frame rate, profile and level (s); A caller's timestamp carried through the
  decoder (s); MP4's framing: length-prefixed units and the avcC record, both ways (s); A whole clip, or one
  picture, in one call (s); A level or profile asked for by the caller (s); What a picture handed out is: key or
  not, picture type, QP, reference or not (s); A whole clip or one picture decoded in one call (s); SEI messages
  through the API (m).
- **Speed:** Speed settings between fast and full (s).
- **Evidence:** The base layer of a real MVC or SVC stream decoded in the gate (s); JM's reference decoder built as
  a judge (s); Random whole-decoder streams, and order count types 1 and 2 with non-reference pictures, in the gate
  (s); The encoder measured on large pictures, long clips and with the others' tools on (s).

### VP8 and VP9

Added by 0.11.9, against libvpx's controls, settings and options.

- **Decoder:** Fewer layers than a stream has: up to a spatial layer, or up to a temporal one (s); Making up what is
  missing: a lost or damaged frame hidden by what was before it (m); VP8's post-processing: deblocking, blocks of a
  macroblock, noise added, quality taken from the picture before (m); Decoding less on purpose: no loop filter, key
  frames alone (s); Pictures at the size the stream asks for (m); A VP8 frame in pieces: its partitions one by one;
  frames whose partitions are encrypted (s); The pictures a decoder refers to, read and set by the caller (s).
- **Encoder:** VP8: pictures coded ahead of their turn, hidden, out of what is to come (m); Hidden and key pictures
  filtered over time before they are coded (m); VP9: hidden pictures within hidden ones, groups as long as their
  content allows, how much each block is worth to those that refer to it (m); Two passes, or rate control that looks
  ahead (m); Golden pictures finer than the others, under CBR or at a fixed index (s); A quantizer that changes within a frame: segments by detail, by motion, for a region the caller names, or
  refreshed in turn (m); Coefficients chosen by what they cost (a trellis) (m); A frame decided twice, the second time
  by the probabilities that the first came to (s); Speeds: from the best there is to real time (l); Other goals than
  squared error: SSIM, screens, film grain; noise taken out first (m); The offsets of the other quantizers: of DC, of
  chroma, of VP8's Y2 (s); Pictures left out, or coded smaller, to keep a rate (m); Bounds on one picture: how far
  over or under, a key frame's most, an inter frame's most (s); What a frame refers to and what it replaces, chosen by
  the caller; temporal and spatial layers (l); Streams that survive loss: no context from the frame before, no
  adaptation behind it (s); VP9's other profiles: 4:2:2, 4:4:0, 4:4:4, 10 and 12 bits (m); What the stream says of its
  pictures: colours, range, the size to show them at (s); VP9's levels: held to one, or told which one a stream needs
  (s); Key frames not too close together; VP9's intra-only frames (s); A rate controller of the caller's (s).
- **What a caller is offered:** What a decoded frame was: its index, which references it used and replaced (s); WebM
  and Matroska, read and written (m); A VP8 frame's partitions as they are written (s).
- **Speed:** SIMD kernels, and threads: VP8's token partitions, VP9's tiles and rows of superblocks (l).
- **Evidence:** Streams of other makers' encoders: of hardware, of browsers' calls (s).

### All, and the library around them

- **Encoder:** The decisions changed in mid-stream, and an encoder that keeps to a time budget (s); Two-pass rate
  control (m); Variable frame rate: timestamps in rate control and in the stream (m); A constant-quality mode (as
  x264's CRF) (m).
- **What a caller is offered:** A codec instance taken back or started over for another clip (s); The same
  names for the same things in both families (s); Memory that follows a change of picture size (s); IVF read and written as a stream (s); Names for the families' own error codes
  (s); Input in pieces: bytes as they arrive, cut anywhere (s); What a stream is before decoding it, and being told when it changes (s); Quality and coding
  statistics from the encoders (PSNR, SSIM, bits by kind) (s); Where in the stream an error lies (s); Other sample
  layouts in and out: 8-bit planes, NV12 / P010, RGB, Y4M (m); Pictures held without a copy, and the caller's own
  buffers (m); What the decoder knows of each block: QP, modes, motion vectors, references (m); Callbacks: parts of
  a picture as they are ready, progress, and a way to stop a call (m).
- **Speed:** SIMD kernels (l); Threads: tiles, superblock rows, frames, and instances on different threads (l).
- **Evidence:** Streams from hardware encoders and real devices (s); Other platforms built and tested: aarch64
  Linux, AGNOS, Windows, macOS (m); The conformance gates in CI (m).

## Out of scope (for v1.0)

- MP4 / WebM / Matroska demuxing — container work beyond IVF belongs to
  a future container lib, not drishti.
- HEVC encode — no sovereign x265-replacement is registered; re-enters
  via the crate registry or not at all.
- Hardware acceleration — drishti is the CPU reference; a GPU path is a
  post-1.0 lever behind mabda.
- Audio — that's shravan.

---

## Toolchain

Toolchain bumps are not roadmap items. The current pin, its history and the bump procedure live in
[`state.md`](state.md) § Toolchain.

The "Moving the cyrius pin to 6.6.5 / 6.6.6" checklists that used to sit here are retired:
- the four lint deferrals that 6.6.5's case-folding linter caught were reworded at 0.7.131;
- `lib/` is re-vendored from the pinned snapshot on every bump (`cyrius lib sync --full`);
- `cyrius.lock` now exists and is committed.

One caution from those checklists still applies. Since 6.6.6, `cyrius deps` FAILS rather than
warns when it cannot write `cyrius.lock`, so every CI checkout must be writable. Both workflows
today run `cyrius deps` in a normal `actions/checkout` workspace, which is.

---

## Appendix — the 0.7.x AV1 build log (history, not plan)

Kept verbatim from the 0.7.x roadmap, so that the bite references in the CHANGELOG and in source
comments still resolve. It records what was written at the time, including deferrals that were
closed later. The plan is § 0.8.x.

Baseline (0.7.0): OBU layer + sequence header.

- **frame-header OBU** — **done (0.7.1)**: full `uncompressed_header()`
  (5.9.2) for every frame type (key / inter / intra-only / switch /
  show_existing), cursor-true; the ref-frame state machine
  (`set_frame_refs` 7.8, `frame_size_with_refs`, reference update 7.20,
  `mark_ref_frames`); frame-size overrides + superres + render size;
  full-fidelity `Av1Seq` growth; the shared `su(n)`/`ns(n)` descriptors.
- **entropy decoder** — **done (0.7.2)**: the multi-symbol adaptive-CDF
  arithmetic (symbol) decoder (spec 8.2 — init_symbol / read_symbol +
  CDF adaptation / read_bool / read_literal / exit_symbol), plus the
  paired symbol encoder (encode-lane seed) so every path round-trips.
- **intra still-picture decode — MILESTONE** — partition tree, intra
  prediction modes, inverse transforms, reconstruction (profile-0
  keyframes: first pixels out). Sub-bites: YUV frame buffer **(done
  0.7.3)** → inverse transforms **(done 0.7.4)**: DCT 4-64 / ADST 4-16 /
  identity / WHT + the 2D driver (`src/av1_itx.cyr`) → intra prediction
  **(done 0.7.6-0.7.10: `src/av1_intra.cyr` — non-directional
  DC/PAETH/SMOOTH×3 + V/H; the full angled directional prediction + intra
  edge filter/upsample/corner; recursive filter-intra (7.11.2.3);
  chroma-from-luma (7.11.5). The 7.11.2 + 7.11.5 intra layer is
  complete.)** → dequantization **(done 0.7.11: `src/av1_quant.cyr` —
  Dc/Ac Qlookup + get_qindex/get_dc_quant/get_ac_quant, 7.12.2)** → the
  reconstruct glue **(done 0.7.12: `src/av1_recon.cyr` — dequant →
  inverse transform → FLIPADST-flipped residual add, 7.12.3; first pixels
  from a coefficient array)** → coefficient decode **(done 0.7.13-0.7.18 —
  0.7.13: `src/av1_scan.cyr`, the scan orders + get_scan (5.11.41);
  0.7.14: `src/av1_coeff.cyr`, the level contexts get_tx_class /
  get_coeff_base_ctx / get_br_ctx (8.3.2); 0.7.15-0.7.16:
  `src/av1_coeffcdf.cyr`, all 7 default coefficient CDF families (txb_skip
  / eob_pt / eob_extra / dc_sign / coeff_base_eob / coeff_base / coeff_br);
  0.7.17: `src/av1_coeffs.cyr`, the coeffs() reading loop (5.11.39) — a
  transform block decodes end-to-end, round-trip tested; 0.7.18: the
  adaptive per-tile CDF context (`av1_ccdf_*`) so decode works with CDF
  adaptation on — both `disable_cdf_update` modes complete)** → the
  block/partition decode **(done 0.7.19–0.7.25 — 7-bite arc: 0.7.19
  `src/av1_noncoeffcdf.cyr` the non-coeff CDF tables; 0.7.20
  `src/av1_modeinfo.cyr` the intra mode-info reads (skip / y+uv mode / CfL /
  angle / filter-intra decode + inverse encode) with the shared block-size
  conversion tables; 0.7.21 `src/av1_txsize.cyr` the intra transform-size
  read (`read_tx_size` / `tx_depth` decode + inverse encode + the
  Max_Tx_Size_Rect / Max_Tx_Depth / Split_Tx_Size tables); 0.7.22
  `src/av1_txtype.cyr` the transform-type derivation (`compute_tx_type` /
  `transform_type` / `get_tx_set`) spliced into the coeffs loop, retiring the
  PlaneTxType caller-input; 0.7.23 `src/av1_residual.cyr` the residual driver
  (`residual()` / `transform_block()`) composing predict_intra → coeffs() →
  reconstruct() per tx block into a DrFrame — a transform block decodes to
  pixels; 0.7.24 `src/av1_partition.cyr` the partition tree
  (`decode_partition` / `decode_block`, all 10 partition types + the block
  orchestration + MI grids + encode lane) — a full partition tree round-trips;
  0.7.25 `src/av1_tile.cyr` the tile/frame loop (`decode_tile` + the
  CDF/symbol wiring) driving decode_partition over a tile into a DrFrame = the
  **first fully decoded keyframe** — the intra still-picture decode MILESTONE
  is complete)**.
- **inter + filters** — motion compensation, deblocking, CDEF, loop
  restoration, film-grain synthesis. **In progress**: the deblocking loop
  filter is complete (`src/av1_deblock.cyr` — kernels in 0.7.27, the edge loop
  + main driver + LoopfilterTxSizes in 0.7.28). CDEF (7.15) is **complete**: the
  kernels (`src/av1_cdef.cyr` — 7.15.2 direction search + 7.15.3 constrain/
  filter) landed in 0.7.29; the process + block process (7.15.1) + the
  `CdefFrame`/`CdefIdx` wiring landed in 0.7.30 — a deblocked frame derings into
  a fresh `CdefFrame`. The 0.7.30 driver enforces the CDEF frame contract via a
  coverage guard (`av1_cdef_coverage_ok`): it rejects with `DR_ERR_BOUNDS` any
  frame that doesn't cover the MI grid (`MiCols*4 x MiRows*4`), and
  `av1_cdef_frame_new` allocates the `CdefFrame` with border >= 8 so it always
  does. The `read_cdef` (5.11.56) / `clear_cdef` syntax primitives (the `cdef_idx`
  bitstream read) landed in 0.7.31 (`av1_modeinfo.cyr`, round-trip tested), and
  0.7.32 wired them into `intra_frame_mode_info` (after `read_skip`) + the
  `decode_tile`/`encode_tile` SB loop, guarded by a per-tile CDEF context
  (`av1_tile_set_cdef_ctx`). The **frame-header activation** helper
  (`av1_activate_intra_filters`, 0.7.41) now calls `set_cdef_ctx` straight from the
  parsed header, and the OBU / `tile_group_obu` walk (0.7.42–0.7.45) feeds real tile
  bytes into it — a keyframe decodes raw OBU bytes to pixels end-to-end through the full
  CDEF-inclusive loop-filter chain. Loop
  restoration (7.17) is **complete** (`src/av1_lr.cyr`): both filter kernels — the
  **Wiener** separable 7-tap (0.7.33) and the **self-guided / SGR** box filter
  (7.17.2/7.17.3, 0.7.34) — plus the stripe-loop process/loop_restore_block driver
  (7.17.1/2, 0.7.35). **The in-loop filter layer's pixel processes are done**
  (deblocking + CDEF + loop restoration all have kernels + drivers). `read_lr`
  (5.11.57) is split (bigger than `read_cdef`): the symbol-coder subexp-bool
  primitives (`NS`/`decode_subexp_bool`/signed-with-ref + `av1_recenter`) landed in
  0.7.36; the restoration-type CDFs + `read_lr_unit` (per-unit type + Wiener /
  SGR-xqd reads + the Ref predictor) landed in 0.7.37; the `read_lr` per-superblock
  geometry (the unit-range loop, incl. superres) landed in 0.7.38, and the
  `decode_tile` wiring (`read_lr` + the per-tile `av1_lr_ref_reset`, guarded by
  `AV1TILE_LRPARAMS`) landed in 0.7.39 — **loop restoration is complete through the
  decode-tile layer** and round-trip-tested end-to-end (unlike CDEF, verified only at
  the mode-info level). The three filters are now **chained** by the in-loop filter
  pipeline (`src/av1_decode.cyr`, `av1_apply_loop_filters`, 0.7.40 — deblock -> CDEF
  -> LR in spec-7.4 order), and the **frame-header filter activation** step landed in
  0.7.41 (`av1_lr_params_from_fh` builds the `Av1LrParams` from the header;
  `av1_activate_intra_filters` attaches it + the CDEF context to a decode tile —
  end-to-end tested by decoding a keyframe tile with header-derived LR params), and
  **tile-group OBU parsing** (`av1_tile_group_parse`, spec 5.11.1) landed in 0.7.42.
  The **frame-level driver** `av1_decode_frame` landed in 0.7.43 (parsed headers ->
  pixels), and the **OBU-stream walk** `av1_decode_obus` landed in 0.7.44 — it parses
  the seq (`av1_seq_parse`) + fh (`av1_frame_parse_uncompressed_header`) from raw OBU
  bytes and drives `av1_decode_frame`, so a full `TD + SEQUENCE_HEADER + FRAME_HEADER
  + TILE_GROUP` stream **decodes from raw bytes to pixels end-to-end**. 0.7.45 added
  the **combined FRAME OBU (type 6)** — the common real-stream form (frame header +
  tile group in one OBU); the walk byte-splits off the tile group (spec 5.10) and
  decodes it, so both OBU forms decode end-to-end. **The raw-bitstream-to-pixels loop
  is closed.** The four remaining AV1-decode capabilities (user directive: pursue
  ALL, don't drop any) — **(1) multi-tile** (per-tile MI origins; invasive but
  table-free), **(2) superres** upscaling (7.16; needs the `Upscale_Filter` table),
  **(3) inter** prediction (the big arc; needs the interpolation-filter tables), and
  **(4) 10-bit** (mostly done — the pixel pipeline already threads `bit_depth`). Doing
  the table-free ones first (10-bit landed 0.7.46; **multi-tile is COMPLETE**:
  frame-addressed MI grids 0.7.47, tile-window origins 0.7.48, driver + first 2-tile
  decode 0.7.49, tile-relative coeff-context + intra-reference rebases 0.7.50,
  multi-tile-**group** frames 0.7.51); **superres COMPLETE** (7.16 — 0.7.52–0.7.56, a
  use_superres keyframe decodes end-to-end, reference-confirmed against dav1d). **INTER
  primitives complete** (the last of the four tracks, and the biggest — every warp form, the
  temporal-MV arc, compound and inter-intra are in; every MC geometry, motion mode, compound/masked form, interpolation filter and reference geometry is in (scaled-reference MC wired 0.7.110, BILINEAR 0.7.108); inter FRAMES decode as of the 0.7.119-0.7.125 arc (the intra fork inside an inter frame 0.7.122/123, segmentation 0.7.125); delta-q / delta-lf still reject the tile — 7.11.3: the Subpel_Filters
  table 0.7.57, the `put_8tap` 8-tap MC kernel 0.7.58 (reference-confirmed vs dav1d
  `put_8tap_c`), the `emu_edge` frame-boundary block fetch 0.7.59 (reference-confirmed vs
  dav1d `emu_edge_c`), and the **MC driver** `av1_mc_pred_block` 0.7.60 (spec 7.11.3.1
  steps 10+13: the unscaled 1/16-pel MV split → `emu_edge` gather → `put_8tap` → `Clip1`
  into the `DrFrame`, for the single-ref/translation-only/non-compound/unscaled base case;
  spec-literal-reference-tested; a 5-slice adversarial review found + fixed 3 defects — a
  critical i64-overflow guard bypass, a major scaled-chroma-ref acceptance, and a minor
  per-call arena alloc), and the **reference-frame buffer / DPB** `av1_dpb.cyr` 0.7.61 (spec
  7.20 reference frame update + 7.21 loading: the 8-slot pixel `FrameStore` + `av1_dpb_store`/
  `_update`/`_load`, the `av1_dpb_ref_frame` inter hook mapping `ref_frame_idx` to the stored
  frame the MC driver reads, and the `av1_decode_stream` multi-frame OBU walk; a 5-slice
  adversarial review returned no findings), the **MV-prediction foundation** `av1_mv.cyr`
  0.7.62 (spec 7.10.2: the `Av1Mv` (row,col) representation + `av1_lower_mv_precision` 7.10.2.10 +
  `av1_setup_global_mv` 7.10.2.1 — the global-motion MV candidate, the leaf-first entry to the
  MV-pred arc), the **MV candidate stack** `av1_mv.cyr` 0.7.63 (`Av1MvStack` + `av1_mv_stack_add`
  — the dedup-or-append core of the search-stack processes 7.10.2.8/9 — + the stable
  `av1_mv_stack_sort` 7.10.2.11 + `has_newmv`), the **spatial neighbour scans** `av1_mv.cyr`
  0.7.64 (`av1_mv_scan_row`/`_col`/`_point` 7.10.2.2/3/4 + `av1_add_ref_mv_candidate` 7.10.2.7 + the
  search-stack selection preambles, over the `Av1MvCtx`/`Av1MiRec` grid), and the **`find_mv_stack`
  driver** `av1_mv.cyr` 0.7.65 (`av1_find_mv_stack` 7.10.2 + `av1_mv_extra_search`/`_add_extra`
  7.10.2.12/13 + `av1_mv_context_and_clamping` 7.10.2.14 + `av1_clamp_mv_row`/`_col` — the full
  candidate list + entropy contexts, temporal deferred), the **inter mode-info MV component
  decode** `av1_intermode.cyr` 0.7.66 (the MV CDF family + `av1_read_mv`/`_read_mv_component` 5.11.32 +
  the paired encoder — turning the entropy stream + PredMv into a Mv), the **single-prediction
  inter mode reads** `av1_intermode.cyr` 0.7.67 (`av1_read_inter_mode`/`_read_drl_idx`/
  `av1_assign_mv_single` 5.11.32 + the New/Zero/Ref/Drl CDFs — composing the find_mv_stack contexts +
  candidate stack + read_mv into a decoded inter YMode + Mv), the **reference-selection reads**
  `av1_intermode.cyr` 0.7.68 (`av1_read_is_inter` 5.11.30 + `av1_read_single_ref` 5.11.25 + the
  Is_Inter/Single_Ref CDFs — the single RefFrame[0] decode), the **compound reference path**
  `av1_intermode.cyr` 0.7.69 (`av1_read_comp_mode` + `av1_read_compound_ref` 5.11.25 + the Comp_Mode/
  Comp_Ref_Type/Comp_Ref/Comp_Bwd_Ref/Uni_Comp_Ref CDFs — all 16 compound reference pairs), and the
  **compound mode path** `av1_intermode.cyr` 0.7.70 (`av1_read_compound_mode` + `av1_get_mode` +
  `av1_assign_mv_compound` 5.11.32 + the Compound_Mode CDF — the two-list mode/MV decode), the **interp
  filter + motion mode reads** `av1_intermode.cyr` 0.7.71 (`av1_read_interp_filter` 5.11.30 +
  `av1_read_motion_mode`/`av1_read_use_obmc` 5.11.27 + the Interp_Filter/Motion_Mode/Use_Obmc CDFs), and the
  **inter-intra reads** `av1_intermode.cyr` 0.7.72 (`av1_read_interintra`/`_interintra_mode`/
  `_wedge_interintra`/`_wedge_index` 5.11.28 + the new av1_iicdf blob), and **read_compound_type**
  `av1_intermode.cyr` 0.7.73 (the full 5.11.29 driver — `av1_read_comp_group_idx`/`_compound_idx`/
  `_compound_type_sym` + `av1_read_compound_type` composing them with the shared wedge_index +
  wedge_sign/mask_type literals, Wedge_Bits, the av1_comptype_* record; all bites' adversarial reviews
  returned no findings), and the **MI-grid population** `av1_mv.cyr` 0.7.74 (`av1_mi_store_mode` /
  `av1_mi_store_final` — the 5.11.4 decode_block storage loops, writing a decoded block's mode info across
  its bw4 x bh4 footprint, clipped to the frame; this CLOSES the producer->consumer loop the scans depend on)
  are in, and the **neighbour CDF contexts** `av1_intermode.cyr` 0.7.75 (`av1_nbctx_setup` 5.11.18 +
  `av1_check_backward`/`av1_count_refs`/`av1_ref_count_ctx` + `av1_is_inter_ctx`/`av1_comp_mode_ctx` — the
  FIRST un-deferral, feeding the 0.7.68/0.7.69 reads for real now the grid is populated) — **THE INTER
  MODE-INFO BITSTREAM-READ LAYER IS COMPLETE and the grid it feeds is populated**, and the **reference-context
  family** `av1_intermode.cyr` 0.7.76 (the seven ref_count_ctx derivations + `av1_comp_ref_type_ctx` + the
  `av1_single_ref_ctxs` / `av1_comp_ref_ctxs` fillers — the reference reads' contexts are no longer caller
  inputs) is in too, and the **last three contexts** `av1_intermode.cyr` 0.7.77 (comp_group_idx /
  compound_idx / interp_filter + the Av1MiRec grid fields they read — **every inter CDF context is now
  derived**; the caller supplies only AvailU/AvailL + the order-hint distances, as the spec does), and the
  **gating orchestrators** `av1_intermode.cyr` 0.7.78 (`av1_read_interintra_mode` 5.11.28 +
  `av1_needs_interp_filter` / `av1_read_interp_filters` 5.11.23 — the gating 0.7.71/0.7.72 deferred to "the
  caller") and the **warp-sample leaves** `av1_mv.cyr` 0.7.79 (`find_warp_samples` / `add_sample` 7.10.4 +
  `has_overlappable_candidates` — what read_motion_mode's OBMC/LOCALWARP gating needs) are in, and the
  **read_motion_mode gating driver + is_scaled** 0.7.80 (`av1_read_motion_mode` — the full 5.11.27 gate over
  the _sym leaves + warp samples + `av1_is_scaled` `av1_frame.cyr`, with the gate-replaying encoder inverse;
  the last gating orchestrator) and the **read_ref_frames dispatcher + seg_feature_active** 0.7.81
  (`av1_read_ref_frames` — the 5.11.25 dispatch: skip_mode / segmentation fixed paths / the comp_mode gate
  into the 0.7.68/0.7.69 trees; + `av1_seg_feature_active` 5.11.14 `av1_frame.cyr`) and the **5.11.23
  ORCHESTRATOR itself** 0.7.82 (`av1_inter_block_mode_info` — the complete per-block inter mode-info
  decode as one call, with the Av1InterBlock record + the full encoder inverse) and the **5.11.18
  OUTER DISPATCH** 0.7.83 (`av1_inter_frame_mode_info` + `read_skip_mode` 5.11.10 + the is_inter
  selection; segmentation reads / delta-q/lf / the intra fork remain hard-gated deferrals of this
  list) are in too, and **THE INTER TILE DECODE 0.7.84 — THE MILESTONE, REACHED**
  (`src/av1_intertile.cyr`: a genuine skip-path inter frame decodes end-to-end, raw bytes →
  motion-compensated pixels from the DPB, through `av1_decode_stream`), and **THE NON-SKIP INTER
  RESIDUAL 0.7.85 — UNIFORM-TX** (`av1_transform_block_inter`/`av1_residual_inter`: `inter_tx_type`
  reads + inter coeffs + reconstruct-onto-MC; non-skip inter blocks decode with a real residual,
  TX_MODE_LARGEST scope; the inter transform-type CDF/inverse/membership tables land in
  `av1_txtype`/`av1_noncoeffcdf`), and **THE VAR-TX INTER RESIDUAL 0.7.86** (`av1_read_var_tx_size` +
  the `txfm_split` CDF/ctx + `av1_transform_tree` + the per-4x4 `TxTypes` grid — TX_MODE_SELECT non-skip
  inter blocks now decode, each luma transform-partition leaf reconstructed onto the MC prediction; the
  encode inverse + a per-leaf plan land too), **COMPOUND AVERAGE INTER PREDICTION 0.7.87**
  (`av1_mc_pred_compound` + the `put_8tap` prep/`ib` precision path — a two-reference block predicts from
  BOTH refs and averages them; scope `COMPOUND_AVERAGE` only), and **COMPOUND DISTANCE (jnt) 0.7.88**
  (`av1_dist_wtd_fwd` 7.11.3.15 order-hint weights + the generalized weighted combine — `compound_idx==0`
  blends the two predictions by distance; masked wedge/diffwtd still refused), and **COMPOUND DIFFWTD
  (masked) 0.7.89** (`av1_diffwtd_mask_build` 7.11.3.12 per-pixel difference mask + the 7.11.3.14 mask
  blend + chroma subsampling — `comp_group_idx==1 && type==DIFFWTD` blends by a difference mask), and
  **COMPOUND WEDGE (masked) 0.7.90** (`av1_wedge_master_tbl` + `av1_wedge_cb_tbl` + `av1_wedge_mask_build`
  7.11.3.11 — a codebook wedge mask (oriented soft boundary) via the master oblique/vertical planes + the
  3×16 codebook; closes the masked family, both DIFFWTD + WEDGE in scope), and **SMOOTH INTER-INTRA 0.7.91**
  (`av1_ii_smooth_mask_build` 7.11.3.13 + `av1_mc_pred_interintra` — a single-ref inter block blends its MC
  with an INTRA prediction (the keyframe `av1_intra_predict` invoked from the inter path) via a smooth mask;
  final-precision blend, chroma-regenerated mask; overhang refused), and **WEDGE INTER-INTRA 0.7.92**
  (the `is_wedge` branch of `av1_mc_pred_interintra` — the second interintra variant blends the MC with an
  INTRA prediction through a WEDGE mask from the compound codebook 7.11.3.11, built on LUMA at the nominal
  size with `wedge_sign` forced 0 and chroma SUBSAMPLING the luma mask (unlike smooth's per-plane regen);
  reuses the verified codebook + the final-precision blend — **closes the masked-interintra family, every
  AV1 interintra mode now decodes**), and **WARP ESTIMATION 0.7.93** (`av1_warp_estimation` 7.11.3.8 +
  `av1_resolve_divisor` 7.11.3.7 + the lazy `Div_Lut[257]` — the least-squares solve turning the
  find_warp_samples CandList into a 6-param affine LocalWarpParams + LocalValid; a pure derivation like
  setup_global_mv, NOT yet wired to pixels — LOCALWARP stays gated until warp MC; the libaom LS_MAT
  accumulator clamp is DEFERRED as un-witnessable here), and **SETUP SHEAR 0.7.94** (`av1_setup_shear`
  7.11.3.6 — the warp model → shear params `alpha/beta/gamma/delta` + a `warpValid` realizability flag;
  reuses the 0.7.93 `resolve_divisor` on `wmmat[2]` (RAW output, not the determinant), reduces to multiples
  of `1<<WARP_PARAM_REDUCE_BITS`, rejects when `4|alpha|+7|beta|` or `4|gamma|+4|delta|` >= `1<<16`; a pure
  derivation, un-defers the 0.7.93 shear-realizability check), and **WARP FILTER TABLE 0.7.95**
  (`av1_warp_filter` — the `Warped_Filters[193][8]` signed 8-tap interpolation table 7.11.3.5, machine-
  generated from a re-fetched dav1d `src/tables.c` and MD5-anchored; the last table needed before the
  per-pixel warp; NOT yet consumed), and **BLOCK WARP KERNEL 0.7.96** (`av1_warp_affine_8x8` 7.11.3.5 —
  the per-8x8 warp motion-compensation kernel: a two-pass separable filter applying the shear params through
  Warped_Filters, `Round2(·,7−ib)` H into a signed mid then `Clip1(Round2(·,7+ib))` V — the FULL 7±ib rounds
  because the warp table sums to 128, NOT put_8tap's 6±ib; verified standalone against the cached dav1d
  `warp_affine_8x8_c`; NOT yet wired), and **WARP PREDICTION DRIVER 0.7.97** (`av1_warp_pred_block` 7.11.3.5 —
  per 8x8 sub-block projects the block centre through the wmmat to the source position + the sub-pixel phase
  seeds (`mx=(sx4−4α−7β)&~0x3f`), gathers the 15x15 padded reference via `emu_edge`, runs the 0.7.96 kernel,
  writes back cropped; luma + subsampled chroma; verified standalone against the cached dav1d `warp_affine`
  driver; the whole warp pixel path is now assembled), and **LOCALWARP DECODES TO PIXELS 0.7.98** (the warp
  milestone — the inter tile decode builds the local warp model (`warp_estimation`→`setup_shear`) and predicts
  each plane through `av1_warp_pred_block`, with the per-plane useWarp gate (nominal ≥8 warps, else translation)
  and the load-bearing `det==0`→translation fallback; a LOCALWARP inter block decodes end-to-end to warped
  pixels). DEFERRED to
  the conformance era: the `fwd_eq_bck` compound_idx CDF-context term (5.11.29) — it shifts one binary
  symbol's context, un-witnessable by a self-consistent round-trip, so it lands with external jnt vectors,
  not on the pre-conformance decode lane (LANDED 0.8.3 bite 5: it desynced libaom's `av1-1-b8-05-mv` and every
  `--cpu-used=0` stream); likewise the warp `LS_MAT`-clamp. The three 0.7.98-review test-coverage
  witnesses (MINOR, code was already verified-correct) are **CLOSED in 0.7.99** via a nested-SPLIT harness: the
  8×8-chroma-boundary useWarp gate (16×16-luma block, chroma `nw==8` warps), the 4×4-chroma translation fallback
  (8×8-luma block, chroma `nw==4` translates), and the edge-overhang nominal-vs-clamped gate (16×16 block
  bottom-cut in a 32×28 frame) — each mutation-verified. **GLOBALWARP 0.7.100** (useWarp==2 — a single-ref
  GLOBALMV block whose reference carries a `GmType>TRANSLATION` global model warps with `gm_params`: the model
  is `av1_warp_model_from_global` (gm_params ARE wmmat, so no least-squares) → `setup_shear`, reusing the same
  per-plane useWarp gate + `av1_warp_pred_block`; gated `!force_integer_mv && !is_scaled` per dav1d
  `gmv_warp_allowed`; the `Mv[0]==global MV` translation fallback covers useWarp==0; a GLOBALMV **inter-intra**
  block that would warp is REJECTED, not silently translation-blended — the review caught that), and
  **OBMC 0.7.101** (overlapped block MC, spec 7.11.3.9/10 — the SECOND motion mode: an OBMC block's own MC
  is smoothed at the top/left edges with the above-row + left-col neighbours via a raised-cosine `Obmc_Mask`;
  `av1_obmc_predict` two-pass scan + `av1_obmc_overlap` blend, gated per the spec asymmetry (above pass has a
  residual-size gate, left pass none); verified pixel-exact vs a spec-literal `obmc_ref.py`), and the
  **TEMPORAL-MV arc** (3 bites, the last find_mv_stack deferral): **Bite 1 / producer 0.7.102** (`av1_mv_save_field`
  — save each inter frame's per-8x8 motion field into the DPB it refreshes, spec 7.19/7.20; `AV1REF_SAVED_MF`
  storage + the `av1_frame_dec_finish` hook; output-neutral, KAT vs a spec-literal `tmvs_save_ref.py`), and
  **Bite 2 / motion_field_estimation 0.7.103** (spec 7.9 — 2a: `Div_Mult[32]` + `av1_get_mv_projection` +
  `av1_get_block_position`/`project` as KAT'd leaves; 2b: `av1_mv_projection` (7.9.2 per-ref) +
  `av1_motion_field_estimation` (7.9.1 useLast/refStamp driver) + the reusable `MotionFieldMvs` scratch + the
  `av1_tile_set_inter_ctx` frame-start hook behind `use_ref_frame_mvs`; still output-neutral), and
  **Bite 3 / the scan 0.7.104** (spec 7.10.2.5/6 — `av1_temporal_scan` + `av1_add_tpl_ref_mv`: find_mv_stack
  reads `MotionFieldMvs`, folds projected temporal MVs into the candidate stack + derives `ZeroMvContext`,
  gated on `use_ref_frame_mvs`; the FIRST output-changing temporal bite — closes the temporal-MV arc), and
  **inter-intra warp-blend 0.7.105** (spec 7.11.3.1 — a GLOBALWARP inter-intra block warps the inter part per
  plane into `Av1_McOut` then runs the unchanged mask blend; un-defers the 0.7.100 `is_ii && warp_valid`
  reject; `av1_warp_pred_gen` + `av1_mc_pred_interintra_w`), and **compound GLOBAL_GLOBALMV warp 0.7.106**
  (spec 7.11.3.5 isCompound — each ref warps at INTERMEDIATE precision into `Av1_McTmp`/`Av1_McOut` then the
  existing combine; a latent-mis-decode fix that lifts the `is_comp==0` restriction; `av1_warp_affine_8x8` +
  `compound` flag + a dedicated `Av1_McWarp8` kernel scratch), and the **filter-set + reference-geometry
  leaves 0.7.107** (output-neutral: `av1_mc_filter_set` — the 7.11.3.4 `Subpel_Filters` set selection, total
  by construction, closing a latent unmasked-vertical-set OOB — plus `av1_mc_ref_compat` / `av1_mc_ref_unscaled`
  split along the seam where the translation and warp gates will diverge), and **BILINEAR MC + the 7.11.3.3
  scaling geometry 0.7.108** (`av1_mc_filter_set` admits filter 3 -> the already-present bilinear set 5, the
  `av1_mc_pred_core` reject lifted; plus `av1_mc_scale_valid`/`_scaled_step`/`_scaled_start`/`_scaled_last`/
  `_scaled_mid_h` as unwired KAT'd leaves, and `av1_scale_factor` shared with `av1_is_scaled`).
  Then the **scaled convolve kernel 0.7.109** (`av1_mc_put_8tap_scaled` — the two-pass stepping convolve
  with per-tap `Clip3` reads and its own 262x128 intermediate; verified standalone, bit-identical to the
  unscaled path at step 1024), and **scaled-reference MC WIRED 0.7.110** (`av1_mc_pred_core` splits the
  reference gate by kind: format mismatch stays a permanent reject, exact dimension equality becomes the
  unscaled fast-path selector, a non-conformant ratio is `DR_ERR_BAD_HEADER`, and anything else takes the
  scaled convolve; warp deliberately keeps rejecting a scaled reference). This closes the last
  **MC-geometry** track; two inter gaps remain, each cleanly rejected on geometry before any symbol is
  read. **Sub-8x8 chroma units spanning sibling blocks landed 0.7.112-0.7.113** (`compute_prediction`
  storage-loop hoist + the spec plane loop, then the live emission loop: each 2x2 chroma quadrant borrows
  its own sibling's MV / reference / interp filters from the MI grid, with the `someUseIntra` collapse).
  **Inter-intra overhanging the frame edge landed 0.7.115** (the intra half is staged into `Av1_McIntra`
  via `av1_intra_predict_gen` and only the blended region is committed), on top of the **0.7.114 security
  fix** (the intra path wrote past the plane allocation on any frame whose dimensions were not a multiple
  of the superblock size — MI-aligned allocation + a 32-sample border). That overhang gap — **inter prediction
  clamping to the visible plane, leaving the band `[FrameWidth, MiCols*4)` stale for deblocking and CDEF to
  read back** — was itself closed in **0.7.116**: `DrFrame` carries its allocated extent and the prediction
  writers bound against it (`dr_frame_plane_alloc_w/h`), matching spec/dav1d/libaom, which all predict over
  the nominal extent into padded storage. Formerly the LAST
  inter-prediction track before inter frames decode end-to-end; all table-free bar the warp filter +
  Obmc_Mask + Div_Mult, dav1d `mc_tmpl.c` / `refmvs.c` references in hand).
  See memory `av1-decode-remaining-tracks`.
