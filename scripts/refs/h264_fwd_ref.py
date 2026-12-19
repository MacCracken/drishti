#!/usr/bin/env -S python3 -I
"""H.264's forward transforms and quantiser (0.9.4 bite 2), the known answers tests/h264_ftx.tcyr holds
src/h264_ftx.cyr to.

The spec (ITU-T Rec. H.264 (06/2026)) defines only the DECODER's half: the scaling of 8.5.12.1 / 8.5.10 / 8.5.11 and
the inverse transforms. An encoder's transform and quantiser are its own choice, so nothing here can be read from the
spec; it is DERIVED from it. Everything below follows from three statements about the decoder, each taken from
scripts/refs/h264_intra_ref.py, the spec-literal port of that half:

  residual 4x4   r = ( Ti * d * Ti^T + 32 ) >> 6,      d = level * 16 * v( m, i, j ) * 2^( qP / 6 - 4 )   (8.5.12)
  luma DC        dcY = ( H * c * H ) * 16 * v( m, 0, 0 ) * 2^( qP / 6 - 6 )                              (8.5.10)
  chroma DC      dcC = ( ( H2 * c * H2 ) * 16 * v( m, 0, 0 ) * 2^( qP / 6 ) ) >> 5                       (8.5.11)

with m = qP % 6, v normAdjust4x4, Ti the inverse transform's matrix. --check proves, in exact fractions:
  1. the forward transform's matrix Cf is the inverse's up to a diagonal: Ti * diag( 1 / n ) * Cf = I, n = 4, 5, 4, 5
     where n_k = Cf's row k times Ti's column k. So with W = Cf * x * Cf^T, the level that gives x back is
         W_ij * 64 / ( n_i * n_j * v_ij * 2^( qP / 6 ) )                                                  (*)
  2. the same for the DC transforms: levels ( H W_D H ) / ( v * 2^( qP / 6 ) ) and 2 ( H2 W_D H2 ) / ( v * 2^( qP / 6 ) ).
The integer quantiser is (*) with its factor rounded to 15 bits:
     MF( m, i, j ) = Round( 2^21 / ( n_i * n_j * v( m, i, j ) ) )
     |level| = ( |W| * MF + f ) >> ( 15 + qP / 6 ),             f = ( round << ( 15 + qP / 6 ) ) >> 6
     luma DC:    ( |H W_D H| * MF( m, 0, 0 ) + f ) >> ( 17 + qP / 6 )
     chroma DC:  ( |H2 W_D H2| * MF( m, 0, 0 ) + f ) >> ( 16 + qP / 6 )
`round` the rounding offset in 1/64 of a step (32 rounds to nearest), f scaled to each shift likewise, and |level| at
most 2063 (below). 4. of --check: these MF are the table JM, x264 and openh264 print (13107, 5243, 8066, ...), which no
line here copies: the check names the 18 numbers once, as JM's lencod/src/q_matrix.c has them.

The cap: A.2.1 allows a Baseline stream level_prefix 15 at most, whose largest levelCode is 30 + 4095 (9.2.2.1 with
suffixLength 0 or 1; more with longer ones), so +-2063 is the largest magnitude every position of a block can code.

  --answers   the known answers, as Cyrius calls (tests/h264_ftx.tcyr)
  --check     the checks above, and the round trip's error at every QP
"""
import importlib.util
import os
import random
import sys
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('h264_intra_ref', os.path.join(HERE, 'h264_intra_ref.py'))
dec = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dec)

Cf = [[1, 1, 1, 1], [2, 1, -1, -2], [1, -1, -1, 1], [1, -2, 2, -1]]
H4 = [[1, 1, 1, 1], [1, 1, -1, -1], [1, -1, -1, 1], [1, -1, 1, -1]]
H2 = [[1, 1], [1, -1]]
CAP = 2063


def T(A):
    return [list(r) for r in zip(*A)]


def mul(A, B):
    return [[sum(a * b for a, b in zip(row, col)) for col in zip(*B)] for row in A]


