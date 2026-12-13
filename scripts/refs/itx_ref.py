#!/usr/bin/env python3
"""itx_ref.py — a spec-literal port of the 2D inverse transform (AV1 spec 7.13.2 1D transforms, 7.13.3 the 2D
process; 08.decoding.process.md "Inverse transform process"), transcribed from the spec text, never from the Cyrius.

It prints the known answers tests/av1_itx.tcyr test_itx_2d_ref asserts on av1_inverse_transform_2d: every transform
size (19) with every transform type the spec defines for it (a DCT at 4..64 samples a side, an ADST at 4..16, an
identity at 4..32), at 8, 10 and 12 bits, and the lossless Walsh-Hadamard at 4x4. The coefficients come from
coef(seed, i, j, bd, tw) below, which the suite computes the same way: sparse, signed, with whole rows of zeros (the
row pass's shortcut) and a row whose only nonzero coefficient is the last one read (tw - 1). Each output block is
reduced to sum over the block of ((i * w + j) % 251 + 1) * Residual[i][j].

  python3 scripts/refs/itx_ref.py            # one line per case: tx_size tx_type bd lossless digest
"""
import sys

COS128_LOOKUP = [
    4096, 4095, 4091, 4085, 4076, 4065, 4052, 4036, 4017, 3996, 3973, 3948, 3920, 3889, 3857, 3822,
    3784, 3745, 3703, 3659, 3612, 3564, 3513, 3461, 3406, 3349, 3290, 3229, 3166, 3102, 3035, 2967,
    2896, 2824, 2751, 2675, 2598, 2520, 2440, 2359, 2276, 2191, 2106, 2019, 1931, 1842, 1751, 1660,
    1567, 1474, 1380, 1285, 1189, 1092, 995, 897, 799, 700, 601, 501, 401, 301, 201, 101, 0,
]
SINPI_1_9, SINPI_2_9, SINPI_3_9, SINPI_4_9 = 1321, 2482, 3344, 3803
TX_WIDTH_LOG2 = [2, 3, 4, 5, 6, 2, 3, 3, 4, 4, 5, 5, 6, 2, 4, 3, 5, 4, 6]
TX_HEIGHT_LOG2 = [2, 3, 4, 5, 6, 3, 2, 4, 3, 5, 4, 6, 5, 4, 2, 5, 3, 6, 4]
TRANSFORM_ROW_SHIFT = [0, 1, 2, 2, 2, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2]
(DCT_DCT, ADST_DCT, DCT_ADST, ADST_ADST, FLIPADST_DCT, DCT_FLIPADST, FLIPADST_FLIPADST, ADST_FLIPADST,
 FLIPADST_ADST, IDTX, V_DCT, H_DCT, V_ADST, H_ADST, V_FLIPADST, H_FLIPADST) = range(16)
ROW_DCT = (DCT_DCT, ADST_DCT, FLIPADST_DCT, H_DCT)
ROW_ADST = (DCT_ADST, ADST_ADST, DCT_FLIPADST, FLIPADST_FLIPADST, ADST_FLIPADST, FLIPADST_ADST, H_ADST, H_FLIPADST)
COL_DCT = (DCT_DCT, DCT_ADST, DCT_FLIPADST, V_DCT)
COL_ADST = (ADST_DCT, ADST_ADST, FLIPADST_DCT, FLIPADST_FLIPADST, ADST_FLIPADST, FLIPADST_ADST, V_ADST, V_FLIPADST)


def round2(x, n):
    return x if n == 0 else (x + (1 << (n - 1))) >> n          # Python's >> floors, the spec's arithmetic shift


def clip3(lo, hi, v):
    return lo if v < lo else (hi if v > hi else v)


def brev(num_bits, x):
    t = 0
    for i in range(num_bits):
        bit = (x >> i) & 1
        t += bit << (num_bits - 1 - i)
    return t


def cos128(angle):
    a2 = angle & 255
    if a2 <= 64:
        return COS128_LOOKUP[a2]
    if a2 <= 128:
        return COS128_LOOKUP[128 - a2] * -1
    if a2 <= 192:
        return COS128_LOOKUP[a2 - 128] * -1
    return COS128_LOOKUP[256 - a2]


def sin128(angle):
    return cos128(angle - 64)


def B(T, a, b, angle, flip):
    x = T[a] * cos128(angle) - T[b] * sin128(angle)
    y = T[a] * sin128(angle) + T[b] * cos128(angle)
    T[a] = round2(x, 12)
    T[b] = round2(y, 12)
    if flip:
        T[a], T[b] = T[b], T[a]


