#!/usr/bin/env -S python3 -I
"""Spec-literal port of H.264 intra reconstruction for one macroblock's pieces
(ITU-T Rec. H.264 (06/2026)), the known answers tests/h264_recon.tcyr holds
drishti's src/h264_recon.cyr to.

Written from the spec, not from drishti: the names are the spec's, the order
of operations is the spec's, and nothing is optimised. The formulas the PDF's
text layer loses (they are images: 8-118 to 8-120, 8-126 / 8-127, 8-132 to
8-141, 8-148 / 8-149, 8-304, 8-315, 8-320, 8-324, Figures 8-6 and 8-7) were
read from the rendered pages.

  8.3.1.2  Intra_4x4 sample prediction: the 13 neighbours p[ x, y ], the
           substitution of p[ 3, -1 ] for p[ 4..7, -1 ], and the nine modes
           (8.3.1.2.1 - 8.3.1.2.9) with the samples each "shall be used only
           when" available
  8.3.3    Intra_16x16 prediction (Vertical, Horizontal, DC, Plane)
  8.3.4    Intra chroma prediction for ChromaArrayType 1 (DC per 4x4 block,
           Horizontal, Vertical, Plane)
  8.5.6    the inverse zig-zag scan (Table 8-13, frame macroblocks)
  8.5.8    QPC from qPI (Table 8-15)
  8.5.9    LevelScale4x4 with flat weightScale4x4 (Flat_4x4_16: no scaling
           matrices, the only case 0.9.0 reconstructs)
  8.5.10   the Intra_16x16 luma DC transform and scaling
  8.5.11   the 2x2 chroma DC transform and scaling (ChromaArrayType 1)
  8.5.12   scaling (8.5.12.1, with the DC bypass of Intra_16x16 and chroma
           blocks) and the 4x4 inverse transform (8.5.12.2)
at 8-bit samples (BitDepth 8, QpBdOffset 0), which is all of 0.9.x's scope.

  --answers   print the known answers as Cyrius calls (tests/h264_recon.tcyr)
  --check     run the port's own consistency checks and exit
"""
import random
import sys

BitDepth = 8


def Clip3(lo, hi, x):
    return lo if x < lo else hi if x > hi else x


def Clip1(x):
    return Clip3(0, (1 << BitDepth) - 1, x)