def Ti():
    """The inverse transform's matrix, read off the port's transform4x4 with the spec's >> 1 as exact halves: what
    8-338 - 8-353 do to a unit vector."""
    half = Fraction(1, 2)
    out = [[None] * 4 for _ in range(4)]
    for k in range(4):
        d = [Fraction(int(i == k)) for i in range(4)]
        e0, e1 = d[0] + d[2], d[0] - d[2]
        e2, e3 = half * d[1] - d[3], d[1] + half * d[3]
        for i, v in enumerate((e0 + e3, e1 + e2, e1 - e2, e0 - e3)):
            out[i][k] = v
    return out


N = [sum(Cf[k][i] * Ti()[i][k] for i in range(4)) for k in range(4)]   # 4, 5, 4, 5


def MF(m, i, j):
    x = Fraction(1 << 21) / (N[i] * N[j] * dec.normAdjust4x4(m, i, j))
    return int(x + Fraction(1, 2))   # positive: round half up (no half occurs)


def fwd4x4(x):
    return mul(mul(Cf, x), T(Cf))


def quant(w, mf, qP, shift, rnd):
    sh = shift + qP // 6
    v = (abs(w) * mf + ((rnd << sh) >> 6)) >> sh
    v = min(v, CAP)
    return -v if w < 0 else v


def scan4x4(c):
    """Table 8-13 forward: the raster block in zig-zag order (the inverse of the port's inverse_scan4x4)."""
    idx = dec.inverse_scan4x4(list(range(16)))
    out = [0] * 16
    for i in range(4):
        for j in range(4):
            out[idx[i][j]] = c[i][j]
    return out


def block4x4(x, qP, rnd, keep_dc):
    """The 16 levels in zig-zag order (level 0 left 0, and the DC returned apart, when keep_dc)."""
    w = fwd4x4(x)
    c = [[quant(w[i][j], MF(qP % 6, i, j), qP, 15, rnd) for j in range(4)] for i in range(4)]
    dc = w[0][0]
    if keep_dc:
        c[0][0] = 0
    return scan4x4(c), dc


def luma_dc(wd, qP, rnd):
    y = mul(mul(H4, wd), H4)
    return scan4x4([[quant(y[i][j], MF(qP % 6, 0, 0), qP, 17, rnd) for j in range(4)] for i in range(4)])


def chroma_dc(wd, qP, rnd):
    y = mul(mul(H2, wd), H2)
    return [quant(y[i][j], MF(qP % 6, 0, 0), qP, 16, rnd) for i in range(2) for j in range(2)]