def H(T, a, b, flip, r):
    if flip:
        a, b = b, a
    x, y = T[a], T[b]
    T[a] = clip3(-(1 << (r - 1)), (1 << (r - 1)) - 1, x + y)
    T[b] = clip3(-(1 << (r - 1)), (1 << (r - 1)) - 1, x - y)


def idct_permute(T, n):
    c = T[:]
    for i in range(1 << n):
        T[i] = c[brev(n, i)]


def idct(T, n, r):
    idct_permute(T, n)
    if n == 6:
        for i in range(16):
            B(T, 32 + i, 63 - i, 63 - 4 * brev(4, i), 0)
    if n >= 5:
        for i in range(8):
            B(T, 16 + i, 31 - i, 6 + (brev(3, 7 - i) << 3), 0)
    if n == 6:
        for i in range(16):
            H(T, 32 + i * 2, 33 + i * 2, i & 1, r)
    if n >= 4:
        for i in range(4):
            B(T, 8 + i, 15 - i, 12 + (brev(2, 3 - i) << 4), 0)
    if n >= 5:
        for i in range(8):
            H(T, 16 + 2 * i, 17 + 2 * i, i & 1, r)
    if n == 6:
        for i in range(4):
            for j in range(2):
                B(T, 62 - i * 4 - j, 33 + i * 4 + j, 60 - 16 * brev(2, i) + 64 * j, 1)
    if n >= 3:
        for i in range(2):
            B(T, 4 + i, 7 - i, 56 - 32 * i, 0)
    if n >= 4:
        for i in range(4):
            H(T, 8 + 2 * i, 9 + 2 * i, i & 1, r)
    if n >= 5:
        for i in range(2):
            for j in range(2):
                B(T, 30 - 4 * i - j, 17 + 4 * i + j, 24 + (j << 6) + ((1 - i) << 5), 1)
    if n == 6:
        for i in range(8):
            for j in range(2):
                H(T, 32 + i * 4 + j, 35 + i * 4 - j, i & 1, r)
    for i in range(2):
        B(T, 2 * i, 2 * i + 1, 32 + 16 * i, 1 - i)
    if n >= 3:
        for i in range(2):
            H(T, 4 + 2 * i, 5 + 2 * i, i, r)
    if n >= 4:
        for i in range(2):
            B(T, 14 - i, 9 + i, 48 + 64 * i, 1)
    if n >= 5:
        for i in range(4):
            for j in range(2):
                H(T, 16 + 4 * i + j, 19 + 4 * i - j, i & 1, r)
    if n == 6:
        for i in range(2):
            for j in range(4):
                B(T, 61 - i * 8 - j, 34 + i * 8 + j, 56 - i * 32 + (j >> 1) * 64, 1)
    for i in range(2):
        H(T, i, 3 - i, 0, r)
    if n >= 3:
        B(T, 6, 5, 32, 1)
    if n >= 4:
        for i in range(2):
            for j in range(2):
                H(T, 8 + 4 * i + j, 11 + 4 * i - j, i, r)
    if n >= 5:
        for i in range(4):
            B(T, 29 - i, 18 + i, 48 + (i >> 1) * 64, 1)
    if n == 6:
        for i in range(4):
            for j in range(4):
                H(T, 32 + 8 * i + j, 39 + 8 * i - j, i & 1, r)
    if n >= 3:
        for i in range(4):
            H(T, i, 7 - i, 0, r)
    if n >= 4:
        for i in range(2):
            B(T, 13 - i, 10 + i, 32, 1)
    if n >= 5:
        for i in range(2):
            for j in range(4):
                H(T, 16 + i * 8 + j, 23 + i * 8 - j, i, r)
    if n == 6:
        for i in range(8):
            B(T, 59 - i, 36 + i, 48 if i < 4 else 112, 1)
    if n >= 4:
        for i in range(8):
            H(T, i, 15 - i, 0, r)
    if n >= 5:
        for i in range(4):
            B(T, 27 - i, 20 + i, 32, 1)
    if n == 6:
        for i in range(8):
            H(T, 32 + i, 47 - i, 0, r)
            H(T, 48 + i, 63 - i, 1, r)
    if n >= 5:
        for i in range(16):
            H(T, i, 31 - i, 0, r)
    if n == 6:
        for i in range(8):
            B(T, 55 - i, 40 + i, 32, 1)
    if n == 6:
        for i in range(32):
            H(T, i, 63 - i, 0, r)


def adst_in_permute(T, n):
    n0 = 1 << n
    c = T[:]
    for i in range(n0):
        idx = (i - 1) if (i & 1) else (n0 - i - 1)
        T[i] = c[idx]


