// gm_libaom.c — libaom's OWN global motion estimation, driven from stdin, for scripts/refs/gm_ref.py --libaom
// (0.8.10 bite 12).
//
// Everything here is libaom's compiled code from ref/aom-build/libaom.a, run with AOM_SIMD_CAPS_MASK=0 so every
// dispatched function is its C version, except:
//   the flow    disflow.c is #included (its exported names renamed) to reach its static alloc_flow_field,
//               compute_flow_field and determine_disflow_correspondence — av1_compute_global_motion_disflow's own
//               steps, called in its order, so the correspondences it hands ransac( ) can be printed;
//   the cost    gm_get_params_cost, static in global_motion_facade.c: its TEXT, extracted by gm_ref.py into
//               GM_EXTRACT and compiled here;
//   the driver  compute_global_motion_for_ref_frame's steps for one ROTZOOM model (global_motion_facade.c), written
//               out here with libaom's own calls: the frame needs no AV1_COMP.
//
// Build (gm_ref.py --libaom does this):
//   cc -O2 -std=c11 -I ref/aom -I ref/aom-build -DGM_EXTRACT='"build/gm_extract.inc"' scripts/refs/gm_libaom.c \
//      ref/aom-build/libaom.a -lm -lpthread -o build/gm_libaom
//
// Protocol: one request per line, the answer on the lines after it. Doubles are printed as their 64-bit patterns
// in hex. Samples are row-major.
//   p W H BD S[W*H]        the pyramid of the luma S: "L n", then each layer's "w h" and samples
//   f W H B S[W*H]         aom_fast9_detect_nonmax on the 8-bit S (stride W), barrier B: "n" then x y score each
//   g W H BD S[W*H] R[W*H] the estimate of the source S against the reference R:
//                          "C n x y ..." the corners; "P n x y rx ry ..." the correspondences;
//                          "R ok p0..p5 n x y ..." ransac's model and inliers;
//                          "M m0..m5 type shear ref_error warp_error adv cost kept"
//                          (the line ends where the facade's steps stop: a model it skips has no more fields)
//   k W H BD S[W*H]        av1_compute_corner_list at downsample level 2: "K n x y ..." (level-0 samples)
//   m W H N X Y ...        av1_compute_feature_segmentation_map of N inlier points: "S" and the map's bytes
//   r N X Y RX RY ...      ransac( ) for ROTZOOM on N correspondences (doubles): the "R ..." line above
//   c P0..P5               av1_convert_model_to_params of the doubles: "V m0..m5 type shear", then for a ROTZOOM
//                          or AFFINE model gm_get_params_cost of it forced to ROTZOOM, against the identity

#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "config/aom_dsp_rtcd.h"
#include "config/aom_scale_rtcd.h"
#include "config/av1_rtcd.h"
#include "aom_dsp/binary_codes_writer.h"
#include "aom_dsp/pyramid.h"
#include "aom_dsp/flow_estimation/corner_detect.h"
#include "aom_dsp/flow_estimation/ransac.h"
#include "aom_scale/yv12config.h"
#include "av1/common/warped_motion.h"
#include "av1/common/av1_common_int.h"
#include "av1/encoder/global_motion.h"
#include "third_party/fastfeat/fast.h"

#define av1_compute_global_motion_disflow gm_unused_disflow
#define aom_compute_flow_at_point_c gm_unused_flow_at_point_c
#include "aom_dsp/flow_estimation/disflow.c"
#undef av1_compute_global_motion_disflow
#undef aom_compute_flow_at_point_c

#define AV1_PROB_COST_SHIFT 9
#include GM_EXTRACT

static void hexd(double d) {
  uint64_t u;
  memcpy(&u, &d, 8);
  printf(" %016llx", (unsigned long long)u);
}

static int rd(void) {
  int v;
  if (scanf("%d", &v) != 1) exit(3);
  return v;
}

static void fill(YV12_BUFFER_CONFIG *b, int w, int h, int bd) {
  for (int r = 0; r < h; r++)
    for (int c = 0; c < w; c++) {
      int v = rd();
      if (bd > 8)
        CONVERT_TO_SHORTPTR(b->y_buffer)[r * b->y_stride + c] = (uint16_t)v;
      else
        b->y_buffer[r * b->y_stride + c] = (uint8_t)v;
    }
  aom_extend_frame_borders_c(b, 1);
}

static void frame(YV12_BUFFER_CONFIG *b, int w, int h, int bd) {
  memset(b, 0, sizeof(*b));
  if (aom_alloc_frame_buffer(b, w, h, 1, 1, bd > 8, AOM_BORDER_IN_PIXELS, 0, true, 0)) exit(4);
  b->bit_depth = bd;
}