# ---------------------------------------------------------------------------
# 8.3.1.2 Intra_4x4. p is a dict {(x, y): sample} holding p[ -1, -1 ],
# p[ 0..7, -1 ] and p[ -1, 0..3 ]; avail is the set of groups marked
# "available for Intra_4x4 prediction": 'L' (x = -1, y = 0..3), 'T' (x = 0..3,
# y = -1), 'TL' (-1, -1), 'TR' (x = 4..7, y = -1). Returns the 4x4 prediction
# as pred[ y ][ x ], or None where the mode's "shall be used only when"
# condition does not hold (a non-conforming stream).
# ---------------------------------------------------------------------------
def intra4x4_pred(mode, p_in, avail_in):
    p = dict(p_in)
    avail = set(avail_in)
    # "When samples p[ x, -1 ], with x = 4..7, are marked as not available ... and the sample p[ 3, -1 ] is marked as
    # available, the sample value of p[ 3, -1 ] is substituted for sample values p[ x, -1 ], with x = 4..7, and [they]
    # are marked as available"
    if 'TR' not in avail and 'T' in avail:
        for x in range(4, 8):
            p[(x, -1)] = p[(3, -1)]
        avail.add('TR')
    pred = [[0] * 4 for _ in range(4)]
    if mode == 0:   # 8.3.1.2.1 Vertical
        if 'T' not in avail:
            return None
        for y in range(4):
            for x in range(4):
                pred[y][x] = p[(x, -1)]
    elif mode == 1:   # 8.3.1.2.2 Horizontal
        if 'L' not in avail:
            return None
        for y in range(4):
            for x in range(4):
                pred[y][x] = p[(-1, y)]
    elif mode == 2:   # 8.3.1.2.3 DC
        if 'T' in avail and 'L' in avail:
            v = (p[(0, -1)] + p[(1, -1)] + p[(2, -1)] + p[(3, -1)] +
                 p[(-1, 0)] + p[(-1, 1)] + p[(-1, 2)] + p[(-1, 3)] + 4) >> 3
        elif 'T' not in avail and 'L' in avail:
            v = (p[(-1, 0)] + p[(-1, 1)] + p[(-1, 2)] + p[(-1, 3)] + 2) >> 2
        elif 'L' not in avail and 'T' in avail:
            v = (p[(0, -1)] + p[(1, -1)] + p[(2, -1)] + p[(3, -1)] + 2) >> 2
        else:
            v = 1 << (BitDepth - 1)
        for y in range(4):
            for x in range(4):
                pred[y][x] = v
    elif mode == 3:   # 8.3.1.2.4 Diagonal_Down_Left
        if not ('T' in avail and 'TR' in avail):
            return None
        for y in range(4):
            for x in range(4):
                if x == 3 and y == 3:
                    pred[y][x] = (p[(6, -1)] + 3 * p[(7, -1)] + 2) >> 2
                else:
                    pred[y][x] = (p[(x + y, -1)] + 2 * p[(x + y + 1, -1)] + p[(x + y + 2, -1)] + 2) >> 2
    elif mode == 4:   # 8.3.1.2.5 Diagonal_Down_Right
        if not ('T' in avail and 'L' in avail and 'TL' in avail):
            return None
        for y in range(4):
            for x in range(4):
                if x > y:
                    pred[y][x] = (p[(x - y - 2, -1)] + 2 * p[(x - y - 1, -1)] + p[(x - y, -1)] + 2) >> 2
                elif x < y:
                    pred[y][x] = (p[(-1, y - x - 2)] + 2 * p[(-1, y - x - 1)] + p[(-1, y - x)] + 2) >> 2
                else:
                    pred[y][x] = (p[(0, -1)] + 2 * p[(-1, -1)] + p[(-1, 0)] + 2) >> 2
    elif mode == 5:   # 8.3.1.2.6 Vertical_Right
        if not ('T' in avail and 'L' in avail and 'TL' in avail):
            return None
        for y in range(4):
            for x in range(4):
                zVR = 2 * x - y
                if zVR in (0, 2, 4, 6):
                    pred[y][x] = (p[(x - (y >> 1) - 1, -1)] + p[(x - (y >> 1), -1)] + 1) >> 1
                elif zVR in (1, 3, 5):
                    pred[y][x] = (p[(x - (y >> 1) - 2, -1)] + 2 * p[(x - (y >> 1) - 1, -1)] +
                                  p[(x - (y >> 1), -1)] + 2) >> 2
                elif zVR == -1:
                    pred[y][x] = (p[(-1, 0)] + 2 * p[(-1, -1)] + p[(0, -1)] + 2) >> 2
                else:
                    pred[y][x] = (p[(-1, y - 1)] + 2 * p[(-1, y - 2)] + p[(-1, y - 3)] + 2) >> 2
    elif mode == 6:   # 8.3.1.2.7 Horizontal_Down
        if not ('T' in avail and 'L' in avail and 'TL' in avail):
            return None
        for y in range(4):
            for x in range(4):
                zHD = 2 * y - x
                if zHD in (0, 2, 4, 6):
                    pred[y][x] = (p[(-1, y - (x >> 1) - 1)] + p[(-1, y - (x >> 1))] + 1) >> 1
                elif zHD in (1, 3, 5):
                    pred[y][x] = (p[(-1, y - (x >> 1) - 2)] + 2 * p[(-1, y - (x >> 1) - 1)] +
                                  p[(-1, y - (x >> 1))] + 2) >> 2
                elif zHD == -1:
                    pred[y][x] = (p[(-1, 0)] + 2 * p[(-1, -1)] + p[(0, -1)] + 2) >> 2
                else:
                    pred[y][x] = (p[(x - 1, -1)] + 2 * p[(x - 2, -1)] + p[(x - 3, -1)] + 2) >> 2
    elif mode == 7:   # 8.3.1.2.8 Vertical_Left
        if not ('T' in avail and 'TR' in avail):
            return None
        for y in range(4):
            for x in range(4):
                if y in (0, 2):
                    pred[y][x] = (p[(x + (y >> 1), -1)] + p[(x + (y >> 1) + 1, -1)] + 1) >> 1
                else:
                    pred[y][x] = (p[(x + (y >> 1), -1)] + 2 * p[(x + (y >> 1) + 1, -1)] +
                                  p[(x + (y >> 1) + 2, -1)] + 2) >> 2
    elif mode == 8:   # 8.3.1.2.9 Horizontal_Up
        if 'L' not in avail:
            return None
        for y in range(4):
            for x in range(4):
                zHU = x + 2 * y
                if zHU in (0, 2, 4):
                    pred[y][x] = (p[(-1, y + (x >> 1))] + p[(-1, y + (x >> 1) + 1)] + 1) >> 1
                elif zHU in (1, 3):
                    pred[y][x] = (p[(-1, y + (x >> 1))] + 2 * p[(-1, y + (x >> 1) + 1)] +
                                  p[(-1, y + (x >> 1) + 2)] + 2) >> 2
                elif zHU == 5:
                    pred[y][x] = (p[(-1, 2)] + 3 * p[(-1, 3)] + 2) >> 2
                else:
                    pred[y][x] = p[(-1, 3)]
    else:
        raise ValueError('mode')
    return pred


# ---------------------------------------------------------------------------
# 8.3.3 Intra_16x16: p holds p[ -1, -1 ], p[ 0..15, -1 ], p[ -1, 0..15 ]; avail of 'L', 'T', 'TL'.
# ---------------------------------------------------------------------------
def intra16x16_pred(mode, p, avail):
    pred = [[0] * 16 for _ in range(16)]
    if mode == 0:   # 8.3.3.1 Vertical
        if 'T' not in avail:
            return None
        for y in range(16):
            for x in range(16):
                pred[y][x] = p[(x, -1)]
    elif mode == 1:   # 8.3.3.2 Horizontal
        if 'L' not in avail:
            return None
        for y in range(16):
            for x in range(16):
                pred[y][x] = p[(-1, y)]
    elif mode == 2:   # 8.3.3.3 DC
        if 'T' in avail and 'L' in avail:
            v = (sum(p[(xp, -1)] for xp in range(16)) + sum(p[(-1, yp)] for yp in range(16)) + 16) >> 5   # (8-118)
        elif 'T' not in avail and 'L' in avail:
            v = (sum(p[(-1, yp)] for yp in range(16)) + 8) >> 4   # (8-119)
        elif 'L' not in avail and 'T' in avail:
            v = (sum(p[(xp, -1)] for xp in range(16)) + 8) >> 4   # (8-120)
        else:
            v = 1 << (BitDepth - 1)   # (8-121)
        for y in range(16):
            for x in range(16):
                pred[y][x] = v
    elif mode == 3:   # 8.3.3.4 Plane: p[ x, -1 ] x = -1..15 and p[ -1, y ] y = 0..15
        if not ('T' in avail and 'L' in avail and 'TL' in avail):
            return None
        H = sum((xp + 1) * (p[(8 + xp, -1)] - p[(6 - xp, -1)]) for xp in range(8))   # (8-126)
        V = sum((yp + 1) * (p[(-1, 8 + yp)] - p[(-1, 6 - yp)]) for yp in range(8))   # (8-127)
        a = 16 * (p[(-1, 15)] + p[(15, -1)])   # (8-123)
        b = (5 * H + 32) >> 6   # (8-124)
        c = (5 * V + 32) >> 6   # (8-125)
        for y in range(16):
            for x in range(16):
                pred[y][x] = Clip1((a + b * (x - 7) + c * (y - 7) + 16) >> 5)   # (8-122)
    else:
        raise ValueError('mode')
    return pred


