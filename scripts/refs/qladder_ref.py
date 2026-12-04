#!/usr/bin/env python3
"""qladder_ref.py — the frame-level qindex LADDER (0.8.10 bite 2): libaom's one-pass, no-lookahead AOM_Q rule for the
base_q_idx of each frame, around a constant-quality level cq. Every known answer tests/av1_enc_rc.tcyr asserts, and the
per-frame sequence `make conformance` holds an encoded stream's headers to.

The spec defines no encoder decision; this is libaom's, transcribed from ref/aom (av1/encoder/ratectrl.c):

  rc_pick_q_and_bounds_no_stats( ), rc_mode == AOM_Q, q = active_best_quality:
    frame_is_intra_only:                       qindex + av1_compute_qdelta( rc, q_val, q_val * 0.25, bd )
    a golden refresh (not an overlay):         ... q_val * 0.50   (an alt-ref refresh: 0.40 — drishti codes none)
    any other frame:                           ... q_val * delta_rate[ frame_number % FIXED_GF_INTERVAL ]
      delta_rate[ 8 ] = { 0.50, 1.0, 0.85, 1.0, 0.70, 1.0, 0.85, 1.0 }
    each AOMMAX( ..., best_quality ), then clamped to [ best_quality, worst_quality ] = [ 0, 255 ] by default.
  av1_compute_qdelta( rc, qstart, qtarget, bd ) = av1_find_qindex( qtarget ) - av1_find_qindex( qstart ), each a binary
    search over [ best_quality, worst_quality ] for the first qindex whose av1_convert_qindex_to_q is >= the target;
  av1_convert_qindex_to_q( i, bd ) = ac_quant( i, 0, bd ) / 4 (8-bit), / 16 (10-bit), / 64 (12-bit).

THE INTEGER FORM drishti computes (src/av1_rc.cyr). The AC table is strictly increasing (asserted below), so
find_qindex( q( cq ) ) is cq, and the ladder's qindex is find_qindex( q( cq ) * f ): with f = num / den, the smallest
i in [ 0, 255 ] with den * ac[ i ] >= num * ac[ cq ]. It is never below 0 (best_quality) and, f <= 1, never above cq.
ASSERTED equal to the double arithmetic above for every cq, every factor (0.40 included) and every bit depth: 4,608
cases, 0 differences.

The AC tables are read from LIBAOM's source (ac_qlookup_QTX, ac_qlookup_10_QTX, ac_qlookup_12_QTX in
av1/common/quant_common.c); drishti's are the spec's Ac_Qlookup (src/av1_quant.cyr), so the suite's agreement is a
cross-check of the two tables too.

Usage:
  python3 scripts/refs/qladder_ref.py              # the assertions, then the suite's known answers
  python3 scripts/refs/qladder_ref.py --seq CQ BD N   # the ladder's base_q_idx for pictures 0..N-1 (picture 0 the key
                                                      # frame), one line, space-separated: what make conformance expects
The source is ref/aom/av1/common/quant_common.c, relative to the repository root (--src PATH overrides it).
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_ac(path):
    src = open(path).read()

    def table(name):
        body = re.search(name + r'\[QINDEX_RANGE\] = \{(.*?)\};', src, re.S).group(1)
        v = [int(x) for x in re.findall(r'-?\d+', body)]
        assert len(v) == 256, (name, len(v))
        return v
    return {8: table('ac_qlookup_QTX'), 10: table('ac_qlookup_10_QTX'), 12: table('ac_qlookup_12_QTX')}


SCALE = {8: 4.0, 10: 16.0, 12: 64.0}
DELTA_RATE = [0.50, 1.0, 0.85, 1.0, 0.70, 1.0, 0.85, 1.0]
# the same factors as exact fractions (num, den): what drishti computes with
DELTA_RATE_INT = [(1, 2), (1, 1), (17, 20), (1, 1), (7, 10), (1, 1), (17, 20), (1, 1)]
KEY_INT = (1, 4)


def ladder_double(ac, cq, factor, bd, best=0, worst=255):
    """libaom's arithmetic, in IEEE doubles as libaom's."""
    def to_q(i):
        return ac[bd][i] / SCALE[bd]

    def find_qindex(q):
        lo, hi = best, worst
        while lo < hi:
            mid = (lo + hi) >> 1
            if to_q(mid) < q:
                lo = mid + 1
            else:
                hi = mid
        return lo
    q_val = to_q(cq)
    a = max(cq + find_qindex(q_val * factor) - find_qindex(q_val), best)
    return min(max(a, best), worst)


def scaled_int(ac, cq, num, den, bd):
    """drishti's: the smallest i with den * ac[ i ] >= num * ac[ cq ]."""
    i = 0
    while i < 255 and den * ac[bd][i] < num * ac[bd][cq]:
        i += 1
    return i


