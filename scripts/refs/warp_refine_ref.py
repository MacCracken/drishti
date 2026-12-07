#!/usr/bin/env python3
"""warp_refine_ref.py — a local warp's NEWMV refinement (0.8.10 bite 11): libaom's av1_refine_warped_mv, held to libaom.

The spec decides no motion vector. With AV1ENC_DECIDE_WARP_REFINE, drishti moves a NEWMV candidate's vector as
libaom's good quality does before trying its local warp (av1/encoder/rdopt.c motion_mode_rd -> av1/encoder/mcomp.c
av1_refine_warped_mv at WARP_SEARCH_DIAMOND, warp_search_iters 8). Three parts of that are drishti's transcription
and are checked here, each against libaom's own code:

  THE SEARCH   av1_refine_warped_mv's loop: from the start vector, each step to the cheapest of the diamond's four
               neighbours (one eighth sample apart with allow_high_precision_mv, else two) that is strictly cheaper
               than where the search stands, a neighbour the last step already weighed skipped (neighbor_mask), at
               most 8 steps, a neighbour weighed only inside the subpel limits and only where its warp model fits
               (av1_find_projection succeeding). The weights are the case's table: drishti's av1_enc_wr_search runs
               on it through its test switch (Av1_Enc_Wr_Tbl), libaom's loop through stubs of compute_motion_cost and
               av1_find_projection that read the same table.
  THE VARIANCE aom_variance<W>x<H>_c and aom_highbd_{10,12}_variance<W>x<H>_c over every block size a local warp
               takes (both sides at least 8): the sum of squared differences and the sum of differences (Round2 by 4
               and 2 at 10 bits, 8 and 4 at 12), sse - sum^2 / (W H), at least 0. drishti's av1_enc_wr_variance.
  THE LIMITS   av1_set_mv_limits (whole samples, at the border av1_get_enc_border_size gives: the superblock width
               + 32) then av1_set_subpel_mv_search_range (eighth samples, MAX_FULL_PEL_VAL around the predictor,
               MV_LOW + 1 .. MV_UPP - 1, which bind only above 2048 samples: a second batch draws frames to 6000).
               drishti's av1_enc_wr_limits_at.
  THE RATE     mv_err_cost at MV_COST_ENTROPY: Round2( cost error_per_bit, RDDIV_BITS + AV1_PROB_COST_SHIFT -
               RD_EPB_SHIFT + PIXEL_TRANSFORM_ERROR_SCALE ), error_per_bit av1_set_error_per_bit's Max( rdmult >> 6,
               1 ). drishti's av1_enc_wr_mv_cost, whose cost is the estimator's rate of the difference.

Usage:
  scripts/refs/warp_refine_ref.py            the cases' totals and the first ones, as tests/av1_enc_wr.tcyr pins them
  scripts/refs/warp_refine_ref.py --libaom   also compile scripts/refs/warp_refine_libaom.c against ref/aom (the
                                             search loop's text extracted from av1/encoder/mcomp.c, the variance
                                             functions from ref/aom-build/libaom.a, the limits from mcomp.h) and hold
                                             every case to it; exit 1 on any difference

THE GENERATOR (tests/av1_enc_wr.tcyr draws the same cases): X = (X * 1103515245 + 12345) & 0x7FFFFFFF, a draw X >> 8.
  search case (seed 11, 3000 cases), draws in this order:
    hp = d % 2; kind = d % 4; inv = 3 for kinds 0..2, 15 for kind 3 (percent);
    r0 = (d % 2000) - 1000, c0 = (d % 2000) - 1000, each made even (v - (v & 1)) without hp;
    tight = d % 2; with tight the limits are r0 - d % 12, r0 + d % 12, c0 - d % 12, c0 + d % 12, else r0 -/+ 1000 and
    c0 -/+ 1000; for kind 1 and 3 a bowl centre by = (d % 17) - 8, bx = (d % 17) - 8;
    then the 21 x 21 table (rad 10) row-major, each entry: invalid when d % 100 < inv (the centre never), and its
    value — kind 0: d % 4096; kind 1 and 3: 40 ((dy - by)^2 + (dx - bx)^2) + d % 64; kind 2: (d % 4) 100 — drawn
    whether or not the entry is invalid (the invalid draw first).
  variance case (seed 23, 600 cases): size = d % 17 (WR_SIZES), bd = 8 + 2 (d % 3), kind = d % 3; then per sample
    row-major s = d % (1 << bd) and p: kind 0 d % (1 << bd), kind 1 Clip( s + (d % 33) - 16 ), kind 2 s + (d % 3) - 1
    clipped — the source s and the prediction p.
  limits case (seed 37, 2000 cases): mi_rows = 2 + 2 (d % 100), mi_cols = 2 + 2 (d % 100), sb128 = d % 2, bsize =
    WR_BSIZES[ d % 17 ], r = d % mi_rows, c = d % mi_cols, pr = (d % 40000) - 20000, pc likewise; the large-frame
    batch (seed 43, 500 cases) the same with mi_rows = 2 + 2 (d % 1500), mi_cols likewise.
  rate case (seed 41, 2000 cases): small = d % 8 == 0; bits = d % 40000; rdmult = 1 + d % 200 when small, else
    1 + d % 8000000.
  the clamp case (no draw): a 12-bit 8x8 block whose prediction is the source - 20 on its first 25 samples and - 19
    on the rest (source 2048): sse rounds to 94 and the sum to -78, so sse - sum^2 / 64 is -1, which libaom clamps to 0.
"""
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
J_MAX = 1 << 62