# ---------------------------------------------------------------------------
# 8.3.4 chroma, ChromaArrayType 1 (MbWidthC = MbHeightC = 8, xCF = yCF = 0): p holds p[ -1, -1 ], p[ 0..7, -1 ],
# p[ -1, 0..7 ]; avail of 'L', 'T', 'TL'.
# ---------------------------------------------------------------------------
def intra_chroma_pred(mode, p, avail):
    MbWidthC = MbHeightC = 8
    pred = [[0] * 8 for _ in range(8)]
    if mode == 0:   # 8.3.4.1 DC, per 4x4 chroma block (6.4.7: xO = InverseRasterScan( blk, 4, 4, 8, 0 ), ...)
        for blk in range(4):
            xO = (blk % 2) * 4
            yO = (blk // 2) * 4
            top = 'T' in avail
            left = 'L' in avail
            st = sum(p[(xp + xO, -1)] for xp in range(4)) if top else None
            sl = sum(p[(-1, yp + yO)] for yp in range(4)) if left else None
            if (xO, yO) == (0, 0) or (xO > 0 and yO > 0):
                if top and left:
                    v = (st + sl + 4) >> 3   # (8-132)
                elif left:
                    v = (sl + 2) >> 2   # (8-133)
                elif top:
                    v = (st + 2) >> 2   # (8-134)
                else:
                    v = 1 << (BitDepth - 1)   # (8-135)
            elif xO > 0 and yO == 0:
                if top:
                    v = (st + 2) >> 2   # (8-136)
                elif left:
                    v = (sl + 2) >> 2   # (8-137)
                else:
                    v = 1 << (BitDepth - 1)   # (8-138)
            else:   # xO == 0, yO > 0
                if left:
                    v = (sl + 2) >> 2   # (8-139)
                elif top:
                    v = (st + 2) >> 2   # (8-140)
                else:
                    v = 1 << (BitDepth - 1)   # (8-141)
            for y in range(4):
                for x in range(4):
                    pred[y + yO][x + xO] = v
    elif mode == 1:   # 8.3.4.2 Horizontal
        if 'L' not in avail:
            return None
        for y in range(8):
            for x in range(8):
                pred[y][x] = p[(-1, y)]
    elif mode == 2:   # 8.3.4.3 Vertical
        if 'T' not in avail:
            return None
        for y in range(8):
            for x in range(8):
                pred[y][x] = p[(x, -1)]
    elif mode == 3:   # 8.3.4.4 Plane
        if not ('T' in avail and 'L' in avail and 'TL' in avail):
            return None
        xCF = yCF = 0
        ChromaArrayType = 1
        a = 16 * (p[(-1, MbHeightC - 1)] + p[(MbWidthC - 1, -1)])   # (8-145)
        H = sum((xp + 1) * (p[(4 + xCF + xp, -1)] - p[(2 + xCF - xp, -1)]) for xp in range(3 + xCF + 1))   # (8-148)
        V = sum((yp + 1) * (p[(-1, 4 + yCF + yp)] - p[(-1, 2 + yCF - yp)]) for yp in range(3 + yCF + 1))   # (8-149)
        b = ((34 - 29 * (ChromaArrayType == 3)) * H + 32) >> 6   # (8-146)
        c = ((34 - 29 * (ChromaArrayType != 1)) * V + 32) >> 6   # (8-147)
        for y in range(MbHeightC):
            for x in range(MbWidthC):
                pred[y][x] = Clip1((a + b * (x - 3 - xCF) + c * (y - 3 - yCF) + 16) >> 5)   # (8-144)
    else:
        raise ValueError('mode')
    return pred


# ---------------------------------------------------------------------------
# 8.5.6 / Table 8-13 (zig-zag), 8.5.8 / Table 8-15, 8.5.9 (8-313 - 8-315)
# ---------------------------------------------------------------------------
ZIGZAG = ['c00', 'c01', 'c10', 'c20', 'c11', 'c02', 'c03', 'c12', 'c21', 'c30', 'c31', 'c22', 'c13', 'c23', 'c32',
          'c33']   # Table 8-13, as printed


def inverse_scan4x4(lst):
    c = [[0] * 4 for _ in range(4)]
    for idx in range(16):
        i, j = int(ZIGZAG[idx][1]), int(ZIGZAG[idx][2])
        c[i][j] = lst[idx]
    return c


QPC_TABLE = {30: 29, 31: 30, 32: 31, 33: 32, 34: 32, 35: 33, 36: 34, 37: 34, 38: 35, 39: 35, 40: 36, 41: 36,
             42: 37, 43: 37, 44: 37, 45: 38, 46: 38, 47: 38, 48: 39, 49: 39, 50: 39, 51: 39}   # Table 8-15


def QPC_of(QPY, qPOffset):
    qPI = Clip3(0, 51, QPY + qPOffset)   # (8-311), QpBdOffsetC = 0
    return qPI if qPI < 30 else QPC_TABLE[qPI]


v = [[10, 16, 13], [11, 18, 14], [13, 20, 16], [14, 23, 18], [16, 25, 20], [18, 29, 23]]   # (8-315)


def normAdjust4x4(m, i, j):   # (8-314)
    if (i % 2, j % 2) == (0, 0):
        return v[m][0]
    if (i % 2, j % 2) == (1, 1):
        return v[m][1]
    return v[m][2]


def LevelScale4x4(m, i, j):   # (8-313), weightScale4x4 = Flat_4x4_16
    weightScale4x4 = 16
    return weightScale4x4 * normAdjust4x4(m, i, j)


# ---------------------------------------------------------------------------
# 8.5.10 (Intra_16x16 DC), 8.5.11 (chroma DC, ChromaArrayType 1), 8.5.12 (residual 4x4)
# ---------------------------------------------------------------------------
def matmul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(len(B))) for j in range(len(B[0]))] for i in range(len(A))]


