#!/usr/bin/env python3
"""trellis_ref.py — the TRELLIS (0.8.10 bite 10): libaom's coefficient optimization, the known answers
tests/av1_enc_trellis.tcyr pins, and the check that holds them to libaom's own code.

The spec decides no level: coeffs( ) (5.11.39) codes whatever Quant[] the encoder picks. libaom at good quality
quantizes to the nearest level (its FP quantizer) and then runs av1_optimize_txb (av1/encoder/txb_rdopt.c) on every
transform block it codes. This script transcribes that function at libaom's good-quality settings (sharpness 0, no
quantizer matrix, PSNR tuning) operation for operation — including the tables libaom prices a lowered level with
(base_cost[ ][ 4..7 ], the lps differences, golomb_bits_cost / golomb_cost_diff, av1/encoder/txb_rdopt_utils.h) — over
the SPEC's scans and contexts, parsed from build/spec-dl (10.additional.tables.md's scan tables and size tables,
5.11.41's get_scan, 8.3.2's get_coeff_base_ctx and coeff_br's context with their offset tables). Every symbol is costed
by drishti's estimator (rd_ref.py's sym_cost, av1_sym_cost) against CDFs this script draws.

  --libaom [N]  compiles scripts/refs/trellis_libaom.c against ref/aom-build/libaom.a (ref/README.md) and holds the
                transcription to libaom's own compiled av1_optimize_txb on N random blocks (default 3000) — the levels,
                the eob and the rate it returns, all equal — and the spec's scans to libaom's get_scan on every
                (size, type) the cases use.
  --emit        prints the known answers: the CASES blocks drawn by the generator below, which the Cyrius test draws
                the same way (an LCG; every draw listed), and their digests.

THE GENERATOR (lcg: x = ( x * 1103515245 + 12345 ) & 0x7FFFFFFF; a draw is x >> 8 after stepping). Case k, seeded
1000 + k, draws in this order:
  txSz % 19; the type: DCT_DCT where Tx_Size_Sqr_Up is TX_64X64, else DCT_DCT or IDTX ( % 2 ) where it is TX_32X32,
  else % 16; the plane % 3; is_inter % 2; the bit depth 8 / 10 / 12 ( % 3 ); qindex 1 + % 255; the all_zero context
  % 7 (luma) or 7 + % 6 (chroma); the dc_sign context % 3; the mode % 4; then the CDFs, each n draws w_i = 1 + % 1000 made into
  cdf[ i ] = ( 32768 * ( w_0 + .. + w_i ) ) / W, cdf[ n - 1 ] = 32768, in this order: all_zero's 13 at txSzCtx; eob_pt's
  for the size, its two contexts (one CDF for 512 and 1024, which have none); eob_extra's 9; dc_sign's 3 (the plane
  type's); coeff_base_eob's 4; coeff_base's 42; coeff_br's 21 at Min( txSzCtx, 3 ); then the coefficients over the
  coded tw x th in raster order, each: amp = step * ( 1 + % 8 ) (step the AC step, at DC the DC step times 1 + % 40),
  divided by 1 + row + col but in mode 2 (a flat spectrum: large last levels), then 0 when % 4 is 0, else
  % ( 2 amp + 1 ) - amp; each quantized by drishti's quantizer at factors 64 / 64 (libaom's FP rule set: the nearest
  level) — in mode 3 the coefficient then replaced by its level's dequantized value, quantized again (a coefficient
  coded exactly: the dequantized value equal to it).
The RD multiplier is rd_ref.py's rdmult_int at the bit depth and qindex (the key frame's for an intra block, the inter
frame's for an inter one); the steps Dc_Qlookup / Ac_Qlookup's.
"""

import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import rd_ref  # noqa: E402  (the symbol cost and the quantizer tables)

SPEC = os.path.join(ROOT, "build", "spec-dl")
FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        if len(FAILS) <= 20:
            print("FAIL:", msg)


# ---- the spec's tables ----
def spec_text(name):
    p = os.path.join(SPEC, name)
    if not os.path.exists(p):
        sys.exit(f"trellis_ref.py needs the spec markdown in build/spec-dl/ (see docs/sources.md): {name}")
    return open(p).read()


