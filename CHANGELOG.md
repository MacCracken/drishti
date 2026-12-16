# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### 0.9.1 (in progress) — H.264: Constrained Baseline, P slices and reference pictures

**0.9.1's outcome:** every in-scope Constrained Baseline vector, and x264 / openh264 Baseline encodes, decode every
frame bit-exact. Its bites, newest first:

- **Bite 2, the reference pictures: marking, list 0 and C.4's buffer, held to ffmpeg and to a port.**
  - **`src/h264_dpb.cyr`** is now the whole decoded picture buffer: reference picture marking (8.2.5: the sliding
    window, all six memory management control operations, long-term references, MaxLongTermFrameIdx), the gaps in
    frame_num (8.2.5.2, C.4.2: the "non-existing" frames, with their order counts under POC types 1 and 2, and
    7.4.3's PrevRefFrameNum), RefPicList0 for P slices (8.2.4.1, 8.2.4.2.1, 8.2.4.3, every modification), and C.4's
    output-order DPB exactly: Max( 1, max_dec_frame_buffering ) frame buffers whose fullness counts reference
    pictures too, bumping only when a buffer is needed, C.4.5.2's direct output of a non-reference picture, and an
    IDR picture's `no_output_of_prior_pics_flag` dropping what C.4 has not output. New: `h264_dpb_begin` (gaps,
    the IDR / mmco 5 output, the order count, the slot), `h264_dpb_finish(dpb, sh)` (marking, storage),
    `h264_dpb_list0`; a picture may begin without samples. A stream asking for a reference that is not there
    fails the new `H264_ERR_BAD_REF` (37): a gap in frame_num without `gaps_in_frame_num_value_allowed_flag`, a
    modification or an mmco naming no such picture (or a "non-existing" one where 8.2.5.2 forbids it), an index
    past MaxLongTermFrameIdx, more reference frames than `max_num_ref_frames`, a P slice with nothing to refer to,
    a DPB that bumping cannot empty.
  - **The decoder** no longer refuses a gap in frame_num or an IDR picture with `no_output_of_prior_pics_flag`
    (0.9.0's two `not-yet`s): it decodes past both. Pictures now leave when C.4 bumps them, so a reference picture
    waits until its frame buffer is needed (0.9.0 counted only the pictures waiting for output); the order is
    unchanged.
  - **The gate's new `refs` section**, on every progressive JVT vector: the driver's trace mode runs the buffer's
    bookkeeping without samples and traces each marking state and each P slice's list; a spec-literal port,
    `scripts/refs/h264_refs_ref.py` (new), computes both from the header elements the other sections hold to JM
    and ffmpeg, and drishti must equal it event for event; ffmpeg's own decoder (`-debug mmco`) must state the
    port's marking. Two findings on ffmpeg's side, documented in the gate: it infers at most `max_num_ref_frames`
    frames of a gap (the same references after it, other frames between; those streams are judged by order), and
    it does not implement FMO (FM1_BT_B is held to the port alone). Under full parallel load one vector's reading
    (CABAST3_Sony_E) twice showed long-term frames the stream never marks, never in isolation: the reader now takes
    only the lines after ffmpeg's decoder thread starts (its stream-info probe decodes the first pictures before,
    in a context whose address the decode's can reuse), and a mismatch still takes a second reading, said so when
    it passes (none did in the runs since).
  - **Tests:** `tests/h264_dec.tcyr` gains the marking and the lists through the store directly, every answer
    worked from its clause: the sliding window (and FrameNumWrap deciding across a frame_num wrap), each mmco
    (8.2.4.2.1's own example list built with them), an IDR picture's long-term flag, every modification form
    (8-34 - 8-38: wraps, a picture put twice, old copies dropped, short- and long-term), every `H264_ERR_BAD_REF`,
    the gaps (not allowed: a failure; allowed: inferred frames never output, their POCs under types 1 and 2 across
    a wrap, PrevRefFrameNum from the last one), `no_output_of_prior_pics_flag` (what C.4's timing has not output is
    dropped), and C.4's buffer (a reference picture holding its buffer after output, direct output, equal POCs).
    0.9.0's bumping tests were re-derived from C.4. 41 mutants: 31 killed at first, 8 more by witnesses written for
    them, 2 equivalent on every conforming stream (FrameNumWrap at the current frame_num; the inferred frames'
    previous-picture update, which no single gap can tell apart). Two canaries (a marking bug in drishti; the same
    bug in drishti and the port) turn the refs section red.
  - **The gate on the bite:** `make conformance-h264` 657 matched / 0 / 0 in 9 minutes (trace 103, fftrace 205, the
    new refs 129, decode 206, gen 14): the refs section holds 17,718 marking states and 13,691 P-slice lists of 129
    progressive vectors to the port (586 "non-existing" frames in 3 of them) and, through it, to ffmpeg; the decode
    expectations are unchanged (C.4 moves when a picture leaves, not the order). make test 68 suites, 44,226
    assertions; fuzz 7,442; build / lint / fmt-check / vet / version-check / dist-check / dup-check exit 0; dist
    regenerated; every program builds.

- **Bite 1, the macroblock layer of P slices, held symbol by symbol to JM.**
  - **`src/h264_mb.cyr`:** `slice_data()` (7.3.4) now reads P slices: `mb_skip_run` and the P_Skip macroblocks it
    covers (their QPY the predicted one, 7.4.5), including a slice that ends on a run; Table 7-13's types —
    P_L0_16x16, P_L0_L0_16x8, P_L0_L0_8x16, P_8x8 and P_8x8ref0 — with `mb_pred()` and `sub_mb_pred()` for list 0
    (7.3.5.1, 7.3.5.2; the four sub-macroblock types of Table 7-17); `ref_idx_l0` as te(v) (9.1.2: one inverted bit
    under two references, ue(v) above) held to `num_ref_idx_l0_active_minus1`; `mvd_l0` held to 7.4.5.1's range;
    Table 9-4's Inter column for `coded_block_pattern`; the Intra types inside a P slice (mb_type 5..30); and
    `constrained_intra_pred_flag` in 8.3.1.1 (an Inter neighbour makes the mode DC under it, and counts as not
    Intra_4x4 without it). The record keeps each 8x8 quarter's reference index and sub-macroblock type and each 4x4
    block's mvd (CABAC's contexts will read them in 0.9.2); motion vectors come with bite 3.
    `h264_slice_data_i` is now `h264_slice_data` (it takes the slice's PPS).
  - **The decoder** parses an in-scope P slice whole, then refuses it `not-yet`: its pictures need reference
    pictures (bites 2 and 3), so a malformed P slice now FAILS. A parse-only slice gets no frame to write into.
  - **The gate:** the trace section's JM comparison now covers P slices: `mb_skip_run`, `sub_mb_type`, `ref_idx`,
    `mvd`, and the Inter `coded_block_pattern` column.
  - **Tests:** `tests/h264_mb.tcyr` (P slices: a picture skipped whole and in two slices; every P type with each
    partition's mvd on its blocks; te(v) both ways and the PPS's default count; the QP through a skipped
    macroblock; Intra types in a P slice; `constrained_intra_pred_flag` with an Inter neighbour above and to the
    left; every refusal and every cut); `tests/h264_dec.tcyr` (a P picture parsed then refused, malformed P data
    failing, a P slice after an I slice of the same picture); the fuzz oracle checks the P records too. 40 mutants,
    all killed — one only after its witness was rebuilt (a refusal stream that failed later anyway could not show
    where it failed); two canaries (a decoder reading the Inter CBP through the Intra column, a gate without the
    Inter column) turn the trace section red.
  - **The gate on the bite:** `make conformance-h264` 528 matched / 0 / 0 in 9 minutes: the trace section holds
    5,365,648 slice-data elements in 1,455 slices of 37 vectors to JM's decoder traces (bite 2 of 0.9.0: 2,034,765 in
    204), and the fftrace section parses 9,215 in-scope slices' data whole (was 587); the decode expectations are
    unchanged (a P slice is still refused `not-yet`, now after its parse). make test 68 suites, 44,131 assertions;
    fuzz 7,442; build / lint / fmt-check / vet / version-check / dist-check / dup-check exit 0; dist regenerated;
    every program builds.

## [0.9.0] - 2026-12-15

**H.264: first pictures, on a gate that cannot lie.** The H.264 arc (0.9.x) begins at the scope the user set on
2026-12-15, **openh264 parity**: drishti decodes progressive, 8-bit, 4:2:0 streams of the Constrained Baseline, Main
and High profiles, and refuses everything else on purpose, with a reason (interlaced coding, other bit depths and
chroma formats, lossless, FMO, ASO, redundant slices, SP / SI slices, data partitioning); encode will be Constrained
Baseline. The user's budget for the arc: about a dozen batches, two dozen at most. The plan is
`docs/development/roadmap.md` § 0.9.x. **0.9.0's outcome holds:** every CAVLC intra picture in scope decodes
bit-exact to JM: 9 JVT conformance vectors every frame, 45 more their leading intra pictures, and 14 x264 / openh264
encodes where ffmpeg and openh264 agree; every in-scope stream drishti cannot finish yet is refused `not-yet` at the
first slice that needs P / B slices, CABAC, the 8x8 transform or a scaling matrix. Bites, newest first:

- **Bite 5, the cut: three independent reviews, their findings repaired, the version.**
  - **The review:** three reviewers, each in a git worktree of its own at 6a27ada, given the code and the spec but not
    the author's conclusions — parsing and hostile input; reconstruction and deblocking; pictures, output and the
    gate's honesty — each told to invent mutants of its own: the parsing review built 146 and fuzzed about 71,000
    mutated streams, the reconstruction review built 33 and re-encoded or hand-built streams it checked against
    ffmpeg and openh264, the third re-timed real encodes and rewrote their POCs. No formula or table is wrong in both
    the code and its reference port, and no parse path crashes, overruns or hangs. They found:
  - **A heap overrun (repaired):** the deblocking tables' fill wrote its last group of eight 32 bytes past the 2,080-
    byte table (into the scratch allocated next to it, so harmlessly so far); the reconstruction's QPC fill spilled two
    zeros into the next table, overwritten after. Both now write inside their tables (`dr_fill4`, new in the core), and
    a test fills each into a buffer with a guard zone after it.
  - **A picture out of its place (repaired):** bite 4's rule for the flush after a stop released every waiting picture
    shown before the picture the decode stopped at, but a picture the decode never reached can come before one of
    them (the reviewer re-timed an x264 encode: ffmpeg outputs POC 0, 4, 8, 12; drishti released 0 and 8). The public
    `h264_decoder_flush` now releases only what is PROVEN in place: the smallest waiting picture while the waiting
    pictures and the stop picture outnumber `max_num_reorder_frames` (E.2.1: no picture is preceded in decoding order
    and followed in output order by more). The best-effort release stays for the conformance driver alone
    (`h264_dec_flush(d, 0)`), whose every released picture the gate compares with JM's frame at its place.
  - **The gate passed a crash (repaired):** a refusal case was MATCHED even when the driver segfaulted after printing
    its REFUSED line (152 of the 206 decode cases are refusals). Every decode and gen case now needs the driver's
    SUMMARY line and the exit code its outcome means; a canary (a crash injected into the flush) now fails all four
    refusal cases it reaches. A `prefix N` past the reference's frame count is unjudgeable; four filter-on generated
    cases now guard that their filter is on.
  - **A decompression bomb (repaired):** a 32-byte SPS of 1024 x 1024 macroblocks made the decoder take 910 MB. No
    level admits a frame over MaxFS = 139,264 macroblocks (Table A-1, levels 6 to 6.2): the SPS parser now refuses one
    as `DR_ERR_OVERSIZE`, pinned at 1024 x 136 (parses) and 1024 x 137 (refused), frame and field.
  - **E.2.1's inferences (added):** without bitstream_restriction, `max_dec_frame_buffering` and
    `max_num_reorder_frames` are inferred 0 for the intra profiles (44, 86, 100, 110, 122, 244 with
    constraint_set3_flag), else MaxDpbFrames; the store used MaxDpbFrames for both.
  - **Test gaps closed:** 35 mutants built from the three reviews' findings (their surviving mutants, and the
    repairs' own guards), 34 now killed by new witnesses, among them: `second_chroma_qp_index_offset` reaching Cr (through the filter, with flat I_PCM macroblocks, and through
    the reconstruction, with a hand-coded chroma DC level whose expected samples are worked from the spec beside the
    test); mbAddrD's and mbAddrA's availability through slices (Diagonal_Down_Right, Intra_16x16 and chroma Plane, and
    Horizontal, refused across a slice boundary and decoded within one); the whole-macroblock answers run in slice 0
    and in slice 1, four of them forcing block 5's top right through mbAddrC; a non-square picture for mbAddrC /
    mbAddrD; mmco 5's reset of prevPicOrderCntMsb; draining lazily across an IDR picture; `delta_pic_order_cnt[ 1 ]`;
    an IDR picture after a later Msb; crop top apart from left; frames bumped but not taken kept from the pool; a new
    dpb size at a non-IDR picture; a first picture that is not IDR; level 1.2; the SPS half of the scaling-matrix
    refusal; each half of the bit-depth refusal; a field slice's 33 references refused (a weight table holds 32);
    `nal_ref_idc` going from 0 to non-zero starting a picture; malformed data under a not-yet slice failing; the
    deblocking offsets and `dr_br_peek_bits`' width at both bounds. The 35th is equivalent: the QPC spill
    re-introduced lands where the next fill overwrites it.
  - **Corrections to the bites below:** bite 2 says the decoder parses "an in-scope I slice's data in full" before a
    refusal: only one under CAVLC with the 4x4 transform (CABAC and the 8x8 transform are refused at the header). Bite
    3 says the store's dpb size is "A.3.1 item h"'s and that C.4 "may release a picture EARLIER": the size is
    `max_dec_frame_buffering`, and a picture may leave earlier or later than under C.4 (whose DPB is MaxDpbFrames
    big and counts reference frames), the order the same. Bite 4's stop rule is replaced as above. And
    `src/h264_trace.cyr` no longer says its readers are the only way the parsers read: a few reads go to the core
    reader and report themselves.
  - **Left for 0.9.3, the hardening batch (roadmap.md § 0.9.x):** the decoder's memory bound (every NAL unit's RBSP
    copy and records live as long as the decoder: about a stream's own size over a long stream; now documented in
    `src/h264_dec.cyr`), and the parse range checks the review found pinned at one end or none, none reaching memory:
    `log2_max_pic_order_cnt_lsb_minus4`, `colour_plane_id`, `delta_scale`, `pic_init_qs_minus26`,
    `long_term_frame_idx`, the weights, `slice_group_change_cycle`, the PPS's `seq_parameter_set_id`, the CAVLC level
    range, a codeword ending exactly at the buffer's end, and the start-code and empty-NAL contracts of the scan.
  - **The version:** 0.8.12 -> 0.9.0 (`VERSION`, `drishti_version()` 9000, README, state, dist).
  - **The gate on the cut:** `make conformance-h264` 528 matched / 0 / 0 in 9 minutes (decode 206, fftrace 205, gen
    14, trace 103); `make conformance` (AV1, run because bite 2 changed the shared bit reader) 9311 matched / 0
    known-gap / 0 regressed / 0 skipped in 45 minutes; make test 68 suites, 44,052 assertions; fuzz 7,442 (0 oracle
    failures); bench / build / lint / fmt-check / vet / version-check / dist-check / dup-check exit 0; dist stamped
    0.9.0; every program builds. The first pass failed lint on three lines of this bite (two over 120 columns, one
    untracked "not yet"), fixed, then dist regenerated and the light gates run again.

- **Bite 4, the deblocking filter: every CAVLC intra picture in scope decodes bit-exact to JM.**
  - **`src/h264_deblock.cyr`** (new): the deblocking filter of a picture of intra macroblocks (8.7), run once the
    picture is whole: macroblocks in address order, the luma edges 0 / 4 / 8 / 12 vertical then horizontal, Cb and
    Cr edges 0 / 4; `disable_deblocking_filter_idc` 1 (nothing of the macroblock) and 2 (no edge shared with another
    slice); the eight samples across an edge (8.7.1); bS 4 on a macroblock edge and 3 inside (8.7.2.1 for intra
    macroblocks; a chroma edge takes its luma edge's); qPav, FilterOffsetA / B of q0's slice, I_PCM's QP 0 and
    chroma's QPC (8.7.2, 8.7.2.2); Tables 8-16 / 8-17; the filters of 8.7.2.3 (bS < 4) and 8.7.2.4 (bS 4). Each
    macroblock record keeps its slice's idc and offsets. The decoder no longer refuses a slice with the filter on.
  - **Output after a stop:** a decode that stops (a refusal, a failure) now releases only the waiting pictures that
    precede, in output order, the picture it stopped at (`h264_dpb_flush_stopped`): all at an IDR picture or an mmco
    5, none at an IDR picture with `no_output_of_prior_pics_flag` or where the stop's picture is unknown or
    field-coded. The gate found why: CVWP2_TOSHIBA_E and CVWP3_TOSHIBA_E code two pictures after their IDR picture
    that are SHOWN before it (POC -4 and -2); flushing everything released the IDR picture as frame 0, bit-exact
    but out of its place.
  - **The reference port** `scripts/refs/h264_deblock_ref.py` (new): 8.7 spec-literal for intra pictures, Tables
    8-16 / 8-17 read from the rendered page (images, lost from the PDF's text layer); 357 known answers: 320 sets of
    samples across an edge, the tables entry by entry, and 32 whole pictures (slices with idc 0 / 1 / 2 and their own
    offsets, I_PCM, eight with a slice starting mid-row at idc 2).
  - **The gate:** BA1_Sony_D, BAMQ1_JVC_C, BASQP1_Sony_C and SVA_BA1_B now decode every frame bit-exact to JM, and
    38 more vectors their leading intra pictures (CI1_FT_B two; alphaconformanceG's combined stream judged against
    its foreground YUV, of which ffmpeg's decode of it is a byte prefix). Every in-scope vector still refused before
    a picture needs CABAC (0.9.2) or the 8x8 transform (0.9.3), or shows inter pictures first (CVWP2 / CVWP3): 0.9.0's
    outcome holds on the corpus. The seven generated cases with the filter on (default, QP 45, offsets -3:2, four
    slices, cropping, odd size, openh264) decode, all matching ffmpeg and openh264.
  - **Tests:** `tests/h264_deblock.tcyr` (new; the port's 357 answers, the tables by absolute index, OOM);
    `tests/h264_dec.tcyr` gains a second real x264 stream with the filter ON (ffmpeg's decode without the filter
    differs in 790 of its 2,880 samples, and openh264's matches ffmpeg's), the stop rule's cases (a leading picture,
    a stop inside a picture, at an IDR picture with and without `no_output_of_prior_pics_flag`, at an mmco 5, at no
    picture, at a field-coded picture), FilterOffsetA / B doubled into the record, and the OOM sweep over both
    streams; `tests/families.fcyr`'s reach re-based (the deblocked seed decodes: 276 pictures out). 45 mutants: 44
    killed, and one exposed a branch no stream can reach (a stop inside an mmco 5 picture, whose start already
    released everything), removed; the first run's seven other survivors each earned a witness.
  - **The gate on the bite:** `make conformance-h264` 528 matched / 0 / 0 in 9.5 minutes (decode 206, fftrace 205,
    gen 14, trace 103); make test 68 suites, 43,978 assertions; fuzz 7,442 (276 pictures out of 55,200 mutated
    inputs, 0 oracle failures); build / lint / fmt-check / vet / version-check / dist-check / dup-check exit 0; dist
    regenerated; every program builds.

- **Bite 3, first pixels: intra reconstruction, picture order and cropped output, bit-exact to JM.**
  - **`src/h264_recon.cyr`** (new): one I macroblock reconstructed as the parse leaves it — Intra_4x4 block by
    block (8.3.1.2: the 13 neighbours, the substitution of p[ 3, -1 ], the nine modes), Intra_16x16 (8.3.3), chroma
    at ChromaArrayType 1 (8.3.4, DC's per-block rules among them), I_PCM (8.3.5); the inverse zig-zag (8.5.6), QPC
    (Table 8-15), LevelScale4x4 at flat weights (8.5.9), the Intra_16x16 luma DC and 2x2 chroma DC transforms
    (8.5.10, 8.5.11), the residual scaling with the DC bypass and the 4x4 inverse transform (8.5.12), Clip1 and the
    picture construction (8.5.14). A mode used without the samples its clause says it "shall be used only when"
    available is a non-conforming stream: `H264_ERR_BAD_MB`, and the macroblock is left undecoded.
  - **`src/h264_dpb.cyr`** (new): picture order count of all three types (8.2.1) with mmco 5's subtraction and its
    effect on the next picture's prev values; the pictures waiting for output, released in C.4's ORDER (C.4.5.3's
    bumping by the dpb size of A.3.1 item h: max_dec_frame_buffering, else MaxDpbFrames from Table A-1, level 1b
    included; everything at an IDR picture or an mmco 5, and at a size change, which C.4.4's NOTE 3 asks a decoder
    to output rather than drop, as JM does); each picture handed out as a CROPPED DrFrame view (7.4.2.1.1), its
    frame from the store's DrFramePool. Until 0.9.1 counts the reference frames C.4 counts, a picture may leave
    later than C.4 would let it; the order is the same.
  - **The decoder** (`src/h264_dec.cyr`) DECODES an in-scope CAVLC I slice with the 4x4 transform, flat scaling and
    the deblocking filter off (`disable_deblocking_filter_idc` 1); `h264_decoder_output` hands out the pictures in
    output order (with `h264_decoder_output_poc`), `h264_decoder_flush` ends the stream, and after a refusal or a
    failure still releases what was decoded whole before it. Picture assembly: a new picture finishes the last,
    which must be whole (`H264_ERR_MISSING_MB`, new, 36); arbitrary slice order is refused (`aso`, a scope reason
    since bite 1, now detected); a gap in frame_num, an IDR picture with `no_output_of_prior_pics_flag` while
    pictures wait, the deblocking filter on, and a scaling matrix are refused `not-yet` (0.9.1, bite 4, 0.9.3).
  - **The reference port** `scripts/refs/h264_intra_ref.py` (new): every piece above, spec-literal, the formulas the
    PDF's text layer loses (they are images) read from the rendered pages; the availability of each 4x4 block's
    neighbours derived from 6.4.3 and 6.4.12 for every set of available neighbouring macroblocks; and 32 WHOLE
    macroblocks (every position on a 2 x 2 picture, both kinds, DC-only blocks, chroma DC alone, clipping, Cb and
    Cr offsets apart) reconstructed from an LCG-filled picture. 1,024 known answers in all.
  - **The gate:** 12 JVT vectors move: NL1_Sony_D, NLMQ1_JVC_C, SVA_NL1_B, CVPCMNL1_SVA_C and CVPCMNL2_SVA_C (1280
    x 720, I_PCM) now decode EVERY frame bit-exact to JM (`all`); AUD_MW_E, NL2_Sony_H, NL3_SVA_E, NLMQ2_JVC_C,
    SVA_CL1_E, SVA_NL2_E and SP1_BT_A their leading intra picture (`prefix 1`). POC types 0, 1 and 2 are among them.
    `x264-intra-nodeblock` and `x264-intra-qp10` decode, and five generated cases are new, every one matching ffmpeg
    and openh264: cropping (200 x 120; 34 x 18), four slices a picture (the neighbours a slice boundary takes away),
    QP 45, and openh264's own encoder with its filter off. The conformance driver writes every output picture.
  - **Tests:** `tests/h264_recon.tcyr` (new; the port's 1,024 answers, the tables by absolute index, mbAddrC /
    mbAddrD); `tests/h264_dec.tcyr` (new; picture order count of every type, each answer worked by hand beside it,
    the half-cycle boundaries both ways; the dpb size where Table A-1's levels and the picture size make it differ; the bumping order; the cropped
    view; output order through an IDR picture and an mmco 5; every refusal and error of picture assembly; a picture
    left whole when the next is only parsed; I_PCM pictures, whose samples are known by construction; a real x264
    stream, every sample against ffmpeg's decode, which openh264's matched; every allocation of a decode failing as
    `DR_ERR_OOM`); `tests/h264_hdr.tcyr`'s in-scope slices now decode, the stream test checking its picture (every
    sample 128, by construction); `tests/families.fcyr` flushes every run and checks each picture out, with a seed
    that decodes. 93 mutants: 91 killed, 2 equivalent (Table 8-15 maps qPI 50 and 51 alike; block 4's top right
    never has xO + 4 = 15); the first run's 15 survivors each earned a witness: the whole-macroblock answers, the
    level 1b and level 3 sizes, a reference-only prev, frames kept while waiting, and four decoder paths.
  - **The gate on the bite:** `make conformance-h264` 528 matched / 0 / 0 in 8.7 minutes (decode 206, fftrace 205,
    gen 14, trace 103); make test 67 suites, 43,924 assertions; fuzz 7,441 (136 pictures out of 55,200 mutated
    inputs, 0 oracle failures); build / lint / fmt-check / vet / version-check / dist-check / dup-check exit 0; dist
    regenerated; every program builds.

- **Bite 2, the macroblock layer of I slices and CAVLC, held symbol by symbol to JM.**
  - **`src/h264_cavlc.cyr`** (new): `residual_block_cavlc()` (7.3.5.3.2 with 9.2: coeff_token, the level escapes,
    total_zeros, run_before) and the me(v) `coded_block_pattern` map (9.1.2). Its tables are GENERATED:
    `scripts/refs/h264_cavlc_ref.py` (new) reads Tables 9-4(a), 9-5, 9-7 to 9-10 and 7-11 out of the spec's own text,
    checks them (each (TrailingOnes, TotalCoeff) pair once per column, prefix-free, the value ranges exact, Table
    9-4 a permutation both ways) and `--emit` prints the fill. Refusals: a codeword in no table (`DR_ERR_BAD_VLC`),
    and as the new `H264_ERR_BAD_MB` (35) TotalCoeff past maxNumCoeff, total_zeros or run_before past the block,
    level_prefix past 31, a level outside the 8-bit range.
  - **`src/h264_mb.cyr`** (new): `slice_data()` (7.3.4) for CAVLC I slices, `macroblock_layer()` (7.3.5) for I_NxN
    with 4x4 transforms, the 24 Intra_16x16 types and I_PCM, with the neighbours (6.4.11.4, 6.4.11.5, 6.4.12), nC
    (9.2.1), Intra4x4PredMode (8.3.1.1) and the QP (7-37). A macroblock counts as decoded only once it parsed
    whole. `h264_sh_new_picture` (7.4.1.2.4) finds each picture's first slice. The decoder parses an in-scope I
    slice's data in full before it refuses it `not-yet`, so a malformed one now FAILS instead.
  - **`dr_br_peek_bits`** (core): the next n bits without moving, zeros past the end; `dr_br_read_bits` reads
    through it (same values, same errors; every suite unchanged).
  - **The gate:** the trace section now holds every slice-data element of each slice drishti parses to JM's
    DECODER traces, with its bit position — 2,034,765 elements in 204 CAVLC I slices of 10 vectors. Three ways
    JM builds print differently were found and documented: some print `coded_block_pattern`'s codeNum, others its
    value (both sides compare the codeNum); some print a trailing one's sign, others its flag (the codeword bit
    decides); and JM prints a block's first non-trailing-one level BEFORE 9.2.2's step 7 (`levelCode + 2`), which
    its decoder applies afterwards. The fftrace section now fails on any unit drishti cannot parse: all 587
    in-scope CAVLC I slices of 56 vectors (I_PCM, multi-slice pictures, five encoders) parse whole. A case whose
    judging raises is now REGRESSED with the exception, not a crashed run.
  - **Tests:** `tests/h264_cavlc.tcyr` (new; 434 known answers from the port, the tables' layout by absolute
    index); `tests/h264_mb.tcyr` (new; the geometry, neighbours, nC, prediction modes, I_PCM as a neighbour —
    nN 16, mode DC — which no JM trace in the corpus holds, a 15-coefficient AC block the port found, every
    refusal); `dr_br_peek_bits` in `tests/bits.tcyr`; `tests/families.fcyr` mutates a whole one-picture x264
    stream through the macroblock layer, with a new oracle on every parsed macroblock record (it found failed
    macroblocks left marked decoded, now fixed). 84 mutants: 74 killed by the unit suites, 9 equivalent, 1
    redundant clause removed; the corpus gate alone kills 11 of the parse-logic ones.
  - **The gate on the bite:** `make conformance-h264` 523 matched / 0 / 0 in 8.5 minutes (trace 103 vectors with
    2,034,765 slice-data elements, fftrace 205, decode 206, gen 9); make test 65 suites, 43,725 assertions; fuzz
    7,440; build / lint / fmt-check / vet / version-check / dist-check / dup-check exit 0; dist regenerated; every
    program builds.

- **Bite 1, the gate first, and the header layer held to three readings that are not drishti's.**
  - **`make conformance-h264`** (`scripts/conformance-h264.py`, new): the JVT conformance suite of ITU-T H.264.1
    (the AVCv1 and FRExt folders, every zip pinned by sha256 in `tests/h264/jvt.tsv`, and checked against the CRC32
    the H.264.1 (2010) readme lists when the manifest was made) in four sections. `trace`: every SPS, PPS and slice
    header element drishti reads, against the syntax trace the vector ships (five formats: JM's decoder and encoder
    traces, and SVA's, Toshiba's and VTC's own, each with its old element names; values decoded from the printed
    codeword where a trace prints one). `fftrace`: the same against ffmpeg's own header trace (`trace_headers`),
    for every vector. `decode`: drishti's decoder against the JM reference YUV in the zip, held to a per-vector
    expectation that is a RATCHET (`all`, `prefix N REASON`, `refuse REASON`): a case that does better than its
    line fails too, so the manifest cannot go stale. `gen`: x264 and openh264 all-intra encodes (sizes, QPs,
    slices, deblocking settings, cropping), judged only where ffmpeg and openh264 decode them alike, each case's
    headers checked against ffmpeg's trace and its property (four slices, cropping, deblocking off) proved on
    ffmpeg's reading. A case that did not run is not a pass: exit 0 / 1 / 2 as `make conformance`. Canary-tested:
    a misread `slice_qp_delta`, a wrong expectation, an expectation the decoder beats, a wrong sha256 and an
    unreachable vector each turn it red (or exit 2).
  - **`scripts/h264-jvt-manifest.py`** (new) builds the manifest: members, sizes, the CRC32 check, the scope of each
    vector from sources drishti had no hand in (ffmpeg's header trace, a raw NAL-type scan, the vector's readme),
    the expectation seeded from a decode run, and every disagreement printed for review. Reviewed decisions live in
    the script, each with its reason.
  - **The parameter sets in full** (`src/h264_ps.cyr`): `pic_order_cnt_type` 1 with its cycle, VUI with HRD (Annex
    E), the scaling lists kept as coded, the PPS slice group map syntax (types 0-6) and the High tail by
    `more_rbsp_data()`. The parsers are now FAITHFUL, not scoped: `DR_ERR_UNSUPPORTED` is no longer theirs; what
    drishti decodes is decided when a slice activates its parameter sets. `h264_pps_parse` takes the SPS it names.
  - **`src/h264_trace.cyr`** (new): the syntax trace, the parsers' only readers; one "position name value" line per
    element, comparable with JM's.
  - **`src/h264_slice.cyr`** (new): the parameter-set store (7.4.1.2.1) and `slice_header()` (7.3.3) in full, with
    list modification, the weight table (and its inferred weights) and reference marking, every 7.4.3 range.
    `H264_ERR_BAD_SLICE` = 33, `H264_ERR_MISSING_PS` = 34.
  - **`src/h264_dec.cyr`** (new): the streaming decoder, `h264_decoder_new` / `_push` / `_push_annexb`, refusing
    out-of-scope streams with a reason (`h264_decoder_refusal`) and, until slice data is built, every in-scope
    slice as `not-yet`. Auxiliary pictures, SEI and the MVC / SVC extension units are ignored.
  - **Errors in the corpus's traces**, each checked against the stream's own bytes and recorded in the harness: a
    Toshiba trace's constraint flag, an SVA trace's `direct_8x8_inference_flag`, SVA's `num_ref_idx` values one
    low, JM's swapped `log2_max_mv_length` labels, an encoder trace that logs one picture twice.
  - Tests: `tests/h264_hdr.tcyr` (new, 413 assertions: every branch and every range of the new syntax, the store,
    the decoder's refusals, the trace, an OOM sweep); `tests/families.fcyr` drives mutated SPS + PPS + slice streams
    through the decoder (1,326 slice headers reached a scope check). 87 mutants of the new code: 84 killed, 2
    equivalent (unreachable), 1 dead check removed.
  - **The gate on the bite:** `make conformance-h264` 523 matched / 0 regressed / 0 skipped in 5.5 minutes: the
    manifest's 206 streams (204 zips, the alpha zip's three streams) — `trace` 103 vectors, 270,733 header elements
    equal to the vectors' own traces; `fftrace` 205, 490,620 equal to ffmpeg's (FM2_SVA_C is FMO, which ffmpeg cannot
    read); `decode` 206, the 105 in scope refused `not-yet` at their first slice, the 101 out of scope refused for
    their reason (77 interlaced, 20 chroma format, 2 bit depth, 2 FMO); `gen` 9. No vector in the corpus uses data
    partitioning, redundant slices or ASO, so those three refusals are held by the unit suite alone. make test 63
    suites, 43,529 assertions; fuzz 7,440; build / lint / fmt-check / vet / version-check / dist-check / dup-check
    exit 0; dist regenerated; every program builds.

## [0.8.12] - 2026-12-13

**The P(-1) pass: the closed AV1 line audited, hardened, refactored and optimized.** One release past AV1's dozen
(0.8.0–0.8.11), by the user's decision: the first-party standard's hardening pass, run once over the closed line
before the H.264 arc. The report is [`docs/audit/2026-12-12-audit.md`](docs/audit/2026-12-12-audit.md). Every valid
stream decodes to the same frames as at 0.8.11, and every encode codes the same bytes. Eight bites, listed below
newest first:
- **The audit:** seven auditors, each in a worktree of its own, then two verifiers that tried to refute every finding.
  88 findings, all confirmed (1 critical, 5 high, 20 medium, 62 low); 85 fixed, each code repair with a test that
  failed on the unrepaired code first (comment and documentation findings corrected in place). The critical was in
  the encoder's API: a picture whose samples exceed its bit depth wrote past the palette search's histogram, into the
  encoder's arena. No hostile stream was found that corrupts the decoder's memory; what streams could do was make it
  decode what libaom and dav1d refuse, grow its memory, or waste work on a tile already certain to fail.
- **Hardening (bites 2–4):** the decoder's memory bound made true (ADR 0002 amended); the decoder refuses what libaom
  and dav1d both refuse and nothing else; the encoder keeps its contract; the H.264, H.265, VP8 and VP9 parsers'
  floor hardened and fuzzed (`tests/families.fcyr`).
- **Gates and refactor (bites 5–6):** gates that passed what they should fail now fail it; CI runs the smoke binary,
  the dist check, version-check and fuzz; the slow suites batched inside CI's 300 s; one definition of each shared
  table fill, enum member and limit, and `scripts/dup-check.sh` fails on a function or enum member defined twice.
- **Optimization (bites 1 and 7):** decode retires 5.02 to 6.42 times fewer instructions than 0.8.11 on the natural
  streams, encode 1.97 to 2.41 times fewer, every rewrite exact. On one thread drishti now decodes at 36 to 40 times
  dav1d's CPU time (240 to 302 at 0.8.11); `docs/benchmarks.md` is re-measured. Two instruments:
  `scripts/profile.py` and `scripts/icount.py`.
- **A fresh review (bite 8):** two reviewers who read the whole change with none of the audit's conclusions found 9
  more, all confirmed and all repaired. Two were regressions of the audit's own repairs (bite 3's sequence-change rule
  refused streams libaom and dav1d both decode), and a third was the gate that let them through. A check of the cut's
  documentation against the code found a tenth in one of those repairs (the old sequence's frames still showable),
  repaired too.

**Open for the user** (the report has each): PARSE-12, `av1_decode_stream` building a whole decoder per call (bounding
it changes what callers may keep); PARSE-1's optional part, a temporal delimiter forgetting a pending frame header
(it would refuse streams libaom and dav1d decode); ENC-4's option (a), one process-wide encoder for the one-shot
calls.

**Gates at the cut** (every gate re-run on the final tree, each exit 0):
- `make test`: 62 suites, **43,116** assertions (+2,470 since 0.8.11's 61 suites and 40,646: the repairs' regression
  tests and bite 4's new `tests/av1_refuse.tcyr`), in 268 s.
- `make fuzz`: **7,439** assertions over six harnesses (+5: bite 2's `tests/families.fcyr`), in 27 s.
- bench, `vet`, `lint` (all 133 targets, each of which must parse), `fmt-check`, `version-check`, `make dist-check`
  and `make dup-check`; `dist/drishti.cyr` regenerated, stamped 0.8.12; all seven programs build.
- The decode check: the 242 published vectors, 49 more streams and the three natural streams decode to their
  reference md5s on every frame.
- `make conformance` on the final code: **9311 matched / 0 known-gap / 0 regressed / 0 skipped**, in 50 minutes 16
  cases at a time (126 at 0.8.11). The header-rewrite census reaches every branch but the three the unit suite holds.
  The acceptance is 0.8.11's to the hundredth (+3.77% and −7.25% against `aomenc --good`): 0.8.12 codes the same
  bytes.
- `make bench-codecs`: every measurement made and every check held (`docs/benchmarks.md`). It ran before REV-DEC-5's
  repair, which runs only on a changed sequence header (none of its streams has one), and before comment-only edits.
- The gates took four passes. The first failed `fmt-check` (`src/av1_enc.cyr`'s formatting; the fix is whitespace
  only) and `make test` (`tests/av1_decode.tcyr` still expected bite 3's `AV1_ERR_BAD_SEQ`). The second failed `make
  test` again (`tests/av1_enc_rc.tcyr` pinned the partial clip REV-ENC-4 removed, a suite the first pass never
  reached) and `lint` (a comment of `tests/av1_dpb.tcyr` rewrapped past 120 characters). The third was clean; then
  the documentation check found REV-DEC-5, and after its repair `make conformance` and every gate ran again, the
  fourth pass, above.

Not pushed and not tagged: the user tags the release.

### Fixed — 0.8.12 bite 8: the fresh review's repairs

Two reviewers read the whole change (0.8.11 to bite 7) with none of the audit's conclusions, each followed by a
refuting verifier: 9 findings, all confirmed, 5 medium and 4 low (4 about the decoder and its gate: 3 medium, 1 low;
5 about the encoder's API, the tools, the tests and the docs: 2 medium, 3 low), each repaired here with its test or
canary. A read-only check of the cut's documentation against the code found a tenth, in one of those repairs. The
review's IDs carry a REV- prefix: the audit's own ENC-1 to ENC-5 are other findings.
- **A hidden key frame after a changed sequence header was refused** (REV-DEC-1, a regression of bite 3): libaom
  checks only that the new sequence's first frame is a key frame, and dav1d decodes whatever follows; libaom's own
  invalid-oss-fuzz-10117 unit 2 is exactly that. The new sequence may now start at a key frame, shown or hidden, or
  at an intra-only frame (dav1d decodes it; libaom refuses it, and drishti decodes as dav1d does); an inter or switch
  frame, or `show_existing_frame`, cannot. The change forgets every reference slot, its record and its frame
  (libaom's `reset_frame_buffers`, dav1d's unref): a later inter or switch frame naming a slot no frame of the new
  sequence filled is refused by the reference check, and `show_existing_frame` of such a slot finds it empty
  (`DR_ERR_BAD_HEADER`).
- **The change kept the old sequence's frames** (REV-DEC-5, found at the cut in REV-DEC-1's repair): it forgot the
  slots' records, but their frames stayed in the DPB. After a hidden key frame refilling one slot, `show_existing_frame`
  of another showed the old sequence's picture, where libaom ("Buffer does not contain a decoded frame") and dav1d
  refuse. The change empties the DPB too; the test failed four ways on the unrepaired code. (The repair before it,
  bite 3's, needed a shown key frame, which refills all eight slots, so it could not reach this.)
- **A changed sequence header under a frame still waiting for its tile groups latched `AV1_ERR_BAD_SEQ`** (REV-DEC-3,
  a regression of bite 3) and with it every later unit, where libaom and dav1d recover at the new sequence's key
  frame (a frame's tile groups lost, then a splice). The waiting frame is dropped now, as dav1d drops it; a tile group
  of it that arrives later has no frame header (`DR_ERR_BAD_HEADER`, which both refuse).
- **The invalid-stream gate could not see a false refusal** (REV-DEC-2): it compared shown frames only, and a refused
  unit and a unit that decodes without showing a frame both show nothing, which is how REV-DEC-1 passed bite 7's gate.
  Up to libaom's first failing unit, drishti refusing a unit libaom decodes (`.res` 0) is now REGRESSED. Canaried:
  with bite 3's rule restored, invalid-oss-fuzz-10117 unit 2 is REGRESSED; with the repair, all 23 streams match.
- A large-scale tile list still left 128 bytes per entry in the frame's arena (REV-DEC-4): the window reset's offset
  table was a `dr_alloc` a call, outside each entry's released scope. It is a function-local table.
- **`scripts/dup-check.sh` never saw a member written on its enum's header line** (REV-ENC-1): five one-line enums
  went unchecked, and a duplicate of one passed while the build silently took the last value. Enums are parsed by
  brace now; canaried with a one-line duplicate and with 0.8.11's five.
- **`make lint` passed a file that does not parse** (REV-ENC-2): it read lint's output, not its exit status, and
  `cyrius fmt --check` exits 0 on such a file. It fails on lint's exit status now; canaried both ways.
- The one-shot calls' documented memory was 0.8.11's (REV-ENC-3): about 1.7 MB at 16x16 and 3.2 MB at 352x288 now,
  and `tests/av1_enc.tcyr` pins the 16x16 figure.
- `av1_encoder_encode_ivf` checks every picture of a clip before coding any (REV-ENC-4): a picture refused after the
  first used to end the call with the pictures before it coded and referenced but never returned.
  `tests/av1_enc_rc.tcyr` had pinned that partial clip (its first picture coded, the controller counting down); it
  pins the whole-clip refusal now, and the next clip coded byte for byte as by a fresh encoder (with the check
  removed, three of its assertions fail).
- The inter suite's group child and sweep children have an alarm (REV-ENC-5), so a hang names its part; canaried
  with a planted hang.

### Changed — 0.8.12 bite 7: the second optimization round; decode five to six times faster than 0.8.11

Three optimization engineers, each owning disjoint files in a worktree of its own, profiled (`scripts/profile.py`),
rewrote what paid, and measured instructions retired (exact from run to run on a loaded machine), keeping an item
only above about 1% of decode or encode; seven items were measured not worth it and reverted (Smooth and Paeth, the
6- and 4-tap inner loops of the MC kernel, the bit reader, a CDEF constrain fast path, row-pointer grid writes and
the inter-intra SSE walk). Every change is exact: the 242 published vectors, 49 more streams, the three natural
streams against dav1d, five superres streams and an 8-tile stream with temporal motion vectors decode bit-exact, and
every encoder configuration measured codes the same bytes as 0.8.11.
- **Prediction** (P1): unscaled motion compensation through one kernel (`av1_mc_conv8`, the 8 taps in locals, Round2
  and Clip1 inline), the source window copied straight off the plane when it lies inside it (`av1_mc_gather`: the
  edge emulation is a plain copy there), write-backs and the compound blends on row pointers; the warp's filter row
  once an output and its dot products inline; scaled references (7.11.3.3) with an interior span off the row
  pointer; superres (7.16) with an interior span free of the per-tap clamps; filter intra's taps once a call; the intra
  driver's edges and prediction in persistent scratch; the directional predictor, its edge filter and upsampling, and
  CfL on row pointers; the wedge mask fill. Smooth and Paeth were measured and reverted.
- **Entropy and coefficients** (P2): the symbol decoder renormalises from a 64-bit window refilled a byte at a time
  (the zeros past a partition are exactly the spec's padding) with FloorLog2 from a table and the CDF update inline;
  the coefficient contexts (8.3.2) take their geometry once a block (`av1_coeff_base_ctx_blk`, `_br_ctx_blk`); the
  symbol encoder's pre-carry words are u16, regrown with a word copy (ENC-8); the bit writer writes up to a byte a
  step (CORE-15; a whole-byte payload went through it a bit at a time). The bit reader (PARSE-14) measured under
  0.01% once the symbol decoder stopped using it, and is unchanged.
- **Frame-level** (P3): the motion field (7.9) is built once a frame into the frame-decode context, not once a tile
  into a module global another decoder could overwrite between a frame's tiles (BLOCK-6); stdlib's byte-loop `memset`
  replaced by `dr_fill` on the per-block paths (PERF-8); the encoder's CDEF search computes each 8x8's skip,
  direction and variance once, not once a candidate strength (PERF-10, `av1_cdef_block` split into a direction half
  and a filter half, the decoder's path unchanged); CDEF's interior kernel with its six tap pairs written out and the
  clip applied only on the side that can bind, and edge blocks' inner rectangles through it; the direction search's
  partial sums two columns a step; the encoder's residual on row pointers.
- Mine: the deblocking edge tests the transform edge first (an edge inside a transform returns before its block
  state, strength and limits are looked up: PERF-6); the film grain output copied a row at a time (RECON-7); the
  duplicated small helpers merged (QUAL-15: `av1_itx_abs` and `av1_enc_lr_abs` into `av1_iabs`, `av1_imin` into
  `av1_min`, `av1_grain_round2` into `av1_round2`, `av1_pal_log2` into `dr_floor_log2`); `av1_mc_8tap` (no caller)
  deleted, and the spec-form helpers the rewrites left to the suites marked as test seams; the intra scratch built
  in `av1_tables_init`.

**Measured against 0.8.11** (instructions retired, the same inputs through both builds): decoding the natural 352x288
streams takes 6.24x fewer instructions (aomenc's), 6.42x (rav1e's) and 5.02x (SVT-AV1's), the all-intra vector 5.77x;
encoding 176x144 natural pictures 1.97x fewer deciding nothing, 2.19x deciding the key frame's modes, and 2.41x
deciding what the acceptance gate decides, each stream byte-identical to 0.8.11's.

**Tests**: each new fast path is driven beside its edge path against known answers: the spec ports
`scripts/refs/filter_intra_ref.py`, `directional_ref.py`, `predict_intra_ref.py`, `cfl_ref.py` and
`superres_long_rows_ref.py` (new), `scaled_mc_ref.py`, `warp_affine_ref.py`, `superres_ref.py`, `tmvs_est_ref.py`
and `loopfilters_ref.py`; the symbol coder, the coefficient contexts and the bit writer against 0.8.11's forms
transcribed into the suites (483,619 context cases; 700 symbol partitions; 50,000 writes), a differential check
against code the conformance gate had held bit-exact. The CDEF direction sweep's known answers are cross-checked
against 0.8.11's code (its scratch spec port was not kept). Each item was mutation-checked; the survivors are
equivalent (a fast path disabled falls back to the exact one).

Gates: `make test` 62 suites, 43,066 assertions (+665), 433 s (789 s at 0.8.11); `make fuzz` 7,439 in 29 s; lint,
fmt-check, vet, version-check, `make dist-check`, `make dup-check` OK; `dist/drishti.cyr` regenerated; all seven
programs build; the 242 published vectors (37 CPU seconds, one process each), 49 more streams and the three natural
streams bit-exact; `make conformance` over libaom's invalid streams, the reproducers, the memory gate and OOM
injection, superres, resizing, large-scale tile, scalability, film grain and an encoder subset: 1,915 matched / 0
known-gap / 0 regressed / 0 skipped.


### Changed — 0.8.12 bite 6: one definition of each shared thing, and a gate that keeps it so

Inert refactors (every suite, the decode check and the header-writer conformance cases are unchanged), each removing a
copy the audit found would let one side change without the other:
- **Table fills** (QUAL-14): ten copies of three helpers across eight modules (`av1_cbfill8`, `av1_cdffill8`,
  `av1_iifill8`, `av1_ncdffill8`, `av1_qfill8`, `av1_scanfill8`, `av1_itx_fill19`, `av1_scanfill19`,
  `av1_mi_fill22`, `av1_txsz_fill22`; 3,800 call sites) are `dr_fill8`, `dr_fill19` and `dr_fill22` in
  `src/drishti.cyr`. The absolute-offset table pins in the CDF, scan, quantizer, transform and mode-info suites hold
  every table they write.
- **Enum members defined twice** (CORE-16): `AV1_SUPERRES_NUM`, `AV1_SUPERRES_DENOM_MIN`, `AV1_TX_MODE_SELECT`,
  `AV1_TX_4X4` and `AV1_BLOCK_8X8` each lived in two modules. Cyrius resolves every use to the last definition and
  warns only when the values differ, so an edit to one copy would have changed the other module's arithmetic in
  silence. One definition each, in the module earliest in `[lib]` order. **`scripts/dup-check.sh` (new)** fails on a
  function OR an enum member defined twice in `src/` (CLAUDE.md's grep covered functions only); `make lint`, `make
  dup-check`, `make test-all` and CI run it. Canaried: on 0.8.11's sources it names exactly those five.
- **The tile limits and the global-motion precision** (QUAL-17): the frame-header parser and the header writer each
  derived 5.9.15's tile limits and read_global_param's precision in an 18-line copy, and a round trip cannot see a
  change both copies share. `av1_tile_limits` and `av1_gm_param_prec` (in `src/av1_frame.cyr`) are the one
  derivation both call.
- **Code only the suites call** (QUAL-13): the functions with no caller in `src/` or `programs/` that the suites read
  through are marked `# test seam`, so a future dead-code gate can allow them; `DrErr` (`dr_err_new` / `dr_err` /
  `dr_err_code` / `dr_err_detail`), the ecosystem's error record, is documented in `docs/api.md` rather than deleted.
  The big-endian helpers and `dr_se_write` stay for the H.26x lanes.

Gates: `make test` 62 suites, 42,401 assertions (as before: the refactor adds and removes none), 1,261 s with the
optimization agents loading the machine; `make fuzz` 7,439; lint, fmt-check, vet, version-check, `make dist-check`,
`make dup-check` OK; `dist/drishti.cyr` regenerated; all seven programs build; the 242 published vectors and 49 more
streams bit-exact; `make conformance` over the header rewrite of every published and generated stream, the writer
streams, the global motion and the tiled cases: 375 matched, 0 skipped, and the census REGRESSED as a filtered run
makes it.


### Fixed — 0.8.12 bite 5: gates that did not gate, test gaps closed, and the suites inside CI's time limit

- **`dist/drishti.cyr` is gated** (CORE-14). `programs/smoke.cyr` claimed to check the shipped bundle and included
  `src/main.cyr`; it includes `dist/drishti.cyr` now, so `make build` and CI compile and RUN a consumer of the
  bundle. `make dist-check` (new; `cyrius distlib --check`, which writes nothing) reports a stale bundle, and `make
  test-all` runs `version-check dist-check build test fuzz`: it ran `dist`, which rewrote a stale bundle instead of
  reporting it. `make dist` comes before the gates now (the guides say so).
- **CI** (QUAL-26) runs `scripts/version-check.sh`, the dist check, the smoke binary (it was only built) and `make
  fuzz` (the bare `cyrius test` never ran a `.fcyr` harness). `release.yml` (QUAL-27) no longer checksums and uploads
  `build/drishti`, a binary a library never builds (the checksum always fell to its fallback and the upload matched
  nothing); `fail_on_unmatched_files` makes a missing release file fail the release. No toolchain version is
  hardcoded.
- **lint and fmt-check read the fuzz and bench harnesses too** (QUAL-25); three harnesses re-formatted (whitespace).
- **The harness programs refuse an input that fills their read cap** (QUAL-28): `vector-probe` (8 MiB),
  `hdr-rewrite` (64 MiB), `enc-check` and `bench-encode` say `input-too-large` and exit 1, as `conformance.cyr`
  does; a 9 MiB stream had been probed as its first 8 MiB (34,146 of 38,413 units) with exit 0. A failed buffer
  allocation is refused (`oom`) instead of read through address 0.
- **Suite run time** (CI kills a suite at 300 s; at 0.8.11 `av1_enc_comp` ran 224 s there, and this session's loaded
  baseline killed it). `tests/av1_enc_comp.tcyr` and `tests/av1_enc_key.tcyr` take `tests/av1_enc.tcyr`'s technique:
  the OOM sweep first, while the process is small, 64 runs to a forked child, four children at once, a fault-free run
  in each child, an alarm of 120 s; `tests/av1_enc_inter.tcyr` batches its sweeps the same way and runs its partition
  search group in a child beside the later groups. No assertion dropped, no sweep narrowed (126, 734 and 599
  assertions, as before). Paired runs: comp 235 -> 108 s, key 146 -> 93 s, inter about 135 -> 107 s; peak memory 0.50
  / 0.50 / 1.23 GB.
- **Tests**: CeilLog2's known answers (QUAL-6; an off-by-one passed every suite because encoder and decoder share
  the function); the scaled MC kernel's allocation failure (RECON-12); both angle deltas of an intra block in an
  inter frame (QUAL-16's round trip).
- **One copy each** (inert): `av1_read_angle_delta` / `av1_write_angle_delta` for `intra_angle_info_y` and `_uv` (one
  CDF array, one gate: QUAL-16); `av1_mv_stack_merge`, the match-or-append `av1_mv_stack_add` and
  `av1_tpl_stack_append` both made (QUAL-19); `av1_mc_put_8tap_scaled` takes its clamp from `av1_mc_scaled_last`
  (7.11.3.4's formula), so the helper's known answers pin the production clamp (RECON-10). Comments corrected (the MC
  driver is not unscaled-only; drishti has had allocator fault injection since 0.8.5: RECON-12), the CDEF context
  read through its enum names, and unused spec constants marked as documentation (QUAL-20, -21, -29).

The decode check, the scaled-reference streams, the header rewrite of every published vector and the writer streams
are unchanged.
- `make vet` audits `src/main.cyr`'s include chain (the first-party standard's form): it audited `programs/smoke.cyr`,
  which now includes the bundle, a path vet reads as untrusted.

**Declined here, done in the next bite:** one shared table-fill helper for the eight copies (QUAL-14) needs
`src/drishti.cyr` and seven other modules changed together.

Gates: `make test` 62 suites, 42,401 assertions (+51), 540 s; `make fuzz` 7,439; lint (now 131 files, the harnesses
included), fmt-check, vet, version-check, `make dist-check` OK; `dist/drishti.cyr` regenerated; `make build` runs the
bundle's consumer; all seven programs build; no function name defined twice; the 242 published vectors and 49 more
streams bit-exact; `make conformance` over the scaled-reference streams, the header rewrite of every published vector
and of the generated streams, the writer streams and the reproducers: 763 matched, 0 skipped, and the header rewrite
census REGRESSED, as a filtered run makes it (it sums the generated streams of the run, and the four branches it named
come only from cases outside the filter); the full run at the cut is its gate.


### Fixed — 0.8.12 bite 4: the decoder refuses what libaom and dav1d both refuse, and the encoder keeps its contract

Two halves of one rule: at drishti's boundaries, a stream or a call the contract does not admit is refused cleanly,
and nothing else is. Each fix's test failed on the unfixed code first.

**The decoder** (refusals match the reference decoders: each was checked against `aomdec` and dav1d, and drishti
refuses only where both refuse; where they disagree it decodes as dav1d does):
- **Reference slots** (PARSE-2, QUAL-1). An inter frame whose reference slots held no frame, or a frame of another
  bit depth or chroma format (monochrome included), decoded: with `DR_OK` when no block predicted from the slot, else
  failing late with `DR_ERR_BOUNDS` ("a bad argument") or `DR_ERR_UNSUPPORTED`; a monochrome frame over 4:2:0
  references decoded as a monochrome picture. The spec's RefValid machinery was stored and never read. Now
  `av1_frame_ref_check` refuses such a frame at its header with `AV1_ERR_BAD_FRAME`, before any slot is read, and the
  frame-id checks both references enforce are made: `delta_frame_id_minus_1` (read and thrown away before) against
  the slot's RefFrameId, and `display_frame_id` against the slot shown. `Av1RefState` gains the slots' held, mono and
  showable state (`AV1REF_SIZE` 13696 -> 13888). `tests/av1_refuse.tcyr` (new suite) builds the streams.
- **show_existing_frame of an unshowable frame** (PARSE-6): a shown key frame, a hidden frame coded `showable_frame`
  0, or a key frame shown a second time, is `AV1_ERR_BAD_FRAME` (aomdec and the dav1d command line refuse it).
- **A tile whose data has run out stops** (PARSE-4). The superblock loop ran every remaining superblock from zero
  padding after `SymbolMaxBits` fell below -14 or an error latched, though the tile was certain to fail: a 4096x2304
  key frame cut to 4 bytes of tile data took 10.5 s and 699 MB; it stops at the next superblock now, 0.09 s and 121
  MB, with the same refusal.
- **Not refused, because dav1d decodes them** (only libaom refuses): a golomb prefix longer than 20 bits (BLOCK-1), an
  inter motion vector of magnitude 1 << 14 (BLOCK-2; drishti's output equals dav1d's), a frame larger than the
  sequence header's maximum (PARSE-9). The writers no longer produce the first two (below).

**The encoder** (its contract in `docs/api.md`; a refused call leaves the encoder as it was):
- **An out-of-bounds write from a picture (ENC-1, critical).** Nothing checked a source sample against the bit
  depth, and `dr_frame_set` stores any 16-bit value: an 8-bit picture holding 65280 indexed 522,240 bytes past the
  palette search's histogram, writing into the encoder's arena (CDF tables, the coder, grids), whenever palettes were
  decided (they are in "decide everything") and the picture looked like screen content. `av1_encoder_encode` now
  refuses a picture with a visible sample above (1 << BitDepth) - 1, `DR_ERR_BOUNDS` before anything changes (a scan
  four samples a load), and `av1_epal_count` refuses an out-of-range value itself rather than index past its arrays.
- **A refused picture kept the encoder as it was, except** (ENC-2) the last picture's recodes, intra block copy and
  global motion record, which the call had cleared before refusing; and `av1_encoder_encode_ivf` left its rate
  controller told the clip's length when the first picture was refused. Both now as they were.
- **The rate controller's budget could wrap** (ENC-3) for targets it accepted, inverting its qindex choice: a target
  over 2^40 bits a picture is refused, and the bits off target are held within +-2^60.
- The one-shot calls refuse a missing picture before making an encoder (each kept a whole encoder per call, refusing
  or not), and their per-call cost is documented with the one-encoder alternative (ENC-4); the one-tile limit is
  documented in superblocks, as 5.9.15 counts it (4032 x 2340 is refused, 4096 x 2304 is not: ENC-5); an allocation
  failure before a frame is coded is documented as the non-sticky refusal it is (ENC-9). ADR 0003 is amended: the
  bound is per encoder.
- **Writers that wrote something else** now refuse, `DR_ERR_BOUNDS` before a symbol: a coefficient level above
  0xFFFFF (2^20 was decoded as 0), a motion vector difference above 16384 (20000 was written as 11808), a NEWMV of
  magnitude 1 << 14 or more, and a plan-driven partition the test lane cannot write as itself (BLOCK-1, BLOCK-2,
  BLOCK-3); `av1_encode_tile` walks its tile window, where it walked from the frame's origin (BLOCK-4). CfL refuses a
  luma extent under one subsampled sample (RECON-9).
- Dead `av1_enc_frame` and `av1_egm_ifloor` removed (ENC-6); `av1_enc_block_sse`'s two inlined copies call it
  (QUAL-18); the encoder's module header describes the encoder it is, with what each decide bit decides on which
  frames (ENC-7, QUAL-23).

**Tests and comments** (QUAL-3, -4, -5, -20, -21, -22, -29, -30, BLOCK-7, RECON-11): a test function never called
now runs (10 assertions); a test that could not see the out-of-bounds write it was written for now has aliasing
witnesses, and `assert_eq(1, 1)` is replaced by a real truncation case; the coefficient contexts' frame-edge clip is
pinned (its `<` / `<=` mutants had survived 3,854 assertions); the CDEF context record is read through its enum
names; wrong comments corrected (a lossless block's qindex, a scaled reference's MC, a stale arg-count note).

Every stream drishti codes from a valid picture is byte-identical (13 configurations across sizes, depths, formats,
decide sets and rate control, before and after).

Two of the audit's repair patches met here: a control in the new sequence-change test showed a key frame the decoder
had shown, which the showable check now refuses (5.9.2 makes a shown key frame unshowable). The controls now show
the inter frame, and a case marking a slot's key frame showable witnesses the sequence rule's show_existing clause.

Measured on the encoder's memory (ADR 0003's amendment): deciding everything, the encoder takes chunks at the first
scene-cut trials it meets (a 32x32 clip: pictures 7, 14 and 35) and nothing when the same 42 pictures are coded again.

**Declined, the user's decisions** (in the audit report): a process-wide encoder reused by the one-shot calls (ENC-4's
option a: global state and a reset contract); the decoder refusing a golomb prefix past 20 bits, a motion vector of
1 << 14 or a frame past the sequence maximum (dav1d decodes all three). Open: the motion field built once a frame
rather than once a tile (BLOCK-6, a per-frame owner the interleaved decoders need); the coder's pre-carry words as u16
(ENC-8).

Gates: `make test` 62 suites (+1, `tests/av1_refuse.tcyr`), 42,350 assertions (+631), 770 s; `make fuzz` 7,439; lint,
fmt-check, vet, version-check, `distlib --check` OK; `dist/drishti.cyr` regenerated; all seven programs build; no
function name defined twice; the 242 published vectors and 49 more streams bit-exact; `make conformance` over libaom's
invalid streams, the reproducers, odd sizes, scalability, GOPs, key frames, superres and resizing, 2,264 matched / 0 /
0 / 0, and an encoder subset (sizes 1x1 to 176x144, every format, deciding nothing and everything), 104 / 0 / 0 / 0.


### Fixed — 0.8.12 bite 3: the decoder's memory bound made true, and its stream state checked

ADR 0002 promised that a decoder "settles at a fixed footprint". The audit found four ways a stream could still grow
one for ever (PARSE-1, PARSE-7 / RECON-1, PARSE-8, RECON-2), each reproduced with a probe; each is closed inside the
ADR's model (reuse, geometric regrowth, scratch rewound sooner), and the ADR carries an amendment saying what the
bound now covers. Each fix's test failed on the unfixed code first.
- **Growing frame sizes** (PARSE-7, RECON-1: high). The frame pool reused a free frame only when every plane buffer
  already fit, else registered a new one; the arena linked a new chunk in front of one too small. A stream whose
  frame size grows (each coded video sequence may pick one) kept the sum of every size it had seen. Now a free pooled
  frame IDLE for `DR_FPOOL_IDLE` (2) sweeps is regrown for a larger request, each plane buffer too small replaced by
  one at least twice its capacity (allocated before any is committed, so a failed regrowth leaves it whole), and a
  too-small arena chunk is replaced by one at least twice its size. 32 growing key frames through one decoder now
  hold 3 pool entries under six times the last frame.
- **OBUs while a frame header waits** (PARSE-1: high). Nothing rewinds the arena while a FRAME_HEADER waits for its
  tile groups, and the OBU walk allocated a record and a bit reader per OBU, every sequence header and large-scale
  tile camera header its parse: 1 MB of 2-byte padding OBUs grew a decoder by 44 MB, for good. The walk now allocates
  nothing (`av1_obu_header_read` parses the header bytes and leb128 in place into the iterator's own record), and
  the header parses are released as soon as the decoder holds its copy.
- **Per-tile state** (PARSE-8). A tile's CDF families, symbol decoder and scratch (about 160-300 KB) are dead once
  it is decoded, but the arena kept every tile's until the frame ended: a 4096-tile frame needed a 1.95 GB arena.
  Every tile after a frame's first is released once decoded, in a tile group and in a tile list; the tile-group table
  is made once a frame. A 512x512 frame of 64 tiles needs a 3 MiB arena (17 MiB before).
- These releases are a scoped rewind, `dr_arena_mark` / `dr_arena_release` (new): what was allocated since the mark
  is dead, and poisoned when poisoning is on, as at a reset. `docs/architecture/001-allocation-lifetimes.md` gives
  the rule a tile's state must follow.
- **Film grain's stripe buffers** (RECON-2: high) were reallocated, the old ones kept, at every width increase: mono
  frames of widths 1..256 took 80 MB. They grow geometrically now, and only for the planes a frame has.
- **Allocation arithmetic** (CORE-1: high, RECON-3, CORE-8). `dr_frame_new` checked the border only for `< 0`, and a
  border near 2^62 wrapped the plane-size arithmetic into a "successful" frame of a few bytes whose documented
  sample range ran into other allocations; the border is capped at `DR_FRAME_MAX_BORDER` (256; the AV1 decoder pads
  32), `DR_ERR_BOUNDS` past it. `dr_arena_alloc`'s 8-byte rounding wrapped for sizes within 7 of 2^63 and handed out
  its bump pointer as a ~2^63-byte block; it refuses requests past `DR_ALLOC_MAX` (2^31, the stdlib allocator's own
  cap) first.
- **Stream state** (PARSE-3, PARSE-11). A sequence header that changed mid-stream was adopted in place with no key
  frame required. A changed header (compared outside its operating parameters, as 7.5 and dav1d compare) now starts
  a new coded video sequence whose first frame must be a shown key frame, else `AV1_ERR_BAD_FRAME`; a change while a
  frame waits for its tile groups is `AV1_ERR_BAD_SEQ`. A frame OBU whose header sets `show_existing_frame` is
  `AV1_ERR_BAD_FRAME` (5.10), refused before anything is allocated, not the late `DR_ERR_BOUNDS` ("a bad argument").
- **One OBU walker** (QUAL-12). `av1_decode_obus`, the one-shot 29 test call sites use, had its own OBU dispatch that
  no consumer ran. It is now the streaming decoder's walk over `av1_decoder_new_unbounded` (a decoder with no arena or
  pool, so what it returns is the caller's for good, as before); a test shows the old walker giving the wrong error
  for two malformed streams.
- A tile list zero-filled its output twice (PARSE-15); the IVF frame-size cap and the OBU lying-size check are
  pinned at their last valid and first invalid values (QUAL-7, QUAL-8); `frame.cyr`'s layout comments describe the
  allocated extent (RECON-13).

**Declined, the user's decisions** (in the audit report): `av1_decode_stream` builds and abandons a whole decoder per
call (PARSE-12); bounding it changes what its callers may keep, an API contract, so it is documented as a one-shot
instead. And 5.6's rule that a temporal delimiter forgets a pending frame header would refuse streams whose tile
groups follow a temporal delimiter; the memory bound no longer needs it, and whether to follow libaom and dav1d there
is open.

Measured footprints (the memory gate's four passes, each settling by the third): the 256x256 large-scale tile
reproducer takes a 6 MiB arena where it took 14 MiB, the 384x256 one 8 MiB, the OBMC edge reproducer 1 MiB and 11
pooled frames (12 before).

Gates: `make test` 61 suites, 41,719 assertions (+268), 1,213 s on a machine loaded by three repair agents; `make fuzz`
7,439; lint, fmt-check, vet, version-check, `distlib --check` OK; `dist/drishti.cyr` regenerated; all seven programs
build; no function name defined twice; the 242 published vectors and 49 more streams bit-exact; `make conformance`
over the memory gate, libaom's invalid streams, large-scale tile, scalability, the reproducers and the OOM injection
(`CONFORMANCE_ONLY='memcase|invcase|lstcase|svc|repro|oom'`): 1,251 matched / 0 known-gap / 0 regressed / 0 skipped.


### Fixed — 0.8.12 bite 2: the H.264, H.265, VP8 and VP9 parsers' floor hardened, and fuzzed

These parsers are where the 0.9.x (H.264), 0.10.x (H.265) and 0.11.x (VP8/VP9) arcs start, so the audit's
hostile-input findings in them are fixed now rather than inherited. Each fix's test failed on the unfixed code first,
and each bound is pinned at its last valid and first invalid value.
- **The VP8/VP9 bool decoder ended the buffer one byte early** (CORE-2): a partition whose last symbol used exactly its
  last bit was refused `DR_ERR_TRUNCATED`. The end is now where VP9 9.2 puts it, BoolMaxBits = 8 * len - 8 algorithm
  bits, one per renormalisation shift, the point libvpx's `vpx_reader_has_error` / `vp8dx_bool_error` report; the
  RFC's second priming byte is lookahead, so a 1-byte buffer is legal (a 0-byte one still starts truncated).
  `VboolDec` grows from 56 to 64 bytes. `scripts/refs/vbool_end_ref.py` (new) transcribes RFC 6386 7.3's encoder and
  VP9 9.2's decoder and asserts every known answer.
- **One dimension cap for every family** (CORE-3, CORE-9): the H.264, H.265 and VP9 parsers return `DR_ERR_OVERSIZE`
  for a side above `DR_FRAME_MAX_DIM` (16384, AV1's level-6 MaxHSize), so a header parses only if a `DrFrame` can
  hold its picture. The H.264 guard counted map units, so an interlaced SPS reached 32768 rows; H.265 accepted 16888
  per side, which no frame could hold; VP9 had no guard (65536). The level-6 extremes past 16384 (H.264 16880,
  H.265 16888, VP9 16832) are refused by design. `H265_MAX_DIM` is gone.
- **H.264 emulation prevention** (CORE-4): `h264_epb_insert` appends 7.4.1's final 0x03 behind an RBSP that ends in
  00 00 (a cabac_zero_word), so wrap, scan and extract return it intact; `h264_annexb_wrap` refuses
  (`DR_ERR_BAD_HEADER`) an RBSP ending in an odd run of zero bytes, which no NAL unit can carry.
- **VP9**: 4:2:0 in profile 1 or 3 is refused, `DR_ERR_BAD_HEADER` (7.2.2 conformance; libvpx and ffmpeg refuse it)
  (CORE-5). **VP8**: a key frame with width or height 0 and a 0-byte first partition are refused, as libvpx refuses
  them; `vp8_hdr_new` refuses the same with `DR_ERR_BOUNDS` (CORE-6). **H.265**: `diff_cu_qp_delta_depth` above 3,
  the loosest 7.4.3.3.1 bound without the SPS, is `H265_ERR_RANGE` (CORE-7).
- `vbool_enc_signed(INT64_MIN, n)` returns `DR_ERR_BOUNDS` instead of coding -0 (CORE-10); `vbool_enc_bool`'s carry
  branch, unreachable (a fault planted in it survived 2,000,000 random bools), is gone and its comment states the
  invariant (CORE-11); `h265_ptl_parse` latches through `dr_br_set_err` (CORE-12); the H.265 SPS bit-depth bound is
  pinned at both ends (QUAL-9); `dr_floor_log2`'s contract says what a negative argument returns (PARSE-13); stale
  wiring comments corrected (CORE-17); the README no longer calls the H.264 SPS "full" (VUI is not parsed) and
  `docs/api.md` says `dr_frame_fill` fills the visible samples (CORE-18).
- **`tests/families.fcyr` (new)**: the H.264, H.265, VP8, VP9 and bool-coder parsers fuzzed from 24 real headers
  (ffmpeg through libx264, libx265, libvpx and libvpx-vp9) and structured ones, behind a fence, with determinism,
  range and round-trip oracles; about 55,000 inputs a run. Thirteen canaries (two over-reads, eleven semantic
  reverts) each turn it red. `make fuzz` runs six harnesses.

Every real libx264 / libx265 / libvpx stream the parsers were given still parses, with the dimensions, profiles and
formats ffprobe reports. No AV1 code changed (the seven programs, with only the comment edits applied, are
byte-identical).

Gates: `make test` 61 suites, 41,451 assertions (+186), 2,842 s on a machine loaded by four repair agents (each suite
with `CYRIUS_TEST_TIMEOUT=900`); `make fuzz` 7,439 over six harnesses (+5, `tests/families.fcyr`); lint, fmt-check,
vet, version-check, `distlib --check` OK; `dist/drishti.cyr` regenerated; all seven programs build; no function name
defined twice.


### Changed — 0.8.12 bite 1: the loop filters and the inverse transform, three to four times faster, held to the spec

**0.8.12 is past AV1's dozen (0.8.0–0.8.11), by the user's decision (2026-12-12):** a final P(-1) pass over the
closed AV1 line before the H.264 arc — the first-party standard's audit, hardening, refactor and optimization sweep,
with its repairs. It changes no stream drishti decodes or codes.

The audit (seven auditors, each in a worktree of its own, one per surface: stream parse and the decoder API,
block-level decode, reconstruction and the post-filters, the encoder and its API, the shared core and the other
families' parsers, refactor and test quality, and measured optimization; then two verifiers that tried to refute every
finding) reported 88 findings, all confirmed: 1 critical, 5 high, 20 medium, 62 low. `docs/audit/2026-12-12-audit.md`
lists them with their outcomes. This bite is the measured optimization's first part and the post-filter findings.

**The profile.** `scripts/profile.py` (new) samples a program the way perf would, with no perf on the machine and no
symbols in the binary: it starts the program as its child, seizes it with ptrace, interrupts it every few
milliseconds, walks the frame-pointer chain and names each address from the compiler's `CYRIUS_SYMS` map. On the
natural 352x288 stream the loop filters were 77% of decode time: loop restoration 38% and CDEF 33%, nearly all of it
function calls made per sample and per tap (`av1_lr_get_source_sample`, `dr_frame_get`, `av1_cdef_get_at`, `av1_min`
/ `av1_max`), and the deblocker 5%.

**The rewrites**, each exact (the same integers in the same places):
- **CDEF** (`av1_cdef_filter`): the six tap pairs of a block (offset, weight, threshold and constrain's dampingAdj)
  computed once a block instead of per sample; constrain, Min / Max and the clip written out inline; the region test
  of `cdef_get_at` as a row and column bound, skipped for a block whose every tap is inside
  (`av1_cdef_filter_interior`). The direction search and the 8x8 copy through row pointers. A block whose four
  strengths are 0 is not filtered (7.15.3 is then the identity), and the direction search runs only for a nonzero
  primary strength (the audit's RECON-8).
- **Loop restoration** (`av1_lr_process`): a stripe x restoration-unit REGION a call where the spec walks 4x4 blocks
  (exact: a sample's result depends only on its stripe and unit, which a region shares; the spec says so of larger
  blocks); the 7.17.6 window fetched once a region, with each row's stripe routing and clamp resolved once; the box
  filter's sums from integral images, a2 from a 256-entry table, pass 0 computing only the odd rows it weighs; the
  Wiener taps unrolled; the initial copy a row at a time.
- **The inverse transform** (`av1_inverse_transform_2d`, `av1_reconstruct_qm`): a persistent scratch (T, the
  permutation copy, a bit-reversal table, the dequant and residual blocks) instead of allocations per block; the
  cosine fold resolved into a 256-entry table; an all-zero coefficient row written as zeros untransformed; the
  intermediate clamp applied as each row is stored; the residual added through row pointers. The encoder's forward
  transform shares the bit-reversal table and copies a word at a time.
- **Deblocking** (`av1_lf_sample`): the filter mask, the narrow and both wide filters written out over one pointer
  step along the line, returning as soon as filterMask is 0.

**Measured** (instructions retired, `perf_event_open`: exact from run to run on a loaded machine): decoding the three
natural 352x288 streams of `docs/benchmarks.md` takes 3.58x fewer instructions (aomenc's stream), 3.88x (rav1e's) and
2.93x (SVT-AV1's); the transforms cut the encoder's by 1.4x (deciding nothing) to 1.7x (a key frame deciding its
modes). `docs/benchmarks.md` is re-measured at the cut.

**Held to the spec.** The rewritten functions had been pinned through helpers the decoder no longer calls, so the
suites now drive the production entry points against two new spec-literal ports, each transcribed from the spec
text: `scripts/refs/loopfilters_ref.py` (the deblocking sample filter's every branch at 8, 10 and 12 bits, 16 lines
in both directions; CDEF's filter on 11 blocks covering both paths, both tap parities and every chroma format; the
whole loop restoration process on four frames, 4:2:0 / 4:2:2 / 4:4:4 / monochrome, crossing stripes, units and the
64-column split, with sentinels outside every plane) and `scripts/refs/itx_ref.py` (the 2D inverse transform at every
size with every type the spec defines for it, at three bit depths, the lossless WHT, and both bounds of the
intermediate clamp). `av1_lf_mask` / `_narrow` / `_wide`, `av1_cdef_get_at` / `_geom` / `_constrain` and the per-tap
accessors, and `av1_lr_restore_block` are gone. Mutations: 43, 39 killed and 4 equivalent (the interior path
disabled falls back to the general one; a mutated return value nothing reads; a test-only weakening; the cosine
table's third quadrant, which no 1D transform reaches). Four of the 39 survived the first run and were test gaps,
each closed by a new case: |q1 - q0| over the limit alone, chroma's 6-tap filterLen, a region writing a row past the
plane (the sentinels), and the intermediate clamp's lower bound. The CDEF skip's chroma condition is held by the
decode check below (a mutant mismatches from the second published vector on).

**Guards** (the audit's RECON-4): `av1_lr_process` and `av1_deblock_pass` now refuse, with `DR_ERR_BOUNDS`, a frame
that does not cover the geometry they filter, before a sample is touched, as CDEF's `av1_cdef_coverage_ok` already
did. The row pointers made this matter: the per-sample accessors had been the only thing between a broken caller and
a write past a plane. Not reachable from a stream (the frames and the parameters come from one header).

Decoding is bit-exact: the 242 published vectors and 49 more streams (the conformance gate's reproducers, both
large-scale tile streams, superres, film grain at 8 and 10 bits, every chroma format) against libaom's md5s.

Gates: `make test` 61 suites, 41,265 assertions (+619: the reference cases), 772 s with the repair agents' worktrees
loading the machine (each suite run with `CYRIUS_TEST_TIMEOUT=900`; the baseline run of 0.8.11 at the session's start,
also loaded, had `av1_enc_comp` killed at the default 300 s — bite 5's item); `make fuzz` 7,434; lint, fmt-check, vet,
version-check, `distlib --check` and bench OK; `dist/drishti.cyr` regenerated; all seven programs build; no function
name defined twice. `make conformance` runs in full at the cut.


## [0.8.11] - 2026-12-07

**AV1 closes: both lanes round-trip clean, documented, benchmarked and audited.** The last of the dozen releases
the AV1 line was given (0.8.0–0.8.11). The decoder is bit-exact against libaom on every gated frame; every picture
and clip the encoder codes decodes in `aomdec` and dav1d to exactly drishti's reconstruction. Five bites, listed
below newest first:
- **The line reconciled, and the arc-end audit (bite 5):** every doc says what the code and the gates do at the
  close. The audit found overstated claims across the docs, stale notes and about 150 wrong spec citations in the
  source comments, and three malformed streams refused with the wrong error code, one of them under a test that
  had never reached it.
- **Benchmarks (bite 4):** `docs/benchmarks.md`, `make bench-codecs`. Decode on one thread takes 240 to 302 times
  dav1d's CPU time. Deciding what the acceptance gate decides, the encoder's BD-rate on natural pictures and the
  testsrc2 pan is −17.29% and −45.18% against rav1e at its default speed, and +3.77% and −7.25% against `aomenc
  --good --cpu-used=8`, at about a thousand to 2,600 times aomenc's CPU time.
- **`NOTICE.md`:** the code drishti adapts from libaom, rav1e and dav1d, with their licences. The user's decision:
  attribution only, and drishti stays GPL-3.0-only.
- **`docs/api.md` (bite 3):** the AV1 surface a consumer calls, each contract checked against its source.
- **Encode-side fuzzing (bite 2):** `tests/av1_enc.fcyr`, 192 random configurations, every unit decoded to the
  encoder's reconstruction. It found nothing.
- **The encoder at every size and format (bite 1):** the decode lane's sixteen-size sweep from 1x1 at both
  superblock sizes, and the three formats no encoder case coded, every stream checked in aomdec and dav1d. It found
  nothing.

**What AV1 does not do at the close** (the roadmap's HONEST STATUS has each with its figures):
- nothing is optimized: no threads, no SIMD;
- the encoder codes in display order, with no hierarchical GOP and no lookahead. CBR on a stream whose length it is
  not told runs up to 21% over its target;
- no primary reference frame, no temporal motion vectors, no skip mode;
- inter frames code every block at the largest transform with DCT_DCT;
- one tile, so a picture wider than 4096 samples or larger than the spec's MAX_TILE_AREA is refused;
- segmentation, delta-q / delta-lf, quantizer matrices, superres and film grain are decoded but never coded;
- no extended partitions and no block under 8x8 in the encoder;
- the trellis costs +1.31% on the testsrc2 pan where libaom's gains, cause open.

The AV1 arc is closed. Next is 0.9.x, H.264/AVC decode and encode, its batches planned before any code.

**Gates at the cut:**
- `make test`: 61 suites, **40,646** assertions (+4 since 0.8.10's 40,642: bite 5's split of the no-saved-CDFs test),
  in 789 s.
- `make fuzz`: **7,434** assertions over five harnesses (+5: bite 2's `tests/av1_enc.fcyr`).
- bench, `vet`, `lint` (all 124 targets), `fmt-check`, `version-check` and `distlib --check` all green;
  `dist/drishti.cyr` regenerated (stamped 0.8.11; the copy committed with bite 5 predated the audit's comment fixes
  and one of its error codes, and `distlib --check` refused it); all seven programs build; no function name is
  defined twice.
- `make conformance`: **9311 matched / 0 known-gap / 0 regressed / 0 skipped** on the cut tree, in 126 minutes, 16
  cases at a time (9101 at 0.8.10; +210, bite 1's cases). The acceptance: +3.77% and −36.25% on natural pictures,
  −7.25% and −70.84% on testsrc2, against `aomenc --cpu-used=8` and `--rt`.

### Changed — 0.8.11 bite 5: the line reconciled, and the arc-end audit

The roadmap's last two items for the AV1 line.

**Reconciled:** the CHANGELOG, `docs/development/state.md`, the roadmap's HONEST STATUS, the README, `docs/api.md`,
`docs/benchmarks.md`, `NOTICE.md`, the ADRs, the guides and `docs/sources.md` now say what the code and the gates do
at the close. state.md's source section is a table of the 55 modules. Its handoff says AV1 is closed and that 0.9.x,
H.264, is next, its batches to be planned before any code. The README's family table and status are rewritten for
the close. HONEST STATUS lists every limit the encoder has.

**The audit**, run once against the closed line. Four read-only agents each took one part of the claims and checked
it against the code and the gates:
- the public docs (the README, `docs/api.md`, `docs/benchmarks.md`, `NOTICE.md`, the guides, the ADRs);
- the plan and state docs (the roadmap, state.md, `docs/sources.md`);
- the release notes (0.8.x's CHANGELOG);
- the source comments with their spec citations.

Two more agents fixed the source comments and `docs/sources.md`'s citations; the doc findings were fixed by hand.

**Found in the docs:** 17 claims in the public docs, 13 in the release notes and about 11 groups in the plan and state
docs said more than the code does, or something no longer true. Among them:
- "every setter" refused in the fuzz harness, which threw no negative `av1_encoder_set_frames_left` (now check 9017);
- "deciding everything" for decide 32243711, which leaves out intra block copy and scene cuts;
- CBR's accuracy without its qualifier: within 2.3% told the clip's length, up to +21% over when not;
- HONEST STATUS without the encoder's limits: inter frames' transforms, no primary reference frame, one tile, the
  tools never coded, the deblocking chosen by SSE;
- "every allocation the decode lane reaches fails cleanly" (the OOM sweep reaches 167 of its 315 sites);
- `docs/benchmarks.md`'s "encode time measured inside the program" (`scripts/bench.py` takes each process's CPU
  time), and its "five times each" for the corpus, which ran once per vector;
- `NOTICE.md` missing modules (its entry below lists them);
- a dead link in `docs/guides/verification.md`, and 0.8.10's lookahead item unstruck with no disposition.

**Found in the source comments:** stale notes in about 30 modules (a gate, a reject or a limit described long after
it was lifted), and about 150 wrong spec citations. 91 of them numbered a chapter by the spec's file name, one higher
than the chapter (CDF selection is 8.3, cited as 9.3). Fixed in 49 files, comment only: each changed file, stripped of
comments and strings, has the same code as the last commit.

**Found in the code:** three malformed streams were refused with `DR_ERR_UNSUPPORTED`, the code `docs/api.md` gives a
valid stream outside drishti's scope. Each is a conformance violation, and libaom calls each a corrupt frame:
- a tile group that does not start at the next tile (6.10.1) is now `DR_ERR_BAD_HEADER`;
- an inter frame whose `primary_ref_frame` names a slot with no saved CDFs, refused at the tile's CDF inherit (7.21),
  is now `AV1_ERR_BAD_FRAME`;
- the same empty slot found at the frame-end save (7.20), with `disable_frame_end_update_cdf` set, is now
  `AV1_ERR_BAD_FRAME`.

No valid stream decodes differently. Each code site is held by an assertion that goes red when the site is reverted.

**A test that never reached what it claimed:** `tests/av1_decode.tcyr`'s "inter frame inheriting from a slot with no
saved CDFs" passed from 0.7.116 to 0.8.10 on the wrong refusal. `av1_decode_frame` refuses every inter frame before a
tile is set up, because it passes no DPB. Changing the inherit's code turned the assertion red and showed it. It now
asserts that refusal under its own name, and reaches the inherit through `av1_decode_frame_ref` with an empty DPB.
The save is reached by a hand-built key frame, which a parsed stream cannot be (5.9.2 forces `PRIMARY_REF_NONE` on an
intra frame). The intra-block-copy reject beside it was labeled as unimplemented intra block copy. It rejects because
the fixture leaves `primary_ref_frame` at 0, and its label says so.

**The fuzz harness:** check 9017, and `FZ_ONLY`, which runs one configuration, no longer fails the harness's own
count of configurations run.

**Gates:** the cut's, in the summary above.

### Added — 0.8.11 bite 4: benchmarks — decode against dav1d and aomdec, encode against aomenc and rav1e

drishti had never been timed against the codecs it replaces. **`docs/benchmarks.md`** has the figures and the
method. **`scripts/bench.py`** (`make bench-codecs`, 22 minutes on 16 threads) reproduces them. Two programs serve
it: **`programs/bench-decode.cyr`** decodes a stream and writes nothing, and **`programs/bench-encode.cyr`** encodes
without enc-check's poisoning, trellis verification or self-decode (it prints its time inside the encoder too, which
the script does not use).

**Decode, one thread, CPU seconds, nothing written:**
- three natural 352x288 streams of 39 pictures (from aomenc, rav1e and SVT-AV1): drishti takes **240 to 302 times
  dav1d's** time and 139 to 161 times aomdec's, at 1.9 to 2.9 pictures a second;
- all 242 published libaom vectors (611 pictures, one process each): 177 times dav1d's and 85 times aomdec's.
- Each natural stream is also decoded through `programs/conformance.cyr` and must match dav1d's frames byte for byte,
  or the run fails.

**Encode, on the acceptance gate's two clips** (176x144, six pictures, qindex 40 to 200, one thread): drishti deciding
what the gate decides (32243711) against
- `aomenc --good --cpu-used=8`: +3.77% BD-rate on natural pictures and −7.25% on the testsrc2 pan, at 2,601 and 987
  times its CPU time;
- `aomenc --rt --cpu-used=8`: −36.25% and −70.84%;
- **`rav1e --speed 6 --tune Psnr`** (its default speed): **−17.29% and −45.18%**, at 1,260 and 686 times its CPU time;
- `rav1e --speed 10`: −47.78% and −77.14%.
- Deciding nothing, drishti codes about 20 pictures a second, within a factor of two of aomenc's good-quality speed;
  deciding what the gate decides needs 69.75% and 81.09% fewer bytes.
- Every stream decodes identically in aomdec and dav1d.

**The cross-check:** the four figures against aomenc are the acceptance gate's to the hundredth, so the script's
encodes, scoring and BD-rate agree with `make conformance`'s.

**Time** is each process's CPU time from `wait4`, drishti's included (so its table setup and file reads count, a
fraction of a second against minutes), because the machine was running other work (load 10 to 22). The decodes of
the three natural streams and the fast encodes ran alone, five times each, keeping the least; the corpus ran once
per vector; drishti's encodes ran once, ten side by side.

**Docs:** `docs/api.md` and the README state both speeds and the comparison with rav1e. The README's "hundreds to
thousands of times aomenc's encode time" is now measured: about a thousand to 2,600 times `aomenc --good`.

### Added — `NOTICE.md`: the code drishti adapts from libaom, rav1e and dav1d, with those projects' licences

Since 0.8.6 the encoder has adapted parts of libaom into Cyrius: the quantizer's rule, the RD cost and multipliers,
the trellis, global motion, the palette search's arithmetic, the loop restoration, deblocking and CDEF searches, the
motion search's costs, the warp refinement and the AOM_Q ladder; and the decoder's motion compensation and superres
take dav1d's filter tables and forms. The modules said so, but none carried libaom's or dav1d's notice. The user
decided (2026-12-07): note libaom's use with its licence, and apply no BSD-2 terms to drishti, which stays
GPL-3.0-only, the Cyrius adaptation included.

**`NOTICE.md`** lists the adapted modules and the libaom functions each follows (completed by the arc-end audit, which
found the first version missing the quantizer, the RD module, three of `src/av1_enc.cyr`'s searches and dav1d's tables
in `src/av1_mc.cyr` and `src/av1_superres.cyr`), the test references under `scripts/refs/` that transcribe libaom or
compile it, and `scripts/departures-libaom.patch`, with libaom's copyright and BSD 2-Clause text. It also covers rav1e
(the Bessel follower in `src/av1_rc.cyr`), libaom's `third_party/fastfeat` (FAST-9 in `src/av1_enc_gm.cyr`), both of
whose notices stay in those files, and dav1d. It says plainly that the notices are attribution and relicense nothing.
The README's licence section and `docs/sources.md` point to it. No source file changed.

### Added — 0.8.11 bite 3: `docs/api.md`, the AV1 surface a consumer calls

drishti had no API page. A consumer (tarang, tazama, jalwa, aethersafta) had to read the source comments to learn
what to call. **`docs/api.md`** collects the AV1 surface and points at the source comment that is each function's
full contract:
- the conventions: linking and `alloc_init`, return values and handles, the error codes and their values, hostile
  input, threads, memory and what a returned frame or unit's lifetime is, `drishti_version`;
- frames (`DrFrame`: planes, subsampling, 16-bit samples);
- the IVF reader and writer;
- the streaming decoder, with an example loop;
- the encoder, with an example: `av1_encoder_new`'s parameters, the 25 decision bits, the setters (qindex, rate
  control, bitrate, buffer, key frames) and the one-shot functions;
- a table of where each contract lives.

**Checked against the source:** every function the page names exists with the argument count it gives, and every
constant it quotes (the error codes, `DR_IVF_END`, `DR_FRAME_MAX_DIM`, the block sizes, the decision bits, the rate
control modes) has the value it gives. One claim was wrong in the draft and is fixed. Separate instances on separate
threads are not safe: the arena and frame pool a call allocates from are process-wide, swapped in and restored by
each call. The README links the page.

### Added — 0.8.11 bite 2: encode-side fuzzing — random configurations, every unit decoded and compared

The decode lane has been fuzzed since 0.7.118: mutated OBU streams, then mutated real streams through the streaming
decoder. The encode lane had only its suites, and every suite chooses its own configurations. **`tests/av1_enc.fcyr`**
(run by `make fuzz`) chooses them at random from a fixed seed, so any failure reproduces (`FZ_ONLY` runs one
configuration alone).

**What a configuration is:**
- a size from 1x1 to 48x48, with one side under 5 one time in ten;
- every format (monochrome, 4:2:0, 4:2:2, 4:4:4) at 8, 10 and 12 bits;
- either superblock size, and any block size up to 128x128;
- any qindex, with 0 one time in eight;
- any subset of the 25 decision bits, with everything and nothing over-weighted (above 32x32 the six costly
  searches are masked out so a configuration stays quick);
- one to four pictures of six kinds: noise, flat, ramps, the extremes, a checker, texture;
- fixed qindex, the AOM_Q ladder, VBR, CBR with a buffer, or CQ;
- key frames at an interval of 1 to 3, or forced at any picture;
- a picture out of the stream's format (one wider, or at another bit depth) and `set_qindex(256)` thrown at the
  encoder mid-stream: drawn one time in four, and never at the first picture, so thrown in 17 of the 192.

**What every configuration must hold:**
- every call comes back: no crash and no hang. Memory is poisoned, so a stale pointer reads 0xA5; a stray access
  shows only if it crashes a child or changes a compared sample (the harness has no bounds checker).
- every temporal unit decodes in drishti's streaming decoder to exactly the reconstruction the encoder returned;
- at qindex 0 with a fixed qindex, every unit decodes to the source itself;
- every refusal is `DR_ERR_BOUNDS`, and the next valid picture still codes and decodes to its reconstruction. Only
  the fixed refusal set below is compared byte for byte with a fresh encoder.

**Refusals:** seventeen more refusal checks, with fixed numbers:
- `av1_encoder_new` with a qindex out of range, a block size out of range, a superblock flag out of range, or a
  decide word at or past 33554432, or negative;
- every setter with an argument out of range (all but a negative `av1_encoder_set_frames_left`, which bite 5
  added), and VBR before a target;
- `encode` with a null picture or a null encoder;
- after all of them, the encoder codes a picture byte for byte as a fresh encoder does.

**Design:** configurations run in forked children, eight to a child, each under a 120-second alarm. A child reports
through a shared page: configurations run, checks made, checks failed, and the first failure with its kind. Two
reasons for the forks. An encoder and its decoder live until their process ends, because nothing is freed one object
at a time, so 192 configurations in one process would grow without bound. And a crash or a hang is reported with its
batch instead of ending the harness.

**Canaries:** each of these turns the harness red:
- the decoded picture compared with the source instead of the reconstruction: 435 checks fail, the first at
  configuration 0 (kind 5, RECON);
- a crash planted at configuration 13: "a child died or hung in the batch from configuration 8", and 189
  configurations run;
- a hang planted at configuration 21, with the alarm cut to 5 s: the same report for batch 16, and 186 run.

**Found:** nothing. Every configuration held on the first run.

**Gates:** the harness, 192 configurations and 2,068 checks in 47 s (no process past 73 MB), 5 assertions. `make fuzz`
5 harnesses, 7,434 assertions (7,429 before). The suites are unchanged.

### Added — 0.8.11 bite 1: the encoder at every size and in every format the decode lane covers

0.8.11 is the AV1 arc's last batch: round-trip clean on both lanes. The decode lane's geometry has been gated since
0.8.3: a dimension sweep from 1x1 at both superblock sizes, and every chroma format at every bit depth. The encode
lane's `make conformance` cases (since 0.8.6) stopped at 17x9, and no encoder case coded 4:2:2 at 12 bits or
monochrome at 10 or 12.

**The encoder's dimension sweep** (`encdimcase`, 32 cases): the decode sweep's sixteen sizes (1x1, 2x2, 3x5, 1x64,
64x1, 8x8, 9x9, 33x17, 65x47, 127x129, 175x143 and 257x31 at 64x64 superblocks; 3x5, 129x127, 199x113 and 31x257 at
128x128), each six pictures of a noisy mandelbrot coded by drishti deciding nothing and deciding everything (33554431).
Every stream decodes in drishti to the encoder's reconstruction, codes exactly W x H in every frame, and decodes in
aomdec and dav1d to drishti's output, frame for frame: 192 frames. No case is refused as vacuous: at 1x1 no coding
tool can show, and the claim is that deciding them all codes a stream every decoder reads alike.

**The three formats no encoder case coded** (`intercase` kinds `int422b12`, `intmonob10`, `intmonob12`): 4:2:2 at 12
bits and monochrome at 10 and 12, each five pictures panned, deciding the motion and the references. Each decodes in
aomdec and dav1d to drishti's reconstruction. The encoder now covers every format at every depth, as the decoder does.

**Found:** nothing. Before writing the cases, every size was encoded both ways through `enc-check`, and every one
decoded to its reconstruction.

**Gates:** the new cases, run alone: 35 cases, 207 frames (210 matched with the three format cases' summary
checks), 0 regressed. Only `scripts/conformance.sh` changed, so no
suite or fuzz count moved.

## [0.8.10] - 2026-12-06

**A target bitrate is hit, and drishti codes the tools libaom's good quality speed 6 has that it lacked.** The fifth
encode batch. Rate control holds a clip to a target in three modes (VBR, CBR through a buffer, CQ with a floor), with
key frames at an interval and at scene cuts decided by RD. The encoder's memory is bounded. Screen content gets
palettes and intra block copy, and natural motion gets what bite 9 measured libaom gaining over drishti: eighth-sample
vectors, the trellis, a local warp's NEWMV searched again, and global motion. Every stream still decodes in `aomdec`
and dav1d to exactly drishti's reconstruction, frame for frame.

Against libaom 3.15.3, deciding what the acceptance gate decides (32243711: everything but intra block copy and
scene cuts), BD-rate over qindex 40 to 200:

| clip | against `aomenc --cpu-used=8` | | against `aomenc --rt --cpu-used=8` | |
|---|---|---|---|---|
| | 0.8.9 | 0.8.10 | 0.8.9 | 0.8.10 |
| natural pictures, 176x144 | +14.79% | **+3.77%** | −29.78% | **−36.25%** |
| testsrc2 panned, 176x144 | +27.17% | **−7.25%** | −60.45% | **−70.84%** |

The acceptance bars that gate these are re-set to the new values (+5 / −35 and −5 / −70). Twelve bites, listed below
newest first; each figure is BD-rate against the encoder without that bit unless it says otherwise:
- **Global motion (bite 12):** `AV1ENC_DECIDE_GM` (16777216). libaom's speed-6 estimate (DIS optical flow, FAST
  corners, RANSAC ROTZOOM), in IEEE doubles held bit for bit to libaom's compiled code (ADR 0006). −1.20% on natural
  pictures, −2.78% on a bus pan, −14.69% on a turned and zoomed picture.
- **A local warp's NEWMV refined (bite 11):** `AV1ENC_DECIDE_WARP_REFINE` (8388608). libaom's
  `av1_refine_warped_mv`; −3.42% on natural pictures.
- **The trellis (bite 10):** `AV1ENC_DECIDE_TRELLIS` (4194304). libaom's FP quantizer and `av1_optimize_txb` held
  to its compiled function; −3.73% on natural pictures, −4.11% on soccer, +1.31% on the testsrc2 pan (open).
- **The natural-motion gap measured, and eighth-sample vectors (bite 9):** `scripts/departures.py` gives libaom
  drishti's departures one at a time; `AV1ENC_DECIDE_HP` (2097152), libaom's rule below qindex 128, −1.85%.
- **Intra block copy (bite 8):** `AV1ENC_DECIDE_INTRABC` (1048576). A key frame coded with it too and kept by RD;
  −30.30% on a key frame of repeated icons.
- **Palettes (bite 7):** `AV1ENC_DECIDE_PALETTE` (524288). libaom's screen-content rule and palette search; −27.20% on
  testsrc2 deciding everything.
- **Key frames (bite 6):** an interval, a forced key frame, and `AV1ENC_DECIDE_KEYFRAME` (262144), a scene cut
  decided by the encoder's own RD comparison (ADR 0005); −5.90% on a natural montage.
- **Rate control (bites 3 to 5):** VBR (ADR 0004: rav1e's reservoir plan over drishti's own fitted rate curves), CBR
  (libaom's leaky bucket, a picture that would run the buffer dry coded again) and CQ (a floor). Over 64 pictures,
  VBR and CBR told the clip's length land within 2.3% of the target on natural pictures and 0.5% on synthetic pans,
  and no buffer runs dry at 6 s, 1 s or 250 ms; CBR not told the length runs over, up to +21% on natural pictures at
  a 6 s buffer (bite 5's table).
- **Each picture's qindex (bite 2):** `av1_encoder_set_qindex` and libaom's AOM_Q ladder, measured not to pay:
  `AV1ENC_RC_FIXED` stays the default.
- **The encoder's memory bound (bite 1):** ADR 0003. An encoder grew 1.5 to 28 MB a picture; a clip now settles at a
  fixed footprint by its sixth to eighth picture.

Also in the batch: `make conformance` runs its cases side by side and runs chosen ones alone (63 minutes 16 at a
time where the serial run took 241, every line the same, though that ratio overstates the gain: the runner's entry
says why); CI, silently red from 0.8.9 bite 3, passes again (the encoder suites' OOM sweeps run each encode in a child
process; its later failures and their fix are the CI entry below, and the tag is on `bf42a15`); and the roadmap added
palettes, intra block copy and the natural-motion gap to this batch.

**Found on the way:**
- Bites 3 and 4 measured "natural pictures" on a garbled clip; bite 5 refitted the rate model on the real ones, and
  found CBR's buffer ran dry at real scene cuts.
- A bug shared by encoder and decoder passes every in-process check: the scene cut's gate under-counted intra cells
  (bite 6), and an inter block kept a palette size (bite 7). Only the stream, read back, showed either.
- `aomenc --cpu-used=8` searches no intra block copy, so 0.8.9's synthetic gap was palettes alone (bite 8).
- Eighth-sample vectors gained nothing until each sub-sample stage's best was an RD trial too: drishti's filter
  search had already bought most of what they give (bite 9).
- Self-checks that share the code they check pass the faults they should catch: a refinement check that shared the
  keep (bite 11). Mutation survivors were mostly boundaries no generator reached and decisions an earlier step masks
  (bite 12).

The batch's limits, from the roadmap: no hierarchical GOP and no lookahead; no extended partitions and no block under
8x8; global motion of ROTZOOM models only; the trellis costs +1.31% on the testsrc2 pan, cause open. With every
decision on, drishti takes hundreds to thousands of times aomenc's encode time. 0.8.11 closes the AV1 arc.

**Gates at the cut:**
- `make test`: 61 suites, **40,642** assertions (+3,669 since 0.8.9's 36,973; eight new suites: `av1_enc_rc`,
  `av1_enc_key`, `av1_enc_pal`, `av1_enc_ibc`, `av1_enc_hp`, `av1_enc_trellis`, `av1_enc_wr` and `av1_enc_gm`), in
  780 s.
- `make fuzz`: **7,429** assertions.
- bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` all green; `dist/drishti.cyr` regenerated
  (stamped 0.8.10); all five programs build; no function name is defined twice.
- `make conformance`: **9101 matched / 0 known-gap / 0 regressed / 0 skipped** on the cut tree, in 99 minutes, 16 cases
  at a time (7709 at 0.8.9).

### Fixed — CI (after the cut, in the tagged release): `av1_enc` killed at 300 s, its OOM sweeps forking 7,000 times

CI's Test step failed on 0.8.10's cut (`4b223c2`): `tests/av1_enc.tcyr` was killed at `cyrius test`'s 300-second
limit. Locally it takes 61 s. The Test step's durations across recent runs put it near 80 to 115 s on passing runs, so
it is not slow on every run: it stalls on some.

**Why this suite**: its OOM sweeps (`dr_alloc_sweep`, every allocation failed in turn) made each run in a forked child,
about 7,000 children, and the two largest sweeps (3,401 and 1,660 runs, an 8x8 block deciding every mode and a 16x8
deciding its partition) ran last, after the suite's encodes had grown the process toward 1.4 GB. A fork costs more
the larger the process, and much more on a virtual machine than here. 24 runs here (8 at a time) did not reproduce the
stall, so this is the most likely cause, not a proven one.

**The fix** (`tests/av1_enc.tcyr` only):
- **The sweeps run first**, while the process is small.
- **Each child makes 64 runs** (`EC_BATCH`): about 115 forks in all, and 26 thousand page faults where there were 868
  thousand. A child holds its 64 runs' memory, a few hundred MB.
- **Each child then makes one fault-free run**, which must succeed. This is `dr_alloc_sweep`'s last check (no failed
  run leaves state behind). With one child per run it had become vacuous; now it covers the state each batch's failed
  runs leave in their child.
- **A child stuck past 120 s is killed** (`alarm`), and the sweep reports it instead of hanging until the suite's
  limit.

**Checked:** the suite passes, 457 assertions, in 55 s here. Two canaries on copies of it each fail all seven sweeps:
an op that swallows its allocation failure, and an op that hangs at one allocation, its child killed after 5 s with
the suite still finishing (69 s). CI passed on the tagged commit (`bf42a15`), its Test step in 916 s where passing runs
had taken about 1,100.

**Not changed:** `av1_enc_comp`, `av1_enc_key` and `av1_enc_inter` still fork once per run; they pass on CI (224,
179 and 154 s in the failing run). The failure on `4bb4b63` (913 s, shorter than a passing run) was something
else; its job log would tell what.

### Changed — the acceptance bars re-set to what drishti now measures against aomenc

0.8.9's acceptance holds drishti deciding what it decides (now 32243711: everything but intra block copy and scene
cuts) against libaom 3.15.3's `aomenc --cpu-used=8` and `aomenc --rt
--cpu-used=8`, by BD-rate over qindex 40 to 200, on six natural pictures and six of a panned testsrc2. Its bars were
set some way outside what was measured, 10 to 21 points, "for libaom to move" (the testsrc2 bars replaced here were
bite 7's). Since then bites 7 to 12 closed
what the roadmap's 0.8.10 named, and the bars stopped guarding anything: natural pictures were allowed +25% and
measure +3.77%.

They are now the measured values rounded outward to a multiple of 5:

| clip | against | 0.8.9 | bite 12 | bar was | bar is |
|---|---|---|---|---|---|
| natural pictures | `--cpu-used=8` | +14.79% | +3.77% | +25% | **+5%** |
| natural pictures | `--rt --cpu-used=8` | −29.78% | −36.25% | −15% | **−35%** |
| testsrc2, panned | `--cpu-used=8` | +27.17% | −7.25% | +5% | **−5%** |
| testsrc2, panned | `--rt --cpu-used=8` | −60.45% | −70.84% | −55% | **−70%** |

The aomenc held to is a fixed libaom, so the margin only has to cover drishti, and a libaom upgrade re-measures the
bars. A change to drishti that costs it a point or two against aomenc now fails `make conformance`. This was the
roadmap's last 0.8.10 item.

**Checked:** the four cases pass, run alone. A copy of the script with one bar set past its measurement (testsrc2
against `--rt` at −71, measured −70.84) fails it: "REGRESSED (BD-rate -70.84%, not at most -71%)".

### Added — 0.8.10 bite 12: global motion — libaom's estimate, coded, and every GLOBALMV block warped by it

Bite 9 measured this last of the departures it named. Given back to a libaom that departs as drishti does, global
motion is worth −1.16% BD-rate on average over six natural clips, and −3.66% on a bus pan. drishti has decoded
global motion since 0.7, and its header writer codes every model type, but its encoder coded the identity.

**The estimate** (`AV1ENC_DECIDE_GM`, 16777216; "everything" is now 33554431; new module `src/av1_enc_gm.cyr`,
`av1_egm_*`). The spec decides no global motion: a frame header codes a model for each reference (5.9.24), and every
GLOBALMV block of 8x8 or more off a reference whose model is ROTZOOM or AFFINE warps by it (7.11.3.1). With the bit,
each inter picture's models are libaom's good quality speed 6 estimate, by DIS optical flow (its default method):
- **The pyramid** (`aom_dsp/pyramid.c`): the luma at 8 bits, each level half the last by `down2_symeven`.
- **The corners** (`corner_detect.c`, `third_party/fastfeat`): FAST-9 on level 2 at barrier 18, with non-maximum
  suppression, at most 4096 kept by score.
- **The flow** (`disflow.c`): a field of one vector per 8x8 patch, refined from the coarsest level down to level 1
  (Sobel gradients, a 2x2 solve, at most 4 steps), upscaled level to level; then each corner's vector, interpolated
  from the field and refined on level 0, gives its correspondence.
- **The model** (`ransac.c`): ROTZOOM by RANSAC over the correspondences: 20 trials of two points, an inlier within
  1.25 samples, the best refitted on its inliers up to 5 times.
- **The test** (`global_motion.c`, `global_motion_facade.c`): the fit rounded to the coded precision, kept only where
  it warps and is more than a translation, and where the warp's SAD over the 32x32 blocks holding its inliers is
  under 0.65 of the identity's, with that ratio times the parameters' rate under 20000.
- **The references**: the inter decision's references (each frame once), nearest first, at most two, stopping after
  one that keeps no model, as libaom does for a frame no ARF boosts. A kept model is coded on that reference. Its rate
  is counted against the identity, the `PrevGmParams` of drishti's inter frames, which code no primary reference
  frame.
- **Once a picture**: estimated on the first header built for an inter picture, and set on every header built for it
  after that (the rate controller's recodes). Nothing is kept by RD: libaom keeps a model on its error advantage, and
  each block chooses GLOBALMV, warped by it, or not, by RD as it chooses every mode.

**The arithmetic** ([ADR 0006](docs/adr/0006-global-motion-libaoms-estimate-in-ieee-doubles.md)). libaom
computes the flow, the fits and the ratio in IEEE doubles, and so does drishti now, for the first time, in libaom's
order of operations with Cyrius's f64 builtins. These are IEEE's correctly rounded operations, probed: `f64_round` is
`rint` (half to even), `f64_floor` is `floor` on infinities, NaN and −0 too, and `f64_to` truncates. libaom's
`-std=c11` build contracts no multiply-add. Outside int32's range, which no real fit reaches, libaom's x86 build makes
a double INT32_MIN and wraps its int32 subtraction; drishti does the same, explicitly. No operation used depends on
the platform, so a stream drishti encodes is the same on any machine.

**Held to libaom.** `scripts/refs/gm_ref.py` transcribes every stage, and `--libaom` holds each to libaom's own
compiled code (`scripts/refs/gm_libaom.c`, run with `AOM_SIMD_CAPS_MASK=0` so every dispatched function is its C
version):
- `disflow.c` is included to reach its static steps;
- `gm_get_params_cost`'s text is extracted from the facade and compiled;
- the rest is called in `libaom.a`.

All of it is equal, every double to the bit:
- 13 pyramids, stripes among them, whose filter sums fall below 0;
- 12 FAST images (2,691 corners, plateaus with equal scores among them);
- 31 whole estimates (1,756 correspondences): 8 on consecutive pictures of natural clips, 4 translations of up to 62
  samples that reach the flow's clamps, and 2 turns whose fits do not warp;
- 5 capped corner lists, two crafted from isolated blocks so the cap falls exactly at a score bucket;
- 9 segment maps, among them a block of exactly 256 inliers, where libaom's byte count wraps to 0;
- 265 RANSAC runs: 40 with residuals packed about the inlier radius, 5 exactly on it, pure noise, and three-quarters
  outliers;
- 300 conversions: NaN, the infinities and int32's bounds exactly among them.

Deliberate faults in the transcription each turn it red: the filter, the suppression, the inlier test (both ways and
non-strict), the kernel, the step threshold, the trial and refit counts, the thresholds, the cost, the LCG, the wrap
and the cap.

**Measured** (deciding what the acceptance gate decides, 32243711 against 15466495, qindex 40 to 200, BD-rate):

| clip | global motion | libaom's global motion (bite 9, given back) |
|---|---|---|
| trees, 176x144, six pictures (the acceptance clip) | −1.20% | −1.09% |
| bus, 352x288, four pictures | −2.78% | −3.66% |
| soccer, 352x288, two pictures | 0.00% (no model kept: the streams are the same) | 0.00% |
| testsrc2 panned, 176x144, six pictures | −0.55% | — |
| the acceptance clip's first picture turned and zoomed more each picture, six pictures | −14.69% | — |

On the bus at qindex 120 the inter frames take 4.6% fewer bytes (11,139 against 11,671) at 0.6% less squared error.
Five models are kept for the three inter frames, and 6,032 cells are warped by them.

**Conformance.**
- **A new clip, `_zoom`**: the natural picture again and again, each copy turned 0.006 radians more and zoomed 1.2%
  more (ffmpeg `loop`, `rotate`, `zoompan`): a camera's global motion.
- **Eleven cases on it**: the bit alone (every block GLOBALMV, warped by the model); with the motion search,
  references and partitions; every format and depth; an odd size; 128-sample superblocks; lossless; eighth-sample
  vectors; everything a natural picture takes (31719423) at 176x144 and 352x288; and VBR, whose recodes keep the
  picture's models.
- **What a case must show**: with the bit, models kept, coded and read back. enc-check counts the frames that code a
  model and the GLOBALMV cells they warp from the decoder's reading of the stream, and no more frames may code one
  than models were kept. Without the bit, nothing may be estimated. Every stream decodes in aomdec and dav1d to
  drishti's reconstruction.
- **Three RD cases** hold global motion against everything without it: natural pictures, bar −1 (measured −1.20); the
  testsrc2 pan, which may not cost (bar 0, measured −0.55); and a new `rdcase` KIND, 420nz, the turned and zoomed
  natural picture (bar −10, measured −14.69).
- **The acceptance cases** decide everything with it (32243711).
- **A filter rule**: a case at qindex 120 deciding everything was refused by bite 4's filter rule. On the zoom no
  block takes a smooth or sharp filter from qindex 100 up, so the case is at qindex 80.

**Tests.** `tests/av1_enc_gm.tcyr` (430 assertions):
- **Known answers**: the script prints every stage's known answer over inputs the suite generates the same way (the
  texture, noise, stripes, the crafted corner pictures, the RANSAC, conversion and segment-map cases), and the suite
  holds the Cyrius to each, every double's bits included.
- **Decisions tested directly**: the warp error's strict early-out, the selection threshold's rounding, forcing
  ROTZOOM and the keep test.
- **The encoder**, on a zooming, turning clip:
  - models are estimated against libaom's references (1, then 2: 3 estimates), each kept;
  - picture 1's model is coded on LAST_FRAME and nowhere else;
  - the stream codes exactly the models kept;
  - a repeated picture stops at its nearest reference;
  - a header built again for a picture carries its models;
  - every format, depth and superblock size decodes to its reconstruction;
  - without the bit, nothing is estimated.

The eight suites that pinned the decide bound now pin 33554432.

**Mutation.** 95 mutants, each built in a copy of the tree of its own (the runner never touches the live tree), and
93 killed. The first run killed 67. Its survivors were test gaps of two kinds:
- **Boundaries the generators never reached**: the downsampler's negative sums, the flow's clamps, RANSAC's trial
  count, refits, ties and minimum, NaN and int32's exact bounds, the uint8 wrap, an unwarpable fit, and the
  references libaom's rule tries.
- **Decisions an earlier one masks**: the warp error's early-out makes the advantage test nearly redundant, and
  forcing ROTZOOM only matters at a x.5 parameter. Each is now a function of its own, tested at its boundary.

Two survive and are equivalent: the recentring test `2r <= sn` against `<`, where `sn` is odd; and the zero-error
check, whose division by zero gives an infinite or NaN ratio that fails the test anyway.

**Gates:**
- `make test`: 61 suites, 40,642 assertions (+430: the new `av1_enc_gm`), in 775 s. Alone, `av1_enc_gm` runs in 32 s
  at a peak of 0.13 GB.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance`: 9101 matched / 0 known-gap / 0 regressed / 0 skipped, in 106 minutes, 16 cases at a time.
  Against bite 11's 8915: +63 for the eleven global motion cases (51 frames, 11 summaries and a lossless check) and
  +123 for the three RD cases (4 new curves, 120 frames, and 3 summaries). The acceptance cases reuse those curves.
  Every global motion case kept models, coded them, and warped GLOBALMV blocks by them: from 3 models in 2 frames
  (lossless) to 21 in 11 (VBR).
- **Encode time**: the acceptance clip (6 pictures, qindex 120, deciding everything) takes 234.5 s with global motion
  and 235.6 s without. The estimate's cost is lost in the RD search's, and 8 of its 9 estimates keep a model.

### Added — 0.8.10 bite 11: a local warp's NEWMV refined — libaom's av1_refine_warped_mv

Bite 9 measured this third on the list of what drishti's inter frames of natural pictures lack: given back to a
libaom that departs as drishti does, −1.41% BD-rate on average over six natural clips, −3.32% on the acceptance clip.

**The refinement** (`AV1ENC_DECIDE_WARP_REFINE`, 8388608, with the motion modes; "everything" is now 16777215). The
spec decides no vector: a NEWMV block's `Mv[ 0 ]` is whatever the encoder codes, and a LOCALWARP block's decoder fits
its model to the block's samples at that vector (7.10.4: which samples it keeps depends on the vector; 7.11.3.8). With
the bit, a NEWMV candidate whose own local warp fits is tried warped at its own vector, as before, and again at the
vector libaom's good quality moves it to (`av1/encoder/mcomp.c` `av1_refine_warped_mv`, called by `rdopt.c`
`motion_mode_rd` before it builds the warped prediction):
- **The search**: from the candidate's vector, each step goes to the cheapest of the diamond's four neighbours that is
  strictly cheaper than where the search stands, one eighth sample away (a quarter without
  `allow_high_precision_mv`), skipping the neighbour the last step came from, for at most 8 steps
  (`WARP_SEARCH_DIAMOND` and `warp_search_iters` 8, libaom's from speed 5).
- **The weight**: libaom's `compute_motion_cost`. For each vector the block's samples are selected and the model fitted
  as the decoder would; a vector whose model the decoder would not warp with is never weighed. Its weight is the
  variance of the block's luma, warped by the decoder's own code, against the source (libaom's
  `aom_[highbd_]variance`), plus libaom's `mv_err_cost`: the vector difference's rate times `error_per_bit` (Max(
  rdmult >> 6, 1)), Round2 by 14. The rate is the estimator's cost of the symbols `av1_write_mv` codes, under the tile's
  CDFs as they stand (libaom uses its frame-start tables).
- **The limits**: libaom's subpel vector limits (`av1_set_mv_limits` at the encoder's border, the superblock width +
  32, then `av1_set_subpel_mv_search_range`).
- **Kept by RD**: libaom keeps the refined vector wherever the search moved. drishti trials it beside the unrefined
  one and keeps whichever costs less, as it does every candidate. A refined vector a NEWMV candidate already has, or the
  predictor itself (a NEWMV that codes no difference: libaom skips it too), is not tried again.
- The variance counts only the block's samples inside the visible picture; libaom's source is extended past its edges.

**Held to libaom.** `scripts/refs/warp_refine_ref.py` transcribes the loop, the variance, the limits and
`mv_err_cost`, and `--libaom` holds each to libaom's own code (`scripts/refs/warp_refine_libaom.c`):
- the loop's text and `mv_err_cost`'s, extracted from `ref/aom/av1/encoder/mcomp.c` and compiled, with only the
  cost and `av1_find_projection` reading the case's table;
- the variance functions from `ref/aom-build/libaom.a`, the limits from `mcomp.h`.

3000 searches (random weight tables with unfit models, binding limits and ties, with and without high precision), 601
variances (every block size a local warp takes, 8 / 10 / 12 bits, and one whose rounding libaom clamps from −1 to
0), 2500 limits (500 on frames to 6000 samples, where `MV_UPP − 1` binds) and 2000 rates' costs: all 8101 equal.
Deliberate faults in the transcription (the 10-bit rounding, the border, a non-strict comparison, the rate's shift,
the clamps) each turn it red. A wrong neighbour mask does not: the mask only skips the vector the search just left,
which cannot be cheaper, so it changes only how many vectors are weighed, which the suite pins.

**Measured** (deciding everything, 15466495 against 7077887, qindex 40 to 200):

| clip | with the refinement | libaom's refinement (bite 9, given back) |
|---|---|---|
| trees, 176x144, six pictures (the acceptance clip) | **−3.42%** | −3.32% |
| bus, 352x288, four pictures | −0.32% | −0.33% |
| soccer, 352x288, two pictures | −0.42% | −0.22% |
| testsrc2 panned, 176x144, six pictures | −0.11% | — |

drishti gains what libaom gains on every clip measured. At qindex 120 on the acceptance clip the inter frames take
7.9% fewer bytes (5,174 against 5,620) at 0.6% more squared error, and the encode takes 5% longer. 9,205 refinements
ran there, 7,799 moved, 4,954 refined candidates were trialled and 744 decisions took one.

**Conformance.**
- Eleven cases: the refinement on natural pictures alone, with eighth samples (q60), in every format and depth, an odd
  size, 128-sample superblocks, lossless, without high precision (q160), everything a natural picture takes
  (14942207: it codes no palettes, intra block copy or scene cut, and a case deciding palettes must code one),
  everything (on the icons pan), and VBR. A case with the bit must have refined vectors that moved, trialled
  them and had decisions take them, or it would prove nothing. A case without it must not have refined. No case may
  start or end a refinement at a vector whose warp the decoder would not take (enc-check's new `WARPREF ... unfit=`,
  0 everywhere). Every stream decodes in aomdec and dav1d to drishti's reconstruction.
- Two RD cases hold the refinement against everything without it: natural pictures have a bar of −2.5% (measured
  −3.42%), and the testsrc2 pan may not cost (bar 0, measured −0.11%). The acceptance cases decide everything with
  it (15466495).

**Tests.** `tests/av1_enc_wr.tcyr` (82 assertions):
- The script's searches, variances, limits and rates, drawn by the same generator, held to its totals and first cases.
- `av1_enc_wr_won`, which tells a refined decision from the rest, on built records.
- Encodes of a texture zoomed and turned, at q60 (eighth samples) and q160 (quarters), under the decision checks
  (`Av1_Enc_Mm_Verify`). No candidate, refined or not, may cost less than the decision. Each weight must be its
  variance plus its rate's cost. The rate must be weighed against the predictor the writer codes the difference
  against. The refined candidate is trialled by the check itself, not through the code that keeps it: the first form of
  the check shared it, and a fault that never kept a refined candidate passed. In every format, depth and both
  superblock sizes the refinement trials candidates and the streams decode to their reconstruction. Without the bit, or
  without the motion modes, nothing is refined.

The seven suites that pinned the decide bound now pin 16777216. 44 mutants, 36 killed. The first run killed 24. Its
survivors showed tests that could not see the clamps (no frame tall enough for `MV_UPP`, no variance the rounding
takes below 0), the rate term's arithmetic, a gate the search should never meet, which reference a known vector
belongs to, and the self-check sharing the keep. The rate is now its own function held to libaom, and the
unfit count is new. Eight survive: four are equivalent (the 128-sample superblock's border never binds; an empty
sample set cannot follow a start that had samples; the estimator's cost needs no restoring, every trial resets it; a
known vector tried again is an identical trial), one changes only a tie no encode meets, one is libaom's skip of a
zero-difference NEWMV (an RD-only choice), one is a model that stops fitting one eighth sample from a fitting one
(never met by the suite's encodes; the conformance gate's unfit count would refuse it), and one is the self-check line
itself, which a separate fault shows firing (71 and 12 failed checks).

**Gates:**
- `make test`: 60 suites, 40,212 assertions (+82: the new `av1_enc_wr`), in 750 s. Alone, `av1_enc_wr` runs in 12 s
  at a peak of 0.06 GB.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance`: 8915 matched / 0 known-gap / 0 regressed / 0 skipped, in 81 minutes, 16 cases at a time. Against
  bite 10's 8777: +76 for the eleven refinement cases (64 frames, 11 summaries and a lossless check) and +62 for the
  two RD cases (2 new curves, 60 frames, and 2 summaries). The acceptance cases reuse those curves. Every refinement
  case refined, moved, trialled and took refined vectors: at least 3 decisions (12 bits, 128-sample superblocks), at
  most 267 (VBR). The RD cases: −3.42% against the −2.5 bar, −0.11% against 0. The acceptance: natural pictures +5.10%
  against `aomenc --cpu-used=8` (bite 10 +8.55%) and −35.44% against `--rt` (−33.49%); testsrc2 −6.72% (−6.68%) and
  −70.59% (−70.76%).

### Changed — `make conformance` runs its cases side by side, and runs chosen ones alone

A bite's full gate took three to four hours, because `scripts/conformance.sh` ran 882 steps one after another on one
core. Cases could not run side by side: every case writes the same fixed paths (`build/conformance-input.ivf`,
`build/enc-input.yuv`, `build/enc-out.ivf`, ...), which the harness programs read and write relative to their
working directory. Now:
- **`CONFORMANCE_JOBS=N`** runs N cases at a time; the default is the core count. Case K runs in a directory of its
  own, `build/conformance/par/cK`: its own `build/` with the harness programs and the vector cache linked in, its own
  `$WORK`, and the repository's other top-level entries linked. `CONFORMANCE_JOBS=1` runs every case in the script's
  own shell, in order, as before.
- **The output is a serial run's.** Each case writes to a file of its own; the files are printed in the script's
  order as the cases before them finish, and each case's counts are added then. A token pipe holds the number of
  cases running to N.
- **What the cases share is handled explicitly.** `rdcase` reuses an earlier case's RD curve. The curves are now files
  (`build/conformance/rd-memo`, emptied every run) instead of a shell array, and a case waits for the case that
  computes a curve it reuses. The OOM section, the generated corpus and the committed reproducers' header group run
  in the script's shell, in order (`M`), because they carry state from step to step. The header writers' "generated
  this run" group and census wait for every case before them (`B`), and read the streams those cases wrote in their
  own directories (one per name, the latest case's, as a serial run's later case overwrites an earlier one's).
- **`CONFORMANCE_ONLY=<ERE>`** runs only the cases whose name matches; the summary counts only those. A case's name is
  its function and arguments, as **`CONFORMANCE_LIST=1`** prints them (under the section lines, running nothing). A
  filter that matches nothing fails, and a filter that is no valid extended regex is refused. This replaces the
  scratch runner that ran chosen cases alone.
- **A case that does not finish fails.** A case whose shell exits part way (an unbound variable stops a serial run
  there) is REGRESSED, and so is one whose process dies without its exit trap; neither keeps the counts it had.
- **Timeouts are hang guards, not speed bars.** With N cases at a time each case runs slower, so in a parallel run every
  timeout is three times longer.
- Ctrl-C stops every case, not only the script's own shell.
- **Fixed: without libaom, the inter frame encoder's sections vanished from the count.** The skip path lists every case
  that needs libaom, so that a machine without it reports them skipped. Seven lists added since 0.8.8 (inter frames,
  key frames, palettes, intra block copy, eighth-sample vectors, the trellis, the warp refinement) were missing from
  it. A run with aomenc and aomdec hidden from PATH now reports them skipped and exits 2.

Checked before the full runs: on filtered subsets (the committed reproducers, refused streams, memory bound and header
group; two RD cases sharing a curve; the generated corpus, two dimension cases, the writer streams and the header
tail) a run 16 at a time printed exactly what a serial run printed. Canaries in a copy of the script were caught: a
wrong md5 (REGRESSED in both modes), a case dying on an unbound variable (the serial run stops; the parallel case is
REGRESSED and its counts dropped), a case killed outright, a filter matching nothing, an invalid regex and a bad job
count.

**The full comparison**, on an export of bite 10's commit (`85509f7`), the two runs one after the other: the old
script, serially, then the new one, 16 cases at a time. The two logs are identical but for the last line, the wall
time: 1,820 lines, 8777 matched / 0 known-gap / 0 regressed / 0 skipped. The serial run took 241 minutes and the
parallel one 63. The ratio overstates the gain, because the serial run shared the machine with bite 11's tests for
part of the time. Bite 9's serial run of fewer cases, on a quiet machine, took 184. The 63 minutes are one chain of
RD cases, timed from the case directories. It starts at minute 4, where the curve deciding everything as bite 9 did
on natural pictures takes 42 minutes, its five points coded one after another. Bite 10's curve beside it then takes
17 minutes, and the acceptance cases reuse that curve. `rdcase` computing a curve's points as cases of their own would
shorten it.

### Added — 0.8.10 bite 10: the trellis — each transform block's levels optimized by RD, libaom's av1_optimize_txb

Bite 9 measured the trellis first on the list of what drishti's inter frames of natural pictures lack: given back to a
libaom that departs as drishti does, −2.86% BD-rate on average over six natural clips, −2.70% on the acceptance clip.

**The trellis** (`AV1ENC_DECIDE_TRELLIS`, 4194304; "everything" is now 8388607; new module
`src/av1_enc_trellis.cyr`). The spec decides no level. With the bit, every transform block of every frame but a
lossless one is quantized as libaom's good quality does it: to the nearest level (its FP quantizer, dead zone and
rounding half a step; drishti's quantizer at factors 64 / 64), then each level optimized by `av1_optimize_txb`
(`av1/encoder/txb_rdopt.c`). Backwards through the scan, each level is kept, lowered by one, or (while at most two
nonzero levels follow) made the new last level; a block left with at most two may become all_zero. Each choice is
libaom's RD at its trellis multiplier (good quality's `plane_rd_mult`, sharpness 0, no quantizer matrix). Every symbol
is costed by drishti's estimator against the tile's CDFs as they stand, at the decoder's contexts.
- **Where it runs**: in every RD trial and in the final coding, so the search weighs the levels the trellis leaves.
  libaom's speed 6 runs it only on each block's winning mode and final coding (its mode evaluation skips it). Measured
  in drishti, that arrangement is worse: −1.54% on the acceptance clip against −3.73%.
- **The contexts**: the trellis weighs all_zero and dc_sign at the contexts the decoder will use, which depend on the
  transform blocks coded before, in the same block too. A residual pass quantizes all of a block's transform blocks
  before its symbol pass codes any, so the trellis reads the tile's context arrays through an overlay of what the pass
  has quantized so far. The overlay never writes the tile's arrays, so a mistake in it can cost rate but cannot make
  the stream misread. The symbol writer checks it: as it codes each block the trellis optimized, it computes the
  contexts itself and counts any that differ (`enc-check`'s new `TRELLIS ... ctx_bad=`; 0 in every encode). The luma
  type search now puts the contexts back before quantizing each candidate, not after (the same stream without the
  trellis).

**Held to libaom.** `scripts/refs/trellis_ref.py` transcribes `av1_optimize_txb` operation for operation, libaom's
lowered-level difference tables included, over the spec's scans and context tables parsed from `build/spec-dl`.
`--libaom` holds that transcription to libaom's own compiled function (`scripts/refs/trellis_libaom.c`, linked against
`ref/aom-build/libaom.a`): on 3000 random blocks, levels, eob and rate are all equal. Those blocks cover every size,
every type a size codes, both plane types, intra and inter, 8 / 10 / 12 bits, random CDFs, and decaying, flat and
exactly-coded spectra. The rate also equals libaom's own `av1_cost_coeffs_txb` of the levels left, and every scan drawn
equals `get_scan`'s. The check first caught a fault in the script: `Coeff_Base_Pos_Ctx_Offset` is written with
`SIG_COEF_CONTEXTS_2D`, and a digits-only parse read it as 2, 2, 5, 2, 10. Every 2D block agreed with libaom and nearly
every 1D one did not. A deliberate change to the multiplier, or to how many levels the eob may move past, turns the
check red.

**Measured** (deciding everything, 7077887 against 2883583, qindex 40 to 200):

| clip | with the trellis | libaom's trellis on the clip |
|---|---|---|
| trees, 176x144, six pictures (the acceptance clip) | −3.73% | −3.16% (−2.45% in drishti's frame structure) |
| bus, 352x288, four pictures | −3.25% | −3.05% (given back, bite 9) |
| soccer, 352x288, two pictures | −4.11% | −3.33% (given back, bite 9) |
| testsrc2 panned, 176x144, six pictures | **+1.31%** | −0.27% (−0.76% in drishti's frame structure) |

Encode time is up 0% to 7%. On the acceptance clip, the parts measured apart: the trellis started from the dead-zone
quantizer −2.79%, the nearest-level quantizer alone +7.28%.

**The testsrc2 pan costs, and that is not explained.** On natural pictures drishti gains more than libaom does; on the
synthetic pan libaom's trellis gains and drishti's loses. The function is libaom's, block for block, so the difference
lies in how drishti's encoder meets that content. Most of the loss is chroma: at qindex 120 the stream is the same size
and U and V each lose 0.45 dB, Y 0.14 dB. Neither libaom's speed-6 arrangement (+0.66%) nor the dead-zone start
(+2.41%) recovers it, and libaom treats screen content no differently in its trellis. Against
`aomenc --cpu-used=8`, testsrc2 stays far inside its bar (the acceptance cases' values come with the next full
`make conformance`; see Gates).

**Conformance.**
- Eleven trellis cases: the trellis alone, with motion and references, in every format and depth, an odd size,
  128-sample superblocks, lossless, qindex 160, the decisions that move the contexts within a block (the luma type
  search, both partition searches), everything (8388607, on the icons pan), and VBR on natural pictures. A case with
  the bit must have run the trellis and lowered levels, or it would prove nothing. A case without the bit, or a
  lossless one, must not have run it. Every block it optimized must be coded at the contexts it assumed.
- Two RD cases hold the trellis against everything without it. Natural pictures have a bar of −3% (measured −3.73%),
  which refuses the dead-zone start and the final-pass-only arrangement. The testsrc2 pan has a cost bound of +2%
  (measured +1.31%). The acceptance cases decide everything with the trellis (7077887).
- Every case was run alone before the full run (bite 9's lesson). That also showed the scratch case runner needs the
  script's `VBR_TOL_BP`.

**Tests.** `tests/av1_enc_trellis.tcyr` (153 assertions):
- 400 blocks drawn by the reference's generator, held to libaom's answers: the totals, and the first 24 one by one.
- The exact rate on every block: the trellis's count equals the symbol writer's.
- The overlay against the writer's own context functions over 2000 random blocks, many past the plane's edge.
- The bit: on key and inter frames, never without it, never lossless; the inter frames' inter blocks at the inter
  multiplier.
- The contexts exact under every decision set, format, depth and superblock size.

The six suites that pinned the decide bound now pin 8388608. 42 mutants: the first run killed 36. Two survivors showed
gaps in the generator (a last level of 2 was never drawn, nor a coefficient coded exactly); two more showed gaps in the
encoder checks (the all_zero context at the plane's edge; inter blocks at the intra multiplier). After the generator's
flat and exact modes, a direct test of the overlay, and inter-call counts, 40 are killed. One is equivalent (the
overlay's level sum capped at 15: the contexts only ask whether it is 0, at most 3, or more). One is held by
`make conformance`: the dead-zone quantizer under the trellis, −2.79% against the natural bar of −3.

**Gates:**
- `make test`: 59 suites, 40,130 assertions (+153: the new `av1_enc_trellis`), in 707 s. Alone, `av1_enc_trellis`
  runs in 45 s at a peak of 0.15 GB.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance` (run in full the session after, on an export of this commit): 8777 matched / 0 known-gap /
  0 regressed / 0 skipped, in 241 minutes (on a machine also running bite 11's tests and mutation runs for part of
  it, so the time overstates). Against bite 9's 8639: +76 for the eleven trellis cases (64 frames, 11 summaries and a
  lossless check); +62 for the two RD cases (2 new curves, 60 frames, and 2 summaries); the acceptance cases reuse
  those curves. The trellis RD cases: −3.73% against the −3 bar, +1.31% against the +2 bound. The acceptance:
  natural pictures +8.55% against `aomenc --cpu-used=8` (bite 9 +12.53%) and −33.49% against `--rt` (−31.35%);
  testsrc2 −6.68% (−8.01%) and −70.76% (−71.40%).

### Added — 0.8.10 bite 9: the natural-motion gap measured on libaom, and eighth-sample motion vectors

At 0.8.9's acceptance drishti's inter frames of natural pictures trailed `aomenc --cpu-used=8` by +5% to +18% BD-rate,
with key frames at parity and the frame structure ruled out. The roadmap asked for the gap to be measured before
anything was closed: libaom put through drishti's departures one at a time.

**The measurement** (`scripts/departures.py`, with `scripts/departures-libaom.patch`). libaom's good-quality speed 6
(what `--cpu-used=8` codes) is run with each departure from it that drishti has. Six departures are aomenc flags: no
global motion, no temporal MVs, no extended partitions, no 4x4 blocks, no dual filter, no trellis. Three are switches
the patch adds to a copy of ref/aom: quarter-sample vectors only, `TX_MODE_LARGEST` on inter frames, and a local
warp's NEWMV not searched again. Each is scored as `make conformance` scores, on six natural clips from the published
corpus (the acceptance clip, trees at 352x288 and over 30 pictures, a bus pan, a still hallway, soccer). The patched
build codes within 0.11% of the system's aomenc 3.15.3.
- **The departures are most of the gap.** With all of them at once, and drishti's frame structure, libaom codes the
  acceptance clip +12.22%; drishti is +14.80%, so +2.66% is left between drishti and that libaom. The frame structure
  alone is −0.13% there, as 0.8.9 found, but +38% on the still hallway, where an alt-ref frame pays.
- **What closing each would be worth.** This is the encoder with every departure, given one tool back (BD-rate; mean
  over the six clips):

| given back | the acceptance clip | trees 352x288 | trees, 30 pictures | bus | hallway | soccer | mean |
|---|---|---|---|---|---|---|---|
| trellis (coefficient optimization) | −2.70% | −2.52% | −1.57% | −3.05% | −3.98% | −3.33% | −2.86% |
| eighth-sample vectors | −2.58% | −2.51% | −0.70% | −2.72% | −3.14% | −2.07% | −2.28% |
| a local warp's NEWMV searched again | −3.32% | −3.53% | −1.31% | −0.33% | +0.24% | −0.22% | −1.41% |
| global motion | −1.09% | +0.16% | −0.69% | −3.66% | −1.69% | 0.00% | −1.16% |
| inter blocks' transform size | −0.33% | +0.71% | −1.46% | −0.25% | −0.37% | +0.10% | −0.27% |
| temporal MVs | −0.84% | −0.18% | −0.12% | −0.58% | +0.21% | +0.03% | −0.25% |
| extended partitions, 4x4 blocks, the dual filter | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |

  The last three are worth exactly nothing here: libaom's speed 6 never uses them on these clips. Nor does it search
  OBMC or wedges, so a NEWMV not searched again for them is no departure from it. drishti's two-start pattern search
  is not separable on libaom: libaom's speed 6 already searches whole samples with an eight-point pattern
  (`DIAMOND`). What differs is detail no switch isolates, namely the start points, drishti's ±3 window, and SAD of the
  8-tap prediction against libaom's variance of a 4-tap one. It is inside the +2.66%.

**Eighth-sample vectors** (`AV1ENC_DECIDE_HP`, 2097152; "everything" is now 4194303), the second on the list and the
smallest to close:
- **The frame's rule** is libaom's: an inter frame codes `allow_high_precision_mv` when its `base_q_idx` is below 128
  (`mv_prec.c`, `HIGH_PRECISION_MV_QTHRESH`), frame by frame under rate control too. At good quality libaom replaces
  the rule with a learned one over the last frame's vectors (`get_smart_mv_prec`), which chose exactly what the
  qindex rule chooses on all six clips.
- **The motion search** takes an eighth-sample step after the quarter-sample one, and its rate estimate counts the
  eighth bit of each non-zero component.
- **The half- and quarter-sample bests are NEWMV trials of their own**, each where it is none of the vectors before
  it. With the eighth-sample vector alone, eighth-sample vectors gained nothing deciding everything: −0.12% on the
  acceptance clip, the inter frames' bytes at q80 +0.2%. A bisect over the decide bits named the filter search, which
  chooses each block's filter (regular, smooth or sharp) by RD: without it, eighth-sample vectors cut the inter
  frames' bytes at q80 7.8% (at +1.1% error); with it, nothing. The search weighs SAD against estimated bits, so a
  finer vector a little cheaper there is often dearer in the trial, and OBMC and local warp take the same vector. On
  the acceptance clip the quarter-sample best as a trial gave −0.87%, the half-sample best −1.04%, both −1.85%.

**Measured on drishti** (deciding everything, 2883583 against 786431, qindex 40 to 200):

| clip | with eighth-sample vectors | on libaom (given back, above) |
|---|---|---|
| the acceptance clip (trees, 176x144, six pictures) | −1.85% | −2.58% |
| soccer, 352x288, two pictures | −1.53% | −2.07% |
| bus, 352x288, four pictures | −1.53% | −2.72% |
| testsrc2 panned, 176x144, six pictures | −0.10% | — |

drishti gains less than libaom: its filter search still buys some of what eighth samples give, where libaom's speed 6
skips the filter search on most frames. Against `aomenc --cpu-used=8` the acceptance moves to natural +12.53% (from
+14.80%), against real-time speed 8 −31.35%, testsrc2 −8.01% and −71.40%. The bars stand. Against libaom with every
departure, drishti is now +0.77% on the acceptance clip (from +2.66%).

**Conformance.**
- Ten eighth-sample cases, in every format, lossless, 128-sample superblocks, an odd size, a qindex of 160, deciding
  everything (on the icons pan, whose key frame codes block copies), and VBR on natural pictures, whose qindex runs
  from 70 to 171. Each frame's `allow_high_precision_mv` is held to the rule as the vector probe reads it (a new
  `allow_high_precision_mv` line). A case that allows eighth samples must code some (`enc-check`'s new `hp` /
  `eighth`), and one that allows none reads none.
- Two RD cases hold eighth-sample vectors against every decision without them: natural pictures at −1.5% (measured
  −1.85%; without the half-sample trial −0.87%, without the quarter-sample trial −1.04%, without both −0.12%, each
  refused) and the testsrc2 pan at 0 (measured −0.10%). The acceptance cases decide everything with them (2883583).
- `rdcase` now reuses drishti's curve for either of its configurations when an earlier case of the run encoded it,
  not only for the second. Twenty-two curves (560 frames) an earlier case had already encoded were encoded again; the
  run now judges each once, so its matched count falls by those streams.

**Tests.** `tests/av1_enc_hp.tcyr` (61): the rate estimate by hand from 5.11.32; the rule at its edge (127 and 128,
without the bit, the key frame, a qindex moved between pictures); at 128 and above the stream without the bit byte for
byte; eighth-sample answers by construction, found by every block, and none without the bit; every format, depth and
superblock size. The five suites that pinned the decide bound now pin 4194304. 19 mutants: 12 killed; 3 equivalent
(the `force_integer_mv` guard, which no inter frame here sets; the quarter-sample trial's high-precision check,
without which the quarter-sample best is the vector; the half-sample trial's dedupe, a tie keeping the earlier); 4
held by `make conformance` and checked there — no quarter-sample trial, no half-sample trial and the half-sample best
taken from the quarter step by the natural RD case's bar (variants measured −1.04%, −0.87% and −0.87%), and the
half-sample trial without its high-precision check by bite 3's motion-only md5 anchor (its stream differs).

**Gates:**
- `make test`: 58 suites, 39,977 assertions (+61: the new `av1_enc_hp`), in 658 s. Alone, `av1_enc_hp` runs in 2 s
  at a peak of 0.13 GB.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance`: 8639 matched / 0 known-gap / 0 regressed, in 184 minutes. Against bite 8's 9066: +71 for the ten
  eighth-sample cases (60 frames, 10 summaries and a lossless check); +92 for the two RD cases (3 new curves, 90
  frames, and 2 summaries); −30 because the acceptance cases now reuse those curves; −560 for the 22 curves no longer
  encoded twice. The full run refused two of the cases as vacuous, and the gate was right both times. The 72x40 pan
  moves whole samples and coded no eighth-sample cell even at qindex 60, so that case is now natural pictures (412
  eighth-sample cells). The case deciding everything coded no block copy on the testsrc2 pan, so it is now the icons
  pan (2468 copy cells, 84 eighth-sample cells). Both replacements then ran alone, every frame equal to aomdec's and
  dav1d's. Nothing runs after their section, so the 8639 is the full run's 8628 plus their 11.

### Added — 0.8.10 bite 8: intra block copy — a key frame coded with it too and kept by RD, each block's vector by RD

drishti has decoded intra block copy since 0.8.4 and now codes it. A key frame on screen content may copy blocks from
the part of itself already coded, at a whole-sample displacement vector (DV); `allow_intrabc` then turns the frame's
deblocking, CDEF and loop restoration off, so whether a frame uses it is a choice for the whole frame.

**The frame's choice** (`AV1ENC_DECIDE_INTRABC`, 1048576; "everything" is now 2097151). The sequence lets each frame
choose its screen content tools, as with palettes. A key frame is tried with intra block copy where libaom's rule
allows it (`encoder.c` `estimate_screen_content`): screen content, and more than a twelfth of the picture in 16x16
luma blocks of two to four colours whose per-pixel variance (`av1_get_perpixel_variance`) is above 0. Such a key frame
is coded twice, as it would be and with `allow_intrabc`, each attempt's picture filtered as the frame end filters it,
and the attempt with intra block copy is kept when its RD cost over the whole picture, at libaom's key frame
multiplier, is strictly lower. libaom instead sets `allow_intrabc` by that rule and clears it when no block chose a
block copy, with the filters off either way; drishti weighs what the filters would have given. A CBR recode of the
picture keeps the choice. `av1_encoder_ibc_trial` reports a picture's two attempts.

**Each block's vector** (`src/av1_enc_ibc.cyr`, and `src/av1_enc.cyr`'s INTRA BLOCK COPY). Such a key frame is coded on
the inter lane, as the decoder decodes it: a block copy is an inter block whose reference is the frame being coded,
and the intra blocks are a key frame's (`use_intrabc` 0, the inter-aware tx size context, the inter lane's stores).
Each block is first decided as a key frame's block (its exact cost against the estimator), then tries the vectors of
the search, each an exact trial, the cheapest coded, a block copy only where strictly cheaper. The search follows
libaom's `rd_pick_intrabc_mode_sb` in its two regions (above the superblock row; left of the superblock to the row's
end) and its kinds of candidate, done drishti's way:
- REF, the reference DV (`find_mv_stack( 0 )`'s, else `assign_mv`'s fallback), the cheapest to code;
- HASH, the cheapest exact match in the source: one table of 8x8 windows anchors every block size, rectangles too
  (libaom hashes each square size), at most 1,024 matches examined a block;
- ABOVE and LEFT, a pattern search in each region from the reference clamped into it: steps 8, 4, 2, 1 at the eight
  neighbours, then every position within 3.
Every position weighed is one `is_mv_valid` accepts (whole samples, inside the tile, four 64-wide superblocks behind
along the wavefront), costed by the SAD against the reconstruction and the estimated DV bits. A block copy is coded
without a transform split (`txfm_split` 0 at each largest transform) and with DCT_DCT, as the encoder's inter blocks
are; libaom searches its transform. Blocks are 8x8 and up; libaom also copies 4x4 blocks. The gate's arithmetic is
libaom's, transcribed by `scripts/refs/intrabc_enc_ref.py` and held there to libaom's own compiled variance and colour
counts (`intrabc_libaom.c`: 3,000 random blocks; a rounding mutant of the port fails 406 of them). The search is
transcribed by the same port from its description, and pins fourteen of its answers.

**Found on the way, before landing:**
- The decision's transform type search flag, left on by a key frame block's intra decision, made a block copy's
  residual pass search the INTRA set for its luma; a bisect over the decide bits named the type search (8).
- A key frame block's leaf never said it was intra. A block copy coded in a partition candidate's leaf slot left
  `AV1ENL_INTER` 1 and its vector there, an intra block coded in the slot afterwards kept them, and the plan then coded
  a stale block copy. The streams still decoded, since the encoder coded its stale tree consistently. The encoder's
  self-check found it on real clips: replay costs differed on testsrc2 and the icons clip, and one picture failed to
  encode, the stale vector invalid for its new block. The suite had passed. Bite 6's `RefFrame[ 0 ]` and bite 7's
  `PaletteSizes` were the same kind of bug, here in the encoder's own records.

**A correction.** At 0.8.9's acceptance, and in bite 7's entry above, aomenc's lead on synthetic clips was put down to
its palettes and intra block copy. libaom's good-quality encoder searches no block copy from speed 3
(`speed_features.c`: `use_intrabc` 0), so `aomenc --cpu-used=8` never codes one: that gap was palettes alone.

**Measured** (qindex 40 to 200, BD-rate against the same decisions without intra block copy; the first two by `make
conformance`'s own scoring, which gates them):
| clip | with intra block copy |
|---|---|
| testsrc2 with five copies of a mandelbrot icon, 352x288 key frame (`1572895` against `524319`) | −30.30% |
| testsrc2, 352x288 key frame | −3.19% |
| testsrc2, 176x144 key frame | −0.36% (a three-superblock-wide picture: the delay leaves almost nothing to copy) |
| code text, top antialiased and bottom bi-level, 352x288 key frame | −0.70% (−4.5% in fixed 8x8 blocks; the partition search prefers larger intra blocks to sparse 8x8 copies) |
| a cellular automaton, 352x288, lossless at every qindex | −4.6% bytes |
| testsrc2, six pictures panned at 176x144, deciding everything (`1835007` against `786431`) | 0.00%: the key frame's trial kept the frame without at every qindex, its filters giving more than the copies (at qindex 120 the stream is `786431`'s byte for byte) |
| the same clip against `aomenc --cpu-used=8` / `--rt` | −7.93% / −71.40%, unchanged: the same streams |
| natural pictures | unchanged: not screen content, byte for byte the same stream |

The encode time of a key frame the gate allows roughly doubles: two attempts, and the search on the second. For
reference, libaom on the text clip gains −4.65% from intra block copy at all-intra speed 6 and about −12% at
good-quality speed 1 (−4.06% and −6.85% with its blocks kept at 8x8 and up).

**Held by:**
- `tests/av1_enc_ibc.tcyr` (new). The gate: the variance at 8, 10 and 12 bits and its rounding's edges, the rule at
  its edges. The search: fourteen known answers from the port. The encoder, by construction: a copy of a noise patch
  coded as block copies at exactly (−128, 0) and the patch itself intra (lossless); the rule, kept only when strictly
  cheaper (a tie keeps the frame without); off screen content, no trial; the partition search's self-check, every
  block's decided cost its coded cost; the leaf witness, two pictures that failed without its fix.
- `make conformance`. Nine `_icons` cases in every format, lossless, 128-sample superblocks, an odd size, and
  deciding everything on a panned clip: each decodes in aomdec and dav1d to drishti's reconstruction, its inter frames
  too. Each case's trial is held by `cut_ref.py --ibc-trials`: the attempt kept is the one whose RD cost is lower, its
  bits are the temporal unit's and its error is aomdec's picture's. Two RD cases gate the gain (the icons, bar −20;
  testsrc2 at 352x288, bar −2). The acceptance cases are unchanged: on their clips intra block copy changes no
  stream.
- 55 mutants: 43 killed, 9 equivalent, 3 at exact or near ties the suite cannot build.

**Gates:**
- `make test`: 57 suites, 39,916 assertions (+119: the new `av1_enc_ibc`), in 683 s. Alone, `av1_enc_ibc` runs in
  58 s at a peak of 0.14 GB.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance`: 9066 matched / 0 known-gap / 0 regressed (+60: the nine intra block copy cases, 28 frames, 9
  summaries and a lossless check; the two RD cases, 20 frames and a summary each), in 155 minutes.

### Added — 0.8.10 bite 7: palettes — screen content tools, and each block's palette decided by RD

drishti has decoded palette blocks since 0.8.2 and now codes them. At 0.8.9's acceptance, palette and intra block copy
were most of drishti's gap to `aomenc --cpu-used=8` on synthetic clips (testsrc2: +27.17%, +6.32% with aomenc's turned
off). This bite does palette; intra block copy is the next.

**The frame's choice** (`AV1ENC_DECIDE_PALETTE`, 524288; "everything" is now 1048575). The sequence lets each frame
choose its screen content tools (`seq_choose_screen_content_tools` 1; `seq_choose_integer_mv` as before, each inter
frame coding 0). A key frame allows them by libaom's rule over its picture (`encoder.c` `estimate_screen_content`):
more than a tenth of the picture in 16x16 luma blocks of two to four colours (8-bit bins above 8 bits). Its inter
frames keep what it chose, as libaom decides on intra frames alone. testsrc2 is screen content by this rule in every
format; mandelbrot and natural pictures are not.

**Each block's palette** (`src/av1_enc_pal.cyr`, and `src/av1_enc.cyr`'s PALETTE). Where a frame allows them, an intra
block of 8x8 to 64x64 — in a key frame, or an inter frame's intra block — tries palettes after its modes. The search is
libaom's `av1_rd_pick_palette_intra_sby` / `_sbuv` at good-quality speed 6, the speed the acceptance compares against:
- LUMA: a block of 2 to 64 colours tries its most frequent colours, 2, 3, ... of them while each size beats the best
  so far, then from min( colours, 8 ) down while each beats it (`prune_palette_search_level` 2); then k-means
  palettes the same way, the two colours themselves when there are two. A candidate's colours take a cached colour
  within 4 << ( BitDepth - 8 ) (`optimize_palette_colors`) and lose their duplicates.
- CHROMA: k-means over the block's (U, V) pairs at each size from 2, U biased to the U cache, the pairs sorted by U,
  the V colours delta-coded where that takes fewer bits; a size whose header alone costs the best ends it
  (`early_term_chroma_palette_size_search`).
- Each candidate is an exact trial: its residual pass, mode info, `palette_tokens( )`, tx size and coefficients
  against the estimator, and its reconstruction's SSE. libaom costs the palette syntax from tables. The best luma
  palette joins the three luma candidates the transform search re-tries.
- A block's colour map is a function of the source and its colours, so a plan's leaf keeps only the colours and the
  map is made again wherever a palette is set. `av1_pal_install` puts the maps where the decoder's palette prediction
  reads them before each residual pass. A block's samples are read with the position clamped to the picture, as
  libaom's border-extended source has them.

The colour arithmetic — k-means and its reseeding, the top colours, the colour counts and bins, the cache bias, the
starting centroids, the chroma sort, the V coding, the screen content rule — is libaom's, transcribed by
`scripts/refs/palette_ref.py` and held there to libaom's own compiled k-means, indices and colour counts
(`palette_libaom.c`: 3,000 random cases; a rounding mutant of the port fails 72 of 500). rav1e decides no palette;
SVT-AV1's search has libaom's k-means, cache bias and 2..64-colour gate.

**Fixed on the way: an inter block now stores `PaletteSizes` 0 across its cells** (`av1_pal_clear`), as 5.11.5
stores for every block without a palette. The decoder stored sizes for intra blocks alone, trusting the grid's
per-frame zero. With the inter frames' partition decided (256), a candidate intra block's palette sizes stayed under
the cells the chosen tree coded inter, and the next palette block's `has_palette_y` context read them: drishti's own
decode left its reconstruction, and aomdec disagreed. The suite missed it; `make conformance`'s deciding-everything
palette cases caught it, and a bisect over the decide bits named 256. Bite 6's `RefFrame[ 0 ]` was the same kind of
bug: a grid one block kind leaves to the per-frame zero goes stale under the search.

**Measured** (176x144, qindex 40 to 200, BD-rate):
| clip | against | with palettes |
|---|---|---|
| testsrc2, a key frame alone, its modes decided (`524303`) | the same without (`15`) | −48.11% |
| testsrc2, six pictures panned, deciding every 0.8.9 decision (`786431`) | the same without (`262143`) | −27.20% (inter frames alone −25.06%) |
| the same clip, its key frame's modes alone decided (`524303`) | `15` | −3.18% (the inter frames, every block GLOBALMV, +1.29%) |
| testsrc2, six pictures, deciding everything (`786431`) | `aomenc --cpu-used=8` (good quality) | −7.93% (+27.17% at 0.8.9) |
| the same | `aomenc --rt --cpu-used=8` | −71.40% (−60.45%) |
| natural pictures, the same (`786431`) | `aomenc --cpu-used=8` / `--rt` | +14.80% / −29.78% (unchanged: not screen content) |

drishti now beats `aomenc --cpu-used=8` on testsrc2, palettes against palettes (aomenc at that speed searches no intra
block copy — bite 8 found it: libaom turns it off from good-quality speed 3). Deciding everything on testsrc2, palettes
made the five encodes faster, 684 s against 896 s: a palette block often codes skip, and the partition search stops
below one.

**Held by:**
- **`tests/av1_enc_pal.tcyr`** (new, 282 assertions; 30 s, a peak of 0.13 GB):
  - the colours, against `palette_ref.py --answers`: k-means in one and two dimensions from the search's starts, an
    empty cluster reseeded; the top colours with ties at 8 and 10 bits; the 8-bit bins; a luma candidate biased and
    deduplicated, with its map; a chroma candidate sorted by U, with its indices; the V coding;
  - the screen content rule at its edge, by construction: a tenth is not more than a tenth; one colour or five do not
    count; a block off the grid does not; 10-bit samples count by their bins;
  - key frames of two colours in a hashed pattern, in every format (4:2:0, 4:2:2, 4:4:4, monochrome, 10 bits, 99x61,
    16x16 to 64x64 blocks): every block a palette of exactly those colours, the luma reconstructed exactly; chroma of
    two pairs the same; without the bit, or on noise, nothing tried and the reconstruction unchanged;
  - the search's order: a two-colour block's candidates exactly; and on mixed pictures every search replayed against
    libaom's level-2 order from the outcomes it logged, with no chroma trial cheaper than its own header;
  - the edges: a block of 64 colours searched and one of 65 not; V delta-coded at 15 bits against 16 and raw at 16
    against 16; two colours one apart, where k-means' starts fall on one colour and the special case takes both; a V
    colour beside a cached U colour left alone; k-means' tied round and round limit, the first of two equal cache
    distances and of two equal U, all from `palette_ref.py`;
  - an inter frame's intra blocks coding palettes, the screen content tools inherited (and not, after a key frame of
    noise); the partition search's self-check with palettes in its leaves; the fix's witness, half a superblock kept
    and half new (red with the old inter store); and there each intra block's cost, as its decision weighed it, equal
    to the cost of its coded symbols (`Av1_Enc_Icost_*`, under `av1_enc_set_verify`).
- **`make conformance`** (fourteen palette cases): every stream decodes in aomdec and dav1d to drishti's
  reconstruction, lossless ones to the source, each case reading palette cells, and a case without the bit none.
  A `_scr` case is testsrc2 at an odd size (cropped in 4:4:4), so blocks' onscreen areas run past the picture.
- **`make conformance`'s gates**: palettes on the testsrc2 picture (−40 at most; measured −48.11) and added to every
  0.8.9 decision on the testsrc2 clip (−20; −27.20), and the acceptance now deciding palettes, its testsrc2 bars
  re-set: at most +5 against the good-quality usage, −55 against real-time speed 8.
- **Mutants:** 52 across the colours, the search and its integration, each round with a canary and a known-red mutant;
  16 survived their first run (the k-means edges, the ties, the V coding's edges, the colour gate's edge, two colours
  one apart, the U cache on V, V's coding choice, the inter frames' intra cost, the inter store's chroma size, the
  install's extension). Each got a witness but five: four are equivalent — k-means without its repeat stop (both buffers
  hold the same centroids), its growth branch (unreachable: each round's centroids are the integer minimizers of squared
  error, and each sample then takes its nearest, so the distance never grows), the install's extension (past `MiCols`,
  which nothing reads) and the inter store's chroma size (the partition search decides blocks without the chroma search,
  so no chroma palette is ever under a cell later coded inter) — and one survives: the chroma search's header rule at an
  exact tie of RD costs, which the suite cannot build. 47 killed.

**Gates:**
- `make test`: 56 suites, 39,797 assertions (+290: the new `av1_enc_pal` 282, `av1_enc`'s TOPY test +8), in 627 s.
  Alone, `av1_enc_pal` runs in 30 s at a peak of 0.13 GB.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance`: 9006 matched / 0 known-gap / 0 regressed (+104: the fourteen palette cases, 46 frames, 14
  summaries and 2 lossless checks; the two palette RD cases, 70 frames and a summary each; less the 30 frames the
  acceptance cases no longer encode, since `rd420p`'s curve at decide 786431 is now theirs), in 148 minutes.

### Added — 0.8.10 bite 6: key frames — the interval, a forced key frame, and scene cuts decided by RD

Until now the first picture was the only key frame. Now
([ADR 0005](docs/adr/0005-scene-cuts-by-the-encoders-own-rd-comparison.md)):

**Key frames after the first** (libaom's one-pass rules, `ratectrl.c` `set_key_frame`):
- `av1_encoder_set_key_interval(e, n)`: a key frame n pictures after the last key frame of either kind. The default
  is 0, none after the first, so every earlier stream is unchanged (libaom's `kf_max_dist` defaults to 9999, rav1e's
  maximum interval to 240);
- `av1_encoder_force_key(e)`: the next picture is a key frame (libaom's `FRAMEFLAGS_KEY`); a refused picture leaves
  it pending;
- `av1_encoder_last_key(e)`: whether the last picture was one, a container's sync sample.

A key frame starts a group, and what the encoder counts by picture restarts with it, as libaom's `frame_number` does:
the order hint, the reference ring and GOLDEN's interval, the AOM_Q ladder's `delta_rate`. Its sequence header goes in
front of it, as libaom writes it, so a decoder may start there. So from a key frame on, a stream is byte for byte what
a fresh encoder makes of the same pictures.

**The scene cut, decided by the encoder** (`AV1ENC_DECIDE_KEYFRAME`, 262144; "everything" is now 524287). With intra
blocks decided (128), an inter frame of which at least half the area its search coded intra is coded again as a key
frame at the same qindex. Both attempts' pictures are filtered, and the key frame is kept when its RD cost — libaom's
`RDCOST` over the whole picture at the inter frames' multiplier — is strictly lower. The half says when to try; the RD
cost decides.
- The decoder's frame end is split, `av1_frame_dec_filter` then `av1_frame_dec_save`, so two attempts can be compared
  before one saves into the reference slots; `av1_enc_frame_commit` takes the kept attempt's picture.
- `av1_encoder_cut_trial(e, &q, &ib, &is, &kb, &ks)` reports the last picture's two attempts and
  `av1_encoder_intra_cells(e, &cells)` its inter attempt's intra share: what no stream carries. `enc-check` prints them
  (`KEY trial`), and the pictures coded as key frames (`KEYS`); its configuration takes a fourteenth field, KEYINT.

**Rate control.** The plan counts the interval's key frames in its window (`av1_rc_window_keys`; rav1e's
`guess_frame_subtypes`, which also ends its window at the last of them — drishti keeps it whole). A cut kept as a key
frame is, to the controller, the inter frame it chose a qindex for: coded again (CBR), learned and counted as one,
with the interval counted from it (`av1_rc_key_restart`). Learning those as key frames, the first version, took the
cost of cuts out of the inter scale bite 5 measured carries it: the montage through CBR missed by 5.35%, now 2.50%.

**Fixed on the way: an intra block in an inter frame now writes its cells' `RefFrame[ 0 ]`.** Measuring the decision
deciding everything, Big Buck Bunny's second cut was never tried: 71% of the stream's inter frame there is intra, and
the encoder counted 17%. `av1_intra_store_block` wrote no `RefFrame[ 0 ]`, trusting the grid's per-frame zero
(`INTRA_FRAME`). But with the inter frames' partition decided (256) the search codes its candidates into the very
cells the chosen tree then codes, so an inter candidate's reference stayed under the intra block coded there. The
store now writes `INTRA_FRAME` across the block. The deblocker reads the same grid (`isIntra`, the reference deltas),
but no stream measured changed: drishti codes the deltas off, and an inter frame's intra block below 128x128 is one
transform. With the decision off, every stream at 511 and deciding everything, 64 and 128 superblocks, is byte for
byte the same. The count is now held to the stream twice:
- `test_cut_count` in the suite (red at the cut with the old store);
- `enc-check`'s `icells_eq` (each decoded inter frame's intra cells against the count; `SUMMARY ok` needs it, so every
  encode in `make conformance` checks it; the old store fails it).

The suite's earlier check, "tried exactly when half intra", compared the gate with the encoder's own count, so it was
circular. Its cut runs now also compare each inter frame's count, and each discarded inter attempt's, with the
decoded stream.

**Measured** (176x144, qindex 60 to 220, BD-rate):

| | decide 255 | deciding everything |
|---|---|---|
| key frames at the true cuts (split at each), natural montage, 11 cuts / 39 pictures | −5.78% | −3.59% |
| ...Big Buck Bunny, one cut in 60 pictures | −3.83% | −1.64% |
| ...Big Buck Bunny, one cut in 40 pictures | −2.79% | −1.27% |
| the scene cut decided, natural montage | −5.90% | −3.68% |
| ...Big Buck Bunny, 60 pictures | −3.83% (the cut kept, nothing else tried: the split's streams) | −1.91% (at qindex 220 the inter frame kept) |
| ...Big Buck Bunny, 40 pictures | −2.79% (the same) | −1.27% (the split's streams) |
| ...Butterfly, 64 pictures of continuous motion | nothing tried, byte for byte | nothing tried |
| a key frame every 16 pictures, Butterfly | +0.65% | +3.18% |
| ...every 32 | −0.33% | +0.64% |

- At a cut, a key frame codes the picture itself at about the same rate, often fewer bytes, with 10 to 15% less
  squared error than an inter frame of intra blocks (decide 255), and every picture after it refers to the new scene
  alone. Deciding everything, the inter frames' own tools close part of that gap, and an interval costs more.
- An inter frame's intra share, read off the decoded streams, separates cuts: 0.71 to 1.00 at every cut, at decide
  255, 511 and 767; at most 0.42 on continuous motion; up to 0.92 on the montage's fastest motion inside a shot, where
  the RD cost then decides (keys kept at 13, 14, 16, 17 and 23 there, at decide 255).
- On the montage the decision keeps 14 to 16 key frames after the first in 39 pictures at decide 255 (11 to 14
  deciding everything), each a place a decoder may start.
- The montage is temporally sparse and cut every 3 pictures; Big Buck Bunny (the 320x240 excerpt in Flutter's
  `webview_flutter` example assets, scaled) and Butterfly (Flutter's `video_player` example asset, 1280x720 scaled)
  are ordinary video. Neither is in the repository: the measurements are local, the conformance cases use the
  montage and synthetic cuts.

**Held by:**
- **`tests/av1_enc_key.tcyr`** (new, 734 assertions):
  - a forced key frame: from it the stream is byte for byte a fresh encoder's over the same pictures — deciding
    nothing, deciding motion and references with GOLDEN's interval counted from the key frame, and through the AOM_Q
    ladder — and before it an unforced encoder's; a sequence header in front of the key frames alone; the whole
    stream, and the stream from the key frame alone, decode to the reconstructions; the encoder's slots save what a
    decoder's do;
  - the interval: each group byte for byte a fresh encoder's; interval 1, every picture `av1_encode_keyframe`'s; set
    between pictures; refusals; a forced key frame pending through a refused picture;
  - the scene cut: its gate at the exact half; the cost pinned to `scripts/refs/cut_ref.py`'s known answers (libaom's
    arithmetic and tables) and an exact tie kept inter; on a clip with a cut and a picture half new, deciding the key
    frame (the cut kept a key frame) and not (the cut and the half picture kept inter frames): tried exactly when half
    intra, the count the stream's own, the lower cost kept, the kept attempt's bits its temporal unit's and its squared
    error measured on its reconstruction, the discarded one's an encoder's that made the other choice, the stream byte
    for byte an encoder's without the decision forced where it kept a key frame, the slots a decoder's; without the
    bit or without intra blocks, nothing tried; deciding the inter partition, and everything, the count the stream's;
  - an allocation-failure sweep through a cut's trial, every failure `DR_ERR_OOM`.
- **`tests/av1_enc_rc.tcyr`** (+573 assertions, 1,778): the window's key frames at their edges and scenarios L and M
  (`rc_ref.py`'s); through the encoder, VBR with a key frame every 5 and CBR every 4, each qindex a replay's; CBR with
  the scene cut and an interval of 5 — the cut kept a key frame, recoded, the next key frame at 11, not 10, and the
  stream a FIXED encoder's forced at the key frames; the controller after a cut's key frame: learned and counted as an
  inter frame, the interval restarted. Every decoded frame's type is now checked.
- **`make conformance`** (nine KEY_CASES): with `scripts/refs/cut_ref.py`, the key frames where the interval and the
  kept trials put them, a sequence header in front of each, aomdec started at the last key frame decoding what the
  whole stream decodes there, each trial's choice the lower cost in libaom's arithmetic and its kept attempt's bits
  and squared error the stream's and aomdec's; VBR and CBR replays told the interval; every frame aomdec = dav1d =
  drishti; and every encode's count held to its stream (`icells_eq`).
- **Mutants:** 41 across the gate, the cost, the trial, the frame end's split, the interval, the window and the
  controller's treatment of a cut, in two rounds, each round with a canary and a known-red mutant. 7 survived their
  first run: an exact tie; the saved state (the kept key attempt's, and the save at commit); a null accessor; the
  window's distance not reset at a key frame; the controller's restart after a cut (two). Each got a witness, and all
  41 are killed, none equivalent. The intra store's fix was checked the same way: the old store, restored, fails
  `test_cut_count` and `icells_eq`.

**Gates:**
- `make test`: 55 suites, 39,507 assertions (+1,307: the new `av1_enc_key` 734, `av1_enc_rc` +573), in 563 s. Alone,
  `av1_enc_key` runs in 110 s at a peak of 0.26 GB.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance`: 8902 matched / 0 known-gap / 0 regressed (+259: the nine key frame cases, 250 frames and a
  summary each; every earlier encode now also holds `icells_eq`), in 129 minutes.

### Fixed — 0.8.10 bite 5: rate control on natural pictures — the model refitted, and CBR's buffer held at scene cuts

**What was wrong: bites 3 and 4 measured "natural pictures" on a clip that wasn't.** It was libaom's published
`av1-1-b8-02-allintra` decoded at 352x288 and read unscaled as 176x144, so every picture was four strips of one
frame. The conformance `_nat` cases scale their source and were never affected. The garbled clip fed:
- three of the twelve rate curves the model's constants are fitted to (deciding nothing, 64 pictures deciding motion
  and references, and deciding everything);
- every natural-picture figure bites 3 and 4 published, and the natural clip in the libaom comparison;
- ADR 0004's "four-picture complexity cycle", which was the four strips.

The real source is itself a montage of short shots, with a scene cut every 3 to 6 pictures. Every natural figure in
drishti, conformance's included, is natural pictures with frequent cuts.

**The model, refitted.** The three curves were measured again on the source scaled, 64 pictures being its 39 forward
and then back. The curves still bend: deciding nothing, the exponent runs 0.54, 0.90, 1.34 from small steps to large.

| | C (key, inter) | B (key, inter) | S0 | KI | fit RMS, log2 (key / inter) |
|---|---|---|---|---|---|
| bite 3 | −5396, −6091 | 8181, 7519 | 126834 | −24352 | 0.188 / 0.260 |
| bite 5 | −5757, −5928 | 10870, 3126 | 105131 | −7956 | 0.202 / 0.244 |

On real encodes the refit is equal or slightly better on every clip and measure: on natural pictures the worst VBR
miss is +2.13% (+2.29% with bite 3's constants), and q steadier (0.146 log2 a picture against 0.154).

**CBR ran dry at scene cuts.** On real natural pictures a 250 ms buffer underflowed at every target from 100 to 1600
kb/s, 1 to 4 times a clip, whether or not the controller was told the clip's length. Every underflow was at a cut: a
cut coded as an inter frame of intra blocks cost 3.1 to 3.3 times a picture's share, past the hard limit's margin of
twice the prediction. The 39-picture conformance case through 250 ms had passed by 1 ms; refitted, it ran dry.

**The recode.** The encoder now measures each CBR picture before it keeps it:
- one that would run the buffer dry (its bits above the fullness) is coded again at `av1_rc_recode_q`'s qindex: the
  smallest above it whose prediction from this attempt, its size moved along the model's shape, is at most half the
  fullness, the range's top at most;
- up to `AV1ENC_RECODE_MAX` (8) attempts;
- each attempt from the state the first started from: `av1_enc_frame` is now `av1_enc_frame_code` (code the picture
  and write its temporal unit, touching no reference state) and `av1_enc_frame_commit` (the frame end and the
  reference update, on the attempt kept), and the deblocking search's starting levels are put back;
- a discarded attempt teaches the controller nothing;
- `av1_encoder_rc_recodes(e)` and `av1_encoder_rc_recode(e, i, &q, &bits)` report the last picture's discarded
  attempts, which no stream carries. `enc-check` now codes a picture at a time and prints them (`RC recode`).

libaom's good-quality recode loop does the same with a frame over its size limit (`encode_with_recode_loop`); its
real-time CBR raises the qindex of a scene change its source detector flags, before coding it.

**Measured** (176x144, 64 pictures, motion and references decided; targets 100 to 1600 kb/s; refitted, recode on):

| | natural | testsrc2 pan | mandelbrot pan |
|---|---|---|---|
| VBR; CBR told the clip's length, 6 s or 1 s | +0.31% to +2.13% | +0.21% to +0.43% | +0.04% to +0.08% |
| CBR told, 250 ms | +0.48% to +2.29%; lowest 1 to 12 ms | +0.21% to +0.50% | −0.05% to +0.08% |
| CBR untold, 6 s | +14% to +21% | +1.5% to +2.8% | +3.4% to +5.2% |
| CBR untold, 1 s | +7.8% to +12.4% | +0.7% to +1.2% | +1.6% to +2.1% |
| CBR untold, 250 ms | +2.3% to +3.6%; lowest 1 to 9 ms | +0.5% to +1.0% | +0.7% to +0.9% |
| CQ, floor 100 | the floor held; −2.5% at 800 kb/s, where it binds | −17% at 800 | −1.2% at 800 |

- No buffer runs dry at any target, through 6 s, 1 s or 250 ms. On natural pictures through 250 ms, one picture a
  clip is coded again, always a cut, at about half its first size. Nothing else is ever coded again, so every other
  stream is the one bite 4 coded with the same constants.
- On natural pictures the rate comes in over: each cut costs more than predicted while cheap surprises are smaller,
  so debt builds through the clip, and the 5/4 step clamp keeps the last pictures from repaying all of it.
- Untold, a stream repays its buffer's reserve over the buffer's length, not the clip's, so a 64-picture clip
  through 6 s comes in well over: +21% on natural pictures.
- Deciding everything over short clips (measured again; bite 3's figures could not be traced to their clip): 12
  pictures at 176x144 land within −1.4% to +4.2% (natural, testsrc2 pan); 32 pictures at 64x48, natural −2.4% to
  −0.1%, the testsrc2 pan +1.4% at 30 kb/s but +7.5% at 60 and +11.3% at 120, where q falls to 1, the range's bottom,
  and the model's prediction with it (bite 3's constants: +6.9% and +13.5%).

**Held by:**
- **`scripts/refs/rc_ref.py`:**
  - the three curves replaced, the constants refitted from them and asserted;
  - both exact-tie witnesses derived again: the budget halfway between qindices 95 and 96, and CBR's hard limit at
    201, where the plan alone picks 197;
  - the recode in the controller and in the encoder's loop, its edges and an exact tie;
  - scenario K, a cut through 200 ms, recoded from 60 to 157; scenario I now recodes twice;
  - `--replay` takes the attempts, and flags any not at the qindex the controller had come to, or a picture kept
    that it would have coded again.
- **`tests/av1_enc_rc.tcyr`** (+376 assertions, 1205):
  - every pinned answer regenerated from the port, with the recode's witnesses and scenario K;
  - through the encoder, two CBR clips with a cut, at 100 and 60 kb/s (the second needs two attempts). Every
    attempt is replayed, the buffer never runs dry, and a FIXED encoder told each picture's qindex codes the stream
    byte for byte, again with the deblocking levels set to 63 before the cut: the attempts leave nothing behind;
  - the accessors' edges.

  The cut is half noise, half gradient. On noise alone the deblocking search reaches level 0 from any start, which
  hid the mutant that skips putting the levels back.
- **`make conformance`:** every CBR case's discarded attempts go to the replay. The natural case through 250 ms,
  which ran dry refitted, now recodes one picture and comes down to 8 ms at the lowest.
- **Mutants:**
  - the refit: bites 3 and 4's sets run again, nine of them ported to the new text; all killed but bite 3's P7, which
    is equivalent;
  - the recode: 20 mutants, with a green canary and a red known-bad mutant. The first run left seven:
    - five got witnesses: a range below 255, a picture coded three times, the two accessors' edges, and the
      deblocking levels put back;
    - one showed dead code: an intra frame's deblocking search always starts at level 0, so putting the levels back
      after the trial did nothing, and that line was removed;
    - one is equivalent: R8, starting the search at the attempt's own qindex, since an attempt over the fullness is
      over half of it there too.

**Gates:**
- `make test`: 54 suites, 38,200 assertions (+376, `av1_enc_rc`), in 465 s.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance`: 8643 matched / 0 known-gap / 0 regressed (no new cases: the twenty rate-controlled cases now
  replay every recoded attempt, and only `int420_176x144_q120_b6_f39_nat_cbr300_buf250_d96` recodes one, its buffer
  at lowest 8 ms, +174 bp), in 124 minutes.

### Added — 0.8.10 bite 4: rate control — CBR and CQ

**The other two modes, on bite 3's plan.**
- **`AV1ENC_RC_CBR`: a target through a buffer that never runs dry.** It keeps libaom's leaky bucket: the buffer
  starts `initial_ms` full and holds at most `size_ms` of the target, set by `av1_encoder_set_buffer(e, size_ms,
  initial_ms)`; until set they are 6000 and 4000 ms, libaom's defaults.
  - Each picture takes its bits and the channel adds a picture's share. Whatever arrives past the buffer's size is
    lost.
  - The plan steers the buffer back to where it started. When the clip's length isn't told, the window is the
    buffer's length in pictures.
  - A **hard limit** comes after the plan's choice: the qindex rises, past the 5/4 step clamp if it must, until the
    picture's prediction is at most half the buffer's fullness. A picture twice its prediction then still fits.
- **`AV1ENC_RC_CQ`: libaom's constrained quality.** It is VBR with a floor at the encoder's qindex, which
  `av1_encoder_set_qindex` moves between pictures. Where the floor binds, the target becomes a ceiling.
- `enc-check` takes RC 3 and 4, and optional BUF and INIT fields after BPS.

**Measured on real encodes** (176x144, 64 pictures, motion and references decided; three clips, five targets from
100 to 1600 kb/s). Bite 4's figures for natural pictures came from a garbled clip, and its finding that no buffer
ran dry did not hold: on real natural pictures a 250 ms buffer ran dry at scene cuts, at every target. Bite 5 found
it, refitted the model and added the recode; its table has the corrected figures. What stands from bite 4:
- On the testsrc2 and mandelbrot pans no buffer ran dry, through 6 s, 1 s or 250 ms.
- A stream spends from the reserve it starts with and repays it over its buffer's length, so a short clip can come
  in over. libaom's own CBR does the same, up to 25% over 33 pictures.
- **CQ** with a floor of 100: no picture below it. Targets the floor allows are hit as VBR hits them; where it
  binds, the clip spends less: −17% at 800 kb/s on the testsrc2 pan, its every picture at 100.

**Held by:**
- **`scripts/refs/rc_ref.py`** gains the modes, the buffer and the floor, three scenarios (H, I, J) and two
  witnesses. `--replay` takes the mode, buffer and floor, and reports the buffer's underflows and lowest fullness.
- **`tests/av1_enc_rc.tcyr`** (+212 assertions, 829):
  - scenario H, CBR through a 150 ms buffer where the hard limit binds;
  - scenario I, CBR untold through 500 ms, where the surplus past the buffer is lost;
  - scenario J, CQ with its floor binding, then released;
  - the hard limit at an exact tie, and what VBR and CBR each keep of 70 empty pictures (all of it against the
    buffer's room);
  - the setters' refusals;
  - CBR and CQ through the encoder: each a replay's, CBR's buffer never dry, CQ's floor held and moved.
- **`make conformance`:** eight cases, five `_cbrK` (two buffers named with `_bufM`) and three `_cqK`, across 4:2:0,
  4:2:2 10-bit, 12-bit 128x128 superblocks and monochrome. Every frame's qindex is the replay's.
  - CBR: the buffer, kept as a decoder keeps it, never runs dry, and the rate lands within 1.1%. Natural pictures
    through 250 ms came down to 1 ms at the lowest; with bite 5's refitted model they ran dry, which bite 5's
    recode fixed.
  - CQ: no frame below its floor. Where the floor binds, the clip spends less: −17% on the pan at floor 100,
    −3.5% in monochrome at floor 200. Where it doesn't, the stream is VBR's, byte for byte.
- **29 mutants** of the new code, all killed, with a green canary and a red known-bad mutant. The first run left three
  survivors; each got a witness: the exact tie, the 70 empty pictures, and mode 5 asked for with a target set.

**Gates:**
- `make test`: 54 suites, 37,824 assertions (+212, `av1_enc_rc`), in 456 s.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated (the copy
  committed with bite 4 predated its controller), all five programs build, and no function name is defined twice.
- `make conformance`: 8643 matched / 0 known-gap / 0 regressed (+390, the eight `_cbr` / `_cq` cases), in 124
  minutes.

### Added — 0.8.10 bite 3: rate control — VBR, a target bitrate hit

**An encoder can be given a bitrate, and it spends it.** `AV1ENC_RC_VBR` chooses every picture's qindex so the clip
costs the target. It is one pass with no lookahead, integers only, and deterministic: a stream's own sizes predict
every qindex it carries. [ADR 0004](docs/adr/0004-rate-control-reservoir-plan-over-drishtis-own-rate-curves.md) has
the design and why.
- **The API:**
  - `av1_encoder_set_bitrate(e, bps, fps_num, fps_den)` sets the target;
  - `av1_encoder_set_rc(e, AV1ENC_RC_VBR)` turns the controller on, and is refused until a target is set;
  - `av1_encoder_set_q_range(e, qmin, qmax)` bounds it, [1, 255] by default, so lossless is never chosen by accident;
  - `av1_encoder_set_frames_left(e, n)` tells it the clip's length, which `av1_encoder_encode_ivf` fills in when the
    caller has not;
  - `av1_encoder_rc_trial(e, &q, &bits)` reports the trial.

  Each setter refuses a bad argument with `DR_ERR_BOUNDS` and leaves the encoder as it was.
- **The controller** (`src/av1_rc.cyr`, from libaom's one-pass controller and rav1e's `src/rate.rs`):
  - **A model fitted to drishti's own rates.** drishti's rates are not a power of the quantizer step: the exponent runs
    from about 0.5 at small steps to 1.3 at large ones, on every clip and both frame types. So log2 bits is quadratic
    in log2 step. The curvature and slope come from a least-squares fit over twelve measured curves (three sources,
    sixteen qindices, deciding nothing, motion and references, everything). Only the scale adapts to the clip.
  - **rav1e's reservoir plan.** Each picture's qindex is the one at which the pictures still to come are predicted to
    cost their share of the target plus whatever is unspent. That window is the clip's rest when its length is known,
    else two seconds' worth.
  - **rav1e's trial.** The first picture is coded once to calibrate, then again at the qindex the calibrated model
    chooses. The trial leaves nothing behind: a FIXED encoder at that qindex codes the key frame byte for byte the same.
  - **rav1e's Bessel follower** for the inter scale.
  - **rav1e's 5/4 limit** on an inter frame's step change.
  - **Integers only** throughout, logarithms in Q16.
- **rav1e's follower is transcribed code.** That is a first for drishti, so its BSD 2-Clause notice is kept beside
  it in `src/av1_rc.cyr`.
- **`enc-check`** takes an optional BPS field (RC 2) and prints the trial (`RC trial_q= trial_bits=`). Its lossless
  check now applies only where QINDEX means something.

**How the design was chosen (all measured).**
- **libaom first** (3.15.3, `--passes=1 --lag-in-frames=0`, 176x144, five targets from 50 to 800 kb/s on three
  clips): good-quality VBR missed by −62% to +70%. Real-time CBR came within about 10% at 200 to 800 kb/s on a
  77-picture natural clip. (Both corrected in bite 5: the natural clip bite 3 measured was garbled.)
- **A first controller** (one curve, a gain of 1/4, no trial) already landed within 0.6%, but the key frame's prior
  was off by up to 1.3 log2, which put the key frame at q 79 and the inter frames at 150.
- **What fixed it:** the trial brought the key frame to the inter frames' level, and the follower steadied q. Bite 3
  credited the follower with halving the q jitter of a four-picture cycle on the natural clip; that cycle was the
  garbled clip's four strips. On the real curves it steadies q by about a quarter, in simulation (bite 5).
- **The step limit** traded the last fraction of a short clip's accuracy for no end-of-clip spike.

**Measured on real encodes** (176x144, 64 pictures, motion and references decided, each target in kb/s; bite 5's
figures, the model refitted on the natural pictures scaled):

| Clip | 100 | 200 | 400 | 800 | 1600 |
|---|---|---|---|---|---|
| natural | +0.41% | +0.31% | +0.74% | +1.83% | +2.13% |
| testsrc2 pan | +0.41% | +0.32% | +0.43% | +0.35% | +0.21% |
| mandelbrot pan | +0.04% | +0.05% | +0.04% | +0.07% | +0.08% |

The key frame lands at the inter frames' qindex: at 800 kb/s on the natural clip, 85 against the first inter frame's
84. On natural pictures q then ranges widely, 56 to 169, as the shots change.

**Where it misses: the last frame.** Nothing comes after the last frame to absorb its error. Deciding everything,
single frames come in at 0.1 to 2.8 times their prediction. Over 12 to 32 pictures (bite 5's figures) that cost up
to 4.2% at 176x144; on a 64x48 testsrc2 pan over 32 pictures, +7.5% at 60 kb/s and +11.3% at 120, where q falls to
1, the range's bottom, and the model's prediction with it. The two everything-decided cases `make conformance` keeps,
24 pictures at 96x64, land at −1.21% (testsrc2 pan) and −3.34% (natural), refitted.

**Held by:**
- **`scripts/refs/rc_ref.py`** writes the controller out again from its design and agrees with the Cyrius exactly. It
  checks the fixed point against floating point: `log2` is never above `math.log2` and short of it by under 1.001 ulp.
  It refits the model's constants from the measured curves it embeds and asserts them. Its `--replay` reruns the
  controller over a stream's sizes.
- **`tests/av1_enc_rc.tcyr`** (+311 assertions, 617):
  - the fixed point's factors, points and digests;
  - rav1e's follower coefficients;
  - seven scenarios, sizes from an integer formula both sides compute, every qindex and the final state: a rising
    clip, a heavy one pinned at its range's top, a four-picture cycle over 40 pictures with the length not told, two
    key frames, a cheap stretch where the step clamp binds both ways, 5 pictures a second (the 12-picture window), and
    a fixed-size key frame (the first inter frame free of the clamp);
  - an absurd measurement, the budget's floor, a tie;
  - the constants;
  - VBR through the encoder: every `base_q_idx` a replay's, the trial re-encode byte-identical, the range, the length,
    the refusals, and a FIXED encoder whose controller is told nothing.
- **`make conformance`:** twelve `_vbr` cases:
  - every format and depth, both superblock sizes;
  - testsrc2, mandelbrot and natural pictures (a new `_nat` token: the published `av1-1-b8-02-allintra`);
  - deciding nothing, motion and references, and everything;
  - 16 to 64 pictures.

  Each one's trial and every frame's `base_q_idx` must be `rc_ref.py --replay`'s over its own sizes. Its rate must be
  within `VBR_TOL_BP` (5%) of the target: measured within 1.7%, refitted, except the two everything-decided cases.
- **63 mutants** of the new code: 61 killed, with an unmutated copy passing and a known-red mutant failing. The first
  run of 61 left 11 survivors:
  - nine got a witness: log2 of round( 2^30.5 ), whose mantissa squares to exactly 2^31; the constants pinned; the
    budget's floor; a tie; scenario G for the first inter frame; a frame-rate refusal no other check covered; the
    trial of an encoder never told its length;
  - one showed dead code, a floor of one bit on a measured size (log2 is 0 below 1 already), which was removed;
  - one is equivalent, the binary search's `>` against `>=`: at an exact hit, the nearer-of-two step chooses the
    same qindex.

  Review then fixed `av1_encoder_rc_trial`'s missing null check and `av1_encoder_encode_ivf` telling the length in
  every mode (only VBR counts it down); the two mutants that undo the fixes are killed.

**Gates:**
- `make test`: 54 suites, 37,612 assertions (+311, `av1_enc_rc`), in 501 s.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance`: 8253 matched / 0 known-gap / 0 regressed (+482, the twelve `_vbr` cases), in 135 minutes.

### Added — 0.8.10 bite 2: each picture's qindex, and libaom's AOM_Q ladder (measured not to pay)

**An encoder's qindex can change between pictures, by the caller or by a ladder.** Until now an encoder coded every
picture at the qindex it was made with. Rate control (the rest of 0.8.10) has to move it frame by frame.
- **`av1_encoder_set_qindex(e, q)`** sets the qindex (0..255) for the pictures encoded after it.
- **`av1_encoder_set_rc(e, mode)`** picks how each picture's `base_q_idx` follows it:
  - `AV1ENC_RC_FIXED` (the default) codes every picture at it, so every earlier stream is unchanged;
  - `AV1ENC_RC_Q` codes each at **libaom's one-pass, no-lookahead AOM_Q ladder** around it
    (`av1/encoder/ratectrl.c` `rc_pick_q_and_bounds_no_stats`). The key frame gets the qindex whose AC quantizer step
    is 1/4 of the level's. Picture k gets `delta_rate[ k % 8 ]` of it, {1/2, 1, 17/20, 1, 7/10, 1, 17/20, 1}.

  Either setter refuses a bad argument with `DR_ERR_BOUNDS` and leaves the encoder as it was. A picture at
  `base_q_idx` 0 is coded lossless among lossy ones.
- **New module `src/av1_rc.cyr`** (`av1_rc_qindex_scaled`, `av1_rc_ladder_qindex`). libaom computes the ladder in
  doubles, as a binary search. drishti takes the smallest i with den * ac_q( i ) >= num * ac_q( level ).
  `scripts/refs/qladder_ref.py` transcribes libaom's arithmetic and asserts the two equal at every level, factor and
  bit depth: 4,608 cases. It reads libaom's AC tables where drishti reads the spec's, so the known answers cross-check
  the tables too. libaom gives a golden refresh 1/2: drishti's golden interval is 16, a multiple of 8, so its refreshes
  get 1/2 from `delta_rate` already, and a test holds the interval to that.
- **`av1_encoder_encode_ivf(e, srcs, count, ...)`** encodes an IVF file through an encoder the caller has set up.
  `av1_encode_ivf` is that call on a new encoder, byte for byte. `enc-check` now goes through it, takes an optional
  RC field, and prints each frame's `base_q_idx` as it reads the header (`QIDX`).

**Measured: the ladder does not pay, in drishti or in libaom, so FIXED stays the default.** BD-rate of the ladder
against the flat qindex, over qindex 40 to 200, 176x144, scored as `make conformance` scores (sample-weighted PSNR):

| clip (motion and references, `decide` 96) | 6 pictures | 17 pictures | 33 pictures |
|---|---|---|---|
| natural (libaom's `av1-1-b8-02-allintra`) | -0.21% | +5.25% | +4.16% |
| testsrc2, panned | | +3.33% | +2.11% |
| mandelbrot, panned | | -12.36% | |

With every decision on (`decide` 262143, six pictures) the same pattern holds: +3.91% natural, +6.32% testsrc2,
-4.74% mandelbrot.

libaom's own encoder shows the same signs (`aomenc --passes=1 --lag-in-frames=0 --end-usage=q`, against the same with
`--min-q` = `--max-q`): +3.23% natural, +4.10% testsrc2, -3.66% mandelbrot over 17 pictures, +4.00% natural over 33.
So the cost is the rule's, not drishti's coding of it. Split in drishti (17 pictures):
- the key frame's quarter step alone: +1.08% / +0.96% / -15.90% (natural / testsrc2 / mandelbrot);
- the inter frames' pattern alone: +7.76% / +4.22% / +6.61%, a cost on every clip;
- refreshing GOLDEN every 8 pictures, where the boosted frames fall, does not rescue it: +6.89% / +3.37% / -12.07%.

Rate control starts from a flat qindex. A key-frame boost may earn its place there by measurement, per content.

**The gate:**
- **A new suite, `tests/av1_enc_rc.tcyr`** (306 assertions, 8 s, poisoned):
  - the port's known answers: digests over every level per (bit depth, factor); 13 of the cases where the scaled step
    lands exactly on a table entry, at every depth, where only `>=` gives the answer (at 8 bits, level 9's key frame
    is lossless); and whole 17-picture ladders;
  - encoders in both modes, the qindex and mode set between pictures. Every frame's `base_q_idx`, as a decoder reads
    its header, is the mode's, and every frame decodes to the encoder's reconstruction, deciding nothing and deciding
    everything. A lossless frame among lossy ones decodes to its source;
  - the refusals; FIXED set explicitly, byte for byte the default; `av1_encoder_encode_ivf` against `av1_encode_ivf`.
- **`make conformance`**:
  - every inter-encoder case's frames must carry `base_q_idx` Q as the vector probe reads them;
  - seven new `_rcq` cases (every format and depth, both superblock sizes, `decide` 96 and everything) must carry the
    port's ladder (`qladder_ref.py --seq`) and decode in aomdec and dav1d to the reconstruction;
  - where the ladder puts the key frame at 0, aomdec's first picture must be the source's.
- **Witnessed** by 19 mutants of the new code, each killed by the suite, with an unmutated copy passing:
  - the comparison `>` for `>=`, the search starting at 1 or stopping at 254, `num` and `den` swapped;
  - each of the ladder's factors, `k & 3` for `k & 7`, the intra flag taken from the frame number;
  - the mode ignored, the inter frames off by one picture;
  - each setter storing nothing, taking 256, refusing 0, or taking mode 2;
  - the default mode Q;
  - `av1_encoder_encode_ivf` taking 0 pictures.

  Two encoder mutants fail the new conformance checks: the mode ignored (the probe reads 8 8 8 ... where the case
  wants 0 8 6 ...), and fixed-mode inter frames at Q + 1. A third, the default mode Q, passes conformance, since
  `enc-check` always sets the mode. The suite kills it.

**Gates:**
- `make test`: 54 suites, 37,301 assertions (+306, the new `av1_enc_rc`), in 454 s.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance`: 7771 matched / 0 known-gap / 0 regressed (+62, the seven `_rcq` cases), in 114 minutes.

### Added — 0.8.10 bite 1: the encoder's memory bound — a clip settles at a fixed footprint

**An encoder's memory is bounded.** drishti's allocator never frees, and an encoder took everything it allocated from
it. Measured at the start of 0.8.10, it grew by 1.5 MB a frame at 176x144 deciding nothing, 3.2 MB at 352x288, and
7.7 to 28 MB a frame, still rising, deciding everything. Now an encoder does what the streaming decoder has done since
0.8.5 ([ADR 0002](docs/adr/0002-decoder-memory-frame-arena-and-pool.md); this one is
[ADR 0003](docs/adr/0003-encoder-memory-the-decoders-arena-and-pool.md)):
- **Each `av1_encoder_encode` call is scoped** to the encoder's arena (`dr_alloc_scope`) and frame pool
  (`dr_frame_pool_use`). Its start is the frame start (`av1_encoder_frame_start`): the pool is swept, the eight
  reference slots' frames are rooted, and the arena is rewound (poisoned first when poisoning is on), as are the
  block and candidate arenas.
- **What outlives a frame is kept:** the encoder itself (`av1_encoder_new`, under `dr_persist`), its sequence header
  (copied into `AV1E_SEQBUF`), and the block and candidate arenas, which `av1_enc_new` used to make for every frame
  and now takes as arguments. The reference slots' saved blocks were already their own copies.
- **The output contract:** the temporal unit and reconstruction a call returns are valid until the next call on the
  same encoder, refused or not. `av1_encode_ivf` copies each reconstruction it returns with the new `dr_frame_clone`
  (`src/frame.cyr`: a frame's visible samples in a new frame of its format). `av1_encode_keyframe`'s encoder is never
  called again, so its output stays valid.

**Measured:** a clip settles once the reference ring holds distinct frames and the arena has reached its high-water
mark: at 176x144 with motion and references by the sixth picture, deciding everything by the eighth. From then on a
frame takes nothing from the global allocator. Every stream is byte-identical: the md5 anchors hold, and so does every
encoder case of `make conformance`.

**The gate:**
- A new `av1_enc_inter` section, *the memory bound*. One encoder codes twelve pictures (64x48 deciding nothing, and
  with motion and references; 32x16 deciding everything). The encodes from the ninth picture on take no memory, and
  every frame decodes at once to its reconstruction.
- **The encoder suites run poisoned** (`dr_alloc_set_poison(1)` in all five), and so does `enc-check`, so
  `make conformance`'s encoder cases do too. A pointer an encoder kept past its next call reads 0xA5, and the
  decode = reconstruction checks fail.
- The suites' run helpers (`ie_run`, `ct_run`, `mm_run`, `lt_run`) and two `av1_enc_inter` tests that kept output
  across calls now keep copies. `test_ie_ivf` codes five pictures, so the encoder has reused two reconstructions'
  frames before the end.
- **Witnessed** by five mutants, each killed by the new section or the poisoned suite:
  - no arena reset: 2 MB a frame after settling;
  - no pool sweep: 279 KB a frame;
  - no reference-frame roots: decodes stop matching reconstructions;
  - the sequence header left in the arena: a crash;
  - `av1_encode_ivf` returning its reconstructions uncopied: caught by the five-picture IVF test.

  An unmutated copy passes.

**Found on the way:**
- **The arena's zeroing costs the suites.** Fresh bump memory came back zero for nothing, and large scratch that a
  small picture barely touches stayed virtual. The arena zeroes every allocation, as the decoder's does. That is
  negligible in a real encode (milliseconds a frame), but in the suites:
  - the OOM sweeps' thousands of short-lived encoders now kept all their scratch resident (`av1_enc` 6.9 → 11 GB);
  - poisoning their arenas made them half again as slow (`av1_enc_inter`'s sweeps: 207 s poisoned, 142 s not),
    when a poisoned reset still filled its arena's whole chain (next item).

  So every encoder sweep runs unpoisoned: it witnesses failure codes, not lifetimes. `av1_enc`'s sweeps run each
  encode in a forked child, as `av1_enc_inter`'s and `av1_enc_comp`'s do: peak 8 GB → 15 MB, with the same allocation
  counts (422, 338, 3397, 1656, 424). `av1_enc_inter`'s seven sweeps run in the background, one child process each,
  while the rest of the suite runs. The suite now takes 135 s, against 231 s before the bite and `make test`'s 300 s
  limit.
- **Poisoning cost an encode a third of its time; it now costs nothing measurable.** `make conformance` first ran in
  162 minutes, against 121 at 0.8.9. Timed on one 176x144 clip deciding everything over three pictures, the encode
  took:
  - 37.8 s at 0.8.9;
  - 36.2 s now, unpoisoned (the arena reuses memory the leaking allocator kept taking fresh);
  - 47.5 s poisoned.

  A poisoned reset filled its arena's whole chain, and the search rewinds its block arena at every trial and its
  candidate arena at every candidate. `dr_arena_reset` now fills only what was handed out since the last reset: every
  chunk before the current one (the current chunk only moves forward between resets), and the current one up to the
  bump pointer. The rest of the chain still reads 0xA5 from the reset before. When that reset was not poisoned, the
  whole chain is filled (`DR_ARENA_CLEAN`). Either way, after a poisoned reset the whole chain reads 0xA5, as
  before. The same encode poisoned: 35.8 s, with the same bytes. A new test, `test_dr_arena_poison_span`
  (`tests/drishti.tcyr`), kills six mutants:
  - the flag ignored;
  - the flag always set;
  - the earlier chunks skipped;
  - the current chunk skipped;
  - the current chunk filled a word short;
  - the old whole-chain fill, caught by a stale word past the span that must stay untouched.
- **A test's settle point is its sequence's.** One 32x16 clip deciding everything needs a ninth pooled frame at its
  eighth picture (38,600 bytes, once), while a probe's different clip settled two pictures earlier.

**Gates:**
- `make test`: 53 suites, 36,995 assertions (+22 since the 0.8.9 cut), in 447 s.
- Fuzz: 7,429.
- Bench, vet, lint, fmt, version-check and `distlib --check`: OK. `dist/drishti.cyr` is regenerated, all five
  programs build, and no function name is defined twice.
- `make conformance`: 7709 matched / 0 known-gap / 0 regressed, in 120 minutes. It took 162 minutes before the
  poisoning fix and 121 at 0.8.9.

### Fixed — CI: the encoder suites' OOM sweeps run each encode in a child process (CI red since 0.8.9 bite 3)

**CI had failed on every push since 0.8.9 bite 3** (`33f84a6`; bite 2 was the last green run). Each time, GitHub's
runner was shut down inside `tests/av1_enc_inter.tcyr`, 4 to 12 minutes into the Test step, with no test failing:
the suite peaked at **40 GB** resident, and passed here only because this machine has 59 GB. Everything before its
OOM sweeps stayed under 1.5 GB; the seven sweeps took the rest, 1.0 to 11.8 GB each. A sweep re-runs the whole encode
once per allocation (680 to 4724 allocations a sweep), and the encoder keeps all it allocates, since drishti's
allocator never frees (roadmap 0.8.10, the encoder's memory bound); bite 3's compound sweep, the largest, put it over.
`tests/av1_enc_comp.tcyr`'s one sweep (8400 allocations) held that suite at 23 GB.
- **Each sweep run is made in a forked child** (`ie_forked`, `ct_forked`), whose memory goes back when it exits. The
  child hands back the op's result, `Dr_Alloc_Calls` and `Dr_Alloc_Fail_Left` through a shared page, so
  `dr_alloc_sweep` reads what an in-process run would show it; a child that does not exit normally reports a code no
  op returns, so the sweep stops at that allocation; and one fault-free run in the parent builds the lazily-built
  state first, so the children fail the same allocations as before. Every sweep counts the same allocations as the old
  code: 948, 680, 2673, 3576, 4724, 2428 and 3291, and 8400.
- **Peaks:** `av1_enc_inter` 40 GB → 1.5 GB, `av1_enc_comp` 23 GB → 261 MB. **Time:** 204 s → 232 s and 130 s → 144 s
  (the sweeps cost about 15% more forked), against the 300 s per-suite limit `cyrius test` applies in CI.
  `av1_enc_inter`'s sweeps now run first, while the process is small and a fork cheapest.
- **Witnessed:** an unmutated copy passes; three mutants fail every sweep — a crash under a failed allocation
  (reported at that allocation), the IVF writer's allocation failure reported as `DR_OK`, and the parent dropping the
  child's allocation count. That last one showed three sweeps that never checked their count and so would have passed
  testing nothing; all seven check it now (+3 assertions). A mutant in `dr_ivf_writer_finish`'s failure path was
  equivalent: no sweep reaches it.
- Every other suite measured: `av1_enc_lr` 7.8 GB, `av1_enc` 6.9 GB, `av1_decode` 6.3 GB, `av1_enc_mm` 3.5 GB, the
  rest under 1.2 GB; left as they are.

**Gates:** `make test` 53 suites, **36,976** assertions (+3), every suite run in turn; `lint` and `fmt-check` clean. No
source file changed. CI itself is not verified until the fix is pushed.

### Changed — roadmap: palette, intra block copy and the inter gap on natural motion added to 0.8.10

0.8.9's acceptance found two gaps to `aomenc --cpu-used=8` that no batch held. Both go into 0.8.10, the last encode
batch before the line closes; the count of releases does not grow.
- **The encoder's screen-content tools:** drishti decodes palette and intra block copy but has never coded either, and
  they are most of its gap on synthetic clips (testsrc2 +27.17%, +6.32% with aomenc's turned off). Palette and intra
  block copy decided by RD, intra block copy a per-frame choice too, since `allow_intrabc` turns the frame's
  deblocking, CDEF and loop restoration off; each gated by BD-rate against the encoder without it.
- **The inter gap on natural motion** (+5% to +18%, key frames at parity, the frame structure ruled out): measured
  first, one departure from libaom at a time (the two-start pattern search; the NEWMV not searched again for OBMC,
  warp or wedge; no global motion), then closed where the measurement points.

The acceptance section's bars are re-set to what each measures.

## [0.8.9] - 2026-12-03

**drishti decides every coding tool by rate and distortion.** The fourth encode batch, full RDO: an inter frame's
block may be intra, compound (averaged, distance-weighted, wedge- or difference-masked), inter-intra, or OBMC- or
locally warped, each chooses its interpolation filter, and the inter frame's partition tree is searched; every frame's
deblocking levels, CDEF strengths and loop restoration (self-guided and Wiener) are searched too. Every stream still
decodes in `aomdec` and dav1d to exactly drishti's reconstruction, frame for frame. Against libaom 3.15.3, the batch's
acceptance (gated): with every decision on, drishti needs 24–60% fewer bytes than `aomenc --rt --cpu-used=8` for the
same PSNR on every clip measured, and is within −3% to +31% of `aomenc --cpu-used=8` (+5% to +18% on natural
pictures). Each tool is a `decide` bit, and without it the encoder is the earlier bite's byte for byte (gated by md5);
`decide` 262143 decides everything. Eleven bites and the acceptance, listed below newest first; each figure is BD-rate
over qindex 40 to 200 against the decisions without that bit:
- **The acceptance:** drishti against `aomenc --cpu-used=8`, which is libaom's good-quality usage at speed 6, and
  against `aomenc --rt --cpu-used=8`; a new `make conformance` section holds four of the results to a bar.
- **The motion modes (bite 11):** `AV1ENC_DECIDE_MOTION_MODE` (131072). Every single-reference candidate retried with
  OBMC and LOCALWARP; −8.66% on natural pictures added to motion and references.
- **Inter-intra (bite 10):** `AV1ENC_DECIDE_INTERINTRA` (65536). Smooth and wedge inter-intra for single-reference
  candidates from 8x8 to 32x32; −0.85% to −10.68% added to motion and references.
- **The compound types (bite 9):** `AV1ENC_DECIDE_COMPOUND_TYPE` (32768, with 512). Every compound candidate retried
  distance-weighted, wedge and difference-weighted; −1.30% to −3.40% against average compound.
- **The Wiener filter and RESTORE_SWITCHABLE (bite 8):** `AV1ENC_DECIDE_WIENER` (16384). libaom's good-quality search
  at speed 0, its statistics, solve and rounding equal to libaom's compiled `pickrst.c`; −3.22% and −3.42% alone on
  the natural pictures and mandelbrot.
- **Loop restoration, self-guided (bite 7):** `AV1ENC_DECIDE_LOOP_RESTORATION` (8192). Every frame's `lr_params` and
  each unit's parameters; −8.67% to −11.81% alone, −6.31% on testsrc2 added to everything before it.
- **CDEF (bite 6):** `AV1ENC_DECIDE_CDEF` (4096). Every frame's strengths and each 64x64's index; −9.68% to −20.41%
  added to the inter decisions and deblocking.
- **The deblocking levels (bite 5):** `AV1ENC_DECIDE_LOOP_FILTER` (2048). libaom's `picklpf.c` walk on the decoder's
  own deblocker; −3.72% to −4.70%, −10.0% on 352x288 mandelbrot.
- **The interpolation filter (bite 4):** `AV1ENC_DECIDE_FILTER` (1024). SWITCHABLE inter frames, the decided candidate
  retried smooth and sharp; −0.08% to −1.57%.
- **Compound prediction (bite 3):** `AV1ENC_DECIDE_COMPOUND` (512, with 64). A pair of distinct references,
  averaged, with `reference_select` and SkipModeFrame; −0.7% to −4.9% added to motion and references.
- **The partition search on inter frames (bite 2):** `AV1ENC_DECIDE_INTER_PARTITION` (256). −5.1% to −15.8% against
  the best fixed block size, at six to eight times the encode time.
- **Intra blocks in inter frames (bite 1):** `AV1ENC_DECIDE_INTRA` (128). The key frame's mode searches on an inter
  frame's block; −1.9% to −11.9% (the most on a scene cut).

**Found on the way:**
- `aomenc --cpu-used=8` is libaom's good-quality speed 6: its good-quality speed features end at 6, so speeds 6 to 9
  code the same stream byte for byte. Every `--cpu-used=8` stream `make conformance` generates is a speed-6 stream.
- Where drishti still loses to the good-quality usage: not its frame structure (aomenc in drishti's structure keeps
  much the same lead); on synthetic pictures, palette and intra block copy, which drishti's encoder never codes; and
  inter coding of natural motion, +5% to +18%, the part not yet measured. Key frames are at parity. Neither the
  screen-content tools nor the inter gap is on the roadmap yet.
- `av1_write_motion_mode` silently dropped a motion mode it could not code, leaving a stream that is not the record;
  it now refuses with DR_ERR_BOUNDS (bite 11).
- Self-checks that agree with themselves: a wedge index left out of the rate passed a self-check that re-costed the
  rate through the same helper (bite 10), and a partition bound made too eager passed one that compared the search
  with itself (bite 2). Each has an independent witness now.
- Known answers that cannot see a fault: all-skip blocks cannot witness coefficient contexts (bite 1, a desync only
  aomdec saw); lossless ones cannot witness distortion (bite 2); blurred fields keep loop filter level 0, so no
  "after deblocking" case had deblocked (bite 7).
- Cutting the search's own decisions for speed gave back a third to nearly all of its gain (bite 2); and an OOM sweep
  re-runs the whole encode once per allocation, so with intra blocks on it tried to use 56 GB (bite 1).

The batch's limits, from the roadmap: a fixed qindex and no rate control (0.8.10); no extended partitions, palette,
intra block copy or global motion decisions; a NEWMV searched once, by SAD on the SIMPLE prediction. With every
decision on, drishti takes hundreds to thousands of times aomenc's encode time.

**Gates at the cut:**
- `make test`: 53 suites, **36,973** assertions (+1,143 since 0.8.8; three new suites, `av1_enc_lr`, `av1_enc_comp`
  and `av1_enc_mm`). Its first run at the cut shared the machine with `make conformance` and stopped at
  `av1_enc_inter`, killed at `make test`'s 300-second per-suite limit; run alone, every suite passes.
- `make fuzz`: **7,429** assertions (4 harnesses).
- bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` all green; `dist/drishti.cyr` regenerated
  (v0.8.9); all five programs build.
- `make conformance`: **7709 matched / 0 known-gap / 0 regressed / 0 skipped** (was 5109 at 0.8.8; 121 minutes),
  including 158 clips drishti encodes with inter frames, 48 BD-rate cases, and the four acceptance cases at exactly the
  measured values.
- One new module (50 in all), `av1_enc_lr`. `drishti_version()` = 8009.

### Added — 0.8.9's acceptance: drishti deciding everything, measured against `aomenc --cpu-used=8` and gated

**The batch's acceptance, "output competitive enough to compare against `aomenc --cpu-used=8`", is measured.** drishti
deciding everything (`decide` 262143, the partition searched from 8x8) against libaom 3.15.3's aomenc on the same
clips, each stream scored the same way: the IVF file's bytes, and the PSNR of what aomdec outputs over every sample of
every plane of every picture (enc-check's RD line; drishti's streams decode in aomdec to its reconstruction, checked at
every point). BD-rate over qindex 40 to 200, aomenc at the matching `--cq-level` (qindex / 4), one thread. Positive:
drishti needs that many more bytes than aomenc for the same PSNR; in parentheses, the inter frames alone (each
encoder's own key frame as their reference, so only indicative).

| Clip | against `aomenc --cpu-used=8` | against `aomenc --rt --cpu-used=8` |
|---|---|---|
| natural pictures (trees), 176x144, six pictures | +14.79% (+43.47%) | −29.78% (+1.51%) |
| natural pictures, 176x144, thirty pictures | +4.93% (+6.58%) | −24.20% (−19.74%) |
| natural pictures, 352x288, six pictures | +18.33% (+56.91%) | −32.67% (−0.49%) |
| mandelbrot, scrolled, 176x144 | −3.19% (+26.51%) | −37.06% (+3.42%) |
| mandelbrot, scrolled, 352x288 | −0.85% (+28.87%) | −46.58% (−20.95%) |
| testsrc2, scrolled, 176x144 | +27.17% (+23.11%) | −60.45% (−58.42%) |
| scene cut, 176x144 | +31.23% (+25.59%) | −35.65% (−28.11%) |

**`aomenc --cpu-used=8` is libaom's good-quality usage at speed 6.** Its help gives 0..6 for the good-quality usage
and 5..12 for real time; it accepts up to 9 for good quality (`av1/av1_cx_iface.c`), but its good-quality speed
features end at speed 6 (`av1/encoder/speed_features.c` `set_good_speed_features_*`), so speeds 6, 7, 8 and 9 code
the same stream byte for byte (checked on three clips, two quantizers); 10 is refused. So the roadmap's command is
aomenc's fastest distinct good-quality encoder, and real-time speed 8 (`--rt`) is the other reading; drishti is
measured against both.
(Every `--cpu-used=8` stream `make conformance` has generated since 0.7.x is a speed-6 stream; nothing there depends
on the speed.)

**It holds.** drishti's output sits between the two: it beats real-time speed 8 on every clip, by 24% to 60%, and is
within −3% to +31% of the good-quality usage — +5% to +18% on natural pictures, ahead of it on mandelbrot. Where the
rest of the gap is, measured with aomenc alone:
- **not drishti's frame structure.** aomenc's good-quality usage in drishti's structure (no lookahead, so no hidden
  ALTREF; no TPL, no delta q; every frame at one qindex, `--min-q` = `--max-q`) is ahead by much the same: +14.84% on
  the natural pictures, +29.31% on testsrc2, +5.44% over thirty natural pictures, −3.72% on mandelbrot. The frame
  structure and the frame-level qindex ladder (roadmap 0.8.10) are not where drishti loses;
- **on synthetic pictures, palette and intra block copy.** libaom's screen-content detection turns them on for testsrc2,
  and drishti's encoder codes neither: without them (`--enable-palette=0 --enable-intrabc=0`) aomenc is ahead by +6.32%
  on testsrc2 and +15.34% on the scene cut, not +27.17% and +31.23%;
- **key frames are at parity.** A key frame alone, against aomenc's in drishti's structure: −0.22% and +1.84% on the
  natural pictures, −1.59% and −2.01% on mandelbrot (testsrc2 +57.63%: palette again);
- **so what remains is inter coding of natural motion**, +5% to +18% over the whole stream. Not yet measured which
  part; the candidates are the departures each bite recorded from libaom: drishti's motion search is a pattern
  search from two starts (0.8.8 bite 3), and its OBMC and warp trials keep the candidate's vector where libaom
  re-searches a NEWMV and refines a warped one (bite 11).

**It costs time:** with every decision on, drishti takes hundreds to thousands of times the good-quality usage's
encode time, and thousands of times real-time speed 8's (six natural pictures at 176x144: about 470 s an encode
against 0.5 s and 0.1 s, measured under load; one encode alone 344 s). The acceptance is about output; speed is not
in it.

**The gate.** A new `make conformance` section, *0.8.9's acceptance*: `rdcase` takes aomenc as its first configuration
(`aomgood` / `aomrt`, scored by `aompt`: aomenc's stream, aomdec's output, its squared error from `cmp -l`), and holds
drishti's BD-rate against it to a bar some way outside the measured value, for libaom to move:
- **the natural pictures**, at most +25% against `aomenc --cpu-used=8` (measured +14.79%) and −15% against
  `--rt --cpu-used=8` (−29.78%);
- **testsrc2**, at most +40% (+27.17%) and −40% (−60.45%).

drishti's curve on a clip is encoded and judged once (`RD_MEMO`) and held to both. The gate's aomenc streams are
byte-identical to the measurement's, and its squared error equals numpy's at every point checked. The BD encodes'
timeout is now 1200 s (a full-decision encode takes up to ~350 s, more under load).

**Gates:** no source changed, so `make test`, fuzz and the rest stand as after bite 11. The new section's four cases,
run alone through the gate's own functions: all pass at exactly the measured values (+14.79%, −29.78%, +27.17%,
−60.45%), drishti's ten streams decoding in aomdec and dav1d to its reconstruction on every frame; a bar set past the
measured value fails, and two existing BD-rate cases through the changed `rdcase` give bite 11's values exactly. The
whole `make conformance` with the section in it ran at the cut: 7709 matched / 0 known-gap / 0 regressed / 0 skipped,
the four cases at the same values.

### Added — 0.8.9 bite 11: the motion modes — OBMC and local warp, by RD

**drishti's inter blocks can take a motion mode.** A new `decide` bit, `AV1ENC_DECIDE_MOTION_MODE` (131072), enables
warped motion in the sequence (`enable_warped_motion`) and has every inter frame code `is_motion_mode_switchable` and
`allow_warped_motion`, so each single-reference block of 8x8 or more with an inter neighbour above or left codes its
motion mode (5.11.27). Every single-reference candidate is tried again with OBMC (7.11.3.10: the neighbours'
predictions blended over its top and left edges) and with LOCALWARP (7.11.3.5: warped by the model its neighbours'
vectors fit, 7.11.3.8). It acts within the inter decision that motion, references or intra blocks turn on (32, 64 or
128), as inter-intra does; alone it decides nothing, the stream the same byte for byte. Without the bit every stream
is bite 10's byte for byte (sixteen streams compared with bite 10's encoder, `decide` 131071 among them). `decide`
262143 decides everything; 262144 is refused. With this bite every item the roadmap lists for 0.8.9 is done.

**The search** follows libaom's `motion_mode_rd` (`av1/encoder/rdopt.c`), which weighs SIMPLE_TRANSLATION, OBMC_CAUSAL
and WARPED_CAUSAL for each single-reference mode before its inter-intra modes:
- **every single-reference candidate**, after its own trial and before inter-intra, is tried again with OBMC, then
  with LOCALWARP, where the frame lets the block take them — each a full trial (its residual pass, its mode info and
  coefficients costed, its reconstruction's error), kept only where cheaper than the decision so far;
- **where the frame lets it** (`av1_enc_mm_allowed`): read_motion_mode's own gate at the candidate's reference and
  vector — a block at least 8 wide and high, an inter neighbour above or left (`has_overlappable_candidates`), and for
  LOCALWARP warp samples (`find_warp_samples`) from which the decoder's model is one it warps with (7.11.3.8
  LocalValid, 7.11.3.6 warpValid), as libaom tries WARPED_CAUSAL only where `av1_find_projection` succeeds;
- **the record**: a new setter, `av1_fb_set_motion_mode` (src/av1_intermode.cyr), leaves what `read_motion_mode`
  leaves, and for LOCALWARP the filter `read_interp_filters` derives for a block that codes none. The encoder's pass
  gives a LOCALWARP trial the samples the decoder's `read_motion_mode` would leave before its prediction reads them.

Two departures from libaom: it searches a NEWMV again against the OBMC prediction (`av1_single_motion_search`) and
refines it for the warp (`av1_refine_warped_mv`); drishti keeps the candidate's vector. And libaom prunes OBMC by
per-frame statistics (`prune_obmc_prob_thresh`); drishti tries it wherever the frame lets it.

**The writer refuses what it cannot code.** `av1_write_motion_mode` used to drop a motion mode the gate does not code
— anything but SIMPLE where it codes nothing, LOCALWARP on the `use_obmc` branch — leaving a stream that is not the
record. It now refuses it with DR_ERR_BOUNDS before any symbol, as `av1_write_ref_frames` refuses an unrepresentable
pair. The 5.11.27 round-trip tests now hold each such case to the refusal.

**The decoder keeps each block's motion mode** in its MV grid (`AV1MIR_MOTIONMODE`, drishti's own: no spec array, no
decoding process reads it), so a test and `make conformance` can count what the decoder decoded.

**What it buys.** BD-rate over qindex 40 to 200 in 16x16 blocks (176x144, six pictures):

| Clip | Added to motion and references (`decide` 131168 vs 96) | Added to everything else (261728 vs 130656) |
|---|---|---|
| natural pictures (trees) | −8.66% (−12.06% over the inter frames) | −6.42% (−9.28%) |
| mandelbrot, scrolled | −3.59% (−5.15%) | +0.09% (+0.15%) |
| testsrc2, scrolled | −1.52% (−2.00%) | −0.21% (−0.24%) |
| scene cut | −1.46% (−2.10%) | +0.28% (+0.41%) |

The natural pictures take it most: trees move in ways no single translation predicts, and a block's neighbours' vectors
fit a warp or blend over its edges. On the synthetic clips, with everything else on, the other inter tools already
take most of what the motion modes offer, and the in-loop filters the rest: OBMC smooths a block's edges, which
deblocking and CDEF then do again, and each block's choice is weighed before them. The scene cut with every inter tool
but no in-loop filter gains −0.20%; with the filters it loses 0.28%.

**It costs time:** about 1.9 times the encode time at `decide` 96 (five encodes of the six natural pictures, 14 s to
27 s), and 5% more with everything else on (184 s to 193 s): two more trials for every single-reference candidate
the frame lets take them. Measured as paired runs under the same machine load.

**The gate.** `programs/enc-check.cyr`'s INTER line gains `obmc=` and `warp=`: the cells of an inter block the decoder
decoded in OBMC and in LOCALWARP, from its grid. `make conformance`:
- **12 motion-mode cases** (`d131168`, `d131424`, `d132192`, `d262143`): every format and depth, both superblock
  sizes, a scene cut, odd sizes, the partition search, the filter choice, everything, and a lossless one, each held to
  aomdec and dav1d frame for frame. A lossy case must read a cell of a motion mode; tokens `_obmc` and `_warp` demand
  an OBMC and a LOCALWARP cell (eleven cases read both, the lossless one OBMC);
- the md5 anchors apply only without 131072 as well;
- **four BD-rate cases**: the motion modes added to motion and references on the natural pictures, the mandelbrot clip
  and the testsrc2 clip, at −4%, −1.5% and −0.6% (measured −8.66%, −3.59%, −1.52%), and added to everything else on
  the natural pictures, at −3% (−6.42%).

**Tests** (`tests/av1_enc_mm.tcyr`, a new suite, 123 assertions in about 22 seconds):
- **answers known by construction**, in 8x8, 16x16 and 32x32 blocks: a picture BUILT block by block, in decode order,
  by the decoder's own prediction (`av1_inter_predict` on a decoder tile under the inter frame header the encoder
  codes, each block stored as the decoder stores it) from blurred noise — blocks of even rows SIMPLE at whole-sample
  vectors of their own, blocks of odd rows at the zero vector with OBMC or LOCALWARP — is coded losslessly with exactly
  those motion modes, cell for cell as the decoder reads them, every block skip. Without the bit the same picture
  needs a residual. Its precondition is held too: every block decodes at the vector it was built with;
- **the gate is the writer's**: with a self-check on (`Av1_Enc_Mm_Verify`), every candidate's allowed modes are held
  to what `av1_write_motion_mode` codes for it, and a LOCALWARP the writer codes but the search skips to a model the
  decoder does not warp with;
- **sequences** in every format and depth, odd sizes, 128x128 superblocks, lossless (every picture back), with the
  filter choice, with inter-intra, and with every decision under the partition search's self-check;
- **the record setter**: its fields, LOCALWARP's filter, and its refusals;
- the bit without the inter decision decides nothing (byte for byte); the decide refusal; the OOM sweep.

Decoder side: the grid's motion mode after OBMC and LOCALWARP tiles decode (`tests/av1_intertile.tcyr`), its store
(footprint, clipping, nothing written past the grid; `tests/av1_mv.tcyr`), and the writer's refusals
(`tests/av1_intermode.tcyr`).

**Mutation testing**, with the canary: **39 mutants, 36 killed, 3 equivalent** (32 in the encoder against the new
suite; 3 in the writer against `tests/av1_intermode.tcyr`, 4 in the grid's store against `tests/av1_mv.tcyr`). The
first run left six alive that should not have been, each changing the streams or able to:
- **the motion modes skipped for GLOBALMV candidates**, and **for NEWMV ones**: every known answer has another
  candidate at the same vector, so a decision restricted to some candidates still found the exact mode;
- **a local warp model the decoder does not warp with** (7.11.3.8's LocalValid or 7.11.3.6's warpValid) no longer
  screened out: on these clips those candidates never won;
- **the decision's cost left stale** after a motion mode won: the decision stayed exact on every known answer;
- **the gate's MV context left at another candidate's references**: harmless only because the candidate's own trial
  had just set them.

Two exact invariants on every decision, under the self-check, kill all six: the decided candidate, trialled again,
costs what the decision says; and no single-reference candidate, in a motion mode its gate allows, costs less. The
self-check now also holds LOCALWARP's screen both ways against a model rebuilt from the writer's samples (1,770
candidates in the sequences, 10 in the known answers, code a LOCALWARP the decoder would not warp). The equivalents:
the filter gate given the candidate's motion mode (the setter already gives a LOCALWARP record the derived filter, so
a SMOOTH or SHARP retry of it costs the same: time only), a tie between two full trials, and the intra block's SIMPLE
in the grid (the grid starts zeroed every frame; the store keeps the encoder's grid the decoder's after an inter trial
loses to intra). Both clips byte-identical for each.

**Gates after bite 11:** `make test` 53 suites, **36,973** assertions (+415: the new suite's 123, the grid store's
footprint and guard, the writer's refusals); `make fuzz` **7,429**; bench, `vet`, `lint`, `fmt-check`, `version-check`
and `distlib --check` green, all programs build, `dist/drishti.cyr` regenerated; `make conformance` **7645 matched / 0
known-gap / 0 regressed / 0 skipped** (+313: the 12 motion-mode clips, every frame judged against aomdec and dav1d,
and the four BD-rate cases, each of whose decoded frames is judged too), in 92 minutes.

### Added — 0.8.9 bite 10: inter-intra — a single-reference block blended with an intra prediction, by RD

**drishti's inter blocks can blend in an intra prediction.** A new `decide` bit, `AV1ENC_DECIDE_INTERINTRA` (65536),
enables inter-intra in the sequence (`enable_interintra_compound`) and tries every single-reference candidate of
BLOCK_8X8 to BLOCK_32X32 again with its prediction blended with an intra one (5.11.28, 7.11.3.13): smooth inter-intra
and wedge inter-intra. It acts within the inter decision that motion, references or intra blocks turn on (32, 64 or
128), as the filter choice does; alone it decides nothing, the stream the same byte for byte. Without the bit every
stream is bite 9's byte for byte (fifteen streams compared with bite 9's encoder). `decide` 131071 decides everything;
131072 is refused. The OBMC and local warp motion modes are the bite after this one.

**The search** follows libaom's `av1_handle_inter_intra_mode` (`av1/encoder/compound_type.c`), which weighs smooth and
wedge inter-intra for each single-reference mode:
- **every single-reference candidate**, after its own trial, is tried again twice — smooth inter-intra in its best
  `interintra_mode`, then wedge inter-intra (where the block size has a wedge codebook) in its best mode and
  `wedge_index` — each a full trial, kept only where cheaper than the decision so far;
- **the modes and the wedge are picked first** (`av1_enc_ii_pick`): the candidate's luma inter prediction made once
  (`av1_mc_pred_core` at final precision, as `av1_mc_pred_interintra_w` makes it), each mode's intra prediction once
  (`av1_intra_predict_gen`, II_SMOOTH_PRED the intra SMOOTH_PRED, at the block's neighbours as the decoder reads
  them), and every mask — each mode's smooth one, each `wedge_index` at `wedge_sign` 0 — blended as the decoder blends
  them; for each kind the least RDCOST of the blend's luma error against the source and the inter-intra symbols' rate
  wins (`av1_enc_mask_select`), as libaom's `compute_best_interintra_mode` / `compute_best_wedge_interintra` weigh a
  model of the same error;
- **the record**: a new setter, `av1_fb_set_interintra` (src/av1_intermode.cyr), leaves what `read_interintra_mode`
  and its caller leave: `RefFrame[ 1 ]` INTRA_FRAME, the mode, the wedge at sign 0, and the compound type
  `read_compound_type` derives (COMPOUND_INTRA, or COMPOUND_WEDGE).

Two departures from libaom: it keeps one of smooth and wedge by an estimate before its full RD, drishti tries both in
full; and it refines a wedge's NEWMV against the mask (`av1_compound_single_motion_search`), drishti keeps the vector.

**What it buys.** BD-rate over qindex 40 to 200 in 16x16 blocks (176x144, six pictures):

| Clip | Added to motion and references (`decide` 65632 vs 96) | Added to everything else (130656 vs 65120) |
|---|---|---|
| testsrc2, scrolled | −10.68% (−14.11% over the inter frames) | −4.62% (−6.60%) |
| mandelbrot, scrolled | −2.30% (−3.04%) | +0.03% (+0.10%) |
| scene cut | −6.04% (−8.52%) | −3.28% (−4.94%) |
| natural pictures (trees) | −0.85% (−1.08%) | −0.28% (−0.39%) |

The synthetic gradients take it most: an intra blend restores what motion alone predicts poorly. On mandelbrot, with
everything else on, the other decisions already take what it offers.

**It costs time:** about 2.5 times the encode time at `decide` 96 (3.1 s to 7.8 s for six natural pictures at
176x144), and 17% more with everything else on (26.1 s to 30.4 s): two more trials for every single-reference
candidate of 8x8 to 32x32.

**The gate.** `programs/enc-check.cyr`'s INTER line gains `ii=`: the cells the decoder reads with an inter `RefFrame[ 0
]` and `RefFrame[ 1 ]` INTRA_FRAME. `make conformance`:
- **12 inter-intra cases** (`d65632`, `d98912`, `d100320`, `d131071`): every format and depth, both superblock sizes,
  a scene cut, odd sizes and a lossless one, each held to aomdec and dav1d frame for frame. A lossy case must read an
  inter-intra cell, and so must an `_ii` case (lossless included: all twelve carry it). Case names' `d` token now takes
  six digits;
- the md5 anchors apply only without 65536 as well;
- **four BD-rate cases**: inter-intra added to motion and references on testsrc2, the scene cut and the natural
  pictures, at −5%, −3% and −0.4% (measured −10.68%, −6.04%, −0.85%), and added to everything else on testsrc2, at −2%
  (−4.62%).

**Tests** (`tests/av1_enc_comp.tcyr`, which now holds the inter-intra tests too: 126 assertions, +51, in about two
minutes):
- **answers known by construction**, in 16x16 blocks and in 32x32 ones (the largest inter-intra allows): a picture
  BUILT block by block by the decoder's own inter-intra prediction
  (`av1_mc_pred_interintra_w`) from its reference — a smooth blend in each block's own mode, or a wedge of its own mode
  and index, each block's intra half from the blocks built before it — is coded losslessly inter-intra in every block
  with no residual: the decoder reads `RefFrame[ 1 ]` INTRA_FRAME in every cell and every block skip. Without the bit
  the same picture needs a residual;
- **the pick is the decoder's**: with a self-check on (`Av1_Enc_Ii_Verify`), every smooth and wedge choice is held to
  `av1_inter_predict`'s own prediction of the candidate so chosen, its luma error against the source the pick's, and
  its rate costed again from the record that prediction used (`av1_enc_ii_rate_fb`);
- **sequences** in every format and depth, odd sizes, lossless (every picture back), with the compound types, and with
  every decision under the partition search's self-check;
- **the record setter**: its fields and refusals (a compound record, sizes outside 8x8 to 32x32, a mode or wedge out of
  range);
- the bit without the inter decision decides nothing (byte for byte); the decide refusal; the OOM sweep now with
  inter-intra too.

**Mutation testing**, with the canary: **27 mutants, 26 killed, 1 equivalent.** The first run left two alive that
should not have been:
- **inter-intra kept off 32x32 blocks**, the largest it allows: no test reached 32x32. The known answer is now built in
  32x32 blocks too;
- **the wedge index left out of the rate**: the streams changed (by 8 to 13 bytes on the clips), but the self-check
  costed the rate again through the same helper, so it agreed with itself. It now costs the record the setter built,
  the one the decoder's prediction used.

The equivalent: a tie between two full trials, taken either way (both clips byte-identical).

**Gates after bite 10:** `make test` 52 suites, **36,558** assertions (+51); `make fuzz` **7,429**; bench, `vet`,
`lint`, `fmt-check`, `version-check` and `distlib --check` green, all programs build, `dist/drishti.cyr` regenerated;
`make conformance` **7332 matched / 0 known-gap / 0 regressed / 0 skipped** (+313: the 12 inter-intra clips, every
frame judged against aomdec and dav1d, and the four BD-rate cases, each of whose decoded frames is judged too), in 83
minutes.

### Added — 0.8.9 bite 9: the compound types — distance-weighted, wedge and difference-weighted compound, by RD

**drishti's compound blocks can weight and mask their two predictions.** A new `decide` bit,
`AV1ENC_DECIDE_COMPOUND_TYPE` (32768), with `AV1ENC_DECIDE_COMPOUND` (512), enables masked and distance-weighted
compound in the sequence (`enable_masked_compound`, `enable_jnt_comp`) and tries every compound candidate again as
COMPOUND_DISTANCE, COMPOUND_WEDGE and COMPOUND_DIFFWTD (5.11.29, 7.11.3.11–15). Without the bit every stream is bite 8's
byte for byte (fifteen streams compared with bite 8's encoder); the bit without 512 decides nothing, the stream the
same byte for byte. `decide` 65535 decides everything; 65536 is refused. Inter-intra and the motion modes (OBMC, local
warp) are the bites after this one.

**The search** follows libaom's `av1_compound_type_rd` (`av1/encoder/compound_type.c`):
- **every compound candidate**, after its own trial, is tried again with each type in libaom's order — distance-weighted
  (where the sequence enables it), wedge (where the block size has a wedge codebook), difference-weighted — each a full
  trial (its residual pass, its mode info and coefficients costed, its reconstruction's error), kept only where
  cheaper than the decision so far;
- **a masked type's mask is picked first**: every `wedge_index` with each `wedge_sign` (32 masks), or both `mask_type`s.
  The two references' intermediate predictions are made once (`av1_mc_pred_core`, as `av1_mc_pred_compound` makes
  them), each mask is the decoder's own (`av1_wedge_mask_build`, `av1_diffwtd_mask_build`), each blend 7.11.3.14's;
  the least RDCOST of the blend's luma error against the source and the mask's symbols wins — as libaom's
  `pick_wedge` / `pick_interinter_seg` weigh a model of the same luma error;
- **the record**: a new setter, `av1_fb_set_comp_type` (src/av1_intermode.cyr), leaves what `read_compound_type`
  leaves for each type (`comp_group_idx`, `compound_idx`, the wedge or the mask type) and refuses a wedge where the block
  size has no codebook.

Two departures from libaom: it picks each mode's type by a model of its rate and distortion and runs one full RD;
drishti tries every type in full. And libaom refines a wedge's NEWMV halves (`interinter_compound_motion_search`);
drishti keeps the candidate's vectors.

**Why every candidate.** The first version tried the types on the cheapest average-compound candidate alone, as bite 4
retries the filter on the decided one. The suite's known answers found it short: on noise, a sub-sample vector pair is
the cheapest average, and the exact type sits at zero motion. Trying every candidate, as libaom does, about tripled the
gain (−1.08% to −3.14% on testsrc2, −0.21% to −1.30% on the natural pictures) for about 2.6 times the encode time at
`decide` 608.

**What it buys.** BD-rate over qindex 40 to 200 in 16x16 blocks (176x144, six pictures):

| Clip | Added to average compound (`decide` 33376 vs 608) | Added to everything else (65120 vs 32352) |
|---|---|---|
| testsrc2, scrolled | −3.14% (−4.19% over the inter frames) | −2.08% (−2.92%) |
| mandelbrot, scrolled | −3.40% (−5.02%) | −3.03% (−4.64%) |
| scene cut | −1.65% (−2.39%) | −1.65% (−2.41%) |
| natural pictures (trees) | −1.30% (−1.70%) | −0.75% (−1.01%) |

**It costs time:** about 2.7 times the encode time at `decide` 608 (4.9 s to 13.1 s for six natural pictures at
176x144), and 40% more with everything else on (17.7 s to 24.7 s) — three more trials for every compound candidate.

**The gate.** `programs/enc-check.cyr`'s INTER line gains `masked=` and `distwtd=`: the compound cells the decoder
reads with `comp_group_idx` 1 (wedge or difference-weighted) and with `compound_idx` 0 (distance-weighted), from its
CompGroupIdxs / CompoundIdxs grid. `make conformance`:
- **12 compound-type cases** (`d33376`, `d34784`, `d65535`): every format and depth, both superblock sizes, a scene cut,
  odd sizes and a lossless one, each held to aomdec and dav1d frame for frame. A lossy case must read a cell of a new
  type; new tokens `_ctm` and `_ctd` demand a masked and a distance-weighted cell (ten cases read both);
- the md5 anchors apply only without 32768 as well;
- **four BD-rate cases**: the types added to average compound on testsrc2, mandelbrot and the natural pictures, at
  −1.5%, −1.5% and −0.6% (measured −3.14%, −3.40%, −1.30%), and added to everything else on mandelbrot, at −1.5%
  (−3.03%).

**Tests** (`tests/av1_enc_comp.tcyr`, a new suite, 75 assertions in about 47 seconds — the inter suite runs near
`make test`'s per-suite limit):
- **answers known by construction**: a picture BUILT by the decoder's own compound prediction from its two references —
  distance-weighted over the whole frame (the weights 7.11.3.15 gives it, 11 and 5, worked out by hand from the
  spec's tables), or block by block with a wedge of each block's own index and sign, or a difference-weighted mask of
  each block's own type — is coded losslessly with that type in every block and no residual. The decoder reads every
  block's type (its grids) and every block skip, which only the exact type, wedge and sign can give. Without the bit
  the same pictures need a residual;
- **the mask pick is the decoder's**: with a self-check on (`Av1_Enc_Cm_Verify`), every pick is held to
  `av1_inter_predict`'s own prediction of the candidate with the mask picked: its luma error against the source is
  the pick's;
- **sequences** in every format and depth, odd sizes, 128x128 superblocks, lossless (every picture back), and with
  every decision under the partition search's self-check, each decoding to its reconstruction, with blocks of the new
  types read in 4:2:0, 10-bit 4:2:2 and 12-bit 4:4:4;
- **the record setter**: each type's `comp_group_idx` and `compound_idx`, its wedge or mask, and its refusals;
- **the mask choice** (`av1_enc_mask_select`) by hand: the rate decides between equal errors, the first of a tie is
  kept, the error first; and in the self-check, the rate each pick weighed is its wedge_index's costed again;
- the bit alone decides nothing (byte for byte); the decide refusal; **the OOM sweep** (on the smallest input that
  reaches the types: it re-runs the whole encode once per allocation).

**Mutation testing**, with the canary: **35 mutants, 33 killed, 2 equivalent.** The first run left two alive that
should not have been: the mask pick's rate dropped, and a later mask winning a tie. Both changed the streams (by 13 to
73 bytes on the clips), yet nothing could see them — a picked wedge leaves no trace in the decoder's grids, and only
near-ties move. The choice became a function of each mask's error and rate (`av1_enc_mask_select`), held to answers
worked out by hand, and the self-check now costs the picked mask's rate again, which also catches the rates zeroed
where they are stored (a mutant the second run added). The equivalents: a tie between two candidates' or two types'
full trials, taken either way — exact RD ties do not arise (both clips byte-identical).

**Gates after bite 9:** `make test` 52 suites, **36,507** assertions (+75: the new suite); `make fuzz` **7,429**;
bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` green, all programs build, `dist/drishti.cyr`
regenerated; `make conformance` **7019 matched / 0 known-gap / 0 regressed / 0 skipped** (+313: the 12 compound-type
clips, every frame judged against aomdec and dav1d, and the four BD-rate cases, each of whose decoded frames is judged
too), in 67 minutes.

### Added — 0.8.9 bite 8: loop restoration's Wiener filter and RESTORE_SWITCHABLE, searched by RD

**drishti's restoration units can take the Wiener filter.** A new `decide` bit, `AV1ENC_DECIDE_WIENER` (16384), searches
each restoration unit's Wiener filter (5.11.58, 7.17.4): alone, or beside the self-guided filter (8192), when a plane of
more than one unit may also be RESTORE_SWITCHABLE, each unit taking whichever filter, or none, costs least. Without the
bit every stream is bite 7's byte for byte (twelve streams across every format, depth and both superblock sizes,
compared with bite 7's encoder). `decide` 32767 decides everything; 32768 is refused.

**The search** (`src/av1_enc_lr.cyr`) follows libaom's `search_wiener` and `search_switchable` at its good-quality
speed 0 (`av1/encoder/pickrst.c`):
- **the statistics** (`av1_compute_stats`): M, the source against each sample of the unit's window (5x5, below), and
  H, the window's samples against each other, about the unit's mean, divided by 4 at 10 bits and 16 at 12;
- **the filter fitted to them** (`wiener_decompose_sep_sym`): four rounds of solving for the vertical taps with the
  horizontal ones fixed and back, each a small system eliminated in integers (`linsolve_wiener`, its pivoting and
  overflow scaling as written), rounded to the coded taps (`finalize_sym_filter`, its `int16_t` store included);
- **kept** only where it scores better than the identity filter (`compute_score`), then **refined** tap by tap from a
  step of 4 against the filtered unit's error (`finer_search_wiener`, its loop exits as written);
- **the RD**, unit by unit in coding order: RESTORE_WIENER or RESTORE_NONE by libaom's RDCOST, the bits the writer's
  own against the frame's starting CDFs, the RefLrWiener predictor followed as the decoder follows it; under
  RESTORE_SWITCHABLE the least of none, Wiener and self-guided, a filter whose error is above the unrestored one not
  weighed (libaom's prune), with predictors of its own;
- **each plane** RESTORE_NONE, WIENER, SGRPROJ or (with more than one unit) SWITCHABLE by the RDCOST of its units'
  totals, a tie to the earlier.

**The window** is 5x5, luma's too: libaom's good-quality speed 0 narrows luma's 7x7 (`reduce_wiener_window_size`;
its all-intra speed 0 keeps 7x7), so of the 7 taps luma codes the outermost stays 0. Both were measured: with the Wiener
filter alone, -3.22% against -3.24% on the natural pictures below and -3.42% against -3.30% on mandelbrot; with
everything else on, -0.37% against -0.55% on mandelbrot and +0.20% against +0.03% on the natural pictures — a wash,
and 5x5 is the faster. The functions take any window, and the suite holds the 7x7 one to libaom too.

The departure is bite 7's, toward the decoder: the statistics are taken over the samples the decoder's filter reads
(`av1_lr_get_source_sample`, each stripe's own, the frame before CDEF outside it), where libaom takes them over its CDEF
output alone; and every error the refinement weighs is the decoder's output, so the error a unit reports is the
decoder's, and the frame's the reconstruction's.

**How the statistics are formed.** libaom's loop adds a product per pair of window samples at every sample (325 for
the 5x5 window, 1,225 for the 7x7), for every unit of every size. Each entry of H is a sum, over a rectangle of the
unit, of one product of two samples a fixed lag apart; so drishti lays each stripe's samples out once and forms one
integral image per lag (41 for the 5x5 window, 85 for the 7x7; one more per window sample for the source against it;
two for the plain sums): every unit of every size reads its entries as rectangle sums, centred on its mean afterwards.
The same integers, held to libaom's literal loop over the decoder's samples for every unit.

**What it buys.** BD-rate over qindex 40 to 200 in 16x16 blocks (176x144):

| Clip | Added to everything else (`decide` 32352 vs 15968) | Added to the self-guided filter alone (24576 vs 8192) | Alone (16384 vs 0) |
|---|---|---|---|
| testsrc2, scrolled | 0.00% (the self-guided filter wins every unit: the same stream) | 0.00% (the same) | −0.24% |
| mandelbrot, scrolled | −0.37% (−0.48% over the inter frames) | −0.66% (−0.79%) | −3.42% |
| scene cut | −0.24% (−0.33%) | −0.07% (−0.09%) | −0.11% |
| natural pictures (trees against the sky) | +0.20% (+0.34%) | −0.51% (−0.60%) | −3.22% |

The natural pictures are libaom's published `av1-1-b8-02-allintra` as aomdec decodes it, scaled; the synthetic clips,
where the self-guided filter takes nearly every unit, gain little. On a **key frame alone** (352x288, its modes,
levels and strengths decided: 30735 vs 14351) the Wiener filter gains −1.03% on the natural picture and −0.11% on
mandelbrot. With everything else on, the six natural pictures come out +0.20%: each frame's choice pays (the key
frame's −1.03%), and the restored references then predict the next frames no better — reported as measured.

**It costs little time:** about 3% more encode time with everything else on at 176x144 (17.5 s to 18.0 s for six
natural pictures), within the noise at 352x288. The statistics are integral images, and the refinement filters each
unit a few dozen times.

**The gate.** `programs/enc-check.cyr`'s INTER line gains `lrw=` / `lrs=` / `lrsw=` (units coded with the Wiener and
the self-guided filter, and RESTORE_SWITCHABLE planes). `make conformance`:
- **12 Wiener cases** (`d16384`, `d16480`, `d24576`, `d30816`, `d32352`, `d32480`, `d32767`): every format and depth,
  both superblock sizes, a scene cut, a 99x61 clip and a lossless one, each held to aomdec and dav1d frame for frame;
- **two new tokens:** an `_lrwiener` case must read a unit coded with the Wiener filter (six cases do), an `_lrswitch`
  case a RESTORE_SWITCHABLE plane and units of both filters (the CIF clip at 128x128 superblocks, a plane of six luma
  units). Case names take a fifth token;
- the md5 anchors apply only without 16384 as well, and a lossy case with either restoration bit must restore a frame;
- **four BD-rate cases**, a new source kind among them (`420n` / `420np`: libaom's published `av1-1-b8-02-allintra`
  as aomdec decodes it, scaled — natural pictures, skipped without the published corpus):
  - the Wiener filter alone against nothing on mandelbrot, at −1.5% (measured −3.42%);
  - added to everything else there, at −0.15% (−0.37%);
  - added to the self-guided filter alone on the natural pictures, at −0.25% (−0.51%);
  - a natural key frame alone, at −0.5% (−1.03%);
- the BD-rate section's notes gained bite 7's four cases, which it had left out.

**Tests** (`tests/av1_enc_lr.tcyr`, 173 new assertions; the suite now runs in about 75 seconds):
- **libaom's own arithmetic** (`scripts/refs/wiener_ref.py` + `wiener_libaom.c`, which compiles libaom's
  `pickrst.c` from `ref/` and runs it): on nine planes — 8, 10 and 12 bits, both windows, filters at their tap limits,
  an odd size, one where `compute_score` keeps the identity — drishti's statistics, solved filters, coded taps and
  score are libaom's, integer for integer;
- **the statistics over several stripes and units**, in every format and depth: held to libaom's literal loop over
  the decoder's samples, for every unit at two sizes;
- **the filter**: every unit's error with any taps, beside units of other taps, is the error of `av1_lr_process`'s
  output over that unit (4:2:0 chroma in two unit rows among them); taps all negative on one-sample lines drive the
  intermediate to both ends of the decoder's clip (counted, at 8 and 12 bits);
- **the rounding to coded taps**, by hand from `finalize_sym_filter`: half away from zero, each tap's own range, the
  5-tap window's taps moved in, and the `int16_t` store — an exploded solve's 2^29 - 1 rounds to 16 x 65536, which the
  store wraps to 0;
- **the refinement**, over bowls whose error is known (a test hook): each walk's end, error and number of tries worked
  out by hand from libaom's loop — a tie taken as a move (up and down: a tie at step 4 carries a tap past its centre,
  and the end differs without it), a move down ending that step's pass over a filter, only the largest step
  continuing, each tap's range, the 5-tap window's untouched outer taps;
- **the refinement over real units**: from libaom's own solve on its planes (filters at their tap limits among them),
  the search's walk ends where libaom's loop — transcribed again in the suite, every try's error the decoder's
  `av1_lr_process` output, no pass or cache of the search's — ends, at the same error; and the horizontal pass it
  holds at the end is the final filter's;
- **choices**: a blurred field restores with the Wiener filter alone, below its unrestored error; beside LCG noise,
  with both filters, every plane is RESTORE_SWITCHABLE with units of each; beside flat grey, units of 128, the flat
  half's none; lossless and exactly reconstructed frames code none;
- **sequences** in every format and depth, three stripes, 128x128 superblocks, after deblocking, after deblocking and
  CDEF, and with every decision under the partition search's self-check — each frame's reported error the
  reconstruction's, its bits the writer's, never above the unrestored error;
- **the OOM sweep** with both filters searched.

**Mutation testing**, with the canary: **66 mutants, 59 killed, 6 equivalent, 1 unwitnessed.** The first run left
four alive that should not have been, and each got a witness:
- **the `int16_t` store** in the rounding: no real solve explodes far enough to reach it. The hand-derived rounding test
  does;
- **the intermediate's clip** (either end): no filter test's taps reached it. Both ends need every tap negative on
  content one sample wide, and the line pictures now do it at 8 and 12 bits;
- **a tie moving down**: every bowl's walk ended at the same taps, and even the same number of tries, either way. The
  bowl centred at (3, −13, 9) separates them;
- **the horizontal pass made again** after a move down undone with no move up possible: the error the walk returned
  stayed the decoder's while the walk itself went elsewhere, so checking the final error was not enough. The suite now
  walks libaom's loop on its own over the decoder's errors, and the two walks must end at the same taps.

The equivalents:
- **the source's six fetched rows per stripe** in the layout: no rectangle the statistics sum reaches them;
- **a `compute_score` of exactly 0** counted as a filter or not: it comes where the window carries no variation, and
  that filter's error is then the unrestored one at more bits;
- **RESTORE_SWITCHABLE's prune** of a filter whose error is above the unrestored one, for either filter: such a filter
  also costs more bits, so it never wins;
- **a tie between a unit's costs, or a plane's types**, taken either way: exact RD ties do not arise.

Unwitnessed: **RESTORE_SWITCHABLE for a plane of one unit** (libaom and drishti allow it only with more than one).
Under the default CDFs the `restoration_type` symbol costs more than `use_wiener` / `use_sgrproj` for every type, so a
lone unit never takes it; only CDFs inherited and adapted far enough could show the difference.

**Gates after bite 8:** `make test` 51 suites, **36,432** assertions (+173: the restoration suite); `make fuzz` **7,429**;
bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` green, all programs build, `dist/drishti.cyr`
regenerated; `make conformance` **6706 matched / 0 known-gap / 0 regressed / 0 skipped** (+249: the 12 Wiener clips,
every frame judged against aomdec and dav1d, and the four BD-rate cases, each of whose decoded frames is judged too),
in 55 minutes.

### Added — 0.8.9 bite 7: loop restoration — each restoration unit's self-guided filter, searched by RD

**drishti's frames are restored.** A new `decide` bit, `AV1ENC_DECIDE_LOOP_RESTORATION` (8192), sets
`enable_restoration` in the sequence and searches every frame's `lr_params` (5.9.20) and each restoration unit's
self-guided parameters (5.11.57), the key frame's too. Without it every stream is bite 6's byte for byte (twelve
streams across every format, depth and both superblock sizes compared with bite 6's encoder). `decide` 16383 decides
everything. Wiener filtering and RESTORE_SWITCHABLE are not searched yet: the Wiener solve is a separate port of its own
(roadmap 0.8.9).

**The search** (`av1_enc_lr_pick`, a new module `src/av1_enc_lr.cyr`) follows libaom's `av1_pick_filter_restoration`
at its speed 0 (`av1/encoder/pickrst.c`), its self-guided path:
- **the unit sizes:** 256 down to the superblock's (64 at the least), chroma units the luma size (libaom's
  COUPLED_CHROMA_FROM_LUMA_RESTORATION 0: no `lr_uv_shift`). A size no cheaper than the last ends the search, and so
  does one where no plane restores (libaom's two heuristics), so a frame that 256 and 128 divide alike never tries 64;
- **each unit**, in coding order (superblock by superblock, `av1_lr_sb_units`): its unrestored error, then all 16
  parameter sets (`search_selfguided_restoration`). For each set: the two box filters, the projection weights fitted
  to the source by least squares (`get_proj_subspace`, `encode_xq`), then refined (`finer_search_pixel_proj_error`
  from a step of 2, its loop exits as written). The set with the least error is kept;
- **the RD**, unit by unit (`search_sgrproj`): RESTORE_SGRPROJ or RESTORE_NONE by libaom's RDCOST of the error and the
  unit's bits, following the RefSgrXqd predictor as the decoder does. The bits are the writer's own:
  `av1_write_lr_unit` against the symbol coder's estimator, under the frame's starting CDFs;
- **each plane** RESTORE_SGRPROJ or RESTORE_NONE by the RDCOST of its units' totals.

Two departures from libaom, both toward the decoder:
- **the filter:** the box filters are the decoder's arithmetic over the decoder's samples, with
  `av1_lr_get_source_sample`'s stripe boundaries (7.17.7). Window sums are taken once per stripe and plane, and every
  set's filter runs once over the whole plane for every unit size. libaom's search filters each unit from its extended
  borders and measures only the chosen set through the decoder's filter;
- **the error:** the decoder's output, clipped (libaom's projection error leaves out the clip).

So every error the search weighs is the decoder's, and the error it reports for a frame is the frame's exactly.

**Coding units the tile writes before the frame exists.** A superblock's restoration units come first in it (5.11.2),
before the frame they are chosen from is decoded. Bite 6's symbol log carries them:
- **the marker:** `av1_enc_tile` marks each superblock in the log;
- **the decisions:** CDEF's search now only decides (`av1_enc_cdef_pick` returns each marker's index), then the
  restoration search runs on the frame the decoder's deblocker and CDEF leave;
- **the replay** (`av1_enc_log_replay`): the log is coded again with CDEF's literals at its markers and the units at
  each superblock's (`av1_write_lr`, from RefSgrXqd's reset). The units' type symbols adapt the tile's CDFs, which no
  symbol of the first pass touched, so the frame context the tile saves is a decoder's.

`av1_read_lr` and `av1_write_lr` now take a superblock's unit range from one function, `av1_lr_sb_units`, which the
search's coding order uses too.

**What it buys.** BD-rate over qindex 40 to 200 in 16x16 blocks (176x144), the identical decisions with and without:

| Clip | Added to everything else (`decide` 15968 vs 7776) | Added to nothing (8192 vs 0) |
|---|---|---|
| testsrc2, scrolled | −6.31% (−6.76% over the inter frames) | −11.81% |
| mandelbrot, scrolled | −0.18% (+0.14%) | −8.67% |
| scene cut | −2.97% (−2.53%) | −11.47% |

Where it pays little:
- **the CIF mandelbrot clip** with motion, references, intra blocks, deblocking and CDEF in 8x8 blocks (14560 vs
  6368): −0.04% (+0.18% over the inter frames);
- **a key frame alone,** its modes, levels and strengths decided (CIF mandelbrot, 14351 vs 6159): −0.27%.

On mandelbrot, CDEF has already taken what restoration would. It costs about a fifth more encode time with everything
else on: 16 sets of box filters over each plane.

**The gate.** `programs/enc-check.cyr`'s INTER line gains `lr=` (the frames, the key frame among them, that restore a
plane); `programs/vector-probe.cyr` reports each frame's luma unit size and how many units cover the luma plane
(`lr_unit_size`, `lr_units_y`). `make conformance`:
- **12 restoration cases** (`d8192`, `d14432`, `d15968`, `d16096`, `d16383`): every format and depth, both superblock
  sizes, a scene cut, a 99x61 clip and a lossless one, each held to aomdec and dav1d frame for frame. A lossy case
  must read a frame that restores a plane, and the lossless one none (it comes back from aomdec as its source);
- **a new `_lrunits` token:** the case must read a frame whose luma plane restores in several units, where the
  RefSgrXqd predictor runs from unit to unit and `use_sgrproj`'s CDF adapts within the frame. Two CIF cases carry it,
  each with a frame of six 128-sample units;
- **why 99x61:** a 17x9 frame never pays a unit's bits, at any quantizer tried;
- the md5 anchors apply only without the restoration bit as well;
- **four BD-rate cases:**
  - testsrc2 and the scene cut against everything else, at −3% (measured −6.31%) and −1.5% (−2.97%);
  - mandelbrot against nothing, at −4% (−8.67%);
  - the key frame alone, at −0.1% (−0.27%: thin, held for direction).

**Tests** (`tests/av1_enc_lr.tcyr`, a new suite, 87 assertions in about 40 seconds — the inter suite already runs
near `make test`'s per-suite limit):
- **the decoder's numbers:**
  - **the filter:** every set and pass of the search's box filter is `av1_lr_box_filter`'s over the decoder's 4x4
    blocks, sample for sample, in 4:2:0, 4:2:2, 4:4:4 and monochrome at 8, 10 and 12 bits, across stripe boundaries
    where the frame before CDEF differs from the frame after it;
  - **the error:** every unit's error, for sets with both passes and with either off, beside units of other sets and
    weights, is the error of `av1_lr_process`'s output over that unit (4:2:0 chroma in two unit rows among them);
- **the fit, known by construction:** over synthetic box outputs the source is the exact projection of, the
  least-squares weights come out exact for every kind of set, and the refinement keeps them at error 0;
- **the refinement and the size loop:** the walks and the size choices above, worked out by hand;
- **every frame's report** (lossy frames in every sequence below):
  - the error the search states is the reconstruction's, which the decoder outputs;
  - it is never above the frame's unrestored error;
  - the bits it states are what `av1_write_lr` codes for the units it chose;
- **answers known by construction:**
  - a lossless sequence codes no restoration and gives its pictures back;
  - flat grey, reconstructed exactly, restores nothing;
  - a blurred field's key frame restores, below its unrestored error, which is the frame's error without the bit;
- **unit sizes:**
  - a blurred field beside noise takes units of 64;
  - beside flat grey it takes units of 128, the flat half's unit RESTORE_NONE beside the field's self-guided one;
  - at 128x128 superblocks the smallest unit is 128, the picture of units of 64 among them;
- **sequences** in every format and depth, odd sizes, three stripes, 128x128 superblocks, after deblocking (both
  frames deblocked and restored), after deblocking and CDEF, and with every other decision under the partition
  search's self-check;
- **the OOM sweep.**

**Mutation testing**, with the canary: **65 mutants, 58 killed by the new suite, 7 equivalent.** The first run left
eight alive that should not have been, and each got a witness:
- **the deblocked frame:** the search weighing the frame before the deblocker (−58 bytes on the pan, +49 on the cut).
  Every "after deblocking" case had kept loop filter level 0 — blurred fields need none — so the frames' reports could
  not see it. A half-blurred clip in 32x32 blocks now deblocks and restores both its frames;
- **the chroma unit offset** (4 rows at 4:2:0): every 4:2:0 test plane had one chroma unit row, and every unit of the
  error test the same parameters, so the unit a row fell in made no difference. The error test now restores a 100x200
  frame, two chroma unit rows, its neighbouring units with different sets and weights;
- **the 128x128 floor:** the 128x128-superblock cases never found units of 64 cheaper. The picture that takes 64 at
  64x64 superblocks must take 128 at 128x128;
- **the size loop's two breaks:** 256 and 128 divide a 176x144 frame alike, so only one size was ever weighed. The
  loop's decision is now a function of each size's cost and restore flag (`av1_enc_lr_size_pick`), held to known
  answers, its strictness among them;
- **the refinement as libaom writes it:** the weights' bounds, a tie taken as a move, and a step down ending that
  step's pass (the cut's error changed without it). Over synthetic planes whose error is a known quadratic in the
  weights, the walk's end is worked out by hand:
  - each weight to each end of its range: xqd1 up to 95 and down to −32, xqd0 up to 31 and down to −96;
  - from one step off in each weight, (−39, 29), it stops at (−40, 29), short of the truth;
  - on ties, down to −96, then back up to −95.

The rest are equivalent:
- **the overflow guard** in the weights' division: no plane comes near it;
- **the second weight of a set with no second pass,** in the error and in its final derivation: it multiplies a box
  output equal to the source, which the decoder's output does not depend on;
- **a tie between two sets' errors:** identical streams, and such ties do not arise;
- **a plane's tie between its two types:** the self-guided type always costs its flags' bits;
- **weighing a size the last one divides alike:** an equal cost ends the loop anyway;
- **the lossless gate:** a lossless frame's unrestored error is 0, so nothing restores.

**Gates after bite 7:** `make test` 51 suites, **36,259** assertions (+87: the new suite); `make fuzz` **7,429**;
bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` green, all programs build, `dist/drishti.cyr`
regenerated; `make conformance` **6457 matched / 0 known-gap / 0 regressed / 0 skipped** (+249: the 12 restoration
clips, every frame judged against aomdec and dav1d, and the four BD-rate cases, each of whose decoded frames is judged
too), in 46 minutes.

### Added — 0.8.9 bite 6: CDEF — every frame's strengths and each 64x64's index, searched by RD

**drishti's frames are CDEF-filtered.** A new `decide` bit, `AV1ENC_DECIDE_CDEF` (4096), sets `enable_cdef` in the
sequence and searches every frame's `cdef_params` (5.9.19) and each 64x64's `cdef_idx` (5.11.56), the key frame's
too. Without it every stream is bite 5's byte for byte. `decide` 8191 decides everything.

**The search** (`av1_enc_cdef_pick`, `src/av1_enc.cyr`) follows libaom's `av1_cdef_search`
(`av1/encoder/pickcdef.c`, full search):
- **the errors:** each coded 64x64 at every one of the 64 strengths (primary 0 to 15, secondary 0, 1, 2 or 4), luma
  and chroma apart, through the decoder's own CDEF (`av1_cdef_block`) on the frame its deblocker leaves at the levels
  already chosen;
- **the options:** for `cdef_bits` 0 to 3, the 1 << `cdef_bits` (luma, chroma) pairs of libaom's
  `joint_strength_search_dual` — a greedy pick, then four refinement rounds per option;
- **the bits:** by libaom's RDCOST of the error and the literal bits, with damping 3 + (base_q_idx >> 6). Each 64x64
  then takes its best option.

**Coding an index the tile writes before the frame exists.** `cdef_idx` sits in the tile, at the first coded block of
each 64x64, but its choice needs the finished, deblocked frame. libaom packs its whole bitstream after the frame's
decisions; drishti writes symbols as it decides. So:
- **the first pass:** the tile is coded with `cdef_bits` 0, so the literal costs nothing and every decision is the one
  it would be without CDEF;
- **the log:** meanwhile the symbol coder logs every symbol as the interval it coded, and `av1_write_cdef` marks where
  each literal goes (`av1_sym_enc_log_start` / `av1_sym_enc_mark`, `src/av1_symbol.cyr`);
- **the replay:** after the search the log is coded again through a fresh coder (`av1_sym_encode_q`, the range coder
  step split out of `av1_sym_encode`) with the chosen literals at the marks. The adaptive CDFs never see a literal, so
  the frame context the tile saves is unchanged;
- **shared indices:** a block wider or taller than 64 codes one literal for up to four 64x64s, which share it, chosen
  on their summed error;
- **trials:** a trial against the estimator writes no CDEF syntax, so it cannot mark a 64x64 as coded.

The inter frame encoder no longer refuses a CDEF frame.

**What it buys.** BD-rate over qindex 40 to 200 in 16x16 blocks (176x144), the identical decisions with and without:

| Clip | Added to motion, references, compound, filter and deblocking (`decide` 7776 vs 3680) | Added to nothing (4096 vs 0) |
|---|---|---|
| testsrc2, scrolled | −20.41% (−23.06% over the inter frames) | −15.31% |
| mandelbrot, scrolled | −9.68% (−12.00%) | −11.06% |
| scene cut | −14.44% (−16.10%) | −12.89% |

On the CIF mandelbrot clip with motion, references, intra blocks and deblocking in 8x8 blocks (6368 vs 2272): −5.68%
(−7.21%). On a key frame alone, its modes and levels decided (CIF mandelbrot, 6159 vs 2063): −1.73%. It about doubles
the encode time: each coded 64x64 runs the decoder's CDEF 64 times.

**The gate.** `programs/enc-check.cyr`'s INTER line gains `cdef=` (the frames with a CDEF strength above 0, the key
frame among them). `make conformance`:
- **10 CDEF cases** (`d4096`, `d6240`, `d7776`, `d7904`, `d8191`): every format and depth, both superblock sizes
  (128x128 blocks among them, one index shared by four 64x64s), a scene cut, a 17x9 clip and a lossless one, each held
  to aomdec and dav1d frame for frame. A lossy case must read a CDEF frame, and the lossless one none (it comes back
  from aomdec as its source);
- the md5 anchors apply only without the references, intra, partition, compound, filter, deblocking and CDEF bits;
- **three BD-rate cases**: testsrc2 at −15% (measured −20.41%), mandelbrot at −8% (measured −9.68%), and the key frame
  alone at −0.8% (measured −1.73%).

**Tests:**
- `tests/av1_symbol.tcyr`, 413 → 420 assertions: **the symbol log** — 3000 symbols over alphabets of 2 to 16 with their
  CDFs adapting, bools and literals among them, a marker every 97 — coded again from the log alone gives the same
  stream byte for byte, and with literals at the markers a decoder reads every symbol and every literal; an estimator
  logs nothing;
- `tests/av1_enc_inter.tcyr`, 545 → 590 assertions:
  - **answers known by construction:** a lossless frame codes no CDEF; flat grey codes every block skip, so no
    `cdef_idx`, and keeps `cdef_bits` 0 at strength 0; sharp bars at qindex 170 ring, so their key frame takes a
    strength above 0 and ends below its unfiltered error; and with the modes and levels decided, CDEF never raises a
    key frame's error, since strength (0, 0) filters nothing at the fewest bits;
  - **the witnesses mutation testing asked for** (below): bars in U alone; a 128x128 block over a flat and a ringing
    64x64; two options on a flat and a ringing half; bars of changing period, whose inter frames take CDEF; literals of
    two and three bits;
  - sequences in every format, 128x128 blocks over 64x64s among them, and with every other decision under the
    partition search's self-check.

**Mutation testing**, with the canary: **24 mutants, 17 killed by the suites, 1 by the conformance BD-rate gate, 3
equivalent, 1 near-equivalent, 2 heuristics measured.** The first run left five mutants alive that should not have
been, and each got a witness:
- **literal bits replayed in reverse:** no test and no clip had ever reached `cdef_bits` of 2 or more, where the
  order matters. A test-only floor under `cdef_bits` (`av1_enc_set_cdef_min_bits`; libaom keeps one of its own) now
  runs sequences at 2 and 3 bits;
- **inter frames given no CDEF context:** they coded no `cdef_idx` and were never filtered (+35% error on the pan),
  and only a key frame was ever checked. Bars of a new period every picture now make the inter frames ring (shifted
  bars are predicted exactly, every block skip);
- **chroma weighed on V alone:** bars in the U plane alone now need a chroma strength;
- **a 128-wide block weighed on its first 64x64 alone:** one 128x128 block over a flat and a ringing 64x64 now needs a
  strength;
- **the greedy search without its per-group minimum:** with the floor at one bit, a flat half and a ringing half now
  need two different options.

The rest:
- **caught by the BD-rate gate:** damping fixed at 3 instead of libaom's 3 + (base_q_idx >> 6) (−12.30% and −6.89%);
  the two inter bars were tightened to −15% and −8% to catch it;
- **killed:** the 4 symbol-log mutants, by `tests/av1_symbol.tcyr`;
- **equivalent:** the per-64x64 tie-break; header options past the chosen ones (zero either way); chroma options on a
  monochrome frame (zero either way);
- **near-equivalent:** the marker recording the block's width as its height. It changes only a 64x128 block (VERT at a
  128x128 node) with an index other than 0, which none of the searched content chose;
- **heuristics, measured:** the literal bits left out of the RD (+0.9% bytes, −0.8% error on the pan), and the search
  run on the frame before deblocking (+0.2% bytes on the pan).

**Gates after bite 6:** `make test` 50 suites, **36,172** assertions (+52); `make fuzz` **7,429**; bench, `vet`,
`lint`, `fmt-check`, `version-check` and `distlib --check` green, all programs build, `dist/drishti.cyr` regenerated;
`make conformance` **6208 matched / 0 known-gap / 0 regressed / 0 skipped** (+179: the 10 CDEF clips, every frame
judged against aomdec and dav1d, and the three BD-rate cases, each of whose decoded frames is judged too), in 39
minutes.

### Added — 0.8.9 bite 5: the deblocking levels — every frame's loop filter searched by SSE

**drishti's frames are deblocked.** A new `decide` bit, `AV1ENC_DECIDE_LOOP_FILTER` (2048), searches every frame's
`loop_filter_level[ 0..3 ]` (5.9.11), the key frame's too. Until now every frame coded level 0, so no frame was
filtered. Without the bit every stream is bite 4's byte for byte. `decide` 4095 decides everything.

**The search** (`av1_enc_lf_pick`, `src/av1_enc.cyr`) follows libaom's `av1_pick_filter_level`
(`av1/encoder/picklpf.c`, full-image mode):
- **the order:** luma with one level for both directions, then the vertical and horizontal levels apart, then U and V;
- **the walk** (`av1_enc_lf_search`, `search_filter_level`'s): from the last frame's level (an intra frame's from 0),
  a step of 4 (or a quarter of the level from 16 up) below and above, moving to the better and halving the step when
  neither is, with a bias toward the lower level. Each level's SSE is kept, so none is tried twice;
- **each try:** the plane filtered in place by the decoder's own loop filter, its SSE against the source, the plane put
  back. The decoder's deblock driver now loops through `av1_deblock_pass` (one plane, one pass), which the search
  calls, so the level chosen is the one the frame end applies.

The levels are set after the tile is coded and before the header is written. A coded lossless frame codes no loop
filter and is not searched. Chroma is searched only beside a luma level, since 7.14.1 filters nothing without one.
Sharpness stays 0 and the deltas off.

**What it buys.** BD-rate over qindex 40 to 200, the identical decisions with and without the bit:

| Clip | Added to motion, references, compound and filter (`decide` 3680 vs 1632) | Added to nothing (2048 vs 0) |
|---|---|---|
| testsrc2 176x144, scrolled | −4.70% (−5.50% over the inter frames) | −1.95% |
| mandelbrot 176x144, scrolled | −4.56% (−5.27%) | −4.33% |
| scene cut 176x144 | −3.72% (−4.14%) | −2.58% |

On the CIF mandelbrot clip with motion, references and intra blocks in 8x8 blocks (2272 vs 224): −10.0% (−11.8%). On a
key frame alone, its modes decided (CIF mandelbrot, 2063 vs 15): −2.89%. The search costs little beside the other
decisions: a dozen filter passes per plane.

**Found:**
- **A coarse staircase stays unfiltered.** The search climbs from level 0 only while level 4 is strictly better, and
  the low levels treat a step larger than their limits as a real edge. So a ramp at qindex 240 in 32x32 blocks keeps
  level 0, while the same ramp at qindex 160 in 16x16 blocks takes level 4 for 28% less error. libaom's search has
  the same shape; its two-pass intra-rating bias is not ported.

**The gate.** `programs/enc-check.cyr`'s INTER line gains `lf=` (the frames, the key frame among them, that code a
luma level). `make conformance`:
- **10 deblocking cases** (`d2048`, `d2144`, `d3680`, `d3808`, `d4095`): every format and depth, both superblock
  sizes, a scene cut, a 17x9 clip and a lossless one, each held to aomdec and dav1d frame for frame. A lossy case must
  read a filtered frame, and the lossless one none (and come back from aomdec as its source);
- the md5 anchors apply only without the references, intra, partition, compound, filter and deblocking bits;
- **three BD-rate cases**: testsrc2 and mandelbrot against no deblocking, each at −2.5% (measured −4.70% and −4.56%),
  and the key frame alone at −1.5% (measured −2.89%).

**Tests** (`tests/av1_enc_inter.tcyr`, 519 → 545 assertions):
- **answers known by construction**:
  - lossless pictures make the same streams with the bit, with no level coded;
  - flat grey at qindex 160, reconstructed exactly, keeps level 0 in the key frame and the inter frame: nothing lowers
    a zero error;
  - a ramp's blocky key frame takes a luma level above 0 and ends below its unfiltered error;
  - with the key frame's modes decided as well, the search never raises its error;
- sequences in every format, and with every other decision.

**Mutation testing**, with the canary: **18 mutants, 13 killed, 3 equivalent, 1 near-equivalent, 1 heuristic
measured.**
- **Killed:** 12 by the inter encoder suite, and 1 by aomdec (the decoder's deblock passes swapped, run against
  `tests/av1_deblock.tcyr`, which the published corpus in `make conformance` also covers).
- **Equivalent:**
  - an intra frame not restarting the search at level 0: the encoder's only intra frame is its first, which starts
    there anyway;
  - the tile window set to the frame before the search: the encoder codes one tile, whose window is the frame;
  - 7.14.1's gate inside a try: with the deltas off, a zero level filters nothing anyway.
- **Near-equivalent:** the joint luma search setting only the horizontal level (identical streams on both clips: the
  joint result only seeds the horizontal level the vertical search runs beside).
- **Heuristic, measured:** the bias against raising a level, which is libaom's: without it, −2 bytes and +0.15% SSE on
  the pan.

**Gates after bite 5:** `make test` 50 suites, **36,120** assertions (+26); `make fuzz` **7,429**; bench, `vet`,
`lint`, `fmt-check`, `version-check` and `distlib --check` green, all programs build, `dist/drishti.cyr` regenerated;
`make conformance` **6029 matched / 0 known-gap / 0 regressed / 0 skipped** (+181: the 10 deblocking clips, every
frame judged against aomdec and dav1d, and the three BD-rate cases, each of whose decoded frames is judged too; the
whole published corpus through the decoder's reshaped deblock driver unchanged).

### Added — 0.8.9 bite 4: the interpolation filter — each inter block's chosen by RD

**An inter block chooses its filter.** A new `decide` bit, `AV1ENC_DECIDE_FILTER` (1024), makes the inter frames'
`interpolation_filter` SWITCHABLE (5.9.10) and lets each block that codes a filter take EIGHTTAP (regular),
EIGHTTAP_SMOOTH or EIGHTTAP_SHARP, chosen by RD. Without it every frame keeps the regular filter, and every stream is
bite 3's byte for byte. `decide` 2047 decides everything.

**The decision.** Every candidate is tried with the regular filter, which the motion search also weighs vectors
through. Where the decided candidate codes a filter, it is tried again with the smooth and the sharp ones, and the
cheapest is kept. A block codes a filter unless 5.11.23's `needs_interp_filter` says otherwise: a GLOBALMV or
GLOBAL_GLOBALMV block of 8x8 or more under a global model that is not a translation codes none and takes EIGHTTAP
(`av1_enc_cand_needs_filter`). One filter serves both directions: the sequence leaves `enable_dual_filter` 0. libaom
searches the filter of every mode, and with dual filter each direction apart; drishti searches only the decided one.

**The record.** `av1_fb_set_single` and `av1_fb_set_compound` (`src/av1_intermode.cyr`) used to refuse a SWITCHABLE
frame; they now give it EIGHTTAP, what the reader derives where nothing is coded, and the new `av1_fb_set_interp` sets
a coded choice. The candidate record and the plan leaf carry the filter, so the partition search can code its
winners again.

**What it buys.** BD-rate over qindex 40 to 200 in 16x16 blocks (176x144), the identical key frame included:

| Clip | Added to motion, references and compound (`decide` 1632 vs 608) | Added to those and intra blocks (1760 vs 736) |
|---|---|---|
| testsrc2, scrolled | −0.54% (−0.67% over the inter frames) | −1.15% (−1.57%) |
| mandelbrot, scrolled | −0.87% (−1.04%) | −1.15% (−1.53%) |
| scene cut | −1.06% (−1.60%) | −0.08% (−0.12%) |

On the CIF mandelbrot clip, added to motion, references and intra blocks at fixed 8x8 (1248 vs 224): −1.57%
(−1.89%). It costs about 5% more encode time: two more trials for each block that codes a filter.

**Found:**
- **The motion search can miss a smoothed picture's vector.** It weighs vectors through the regular filter, and a
  picture made with the smooth filter at a quarter-sample vector is matched better by the regular filter at other
  vectors, so the search never lands on the true one. The half-sample cases, and SHARP at the quarter-sample, hold
  exactly. libaom also searches motion through one filter before choosing among them.
- **`av1_fb_set_compound` (bite 3) had no word-for-word test.** It has one now, beside the switchable cases.

**The gate.** `programs/enc-check.cyr`'s INTER line gains `filt=` (the cells of an inter block whose filter is not
EIGHTTAP). `make conformance`:
- **9 filter cases** (`d1120`, `d1632`, `d1760`, `d2047`): every format and depth, both superblock sizes, a lossless
  clip and a scene cut, each held to aomdec and dav1d frame for frame, and lossless to the source. A filter case with
  the motion search must read smooth or sharp blocks;
- the md5 anchors apply only without the references, intra, partition, compound and filter bits;
- **two BD-rate cases** hold the filter choice against the regular filter: the scene cut at −0.5% (measured −1.06%)
  and mandelbrot at −0.4% (measured −0.87%).

**Tests:**
- `tests/av1_enc_inter.tcyr`, 488 → 519 assertions:
  - **answers known by construction**, lossless: the decoder's own prediction of the key frame through SMOOTH or SHARP
    at the half-sample vector (12, -4), and through SHARP at the quarter-sample (6, -10), which only that filter at
    that vector predicts exactly. Every cell takes the vector and the filter, and every block codes skip; without the
    bit, no regular-filter prediction reproduces the picture. The regular filter's own picture, at the half and the
    quarter sample, keeps EIGHTTAP, and so does a whole-sample move, where every filter predicts alike and the regular
    filter's symbol costs least;
  - sequences in every format;
- `tests/av1_intermode.tcyr`, 4,326 → 4,407 assertions: the single record on a SWITCHABLE frame (EIGHTTAP where
  nothing is coded, the block's own filter where it is), the compound record in every mode, word for word against the
  reader, and the refusals.

**Mutation testing**, with the canary: **18 mutants, 14 killed, 3 equivalent, 1 heuristic measured.**
- **Killed:** 10 by the inter encoder suite, and 4 by `tests/av1_intermode.tcyr` — the setters' refusals and the
  SWITCHABLE-to-EIGHTTAP mapping, which the encoder suite cannot see. The runner now takes the suite to judge with.
- **Equivalent:**
  - the filter comparison `<` made `<=`: no two filters cost exactly the same, since their symbols differ;
  - a candidate's filter left uninitialized: its memory starts zeroed (EIGHTTAP), and only local copies ever take
    another filter;
  - the second reference's global model in the needs-a-filter test: it is the identity, like the first.
- **Heuristic, measured:** weighing vectors through SHARP instead of the regular filter: +0.75% bytes on the pan, a
  better BD-rate on the cut (−1.33% against −1.06%) and a worse one on mandelbrot (−0.78% against −0.87%). drishti
  keeps the regular filter, as libaom does (`av1_unswitchable_filter`).

**Gates after bite 4:** `make test` 50 suites, **36,094** assertions (+112); `make fuzz` **7,429**; bench, `vet`,
`lint`, `fmt-check`, `version-check` and `distlib --check` green, all programs build, `dist/drishti.cyr` regenerated;
`make conformance` **5848 matched / 0 known-gap / 0 regressed / 0 skipped** (+173: the 9 filter clips, every frame
judged against aomdec and dav1d, and the two BD-rate cases, each of whose 60 decoded frames is judged too).

### Added — 0.8.9 bite 3: compound prediction — a block may average two references, by RD

**An inter block may be compound.** A new `decide` bit, `AV1ENC_DECIDE_COMPOUND` (512), lets each inter block of 8x8
or more predict from a pair of references, averaged, where that costs less than every other candidate. It needs the
references bit (64): without it all seven references hold one frame, and there is no pair. Without the bit every
stream is bite 2's byte for byte. `decide` 1023 decides everything.

**The frame.** `av1_enc_compound_header` sets `reference_select` (5.9.22) on an inter frame whose references hold at
least two frames, and records SkipModeFrame[ ] as the parser derives it (5.9.23; `skip_mode_present` stays 0). A frame
whose references are all one frame, the first after a key frame, keeps `reference_select` 0 and codes no `comp_mode`.

**The candidates** (`av1_enc_comp_cands`), after every single-reference one:
- **the pairs:** each pair `read_ref_frames` can code whose two frames differ and no earlier pair holds — LAST_FRAME
  with LAST2, LAST3 and GOLDEN (the unidirectional pairs), then LAST2 and LAST3 with ALTREF_FRAME, which names the
  GOLDEN slot (bidirectional pairs);
- **the modes:** GLOBAL_GLOBALMV, NEAREST_NEARESTMV and NEAR_NEARMV at the vectors the decoder assigns them from the
  pair's own MV stack (`av1_enc_mv_stack_pair`), and with the motion bit NEW_NEWMV, NEAREST_NEWMV and NEW_NEARESTMV,
  each NEWMV half the vector the block's motion search found off that frame;
- **the type:** COMPOUND_AVERAGE. The sequence enables neither masked nor distance-weighted compound, so no compound
  type is coded.

Each is a trial like any other: the record from the new `av1_fb_set_compound` (`src/av1_intermode.cyr`), the
decoder's compound prediction and residual, the estimator's rate, the reconstruction's SSE. The candidate record and
the plan leaf grow to carry the second reference and vector, so the partition search can code a compound winner again.

**What it buys.** BD-rate over qindex 40 to 200 in 16x16 blocks, the identical key frame included:

| Clip (176x144) | Against motion and references (`decide` 608 vs 96) | Against those and intra blocks (736 vs 224) |
|---|---|---|
| testsrc2, scrolled | −4.9% (−6.5% over the inter frames) | −2.4% (−3.3%) |
| mandelbrot, scrolled | −4.7% (−6.7%) | −4.3% (−6.2%) |
| scene cut | −0.7% (−0.9%) | −0.4% (−0.7%) |

With the partition search as well (`decide` 992 vs 480, from 8x8): −0.3% on testsrc2, whose small blocks already catch
most of what averaging buys, and −4.6% on mandelbrot (−7.4% over the inter frames). It costs 1.2 to 1.7 times the
encode time.

**The gate.** `programs/enc-check.cyr`'s INTER line gains `comp=` (the cells of a compound block). `make conformance`:
- **12 compound cases** (`d576`, `d608`, `d736`, `d1023`): every format and depth, both superblock sizes, two
  lossless clips (one of them A B A B) and a scene cut, each held to aomdec and dav1d frame for frame, and lossless to
  the source. A compound case must read compound cells (the A B A B one excepted: one reference predicts each of its
  pictures exactly);
- the md5 anchors apply only without the references, intra, partition and compound bits;
- **two BD-rate cases** hold compound against motion and references alone: testsrc2 and mandelbrot, each at −2.5%
  (measured −4.9% and −4.7%).

**Tests** (`tests/av1_enc_inter.tcyr`, 429 → 488 assertions):
- **answers known by construction**, lossless, at both superblock sizes: noise pictures a and b, then
  c = ( a + b + 1 ) >> 1, which only their compound average predicts — every cell compound and skip, with and without
  the motion search, intra blocks and the partition search; no cell compound without the bit; picture 2 codes
  `reference_select` and picture 1, whose references are all the key frame, does not; the one pair tried is LAST
  with LAST2, since LAST3 and GOLDEN repeat their frames; the average over the top half alone gives compound cells
  there and LAST2 below;
- the plan records' layout: a leaf holds a whole candidate, the node's fields do not overlap;
- sequences in every format; the partition search's self-check with compound blocks; an OOM sweep with compound on.

**Mutation testing**, with the canary: **23 mutants, 14 killed by the suite, 2 by the conformance BD-rate gate, 5
equivalent, 2 heuristics measured.** The first run left one mutant the suite should have caught: a leaf record
shrunk until neighbouring leaves overlap, which only a compound leaf followed by an intra leaf in one partition shows.
The layout test now kills it. The rest:
- **caught by the BD-rate gate:** the NEW_NEWMV halves swapped, and the searched vectors recorded against the wrong
  frame (+3.6% and +3.9% bytes on the pan; the gate reads −0.52% / −1.91% and −1.86% against its −2.5% bar);
- **equivalent:**
  - GLOBAL_GLOBALMV's second vector taken from the first: global motion is the identity, so both are zero;
  - RefFrame[ 1 ] compared with `>` LAST_FRAME instead of `>=`, or a single candidate's RefFrame[ 1 ] stored as 0
    instead of NONE: no pair has LAST_FRAME second, and only `>= LAST_FRAME` is ever asked;
  - the block-height gate dropped: no block here is under 8 in either dimension;
  - the NEW halves' second lookup dropped: every frame of a pair was searched off;
- **heuristics, measured:** the pair dedupe (without it the same frames are tried again under other names: more
  trials, and a stream 1.0% larger on the pan) and the same-frame check (pairs of one frame: +0.1% bytes, −0.14% SSE).
  libaom likewise suppresses a reference whose buffer an earlier one holds (`av1/encoder/encoder.h`
  `get_ref_frame_flags`).

**Gates after bite 3:** `make test` 50 suites, **35,982** assertions (+59); `make fuzz` **7,429**; bench, `vet`,
`lint`, `fmt-check`, `version-check` and `distlib --check` green, all programs build, `dist/drishti.cyr` regenerated;
`make conformance` **5675 matched / 0 known-gap / 0 regressed / 0 skipped** (+193: the 12 compound clips, every frame
judged against aomdec and dav1d, and the two BD-rate cases, each of whose 60 decoded frames is judged too).

### Added — 0.8.9 bite 2: the partition search on inter frames — each inter superblock's tree by RD

**An inter frame's partition is searched.** A new `decide` bit, `AV1ENC_DECIDE_INTER_PARTITION` (256), runs the key
frame's partition search (0.8.7) on every inter superblock, from the encoder's block size up: NONE, SPLIT, and HORZ /
VERT where SPLIT beat NONE, each candidate's blocks decided as the inter frame decides one, the cheapest tree by RD,
then coded in a final pass. Without it the inter frames keep fixed block sizes, and every stream is bite 1's byte for
byte. `decide` 511 decides everything; with a partition bit the block size is the smallest block the search may reach.

**The searchable inter block.** `av1_enc_block_inter` now takes `av1_enc_block`'s arguments: the coder it writes to
(the tile's, or the estimator during the search, `*out_j` then the block's RD cost), a plan leaf to code instead of
deciding, and a leaf to record its decision in. A leaf (`Av1EncLeaf`, now 128 bytes) holds either an inter candidate
(`AV1ENL_INTER` 1: reference, mode, RefMvIdx, vector) or an intra block's modes, so the search can code an earlier
winner again. `av1_enc_block_any` dispatches on the frame, and the search, its replay and the final pass all call it.

**One more piece of decoder state.** The search codes a region once per candidate, and the key frame's search already
puts the coefficient contexts and BlockDecoded back between candidates. An inter frame adds one more: the MV grid's
"decoded this frame" flag. The 7.10.2.4 scan point reads it to tell a decoded top-right neighbour from an undecoded
one, and a flag left by an earlier candidate would show the decoder's MV stack a candidate it never sees.
`av1_enc_mv_avail_reset` clears it over the region before each candidate, and over the superblock before the final
pass.

**Two exact speed-ups**, together about a third off the search (19.5 s from 30 s for the clip below). Neither
changes a stream: ten configurations came out md5-identical with and without them, key frames included, and the suite
holds the bounded search to the whole one (`av1_enc_set_unbounded`):
- **the bound:** a candidate whose cost so far already reaches the best is abandoned, as libaom abandons a split. The
  bound stays within a node: passing the remainder down to the quarters, as libaom does, would change which rectangles
  the SPLIT-beat-NONE rule tries;
- **a faster whole-sample SAD:** `av1_enc_sad_full` reads rows directly where the displaced block lies inside the
  reference, held to the clamped definition by a new test.

**What it buys.** BD-rate over qindex 40 to 200 against the same decisions in fixed 8x8 blocks, the best fixed size
on every clip measured (16x16 is 10–75% worse over the inter frames), the identical key frame included:

| Clip | Whole stream | Inter frames alone |
|---|---|---|
| testsrc2 176x144, scrolled (`decide` 352 vs 96) | −5.1% | −7.3% |
| mandelbrot 176x144, scrolled (352 vs 96) | −10.9% | −17.9% |
| mandelbrot 352x288, scrolled (480 vs 224) | −15.8% | −23.4% |
| scene cut 176x144: three testsrc2, three mandelbrot (480 vs 224) | −6.3% | −9.8% |

**What it costs.** Six to eight times the encode time of fixed 8x8 blocks with the same decisions, on the six-picture
testsrc2 clip at qindex 60: 19.5 s against 2.4 s with motion and references (`decide` 352 vs 96), 38.0 s against
6.3 s with intra blocks too (480 vs 224). Cutting the search's own decisions instead was measured and rejected: no
rectangles, no intra candidate, or LAST alone each gave back a third to a half of the gain on testsrc2 (−4.8%, −4.5%,
−3.4% over the inter frames), and all three together nearly all of it (−0.5%).

**The gate.** `programs/enc-check.cyr`'s INTER line gains `bsizes=` (the distinct block sizes the decoder reads in the
inter frames), and its RD line the inter frames' own SSE, sample count and bytes. `make conformance`:
- **12 partition cases** (`d256`, `d352`, `d448`, `d480`, `d511`): every format and depth, both superblock sizes, two
  lossless, a lossless A B A B clip and a lossless picture-then-flat-grey clip, each held to aomdec and dav1d frame for
  frame, and lossless to the source. A partition case must read more than one block size, or it would prove nothing;
- the md5 anchors now apply only without the references, intra and partition bits;
- **two BD-rate cases** hold the partition search against fixed 8x8 blocks: testsrc2 at −2.5% (measured −5.1%) and
  mandelbrot at −5% (measured −10.9%).

**Tests** (`tests/av1_enc_inter.tcyr`, 380 → 429 assertions):
- **answers known by construction**, lossless (where a block a reference predicts exactly codes skip in a few bits
  and any other its noise residual in about eight a sample), at both superblock sizes:
  - a repeated picture is one 64x64 block, and the search goes no deeper (its plan is one node: the skip NONE ends
    it);
  - a 16x16 square of picture b pasted at (40, 8) into picture a (LAST2) is isolated exactly — every block skip, its 16
    cells off b (LAST), every other off a, three of the four quarters one 32x32 block each — with and without the
    motion search and intra blocks; fixed 16x16 blocks cannot isolate it;
- **the search's self-check** (`av1_enc_set_verify`) on every inter superblock: the plan coded again from the
  superblock's start costs exactly what the search said;
- **the bound is exact:** the bounded search and the whole one give byte-identical streams, key frames and inter
  frames, lossy and lossless, at both superblock sizes;
- sequences in every format; `av1_enc_sad_full` against its definition; an OOM sweep with the partition searched.

**Mutation testing**, with the canary: **27 mutants, 23 killed by the suite, 1 by the conformance BD-rate gate, 3
equivalent.** The first run left four mutants alive, and each got a witness:
- **the skip shortcut disabled on inter frames** (the leaf's skip not recorded): the full search reached the same
  one-block answer, only slower. The plan's node count is now checked;
- **the bound made too eager**, twice (abandoning at half the best): +55% bytes on the pan, and the self-check could
  not see it, since the search stays self-consistent. The bound-exactness test now kills both;
- **distortion dropped from the block's cost**: every known answer is lossless, where distortion is 0 whatever is
  chosen, so no suite case can see it. The BD-rate gate does: +3.25% against its bar of -2.5%.

The three equivalent mutants:
- **the flag reset before the search's replay:** the replay's costs are never used, and what it leaves (the MV grid
  values, contexts and pixels) is fixed by the plan, whatever MV stack it sees;
- **the intra plan's CfL alpha and transform size:** the search's cheaper chroma decision never tries CfL, and an
  inter frame is TX_MODE_LARGEST. Both are kept, so a plan codes whatever its leaf holds, as `av1_enc_block`'s does.

**Gates after bite 2:** `make test` 50 suites, **35,923** assertions (+49); `make fuzz` **7,429**; bench, `vet`,
`lint`, `fmt-check`, `version-check` and `distlib --check` green, all programs build, `dist/drishti.cyr` regenerated;
`make conformance` **5482 matched / 0 known-gap / 0 regressed / 0 skipped** (+183: the 12 partition clips, every
frame judged against aomdec and dav1d, and the two BD-rate cases, each of whose 60 decoded frames is judged too).

### Added — 0.8.9 bite 1: intra blocks in inter frames — each block intra or inter by RD

**An inter frame's block may be intra.** A new `decide` bit, `AV1ENC_DECIDE_INTRA` (128), lets each block of an inter
frame be coded intra where that costs less than its cheapest inter candidate. Without it every inter frame block is
inter, as in 0.8.8, and every stream is 0.8.8's byte for byte (the md5 anchors hold). `decide` 255 decides everything.

**The intra candidate** (`av1_enc_intra_decide`, `src/av1_enc.cyr`) is the key frame's machinery on the inter frame's
block: the luma mode search (13 modes, filter intra, the angle deltas of the best two directional modes) and the
chroma mode search (13 modes, angle deltas, CfL with its alphas), every trial the decoder's own `av1_residual` through
the intra hook. Its cost against the inter candidates' is an exact trial of the decided block: its skip as its levels
say, its mode info with `is_inter` 0, its tx size and its `coeffs( )`.

**The syntax is the inter frame's.** `av1_enc_write_mode_info` and `av1_enc_write_tx_size` now dispatch on the tile:
on an inter frame's they write `intra_block_mode_info` inside `inter_frame_mode_info` (5.11.22 in 5.11.18: the
`is_inter` symbol, the size-group luma mode CDF) and the tx size against the inter-aware context, as the decoder's
intra fork reads them. So every intra candidate is costed in the symbols the stream will carry. Key frames are
untouched.

**The coded block** (`av1_enc_intra_final`) follows the decoder's intra fork in order: the mode info,
`palette_tokens( )` and the palette store, the tx size, the coefficient contexts reset when skip or each transform
block's `coeffs( )`, and the intra stores (`av1_intra_store_mode` / `_block`). The sequence enables filter intra when
the bit is set.

**What it buys.** Against motion and references alone (`decide` 96), BD-rate over qindex 40 to 200: **−4.9%** on the
scrolled testsrc2 clip, **−1.9%** on the scrolled mandelbrot one, and **−11.9%** on a scene cut (three testsrc2
pictures, then three mandelbrot ones).

**The gate.** `programs/enc-check.cyr`'s INTER line already counted the inter cells; the cells of an intra block are
the rest. `make conformance`:
- **11 intra cases** (`d128`, `d192`, `d224`, `d255`): every format and depth, both superblock sizes, two lossless, a
  scene cut (`_cut`: testsrc2, then mandelbrot), each held to aomdec and dav1d frame for frame, and lossless, to the
  source;
- a **lossless `_cutflat` clip** (a testsrc2 picture, then pictures of flat grey, every sample exactly half the range,
  written byte for byte): the first inter frame's only exact prediction is DC_PRED, so a whole frame's worth of its
  cells must be intra (1,584 of 1,584 are);
- the md5 anchors now apply wherever neither the references nor the intra bit is set: every 0.8.8 stream, byte for
  byte;
- **two BD-rate cases** hold intra blocks against motion and references alone: the testsrc2 clip at −2.5% (measured
  −4.9%) and the scene cut at −6% (measured −11.9%).

**Tests** (`tests/av1_enc_inter.tcyr`, 336 → 380 assertions):
- **answers known by construction**, lossless, at both superblock sizes: flat grey after noise is intra in every cell
  and skip (DC_PRED is exact, no vector into noise is), with or without the motion search, and inter in every cell
  without the bit; a repeated noise picture is inter in every cell; a flat top block row over a copy of the reference
  is intra in exactly that row;
- **mixed content** (gradient pictures, then flat grey with a noise square, then noise) at three quantizers, so that
  intra skip blocks sit beside coded ones;
- the sequence header enabling filter intra with the bit; sequences in every format; an OOM sweep with intra blocks
  on.

**Found:**
- **An OOM sweep that tried to use 56 GB.** `dr_alloc_sweep` re-runs the whole encode once per allocation, and each
  intra block's sixty-odd trials multiply the allocations, while the encoder keeps everything it allocates
  (roadmap 0.8.10). The sweep with intra blocks on now encodes two 8x8 pictures; the suite runs in 78 seconds.
- **A desync only aomdec saw.** A mutant that skipped the coefficient-context reset after an intra skip block passed
  the whole suite, because every known answer was all skip and no coded block ever left nonzero contexts beside one.
  The mixed-content test now catches it.

**Mutation testing**, with the canary: **18 mutants, 11 killed, 1 redundant (removed), 5 equivalent, 1
quality-only.**
- **Redundant, removed:** the intra record's reference fields, which the writer never reads.
- **Equivalent:**
  - two mirrors of the decoder that are dormant in these frames: the inter-aware tx-size context (inter frames are
    TX_MODE_LARGEST, so no tx size is coded) and `palette_tokens( )` (palette is off);
  - two defensive lines: the skip reset before a residual pass, and the intra decision's own context save, which the
    inter decision has already made;
  - an RD tie-break no real input reaches.
- **Quality-only:** skipping the chroma mode search (+2.7% bytes on the pan). `av1_enc_pick_uv` is witnessed by the
  key-frame suite.

**Gates after bite 1:** `make test` 50 suites, **35,874** assertions (+44); `make fuzz` **7,429**; bench, `vet`,
`lint`, `fmt-check`, `version-check` and `distlib --check` green, `dist/drishti.cyr` regenerated; `make conformance`
**5299 matched / 0 known-gap / 0 regressed / 0 skipped** (+190: the 11 intra clips, every frame judged against aomdec
and dav1d, and the two BD-rate cases, each of whose 60 decoded frames is judged too).


## [0.8.8] - 2026-12-01

**drishti encodes inter frames.** The third encode batch: after its key frame, every picture is an inter frame — its
motion searched, each block's mode and reference chosen by rate and distortion — and every stream decodes in `aomdec`
and dav1d to exactly drishti's reconstruction, frame for frame. On scrolled clips the motion search needs 42.2–51.8%
fewer bytes than zero motion for the same PSNR, and the choice of references 4.0–6.8% fewer again; on a clip that
alternates two pictures, the references take 65% off. Each inter decision is a `decide` bit, and without it the encoder
is the earlier bite's byte for byte (gated by md5). Four bites, listed below newest first:
- **Reference selection (bite 4):** `AV1ENC_DECIDE_REFS` (64). A ring of the three previous pictures (LAST, LAST2,
  LAST3) and a GOLDEN picture refreshed every 16th; each block tries every distinct reference, each with its own MV
  stack and motion search.
- **Motion estimation (bite 3):** `AV1ENC_DECIDE_MOTION` (32). An eight-point pattern search, an exhaustive ±3 window
  and half- then quarter-sample refinement by the decoder's own MC; each block's mode among GLOBALMV, NEARESTMV, NEARMV
  and NEWMV by RD trials, at libaom's inter-frame multiplier.
- **The inter frame encoder (bite 2):** `av1_encoder_new` / `av1_encoder_encode`, one temporal unit per picture: a key
  frame, then inter frames with their residual coded and skip decided. The reconstruction is the decoder's own
  (`av1_inter_predict`, the encoder hook in `av1_transform_block_inter`, the decoder's frame end and reference update).
- **The inter frame header writer (bite 1):** every frame type written against the reference state; every frame header
  of the corpus rewritten bit-exact, with a census of the writer's branches gated.

**Found on the way:**
- The encoder grows with every frame it codes, as the decoder did before 0.8.5: roadmapped for 0.8.10, the encoder's
  memory bound.
- A motion search's known answers need a texture it can follow: a smooth texture with a noise floor has a flat trough
  along its contours (the aperture problem), and a four-point diamond stalls in a diagonal valley. Both shaped the
  search.
- One quantizer point misled twice (dropping the search's rate term, a constant bit estimate); BD-rate over the whole
  range said otherwise. libaom's SAD per bit was wrong at 10 and 12 bits until its known answers were computed.
- ffmpeg's `testsrc2` rounds an odd size down to even without a word; the odd-size cases use `mandelbrot`.
- drishti's comments cite `inter_frame_mode_info` as 5.11.15, which is the TX size syntax; it is 5.11.18.
- Two harness lessons: a mutation runner needs a canary (one reported kills against a suite already red), and zsh's
  `nomatch` aborts a chained command whose glob matches nothing (a gate run once ran nothing).

The arc's limits, from the roadmap: every block is single-reference and inter (no intra block in an inter frame, no
compound, OBMC or warp decisions), fixed block sizes on inter frames, TX_MODE_LARGEST, no primary reference frame,
pictures coded in display order. Full RDO is 0.8.9, rate control 0.8.10.

**Gates at the cut:**
- `make test`: 50 suites, **35,830** assertions.
- `make fuzz`: **7,429** assertions (4 harnesses).
- bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` all green; `dist/drishti.cyr` regenerated
  (v0.8.8); all five programs build.
- `make conformance`: **5109 matched / 0 known-gap / 0 regressed / 0 skipped** (was 4664 at 0.8.7), including 34 clips
  drishti encodes with inter frames and four BD-rate cases holding the motion search and the references against less.
- No new module (49 in all); one new test suite, `av1_enc_inter`. `drishti_version()` = 8008.

### Added — 0.8.8 bite 4: reference selection — a ring of three past pictures and a GOLDEN one, each block's by RD

**drishti chooses references.** A new `decide` bit, `AV1ENC_DECIDE_REFS` (64), gives the inter frames a reference
structure, and each block a choice among its references. Without it the encoder is bite 3's (or bite 2's), byte for
byte. `decide` 127 decides everything.

**The structure** (`av1_enc_ref_structure`, `src/av1_enc.cyr`), for picture k:
- slots 0, 1 and 2 hold the three pictures before it in a ring: LAST_FRAME is slot (k − 1) mod 3, LAST2 (k − 2) mod 3,
  and LAST3 k mod 3, the slot the picture refreshes;
- slot 3 holds a GOLDEN picture: the key frame, then every 16th picture (`AV1ENC_GOLDEN_INTERVAL`), which refreshes
  slot 3 as well as its ring slot;
- BWDREF, ALTREF2 and ALTREF point at GOLDEN too. Every picture is coded in display order, so nothing lies ahead, and
  GOLDEN is the farthest reference there is.

The header gains `av1_fh_set_ref_slot` (`src/av1_hdrw.cyr`): one reference pointed at a slot, its OrderHints[ ] entry
derived from the reference state as the parser derives it. Bite 1's writer checks the result.

**The choice** (`av1_enc_inter_decide`): each block tries LAST, LAST2, LAST3 and GOLDEN, in that order, skipping a
reference whose slot holds a frame an earlier one already holds (`av1_enc_inter_refs`; the first pictures after a key
frame find it in every slot). Each reference gets bite 3's candidates from its own MV stack (GLOBALMV, NEARESTMV,
NEARMV, and with the motion bit a motion search off that reference and its two NEWMVs), every one an RD trial.

**What it buys.** Against motion alone, BD-rate over qindex 40 to 200 on the two six-picture scrolled clips, the
identical key frame included: **−4.0%** (testsrc2 176x144) and **−6.8%** (mandelbrot 352x288). On a clip that alternates
two pictures, LAST2 holds the exact match from the third picture on: 13,523 bytes against 38,499 at q60.

**The gate.** `programs/enc-check.cyr`'s INTER line now counts the cells the decoder reads off each of LAST, LAST2,
LAST3 and GOLDEN. `make conformance`:
- **12 references cases** (`d64`, `d96`, `d127`): every format and depth, both superblock sizes, two lossless, an
  18-picture clip that reaches the GOLDEN refresh at picture 16, and two `_flip` clips alternating a testsrc2 and a
  mandelbrot picture. Each must carry the structure in every inter frame header, as the vector probe reads it
  (`ref_ring`), and each is held to aomdec and dav1d frame for frame, and lossless, to the source;
- the **lossless A B A B clip** must take the picture two back (LAST2, or the key frame as GOLDEN) for every cell after
  the second picture, the only exact prediction there is;
- **every case without the bit** must be bite 2's or bite 3's stream **byte for byte**
  (`tests/repro/enc-inter-motion.md5`, new, made by the committed bite-3 encoder before any bite-4 change, beside bite
  2's `enc-inter-d0.md5`);
- **two BD-rate cases** hold the references against motion alone, at −2% and −3.5%.

**Tests** (`tests/av1_enc_inter.tcyr`, 299 → 336 assertions):
- **the structure**, read back header by header over 18 pictures against the reference state each was written against:
  every slot, every refresh, picture 16's GOLDEN refresh;
- **answers known by construction**, on lossless noise pictures so that exactly one reference holds the picture: A B A
  B (LAST2), A B C A (LAST3: GOLDEN holds the same key frame and is not tried again), A B C D E A (GOLDEN, the key
  frame), pictures 0–19 then 16 again (the refreshed GOLDEN), at both superblock sizes; and A, noise, A moved, where
  only a motion search off LAST2 finds the one exact prediction;
- sequences with the references in every format, with and without the motion search; that without the motion bit no
  block is NEWMV; an OOM sweep with both bits.

**Found:**
- **A survivor showed the search ran off LAST for every reference** without any test noticing: the known answers were
  all exact at zero motion. The moved-LAST2 test now needs the search off the reference being tried.
- **A redundant early return.** Without the bit every reference is slot 0, so the duplicate check already leaves LAST
  alone; the shortcut gave identical streams and is gone.
- **My own test overflowed its buffer.** The structure test wrote 18 picture pointers into a 16-slot array; it
  surfaced when the 21-picture case was refused. The capacity is 24 now.

**Mutation testing**, with the canary (the unmutated suite green and both baseline streams equal to aomdec's before
any mutant is judged): **19 mutants, 18 killed, 1 redundant (removed)**.

**Gates after bite 4:** `make test` 50 suites, **35,830** assertions (+37); `make fuzz` **7,429**; bench, `vet`, `lint`,
`fmt-check`, `version-check` and `distlib --check` green, `dist/drishti.cyr` regenerated (still labelled v0.8.7); `make
conformance` **5109 matched / 0 known-gap / 0 regressed / 0 skipped** (+210: the 12 references clips, every frame of
each judged against aomdec and dav1d, and the two BD-rate cases, each of whose 60 decoded frames is judged too).

### Added — 0.8.8 bite 3: motion estimation and the inter mode decision — real motion vectors, chosen by RD

**drishti searches motion.** A new `decide` bit, `AV1ENC_DECIDE_MOTION` (32), applies to the inter frames: each inter
block searches a motion vector and chooses its mode by rate and distortion. Without the bit the encoder is bite 2's,
byte for byte: every block GLOBALMV, zero motion. The key frame's decisions stay bits 1–16, so `decide` 63 decides
everything.

**The search** (`av1_enc_motion_search`, `src/av1_enc.cyr`), on luma, off LAST_FRAME as the DPB maps it:
- **whole samples:** a pattern search from the zero vector and from the NEWMV predictor rounded to whole samples, at
  step 8 down to 1, each step trying its **eight** neighbours (the four directions and the four diagonals) until none
  is cheaper; then every whole sample within ±3 of its best (`AV1ENC_ME_FINE`), within ±64 samples
  (`AV1ENC_ME_RANGE`). Both were found necessary by known-answer tests, on the one block with no neighbour to lend it
  a start:
  - a four-point diamond stalls in a diagonal valley: moves of (12, 10) and (20, 6) each missed a block;
  - a descent stops in the first local minimum, and a smooth texture's SAD has a trough along its contours (the
    aperture problem) with the answer a lone pit in it: the window catches a pit near where the descent stops;
- **sub-samples:** the eight half-sample, then the eight quarter-sample neighbours of the best, by the SAD of the
  **decoder's own MC prediction** (`av1_mc_pred_core_ext` into its scratch; nothing written to the frame). Vectors are
  quarter-sample (`allow_high_precision_mv` is 0);
- the cost is SAD plus libaom's SAD-per-bit (`av1_init_me_luts`, 0.0418 q + 2.4107, in integer arithmetic) times an
  estimate of the difference's bits. The search only proposes.

**The decision** (`av1_enc_inter_decide`): GLOBALMV, NEARESTMV, NEARMV (RefMvIdx 1), NEWMV at the searched vector, and
NEWMV at the whole-sample best where the refinement moved off it. Each is a **trial**: the decoder's prediction and
`residual( )` at the vector the decoder would assign it, then its mode info and `coeffs( )` costed against the
estimator. The NEAREST and NEAR vectors come from the decoder's own MV stack (`av1_enc_mv_stack`: 7.10.2
`find_mv_stack` on the tile's context, set up as 5.11.23 sets it). The trial's reconstruction SSE is weighed by
libaom's RDCOST at libaom's **inter-frame** multiplier, and the cheapest is coded. The coefficient contexts are put
back after each trial.

**`av1_rd_mult_inter`** (`src/av1_rd.cyr`): libaom's `def_inter_rd_multiplier`, q² (3.2 + 0.0015 q), in exact integer
arithmetic. `scripts/refs/rd_ref.py` finds it equal to libaom's double arithmetic at all 768 (bit depth, qindex)
pairs (the key frame's differs at four), and `tests/av1_rd.tcyr` pins eleven.

**What it buys.** Against zero motion, BD-rate over qindex 40 to 200 on six-picture clips scrolled by ffmpeg's `scroll`
filter, the identical key frame included: **−42.2%** (testsrc2 176x144, 16x16 blocks) and **−51.8%** (mandelbrot
352x288, 32x32 blocks).

**The gate.** `programs/enc-check.cyr`'s INTER line now counts what the decoder reads, per inter mode (GLOBALMV,
NEARESTMV, NEARMV, NEWMV), plus the cells that move and those with a sub-sample vector. `make conformance`:
- **9 motion cases** (`_pan` scrolls the clip; `d32`, and one `d63` with a decided key frame): every format and depth,
  both superblock sizes, two lossless. Each must show its search ran (NEWMV cells and moving cells), is held to aomdec
  and dav1d frame for frame, and, lossless, to the source;
- **every case without the bit** must be bite 2's stream **byte for byte** (`tests/repro/enc-inter-d0.md5`, made by
  the bite-2 encoder before any bite-3 change);
- **two BD-rate cases** hold the motion search against zero motion, at −30% and −35%.

**Tests** (`tests/av1_enc_inter.tcyr`, 237 → 299 assertions; `tests/av1_rd.tcyr` +11):
- **Answers known by construction**, each built so that exactly one vector predicts the picture, wherever the block
  lies (the decoder's MC clamps an out-of-frame fetch as the picture was built), on a smooth texture with a fixed
  small noise so that the answer is unique:
  - a whole-sample move (4 right, 2 up): every cell decodes with (−16, 32) and skips;
  - far moves outside the window in all four diagonal directions, plus a shallow and a steep diagonal, so the search
    must travel every one of its step directions. These use a separable convex texture at 12 bits (X² + Y²): on the
    noised one, the noise floor is flat along the contours, and no descent reliably reaches a lone pit far away;
  - the decoder's own prediction at (6, −10), a quarter step from a whole sample, and at (12, −4), which only the
    half-sample step reaches: every cell decodes with it and skips at q100.
- **The helpers by hand:** the rounding (negative side included), the bit estimate, and libaom's SAD per bit at ten
  (bit depth, qindex) pairs.
- **Sequences with the search** in every format, and an OOM sweep with it on.

**Found:**
- **The SAD per bit was wrong at 10 and 12 bits,** found by computing its known answers. I had divided the AC step by
  64 / 1024 where libaom divides by 16 / 64, then rescaled a value libaom does not rescale. It is decision-only, but
  it is now libaom's exactly, checked at all 768 pairs.
- **The diagonal valley and the aperture problem**, above, both found by the known answers.
- **A corner is not a fair known answer.** Moving up at the top-left corner makes ten of the first block's sixteen
  rows its reference's top row, clamped and repeated: exact at the answer, but a landscape no descent follows. That
  test was replaced, and documented as such.
- **The mutation runner had no canary.** Its first run on the replaced test reported "killed" against a suite that was
  already red. It now refuses to judge mutants until the unmutated suites pass.
- **The sub-sample refinement moved off an exact whole-sample match** for a few bits of estimated rate, found by the
  same test. Hence the second NEWMV trial, and a bit estimate of one bit per doubling instead of two.
- **A single quantizer misled twice.** At q60 on one clip, dropping the search's rate term, and replacing the bit
  estimate with a constant, each looked better. BD-rate over the range said the opposite (+0.41% / +0.23% and +0.57% /
  +0.12% worse), and both stayed as they were.
- **A gate condition that wasn't by construction.** The first full run required a pan to show sub-sample vectors. At
  72x40 and 96x64 the scroll is about one whole sample a frame, and the search rightly found whole-sample vectors. The
  gate now requires only what the case guarantees (NEWMV cells, moving cells); the sub-sample search is held by the
  unit suite's exact answers.
- **The test's own `>>`:** the moved picture's chroma shift was written `dy >> 1` with `dy` negative. `>>` is logical
  in Cyrius, as CLAUDE.md warns.

**Mutation testing, on the final code:** 25 mutants, 18 killed, 7 quality-only.
- **Quality-only:** each of the seven still decodes in aomdec to drishti's reconstruction; each changes how good the
  choice is, not whether it is coded right. They are the search's rate term, the second NEWMV trial, the inter
  multiplier, two tie-breaks, a luma-only trial distortion, and the predictor's start row, each measured on the pan.
  The rate term was also measured over the whole quantizer range: it pays.
- **Killed only because earlier survivors forced new tests:**
  - a broken step direction or a four-point pattern (the far moves, every diagonal direction);
  - the negative rounding, the constant bit estimate and the 10 / 12-bit SAD per bit (the helper tests).
- **On the way:** the first run's diagonal step after the diamond gave an identical stream (the window covered it) and
  was removed. The far-move tests then showed a four-point pattern stalling in diagonal valleys, so the diagonals came
  back, at every step size.

**Gates after bite 3:** `make test` 50 suites, **35,793** assertions (+73); `make fuzz` **7,429**; bench, `vet`, `lint`,
`fmt-check`, `version-check` and `distlib --check` green, `dist/drishti.cyr` regenerated (still labelled v0.8.7); `make
conformance` **4899 matched / 0 known-gap / 0 regressed / 0 skipped** (+168: the 9 motion clips, every frame of each
judged against aomdec and dav1d, and the two clip BD-rate cases, each of whose 60 decoded frames is judged too).

### Added — 0.8.8 bite 2: the inter frame encoder — drishti's inter frames decode in aomdec and dav1d

**drishti encodes sequences.** The keyframe encoder became a streaming encoder (`src/av1_enc.cyr`):
`av1_encoder_new(base_q_idx, block_size, sb128, decide, out_err)`, then `av1_encoder_encode(e, src, ...)` once per
picture, each call returning that picture's temporal unit and its reconstruction. The first picture is the key frame
0.8.7 coded, with the sequence header in front. Every later one is a shown INTER_FRAME:
- at the next order hint (modulo 2^OrderHintBits), all seven references in slot 0, so LAST_FRAME is the picture before
  it, refreshing slot 0;
- its header `av1_fh_init_inter`'s (bite 1) with TX_MODE_LARGEST, no primary reference frame;
- every block GLOBALMV off LAST_FRAME, at the motion vector the decoder derives for it (`av1_setup_global_mv`; zero
  under the identity model), its residual through the forward transform and the quantizer, **skip** when every level
  is 0.

`decide` applies to the key frame alone; inter frames are cut in fixed blocks of `block_size`. `av1_encode_ivf` wraps
a list of pictures as one IVF file (frame k at pts k). `av1_encode_keyframe` and `av1_encode_keyframe_ivf` are now one
encoder's first picture, and still the 0.8.6 encoder's bytes when deciding nothing (the gate's md5s hold).

**The reconstruction is the decoder's, as on the key frame.** Three decoder pieces came out to be shared:
- **`av1_inter_predict`** (`src/av1_intertile.cyr`): storage loop 1 and compute_prediction, lifted out of
  `av1_decode_block_inter` unchanged — every decoded stream in the gate still matches.
- **The encoder hook** in `av1_transform_block_inter`, the twin of the intra one: with `AV1TILE_EKEY` set it takes each
  transform block's levels from `av1_enc_tx_levels` (the source quantized against the prediction the decoder's code
  just made) and reconstructs from them.
- **`av1_frame_dec_save_ctx`** (`src/av1_decode.cyr`): exit_symbol's saved frame context, now one function for the
  decoder's tile groups and the encoder.

`av1_enc_block_inter` runs the residual pass on that code, then writes the mode info
(`av1_write_inter_frame_mode_info`) with the skip it found, and each transform block's `coeffs( )`. The encoder keeps a
decoder's reference state: each frame ends in the decoder's `av1_frame_dec_finish` (the slots' saved motion field,
segment map and CDF context, from the coder's adapted CDFs) and the 7.20 update (`av1_dpb_update`), and each frame
header is written against the state the decoder reads it against.

**`av1_fb_set_single`** (`src/av1_intermode.cyr`) builds the block record the reader leaves for a single-reference
inter block — comp_group_idx 0, compound_idx 1, COMPOUND_AVERAGE, the frame's filter both ways — and refuses a
SWITCHABLE frame filter, a reference outside LAST..ALTREF, or a mode that is not a single-reference inter mode.

**The gate.** `programs/enc-check.cyr` takes a FRAMES count (a ninth config field). It encodes the pictures with one
encoder, decodes the stream back a temporal unit at a time, and prints an INTER line: what the decoder reads in the
frames after the first (their INTER_FRAMEs, their cells, and how many cells are inter, GLOBALMV and skip). `make
conformance` gains an **inter frame encoder** section of 13 clips (testsrc2; mandelbrot at odd sizes): 4:2:0 / 4:2:2 /
4:4:4 / monochrome at 8, 10 and 12 bits; 17x9 to 352x288; 8x8 to 128x128 blocks at both superblock sizes; two lossless;
two with a decided key frame. Each case must be shown to be what it names, by enc-check's INTER line and the vector
probe's frame types. Then, all hard: drishti decodes the stream to the encoder's reconstruction, drishti = aomdec frame
for frame, dav1d = aomdec, and lossless clips come out of aomdec as the source, byte for byte. The odd-size cases are
mandelbrot zooms: ffmpeg's testsrc2 rounds an odd size down to even without a word (99x61 comes out 98x60), which
enc-check's input size check caught on the first run of the section.

**Tests.**
- **New suite `tests/av1_enc_inter.tcyr`** (211 assertions):
  - sequences in every format, depth and block size, at both superblock sizes, decoding to their reconstructions;
  - the headers, each parsed against the reference state the frames before it left;
  - the order hint across its wrap (130 pictures);
  - the skip decision known by construction: a repeated lossless picture is all skip; a picture that IS its
    reference's reconstruction at q140 is all skip; one changed sample makes exactly its 16x16 block non-skip; every
    sample changed makes none skip;
  - the key frame byte for byte, the IVF file, the refusals (a later picture out of the first's format is refused and
    leaves the encoder usable), and an OOM sweep over a three-picture encode.
- **`tests/av1_intermode.tcyr`**: `av1_fb_set_single` round trips through the writer and the reader **word for word**,
  every one of the record's 70 words, not the handful the dispatch tests look at.

**Encoder failures are sticky**, as the streaming decoder's are. A refused picture (a bad argument, a later picture out
of the first's format, a first picture no key frame can be made for) leaves the encoder as it was; any failure while
a frame is being coded latches, and that call and every later one return it, since the reference state may be part
way through its update.

**Mutation testing:** 31 mutants, 27 killed, 4 equivalent.
- **Equivalent:** three lines that mirror the decoder but change no output in these frames — the lossless TX_4X4
  `tx_size`, the per-block `av1_tile_block_setup`, and the BlockDecoded marks. They are read only by an intra block,
  segmentation or deltas, and none of these frames has any. The fourth, a guard on storing the first picture's sequence
  header, was redundant (every first picture makes its own) and is gone.
- **Three survived the first run; each was a real gap, now closed:**
  - the order hint masked to 6 bits instead of 7 passed the wrap test, which checked picture 129, where 6 and 7 bits
    agree. It now checks picture 100 too;
  - `decide` leaking into the inter frames (a partition search on an inter tile) passed every test, because no test
    followed a decided key frame with inter frames. One does now, and requires the inter frames' fixed cut;
  - a failed picture was still counted. That is what made the encoder's failures sticky.

**Gates after bite 2:** `make test` **50** suites (new: `av1_enc_inter`), **35,720** assertions (+278); `make fuzz`
**7,429**; bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` green, `dist/drishti.cyr`
regenerated (still labelled v0.8.7); `make conformance` **4731 matched / 0 known-gap / 0 regressed / 0 skipped** (+66:
the 13 inter frame encoder clips, every frame of each judged against aomdec and dav1d, the lossless ones against the
source).

### Added — 0.8.8 bite 1: the inter frame header writer — every frame header of the corpus rewritten bit-exact

**The header writer writes every frame type.** Since 0.8.6, `av1_frame_write_uncompressed_header` (`src/av1_hdrw.cyr`)
refused INTER_FRAME and SWITCH_FRAME headers with `DR_ERR_UNSUPPORTED`; it now writes them. It takes a new `refs`
argument: the reference state the parser reads the header against. The OBU writers `av1_frame_header_write_obu` and
`av1_frame_write_obu` take `refs` too; an intra or shown-existing frame passes 0. Each new piece of syntax is the inverse
of its parser:
- **References:** `primary_ref_frame`, `ref_frame_idx[ ]`, and `frame_refs_short_signaling`. Under short signaling the
  record's `ref_frame_idx[ ]` must be exactly what 7.8's `set_frame_refs` derives from the last and golden indices.
  `delta_frame_id_minus_1` is derived from the slots' frame ids (5.9.2's `expectedFrameId` requirement), modulo
  2^idLen.
- **`frame_size_with_refs` (5.9.7):** the parser now records which `found_ref` was coded (`AV1FH_FOUND_REF`, 1 + i;
  decode-neutral). That slot must hold the frame's upscaled width, height and render size, which is where the parser
  takes them from.
- **Motion syntax:** `allow_high_precision_mv`, the interpolation filter, `is_motion_mode_switchable`,
  `use_ref_frame_mvs`, `reference_select`, `allow_warped_motion`, and `skip_mode_present` where 5.9.23 allows skip
  mode. The derivation of SkipModeFrame[ ] is now one function, `av1_skip_mode_frames` (`src/av1_frame.cyr`), shared by
  the parser and the writer.
- **Syntax coded against the primary reference frame's saved values:**
  - the loop filter deltas: each `update_*_delta` is set exactly where a delta differs from the slot's, libaom's rule;
  - segmentation's `update_map`, `temporal_update` and `update_data`: kept features must be the slot's;
  - global motion (5.9.24–5.9.29): each model's type, and its parameters by subexp coding against PrevGmParams. A
    parameter off its precision grid, or past its range, is refused;
  - film grain's `update_grain` and `film_grain_params_ref_idx`: a reloaded block must be the slot's.

The derived fields are checked as well: OrderHints[ ], SkipModeFrame[ ], what `load_previous( )` leaves, and on an
intra frame the inter syntax staying zero. So for every record the writer accepts, parsing its output against the
same reference state gives the record back word for word.

**`av1_fh_init_inter`** builds a consistent INTER_FRAME record for the encoder. Starting from `av1_fh_init_key`'s
frame, it is shown and not error resilient, with every reference in one slot. It has no primary reference frame,
quarter-pel motion, the regular eight-tap filter, single reference prediction and identity global motion; OrderHints[ ]
are derived from `refs`.

**The corpus check.** `programs/hdr-rewrite.cyr` now keeps each stream's reference state at the header level
(`av1_frame_update_refs` after every frame), so it parses and rewrites every inter frame header. Every frame header of
every stream in the gate is rewritten to its exact bits: **2,998 inter frame headers**, beside 1,109 intra and
shown-existing ones. The rewrite also counts which branches of the writer the corpus reaches (a new CENSUS line, held in
`make conformance`):
- 2,216 headers code against a primary reference frame, 315 take their size from a reference, and 322 code a ROTZOOM
  model;
- 38 reload film grain, 48 keep a slot's segmentation features, and 3 are switch frames.

Three branches no stream reaches, and the gate names them rather than passing them: short signaling (libaom compiles it
out: `FRAME_REFS_SHORT_SIGNALING 0`), TRANSLATION models and AFFINE models (libaom searches ROTZOOM models only). Those
three are held by the unit suite and the fuzz harness alone.

**Tests.**
- `tests/av1_hdrw.tcyr` gains 159 assertions (557 to 716).
  - **Known answers:** an inter frame header and a ROTZOOM model, packed by hand from the 5.9.2 syntax table, the subexp
    coding included.
  - **Hand-derived derivations:** 7.8's reference derivation for short signaling, and 5.9.23's SkipModeFrame[ ].
  - **Parser round trips** for every branch above.
  - **Exhaustive subexp round trips** at every band edge.
  - **Refusals** for each record the parser would read back differently.
- `tests/av1_hdrw.fcyr` gains an inter pass: random records against random reference states built from accepted
  records. Of 3,000, 859 are accepted and every one round trips.
  - The pass caught two writer bugs before this landed, each a crash: on a record it had already refused, the writer
    kept going and read the reference state at a null or invalid slot. The writer now stops before any such read.

**Mutation testing:** 41 mutants, 39 killed, 2 equivalent.
- **Equivalent 1:** a reference index bound that the `f(3)` write enforces anyway.
- **Equivalent 2:** the subexp band boundary. At `numSyms == mk + 3a`, `ns( 3a )` and the next band code identical bits.
- **Found by a survivor:** coding the mode deltas against 0 instead of the slot's survived the unit suite, the fuzz
  harness and the whole corpus. No stream codes mode deltas against a slot that has nonzero ones, and the fuzz reset
  every delta it poked. Both suites now kill it.

**Gates after bite 1:** `make test` 49 suites, **35,442** assertions (+159); `make fuzz` **7,429** (+7); bench, `vet`,
`lint`, `fmt-check`, `version-check` and `distlib --check` green, `dist/drishti.cyr` regenerated (still labelled
v0.8.7); all five programs build; `make conformance` **4665 matched / 0 known-gap / 0 regressed / 0 skipped** (+1, the
census).

## [0.8.7] - 2026-11-19

**drishti decides.** The second encode batch: the keyframe encoder chooses its partition tree, each block's intra
modes and its luma transform by rate and distortion. On the pictures `make conformance` measures, it needs 14.9–56.9%
fewer bytes than 0.8.6's fixed DC_PRED for the same PSNR, and every decided stream decodes in `aomdec` and dav1d to
exactly drishti's reconstruction. `decide` 0 is the 0.8.6 encoder byte for byte (gated by md5). Four bites, listed
below newest first:
- **The partition search (bite 4):** `av1_enc_search` tries NONE / SPLIT / HORZ / VERT per square region against the
  estimator, then codes the chosen tree with every block decided in full. A test-only self-check
  (`av1_enc_set_verify`) proves the search's state management exact. 31.7% fewer bytes than fixed DC on mandelbrot
  CIF, and 3.3–9.9% fewer than the best fixed block size.
- **The transform decisions (bite 3):** the luma transform size, and each transform block's type from its intra set,
  searched inside the encode hook against the decoder's own reconstruction. The intra lane now records TxTypes as the
  spec's `coeffs( )` does (decode-neutral).
- **Intra mode decision (bite 2):** a `decide` argument on `av1_encode_keyframe`. It searches the 13 luma modes, filter
  intra and angle deltas, then the 13 chroma modes and CfL with its alphas per plane. Each candidate is a trial of the
  decoder's own residual pass.
- **Rate and distortion (bite 1):** `src/av1_rd.cyr` and the symbol coder's estimator, which costs any writer's
  symbols under the CDFs as they stand, within 0.05% of the coded length; libaom's key-frame RD multiplier and RDCOST
  in exact arithmetic.

**Found on the way:**
- drishti's decoder accepted 4:2:2 partitions with no chroma shape (VERT at 64x64 and every other block twice as tall
  as wide) and left their chroma unreconstructed; `aomdec` and dav1d refuse them. They are now refused,
  `AV1_ERR_BAD_BLOCK` (16), with a committed reproducer (`tests/repro/refused/vert-422-64x64`).
- The 0.8.6 encoder ran outside any arena, so the decoder's per-transform-block scratch leaked; a block arena now
  bounds it.

The arc's limits, from the roadmap: one intra frame at a fixed qindex, no extended partitions (HORZ_A / _B,
VERT_A / _B, HORZ_4 / VERT_4), no palette or intra block copy decisions. Inter frames are 0.8.8, full RDO 0.8.9 and
rate control 0.8.10.

**Gates at the cut:**
- `make test`: 49 suites, **35,283** assertions.
- `make fuzz`: **7,422** assertions (4 harnesses).
- bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` all green; `dist/drishti.cyr` regenerated
  (v0.8.7); all five programs build.
- `make conformance`: **4664 matched / 0 known-gap / 0 regressed / 0 skipped** (was 4486 at 0.8.6), including the new
  BD-rate section that holds each decision set against fewer decisions.
- One new module (49 in all): `av1_rd`. One new error code: `AV1_ERR_BAD_BLOCK` = 16. `drishti_version()` = 8007.

### Added — 0.8.7 bite 4: the partition search — block sizes chosen by RD, 32% fewer bytes than fixed DC

**The encoder chooses its partition tree.** A new `decide` bit, `AV1ENC_DECIDE_PARTITION` (16), makes
`AV1ENC_DECIDE_ALL` 31. With it, the `block_size` argument is the smallest block the search may reach. Each superblock
is coded in two passes:
- **The search (`av1_enc_search`)**, every symbol against the estimator. Each square region tries NONE, then SPLIT
  (searching each quarter the same way), then HORZ and VERT. Each candidate costs its partition syntax (the partition
  symbol, `split_or_horz` / `split_or_vert` at an edge, or nothing) plus each of its blocks, decided and coded as
  `av1_enc_block` codes them. Before each candidate, the region's coefficient contexts are restored and its
  BlockDecoded cells cleared. Pixels and MI grid cells need nothing: every candidate codes the whole region and
  writes each cell before anything reads it. A winner that was not tried last is coded again from its plan, so the
  region is left exactly as it codes it.
- **The coding (`av1_enc_partition`)** from the superblock's start state (its contexts back, BlockDecoded cleared),
  over the plan: its partitions, and each block decided again with the full search against the CDFs as the coding
  has left them.

To keep it affordable, the search decides its blocks more cheaply (the 13 nominal luma modes; tx size for the
cheapest; DCT_DCT; chroma left at DC), and it prunes:
- a region whose NONE codes skip goes no deeper;
- HORZ and VERT are tried only where SPLIT beat NONE.

A 352x288 picture searched down to 8x8 takes 12.6 s, against 4.6 s at a fixed size; before the shortcuts it took
49 s.

**A test-only self-check (`av1_enc_set_verify`).** It costs every superblock's plan again from the superblock's start
and requires the search's own cost to match exactly. That holds because every block is deterministic under the same
state and the same unadapted CDFs. This is what witnesses the search's state management, which no decode check can
see: a wrong restore or a missing re-coding only changes which valid stream is chosen. Mutants of the region restore,
the BlockDecoded reset, the re-coding and its geometry all die on it.

**Found: a 4:2:2 conformance rule drishti broke on both lanes.** In 4:2:2, a block twice as tall as wide or taller
has no chroma shape: `Subsampled_Size` is BLOCK_INVALID for 4x8, 8x16, 16x32, 32x64, 64x128 and the 1:4 shapes. The
5.11.4 semantics require that `get_plane_residual_size( subSize, 1 )` is never BLOCK_INVALID.
- The search's first 4:2:2 encodes chose VERT at 64x64. aomdec refused them: "Block size 32x64 invalid with this
  subsampling mode". dav1d refused them too.
- **drishti's decoder decoded them without an error, leaving chroma that no transform reached.** It now refuses the
  partition with `AV1_ERR_BAD_BLOCK` (16, minted in the AV1 band and added to the distinctness test). The stream is
  committed as `tests/repro/refused/vert-422-64x64` in the refused-streams gate, and `tests/av1_decode.tcyr` refuses
  it too.
- The search leaves out any partition the frame's chroma cannot code. In 4:2:2 VERT is never tried, and at a right
  edge only SPLIT is left.

**The outcome, in `make conformance`.** Twelve decided cases (decide 16 and 31, every format including 8- and 10-bit
4:2:2, both superblock sizes) decode in aomdec and dav1d to drishti's reconstruction. Each is probe-checked to read
more than one block size. The BD-rate section now compares any two configurations; its two new verdicts hold the
search against the best fixed block size with every other decision:

| Picture | Search (down to 8x8) vs the best fixed size | Gate |
|---|---|---|
| mandelbrot 176x144 4:2:0 | -9.9% | -5% |
| testsrc2 176x144 4:2:0 (fine detail: 8x8 wins nearly everywhere) | -3.3% | -1.5% |

On mandelbrot 352x288 the search is -31.7% against fixed DC, against -23.1% for the best fixed size (16x16, decide
15). At every qindex measured it has both fewer bytes and a higher PSNR than the best fixed size.

**Verified:** `tests/av1_enc.tcyr` 417 -> 449 assertions. The bites 2–3 cases keep their fixed block size at decide 15.
The new partition cases run with the self-check on and require it to hold on every superblock. By construction:
- a flat picture is one 64x64 block;
- top and bottom halves of two values are HORZ (two 64x32 blocks: one exact, one a single DC coefficient);
- left and right halves are VERT in 4:2:0;
- in 4:2:2 the same picture has no block without a chroma shape, and is still split.

Also: an OOM sweep through the search, which found the search returning BOUNDS for an OOM (it did not latch the
block coder's errors on the estimator; fixed). 20 mutants, 18 killed. The two survivors are the shortcuts (the skip
stop and the rectangle pruning): they cost speed, not validity, and changed no tested choice.

**Gates after bite 4:** `make test` 49 suites, **35,283** assertions; `make fuzz` 7,422; bench, `vet`, `lint`,
`fmt-check`, `version-check` and `distlib --check` green, `dist/drishti.cyr` regenerated; all five programs build;
`make conformance` **4664 matched / 0 known-gap / 0 regressed / 0 skipped** (was 4615; +49: the twelve partitioned
cases, the refused 4:2:2 reproducer, the two partition BD-rate pictures).

### Added — 0.8.7 bite 3: the transform decisions — size and type chosen by RD, 15–57% fewer bytes than fixed DC

**The encoder chooses the luma transform.** Two new `decide` bits:
- `AV1ENC_DECIDE_TXSIZE` (4): every tx depth the block allows, up to Min( Max_Tx_Depth, 2 ) (5.11.15).
- `AV1ENC_DECIDE_TXTYPE` (8): each luma transform block's type, from its intra tx set (5.11.48: INTRA_1's seven types
  below 16x16, INTRA_2's five at 16x16, DCT_DCT alone from 32 up).

`AV1ENC_DECIDE_ALL` is now 15. Chroma transforms are fixed by the block size and the chroma mode, so nothing there
changes.

**The type is chosen inside the encode hook**, per transform block, in decode order. Each candidate is forward
transformed and quantized. Its rate is its `coeffs( )` against the estimator, including the `intra_tx_type` symbol,
whose CDF the luma mode selects. Its distortion is the SSE of the decoder's own reconstruction of it
(`av1_reconstruct_qm`), done in place over the prediction, which is then put back. DCT_DCT is tried first, so a tie
keeps it. The winner's levels go to the decoder exactly as before. Each candidate is costed from the transform
block's coefficient contexts as it found them, and the winner leaves them as its `coeffs( )` would, so the next
transform block is costed from where the decoder will be. After the pass, the block's contexts are put back for the
symbol pass.

**The size is chosen after the luma mode.** The mode search keeps its three cheapest candidates, at the largest
transform with DCT_DCT. Each of the three is then re-tried at every tx depth, with the type search on, and the
cheapest (mode, size) pair wins. The type search then stays on for the rest of the block, so the chroma search's luma
re-run and the final pass reproduce the types it chose.

**Decoder changes, both decode-neutral:**
- `av1_tx_dequant` is split out of `av1_transform_block`, so the search reconstructs with the decoder's own steps
  and matrix.
- The intra lane now records each luma transform block's type in TxTypes, as the spec's `coeffs( )` does on every
  lane (DCT_DCT for an all-zero block). Only an inter block's chroma ever reads it, and only inside its own block.
  `enc-check` and the tests read it to see what the decoder decoded.

**Memory:** each candidate's reconstruction scratch comes from a candidate arena, rewound per candidate. Without it,
a 64x64 block's pass piled up 788 KB of candidates; a decided encode now takes at most 67 KB more than an undecided one.

**The outcome, in `make conformance`.** BD-rate at equal PSNR against fixed DC_PRED at the largest transform (the gate
now judges decide 15):

| Picture | Modes only (bite 2) | Everything (decide 15) | Gate |
|---|---|---|---|
| mandelbrot 352x288 4:2:0, 8x8 blocks | -11.8% | -14.9% | -10% |
| testsrc2 176x144 4:2:0, 16x16 | -33.1% | -56.9% | -40% |
| mandelbrot 160x120 4:4:4 10-bit, 32x32 | -6.6% | -21.6% | -15% |
| mandelbrot 352x288 4:2:0, 64x64 (new) | -2.5% | -42.7% | -30% |

At 64x64 blocks the fixed encoder's PSNR stalls near 33 dB, because TX_64X64 keeps only its lowest 32 frequencies;
the smaller transforms lift it. Each gate threshold is set inside its measured value, so a decision that stops paying
fails the gate. New decided cases (decide 4, 8 and 15, across every format and both superblock sizes) are probe-checked:
the decoder must read more than one luma transform size, and some luma type other than DCT_DCT.

**Verified:** `tests/av1_enc.tcyr` 271 -> 417 assertions. The decided cases now run at decide 15, and the RD
objective is checked for every decision alone and together. By construction:
- impulses (flat 128, one 228 per 8x8 block) must take IDTX in every luma cell, as the decoder reads it: IDTX keeps
  the impulse's reconstruction error on that one sample, so every block edge stays exactly 128;
- noise in 64x64 blocks at qindex 20 must never keep TX_64X64, which drops the top 32 frequencies;
- one flat 64x64 block 22 above its prediction must keep TX_64X64: one DC coefficient, against 4 or 16;
- a flat picture must keep DCT_DCT, since a tie keeps it.

Also tested: the type candidates against the decoder's own membership table (`Tx_Type_In_Set_Intra`, a different
table from the `Inv_Set` ones they come from), the top-3 list's insertion, the memory bound, and the poisoned arenas.

28 mutants: 19 killed, 4 stream-equivalent, 5 quality-only.
- Stream-equivalent: the context restore before the winner's write (the write does not depend on what was there);
  DCT_DCT for an all-zero winner (no type is coded); the qindex > 0 gate (qindex 0 is lossless); TxTypes taking OTT
  for an all-zero block (both lanes leave DCT_DCT there).
- Quality-only, unseen by any test: costing a candidate from contexts another candidate polluted, not advancing them
  for the next transform block, re-trying only the cheapest luma candidate, ties going to the later candidate, and
  the type search staying on into the next block's mode trials. Each changes which valid stream is coded, not
  whether it is valid. An exact-cost oracle would be needed to see them.
- The first run's two real gaps, both shrinking INTRA_1's candidates (five of seven tried, or Set2's table read for
  Set1), are closed. The candidate list is now a helper pinned against the spec's sets.

**Citations corrected:** the angle info is 5.11.42 / 5.11.43 (cited as 5.11.20 / 5.11.21, in `src/av1_modeinfo.cyr`
too), `read_tx_size` is 5.11.15, CflAllowed lives in the `uv_mode` CDF selection (9.3; it was cited as 5.11.25, which
is `read_ref_frames`), and `intra_frame_mode_info` is 5.11.7 (cited as 5.11.16 in `docs/sources.md`).

**Gates after bite 3:** `make test` 49 suites, **35,246** assertions; `make fuzz` 7,422; bench, `vet`, `lint`,
`fmt-check`, `version-check` and `distlib --check` green, `dist/drishti.cyr` regenerated; all five programs build;
`make conformance` **4615 matched / 0 known-gap / 0 regressed / 0 skipped** (was 4575; +40: fourteen decided cases at
decide 4, 8 and 15 with one lossless check, and the 64x64-block BD-rate picture).

### Added — 0.8.7 bite 2: intra mode decision — drishti picks its modes, and spends 7–33% fewer bytes for the same PSNR

**The keyframe encoder decides.** `av1_encode_keyframe` / `_ivf` take a `decide` argument (`AV1ENC_DECIDE_*`), and
each block's modes are chosen by rate and distortion:
- **luma** (`AV1ENC_DECIDE_YMODE`): the 13 intra modes at angle delta 0, the five filter intra modes where filter intra
  is allowed (the sequence header then sets `enable_filter_intra`), and the six other angle deltas of the two cheapest
  directional modes;
- **chroma** (`AV1ENC_DECIDE_UVMODE`): the 13 modes, their angle deltas likewise, and chroma-from-luma. CfL's alphas
  are searched per plane (magnitudes 1, 3, 6, 10, 15 of each sign, then within 2 of the best), alpha_u, then alpha_v,
  then alpha_u again with 0 allowed, since the joint sign never codes both zero.

`decide` 0 is the 0.8.6 encoder byte for byte, and the gate holds it to the 0.8.6 binary's md5s
(`tests/repro/enc-d0.md5`).

**Each candidate is a trial**, made of the decoder's own code:
- the decoder's residual pass runs over the planes the candidate changes. A new `Av1Block` field, `AV1BLK_PLANE_SKIP`,
  names the planes `residual( )` leaves out; the decoder never sets it, so decoding is unchanged;
- its rate is the candidate's mode info, tx size and `coeffs( )`, written against bite 1's estimator under the CDFs as
  the block finds them;
- its distortion is the SSE against the source, and its cost libaom's RDCOST.

Between trials the encoder puts back what a trial changed. The block's coefficient contexts are saved and restored,
and the BlockDecoded cells a trial marked are cleared, so every trial, and the final pass after them, starts from
the state the decoder will be in. The chroma search first re-runs the chosen luma, because CfL reads it.

**Found: the 0.8.6 encoder leaked the decoder's scratch.** A decoder takes its per-transform-block scratch
(prediction edges, the inverse transform, the dequantized block) from its frame arena (ADR 0002). The encoder ran
outside any arena, so every block's scratch stayed allocated, and seventy trials a block would have multiplied that.
Each block's decisions and residual pass now allocate from a block arena rewound at every trial. A decided encode of
a 128x64 picture takes no more memory than an undecided one; before, it took 15–25 MB more. `coeffs( )`'s encoder also
kept a per-call scratch allocation, now kept once.

**The outcome, in `make conformance`:**
- 18 decided cases over every format and bit depth, both superblock sizes and 128x128 blocks. Each decodes in aomdec
  and dav1d to exactly drishti's reconstruction, lossless ones to the source. Each is probe-checked to have decided
  something: the decoder reads more than one luma mode, and more than one chroma mode.
- A new section, mode decision against fixed DC_PRED. Three pictures are encoded at qindex 40–200 both ways, every
  stream judged the same way, and the BD-rate at equal PSNR must be at most -3%. It is:
  - -11.8% for mandelbrot 352x288 4:2:0 in 8x8 blocks;
  - -33.1% for testsrc2 176x144 4:2:0 in 16x16 blocks;
  - -6.6% for mandelbrot 160x120 4:4:4 10-bit in 32x32 blocks.
  At every qindex measured, the decided encode has both fewer bytes and a higher PSNR.
- Luma alone gains less (-1.9% to -8.9%). One mode per fixed-size block, through a DCT only, is all it can change
  until the transform type and the partition are decided too.

A decided encode is about 8x slower than an undecided one (the 16 gated pictures: 1.9 s to 15 s).

**Verified:** `tests/av1_enc.tcyr` 163 -> 271 assertions; `tests/av1_residual.tcyr` 82 -> 107, for the plane mask. Where the
answer is known by construction, a test-only decision log (`av1_enc_set_log`) checks the search's choice:
- vertical stripes must take V_PRED, PAETH or FILTER_V_PRED;
- horizontal stripes must take H_PRED, PAETH or FILTER_H_PRED;
- stripes in 64x64 blocks, where filter intra is not allowed, must take V_PRED or PAETH;
- chroma equal to the luma must take CfL( 8, 8 ), an alpha only the refinement reaches;
- a flat U plane must take CfL( 0, 8 ), reachable only by the third alpha search.

Also tested: the frame RD cost falls below DC_PRED's for each decision; a decided encode codes the same bytes with its
arena poisoned at every rewind; the memory bound; refusals; OOM sweeps.

31 mutants: 28 killed, 3 equivalent. The equivalent three each add a constant across one block's candidates: running
the other planes in a trial, counting their SSE, and the defensive mode-info reset. The first run left 8 survivors,
5 of them test gaps, now closed:
- the nominal-mode comparison, which filter intra had hidden;
- the two-cheapest-directional helper (two mutants);
- the third CfL pass;
- the decoder-side plane mask.
Three of 0.8.6's mutants, equivalent only while every mode was DC, are now live and killed, as predicted: the 64x64
BlockDecoded clear at 128x128 superblocks, the swapped neighbour modes, and the chroma tx type. Its others stay
equivalent until block and transform sizes vary (the tx-depth neighbours, among them).

The first known answer was wrong, and the search showed it. Filter intra's FILTER_V_PRED taps (-10 topleft + 16 top
+ 10 left, with topleft = left) are an exact copy on vertical stripes, and cheaper to signal than V_PRED. A known
answer has to list every exact candidate.

**Gates after bites 1–2:** `make test` 49 suites, **35,100** assertions (was 34,853); `make fuzz` 7,422; bench,
`vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` green, `dist/drishti.cyr` regenerated; all five
programs build; `make conformance` **4575 matched / 0 known-gap / 0 regressed / 0 skipped** (was 4486; +89: the 16
byte-identity pins, the 18 decided cases with their four lossless checks, and the three BD-rate pictures, each 10
streams judged and one verdict).

### Added — 0.8.7 bite 1: rate and distortion, the two quantities every encoder decision weighs

**The symbol coder can estimate.** `av1_sym_enc_est_new` (`src/av1_symbol.cyr`) makes an ESTIMATOR: an encoder that
every writer runs against unchanged, which validates each symbol exactly as the coder does (a refusal is the same sticky
`DR_ERR_BOUNDS`), then adds its cost and stops. Nothing is coded, nothing is pushed, and no CDF adapts, whatever the
caller's adapt flag. So a choice's rate is its writers run against an estimator, under the CDFs as they stand.
- The cost is the share of the range the coder actually gives the symbol: it reads the CDF's top 9 bits, as the coder
  does, and adds the minimum-probability term at the range's geometric midpoint (`av1_sym_cost`).
- `Cost[ p ] = round( 512 log2( 32768 / p ) )`, in 1/512 bits (libaom's `AV1_PROB_COST_SHIFT`), is built in integers
  from 24 squarings of a Q30 mantissa. It is correctly rounded at every p; 16 or 20 fraction bits are not.
- On three seeded streams of 20,000 symbols the estimate is within 0.05% of the coded length (0.5% is asserted).

**`src/av1_rd.cyr` (new module, 49):** the distortion (`av1_rd_sse`, over the visible samples only), libaom's key-frame
RD multiplier (`av1_rd_mult`), its distortion units (`av1_rd_dist`) and `RDCOST` (`av1_rd_cost`). The multiplier is
exact integer arithmetic, equal to libaom's double arithmetic at 764 of 768 (bit depth, qindex) pairs. At the other
four the product is an exact integer that libaom's double falls one short of.

**Verified:** `scripts/refs/rd_ref.py` holds every known answer (the table against 60-digit logarithms, the streams
through its own port of the coder, the multiplier against libaom's arithmetic); `tests/av1_rd.tcyr`, 114 assertions.
31 mutants: 28 killed, 3 equivalent (a mantissa of exactly 2^31 that squaring cannot produce; an early return that only
skips an empty loop; the upper clamp moved to 32768, which now reads the table's own 0). Two survivors of the first run
were real gaps, now closed: that clamp could index one past the table, and the chroma SSE case had no out-of-plane
samples to catch a clip to the luma plane.

## [0.8.6] - 2026-11-18

**drishti encodes.** The first encode batch: a picture in, a standalone `.ivf` out that `aomdec` and dav1d decode to
exactly the reconstruction drishti returns. Any format drishti decodes works, at 64x64 and at 128x128 superblocks.
Lossless encodes come back from `aomdec` as the source, byte for byte. Six bites, listed below newest first:
- **The encoder (bites 5–6):**
  - `av1_encode_keyframe` / `av1_encode_keyframe_ivf` (`src/av1_enc.cyr`): one key frame at a fixed square block size,
    DC_PRED everywhere, the largest transform, skip when the levels are zero;
  - its reconstruction is the decoder's own code on the decoder's data, through one hook in `av1_transform_block`
    and the decoder's frame and tile setup;
  - then the 128x128-superblock encode lane, including the plan-driven tile writer's sbSize branch, which had never
    run.
- **The header writers (bite 4):** `src/av1_hdrw.cyr` writes all of 5.5, the 5.9.2 intra and shown-existing frame
  header, and the tile group and frame OBUs. Each is the exact inverse of its parser, and a record it accepts is the
  record the parser reads back, word for word. Every sequence and intra frame header of 471 corpus streams is
  rewritten to its exact bits.
- **The forward transform and the quantizer (bites 2–3):**
  - `src/av1_ftx.cyr`, the spec's inverse transposed, bit-exact with libaom's own forward transform;
  - `src/av1_fquant.cyr`, libaom's dead-zone rules in exact arithmetic, equal to libaom's wherever its reciprocal
    divides exactly.
- **Carried from 0.8.5 (bite 1):** the streams libaom and dav1d refuse that drishti decoded are now refused at
  libaom's unit, for libaom's reason. Two checks are new: the ends of the headers (5.3.4 / 5.3.5) and the
  `segment_id` range (6.10.8).

The arc's limits, from the roadmap: one intra frame, a fixed block size, DC prediction only. Mode decision, inter
frames and rate control are 0.8.7–0.8.11.

**Gates at the cut:**
- `make test`: 48 suites, **34,853** assertions.
- `make fuzz`: **7,422** assertions (4 harnesses).
- bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` all green; `dist/drishti.cyr` regenerated
  (v0.8.6); all five programs build.
- `make conformance`: **4486 matched / 0 known-gap / 0 regressed / 0 skipped** (was 3971 at 0.8.5).
- Four new modules (48 in all): `av1_ftx`, `av1_fquant`, `av1_hdrw`, `av1_enc`. Two new programs (`hdr-rewrite`,
  `enc-check`). `drishti_version()` = 8006.

### Added — 0.8.6 bite 6: the encode lane at 128x128 superblocks — 0.8.6's outcome holds at both sizes

**The encoder codes at 128x128 superblocks.** `av1_encode_keyframe` / `av1_encode_keyframe_ivf` take a new `sb128`
argument and, with it, `BLOCK_128X128` blocks. Only three things are the encoder's own:
- the superblock loop (sbSize4 32, the BLOCK_128X128 root);
- `clear_cdef` over four 64x64 units;
- record storage four times the size.

The rest is decoder code the encoder already runs:
- the partition tree's W128 CDF and 8-symbol alphabet (shared with the reader);
- the BlockDecoded mask;
- the 64x64 chunking of a 128-wide block's residual (5.11.34), whose order is the order the recorded `coeffs()` are
  written.

**The plan-driven encode lane ran at 128x128 for the first time.** `av1_tile_set_sb128` had never been called on an
encode tile, so `av1_encode_tile`'s sbSize branch never executed. It now round trips a 256x128 frame:
- one 128x128 block, then a SPLIT tree down to 32x32;
- with read-only and adaptive CDFs;
- with eight loop-restoration units, four per superblock, each coded by `av1_write_lr` at the 128x128 size and read
  back with its own coefficients.

**Verified:**
- **Six 128x128-superblock cases join `make conformance`'s "keyframe encoder" section** (16 cases now). They cover
  128x128 blocks; a lossless 200x136 whose second 128x128 block overhangs the MI grid by 14 MI; 4:4:4; 10-bit 4:2:2;
  monochrome; and 10-bit lossless. drishti's decode equals the reconstruction, `aomdec` equals drishti and dav1d
  agrees, and both lossless cases come back from `aomdec` as the source file.
- **Each case first proves its stream's `use_128x128_superblock`** is the size it names, through the vector probe. It
  was canary-tested: a case naming the wrong size fails SETUP.
- **Tests:** `tests/av1_enc.tcyr` now runs its lossless, lossy, grid and OOM groups at both superblock sizes (163
  assertions). The 128x128-only cases:
  - 128x128 blocks in every MI cell, checked by the decoder's grids;
  - a 128x128 block overhanging the grid, and the 8x8 split at the bottom edge;
  - for every block size 8x8 to 64x64, the 64x64- and 128x128-superblock encodes reconstruct the same picture: the
    superblock size changes the tree, not the leaves;
  - refusals: 128x128 blocks at 64x64 superblocks, and an `sb128` that is not 0 / 1.
- `tests/av1_tile.tcyr` gains the plan-driven 128x128 round trips (+13).

**Mutation testing:** 11 mutants over the 128x128 code in both encode paths; the canary dies first. 9 are killed.
Two are equivalent:
- BlockDecoded cleared at the 64x64 size feeds only above-right / below-left availability, which DC prediction never
  reads;
- dropping the `sb128` range check is caught later anyway: the header writer refuses a `use_128x128_superblock` of 2
  as a one-bit field.

**0.8.6's acceptance outcome now holds:** drishti emits a standalone `.ivf` that `aomdec` decodes, at both
superblock sizes, for any picture drishti decodes.

**Gates:**
- `make test`: 48 suites, **34,853** assertions (+81).
- `make fuzz`: **7,422** assertions.
- bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` all green; `dist/drishti.cyr` regenerated.
- `make conformance`: **4486 matched / 0 known-gap / 0 regressed / 0 skipped**. That is +14: 6 self-checks, 6 decoder
  comparisons, 2 lossless-source checks.

### Added — 0.8.6 bite 5: the keyframe encoder — a picture in, a standalone `.ivf` aomdec decodes

**drishti encodes a picture.** `av1_encode_keyframe` (`src/av1_enc.cyr`, a new module) takes a `DrFrame` and returns
a temporal unit: a temporal delimiter, a sequence header OBU and a frame OBU. Alongside it comes the reconstruction,
the exact picture a decoder outputs. `av1_encode_keyframe_ivf` wraps it as a standalone IVF file. Any format drishti
decodes is accepted: 1 or 3 planes; 8, 10 or 12 bits; 4:2:0, 4:2:2 or 4:4:4.

The decisions are fixed, the simplest that still code any picture:
- one KEY_FRAME in one tile at 64x64 superblocks;
- every superblock split down to one block size (8x8, 16x16, 32x32 or 64x64), and SPLIT wherever a larger block's
  half would leave the frame;
- DC_PRED in every plane, with the largest transform the block allows (DCT_DCT; the 4x4 WHT when lossless);
- every transform block's levels from the bite-3 quantizer over the bite-2 forward transform of source minus
  prediction, at the frame's `base_q_idx` (0 = lossless);
- a block whose levels are all zero is coded skip.

**The reconstruction is the decoder's own, by construction:**
- One hook in `av1_transform_block`: when the tile carries an encoder context (`AV1TILE_EKEY`, a new tile field), each
  transform block's levels come from `av1_enc_tx_levels` instead of `coeffs()`. That function quantizes the source
  against the prediction the decoder code has just made.
- The encoder runs the decoder's own `av1_residual` as its residual pass. Prediction, dequantization, the inverse
  transform, BlockDecoded and the loop-filter tx sizes are therefore the decoder's code on the decoder's data.
- The frame and tile come from the decoder's setup: `av1_frame_dec_new`, and `av1_frame_tile_setup`, split out of
  `av1_frame_dec_tile` so both lanes share it. `av1_frame_dec_finish` ends the frame.
- Each block is coded in two passes. The residual pass records each transform block's levels and context position.
  The symbol pass then writes the mode info (skip decided by the levels), the tx size and each `coeffs()` in that
  order, which is the order the decoder reads them.

**Verified against two decoders drishti had no hand in.** A new "keyframe encoder" section of `make conformance`
(through the new `programs/enc-check.cyr`) encodes ten ffmpeg pictures. They cover every format, 8 / 10 / 12 bits,
all four block sizes, qindex 0 to 200 and sizes down to 17x9. Each case must pass three checks:
- drishti, decoding the `.ivf` it wrote, outputs exactly the encoder's reconstruction;
- `aomdec` outputs exactly drishti's decode, and dav1d agrees with `aomdec`;
- at qindex 0, `aomdec`'s output is the source file, byte for byte.

**Canary-tested:** a DC-prediction rounding bug planted in the code both lanes share left every in-process check
green. The lossless residual even absorbed it and still came back "exact". `aomdec` caught it in 11 of the 12 checks
it makes, both lossless-source comparisons included. That is why the section exists. Measured on a 176x144
mandelbrot: PSNR 48.9 dB at qindex 20 down to 24.6 at 255, and 10,466 bytes down to 216.

**Tests:** `tests/av1_enc.tcyr`, 95 assertions, each a whole encode:
- **Lossless gives the source back** through `av1_decode_obus`: every format, 8 / 10 / 12 bits, every block size,
  sizes 1x1 to 200x120. Among them are frames ending mid-block and mid-MI, and a 100x100 whose 64x64 blocks overhang
  the MI grid.
- **Lossy:** 50 cases across four formats, four block sizes and qindex 1 / 128 / 255. In each the decoder outputs
  exactly the encoder's reconstruction, the error never grows as the qindex falls, and a coarse quantizer spends fewer
  bytes.
- **What the decoder reads:** the stream decoded with the decoder's own frame pieces, then its MiSizes / YModes /
  Skips grids checked cell by cell. Every cell has the block size asked for and DC_PRED; edge blocks are split to
  8x8; a flat picture is all skip; a half-flat one mixes skip and coded blocks side by side.
- a flat 64x64 is a 24-byte temporal unit whose tile is the all-skip tile of the plan-driven writer;
- the IVF file, the refusals (null, a non-square or 4x4 or 128x128 block, qindex 256 / -1, 4:4:0, 2 planes, 9 bits,
  a frame needing two tile columns), and the OOM sweep.

**Mutation testing:** 37 mutants over the encoder and the decoder hook; the canary dies first. 30 are killed. Two
first survived as test gaps, now closed:
- nothing overhung the MI grid, where the skip context stops at the edge;
- the 2-plane and 9-bit refusal tests never reached the encoder, because `dr_frame_new` refuses both. Those frames
  are now edited into a valid record.

The 7 left are equivalent under the fixed decisions:
- every mode is DC and every block a uniform square, so swapped neighbour modes and tx-depth neighbours change
  nothing;
- the left coefficient contexts are indexed by absolute row, so clearing them at a superblock row's start is a no-op
  in one tile;
- the tx type is always DCT_DCT;
- no block is 4 rows tall, so the chroma above-availability fallback never runs;
- a lossless frame codes and filters no tx size;
- the hook's error return is unreachable (it allocates nothing).

They become live mutants as the encoder grows choices.

**Decoder changes, decode-neutral:**
- the `AV1TILE_EKEY` field and its branch in `av1_transform_block`;
- the `av1_frame_tile_setup` split.

`make conformance` holds every decode case where it was.

One new module (48), one new program (`programs/enc-check.cyr`; five programs).

**Gates:**
- `make test`: 48 suites, **34,772** assertions (+97).
- `make fuzz`: **7,422** assertions.
- bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` all green; `dist/drishti.cyr` regenerated.
- `make conformance`: **4472 matched / 0 known-gap / 0 regressed / 0 skipped**. That is +22: 10 encoder self-checks,
  10 decoder comparisons, 2 lossless-source checks.

### Added — 0.8.6 bite 4: the header, OBU and tile group writers — nothing in a stream is hand-built

**The encode lane writes its own headers.** `src/av1_hdrw.cyr` (a new module) is the exact inverse of the two header
parsers, writing from the same records:
- `av1_seq_write` inverts `av1_seq_parse`: all of 5.5. That covers reduced still pictures, timing info, the decoder
  model, every operating point with its tier, delays and initial display delay, frame ids, every tool flag, screen
  content and integer-MV selection, and colour config in all three profiles.
- `av1_frame_write_uncompressed_header` inverts `av1_frame_parse_uncompressed_header`: the 5.9.2 header of an intra
  frame (KEY_FRAME, INTRA_ONLY_FRAME) or a shown existing frame. That covers frame size, superres, render size,
  uniform and explicit tiles, quantizer deltas and matrices, segmentation, delta q / lf, loop filter deltas, CDEF,
  restoration, film grain, frame ids, the temporal point, and the buffer removal times for the OBU's own layer. An
  inter frame's header returns `DR_ERR_UNSUPPORTED` (roadmap 0.8.8).
- The OBUs: `av1_obu_write`, `av1_td_write_obu`, `av1_seq_write_obu` and `av1_frame_header_write_obu` (5.3.1, with
  trailing bits); `av1_tile_group_write` (5.11.1: the tg_start / tg_end flag, byte alignment, little-endian
  `tile_size_minus_1`); `av1_frame_write_obu` (5.10). The IVF writer (`dr_ivf_writer_*`) already existed.
- Records for the encoder:
  - `av1_seq_init` picks the profile from the format, the fewest frame size bits, level 31 and 7 order hint bits.
  - `av1_seq_set_sb128` switches on 128x128 superblocks.
  - `av1_fh_init_key` builds a shown key frame in one tile, TX_MODE_SELECT, or ONLY_4X4 when lossless.
  - `av1_fh_set_tiles_uniform` lays out uniform tiles at any legal log2.
- `dr_uvlc_write` (4.10.3, with the 2^32 - 1 escape) in `src/bits.cyr`.

**The contract: a record the writer accepts is the record its parser reads back, word for word.** It refuses
(`DR_ERR_BOUNDS`) a value its field cannot carry, and an implied value the record contradicts. It also refuses a
value in any field the syntax does NOT code. Without that, a header could silently mean a different record from the
one the encoder built. Such fields:
- a slot past a count: tile starts, operating points, grain points, AR coefficients, CDEF strengths past
  `1 << cdef_bits`;
- a value its condition drops: `cb_mult` with no cb points, `ref_order_hint` without error resilience, a removal
  time for an operating point that does not hold the OBU's temporal / spatial layer;
- a derived value: MiCols / MiRows, CodedLossless, an intra frame's identity global motion, the
  `loop_filter_delta_enabled` that `setup_past_independence` leaves.

The writer refuses what the parser's 6.8.20 checks refuse too: grain point values must increase, and 4:2:0 grain
covers both chroma planes or neither.

**Decoder change, decode-neutral.** A reduced still picture's frame header now records `error_resilient_mode = 1`.
5.9.2 assigns none on that path. libaom (`read_uncompressed_header`) and dav1d (`parse_frame_hdr`) both set 1. Every
condition that reads it is already settled by FrameIsIntra or by `refresh_frame_flags` 0xFF, so no stream decodes
differently. It is the recorded value, though, so the writer must round trip it.

**Verified:**
- **The corpus, rewritten** (the new "header writers" sections of `make conformance`, through the new
  `programs/hdr-rewrite.cyr`): 471 streams, each parsed and written back to its exact bits. They are:
  - the 34 committed reproducers (no libaom needed);
  - all 242 published libaom vectors;
  - the 195 libaom, rav1e and SVT-AV1 streams the run generates.

  That is 538 of 538 sequence headers and 1,107 of 1,108 intra frame headers. The other one is EQUIV: an SVT-AV1
  segmentation feature coded -64, which the parser clips to -63. It has two codings of one header, and the rewrite
  parses back to the same record. Counted, not rewritten: 2,941 inter headers, and 57 that name a reference slot
  (inter frames, and shown existing frames of a slot the empty state does not hold). No sequence or intra header
  fails to parse.
- **Streams the writers alone build**, decoded by drishti identically to `aomdec`, with dav1d agreeing: a
  temporal delimiter, a sequence header OBU, and a frame OBU around the tile writer's all-skip DC tile. Five formats:
  8-bit 4:2:0 64x64, monochrome 128x64, 10-bit 128x128, 8-bit 4:4:4, 12-bit 4:2:2. This is the shape of 0.8.6's
  acceptance outcome, a standalone `.ivf` `aomdec` decodes. For now the picture is flat and the superblocks 64x64:
  real content and the 128x128 encode lane are the next two bites.
- **Hand-packed known answers**, field by field from the syntax tables: the default sequence header
  (`00 00 00 F9 57 FF C4 21 80 04`), the key frame header (`10 01 28 00 00 02`), a reduced still picture, the OBU
  framing and the tile group framing. They are the same bytes aomdec and dav1d decode above.

**Tests:**
- `tests/av1_hdrw.tcyr`, 557 assertions. Every round trip asserts the parsed record equal to the written one, word
  for word, plus exact bits consumed, valid trailing bits and an identical rewrite. It covers:
  - every format `av1_seq_init` accepts, sizes 1x1 to 65536x65536, and every tool, timing and decoder model option;
  - all 20 uniform tile layouts of a 16 x 8 superblock frame; explicit tiles, including the 4096 x 4608 frames whose
    area forces two tile rows;
  - every quantizer, segmentation, delta, loop filter, CDEF, restoration and film grain branch;
  - superres down to the small-width floor; intra-only frames, shown existing frames, frame ids, and removal times by
    temporal and spatial layer;
  - a refusal for every implied, range-limited or uncoded field, each isolated as the record's only fault;
  - the OBU and tile-group framing, read back by the decoder's own walker and `av1_tile_group_parse`, including a
    4-tile frame OBU whose header is not byte aligned;
  - end to end through `av1_decode_obus`: eight cases in five formats, partial superblocks and lossless among them, as
    one frame OBU and as a frame header plus tile group;
  - the OOM sweep.
- `tests/av1_hdrw.fcyr`, a new fuzz harness. 6,000 random records are generated: valid ones, then random field writes
  in range and just past it, with the derived fields sometimes recomputed. The writer accepts about 40% of them and
  every accepted record must round trip word for word. Its first run found a leak the unit suite had missed:
  operating point slots past `operating_points_cnt_minus_1` were never checked.

**Mutation testing:** 145 mutants over the writers and `dr_uvlc_write`, run against both suites, all killed; the
canary dies first. The first run left 14 survivors, all test gaps:
- 7 refusal tests passed for the wrong reason, the record holding a second fault (one isolated "diff_uv without
  separate_uv_delta_q" was in fact refused by its qm_v);
- 7 cases no test reached. The subtlest: a frame OBU's own byte alignment only matters with several tiles behind a
  header that is not byte aligned.

The parser's `error_resilient_mode` change is killed by both suites.

**Also found and fixed in the writers, before they shipped:**
- `av1_fh_init_key` gave a frame past MAX_TILE_AREA (4096 x 4608) a one-tile record, which 5.9.15's minLog2Tiles
  forbids. It now refuses those as it already refused frames wider than MAX_TILE_WIDTH.
- `av1_tile_group_write` accepted an empty or negative last tile.
- The film grain writer emitted 4:2:0 grain on one chroma plane, which the parser refuses.

One new module (47), one new program (`programs/hdr-rewrite.cyr`; four programs).

**Gates:**
- `make test`: 47 suites, **34,675** assertions (+557).
- `make fuzz`: **7,422** assertions (4 harnesses, +6).
- bench, `vet`, `lint`, `fmt-check`, `version-check` and `distlib --check` all green; `dist/drishti.cyr` regenerated.
- `make conformance`: **4450 matched / 0 known-gap / 0 regressed / 0 skipped**. That is +476: the 471 rewrite cases
  and the 5 writer streams.

### Added — 0.8.6 bite 3: the quantizer, the inverse of 7.12.3's dequantization

**The encode lane has a quantizer:** `av1_quantize_block` (`src/av1_fquant.cyr`, a new module) turns a block of
forward-transform coefficients into the levels `Quant[]` that `coeffs()` codes and the decoder dequantizes back. Its
layout is the decoder's (`tw x th`, stride `tw`).

The steps are the decoder's own:
- `get_dc_quant` / `get_ac_quant` over `Dc_Qlookup` / `Ac_Qlookup` at the block's qindex plus the plane's deltas
  (`av1_fquant_set`; 7.12.2);
- the DC step at (0, 0) and the AC step elsewhere;
- with a quantizer matrix, the decoder's step-1b `Round2( q * Quantizer_Matrix, 5 )` at each position.

The spec defines only dequantization; the quantizer is the encoder's choice. drishti's is **libaom's dead-zone "B"
quantizer rule set, in exact integer arithmetic**:
- A coefficient inside `zbin = Round2( Round2( fz * S, 7 ), log2 dqDenom )` is 0.
- Above it, the level is `floor( ( |c| + round ) * dqDenom / S )`, with `round = Round2( ( fr * S ) >> 7, log2
  dqDenom )`.
- The level is capped at the largest one the decoder neither clamps nor wraps through its `0xFFFFFF` mask.
- libaom's default factors: `fz` 84, or 80 once `dc_q` reaches 148 / 592 / 2368 (qindex 132 / 132 / 133); `fr` 48;
  both 64 at qindex 0. `av1_fquant_set_factors` overrides them (64 / 64 rounds to nearest).

At qindex 0 a lossless block passes through exactly: the forward WHT's outputs are 4x its lifting, and the step is 4.

**Verified**, by a new port, `scripts/refs/quant_ref.py` (`Dc_Qlookup` / `Ac_Qlookup` read from the spec markdown):
- **Properties**, over every qindex, bit depth, dqDenom and DC / AC step (17.9 million values): the dead zone,
  symmetry, monotonicity, the reconstruction error within the bound the definition implies, the cap, and lossless
  exactness.
- **libaom's own quantizer**, compiled from `ref/` by a new C harness (`scripts/refs/quant_libaom.c`:
  `av1_build_quantizer` + `aom_highbd_quantize_b_helper_c`):
  - it equals a Python emulation of its reciprocal arithmetic on every value;
  - it equals drishti **wherever that reciprocal divides exactly**: 90,954 coefficients.
  - libaom divides through a 16-bit reciprocal (`invert_quant`), which can round a level **up** once the numerator
    `( |c| + round ) * dqDenom` passes about 55,000 (most often at dqDenom 4). In the other 630 coefficients
    libaom's level is above the exact one, never below, and within its provable bound. drishti's i64 divides exactly.

**Tests:** `tests/av1_fquant.tcyr`, 473 assertions:
- 72 coefficient and 57 block known answers (the block ones through the forward transform, every size);
- the default factors at their crossovers; the steps with plane deltas;
- the properties re-checked against the decoder's own `av1_dequant_coeff`;
- a quantizer-matrix block whose every level is the coefficient at the decoder's weighted step;
- end to end through `av1_reconstruct`: 600 lossless blocks back exactly at 8, 10 and 12 bits, and lossy error
  falling with qindex at 8x8, 32x32 and 64x64;
- nearest rounding recovering every level from its own reconstruction; refusals; no allocation per call.

**Mutation testing:** 21 mutants, all killed but one equivalent. No 8-bit `dc_q` is 147, so the 8-bit threshold
148 -> 147 cannot be seen; 148 -> 149 is killed. One mutant first survived, a gap: no test accepted a factor of exactly
128. Now one does.

One new module (46).

**Gates:** 46 suites, **34,118** assertions (+473), **7,416** fuzz (3 harnesses); bench, `vet`, `lint`, `fmt-check`,
`version-check` and `distlib --check` all green (`dist/drishti.cyr` regenerated); all three programs build. `make
conformance` is unchanged at **3974 matched / 0 known-gap / 0 regressed / 0 skipped**: the decoder is untouched.

### Added — 0.8.6 bite 2: the forward transform, the transpose of the spec's inverse, bit-exact with libaom's

**The encode lane has a forward transform:** `av1_forward_transform_2d` (`src/av1_ftx.cyr`, a new module) turns a
spatial residual block into the coefficients the spec's inverse transform and reconstruct process take back to it.
It covers every transform drishti's decoder inverts: DCT 4..64, ADST 4/8/16, identity 4..32, the lossless 4x4
Walsh-Hadamard, all 19 sizes and all 193 legal (size, type) pairs.

The spec defines only the inverse; the forward is the encoder's choice. drishti's is the **transpose of the spec's
inverse, at the spec's own constants**:
- 7.13.2.3's DCT and 7.13.2.7 / .8's ADST8 / ADST16 are operation lists (a permutation, butterflies B, Hadamards H).
  Their transpose is the steps in reverse, each transposed: `B( angle, 0 )` becomes `B( -angle, 0 )`; `B( angle, 1 )`
  and `H` are symmetric, so their own transposes; each permutation is inverted. Each transposed B rounds as the
  inverse's does.
- ADST4 is `Round2( M^T * T, 12 )`; the identity transforms are their own transposes.
- The WHT is an exact integer lifting, so its forward is its exact inverse: a lossless block round-trips bit for bit.
- The 2D driver undoes 7.13.3 in reverse: the 7.12.3 FLIPADST flips on the input, the columns, the rows, then x
  sqrt(2) for a 2:1 rectangle. A 64-point dimension keeps its lowest 32 frequencies, the only ones 7.13.3 reads.
  Every 1D transform of length N has gain^2 = N / 2, so the 2D scale is `2 ^ ( rowShift + 6 - log2W - log2H )`; where
  it is applied is libaom's placement (`av1_fwd_txfm_shift_ls`).

**Verified two independent ways**, by a new port, `scripts/refs/fwd_txfm_ref.py`:
- **The derivation:** each forward 1D matrix is the exact transpose of the spec inverse's, in rational arithmetic;
  every gain^2 is N / 2; libaom's shift table sums to the derived scale for all 19 sizes; the lossless round trip is
  exact; the lossy round trip is within 2 (8-bit residuals) and 5 (12-bit) below 64 points.
- **libaom's own forward transform**, compiled from `ref/` by a new C harness (`scripts/refs/fwd_txfm_libaom.c`, which
  `#include`s `av1_fwd_txfm2d.c` for its static driver), equals the port **bit for bit**: 2,400 1D vectors, 762
  blocks over all 193 pairs, and 500 lossless blocks against `av1_fwht4x4_c`.

The one difference: libaom computes its cosines at 10 to 13 bits by size, for int32 headroom. drishti computes in
i64, so the spec's 12-bit `Cos128_Lookup` serves everywhere, and the bit-exact comparison sets libaom's precision to
12. At libaom's own precision the coefficients differ by rounding only. At 8 bits the unquantized round trip is
within 1 at either precision (2 at 16x32 / 32x16), so the choice costs nothing measurable next to quantization.
rav1e's forward transforms are Daala lifting designs, a different family, not comparable bit for bit. libaom stores
its coefficients transposed (`out[ j * h + i ]`); drishti keeps the spec's `Dequant[ i ][ j ]` layout.

**Tests:** `tests/av1_ftx.tcyr`, 1,625 assertions:
- known answers from the port for all 12 1D kernels, every pair at 8 and 12 bits, and the WHT kernel (one case by
  hand);
- each pair's exact round-trip error through drishti's own inverse;
- 2,000 lossless blocks back exactly;
- the 64-point zeroing; the refusals (`AV1_ERR_BAD_TX` for a 32-point ADST, a 64-point identity, a non-4x4 lossless
  block, sizes and types out of range);
- each lazily built table failing in turn with `DR_ERR_OOM`; and no allocation per call (`dr_alloc_sweep`: 0).

**Mutation testing:** 25 mutants, all killed. One, a logical shift in the WHT's `e = ( a - d ) >> 1`, first survived.
It is an **equivalent mutant inside the 2D lossless path**: wrapping i64 arithmetic turns the shift's 2^63 error into
multiples of 2^62, and the final x 4 sends those to 0 mod 2^64. The kernel is now pinned on its own.

**Bench:** `tests/av1_ftx.bcyr`. The forward runs about 13% faster than its inverse: 9.9 us against 11.3 us at 8x8,
1.06 ms against 1.24 ms at 64x64. It has no clamps and allocates nothing per call.

Its two lazily built tables join `av1_tables_init`. One new module (45).

**Gates:** 45 suites, **33,645** assertions (+1,629), **7,416** fuzz (3 harnesses); bench, `vet`, `lint`,
`fmt-check`, `version-check` and `distlib --check` all green (`dist/drishti.cyr` regenerated); all three programs
build. `make conformance` is unchanged at **3974 matched / 0 known-gap / 0 regressed / 0 skipped**: the decoder is
untouched.

### Fixed — 0.8.6 bite 1: the two stream kinds 0.8.5 carried, refused where and why libaom refuses them

**drishti now refuses both stream kinds that 0.8.5 carried, at the same unit and for the same reason as libaom, and
accepts the rest bit-exact.** The two kinds are libaom 3.15.3 `--aq-mode=2 --cq-level=0` encodes and SVT-AV1 streams
with chroma qindex offsets (`--chroma-u-ac-qindex-offset 20 --chroma-v-ac-qindex-offset -30`). Both are non-conformant
encoder output: libaom 3.14.1 and 3.15.3 refuse them, and so does dav1d 1.5.4. Three checks decide them, two of them
new:
- **The ends of the headers** (new). 5.3.1 ends a sequence header or frame header OBU with `trailing_bits()` (a 1,
  then zeros to the end of the OBU; 5.3.4, 6.2.4). A frame OBU's header (5.10), and a tile group's own header
  (5.11.1), end in `byte_alignment()` instead, whose zero bits "shall be equal to 0" (5.3.5, 6.2.5). drishti looked
  at none of these bits: it skipped to the byte boundary. The SVT-AV1 streams' frame header ends where the bits after
  it say it cannot, and aomdec refuses them with "byte_alignment() is not all 0 bits". drishti decoded their tile
  data from the misaligned offset, and was saved, when it was, only by the tile's exit process. Both OBU walks and
  the large-scale tile camera path now check, through `av1_obu_trailing_bits_ok` / `av1_obu_byte_alignment_ok`
  (`src/av1_obu.cyr`), and refuse with the new **`AV1_ERR_BAD_TRAILING` (15)**. `av1_seq_parse` now records where
  its syntax ends (`av1_seq_bits_consumed`), as the frame header always did.
- **The `segment_id` range** (new). 6.10.8: "It is a requirement of bitstream conformance that the postprocessed
  value of segment_id ... is in the range 0 to LastActiveSegId". libaom refuses a value outside it ("Corrupted
  segment_ids"); dav1d substitutes segment 0. drishti **clamped** it into range, a value neither reference uses, and
  decoded on. Some `--aq-mode=2` encodes code exactly such a value. `av1_read_segment_id` now refuses it with the new
  **`AV1_ERR_BAD_SEGMENT_ID` (14)**, reading segment 0, and `av1_write_segment_id` refuses to code one
  (`DR_ERR_BOUNDS`).
- **The tile's 8.2.4 exit process** (since 0.8.5 bite 4). The other `--aq-mode=2` encodes end a tile with ~1 KB of
  non-zero data after the trailing bit. aomdec says "Failed to decode tile data", and dav1d's strict mode (its CLI
  default) refuses the same way. drishti has refused them since bite 4, with `AV1_ERR_BAD_FRAME`, which is why the
  item looked open at the 0.8.5 cut: nobody re-ran it after bite 4.

How it was found: the symbol sequence of a refused tile, logged from drishti and from the instrumented libaom in
`ref/`, is identical (15,030 symbols with equal CDF state). Then both decoders' exit checks were probed (libaom: 842
bytes left after the marker, 839 of them non-zero; drishti: the same bits). dav1d with `--strict 0` decodes the
stream, which locates its refusal. SVT-AV1 4.2.0, the version 0.8.4 found the stream with, was recovered from the
package cache, because the installed encoder became 4.3.0 the same day. The SVT-AV1 streams' frame headers misparse
identically in every decoder: the sequence header says `separate_uv_delta_q = 1`, and every decoder then reads
`diff_uv_delta = 0` and nonsense chroma deltas. Where SVT-AV1's writer departs from the syntax is the encoder's
defect, and is not chased here.

**Verified:**
- A 90-stream scratch sweep matched `aomdec` on every unit, in verdict and in the check named. It covered both kinds
  over six sizes and 1 and 4 frames: libaom at both superblock sizes and two speeds, SVT-AV1 4.2.0 and 4.3.0 with
  and without quantizer matrices. 34 `byte_alignment` refusals gave err=15, 28 tile-data refusals err=12, 12
  "Corrupted segment_ids" err=14, and all 16 streams libaom accepts decode bit-exact. Six more encodes crashed
  libaom's own `aomenc`.
- **Three committed reproducers**, gated by their error code in a new `make conformance` section, "refused streams"
  (`tests/repro/refused/`, outside the memory-bound glob; one `.expect` line per unit, an md5 or `err=N`):
  `svt-uvoff-64x64` (970 bytes, err=15), `aq2-segid-96x64` (err=14) and `aq2-tile-96x64` (err=12). A canary showed
  the code is what makes each decisive. A harness without the segment check fails `aq2-segid` with "err=12, want
  err=14", one without the header ends fails `svt-uvoff` with "err=12, want err=15", and a missing `.expect` fails.
- **Mutation testing:** 28 mutants, all killed. They cover every requirement in the two predicates (the one bit,
  the in-byte zeros, the padding bytes, nbBits > 0, the header-only OBU, an aligned end), the writer, the recorded
  position, the FRAME-vs-header branch, all nine call sites across the two walks and the camera path (each killed
  by its own walk's test), the code, and the segment check (both ways out of range, the top segment, the value
  returned, the writer's mirror).
- **Error codes are now checked for collisions.** This bite first gave `AV1_ERR_BAD_TRAILING` the value 13, which
  `src/av1_itx.cyr` already uses for `AV1_ERR_BAD_TX`; each module mints its own codes and nothing compared them.
  Found while reading `av1_itx.cyr` for bite 2. It is now 15, and `tests/av1.tcyr` asserts that every AV1 code is
  in the band 10..29 and that no two are equal (seen to fail with the old 13).
- The fixtures were non-conformant: every test header builder in four suites and the decode fuzz harness ended a
  sequence or frame header OBU with no trailing bits. They now call the new encode-side `av1_obu_write_trailing_bits`
  (5.3.4's inverse, for the coming header writers). `frame_build_fh` splits into the header OBU form and the frame
  OBU form, so each test keeps exercising what it was written for.

`make conformance` is **3974 matched / 0 known-gap / 0 regressed / 0 skipped** (was 3971: the three refused
reproducers). No conformant stream is refused: the run with the header ends alone also gave 3971 / 0 / 0 / 0, with
every SVT-AV1 case encoded by 4.3.0.

**Gates:** 44 suites, **32,016** assertions (+134), **7,416** fuzz (3 harnesses); bench, `vet`, `lint`, `fmt-check`,
`version-check` and `distlib --check` all green (`dist/drishti.cyr` regenerated); all three programs build. No new
module (44).

## [0.8.5] - 2026-11-16

**Decode is conformance-clean, and hardened.** All 242 published libaom conformance vectors decode bit-exact on every
frame, and the decode path is fuzzed from real streams and fault-injected. That is the last decode batch; 0.8.6
starts the encoder. Twelve bites, listed below newest first:
- **Conformance (bites 1–4):**
  - all 242 vectors of libaom's `test_vectors.cc` gated on every frame, with no decoder change;
  - libaom's invalid-stream corpus gated unit by unit. It found two defects, both fixed: superres at small widths
    (the `Min(16, UpscaledWidth)` floor; equal widths are not scaled) and the 8.2.4 exit process (trailing bit
    and zero padding).
- **Input bounds (bites 5–6):**
  - 8.2.6's symbol-range precondition on every symbol, in both lanes;
  - a reconstruct guard on every block-level frame write. Intra-lane transform errors now reach the tile instead
    of being dropped.
- **Faults and memory (bites 7–8):**
  - every allocation can be made to fail, and every failure stops the decode with `DR_ERR_OOM`. Fault injection
    found ~45 unchecked allocations and silent mis-decodes on OOM, all fixed.
  - A streaming decoder now settles at a fixed footprint: a per-frame arena, a frame pool, and reference slots
    that own their saved data ([ADR 0002](docs/adr/0002-decoder-memory-frame-arena-and-pool.md)). Before, it grew
    by ~35–60 bytes per pixel per frame.
- **Warp (bite 9):** libaom's `LS_MAT` clamp turned out to be debug asserts. None is needed: the accumulator's sums
  are bounded by geometry, proved in a port.
- **Fuzzing (bite 10):** corpus-guided fuzzing of the streaming decoder.
  - It mutates 18 committed reproducers.
  - Its oracles see what an output check cannot: fenced inputs, poisoned memory, sticky documented codes, a reset.
  - Two new APIs: `av1_decoder_set_frame_size_limit` and `av1_decoder_reset`.
  - It found a large-scale tile output frame escaping the size limit, now checked.
- **Reference ports (bites 11–12):** every known answer comes from a committed port again: motion compensation,
  motion-vector prediction and superres. They found three things no test witnessed:
  - dav1d's H-only rounding constant;
  - three parity terms of the far MV scans;
  - both compound extra-search combine branches.

  Each is now pinned.

`drishti_version()` returns **8005**. No new module (44).

`make conformance` is **3971 matched / 0 known-gap / 0 regressed / 0 skipped**, up from 3314 at 0.8.4. New in it:
- the whole published corpus;
- the invalid-stream corpus;
- libaom superres encodes from 8 to 30 samples wide;
- a per-site OOM sweep of the committed reproducers;
- a memory-bound section: every reproducer fed four times through one decoder, bit-exact on every pass, with no
  allocation after the second, under a poisoned arena.

**Not done, carried to 0.8.6:** two kinds of stream that libaom and dav1d refuse but drishti decodes:
- libaom `--aq-mode=2 --cq-level=0` encodes;
- an SVT-AV1 stream with chroma qindex offsets.

drishti may be missing a check there. The batch's acceptance outcome held without it.

**Gates:** 44 suites, **31,882** assertions, **7,416** fuzz (3 harnesses); bench, `vet`, `lint`, `fmt-check`,
`version-check` and `distlib --check` all green; all three programs build.

Next is 0.8.6: drishti emits a standalone `.ivf` that `aomdec` decodes. That means a forward transform, a
quantiser, header and OBU writers, a first intra encoder, and the encode lane at 128x128 superblocks.

### Added — 0.8.5 bite 12: the motion-vector and superres reference ports, restored; five unwitnessed MV lines found

**Every known answer in `src/`, `tests/` and `docs/` now comes from a committed port.** The last lost generators
were the 0.7.62–0.7.65 MV ports (`mv_ref.py`, `mvscan_ref.py`, `mvdriver_ref.py`) and the 0.7.85–0.7.87 superres
ones (a checksum script, `resize_ref.py`, `upscale_geom.py`, `sr_ref.py`). Four ports replace them, each transcribed
from the spec and, where a second implementation is comparable, asserting it equal:
- **`mv_ref.py`** covers `setup_global_mv` (7.10.2.1), `lower_mv_precision` (7.10.2.10) and `Round2Signed`. It
  transcribes libaom's `gm_get_motion_vector` and `lower_mv_precision` (`ref/aom`) and asserts them equal to the
  spec on 64,579 legal inputs. It also records the two inputs where they differ, neither of which a legal header
  produces:
  - `allow_high_precision_mv` with `force_integer_mv`;
  - an odd low-precision translation, which `tests/av1_mv.tcyr`'s "translation lp 4/-2" case is. drishti follows
    the spec there.
- **`find_mv_stack_ref.py`** covers the spatial candidate list (7.10.2: the scans, both search stacks, sorting,
  extra search, context and clamping, `clamp_mv_row` / `_col`). It is spec-only, deliberately: libaom's
  `setup_ref_mv_list` weights rows by `processed_rows`, folds rows -3 and -5 into one loop, and decides the
  top-right probe from partition geometry. dav1d keeps its own grid. Neither is comparable call for call; the
  composition is checked by the bit-exact corpus. The arithmetic cases (644, 656, the ±256 / 576 clamps) are
  derived by hand.
- **`upscale_filter_ref.py`** computes the 64 `Upscale_Filter` checksums from the spec's table (checked against
  the spec markdown). `--dav1d` checks that `dav1d_resize_filter` is that table negated, entry for entry.
- **`superres_upscale_ref.py`** compares dav1d's `resize_c` (split `src_x` / `mx`) and `scale_fac` /
  `get_upscale_x0` with 7.16. They are equal on all 525,824 width pairs superres can produce up to 1024, and on
  20,000 random rows. It reproduces the row, geometry, chain and whole-frame answers. It also asserts
  `test_superres_mi_clamp`'s, which `superres_ref.py` had only printed.

**What it found: five Cyrius mutants that survived `tests/av1_mv.tcyr`.** The decoder's code is right: the spec
port agrees with it, and real streams decode bit-exact. But the tests did not witness these lines:
- **The parity terms of the far scans.** S14 (`scan_row(-3)` at odd row and column) laid ONE MV over cells (3,5)
  and (3,6), so a probe of (3,6) — `delta_col = 1` with the parity dropped — passed. S15 did the same down a
  column for `delta_row`. No case had `scan_col(-3)` at an odd column, so its column term was free.
- **Both branches of compound extra search's combine that D7 does not take.**
  - With one stack entry the spec appends `combinedMvs[1]` when `combinedMvs[0]` repeats it, and
    `combinedMvs[0]` otherwise. D7 only repeats.
  - With none, both pairs are appended in order.

  Taking `[1]` on a miss, and swapping the order, both survived.

The fix:
- S14 and S15 now carry DECOY cells where a wrong probe would land.
- **S17** is new (`scan_col(-3)` at an odd column).
- **D11** (the miss branch, its one candidate from the far row) and **D12** (the empty branch) are new.

All five mutants are red now. The port's two surviving canaries showed the gaps first: the row-parity term and
the combine miss branch. The port mirrors every case.

**Verified.**
- **Cyrius mutants**, each in an isolated tree copy: 19 red, plus two green controls.
  - the five above, plus the row term of `scan_row`'s parity;
  - global MV: `x` from `mi_row`, the flooring `Round2`, the translation shift;
  - lowering: the `force_integer_mv` rounding, an odd negative pushed away from zero;
  - the `find_mv_stack` driver: the `REF_CAT_LEVEL` bonus, the clamp border, the DRL `z = 2`;
  - `scan_row`: the `useStep16` threshold;
  - superres: the row accumulator start, the step's rounding term, `x0`'s `+ 128`, and two filter taps swapped
    with the row sum kept.
- **Port canaries:** 22, all red on the assertion they target, none on an import or path error. Two were green
  until the new cases (the row-parity term and the combine miss branch): they were the MV gaps above.
- **Gates:** 44 suites, 31,882 suite assertions (+27, all in `tests/av1_mv.tcyr`) + 7,416 fuzz; `make conformance`
  3971 / 0 / 0 / 0, unchanged. `src/` changes are comments only.

**Also fixed: spec section numbers.**
- drishti cited sorting, extra search and add extra MV candidate as 7.10.2.13, .11 and .12. The spec's own
  cross-references number them .11, .12 and .13. Fixed in `src/av1_mv.cyr` and `src/av1_frame.cyr`
  (comments only), `tests/av1_mv.tcyr`, `tests/av1_intertile.tcyr`, `docs/sources.md`, the roadmap and
  `state.md`.
- `docs/sources.md` no longer calls the temporal scan deferred; it landed in 0.7.104.
- Two `tests/av1_intermode.tcyr` citations named `scratchpad/nbctx_ref.py`, a port that has been in
  `scripts/refs/` all along.

### Added — 0.8.5 bite 11: the motion-compensation reference ports, restored from the spec and dav1d

**The MC suites' known answers come from committed ports again, and now from the SPEC, not from one
implementation.** `tests/av1_mc.tcyr` (the sub-pel table), `tests/av1_mc_kernel.tcyr` (`put_8tap`) and
`tests/av1_mc_emu_edge.tcyr` (`emu_edge`) cited generators written to a scratch path in 0.7.57–0.7.60 and wiped
since (`mc_subpel.py`, `mc_put8tap.py`, `emu_edge.py`). Each transcribed dav1d alone, which was never the right
oracle (CLAUDE.md: spec-first, multi-source). Each replacement in `scripts/refs/` transcribes the spec AND dav1d
and asserts them equal:
- **`mc_subpel_ref.py`** derives drishti's table from the spec's `Subpel_Filters`, which `bilinear_mc_ref.py`
  machine-generates from the spec markdown. It asserts every tap is even (so halving is exact), halves the taps,
  drops phase 0 and permutes the sets, then reproduces all 90 position-weighted checksums. `--dav1d PATH` also
  parses dav1d's own `dav1d_mc_subpel_filters` (`src/tables.c`, set by designator) and checks it entry for entry:
  equal.
- **`mc_put8tap_ref.py`** runs the spec's two-pass convolve (128-sum taps, both passes always,
  `InterRound0` / `InterRound1`, `Clip1`) and dav1d's `put_8tap_c` branch for branch (copy / H / V / H+V,
  `intermediate_bits`, the H-only rounding constant, the `w <= 4` set). They are equal on 6,108 blocks: every
  phase pair x filter-type pair at 8x8 and 4x4, plus a seeded sweep of sizes at 8 / 10 / 12 bit.
- **`emu_edge_ref.py`** compares the spec's per-sample `ref[Clip3(0, lastY, y)][Clip3(0, lastX, x)]` with
  dav1d's `emu_edge_c` (copy, extend, replicate; extensions clipped to `bw - 1` / `bh - 1`). They are equal on
  186,624 fetches: every plane and block of 1..6 samples a side, at every position from fully outside on one side
  to fully outside on the other.
- `mc_driver_ref.py`'s 17 driver known answers were already re-derived by `bilinear_mc_ref.py` (0.7.108), which
  asserts them before printing anything. The four suites now cite the committed ports.

**What the restoration found: dav1d's H-only rounding constant was untested.** Mutating `put_8tap`'s
`intermediate_rnd` from 34 to 32 left `tests/av1_mc_kernel.tcyr` green.
- The constant is right: the port proves dav1d's `(s + 34) >> 6` equal to the spec's two roundings.
- A wrong constant shows only at a sum whose residue mod 64 is next to `64 - rnd`. The test plane's rows are
  linear, so each block's sums share a single residue, and no case reached one that mattered.
- Three cases now pin it:
  - REGULAR mx6 at 8 bit, residue 30, with out[0] derived by hand (217, and 216 under 32);
  - REGULAR mx15 at 8 bit;
  - SHARP mx15 at 12 bit, where the constant is 40 (`intermediate_bits` 2).

  The last two use a new nonlinear plane whose sums include both critical residues (29 and 30 at 8 bit, 23 and 24
  at 12 bit). The port checks they catch every one of the 63 wrong constants.
- Six mutants of the constant are red: 32, ±1 at either depth, a `7 - ib` slip, a dropped 12-bit `ib`, and a
  shifted rounding.

**Verified.**
- **Cyrius mutants**, each in an isolated tree copy: 14 red, plus a green control comment edit.
  - the H+V mid-buffer rounding;
  - the `w <= 4` set test;
  - `emu_edge`'s right extension, top clamp and left fill;
  - a sub-pel row's taps changed with the row sum kept, and two taps swapped;
  - the H-only shift;
  - the six rounding mutants above.
- **Port canaries**, each red for the right reason:
  - the set permutation;
  - a kept phase 0;
  - dav1d's designators swapped;
  - a known answer flipped;
  - the spec's vertical rounding;
  - the `w <= 4` selection;
  - dav1d's right extension;
  - the spec clamp's bounds.

  One canary stayed green: rounding the halving up. Every spec tap is even, so the mutation is equivalent; the
  port now says so.
- **A harness catch.** One canary's "red" was a file-not-found (a relative `--dav1d` path), not the assertion. It
  was rerun with the reason checked; ports read with `python3 -I`.
- **Gates:** 44 suites, 31,855 suite + 7,416 fuzz assertions; `make conformance` 3971 / 0 / 0 / 0, unchanged. The
  only `src/` edit is a comment.

**Also fixed:** the MC kernel citations named spec 7.11.3.2, the rounding-variables process. The block inter
prediction process is 7.11.3.4. The fix touches `docs/sources.md`, the two suites' group names and
`src/av1_mc.cyr`'s `emu_edge` comment. **Still dead:** the motion-vector ports (`mv_ref.py`, `mvscan_ref.py`,
`mvdriver_ref.py`) and the superres ones (`resize_ref.py`, `upscale_geom.py`, `sr_ref.py`); roadmapped.

### Added — 0.8.5 bite 10: corpus-guided fuzzing of the streaming decoder

**The streaming decoder is now fuzzed from real streams, by oracles that can see what an output check cannot.**
`tests/av1_decode.fcyr` (0.7.118) mutates one synthetic seed: a 128x64 mono still picture with one tile and no
inter frame. **`tests/av1_corpus.fcyr`** starts from 18 committed reproducers, real libaom / rav1e / SVT-AV1
streams that between them reach every motion mode, superres, film grain, palette, intra block copy, scalable
layers, large-scale tile files (their tile lists decoded against the anchors, as `make conformance` does),
quantizer matrices, segmentation, 10/12 bit and every chroma format. Each mutant is fed through
`av1_decoder_decode` one temporal unit at a time.
- **Mutations** (1–3 per mutant):
  - a bit flip;
  - a byte set to an interesting value, weighted toward the STRUCTURAL bytes: OBU headers, leb128 sizes, and the
    first payload bytes, where the frame header's fields are;
  - an OBU type rewrite;
  - a temporal unit truncated, dropped, duplicated or swapped;
  - a unit SPLICED in from another stream (a frame against another stream's sequence header and references);
  - inserted random bytes.
- **Guidance.** A mutant whose outcome signature is new joins the pool later mutants are bred from. The signature
  is which unit first failed, with which code, how many frames it showed, and how deep it got (the log2 of its
  allocation count). Of 160 mutants about 80 outcomes are distinct: 17 decode every unit, 60 are refused at the
  first, and the rest fail mid-stream after showing 425 frames between them. The search reaches inter frames, not
  just headers.
- **Oracles:**
  - **It comes back.** No crash, and no hang: a 60 s `alarm` turns one into a kill.
  - **FENCED input.** Each unit is copied into its own mapping against a `PROT_NONE` guard page, its last byte
    against a trailing guard in one run and its first byte after a leading guard in the other. A read outside the
    input faults, which no output check could see; there is no address sanitizer in Cyrius.
  - **Codes.** Every error is a documented code, and STICKY: the next call reports it again.
  - **Frames.** Every shown frame is sane (dimensions within the frame size limit, 1 or 3 planes, depth 8/10/12),
    and every sample of it is read into a digest.
  - **The same outcome twice.** Each mutant runs once with the decoder's memory poisoned at every frame start and
    once without, and the codes and digests must agree. The poisoning now also fills RELEASED POOL FRAMES with
    0xA5, not just the arena (`dr_frame_pool_poison_free`, also on in `make conformance`). Any use of reclaimed
    memory reachable only through a malformed stream therefore shows.
  - **Reset.** One decoder is reset between runs. Every clean seed decodes every unit first, and a clean seed
    re-decoded every 32 mutants must reproduce the digest a fresh decoder gave it.
- **`make fuzz` runs a short fixed campaign (160 mutants, ~15 s).** `scripts/fuzz-campaign.sh WORKERS ITERATIONS
  [SEED]` runs long ones in parallel, saving every mutant before it is decoded so the input that kills a worker,
  or trips an oracle, is on disk (`build/fuzz/found-<seed>.ivf`).

**Two new decoder APIs**, which a fuzzer needs and any consumer of untrusted streams wants:
- **`av1_decoder_set_frame_size_limit(dec, max_pixels)`**, dav1d's `frame_size_limit`: a frame over the limit is
  refused with `DR_ERR_OVERSIZE` at its header, before anything is allocated for it.
- **`av1_decoder_reset(dec)`**: back to a new decoder (no sequence header, empty slots, no sticky error, no anchors),
  keeping its memory and its settings. A seek, or many independent streams, reuses one decoder instead of building
  (and never freeing) one each time.

**What it found: one hole, in the frame size limit itself.** A large-scale tile list's OUTPUT frame is sized by the
tile list's own header (`output_frame_width_in_tiles_minus_1` / `_height_`, up to 256 x 256 tiles), not by any
frame header, so it escaped the limit. The third campaign was the first to drive the large-scale tile seeds through
their anchors, and seven of its fourteen workers saved mutants that made the decoder allocate outputs from
512x1088 to 512x8256 and 9216x512, past the fuzzer's 2^19-sample limit. A hostile file could have asked for
16384x16384 (~800 MB). Now `av1_decoder_over_limit_wh` is checked before the output is allocated, and
`tests/av1_lst.tcyr` pins it on the committed reproducer: a limit one sample under its 512x512 output decodes the
anchors and refuses the tile list with `DR_ERR_OVERSIZE`; exactly 512x512 decodes.

**Nothing else, over 147,000 mutants in four campaigns of 14 workers:**
- 21,000 before the fences;
- 42,000 with the trailing fence;
- 42,000 with both fences and the large-scale tile protocol (the seven findings);
- the same 42,000 again on the fixed decoder, all clean: 125,443 frames shown, 4,916 mutants decoding every unit.

No crash, hang, read outside the input, undocumented code, non-sticky error, insane frame, or poisoned / plain
difference.

**The oracles were checked against planted bugs**, each in an isolated copy of the tree:
- **Red:** a sequence header left in the arena (a use-after-reset, which crashed); errors made non-sticky (the
  fuzzer also hit a SIGFPE as the decoder carried on from a half-updated state, so the sticky error is load-bearing
  for safety); an undocumented error code; a reset that keeps the sticky error; one-byte over- and under-reads in
  the OBU iterator (SIGSEGV on the fences).
- **The OBU iterator's size bound deleted stayed GREEN at first.** It read past the input into mapped heap, no crash
  and the same garbage in both runs. The fences were built for it; with them it dies with SIGSEGV. (Recorded in
  `docs/guides/verification.md`.)
- **Two plants are equivalent, as expected:** the FRAME OBU's truncation check (the frame decoder refuses the
  negative size anyway) and a reset that leaves the DPB (every seed opens with a keyframe that refreshes every
  slot).

**Tests** (+28): the two APIs (`tests/av1_decode.tcyr`: a limit one sample short refuses the 64x64 keyframe, exactly
64x64 decodes the same pictures as no limit, a negative limit is refused; a reset clears a sticky error, the
sequence header and the count, a reset mid-stream leaves nothing behind, and a reset-and-decode loop takes no new
memory), the limit on a tile list's output (`tests/av1_lst.tcyr`), and the pool poisoning (`tests/frame.tcyr`).
Mutation testing on those: **6 of 6** red (the fix reverted, the limit off by one, the frame-header check removed,
a reset that keeps the sequence header or the count, poisoning that skips free frames).

`make conformance` is **3971 matched / 0 known-gap / 0 regressed / 0 skipped** — now also with released pool frames
poisoned at every frame start.

**Gates:** 44 suites, **31,846** assertions, **7,416** fuzz (now three harnesses); bench, `vet`, `lint`, `fmt-check`,
`version-check` and `distlib --check` all green.

### Changed — 0.8.5 bite 9: the warp LS_MAT accumulator clamp, settled — none exists, and none is needed

**There is no accumulator clamp to model, and no stream can need one.** `src/av1_mv.cyr` carried "the
libaom LS_MAT_MIN / MAX accumulator clamp (existence + bounds unverified)" as unmodelled. The three sources settle
the first half:
- **The spec** (7.11.3.8) bounds nothing.
- **libaom** (`find_affine_int`) keeps the seven least-squares sums in `int32_t` and checks them against
  `[LS_MAT_MIN, LS_MAT_MAX] = [-2^22, 2^22 - 1]` only in `assert`s marked "Just for debugging". A release build
  compiles those out: the `ref/` Release `aomdec` holds none of their expressions, and an assert-enabled build holds
  all seven.
- **dav1d** (`dav1d_find_affine_int`) keeps them in `int` and checks nothing.

drishti sums in 64 bits, so the real question was whether a stream could push a sum past int32, where 32-bit
decoders hit undefined behaviour and could part from it. It cannot.

**The proof, `scripts/refs/warp_ls_bounds_ref.py`:**
- **Geometry.** A sample's source offset is the centre of a neighbour block the 7.10.4 scan visits, measured from
  the block's centre in 1/8 sample. Enumerated over every warp-eligible block size, neighbour size and aligned,
  non-overlapping position (above row, left column, top-left, and top-right for blocks up to 64), it is always a
  multiple of 8 with `|sx|, |sy| <= 1024`: a 128x128 block's top-left neighbour.
- **Terms.** The stream chooses only the motion vectors, and the estimation's own filter keeps `|sx - dx| < 256`.
  With at most 8 samples (`LEAST_SQUARES_SAMPLES_MAX`), every sum lies in `[-2621400, 2637880]`, 63% of the asserted
  range, so 32-bit libaom and dav1d never overflow and drishti's 64-bit sums equal theirs exactly. Each extreme is
  derived by hand in the port and asserted, and two canaries show the asserts fire.
- **Determinant.** Each sample adds `8 * odd` to `A[0][0]` and `A[1][1]` and `4 * odd` to `A[0][1]`, so det is 0 or
  48 mod 64. A non-zero `|det|` is therefore at least 16, which gives `divShift = FloorLog2 + 14 - 16 >= 2`. The
  spec's `divShift < 0` branch is unreachable in every decoder, which matters because libaom holds that factor in an
  `int16_t` whose `<<=` would wrap there. The solve's products stay under 2^44, and times the divisor under 2^58.

**Empirically:** the libaom in `ref/`, rebuilt without `NDEBUG` and instrumented to print the sums (`AOMLS` in
`find_affine_int`), decoded every stream in the corpus: all 242 published vectors, the 218-stream generated corpus
and the 31 committed reproducers. **365 streams, 44,206 estimations, 0 assert aborts.** The largest sum was
709,332 (27% of the proven bound), the smallest non-zero determinant 1,968, and no determinant missed the
multiple of 16. (The two large-scale tile files exit 1 in plain `aomdec`, which cannot supply their anchors, after
88 estimations.)

**Code:**
- The accumulation loop is factored out of `av1_warp_estimation` into `av1_warp_ls_accumulate`, writing the seven sums
  into the warp-divisor scratch (now 9 words), so a test can pin the sums themselves. The bounds argument sits there
  in full.
- The `divShift < 0` branch keeps its spec-literal form, with a comment proving it unreachable.
- The stale "NOT modelled" header is gone. The other half of that line was stale too: shear realizability
  (`setup_shear`, 7.11.3.6) already gates the local warp path (`av1_intertile.cyr`).
- `docs/sources.md` gains a warp-estimation entry citing all three sources.

**`tests/av1_mv.tcyr`** (+84, `test_warp_ls_bounds`; known answers from the port):
- the sums at the positive extreme and at the most negative `Bx[1]` (eight samples each), each checked against
  libaom's asserted range;
- three mixed seeded sets, some of whose samples fail the filter;
- the filter's edge on each axis (an offset of 255 kept, 256 dropped);
- the smallest non-zero det (48, one centred sample);
- a 2000-set sweep: every det is 0 or 48 mod 64, and every sum stays in bounds.

Mutation testing: **7 of 7** go red: each filter edge as `<=` (one axis, then both), the filter dropped, `Bx[0]` /
`Bx[1]` swapped, a sum read from the wrong slot, the last sample skipped, `A[0][1]` with the `+8` constant. The
first `<=` mutant survived until the edge cases went in. Deleting the `divShift < 0` branch survives, as the proof
says it must: an equivalent mutant, kept for the spec's sake.

`make conformance` is **3971 matched / 0 known-gap / 0 regressed / 0 skipped** (unchanged: a refactor).

**Gates:** 44 suites, **31,818** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green.

### Added — 0.8.5 bite 8: the memory bound — a streaming decoder settles at a fixed footprint

**A long stream no longer ends in a real out-of-memory.** drishti's allocator (the stdlib bump allocator) never
frees. Bite 7 measured each decoded frame allocating ~35–60 bytes per pixel that nothing ever reclaimed: ~5.7 MB
for a 352x288 frame, which extrapolates to ~100 MB for a 1080p one. Now `av1_decoder_*` owns its memory. Every
committed reproducer fed four times through one decoder takes **no bytes at all** from the global allocator after
its second pass, and decodes bit-exact on every pass. The decision and its alternatives are
[ADR 0002](docs/adr/0002-decoder-memory-frame-arena-and-pool.md); the invariant contributors must keep is
[architecture note 001](docs/architecture/001-allocation-lifetimes.md).
- **The frame arena.** `dr_alloc` (bite 7's single funnel) is scoped to the decoder's `DrArena`
  (`src/drishti.cyr`) while `av1_decoder_decode` runs. The arena is a chain of chunks. `dr_arena_reset` rewinds it
  and keeps the chain, at every frame start (a frame header, a tile list) and at the start of a call with nothing
  pending, so a stream settles at its high-water mark. Arena allocations are zeroed (see below).
- **The frame pool.** While a pool is active, `dr_frame_new` takes from the decoder's `DrFramePool`
  (`src/frame.cyr`). At each frame start `av1_decoder_frame_start` sweeps it and roots what the decoder still
  holds: the eight reference slots, the last decoded and last shown frames, the anchors and the grain output. A
  free frame whose plane buffers are large enough (best fit) is laid out again and zeroed. A stream typically
  settles at 3–13 pooled frames.
- **What outlives a frame is kept.** `dr_alloc_keep` covers the 64 lazily-built tables and persistent scratch, and
  `dr_persist_begin` / `dr_persist_end` cover the grain context, the warp-model scratch and the decoder itself.
  **Reference slots now own COPIES of what they save:** motion field, CDF bundle, segmentation map, film-grain
  parameters. They used to hold pointers to the frame decoder's buffers, one aliased into every refreshed slot and
  never freed. The setters (`av1_ref_set_saved_*`) copy into a per-slot buffer grown on demand and return
  `DR_ERR_OOM` when it cannot be made; the reference update propagates it. The sequence header and the camera frame
  header are copied into decoder-owned buffers. The OBU iterator is the decoder's own, reused by every call.
- **API change: the returned frame is valid until the next `av1_decoder_decode` call** on the same decoder.
  Consume it (or copy it) before then; `av1_decoder_decode`'s docstring says so. `av1_decoder_arena_bytes` and
  `av1_decoder_pool_frames` report the footprint. The one-shot entry points (`av1_decode_frame`,
  `av1_decode_obus`) and the encode lanes are unscoped, and unchanged.
- **Cost: none measurable.** The stdlib `memset` / `memcpy` are byte loops, and zeroing a frame's megabytes with
  them cost up to +65%. New word-wise `dr_fill` / `dr_copy` do the arena's zeroing, the pool's plane clearing and
  the slots' copies. With them a decode times the same as before the bite, and the frame-plane clearing that
  always existed got faster.

**Found on the way:**
- **Arena zeroing is LOAD-BEARING.** Without it the decode fails at once: some code reads freshly allocated memory
  before writing it. `alloc` is documented not to zero, but every allocation was fresh mmap memory, so that reliance
  never showed. The arena keeps that guarantee; finding the readers is not this bite's work.
- **The decoder read each OBU's header record after the frame start could reclaim it.** The `tid` / `sid` passed to
  the frame-header parse now come from locals read first. Only the decoder-model `buffer_removal_time` path consumes
  them, which no committed stream exercises, so this one is by construction (an equivalent mutant in the corpus).

**The gate.** `programs/conformance.cyr` now POISONS the arena at every reset (0xA5). A pointer into reclaimed
memory reads garbage, and every md5 in `make conformance` checks for it. A new `.loops` sidecar feeds the stream K
times through one decoder and prints each pass's global bytes, arena and pool size. The new **memory-bound
section** runs every committed reproducer for four passes: every unit of every pass must match its reference md5
(op 0 for the scalable ones; camera units empty), and passes 3–4 must take 0 bytes. 31 of 31 pass. The OOM
section's site tagger now also tags `dr_alloc_keep`: 162 of 207 sites reached, every failure still `DR_ERR_OOM`.

**Tests** (+129):
- `tests/drishti.tcyr`: the arena (bump, 8-alignment, oversize chunks, zeroing, reset reuse, a settled capacity,
  poison) and the scope (routing, `dr_alloc_keep`, persist brackets, injection on both).
- `tests/frame.tcyr`: the pool (reuse after a sweep, zeroed reuse, held frames never handed out, smaller requests
  in larger frames with their own strides, plane counts never shared, best fit over first fit, no pool = as before),
  and a pooled take under OOM.
- `tests/av1_frame.tcyr`: slot copies (a changed source changes nothing saved, self-save, shrink reuses, growth,
  each kind, OOM). The aliasing tests became content tests.
- `tests/av1_dpb.tcyr`: the frame-start roots, each set up alone beside a free frame.
- `tests/av1_decode.tcyr`: `inter-6frame`, `srmin-16x16`, `fg-lag-96x64` and `svc-l2t3-128x96`, five passes through
  one poisoned decoder. Each pass must show an UNBOUNDED decoder's pictures (no arena, no pool: the old model), and
  passes 3–5 must take nothing.

Mutation testing ran each mutation in an isolated copy, witnessed by a memory gate over seven streams or by a suite:
- **24 go red.** The arena never rewinding; the sweep freeing nothing; no pool; each of the five roots; slots
  aliasing instead of copying; a slot buffer in the arena; the sequence or camera header not copied; two lazy tables
  in the arena; the grain context not kept; an iterator per call; poisoning off; keep served from the arena; pool
  capacity ignored; best fit made first fit.
- **The first round found two blind witnesses.** The unit test compared each pass only with pass 1, so dropping the
  DPB roots, which corrupts pass 1 too, stayed green. It now compares with the unbounded decoder. The streams also
  cannot witness the SHOWN, LAST and grain roots alone (each such frame is also a reference, or fits nothing else);
  the white-box roots test does.
- **Three are equivalent, and documented:** the two post-reset OBU-record reads, and the slot self-save fast path
  (a self-copy reads the same).

`make conformance` is **3971 matched / 0 known-gap / 0 regressed / 0 skipped** (was 3940: the 31 memory-bound
cases), every case run against a poisoned arena.

**Gates:** 44 suites, **31,734** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green.

### Added — 0.8.5 bite 7: OOM fault injection — every allocation can fail, and every failure stops the decode with DR_ERR_OOM

**Any allocation in drishti can now be made to fail, and every failure the decode lane can reach is reported as
`DR_ERR_OOM`.** Before, there were ~140 `DR_ERR_OOM` branches and none was witnessed, because the stdlib allocator
never fails under test. Injection found that many allocations had no branch at all. It also found that OOM produced
silent mis-decodes, not just crashes.
- **The injectable allocator.** All 225 `alloc` calls in `src/` now go through `dr_alloc` (`src/drishti.cyr`).
  `dr_alloc_fail_at(k)` makes the k-th call from then on return 0, once; `dr_alloc_count()` counts the calls. With
  injection off it is the stdlib `alloc`, and every suite and stream is unchanged.
- **`dr_alloc_sweep(fp, arg, out_n)`.** This is the shared witness. It runs an operation once to build any lazy
  state, once more to count its N allocations, then N more times with the k-th failing. Every failing run must
  return `DR_ERR_OOM`, and a final fault-free run must succeed again. A crash, another code (a mislabelled OOM), or
  a success (a swallowed failure) is caught at its k.
- **The gate.** `programs/conformance.cyr` reads `build/conformance-input.oom` (k) before it builds anything, so the
  IVF reader and decoder constructors are covered too. It prints each unit's allocation count. New
  `scripts/oom-sweep.sh` builds a site-tagged copy of the harness, in which `dr_alloc(` becomes
  `dr_alloc_at(site, `, and traces a fault-free decode. It then fails each allocation SITE at its first and last
  occurrence and three spaced between, every occurrence when there are 5 or fewer. Each run is judged OOM, CRASH,
  CORRUPT (a decoded unit differs from the fault-free decode), ERR (another code) or TOLERATED.
- **The new `make conformance` section** runs over ten committed reproducers. Each fault-free baseline must first
  match its committed reference md5s. `srmin-16x16` fails every k. The section reaches **157 of the 199 allocation
  sites**, every one the decode lane reaches; the other 42 are on the encode lane or in the other codec families,
  which their suites sweep. It takes ~45 s and needs python3 (without it the section is skipped, never passed).

**What injection found, all fixed:**
- **Crashes in lazily-built tables.** ~45 getters cache a table built on first use and are read unchecked
  (`load64(av1_x_tables() + ...)`). A failed build dereferenced a null pointer wherever it was first touched.
  `av1_tables_init` (`src/av1_intertile.cyr`) now builds every lazy table and persistent scratch, and
  `av1_tile_new` refuses a tile without them. Two getters, `av1_mvbit_vals` and `av1_compmode_ctxmap`, also wrote
  their table without checking it.
- **Unchecked per-call scratch.** Its allocation was never checked: CDEF's direction and filter buffers (per 8x8
  block); deblocking's F, masks and limits (per SAMPLE edge position); loop restoration's Wiener intermediate, box
  A/B, flt0/flt1 and coefficient sets (per 4x4 block); the partition's synthesized CDF; the segment-id context;
  palette's colour cache, used/rest/delta lists, colour-context scores (per map SAMPLE), ColorOrder and geometry.
  Each now lives in one persistent scratch built by `av1_tables_init` (the 0.7.60 rule). Reuse is exact, since no
  two users of a slot nest. Each stage checks its scratch once at entry: CDEF, deblock and LR now return
  `DR_ERR_OOM`, which `av1_apply_loop_filters` reports; deblock and LR were ignored before. A fault-free decode
  makes ~3x fewer allocations: `svc-l2t3-128x96` 90,423 -> 26,231, `ibc-352x288` 66,529 -> 17,456.
- **SILENT MIS-DECODES on OOM:**
  - **The quantizer-matrix table.** It was built one byte LOW when `Qm_Offset`'s own lazy allocation failed inside
    its build: the first store landed at `t - 1`, outside the allocation, and the corrupt table was cached. The
    offsets are now built first.
  - **The same QM build, run at frame-header time** (before any tile), read the unbuilt transform tables (a crash).
    The frame driver now calls `av1_tables_init` there.
  - **The palette context.** It was built lazily, and a failed build read as "no palette grids", so every palette
    block decoded without its palette. It is now built with the grids (`av1_tile_grids_new` /
    `av1_tile_share_grids`).
  - **The tile's segmentation context,** likewise. The inter lanes now check `av1_tile_segctx_oom`.
  - **The motion-field save.** It was SKIPPED on OOM, leaving a later frame to project the slot's stale field.
  - **The motion-field estimation's OOM** was "non-fatal", from before the temporal scan read the field. Since then
    it silently dropped every temporal candidate. Both now fail the frame.
- **Dropped or mislabelled errors:**
  - the header parser dropped `av1_set_frame_refs`'s OOM;
  - an intra-block-copy frame's DPB allocation failing was labelled `DR_ERR_UNSUPPORTED`;
  - `av1_pal_store`'s OOM was dropped on all four lanes;
  - on the encode lane, the partition walk dropped `av1_encode_block`'s result, including its `DR_ERR_BOUNDS`
    refusals of an unrepresentable plan (now latched with the new `av1_sym_enc_fail`);
  - `av1_sym_enc_finish`'s output allocation failing left `av1_sym_enc_err` at `DR_OK`;
  - the encode walk's cursors were unchecked.
- **The harness** dropped `av1_decoder_set_anchor`'s result, so a large-scale tile file decoded its tile lists with
  no anchors. That is now a failed unit.

**Also found (not fixed, now on the roadmap): the decoder's memory is never reclaimed.** Measured with
`alloc_used()`, every decoded frame allocates ~35–60 bytes per pixel from the bump arena: frames, grids, CDF bundles
and per-block records. Nothing is ever freed, so ~5.7 MB goes into each 352x288 frame and ~100 MB would go into each
1080p one. A long stream ends in a real `DR_ERR_OOM`, which this bite now at least reports cleanly.

**Tests** (+48, a `dr_alloc_sweep` case in each allocating module's own suite):
- `tests/drishti.tcyr`: the injection semantics (count, single shot, off), and three canaries the sweep must catch:
  a swallowed failure, a mislabelled OOM, and state a failed run leaves behind.
- `tests/frame.tcyr`, `bits.tcyr`, `ivf.tcyr`, `h264.tcyr`, `h265.tcyr`, `vpx.tcyr`: every allocation of each
  module's constructors, parsers, writers and buffer growth.
- `tests/av1_tile.tcyr`, `av1_intertile.tcyr`, `av1_coeffs.tcyr`: an intra tile, an 8-tap inter tile and a dense
  8x8 block, each encoded and decoded back inside the swept operation (both CDF modes where they apply).
- `tests/av1_decode.tcyr`: the streaming decoder over `srmin-16x16` and `inter-6frame` in-process. Every fault-free
  run must reproduce the first one's picture digest, so persistent state a failed run damaged shows as a picture.
  Also a palette keyframe through `av1_decode_frame`, for the INTRA lane's palette path (no committed reproducer
  has an intra-lane palette block: an intra block copy frame decodes on the inter lane).

Mutation testing ran each mutation in an isolated copy of the tree:
- **44 of 44** modules go red with one OOM branch deleted, in every module that allocates. Each is witnessed by a
  stream traced to reach that check, or by the module's suite.
- **13 of 13** of this bite's fixes go red when reverted:
  - the `av1_sym_enc_finish` latch, the segmentation-context check and the encode walk's latch;
  - the QM table building `Qm_Offset` first, and building the transform tables first (the latter with the frame
    path's direct `av1_qm_table` call restored);
  - the motion-field save and estimation, the eager palette context, and `av1_tables_init` in `av1_tile_new`;
  - the palette store on both intra lanes, the loop filters' result, and `dr_alloc_sweep`'s final fault-free run.
- **Two stay green, as expected.** The CDEF scratch's `av1_tables_init` term is backstopped by the stage-entry
  check; two controls show such pairs hold only as pairs. `av1_set_frame_refs`'s propagation is reached by NOTHING:
  no reproducer or suite uses `frame_refs_short_signaling`, so that fix rests on inspection.
- **Two witnesses first stayed green for a plain reason:** `srmin-16x16` and `inter-6frame` never run the deblocker
  (loop-filter level 0). The deblock pair is witnessed on `jnt-ctx-96x64`, which does.

There is no reference port: OOM handling has no spec text. The oracle is the fault-free decode (itself gated against
the committed reference md5s) plus the rule that an allocation failure is `DR_ERR_OOM`.

`make conformance` is **3940 matched / 0 known-gap / 0 regressed / 0 skipped** (was 3930: the ten oom cases).

**Gates:** 44 suites, **31,605** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green.

### Added — 0.8.5 bite 6: the reconstruct guard — every block-level frame writer bounds its footprint; intra-lane errors reach the tile

**A block write outside the frame's memory is now refused, not performed.** 7.12.3's reconstruct step writes the
whole transform block through `dr_frame_set`, which by design checks nothing ("callers stay inside the allocated
plane"). So do intra (7.11.2), CfL (7.11.5) and palette (7.11.4) prediction just before it. Motion compensation
already bounded its writes; these four ran on trust. That trust broke once already: 0.8.3's undersized allocation let
a 128x128 intra block write up to 16 rows past a plane, a heap overflow.
- **The guard.** `dr_frame_block_inside` (`src/frame.cyr`) is 1 when a `w x h` block lies inside the memory the plane
  OWNS: x in `[0, alloc_w + border - w]`, y likewise. It is formed by subtraction, so a hostile origin near i64-max
  cannot wrap past it. The bound is allocation plus border, because that is what each plane is given and what
  `dr_frame_set` documents as valid; the 0.7.128 CfL overhang tests write into the border on purpose.
  `av1_reconstruct_qm`, `av1_intra_predict_gen` (frame writes only), `av1_predict_chroma_from_luma` and
  `av1_pal_predict` check it before any write and return `DR_ERR_BOUNDS`. Motion compensation keeps its stricter
  bound (the allocation alone).
- **Errors now reach the tile.** On the intra lane, `av1_residual` DROPPED `av1_transform_block`'s result, and the
  intra `decode_block` dropped `av1_residual`'s. A refused write, or an OOM in a block's prediction, vanished and the
  tile reported success. `av1_residual` now returns the first error. `decode_block` latches it into the symbol
  decoder's sticky error (`av1_sym_dec_fail`), so the tile ends with it. The palette, CfL and reconstruct results,
  discarded by their caller, are checked too.
- **It found an out-of-bounds write in the test suite.** `tests/av1_intra.tcyr`'s `dir_flat` predicted a 16x16
  block (its comment said 4x4) at (8, 8) of a 16x16 frame with NO border, writing 8 rows past the plane's buffer on
  every call. The assertions all looked inside the frame. The frame is now 32x32, and the prediction is unchanged
  because the reference reads are still clamped by `mi_cols`.

**Tests** (+26):
- `tests/frame.tcyr`: the predicate at the exact edges of plane memory (luma with border, chroma's smaller
  allocation, no border), a negative origin, `x = 2^62`, `w = 0`, and a missing plane. Each of the four writers,
  given an 8x8 block crossing out of a 16-wide border-0 plane, returns `DR_ERR_BOUNDS` and leaves an in-frame
  sentinel untouched, proving the check runs before any write.
- `tests/av1_residual.tcyr`: a SKIPPED palette block in a frame too small for its tile returns `DR_ERR_BOUNDS` from
  `av1_residual`. A skipped block never reconstructs, so only the palette result can carry it.
- `tests/av1_tile.tcyr`: a real encoded keyframe tile decoded into a 16x16 frame under its 128x64 MI grid ends with
  `DR_ERR_BOUNDS`. It used to report `DR_OK` with the writes silently skipped.

Mutation testing: **12 of 12** go red, covering each predicate clause, each writer's guard, and the three propagation
links (`transform_block` -> `av1_residual`, the palette result, `decode_block`'s latch). Two links are equivalent for
a refused write and are kept for their OOM. Dropping the CfL or reconstruct result survives, because the
same-footprint prediction before each refuses first. But reconstruct and CfL can also return `DR_ERR_OOM`, which
nothing pre-empts; the OOM fault injection still to come in 0.8.5 can witness them. Every real stream in
`make conformance` passes the guard on every block.

`make conformance` is **3930 matched / 0 known-gap / 0 regressed / 0 skipped** (unchanged).

**Gates:** 44 suites, **31,557** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green.

### Added — 0.8.5 bite 5: the symbol-range bound — 8.2.6's precondition enforced on every symbol, both lanes

**The symbol coder now refuses a CDF it cannot safely search.** 8.2.6 states its precondition in a note: "N will be
greater than 1 and cdf[ N-1 ] will be equal to 1 << 15". That terminator is what ends the symbol search at N-1 at
the latest: there `f = 0` and `cur = 0`. With every entry in `[0, 1 << 15]`, it also keeps `SymbolRange` positive,
because the search stops at the first `cur <= SymbolValue < prev`.

Nothing in a bitstream can break it. A wrong `N` at a call site or a CDF overwritten in memory can: 0.7.128's E2d
heap overflow overwrote the CDF blob and surfaced as a silent desync. With Cyrius's logical `>>`, an entry above
`1 << 15` turns `f >> 6` into a huge value, so the search runs past the array or leaves a meaningless range.
- **Decoder.** `av1_sym_cdf_ok` checks `N >= 2` and the terminator on entry to `av1_sym_decode`, and the search
  checks each entry it reads (a value it has already loaded).
- **Encoder.** `av1_sym_encode` checks the same `N` and terminator, plus the two entries it reads.
- **Failure.** A violation is `DR_ERR_BOUNDS`, sticky. A full sweep of every suite, and every stream in
  `make conformance`, satisfies it on every symbol.
- **Cost.** Decode time is unchanged within noise on `sizeup` and `film_grain-50`, and 1–3% on `allintra`.

**`tests/av1_symbol.tcyr`** (+16, now 413) pins each way to break it: a terminator of 40000 (and the error staying
sticky), 32767 (one short), N = 1, N = 0, mid-CDF entries of 40000 and of -1, and the encoder's three refusals. It
also pins the sufficiency case, hand-derived: NON-monotonic entries inside the range still decode. An all-ones
partition with cdf {30000, 10000, 32768} gives cur 2760, then 22724 (a rise), then 0, so symbol 2, `SymbolRange`
22724, renormalised to 45448.

My first version checked only the terminator and claimed that was enough. This test disproved it: an entry of
40000 mid-CDF still ended the search at N-1, but with a meaningless range, which the bit reader refused only by
accident. The per-entry check came from that. The −1 entry is the witness only the per-entry check catches: `cur`
32772 moves the search on to a plausible range of 32772. Mutation testing: **7 of 7** go red. There is no
reference port; the precondition is the spec's own note, and the cases are derived in the test.

`make conformance` is **3930 matched / 0 known-gap / 0 regressed / 0 skipped** (unchanged).

**Gates:** 44 suites, **31,531** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green.

### Fixed — 0.8.5 bite 4: the symbol decoder's exit process in full (8.2.4); the encoder refuses impossible symbols

**A tile whose data runs on past its last symbol is now refused, as the spec requires.** 8.2.4 makes three
conformance requirements at the end of every tile:
- `SymbolMaxBits >= -14`;
- a 1 at `trailingBitPosition = get_position() - Min(15, SymbolMaxBits + 15)`;
- zero padding from there to `paddingEndPosition`.

`av1_sym_dec_exit` used to enforce only the first. The last two are new, and each failure is `AV1_ERR_BAD_FRAME`,
sticky. The padding is checked bit by bit to a byte boundary, then in whole bytes, stopping at the first 1.
`invalid-oss-fuzz-10227` unit 1, a tile ending in ~12.7 KB of non-zero bytes, was the corpus's last KNOWN GAP. drishti
now refuses it, as libaom (`check_trailing_bits_after_symbol_coder`) and dav1d do, and `INVALID_XFAIL_UNITS` is empty.
Every real stream in `make conformance` passes the stricter exit.

**The check found an encoder-lane bug.** A `tests/av1_intertile.tcyr` fixture (the C1 CDF-inheritance witness) gave
`eob` 3 with its coefficients at raster indices 0, 1, 2. But `eob` counts SCAN positions, and `scan[ 2 ]` of a
32x32 DCT is raster 32, a zero.
- The encode lane coded `coeff_base_eob` (level - 1) as **-1**, reading `cdf[-1]`, one word before the CDF.
- It wrote a stream the decoder read differently from symbol 22 on: 63 symbols encoded, 26 decoded. The test
  compared two equally desynced decodes and passed.
- Now `av1_sym_encode` refuses any symbol outside `[0, n)` with `DR_ERR_BOUNDS` (sticky; `finish` yields nothing),
  and the fixture puts its third coefficient at raster 32.

**The reference, `scripts/refs/symbol_exit_ref.py`,** transcribes init_symbol (8.2.2), read_bool (8.2.3),
read_symbol (8.2.6) and the exit (8.2.4). It gives each byte string read through k `read_bool` calls its verdict and
trailing-bit position. Every case is derived BY HAND (families whose reads take exactly one bit each) and ASSERTED,
and a flipped label fails it. My first, unasserted labels for the multi-read cases were all wrong. Also corrected:
`src/av1_symbol.cyr` and `docs/sources.md` had 8.2.3 / 8.2.4 swapped (`exit_symbol` is 8.2.4, `read_bool` 8.2.3).
**`tests/av1_symbol.tcyr`** (+35, now 397) pins:
- the 13 exit cases, each with the reader left at `paddingEndPosition`;
- 200 seeded encoder outputs that decode back and pass the exit, still pass with a zero byte appended, and fail with
  0x01 appended;
- the encoder's symbol bound at -1, n and n - 1.

Mutation testing: **8 of 9** go red (the trailing-bit check, each padding loop, the `Min(15, ...)`, the trailing
position, the padding end, and the encoder bound and its edge). The survivor loosens the `-14` bound to `-15` and
is EQUIVALENT: at `SymbolMaxBits <= -15`, `trailingBitPosition` falls past the buffer and the trailing-bit check
refuses anyway. The code says so.

`make conformance` is **3930 matched / 0 known-gap / 0 regressed / 0 skipped** (was 3929 / 1).

**Gates:** 44 suites, **31,515** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green.

### Fixed — 0.8.5 bite 3: superres at small widths (the Min(16, UpscaledWidth) floor; equal widths are not scaled)

**libaom's own superres encodes below 32 samples wide now decode.** Before, at 24x24 and 30x40 only the keyframe
matched `aomdec`, and at 16x16 every superres frame was REFUSED. The gate never covered those widths; libaom's
invalid-stream corpus found it (bite 2).
- **The width.** 5.9.8 computes `FrameWidth = (UpscaledWidth * 8 + SuperresDenom / 2) / SuperresDenom`. For a
  small frame that drops below 16, e.g. 24 at denominator 16 gives 12. Annex A forbids that ("FrameWidth is greater
  than or equal to 16"), and both reference decoders floor it at `Min(16, UpscaledWidth)`: libaom in
  `calculate_scaled_size_helper`, dav1d in `src/obu.c` (`imax(formula, imin(16, w))`, on the `found_ref` path too).
  `av1_superres_downscaled_width` (`src/av1_frame.cyr`) does the same.
- **When superres scales.** The floor can make `FrameWidth` equal `UpscaledWidth` (any upscaled width up to 16).
  Then `use_superres` is 1 but nothing is scaled: libaom (`av1_superres_scaled`) and dav1d (`width[0] !=
  width[1]`) skip the 7.16 upscale AND scale no loop-restoration unit by the denominator. A literal 7.16 at equal
  widths has `stepX = 1 << 14` and would shift every row a sample right. `av1_fh_superres_scaled` is that width
  test, and both sites use it (the upscale in `av1_frame_dec_finish`, `read_lr`'s flag in
  `av1_lr_params_from_fh`).
- **Conforming streams are unaffected.** On a frame that meets Annex A neither rule changes anything: the formula
  is already >= 16, and with superres it never returns `UpscaledWidth` for widths of 16 or more.

**The reference, `scripts/refs/superres_width_ref.py`,** transcribes libaom's and dav1d's rules separately and
asserts them equal on all 524,288 (UpscaledWidth 1..65536, denominator 9..16) pairs, and asserts that no
conforming width changes. The floored count is derived by hand for denominators 16 (29 widths) and 9 (13); 179 in
all. **`tests/av1_superres.tcyr`** (+33 assertions, now 205) pins:
- the 14-case table and the full sweep;
- `superres_params`' wiring, at 24 and 16 wide, and the scaled / not-scaled distinction;
- `read_lr`'s flag on an equal-width frame. libaom never enables loop restoration there, so no stream can show it.

Mutation testing:
- **Unit:** 7 of 8 go red. The survivor gates the upscale on `use_superres`, which the unit suite cannot see.
- **Gate:** 2 of 3 go red. Removing the floor fails every small-width case, both reproducers and the corpus unit.
  Gating the upscale on `use_superres` fails the four equal-width cases and `srmin-16x16`; that is the mutant the
  unit suite missed. The survivor returns `read_lr`'s flag to `use_superres`, which no stream can show, and the
  unit test kills it.

**`make conformance`** gains a small-width superres section, every frame hard against `aomdec`:
- 24x24, 30x40, 17x9 and 20x18 at denominator 12, and a 10-bit 24x24;
- the equal-width 16x16, 12x12, 8x16 at denominator 9, and a 10-bit 16x16;
- random denominators at 28x28.

`srmin_property` proves the floor bites in each, and equal widths where claimed. dav1d agrees on all but the
equal-width streams, of which **dav1d 1.5.4 decodes nothing** ("Cannot allocate memory", the keyframe included),
although its source applies both rules; aomdec alone is their reference (`vs_judge ... nodav1d`). Two reproducers
are committed: `srmin-24x24` (2.2 KB) and `srmin-16x16` (0.7 KB). The corpus's `invalid-oss-fuzz-10117` unit 1 now
matches and leaves `INVALID_XFAIL_UNITS`.

`make conformance` is **3929 matched / 1 known-gap / 0 regressed / 0 skipped** (was 3832 / 2).

**Gates:** 44 suites, **31,480** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`,
`version-check` and `distlib --check` all green.

### Added — 0.8.5 bite 2: libaom's invalid-stream corpus gated; two decoder defects found and held as known gaps

**libaom's own fuzz and crash corpus runs in `make conformance`: the 23 streams of `test/invalid_file_test.cc`, with
the `.res` file that test reads.** None crashes, hangs or runs away: each `drishti-conformance` run exits by itself
within a 60 s budget. On 21 of the 23, drishti shows exactly what libaom shows on every input unit, the same frame
or nothing.
- **How they are fed.** libaom's test reads these through `IVFVideoSource`, which ignores every IVF header field.
  The real `aomdec` and dav1d applications refuse most of them at the container (fuzzed fourcc, version or header
  size), and so does drishti's IVF reader, which stays as it is. To fuzz the DECODER the way libaom's test does, the
  gate runs each stream from a copy with version 0, header size 32 and fourcc `AV01`.
- **What is compared.** Per unit, drishti must match `aomdec --keep-going` (libaom's test also decodes on past an
  error). A refused unit and a unit that shows no frame count the same: drishti latches its first error where
  libaom recovers, and no unit in the corpus has libaom SHOW a frame after its error. `aomdec` itself is checked
  against libaom's published `.res`: a unit the `.res` says fails must show nothing.
- **Canaries.** A near-zero timeout trips the crash / hang detector on 12 streams. Dropping the header
  normalisation fails 15 on their unit count. Emptying the known-gap list turns both gaps red.

**Found by it, held as KNOWN GAPS (`INVALID_XFAIL_UNITS`) with verified causes, both refused by libaom AND dav1d:**
- **`invalid-oss-fuzz-10227` unit 1, the exit-process padding check (8.2.4).** The tile decodes with ~12.7 KB left
  unread that is not zero padding. The exit process requires the trailing 1 bit and zero padding after it.
  drishti's `av1_sym_dec_exit` enforces only `SymbolMaxBits >= -14` and skips the rest unchecked. libaom
  (`check_trailing_bits_after_symbol_coder`) and dav1d refuse the frame.
- **`invalid-oss-fuzz-10117-mc-buf-use-highbd` unit 1, the superres minimum width.** A 2-wide superres frame:
  drishti takes the spec formula's `FrameWidth` = 1, while libaom and dav1d take `max(formula, Min(16,
  UpscaledWidth))` = 2. Annex A requires `FrameWidth >= 16`, so the clamp changes nothing on a conforming stream.
  **This is not only a fuzz problem.** libaom's own superres encodes below 32 samples wide hit it: at 24x24 and
  30x40 only the keyframe matches, and at 16x16 the superres frames fail to decode. The gate never covered those
  widths.

**Deliberate, documented divergence (`INVALID_DAV1D_REF`):** `invalid-oss-fuzz-10779` ends in an OBU with
`obu_has_size_field = 0`. libaom refuses it ("section 5 obu streams must have obu_size field set"). dav1d, like
drishti, reads it as running to the end of the unit (5.3.1), and drishti's frame equals dav1d's bit for bit, so
dav1d is the reference there. Spec 5.2 requires the size field in the low-overhead format, but "other methods of
packing OBUs ... are also allowed", and drishti accepts a final size-less OBU on purpose.

`make conformance` is **3832 matched / 2 known-gap / 0 regressed / 0 skipped** (was 3748 / 0).

### Added — 0.8.5 bite 1: the FULL published corpus gated, every frame, and no frame more

**Every AV1 vector libaom publishes decodes bit-exact.** That is all 242 in libaom 3.15.3's
`test/test_vectors.cc` (`kAV1TestVectors`), every frame against libaom's own md5s, with **no decoder change**. The
gate used to score 25 of them. The 217 added are:
- the 128 quantizer vectors, `00`..`63` at 8 and 10 bits (9 were gated before);
- all 100 size vectors, every W x H over {16, 18, 32, 34, 64, 66} and over {196, 198, 200, 202, 208, 210, 224,
  226} (3 were gated before);
- `av1-1-b8-16-intra_only-intrabc-extreme-dv`, an intra-only frame with extreme intra block copy vectors.

**The harness, hardened:**
- `PUBLISHED` is generated from libaom's naming. When gated it was checked equal to the list in
  `test_vectors.cc`, and a `PUBLISHED_COUNT` guard (240 `.ivf` + the 2 `.mkv` in `PUBLISHED_MKV`) makes a short
  list a harness failure.
- `check_published` used to score frames 1..N for an N-line `.md5`, so a frame drishti output past the last line
  went unseen. drishti must now output exactly N frames. A canary (one md5 line removed) turns the vector red with
  "drishti output 39 frames, the md5 file lists 38"; the full file stays green. All 240 vectors output exactly
  their md5 count.

The corpus is 7.5 MB, fetched once into `build/vectors` like before.

`make conformance` is **3748 matched / 0 known-gap / 0 regressed / 0 skipped** (was 3314).

### Changed — source comments that still described long-closed limits (comment-only)

Six module comments claimed scope limits the code no longer has. Checking 0.8.4's "any reject left is deliberate"
against the code turned them up. Each was checked against the code and rewritten:
- `src/av1_partition.cyr` and `src/av1_residual.cyr` said the frame gate rejects 128x128 superblocks and the loop
  drives 64x64 only. Both sizes have decoded since 0.7.126.
- `src/av1_partition.cyr` also called itself intra-only, with palette and segmentation deferred and Lossless taken
  from `base_q_idx`. In fact the walk serves both lanes, palette and segmentation run per block, and Lossless is
  `LosslessArray[ segment_id ]`.
- `src/av1_tile.cyr` said single-tile, with delta-q reads, multi-tile and the frame-end CDF save deferred. All three
  work, and the comment now names where each lives.
- `src/av1_txtype.cyr` said `Tx_Type_In_Set_Inter`, the inter chroma tx type and the segment qindex were deferred.
- `src/av1_txsize.cyr` said `read_var_tx_size` was deferred; it is `av1_read_var_tx_size` in `src/av1_intertile.cyr`.
- `src/av1_intertile.cyr` said OBMC "stays out" on the line that admits it.

All three programs are byte-identical before and after. `dist/drishti.cyr` is regenerated (it carries the
comments). Gates: 44 suites, 31,447 assertions, `lint`, `fmt-check`, `vet`, `version-check` and `distlib --check`
green.

## [0.8.4] - 2026-11-15

**Every AV1 coding tool decodes; the rejects left are deliberate.** Five bites, listed below newest first:
- **Scalability:** operating point selection and 5.3.1's `drop_obu`, in both OBU walks. It never rejected: every
  layer was decoded whatever the operating point, which equals libaom only at point 0.
- **Large scale tile:** `OBU_TILE_LIST` decodes against application-supplied anchors (7.3). Tile lists used to be
  skipped without a word.
- **Intra block copy:** `allow_intrabc` frames decode on the inter lane, with `is_mv_valid` enforced.
- **Film grain synthesis** (7.18.3) on the output. Grain streams used to decode GRAIN-FREE without a word.
- **Quantizer matrices** (7.12.3 step 1b), both lanes: the 4 known gaps close.

Two of the five "rejects" the docs listed were never rejects, but silent mis-decodes (film grain, scalability). Each
was found only by running real streams.

`drishti_version()` returns **8004**. Three modules are new (44 in all): `src/av1_qm.cyr`, `src/av1_grain.cyr` and
`src/av1_lst.cyr`.

`make conformance` is **3314 matched / 0 known-gap / 0 regressed / 0 skipped**, up from 1950 matched / 4 known-gap
at 0.8.3. New in it:
- 13 libaom / SVT-AV1 quantizer-matrix cases, plus the 4 former known gaps;
- 27 film grain cases from three encoders, plus both published grain vectors (0 of 10 frames each matched before);
- 14 libaom screen-content intra block copy cases;
- 5 libaom lightfield configurations, every anchor and tile list against `lightfield_tile_list_decoder`;
- 8 libaom SVC configurations at every operating point, in two packings;
- the 3 published `av1-1-b8-22-svc-*` vectors at every operating point (25 published vectors in all);
- 13 committed reproducers that run without libaom: 2 QM, 3 grain, 4 intra block copy, 2 large scale tile, 2 SVC.

**What is still refused (`DR_ERR_UNSUPPORTED`), deliberately:**
- defensive cases: tile groups out of order, a missing saved CDF context, references in another bit depth or
  subsampling (no scaling reconciles them), and mode combinations no legal stream signals;
- a tile list OBU outside large-scale tile mode, since only the application can supply its anchors;
- on the encode lane, plan contents the bitstream writer cannot code (an intra block copy vector, for one).

**Not externally witnessed** (unit tests only; no encoder tried emits them):
- intra block copy's MI-grid read extent and `MV_INTRABC_CONTEXT`;
- large scale tile's re-description of a stale reference slot;
- scalability's never-dropped extension-less OBU, and the single-frame walk's drop;
- from 0.8.3: the full 7.21 reload on a `show_existing` KEY frame.

**Gates:** 44 suites, **31,447** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green; all three programs build.

Next is 0.8.5: the full published `aom-test-data` corpus, every frame, plus fuzzing and fault injection of the decode
path. One vector outside the gate already matches: `av1-1-b8-16-intra_only-intrabc-extreme-dv` (2 of 2 frames).

### Added — 0.8.4 bite 5: scalability — operating point selection and `drop_obu` (5.3.1), in both OBU walks

**Scalability never rejected: the docs were wrong, as they were about film grain.** drishti decoded every OBU of every
layer whatever the operating point, and returned each decode call's last shown frame. At operating point 0, the
default, that equals libaom whenever point 0 holds every layer. Every libaom stream does: the three published
`av1-1-b8-22-svc-*` vectors already matched libaom's md5s on all 8 frames each, with no code change. What was missing:
- **Choosing an operating point.** There was no way to decode, say, the base layer of an L3T3 stream.
- **Dropping.** An OBU outside the operating point was decoded anyway, which is wrong for any point that leaves a
  present layer out.

Now:
- **The rule.** `av1_obu_in_operating_point` (`src/av1_obu.cyr`) is 5.3.1's `drop_obu( )` test, and both OBU walks
  apply it before dispatch. Never dropped: sequence headers, temporal delimiters, anything when `OperatingPointIdc` is
  0, and any OBU without an extension header (libaom's published vectors code their base layer that way). Everything
  else needs both its `temporal_id` bit and its `spatial_id + 8` bit set.
- **The choice.** `av1_seq_choose_operating_point` (`src/av1_seq.cyr`) is 5.5.1's `choose_operating_point( )`: the
  requested point, or 0 when the sequence header has no such point. libaom falls back to 0, and so does dav1d
  (observed: `--oppoint 9` on a 4-point stream decodes point 0 in both).
- **The API.** `av1_decoder_set_operating_point(dec, op)` takes 0..31, else `DR_ERR_BOUNDS`. Like the spec's choice,
  it takes effect at the next sequence header, and the point is re-chosen at every one, so a new coded video sequence
  can change it. `av1_decoder_operating_point` / `_idc` report what was chosen. The single-frame `av1_decode_obus`
  decodes point 0.
- **Output.** Unchanged, and now documented: each `av1_decoder_decode` call returns its last shown frame.
  - Given a whole temporal unit, that is the highest spatial layer in the operating point (7.18.1's note, and
    libaom's default).
  - Given one layer packet per call, it is that layer's frame, as aomdec does per IVF frame. That is how to get every
    layer.
  - A unit whose OBUs are all dropped shows nothing.
- **Probe.** `vector-probe` prints `operating_points_cnt_minus_1`, the `operating_point_idc` list, and each OBU's
  extension flag, `temporal_id` and `spatial_id`.

**The reference, `scripts/refs/oppoint_ref.py`,** transcribes the rule and the choice, and ASSERTS 21 boundary cases
and 6 choice cases; two canaries confirm a mislabelled case fails it. It also runs an exhaustive sweep over every
12-bit `operating_point_idc` × obu_type × extension flag × `temporal_id` × `spatial_id` (4,194,304 OBUs). The sweep's
dropped count, 1,375,808, is derived BY HAND in the port, not taken from its output: 14 droppable types × (32 × 4095 −
Σ T·S). **`tests/av1_oppoint.tcyr`** (59 assertions) pins:
- the cases and the sweep (count and digest);
- the choice and the API bounds;
- every operating point of the committed L2T3 reproducer, by count and size of what shows;
- a new sequence re-choosing;
- the drop in BOTH walks, witnessed by a junk FRAME OBU. In temporal layer 3 (outside point 0x307) it must be
  dropped and the base frame decode; in layer 0 it must make the decode fail. No encoder emits that, so nothing else
  could show the single-frame walk's drop.

Mutation testing: **unit, 15 of 15** go red (each clause of the rule, the choice's bound and fall-back, the latch of
`OperatingPointIdc` and of the chosen point, both walks' drop, the API bound). **Gate, production wiring: 3 of 4** go
red: the streaming drop, the idc of the chosen point, and the output policy (a call returning its FIRST shown frame
gives the base layer of every merged unit). The survivor makes OBUs without an extension header droppable. It is
EQUIVALENT on every real stream: such an OBU reads as `temporal_id = spatial_id = 0`, and every operating point holds
the base layer. The unit sweep kills it.

**`make conformance`** gains a scalability section. Every frame is hard against `aomdec --oppoint`, paired by the
unit it came from, with dav1d `--oppoint` agreeing:
- **Generated:** eight libaom `examples/svc_encoder_rtc` configurations — L1T2, L1T3, L2T1, L3T1, L2T3, L3T3, an odd
  350x198 L2T3, and a 10-bit L2T1. Each is decoded at EVERY operating point its sequence header lists (up to nine), in
  two packings:
  - merged into temporal units by ffmpeg's `av1_frame_merge`, with the payload bytes checked unchanged (dav1d
    `--alllayers 0`);
  - as written, one IVF frame per layer packet (dav1d `--alllayers 1`).
- **Guard:** `svc_property` requires extension headers, the promised layer counts, and at every operating point past
  the first a present layer that it leaves out.
- **Published:** the three `av1-1-b8-22-svc-*` vectors join `PUBLISHED` (point 0 against libaom's md5s), and their
  other operating points are judged too.
- **Reproducers:** two run without libaom, at all six operating points each: `svc-l2t3-128x96` (merged, 11 KB) and
  `svc-l2t3-layers-96x64` (as written, 9 KB).

The harness reads an operating point from `build/conformance-input.op`.

`make conformance` is **3314 matched / 0 known-gap / 0 regressed / 0 skipped** (was 2487).

**Gates:** 44 suites, **31,447** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`,
`version-check` and `distlib --check` all green.

### Added — 0.8.4 bite 4: large scale tile (7.3) — `OBU_TILE_LIST` decodes against application-supplied anchors

**A tile list OBU is no longer skipped without a word.** Both OBU walks used to drop it. Large scale tile (light-field
coding) decodes single tiles of a "camera" frame, each predicted from an `AnchorFrames` entry the APPLICATION supplies
(7.3.1: "provided by external means"), into an output frame of tiles. The spec recommends this support but does not
require it for conformance. drishti now implements it on the streaming decoder:
- **API.** `av1_decoder_set_large_scale_tile(dec, 1)` switches the mode on, and `av1_decoder_set_anchor(dec, idx,
  frame)` fills `AnchorFrames[ 0..127 ]` (borrowed, never modified). In the mode, a `FRAME_HEADER` / `FRAME` OBU is the
  camera frame header: it is parsed and kept, and nothing is decoded or output (libaom's files carry a header-only
  `OBU_FRAME`). Each `OBU_TILE_LIST` returns the output frame, `output_frame_width_in_tiles * TileWidth` by
  `output_frame_height_in_tiles * TileHeight`, with samples outside the decoded tiles 0.
  - `av1_decoder_tile_list_count` / `_tile_w` / `_tile_h` / `_out_w` describe the last list.
  - `av1_decoder_last_decoded` hands back the most recently decoded frame, shown or not, as an anchor source (libaom's
    `AV1_COPY_NEW_FRAME_IMAGE`).
- **Refusals.** Outside the mode a tile list is `DR_ERR_UNSUPPORTED`. The single-frame `av1_decode_obus` refuses one
  the same way.
- **The process (`src/av1_lst.cyr`, new; 44 modules).** `av1_tile_list_parse` reads 5.12. For each entry,
  `av1_decode_tile_list` binds the anchor to `FrameStore[ ref_frame_idx[ 0 ] ]` in a SCRATCH DPB and re-describes that
  slot as the current frame in a SCRATCH copy of the reference metadata. The decoder's own DPB and reference state are
  never touched. A block referencing anything but LAST finds an empty slot and fails, so 7.3.2's `{ LAST_FRAME, NONE }`
  is enforced, not trusted.
  - The tile decodes through `av1_frame_dec_tile`, the per-tile body now split out of `av1_frame_dec_group`, with CDF
    adaptation off and no in-loop filter.
  - It is copied into the output in raster order.
- **The bug the gate found.** A list may name the same tile window twice. The second decode of a window started from
  the first's grid state: the MV grid's "decoded this frame" markers and `CdefIdx` (`-1` is what makes `read_cdef`
  read). The repeat decode failed with `DR_ERR_BOUNDS` (a generated case's third list, whose third entry repeated its
  first). `av1_tile_grids_reset_window` now restores the window
  to fresh state before every entry: 16 luma grids, `CdefIdx`, `SkipModes`, the MV grid, and chroma's loop-filter
  transform sizes over the subsampled window.
- **Refused (`DR_ERR_BAD_HEADER`), all checked before anything is allocated:**
  - in the list: `tile_count_minus_1 > 511`, more tiles than the output frame holds, a truncated entry;
  - for an anchor: an index with no anchor set, or a size or format other than the frame's;
  - for a tile: a row or column outside the frame, or non-uniform tiles;
  - for the camera header: not a shown INTER frame, superres, a frame not exactly `MiCols x MiRows` samples, or film
    grain.
- **Not enforced.** `disable_cdf_update` and `enable_cdef` / `enable_restoration` / `enable_order_hint = 0` are not
  checked: libaom's own lightfield streams break all four, harmlessly. No filter runs and no tile adapts here, whatever
  their values. libaom does the same (`allow_update_cdf = cm->tiles.large_scale ? 0 : 1`).

**The reference, `scripts/refs/lst_ref.py`,** transcribes 5.12's syntax bit by bit with `f(n)`, the 6.11.1 / 7.3.1
limits and the 7.3.1 placement, and ASSERTS every case pinned in the suite; two canaries confirm a mislabelled case
fails it. **`tests/av1_lst.tcyr`** (106 assertions) pins:
- the parse and every limit, including exactly 512 tiles;
- the raster placement, luma and chroma;
- the uniform-tile rule;
- the window reset, inside and around a 4:2:0 window;
- every refusal, and the mode dispatch of both walks;
- the scratch slot: the committed reproducer decoded with the decoder's own slot metadata made stale (a 512x512
  frame's) gives output identical to the clean decode, and leaves that stale metadata as it was. No real stream can
  show this, because the decoder's slot always already holds a same-size anchor.

Mutation testing:
- **Unit:** 20 of 21 mutants go red. The survivor relaxes the 5-byte entry-header bound to 4 and is EQUIVALENT: the
  data check after it rejects a 4-byte remainder anyway, but only after reading one byte past the payload. The code
  comment says so.
- **Gate, production wiring:** 6 of 7 go red: the window reset, CDF adaptation, the anchor slot, the camera-header
  branch, the placement, and the tile index. The survivor drops the scratch slot's `RefFrameWidth`, which a tile
  decode never reads (only `frame_size_with_refs` does, at header parse). The two fields it does read, for the
  7.11.3.3 scale factors (`RefUpscaledWidth`, `RefFrameHeight`), are killed by the stale-slot unit test.

**`make conformance`** gains a large scale tile section, every anchor and every tile list hard against libaom's own
`lightfield_tile_list_decoder` (YUV1D output). libaom's `lightfield_encoder` and `lightfield_bitstream_parsing` build
five configurations: 256x256 to 512x320, 4 to 9 anchors, and four seeded tile lists of 1..64 entries each, taking
tiles from any anchor, any view and any position. Two committed reproducers (`lst-256x256`, 16 KB; `lst-384x256`,
11 KB) run without libaom.

`make conformance` is **2487 matched / 0 known-gap / 0 regressed / 0 skipped** (was 2425).

**Gates:** 43 suites, **31,388** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green.

### Added — 0.8.4 bite 3: intra block copy (`allow_intrabc`), decoded on the inter lane

**`allow_intrabc` no longer rejects.** Screen-content keyframes from libaom (`--tune-content=screen`, cpu-used 0..2)
copy whole blocks from earlier in the same frame: up to 1,286 of a frame's 6,336 MI cells in the cases gated here.
Every such frame used to be refused with `DR_ERR_UNSUPPORTED`; every one tried now decodes bit-exact.
- **Routing.** An `allow_intrabc` intra frame decodes on the **inter lane** (`av1_frame_dec_group`). An intrabc block
  is an inter block, with variable transform sizes, inter transform types and motion compensation, and its
  neighbours' contexts must see it as one. A single-frame decode with no DPB gets an empty one, since no reference is
  read.
- **Mode info.** `av1_intra_frame_mode_info_ibc` reads the keyframe syntax plus `use_intrabc` (5.11.7), which is read
  after the delta reads and before the Y mode. A `use_intrabc = 0` block takes the existing intra fork. A
  `use_intrabc = 1` block becomes an inter block with `RefFrame { INTRA_FRAME, NONE }`, `DC_PRED`, SIMPLE motion and
  BILINEAR filters.
- **The vector.** `find_mv_stack( 0 )` against `INTRA_FRAME`, then `assign_mv`'s intrabc fallback
  (`av1_intrabc_default_pred`: one superblock up, or in a tile's first superblock row one superblock plus 256 samples
  left). It is read with `MV_INTRABC_CONTEXT` (`av1_intrabc_read_dv`) under the intra frame's `force_integer_mv`.
- **Validity.** `is_mv_valid` (6.10.25) is ENFORCED (`av1_intrabc_dv_valid`): whole-sample, inside the tile, the
  4-superblock delay and the wavefront. An invalid vector is `DR_ERR_BOUNDS`, never a read of undecoded samples.
- **Prediction.** It reads from the frame being decoded (7.11.3.1 step 9). In-loop filters are off in
  `allow_intrabc` frames, so that frame is unfiltered. Reads extend to the MI grid, not the visible frame (step 11),
  through the new `av1_mc_pred_block_ext` / `av1_mc_pred_core_ext`; the old entry points are wrappers.
- **CDF.** `Default_Intrabc_Cdf` is appended to the non-coefficient blob (2515 -> 2518 words). The saved-CDF bundle
  offsets after it shift by 3, and every test that pinned them was updated.
- **Plan writer.** It mirrors the `use_intrabc` symbol and refuses an intrabc block, since it cannot code a vector.
- **Probe.** `vector-probe` no longer marks `allow_screen_content_tools` (decodes since 0.8.2) or `allow_intrabc` as
  rejects.

**The reference, `scripts/refs/intrabc_ref.py`,** transcribes `is_mv_valid` and the fallback from the spec. Every
boundary case carries its expectation and the port ASSERTS it. My first, unasserted, hand-labelled set was wrong in
several places, and once asserted the port caught one more (a 128-SB case whose source ran past the tile). A
4000-case sweep gives a count (298 valid) and a digest. **`tests/av1_intrabc.tcyr`** (74 assertions) pins:
- the fallback (nine cases);
- 25 boundary cases and the sweep;
- the `use_intrabc` read position (a marker symbol written after it must read back next);
- the DV context, using deliberately diverged context-0 / context-1 CDFs;
- the MI-grid read extent across the right and bottom edges, by luma copy and half-sample chroma bilinear.

Mutation testing:
- **Unit:** 21 of 22 mutants go red. The survivor drops `srcSbRow > activeSbRow`, and is EQUIVALENT for every legal
  (superblock-aligned) tile, because a later-row source always fails the delay rule first. The port documents why,
  and the sweep is unchanged under it.
- **Gate, production wiring:** 6 of 9 go red. Three are not caught there:
  - The `RefStackMv[ 1 ]` fallback is unreachable in valid streams: `[ 0 ]` is zero only when the stack is empty.
  - `MV_INTRABC_CONTEXT` is caught by the unit test only. No libaom stream tried carries an intrabc keyframe's MV CDFs
    into an inter frame, so context 0 vs 1 never shows (five GOP shapes tried).
  - The MI-grid read extent is caught by the unit test only. libaom's encoder never aims a vector into the overhang
    past the visible frame, even on periodic odd-size content built to invite it (three geometries).

**`make conformance`** gains 14 intrabc cases, every frame hard against `aomdec` with dav1d agreeing:
- the base at cpu-used 2 and 0 (the latter picks 128x128 superblocks itself);
- two odd sizes;
- 4:4:4, 10-bit 4:2:2, 10-bit, 12-bit and monochrome;
- lossless;
- 128x128 superblocks;
- four tiles;
- segmentation AQ;
- a 10-frame GOP of intrabc keyframes between inter frames.

Each case's `ibc_property` guard proves `allow_intrabc`, plus the property the case exists for. Four committed
reproducers (`ibc-352x288`, `ibc-sb128-352x288`, `ibc-odd-349x197`, `ibc-b10-352x288`, 4–8 KB) run without libaom.
All of them were REJECTED by the 0.8.4-bite-2 decoder.

`make conformance` is **2425 matched / 0 known-gap / 0 regressed / 0 skipped** (was 2383).

**Gates:** 42 suites, **31,282** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green.

### Fixed — 0.8.4 bite 2: film grain synthesis (7.18.3) on the output; grain streams no longer decode grain-free

**Every film-grain stream used to decode WITHOUT its grain, and nothing said so.** `film_grain_params` was parsed
and every point and coefficient array thrown away, and nothing applied the synthesis. Earlier docs listed film grain
as a reject; it never was one. On libaom's published `av1-1-b8-23-film_grain-50` and `av1-1-b10-23-film_grain-50`,
the 0.8.4-bite-1 decoder matched **0 of 10** frames each. Both now match **10 of 10** against libaom's published
md5s.
- **The parse** (`src/av1_frame.cyr`) keeps every `film_grain_params` element in a block inside the frame header:
  - `reset_grain_params` is a zeroed block;
  - each reference slot saves a pointer to its frame's block (`save_grain_params`, 7.20, `AV1REF_SAVED_GRAIN`);
  - `update_grain = 0` loads the named slot's block and keeps the frame's own `grain_seed`;
  - `show_existing_frame` loads the shown slot's block, seed included.

  The coded `update_grain` and `film_grain_params_ref_idx` are kept after a load, so the probe can show a reload;
  nothing in the synthesis reads them.
- **Rejected with `DR_ERR_BAD_HEADER`** (6.8.20), each a violation that could steer the synthesis out of its tables,
  and each refused by libaom too:
  - more than 14 luma or 10 Cb/Cr points;
  - point values that are not strictly increasing;
  - 4:2:0 grain on one chroma plane only;
  - a `film_grain_params_ref_idx` that is not one of `ref_frame_idx[]`, or names a slot with nothing saved.
- **New module `src/av1_grain.cyr`**, all of 7.18.3: the LFSR, the generate-grain AR filter, the scaling lookup, and
  the add-noise process.
  - The add-noise process runs stripe by stripe, applying each 32-row stripe's chroma before its luma, as the spec's
    order requires. The spec's full-frame arrays would cost about 100 MB per 4K frame in an arena that never frees.
  - The grain goes onto a **copy**, the decoder's reused output frame. The DPB keeps the clean frame for prediction.
  - `Gaussian_Sequence` is generated from the spec markdown.
  - `matrix_coefficients` is now kept in the sequence header, because `clip_to_restricted_range` gives MC_IDENTITY
    chroma the luma ceiling.
- **The output hook:** `av1_decoder_emit` (`src/av1_dpb.cyr`) applies the grain to the shown frame.
  - `av1_decoder_decode` documents that a grain output is valid until the next call.
  - `av1_decode_obus` (first coded frame, shown or not) stays a reconstruction and runs no output process.

**The reference, `scripts/refs/grain_ref.py`,** is spec-literal, with the full arrays. Before being trusted it was
**cross-checked against libaom**: its `--crosscheck` applies the port's synthesis to `aomdec --skip-film-grain`
output with the parameters the probe prints, and compares with `aomdec`'s grained output. It matched every frame of
22 streams: all 16 `--film-grain-test` sets, 8/10/12-bit, 4:2:0 / 4:2:2 / 4:4:4 / monochrome, hidden frames shown
through `show_existing_frame`, and superres. **`tests/av1_grain.tcyr`** (130 assertions) pins:
- the table;
- the LFSR;
- six synthesis fixtures, each by template, scaling-table and output-plane digests, with the source frame proven
  untouched;
- the parser's storage, reset, reload and every reject;
- `matrix_coefficients` storage.

Four mutants first survived, each because a fixture never reached the case. A bright, extreme-multiplier fixture now
makes the MC_IDENTITY ceiling and the merge `Clip1` bind. Over-limit point counts now come with valid points, so only
the count limit can reject them. Cb/Cr ordering rejects were added. All 40 unit mutants and 6 production-wiring
mutants go red.

**`make conformance`** gains 27 grain cases, every frame hard; aomdec and dav1d both apply grain by default:
- all 16 libaom `--film-grain-test` sets: 13 at the default lag, where 3 or more frames come back through
  `show_existing_frame` with their saved grain, and sets 5 / 9 / 11, which reuse a reference's parameters
  (`update_grain = 0`, 5 reloads each);
- 10-bit, 12-bit, 4:4:4, 10-bit 4:2:2 and monochrome;
- grain on superres output, and on randomly resized frames (8 sizes);
- SVT-AV1 `--film-grain` and rav1e `--photon-noise`;
- `clip_to_restricted_range` on saturated 4:4:4 chroma with MC_IDENTITY and with BT.709.

Each case's `grain_property` guard proves grain applied, plus the property the case exists for. Also added: the two
published grain vectors, and three committed reproducers that run without libaom. `fg-reload-96x64` has three
`update_grain = 0` frames, `fg-lag-96x64` three `show_existing` frames, and `fg-b10-422-72x40` is 10-bit 4:2:2.

`make conformance` is **2383 matched / 0 known-gap / 0 regressed / 0 skipped** (was 2092).

**Gates:** 41 suites, **31,203** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green; 43 modules.

### Added — 0.8.4 bite 1: quantizer matrices (7.12.3 step 1b), both lanes; the 4 known gaps close

**`using_qmatrix` no longer rejects.** From 0.8.2 to 0.8.3, a frame where a matrix could scale a coefficient was
held as a clean `DR_ERR_UNSUPPORTED`; before that, matrices were parsed and ignored, a silent mis-decode. Now every
transform block takes `q2 = Round2( q * Quantizer_Matrix[ SegQMLevel[ plane ][ segment_id ] ][ plane > 0 ]
[ Qm_Offset[ txSz ] + i * tw + j ], 5 )` when `PlaneTxType < IDTX` and the level is below 15, on the intra and inter
lanes alike. `SegQMLevel` (5.9.2) is 15 for a lossless segment and `qm_y` / `qm_u` / `qm_v` otherwise.
- **New module `src/av1_qm.cyr`.** The 100,320-entry `Quantizer_Matrix` is stored as each level's fundamental
  matrices: the 32x32's lower triangle and the 32x16, 31,200 bytes in all. They are expanded once by the spec's
  informative 9.5.2 subsampling. The fill lines are generated from the spec markdown, never hand-edited.
- **`src/av1_recon.cyr`:** step 1 is factored into `av1_dequant_block`. `av1_reconstruct_qm` takes the matrix, and
  `av1_reconstruct` stays as the flat wrapper the unit tests use.
- **The frame decoder** builds the table up front when a matrix can apply, so an allocation failure is a frame
  error rather than a mid-tile one.

**The reference, `scripts/refs/qm_ref.py`,** reads all 100,320 entries from the spec markdown. It proves three
things over every entry: each 32x32 is symmetric, each 16x32 is its 32x16 transposed, and the 9.5.2 expansion
reproduces the normative table. It also checks the table against libaom's `iwt_matrix_ref`, and that check found a
trap. **libaom stores every region TRANSPOSED** (spec `[i][j]` is its `[j * th + i]`, matching its transposed scans).
The square regions hide this because they are symmetric; the rectangular ones differ at 48,538 entries read
directly. So libaom's table, copied into the spec's indexing, would mis-dequantise every rectangular transform.
Read transposed, all 100,320 entries agree.

**`tests/av1_qm.tcyr`** (111 assertions) pins:
- all 19 `Qm_Offset` entries;
- a whole-table digest;
- spot values, including six transpose-sensitive ones;
- the selection rule: levels per plane, the `plane > 0` table, `IDTX` and the six 1D types flat, lossless segments
  flat, level 15 flat;
- the step-1 dequantisation on five fixtures (8/10/12-bit, luma and chroma, 4x4, 8x4, 64x32 and 16x64).

The fifth fixture was added because the "skip the matrix on DC" mutant survived the first four: most DC weights
are 32, which is 1.0. Every one of 20 unit mutants and 6 production-wiring mutants goes red.

**`make conformance` is 2092 matched / 0 known-gap / 0 regressed / 0 skipped** (was 1950 / 4): the 4 known gaps are
gone. `qmon_176x144` is a hard case, joined by 12 more, every frame
hard:
- the steepest level alone, and levels 0..14 over a 128-SB GOP;
- a mixed-lossless keyframe whose lossless segments must stay flat;
- libaom `--tune=iq`, whose chroma level differs from luma, at 4:2:0 and 4:4:4;
- 10-bit, 12-bit and monochrome;
- screen content (identity transforms stay flat);
- realtime and all-intra;
- SVT-AV1 with a separate chroma level range.

Each case's `qm_property` guard proves a matrix applied, plus the property it exists for. Two committed
reproducers run without libaom: `qm-iq-128x96` (chroma one level above luma) and `qm-ll-96x64` (a mixed-lossless
keyframe at level 0). dav1d agrees with `aomdec` on every stream. Every case except the flat `qm15` was REJECTED by
the 0.8.3 decoder.

Found, not fixed: an SVT-AV1 4.2.0 stream with chroma qindex offsets (`--chroma-v-ac-qindex-offset -30`) that
`aomdec` ("Corrupt frame detected") and dav1d both refuse. drishti decodes its first frame without complaint, a
strictness gap of the kind roadmap 0.8.5 schedules (the `av1_sym_decode` symbol-range bound).

**Gates:** 40 suites, **31,073** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green; 42 modules.

## [0.8.3] - 2026-11-15

**Real streams in every shape: long GOPs and the full geometry/format matrix decode bit-exact vs `aomdec`, as a
standing matrix in `make conformance`.** Seven bites, listed below newest first:
- **10- and 12-bit**, every chroma format, gated (no decoder change); SVT-AV1 open-GOP intra-only frames.
- **The dimension sweep** (1x1 to 257x31, scaled references, published `sizeup` / `sizedown`); it found OBMC's
  overlap still trimmed to the visible plane, now fixed.
- **The `compound_idx` context's order-hint term**, hard-coded to 0 since 0.7.77: the `av1-1-b8-05-mv` /
  `--cpu-used=0` entropy desync.
- **Monochrome, 4:4:4 and 4:2:2** at 8-bit, gated (no decoder change).
- **Superres reads the overhang columns:** the 7.16 tap clamp is the MI-aligned width.
- **The decode allocation covers the superblock grid:** a 128-SB heap overflow, and the odd-MI inter chroma
  divergence (edge-block MC trimmed to the 4-tap filter).
- **The streaming decoder** (`av1_decoder_*`): the harness's 9-frame cap is gone, long GOPs are gated, and every
  published frame is scored.

`drishti_version()` returns **8003**.

`make conformance` is **1950 matched / 4 known-gap / 0 regressed / 0 skipped**, up from 214 at 0.8.2:
- every profile, bit depth (8/10/12) and chroma format (4:2:0, 4:2:2, 4:4:4, monochrome);
- GOPs to 90 frames with hidden frames, `show_existing_frame`, every refresh slot, SWITCH frames and
  error-resilient streams;
- frame sizes from 1x1 up, at both superblock sizes; superres; scaled references;
- 20 published libaom vectors, every frame, and three encoders (libaom, rav1e, SVT-AV1);
- committed reproducers under `tests/repro/`, so a machine without libaom still runs the format, bit-depth,
  odd-MI and desync cases;
- the 4 known gaps are still the `--enable-qm=1` frames, held as REJECTED until 0.8.4.

**Gates:** 39 suites, **30,962** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green; all three programs build.

Not externally witnessed: the full 7.21 reference reload on a `show_existing` KEY frame. No encoder tried emits one
(libaom `--enable-fwd-kf` included; SVT-AV1's open GOP shows intra-only frames instead), so that path is covered by
unit tests only. Still rejected: intra block copy, quantizer matrices, film grain, scalability and large-scale tile
(0.8.4).

### Added — 0.8.3 bite 7: 10- and 12-bit gated end-to-end, every format; SVT-AV1 open-GOP intra-only frames

**Every bit depth decodes bit-exact vs `aomdec` on every frame, as a standing section of `make conformance`.** No
decoder change was needed. 10-bit and 12-bit were already right across about 25 hand-run configurations covering
every chroma format and the tools whose arithmetic depends on bit depth. This bite makes them a gate.
- **19 generated bit-depth cases**, every frame hard, judged by the variable-size judge:
  - 10-bit 4:2:0, 4:4:4 (profile 1), 4:2:2 (profile 2) and monochrome;
  - superres with chroma loop restoration;
  - random resize at `--cpu-used=2`, and `--cpu-used=0`;
  - screen content, 128-SB, realtime, LOSSLESS, and near-lossless (`--cq-level=5`);
  - 12-bit (profile 2): 4:2:0, monochrome, superres + LR, `--cpu-used=0` and lossless;
  - 12-bit 4:4:4 and 4:2:2 from **rav1e**. libaom's `aomenc` refuses those ("Failed to set chroma subsampling x"),
    and its `--input-chroma-subsampling-*` flags silently produce 4:2:0 instead.

  Each case's `bd_property` guard proves the bit depth and format from the sequence header, plus the property its
  tool needs: chroma LR, screen-content tools, a coded-lossless frame, or ≥ 2 coded sizes.
- **Three committed reproducers** (72x56, 8 frames, 1–3 KB), so a machine without libaom still decodes high bit
  depth: `tests/repro/fmt-b10-420-72x56`, `fmt-b12-mono-72x56` (libaom) and `fmt-b12-444-72x56` (rav1e). dav1d
  agrees with aomdec on every frame.
- **Eight published 10-bit vectors**, every frame: `av1-1-b10-24-monochrome` and `av1-1-b10-00-quantizer-{00,10,20,
  32,40,50,63}`. The monochrome one confirms the neutral-chroma checksum rule (bite 4) at 16 bits: libaom's `.md5`
  covers Y plus two 4:2:0 planes of 512 as 16-bit little-endian. It gives 10/10 with the rule, and 0/10 both with the
  rule off and with an 8-bit neutral value.
- **SVT-AV1 open GOP** (`--irefresh-type 1`), `svtopen_176x144`, 60 frames. Each GOP starts with a hidden
  INTRA_ONLY frame (`frame_type` 2) that is shown later through `show_existing_frame`. These are the first
  intra-only frames in the gate. It was tried as a witness for the full 7.21 reload, but SVT emits no
  `show_existing` KEY frame either, so that path stays unit-witnessed. The guard requires ≥ 2 intra-only frames
  and ≥ 1 shown that way, and rejects the libaom default GOP.

Evidence:
- **Conformance: 1950 matched / 4 known-gap / 0 regressed / 0 skipped** (was 1608), in about 4½ minutes. The only
  gaps are the `--enable-qm=1` rejects (0.8.4).
- `bd_property` was canary-tested. It rejects:
  - 10-bit claimed as 12 and the reverse;
  - 4:2:2 claimed as 4:4:4 and the reverse;
  - monochrome claimed as 4:2:0;
  - a stream without lossless, LR, resize or screen content claimed with it.

  It accepts each case's own stream.

**This completes the 0.8.3 batch** ("real streams in every shape"). Everything in the roadmap row is gated except
the `show_existing` KEY reload, for which no encoder emits a stream.

### Added — 0.8.3 bite 6: the dimension sweep in the gate; Fixed: OBMC's overlap trimmed to the visible plane

**The dimension and scaled-reference matrix is now a standing section of `make conformance`, not a hand-run
sweep.** It found one real defect, the last instance of the bite-2 class.
- **16 geometries**, 8 frames each, every frame hard: 1x1, 2x2, 3x5, 1x64, 64x1, 8x8, 9x9, 33x17, 65x47, 127x129,
  175x143 and 257x31 at 64-SB, plus 3x5, 129x127, 199x113 and 31x257 at 128-SB. A `dim_property` guard proves
  every coded frame is exactly the named size.
- **10 scaled-reference cases** (`--resize-mode`), every frame hard:
  - fixed denominators 9/16, 12/13 and 16/9;
  - a half-size keyframe under full-size inter frames, and the reverse, at the 2x reference limit;
  - random sizes with 128-SB, with 2x2 tiles, at `--lag-in-frames=35`, realtime, and `--cpu-used=2`.

  The guard requires ≥ 2 distinct coded sizes; the random cases reach 6 to 9.
- **libaom's published resize vectors**, `av1-1-b8-03-sizeup` and `sizedown` (20 frames each, switching between
  352x288 and 1280x720 mid-stream). They ship only as `.mkv`, so `fetch_mkv` remuxes them losslessly to IVF (`ffmpeg -c copy`) and they are
  scored on every frame like the IVF vectors. All 40 frames are bit-exact.

**Fixed: `av1_obmc_overlap` trimmed each neighbour's overlap to the VISIBLE plane.** Spec 7.11.3.10 predicts the
overlap at `predW x predH` and passes those dims to the block inter prediction, whose filter choice (≤ 4 samples
selects the 4-tap set) depends on them. On an OBMC block straddling the bottom or right edge, the trim cut the
overlap to the visible 4 rows or columns. That took the 4-tap filter where the spec takes the 8-tap one, and it
left the band past the picture unblended, although deblocking and CDEF read it. It is the bite-2 defect (MC trimmed
to an undersized extent) in the one MC path that fix did not reach. The overlap is now predicted and blended at its
nominal size. The decode frame (the superblock grid since bite 2) contains the block and so its overlap, and the
allocated extent is the only backstop. The unused visible-dims parameters are gone.
- Found by the sweep: random resize at `--cpu-used=0` produced an 88x72 frame (`MiRows % 4 == 2`) with an OBMC
  block on its bottom edge. One V sample was off by 1, and dav1d agreed with aomdec.
- Diagnosed with the symbol trace. Every symbol VALUE matched, so it was reconstruction. The trace has one apparent
  extra symbol, a logging artifact: libaom's instrumented `inspect` printed no init marker for the stream's last
  frame and did not log that frame's first `use_sgrproj` read. So it was pixels, not entropy.

Evidence:
- **Conformance: 1608 matched / 4 known-gap / 0 regressed / 0 skipped** (was 1256).
- **A committed reproducer**, `tests/repro/obmc-edge-96x80`: 1.9 KB, `--cpu-used=2 --resize-mode=2`, 12 frames at
  six sizes from 51x43 to 96x80. The pre-fix decoder (built from `HEAD` in isolation) differs on frames 5–12, and
  the `rsrandc2_176x144` gate case on 12 of 20. dav1d agrees with aomdec on both. Fixed-size odd-MI streams at
  cpu-used 0–2 never tripped it: the condition needs an edge OBMC block, a sub-pel neighbour MV, and an overlap
  cut to ≤ 4 samples.
- **Unit test** `test_obmc_nominal_overlap` (`tests/av1_intertile.tcyr`, +12 assertions). A picture 4 samples short
  of its 64x64 allocation has an 8x8 OBMC block straddling the edge, with a sub-pel neighbour across it, at the
  bottom edge (LEFT neighbour, 4x8 overlap) and at the right edge (ABOVE neighbour, 8x4). Each case asserts:
  - all 64 samples equal the NOMINAL-size prediction blended;
  - the samples past the picture are blended;
  - the fixture discriminates: the trimmed prediction differs.

  Four mutants were all killed: the old visible trim, each axis alone, and blending only the visible rows. The
  first draft of the fixture used a 64x64 reference for a 64x60 frame. That made MC take the SCALED path and clamp
  both predictions to the same row, so the overhang check could not fire.
- The `dim_property` guard was canary-tested: it rejects a wrong height, a transposed size and a fixed-size stream
  claimed as resized.

### Fixed — 0.8.3 bite 5: the compound_idx context's order-hint term (the `av1-1-b8-05-mv` / `--cpu-used=0` desync)

**libaom's published `av1-1-b8-05-mv` vector desynced at frame 3, and every libaom `--cpu-used=0` stream tried
desynced within a few frames.** Both failed with `AV1_ERR_BAD_FRAME`, the SymbolMaxBits exit bound. The symbol-level
diff against the instrumented libaom found the first divergence at symbol 246,366: a binary symbol with the SAME
value but a different `cdf0`, i.e. a context bug, not a bitstream one. The value 9334 is
`Default_Compound_Idx_Cdf[4]`, so it was `compound_idx`. Its context is (spec 9.3; libaom `get_comp_index_context`;
dav1d `get_jnt_comp_ctx`):

    ctx = 3 * ( Abs(dist(RefFrame[0])) == Abs(dist(RefFrame[1])) ) + above + left

drishti threaded the `fwd == bck` term in from the tile as a constant 0 (0.7.77). It is a property of the BLOCK's
two references, so it can only be known after `read_ref_frames`. A source comment had recorded it as deferred until
"an external jnt vector" could witness it, because a self-consistent round trip cannot: both lanes agree on the
wrong row. libaom sets `enable_jnt_comp` only at its slowest presets, which is why no gated stream had carried it.
- New `av1_compound_idx_fwd_eq_bck(s, fh, ref0, ref1)` (`src/av1_frame.cyr`) compares UNCLAMPED distances, as all
  three sources do. The existing `av1_ref_dist` clamps to 31, under which 35 and 45 would wrongly compare equal.
  A reference outside LAST..ALTREF returns 0 and never indexes `OrderHints` out of range.
- `av1_inter_block_mode_info` and its encode mirror compute the term from the block's references. The
  `fwd_eq_bck` parameter is GONE from both and from `av1_inter_frame_mode_info` / `av1_write_inter_frame_mode_info`.
  The arity check flagged every caller: the two tile sites and 33 test calls, all of which passed a literal 0.

Evidence:
- **Conformance: 1256 matched / 4 known-gap / 0 regressed / 0 skipped** (was 1220 / 6). **`av1-1-b8-05-mv` frames
  3–4 are no longer known gaps.** The only gaps left are the `--enable-qm=1` rejects (roadmap 0.8.4).
- **A committed reproducer**, `tests/repro/jnt-ctx-96x64`: 1.8 KB, `--cpu-used=0`, 10 frames. The pre-fix decoder
  desyncs at frame 6. dav1d agrees with aomdec.
- **A generated `gopc0_176x144` case**, 24 frames at `--cpu-used=0`. Its new `jnt` guard requires
  `enable_jnt_comp` plus ≥ 4 compound-capable frames (`reference_select`). The guard rejects the cpu-6, realtime
  and no-order-hint GOPs, and the case fails on 20 of 24 frames on the pre-fix decoder.
  `programs/vector-probe.cyr` now prints `enable_jnt_comp` and `reference_select`.
- **Unit tests** (`tests/av1_intermode.tcyr`, +12 assertions):
  - the helper: equidistant, unequal, the 35-vs-45 clamp collision, the wrap to -45, no order hints, and the
    out-of-range guards (with a fixture where an unguarded read would collide);
  - a WIRING test that decodes a compound block with CDF adaptation ON and asserts WHICH `compound_idx` row adapted
    (row 3 for equidistant references, row 0 otherwise). A round trip alone cannot tell the rows apart.

  Nine mutants were all killed: the original bug (both lanes 0), each lane alone, the helper always 0, clamped
  distances, no Abs, ref0 twice, and each range guard. The ref1 guard SURVIVED the first draft, whose fixture made
  the out-of-range read unequal by luck.

### Added — 0.8.3 bite 4: monochrome, 4:4:4 and 4:2:2 gated end-to-end (8-bit)

**Every chroma format decodes bit-exact vs `aomdec` on every frame, as a standing section of `make conformance`.**
No decoder change was needed. Monochrome, 4:4:4 (profile 1) and 4:2:2 (profile 2) were already right across 38
hand-run libaom configurations. Before claiming that, I checked the format-specific tools really ran, using
libaom's own block dumps: CfL over thousands of 4x4 units; luma and CHROMA palettes in 4:4:4 and 4:2:2 screen content;
CDEF; and loop restoration on chroma planes. What was missing was a gate, so a later change cannot silently break a
format nobody tests.
- **13 generated format cases**, every frame hard, all judged through the variable-size judge:
  - GOPs and realtime in each format;
  - screen content (chroma palettes) in 4:4:4 and 4:2:2;
  - superres with loop restoration in each format;
  - 4:4:4 at 128-SB;
  - 4:2:2 at an odd-MI 136x136.

  Each case's `fmt_property` guard proves the stream's format from the sequence header. The LR cases prove a
  CHROMA plane was restored (luma for monochrome), and the screen cases prove `allow_screen_content_tools`.
  `programs/vector-probe.cyr` now prints the per-plane restoration types (`lr_type_y/u/v`) for this.
- **Three committed reproducers**, so a machine without libaom still decodes every format: `tests/repro/fmt-mono-72x56`,
  `fmt-444-72x56` and `fmt-422-72x56`. Each is 72x56 (odd MI on both axes), 8 frames with inter frames and LR
  enabled, 1–3 KB, and dav1d agrees with aomdec on every frame.
- **Two more published libaom vectors**, every frame: `av1-1-b8-24-monochrome` (10 frames) and `av1-1-b8-02-allintra`
  (39 frames). libaom's `.md5` files checksum an I420 image even for a monochrome stream: the Y plane, then two 4:2:0
  planes of the neutral value `1 << (BitDepth - 1)`. drishti matched `aomdec` on all 10 frames from the start; the
  published checksums match once the gate appends those neutral planes (`published_md5`), and none match without
  them.

Evidence:
- **Conformance: 1220 matched / 6 known-gap / 0 regressed / 0 skipped** (was 929).
- The guards were canary-tested. They reject 4:4:4 claimed as monochrome, 4:2:2 as 4:4:4, 4:2:0 as 4:2:2, a
  stream without LR or screen content claimed with it, and monochrome without luma LR. Each accepts its own case.
- The monochrome checksum rule is what makes the published vector match: 10/10 with it, 0/10 with it disabled.

### Fixed — 0.8.3 bite 3: superres reads the overhang columns (the 7.16 tap clamp is the MI grid)

**Every superres frame whose downscaled width is not a multiple of 8 decoded 1 LSB wrong in its last upscaled
columns, on every plane.** Spec 7.16 clamps each upscaling tap to `maxX = (MiCols >> subX) * MI_SIZE - 1`, the
MI-ALIGNED plane width. A tap past the picture therefore reads the reconstructed OVERHANG columns. dav1d does the
same (`src_w = (4 * bw + ss_hor) >> ss_hor`), and so does libaom (it pads from `mi_col_end`).
`av1_superres_upscale_frame` clamped at the VISIBLE downscaled width, repeating the last visible column instead.
The step and initial offset still come from the visible widths; only the clamp extent changed. A source frame
that cannot hold the MI grid's overhang is refused with `DR_ERR_BOUNDS` and never read out of bounds. The decoder's
reconstruction frame (the superblock grid since bite 2) and its CDEF frame (an 8-sample border) both cover it.
The existing superres tests could not see this: every fixture was 8 or 16 wide, where the MI width equals the
visible width.

Evidence:
- **Conformance: 929 matched / 6 known-gap / 0 regressed / 0 skipped** (was 817). A new superres section, every
  frame hard:
  - fixed denominators;
  - random (`--superres-mode=2`);
  - 128-SB;
  - an odd 175x99;
  - 4 tile columns at 640x360;
  - realtime;
  - loop restoration on superres frames;
  - resize + superres together, with 6 distinct frame sizes.

  Each case's `sr_property` guard requires ≥ 4 superres frames with overhang columns, plus LR or a changing size
  where the case needs one. The guards were canary-tested: they reject a non-superres stream, an aligned
  (denominator 16) one, a no-LR one and a fixed-size one. **All eight cases fail on the pre-fix decoder** (built
  from `HEAD` in isolation): 101 frames.
- **A variable-size judge** (`vs_judge`): aomdec writes one file per frame, so streams whose frame size changes
  are judged frame by frame, with dav1d checking the concatenation. It was canary-tested to refuse a wrong frame
  count and to flag all 12 frames of the pre-fix decoder. The dimension sweep will use it.
- **A spec-literal port, `scripts/refs/superres_ref.py`**, transcribes 7.16 and checks its `Upscale_Filter`
  against the spec markdown. Its known answers back a new test, `test_superres_mi_clamp`: a 13-wide downscaled
  frame (MiCols 4) whose overhang columns hold values unlike the last visible one. All 26 luma and 13 chroma
  outputs are asserted, plus the `DR_ERR_BOUNDS` refusal. Under a visible-width clamp, luma columns 19 and 21–25
  and chroma columns 7–12 come out different. Six mutants were all killed: the old visible clamp, an unsubsampled
  chroma clamp, no refusal, no MI rounding, the overhang not copied, and the step taken from the MI width.
- Every denominator 9–15 at 197x113 with LR, and at 330x170 128-SB, is bit-exact on every frame.

### Fixed — 0.8.3 bite 2: the decode allocation covers the superblock grid (a 128-SB heap overflow, and the odd-MI inter chroma divergence)

**One undersized allocation, two defects.** The reconstruction frame was allocated to the MI grid plus a 32-sample
border (0.7.114). That border covered the worst block overhang of a 64x64 superblock: a block need only have its top
or left HALF inside the MI grid, so a BLOCK_64X64 can hang 28 samples past it. 128x128 superblocks (0.7.126) raised
that to 60 samples, and nobody revisited the bound. `av1_decode_alloc_w` / `_h` now round the MI extent UP TO THE
SUPERBLOCK SIZE. Every block lies inside its superblock however the partition is coded, so no stream, conformant or
hostile, can reach past the allocation. Both functions now take the sequence header (`av1_decode_sb_size`). Reported
plane dims are unchanged.
- **The heap overflow (128x128 superblocks).** Intra prediction and reconstruction write a block's nominal extent
  through the unchecked `dr_frame_set`. On a 256x80 128-SB keyframe (MiRows 20), the BLOCK_128X128 at MI row 0
  wrote rows 0..127 into a plane that held 80 + 32. An instrumented build counted **6144 samples written up to 16
  rows past the luma plane**. The pixels still matched `aomdec` only because of what the writes landed on. The
  instrumented count is now **0** on every 128-SB geometry tried.
- **The odd-MI inter divergence** (filed in 0.8.2: 160x136 `--lag-in-frames=19`, frame 3, chroma, 1 LSB).
  `av1_intertile` trims an edge block's MC to the allocated extent, and the TRIMMED height or width is what
  `av1_mc_filter_set` sees. A bottom-edge 64x32 block on a frame with `MiRows % 4 == 2` had its chroma cut to 4
  rows, which selects the 4-tap filter, where the spec's nominal 16 rows select the 8-tap one. The same happens to
  columns when `MiCols % 4 == 2`. It reproduced with every in-loop filter off and at `--lag-in-frames=0`, which is
  what pointed at prediction. A decoder frame is now never trimmed.

Evidence:
- **Conformance: 817 matched / 6 known-gap / 0 regressed / 0 skipped** (was 729).
  - **Two committed reproducers**, which run without libaom, every frame hard, with dav1d agreeing with `aomdec`
    on every frame: `tests/repro/oddmi-inter-160x136` (`MiRows % 4 == 2`, 4.8 KB) and `oddmi-inter-136x96`
    (`MiCols % 4 == 2` alone, 3.7 KB).
  - **Six generated odd-MI inter cases**, 12 frames each, both superblock sizes, lag 0 and 19, one on the width
    axis alone. Each probe-guarded for an inter frame with `mi_rows` or `mi_cols % 4 == 2`; the guard was
    canary-tested against an aligned stream.
  - **All eight fail on the pre-fix decoder** (built from `HEAD` in isolation): 65 frames that were wrong are now
    bit-exact.
- **Unit tests** (`tests/av1_decode.tcyr`, 300 assertions):
  - the extent at both superblock sizes, including 136 wide, where the two grids disagree (192 vs 256);
  - a sweep of every block size and every partition-reachable start position, at every even MI extent up to 512
    samples and both superblock sizes. Every nominal extent lies inside the allocation, and the old MI + 32-border
    bound provably did not cover them all;
  - a canary allocated ADJACENT to a decode-sized 256x80 128-SB plane, sized past the old 10240-byte blast radius,
    survives a nominal BLOCK_128X128 write;
  - the frame-decode context allocates a 65x33 128-SB frame to 128x128, not the MI 72x40.

  Six mutants were all killed: the old MI-grid extent on either axis, 64-only superblocks, floor instead of ceil,
  no `max()` guard, and the frame allocated from MI dims. The last one SURVIVED the first draft, whose decoded-frame
  check used 128x64 at 64-SB, where the MI and superblock grids coincide. The 65x33 check was added for it.
- A sweep of 22 further odd geometries (`MiRows` / `MiCols % 4 == 2`, both superblock sizes, tiles, realtime,
  odd dims like 99x99 and 161x137) is bit-exact on every frame.

### Added — 0.8.3 bite 1: the streaming decoder; the gate scores long GOPs and every published frame

**A real GOP now decodes bit-exact on every frame**, as a standing section of `make conformance`: libaom's
default GOP over 90 frames (35 hidden frames, 30 `show_existing_frame`, all eight reference slots refreshed),
`--lag-in-frames=35`, 2-pass, repeated keyframes, realtime, error-resilient, SWITCH frames, and streams without
order hints or motion-field MVs. None of it needed a decoder fix. What it needed was a harness that could reach
it: the old one decoded at most 9 frames.

**The streaming decoder** (`src/av1_dpb.cyr`): `av1_decoder_new` / `av1_decoder_decode`, plus accessors. The
DPB, the reference metadata, the active sequence header and a frame still waiting for its tile groups all persist
across calls. So a caller feeds one temporal unit at a time and gets back the frame that unit shows (7.18: the
last shown, with a count of all of them). Errors latch: once a call fails, every later call returns that error
without reading its input. `av1_decode_stream` is now one call over a fresh decoder, with unchanged behaviour.

**The harness** (`programs/conformance.cyr`) streams. Each temporal unit is decoded once and its frame written as
it comes out. It used to re-decode the k-unit prefix from the keyframe for every k, which was O(n²) and capped at
9 frames by single-digit output names. Output is now the `aomdec --rawvideo` layout, so md5s compare directly:
- two bytes (little-endian) per sample above 8-bit;
- a monochrome frame is its Y plane alone;
- chroma dims are `(w + ss) >> ss`;
- each frame is written at its own size.

Files are `build/conformance-out-<k>.yuv`, with no frame cap. The input cap went from 8 to 64 MiB, and an input
that fills it is refused rather than scored truncated. `programs/vector-probe.cyr` also prints the frame geometry
(`frame_width` / `frame_height` / `upscaled_width` / `use_superres` / `superres_denom` /
`frame_size_override_flag`), `error_resilient_mode`, `frame_refs_short_signaling` and `enable_ref_frame_mvs`.

**The published libaom vectors are scored on EVERY frame** (one md5 per line of their `.md5`), not just the
keyframe. That exposed a real gap: **`av1-1-b8-05-mv` frames 3–4 fail with `AV1_ERR_BAD_FRAME`**, the
SymbolMaxBits exit bound, i.e. an entropy desync. libaom `--cpu-used=0` streams show the same symptom. Both frames
are listed in `PUBLISHED_XFAIL_FRAMES` as known gaps, and a listed frame that starts matching fails the gate, so
the list cannot go stale.

Evidence:
- **Conformance: 729 matched / 6 known-gap / 0 regressed / 0 skipped** (was 214 / 4). The new GOP section has nine
  cases, every frame hard, each with a `gop_property` guard that PROVES its stream has what it exists for (hidden
  frames + `show_existing` + all eight refresh slots; ≥ 4 keyframes; ≥ 2 SWITCH frames; every inter frame
  error-resilient; the realtime pattern; `enable_order_hint` 0; `enable_ref_frame_mvs` 0). Each guard was
  canary-tested: it rejects a stream without its property. The per-frame published scoring was canary-tested
  too: a listed gap that matches fails, and an unlisted mismatch regresses. The full gate runs in 84 s.
- **Unit tests** (`tests/av1_dpb.tcyr`, +41 assertions, 123 total):
  - one stream fed a sequence header, a frame header, its tile group and a whole frame in four calls;
  - a call that shows nothing must not return the previous call's frame;
  - two shown frames in one call;
  - a caller-supplied DPB;
  - the latch;
  - argument faults that must NOT latch.

  Eight mutants were all killed: no latch, no per-call reset, a per-call header reset, the shown count, first-
  shown-wins, an argument fault that latches, the frame count, and an ignored caller DPB.

Found while sweeping 30+ libaom configurations through the streaming harness, filed for the next 0.8.3 bites:
- **superres** decodes 1 LSB wrong in the last upscaled columns of every plane: 7.16 clamps the taps at the
  MI-aligned width, and drishti clamps at the visible one;
- **the decode allocation covers the MI grid, not the superblock grid**. So a 128x128 or 64x128 block can write
  past the plane plus its 32-sample border: an instrumented build counted 6144 out-of-bounds writes, 16 rows
  deep, on a 256x80 128-SB keyframe. The same bound trims an edge block's MC to ≤ 4 chroma rows, which selects
  the 4-tap filter. That is the filed 160x136 odd-MI inter divergence, reproduced with every in-loop filter
  off;
- **the entropy desync** above.

Scaled references (`--resize-mode`), SWITCH frames and error-resilient streams already decode bit-exact.

## [0.8.2] - 2026-11-13

**The first AV1 batch release: no `DR_ERR_UNSUPPORTED` on a stock `aomenc` stream at any preset, on a gate that
cannot score a non-run as a pass.** Ten bites, listed below newest first:
- **The gate:** a missing fixture FAILS, and skipped cases are counted.
- **Delta-q / delta-lf**, per superblock, on both lanes.
- **Block-level lossless** from `LosslessArray[segment_id]`.
- **The intra-in-inter `tx_depth` context** (the misfiled "segmentation divergence").
- **Segmentation, every map config and every feature:** temporal, copied, inherited, `SEG_LVL_ALT_LF`, `SEG_LVL_SKIP`.
- **Quantizer matrices REJECT** where they apply, instead of decoding silently wrong.
- **Multi-tile streams:** the context tile, and the shared `REF0S` grid (an uninitialised-pointer write).
- **Bounded cdef fills.**
- **Palette mode**, which closes the stock default encode that libaom's screen-content detector flags.

`drishti_version()` returns **8002**.

`make conformance` is **214 matched / 4 known-gap / 0 regressed / 0 skipped**, up from 33 at 0.8.1:
- the first non-libaom streams (rav1e, SVT-AV1);
- multi-tile, frame-parallel, temporal-segmentation, ROI-skip and palette streams;
- the 4 known gaps are the `--enable-qm=1` frames, held as REJECTED until 0.8.4 implements quantizer matrices.

**Gates:** 39 suites, **30,872** assertions, **7,410** fuzz; bench, `vet`, `lint`, `fmt-check`, `version-check` and
`distlib --check` all green; all three programs build.

What a stock encoder can still produce that drishti rejects needs a non-default flag: `--enable-qm=1` and
screen-tuned keyframes using intra block copy (both 0.8.4).

### Added — 0.8.2 bite 10: palette mode (screen-content tools), both lanes; the 0.8.2 acceptance line now holds

**`allow_screen_content_tools` no longer rejects.** libaom's default screen-content detector turns it on for
ordinary content: a plain 640x360 mandelbrot at default `aomenc` settings, which `--tune-content=default` does
not stop. So the stock default encode was rejected outright, against 0.8.2's "no `DR_ERR_UNSUPPORTED` on a stock
`aomenc` stream". Palette was pulled in from 0.8.4 to close that. **That stock stream now decodes bit-exact on
every frame**, as do screen-tuned streams with chroma palettes and palettes inside inter frames. `allow_intrabc`
still rejects; it is 0.8.4.

New module **`src/av1_palette.cyr`**, spec-literal from the AV1 spec text and cross-checked against libaom
(`decodemv.c`, `pred_common.h`, `detokenize.c`):
- **`palette_mode_info`** (5.11.46), decode and plan-driven encode: `has_palette_y` / `has_palette_uv`, the
  sizes, and `get_palette_cache`. The cache merges the above and left palettes; above is read only inside a
  64-row band, left only when AvailL.
- **The colour syntax:** cache flags, a literal, then ascending deltas (Y adds 1, and its range shrinks one more
  than U's), then the sort. V colours are delta-coded with a sign and wrap through maxVal, or raw. The encoder
  refuses colour sets the bitstream cannot carry: Y duplicates, unsorted colours, a size outside 2–8, a palette
  without DC_PRED, or a palette on a block that may not have one.
- **`palette_tokens`** (5.11.49) with `get_palette_color_context` (5.11.50): `NS(n)`, then the anti-diagonal
  wavefront of `palette_color_idx` symbols mapped through ColorOrder, then the off-screen extension.
- **The palette prediction** (7.11.4), in `av1_transform_block` in place of `predict_intra` / CfL. The MaxLuma
  update still runs, as in the spec.
- **The 601 palette default CDFs** (ncc 1914 -> 2515; the cross-frame bundle grows to match) were GENERATED from
  the spec annex by a script that checked every row against libaom `entropymode.c`: all equal, all monotone and
  terminated. They are pinned at absolute offsets.
- **Wiring:**
  - the palette sits in Av1ModeInfo (`AV1MI_SIZE` 80 -> 312, `AV1FB_SIZE` follows);
  - three frame grids (`PaletteSizes[0/1]` and a per-block colour-copy pointer), initialised, allocated and
    shared across tiles;
  - a per-tile `Av1PalCtx`, threaded into the inter lane's intra fork (`av1_inter_frame_mode_info` gains
    `palctx`);
  - filter-intra now sees the real PaletteSizeY on both lanes.

`force_integer_mv`, the other screen-content consequence, was already honoured by the MV reads.

Evidence:
- **Conformance, 214 matched / 4 known-gap / 0 / 0 (was 196).** A new palette section, every frame hard:
  - **`palstock_640x360`**, the STOCK default encode (no flags added). Instrumented: 216 palette blocks over
    the decoder's prefix passes, every Y size from 2 to 8;
  - **`palscreen_320x240`** (testsrc2, `--tune-content=screen`): chroma palettes of every size, 143 palette
    blocks inside INTER frames, delta-coded and raw V;
  - **`palbars_320x240`** (SMPTE bars): V delta-heavy.

  Each case's guard requires `allow_screen_content_tools` and refuses an intrabc frame. dav1d agreed with
  aomdec on all three.
- **Unit tests** (new `tests/av1_palette.tcyr`, 75 assertions):
  - the cache, including the 64-row rule;
  - colour-context KATs on every hash class;
  - mode-info round trips: the cache in play, V delta through the wrap and raw;
  - targeted cases: U's range shrinking at 17, a negative V step, a cache hit that forces the sort;
  - the encoder's refusals;
  - tokens at a frame edge, with the extension;
  - prediction on all three planes;
  - the filter-intra gate.

  A frame-path witness decodes a keyframe whose 64x64 block is a palette checkerboard, all 8192 samples.

**Mutation-verified**, 16 mutations in an isolated copy of the tree, every source file restored byte-exact. 15
go red in the unit suites: every cache, context, colour-coding, token, prediction and gating rule. The 16th is
equivalent: the spec's `leftC == aboveC` index skip in `get_palette_cache` cannot change the result, because the
`!= PaletteCache[ n - 1 ]` check already drops the duplicate.

**The first run left five green in the suites**:
- the U range rule, the V delta sign, the colour sort, V predicting from the U palette, and filter-intra
  ignoring the palette size;
- the libaom streams caught four of them, and none caught the U range rule;
- four targeted cases and a filter-intra-gate test close all five.

**Gates:** 39 suites (+1), **30,872** assertions (+105); 7,410 fuzz; bench; vet; lint; fmt-check;
version-check; `distlib --check`. `make conformance` is **214 matched / 4 known-gap / 0 / 0 skipped**.

### Fixed — 0.8.2 bite 9: the cdef_idx fill loops are bounded

`av1_read_cdef` / `av1_write_cdef` fill `cdef_idx` at every 64x64 anchor the block covers (5.11.56). The
spec's array is conceptual and 2-D, but drishti's CdefIdx grid is FLAT (`MiRows × MiCols` u64). So an anchor
at row ≥ MiRows stores past the object, and one at column ≥ MiCols aliases into the next row, the class of
defect behind the 0.7.128 heap overflow. They were safe only by the caller's invariant: a decoded 128-wide
block needs its half inside the frame (5.11.4). Now:
- **`av1_cdef_fill`** clips both loops to the grid. The record carries the row count in a new slot,
  `AV1CDC_ROWS`; the layout is now a named enum, `Av1CdefCtx`, and both builders fill it.
- **An anchor outside the grid reads nothing and writes nothing**, on both lanes. Before, it was an
  out-of-bounds read, and a symbol read if that memory happened to hold -1.

Output-neutral: the CDEF filter (7.15) and every later read only index anchors inside the frame, and
`make conformance` is unchanged at 196 / 4 / 0 / 0.

Evidence:
- **A canary-guarded witness**: a BLOCK_128X128 at (0,0) of a 16x16-MI grid, both lanes. The 48-entry canary
  after the grid spans every unbounded store (flat 16, 256 and 272). The out-of-grid case sets the post-grid
  memory to -1, the value an unguarded reader takes for an unread anchor.
- **Mutation-verified, 4 mutations, all red:** the row bound dropped, the column bound dropped, and each
  lane's out-of-grid check dropped. The first run left both out-of-grid checks green: the out-of-bounds
  read landed on the canary value 777, not -1, so the function returned anyway. Setting that memory to -1
  closed it.

**0.8.2 batch status:** every planned item is done, but the acceptance line ("no `DR_ERR_UNSUPPORTED` on a
stock `aomenc` stream at any preset") is not fully met. libaom's default screen-content detector sets
`allow_screen_content_tools` on ordinary content (a 640x360 mandelbrot), which still rejects. The palette
mode-info read it needs is roadmap 0.8.4.

**Gates:** 38 suites, **30,767** assertions (+8); 7,410 fuzz; bench; vet; lint; fmt-check; version-check;
`distlib --check`. `make conformance` is **196 matched / 4 known-gap / 0 / 0 skipped**.

### Fixed — 0.8.2 bite 8: multi-tile streams decode (the context tile, the shared `REF0S` grid); show_existing KEY re-saves its state

**A stock libaom multi-tile stream (`--tile-columns=1`) used to reject on every frame.** libaom names
its largest tile as `context_update_tile_id`, and drishti rejected any context tile but tile 0. Lifting
that reject alone would have opened a memory-safety bug underneath. Three fixes, plus a header check:
- **The context tile** (9.2.4 exit process; 7.4 frame-end update): when the frame adapts
  (`disable_frame_end_update_cdf` 0), the tile numbered `context_update_tile_id` has its final CDFs
  snapshotted as it finishes (`AV1FDEC_CTX_CDF`), on both lanes. The frame-end save aliases that
  snapshot into every refreshed slot, instead of re-saving tile 0. The `DR_ERR_UNSUPPORTED` reject is
  gone.
- **`AV1TILE_REF0S` shared across tiles, and initialised.** `av1_tile_new` never set it and
  `av1_tile_share_grids` never copied it. So **every tile after the first in an inter frame stored
  `RefFrame[0]` through an uninitialised pointer.** Tile 0's grid, the one the whole-frame deblocker
  reads, also kept INTRA for every tile ≥ 1 block. The roadmap had filed this for 0.8.3; it came
  forward because the context-tile fix routes multi-tile inter frames straight into it.
- **A show_existing KEY_FRAME re-saves the shown slot's CDF bundle and its gm params** (7.21
  `load_cdfs` and `gm_params = SavedGmParams`, then the 7.20 refresh of all slots). Before, the other
  slots kept stale CDFs, and they saved all-zero gm params, a show_existing header's memset, where the
  identity model has `1 << 16`.
- **`context_update_tile_id` must name a tile** (5.9.15 semantics: < TileCols × TileRows). A larger
  value is codable whenever uniform spacing yields fewer than `1 << TileColsLog2` tiles. The parser
  now refuses it with `DR_ERR_BAD_HEADER`, and the frame decoder refuses a frame whose context tile
  never decoded.

Evidence:
- **Conformance, 196 matched / 4 known-gap / 0 / 0 (was 142).** A new cross-frame CDF-save section,
  every frame hard:
  - **multi-tile**: 2 columns (352x288), 2x2 (640x360, context tile 3), 2 columns at 128-px
    superblocks, and 4-column realtime (context tiles 1 and 2);
  - **frame-parallel** (`--frame-parallel=1`), single-tile and 2-column. These adapt inside the frame
    but save the INITIAL context, the `disable_frame_end_update_cdf` witness the roadmap asked for.

  Each case proves through `vector-probe` that an adapting frame saved a non-zero context tile (or an
  initial context) AND that a later frame inherits those CDFs. The guard was canary-checked against
  streams lacking each property. 640x360 mandelbrot trips libaom's screen-content detector, so those
  cases add a little temporal noise.
- **What is not externally witnessed:** a show_existing KEY_FRAME. No libaom configuration tried
  (forward keyframes at several distances, with GF intervals pinned to match) emitted one within the
  harness's 9-temporal-unit window. That save is unit-witnessed.
- **Unit tests:**
  - a content-pinned context-tile witness. Two adapting keyframe tiles with different partition plans:
    `[A, B]` naming tile 1 saves EXACTLY what `[B, A]` naming tile 0 saves, and something different
    from `[A, B]` naming tile 0;
  - a two-tile INTER frame through the frame driver, where tile 1's `RefFrame[0]` must land in tile
    0's grid;
  - the frame-parallel save: adapting tiles, the INITIAL context saved;
  - the show_existing KEY CDF and gm re-save, with sentinels;
  - the header range check, and the refusal of a frame naming a tile it does not have.

**Mutation-verified**, 8 mutations in an isolated copy of the tree, every source file restored byte-exact:

| Mutation | Unit suites | libaom streams |
|---|---|---|
| `REF0S` not shared across tiles | red | red (every multi-tile stream) |
| `REF0S` not initialised in `av1_tile_new` | green | green (defensive: sharing overwrites it) |
| the snapshot always takes tile 0 | red | red (2-, 2x2- and 4-tile) |
| the snapshot is off by one tile | red | red |
| a frame-parallel frame saves its ADAPTED context | red | red (both frame-parallel streams, 7/9) |
| show_existing KEY: no CDF re-save; no gm load | red | green (no stream has one) |
| the `context_update_tile_id` range check dropped | red | green |

**The first run left the frame-parallel mutation green in the suites**, caught only by the streams. No
unit test adapted with `disable_frame_end_update_cdf` = 1. A frame-parallel case on the content-pinned
context-tile witness closes it: the saved context must equal the default initial CDFs, not the
context tile's.

**Gates:** 38 suites, **30,759** assertions (+36); 7,410 fuzz; bench; vet; lint; fmt-check; version-check;
`distlib --check`. `make conformance` is **196 matched / 4 known-gap / 0 / 0 skipped** (was 142).

### Fixed — 0.8.2 bite 7: a stream with quantizer matrices now REJECTS instead of decoding silently wrong

drishti parses `using_qmatrix` / `qm_y` / `qm_u` / `qm_v` but does not implement the matrices: 7.12.3
step 1b has `q2 == q` in `av1_recon.cyr`, and `av1_fh_using_qmatrix` had no caller. Nothing rejected
such a stream. **A libaom `--enable-qm=1` stream decoded 4/4 frames with no error, and every frame was
wrong**, which is exactly what "trust no input byte" forbids.

`av1_frame_dec_new` now rejects with `DR_ERR_UNSUPPORTED` exactly the frames where a matrix could
apply (`av1_fh_qm_applies`). That is spec-literal from 7.12.3 step 1b and `SegQMLevel` (5.9.2):
- `using_qmatrix` = 1;
- some segment is lossy, since a lossless segment's level is forced to 15;
- and a present plane's level is below 15.

Level 15 is the flat matrix, so a stream coded at level 15 is not rejected; it decodes bit-exact
without one. The transform-type condition (`< IDTX`) is per block, so this is the exact frame-level
test. `vector-probe` reports the levels and a `qmatrix_applies` gate. Implementing the matrices is
roadmap 0.8.4.

Evidence:
- **Conformance, 142 matched / 4 known-gap / 0 / 0.** A new quantizer-matrix section:
  - `qm15_176x144` (`--enable-qm=1 --qm-min=15 --qm-max=15`) is a hard case, bit-exact on every frame.
    That externally confirms level 15 needs no reject.
  - `qmon_176x144` (`--enable-qm=1`, levels 5 and 7) must reject. Each frame counts as a known gap
    only if drishti refused it with the unsupported-feature error. A frame decoded wrong is
    REGRESSED, and one decoded right fails with "promote to hard", for when 0.8.4 lands.
  - Each case proves its property through `vector-probe`.
- **Unit tests:** a KAT over the condition (each plane, mono vs chroma, CodedLossless, the flat level);
  the decoder reject; and a level-15 control that still decodes.
- **Mutation-verified, 5 mutations, all red:**
  - the reject removed (the unit suite; on the stream it becomes the 4/4 silent mis-decode above);
  - CodedLossless not exempted;
  - level 15 treated as a matrix (unit suites, and the qm15 stream 4/4);
  - chroma levels checked on a mono stream;
  - only luma checked.

**Gates:** 38 suites, **30,723** assertions (+11); 7,410 fuzz; bench; vet; lint; fmt-check;
version-check; `distlib --check`.

### Added — 0.8.2 bite 6: the last two segment features (`SEG_LVL_ALT_LF`, `SEG_LVL_SKIP`); segmentation gates nothing

Every segment feature is now applied, so `av1_seg_supported` is gone and segmentation is no longer a
reject of any kind. The two features it still rejected were parsed but not applied, so without the
gate they would have mis-decoded silently:
- **`SEG_LVL_ALT_LF_Y_V + i`, the per-segment deblock level** (7.14.5 step 3). `av1_lf_strength`
  takes the edge's segment, `SegmentIds[row][col]` (7.14.4). That is the per-block stamp, since the
  deblock runs before the 7.4 step-7 copy. The add sits between the clipped `baseFilterLevel` and
  the ref/mode deltas, so nShift sees the segment-adjusted level. The zero-level fallback re-derives
  the level at the previous block with that block's own segment. `i` selects both
  `loop_filter_level[i]` and the feature, so U and V use their own feature on both passes. This
  matches libaom `av1_get_filter_level` / `seg_lvl_lf_lut`.
- **`SEG_LVL_SKIP`'s skip force** (5.11.11): `SegIdPreSkip && seg_feature_active(SEG_LVL_SKIP)` makes
  skip = 1 with no symbol. `av1_read_skip_seg` / `av1_write_skip_seg` apply it on all four paths
  (intra and inter, decode and encode). The writer refuses with `DR_ERR_BOUNDS` a plan with skip = 0 in
  such a segment. `read_skip` was the only one of the spec's four SEG_LVL_SKIP sites still missing:
  `read_skip_mode`, the GLOBALMV force and `read_ref_frames` were already in.

Also:
- **Six undersized test fixtures fixed.** Four frame headers were `alloc(1200)` without a memset,
  against `AV1FH_SIZE` 3712, and two sequence records were `alloc(256)` against 896. The deblocker
  now reads `FeatureEnabled` at offset 1632, past such a header's end.
- **Found and filed, not fixed (roadmap 0.8.4):** quantizer matrices. `using_qmatrix` is parsed and
  ignored, and `av1_fh_using_qmatrix` has no caller. So an `--enable-qm=1` stream is a silent
  mis-decode, not a reject. Its per-segment `SegQMLevel` is the last segmentation-dependent behaviour
  drishti does not apply.

Evidence:
- **Conformance, 138 / 0 / 0 / 0 (was 114).** Three new committed reproducers,
  `tests/repro/roi-skip-{96x64,176x144,160x136}` (8 frames, 4.5–6 KB each), run without libaom. libaom's
  realtime ROI map (`AOME_SET_ROI_MAP`, speed 8, `skip[1] = 1`) enables SEG_LVL_SKIP plus all four
  ALT_LF features (data -63) on segment 1 of every inter frame. That encoder path is API-only, so the
  streams were made once with a scratch libaom program; dav1d agreed with aomdec on every frame.
  Before this bite all three rejected.
- **What those streams cannot prove.** An instrumented scratch decoder showed that **libaom codes no
  block into the SKIP segment**, at any geometry tried (up to 352x288, with whole superblocks inside
  the ROI square). They witness the frame-level config: SegIdPreSkip inter frames, the segment read
  before skip with LastActiveSegId 1, and no reject. The block-level skip force and the ALT_LF level
  are unit-witnessed only. libaom's other producer, the static-segmentation speed feature, is never
  switched on, and SVT-AV1 and rav1e write neither feature.
- **Unit tests:**
  - **ALT_LF KATs** on all four features with distinct data: the per-plane / per-pass feature
    choice, both clips, the clip of `baseFilterLevel` before the add, nShift after it, and an
    inactive segment or segmentation off.
  - **A whole-pipeline deblock witness** through `av1_apply_loop_filters`. It checks that "level 10
    by segment" filters like "level 10 by base", that both sides at level 0 leave the edge
    unfiltered, and that the fallback takes the previous block's segment.
  - **The forced skip:** a KAT showing it consumes nothing; a round trip through each lane's
    dispatcher with a marker (the inter one also checks the GLOBALMV / LAST force); and the writers'
    refusals.

**Mutation-verified**, 12 mutations in an isolated copy of the tree, every source file restored
byte-exact. All twelve go red in the unit suites, and all twelve stay green on the external streams,
for the reason above:

| Mutation | Suites |
|---|---|
| the ALT_LF level step dropped; the deblocker reads segment 0 everywhere | red |
| the zero-level fallback reuses the current block's segment | red |
| the feature index ignores the plane; the segment add is not clipped | red |
| the decoder's skip force dropped; the inter / intra decode lane forces on segment 0 / passes no header | red |
| the writer codes a forced skip anyway; the intra / inter writer forces on segment 0 | red |
| the force tests SEG_LVL_GLOBALMV instead of SEG_LVL_SKIP | red |

**Gates:** 38 suites, **30,712** assertions (+20); 7,410 fuzz; bench; vet; lint; fmt-check;
version-check; `distlib --check`. `make conformance` is **138 matched / 0 / 0 / 0 skipped** (was 114).

### Added — 0.8.2 bite 5: temporal and copied segmentation (`load_previous`, `PrevSegmentIds`, `seg_id_predicted`)

Every segmentation map config now decodes: the spatial read, the temporal read (`temporal_update` 1),
the copied map (`update_map` 0) and inherited feature data (`update_data` 0). The last three rejected
until now, and stock encoders write all three:
- libaom's variance and complexity AQ copy the map on every other inter frame of a longer run;
- libaom's realtime cyclic refresh codes `seg_id_predicted`;
- rav1e inherits its keyframe's segment features on every inter frame.

**All of them now decode bit-exact on every frame against aomdec, with dav1d agreeing, and seven such
streams from three encoders are hard gates in `make conformance`.**

Spec-literal from the AV1 spec text: `load_previous`, `setup_past_independence` and
`load_previous_segment_ids` (5.9.2 semantics), `segmentation_params` (5.9.14), `inter_segment_id` /
`get_segment_id` (5.11.10), the `seg_id_predicted` CDF and context (8.3.2, additional tables), 7.4
step 7, and the 7.20 / 7.21 saves and loads. Cross-checked against libaom `decodemv.c`
(`read_inter_segment_id`), `decodeframe.c` (`last_frame_seg_map`) and `entropymode.c`.

What changed:
- **`load_previous` in the header (`av1_frame_past_state`)**, at the spec's position after
  `disable_frame_end_update_cdf`. It loads FeatureEnabled / FeatureData and the loop-filter ref and mode
  deltas from `ref_frame_idx[primary_ref_frame]`, or runs `setup_past_independence` for
  PRIMARY_REF_NONE. **This also fixes a silent loop-filter bug:** `loop_filter_params` reset the
  deltas to their defaults on every frame, so a frame that inherited non-default deltas without
  re-coding them deblocked with the wrong strength. The defaults are now written only where the spec
  writes them, in the `CodedLossless` / `allow_intrabc` branch.
- **A segmentation-off frame zeroes its features explicitly** (5.9.14's else branch). The header's
  memset no longer covers it, since `load_previous` runs first.
- **The per-slot save (7.20)**: `AV1REF` grows to 13,120 bytes. Each refreshed slot saves its
  FeatureEnabled / FeatureData, its lf deltas and a `SavedSegmentIds` map pointer. A show_existing
  KEY_FRAME loads the shown slot's values (7.21) and re-saves them, map included, into every slot.
- **`PrevSegmentIds` (`av1_frame_prev_segids`)**: the primary reference's saved map, used only when
  segmentation is on and `RefMiCols` / `RefMiRows` match; otherwise all zero. Each tile carries it
  in a new `Av1SegCtx`, with the two `seg_id_predicted` context strips. The strips are
  frame-absolute and cleared by `clear_above_context` / `clear_left_context`.
- **`inter_segment_id` transcribed branch for branch, on both lanes.** `inter_segment_id(1)` is now
  called unconditionally, as in the spec, so a copied map hands its predicted id to `skip_mode`. A
  skip block takes the spatial prediction and zeroes the strips. A temporal frame reads
  `seg_id_predicted`. The encoder writes `seg_id_predicted` = 1 exactly when the plan's id equals the
  prediction (libaom's rule), and refuses with `DR_ERR_BOUNDS` any id the bitstream cannot carry.
- **The frame-end map save folds in 7.4 step 7**: a frame that kept its map saves `PrevSegmentIds`
  itself, not the per-block minimums its decode stamped. Those minimums are what its own deblocker
  reads, since step 7 runs after the loop filter.
- **`Default_Segment_Id_Predicted_Cdf`** (three `{128 * 128, 32768, 0}` rows) sits at the end of the
  non-coeff blob, @1905. `AV1_NCDF_N` grows 1905 -> 1914 and the cross-frame bundle 7274 -> 7283; both
  layouts are pinned as literals.
- **`av1_seg_supported` now gates only what drishti parses but does not apply.** That is
  `SEG_LVL_ALT_LF_Y_V + i` (the per-segment deblock level, 7.14.4) and `SEG_LVL_SKIP` (`read_skip` does
  not force skip, 5.11.11). Both used to mis-decode silently, and now REJECT. No libaom AQ mode tried
  enables either; both remain 0.8.2 items.

Evidence:
- **Conformance, 114 / 0 / 0 / 0 (was 63):**
  - the variance and complexity AQ cases run 6 frames instead of 3, frames 3, 4 and 6 copying the map;
  - a new temporal section of three realtime cyclic-refresh streams (352x288, 160x136, 200x104), 9
    frames each, with up to three `temporal_update` frames per stream;
  - a new other-encoders section, the first non-libaom streams in the gate: **rav1e**, whose inter
    frames all inherit the keyframe's ALT_Q features (-5 / -3 / 2 / 14 / 25) over hundreds of non-skip
    blocks, and **SVT-AV1** variance AQ. Both are judged against aomdec with the dav1d guard.
  Each case proves its property through `vector-probe`: a copied map, a temporal frame, or a
  non-empty INHERITED feature set. Each guard was seen to refuse a stream without that property.
- **`vector-probe` now runs the 7.20 header update after every frame.** It used to parse every header
  against an empty ref state, so `load_previous`, `frame_size_with_refs` and the order hints all read
  zeros. It also prints `segmentation_active_mask`, the segments with any enabled feature after
  `load_previous`.
- **Sweep, outside the gate:** 27 realtime streams (3 geometries x 3 bitrates x 3 speeds) and a
  lag-19 variance-AQ run, every frame bit-exact.
- **Unit tests:**
  - `load_previous` through real parsed headers: a keyframe saves non-default features and deltas;
    then inherit, segmentation-off and PRIMARY_REF_NONE frames follow, and a show_existing KEY
    re-saves into every slot;
  - the `PrevSegmentIds` lookup (slot selection, both dims checks);
  - `get_segment_id` against a hand oracle, including the frame-edge clip;
  - the context strips and their clears;
  - temporal and copied round trips, the SegIdPreSkip path, and the encoder's refusals;
  - the gate over all eight features;
  - the frame-path copied-map witness, the strip clears, and the CodedLossless deltas (see below).

**What the external streams can and cannot prove.** An instrumented scratch decoder showed that
libaom's segmentation inheritance is trivial in every config tried:
- its copied maps inherit an all-zero or feature-less map, so every block is segment 0;
- its realtime encoder codes `seg_id_predicted` = 0 on every block, always in context 0. libaom's
  `write_inter_segment_id` writes `mbmi->seg_id_predicted`, which its encoder only ever zeroes
  (`bitstream.c`).

So a decoder that ignored `PrevSegmentIds` entirely still decodes every libaom stream bit-exact.
rav1e is what witnesses `load_previous` externally. The p = 1 path, contexts 1 and 2, and the context
strips are witnessed by unit tests only: a spec-literal transcription, cross-checked against libaom's
decoder.

**Mutation-verified**, 25 mutations in an isolated copy of the tree, every source file restored
byte-exact:

| Mutation | Unit suites | External streams |
|---|---|---|
| `load_previous` never loads | red | red (rav1e, 8/9 frames) |
| 7.20 does not save FeatureData | red | red (rav1e, 8/9) |
| a seg-off frame keeps the loaded features; lf deltas reset every frame (the old bug); show_existing KEY skips the 7.21 load / the map re-save | red | green |
| `PrevSegmentIds`: dims check dropped; slot indexed by `primary_ref_frame` | red | green |
| frame end saves the stamped map (7.4 step 7 dropped); the driver attaches an all-zero map | red | green |
| `get_segment_id`: top-left entry instead of the minimum; no column clip | red | green |
| `seg_id_predicted` context always 0; skip path leaves the strips; either clear leaves its strip | red | green (every libaom read is context 0) |
| decoder inverts `seg_id_predicted`; always stores 1; ignores `temporal_update` | red | red (all 3 temporal streams) |
| the predicted-CDF value | red | red |
| the predicted-CDF stride | red | green |
| post-skip `inter_segment_id` sees skip = 0 | red | red (all six) |
| a copied map yields 0, not the prediction | red | green |
| the lossless branch keeps the loaded deltas | red | green |
| the gate admits SEG_LVL_ALT_LF | red | green |

The first run left five of these green in BOTH layers: the frame-end save, the driver attach, both
strip clears, and the lossless-branch deltas. The KATs tested the helpers, not that the frame driver
and the tile clears call them. Three tests close them:
- a frame-path copied-map witness, where `PrevSegmentIds` differs inside the block footprint, so the
  stamp and the saved map differ;
- the tile clear-context test, extended to the segmentation strips;
- a CodedLossless inter header parsed after non-default deltas.

**Gates:** 38 suites, **30,692** assertions (+145); 7,410 fuzz; bench; vet; lint; fmt-check;
version-check; `distlib --check`. `make conformance` is **114 matched / 0 / 0 / 0 skipped** (was 63).

### Fixed — 0.8.2 bite 4: an intra block in an inter frame read `tx_depth` with the wrong context

Filed in bite 3 as a "spatial-segmentation inter divergence", because it was found on the first
libaom segmentation stream ever checked (`--aq-mode=1 --cq-level=1`, frame 3 differs from aomdec,
dav1d agrees with aomdec). **It had nothing to do with segmentation.**

The two-sided symbol trace located it. libaom `inspect` logs `AOMSYM`, and drishti's matching
`DRSYM` trace lives in a scratch copy only. They parted at frame 3, symbol 12,219: the same value
from different CDFs, so a context. The symbols before it identify an intra block inside an inter
frame (`is_inter = 0`, `y_mode = V_PRED`, then its angle and uv mode), so filter-intra was not
allowed and the symbol was its `tx_depth`.

The defect:
- **The spec (9.3)** takes an **inter** neighbour's *block* width or height
  (`Block_Width[MiSizes[above]]`), and an intra neighbour's `get_above_tx_width`.
- **The intra fork** used `av1_tx_depth_ctx`, the keyframe form, which always takes the
  neighbour's tx width. That is right only when every neighbour is intra.
- **The trigger:** an inter neighbour whose transform is smaller than its block (here var-tx
  leaves), which gave the wrong context and desynced the next symbol.

The fix is `av1_tx_depth_ctx_inter`, on both the decode and encode intra-fork sites. It reuses the
existing `av1_get_above_tx_width` / `av1_get_left_tx_height`, which already read `IsInters` from the
shared MV grid. The keyframe lane keeps `av1_tx_depth_ctx`, since every keyframe neighbour is intra.

Evidence:
- **Conformance**: a new "segmentation on inter frames" section, with libaom variance AQ
  (`seg_aq1_cq1_f3`, the reproducer) and complexity AQ (`seg_aq2_cq20_f3`). Every frame is
  bit-exact, and dav1d agrees with aomdec on both. Each case proves that an inter frame carries
  segmentation, and the guard was seen to fire: cyclic refresh at these settings never segments an
  inter frame, and its case was refused.
- **Unit tests**:
  - context KATs with the neighbour placed where the two forms disagree (an inter 32x32 block with
    TX_8X8), above and left poisoned separately;
  - an end-to-end witness: a var-tx inter block beside a skip intra block, with CDF adaptation on.
    The `Tx32x32` row for context 1 must adapt, **on the encoder and on the decoder**.

**Mutation-verified**, every source file restored byte-exact:

| Mutation | Unit suites | libaom stream |
|---|---|---|
| fix reverted on both sides (keyframe context) | red | red |
| fix reverted on the decode side only | red | red |
| fix reverted on the encode side only | red | — (decode-only gate) |
| above: inter branch dropped | red | green (the stream has no above case) |
| left: inter branch dropped | red | red |
| block width used for intra neighbours too | red | red |

The first run left the suites green on the first two and the encode-only revert. The KAT tested the
function, not that the intra fork calls it, and a writer on the wrong CDF row can still produce a
stream the reader decodes. The end-to-end witness closes both: the decode-side and encode-side
counters.

Also characterised, not fixed: the 160x136 `--lag-in-frames=19` frame-3 divergence (roadmap 0.8.3).
Its symbol stream matches libaom exactly, and the difference is chroma-only, 1 LSB, in the last five
chroma rows, a reconstruction difference at the `MiRows % 4 == 2` geometry. Longer libaom AQ runs
also showed that libaom writes `update_map` 0 / `update_data` 0 (a copied segment map) on alternate
inter frames, which drishti rejects cleanly. That is the temporal-segmentation item, next in 0.8.2.

**Gates:** 38 suites, **30,547** assertions (+13); 7,410 fuzz; bench; vet; lint; fmt-check;
version-check; `distlib --check`. `make conformance` is **63 matched / 0 / 0 / 0 skipped** (was 57).

### Added — 0.8.2 bite 3: block-level lossless from `LosslessArray[segment_id]`, both lanes

A frame whose segments are partly lossless and partly lossy now decodes. Until now
`av1_seg_supported` refused that frame, and every block derived its lossless flag as
`base_q == 0`. That shortcut would have decoded a libaom variance-AQ keyframe (`base_q_idx` 0,
lossy segments raised by positive ALT_Q) entirely lossless. **libaom mixed-lossless streams now
decode bit-exact against aomdec on every frame**, with dav1d agreeing with aomdec on each, and
three are hard gates in `make conformance`.

Spec-literal from the AV1 spec text: `LosslessArray` (5.9.2), `Lossless = LosslessArray[segment_id]`
(5.11.9 / 5.11.18), and its uses in `read_tx_size`, `read_block_tx_size`, `residual`,
`compute_tx_type`, the inverse transform and the CfL CDF selection (9.3). Cross-checked against
libaom `decodeframe.c` and `av1_loopfilter.c`.

What changed:
- **`LosslessArray` is one bitmask per frame** (`av1_fh_lossless_mask`; bit s = segment s), built from
  a single per-segment rule (`av1_fh_seg_lossless`) that `CodedLossless` now shares. The rule keeps
  the five `DeltaQ*` terms: `base_q_idx` 0 with `DeltaQYDc != 0` is a **lossy** frame, which the old
  shortcut also got wrong.
- **One per-block derivation, `av1_tile_block_setup`**, runs right after mode info on all four paths
  (intra / inter × decode / encode). It sets the dequant qindex, `Lossless`, and the tx-type read gate.
- **The tx-type read gate is now per segment**: `segmentation_enabled ? get_qindex(1, segment_id) :
  base_q_idx`, the spec's condition, not `Lossless`. A lossless segment in a lossy frame used to read
  a tx-type symbol the stream does not carry.
- **The mode-info functions take `LosslessArray` as a mask** and resolve it for the block's segment
  themselves, because CfL's CDF choice needs `Lossless` before they return. An old caller's 0/1 is
  exactly the mask for segment 0.
- **All 13 per-block `base_q == 0` / `qindex == 0` proxies** on the inter lane now read the per-block
  value: tx size, var-tx, `LoopfilterTxSizes`, the residual variants, the reconstruct, and the intra
  fork on both directions.
- **The "lossless-boundary-crossing" reject is gone** from `av1_seg_supported`. `vector-probe` prints
  the mask.

Evidence:
- **Conformance**: three libaom `--aq-mode=1 --cq-level=0` streams, all frames bit-exact. They are
  352x288 at both superblock sizes, and an odd-MI 160x136; their keyframe masks are 7 / 7 / 15.
  Each case first proves its keyframe is mixed, and refuses a reference dav1d disagrees with.
- **Unit tests**:
  - `LosslessArray` KATs, including each `DeltaQ*` alone flipping base_q 0 to lossy, and ALT_Q
    clipping to 0;
  - `av1_tile_block_setup` KATs, including qindex 0 + `DeltaQYDc`: lossy, yet the tx-type gate is
    closed;
  - two lane witnesses, a skip block in a lossless segment of a lossy frame on the intra keyframe
    lane (through `av1_encode_block`) and on the inter lane (intra-in-inter, `TX_MODE_SELECT`). It
    consumes exactly and lands on TX_4X4, while the pre-0.8.2 cascade misreads the same stream.

**Mutation-verified.** Each mutation was run against the lossless unit suites and the three libaom
streams, and every source file was restored byte-exact afterwards:

| Mutation | Unit suites | libaom streams |
|---|---|---|
| per-block `Lossless` from `base_q` (ignores `LosslessArray`) | red | red, all frames |
| `LosslessArray` ignores the `DeltaQ*` terms | red | green (the streams' deltas are 0) |
| setup drops the `segment_id` shift | red | red, all frames |
| tx-type gate always `base_q` | red | red, all frames |
| mode info drops the shift (CfL dispatch) | red | red |
| intra encode lane skips the per-block setup | red | green (decode-only gate) |
| inter decode sets only the qindex | red | green (the streams' inter frames are all-lossless) |
| frame driver never attaches `LosslessArray` | red | red, all frames |
| the lossless-crossing reject restored | red | red, all frames |
| intra decode tx size from `base_q` | red | red, all frames |
| intra residual tx-type gate from `base_q` | red | red, all frames |

The first run caught three of these through the libaom streams only: the CfL dispatch, the driver,
and the residual gate. A unit witness was added for each and seen to fail: a `uv_mode`
adaptation-counter check on a lossless-segment block, a frame-driver decode of a mixed-lossless
keyframe, and the residual's gate qindex. CI, which has no libaom, now catches all eleven. Both new
conformance guards were seen to fire: a non-mixed encode (`--cq-level=10`), and a reference dav1d
disagrees with (`--aq-mode=2`).

**Gates:** 38 suites, **30,534** assertions (+50); 7,410 fuzz; bench; vet; lint; fmt-check;
version-check; `distlib --check`. `make conformance` is **57 matched / 0 / 0 / 0 skipped** (was 48).

Not separately witnessed: the inter reconstruct's lossless now comes from `LosslessArray`, not
`qindex == 0`. They differ only for qindex 0 with a non-zero `DeltaQ*`, and no test or stream
exercises that on the inter lane.

Found, not fixed here:
- **A pre-existing spatial-segmentation inter defect.** libaom `--aq-mode=1 --cq-level=1` (no lossless
  segments) differs from aomdec on frame 3, with the 0.8.1 decoder too, while dav1d agrees with
  aomdec. No external stream had ever exercised segmentation: the generated corpus encodes
  `--aq-mode=0`. Filed in roadmap 0.8.2.
- **libaom 3.15.3's encoder writes non-conformant streams** at `--aq-mode=2 --cq-level=0`. dav1d 1.5.4
  and libaom 3.14.1 both reject them, and only its own aomdec accepts them. drishti decodes them
  without error rather than rejecting. Filed in roadmap 0.8.5: find what the two decoders detect.

### Added — 0.8.2 bite 2: per-superblock delta-q / delta-lf decode, both lanes

`delta_q_present` and `delta_lf_present` no longer reject. **libaom-encoded delta streams decode
bit-exact against `aomdec` on every frame, keyframes and inter frames alike**, at both
superblock sizes, with and without delta-lf. Three such cases are now hard gates in
`make conformance`.

Spec-literal from the AV1 spec text: 5.11.12 `read_delta_qindex`, 5.11.13 `read_delta_lf`, the
per-tile `CurrentQIndex` / `DeltaLF` resets (5.11.1 / 5.11.2), the per-superblock `ReadDeltas`,
the `DeltaLFs` store (5.11.5), `get_qindex` (7.12.2) and the 7.14.4 / 7.14.5 `deltaLF`.
Cross-checked against libaom `decodemv.c` and `av1_loopfilter.c`.

What changed:
- **The delta state is one `Av1DeltaCtx` per tile** (`av1_modeinfo.cyr`): the header fields,
  `CurrentQIndex`, `DeltaLF[4]` and `ReadDeltas`, plus an encode-only per-superblock plan. A null
  context is inert, and the frame driver attaches one only when `delta_q_present`. So a stream
  without deltas takes exactly the old path.
- **Read and write sit in both mode-info orders** at the spec's point: after `read_cdef`, before
  `is_inter` / `y_mode`. The intra pair reads the context off the tile. The inter pair gains a
  `dctx` parameter, and 6.7's arity check flagged all 21 old test calls.
- **Escape coding is the spec's**: a direct symbol for 0..2. `|v| = 3` goes through the escape,
  because the bias is `(1 << n) + 1`. The writer refuses `|v| > 512`, which is unrepresentable.
- **Clamps**: `CurrentQIndex` stays in `[1, 255]`, never 0, so a delta can't make a block
  lossless. `DeltaLF` stays in `[-63, 63]`.
- **Dequant uses `get_qindex(0, segment_id)`** through one helper on both lanes, the segment's
  `ALT_Q` included.
- **`DeltaLFs` are four frame-addressed grids**, written in `av1_block_write_grids` (the one
  funnel for every block on both lanes) and shared across tiles. The deblocker reads them at the
  same MI as `REF0S` / `YModes`, for both the block and the level-0 fallback.
- **The six delta CDF rows** are appended to the non-coeff blob (1875 → 1905): spec annex values,
  cross-checked against libaom. The blob length is named once (`AV1_NCDF_N`), and so are the
  cross-frame CDF bundle's offsets (`AV1CB_*`). Each had been a literal in up to seven places, and
  the bundle grew from 7244 to 7274 words.
- **`vector-probe`** reports the five delta fields instead of flagging them as reject gates.

Evidence:
- **Conformance**: the matrix below, every frame bit-exact against aomdec (dav1d agrees with
  aomdec on the first stream). Each case first proves through `vector-probe` that its stream
  carries `delta_q_present` (and `delta_lf_present`), so it cannot pass vacuously.
- **Unit tests, with known answers from the spec formulas, not the writer**:
  - the writer's raw fields read back one by one: 0, ±1, ±2, the escape boundary 3, 4, 5, −7, 512;
  - all 1025 values −512..512 round-trip with CDF adaptation, and ±513 are refused;
  - the clamps;
  - `frameLfCount` (1 / 4 / mono 2);
  - the closed gates consume nothing, checked by a marker;
  - the CDF dispatch: which row adapts;
  - the per-tile reset;
  - a tile-level decode against hand-derived state, where the skip 64x64 superblock's planned
    deltas must not apply;
  - frame-driver decode;
  - deblock pixel witnesses: deltaLF −6 un-filters an edge, the multi index, and the fallback at
    the previous block;
  - the qindex KATs;
  - absolute layout pins for the CDF rows and the bundle.

Not covered externally: libaom always writes `delta_lf_multi = 0`, so multi = 1 is witnessed by
the unit tests only.

**Mutation-verified.** Each mutation was run against the delta unit suites and against three
libaom delta streams scored against aomdec. Every source file was restored byte-exact afterwards.

| Mutation | Unit suites | libaom streams |
|---|---|---|
| `CurrentQIndex` never updated | red | red, all frames |
| dequant ignores `CurrentQIndex` | red | red, all frames |
| deblocker `deltaLF` forced 0 | red | red (delta-lf streams) |
| escape bias drops the `+1` | red | red, all frames |
| `ReadDeltas` never cleared | red | red, all frames |
| full-superblock skip gate removed | red | red |
| `ReadDeltas` never set per superblock | red | red, all frames |
| `DeltaLFs` never stored | red | red (delta-lf streams) |
| `delta_q_res` shift ignored | red | red, all frames |
| per-tile reset skipped | red | green (single-tile streams) |
| fallback reads the current block's `deltaLF` | red | red |
| `delta_lf_multi` index fixed at 0 | red | green (libaom writes multi = 0) |
| frame driver never attaches the context | red | red, all frames |

The two the streams cannot see are exactly the two libaom cannot exercise, and the unit tests
catch both. The "stream carries no deltas" guard was seen to fire: an encode with
`--deltaq-mode=0` fails all three cases.

**Gates:** 38 suites, **30,484** assertions (+183); 7,410 fuzz; bench; vet; lint; fmt-check;
version-check; `distlib --check`. `make conformance` is **48 matched / 0 known-gap /
0 regressed / 0 skipped** (was 33).

Found, not fixed here:
- **A pre-existing inter defect at an odd-MI geometry.** At 160x136 with lookahead
  (`--lag-in-frames=19`), frame 3 differs from aomdec with deltas OFF too. It belongs to 0.8.3
  (real GOPs × the geometry matrix).
- **`AV1TILE_REF0S` is not shared across tiles** (missing from `av1_tile_share_grids`) and not
  initialised in `av1_tile_new`. A multi-tile inter frame that passes the existing gates would
  store through an uninitialised pointer. Today's aomenc multi-tile streams reject earlier, at the
  context-update-tile gate. Belongs to 0.8.3 (multi-tile inter frames).
- **`av1_lf_strength` still omits 7.14.5 step 3**, the segment `SEG_LVL_ALT_LF` add (roadmap.md 0.8.2).

### Fixed — 0.8.2 bite 1: the conformance gate no longer scores a non-run as a pass

`scripts/conformance.sh` had six ways to report green for a case that never ran, or never ran
fresh. Each was confirmed by mutation against the pre-bite harness:

| Mutation | Before | After |
|---|---|---|
| a committed `tests/repro` fixture missing | exit 0, "OK", matched 32; the case vanished without a word | exit 1, `FIXTURE MISSING` |
| every published-vector fetch fails | exit 0, "OK"; 8 vectors "(unavailable — skipped)", counted nowhere | exit 2, `skipped=8`, each named |
| `aomenc` fails on every call | `kf_only`, all five `seq_filters` frames and both `sbrepro` cases scored OK **from the previous run's streams** | exit 1, all 9 `SETUP FAILED` |
| the decoder driver demuxes only 3 frames | `seq_filters` frames 4–5 silently unscored | f4/f5 `REGRESSED(reject)` |
| the cached generated source is short (3 of 5 frames) | exit 0, "OK", three frames scored | the source is regenerated; all frames run |
| libaom not on PATH | exit 0, matched 8, no skip count, no verdict line | exit 2, `skipped=17`, each named |

What changed:
- **Every case ends in one of three states**: scored, skipped, or REGRESSED. A case that tried to
  run but could not be judged (missing fixture, no stream from `aomenc`, no reference from
  `aomdec`, a published `.md5` holding no md5, a reference with the wrong frame count) is
  REGRESSED.
- **Nothing is scored from a previous run.** Every stream, reference and output is deleted before
  the case produces it, through one `run_drishti` helper.
- **The frames to score come from the reference decode**, not from drishti's own demux count, and
  the reference must hold exactly the frames the encode asked for.
- **Caches are written atomically.** The generated source and the downloaded vectors land under a
  `.part` name and move into place only when complete. A source of the wrong size is regenerated.
- **`skipped=` is counted and named.** The libaom-dependent cases are declared once
  (`GEN_CASES` / `ODDMI_CASES` / `SB_CASES` / `PUBLISHED`), and the skip path counts those lists.
  A self-check fails the run if `GEN_CASES` falls out of step with the `check` calls.
- **New exit codes:** 0 = every case ran and matched, 1 = regression or unjudgeable case,
  2 = skipped. A partial run is no longer a pass by default; `CONFORMANCE_ALLOW_SKIP=1` accepts one
  explicitly (exit 0, still printed INCOMPLETE). `CONFORMANCE_STRICT=1` is accepted, and is now the
  default behaviour.
- **New `CONFORMANCE_AOM_BASE`** overrides the vector mirror.

Two new checks were seen to fail: a corrupt published md5 → exit 1, and `GEN_CASES` out of step →
exit 1. A clean run is unchanged: **33 matched / 0 known-gap / 0 regressed / 0 skipped**, exit 0.
CI does not run `make conformance`, so CI is unaffected.

### Changed — roadmap re-planned: AV1 closes in 0.8.x, in a dozen releases

- **Why:** the AV1 plan of record (14 releases, 0.7.129 → 0.7.142) lost its release numbers to
  four toolchain cuts (0.7.130, 0.7.131, 0.8.0, 0.8.1) before any of its open batches shipped.
- **The 13 open releases are consolidated into ten batches, 0.8.2 → 0.8.11.** Four close decode
  (0.8.2–0.8.5), and six build the encoder (0.8.6–0.8.11). The 0.8.x line is capped at a dozen
  releases, 0.8.0–0.8.11.
- **Merged:**
  - the real-GOP and geometry/format-matrix batches (now 0.8.3);
  - screen content with film grain, scalability and large-scale tile (now 0.8.4);
  - round-trip clean with the line close (now 0.8.11).
- **Moved up to 0.8.2:** conformance-harness hardening and the cdef fill-loop bounds, because
  every later outcome is measured by the gate.
- **Moved to 0.8.6, where the encoder first runs:** encode-lane 128-SB coverage.
- **Added to 0.8.5:** settle the warp `LS_MAT` accumulator clamp against the instrumented libaom.
  The 0.7.x log had left it "for the conformance era".
- **Every later arc moves one minor:** H.264 0.9.x, H.265 0.10.x, VP8/VP9 0.11.x, audit 0.12.x,
  freeze/docs 0.13.x, each batched.
- **New roadmap section, *How releases are cut*:**
  - a release is a batch with one outcome;
  - AV1's close-out is capped at a dozen, and going past it is the user's call.
- **Kept readable:** the 0.7.x build log moved verbatim to an appendix. The retired-code legend
  and an old-to-new release mapping stay, so older references still resolve.
- **Retired:** the "Moving the cyrius pin to 6.6.5 / 6.6.6" sections, obsolete at pin 6.7.18.
  Their one live caution (CI must be able to write `cyrius.lock`) moves to § Toolchain.
- **Cross-references retargeted** to the new numbers: `src/av1_deblock.cyr`, `src/av1_mv.cyr`,
  `src/h264_ps.cyr` (×3), `src/vp9.cyr`, `docs/sources.md`, the README, and `state.md`'s arc
  summary and handoff block. ADR 0001 gains a dated amendment. All the source edits are
  comment-only, and the smoke binary is byte-identical.
- **README status paragraph corrected.** It still said no inter frame decodes and conformance had
  not started, both false since 0.7.119–0.7.129.

## [0.8.1] - 2026-11-13

Toolchain patch: **cyrius 6.7.9 → 6.7.18**, with `lib/` re-synced to the 6.7.18
bundled snapshot. No decoder logic changed, and no source change was needed.
`drishti_version()` returns **8001**. **Every gate is green**: all **30,301
assertions** across 38 suites, **7,410** fuzz assertions, bench, `vet`, `lint`,
`fmt-check`, `version-check`, `distlib --check`, all three programs building,
and `make conformance` (strict) at **33 matched / 0 known-gap / 0 regressed**.

### Changed — cyrius 6.7.9 → 6.7.18

- `cyrius.cyml [package].cyrius` = `6.7.18`.
- Smoke binary: 1,258,216 → **1,258,240 bytes**.
- **A moved pin now hard-stops the build** when `lib/` still holds the old
  snapshot's files. The first 6.7.18 `cyrius build` refused, naming 48 files,
  and left `cyrius.lock` untouched. Under 6.7.9 the same situation was only a
  warning plus a lock rewrite.
- Because the lock was untouched, the fix the tool names (plain
  `cyrius lib sync --full`) was enough. **`--relock` was not needed this time**,
  unlike 0.7.131 and 0.8.0.

### Changed — `lib/` re-synced to the 6.7.18 bundled versions

`cyrius lib sync --full`. `lib/` is byte-identical to
`~/.cyrius/versions/6.7.18/lib` (107 entries, 113 `.cyr` files, none added or
removed, 66 changed), and `cyrius deps --verify` reports 113 verified, 0 failed.

Eight of the twelve undeclared bundles moved: bayan 1.5.13→1.11.1, sakshi
2.5.8→2.5.10, sigil 3.13.11→3.13.15, sandhi 1.10.9→1.13.7, yukti
2.3.16→2.3.18, patra 1.16.0→1.16.6, sankoch 2.8.3→2.8.9, yantra
1.0.10→1.0.11. ganita, niyama, vani and mabda are byte-unchanged.

**The bundles are still inert.** With no pre-sync build possible, the check is
different from last time: in a throwaway copy, all twelve were dropped the way
the tool suggests (`rm <file> && cyrius deps`), and the smoke binary came out
byte-identical to the full-`lib/` build.

## [0.8.0] - 2026-11-13

Toolchain release: **cyrius 6.6.20 → 6.7.9**, the 6.7.x language minor, with
`lib/` re-synced to the 6.7.9 bundled snapshot. No decoder logic changed. The
toolchain needed no source change; the one API change is a **widened
`drishti_version()` packing** (below). **Every gate is green**: all **30,301
assertions** across 38 suites, **7,410** fuzz assertions, bench, `vet`, `lint`,
`fmt-check`, `version-check`, `distlib --check`, and `make conformance`
(strict) at **33 matched / 0 known-gap / 0 regressed**.

### Changed — cyrius 6.6.20 → 6.7.9

- `cyrius.cyml [package].cyrius` = `6.7.9`.
- 6.7.0–6.7.9 add traits and `dyn`, `const` / `const fn`, `bool` / `true` /
  `false`, `elif` and if-expressions, `loop` / `do … while`, compound
  assignment, tuples, and default and named arguments. drishti uses none of
  them, and none of its identifiers collide with the new reserved words.
- **A wrong argument count is now a HARD compile error**, for forward and
  backward calls alike (verified with a small probe). The whole tree builds
  clean: all three programs (smoke, conformance, vector-probe) and all 38 `.tcyr`, 2 `.fcyr` and
  1 `.bcyr` harnesses. That is the first proof that every call site's arity is
  right. CLAUDE.md's "a wrong ARG COUNT does not hard-fail" is corrected.
- Duplicate `fn` names are still warn-only (last definition wins), so the
  `uniq -d` rule in CLAUDE.md stands.
- Smoke binary: 1,258,208 → **1,258,216 bytes**.

### Changed — `lib/` re-synced to the 6.7.9 bundled versions

Same procedure as 0.7.131: `cyrius lib sync --relock --full`. The first 6.7.9
build had relocked the declared stdlib under the new pin, so a plain `--full`
refused 52 rows. `lib/` is byte-identical to `~/.cyrius/versions/6.7.9/lib`
(107 entries, 113 `.cyr` files, none added or removed, 67 changed), and
`cyrius deps --verify` reports 113 verified, 0 failed. The twelve undeclared
bundles moved together: bayan 1.5.12→1.5.13, ganita 1.2.14→1.2.15, sakshi
2.5.7→2.5.8, niyama 1.0.13→1.1.0, sigil 3.13.10→3.13.11, sandhi
1.10.8→1.10.9, yukti 2.3.15→2.3.16, patra 1.15.2→1.16.0, vani 1.2.9→1.2.10,
mabda 4.1.7→4.2.0, sankoch 2.8.1→2.8.3, yantra 1.0.8→1.0.10. The smoke binary
is byte-identical before and after the sync, because drishti reaches none of
them.

### Changed — `drishti_version()` packing widened (API)

**`drishti_version()` now returns `MAJOR*1000000 + MINOR*1000 + PATCH`**, each
component 0..999, so 0.8.0 returns **8000**.

- **Why:** the old `MAJOR*10000 + MINOR*100 + PATCH` overflowed once PATCH
  reached 100 at 0.7.100. 0.7.131 packed to 831, so 0.8.0 would have packed to
  800, going BACKWARDS, and a future 0.8.31 would have collided with 0.7.131.
- **Ordering holds across the change.** The old form's largest value ever was
  831, so every widened value from 0.8.0 on sits above every old one. A
  consumer's `>=` check stays correct across the switch.
- **Consumers:** tarang, jalwa and aethersafta (the ones checked out locally)
  never call `drishti_version()`. tazama was not available to check.

`tests/drishti.tcyr` pins 8000 as a hand-derived known answer, and adds an
assertion that the value sits above 831.

`scripts/version-check.sh` changes in three ways:
- It uses the new formula.
- It **refuses** any VERSION that is not `MAJOR.MINOR.PATCH` with each
  component 0..999, so the overflow cannot come back silently.
- It names its failure when it cannot read `return N;` after
  `fn drishti_version`. Before, the failed grep tripped `set -e` + pipefail,
  and the script exited 1 with **no message**.

Mutation-verified, each case restored byte-exact afterwards:

| Mutation | Gate | Suite |
|---|---|---|
| code returns the old 800 | FAILS | FAILS (2 asserts) |
| a reshaped `return (8000);` | FAILS and names it (the old gate: exit 1, silent) | — |
| VERSION `0.8.1000` | FAILS (range) | — |
| VERSION `0.8` | FAILS (shape) | — |

## [0.7.131] - 2026-11-13

Toolchain patch: **cyrius 6.6.2 → 6.6.20**, with `lib/` re-synced to the 6.6.20
bundled snapshot. No decoder logic changed. **Every gate is green**: all
**30,300 assertions** across 38 suites, **7,410** fuzz assertions, bench,
`vet`, `lint`, `fmt-check`, `version-check`, `distlib --check`, and
`make conformance` (strict) at **33 matched / 0 known-gap / 0 regressed**.

### Changed — cyrius 6.6.2 → 6.6.20

- `cyrius.cyml [package].cyrius` = `6.6.20`. The 6.6.x wrapper runs the
  pinned version exactly (`cyrius --version` → `6.6.20 / manifest-pin: 6.6.20`)
  rather than treating the pin as a minimum.
- The smoke binary grew from 1,227,584 to **1,258,208 bytes**. The growth comes
  from the new compiler plus the refreshed declared stdlib (not separated here).
  Under 6.6.20, the builds before and after the full `lib/` sync differ in
  exactly one byte, the packed version constant (830 → 831).

### Changed — `lib/` re-synced to the 6.6.20 bundled versions

`cyrius lib sync --relock --full` vendors the whole 6.6.20 snapshot. `lib/` is
now byte-identical to `~/.cyrius/versions/6.6.20/lib` (107 entries, 113 `.cyr`
files), and the "`./lib/` shadows version-pinned" build warning is gone. The
twelve undeclared bundles that 0.7.130 deliberately held back moved together:
bayan 1.2.1→1.5.12, ganita 1.0.4→1.2.14, sakshi 2.4.6→2.5.7, niyama
1.0.6→1.0.13, sigil 3.12.1→3.13.10, sandhi 1.9.3→1.10.8, yukti 2.2.10→2.3.15,
patra 1.12.12→1.15.2, vani 1.1.2→1.2.9, mabda 4.0.7→4.1.7, sankoch
2.7.5→2.8.1, yantra 1.0.1→1.0.8. Eight entries are new to the snapshot:
`alloc_cx`, `async_macos`, `boxed`, `hashseed`, `poison`, `thread_macos`,
`tls_hostid`, and the `unicode/` directory. This supersedes 0.7.130's "do not
run `--full`" note. drishti still reaches none of the undeclared bundles, so
the sync changed nothing in the compiled output.

`--relock` was needed because the first 6.6.20 `cyrius build` auto-ran `deps`.
That run created `cyrius.lock` (new with this toolchain) holding the pre-sync
rows under the new pin, and `lib sync` refused 70 files until relocked.
`cyrius deps --verify`: 113 verified, 0 failed.

### Added — tool-generated

- `cyrius.lock`: per-file sha256 of everything in `lib/`.
- `dist/drishti.deps`: a sidecar naming the bundle's stdlib leaves (`alloc`,
  `string`). `dist/drishti.cyr` now opens with the matching
  `include "lib/alloc.cyr"` / `include "lib/string.cyr"` lines, and `distlib`
  compile-verifies them. The bundle is regenerated at v0.7.131. It had still
  been stamped v0.7.129, because the 0.7.130 cut never re-ran `make dist`.

### Fixed — `make lint` green again (82 files)

- The 6.6.20 deferral linter matches "Deferred"/"DEFERRED" case-insensitively,
  which surfaced four comments. All four described work that has since landed,
  so the fix is the wording, not a roadmap stamp:
  `src/av1_mv.cyr` (the temporal scan "is DEFERRED": it is `av1_temporal_scan`,
  run since 0.7.129), `src/av1_intermode.cyr` ×2 (segment-id / `read_cdef` /
  the intra fork are wired; only non-spatial segmentation and delta-q/lf gate;
  the second hit was spec read-order wording, not a deferral), and
  `src/av1_modeinfo.cyr` (segment-id and `read_cdef` are read).
- Two lines over 120 columns in `src/av1_mv.cyr` were wrapped: a comment, and
  `av1_ls_product2`'s return expression, token for token. Both were already red at 0.7.130 under 6.6.2.
- Proof that these are comment/layout-only: the smoke binary is byte-identical
  before and after.

### Fixed — `make fmt-check` green again (whitespace-only reformat)

49 files failed 6.6.x's continuation-indent rule ("2 spaces per open paren, 4
also accepted"). The same 49 failed at 0.7.130 under 6.6.2, so the drift dates
from the 6.6.2 bump. `cyrius fmt` re-indented 937 continuation lines across
`src/` (30 modules), `programs/vector-probe.cyr` and 18 test suites.
- No line count changed, and `diff -w` against the pre-format tree is empty.
- **All 45 binaries are byte-identical** before and after: the 4 programs plus
  all 38 `.tcyr`, 2 `.fcyr` and 1 `.bcyr` harnesses. That also rules out a
  change hidden inside a string literal.
- The re-indent pushed one parameter continuation in `av1_mc_pred_compound`
  (`src/av1_mc.cyr`) past 120 columns; it is split onto one more line.

NB: in 6.6.x, `cyrius fmt <file>` **rewrites the file in place**. Use `--check`
or `--dry` to report only.

## [0.7.130] - 2026-09-10

Toolchain patch: **cyrius 6.4.78 → 6.6.2**. No decoder logic changed — all
**30,300 assertions** across 38 harnesses pass, both fuzz harnesses and the
benchmark are clean, and `programs/smoke.cyr` builds byte-identical at
1,227,584 bytes before and after.

### Changed — cyrius 6.4.78 → 6.6.2

Spans the `Result` / `Option` / `Either` **value form** (6.6.0), which returns
those types as a two-register `(tag, payload)` pair and deletes the `payload()`
accessor. drishti needed no source change: it calls neither `payload()` nor
`tagged_new()`, carries no `Result` propagation chains, and uses no `callptr`.
`cyrius deps` refreshed the 17 declared stdlib modules in `lib/` — `result.cyr`
among them.

### Note — 12 stale undeclared bundles in `lib/`

`cyrius build` reports twelve bundled libs older than the 6.6.2 snapshot:
bayan, ganita, sakshi, niyama, sigil, sandhi, yukti, patra, vani, mabda,
sankoch, yantra. drishti declares none of them and reaches none of them — the
smoke binary is byte-identical whether `lib/` holds all 99 committed files or
only the 22 the manifest declares — so this is dead weight, not a build input.
They are exactly the twelve folded stdlibs held back for the coordinated cyrius
6.6.3 pass; left alone deliberately so they move once, together. Do **not**
"fix" this with `cyrius lib sync --full`: that dumps the entire stdlib snapshot
into `lib/`, inflating it far past the manifest.


## [0.7.129] - 2026-07-26

### 0.7.129 — an inter frame decodes bit-exact vs aomdec (in progress)

- **`LoopfilterTxSizes` was stamped with the BLOCK's uniform transform size on a VAR-TX block.** A
  TX_MODE_SELECT inter block splits luma into transform leaves of DIFFERENT sizes, recorded per-4x4 in
  `InterTxSizes` by `read_var_tx_size` (5.11.37) — but `av1_inter_store_block` wrote a single
  `av1_get_tx_size(...)` across the whole footprint. 7.14.4 derives the filter width from
  `Min(tx of both sides)`, so at every INTERNAL transform edge drishti picked a WIDER filter than the
  reference and flattened pixels libaom left alone (the signature was a run of identical luma values where
  aomdec kept detail). Luma on a var-tx block now reads the per-leaf grid; chroma keeps the uniform size,
  since var-tx splits luma only.
  **THIS CLOSES THE LAST CONFORMANCE GAP: `make conformance` is 33 matched / 0 KNOWN-GAP / 0 regressed.**
  Every case in the gate — every published vector, every generated corpus frame, every committed
  reproducer, keyframes and inter frames alike — is bit-exact against libaom. `seq_filters` and
  `seq_nofilt` are promoted from keyframe-only to `all`.

- **THE WARP MODEL WAS BUILT WITH THE WRONG LEAST-SQUARES CONSTANTS — `LS_STEP` was 2 where the reference
  uses 8, and the accumulator downshift was 2 where it is 4.** `warpEstimation` (7.11.3.8) fits an affine
  model from the neighbour samples; with both constants wrong (and wrong TOGETHER, which is why the result
  stayed plausible) every warped block built a slightly different model from the SAME samples, so LOCALWARP
  blocks decoded within a pixel or two of the reference instead of bit-exact. libaom: `LS_STEP 8`,
  `LS_MAT_DOWN_BITS 2` -> shift `2 + 2` (`av1/common/warped_motion.c`).
  HOW IT WAS PINNED: an instrumented libaom printed `wmmat` and the shear params per 8x8 warp block next to
  drishti's on the same stream. `ix4`, `iy4`, the sample set, `np` and the block MV all matched exactly;
  only the model differed (`m2=63492 m3=-2067 m5=65560` vs libaom's `63440 / -2124 / 65564`), which located
  the fault in the fit rather than the samples or the kernel. With the constants corrected the two models
  are IDENTICAL field for field.
  **`scripts/refs/warp_estimation_ref.py` HAD THE SAME MISREADING.** The known-answers it generated agreed
  with the wrong decoder, so 43 assertions passed against wrong values for the whole warp arc — precisely
  the shared-derivation failure `docs/guides/verification.md` warns about, and the reason a spec-literal
  port is not sufficient on its own. The port is corrected first, the KATs regenerated FROM it, and libaom
  is what broke the tie.
  RESULT — `make conformance` 29 matched / 4 known-gap -> **32 matched / 1 known-gap / 0 regressed**:
    * `repro inter-6frame` — **ALL SIX frames bit-exact**, promoted to a hard gate (was 4 hard / 2 xfail).
    * `seq_nofilt` — **ALL FIVE frames bit-exact**, promoted from keyframe-only to `all`. With the loop
      filters out of the way this pins MC, the warp model, the residual and the entropy decode together.
    * `seq_filters` f5 — the last xfail, and it shrank from `Y=90/2 U=30/2 V=43/2` to `Y=16/2 U=0/0 V=0/0`:
      16 luma samples, chroma entirely clean. Since the same frame is bit-exact with the filters off, what
      remains is in CDEF or the deblocker, not in inter decode.

- **AN INTER FRAME NOW DECODES BIT-EXACT AGAINST `aomdec`, and the reproducer is committed.** With the
  temporal-scan gate, the deblocker reference/mode deltas and the CDF-counter reset all in, drishti's
  symbol stream for a 6-frame libaom encode is **IDENTICAL to libaom's for all 5,792 symbols** — verified
  by logging every `aom_read_symbol` on both sides and diffing (nsymbs, cdf0, value). The same stream went
  from **1 of 6 frames decoded to 6 of 6**, with frames 1-4 BIT-EXACT.
  STATED PRECISELY, because the headline is easy to overclaim: frames 1-3 of this stream are
  PIXEL-IDENTICAL — they are skip-only inter copies of the keyframe, so matching them proves only that a
  zero-MV copy works. **FRAME 4 is the one carrying distinct content, and it is bit-exact.** That is the
  real evidence. Frames 5 and 6 still differ (140 and 173 bytes, max |delta| 2 and 4).
  NEW GATE CASE: `tests/repro/inter-6frame.ivf` + per-frame `aomdec` MD5s, wired as `repro_seq` with
  frames 1-4 HARD and 5-6 xfail. Like the other committed reproducers it runs WITHOUT libaom, so the
  three fixes above cannot silently regress in a CI without the encoder. `make conformance` 25 matched /
  2 known-gap -> **29 matched / 4 known-gap / 0 regressed**.

- **A SAVED CDF BUNDLE CARRIED ITS ADAPTATION COUNTERS ACROSS FRAMES.** Every CDF row is
  `[c0 .. c(n-2), 32768, count]`, and `av1_cdf_update` reads `count` at `cdf[n]` to pick its adaptation
  rate (+1 past 15, +1 past 31). libaom zeroes every counter the instant it captures a frame context
  (`av1_reset_cdf_symbol_counters`, `av1/decoder/decodeframe.c`); drishti's 7.20 save copied them verbatim,
  so an inheriting frame began adapting at rate 5 where a conformant decoder uses 3. The CDFs then drift
  apart while every decoded VALUE still agrees — until a near-balanced symbol flips.
  MEASURED with a full symbol-stream diff against an instrumented libaom (every `aom_read_symbol` logged as
  `nsymbs, cdf0, value` on both sides): the first divergence moves from symbol **#4969 to #5308**, and
  drishti's symbol count for the reproducer goes **5460 -> 5792** against libaom's 5791. `make conformance`
  is unchanged at 25/2/0 — the corpus's inter cases are already xfail, so this shows up in the symbol
  stream rather than the gate.
  THE IMPLEMENTATION avoids duplicating ~30 row groups of offset arithmetic from the six families'
  accessors: `AV1_CDF_PROB_TOP` (32768) is the row terminator and can be neither a probability (strictly
  below the top) nor a counter (they saturate at 32), so the word after every 32768 is exactly a counter
  and the layout is self-describing.
  THE CONTRACT CHANGED, and `test_cdf_bundle_roundtrip`'s coeff-region check was asserting the old one —
  a bundle is no longer a verbatim copy. It now asserts the PROBABILITIES match verbatim, the counters are
  0, and (so the check cannot go vacuous) that the source tile really did hold non-zero counters. A second
  sweep covers the WHOLE bundle rather than the coeff region alone.
  MUTATIONS: 3 run, 2 red. The survivor shortens the reset loop by one word; it is inert because the
  bundle's final words are unused padding, so no counter sits at that boundary — recorded rather than
  papered over. **NOTE this was found, reverted, and re-landed:** it was first tried a few turns earlier,
  did not fix the then-current desync, and reddened the round-trip test, so it was reverted rather than
  landed unverified. The symbol-stream diff is what turned it from a plausible reading of libaom into a
  measured 339-symbol improvement.

- **THE DEBLOCKER FILTERED EVERY BLOCK OF EVERY FRAME AT THE INTRA LEVEL.** `av1_lf_edge`
  hardcoded `is_intra = 1` and called `av1_lf_strength(fh, plane, pass, AV1_INTRA_FRAME, 0, 0)`, so
  7.14.5's per-reference and per-mode filter-level deltas never reached the loop filter. `av1_lf_strength`
  had implemented them correctly since 0.7.28 — it was simply never handed a real reference or mode type.
  Empirically `loop_filter_delta_enabled` is 1 on every non-lossless frame of every corpus vector, and
  `setup_past_independence` defaults INTRA to +1 with GOLDEN/ALTREF at -1, so this was **wrong pixels on
  every inter block of ordinary video**, not a latent gap. Also fixed in the same edge: 7.14.2's
  `applyFilter` was missing its `prevSkip` / `prevIsIntra` terms, and 7.14.5's rule that a block resolving
  to level 0 re-derives its level at the PREVIOUS block (so an edge between a zero-level and a non-zero
  block still filters) was absent entirely.
  THE WIRING: `av1_deblock.cyr` is included BEFORE `av1_mv.cyr` in `main.cyr`, so it cannot reach the MV
  grid's `Av1MiRec` — a new frame-addressed `AV1TILE_REF0S` grid carries `RefFrame[0]` across that
  boundary. Only the inter store writes it: `INTRA_FRAME == 0 ==` the zero-init, so every intra block,
  including the intra fork inside an inter frame, is correct by default. `YModes` was already populated on
  both lanes, so `modeType` needed no new storage.
  MEASURED: `seq_filters` f5 `Y=100/4 U=34/2 V=55/5` -> `Y=90/2 U=30/2 V=43/2` — 189 differing samples to
  163, and **max |delta| 4/5 -> 2**. `seq_nofilt` f5 is BYTE-IDENTICAL, which is the built-in control: that
  case runs with the deblocker disabled, so a deblocker fix must not move it, and it doesn't.
  WITNESSES (four, all libaom-free): the reference delta reaching the level, the MODE delta reaching it,
  a skipped-inter block interior correctly NOT filtered, and the level-0 fallback to the previous block.
  The step height is chosen so the two levels DISAGREE ABOUT WHETHER TO FILTER AT ALL — a narrow filter's
  OUTPUT is level-independent, so only 7.14.6.2's mask can witness a level difference, and the first
  version of this witness was green against the old hardcode for exactly that reason.
  MUTATIONS: 5 run, **4 red**. The survivor is `prevSkip`/`prevIsIntra`, and it survives for a STRUCTURAL
  reason rather than a missing fixture: those terms are only consulted when `is_block_edge == 0`, which
  means the edge lies inside one block, so prev and current ARE the same block and the terms duplicate
  `skip`/`isIntra`. Transcribed for spec fidelity and documented as redundant at the site.

- **THE TEMPORAL MV SCAN NEVER RAN. `av1_mvctx_set_use_ref_frame_mvs` had ZERO CALLERS.** The frame header
  parsed `use_ref_frame_mvs`, and `av1_motion_field_estimation` dutifully built `MotionFieldMvs` for every
  frame that set it — but the per-block MV context never received the flag, so `AV1MVC_USE_RFMV` was always
  0 and `av1_temporal_scan` (7.10.2.5, landed 0.7.104) was dead code on every decoded frame. Same class of
  defect as the `av1_mvctx_set_signbias` zero-caller bug found in 0.7.120, in the same record.
  TWO SILENT CONSEQUENCES: temporal MV candidates never entered the candidate stack, and **ZeroMvContext
  stayed 0** where the scan sets it to 1 whenever the origin sample yields no candidate. The second one is
  what desynced the bitstream: a wrong ZeroMvContext selects the wrong `zero_mv` CDF ROW, the symbol still
  decodes to the same VALUE (both rows are heavily skewed toward 1), but it consumes a different arithmetic
  range — so the decoder state drifts silently and the first near-balanced symbol afterwards flips.
  MEASURED, with the per-frame instrument added earlier in this release:
  `seq_filters` f5 `Y=299/4 U=77/2 V=99/5` -> `Y=100/4 U=34/2 V=55/5`, `seq_nofilt` f5
  `Y=264/2 U=72/2 V=85/4` -> `Y=73/2 U=28/2 V=44/2` — 475 differing samples down to 189, and 421 down to
  145 with max |delta| 4 -> 2. On a 6-frame `--max-partition-size=16` reproducer the decode goes from 1/6
  frames to 2/6 (the first previously-desyncing frame now decodes).
  HOW IT WAS FOUND, because the method is the transferable part: libaom was built from source into `ref/`
  with `CONFIG_INSPECTION=1 -DCONFIG_ACCOUNTING=1` and then PATCHED to print the context and CDF it uses at
  each `read_inter_mode`. Diffing that against drishti's showed `newmv_ctx` and the CDF agreeing exactly
  (libaom stores the inverse form — 32768 - 24035 = 8733 — which is not a discrepancy) while `zero_ctx`
  read 1 in libaom and 0 in drishti. No amount of reading drishti's own output could have shown that; every
  hypothesis derived from drishti-only traces this session was wrong.
  STILL OPEN: the remaining divergence (189/145 samples) and the frames that still desync later in the
  reproducer — the temporal candidates now enter the stack, so the next question is whether their VALUES
  are right, not whether they exist.

- **`av1_reset_block_context` gated on `skip` on the inter lane (5.11.5) — spec alignment, and the standing
  E2c hypothesis is REFUTED.** Both inter-lane call sites (`av1_decode_block_inter` and its encode mirror)
  called it UNCONDITIONALLY where the spec says `if (skip) reset_block_context(bw4, bh4)`. The intra lane
  always had the gate. It was filed by review as the prime suspect for the inter entropy desync, on the
  reasoning that zeroing the above/left coefficient contexts for a NON-skip block would feed the next
  block's `all_zero`/`dc_sign` CDFs the wrong context. **That reasoning is wrong, and measuring it is what
  showed why:** the reset runs BEFORE the residual, and for a non-skip block `av1_coeffs_decode` rewrites
  every context cell the reset zeroed — so the unconditional call was redundant, not harmful. Evidence:
  conformance deltas are BYTE-IDENTICAL either way (`seq_filters` f5 stays `Y=299/4 U=77/2 V=99/5`), and
  reverting the gate leaves all 30,288 suite assertions green. Kept anyway — the spec has it, the intra
  lane has it, and it stops a future reader assuming the lanes differ — but recorded plainly as
  **output-neutral and unwitnessed**, not as a fix. Do not re-file it as an E2c candidate.

- **`make conformance` now reports PER-FRAME DIVERGENCE DETAIL, not just a differing md5.** The inter gap
  has been carried since Phase E as a guessed "max |delta| 2..4, ~7% of samples" that no gate could
  reproduce — the harness md5s frames and an md5 says only "not equal". New `frame_delta` splits a
  differing frame by plane and reports count and max |delta| per plane, which is the actual diagnosis:
  a scattered 1-2 LSB spread is a ROUNDING bug, a large count with a big max is a DESYNC, and clean luma
  with dirty chroma is a chroma-path bug (exactly how E2e was caught). FIRST MEASUREMENT, replacing the
  guess: `seq_filters` f5 = `Y=299/4 U=77/2 V=99/5`, `seq_nofilt` f5 = `Y=264/2 U=72/2 V=85/4` — so 475
  of 6144 samples (7.7%, the "~7%" was right) but max |delta| reaches **5**, not 4, and the divergence
  is present with CDEF and deblocking BOTH disabled. Also removed the magic `6144` frame size from
  `check()`: the corpus geometry is derived once into `CORPUS_W/H/Y/C/FRAME` and `enc()` and the ffmpeg
  source read it, so changing the corpus dims can no longer leave the frame slicer reading wrong offsets.


## [0.7.128] - 2026-07-26

- **Toolchain pin 6.4.46 -> 6.4.78, and `lib/` re-synced to match.** The pin had sat at 6.4.46 since 0.7.7,
  when the native arithmetic shift `>>>` landed; nothing since required a newer toolchain, so this is
  hygiene, not an unblock. `cyrius lib sync --full` refreshed the vendored stdlib (33 files), and
  `niyama` 1.0.5 -> 1.0.6 / `yantra` 1.0.0 -> 1.0.1 were copied across separately — `lib sync` reports them
  as synced but leaves them untouched, so a full sync alone does NOT clear the shadow warning. Both the
  pin-drift and lib-shadow warnings that printed on every build are now gone. All six gates re-run green on
  the new toolchain: no formatter, linter or codegen change surfaced.

- **E2e FIXED — a keyframe whose height/8 is odd decoded WRONG CHROMA, on ordinary video, and eight-of-eight
  published vectors could not see it.** `av1_predict_chroma_from_luma`'s OOB backstop bounded `MaxLumaW/H`
  against the **VISIBLE** luma plane (`src/av1_intra.cyr`). But MaxLumaW/H come from the last luma transform
  block (5.11.35 `startX + stepX*4`), and a bottom/right-edge block legitimately OVERHANGS — past the cropped
  frame, and past the MI grid too. 7.11.5 averages the FULL w x h chroma block via
  `Min(lumaY, MaxLumaH - (1<<subY))`, so a bound that is too tight substitutes the last in-bound luma row for
  the reconstructed overhang. That shifts `lumaAvg`, and `lumaAvg` shifts **every sample of the block,
  including the visible ones**. Chroma-only (luma stayed bit-exact), max |delta| 2, confined to the bottom /
  right blocks. THE FIX is one bound: the plane's true allocated extent, `alloc + border`. Those overhang
  rows are real reconstructed pixels — `av1_intra_predict` and `av1_reconstruct` both write the nominal
  extent through the unchecked `dr_frame_set`, and 0.7.114 sized the allocation to hold them — so reading
  them is correct rather than a lucky OOB. **Neither plane-dim accessor is sufficient alone**: the reported
  dims are visible, and `alloc == visible` whenever the height is already a multiple of 8
  (`MiRows*MI_SIZE == FrameHeight`), which is exactly the affected geometry class — the overhang is in the
  BORDER either way. Measured over 48 aomenc geometries vs `aomdec`: visible bound **20 divergent**,
  alloc-without-border **20**, alloc+border **0**.
  **WHY THE CORPUS WAS BLIND, which is the part worth keeping:** every published libaom vector's height is a
  multiple of 16, and `scripts/conformance.sh`'s `enc()` is hardcoded 64x64. The defect needs
  `MiRows % 4 == 2` (luma height/8 odd — 136, 152, 168, 184 ...). Eight-of-eight bit-exact said the corpus
  was exhausted, not that the decoder was correct. `make conformance` now carries a dedicated
  `oddmi` section (160x136 and 288x152, both superblock sizes) so the gate has a geometry class it never had;
  **25 matched / 2 known-gap / 0 regressed.**
  **WITNESS** (`test_cfl_overhang_extent`, `test_cfl_overhang_extent_w`, `test_cfl_maxluma_hostile`) — all
  libaom-free, all against hand-computed oracles: a 4:2:0 frame with distinct luma in the border, a chroma
  block that reaches into it, and the exact expected 90 / 166 either side of the boundary (the old bound
  collapses the whole block to the DC 128). MUTATIONS: **5 run, 5 red** — the visible bound, alloc-without-
  border, and each axis reverted independently, plus removing the clamp entirely.
  **A WITNESS GAP CAUGHT BY MUTATION, again:** the first version tested only the HEIGHT axis and only the
  legitimate path, so reverting `luma_pw` alone and deleting the backstop outright both survived. Fixed by a
  transposed width case and by pinning that a lying `MaxLumaH` produces byte-identical output to the true
  bound. Same lesson as the E2d witness one bite earlier — a bound on two axes needs both axes driven.

- **E2d SOLVED — a heap buffer overflow in `av1_clear_cdef`, not a spec misreading. ALL EIGHT published
  libaom conformance vectors now decode their keyframe BIT-EXACTLY; `make conformance` goes 17 matched /
  6 known-gap to 21 matched / 2 known-gap / 0 regressed.** The last two published keyframe gaps
  (`av1-1-b8-00-quantizer-00`, `av1-1-b8-06-mfmv`), the committed `e2d-192x160` reproducer and the
  `352x288 --sb-size=128` case all close on one fix. THE DEFECT: `av1_clear_cdef`'s `use_128` branch issued
  three UNBOUNDED `store64(..., -1)` at `[r][c+16]`, `[r+16][c]` and `[r+16][c+16]`. The spec writes
  `cdef_idx` as a conceptual 2-D array, where an out-of-frame sub-unit write is harmless; drishti FLATTENS
  CdefIdx to exactly `rows*stride` i64 (`av1_tile_grids_new`), and it is the LAST allocation there. The
  allocator is a headerless bump allocator, so **whatever is allocated next** begins at the first byte past
  the grid, and WHICH object that is depends on the configuration: on the committed reproducers
  (`enable_cdef=0`) it is `av1_ncdf_new`'s 15,000-byte **mutable** non-coefficient CDF blob directly; on a
  CDEF-enabled stream `av1_tile_set_cdef_ctx`'s 56-byte read context takes the slot and the blob follows it;
  on an inter frame the MV grid takes the slot and the blob is far beyond. Either way the deeper `[r+16][*]`
  stores reach live CDF words. On any frame with `MiRows % 32` in 1..16 the last superblock row stored `-1`
  into them; `f = 32768 - (-1)` makes the row non-monotone and the symbol decoder desyncs at
  `av1_sym_dec_exit`'s `SymbolMaxBits >= -14` bound. At 64x64 superblocks the branch never executes — which
  is the entire `--sb-size` A/B on one unchanged source. Reachable from ordinary video, not crafted input.
  The unbounded store sat in `av1_clear_cdef`, which BOTH lanes call, so both call sites now thread the
  bound. NOTE WHAT DID NOT HAPPEN, because the first draft of this entry got it wrong: the ENCODE lane's
  `use_128` branch has never executed — `AV1TILE_SB128` is set only by the decode tile-group driver
  (`src/av1_decode.cyr:467`) and `av1_tile_new` defaults it to 0, so no round-trip has ever run at 128
  superblocks. The round-trip was blind for want of COVERAGE, not because both lanes were wrong in the same
  direction. That coverage gap is now recorded in the roadmap. THE FIX: `av1_clear_cdef` takes `rows` and
  guards each extra store on `(c+16) < stride` / `(r+16) < rows`; both call sites thread
  `AV1TILE_FMI_ROWS`. Output-equivalent because `av1_read_cdef` only ever indexes 16-aligned anchors inside
  the frame, so a skipped sub-unit is write-only.
  **WHY IT LOOKED LIKE A PARSE BUG, AND WHY THE CONTENT-DEPENDENCE WAS A RED HERRING:** the landing offset
  is a pure function of `MiCols*MiRows`, so `e2d-160x160` — the *passing control* — was overflowing too; it
  poisoned intra Y-mode rows at `above=2` where `192x160` hit `above=3`. Whether a stream desynced depended
  only on whether it ever read the poisoned context. "Corner geometry necessary but not sufficient" was an
  address calculation, not a geometry mystery. Newly refuted along the way, so they are not re-chased: tile
  geometry at 128 (both reproducers are single-tile), `lr_params`/`read_lr`/`cdef_params` at 128, the whole
  partition tree at 128, the BlockDecoded stride-34 grid, and the 64x64 residual chunk split.
  **WITNESS — two geometries, because one cannot do it.** `test_clear_cdef_bounds` uses the reproducer's own
  geometry (MiCols 48, MiRows 40), whose four SB origins cover all four `(have_r, have_c)` combinations, with
  a canary allocated immediately after the grid — the adjacency itself asserted, per the 0.7.114 discipline.
  `test_clear_cdef_axes` adds stride 80 / rows 48, which the reproducer geometry cannot substitute for: at
  48/40 NO origin evaluates either predicate at exact equality, and the two axes happen to agree at every
  origin, so `<` vs `<=` and an axis SWAP both survive. At 80/48 the origins `(32,0)`, `(0,64)` and `(32,64)`
  hit `r+16 == rows` and `c+16 == stride` exactly, and the bounds sit on opposite sides of a superblock
  boundary. MUTATIONS: **7 run, 7 red** — both bounds dropped, row only (caught ONLY by the canary), column
  only (caught by the aliasing/count asserts), an over-clamp skipping every sub-unit (caught by the positive
  case), `<=` on each bound, and the axis swap. The gate promotion was verified the same way: restoring the
  unbounded store turns `make conformance` red with 4 REGRESSED and exit 2.
  **TWO WITNESS BUGS WORTH RECORDING, both found by mutation and neither by review.** (1) The canary was
  first sized 16 words and reported GREEN for the actual heap overflow — which reaches 433 words past the
  grid and flew clean over it; only the in-bounds row aliasing was being witnessed. It now asserts its own
  span. (2) The single-geometry witness passed all three of `<=`-row, `<=`-col and axis-swap. Both lessons
  are in `docs/guides/verification.md`.
  **GATE RE-BASELINED** (`scripts/conformance.sh`): `e2d-192x160` and `sb-size=128` promoted from xfail to
  hard cases, `quantizer-00` and `mfmv` moved into `PUBLISHED`, and `PUBLISHED_XFAIL` is now empty — no
  published keyframe gap remains. Both of those vectors had been filed with a WRONG named cause
  (`coded_lossless` and `uses_lr`); the note that replaces them records that a named cause on an xfail is a
  hypothesis, not a diagnosis.

## [0.7.127] - 2026-07-23

- **E2d diagnosis + a committed minimal reproducer; the W128 CDF cleared by four-source cross-check.**
  No functional decode change — this is a diagnosis, gate and documentation release that converts the last
  keyframe gap from a vague "feature X is broken" into a 1.8 KB reproducible case with a long list of
  eliminated causes. REFUTED this cut, so they are not re-chased: every partition family (disabling
  rect / ab / 1to4 each still fails), `tx64` / `paeth-intra` / `angle-delta` (these three "fix" it but are
  incidental — `--max-partition-size=32`, which precludes TX_64X64 entirely, still fails), CDF-update mode,
  and geometry alone (3x3 superblock grids both pass and fail, so the trigger is CONTENT). VERIFIED
  spec-correct against the spec text: the partition ctx derivation, the bsl->CDF selection, the 8-symbol
  bsl-5 alphabet, both `synth_horz`/`synth_vert` psum sets, and `av1_cdf_update`'s rate formula. And
  `Default_Partition_W128_Cdf` is now cross-checked **byte-identical against the official libaom, dav1d,
  libgav1 and the spec annex** — values, row order (`ctx = left*2 + above`) and alphabet size — so the table
  is eliminated as a cause. (Trap recorded: the `mozilla/aom` GitHub mirror is a stale 2017 pre-freeze
  research fork whose partition CDFs are entirely different numbers.) The defect survives with CDEF off, LR
  off and `--max-partition-size=16`, so it is in the bsl-5 partition symbol path or SB-level setup.
  NEW: `tests/repro/e2d-192x160.ivf` (fails) and `e2d-160x160.ivf` (passes) — 1.8 KB libaom streams with
  their `aomdec` reference MD5s committed, wired into `make conformance` as a hard-gate/xfail pair that
  **runs without libaom installed**, so CI keeps the control green anywhere. `vector-probe` now also reports
  `disable_cdf_update`.

- **Documentation sweep — removed claims the 0.7.125/0.7.126 work falsified.** The roadmap's HONEST STATUS
  block (the "read this first" ground truth) still said "NO real AV1 inter FRAME has ever decoded" and
  "zero external vectors have ever been run"; both are now false and it is rewritten for 0.7.126 with the
  measured gaps (E2d/E2b/E2c) instead. Phase C is marked DONE. `state.md`'s "Picking this up cold" handoff
  block was still dated 0.7.106 and named scaled-reference MC (shipped 0.7.110) as the next bite — rewritten
  with the current priority order and, importantly, the list of ALREADY-REFUTED hypotheses so the next
  session does not repeat them. Also corrected: `av1_noncoeffcdf.cyr` ("partition W128 / segment_id
  deferred" — both landed), `av1_tile.cyr` ("64x64 superblocks (no 128x128)"), `av1_intermode.cyr`
  (`AV1FB_SEGID` "0 while segmentation reads are deferred"), `docs/sources.md` (residual chunk split,
  per-plane quantizer deltas, the per-superblock loop, and "inter frames do not yet decode"), and the
  live-state sections of `state.md`. The historical per-version log in `state.md` is deliberately left
  intact — it records what was true at each cut.

## [0.7.126] - 2026-07-22

- **E2 diagnosis — the two remaining keyframe gaps are ONE 128-superblock defect, not two feature bugs.**
  A controlled sweep REFUTED both of the attributions filed at the un-gate. `quantizer-00` was blamed on the
  lossless (WHT) path: lossless at 128 superblocks is in fact bit-exact at 256×256, 128×128 and 256×224.
  `mfmv` was blamed on loop restoration; it shares the same 352×288 geometry as the real cause. New minimal
  reproducer, now a tracked `make conformance` case — the SAME source with **only `--sb-size` differing**
  matches at 64 and desyncs at 128 (`AV1_ERR_BAD_FRAME`). Narrowing so far: the defect needs PARTIAL
  superblock coverage in BOTH dimensions (352×256 and 256×288 each match; 352×288 fails), which is exactly
  the geometry that produces a superblock with `hasRows == false && hasCols == false` — the forced
  `PARTITION_SPLIT` branch that reads no symbol. It is ALSO content-dependent: the published cdfupdate and
  quantizer-32 vectors have the identical 352×288 geometry and decode bit-exactly, so that corner geometry is
  necessary but not sufficient. Because the failure is a symbol DESYNC caught by `av1_sym_dec_exit`, the
  fault is in what is READ near that corner, not in reconstruction. The gate now pins the 64-SB half as a
  HARD case, so the reproducer cannot rot (roadmap.md E2d).

- **E2a UN-GATED — 128×128 superblocks decode, and SIX PUBLISHED libaom conformance vectors now decode their
  keyframe BIT-EXACTLY against libaom's own reference MD5s.** libaom DEFAULTS to
  `use_128x128_superblock = 1`, so this single gate was rejecting essentially every real-world AV1 stream —
  all eight published vectors surveyed. With the two foundation bites in place the un-gate itself is small:
  `av1_decode_tile`/`av1_encode_tile` derive `sbSize`/`sbSize4` from the new `AV1TILE_SB128`
  (`BLOCK_128X128`/32 vs `BLOCK_64X64`/16) and pass it through to `clear_cdef`'s `use_128`, `av1_bd_clear`,
  `read_lr`/`write_lr` and `decode_partition`; the decode driver sets the flag from
  `av1_seq_use_128x128(seq)`; and the blanket reject in `av1_frame_dec_new` is deleted. Everything else the
  loop feeds was already parameterized (the map found `av1_clear_cdef`'s `use_128` branch, `av1_bd_clear`'s
  `sb4`, `av1_read_lr`'s bsize, the 22-entry block tables and `Partition_Subsize`'s 128 column all correct
  and unused).
  RESULT via `make conformance`, now extended to the published corpus: `av1-1-b8-01-size-{16x16,32x32,64x64}`,
  `-00-quantizer-32`, `-04-cdfupdate` and `-05-mv` all match their published keyframe MD5 byte for byte.
  TWO remaining keyframe gaps, each with a named cause and recorded as xfail: `-00-quantizer-00`
  (`coded_lossless = 1` — the WHT lossless path, roadmap E2d) and `-06-mfmv` (`uses_lr = 1` — loop
  restoration active, roadmap E2e). Inter frames still hit E2b/E2c.
  The old "sb128 is rejected" test is repurposed rather than deleted: it now feeds a genuinely 64-SB payload
  while the sequence header LIES about the superblock size, and asserts the mismatch is DETECTED
  (`AV1_ERR_BAD_FRAME` from the spec's `SymbolMaxBits >= -14` bound at `exit_symbol`) — no frame, no crash,
  no silent garbage.

- **E2a — the 5.11.34 `sbMask` + the 64×64 residual chunk split (still gated).** Second E2a foundation bite;
  output is byte-identical today (the sb128 frame gate stands and `AV1TILE_SB128` defaults to 0). New tile
  field `AV1TILE_SB128` + `av1_tile_sb_mask` implement the spec's
  `sbMask = use_128x128_superblock ? 31 : 15`, and the two sites that hardcoded `& 15` for an SB-RELATIVE
  coordinate now read it: `av1_transform_block` (`sub_mi_row`/`sub_mi_col`) and `av1_bd_mark_block`. That
  aliasing was the sharpest 128 hazard — at 128 the x=0 and x=16 tx columns both give `col & 15 == 0`, so the
  BlockDecoded writes and the directional-intra availability reads would silently collide. Both
  `av1_residual` (intra) and `av1_residual_inter` now wrap their plane walk in the spec's
  `widthChunks`/`heightChunks` loop with `miSizeChunk = BLOCK_64X64`, preserving 5.11.34's asymmetry
  (`get_tx_size` stays keyed on the FULL MiSize; the plane residual size uses the CHUNK size) and folding
  `(chunkX << 4) >> subX` into the per-tx x/y — except `transform_tree`, which per spec takes the CHUNK
  origin as its base. Added `AV1_BLOCK_64X64` / `AV1_BLOCK_128X128` constants.
  WITNESSED + mutation-verified: the sbMask selection, and that a BLOCK_128X128 block marks BlockDecoded
  across the whole 32×32-MI superblock (stubbing the mask to 15 reddens 5 asserts; dropping the per-chunk
  offset reddens 4), plus an output-neutrality pin that a 64×64 block still touches exactly one chunk.
  **NOT witnessed here, deliberately recorded as such:** the chunk LOOP itself. Forcing the chunk counts to 1
  leaves the suite green, because an unchunked walk keeps `plane_sz` at BLOCK_128X128 and the TX_64X64 step
  still visits all four quadrants — coverage is identical either way. The loop's only observable effect is
  ORDER (Y,U,V interleaved per 64×64 chunk instead of all-Y then all-U then all-V), which changes the
  coefficient read sequence and is invisible to a skip block or any coverage assertion. It is witnessed by a
  real 128-SB vector through `make conformance` at the un-gate (roadmap.md E2a).

- **E2a foundations — the BLOCK_128X128 partition entropy + a 128-capable BlockDecoded grid (still gated).**
  Groundwork for the single feature blocking every published AV1 test vector: libaom DEFAULTS to
  `use_128x128_superblock=1`, so drishti's 64×64-only superblock loop rejects the entire standard corpus
  (found by the E1 conformance harness). This bite lands the three pieces that had *no implementation at all*,
  without un-gating anything — the frame-level sb128 reject still stands, and decoded output is unchanged.
  (1) **`Default_Partition_W128_Cdf[4][9]`** appended to the non-coeff blob at 1839 (1839→1875; the C1
  saved-CDF bundle moves in lockstep 7208→7244, all downstream offsets +36) with an
  `av1_ncdf_partition_w128` accessor. It could not be placed beside the other partition tables — every
  accessor there is an absolute offset. Extraction validated against TWO committed tables
  (`Default_Cfl_Sign_Cdf` and `Default_Partition_W8_Cdf`, both re-fetched byte-identical).
  (2) **the bsl-5 partition alphabet is EIGHT, not ten** — `PARTITION_HORZ_4`/`VERT_4` are forbidden at
  BLOCK_128X128 (5.11.4). `av1_partition_cdf` now dispatches bsl 5 to W128 (it silently fell through to the
  W64 table before), `av1_partition_nsym` gives the per-bsl alphabet, and `av1_synth_horz_cdf`/`_vert_cdf`
  take `bsl` and drop the `*_4` terms at 128 — on a 9-entry W128 row those indices are the adaptation count
  and the NEXT row's first value, so summing them corrupted the synthesized binary cdf.
  (3) **the BlockDecoded grid is sized for a 128×128 superblock** (`AV1_SB4_128 = 32`, stride 18→34).
  Output-neutral for a 64×64 SB: every access goes through the one stride, `av1_bd_clear` re-seeds borders
  per superblock, and no read reaches past the decoded block's footprint.
  WITNESSES (all mutation-verified): the W128 values + well-formedness pinned at the accessor offsets; a
  bsl-5 round-trip over all 8 legal partition types × 4 contexts; the synth guard proven load-bearing by
  showing the 10-symbol sum differs; the 128-SB far corner addressable. Critically the DISPATCH is pinned
  separately — a round-trip cannot catch a wrong CDF selection, since both lanes would pick the same wrong
  row and still agree (only the dispatch pins redden that mutation). Next: the sbMask + residual 64×64 chunk
  split, then the un-gate (roadmap.md E2a).

- **Phase E1 — the FIRST external validation in the AV1 arc: a real libaom-encoded keyframe decodes
  BIT-EXACT.** Every prior gate round-trips drishti's own bitstream writer into drishti's own decoder, or
  compares against an oracle transcribed from the same spec reading as the implementation — so a shared
  misreading passes both sides silently. New `programs/conformance.cyr` (decode an IVF, dump each frame as
  raw I420), `programs/vector-probe.cyr` (print every sequence/frame-header field drishti GATES on, so a
  rejection names the feature instead of a bare `DR_ERR_UNSUPPORTED`), `scripts/conformance.sh` and a
  `make conformance` target: libaom encodes the stream, libaom's own decoder produces the reference pixels,
  drishti must match a bitstream and an output it had no hand in creating. RESULT: a 64×64 keyframe decodes
  to **byte-identical** I420 vs `aomdec` (all 6144 bytes), as do all-skip inter frames. Three findings the
  internal suites structurally could not reach:
  (1) **libaom defaults to 128×128 superblocks** — all 8 published AV1 test vectors surveyed use them, and
  drishti's SB loop is 64×64-only, so it rejects every stock vector up front. This is the single gate
  blocking the entire standard corpus and reprioritises the roadmap (see E2).
  (2) **inter reconstruction rounding** — inter frames carrying real coded content decode but land within
  max |delta| 2..4 of the reference (~7% of samples, scattered). It reproduces with CDEF *and* deblocking
  both disabled, which REFUTES the loop-filter hypothesis (roadmap D3) by controlled experiment.
  (3) **inter entropy desync** — busier inter frames trip the spec's `SymbolMaxBits >= -14` bound at
  `av1_sym_dec_exit` (`AV1_ERR_BAD_FRAME`): drishti consumed symbols the encoder never wrote. Caught
  cleanly — no crash, no OOB, no silent garbage.
  The gate treats the keyframe path as HARD (bit-exactness must not regress) and records the inter cases as
  xfail, so it tightens as E2 lands. Skips cleanly when libaom/ffmpeg are absent.

- **Frame-level per-plane `DeltaQ*Dc/Ac` deltas (7.12.2) now reach the dequant** — they were passed as 0 at
  both sites, so a stream carrying a non-zero `DeltaQYDc`/`UDc`/`UAc`/`VDc`/`VAc` dequantized at the wrong
  DC/AC quantizer. PRE-EXISTING (it affects non-segmented frames equally — not a 0.7.125 D1 regression); it
  was the second confirmed finding of the D1 adversarial review, fixed on top of that cut. Now
  `av1_transform_block` (intra) and `av1_transform_block_inter` (inter) thread the per-plane delta via new
  `av1_plane_dc_delta` / `av1_plane_ac_delta` (`av1_quant.cyr`): DC uses `DeltaQYDc`/`UDc`/`VDc` by plane, AC
  uses 0 for luma / `DeltaQUAc`/`VAc` for chroma. Each site reads the delta off the SAME frame header its own
  lane already resolves the per-segment qindex from — `SEG_FH` on the intra lane (where `AV1TILE_FH` is 0),
  `AV1TILE_FH` on the inter lane — with an `fh == 0` guard degrading to the pre-fix deltas-0 behaviour for a
  bare test tile. Applied only on the non-lossless path: a lossless block keeps the fixed `dc_q(0)`/`ac_q(0)`
  its WHT inverts (a conformant lossless block has all deltas 0 per `av1_compute_lossless`; the guard also
  shields the deltas-blind `base_q/qindex == 0` lossless shortcut from a hostile stream setting `base_q 0`
  with a non-zero delta). WITNESSES (teeth-verified — reverting either site to `0` reddens the diff): a
  non-zero `DeltaQYDc` reconstructs an 8×8 luma DC block at the shifted quant vs a delta-0 oracle on both the
  intra (`test_deltaq_ydc_shifts_dc`) and inter (`test_inter_residual_deltaq_ydc`) sites, plus a plane→field
  selection unit test covering chroma U/V DC+AC and the `fh == 0` guard (`test_plane_delta_select`).

## [0.7.125] - 2026-07-21

- **Phase D1 — SEGMENTATION decodes end-to-end, to PIXELS (intra + inter).** The segment-id map is read and
  per-segment quantizer reaches the samples on both lanes. Entropy: `Default_Segment_Id_Cdf[3][8]` added to
  the non-coeff CDF blob (1812→1839 i64; the C1 saved-CDF bundle grows in lockstep, 7181→7208, all downstream
  offsets +27); `av1_neg_deinterleave` (9.2.4, verbatim) + `av1_read_segment_id`/`av1_write_segment_id`
  (5.11.11 spatial predictor — the above/left/corner `pred`, the 3-way `ctx`, `neg_deinterleave`, and a
  `Clip3(0,LastActiveSegId)` guard so a hostile stream can never index a segment OOB). `intra_segment_id`
  (5.11.9) is wired into `av1_intra_frame_mode_info_decode/_encode` with the `SegIdPreSkip` ordering (read
  before/after `skip`); `inter_segment_id` (5.11.10) into `av1_inter_frame_mode_info` likewise. A tile-scoped
  frame-addressed `SegmentIds` grid (`AV1TILE_SEGIDS`) is stamped across each block's footprint for the next
  block's spatial prediction. Pixels: a per-block `AV1TILE_CUR_QINDEX` (resolved via
  `av1_get_qindex_ignore_delta`, == base_q when unsegmented) feeds BOTH `av1_transform_block` and
  `av1_transform_block_inter`, so a segment's `SEG_LVL_ALT_Q` changes its dequant. The keyframe carries its fh
  in a dedicated `AV1TILE_SEG_FH` (distinct from `AV1TILE_FH`, which stays 0 to keep the encode dispatch
  intact). SCOPE: only the DECODABLE spatial config decodes — `av1_seg_supported` rejects (cleanly,
  `DR_ERR_UNSUPPORTED`, consuming nothing) the temporal-predicted map, the whole-map copy (`!update_map`),
  feature-data inheritance (`!update_data`), and a lossless-boundary-crossing segment; all need a DPB-saved
  seg map (a follow-on). The lossless cascade (tx-size / var-tx) stays base_q-driven — the gate guarantees
  per-segment lossless == base_q lossless for every reachable segment. WITNESSES: (inter) a 2-segment inter
  frame decoded with seg1 `ALT_Q` 0 vs −30 reconstructs different pixels and matches a q40 oracle
  (`test_seg_per_segment_qindex`); (intra keyframe) the same at `av1_decode_block`
  (`test_intra_seg_per_segment_qindex`); both teeth-verified (forcing `CUR_QINDEX→base_q` or `segment_id→0`
  reddens the diff). Plus: `neg_deinterleave` pinned against hand-computed spec values, `neg_interleave` as
  its exact inverse across all in-range inputs, the `pred`/`ctx` derivation against an oracle, the
  `av1_seg_supported` gate + `SegIdPreSkip`/`LastActiveSegId` derivation, and a hostile out-of-range segment
  symbol clamped (trust no input byte). Still open in D1 (follow-on): the temporal / DPB-saved-map cases.
  Adversarially reviewed (5 lenses × find→verify): 2 of 13 confirmed. Fixed — the encode/decode MIRROR for a
  **skip** block on a `!SegIdPreSkip` frame: the decoder derives `segment_id = pred` (no symbol), so a plan
  whose skip block claims a segment ≠ `pred` is unrepresentable (it would stamp a divergent value into the
  shared map and desync later blocks); `av1_write_segment_id` now surfaces that as `DR_ERR_BOUNDS` (the
  `av1_write_skip_mode` convention), witnessed + teeth-verified (`test_write_segment_id_skip_mirror`). The
  other confirmed finding — the frame-level per-plane `DeltaQ*Dc/Ac` deltas passed as 0 to the dequant — is
  PRE-EXISTING (affects non-segmented frames equally, not a D1 regression); it is fixed in the NEXT cut, not
  this one (see `[Unreleased]`).

## [0.7.124] - 2026-07-21

- **Mixed-tile `BlockDecoded` fix — closes the C2 reconstruction follow-on.** `av1_transform_block_inter`
  never raised `BlockDecoded`, so a DIRECTIONAL intra block whose above-right/below-left neighbour was a
  prior INTER block in the same superblock read `have_ar`/`have_bl = 0` (fallback) instead of the decoded
  neighbour — a silent mis-prediction for mixed inter+intra tiles. New `av1_bd_mark_block` marks an inter
  block's whole footprint (all planes, skip AND non-skip) in `BlockDecoded` at the end of
  `av1_decode_block_inter`, using the same SB-relative plane-4×4 coords as the intra `av1_transform_block`,
  clamped to the tile window. Decode-only (the encode lane never predicts). WITNESS
  (`test_mixed_tile_blockdecoded`): a 64×64 SB split into four 32×32 — TL/TR/BR skip-inter (MV 0 → = ref),
  BL a **D45 directional** intra block whose above-right is the INTER block TR. Decoding with two refs that
  differ only in TR's region, BL's pixels change (it reads TR's bottom row via `have_ar = 1`);
  teeth-verified — neutering `av1_bd_mark_block` makes BL ignore TR (`bl_diff = 0`). Still rejected
  downstream: segmentation (Phase D).

## [0.7.123] - 2026-07-21

- **C2 RECONSTRUCTION — an intra block inside an inter frame now decodes to PIXELS.** The mode-info fork
  (0.7.122) read the intra `Av1ModeInfo` into `AV1FB_MI`; this reconstructs it. The DECODE lane
  (`av1_decode_block_inter`, `is_inter=0` branch) builds an `Av1Block` from that mode info (availability
  incl. the sub-8×8 chroma `avail_uc`/`avail_lc`, the intra `read_tx_size`) and runs the KEYFRAME driver
  `av1_residual` — intra predict + coeff decode + reconstruct, skip-aware. The ENCODE lane
  (`av1_encode_block_inter`) writes the intra `tx_size` and encodes the residual via a new
  `av1_residual_intra_encode` (the IS_INTER=0 analogue of the inter encoder, reusing the shared coeff-encode
  leaf with the intra `ttx` context). New `av1_intra_store_mode`/`av1_intra_store_block` write `is_inter=0`,
  `RefFrame[0]=INTRA_FRAME`, `RefFrame[1]=NONE`, and the intra Y/UV modes into the MV grid + the intra
  grids. WITNESS (`test_intra_block_reconstruct`): a 32×32 DC-mode intra block with a DC+AC residual, at the
  tile origin (no neighbours → DC = 128), round-trips `av1_encode_inter_tile → av1_decode_inter_tile` and
  equals an independent DC-predict + `av1_reconstruct` oracle, with the residual demonstrably moving pixels
  off the flat 128. Teeth-verified: neutering either the encode residual driver or the decode `av1_residual`
  call reddens the oracle match. Adversarially reviewed (8 agents, 4 lenses): 0 confirmed bugs, 4 refuted;
  the one real inconsistency it surfaced (lossless encode stored `max_rect` vs the decode's `TX_4X4`) is
  fixed. **KNOWN LIMITATION (roadmap C2 follow-on):** `av1_transform_block_inter` never sets `BlockDecoded`,
  so a DIRECTIONAL intra block whose above-right/below-left neighbour is a prior INTER block in the same SB
  reads fallback availability — correct for the witnessed (intra/edge-neighbour) case, and not reachable in
  a full frame yet (segmentation etc. reject a mixed inter frame earlier). Still rejected downstream:
  segmentation (Phase D).

## [0.7.122] - 2026-07-21

- **C2 — `intra_block_mode_info`, the intra fork inside an inter frame (5.11.24), the MODE-INFO half.**
  An inter frame's block can be intra (`is_inter = 0`); that fork was rejected. Now it decodes: new
  neighbour-free Size-Group Y-mode CDF (`Default_Y_Mode_Cdf[4][13]`, appended to the ncc blob at 1756 →
  the blob grows 1756→1812, so the C1 saved-CDF bundle layout shifts +56 in lockstep — validated by the
  sentinel round-trip test); `av1_read_y_mode`/`av1_write_y_mode`; `av1_read_intra_block_mode_info` /
  `av1_write_intra_block_mode_info` (Y-mode + angle + uv + cfl + filter-intra, reusing the keyframe intra
  reads), storing into an embedded `Av1ModeInfo` on the block record (`AV1FB_MI`). Wired into
  `av1_inter_frame_mode_info` on BOTH lanes (new `has_chroma` / `enable_filter_intra` / `lossless` params);
  `RefFrame[0]=INTRA_FRAME`, `RefFrame[1]=NONE`. **Scope, stated plainly:** this is the mode-info READ/WRITE
  fork only — the RECONSTRUCTION (intra predict + residual for an intra block inside an inter tile) is the
  coupled follow-on, so `av1_decode_block_inter` / `av1_encode_block_inter` now reject `is_inter=0` at
  reconstruction (the reject MOVED from mode-info to reconstruction). Witnesses: `test_intra_block_mode_info`
  (round-trips all fields across 4 scenarios spanning the 4 Size-Groups, both CDF modes), `test_ymode_cdf_valid`
  (every Y-mode CDF row well-formed + exact spec spot-values), and an integration round-trip through the full
  `av1_inter_frame_mode_info` dispatch. Teeth-verified: a 13→12 symbol-count mutation desyncs the round-trip;
  corrupting a blob value reddens the spot-check. The `Default_Y_Mode_Cdf` values are from the AV1 spec
  additional-tables annex, extraction validated byte-identical against the already-committed
  `Default_Cfl_Sign_Cdf` (libaom mirrors were unreachable). Still rejected downstream: segmentation (Phase D).

## [0.7.121] - 2026-07-20

- **Cross-frame CDF inheritance (C1) — the AV1 7.20 save / 7.21 load, implemented + witnessed.** A
  non-key frame whose `primary_ref_frame != NONE` now starts its six adaptive-CDF families from the DPB
  slot `ref_frame_idx[primary_ref_frame]` saved bundle instead of the defaults; every frame saves its
  exit CDF context into the slots `refresh_frame_flags` marks. New per-slot `AV1REF_SAVED_CDF` bundle in
  `Av1RefState`; `av1_cdf_bundle_new/save/load` + `av1_tile_inherit_cdfs` (both lanes) in
  `av1_intertile.cyr`; the save loop in `av1_frame_dec_finish`. The old blanket `primary_ref != NONE`
  reject is lifted; a `primary_ref` selecting a slot with no saved bundle is rejected at the inherit
  (malformed). `disable_frame_end_update_cdf=1` correctly saves the frame's INITIAL context (q-bucketed
  defaults, or the inherited source bundle), reconstructed tile-independently — so an adapting AVIF
  still (`reduced` forces the flag) is NOT rejected. An adapting frame naming a non-tile0
  `context_update_tile_id` is rejected (only tile0 is retained — a later bite). Witnesses:
  `test_cdf_inheritance` (frame-2 compressed against frame-1's *adapted* CDFs decodes only WITH
  inheritance and desyncs against defaults; the save is pinned to frame-1's actual adapted coeff CDFs),
  `test_cdf_bundle_roundtrip` (all six families save+load exact, asymmetric per-family sentinels),
  `test_cdf_save_populates_slots` (the finish-save respects `refresh_frame_flags` and saves the initial
  defaults), `test_cdf_multitile_ctx_rejected`. A 16-agent adversarial review (5 lenses) found 8 real
  issues — a multi-tile `context_update_tile_id` mis-save, the AVIF over-reject, an OOM null-deref, and
  three witness-coverage gaps — all fixed here and re-verified by mutation. Still rejected downstream:
  the intra-block fork inside an inter frame (C2), segmentation (D). [[av1-arc-cannot-close-yet]]
- **The sign-bias MV negation is now witnessed through a real decode** (Phase C — closes the gap
  0.7.120 left open). `RefFrameSignBias` negates a cross-bias neighbour's MV in the extra-candidate
  fill (7.10.2.12); D9 (`av1_mv.tcyr`) pinned that at the `find_mv_stack` unit level with a *hand-set*
  bias, but nothing proved it survived a real `OrderHints → av1_frame_sign_bias → ctx → decode` chain.
  New `test_inter_tile_signbias_negation`: a 4-SB inter tile where SB1–3 are `NEWMV` ref ALTREF MV
  (20,40) (a `NEWMV` block encodes `diff = mv − predictor`, so it decodes to exactly that MV, bias-
  independent) and SB4 is `NEARESTMV` ref LAST (decodes to its *predictor*). SB4 finds zero full-match
  candidates (all neighbours are cross-ref), so `extra_search` fires and sign-adjusts them. Cross-bias
  (ALTREF backward, `OrderHints[ALTREF]=8 > OrderHint 4`): SB4's decoded MI-grid MV is (−20,−40) **and**
  its reconstructed 64×64 equals an independent `av1_mc_pred_block(LAST, −20,−40)` oracle — the negation
  reaches pixels. Same-bias (`OrderHints[ALTREF]=2`, forward like LAST): (+20,+40), not negated. The
  only input that differs between the two decodes is ALTREF's order hint. Teeth (verified in suite
  **isolation** — see below): removing the negation reddens exactly the cross-bias assertions (the
  negation is necessary and reaches pixels); forcing it always-on reddens exactly the same-bias ones.
  Harness note: `make test` aborts on the first failing suite, so a mutation that also breaks an earlier
  suite silently skips the target — mutation-verify with `cyrius test tests/<file>.tcyr` in isolation.

## [0.7.120] - 2026-07-20

- **Compound / backward-ref inter frame decodes through the stream** (Phase C milestone — the
  payoff for the `RefFrameSignBias` wiring below). `test_inter_stream_compound_oh` drives a real
  GOP through `av1_decode_stream`: KEY → content A (slot 0, order_hint 2, forward) → content B
  (slot 1, order_hint 8, **backward** — `get_relative_dist(8, 4) > 0`) → a compound `AVERAGE`
  frame (`reference_select = 1`, LAST → slot 0, ALTREF → slot 1). The decoded frame equals an
  independent `av1_mc_pred_compound(A, B)` oracle **and** differs from either single-reference MC,
  so both references demonstrably contribute; the sign-bias derivation runs on genuine live DPB
  order hints for the first time. New builders: `its_build_content_fh_oh` (per-slot refresh +
  ref_frame_idx), `its_build_compound_fh_oh` (`reference_select` + the `skip_mode_present` bit that
  a forward+backward pair forces), `its_enc_compound_oh`. Teeth-verified: the compound oracle is a
  live comparison (a one-unit MV perturbation reddens 1728 px), and forcing the parser to drop
  `reference_select` reddens **only** this stream test while the tile-level `test_ir_compound`
  (which sets the field directly, no parse) stays green — the guard is on the frame-header parse
  path, not an aliased oracle. Still open: witnessing the sign bias actually **negate** an MV in
  the candidate dedup (needs a cross-bias inter neighbour), plus cross-frame CDF inheritance, the
  intra fork, and segmentation.
- **`RefFrameSignBias` is now derived and wired** (Phase C — the first real correctness gap, not
  parse coverage). Per spec 7.20, `RefFrameSignBias[ref] = get_relative_dist(OrderHints[ref], OrderHint)
  > 0` — a reference whose order hint is *after* the current frame is a backward reference (bias 1). This
  was **never computed**: `av1_mvctx_set_signbias` had zero callers, so the compound MV-candidate dedup
  (which negates an MV combined across two refs of *differing* bias, 7.10.2.12) always saw all-forward.
  Safe only while no decoded frame had a backward reference. New `av1_frame_sign_bias` (`av1_frame.cyr`,
  the **signed** dist `> 0`, not `av1_ref_dist`'s `Abs`); derived once per frame into a new
  `AV1TILE_SIGNBIAS` buffer in `av1_tile_set_inter_ctx` (both lanes) and attached to the per-block MV
  context in `av1_inter_block_setup`. Tests: `test_sign_bias_derivation` (backward→1, same-hint→0,
  order-hint-off→0) and `test_sign_bias_wiring` (it reaches the MV context); both teeth-verified
  (flipping the `> 0` direction and removing the per-block set each redden). The consumer negation was
  already tested (`test_driver_signbias_append`). This fixes the derivation; it does **not** by itself
  make a compound inter frame decode end-to-end — that still needs `reference_select` + backward refs in
  the DPB + compound-mode reads through the stream (a later bite).
- **Realistic order-hint inter header decodes** (Phase C part 2). The degenerate inter path
  (`enable_order_hint = 0`, `error_resilient = 1`) gated off `order_hint`, explicit
  `primary_ref_frame`, `frame_refs_short_signaling` and `get_relative_dist`. New OH-enabled builders
  (`its_build_seq_oh` / `its_build_key_fh_oh` / `its_build_inter_fh_oh`, `OrderHintBits = 7`) and two
  tests: `test_inter_oh_header_parseback` — the realistic header parses, with **`get_relative_dist`
  non-zero and `primary_ref_frame` read explicitly on decoded-frame data for the first time**
  (teeth-verified: a one-field bit misalignment reddens it); `test_inter_stream_motion_oh` — a
  realistic-header inter frame decodes end-to-end with witnessed motion (== an independent MC oracle),
  proving the order-hint parse path feeds the decode. Still single-ref forward-only; compound/backward
  refs (`RefFrameSignBias`), CDF inheritance, the intra fork and segmentation remain out.

## [0.7.119] - 2026-07-20

**First MOTION-WITNESSING inter frame decode from real bytes** (Phase C, part 1). An inter frame's
pixels demonstrably MOVED through `av1_decode_stream` for the first time — the ~60 releases of inter
primitives (MC, warp, OBMC, compound, temporal MVs, scaled refs) finally ran end-to-end over a real
reference and produced motion.

### What was actually missing (correcting the earlier framing)

A degenerate inter frame already decoded E2E (`test_inter_stream_e2e`), but over a **flat-128**
reference — the intra encode lane is skip-only, so MC of any motion vector yields 128 and the test's
`== 128` check survives skipping motion compensation entirely. **No decode had ever witnessed motion.**
That, not "an inter frame decodes at all", was the real gap.

### The two coupled tests (one release)

- **C1a** (`test_inter_stream_content`): a NON-FLAT reference from a stream for the first time, via a
  non-skip inter residual — the only content-producing encode path. Proves the residual survives the full
  `av1_decode_stream` route (parse fh from bytes → thread dpb/refs → `av1_decode_inter_tile` → residual →
  pixels), which was only ever record-tested on hand-built tiles. `TX_MODE_LARGEST` + a DC **and** AC
  coefficient (a DC-only residual is flat and witnesses nothing). Teeth-verified: zeroing the residual
  makes the frame flat.
- **C1b** (`test_inter_stream_motion`): KEY(flat) → INTER(content) → INTER(pure MC of the content by a
  small integer MV). The decoded motion frame **equals an independent MC of the content reference** and
  **differs from the unshifted content**. Teeth-verified: dropping the decode-side MV reddens both
  assertions (2624 px diverge). The content reference is snapshotted via the 2-frame prefix before the
  DPB refresh overwrites it.

### What this does NOT do — stated plainly

- The header is still the **degenerate** one (`error_resilient_mode = 1`, `enable_order_hint = 0`). The
  realistic order-hint parse path — explicit `primary_ref_frame` f(3), `order_hint`, `get_relative_dist`,
  `RefFrameSignBias` — is the **next bite**, not this one.
- The oracle calls the same `av1_mc_pred_block` the decoder does, so this pins the **wiring** (fh parse →
  ref resolution → MC with the coded MV), NOT the MC math freshly (same scope as `test_inter_tile_e2e`).
- **Single-ref, forward-only, SIMPLE motion only.** Compound and backward references are out —
  `RefFrameSignBias` is never derived (`av1_mvctx_set_signbias` has zero callers). Cross-frame CDF
  inheritance (`primary_ref_frame != NONE`), the intra-block fork, segmentation and delta-q/lf all still
  cleanly reject. A real `.ivf` from an encoder does not decode past its first non-key frame.

38 suites, **29,508** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.118] - 2026-07-20

**The AV1 decode path is now fuzzed.** The 0.7.116 audit found the only fuzz harness contained
**zero codec symbols** — it exercised the IVF container and the generic bit readers, never a decoder,
so "fuzz-tested from day one" was true only of the container layer. `tests/av1_decode.fcyr` closes that:
it hammers `av1_decode_obus`, `av1_decode_stream` and the OBU iterator with mutated OBU streams and
asserts the trust-no-input contract — never crash, never read out of bounds, never loop forever; every
outcome is a valid frame or a documented `DR_ERR_*` / AV1-family error code.

### The passes

From a real reduced-still-picture keyframe seed (TD + SEQ + FRAME_HEADER + TILE_GROUP): single-byte
mutation across the whole stream × interesting values; every truncation prefix; OBU leb128 size-field
attacks; 400 rounds of random garbage plus all-zeros/all-ones; and 300 rounds corrupting **only** the
entropy-coded tile payload with headers left valid, so the mutation reaches the symbol decoder, partition
walk and reconstruction rather than bouncing off a header check. **+6,270 fuzz assertions** (1,140 →
7,410).

### The harness was itself verified

Per "a test you have not seen fail is not evidence", the harness was canary-tested: removing the OBU
`obu_size <= remaining` guard makes a lying size yield an out-of-bounds payload, and the harness catches
it (the per-OBU `payload inside buffer` assertion reddens). A finding worth recording: the **deep** decode
path is structurally safe rather than guard-based — the arithmetic decoder reads size-matched CDFs, so
garbage bytes always decode to in-range symbols and in-range `eob`/coefficient positions. Removing a
reconstruction-origin guard did *not* OOB from fuzz, because the MI-bounded partition walk and the frame
border make it unreachable for a header-bounded frame. The decoder holds the contract on garbage by
construction, not by luck.

38 suites, **29,494** suite + **7,410** fuzz assertions, all six gates green.

## [0.7.117] - 2026-07-20

**Test hardening — the compound-warp lane dispatch was untested.** The 0.7.116 audit flagged that a
`use_warp0` ↔ `use_warp1` swap in `av1_mc_pred_compound` **survived the entire suite** (exit 0 across
`av1_mc_driver`, `av1_intertile`, `av1_mc`, `av1_decode`). Confirmed by mutation: the per-reference warp
gating had no witness. The code was correct all along — this closes a coverage hole, not a bug.

### Why it was invisible

Every compound-warp test used **one frame and one warp model for both references**, so warping ref0 and
warping ref1 produce identical pixels. The existing "mixed lane" test only asserted the two mixed cases
*differ* — which is symmetric, and the AVERAGE combine is commutative, so a swap merely **exchanges** the
two cases and every symmetric assertion passes both ways.

### The fix

A lane-discriminating witness in `tests/av1_mc_driver.tcyr`: give the two references **distinct** content,
then pin `mixed(ref0=warp, ref1=trans)` to an **absolute** oracle rather than a symmetric comparison. The
oracle is built from the verified single-reference warp path and integer-MV copies, averaged; the
assertion is **threshold-free** — it asserts `m10` tracks the correct lane assignment (~26 LSB from the
finals-averaged oracle, an inherent double-rounding gap) more closely than the swapped one (~119 LSB),
rather than picking a magic tolerance. The swap now reddens.

Not done, and deferred with reason: the audit also suggested replacing the linear-ramp `it_ref_frame`
(27 call sites) with a non-linear fill. Most of those sites are decode-vs-oracle comparisons where a
shared ramp hides nothing, and the genuinely filter-sensitive tests (BILINEAR, OBMC, sub-8×8 chroma)
already carry non-linear references. A blanket replacement would churn hardcoded goldens for little gain;
it stays a per-test fix when a specific test is shown blind.

38 suites, **29,494** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.116] - 2026-07-20

**Arc audit, silent-mis-decode rejects, and the stale-band fix. The 0.7.x AV1 arc does NOT close.**

A full adversarial audit of the arc (doc claims, remaining gates, deferrals, test quality, charter) found
enough that the honest answer to "can AV1 close?" is no, and not close. This release fixes what was
factually wrong and records the rest.

### Fixed — correctness

- **Inter prediction no longer leaves the MI-grid overhang band stale.** The plane loop clamped
  predictions to the visible frame, so on any frame whose dimensions are not a multiple of 8 the band
  `[FrameWidth, MiCols*4)` was never written. The spec, dav1d and libaom all predict over the **nominal**
  extent into padded storage — and that band *is* read back, since `av1_cdef_get_at` gates availability on
  `cand_r < mi_rows` rather than plane dimensions and `av1_deblock` walks the full MI grid. `DrFrame` now
  carries its allocated extent; writers bound against it while reference reads still clamp to the visible
  plane. Witnessed on **both** axes — the width half only became testable once a right-cut (28×32) fixture
  was added, since a 32-wide frame has no horizontal overhang at all.

- **Seven silent mis-decodes converted into clean rejects** (`av1_decode.cyr`). Each is a frame-header
  feature drishti *parses* but does not *implement*, which is the worst of both worlds — accepted, decoded,
  wrong, no error. Rejected now at the shared chokepoint: `primary_ref_frame != PRIMARY_REF_NONE` on a
  non-key frame (cross-frame CDF inheritance is unimplemented, so such a frame decoded its very first
  symbol with the wrong probabilities and returned `DR_OK` on garbage — and essentially every non-key frame
  a real encoder emits sets it), `segmentation_enabled`, `delta_q_present`, `delta_lf_present`,
  `allow_intrabc`, and `allow_screen_content_tools`.

### Fixed — a structurally broken gate

`make lint` **could not fail on deferrals**. The Makefile only matched `^\s*warn `, while cyrlint prints
`N untracked deferrals` and itself exits 0 on them. The gate had been reporting success with 8 untracked
deferrals present. Fixed, and all 8 resolved — 6 were **stale**, describing work that landed between
0.7.92 and 0.7.113, and 2 were false positives.

### Fixed — documentation

- **`THE INTER MODE-INFO READ LAYER IS COMPLETE`** was still false, for the same structural reason the
  0.7.79 audit found it false: `av1_inter_frame_mode_info` rejects segmentation, delta-q, delta-lf and the
  intra fork before reading anything.
- **Nine sites** still said only scaled-reference / BILINEAR MC remained; both landed at 0.7.108/0.7.110.
- `state.md` carried **two mutually inconsistent assertion totals** ~1,000 lines apart, one of them 588
  short; the duplicate has been removed rather than maintained.
- **"Fuzzed from day one" was overstated.** The single fuzz harness contains no codec symbols at all — it
  covers the IVF container and the generic bit readers. The 1,140 figure has not moved in 64 releases.

### The close-out verdict

The roadmap's criterion is *decode conformance-clean + encode round-trip-clean*. Neither half is met:

- **No external conformance vector has ever been run.** There is not one libaom/Argon vector, fixture,
  download script or CI step in the repo — every AV1 test decodes bytes drishti's own writer produced, and
  `docs/guides/verification.md` itself says that proves nothing about a bug shared by both lanes.
- **The "encoder" is a bitstream writer**, not an encoder: it replays a caller-supplied plan and residual,
  with no forward transform, quantiser, mode decision, motion search, rate control, or sequence/frame-header
  and OBU writers. It cannot emit a file any external decoder could open.
- **An inter frame still does not decode**, for the reasons above.

The accurate statement is: *0.7.x delivers a complete profile-0 keyframe decoder and a complete set of
inter-prediction primitives; inter frames, conformance, decode-path fuzzing and a real encoder all remain.*
`docs/development/roadmap.md` now carries the itemised remaining work.

38 suites, **29,492** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.115] - 2026-07-20

**Inter-intra blocks may overhang the frame edge — the last tracked AV1 decode gap closes.** Both the
decode reject and its encoder mirror are gone.

### Changed

- **The intra half is STAGED, not committed** (`av1_intra.cyr`, `av1_mc.cyr`). `av1_intra_predict` keeps
  its exact signature as a wrapper — Cyrius does not hard-fail a wrong argument count, so changing it
  would have silently broken a dozen call sites — and delegates to a new `av1_intra_predict_gen` taking
  `(out_buf, out_stride)`, the same split `av1_warp_pred_gen` / `av1_warp_pred_block` already use. Only
  the writeback branches; the reference edges are still read from the frame. The inter-intra path
  predicts into a new `Av1_McIntra` scratch at the nominal stride and the blend reads values from there.
- **Both overhang gates removed**, along with the stale module-header note describing them.

### Why staging rather than relying on the 0.7.114 padding

The padding makes the nominal intra write *safe*, but writing it to the frame would leave a raw,
unblended intra prediction in the overhang band — different from what every other inter block leaves
there, since the plain inter path clamps. Staging keeps an edge-cut inter-intra block touching exactly
the pixels a plain inter block touches, so this bite changes no behaviour outside the blocks it enables.

### Verification

A 32×28 4:2:0 fixture (MI grid 32 rows against a visible 28) with a `BLOCK_16X16` inter-intra block at
pixel (16,16), overhanging the bottom by 4 luma rows, across four mode/wedge combinations. Two
assertions carry it: the visible region must actually be **blended** (differ from a plain-inter MC), and
the overhang band must be left **untouched**. Reverting the staging writes exactly 64 samples into that
band (16 columns × 4 rows) and turns it red; re-inserting either the decode gate or the encoder mirror
turns it red.

### Known gap, now tracked rather than latent

The plain inter path **clamps** predictions to the visible plane, so for a frame whose dimensions are not
a multiple of 8 the band `[FrameWidth, MiCols*4)` is never written by inter prediction. The spec, dav1d
and libaom all predict over the **nominal** extent into padded storage — and that band *is* read back:
`av1_cdef_get_at` gates availability on `cand_r < mi_rows` rather than the plane dimensions, and
`av1_deblock` iterates the full MI grid. So an edge-cut **inter** frame can differ from a conformant
decoder in visible pixels via CDEF taps. Intra keyframes do not have this problem, because
`av1_intra_predict` writes the nominal extent. Fixing it needs `av1_mc_pred_block`'s bounds guard to
bound against the allocated extent rather than the visible plane. Recorded in the roadmap; this release
does not change it either way.

38 suites, **29,462** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.114] - 2026-07-20

**SECURITY — heap buffer overflow in the AV1 intra decode path.** A conformant keyframe whose height
or width is not a multiple of the superblock size could make the decoder write **past the end of a plane
allocation and still return `DR_OK`**. Measured: a 64×40 monochrome keyframe with one legal
`PARTITION_NONE` / `BLOCK_64X64` block wrote **2048 bytes** beyond the buffer.

### The defect

Prediction writes a block's **nominal** extent through `dr_frame_set`, which is deliberately unchecked
for speed. That extent legitimately exceeds the visible frame in two independent ways:

1. `MiCols * MI_SIZE` already exceeds `FrameWidth` by up to 7 samples, since `MiCols = 2*((W+7)>>3)`;
2. a block may overhang the MI grid by a further `half-1` MI units, because `decode_partition` only
   requires a block's **half** to be inside (`has_rows` / `has_cols`) — 7 MI = **28 luma samples** for a
   `BLOCK_64X64`.

The decode-side border was **8 samples**. For the 64×40 case the buffer held 56 rows while the block
wrote 64, so rows 48–63 landed outside it.

Nothing caught this because **every fixture in the corpus was a multiple of 64**, so no test block had
ever overhung. Reachable from ordinary video, not only crafted input, and it violates the project's own
rule that a decoder must never write out of bounds.

### The fix

`dr_frame_new_ext` allocates to an explicit `(alloc_w, alloc_h)` while **reporting** the visible
`(width, height)`; `dr_frame_new` is now a wrapper passing the visible dims for both, so every other
caller is unchanged. The AV1 decode path allocates to the **MI grid** (`av1_decode_alloc_w` /
`av1_decode_alloc_h`, which also `max()` against the visible dims rather than trusting two header fields
to agree) with a **32-sample border**, covering the 28-sample worst case.

Reported plane dimensions are untouched, so CDEF, loop restoration, superres and the output crop all
still measure the visible frame. This is not merely defensive padding: the overhang band is **read back**
by deblocking and CDEF into visible output, so clamping the write instead would have produced wrong
pixels rather than a fix.

`dr_frame_new_ext` also reorders its guards so an oversize frame reports `DR_ERR_OVERSIZE` rather than
having it masked by the new alloc-consistency `DR_ERR_BOUNDS` check.

### Verification

A canary allocated immediately after the plane buffer — with the adjacency itself asserted, so the test
fails loudly rather than quietly stops witnessing if the allocator ever changes. Reverting the border to
8 clobbers exactly **256 u64 words = 2048 bytes**, matching both the original probe and an independent
hand calculation. 5 further mutations on the decode site, all red, including **border 27 versus 32** —
one below the worst-case overhang — which pins the bound rather than just its sufficiency.

Found by an adversarial review of the *inter-intra* overhang gate: the gate's premise ("plain intra
blocks survive an overhang") turned out to be false, and the gate itself is sound but over-strict. That
work continues in the next release.

38 suites, **29,442** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.113] - 2026-07-20

**SUB-8×8 CHROMA SIBLING-MV PREDICTION** (spec 5.11.5 `compute_prediction`) — the sibling-span gate is
lifted on both lanes. At 4:2:0 four `BLOCK_4X4` luma blocks share one 4×4 chroma unit, and the spec does
not predict that unit with a single motion vector: it emits **four 2×2 quadrants, each borrowing the MV
of the sibling whose luma quarter it covers**, read back out of the MI grid at `(candRow + r, candCol + c)`.
Only the bottom-right sibling (odd `MiRow` *and* odd `MiCol`) carries the chroma, so it performs all four.
This affects ordinary content — 4×4/4×8/8×4 partitions at 4:2:0 are common — and was previously rejected
outright rather than guessed at.

### Changed

- **The emission loop is live** (`av1_intertile.cyr`). When the plane's residual extent exceeds one
  prediction — which happens only when a luma dimension is 4 and that axis is subsampled — each quadrant
  reads its own sibling's cell for the reference, motion vector and interpolation filters. Everything the
  block-level machinery would add is spec-impossible at these sizes: inter-intra needs
  `MiSize >= BLOCK_8X8` (5.11.28), and warp needs a nominal plane block ≥ 8×8, which a 2×2 quadrant can
  never be. A compound sibling has no single MV to lend and is rejected rather than silently borrowing
  list 0.
- **`av1_inter_some_use_intra`** transcribes the spec's `someUseIntra` scan, which collapses the borrow
  back to one whole-extent prediction when any covered cell carries an intra reference. **Clipped to the
  grid**, because blocks legitimately overhang the frame-sized MI grid and `av1_mv_grid_cell` is unchecked
  pointer arithmetic — an unclipped scan is an out-of-bounds read at the frame edge.

### Fixed

- **A citation I fabricated in 0.7.107.** `av1_mc.cyr` cited "6.10.22" for `predW = Block_Width[MiSize] >>
  subX`; no source supports that number — I invented it while paraphrasing a verifier's file:line
  reference. It now names the `compute_prediction` process instead.

### Verification

The witness is a 32×32 4:2:0 tile whose nested partition plan reaches four `BLOCK_4X4` leaves at MI
(6..7, 6..7) carrying **four distinct motion vectors**, each chosen with a distinct `dx + 2*dy` and
predicted against a **non-linear** reference — `itw_ctx420`'s `x + 2y` ramp shifts by exactly `dx + 2*dy`,
so two different MVs sharing that sum produce identical pixels and the fixture would witness nothing (the
trap OBMC hit at 0.7.101). The test also asserts the four quadrants are pairwise distinct, so a later edit
cannot quietly make them alias. A second fixture gives each sibling a **dual filter pair** with a sub-pel
MV, since at 2×2 both `w <= 4` and `h <= 4` and the narrow-block remap collapses EIGHTTAP with SHARP —
only mixing EIGHTTAP against EIGHTTAP_SMOOTH makes the borrowed `dir0`/`dir1` pair observable.

**14 mutations, 13 red**: both `baseX`/`baseY` forms, both `candRow`/`candCol` maskings, the wrong-sibling
swap, forcing the single-prediction path, borrowing list 1, the swapped filter pair, and all four
`someUseIntra` leaf properties (both scan-range shifts, the grid clip, the intra comparison).

Two results worth recording. First, **reverting the 0.7.112 storage hoist now turns this red** — 12 of 16
chroma pixels — which retroactively supplies the witness that bite could not have. Second, the driver's
`someUseIntra` call **survives deletion and is reported as unwitnessed**: drishti's inter tile decode has
no `is_inter == 0` path, so no sibling can carry an intra reference in a well-formed stream. It is
transcribed anyway (the spec has it, a future intra-in-inter bite makes it live, and it is what turns a
missing hoist into a collapsed prediction rather than a borrow of garbage) and pinned by a direct leaf
test rather than a claimed stream witness.

38 suites, **29,418** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.112] - 2026-07-19

**compute_prediction groundwork — OUTPUT-NEUTRAL.** Two prerequisites for the sub-8×8 chroma
sibling-MV bite, landed together because neither is independently verifiable. The whole existing suite
passes byte-identically (29,400 assertions unchanged).

### Changed

- **Storage loop 1 hoisted above prediction** (`av1_intertile.cyr`). The spec's `decode_block` (5.11.5)
  writes `YModes` / `RefFrames` / `Mvs` / `InterpFilters` **before** `compute_prediction()` and the rest
  after `residual()`; drishti deferred both to the end of the block, which was equivalent only while
  nothing read the grid mid-block. `av1_inter_store_mode` is now split out and called before the plane
  loop on both lanes. **This is required for luma, not just for the sub-8×8 chroma case that motivated
  it**: `compute_prediction`'s `someUseIntra` scan reads `RefFrames` at `(candRow + r, candCol + c)`, and
  at luma `candRow`/`candCol` *are* the block's own `MiRow`/`MiCol`. The grid is zero-initialised and
  `AV1_INTRA_FRAME == 0`, so a block that hasn't written its own cell reads itself as intra — the
  geometry would collapse and the MV read `(0,0)`.
- **The per-plane loop restated in spec terms** — `planeSz` / `num4x4W` / `num4x4H` / `baseX` / `baseY` /
  `predW` / `predH` with the spec's y/x emission loop present but **degenerate** (exactly one iteration
  for every block that currently decodes). `predW × predH` differs from the `num4x4 × 4` extent only when
  a luma dimension is 4 and that axis is subsampled — precisely the sibling-span cases still gated — so
  this is a restatement, not a behaviour change. OBMC moved **outside** the emission loop: byte-identical
  while degenerate, but running it per quadrant would blend the neighbours in up to four times.
- **A `BLOCK_INVALID` conformance guard.** `Subsampled_Size` genuinely contains a `-1` sentinel for
  aspect ratios the subsampling cannot represent; `av1_num_4x4_w` would index the table out of bounds.
  Unreachable for a legal stream (4:4:0 / 4:1:1 are not AV1 formats), now a clean `DR_ERR_BOUNDS`.

### Verification — stated precisely, because most of it is not mutation-coverable yet

The hoist has **no available mutation witness**, and I confirmed that by building it: reverting it leaves
the entire suite green. Nothing reads the grid mid-block *today*, which is exactly why the hoist is
output-neutral — it only becomes falsifiable once the sub-8×8 path makes the grid load-bearing. It is not
reported as mutation-verified.

For the loop restatement, 2 of 7 mutations go red — the ones that break **coverage** (stepping by a
constant instead of `predW`/`predH`, which overlaps and overruns the block). The other five survive, and
the reason is structural rather than a coverage gap: **while every sub-prediction shares one motion
vector, the loop's partitioning is unobservable**, because splitting a translation MC into exactly-tiling
sub-blocks with the same MV reproduces the same pixels. Swapping `n4w`/`n4h` in the bounds, or taking
`predH` from the wrong axis, still tile exactly and so still survive. Two further mutations are proven
tautologies under the current gate (`(c >> sx) * 4` vs `(c * 4) >> sx` coincide whenever `bw4 >= 2`, hence
an even `MiCol`) and one is vacuous (`Block_Width[planeSz]` and `Block_Width[MiSize] >> subX` differ on
exactly the six gated sizes). All of these become witnessable in the next bite, where the quadrants carry
**different** MVs. The evidence for this bite is the byte-identical suite plus the two coverage mutations.

38 suites, **29,400** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.111] - 2026-07-19

**Witnesses for the `is_scaled` gates that 0.7.110 made load-bearing.** Tests only — no shipped-code
change. Until scaled references decoded, these gates were *outcome-neutral*: a scaled reference was
rejected by the MC layer whatever the warp gate decided, so deleting a conjunct changed nothing
observable. Now that they matter, all three were confirmed to **survive mutation** before these tests
were written.

### Added

- **Three GLOBALWARP witnesses** (`tests/av1_intertile.tcyr`) for spec 7.11.3.1 step 7's
  `is_scaled( refFrame ) == 0` condition on `useWarp == 2` — one for the single-reference model build
  and one for **each** compound lane. Dropping a conjunct makes that lane build a global warp model and
  call `av1_warp_pred_gen` on a scaled reference, which still correctly refuses, latching
  `DR_ERR_UNSUPPORTED` where pixels were expected. The compound pair uses exactly **one** scaled
  reference each (ref0 scaled / ref1 scaled), because a fixture with both scaled cannot tell the two
  gates apart; the two orientations are also asserted to produce different pixels.
- **`it_ref_frame_scaled`** — a 32×32 reference with a **non-linear** fill. `it_ref_frame`'s `x + 2y`
  gradient is reproduced exactly by every AV1 sub-pel filter, so it cannot distinguish one prediction
  from another (the same trap 0.7.108 hit in the BILINEAR e2e).
- **A two-sources-of-truth test.** "Is this reference scaled?" is answered from two places a conformant
  stream keeps in step but nothing structurally forces to agree: `Av1RefState` metadata, which
  `av1_is_scaled` reads and which therefore **gates warp**; and the DPB `DrFrame`'s real dimensions,
  which `av1_mc_pred_core` measures and which therefore drive **MC geometry**. Both disagreement
  directions are pinned: metadata claiming *unscaled* over half-size pixels yields a clean latched
  `DR_ERR_UNSUPPORTED` from the warp path, and metadata claiming *scaled* over full-size pixels decodes
  to the unscaled global-MV translation. Encoded video is hostile — the requirement is a sticky error
  or correct-per-the-pixels output, never a crash or silent garbage.

### Notes

The **LOCALWARP** half needed nothing: it was already fully witnessed. It rests on a *different*
mechanism — `read_motion_mode` (5.11.27) refuses to code the motion-mode symbol at all when
`is_scaled(RefFrame[0])`, which is a symbol-schedule property rather than a prediction one — and
`tests/av1_intermode.tcyr` already covers it on both lanes with the 0xA5 marker idiom, plus an
independent decode-side conformance test built from the leaf writers so a gate bug shared by the driver
and its inverse cannot cancel out. Conflating the two mechanisms (as the original plan did) would have
produced a redundant test and left the GLOBALWARP gates unwitnessed.

38 suites, **29,400** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.110] - 2026-07-19

**SCALED-REFERENCE MOTION COMPENSATION IS WIRED — the last MC-geometry track closes.** A block whose
reference frame differs in size from the current frame now decodes to correctly scaled pixels instead of
returning `DR_ERR_UNSUPPORTED`. Every motion mode (SIMPLE / OBMC / LOCALWARP / GLOBALWARP), every
compound and masked form, the full temporal-MV arc, every interpolation filter, and now every reference
geometry are in.

**Two inter-prediction gaps remain** — stated explicitly because the module header had drifted into
claiming otherwise, and both are still `DR_ERR_UNSUPPORTED` in `av1_intertile.cyr`:

- a **sub-8×8 block whose chroma unit spans sibling blocks** (`subx && bw4 == 1`, or `suby && bh4 == 1`).
  The spec's `compute_prediction` predicts the full even-aligned chroma unit using the *siblings'* motion
  vectors read back from the MI grid; drishti predicts per block. Rejected on geometry alone, before any
  symbol is read, so it is never silent garbage.
- an **inter-intra block overhanging the frame edge**: `av1_intra_predict` writes the nominal block extent
  without clamping to the plane.

The compound-type and motion-mode gates alongside them are **defensive, not scope limits** — the
`compound_type` alphabet has 2 values and the motion-mode enum exactly 3, so neither is reachable from a
conformant bitstream. `av1_intertile.cyr`'s scope comment, which still listed OBMC, compound, inter-intra
and scaled MC as pending, has been re-derived from the actual gates.

### Changed

- **`av1_mc_pred_core`** (`av1_mc.cyr`) — the reference gate split by kind. Bit-depth and subsampling
  mismatch stay a **permanent** `DR_ERR_UNSUPPORTED` (the sample grids are incomparable and no scaling
  reconciles them). Exact dimension equality is now the **fast-path selector**; any difference runs the
  7.11.3.3 conformance check and then the scaled convolve. A ratio outside those bounds — a reference
  more than 2× larger, or more than 16× smaller, on either axis — is now `DR_ERR_BAD_HEADER`, since it
  is a bitstream-conformance violation rather than an unsupported feature.
- The **warp path deliberately keeps rejecting** a scaled reference. Two *independent* spec mechanisms
  forbid it and they are not the same rule: 7.11.3.1 step 7 gates `useWarp == 2` (GLOBALWARP) on
  `is_scaled(refFrame) == 0`, while LOCALWARP is unreachable because `read_motion_mode` (5.11.27)
  refuses to code the motion-mode symbol at all when `is_scaled(RefFrame[0])`.
- **Compound with one reference scaled and one not** now produces pixels on both lanes. It needed no
  code change — `av1_mc_pred_compound` already routes each reference through `av1_mc_pred_core`
  independently — but it is genuinely reachable and conformant: 7.11.3.1 evaluates `useWarp` inside the
  per-refList loop, so ref0 can warp while ref1 scale-translates.

### Verification

The five fixtures that previously asserted `DR_ERR_UNSUPPORTED` are now correctness KATs. Chief among
them is the **chroma-collision triple**: luma `23×17`, `23×18` and `24×17` all collide to `12×9` chroma
against a `24×18` frame at 4:2:0, so the chroma *plane* dimensions are identical in all three. Because
spec 7.11.3.3 derives the scale factors from **luma**, the three must give three *different* results —
and they do. Deriving them from plane dimensions instead collapses the checksums to one value and turns
that mutation red. This is the exact case the old gate rejected precisely because getting it wrong emits
plausible-looking wrong chroma with no error.

Compound is anchored by AVERAGE-of-self against the verified single-ref scaled prediction (which pins
the intermediate precision without a fresh reference port), plus a mixed lane that must differ from
both all-unscaled and all-scaled. 8 wiring mutations, all red.

**One documented non-witness.** The fast-path selector is exact dimension equality rather than "does
the scale factor round to `1 << 14`". Those predicates genuinely differ — a 32768-wide frame with a
32767-wide reference rounds to a unit factor while `lastX` still differs, so the unscaled path would
read one column past the reference's last valid column at the frame's right edge. **That divergence is
unreachable here**: `dr_frame_new` caps dimensions at 16384, and the rounding cannot collapse below
32768 (the window `scale_factor == 1 << 14` requires has half-width at most `cur/2 ≤ 8192`, which no
nonzero size difference's step of 16384 can enter). The test pins the cap and the arithmetic rather than
asserting the claim from a comment — the witness was built first, and it fails at frame allocation, not
at the gate. The exact selector is kept as the strictly safer form.

38 suites, **29,373** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.109] - 2026-07-19

**The SCALED convolve kernel** (spec 7.11.3.4 with a non-unit step) — motion compensation from a
reference whose dimensions differ from the current frame's. **Output-neutral**: the kernel is verified
standalone and is not yet called from `av1_mc_pred_core`, so the whole existing suite passing unchanged
is the no-regression proof. Wiring it is the next (and last) bite of the inter arc.

### Added

- **`av1_mc_put_8tap_scaled`** (`av1_mc.cyr`) — the two-pass stepping convolve. It is a separate kernel
  rather than a `put_8tap` flag because a non-unit step changes the sub-pel **phase from sample to
  sample**, so the filter row must be re-selected inside both loops. That also means the source window
  is no longer a fixed rectangle — at the 2× bound a 128-wide block reads 262 source samples — so the
  `emu_edge` gather serving the unscaled path (`AV1_MC_MAX_GATHER` = 135) **cannot** be reused. The
  kernel therefore clamps **per tap** straight out of the `DrFrame`, exactly as the spec writes it, and
  needs no gather buffer at all. Its rounding family (`6-ib` / `6+ib` / `6`) mirrors `put_8tap` so the
  two agree bit-for-bit at step 1024.
- **`av1_mc_8tap_clipped`** — one 8-tap dot product with each tap's column clamped to `[0, lastX]`. The
  clip is **inside** the tap loop; hoisting it reads past the plane edge for any window straddling it.
- **`Av1_McScaledMid`** + `av1_mc_scaled_mid_scratch` — a 262×128 i64 intermediate, deliberately kept
  out of `av1_mc_drv_scratch` (whose OOM check is one disjunction, so a partial failure there would
  return `DR_OK` with the pointer still 0 and turn every store into a wild write to address 0).
- **`scripts/refs/scaled_mc_ref.py`** — the spec-convention oracle, importing the geometry from
  `scaled_geom_ref` and the table from `bilinear_mc_ref` so each is transcribed exactly once.

### Verification

**K1, the identity differential, is the strongest test in this track and needs no golden at all**: at
scale `1 << REF_SCALE_SHIFT` the geometry yields step 1024 and `startX = (pos16 << 6) + 32`, so the
scaled kernel must reproduce the already-trusted `av1_mc_pred_block` bit-for-bit. It is not a tautology
— `put_8tap` selects one filter row per block and takes **fused** rounding shortcuts on its 1D branches,
while the scaled kernel always materialises the intermediate and re-derives the phase per sample, so
the 15 cases deliberately include H-only, V-only and integer positions to exercise all three fused
branches. It also crosses the gather boundary (`emu_edge` padding vs per-tap `Clip3`) via
overhang cases. Plus 15 genuinely-scaled KATs (2× down/up, `h=128` at step 2048 hitting
`intermediateHeight = 262` exactly, asymmetric non-square scales, both clamp directions, 4:2:0 chroma,
10/12-bit, SHARP/mixed/BILINEAR, the `w<=4` remap, compound, and a 16×-smaller reference) and a
hostile-input table.

**22 mutations, 21 red.** Including both spec asymmetries that are easy to get wrong — the horizontal
pass uses the **full** `startY` while the vertical uses only `startY & 1023`, and the `-3` tap offset
belongs to the horizontal source column only — plus every shift, both phase-0 identities, the hoisted
clip, and the filter-set axis selection. **Removing the `w`/`h` cap segfaults (rc 139)**, concretely
demonstrating why an `intermediateHeight`-only reject is insufficient: `(h-1) * stepY` is an i64
multiply, and `h-1 == 2^54` with `stepY == 1024` wraps the product to exactly 0, yielding
`intermediateHeight == 8` — which passes any check on the height alone while the vertical loop runs
2^54 iterations off the end of the buffer. A test pins that wrap directly.

**One mutation survived, and is recorded rather than glossed:** deleting the scratch's `DR_ERR_OOM`
null-check leaves every test green. `alloc` never fails under test and drishti has no allocator
fault-injection harness, so **no `DR_ERR_OOM` branch anywhere in the repo is mutation-covered**. This
is a real, repo-wide coverage gap, not a proof; it is noted at the allocator.

38 suites, **29,324** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.108] - 2026-07-19

**BILINEAR motion compensation + the 7.11.3.3 scaling geometry.** Two halves of the last
inter-prediction track: BILINEAR is **output-changing** (it lifts an explicit reject — a BILINEAR frame
now decodes instead of returning `DR_ERR_UNSUPPORTED`), while the scaling geometry is **output-neutral**
(KAT'd leaves nothing calls yet). Only scaled-reference MC now remains before inter frames decode
end-to-end.

### Added

- **BILINEAR interpolation filter** (`av1_mc.cyr`) — `av1_mc_filter_set` gained the `filt == 3 -> set 5`
  branch and `av1_mc_pred_core`'s reject is gone (its filter guard widened to `0..3`). **No table work
  was needed**: drishti's set 5 already *is* the halved bilinear kernel, `{0,0,0, 64-4p, 4p, 0,0,0}`.
  The branch sits **before** the narrow-block remap because spec 7.11.3.4's `w <= 4` branch has no
  `else` — BILINEAR is never remapped to a 4-tap set. BILINEAR reaches a block **only** via the frame
  header's `interpolation_filter` f(2); the SWITCHABLE per-block symbol has a 3-value alphabet and can
  never code it.
- **`scripts/refs/bilinear_mc_ref.py`** — a spec-literal oracle written deliberately in the **spec**
  convention (16 phases, rows summing to 128, spec `InterRound0`/`InterRound1`) rather than drishti's
  halved dav1d one, so agreement *proves* the halving-plus-reduced-shift equivalence instead of assuming
  it. Its `Subpel_Filters` table is **machine-generated** from the digest-pinned spec markdown, never
  hand-typed, and `verify_against_spec()` re-derives and re-checks it. It **reproduces all 17
  pre-existing driver known answers** before emitting the new ones — which also re-establishes the
  provenance those tests lost when `mc_driver_ref.py`'s scratchpad was wiped.
- **`scripts/refs/scaled_geom_ref.py`** — the 7.11.3.3 scaling process, cross-checked internally
  against libaom's *different* algebraic form of `startX` (`av1_scaled_x` / `SCALE_EXTRA_OFF`) over 2688
  combinations. Two independent algebraic forms agreeing is a real second source, not a restatement.
- **7.11.3.3 geometry leaves** (`av1_mc.cyr`) — `av1_mc_scale_valid` (the four conformance conditions),
  `av1_mc_scaled_step`, `av1_mc_scaled_start`, `av1_mc_scaled_last`, `av1_mc_scaled_mid_h`. Unwired;
  the scaled convolve consumes them next.
- **`av1_scale_factor`** (`av1_frame.cyr`) — extracted from `av1_is_scaled`, which computed the
  7.11.3.3 factor inline twice. `is_scaled` and the MC geometry now share one derivation and cannot
  disagree about what "scaled" means.
- **`ir_ref_hc`** (`tests/av1_intertile.tcyr`) — a high-contrast, **non-linear** reference plane. See
  below.

### Fixed

- **The e2e inter harness could not distinguish interpolation filters at all.** `ir_ref` fills with
  `x + 2*y`, a linear ramp, and every AV1 sub-pel filter reproduces a linear function exactly — so
  BILINEAR, EIGHTTAP and SHARP returned bit-identical pixels and the first BILINEAR e2e assertion
  passed for the wrong reason. Caught because the test asserts `decode != EIGHTTAP oracle` as well as
  `decode == BILINEAR oracle`; the negative half failed. Fixed with `ir_ref_hc`. This is the same
  secretly-an-identity trap OBMC hit at 0.7.101.
- **Square conformance fixtures aliased the axes.** With `fw == fht`, rewriting the *height*
  conformance condition to test `fw` passed green. The bounds fixtures are now deliberately
  non-square, and both axis-swap mutations go red.

### Verification

BILINEAR: 14 driver KATs (`b01`–`b14`: both axes, each axis alone, the `w<=4`/`h<=4` extents, chroma,
edge-clamp, 8/10/12-bit, 16×16), an e2e header→pixels witness, and direct set-selection assertions.
Mutation-verified 6 ways, including the **latent-mis-decode** case (deleting the `f == 3` branch yields
plausible wrong pixels with no error) and the **ordering** case (moving it after the `dim <= 4` remap
breaks only narrow blocks). Recorded explicitly: the e2e test's oracle shares `av1_mc_filter_set` with
the code under test, so it witnesses the *plumbing* only — deleting the branch leaves it green, while
breaking `av1_read_interp_filters` turns it red. The set-selection *maths* is pinned by the driver KATs,
whose goldens share no code with drishti.

Geometry: 15 KATs including non-square frames with different x and y scales, both conformance
boundaries from both sides on each axis independently, and **`g15`, a `Round2Signed` tie case**.
`av1_round2` is arithmetic, so it agrees with `av1_round2_signed` everywhere *except* an exact tie — a
merely-negative MV does not witness it (the 0.7.103 half-boundary lesson), so `g15` is tuned to
`baseX == -408704 == -1597*256 + 128`, where the two round apart. 13 mutations, all red. The joint
`halfSample` drop is caught **only** by the scaled cases, the unscaled ones staying green — mutation-
confirmed, and the reason the 1:1 fixtures alone would not have sufficed.

38 suites, **29,129** suite + **1,140** fuzz assertions, all six gates green.

## [0.7.107] - 2026-07-19

**Filter-set + reference-geometry leaves** — an **output-neutral** refactor opening the last inter-prediction
track (scaled-reference / BILINEAR MC). The whole existing suite passes byte-identically; the proof of this
bite *is* that neutrality, plus five new mutation-verified unit assertions on the extracted leaves.

Groundwork, not behaviour: the `Subpel_Filters` set selection and the scaled/mismatched-reference predicate
were each written twice inline, and the coming bites need to change them in opposite directions — BILINEAR
adds a set-selection branch, while scaled-reference MC must let the *translation* path accept a dimension
mismatch that the *warp* path must keep rejecting (spec 7.11.3.1 step 7). Extracting them first means those
changes land in one place each and the two gates cannot drift apart.

### Added

- **`av1_mc_filter_set(filt, dim)`** (`av1_mc.cyr`) — the spec 7.11.3.4 `Subpel_Filters` SET selection, lifted
  out of `av1_mc_put_8tap`. A block ≤ 4 samples wide/tall takes the narrow 4-tap variant of its filter
  (REGULAR and SHARP both → set 3, SMOOTH → set 4). **Total by construction**: the leading `& 3` keeps every
  input, however hostile, inside `0..AV1_SUBPEL_SETS-1`. That masking is load-bearing — `av1_mc_subpel_row`
  does no bounds check and the blob is exactly `6*15*8` i64, so an out-of-range set index reads off the end.
- **`av1_mc_ref_compat(ref, dst)`** / **`av1_mc_ref_unscaled(ref, dst, plane)`** (`av1_mc.cyr`) — the
  reference-frame gate, split along the seam where the two callers will diverge. `_compat` (bit depth +
  subsampling) is a permanent hard reject on every path: the sample grids are not comparable and no amount of
  scaling reconciles them. `_unscaled` (exact **luma** frame dims, plus the plane's own) is merely a
  limitation for the translation path but permanent for warp.
- **`test_filter_set_selection`** (`tests/av1_mc.tcyr`) — pins the leaf directly, covering the two cases no
  kernel fixture reaches: `dim == 2` (reachable — `predW = Block_Width[MiSize] >> subX`, so a `BLOCK_4X4`
  luma block's 4:2:0 chroma plane is 2 samples wide) and a hostile `filt × dim` sweep asserting the result
  never leaves the table. Mutation-verified 5 ways: dropping the `& 3` mask, the `dim <= 4` boundary in both
  directions, the `3 + (f & 1)` variant selector, and the narrow-set base.
- **Per-axis chroma-collision rejects** (`tests/av1_mc_driver.tcyr`) — luma `24×18` vs `23×17` differs in
  **both** dimensions, so it was rejected even if only one of the two luma conjuncts survived: a symmetric
  fixture witnessing the pair but neither half (the 0.7.76 `ref_count_ctx` lesson). All four of
  `24×18 / 23×18 / 24×17 / 23×17` collide to `12×9` chroma at 4:2:0, so a width-only and a height-only
  reference now pin each conjunct on its own. Both were confirmed to survive before the fixtures were added.

### Fixed

- **Latent OOB in the vertical filter-set selection** (`av1_mc.cyr`) — `av1_mc_put_8tap`'s horizontal set was
  masked (`filter_type & 3`) but the vertical one was a bare `filter_type >> 2`, unbounded above. Unreachable
  today (the caller range-guards the filter to `0..2`), but the asymmetry is closed by routing both axes
  through the total leaf.
- **Documentation defects** in `av1_mc.cyr`'s header, all three verified against the fetched sources: the
  `Subpel_Filters` table is cited to **7.11.3.4** (7.11.3.2 is the *rounding variables* process); the dav1d
  convention is described correctly as **halved coefficients with correspondingly reduced shifts** — which is
  bit-identical to the spec, since `Round2(2s, n) == Round2(s, n-1)` for the arithmetic-shift `av1_round2` and
  every spec tap is even — **independently** of the extra `intermediate_bits` its 2-pass kernel carries, which
  is a property of the kernel and not the table; and set 5 is named **BILINEAR (spec set 3)**, a genuine 2-tap
  linear kernel, not "scaled-bilinear". The set-order map (drishti/dav1d → spec: `3→4`, `4→5`, `5→3`) is now
  written out.
- **Stale provenance pin** (`av1_mc.cyr`) — the warp table cites dav1d `src/tables.c` MD5
  `c764ff07…`; a 2026-07-19 re-fetch of `master` gives `fbf72ee5…`. The warp and subpel rows are byte-identical
  between them, so this was stale provenance rather than a data divergence, and is now recorded as such.
- **`make fmt-check` restored to green** — it was **red on the committed tree** at 0.7.106 (`av1_mc.cyr` and
  `av1_mv.cyr`), which a `tail`-piped gate check had masked. `av1_mc.cyr`'s drift was a mis-indented comment
  continuation, now restructured; `av1_mv.cyr`'s was four continuation lines, formatted by `cyrius fmt`
  (whitespace only, no behaviour change).

## [0.7.106] - 2026-07-18

**Compound GLOBAL_GLOBALMV warp** — the last warp follow-on, and a **latent-mis-decode fix**: a compound
(two-reference) `GLOBAL_GLOBALMV` block whose references carry `> TRANSLATION` global-motion models was
previously translation-MC'd **silently** (`warp_valid` was gated on `is_comp == 0`). Now each reference warps
at **intermediate precision** and the existing combine (AVERAGE / DISTANCE / DIFFWTD / WEDGE) runs unchanged.
3-source confirmed (spec 7.11.3.5 + dav1d `mc_tmpl.c` `warp_affine_8x8t_c` + libaom `av1_warp_affine_c`): the
compound warp vertical is `Round2(sum, 7)` with **no Clip1** (vs single-ref `Clip1(Round2(sum, 7+ib))`),
horizontal unchanged — landing at the same `bit_depth+ib` intermediate as compound `put_8tap`, so the combine
is producer-agnostic. Gating is **per-reference** (mixed — one ref warps while the other translation-MCs — is
reachable); only `GLOBAL_GLOBALMV` reaches it (LOCALWARP is single-ref only).

### Changed

- **`av1_warp_affine_8x8`** (`av1_mc.cyr`) gained a `compound` flag selecting the intermediate vs final
  vertical round. **`av1_warp_pred_gen`** gained a `compound` param and now writes its per-8×8 kernel output
  to a **dedicated `Av1_McWarp8` scratch** (was `Av1_McTmp`), decoupled from `McTmp`/`McOut` so the compound
  path can write-back into **both** intermediate buffers without a self-copy. `av1_warp_pred_block` and the
  inter-intra warp pass `compound=0` (unchanged).
- **`av1_mc_pred_compound`** gained `(wm0, wm1, use_warp0, use_warp1)`: each reference warps into its
  intermediate buffer (`av1_warp_pred_gen(compound=1)`) when it warps, else translation-MC; the two warps are
  independent (`av1_warp_pred_gen` touches neither `McTmp` nor `McOut` internally). A second reusable
  warp-model scratch (`av1_warp_model_scratch2`) holds ref1's model — a compound block needs both live at once.
- **`av1_decode_block_inter`** (`av1_intertile.cyr`) — the GLOBALWARP model-build gained a compound branch
  building `wm0`/`wm1` per reference; the plane loop passes the per-ref `use_warp0/1` (each `= warp_valid_r &&
  nominal-plane≥8×8`) into `av1_mc_pred_compound`. The `is_comp == 0` restriction is lifted.

**Proofs**: a direct complementary-oracle test (`test_mc_compound_warp`) anchored to the **already-verified**
single-ref warp — `compound(AVERAGE, R, R, warp, warp)` must equal `av1_warp_pred_block(R)` within ±1 (only the
split-round timing differs; a wrong intermediate shift blows the diff far past 1) — plus warp-≠-translation and
a **mixed** (ref0 warps, ref1 translates) per-reference-independence witness; and an e2e
(`test_ir_compound_global_warp`) where a compound GLOBAL_GLOBALMV block with two distinct warp models decodes
== a compound warp-warp reference and ≠ a translation-compound reference. **Mutation-verified** (8 targets, all
red): the compound vertical round + no-Clip1, both `av1_mc_pred_compound` per-ref branches, the dispatch's
`use_warp0/1` gates, the compound model-build gate, and the ref1-model source.

## [0.7.105] - 2026-07-18

**Inter-intra warp-blend** — un-defers the `is_ii && warp_valid` reject that 0.7.100's review installed. A
GLOBALMV inter-intra block whose reference carries a `> TRANSLATION` global-motion model (useWarp==2 /
GLOBALWARP) now **warps the inter part** per plane and blends the intra, instead of bailing with
`DR_ERR_UNSUPPORTED`. 3-source confirmed (spec 7.11.3.1 + dav1d `recon_tmpl.c` + libaom `reconinter.c`): the
`useWarp` derivation has no inter-intra exception, so the inter part warps exactly as a plain warp block
(same per-plane `≥8×8` gate — luma warps, a 4×4 chroma at 4:2:0 falls back to translation), and — because
inter-intra is `isCompound==0` so `InterPostRound==0` — the inter samples arrive at final precision either
way, leaving the `Round2(mask*intra + (64-mask)*inter, 6)` blend byte-identical. Inter-intra is never
LOCALWARP (read_motion_mode forces SIMPLE), so only the GLOBALWARP path is reachable.

### Changed

- **`av1_warp_pred_gen`** (`av1_mc.cyr`) — `av1_warp_pred_block`'s body, parameterized with `(out_buf,
  out_stride)`: the per-8×8 kernel now writes to `Av1_McTmp` (free on the single-ref / plain-warp paths), and
  the cropped write-back targets the frame (`out_buf==0`) or a block-relative buffer, so the inter-intra path
  can warp the inter part straight into `Av1_McOut` for the blend. `av1_warp_pred_block` is now a thin
  frame-write wrapper (all existing callers unchanged).
- **`av1_mc_pred_interintra_w`** (`av1_mc.cyr`) — `av1_mc_pred_interintra` plus `(wm, use_warp)`: the inter
  part is warped into `Av1_McOut` when the plane warps, else translation-MC'd; intra + mask + blend unchanged.
  `av1_mc_pred_interintra` is a translation-form wrapper.
- **`av1_decode_block_inter`** (`av1_intertile.cyr`) — the `is_ii && warp_valid` reject is removed; the plane
  loop computes `use_warp = warp_valid && nominal-plane≥8×8` once and passes it to both the plain-inter and
  inter-intra paths.

**Proofs**: the 0.7.100 GLOBALWARP-inter-intra e2e test now asserts the block **decodes** (was: rejected) and
its 32×32 skip block equals a direct warp-blend reference; plus a direct complementary-oracle test
(`ii_warp_orch_case`) checking `av1_mc_pred_interintra_w(use_warp=1)` pixel-exactly against
`Round2(mask*intra + (64-mask)*WARPED, 6)` — with the warped inter from the verified `av1_warp_pred_block` —
at the origin AND at a non-origin `(8,8)` block (witnessing the write-back's block-relative offset), plus a
warp-≠-translation differential. **Mutation-verified**: the `use_warp` branch, the dispatch's per-plane gate,
the `-x`/`-y` write-back offset, and the `McTmp`/`McOut` kernel target — each reddens a witness.

## [0.7.104] - 2026-07-18

**The temporal scan (temporal-MV Bite 3)** — the last `find_mv_stack` deferral, and the **first temporal-MV
bite that changes decode output**. When `use_ref_frame_mvs` is set, `find_mv_stack` now reads the current
frame's `MotionFieldMvs` (the per-8×8 pre-scaled field built by `motion_field_estimation`, 0.7.103), folds
the projected temporal MVs into the candidate stack, and derives `ZeroMvContext`. This closes the temporal-MV
arc (producer 0.7.102 → estimation 0.7.103 → scan 0.7.104). 3-source reconciled (spec 7.10.2.5/6 + dav1d
`refmvs.c` + libaom `mvref_common.c`).

### Added

- **`av1_temporal_scan`** (`av1_mv.cyr`, spec 7.10.2.5): the sampling grid — step 2 (8-px) for block dims
  < 64px else 4 (16-px), bounded to 16 4×4-units per dim — plus, for a block strictly inside `[8×8, 64×64)`,
  three "extension" samples just below the block, each gated on `check_sb_border` (stay within the 64×64 SB,
  using `MiRow & 15` / `MiCol & 15`).
- **`av1_add_tpl_ref_mv`** (spec 7.10.2.6): per-sample — `mvRow/mvCol |= 1`, `is_inside`, `y8/x8 = >>1`, then
  a **load-bearing** `ZeroMvContext` state machine: at the origin it is set to 1 *unconditionally before* the
  candidate read (so a sentinel origin cell leaves it 1), `lower_mv_precision` runs *after* the sentinel check
  and *before* the `|cand − GlobalMv| ≥ 16` test, and the refine is an **assignment** (may reset 1→0). Single-
  ref reads `MotionFieldMvs[RefFrame[0]]`; compound reads both planes at the same cell and requires **both**
  valid. drishti reads an **already-projected** MV (no re-projection, unlike dav1d's deferred single-field
  scaling).
- **`av1_tpl_stack_append`**: the dedup-or-append with weight fixed at **2** (temporal is the lowest tier) and
  **no** `NewMvCount` bump — dedup on list-0 for single, all four components for compound, capped at
  `MAX_REF_MV_STACK_SIZE = 8`. Wired into `av1_find_mv_stack` between the REF_CAT_LEVEL weighting and
  `scan_point(-1,-1)`, gated on `use_ref_frame_mvs` (`ZeroMvContext` stays 0 when it doesn't run).

**Proofs** (`scripts/refs/tmvs_scan_ref.py` spec-literal oracle + ctx-level KATs): the origin state machine
(sentinel origin leaves `ZeroMvContext=1`; a far candidate refines to 1; a near candidate **resets** to 0);
`lower_mv_precision` inside the scan; the grid + extension sampling + a dedup that bumps a duplicate's weight;
a temporal candidate that dedups a pre-seeded spatial entry; compound both-valid append, one-sentinel early
return, and a distinct-list-1 append; `check_sb_border` isolated from `is_inside` (a 2-SB frame); `is_inside`
isolated from `check_sb_border` (a sub-tile); and the `use_ref_frame_mvs` gate end-to-end through
`find_mv_stack`. **Mutation-verified** (12 targets, all red): `is_inside`, the unconditional `ZeroMvContext`
set, the single + compound sentinel checks, `lower_mv_precision`, the `≥16` refine threshold, the refine
reset-to-0, the append weight, the dedup weight, `check_sb_border`, the compound list-1 dedup, and the sample
step. The `mvRow/mvCol |= 1` is provably un-witnessable (`(X|1)>>1 == X>>1` and even SB-aligned tile bounds).

## [0.7.103] - 2026-07-18

**`motion_field_estimation` (temporal-MV Bite 2)** — the projection process (spec 7.9) that builds
`MotionFieldMvs`, the per-8×8 pre-scaled temporal-MV field the temporal scan (7.10.2.5/6, the next bite)
will read. Built in two de-risked steps: **2a — the pure projection arithmetic** as un-wired KAT'd leaves
(the warp_estimation/setup_shear pattern, so the signed rounding + reciprocal scale + negate-shift-negate
offset trap are proven in isolation), then **2b — the driver + per-ref projection + the reusable scratch +
the frame-start hook** that wires those leaves into a whole-field build. Still **output-neutral** — nothing
reads `MotionFieldMvs` until the scan lands, so the full suite staying green is the no-regression proof.

### Added

- **`Div_Mult[32]`** (`av1_mv.cyr`, spec 7.9.3): the reciprocal table `Div_Mult[i] = floor(16384/i)` for
  `i∈1..31`, `[0]=0` — a clear formula (unlike the warp-filter table), so formula-generated and KAT-anchored
  to the 32 spec-literal values.
- **`av1_get_mv_projection`** (spec 7.9.3): `clippedDenom=Min(31,den)`, `clippedNum=Clip3(-31,31,num)`, then
  each component `Clip3(-16383, 16383, Round2Signed(mv * clippedNum * Div_Mult[clippedDenom], 14))`. The
  product fits i64, so drishti needs no int32 overflow trick — and uses `av1_round2_signed` (ties away from
  zero), **not** a plain `av1_round2` (which rounds negatives toward −∞).
- **`av1_mv_project_pos`** (spec 7.9.4 `project`): advances an 8×8 coord by `offset8 = delta>>6` (positive)
  / `0-((0-delta)>>6)` (negative — the negate-shift-negate form with a LOGICAL shift on the positive
  operand; a plain arithmetic `>>>` on a negative delta mis-projects); returns `-1` outside the valid
  window. **`av1_get_block_position`** (7.9.4) projects `(x8,y8)` into `(PosY8,PosX8)` (`MAX_OFFSET` 0/8).

- **`av1_mv_projection`** (spec 7.9.2 `motion_field_projection`, Bite 2b): projects one reference's saved
  per-8×8 field onto the current grid, filling `MotionFieldMvs[LAST..ALTREF]`. Early-rejects (returns 0) on a
  resolution change, a KEY/INTRA_ONLY reference, or a null saved field; per cell it gates on
  `posValid = |refToCur|≤31 && |refOffset|≤31 && refOffset>0`, projects the MV to a landing position (the
  position-finder projection carries `*dstSign`), and stores a **per-destination pre-scaled** MV in every
  plane (the inner per-dst projection does **not** carry `dstSign`). The directional trap — 3-source
  reconciled against a re-fetched spec 7.9 + dav1d `refmvs.c` — is that `refToCur = dist(OrderHints[src],
  OrderHint)` and the inner `refToDst = dist(OrderHint, OrderHints[dst])` use **opposite** argument order.
  drishti's saved field is already per-8×8 (the producer pre-sampled the spec's odd `2*y8+1` rows), so this
  reads it at `(y8,x8)` directly.
- **`av1_motion_field_estimation`** (spec 7.9.1 driver, Bite 2b): inits `MotionFieldMvs` to the `-32768`
  sentinel, then projects `LAST(-1)` (if `useLast`), `BWDREF(+1)`, `ALTREF2(+1)`, `ALTREF(+1)`, `LAST2(-1)`
  in the spec order with the `useLast`/`refStamp` bookkeeping (only BWDREF/ALTREF2/ALTREF decrement
  `refStamp`; ALTREF + LAST2 are gated on `refStamp≥0`). Backed by a **reusable module-global scratch**
  (`[8][h8][w8][2]`, resized only when it grows, header-stamped with the current `h8/w8`). Wired into
  `av1_tile_set_inter_ctx` behind a `use_ref_frame_mvs` gate (frame-start hook).

**Proofs.** *Leaves* (`scripts/refs/mv_projection_ref.py` + a KAT): `Div_Mult` all 32 (formula cross-check +
spec anchors); `get_mv_projection` incl. a **half-boundary** case distinguishing `Round2Signed` from plain
`Round2` (−16 vs −15), the num/den clips, the ±16383 clamp; `project` incl. a **non-64-multiple** negative
case distinguishing negate-shift-negate from arithmetic `>>>` (7 vs 6) plus all four window rejects.
*Estimation* (`scripts/refs/tmvs_est_ref.py` spec-literal oracle + a KAT): a 2-reference 8×8-frame scenario
whose every `MotionFieldMvs` cell is checked against the oracle — LAST projects (`useLast`, `dstSign=-1`) to
`(0,1)`, BWDREF (`dstSign=+1`) to `(2,3)`, ALTREF2's empty field drives `refStamp` to −1 so ALTREF + LAST2
are **skipped** (their would-contribute cells must stay sentinel); plus a direct-call gate test for the
dimension / KEY / INTRA_ONLY / null-field / `refOffset≤0` / `|refToCur|>31` rejections. **Mutation-verified**
(13 targets, all red): the `Div_Mult` generator + `Round2Signed`→`Round2` + num clip + den clamp +
negate-shift-negate (leaves); and the two `refStamp≥0` gates, the `useLast` condition, the `*dstSign`
placement, both `get_relative_dist` argument orders, the `>INTRA` cell guard, the KEY/dimension/null gates,
the sentinel value, and both `posValid` distance gates (estimation). Output-neutral: nothing reads
`MotionFieldMvs` yet (the temporal scan is Bite 3).

## [0.7.102] - 2026-07-18

**Temporal-MV producer (Bite 1 of 3)** — the first piece of temporal motion-vector prediction (the last
`find_mv_stack` deferral). At the end of decoding an inter frame, its per-8×8 motion field is now saved into
the DPB slots it refreshes, so a **future** frame can read it as temporal candidates (spec 7.19 MV storage
+ 7.20 save). This bite is **output-neutral**: nothing reads the saved field yet (the projection +
`motion_field_estimation` is 0.7.103, the scan is 0.7.104), so every existing test staying green **is** the
proof it changed no decode behavior.

### Added

- **`av1_mv_save_field`** (`av1_mv.cyr`) — the pure reducer (spec 7.19/7.20). Per 8×8 cell `(y8,x8)` it
  samples the MI grid at `(2*y8+1, 2*x8+1)` (the bottom-right 4×4 — only odd row/col are read). For list 0
  **then** list 1 with **no break** (a qualifying list-1 OVERWRITES list-0), a reference qualifies iff it
  is a real inter ref, its order-hint distance is `< 0` (strictly display-past), and both MV components are
  within ±4095 (`REFMVS_LIMIT`); else the cell stores NONE + zero MV. Compact self-indexed field
  (`AV1SMF_H8/W8/REF` + a variable `MV` offset, all i64).
- **`AV1REF_SAVED_MF`** per-slot storage on `Av1RefState` (`av1_frame.cyr`, `AV1REF_SIZE` 4096→4160) +
  `av1_ref_saved_mf` / `av1_ref_set_saved_mf`, co-located with the `SavedOrderHints`/`RefMiCols` the future
  projection reads.
- **The frame-end save hook** in `av1_frame_dec_finish` (`av1_decode.cyr`): allocs one compact buffer,
  reduces the tile-0 MI grid, and aliases the buffer into every refreshed slot (`refresh_frame_flags`);
  intra/key frames leave the slots null.
- **Reconciled** against spec 7.19/7.20 + a fetched dav1d `refmvs.c` (`save_tmvs`) + libaom via a 3-source
  understand workflow. drishti follows the spec's per-ref pre-scaled `MotionFieldMvs` layout (in 0.7.103),
  not dav1d's single-field deferred scaling — a documented future memory optimization.

**Proofs** (`scripts/refs/tmvs_save_ref.py` spec-literal oracle + `tests/`): a KAT over a 2×4 field with
**asymmetric** witnesses — list-1-overwrites-list-0, list-0-survives (list-1 future), future-ref→NONE,
intra→NONE, `REFMVS_LIMIT` 4095-kept / 4096-rejected (each MV component), and the 8×8 sampling reading the
ODD cell not an even decoy — asserted cell-by-cell against the ref. A frame-level save-hook test (the field
is saved + aliased across refreshed slots). **Mutation-verified**: the list preference, the `dist<0`
direction, the `REFMVS_LIMIT` boundary, the `2*y8+1` sampling, the hook firing, and the buffer aliasing.

## [0.7.101] - 2026-07-18

**OBMC — overlapped block motion compensation (spec 7.11.3.9 / 7.11.3.10).** The second inter motion mode
after LOCALWARP: an `OBMC` inter block now decodes to overlap-blended pixels — its own MC is smoothed at the
top and left edges with predictions from the above-row and left-column neighbours. Previously the inter tile
decode rejected `AV1_MM_OBMC` outright; the mode-info read (`av1_read_use_obmc`) was already wired.

### Added

- **The `Obmc_Mask` table** (`av1_mc.cyr`): `av1_obmc_mask_tbl()` (a self-indexed `[64]` blob — the
  length-`len` mask lives at `[len..len+len-1]`) + `av1_obmc_mask(len, i)` (guards a non-mask length / an
  out-of-range `i` → 64, the own-only no-op). The values are the spec own-weights (`64 - dav1d_obmc_masks`,
  KAT-anchored). `av1_mc_out_buf()` hands the MC driver's scratch to the OBMC path.
- **The OBMC driver** (`av1_intertile.cyr`): `av1_obmc_predict` (the two-pass 7.11.3.9 scan) + `av1_obmc_overlap`
  (per-neighbour MC + blend). Per plane, AFTER the block's own MC: an **above pass** (gated `mi_row >
  ROW_START` **and** the plane's residual size `>= BLOCK_8X8`) and a **left pass** (gated `mi_col > COL_START`,
  **no** size gate — the spec asymmetry, so a 4:2:0 8×8-luma block blends its LEFT chroma neighbour but not
  ABOVE). Each scans the odd MI cells (`x|1` / `y|1`) of the neighbour row/col, stepping by the neighbour's
  block dim clipped to `[2,16]`, up to `Min(4, MiWidth/HeightLog2)` inter neighbours (intra ones stepped
  over); MCs the neighbour's `Mv[0]` with the **neighbour's** interp filters (`compound=0` → final pixels)
  into the scratch; blends in place `Round2(m*own + (64-m)*nb, 6)` — the above pass indexes the mask by ROW,
  the left by COL, the table chosen from the NOMINAL overlap (not the edge-clamped extent). Sequential:
  above fully, then left reads the above-modified frame (the top-left corner blends twice). `AV1_MM_OBMC`
  is admitted in the decode + encode motion-mode gates; an OBMC block is always single-ref / non-inter-intra
  / non-warp (`read_motion_mode` forces SIMPLE otherwise), so it took the plain translation MC.
- **Reconciled** against spec 7.11.3.9/10 + cached dav1d `recon_tmpl.c:obmc` + libaom via a 3-source
  understand workflow (the one disagreement — the chroma above-gate asymmetry — resolved to the spec).

**Proofs** (`tests/av1_intertile.tcyr` + `scripts/refs/obmc_ref.py`): a spec-literal Python reference
(integer-MV MC = pixel shift) is the independent oracle. `test_obmc_e2e` — a 4-superblock tile whose BR OBMC
block decodes **pixel-exact to the ref checksum + spots**. `test_obmc_mask` — all 62 mask entries vs
`64 - dav1d_obmc_masks`. `test_obmc_chroma_gate` — a 4:2:0 8×8 block: luma blends above, chroma does not
(chroma left does). `test_obmc_edge_gate` — top/left-edge blocks skip the out-of-frame pass. **Mutation-verified**
(each reddens a test): the mask table, the blend orientation, the mask orientation (row vs col), the blend
rounding, the chroma above residual-size gate, both tile-boundary gates, and the intra-neighbour step-over /
`REF0 > INTRA` skip (a multi-neighbour A/B-intra/C/D scan — also the never-infinite-loop guard).

The **adversarial review** (2 dims, verify) found **no shipped-code defects** — the OBMC code is
spec-correct. Its 7 confirmed findings are all test-coverage gaps (minor/nit); the highest-value ones (the
intra step-over + multi-neighbour scan, and the stale fixture comment) are closed above. **Deferred coverage
witnesses** (code verified-correct; each needs new fixture infra): the odd-cell `x|1` probe (needs a 4-wide
neighbour so even/odd cells differ), the `step4` clip `[2,16]` bounds (needs 4-/128-wide neighbours), the
mask-length NOMINAL-vs-edge-clamped selection (needs a non-8-aligned frame edge), fractional-MV OBMC +
the neighbour's own interp filter (un-witnessable with the integer-MV fixtures — the 8-tap filter is the
identity), and the top-tile-edge gate's witness robustness (currently rides the OOB bounds-guard; a
cross-tile row would make it deterministic).

## [0.7.100] - 2026-07-18

**GLOBALWARP — the global-motion warp path (spec 7.11.3.1 useWarp==2).** A single-ref `GLOBALMV` inter
block whose reference carries a `>TRANSLATION` global-motion model now decodes to *globally-warped* pixels
(previously such blocks fell through to a translation MC). This closes the second of the two warp modes
(after LOCALWARP 0.7.98), reusing the whole verified warp pixel path.

### Added

- **`av1_warp_model_from_global`** (`av1_mv.cyr`): builds a global warp model for a reference — the frame's
  `gm_params[ref][0..5]` ARE the warp matrix `wmmat[0..5]` (already at 1<<16 precision, the same layout
  `av1_warp_estimation` produces), so **no least-squares**: copy them into the model, set `AV1WM_VALID=1`
  (a global model has no estimation determinant — realizability is carried entirely by `AV1WM_SHEARVALID`),
  and run `av1_setup_shear`. The result's `shearValid` is `globalValid`.
- **The GLOBALWARP dispatch** (`av1_intertile.cyr`): the per-block warp-model build (previously LOCALWARP
  only) gains a branch for a SIMPLE-motion-mode single-ref (`is_comp==0`) block with `YMode==GLOBALMV`,
  `GmType[ref0] > TRANSLATION`, `!force_integer_mv`, and `!is_scaled` — it builds the global model and sets
  `warp_valid = shearValid`. The **existing** per-plane dispatch then warps with the model iff
  `warp_valid && nw>=8 && nh>=8` (the nominal-plane gate supplies the block≥8×8 requirement), else the
  existing `av1_mc_pred_block` translation. For a GLOBALMV block `Mv[0]` IS the global MV (`assign_mv` →
  `GlobalMvs`), so the useWarp==0 fallback (block<8×8 / `shearValid==0` / scaled) translates correctly.
- **Reconciled** against spec 7.11.3.1 + cached dav1d `recon_tmpl.c` (`gmv_warp_allowed[ref]` = `GmType >
  TRANSLATION && !force_integer_mv && shear-valid && !is_scaled`; the per-block `imin(bw4,bh4)>1 &&
  inter_mode==GLOBALMV`). GLOBAL warp does NOT require `allow_warped_motion` (that gates LOCALWARP).

- **Inter-intra + GLOBALWARP is REJECTED, not mis-decoded** (`av1_intertile.cyr`): a GLOBALMV inter-intra
  block whose global model would warp (`is_ii && warp_valid`) is refused with `DR_ERR_UNSUPPORTED` — dav1d
  warps the inter prediction *then* blends the intra, but `av1_mc_pred_interintra` only translation-blends,
  so decoding it would silently emit wrong pixels. Warping the inter part inside the inter-intra blend is a
  deferred follow-on. (Found by the adversarial review as a genuine mis-decode; `is_ii && warp_valid` is
  exact — a LOCALWARP block is never inter-intra.)

Two follow-ons are **deferred**: compound **`GLOBAL_GLOBALMV`** (each ref warped through its own global
model, then blended — the compound MC path does not warp yet) and **inter-intra + GLOBALWARP** warp-blend
(rejected above). The **`!is_scaled` conjunct is currently un-witnessable** — both `av1_warp_pred_block` and
the translation `av1_mc_pred_block` reject a scaled reference identically (scaled-reference MC is a separate
deferred track), so the gate is outcome-neutral until that lands; it matches dav1d/spec and is kept.

**Proofs** (`tests/av1_intertile.tcyr`): a ROTZOOM `GLOBALMV` block decodes **== a direct
`av1_warp_pred_block` on a model from the same gm_params** (complementary-oracle: the warp math is pinned
by the 0.7.94/97 refs, so this proves the WIRING) and **≠ the global-MV translation** (the warp fired, not
the fallback); a `GmType==TRANSLATION` control that **translates** (no warp); a `NEWMV`-with-rotzoom-GM
control that **still translates by its own MV** (global warp is `YMode==GLOBALMV`-gated); a
`GmType==ROTZOOM`-but-shear-**unrealizable** control that **translates** (the `warp_valid=shearValid`
fallback — the GLOBALWARP analog of the LOCALWARP `det==0` fallback); a **`force_integer_mv`** control that
translates; a **GLOBALMV inter-intra** block that is **rejected**; and a KAT for `av1_warp_model_from_global`
(all six `wmmat` slots). **Mutation-verified** (each reddens exactly its witness): admit-`TRANSLATION` →
the TRANSLATION control; widen-`YMode` → the NEWMV control; `warp_valid=0` → the positive test; `shearValid
→ VALID` → the unrealizable control; drop `!force_integer_mv` → the force-int control; drop the inter-intra
reject → the reject test.

## [0.7.99] - 2026-07-18

**Closed the three deferred 0.7.98 useWarp-gate coverage witnesses** (test-only — the shipped code is
unchanged and was already spec-correct). The 0.7.98 review flagged that the per-plane useWarp gate
(`av1_intertile.cyr`, spec 7.11.3.1) had two boundaries and one nominal-vs-clamped choice that no test could
distinguish; all three needed small (16×16/8×8) or edge-cut LOCALWARP blocks, which the SB-aligned 0.7.98
fixtures could not place. This bite builds a nested-SPLIT harness for them.

### Added

- **Three nested-SPLIT LOCALWARP witnesses** (`tests/av1_intertile.tcyr`, shared `itw_ctx420` 4:2:0 helper):
  - `test_inter_tile_localwarp_chroma8` — a 16×16-luma warp block (chroma nominal `nw==8` **exactly**) whose
    8×8 chroma **warps**; kills the review's F2b survivor `nw = (bw4*4) >> sx` → `>> (sx+1)` (which folds
    chroma `nw` to 4 → translation).
  - `test_inter_tile_localwarp_chroma4` — an 8×8-luma warp block (chroma `nw==4 < 8`) whose 4×4 chroma
    **translates** while luma warps; kills the loose side (`nw >= 4` / drop-the-gate would warp the 4×4).
  - `test_inter_tile_localwarp_edge_chroma` — a 16×16 warp block bottom-cut in a 32×28 frame (chroma clamped
    to 8×6, nominal `nh==8`) that still **warps the visible strip**; kills gating on the edge-CLAMPED `w`/`h`
    instead of the NOMINAL `nw`/`nh`.
- Each uses the complementary-oracle pattern (decoded plane == a direct `warp_pred_block` on the post-decode
  samples, ≠ translation MC). Neighbour MVs are kept within the warp-sample threshold (16 for a ≤16×16 block,
  `av1_mv.cyr` add_sample) so the models are **genuine multi-sample affines** (num≥2), not the force-kept
  single-sample degenerate case. **Mutation-verified**: `>>(sx+1)` reddens chroma8+chroma4+edge; the
  clamped-`w`/`h` gate reddens edge only; `nw>=4` reddens chroma4 only.

## [0.7.98] - 2026-07-18

**LOCALWARP DECODES TO PIXELS — the warp milestone.** A LOCALWARP inter block now decodes end-to-end to
*warped* pixels: the inter tile decode builds the local warp model (`warp_estimation` 0.7.93 →
`setup_shear` 0.7.94) and predicts each plane through `av1_warp_pred_block` (0.7.97). This wires together the
whole warp arc (samples → model → shear → filter → warped block).

### Added

- **The LOCALWARP wiring** in `av1_intertile.cyr` (spec 7.11.3.1 useWarp): the motion-mode gate now admits
  SIMPLE + LOCALWARP (OBMC stays out); once per LOCALWARP block the model is built from the tile's
  find_warp_samples output (`AV1TILE_WS`, filled during mode-info with the same Mv[0]); each plane dispatches
  `av1_warp_pred_block` iff the model is valid AND the plane's NOMINAL block is ≥8×8, else the existing
  translation `av1_mc_pred_block` (so a 4×4 chroma block at 4:2:0 translates while luma warps). The encode
  gate mirrors it. A module-global `Av1_WarpModelScratch` (in `av1_mv.cyr`) avoids per-block allocation.
- **Reconciled** against spec 7.11.3.1 + the cached dav1d `warp_affine` caller + libaom.

The composite `warpValid = AV1WM_VALID (estimation det≠0) && AV1WM_SHEARVALID`, with **setup_shear gated on
AV1WM_VALID**. This guard is **load-bearing**: `det==0` IS reachable for a LOCALWARP block whose
`find_warp_samples` force-kept its sole (large-MV) neighbour via the NUM=1 special case, which then fails
`warp_estimation`'s per-axis `LS_MV_MAX` inlier filter → all accumulators 0 → `det==0` → `AV1WM_VALID==0`.
Without the guard, the identity default would pass `setup_shear` (wmmat[2]=65536>0) and warp the block as a
spurious zero-motion copy instead of the correct block-MV translation. (The adversarial review corrected an
earlier mistaken "un-witnessable" claim here — the guard is now witnessed.)

GLOBALWARP (useWarp==2, global-motion gm_params) is a **deferred follow-on**: a GLOBALMV block with
`GmType>TRANSLATION` currently gets motion_mode SIMPLE from read_motion_mode and decodes as translation.

**Proofs** (`tests/av1_intertile.tcyr`): a 4-superblock tile where SB4 (LOCALWARP) finds SB2 (above) + SB3
(left) as warp samples and decodes to warped pixels **== a direct `warp_estimation`+`setup_shear`+
`warp_pred_block`** on the post-decode samples (the complementary-oracle pattern — the math is pinned by the
0.7.93/94/97 Python refs, so this proves the WIRING) and **≠ a translation MC**; a `det==0` case (far-MV
LOCALWARP block) that falls back to translation (witnessing the load-bearing guard); and a **4:2:0 chroma**
case whose 32×32 chroma warps == a direct chroma warp ≠ translation. **Mutation-verified**: the gate, the
per-plane ≥8 dispatch, the warp-vs-translation branch, the estimation MV arg, the setup_shear result, the
AV1WM_VALID guard, and the chroma dispatch all go red.

**The adversarial review (2 dimensions, worktree-isolated, patch-applied, every finding verified):** one
MAJOR finding — the det==0 guard was reachable + load-bearing but documented "un-witnessable" — fixed (the
det==0 regression test above). Two MINOR test-coverage gaps deferred as a tracked follow-on (the shipped code
is verified-correct — 0.7.97 chroma KATs + the spec reconciliation): witnessing the 8×8-chroma-boundary gate
(needs a 16×16-luma block) / the 4×4-chroma translation fallback (needs an 8×8-luma block), and the
edge-overhang nominal-vs-clamped gate — all of which need a SPLIT-partition / non-multiple-frame test harness.

## [0.7.97] - 2026-07-18

**WARP PREDICTION DRIVER.** The block-level warp motion-compensation driver (spec 7.11.3.5) — per 8×8
sub-block it projects the block centre through the warp model to the integer source position + the sub-pixel
phase seeds, gathers the padded reference block, calls the 0.7.96 kernel, and writes the result back. Handles
luma and subsampled chroma. This assembles the whole warp pixel path (model → shear → filter → **warped
block**); only the tile-decode wiring / LOCALWARP un-gate remains. Verified standalone, like `av1_mc_pred_block`.

### Added

- **`av1_warp_pred_block(dst, ref, plane, x, y, w, h, wm)`** in `av1_mc.cyr`: loops 8×8 plane-pixel sub-blocks;
  per sub-block derives `src = (centre)<<sub → project through wmmat → x4 = >>>sub → ix4 = >>>16, sx4 = &0xffff`
  and the seed `mx = (sx4 − 4·alpha − 7·beta) & ~0x3f` (`my` with `−4·gamma − 4·delta`), gathers a 15×15 block
  at `(ix4−7, iy4−7)` (rect-copy + `emu_edge`, like `av1_mc_pred_core`), calls `av1_warp_affine_8x8`, and
  writes the 8×8 output back **cropped** to the block (so a 4×4 chroma / non-multiple-of-8 extent writes only
  its valid cells). Chroma lifts the centre `<<sub` into the luma grid the wmmat is defined in and drops the
  projection `>>>sub` back. **Reconciled** against the spec + the **cached dav1d `warp_affine`** driver +
  libaom; the oracle `scripts/refs/warp_driver_ref.py` reuses the 0.7.96 kernel ref.

The seed fold is `−4·alpha − 7·**beta**` (the horizontal pass spans 15 rows, so `beta`'s loop origin is −7)
and `−4·gamma − 4·**delta**` (the vertical pass spans 8). The 7-vs-4 asymmetry is invisible to a symmetric
warp model, so the KATs use an **asymmetric** model (`alpha≠beta` AND `gamma≠delta`). The `&~0x3f` mask is a
proven no-op given `setup_shear`'s multiple-of-64 reduction, applied anyway to match the reference decoders.

**Proofs** (`tests/av1_mc_driver.tcyr`): 9 KATs vs the ref port — luma 8×8 / 16×16 (multi-sub-block) / a
top-left block driving `emu_edge` padding, 4:2:0 chroma 8×8 and a 4×4 crop, 12-bit, plus a strongly-negative
projection (both axes off-frame) that witnesses the arithmetic `>>>16`/`>>>sub` on both axes and the ≥32768
residue masks; plus a crop-confinement assertion (cells beyond the block stay the sentinel).
**Mutation-verified — 18 mutations killed**: the seed fold (each of the 4/7/4/4 factors, via the asymmetric
model), the projection (centre, coefficient pairing), the gather geometry (`ix4−7`/`iy4−7`/`soff=48`), all
four arithmetic shifts, both residue masks, the chroma `<<sub` lift, and the write-back crop (row + col).

**The adversarial review (2 dimensions, worktree-isolated, patch-applied, every finding verified):** the
per-8×8 derivation (vs the cached dav1d driver) and the memory-safety / chroma / gather / crop / off-frame
handling are CLEAN — no findings raised in either dimension.

## [0.7.96] - 2026-07-17

**BLOCK WARP KERNEL.** The per-8×8 warp motion-compensation kernel (spec 7.11.3.5) — a two-pass separable
filter that applies the local warp model's shear params (0.7.94) through the Warped_Filters table (0.7.95) to
produce warped reference pixels. This is the pixel stage of the warp arc; the model → shear → filter → **warp
pixels** chain is now complete bar the block-level driver. Verified standalone, like `put_8tap` (0.7.58).

### Added

- **`av1_warp_affine_8x8`** in `av1_mc.cyr`: horizontal pass — 15 rows × 8 cols into a signed `mid` buffer,
  phase `mx + beta·r` stepping `+alpha` per column, `offs = 64 + Round2(tmx, 10)` (arithmetic), the 8-tap
  Warped_Filters dot rounded `Round2(·, 7−ib)`; vertical pass — 8×8, phase `my + delta·r` stepping `+gamma`
  per column, dot over mid rows `r..r+7`, `Clip1(Round2(·, 7+ib))`. `ib` = 4 (8/10-bit) or 2 (12-bit).
  Reuses `av1_mc_8tap`, `av1_warp_filter_row`, `av1_round2`, `dr_clip1`, and the put_8tap `mid` scratch.
  **Reconciled** against the spec + the **cached dav1d `warp_affine_8x8_c`** (authoritative) + libaom; the
  oracle `scripts/refs/warp_affine_ref.py` is ported directly from the dav1d kernel.

The single easiest transcription trap here — and the one the reconciliation pinned — is the round shift:
the warp table is **spec-literal (rows sum to 128)**, so the rounds are the **full `7±ib`**, NOT put_8tap's
`6±ib` (whose subpel table is halved to sum 64). Copying put_8tap's shift would corrupt every warped pixel.

**Proofs** (`tests/av1_mc_kernel.tcyr`): 5 KAT cases vs the ref port — zero-shear identity (offs 64 → filter
`[0,0,0,127,1,0,0,0]`), a varying-offs shear, a **negative-phase** case (the offs `Round2` goes negative,
witnessing the arithmetic shift), a **12-bit** case (ib=2 → 5/9 rounds), and a large-negative-shear case
(offs down to 28). **Mutation-verified — 11 mutations killed**: the `7±ib` rounds (the put_8tap-copy trap),
the arithmetic-shift `offs` (a logical shift both reds and OOB-crashes on the negative-tmx case), the
per-row/per-col `alpha/beta/gamma/delta` step assignment, the signed `mid`, the `−3`/`+3` tap offsets, the
offs centre (64), and the 12-bit `ib`.

**The adversarial review (2 dimensions, worktree-isolated, patch-applied, every finding verified):** the
fixed-point math (vs the cached dav1d kernel) and the memory-safety (read/write ranges, the mid-scratch
reuse, OOM) are CLEAN — no confirmed findings. The one raised concern (the unchecked `offs` into the 193-row
table) was REFUTED: the kernel deliberately trusts the driver's `warpValid` gate to keep `offs ∈ [0,192]`,
exactly as it trusts the emu_edge gather for source coords and as `put_8tap` does — the contract is correct
and documented; enforcing the bound is the driver's job (next bite).

## [0.7.95] - 2026-07-17

**WARP FILTER TABLE.** The `Warped_Filters[193][8]` interpolation table (spec 7.11.3.5) — the 8-tap filter,
indexed by the 1/64 sub-pixel warp offset, that the warp block-predict (next bite) applies to turn the
0.7.93/0.7.94 model+shear into pixels. A table-only bite, like the Subpel_Filters landing (0.7.57).

### Added

- **`av1_warp_filter_tbl` / `av1_warp_filter(offs, tap)` / `av1_warp_filter_row(offs)`** in `av1_mc.cyr`: a
  lazily-built 193×8 blob of the signed 8-tap warp filter, plus the `WARPEDPIXEL_PREC_SHIFTS`(=64) /
  `WARPEDDIFF_PREC_BITS`(=10) constants the coming offset map needs. dav1d stores this table **spec-literal**
  (positive centre, every row sums to +128 = `1<<FILTER_BITS`) — UNLIKE its negated resize / halved subpel
  neighbours in the same file, a convention trap that's called out inline.
- **The oracle** `scripts/refs/warp_filter_ref.py`: the table transcribed **deterministically** from a
  re-fetched dav1d `src/tables.c` and **anchored by its MD5** `c764ff07aecee5aba2348072f285059b`.

The 1544 signed values were **machine-generated** from the MD5-verified dav1d source (never hand-typed — the
`- N` minus-space quirk in dav1d's C silently corrupts ~17 rows under a naive tokenizer, so a deterministic
parser gated on the digest is the only safe path). A web-enabled multi-source pass first established that the
table is a **raw constant with no generation formula** (so it must be transcribed, not generated) and
re-fetched + independently re-parsed the dav1d source to reproduce the exact MD5.

**Proofs** (`tests/av1_mc.tcyr`): every one of the 193 rows sums to 128 (catches a transpose); the reversal
symmetry `row[i] == reverse(row[192−i])` for i=1..191 with `row[192] == row[191]` (the guard-tail sentinel);
anchor spot values at pinned `[row][tap]` offsets vs the ref port (incl. a raw-blob absolute-offset read that
can't hide a consistent accessor bug); and a full position-weighted checksum (19083838) over all 1544 coeffs.
**Mutation-verified**: a single-coefficient change AND a row-sum-preserving within-row swap both go red.

**The adversarial review (worktree-isolated, patch-applied):** the accessor/storage offsets, the exact alloc
size (12352 bytes), the OOM handling, the constants for the coming block_warp, the absence of symbol
shadowing, and the ref-port MD5 anchor all CLEAN — no defects (the reviewer's own accessor mutation confirmed
the tests are non-circular).

## [0.7.94] - 2026-07-17

**SETUP SHEAR (warp shear params + realizability).** The process (spec 7.11.3.6) that turns a warp model's
`wmmat[2..5]` into the four shear parameters `alpha/beta/gamma/delta` + a `warpValid` realizability flag —
the second step of the warp arc, consumed by the warp block-predict (7.11.3.5, a later bite). It reuses the
0.7.93 `resolve_divisor`/`Div_Lut` verbatim, so this is a small delta. Like `warp_estimation` it is a pure
derivation (no bitstream symbol → no encoder inverse) and is not yet wired to the pixel path. This also
un-defers the shear-realizability rejection that 0.7.93 flagged as a separate process.

### Added

- **`av1_setup_shear`** (spec 7.11.3.6) in `av1_mv.cyr`: guards `wmmat[2] <= 0` (the `is_affine_valid`
  precondition, which also protects `resolve_divisor` from `FloorLog2(0)`), calls `resolve_divisor` on
  **`wmmat[2]`** (the x-scale — NOT the determinant, and using the **raw** divisor output, unlike
  `warp_estimation`'s `-WARPEDMODEL_PREC_BITS` rescale), derives `alpha0/beta0/gamma0/delta0` (INT16-clamped),
  reduces each to a multiple of `1 << WARP_PARAM_REDUCE_BITS` (=64), and sets `warpValid = 0` when
  `4|alpha| + 7|beta| >= 65536` or `4|gamma| + 4|delta| >= 65536`. **3-source reconciled** (spec + libaom +
  dav1d, unanimous); the spec-literal oracle is `scripts/refs/setup_shear_ref.py`.
- **`Av1WarpModel`** grows to carry the shear params + a separate `AV1WM_SHEARVALID` (distinct from the
  estimation `AV1WM_VALID`), with `av1_warp_model_alpha`/`_beta`/`_gamma`/`_delta`/`_shear_valid` accessors.

**Proofs** (`tests/av1_mv.tcyr`): 17 KAT cases vs the ref port — identity (→ all-zero shear, valid), three
real `warp_estimation` outputs (each yielding four distinct nonzero params), the `wmmat[2] <= 0` guard (zero
AND negative), the reduce (100 → 128), both INT16 clamp bounds, and BOTH realizability checks pinned from
BOTH directions at their exact boundaries (each of the 4/7/4/4 coefficients + the `>=` comparator).
**Mutation-verified — 19 mutations killed** across the divisor input, the raw-shift usage, every param
formula, the reduce, all four validity coefficients (increase AND decrease), both `>=` comparators, and the
guard; the lone survivor is a provably-equivalent ±1 in the INT16 clamp bound (the granularity-64 reduce
absorbs it — the clamp's presence is separately witnessed).

**The adversarial review (2 dimensions, worktree-isolated, patch-applied, every finding verified):** the
fixed-point math + memory-safety (record growth, scratch reuse, overflow, the guard) CLEAN. One MINOR
test-coverage gap found + closed (shipped code confirmed spec-correct): the `gamma`/`delta` coefficients were
un-witnessed for a coefficient *increase* (the sole reject case was symmetric); added gamma/delta boundary
cases — and, by the same logic, the alpha/beta increase cases — so every coefficient now fails red under
mutation in both directions.

## [0.7.93] - 2026-07-17

**WARP ESTIMATION (local warp model).** The least-squares solve (spec 7.11.3.8) that turns the
`find_warp_samples` candidate list into a LOCAL warp model — the 6-parameter affine `LocalWarpParams[0..5]`
plus a `LocalValid` flag — for a LOCALWARP-motion inter block. This is the direct consumer of the warp-sample
leaves landed at 0.7.79, and the first half of the warp arc. Like `setup_global_mv`, it is a pure
DERIVATION (no bitstream symbol → no encoder inverse) and is not yet wired to the pixel path; LOCALWARP
motion stays gated until the warp-MC bite (which needs the warp-filter table). The bite also lands the
`resolve_divisor` (7.11.3.7) reciprocal primitive + the lazy `Div_Lut[257]` table it needs.

### Added

- **`av1_div_lut_tbl` + `av1_resolve_divisor`** (spec 7.11.3.7) in `av1_mv.cyr`: the 257-entry rounded-
  reciprocal `Div_Lut[i] = round(2^22 / (256+i))` (lazily generated — anchored on `Div_Lut[0]=16384=2^14`
  and `Div_Lut[256]=8192=2^13`, exact because no tie ever occurs), and `resolve_divisor(D)` returning
  `(divShift = FloorLog2(|D|)+14, divFactor = ±Div_Lut[f])` with `f ∈ [0,256]` bounds-guarded.
- **`av1_warp_estimation`** (spec 7.11.3.8): accumulates the symmetric 2×2 `A` matrix + `Bx`/`By` vectors
  over the samples (the `LS_SQUARE`/`LS_PRODUCT1`/`LS_PRODUCT2` Tikhonov-regularized macros — arithmetic
  `>>>` on the signed product numerators), rejects per-sample motion outliers via the `LS_MV_MAX` guard,
  and — when the determinant is non-zero (the sole `LocalValid=0` exit) — solves the 2×2 by Cramer scaled
  through `resolve_divisor`, clamping the diagonal params near `1<<16` and the off-diagonal near 0, then
  derives the translation `wmmat[0..1]` (anchored at the block center, `±2^23`-clamped). The CandList is
  already 1/8-pel, so no extra scaling is applied. **4-source reconciled** (spec + libaom + dav1d + a
  focused divisor pass → adjudication); the spec-literal oracle is `scripts/refs/warp_estimation_ref.py`.
- **`Av1WarpModel`** record (`av1_warp_model_new`/`_valid`/`_param`) carrying the valid flag + `wmmat[0..5]`.

**Deferred** (NOT implemented — un-witnessable by a self-consistent test, so deferred to a conformance-vector
bite per the project discipline, roadmap "warp"): the libaom `LS_MAT_MIN/MAX` accumulator clamp (existence
+ exact bounds unverified across sources) and the shear-realizability rejection (`get_shear_params`, a
SEPARATE process ~7.11.3.6 run AFTER estimation).

**Proofs** (`tests/av1_mv.tcyr`): `Div_Lut` pinned by 9 anchored spot values + a full 257-entry
sum/position-weighted-checksum digest (defeats a circular per-entry accessor test); `resolve_divisor`
driven over `2^n−1 / 2^n / 2^n+1` boundaries (witnessing `f=0`, `f=256`, and a negative `D`); and 13
`warp_estimation` KATs vs the ref port — identity/translation, a clean 4-distinct-param affine, the
`LS_MV_MAX` guard (both the horizontal AND vertical conjuncts), all four clamp bounds (diag 57345/73727,
non-diag ±8191), the `divShift<0` rescale branch (a `det=1` single sample), the ±2^23 translation clamp,
a single-sample and a small negative-product case (which cleanly witness the arithmetic shift + the signed
rounding), and `det==0 → invalid`. **Mutation-verified — 16 mutations killed** across the Div_Lut rounding,
the resolve_divisor shift/branch, every LS macro, the Cramer products, both clamp bounds, the guard, the
translation anchor, the invalidation, and the signed rounding; the lone survivor is a provably-equivalent
`>`-vs-`>=` at the `n=8` divisor branch (`e<<0 == Round2(e,0) == e`). A pitfall the mutation loop caught:
symmetric 4-sample vectors masked the arithmetic-shift + signed-rounding bugs via an i64-overflow
coincidence — added a single-sample + a small 2-sample case that witness them cleanly.

**The adversarial review (3 dimensions, worktree-isolated, patch-applied, every finding verified):** the
fixed-point math + memory-safety CLEAN — no correctness or bounds findings. Three MINOR test-coverage gaps
found + closed (all with the shipped code confirmed spec-correct): the `divShift<0` branch, the `LS_MV_MAX`
vertical conjunct, and the translation-clamp bound MAGNITUDE were each un-witnessed by the original KATs;
new KATs (K/CV/TC) now fail red under the corresponding mutation.

## [0.7.92] - 2026-07-17

**WEDGE INTER-INTRA PREDICTION.** The second (and final) interintra variant: a single-reference inter block
carrying the interintra flag with `wedge_interintra==1` now blends its inter motion-compensated prediction
with an INTRA prediction through a **wedge** mask drawn from the compound wedge codebook (0.7.90), rather than
the smooth mask (0.7.91). This completes the masked-interintra family — every AV1 interintra mode now decodes.
The delta over 0.7.91 is small and reuses verified machinery: the wedge codebook (`av1_wedge_mask_build`,
288-checksum-verified) and the final-precision interintra blend both stand unchanged.

### Added

- **The wedge branch of `av1_mc_pred_interintra`** (spec 7.11.3.11 mask, 7.11.3.13 blend), extended with
  `is_wedge`/`wedge_idx` params: WEDGE builds the codebook mask on **LUMA only** (plane 0) at the NOMINAL
  block size with `wedge_sign` forced 0 (interintra never signals a sign); **chroma SUBSAMPLES the plane-0
  mask** via `av1_diffwtd_mask_at` — exactly like compound wedge, and **unlike** SMOOTH interintra, which
  regenerates the mask at each plane's dims. The blend is the same FINAL-precision `Round2(m·intra +
  (64−m)·inter, 6)` — no `ib`, no `Clip1` — reused verbatim from 0.7.91. **3-source verified**
  (`interintra.md` §3).
- **The decode/encode un-gate**: both lanes now admit WEDGE interintra (the `wedge_interintra==0` rejection
  is removed from both gates); the frame-edge overhang + non-SIMPLE motion rejects stay, and the gates still
  mirror. The decode dispatch threads `av1_interintra_wedge` + `av1_interintra_wedge_idx` into the MC call
  (`wedge_idx` is entropy-bounded to [0,15] by a 16-symbol CDF → `shape·16 + wedge_idx ∈ [0,47]` never OOBs
  the 48-entry codebook).

**Proofs** (`tests/av1_mc_driver.tcyr`, `tests/av1_intertile.tcyr`): a LUMA orchestration test that builds
the wedge mask INDEPENDENTLY (`av1_wedge_mask_build`), MCs a gradient ref at integer MV 0, invokes
`av1_intra_predict` into a temp frame, and recomputes the blend — catching a wrong mask/shift/operand
without sharing the MC blend; a 4:2:0 CHROMA orchestration case whose oracle 2×2-averages the luma wedge mask
MANUALLY (independent of `av1_diffwtd_mask_at`), run over both a row-invariant VERTICAL wedge (idx6) AND an
OBLIQUE wedge (idx1 = O63, whose transition band crosses the bottom-right quadrant) so the `plane==0`
build-guard is witnessed; and a decode round-trip (32×32 via SPLIT, WEDGE idx0/idx6) equal to the oracle AND
differing from pure-inter. **Mutation-verified — 0 survivors**: the `is_wedge` mask-build branch, the
subsampled chroma read, the forced `wedge_sign`, the decode-dispatch wedge threading, and the `plane==0`
build guard each go red.

**The adversarial review (worktree-isolated, patch-applied):** the wedge-interintra delta CLEAN — the
mask-build/chroma-subsample branches match their read branches, plane-0-before-chroma ordering is guaranteed
by the decode plane loop (and `Av1_McMask` survives the intervening intra/inter calls), the gates mirror and
the codebook index is bounded, and SMOOTH interintra is unregressed. No correctness or memory-safety
findings. One mutation-coverage gap flagged and closed: the sole chroma case (idx6) is a row-invariant
wedge whose constant bottom-right quadrant lets an erroneously-rebuilt-at-chroma mask reproduce the correct
subsamples — the added oblique idx1 case makes the `plane==0` guard fail red under mutation.

## [0.7.91] - 2026-07-17

**SMOOTH INTER-INTRA PREDICTION.** A single-reference inter block carrying the interintra flag now blends
its inter motion-compensated prediction with an INTRA prediction of the same block, per pixel, through a
smooth mask. Unlike the compound modes (two inter predictions blended at intermediate precision), inter-intra
crosses the inter/intra boundary — the win is that drishti's keyframe intra predictor is invoked, unchanged,
from the inter tile path. Scope is SMOOTH interintra (the four `II_DC/V/H/SMOOTH` modes); WEDGE interintra
is deferred to 0.7.92, and a frame-edge overhang is refused (the intra predictor writes the nominal block).

### Added

- **The intra-mode variant (SMOOTH) mask** (spec 7.11.3.13) in `av1_mc.cyr`: `av1_ii_weight` (the 128-entry
  `Ii_Weights_1d` monotone 60..1 table, lazy) + `av1_ii_smooth_mask_build` — `sizeScale = 128/Max(w,h)`,
  per mode `II_DC`=flat 32, `II_V`=row-indexed `Ii_Weights[i·scale]`, `II_H`=col-indexed `[j·scale]`,
  `II_SMOOTH`=`[Min(i,j)·scale]`. The mask weights the INTRA prediction. **3-source verified**
  (`interintra.md`). **Chroma REGENERATES the mask at the chroma block size (not subsampled from luma)** —
  a cross-source discrepancy resolved by a numeric proof in favor of spec+libaom (a 4:2:0 32×32 V-mode
  chroma row-0 weight is 60, not the 56 an average would give).
- **`av1_mc_pred_interintra`**: one plane of an interintra block — the inter MC runs into `Av1_McOut` at
  FINAL pixel precision (`av1_mc_pred_core` with `compound=0`), `av1_intra_predict` writes the intra
  prediction into the frame (mode-mapped: `II_SMOOTH`→`SMOOTH_PRED`), then the blend reads the intra back
  and combines `Round2(m·intra + (64−m)·inter, 6)`. **No `ib` term, no `Clip1`** — both operands are already
  at pixel precision and a convex combination stays in range (this differs from the compound `ib+6`/`Clip1`
  combine — reusing it would corrupt every pixel).
- **The decode/encode un-gate**: both lanes now admit SMOOTH interintra (`ref1==INTRA` &&
  `wedge_interintra==0` && non-overhang); WEDGE interintra + non-SIMPLE motion stay refused.

**Proofs** (`tests/av1_mc_driver.tcyr`, `tests/av1_intertile.tcyr`): the smooth mask against a 28-checksum
pin over every size × mode vs the new spec-literal `scripts/refs/interintra_ref.py`; an orchestration test
that runs `av1_intra_predict` INDEPENDENTLY into a temp frame, MCs a gradient ref at integer MV 0
(inter == ref pixel), and recomputes the blend with the ref-verified mask — catching a wrong blend
shift/clip/operand-order without sharing `av1_mc_pred_interintra`'s blend; a 4:2:0 CHROMA orchestration
case witnessing regeneration (not subsampling); and a decode round-trip (32×32 via SPLIT, DC/V/SMOOTH) equal
to the oracle AND differing from pure-inter. **Mutation-verified — 0 survivors**: the blend shift, operand
order, mode remap, chroma regeneration, and the inter-precision (`compound=0`) die in the driver's
INDEPENDENT orchestration oracle (the round-trip shares `av1_mc_pred_interintra`); the decode dispatch dies
in the round-trip.

**The adversarial review (2 dimensions, worktree-isolated, patch-applied):** mask+blend+mode math CLEAN
(Ii_Weights + V/H orientation + chroma regeneration + blend precision + mode remap all verified against an
independent reference + mutation); intra-invocation + gate + memory-safety CLEAN (the `av1_intra_predict`
arg positions + neighbor-availability wiring correct, the intra-then-inter-then-blend ordering has no
clobber, the overhang gate proven sufficient incl. chroma, buffers bounded). One CONFIRMED finding fixed:
(F1) the encode gate mirrored the wedge + motion rejects but not the decode's OVERHANG reject — an
overhanging interintra block would encode but decode-reject; the encode gate now mirrors it in full.

## [0.7.90] - 2026-07-17

**COMPOUND WEDGE (MASKED) INTER PREDICTION.** The second masked compound mode: a two-reference block with
`comp_group_idx == 1` and `compound_type == COMPOUND_WEDGE` blends its two predictions through a per-pixel
mask drawn from a WEDGE CODEBOOK (an oriented soft boundary), indexed by block size + `wedge_index` +
`wedge_sign`. It reuses the 0.7.89 DIFFWTD mask-blend + chroma subsample unchanged; the new piece is the
mask codebook + its 2D generation. This closes the masked-compound family — both DIFFWTD and WEDGE are now
in scope; only inter-intra (a separate `ref1 == INTRA` path) remains gated.

### Added

- **The wedge master masks + codebook** (spec 7.11.3.11) in `av1_mc.cyr`: three 1-D master ramps
  (`av1_wm_odd/even/vert`, 0..64), lazily expanded into a `6 × 64 × 64` master blob (`av1_wedge_master_tbl`)
  — Stage 1 builds OBLIQUE63 + VERTICAL (the `shift`-per-two-rows slope), Stage 2 derives OBLIQUE27
  (transpose), OBLIQUE117/153 (hflip/transpose + `64−` complement) and HORIZONTAL; plus the `3 × 16`
  `Wedge_Codebook` (`av1_wedge_cb_tbl`, packed `dir·64 + xoff·8 + yoff`), shape = TALL/WIDE/SQUARE. **3-source
  verified** (spec + libaom + dav1d, `compound_wedge.md`).
- **`av1_wedge_mask_build`** (Stage 3): per block, `xoff/yoff = 32 − ((off·dim)>>3)`, a perimeter-average
  `flipSign` canonicalization, and `Mask = raw` or `64−raw` per `inv = wedge_sign XOR flipSign`. Geometry
  uses the NOMINAL block dims (`av1_block_width/height`), the fill uses the edge-clamped extent — so a
  frame-edge wedge block gets the top-left subregion of the nominal mask, not a mask computed from clamped
  dims. Fills `Av1_McMask`, then the DIFFWTD blend/chroma path runs unchanged (`comp_mode == 2`).
- **The decode/encode un-gate**: both lanes now admit `type == COMPOUND_WEDGE`.

**Proofs** (`tests/av1_mc_driver.tcyr`, `tests/av1_intertile.tcyr`): a COMPREHENSIVE 288-checksum test —
every eligible size × 16 indices × 2 signs — position-weight-checksummed against the new spec-literal
`scripts/refs/wedge_ref.py`, catching any codebook / master / oblique-generation / `flipSign` / shape-class
error on any index/size/direction; two HAND-COMPUTABLE anchors (KAT-A VERTICAL, KAT-B HORIZONTAL) that pin
the ref port itself to spec-derived values; a clamped-fill witness for the nominal-vs-clamped geometry; and
a WEDGE round-trip (32×32 via SPLIT, both signs) EXHAUSTIVELY equal to the `av1_mc_pred_compound(comp_mode=2)`
oracle AND differing from AVERAGE. **Mutation-verified — 0 survivors** except the two provably-equivalent
transformations the spec's sign-convention analysis predicts (dropping the O117/O153 complement is exactly
cancelled by `flipSign`; an offset on a direction's invariant axis is a no-op) — a real transpose/generation
error in those same planes IS caught. The decode mode-threading + both gate lanes die in the round-trips.

**The adversarial review (2 dimensions, worktree-isolated, patch-applied):** mask-generation math CLEAN
(288 checksums + hand-derived anchors + Stage-2 transpose mutation-verified); wiring + bounds CLEAN (gate
mirror, `comp_mode` exclusivity, `Av1_WedgeMaster` reads bounded to `[8,55] ⊂ [0,64)` for every codebook
entry, `wedge_index` entropy-bounded to `[0,15]`). Two CONFIRMED findings, both fixed: (F1) `av1_wedge_mask_build`
checked the master-table OOM but not the codebook-table — a wild read on a specific OOM, now guarded
symmetrically; (F2) the nominal-vs-clamped geometry split had no test (mutating to clamped dims shipped
green) — now closed by the clamped-fill witness, mutation-verified.

## [0.7.89] - 2026-07-17

**COMPOUND DIFFWTD (MASKED) INTER PREDICTION.** A two-reference block with `comp_group_idx == 1` and
`compound_type == COMPOUND_DIFFWTD` now blends its two predictions through a PER-PIXEL difference mask —
where the two predictions disagree most, the mask leans toward one reference. This is the first MASKED
compound mode and reuses the 0.7.87/0.7.88 prep intermediates. Scope stays exactly here: WEDGE (the other
masked mode, `type == COMPOUND_WEDGE`) still needs a mask codebook and remains a later bite, refused on
both lanes.

### Added

- **The difference-weight mask** (spec 7.11.3.12): `av1_diffwtd_mask_build` fills a new per-luma-pixel
  `Av1_McMask` — `m = Clip3(0, 64, 38 + (Round2(Abs(t0-t1), (BitDepth-8)+ib) >> 4))`, inverted to `64-m`
  when `mask_type != 0`. Base 38, DIFF_FACTOR 16, AOM_BLEND_A64_MAX_ALPHA 64. The diff-normalization shift
  is bit-depth dependent (4 @8-bit, 6 @10/12-bit) — a naive hardcode passes 8-bit and silently fails
  ≥10-bit, so ≥10-bit KATs ship. **3-source verified** (`compound_diffwtd.md`).
- **The mask blend** (spec 7.11.3.14, `av1_mc_pred_compound` extended with `comp_mode`/`mask_type`):
  `Clip1(Round2(tmp0*m + tmp1*(64-m), ib+6))` — the `6` is AOM_BLEND_A64_ROUND_BITS (log2 of the mask-sum
  64). The AVERAGE/DISTANCE scalar path (`comp_mode == 0`) is untouched.
- **Chroma mask subsampling** (`av1_diffwtd_mask_at`): the mask is built ONCE on luma, then read subsampled
  for chroma — 4:2:0 = `Round2(2×2 luma-mask sum, 2)`, 4:2:2 / vertical = `Round2(2×1 sum, 1)`. Luma read
  indices are edge-clamped (defense-in-depth; a conformant decode never overhangs).
- **The decode/encode un-gate**: both lanes now admit `comp_group_idx == 1` when `type == COMPOUND_DIFFWTD`;
  the reject narrows to WEDGE only.

**Proofs** (`tests/av1_mc_driver.tcyr`, `tests/av1_intertile.tcyr`): the mask+blend against an INDEPENDENT
integer-MV oracle `(p0*m + p1*(64-m) + 32) >> 6` with `m` recomputed from the spec formula (8/10/12-bit,
both mask_type polarities, the mask proven to vary per-pixel, and DIFFWTD-differs-from-AVERAGE); a 4:2:0
CHROMA oracle that recomputes the luma mask + 2×2 average (witnessing both the subsample math and that the
mask is sourced from LUMA); Python-independent known-answers pinned from the new spec-literal
`scripts/refs/diffwtd_ref.py` (a third derivation, defeating a shared impl/inline-oracle error); and a
DIFFWTD round-trip (both mask_types) EXHAUSTIVELY equal to the `av1_mc_pred_compound(comp_mode=1)` oracle
AND differing from AVERAGE. **Mutation-verified — 0 survivors**: the combine shift, the diff-norm
bit-depth shift, the base/divisor/Abs/inversion, and the chroma subsample die in the driver's INDEPENDENT
oracle (the round-trip shares `av1_mc_pred_compound`, so it can't see combine-internal bugs); the decode
mode-threading and both gate lanes die in the round-trips.

**The adversarial review (3 dimensions, worktree-isolated, patch-applied):** mask+combine math CLEAN
(ref-port-matched, every witness bites); memory-safety CLEAN (the top-risk chroma-subsample × edge-clamp
proven safe at odd luma dims down to 1×1, no `Av1_McMask` overflow, no overflow/infinite-loop). One
CONFIRMED coverage finding — the DECODE-side WEDGE reject had no witness (a 64×64 block can't carry a wedge
symbol) — now CLOSED with a 32×32-via-SPLIT fixture that mints a WEDGE stream and drives it through the
decoder as the LAST sub-block (so mis-admission yields `DR_OK`, not a truncation error), mutation-verified.
A latent `av1_diffwtd_mask_at` `lw==0` negative-index read (unreachable via bitstream) was hardened with a
guard.

## [0.7.88] - 2026-07-17

**COMPOUND DISTANCE (jnt) INTER PREDICTION.** A two-reference block whose `compound_idx == 0` now blends
its two predictions with ORDER-HINT DISTANCE WEIGHTS instead of a straight average — the closer reference
gets more weight. This is the direct extension of 0.7.87 AVERAGE: identical prep intermediates, a weighted
combine. Scope stays `comp_group_idx == 0` (AVERAGE + DISTANCE); only masked wedge/diffwtd
(`comp_group_idx == 1`) remains refused `DR_ERR_UNSUPPORTED` on both lanes.

### Added

- **The distance-weight process** (spec 7.11.3.15): `av1_dist_wtd_fwd(s, fh, ref0, ref1)` returns FwdWeight
  (applied to ref0; BckWeight = 16 - FwdWeight to ref1) from the two clamped absolute order-hint distances —
  `d0 = dist1`, `d1 = dist0` (the spec's swap), `order = (d0 <= d1)`, then a 3-row ratio-search over
  `Quant_Dist_Weight = [2,3, 2,5, 2,7, 1,31]` selecting from `Quant_Dist_Lookup = [9,7, 11,5, 12,4, 13,3]`
  (every row sums to 16 = DIST_PRECISION). `av1_ref_dist` (`src/av1_frame.cyr`) =
  `Clip3(0, 31, Abs(get_relative_dist(OrderHints[ref], OrderHint)))`, reusing the existing 5.9.4
  `av1_get_relative_dist`. **3-source verified** (spec + libaom + dav1d, `compound_distance.md`) — NOT the
  hallucinated `{8,8},{7,9},{6,10}` an early web fetch produced (which also sums to 16 — the tables are
  pinned by EXACT pair, not sum).
- **The weighted combine** (`av1_mc_pred_compound`, generalized): `Clip1(Round2(tmp0*fwd + tmp1*bck,
  ib + 4))`. The `4` is DIST_PRECISION_BITS (weight-sum log2), not `ib`. AVERAGE is now the `fwd = bck = 8`
  special case, which is BIT-EXACT with the old `Round2(tmp0 + tmp1, ib + 1)` (`8·(t0+t1) >> (ib+4)` ≡
  `(t0+t1) >> (ib+1)`, proven + regression-witnessed). The decode dispatch computes the weights once per
  block from `seq`/`fh`/`ref0`/`ref1` (8/8 unless `compound_idx == 0`) and threads them per plane.
- **The decode/encode un-gate**: both lanes now admit `compound_idx == 0`; the reject narrows to masked
  compound only.

**Proofs** (`tests/av1_mc_driver.tcyr`, `tests/av1_intertile.tcyr`): the weighted combine against an
INDEPENDENT integer-MV oracle `(ref0*Fwd + ref1*Bck + 8) >> 4` (1024 px, incl. the `8/8`-equals-AVERAGE
bit-exact witness + a DISTANCE-differs-from-AVERAGE assertion); the weight procedure + `av1_ref_dist`
against the new spec-literal `scripts/refs/dist_wtd_ref.py` (equal → 7/9, the ref0/ref1 SWAP witness → 13
vs 3, the order boundary, the zero-distance / order-hint-off degenerate → Lookup[3]); the Quant tables
pinned to EXACT values; and a jnt DISTANCE round-trip (unequal-distance refs, Fwd=13) with decoded pixels
EXHAUSTIVELY equal to the `av1_mc_pred_compound(Fwd=13)` oracle AND differing from the AVERAGE oracle
(proving the decode threaded distance weights). **Mutation-verified — 0 survivors**: the combine shift and
weight pairing die in the driver's INDEPENDENT oracle (the round-trip can't see combine-internal bugs — it
shares `av1_mc_pred_compound`); the d0/d1 swap, the `order` boundary, and the table values die in the weight
tests; the decode weight threading dies in the round-trip. The complementary decomposition (independent
combine oracle + round-trip wiring witness) leaves no gap.

**The adversarial review (3 dimensions, worktree-isolated, patch-applied):** weight-math CLEAN (loop /
tables / swap / combine / AVERAGE bit-exactness all mutation-verified + Python-oracle-matched);
memory-safety CLEAN (`OrderHints[ref]` cannot OOB — every path guarantees `ref ∈ [1,7]` via ref-parse
validation + the compound guard + the belt-and-suspenders `ref1 != INTRA` check; no combine overflow; the
ratio search always terminates; order-hints-off is handled). A review-flagged addition — the `fwd_eq_bck`
compound_idx CDF-context fix (5.11.29) — was found UN-witnessable in this pre-conformance arc (it shifts a
single binary symbol's context, which a self-consistent round-trip cannot see fail, and empirically does
not change the coded bytes) and was **deferred with conformance testing** rather than shipped untested;
the compound_idx context stays `fwd_eq_bck = 0` (unchanged since 0.7.87), which is correct for drishti's own
round-trips and only matters against external jnt streams.

## [0.7.87] - 2026-07-17

**COMPOUND AVERAGE INTER PREDICTION.** A two-reference inter block now predicts from BOTH references
and averages them — the first compound mode. Scope is `COMPOUND_AVERAGE` only (`comp_group_idx == 0 &&
compound_idx == 1`); distance-weighted (jnt), wedge, diffwtd, inter-intra and non-SIMPLE motion stay
cleanly refused with `DR_ERR_UNSUPPORTED` on both lanes.

### Added

- **The compound (prep) precision path in `av1_mc_put_8tap`** (spec 7.11.3.2 InterRound / dav1d
  `prep_8tap`): a new `compound` flag makes each MC pass keep `ib` extra intermediate bits and SKIP
  `Clip1` — `ib = 4` (8/10-bit) / `2` (12-bit). Per path: 2D vertical round `>>6` (not `6+ib`); H-only
  or V-only 1D `>>(6-ib)`; integer (no-subpel) `<< ib`. The single-ref (`compound=0`) path is byte-for-byte
  unchanged. **3-source verified** (spec + libaom + dav1d).
- **`av1_mc_pred_compound`** — predicts ref0 into a new `Av1_McTmp` scratch and ref1 into `Av1_McOut`
  (each at `bit_depth+ib` precision via the prep path), then combines `Clip1(Round2(tmp0 + tmp1, ib+1))`
  (dav1d `avg_c`, PREP_BIAS = 0 — drishti carries signed i64 intermediates). `av1_mc_pred_block` was
  refactored into `av1_mc_pred_core(out, dst, ref, …, compound)` (validation + gather + emu-edge +
  `put_8tap` → `out`) with a thin single-ref wrapper, so the compound driver reuses the exact same
  gather/edge/kernel path twice.
- **The decode/encode un-gate** (`av1_intertile.cyr`): a compound block dispatches to
  `av1_mc_pred_compound` (ref0/mv0 + ref1/mv1) when `comp_group_idx == 0 && compound_idx == 1`, else the
  mirror gate on each lane latches `DR_ERR_UNSUPPORTED`. Compound requires `reference_select`. A block
  naming an unpopulated DPB slot for ref1 is refused `DR_ERR_BOUNDS` before any dereference (the
  `av1_mc_pred_core` `ref == 0` guard is the real backstop).

**Proofs** (`tests/av1_mc_driver.tcyr`, `tests/av1_intertile.tcyr`): the AVERAGE math against an
INTEGER-MV exhaustive oracle `(ref0 + ref1 + 1) >> 1` (1024 px, two distinct gradient refs, edge-clamped)
plus a subpel self-average sanity across all three prep paths (2D / H-only / V-only, each within 1 of the
single-ref prediction); a round-trip (skip=1 compound `NEW_NEWMV`, dual-ref DPB LAST→slot0 / ALTREF→slot6,
distinct gradients) with decoded pixels EXHAUSTIVELY equal to an INDEPENDENT `av1_mc_pred_compound` oracle
(4096 px); an adversarial missing-ref case (empty ALTREF slot → `DR_ERR_BOUNDS`, no OOB); and the
scope-gate reject on BOTH lanes for DISTANCE (`compound_idx=0`, enable_jnt_comp) and DIFFWTD
(`comp_group_idx=1`, enable_masked_compound) — minted by finishing the symbol encoder by hand after the
encode gate discards, then driven straight into the decode gate. **Mutation-verified — 0 survivors**: the
four prep shift widths + the combine shift, the decode dispatch / ref1 source / mv1 source, and both gate
clauses on both lanes (`||→&&`, and each clause dropped independently; DISTANCE witnesses `compound_idx`,
DIFFWTD witnesses `comp_group_idx`).

**The adversarial review (3 dimensions, worktree-isolated, patch-applied):** precision CLEAN (all four
paths + combine mutation-verified, plus an independent hardcoded-tap Python oracle matching all 64 px of a
2D-subpel interior block); memory-safety CLEAN (`Av1_McTmp` sizing / stride, no scratch aliasing — tmp0
survives the second prediction, overflow, missing-ref and hostile-dims all double-guarded and probe-verified
at 128×128). One CONFIRMED finding — the scope-gate REJECT path had zero test coverage on both lanes
(mutating `||→&&` shipped green) — now closed by the DISTANCE/DIFFWTD gate-reject tests above and
mutation-verified.

### Fixed

- **`av1_reset_block_context` (5.11.5) indexed the coeff-context strips ABSOLUTE, the rest of the
  path tile-relative** (the 0.7.84 review's recorded note, pre-existing intra-lane). The per-tile
  Above/Left level+DC strips are tile-relative everywhere else (the 0.7.50 `av1_coeff_ctx_col/row`
  rebase in coeffs, the 5.11.2 whole-strip clears), but the skip-block reset transcribed the spec's
  frame-absolute `MiCol >> subX` literally: on any non-first tile it cleared the WRONG slots (a
  prior block's stale levels survive to poison the next block's coeff contexts), and once
  MiColStart exceeded extent+pad it overran the tile-sized strip — an OOB heap write. Now rebased
  by the tile's plane origin (`- (MiColStart >> subX)`), one convention throughout. Inert in every
  shipping fixture (tile 0 rebases to identity; the all-skip inter scope never reads levels) —
  fixed ahead of the non-skip inter residual bite that would have made it live.
  Witnessed in `tests/av1_partition.tcyr` by (a) a poisoned-sentinel convention pin on a windowed
  4:2:0 tile — both candidate slot ranges sentineled, rebased must clear, absolute must survive,
  chroma subsampled rebase live — and (b) a decode-level windowed-tile test: a non-skip block's
  coeffs organically write culLevel/dcCategory at rebased slots, the skip block below must clear
  exactly those. Mutation-verified: the above and left loops each flipped back to absolute
  independently — 12 and 11 assertions red respectively; restore byte-identical, 27106/27106 green.

- **`use_128x128_superblock` was read but never gated — a 128-SB stream was silently mis-parsed,
  not rejected** (the 0.7.85 review's recorded note, pre-existing, codebase-wide; affects both intra
  and inter, since they share the SB loop). `av1_seq_use_128x128` (`src/av1_seq.cyr`) parses the
  flag, but the tile superblock loop (`av1_decode_tile`) hardcodes 64x64 SBs — it steps by `AV1_SB4`,
  calls `av1_decode_partition` with `BLOCK_64X64`, and `av1_residual` uses `sbMask=15` — so a sequence
  signalling `use_128x128_superblock=1` decoded only the top-left 64x64 of each superblock (wrong
  partition tree / positions, arithmetic-decoder desync) and returned `DR_OK` on garbage rather than
  rejecting the stream — a "trust no input byte" violation (CLAUDE.md). Now latched
  `DR_ERR_UNSUPPORTED` in `av1_frame_dec_new`, the one chokepoint every decode path shares
  (`av1_decode_frame`/`_ref`, `av1_decode_obus`, `av1_decode_stream`), before any tile runs.
  Witnessed in `tests/av1_decode.tcyr` (`test_frame_decode_sb128_rejected`): the valid `_plain`
  keyframe payload with `SB128=1` set now rejects `DR_ERR_UNSUPPORTED` (frame 0, no crash/garbage),
  while the byte-identical payload with `SB128=0` still decodes `DR_OK` — the flag is the sole gate
  input. Mutation-verified: removing the gate flips the test `UNSUPPORTED → DR_OK` (the 64x64
  mis-parse ships green); restore byte-identical, 195/195.

## [0.7.86] - 2026-07-17

**THE VAR-TX INTER RESIDUAL.** TX_MODE_SELECT non-skip inter blocks now decode — the luma transform
partition (`txfm_split`) is read and each leaf transform is reconstructed onto the MC prediction. This
un-gates the last tx-mode path (0.7.85 covered only TX_MODE_LARGEST / uniform tx).

- **`read_var_tx_size`** (spec 5.11.37) + the **`txfm_split` context** (spec 9.3): `av1_txfm_split_ctx`
  (`(Tx_Size_Sqr_Up != maxTxSz)*3 + (TX_SIZES-1-maxTxSz)*6 + above + left`) with `av1_get_above_tx_width`
  / `av1_get_left_tx_height` reading the frame **InterTxSizes / Skips / IsInters / MiSizes grids** — the
  spec keeps NO separate txfm strips; writing InterTxSizes per leaf IS the ctx update. New
  `Default_Txfm_Partition_Cdf` (21 binary contexts, spec §10, **3-source verified** vs libaom + dav1d) in
  `av1_noncoeffcdf.cyr`, absolute-offset pinned.
- **`transform_tree`** (spec 5.11.36): the luma leaf walk (recurse halving the longer side / quadrant when
  square until (w,h) fits the recorded `InterTxSizes` leaf, then `find_tx_size` + transform_block).
- **A per-4×4 `TxTypes` grid** (`AV1TILE_TXTYPES`, mirroring InterTxSizes): a var-tx block has MANY luma
  leaves each with its own `inter_tx_type`, so 0.7.85's single-scalar chroma co-location shortcut is
  replaced — each luma leaf broadcasts its TxType into the grid, chroma reads the co-located cell.
- **The encode inverse**: `av1_write_var_tx_size` (reproduces a target InterTxSizes layout) +
  `av1_transform_tree_encode` (per-leaf coeffs via the new `AV1FB_VARTX` plan). `av1_block_write_grids`
  gained a `write_intertx` flag so a var-tx block's per-leaf InterTxSizes survive the store (neighbour
  txfm_split ctx reads them). The decode/encode **un-gate**: `skip==0 && TX_MODE_SELECT && sub_size>BLOCK_4X4
  && base_q!=0`. `Av1Tile` 544→552, `Av1BlockInfo` 232→240 (layout-guard test updated).

**Proofs** (`tests/av1_intertile.tcyr`): the `txfm_split` ctx verified against the new spec-literal
`scripts/refs/var_tx_ref.py` (11 known answers across all context groups); round-trip (encode→decode) with
pixels compared EXHAUSTIVELY against an INDEPENDENT per-leaf oracle (MC + per-leaf `av1_reconstruct` with
each leaf's own tx type) — mono 16×16→4×TX_8X8, **4:2:0** (chroma co-locates the top-left leaf's type via
the grid), **mixed-depth** (8×8→4×TX_4X4, the depth-2 path), **32×32→16×TX_8X8** (depth-2 forced 8×8 leaf,
the depth-gate not the TX_4X4 gate), and an **InterTxSizes grid witness** (the per-leaf tx sizes survive the
store — a conformance detail the self-consistent round-trip can't see). All **mutation-verified — 8
mutations, 0 survivors**: the ctx group multiplier / neighbour polarity / sub-split term, the leaf-boundary
condition, the forced-leaf depth gate, the read ctx, the chroma co-location, and the InterTxSizes
suppression (the last two each needed a dedicated test the round-trip missed). The obsolete 0.7.85
non-skip-gated tests were removed (their premise — non-skip rejected — is gone); a null-vplan encode is
refused, not crashed.

**The adversarial review (15 agents, 4 dimensions, worktree-isolated) confirmed 10 findings — all fixed:**

- **A CRITICAL OOB heap write (reproduced)**: `read_var_tx_size` (and its encode twin `write_var_tx_size`)
  filled InterTxSizes across the full tx footprint with NO ROW_END/COL_END clamp — a var-tx block
  overhanging a non-64-aligned frame edge overran the frame-sized MI grid (heap overflow + neighbour
  InterTxSizes corruption), reachable from a legal/hostile bitstream. Fixed: clamp both fills to the tile
  window (mirroring `av1_block_write_grids`); witnessed by an edge-overhang canary test (mutation-verified).
  A "trust no input byte" violation caught before it shipped.
- **Two "dead code" test-adequacy gaps** (code correct, mutations survived): the `get_above/left_tx_width`
  **skip-inter neighbour** branch (`Block_Width`↔`Block_Height` survived — no test reached a block edge with
  a skipped-inter neighbour) and `transform_tree`'s **non-square (w>h / w<h)** recursion (every fixture was
  square). Closed with a direct skip-inter ctx test (non-square neighbour blocks pin width-vs-height) and a
  **16×8** var-tx round-trip; both mutation-verified.
- **Robustness (defensive)**: `av1_transform_tree_encode` now bounds the leaf cursor against the plan count;
  `av1_encode_block_inter` mirrors the decode compound / inter-intra / non-SIMPLE-motion scope gates.
- Deferred (documented, inert while deblock is off): var-tx luma `LoopfilterTxSizes` is written uniformly,
  not per-leaf; and the chroma co-location `Max()`/subsampling is exercised only at a plane origin.

Final: **38 suites / 27,420 assertions / 0 failed**; inter suite → 405.

## [0.7.85] - 2026-07-17

**THE NON-SKIP INTER RESIDUAL (uniform-tx).** A genuine non-skip inter block now decodes with the
reconstructed residual **added onto the motion-compensated prediction** — the first inter path that
codes coefficients. Scope: the UNIFORM-tx case (TX_MODE_LARGEST / ONLY_4X4, one uniform tx per plane, no
`txfm_split`); var-tx (TX_MODE_SELECT recursion) stays a cleanly-gated later bite.

- **Inter transform-type reads** — the missing piece, since the coeff loop was otherwise inter-ready.
  `av1_transform_type_decode/encode` gained the `is_inter` branch (reads/writes `inter_tx_type`), placed
  BEFORE the set dispatch because the tx-set enum collides (`AV1_TX_SET_INTER_1 == AV1_TX_SET_INTRA_1`).
  New `Default_Inter_Tx_Type_Set1/2/3` CDFs (spec §10, 3-source verified vs libaom `default_inter_ext_tx_cdf`
  + dav1d) into `av1_noncoeffcdf.cyr`'s TWO-tier blob (static builder + the `av1_ncdf_new` copy both grown);
  the `Tx_Type_Inter_Inv_Set1/2/3` + `Tx_Type_In_Set_Inter[4][16]` tables + accessors into `av1_txtype.cyr`.
- **`compute_tx_type` inter chroma** co-locates the luma TxType (uniform tx: the block's single luma type,
  threaded via a new `AV1TTC_LUMA_TXTYPE` slot), gated by `Tx_Type_In_Set_Inter`.
- **The inter residual driver** (`av1_intertile.cyr`): `av1_transform_block_inter` + `av1_residual_inter`
  (NO intra prediction — MC already wrote the pixels; `av1_coeffs_decode` with `is_inter=1` then
  `av1_reconstruct` ADDS residual onto the MC prediction), the paired encode lane
  (`av1_residual_inter_encode` reading a per-block residual plan via the new `AV1FB_RESID` slot), wired into
  `av1_decode/encode_block_inter` behind the **var-tx gate** (`skip==0 && TX_MODE_SELECT && sub_size>BLOCK_4X4
  && base_q!=0 → DR_ERR_UNSUPPORTED`, mirrored on both lanes). `AV1TILE_TX_MODE` is threaded in
  `av1_tile_set_inter_ctx`.

**Proofs** (`tests/av1_intertile.tcyr`, 98 → 166 assertions): non-skip inter blocks round-trip
(encode→decode) with pixels compared EXHAUSTIVELY against an INDEPENDENT oracle (MC via `av1_mc_pred_block`
+ residual via `av1_reconstruct`, both already reference-verified, composed with the KNOWN planted coeffs +
tx types) — per tx SET (INTER_1 8×8, INTER_2 16×16, INTER_3 32×32 IDTX), MONO + 4:2:0 (three-plane chroma
co-location), and the zero-residual (`all_zero`) non-skip path == pure MC. The 4:2:0 case caught a real
tx-type-vs-tx-size confusion in the test oracle (the decoder was correct) — the decoder path is sharp. Plus:
inter tx-type round-trip across all three sets, `compute_tx_type` chroma matching `scripts/refs/inter_residual_ref.py`
(spec-literal), absolute-offset CDF/table pins, and the var-tx scope gate (both lanes refuse). All
**mutation-verified — 11 mutations, 11 killed, 0 survivors**: symbol-count/dispatch per set, inverse-map +
membership transcription, the two-tier CDF allocation trap, the `AV1TTC_LUMA_TXTYPE` thread, `is_inter`
routing, the residual/reconstruct calls, and the var-tx gate. A `Av1BlockInfo` layout-guard test caught the
struct growth (224→232) — updated.

**The adversarial review (14 agents, 4 dimensions, worktree-isolated) confirmed 5 findings + 2 uncertain,
all folded in:**
- **THE MAJOR (test-adequacy, the [[cdf-blob-tests-must-pin-absolute-offsets]] lesson): round-trip
  circularity.** Wrong interior inter-tx CDF values, a flipped membership entry, and an inverse-map swap
  all SURVIVED the suite — every test round-trips through drishti's OWN encoder with the SAME table, so a
  symbol survives any monotonic CDF. Fixed with FULL absolute-offset pins: all 59 CDF entries + 30 inverse
  entries + 64 membership entries checked against `scripts/refs/inter_residual_ref.py` (now emitting the
  authoritative values). The three previously-surviving mutants are now killed.
- **A real encode/decode desync** (minor, malformed-plan robustness): the encode lane derived the chroma
  tx type from the plan's luma type UNCONDITIONALLY, but when the luma tx is all-zero NO `transform_type`
  symbol is written — the decoder derives DCT_DCT. Fixed: the encoder now uses the effective luma type
  (DCT_DCT when luma `eob==0`). Witnessed by a deterministic byte-comparison (a 1D-scan-class plan luma
  type must produce byte-identical output to DCT_DCT).
- **Lossless chroma LoopfilterTxSizes** recorded the uv max-rect tx instead of TX_4X4 (intra/spec
  divergence, harmless today — deblocking is off under coded_lossless). Fixed to clamp TX_4X4 for every
  plane when lossless; witnessed.
- **Coverage** added: `reduced_tx_set` (routes 16×16 inter → INTER_3) and rectangular tx-set selection
  (TX_16X8/8X16 → INTER_1, TX_16X32 → INTER_3, round-tripped); the one-luma-tx-per-≤64×64-block invariant
  (the chroma co-location precondition) pinned. `reduced_tx_set` is now threaded from the frame header in
  `av1_tile_set_inter_ctx` (a latent fix — the inter path previously took it only from `av1_tile_new`).
- Spawned (pre-existing, codebase-wide, out of this bite's scope): `use_128x128_superblock` is read but
  never rejected — a 128-SB stream is silently mis-parsed (the SB loop is 64×64-only). Flagged for a
  frame-level UNSUPPORTED gate.

Final: **38 suites / 27,352 assertions / 0 failed**; inter suite 166 → 343.

## [0.7.84] - 2026-07-16

**THE INTER TILE DECODE — the milestone of the inter arc.** A genuine AV1 inter frame decodes
end-to-end: raw entropy-coded bytes → the complete mode-info decode (0.7.62–0.7.83) →
motion-compensated pixels from a DPB reference, through `decode_block`/`decode_tile` and
`av1_decode_stream`.

- **New module `src/av1_intertile.cyr`** (after av1_dpb, per the enum-visibility rule; the block/tile
  dispatchers forward into it): `av1_tile_set_inter_ctx` (frame handles + shared frame-addressed MV +
  SkipModes grids + reusable scan records + the cdef bundle), `av1_decode_block_inter` (the 5.11.15
  driver → the skip scope gate → `compute_prediction` per plane via `av1_mc_pred_block` from
  `av1_dpb_ref_frame` → the 5.11.4 storage loops + SkipModes + LoopfilterTxSizes), the paired
  `av1_encode_block_inter`, and the `av1_decode/encode_inter_tile` drivers (intra contexts + the four
  per-tile adaptive inter CDF families). Scope gates reject `DR_ERR_UNSUPPORTED`, each roadmap-tracked:
  the non-skip inter residual, compound averaging, inter-intra blending, OBMC/warp, scaled refs.
- **`Av1Tile` grew 424 → 544** (the inter context + `AV1TILE_IERR`, a STICKY inter-lane error latch —
  the partition walk discards block returns, so gate/scope errors latch per block and the tile driver
  surfaces them; later blocks no-op once latched). `av1_tile_share_grids` shares the new grids.
- **Frame/stream wiring**: `Av1FrameDec` carries DPB + refs (`av1_frame_dec_set_inter`);
  `av1_frame_dec_group` routes non-intra frames to the inter tile (UNSUPPORTED without a DPB — never
  silent garbage); `av1_decode_frame_ref` threads the state; `av1_decode_stream` feeds its DPB + refs
  into both the FRAME-OBU and TILE_GROUP paths.

**The milestone proof** (`tests/av1_intertile.tcyr`, 58 assertions): a gradient reference
(`(x + 2y) & 255`, distinct at every shift) in the DPB; all-skip NEWMV tiles decode and the pixels are
compared EXHAUSTIVELY against an INDEPENDENT `av1_mc_pred_block` computation (no shared code above the
MC driver itself) — integer MV (4096 px), sub-pel (8-tap taps live), dual-filter (SMOOTH-x/SHARP-y,
`en_dual`), and a 2×2-superblock 128×128 frame with four distinct MVs (16384 px; per-block scan-ctx
reconfiguration + both neighbour-threading directions + per-quadrant MI-grid values). The spot KAs
initially had the MV sign backwards — the exhaustive oracle overruled the author, per design. Plus: the
frame-level route equals the tile-level decode; no-DPB rejects UNSUPPORTED; a leaf-built non-skip
payload is REJECTED at the scope gate (never mispredicted); the SkipModes store pinned via a planted
sentinel; MI/Skips grid population asserted.

**The byte-stream layer**: a bit-exact NON-still sequence header + KEY and INTER frame-header builders
(every field's packing commented, verified by parse-back — every built byte consumed, 13 field pins),
then TD + SEQ + KEY(fh+tile) + INTER(fh+tile) through `av1_decode_stream`: two frames decode from pure
bytes, the inter frame is the output, the DPB updates. (The intra encode lane is skip-only, so the
in-stream reference is flat — this layer pins parse → threading → routing; pixel strength lives in the
gradient record-level tests. A content-bearing stream E2E arrives with the non-skip encode lane,
roadmap.md.)

All **mutation-verified — 13 mutations, 11 killed, 2 tracked residuals**: MV row/col swap → 6 failures,
filt swap → 1 (after the dual-filter case), ref-slot swap → crash caught, plane-origin swap → 1 (after
the multi-SB case), the skip scope gate dropped → 1, the inter dispatch dropped → 14, MI store dropped →
crash caught, the sticky latch unsurfaced → 1, SkipModes store dropped → 1 (after the sentinel), plus
the null-`plan_tx` crash found live during development. TRACKED RESIDUALS (roadmap.md): the skip-ctx
neighbour THREADING is mutation-resistant while every block is skip=1 (all candidate CDF rows favor
skip; becomes killable with mixed skip patterns in the non-skip bite), and the in-tile skip-mode ctx is
exercised only at zero (skip_mode needs compound refs).

**The adversarial review (36 agents, 4 slices) confirmed 16 findings — all folded in:**

- **THE MAJOR (a real spec deviation the mono-fixture monoculture hid): sub-8×8 chroma.** For a block
  whose chroma unit SPANS SIBLING blocks (bw4 or bh4 = 1 under subsampling), spec `compute_prediction`
  predicts the FULL even-aligned unit at the HasChroma block using the SIBLINGS' MVs from the MI grid —
  the per-block footprint MC emitted stale frame contents as chroma (reproduced: 12 of 16 U pixels never
  written, decode accepted DR_OK). Fixed per the "never silent garbage" convention: a **geometry gate on
  BOTH lanes** rejects sibling-span chroma blocks `DR_ERR_UNSUPPORTED` BEFORE any symbol work (the
  sibling-MV chroma loop is its own bite, roadmap.md). Witnessed decode-side by a LEAF-BUILT 4:2:0
  8×8 VERT payload and write-side by the mirrored plan refusal.
- **Lossless TxSize**: skip-inter blocks now honor `read_tx_size`'s Lossless early-out (base_q 0 →
  TX_4X4, both lanes) instead of max-rect — the recorded InterTxSizes/LoopfilterTxSizes were wrong for
  lossless streams.
- **The ICDEF cdef-plan slot**: now COPIED from `set_cdef_ctx` (it was hard-zeroed with a comment
  promising "the encode lane sets it" — nothing did), and a cdef-wired encode tile WITHOUT a plan is
  refused up front instead of null-dereffing in `av1_write_cdef` on a non-skip block.
- **Test-adequacy repairs** (each review-confirmed survivable, each now mutation-killed): 4:2:0
  three-plane two-SB E2E with per-plane exhaustive oracles (chroma had ZERO coverage; two SBs because at
  the origin the extent clamps mask a dropped subsampling shift); reference-frame SELECTION pinned
  (GOLDEN → DPB slot 3 with a DIFFERENT frame in slot 0 — hardcoding LAST or slot 0 was
  oracle-invisible); a NON-SB-aligned 48×48 frame pins the visible-extent clamps (exhaustive + raw
  border-zero probes — deleting both clamps had survived); tile-window availability pinned DIRECTLY on
  `av1_inter_block_setup` (frame-absolute `r>0/c>0` had survived); `share_grids`' MVGRID/SKIPMODES
  entries pinned structurally (incl. set_inter_ctx preservation); encode-lane IERR surfacing witnessed
  (buffer 0 + out_len 0); the write-side LFTX store pinned; the KEY header gets its own parse-back (9
  field pins) and the INTER parse-back pins frame_height.
- **13 more mutations, ALL killed** (after two test-strengthening rounds the campaign itself forced):
  both chroma-span gates, both lossless overrides, ref-hardcode at the lookup AND slot-hardcode in the
  DPB, both clamps, frame-absolute avail, the share entries, the ICDEF copy, the encode IERR surface,
  chroma-never-predicted (paired), chroma-shift-dropped (paired).
- Recorded, not in this cut: `reset_block_context`'s absolute-vs-rebased strip indexing (pre-existing on
  the intra lane, inert in the all-skip scope — flagged for the non-skip bite); square-fixture geometry
  and byte-granular tail consumption in the header parse-backs (note-level; heights now pinned).

Suite: `tests/av1_intertile.tcyr` 58 → 98 assertions.

## [0.7.83] - 2026-07-16

**Inter prediction — `inter_frame_mode_info` (spec 5.11.15), the OUTER DISPATCH.** The last mode-info
layer before the inter tile decode: neighbour preamble → `inter_segment_id(1)` → `read_skip_mode` →
skip → `inter_segment_id(0)` → the cdef splice → the delta positions → `read_is_inter` → the
inter/intra fork.

- **`Skip_Mode` CDF** (§10 `Default_Skip_Mode_Cdf[3]`) — refcdf blob 168 → 177, rows pinned per-value
  at absolute offsets in the layout test.
- **`av1_read_skip_mode(_sym)`** (5.11.11) — the full six-condition gate (three segment features /
  `!skip_mode_present` / either dimension < 8 → forced 0, NO symbol); ctx (0..2) is
  AboveSkipMode + LeftSkipMode, caller-derived until the tile bite (roadmap.md).
- **`av1_read_is_inter`** — the 5.11.15 four-way selection over the 0.7.68 leaf (renamed
  `av1_read_is_inter_sym`): skip_mode → 1; seg REF_FRAME → its parse-clipped datum ≠ INTRA; seg
  GLOBALMV → 1; else `@@is_inter` at the derived ctx.
- **`Av1BlockInfo`** + **`av1_inter_frame_mode_info`** — the outer driver: builds the 5.11.15 neighbour
  cache (`av1_nbctx_setup`) at the spec's preamble position, then dispatches into the 0.7.82
  orchestrator. Deferred features gate hard as `DR_ERR_UNSUPPORTED` **consuming nothing** —
  segmentation reads, delta-q/lf, and the intra fork (each roadmap-tracked); the cdef splice mirrors
  the intra path's 0.7.32 record. Paired **`av1_write_inter_frame_mode_info`** inverse.

Verified against a new committed spec-literal port (`scripts/refs/inter_frame_ref.py` — the 5.11.11
gate table, the is_inter selection, five outer schedules). Tests: leaf round-trips at every ctx +
per-value §10 pins; the gate driven both ways per condition; dispatch conformance (leaf-written
fall-through); four full outer round-trips (plain inter / skip_mode / present-off / size-closed)
behind the `0xA5` marker; UNSUPPORTED gates proven to consume **nothing** via marker-only streams —
a mutation showed plain return-code asserts are blind here (a dropped gate lands on UNSUPPORTED via
the downstream intra fork by accident); hostile nulls + mi_size boundaries.

All **mutation-verified — 25 mutations, 0 survivors** (14 author + 11 review-driven): each 5.11.11 gate
condition dropped/shifted → 1/1, the skip forcing dropped → 2, the is_inter skip_mode forcing dropped →
2 and the datum test inverted → 2, the nbctx preamble crippled → 6, the skip ctx hardcoded → 3, each
UNSUPPORTED gate dropped → 2/2/1 (killed only after the marker-only hardening — two initially SURVIVED
the return-code asserts), the skip_mode CDF base shifted → 6, and a WRITER-only present-check drop → 2.
Two harness patterns initially aliased into the writer's identical gate block — caught as PATTERN ERRORs
by the unique-anchor discipline. Review-driven: the cdef splice scrambled → 2 and deleted → 2, each
seg-feature gate condition deleted → 2/2/2, the is_inter branch swap → 1, skip_mode ctx hardcoded in
BOTH drivers → 3, the skip threading zeroed in both → 4, mi_size hardcoded into both skip_mode calls →
1, the Av1BlockInfo layout shrunk → 2, and the unrepresentable-record guard reverted → 6.

4-slice adversarial review (isolated worktrees, `sawCode` tripwires, reproduce-in-worktree refuters,
new-mutant discipline; the workflow itself survived an API-outage marathon — six all-529 void
completions were correctly discarded as non-reviews before the seventh ran 38 agents): **17 findings
confirmed (7 major), 0 refuted — all closed in-cut**:
- **Code**: the writer silently desynced on records the 5.11.11/5.11.15 gates cannot code —
  `av1_write_skip_mode` now surfaces a closed-gate `skip_mode = 1` as `DR_ERR_BOUNDS`,
  `av1_write_is_inter` checks every forced path AGREES with the record, and the driver rejects the
  inconsistent `skip_mode = 1 / skip = 0` coupling (the unrepresentable-input convention, third time
  it has caught a writer).
- **Tests**: the cdef splice was completely unexercised in BOTH drivers (now driven with a live ctx —
  the decoded index must LAND in the reader's grid, and a skip = 1 block must leave it untouched); the
  three seg-feature closures were **falsely verified** — their asserts ran after the marker was already
  consumed, and even per-case trailing literals passed by arithmetic-coder luck on a single
  high-probability binary symbol (measured: three deletion mutants survived twice) — the deterministic
  fix plants a `skip_mode` SYMBOL with value 1 right after the gated call so a wrongly-consuming gate
  fails by VALUE; the 5.11.15 REF_FRAME-beats-GLOBALMV priority pinned with both features active;
  write-side forced-path agreement asserts; leaf-built OUTER conformance streams (the skip-mode form at
  a nonzero ctx; the ref port's F5 at 4x8 with threaded neighbour-skip ctx) killing the symmetric
  ctx/size/threading mutants; the `Av1BlockInfo` layout pinned absolutely.

## [0.7.82] - 2026-07-16

**Inter prediction — `inter_block_mode_info` (spec 5.11.23), THE ORCHESTRATOR.** Every inter mode-info
subsystem built across 0.7.62–0.7.81 now composes into the complete per-block decode, in the spec's exact
read order: `read_ref_frames` → `isCompound` → `find_mv_stack` → YMode (skip_mode fixed
`NEAREST_NEARESTMV` / seg SKIP|GLOBALMV fixed `GLOBALMV` / `@@compound_mode` / the
`@@new_mv`–`@@zero_mv`–`@@ref_mv` chain) → the DRL loops → `assign_mv` → `read_interintra_mode` (with its
`RefFrame[1] = INTRA_FRAME` side-effect applied between stages) → `read_motion_mode` (which sees the
POST-interintra `RefFrame[1]`) → `read_compound_type` → the interp-filter tail.

- **`Av1InterBlock`** (`src/av1_intermode.cyr`) — the block-level output record: refs / isCompound /
  YMode / RefMvIdx / Mv[0..1] / motion_mode / interp_filter[0..1] + embedded interintra and
  compound-type records; layout pinned absolutely (II ends at CT, CT ends at SIZE).
- **`av1_inter_block_mode_info`** — the driver. The block's refs and GLOBAL-MV candidates are installed
  into the scan ctx HERE (they depend on the just-decoded refs — `setup_global_mv` per ref, `GmType`
  guarded for the post-interintra `INTRA_FRAME`/`NONE`); `find_mv_stack` then runs on the configured ctx.
  Persistent 2×`Av1Mv` scratch (`av1_ibmi_scratch`). Hostile guards: null out/ctx/ws, and a seg
  REF_FRAME datum of 0 (INTRA) reaching the inter path → `DR_ERR_BOUNDS` (5.11.15 derives `is_inter = 0`
  from it, so a conformant stream cannot get here).
- **`av1_write_inter_block_mode_info`** + the **`av1_write_assign_mv_*`** family — the full encoder
  inverse; `write_assign_mv_list` mirrors the reader's predictor derivation and emits the NEWMV diff.
- Four new seq accessors (`av1_seq_enable_interintra_compound` / `_masked_compound` / `_dual_filter` /
  `_jnt_comp`).

### Fixed
- **Development-caught writer bug** (by the interintra test case's marker, before any review): the
  inverse applied the 5.11.28 `RefFrame[1]` side-effect by checking `SETREF1` — a READER output the
  source record never carries — so writer and reader diverged on `ref1` and desynced from
  `read_motion_mode` onward. The spec assigns `RefFrame[1]` inside `if (interintra)`: the writer now
  keys on the interintra flag itself, gated `!isCompound && !skip_mode`.

Verified against a new committed spec-literal port (`scripts/refs/inter_block_ref.py` — the 5.11.23
SYMBOL SCHEDULE: group order/presence, `get_mode`, `has_nearmv`, the DRL read-count model, 11 labeled
schedules). Tests: 12 full-path round-trips through driver + inverse behind the `0xA5` literal marker —
single NEWMV/NEARESTMV/NEARMV+DRL/GLOBALMV(IDENTITY and TRANSLATION with a real (1,2) global vector) /
LOCALWARP / fixed-filter; compound NEAREST_NEARESTMV / NEW_NEWMV+two-DRL+two-MV; skip_mode (a
marker-only stream — not one symbol coded); skip-beats-seg priority; interintra (the
`ref1 → INTRA_FRAME → motion_mode forced SIMPLE` interaction end-to-end); seg GLOBALMV; hostile nulls +
the INTRA-datum reject; record-layout pins.

All **mutation-verified — 20 mutations, 0 survivors** (12 author + 8 review-driven): set_refs dropped →
40 failures, the global-MV install zeroed → 2, skip-vs-seg order → 4, compound/single mode-reads
swapped → 47, DRL forced 0 → 7, compound assign lists swapped → 4, the interintra side-effect dropped →
4, motion_mode handed the pre-ii ref1 → 3, compound_type handed interintra=0 → 1, the interp tail
handed SIMPLE → 1, the skip YMode default corrupted → 2, single assign routed through list 1 → 6;
review-driven: reader-only mv_ctx=1 → 2, the setup_global_mv position swap (paired AND reader-only) →
2/2, set_global reordered after find_mv_stack → 1, the writer ref1 guard reverted → 2, en_dual
wired from en_jnt → 6, force_int threading dropped → 3, mi_size hardcoded → 6.

4-slice adversarial review (isolated worktrees, `sawCode` tripwires, reproduce-in-worktree refuters,
new-mutant discipline): **15 findings confirmed (4 major), 1 refuted — all closed in-cut** with one code
fix, one reference-port fix, and a hardening package whose 8 mutant classes all now die:
- **Code**: the writer's interintra `RefFrame[1]` side-effect lacked the full 5.11.28 coding gate — an
  uncodable interintra record (enable off, or a block outside 8x8..32x32) silently desynced; now
  surfaced as `DR_ERR_BOUNDS` (the unrepresentable-input convention).
- **Reference port**: the reviewers caught THREE WRONG ROWS in `inter_block_ref.py` (cases 4/8/10 had
  `needs_interp`/motion-branch inputs copied across rows instead of derived) — the known-answer source
  itself was buggy; fixed and re-derived per-case.
- **Tests**: the global-MV threading was dead wiring (square fixtures + IDENTITY/TRANSLATION models) —
  killed by a ROTZOOM fixture at an ASYMMETRIC position with a mv_ref.py-derived value pin (col 11) and
  a GLOBALMV-neighbour substitution case; the `mv_ctx=0` wiring was round-trip-invisible (identical
  default CDFs adapt in lockstep) — pinned by asserting the adaptation COUNT lands in ctx 0 and not
  ctx 1; seq-enable separation (en_dual, en_ii, all-off compound), force_int/allow_hp variation,
  mi_size variation (8x8/64x64), the II-wedge and CT-group-1 paths, a leaf-built conformance schedule
  (kills paired wiring bugs), and the b7 `CT_TYPE=0`-aliases-WEDGE fixture accident.

## [0.7.81] - 2026-07-16

**Inter prediction — `read_ref_frames` (spec 5.11.25), the reference dispatcher +
`seg_feature_active` (5.11.14).** The next orchestrator toward `inter_block_mode_info`: RefFrame[0..1]
now resolves through the full spec dispatch.

- **`av1_seg_feature_active`** (`src/av1_frame.cyr`) — 5.11.14: `segmentation_enabled &&
  FeatureEnabled[segment_id][feature]`, plus the missing `SEG_LVL_SKIP = 6` / `SEG_LVL_GLOBALMV = 7`
  constants. Defensive: out-of-range segment/feature indices read nothing and report inactive (callers
  wanting a hard error validate first — the driver does).
- **`av1_read_ref_frames`** (`src/av1_intermode.cyr`) — the dispatcher. Three no-symbol paths, in spec
  order: `skip_mode` → the frame header's `SkipModeFrame` pair (5.9.23); an active `SEG_LVL_REF_FRAME` →
  its parse-clipped (5.9.14) `FeatureData` ref verbatim (including the 0 = INTRA datum) + `NONE`; an
  active `SEG_LVL_SKIP` or `SEG_LVL_GLOBALMV` → `(LAST, NONE)`. Otherwise `@@comp_mode` is coded only
  when `reference_select && min(bw4, bh4) >= 2` (else forced SINGLE, no symbol) and the 0.7.69 compound /
  0.7.68 single tree runs with its 0.7.75/0.7.76-derived contexts. Hostile guards (segment_id, MiSize)
  reject before any symbol is consumed. The ctx records fill a lazily-allocated **persistent scratch**
  (`av1_rrf_scratch`) — a per-call arena alloc in a per-block path would grow without bound (the 0.7.60
  lesson).
- **`av1_write_ref_frames`** — the gate-replaying encoder inverse; `is_comp` derives from
  `r1 > INTRA_FRAME` (NONE = -1 and INTRA_FRAME = 0 both classify single, matching 5.11.23's isCompound).

Verified against a new committed spec-literal port (`scripts/refs/ref_frames_ref.py`: the dispatch +
`seg_feature_active`, 15 labeled cases including both priority orderings — skip_mode beats seg
REF_FRAME, REF_FRAME beats SKIP on the same segment). Tests: every dispatch path round-tripped both
ways behind the 8-bit `0xA5` literal marker; decode-side conformance streams hand-built with the LEAF
writers (pinning that the forced-SINGLE gate codes **no** comp_mode symbol at 4x8/8x4 and codes it at
the exact 8x8 boundary); the parse-clip boundary data values 0 and 7 land verbatim; guard boundaries
pinned at BOTH edges (segment_id −1/0/7/8, MiSize −1/21/22/25 — the 0.7.80 review lesson); an
adaptive-CDF lockstep case; writer-side guard parity.

All **mutation-verified — 28 mutations, 0 survivors** (17 author + 11 review-driven): each dispatch path
dropped (skip_mode → 4 failures, SEG_REF → 7, SKIP-term → 1, GLOBALMV-term → 1), the wrong feature's
data → 3, the reference_select gate dropped → 3, the min gate `>=2`→`>=1` → 4 and `>=2`→`>=3` → 5, the
comp_mode dispatch inverted → 34, the single path fed the compound ctx filler → 18 **and its mirror**
(the compound path fed the single filler) → 6, the skip-pair index swap → 2, the WRITER dropping
SEG_REF → 3, a **paired** reader+writer SEG_REF drop → 4 (the ref-port-pinned expectations catch it — a
round-trip alone cannot), both index guards weakened → 2/2, and `seg_feature_active` ignoring
`segmentation_enabled` → 2. One harness pattern initially aliased into the motion-mode pair's identical
guard+skip sequence — caught as a PATTERN ERROR by the unique-anchor discipline (0.7.80's lesson paying
for itself), re-anchored, killed.

4-slice adversarial review (isolated worktrees, `sawCode` tripwires, reproduce-in-worktree refuters,
instructed to invent NEW mutant classes rather than re-run the author's list): **9 findings confirmed
(2 major, 7 minor), 0 wrong decodes on valid streams — all closed in-cut** with one code change and a
hardening test whose 11 mutants all now die: the writer's comp_mode gate was entirely unpinned through
the paired round-trip (closed/boundary states never driven; writer-only gate mutants survived → three
paired cases at 8x8 / 4x8 / ref_select-off); a single shared nb fixture made `comp_mode_ctx` = 0
everywhere (a hardcoded-ctx mutant survived → a provably nonzero-ctx fixture, pinned `== 1`, + a
leaf-built conformance case); the SEG_LVL_SKIP/GLOBALMV constant values were circular through the
constants themselves (→ absolute-slot pins at literal 6/7, the CDF-blob offset rule applied to
segmentation); a **precondition violation in the writer produced DR_OK + an unparseable stream** (a
compound pair with the gate closed emitted the compound tree the reader never parses — now surfaced as
`DR_ERR_BOUNDS`); the `r1 == INTRA_FRAME` single-classification boundary, the writer's negative-edge
guards, and the first-invalid `seg_feature_active` probes were vacuous (planted-alias + boundary cases
added); the persistent-scratch layout contract is now pinned (`AV1CCTX_SIZE == 72`, last slot ends at
size; residual documented: an alloc-site literal shrink is invisible — the arena has no red zones).
One earlier notification for this review carried a plausible but **unverifiable** result (empty output
file, journal mid-run) whose central claim failed live reproduction — discarded; only the journal-backed
completion was recorded. Details in `docs/development/state.md`.

## [0.7.80] - 2026-07-16

**Inter prediction — `read_motion_mode` (spec 5.11.27), the full gating driver + `is_scaled`.** The last
gating orchestrator: composes the 0.7.71 leaf reads (`av1_read_motion_mode_sym` / `av1_read_use_obmc`) with
the 0.7.79 warp-sample leaves into the complete 5.11.27 decision.

- **`av1_is_scaled`** (`src/av1_frame.cyr`) — does a reference frame use scaling? The stored ref's
  `RefUpscaledWidth` / `RefFrameHeight` are compared against the current `FrameWidth` / `FrameHeight` as
  14-bit ratios (`REF_SCALE_SHIFT = 14`), rounded with `+ FrameWidth/2`; "unscaled" is exactly `1 << 14` on
  **both** axes. The width/height asymmetry is the spec's: the ref contributes its *upscaled* width
  (superres never changes height). Hostile guards: a refFrame outside LAST..ALTREF, a lying
  `ref_frame_idx` slot, or zero frame dims report "scaled" instead of reading OOB — conservative, since
  scaled-ref MC is rejected anyway.
- **`av1_read_motion_mode`** (`src/av1_intermode.cyr`) — the driver. Early SIMPLE **without a symbol** on:
  `skip_mode` / `!is_motion_mode_switchable` / `min(w, h) < 8` / a GLOBALMV-family block whose global model
  is beyond TRANSLATION (only tested when `!force_integer_mv`) / compound / inter-intra
  (`RefFrame[1] == INTRA_FRAME`) / no overlappable inter neighbour. Then `find_warp_samples` runs
  (NumSamples also feeds `warp_estimation` later), and
  `force_integer_mv || NumSamples == 0 || !allow_warped_motion || is_scaled(RefFrame[0])` picks
  `@@use_obmc` (OBMC/SIMPLE) over `@@motion_mode` (3-symbol). The paired `av1_write_motion_mode` replays
  the gate and emits exactly the symbols the reader consumes.
- The 0.7.71 leaves take the `_sym` suffix (`av1_read/write_motion_mode_sym`) so the driver owns the plain
  name — the leaf = `_sym` / driver = plain convention (cyrius silently shadows duplicate fn names).

Verified against a new committed spec-literal port (`scripts/refs/motion_mode_ref.py`: the 5.11.27 branch
decision + `is_scaled`). Tests: per-gate round-trips driven **both** ways ending in an 8-bit `0xA5` literal
marker; decode-side **conformance** cases whose symbol streams are hand-built with the *leaf* writers — a
gate bug shared by the driver and its inverse round-trips cleanly, and these cases are what catch it;
driver side-effects (ws zeroed on gated paths, filled on the warp branch) + hostile inputs
(ref0 / MiSize / null out|ws → bounds error, no symbol consumed).

All **mutation-verified — 21 mutations, 0 survivors**: each of the 7 early gates dropped (skip_mode → 6
failures), `<8` → `<=8` → 2, GmType `>` → `>=` → 2, the global gate ignoring force_integer_mv → 5, each of
the isCompound/ref1/overlappable terms → 4/2/4, find_warp_samples skipped → 14, each of the 4 OBMC triggers
dropped → 5/5/4/4, use_obmc mapping inverted → 10, the warp branch reading the wrong symbol → 13, the
writer inverse against SIMPLE → 6, a **paired** reader+writer is_scaled drop → 2 (killed only by the
conformance tests — the round-trip alone is blind to it), the is_scaled rounding dropped → 2,
FRAME_W-for-UPSCALED_W → 11, the y-denominator swap → 3, and both index guards → 1/1 (made observable by
planting matching dims at the exact aliased offsets an unguarded read hits).

### Fixed
- Two mutants initially survived — both **test** weaknesses, not code defects: (1) a single binary marker
  symbol can decode correctly by luck after a one-symbol desync — replaced with an 8-bit `0xA5` literal
  (1/256 survival); (2) the slot `-1` guard-alias test planted its y-axis value at the wrong offset
  (`UPSCALED_W[7]` instead of `FRAME_H - 8` = `FRAME_W[7]`), so the unguarded read returned "scaled" anyway
  and the guard was unfalsifiable. Both fixed and re-run to kills.
- The first mutation-harness pattern for the skip_mode gate silently matched `av1_write_compound_type`'s
  identical line earlier in the file (first-occurrence replace) — mutations must be anchored on unique
  context. The accident exposed a real pre-existing gap: the compound-type **writer's** skip gate had no
  killing test (0.7.73 scope). **Closed in this cut** via a spawned follow-up session, merged back in:
  `ct_marker_rt` / `test_comptype_nosym_marker` trail the compound-type write with the 0xA5 literal marker
  in both CDF modes for both no-symbol gates (skip_mode and !is_compound) — the reader consumes zero
  symbols on those paths regardless, so only a marker can prove the writer leaked nothing.
  Mutation-verified: the original surviving mutant now fails 2 assertions.

4-slice adversarial review (isolated worktrees with the uncommitted bite copied in, `sawCode` tripwires,
every finding verified by two reproduce-in-worktree refute agents): **6 findings, 5 confirmed — all fixed
in this cut.** A mid-review-stale `dist/` (regenerated + re-verified); **two majors in test adequacy** —
the global gate's y_mode restriction was untested (an `if (1)` mutant for the GLOBALMV-family check
survived the whole suite; closed with NEWMV + ROTZOOM/AFFINE warp-branch cases) and the hostile guards'
boundaries were unpinned (three off-by-one mutants survived together; closed with ALTREF / MiSize 21 / 22 /
negative / slot-7 boundary cases); a minor (the divide-by-zero backstop had zero coverage — its deletion
now crashes the suite red); and a stale marker comment. The one refuted finding died to the best kind of
evidence: the refute agent fetched the spec's own YMode table, proving the ref port's numbering is
spec-faithful. All five review mutants re-run post-fix and killed (4 / 3 / 1 / 1 / SIGFPE), 0 survivors.
Also folded in as self-hardening: the test scan-ctx now carries the compound ref pair for compound cases
(`NONE` otherwise — faithful to `find_mv_stack` running before 5.11.28's `RefFrame[1]` mutation).
Details in `docs/development/state.md`.

## [0.7.79] - 2026-07-14

**Inter prediction — the warp-sample leaves (spec 7.10.4 `find_warp_samples` / `add_sample`, and
`has_overlappable_candidates`).** `read_motion_mode` (5.11.27) gates on both: OBMC needs an overlappable
neighbour, LOCALWARP needs `NumSamples > 0`. Extends `src/av1_mv.cyr` with:

- **`av1_has_overlappable_candidates`** — is there an inter block above or left? Checked at 8×8 granularity
  (the `+= 2` step with an `x4 | 1` odd-column probe) and clipped to the **frame**, not the tile.
- **`av1_warp_add_sample`** (7.10.4.2) — considers one neighbour: skipped unless inside, written this frame,
  sharing `RefFrame[0]`, and single-ref. It snaps to the candidate **block's** top-left, computes the block
  centre, and validates the MV delta against `Clip3(16, 112, Max(Block_Width, Block_Height))`. An invalid
  sample is kept only if it is the *first* scanned — the spec's "if no small motion vectors are found, return
  the first large one".
- **`av1_find_warp_samples`** (7.10.4.1) — scans the above row and left column (one sample if the neighbour
  is at least as large, else stepping across smaller ones), then the top-left and top-right corners, and
  applies the `NumSamples = 1` special case.
- The `Av1WarpSamples` record (`CandList[8][4]` + `NumSamples` + `NumSamplesScanned`).

Verified against a new committed spec-literal port (`scripts/refs/warp_samples_ref.py`), with the fixture
grid laid down by the **real `av1_mi_store_mode`** rather than poked by hand — which matters, because
`add_sample` reads `Mvs` at the candidate block's *top-left*, a cell that only exists if the whole footprint
was written. (My first hand-built fixture got this wrong and reported 4 valid samples for MVs 900 apart; the
tell was a candidate whose source and destination were identical.)

All **mutation-verified** (0 at baseline): inverting the compound test → 12 failures; removing the `candRow`
snap → 3; removing the first-large special case → 2; removing the `NumSamples = 1` case → 1; `>` → `>=` in
the overlappable probe → 1; the 8×8 step 2 → 1 → 1; the threshold's 112 clamp → 999 → 1; the top-right
`w4` → `h4` → 2.

### Fixed
- **Three mutations initially survived, all from one cause: a uniform, square fixture** — the same aliasing
  lesson as 0.7.76/0.7.77. A 16×16 block has `w4 == h4`, so the top-right probe's `w4` was
  indistinguishable from `h4`; it never reaches the threshold's 112 clamp; and at an *even* `MiCol` the
  `x4 | 1` probe maps both `x` and `x+1` to the same column, so the 8×8 step is unobservable. Closed with a
  non-square block (`BLOCK_8X16`) asserting the **top-right** candidate slot specifically, a 128×128 block
  with an MV delta of 120 (strictly between the clamped 112 and an unclamped 128), and an **odd** `MiCol`
  case where only column 9 carries an inter block.
- Guarded every `MiSizes` read before it indexes the 22-entry `Num_4x4_Blocks_*` tables (the grid's writer
  guards `MiSize`, but the reader shouldn't rely on that alone), and documented that the spec's
  `& ~(candH4 - 1)` is transcribed as `& (0 - candH4)` — equal in two's complement, verified exhaustively.

### Added
- **`src/av1_mv.cyr`**: `av1_has_overlappable_candidates`; `av1_warp_add_sample`; `av1_find_warp_samples`;
  the `Av1WarpSamples` record + accessors; `AV1_LEAST_SQUARES_SAMPLES_MAX`.
- **`tests/av1_mv.tcyr`**: `test_has_overlappable_candidates`, `test_find_warp_samples`,
  `test_warp_samples_badargs`, `test_warp_nonsquare_and_clamp`, `test_overlappable_granularity`.
- **`scripts/refs/warp_samples_ref.py`** — the spec-literal port.

### Scope / deferred
- The samples themselves; `warp_estimation` (7.11.3.8) — turning `CandList` into a warp model — is a later
  bite. Next: `read_motion_mode`'s full 5.11.27 gating (these leaves + `is_scaled`), then `read_ref_frames`
  and the `inter_block_mode_info` orchestrator (roadmap.md).

## [0.7.78] - 2026-07-14

**Inter prediction — the gating orchestrators (spec 5.11.28 `read_interintra_mode` + the 5.11.23
`interp_filter` tail).** 0.7.71 and 0.7.72 landed these symbols' *leaf* reads and left the gating that
decides whether each is coded "the caller's concern". This is that caller — the first bite of the
`inter_block_mode_info` arc.

- **`av1_read_interintra_mode`** — the full 5.11.28 function. The gate is `!skip_mode &&
  enable_interintra_compound && !isCompound && BLOCK_8X8 <= MiSize <= BLOCK_32X32`; outside it `interintra`
  is 0 and **nothing** is read. Inside, it composes the four leaf reads and surfaces the spec's block-level
  side-effects (`RefFrame[1] = INTRA_FRAME`, `AngleDeltaY/UV = 0`, `use_filter_intra = 0`) via an
  `Av1InterIntraRec`, since this layer owns no block record yet. `wedge_sign` is forced to 0 per the spec.
- **`av1_needs_interp_filter`** — `skip_mode` or `LOCALWARP` suppress the filter; a *large* block in
  `GLOBALMV`/`GLOBAL_GLOBALMV` needs one only when the global model is a plain `TRANSLATION` (a warp model
  carries its own filtering); everything else needs one.
- **`av1_read_interp_filters`** — the per-direction loop: a non-`SWITCHABLE` frame gives both directions the
  frame's filter with nothing coded; `SWITCHABLE` codes `enable_dual_filter ? 2 : 1` directions, each gated
  by `needs_interp_filter` (an ungated direction is `EIGHTTAP`), and without dual filter direction 1 mirrors
  direction 0.
- Paired encoder-inverses for both.

Verified by 75 new assertions. Every gated round-trip writes a **marker symbol after the gated block**, so a
reader/writer disagreement about *how many* symbols a closed gate consumes fails loudly rather than silently
desyncing. Coverage: all five gate-closing conditions and both `MiSize` bounds (`BLOCK_8X8` and `BLOCK_32X32`
are *in* the gate); `needs_interp_filter` across `skip_mode`/`LOCALWARP`/both global modes/either `GmType`
being `TRANSLATION`/the `>= 8` large boundary (incl. a small block where the `large` guard means `GLOBALMV`
*still* needs a filter); and the filter loop across non-switchable, switchable+dual, switchable+mirror, and
both suppression paths. Mutation-verified (0 at baseline): the interintra gate's `>`→`>=` → 3 failures;
inverting `isCompound` → 18; forcing `wedge_sign` to 1 → 2; `LOCALWARP`→`OBMC` → 1; `TRANSLATION`→`IDENTITY`
→ 2; `large >= 8`→`> 8` → 1; inverting the dual mirror → 3; inverting the needs gate → 13.

### Fixed
- **A duplicate function name.** The new 5.11.28 driver collided with 0.7.72's leaf `av1_read_interintra_mode`
  — and Cyrius *silently shadows* duplicate names (last-def-wins, warn-only), so this would have swapped one
  for the other without an error. The leaf is renamed `av1_read_interintra_mode_sym`, matching the
  `av1_read_compound_type_sym` precedent (leaf = `_sym`, driver = plain name).
- **A stale deferral comment** claiming the compound-reference CDF contexts are "a caller input here" — untrue
  since 0.7.76, when `av1_comp_ref_ctxs` began deriving them. (Surfaced by `make lint`, which flags an
  untracked deferral; the comment was wrong, not merely unreferenced.)

### Added
- **`src/av1_intermode.cyr`**: `av1_read_interintra_mode` / `av1_write_interintra_mode` + the
  `Av1InterIntraRec` record and accessors; `av1_needs_interp_filter`; `av1_read_interp_filters` /
  `av1_write_interp_filters`; the `AV1_BLOCK_8X8` / `AV1_BLOCK_32X32` / `AV1_EIGHTTAP` constants.
- **`tests/av1_intermode.tcyr`**: `test_read_interintra_mode_gate`, `test_needs_interp_filter`,
  `test_read_interp_filters`.

### Scope / deferred
- `read_motion_mode`'s full gating (5.11.27) still waits on `find_warp_samples` (7.10.4) and
  `has_overlappable_candidates` — its own bite. Then `read_ref_frames` + the `inter_block_mode_info`
  orchestrator, `inter_frame_mode_info`, and the inter tile decode (roadmap.md).

## [0.7.77] - 2026-07-14

**Inter prediction — the last three CDF contexts (spec §9) and the grid fields they need. Every inter
context is now derived.** `comp_group_idx` / `compound_idx` / `interp_filter` outlived the other
un-deferrals because they read per-cell state the MI record did not carry. This bite adds the fields, writes
them, and derives the contexts.

- **`Av1MiRec` grew 80 → 112** — `CompGroupIdxs`, `CompoundIdxs`, `InterpFilters[0..1]` — and
  **`av1_mi_store_mode`** now writes them exactly where spec 5.11.4 loop 1 does: `CompGroupIdxs`/
  `CompoundIdxs` inside `if (!use_intrabc)` inside `if (is_inter)`, but `InterpFilters` inside `if (is_inter)`
  and *outside* the intrabc guard — an intrabc block is inter with no compound signalling.
- **`Av1NbCtx` grew 80 → 144**, caching those neighbour values in `av1_nbctx_setup`. The spec re-reads the
  grid at ctx time; caching keeps every context a pure function of the record (as 0.7.75/0.7.76 established)
  and is equivalent, since every read is `Avail`-guarded.
- **`av1_comp_group_idx_ctx`** — a compound neighbour contributes its own `comp_group_idx`, a single
  neighbour contributes 3 only when its `RefFrame[0]` is `ALTREF`; clamped to 5.
- **`av1_compound_idx_ctx`** — the same neighbour shape, but the ALTREF bump is **1, not 3**, and there is
  **no clamp**: the spec relies on the maximum falling out at 5 (3 + 1 + 1). `fwd_eq_bck` (the order-hint
  distance comparison) stays a caller input — frame state, not neighbour state.
- **`av1_interp_filter_ctx`** — a 4-wide bank chosen by `(dir, is-compound)`, offset by the neighbours'
  agreed filter type, where a neighbour only counts if it shares this block's `RefFrame[0]` in **either** of
  its own reference slots, and 3 means "no usable neighbour".

Verified against the committed spec-literal port (`scripts/refs/nbctx_ref.py`, extended): the cache
(including the unavailable path proving the cell is *not* consulted); 10 + 6 + 13 branch-covering known
answers — the `3+3=6 → clamped to 5` case, the no-clamp max-5 case, all four `interp_filter` bank bases,
sharing via the neighbour's *second* ref slot, and every rung of the resolution ladder; a **314,928-combo
enumeration** matched to the port's digests and proving no context leaves `[0,6)`; the derived contexts
driving the real reads end-to-end; and the storage fields across the whole footprint, the `use_intrabc` gate,
the intra case, and dir independence.

All **mutation-verified** (0 at baseline): dropping the `Min(5)` clamp → 3 failures; `comp_group_idx`'s
ALTREF bump 3→1 → 4; `compound_idx`'s base 3→1 → 4; its ALTREF bump 1→3 → 4; `interp_filter`'s base `*4`→`*2`
→ 4; a wrong rung in the ladder → 2; dropping the ref1-slot share → 1; defeating the `use_intrabc` gate → 2.
`test_nbctx_layout` also caught the `Av1NbCtx` growth itself — its "last field ends at `AV1NB_SIZE`"
assertion failed until updated, which is exactly what it exists for.

### Fixed
- **`av1_nbctx_setup` was not idempotent.** The eight cached grid values were written only *inside* the
  `avail_u`/`avail_l` branches, so a **reused** record — which the inter tile decode will hold, one per block
  — let an unavailable neighbour inherit the *previous* block's values. They are now written unconditionally,
  like the reference fields already were. `test_nbctx_setup_reuse` pins it (8 failures without the fix).
- **`CompGroupIdxs` and `CompoundIdxs` were aliased in every test** — the context cases, the enumeration,
  every `av1_mi_store_mode` call site, *and* the reference port all passed the two planes equal, so reading
  the **wrong plane** was invisible in both the readers and the writer (found by the adversarial review;
  three such mutations survived the whole suite). Each context case now **poisons** the plane it must not
  read, and the store payloads are distinct: the reader swaps fail 5/2 and the store-payload swap 8. Note the
  enumeration digest cannot catch this even de-aliased — sweeping both planes over {0,1} leaves the sum
  invariant — so the poisoned known answers carry it.
- **`InterpFilters[0]`/`[1]` were aliased** in every `interp_filter` case, hiding a dir-indexing bug; the
  other direction is now poisoned (6 failures).
- **`ref1 == INTRA_FRAME` was never exercised** — the only input separating the spec's `RefFrame[1] >
  INTRA_FRAME` from `>=`, and a live one: 5.11.28 sets `RefFrame[1] = INTRA_FRAME` on an interintra block and
  `interp_filter` is read after it, which is exactly *why* the spec writes `>`. The slip silently selected a
  wrong 4-wide CDF bank; three vectors added (3 failures).
- An overclaiming test comment (`interp_filter indexes [16]`) on an enumeration that never enumerated
  `interp_filter` — narrowed to what the body actually covers.

### Added
- **`src/av1_mv.cyr`**: the four `Av1MiRec` inter fields; `av1_mi_store_mode`'s five new parameters.
- **`src/av1_intermode.cyr`**: the eight `Av1NbCtx` cache fields + their accessors;
  `av1_comp_group_idx_ctx`; `av1_compound_idx_ctx`; `av1_interp_filter_ctx`.
- **`tests/av1_intermode.tcyr`**: `test_nbctx_caches_grid_fields`, `test_comp_group_idx_ctx`,
  `test_compound_idx_ctx`, `test_interp_filter_ctx`, `test_last_ctx_enumeration`,
  `test_last_ctxs_feed_the_reads`.
- **`tests/av1_mv.tcyr`**: `test_mi_store_inter_fields`.
- **`scripts/refs/nbctx_ref.py`** (extended): the three derivations + their exhaustive digests.

### Scope / deferred
- **Every inter CDF context is now derived from the grid.** What the caller still supplies is frame-level
  state the spec also treats that way: `AvailU`/`AvailL` (`decode_block` computes them) and the order-hint
  distances behind `fwd_eq_bck`. Next is the **inter tile decode** — wiring the read layer, the contexts, the
  MI grid and the MC driver into a genuine inter frame — then the temporal scan (roadmap.md).

## [0.7.76] - 2026-07-14

**Inter prediction — the reference-context family (spec §9), completing the un-deferral of the reference
reads.** Fifteen symbols, but the spec defines only **eight** derivations and wires the rest up as aliases
("ctx is computed as in the CDF selection process for X"). Extends `src/av1_intermode.cyr` with:

- **seven `ref_count_ctx` derivations** — `av1_comp_ref_ctx` (LAST+LAST2 vs LAST3+GOLDEN),
  `av1_comp_ref_p1_ctx` (LAST vs LAST2), `av1_comp_ref_p2_ctx` (LAST3 vs GOLDEN), `av1_comp_bwdref_ctx`
  (BWDREF+ALTREF2 vs ALTREF), `av1_comp_bwdref_p1_ctx` (BWDREF vs ALTREF2), `av1_single_ref_p1_ctx`
  (all forward vs all backward), `av1_uni_comp_ref_p1_ctx` (LAST2 vs LAST3+GOLDEN);
- **`av1_is_samedir_ref_pair`** + **`av1_comp_ref_type_ctx`** — the eighth, and the only one that is not a
  count comparison: a deeply nested block over `aboveCompInter` / `leftCompInter` / `aboveUniComp` /
  `leftUniComp`, whose innermost case compares against `BWDREF_FRAME` *exactly* rather than reusing
  `is_samedir_ref_pair`;
- **`av1_single_ref_ctxs`** / **`av1_comp_ref_ctxs`** — the payoff: these fill the six-slot `refctx` and
  nine-slot `Av1CompCtxIdx` records that `av1_read_single_ref` (0.7.68) and `av1_read_compound_ref` (0.7.69)
  already take, which were caller inputs *only* because the MI grid was empty until 0.7.74. The aliases are
  expressed by **calling** the aliased function rather than duplicating its body, so the spec's "same as" is
  structural and cannot drift.

Verified against the committed spec-literal port (`scripts/refs/nbctx_ref.py`, extended with the family):
per-pair known answers isolating each context's compared frames; an alias check over 81 neighbourhoods; a
**26,244-combo exhaustive enumeration** (every `(AvailU, AvailL, aref0, aref1, lref0, lref1)` over **every**
ref value) matched to the port's per-context sum digests and proving no context ever leaves its CDF's range;
and the derived contexts driving `av1_read_single_ref` / `av1_read_compound_ref` end-to-end.

### Fixed
- **The exhaustive digest was blind to a swapped count pair.** `ref_count_ctx(a,b)` maps `a<b`/`a==b`/`a>b`
  to 0/1/2, so swapping a context's pair inverts 0↔2 — and four of these contexts have a **symmetric**
  histogram (`comp_ref` `[6208,13828,6208]`; `comp_ref_p1`/`p2`/`comp_bwdref_p1` `[4213,17818,4213]`), which
  leaves the sum *and* the per-value histogram unchanged. Mutation proved `comp_ref`'s and `comp_ref_p2`'s
  pair swaps passed the **entire suite**. `test_ref_family_direction` now drives every count context to both
  0 and 2, asserting the pair *order*; all four swaps now fail (2/2/4/3).
- **The enumeration's ref set was inadequate** — `{-1,0,1,4,5,7}` omitted `LAST2`(2), `LAST3`(3) and
  `ALTREF2`(6), exactly the frames `comp_ref_p1` / `comp_ref_p2` / `comp_bwdref_p1` / `uni_comp_ref_p1`
  discriminate, so those contexts had **unreachable values** under it (`comp_ref_p1`'s histogram was
  `[0, 3721, 1463]`). Widened to all nine values (5184 → 26,244 combos); the 0.7.75 digests were refreshed
  accordingly.

### Added
- **`src/av1_intermode.cyr`** (extended): the seven count-based ctx derivations; `av1_is_samedir_ref_pair`;
  `av1_comp_ref_type_ctx`; `av1_single_ref_ctxs`; `av1_comp_ref_ctxs`.
- **`tests/av1_intermode.tcyr`** (extended): `test_is_samedir_ref_pair`, `test_ref_family_pairs`,
  `test_ref_family_direction`, `test_ref_family_aliases`, `test_ref_family_enumeration`,
  `test_ref_ctxs_feed_the_reads`.
- **`scripts/refs/nbctx_ref.py`** (extended): the family's derivations + exhaustive per-context digests.

### Scope / deferred
- Still caller inputs: `comp_group_idx` / `compound_idx` (need `CompGroupIdxs` / `CompoundIdxs` in the grid,
  plus order-hint distances) and `interp_filter` (needs `InterpFilters`) — the next bite adds those grid
  fields. `AvailU`/`AvailL` remain the caller's, as in the spec. Then the inter tile decode (roadmap.md).

## [0.7.75] - 2026-07-14

**Inter prediction — the neighbour CDF contexts (spec 5.11.15 preamble + §9 CDF selection). The first
un-deferral.** Every inter CDF context is derived from the ABOVE and LEFT neighbours' reference frames. Those
were caller *inputs* from 0.7.68 onward because the MI grid held no decoded data; 0.7.74's storage loops
changed that, so the derivations land for real. Extends `src/av1_intermode.cyr` with:

- **`av1_nbctx_setup`** (spec 5.11.15) — snapshots the eight neighbour values from the MI grid:
  `Above`/`LeftRefFrame[0..1]`, `Above`/`LeftIntra`, `Above`/`LeftSingle`. The unavailable-neighbour defaults
  are **asymmetric**: `RefFrame[0]` falls back to `INTRA_FRAME` (so an unavailable neighbour reads as intra)
  but `RefFrame[1]` falls back to `NONE` (so it reads as single) — both are `<= INTRA_FRAME` tests, which is
  exactly why `NONE = -1` works for Single while `INTRA_FRAME = 0` works for Intra;
- **`av1_check_backward`** / **`av1_count_refs`** / **`av1_ref_count_ctx`** (§9) — the leaves the `single_ref`
  / `comp_ref` context family will compose;
- **`av1_is_inter_ctx`** — now feeds `av1_read_is_inter` (0.7.68) for real;
- **`av1_comp_mode_ctx`** — now feeds `av1_read_comp_mode` (0.7.69) for real.

Verified by 138 new assertions whose expected values come from a **spec-literal Python port**
(`scripts/refs/nbctx_ref.py`) transcribed from the spec *text*, never from the Cyrius — so the ground truth is
independent of the code under test rather than a restatement of it. Coverage: the `setup` preamble (incl. the
unavailable path proving the grid is *not* consulted, since those cells hold different values);
`check_backward` across every ref value with both boundaries (`GOLDEN` = 4 is not backward, `BWDREF` = 5 is,
`ALTREF` = 7 is, 8 is not); `count_refs` + `ref_count_ctx`; **20 branch-covering known answers**; a **full
5184-combo enumeration** of every `(AvailU, AvailL, aref0, aref1, lref0, lref1)` over a ref set spanning
NONE/INTRA/forward/backward, checked against the port's exhaustive digest (sums 2736 / 10672 plus per-value
histograms) and proving no context ever leaves `[0,4)` / `[0,5)` — an out-of-range context would index the
`Is_Inter[4]` / `Comp_Mode[5]` CDF blob out of bounds; and a derived context driving `av1_read_is_inter`
end-to-end.

Every test is **mutation-verified**: `is_inter` both-intra 3→2 → 5 failures; `comp_mode` XOR→OR → 4;
unavailable `aref1` NONE→INTRA → 1; `check_backward` `>=`→`>` → 10; the `<= INTRA_FRAME` Single test →`<` → 6;
`ref_count_ctx` `<`→`<=` → 2; `comp_mode` neither-avail 1→0 → 4 (all 0 at baseline).

### Added
- **`src/av1_intermode.cyr`** (extended): the `Av1NbCtx` record + `av1_nbctx_new` / `av1_nbctx_setup` and its
  accessors; `av1_check_backward`; `av1_count_refs`; `av1_ref_count_ctx`; `av1_is_inter_ctx`;
  `av1_comp_mode_ctx`.
- **`tests/av1_intermode.tcyr`** (extended): `test_nbctx_layout`, `test_nbctx_setup`, `test_check_backward`,
  `test_count_refs`, `test_nbctx_known_answers`, `test_nbctx_full_enumeration`, `test_nbctx_feeds_the_read`.
- **`scripts/refs/`** (new): committed spec-literal reference ports + a README on why they belong in the repo.
  `nbctx_ref.py` is the first. Reference ports were previously written to a temporary scratch path that is
  wiped between sessions — so the eight ports cited across `CHANGELOG.md` / `docs/sources.md`
  (`mvscan_ref.py`, `mvdriver_ref.py`, `mv_ref.py`, `mc_driver_ref.py`, `emu_edge.py`, `mc_put8tap.py`,
  `resize_ref.py`, `upscale_geom.py`) no longer exist and those citations are dead. The AV1 spec remains the
  actual oracle and the known answers stay re-derivable from it (the 0.7.75 review demonstrated this by
  re-deriving all 11 digest constants from the spec without the port), but the dead citations are a doc-claim
  defect — flagged for the 0.7.x doc-claim audit.

### Fixed
- **The `Av1NbCtx` record's field offsets were unpinned** — the same circularity class as the 0.7.73 CDF-blob
  finding: `av1_nbctx_setup` stores through the same `AV1NB_*` symbols the accessors read back, so a
  self-consistent offset error cancels out. `test_nbctx_layout` now pins every offset absolutely, pins the
  last field's end to `AV1NB_SIZE` (so a field added past the record cannot silently overflow the alloc), and
  proves no two fields overlap. Mutation-verified: `AV1NB_LSINGLE` overlapping `AV1NB_ASINGLE` → 23 failures,
  `AV1NB_SIZE` 80→72 → 1, the `aref` list-stride 8→16 → 7 (all 0 before).

### Scope / deferred
- The two contexts whose inputs the grid already carries. Still caller inputs: the `single_ref` /
  `comp_ref` / `comp_ref_type` / `uni_comp_ref` / `comp_bwdref` family (derivable now via `count_refs`, a
  later bite), and the contexts needing grid fields drishti does not carry yet — `comp_group_idx` /
  `compound_idx` (`CompGroupIdxs` / `CompoundIdxs` + order hints) and `interp_filter` (`InterpFilters`).
  `AvailU`/`AvailL` remain the caller's, as in the spec (`decode_block` computes them). Then the inter tile
  decode (roadmap.md).

## [0.7.74] - 2026-07-14

**Inter prediction — the MI-grid population (spec 5.11.4 `decode_block` storage loops). This closes the
producer→consumer loop.** The MV-prediction scans (0.7.64) read a per-4×4 `Av1MiRec` grid; until now that
grid was caller/test-built. These write a *decoded* block's mode info across its `bw4 × bh4` footprint, so
the next block's scans see the previous block's decoded values — the premise spatial MV prediction rests on.
Extends `src/av1_mv.cyr` with:

- **`av1_mi_store_mode`** — the spec's first storage loop (post-`mode_info`): `YModes` / `RefFrames` /
  `Mvs` across the footprint. `Mvs` are stored only for an inter block, and `Mvs[..][1]` only when compound
  (the spec's `refList < 1 + isCompound`, `isCompound = RefFrame[1] > INTRA_FRAME`);
- **`av1_mi_store_final`** — the spec's second storage loop (post-`residual`): `IsInters` / `MiSizes`, plus
  drishti's own `avail` marker (the per-cell "decoded this frame" flag the scan-point check reads), which
  belongs here rather than in loop 1 because it is only true once the block is fully decoded.

The two loops are transcribed faithfully rather than merged: the fields the grid carries happen to be
disjoint across them, so merging would be equivalent today, but keeping them apart lets the inter tile decode
place each exactly where the spec does once `compute_prediction`/OBMC lands between them.

Writes are **clipped** to the grid: an AV1 block may legitimately extend past the frame edge (the frame is
padded to superblock multiples) and the spec's arrays are sized for that, but drishti's grid is frame-sized.
The overhanging cells are never read back — `is_inside` gates every scan read to the tile. The clip, plus a
`MiSize` range guard placed before the 22-entry `Num_4x4_Blocks_*` table load, is what keeps a hostile
`MiSize`/`MiRow` from writing out of bounds.

Verified by 1,210 new assertions (946 → 1,465 in the suite), each **mutation-verified** rather than assumed.
`test_mi_grid_addressing` pins `av1_mv_grid_cell`'s absolute mapping (base, column stride, row stride =
`fmi_cols` cells, last cell ending exactly at the grid end) so the footprint tests built on it are not
circular. `test_mi_store_footprint` and `test_mi_store_mode_footprint` walk **every** grid cell asserting the
touched set is exactly the expected rectangle — separately for each storage loop, and for a square block *and*
a non-square 2×4 one, so width/height cannot be transposed undetected. Plus field-mapping (incl. the real
single-ref `RefFrame[1] = NONE = -1`, not just the `INTRA_FRAME = 0` boundary), clipping (incl. no row-wrap),
bad-arg rejection, and **`test_mi_store_closes_the_loop`** — store a decoded neighbour through the real
storage loops, run `av1_mv_scan_row`, and assert the scan finds the stored MV.

Measured mutation results against the 1,465-assertion baseline: transposing `bw4`/`bh4` in both loops → **18**
failures; in `av1_mi_store_mode` only → **10**; dropping the column clip → **2**; dropping the `MiSize` guard
→ **1**; changing `isCompound` from `ref1 > INTRA_FRAME` to `!= INTRA_FRAME` → **2**. The last two were each
**0** before the review-driven tests were added — i.e. `av1_mi_store_mode`'s footprint and the `NONE`-vs-
`INTRA_FRAME` distinction were genuinely unverified until then.

### Added
- **`src/av1_mv.cyr`** (extended): `av1_mi_store_mode` / `av1_mi_store_final`; the `AV1_MV_BLOCK_SIZES`
  constant (this module is wired before `av1_intermode.cyr`, which carries its own `AV1_BLOCK_SIZES`).
- **`tests/av1_mv.tcyr`** (extended): `test_mi_grid_addressing`, `test_mi_store_footprint`,
  `test_mi_store_mode_footprint`, `test_mi_store_fields`, `test_mi_store_clip`, `test_mi_store_badargs`,
  `test_mi_store_closes_the_loop` — 1,465 assertions total.

### Scope / deferred
- The grid carries the scan-consumed subset only. The spec's `UVModes` / `CompGroupIdxs` / `CompoundIdxs` /
  `InterpFilters` (loop 1) and `Skips` / `SkipModes` / `TxSizes` / `SegmentIds` / `Palette*` / `DeltaLFs`
  (loop 2) are not carried yet — `CompGroupIdxs`/`CompoundIdxs`/`InterpFilters` are exactly what the deferred
  neighbour CDF contexts (spec 8.3/9) need, so wiring them is the natural next step, followed by the inter
  tile decode (roadmap.md).

## [0.7.73] - 2026-07-14

**Inter prediction — `read_compound_type` (spec 5.11.29), completing the inter mode-info read layer.** How a
compound block's two predictors are BLENDED. Unlike the preceding leaf-read bites this is the full spec
**driver**: it composes three new symbols with 0.7.72's shared `@@wedge_index` and two `L(1)` literals, and
resolves `compound_type` across every branch. Extends `src/av1_intermode.cyr` with:

- **`av1_read_comp_group_idx`** / **`av1_read_compound_idx`** (binary, 6 contexts each) +
  **`av1_read_compound_type_sym`** (binary — `COMPOUND_TYPES` is 2, and the symbol value *is* the enum:
  `COMPOUND_WEDGE` = 0 / `COMPOUND_DIFFWTD` = 1, no remap), `MiSize`-indexed;
- **`av1_read_compound_type`** — the driver: `skip_mode` → `COMPOUND_AVERAGE` with nothing coded; the
  `isCompound` path reads `comp_group_idx` (when `enable_masked_compound`), then either the jnt-comp branch
  (`compound_idx` → `COMPOUND_AVERAGE` / `COMPOUND_DISTANCE`) or the masked branch
  (`Wedge_Bits[MiSize] == 0` **forces** `COMPOUND_DIFFWTD`, else the `compound_type` symbol), then
  `wedge_index` + `wedge_sign` for `COMPOUND_WEDGE` or `mask_type` for `COMPOUND_DIFFWTD`; the **non-compound**
  path reads *no symbol at all* — `compound_type` falls out of `interintra` / `wedge_interintra`
  (`COMPOUND_WEDGE` / `COMPOUND_INTRA` / `COMPOUND_AVERAGE`), and notably does **not** re-read
  `wedge_index`/`wedge_sign` (5.11.28 already read them — the spec's wedge block nests inside `isCompound`);
- **`Wedge_Bits[22]`** (§10) + the `av1_comptype_*` output record (`compound_type`, `comp_group_idx`,
  `compound_idx`, `wedge_index`, `wedge_sign`, `mask_type`);
- the `av1_iicdf` blob grew **464 → 566** — `comp_group_idx` `[464,482)`, `compound_idx` `[482,500)`,
  `compound_type` `[500,566)` — exactly filling `AV1IICDF_SIZE`;
- the paired `av1_write_compound_type` encoder-inverse (emits exactly the symbols the reader consumes, in
  the same order).

Verified by 1,343 new assertions: an **exhaustive** per-row §10 diff of all three new tables (6 + 6 + 22)
plus a check that the pre-existing `[0,464)` inter-intra region is byte-for-byte unchanged, the full
`Wedge_Bits` table, and a **round-trip over every driver branch** — `skip_mode`; the three non-compound
outcomes (incl. the wedge-fields-stay-0 case); the `comp_group_idx == 0` branch (jnt on/off, both
`compound_idx` values, `!enable_masked_compound`); the `comp_group_idx == 1` branch (`WEDGE` → index+sign,
`DIFFWTD` → both `mask_type` values, and the `n == 0` forced-`DIFFWTD` case); plus a sweep over **all 9
wedge-capable `MiSize` × all 16 `wedge_index` values** — each static + adaptive. A **record-reuse** test
decodes into a deliberately dirtied record and asserts the spec's `comp_group_idx = 0` / `compound_idx = 1`
initialization and every not-written field are reset, so no state leaks between blocks.

### Added
- **`src/av1_intermode.cyr`** (extended): `av1_read_compound_type` / `av1_write_compound_type` +
  `av1_read_comp_group_idx` / `av1_read_compound_idx` / `av1_read_compound_type_sym` + paired writers; the
  `av1_iicdf_groupidx` / `compidx` / `comptype` accessors; `av1_wedge_bits`; the `av1_comptype_new` record +
  `av1_comptype_type`/`group_idx`/`comp_idx`/`wedge_idx`/`wedge_sign`/`mask_type` accessors; the
  `AV1_COMPOUND_TYPES` / `AV1_COMP_GROUP_IDX_CONTEXTS` / `AV1_COMPOUND_IDX_CONTEXTS` / `AV1_COMPOUND_*` /
  `AV1_UNIFORM_45*` constants.
- **`tests/av1_intermode.tcyr`** (extended): `test_comptype_cdf`, `test_wedge_bits`, `test_comptype_nosym`,
  `test_comptype_group0`, `test_comptype_group1`, `test_comptype_wedge_sweep`.

### Fixed
- **CDF-blob verification was circular** (found by the 0.7.73 adversarial review, which *proved* it by
  mutation rather than argument). `av1_*cdf_fill` writes each row through the same accessor the "exhaustive
  per-row §10 diff" reads it back through, so any self-consistent base/stride error cancelled out exactly;
  and the row-checkers asserted only `c0` + the terminator, never the adaptation-count slot — which is
  precisely the slot an ascending fill clobbers when rows overlap. Two shipping-breaking mutations
  (`av1_iicdf_compidx` and `av1_iicdf_comptype` stride 3→2) left the **entire suite green**. This silently
  weakened the per-row verification claimed since 0.7.71. Fixed by (a) asserting the trailing count slot in
  every row-checker (`av1_t_chk2`/`chk3`/`chk4`/`chk16`), making row overlap destructive and therefore
  detectable, and (b) adding `test_iicdf_layout` / `test_imcdf_layout` / `test_refcdf_layout`, which pin each
  group's **absolute** byte offset, stride, and row count — derived from the documented layout, not from the
  accessors — with each group's end pinned to the next group's base and the final group's end pinned to
  `AV1*CDF_SIZE`. Verified by re-running the mutations: `compidx` stride → 7 failures, `comptype` stride → 23,
  `av1_imcdf_motionmode` stride → 23, `av1_refcdf_singleref` base → 2, `av1_iicdf_wedgeidx` stride → 23
  (all previously 0). The hole is closed retroactively for the `av1_imcdf` (0.7.71), `av1_refcdf` (0.7.68)
  and `av1_iicdf` (0.7.72) blobs, not just this bite's.
- An `Av1CompTypeRec` field comment overclaimed: `wedge_index`/`wedge_sign` are valid only when
  `isCompound && compound_type == COMPOUND_WEDGE` — a *non*-compound block can also resolve to
  `COMPOUND_WEDGE` (via `wedge_interintra`) and there both stay 0, since 5.11.28 already read the interintra
  wedge. Since 0 is a legal `wedge_index`, the unqualified comment was a trap for the MC stage that will
  consume this record.

### Scope / deferred
- The `comp_group_idx` / `compound_idx` CDF contexts (spec 9 — neighbour + order-hint derived) remain caller
  inputs, as with the single-ref / compound-ref neighbour counts (0.7.68/0.7.69). **With this the inter
  mode-info bitstream-read layer is COMPLETE**; next is the MI-grid population (writing the decoded
  RefFrames/Mvs/YModes/MiSizes/IsInter into the grid the MV scans read), then the inter tile decode
  (roadmap.md).

## [0.7.72] - 2026-07-14

**Inter prediction — the inter-intra reads (spec 5.11.28 `read_interintra_mode`).** The inter-intra
prediction signalling: a single-prediction inter block (`BLOCK_8X8`..`BLOCK_32X32`) may additionally blend
with an INTRA predictor. Adds the four entropy-coded reads to `src/av1_intermode.cyr`:

- **`av1_read_interintra`** — the binary `@@interintra` symbol (blend with intra or not), CDF
  `Inter_Intra[Size_Group[MiSize]-1]`;
- **`av1_read_interintra_mode`** — the 4-symbol `@@interintra_mode` (`II_DC_PRED` / `II_V_PRED` /
  `II_H_PRED` / `II_SMOOTH_PRED`), CDF `Inter_Intra_Mode[Size_Group[MiSize]-1]`;
- **`av1_read_wedge_interintra`** — the binary `@@wedge_interintra` (wedge vs intra blending), CDF
  `Wedge_Inter_Intra[MiSize]`;
- **`av1_read_wedge_index`** — the 16-symbol `@@wedge_index` (the wedge mask direction/offset), CDF
  `Wedge_Index[MiSize]` — shared with the compound_type wedge (5.11.29, a later bite);
- a **new CDF blob `av1_iicdf`** (464 i64) tiling the four §10 tables — `inter_intra` `[0,9)`,
  `inter_intra_mode` `[9,24)`, `wedge_interintra` `[24,90)`, `wedge_index` `[90,464)` — with the
  `av1_iicdf_interintra`/`iimode`/`wedgeii`/`wedgeidx` accessors, an `av1_iicdf_put16` 16-symbol filler +
  `av1_iicdf_wedge_unif` for the uniform default rows, reusing the existing `av1_size_group`
  ([av1_modeinfo.cyr](src/av1_modeinfo.cyr)) for the `Size_Group[MiSize]-1` context;
- the paired `av1_write_*` encoders.

Verified by exhaustive assertions: an **exhaustive** per-row §10 diff of all four tables
(`Default_Inter_Intra_Cdf` / `Default_Inter_Intra_Mode_Cdf` / `Default_Wedge_Inter_Intra_Cdf` /
`Default_Wedge_Index_Cdf`, incl. all 15 cumulative freqs of every `Wedge_Index` row), an
`interintra` + `interintra_mode` round-trip over **all 3 size groups** (`MiSize` 3/6/9 → ctx 0/1/2), a
`wedge_interintra` + `wedge_index` round-trip over **all 22 `MiSize` × every value** (16 wedge indices
each), and an adaptive-CDF round-trip.

### Added
- **`src/av1_intermode.cyr`** (extended): the `av1_iicdf` blob (`av1_iicdf_new`/`blob`/`fill` +
  `av1_iicdf_interintra`/`iimode`/`wedgeii`/`wedgeidx` + `av1_iicdf_put16` / `av1_iicdf_wedge_unif`);
  `av1_read_interintra` / `av1_read_interintra_mode` / `av1_read_wedge_interintra` /
  `av1_read_wedge_index` + their paired writers; the `AV1_INTERINTRA_MODES` / `AV1_BLOCK_SIZE_GROUPS` /
  `AV1_WEDGE_TYPES` / `AV1_II_*` constants.
- **`tests/av1_intermode.tcyr`** (extended): `test_interintra_cdf` (exhaustive per-row §10 diff via
  `av1_t_chk16` / `av1_t_chk4` / `av1_t_chk_wunif`), `test_interintra_rt`, `test_wedge_rt`,
  `test_interintra_adaptive`.

### Scope / deferred
- The four per-symbol inter-intra reads only. The gating (`!skip_mode && enable_interintra_compound &&
  !isCompound && BLOCK_8X8 <= MiSize <= BLOCK_32X32`) and the side-effects it drives
  (`RefFrame[1] = INTRA_FRAME`, `AngleDeltaY/UV = 0`, `wedge_sign = 0`) are caller-level. `read_compound_type`
  (5.11.29 — `comp_group_idx` / `compound_idx` / `compound_type` + `wedge_sign`/`mask_type` literals, which
  reuses the `Wedge_Index` CDF here) is the next bite; then MI-grid population + inter tile decode
  (roadmap.md).

## [0.7.71] - 2026-07-14

**Inter prediction — the remaining inter mode-info reads: `interp_filter` (spec 5.11.30) + `motion_mode`
(spec 5.11.27).** The last per-symbol reads of the inter mode-info block, closing out the read layer.
Extends `src/av1_intermode.cyr` with:

- **`Interp_Filter`** — the 3-symbol interpolation-filter CDF (`Interp_Filter[16][4]` from §10, indexed by
  the 16-way neighbour context) + `av1_read_interp_filter` / `av1_write_interp_filter`
  (`EIGHTTAP` / `EIGHTTAP_SMOOTH` / `EIGHTTAP_SHARP`);
- **`Motion_Mode`** + **`Use_Obmc`** — the motion-mode reads (spec 5.11.27), both `MiSize`-indexed:
  `av1_read_motion_mode` (the 3-symbol `SIMPLE` / `OBMC` / `LOCALWARP` on the warp-allowed path,
  `Motion_Mode[22][4]`) and `av1_read_use_obmc` (the binary `OBMC`-vs-`SIMPLE` on the warp-disabled path,
  `Use_Obmc[22][3]`), + their paired writers;
- the inter-mode CDF blob grew **123 → 341** entries — `interp` `[123,187)` (16×4), `motion_mode`
  `[187,275)` (22×4), `use_obmc` `[275,341)` (22×3) — exactly filling `AV1IMCDF_SIZE`, with the new
  `av1_imcdf_interp` / `av1_imcdf_motionmode` / `av1_imcdf_useobmc` accessors + the `av1_imcdf_put3`
  3-symbol filler.

Verified by 792 assertions (321 new): an **exhaustive** CDF-structure check — **every** row of all three
tables (16 `Interp_Filter` + 22 `Motion_Mode` + 22 `Use_Obmc`) diffed per-value against §10
(`Default_Interp_Filter_Cdf` / `Default_Motion_Mode_Cdf` / `Default_Use_Obmc_Cdf`), plus that the
pre-existing `[0,123)` region (`compound_mode[0]`, `new_mv[0]`) is byte-for-byte unchanged after the blob
grew — an `interp_filter` round-trip over **all 16 contexts × 3 filters**, a `use_obmc` + `motion_mode`
round-trip over **all 22 `MiSize` × every value**, and an adaptive-CDF round-trip. A **3-slice adversarial
spec review** (blob layout + accessor arithmetic / read semantics vs spec / test adequacy, each finding
adversarially verified) returned **no confirmed defects** — it confirmed the layout fills 341 slots with no
overlap or OOB, the symbol alphabets (3/2/3) and `AV1_MM_*` ordering match the spec; a refuted
test-coverage note (that a self-round-trip cannot catch a *shared* CDF value bug) was folded in anyway as
the exhaustive per-row §10 diff above. **22,246 suite assertions + 1,140 fuzz assertions, all green;
`make lint` + `make fmt-check` green.**

### Added
- **`src/av1_intermode.cyr`** (extended): the `Interp_Filter` / `Motion_Mode` / `Use_Obmc` CDFs
  (`av1_imcdf_interp` / `av1_imcdf_motionmode` / `av1_imcdf_useobmc` + `av1_imcdf_put3`);
  `av1_read_interp_filter` / `av1_read_use_obmc` / `av1_read_motion_mode` + their paired writers; the
  `AV1_INTERP_FILTERS` / `AV1_INTERP_FILTER_CONTEXTS` / `AV1_MOTION_MODES` / `AV1_BLOCK_SIZES` /
  `AV1_MM_SIMPLE` / `AV1_MM_OBMC` / `AV1_MM_LOCALWARP` constants.
- **`tests/av1_intermode.tcyr`** (extended): `test_interp_motion_cdf` (exhaustive per-row §10 diff via
  `av1_t_chk3` / `av1_t_chk2`), `test_interp_filter_rt`, `test_motion_mode_rt`,
  `test_interp_motion_adaptive` — 792 assertions total.

### Scope / deferred
- The per-symbol `interp_filter` + `motion_mode` / `use_obmc` reads only. The gating that decides whether
  each is coded (`interpolation_filter == SWITCHABLE` + `needs_interp_filter`; the warp/OBMC
  eligibility that selects the `motion_mode`-vs-`use_obmc` path) is caller-level. `compound_type` /
  interintra (5.11.28/5.11.29), then MI-grid population + inter tile decode, are later bites (roadmap.md).
  With this, the inter block's full mode + reference + MV + interp + motion-mode bitstream-read layer is
  complete.

## [0.7.70] - 2026-07-13

**Inter prediction — the compound mode path (spec 5.11.32), completing the inter mode + MV read.** The
compound analog of 0.7.67's single-prediction mode reads: decode a compound inter block's mode and *both*
motion vectors. Extends `src/av1_intermode.cyr` with:

- **`Compound_Mode`** — the 8-symbol mode CDF (from §10) added to the inter-mode CDF blob (grew 51→123),
  plus the `Compound_Mode_Ctx_Map[3][5]` table and `av1_compound_mode_ctx` (the CDF context from
  `RefMvContext>>1` × `Min(NewMvContext, COMP_NEWMV_CTXS-1)`);
- **`av1_read_compound_mode`** — the `compound_mode` symbol → `YMode = NEAREST_NEARESTMV + compound_mode`
  (one of the eight compound modes);
- **`av1_get_mode`** — the per-list mode split (a compound YMode → NEWMV / NEARESTMV / NEARMV / GLOBALMV
  for each reference list);
- **the `assign_mv` refactor** — a per-list `av1_assign_mv_list` (the predictor + `read_mv` for NEWMV,
  now indexing `RefStackMv[pos][list]` / `GlobalMvs[list]`), with `av1_assign_mv_single` delegating to it
  (behaviour-preserving) and a new `av1_assign_mv_compound` that fills both lists (the two NEWMV reads in
  list order);
- **`av1_has_nearmv`** + `read_drl_idx` / `write_drl_idx` extended to the compound modes (`NEW_NEWMV` in
  the NEWMV DRL loop, the `has_nearmv` modes in the NEAR loop);
- the paired `av1_write_compound_mode` encoder.

Verified by 471 assertions (75 new): a `Compound_Mode` CDF + ctx-map check, a `get_mode` truth-table over
every compound mode × both lists, and a full **compose round-trip** across **all 8 compound modes** (encode
`compound_mode` + DRL + the NEW MV diffs in list order → decode → assert YMode / RefMvIdx / `Mv[0]` /
`Mv[1]`), with the refactor confirmed by the still-passing 0.7.67 single-prediction tests. A **4-slice
adversarial spec review** (compound_mode CDF+ctx / get_mode / assign_mv+drl / tests + libaom-dav1d
cross-check, each finding adversarially verified) returned **no findings** — because a self-round-trip
cannot catch a *shared* encode/decode bug, reviewers byte-for-byte diffed the CDF against §10, built the
full `get_mode` truth table from the spec (asymmetric modes not list-swapped, cross-checked against
libaom's `compound_ref0/ref1_mode` LUTs), confirmed `assign_mv`'s per-list predictors + read order, and
proved the two DRL branches are mutually exclusive across all 12 modes (equivalent to the spec's else-if).
**21,925 suite assertions + 1,140 fuzz assertions, all green; `make lint` + `make fmt-check` green.**

### Added
- **`src/av1_intermode.cyr`** (extended): the `Compound_Mode` CDF (`av1_imcdf_compmode` + `av1_imcdf_put8`)
  + `av1_compmode_ctxmap` / `av1_compound_mode_ctx`; `av1_read_compound_mode` / `av1_write_compound_mode`;
  `av1_get_mode`; `av1_assign_mv_list` / `av1_assign_mv_compound`; `av1_has_nearmv`; the compound
  extension of `av1_read_drl_idx` / `av1_write_drl_idx`.
- **`tests/av1_intermode.tcyr`** (extended): `test_compound_mode_cdf`, `test_get_mode`,
  `test_compound_mode_rt` — 471 assertions total.

### Scope / deferred
- The compound MODE determination + `get_mode` + the two-list `assign_mv`. `use_intrabc`, the
  `skip_mode` / segment-forced YMode branches, motion mode, interp filter, and compound type are the
  caller's concern / later bites (roadmap.md). With this, the inter block's mode + reference + MV
  bitstream-read layer is complete; the remaining pieces feed the MI-grid population + inter tile decode.

## [0.7.69] - 2026-07-13

**Inter prediction — the compound reference path (spec 5.11.25).** The else-branch mirror of 0.7.68's
single-reference path: which *pair* of references a compound inter block uses. Extends
`src/av1_intermode.cyr` with:

- **the compound CDF families** — `Comp_Mode[5]`, `Comp_Ref_Type[5]`, `Comp_Ref[3][3]`,
  `Comp_Bwd_Ref[3][2]`, `Uni_Comp_Ref[3][3]`, transcribed per-value from §10 (the reference-CDF blob
  grew 66 → 168 entries, the +102 exactly the added families);
- **`av1_read_comp_mode`** — the `@@comp_mode` symbol (`SINGLE_REFERENCE` vs `COMPOUND_REFERENCE`);
- **`av1_read_compound_ref`** — `comp_ref_type` picks unidirectional vs bidirectional. Unidir yields one
  of four same-direction pairs (`LAST`+`LAST2`, `LAST`+`LAST3`, `LAST`+`GOLDEN`, `BWDREF`+`ALTREF`) via
  `uni_comp_ref`/`_p1`/`_p2`; bidir picks a forward `RefFrame[0]` (`comp_ref`/`_p1`/`_p2`) + a backward
  `RefFrame[1]` (`comp_bwdref`/`_p1`). Per-symbol CDF contexts are a caller input (the neighbour count,
  spec 8.3, is deferred as in the single-ref bite);
- the paired `av1_write_comp_mode` / `av1_write_compound_ref` encoders — the latter classifies unidir
  vs bidir from the `(RefFrame[0], RefFrame[1])` pair and emits the matching tree.

Verified by 396 assertions (74 new): a compound CDF-structure check against §10, a `comp_mode`
round-trip over every context, and a round-trip of **all 16 compound reference pairs** (4 unidirectional
+ 12 bidirectional), static and adaptive. A **3-slice adversarial spec review** (CDF tables + grown
layout / decode tree / encoder-inverse + comp_mode + tests + libaom-dav1d cross-check, each finding
adversarially verified) returned **no findings** — because a self-round-trip cannot catch a *shared*
encode/decode bug, reviewers byte-for-byte diffed all five CDF families against §10, confirmed the
66→168 blob bump tiles with no overlap or OOB, verified the decode tree for every leaf (p-senses not
inverted), and hand-traced the encoder's unidir/bidir classification — including the tricky (`LAST`,
`BWDREF`/`ALTREF2`/`ALTREF`) pairs, which are *bidir* (the forward `LAST` paired with a backward ref)
vs the *unidir* (`LAST`, `LAST2`/`LAST3`/`GOLDEN`) — and its inverse for all 16 pairs. **21,850 suite
assertions + 1,140 fuzz assertions, all green; `make lint` + `make fmt-check` green.**

### Added
- **`src/av1_intermode.cyr`** (extended): the `Comp_Mode` / `Comp_Ref_Type` / `Comp_Ref` /
  `Comp_Bwd_Ref` / `Uni_Comp_Ref` CDF families (`av1_refcdf_compmode` / `_comprftype` / `_compref` /
  `_compbwdref` / `_unicompref`); `av1_read_comp_mode` / `av1_read_compound_ref` (5.11.25) +
  `av1_write_comp_mode` / `av1_write_compound_ref`; the `Av1CompCtxIdx` context-slot layout.
- **`tests/av1_intermode.tcyr`** (extended): compound CDF-structure asserts, `test_comp_mode_rt`,
  `test_compound_ref_unidir` / `_bidir` / `_adaptive` — 396 assertions total.

### Scope / deferred
- The compound reference SELECTION tree + `comp_mode`. The `comp_mode` gate (`reference_select &&
  Min(bw4,bh4) >= 2`), the skip_mode / segment branches, and the neighbour-count CDF contexts (spec 8.3)
  are the caller's concern / caller inputs; the compound MODE path (`compound_mode` + the two-list
  `assign_mv`), motion mode, interp filter, and compound type are later bites (roadmap.md).

## [0.7.68] - 2026-07-13

**Inter prediction — the reference-selection reads (spec 5.11.30 + 5.11.25, single prediction).** The
inter block's reference layer: which references the block uses. Extends `src/av1_intermode.cyr` with:

- **the Is_Inter + Single_Ref CDFs** — transcribed per-value from the §10 defaults (`Is_Inter[4]`,
  `Single_Ref[3][6]`) into a 66-entry blob (`av1_refcdf_new` / `_blob` + accessors);
- **`av1_read_is_inter`** (5.11.30) — the `@@is_inter` symbol (intra vs inter) via `Is_Inter[ctx]`;
- **`av1_read_single_ref`** (5.11.25, the single-reference else-branch of `read_ref_frames`) — the
  `single_ref_p1..p6` binary tree decoding `RefFrame[0]` from the seven references (the four forward
  `LAST` / `LAST2` / `LAST3` / `GOLDEN` via `p1=0` then `p3`/`p4`/`p5`, the three backward `BWDREF` /
  `ALTREF2` / `ALTREF` via `p1=1` then `p2`/`p6`), writing `RefFrame[0..1]` (`[1]` = `NONE`);
- the paired `av1_write_is_inter` / `av1_write_single_ref` encoders.

Each of the six `single_ref_pN` symbols draws its CDF from `Single_Ref[ctx][N-1]` where `ctx` is a
count of the neighbours' reference usage (spec 8.3) — a caller input here (the neighbour count is
deferred, as the MV-prediction scans deferred their tile bounds). Verified by 322 assertions (56 new):
a CDF-structure check against §10, an `is_inter` round-trip over both symbol values × every context,
and a round-trip of **all seven single references** (each codes a unique `p1..p6` path), in both static
and adaptive CDF modes. A **3-slice adversarial spec review** (CDF tables + layout / the single_ref
tree + encoder-inverse / is_inter + safety + tests + libaom-dav1d cross-check, each finding
adversarially verified) returned **no findings** — because a self-round-trip cannot catch a *shared*
encode/decode bug, reviewers per-value-diffed all 22 CDF values against §10, verified the `p1..p6` →
RefFrame tree against the spec pseudocode, confirmed the §9 CDF-index mapping (`p1→j0 … p6→j5`)
independently, hand-traced the encoder inverse for all seven references, and cross-checked against
libaom/dav1d. **21,776 suite assertions + 1,140 fuzz assertions, all green; `make lint` + `make
fmt-check` green.**

### Added
- **`src/av1_intermode.cyr`** (extended): the `Is_Inter` / `Single_Ref` CDF family (`av1_refcdf_*`);
  `av1_read_is_inter` / `av1_read_single_ref` (5.11.30 / 5.11.25) + `av1_write_is_inter` /
  `av1_write_single_ref`; `AV1_REF_NONE`.
- **`tests/av1_intermode.tcyr`** (extended): `test_refcdf_structure`, `test_is_inter_rt`,
  `test_single_ref_rt` — 322 assertions total.

### Scope / deferred
- The SINGLE-reference path only. `is_inter`'s `skip_mode` / segment-forced branches are the caller's
  concern; the neighbour-count CDF contexts (spec 8.3) are caller inputs; and the COMPOUND reference
  path (`comp_mode` / `comp_ref_type` / `uni_comp_ref` / `comp_ref` / `comp_bwdref`) is a later bite
  (roadmap.md).

## [0.7.67] - 2026-07-13

**Inter prediction — the single-prediction inter mode reads (spec 5.11.32).** The bite where the
MV-prediction arc **composes**: given a `find_mv_stack` context (the entropy contexts + the candidate
stack + `GlobalMvs`, all from `av1_mv.cyr`), decode an inter block's mode and motion vector. Extends
`src/av1_intermode.cyr` with:

- **the inter-mode CDF family** — `New_Mv` / `Zero_Mv` / `Ref_Mv` / `Drl_Mode`, transcribed per-value
  from the §10 defaults into a 51-entry blob (`av1_imcdf_new` / `_blob` + accessors);
- **`av1_read_inter_mode`** — the single-prediction YMode: `new_mv` (→ NEWMV) else `zero_mv`
  (→ GLOBALMV) else `ref_mv` (→ NEARESTMV / NEARMV), each read with its `find_mv_stack` context
  (`NewMvContext` / `ZeroMvContext` / `RefMvContext`);
- **`av1_read_drl_idx`** — the DRL predictor index `RefMvIdx`: NEWMV scans `drl_mode` over idx 0..1,
  NEARMV starts at 1 and scans idx 1..2, each read only when `NumMvFound > idx + 1`, indexed by
  `DrlCtxStack[idx]`;
- **`av1_assign_mv_single`** — the block's `Mv`: `GLOBALMV` takes `GlobalMvs[0]`, else the predictor is
  `RefStackMv[pos][0]` (pos = 0 for NEARESTMV, `RefMvIdx` for NEARMV, `RefMvIdx`-or-0-if-`NumMvFound≤1`
  for NEWMV), and NEWMV adds the `read_mv` (0.7.66) difference — so `find_mv_stack` (0.7.65) and
  `read_mv` (0.7.66) compose into a decoded inter MV;
- the paired `av1_write_inter_mode` / `av1_write_drl_idx` encoders.

Verified by 266 assertions (74 new): a CDF-structure check against §10, plus a full **compose
round-trip** — build an `Av1MvCtx` carrying the contexts + a candidate stack + `GlobalMvs`, encode
(mode + DRL + the NEWMV difference), decode (mode → DRL → assign_mv), and assert YMode / RefMvIdx /
Mv — across all four modes, the DRL index over `NumMvFound`/`RefMvIdx` combinations (both the DRL-break
and DRL-advance branches at each idx), the single-candidate `pos = 0` path, and adaptive CDFs. A
**4-slice adversarial spec review** (read_inter_mode + CDFs / read_drl_idx / assign_mv + safety / tests
+ libaom-dav1d cross-check, each finding adversarially verified) returned **no findings** — because a
self-round-trip cannot catch a *shared* encode/decode bug, reviewers per-value-diffed the four CDF
families against §10, verified the decode against the 5.11.32 pseudocode independently, hand-traced the
DRL encoder-inverse pairs, and confirmed the `assign_mv` `pos` never OOBs (`RefMvIdx < NumMvFound`, and
`find_mv_stack` pads slots 0/1 with `GlobalMvs`). **21,720 suite assertions + 1,140 fuzz assertions,
all green; `make lint` + `make fmt-check` green.**

### Added
- **`src/av1_intermode.cyr`** (extended): the `New_Mv` / `Zero_Mv` / `Ref_Mv` / `Drl_Mode` CDF family
  (`av1_imcdf_*`); `av1_read_inter_mode` / `av1_read_drl_idx` / `av1_assign_mv_single` (5.11.32) +
  `av1_write_inter_mode` / `av1_write_drl_idx`.
- **`tests/av1_intermode.tcyr`** (extended): `test_imcdf_structure`, `test_inter_mode_rt`,
  `test_drl_idx_rt`, `test_drl_single_candidate`, `test_inter_mode_adaptive` — 266 assertions total.

### Scope / deferred
- SINGLE prediction only. COMPOUND prediction (`compound_mode` + `get_mode` + the two-list `assign_mv`),
  `use_intrabc` (intra block copy), and the `skip_mode` / segment-forced YMode branches are the caller's
  concern / later bites, as are `read_ref_frames` (which sets `RefFrame` / `isCompound`), motion mode,
  interp filter, and compound type (roadmap.md).

## [0.7.66] - 2026-07-13

**Inter prediction — the MV component decode (spec 5.11.32), the first inter mode-info bite.** The
bitstream-read layer for inter blocks begins: `src/av1_intermode.cyr` decodes a motion-vector
*difference* from the entropy stream and adds it to the predicted MV (`PredMv`, from `find_mv_stack`)
to form the block's `Mv`. The leaf-first entry:

- **the MV CDF family** — the nine motion-vector CDF tables (`mv_joint` / `mv_sign` / `mv_class` /
  `mv_class0_bit` / `mv_class0_fr` / `mv_class0_hp` / `mv_fr` / `mv_hp` / `mv_bit`), transcribed
  per-value from the spec §10 defaults into a 286-entry mutable `[MvCtx][comp]` runtime context
  (`av1_mvcdf_new` / `av1_mvcdf_blob` + accessors), with the exact CDF-selection dimensions from the §9
  parsing process;
- **`av1_read_mv`** / **`av1_read_mv_component`** (5.11.32) — decode `mv_joint` (which components are
  non-zero), then for each non-zero component a `mv_sign` + `mv_class` + magnitude split (class 0: a
  bit/fr/hp triple; class > 0: `mv_class` offset bits + fr/hp), honouring the `force_integer_mv`
  (fr = 3) and `!allow_high_precision_mv` (hp = 1) defaults, and add the result to `PredMv`;
- **`av1_write_mv`** / **`av1_write_mv_component`** — the paired encoder (the inverse decomposition:
  the `mv_class` from the magnitude's bit-length, then the bit/fr/hp fields) for round-trip testing,
  with a defensive `mv_class ≤ MV_CLASSES-1` clamp (a no-op for every representable difference — the
  decoder caps `|diff|` at 16384 — that hardens the encoder against an out-of-range future caller).

Verified by 192 assertions: a CDF-structure check against the §10 values, plus **round-trip through the
real symbol coder** (encode a difference → decode → equal) across every magnitude class, every
`mv_class` boundary (16/17/32/33/64/65/…), both precision modes, both CDF-adaptation modes, the intrabc
context, and the `PredMv` add. A **4-slice adversarial spec review** (CDF tables + layout / decode
fidelity / encoder-inverse / tests + libaom-dav1d cross-check + safety, each finding adversarially
verified) returned **no findings** — reviewers per-value-diffed all nine CDF families against §10,
proved the blob layout tiles `[0, 286)` with no overlap or OOB, and checked the decode against the
5.11.32 magnitude formula *independently of the round-trip* (a self-round-trip cannot catch a shared
formula bug). The one refuted finding — a latent encoder OOB for the unreachable `|diff| ≥ 16385` — was
hardened with the clamp above. **21,646 suite assertions + 1,140 fuzz assertions, all green; `make
lint` + `make fmt-check` green.**

### Added
- **`src/av1_intermode.cyr`** (new module, wired after `av1_mv.cyr`): the MV CDF family + `av1_read_mv`
  / `av1_read_mv_component` (5.11.32) + `av1_write_mv` / `av1_write_mv_component`.
- **`tests/av1_intermode.tcyr`**: `test_mvcdf_structure`, `test_mv_roundtrip_full` / `_classes` /
  `_precision`, `test_mv_predmv_add`, `test_mv_intrabc_ctx` — 192 assertions.

### Scope / deferred
- Only the MV component decode + its CDFs. The rest of inter mode-info — `is_inter`, the reference-frame
  reads (`read_ref_frames`), the inter mode reads (`new_mv` / `zero_mv` / `ref_mv` / `drl_mode`, which
  consume the `find_mv_stack` contexts), `assign_mv`, motion mode, interp filter, and compound type —
  are later bites (roadmap.md). `use_intrabc` is passed as the `MvCtx` by the caller.

## [0.7.65] - 2026-07-13

**Inter prediction — the `find_mv_stack` driver (spec 7.10.2).** The bite that ties the MV-prediction
arc together: the process that builds an inter block's complete ordered candidate MV list plus the
entropy contexts the mode reader consults. Extends `src/av1_mv.cyr` with the full `find_mv_stack`
process (temporal scan the sole deferral):

- **`av1_find_mv_stack`** — the driver: resets the stack, runs the spatial scan sequence (row/col at
  deltas −1/−3/−5 + the top-left and top-right corner points), tracks the above/left match flags into
  `CloseMatches`/`TotalMatches`, applies the `REF_CAT_LEVEL` weight bonus to the immediate-neighbourhood
  candidates, two-region-sorts the stack (`[0, numNearest)` then `[numNearest, NumMvFound)`), fills to
  2 via `extra_search`, and derives the contexts + clamps — all in the spec's exact ordered-step
  sequence (including the subtle `FoundMatch` reset points);
- **`av1_mv_extra_search`** + **`av1_add_extra_mv_candidate`** + **`av1_mv_store_combined`**
  (7.10.2.11/12) — the fill-to-2: the two-pass partial-match search of the row above / column left, the
  single-prediction sign-bias-adjusted dedup/append (weight 2, no lowering) + the global-motion fill
  (positions filled *without* incrementing `NumMvFound`, per the spec note), and the compound
  `RefIdMvs`/`RefDiffMvs`/`combinedMvs` combine machinery;
- **`av1_mv_context_and_clamping`** (7.10.2.14) — the `DrlCtxStack` (per-entry DRL context from the
  weight gap at `REF_CAT_LEVEL`), `NewMvContext`/`RefMvContext` (from `CloseMatches`/`TotalMatches`/
  `numNew`), `ZeroMvContext` (0 — temporal deferred), and the MV clamp;
- **`av1_clamp_mv_row`/`_col`** (spec 6) — clamp an MV so the referenced block stays within `MV_BORDER
  + block·8` of the frame edge;
- the extended `Av1MvCtx` (sign-bias pointer + the driver outputs + the extra-search scratch) with the
  `av1_mvctx_set_signbias` / output accessors (`_close_matches` / `_total_matches` / `_newmv_context` /
  `_refmv_context` / `_zero_context` / `_drl_context`).

Verified by 255 assertions (60 new) with known answers **independently computed by a spec-literal Python
port** (`scratchpad/mvdriver_ref.py`, no shared code): the above+left two-candidate case (weight bonus,
`NewMvContext`), the empty→global-fill and one→global-fill cases (the fills not counted toward
`NumMvFound`), the positive and negative MV clamps, `DrlCtxStack` `z=1` and `z=2` branches, all three
context branches, the compound `extra_search` combine, and single-prediction sign-bias negation + the
distinct-append path. A **5-slice adversarial spec review** (driver orchestration / extra_search+add_
extra / context+clamp / record-layout+OOB+hang safety / tests+libaom-dav1d cross-check, each finding
adversarially verified) returned **no findings** — reviewers traced the exact scan/`FoundMatch`
sequence, verified the extended-context offsets never overlap or OOB, and confirmed the sign-bias
negation, the global-fill-not-counted rule, and the clamp arithmetic against the spec. The four refuted
findings were coverage suggestions, all folded into the suite (the `z=2` DrlCtx, sign-bias negation,
negative clamp, and distinct-append cases). **21,454 suite assertions + 1,140 fuzz assertions, all
green; `make lint` + `make fmt-check` green.**

### Added
- **`src/av1_mv.cyr`** (extended): `av1_find_mv_stack` (7.10.2); `av1_mv_extra_search` /
  `av1_add_extra_mv_candidate` / `av1_mv_store_combined` (7.10.2.11/12); `av1_mv_context_and_clamping`
  (7.10.2.14); `av1_clamp_mv_row` / `_col` (spec 6); the extended `Av1MvCtx` + `av1_mvctx_set_signbias`
  / `_signbias` / `_set_use_ref_frame_mvs` + the output accessors.
- **`tests/av1_mv.tcyr`** (extended): `test_driver_*` D1–D10 (above/left, global fills, clamp ±, DrlCtx
  z=1/z=2, context branches, compound combine, sign-bias) — 255 assertions total.

### Scope / deferred
- The full `find_mv_stack` EXCEPT the **temporal scan** (7.10.2.5, step 11 `if use_ref_frame_mvs:
  temporal_scan`) — it needs the DPB's saved motion field (deferred with the DPB). The driver skips it
  and leaves `ZeroMvContext` at 0, which is correct for `use_ref_frame_mvs == 0`. The caller pre-sets
  `GlobalMvs` (`av1_setup_global_mv`); the MI grid is populated by inter mode-info (the next bite).

## [0.7.64] - 2026-07-13

**Inter prediction — the spatial neighbour scans (spec 7.10.2.2/3/4 + 7.10.2.7).** The third bite of
the MV-prediction arc, and the largest: the traversal that finds matching-reference neighbours (the
row above, the column to the left, the top-left/top-right corners) and feeds their motion vectors into
the candidate stack. Extends `src/av1_mv.cyr` with:

- the **per-4×4 MI grid** `Av1MiRec` — a cell holding `avail` (decoded-this-frame) / `is_inter` /
  `MiSize` / `YMode` / `RefFrames[2]` / `Mvs[2]`, frame-addressed, with `av1_mv_grid_new` / `_cell` /
  `_set`; populated by inter mode-info (a later bite) — here it's caller/test-built;
- the **scan context** `Av1MvCtx` bundling the grid + frame stride + tile bounds + current block
  (`MiRow`/`MiCol`/`MiSize`) + the block's `RefFrame[0..1]` + `GlobalMvs[0..1]` / `GmType` + the
  precision flags + `FoundMatch` + the candidate stack, with grouped setters, `av1_mvctx_is_inside`,
  and the `FoundMatch` accessors;
- **`av1_mv_scan_row`** / **`av1_mv_scan_col`** (7.10.2.2/3) — the neighbour traversal: the `end4`
  bound (`Min(Min(bw4, MiCols−MiCol), 16)`), the `deltaRow`/`deltaCol` parity adjustment for far rows/
  columns, the `len`-stepping (a wide neighbour is examined once, advancing by its covered extent),
  `useStep16` for ≥64-sample blocks, `weight = len·2`, and the `is_inside` tile-edge break;
- **`av1_mv_scan_point`** (7.10.2.4) — a single corner probe (weight 4) gated on `is_inside` AND the
  cell's `avail` (the top-right corner may be inside the tile but not yet decoded, so its stored MI
  would be stale);
- **`av1_add_ref_mv_candidate`** (7.10.2.7) + the **search-stack selection preambles**
  (`av1_mv_search_stack` / `av1_mv_compound_search_stack`, 7.10.2.8/9) — the `is_inter` gate, the
  single (each candidate list vs `RefFrame[0]`) / compound (both refs) dispatch, and the `GLOBALMV` /
  `GLOBAL_GLOBALMV` global-motion substitution (a `>TRANSLATION` model on a large block substitutes
  `GlobalMvs`) — then delegating the dedup/append/`NewMvCount` to the reviewed `av1_mv_stack_add`.

Verified by 195 assertions (62 new) with known answers **independently computed by a spec-literal
Python port** (`scratchpad/mvscan_ref.py`, no shared code): the basic scan, different-reference
rejection, `scan_row`/`scan_col` len-stepping, the `is_inside` tile-edge break, the `scan_point`
`avail` gate, the `GLOBALMV` substitution, `NewMvCount`, compound, both-lists-match, the `deltaRow`=-3
parity adjustment (even and odd `MiRow`/`MiCol`), the `scan_col` transpose parity, top-left
`scan_point`, `useStep16`, and the compound `GLOBAL_GLOBALMV` per-list substitution. A **4-slice
adversarial spec review** (scan_row/col geometry / scan_point+add_ref+selection / record-layout+OOB+
hang safety / tests+libaom-dav1d cross-check, each finding adversarially verified) returned **no
findings** — reviewers hand-traced the parity math, proved the `is_inside` gate before every grid read
prevents OOB (and that `len ≥ 1` prevents an infinite loop), and confirmed the single-dispatch checks
`RefFrame[0]` against BOTH neighbour lists (not the `REF1==REF1` bug). The four refuted findings were
coverage suggestions — the three parity/compound cases above were folded into the suite, and the
tile⊆grid caller invariant (the load-bearing OOB precondition) is now documented at
`av1_mvctx_set_tile`. **21,394 suite assertions + 1,140 fuzz assertions, all green; `make lint` +
`make fmt-check` green.**

### Added
- **`src/av1_mv.cyr`** (extended): `Av1MiRec` grid (`av1_mv_grid_new` / `_cell` / `_set`); `Av1MvCtx`
  (`av1_mvctx_new` + setters + `_is_inside` / `_cell` / `_found_match` / `_clear_found_match`);
  `av1_mv_search_stack`, `av1_mv_compound_search_stack`, `av1_add_ref_mv_candidate`, `av1_mv_scan_row`,
  `av1_mv_scan_col`, `av1_mv_scan_point`.
- **`tests/av1_mv.tcyr`** (extended): `test_mvctx_basics` + 16 scan scenarios (S1–S16) — 195 assertions.

### Scope / deferred
- The SPATIAL scans + selection + the grid/context. The MI grid is populated by inter mode-info
  (later). The TEMPORAL scan (7.10.2.5/6, needs the DPB's deferred saved MVs), the extra search
  (7.10.2.11), the context/clamping (7.10.2.14), and the `find_mv_stack` DRIVER (the scan ordering,
  the `REF_CAT_LEVEL` bonus, the foundAbove/Left tracking, the sorts) — plus the NewMv/RefMv/Zero/DRL
  entropy contexts — are the next bites (roadmap.md).

## [0.7.63] - 2026-07-13

**Inter prediction — the MV candidate stack (spec 7.10.2).** The second bite of the MV-prediction
arc: the ordered list of candidate MVs that `find_mv_stack` builds for an inter block, plus the two
operations that manage it. Extends `src/av1_mv.cyr` with:

- the **candidate-stack record** `Av1MvStack` — `RefStackMv[8][2][2]` (idx × list × row/col) +
  `WeightStack[8]` + `NumMvFound` / `NewMvCount`, with `av1_mv_stack_new` / `_reset` / `_num` /
  `_newmv_count` / `_weight` / `_row` / `_col`;
- **`av1_mv_stack_add`** — the dedup-or-append core shared by the search-stack (7.10.2.8, single) and
  compound search-stack (7.10.2.9) processes: it lowers the caller-selected candidate to the frame's
  MV precision, then either adds `weight` to a matching stack entry (single prediction matches list 0;
  compound requires BOTH lists) or appends it (capped at `MAX_REF_MV_STACK_SIZE` = 8; a full stack
  drops a new candidate but a match still accumulates weight), and increments `NewMvCount` per
  `has_newmv(cand_mode)` independent of the dedup outcome;
- **`av1_mv_stack_sort`** + `av1_mv_stack_swap` — the sorting process (7.10.2.13): a **stable**
  descending bubble sort by weight (the strict `<` keeps equal-weighted candidates in insertion
  order) with the `newEnd` early-out, over a caller-given sub-range so `find_mv_stack` can order the
  near and far halves separately;
- **`av1_has_newmv`** — the six NEWMV-carrying inter modes (`NEWMV`, `NEW_NEWMV`, `NEAR_NEWMV`,
  `NEW_NEARMV`, `NEAREST_NEWMV`, `NEW_NEARESTMV`);
- and a refactor extracting **`av1_lower_mv_comp`** (one MV component through 7.10.2.10) as the single
  source of truth, so the stack-add lowers raw components without allocating a temporary MV; the
  whole-MV `av1_lower_mv_precision` now delegates to it (behaviour-preserving, covered by the 0.7.62
  tests).

Verified by 133 assertions (79 new): single + compound dedup (incl. the both-lists-must-match
compound case), weight accumulation, `NewMvCount` incrementing even on a dedup, the full-stack drop,
`has_newmv` over all 12 inter modes, a stable descending sort whose equal-weight ordering is
hand-traced against the spec bubble sort, a sub-range sort leaving outside entries untouched, a
compound sort exercising the both-lists swap, and a dedup-after-lowering case (distinct raw
candidates that collapse to the same lowered MV). A **4-slice adversarial spec review** (add /
sort+swap / has_newmv+refactor+layout / tests+libaom-dav1d cross-check, each finding adversarially
verified) returned **no findings** — reviewers hand-traced the bubble sort for stability, verified the
`RefStackMv` flattening (`idx*4 + list*2 + comp`) never goes OOB, and confirmed the `lower_mv_comp`
refactor reproduces 7.10.2.10 component-for-component. The two refuted findings were coverage
suggestions, both folded into the suite (the compound-sort and dedup-after-lowering cases above).
**21,332 suite assertions + 1,140 fuzz assertions, all green; `make lint` + `make fmt-check` green.**

### Added
- **`src/av1_mv.cyr`** (extended): `Av1MvStack` + `av1_mv_stack_new` / `_reset` / `_num` /
  `_newmv_count` / `_weight` / `_row` / `_col`; `av1_mv_stack_add` (search stack 7.10.2.8/9);
  `av1_mv_stack_sort` + `av1_mv_stack_swap` (sorting 7.10.2.13); `av1_has_newmv`; `av1_lower_mv_comp`.
- **`tests/av1_mv.tcyr`** (extended): `test_has_newmv`, `test_stack_add_single`, `test_stack_full`,
  `test_stack_add_compound`, `test_stack_sort`, `test_stack_sort_subrange`, `test_stack_sort_compound`,
  `test_stack_dedup_after_lowering`, `test_stack_reset` — 133 assertions total.

### Scope / deferred
- Only the STACK MECHANICS. The neighbour scans (`scan_row` / `scan_col` / `scan_point` / temporal)
  that FEED candidates into the stack read the per-block MI grid (`RefFrames` / `Mvs` / `YModes` /
  `MiSizes`) that inter mode-info produces — not yet built — as does the caller-side global-MV
  substitution; the `find_mv_stack` driver, the `REF_CAT_LEVEL` bonus application, and the
  NewMv/RefMv/Zero/DRL entropy contexts are later bites (roadmap.md).

## [0.7.62] - 2026-07-13

**Inter prediction — the MV-prediction foundation (spec 7.10.2).** Motion-vector prediction
(`find_mv_stack`) is one of the largest AV1 subsystems; this is its **leaf-first first bite** — the
self-contained pieces the rest of the process composes. `src/av1_mv.cyr` adds:

- the **motion-vector representation** `Av1Mv` — a `(row, col)` pair in 1/8-luma-sample units
  (`mv[0]` = row, `mv[1]` = col, matching the spec's `mv[]` convention) with
  `av1_mv_new` / `av1_mv_row` / `av1_mv_col` / `av1_mv_set`;
- **`av1_lower_mv_precision`** (spec 7.10.2.10) — drops an MV to the frame's allowed precision:
  a no-op under `allow_high_precision_mv`, else clears the 1/8-pel bit toward zero, or snaps to whole
  luma samples under `force_integer_mv`;
- **`av1_setup_global_mv`** (spec 7.10.2.1) — the **global-motion MV candidate**: projects the
  block's central luma sample through the reference's warp model (`gm_type` + `gm_params`, already
  parsed into the frame header by `av1_global_motion_params`) and lowers it to the frame's precision.
  This is the `GLOBALMV` predictor and the default candidate `find_mv_stack` falls back to. The
  translation model shifts the stored translation from 1/2^16 warp precision to 1/8-pel (arithmetic
  `>>>`, since `gm_params` may be negative); the rotzoom/affine models project through the 2×3 affine
  matrix and round with `Round2Signed` (the symmetric variant, reusing `av1_round2_signed` from
  `av1_intra.cyr` — not the floor-only `av1_round2`).

Verified by 54 assertions with known answers **independently computed by a spec-literal Python port**
(`scratchpad/mv_ref.py`) that shares no code with the implementation — covering all model types
(identity / translation / rotzoom / affine), high/low precision, `force_integer_mv`, negative
projections, non-zero block origins, a full rotzoom exercising every `yc` term + the `mi_row→y`
wiring, and a negative projection that distinguishes `Round2Signed` from `Round2`. A **4-slice
adversarial spec review** (guards+translation / rotzoom-affine projection+overflow / lower_mv_precision
+ composition / tests+libaom-dav1d cross-check, each finding adversarially verified) returned **no
findings** — reviewers hand-recomputed the projection cases from the spec pseudocode and confirmed the
matrix indices, shift kinds (arithmetic vs logical), rounding kind (`Round2Signed`), and i64 overflow
bounds (worst-case products ≈ 2^41, far below 2^63). The two refuted findings were coverage
suggestions, both folded into the suite as the two extra cases above. **21,253 suite assertions +
1,140 fuzz assertions, all green; `make lint` + `make fmt-check` green.**

### Added
- **`src/av1_mv.cyr`**: `Av1Mv` (row, col) + `av1_mv_new` / `av1_mv_row` / `av1_mv_col` / `av1_mv_set`;
  `av1_lower_mv_precision` (7.10.2.10); `av1_setup_global_mv` (7.10.2.1).
- **`tests/av1_mv.tcyr`**: `test_mv_repr`, `test_round2_signed` (the Round2Signed contract av1_mv
  relies on), `test_lower_mv_precision`, `test_setup_global_mv` — 54 assertions.

### Scope / deferred
- Only these leaves. The MV candidate STACK — spatial scan (`scan_row` / `scan_col` /
  `add_ref_mv_candidate`), temporal scan (needs the DPB's saved MVs), `extra_search`, the sorting
  process, and the `NewMv` / `RefMv` / `Zero` / DRL contexts — plus the `find_mv_stack` driver, are
  the next bites of the MV-prediction arc (roadmap.md), building on the storage + global candidate this
  bite establishes.

## [0.7.61] - 2026-07-13

**Inter prediction — the reference-frame buffer / DPB (spec 7.20 + 7.21).** The decoded-picture
buffer: the ring of decoded reference frames that inter prediction reads from. `src/av1_dpb.cyr`
adds the eight-slot pixel `FrameStore` (`Av1Dpb`) and the two processes that drive it — the
**reference frame update process** (7.20) saves a decoded frame's pixels into every slot flagged by
`refresh_frame_flags`, and the **reference frame loading process** (7.21) serves a
`show_existing_frame` back from a slot. The per-slot *metadata* (dimensions, order hints, saved
global-motion) already lived in `Av1RefState` (`av1_frame_update_refs`); `av1_dpb_update` now runs
both halves so one call is the whole 7.20 process. Two things this unlocks:

- **The inter hook** — `av1_dpb_ref_frame(dpb, fh, refFrame)` maps a frame's `LAST_FRAME`..
  `ALTREF_FRAME` reference through `ref_frame_idx` to the stored `DrFrame` the MC driver
  (`av1_mc_pred_block`, 0.7.60) reads. This is the seam that will connect the DPB to motion
  compensation once inter mode-info lands.
- **Multi-frame decode** — `av1_decode_stream` walks a whole OBU stream, decodes **every** coded
  frame into the DPB (running the reference frame update after each so a later frame can reference
  an earlier one), and serves `show_existing_frame` from the ring — returning the last shown frame.
  `av1_decode_obus` stays the single-frame entry point (unchanged); this is its multi-frame
  superset.

Verified by 82 assertions: unit tests pin the exact slot semantics (the `(refresh_frame_flags >> i)
& 1` bit-to-slot mapping, the `frame_to_show_map_idx` load, the `refFrame - LAST_FRAME` ref
mapping — each with distinct dummy frames so an off-by-one is caught) plus a real end-to-end
multi-keyframe OBU stream through `av1_decode_stream`. A **5-slice adversarial spec review**
(reference-frame update 7.20 / loading 7.21 / inter-hook + walk / hostile-input safety /
tests + dav1d-libaom cross-check, each finding adversarially verified) returned **no findings** —
the reviewers confirmed the aliasing store is behaviorally identical to the spec's per-slot pixel
copy (every decode yields a fresh, never-mutated frame), the load/update ordering matches the
decode-frame-wrapup sequence, and the tests genuinely pin the mappings. **21,199 suite assertions +
1,140 fuzz assertions, all green; `make lint` + `make fmt-check` green.**

### Added
- **`src/av1_dpb.cyr`**: `Av1Dpb` (the 8-slot decoded-frame `FrameStore`) + `av1_dpb_new` /
  `av1_dpb_frame` / `av1_dpb_valid` / `av1_dpb_count`; `av1_dpb_store` (7.20 pixel half) +
  `av1_dpb_update` (full 7.20: pixel store + `av1_frame_update_refs`); `av1_dpb_load` (7.21);
  `av1_dpb_ref_frame` (the inter/MC hook); `av1_decode_stream` (the multi-frame OBU-stream driver).
- **`tests/av1_dpb.tcyr`**: `test_dpb_store_slots` / `_store_all` / `_store_reject` (7.20),
  `test_dpb_load` (7.21), `test_dpb_ref_frame` / `_accessors`, `test_dpb_update_full` (pixel +
  metadata), `test_stream_single` / `_two_frames` / `_reject` (`av1_decode_stream`) — 82 assertions.

### Scope / deferred
- Only the **pixel** `FrameStore` ring is new. The saved-CDF / saved-MV / saved-segment-id outputs
  of 7.20 and the full 7.21 metadata reload are inter-only decode state (later bites). Because the
  tile decoder is intra-only so far, `av1_decode_stream` fully decodes keyframe / intra-only streams
  and serves `show_existing`; a genuine inter frame's tile decode awaits the inter mode-info bite
  (roadmap.md).

## [0.7.60] - 2026-07-13

**Inter prediction — the MC driver (`av1_mc_pred_block`, spec 7.11.3.1 steps 10 + 13).**
The piece that composes the two reference-tested leaf kernels into block prediction: it
takes a motion vector and a same-sized reference frame, splits the MV into an integer
top-left + a 1/16-pel phase per axis, gathers the (possibly out-of-frame, edge-clamped)
padded reference block via `av1_mc_emu_edge`, filters it with `av1_mc_put_8tap`, and writes
the `Clip1`'d result into the destination `DrFrame`. Scoped to the base inter case — single
reference, translation-only (no warp), non-compound, **unscaled** (reference plane dims ==
current plane dims); BILINEAR, scaled references, compound, OBMC, and warp are cleanly
rejected as later bites. **Geometry**: for equal frame dimensions the full motion-vector
scaling process (spec 7.11.3.3) collapses exactly to `pos16 = (x << 4) + ((2*mv) >>> sub)`,
`integer = pos16 >>> 4`, `phase = pos16 & 15` (`xScale == 1<<14`, `stepX == 1024`, the
`halfSample`/`off` rounding terms cancel — proven against a literal port of the full
process, both MV signs). **Gather**: the driver copies the exact `Clip3`-clamped read
window and lets `emu_edge` replicate it outward, which is pixel-identical to the spec's
per-sample plane clamp. Verified against a **spec-literal Python reference**
(`scratchpad/mc_driver_ref.py`) whose `Subpel_Filters` table is parsed straight out of the
AV1-spec markdown, so it shares no table or kernel code with `src/av1_mc.cyr`: 18
known-answer cases (integer/H-only/V-only/H+V paths, each overhang direction, wholly-out MVs,
chroma with subsampled MV, the `w≤4`/`h≤4` 4-tap remap, mixed filter sets, extreme MVs both
signs, 8/10/12-bit) plus a full chroma-block pixel dump, write-confinement, and
border-independence checks. A **5-slice adversarial spec review** (geometry / gather /
filters / safety / tests-cross-impl, each with independent adversarial verification of every
finding) returned **3 confirmed findings, all fixed in this cut**:

- **[critical]** the block-inside-plane guard formed `x + w` as an i64 before comparing to
  the plane width, which **wraps for a hostile `x` near i64-max** and slips an unclamped
  coordinate into the write-back (`dr_frame_set` has no bounds check → OOB write). Fixed to
  the overflow-safe subtraction form `x > pw - w` (`pw - w`, `ph - h` cannot overflow given
  the validated `w,h ∈ [1,128]`, `pw,ph ∈ [1,16384]`), regression-tested with the i64-max
  `x`/`y` attack inputs.
- **[major]** the unscaled-reference gate compared only the *per-plane* dims, not the luma
  frame dims — subsampled chroma planes collide across different luma sizes (luma 24×18 and
  23×17 both give 12×9 chroma at 4:2:0), so a **scaled reference was silently accepted and
  emitted wrong chroma pixels**. Fixed to also require equal luma `FrameWidth`/`FrameHeight`
  (spec 7.11.3.3 derives scaledness from luma), regression-tested with the collision pair on
  both the luma and chroma plane.
- **[minor]** `av1_mc_put_8tap`'s 2-pass (H+V) path allocated its intermediate buffer per
  call from the arena allocator (never freed), so per-block invocation grew memory unbounded
  across a frame — the very pattern the driver's own persistent scratch exists to avoid.
  Fixed with a lazily-built persistent module-global mid scratch
  (`av1_mc_mid_scratch`, sized for the largest block once).

Two refuted findings were test-coverage suggestions (2×2 chroma blocks; a handful of
untested 12-bit 1D / SMOOTH-`w≤4` branches — all independently verified numerically correct
by the reviewers' own sweeps). **21,117 suite assertions + 1,140 fuzz assertions, all green;
`make lint` + `make fmt-check` green.**

### Added
- **`src/av1_mc.cyr`**: `av1_mc_pred_block(dst, ref, plane, x, y, w, h, mv_row, mv_col,
  filt_x, filt_y)` — the single-reference unscaled translation-only MC driver; `av1_mc_pos16`
  (the 7.11.3.3 unscaled 1/16-pel split); `av1_mc_drv_scratch` / `av1_mc_mid_scratch`
  (persistent gather/rect/out/mid scratch blobs) + the `Av1McDrv` size enum.
- **`tests/av1_mc_driver.tcyr`**: `test_mc_pos16` (geometry split incl. negative-MV floor +
  chroma halving), `test_mc_pred_known_answers` (18 spec-literal cases),
  `test_mc_pred_chroma_full`, `test_mc_pred_confinement`, `test_mc_pred_border_independent`,
  `test_mc_pred_rejects` (BILINEAR / scaled-ref incl. the chroma collision / i64-overflow /
  null / range) — 157 assertions.

### Fixed
- **[critical]** `av1_mc_pred_block` i64-overflow bypass of the block-inside-plane guard →
  OOB write; now the overflow-safe subtraction form.
- **[major]** `av1_mc_pred_block` accepted a scaled reference when subsampled chroma plane
  dims collided; now gates on the luma frame dims too.
- **[minor]** `av1_mc_put_8tap` H+V per-call arena allocation → unbounded growth across a
  frame; now a persistent module-global mid scratch.

### Scope / deferred
- The single-reference, unscaled, translation-only, non-compound base case only. The
  reference-frame buffer/DPB (needs multi-frame decode), MV prediction, inter mode-info, and
  compound/OBMC/warp/scaled-reference/BILINEAR prediction are the next bites of the inter
  arc (roadmap.md).

## [0.7.59] - 2026-07-13

**Inter prediction — the frame-boundary block fetch (`emu_edge`, spec 7.11.3.2).** A
faithful port of dav1d's `emu_edge_c` (`src/mc_tmpl.c`): `av1_mc_emu_edge` fetches a
`bw×bh` reference block at a source position `(x, y)` that may lie partly or wholly
outside the frame, **clamping out-of-bounds reads to the nearest edge pixel** (the AV1
frame-boundary MC rule). It copies the visible portion, then replicates the edge pixels
outward — left/right along each visible row, then the top rows from the first (already
edge-extended) visible row and the bottom rows from the previous written row, exactly as
dav1d does. This is the padded-block fetch that will feed `av1_mc_put_8tap` when a motion
vector points near or past a frame edge. Verified against a **Python port of `emu_edge_c`**
(`scratchpad/emu_edge.py`): a fully-inside block plus the four out-of-frame cases
(top-left, bottom-right, bottom-left overhangs, and a block wholly left of the frame — a
single visible column replicated across the whole block), matched via position-weighted
checksums + spot pixels. A 2-dimension adversarial review (extension-geometry +
index/bounds-safety) returned **no findings**. **20,960 suite assertions + 1,140 fuzz
assertions, all green; `make lint` green.**

### Added
- **`src/av1_mc.cyr`**: `av1_mc_emu_edge(bw, bh, iw, ih, x, y, dst, doff, dstride, ref,
  roff, rstride)` — the frame-boundary reference-block fetch with edge clamping.
- **`tests/av1_mc_emu_edge.tcyr`**: `test_emu_edge` — 5 cases (center no-extension + the
  four out-of-frame cases) against the dav1d `emu_edge_c` reference.

### Scope / deferred
- The `emu_edge` fetch only (operates on i64 sample arrays). The MC **driver** that splits a
  motion vector into integer + sub-pel parts, calls `emu_edge` to gather the padded reference
  block, and drives `put_8tap` into the `DrFrame` is the next bite; the reference-frame buffer
  (DPB, needs multi-frame decode), MV prediction, and inter mode-info follow.

## [0.7.58] - 2026-07-12

**Inter prediction — the `put_8tap` motion-compensation kernel (spec 7.11.3.2).** A
faithful port of dav1d's `put_8tap_c` (`src/mc_tmpl.c`): `av1_mc_put_8tap` predicts a w×h
block from reference samples via the sub-pel filters, with dav1d's intermediate precision.
Four branches — **integer** (copy), **H-only**, **V-only**, and **H+V** (the 2-pass path:
horizontal filter into a `(h+7)`-row mid buffer at shift `6−ib`, then vertical at `6+ib` +
`Clip1`; `ib` = 4 for 8/10-bit, 2 for 12-bit). Filter selection matches dav1d: set =
`filter_type&3` for `w/h>4`, the `w≤4` variant sets (3/4) otherwise; phase = `mx−1`/`my−1`.
Verified against a **Python port of `put_8tap_c`** across all four branches, both
filter-selection paths (8×8 → sets 0–2, 4×4 → the `w≤4` sets), REGULAR + SHARP, at 8-bit —
matched via position-weighted checksums + spot pixels. A 2-dimension adversarial review
(shifts/precision + filter-selection/edges) found **no correctness defects** (its one nit
— no in-kernel clamp on the mx/my sub-pel index — was refuted: dav1d doesn't clamp either;
the caller masks mx/my to 0..15 by construction, and the kernel matches dav1d across the
whole valid domain). **20,945 suite assertions + 1,140 fuzz assertions, all green; `make
lint` green.**

### Added
- **`src/av1_mc.cyr`**: `av1_mc_put_8tap(dst, doff, dstride, src, soff, sstride, w, h, mx,
  my, filter_type, bit_depth)` + `av1_mc_8tap` (8-tap dot product) + `av1_mc_subpel_row`.
- **`tests/av1_mc_kernel.tcyr`**: `test_put_8tap` — 6 cases (integer, H, V, H+V, `w≤4`
  H+V, SHARP H+V) against the dav1d `put_8tap_c` reference.

### Scope / deferred
- The `put_8tap` kernel only (operates on padded i64 sample arrays). The MC **driver**
  (predict a block into the frame from a reference frame + MV, with edge extension), the
  reference-frame buffer (DPB, needs multi-frame decode), MV prediction, and inter
  mode-info are the next bites. dav1d's `prep_8tap` / scaled MC / bilinear / warp variants
  are separate later concerns.

## [0.7.57] - 2026-07-12

**Inter prediction — sub-pel interpolation filter table (spec 7.11.3.2).** First bite of
the inter arc (the last of the four AV1-decode capabilities). New module `src/av1_mc.cyr`
lands the **`Subpel_Filters` table** — dav1d's `dav1d_mc_subpel_filters` (`src/tables.c`),
6 filter sets × 15 sub-pel phases × 8 taps: `0 REGULAR · 1 SMOOTH · 2 SHARP · 3 REGULAR(w≤4)
· 4 SMOOTH(w≤4) · 5 scaled-bilinear`. Stored in dav1d's convention (every phase row sums to
**64**, not the spec's 128 — dav1d carries an extra intermediate-precision bit through its
2-pass filter, so its coefficients are the spec's halved; the `put_8tap` kernel, a later
bite, will match dav1d's shifts to keep the two in one convention). Verified three ways so
a transcription/sign slip fails the build: every one of the 90 phase rows sums to 64;
mirror symmetry `Subpel_Filters[s][p] == reverse(Subpel_Filters[s][14−p])` holds in all 6
sets; and a per-(set,phase) cubic **position-weighted checksum** against 90 goldens
transcribed **independently** from dav1d (pins tap order). A 2-dimension adversarial
review (dav1d-vs-spec convention + table values/set-order) returned **no findings**.
**20,935 suite assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added
- **`src/av1_mc.cyr`**: `av1_subpel_filters_blob` (lazy 6×15×8 table) + `av1_subpel_filter(set,
  phase, tap)`; `enum Av1Mc` (`SUBPEL_SETS=6`, `SUBPEL_PHASES=15`, `SUBPEL_TAPS=8`).
- **`tests/av1_mc.tcyr`**: `test_subpel_invariants` (row-sums, symmetry, spot values) +
  `test_subpel_checksum` (90 position checksums vs the independent transcription).

### Scope / deferred
- The table only. The `put_8tap` 8-tap MC kernel (2-pass H/V filtering with dav1d's
  intermediate precision), the MC driver, the reference-frame buffer (DPB), MV prediction,
  and inter mode-info are the next bites — all table-free now (the dav1d `mc_tmpl.c` /
  `decode.c` references are in hand). Inter is the last of the four AV1-decode tracks;
  multi-tile, 10-bit, and superres are complete.

## [0.7.56] - 2026-07-12

**Superres decodes end-to-end — the superres track is complete (spec 7.16).** The upscale
is now wired into the in-loop pipeline: **deblock → CDEF → superres → loop restoration**.
`av1_apply_loop_filters` inserts an upscale stage after CDEF — when `use_superres` is set
it lifts the reconstruction from `FrameWidth` to `UpscaledWidth` (`av1_superres_upscale_new`
→ a fresh upscaled-width frame). Loop restoration then runs at the upscaled width (its
params already carry `UpscaledWidth`); since LR reads **both** the deblocked (`curr`) and
CDEF frames across the full upscaled width, both are upscaled (they alias when CDEF is
off). The reconstruction frame is still built + decoded at `FrameWidth` (downscaled); only
the post-CDEF output changes width. The `av1_decode_frame` / `av1_frame_dec_new`
`use_superres` reject is **lifted**. A `use_superres` keyframe now decodes to the display
width — verified end-to-end: an all-skip 128→256 (2×) keyframe decodes to a 256-wide
flat-128 frame, with and without CDEF (the separate up-CDEF path). Non-superres decode is
unchanged (`use_superres == 0` ⇒ the new stage is a no-op). A 2-dimension adversarial review (frame-lifecycle across the
superres × CDEF × LR combinations + non-superres regression) returned **no findings**.
**20,748 suite assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added / changed
- **`src/av1_superres.cyr`**: `av1_superres_upscale_new(down, up_w, out_err)` — allocate a
  fresh `UpscaledWidth` frame and upscale `down` into it.
- **`src/av1_decode.cyr`**: `av1_apply_loop_filters` gains the superres stage between CDEF
  and LR (upscales the deblocked + CDEF frames; LR at the upscaled width). `av1_frame_dec_new`
  drops the `use_superres` reject.
- **`tests/av1_decode.tcyr`**: `test_frame_decode_superres` (replaces the old
  `_rejected` test) — a `use_superres` 128→256 keyframe decodes to a 256-wide flat-128
  frame at the correct dims + unchanged height, with and without CDEF.

### Scope / deferred
- Superres is exercised end-to-end for **all-skip** content (the encode lane's reach). A
  superres + loop-restoration end-to-end test (both frames upscaled, LR at the upscaled
  width) awaits a richer test harness; the both-upscaled LR path is covered by inspection
  + the adversarial review. This closes track 2 (superres) of the four AV1-decode
  capabilities — **inter** is the last, and its tables + `mc` reference are already in hand.

## [0.7.55] - 2026-07-12

**Superres upscaling — per-plane frame upscale (spec 7.16).** `av1_superres_upscale_frame`
horizontally upscales a whole downscaled reconstruction frame (each plane at `FrameWidth`)
into an upscaled frame (each plane at `UpscaledWidth`), one row at a time via the 0.7.52–54
kernel stack. Superres scales **only horizontally**, so plane heights are unchanged; the
per-plane widths come straight off the `DrFrame`s (chroma already carries the subsampled
`(w+subx)>>subx` widths, matching dav1d's `in_cw`/`out_cw`), and each plane gets its own
`dx`/`mx0`. Verified against a dav1d Python reference for mono (`8→16`) and a 4:2:0 frame
(luma `8→16` + chroma `4→8` — the subsampled-width path). A 2-dimension adversarial
review (plane-loop + chroma-correctness) returned **no findings**. **20,742 suite
assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added
- **`src/av1_superres.cyr`**: `av1_superres_upscale_frame(down, up, bit_depth)` — the
  per-plane / per-row upscale loop (reads `dr_frame_plane_width/height`, allocates one
  src/dst row scratch per plane, `DR_OK` / `DR_ERR_OOM`).
- **`tests/av1_superres.tcyr`**: `test_superres_upscale_frame` — mono 8×3→16×3 and a
  4:2:0 3-plane 8×4→16×4 (chroma 4×2→8×2), each row checked against the dav1d reference.

### Scope / deferred
- The standalone frame-upscale function. The **pipeline wiring** — inserting it between
  CDEF and loop restoration (deblock → CDEF → **superres** → LR), running LR at the
  upscaled width, and lifting the `av1_decode_frame` `use_superres` reject — is the next
  bite, at which point a superres keyframe decodes end-to-end.

## [0.7.54] - 2026-07-12

**Superres upscaling — geometry (spec 7.16), reference-confirmed against dav1d.** The
horizontal upscale is now correct end-to-end. `av1_superres_step(down_w, up_w)` and
`av1_superres_x0(down_w, up_w, step)` compute the per-plane subpel step `dx` and initial
fractional offset `mx0` that `av1_superres_upscale_row` consumes — exact ports of dav1d's
`scale_fac` + `get_upscale_x0` (`src/decode.c`, user-provided): `dx = ((down_w<<14) +
up_w/2)/up_w`; `err = up_w·dx − (down_w<<14)`; `x0 = (−((up_w−down_w)<<13) + up_w/2)/up_w
+ 128 − err/2`, then `& 0x3fff`. All integer divisions are C-truncating (toward zero,
matching dav1d, incl. the negative numerator in `x0`), and the final mask keeps the low
14 bits when `x0` is negative pre-mask. Verified by 12 `step`/`x0` known-answers (all
matching a Python port of dav1d — e.g. `8→16` → `8192`/`12417`, `8→12` → `10923`/`13780`)
plus two **end-to-end** upscales (geometry → row driver → the reference upscaled row).
A 2-dimension adversarial review (formula-vs-dav1d + edge/overflow) returned **no
findings**. **20,737 suite assertions + 1,140 fuzz assertions, all green; `make lint`
green.**

### Added
- **`src/av1_superres.cyr`**: `av1_superres_step` / `av1_superres_x0` (spec 7.16 / dav1d
  `scale_fac` + `get_upscale_x0`).
- **`tests/av1_superres.tcyr`**: `test_superres_geometry` — 12 `step`/`x0` known-answers
  + two full geometry→driver upscales (`8→16`, `8→12`) against the dav1d reference.

### Scope / deferred
- Geometry only (per-plane widths supplied by the caller — luma uses `FrameWidth →
  UpscaledWidth`, chroma the subsampled widths). The per-plane loop (upscale every row of
  every plane into a new frame) + pipeline wiring (CDEF → superres → LR, LR geometry under
  the upscaled width, and lifting the `av1_decode_frame` `use_superres` reject) are the
  next bites — at which point superres decodes end-to-end.

## [0.7.53] - 2026-07-12

**Superres upscaling — row driver (spec 7.16), reference-confirmed against dav1d.**
`av1_superres_upscale_row(src, src_w, dst, dst_w, dx, mx0, bit_depth)` upscales one plane
row: a single subpel accumulator starts at `mx0 − (1<<14)` (dav1d's `src_x = −1`) and
steps by `dx`, one `av1_superres_filter_pixel` per output. This is the combined-
accumulator form of dav1d's `resize_c` (`src/mc_tmpl.c`), which keeps `src_x` (integer)
and `mx` (fractional, masked to 14 bits) separate; a Python port
(`scratchpad/resize_ref.py`) proves the two forms **identical** and the cyrius output
matches dav1d's `resize_c` byte-for-byte on 2× / 1.5× / flat test vectors. Building the
driver surfaced a latent kernel fix: `av1_superres_filter_pixel`'s integer base now uses
an **arithmetic** shift (`>>>`), since the accumulator is negative at a row's start
(logical `>>` would send the left-edge base to a huge positive index instead of `−1`) —
the positive-only kernel known-answers are unchanged. A 2-dimension adversarial review
(combined-vs-split accumulator equivalence + edge/shift audit) returned **no findings**.
**20,723 suite assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added
- **`src/av1_superres.cyr`**: `av1_superres_upscale_row` (the spec-7.16 / dav1d
  `resize_c` row loop). `av1_superres_filter_pixel` base shift `>>` → `>>>` (arithmetic).
- **`tests/av1_superres.tcyr`**: `test_superres_upscale_row` — 2× (`dx=8192`, `mx0=8321`),
  1.5× (`dx=10923`, `mx0=5461`), and flat, each checked against the dav1d `resize_c`
  reference output (goldens from the Python port).

### Scope / deferred
- The row driver takes `dx`/`mx0` as inputs. Their per-plane **geometry** (dav1d
  `get_upscale_x0` / spec 7.16 — `dx = ((src_w<<14)+dst_w/2)/dst_w`, `mx0` from the
  initial-offset equation) is the next bite, then the per-plane loop + pipeline wiring
  (CDEF → superres → LR, lifting the `use_superres` reject).

## [0.7.52] - 2026-07-12

**Superres upscaling — kernel layer (spec 7.16).** The first of the two remaining
table-dependent decode tracks. Superres codes a frame at a reduced width and upscales
it horizontally back to `UpscaledWidth` on decode (a normative 8-tap poly-phase filter,
run between CDEF and loop restoration). New module `src/av1_superres.cyr` lands the
kernel layer: the **`Upscale_Filter[64][8]` table** + the **per-output-pixel filter
application**. The table is sourced from dav1d's `dav1d_resize_filter` (`src/tables.c`)
— which stores it **negated** (rows sum to −128) — with every value negated back to the
spec's positive-centre form (rows sum to +128, the `Round2(sum, 7)` normalization). It
is verified **structurally** so a transcription/sign slip fails the build, not a decode:
every one of the 64 phase rows sums to 128, phase 0 is the integer-pel identity
`[0,0,0,128,0,0,0,0]`, and mirror symmetry holds (`Upscale_Filter[p]` reversed ==
`Upscale_Filter[64−p]`). `av1_superres_filter_pixel` applies one phase (spec 7.16:
phase = `subpel>>8 & 63`, integer base = `subpel>>14`, taps read `base+k−3` clamped to
the plane edge, `Round2(sum, 7)` + `Clip1`). A 2-dimension adversarial review (kernel-geometry +
table/test-adequacy) confirmed the kernel spec-correct; it caught **one real
test-coverage gap** — the row-sum + symmetry invariants don't pin tap ORDER within a
phase (a permutation preserving the sum, and for the self-mirrored phase 32 the
palindrome, would survive) — which is now closed by a **per-phase position-weighted
cubic checksum against goldens transcribed independently from dav1d** (a second,
separate transcription; agreement verifies the cyrius table row-by-row, position-by-
position). **20,720 suite assertions + 1,140 fuzz assertions, all green; `make lint`
green.**

### Added
- **`src/av1_superres.cyr`**: `enum Av1Superres` (spec 7.16 constants —
  `SCALE_BITS=14`, `EXTRA_BITS=8`, `FILTER_TAPS=8`, `FILTER_OFFSET=3`, `FILTER_SHIFTS=64`,
  …); `av1_upscale_filter_blob` (lazy 64×8 table) + `av1_upscale_filter(idx, tap)`;
  `av1_superres_filter_pixel(src, src_w, subpel_x, bit_depth)`.
- **`tests/av1_superres.tcyr`**: table invariants (64 row-sums, integer-pel, symmetry,
  spot values) + a **per-phase position-weighted checksum** pinning tap order (goldens
  from an independent Python transcription of dav1d) + kernel known-answers (integer-pel
  identity, flat→flat, edge clamp, bit-depth clip, hand-computed fractional phase-17 = 76).

### Scope / deferred
- Kernel layer only (mirrors the CDEF/LR kernel-then-driver split). The per-plane **row
  geometry** (initial subpel position + step, spec 7.16) and the **pipeline wiring**
  (CDEF → superres → LR, and lifting the `av1_decode_frame` `use_superres` reject) are
  the next bites (roadmap.md). Sub-pel interpolation + warp filter tables for **inter**
  are now also in hand (same dav1d paste) for that track.

## [0.7.51] - 2026-07-12

**Multi-tile-group frames — the multi-tile track is complete.** A frame whose tiles
are split across **multiple `TILE_GROUP` OBUs** (each carrying a `TileNum` sub-range,
spec 5.11.1) now decodes; previously only a single group covering the whole frame was
accepted (`tg_count != num_tiles` → `DR_ERR_UNSUPPORTED`). The monolithic
`av1_decode_frame` was decomposed into a **frame-decode context** (`Av1FrameDec`) that
persists the reconstruction frame + the shared frame-sized MI grids + the LR params
across groups: `av1_frame_dec_new` begins the frame, `av1_frame_dec_group` decodes one
group's tiles into the shared grids (requiring each group to continue exactly at the
next `TileNum` — in-order, contiguous, trust-no-input), and `av1_frame_dec_finish` runs
the in-loop filters once over the whole frame when the last tile lands. `av1_decode_obus`
now accumulates standalone tile-group OBUs into one context instead of returning at the
first. `av1_decode_frame` is a thin single-group wrapper over the same context (behavior
byte-identical for the common one-group case — the whole existing suite is the
regression net). A 2-dimension adversarial review (context-lifecycle + ordering/walk)
confirmed the state machine with **no correctness defects** — all three findings
refuted, including a traced check that a stray `FRAME_HEADER` between groups can only
yield a correct frame or a clean error, never wrong pixels; its one coverage observation
(identical flat content can't distinguish a wrong-window grid write) was closed by a
direct Skips-grid probe. **20,575 suite assertions + 1,140 fuzz assertions, all green;
`make lint` green.**

### Added
- **Frame-decode context** (`src/av1_decode.cyr`): `Av1FrameDec` {frame, tile0,
  lr_params, seq, fh, num_tiles, tiles_done} + `av1_frame_dec_new` / `av1_frame_dec_group`
  / `av1_frame_dec_finish`. `av1_decode_frame` reduces to `new → group → finish`;
  `av1_decode_obus` creates the context lazily at the first `TILE_GROUP` OBU and finishes
  when a group completes the frame.
- **Tests** (`tests/av1_decode.tcyr`): `test_frame_decode_multigroup` (drives the context
  directly — two partial groups of one tile each into one shared 256×64 frame → flat-128;
  a Skips-grid probe proving group 1's tile wrote into its own absolute `[32,64)` window;
  plus the out-of-order/non-contiguous first-group reject) and `test_obus_multigroup` (a
  full TD + seq + `FRAME_HEADER` + two `TILE_GROUP` OBU stream through `av1_decode_obus`).
  New hand-built 2-tile-column headers: `frame_mk_fh_2tile` (struct) + `frame_build_seq_2tile`
  / `frame_build_fh_2tile` (bitstream; `tile_cols_log2 = 1`, traced against `av1_tile_info`).

### Scope / deferred
- Multi-tile-group is exercised for **all-skip** tiles (the encode lane's current reach);
  a non-skip end-to-end test awaits the non-skip encode lane. Groups must arrive in
  `TileNum` order (the normal bitstream order); an out-of-order/overlapping group is
  rejected `DR_ERR_UNSUPPORTED`. Multi-group split across **FRAME OBUs** (type 6, one
  embedded group each) is not a real-stream shape and stays single-group per FRAME OBU.

## [0.7.50] - 2026-07-12

**Multi-tile intra correctness — the last table-free multi-tile gaps.** Two
extent-vs-absolute defects in `av1_transform_block` that break intra decode for any
tile past column/row 0 (both latent behind the flat-content 2-tile test): the 0.7.49
scope note had flagged the first, and the adversarial review of that fix surfaced the
second in the same function.

1. **Coeff-context split.** The per-tile `AboveLevelContext` / `LeftLevelContext` (+ Dc)
   arrays are sized to the tile **extent** and cleared tile-relative (spec 5.11.2
   `clear_above/left_context`), but `av1_transform_block` indexed them with **absolute**
   frame-plane coords (`start_x >> 2`) — correct only for a single tile (`MiColStart =
   0`); a windowed tile overran the extent-sized array **and** failed the `(x4+k) <
   max_x4` neighbour bound, zeroing the context past tile column 0. Now rebased to the
   tile origin (`av1_coeff_ctx_col`/`av1_coeff_ctx_row`), landing slot 0 at the tile's
   first column/row.
2. **Intra reference-sample bound.** `av1_transform_block` passed the window **extent**
   (`MI_COLS`/`MI_ROWS`) to `av1_intra_predict`, whose availability clamp `maxX =
   MiCols*MI_SIZE-1` (spec 7.11.2) is a **frame** edge compared against the **absolute**
   `start_x`. For a windowed tile the extent clamp sits *below* the block, collapsing the
   whole above/left reference fill onto the neighbouring tile's edge column/row. Now it
   passes the **frame** MI dims (`FMI_COLS`/`FMI_ROWS`) — the spec-literal `MiCols`, and
   what the parameter meant pre-multi-tile (single tile: `FMI == MI_COLS`).

Both are byte-identical for a single tile (`MiColStart = MiRowStart = 0`, `FMI ==
extent`), so the whole existing suite is the regression net; each fix has a direct unit
test since a non-skip multi-tile end-to-end test awaits the non-skip encode lane.
**20,557 suite assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added
- **Coeff-context rebase** (`src/av1_residual.cyr`): `av1_coeff_ctx_col(tile, start_x,
  subx)` / `av1_coeff_ctx_row(tile, start_y, suby)` = `(start_x >> 2) - (MiColStart >>
  subx)` — the absolute→tile-relative plane-4x4 index for the coeff neighbour context;
  `av1_transform_block` passes these to `av1_coeffs_decode`.
- **Intra reference bound** (`src/av1_residual.cyr`): `av1_transform_block` passes
  `FMI_COLS`/`FMI_ROWS` (frame MI dims) to `av1_intra_predict` in place of the window
  extent `MI_COLS`/`MI_ROWS`, restoring the spec-7.11.2 frame `maxX`/`maxY`.
- **Tests** (`tests/av1_residual.tcyr`): `test_coeff_ctx_tile_relative` (single tile ⇒
  identity; column-windowed `[32,64)` first→slot 0 / 8 MI in→slot 8 / last→slot 31 /
  chroma `subx=1`→slot 0; row-windowed `[16,32)` first→slot 0) and
  `test_intra_predict_multitile_ref` (a DC block at absolute `x=128` whose left column
  127 differs from its own above row 128+ — frame-mi reads 200, the old extent-mi reads
  tile 0's 100).

### Scope / deferred
- The frame-addressed `LoopfilterTxSizes` / `BlockDecoded` grids keep **absolute**
  plane coords (clamped to `MiColEnd`/`MiRowEnd`) — a deliberately different addressing
  scheme (frame-wide, shared across tiles), untouched by this change.
- The **encode** transform_block path (`av1_coeffs_encode`) is not yet wired, so it
  needs no matching rebase today; when it lands it must use the same helpers.
- A **non-skip multi-tile** end-to-end test still awaits the non-skip encode lane; both
  fixes are unit-tested directly meanwhile. Multi-tile-group frames remain
  `DR_ERR_UNSUPPORTED` (a later bite; roadmap.md).

## [0.7.49] - 2026-07-12

**Multi-tile decode — the first multi-tile frame decodes.** Completing the
0.7.47/0.7.48 foundation (frame-addressed grids + tile-window geometry),
`av1_decode_frame` now loops the tile group's tiles, decoding each into its absolute
MI window (`[MiColStart, MiColEnd)`, from the header's `MiColStarts`/`MiRowStarts`) of
**one shared set of frame-sized grids** (spec 5.11.2); then the in-loop filters run
once over the whole frame. A 2-tile test decodes the same keyframe bytes into two
128px windows of a 256×64 frame → flat-DC everywhere, proving per-tile placement +
tile independence. Multi-tile is track 1 of the 4 remaining AV1-decode capabilities.
A 2-dimension adversarial review (driver-correctness / filter-frame + single-tile
regression) confirmed the driver with **no correctness defects**; its one
coverage-gap finding (the 2-tile test used only no-op filters) was closed by decoding
the 2-tile stream a second time with CDEF enabled (the filter pipeline runs over the
whole frame). **20,545 suite assertions + 1,140 fuzz assertions, all green; `make
lint` green.**

### Added
- **Grid sharing** (`src/av1_residual.cyr`): `av1_tile_share_grids(dst, src)` copies
  the frame-sized MI grid pointers + frame dims so several tiles write into one shared
  frame grid, each in its own MI window.
- **Multi-tile driver** (`src/av1_decode.cyr`, `av1_decode_frame`): loops
  `[tg_start, tg_end]`, deriving each tile's window from `MiColStarts`/`MiRowStarts`;
  tile 0 allocates the grids, the rest share them; each tile is assembled
  (`set_frame_mi` + `set_window`), activated, and decoded into its window. The in-loop
  filters then run over the whole frame (tile 0's window reset to the frame). A frame
  split across multiple tile groups is rejected `DR_ERR_UNSUPPORTED` (a later bite).
- **Test** (`tests/av1_decode.tcyr`): `test_frame_decode_2tile` — a 256×64 frame, two
  128px tile columns, the same all-skip bytes decoded into each window → the whole
  frame is flat-128 (both windows placed with no gap/overlap). (`frame_mk_fh` now sets
  `MiColStarts`/`MiRowStarts`, which the driver reads.)

### Scope / deferred
- Multi-tile decode is exercised for **all-skip** tiles (the encode lane's current
  reach). A **non-skip** multi-tile tile additionally needs the tile-relative
  above/left **coeff-context split** (the strips are tile-local; a windowed tile would
  misindex them). Deferred — documented in `av1_decode_frame` + roadmap.

## [0.7.48] - 2026-07-12

**Multi-tile foundation, step 2: tile-window geometry (per-tile MI origins).**
Building on 0.7.47's frame-addressed grids, `Av1Tile` gains an absolute MI window —
`MiColStart`/`MiRowStart`/`MiColEnd`/`MiRowEnd` (spec 5.11.2) — set via
`av1_tile_set_window`. The `decode_tile` SB loop now runs over the window
(`r = MiRowStart..MiRowEnd`, `c = MiColStart..MiColEnd`), which makes **every
downstream coordinate frame-absolute** (per the map's leverage insight — the
partition/block recursion is untouched); and the tile-bounds checks (`is_inside`, the
`decode_partition`/`_leaf`/`encode_partition` early-outs + `has_rows`/`has_cols` +
edge guards, `block_write_grids`, `bd_clear`, `transform_block`'s extent check) now use
the absolute window end. **Behavior-preserving for single-tile** (`MiColEnd == MiCols`
→ byte-identical; all existing tests pass unchanged). A window-bound adversarial
review **caught a real latent bug** — the `LoopfilterTxSizes` write clamp in
`transform_block` still used the window *extent* (`MI_COLS`) against an *absolute*
plane coord, so a windowed tile would have written no LFTX data → garbage deblock
(invisible to single-tile tests since `MiCols == MiColEnd`); fixed at the source. The
tile-relative context split (above/left/coeff indexing), grid sharing across tiles,
and the multi-tile driver + 2-tile end-to-end test are the next bite. **20,538 suite
assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Changed
- **Tile-window geometry** (`src/av1_residual.cyr`, `src/av1_tile.cyr`,
  `src/av1_partition.cyr`): `Av1Tile` gains `COL_START`/`ROW_START`/`COL_END`/`ROW_END`
  (defaulted to `[0, MiCols) × [0, MiRows)` in `av1_tile_new`); `av1_tile_set_window`
  sets the window and resets `MI_COLS`/`MI_ROWS` to the window extent (for the
  tile-local above/left scratch). The SB loop starts at the origin; `is_inside` and
  every partition/grid/extent bound compares against the absolute window end. The
  crux: with a window, `MI_COLS` becomes the *extent*, so every bound against an
  absolute coord uses `COL_END`/`ROW_END`, never `MI_COLS`.
- **Test** (`tests/av1_residual.tcyr`, +11): `test_tile_window` — `set_window` sets
  the window + resets `MI_COLS` to the extent; `is_inside` respects the window
  (col 32/63 inside `[32,64)`, col 31/64 and row 16 outside — the cross-tile-edge
  availability check); single-tile defaults to the whole frame.

## [0.7.47] - 2026-07-12

**Multi-tile foundation, step 1: frame-addressed MI grids.** The AV1 MI grids
(MiSizes / YModes / UVModes / Skips / InterTxSizes / the 3 LoopfilterTxSizes /
CdefIdx) were tile-sized with a tile-relative stride — but the in-loop filters run
frame-wide across tile boundaries, so multi-tile requires **frame-sized shared grids**
indexed by absolute MI. This bite converts the grid substrate: the grids now allocate
at and stride by the **frame** MI dimensions (`Av1Tile` gains `FMI_COLS`/`FMI_ROWS`,
defaulting to the tile dims), so several tiles can later share one frame-sized grid,
each writing its own MI window. **Behavior-preserving for single-tile** (FMI == MiCols
→ byte-identical; all existing tests pass unchanged). The tile-window origins + SB-loop
+ multi-tile driver are the next bites. Multi-tile is track 1 of the 4 tracked
remaining AV1-decode capabilities. **20,527 suite assertions + 1,140 fuzz assertions,
all green; `make lint` green.**

### Changed
- **Frame-addressed MI grids** (`src/av1_residual.cyr`): `Av1Tile` gains
  `AV1TILE_FMI_COLS` / `AV1TILE_FMI_ROWS` (the frame MI dimensions = grid alloc size
  + row stride), defaulted to the tile dims in `av1_tile_new` and overridable via
  the new `av1_tile_set_frame_mi(tile, fmi_cols, fmi_rows)` (call before
  `av1_tile_grids_new`). `av1_tile_grids_new` allocs `FMI_COLS*FMI_ROWS`; every grid
  accessor (`av1_grid_get/set`, `av1_lftx_get/set`, `av1_cdefidx_get/set`), the CDEF
  read context stride (`av1_tile_set_cdef_ctx`, ctx+40), and the `clear_cdef` stride
  passed from `decode_tile`/`encode_tile` now use the frame stride. All remaining
  `AV1TILE_MI_COLS` uses stay tile-extent (SB-loop bounds, `is_inside`, pixel bounds,
  tile-local scratch sizing) — audited for stride consistency.
- **Test** (`tests/av1_residual.tcyr`, +6): `test_frame_addressed_grids` — with
  `FMI_COLS` overridden above the tile MiCols, two grid cells that would COLLIDE under
  the old tile stride (`[1][2]` and `[0][10]` both → flat 10 at stride 8) stay distinct
  (→ flat 18 and 10 at stride 16), and the CdefIdx grid + CDEF ctx use the frame stride.

## [0.7.46] - 2026-07-12

Enables **10/12-bit (high-bit-depth) decode**. `av1_decode_frame` no longer rejects
a non-8-bit sequence — the whole pixel pipeline already threads `bit_depth`
(dequant's `1<<(7+bit_depth)` clamp + the 8/10/12-bit Qlookup tables, the inverse
transform, reconstruct's `Clip1`, every intra mode, and all three in-loop filters'
`(bit_depth-8)` scaling), so removing the blanket guard was all it took. A 10-bit
keyframe now reconstructs to the correct mid-value (`1<<(BitDepth-1)` = 512), a
12-bit one to 2048. First of the four tracked remaining AV1-decode capabilities
(multi-tile / superres / inter / 10-bit — the user directive is to pursue all;
superres + inter await their coefficient tables). A 3-dimension adversarial audit
**workflow** (intra-pred / residual-transform / filters-and-test) swept the pixel
pipeline for hidden 8-bit assumptions and found **none** — notably, a *major*-flagged
SGR box-filter candidate (raw box-sum `b` vs bit-depth-rounded `d`) was rigorously
**refuted** by the verify pass with a flat-region identity proof: the raw `b` is
correct, and the proposed "fix" would itself have broken 10-bit SGR. **20,521 suite
assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Changed
- **10/12-bit decode enabled** (`src/av1_decode.cyr`): dropped the
  `av1_seq_bitdepth != 8 → DR_ERR_UNSUPPORTED` guard; the reconstruction frame is
  created at the sequence bit depth (`dr_frame_new` validates `BitDepth ∈ {8,10,12}`).
  `use_superres` remains rejected (upscaling unimplemented).
- **Tests** (`tests/av1_decode.tcyr`): `test_frame_decode_10bit` (flat DC 512) +
  `test_frame_decode_12bit` (flat DC 2048) — the skip-DC keyframe tile bytes are
  bit-depth independent, so the same encoded tile reconstructs at the higher depth.
  (`test_frame_decode_highbd_rejected`, which asserted the old rejection, is retired.)
  `test_frame_decode_10bit_cdef` additionally drives the CDEF stage at 10-bit (fresh
  10-bit CdefFrame + direction search + `coeff_shift = bit_depth-8` strengths;
  all-skip → passthrough). Coverage note: the flat tests exercise DC prediction + the
  CDEF path; the directional-intra, residual/transform, and deblock/LR *active-filter*
  math at 10/12-bit are covered by the audit workflow (code-inspected) rather than a
  non-flat high-bit-depth known-answer test — a future hardening (needs a spec model).

## [0.7.45] - 2026-07-12

Teaches `av1_decode_obus` the **combined FRAME OBU (type 6)** — the common real-stream
form that carries the frame header + tile group in a single OBU (spec 5.10
`frame_obu`), previously rejected `DR_ERR_UNSUPPORTED`. The walk now parses the
embedded frame header, splits off the tile group at the **byte-aligned header end**
(`headerBytes = ceil(bits_consumed / 8)`), and decodes it — so both the separate-OBU
form and the combined FRAME OBU decode end-to-end to pixels. A 3-dimension
adversarial review **workflow** (byte-split / error-integration / test-adequacy, each
finding refute-by-default verified) confirmed the split with **no correctness
defects** (it also proved the `hbytes > osize` guard is unreachable — kept as
defensive); its reachable coverage gap (the 0-byte tile-group boundary) was closed
with a test. **20,512 suite assertions + 1,140 fuzz assertions, all green; `make
lint` green.**

### Added
- **FRAME OBU (type 6) handling** (`src/av1_decode.cyr`, `av1_decode_obus`): parse
  the embedded `frame_header_obu`, compute `hbytes = (av1_fh_bits_consumed(fh) + 7)
  >> 3` (the `byte_alignment()` after the header, spec 5.10), bounds-check
  `hbytes > osize` → `DR_ERR_TRUNCATED`, then decode the tile group at
  `buf + off + hbytes` (size `osize - hbytes`) via `av1_decode_frame`. A
  `FRAME` OBU before any `SEQUENCE_HEADER`, or a malformed embedded header, is
  rejected with the precise error (no wrong decode).
- **Tests** (`tests/av1_decode.tcyr`, +8, net): `test_obus_frame_obu` — build a real
  FRAME OBU (`frame-header bytes ++ tile-group bytes`) and decode it end-to-end to
  flat-DC pixels (proving the byte-split lands exactly at the tile start; an
  off-by-one would desync); a no-sequence-header FRAME OBU and a malformed embedded
  header (both surfacing the precise error); and a FRAME OBU whose payload is exactly
  the frame header (0-byte tile group → clean error, no crash). (The old
  `test_obus_frame_obu_rejected`, which asserted `DR_ERR_UNSUPPORTED`, is retired.)
  A known coverage limitation: the happy-path fh is 35 bits, which cannot distinguish
  `ceil` from `floor+1` in the split (both give 5) — constructing an exact-multiple-
  of-8-bit header without changing the decode is impractical, so the ceil intent is
  documented inline instead.

## [0.7.44] - 2026-07-12

Adds the **OBU-stream walk** `av1_decode_obus` to `src/av1_decode.cyr` — the
outermost decode layer that **takes raw AV1 OBU bytes to pixels**. It walks an OBU
stream (`av1_obu_next`), dispatching by type — `SEQUENCE_HEADER` → `av1_seq_parse`,
`FRAME_HEADER` → `av1_frame_parse_uncompressed_header`, `TILE_GROUP` →
`av1_decode_frame` — threading the active sequence + frame header through and
skipping temporal delimiters / metadata / padding. **A complete keyframe bitstream
(TD + SEQUENCE_HEADER + FRAME_HEADER + TILE_GROUP OBUs) now decodes end-to-end to
pixels** — the raw-bitstream-to-pixels loop is closed. A 3-dimension adversarial
review **workflow** (dispatch-state / error-safety / spec-and-test, each finding
refute-by-default verified) confirmed the walk with **no correctness defects**; its
four test-coverage findings were all closed with new tests. **20,504 suite
assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added
- **OBU-stream walk** (`src/av1_decode.cyr`): `av1_decode_obus(buf, sz, out_err)` —
  iterate the OBUs and return the first coded frame decoded + filtered to pixels.
  Dispatch is type-routed with the sequence/frame-header state threaded across
  OBUs (a `FRAME_HEADER` before any `SEQUENCE_HEADER`, or a `TILE_GROUP` before
  either, is rejected `DR_ERR_BAD_HEADER`, not a null deref); `av1_obu_next`'s
  tri-state return (`DR_OK` / `AV1_OBU_END` / sticky error) is handled so a parse
  fault is never mistaken for a clean "no frame".
  - **Scope**: separate-OBU keyframe streams, single-tile 8-bit
    (`av1_decode_frame`'s scope). The combined **FRAME OBU** (type 6:
    frame_header + tile_group in one, needing the fh/tile-group byte split) is
    rejected `DR_ERR_UNSUPPORTED` (a later bite); a stream with no tile group
    returns `DR_ERR_BAD_HEADER`.
- **Tests** (`tests/av1_decode.tcyr`, +34): the **end-to-end milestone** — build a
  real `TD + SEQUENCE_HEADER + FRAME_HEADER + TILE_GROUP` OBU stream (custom mono
  128×64 seq + reduced-key frame header hand-built to match an encoded keyframe
  tile) and decode it through `av1_decode_obus` to flat-DC (128) pixels; a
  header-construction sanity check (the hand-built seq/fh parse to the exact
  expected fields); dispatch/error paths (bad args, TD-only, FRAME-OBU rejection,
  tile-group-without-headers); and the review's coverage gaps — a forbidden-bit OBU
  (sticky `DR_ERR_FORBIDDEN_BIT` propagated, not masked), a malformed
  SEQUENCE_HEADER payload (parse error surfaced), and metadata + padding OBUs
  interspersed through the stream (skipped, and the decode stays correct despite the
  shifted byte offsets — a strong witness for the per-OBU slicing).

## [0.7.43] - 2026-07-12

Adds the **frame-level decode driver** `av1_decode_frame` to `src/av1_decode.cyr`
— the integration that decodes a **whole keyframe from parsed headers to filtered
pixels**, tying together every stage built across 0.7.23-0.7.42 (tile group 5.11.1
→ tile assembly + decode_tile 5.11.2 → in-loop filter pipeline 7.4). Given an
already-parsed sequence + frame header and the tile-group payload, it creates the
reconstruction frame, parses the tile group, assembles + activates + decodes the
tile (all params header-driven), and runs the deblock → CDEF → LR pipeline —
returning the final frame. **This is the first end-to-end headers-to-pixels decode.**
Scoped to single-tile 8-bit keyframes; multi-tile, superres, and non-8-bit are
rejected cleanly (`DR_ERR_UNSUPPORTED`) rather than mis-decoded. A 3-dimension
adversarial review **workflow** (field-mapping / error-geometry / scope-integration,
each finding refute-by-default verified) **confirmed two real gaps** (both fixed +
tested): a 10/12-bit sequence was reconstructed at 8-bit (silent mis-decode), and the
frame-alloc failure path masked `dr_frame_new`'s precise error code (a dimension bomb
reported as `OOM` instead of `OVERSIZE`). **20,470 suite assertions + 1,140 fuzz
assertions, all green; `make lint` green.**

### Added
- **Frame-level decode driver** (`src/av1_decode.cyr`): `av1_decode_frame(seq, fh,
  buf, sz, out_err)` — decode one single-tile intra frame from its parsed headers +
  the tile-group payload to the final in-loop-filtered frame. Header-driven tile
  assembly: `mi_cols`/`mi_rows`/`base_q`/`reduced_tx`/`tx_mode` ← fh,
  `enable_intra_edge_filter`/`enable_filter_intra`/`num_planes`/subsampling ← seq,
  `disable_cdf` ← `disable_cdf_update`; then `av1_activate_intra_filters` (CDEF ctx
  + LR params) and `av1_apply_loop_filters`. Every fallible step's error is
  propagated via `*out_err` (returns 0 on failure).
  - **Scope guards** (never a wrong decode): `NumTiles != 1`, `use_superres`, and
    non-8-bit `BitDepth` all return `DR_ERR_UNSUPPORTED` — multi-tile needs per-tile
    MI origins; superres upscaling (7.16) is not implemented (a superres frame would
    emit a non-upscaled, wrong-size frame); the decode path (intra pred / inverse
    transform / recon) is 8-bit only (a 10/12-bit sequence would reconstruct at the
    wrong depth — this one caught by the adversarial review's `error-geometry` pass).
### Fixed
- **Frame-alloc error path masked the precise cause** (review finding): on
  `dr_frame_new` failure `av1_decode_frame` overwrote `*out_err` with `DR_ERR_OOM`,
  hiding the `DR_ERR_OVERSIZE` (dimension bomb) / `DR_ERR_BOUNDS` codes `dr_frame_new`
  had already written. Now a bare `return 0` preserves the precise code so a hostile
  oversize is distinguishable from a transient resource failure.

### Added (tests)
- **Tests** (`tests/av1_decode.tcyr`, +19): encode a keyframe tile → decode it
  through `av1_decode_frame` from hand-built matching headers → verify the frame
  dims + flat-DC (128) pixels (headers → pixels); a CDEF-enabled variant (drives
  the seq/fh → activate → filter path); multi-tile / `use_superres` / non-8-bit /
  dimension-bomb (`DR_ERR_OVERSIZE`, not masked) rejection; and a truncated-payload
  case (the driver surfaces the symbol decoder's sticky error, proving it genuinely
  runs the decode).

## [0.7.42] - 2026-07-12

Adds **tile-group OBU parsing** (`av1_tile_group_parse`, spec 5.11.1) to
`src/av1_decode.cyr` — the frame-driver prerequisite that extracts each tile's
byte range from a tile-group payload so the driver can hand `(buf + offset, size)`
to `decode_intra_tile`. Parses the group header
(`tile_start_and_end_present_flag` + `tg_start`/`tg_end`), then per-tile: non-last
tiles carry a `tile_size_minus_1 = le(TileSizeBytes)` prefix, the last takes the
remaining bytes. Every size field and tile extent is bounds-checked against the
payload — a lying or truncated size is rejected with a sticky error, never an OOB
read. A 3-dimension adversarial review **workflow** (spec-conformance /
input-safety / offset-arithmetic, each finding refute-by-default verified) cleared
it. **20,451 suite assertions + 1,140 fuzz assertions, all green; `make lint`
green.**

### Added
- **Tile-group OBU parser** (`src/av1_decode.cyr`):
  - `av1_read_le(buf, n)` — spec 4.10.4 `le(n)` little-endian byte read (used
    byte-aligned for the `TileSizeBytes` size fields).
  - `Av1TileGroup` (`av1_tile_group_new` + accessors `av1_tg_start` / `_end` /
    `_num_tiles` / `_count` / `_tile_offset` / `_tile_size` / `_tile_row` /
    `_tile_col`) — holds the group's `[tg_start, tg_end]` range and, per whole-frame
    `TileNum`, the tile data's byte offset + size within the payload (absent tiles
    keep offset `-1`).
  - `av1_tile_group_parse(tg, buf, sz, fh, out_err)` — the 5.11.1 parse: header
    (present flag gated on `NumTiles > 1`, `tg_start`/`tg_end` via
    `f(TileColsLog2 + TileRowsLog2)`), `byte_alignment`, then the per-tile size walk.
    Trust-no-input: `NumTiles` capped at `MAX_TILE_COLS*ROWS`, `TileSizeBytes` to
    1..4, `tg_start`/`tg_end` validated against `NumTiles` **before** any array
    index, and every extent checked against `sz`
    (`DR_ERR_TRUNCATED`/`DR_ERR_BAD_HEADER`/`DR_ERR_BOUNDS`).
- **Tests** (`tests/av1_decode.tcyr`, +60): `le(n)` known-answers; single-tile (no
  header bits, whole payload is tile 0); 4-tile no-present-flag (per-tile
  offset/size + row/col mapping, data-byte spot-check); present-flag sub-range
  (tiles outside `[tg_start, tg_end]` stay `-1`); `TileSizeBytes = 2` size field
  through the parser; single-tile group at a nonzero index (`tg_start == tg_end`,
  last-tile branch); adversarial (lying size, truncated size field, inverted
  `tg_end < tg_start`, undersized capacity).

## [0.7.41] - 2026-07-12

Grows `src/av1_decode.cyr` toward the frame-level driver with the **frame-header
filter activation** step — the piece that turns the CDEF/LR decode-time reads
(wired-but-inert since 0.7.32/0.7.39) **live for a real bitstream**.
`av1_lr_params_from_fh` builds an `Av1LrParams` straight from the parsed frame
header (per-plane `FrameRestorationType`/`LoopRestorationSize` + the `read_lr`
frame flags); `av1_activate_intra_filters` attaches the CDEF read context (when the
sequence enables CDEF) + the LR params to a decode tile. An end-to-end test now
decodes a keyframe tile whose LR params were **derived from a header** (the
production path), reading back the exact Wiener coeffs the encoder wrote — the
activation-gap closure. A 3-dimension adversarial review **workflow**
(spec-conformance / error-memory / activation-correctness, each finding
independently refute-by-default verified) cleared the change. **20,391 suite
assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added
- **Frame-header filter activation** (`src/av1_decode.cyr`):
  - `av1_lr_params_from_fh(fh, seq, uw, fh_h, np, out_err)` — build the
    `Av1LrParams` for a frame from its header (spec 5.9.20 `lr_params` + 7.17):
    returns 0 when `UsesLr == 0` (frame uses no LR, not an error) or on OOM;
    otherwise a fresh params with each non-`NONE` plane's restoration type + unit
    size and the `allow_intrabc`/`use_superres`/`SuperresDenom` flags `read_lr`
    consumes, subsampling from the sequence.
  - `av1_activate_intra_filters(tile, seq, fh, lr_params)` — attach the CDEF read
    context (5.11.56 `read_cdef`, only when `av1_seq_enable_cdef`; carries
    `cdef_bits` + the `coded_lossless`/`allow_intrabc` gates) and the LR params
    (5.11.57 `read_lr`; 0 leaves `read_lr` inert). After this, `decode_intra_tile`
    populates `CdefIdx` + the LR unit grids that `av1_apply_loop_filters` consumes.
    Returns the `set_cdef_ctx` `DrErr` (may OOM / bounds-fault on a null grid).
- **Tests**: `tests/av1_decode.tcyr` (+ unit: `from_fh` maps header → params incl.
  the no-LR → null / not-an-error path, `activate` sets the ctx only when CDEF is
  enabled + always attaches LR); `tests/av1_tile.tcyr` `test_lr_activation_from_fh`
  (end-to-end: decode a keyframe tile with **header-derived** LR params, read back
  the encoder's Wiener coeffs 15/20 per SB — proves the header → params →
  `decode_tile` chain).

## [0.7.40] - 2026-07-11

Adds the AV1 **in-loop filter pipeline** (`src/av1_decode.cyr`, a new module — the
seed of the frame-level decode driver): `av1_apply_loop_filters` chains
deblocking (7.14) -> CDEF (7.15) -> loop restoration (7.17) in spec-7.4 order over a
reconstructed tile frame, managing the `CurrFrame`/`CdefFrame`/`LrFrame` buffers and
returning the final filtered frame. **This is the first time all three in-loop
filters run chained together.** A 3-dimension adversarial review **workflow**
(spec-order / frame-management / memory-error, each finding independently verified)
**found + confirmed a real conformance bug** — a **latent `av1_deblock` defect since
0.7.28** the pipeline exposed — now fixed. **20,367 suite assertions + 1,140 fuzz
assertions, all green; `make lint` green.**

### Added
- **In-loop filter pipeline** (`src/av1_decode.cyr`): `av1_apply_loop_filters(tile,
  fh, seq, lr_params, out_err)` — deblock in place (7.14.1), then CDEF (gated on
  `av1_seq_enable_cdef`, into a fresh `CdefFrame` via `av1_cdef_frame_new`), then LR
  (gated on `av1_fh_uses_lr` && `lr_params`, into a fresh `LrFrame`), returning the
  final frame with OOM + CDEF coverage-guard (`DR_ERR_BOUNDS`) error propagation.
- **Tests** (`tests/av1_decode.tcyr`, +12): no-filter passthrough (result == input
  frame), CDEF (new frame, spike deringed 140 -> 138), CDEF+LR chaining (LR carries
  138 through), deblock-in-place (edge -> 125) — each matching the standalone
  filters' known answers.

### Fixed
- **`av1_deblock` missing the 7.14.1 frame-level gate (review finding, latent since
  0.7.28):** `av1_deblock` forced `run=1` for luma and relied on the caller to gate
  on `loop_filter_level`. With **both base luma levels 0 but `loop_filter_delta_enabled`
  set** (a legal header; `ref_deltas[INTRA]` defaults to +1), the per-edge strength
  became +1 and it filtered where spec 7.14.1 forbids ALL filtering — corrupting
  pixels that then feed CDEF/LR. Fixed at the source: `av1_deblock` now self-gates
  (`if loop_filter_level[0]==0 && [1]==0: return`). Regression test added
  (`test_deblock_level0_delta`). Not reachable before (av1_deblock had no production
  caller); the pipeline is the first.

### Notes
- `drishti_version()` -> 740. Next: grow `av1_decode.cyr` into the full frame driver
  — OBU walk -> seq/fh -> tile assembly (setting the CDEF context + LR params from
  the frame header, activating the decode-time reads) -> `decode_intra_tile` -> this
  pipeline — which activates the whole in-loop filter layer for real streams.

## [0.7.39] - 2026-07-11

Wires **`read_lr` into `decode_tile`** (spec 5.11.2) — the loop-restoration unit
params are now read from the bitstream per superblock during tile decode, and
mirrored on encode. This completes the loop-restoration decode-tile integration:
`decode_tile` resets the `RefLrWiener`/`RefSgrXqd` predictor per tile, then per SB
(after `clear_cdef` + `clear_block_decoded`, before `decode_partition`) calls
`read_lr`. A 1-agent adversarial review verified all 6 points — the module reorder
legality, the spec order, encode/decode parity, backward-compat, the struct
offsets, and activation honesty — with **no functional bugs**. **Unlike the CDEF
wiring, this is activated + round-trip-tested end-to-end through `decode_tile`.**
**20,353 suite assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added
- **`read_lr` in `decode_tile` / `encode_tile`** (`src/av1_tile.cyr`): guarded by
  the new `AV1TILE_LRPARAMS` tile field (`av1_tile_set_lr_params`; 0 = off, so
  non-LR streams are byte-identical), `av1_lr_ref_reset` runs per tile and
  `av1_read_lr`/`av1_write_lr` per SB. `Av1LrParams` gains the read_lr frame flags
  (`allow_intrabc` / `use_superres` / `SuperresDenom`) via
  `av1_lr_params_set_frame_flags`.
- **Module reorder**: `src/av1_lr.cyr` moved before `src/av1_tile.cyr` in the
  include chain (it is self-contained — no `av1_tile`/`av1_deblock`/`av1_cdef`
  deps) so `decode_tile` can call the read_lr functions.
- **Tests** (`tests/av1_tile.tcyr`, +6): a full keyframe `encode_tile` ->
  `decode_tile` round-trip with 2 Wiener restoration units attached — **`read_lr`
  fires through `decode_tile`**, populating SB0 -> unit(0,0) and SB1 -> unit(0,1)
  from the interleaved bitstream, with the partition tree still round-tripping.

### Notes
- `drishti_version()` -> 739. **Loop-restoration is now complete through the
  decode-tile layer** (pixel processes + bitstream parsing + decode_tile wiring),
  and — unlike CDEF, which was verified only at the mode-info level — is exercised
  end-to-end via a tile round-trip. The remaining gap (shared with CDEF): no
  production frame-level driver attaches the LR params / CDEF context yet, so both
  are inert for real streams until that driver. That frame-level driver
  (OBU -> seq/fh -> tile assembly -> decode -> deblock -> CDEF -> LR), which
  activates everything, is next. Also fixed a stale `av1_tile.cyr` header comment
  that under-claimed loop-restoration as "deferred".

## [0.7.38] - 2026-07-11

Adds the AV1 **`read_lr`** per-superblock geometry (spec 5.11.57, `src/av1_lr.cyr`)
— for a superblock at MI (r, c) of size bSize, it computes the restoration-unit
range the superblock overlaps (`unitRowStart/End`, `unitColStart/End`, with the
`use_superres` `SuperresDenom`/`SUPERRES_NUM` horizontal scaling) per plane and
dispatches `read_lr_unit`. This completes the `read_lr` bitstream-parsing logic;
only the `decode_tile` wiring remains. A 1-agent adversarial review verified **all
8 geometry checks** against the spec — the division grouping, the superres branch,
the half-open loop bounds, the `Min` clamps (no OOB), and read/write parity — with
**no bugs**. **20,347 suite assertions + 1,140 fuzz assertions, all green; `make
lint` green.**

### Added
- **`av1_read_lr` / `av1_write_lr`** (`src/av1_lr.cyr`): the §5.11.57 per-SB loop
  — `allow_intrabc` early-return; per plane with `FrameRestorationType != NONE`,
  `unitRowStart = (r*(MI_SIZE>>subY) + unitSize-1)/unitSize`,
  `unitRowEnd = Min(unitRows, ((r+h)*(MI_SIZE>>subY) + unitSize-1)/unitSize)`, the
  `numerator`/`denominator` (superres-scaled) column range, then the half-open
  `unitRow`x`unitCol` double loop dispatching `read_lr_unit` / `write_lr_unit`.
- **Tests** (`tests/av1_lr.tcyr`, +5 -> 80): two 64x64 superblocks reading one unit
  each (SB(0,0) -> unit(0,0), SB(0,16) -> unit(0,1)), a 128x128 superblock spanning
  **both** units (the col loop runs twice), and the `allow_intrabc` early-return —
  all round-tripped through `write_lr` -> `read_lr`.

### Notes
- `drishti_version()` -> 738. Loop-restoration bitstream parsing is complete
  (`read_lr` -> `read_lr_unit` -> the subexp/CDF reads). The last LR integration
  piece is wiring `read_lr` + the per-tile `av1_lr_ref_reset` into `decode_tile`
  (alongside the existing `clear_cdef`), plus attaching the `Av1LrParams` to the
  tile — the same wiring pattern CDEF used. Then the frame-level deblock -> CDEF ->
  LR driver, then inter prediction.

## [0.7.37] - 2026-07-11

Adds AV1 **`read_lr_unit`** (spec 5.11.57) — the per-restoration-unit bitstream
read of the loop-restoration type + Wiener coefficients / SGR set+xqd, into
`Av1LrParams`. Extends the non-coeff CDF blob with the 3 restoration-type CDFs
(`use_wiener` / `use_sgrproj` / `restoration_type`), and adds the `Wiener_Taps` /
`Sgrproj_Xqd` tables + the `RefLrWiener` / `RefSgrXqd` subexp predictor state. A
1-agent adversarial review verified **all 6 checkpoints** against the spec — the
CDF placement/copy, the frame-type-gated type read, the chroma `firstCoeff`/
`tap[0]=0` (and its Ref-skip), and the `radius==0` computed-xqd clip with the
encoder Ref-sync — with **no bugs**. **20,342 suite assertions + 1,140 fuzz
assertions, all green; `make lint` green.**

### Added
- **LR restoration-type CDFs** (`src/av1_noncoeffcdf.cyr`): `use_wiener`
  (`{11570,32768,0}`), `use_sgrproj` (`{16855,32768,0}`), `restoration_type`
  (`{9413,22581,32768,0}`) appended to the non-coeff blob (1622 -> 1634 entries)
  + `av1_ncdf_use_wiener` / `_use_sgrproj` / `_restoration_type` accessors.
- **`av1_read_lr_unit` / `av1_write_lr_unit`** (`src/av1_lr.cyr`): read/encode the
  restoration type via the frame-type-gated CDF (`RESTORE_WIENER` -> `use_wiener`,
  `RESTORE_SGRPROJ` -> `use_sgrproj`, `RESTORE_SWITCHABLE` -> the 3-way
  `restoration_type`), then the Wiener taps (per pass, `firstCoeff = plane?1:0`,
  `decode_signed_subexp_with_ref_bool` with the tap Min/Max/K + the `RefLrWiener`
  predictor) or the SGR `lr_sgr_set` = `L(4)` + the 2 xqd weights (subexp, or the
  `radius==0` / `i==1` `Clip3((1<<7)-RefSgrXqd[0])` computed case). Plus the
  `Wiener_Taps`/`Sgrproj_Xqd` tables, the `RefLrWiener`/`RefSgrXqd` state on
  `Av1LrParams`, and `av1_lr_ref_reset` (per-tile reset to the Mid tables).
- **Tests** (`tests/av1_lr.tcyr`, +18 -> 75): the CDF defaults, and full unit
  round-trips — Wiener (both passes, all taps), SGR set+xqd, the `radius==0`
  computed-xqd path (set 14 -> xqd1 = 95), and `SWITCHABLE` -> `NONE`.

### Notes
- `drishti_version()` -> 737. Next: the `read_lr` per-superblock geometry (the
  unit-range loop, with superres) + the `decode_tile` wiring + `av1_lr_ref_reset`,
  which completes loop-restoration bitstream parsing. A newer `cyrlint` (installed
  `cycc` drift) now flags "later bite" as a deferral keyword; a pre-existing 0.7.35
  comment was reworded to clear it.

## [0.7.36] - 2026-07-11

Adds the AV1 **symbol-coder subexponential primitives** (`src/av1_symbol.cyr`) —
the entropy substrate `read_lr` needs to read loop-restoration unit params. These
are the arithmetic-coded ("_bool") counterparts of the frame-header f/ns subexp
coder: `NS(n)` over the symbol coder, `decode_subexp_bool(numSyms, k)`, and the
unsigned/signed with-reference variants, each with a matching encoder + the forward
`av1_recenter` (the exact inverse of the existing `av1_inverse_recenter`). A 1-agent
adversarial review brute-forced **bit-pattern equality** (not just round-trip)
against the spec and cross-checked the decode side against the production
frame-header `av1_decode_subexp` — **all match, no conformance bugs**. **20,324
suite assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added
- **Subexp-bool primitives** (`src/av1_symbol.cyr`): `av1_sym_read_ns` /
  `av1_sym_encode_ns` (NS(n) via the arithmetic coder's literal reads, matching
  `dr_ns_read`/`dr_ns_write`); `av1_decode_subexp_bool` / `av1_encode_subexp_bool`
  (subexponential value in `[0, numSyms)` with parameter `k`); the
  `unsigned`/`signed_subexp_with_ref_bool` decode+encode pairs; and `av1_recenter`
  (`src/av1_frame.cyr`, the forward inverse of `av1_inverse_recenter`).
- **Tests** (`tests/av1_symbol.tcyr`, +82): full-range round-trips for `NS`
  (n = 1/5/16), `subexp_bool` (all values, k = 1/2/3), and
  `signed_subexp_with_ref_bool` across the real Wiener-tap (`[-5,10]` …) and
  SGR-xqd (`[-32,95]`) ranges with negative references — cross-checked against a
  Python model — plus the encoder-bounds guards below.

### Fixed / hardened
- **Encoder range validation (review note):** `av1_sym_encode_ns` and
  `av1_encode_subexp_bool` now reject out-of-range `value` with `DR_ERR_BOUNDS`,
  matching the sibling `dr_ns_write` (the decoders were already spec-exact; this
  closes an encoder-side defensive asymmetry the review flagged). Regression tested.

### Notes
- `drishti_version()` -> 736. `read_lr` is split (it is bigger than `read_cdef`):
  these entropy primitives this bite; next the restoration-type CDFs + `read_lr_unit`
  (the per-unit type + Wiener-coeff / SGR-set-xqd reads), then the `read_lr`
  per-superblock geometry + `decode_tile` wiring.

## [0.7.35] - 2026-07-11

Completes the AV1 **loop-restoration driver** (spec 7.17.1 process + 7.17.2
loop_restore_block, `src/av1_lr.cyr`): the stripe-based loop that copies
`UpscaledCdefFrame` -> `LrFrame`, then per 4x4 block dispatches the Wiener or SGR
kernel by restoration-unit type. **This closes the in-loop filter layer's pixel
processes** — all three filters (deblocking, CDEF, loop restoration) now have both
kernels and drivers. A 1-agent adversarial review verified all 7 driver geometry
points (count_units, the copy/UsesLr gate, the **negative-`StripeStartY`
arithmetic shift**, the `unitRow`(+8)/`unitCol` index asymmetry, block extent, the
pass->vfilter/hfilter dispatch mapping, and grid memory) with **no geometry/dispatch
bugs**, and found one low-severity ordering bug (**fixed**, see below). **20,242
suite assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added
- **AV1 loop-restoration driver** (`src/av1_lr.cyr`): `av1_lr_process` (7.17.1 —
  `LrFrame = copy(UpscaledCdefFrame)`; return on `UsesLr == 0`; else per 4x4 block
  per plane with `FrameRestorationType != RESTORE_NONE`, invoke loop_restore_block);
  `av1_lr_restore_block` (7.17.2 — `stripeNum = (lumaY+8)/64`, `StripeStartY =
  (stripeNum*64 - 8) >>> subY` (arithmetic: negative for stripe 0), the unit-index
  `Min` clamps, the block extent `x/y/w/h`, then the Wiener (vfilter=coeff[0],
  hfilter=coeff[1]) or SGR (set + xqd) dispatch); `av1_lr_count_units`; and the
  `Av1LrParams` structure + accessors holding the per-restoration-unit `LrType` /
  `LrWiener` / `LrSgrSet` / `LrSgrXqd` grids.
- **Tests** (`tests/av1_lr.tcyr`, +13 -> 57): `count_units`, and the full process
  on an impulse frame where the output **discriminates the dispatched filter**
  (WIENER -> 169, SGRPROJ -> 199, RESTORE_NONE -> 200 copy, `UsesLr == 0` -> copy)
  plus the flat DC-passthrough — all cross-checked against a Python model of
  7.17.1/2.

### Fixed
- **`av1_lr_params_set_plane` state-before-validation (review finding):** it wrote
  `FrameRestorationType[plane]` (the dispatch gate) before validating the grid
  allocations, so on OOM it returned `DR_ERR_OOM` but left the plane dispatchable
  with null grids -> a caller ignoring the error would near-null OOB-read. Reordered
  to allocate + validate first and write `RTYPE` last, so on OOM the plane stays
  `RESTORE_NONE` and is never dispatched (never-crash contract).

### Notes
- `drishti_version()` -> 735. The in-loop filter pixel processes are complete;
  remaining LR integration is `read_lr` (5.11.57) to populate `Av1LrParams` from
  the bitstream. Then the frame-level driver that runs deblock -> CDEF -> LR
  end-to-end (which also activates the wired-but-inert CDEF `set_cdef_ctx`), then
  inter prediction.

## [0.7.34] - 2026-07-11

Adds the AV1 loop-restoration **self-guided / SGR** filter kernels (spec 7.17.2 +
7.17.3), the second loop-restoration filter path (`src/av1_lr.cyr`): the
`Sgr_Params` table (16 sets), the **box filter** (7.17.3 — the A/B box statistics
with the integer reciprocal/mtable divisions, then the 3x3 two-pass weighted
output), and the **self-guided projection** (7.17.2 — two box-filter passes
combined by the projection weights into `LrFrame`). All cross-checked against an
independent Python model of 7.17.2/7.17.3. A 1-agent adversarial review of the
box filter — AV1 LR's most numerically intricate kernel — confirmed **all match,
no bugs**, specifically clearing the four trap sites: the `z == 255` a2 boundary,
the raw-`b` (not rounded `d`) usage in `b2`, the negative-`i+dy` parity, and every
shift/round amount. **20,229 suite assertions + 1,140 fuzz assertions, all green;
`make lint` green.**

### Added
- **AV1 loop-restoration SGR kernels** (`src/av1_lr.cyr`): `av1_lr_sgr_params`
  (the 16-set `Sgr_Params` table), `av1_lr_box_filter` (7.17.3 — builds `A`/`B`
  over a 1-sample boundary: `n=(2r+1)^2`, the `s`/`oneOverN` division constants,
  `a2` via the `z`-indexed reciprocal with the 256/1/formula three-way branch, then
  the pass-dependent 3x3 weighted output into `F`; returns 0 without writing when
  the pass radius `r == 0`); `av1_lr_self_guided` (7.17.2 — pass 0 -> `flt0`,
  pass 1 -> `flt1`, then `Round2(w1*u + w0*{flt0|u} + w2*{flt1|u}, RST_BITS+PRJ_BITS)`
  -> `Clip1`, with `w2 = (1<<PRJ_BITS) - w0 - w1`). SGRPROJ constants inline
  (MTABLE 20 / SGR 8 / RECIP 12 / RST 4 / PRJ 7).
- **Tests** (`tests/av1_lr.tcyr`, +21 -> 44): the `Sgr_Params` values, the box
  filter on a flat block (set-0 pass-0 -> 1602, pass-1 -> 1600) + the `r == 0` skip
  path, and the self-guided **DC-preservation** passthrough / vertical ramp /
  impulse (200 -> 199) / `r0 == 0` set (uses the source) — all matching the model.

### Notes
- `drishti_version()` -> 734. Loop restoration now has both filter kernels
  (Wiener 0.7.33 + SGR 0.7.34); next is the stripe-loop driver (7.17.1/2) + the
  `read_lr` (5.11.57) unit-param read + `LrFrame`. **Review robustness note
  (systemic, not an SGR bug):** the box-filter scratch `alloc`s are unchecked
  before use — the codebase-wide bump-allocator pattern (bounded by the
  restoration-unit size, not a dimension-bomb vector), tracked with the audit-arc
  arena-strategy item, not silently patched here.

## [0.7.33] - 2026-07-11

Starts the AV1 **loop restoration** filter (spec 7.17, the third and last in-loop
filter, after deblocking + CDEF) with the **Wiener** path kernels (`src/av1_lr.cyr`,
new module): the symmetric 3->7-tap coefficient expansion (7.17.6), the
stripe-aware source fetch (7.17.7), and the separable 7-tap Wiener filter (7.17.5).
All cross-checked against an independent Python model of 7.17.5. A 1-agent
adversarial review (coeff expansion / rounding / get_source_sample / the filter
convolution + memory) confirmed **all match, no bugs** — including the offset/limit
bit-grouping, the source-coord offsets, and the horizontal/vertical + curr/cdef
assignments. **20,208 suite assertions + 1,140 fuzz assertions, all green; `make
lint` green.**

### Added
- **AV1 loop-restoration Wiener kernels** (`src/av1_lr.cyr`): `av1_lr_wiener_coeff`
  (7.17.6 — expands the 3 coded taps to the 7-tap symmetric, unit-DC-gain filter;
  chroma's `coeff[0] == 0` degenerates to 5-tap); `av1_lr_get_source_sample`
  (7.17.7 — clamps to the plane extent and routes by the stripe boundary: within
  the stripe from `UpscaledCdefFrame`, outside from `UpscaledCurrFrame`, with the
  3rd-line-above/below crop); `av1_lr_wiener_filter` (7.17.5 — two 1-D 7-tap
  convolutions, horizontal into an `intermediate[(h+6) x w]` array then vertical
  into `LrFrame`, with per-bit-depth rounding `InterRound0/1` from 7.11.3.2,
  isCompound = 0).
- **Tests** (`tests/av1_lr.tcyr`, 23 assertions): the coefficient expansion (luma
  7-tap + chroma 5-tap, sum = 128), the source fetch (plane-extent clamp + stripe
  routing + 3rd-line crop), and the filter — the **unit-DC-gain passthrough** (a
  flat block is unchanged, the strongest check), a vertical ramp (also passes
  through), and an impulse spread — all matching the Python model.

### Notes
- `drishti_version()` -> 733. Loop restoration is split like CDEF was: Wiener
  kernels this bite, the self-guided / SGR box filter (7.17.3) next, then the
  stripe-loop driver (7.17.1/2) + `read_lr` wiring + `LrFrame`. Two review caveats
  are driver contracts (the caller must pass in-plane stripe bounds and keep
  `UpscaledCurrFrame`/`UpscaledCdefFrame` at the same bit depth), not kernel bugs.

## [0.7.32] - 2026-07-11

Wires the CDEF-index syntax into the decode/encode path: `read_cdef` is spliced
into `intra_frame_mode_info` (after `read_skip`, spec 5.11.16 order), `write_cdef`
mirrors it, and `clear_cdef` runs per superblock in the `decode_tile`/`encode_tile`
loops. A tile carries a CDEF read context (`av1_tile_set_cdef_ctx`) bundling the
frame-header flags + the `CdefIdx` grid; the splice is guarded by `cdef_ctx != 0`
so existing non-CDEF streams stay **byte-identical** (every prior test unchanged).
A 1-agent adversarial review verified all 6 wiring points (ctx offset agreement,
splice placement, 18-arg threading, `clear_cdef` placement, backward-compat,
spec-order) with **no wiring bugs**. **Scope honesty: the mechanism is wired and
round-trip tested, but no production frame-level driver calls `set_cdef_ctx` yet**
— so in the current build the splice is inert for real streams (see Notes). **20,185
suite assertions + 1,140 fuzz assertions, all green; `make lint` green.**

### Added
- **CDEF-index decode/encode wiring**: `read_cdef` / `write_cdef` spliced into
  `av1_intra_frame_mode_info_decode` / `_encode` (`av1_modeinfo.cyr`) after skip,
  guarded by the tile's CDEF context; `clear_cdef` in the `decode_tile` /
  `encode_tile` superblock loops (`av1_tile.cyr`, `use_128 = 0` for 64x64 SBs).
- **Tile CDEF read context** (`av1_residual.cyr`): `AV1TILE_CDEF_CTX` + the
  `av1_tile_set_cdef_ctx(enable_cdef, cdef_bits, coded_lossless, allow_intrabc,
  plan)` setter (7-i64 bundle: flags + `CdefIdx` grid ptr + stride + encode plan).
  Fails `DR_ERR_BOUNDS` if called before `av1_tile_grids_new` (would capture a
  null grid — enforces the ordering the review flagged).
- **Tests** (+15): a cdef-enabled mode-info round-trip proving `cdef_idx` reads at
  the correct bit position **and** `y_mode` stays aligned (a misplaced/absent
  splice would misalign it), a skip-gated variant (no cdef bits, grid stays -1),
  and the `set_cdef_ctx` grid-guard + layout. All 9 pre-existing
  `intra_frame_mode_info` call sites updated for the 3 new trailing args.

### Notes
- `drishti_version()` -> 732. **Activation gap (tracked, honest):** `set_cdef_ctx`
  has no production caller yet, so `AV1TILE_CDEF_CTX == 0` on every current path
  and the splice is inert for real bitstreams — the wiring activates when the
  frame-level decode driver (which parses the frame header and assembles the tile)
  calls `set_cdef_ctx`, a later bite (roadmap.md). A full tile-level CDEF round-trip
  is additionally blocked by the deferred non-skip encode lane (cdef only reads on
  non-skip blocks), so the wiring is validated at the mode-info level for now. Next:
  the frame-level CDEF activation, then loop restoration (7.17).

## [0.7.31] - 2026-07-11

Adds the AV1 **CDEF-index syntax** primitives — `read_cdef` (spec 5.11.56) +
`clear_cdef` + the paired `write_cdef` — the per-64x64 `cdef_idx` bitstream read
that feeds the 0.7.30 CDEF driver's `CdefIdx` grid. Standalone and round-trip
tested this bite; the decode-path wiring (into `intra_frame_mode_info` + the
`decode_tile` superblock loop) is the next bite, mirroring the 0.7.29 (kernels) ->
0.7.30 (driver) split. A 1-agent adversarial review (6 points vs spec 5.11.56 +
`clear_cdef`) confirmed **all match, no conformance bugs, encode/decode symmetric**
(its two suggestions — a comment-accuracy fix and a 128x128 round-trip test —
are both applied). **20,170 suite assertions + 1,140 fuzz assertions, all green;
`make lint` green.**

### Added
- **CDEF-index syntax** (`src/av1_modeinfo.cyr`): `av1_read_cdef` (5.11.56) reads
  `cdef_idx` once per 64x64 (guarded by `cdef_idx[r1][c1] == -1`; gated off on
  skip / CodedLossless / !enable_cdef / allow_intrabc) via `L(cdef_bits)` and
  fills the block's 4x4 extent (`r1 = MiRow & ~15`, step `cdefSize4 = 16`);
  `av1_write_cdef` is the byte-identical encode mirror (emits `plan[r1][c1]`);
  `av1_clear_cdef` resets a superblock's anchor(s) to -1 (one for 64x64, four for
  128x128). Pointer-based (grid + stride) so they sit in an early module the
  decode-path wiring can reach.
- **Tests** (`tests/av1_modeinfo.tcyr`, +26 -> 336 assertions): a two-unit
  `write_cdef`->`read_cdef` round-trip, the once-per-64x64 guard (with a proof
  that non-anchor cells stay -1), the single-`BLOCK_128X128` four-anchor fill
  round-trip, all four disabling gates (`read_cdef` consumes nothing), and
  `clear_cdef` (64x64 + 128x128).

### Notes
- `drishti_version()` -> 731. **Next (0.7.32): wire `read_cdef`/`clear_cdef` into
  the decode path** — thread the CDEF read context (grid + `enable_cdef` /
  `cdef_bits` / `CodedLossless` / `allow_intrabc` / `use_128x128`) into
  `intra_frame_mode_info` after `read_skip`, and `clear_cdef` into the
  `decode_tile` SB loop — so a real profile-0 keyframe populates `CdefIdx` for the
  0.7.30 driver. Then loop restoration (7.17).

## [0.7.30] - 2026-07-11

Completes the AV1 **CDEF driver** — the process (spec 7.15) + block process
(7.15.1) that walk every 8x8 block, copy `CurrFrame`->`CdefFrame`, and (per the
64x64 `CdefIdx` + the `Skips` grid) run the direction search, the var-scaled luma
strength derivation, and the per-plane filter over the 0.7.29 kernels. A whole
deblocked frame now derings into a fresh `CdefFrame`. This bite also **enforces
the CDEF frame contract** flagged at 0.7.29 (review finding 1): the process
rejects (never OOBs) any frame that doesn't cover the MI grid. A 2-agent
adversarial review (7.15/7.15.1 spec conformance; coverage guard + memory safety)
confirmed the spec logic with **no conformance findings** and surfaced **one
latent OOB (fixed)** — an unbounded `CdefIdx` could index past the frame-header
strength arrays. **20,144 suite assertions + 1,140 fuzz assertions, all green;
`make lint` green.**

### Added
- **AV1 CDEF process + block process** (`src/av1_cdef.cyr`): `av1_cdef_process`
  (7.15) — the outer loop over 8x8 blocks (step 2 MI units), reading each block's
  64x64-aligned `CdefIdx`; `av1_cdef_block` (7.15.1) — copies the block (luma +
  chroma) to `CdefFrame`, returns on `idx == -1` / all-skip, else runs the
  direction search, the luma strength derivation (`dir` from the pre-var-scaled
  `priStr`; `priStr = var ? (priStr*(4+varStr)+8)>>4 : 0`; damping = CdefDamping +
  coeffShift) and filter, then the chroma path (uv strengths, `Cdef_Uv_Dir`
  remap, damping-1); `av1_cdef_frame_new` allocates a `CdefFrame` (border >= 8, so
  it always covers the MI grid); `av1_cdef_coverage_ok` is the MI-grid coverage
  guard.
- **`CdefIdx` grid** (`src/av1_residual.cyr`): a per-64x64, MI-indexed grid on the
  `Av1Tile` (`AV1TILE_CDEFIDX`), allocated by `av1_tile_grids_new` **initialized
  to -1** (clear_cdef: no filtering until `read_cdef` sets it), with
  `av1_cdefidx_get/set`.
- **Tests** (`tests/av1_cdef.tcyr`, +22 -> 42 assertions): the block process on a
  32x32 frame — a var-scaled luma spike (140 -> 138), `idx == -1` copy-through,
  all-skip passthrough, the coverage guard (undersized frame -> `DR_ERR_BOUNDS`,
  bordered frame -> `DR_OK`), the chroma path (uv spike 132 -> 128), and the two
  hardening regressions below. All cross-checked against a Python model of 7.15.1.

### Fixed / hardened
- **Latent OOB read of the frame header (review finding, fixed):** `av1_cdef_block`
  now bounds `idx` to the 8-entry CDEF strength arrays (`idx >= 8` degrades to
  copy-through) — a garbage/fuzzed `CdefIdx` can no longer index past the frame
  header (trust-no-input; the future `read_cdef` will also bound it to
  `[0, 2^cdef_bits)`). Regression test added.
- **Null-frame guard:** `av1_cdef_process` rejects a null `curr`/`cdef` (e.g. an
  OOM'd `CdefFrame`) with `DR_ERR_BOUNDS` instead of dereferencing near-null.
  Regression test added.

### Notes
- `drishti_version()` -> 730. Two by-contract preconditions are documented (not
  guarded, as they are unreachable from the decode path): even `mi_cols/mi_rows`
  (they are `2*ceil(dim/8)`) and grids-allocated-before-process. **Review finding
  2 (systemic per-block bump-allocator scratch) is unchanged — deferred to the
  audit arc.** Next: `read_cdef` (5.11.56) to populate `CdefIdx` from the
  bitstream during `decode_block`, then loop restoration (7.17).

## [0.7.29] - 2026-07-11

Starts AV1 **CDEF** (Constrained Directional Enhancement Filter, the second
in-loop filter) with the pixel-math kernels (`src/av1_cdef.cyr`, spec 7.15.2 +
7.15.3): the 8x8 direction/variance search, the `constrain` non-linearity, and
the primary/secondary tap filter that derings a block. All values cross-checked
against an independent Python model of 7.15.2/7.15.3. A 3-agent adversarial spec
review (constant tables / direction+constrain math / filter+memory-safety)
confirmed the tables and the math are **spec-exact with no correctness findings**;
two non-correctness findings are tracked, not silently accepted (see Notes).
**20,122 suite assertions + 1,140 fuzz assertions, all green — and `make lint`
is now genuinely green (see Fixed).**

### Added
- **AV1 CDEF kernels** (`src/av1_cdef.cyr`): `av1_cdef_direction` (7.15.2) — the
  8-direction `partial`/`cost` search returning `(yDir, var)`; `av1_cdef_constrain`
  (7.15.3) — the damped clamp-toward-zero non-linearity; `av1_cdef_filter`
  (7.15.3) — the per-8x8 tap filter (tapIdx = `(priStr>>coeffShift)&1`, primary
  along `dir` + secondary along `(dir±2)&7`, `is_inside_filter_region` gating,
  min/max clamp, `(8 + sum - (sum<0)) >>> 4` sign-preserving rounding) reading a
  source frame into a Cdef frame; the `Div_Table` / `Cdef_Pri_Taps` /
  `Cdef_Sec_Taps` / `Cdef_Directions` / `Cdef_Uv_Dir` tables (one cached blob).
- **Tests** (`tests/av1_cdef.tcyr`, 20 assertions): `constrain` known-answers;
  the direction search on flat / horizontal-gradient / vertical-gradient /
  diagonal blocks (Python-referenced `yDir`,`var`); the filter deringing a gentle
  spike (132 amid flat 128 → pulled to 128, neighbours to 129) and a flat-block
  no-op — all cross-checked against the independent Python model.

### Fixed
- **`make lint` is green again.** A 123-char line in `tests/av1_frame.tcyr`
  (`fx_seq_full`'s signature, introduced 2026-07-10) had been failing the lint
  gate (`make lint` exits non-zero on any `warn`) since the entropy-decoder work
  — wrapped by renaming the `en_restoration` param to `en_lr` in the paired
  `fx_seq_full`/`fx_seq_reduced` fixtures. Also cleared two `cyrlint` deferral
  hits that were **not** real deferrals: `src/vpx_bool.cyr:104` was an RFC-6386
  quote ("have not yet shifted out any bits") the linter matched on "not yet"
  (rephrased); `src/h264_ps.cyr:59` was a permanent design-scope note
  ("FMO out of scope") reworded to "FMO/ASO unsupported by design". No behavior
  change — comments/param-name only.

### Notes
- `drishti_version()` → 729. CDEF is underway: kernels this bite, the block
  process + outer loop (7.15.1) + `CdefFrame`/`cdef_idx` wiring next (0.7.30).
- **Review finding 1 (tracked, driver precondition):** the kernels index the
  full MI grid (up to `MiCols*4 x MiRows*4`), which can exceed FrameWidth/Height
  by up to 7 on non-mult-of-8 frames; since `dr_frame` get/set are unchecked, the
  0.7.30 driver MUST supply MI-aligned planes or border >= 7 with populated
  padding. Documented as a precondition in `av1_cdef.cyr` + `roadmap.md`; not
  triggerable by the current (MI-aligned) tests.
- **Review finding 2 (systemic, not CDEF-specific):** the per-block scratch
  `alloc`s use the bump allocator with no per-call free — but this is the
  codebase-wide pattern (`av1_recon` allocs far more per transform block), so it
  is an arena-strategy question deferred to the audit arc (roadmap.md), not a
  CDEF defect.

## [0.7.28] - 2026-07-11

Completes the AV1 **deblocking loop filter**: the edge loop + main driver (spec
7.14.1/7.14.2) that walk a reconstructed frame's 4x4 boundaries and apply the
0.7.27 kernels, plus the `LoopfilterTxSizes` grid they consume. A whole
keyframe's block/transform boundaries are now deblocked in place. A 2-agent
adversarial spec review (edge-loop/driver fidelity, LoopfilterTxSizes write +
hostile-frame safety) confirmed it with **no findings**. **20,102 suite
assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 deblocking edge loop + driver** (`src/av1_deblock.cyr`): `av1_lf_edge`
  (7.14.2) derives the edge geometry (dx/dy, onScreen, the `row|subY`/`col|subX`
  adjustment, xP/yP, prevRow/prevCol), the `isBlockEdge`/`isTxEdge`/`applyFilter`
  decision, the filter size + strength, and applies the sample filter to the
  edge's `MI_SIZE` samples; `av1_deblock` (7.14.1) is the main loop (all vertical
  boundaries then all horizontal, per plane) that modifies the `DrFrame` in place.
- **LoopfilterTxSizes grid** (`src/av1_residual.cyr`): 3 per-plane grids on the
  `Av1Tile` (allocated by `av1_tile_grids_new`, `av1_lftx_get/set`), written per
  tx block in `transform_block` (clamped to the plane extent) — the transform-size
  record the deblocker reads for the tx-edge / filter-size decisions.
- **Tests** (`tests/av1_deblock.tcyr`, +8 → 54 assertions): a whole-frame deblock —
  a vertical block boundary (100/140 step) is wide-filtered to the known result
  (125 / 105) across every row, with samples away from the edge and the frame-left
  boundary untouched; and a `loop_filter_level = 0 → no-op` case.

### Notes
- `drishti_version()` → 728. The deblocking filter is complete (kernels 0.7.27 +
  loop 0.7.28). Next in the in-loop filter layer: CDEF (7.15), then loop
  restoration (7.17); after that, inter prediction and conformance.

## [0.7.27] - 2026-07-11

Starts the AV1 **in-loop filter** layer (the first item toward AV1 100% after
the intra keyframe milestone): the **deblocking loop-filter kernels** (spec
7.14.3-7.14.6). A new `src/av1_deblock.cyr` implements the correctness-critical
pixel math — the filter-size / strength / limit derivations and the sample
filters (mask, narrow 4-tap, wide low-pass) that smooth block/transform-boundary
artifacts. During implementation an arithmetic-shift bug was caught and fixed
(the narrow filter's `filter1`/`filter2` must use the sign-preserving `>>>` — a
logical `>>` corrupts the frequently-negative intermediate when the q side is
darker); the 2-agent adversarial review independently flagged the same shift and
its verifier confirmed the fix in place, with no surviving findings. **20,094
suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 deblocking filter kernels** (`src/av1_deblock.cyr`, new flat module):
  `av1_lf_filter_size` (7.14.3), `av1_lf_strength` (7.14.5 level selection —
  `loop_filter_level` + ref/mode deltas), `av1_lf_limits` (7.14.4 limit/blimit/
  thresh from lvl + sharpness), `av1_lf_mask` (7.14.6.2 hev/filter/flat/flat2
  masks), `av1_lf_narrow` (7.14.6.3 the 4-tap filter), `av1_lf_wide` (7.14.6.4
  the 8/14-tap low-pass), and `av1_lf_sample` (7.14.6.1 the mask → narrow/wide
  dispatch). All operate on a reconstructed `DrFrame` at (x,y) along a
  perpendicular direction (dx,dy).
- **Tests** (`tests/av1_deblock.tcyr`, 46 assertions): hand-computed
  known-answers for every kernel — the size/limits/strength arithmetic, a
  step-edge through the narrow filter (both `hev` values **and** a reversed
  darker-q step exercising the negative-`filter` arithmetic-shift path), the
  wide filter's DC-preserving unity gain + a step, the mask (flat / big-jump /
  high-variance) and the dispatch (narrow route + filterMask-0 no-op).

### Fixed
- **Logical→arithmetic shift in the narrow deblock filter** (caught during
  0.7.27 implementation, independently flagged by the review): `filter1`/`filter2`
  now use `>>>` (sign-preserving), matching spec 7.14.6.3's arithmetic `>>3` and
  the `av1_round2` convention.

### Notes
- `drishti_version()` → 727. Next (0.7.28): the deblocking edge loop + main driver
  (7.14.1/2) + the `LoopfilterTxSizes` grid, wiring these kernels into a
  whole-frame deblock; then CDEF and loop restoration.

## [0.7.26] - 2026-07-11

Closes the last correctness gap in the intra keyframe **prediction**: the intra
edge-filter type. `get_filter_type` (spec 7.11.2.8) is now derived from the
neighbour intra modes (the `YModes` / `UVModes` MI grids) and fed to the intra
edge-filter strength / upsample selection — previously it was hard-coded to 0, a
refinement deferred through the block-decode arc. A 2-agent adversarial spec
review (fidelity — incl. the chroma subsampling neighbour-position math — and
wiring/safety) confirmed it with **no findings**. **20,048 suite assertions +
1,140 fuzz assertions, all green.**

### Added
- **AV1 intra edge-filter type** (`av1_get_filter_type` / `av1_is_smooth_neighbour`
  in `src/av1_residual.cyr`, spec 7.11.2.8): returns 1 iff the block above or to
  the left uses a SMOOTH prediction mode (SMOOTH / SMOOTH_V / SMOOTH_H), reading
  the neighbour `YModes` (luma) / `UVModes` (chroma) grids with the correct
  chroma subsampling neighbour-position adjustments. `transform_block` now derives
  it per plane and passes it to `av1_intra_predict` (the `AV1BLK_FILTER_TYPE`
  block field is retired to reserved).
- **Tests** (`tests/av1_residual.tcyr`, +9 → 28 assertions): `get_filter_type`
  known-answers (luma above/left/neither/no-avail), a 420-chroma test asserting it
  reads the *subsampling-adjusted* neighbour position (not the raw one), and a
  proof that `filter_type` changes a directional (D67 + angle-delta) prediction —
  cross-checked against the edge-filter strength (`(8,8,0,20)=0` vs `(8,8,1,20)=1`).

### Notes
- `drishti_version()` → 726. The intra keyframe prediction is now
  conformance-faithful (no more hard-coded edge-filter type). Next toward AV1
  100%: the inter + in-loop-filter layer, conformance / 10-bit, and the
  encode-lane completion.

## [0.7.25] - 2026-07-11

**MILESTONE — the first fully decoded AV1 keyframe.** Bite 7 closes the AV1
**block/partition decode** arc (and the intra still-picture decode milestone):
a new `src/av1_tile.cyr` implements `decode_tile` (spec 5.11.2) + the
tile_group_obu CDF/symbol wiring, driving `decode_partition` over every 64x64
superblock of a tile into a `DrFrame`. Every 0.7.x AV1 primitive now composes —
entropy coder, adaptive CDF contexts, the partition tree, mode-info, tx-size,
and the residual driver (predict → coeffs → reconstruct) — so a keyframe tile
decodes **end-to-end to pixels**. A 4-agent adversarial spec review (SB loop,
CDF/symbol/qbucket wiring, clear-context, encode-symmetry + safety) confirmed it
with **no findings**. **20,039 suite assertions + 1,140 fuzz assertions, all
green.**

### Added
- **AV1 tile / frame loop** (`src/av1_tile.cyr`, new flat module): `av1_decode_tile`
  runs `clear_above_context`, then per superblock row `clear_left_context` and per
  superblock `clear_block_decoded_flags` + `decode_partition(BLOCK_64X64)`.
  `av1_decode_intra_tile` is the keyframe entry point — it builds the per-tile
  adaptive CDF contexts (`init_non_coeff_cdfs` / `init_coeff_cdfs` with the
  `base_q_idx` quantizer bucket via `av1_coeff_cdf_qbucket`) and the symbol
  decoder (`init_symbol`), runs `decode_tile`, and exits. The paired
  `av1_encode_tile` / `av1_encode_intra_tile` drive the encode lane so a keyframe
  tile round-trips.
- **Tests** (`tests/av1_tile.tcyr`, 20 assertions): `qbucket` + `clear_above/left`
  known-answers, and a **multi-superblock keyframe round-trip** — a 128x64 mono
  frame (2 superblocks; SB0 SPLIT into four 32x32, SB1 one 64x64; all skip DC)
  encoded then decoded through `decode_tile`, verifying the `MiSizes` grid matches
  the partition, the pixels, and encoder/decoder grid agreement, in **both**
  `disable_cdf_update` modes (proving frame-wide CDF adaptation in lockstep).

### Notes
- `drishti_version()` → 725. The **intra still-picture decode milestone is
  complete**: profile-0 keyframes decode to pixels. The block/partition decode
  arc (0.7.19-0.7.25) is closed. Next in 0.7.x: the inter + in-loop-filter layer
  (motion compensation, deblocking, CDEF, loop restoration, film grain) and the
  conformance / 10-bit / encode-lane completion toward AV1 100%.

## [0.7.24] - 2026-07-11

Bite 6 of the AV1 **block/partition decode** arc: the **partition tree**. A new
`src/av1_partition.cyr` implements `decode_partition` / `decode_block` (spec
5.11.4/5.11.5) — the recursive partition of a superblock into coding blocks,
and per block the orchestration mode_info → read_tx_size → residual() that ties
bites 2/3/5 together and writes the MI grids the neighbour contexts read — plus
the paired encode lane. A 5-agent adversarial spec review found **one real,
confirmed defect** — an unclamped MI-grid write that was an out-of-bounds heap
write for an edge coding block on a non-64-aligned frame — which is **fixed and
regression-tested** (the other 4 dimensions clean). **20,019 suite assertions +
1,140 fuzz assertions, all green.**

### Added
- **AV1 partition tree** (`src/av1_partition.cyr`, new flat module):
  `av1_decode_partition` reads the partition symbol (`av1_ncdf_partition_w8/16/32/64`
  by `bsl`, or the `split_or_horz` / `split_or_vert` binary CDF *synthesized*
  from the partition CDF) and recurses / dispatches all 10 partition types.
  `av1_decode_block` derives `HasChroma` + the availability flags, runs
  `intra_frame_mode_info` → `read_block_tx_size` → `residual()`, and writes the
  `MiSizes` / `YModes` / `Skips` / `InterTxSizes` grids. The paired
  `av1_encode_partition` / `av1_encode_block` (the block-orchestration entropy)
  make the tree round-trip. Tables: `Partition_Subsize[10][22]` (checksum-pinned);
  `is_inside`, the partition ctx, and `reset_block_context`. The `Av1Tile`
  context (`src/av1_residual.cyr`) grows the MI grids (`av1_tile_grids_new`).
- **Tests** (`tests/av1_partition.tcyr`, 216 assertions): `Partition_Subsize` /
  `is_inside` / partition-ctx known-answers; a **grid-write clamp regression**
  for the edge-overhang OOB; the partition + `split_or_horz/vert` symbol
  round-trips (all types / contexts); a single `decode_block` from a hand-built
  stream (verifying pixels + the MI grids); and a `decode_partition` round-trip
  on a 16x16 SPLIT → 4× 8x8 skip tree through the encode lane (grids agree,
  pixels are the flat DC value).

### Fixed
- **OOB heap write in the MI-grid write** (`av1_block_write_grids`, found by the
  0.7.24 adversarial review): a coding block that straddles the bottom/right edge
  of a non-superblock-aligned frame wrote past the `MiCols*MiRows` grids. The
  write is now clamped to the tile MI extent — spec-equivalent, since an overhang
  position is outside the frame and is never read as a neighbour (`is_inside` /
  the avail flags reject it), and it upholds the trust-no-input-byte rule.

### Notes
- `drishti_version()` → 724. The block/partition decode is complete end-to-end
  (a full partition tree round-trips). Next (bite 7, the arc's close): the
  tile/frame loop (`decode_tile` / tile_group) — clear_above/left, the superblock
  loop, the CDF-context init — driving into a `DrFrame` = the **first fully
  decoded keyframe**.

## [0.7.23] - 2026-07-11

Bite 5 of the AV1 **block/partition decode** arc — the composition milestone: a
transform block now decodes **end-to-end to pixels**. A new `src/av1_residual.cyr`
implements `residual()` / `transform_block()` (spec 5.11.34/36), driving
`predict_intra` → `coeffs()` → `reconstruct()` per transform block into a
`DrFrame`, with chroma-from-luma, the `BlockDecoded` availability grid, and the
`MaxLumaW/H` CfL extents. A 5-agent adversarial spec review (transform_block
orchestration, residual loop + get_tx_size, BlockDecoded + availability,
coordinate/subsampling math, hostile-input safety) confirmed it with **no
findings**. **19,803 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 residual driver** (`src/av1_residual.cyr`, new flat module): the intra
  keyframe residual composition. `av1_transform_block` predicts a tx block into
  the frame (`av1_intra_predict`, DC + `av1_predict_chroma_from_luma` for
  `UV_CFL_PRED`), then — unless `skip` — reads its coefficients (`av1_coeffs_decode`,
  which computes the `PlaneTxType` via the 0.7.22 seam) and, if `eob>0`, adds the
  reconstructed residual (`av1_reconstruct`). It manages the `BlockDecoded`
  availability grid (feeding `haveAboveRight`/`haveBelowLeft` to prediction) and
  the luma `MaxLumaW/H` that CfL reads. `av1_residual` drives `transform_block`
  over each plane's tx grid. `av1_get_tx_size` (spec 5.11.36) picks the per-plane
  tx size. The `Av1Tile` decode context (frame + entropy + per-tile constants +
  per-plane `BlockDecoded` / coeff level-context strips + reusable `Quant[]`
  scratch) and the `Av1Block` per-block record are populated by the tile/frame
  loop (bite 7).
- **Tests** (`tests/av1_residual.tcyr`, 19 assertions): `get_tx_size`
  known-answers; concrete checks — a DC-predicted skip block is all `2^(bd-1)`,
  the `BlockDecoded` grid + `MaxLumaW/H` are set, an all-zero (`eob 0`) block is
  prediction-only, a 3-plane 420 block predicts all planes, a CfL block on flat
  luma is a no-op; and a driver-vs-manual consistency check on the reconstruct
  path (predict + coeffs + reconstruct producing matching pixels, with a verified
  nonzero residual).

### Notes
- `drishti_version()` → 723. A transform block reconstructs to pixels through the
  driver. Next in the block-decode arc (bite 6): `decode_partition` / `decode_block`
  (5.11.4/5.11.5) — the partition symbol + split_or_horz/vert edge CDFs +
  `Partition_Subsize`, writing the `MiSizes` grid and calling mode-info →
  tx-size → residual per block; then the tile/frame loop = a decoded keyframe.

## [0.7.22] - 2026-07-11

Bite 4 of the AV1 **block/partition decode** arc — the trickiest seam: the
**transform-type derivation** (`compute_tx_type`) spliced INTO the coeffs loop.
A new `src/av1_txtype.cyr` reads the `intra_tx_type` symbol (between `all_zero`
and the eob position, for a luma block) and derives each transform block's
`PlaneTxType`, retiring it as a caller input to `av1_coeffs_decode`/`_encode`.
A 5-agent adversarial spec review (transform_type fidelity, compute_tx_type /
get_tx_set, per-value tables, the coeffs splice + Tx_Size_Sqr move, hostile-input
safety) confirmed the change with **no findings**. **19,784 suite assertions +
1,140 fuzz assertions, all green.**

### Added
- **AV1 transform-type derivation** (`src/av1_txtype.cyr`, new flat module):
  `av1_get_tx_set` (spec 5.11.48, intra + inter branches), `transform_type`
  decode + inverse encode (reads/writes `intra_tx_type` via the Set1/Set2 CDFs,
  ctx = `[Tx_Size_Sqr][intraDir]` where `intraDir` is the filter-intra dir or
  `YMode`), and `compute_tx_type` (spec 5.11.40: Lossless/large-tx → DCT_DCT,
  luma passthrough, chroma `Mode_To_Txfm[UVMode]` gated by set membership). New
  tables `Mode_To_Txfm` / `Tx_Type_Intra_Inv_Set1/2` / `Tx_Type_In_Set_Intra` /
  `Filter_Intra_Mode_To_Intra_Dir` (79-entry blob, checksum-pinned) + the
  `Av1TxTypeCtx` per-block record.
- **Tests** (`tests/av1_txtype.tcyr`, 142 assertions): tables, `get_tx_set`
  known-answers (intra/inter/reduced), `compute_tx_type` (luma/chroma/lossless/
  large-tx/not-in-set gating), and `transform_type` decode/encode round-trips
  over every Set1 (7) and Set2 (5) tx type — with both raw-`YMode` and
  filter-intra `intraDir` — in both `disable_cdf_update` modes, plus an adaptive
  multi-block round-trip.

### Changed
- **coeffs seam** (`src/av1_coeffs.cyr`): `av1_coeffs_decode`/`_encode` no longer
  take `PlaneTxType` — decode reads `transform_type` (a luma block) + derives
  the tx type via `compute_tx_type` and returns it via an out pointer; encode
  takes the target luma tx type and writes the matching `intra_tx_type`. Both now
  take the non-coeff CDF context (`ncc`, for `intra_tx_type`) alongside `cc` and
  an `Av1TxTypeCtx`. Downstream coefficient reading is unchanged; the existing
  round-trips hold (DCT_DCT blocks with `base_q_idx = 0` produce a byte-identical
  stream). The V_DCT case is now a genuine `intra_tx_type` round-trip.
- **Tx_Size_Sqr tables** moved from `av1_coeffs.cyr` to `av1_txsize.cyr`
  (`av1_tx_size_sqr` / `_up` / `_ctx`) — they are tx-size properties and
  `get_tx_set` needs them. The include order now places `av1_txtype` before
  `av1_coeffs`.

### Notes
- `drishti_version()` → 722. A transform block now decodes with its **own**
  computed transform type. Next in the block-decode arc (bite 5): the residual
  driver (`residual()` / `transform_block()`, 5.11.34/35) — per tx block:
  predict_intra → coeffs() → reconstruct() — then the partition tree and the
  tile/frame loop toward a decoded keyframe.

## [0.7.21] - 2026-07-11

Bite 3 of the AV1 **block/partition decode** arc: the intra **transform-size
read**. A new `src/av1_txsize.cyr` implements `read_tx_size` (spec 5.11.15) —
the `tx_depth` symbol that splits a keyframe block's `Max_Tx_Size_Rect` down
toward `TX_4X4` — as a decode function AND its exact-inverse encoder,
round-trip tested through the symbol coder. A 4-agent adversarial spec review
(read_tx_size fidelity, the tx_depth ctx + cdf-family dispatch, per-value
table diff, hostile-input safety) confirmed it with **no findings**. **19,635
suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 intra transform-size read** (`src/av1_txsize.cyr`, new flat module):
  `av1_read_tx_size` returns a keyframe block's luma `TxSize` — `Lossless`
  forces `TX_4X4`; otherwise it starts at `Max_Tx_Size_Rect[MiSize]` and, when
  `MiSize > BLOCK_4X4 && allowSelect && TxMode == TX_MODE_SELECT`, reads
  `tx_depth` and applies `Split_Tx_Size` that many times. The `tx_depth`
  CDF-selection context (`av1_tx_depth_ctx`, `(aboveW>=maxTxW)+(leftH>=maxTxH)`
  from the neighbour tx widths/heights) and the `maxTxDepth → Tx8/16/32/64`
  cdf-family dispatch (spec 9.3) consume the 0.7.19 tx-size CDFs. Paired
  `av1_write_tx_size` derives `tx_depth` back from the target `TxSize` (exact
  inverse). The inter `read_var_tx_size` tree and the `InterTxSizes` grid write
  are deferred to later bites — `read_tx_size` returns the `TxSize`; the caller
  fills the grid.
- **AV1 tx-size tables** (same module): `Max_Tx_Size_Rect[22]`,
  `Max_Tx_Depth[22]`, `Split_Tx_Size[19]` (63-entry blob, checksum-pinned) +
  `av1_tx_width`/`av1_tx_height` (from the `av1_itx` log2 tables).
- **Tests** (`tests/av1_txsize.tcyr`, 169 assertions): the table checksum +
  spot values, `tx_depth` ctx known-answers, `read_tx_size`/`write_tx_size`
  round-trips over every reachable `TxSize` across all four `maxTxDepth`
  categories (Tx8/16/32/64) and rectangular blocks in **both**
  `disable_cdf_update` modes, the no-symbol forced cases (lossless / 4x4 /
  non-select / no-allowSelect), and an adaptive multi-block round-trip.

### Notes
- `drishti_version()` → 721. Next in the block-decode arc (bite 4):
  `compute_tx_type` spliced into the coeffs decode/encode (reads `intra_tx_type`
  via the Set1/Set2 CDFs, `get_tx_set`, `Mode_To_Txfm`), then the residual
  driver, the partition tree, and the tile/frame loop.

## [0.7.20] - 2026-07-11

Bite 2 of the AV1 **block/partition decode** arc: the intra **mode-info
reads**. A new `src/av1_modeinfo.cyr` implements the intra branch of
`intra_frame_mode_info()` (spec 5.11.16) — the per-block mode syntax that
consumes the 0.7.19 non-coeff CDFs — as decode functions AND their
exact-inverse encoders, round-trip tested through the symbol coder. A
5-agent adversarial spec review (syntax/read-order fidelity, CDF-selection
contexts, per-value block-table diff, encode/decode inversion, hostile-input
safety — each cross-checked against the spec markdown) confirmed it with **no
findings**. **19,466 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 intra mode-info reads** (`src/av1_modeinfo.cyr`, new flat module):
  `read_skip`, `intra_frame_y_mode` (above/left `Intra_Mode_Context`
  neighbour ctx), `intra_angle_info_y`, `uv_mode` (the Lossless /
  `Max(BW,BH)<=32` CfL-allowed cdf selection), `read_cfl_alphas` (joint sign
  + per-sign magnitude), `intra_angle_info_uv`, and `filter_intra_mode_info`
  — each with its exact CDF-selection context (spec 9.3) and a paired encode
  function. The `av1_intra_frame_mode_info_decode` / `_encode` orchestrator
  drives them in spec read-order into an `Av1ModeInfo` record. Feature-gated
  reads (segmentation, cdef, delta-q/lf, intrabc, palette) are deferred to
  later bites and elided.
- **AV1 block-size conversion tables** (same module): `Mi_Width/Height_Log2`,
  `Num_4x4_Blocks_Wide/High`, `Block_Width/Height`, `Size_Group`,
  `Intra_Mode_Context`, and `Subsampled_Size` + `get_plane_residual_size`
  (211-entry blob, pinned by a position-weighted checksum) — the shared
  block-geometry lookups the tx-size / partition / residual-driver bites reuse.
- **Tests** (`tests/av1_modeinfo.tcyr`, 310 assertions): the block-table
  checksum + spot values, `get_plane_residual_size` / `cfl_allowed`
  known-answers, every CDF-selection context, seven mode-info round-trip
  scenarios (DC+CfL+filter-intra, directional Y/UV angle deltas, all valid
  CfL sign combinations, no-chroma, the 4x4 no-angle gate, allowed-but-unused
  filter-intra, CfL-not-allowed uv_mode) each in **both** `disable_cdf_update`
  modes, plus an adaptive multi-block round-trip sharing one CDF context.

### Notes
- `drishti_version()` → 720. Next in the block-decode arc (bite 3): the
  tx-size reads (`read_tx_size` / `tx_depth` + its ctx and the
  `Max_Tx_Size_Rect` / `Max_Tx_Depth` / `Split_Tx_Size` tables), then
  `compute_tx_type`, the residual driver, the partition tree, and the
  tile/frame loop — toward a fully decoded keyframe.

## [0.7.19] - 2026-07-11

Opens the AV1 **block/partition decode** arc (the final stretch to a
decoded keyframe) with its first, foundational bite: the default
non-coefficient CDF tables. A 7-bite decomposition of the block decode
was mapped by a multi-agent scoping pass; this is bite 1 — the data every
downstream read consumes. A 3-agent adversarial review (per-table diff,
accessor offsets, libaom cross-check) confirmed all values with no
defects. **19,156 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 default non-coefficient CDF tables** (`src/av1_noncoeffcdf.cyr`,
  new flat module): the 19 initial adaptive-CDF tables the intra-keyframe
  block decode reads — partition (W8/16/32/64), skip, intra-frame Y mode,
  UV mode (CfL-allowed + not-allowed), angle-delta, CfL sign/alpha,
  filter-intra (use + mode), tx-size (8/16/32/64), and intra tx-type
  (set1/set2) — **1,622 entries** in one lazily-built blob with per-family
  accessors. `av1_ncdf_new` copies the whole blob into a mutable per-tile
  context (no quantizer bucket, unlike the coeff CDFs). 1,820 assertions:
  a weighted blob checksum, a structural sweep validating every CDF via
  its accessor, an identity-copy check, known values, and offset
  arithmetic. (128x128-superblock / segment / delta-q / palette / intrabc
  CDFs are feature-gated for later bites.)

### Notes
- `drishti_version()` → 719. Next in the block-decode arc: the mode-info
  reads (intra y/uv/CfL/angle/filter-intra) that consume these CDFs, then
  tx-size/tx-type, the residual driver, the partition tree, and the
  tile/frame loop — toward a fully decoded keyframe.

## [0.7.18] - 2026-07-11

Adds the adaptive coefficient-CDF context, so the `coeffs()` decode now
works with CDF adaptation **on** (`disable_cdf_update = 0`, the common
case for real streams) — not just the read-only mode. A 3-agent
adversarial review (copy/accessor offsets, refactor completeness +
adaptation lockstep, libaom cross-check) confirmed it with no defects.
**17,336 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **Adaptive coeff-CDF context** (`src/av1_coeffs.cyr`): `av1_ccdf_new(q)`
  allocates a mutable per-tile buffer and copies one quantizer bucket's
  worth of all 7 default coefficient CDF families into it (mirroring
  `init_coeff_cdfs`), with `av1_ccdf_*` accessors. `av1_coeffs_decode` /
  `av1_coeffs_encode` now take this context (instead of a bare `q`) and
  hand its mutable CDF pointers to the symbol coder, which adapts them in
  place when adaptation is on. The read-only path (`disable_cdf_update = 1`)
  still works — it simply skips the in-place update. New assertions: a
  direct byte-for-byte check that a fresh context equals the defaults for
  all 4 buckets, an adaptive single-block round-trip, and an **adaptive
  multi-block round-trip** (two blocks sharing one context — block 2
  decodes correctly only because encode/decode adapt in lockstep).

### Notes
- `drishti_version()` → 718. Coefficient decode now handles both CDF
  modes. Next toward a decoded keyframe: the block/partition decode —
  mode-info reads (intra/uv/CfL modes + their CDFs), `compute_tx_type`,
  the partition tree, and the tile/frame wiring.

## [0.7.17] - 2026-07-11

**A transform block decodes end-to-end.** The AV1 `coeffs()` reading loop
(spec 5.11.39) in a new `src/av1_coeffs.cyr` module ties together the
scan orders, the level + txb_skip/dc_sign contexts, all seven default
CDFs, and the symbol coder — so encoded coefficient bytes now round-trip
to a `Quant[]` array. A 4-agent adversarial review (decode conformance,
encode symmetry, per-symbol CDF/context selection, libaom + edge cases)
surfaced one real DoS-hardening gap (an unbounded golomb length loop),
which is fixed. **13,920 suite assertions + 1,140 fuzz assertions, all
green.**

### Added
- **AV1 coefficient reading loop** (`src/av1_coeffs.cyr`, new flat
  module): `av1_coeffs_decode` reads one transform block's coefficients
  (all_zero, the eob position via `eob_pt` + `eob_extra`, the base levels,
  the `coeff_br` range extension, the signs, and the Exp-Golomb tail) from
  the symbol decoder into `Quant[]` and returns eob; `av1_coeffs_encode`
  is its exact inverse. Plus the remaining CDF-selection contexts
  (`av1_txb_skip_ctx`, `av1_dc_sign_ctx`), the `txSzCtx` derivation, and
  the `Tx_Size_Sqr` / `Tx_Size_Sqr_Up` tables. Scope: `PlaneTxType` is a
  caller input and the CDFs are read-only (`disable_cdf_update` mode); the
  adaptive per-tile CDF copy and `compute_tx_type` land in later bites.
  428 assertions: the contexts by hand-computed known-answers, and the
  decode/encode pair by **round-trip** across mixed 4x4 / 8x8 / 16x16 /
  chroma / 1D-transform blocks (base, br, golomb, signs, interior zeros,
  all-zero) plus a truncation-terminates check.

### Fixed
- **Unbounded Exp-Golomb length loop** in the coefficient decode: a
  truncated/hostile stream whose exhausted symbol reader returns padding
  without latching an error could loop forever. The unary length is now
  capped (a valid coefficient is <= 20 bits), matching libaom's guard —
  honouring the never-hang rule. Found by the adversarial review.

### Notes
- `drishti_version()` → 717. Next: the block/partition decode (mode info +
  `compute_tx_type` + the adaptive CDF context) that drives `coeffs()` +
  predict + reconstruct per block, toward a fully decoded keyframe.

## [0.7.16] - 2026-07-10

Completes the AV1 default coefficient CDF tables with the two largest
families — `Default_Coeff_Base_Cdf` (8,400 entries) and
`Default_Coeff_Br_Cdf` (4,200) — extending `src/av1_coeffcdf.cyr`. A
3-agent adversarial review diffed all 12,600 values against the spec and
cross-checked libaom `token_cdfs.h` with no defects. **13,492 suite
assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 default `coeff_base` + `coeff_br` CDF tables**
  (`src/av1_coeffcdf.cyr`): `Default_Coeff_Base_Cdf[4][5][2][42][5]` and
  `Default_Coeff_Br_Cdf[4][5][2][21][5]`, each in its own lazily-built
  blob with a CDF accessor (`av1_coeff_base_cdf` /
  `av1_coeff_br_cdf`); the `coeff_br` accessor takes the
  `Min(txSzCtx, TX_32X32)`-clamped size context per the spec. With these,
  **all seven default coefficient CDF families are in** — the complete
  initial adaptive-CDF state the `coeffs()` decode needs. 3,450 assertions
  (up from 919): per-family weighted checksums, a structural sweep
  validating every CDF via its accessor, known values, and offset
  arithmetic.

### Notes
- `drishti_version()` → 716. With the scans (0.7.13), level contexts
  (0.7.14), and now the full CDF set, the next bite is the `coeffs()`
  reading loop itself (plus the `txb_skip`/`dc_sign` neighbour-array
  contexts and the tx-type decode) — where a transform block decodes
  end-to-end from the bitstream into `Quant[]`.

## [0.7.15] - 2026-07-10

Continues the AV1 coefficient decode with the first batch of default
coefficient CDF tables in a new `src/av1_coeffcdf.cyr` module — the
initial adaptive-CDF values the `coeffs()` loop loads per quantizer
bucket. A 3-agent adversarial review (per-family table diffs evaluating
the `128 * x` products, accessor-index arithmetic, and a format +
libaom `token_cdfs.h` cross-check) confirmed every value with no defects.
**10,961 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 default coefficient CDF tables — smaller families**
  (`src/av1_coeffcdf.cyr`, new flat module): `Default_Txb_Skip_Cdf`,
  `Default_Eob_Pt_{16,32,64,128,256,512,1024}_Cdf`, `Default_Eob_Extra_Cdf`,
  `Default_Dc_Sign_Cdf`, and `Default_Coeff_Base_Eob_Cdf` (3,396 entries
  across the 4 `COEFF_CDF_Q_CTXS` quantizer buckets), in one lazily-built
  blob with per-family CDF accessors. Values are stored in the symbol
  coder's format (N cumulative freqs ending in 32768, then a 0 adaptation
  count), so they load straight into the adaptive-CDF decoder. Extracted
  from the spec (with the `128 * x` products evaluated) and validated —
  every CDF is non-decreasing, ends in 32768, and has a 0 count. 919
  assertions: a position-weighted blob checksum, a structural sweep
  validating every CDF via its accessor, known values, and the accessor
  offset arithmetic.

### Notes
- `drishti_version()` → 715. `Default_Coeff_Base_Cdf` and
  `Default_Coeff_Br_Cdf` (the two largest families) follow in the next CDF
  sub-bites, then the `coeffs()` reading loop.

## [0.7.14] - 2026-07-10

Continues the AV1 coefficient decode with the level-context layer (spec
8.3.2 CDF selection) in a new `src/av1_coeff.cyr` module — the contexts
that pick each coefficient symbol's CDF. A 4-agent adversarial review
(coeff_base logic, coeff_br/tx_class logic, table diffs + a libaom
`txb_common` cross-check, and an independent recompute of every
hand-traced known-answer) confirmed the logic and tables with no defects.
**10,042 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 coefficient level contexts** (`src/av1_coeff.cyr`, new flat
  module): `av1_get_tx_class` (TX_CLASS_2D/HORIZ/VERT), `av1_eob_pt_ctx`,
  `av1_get_coeff_base_ctx` (the `coeff_base` / `coeff_base_eob` context —
  the neighbour-magnitude template over `Quant[]`, the `Coeff_Base_Ctx_Offset`
  position offset, and the EOB variant), and `av1_get_br_ctx` (the
  `coeff_br` context), plus their offset tables (`Coeff_Base_Ctx_Offset`
  [19][5][5], `Coeff_Base_Pos_Ctx_Offset`, `Sig_Ref_Diff_Offset`,
  `Mag_Ref_Offset_With_Tx_Class`, `Adjusted_Tx_Size`). `tx_type` is a
  caller input; the `txb_skip`/`dc_sign` contexts (which need the per-tile
  neighbour arrays) are deferred to the reading-loop bite. 47 assertions:
  the context functions pinned by hand-traced known-answers on constructed
  `Quant[]` arrays (2D / VERT / HORIZ paths, the EOB variants), and the
  offset tables by a weighted checksum + spot values.

### Notes
- `drishti_version()` → 714. Next: the default coefficient CDF tables +
  the `coeffs()` reading loop (with the `txb_skip`/`dc_sign` contexts)
  that walks the scans, consumes the symbol decoder, and fills `Quant[]`.

## [0.7.13] - 2026-07-10

Opens the AV1 **coefficient decode** with the scan-order layer (spec
5.11.41) in a new `src/av1_scan.cyr` module — the read order the
`coeffs()` decode will walk. The 32 scan tables were extracted from the
spec, each validated as a permutation, and a 4-agent adversarial review
(per-value default/mrow/mcol table diffs, `get_scan` selection logic,
libaom cross-check) confirmed every value and selection with no defects.
**9,995 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 coefficient scan orders** (`src/av1_scan.cyr`, new flat module):
  the 32 scan tables (14 `Default_Scan_*` + 9 `Mrow_Scan_*` + 9
  `Mcol_Scan_*`, 4,912 entries) in one lazily-built blob, `av1_get_scan`
  (5.11.41 — selects a scan from transform size + `PlaneTxType`, incl. the
  `TX_16X64`/`TX_64X16`→16x32/32x16 and 64x64-class→32x32 clamps and the
  `V_*`/`H_*` mrow/mcol paths via per-TxSize offset tables), and
  `av1_scan_size` (the scan length `Min(32,w)·Min(32,h)`). 137 assertions:
  a position-weighted checksum over the whole 4,912-entry blob
  (order-sensitive), a permutation check on every selected scan (each is a
  bijection over `0..len-1` starting at DC=0), specific known scan values,
  and the full `get_scan` selection matrix.

### Notes
- `drishti_version()` → 713. Next in the coefficient decode: the txb
  context helpers + the default coefficient CDF tables, then the
  `coeffs()` reading loop that walks these scans to fill `Quant[]`.

## [0.7.12] - 2026-07-10

**First pixels.** The reconstruct process (spec 7.12.3) in a new
`src/av1_recon.cyr` module ties the existing pieces together —
dequantize → 2D inverse transform → add the residual onto the
prediction — so a block of quantized coefficients plus a prediction now
produces reconstructed samples. Cross-checked against libaom and reviewed
by a 5-agent adversarial workflow (dequant step, dqDenom/flip/add,
integration + memory safety, libaom multi-source, independent
known-answer recompute — all clean, no defects). **9,858 suite
assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 reconstruct process** (`src/av1_recon.cyr`, new flat module):
  `av1_reconstruct` runs the 7.12.3 pipeline — per-coefficient
  dequantization (`av1_dequant_coeff`: `dq = Quant·q`, the 24-bit
  magnitude mask, the `dqDenom` divide for the large transforms, the
  `±2^(7+BitDepth)` clamp), the 2D inverse transform (reusing
  `av1_inverse_transform_2d`), and the `FLIPADST` up/down + left/right
  flipped residual add with `Clip1`. Helpers `av1_dq_denom` (7.12.3 size
  categories) and `av1_recon_flip_ud`/`av1_recon_flip_lr`. The quantizer
  matrix path (`using_qmatrix`) is deferred (`q2 == q`); `q_dc`/`q_ac`
  and the `Quant[]` array are caller inputs until coefficient decode.
  4,209 assertions: the dequant arithmetic (mask, clip, `dqDenom`, signs),
  the `dqDenom`/flip selection matrices, and the **full pipeline** —
  reusing the inverse transform's hand-verified DC/IDTX/WHT vectors, plus
  the transform-as-oracle for the flip placement and a 64×64
  `dqDenom=4`/stride path (all 4,096 samples matched).

### Notes
- `drishti_version()` → 712. With prediction (7.11) + dequant (7.12.2) +
  reconstruct (7.12.3) all in, the remaining path to a decoded keyframe
  is the `coeffs()` entropy decode (scan + CDF + context) that fills
  `Quant[]`, then the partition/block wiring that drives these per block.

## [0.7.11] - 2026-07-10

Opens the AV1 **reconstruction** milestone with the dequantization layer
(spec 7.12.2) in a new `src/av1_quant.cyr` module — the first step from
parsed coefficients toward first pixels. The `Dc_Qlookup`/`Ac_Qlookup`
tables were extracted directly from the spec and cross-checked against
libaom `quant_common.c`; a 5-agent adversarial review (per-value Dc/Ac
table diffs, 7.12.2 logic, libaom multi-source, edge cases) confirmed
every value and returned no defects. **5,649 suite assertions + 1,140
fuzz assertions, all green.**

### Added
- **AV1 dequantization** (`src/av1_quant.cyr`, new flat module): the
  `Dc_Qlookup[3][256]` / `Ac_Qlookup[3][256]` quantizer tables (all three
  8/10/12-bit rows, lazy-init) + `av1_dc_q` / `av1_ac_q` (the
  `Q_lookup[(BitDepth-8)>>1][Clip3(0,255,b)]` lookups), `av1_get_qindex`
  (7.12.2 — the base / delta-q / segment-ALT_Q selection), and
  `av1_get_dc_quant` / `av1_get_ac_quant` (adding the plane's
  `DeltaQ*Dc`/`DeltaQ*Ac`). The per-block qindex/segment/delta state are
  caller inputs until block decode lands. The depth index is clamped to
  0..2 as an out-of-bounds backstop. 1,569 assertions: spec-value anchors
  across all three bit-depths, a **full-table checksum** (every one of the
  2×768 entries summed through the real lookup path), per-row
  monotonicity, the `get_qindex` branch matrix, and the delta/clip cases.

### Notes
- `drishti_version()` → 711. Next: the reconstruct glue (7.12.3) —
  dequant → inverse transform → residual add — which turns a coefficient
  array into reconstructed pixels; then the `coeffs()` entropy decode.

## [0.7.10] - 2026-07-10

Adds AV1 chroma-from-luma (CfL) prediction — the sixth (and final)
intra-prediction milestone sub-bite. Derived verbatim from spec 7.11.5,
cross-checked against libaom `cfl.c` + dav1d `ipred`, and reviewed by a
5-agent adversarial workflow (spec conformance ×2, multi-source,
memory-safety/overflow, independent known-answer recompute — all clean).
**4,080 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 chroma-from-luma prediction** (`src/av1_intra.cyr`):
  `av1_predict_chroma_from_luma` (7.11.5) forms chroma as
  `DC(chroma) + alpha·AC(luma)` — the reconstructed luma of the block is
  subsampled to the chroma grid (summed over the subsampling footprint,
  left-shifted to 3 fractional bits), its block mean subtracted to leave
  the AC, scaled by the signed CfL alpha with a 6-bit signed round
  (`Round2Signed`), and added onto the DC prediction already written by a
  prior `predict_intra(DC_PRED)`. Handles every subsampling mode
  (4:4:4 / 4:2:2 / 4:4:0 / 4:2:0) via the `subX`/`subY` footprint.
  `alpha` (CflAlphaU/V) and `MaxLumaW`/`MaxLumaH` are caller inputs until
  block/mode-info decode lands; the luma extent is clamped to the luma
  plane as an out-of-bounds backstop. 202 assertions (up from 172): the
  hand-computed 4:4:4 and 4:2:0 known answers (positive and negative
  alpha), the Clip1 saturation at both ends, the MaxLuma edge-replication
  clamp, and the zero-alpha / flat-luma identity invariants.

### Notes
- `drishti_version()` → 710. This completes the AV1 **intra prediction**
  layer (7.11.2 + 7.11.5); coefficient decode (with the default CDF
  tables) is the next milestone sub-bite toward first pixels.

## [0.7.9] - 2026-07-10

Adds AV1 recursive filter-intra prediction — the fifth milestone
sub-bite. Derived verbatim from spec 7.11.2.3 + the `Intra_Filter_Taps`
table, and cross-checked by a 4-agent adversarial spec review (clean).
**4,050 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 recursive filter-intra prediction** (`src/av1_intra.cyr`):
  `av1_intra_filter_intra` (7.11.2.3) filters the luma block in 4x2
  sub-blocks in raster order, each from 7 neighbours (the AboveRow /
  LeftCol edges plus already-predicted samples), driven by the
  `Intra_Filter_Taps[5][8][7]` table (lazy-init, all 280 taps transcribed
  verbatim; every position's row sums to 16, so a flat reference
  reproduces itself). Adds `av1_round2_signed` (Round2 for x≥0,
  −Round2(−x) for x<0 — spec section 4) over the arithmetic `av1_round2`.
  The `predict_intra` driver gains a `filter_intra_mode` (0..4) input and
  now routes `plane == 0 && use_filter_intra` here (previously
  `DR_ERR_UNSUPPORTED`); the filter-intra path uses the plain reference
  samples (no directional edge filter/upsample). 172 assertions (up from
  96): the hand-computed known answer, the flat-reference invariant for
  all five filter modes, the tap-table spot-checks + the sum-to-16
  invariant, and the `Round2Signed` sign/rounding cases.

### Notes
- `drishti_version()` → 709. Chroma-from-luma (7.11.5) is the remaining
  intra sub-bite before coefficient decode.

## [0.7.8] - 2026-07-10

Completes AV1 directional intra prediction — the fourth milestone
sub-bite. Derived from spec 7.11.2.4 + the intra edge machinery
(7.11.2.7-12), and cross-checked by a 4-agent adversarial spec review
(clean). **3,974 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 directional intra prediction** (`src/av1_intra.cyr`): the full
  `av1_intra_directional` (7.11.2.4) — all four angle quadrants
  (pAngle <90, 90-180 with the LeftCol fallback, >180, and the 90°/180°
  copies), the intra edge **filter corner** (7.11.2.7), **filter strength
  selection** (7.11.2.9), **upsample selection** (7.11.2.10), **edge
  upsample** (7.11.2.11), and **edge filter** (7.11.2.12), plus the
  `Dr_Intra_Derivative` and `Intra_Edge_Kernel` tables. The `predict_intra`
  driver now routes every directional mode here (the reference scratch
  gained -2 headroom for the edge upsample) and takes `enable_edge_filter`
  + `filter_type` inputs. The signed shift in the 90-180 quadrant uses the
  arithmetic `>>>`. 96 assertions (up from 48).

### Notes
- `drishti_version()` → 708. Filter-intra (7.11.2.3) and chroma-from-luma
  (7.11.5) remain later sub-bites.

## [0.7.7] - 2026-07-10

Adopt cyrius 6.4.46's new arithmetic-shift operator and retire the 0.7.5
workaround. **3,926 suite assertions + 1,140 fuzz assertions, all green.**

### Changed
- **Arithmetic right shift now uses the native `>>>`** (cyrius 6.4.46):
  the `dr_ashr` shim added in 0.7.5 is deleted, and its call sites — the
  inverse-transform `Round2` / WHT and `av1_read_global_param`'s
  `PrevGmParams` shift — use `x >>> n` directly. `>>` remains a LOGICAL
  shift (note: the reverse of JS/Java, because `>>` is load-bearing for
  crypto rotates upstream). The transform / global-motion known-answers
  are unchanged. Closes the upstream issue filed at 0.7.5.
- **Toolchain pin → 6.4.46** (`cyrius.cyml`), the minimum with `>>>`;
  resolves the pin-drift warning.

### Notes
- `drishti_version()` → 707.

## [0.7.6] - 2026-07-10

The third sub-bite of the AV1 intra still-picture decode milestone: intra
prediction — the non-directional modes and the exact vertical/horizontal
directional cases. Derived from spec 7.11.2, pinned by hand-computed
known-answers, and cross-checked by a 4-agent adversarial spec review
(clean). **3,927 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **AV1 intra prediction** (`src/av1_intra.cyr`, prefix `av1_`): the
  `predict_intra` driver (7.11.2.1) — reference-sample (AboveRow/LeftCol)
  construction from the reconstructed `DrFrame` with the availability /
  subsampling / edge-clamp rules and the corner sample — dispatching to
  DC (7.11.2.5), PAETH (basic, 7.11.2.2), SMOOTH / SMOOTH_V / SMOOTH_H
  (7.11.2.6, with the `Sm_Weights` tables), and the pAngle 90° / 180°
  vertical / horizontal directional copies, then writing the prediction
  back into the frame. 48 assertions.
- Deferred to later 0.7.x sub-bites (return `DR_ERR_UNSUPPORTED`): the
  angled directional modes + intra edge filter/upsample (7.11.2.7-12),
  the recursive filter-intra (7.11.2.3), and chroma-from-luma (7.11.5).

### Notes
- `drishti_version()` → 706; toolchain pin unchanged (`6.4.43`).

## [0.7.5] - 2026-07-10

A focused correctness fix. Cyrius's runtime `>>` is a LOGICAL (unsigned)
shift, so shifting a negative value logically corrupts it — surfaced
while building the inverse transform. **3,879 suite assertions + 1,140
fuzz assertions, all green.**

### Fixed
- **AV1 global-motion param decode** (`av1_read_global_param`, spec
  5.9.25): `PrevGmParams[ref][idx] >> precDiff` was a logical shift, but
  the reference value can be negative (the spec intends an arithmetic
  shift). This corrupted the decoded warp params for inter frames whose
  primary reference carries negative saved global-motion params — latent
  since 0.7.1 (dormant until inter global-motion compensation lands, but
  a real value bug). Now shifts through `dr_ashr`. Regression-tested: a
  zero subexp delta must recover a negative `PrevGmParams` exactly.

### Added
- **Core `dr_ashr`** (`src/bits.cyr`): arithmetic (sign-preserving) right
  shift = floor(x / 2^n), the shared helper for shifting signed values.
  `av1_itx`'s `Round2` / WHT and `av1_read_global_param` now route through
  it. An audit of every `>>` in the tree confirmed no other negative-
  operand shift is wrong (the rest are non-negative, or byte/bit
  extractions with `& mask` that make the shift kind irrelevant).

### Notes
- `drishti_version()` → 705; toolchain pin unchanged (`6.4.43`).

## [0.7.4] - 2026-07-10

The second sub-bite of the AV1 intra still-picture decode milestone: the
inverse transform block (spec 7.13). Transcribed verbatim from the spec
pseudocode, pinned by hand-computed known-answers, and cross-checked by a
5-agent adversarial spec review (clean). **3,862 suite assertions +
1,140 fuzz assertions, all green.**

### Added
- **AV1 inverse transform** (`src/av1_itx.cyr`, prefix `av1_`): the full
  inverse transform block — inverse DCT (sizes 4-64, the 31-step
  butterfly), inverse ADST (4/8/16), the identity transforms (4/8/16/32),
  the lossless Walsh-Hadamard, and the `av1_inverse_transform_2d` driver
  that routes each of the 16 PlaneTxTypes to the right row/column
  transform with the spec's 64-point zeroing, rectangular 2896 scaling,
  clamps, and rounding shifts. Includes the butterfly primitives
  (`cos128`/`sin128`/`brev`/B/H), `Round2`, and the `Cos128_Lookup` /
  `Tx_*_Log2` / `Transform_Row_Shift` tables. 160 assertions.

### Notes
- `drishti_version()` → 704; toolchain pin unchanged (`6.4.43`).
- Cyrius runtime `>>` is a LOGICAL shift (it does not sign-extend), so
  signed transform intermediates round through an explicit arithmetic
  shift (`av1_shr`); `Round2` and the WHT use it.

## [0.7.3] - 2026-07-10

The shared substrate for pixel output: a planar YUV frame-buffer type,
the first piece of the 0.7.x AV1 intra still-picture decode milestone (it
lands with the first decoder to emit pixels and is reused by every
family). **3,702 suite assertions + 1,140 fuzz assertions, all green.**

### Added
- **YUV planar-frame buffer** (`src/frame.cyr`, core prefix `dr_`): a
  `DrFrame` holding 1 (monochrome) or 3 (Y/U/V) planes of 16-bit samples
  — 8/10/12-bit share one representation — with per-plane subsampling
  (4:2:0 / 4:2:2 / 4:4:4, chroma dims via ceil) and an optional padding
  border so intra "above"/"left" neighbours (and later inter read-past)
  are addressable at negative coordinates. `dr_frame_new` (with a
  16384-per-dimension bomb guard), sample get/set, `dr_frame_fill`, and
  the reconstruction workhorse `dr_clip1` (Clip3 to the bit-depth range).
  73 assertions.

### Notes
- `drishti_version()` → 703; toolchain pin unchanged (`6.4.43`).

## [0.7.2] - 2026-07-10

The **0.7.x AV1 arc** continues with the entropy substrate: the
multi-symbol adaptive-CDF arithmetic (symbol) decoder (spec 8.2) that
every tile decode reads through, plus its paired encoder (the
encode-lane seed). Encoder-independent known-answers pin the decoder to
the spec; encode→decode round-trips (bit-exact CDF adaptation on both
sides) prove the encoder is its exact inverse; a 5-agent adversarial
spec review came back clean. **3,629 suite assertions + 1,140 fuzz
assertions, all green.**

### Added
- **AV1 symbol coder** (`src/av1_symbol.cyr`, prefix `av1_`): the daala/
  msac-lineage multi-symbol range coder. DECODER (spec 8.2) — `init_symbol`
  (SymbolValue/Range/MaxBits), `read_symbol` (the multi-symbol decode +
  in-place CDF adaptation, `EC_PROB_SHIFT`/`EC_MIN_PROB`), `read_bool`,
  `read_literal`, `exit_symbol` — over an `Av1SymDec` reading a partition
  through the core MSB-first bitreader. ENCODER — the exact inverse
  (`u=U(R,s-1)`, `v=U(R,s)`, `low+=R-u`, `rng=u-v`) with the daala
  normalization + carry flush (cross-checked against rav1e `src/ec.rs`),
  over an `Av1SymEnc`; the two share one CDF-adaptation routine so they
  stay bit-for-bit in lockstep. 280 assertions.
- **Core `dr_br_skip`** (`src/bits.cyr`): forward bit-skip that (unlike
  `dr_br_read_bits`) accepts n > 32, bounds-checked — used by
  `exit_symbol` to advance over trailing bits.

### Notes
- `drishti_version()` → 702; toolchain pin unchanged (`6.4.43`).
- Symbol-decoder fuzz-corpus expansion (random bytes / CDFs) is folded
  into the 0.11.x audit arc; this cut relies on the round-trip,
  known-answer, and truncation-padding tests plus the spec review.

## [0.7.1] - 2026-07-10

The **0.7.x AV1 arc** opens: the full uncompressed frame header (spec
5.9.2) for every frame type — key / inter / intra-only / switch /
show_existing — parsed cursor-true, plus the reference-frame state
machine. Spec-derived and adversarially reviewed (a 12-agent
field-by-field cross-check against the AV1 spec markdown found and fixed
one tile-count heap-overflow). **3,349 suite assertions + 1,140 fuzz
assertions, all green** (up from 2,220 + 1,140).

### Added
- **AV1 frame header** (`src/av1_frame.cyr`, prefix `av1_`): the complete
  `uncompressed_header()` (5.9.2) — the frame-type / show / error-
  resilient prologue, screen-content + integer-mv gating, order hints,
  frame-size overrides + superres (5.9.5–5.9.9), interpolation filter,
  loop-filter / quantization / segmentation / delta-Q / delta-LF /
  tile-info (5.9.3 tile_log2 + `ns()`) / CDEF / loop-restoration /
  TX-mode / reference-mode / skip-mode / global-motion (subexp decode
  5.9.25–5.9.29) / film-grain (5.9.30) params — cursor-true for key,
  inter, intra-only, switch, and show_existing frames. Emits an
  `Av1FrameHeader` record with a `CodedLossless` / `AllLossless`
  derivation via `get_qindex` (7.12.2). 134 assertions.
- **AV1 reference-frame state machine**: `set_frame_refs` (7.8),
  `frame_size_with_refs`, `mark_ref_frames`, and the reference frame
  update (7.20) over an eight-slot `Av1RefState` tracking RefValid /
  RefOrderHint / RefFrameId / Ref{Upscaled,Frame,Render}{Width,Height} /
  RefFrameType / SavedGmParams — the geometry and order hints the header
  reads back on later frames.
- **Full-fidelity `Av1Seq` growth** (`src/av1_seq.cyr`): the sequence
  header now captures every field the frame header consults (OrderHintBits,
  the `seq_force_*` SELECT defaults, frame-id lengths,
  `use_128x128_superblock`, the `enable_*` tool flags, decoder-model
  field lengths, subsampling / NumPlanes / separate_uv_delta_q, per-op
  operating-point idc + decoder-model flags) — not just the 0.7.0
  summary set. ABI-stable for the original seven accessors.
- **Core `su(n)` / `ns(n)` descriptors** (`src/bits.cyr`): the AV1 signed
  (4.10.6) and non-symmetric (4.10.7) bit descriptors — read and write —
  plus `FloorLog2`, with exhaustive round-trip tests.

### Security
- **Tile-count bound** (MAX_TILE_COLS / MAX_TILE_ROWS): the non-uniform
  `tile_info` loop is capped so a hostile stream of one-superblock tiles
  cannot overrun the fixed `MiColStarts` / `MiRowStarts` arrays — found by
  the adversarial spec review, rejected with `AV1_ERR_BAD_FRAME`, and
  covered by a regression vector.

### Notes
- `drishti_version()` → 701; toolchain pin unchanged (`6.4.43`).

## [0.7.0] - 2026-07-10

The first cut — one repo, four codec families as flat `[lib]` modules
over a shared core (the shravan model — [ADR 0001](docs/adr/0001-one-repo-module-per-codec.md)
records the collapse of the five planned `drishti-*` repos into this
one, and the merge of the AV1 decode and encode charters). Every
family's bitstream/container/header layer, spec-derived and
adversarially tested: **2,220 suite assertions + 1,140 fuzz assertions,
all green**; `dist/drishti.cyr` verified via a consumer-style build.

> **Versioned at 0.7.0** (not 0.1.0): the shared substrate + all four
> families' full bitstream/container/header surface is substantial and
> already hardened — "almost ready for v1, but not quite." The
> remaining distance is the per-codec decode/encode completion arcs
> (0.7.x AV1 → 0.8.x H.264 → 0.9.x H.265 → 0.10.x VP8/VP9), then an
> audit arc (0.11.x) and a freeze/documentation arc (0.12.x) before the
> 1.0.0 close-out. See [`docs/development/roadmap.md`](docs/development/roadmap.md).

### Added
- **Core** (`src/drishti.cyr`, `src/bits.cyr`, `src/ivf.cyr`, prefix `dr_`):
  error record + per-family error-code bands + format sniff (IVF fourcc
  / Annex-B / unknown); MSB-first bitreader with sticky-error
  discipline; leb128 read/write (AV1 4.10.5 conformance bounds), uvlc
  (4.10.3), exp-Golomb ue/se read (H.264 9.1 / H.265 9.2); bit writer
  with ue/se/leb128 write — the encode-lane seed; IVF container
  read/write (AV01/VP80/VP90); external sticky-latch seam
  `dr_br_set_err` / `dr_bw_set_err` for family modules.
- **AV1** (`src/av1_obu.cyr`, `src/av1_seq.cyr`, prefix `av1_`): OBU
  header parse (spec 5.3.2/5.3.3, forbidden-bit rejection), OBU buffer
  walk, `av1_obu_write_header` encode seed; sequence_header_obu parse
  (5.5.1/5.5.2) on both the reduced-still-picture and full
  operating-points paths → {profile, dims, bitdepth 8/10/12, mono,
  still}. 185 assertions.
- **H.264/AVC** (`src/h264_nal.cyr`, `src/h264_ps.cyr`, prefix
  `h264_`): Annex-B scan (3-/4-byte start codes, zero_byte
  attribution), NAL header parse (Table 7-1), emulation-prevention
  both directions (RBSP strip + EPB insert, round-trip proven), Annex-B
  composer (encode seed); full SPS parse (7.3.2.1.1 incl. High-profile
  branch + cropped display dims) + minimal PPS. 326 assertions.
- **H.265/HEVC** (`src/h265_nal.cyr`, `src/h265_ps.cyr`, prefix
  `h265_`, decode-only charter): strict Annex-B scan (B.2.2), two-byte
  NAL header (7.3.1.2) + VCL/IRAP/IDR predicates, RBSP extraction,
  profile_tier_level (7.3.3), VPS/SPS/PPS with crop math (Table 6-1)
  and an A.4.2 dimension-bomb guard. 276 assertions.
- **VP8/VP9** (`src/vpx_bool.cyr`, `src/vp8.cyr`, `src/vp9.cyr`,
  prefixes `vbool_`/`vp8_`/`vp9_`): the RFC 6386 7.3 boolean
  arithmetic coder — decoder AND encoder with
  carry-at-renormalization, bounds-hardened (the RFC reference reads
  past the buffer; this port latches sticky `DR_ERR_TRUNCATED`); VP8
  frame framing (9.1) with validated builder + byte-exact writer; VP9
  uncompressed header (6.2-6.2.4) incl. the show_existing_frame
  short-circuit and the RGB-in-profile-0/2 rejection. 287 assertions
  incl. two hand-computed encoder known-answer vectors.
- Smoke program exercising one real operation per family; fuzz harness
  (1,140 assertions: exhaustive IVF header mutation, hostile frame-size
  fields, every truncation prefix, random-garbage buffers through
  reader + all VLCs); bitreader/VLC benchmarks; Makefile
  (build/test/fuzz/bench/dist/lint gates); docs tree (roadmap with
  per-family phase plans, sources citation index, ADR 0001,
  getting-started guide).

### Notes
- Toolchain pin `6.4.43`; scaffolded via `cyrius init --lib`.
- Benchmarks (64 KiB inputs, 20 iters): `dr_br_read_bit` ×524,288 in
  ~3.7 ms; `dr_br_read_bits(7)` ×74,898 in ~4.4 ms; `dr_ue_read` drain
  of 64 KiB random in ~6.5 ms.
