// intrabc_libaom.c — libaom's OWN screen-content arithmetic for intra block copy, driven from stdin, for
// scripts/refs/intrabc_enc_ref.py (0.8.10 bite 8).
//
// The spec decides no allow_intrabc: whether a frame codes intra block copy is the encoder's choice. drishti tries it
// where libaom's estimate_screen_content (av1/encoder/encoder.c) allows it: screen content, and the 16x16 luma blocks
// of two to four colours whose per-pixel variance (av1/encoder/encodeframe.c av1_get_perpixel_variance) is above 0
// more than a twelfth of the picture. estimate_screen_content is static; this harness runs the two libaom functions
// it is made of — aom_variance16x16_c / aom_highbd_{8,10,12}_variance16x16_c against the flat AV1_VAR_OFFS /
// AV1_HIGH_VAR_OFFS_{8,10,12}, and av1_count_colors / _highbd — compiled from the source in ref/ (gitignored; see
// ref/README.md), not transcribed.
//
// Build (intrabc_enc_ref.py --libaom does this):
//   cc -O1 -I ref/aom -I ref/aom-build scripts/refs/intrabc_libaom.c ref/aom-build/libaom.a -lm -lpthread \
//      -o build/intrabc_libaom
//
// Protocol: one request per line, one line back.
//   v BD v[0..255]   the 16x16 block (row-major) at bit depth BD: prints the colours (8-bit bins above 8 bits), the
//                    variance aom_*variance16x16_c returns, and av1_get_perpixel_variance's Round2( var, 8 )

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "config/aom_dsp_rtcd.h"
#include "config/av1_rtcd.h"
#include "aom_dsp/aom_dsp_common.h"
#include "aom_dsp/aom_filter.h"
#include "av1/encoder/intra_mode_search.h"

int main(void) {
  char cmd[8];
  static uint8_t b8[256], off8[256];
  static uint16_t b16[256], off16[256];
  static int vc[1 << 12], bc[1 << 8];
  aom_dsp_rtcd();
  av1_rtcd();
  while (scanf("%7s", cmd) == 1) {
    if (strcmp(cmd, "v") != 0) return 4;
    int bd, x;
    if (scanf("%d", &bd) != 1) return 2;
    if (bd != 8 && bd != 10 && bd != 12) return 3;
    for (int i = 0; i < 256; i++) {
      if (scanf("%d", &x) != 1) return 2;
      b8[i] = (uint8_t)x;
      b16[i] = (uint16_t)x;
      off8[i] = 128;
      off16[i] = (uint16_t)(128 << (bd - 8));
    }
    unsigned int sse, var;
    int colors = 0, bins = 0;
    if (bd == 8) {
      var = aom_variance16x16_c(b8, 16, off8, 16, &sse);
      av1_count_colors(b8, 16, 16, 16, vc, &colors);
      bins = colors;
    } else {
      const uint8_t *a = CONVERT_TO_BYTEPTR(b16), *o = CONVERT_TO_BYTEPTR(off16);
      if (bd == 10) var = aom_highbd_10_variance16x16_c(a, 16, o, 16, &sse);
      else var = aom_highbd_12_variance16x16_c(a, 16, o, 16, &sse);
      av1_count_colors_highbd(a, 16, 16, 16, bd, NULL, bc, &bins, &colors);
    }
    printf("%d %u %u\n", bins, var, ROUND_POWER_OF_TWO(var, 8));
    fflush(stdout);
  }
  return 0;
}
