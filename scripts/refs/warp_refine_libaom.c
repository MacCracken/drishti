// warp_refine_libaom.c — libaom's OWN code for a local warp's NEWMV refinement, driven from stdin, for
// scripts/refs/warp_refine_ref.py --libaom (0.8.10 bite 11).
//
// Three parts, each libaom's, compiled from the source in ref/ (gitignored; see ref/README.md), not transcribed:
//   the search   av1_refine_warped_mv and its warp_search_info table, their TEXT extracted from
//                av1/encoder/mcomp.c by warp_refine_ref.py into WR_EXTRACT and compiled here, renamed. Only what it
//                calls into is replaced: compute_motion_cost and av1_find_projection read the case's table (a weight
//                where the warp model fits, else the projection fails), and av1_selectSamples keeps every sample;
//   the variance aom_variance<W>x<H>_c and aom_highbd_{10,12}_variance<W>x<H>_c from ref/aom-build/libaom.a;
//   the limits   av1_set_mv_limits and av1_set_subpel_mv_search_range, mcomp.h's static inlines;
//   the rate     mv_err_cost and mv_cost, their TEXT extracted from mcomp.c the same way, and rd.h's
//                av1_set_error_per_bit.
//
// Build (warp_refine_ref.py --libaom does this):
//   cc -O1 -I ref/aom -I ref/aom-build -DWR_EXTRACT='"build/warp_refine_extract.inc"' \
//      scripts/refs/warp_refine_libaom.c ref/aom-build/libaom.a -lm -lpthread -o build/warp_refine_libaom
//
// Protocol: one request per line, one line back.
//   s HP R0 C0 RMIN RMAX CMIN CMAX VALID[441] VAL[441]   a search from (R0, C0) (eighth samples) inside the limits,
//                    over the 21 x 21 table centred there (row-major; VALID 0 = the model does not fit): prints the end
//                    vector's row and column and the weight there
//   v W H BD S[W*H] P[W*H]   the variance of the prediction P against the source S (row-major) at bit depth BD
//   l MI_ROWS MI_COLS SB128 W H R C PR PC   the subpel limits of the W x H block at MI (R, C), predictor (PR, PC):
//                    prints row_min row_max col_min col_max
//   c BITS RDMULT    mv_err_cost (its text extracted from mcomp.c with mv_cost) of a difference whose rate is BITS, at
//                    av1_set_error_per_bit's error_per_bit for RDMULT

#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

// mcomp.c's own includes, in its order
#include "config/aom_config.h"
#include "config/aom_dsp_rtcd.h"
#include "config/av1_rtcd.h"
#include "aom_dsp/aom_dsp_common.h"
#include "aom_mem/aom_mem.h"
#include "aom_ports/mem.h"
#include "av1/common/av1_common_int.h"
#include "av1/common/common.h"
#include "av1/common/filter.h"
#include "av1/common/mvref_common.h"
#include "av1/common/reconinter.h"
#include "av1/common/warped_motion.h"
#include "av1/encoder/encoder.h"
#include "av1/encoder/encodemv.h"
#include "av1/encoder/mcomp.h"
#include "av1/encoder/rdopt.h"
#include "av1/encoder/reconinter_enc.h"

// ---- the search's table, and what the extracted loop calls into ----
static int wr_r0, wr_c0, wr_valid[441];
static unsigned int wr_val[441];

static int wr_index(const MV *mv) {
  const int dy = mv->row - wr_r0 + 10, dx = mv->col - wr_c0 + 10;
  if (dy < 0 || dy >= 21 || dx < 0 || dx >= 21) return -1;
  return dy * 21 + dx;
}
static inline unsigned int compute_motion_cost(MACROBLOCKD *xd, const AV1_COMMON *const cm,
                                               const SUBPEL_MOTION_SEARCH_PARAMS *ms_params, BLOCK_SIZE bsize,
                                               const MV *this_mv) {
  (void)xd;
  (void)cm;
  (void)ms_params;
  (void)bsize;
  const int i = wr_index(this_mv);
  return i < 0 ? 0xFFFFFFFFu : wr_val[i];
}
static int wr_select(MV *mv, int *pts, int *pts_inref, int len, BLOCK_SIZE bsize) {
  (void)mv;
  (void)pts;
  (void)pts_inref;
  (void)bsize;
  return len;
}
static int wr_find_projection(int np, const int *pts1, const int *pts2, BLOCK_SIZE bsize, int mvy, int mvx,
                              WarpedMotionParams *wm_params, int mi_row, int mi_col) {
  (void)np;
  (void)pts1;
  (void)pts2;
  (void)bsize;
  (void)wm_params;
  (void)mi_row;
  (void)mi_col;
  const MV mv = { (int16_t)mvy, (int16_t)mvx };
  const int i = wr_index(&mv);
  return (i < 0 || !wr_valid[i]) ? 1 : 0;   // 1: the projection fails
}
#define av1_selectSamples wr_select
#define av1_find_projection wr_find_projection
#define av1_refine_warped_mv wr_libaom_refine_warped_mv
#include WR_EXTRACT
#undef av1_selectSamples
#undef av1_find_projection
#undef av1_refine_warped_mv

typedef uint32_t (*wr_vf)(const uint8_t *, int, const uint8_t *, int, uint32_t *);
#define WR_VF(W, H) { W, H, aom_variance##W##x##H##_c, aom_highbd_10_variance##W##x##H##_c, \
                      aom_highbd_12_variance##W##x##H##_c }
static const struct { int w, h; wr_vf v8, v10, v12; } wr_vfs[] = {
  WR_VF(8, 8), WR_VF(8, 16), WR_VF(16, 8), WR_VF(16, 16), WR_VF(16, 32), WR_VF(32, 16), WR_VF(32, 32),
  WR_VF(32, 64), WR_VF(64, 32), WR_VF(64, 64), WR_VF(64, 128), WR_VF(128, 64), WR_VF(128, 128), WR_VF(8, 32),
  WR_VF(32, 8), WR_VF(16, 64), WR_VF(64, 16),
};