T10 = spec_text("10.additional.tables.md")
T09 = spec_text("09.parsing.process.md")
T07 = spec_text("07.bitstream.semantics.md")
T03 = spec_text("03.symbols.md")
TXSZ = {m.group(2): int(m.group(1)) for m in re.finditer(r"^\| (\d+) +\| (TX_\d+X\d+)\s*$", T07, re.M)}
check(len(TXSZ) == 19, f"19 transform sizes in the semantics ({len(TXSZ)})")
# the symbols and constants (3): `NAME` | value
CONST = {m.group(1): int(m.group(2)) for m in re.finditer(r"^\| `([A-Z][A-Z0-9_]*)` +\| (-?\d+) ", T03, re.M)}
CONST.update(TXSZ)


def table(text, name):
    """The values of `name[ ... ] = { ... }` in text, flattened: each element an integer expression over the spec's
    constants (3) and the TX_ size names (SIG_COEF_CONTEXTS_2D + 5, TX_16X16, -1)."""
    m = re.search(r"^" + re.escape(name) + r"\[[^=]*= *\{", text, re.M)
    if m is None:
        sys.exit(f"no table {name} in the spec")
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    body = text[m.end():i - 1]
    out = []
    for el in re.split(r"[{},]", body):
        el = el.strip()
        if not el:
            continue
        expr = re.sub(r"[A-Z][A-Z0-9_]*", lambda t: str(CONST[t.group(0)]), el)
        if not re.fullmatch(r"[-+*() 0-9]+", expr):
            sys.exit(f"table {name}: element {el!r} is not an integer expression")
        out.append(eval(expr))     # digits and + - * ( ) only, checked above
    return out


TX_W = table(T10, "Tx_Width")
TX_H = table(T10, "Tx_Height")
TX_WL = table(T10, "Tx_Width_Log2")
TX_HL = table(T10, "Tx_Height_Log2")
SQR = table(T10, "Tx_Size_Sqr")
SQR_UP = table(T10, "Tx_Size_Sqr_Up")
ADJ = table(T10, "Adjusted_Tx_Size")
SIG_REF = table(T10, "Sig_Ref_Diff_Offset")          # [3][5][2]
CBCO = table(T09, "Coeff_Base_Ctx_Offset")           # [19][5][5]
CBPO = table(T09, "Coeff_Base_Pos_Ctx_Offset")       # [3]
MAG_REF = table(T09, "Mag_Ref_Offset_With_Tx_Class")  # [3][3][2]
SCANS = {}
for m in re.finditer(r"^((Default|Mrow|Mcol)_Scan_(\d+)x(\d+))\[", T10, re.M):
    SCANS[m.group(1)] = table(T10, m.group(1))
TX_64X64, TX_32X32, TX_16X64, TX_64X16 = TXSZ["TX_64X64"], TXSZ["TX_32X32"], TXSZ["TX_16X64"], TXSZ["TX_64X16"]
SIG_COEF_CONTEXTS = CONST["SIG_COEF_CONTEXTS"]
NUM_BASE_LEVELS, COEFF_BASE_RANGE = CONST["NUM_BASE_LEVELS"], CONST["COEFF_BASE_RANGE"]
check(CBPO == [26, 31, 36] and SIG_COEF_CONTEXTS == 42 and len(CBCO) == 19 * 25 and len(SIG_REF) == 30
      and len(MAG_REF) == 18 and len(ADJ) == 19, "the context tables parse to their declared shapes")
IDTX, V_DCT, H_DCT, V_ADST, H_ADST, V_FLIPADST, H_FLIPADST = 9, 10, 11, 12, 13, 14, 15


def get_tx_class(t):
    if t in (V_DCT, V_ADST, V_FLIPADST):
        return 2      # TX_CLASS_VERT
    if t in (H_DCT, H_ADST, H_FLIPADST):
        return 1      # TX_CLASS_HORIZ
    return 0          # TX_CLASS_2D


def size_name(s):
    return f"{TX_W[s]}x{TX_H[s]}"


def get_scan(s, t):
    """5.11.41 get_scan( txSz ) at PlaneTxType t"""
    if s == TX_16X64:
        return SCANS["Default_Scan_16x32"]
    if s == TX_64X16:
        return SCANS["Default_Scan_32x16"]
    if SQR_UP[s] == TX_64X64:
        return SCANS["Default_Scan_32x32"]
    if t == IDTX:
        return SCANS["Default_Scan_" + size_name(s)]
    if t in (V_DCT, V_ADST, V_FLIPADST):
        return SCANS["Mrow_Scan_" + size_name(s)]
    if t in (H_DCT, H_ADST, H_FLIPADST):
        return SCANS["Mcol_Scan_" + size_name(s)]
    return SCANS["Default_Scan_" + size_name(s)]


