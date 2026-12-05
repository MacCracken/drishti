// palette_libaom.c — libaom's OWN palette colour analysis, driven from stdin, for scripts/refs/palette_ref.py.
//
// The spec decides no palette: which colours a block's palette holds, and which index each sample takes, are the
// encoder's choice. drishti's follow libaom's search (av1/encoder/palette.c), whose arithmetic palette_ref.py
// transcribes; this harness runs libaom's own k-means (av1/encoder/k_means_template.h: av1_k_means_dim1 / _dim2, with
// their empty-cluster reseeding by av1/encoder/random.h's lcg_rand16), its nearest-colour indices
// (av1_calc_indices_dim1_c / _dim2_c) and its colour counts (av1/encoder/intra_mode_search.c: av1_count_colors /
// _highbd), compiled from the source in ref/ (gitignored; see ref/README.md), not transcribed.
//
// Build (palette_ref.py --libaom does this):
//   cc -O1 -I ref/aom -I ref/aom-build scripts/refs/palette_libaom.c ref/aom-build/libaom.a -lm -lpthread \
//      -o build/palette_libaom
//
// Protocol: one request per line, one line back.
//   k DIM N K MAXITR d[0..N*DIM-1] c[0..K*DIM-1]   av1_k_means_dim{DIM}: prints the K*DIM centroids it leaves
//   i DIM N K d[0..N*DIM-1] c[0..K*DIM-1]          av1_calc_indices_dim{DIM}_c: prints the total distance, then
//                                                  the N indices
//   n BD N v[0..N-1]                               av1_count_colors (BD 8) or _highbd over one row of N samples:
//                                                  prints the colours, then the 8-bit bins (equal at BD 8)

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "config/aom_dsp_rtcd.h"
#include "config/av1_rtcd.h"
#include "aom_dsp/aom_dsp_common.h"
#include "av1/encoder/intra_mode_search.h"
#include "av1/encoder/palette.h"

#define MAXN 8192

int main(void) {
  char cmd[8];
  static int16_t data[2 * MAXN], cent[2 * PALETTE_MAX_SIZE];
  static uint8_t idx[MAXN];
  static uint8_t v8[MAXN];
  static uint16_t v16[MAXN];
  static int vc[1 << 12], bc[1 << 8];
  aom_dsp_rtcd();
  av1_rtcd();
  // libaom's SIMD indexers (av1/encoder/x86/av1_k_means_avx2.c) step 16 samples at a time: defined for its block
  // sizes alone. The C ones are the semantics, for every count the cases try.
  av1_calc_indices_dim1 = av1_calc_indices_dim1_c;
  av1_calc_indices_dim2 = av1_calc_indices_dim2_c;
  while (scanf("%7s", cmd) == 1) {
    if (strcmp(cmd, "k") == 0 || strcmp(cmd, "i") == 0) {
      int dim, n, k, max_itr = 0, x;
      if (scanf("%d %d %d", &dim, &n, &k) != 3) return 2;
      if (cmd[0] == 'k' && scanf("%d", &max_itr) != 1) return 2;
      if (dim < 1 || dim > 2 || n < 1 || n > MAXN || k < 1 || k > PALETTE_MAX_SIZE) return 3;
      for (int i = 0; i < n * dim; i++) {
        if (scanf("%d", &x) != 1) return 2;
        data[i] = (int16_t)x;
      }
      for (int i = 0; i < k * dim; i++) {
        if (scanf("%d", &x) != 1) return 2;
        cent[i] = (int16_t)x;
      }
      if (cmd[0] == 'k') {
        if (dim == 1) av1_k_means_dim1(data, cent, idx, n, k, max_itr);
        else av1_k_means_dim2(data, cent, idx, n, k, max_itr);
        for (int i = 0; i < k * dim; i++) printf("%s%d", i ? " " : "", cent[i]);
      } else {
        int64_t dist = 0;
        if (dim == 1) av1_calc_indices_dim1_c(data, cent, idx, &dist, n, k);
        else av1_calc_indices_dim2_c(data, cent, idx, &dist, n, k);
        printf("%lld", (long long)dist);
        for (int i = 0; i < n; i++) printf(" %d", idx[i]);
      }
      printf("\n");
    } else if (strcmp(cmd, "n") == 0) {
      int bd, n, x, colors = 0, bins = 0;
      if (scanf("%d %d", &bd, &n) != 2) return 2;
      if (n < 1 || n > MAXN || (bd != 8 && bd != 10 && bd != 12)) return 3;
      for (int i = 0; i < n; i++) {
        if (scanf("%d", &x) != 1) return 2;
        v8[i] = (uint8_t)x;
        v16[i] = (uint16_t)x;
      }
      if (bd == 8) {
        av1_count_colors(v8, n, 1, n, vc, &colors);
        bins = colors;
      } else {
        av1_count_colors_highbd(CONVERT_TO_BYTEPTR(v16), n, 1, n, bd, vc, bc, &bins, &colors);
      }
      printf("%d %d\n", colors, bins);
    } else {
      return 4;
    }
    fflush(stdout);
  }
  return 0;
}