static void cmd_pyramid(void) {
  int w = rd(), h = rd(), bd = rd();
  YV12_BUFFER_CONFIG b;
  frame(&b, w, h, bd);
  fill(&b, w, h, bd);
  int n = aom_compute_pyramid(&b, bd, DISFLOW_PYRAMID_LEVELS, b.y_pyramid);
  printf("L %d\n", n);
  for (int l = 0; l < n; l++) {
    PyramidLayer *y = &b.y_pyramid->layers[l];
    printf("%d %d", y->width, y->height);
    for (int r = 0; r < y->height; r++)
      for (int c = 0; c < y->width; c++) printf(" %d", y->buffer[r * y->stride + c]);
    printf("\n");
  }
  aom_free_frame_buffer(&b);
}

static void cmd_fast(void) {
  int w = rd(), h = rd(), bth = rd();
  uint8_t *img = malloc((size_t)w * h);
  for (int i = 0; i < w * h; i++) img[i] = (uint8_t)rd();
  int *scores = NULL, n = 0;
  xy *pts = aom_fast9_detect_nonmax(img, w, h, w, bth, &scores, &n);
  printf("%d", n);
  for (int i = 0; i < n; i++) printf(" %d %d %d", pts[i].x, pts[i].y, scores[i]);
  printf("\n");
  free(pts);
  free(scores);
  free(img);
}

static void cmd_estimate(void) {
  int w = rd(), h = rd(), bd = rd();
  YV12_BUFFER_CONFIG s, r;
  frame(&s, w, h, bd);
  frame(&r, w, h, bd);
  fill(&s, w, h, bd);
  fill(&r, w, h, bd);
  // av1_compute_global_motion_disflow, step by step
  int sl = aom_compute_pyramid(&s, bd, DISFLOW_PYRAMID_LEVELS, s.y_pyramid);
  int rl = aom_compute_pyramid(&r, bd, DISFLOW_PYRAMID_LEVELS, r.y_pyramid);
  if (sl < 0 || rl < 0 || !av1_compute_corner_list(&s, bd, 2, s.corners)) exit(5);
  CornerList *cl = s.corners;
  printf("C %d", cl->num_corners);
  for (int i = 0; i < cl->num_corners; i++) printf(" %d %d", cl->corners[2 * i], cl->corners[2 * i + 1]);
  printf("\n");
  FlowField *flow = alloc_flow_field(w, h);
  if (!flow || !compute_flow_field(s.y_pyramid, r.y_pyramid, sl, flow)) exit(6);
  Correspondence *cor = malloc((cl->num_corners + 1) * sizeof(*cor));
  int np = determine_disflow_correspondence(s.y_pyramid, r.y_pyramid, cl, flow, cor);
  printf("P %d", np);
  for (int i = 0; i < np; i++) {
    hexd(cor[i].x);
    hexd(cor[i].y);
    hexd(cor[i].rx);
    hexd(cor[i].ry);
  }
  printf("\n");
  MotionModel mm;
  mm.inliers = malloc(sizeof(int) * 2 * MAX_CORNERS);
  bool fail = false;
  bool ok = ransac(cor, np, ROTZOOM, &mm, 1, &fail);
  printf("R %d", ok ? 1 : 0);
  for (int i = 0; i < 6; i++) hexd(mm.params[i]);
  printf(" %d", mm.num_inliers);
  for (int i = 0; i < mm.num_inliers; i++) printf(" %d %d", mm.inliers[2 * i], mm.inliers[2 * i + 1]);
  printf("\n");
  // compute_global_motion_for_ref_frame's steps for this one model (gm_erroradv_tr_level 0, 0 refinements)
  printf("M");
  if (ok && mm.num_inliers > 0) {
    WarpedMotionParams wm;
    av1_convert_model_to_params(mm.params, &wm);
    for (int i = 0; i < 6; i++) printf(" %d", wm.wmmat[i]);
    int shear = av1_get_shear_params(&wm);
    printf(" %d %d", wm.wmtype, shear);
    if (shear && wm.wmtype > TRANSLATION) {
      const int smw = (w + WARP_ERROR_BLOCK - 1) >> WARP_ERROR_BLOCK_LOG;
      const int smh = (h + WARP_ERROR_BLOCK - 1) >> WARP_ERROR_BLOCK_LOG;
      uint8_t *seg = malloc((size_t)smw * smh);
      av1_compute_feature_segmentation_map(seg, smw, smh, mm.inliers, mm.num_inliers);
      int64_t rfe = av1_segmented_frame_error(bd > 8, bd, r.y_buffer, r.y_stride, s.y_buffer, s.y_stride, w, h,
                                              seg, smw);
      printf(" %lld", (long long)rfe);
      if (rfe != 0) {
        int64_t we = av1_refine_integerized_param(&wm, wm.wmtype, bd > 8, bd, r.y_buffer, r.y_crop_width,
                                                  r.y_crop_height, r.y_stride, s.y_buffer, w, h, s.y_stride, 0, rfe,
                                                  seg, smw, erroradv_tr[0]);
        printf(" %lld", (long long)we);
        if (wm.wmtype > TRANSLATION) {
          double adv = (double)we / rfe;
          int cost = gm_get_params_cost(&wm, &default_warp_params, 0);
          hexd(adv);
          printf(" %d %d", cost, av1_is_enough_erroradvantage(adv, cost, erroradv_tr[0]) && adv < erroradv_tr[0]);
          printf(" %d %d %d %d %d %d", wm.wmmat[0], wm.wmmat[1], wm.wmmat[2], wm.wmmat[3], wm.wmmat[4],
                 wm.wmmat[5]);
        }
      }
      free(seg);
    }
  }
  printf("\n");
  free(mm.inliers);
  free(cor);
  free_flow_field(flow);
  aom_free_frame_buffer(&s);
  aom_free_frame_buffer(&r);
}