# the block sizes a local warp takes (both sides at least 8), as (w, h) and as the spec's BLOCK_* number
WR_SIZES = [(8, 8), (8, 16), (16, 8), (16, 16), (16, 32), (32, 16), (32, 32), (32, 64), (64, 32), (64, 64),
            (64, 128), (128, 64), (128, 128), (8, 32), (32, 8), (16, 64), (64, 16)]
WR_BSIZES = [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 18, 19, 20, 21]

# warp_search_info[ WARP_SEARCH_DIAMOND ] (av1/encoder/mcomp.c): (row, col) steps, and the neighbour masks
DIA = [(0, -1), (1, 0), (0, 1), (-1, 0)]
DIA_MASK = [0b1011, 0b0111, 0b1110, 0b1101]


class Gen:
    def __init__(self, seed):
        self.x = seed

    def d(self):
        self.x = (self.x * 1103515245 + 12345) & 0x7FFFFFFF
        return self.x >> 8


def search_cases(n=3000):
    g = Gen(11)
    out = []
    for _ in range(n):
        hp = g.d() % 2
        kind = g.d() % 4
        inv = 15 if kind == 3 else 3
        r0 = (g.d() % 2000) - 1000
        c0 = (g.d() % 2000) - 1000
        if not hp:
            r0 -= r0 & 1
            c0 -= c0 & 1
        tight = g.d() % 2
        if tight:
            lim = (r0 - g.d() % 12, r0 + g.d() % 12, c0 - g.d() % 12, c0 + g.d() % 12)
        else:
            lim = (r0 - 1000, r0 + 1000, c0 - 1000, c0 + 1000)
        by = bx = 0
        if kind in (1, 3):
            by = (g.d() % 17) - 8
            bx = (g.d() % 17) - 8
        tbl = []
        for dy in range(-10, 11):
            for dx in range(-10, 11):
                bad = (g.d() % 100) < inv
                if kind == 0:
                    v = g.d() % 4096
                elif kind == 2:
                    v = (g.d() % 4) * 100
                else:
                    v = 40 * ((dy - by) ** 2 + (dx - bx) ** 2) + g.d() % 64
                if bad and not (dy == 0 and dx == 0):
                    v = J_MAX
                tbl.append(v)
        out.append((hp, r0, c0, lim, tbl))
    return out


def weigh(case, mr, mc):
    hp, r0, c0, lim, tbl = case
    dy, dx = mr - r0 + 10, mc - c0 + 10
    if not (0 <= dy < 21 and 0 <= dx < 21):
        return J_MAX
    return tbl[dy * 21 + dx]