def coeff_base_ctx(s, t, pos, c, is_eob, quant):
    """8.3.2 get_coeff_base_ctx (coeff_base / coeff_base_eob); quant the levels as they stand (abs taken)"""
    adj = ADJ[s]
    bwl, width, height = TX_WL[adj], TX_W[adj], TX_H[adj]
    if is_eob:
        if c == 0:
            return SIG_COEF_CONTEXTS - 4
        if c <= (height << bwl) // 8:
            return SIG_COEF_CONTEXTS - 3
        if c <= (height << bwl) // 4:
            return SIG_COEF_CONTEXTS - 2
        return SIG_COEF_CONTEXTS - 1
    cls = get_tx_class(t)
    row = pos >> bwl
    col = pos - (row << bwl)
    mag = 0
    for idx in range(5):
        rr = row + SIG_REF[(cls * 5 + idx) * 2]
        rc = col + SIG_REF[(cls * 5 + idx) * 2 + 1]
        if rr >= 0 and rc >= 0 and rr < height and rc < width:
            mag += min(abs(quant[(rr << bwl) + rc]), 3)
    ctx = min((mag + 1) >> 1, 4)
    if cls == 0:
        if row == 0 and col == 0:
            return 0
        return ctx + CBCO[(s * 5 + min(row, 4)) * 5 + min(col, 4)]
    idx = row if cls == 2 else col
    return ctx + CBPO[min(idx, 2)]


def br_ctx(s, t, pos, quant):
    """8.3.2 coeff_br's context; quant the levels as they stand"""
    adj = ADJ[s]
    bwl, txw, txh = TX_WL[adj], TX_W[adj], TX_H[adj]
    row = pos >> bwl
    col = pos - (row << bwl)
    cls = get_tx_class(t)
    mag = 0
    for idx in range(3):
        rr = row + MAG_REF[(cls * 3 + idx) * 2]
        rc = col + MAG_REF[(cls * 3 + idx) * 2 + 1]
        if rr >= 0 and rc >= 0 and rr < txh and rc < (1 << bwl):
            mag += min(abs(quant[rr * txw + rc]), COEFF_BASE_RANGE + NUM_BASE_LEVELS + 1)
    mag = min((mag + 1) >> 1, 6)
    if pos == 0:
        return mag
    if cls == 0:
        return mag + 7 if (row < 2 and col < 2) else mag + 14
    if cls == 1:
        return mag + 7 if col == 0 else mag + 14
    return mag + 7 if row == 0 else mag + 14


def tx_size_ctx(s):
    return (SQR[s] + SQR_UP[s] + 1) >> 1


def dq_shift(s):
    """log2 dqDenom (7.12.3): 2 for TX_64X64 / 32X64 / 64X32, 1 for 32x32 / 16x32 / 32x16 / 16x64 / 64x16"""
    n = TX_W[s] * TX_H[s]
    return (n > 256) + (n > 1024)


# ---- libaom's cost tables from drishti's symbol costs (av1/encoder/rd.c av1_fill_coeff_costs' arithmetic) ----
LIT = 512    # av1_cost_literal( 1 )
GOLOMB_BITS_COST = [0, 512, 512 * 3, 512 * 3] + [512 * 5] * 4 + [512 * 7] * 8 + [512 * 9] * 16
GOLOMB_COST_DIFF = [0, 512, 512 * 2, 0, 512 * 2, 0, 0, 0, 512 * 2] + [0] * 7 + [512 * 2] + [0] * 15


class Costs:
    def __init__(self, cdfs):
        sc = rd_ref.sym_cost
        self.skip = [[sc(c, 2, k) for k in range(2)] for c in cdfs["skip"]]
        self.eobpt = [[sc(c, len(c), k) if k < len(c) else 0 for k in range(11)] for c in cdfs["eobpt"]]
        if len(self.eobpt) == 1:
            self.eobpt = self.eobpt * 2
        self.eobx = [[sc(c, 2, k) for k in range(2)] for c in cdfs["eobx"]]
        self.dcs = [[sc(c, 2, k) for k in range(2)] for c in cdfs["dcs"]]
        self.beob = [[sc(c, 3, k) for k in range(3)] for c in cdfs["beob"]]
        self.base = []
        for c in cdfs["base"]:
            b = [sc(c, 4, k) for k in range(4)]
            b += [0, b[1] + LIT - b[0], b[2] - b[1], b[3] - b[2]]
            self.base.append(b)
        self.br_rate = [[sc(c, 4, k) for k in range(4)] for c in cdfs["br"]]
        self.lps = []
        for br in self.br_rate:
            lps = [0] * 26
            prev, i = 0, 0
            while i < COEFF_BASE_RANGE:
                for j in range(3):
                    lps[i + j] = prev + br[j]
                prev += br[3]
                i += 3
            lps[i] = prev
            lps[13] = lps[0]
            for k in range(1, 13):
                lps[k + 13] = lps[k] - lps[k - 1]
            self.lps.append(lps)