static void cmd_corners(void) {
  int w = rd(), h = rd(), bd = rd();
  YV12_BUFFER_CONFIG b;
  frame(&b, w, h, bd);
  fill(&b, w, h, bd);
  if (!av1_compute_corner_list(&b, bd, 2, b.corners)) exit(5);
  printf("K %d", b.corners->num_corners);
  for (int i = 0; i < b.corners->num_corners; i++)
    printf(" %d %d", b.corners->corners[2 * i], b.corners->corners[2 * i + 1]);
  printf("\n");
  aom_free_frame_buffer(&b);
}

static void cmd_segmap(void) {
  int w = rd(), h = rd(), n = rd();
  int *inl = malloc(sizeof(int) * 2 * (n + 1));
  for (int i = 0; i < 2 * n; i++) inl[i] = rd();
  const int smw = (w + WARP_ERROR_BLOCK - 1) >> WARP_ERROR_BLOCK_LOG;
  const int smh = (h + WARP_ERROR_BLOCK - 1) >> WARP_ERROR_BLOCK_LOG;
  uint8_t *seg = malloc((size_t)smw * smh);
  av1_compute_feature_segmentation_map(seg, smw, smh, inl, n);
  printf("S");
  for (int i = 0; i < smw * smh; i++) printf(" %d", seg[i]);
  printf("\n");
  free(seg);
  free(inl);
}

static double rdh(void) {
  unsigned long long u;
  if (scanf("%llx", &u) != 1) exit(3);
  double d;
  memcpy(&d, &u, 8);
  return d;
}

static void cmd_ransac(void) {
  int n = rd();
  Correspondence *cor = malloc((n + 1) * sizeof(*cor));
  for (int i = 0; i < n; i++) {
    cor[i].x = rdh();
    cor[i].y = rdh();
    cor[i].rx = rdh();
    cor[i].ry = rdh();
  }
  MotionModel mm;
  mm.inliers = malloc(sizeof(int) * 2 * (n + 1));
  bool fail = false;
  bool ok = ransac(cor, n, ROTZOOM, &mm, 1, &fail);
  printf("R %d", ok ? 1 : 0);
  for (int i = 0; i < 6; i++) hexd(mm.params[i]);
  printf(" %d", mm.num_inliers);
  for (int i = 0; i < mm.num_inliers; i++) printf(" %d %d", mm.inliers[2 * i], mm.inliers[2 * i + 1]);
  printf("\n");
  free(mm.inliers);
  free(cor);
}

static void cmd_convert(void) {
  double p[6];
  for (int i = 0; i < 6; i++) p[i] = rdh();
  WarpedMotionParams wm;
  av1_convert_model_to_params(p, &wm);
  printf("V");
  for (int i = 0; i < 6; i++) printf(" %d", wm.wmmat[i]);
  int shear = av1_get_shear_params(&wm);
  printf(" %d %d", wm.wmtype, shear);
  if (wm.wmtype == ROTZOOM || wm.wmtype == AFFINE) {
    WarpedMotionParams f = wm;
    f.wmmat[4] = -f.wmmat[3];
    f.wmmat[5] = f.wmmat[2];
    f.wmtype = ROTZOOM;
    printf(" %d", gm_get_params_cost(&f, &default_warp_params, 0));
  }
  printf("\n");
}

int main(void) {
  aom_dsp_rtcd();
  aom_scale_rtcd();
  av1_rtcd();
  char op[4];
  while (scanf("%3s", op) == 1) {
    if (op[0] == 'p') cmd_pyramid();
    else if (op[0] == 'f') cmd_fast();
    else if (op[0] == 'g') cmd_estimate();
    else if (op[0] == 'r') cmd_ransac();
    else if (op[0] == 'c') cmd_convert();
    else if (op[0] == 'k') cmd_corners();
    else if (op[0] == 'm') cmd_segmap();
    else return 2;
    fflush(stdout);
  }
  return 0;
}