def adst_out_permute(T, n):
    n0 = 1 << n
    c = T[:]
    for i in range(n0):
        a = (i >> 3) & 1
        b = ((i >> 2) & 1) ^ ((i >> 3) & 1)
        cc = ((i >> 1) & 1) ^ ((i >> 2) & 1)
        d = (i & 1) ^ ((i >> 1) & 1)
        idx = ((d << 3) | (cc << 2) | (b << 1) | a) >> (4 - n)
        T[i] = -c[idx] if (i & 1) else c[idx]


def adst4(T):
    s = [0] * 7
    x = [0] * 4
    s[0] = SINPI_1_9 * T[0]
    s[1] = SINPI_2_9 * T[0]
    s[2] = SINPI_3_9 * T[1]
    s[3] = SINPI_4_9 * T[2]
    s[4] = SINPI_1_9 * T[2]
    s[5] = SINPI_2_9 * T[3]
    s[6] = SINPI_4_9 * T[3]
    a7 = T[0] - T[2]
    b7 = a7 + T[3]
    s[0] = s[0] + s[3]
    s[1] = s[1] - s[4]
    s[3] = s[2]
    s[2] = SINPI_3_9 * b7
    s[0] = s[0] + s[5]
    s[1] = s[1] - s[6]
    x[0] = s[0] + s[3]
    x[1] = s[1] + s[3]
    x[2] = s[2]
    x[3] = s[0] + s[1]
    x[3] = x[3] - s[3]
    for i in range(4):
        T[i] = round2(x[i], 12)


def adst8(T, r):
    adst_in_permute(T, 3)
    for i in range(4):
        B(T, 2 * i, 2 * i + 1, 60 - 16 * i, 1)
    for i in range(4):
        H(T, i, 4 + i, 0, r)
    for i in range(2):
        B(T, 4 + 3 * i, 5 + i, 48 - 32 * i, 1)
    for i in range(2):
        for j in range(2):
            H(T, 4 * j + i, 2 + 4 * j + i, 0, r)
    for i in range(2):
        B(T, 2 + 4 * i, 3 + 4 * i, 32, 1)
    adst_out_permute(T, 3)


def adst16(T, r):
    adst_in_permute(T, 4)
    for i in range(8):
        B(T, 2 * i, 2 * i + 1, 62 - 8 * i, 1)
    for i in range(8):
        H(T, i, 8 + i, 0, r)
    for i in range(2):
        B(T, 8 + 2 * i, 9 + 2 * i, 56 - 32 * i, 1)
        B(T, 13 + 2 * i, 12 + 2 * i, 8 + 32 * i, 1)
    for i in range(4):
        for j in range(2):
            H(T, 8 * j + i, 4 + 8 * j + i, 0, r)
    for i in range(2):
        for j in range(2):
            B(T, 4 + 8 * j + 3 * i, 5 + 8 * j + i, 48 - 32 * i, 1)
    for i in range(2):
        for j in range(4):
            H(T, 4 * j + i, 2 + 4 * j + i, 0, r)
    for i in range(4):
        B(T, 2 + 4 * i, 3 + 4 * i, 32, 1)
    adst_out_permute(T, 4)


def iadst(T, n, r):
    if n == 2:
        adst4(T)
    elif n == 3:
        adst8(T, r)
    else:
        adst16(T, r)


def iwht(T, shift):
    a = T[0] >> shift
    c = T[1] >> shift
    d = T[2] >> shift
    b = T[3] >> shift
    a += c
    d -= b
    e = (a - d) >> 1
    b = e - b
    c = e - c
    a -= b
    d += c
    T[0], T[1], T[2], T[3] = a, b, c, d


def iidentity(T, n):
    for i in range(1 << n):
        if n == 2:
            T[i] = round2(T[i] * 5793, 12)
        elif n == 3:
            T[i] = T[i] * 2
        elif n == 4:
            T[i] = round2(T[i] * 11586, 12)
        else:
            T[i] = T[i] * 4


