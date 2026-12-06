// trellis_libaom.c — libaom's OWN coefficient optimization (the trellis), driven from stdin, for
// scripts/refs/trellis_ref.py.
//
// The spec decides no level. drishti's trellis (src/av1_enc_trellis.cyr) is libaom's av1_optimize_txb
// (av1/encoder/txb_rdopt.c) at good quality — sharpness 0, no quantizer matrix, PSNR tuning — which trellis_ref.py
// transcribes; this harness runs libaom's own function, compiled from the source in ref/ (gitignored; see
// ref/README.md), not transcribed, on the blocks trellis_ref.py sends it.
//
// libaom prices symbols from its cost tables (LV_MAP_COEFF_COST / LV_MAP_EOB_COST, av1/encoder/block.h), which
// av1_fill_coeff_costs (av1/encoder/rd.c) fills from the CDFs with its own symbol cost. drishti prices them with its
// estimator's (av1_sym_cost), so the request carries each symbol's cost as drishti computes it, and this harness fills
// the tables from those exactly as av1_fill_coeff_costs does from its own: base_cost[ ][ 4..7 ], and lps_cost (coeff_br
// accumulated, then its differences).
//
// Layouts: the request and the reply hold a block's coefficients and levels in the spec's order — row-major,
// pos = row * tw + col over the coded tw x th (5.11.39's Quant[]). libaom's are column-major, ci = col * th + row
// (av1/common/idct.c reads input[ c * rows + r ]); this harness converts both ways.
//
// Build (trellis_ref.py --libaom does this):
//   cc -O1 -I ref/aom -I ref/aom-build scripts/refs/trellis_libaom.c ref/aom-build/libaom.a -lm -lpthread \
//      -o build/trellis_libaom
//
// Protocol: one request per line, one line back.
//   s TXSZ TXTYPE              get_scan's scan for (TXSZ, TXTYPE), as spec positions: prints tw * th of them
//   o TXSZ TXTYPE PLANE INTER BD RDMULT QDC QAC SKIPCTX DCSCTX c[0..n-1] q[0..n-1]
//     skip[13][2] beob[4][3] base[42][4] br[21][4] dcs[3][2] eobx[9][2] eobpt[2][11]
//                              av1_optimize_txb on that block (n = tw * th, coefficients c and levels q in the
//                              spec's order; dqcoeff ( |q| * step ) >> log2 dqDenom with q's sign, the eob the last
//                              nonzero level in get_scan's order); the costs are drishti's, 1/512 bits, for the
//                              block's txSzCtx and plane type: all_zero by its context, coeff_base_eob, coeff_base,
//                              coeff_br (each symbol), dc_sign, eob_extra, and eob_pt by its context (0 for a 2D
//                              transform, 1 otherwise) for each eob_pt - 1. Prints the eob it was given, the eob it
//                              leaves, the rate it returns, then the n levels in the spec's order.
//   c ...                      the same request: the block's rate as libaom prices it (av1_cost_coeffs_txb), in
//                              the same reply form (the levels unchanged)

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "config/aom_dsp_rtcd.h"
#include "config/av1_rtcd.h"
#include "av1/common/idct.h"
#include "av1/common/scan.h"
#include "av1/encoder/block.h"
#include "av1/encoder/encoder.h"
#include "av1/encoder/txb_rdopt.h"

#define MAXN 1024

static int rd(int *v) { return scanf("%d", v) == 1; }