def search(case):
    """av1_refine_warped_mv's loop over the case's table: (end row, end col, weight, vectors weighed)."""
    hp, r0, c0, lim, tbl = case
    step = 1 if hp else 2
    br, bc = r0, c0
    best = weigh(case, br, bc)
    evals = 1
    valid = 0b1111
    for _ in range(8):
        bk = -1
        for k in range(4):
            if not valid & (1 << k):
                continue
            tr, tc = br + DIA[k][0] * step, bc + DIA[k][1] * step
            if lim[0] <= tr <= lim[1] and lim[2] <= tc <= lim[3]:
                j = weigh(case, tr, tc)
                evals += 1
                if j < best:
                    best, bk = j, k
        if bk < 0:
            break
        br, bc = br + DIA[bk][0] * step, bc + DIA[bk][1] * step
        valid = DIA_MASK[bk]
    return br, bc, best, evals


def variance_cases(n=600):
    g = Gen(23)
    out = []
    for _ in range(n):
        w, h = WR_SIZES[g.d() % 17]
        bd = 8 + 2 * (g.d() % 3)
        kind = g.d() % 3
        top = (1 << bd) - 1
        s, p = [], []
        for _ in range(w * h):
            sv = g.d() % (1 << bd)
            if kind == 0:
                pv = g.d() % (1 << bd)
            elif kind == 1:
                pv = min(top, max(0, sv + (g.d() % 33) - 16))
            else:
                pv = min(top, max(0, sv + (g.d() % 3) - 1))
            s.append(sv)
            p.append(pv)
        out.append((w, h, bd, s, p))
    return out


def variance(case):
    """libaom's aom_[highbd_<bd>_]variance<W>x<H>_c of the prediction against the source."""
    w, h, bd, s, p = case
    sse = sum((b - a) ** 2 for a, b in zip(s, p))
    tot = sum(b - a for a, b in zip(s, p))
    if bd == 10:
        sse, tot = (sse + 8) >> 4, (tot + 2) >> 2
    elif bd == 12:
        sse, tot = (sse + 128) >> 8, (tot + 8) >> 4
    v = sse - (tot * tot) // (w * h)
    return max(v, 0)


def limits_cases(n=2000, seed=37, span=100):
    g = Gen(seed)
    out = []
    for _ in range(n):
        mi_rows = 2 + 2 * (g.d() % span)
        mi_cols = 2 + 2 * (g.d() % span)
        sb128 = g.d() % 2
        k = g.d() % 17
        r = g.d() % mi_rows
        c = g.d() % mi_cols
        pr = (g.d() % 40000) - 20000
        pc = (g.d() % 40000) - 20000
        out.append((mi_rows, mi_cols, sb128, k, r, c, pr, pc))
    return out


def limits(case):
    """av1_set_mv_limits then av1_set_subpel_mv_search_range: (row_min, row_max, col_min, col_max)."""
    mi_rows, mi_cols, sb128, k, r, c, pr, pc = case
    w, h = WR_SIZES[k]
    border = (128 if sb128 else 64) + 32
    bh4, bw4 = h // 4, w // 4
    rmin = max(-(r * 4 + border - 8), -((r + bh4) * 4 + 8))
    rmax = min((mi_rows - r - bh4) * 4 + border - 8, (mi_rows - r) * 4 + 8)
    cmin = max(-(c * 4 + border - 8), -((c + bw4) * 4 + 8))
    cmax = min((mi_cols - c - bw4) * 4 + border - 8, (mi_cols - c) * 4 + 8)
    max_mv = 1023 * 8
    minc, maxc = max(cmin * 8, pc - max_mv), min(cmax * 8, pc + max_mv)
    minr, maxr = max(rmin * 8, pr - max_mv), min(rmax * 8, pr + max_mv)
    maxc, maxr = max(minc, maxc), max(minr, maxr)
    return max(-16383, minr), min(16383, maxr), max(-16383, minc), min(16383, maxc)


