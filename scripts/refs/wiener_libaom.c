// wiener_libaom.c — libaom's OWN Wiener restoration search arithmetic, driven from stdin, for
// scripts/refs/wiener_ref.py.
//
// The AV1 spec defines the Wiener filter (7.17.4 / 7.17.5) but not how an encoder chooses its taps; drishti's search
// (src/av1_enc_lr.cyr, AV1ENC_DECIDE_WIENER) ports libaom's search_wiener at its speed 0. This harness runs libaom's
// own code for the part with no decoder to check it against — the window statistics (av1_compute_stats_c at 8 bits,
// av1_compute_stats_highbd_c above), the separable solve (wiener_decompose_sep_sym, with linsolve_wiener and
// update_a_sep_sym / update_b_sep_sym), the rounding to coded taps (finalize_sym_filter) and the identity comparison
// (compute_score) — compiled from the source in ref/ (gitignored; see ref/README.md), not transcribed. Those are
// static, so this file #includes av1/encoder/pickrst.c.
//
// Build (wiener_ref.py does this):
//   cc -O1 -I ref/aom -I ref/aom-build scripts/refs/wiener_libaom.c ref/aom-build/libaom.a -lm -lpthread \
//      -o build/wiener_libaom
//
// Protocol: one request per line, one line back.
//   w WIN BD W H dgd[0..W*H-1] src[0..W*H-1]
// takes the W x H plane dgd (libaom's CDEF output; its border replicated three samples out, as av1_extend_frame
// leaves it) and the source, the whole plane one restoration unit, and prints
//   M[0..WIN^2-1] H[0..WIN^4-1] a[0..WIN-1] b[0..WIN-1] vfilter[0..6] hfilter[0..6] score
// a / b the vertical / horizontal filters as solved (WIENER_TAP_SCALE_FACTOR units), vfilter / hfilter as
// finalize_sym_filter rounds them (InterpKernel, centre less WIENER_FILT_STEP), score compute_score's.

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "av1/encoder/pickrst.c"

#define BORDER 3

int main(void) {
  char cmd[8];
  while (scanf("%7s", cmd) == 1) {
    if (strcmp(cmd, "w") != 0) return 4;
    int win, bd, w, h;
    if (scanf("%d %d %d %d", &win, &bd, &w, &h) != 4) return 2;
    const int ew = w + 2 * BORDER, eh = h + 2 * BORDER;
    uint16_t *dgd16 = calloc((size_t)ew * eh, sizeof(uint16_t));
    uint16_t *src16 = calloc((size_t)w * h, sizeof(uint16_t));
    uint8_t *dgd8 = calloc((size_t)ew * eh, 1);
    uint8_t *src8 = calloc((size_t)w * h, 1);
    for (int i = 0; i < w * h; i++) {
      int v;
      if (scanf("%d", &v) != 1) return 2;
      dgd16[(i / w + BORDER) * ew + (i % w + BORDER)] = (uint16_t)v;
    }
    for (int i = 0; i < w * h; i++) {
      int v;
      if (scanf("%d", &v) != 1) return 2;
      src16[i] = (uint16_t)v;
    }
    // av1_extend_frame: every border sample the nearest plane sample
    for (int y = 0; y < eh; y++) {
      for (int x = 0; x < ew; x++) {
        int yy = y - BORDER, xx = x - BORDER;
        yy = yy < 0 ? 0 : (yy >= h ? h - 1 : yy);
        xx = xx < 0 ? 0 : (xx >= w ? w - 1 : xx);
        dgd16[y * ew + x] = dgd16[(yy + BORDER) * ew + (xx + BORDER)];
      }
    }
    for (int i = 0; i < ew * eh; i++) dgd8[i] = (uint8_t)dgd16[i];
    for (int i = 0; i < w * h; i++) src8[i] = (uint8_t)src16[i];
    static int64_t M[WIENER_WIN2], H[WIENER_WIN2 * WIENER_WIN2];
    if (bd == 8) {
      av1_compute_stats_c(win, dgd8 + BORDER * ew + BORDER, src8, NULL, NULL, 0, w, 0, h, ew, w, M, H, 0);
    } else {
      av1_compute_stats_highbd_c(win, CONVERT_TO_BYTEPTR(dgd16 + BORDER * ew + BORDER), CONVERT_TO_BYTEPTR(src16),
                                 NULL, NULL, 0, w, 0, h, ew, w, M, H, (aom_bit_depth_t)bd);
    }
    int32_t a[WIENER_WIN], b[WIENER_WIN];
    wiener_decompose_sep_sym(win, M, H, a, b);
    InterpKernel vf, hf;
    finalize_sym_filter(win, a, vf);
    finalize_sym_filter(win, b, hf);
    const int64_t score = compute_score(win, M, H, vf, hf);
    const int w2 = win * win;
    for (int i = 0; i < w2; i++) printf("%lld ", (long long)M[i]);
    for (int i = 0; i < w2 * w2; i++) printf("%lld ", (long long)H[i]);
    for (int i = 0; i < win; i++) printf("%d ", a[i]);
    for (int i = 0; i < win; i++) printf("%d ", b[i]);
    for (int i = 0; i < 7; i++) printf("%d ", vf[i]);
    for (int i = 0; i < 7; i++) printf("%d ", hf[i]);
    printf("%lld\n", (long long)score);
    fflush(stdout);
    free(dgd16);
    free(src16);
    free(dgd8);
    free(src8);
  }
  return 0;
}