def golomb_cost(a):
    if a >= 1 + NUM_BASE_LEVELS + COEFF_BASE_RANGE:
        r = a - COEFF_BASE_RANGE - NUM_BASE_LEVELS
        return LIT * (2 * r.bit_length() - 1)
    return 0


def br_cost(a, lps):
    return lps[min(a - 1 - NUM_BASE_LEVELS, COEFF_BASE_RANGE)] + golomb_cost(a)


def br_cost_with_diff(a, lps):
    base_range = min(a - 1 - NUM_BASE_LEVELS, COEFF_BASE_RANGE)
    golomb_bits, diff = 0, 0
    if a <= COEFF_BASE_RANGE + 1 + NUM_BASE_LEVELS:
        diff += lps[base_range + COEFF_BASE_RANGE + 1]
    if a >= COEFF_BASE_RANGE + 1 + NUM_BASE_LEVELS:
        r = a - COEFF_BASE_RANGE - NUM_BASE_LEVELS
        if r < 32:
            golomb_bits = GOLOMB_BITS_COST[r]
            diff += GOLOMB_COST_DIFF[r]
        else:
            golomb_bits = golomb_cost(a)
            diff += 1024 if (r & (r - 1)) == 0 else 0
    return lps[base_range] + golomb_bits, diff


def rdcost(rdmult, rate, dist):
    return ((rate * rdmult + 256) >> 9) + dist * 128


# ---- av1_optimize_txb, transcribed (spec layout: pos = row * tw + col) ----
class Block:
    pass