def rate_cases(n=2000):
    g = Gen(41)
    out = []
    for _ in range(n):
        small = g.d() % 8 == 0
        bits = g.d() % 40000
        rdmult = 1 + (g.d() % 200 if small else g.d() % 8000000)
        out.append((bits, rdmult))
    return out


def rate(case):
    """mv_err_cost at MV_COST_ENTROPY for a difference whose rate is bits."""
    bits, rdmult = case
    epb = max(rdmult >> 6, 1)
    return (bits * epb + (1 << 13)) >> 14


def clamp_case():
    s = [2048] * 64
    p = [2048 - 20] * 25 + [2048 - 19] * 39
    return (8, 8, 12, s, p)


def totals():
    sc = search_cases()
    res = [search(c) for c in sc]
    moved = sum(1 for c, r in zip(sc, res) if (r[0], r[1]) != (c[1], c[2]))
    t = {
        "search": len(sc),
        "search moved": moved,
        "search drow sum": sum(r[0] - c[1] for c, r in zip(sc, res)),
        "search dcol sum": sum(r[1] - c[2] for c, r in zip(sc, res)),
        "search |d| sum": sum(abs(r[0] - c[1]) + abs(r[1] - c[2]) for c, r in zip(sc, res)),
        "search weight sum": sum(r[2] for r in res),
        "search evals sum": sum(r[3] for r in res),
    }
    vc = variance_cases()
    vs = [variance(c) for c in vc]
    t["variance"] = len(vc)
    t["variance sum"] = sum(vs)
    t["variance weighted"] = sum((i + 1) * v for i, v in enumerate(vs)) % (1 << 61)
    lc = limits_cases()
    ls = [limits(c) for c in lc]
    t["limits"] = len(lc)
    t["limits sums"] = tuple(sum(x[i] for x in ls) for i in range(4))
    t["limits weighted"] = sum((i + 1) * (x[0] + 3 * x[1] + 5 * x[2] + 7 * x[3]) for i, x in enumerate(ls))
    lb = limits_cases(500, 43, 1500)
    lbs = [limits(c) for c in lb]
    t["limits big"] = len(lb)
    t["limits big sums"] = tuple(sum(x[i] for x in lbs) for i in range(4))
    t["limits big weighted"] = sum((i + 1) * (x[0] + 3 * x[1] + 5 * x[2] + 7 * x[3]) for i, x in enumerate(lbs))
    t["limits big at MV_UPP - 1"] = sum(1 for x in lbs if x[1] == 16383 or x[3] == 16383)
    rc = rate_cases()
    rs = [rate(c) for c in rc]
    t["rate"] = len(rc)
    t["rate sum"] = sum(rs)
    t["rate weighted"] = sum((i + 1) * v for i, v in enumerate(rs))
    t["clamp"] = variance(clamp_case())
    return t, sc, res, vc + [clamp_case()], vs + [variance(clamp_case())], lc + lb, ls + lbs, rc, rs


