#!/usr/bin/env bash
# drishti conformance gate (Phase E1) — decode AV1 streams drishti did NOT produce
# and compare the pixels against an INDEPENDENT decoder.
#
# WHY THIS EXISTS: every other gate in this repo round-trips drishti's own bitstream
# writer into drishti's own decoder, or compares against an oracle transcribed from
# the same spec reading as the implementation. Both sides then share any misreading,
# so the test passes while the pixels are wrong. This gate breaks that: libaom
# encodes the stream and libaom decodes the reference, so drishti has to match a
# bitstream and an output it had no hand in creating.
#
# A CASE THAT DID NOT RUN IS NOT A PASS (0.8.2). Every case below ends in exactly one of
# three states, and the summary counts all three:
#   matched / known-gap / REGRESSED   — it ran, fresh, and was scored;
#   skipped                           — it could not run here (no libaom, no network);
#   and a case that tried to run but could not be judged (a missing committed fixture, an
#   encoder or reference decoder that produced nothing, a reference with the wrong frame
#   count) is REGRESSED, because a gate that cannot judge has not passed.
# Nothing is ever scored from a previous run's artifacts: every stream, reference and
# output a case reads is deleted before that case produces it.
#
# EXIT CODES: 0 = every case ran and matched; 1 = a regression (or an unjudgeable case);
# 2 = no regression, but at least one case, or dav1d's word on one, was SKIPPED. The committed
# tests/repro/*.ivf cases run anywhere; the generated + published corpus needs aomenc/aomdec/ffmpeg
# and dav1d on PATH (and the network for the published vectors, once). On a machine without them, opt
# in to a partial run explicitly with CONFORMANCE_ALLOW_SKIP=1 (exit 0, still printed as INCOMPLETE;
# 2 all the same when every case was skipped).
# CONFORMANCE_STRICT=1 is accepted and is now the default behaviour.
#
# Usage: scripts/conformance.sh                       (generate corpus + run)
#        CONFORMANCE_KEEP=1 scripts/...               (keep the generated corpus for inspection)
#        CONFORMANCE_ALLOW_SKIP=1 scripts/...         (accept a partial run, e.g. no libaom)

set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
WORK="${CONFORMANCE_WORK:-build/conformance}"
FRAME_LIMIT=5
# The generated corpus geometry, derived ONCE. The per-frame raw I420 size used to be a
# magic 6144 in check(); it is CORPUS_FRAME now, so changing the corpus dims cannot leave
# the frame slicer silently reading the wrong offsets.
CORPUS_W=64; CORPUS_H=64
CORPUS_Y=$(( CORPUS_W * CORPUS_H ))
CORPUS_C=$(( (CORPUS_W / 2) * (CORPUS_H / 2) ))
CORPUS_FRAME=$(( CORPUS_Y + (2 * CORPUS_C) ))

# EVERY case that needs libaom, declared once. The skip path counts these lists, so a case
# added below cannot run on one machine and silently vanish from the count on another.
GEN_CASES="kf_only seq_filters seq_nofilt"
ODDMI_CASES="160x136:64 160x136:128 288x152:64 288x152:128"
# odd-MI INTER frames (0.8.3), oddmii_WxH_sbS_lagL_cC, 12 frames, every frame hard: MiRows % 4 == 2 and/or
# MiCols % 4 == 2 at both superblock sizes. 264x176 is the WIDTH axis alone (MiRows % 4 == 0).
ODDMII_CASES="oddmii_136x136_sb64_lag19_c6 oddmii_136x136_sb128_lag19_c6 oddmii_200x104_sb64_lag19_c6 \
oddmii_264x152_sb128_lag0_c4 oddmii_264x176_sb128_lag19_c6 oddmii_328x200_sb128_lag19_c8"
SB_CASES="64 128"
# kind_WxH_sbN: dqlf = delta_q + delta_lf, dqonly = delta_q alone (0.8.2).
DELTA_CASES="dqlf_352x288_sb64 dqlf_352x288_sb128 dqonly_352x288_sb64"
# mixed lossless / lossy segments, WxH_sbN (0.8.2).
LL_CASES="ll_352x288_sb64 ll_352x288_sb128 ll_160x136_sb64"
# segmentation on INTER frames, seg_aqA_cqQ_fF at 352x288 sb64 (0.8.2): variance / complexity AQ, whose
# later frames COPY the map and inherit the feature data (update_map 0, update_data 0).
SEGI_CASES="seg_aq1_cq1_f6 seg_aq2_cq20_f6"
# TEMPORAL segmentation, tseg_WxH_bKBPS_cCPU (0.8.2): realtime cyclic-refresh AQ, 9 frames, at least one
# with segmentation_temporal_update = 1 (the seg_id_predicted read against PrevSegmentIds).
TSEG_CASES="tseg_352x288_b150_c8 tseg_160x136_b400_c8 tseg_200x104_b150_c9"
# OTHER ENCODERS, judged against aomdec (+ the dav1d guard) like every other case (0.8.2). libaom's AQ never
# inherits a non-trivial segmentation: its copied maps carry no features. rav1e does — every inter frame
# inherits the keyframe's ALT_Q features through update_data 0 — so it is the external witness for
# load_previous. SVT-AV1's variance AQ re-codes its features on inter frames with a primary reference.
# QUANTIZER MATRICES (0.8.4; held as clean REJECTS 0.8.2 - 0.8.3), KIND_WxH, every frame hard. qm15 signals
# matrices at the flat level 15 (no matrix applies); qmon is libaom's default levels; qm0 the steepest level only;
# qmall levels 0..14 over a 128-SB GOP; qmll a mixed-lossless keyframe (the lossless segments drop to level 15);
# qmiq libaom --tune=iq, whose chroma levels differ from luma; qm444 the same at 4:4:4; qmb10 / qmb12 high bit
# depth; qmmono one plane; qmscr screen content (palette, identity / 1D transforms — which are flat); qmrt
# realtime; qmai all-intra; svtqm SVT-AV1 with a separate chroma level range. Each case's qm_property guard proves
# a matrix applied, plus the property the case exists for.
QM_CASES="qm15_176x144 qmon_176x144 qm0_176x144 qmall_352x288 qmll_352x288 qmiq_176x144 qm444_176x144 \
qmb10_176x144 qmb12_176x144 qmmono_176x144 qmscr_176x144 qmrt_176x144 qmai_176x144 svtqm_176x144"
# FILM GRAIN (0.8.4; before it, grain streams decoded GRAIN-FREE without a word — 0/10 on both published grain
# vectors), KIND_WxH, every frame hard against aomdec, whose default output applies the grain (dav1d's too). fgtN =
# libaom's --film-grain-test=N parameter set N (1..16: AR lags 0-3, chroma from luma, overlap, restricted-range
# clipping, scaling shifts), at the default lag so hidden frames come back through show_existing_frame with their
# saved grain — except 5 / 9 / 11, which re-use a reference's parameters (update_grain 0) and run at lag 0. fgb10 /
# fgb12 / fg444 / fg422 / fgmono the formats and depths; fgsr grain on superres output; fgrs on resized frames;
# fgsvt SVT-AV1 --film-grain; fgrav rav1e --photon-noise; fgid / fgbt clip_to_restricted_range on saturated 4:4:4
# testsrc2 chroma (up to 240) with matrix_coefficients MC_IDENTITY (chroma clips at luma's 235) and BT.709 (at 240).
# Each case's grain_property guard proves grain applied, plus the property the case exists for.
FG_CASES="fgt1_176x144 fgt2_176x144 fgt3_176x144 fgt4_176x144 fgt5_176x144 fgt6_176x144 fgt7_176x144 fgt8_176x144 \
fgt9_176x144 fgt10_176x144 fgt11_176x144 fgt12_176x144 fgt13_176x144 fgt14_176x144 fgt15_176x144 fgt16_176x144 \
fgb10_176x144 fgb12_176x144 fg444_176x144 fg422_176x144 fgmono_176x144 fgsr_352x288 fgrs_352x288 fgsvt_176x144 \
fgrav_176x144 fgid_176x144 fgbt_176x144"
# INTRA BLOCK COPY (0.8.4; REJECTED before), KIND_WxH, every frame hard: libaom screen-content keyframes
# (`--tune-content=screen --enable-intrabc=1`, testsrc2) at the presets that keep intrabc (cpu-used 0..2; it drops at
# 3). Counted with libaom's inspect when the cases were written, the intrabc MI cells per frame run from 8 (4:4:4) to
# over 1,200: ibc / ibc0 the base, ibcodd* odd sizes (the MI-grid read extent), ibc444 / ibc422 / ibcb10 / ibcb12 /
# ibcmono every format and depth, ibcll lossless, ibc128 128x128 superblocks (gradient 6), ibctile four tiles (the
# vector stays in its tile), ibcaq segmentation, ibcgop intrabc keyframes between inter frames. Each case's
# ibc_property guard proves allow_intrabc, plus the property the case exists for.
# LARGE SCALE TILE (0.8.4), lst_WxH_LFWxLFH_bsB: libaom's lightfield tools (built from the libaom checkout in ref/:
# make -C ref/aom-build lightfield_encoder lightfield_bitstream_parsing lightfield_tile_list_decoder) on a W x H light
# field of LFW x LFH mandelbrot views grouped in B x B blocks (one anchor each, >= 4: the tools refuse fewer), and four
# seeded random tile lists of 1..64 entries — out of order, repeated tile windows, every anchor. Scored per anchor and
# per tile list against lightfield_tile_list_decoder's YUV1D output. Skipped (counted) when the tools are not built.
LST_CASES="lst_256x256_4x4_2 lst_384x256_3x3_2 lst_320x192_6x6_2 lst_512x320_4x4_2 lst_448x192_3x2_1"
# SCALABILITY (0.8.4), svcLM[bD]_WxH: libaom's examples/svc_encoder_rtc in layering mode LM (1 = L1T2, 2 = L1T3,
# 5 = L2T1, 6 = L3T1, 7 = L2T3, 8 = L3T3), 12 frames of mandelbrot at bit depth D (default 8), decoded at EVERY
# operating point its sequence header lists (build/conformance-input.op) and judged in two packings:
#  - merged into temporal units by ffmpeg's av1_frame_merge (the payload bytes are checked unchanged): one frame per
#    unit, the highest spatial layer in the operating point — aomdec --oppoint, dav1d --oppoint --alllayers 0;
#  - as written, one IVF frame per layer packet: one frame per packet — dav1d --alllayers 1.
# Every output frame is hard against aomdec, paired by the unit it came from; a unit aomdec shows nothing for must
# show nothing in drishti. svc_property requires extension headers on every frame OBU, the layer counts the mode
# promises, and at every operating point but the first a present layer outside it (else nothing would drop).
SVC_CASES="svc1_320x240 svc2_320x240 svc5_320x240 svc6_320x240 svc7_320x240 svc8_320x240 svc7_350x198 \
svc5b10_320x240"
# The published SVC vectors' operating points past the first (whose frames PUBLISHED scores against libaom's md5s),
# name:last_operating_point, judged like a merged SVC_CASES stream. libaom codes their base layer with NO extension
# header, which 5.3.1 never drops — but no stream can witness that clause: an OBU without the header reads as
# temporal_id = spatial_id = 0, and every operating point holds the base layer, so the bit test keeps it too (a gate
# mutant dropping extension-less OBUs survives here; tests/av1_oppoint.tcyr's sweep kills it).
SVC_PUBLISHED_OPS="av1-1-b8-22-svc-L1T2:1 av1-1-b8-22-svc-L2T1-2:1 av1-1-b8-22-svc-L2T2-2:3"
# INVALID STREAMS (0.8.5): libaom's own fuzz / crash corpus, the 23 streams of test/invalid_file_test.cc
# (kAV1InvalidFileTests, libaom 3.15.3), each with the .res file that test reads (libaom's expected result per input
# unit; name:res-suffix where it is not ".res"). See invcase for what is checked.
INVALID_CASES="invalid-bug-1814 invalid-chromium-906381 invalid-google-142530197 invalid-google-142530197-1 \
invalid-oss-fuzz-9463:res.2 invalid-oss-fuzz-9720 invalid-oss-fuzz-10389:res.4 invalid-oss-fuzz-11523:res.2 \
invalid-oss-fuzz-15363 invalid-oss-fuzz-16437:res.2 invalid-oss-fuzz-24706 invalid-oss-fuzz-9288 invalid-oss-fuzz-9482 \
invalid-oss-fuzz-10061 invalid-oss-fuzz-10117-mc-buf-use-highbd invalid-oss-fuzz-10227 invalid-oss-fuzz-10555 \
invalid-oss-fuzz-10705 invalid-oss-fuzz-10723:res.2 invalid-oss-fuzz-10779 invalid-oss-fuzz-11477 \
invalid-oss-fuzz-11479:res.2 invalid-oss-fuzz-33030"
# Where libaom and dav1d DISAGREE and drishti sides with dav1d, dav1d is the reference: invalid-oss-fuzz-10779 ends in
# an OBU with obu_has_size_field = 0, which libaom refuses outright ("section 5 obu streams must have obu_size field
# set", AOM_CODEC_UNSUP_BITSTREAM) and dav1d, like drishti, reads as running to the end of the unit (5.3.1); the
# unit's frame is then decoded bit-exact by both.
INVALID_DAV1D_REF="invalid-oss-fuzz-10779"
# Units drishti shows differently from libaom AND dav1d, as name:unit, each with its verified cause. A listed unit
# that now matches fails the gate, so this list cannot go stale. Empty since 0.8.5 bite 4. Retired:
#  - invalid-oss-fuzz-10117-mc-buf-use-highbd:1 (bite 3): a 2-wide superres frame, now given the Min(16,
#    UpscaledWidth) floor libaom and dav1d use;
#  - invalid-oss-fuzz-10227:1 (bite 4): a tile ending in ~12.7 KB of non-zero "padding", now refused by the full 8.2.4
#    exit process (trailing bit + zero padding), as libaom (check_trailing_bits_after_symbol_coder) and dav1d refuse.
INVALID_XFAIL_UNITS=""
IBC_CASES="ibc_352x288 ibc0_352x288 ibcodd_349x197 ibcodd_173x101 ibc444_176x144 ibc422_352x288 ibcb10_352x288 \
ibcb12_352x288 ibcmono_352x288 ibcll_352x288 ibc128_352x288 ibctile_640x360 ibcaq_352x288 ibcgop_352x288"
# CROSS-FRAME CDF SAVE (0.8.2), name_WxH: multi-tile streams whose adapting frames save tile
# context_update_tile_id != 0 (libaom names its LARGEST tile), and frame-parallel streams that adapt inside the
# frame but save the INITIAL context (disable_frame_end_update_cdf 1). Every case also has a later frame
# inheriting those CDFs (primary_ref_frame != NONE) — the only place a wrong save shows.
CDF_CASES="mt2c_352x288 mt2x2_640x360 mt2csb128_640x360 mt4crt_640x360 fp_352x288 fp2c_352x288"
# PALETTE (0.8.2), kind_WxH: the STOCK case first — default aomenc settings on ordinary content, where libaom's
# screen-content detector turns allow_screen_content_tools on — then explicit screen tuning on synthetic content
# (chroma palettes, delta-coded V colours, palettes inside inter frames). intrabc stays off: it is roadmap 0.8.4.
PAL_CASES="palstock_640x360 palscreen_320x240 palbars_320x240"
RAV1E_CASES="rav1e_352x288_s6_q100"
SVT_CASES="svt_352x288_p8_crf35"
# SVT-AV1 OPEN GOP (0.8.3): `--irefresh-type 1` codes each GOP start as a hidden INTRA_ONLY frame (frame_type 2)
# shown later through show_existing_frame — the only intra-only frames in the gate. (It is not a show_existing KEY,
# the full 7.21 reload, which no encoder tried emits; that path stays unit-witnessed.)
SVTOPEN_CASES="svtopen_176x144"
# LONG GOPs (0.8.3), kind_WxH, every frame hard: real reference patterns, which need far more frames than the 9
# the harness could decode before it streamed. Each case PROVES its property through vector-probe first (see
# gop_property): the default and 2-pass GOPs show hidden frames, show_existing_frame and a refresh of every one of
# the eight slots; the others show what their flag exists for (repeated keyframes, error-resilient inter frames,
# SWITCH frames, no order hints, no motion-field MVs, the realtime pattern).
GOP_CASES="gopdef_176x144 goplag35_176x144 gop2pass_176x144 gopkf_176x144 goprt_176x144 goperr_176x144 \
gopsf_176x144 gopnoord_176x144 gopnomfmv_176x144 gopc0_176x144"
# SUPERRES (0.8.3), kind_WxH, every frame hard. Each stream must show superres frames whose downscaled width is
# NOT a multiple of 8 — the frames with overhang columns, which 7.16's MI-grid tap clamp reads (see sr_property).
SR_CASES="srfix_352x288 srrand_352x288 srsb128_352x288 srodd_175x99 srtiles_640x360 srrt_352x288 srlr_197x113 \
srresize_352x288"
# SUPERRES AT SMALL WIDTHS (0.8.5), srmin_WxH[_dD][_b10][_eq|_rand], every frame hard: libaom superres encodes whose
# downscaled width the Min(16, UpscaledWidth) floor decides (5.9.8 + Annex A, as libaom and dav1d compute it; see
# av1_superres_downscaled_width). Denominator D (default 16); _eq frames come out as wide as their upscaled width
# (UpscaledWidth <= 16), which libaom and dav1d then do NOT upscale (av1_fh_superres_scaled); _rand uses random
# denominators. Every case failed on the 0.8.5-bite-2 decoder (the bare formula; 24x24 matched only its keyframe,
# 16x16 refused its superres frames). srmin_property proves the floor bites (and, for _eq, equal widths).
SRMIN_CASES="srmin_24x24 srmin_30x40 srmin_17x9 srmin_20x18_d12 srmin_24x24_b10 srmin_16x16_eq srmin_12x12_eq \
srmin_8x16_d9_eq srmin_16x16_b10_eq srmin_28x28_rand"
# THE FULL PUBLISHED CORPUS (0.8.5): every AV1 vector libaom's test/test_vectors.cc lists (kAV1TestVectors,
# libaom 3.15.3) — 240 .ivf here plus the 2 .mkv in PUBLISHED_MKV. The quantizer and size families are generated
# from libaom's naming (quantizer 00..63 at 8 and 10 bits; sizes WxH over {16,18,32,34,64,66} and over
# {196,198,200,202,208,210,224,226}), checked equal to that list when 0.8.5 gated them; PUBLISHED_COUNT guards it.
PUBLISHED="$(for b in b8 b10; do for q in $(seq -w 0 63); do printf 'av1-1-%s-00-quantizer-%s ' "$b" "$q"; done; done
    for s in "16 18 32 34 64 66" "196 198 200 202 208 210 224 226"; do
        for w in $s; do for h in $s; do printf 'av1-1-b8-01-size-%sx%s ' "$w" "$h"; done; done
    done) \
av1-1-b8-02-allintra av1-1-b8-04-cdfupdate av1-1-b8-05-mv av1-1-b8-06-mfmv \
av1-1-b8-16-intra_only-intrabc-extreme-dv av1-1-b8-22-svc-L1T2 av1-1-b8-22-svc-L2T1-2 av1-1-b8-22-svc-L2T2-2 \
av1-1-b8-23-film_grain-50 av1-1-b10-23-film_grain-50 av1-1-b8-24-monochrome av1-1-b10-24-monochrome"
PUBLISHED_COUNT=240
# The steps a whole run has (CONFORMANCE_LIST=1 lists them; the section lines are not steps): a case that quietly stops
# existing would otherwise leave a run that still says every case ran (0.9.8). Change it with the cases.
CONF_STEPS=944
# HIGH BIT DEPTH (0.8.3), kind_WxH, every frame hard. bNN = libaom at NN bits (4:2:0 / 4:4:4 / 4:2:2 / mono, superres +
# LR, random resize at cpu-used 2, cpu-used 0, screen content, 128-SB, realtime, LOSSLESS, near-lossless quality);
# r12* = rav1e, because libaom's aomenc cannot produce 12-bit 4:4:4 or 4:2:2. Each stream proves its bit depth and
# format through vector-probe, plus the property its tool needs (see bd_property).
BD_CASES="b10_176x144 b10444_176x144 b10422_176x144 b10mono_176x144 b10sr_352x288 b10rs_176x144 b10c0_176x144 \
b10scr_320x240 b10sb128_352x288 b10rt_176x144 b10ll_176x144 b10hiq_176x144 b12_176x144 b12mono_176x144 \
b12sr_352x288 b12c0_176x144 b12ll_176x144 r12444_176x144 r12422_176x144"
# CHROMA FORMATS (0.8.3), kind_WxH, every frame hard: monochrome, 4:4:4 (profile 1) and 4:2:2 (profile 2), over
# GOPs, realtime, screen content (chroma palettes), superres + loop restoration, 128-SB and an odd-MI geometry. Each
# stream PROVES its format through vector-probe (num_planes / subsampling), and the restoration cases prove a
# CHROMA plane was restored (lr_type_u/v), not just luma. 4:2:0 is covered by every other section.
FMT_CASES="fmtmono_176x144 fmt444_176x144 fmt422_176x144 fmtmonort_176x144 fmt444rt_176x144 fmt422rt_176x144 \
fmt444scr_320x240 fmt422scr_320x240 fmtmonosr_352x288 fmt444sr_352x288 fmt422sr_352x288 fmt444sb128_352x288 \
fmt422oddmi_136x136"
# THE DIMENSION SWEEP (0.8.3), every frame hard. dim_WxH_sbS: frame sizes from 1x1 up, none a multiple of 8 on both
# axes unless the point is the tiny size itself, at both superblock sizes, each proved by the probe to code exactly
# W x H. rs*: SCALED REFERENCES (--resize-mode), every fixed denominator class, both directions at the 2x limit,
# random sizes with 128-SB / tiles / lookahead / realtime / the slower preset whose edge OBMC blocks exposed the
# visible-plane overlap trim; each proved to change frame size.
DIM_CASES="dim_1x1_sb64 dim_2x2_sb64 dim_3x5_sb64 dim_1x64_sb64 dim_64x1_sb64 dim_8x8_sb64 dim_9x9_sb64 \
dim_33x17_sb64 dim_65x47_sb64 dim_127x129_sb64 dim_175x143_sb64 dim_257x31_sb64 dim_3x5_sb128 dim_129x127_sb128 \
dim_199x113_sb128 dim_31x257_sb128"
RS_CASES="rsfix9_197x113 rsfix12_197x113 rsfix16_197x113 rsup2x_176x144 rsdown2x_176x144 rsrand128_352x288 \
rsrandtiles_640x360 rsrandc2_176x144 rsrandlag_176x144 rsrandrt_176x144"
# libaom's published RESIZE vectors ship as .mkv; they are remuxed losslessly (ffmpeg -c copy) to IVF for the harness
# and scored on every frame like the IVF ones.
PUBLISHED_MKV="av1-1-b8-03-sizeup av1-1-b8-03-sizedown"

pass=0; fail=0; xfail=0; skip=0; skipped_names=""

# ---- THE CASE RUNNER (0.8.10): a filter, a listing, and N cases at a time ----
# Every case is started through C (a case: its own process, beside the others), M (a step this shell runs, in order:
# it carries state from step to step, as the OOM sweep's site count does) or B (a case that waits for every case
# before it: the header writers' "generated this run" group reads their streams). A case's NAME is its function
# and arguments, as CONFORMANCE_LIST=1 prints them (one per line, under the section lines, running nothing; with
# CONFORMANCE_ONLY, the ones it would run).
#   CONFORMANCE_ONLY=<ERE>  only the cases whose name matches run, and the summary counts only them;
#   CONFORMANCE_JOBS=N      N cases at a time (default: the core count); 1 runs every case in this shell, in order,
#                           as the gate always did.
# Cases run side by side in directories of their own: every case reads and writes the harness programs' fixed paths
# (build/conformance-input.ivf, build/enc-input.yuv, build/enc-out.ivf, ...) relative to its working directory, so
# case K runs in $WORK/par/cK: its own build/ (the harness programs and the vector cache linked in) and its own
# $WORK (build/conformance there), the repository's other top-level entries linked. A case's output goes to a file of
# its own and is printed in the script's order as the cases before it finish, its counts added then: a parallel run
# prints what a serial run prints. Cases share one thing: rdcase reuses an earlier case's RD curve (files in
# $CONF_MEMO), so a case waits for the case computing a curve it reuses (conf_rd_deps). A timeout is a hang guard,
# not a speed bar, and N cases at a time run each one slower: in a parallel run every timeout is CONF_TMUL times longer.
CONF_ONLY="${CONFORMANCE_ONLY:-}"
CONF_LIST="${CONFORMANCE_LIST:-0}"
CONF_JOBS="${CONFORMANCE_JOBS:-$(nproc 2>/dev/null || echo 1)}"
case "$CONF_JOBS" in '' | *[!0-9]* | 0) echo "conformance: CONFORMANCE_JOBS must be a positive integer"; exit 1 ;; esac
[[ x =~ $CONF_ONLY ]] 2>/dev/null; [ $? -eq 2 ] && { echo "conformance: CONFORMANCE_ONLY is not an extended regex"; exit 1; }
[ "$CONF_LIST" = 1 ] && CONF_JOBS=1
CONF_TMUL=1; [ "$CONF_JOBS" -gt 1 ] && CONF_TMUL=3
CONF_WINDOW=$((CONF_JOBS * 8))   # cases started and not finished, most of them waiting for a curve or a token
CONF_SEQ=0; CONF_FLUSHED=0; CONF_DEPS=""; CONF_NRUN=0; CONF_KIND=job
declare -A CONF_PIDS=() CONF_RD_OWNER=() CONF_NAMES=()
conf_match() { [ -z "$CONF_ONLY" ] || [[ "$*" =~ $CONF_ONLY ]]; }
C() { conf_step job "$@"; }
M() { conf_step main "$@"; }
B() { conf_step barrier "$@"; }
# a step run, and held to have judged something: one that counts nothing, neither a match nor a failure nor a skip (an
# md5 file emptied, a list gone empty), would pass unseen (0.9.8)
conf_run() { # fn args...
    local before=$((pass + fail + xfail + skip))
    "$@"
    [ $((pass + fail + xfail + skip)) -ne "$before" ] && return 0
    echo "  $*: REGRESSED (it judged nothing)"; fail=$((fail+1))
}
conf_step() { # kind fn args...
    local kind="$1"; shift
    conf_match "$*" || return 0
    if [ "$CONF_LIST" = 1 ]; then echo "$*"; return 0; fi
    CONF_NRUN=$((CONF_NRUN + 1))
    if [ "$CONF_JOBS" -eq 1 ]; then conf_run "$@"; return 0; fi
    case "$kind" in
        job | barrier) CONF_KIND=$kind; conf_spawn "$@" ;;
        *) conf_run "$@" ;;
    esac
    return 0
}
# The parallel run's plumbing, set up once the harness programs are built: this shell's own output goes to numbered
# files too (segment 0, then one after each case), fd 3 / 4 keep the real stdout / stderr, fd 9 holds the tokens.
conf_parallel_start() {
    CONF_PAR="$(cd "$WORK" && pwd)/par"
    CONF_OUT="$CONF_PAR/out"
    rm -rf "${CONF_PAR:?}"; mkdir -p "$CONF_OUT" || { echo "conformance: $CONF_OUT could not be made"; exit 1; }
    mkfifo "$CONF_PAR/tokens" && exec 9<>"$CONF_PAR/tokens" && rm -f "$CONF_PAR/tokens" \
        || { echo "conformance: the token pipe could not be made"; exit 1; }
    local i; for ((i = 0; i < CONF_JOBS; i++)); do echo >&9; done
    trap conf_abort INT TERM
    exec 3>&1 4>&2
    exec > "$CONF_OUT/0" 2>&1
}
conf_abort() { trap '' INT TERM; kill -TERM 0 2>/dev/null; exit 130; }
# the cases computing a curve rdcase spec $1 (case $2) reuses -> CONF_DEPS; the curves it computes are claimed for it.
# Mirrors rdcase: drishti's curve at each configuration is reused when an earlier case computed it, except an aomenc
# first configuration (aompt, never kept).
conf_rd_deps() { # spec k
    local base mx da ba db bb key keys
    IFS=: read -r base mx da ba db bb <<< "$1"
    CONF_DEPS=""; keys="$base:$db:$bb"
    case "$da" in aomgood | aomrt) ;; *) keys="$base:$da:$ba $keys" ;; esac
    for key in $keys; do
        if [ -z "${CONF_RD_OWNER[$key]:-}" ]; then CONF_RD_OWNER[$key]=$2
        elif [ "${CONF_RD_OWNER[$key]}" != "$2" ]; then CONF_DEPS="$CONF_DEPS ${CONF_RD_OWNER[$key]}"; fi
    done
}
conf_spawn() { # fn args... (CONF_KIND barrier: after every case before it)
    local k=$((CONF_SEQ + 1)) j
    CONF_DEPS=""; [ "$1" = rdcase ] && conf_rd_deps "$2" "$k"
    if [ "$CONF_KIND" = barrier ]; then for ((j = 1; j < k; j += 2)); do CONF_DEPS="$CONF_DEPS $j"; done; fi
    conf_throttle
    CONF_NAMES[$k]="$*"
    : > "$CONF_OUT/$CONF_SEQ.done"   # this shell's output since the last case is complete
    ( conf_job "$k" "$CONF_PAR/c$k" "$CONF_DEPS" "$@" ) > "$CONF_OUT/$k" 2>&1 < /dev/null &
    CONF_PIDS[$!]=$k
    CONF_SEQ=$((k + 1))
    exec > "$CONF_OUT/$CONF_SEQ" 2>&1
    conf_flush
}
conf_throttle() { # until fewer than CONF_WINDOW cases are started and not finished
    local p n
    while :; do
        n=0
        for p in "${!CONF_PIDS[@]}"; do
            if [ -e "$CONF_OUT/${CONF_PIDS[$p]}.done" ] || ! kill -0 "$p" 2>/dev/null; then unset 'CONF_PIDS[$p]'
            else n=$((n + 1)); fi
        done
        [ "$n" -lt "$CONF_WINDOW" ] && return 0
        wait -n 2>/dev/null; conf_flush
    done
}
# one case, in a subshell: its own counts from 0, the curves it reuses, a token, its directory, then the case. The
# EXIT trap leaves its counts and "done" whatever way it ends (a case that exits, a failed setup).
# CONF_K / CONF_D are the subshell's globals, not locals: the trap runs after the case's functions have returned.
conf_job() { # k dir deps fn args...
    local deps="$3" dep tok
    CONF_K="$1"; CONF_D="$2"; shift 3; CONF_NAME="$*"
    pass=0; fail=0; xfail=0; skip=0; skipped_names=""; CONF_TOKEN=0; CONF_ENDED=0
    trap conf_job_end EXIT
    for dep in $deps; do while [ ! -e "$CONF_OUT/$dep.done" ]; do sleep 1; done; done
    read -r -u 9 tok && CONF_TOKEN=1
    if ! conf_case_dir "$CONF_D" || ! cd "$CONF_D"; then
        echo "  $*: SETUP FAILED (its case directory $CONF_D)"; fail=$((fail+1)); CONF_ENDED=1; exit 0
    fi
    WORK=build/conformance
    conf_run "$@"
    CONF_ENDED=1
}
conf_job_end() {
    set +u
    [ "$CONF_TOKEN" = 1 ] && echo >&9
    # a case whose shell exited part way (an unbound variable stops a serial run there): it did not finish, so it fails
    if [ "$CONF_ENDED" != 1 ]; then echo "  $CONF_NAME: REGRESSED (its shell exited before the case finished)"; fail=$((fail + 1)); fi
    echo "${pass:-0} ${fail:-1} ${xfail:-0} ${skip:-0}" > "$CONF_OUT/$CONF_K.cnt"
    printf '%s' "$skipped_names" > "$CONF_OUT/$CONF_K.skn"
    # the harness programs' fixed inputs and outputs, which a serial run overwrites case after case (the case's
    # $WORK stays, as a serial run's does)
    if [ "$PWD" = "$CONF_D" ] && [ "${CONFORMANCE_KEEP:-0}" != "1" ]; then
        rm -f build/conformance-input.* build/conformance-out-*.yuv build/enc-input.* build/enc-out.ivf \
          build/hdr-rewrite-input.ivf build/hdr-rewrite.emit build/writer-*.ivf
    fi
    : > "$CONF_OUT/$CONF_K.done"
}
# a case's working directory: build/ with the harness programs and the vector cache linked, its own $WORK, and the
# repository's top-level entries linked (tests/repro, scripts, ref/aom-build, ...)
CONF_BUILD_LINKS="drishti-conformance drishti-vector-probe drishti-hdr-rewrite drishti-enc-check oom"
conf_case_dir() { # dir
    local d="$1" e
    mkdir -p "$d/build/conformance" || return 1
    for e in "$ROOT"/*; do
        [ "${e##*/}" = build ] && continue
        ln -s "$e" "$d/${e##*/}" || return 1
    done
    for e in $CONF_BUILD_LINKS; do
        if [ -e "$ROOT/build/$e" ]; then ln -s "$ROOT/build/$e" "$d/build/$e" || return 1; fi
    done
    case "${VDIR:-}" in   # (set further down: the cases before it read no vector)
        '' | /*) ;;
        build/*) mkdir -p "$d/$(dirname "$VDIR")" && ln -s "$ROOT/$VDIR" "$d/$VDIR" || return 1 ;;
    esac
    return 0
}
# print every finished segment, in order, adding each case's counts
conf_flush() {
    local s a b c e
    while [ "$CONF_FLUSHED" -le "$CONF_SEQ" ] && [ -e "$CONF_OUT/$CONF_FLUSHED.done" ]; do
        s="$CONF_OUT/$CONF_FLUSHED"
        cat "$s" >&3
        if [ $((CONF_FLUSHED % 2)) = 1 ]; then   # (a case; the even ones are this shell's own output between two)
            a=""; b=""; c=""; e=""
            { read -r a b c e < "$s.cnt"; } 2>/dev/null   # (none, or an empty one, when the disk is full)
            if [[ "$a $b $c $e" =~ ^[0-9]+\ [0-9]+\ [0-9]+\ [0-9]+$ ]]; then
                pass=$((pass + a)); fail=$((fail + b)); xfail=$((xfail + c)); skip=$((skip + e))
                skipped_names="$skipped_names$(cat "$s.skn")"
            else
                echo "  ${CONF_NAMES[$CONF_FLUSHED]:-case $CONF_FLUSHED}: REGRESSED (its counts are lost)" >&3
                fail=$((fail+1))
            fi
        fi
        CONF_FLUSHED=$((CONF_FLUSHED + 1))
    done
}
# every case started so far finished and printed (a case whose process died without its trap is REGRESSED)
conf_wait_all() {
    local k
    wait
    for ((k = CONF_FLUSHED; k < CONF_SEQ; k++)); do
        if [ ! -e "$CONF_OUT/$k.done" ] && [ $((k % 2)) = 1 ]; then
            echo "  ${CONF_NAMES[$k]:-case $k}: REGRESSED (its process died before it finished)" >> "$CONF_OUT/$k"
            echo "0 1 0 0" > "$CONF_OUT/$k.cnt"; : > "$CONF_OUT/$k.skn"; : > "$CONF_OUT/$k.done"
        fi
    done
    conf_flush
}
# this run's generated streams for the header writers: $WORK's, and in a parallel run (from case CONF_K, run after
# every case before it) the case directories' of the cases before it, one per name, the latest case's (as a serial
# run's later case overwrites an earlier one's), ordered by name
conf_generated() {
    if [ "$CONF_JOBS" -eq 1 ]; then find "$WORK" -maxdepth 1 -name '*.ivf' -newer "$HDR_STAMP" | sort; return; fi
    { find "$CONF_MWORK" -maxdepth 1 -name '*.ivf' -newer "$HDR_STAMP" | awk '{ print 0, $0 }'
      find "$CONF_PAR" -mindepth 4 -maxdepth 4 -path '*/build/conformance/*.ivf' -newer "$HDR_STAMP" \
        | awk '{ k = $0; sub(/\/build\/conformance\/[^\/]*$/, "", k); sub(/.*\/c/, "", k); print k, $0 }'
    } | awk -v before="$CONF_K" '{ p = substr($0, length($1) + 2); n = p; sub(/.*\//, "", n)
               if ($1 + 0 < before + 0 && (!(n in r) || $1 + 0 > r[n])) { r[n] = $1 + 0; f[n] = p } }
             END { for (n in f) print n "\t" f[n] }' | sort | cut -f2-
}

# 0 when dav1d is there to give a case its second opinion; else the case goes on with aomdec's word alone, and the
# missing one is counted as skipped (0.9.8: it was dropped without a word)
dav1d_here() { # name
    command -v dav1d >/dev/null 2>&1 && return 0
    skip_case "$1:dav1d" "dav1d not on PATH: aomdec's word alone"; return 1
}
skip_case() { # name reason
    skip=$((skip+1)); skipped_names="$skipped_names $1"
    echo "  $1: SKIPPED ($2)"
}
# Every libaom-dependent case, marked skipped with one reason. Used when the tools are absent. A filtered run
# (CONFORMANCE_ONLY) marks only the names its filter matches.
skip_ext() { conf_match "$1" && { CONF_NRUN=$((CONF_NRUN + 1)); skip_case "$@"; }; return 0; }
skip_external() { # reason
    local c
    for c in $GEN_CASES; do skip_ext "$c" "$1"; done
    for c in $ODDMI_CASES; do skip_ext "oddmi_${c%%:*}_sb${c##*:}" "$1"; done
    for c in $ODDMII_CASES; do skip_ext "$c" "$1"; done
    for c in $SB_CASES; do skip_ext "sbrepro_sb$c" "$1"; done
    for c in $DELTA_CASES; do skip_ext "$c" "$1"; done
    for c in $LL_CASES; do skip_ext "$c" "$1"; done
    for c in $SEGI_CASES; do skip_ext "$c" "$1"; done
    for c in $TSEG_CASES; do skip_ext "$c" "$1"; done
    for c in $QM_CASES; do skip_ext "$c" "$1"; done
    for c in $FG_CASES; do skip_ext "$c" "$1"; done
    for c in $IBC_CASES; do skip_ext "$c" "$1"; done
    for c in $LST_CASES; do skip_ext "$c" "$1"; done
    for c in $SVC_CASES; do skip_ext "$c" "$1"; done
    for c in $SVC_PUBLISHED_OPS; do skip_ext "${c%%:*}-ops" "$1"; done
    for c in $INVALID_CASES; do skip_ext "${c%%:*}" "$1"; done
    for c in $CDF_CASES; do skip_ext "$c" "$1"; done
    for c in $PAL_CASES; do skip_ext "$c" "$1"; done
    for c in $RAV1E_CASES; do skip_ext "$c" "$1"; done
    for c in $SVT_CASES; do skip_ext "$c" "$1"; done
    for c in $SVTOPEN_CASES; do skip_ext "$c" "$1"; done
    for c in $GOP_CASES; do skip_ext "$c" "$1"; done
    for c in $SR_CASES; do skip_ext "$c" "$1"; done
    for c in $SRMIN_CASES; do skip_ext "$c" "$1"; done
    for c in $FMT_CASES; do skip_ext "$c" "$1"; done
    for c in $DIM_CASES; do skip_ext "$c" "$1"; done
    for c in $RS_CASES; do skip_ext "$c" "$1"; done
    for c in $PUBLISHED_MKV; do skip_ext "$c" "$1"; done
    for c in $BD_CASES; do skip_ext "$c" "$1"; done
    for c in $PUBLISHED; do skip_ext "$c" "$1"; done
    for c in $WRITER_CASES; do skip_ext "$c" "$1"; done
    skip_ext "rewrite-published+generated" "$1"
    for c in $ENC_CASES; do skip_ext "$c" "$1"; done
    for c in $RD_CASES; do skip_ext "${c%%:*}:$(echo "$c" | cut -d: -f3-)" "$1"; done
    for c in $ACC_CASES; do skip_ext "${c%%:*}:$(echo "$c" | cut -d: -f3-)" "$1"; done
    # the inter frame encoder's sections (0.8.8 on), which vs_judge judges against aomdec
    for c in $INTER_CASES $KEY_CASES $ENCPAL_CASES $ENCIBC_CASES $ENCHP_CASES $ENCTR_CASES $ENCWR_CASES \
      $ENCGM_CASES $ENCDIM_CASES $ENCFMT_CASES; do
        skip_ext "$c" "$1"
    done
}
# The verdict. Exit 0 ONLY when every case ran and matched.
finish() { # whole: every section was reached, so the steps run are the ones there are
    [ "$CONF_LIST" = 1 ] && { echo "conformance: CONFORMANCE_LIST=1: listed, nothing was run" >&2; exit 0; }
    if [ "$CONF_JOBS" -gt 1 ]; then
        conf_wait_all
        : > "$CONF_OUT/$CONF_SEQ.done"; conf_flush
        exec 1>&3 2>&4 3>&- 4>&- 9>&-
        trap - INT TERM
    fi
    if [ "${1:-}" = whole ] && [ -z "$CONF_ONLY" ] && [ "$CONF_NRUN" -ne "$CONF_STEPS" ]; then
        echo "  harness: REGRESSED ($CONF_NRUN steps ran, not the $CONF_STEPS a run has: CONF_STEPS is their pin)"
        fail=$((fail+1))
    fi
    echo "=== matched=$pass  known-gap=$xfail  REGRESSED=$fail  skipped=$skip ==="
    if [ -n "$CONF_ONLY" ] && [ "$CONF_NRUN" -eq 0 ]; then
        echo "conformance: FAIL — CONFORMANCE_ONLY=$CONF_ONLY matches no case (CONFORMANCE_LIST=1 lists them)"
        exit 1
    fi
    [ "${CONFORMANCE_KEEP:-0}" = "1" ] || rm -f "$WORK"/*.f[0-9] "$WORK"/*.ref
    if [ "$CONF_JOBS" -gt 1 ] && [ "${CONFORMANCE_KEEP:-0}" != "1" ]; then
        find "$CONF_PAR" -mindepth 4 -maxdepth 4 -path '*/build/conformance/*' \( -name '*.f[0-9]' -o -name '*.ref' \) \
          -delete 2>/dev/null
    fi
    if [ "$fail" -gt 0 ]; then
        echo "conformance: FAIL — a case regressed or could not be judged"
        exit 1
    fi
    if [ $((pass + xfail)) -eq 0 ]; then
        echo "conformance: EVERY CASE WAS SKIPPED: nothing was judged:$skipped_names"
        exit 2
    fi
    if [ "$skip" -gt 0 ]; then
        echo "conformance: INCOMPLETE — $skip case(s) did not run:$skipped_names"
        if [ "${CONFORMANCE_ALLOW_SKIP:-0}" = "1" ]; then
            echo "  accepted as a partial run (CONFORMANCE_ALLOW_SKIP=1)"
            exit 0
        fi
        echo "  a case that did not run is not a pass; set CONFORMANCE_ALLOW_SKIP=1 to accept a partial run"
        exit 2
    fi
    if [ -n "$CONF_ONLY" ]; then
        echo "conformance: OK — $CONF_NRUN of $CONF_STEPS steps ran, those CONFORMANCE_ONLY=$CONF_ONLY matches"
    else
        echo "conformance: OK — every case ran"
    fi
    exit 0
}
# Run drishti on one stream. The previous case's input AND outputs are deleted first, so a
# failed copy can never leave the last case's stream (or its frames) in place to be scored
# as this one. Returns 1 if the stream could not be put in place, or if the program crashed: it exits 0 or 1 (a unit
# refused, or without a frame) once it has walked the stream, and the frames it wrote before a crash are no pass (0.9.8:
# with a segmentation fault planted at its end, every case still matched).
run_harness() { # log
    ./build/drishti-conformance >"$1" 2>&1
    local rc=$?
    [ "$rc" -le 1 ] && return 0
    echo "  drishti-conformance: exit $rc, a crash"; return 1
}
clear_harness() { # its input, its sidecars and its outputs: a leftover .lst or .op would switch the next stream into
    # large-scale tile mode or to another operating point
    rm -f build/conformance-input.ivf build/conformance-input.lst build/conformance-input.op build/conformance-input.loops \
      build/conformance-out-*.yuv
}
run_drishti() { # ivf log
    clear_harness
    cp "$1" build/conformance-input.ivf 2>/dev/null || return 1
    run_harness "$2"
}
# a scalable stream decoded at operating point op (0.8.4): only that point's layers' OBUs are decoded
run_drishti_op() { # ivf op log
    local rc
    clear_harness
    cp "$1" build/conformance-input.ivf 2>/dev/null || return 1
    printf '%d\n' "$2" > build/conformance-input.op || return 1
    run_harness "$3"; rc=$?
    rm -f build/conformance-input.op
    return $rc
}
# a large-scale tile file (0.8.4): its first N temporal units are the anchor frames (N in the .lst sidecar)
run_drishti_lst() { # ivf lst log
    local rc
    clear_harness
    cp "$1" build/conformance-input.ivf 2>/dev/null || return 1
    cp "$2" build/conformance-input.lst 2>/dev/null || return 1
    run_harness "$3"; rc=$?
    rm -f build/conformance-input.lst
    return $rc
}

# ---- COMMITTED REPRODUCERS (no libaom needed) ----
# tests/repro/*.ivf are tiny libaom-encoded streams with their aomdec reference MD5
# committed alongside, so this half of the gate runs anywhere — including CI without
# libaom. BOTH are hard gates now: e2d-160x160 was always the passing control, and
# e2d-192x160 was the the CDEF-grid heap overflow xfail until av1_clear_cdef was bounded (src/av1_modeinfo.cyr).
# They differ only in width, and both are 128-superblock streams. A MISSING fixture FAILS:
# these files are committed, so their absence is a defect, not an environment.
repro_case() { # name expect(match|xfail)
    local n="$1" expect="$2"
    local ivf="tests/repro/$n.ivf" md5f="tests/repro/$n.md5"
    if [ ! -f "$ivf" ] || [ ! -f "$md5f" ]; then
        echo "  repro $n: FIXTURE MISSING ($ivf / $md5f)"; fail=$((fail+1)); return
    fi
    mkdir -p build
    run_drishti "$ivf" /dev/null || { echo "  repro $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    local got want
    got=$(md5sum build/conformance-out-1.yuv 2>/dev/null | cut -d' ' -f1)
    want=$(cat "$md5f")
    if [ -n "$got" ] && [ "$got" = "$want" ]; then
        echo "  repro $n: keyframe BIT-EXACT vs committed reference"; pass=$((pass+1))
    elif [ "$expect" = "xfail" ]; then
        echo "  repro $n: keyframe differs (known gap)"; xfail=$((xfail+1))
    else
        echo "  repro $n: keyframe REGRESSED"; fail=$((fail+1))
    fi
}

if [ "$CONF_LIST" != 1 ]; then
rm -f build/drishti-conformance build/drishti-vector-probe build/drishti-hdr-rewrite build/drishti-enc-check
cyrius build programs/conformance.cyr build/drishti-conformance >/dev/null 2>&1 || {
    echo "conformance: harness build FAILED"; exit 1; }
# the header probe proves a delta case's stream really carries deltas before it is scored.
cyrius build programs/vector-probe.cyr build/drishti-vector-probe >/dev/null 2>&1 || {
    echo "conformance: vector-probe build FAILED"; exit 1; }
# the header writers' corpus check (programs/hdr-rewrite.cyr, the "header writers" sections)
cyrius build programs/hdr-rewrite.cyr build/drishti-hdr-rewrite >/dev/null 2>&1 || {
    echo "conformance: hdr-rewrite build FAILED"; exit 1; }
# the keyframe encoder's check (programs/enc-check.cyr, the "keyframe encoder" section)
cyrius build programs/enc-check.cyr build/drishti-enc-check >/dev/null 2>&1 || {
    echo "conformance: enc-check build FAILED"; exit 1; }
# the streams this run generates are the ones newer than this stamp (the header-writer rewrite reads only those: an
# .ivf a previous run left in $WORK is never scored)
mkdir -p "$WORK"
HDR_STAMP="$(cd "$WORK" && pwd)/.run-stamp"   # absolute: a parallel run's cases read it from their own directories
CONF_MWORK="$(cd "$WORK" && pwd)"            # this shell's $WORK, absolute, as those cases see it
: > "$HDR_STAMP"
# rdcase's curves for a later case to reuse, one file per clip and configuration (RD_MEMO before the parallel runner),
# emptied for every run: nothing is reused from a previous run
CONF_MEMO="$(cd "$WORK" && pwd)/rd-memo"
rm -rf "${CONF_MEMO:?}"; mkdir -p "$CONF_MEMO"
if [ "$CONF_JOBS" -gt 1 ]; then conf_parallel_start; fi
fi
echo "=== drishti conformance ==="
# A committed MULTI-FRAME reproducer: 6 frames with their per-frame aomdec MD5s, one per
# line. Runs anywhere. hard_n = how many leading frames are HARD gates; the rest are xfail.
# NOTE frames 1-3 of this stream are PIXEL-IDENTICAL (skip-only inter copies of the
# keyframe), so matching them proves only that a zero-MV copy works. FRAME 4 is the one that
# carries distinct content -- it is the real "an inter frame decodes bit-exact" evidence, and
# the reason the hard bound is 4 rather than 2.
repro_seq() { # name hard_n total_n
    local n="$1" hard="$2" tot="$3"
    local ivf="tests/repro/$n.ivf" md5f="tests/repro/$n.md5"
    if [ ! -f "$ivf" ] || [ ! -f "$md5f" ]; then
        echo "  repro $n: FIXTURE MISSING ($ivf / $md5f)"; fail=$((fail+1)); return
    fi
    mkdir -p build
    run_drishti "$ivf" /dev/null || { echo "  repro $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    local line="  repro $n:"
    if [ "$(grep -c . "$md5f")" -ne "$tot" ] || [ -e "build/conformance-out-$((tot + 1)).yuv" ]; then
        line="$line REGRESSED($(grep -c . "$md5f") md5s for $tot frames, or a frame more)"; fail=$((fail+1))
    fi
    local k=1
    while [ "$k" -le "$tot" ]; do
        local got want
        got=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
        want=$(sed -n "${k}p" "$md5f")
        if [ -n "$got" ] && [ "$got" = "$want" ]; then
            line="$line f$k=OK"; pass=$((pass+1))
        elif [ "$k" -gt "$hard" ]; then
            line="$line f$k=xfail"; xfail=$((xfail+1))
        else
            line="$line f$k=REGRESSED"; fail=$((fail+1))
        fi
        k=$((k+1))
    done
    echo "$line"
}
echo "--- committed reproducers (no libaom required) ---"
C repro_case e2d-160x160 match
C repro_case e2d-192x160 match   # the CDEF-grid heap overflow: was xfail until av1_clear_cdef was bounded
C repro_seq  inter-6frame 6 6   # ALL SIX frames bit-exact vs aomdec (hard)
# SEG_LVL_SKIP + SEG_LVL_ALT_LF (0.8.2): libaom's REALTIME ROI map (AOME_SET_ROI_MAP, speed 8, skip[1] = 1 on
# a middle square) enables SEG_LVL_SKIP plus all four ALT_LF features (data -63) on segment 1 of every inter
# frame. No aomenc flag reaches that encoder path — it is API-only — so these were made once with a scratch
# libaom program and committed with their aomdec MD5s (dav1d agreed on every frame). Geometries 96x64,
# 176x144 and 160x136 (MiRows % 4 == 2), 8 frames each, every frame hard.
C repro_seq  roi-skip-96x64 8 8
C repro_seq  roi-skip-176x144 8 8
C repro_seq  roi-skip-160x136 8 8
# ODD-MI INTER FRAMES (0.8.3): libaom streams whose MI extent is not a multiple of 16 luma samples on ONE axis
# (160x136: MiRows % 4 == 2; 136x96: MiCols % 4 == 2). Their bottom / right-edge inter blocks overhang the MI grid,
# and drishti trimmed their MC to the MI-grid allocation, so 4 chroma rows (or columns) selected the 4-tap filter
# where the nominal block height selects the 8-tap one: 1-LSB chroma differences on frames 3-8 / 4-8. Fixed by
# allocating the decode frame to the SUPERBLOCK grid. libaom 3.15.3 `--cpu-used=8 --end-usage=q --cq-level=40
# (36 for 136x96) --lag-in-frames=0 --enable-palette=0` on a noisy mandelbrot, 8 frames each, every frame hard; dav1d
# agrees with aomdec on every frame.
C repro_seq  oddmi-inter-160x136 8 8
C repro_seq  oddmi-inter-136x96 8 8
# CHROMA FORMATS (0.8.3): monochrome, 4:4:4 (profile 1) and 4:2:2 (profile 2), so a machine without libaom still
# decodes every format. 72x56 (MiCols and MiRows % 4 == 2), 8 frames each with inter frames and loop restoration
# enabled; libaom 3.15.3 `--cpu-used=6 --end-usage=q --cq-level=40 --lag-in-frames=0`. Their md5s are the
# aomdec --rawvideo layout, which for monochrome is the Y plane alone. dav1d agrees with aomdec on every frame.
# COMPOUND_IDX CONTEXT (0.8.3): libaom 3.15.3 `--cpu-used=0 --lag-in-frames=19 --end-usage=q --cq-level=40`,
# 96x64, 10 frames. Its compound blocks with equidistant references read compound_idx from context row 3+; drishti
# threaded that order-hint term in as a constant 0, read row 0, and desynced at frame 6 (AV1_ERR_BAD_FRAME, the
# SymbolMaxBits exit bound) — the same defect as the published av1-1-b8-05-mv. dav1d agrees with aomdec.
C repro_seq  jnt-ctx-96x64 10 10
# OBMC AT THE FRAME EDGE (0.8.3): libaom 3.15.3 `--cpu-used=2 --resize-mode=2 --end-usage=q --cq-level=40`, 96x80,
# 12 frames at six random sizes (51x43 .. 96x80). av1_obmc_overlap trimmed a neighbour's overlap to the VISIBLE
# plane, so an edge OBMC block's overlap cut to <= 4 chroma rows/columns took the 4-tap filter (and the band past
# the picture went unblended); frames 5-12 differed. dav1d agrees with aomdec.
C repro_seq  obmc-edge-96x80 12 12
C repro_seq  fmt-mono-72x56 8 8
C repro_seq  fmt-444-72x56 8 8
C repro_seq  fmt-422-72x56 8 8
# HIGH BIT DEPTH (0.8.3): 10-bit 4:2:0 and 12-bit monochrome from libaom 3.15.3 (`--cpu-used=6 --end-usage=q
# --cq-level=40 --lag-in-frames=0`, profile 2 for 12-bit), and 12-bit 4:4:4 from rav1e (`--speed 6 --quantizer 120`:
# libaom's aomenc refuses 12-bit 4:4:4 / 4:2:2). 72x56, 8 frames each; md5s over the aomdec --rawvideo layout, two
# bytes per sample. dav1d agrees with aomdec on every frame.
C repro_seq  fmt-b10-420-72x56 8 8
C repro_seq  fmt-b12-mono-72x56 8 8
C repro_seq  fmt-b12-444-72x56 8 8
# QUANTIZER MATRICES (0.8.4), libaom 3.15.3, 8-bit 4:2:0 (mandelbrot + noise=alls=6:allf=t). qm-iq-128x96 is
# `--cpu-used=6 --tune=iq`, 8 frames at qm levels 9 / 10 with chroma one level above luma on four of them.
# qm-ll-96x64 is `--cpu-used=8 --end-usage=q --cq-level=0 --aq-mode=1 --deltaq-mode=0 --enable-qm=1 --qm-min=0
# --qm-max=4` (lag 0; restoration, palette, intrabc off), 3 frames: a keyframe with lossless AND lossy segments
# (LosslessArray 15) at qm level 0, so its lossless blocks must stay flat (SegQMLevel 15). dav1d agrees with
# aomdec on every frame; both REJECTED on the 0.8.3 decoder.
C repro_seq  qm-iq-128x96 8 8
C repro_seq  qm-ll-96x64 3 3
# FILM GRAIN (0.8.4), libaom 3.15.3, mandelbrot + noise=alls=6:allf=t, md5s over aomdec's DEFAULT (grained) output.
# fg-reload-96x64: `--cpu-used=6 --film-grain-test=5 --lag-in-frames=0`, 4 frames, three of them update_grain 0 (a
# reference's parameters, this frame's seed). fg-lag-96x64: `--cpu-used=6 --film-grain-test=10`, 10 frames, three
# shown through show_existing_frame with their saved grain. fg-b10-422-72x40: profile 2, 10-bit 4:2:2,
# `--film-grain-test=9 --lag-in-frames=0`, 3 frames. dav1d agrees with aomdec on every frame; the 0.8.4-bite-1 decoder
# (no grain synthesis) matched none of the grained frames.
C repro_seq  fg-reload-96x64 4 4
C repro_seq  fg-lag-96x64 10 10
C repro_seq  fg-b10-422-72x40 3 3
# INTRA BLOCK COPY (0.8.4), libaom 3.15.3 `--tune-content=screen --enable-intrabc=1 --kf-max-dist=0` on testsrc2,
# 2 keyframes each; intrabc MI cells per frame counted with libaom's inspect: ibc-352x288 (`--cpu-used=2`) 1,286 / 320;
# ibc-sb128-352x288 (`--cpu-used=1 --sb-size=128`) 224 / 238; ibc-odd-349x197 (`--cpu-used=1`) 254 / 202;
# ibc-b10-352x288 (10-bit, `--cpu-used=1`) 352 / 280. dav1d agrees with aomdec on every frame; all four were REJECTED
# (allow_intrabc) by the 0.8.4-bite-2 decoder.
C repro_seq  ibc-352x288 2 2
C repro_seq  ibc-sb128-352x288 2 2
C repro_seq  ibc-odd-349x197 2 2
C repro_seq  ibc-b10-352x288 2 2
# SUPERRES AT SMALL WIDTHS (0.8.5), libaom 3.15.3 `--superres-mode=1 --superres-denominator=16
# --superres-kf-denominator=16 --lag-in-frames=0`, 8 frames of mandelbrot; md5s from aomdec, dav1d agreeing. In
# srmin-24x24 the bare 5.9.8 formula gives FrameWidth 12, libaom / dav1d / drishti 16 (the Min(16, UpscaledWidth)
# floor); in srmin-16x16 the floor makes FrameWidth = UpscaledWidth = 16, so nothing is upscaled. On the
# 0.8.5-bite-2 decoder the first matched only its keyframe and the second refused its superres frames. dav1d 1.5.4
# decodes nothing of srmin-16x16 ("Cannot allocate memory"), so its md5s are aomdec's alone.
C repro_seq  srmin-24x24 8 8
C repro_seq  srmin-16x16 8 8
# LARGE SCALE TILE (0.8.4): libaom's lightfield pipeline (examples/lightfield_encoder -> lightfield_bitstream_parsing,
# 8-bit 4:2:0, 64x64 tiles) on mandelbrot views: N anchor temporal units, the camera frame header, then tile list
# OBUs. Each .md5 line is one temporal unit: an anchor (libaom's own anchor output), "-" for the camera header (no
# output), or a tile list in libaom's YUV1D layout (lightfield_tile_list_decoder format 0: the decoded tiles only).
# lst-256x256: 4 anchors, 3 lists of 6 / 7 / 54 tiles; lst-384x256: 4 anchors, 4 lists. Both refused (tile list
# OBUs were skipped, the header-only camera OBU_FRAME failed) by the 0.8.4-bite-3 decoder.
repro_lst() { # name
    local n="$1" ivf="tests/repro/$1.ivf" lst="tests/repro/$1.lst" md5f="tests/repro/$1.md5"
    if [ ! -f "$ivf" ] || [ ! -f "$lst" ] || [ ! -f "$md5f" ]; then
        echo "  repro $n: FIXTURE MISSING ($ivf / $lst / $md5f)"; fail=$((fail+1)); return
    fi
    mkdir -p "$WORK"
    run_drishti_lst "$ivf" "$lst" "$WORK/repro-$n.log" || {
        echo "  repro $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    local line="  repro $n:" k=1 want got nu
    nu=$(grep -c '^frame [0-9]' "$WORK/repro-$n.log")
    if [ "$nu" -ne "$(grep -c . "$md5f")" ]; then
        line="$line REGRESSED($nu units, $(grep -c . "$md5f") lines of md5s)"; fail=$((fail+1))
    fi
    while read -r want; do
        if [ "$want" = "-" ]; then
            if [ -e "build/conformance-out-$k.yuv" ]; then line="$line u$k=REGRESSED(output)"; fail=$((fail+1))
            else line="$line u$k=camera"; fi
        else
            got=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
            if [ -n "$got" ] && [ "$got" = "$want" ]; then line="$line u$k=OK"; pass=$((pass+1))
            else line="$line u$k=REGRESSED"; fail=$((fail+1)); fi
        fi
        k=$((k+1))
    done < "$md5f"
    echo "$line"
}
C repro_lst lst-256x256
C repro_lst lst-384x256
# SCALABILITY reproducers (0.8.4), libaom 3.15.3 examples/svc_encoder_rtc, layering mode 7 (2 spatial x 3 temporal
# layers, six operating points: 0x307 0x303 0x301 0x107 0x103 0x101), 8 frames of mandelbrot, decoded at EVERY
# operating point. The .md5 holds "op unit md5" for each frame aomdec --oppoint op outputs (dav1d --oppoint agreed on
# all of them), unit being the IVF frame it came from; a unit with no line must show nothing (its OBUs all dropped).
# svc-l2t3-128x96 is merged into temporal units (ffmpeg av1_frame_merge, byte for byte): one frame per unit, the
# highest spatial layer in the operating point. svc-l2t3-layers-96x64 is as written, one IVF frame per layer packet:
# one frame per packet. Before 0.8.4 bite 5 drishti had no operating point: it decoded every layer at every one.
repro_svc() { # name
    local n="$1" ivf="tests/repro/$1.ivf" md5f="tests/repro/$1.md5"
    if [ ! -f "$ivf" ] || [ ! -f "$md5f" ]; then
        echo "  repro $n: FIXTURE MISSING ($ivf / $md5f)"; fail=$((fail+1)); return
    fi
    local line="  repro $n:" op ops nu k want got
    mkdir -p "$WORK"
    ops=$(awk '{print $1}' "$md5f" | sort -nu)
    for op in $ops; do
        run_drishti_op "$ivf" "$op" "$WORK/repro-$n-op$op.log" || {
            echo "  repro $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
        nu=$(grep -c '^frame [0-9]' "$WORK/repro-$n-op$op.log")
        line="$line op$op:"
        k=1
        while [ "$k" -le "$nu" ]; do
            want=$(awk -v op="$op" -v u="$k" '$1 == op && $2 == u { print $3 }' "$md5f")
            got=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
            if [ -z "$want" ]; then
                if [ -n "$got" ]; then line="$line u$k=REGRESSED(output)"; fail=$((fail+1)); fi
            elif [ -n "$got" ] && [ "$got" = "$want" ]; then line="$line u$k=OK"; pass=$((pass+1))
            else line="$line u$k=REGRESSED"; fail=$((fail+1)); fi
            k=$((k+1))
        done
        if [ "$nu" -lt "$(awk -v op="$op" '$1 == op { if ($2 > m) m = $2 } END { print m + 0 }' "$md5f")" ]; then
            line="$line REGRESSED(only $nu units)"; fail=$((fail+1))
        fi
    done
    echo "$line"
}
C repro_svc svc-l2t3-128x96
C repro_svc svc-l2t3-layers-96x64

# ---- REFUSED STREAMS (0.8.6): real encoder output that libaom AND dav1d refuse (no libaom needed) ----
# Each tests/repro/refused/<name>.ivf has a <name>.expect with one line per unit: a 32-hex md5 (the unit shows that
# frame, aomdec's) or err=N (drishti refuses the unit with exactly that code, latched for every unit after it). The CODE
# is what makes a case decisive: each is the check libaom names when it refuses the unit, so another check that happens
# to refuse the same unit later fails the case. They live in a subdirectory because the memory-bound section replays
# every tests/repro/*.ivf, which a latched refusal cannot pass. Provenance (aomdec 3.15.3; dav1d 1.5.4 refuses each too):
#  - svt-uvoff-64x64: SVT-AV1 4.2.0 `--preset 8 --chroma-u-ac-qindex-offset 20 --chroma-v-ac-qindex-offset -30
#    --keyint 32 -n 1`, mandelbrot + noise. Its frame header does not end where the bits after it say: aomdec
#    "byte_alignment() is not all 0 bits" -> err=15 (AV1_ERR_BAD_TRAILING, 5.3.5 / 6.2.5). Before 0.8.6 drishti decoded
#    the tile from the misaligned offset and was saved only by the exit process.
#  - aq2-segid-96x64: libaom 3.15.3 `--sb-size=64 --cpu-used=8 --end-usage=q --cq-level=0 --aq-mode=2 --deltaq-mode=0
#    --enable-restoration=0 --enable-palette=0 --enable-intrabc=0 --limit=1 --lag-in-frames=0`, mandelbrot. A block's
#    segment_id runs past LastActiveSegId: aomdec "Corrupted segment_ids" -> err=14 (AV1_ERR_BAD_SEGMENT_ID, 6.10.8).
#    Before 0.8.6 drishti clamped it and decoded on.
#  - aq2-tile-96x64: the same libaom settings at --sb-size=128. Its tile's symbol data ends with ~1.1 KB of non-zero
#    data after the trailing bit: aomdec "Failed to decode tile data" -> err=12 (AV1_ERR_BAD_FRAME, the 8.2.4 exit
#    process, enforced since 0.8.5 bite 4; dav1d refuses it in its default strict mode).
#  - vert-422-64x64: drishti's own 0.8.7 partition search, before it learned 4:2:2's rule (decide 20 on a 64x64 4:2:2
#    mandelbrot at qindex 80): PARTITION_VERT at 64x64, two 32x64 blocks, whose chroma would be 16x64 — BLOCK_INVALID
#    in Subsampled_Size. aomdec "Block size 32x64 invalid with this subsampling mode" -> err=16 (AV1_ERR_BAD_BLOCK, the
#    5.11.4 semantics' get_plane_residual_size( subSize, 1 ) requirement); dav1d refuses it. Before 0.8.7 drishti
#    decoded it, leaving chroma no transform reached.
REFUSED_CASES="svt-uvoff-64x64 aq2-segid-96x64 aq2-tile-96x64 vert-422-64x64"
refused_case() { # name
    local n="$1" ivf="tests/repro/refused/$1.ivf" exf="tests/repro/refused/$1.expect" log nu k w got line
    if [ ! -f "$ivf" ] || [ ! -f "$exf" ]; then
        echo "  refused $n: FIXTURE MISSING ($ivf / $exf)"; fail=$((fail+1)); return
    fi
    mkdir -p "$WORK"
    log="$WORK/refused-$n.log"
    run_drishti "$ivf" "$log" || { echo "  refused $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    local want=(); mapfile -t want < <(grep . "$exf")
    nu=$(grep -c '^frame [0-9]' "$log")
    if [ "$nu" -ne "${#want[@]}" ]; then
        echo "  refused $n: REGRESSED (drishti walked $nu units; the .expect lists ${#want[@]})"; fail=$((fail+1)); return
    fi
    line="  refused $n:"
    k=1
    while [ "$k" -le "$nu" ]; do
        w="${want[$((k-1))]}"
        if [ "${w#err=}" != "$w" ]; then
            got=$(grep "^frame $k " "$log" | grep -o 'err=[0-9]*')
            if [ "$got" = "$w" ]; then line="$line u$k=$w"; pass=$((pass+1))
            else line="$line u$k=REGRESSED(${got:-decoded}, want $w)"; fail=$((fail+1)); fi
        else
            got=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
            if [ -n "$got" ] && [ "$got" = "$w" ]; then line="$line u$k=OK"; pass=$((pass+1))
            else line="$line u$k=REGRESSED"; fail=$((fail+1)); fi
        fi
        k=$((k+1))
    done
    echo "$line"
}
echo "--- refused streams: what libaom and dav1d refuse, refused for the same reason (no libaom needed) ---"
for c in $REFUSED_CASES; do C refused_case "$c"; done

# ---- HEADER WRITERS (0.8.6) — src/av1_hdrw.cyr through programs/hdr-rewrite.cyr ----
# REWRITE: every sequence header and every frame header of a stream, parsed and written back, must be exactly the
# bits it was parsed from. Each frame header is read and written against the reference state the stream has built
# by then (0.8.8: the inter frame headers, with their primary reference frames, reference-sized frames, global motion
# and reloaded film grain). One coded value outside its clip range (a segmentation feature, 5.9.14's Clip3) has two
# codings of one header: EQUIV — the rewrite parses back to the same record — passes. A header that does not parse is
# a failure. One case per stream: the committed reproducers here (no libaom), the published vectors and THIS run's
# generated streams at the end, where the CENSUS of the inter syntax they reached is held too (hdr_census).
# WRITER STREAMS: keyframes the writers alone build (TD + sequence header OBU + frame OBU around the tile writer's
# all-skip DC tile) at 8-bit 4:2:0, monochrome, 10-bit, 4:4:4 and 12-bit 4:2:2, each decoded by drishti to aomdec's
# bytes, with dav1d agreeing (vs_judge) — the acceptance shape of batch 0.8.6, with no hand-built byte in the stream.
WRITER_CASES="writer-420-64x64 writer-mono-128x64 writer-b10-420-128x128 writer-444-64x64 writer-422-b12-64x64"
# ---- THE KEYFRAME ENCODER (0.8.6; intra mode decision 0.8.7) — src/av1_enc.cyr through programs/enc-check.cyr ----
# encKIND_WxH_qQ_bB[_s128][_dD]: an ffmpeg picture (mandelbrot; testsrc2 for 4:4:4 8-bit) of W x H in KIND's format,
# encoded by drishti at qindex Q in blocks of size B (3 = 8x8, 6 = 16x16, 9 = 32x32, 12 = 64x64, 15 = 128x128) at
# 64x64 superblocks, or 128x128 with _s128 — the probe first proves the stream's use_128x128_superblock is the one the
# case names (the 128x128 encode lane, 0.8.6) — deciding what D says (AV1ENC_DECIDE_* bits: 1 the luma mode, 2 the
# chroma mode, 4 the luma transform size, 8 each luma transform type, 16 the partition — B is then the smallest block
# the search may reach; no _d, nothing). Three checks, all hard:
#  - drishti-enc-check's own: decoding the .ivf it wrote, drishti outputs exactly the reconstruction the encoder
#    returned (and, at qindex 0, that reconstruction is the picture);
#  - vs_judge: drishti's output is aomdec's, and dav1d agrees with aomdec;
#  - at qindex 0, aomdec's output IS the source file, byte for byte.
# So the stream means, to two decoders drishti had no hand in, exactly the picture the encoder says it coded. A case
# that decides nothing must also be the 0.8.6 encoder's stream, byte for byte (tests/repro/enc-d0.md5, made by the
# 0.8.6 binary, as are the two sets below by theirs; 0.9.8 turned the timebase in the 32-byte file header over, 30 / 1
# to 1 / 30, and the digests of those very files with bytes 16 to 23 so changed are what the three hold since: the
# streams are the old ones); a decided case must be shown to have decided — the decoder reads more than one luma mode (decide 1),
# more than one chroma mode (decide 2, with chroma), more than one luma transform size (decide 4, lossy), some luma
# transform type other than DCT_DCT (decide 8, lossy) and more than one block size (decide 16) — or it would prove
# nothing about the decisions.
ENC_CASES="enc420_176x144_q60_b9 enc420ll_176x144_q0_b6 enc420_352x288_q120_b12 enc420_99x61_q30_b3 \
enc444_160x120_q90_b6 enc422b10_72x40_q80_b3 enc420b10ll_128x96_q0_b9 enc444b12_64x64_q40_b12 encmono_99x61_q200_b12 \
enc420_17x9_q50_b3 \
enc420_352x288_q60_b15_s128 enc420ll_200x136_q0_b15_s128 enc444_176x144_q90_b6_s128 enc422b10_264x152_q120_b15_s128 \
encmono_136x136_q30_b12_s128 enc420b10ll_96x64_q0_b9_s128 \
enc420_176x144_q60_b9_d1 enc420_176x144_q60_b9_d2 enc420_176x144_q60_b9_d3 enc420ll_176x144_q0_b6_d3 \
enc420_352x288_q120_b12_d3 enc420_99x61_q30_b3_d3 enc444_160x120_q90_b6_d3 enc422b10_72x40_q80_b3_d3 \
enc420b10ll_128x96_q0_b9_d3 enc444b12_64x64_q40_b6_d3 encmono_99x61_q100_b3_d3 enc420_17x9_q50_b3_d3 \
enc420_352x288_q60_b15_s128_d3 enc420ll_200x136_q0_b15_s128_d3 enc444_176x144_q90_b6_s128_d3 \
enc422b10_264x152_q120_b15_s128_d3 encmono_136x136_q30_b12_s128_d3 enc420b10ll_96x64_q0_b9_s128_d3 \
enc420_176x144_q60_b9_d4 enc420_176x144_q60_b9_d8 enc420_176x144_q60_b9_d15 enc420ll_176x144_q0_b6_d15 \
enc420_352x288_q120_b12_d15 enc420_99x61_q30_b3_d15 enc444_160x120_q90_b6_d15 enc422b10_72x40_q80_b3_d15 \
enc444b12_64x64_q40_b6_d15 encmono_99x61_q100_b3_d15 enc420_352x288_q60_b15_s128_d15 enc444_176x144_q90_b6_s128_d15 \
enc422b10_264x152_q120_b15_s128_d15 encmono_136x136_q30_b12_s128_d15 \
enc420_176x144_q60_b3_d16 enc420_176x144_q60_b3_d31 enc420ll_176x144_q0_b3_d31 enc420_99x61_q30_b3_d31 \
enc444_160x120_q90_b3_d31 enc422b10_72x40_q80_b3_d31 enc422_176x144_q60_b3_d31 enc444b12_64x64_q40_b3_d31 \
encmono_99x61_q100_b3_d31 enc420_17x9_q50_b3_d31 enc420_352x288_q60_b6_s128_d31 enc422b10_264x152_q120_b3_s128_d31"
enccase() { # name = encKIND_WxH_qQ_bB[_s128][_dD]
    local n="$1" kind geo qs bs t1 t2
    IFS=_ read -r kind geo qs bs t1 t2 <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" q="${qs#q}" b="${bs#b}" sb=64 pf bd fmt src="mandelbrot" out sbw=0 dec=0 tk
    for tk in "${t1:-}" "${t2:-}"; do
        case "$tk" in
            s128) sb=128; sbw=1 ;;
            d[0-9]|d[0-9][0-9]) dec="${tk#d}" ;;
            "") ;;
            *) echo "  $n: SETUP FAILED (unknown case token $tk)"; fail=$((fail+1)); return ;;
        esac
    done
    case "$kind" in
        enc420|enc420ll) pf=yuv420p;     bd=8;  fmt=1 ;;
        enc420b10ll)     pf=yuv420p10le; bd=10; fmt=1 ;;
        enc422b10)       pf=yuv422p10le; bd=10; fmt=2 ;;
        enc422)          pf=yuv422p;     bd=8;  fmt=2 ;;
        enc444)          pf=yuv444p;     bd=8;  fmt=3; src=testsrc2 ;;
        enc444b12)       pf=yuv444p12le; bd=12; fmt=3 ;;
        encmono)         pf=gray;        bd=8;  fmt=0 ;;
        *) echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.src.yuv" "${WORK:?}/$n.ll.yuv" build/enc-input.yuv build/enc-input.cfg \
      build/enc-out.ivf
    ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30" -frames:v 1 -pix_fmt "$pf" \
        -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    cp "$WORK/$n.src.yuv" build/enc-input.yuv
    echo "$w $h $bd $fmt $q $b $sb $dec" > build/enc-input.cfg
    out=$(timeout $((120 * CONF_TMUL)) ./build/drishti-enc-check 2>&1)
    if [ $? -ne 0 ] || ! echo "$out" | grep -q '^SUMMARY ok'; then
        echo "  $n: REGRESSED (the encoder's own check: $(echo "$out" | tr '\n' ' '))"; fail=$((fail+1)); return
    fi
    cp build/enc-out.ivf "$WORK/$n.ivf"
    if [ "$dec" = "0" ]; then
        local want got
        want=$(awk -v c="$n" '$1 == c { print $2 }' tests/repro/enc-d0.md5)
        got=$(md5sum < "$WORK/$n.ivf" | cut -c1-32)
        if [ -z "$want" ]; then
            echo "  $n: SETUP FAILED (no 0.8.6 md5 in tests/repro/enc-d0.md5)"; fail=$((fail+1)); return
        fi
        if [ "$got" != "$want" ]; then
            echo "  $n: REGRESSED (deciding nothing, the stream is not the 0.8.6 encoder's byte for byte)"
            fail=$((fail+1)); return
        fi
        echo "  $n: deciding nothing, the 0.8.6 encoder's stream byte for byte"; pass=$((pass+1))
    else
        local ny nu nts ntt
        ny=$(echo "$out" | sed -n 's/^MODES y=\([0-9]*\) .*/\1/p')
        nu=$(echo "$out" | sed -n 's/^MODES y=[0-9]* uv=\([0-9]*\) .*/\1/p')
        nts=$(echo "$out" | sed -n 's/^MODES .* txsizes=\([0-9]*\) .*/\1/p')
        ntt=$(echo "$out" | sed -n 's/^MODES .* txtypes=\([0-9]*\).*/\1/p')
        local nbs
        nbs=$(echo "$out" | sed -n 's/^MODES .* bsizes=\([0-9]*\).*/\1/p')
        if [ -z "$ny" ] || { [ $((dec & 1)) -ne 0 ] && [ "$ny" -le 1 ]; } \
          || { [ $((dec & 2)) -ne 0 ] && [ "$fmt" != "0" ] && [ "${nu:-0}" -le 1 ]; } \
          || { [ $((dec & 4)) -ne 0 ] && [ "$q" != "0" ] && [ "${nts:-0}" -le 1 ]; } \
          || { [ $((dec & 8)) -ne 0 ] && [ "$q" != "0" ] && [ "${ntt:-0}" -le 0 ]; } \
          || { [ $((dec & 16)) -ne 0 ] && [ "${nbs:-0}" -le 1 ]; }; then
            echo "  $n: SETUP FAILED (the decoder reads ${ny:-?} luma / ${nu:-?} chroma modes, ${nts:-?} luma" \
              "transform sizes, ${ntt:-?} luma cells not DCT_DCT, ${nbs:-?} block sizes: something asked for was" \
              "not decided, it would prove nothing)"
            fail=$((fail+1)); return
        fi
    fi
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf
    local got_sb
    got_sb=$(./build/drishti-vector-probe 2>/dev/null | sed -n 's/^ *use_128x128_superblock=//p' | head -1)
    if [ "$got_sb" != "$sbw" ]; then
        echo "  $n: SETUP FAILED (use_128x128_superblock=${got_sb:-none}, the case names $sbw — it would prove nothing)"
        fail=$((fail+1)); return
    fi
    echo "  $n ($(echo "$out" | grep -o 'bytes=[0-9]*'); ${sb}x${sb} superblocks; decide $dec, $(echo "$out" \
      | sed -n 's/^MODES y=\([0-9]*\) uv=\([0-9]*\) .* txsizes=\([0-9]*\) txtypes=\([0-9]*\) bsizes=\([0-9]*\).*/\1 luma \/ \2 chroma modes, \3 tx sizes, \4 cells not DCT_DCT, \5 block sizes/p'); reconstruction = drishti's decode)"
    pass=$((pass+1))
    vs_judge "$n" 1
    if [ "$q" = "0" ]; then
        aomdec --rawvideo -o "$WORK/$n.ll.yuv" "$WORK/$n.ivf" >/dev/null 2>&1
        if [ -s "$WORK/$n.ll.yuv" ] && cmp -s "$WORK/$n.ll.yuv" "$WORK/$n.src.yuv"; then
            echo "  $n: lossless — aomdec's output is the source, byte for byte"; pass=$((pass+1))
        else
            echo "  $n: REGRESSED (lossless: aomdec's output is not the source)"; fail=$((fail+1))
        fi
    fi
}
# ---- THE INTER FRAME ENCODER (0.8.8) — src/av1_enc.cyr's encoder through programs/enc-check.cyr ----
# intKIND_WxH_qQ_bB_fF[_s128][_dD]: F pictures of an ffmpeg testsrc2 clip (moving bars and a counter over a still
# frame) of W x H in KIND's format — a mandelbrot zoom where W or H is odd, since testsrc2 rounds an odd size DOWN to
# even without a word (99x61 comes out 98x60) — encoded by ONE drishti encoder at qindex Q in blocks of size B: a key frame, then
# F - 1 inter frames, every block GLOBALMV off LAST_FRAME, its residual coded, skip where it quantizes to nothing; at
# 128x128 superblocks with _s128 (the probe proves the stream's use_128x128_superblock is the one the case names); the
# key frame deciding what D says (no _d, nothing). A case must be shown to be what it names — the decoder reads F - 1
# INTER_FRAMEs (enc-check's own reading, and the vector probe's frame_type count), every one of their MI cells an inter
# block and a GLOBALMV one — or it would prove nothing. Then, all hard:
#  - drishti-enc-check's own: decoding the .ivf it wrote, a temporal unit at a time, drishti outputs exactly the
#    reconstruction the encoder returned for every picture (and, at qindex 0, every reconstruction is its picture);
#  - vs_judge: drishti's output is aomdec's, frame for frame, and dav1d agrees with aomdec;
#  - at qindex 0, aomdec's output IS the source clip, byte for byte, every frame.
# So the inter frames mean, to two decoders drishti had no hand in, exactly the pictures the encoder says it coded —
# their prediction read from the reference frames those decoders hold, their residual and their skips.
#
# With the motion bit (32, 0.8.8 bite 3) the inter frames search motion and choose each block's mode by RD, and a
# _pan case scrolls the clip (ffmpeg's scroll filter, PAN_VF: about 2.3 and 0.9 samples a frame at 176x144). A motion
# case must be shown to have searched — the decoder reads NEWMV blocks and moving blocks (whether a pan's vectors come
# out sub-sample is the content's, not the search's, to say: at 72x40 the scroll is about one whole sample a frame and
# the search rightly finds whole-sample vectors; the sub-sample search is held by the unit suite's exact quarter- and
# half-sample answers); a case without the bit must be bite 2's stream byte for byte
# (tests/repro/enc-inter-d0.md5, made by the bite-2 encoder) and every block GLOBALMV.
#
# With the references bit (64, 0.8.8 bite 4) the inter frames keep three pictures in a ring and a GOLDEN one, and each
# block chooses among them by RD. A references case must have that structure in every inter frame header, as the
# vector probe reads it (ref_ring); a case without the bit must be bite 2's or bite 3's stream byte for byte
# (tests/repro/enc-inter-d0.md5 and enc-inter-motion.md5, the latter made by the bite-3 encoder before any bite-4
# change). A _flip case alternates two pictures, A B A B ...: lossless, every cell after the second picture must be off
# the picture two back — LAST2, or the key frame as GOLDEN — the only exact prediction there is.
#
# With the intra bit (128, 0.8.9 bite 1) an inter frame's block may be intra, chosen by RD against the inter
# candidates, so "every cell inter" holds only without it, and so do the md5 anchors. A _cut case is a scene cut
# (testsrc2, then mandelbrot); a _cutflat case is a testsrc2 picture then pictures of flat grey, every sample exactly
# half the range: lossless, the first inter frame's only exact prediction is intra (DC_PRED), so a whole frame's worth
# of cells must be intra.
#
# With the inter partition bit (256, 0.8.9 bite 2) each inter superblock's partition is searched by RD, down to blocks
# of B, and the md5 anchors no longer apply. A partition case must be shown to have searched: the decoder reads more
# than one block size in its inter frames (without the bit every block is B: SPLIT above B, NONE at it).
#
# With the compound bit (512, 0.8.9 bite 3) a block may average two references, chosen by RD. A compound case (other
# than A B A B, whose lossless pictures one reference predicts exactly) must read compound blocks.
#
# With the filter bit (1024, 0.8.9 bite 4) the frames are SWITCHABLE and each block's interpolation filter is chosen by
# RD. A filter case with the motion search (whose sub-sample vectors give the filters something to differ on) must
# read blocks whose filter is not the regular one.
#
# With the deblocking bit (2048, 0.8.9 bite 5) every frame's loop filter levels are searched (the key frame's too). A
# lossy deblocking case must read a filtered frame; a lossless one must read none (5.9.11 codes no loop filter there).
#
# With the CDEF bit (4096, 0.8.9 bite 6) every frame's CDEF strengths and each 64x64's index are searched (the key
# frame's too). A lossy CDEF case must read a frame with a CDEF strength; a lossless one must read none.
#
# With the loop restoration bit (8192, 0.8.9 bite 7) every frame's lr_params and each restoration unit's self-guided
# parameters are searched (the key frame's too). A lossy restoration case must read a frame that restores a plane; a
# lossless one must read none (5.9.20 codes no lr_params there). An _lrunits case must read a frame whose luma plane
# restores in more than one unit (the vector probe's lr_units_y), where the RefSgrXqd predictor runs from unit to unit
# and use_sgrproj's CDF adapts within the frame. A frame as small as 17x9 never pays a unit's bits, so the odd
# geometry is 99x61's.
#
# With the Wiener bit (16384, 0.8.9 bite 8) each restoration unit's Wiener filter is searched too — alone, or with the
# self-guided filter (8192), when a plane of more than one unit may also be RESTORE_SWITCHABLE. The same rules hold for
# it (a lossy case restores a frame, a lossless one none). An _lrwiener case must read a unit coded with the Wiener
# filter (enc-check's lrw); an _lrswitch case a RESTORE_SWITCHABLE plane, and units of both filters (lrsw, lrw, lrs).
#
# With the compound-type bit (32768, 0.8.9 bite 9, with 512) every compound candidate is tried again as
# distance-weighted, wedge and difference-weighted compound. A lossy case must read a cell of one of those types (the
# decoder's CompGroupIdxs / CompoundIdxs: enc-check's masked and distwtd); a _ctm case a masked cell (comp_group_idx
# 1), a _ctd case a distance-weighted one (compound_idx 0).
#
# With the inter-intra bit (65536, 0.8.9 bite 10, within the inter decision 32, 64 or 128 turns on) every
# single-reference candidate of 8x8 to 32x32 is tried again blended with an intra prediction, smooth and wedge. A lossy
# case must read an inter-intra cell (RefFrame[ 1 ] INTRA_FRAME after an inter RefFrame[ 0 ]: enc-check's ii); so must
# an _ii case, lossless ones too.
#
# With the motion-mode bit (131072, 0.8.9 bite 11, within the inter decision 32, 64 or 128 turns on) every inter frame
# codes is_motion_mode_switchable and allow_warped_motion, and every single-reference candidate is tried again with
# OBMC and with local warp. A lossy case must read a cell of one of them (the decoder's grid: enc-check's obmc and
# warp); an _obmc case an OBMC cell, a _warp case a LOCALWARP one, lossless ones too.
#
# EACH FRAME'S QINDEX (0.8.10 bite 2): the vector probe must read base_q_idx Q in every frame header — or, in an _rcq
# case (enc-check's RC 1: av1_encoder_set_rc AV1ENC_RC_Q), libaom's AOM_Q ladder around Q, frame by frame, as
# scripts/refs/qladder_ref.py --seq Q BITDEPTH F prints it (libaom's arithmetic, from libaom's tables; without python3
# the case is skipped, never passed). So a stream whose frames change qindex — the key frame at a quarter of Q's step,
# the eighth at half, a lossless key frame below lossy ones at the smallest Q — decodes in aomdec and dav1d to the
# encoder's reconstruction; where the ladder puts the key frame at 0 (Q 8 at 8 bits), aomdec's first picture must be
# the source's, byte for byte, the pictures after it lossy. An _rcq case's stream is no earlier bite's, so the md5
# anchors do not apply to it.
#
# RATE CONTROL (0.8.10 bite 3): a _vbrK case codes with drishti's rate controller (enc-check's RC 2:
# av1_encoder_set_bitrate K kb/s at 30 pictures a second, av1_encoder_set_rc AV1ENC_RC_VBR; QINDEX unused), which
# chooses each picture's qindex. scripts/refs/rc_ref.py --replay, the controller written out again, is run over the
# stream's own temporal unit sizes and the trial enc-check reports (the first picture coded once to calibrate, which no
# temporal unit carries): the trial's qindex must be enc-check's, and every frame's base_q_idx as the probe reads it
# must be the replay's (without python3 the case is skipped, never passed). Then the target must be HIT: the stream's
# bits over the clip's length at 30 pictures a second within VBR_TOL_BP basis points of K. An _nat case codes
# natural pictures (libaom's published av1-1-b8-02-allintra, as aomdec decodes it, scaled; skipped without the
# corpus): a montage of short shots, a scene cut every 3 to 6 pictures. Measured at bite 5 (the model refitted):
# deciding motion and references, every case within 1.7% (natural pictures +162 bp the most); deciding everything
# over 24 pictures, -121 and -334 bp — the last frames' misses, which no frame after them repays (ADR 0004). The gate
# is 5%.
# A _cbrK case (bite 4) codes with CBR (RC 3): through a buffer of 6000 ms starting at 4000 (libaom's defaults), or
# with _bufM of M ms starting at M / 2. Its replay is the CBR controller's, its rate within VBR_TOL_BP of K, and the
# buffer as a decoder keeps it (libaom's update_buffer_level: each picture's bits taken, then a picture's share of the
# channel added, held at the size) must never run dry. A picture that would have run it dry is coded again (bite 5):
# every attempt discarded, which enc-check prints (RC recode) and no stream carries, goes to the replay, and must be
# at the qindex the replay has come to, and the picture kept one the controller keeps. A _cqK case codes with CQ
# (RC 4): K kb/s, never below qindex Q; its replay is the CQ controller's, every frame's base_q_idx at least Q, and
# its rate at most VBR_TOL_BP over K (where the floor binds, a CQ clip spends less: the target is a ceiling).
VBR_TOL_BP=500
PAN_VF="scroll=horizontal=0.013:vertical=0.006"
# _zoom's turn and zoom about the centre (bite 12: a camera's global motion, which libaom's estimate models)
ZOOM_VF="rotate=a='0.006*n':c=black,zoompan=z='1.12+0.012*in':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1"
INTER_CASES="int420_176x144_q60_b9_f6 int420ll_176x144_q0_b9_f4 int444_160x120_q90_b6_f4 int422b10_72x40_q80_b3_f4 \
intmono_99x61_q100_b3_f4 int420_99x61_q30_b3_f4 int420b12_64x64_q40_b12_f3 int420_17x9_q50_b3_f5 \
int420_352x288_q60_b15_f4_s128 int444b10ll_96x64_q0_b9_f3_s128 int422_200x136_q120_b12_f3_s128 \
int420_176x144_q60_b3_f4_d31 int420_352x288_q60_b6_f3_s128_d31 \
int420_176x144_q60_b6_f6_pan_d32 int420ll_176x144_q0_b9_f4_pan_d32 int444_160x120_q90_b6_f4_pan_d32 \
int422b10_72x40_q80_b3_f4_pan_d32 intmono_99x61_q100_b3_f4_pan_d32 int420b12_64x64_q40_b12_f3_pan_d32 \
int420_352x288_q60_b15_f3_pan_s128_d32 int444b10ll_96x64_q0_b9_f3_pan_s128_d32 \
int420_176x144_q60_b3_f4_pan_d63 \
int420_176x144_q60_b6_f6_pan_d96 int420ll_176x144_q0_b9_f5_pan_d96 int444_160x120_q90_b6_f5_pan_d96 \
int422b10_72x40_q80_b3_f5_pan_d96 intmono_99x61_q100_b3_f5_pan_d96 int420_352x288_q60_b15_f4_pan_s128_d96 \
int444b10ll_96x64_q0_b9_f4_pan_s128_d96 int420_176x144_q60_b6_f5_pan_d64 int420_176x144_q60_b3_f5_pan_d127 \
int420_64x64_q60_b6_f18_pan_d96 int420ll_176x144_q0_b6_f5_flip_d96 int420_176x144_q60_b6_f6_flip_d96 \
int420_176x144_q60_b6_f6_pan_d224 int420ll_176x144_q0_b9_f5_pan_d224 int444_160x120_q90_b6_f5_pan_d224 \
int422b10_72x40_q80_b3_f5_pan_d224 intmono_99x61_q100_b3_f5_pan_d224 int420_352x288_q60_b15_f4_pan_s128_d224 \
int444b10ll_96x64_q0_b9_f4_pan_s128_d224 int420_176x144_q60_b6_f6_cut_d224 int420ll_176x144_q0_b6_f4_cutflat_d192 \
int420_176x144_q60_b6_f5_pan_d128 int420_176x144_q60_b3_f5_pan_d255 \
int420_176x144_q60_b3_f4_pan_d352 int420_176x144_q60_b3_f4_pan_d511 int420ll_176x144_q0_b3_f3_pan_d480 \
int444_160x120_q90_b3_f3_pan_d480 int422b10_72x40_q80_b3_f4_pan_d480 intmono_99x61_q100_b3_f4_pan_d480 \
int420_176x144_q60_b3_f3_pan_s128_d480 int444b10ll_96x64_q0_b3_f3_pan_s128_d480 int420_176x144_q60_b3_f4_d256 \
int420ll_176x144_q0_b3_f5_flip_d352 int420ll_176x144_q0_b3_f4_cutflat_d448 int420_17x9_q50_b3_f4_d448 \
int420_176x144_q60_b6_f6_pan_d608 int420_176x144_q60_b3_f5_pan_d1023 int420ll_176x144_q0_b6_f4_pan_d608 \
int444_160x120_q90_b6_f4_pan_d608 int422b10_72x40_q80_b3_f5_pan_d608 intmono_99x61_q100_b3_f5_pan_d608 \
int420_352x288_q60_b15_f4_pan_s128_d608 int420b12_64x64_q40_b6_f4_pan_s128_d608 \
int422_200x136_q120_b6_f4_pan_s128_d608 int420_176x144_q60_b6_f5_d576 int420ll_176x144_q0_b6_f5_flip_d576 \
int420_176x144_q60_b6_f6_cut_d736 \
int420_176x144_q60_b6_f5_pan_d1632 int420_176x144_q60_b3_f4_pan_d2047 int420ll_176x144_q0_b6_f4_pan_d1120 \
int444_160x120_q90_b6_f4_pan_d1120 int422b10_72x40_q80_b3_f5_pan_d1120 intmono_99x61_q100_b3_f5_pan_d1120 \
int420b12_64x64_q40_b6_f4_pan_s128_d1120 int422_200x136_q120_b6_f4_pan_s128_d1632 int420_176x144_q60_b6_f6_cut_d1760 \
int420_176x144_q120_b6_f4_pan_d3680 int420_176x144_q120_b3_f4_pan_d4095 int444_160x120_q140_b6_f4_pan_d2144 \
int422b10_72x40_q140_b3_f4_pan_d2144 intmono_99x61_q160_b3_f4_pan_d2144 int420b12_64x64_q100_b6_f3_pan_s128_d2144 \
int420_352x288_q120_b15_f3_pan_s128_d2144 int420_176x144_q160_b6_f5_cut_d3808 int420ll_176x144_q0_b6_f3_pan_d2144 \
int420_17x9_q200_b3_f3_d2048 \
int420_176x144_q120_b6_f4_pan_d7776 int420_176x144_q120_b3_f3_pan_d8191 int444_160x120_q140_b6_f3_pan_d6240 \
int422b10_72x40_q140_b3_f4_pan_d6240 intmono_99x61_q160_b3_f4_pan_d6240 int420b12_64x64_q100_b6_f3_pan_s128_d6240 \
int420_352x288_q120_b15_f3_pan_s128_d6240 int420_176x144_q160_b6_f5_cut_d7904 int420ll_176x144_q0_b6_f3_pan_d6240 \
int420_17x9_q200_b3_f3_d4096 \
int420_176x144_q120_b6_f4_pan_d15968 int420_176x144_q120_b3_f3_pan_d16383 int444_160x120_q140_b6_f3_pan_d14432 \
int422b10_72x40_q140_b3_f4_pan_d14432 intmono_99x61_q160_b3_f4_pan_d14432 int420b12_64x64_q100_b6_f3_pan_s128_d14432 \
int420_352x288_q120_b15_f3_pan_s128_d14432 int420_176x144_q160_b6_f5_cut_d16096 int420ll_176x144_q0_b6_f3_pan_d14432 \
int420_99x61_q160_b3_f4_pan_d8192 int420_352x288_q160_b6_f3_pan_lrunits_d8192 int420_352x288_q120_b6_f3_cut_lrunits_d8192 \
int420_176x144_q120_b6_f4_pan_d32352 int420_176x144_q120_b3_f3_pan_d32767 \
int444_160x120_q140_b6_f3_pan_lrwiener_d30816 int422b10_72x40_q140_b3_f4_pan_lrwiener_d30816 \
intmono_99x61_q160_b3_f4_pan_lrwiener_d16480 int420b12_64x64_q100_b6_f3_pan_s128_d30816 \
int420_352x288_q120_b15_f3_pan_s128_lrunits_lrswitch_d30816 int420_176x144_q160_b6_f5_cut_lrwiener_d32480 \
int420ll_176x144_q0_b6_f3_pan_d30816 int420_99x61_q160_b3_f4_pan_lrwiener_d16384 \
int420_352x288_q160_b6_f3_pan_lrunits_d24576 int420_352x288_q120_b6_f3_cut_lrunits_lrwiener_d16384 \
int420_176x144_q60_b6_f6_pan_ctm_ctd_d33376 int420_176x144_q60_b3_f5_pan_d34784 \
int444_160x120_q90_b6_f4_pan_ctm_ctd_d33376 int422b10_72x40_q80_b3_f5_pan_ctm_ctd_d33376 \
intmono_99x61_q100_b3_f5_pan_ctm_ctd_d33376 int420_352x288_q60_b15_f4_pan_s128_ctm_ctd_d33376 \
int420b12_64x64_q40_b6_f4_pan_s128_ctm_d33376 int420ll_176x144_q0_b6_f5_pan_ctm_d33376 \
int420_176x144_q60_b6_f6_cut_ctm_ctd_d33376 int420_176x144_q120_b3_f3_pan_d65535 \
int422_200x136_q120_b6_f4_pan_s128_ctm_ctd_d33376 int420_99x61_q100_b3_f5_pan_ctm_ctd_d33376 \
int420_176x144_q60_b6_f6_pan_ii_d65632 int420_176x144_q60_b3_f5_pan_ii_d100320 int444_160x120_q90_b6_f4_pan_ii_d65632 \
int422b10_72x40_q80_b3_f5_pan_ii_d65632 intmono_99x61_q100_b3_f5_pan_ii_d65632 \
int420_352x288_q60_b15_f4_pan_s128_ii_d65632 int420b12_64x64_q40_b6_f4_pan_s128_ii_d65632 \
int420ll_176x144_q0_b6_f5_pan_ii_d65632 int420_176x144_q60_b6_f6_cut_ii_d65632 int420_176x144_q120_b3_f3_pan_ii_d131071 \
int422_200x136_q120_b6_f4_pan_s128_ii_d65632 int420_99x61_q100_b3_f5_pan_ii_d98912 \
int420_176x144_q60_b6_f6_pan_obmc_warp_d131168 int420_176x144_q60_b3_f5_pan_obmc_warp_d131424 \
int444_160x120_q90_b6_f4_pan_obmc_warp_d131168 int422b10_72x40_q80_b3_f5_pan_obmc_warp_d131168 \
intmono_99x61_q100_b3_f5_pan_obmc_warp_d131168 int420_352x288_q60_b15_f4_pan_s128_obmc_warp_d131168 \
int420b12_64x64_q40_b6_f4_pan_s128_obmc_warp_d131168 int420ll_176x144_q0_b6_f5_pan_obmc_d131168 \
int420_176x144_q60_b6_f6_cut_obmc_warp_d131168 int420_176x144_q120_b3_f3_pan_obmc_warp_d262143 \
int422_200x136_q120_b6_f4_pan_s128_obmc_warp_d131168 int420_99x61_q100_b3_f5_pan_obmc_warp_d132192 \
int420_176x144_q120_b6_f10_pan_rcq_d96 int420_64x64_q8_b6_f10_pan_rcq_d96 int422b10_72x40_q100_b3_f9_pan_rcq_d96 \
int420b12_64x64_q60_b6_f9_pan_s128_rcq_d96 intmono_99x61_q200_b3_f9_pan_rcq_d96 int444_160x120_q255_b6_f3_pan_rcq_d96 \
int420_176x144_q120_b3_f4_pan_rcq_d262143 \
int420_176x144_q120_b6_f64_pan_vbr200_d96 int420_176x144_q120_b6_f64_pan_vbr800_d96 \
int420_177x145_q120_b6_f64_pan_vbr400_d96 int420_176x144_q120_b6_f39_nat_vbr300_d96 \
int420_176x144_q120_b6_f39_nat_vbr1200_d96 int422b10_72x40_q100_b3_f48_pan_vbr60_d96 \
int420b12_64x64_q60_b6_f32_pan_s128_vbr100_d96 intmono_99x61_q200_b3_f32_pan_vbr30_d96 \
int444_160x120_q120_b6_f24_pan_vbr500_d96 int420_176x144_q120_b6_f16_vbr100_d0 \
int420_96x64_q120_b3_f24_pan_vbr100_d262143 int420_96x64_q120_b3_f24_nat_vbr150_d262143 \
int420_176x144_q120_b6_f64_pan_cbr400_d96 int420_176x144_q120_b6_f39_nat_cbr300_buf250_d96 \
int420_177x145_q120_b6_f64_pan_cbr800_buf1000_d96 int422b10_72x40_q100_b3_f48_pan_cbr60_buf500_d96 \
int420b12_64x64_q60_b6_f32_pan_s128_cbr100_buf250_d96 int420_176x144_q100_b6_f64_pan_cq800_d96 \
int420_176x144_q120_b6_f39_nat_cq300_d96 intmono_99x61_q200_b3_f32_pan_cq30_d96"
# the vector probe's output on stdin: 1 when every inter frame k (the k-th after the key frame) points LAST_FRAME at slot
# ( k - 1 ) mod 3, LAST2 at ( k - 2 ) mod 3, LAST3 at k mod 3 and the other four at slot 3 (GOLDEN), and refreshes slot
# k mod 3 and, when 16 divides k, slot 3 — the encoder's reference structure (0.8.8 bite 4) — else 0
ref_ring() {
    awk '
        /^ *frame_type=/ { k++ }
        /^ *ref_frame_idx=/ { if (k > 1) { j = k - 1; split($0, a, "=")
            if (a[2] != ((j + 2) % 3) "," ((j + 1) % 3) "," (j % 3) ",3,3,3,3") bad++ } }
        /^ *refresh_frame_flags=/ { if (k > 1) { j = k - 1; split($0, a, "="); want = 2 ^ (j % 3)
            if (j % 16 == 0) want += 8
            if (a[2] + 0 != want) bad++ } }
        END { print ((bad == 0 && k > 1) ? 1 : 0) }'
}
# testsrc2 at w x h (made at the next even size and cropped in 4:4:4, as _scr) with five copies of a 40x40 mandelbrot
# icon stamped over it (_icons, 0.8.10 bite 8): screen content by libaom's rule, whose icons no palette codes and whose
# later copies an intra block copy codes exactly — the first in superblock row 0, the rest far enough below and right of
# it that is_mv_valid's delay and wavefront let a block reach it. Then vf, then the pixel format.
icons_src() { # w h fr pf vf out
    local w="$1" h="$2" fr="$3" pf="$4" vf="$5" out="$6"
    ffmpeg -loglevel error -y -f lavfi -i "testsrc2=size=$((w + w % 2))x$((h + h % 2)):rate=30" \
        -f lavfi -i "mandelbrot=size=40x40:rate=30" -filter_complex \
        "[1]format=yuv444p,split=5[a][b][c][d][e];[0]format=yuv444p,crop=${w}:${h}:0:0[bg];\
[bg][a]overlay=$((w * 24 / 352)):12[p];[p][b]overlay=$((w * 104 / 352)):$((h * 140 / 288))[q];\
[q][c]overlay=$((w * 200 / 352)):$((h * 140 / 288))[s];[s][d]overlay=$((w * 40 / 352)):$((h * 212 / 288))[t];\
[t][e]overlay=$((w * 280 / 352)):$((h * 220 / 288))${vf:+,$vf},format=$pf" \
        -frames:v "$fr" -f rawvideo "$out" 2>/dev/null
}
intercase() { # name = intKIND_WxH_qQ_bB_fF[_pan|_flip][_s128][_lrunits][_lrwiener|_lrswitch][_ctm][_ctd][_ii][_obmc]
    #                    [_warp][_rcq|_vbrK|_cbrK|_cqK][_bufM][_nat][_scr][_icons][_dD] (five tokens at most)
    local n="$1" kind geo qs bs fs t1 t2 t3 t4 t5
    IFS=_ read -r kind geo qs bs fs t1 t2 t3 t4 t5 <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" q="${qs#q}" b="${bs#b}" fr="${fs#f}" sb=64 pf bd fmt out sbw=0 dec=0 tk
    local src=testsrc2 vf="" pan=0 flip=0 lrunits=0 lrwiener=0 lrswitch=0 ctm=0 ctd=0 iitok=0 obmctok=0 warptok=0
    local rcq=0 vbrk=0 rcm=0 rcmode=2 bufms=6000 initms=4000 zoom=0
    if [ $((w % 2)) -ne 0 ] || [ $((h % 2)) -ne 0 ]; then src=mandelbrot; fi
    for tk in "${t1:-}" "${t2:-}" "${t3:-}" "${t4:-}" "${t5:-}"; do
        case "$tk" in
            pan) vf="$PAN_VF"; pan=1 ;;
            flip) flip=1 ;;
            cut) flip=2 ;;
            cutflat) flip=3 ;;
            s128) sb=128; sbw=1 ;;
            lrunits) lrunits=1 ;;
            lrwiener) lrwiener=1 ;;
            lrswitch) lrswitch=1 ;;
            ctm) ctm=1 ;;
            ctd) ctd=1 ;;
            ii) iitok=1 ;;
            obmc) obmctok=1 ;;
            warp) warptok=1 ;;
            rcq) rcq=1 ;;
            vbr[0-9]*) vbrk="${tk#vbr}" ;;
            cbr[0-9]*) vbrk="${tk#cbr}"; rcmode=3 ;;
            cq[0-9]*) vbrk="${tk#cq}"; rcmode=4 ;;
            buf[0-9]*) bufms="${tk#buf}"; initms=$((${tk#buf} / 2)) ;;
            nat) src=natural ;;
            zoom) zoom=1 ;;
            scr) src=testsrc2crop ;;
            icons) src=icons ;;
            d[0-9]|d[0-9][0-9]|d[0-9][0-9][0-9]|d[0-9][0-9][0-9][0-9]|d[0-9][0-9][0-9][0-9][0-9]|d[0-9][0-9][0-9][0-9][0-9][0-9])
                dec="${tk#d}" ;;
            d[0-9][0-9][0-9][0-9][0-9][0-9][0-9] | d[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]) dec="${tk#d}" ;;
            "") ;;
            *) echo "  $n: SETUP FAILED (unknown case token $tk)"; fail=$((fail+1)); return ;;
        esac
    done
    case "$kind" in
        int420|int420ll) pf=yuv420p;     bd=8;  fmt=1 ;;
        int420b12)       pf=yuv420p12le; bd=12; fmt=1 ;;
        int422)          pf=yuv422p;     bd=8;  fmt=2 ;;
        int422b10)       pf=yuv422p10le; bd=10; fmt=2 ;;
        int444)          pf=yuv444p;     bd=8;  fmt=3 ;;
        int444b10ll)     pf=yuv444p10le; bd=10; fmt=3 ;;
        int422b12)       pf=yuv422p12le; bd=12; fmt=2 ;;
        intmono)         pf=gray;        bd=8;  fmt=0 ;;
        intmonob10)      pf=gray10le;    bd=10; fmt=0 ;;
        intmonob12)      pf=gray12le;    bd=12; fmt=0 ;;
        *) echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    if [ "$rcq" = "1" ]; then rcm=1; fi
    if [ "$vbrk" != "0" ]; then
        case "$vbrk$bufms" in *[!0-9]*) echo "  $n: SETUP FAILED (a bad rate token)"; fail=$((fail+1)); return ;; esac
        rcm=$rcmode
    fi
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.src.yuv" "${WORK:?}/$n.ll.yuv" build/enc-input.yuv build/enc-input.cfg \
      build/enc-out.ivf
    if [ "$src" = "natural" ]; then
        if [ ! -s "$VDIR/av1-1-b8-02-allintra.ivf" ]; then
            skip_case "$n" "no $VDIR/av1-1-b8-02-allintra.ivf (the published corpus)"; return
        fi
        # _zoom (bite 12): the first picture again and again, each turned 0.006 radians more and zoomed 1.2% more
        local natvf="scale=${w}:${h}"
        if [ "$zoom" = "1" ]; then natvf="loop=loop=-1:size=1,$ZOOM_VF:s=${w}x${h}:fps=30"; fi
        aomdec --rawvideo -o "$WORK/$n.nat.yuv" "$VDIR/av1-1-b8-02-allintra.ivf" >/dev/null 2>&1 \
            && ffmpeg -loglevel error -y -f rawvideo -pix_fmt yuv420p -s 352x288 -i "$WORK/$n.nat.yuv" \
              -vf "$natvf" -frames:v "$fr" -pix_fmt "$pf" -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null \
            || { echo "  $n: SETUP FAILED (aomdec / ffmpeg)"; fail=$((fail+1)); return; }
    elif [ "$flip" = "2" ] || [ "$flip" = "3" ]; then
        # a scene cut: testsrc2 for half the pictures, then mandelbrot (cut) — or one testsrc2 picture, then pictures of
        # flat grey, every sample exactly half the range (cutflat), written byte for byte
        local half=$((fr / 2))
        if [ "$flip" = "3" ]; then half=1; fi
        ffmpeg -loglevel error -y -f lavfi -i "testsrc2=size=${w}x${h}:rate=30" -frames:v "$half" -pix_fmt "$pf" \
            -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
        if [ "$flip" = "2" ]; then
            ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v $((fr - half)) \
                -pix_fmt "$pf" -f rawvideo "$WORK/$n.b.yuv" 2>/dev/null \
                || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
            cat "$WORK/$n.b.yuv" >> "$WORK/$n.src.yuv"
        else
            if [ "$bd" != "8" ]; then echo "  $n: SETUP FAILED (cutflat is 8-bit only)"; fail=$((fail+1)); return; fi
            local fsz=$(( $(stat -c %s "$WORK/$n.src.yuv") * (fr - 1) ))
            head -c "$fsz" /dev/zero | tr '\0' '\200' >> "$WORK/$n.src.yuv"
        fi
    elif [ "$flip" = "1" ]; then
        # A B A B ...: a testsrc2 picture and a mandelbrot picture, alternating (even sizes: testsrc2 rounds odd ones)
        ffmpeg -loglevel error -y -f lavfi -i "testsrc2=size=${w}x${h}:rate=30" -frames:v 1 -pix_fmt "$pf" \
            -f rawvideo "$WORK/$n.a.yuv" 2>/dev/null && ffmpeg -loglevel error -y -f lavfi \
            -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v 1 -pix_fmt "$pf" -f rawvideo "$WORK/$n.b.yuv" 2>/dev/null \
            || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
        local fk=0
        : > "$WORK/$n.src.yuv"
        while [ "$fk" -lt "$fr" ]; do
            if [ $((fk % 2)) -eq 0 ]; then cat "$WORK/$n.a.yuv"; else cat "$WORK/$n.b.yuv"; fi >> "$WORK/$n.src.yuv"
            fk=$((fk + 1))
        done
    elif [ "$src" = "icons" ]; then
        icons_src "$w" "$h" "$fr" "$pf" "$vf" "$WORK/$n.src.yuv" \
            || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    elif [ "$src" = "testsrc2crop" ]; then
        # screen content at any size (_scr, 0.8.10 bite 7): testsrc2 at the next even size, cropped (in 4:4:4: a
        # subsampled crop rounds an odd size down too)
        ffmpeg -loglevel error -y -f lavfi -i "testsrc2=size=$((w + w % 2))x$((h + h % 2)):rate=30" \
            -vf "format=yuv444p,crop=${w}:${h}:0:0${vf:+,$vf}" -frames:v "$fr" -pix_fmt "$pf" -f rawvideo \
            "$WORK/$n.src.yuv" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    else
        ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30" ${vf:+-vf "$vf"} -frames:v "$fr" \
            -pix_fmt "$pf" -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null \
            || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    fi
    cp "$WORK/$n.src.yuv" build/enc-input.yuv
    if [ "$rcm" = "3" ]; then
        echo "$w $h $bd $fmt $q $b $sb $dec $fr $rcm $((vbrk * 1000)) $bufms $initms" > build/enc-input.cfg
    elif [ "$rcm" -ge 2 ]; then
        echo "$w $h $bd $fmt $q $b $sb $dec $fr $rcm $((vbrk * 1000))" > build/enc-input.cfg
    else
        echo "$w $h $bd $fmt $q $b $sb $dec $fr $rcm" > build/enc-input.cfg
    fi
    out=$(timeout $((600 * CONF_TMUL)) ./build/drishti-enc-check 2>&1)
    if [ $? -ne 0 ] || ! echo "$out" | grep -q '^SUMMARY ok'; then
        echo "  $n: REGRESSED (the encoder's own check: $(echo "$out" | tr '\n' ' '))"; fail=$((fail+1)); return
    fi
    cp build/enc-out.ivf "$WORK/$n.ivf"
    local nint cells ninter ngm nskip nnew nmov nsub nl nl2 nl3 ngd nbsz ncomp nfilt nlf ncdef nlr nlrw nlrs nlrsw
    local nmask ndist nii nobmc nwarp n8
    nint=$(echo "$out" | sed -n 's/^INTER frames=\([0-9]*\) .*/\1/p')
    nl=$(echo "$out" | sed -n 's/^INTER .* last=\([0-9]*\) .*/\1/p')
    nl2=$(echo "$out" | sed -n 's/^INTER .* last2=\([0-9]*\) .*/\1/p')
    nl3=$(echo "$out" | sed -n 's/^INTER .* last3=\([0-9]*\) .*/\1/p')
    ngd=$(echo "$out" | sed -n 's/^INTER .* golden=\([0-9]*\) .*/\1/p')
    cells=$(echo "$out" | sed -n 's/^INTER .* cells=\([0-9]*\) .*/\1/p')
    ninter=$(echo "$out" | sed -n 's/^INTER .* inter=\([0-9]*\) .*/\1/p')
    ngm=$(echo "$out" | sed -n 's/^INTER .* globalmv=\([0-9]*\) .*/\1/p')
    nnew=$(echo "$out" | sed -n 's/^INTER .* newmv=\([0-9]*\) .*/\1/p')
    nmov=$(echo "$out" | sed -n 's/^INTER .* moving=\([0-9]*\) .*/\1/p')
    nsub=$(echo "$out" | sed -n 's/^INTER .* subpel=\([0-9]*\) .*/\1/p')
    nskip=$(echo "$out" | sed -n 's/^INTER .* skip=\([0-9]*\).*/\1/p')
    nbsz=$(echo "$out" | sed -n 's/^INTER .* bsizes=\([0-9]*\).*/\1/p')
    ncomp=$(echo "$out" | sed -n 's/^INTER .* comp=\([0-9]*\).*/\1/p')
    nmask=$(echo "$out" | sed -n 's/^INTER .* masked=\([0-9]*\).*/\1/p')
    ndist=$(echo "$out" | sed -n 's/^INTER .* distwtd=\([0-9]*\).*/\1/p')
    nii=$(echo "$out" | sed -n 's/^INTER .* ii=\([0-9]*\).*/\1/p')
    nfilt=$(echo "$out" | sed -n 's/^INTER .* filt=\([0-9]*\).*/\1/p')
    nlf=$(echo "$out" | sed -n 's/^INTER .* lf=\([0-9]*\).*/\1/p')
    ncdef=$(echo "$out" | sed -n 's/^INTER .* cdef=\([0-9]*\).*/\1/p')
    nlr=$(echo "$out" | sed -n 's/^INTER .* lr=\([0-9]*\).*/\1/p')
    nlrw=$(echo "$out" | sed -n 's/^INTER .* lrw=\([0-9]*\).*/\1/p')
    nlrs=$(echo "$out" | sed -n 's/^INTER .* lrs=\([0-9]*\).*/\1/p')
    nlrsw=$(echo "$out" | sed -n 's/^INTER .* lrsw=\([0-9]*\).*/\1/p')
    nobmc=$(echo "$out" | sed -n 's/^INTER .* obmc=\([0-9]*\).*/\1/p')
    nwarp=$(echo "$out" | sed -n 's/^INTER .* warp=\([0-9]*\).*/\1/p')
    n8=$(echo "$out" | sed -n 's/^INTER .* eighth=\([0-9]*\).*/\1/p')
    local trc trl trk trb
    trc=$(echo "$out" | sed -n 's/^TRELLIS calls=\([0-9]*\).*/\1/p')
    trl=$(echo "$out" | sed -n 's/^TRELLIS .* lowered=\([0-9]*\).*/\1/p')
    trk=$(echo "$out" | sed -n 's/^TRELLIS .* ctx_checked=\([0-9]*\).*/\1/p')
    trb=$(echo "$out" | sed -n 's/^TRELLIS .* ctx_bad=\([0-9]*\).*/\1/p')
    local gmc gmk gmf gmx
    gmc=$(echo "$out" | sed -n 's/^GM calls=\([0-9]*\).*/\1/p')
    gmk=$(echo "$out" | sed -n 's/^GM .* kept=\([0-9]*\).*/\1/p')
    gmf=$(echo "$out" | sed -n 's/^INTER .* gmframes=\([0-9]*\).*/\1/p')
    gmx=$(echo "$out" | sed -n 's/^INTER .* gmcells=\([0-9]*\).*/\1/p')
    local wrc wrm wrt wrw wru
    wrc=$(echo "$out" | sed -n 's/^WARPREF calls=\([0-9]*\).*/\1/p')
    wru=$(echo "$out" | sed -n 's/^WARPREF .* unfit=\([0-9]*\).*/\1/p')
    wrm=$(echo "$out" | sed -n 's/^WARPREF .* moved=\([0-9]*\).*/\1/p')
    wrt=$(echo "$out" | sed -n 's/^WARPREF .* trials=\([0-9]*\).*/\1/p')
    wrw=$(echo "$out" | sed -n 's/^WARPREF .* won=\([0-9]*\).*/\1/p')
    local kpy kpuv ipy ipuv npal
    kpy=$(echo "$out" | sed -n 's/^MODES .* paly=\([0-9]*\).*/\1/p')
    kpuv=$(echo "$out" | sed -n 's/^MODES .* paluv=\([0-9]*\).*/\1/p')
    ipy=$(echo "$out" | sed -n 's/^INTER .* paly=\([0-9]*\).*/\1/p')
    ipuv=$(echo "$out" | sed -n 's/^INTER .* paluv=\([0-9]*\).*/\1/p')
    npal=$(( ${kpy:-0} + ${kpuv:-0} + ${ipy:-0} + ${ipuv:-0} ))
    local kibc kibcells itrials
    kibc=$(echo "$out" | sed -n 's/^MODES .* ibc=\([0-9]*\).*/\1/p')
    kibcells=$(echo "$out" | sed -n 's/^MODES .* ibcells=\([0-9]*\).*/\1/p')
    # each intra block copy trial as k:q:no_bits:no_sse:ibc_bits:ibc_sse:kept, in the order coded (bite 8)
    itrials=$(echo "$out" | awk '/^IBC trial pic=/ { s = ""; for (i = 3; i <= 9; i++) { split($i, a, "=")
        s = s (i > 3 ? ":" : "") a[2] }; print s }' | paste -sd, -)
    if [ "${nint:-}" != "$((fr - 1))" ] || [ -z "$cells" ] || [ "$cells" -le 0 ] \
      || { [ $((dec & 128)) -eq 0 ] && [ "${ninter:-}" != "$cells" ]; }; then
        echo "  $n: SETUP FAILED (the decoder reads ${nint:-?} INTER_FRAMEs of $((fr - 1)), ${ninter:-?} inter" \
          "cells of ${cells:-?}: not the sequence the case names, it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ "$flip" = "3" ] && [ "$q" = "0" ] && [ $((dec & 128)) -ne 0 ] \
      && [ $((cells - ninter)) -lt $((cells / (fr - 1))) ]; then
        # lossless, a picture then flat grey: the first inter frame has one exact prediction per block — DC_PRED's,
        # flat grey from flat or no neighbours — and none off the reference, so every cell of it is intra
        echo "  $n: REGRESSED (a picture, then flat grey: $((cells - ninter)) intra cells, fewer than the" \
          "$((cells / (fr - 1))) of the first inter frame, whose only exact prediction is intra)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 256)) -ne 0 ] && [ "${nbsz:-0}" -lt 2 ]; then
        echo "  $n: SETUP FAILED (the partition search left ${nbsz:-?} block size(s) in the inter frames: it would" \
          "prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 512)) -ne 0 ] && [ "$flip" != "1" ] && [ "${ncomp:-0}" -le 0 ]; then
        echo "  $n: SETUP FAILED (the compound decision left no compound cell: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 1024)) -ne 0 ] && [ $((dec & 32)) -ne 0 ] && [ "${nfilt:-0}" -le 0 ]; then
        echo "  $n: SETUP FAILED (the filter decision left every block on the regular filter: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 2048)) -ne 0 ] && [ "$q" != "0" ] && [ "${nlf:-0}" -le 0 ]; then
        echo "  $n: SETUP FAILED (the level search left every frame unfiltered: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 2048)) -ne 0 ] && [ "$q" = "0" ] && [ "${nlf:-1}" != "0" ]; then
        echo "  $n: REGRESSED (lossless: ${nlf:-?} frame(s) code a loop filter level, which 5.9.11 does not code)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 4096)) -ne 0 ] && [ "$q" != "0" ] && [ "${ncdef:-0}" -le 0 ]; then
        echo "  $n: SETUP FAILED (the CDEF search left every frame at strength 0: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 4096)) -ne 0 ] && [ "$q" = "0" ] && [ "${ncdef:-1}" != "0" ]; then
        echo "  $n: REGRESSED (lossless: ${ncdef:-?} frame(s) code a CDEF strength, which 5.9.19 does not code)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & (8192 | 16384))) -ne 0 ] && [ "$q" != "0" ] && [ "${nlr:-0}" -le 0 ]; then
        echo "  $n: SETUP FAILED (the restoration search restored no frame: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & (8192 | 16384))) -ne 0 ] && [ "$q" = "0" ] && [ "${nlr:-1}" != "0" ]; then
        echo "  $n: REGRESSED (lossless: ${nlr:-?} frame(s) restore a plane, which 5.9.20 does not code)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 32768)) -ne 0 ] && [ $((dec & 512)) -ne 0 ] && [ "$q" != "0" ] \
      && [ $(( ${nmask:-0} + ${ndist:-0} )) -le 0 ]; then
        echo "  $n: SETUP FAILED (the compound-type search left every compound cell COMPOUND_AVERAGE: it would" \
          "prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 65536)) -ne 0 ] && [ $((dec & (32 | 64 | 128))) -ne 0 ] \
      && { [ "$q" != "0" ] || [ "$iitok" = "1" ]; } && [ "${nii:-0}" -le 0 ]; then
        echo "  $n: SETUP FAILED (the inter-intra search left no inter-intra cell: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 131072)) -ne 0 ] && [ $((dec & (32 | 64 | 128))) -ne 0 ] && [ "$q" != "0" ] \
      && [ $(( ${nobmc:-0} + ${nwarp:-0} )) -le 0 ]; then
        echo "  $n: SETUP FAILED (the motion-mode search left every block SIMPLE: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 524288)) -ne 0 ] && [ "$npal" -le 0 ]; then
        echo "  $n: SETUP FAILED (deciding palettes, no cell codes one: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 1048576)) -eq 0 ] && { [ "${kibc:-0}" != "0" ] || [ -n "$itrials" ]; }; then
        echo "  $n: REGRESSED (allow_intrabc ${kibc:-?}, or a trial, where the case may not code intra block copy)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 1048576)) -ne 0 ]; then
        # INTRA BLOCK COPY (bite 8): the key frame tried with it, the trial's choice the stream's, the rule held from
        # outside (cut_ref.py --ibc-trials: libaom's key frame RD cost, the stream's bits, aomdec's picture)
        local kept0 ires
        kept0=$(echo "$itrials" | tr ',' '\n' | awk -F: '$1 == 0 { print $7 }')
        if [ -z "$kept0" ] || [ "$kept0" != "1" ] || [ "${kibcells:-0}" -le 0 ]; then
            echo "  $n: SETUP FAILED (the key frame's trial ${kept0:-did not run}, ${kibcells:-?} block copy" \
              "cells: it would prove nothing)"
            fail=$((fail+1)); return
        fi
        if [ "${kibc:-}" != "$kept0" ]; then
            echo "  $n: REGRESSED (the trial kept ${kept0}, the stream's allow_intrabc is ${kibc:-?})"
            fail=$((fail+1)); return
        fi
        aomdec --rawvideo -o "$WORK/$n.dec.yuv" "$WORK/$n.ivf" >/dev/null 2>&1 \
            || { echo "  $n: SETUP FAILED (aomdec)"; fail=$((fail+1)); return; }
        ires=$(python3 scripts/refs/cut_ref.py --ibc-trials "$w" "$h" "$bd" "$fmt" "$WORK/$n.src.yuv" \
          "$WORK/$n.dec.yuv" "$WORK/$n.ivf" "$itrials" -) \
            || { echo "  $n: SETUP FAILED (scripts/refs/cut_ref.py)"; fail=$((fail+1)); return; }
        case "$ires" in
            trials\ ok\ *) ;;
            *) echo "  $n: REGRESSED (intra block copy: ${ires#trials })"; fail=$((fail+1)); return ;;
        esac
    fi
    if [ $((dec & 524288)) -eq 0 ] && [ "$npal" -ne 0 ]; then
        echo "  $n: REGRESSED ($npal cell(s) with a palette in a stream that may not code one)"
        fail=$((fail+1)); return
    fi
    if { [ "$obmctok" = "1" ] && [ "${nobmc:-0}" -le 0 ]; } || { [ "$warptok" = "1" ] && [ "${nwarp:-0}" -le 0 ]; }; then
        echo "  $n: SETUP FAILED (${nobmc:-?} OBMC and ${nwarp:-?} LOCALWARP cells: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if { [ "$ctm" = "1" ] && [ "${nmask:-0}" -le 0 ]; } || { [ "$ctd" = "1" ] && [ "${ndist:-0}" -le 0 ]; }; then
        echo "  $n: SETUP FAILED (${nmask:-?} masked and ${ndist:-?} distance-weighted compound cells: it would" \
          "prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ "$lrwiener" = "1" ] && [ "${nlrw:-0}" -le 0 ]; then
        echo "  $n: SETUP FAILED (no unit codes the Wiener filter: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ "$lrswitch" = "1" ] && { [ "${nlrsw:-0}" -le 0 ] || [ "${nlrw:-0}" -le 0 ] || [ "${nlrs:-0}" -le 0 ]; }; then
        echo "  $n: SETUP FAILED (${nlrsw:-?} RESTORE_SWITCHABLE plane(s), ${nlrw:-?} Wiener and ${nlrs:-?}" \
          "self-guided unit(s): it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ "$rcm" = "0" ] \
      && [ $((dec & (64 | 128 | 256 | 512 | 1024 | 2048 | 4096 | 8192 | 16384 | 32768 | 65536 | 131072 | 524288
        | 1048576 | 2097152 | 4194304 | 8388608 | 16777216))) -eq 0 ]; then
        # without the references, an earlier bite's stream byte for byte: bite 2's (no motion), bite 3's (motion)
        local want got anchor=tests/repro/enc-inter-d0.md5 what="bite 2's"
        if [ $((dec & 32)) -ne 0 ]; then anchor=tests/repro/enc-inter-motion.md5; what="bite 3's"; fi
        want=$(awk -v c="$n" '$1 == c { print $2 }' "$anchor")
        got=$(md5sum < "$WORK/$n.ivf" | cut -c1-32)
        if [ -z "$want" ] || { [ $((dec & 32)) -eq 0 ] && [ "${ngm:-}" != "$cells" ]; }; then
            echo "  $n: SETUP FAILED (${ngm:-?} GLOBALMV cells of $cells, md5 anchor '${want:-none}' in $anchor —" \
              "it would prove nothing)"
            fail=$((fail+1)); return
        fi
        if [ "$got" != "$want" ]; then
            echo "  $n: REGRESSED (without the references, the stream is not $what byte for byte)"
            fail=$((fail+1)); return
        fi
    fi
    if [ $((dec & 32)) -ne 0 ] && [ "$flip" = "0" ] && { [ "${nnew:-0}" -le 0 ] || [ "${nmov:-0}" -le 0 ]; }; then
        echo "  $n: SETUP FAILED (the motion search left ${nnew:-?} NEWMV and ${nmov:-?} moving cells: it would" \
          "prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ "$flip" = "1" ] && [ "$q" = "0" ] && [ $((dec & 64)) -ne 0 ]; then
        # lossless A B A B: from the third picture on, the picture two back (LAST2, or the key frame as GOLDEN) is the
        # only exact prediction there is, so every cell of those pictures takes one of them
        local cpf=$((cells / (fr - 1)))
        if [ $((nl2 + ngd)) -ne $(( (fr - 2) * cpf )) ]; then
            echo "  $n: REGRESSED (A B A B lossless: $nl2 LAST2 and $ngd GOLDEN cells, not the $(( (fr - 2) * cpf ))" \
              "of the pictures after the second — the picture two back is the only exact prediction)"
            fail=$((fail+1)); return
        fi
    fi
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf
    local probe got_sb got_int
    probe=$(./build/drishti-vector-probe 2>/dev/null)
    got_sb=$(echo "$probe" | sed -n 's/^ *use_128x128_superblock=//p' | head -1)
    got_int=$(echo "$probe" | grep -c '^ *frame_type=1$')
    if [ "$got_sb" != "$sbw" ] || [ "$got_int" != "$((fr - 1))" ]; then
        echo "  $n: SETUP FAILED (the probe reads use_128x128_superblock=${got_sb:-none} and $got_int inter" \
          "frames; the case names $sbw and $((fr - 1)) — it would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 64)) -ne 0 ] && [ "$(echo "$probe" | ref_ring)" != "1" ]; then
        echo "  $n: REGRESSED (the probe does not read the reference ring and GOLDEN in every inter frame header)"
        fail=$((fail+1)); return
    fi
    # each frame's base_q_idx as the probe reads it: Q in every frame, or with _rcq the ladder qladder_ref.py gives
    local gotq wantq
    gotq=$(echo "$probe" | sed -n 's/^ *base_q_idx=//p' | tr '\n' ' ' | sed 's/ $//')
    wantq=$(yes "$q" | head -n "$fr" | tr '\n' ' ' | sed 's/ $//')
    if [ "$rcq" = "1" ]; then
        if ! command -v python3 >/dev/null 2>&1; then
            skip_case "$n" "python3 not on PATH (the ladder's port)"; return
        fi
        wantq=$(python3 scripts/refs/qladder_ref.py --seq "$q" "$bd" "$fr") \
            || { echo "  $n: SETUP FAILED (scripts/refs/qladder_ref.py)"; fail=$((fail+1)); return; }
    fi
    local rate=""
    if [ "$rcm" -ge 2 ]; then
        if ! command -v python3 >/dev/null 2>&1; then
            skip_case "$n" "python3 not on PATH (the controller's port)"; return
        fi
        local tq tbits rep wanttq bits bp under lowest floor=0 recs recline
        if [ "$rcm" = "4" ]; then floor="$q"; fi
        tq=$(echo "$out" | sed -n 's/^RC trial_q=\([0-9]*\) .*/\1/p')
        tbits=$(echo "$out" | sed -n 's/^RC .* trial_bits=\([0-9]*\).*/\1/p')
        # the attempts CBR discarded (bite 5), in the order coded: k:q:bits,...
        recs=$(echo "$out" | sed -n 's/^RC recode pic=\([0-9]*\) q=\([0-9]*\) bits=\([0-9]*\)$/\1:\2:\3/p' \
          | paste -sd, -)
        rep=$(python3 scripts/refs/rc_ref.py --replay $((vbrk * 1000)) 30 1 1 255 "$w" "$h" "$bd" "${tbits:-0}" \
          "$WORK/$n.ivf" $((rcm - 2)) "$bufms" "$initms" "$floor" "${recs:--}") \
          || { echo "  $n: SETUP FAILED (scripts/refs/rc_ref.py)"; fail=$((fail+1)); return; }
        wanttq=$(echo "$rep" | sed -n 1p)
        wantq=$(echo "$rep" | sed -n 2p)
        bits=$(echo "$rep" | sed -n 3p)
        under=$(echo "$rep" | sed -n 4p | cut -d' ' -f1)
        lowest=$(echo "$rep" | sed -n 4p | cut -d' ' -f2)
        recline=$(echo "$rep" | sed -n 5p)
        case "$recline" in
            recodes\ *MISMATCH*) echo "  $n: REGRESSED (the attempts CBR discarded: ${recline#*MISMATCH })"
                fail=$((fail+1)); return ;;
            recodes\ *) ;;
            *) echo "  $n: SETUP FAILED (scripts/refs/rc_ref.py printed no recodes line)"; fail=$((fail+1)); return ;;
        esac
        if [ -z "$tq" ] || [ "$tq" != "$wanttq" ]; then
            echo "  $n: REGRESSED (the trial at qindex ${tq:-none}; the controller's port chooses $wanttq)"
            fail=$((fail+1)); return
        fi
        # the target HIT: the stream's rate against K, in basis points
        bp=$(( (bits * 30 * 10000) / (fr * vbrk * 1000) - 10000 ))
        rate="$((bits * 30 / fr / 1000)) kb/s against $vbrk ($bp bp), trial at $tq;"
        if [ "$bp" -gt "$VBR_TOL_BP" ] || { [ "$rcm" != "4" ] && [ "$bp" -lt $((0 - VBR_TOL_BP)) ]; }; then
            echo "  $n: REGRESSED (the target missed: $((bits * 30 / fr)) b/s against ${vbrk}000, $bp basis points)"
            fail=$((fail+1)); return
        fi
        if [ "$rcm" = "3" ]; then
            # CBR: the buffer as a decoder keeps it never runs dry; a picture that would have run it dry was coded again
            rate="$rate buffer ${bufms} ms from $initms, at lowest $((lowest * 1000 / (vbrk * 1000))) ms,"
            rate="$rate ${recline#recodes } attempt(s) recoded;"
            if [ "$under" != "0" ]; then
                echo "  $n: REGRESSED (the buffer ran dry $under time(s), to $lowest bits)"; fail=$((fail+1)); return
            fi
        fi
        if [ "$rcm" = "4" ]; then
            # CQ: never below the floor
            local qq
            for qq in $gotq; do
                if [ "$qq" -lt "$q" ]; then
                    echo "  $n: REGRESSED (CQ: a frame at base_q_idx $qq, below the floor $q)"; fail=$((fail+1)); return
                fi
            done
            rate="$rate floor $q;"
        fi
    fi
    if [ "$gotq" != "$wantq" ]; then
        echo "  $n: REGRESSED (the probe reads base_q_idx $gotq; the case's mode gives $wantq)"
        fail=$((fail+1)); return
    fi
    # EIGHTH-SAMPLE VECTORS (0.8.10 bite 9): each frame's allow_high_precision_mv, as the probe reads it, is libaom's
    # rule (HIGH_PRECISION_MV_QTHRESH) — 1 on an inter frame whose base_q_idx is below 128 with the bit (2097152), else
    # 0 — and the decoder reads no eighth-sample vector (enc-check's eighth) in a stream that allows none
    local hpchk hpbad hpn hpseen
    hpchk=$(echo "$probe" | awk -v want=$(( (dec & 2097152) != 0 )) '
        /^ *frame_type=/ { split($0, a, "="); ft = a[2] + 0 }
        /^ *base_q_idx=/ { split($0, a, "="); bq = a[2] + 0 }
        /^ *allow_high_precision_mv=/ { split($0, a, "="); hv = a[2] + 0; ex = (want && ft == 1 && bq < 128) ? 1 : 0
            if (hv != ex) bad++
            n += hv; seen++ }
        END { print (bad + 0) " " (n + 0) " " (seen + 0) }')
    read -r hpbad hpn hpseen <<< "$hpchk"
    if [ "${hpseen:-0}" != "$fr" ]; then
        echo "  $n: SETUP FAILED (the probe printed allow_high_precision_mv for ${hpseen:-0} of $fr frames)"
        fail=$((fail+1)); return
    fi
    if [ "$hpbad" != "0" ]; then
        echo "  $n: REGRESSED (allow_high_precision_mv is not libaom's qindex rule in $hpbad frame(s))"
        fail=$((fail+1)); return
    fi
    if [ "$hpn" = "0" ] && [ "${n8:-0}" != "0" ]; then
        echo "  $n: REGRESSED ($n8 eighth-sample cell(s) in a stream that allows none)"; fail=$((fail+1)); return
    fi
    if [ $((dec & 2097152)) -ne 0 ] && [ $((dec & 32)) -ne 0 ] && [ "$hpn" != "0" ] && [ "${n8:-0}" -le 0 ]; then
        echo "  $n: SETUP FAILED ($hpn frame(s) allow eighth samples and no cell codes one: it would prove nothing)"
        fail=$((fail+1)); return
    fi
    # THE TRELLIS (0.8.10 bite 10): it runs only with its bit (4194304) and never on a lossless stream; with the bit on
    # a lossy one it must have run and lowered levels, and every transform block it optimized is coded at the all_zero
    # and dc_sign contexts it assumed (enc-check's TRELLIS: ctx_bad, the symbol writer's count of those that are not)
    if [ -z "$trc" ] || [ -z "$trb" ]; then
        echo "  $n: SETUP FAILED (enc-check printed no TRELLIS line)"; fail=$((fail+1)); return
    fi
    if [ "$trb" != "0" ]; then
        echo "  $n: REGRESSED ($trb transform block(s) coded at an all_zero or dc_sign context the trellis did not" \
          "assume)"; fail=$((fail+1)); return
    fi
    if [ $((dec & 4194304)) -eq 0 ] || { [ "$q" = "0" ] && [ "$rcm" = "0" ]; }; then
        if [ "$trc" != "0" ]; then
            echo "  $n: REGRESSED (the trellis ran on $trc transform block(s) without its bit or lossless)"
            fail=$((fail+1)); return
        fi
    elif [ "$trc" -le 0 ] || [ "${trl:-0}" -le 0 ] || [ "${trk:-0}" -le 0 ]; then
        echo "  $n: SETUP FAILED (the trellis ran on $trc block(s), lowered ${trl:-?} level(s), ${trk:-?} checked:" \
          "it would prove nothing)"; fail=$((fail+1)); return
    fi
    # A LOCAL WARP'S NEWMV REFINED (0.8.10 bite 11): it runs only with its bit (8388608) and the motion modes (131072);
    # with both, refinements must have moved vectors, trialled them, and decisions taken them (enc-check's WARPREF)
    if [ -z "$wrc" ] || [ -z "$wrw" ] || [ -z "$wru" ]; then
        echo "  $n: SETUP FAILED (enc-check printed no WARPREF line)"; fail=$((fail+1)); return
    fi
    if [ "$wru" != "0" ]; then
        echo "  $n: REGRESSED ($wru refinement(s) started or ended at a vector whose warp the decoder would not take)"
        fail=$((fail+1)); return
    fi
    if [ $((dec & 8388608)) -eq 0 ] || [ $((dec & 131072)) -eq 0 ]; then
        if [ "$wrc" != "0" ] || [ "$wrw" != "0" ]; then
            echo "  $n: REGRESSED (the warp refinement ran $wrc time(s) without its bit and the motion modes)"
            fail=$((fail+1)); return
        fi
    elif [ "$wrc" -le 0 ] || [ "${wrm:-0}" -le 0 ] || [ "${wrt:-0}" -le 0 ] || [ "$wrw" -le 0 ]; then
        echo "  $n: SETUP FAILED (the warp refinement ran $wrc time(s), moved ${wrm:-?}, trialled ${wrt:-?}, won" \
          "$wrw decision(s): it would prove nothing)"; fail=$((fail+1)); return
    fi
    # GLOBAL MOTION (0.8.10 bite 12): estimated only with its bit (16777216); with it, models must have been kept, the
    # stream's frame headers must code them, and GLOBALMV blocks must warp by them — the count from the decoder's
    # reading of the stream (enc-check's INTER gmframes / gmcells) — and no more frames code one than models were kept
    if [ -z "$gmc" ] || [ -z "$gmk" ] || [ -z "$gmf" ] || [ -z "$gmx" ]; then
        echo "  $n: SETUP FAILED (enc-check printed no GM line or no gmframes / gmcells)"; fail=$((fail+1)); return
    fi
    if [ $((dec & 16777216)) -eq 0 ]; then
        if [ "$gmc" != "0" ] || [ "$gmf" != "0" ]; then
            echo "  $n: REGRESSED (global motion estimated $gmc time(s), $gmf frame(s) code a model, without its bit)"
            fail=$((fail+1)); return
        fi
    elif [ "$gmk" -le 0 ] || [ "$gmf" -le 0 ] || [ "$gmx" -le 0 ]; then
        echo "  $n: SETUP FAILED (global motion kept $gmk model(s), $gmf frame(s) code one, $gmx GLOBALMV cell(s) warp" \
          "by one: it would prove nothing)"; fail=$((fail+1)); return
    elif [ "$gmf" -gt "$gmk" ]; then
        echo "  $n: REGRESSED ($gmf frame(s) code a model where the encoder kept $gmk)"; fail=$((fail+1)); return
    fi
    local lrmax
    lrmax=$(echo "$probe" | sed -n 's/^ *lr_units_y=//p' | sort -n | tail -1)
    if [ "$lrunits" = "1" ] && [ "${lrmax:-0}" -lt 2 ]; then
        # the RefSgrXqd predictor running from unit to unit, and the use_sgrproj CDF adapting within the frame, show
        # only where a plane restores in several units
        echo "  $n: SETUP FAILED (no frame restores its luma plane in more than ${lrmax:-0} unit(s): it would prove" \
          "nothing)"
        fail=$((fail+1)); return
    fi
    echo "  $n ($(echo "$out" | grep -o 'bytes=[0-9]*'); ${sb}x${sb} superblocks; $((fr - 1)) inter frames, $cells" \
      "cells: $ngm GLOBALMV, $nnew NEWMV, $nmov moving, $nsub sub-sample, $nskip skip; LAST/LAST2/LAST3/GOLDEN" \
      "$nl/$nl2/$nl3/$ngd, $((cells - ninter)) intra, ${nbsz:-?} block sizes, ${ncomp:-?} compound" \
      "(${nmask:-?} masked, ${ndist:-?} distance-weighted), ${nii:-?} inter-intra, ${nobmc:-?} OBMC, ${nwarp:-?}" \
      "local warp, ${nfilt:-?} smooth or sharp, ${nlf:-?} frame(s) deblocked, ${ncdef:-?} with CDEF, ${nlr:-?} restored (in at most" \
      "${lrmax:-0} luma units; ${nlrw:-?} Wiener / ${nlrs:-?} self-guided units, ${nlrsw:-?} switchable plane(s));" \
      "decide $dec; base_q_idx $gotq;${rate:+ $rate}" \
      "palette cells: the key frame's ${kpy:-?} luma / ${kpuv:-?} chroma, the inter frames' ${ipy:-?} / ${ipuv:-?};" \
      "intra block copy: allow_intrabc ${kibc:-?}, ${kibcells:-?} cells;" \
      "eighth-sample vectors: allow_high_precision_mv in ${hpn:-?} frame(s), ${n8:-?} cells;" \
      "trellis: ${trc:-?} transform block(s), ${trl:-?} level(s) lowered, ${trk:-?} coded at its contexts;" \
      "warp refinement: ${wrc:-?} run, ${wrm:-?} moved, ${wrt:-?} trialled, ${wrw:-?} decision(s) taken;" \
      "global motion: ${gmc:-?} estimated, ${gmk:-?} kept, ${gmf:-?} frame(s) code a model, ${gmx:-?} GLOBALMV cells" \
      "warp by one;" \
      "reconstruction = drishti's decode)"
    pass=$((pass+1))
    vs_judge "$n" "$fr"
    if [ "$q" = "0" ]; then
        aomdec --rawvideo -o "$WORK/$n.ll.yuv" "$WORK/$n.ivf" >/dev/null 2>&1
        if [ -s "$WORK/$n.ll.yuv" ] && cmp -s "$WORK/$n.ll.yuv" "$WORK/$n.src.yuv"; then
            echo "  $n: lossless — aomdec's output is the source clip, byte for byte"; pass=$((pass+1))
        else
            echo "  $n: REGRESSED (lossless: aomdec's output is not the source clip)"; fail=$((fail+1))
        fi
    fi
    if [ "$rcq" = "1" ] && [ "$q" != "0" ] && [ "${wantq%% *}" = "0" ]; then
        # the ladder put the key frame at base_q_idx 0 (lossless) in front of lossy frames
        local fsz=$(( $(stat -c %s "$WORK/$n.src.yuv") / fr ))
        aomdec --rawvideo -o "$WORK/$n.ll.yuv" "$WORK/$n.ivf" >/dev/null 2>&1
        if [ -s "$WORK/$n.ll.yuv" ] && cmp -s -n "$fsz" "$WORK/$n.ll.yuv" "$WORK/$n.src.yuv"; then
            echo "  $n: the ladder's lossless key frame — aomdec's first picture is the source's, byte for byte"
            pass=$((pass+1))
        else
            echo "  $n: REGRESSED (the key frame at base_q_idx 0: aomdec's first picture is not the source's)"
            fail=$((fail+1))
        fi
    fi
}
# ---- KEY FRAMES (0.8.10 bite 6) ----
# A KEY_CASES case — intKIND_WxH_qQ_bB_fF[_pan|_nat|_cut][_s128][_vbrK|_cbrK][_bufM][_kiN][_dD], five tokens at most,
# the sources as an inter case's — codes with a key frame every N pictures (enc-check's KEYINT:
# av1_encoder_set_key_interval) and / or the scene cut decided (DECIDE with 262144: AV1ENC_DECIDE_KEYFRAME). Beyond
# every frame decoding in aomdec and dav1d to drishti's decode, which is the encoder's reconstruction (vs_judge), it
# holds, with scripts/refs/cut_ref.py (nothing of drishti's: libaom's arithmetic and tables, aomdec's pictures):
#   - THE KEY FRAMES: the pictures the decoder reads as KEY_FRAMEs (enc-check's KEYS) are exactly those the interval
#     schedules, counted from the last key frame of either kind, and the scene cuts whose key frame was kept; the
#     probe reads a sequence header in front of each;
#   - A DECODER STARTING AT A KEY FRAME: aomdec, given the temporal units from the last key frame on alone, decodes
#     exactly the pictures the whole stream decodes there;
#   - EACH SCENE CUT TRIAL (enc-check's KEY trial lines, which no stream carries): the attempt kept the one whose RD
#     cost is lower, in libaom's arithmetic, and the kept attempt's bits its temporal unit's and its squared error
#     aomdec's picture against the source's (a picture CBR coded again after the trial excepted);
#   - with _vbrK / _cbrK, the controller's replay told the interval (rc_ref.py --replay's KEYINT), each frame's
#     base_q_idx the replay's, the target within VBR_TOL_BP, CBR's buffer never dry, every discarded attempt the
#     replay's — a key frame kept at a cut chosen for as an inter frame (the controller does not foresee it).
# And every encode of this script, not these alone, holds THE GATE to the stream: enc-check's SUMMARY ok needs each
# inter frame's intra cells, read off the decoder's grid, to be the count the gate read for that picture (icells_eq).
# A _kiN case with no key frame after the first, or a scene cut case with no trial, proves nothing: SETUP FAILED.
# PALETTES (0.8.10 bite 7): with the palette bit (524288) the sequence lets each frame choose its screen content
# tools — a key frame by libaom's rule over its picture (estimate_screen_content: testsrc2 is screen content, mandelbrot
# is not), its inter frames as it chose — and each intra block, the inter frames' too, may code a palette. A palette
# case must read palette cells (enc-check's MODES paly / paluv, the key frame's, and INTER paly / paluv, the inter
# frames' intra blocks), or it would prove nothing; a case without the bit must read none, and the md5 anchors do not
# apply to it. Every stream decodes in aomdec and dav1d to drishti's reconstruction, lossless ones to the source: the
# colour syntax and its cache, the index maps in their wavefront order and the palette prediction, held to two decoders
# drishti had no hand in. A _scr case is testsrc2 at any size (made at the next even size and cropped: testsrc2 rounds
# an odd size down), so a block's onscreen area runs past the picture.
ENCPAL_CASES="int420_176x144_q60_b6_f3_d524303 int420ll_176x144_q0_b6_f3_d524303 int444_160x120_q90_b6_f3_d524303 \
int422b10_72x40_q80_b3_f3_d524303 intmono_64x48_q100_b3_f3_d524303 int420b12_64x64_q40_b6_f3_d524303 \
int420_352x288_q60_b12_f3_s128_d524303 int420_99x61_q100_b3_f3_scr_d524303 int420_177x145_q120_b6_f3_scr_d524303 \
int420_176x144_q120_b3_f4_pan_d524463 int420ll_176x144_q0_b3_f3_pan_d524463 int420_176x144_q120_b3_f4_pan_d786431 \
int420_99x61_q100_b3_f5_pan_scr_d786431 int444_160x120_q90_b3_f3_pan_d786431"
# INTRA BLOCK COPY (0.8.10 bite 8): with its bit (1048576) a key frame libaom's rule allows it on (screen content, and
# enough blocks of two to four colours with variance) is coded again with allow_intrabc, each block choosing a block
# copy where cheaper, and kept when strictly cheaper. An ibc case (_icons: testsrc2 with five copies of a mandelbrot
# icon, which only a block copy codes cheaply) must have kept it and code block copy cells (enc-check's MODES ibc /
# ibcells, the key frame's) or it would prove nothing; the stream's allow_intrabc is the trial's choice, and the trial
# itself (enc-check's IBC trial line) is held by cut_ref.py --ibc-trials: the attempt kept the one whose RD cost at
# libaom's key frame multiplier is strictly lower, its bits the temporal unit's, its squared error aomdec's picture's. A
# case without the bit codes no allow_intrabc and no trial. Every stream decodes in aomdec and dav1d to drishti's
# reconstruction (lossless: the source) — block copies with the vectors against find_mv_stack's reference, the
# transform tree, and an intra frame's inter-aware contexts — and its inter frames after it, which predict from it.
ENCIBC_CASES="int420_352x288_q60_b6_f3_icons_d1048607 int420ll_352x288_q0_b6_f3_icons_d1048607 \
int444_352x288_q90_b6_f3_icons_d1572895 int422b10_352x288_q80_b6_f3_icons_d1048607 \
intmono_352x288_q100_b6_f3_icons_d1048607 int420b12_352x288_q40_b6_f3_icons_d1048607 \
int420_512x288_q60_b12_f3_s128_icons_d1048607 int420_349x285_q100_b3_f3_icons_d1048607 \
int420_352x288_q120_b3_f4_pan_icons_d1835007"
# EIGHTH-SAMPLE VECTORS (0.8.10 bite 9): with its bit (2097152) an inter frame whose base_q_idx is below 128 codes
# allow_high_precision_mv (libaom's HIGH_PRECISION_MV_QTHRESH rule, which its learned rule matched on every natural
# clip scripts/departures.py measures) and the motion search refines to eighth samples there, the half- and
# quarter-sample bests NEWMV trials too. Each frame's bit is held to the rule as the probe reads it (a key frame, a
# frame at 128 or above, and a case without the bit: 0) — through VBR too, whose qindex crosses 128 (the _vbr150 case
# runs 70..171) — a case that allows them must code eighth-sample cells (enc-check's eighth) or it would prove
# nothing, and a stream that allows none reads none. Every stream decodes in aomdec and dav1d to drishti's
# reconstruction (lossless: the source). The 72x40 case is natural pictures: the pan moves whole samples at that size
# and codes none. Deciding everything (4194303) is the icons pan, as the intra block copy bit needs copies to prove.
ENCHP_CASES="int420_176x144_q100_b6_f4_nat_d2097248 int420_176x144_q60_b3_f4_pan_d2097504 \
int444_160x120_q90_b6_f4_pan_d2097248 int422b10_72x40_q80_b3_f5_nat_d2097248 intmono_99x61_q100_b3_f5_pan_d2097248 \
int420b12_64x64_q40_b6_f4_pan_s128_d2097248 int420ll_176x144_q0_b6_f3_pan_d2097248 \
int420_176x144_q160_b6_f3_pan_d2097248 int420_352x288_q120_b3_f4_pan_icons_d4194303 \
int420_96x64_q120_b3_f24_nat_vbr150_d2359295"
# THE TRELLIS (0.8.10 bite 10): with its bit (4194304) every transform block of every frame but a lossless one is
# quantized to the nearest level and its levels then optimized by libaom's av1_optimize_txb (src/av1_enc_trellis.cyr,
# held to libaom's own compiled function by scripts/refs/trellis_ref.py). A case with the bit must have run it and
# lowered levels (enc-check's TRELLIS calls / lowered) or it would prove nothing; one without it, or lossless, must not
# have run it; and every block it optimized is coded at the all_zero and dc_sign contexts it assumed (ctx_bad 0: the
# symbol writer computes its own and compares). Every stream decodes in aomdec and dav1d to drishti's reconstruction
# (lossless: the source): the trellis alone, with motion and references, with the decisions that move the contexts
# within a block (the luma type search, both partition searches), everything, and VBR, whose qindex crosses the range.
ENCTR_CASES="int420_176x144_q100_b6_f4_nat_d4194304 int420_176x144_q60_b3_f4_pan_d4194400 \
int444_160x120_q90_b6_f4_pan_d4194400 int422b10_72x40_q80_b3_f5_nat_d4194400 intmono_99x61_q100_b3_f5_pan_d4194400 \
int420b12_64x64_q40_b6_f4_pan_s128_d4194400 int420ll_176x144_q0_b6_f3_pan_d4194400 \
int420_176x144_q160_b6_f3_pan_d4194400 int420_176x144_q120_b3_f4_pan_d4194687 \
int420_352x288_q120_b3_f4_pan_icons_d8388607 int420_96x64_q120_b3_f24_nat_vbr150_d6553599"
# A LOCAL WARP'S NEWMV REFINED (0.8.10 bite 11): with its bit (8388608) and the motion modes (131072), a NEWMV
# candidate whose local warp the frame allows is tried warped again at the vector libaom's av1_refine_warped_mv moves
# it to (a diamond of eighth samples, a quarter without allow_high_precision_mv; each vector weighed by its warp's luma
# variance and its rate; held to libaom's own code by scripts/refs/warp_refine_ref.py). A case with the bit must have
# refined vectors that moved, trialled them, and had decisions take them (enc-check's WARPREF moved / trials / won) or
# it would prove nothing; a case without it must not have refined; and no refinement starts or ends at a vector whose
# warp the decoder would not take (unfit 0: the search weighs only models that fit). Every stream decodes in aomdec and dav1d to
# drishti's reconstruction (lossless: the source): the refinement alone on natural pictures, with eighth samples
# (q60), in every format and depth, an odd size, 128-sample superblocks, lossless, without high precision (q160),
# everything a natural picture takes (14942207: no palettes, intra block copy or scene cut, which it codes none of),
# everything (on the icons pan), and VBR, whose qindex crosses 128.
ENCWR_CASES="int420_176x144_q100_b6_f4_nat_d8519776 int420_176x144_q60_b3_f4_nat_d10616928 \
int444_160x120_q90_b6_f4_nat_d8519776 int422b10_72x40_q80_b3_f5_nat_d8519776 intmono_99x61_q100_b3_f5_nat_d8519776 \
int420b12_64x64_q40_b6_f4_nat_s128_d8519776 int420ll_176x144_q0_b6_f3_nat_d8519776 \
int420_176x144_q160_b6_f3_nat_d8519776 int420_176x144_q120_b3_f4_nat_d14942207 \
int420_352x288_q120_b3_f4_pan_icons_d16777215 int420_96x64_q120_b3_f24_nat_vbr150_d14942207"
# GLOBAL MOTION (0.8.10 bite 12): with its bit (16777216), each inter frame's global motion is estimated as libaom's
# good quality speed 6 estimates it (DIS optical flow on a luma pyramid, FAST corners, RANSAC ROTZOOM, the error
# advantage test; held to libaom's own code by scripts/refs/gm_ref.py) against its nearest one or two references, and
# a kept model is coded in the frame header and warps every GLOBALMV block of 8x8 or more off that reference. On _zoom
# (the natural picture turned and zoomed more each picture: a camera's global motion) a case with the bit must have
# kept models, coded them, and warped GLOBALMV blocks by them, counted from the decoder's reading of the stream; every
# other case must estimate nothing. Every stream decodes in aomdec and dav1d to drishti's reconstruction (lossless: the
# source): the bit alone (every block GLOBALMV, warped), with the motion search, references and partitions
# (16777568), in every format and depth, an odd size, 128-sample superblocks, lossless, with eighth-sample vectors,
# everything a natural picture takes (31719423) at 176x144 (at qindex 80: from 100 up no block of the zoom takes a
# smooth or sharp filter, which the filter gate requires) and 352x288, and VBR, whose recodes keep the picture's
# models.
ENCGM_CASES="int420_176x144_q100_b6_f4_nat_zoom_d16777216 int420_176x144_q100_b6_f4_nat_zoom_d16777568 \
int444_160x120_q90_b6_f4_nat_zoom_d16777568 int422b10_128x96_q80_b3_f4_nat_zoom_d16777568 \
intmono_131x99_q100_b3_f4_nat_zoom_d16777568 int420b12_128x128_q40_b6_f4_nat_zoom_s128_d16777568 \
int420ll_176x144_q0_b6_f3_nat_zoom_d16777568 int420_176x144_q60_b3_f4_nat_zoom_d18874720 \
int420_176x144_q80_b3_f4_nat_zoom_d31719423 int420_352x288_q120_b3_f4_nat_zoom_d31719423 \
int420_160x120_q120_b3_f12_nat_zoom_vbr150_d31719423"
# THE ENCODER'S DIMENSION SWEEP (0.8.11): the decode lane's dimension sweep (DIM_CASES: 1x1 up, at both superblock
# sizes), encoded by drishti — six pictures of a noisy mandelbrot (a key frame, then inter frames) at qindex 100 in
# blocks from 8x8, deciding nothing (d0) and deciding everything (d33554431). Every stream must decode in drishti to
# the encoder's reconstruction (enc-check), code exactly W x H in every frame (the probe), and decode in aomdec and
# dav1d to drishti's output, frame for frame. No case is refused as vacuous: at 1x1 no coding tool can show, and the
# claim is that deciding them all, at every size, codes a stream every decoder reads alike.
ENCDIM_SIZES="1x1_sb64 2x2_sb64 3x5_sb64 1x64_sb64 64x1_sb64 8x8_sb64 9x9_sb64 33x17_sb64 65x47_sb64 127x129_sb64 \
175x143_sb64 257x31_sb64 3x5_sb128 129x127_sb128 199x113_sb128 31x257_sb128"
ENCDIM_CASES=""
for g in $ENCDIM_SIZES; do ENCDIM_CASES="$ENCDIM_CASES edim_${g}_d0 edim_${g}_d33554431"; done
# ...and the three formats and depths no encoder case coded before (0.8.11): 4:2:2 at 12 bits, monochrome at 10 and
# 12 — every format at every depth now, as the decode lane's chroma formats and high bit depth sections cover them
ENCFMT_CASES="int422b12_72x40_q80_b3_f5_pan_d96 intmonob10_99x61_q100_b3_f5_pan_d96 intmonob12_99x61_q100_b3_f5_pan_d96"
encdimcase() { # name = edim_WxH_sbS_dD
    local n="$1" geo sbx dx
    IFS=_ read -r _ geo sbx dx <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" sb="${sbx#sb}" dec="${dx#d}" fr=6 out
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.src.yuv" build/enc-input.yuv build/enc-input.cfg build/enc-out.ivf
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30,noise=alls=6:allf=t" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    cp "$WORK/$n.src.yuv" build/enc-input.yuv
    echo "$w $h 8 1 100 3 $sb $dec $fr" > build/enc-input.cfg
    out=$(timeout $((1800 * CONF_TMUL)) ./build/drishti-enc-check 2>&1)
    if [ $? -ne 0 ] || ! echo "$out" | grep -q '^SUMMARY ok'; then
        echo "  $n: REGRESSED (the encoder's own check: $(echo "$out" | tr '\n' ' ' | cut -c1-300))"
        fail=$((fail+1)); return
    fi
    cp build/enc-out.ivf "$WORK/$n.ivf"
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(dim_property exact "$w" "$h"); then
        echo "  $n: REGRESSED (not every frame is ${w}x${h}: $prop)"; fail=$((fail+1)); return
    fi
    echo "  $n ($(echo "$out" | grep -o 'bytes=[0-9]*'); ${sb}x${sb} superblocks; decide $dec)"
    vs_judge "$n" "$fr"
}
KEY_CASES="int420_176x144_q120_b6_f24_pan_ki8_d96 int422b10_72x40_q100_b3_f20_pan_ki6_d96 \
intmono_99x61_q160_b3_f16_pan_ki5_d96 int420_176x144_q60_b6_f12_pan_s128_ki4_d96 \
int420_176x144_q120_b6_f24_cut_d264447 int420_176x144_q120_b6_f39_nat_d262399 \
int420_176x144_q120_b6_f64_pan_vbr400_ki16_d96 int420_176x144_q120_b6_f39_nat_cbr300_buf1000_ki16_d262399 \
int420_96x64_q120_b3_f12_cut_d524287"
keycase() {
    local n="$1" kind geo qs bs fs t1 t2 t3 t4 t5
    IFS=_ read -r kind geo qs bs fs t1 t2 t3 t4 t5 <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" q="${qs#q}" b="${bs#b}" fr="${fs#f}" sb=64 pf bd fmt out dec=0 tk
    local src=testsrc2 vf="" cut=0 vbrk=0 rcm=0 rcmode=2 bufms=6000 initms=4000 ki=0
    if [ $((w % 2)) -ne 0 ] || [ $((h % 2)) -ne 0 ]; then src=mandelbrot; fi
    for tk in "${t1:-}" "${t2:-}" "${t3:-}" "${t4:-}" "${t5:-}"; do
        case "$tk" in
            pan) vf="$PAN_VF" ;;
            nat) src=natural ;;
            cut) cut=1 ;;
            s128) sb=128 ;;
            vbr[0-9]*) vbrk="${tk#vbr}" ;;
            cbr[0-9]*) vbrk="${tk#cbr}"; rcmode=3 ;;
            buf[0-9]*) bufms="${tk#buf}"; initms=$((${tk#buf} / 2)) ;;
            ki[0-9]*) ki="${tk#ki}" ;;
            d[0-9]*) dec="${tk#d}" ;;
            "") ;;
            *) echo "  $n: SETUP FAILED (unknown case token $tk)"; fail=$((fail+1)); return ;;
        esac
    done
    case "$kind" in
        int420)    pf=yuv420p;     bd=8;  fmt=1 ;;
        int422b10) pf=yuv422p10le; bd=10; fmt=2 ;;
        intmono)   pf=gray;        bd=8;  fmt=0 ;;
        *) echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    case "$vbrk$bufms$ki$dec" in *[!0-9]*) echo "  $n: SETUP FAILED (a bad token)"; fail=$((fail+1)); return ;; esac
    if [ "$vbrk" != "0" ]; then rcm=$rcmode; fi
    if ! command -v python3 >/dev/null 2>&1; then skip_case "$n" "python3 not on PATH (cut_ref.py)"; return; fi
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.src.yuv" "${WORK:?}/$n.dec.yuv" "${WORK:?}/$n.ra.ivf" \
      "${WORK:?}/$n.ra.yuv" build/enc-input.yuv build/enc-input.cfg build/enc-out.ivf
    if [ "$src" = "natural" ]; then
        if [ ! -s "$VDIR/av1-1-b8-02-allintra.ivf" ]; then
            skip_case "$n" "no $VDIR/av1-1-b8-02-allintra.ivf (the published corpus)"; return
        fi
        aomdec --rawvideo -o "$WORK/$n.nat.yuv" "$VDIR/av1-1-b8-02-allintra.ivf" >/dev/null 2>&1 \
            && ffmpeg -loglevel error -y -f rawvideo -pix_fmt yuv420p -s 352x288 -i "$WORK/$n.nat.yuv" \
              -vf "scale=${w}:${h}" -frames:v "$fr" -pix_fmt "$pf" -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null \
            || { echo "  $n: SETUP FAILED (aomdec / ffmpeg)"; fail=$((fail+1)); return; }
    elif [ "$cut" = "1" ]; then
        # a scene cut: testsrc2 for half the pictures, then mandelbrot
        local half=$((fr / 2))
        ffmpeg -loglevel error -y -f lavfi -i "testsrc2=size=${w}x${h}:rate=30" -frames:v "$half" -pix_fmt "$pf" \
            -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null \
            && ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v $((fr - half)) \
              -pix_fmt "$pf" -f rawvideo "$WORK/$n.b.yuv" 2>/dev/null \
            || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
        cat "$WORK/$n.b.yuv" >> "$WORK/$n.src.yuv"
    else
        ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30" ${vf:+-vf "$vf"} -frames:v "$fr" \
            -pix_fmt "$pf" -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null \
            || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    fi
    cp "$WORK/$n.src.yuv" build/enc-input.yuv
    echo "$w $h $bd $fmt $q $b $sb $dec $fr $rcm $((vbrk * 1000)) $bufms $initms $ki" > build/enc-input.cfg
    out=$(timeout $((1800 * CONF_TMUL)) ./build/drishti-enc-check 2>&1)
    if [ $? -ne 0 ] || ! echo "$out" | grep -q '^SUMMARY ok'; then
        echo "  $n: REGRESSED (the encoder's own check: $(echo "$out" | tail -3 | tr '\n' ' '))"
        fail=$((fail+1)); return
    fi
    cp build/enc-out.ivf "$WORK/$n.ivf"
    local keys trials ktr recoded kres nkeys lastkey ntr nkept
    keys=$(echo "$out" | sed -n 's/^KEYS//p' | sed 's/^ //')
    # each trial as k:q:inter_bits:inter_sse:key_bits:key_sse:kept, in the order coded
    trials=$(echo "$out" | awk '/^KEY trial pic=/ { s = ""; for (i = 3; i <= 9; i++) { split($i, a, "=")
        s = s (i > 3 ? ":" : "") a[2] }; print s }' | paste -sd, -)
    ktr=$(echo "$trials" | tr ',' '\n' | awk -F: 'NF == 7 { print $1 ":" $7 }' | paste -sd, -)
    recoded=$(echo "$out" | sed -n 's/^RC recode pic=\([0-9]*\) .*/\1/p' | sort -un | paste -sd, -)
    ntr=0; nkept=0
    if [ -n "$trials" ]; then
        ntr=$(echo "$trials" | tr ',' '\n' | wc -l)
        nkept=$(echo "$ktr" | tr ',' '\n' | grep -c ':1$')
    fi
    nkeys=$(echo "$keys" | wc -w)
    lastkey=$(echo "$keys" | tr ' ' '\n' | tail -1)
    if [ "$ki" != "0" ] && [ "$nkeys" -le 1 ]; then
        echo "  $n: SETUP FAILED (no key frame after the first: it would prove nothing)"; fail=$((fail+1)); return
    fi
    if [ $((dec & 262144)) -ne 0 ] && [ "$ntr" -le 0 ]; then
        echo "  $n: SETUP FAILED (no picture tried as a scene cut: it would prove nothing)"; fail=$((fail+1)); return
    fi
    kres=$(python3 scripts/refs/cut_ref.py --keys "$fr" "$ki" "$keys" "${ktr:--}") \
        || { echo "  $n: SETUP FAILED (scripts/refs/cut_ref.py)"; fail=$((fail+1)); return; }
    case "$kres" in
        keys\ ok\ *) ;;
        *) echo "  $n: REGRESSED (the key frames ${keys}: ${kres#keys })"; fail=$((fail+1)); return ;;
    esac
    # a sequence header in front of every key frame, as the probe reads the stream
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf
    local probe nseq gotq
    probe=$(./build/drishti-vector-probe 2>/dev/null)
    nseq=$(echo "$probe" | grep -c '^ *enable_order_hint=')
    if [ "$nseq" != "$nkeys" ]; then
        echo "  $n: REGRESSED (the probe reads $nseq sequence header(s) for $nkeys key frame(s))"
        fail=$((fail+1)); return
    fi
    gotq=$(echo "$probe" | sed -n 's/^ *base_q_idx=//p' | tr '\n' ' ' | sed 's/ $//')
    aomdec --rawvideo -o "$WORK/$n.dec.yuv" "$WORK/$n.ivf" >/dev/null 2>&1 \
        || { echo "  $n: SETUP FAILED (aomdec)"; fail=$((fail+1)); return; }
    local tres="no trials"
    if [ -n "$trials" ]; then
        tres=$(python3 scripts/refs/cut_ref.py --trials "$w" "$h" "$bd" "$fmt" "$WORK/$n.src.yuv" "$WORK/$n.dec.yuv" \
          "$WORK/$n.ivf" "$trials" "${recoded:--}") \
            || { echo "  $n: SETUP FAILED (scripts/refs/cut_ref.py)"; fail=$((fail+1)); return; }
        case "$tres" in
            trials\ ok\ *) ;;
            *) echo "  $n: REGRESSED (the scene cut: ${tres#trials })"; fail=$((fail+1)); return ;;
        esac
    fi
    # a decoder starting at the last key frame decodes the pictures the whole stream decodes there
    local ra="no key frame after the first"
    if [ "${lastkey:-0}" -gt 0 ]; then
        local pbytes=$(( $(stat -c %s "$WORK/$n.dec.yuv") / fr ))
        python3 scripts/refs/cut_ref.py --slice "$WORK/$n.ivf" "$lastkey" "$WORK/$n.ra.ivf" >/dev/null \
            && aomdec --rawvideo -o "$WORK/$n.ra.yuv" "$WORK/$n.ra.ivf" >/dev/null 2>&1 \
            || { echo "  $n: SETUP FAILED (cut_ref.py --slice / aomdec)"; fail=$((fail+1)); return; }
        if ! tail -c +$((lastkey * pbytes + 1)) "$WORK/$n.dec.yuv" | cmp -s - "$WORK/$n.ra.yuv"; then
            echo "  $n: REGRESSED (aomdec starting at the key frame at $lastkey decodes other pictures)"
            fail=$((fail+1)); return
        fi
        ra="aomdec from $lastkey alone the same"
    fi
    local rate=""
    if [ "$rcm" -ge 2 ]; then
        local tq tbits rep wanttq wantq bits bp under lowest recs recline
        tq=$(echo "$out" | sed -n 's/^RC trial_q=\([0-9]*\) .*/\1/p')
        tbits=$(echo "$out" | sed -n 's/^RC .* trial_bits=\([0-9]*\).*/\1/p')
        recs=$(echo "$out" | sed -n 's/^RC recode pic=\([0-9]*\) q=\([0-9]*\) bits=\([0-9]*\)$/\1:\2:\3/p' \
          | paste -sd, -)
        rep=$(python3 scripts/refs/rc_ref.py --replay $((vbrk * 1000)) 30 1 1 255 "$w" "$h" "$bd" "${tbits:-0}" \
          "$WORK/$n.ivf" $((rcm - 2)) "$bufms" "$initms" 0 "${recs:--}" "$ki") \
          || { echo "  $n: SETUP FAILED (scripts/refs/rc_ref.py)"; fail=$((fail+1)); return; }
        wanttq=$(echo "$rep" | sed -n 1p)
        wantq=$(echo "$rep" | sed -n 2p)
        bits=$(echo "$rep" | sed -n 3p)
        under=$(echo "$rep" | sed -n 4p | cut -d' ' -f1)
        lowest=$(echo "$rep" | sed -n 4p | cut -d' ' -f2)
        recline=$(echo "$rep" | sed -n 5p)
        case "$recline" in
            recodes\ *MISMATCH*) echo "  $n: REGRESSED (the attempts CBR discarded: ${recline#*MISMATCH })"
                fail=$((fail+1)); return ;;
            recodes\ *) ;;
            *) echo "  $n: SETUP FAILED (scripts/refs/rc_ref.py printed no recodes line)"; fail=$((fail+1)); return ;;
        esac
        if [ -z "$tq" ] || [ "$tq" != "$wanttq" ]; then
            echo "  $n: REGRESSED (the trial at qindex ${tq:-none}; the controller's port chooses $wanttq)"
            fail=$((fail+1)); return
        fi
        if [ "$gotq" != "$wantq" ]; then
            echo "  $n: REGRESSED (the probe reads base_q_idx $gotq; the replay gives $wantq)"; fail=$((fail+1)); return
        fi
        bp=$(( (bits * 30 * 10000) / (fr * vbrk * 1000) - 10000 ))
        rate=" $((bits * 30 / fr / 1000)) kb/s against $vbrk ($bp bp);"
        if [ "$bp" -gt "$VBR_TOL_BP" ] || [ "$bp" -lt $((0 - VBR_TOL_BP)) ]; then
            echo "  $n: REGRESSED (the target missed: $((bits * 30 / fr)) b/s against ${vbrk}000, $bp basis points)"
            fail=$((fail+1)); return
        fi
        if [ "$rcm" = "3" ]; then
            rate="$rate buffer at lowest $((lowest * 1000 / (vbrk * 1000))) ms, ${recline#recodes } attempt(s) recoded;"
            if [ "$under" != "0" ]; then
                echo "  $n: REGRESSED (the buffer ran dry $under time(s), to $lowest bits)"; fail=$((fail+1)); return
            fi
        fi
    elif [ "$gotq" != "$(yes "$q" | head -n "$fr" | tr '\n' ' ' | sed 's/ $//')" ]; then
        echo "  $n: REGRESSED (the probe reads base_q_idx $gotq, not $q in every frame)"; fail=$((fail+1)); return
    fi
    echo "  $n ($(echo "$out" | grep -o 'bytes=[0-9]*'); key frames ${keys} (${kres#keys ok } in all, a sequence" \
      "header in front of each); $ntr scene cut trial(s), $nkept kept a key frame (${tres});$rate $ra;" \
      "decide $dec)"
    pass=$((pass+1))
    vs_judge "$n" "$fr"
}
# ---- MODE DECISION PAYS (0.8.7's acceptance) — the keyframe encoder deciding against deciding less ----
# rdKIND_WxH:MAX:DA:BA:DB:BB — an ffmpeg picture (KIND 420: mandelbrot 4:2:0; 420t: testsrc2 4:2:0; 444b10:
# mandelbrot 4:4:4 10-bit), or a clip (420p / 420mp, below), encoded at qindex 40, 80, 120, 160 and 200 twice: deciding DA in blocks of BA, and deciding
# DB in blocks of BB (AV1ENC_DECIDE_* bits; with 16, the partition, the block size is the smallest the search may
# reach). Every stream is judged as the cases above (aomdec == drishti's decode, dav1d agreeing), so the quality
# measured is what a decoder drishti had no hand in outputs. Then the BD-RATE of the second against the first — the
# mean bitrate difference at equal PSNR (every plane, sample-weighted), over the PSNR range both curves cover, log-rate
# interpolated piecewise linearly — must be at most MAX percent. The first four hold every decision but the partition
# (15) against none (0: DC_PRED at the largest transform): the roadmap's bar, "measurably better than fixed-DC", is
# -3; each MAX is set some way inside the measured value (-14.9, -56.9, -21.6, -42.7 at 0.8.7) so that a decision that
# silently stops paying fails here. The next two hold the partition search (31, down to 8x8) against the best fixed
# block size with every other decision (15 in 8x8 blocks: measured -9.9 and -3.3). The last two (0.8.8 bite 3) hold the
# MOTION SEARCH (32) against zero motion (0, every inter block GLOBALMV) over six-picture clips scrolled by PAN_VF
# (KIND 420p: testsrc2 4:2:0; 420mp: mandelbrot 4:2:0), the identical key frame included in the rate: measured -42.2
# and -51.8. The last two (bite 4) hold the REFERENCES (96: motion and references) against motion alone (32) on the
# same clips: measured -4.0 and -6.8. The last two (0.8.9 bite 1) hold INTRA blocks in inter frames (224) against
# motion and references alone (96): the testsrc2 clip, measured -4.9, and a scene cut (420c: three testsrc2 pictures,
# then three mandelbrot ones), measured -11.9. The last two (0.8.9 bite 2) hold the inter frames' PARTITION search
# (352: motion, references and the partition, from 8x8 up) against the same in fixed 8x8 blocks (96), the best fixed
# size on both clips, with the identical key frame: the testsrc2 clip, measured -5.1 (-7.3 over the inter frames
# alone), and the mandelbrot one at 176x144, measured -10.9 (-17.9). The last two (0.8.9 bite 3) hold COMPOUND
# prediction (608: motion, references and compound) against motion and references alone (96) on the same two clips:
# measured -4.9 (-6.5 over the inter frames alone) and -4.7 (-6.7). The last two (0.8.9 bite 4) hold the
# INTERPOLATION FILTER choice (1632) against the regular filter (608): the scene cut, measured -1.06 (-1.60), and the
# mandelbrot clip, measured -0.87 (-1.04). The last two (0.8.9 bite 5) hold the DEBLOCKING LEVELS (3680) against
# none (1632) on the testsrc2 and mandelbrot clips: measured -4.70 (-5.50) and -4.56 (-5.27); and on a key frame alone
# (the CIF mandelbrot picture, its modes decided: 2063 against 15), measured -2.89. The last two (0.8.9 bite 6) hold
# CDEF (7776) against none (3680) on the testsrc2 and mandelbrot clips: measured -20.41 (-23.06) and -9.68 (-12.00),
# their bars set close enough to catch libaom's damping rule undone (-12.30 and -6.89 with damping 3);
# and on a key frame alone (the CIF picture, its modes and levels decided: 6159 against 2063), measured -1.73. The
# next four (0.8.9 bite 7) hold LOOP RESTORATION's self-guided search: against everything else (15968 against 7776) on
# the testsrc2 clip and the scene cut, measured -6.31 and -2.97; against nothing (8192 against 0) on the mandelbrot
# clip, measured -8.67; and on a key frame alone (14351 against 6159), measured -0.27, held for direction. The last
# four (0.8.9 bite 8) hold its WIENER filter and RESTORE_SWITCHABLE (16384): alone against nothing on the mandelbrot
# clip, measured -3.42; added to everything else (32352 against 15968) there, measured -0.37; added to the
# self-guided filter alone (24576 against 8192) on natural pictures (KIND 420np: libaom's published
# av1-1-b8-02-allintra, trees against the sky, as aomdec decodes it, scaled; six pictures), measured -0.51; and on a
# natural key frame alone (420n: its first picture at 352x288, everything else decided: 30735 against 14351),
# measured -1.03. With everything else on, the six natural pictures measured +0.20: each frame's choice pays (the key
# frame's -1.03), the restored references then predict the next frames no better. The last four (0.8.9 bite 9) hold
# the COMPOUND TYPES (32768: distance-weighted, wedge and difference-weighted compound) added to average compound
# (33376 against 608) on the testsrc2 clip, the mandelbrot clip and the natural pictures, measured -3.14, -3.40 and
# -1.30; and added to everything else on the mandelbrot clip (65120 against 32352), measured -3.03. The last four
# (0.8.9 bite 10) hold INTER-INTRA (65536) added to motion and references (65632 against 96) on the testsrc2 clip, the
# scene cut and the natural pictures, measured -10.68, -6.04 and -0.85; and added to everything else on the testsrc2
# clip (130656 against 65120), measured -4.62. The last four (0.8.9 bite 11) hold the MOTION MODES (131072: OBMC and
# local warp) added to motion and references (131168 against 96) on the natural pictures, the mandelbrot clip and the
# testsrc2 clip, measured -8.66, -3.59 and -1.52; and added to everything else on the natural pictures (261728 against
# 130656), measured -6.42. On the synthetic clips with everything else on they measured -0.21 (testsrc2), +0.09
# (mandelbrot) and +0.28 (the scene cut): the other inter tools take most of what they offer there, and OBMC's smoothing
# of block edges, weighed before the in-loop filters, is what deblocking and CDEF then give again (the scene cut with
# every inter tool but no in-loop filter: -0.20). The last two (0.8.10 bite 7) hold PALETTES (524288): on the testsrc2
# picture, its modes decided (524303 against 15), measured -48.11; and added to every 0.8.9 decision on the testsrc2
# clip (786431 against 262143, the partition from 8x8), measured -27.20 — its curve then the acceptance cases'. The
# last two (0.8.10 bite 8) hold INTRA BLOCK COPY (1048576) against the same decisions without it: on a key frame with
# repeated icons (rd420i: testsrc2 and five copies of a mandelbrot icon, icons_src) and on the testsrc2 picture, both at
# 352x288 with every key frame decision and palettes (1572895 against 524319), measured -30.30 and -3.19. At 176x144
# testsrc2 a key frame gains -0.36: is_mv_valid's delay of four 64-wide superblocks leaves a three-superblock-wide
# picture almost nothing to copy; deciding everything on the testsrc2 clip (1835007) the key frame's trial runs and
# keeps the frame without, its filters giving more than the copies, so the clip's stream is 786431's byte for byte.
# The two after them (0.8.10 bite 9) hold EIGHTH-SAMPLE VECTORS (2097152) against every decision without them (2883583
# against 786431, the acceptance cases' curves, so they cost no encode those do not): on the natural pictures,
# measured -1.85, and on the panned testsrc2 clip, measured -0.10 (bar 0: they may not cost). The natural bar refuses
# the search's extra NEWMV trials taken away: without the half-sample best -0.87, without the quarter-sample best
# -1.04, without both -0.12. The last two (0.8.10 bite 10) hold THE TRELLIS (4194304) against every decision without
# it (7077887 against 2883583; the acceptance cases' curves): on the natural pictures, measured -3.73 (bar -3: it
# refuses the trellis started from the dead-zone quantizer, -2.79, and run on each block's final pass only, as libaom's
# speed 6 arranges it, -1.54); on the panned testsrc2 clip it COSTS, measured +1.31 (bar +2: libaom's own trellis gains
# -0.27 there, -0.76 in drishti's frame structure; chroma takes most of the loss — not yet explained). The last two
# (0.8.10 bite 11) hold A LOCAL WARP'S NEWMV REFINED (8388608) against every decision without it (15466495 against
# 7077887; the acceptance cases' curves): on the natural pictures, measured -3.42 (bar -2.5; libaom's own refinement
# gives -3.32 on this clip, bite 9's scripts/departures.py), and on the panned testsrc2 clip, measured -0.11 (bar 0: it
# may not cost). The last three (0.8.10 bite 12) hold GLOBAL MOTION (16777216) against every decision without it
# (32243711 against 15466495; the acceptance cases' curves): on the natural pictures, measured -1.20 (bar -1; libaom's
# own global motion gives -1.09 on this clip, bite 9), on the panned testsrc2 clip, measured -0.55 (bar 0: it may not
# cost), and on KIND 420nz, the natural picture turned and zoomed more each picture (intercase's _zoom: a camera's
# global motion), measured -14.69 (bar -10).
RD_CASES="rd420_352x288:-10:0:3:15:3 rd420t_176x144:-40:0:6:15:6 rd444b10_160x120:-15:0:9:15:9 \
rd420_352x288:-30:0:12:15:12 rd420_176x144:-5:15:3:31:3 rd420t_176x144:-1.5:15:3:31:3 \
rd420p_176x144:-30:0:6:32:6 rd420mp_352x288:-35:0:9:32:9 rd420p_176x144:-2:32:6:96:6 rd420mp_352x288:-3.5:32:9:96:9 \
rd420p_176x144:-2.5:96:6:224:6 rd420c_176x144:-6:96:6:224:6 rd420p_176x144:-2.5:96:3:352:3 \
rd420mp_176x144:-5:96:3:352:3 rd420p_176x144:-2.5:96:6:608:6 rd420mp_176x144:-2.5:96:6:608:6 \
rd420c_176x144:-0.5:608:6:1632:6 rd420mp_176x144:-0.4:608:6:1632:6 \
rd420p_176x144:-2.5:1632:6:3680:6 rd420mp_176x144:-2.5:1632:6:3680:6 rd420_352x288:-1.5:15:3:2063:3 \
rd420p_176x144:-15:3680:6:7776:6 rd420mp_176x144:-8:3680:6:7776:6 rd420_352x288:-0.8:2063:3:6159:3 \
rd420p_176x144:-3:7776:6:15968:6 rd420c_176x144:-1.5:7776:6:15968:6 rd420mp_176x144:-4:0:6:8192:6 \
rd420_352x288:-0.1:6159:3:14351:3 rd420mp_176x144:-1.5:0:6:16384:6 rd420mp_176x144:-0.15:15968:6:32352:6 \
rd420np_176x144:-0.25:8192:6:24576:6 rd420n_352x288:-0.5:14351:3:30735:3 \
rd420p_176x144:-1.5:608:6:33376:6 rd420mp_176x144:-1.5:608:6:33376:6 rd420np_176x144:-0.6:608:6:33376:6 \
rd420mp_176x144:-1.5:32352:6:65120:6 \
rd420p_176x144:-5:96:6:65632:6 rd420c_176x144:-3:96:6:65632:6 rd420np_176x144:-0.4:96:6:65632:6 \
rd420p_176x144:-2:65120:6:130656:6 \
rd420np_176x144:-4:96:6:131168:6 rd420mp_176x144:-1.5:96:6:131168:6 rd420p_176x144:-0.6:96:6:131168:6 \
rd420np_176x144:-3:130656:6:261728:6 \
rd420t_176x144:-40:15:6:524303:6 rd420p_176x144:-20:262143:3:786431:3 \
rd420i_352x288:-20:524319:3:1572895:3 rd420t_352x288:-2:524319:3:1572895:3 \
rd420np_176x144:-1.5:786431:3:2883583:3 rd420p_176x144:0:786431:3:2883583:3 \
rd420np_176x144:-3:2883583:3:7077887:3 rd420p_176x144:2:2883583:3:7077887:3 \
rd420np_176x144:-2.5:7077887:3:15466495:3 rd420p_176x144:0:7077887:3:15466495:3 \
rd420np_176x144:-1:15466495:3:32243711:3 rd420p_176x144:0:15466495:3:32243711:3 \
rd420nz_176x144:-10:15466495:3:32243711:3"
RD_QS="40 80 120 160 200"
# rdcase: drishti's points, by clip and configuration, for a later case to reuse: $CONF_MEMO/<clip:configuration>
# ---- 0.8.9's ACCEPTANCE — "output competitive enough to compare against `aomenc --cpu-used=8`" ----
# rdKIND_WxH:MAX:aomgood|aomrt:-:DB:BB — rdcase with aomenc as the first configuration (aompt): drishti deciding
# everything (262143, the partition from 8x8) against `aomenc --cpu-used=8` as the roadmap names it — aomenc's default
# good-quality usage, where libaom 3.15.3 codes speeds 6 to 9 identically (speed 6 is its fastest distinct
# good-quality setting) — and against `aomenc --rt --cpu-used=8`, its real-time speed 8; each over qindex 40 to 200 at
# matching --cq-level, scored the same way, MAX the most the BD-rate of drishti against aomenc may reach. Measured at
# 0.8.9 (176x144, six pictures): against the good-quality usage, natural pictures +14.79% and testsrc2 +27.17% (the
# mandelbrot clip -3.19%, the scene cut +31.23%; most of the synthetic clips' gap is palettes, which drishti did not
# code then: testsrc2 +6.32% without aomenc's — aomenc at --cpu-used=8 searches no intra block copy (libaom's
# good-quality speed features, use_intrabc 0 from speed 3) — and key frames alone are within 2% of aomenc's on natural
# and mandelbrot pictures), and against real-time speed 8, natural pictures -29.78% and testsrc2 -60.45% (mandelbrot
# -37.06%, the scene cut -35.65%). Each MAX is set some way outside the measured value, for libaom to move: drishti's
# curve is computed once per clip ($CONF_MEMO) and held to both. drishti takes hundreds to thousands of times the
# good-quality usage's encode time, and thousands of times real-time speed 8's. Since 0.8.10 bite 7 drishti decides
# palettes too (786431): testsrc2 -7.93% against the good-quality usage (palettes against palettes), -71.40% against
# real-time speed 8; the natural pictures are no screen content, so
# nothing changes there (+14.80%, -29.78%). The testsrc2 bars are re-set to those. Intra block copy (0.8.10 bite 8)
# changes neither stream: the natural pictures are no screen content, and on testsrc2 at 176x144 the key frame's trial
# keeps the frame without (the RD cases above), so "everything" (2097151) is 786431's stream on both clips.
# Eighth-sample vectors (0.8.10 bite 9) change both: deciding everything is 2883583 (everything, 4194303, less intra
# block copy, which changes neither stream), measured natural pictures +12.53% / -31.35%, testsrc2 -8.01% / -71.40%;
# the bars stand. scripts/departures.py measures the rest of the natural pictures' gap on libaom: with all of drishti's
# departures from its speed 6 at once, libaom codes this clip +12.22%, drishti now +0.77% from it (trellis and a local
# warp's NEWMV searched again are worth 2.7% and 3.3% of it given back one at a time). The trellis (0.8.10 bite 10)
# changes both again: deciding everything is 7077887 (everything, 8388607, less intra block copy); the bars stand. A
# local warp's NEWMV refined (0.8.10 bite 11) changes both again: deciding everything is 15466495 (everything, 16777215,
# less intra block copy and the scene cut, neither of which these clips' streams take); the bars stand. Global motion
# (0.8.10 bite 12) changes both again: deciding everything is 32243711 (everything, 33554431, less intra block copy
# and the scene cut), measured natural pictures +3.77% / -36.25%, testsrc2 -7.25% / -70.84%. With global motion the
# roadmap's tools for 0.8.10 are all in, and THE BARS ARE RE-SET to those values, each rounded outward to a multiple of
# 5: natural pictures 5 (from 25) and -35 (from -15), testsrc2 -5 (from 5) and -70 (from -55). The margin is no longer
# the 10 to 21 points left for libaom to move: the aomenc held to is libaom 3.15.3, and an upgrade re-measures them. A
# change to drishti that costs more than a point or two against aomenc now fails here.
ACC_CASES="rd420np_176x144:5:aomgood:-:32243711:3 rd420np_176x144:-35:aomrt:-:32243711:3 \
rd420p_176x144:-5:aomgood:-:32243711:3 rd420p_176x144:-70:aomrt:-:32243711:3"
# aomenc's RD point, for an rdcase whose first configuration is aomenc (DA aomgood: `aomenc --cpu-used=8`, its default
# good-quality usage; aomrt: `aomenc --rt --cpu-used=8`): the clip's pictures at --end-usage=q --cq-level QINDEX / 4
# (the same qindex: libaom's av1_quantizer_to_qindex), one thread. Printed as "bytes sse samples peak", scored as
# enc-check scores drishti's stream: the IVF file's bytes, and the squared error of aomdec's output over every sample of
# every plane of every picture against the clip (cmp -l lists each differing byte, octal)
aompt() { # n q which usage w h fr
    local n="$1" q="$2" which="$3" usage="$4" w="$5" h="$6" fr="$7" f="$WORK/${1}_q${2}_$3" sse
    rm -f "$f.ivf" "$f.yuv"
    aomenc --codec=av1 -w "$w" -h "$h" --i420 --fps=30/1 --limit="$fr" --threads=1 --row-mt=0 "--$usage" \
        --cpu-used=8 --end-usage=q --cq-level=$((q / 4)) --ivf -o "$f.ivf" "$WORK/$n.src.yuv" >/dev/null 2>&1 \
        && aomdec --rawvideo -o "$f.yuv" "$f.ivf" >/dev/null 2>&1 || return 1
    [ -s "$f.ivf" ] && [ "$(stat -c %s "$f.yuv")" = "$(stat -c %s "$WORK/$n.src.yuv")" ] || return 1
    sse=$(cmp -l "$WORK/$n.src.yuv" "$f.yuv" | awk '
        function oct(s,   v, i) { v = 0; for (i = 1; i <= length(s); i++) v = v * 8 + substr(s, i, 1); return v }
        { e = oct($2) - oct($3); s += e * e } END { printf "%d", s }')
    echo "$(stat -c %s "$f.ivf") $sse $(stat -c %s "$WORK/$n.src.yuv") 255"
}
rdcase() { # spec = rdKIND_WxH:MAX:DA:BA:DB:BB
    local spec="$1" kind geo pf bd fmt src w h q out pts="" dd bb pass_n fr=1 vf=""
    local base mx da ba db bbb
    IFS=: read -r base mx da ba db bbb <<< "$spec"
    IFS=_ read -r kind geo <<< "$base"
    local n="${base}_d${da}b${ba}_d${db}b${bbb}" aom=""
    case "$da" in aomgood | aomrt) aom="${da#aom}"; n="${base}_${da}8_d${db}b${bbb}" ;; esac
    w="${geo%x*}"; h="${geo#*x}"
    case "$kind" in
        rd420)    pf=yuv420p;     bd=8;  fmt=1; src=mandelbrot ;;
        rd420t)   pf=yuv420p;     bd=8;  fmt=1; src=testsrc2 ;;
        rd420i)   pf=yuv420p;     bd=8;  fmt=1; src=icons ;;
        rd444b10) pf=yuv444p10le; bd=10; fmt=3; src=mandelbrot ;;
        rd420p)   pf=yuv420p;     bd=8;  fmt=1; src=testsrc2; fr=6; vf="$PAN_VF" ;;
        rd420mp)  pf=yuv420p;     bd=8;  fmt=1; src=mandelbrot; fr=6; vf="$PAN_VF" ;;
        rd420c)   pf=yuv420p;     bd=8;  fmt=1; src=cut; fr=6 ;;
        rd420n)   pf=yuv420p;     bd=8;  fmt=1; src=natural ;;
        rd420np)  pf=yuv420p;     bd=8;  fmt=1; src=natural; fr=6 ;;
        rd420nz)  pf=yuv420p;     bd=8;  fmt=1; src=natural; fr=6; vf="zoom" ;;
        *) echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    rm -f "${WORK:?}/$n.src.yuv"
    if [ "$src" = "icons" ]; then
        icons_src "$w" "$h" "$fr" "$pf" "" "$WORK/$n.src.yuv" \
            || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    elif [ "$src" = "cut" ]; then
        # a scene cut: three testsrc2 pictures, then three mandelbrot ones
        ffmpeg -loglevel error -y -f lavfi -i "testsrc2=size=${w}x${h}:rate=30" -frames:v 3 -pix_fmt "$pf" \
            -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null && ffmpeg -loglevel error -y -f lavfi \
            -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v 3 -pix_fmt "$pf" -f rawvideo "$WORK/$n.b.yuv" 2>/dev/null \
            || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
        cat "$WORK/$n.b.yuv" >> "$WORK/$n.src.yuv"
    elif [ "$src" = "natural" ]; then
        # natural pictures: libaom's published av1-1-b8-02-allintra (trees against the sky, 352x288 4:2:0, 39 pictures),
        # as aomdec decodes it, scaled to W x H
        if [ ! -s "$VDIR/av1-1-b8-02-allintra.ivf" ]; then
            skip_case "$n" "no $VDIR/av1-1-b8-02-allintra.ivf (the published corpus)"; return
        fi
        # KIND 420nz (bite 12): the first picture again and again, turned and zoomed more each picture (ZOOM_VF)
        local natvf="scale=${w}:${h}"
        if [ "$vf" = "zoom" ]; then natvf="loop=loop=-1:size=1,$ZOOM_VF:s=${w}x${h}:fps=30"; fi
        aomdec --rawvideo -o "$WORK/$n.nat.yuv" "$VDIR/av1-1-b8-02-allintra.ivf" >/dev/null 2>&1 \
            && ffmpeg -loglevel error -y -f rawvideo -pix_fmt yuv420p -s 352x288 -i "$WORK/$n.nat.yuv" \
              -vf "$natvf" -frames:v "$fr" -pix_fmt "$pf" -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null \
            || { echo "  $n: SETUP FAILED (aomdec / ffmpeg)"; fail=$((fail+1)); return; }
    else
        ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30" ${vf:+-vf "$vf"} -frames:v "$fr" \
            -pix_fmt "$pf" -f rawvideo "$WORK/$n.src.yuv" 2>/dev/null \
            || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    fi
    local which=0 memo before
    for dd in "$da:$ba" "$db:$bbb"; do
        local d="${dd%%:*}" b="${dd##*:}"
        memo="$base:$d:$b"
        # drishti's curve at this configuration on this clip, encoded and judged by an earlier case of this run, as
        # either of its configurations: the same encoder on the same input, so the same points (the acceptance cases
        # hold one curve to two anchors; a case whose first configuration an earlier case's second was reuses it)
        if { [ "$which" = 1 ] || [ -z "$aom" ]; } && [ -s "$CONF_MEMO/$memo" ]; then
            pts="$pts $(awk -v w="$which" '
                { for (i = 1; i + 3 <= NF; i += 4) printf "%s%s %s %s %s %s", (i > 1) ? " " : "", w, $i, $(i + 1),
                    $(i + 2), $(i + 3) }' "$CONF_MEMO/$memo")"
            which=1; continue
        fi
        before="$pts"
        for q in $RD_QS; do
            if [ "$which" = 0 ] && [ -n "$aom" ]; then
                local ap
                if [ "$pf" != yuv420p ] || ! ap=$(aompt "$n" "$q" "$which" "$aom" "$w" "$h" "$fr"); then
                    echo "  ${n}_q${q}_$which: SETUP FAILED (aomenc / aomdec)"; fail=$((fail+1)); return
                fi
                pts="$pts $which $ap"; continue
            fi
            rm -f build/enc-input.yuv build/enc-input.cfg build/enc-out.ivf "${WORK:?}/${n}_q${q}_$which.ivf"
            cp "$WORK/$n.src.yuv" build/enc-input.yuv
            echo "$w $h $bd $fmt $q $b 64 $d $fr" > build/enc-input.cfg
            out=$(timeout $((1200 * CONF_TMUL)) ./build/drishti-enc-check 2>&1)
            if [ $? -ne 0 ] || ! echo "$out" | grep -q '^SUMMARY ok'; then
                echo "  ${n}_q${q}_$which: REGRESSED (the encoder's own check)"; fail=$((fail+1)); return
            fi
            cp build/enc-out.ivf "$WORK/${n}_q${q}_$which.ivf"
            vs_judge "${n}_q${q}_$which" "$fr"
            pts="$pts $which $(echo "$out" | sed -n 's/^ENC bytes=\([0-9]*\) .*/\1/p') $(echo "$out" \
              | sed -n 's/^RD sse=\([0-9]*\) samples=\([0-9]*\) peak=\([0-9]*\).*/\1 \2 \3/p')"
        done
        if [ "$which" = 1 ] || [ -z "$aom" ]; then
            # kept without the configuration's position: bytes sse samples peak, five times
            echo "${pts#"$before" }" | awk '
                { for (i = 1; i + 4 <= NF; i += 5) printf "%s%s %s %s %s", (i > 1) ? " " : "", $(i + 1), $(i + 2),
                    $(i + 3), $(i + 4) }' > "$CONF_MEMO/$memo.part" && mv -f "$CONF_MEMO/$memo.part" "$CONF_MEMO/$memo"
        fi
        which=1
    done
    # pts: which bytes sse samples peak, ten times; the BD-rate of the second configuration against the first
    local verdict
    verdict=$(echo "$pts" | awk -v bdmax="$mx" '
        { for (i = 1; i + 4 <= NF; i += 5) { d = ($i == 0) ? 0 : 3; k = n[d]++; r[d, k] = log($(i + 1));
            p[d, k] = 10 * log($(i + 4) * $(i + 4) * $(i + 3) / ($(i + 2) > 0 ? $(i + 2) : 1)) / log(10) } }
        function lr(d, x,   j, a, b, t) {      # log-rate at PSNR x on curve d (points sorted by PSNR)
            for (j = 0; j + 1 < n[d]; j++) { a = p[d, j]; b = p[d, j + 1]
                if ((x >= a && x <= b) || (x <= a && x >= b)) { t = (b == a) ? 0 : (x - a) / (b - a)
                    return r[d, j] + t * (r[d, j + 1] - r[d, j]) } }
            return "none" }
        END {
            if (n[0] != 5 || n[3] != 5) { print "BAD points"; exit }
            lo0 = p[0, 0]; hi0 = p[0, 0]; lo3 = p[3, 0]; hi3 = p[3, 0]
            for (j = 0; j < 5; j++) { if (p[0, j] < lo0) lo0 = p[0, j]; if (p[0, j] > hi0) hi0 = p[0, j]
                                      if (p[3, j] < lo3) lo3 = p[3, j]; if (p[3, j] > hi3) hi3 = p[3, j] }
            lo = (lo0 > lo3) ? lo0 : lo3; hi = (hi0 < hi3) ? hi0 : hi3
            if (hi <= lo) { print "BAD overlap"; exit }
            acc = 0
            for (k = 0; k <= 200; k++) { x = lo + (hi - lo) * k / 200; a = lr(0, x); b = lr(3, x)
                if (a == "none" || b == "none") { print "BAD interpolation"; exit }
                acc += b - a }
            bd = (exp(acc / 201) - 1) * 100
            printf "%s %.2f %.2f %.2f\n", (bd <= bdmax + 0) ? "OK" : "WORSE", bd, lo, hi }')
    local against="decide $da in $ba"
    [ "$aom" = good ] && against="aomenc --cpu-used=8"
    [ "$aom" = rt ] && against="aomenc --rt --cpu-used=8"
    case "$verdict" in
        OK*) echo "  $n: BD-rate of decide $db in blocks from $bbb against $against" \
               "$(echo "$verdict" | awk '{print $2}')% over $(echo "$verdict" | awk '{print $3 "-" $4}') dB" \
               "(at most $mx%)"; pass=$((pass+1)) ;;
        WORSE*) echo "  $n: REGRESSED (BD-rate $(echo "$verdict" | awk '{print $2}')%, not at most $mx%)"
               fail=$((fail+1)) ;;
        *) echo "  $n: SETUP FAILED (the RD curves: $verdict)"; fail=$((fail+1)) ;;
    esac
}
hdr_s_ok=0; hdr_s_n=0; hdr_f_ok=0; hdr_f_n=0; hdr_eq=0; hdr_i_ok=0; hdr_i_n=0; hdr_streams=0
# the census of the inter syntax rewritten (programs/hdr-rewrite.cyr's CENSUS line, its Av1HrCensus order), summed over
# every stream of every group
HDR_CENSUS_NAMES="primary_ref error_resilient switch_frame short_signaling size_override found_ref frame_ids
high_precision switchable_filter frame_filter motion_mode_switchable ref_frame_mvs reference_select skip_mode
warped_motion gm_translation gm_rotzoom gm_affine segmentation seg_kept_features seg_kept_map lf_delta_update
film_grain grain_reloaded hidden_frame"
# the branches no stream drishti has reaches, held by the unit suite and the fuzz harness alone: libaom compiles short
# signaling out (FRAME_REFS_SHORT_SIGNALING 0) and searches ROTZOOM models only
HDR_CENSUS_UNREACHED="short_signaling gm_translation gm_affine"
hdr_cen=(0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0)
hdr_rewrite_case() { # ivf
    local f="$1" n out rc sum
    n=$(basename "$f" .ivf)
    rm -f build/hdr-rewrite-input.ivf build/hdr-rewrite.emit
    cp "$f" build/hdr-rewrite-input.ivf 2>/dev/null || { echo "  rewrite $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    out=$(timeout $((60 * CONF_TMUL)) ./build/drishti-hdr-rewrite 2>&1); rc=$?
    sum=$(echo "$out" | grep '^SUMMARY seq=')
    if [ "$rc" -ne 0 ] || [ -z "$sum" ]; then
        echo "  rewrite $n: REGRESSED (exit $rc: a crash, timeout or unreadable stream)"; fail=$((fail+1)); return
    fi
    if echo "$out" | grep -qE ' DIFF |UNPARSED'; then
        echo "  rewrite $n: REGRESSED"; echo "$out" | grep -E ' DIFF |UNPARSED' | head -3 | sed 's/^/    /'
        fail=$((fail+1)); return
    fi
    local v=()
    read -r -a v <<< "$(echo "$sum" | sed -E 's/.*seq=([0-9]+)\/([0-9]+) intra=([0-9]+)\/([0-9]+) inter=([0-9]+)\/([0-9]+) equiv=([0-9]+) unparsed=[0-9]+.*/\1 \2 \3 \4 \5 \6 \7/')"
    if [ "${#v[@]}" -ne 7 ] || [ "${v[1]}" -eq 0 ]; then
        echo "  rewrite $n: REGRESSED (no sequence header rewritten: $sum)"; fail=$((fail+1)); return
    fi
    local c=()
    read -r -a c <<< "$(echo "$out" | sed -n 's/^CENSUS //p')"
    if [ "${#c[@]}" -ne "${#hdr_cen[@]}" ]; then
        echo "  rewrite $n: REGRESSED (no CENSUS line of ${#hdr_cen[@]} counts)"; fail=$((fail+1)); return
    fi
    local k
    for k in "${!c[@]}"; do hdr_cen[k]=$((hdr_cen[k]+c[k])); done
    hdr_s_ok=$((hdr_s_ok+v[0])); hdr_s_n=$((hdr_s_n+v[1])); hdr_f_ok=$((hdr_f_ok+v[2])); hdr_f_n=$((hdr_f_n+v[3]))
    hdr_i_ok=$((hdr_i_ok+v[4])); hdr_i_n=$((hdr_i_n+v[5])); hdr_eq=$((hdr_eq+v[6])); hdr_streams=$((hdr_streams+1))
    pass=$((pass+1))
}
hdr_group() { # label ivf... — one rewrite case per stream, then the group's header counts
    local label="$1" f; shift
    hdr_s_ok=0; hdr_s_n=0; hdr_f_ok=0; hdr_f_n=0; hdr_eq=0; hdr_i_ok=0; hdr_i_n=0; hdr_streams=0
    for f in "$@"; do [ -f "$f" ] && hdr_rewrite_case "$f"; done
    echo "  rewrite $label: $hdr_streams streams; sequence headers $hdr_s_ok/$hdr_s_n, intra and shown-existing frame" \
      "headers $hdr_f_ok/$hdr_f_n and inter frame headers $hdr_i_ok/$hdr_i_n bit-exact, $hdr_eq EQUIV"
}
# every branch of the inter header writer that a stream reaches must have been reached by one, summed over all three
# groups (a corpus that stops reaching one stops being evidence for it); the unreached ones are named, not passed
hdr_census() {
    local names=() k line="" zero="" u
    read -r -a names <<< "$(echo $HDR_CENSUS_NAMES)"
    for k in "${!names[@]}"; do
        line="$line ${names[k]}=${hdr_cen[k]}"
        case " $HDR_CENSUS_UNREACHED " in
            *" ${names[k]} "*)
                if [ "${hdr_cen[k]}" -ne 0 ]; then zero="$zero ${names[k]}(now-reached:remove-from-HDR_CENSUS_UNREACHED)"; fi ;;
            *) if [ "${hdr_cen[k]}" -eq 0 ]; then zero="$zero ${names[k]}"; fi ;;
        esac
    done
    echo "  rewrite census (inter headers):$line"
    if [ -n "$zero" ]; then
        echo "  rewrite census: REGRESSED (branches the corpus no longer reaches, or newly reaches:$zero)"
        fail=$((fail+1))
    else
        echo "  rewrite census: every branch reached but$(for u in $HDR_CENSUS_UNREACHED; do printf ' %s' "$u"; done)," \
          "which the unit suite and tests/av1_hdrw.fcyr hold"
        pass=$((pass+1))
    fi
}
writer_streams() {
    rm -f build/writer-*.ivf
    : > build/hdr-rewrite.emit
    timeout $((60 * CONF_TMUL)) ./build/drishti-hdr-rewrite > "$WORK/writer-emit.log" 2>&1
    rm -f build/hdr-rewrite.emit
    local c
    for c in $WRITER_CASES; do
        rm -f "${WORK:?}/$c.ivf"
        if [ ! -s "build/$c.ivf" ]; then echo "  $c: SETUP FAILED (the writers emitted no stream)"; fail=$((fail+1)); continue; fi
        cp "build/$c.ivf" "$WORK/$c.ivf"
        vs_judge "$c" 1
    done
}
echo "--- header writers: every sequence and frame header rewritten bit-exact (committed reproducers) ---"
hdr_committed() { hdr_group "committed reproducers" tests/repro/*.ivf tests/repro/refused/*.ivf; }
M hdr_committed

# ---- OOM FAULT INJECTION (0.8.5) — scripts/oom-sweep.sh, over the committed reproducers (no libaom needed) ----
# Every allocation in src/ goes through dr_alloc, and the harness's build/conformance-input.oom = k makes the k-th one
# fail, once. Every such run must stop with DR_ERR_OOM and nothing else: not a crash or hang, not a decoded unit that
# differs from the fault-free decode, not another error code, not a silent success (scripts/oom-sweep.sh says why
# each is a defect). srmin-16x16 fails EVERY k; the others fail each allocation SITE (a site-tagged copy of the
# harness traces which call is which) at its first, last and three spaced occurrences. Each fault-free baseline must
# match the stream's committed reference md5s first. Together they reach every decode-lane site any committed
# reproducer reaches (the summary line counts them); the encode lane and the other codec families are swept in their
# own suites (dr_alloc_sweep). The site tagging needs python3: without it the section is skipped, never passed.
OOM_CASES="srmin-16x16:full srmin-24x24:sites fg-b10-422-72x40:sites inter-6frame:sites jnt-ctx-96x64:sites
obmc-edge-96x80:sites fmt-b12-444-72x56:sites qm-iq-128x96:sites ibc-sb128-352x288:sites lst-384x256:sites"
oomcase() { # name:mode
    local n="${1%%:*}" mode="${1##*:}" lst="" res rc
    [ -f "tests/repro/$n.lst" ] && lst="tests/repro/$n.lst"
    if [ ! -f "tests/repro/$n.ivf" ] || [ ! -f "tests/repro/$n.md5" ]; then
        echo "  oom $n: FIXTURE MISSING"; fail=$((fail+1)); return
    fi
    res=$(OOM_SITES_ACC="$WORK/oom-sites.acc" scripts/oom-sweep.sh sweep "$n" "tests/repro/$n.ivf" "$mode" "$lst" \
      "tests/repro/$n.md5"); rc=$?
    if [ "$rc" -eq 0 ]; then
        echo "  oom $n ($mode): $(echo "$res" | sed -n "s/^RESULT $n //p")"; pass=$((pass+1))
    else
        echo "  oom $n ($mode): REGRESSED"; echo "$res" | sed 's/^/    /'; fail=$((fail+1))
    fi
}
echo "--- OOM fault injection: every failed allocation must stop the decode with DR_ERR_OOM ---"
# one step in this shell, whatever CONFORMANCE_JOBS says: the sites are counted over every case, and oom-sweep.sh runs
# each case's failure points in parallel itself, from the repository's build/oom
oom_section() {
    local c
    mkdir -p "$WORK"
    if ! command -v python3 >/dev/null 2>&1; then
        for c in $OOM_CASES; do skip_case "oom_${c%%:*}" "python3 not on PATH (the site tagging)"; done
    elif ! scripts/oom-sweep.sh sites > "$WORK/oom-sites.log" 2>&1; then
        echo "  oom: the site-tagged harness did not build (see $WORK/oom-sites.log): REGRESSED"; fail=$((fail+1))
    else
        : > "$WORK/oom-sites.acc"
        for c in $OOM_CASES; do oomcase "$c"; done
        echo "  oom: $(sort -u "$WORK/oom-sites.acc" | wc -l) of $(wc -l < build/oom/sites.txt) allocation sites reached"
    fi
}
M oom_section

# ---- THE MEMORY BOUND (0.8.5) — every committed reproducer, fed MEM_PASSES times through ONE decoder ----
# drishti's allocator never frees; a streaming decoder now serves each frame from an arena it rewinds at the next
# frame start, takes its frames from a pool it reuses, and keeps only what outlives a frame (src/av1_dpb.cyr, MEMORY).
# Each stream opens with a sequence header and a keyframe, so re-feeding it restarts it cleanly. Every unit of every
# pass must match the stream's committed reference md5 (the harness poisons the arena at every reset, so a pointer
# into reclaimed memory reads 0xA5 garbage and shows here), and from the third pass on the decoder must take NO
# bytes from the global allocator (the harness's "mem pass" lines). Before 0.8.5 every pass took ~35-60 bytes per
# pixel per frame again. A scalable stream is decoded at operating point 0 (its .md5 lines for op 0).
MEM_PASSES=4
memcase() { # name
    local n="$1" ivf="tests/repro/$1.ivf" md5f="tests/repro/$1.md5" lst="tests/repro/$1.lst" log nl nu u k want got
    local bad=0 grew
    if [ ! -f "$ivf" ] || [ ! -f "$md5f" ]; then echo "  mem $n: FIXTURE MISSING"; fail=$((fail+1)); return; fi
    rm -f build/conformance-input.ivf build/conformance-input.lst build/conformance-input.op \
      build/conformance-input.loops build/conformance-out-*.yuv
    cp "$ivf" build/conformance-input.ivf || { echo "  mem $n: SETUP FAILED"; fail=$((fail+1)); return; }
    [ -f "$lst" ] && cp "$lst" build/conformance-input.lst
    echo "$MEM_PASSES" > build/conformance-input.loops
    log="$WORK/mem-$n.log"
    run_harness "$log" || bad=1
    rm -f build/conformance-input.loops build/conformance-input.lst
    nl=$(grep -c '^frame [0-9]' "$log" || true)
    nu=$((nl / MEM_PASSES))
    if [ "$nu" -lt 1 ] || [ $((nu * MEM_PASSES)) -ne "$nl" ]; then
        echo "  mem $n: REGRESSED ($nl units over $MEM_PASSES passes)"; fail=$((fail+1)); return
    fi
    u=1
    while [ "$u" -le "$nl" ]; do
        k=$(( (u - 1) % nu + 1 ))
        if [ "$(awk 'NR == 1 { print NF }' "$md5f")" = 3 ]; then
            want=$(awk -v u="$k" '$1 == 0 && $2 == u { print $3 }' "$md5f"); [ -z "$want" ] && want="-"
        else
            want=$(sed -n "${k}p" "$md5f")
        fi
        got=""
        [ -f "build/conformance-out-$u.yuv" ] && got=$(md5sum < "build/conformance-out-$u.yuv" | cut -c1-32)
        if [ "$want" = "-" ]; then [ -z "$got" ] || bad=$((bad+1))
        elif [ "$got" != "$want" ]; then bad=$((bad+1)); fi
        u=$((u + 1))
    done
    grew=$(awk '$1 == "mem" && $3 >= 3 { s += $5 } END { print s + 0 }' "$log")
    if [ "$bad" -eq 0 ] && [ "$grew" -eq 0 ] && [ "$(grep -c '^mem pass' "$log" || true)" -eq "$MEM_PASSES" ]; then
        echo "  mem $n: $nu units x $MEM_PASSES passes OK, $(awk '$1 == "mem" && $3 == 1 { b = $5 }
          $1 == "mem" { a = $7; f = $9 } END { printf "pass 1 took %d bytes; settled at a %d-byte arena + %d frames", b, a, f }' \
          "$log")"
        pass=$((pass+1))
    else
        echo "  mem $n: REGRESSED ($bad of $nl units differ; passes 3+ took $grew bytes)"; fail=$((fail+1))
    fi
}
echo "--- the memory bound: each reproducer $MEM_PASSES times through one decoder, settling at a fixed footprint ---"
mkdir -p "$WORK"
for f in tests/repro/*.ivf; do C memcase "$(basename "$f" .ivf)"; done

if [ "$CONF_LIST" != 1 ] && { ! command -v aomenc >/dev/null 2>&1 || ! command -v aomdec >/dev/null 2>&1; }; then
    echo "--- generated + published corpus ---"
    skip_external "libaom aomenc/aomdec not on PATH"
    finish
fi

mkdir -p "$WORK"

# A continuous-tone source: libaom's screen-content detector flags synthetic test
# patterns and turns on palette/intrabc, which drishti rejects by design. It is cached, so it
# is written to a temporary name and moved into place only when complete: an interrupted
# ffmpeg must not leave a short source behind for every later run to encode from.
SRC_BYTES=$(( FRAME_LIMIT * CORPUS_FRAME ))
if [ "$CONF_LIST" != 1 ] && [ "$(stat -c %s "$WORK/src.yuv" 2>/dev/null || echo 0)" -ne "$SRC_BYTES" ]; then
    # This bail must mirror the aomenc/aomdec one above: the committed reproducers already
    # ran and are HARD cases, so their result is kept, and every libaom case is counted as
    # skipped rather than vanishing. It fires on any ffmpeg failure, not just a missing
    # binary — no lavfi mandelbrot source, full disk, and so on.
    rm -f "$WORK/src.yuv" "$WORK/src.yuv.part"
    if ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${CORPUS_W}x${CORPUS_H}:rate=30" \
        -frames:v $FRAME_LIMIT -pix_fmt yuv420p -f rawvideo "$WORK/src.yuv.part" 2>/dev/null; then
        mv -f "$WORK/src.yuv.part" "$WORK/src.yuv"
    else
        rm -f "$WORK/src.yuv.part"
        echo "--- generated + published corpus ---"
        skip_external "ffmpeg could not generate the source"
        finish
    fi
fi

# This generated corpus pins --sb-size=64 deliberately: it is the 64-superblock control
# path, kept green independently of the 128 path that the 128x128-superblock gate un-gated in 0.7.126. The 128
# coverage comes from the published vectors below (all of which use 128 by default).
# The previous run's stream is deleted FIRST: without that, a failed encode left the last
# run's .ivf in place and check() scored it as if this run had produced it.
enc() { # name kf_only extra...
    local name="$1"; shift
    local kfonly="$1"; shift
    local kf=""
    [ "$kfonly" = "1" ] && kf="--kf-max-dist=1 --limit=1"
    [ "$kfonly" = "1" ] || kf="--lag-in-frames=0 --limit=$FRAME_LIMIT"
    rm -f "$WORK/$name.ivf"
    aomenc --codec=av1 -w $CORPUS_W -h $CORPUS_H --i420 --sb-size=64 --cpu-used=8 --end-usage=q \
        --cq-level=40 --aq-mode=0 --deltaq-mode=0 --enable-restoration=0 \
        --tune-content=default --enable-palette=0 --enable-intrabc=0 $kf "$@" \
        --ivf -o "$WORK/$name.ivf" "$WORK/src.yuv" 2>/dev/null
}

# EVERY frame of every corpus entry is a HARD gate as of 0.7.129 — keyframes and inter
# frames alike. The two defects this comment used to describe as permanent xfails (a
# "reconstruction rounding" drift of max |delta| 2..4, and an entropy desync tripping
# SymbolMaxBits) are both FIXED; neither was what its name suggested. The drift was
# warpEstimation's least-squares constants plus per-leaf LoopfilterTxSizes; the desync was
# the temporal-MV scan never running plus CDF counters surviving a frame boundary.
# PER-FRAME DIVERGENCE DETAIL. A differing md5 says only "not equal", which is why the inter
# gap has been carried as a guessed "max |delta| 2..4, ~7% of samples" that no gate could
# reproduce. These numbers say HOW a frame differs: which plane, how many samples, and by how
# much. That distinction is the whole diagnosis — a scattered 1-2 LSB spread across all planes
# is a ROUNDING bug, a large count with a big max is a DESYNC, and a clean Y with dirty chroma
# is a chroma-path bug (which is exactly how the CfL edge-chroma bug was caught).
frame_delta() { # got ref -> "Y=count/max U=count/max V=count/max"
    cmp -l "$1" "$2" 2>/dev/null | awk -v y="$CORPUS_Y" -v c="$CORPUS_C" '
    { o = $1; a = strtonum("0" $2); b = strtonum("0" $3); d = (a > b ? a - b : b - a)
      if (o <= y)         { yn++; if (d > ym) ym = d }
      else if (o <= y + c) { un++; if (d > um) um = d }
      else                { vn++; if (d > vm) vm = d } }
    END { printf "Y=%d/%d U=%d/%d V=%d/%d", yn+0, ym+0, un+0, um+0, vn+0, vm+0 }'
}
# The frames to score come from the REFERENCE decode, never from drishti's own demux count:
# the old loop iterated drishti's "demuxed N" line, so a drishti that read 0 frames (or
# stopped early) scored nothing for those frames and failed nothing. The reference must also
# hold exactly the frames the encode asked for, so a short cached source cannot shrink a case.
gen_seen=""
check() { # name expect(all|keyframe) frames_expected
    local name="$1" expect="$2" want_n="$3"
    gen_seen="$gen_seen $name"
    if [ ! -s "$WORK/$name.ivf" ]; then
        echo "  $name: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return
    fi
    run_drishti "$WORK/$name.ivf" "$WORK/$name.log" || {
        echo "  $name: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    rm -f "$WORK/$name.ref"
    aomdec --rawvideo -o "$WORK/$name.ref" "$WORK/$name.ivf" 2>/dev/null
    local refsz; refsz=$(stat -c %s "$WORK/$name.ref" 2>/dev/null || echo 0)
    if [ "$refsz" -eq 0 ]; then
        echo "  $name: SETUP FAILED (aomdec produced no reference)"; fail=$((fail+1)); return
    fi
    local n=$(( refsz / CORPUS_FRAME ))
    if [ $(( refsz % CORPUS_FRAME )) -ne 0 ] || [ "$n" -ne "$want_n" ]; then
        echo "  $name: SETUP FAILED (reference holds $refsz bytes, not $want_n frame(s) of $CORPUS_FRAME)"
        fail=$((fail+1)); return
    fi
    local line="  $name:"
    local k=1
    while [ "$k" -le "$n" ]; do
        local off=$(( (k-1) * CORPUS_FRAME ))
        dd if="$WORK/$name.ref" bs=1 skip=$off count=$CORPUS_FRAME of="$WORK/$name.f$k" status=none 2>/dev/null
        local a b st
        a=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
        b=$(md5sum "$WORK/$name.f$k" 2>/dev/null | cut -d' ' -f1)
        if [ -z "$a" ]; then st="reject"; else
            if [ "$a" = "$b" ]; then st="OK"; else
                st="differs $(frame_delta "build/conformance-out-$k.yuv" "$WORK/$name.f$k")"
            fi
        fi
        if [ "$st" = "OK" ]; then
            line="$line f$k=OK"; pass=$((pass+1))
        elif [ "$expect" = "keyframe" ] && [ "$k" -gt 1 ]; then
            line="$line f$k=xfail($st)"; xfail=$((xfail+1))
        else
            line="$line f$k=REGRESSED($st)"; fail=$((fail+1))
        fi
        k=$((k+1))
    done
    echo "$line"
}

echo "--- generated corpus (libaom-encoded, libaom reference pixels) ---"
# one step in this shell: its streams are encoded from $WORK/src.yuv, and the header writers read them from $WORK
gen_corpus() {
enc kf_only     1
enc seq_filters 0
enc seq_nofilt  0 --enable-cdef=0 --loopfilter-control=0

# KEYFRAME decode is bit-exact and is a HARD gate.
check kf_only all 1
# HARD on every frame, filters included. Reaching this took the temporal-MV scan gate, the
# deblocker's ref/mode deltas, the CDF counter reset, warpEstimation's LS constants and
# per-leaf LoopfilterTxSizes -- see the 0.7.129 CHANGELOG.
check seq_filters all $FRAME_LIMIT
# HARD on every frame: with the loop filters off, all five frames are bit-exact. This is the
# inter-decode path with no filtering in the way, so it pins MC, the warp model, the residual
# and the entropy decode together.
check seq_nofilt  all $FRAME_LIMIT
# GEN_CASES is what the skip path counts; the calls above are what runs. They must agree, or
# a generated case could run here and be missing from the skip count elsewhere.
[ "$gen_seen" = " $GEN_CASES" ] || {
    echo "  harness: GEN_CASES ($GEN_CASES) is out of step with the check calls ($gen_seen)"
    fail=$((fail+1)); }
}
M gen_corpus

# ---- PUBLISHED conformance vectors (libaom's own corpus + its own reference MD5s) ----
# These are the real thing: streams drishti never touched, with checksums published by
# the reference implementation. They ALL use 128x128 superblocks (libaom's default), so
# every one of them rejected outright until the 128x128-superblock gate landed. Their .md5
# companion holds ONE LINE PER FRAME, and since 0.8.3 (the streaming harness) EVERY frame is
# scored, not just the keyframe. Since 0.8.5 the list is libaom's whole AV1 corpus, and drishti must output
# exactly as many frames as the .md5 lists: an extra frame past the last md5 line is a regression too.
VDIR="${CONFORMANCE_VECTORS:-build/vectors}"
AOM_BASE="${CONFORMANCE_AOM_BASE:-https://storage.googleapis.com/aom-test-data}"
# Frames that are KNOWN GAPS, as name:frame. A named cause on a gap is a HYPOTHESIS until it
# is fixed: quantizer-00 and mfmv were once filed here as "coded_lossless" and "loop
# restoration", and both turned out to be the CDEF-grid heap overflow (av1_clear_cdef).
# (av1-1-b8-05-mv frames 3-4 were listed here from 0.8.3 bite 1 until bite 5 fixed them: the
# compound_idx context's order-hint term, threaded in as a constant 0 — see tests/repro/jnt-ctx-*.)
# A listed frame that now MATCHES fails the gate, so this list cannot go stale.
PUBLISHED_XFAIL_FRAMES=""

mkdir -p "$VDIR"
# Downloads land under a .part name of the process that makes them and are moved into place only when complete, so an
# interrupted transfer cannot leave a truncated vector in the cache for every later run. One process at a time fetches a
# vector, under a lock of its own (0.9.8: two of them, in one run or two, wrote one .part between them, and what was
# moved into place was neither's): those that waited find it there. A vector that is there is only read, so a cache that
# needs nothing is not written to. The lock files stay: to delete one is to take it from under who waits for it.
have() { local f; for f in "$@"; do [ -s "$f" ] || return 1; done; }
fetch_once() { # function dir name file... -> 0 once dir holds the files, made there by "function name" if they are not
    local get="$1" d="$2" n="$3" f; shift 3
    local want=(); for f in "$@"; do want+=("$d/$f"); done
    have "${want[@]}" && return 0
    mkdir -p "$d/.locks" || return 1
    ( flock 8 || exit 1
      have "${want[@]}" || { "$get" "$n" && have "${want[@]}"; }
    ) 8> "$d/.locks/$n"
}
fetch_file() { # url file max-seconds
    local part="$2.part.$BASHPID"
    [ -s "$2" ] && return 0
    rm -f "${2:?}.part" "${2:?}.part".*   # what an interrupted download left: nobody else holds this file's lock
    curl -sf --max-time "$3" -o "$part" "$1" && mv -f "$part" "$2" && return 0
    rm -f "$part"; return 1
}
fetch_vec() { fetch_once fetch_vec_files "$VDIR" "$1" "$1.ivf" "$1.ivf.md5"; }   # name -> 0 if available
fetch_vec_files() { # name
    fetch_file "$AOM_BASE/$1.ivf" "$VDIR/$1.ivf" 120 && fetch_file "$AOM_BASE/$1.ivf.md5" "$VDIR/$1.ivf.md5" 60
}
# An .mkv-only published vector, put in the cache as the IVF + md5 pair check_published reads: the .mkv and its
# .mkv.md5 are fetched, the stream is remuxed LOSSLESSLY (ffmpeg -c copy: the temporal units are carried byte for byte)
# and the md5 file is reused as is (one md5 per frame).
fetch_mkv() { fetch_once fetch_mkv_files "$VDIR" "$1" "$1.ivf" "$1.ivf.md5"; }   # name -> 0 if available
fetch_mkv_files() { # name
    local part="$VDIR/$1.ivf.part.$BASHPID"
    fetch_file "$AOM_BASE/$1.mkv.md5" "$VDIR/$1.ivf.md5" 60 || return 1
    [ -s "$VDIR/$1.ivf" ] && return 0
    fetch_file "$AOM_BASE/$1.mkv" "$VDIR/$1.mkv" 120 || return 1
    rm -f "${VDIR:?}/$1.ivf.part" "${VDIR:?}/$1.ivf.part".*
    ffmpeg -loglevel error -y -i "$VDIR/$1.mkv" -c copy -f ivf "$part" < /dev/null 2>/dev/null \
        && mv -f "$part" "$VDIR/$1.ivf"
    local rc=$?
    rm -f "$part" "${VDIR:?}/$1.mkv"
    return $rc
}
# The md5 of frame k in the PUBLISHED convention. libaom's .md5 files checksum an I420 image even for a
# MONOCHROME stream: the Y plane followed by two 4:2:0 chroma planes of the neutral value 1 << (BitDepth - 1)
# (verified: av1-1-b8-24-monochrome matches on all 10 frames that way, and on none as Y alone). The harness writes
# the aomdec --rawvideo layout (Y alone), so the neutral planes are appended here, from the frame's dims and depth
# in the harness log ("frame k decoded WxH planes=P bitdepth=B").
published_md5() { # k log
    local k="$1" log="$2" geo np bd
    geo=$(sed -n "s/^frame $k decoded \([0-9]*x[0-9]*\) planes=\([0-9]*\) bitdepth=\([0-9]*\).*/\1 \2 \3/p" "$log")
    [ -f "build/conformance-out-$k.yuv" ] || return 0
    read -r geo np bd <<< "$geo"
    if [ "${np:-3}" != "1" ]; then md5sum "build/conformance-out-$k.yuv" | cut -d' ' -f1; return 0; fi
    local w="${geo%x*}" h="${geo#*x}"
    local n=$(( 2 * ((w + 1) / 2) * ((h + 1) / 2) )) mid=$(( 1 << (bd - 1) ))
    { cat "build/conformance-out-$k.yuv"
      LC_ALL=C awk -v n="$n" -v lo=$(( mid & 255 )) -v hi=$(( mid >> 8 )) -v two=$(( bd > 8 )) \
          'BEGIN { for (i = 0; i < n; i++) { if (two) printf "%c%c", lo, hi; else printf "%c", lo } }'
    } | md5sum | cut -d' ' -f1
}
check_published() { # name
    local name="$1"
    if ! fetch_vec "$name"; then skip_case "$name" "vector fetch failed"; return; fi
    local nref; nref=$(grep -cE '^[0-9a-f]{32}' "$VDIR/$name.ivf.md5" || true)
    if [ "$nref" -lt 1 ]; then
        echo "  $name: SETUP FAILED (published md5 file holds no md5)"; fail=$((fail+1)); return
    fi
    run_drishti "$VDIR/$name.ivf" "$WORK/$name.log" || {
        echo "  $name: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    local line="  $name:" k=1
    while [ "$k" -le "$nref" ]; do
        local ref got gap=0
        ref=$(grep -E '^[0-9a-f]{32}' "$VDIR/$name.ivf.md5" | sed -n "${k}p" | cut -d' ' -f1)
        got=$(published_md5 "$k" "$WORK/$name.log")
        case " $PUBLISHED_XFAIL_FRAMES " in *" $name:$k "*) gap=1 ;; esac
        if [ -n "$got" ] && [ "$got" = "$ref" ]; then
            if [ "$gap" = "1" ]; then
                line="$line f$k=MATCHES(remove-from-PUBLISHED_XFAIL_FRAMES)"; fail=$((fail+1))
            else
                line="$line f$k=OK"; pass=$((pass+1))
            fi
        elif [ "$gap" = "1" ]; then
            line="$line f$k=known-gap"; xfail=$((xfail+1))
        else
            line="$line f$k=REGRESSED"; fail=$((fail+1))
        fi
        k=$((k+1))
    done
    local ndec; ndec=$(grep -c '^frame [0-9]* decoded' "$WORK/$name.log")
    if [ "$ndec" -ne "$nref" ]; then
        line="$line REGRESSED(drishti output $ndec frames, the md5 file lists $nref)"; fail=$((fail+1))
    fi
    echo "$line"
}

# ---- THE 128-SB REPRODUCER (the CDEF-grid heap overflow — FIXED, kept as the regression guard) ----
# Same source, same encoder settings, ONLY --sb-size differs. BOTH must match now; 128 was
# the the CDEF-grid heap overflow xfail until av1_clear_cdef was bounded (src/av1_modeinfo.cyr). It stays a hard
# case because it was the minimal local trigger: it needs partial superblock coverage in
# BOTH dimensions (352x288 with 128-SBs leaves a 96-col x 32-row remainder), and it was
# CONTENT-dependent — the published 352x288 vectors cdfupdate/quantizer-32 have the same
# geometry and decoded fine even while the bug was live, because the out-of-bounds -1 only
# sometimes landed on a CDF word that frame actually read.
# Setup failures FAIL, as in oddmi(): libaom and ffmpeg are known present by this point, so a
# stream or reference that does not appear is a broken run, not a missing environment. Both
# used to `return 0` silently, and the old stream was never deleted, so a failed encode scored
# the previous run's file.
sbrepro() { # sbsize expect(match|xfail)
    local sb="$1" expect="$2" n="sbrepro_sb$1"
    rm -f "$WORK/r.yuv" "$WORK/sb$sb.ivf" "$WORK/sb$sb.ref"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=352x288:rate=30" -frames:v 1 \
        -pix_fmt yuv420p -f rawvideo "$WORK/r.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    aomenc --codec=av1 -w 352 -h 288 --i420 --cpu-used=8 --end-usage=q --cq-level=40 \
        --sb-size="$sb" --aq-mode=0 --deltaq-mode=0 --enable-restoration=0 \
        --tune-content=default --enable-palette=0 --enable-intrabc=0 --kf-max-dist=1 \
        --limit=1 --ivf -o "$WORK/sb$sb.ivf" "$WORK/r.yuv" 2>/dev/null
    [ -s "$WORK/sb$sb.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"
        fail=$((fail+1)); return; }
    run_drishti "$WORK/sb$sb.ivf" "$WORK/sb$sb.log" || {
        echo "  $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    aomdec --rawvideo -o "$WORK/sb$sb.ref" "$WORK/sb$sb.ivf" 2>/dev/null
    [ -s "$WORK/sb$sb.ref" ] || { echo "  $n: SETUP FAILED (aomdec produced no reference)"
        fail=$((fail+1)); return; }
    local a b
    a=$(md5sum build/conformance-out-1.yuv 2>/dev/null | cut -d' ' -f1)
    b=$(md5sum "$WORK/sb$sb.ref" 2>/dev/null | cut -d' ' -f1)
    if [ -n "$a" ] && [ "$a" = "$b" ]; then
        echo "  352x288 sb-size=$sb: keyframe BIT-EXACT"; pass=$((pass+1))
    elif [ "$expect" = "xfail" ]; then
        echo "  352x288 sb-size=$sb: keyframe differs (known gap)"; xfail=$((xfail+1))
    else
        echo "  352x288 sb-size=$sb: keyframe REGRESSED"; fail=$((fail+1))
    fi
}
# ---- ODD-MI GEOMETRY (the CfL edge-chroma bug — the CfL bottom-edge overhang) ----
# EVERY published vector's height is a multiple of 16 and enc()'s source is 64x64, so until
# this case existed the whole gate was blind to a frame whose bottom block OVERHANGS: a
# 4:2:0 keyframe with MiRows % 4 == 2 (luma height/8 odd) drove predict_chroma_from_luma to
# read the last VISIBLE luma row in place of the reconstructed overhang, shifting lumaAvg
# and every sample of the CfL block. Chroma-only, max |delta| 2, and invisible to an
# aligned corpus. 160x136 and 288x152 both reproduce; both superblock sizes are covered
# because the defect is independent of the CDEF-grid heap overflow. Keep at least one MiRows % 4 == 2 case here.
oddmi() { # w h sbsize
    local w="$1" h="$2" sb="$3" n="oddmi_${1}x${2}_sb${3}"
    rm -f "$WORK/$n.ivf" "$WORK/$n.ref"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v 1 \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    aomenc --codec=av1 -w "$w" -h "$h" --i420 --sb-size="$sb" --cpu-used=8 --end-usage=q \
        --cq-level=40 --aq-mode=0 --deltaq-mode=0 --enable-restoration=0 \
        --tune-content=default --enable-palette=0 --enable-intrabc=0 --kf-max-dist=1 \
        --limit=1 --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" 2>/dev/null
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"
        fail=$((fail+1)); return; }
    run_drishti "$WORK/$n.ivf" "$WORK/$n.log" || {
        echo "  $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    aomdec --rawvideo -o "$WORK/$n.ref" "$WORK/$n.ivf" 2>/dev/null
    [ -s "$WORK/$n.ref" ] || { echo "  $n: SETUP FAILED (aomdec produced no reference)"
        fail=$((fail+1)); return; }
    local a b
    a=$(md5sum build/conformance-out-1.yuv 2>/dev/null | cut -d' ' -f1)
    b=$(md5sum "$WORK/$n.ref" 2>/dev/null | cut -d' ' -f1)
    if [ -n "$a" ] && [ "$a" = "$b" ]; then
        echo "  ${w}x${h} sb-size=$sb (MiRows%4==2): keyframe BIT-EXACT"; pass=$((pass+1))
    else
        echo "  ${w}x${h} sb-size=$sb (MiRows%4==2): keyframe REGRESSED"; fail=$((fail+1))
    fi
}
echo "--- odd-MI geometry (the CfL edge-chroma bug — CfL bottom-edge overhang) ---"
for c in $ODDMI_CASES; do d="${c%%:*}"; C oddmi "${d%%x*}" "${d##*x}" "${c##*:}"; done

echo "--- 128-SB reproducer (same source, only --sb-size differs) ---"
for sb in $SB_CASES; do C sbrepro "$sb" match; done   # 128 is the CDEF-grid heap overflow: was xfail until av1_clear_cdef was bounded

# ---- PER-SUPERBLOCK DELTAS (0.8.2): delta_q / delta_lf decode bit-exact, keyframes AND inter frames ----
# libaom emits deltas only from its delta-q modes, and --deltaq-mode=2 needs lookahead (deltaq-mode=1 rides
# on the TPL model and emitted none at all for these sources), hence --lag-in-frames=19 here, unlike the
# generated corpus. libaom always writes delta_lf_multi = 0, so multi = 1 is witnessed only by the unit
# tests. A case is only meaningful if its stream REALLY carries deltas, so each one first PROVES
# delta_q_present (and delta_lf_present for dqlf) through vector-probe — a libaom that stopped emitting
# them would otherwise turn these into ordinary inter streams passing for the wrong reason.
DELTA_FRAMES=5
deltacase() { # name = kind_WxH_sbN
    local n="$1" kind dims sbx
    IFS=_ read -r kind dims sbx <<< "$n"
    local w="${dims%%x*}" h="${dims##*x}" sb="${sbx#sb}"
    local flags="--deltaq-mode=2"
    [ "$kind" = "dqlf" ] && flags="$flags --delta-lf-mode=1"
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.ref" "${WORK:?}/$n.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v $DELTA_FRAMES \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    aomenc --codec=av1 -w "$w" -h "$h" --i420 --sb-size="$sb" --cpu-used=8 --end-usage=q --cq-level=40 \
        --aq-mode=0 --enable-restoration=0 --tune-content=default --enable-palette=0 --enable-intrabc=0 \
        --limit=$DELTA_FRAMES --lag-in-frames=19 $flags --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" 2>/dev/null
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local probe; probe=$(./build/drishti-vector-probe 2>&1)
    if ! echo "$probe" | grep -q 'delta_q_present=1'; then
        echo "  $n: SETUP FAILED (the stream carries no delta_q — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    if [ "$kind" = "dqlf" ] && ! echo "$probe" | grep -q 'delta_lf_present=1'; then
        echo "  $n: SETUP FAILED (the stream carries no delta_lf — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    run_drishti "$WORK/$n.ivf" "$WORK/$n.log" || { echo "  $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    aomdec --rawvideo -o "$WORK/$n.ref" "$WORK/$n.ivf" 2>/dev/null
    local fs=$(( (w * h) + (2 * ((w + 1) / 2) * ((h + 1) / 2)) ))
    local refsz; refsz=$(stat -c %s "$WORK/$n.ref" 2>/dev/null || echo 0)
    if [ "$refsz" -ne $(( fs * DELTA_FRAMES )) ]; then
        echo "  $n: SETUP FAILED (reference holds $refsz bytes, not $DELTA_FRAMES frames of $fs)"
        fail=$((fail+1)); return
    fi
    local line="  $n:" k=1
    while [ "$k" -le "$DELTA_FRAMES" ]; do
        local a b
        a=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
        b=$(dd if="$WORK/$n.ref" bs="$fs" skip=$((k-1)) count=1 status=none | md5sum | cut -d' ' -f1)
        if [ -n "$a" ] && [ "$a" = "$b" ]; then line="$line f$k=OK"; pass=$((pass+1))
        else line="$line f$k=REGRESSED"; fail=$((fail+1)); fi
        k=$((k+1))
    done
    echo "$line"
}
echo "--- per-superblock deltas (delta_q / delta_lf; every frame hard) ---"
for c in $DELTA_CASES; do C deltacase "$c"; done

# ---- MIXED LOSSLESS SEGMENTS (0.8.2): Lossless = LosslessArray[ segment_id ] per block ----
# libaom's variance AQ at cq-level 0 writes base_q_idx 0 with per-segment ALT_Q, so its keyframe has SOME
# segments lossless and the rest lossy (LosslessArray 7 / 15). drishti used to reject that config outright,
# and would otherwise have decoded every block lossless (the old base_q == 0 shortcut). Each case first
# PROVES its keyframe really is mixed (segmentation on, 0 < mask < 255) through vector-probe. And because
# libaom 3.15.3's encoder writes streams at neighbouring settings (--aq-mode=2) that dav1d AND libaom 3.14
# both reject while its own aomdec accepts, a reference dav1d disagrees with is refused as unjudgeable
# (when dav1d is installed): aomdec alone vouching for a stream is not enough here.
LL_FRAMES=3
llcase() { # name = ll_WxH_sbN
    local n="$1" dims sbx
    IFS=_ read -r _ dims sbx <<< "$n"
    local w="${dims%%x*}" h="${dims##*x}" sb="${sbx#sb}"
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.ref" "${WORK:?}/$n.yuv" "${WORK:?}/$n.dav1d.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v $LL_FRAMES \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    aomenc --codec=av1 -w "$w" -h "$h" --i420 --sb-size="$sb" --cpu-used=8 --end-usage=q --cq-level=0 \
        --aq-mode=1 --deltaq-mode=0 --enable-restoration=0 --tune-content=default --enable-palette=0 \
        --enable-intrabc=0 --limit=$LL_FRAMES --lag-in-frames=0 --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" 2>/dev/null
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local probe; probe=$(./build/drishti-vector-probe 2>&1)
    local kmask; kmask=$(echo "$probe" | grep -m1 'lossless_mask=' | tr -dc '0-9')
    if ! echo "$probe" | grep -m1 'segmentation_enabled=' | grep -q '=1' || [ -z "$kmask" ] \
       || [ "$kmask" -le 0 ] || [ "$kmask" -ge 255 ]; then
        echo "  $n: SETUP FAILED (the keyframe is not mixed lossless, mask=${kmask:-none} — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    run_drishti "$WORK/$n.ivf" "$WORK/$n.log" || { echo "  $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    aomdec --rawvideo -o "$WORK/$n.ref" "$WORK/$n.ivf" 2>/dev/null
    if dav1d_here "$n"; then
        dav1d -q -i "$WORK/$n.ivf" -o "$WORK/$n.dav1d.yuv" >/dev/null 2>&1
        if ! cmp -s "$WORK/$n.ref" "$WORK/$n.dav1d.yuv"; then
            echo "  $n: SETUP FAILED (dav1d disagrees with aomdec — the reference cannot be trusted)"
            fail=$((fail+1)); return
        fi
    fi
    local fs=$(( (w * h) + (2 * ((w + 1) / 2) * ((h + 1) / 2)) ))
    local refsz; refsz=$(stat -c %s "$WORK/$n.ref" 2>/dev/null || echo 0)
    if [ "$refsz" -ne $(( fs * LL_FRAMES )) ]; then
        echo "  $n: SETUP FAILED (reference holds $refsz bytes, not $LL_FRAMES frames of $fs)"
        fail=$((fail+1)); return
    fi
    local line="  $n (mask $kmask):" k=1
    while [ "$k" -le "$LL_FRAMES" ]; do
        local a b
        a=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
        b=$(dd if="$WORK/$n.ref" bs="$fs" skip=$((k-1)) count=1 status=none | md5sum | cut -d' ' -f1)
        if [ -n "$a" ] && [ "$a" = "$b" ]; then line="$line f$k=OK"; pass=$((pass+1))
        else line="$line f$k=REGRESSED"; fail=$((fail+1)); fi
        k=$((k+1))
    done
    echo "$line"
}
echo "--- mixed lossless segments (LosslessArray[ segment_id ]; every frame hard) ---"
for c in $LL_CASES; do C llcase "$c"; done

# ---- SEGMENTATION ON INTER FRAMES (0.8.2) — libaom variance AQ (1/2) and cyclic refresh (3) ----
# The generated corpus encodes --aq-mode=0, so until 0.8.2 no external stream had ever exercised
# segmentation on an inter frame. The first one (seg_aq1_cq1_f3) diverged on frame 3 — not in
# segmentation at all, but in the tx_depth context of an INTRA block inside an inter frame, which used
# the keyframe form and ignored an inter neighbour (av1_tx_depth_ctx_inter). Frames 4+ of the variance-AQ
# runs COPY the map from a reference (update_map 0) and inherit its feature data (update_data 0), and the
# realtime cyclic-refresh runs code seg_id_predicted (temporal_update 1); all three rejected until the
# temporal-segmentation bite (load_previous + PrevSegmentIds + 7.20 SavedSegmentIds). Each case proves its
# stream carries the property it exists for, and refuses a reference dav1d disagrees with.
seg_judge() { # n w h fr — decode, reference, dav1d guard, per-frame compare (every frame hard)
    local n="$1" w="$2" h="$3" fr="$4"
    run_drishti "$WORK/$n.ivf" "$WORK/$n.log" || { echo "  $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    aomdec --rawvideo -o "$WORK/$n.ref" "$WORK/$n.ivf" 2>/dev/null
    if dav1d_here "$n"; then
        dav1d -q -i "$WORK/$n.ivf" -o "$WORK/$n.dav1d.yuv" >/dev/null 2>&1
        if ! cmp -s "$WORK/$n.ref" "$WORK/$n.dav1d.yuv"; then
            echo "  $n: SETUP FAILED (dav1d disagrees with aomdec — the reference cannot be trusted)"
            fail=$((fail+1)); return
        fi
    fi
    local fs=$(( (w * h) + (2 * ((w + 1) / 2) * ((h + 1) / 2)) ))
    local refsz; refsz=$(stat -c %s "$WORK/$n.ref" 2>/dev/null || echo 0)
    if [ "$refsz" -ne $(( fs * fr )) ]; then
        echo "  $n: SETUP FAILED (reference holds $refsz bytes, not $fr frames of $fs)"; fail=$((fail+1)); return
    fi
    local line="  $n:" k=1
    while [ "$k" -le "$fr" ]; do
        local a b
        a=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
        b=$(dd if="$WORK/$n.ref" bs="$fs" skip=$((k-1)) count=1 status=none | md5sum | cut -d' ' -f1)
        if [ -n "$a" ] && [ "$a" = "$b" ]; then line="$line f$k=OK"; pass=$((pass+1))
        else line="$line f$k=REGRESSED"; fail=$((fail+1)); fi
        k=$((k+1))
    done
    echo "$line"
}
# the per-frame segmentation flags the probe prints, reduced to: does SOME inter frame (frame_type != 0) with
# segmentation_enabled = 1 match `want` — "seg" (any), "copy" (update_map 0 AND update_data 0), "temporal"
# (temporal_update 1) or "inherit" (update_data 0 with a NON-EMPTY inherited feature set: the probe tracks the
# ref state, so segmentation_active_mask is what load_previous brought in)? The probe prints the flags in that
# order after each frame_type line.
seg_property() { # want
    ./build/drishti-vector-probe 2>&1 | awk -v want="$1" '
        /frame_type=/ { inter = ($0 !~ /frame_type=0/); en = 0; um0 = 0; ud0 = 0 }
        /segmentation_enabled=1/ { en = 1; if (inter && want == "seg") f = 1 }
        /segmentation_update_map=0/ { um0 = 1 }
        /segmentation_temporal_update=1/ { if (inter && en && want == "temporal") f = 1 }
        /segmentation_update_data=0/ { ud0 = 1; if (inter && en && um0 && want == "copy") f = 1 }
        /segmentation_active_mask=/ { if (inter && en && ud0 && $0 !~ /=0$/ && want == "inherit") f = 1 }
        END { exit !f }'
}
segicase() { # name = seg_aqA_cqQ_fF
    local n="$1" aqx cqx frx
    IFS=_ read -r _ aqx cqx frx <<< "$n"
    local aq="${aqx#aq}" cq="${cqx#cq}" fr="${frx#f}" w=352 h=288
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.ref" "${WORK:?}/$n.yuv" "${WORK:?}/$n.dav1d.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    aomenc --codec=av1 -w $w -h $h --i420 --sb-size=64 --cpu-used=8 --end-usage=q --cq-level="$cq" \
        --aq-mode="$aq" --deltaq-mode=0 --enable-restoration=0 --tune-content=default --enable-palette=0 \
        --enable-intrabc=0 --limit="$fr" --lag-in-frames=0 --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" 2>/dev/null
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    if ! seg_property seg; then
        echo "  $n: SETUP FAILED (no inter frame carries segmentation — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    if ! seg_property copy; then
        echo "  $n: SETUP FAILED (no inter frame copies the map + feature data — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    seg_judge "$n" "$w" "$h" "$fr"
}
tsegcase() { # name = tseg_WxH_bKBPS_cCPU (9 frames)
    local n="$1" geo bx cx
    IFS=_ read -r _ geo bx cx <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" br="${bx#b}" cpu="${cx#c}" fr=9
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.ref" "${WORK:?}/$n.yuv" "${WORK:?}/$n.dav1d.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    aomenc --codec=av1 -w $w -h $h --i420 --sb-size=64 --rt --cpu-used="$cpu" --aq-mode=3 --end-usage=cbr \
        --target-bitrate="$br" --deltaq-mode=0 --enable-restoration=0 --tune-content=default --enable-palette=0 \
        --enable-intrabc=0 --limit="$fr" --lag-in-frames=0 --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" 2>/dev/null
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    if ! seg_property temporal; then
        echo "  $n: SETUP FAILED (no inter frame codes temporal_update = 1 — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    seg_judge "$n" "$w" "$h" "$fr"
}
rav1ecase() { # name = rav1e_WxH_sSPEED_qQUANT (9 frames)
    local n="$1" geo sx qx
    IFS=_ read -r _ geo sx qx <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" sp="${sx#s}" qu="${qx#q}" fr=9
    if ! command -v rav1e >/dev/null 2>&1; then skip_case "$n" "rav1e not on PATH"; return; fi
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.ref" "${WORK:?}/$n.y4m" "${WORK:?}/$n.dav1d.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v "$fr" \
        -pix_fmt yuv420p "$WORK/$n.y4m" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    rav1e "$WORK/$n.y4m" -o "$WORK/$n.ivf" --speed "$sp" --quantizer "$qu" -l "$fr" >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (rav1e produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    if ! seg_property inherit; then
        echo "  $n: SETUP FAILED (no inter frame inherits a non-empty feature set — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    seg_judge "$n" "$w" "$h" "$fr"
}
svtcase() { # name = svt_WxH_pPRESET_crfCRF (9 frames, --aq-mode 1)
    local n="$1" geo px cx
    IFS=_ read -r _ geo px cx <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" pr="${px#p}" crf="${cx#crf}" fr=9
    if ! command -v SvtAv1EncApp >/dev/null 2>&1; then skip_case "$n" "SvtAv1EncApp not on PATH"; return; fi
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.ref" "${WORK:?}/$n.yuv" "${WORK:?}/$n.dav1d.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    SvtAv1EncApp -i "$WORK/$n.yuv" -w "$w" -h "$h" --fps-num 30 --fps-denom 1 -n "$fr" --preset "$pr" \
        --aq-mode 1 --crf "$crf" --keyint 60 -b "$WORK/$n.ivf" >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (SVT-AV1 produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    if ! seg_property seg; then
        echo "  $n: SETUP FAILED (no inter frame carries segmentation — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    seg_judge "$n" "$w" "$h" "$fr"
}
# The probe's per-frame fields reduced to one GOP property — does the stream show what the case exists for?
#   reorder  : >= 8 hidden coded frames, >= 8 show_existing_frame, and the inter frames' refresh_frame_flags
#              together cover all eight slots
#   keys     : >= 4 coded KEY frames          sframe : >= 2 SWITCH frames (frame_type 3)
#   errres   : EVERY coded inter frame has error_resilient_mode = 1 (and there are >= 20)
#   realtime : no hidden frame, >= 40 inter frames, refreshes spread over >= 3 slots
#   noorder  : the sequence header has enable_order_hint = 0
#   nomfmv   : the sequence header has enable_ref_frame_mvs = 0
#   jnt      : the slowest preset's tools: enable_jnt_comp = 1 and >= 4 frames with reference_select (compound)
# Prints the measured counts either way, so a failed guard says what the stream did have.
gop_property() { # want
    ./build/drishti-vector-probe 2>&1 | awk -v want="$1" '
        function judge() {
            if (!seen) return
            if (se) { nse++ }
            else {
                if (ft == 0) nkey++
                if (ft == 3) nsf++
                if (ft != 0) { ninter++; if (er) ner++; ref_or = or(ref_or, rf); if (rs) nrs++ }
                if (!sf) nhid++
            }
        }
        /^ *enable_order_hint=/ { split($0, a, "="); ordh = a[2] + 0 }
        /^ *enable_ref_frame_mvs=/ { split($0, a, "="); mfmv = a[2] + 0 }
        /^ *enable_jnt_comp=/ { split($0, a, "="); jnt = a[2] + 0 }
        /^ *reference_select=/ { split($0, a, "="); rs = a[2] + 0 }
        /^ *frame_type=/ { judge(); seen = 1; split($0, a, "="); ft = a[2] + 0; se = 0; sf = 0; er = 0; rf = 0; rs = 0 }
        /^ *show_existing_frame=/ { split($0, a, "="); se = a[2] + 0 }
        /^ *show_frame=/ { split($0, a, "="); sf = a[2] + 0 }
        /^ *error_resilient_mode=/ { split($0, a, "="); er = a[2] + 0 }
        /^ *refresh_frame_flags=/ { split($0, a, "="); rf = a[2] + 0 }
        END {
            judge()
            nslot = 0; for (i = 0; i < 8; i++) if (and(ref_or, lshift(1, i))) nslot++
            ok = 0
            if (want == "reorder")  ok = (nhid >= 8 && nse >= 8 && ref_or == 255)
            if (want == "keys")     ok = (nkey >= 4)
            if (want == "sframe")   ok = (nsf >= 2)
            if (want == "errres")   ok = (ninter >= 20 && ner == ninter)
            if (want == "realtime") ok = (nhid == 0 && ninter >= 40 && nslot >= 3)
            if (want == "noorder")  ok = (ordh == 0)
            if (want == "nomfmv")   ok = (mfmv == 0)
            if (want == "jnt")      ok = (jnt == 1 && nrs >= 4)
            printf "hidden=%d show_existing=%d keys=%d switch=%d inter=%d err_res=%d slots=%d compound=%d", \
                nhid, nse, nkey, nsf, ninter, ner, nslot, nrs
            exit !ok
        }'
}
gopcase() { # name = KIND_WxH
    local n="$1" kind geo
    IFS=_ read -r kind geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=40 want="reorder" args="--cpu-used=6"
    case "$kind" in
        gopdef)    fr=90 ;;
        goplag35)  fr=90; args="--cpu-used=8 --lag-in-frames=35" ;;
        gop2pass)  fr=60; args="--cpu-used=6 --passes=2 --end-usage=vbr --target-bitrate=200" ;;
        gopkf)     fr=45; args="--cpu-used=6 --kf-max-dist=10"; want="keys" ;;
        goprt)     fr=60; args="--rt --cpu-used=9 --end-usage=cbr --target-bitrate=200"; want="realtime" ;;
        goperr)    args="--cpu-used=6 --error-resilient=1"; want="errres" ;;
        gopsf)     args="--cpu-used=6 --sframe-dist=8 --sframe-mode=1"; want="sframe" ;;
        gopnoord)  args="--cpu-used=6 --enable-order-hint=0"; want="noorder" ;;
        gopnomfmv) args="--cpu-used=6 --enable-ref-frame-mvs=0"; want="nomfmv" ;;
        gopc0)     fr=24; args="--cpu-used=0 --lag-in-frames=19"; want="jnt" ;;   # the bite-5 compound_idx desync
        *)         echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.ref" "${WORK:?}/$n.yuv" "${WORK:?}/$n.dav1d.yuv"
    # a little temporal noise keeps the content natural (no screen-content tools) and the residual busy.
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30,noise=alls=6:allf=t" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    # shellcheck disable=SC2086
    aomenc --codec=av1 -w "$w" -h "$h" --i420 --limit="$fr" $args --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" \
        >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(gop_property "$want"); then
        echo "  $n: SETUP FAILED (no '$want' GOP: $prop — the case would prove nothing)"; fail=$((fail+1)); return
    fi
    echo "  $n ($prop)"
    seg_judge "$n" "$w" "$h" "$fr"
}
# VARIABLE-SIZE judge (0.8.3): a stream whose frame size changes (reference scaling) cannot be sliced at a fixed
# frame size, so aomdec writes ONE FILE PER FRAME (its `%6` output pattern), each at its own size, and drishti's
# harness does the same. dav1d's guard compares the concatenation. The frame count comes from the reference and
# must equal the frames encoded.
# A third argument "nodav1d" drops the dav1d guard, for streams dav1d cannot decode at all (each caller says why).
vs_judge() { # n fr [nodav1d] — decode, per-frame reference, dav1d guard, per-frame compare (every frame hard)
    local n="$1" fr="$2" guard=1
    [ "${3:-}" = "nodav1d" ] && guard=0
    run_drishti "$WORK/$n.ivf" "$WORK/$n.log" || { echo "  $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    rm -f "${WORK:?}/$n.ref-"* "${WORK:?}/$n.ref" "${WORK:?}/$n.dav1d.yuv"
    aomdec --rawvideo -o "$WORK/$n.ref-%6.yuv" "$WORK/$n.ivf" 2>/dev/null
    local nref; nref=$(find "$WORK" -maxdepth 1 -name "$n.ref-*.yuv" | wc -l)
    if [ "$nref" -ne "$fr" ]; then
        echo "  $n: SETUP FAILED (aomdec wrote $nref frame(s), not $fr)"; fail=$((fail+1)); return
    fi
    if [ "$guard" = "1" ] && dav1d_here "$n"; then
        dav1d -q -i "$WORK/$n.ivf" -o "$WORK/$n.dav1d.yuv" >/dev/null 2>&1
        local k=1
        while [ "$k" -le "$fr" ]; do cat "$WORK/$n.ref-$(printf %06d "$k").yuv"; k=$((k+1)); done > "$WORK/$n.ref"
        if ! cmp -s "$WORK/$n.ref" "$WORK/$n.dav1d.yuv"; then
            echo "  $n: SETUP FAILED (dav1d disagrees with aomdec — the reference cannot be trusted)"
            fail=$((fail+1)); return
        fi
    fi
    local line="  $n:" k=1
    while [ "$k" -le "$fr" ]; do
        local a b
        a=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
        b=$(md5sum "$WORK/$n.ref-$(printf %06d "$k").yuv" 2>/dev/null | cut -d' ' -f1)
        if [ -n "$a" ] && [ "$a" = "$b" ]; then line="$line f$k=OK"; pass=$((pass+1))
        else line="$line f$k=REGRESSED"; fail=$((fail+1)); fi
        k=$((k+1))
    done
    echo "$line"
    rm -f "${WORK:?}/$n.ref-"*
}
# superres property: >= 4 coded frames with use_superres = 1 and a downscaled frame_width that is not a multiple
# of 8 (overhang columns exist); "lr" also needs one of them to use loop restoration, "resize" >= 2 distinct
# upscaled sizes (the frame size really changes). Prints the counts either way.
sr_property() { # want
    ./build/drishti-vector-probe 2>&1 | awk -v want="$1" '
        function judge() {
            if (!seen || se) return
            if (sr && (fw % 8) != 0) { nsr++; if (lr) nlr++ }
            sizes[uw "x" fh] = 1
        }
        /^ *frame_type=/ { judge(); seen = 1; se = 0; sr = 0; lr = 0 }
        /^ *show_existing_frame=/ { split($0, a, "="); se = a[2] + 0 }
        /^ *frame_width=/ { split($0, a, "="); fw = a[2] + 0 }
        /^ *frame_height=/ { split($0, a, "="); fh = a[2] + 0 }
        /^ *upscaled_width=/ { split($0, a, "="); uw = a[2] + 0 }
        /^ *use_superres=/ { split($0, a, "="); sr = a[2] + 0 }
        /^ *uses_lr=/ { split($0, a, "="); lr = a[2] + 0 }
        END {
            judge(); ns = 0; for (s in sizes) ns++
            ok = (nsr >= 4)
            if (want == "lr") ok = ok && (nlr >= 1)
            if (want == "resize") ok = ok && (ns >= 2)
            printf "superres_overhang_frames=%d with_lr=%d sizes=%d", nsr, nlr, ns
            exit !ok
        }'
}
srcase() { # name = KIND_WxH
    local n="$1" kind geo
    IFS=_ read -r kind geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=12 want="sr" args
    # fixed superres: denominator for inter frames, then for keyframes
    srfixed() { echo "--superres-mode=1 --superres-denominator=$1 --superres-kf-denominator=$2"; }
    case "$kind" in
        srfix)    args="--cpu-used=6 $(srfixed 12 10)" ;;
        srrand)   fr=16; args="--cpu-used=6 --superres-mode=2" ;;
        srsb128)  args="--cpu-used=6 --sb-size=128 $(srfixed 9 14)" ;;
        srodd)    args="--cpu-used=6 $(srfixed 13 11)" ;;
        srtiles)  args="--cpu-used=6 --tile-columns=2 $(srfixed 11 13)" ;;
        srrt)     fr=20; args="--rt --cpu-used=8 $(srfixed 12 12)" ;;
        srlr)     fr=8; want="lr"; args="--cpu-used=4 --enable-restoration=1 $(srfixed 13 13)" ;;
        srresize) fr=20; want="resize"; args="--cpu-used=6 --resize-mode=2 --superres-mode=2" ;;
        *)        echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30,noise=alls=6:allf=t" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    # shellcheck disable=SC2086
    aomenc --codec=av1 -w "$w" -h "$h" --i420 --limit="$fr" $args --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" \
        >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(sr_property "$want"); then
        echo "  $n: SETUP FAILED (no '$want' superres stream: $prop — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    echo "  $n ($prop)"
    vs_judge "$n" "$fr"
}
# chroma-format property: the sequence header must carry the format the case claims (mono: num_planes 1; 444:
# subsampling 0/0; 422: 1/0), and extra "lr" needs a frame restoring a CHROMA plane (luma for mono), "sct" a frame
# with allow_screen_content_tools (chroma palettes are only possible there).
fmt_property() { # format extra
    ./build/drishti-vector-probe 2>&1 | awk -v fmt="$1" -v extra="$2" '
        /^ *num_planes=/ { split($0, a, "="); np = a[2] + 0 }
        /^ *subsampling_x=/ { split($0, a, "="); sx = a[2] + 0 }
        /^ *subsampling_y=/ { split($0, a, "="); sy = a[2] + 0 }
        /^ *frame_type=/ { nf++ }
        /^ *allow_screen_content_tools=1/ { nsct++ }
        /^ *lr_type_y=[1-3]/ { nly++ }
        /^ *lr_type_[uv]=[1-3]/ { nlc++ }
        END {
            ok = 0
            if (fmt == "mono") ok = (np == 1)
            if (fmt == "444") ok = (np == 3 && sx == 0 && sy == 0)
            if (fmt == "422") ok = (np == 3 && sx == 1 && sy == 0)
            if (extra == "lr") ok = ok && ((fmt == "mono") ? (nly >= 1) : (nlc >= 1))
            if (extra == "sct") ok = ok && (nsct >= 1)
            printf "planes=%d subsampling=%d/%d frames=%d sct_frames=%d lr_luma=%d lr_chroma=%d", \
                np, sx, sy, nf, nsct, nly, nlc
            exit !ok
        }'
}
fmtcase() { # name = KIND_WxH
    local n="$1" kind geo
    IFS=_ read -r kind geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=20 fmt extra="" pf args src="mandelbrot"
    case "$kind" in
        fmtmono*) fmt="mono"; pf="yuv420p"; args="--i420 --monochrome" ;;
        fmt444*)  fmt="444"; pf="yuv444p"; args="--i444 --profile=1" ;;
        fmt422*)  fmt="422"; pf="yuv422p"; args="--i422 --profile=2" ;;
        *)        echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    local srfix="--superres-mode=1 --superres-denominator=13 --superres-kf-denominator=11"
    case "${kind#fmt}" in
        mono|444|422)       args="$args --cpu-used=6" ;;
        monort|444rt|422rt) fr=30; args="$args --rt --cpu-used=8" ;;
        444scr|422scr)      fr=8; extra="sct"; src="testsrc2"
                            args="$args --cpu-used=6 --tune-content=screen --enable-intrabc=0" ;;
        monosr|444sr|422sr) fr=10; extra="lr"; args="$args --cpu-used=6 $srfix" ;;
        444sb128)           fr=10; args="$args --cpu-used=4 --sb-size=128 --end-usage=q --cq-level=20" ;;
        422oddmi)           fr=12; args="$args --cpu-used=6 --sb-size=64 --lag-in-frames=19" ;;
        *)                  echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    local sfilt=",noise=alls=6:allf=t"
    [ "$src" = "testsrc2" ] && sfilt=""
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30${sfilt}" -frames:v "$fr" \
        -pix_fmt "$pf" -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    # shellcheck disable=SC2086
    aomenc --codec=av1 -w "$w" -h "$h" --limit="$fr" $args --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(fmt_property "$fmt" "$extra"); then
        echo "  $n: SETUP FAILED (not a '$fmt${extra:+ + $extra}' stream: $prop — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    echo "  $n ($prop)"
    vs_judge "$n" "$fr"
}
# dimension property: "exact WxH" = every coded frame is exactly W x H (the geometry the case names, not one the
# encoder rounded); "resize" = >= 2 distinct coded sizes. Prints the distinct sizes either way.
dim_property() { # want w h
    ./build/drishti-vector-probe 2>&1 | awk -v want="$1" -v W="$2" -v H="$3" '
        /^ *show_existing_frame=/ { split($0, a, "="); se = a[2] + 0 }
        /^ *frame_width=/ { split($0, a, "="); fw = a[2] + 0 }
        /^ *frame_height=/ {
            split($0, a, "="); fh = a[2] + 0
            if (!se) { sz[fw "x" fh] = 1; nf++; if (fw != W || fh != H) off++ }
        }
        END {
            ns = 0; list = ""; for (s in sz) { ns++; list = list " " s }
            ok = (nf > 0)
            if (want == "exact") ok = ok && (off == 0)
            if (want == "resize") ok = ok && (ns >= 2)
            printf "sizes:%s", list
            exit !ok
        }'
}
dimcase() { # name = dim_WxH_sbS (8 frames)
    local n="$1" geo sbx
    IFS=_ read -r _ geo sbx <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" sb="${sbx#sb}" fr=8 lag=19
    [ "$sb" = "128" ] && lag=0
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30,noise=alls=6:allf=t" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    aomenc --codec=av1 -w "$w" -h "$h" --i420 --limit="$fr" --cpu-used=6 --sb-size="$sb" --lag-in-frames="$lag" \
        --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(dim_property exact "$w" "$h"); then
        echo "  $n: SETUP FAILED (not every frame is ${w}x${h}: $prop — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    vs_judge "$n" "$fr"
}
rscase() { # name = KIND_WxH
    local n="$1" kind geo
    IFS=_ read -r kind geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=10 args
    rsfixed() { echo "--resize-mode=1 --resize-denominator=$1 --resize-kf-denominator=$2"; }
    case "$kind" in
        rsfix9)      args="--cpu-used=6 $(rsfixed 9 16)" ;;
        rsfix12)     args="--cpu-used=6 $(rsfixed 12 13)" ;;
        rsfix16)     args="--cpu-used=6 $(rsfixed 16 9)" ;;
        rsup2x)      args="--cpu-used=6 $(rsfixed 8 16)" ;;        # half-size keyframe, full-size inter frames
        rsdown2x)    args="--cpu-used=6 $(rsfixed 16 8)" ;;        # the 2x-larger reference limit
        rsrand128)   fr=20; args="--cpu-used=6 --sb-size=128 --resize-mode=2" ;;
        rsrandtiles) fr=12; args="--cpu-used=6 --tile-columns=1 --tile-rows=1 --resize-mode=2" ;;
        rsrandc2)    fr=20; args="--cpu-used=2 --resize-mode=2" ;;   # the edge-OBMC witness (bite 6)
        rsrandlag)   fr=40; args="--cpu-used=6 --lag-in-frames=35 --resize-mode=2" ;;
        rsrandrt)    fr=30; args="--rt --cpu-used=8 --resize-mode=2" ;;
        *)           echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30,noise=alls=6:allf=t" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    # shellcheck disable=SC2086
    aomenc --codec=av1 -w "$w" -h "$h" --i420 --limit="$fr" $args --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" \
        >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(dim_property resize "$w" "$h"); then
        echo "  $n: SETUP FAILED (the frame size never changes: $prop — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    echo "  $n ($prop)"
    vs_judge "$n" "$fr"
}
# bit-depth property: the sequence header carries bit depth `bd` and the claimed format (420 / 444 / 422 / mono),
# and `extra` is present: "lr" (a CHROMA plane restored; luma for mono), "sct" (screen-content tools), "lossless"
# (a coded-lossless frame), "resize" (>= 2 coded sizes).
bd_property() { # bd format extra
    ./build/drishti-vector-probe 2>&1 | awk -v bd="$1" -v fmt="$2" -v extra="$3" '
        /^ *bit_depth=/ { split($0, a, "="); b = a[2] + 0 }
        /^ *num_planes=/ { split($0, a, "="); np = a[2] + 0 }
        /^ *subsampling_x=/ { split($0, a, "="); sx = a[2] + 0 }
        /^ *subsampling_y=/ { split($0, a, "="); sy = a[2] + 0 }
        /^ *show_existing_frame=/ { split($0, a, "="); se = a[2] + 0 }
        /^ *frame_width=/ { split($0, a, "="); fw = a[2] + 0 }
        /^ *frame_height=/ { split($0, a, "="); if (!se) sz[fw "x" (a[2] + 0)] = 1 }
        /^ *coded_lossless=1/ { nll++ }
        /^ *allow_screen_content_tools=1/ { nsct++ }
        /^ *lr_type_y=[1-3]/ { nly++ }
        /^ *lr_type_[uv]=[1-3]/ { nlc++ }
        END {
            ns = 0; for (s in sz) ns++
            ok = (b == bd)
            if (fmt == "420") ok = ok && (np == 3 && sx == 1 && sy == 1)
            if (fmt == "444") ok = ok && (np == 3 && sx == 0 && sy == 0)
            if (fmt == "422") ok = ok && (np == 3 && sx == 1 && sy == 0)
            if (fmt == "mono") ok = ok && (np == 1)
            if (extra == "lr") ok = ok && ((fmt == "mono") ? (nly >= 1) : (nlc >= 1))
            if (extra == "sct") ok = ok && (nsct >= 1)
            if (extra == "lossless") ok = ok && (nll >= 1)
            if (extra == "resize") ok = ok && (ns >= 2)
            printf "bit_depth=%d planes=%d subsampling=%d/%d lossless_frames=%d sct_frames=%d lr_chroma=%d sizes=%d", \
                b, np, sx, sy, nll, nsct, nlc, ns
            exit !ok
        }'
}
bdcase() { # name = KIND_WxH
    local n="$1" kind geo
    IFS=_ read -r kind geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=12 bd fmt="420" extra="" enc="aomenc" src="mandelbrot" args=""
    local srfix="--superres-mode=1 --superres-denominator=13 --superres-kf-denominator=11"
    case "$kind" in
        b10*) bd=10 ;;
        b12*) bd=12; args="--profile=2" ;;
        r12*) bd=12; enc="rav1e" ;;
        *)    echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    case "$kind" in
        b10|b12)       args="$args --cpu-used=6"; fr=20 ;;
        b10444)        fmt="444"; args="--profile=1 --cpu-used=6" ;;
        b10422)        fmt="422"; args="--profile=2 --cpu-used=6" ;;
        b10mono|b12mono) fmt="mono"; args="$args --monochrome --cpu-used=6" ;;
        b10sr|b12sr)   fr=10; extra="lr"; args="$args --cpu-used=6 $srfix" ;;
        b10rs)         fr=16; extra="resize"; args="--cpu-used=2 --resize-mode=2" ;;
        b10c0|b12c0)   args="$args --cpu-used=0" ;;
        b10scr)        fr=8; extra="sct"; src="testsrc2"
                       args="--cpu-used=6 --tune-content=screen --enable-intrabc=0" ;;
        b10sb128)      fr=10; args="--cpu-used=4 --sb-size=128 --end-usage=q --cq-level=20" ;;
        b10rt)         fr=30; args="--rt --cpu-used=8" ;;
        b10ll|b12ll)   fr=4; extra="lossless"; args="$args --cpu-used=6 --lossless=1" ;;
        b10hiq)        fr=10; args="--cpu-used=4 --end-usage=q --cq-level=5" ;;
        r12444)        fmt="444"; fr=10 ;;
        r12422)        fmt="422"; fr=10 ;;
        *)             echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    local pf="yuv${fmt}p${bd}le" iflag="--i${fmt}" sfilt=",noise=alls=6:allf=t"
    [ "$fmt" = "mono" ] && { pf="yuv420p${bd}le"; iflag="--i420"; }
    [ "$src" = "testsrc2" ] && sfilt=""
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.yuv" "${WORK:?}/$n.y4m"
    if [ "$enc" = "rav1e" ]; then
        if ! command -v rav1e >/dev/null 2>&1; then skip_case "$n" "rav1e not on PATH"; return; fi
        ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30${sfilt}" -frames:v "$fr" -pix_fmt "$pf" \
            -strict -1 "$WORK/$n.y4m" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
        rav1e "$WORK/$n.y4m" -o "$WORK/$n.ivf" --speed 6 --quantizer 100 -l "$fr" >/dev/null 2>&1
    else
        ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30${sfilt}" -frames:v "$fr" -pix_fmt "$pf" \
            -f rawvideo "$WORK/$n.yuv" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
        # shellcheck disable=SC2086
        aomenc --codec=av1 -w "$w" -h "$h" $iflag --input-bit-depth="$bd" --bit-depth="$bd" --limit="$fr" $args \
            --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" >/dev/null 2>&1
    fi
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED ($enc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(bd_property "$bd" "$fmt" "$extra"); then
        echo "  $n: SETUP FAILED (not a $bd-bit $fmt${extra:+ + $extra} stream: $prop — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    echo "  $n ($prop)"
    vs_judge "$n" "$fr"
}
# odd-MI INTER frames (0.8.3). The probe must show an INTER frame whose MI extent leaves a bottom or right
# superblock-row remainder that is not a multiple of 16 luma samples (mi_rows % 4 == 2 or mi_cols % 4 == 2): that
# is where an edge block's chroma is cut to 4 rows or columns by an MI-grid-sized allocation (see oddmi-inter-*).
oddmiicase() { # name = oddmii_WxH_sbS_lagL_cC
    local n="$1" geo sbx lagx cx
    IFS=_ read -r _ geo sbx lagx cx <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" sb="${sbx#sb}" lag="${lagx#lag}" cpu="${cx#c}" fr=12
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.ref" "${WORK:?}/$n.yuv" "${WORK:?}/$n.dav1d.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30,noise=alls=6:allf=t" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    aomenc --codec=av1 -w "$w" -h "$h" --i420 --limit="$fr" --cpu-used="$cpu" --sb-size="$sb" \
        --lag-in-frames="$lag" --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    if ! ./build/drishti-vector-probe 2>&1 | awk '
        /^ *frame_type=/ { split($0, a, "="); inter = (a[2] + 0 != 0) }
        /^ *mi_cols=/ { split($0, a, "="); mc = a[2] + 0 }
        /^ *mi_rows=/ { split($0, a, "="); if (inter && ((mc % 4) == 2 || ((a[2] + 0) % 4) == 2)) f = 1 }
        END { exit !f }'; then
        echo "  $n: SETUP FAILED (no inter frame with mi_rows or mi_cols % 4 == 2 — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    seg_judge "$n" "$w" "$h" "$fr"
}
echo "--- segmentation on inter frames (libaom AQ; copied map + inherited data; every frame hard) ---"
for c in $SEGI_CASES; do C segicase "$c"; done
echo "--- temporal segmentation (libaom realtime cyclic refresh; seg_id_predicted; every frame hard) ---"
for c in $TSEG_CASES; do C tsegcase "$c"; done
# Does the probe show what a QM case exists for? want: flat (matrices signalled, none can apply), applies (some
# frame applies one), level0 (every applying frame at level 0), levels3 (applying frames at >= 3 distinct luma
# levels), mixedll (a frame that applies a matrix AND has lossless and lossy segments: 0 < LosslessArray < 255),
# uvlevel (a frame applying a matrix whose chroma level differs from luma), sct (screen-content tools on). Every
# want except flat also requires an applying frame; bd / fmt are checked as bd_property does.
qm_property() { # want bd fmt
    ./build/drishti-vector-probe 2>&1 | awk -v want="$1" -v bd="$2" -v fmt="$3" '
        /^ *bit_depth=/ { split($0, a, "="); b = a[2] + 0 }
        /^ *num_planes=/ { split($0, a, "="); np = a[2] + 0 }
        /^ *subsampling_x=/ { split($0, a, "="); sx = a[2] + 0 }
        /^ *subsampling_y=/ { split($0, a, "="); sy = a[2] + 0 }
        /^ *frame_type=/ { f++ }
        /^ *using_qmatrix=1/ { nuq++ }
        /^ *qm_y=/ { split($0, a, "="); y[f] = a[2] + 0 }
        /^ *qm_u=/ { split($0, a, "="); u[f] = a[2] + 0 }
        /^ *qm_v=/ { split($0, a, "="); v[f] = a[2] + 0 }
        /^ *qmatrix_applies=1/ { ap[f] = 1 }
        /^ *lossless_mask=/ { split($0, a, "="); m[f] = a[2] + 0 }
        /^ *allow_screen_content_tools=1/ { nsct++ }
        END {
            nap = 0; nlv = 0; nnz = 0; nmix = 0; nuv = 0
            for (k = 1; k <= f; k++) {
                if (!ap[k]) continue
                nap++
                if (!(y[k] in lv)) { lv[y[k]] = 1; nlv++ }
                if (y[k] != 0) nnz++
                if (m[k] > 0 && m[k] < 255) nmix++
                if (np > 1 && (u[k] != y[k] || v[k] != y[k])) nuv++
            }
            ok = (b == bd) && (nuq >= 1)
            if (fmt == "420") ok = ok && (np == 3 && sx == 1 && sy == 1)
            if (fmt == "444") ok = ok && (np == 3 && sx == 0 && sy == 0)
            if (fmt == "mono") ok = ok && (np == 1)
            if (want == "flat") ok = ok && (nap == 0)
            if (want != "flat") ok = ok && (nap >= 1)
            if (want == "level0") ok = ok && (nnz == 0)
            if (want == "levels3") ok = ok && (nlv >= 3)
            if (want == "mixedll") ok = ok && (nmix >= 1)
            if (want == "uvlevel") ok = ok && (nuv >= 1)
            if (want == "sct") ok = ok && (nsct >= 1)
            printf "bit_depth=%d planes=%d using_qmatrix_frames=%d applying_frames=%d luma_levels=%d mixed_lossless=%d", \
                b, np, nuq, nap, nlv, nmix
            printf " chroma_level_differs=%d sct_frames=%d", nuv, nsct
            exit !ok
        }'
}
qmcase() { # name = KIND_WxH (every frame hard)
    local n="$1" kind geo
    IFS=_ read -r kind geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=8 bd=8 fmt="420" enc="aomenc" src="mandelbrot" want="applies" args=""
    local lag0="--lag-in-frames=0 --enable-restoration=0 --enable-palette=0 --enable-intrabc=0"
    case "$kind" in
        qm15)   fr=4; want="flat"
                args="--cpu-used=8 --end-usage=q --cq-level=30 $lag0 --enable-qm=1 --qm-min=15 --qm-max=15" ;;
        qmon)   fr=4; args="--cpu-used=8 --end-usage=q --cq-level=30 $lag0 --enable-qm=1" ;;
        qm0)    want="level0"; args="--cpu-used=6 --enable-qm=1 --qm-min=0 --qm-max=0" ;;
        qmall)  fr=20; want="levels3"; args="--cpu-used=4 --sb-size=128 --enable-qm=1 --qm-min=0 --qm-max=14" ;;
        qmll)   fr=3; want="mixedll"
                args="--cpu-used=8 --end-usage=q --cq-level=0 --aq-mode=1 --deltaq-mode=0 --tune-content=default"
                args="$args $lag0 --enable-qm=1 --qm-min=0 --qm-max=4" ;;
        qmiq)   fr=6; want="uvlevel"; args="--cpu-used=6 --tune=iq" ;;
        qm444)  fmt="444"; want="uvlevel"; args="--profile=1 --cpu-used=6 --tune=iq" ;;
        qmb10)  bd=10; args="--cpu-used=6 --enable-qm=1 --qm-min=1 --qm-max=7" ;;
        qmb12)  bd=12; fr=6; args="--profile=2 --cpu-used=6 --enable-qm=1 --qm-min=0 --qm-max=9" ;;
        qmmono) fmt="mono"; args="--monochrome --cpu-used=6 --enable-qm=1 --qm-min=0 --qm-max=5" ;;
        qmscr)  src="testsrc2"; want="sct"
                args="--cpu-used=6 --tune-content=screen --enable-intrabc=0 --enable-qm=1 --qm-min=0 --qm-max=8" ;;
        qmrt)   fr=30; args="--rt --cpu-used=8 --enable-qm=1 --qm-min=0 --qm-max=10" ;;
        qmai)   fr=6; args="--allintra --cpu-used=6 --enable-qm=1" ;;
        svtqm)  fr=16; enc="svt"; want="uvlevel"
                args="--preset 8 --enable-qm 1 --qm-min 0 --qm-max 6 --chroma-qm-min 9 --chroma-qm-max 14 --keyint 32" ;;
        *)      echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    local pf="yuv${fmt}p" iflag="--i${fmt}" sfilt=",noise=alls=6:allf=t"
    [ "$fmt" = "mono" ] && { pf="yuv420p"; iflag="--i420"; }
    [ "$bd" != 8 ] && pf="${pf}${bd}le"
    [ "$src" = "testsrc2" ] && sfilt=""
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.yuv" "${WORK:?}/$n.y4m"
    if [ "$enc" = "svt" ]; then
        if ! command -v SvtAv1EncApp >/dev/null 2>&1; then skip_case "$n" "SvtAv1EncApp not on PATH"; return; fi
        ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30${sfilt}" -frames:v "$fr" -pix_fmt "$pf" \
            "$WORK/$n.y4m" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
        # shellcheck disable=SC2086
        SvtAv1EncApp -i "$WORK/$n.y4m" -b "$WORK/$n.ivf" $args >/dev/null 2>&1
    else
        ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30${sfilt}" -frames:v "$fr" -pix_fmt "$pf" \
            -f rawvideo "$WORK/$n.yuv" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
        # shellcheck disable=SC2086
        aomenc --codec=av1 -w "$w" -h "$h" $iflag --input-bit-depth="$bd" --bit-depth="$bd" --limit="$fr" $args \
            --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" >/dev/null 2>&1
    fi
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED ($enc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(qm_property "$want" "$bd" "$fmt"); then
        echo "  $n: SETUP FAILED (not a $bd-bit $fmt '$want' quantizer-matrix stream: $prop — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    echo "  $n ($prop)"
    vs_judge "$n" "$fr"
}
echo "--- quantizer matrices (7.12.3 step 1b; every frame hard) ---"
for c in $QM_CASES; do C qmcase "$c"; done
# Does the probe show what a FILM GRAIN case exists for? Per OUTPUT frame (show_frame or show_existing_frame) it reads
# the grain the output process applies (after load_grain_params). want: applies (some output frame applies grain),
# lagged (a show_existing_frame applies its saved grain), reload (a grain frame re-used a reference's parameters:
# update_grain 0), superres (a grain frame is superres-upscaled), resize (>= 2 coded sizes), clipid / clipbt (a grain
# frame clips to the restricted range, with matrix_coefficients MC_IDENTITY / not). bd / fmt as bd_property.
grain_property() { # want bd fmt
    ./build/drishti-vector-probe 2>&1 | awk -v want="$1" -v bd="$2" -v fmt="$3" '
        /^ *bit_depth=/ { split($0, a, "="); b = a[2] + 0 }
        /^ *num_planes=/ { split($0, a, "="); np = a[2] + 0 }
        /^ *subsampling_x=/ { split($0, a, "="); sx = a[2] + 0 }
        /^ *subsampling_y=/ { split($0, a, "="); sy = a[2] + 0 }
        /^ *frame_type=/ { f++ }
        /^ *show_existing_frame=/ { split($0, a, "="); se[f] = a[2] + 0 }
        /^ *show_frame=/ { split($0, a, "="); sh[f] = a[2] + 0 }
        /^ *use_superres=/ { split($0, a, "="); sr[f] = a[2] + 0 }
        /^ *frame_width=/ { split($0, a, "="); fw = a[2] + 0 }
        /^ *frame_height=/ { split($0, a, "="); if (!se[f]) sz[fw "x" (a[2] + 0)] = 1 }
        /^ *fg_apply_grain=/ { split($0, a, "="); ap[f] = a[2] + 0 }
        /^ *fg_update_grain=/ { split($0, a, "="); up[f] = a[2] + 0 }
        /^ *fg_clip_to_restricted_range=/ { split($0, a, "="); cl[f] = a[2] + 0 }
        /^ *matrix_coefficients=/ { split($0, a, "="); mc = a[2] + 0 }
        END {
            nap = 0; nse = 0; nre = 0; nsr = 0; ns = 0; ncl = 0
            for (s in sz) ns++
            for (k = 1; k <= f; k++) {
                if (!(sh[k] || se[k]) || !ap[k]) continue
                nap++
                if (se[k]) nse++
                if (!se[k] && !up[k]) nre++
                if (sr[k]) nsr++
                if (cl[k]) ncl++
            }
            ok = (b == bd) && (nap >= 1)
            if (fmt == "420") ok = ok && (np == 3 && sx == 1 && sy == 1)
            if (fmt == "444") ok = ok && (np == 3 && sx == 0 && sy == 0)
            if (fmt == "422") ok = ok && (np == 3 && sx == 1 && sy == 0)
            if (fmt == "mono") ok = ok && (np == 1)
            if (want == "lagged") ok = ok && (nse >= 1)
            if (want == "reload") ok = ok && (nre >= 1)
            if (want == "superres") ok = ok && (nsr >= 1)
            if (want == "resize") ok = ok && (ns >= 2)
            if (want == "clipid") ok = ok && (ncl >= 1) && (mc == 0)
            if (want == "clipbt") ok = ok && (ncl >= 1) && (mc != 0)
            printf "bit_depth=%d planes=%d grain_outputs=%d via_show_existing=%d reloads=%d superres=%d sizes=%d", \
                b, np, nap, nse, nre, nsr, ns
            printf " clipped=%d matrix_coefficients=%d", ncl, mc
            exit !ok
        }'
}
fgcase() { # name = KIND_WxH (every frame hard)
    local n="$1" kind geo
    IFS=_ read -r kind geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=10 bd=8 fmt="420" enc="aomenc" want="lagged" args=""
    local src="mandelbrot" sfilt=",noise=alls=6:allf=t"
    local cicp="--color-primaries=bt709 --transfer-characteristics=bt709"
    case "$kind" in
        fgt5|fgt9|fgt11) fr=6; want="reload"; args="--cpu-used=6 --lag-in-frames=0 --film-grain-test=${kind#fgt}" ;;
        fgt[0-9]*) args="--cpu-used=6 --film-grain-test=${kind#fgt}" ;;
        fgb10)  bd=10; args="--cpu-used=6 --film-grain-test=3" ;;
        fgb12)  bd=12; args="--profile=2 --cpu-used=6 --film-grain-test=7" ;;
        fg444)  fmt="444"; args="--profile=1 --cpu-used=6 --film-grain-test=5" ;;
        fg422)  fmt="422"; bd=10; args="--profile=2 --cpu-used=6 --film-grain-test=9" ;;
        fgmono) fmt="mono"; args="--monochrome --cpu-used=6 --film-grain-test=2" ;;
        fgsr)   fr=8; want="superres"
                args="--cpu-used=6 --film-grain-test=4 --superres-mode=1 --superres-denominator=13 --superres-kf-denominator=11" ;;
        fgrs)   fr=16; want="resize"; args="--cpu-used=6 --resize-mode=2 --film-grain-test=6" ;;   # 2 = random
        fgsvt)  enc="svt"; args="--preset 8 --film-grain 10 --keyint 32" ;;
        fgrav)  enc="rav1e"; args="--speed 6 --photon-noise 8" ;;
        fgid)   fr=6; fmt="444"; src="testsrc2"; sfilt=""; want="clipid"
                args="--profile=1 --cpu-used=6 --film-grain-test=1 $cicp --matrix-coefficients=identity" ;;
        fgbt)   fr=6; fmt="444"; src="testsrc2"; sfilt=""; want="clipbt"
                args="--profile=1 --cpu-used=6 --film-grain-test=1 $cicp --matrix-coefficients=bt709" ;;
        *)      echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    local pf="yuv${fmt}p" iflag="--i${fmt}"
    [ "$fmt" = "mono" ] && { pf="yuv420p"; iflag="--i420"; }
    [ "$bd" != 8 ] && pf="${pf}${bd}le"
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.yuv" "${WORK:?}/$n.y4m"
    if [ "$enc" = "svt" ] || [ "$enc" = "rav1e" ]; then
        local tool="SvtAv1EncApp"; [ "$enc" = "rav1e" ] && tool="rav1e"
        if ! command -v "$tool" >/dev/null 2>&1; then skip_case "$n" "$tool not on PATH"; return; fi
        ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30${sfilt}" -frames:v "$fr" \
            -pix_fmt "$pf" "$WORK/$n.y4m" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
        # shellcheck disable=SC2086
        if [ "$enc" = "svt" ]; then SvtAv1EncApp -i "$WORK/$n.y4m" -b "$WORK/$n.ivf" $args >/dev/null 2>&1
        else rav1e "$WORK/$n.y4m" -o "$WORK/$n.ivf" -l "$fr" $args >/dev/null 2>&1; fi
    else
        ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30${sfilt}" -frames:v "$fr" \
            -pix_fmt "$pf" -f rawvideo "$WORK/$n.yuv" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
        # shellcheck disable=SC2086
        aomenc --codec=av1 -w "$w" -h "$h" $iflag --input-bit-depth="$bd" --bit-depth="$bd" --limit="$fr" $args \
            --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" >/dev/null 2>&1
    fi
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED ($enc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(grain_property "$want" "$bd" "$fmt"); then
        echo "  $n: SETUP FAILED (not a $bd-bit $fmt '$want' film-grain stream: $prop — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    echo "  $n ($prop)"
    vs_judge "$n" "$fr"
}
echo "--- film grain (7.18.3, the output process; every frame hard) ---"
for c in $FG_CASES; do C fgcase "$c"; done
# Does the probe show what an INTRA BLOCK COPY case exists for? want: base (some frame allows intrabc), lossless (an
# allow_intrabc frame is coded lossless), aq (... has segmentation on), tiles (... has >= 2 tiles), sb128 (128x128
# superblocks), gop (>= 2 allow_intrabc frames AND >= 1 inter frame). bd / fmt as bd_property.
ibc_property() { # want bd fmt
    ./build/drishti-vector-probe 2>&1 | awk -v want="$1" -v bd="$2" -v fmt="$3" '
        /^ *bit_depth=/ { split($0, a, "="); b = a[2] + 0 }
        /^ *num_planes=/ { split($0, a, "="); np = a[2] + 0 }
        /^ *subsampling_x=/ { split($0, a, "="); sx = a[2] + 0 }
        /^ *subsampling_y=/ { split($0, a, "="); sy = a[2] + 0 }
        /^ *use_128x128_superblock=/ { split($0, a, "="); s128 = a[2] + 0 }
        /^ *frame_type=/ { f++; split($0, a, "="); ft[f] = a[2] + 0 }
        /^ *coded_lossless=/ { split($0, a, "="); ll[f] = a[2] + 0 }
        /^ *tile_cols=/ { split($0, a, "="); tc[f] = a[2] + 0 }
        /^ *tile_rows=/ { split($0, a, "="); tr[f] = a[2] + 0 }
        /^ *allow_intrabc=/ { split($0, a, "="); ib[f] = a[2] + 0 }
        /^ *segmentation_enabled=/ { split($0, a, "="); sg[f] = a[2] + 0 }
        END {
            nib = 0; nll = 0; nsg = 0; nti = 0; ninter = 0
            for (k = 1; k <= f; k++) {
                if (ft[k] == 1) ninter++
                if (!ib[k]) continue
                nib++
                if (ll[k]) nll++
                if (sg[k]) nsg++
                if (tc[k] * tr[k] >= 2) nti++
            }
            ok = (b == bd) && (nib >= 1)
            if (fmt == "420") ok = ok && (np == 3 && sx == 1 && sy == 1)
            if (fmt == "444") ok = ok && (np == 3 && sx == 0 && sy == 0)
            if (fmt == "422") ok = ok && (np == 3 && sx == 1 && sy == 0)
            if (fmt == "mono") ok = ok && (np == 1)
            if (want == "lossless") ok = ok && (nll >= 1)
            if (want == "aq") ok = ok && (nsg >= 1)
            if (want == "tiles") ok = ok && (nti >= 1)
            if (want == "sb128") ok = ok && (s128 == 1)
            if (want == "gop") ok = ok && (nib >= 2) && (ninter >= 1)
            printf "bit_depth=%d planes=%d intrabc_frames=%d lossless=%d segmented=%d tiled=%d sb128=%d inter_frames=%d", \
                b, np, nib, nll, nsg, nti, s128, ninter
            exit !ok
        }'
}
ibccase() { # name = KIND_WxH (every frame hard)
    local n="$1" kind geo
    IFS=_ read -r kind geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=2 bd=8 fmt="420" want="base" args="" kf="--kf-max-dist=0"
    case "$kind" in
        ibc)     args="--cpu-used=2" ;;
        ibc0)    args="--cpu-used=0" ;;
        ibcodd)  args="--cpu-used=1" ;;
        ibc444)  fmt="444"; args="--profile=1 --cpu-used=1" ;;
        ibc422)  fmt="422"; bd=10; args="--profile=2 --cpu-used=1" ;;
        ibcb10)  bd=10; args="--cpu-used=1" ;;
        ibcb12)  bd=12; args="--profile=2 --cpu-used=1" ;;
        ibcmono) fmt="mono"; args="--monochrome --cpu-used=1" ;;
        ibcll)   want="lossless"; args="--cpu-used=1 --lossless=1" ;;
        ibc128)  want="sb128"; args="--cpu-used=1 --sb-size=128" ;;
        ibctile) want="tiles"; args="--cpu-used=2 --tile-columns=1 --tile-rows=1" ;;
        ibcaq)   want="aq"; args="--cpu-used=1 --aq-mode=1" ;;
        ibcgop)  fr=10; want="gop"; kf="--kf-max-dist=4"; args="--cpu-used=2" ;;
        *)       echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    local pf="yuv${fmt}p" iflag="--i${fmt}"
    [ "$fmt" = "mono" ] && { pf="yuv420p"; iflag="--i420"; }
    [ "$bd" != 8 ] && pf="${pf}${bd}le"
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "testsrc2=size=${w}x${h}:rate=30" -frames:v "$fr" -pix_fmt "$pf" \
        -f rawvideo "$WORK/$n.yuv" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    # shellcheck disable=SC2086
    aomenc --codec=av1 -w "$w" -h "$h" $iflag --input-bit-depth="$bd" --bit-depth="$bd" --limit="$fr" $args $kf \
        --tune-content=screen --enable-intrabc=1 --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(ibc_property "$want" "$bd" "$fmt"); then
        echo "  $n: SETUP FAILED (not a $bd-bit $fmt '$want' intrabc stream: $prop — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    # aomdec writes one frame per shown frame; an odd-size encode may code fewer frames than requested
    local nref; nref=$(aomdec --rawvideo -o /dev/null --summary "$WORK/$n.ivf" 2>&1 | grep -oE '[0-9]+ showed' \
        | grep -oE '[0-9]+' | head -1 || true)
    echo "  $n ($prop)"
    vs_judge "$n" "${nref:-$fr}"
}
echo "--- intra block copy (5.11.7 use_intrabc, 7.11.3 from the current frame; every frame hard) ---"
for c in $IBC_CASES; do C ibccase "$c"; done
LST_TOOLS="ref/aom-build/examples"
lstcase() { # name = lst_WxH_LFWxLFH_bsB ; seed = position in LST_CASES
    local n="$1" seed="$2" geo lfx bsx
    IFS=_ read -r _ geo lfx bsx <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" lfw="${lfx%x*}" lfh="${lfx#*x}" bs="${bsx#bs}" nl=4
    [ "$bs" = "$bsx" ] && bs="$bsx"
    local t
    for t in lightfield_encoder lightfield_bitstream_parsing lightfield_tile_list_decoder; do
        if [ ! -x "$LST_TOOLS/$t" ]; then skip_case "$n" "$LST_TOOLS/$t not built"; return; fi
    done
    local d="$WORK/$n.d" tools; tools="$(pwd)/$LST_TOOLS"
    rm -rf "${d:?}"; mkdir -p "$d"
    local nv=$((lfw * lfh)) nanch=$(( ((lfw + bs - 1) / bs) * ((lfh + bs - 1) / bs) ))
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=25:start_scale=3:end_scale=0.3" \
        -frames:v "$nv" -pix_fmt yuv420p -f rawvideo "$d/lf.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    (cd "$d" && "$tools/lightfield_encoder" "$w" "$h" lf.yuv lf.ivf "$lfw" "$lfh" "$bs" >/dev/null 2>&1) || {
        echo "  $n: SETUP FAILED (lightfield_encoder)"; fail=$((fail+1)); return; }
    # four tile lists of 1..64 entries (the 512x512 output holds 8 x 8 tiles of 64): image, anchor, column, row
    awk -v nl="$nl" -v seed="$seed" -v nv="$nv" -v na="$nanch" -v tc=$((w / 64)) -v tr=$((h / 64)) '
        function r(m) { x = (x * 75 + 74) % 65537; return x % m }
        BEGIN { x = seed * 7919 + 1
                for (L = 0; L < nl; L++) { print "Frame " L; k = 1 + r(64)
                    for (i = 0; i < k; i++) print r(nv), r(na), r(tc), r(tr) } }' > "$d/tiles.txt"
    (cd "$d" && "$tools/lightfield_bitstream_parsing" lf.ivf tl.ivf "$nanch" tiles.txt >/dev/null 2>&1) || {
        echo "  $n: SETUP FAILED (lightfield_bitstream_parsing)"; fail=$((fail+1)); return; }
    (cd "$d" && "$tools/lightfield_tile_list_decoder" tl.ivf ref1d.yuv "$nanch" "$nl" 0 >/dev/null 2>&1) || {
        echo "  $n: SETUP FAILED (lightfield_tile_list_decoder)"; fail=$((fail+1)); return; }
    printf '%d\n' "$nanch" > "$d/tl.lst"
    run_drishti_lst "$d/tl.ivf" "$d/tl.lst" "$d/drishti.log" || {
        echo "  $n: SETUP FAILED (copy/crash)"; fail=$((fail+1)); return; }
    local line="  $n ($nanch anchors, $nl tile lists):" k=1 a b
    while [ "$k" -le "$nanch" ]; do
        a=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
        b=$(md5sum "$d/ref_$((k - 1)).yuv" 2>/dev/null | cut -d' ' -f1)
        if [ -n "$a" ] && [ "$a" = "$b" ]; then line="$line a$k=OK"; pass=$((pass+1))
        else line="$line a$k=REGRESSED"; fail=$((fail+1)); fi
        k=$((k+1))
    done
    local off=0 L=1 cnt
    for cnt in $(awk '/^Frame/ { if (n) print n; n = 0; next } { n++ } END { if (n) print n }' "$d/tiles.txt"); do
        k=$((nanch + 1 + L))
        a=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
        b=$(dd if="$d/ref1d.yuv" bs=6144 skip="$off" count="$cnt" status=none | md5sum | cut -d' ' -f1)
        if [ -n "$a" ] && [ "$a" = "$b" ]; then line="$line l$L=OK($cnt)"; pass=$((pass+1))
        else line="$line l$L=REGRESSED($cnt)"; fail=$((fail+1)); fi
        off=$((off + cnt)); L=$((L + 1))
    done
    echo "$line"
}
echo "--- large scale tile (7.3: anchors, the camera header, tile list OBUs; every anchor and list hard) ---"
lst_seed=1
for c in $LST_CASES; do C lstcase "$c" "$lst_seed"; lst_seed=$((lst_seed + 1)); done
SVC_ENC="ref/aom-build/examples/svc_encoder_rtc"
# drishti at operating point op vs aomdec --oppoint (one file per output frame, named by the unit it came from), dav1d
# --oppoint --alllayers all agreeing with aomdec. Appends "opN:" and one oK=OK per frame to svc_line.
svc_judge() { # ivf op all tag
    local ivf="$1" op="$2" all="$3" tag="$4" r k u a b
    if ! run_drishti_op "$ivf" "$op" "$WORK/$tag.log"; then
        svc_line="$svc_line op$op=SETUP-FAILED(copy/crash)"; fail=$((fail+1)); return
    fi
    rm -f "${WORK:?}/$tag.ref-"*.yuv "${WORK:?}/$tag.ref" "${WORK:?}/$tag.dav1d.yuv"
    aomdec --rawvideo --oppoint="$op" -o "$WORK/$tag.ref-%6.yuv" "$ivf" 2>/dev/null
    local refs=() ; mapfile -t refs < <(find "$WORK" -maxdepth 1 -name "$tag.ref-*.yuv" | sort)
    if [ "${#refs[@]}" -lt 1 ]; then
        svc_line="$svc_line op$op=SETUP-FAILED(no aomdec output)"; fail=$((fail+1)); return
    fi
    cat "${refs[@]}" > "$WORK/$tag.ref"
    if dav1d_here "$tag"; then
        dav1d -q --oppoint "$op" --alllayers "$all" -i "$ivf" -o "$WORK/$tag.dav1d.yuv" >/dev/null 2>&1
        if ! cmp -s "$WORK/$tag.ref" "$WORK/$tag.dav1d.yuv"; then
            svc_line="$svc_line op$op=SETUP-FAILED(dav1d disagrees with aomdec)"; fail=$((fail+1)); return
        fi
    fi
    svc_line="$svc_line op$op:"
    local nu; nu=$(grep -c '^frame [0-9]' "$WORK/$tag.log")
    declare -A want=()
    for r in "${refs[@]}"; do u="${r##*.ref-}"; u=$((10#${u%.yuv})); want[$u]="$r"; done
    k=1
    while [ "$k" -le "$nu" ]; do
        a=$(md5sum "build/conformance-out-$k.yuv" 2>/dev/null | cut -d' ' -f1)
        if [ -z "${want[$k]:-}" ]; then
            if [ -n "$a" ]; then svc_line="$svc_line u$k=REGRESSED(output)"; fail=$((fail+1)); fi
        else
            b=$(md5sum "${want[$k]}" | cut -d' ' -f1)
            if [ -n "$a" ] && [ "$a" = "$b" ]; then svc_line="$svc_line u$k=OK"; pass=$((pass+1))
            else svc_line="$svc_line u$k=REGRESSED"; fail=$((fail+1)); fi
        fi
        k=$((k+1))
    done
    for u in "${!want[@]}"; do
        if [ "$u" -gt "$nu" ]; then svc_line="$svc_line u$u=REGRESSED(missing)"; fail=$((fail+1)); fi
    done
    rm -f "${WORK:?}/$tag.ref-"*.yuv
}
# the operating_point_idc list, and "ok" when every frame OBU of the stream carries an extension header (want_ext
# 1), its layers are exactly sl spatial x tl temporal (0 = do not check), and every operating point but the first
# leaves a present layer out; else the reason
svc_property() { # want_ext sl tl
    ./build/drishti-vector-probe 2>&1 | awk -v want_ext="$1" -v sl="$2" -v tl="$3" '
        /operating_point_idc=/ { split($0, a, "="); n = split(a[2], idc, ","); list = a[2] }
        / OBU type=(3|4|6) / {
            split($0, f, " "); for (i in f) { split(f[i], kv, "="); v[kv[1]] = kv[2] + 0 }
            if (v["ext"] == 1) {
                L[v["tid"] "," v["sid"]] = 1
                if (v["tid"] > mt) mt = v["tid"]
                if (v["sid"] > ms) ms = v["sid"]
            } else noext++
        }
        END {
            why = ""
            if (n < 2) why = why " operating_points_cnt_minus_1=" (n - 1)
            if (want_ext && noext) why = why " " noext "-frame-OBUs-without-extension"
            if (sl && (ms + 1 != sl || mt + 1 != tl)) why = why " layers=" (ms + 1) "x" (mt + 1)
            for (i = 2; i <= n; i++) {
                d = 0   # bit k of x is int(x / 2^k) % 2 (no gawk-only and() / rshift())
                for (l in L) {
                    split(l, ts, ",")
                    if (int(idc[i] / 2 ^ ts[1]) % 2 == 0 || int(idc[i] / 2 ^ (ts[2] + 8)) % 2 == 0) d = 1
                }
                if (!d) why = why " op" (i - 1) "-drops-nothing"
            }
            print "operating_point_idc=" list " " (why == "" ? "ok" : "BAD" why)
        }'
}
# the payload bytes of build/conformance-input.ivf, summed over its IVF frames (the probe's per-unit sizes)
svc_payload_bytes() {
    ./build/drishti-vector-probe 2>&1 | sed -n 's/^=== temporal unit [0-9]* (\([0-9]*\) bytes) ===$/\1/p' |
        awk '{ s += $1 } END { print s + 0 }'
}
svccase() { # name = svcLM[bD]_WxH
    local n="$1" lmx geo
    IFS=_ read -r lmx geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" lm="${lmx#svc}" bd=8 sl tl pix=yuv420p
    case "$lm" in *b*) bd="${lm#*b}"; lm="${lm%b*}" ;; esac
    case "$lm" in 1) sl=1 tl=2 ;; 2) sl=1 tl=3 ;; 5) sl=2 tl=1 ;; 6) sl=3 tl=1 ;; 7) sl=2 tl=3 ;; 8) sl=3 tl=3 ;;
        *) echo "  $n: SETUP FAILED (layering mode $lm unknown)"; fail=$((fail+1)); return ;; esac
    [ "$bd" = "10" ] && pix=yuv420p10le
    if [ ! -x "$SVC_ENC" ]; then skip_case "$n" "$SVC_ENC not built"; return; fi
    # spatial layer s takes (s + 1) shares of 800 kbps (the last absorbs the rounding), its temporal layers cumulative
    # fractions of that: svc_encoder_rtc requires the spatial layers' top temporal rates to sum to the target
    local br; br=$(awk -v sl="$sl" -v tl="$tl" 'BEGIN { used = 0; out = ""
        for (s = 0; s < sl; s++) {
            top = (s == sl - 1) ? 800 - used : int(800 * (s + 1) / (sl * (sl + 1) / 2)); used += top
            for (t = 0; t < tl; t++) out = out (out == "" ? "" : ",") ((t == tl - 1) ? top : int(top * (t + 1) / tl))
        }
        print out }')
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30:start_scale=3:end_scale=0.3" \
        -frames:v 12 -pix_fmt "$pix" -strict -1 "$WORK/$n.y4m" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    "$SVC_ENC" -k 10000 --width="$w" --height="$h" -lm "$lm" --speed=7 --target-bitrate=800 --bitrates="$br" \
        --spatial-layers="$sl" --temporal-layers="$tl" --timebase=1/30 -d "$bd" "$WORK/$n.y4m" -o "$WORK/$n.ivf" \
        >/dev/null 2>&1
    if [ ! -s "$WORK/$n.ivf" ]; then echo "  $n: SETUP FAILED (svc_encoder_rtc)"; fail=$((fail+1)); return; fi
    ffmpeg -loglevel error -y -i "$WORK/$n.ivf" -c copy -bsf:v av1_frame_merge -f ivf "$WORK/$n.tu.ivf" 2>/dev/null || {
        echo "  $n: SETUP FAILED (av1_frame_merge)"; fail=$((fail+1)); return; }
    # the merge must only regroup: as many units as temporal delimiters, and the payload bytes unchanged
    local pw pm um tdm
    cp "$WORK/$n.ivf" build/conformance-input.ivf
    pw=$(svc_payload_bytes)
    cp "$WORK/$n.tu.ivf" build/conformance-input.ivf
    local prop; prop=$(svc_property 1 "$sl" "$tl")
    pm=$(svc_payload_bytes)
    um=$(./build/drishti-vector-probe 2>&1 | grep -c '^=== temporal unit')
    tdm=$(./build/drishti-vector-probe 2>&1 | grep -c ' OBU type=2 ')
    if [ "$pw" != "$pm" ] || [ "$um" != "$tdm" ] || [ "$um" != "12" ]; then
        echo "  $n: SETUP FAILED (the merge changed the stream: payload $pw -> $pm bytes, $um units, $tdm delimiters)"
        fail=$((fail+1)); return
    fi
    case "$prop" in
        *" ok") ;;
        *) echo "  $n: SETUP FAILED (property: $prop — the case would prove nothing)"; fail=$((fail+1)); return ;;
    esac
    local nops op; nops=$(sed -n 's/^operating_point_idc=\([0-9,]*\) .*/\1/p' <<< "$prop" | tr ',' '\n' | grep -c .)
    svc_line="  $n ($prop) merged:"
    op=0; while [ "$op" -lt "$nops" ]; do svc_judge "$WORK/$n.tu.ivf" "$op" 0 "$n.tu"; op=$((op+1)); done
    svc_line="$svc_line | as-written:"
    op=0; while [ "$op" -lt "$nops" ]; do svc_judge "$WORK/$n.ivf" "$op" 1 "$n.lp"; op=$((op+1)); done
    echo "$svc_line"
}
echo "--- scalability (5.3.1 drop_obu at every operating point; merged units and layer packets; every frame hard) ---"
for c in $SVC_CASES; do C svccase "$c"; done
svc_ops_case() { # vector:last-operating-point
    local c="$1" v last prop op
    v="${c%%:*}" last="${c##*:}"
    if ! fetch_vec "$v"; then skip_case "$v-ops" "vector fetch failed"; return; fi
    cp "$VDIR/$v.ivf" build/conformance-input.ivf
    prop=$(svc_property 0 0 0)
    case "$prop" in *" ok") ;; *) echo "  $v-ops: SETUP FAILED (property: $prop)"; fail=$((fail+1)); return ;; esac
    svc_line="  $v-ops ($prop):"
    op=1; while [ "$op" -le "$last" ]; do svc_judge "$VDIR/$v.ivf" "$op" 0 "$v.ops"; op=$((op+1)); done
    echo "$svc_line"
}
for c in $SVC_PUBLISHED_OPS; do C svc_ops_case "$c"; done
# does the probe show `want` — "ctxtile" (an adapting frame saving a tile other than 0) or "fp" (an adapting frame
# with disable_frame_end_update_cdf 1) — AND a later frame inheriting CDFs (primary_ref_frame != 7)?
cdf_property() { # want
    ./build/drishti-vector-probe 2>&1 | awk -v want="$1" '
        function judge() {
            if (seen && !se) {
                if (want == "ctxtile" && dcu == 0 && dfe == 0 && cut != 0) { got = 1 }
                if (want == "fp" && dcu == 0 && dfe == 1) { got = 1 }
                if (got && pr != 7 && ft != 0 && saw_inherit_after) { inh = 1 }
                if (got) { saw_inherit_after = 1 }
            }
        }
        /^ *frame_type=/ { judge(); seen = 1; split($0, a, "="); ft = a[2] + 0; se = 0; pr = 7; dcu = 1; dfe = 1; cut = 0 }
        /^ *show_existing_frame=/ { split($0, a, "="); se = a[2] + 0 }
        /^ *primary_ref_frame=/ { split($0, a, "="); pr = a[2] + 0 }
        /^ *disable_cdf_update=/ { split($0, a, "="); dcu = a[2] + 0 }
        /^ *disable_frame_end_update_cdf=/ { split($0, a, "="); dfe = a[2] + 0 }
        /^ *context_update_tile_id=/ { split($0, a, "="); cut = a[2] + 0 }
        END { judge(); exit !(got && inh) }'
}
cdfcase() { # name = KIND_WxH
    local n="$1" kind geo
    IFS=_ read -r kind geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=9 want="ctxtile" srcf="" args=""
    case "$kind" in
        mt2c)      args="--tile-columns=1" ;;
        mt2x2)     args="--tile-columns=1 --tile-rows=1"; srcf=",noise=alls=12:allf=t" ;;
        mt2csb128) args="--tile-columns=1 --sb-size=128"; srcf=",noise=alls=12:allf=t" ;;
        mt4crt)    args="--tile-columns=2 --rt --cpu-used=9 --end-usage=cbr --target-bitrate=500"
                   srcf=",noise=alls=12:allf=t" ;;
        fp)        args="--frame-parallel=1"; want="fp" ;;
        fp2c)      args="--frame-parallel=1 --tile-columns=1"; want="fp" ;;
        *)         echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.ref" "${WORK:?}/$n.yuv" "${WORK:?}/$n.dav1d.yuv"
    # 640x360 mandelbrot trips libaom's screen-content detector (palette / intrabc, rejected by design); a
    # little temporal noise keeps it natural content.
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30${srcf}" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    # shellcheck disable=SC2086
    aomenc --codec=av1 -w $w -h $h --i420 --cpu-used=8 --end-usage=q --cq-level=30 --limit="$fr" \
        --lag-in-frames=0 --enable-restoration=0 --enable-palette=0 --enable-intrabc=0 $args \
        --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" 2>/dev/null
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    if ! cdf_property "$want"; then
        echo "  $n: SETUP FAILED (no '$want' CDF save followed by an inheriting frame — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    seg_judge "$n" "$w" "$h" "$fr"
}
echo "--- cross-frame CDF save: the context tile, and the initial context (frame-parallel); every frame hard ---"
for c in $CDF_CASES; do C cdfcase "$c"; done
palcase() { # name = KIND_WxH (6 frames)
    local n="$1" kind geo
    IFS=_ read -r kind geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=6 src="mandelbrot" args=""
    case "$kind" in
        palstock)  ;;   # NOTHING added: the encode a user gets by default
        palscreen) src="testsrc2"; args="--tune-content=screen --enable-intrabc=0" ;;
        palbars)   src="smptehdbars"; args="--tune-content=screen --enable-intrabc=0" ;;
        *)         echo "  $n: SETUP FAILED (unknown case kind)"; fail=$((fail+1)); return ;;
    esac
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.ref" "${WORK:?}/$n.yuv" "${WORK:?}/$n.dav1d.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "${src}=size=${w}x${h}:rate=30" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    # shellcheck disable=SC2086
    aomenc --codec=av1 -w $w -h $h --i420 --cpu-used=8 --end-usage=q --cq-level=30 --limit="$fr" $args \
        --ivf -o "$WORK/$n.ivf" "$WORK/$n.yuv" 2>/dev/null
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local probe; probe=$(./build/drishti-vector-probe 2>&1)
    if ! echo "$probe" | grep -q 'allow_screen_content_tools=1'; then
        echo "  $n: SETUP FAILED (no frame allows screen-content tools — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    if echo "$probe" | grep -q 'allow_intrabc=1'; then
        echo "  $n: SETUP FAILED (a frame uses intrabc — roadmap 0.8.4, not this case)"; fail=$((fail+1)); return
    fi
    seg_judge "$n" "$w" "$h" "$fr"
}
echo "--- palette (allow_screen_content_tools; the stock default encode first); every frame hard ---"
for c in $PAL_CASES; do C palcase "$c"; done
echo "--- other encoders: rav1e (inherited features) and SVT-AV1 (variance AQ); every frame hard ---"
for c in $RAV1E_CASES; do C rav1ecase "$c"; done
for c in $SVT_CASES; do C svtcase "$c"; done
# open GOP: the stream must code >= 2 INTRA_ONLY frames and show >= 1 of them through show_existing_frame.
svtopencase() { # name = svtopen_WxH (60 frames, keyint 16)
    local n="$1" geo
    IFS=_ read -r _ geo <<< "$n"
    local w="${geo%x*}" h="${geo#*x}" fr=60
    if ! command -v SvtAv1EncApp >/dev/null 2>&1; then skip_case "$n" "SvtAv1EncApp not on PATH"; return; fi
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.yuv"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=30,noise=alls=6:allf=t" -frames:v "$fr" \
        -pix_fmt yuv420p -f rawvideo "$WORK/$n.yuv" 2>/dev/null || {
        echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    SvtAv1EncApp -i "$WORK/$n.yuv" -w "$w" -h "$h" --fps-num 30 --fps-denom 1 -n "$fr" --preset 8 \
        --irefresh-type 1 --keyint 16 --crf 35 -b "$WORK/$n.ivf" >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (SVT-AV1 produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(./build/drishti-vector-probe 2>&1 | awk '
        /^ *frame_type=/ { split($0, a, "="); ft = a[2] + 0 }
        /^ *show_existing_frame=/ { split($0, a, "="); if (ft == 2) { if (a[2] + 0) nse++; else nio++ } }
        END { printf "intra_only=%d shown_existing=%d", nio, nse; exit !(nio >= 2 && nse >= 1) }'); then
        echo "  $n: SETUP FAILED (no shown intra-only frames: $prop — the case would prove nothing)"
        fail=$((fail+1)); return
    fi
    echo "  $n ($prop)"
    vs_judge "$n" "$fr"
}
for c in $SVTOPEN_CASES; do C svtopencase "$c"; done

echo "--- odd-MI inter frames (edge blocks past the MI grid; superblock-grid allocation); every frame hard ---"
for c in $ODDMII_CASES; do C oddmiicase "$c"; done

echo "--- superres (7.16 upscaling with overhang columns; tiles, 128-SB, LR, resize); every frame hard ---"
for c in $SR_CASES; do C srcase "$c"; done
# superres frames whose width the floor decides: "floored=N" counts superres frames whose FrameWidth exceeds the bare
# 5.9.8 formula, "equal=N" those whose FrameWidth equals UpscaledWidth. Prints both; fails (exit 1) unless floored
# reaches min_floored and, with want "eq", equal reaches 2 — or, without it, no frame is equal (they are scaled).
srmin_property() { # want min_floored
    ./build/drishti-vector-probe 2>&1 | awk -v want="$1" -v minf="$2" '
        /^  frame_width=/ { split($0, a, "="); fw = a[2] + 0 }
        /^  upscaled_width=/ { split($0, a, "="); uw = a[2] + 0 }
        /^  superres_denom=/ { split($0, a, "="); d = a[2] + 0
            if (d > 8) { if (fw == uw) eq++; if (fw > int((uw * 8 + int(d / 2)) / d)) fl++ } }
        END {
            printf "floored=%d equal=%d", fl, eq
            if (fl < minf) exit 1
            if (want == "eq" && eq < 2) exit 1
            if (want != "eq" && eq > 0) exit 1
        }'
}
srmincase() { # name = srmin_WxH[_dD][_b10][_eq|_rand]
    local n="$1" geo rest
    geo="${n#srmin_}"; geo="${geo%%_*}"; rest="${n#srmin_"$geo"}"
    local w="${geo%x*}" h="${geo#*x}" d=16 bd=8 want="floor" mode=1 minf=2 pix=yuv420p fr=8 t
    for t in ${rest//_/ }; do
        case "$t" in
            d[0-9]*) d="${t#d}" ;;
            b10) bd=10; pix=yuv420p10le ;;
            eq) want="eq" ;;
            rand) mode=2; minf=1 ;;
            *) echo "  $n: SETUP FAILED (unknown case token $t)"; fail=$((fail+1)); return ;;
        esac
    done
    local den=(--superres-denominator="$d" --superres-kf-denominator="$d")
    [ "$mode" = "2" ] && den=()
    rm -f "${WORK:?}/$n.ivf" "${WORK:?}/$n.y4m"
    ffmpeg -loglevel error -y -f lavfi -i "mandelbrot=size=${w}x${h}:rate=25" -frames:v "$fr" -pix_fmt "$pix" \
        -strict -1 "$WORK/$n.y4m" 2>/dev/null || { echo "  $n: SETUP FAILED (ffmpeg)"; fail=$((fail+1)); return; }
    aomenc --quiet --limit="$fr" --bit-depth="$bd" --superres-mode="$mode" "${den[@]}" --lag-in-frames=0 \
        -o "$WORK/$n.ivf" "$WORK/$n.y4m" >/dev/null 2>&1
    [ -s "$WORK/$n.ivf" ] || { echo "  $n: SETUP FAILED (aomenc produced no stream)"; fail=$((fail+1)); return; }
    rm -f build/conformance-input.ivf
    cp "$WORK/$n.ivf" build/conformance-input.ivf || { echo "  $n: SETUP FAILED (copy)"; fail=$((fail+1)); return; }
    local prop
    if ! prop=$(srmin_property "$want" "$minf"); then
        echo "  $n: SETUP FAILED (property: $prop — the case would prove nothing)"; fail=$((fail+1)); return
    fi
    echo "  $n ($prop)"
    # dav1d 1.5.4 decodes NOTHING of an _eq stream ("Cannot allocate memory", the keyframe included), although its
    # src/obu.c applies the same floor and its src/decode.c the same width test; aomdec is the only reference there.
    if [ "$want" = "eq" ]; then vs_judge "$n" "$fr" nodav1d; else vs_judge "$n" "$fr"; fi
}
echo "--- superres at small widths (5.9.8 + Annex A: FrameWidth >= Min(16, UpscaledWidth); every frame hard) ---"
for c in $SRMIN_CASES; do C srmincase "$c"; done

echo "--- chroma formats: monochrome, 4:4:4, 4:2:2 (palettes, LR, superres, 128-SB, odd MI); every frame hard ---"
for c in $FMT_CASES; do C fmtcase "$c"; done

echo "--- dimension sweep: 1x1 .. 257x31, both superblock sizes; every frame hard ---"
for c in $DIM_CASES; do C dimcase "$c"; done
echo "--- scaled references (resize): every denominator class, 2x both ways, random sizes; every frame hard ---"
for c in $RS_CASES; do C rscase "$c"; done

echo "--- high bit depth: 10-bit and 12-bit, every format and the format-sensitive tools; every frame hard ---"
for c in $BD_CASES; do C bdcase "$c"; done

echo "--- long GOPs: hidden frames, show_existing, every refresh slot, switch frames; every frame hard ---"
for c in $GOP_CASES; do C gopcase "$c"; done

echo "--- published libaom vectors: the full test_vectors.cc corpus (every frame, and no frame more) ---"
npub=$(printf '%s\n' $PUBLISHED | grep -c .)
if [ "$npub" -ne "$PUBLISHED_COUNT" ]; then
    echo "  harness: PUBLISHED lists $npub vectors, not $PUBLISHED_COUNT"; fail=$((fail+1))
fi
for v in $PUBLISHED; do C check_published "$v"; done
mkv_case() { # name
    if fetch_mkv "$1"; then check_published "$1"; else skip_case "$1" "vector fetch/remux failed"; fi
}
for v in $PUBLISHED_MKV; do C mkv_case "$v"; done

# A libaom test-data file into $VDIR/invalid, as fetch_vec does it -> 0 if available.
fetch_invalid() { fetch_once fetch_invalid_files "$VDIR/invalid" "$1" "$1"; }   # file
fetch_invalid_files() { fetch_file "$AOM_BASE/$1" "$VDIR/invalid/$1" 60; }   # file
# One invalid stream. libaom's test reads it through IVFVideoSource, which ignores EVERY IVF header field; the real
# aomdec and dav1d applications (and drishti's IVF reader) refuse most of these files at the container, on a fuzzed
# fourcc, version or header size. To fuzz the DECODER the way libaom's test does, the stream runs from a copy with
# version 0, header size 32 and fourcc AV01. Checked, per input unit:
#  - drishti-conformance exits by itself within 60 s: no crash, no hang, no runaway allocation;
#  - drishti shows exactly what aomdec --keep-going shows for that unit (libaom's test also decodes on past an
#    error): the same frame, or nothing. A refused unit and a unit that shows no frame are the same here: drishti
#    latches its first error, libaom recovers, and no unit in the corpus has libaom SHOW a frame after its error;
#  - aomdec itself agrees with libaom's published .res: a unit .res says fails must show nothing (else the reference
#    is not libaom's and the case is a setup failure).
invcase() { # name[:res-suffix]
    local n="${1%%:*}" rs="res" d="$VDIR/invalid"
    case "$1" in *:*) rs="${1##*:}" ;; esac
    if ! fetch_invalid "$n.ivf" || ! fetch_invalid "$n.ivf.$rs"; then skip_case "$n" "fetch failed"; return; fi
    local w="$WORK/$n.d" rc nu k u r a b want
    rm -rf "${w:?}"; mkdir -p "$w"
    cp "$d/$n.ivf" "$w/in.ivf"
    printf '\000\000\040\000AV01' | dd of="$w/in.ivf" bs=1 seek=4 conv=notrunc status=none
    rm -f build/conformance-input.ivf build/conformance-input.lst build/conformance-input.op build/conformance-input.loops \
      build/conformance-out-*.yuv
    cp "$w/in.ivf" build/conformance-input.ivf
    timeout $((60 * CONF_TMUL)) ./build/drishti-conformance > "$w/drishti.log" 2>&1
    rc=$?
    if [ "$rc" -gt 1 ]; then
        echo "  $n: REGRESSED (drishti-conformance exit $rc: a crash, signal or timeout)"; fail=$((fail+1)); return
    fi
    timeout $((60 * CONF_TMUL)) aomdec --rawvideo --keep-going -o "$w/ref-%6.yuv" "$w/in.ivf" > /dev/null 2>&1
    local res=(); mapfile -t res < <(tr -s ' \n' '\n' < "$d/$n.ivf.$rs" | grep .)
    nu=$(grep -c '^frame [0-9]' "$w/drishti.log")
    if [ "$nu" -ne "${#res[@]}" ]; then
        echo "  $n: REGRESSED (drishti walked $nu units; libaom's .$rs lists ${#res[@]})"; fail=$((fail+1)); return
    fi
    local line="  $n:" ref_dav1d=0
    case " $INVALID_DAV1D_REF " in *" $n "*) ref_dav1d=1 ;; esac
    if [ "$ref_dav1d" = "1" ]; then
        if ! command -v dav1d >/dev/null 2>&1; then
            skip_case "$n" "dav1d is its reference and is not on PATH"; return
        fi
        dav1d -q -i "$w/in.ivf" -o "$w/dav1d.yuv" > /dev/null 2>&1
        cat build/conformance-out-*.yuv > "$w/drishti.yuv" 2>/dev/null
        if [ -s "$w/dav1d.yuv" ] && cmp -s "$w/drishti.yuv" "$w/dav1d.yuv"; then
            echo "$line every unit = dav1d (libaom refuses this stream; see INVALID_DAV1D_REF)"; pass=$((pass+nu))
        else
            echo "$line REGRESSED (not dav1d's output)"; fail=$((fail+1))
        fi
        return
    fi
    # libaom's first failing unit: up to it, a unit libaom decodes (.res 0) must not be refused by drishti. Shown
    # frames alone cannot see that: a refused unit and a unit that decodes without showing a frame both show nothing
    # (0.8.12: a hidden key frame after a sequence change was refused, invalid-oss-fuzz-10117 unit 2, and passed)
    local ff=$((nu + 1)) j=1
    while [ "$j" -le "$nu" ]; do
        if [ "${res[$((j-1))]}" != "0" ]; then ff=$j; break; fi
        j=$((j+1))
    done
    k=1
    while [ "$k" -le "$nu" ]; do
        u=$(printf '%06d' "$k") r="${res[$((k-1))]}"
        a=-; [ -f "$w/ref-$u.yuv" ] && a=$(md5sum < "$w/ref-$u.yuv" | cut -d' ' -f1)
        b=-; [ -f "build/conformance-out-$k.yuv" ] && b=$(md5sum < "build/conformance-out-$k.yuv" | cut -d' ' -f1)
        if [ "$r" != "0" ] && [ "$r" != "-1" ] && [ "$a" != "-" ]; then
            echo "  $n: SETUP FAILED (aomdec shows a frame for unit $k, which libaom's .$rs says fails with $r)"
            fail=$((fail+1)); return
        fi
        want=ok; [ "$a" != "$b" ] && want=diff
        if [ "$k" -lt "$ff" ] && grep -qE "^frame $k DECODE-FAILED" "$w/drishti.log"; then want=diff; fi
        case " $INVALID_XFAIL_UNITS " in
            *" $n:$k "*)
                if [ "$want" = "ok" ]; then line="$line u$k=MATCHES(remove-from-INVALID_XFAIL_UNITS)"; fail=$((fail+1))
                else line="$line u$k=known-gap"; xfail=$((xfail+1)); fi ;;
            *)
                if [ "$want" = "ok" ]; then line="$line u$k=OK"; pass=$((pass+1))
                else line="$line u$k=REGRESSED"; fail=$((fail+1)); fi ;;
        esac
        k=$((k+1))
    done
    echo "$line"
}
echo "--- invalid streams: libaom's fuzz/crash corpus, decoded as its test does (no crash; per unit = libaom) ---"
for c in $INVALID_CASES; do C invcase "$c"; done

echo "--- header writers: the published vectors' and this run's generated streams' headers rewritten bit-exact ---"
# after every case before it (B): the generated group reads the streams they wrote, and the census sums every group
# (the committed reproducers' group ran in this shell first: a parallel case starts with its counts)
hdr_tail() {
    local pubivf=() genivf=() v
    for v in $PUBLISHED $PUBLISHED_MKV; do [ -f "$VDIR/$v.ivf" ] && pubivf+=("$VDIR/$v.ivf"); done
    hdr_group "published vectors" "${pubivf[@]}"
    mapfile -t genivf < <(conf_generated)
    hdr_group "generated this run" "${genivf[@]}"
    if [ -z "$CONF_ONLY" ] && [ "$hdr_streams" -eq 0 ]; then   # (this run's sections made streams: none was found)
        echo "  rewrite generated this run: REGRESSED (no stream)"; fail=$((fail+1))
    fi
    if [ "${#pubivf[@]}" -gt 0 ]; then hdr_census
    else skip_case "rewrite_census" "no published vectors (the census needs the whole corpus)"; fi
}
B hdr_tail
echo "--- header writers: streams the writers alone build, decoded by drishti = aomdec = dav1d ---"
C writer_streams

echo "--- keyframe encoder: real pictures encoded by drishti, decoded by drishti = aomdec = dav1d ---"
for c in $ENC_CASES; do C enccase "$c"; done
echo "--- keyframe encoder: decisions against fewer decisions, BD-rate at equal PSNR (0.8.7's acceptance) ---"
for c in $RD_CASES; do C rdcase "$c"; done
echo "--- 0.8.9's acceptance: drishti deciding everything against aomenc --cpu-used=8, BD-rate at equal PSNR ---"
for c in $ACC_CASES; do C rdcase "$c"; done
echo "--- inter frame encoder: drishti-encoded sequences, decoded by drishti = aomdec = dav1d, every frame ---"
for c in $INTER_CASES; do C intercase "$c"; done
echo "--- key frames: the interval, the scene cut, a decoder starting at a key frame (0.8.10 bite 6) ---"
for c in $KEY_CASES; do C keycase "$c"; done
echo "--- palettes: screen content tools, each block's palette by RD (0.8.10 bite 7) ---"
for c in $ENCPAL_CASES; do C intercase "$c"; done
echo "--- intra block copy: a key frame coded with it too, kept by RD, each block's vector (0.8.10 bite 8) ---"
for c in $ENCIBC_CASES; do C intercase "$c"; done
echo "--- eighth-sample vectors: allow_high_precision_mv below qindex 128, searched to eighth samples (bite 9) ---"
for c in $ENCHP_CASES; do C intercase "$c"; done
echo "--- the trellis: each transform block's levels optimized by RD, libaom's av1_optimize_txb (bite 10) ---"
for c in $ENCTR_CASES; do C intercase "$c"; done
echo "--- a local warp's NEWMV refined: libaom's av1_refine_warped_mv before the warp is tried (bite 11) ---"
for c in $ENCWR_CASES; do C intercase "$c"; done
echo "--- global motion: libaom's estimate (DIS flow, RANSAC) coded, every GLOBALMV block warped by it (bite 12) ---"
for c in $ENCGM_CASES; do C intercase "$c"; done
echo "--- the encoder's dimension sweep: 1x1 .. 257x31, both superblock sizes, deciding nothing and all (0.8.11) ---"
for c in $ENCDIM_CASES; do C encdimcase "$c"; done
for c in $ENCFMT_CASES; do C intercase "$c"; done

finish whole