def ladder_int(ac, cq, bd, intra, k):
    num, den = KEY_INT if intra else DELTA_RATE_INT[k % 8]
    return scaled_int(ac, cq, num, den, bd)


def main():
    args = sys.argv[1:]
    path = os.path.join(ROOT, 'ref', 'aom', 'av1', 'common', 'quant_common.c')
    if '--src' in args:
        i = args.index('--src')
        path = args[i + 1]
        del args[i:i + 2]
    ac = load_ac(path)
    if args and args[0] == '--seq':
        cq, bd, n = int(args[1]), int(args[2]), int(args[3])
        assert 0 <= cq <= 255 and bd in (8, 10, 12) and n >= 1
        print(' '.join(str(ladder_int(ac, cq, bd, k == 0, k)) for k in range(n)))
        return

    # ---- the assertions ----
    for bd in (8, 10, 12):
        assert all(ac[bd][i] < ac[bd][i + 1] for i in range(255)), bd   # strictly increasing
    factors = [(0.25, 1, 4), (0.40, 2, 5), (0.50, 1, 2), (0.70, 7, 10), (0.85, 17, 20), (1.0, 1, 1)]
    bad = 0
    for bd in (8, 10, 12):
        for f, num, den in factors:
            for cq in range(256):
                a, b = ladder_double(ac, cq, f, bd), scaled_int(ac, cq, num, den, bd)
                if a != b:
                    bad += 1
                    print('DIFF bd', bd, 'factor', f, 'cq', cq, 'double', a, 'int', b)
    assert bad == 0, bad
    print('the integer form == libaom\'s doubles: %d cases, 0 differences' % (3 * len(factors) * 256))
    # the ladder's factors are libaom's delta_rate table and the key frame's 0.25, as fractions
    assert [n / d for n, d in DELTA_RATE_INT] == DELTA_RATE and KEY_INT[0] / KEY_INT[1] == 0.25
    for bd in (8, 10, 12):
        for cq in range(256):
            for k in range(1, 9):
                assert ladder_int(ac, cq, bd, 0, k) == ladder_double(ac, cq, DELTA_RATE[k % 8], bd)
            assert ladder_int(ac, cq, bd, 1, 0) == ladder_double(ac, cq, 0.25, bd)
            assert ladder_int(ac, cq, bd, 0, 3) == cq                   # factor 1: the level itself

    # ---- the known answers tests/av1_enc_rc.tcyr asserts ----
    # (1) per (bit depth, factor), a position-weighted digest over every cq: sum of ( cq + 1 ) * qindex( cq )
    used = [(1, 4), (1, 2), (7, 10), (17, 20), (1, 1)]
    print('\n(1) digests: sum over cq of ( cq + 1 ) * scaled( cq, num, den, bd )')
    for bd in (8, 10, 12):
        print('   bd %2d:' % bd, ', '.join('%d/%d %d' % (n, d, sum((cq + 1) * scaled_int(ac, cq, n, d, bd)
                                                                  for cq in range(256))) for n, d in used))
    # (2) the boundary: cases where den * ac[ i ] == num * ac[ cq ] exactly — there '>=' and '>' differ by one
    print('\n(2) equality cases (den * ac[ i ] == num * ac[ cq ]: the answer is i; with > it would be i + 1)')
    for bd in (8, 10, 12):
        for n, d in used[:-1]:
            eq = [(cq, i) for cq in range(256) for i in range(256) if d * ac[bd][i] == n * ac[bd][cq]]
            print('   bd %2d %2d/%-2d: %d cases; first five %s' % (bd, n, d, len(eq), eq[:5]))
    # (3) the ladder over 17 pictures at a few levels and depths
    print('\n(3) ladders, pictures 0..16 (0 the key frame)')
    for bd, cq in ((8, 0), (8, 8), (8, 120), (8, 255), (10, 100), (12, 60)):
        print('   bd %2d cq %3d:' % (bd, cq), ' '.join(str(ladder_int(ac, cq, bd, k == 0, k)) for k in range(17)))


if __name__ == '__main__':
    main()