def inverse_transform_2d(dequant, tx_sz, tx_type, lossless, bd):
    log2w, log2h = TX_WIDTH_LOG2[tx_sz], TX_HEIGHT_LOG2[tx_sz]
    w, h = 1 << log2w, 1 << log2h
    row_shift = 0 if lossless else TRANSFORM_ROW_SHIFT[tx_sz]
    col_shift = 0 if lossless else 4
    row_clamp = bd + 8
    col_clamp = max(bd + 6, 16)
    res = [[0] * w for _ in range(h)]
    for i in range(h):
        T = [dequant[i][j] if (i < 32 and j < 32) else 0 for j in range(w)]
        if abs(log2w - log2h) == 1:
            T = [round2(t * 2896, 12) for t in T]
        if lossless:
            iwht(T, 2)
        elif tx_type in ROW_DCT:
            idct(T, log2w, row_clamp)
        elif tx_type in ROW_ADST:
            iadst(T, log2w, row_clamp)
        else:
            iidentity(T, log2w)
        for j in range(w):
            res[i][j] = round2(T[j], row_shift)
    for i in range(h):
        for j in range(w):
            res[i][j] = clip3(-(1 << (col_clamp - 1)), (1 << (col_clamp - 1)) - 1, res[i][j])
    for j in range(w):
        T = [res[i][j] for i in range(h)]
        if lossless:
            iwht(T, 0)
        elif tx_type in COL_DCT:
            idct(T, log2h, col_clamp)
        elif tx_type in COL_ADST:
            iadst(T, log2h, col_clamp)
        else:
            iidentity(T, log2h)
        for i in range(h):
            res[i][j] = round2(T[i], col_shift)
    return res


def kind_ok(n, kind):
    """the spec defines a DCT for 2 <= n <= 6, an ADST for 2 <= n <= 4, an identity for 2 <= n <= 5"""
    return n <= {'dct': 6, 'adst': 4, 'idtx': 5}[kind]


def row_kind(t):
    return 'dct' if t in ROW_DCT else ('adst' if t in ROW_ADST else 'idtx')


def col_kind(t):
    return 'dct' if t in COL_DCT else ('adst' if t in COL_ADST else 'idtx')


def coef(seed, i, j, bd, tw):
    """the suite's fixture (the same integer arithmetic): mostly zero, signed, a zero row every third row, and row 2
    nonzero only in its last read column"""
    if i % 3 == 1:
        return 0
    if i == 2:
        return 700 if j == tw - 1 else 0
    hsh = (i * 131 + j * 71 + seed * 29 + ((i * j + seed) % 13) * 17) % 101
    if hsh < 55:
        return 0
    return ((hsh * 37 + i * 3 + j) % (1 << (bd + 2))) - (1 << (bd + 1))


def cases():
    out = []
    for bd in (8, 10, 12):
        for tx in range(19):
            log2w, log2h = TX_WIDTH_LOG2[tx], TX_HEIGHT_LOG2[tx]
            for t in range(16):
                if kind_ok(log2w, row_kind(t)) and kind_ok(log2h, col_kind(t)):
                    out.append((tx, t, bd, 0))
        out.append((0, 0, bd, 1))                         # TX_4X4 lossless: the WHT both ways
    return out


def digest(tx, t, bd, lossless):
    w, h = 1 << TX_WIDTH_LOG2[tx], 1 << TX_HEIGHT_LOG2[tx]
    tw, th = min(32, w), min(32, h)
    seed = tx * 16 + t + bd
    dq = [[coef(seed, i, j, bd, tw) if (i < th and j < tw) else 0 for j in range(w)] for i in range(h)]
    res = inverse_transform_2d(dq, tx, t, lossless, bd)
    return sum(((i * w + j) % 251 + 1) * res[i][j] for i in range(h) for j in range(w))


def coef_big(i, j, bd):
    """the intermediate clamp's fixture: an identity row (no Hadamard clamps on the way) whose output passes
    +-(1 << (colClampRange - 1)) both ways: +-(1 << (bd + 8)) alternating, times 1.41 for a 4-point identity"""
    v = 1 << (max(bd + 6, 16) - 1)
    if (i + j) & 1:                                       # past the bound: + on even rows, - on odd rows
        return (v + 37 * i) if (i % 2 == 0) else -(v + 53 * j)
    return -(100 * (i + 2 * j + 1))                       # inside it, so the digest cannot cancel


def clamp_cases():
    # (tx, type, bd): TX_4X4 / TX_4X8 / TX_8X4 have row shift 0; IDTX and H_DCT have an identity row
    return [(0, IDTX, 8), (0, IDTX, 12), (5, H_DCT, 10), (6, IDTX, 8)]


def digest_big(tx, t, bd):
    w, h = 1 << TX_WIDTH_LOG2[tx], 1 << TX_HEIGHT_LOG2[tx]
    dq = [[coef_big(i, j, bd) for j in range(w)] for i in range(h)]
    res = inverse_transform_2d(dq, tx, t, 0, bd)
    return sum(((i * w + j) % 251 + 1) * res[i][j] for i in range(h) for j in range(w))


if __name__ == '__main__':
    for tx, t, bd, ll in cases():
        print(tx, t, bd, ll, digest(tx, t, bd, ll))
    for tx, t, bd in clamp_cases():
        print('clamp', tx, t, bd, digest_big(tx, t, bd))