def optimize(b):
    """b: s, t, plane, inter, bd, rdmult, qdc, qac, skipctx, dcsctx, coeff[], q[] (levels, edited), costs. Returns
    (eob in, eob out, rate)."""
    s, t = b.s, b.t
    scan = get_scan(s, t)
    n = TX_W[ADJ[s]] * TX_H[ADJ[s]]
    eob = 0
    for i in range(n):
        if b.q[scan[i]] != 0:
            eob = i + 1
    eob_in = eob
    co = b.costs
    if eob == 0:
        return eob_in, 0, co.skip[b.skipctx][1]
    shift = dq_shift(s)
    cls = get_tx_class(t)
    ptype = 1 if b.plane > 0 else 0
    pm = 20 if ptype else (16 if b.inter else 17)
    rdm = (b.rdmult * 8 * (pm << (2 * (b.bd - 8))) + 16) >> 5
    adj = ADJ[s]
    bwl = TX_WL[adj]
    levels = [abs(v) for v in b.q]
    q = b.q

    def dqv(pos):
        return b.qac if pos else b.qdc

    def dq(pos, a):
        return (a * dqv(pos)) >> shift

    def sgn(v, sign):
        return -v if sign else v

    def ctx_lower(pos, si):
        return coeff_base_ctx(s, t, pos, si, 0, levels)

    def ctx_eob(si):
        return coeff_base_ctx(s, t, 0, si, 1, levels) - (SIG_COEF_CONTEXTS - 4)

    def brc_eob(pos):
        # libaom get_br_ctx_eob
        row = pos >> bwl
        col = pos - (row << bwl)
        if pos == 0:
            return 0
        if (cls == 0 and row < 2 and col < 2) or (cls == 1 and col == 0) or (cls == 2 and row == 0):
            return 7
        return 14

    def eob_cost(e):
        eob_pt = e if e <= 2 else (e - 1).bit_length() + 1
        cost = co.eobpt[0 if cls == 0 else 1][eob_pt - 1]
        if eob_pt >= 3:
            offset_bits = eob_pt - 2
            extra = e - ((1 << (eob_pt - 2)) + 1)
            bit = 1 if extra & (1 << (offset_bits - 1)) else 0
            cost += co.eobx[eob_pt - 3][bit]
            if offset_bits > 1:
                cost += LIT * (offset_bits - 1)
        return cost

    def cost_general(is_last, pos, a, sign, ctx):
        cost = co.beob[ctx][min(a, 3) - 1] if is_last else co.base[ctx][min(a, 3)]
        if a != 0:
            cost += co.dcs[b.dcsctx][sign] if pos == 0 else LIT
            if a > NUM_BASE_LEVELS:
                bc = brc_eob(pos) if is_last else br_ctx(s, t, pos, levels)
                cost += br_cost(a, co.lps[bc])
        return cost

    def ddiff(c, d):
        return d * (d - 2 * c) * (1 << (2 * shift))

    def setq(pos, v):
        q[pos] = v
        levels[pos] = min(abs(v), 127)

    st = {"rate": eob_cost(eob), "dist": 0, "eob": eob, "nz": []}

    def general(si, is_last, use_dist=True):
        pos = scan[si]
        qc = q[pos]
        ctx = ctx_eob(si) if is_last else ctx_lower(pos, si)
        if qc == 0:
            st["rate"] += co.base[ctx][0]
            return
        sign = 1 if qc < 0 else 0
        a = abs(qc)
        tqc = b.coeff[pos]
        dqc = sgn(dq(pos, a), sign)
        rate = cost_general(is_last, pos, a, sign, ctx)
        qc_low = dqc_low = 0
        if a == 1:
            rate_low = co.base[ctx][0]
        else:
            qc_low = sgn(a - 1, sign)
            dqc_low = sgn(dq(pos, a - 1), sign)
            rate_low = cost_general(is_last, pos, a - 1, sign, ctx)
        d0 = ddiff(tqc, dqc)
        dl = 0 if a == 1 else ddiff(tqc, dqc_low)
        if rdcost(rdm, rate_low, dl) < rdcost(rdm, rate, d0):
            setq(pos, qc_low)
            st["rate"] += rate_low
            if use_dist:
                st["dist"] += dl
        else:
            st["rate"] += rate
            if use_dist:
                st["dist"] += d0

    def eob_step(si):
        pos = scan[si]
        qc = q[pos]
        ctx = ctx_lower(pos, si)
        if qc == 0:
            st["rate"] += co.base[ctx][0]
            return
        sign = 1 if qc < 0 else 0
        a = abs(qc)
        tqc = b.coeff[pos]
        dqc = sgn(dq(pos, a), sign)
        a_low = qc_low = dqc_low = 0
        if a == 1:
            rate_low = co.base[ctx][0]
        else:
            a_low = a - 1
            qc_low = sgn(a_low, sign)
            dqc_low = sgn(dq(pos, a_low), sign)
            rate_low = cost_general(0, pos, a_low, sign, ctx)
        dist = ddiff(tqc, dqc)
        dist_low = 0 if a == 1 else ddiff(tqc, dqc_low)
        rate = cost_general(0, pos, a, sign, ctx)
        rd = rdcost(rdm, st["rate"] + rate, st["dist"] + dist)
        rd_low = rdcost(rdm, st["rate"] + rate_low, st["dist"] + dist_low)
        lower_new_eob = 0
        ctx_ne = ctx_eob(si)
        ne_cost = eob_cost(si + 1)
        rate_ne = ne_cost + cost_general(1, pos, a, sign, ctx_ne)
        dist_ne = dist
        rd_ne = rdcost(rdm, rate_ne, dist_ne)
        if a_low > 0:
            rate_nel = ne_cost + cost_general(1, pos, a_low, sign, ctx_ne)
            rd_nel = rdcost(rdm, rate_nel, dist_low)
            if rd_nel < rd_ne:
                lower_new_eob, rd_ne, rate_ne, dist_ne = 1, rd_nel, rate_nel, dist_low
        lower = 0
        if rd_low < rd:
            lower, rd, rate, dist = 1, rd_low, rate_low, dist_low
        if rd_ne < rd:
            for p2 in st["nz"]:
                setq(p2, 0)
            st["eob"] = si + 1
            st["nz"] = []
            st["rate"] = rate_ne
            st["dist"] = dist_ne
            lower = lower_new_eob
        else:
            st["rate"] += rate
            st["dist"] += dist
        if lower:
            setq(pos, qc_low)
        if q[pos]:
            st["nz"].append(pos)

    def simple(si):
        pos = scan[si]
        qc = q[pos]
        ctx = ctx_lower(pos, si)
        if qc == 0:
            st["rate"] += co.base[ctx][0]
            return
        a = abs(qc)
        at = abs(b.coeff[pos])
        ad = abs(dq(pos, a))
        if a == 1:
            rate = co.base[ctx][1] + LIT
            if ad < at:
                st["rate"] += rate
                return
            d0 = ad * (ad - 2 * at) * (1 << (2 * shift))
            rate_low = rate - co.base[ctx][5]
            if rdcost(rdm, rate_low, 0) < rdcost(rdm, rate, d0):
                setq(pos, 0)
                st["rate"] += rate_low
                return
            st["rate"] += rate
            return
        # get_two_coeff_cost_simple
        rate = co.base[ctx][min(a, 3)]
        diff = co.base[ctx][a + 4] if a <= 3 else 0
        rate += LIT
        if a > NUM_BASE_LEVELS:
            c2, d2 = br_cost_with_diff(a, co.lps[br_ctx(s, t, pos, levels)])
            rate += c2
            diff += d2
        rate_low = rate - diff
        if ad < at:
            st["rate"] += rate
            return
        adl = ((a - 1) * dqv(pos)) >> shift
        d0 = ad * (ad - 2 * at) * (1 << (2 * shift))
        dl = adl * (adl - 2 * at) * (1 << (2 * shift))
        if rdcost(rdm, rate_low, dl) < rdcost(rdm, rate, d0):
            sign = 1 if qc < 0 else 0
            setq(pos, sgn(a - 1, sign))
            st["rate"] += rate_low
            return
        st["rate"] += rate

    si = eob - 1
    pos = scan[si]
    a = abs(q[pos])
    st["nz"] = [pos]
    if a >= 2:
        general(si, True)
    else:
        sign = 1 if q[pos] < 0 else 0
        st["rate"] += cost_general(1, pos, 1, sign, ctx_eob(si))
        st["dist"] += ddiff(b.coeff[pos], sgn(dq(pos, 1), sign))
    si -= 1
    while si >= 0 and len(st["nz"]) <= 2:
        eob_step(si)
        si -= 1
    if si == -1 and len(st["nz"]) <= 2:
        rd = rdcost(rdm, st["rate"] + co.skip[b.skipctx][0], st["dist"])
        if rdcost(rdm, co.skip[b.skipctx][1], 0) < rd:
            for p2 in st["nz"]:
                q[p2] = 0
            st["rate"] = 0
            st["eob"] = 0
    while si >= 1:
        simple(si)
        si -= 1
    if si == 0:
        general(0, st["eob"] == 1, use_dist=False)
    rate = st["rate"] + (co.skip[b.skipctx][1] if st["eob"] == 0 else co.skip[b.skipctx][0])
    return eob_in, st["eob"], rate