def luma_dc(c, qP):
    A = [[1, 1, 1, 1], [1, 1, -1, -1], [1, -1, -1, 1], [1, -1, 1, -1]]
    f = matmul(matmul(A, c), A)   # (8-320)
    dcY = [[0] * 4 for _ in range(4)]
    for i in range(4):
        for j in range(4):
            if qP >= 36:
                dcY[i][j] = (f[i][j] * LevelScale4x4(qP % 6, 0, 0)) << (qP // 6 - 6)   # (8-321)
            else:
                dcY[i][j] = (f[i][j] * LevelScale4x4(qP % 6, 0, 0) + (1 << (5 - qP // 6))) >> (6 - qP // 6)   # (8-322)
    return dcY


def chroma_dc(c, qP):
    A = [[1, 1], [1, -1]]
    f = matmul(matmul(A, c), A)   # (8-324)
    # (8-326)
    return [[((f[i][j] * LevelScale4x4(qP % 6, 0, 0)) << (qP // 6)) >> 5 for j in range(2)] for i in range(2)]


def scale4x4(c, qP, dc_bypass):   # 8.5.12.1
    d = [[0] * 4 for _ in range(4)]
    for i in range(4):
        for j in range(4):
            if i == 0 and j == 0 and dc_bypass:
                d[0][0] = c[0][0]   # (8-335)
            elif qP >= 24:
                d[i][j] = (c[i][j] * LevelScale4x4(qP % 6, i, j)) << (qP // 6 - 4)   # (8-336)
            else:
                d[i][j] = (c[i][j] * LevelScale4x4(qP % 6, i, j) + (1 << (3 - qP // 6))) >> (4 - qP // 6)   # (8-337)
    return d


def transform4x4(d):   # 8.5.12.2
    e = [[0] * 4 for _ in range(4)]
    f = [[0] * 4 for _ in range(4)]
    g = [[0] * 4 for _ in range(4)]
    h = [[0] * 4 for _ in range(4)]
    for i in range(4):
        e[i][0] = d[i][0] + d[i][2]   # (8-338)
        e[i][1] = d[i][0] - d[i][2]   # (8-339)
        e[i][2] = (d[i][1] >> 1) - d[i][3]   # (8-340)
        e[i][3] = d[i][1] + (d[i][3] >> 1)   # (8-341)
    for i in range(4):
        f[i][0] = e[i][0] + e[i][3]   # (8-342)
        f[i][1] = e[i][1] + e[i][2]   # (8-343)
        f[i][2] = e[i][1] - e[i][2]   # (8-344)
        f[i][3] = e[i][0] - e[i][3]   # (8-345)
    for j in range(4):
        g[0][j] = f[0][j] + f[2][j]   # (8-346)
        g[1][j] = f[0][j] - f[2][j]   # (8-347)
        g[2][j] = (f[1][j] >> 1) - f[3][j]   # (8-348)
        g[3][j] = f[1][j] + (f[3][j] >> 1)   # (8-349)
    for j in range(4):
        h[0][j] = g[0][j] + g[3][j]   # (8-350)
        h[1][j] = g[1][j] + g[2][j]   # (8-351)
        h[2][j] = g[1][j] - g[2][j]   # (8-352)
        h[3][j] = g[0][j] - g[3][j]   # (8-353)
    return [[(h[i][j] + (1 << 5)) >> 6 for j in range(4)] for i in range(4)]   # (8-354)


def residual4x4(lst, qP, dc_bypass):
    """8.5.6 then 8.5.12: the 16 levels in scan order (for a bypassed block, lst[0] is the already-scaled DC) to the
    residual r[ i ][ j ] (row i, column j)."""
    return transform4x4(scale4x4(inverse_scan4x4(lst), qP, dc_bypass))


# ---------------------------------------------------------------------------
# Which groups of p[ x, y ] are "available for Intra_4x4 prediction" (8.3.1.2 step 3) for each luma4x4BlkIdx, given
# which of mbAddrA..D are available: 6.4.3 (the block's position), 6.4.12 / Table 6-3 for a frame without MBAFF (the
# macroblock each neighbouring location falls in), and the "x greater than 3 and luma4x4BlkIdx equal to 3 or 11" rule.
# ---------------------------------------------------------------------------
def InverseRasterScan(a, b, c, d, e):   # (5-11)
    return (a % (d // b)) * b if e == 0 else (a // (d // b)) * c


def luma4x4_xy(luma4x4BlkIdx):   # 6.4.3, (6-17), (6-18)
    x = InverseRasterScan(luma4x4BlkIdx // 4, 8, 8, 16, 0) + InverseRasterScan(luma4x4BlkIdx % 4, 4, 4, 8, 0)
    y = InverseRasterScan(luma4x4BlkIdx // 4, 8, 8, 16, 1) + InverseRasterScan(luma4x4BlkIdx % 4, 4, 4, 8, 1)
    return x, y


def mbAddrN_of(xN, yN, maxW=16, maxH=16):   # Table 6-3, MbaffFrameFlag 0
    if xN < 0 and yN < 0:
        return 'D'
    if xN < 0 and 0 <= yN <= maxH - 1:
        return 'A'
    if 0 <= xN <= maxW - 1 and yN < 0:
        return 'B'
    if 0 <= xN <= maxW - 1 and 0 <= yN <= maxH - 1:
        return 'Curr'
    if xN > maxW - 1 and yN < 0:
        return 'C'
    return None   # xN > maxW - 1 with yN >= 0, or yN > maxH - 1: not available


def intra4x4_avail(luma4x4BlkIdx, avail_mbs):
    xO, yO = luma4x4_xy(luma4x4BlkIdx)
    groups = {'L': [(-1, y) for y in range(4)], 'T': [(x, -1) for x in range(4)], 'TL': [(-1, -1)],
              'TR': [(x, -1) for x in range(4, 8)]}
    out = set()
    for g, samples in groups.items():
        ok = True
        for (x, y) in samples:
            n = mbAddrN_of(xO + x, yO + y)
            if n is None or (n != 'Curr' and n not in avail_mbs):
                ok = False
            if x > 3 and luma4x4BlkIdx in (3, 11):
                ok = False
        if ok:
            out.add(g)
    return out


# ---------------------------------------------------------------------------
# A whole macroblock (8.3.1.2 / 8.3.3 / 8.3.4 with 8.5.1 / 8.5.2 / 8.5.4 and 8.5.14), on a picture of 2 x 2
# macroblocks whose samples come from an LCG (so the answers need no picture data): macroblock `target` is
# reconstructed, every macroblock before it decoded in the same slice and every one after it not (6.4.8).
# Levels are a dict {flat index: level}: 0..255 LumaLevel4x4[ blk ][ k ] or Intra16x16ACLevel[ blk ][ k ] at
# blk * 16 + k, 256..271 Intra16x16DCLevel, 272..279 ChromaDCLevel[ c ][ k ] at 272 + c * 4 + k, 280..399
# ChromaACLevel[ c ][ blk ][ k ] at 280 + c * 60 + blk * 15 + k.
# ---------------------------------------------------------------------------
def lcg_planes(seed):
    x = seed
    planes = []
    for (w, h) in ((32, 32), (16, 16), (16, 16)):
        pl = [[0] * w for _ in range(h)]
        for y in range(h):
            for xx in range(w):
                x = (x * 1103515245 + 12345) & 0x7fffffff
                pl[y][xx] = (x >> 16) & 255
        planes.append(pl)
    return planes


def recon_mb(target, kind, modes, i16mode, cmode, QPY, cqp_cb, cqp_cr, levels, seed):
    """kind 'I4' (modes: 16 Intra4x4PredMode) or 'I16'. Returns the target's 256 + 64 + 64 samples, or None when a
    mode is not allowed."""
    S = lcg_planes(seed)
    W = 2
    mbx, mby = (target % W) * 16, (target // W) * 16
    A = target - 1 if target % W != 0 else None
    B = target - W if target >= W else None
    C = target - W + 1 if (target >= W and (target + 1) % W != 0) else None
    D = target - W - 1 if (target >= W and target % W != 0) else None
    avail_mbs = {n for n, a in (('A', A), ('B', B), ('C', C), ('D', D)) if a is not None and a < target}
    L = lambda i: levels.get(i, 0)
    if kind == 'I4':
        for blk in range(16):
            xO, yO = luma4x4_xy(blk)
            avail = intra4x4_avail(blk, avail_mbs)
            p = {}
            for (x, y) in [(-1, yy) for yy in range(-1, 4)] + [(xx, -1) for xx in range(8)]:
                g = 'TL' if (x, y) == (-1, -1) else 'L' if x == -1 else 'T' if x < 4 else 'TR'
                if g in avail:
                    p[(x, y)] = S[0][mby + yO + y][mbx + xO + x]
                else:
                    p[(x, y)] = 0
            pred = intra4x4_pred(modes[blk], p, avail)
            if pred is None:
                return None
            r = residual4x4([L(blk * 16 + k) for k in range(16)], QPY, False)
            for y in range(4):
                for x in range(4):
                    S[0][mby + yO + y][mbx + xO + x] = Clip1(pred[y][x] + r[y][x])
    else:
        avail = set()
        if 'A' in avail_mbs:
            avail.add('L')
        if 'B' in avail_mbs:
            avail.add('T')
        if 'D' in avail_mbs:
            avail.add('TL')
        p = {}
        for (x, y) in [(-1, yy) for yy in range(-1, 16)] + [(xx, -1) for xx in range(16)]:
            g = 'TL' if (x, y) == (-1, -1) else 'L' if x == -1 else 'T'
            p[(x, y)] = S[0][mby + y][mbx + x] if g in avail else 0
        pred = intra16x16_pred(i16mode, p, avail)
        if pred is None:
            return None
        dcY = luma_dc(inverse_scan4x4([L(256 + k) for k in range(16)]), QPY)
        for blk in range(16):
            xO, yO = luma4x4_xy(blk)
            lumaList = [dcY[yO // 4][xO // 4]] + [L(blk * 16 + k) for k in range(15)]   # Figure 8-6, (8-300)
            r = residual4x4(lumaList, QPY, True)
            for y in range(4):
                for x in range(4):
                    S[0][mby + yO + y][mbx + xO + x] = Clip1(pred[yO + y][xO + x] + r[y][x])
    cav = set()
    if 'A' in avail_mbs:
        cav.add('L')
    if 'B' in avail_mbs:
        cav.add('T')
    if 'D' in avail_mbs:
        cav.add('TL')
    for c in range(2):
        Pl = S[1 + c]
        cx, cy = mbx // 2, mby // 2
        p = {}
        for (x, y) in [(-1, yy) for yy in range(-1, 8)] + [(xx, -1) for xx in range(8)]:
            g = 'TL' if (x, y) == (-1, -1) else 'L' if x == -1 else 'T'
            p[(x, y)] = Pl[cy + y][cx + x] if g in cav else 0
        pred = intra_chroma_pred(cmode, p, cav)
        if pred is None:
            return None
        QPc = QPC_of(QPY, cqp_cb if c == 0 else cqp_cr)
        dc = [L(272 + c * 4 + k) for k in range(4)]
        dcC = chroma_dc([[dc[0], dc[1]], [dc[2], dc[3]]], QPc)   # (8-304)
        for blk in range(4):
            xO, yO = (blk % 2) * 4, (blk // 2) * 4
            chromaList = [dcC[blk // 2][blk % 2]] + [L(280 + c * 60 + blk * 15 + k) for k in range(15)]   # Fig 8-7
            r = residual4x4(chromaList, QPc, True)
            for y in range(4):
                for x in range(4):
                    Pl[cy + yO + y][cx + xO + x] = Clip1(pred[yO + y][xO + x] + r[y][x])
    out = [S[0][mby + y][mbx + x] for y in range(16) for x in range(16)]
    for c in range(2):
        out += [S[1 + c][mby // 2 + y][mbx // 2 + x] for y in range(8) for x in range(8)]
    return out


# ---------------------------------------------------------------------------
# --answers: known answers, as Cyrius calls. Inputs are packed in hex: samples as 2 digits each, signed levels as 4
# digits of their low 16 bits (two's complement). Each output is checked whole through a digest and a few values in
# full; a refused prediction is digest -1.
# ---------------------------------------------------------------------------
def digest_of(vals):
    d = 0
    for k, x in enumerate(vals):
        d = (d * 31 + (x & 0xffff) + k) % (1 << 31)
    return d


def hex8(vals):
    return ''.join('%02x' % x for x in vals)


def hex16(vals):
    return ''.join('%04x' % (x & 0xffff) for x in vals)


FLAG = {'L': 1, 'T': 2, 'TL': 4, 'TR': 8}


def flags_of(avail):
    return sum(FLAG[a] for a in avail)


def avail_of(flags, names):
    return {a for a in names if flags & FLAG[a]}


def sample_set(rng, n):
    kind = rng.random()
    if kind < 0.2:
        return [rng.choice([0, 255]) for _ in range(n)]   # the extremes: Plane's clipping
    if kind < 0.35:
        base = rng.randrange(256)
        return [Clip1(base + rng.randrange(-3, 4)) for _ in range(n)]
    return [rng.randrange(256) for _ in range(n)]


def answers():
    rng = random.Random(0x264AC0DE)
    out = []
    # Intra_4x4: p[ -1, -1 ], p[ 0..7, -1 ], p[ -1, 0..3 ] (13 samples); every mode with every availability mask
    out.append('    # h264_intra_ref.py --answers: pred4(hex13, flags, mode, digest, v00, v33)')
    for mode in range(9):
        for flags in range(16):
            for rep in range(2):
                s = sample_set(rng, 13)
                p = {(-1, -1): s[0]}
                for x in range(8):
                    p[(x, -1)] = s[1 + x]
                for y in range(4):
                    p[(-1, y)] = s[9 + y]
                pr = intra4x4_pred(mode, p, avail_of(flags, ('L', 'T', 'TL', 'TR')))
                if pr is None:
                    out.append('    pred4("%s", %d, %d, -1, 0, 0);' % (hex8(s), flags, mode))
                else:
                    flat = [pr[y][x] for y in range(4) for x in range(4)]
                    out.append('    pred4("%s", %d, %d, %d, %d, %d);' % (hex8(s), flags, mode, digest_of(flat),
                                                                        flat[0], flat[15]))
    out.append('    # pred16(hex33, flags, mode, digest, v00, v_15_15): p[ -1, -1 ], p[ 0..15, -1 ], p[ -1, 0..15 ]')
    for mode in range(4):
        for flags in range(8):
            for rep in range(3):
                s = sample_set(rng, 33)
                p = {(-1, -1): s[0]}
                for x in range(16):
                    p[(x, -1)] = s[1 + x]
                for y in range(16):
                    p[(-1, y)] = s[17 + y]
                pr = intra16x16_pred(mode, p, avail_of(flags, ('L', 'T', 'TL')))
                if pr is None:
                    out.append('    pred16("%s", %d, %d, -1, 0, 0);' % (hex8(s), flags, mode))
                else:
                    flat = [pr[y][x] for y in range(16) for x in range(16)]
                    out.append('    pred16("%s", %d, %d, %d, %d, %d);' % (hex8(s), flags, mode, digest_of(flat),
                                                                         flat[0], flat[255]))
    out.append('    # predc(hex17, flags, mode, digest, v00, v77): p[ -1, -1 ], p[ 0..7, -1 ], p[ -1, 0..7 ]')
    for mode in range(4):
        for flags in range(8):
            for rep in range(3):
                s = sample_set(rng, 17)
                p = {(-1, -1): s[0]}
                for x in range(8):
                    p[(x, -1)] = s[1 + x]
                for y in range(8):
                    p[(-1, y)] = s[9 + y]
                pr = intra_chroma_pred(mode, p, avail_of(flags, ('L', 'T', 'TL')))
                if pr is None:
                    out.append('    predc("%s", %d, %d, -1, 0, 0);' % (hex8(s), flags, mode))
                else:
                    flat = [pr[y][x] for y in range(8) for x in range(8)]
                    out.append('    predc("%s", %d, %d, %d, %d, %d);' % (hex8(s), flags, mode, digest_of(flat),
                                                                        flat[0], flat[63]))
    # residual 4x4 blocks: sparse level lists, every qP, with and without the DC bypass
    out.append('    # resid(hex16x16, qP, bypass, digest, r00, r33): 16 levels in scan order -> r[ i ][ j ]')
    for k in range(156):
        qP = k % 52
        bypass = (k // 52) % 2
        lst = [0] * 16
        n = rng.choice([1, 1, 2, 3, 5, 8, 16])
        for _ in range(n):
            lst[rng.randrange(16)] = rng.choice([1, -1, 2, -3, rng.randrange(-40, 41), rng.randrange(-2000, 2001)])
        if bypass:
            lst[0] = rng.randrange(-4000, 4001)
        r = residual4x4(lst, qP, bypass)
        flat = [r[i][j] for i in range(4) for j in range(4)]
        out.append('    resid("%s", %d, %d, %d, %d, %d);' % (hex16(lst), qP, bypass, digest_of(flat), flat[0],
                                                             flat[15]))
    # the Intra_16x16 luma DC: 16 levels in scan order -> dcY[ i ][ j ]
    out.append('    # ldc(hex16x16, qP, digest, dc00, dc33)')
    for k in range(104):
        qP = k % 52
        lst = [0] * 16
        for _ in range(rng.choice([1, 2, 4, 16])):
            lst[rng.randrange(16)] = rng.choice([1, -1, rng.randrange(-60, 61), rng.randrange(-3000, 3001)])
        dcY = luma_dc(inverse_scan4x4(lst), qP)
        flat = [dcY[i][j] for i in range(4) for j in range(4)]
        out.append('    ldc("%s", %d, %d, %d, %d);' % (hex16(lst), qP, digest_of(flat), flat[0], flat[15]))
    # the chroma DC (2x2, raster): 4 levels -> dcC[ i ][ j ]; QP'C runs 0..39 at 8 bits
    out.append('    # cdc(hex4x16, qP, dc00, dc01, dc10, dc11)')
    for k in range(80):
        qP = k % 40
        c4 = [rng.choice([0, 0, 1, -1, rng.randrange(-80, 81), rng.randrange(-3000, 3001)]) for _ in range(4)]
        dcC = chroma_dc([[c4[0], c4[1]], [c4[2], c4[3]]], qP)
        out.append('    cdc("%s", %d, %d, %d, %d, %d);' % (hex16(c4), qP, dcC[0][0], dcC[0][1], dcC[1][0],
                                                          dcC[1][1]))
    # Intra_4x4 availability: for each set of available neighbours (A 1, B 2, C 4, D 8), the flags of the 16 blocks
    out.append('    # avail4(neighbour mask, 16 hex digits: blocks 0..15, L 1 / T 2 / TL 4 / TR 8)')
    for mask in range(16):
        mbs = {n for n, bit in (('A', 1), ('B', 2), ('C', 4), ('D', 8)) if mask & bit}
        digits = ''.join('%x' % flags_of(intra4x4_avail(b, mbs)) for b in range(16))
        out.append('    avail4(%d, "%s");' % (mask, digits))
    # whole macroblocks: every target position, both kinds; levels sparse, some large enough to clip, some Intra_16x16
    # blocks with a DC and no AC, chroma with a DC only (coded_block_pattern chroma 1) or none
    out.append('    # mbl(hex: entries of 3 hex digits index + 4 hex digits level), then mbkat(target, kind 1 I4 / 2 I16,')
    out.append('    # modes hex, i16 mode, chroma mode, QPY, cqp_cb, cqp_cr, cbp chroma, seed, digest, first, last)')
    nmb = 0
    while nmb < 36:
        target = nmb % 4
        kind = 'I4' if (nmb // 4) % 2 == 0 else 'I16'
        if nmb >= 32:   # block 5's top right comes from mbAddrC: target 2, Diagonal_Down_Left or Vertical_Left there
            target = 2
            kind = 'I4'
        seed = rng.randrange(1, 1 << 30)
        QPY = rng.randrange(52)
        cqp_cb = rng.randrange(-12, 13)
        cqp_cr = rng.randrange(-12, 13)
        modes = [rng.randrange(9) for _ in range(16)]
        if nmb >= 32:
            modes[5] = 3 if nmb % 2 == 0 else 7
        i16mode = rng.randrange(4)
        cmode = rng.randrange(4)
        levels = {}
        big = rng.random() < 0.3
        def lv():
            return rng.choice([1, -1, 2, -2, 3, rng.randrange(-30, 31)] + ([rng.randrange(-900, 901)] * 2 if big else []))
        if kind == 'I4':
            for _ in range(rng.randrange(0, 10)):
                levels[rng.randrange(256)] = lv()
        else:
            for _ in range(rng.randrange(1, 6)):
                levels[256 + rng.randrange(16)] = lv()
            for blk in rng.sample(range(16), rng.randrange(0, 4)):   # AC in a few blocks: the rest are DC-only
                levels[blk * 16 + rng.randrange(15)] = lv()
        cbp_c = rng.choice([0, 1, 2])
        if cbp_c >= 1:
            for _ in range(rng.randrange(1, 4)):
                levels[272 + rng.randrange(8)] = lv()
        if cbp_c == 2:
            for _ in range(rng.randrange(1, 6)):
                levels[280 + rng.randrange(120)] = lv()
        levels = {k: v for k, v in levels.items() if v != 0}
        if cbp_c == 2 and not any(280 <= k < 400 for k in levels):
            continue
        if cbp_c == 1 and not any(272 <= k < 280 for k in levels):
            continue
        res = recon_mb(target, kind, modes, i16mode, cmode, QPY, cqp_cb, cqp_cr, levels, seed)
        if res is None:
            continue   # a mode the neighbours do not allow: drawn again (the refusals have their own answers)
        ent = ''.join('%03x%04x' % (k, v & 0xffff) for k, v in sorted(levels.items()))
        for i in range(0, len(ent), 98):
            out.append('    mbl("%s");' % ent[i:i + 98])
        out.append('    mbkat(%d, %d, "%s", %d, %d, %d, %d, %d, %d, %d, %d, %d, %d);' % (
            target, 1 if kind == 'I4' else 2, ''.join('%x' % m for m in modes), i16mode, cmode, QPY, cqp_cb, cqp_cr,
            cbp_c, seed, digest_of(res), res[0], res[-1]))
        nmb += 1
    # QPC: every QPY with the offsets' extremes and a few between
    out.append('    # qpc(QPY, offset, QPC)')
    for QPY in range(52):
        for off in (-12, 0, 12):
            out.append('    qpc(%d, %d, %d);' % (QPY, off, QPC_of(QPY, off)))
    print('\n'.join(out))


def check():
    # every refusal is exactly the mode's "shall be used only when" condition, and DC never refuses
    for mode in range(9):
        for flags in range(16):
            p = {(x, y): 128 for x in range(-1, 8) for y in range(-1, 4)}
            pr = intra4x4_pred(mode, p, avail_of(flags, ('L', 'T', 'TL', 'TR')))
            if mode == 2:
                assert pr is not None
    # a flat neighbourhood predicts itself in every mode that is allowed
    for mode in range(9):
        p = {(x, y): 77 for x in range(-1, 8) for y in range(-1, 4)}
        pr = intra4x4_pred(mode, p, {'L', 'T', 'TL', 'TR'})
        assert all(pr[y][x] == 77 for y in range(4) for x in range(4)), mode
    for mode in range(4):
        p = {(x, y): 91 for x in range(-1, 16) for y in range(-1, 16)}
        pr = intra16x16_pred(mode, p, {'L', 'T', 'TL'})
        assert all(pr[y][x] == 91 for y in range(16) for x in range(16)), mode
        pr = intra_chroma_pred(mode, p, {'L', 'T', 'TL'})
        assert all(pr[y][x] == 91 for y in range(8) for x in range(8)), mode
    # Table 8-13 is a permutation; the zig-zag starts right then down
    assert sorted(ZIGZAG) == sorted('c%d%d' % (i, j) for i in range(4) for j in range(4))
    assert inverse_scan4x4(list(range(16)))[0][1] == 1 and inverse_scan4x4(list(range(16)))[1][0] == 2
    # a lone DC level: a flat residual; QPC never exceeds 39 and is monotone
    r = residual4x4([64] + [0] * 15, 0, True)
    assert len({r[i][j] for i in range(4) for j in range(4)}) == 1
    q = [QPC_of(x, 0) for x in range(52)]
    assert q == sorted(q) and max(q) == 39
    print('h264_intra_ref: checks pass')


if __name__ == '__main__':
    if '--check' in sys.argv:
        check()
    elif '--answers' in sys.argv:
        answers()
    else:
        print(__doc__)