def check():
    ti = Ti()
    inv_n = [[Fraction(int(i == j), N[i]) for j in range(4)] for i in range(4)]
    eye = mul(mul(ti, inv_n), Cf)
    assert N == [4, 5, 4, 5], N
    assert eye == [[int(i == j) for j in range(4)] for i in range(4)], eye
    assert mul(H4, H4) == [[4 * int(i == j) for j in range(4)] for i in range(4)]
    assert mul(H2, H2) == [[2 * int(i == j) for j in range(2)] for i in range(2)]
    # the halves of the port's transform are the spec's: Ti agrees with transform4x4 on multiples of 4 (no shift loses)
    rng = random.Random(1)
    for _ in range(200):
        d = [[4 * rng.randint(-500, 500) for _ in range(4)] for _ in range(4)]
        want = mul(mul(ti, d), T(ti))
        got = dec.transform4x4([r[:] for r in d])
        assert got == [[int((v + 32)) >> 6 for v in r] for r in want]
    # JM's lencod/src/q_matrix.c quant_coef[ m ][ 0 ][ 0 ], [ 1 ][ 1 ], [ 0 ][ 1 ]
    jm = [(13107, 5243, 8066), (11916, 4660, 7490), (10082, 4194, 6554), (9362, 3647, 5825), (8192, 3355, 5243),
          (7282, 2893, 4559)]
    assert [(MF(m, 0, 0), MF(m, 1, 1), MF(m, 0, 1)) for m in range(6)] == jm
    # the round trip: worst sample error at each QP, rounding to nearest; a step is 0.625 * 2^( qP / 6 ) at m 0
    worst = []
    for qP in range(52):
        w = 0
        for _ in range(150):
            amp = rng.choice([4, 40, 255])
            x = [[rng.randint(-amp, amp) for _ in range(4)] for _ in range(4)]
            lv, _dc = block4x4(x, qP, 32, False)
            r = dec.residual4x4(lv, qP, False)
            w = max(w, max(abs(r[i][j] - x[i][j]) for i in range(4) for j in range(4)))
        worst.append(w)
    print('round trip, worst sample error at QP 0..51, rounding to nearest: %s' % worst)
    assert worst[0] <= 1 and worst[12] <= 5 and worst[51] <= 255
    # the DC paths: a flat 16x16 block and a flat chroma block come back within half a step
    for qP in range(52):
        for v in (-255, -100, -3, 0, 1, 7, 128, 255):
            wd = [[16 * v] * 4 for _ in range(4)]
            dcy = dec.luma_dc(dec.inverse_scan4x4(luma_dc(wd, qP, 32)), qP)
            got = (dcy[0][0] + 32) >> 6
            step = dec.normAdjust4x4(qP % 6, 0, 0) * 2 ** (qP // 6) / 16 / 16   # of the mean
            cap = CAP * dec.normAdjust4x4(qP % 6, 0, 0) * 2 ** (qP // 6) / 256
            if abs(v) < cap:
                assert abs(got - v) <= step / 2 + 1, (qP, v, got, step)
            cc = chroma_dc([[16 * v] * 2 for _ in range(2)], qP, 32)
            dcc = dec.chroma_dc([cc[:2], cc[2:]], qP)
            step = dec.normAdjust4x4(qP % 6, 0, 0) * 2 ** (qP // 6) / 128   # dcC = level * v * 2^( qP / 6 - 1 )
            got = (dcc[0][0] + 32) >> 6
            if abs(v) < CAP * step:
                assert abs(got - v) <= step / 2 + 1, (qP, v, got, step)
    print('every check holds')


def digest(vals):
    d = 0
    for k, v in enumerate(vals):
        d = (d * 31 + (v & 0xffffffff) + k) % (1 << 40)
    return d


def answers():
    rng = random.Random(0x264F)
    print('    # h264_fwd_ref.py --answers: ( seed, amplitude, qP, rounding/64 ) -> digests of the transform, the levels,')
    print('    # the levels without their DC, Intra16x16DCLevel and ChromaDCLevel')
    for k in range(156):
        qP = k % 52
        amp = [255, 255, 60, 8][k % 4]
        rnd = [32, 21, 11, 0, 63][k % 5]
        seed = rng.randint(1, (1 << 31) - 1)
        # the block, as the test makes it: an LCG's top bits, in [ -amp, amp ]
        s = seed
        vals = []
        for _ in range(16):
            s = (s * 1103515245 + 12345) & 0x7fffffff
            vals.append((s >> 8) % (2 * amp + 1) - amp)
        x = [vals[4 * i:4 * i + 4] for i in range(4)]
        w = fwd4x4(x)
        lv, _ = block4x4(x, qP, rnd, False)
        ac, dc = block4x4(x, qP, rnd, True)
        # the DC transforms over 16 (4) DC coefficients: 16 times a sample sum's range
        wd = [[16 * v for v in row] for row in x]
        ydc = luma_dc(wd, qP, rnd)
        cdc = chroma_dc([wd[0][:2], wd[1][:2]], qP, rnd)
        flat = [v for row in w for v in row]
        print('    kat(%d, %d, %d, %d, %d, %d, %d, %d, %d);' % (
            seed, amp, qP, rnd, digest(flat), digest(lv), digest(ac), digest(ydc), digest(cdc)))


if __name__ == '__main__':
    if '--answers' in sys.argv:
        answers()
    else:
        check()