# ---- the generator ----
class Rng:
    def __init__(self, seed):
        self.x = seed

    def next(self):
        self.x = (self.x * 1103515245 + 12345) & 0x7FFFFFFF
        return self.x >> 8


def gen_cdf(r, n):
    w = [1 + r.next() % 1000 for _ in range(n)]
    tot, acc, cdf = sum(w), 0, []
    for i in range(n):
        acc += w[i]
        cdf.append((32768 * acc) // tot)
    cdf[n - 1] = 32768
    return cdf


def quantize(c, step, shift, bd):
    """drishti's av1_quantize_coeff at factors 64 / 64 (src/av1_fquant.cyr's definition)"""
    st = max(step, 1)
    zb = rd_ref.round2(rd_ref.round2(64 * st, 7), shift)
    rnd = rd_ref.round2((64 * st) >> 7, shift)
    a = abs(c)
    if a < zb:
        return 0
    d = 1 << shift
    lev = min(((a + rnd) * d) // st, (((1 << (7 + bd)) * d) - 1) // st)
    return -lev if c < 0 else lev


def make_case(k):
    r = Rng(1000 + k)
    b = Block()
    b.s = r.next() % 19
    if SQR_UP[b.s] == TX_64X64:
        b.t = 0
    elif SQR_UP[b.s] == TX_32X32:
        b.t = (0, IDTX)[r.next() % 2]
    else:
        b.t = r.next() % 16
    b.plane = r.next() % 3
    b.inter = r.next() % 2
    b.bd = (8, 10, 12)[r.next() % 3]
    qi = 1 + r.next() % 255
    b.qindex = qi
    b.qdc = rd_ref.DC_Q[(b.bd - 8) >> 1][qi]
    b.qac = rd_ref.AC_Q[(b.bd - 8) >> 1][qi]
    b.rdmult = rd_ref.rdmult_int(b.bd, qi, kf=(b.inter == 0))
    b.skipctx = (r.next() % 7) if b.plane == 0 else 7 + r.next() % 6
    b.dcsctx = r.next() % 3
    b.mode = r.next() % 4
    tsc = tx_size_ctx(b.s)
    em = min(TX_WL[b.s], 5) + min(TX_HL[b.s], 5) - 4
    cdfs = {}
    cdfs["skip"] = [gen_cdf(r, 2) for _ in range(13)]
    cdfs["eobpt"] = [gen_cdf(r, em + 5) for _ in range(2 if em <= 4 else 1)]
    cdfs["eobx"] = [gen_cdf(r, 2) for _ in range(9)]
    cdfs["dcs"] = [gen_cdf(r, 2) for _ in range(3)]
    cdfs["beob"] = [gen_cdf(r, 3) for _ in range(4)]
    cdfs["base"] = [gen_cdf(r, 4) for _ in range(42)]
    cdfs["br"] = [gen_cdf(r, 4) for _ in range(21)]
    b.cdfs = cdfs
    b.tsc = tsc
    b.costs = Costs(cdfs)
    adj = ADJ[b.s]
    tw, th = TX_W[adj], TX_H[adj]
    shift = dq_shift(b.s)
    b.coeff, b.q = [], []
    for row in range(th):
        for col in range(tw):
            step = b.qac
            if row == 0 and col == 0:
                step = b.qdc * (1 + r.next() % 40)
            amp = step * (1 + r.next() % 8)
            if b.mode != 2:
                amp = amp // (1 + row + col)
            c = 0 if r.next() % 4 == 0 else (r.next() % (2 * amp + 1)) - amp
            s = b.qdc if (row == 0 and col == 0) else b.qac
            lev = quantize(c, s, shift, b.bd)
            if b.mode == 3:
                c = -((abs(lev) * s) >> shift) if lev < 0 else (lev * s) >> shift
                lev = quantize(c, s, shift, b.bd)
            b.coeff.append(c)
            b.q.append(lev)
    return b


def digest(levels):
    d = 0
    for i, v in enumerate(levels):
        d = (d * 31 + (v & 0xFFFF) + i) & 0xFFFFFFFF
    return d


CASES = 400


def emit():
    tot_rate, tot_dig, moved, lowered, skipped, nz_in, nz_out = 0, 0, 0, 0, 0, 0, 0
    rows = []
    for k in range(CASES):
        b = make_case(k)
        q_in = list(b.q)
        ei, eo, rate = optimize(b)
        dg = digest(b.q)
        tot_rate += rate
        tot_dig = (tot_dig * 1000003 + dg + eo) & 0xFFFFFFFF
        if eo != ei:
            moved += 1
        if eo == 0 and ei > 0:
            skipped += 1
        if any(abs(a) != abs(c) for a, c in zip(q_in, b.q)):
            lowered += 1
        nz_in += sum(1 for v in q_in if v)
        nz_out += sum(1 for v in b.q if v)
        rows.append((k, b.s, b.t, b.plane, b.inter, b.bd, b.qindex, ei, eo, rate, dg))
    print(f"# {CASES} cases: rate sum {tot_rate}, digest {tot_dig}; eob moved in {moved}, all_zero chosen in {skipped},"
          f" levels changed in {lowered}; nonzero levels {nz_in} -> {nz_out}")
    print("# k txSz type plane inter bd qindex eob_in eob_out rate digest")
    for row in rows[:24]:
        print("  ", *row)
    return tot_rate, tot_dig


def harness():
    lib = os.path.join(ROOT, "ref", "aom-build", "libaom.a")
    if not os.path.exists(lib):
        print("SKIP --libaom: ref/aom-build/libaom.a not built (ref/README.md)")
        return None
    exe = os.path.join(ROOT, "build", "trellis_libaom")
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    subprocess.run(["cc", "-O1", "-I", os.path.join(ROOT, "ref", "aom"), "-I", os.path.join(ROOT, "ref", "aom-build"),
                    os.path.join(HERE, "trellis_libaom.c"), lib, "-lm", "-lpthread", "-o", exe], check=True)
    return exe


def check_libaom(n):
    exe = harness()
    if exe is None:
        return
    reqs, cases = [], []
    seen = set()
    for k in range(n):
        b = make_case(k)
        cases.append(b)
        if (b.s, b.t) not in seen:
            seen.add((b.s, b.t))
            reqs.append(f"s {b.s} {b.t}")
        co = b.costs
        flat = [v for row in co.skip for v in row] + [v for row in co.beob for v in row]
        flat += [v for row in co.base for v in row[:4]] + [v for row in co.br_rate for v in row]
        flat += [v for row in co.dcs for v in row] + [v for row in co.eobx for v in row]
        flat += [v for row in co.eobpt for v in row]
        reqs.append(" ".join(str(v) for v in ["o", b.s, b.t, b.plane, b.inter, b.bd, b.rdmult, b.qdc, b.qac,
                                              b.skipctx, b.dcsctx] + b.coeff + b.q + flat))
    out = subprocess.run([exe], input="\n".join(reqs) + "\n", capture_output=True, text=True, check=True).stdout
    lines = out.split("\n")
    li = 0
    seen = set()
    stats = {"moved": 0, "skip": 0, "changed": 0}
    priced = []
    for b in cases:
        if (b.s, b.t) not in seen:
            seen.add((b.s, b.t))
            got = [int(v) for v in lines[li].split()]
            li += 1
            check(got == get_scan(b.s, b.t), f"the spec's scan for ({b.s}, {b.t}) is libaom's get_scan")
        got = [int(v) for v in lines[li].split()]
        li += 1
        q_in = list(b.q)
        ei, eo, rate = optimize(b)
        check(got[0] == ei, f"eob in: libaom {got[0]}, transcription {ei}")
        check(got[1] == eo, f"eob out: libaom {got[1]}, transcription {eo}")
        check(got[2] == rate, f"rate: libaom {got[2]}, transcription {rate} (size {b.s} type {b.t})")
        check(got[3:] == b.q, f"levels after the trellis (size {b.s} type {b.t} plane {b.plane})")
        stats["moved"] += eo != ei
        stats["skip"] += eo == 0
        stats["changed"] += q_in != b.q
        priced.append((b, rate))
    # the rate the trellis returns is the exact rate of the levels it leaves: libaom's own av1_cost_coeffs_txb of them
    reqs = []
    for b, _ in priced:
        co = b.costs
        flat = [v for row in co.skip for v in row] + [v for row in co.beob for v in row]
        flat += [v for row in co.base for v in row[:4]] + [v for row in co.br_rate for v in row]
        flat += [v for row in co.dcs for v in row] + [v for row in co.eobx for v in row]
        flat += [v for row in co.eobpt for v in row]
        reqs.append(" ".join(str(v) for v in ["c", b.s, b.t, b.plane, b.inter, b.bd, b.rdmult, b.qdc, b.qac,
                                              b.skipctx, b.dcsctx] + b.coeff + b.q + flat))
    out = subprocess.run([exe], input="\n".join(reqs) + "\n", capture_output=True, text=True, check=True).stdout
    for (b, rate), line in zip(priced, out.split("\n")):
        check(int(line.split()[2]) == rate, f"the trellis's rate {rate} is libaom's price of its levels "
              f"{line.split()[2]} (size {b.s} type {b.t})")
    check(stats["moved"] > n // 20 and stats["skip"] > 0 and stats["changed"] > n // 4,
          f"the cases exercise every path: {stats}")
    print(f"--libaom: {n} blocks, levels / eob / rate equal to libaom's av1_optimize_txb, the rate its "
          f"av1_cost_coeffs_txb of the levels; {len(seen)} scans equal to get_scan's; eob moved in {stats['moved']}, "
          f"all_zero in {stats['skip']}, levels changed in {stats['changed']}")


def main():
    args = sys.argv[1:]
    if "--libaom" in args:
        i = args.index("--libaom")
        n = int(args[i + 1]) if i + 1 < len(args) and args[i + 1].isdigit() else 3000
        check_libaom(n)
    if "--emit" in args or not args:
        emit()
    if FAILS:
        print(f"trellis_ref.py: {len(FAILS)} check(s) FAILED")
        sys.exit(1)
    print("trellis_ref.py: all checks hold")


if __name__ == "__main__":
    main()