int main(void) {
  char cmd[8];
  static uint8_t s8[128 * 128], p8[128 * 128];
  static uint16_t s16[128 * 128], p16[128 * 128];
  aom_dsp_rtcd();
  av1_rtcd();
  while (scanf("%7s", cmd) == 1) {
    if (strcmp(cmd, "s") == 0) {
      int hp, r0, c0, lim[4];
      if (scanf("%d %d %d %d %d %d %d", &hp, &r0, &c0, &lim[0], &lim[1], &lim[2], &lim[3]) != 7) return 2;
      for (int i = 0; i < 441; i++)
        if (scanf("%d", &wr_valid[i]) != 1) return 2;
      for (int i = 0; i < 441; i++)
        if (scanf("%u", &wr_val[i]) != 1) return 2;
      wr_r0 = r0;
      wr_c0 = c0;
      MB_MODE_INFO mbmi;
      memset(&mbmi, 0, sizeof(mbmi));
      MB_MODE_INFO *mip = &mbmi;
      MACROBLOCKD xd;
      memset(&xd, 0, sizeof(xd));
      xd.mi = &mip;
      SUBPEL_MOTION_SEARCH_PARAMS ms;
      memset(&ms, 0, sizeof(ms));
      ms.allow_hp = hp;
      ms.mv_limits.row_min = lim[0];
      ms.mv_limits.row_max = lim[1];
      ms.mv_limits.col_min = lim[2];
      ms.mv_limits.col_max = lim[3];
      mbmi.mv[0].as_mv.row = (int16_t)r0;
      mbmi.mv[0].as_mv.col = (int16_t)c0;
      mbmi.num_proj_ref = 1;
      static int pts[SAMPLES_ARRAY_SIZE], pts_inref[SAMPLES_ARRAY_SIZE];
      const unsigned int best = wr_libaom_refine_warped_mv(&xd, NULL, &ms, BLOCK_16X16, pts, pts_inref, 1,
                                                           WARP_SEARCH_DIAMOND, 8);
      printf("%d %d %u\n", mbmi.mv[0].as_mv.row, mbmi.mv[0].as_mv.col, best);
    } else if (strcmp(cmd, "v") == 0) {
      int w, h, bd, x;
      if (scanf("%d %d %d", &w, &h, &bd) != 3) return 2;
      for (int i = 0; i < w * h; i++) {
        if (scanf("%d", &x) != 1) return 2;
        s8[i] = (uint8_t)x;
        s16[i] = (uint16_t)x;
      }
      for (int i = 0; i < w * h; i++) {
        if (scanf("%d", &x) != 1) return 2;
        p8[i] = (uint8_t)x;
        p16[i] = (uint16_t)x;
      }
      int k = 0;
      while (k < (int)(sizeof(wr_vfs) / sizeof(wr_vfs[0])) && !(wr_vfs[k].w == w && wr_vfs[k].h == h)) k++;
      if (k == (int)(sizeof(wr_vfs) / sizeof(wr_vfs[0]))) return 3;
      uint32_t sse, v;
      // compute_motion_cost's order: the prediction first, the source second
      if (bd == 8) v = wr_vfs[k].v8(p8, w, s8, w, &sse);
      else if (bd == 10) v = wr_vfs[k].v10(CONVERT_TO_BYTEPTR(p16), w, CONVERT_TO_BYTEPTR(s16), w, &sse);
      else v = wr_vfs[k].v12(CONVERT_TO_BYTEPTR(p16), w, CONVERT_TO_BYTEPTR(s16), w, &sse);
      printf("%u\n", v);
    } else if (strcmp(cmd, "l") == 0) {
      int mi_rows, mi_cols, sb128, w, h, r, c, pr, pc;
      if (scanf("%d %d %d %d %d %d %d %d %d", &mi_rows, &mi_cols, &sb128, &w, &h, &r, &c, &pr, &pc) != 9) return 2;
      CommonModeInfoParams mi;
      memset(&mi, 0, sizeof(mi));
      mi.mi_rows = mi_rows;
      mi.mi_cols = mi_cols;
      FullMvLimits full;
      av1_set_mv_limits(&mi, &full, r, c, h / 4, w / 4, (sb128 ? 128 : 64) + 32);
      const MV ref_mv = { (int16_t)pr, (int16_t)pc };
      SubpelMvLimits sub;
      av1_set_subpel_mv_search_range(&sub, &full, &ref_mv);
      printf("%d %d %d %d\n", sub.row_min, sub.row_max, sub.col_min, sub.col_max);
    } else if (strcmp(cmd, "c") == 0) {
      // mv_err_cost, extracted from mcomp.c, of a difference whose mv_cost is BITS: a joint cost table of BITS and
      // component tables of 0, at av1_set_error_per_bit's error_per_bit for RDMULT
      int bits, rdmult;
      if (scanf("%d %d", &bits, &rdmult) != 2) return 2;
      static int jcost[MV_JOINTS], comp[2][MV_VALS];
      for (int j = 0; j < MV_JOINTS; j++) jcost[j] = bits;
      const int *cc[2] = { &comp[0][MV_MAX], &comp[1][MV_MAX] };
      int epb;
      av1_set_error_per_bit(&epb, rdmult);
      const MV mv = { 3, -5 }, ref = { 0, 0 };
      printf("%d\n", mv_err_cost(&mv, &ref, jcost, cc, epb, MV_COST_ENTROPY));
    } else {
      return 4;
    }
    fflush(stdout);
  }
  return 0;
}