def libaom(sc, res, vc, vs, lc, ls, rc, rs):
    mcomp = os.path.join(ROOT, "ref", "aom", "av1", "encoder", "mcomp.c")
    lib = os.path.join(ROOT, "ref", "aom-build", "libaom.a")
    if not (os.path.exists(mcomp) and os.path.exists(lib)):
        print("SKIP --libaom: ref/aom and ref/aom-build/libaom.a not built (ref/README.md)")
        return 2
    src = open(mcomp).read()
    a = src.find("#define NEIGHBOR_MASK_DIA(")
    b = src.find("unsigned int av1_refine_warped_mv(")
    e = src.find("\n}\n", b)
    if a < 0 or b < 0 or e < 0 or b < a:
        sys.exit("warp_refine_ref.py: av1_refine_warped_mv not found in ref/aom/av1/encoder/mcomp.c")
    build = os.path.join(ROOT, "build")
    os.makedirs(build, exist_ok=True)
    inc = os.path.join(build, "warp_refine_extract.inc")
    # mv_err_cost and what it calls (mv_cost, the lambdas, PIXEL_TRANSFORM_ERROR_SCALE), av1_mv_bit_cost renamed
    ra = src.find("#define SSE_LAMBDA_LOWRES")
    rb = src.find("static inline int mv_err_cost(")
    re_ = src.find("\n}\n", rb)
    if ra < 0 or rb < 0 or re_ < 0 or rb < ra:
        sys.exit("warp_refine_ref.py: mv_err_cost not found in ref/aom/av1/encoder/mcomp.c")
    open(inc, "w").write(src[a:e + 3] + "\n#define av1_mv_bit_cost wr_mv_bit_cost\n" + src[ra:re_ + 3]
                         + "#undef av1_mv_bit_cost\n")
    exe = os.path.join(build, "warp_refine_libaom")
    subprocess.run(["cc", "-O1", "-I", os.path.join(ROOT, "ref", "aom"), "-I", os.path.join(ROOT, "ref", "aom-build"),
                    f'-DWR_EXTRACT="{inc}"', os.path.join(ROOT, "scripts", "refs", "warp_refine_libaom.c"), lib,
                    "-lm", "-lpthread", "-o", exe], check=True)
    reqs = []
    for c in sc:
        hp, r0, c0, lim, tbl = c
        valid = [0 if v == J_MAX else 1 for v in tbl]
        vals = [0 if v == J_MAX else v for v in tbl]
        reqs.append("s %d %d %d %d %d %d %d %s %s" % (hp, r0, c0, *lim, " ".join(map(str, valid)),
                                                     " ".join(map(str, vals))))
    for c in vc:
        w, h, bd, s, p = c
        reqs.append("v %d %d %d %s %s" % (w, h, bd, " ".join(map(str, s)), " ".join(map(str, p))))
    for c in lc:
        mi_rows, mi_cols, sb128, k, r, cc, pr, pc = c
        w, h = WR_SIZES[k]
        reqs.append("l %d %d %d %d %d %d %d %d %d" % (mi_rows, mi_cols, sb128, w, h, r, cc, pr, pc))
    for c in rc:
        reqs.append("c %d %d" % c)
    out = subprocess.run([exe], input="\n".join(reqs) + "\n", capture_output=True, text=True, check=True).stdout
    lines = out.split("\n")
    bad = 0
    i = 0
    for c, r in zip(sc, res):
        got = tuple(int(x) for x in lines[i].split())
        i += 1
        want = (r[0], r[1], r[2])
        if got != want:
            bad += 1
            if bad <= 5:
                print("search DIFF", c[:4], "libaom", got, "transcription", want)
    for c, v in zip(vc, vs):
        got = int(lines[i])
        i += 1
        if got != v:
            bad += 1
            if bad <= 10:
                print("variance DIFF", c[:3], "libaom", got, "transcription", v)
    for c, x in zip(lc, ls):
        got = tuple(int(y) for y in lines[i].split())
        i += 1
        if got != x:
            bad += 1
            if bad <= 15:
                print("limits DIFF", c, "libaom", got, "transcription", x)
    for c, x in zip(rc, rs):
        got = int(lines[i])
        i += 1
        if got != x:
            bad += 1
            if bad <= 20:
                print("rate DIFF", c, "libaom", got, "transcription", x)
    print(f"libaom: {len(sc)} searches, {len(vc)} variances, {len(lc)} limits, {len(rc)} rates; {bad} differ")
    return 1 if bad else 0


def main():
    t, sc, res, vc, vs, lc, ls, rc, rs = totals()
    for k, v in t.items():
        print(f"{k}: {v}")
    print("first searches (end row - r0, end col - c0, weight, evals):")
    for c, r in list(zip(sc, res))[:16]:
        print(f"  {r[0] - c[1]} {r[1] - c[2]} {r[2]} {r[3]}")
    print("first variances:", " ".join(map(str, vs[:16])))
    print("first limits:", " ".join("%d %d %d %d" % x for x in ls[:4]))
    print("first rates:", " ".join(map(str, rs[:8])))
    if "--libaom" in sys.argv:
        return libaom(sc, res, vc, vs, lc, ls, rc, rs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