int main(void) {
  char cmd[8];
  static tran_low_t coeff[MAXN], qcoeff[MAXN], dqcoeff[MAXN];
  static int cin[MAXN], qin[MAXN];
  static uint16_t eobs[4];
  static uint8_t txb_ctx_buf[4];
  static int16_t dequant[2];
  aom_dsp_rtcd();
  av1_rtcd();
  AV1_COMP *cpi = calloc(1, sizeof(*cpi));
  MACROBLOCK *x = calloc(1, sizeof(*x));
  MB_MODE_INFO *mbmi = calloc(1, sizeof(*mbmi));
  MB_MODE_INFO *mip[1] = { mbmi };
  if (cpi == NULL || x == NULL || mbmi == NULL) return 4;
  x->e_mbd.mi = mip;
  while (scanf("%7s", cmd) == 1) {
    int txs, txt;
    if (!rd(&txs) || !rd(&txt)) return 2;
    if (txs < 0 || txs >= TX_SIZES_ALL || txt < 0 || txt >= TX_TYPES) return 3;
    const int tw = get_txb_wide((TX_SIZE)txs), th = get_txb_high((TX_SIZE)txs), n = tw * th;
    const int16_t *scan = get_scan((TX_SIZE)txs, (TX_TYPE)txt)->scan;
    if (strcmp(cmd, "s") == 0) {
      for (int i = 0; i < n; i++) {
        const int ci = scan[i];
        printf("%s%d", i ? " " : "", (ci % th) * tw + ci / th);
      }
      printf("\n");
      fflush(stdout);
      continue;
    }
    if (strcmp(cmd, "o") != 0 && strcmp(cmd, "c") != 0) return 2;
    int plane, inter, bd, rdmult, qdc, qac, skipctx, dcsctx;
    if (!rd(&plane) || !rd(&inter) || !rd(&bd) || !rd(&rdmult) || !rd(&qdc) || !rd(&qac) || !rd(&skipctx) ||
        !rd(&dcsctx))
      return 2;
    if (plane < 0 || plane > 2 || (bd != 8 && bd != 10 && bd != 12) || skipctx < 0 || skipctx >= TXB_SKIP_CONTEXTS ||
        dcsctx < 0 || dcsctx >= DC_SIGN_CONTEXTS)
      return 3;
    for (int i = 0; i < n; i++)
      if (!rd(&cin[i])) return 2;
    for (int i = 0; i < n; i++)
      if (!rd(&qin[i])) return 2;
    const int ptype = plane > 0;
    const int txs_ctx = get_txsize_entropy_ctx((TX_SIZE)txs);
    LV_MAP_COEFF_COST *cc = &x->coeff_costs.coeff_costs[txs_ctx][ptype];
    LV_MAP_EOB_COST *ec = &x->coeff_costs.eob_costs[txsize_log2_minus4[txs]][ptype];
    memset(cc, 0, sizeof(*cc));
    memset(ec, 0, sizeof(*ec));
    for (int c = 0; c < TXB_SKIP_CONTEXTS; c++)
      for (int k = 0; k < 2; k++)
        if (!rd(&cc->txb_skip_cost[c][k])) return 2;
    for (int c = 0; c < SIG_COEF_CONTEXTS_EOB; c++)
      for (int k = 0; k < 3; k++)
        if (!rd(&cc->base_eob_cost[c][k])) return 2;
    for (int c = 0; c < SIG_COEF_CONTEXTS; c++)
      for (int k = 0; k < 4; k++)
        if (!rd(&cc->base_cost[c][k])) return 2;
    // av1_fill_coeff_costs' derived entries, from these
    for (int c = 0; c < SIG_COEF_CONTEXTS; c++) {
      cc->base_cost[c][4] = 0;
      cc->base_cost[c][5] = cc->base_cost[c][1] + av1_cost_literal(1) - cc->base_cost[c][0];
      cc->base_cost[c][6] = cc->base_cost[c][2] - cc->base_cost[c][1];
      cc->base_cost[c][7] = cc->base_cost[c][3] - cc->base_cost[c][2];
    }
    for (int c = 0; c < LEVEL_CONTEXTS; c++) {
      int br_rate[BR_CDF_SIZE];
      for (int k = 0; k < BR_CDF_SIZE; k++)
        if (!rd(&br_rate[k])) return 2;
      int prev_cost = 0, i, j;
      for (i = 0; i < COEFF_BASE_RANGE; i += BR_CDF_SIZE - 1) {
        for (j = 0; j < BR_CDF_SIZE - 1; j++) cc->lps_cost[c][i + j] = prev_cost + br_rate[j];
        prev_cost += br_rate[j];
      }
      cc->lps_cost[c][i] = prev_cost;
    }
    for (int c = 0; c < LEVEL_CONTEXTS; c++) {
      cc->lps_cost[c][0 + COEFF_BASE_RANGE + 1] = cc->lps_cost[c][0];
      for (int i = 1; i <= COEFF_BASE_RANGE; ++i)
        cc->lps_cost[c][i + COEFF_BASE_RANGE + 1] = cc->lps_cost[c][i] - cc->lps_cost[c][i - 1];
    }
    for (int c = 0; c < DC_SIGN_CONTEXTS; c++)
      for (int k = 0; k < 2; k++)
        if (!rd(&cc->dc_sign_cost[c][k])) return 2;
    for (int c = 0; c < EOB_COEF_CONTEXTS; c++)
      for (int k = 0; k < 2; k++)
        if (!rd(&cc->eob_extra_cost[c][k])) return 2;
    for (int c = 0; c < 2; c++)
      for (int k = 0; k < 11; k++)
        if (!rd(&ec->eob_cost[c][k])) return 2;

    // the block, in libaom's layout
    const int shift = av1_get_tx_scale((TX_SIZE)txs);
    int eob = 0;
    for (int ci = 0; ci < n; ci++) {
      const int pos = (ci % th) * tw + ci / th;
      coeff[ci] = cin[pos];
      qcoeff[ci] = qin[pos];
      const int step = ci ? qac : qdc;
      const int a = abs(qin[pos]);
      const int dq = (int)(((int64_t)a * step) >> shift);
      dqcoeff[ci] = qin[pos] < 0 ? -dq : dq;
    }
    for (int i = 0; i < n; i++)
      if (qcoeff[scan[i]] != 0) eob = i + 1;
    MACROBLOCKD *xd = &x->e_mbd;
    struct macroblock_plane *p = &x->plane[plane];
    memset(mbmi, 0, sizeof(*mbmi));
    mbmi->ref_frame[0] = inter ? LAST_FRAME : INTRA_FRAME;
    mbmi->ref_frame[1] = NONE_FRAME;
    xd->bd = bd;
    x->rdmult = rdmult;
    dequant[0] = (int16_t)qdc;
    dequant[1] = (int16_t)qac;
    p->dequant_QTX = dequant;
    p->coeff = coeff;
    p->qcoeff = qcoeff;
    p->dqcoeff = dqcoeff;
    p->eobs = eobs;
    p->txb_entropy_ctx = txb_ctx_buf;
    eobs[0] = (uint16_t)eob;
    TXB_CTX txb_ctx = { skipctx, dcsctx };
    int rate = 0;
    int eob_out = eob;
    if (cmd[0] == 'c')
      rate = av1_cost_coeffs_txb(x, plane, 0, (TX_SIZE)txs, (TX_TYPE)txt, &txb_ctx, 0);
    else if (eob > 0)
      eob_out = av1_optimize_txb(cpi, x, plane, 0, (TX_SIZE)txs, (TX_TYPE)txt, &txb_ctx, &rate, 0);
    printf("%d %d %d", eob, eob_out, rate);
    for (int pos = 0; pos < n; pos++) {
      const int ci = (pos % tw) * th + pos / tw;
      printf(" %d", (int)qcoeff[ci]);
    }
    printf("\n");
    fflush(stdout);
  }
  return 0;
}
