#!/usr/bin/env python3
"""Spec-literal port of AV1 7.11.2.4 (directional intra prediction) with 7.11.2.7 (filter corner), 7.11.2.9 (edge
filter strength), 7.11.2.10 (upsample selection), 7.11.2.11 (edge upsample) and 7.11.2.12 (edge filter), transcribed
from the spec text (build/spec-dl/08.decoding.process.md, 10.additional.tables.md). Operates on AboveRow / LeftCol
arrays as dicts indexed from -2 to span-3 (span = 2*(w+h)+8), zero outside -1..w+h-1 — the driver's scratch state."""
Mode_To_Angle = [0, 90, 180, 45, 135, 113, 157, 203, 67, 0, 0, 0, 0]
Dr_Intra_Derivative = [
  0, 0, 0, 1023, 0, 0, 547, 0, 0, 372, 0, 0, 0, 0,
  273, 0, 0, 215, 0, 0, 178, 0, 0, 151, 0, 0, 132, 0, 0,
  116, 0, 0, 102, 0, 0, 0, 90, 0, 0, 80, 0, 0, 71, 0, 0,
  64, 0, 0, 57, 0, 0, 51, 0, 0, 45, 0, 0, 0, 40, 0, 0,
  35, 0, 0, 31, 0, 0, 27, 0, 0, 23, 0, 0, 19, 0, 0,
  15, 0, 0, 0, 0, 11, 0, 0, 7, 0, 0, 3, 0, 0]
Intra_Edge_Kernel = [[0, 4, 8, 4, 0], [0, 5, 6, 5, 0], [2, 4, 4, 4, 2]]
assert len(Dr_Intra_Derivative) == 90

def round2(x, n): return (x + (1 << (n - 1))) >> n
def clip3(lo, hi, x): return lo if x < lo else hi if x > hi else x

def strength_sel(w, h, filterType, delta):
    d = abs(delta); blkWh = w + h; strength = 0
    if filterType == 0:
        if blkWh <= 8:
            if d >= 56: strength = 1
        elif blkWh <= 12:
            if d >= 40: strength = 1
        elif blkWh <= 16:
            if d >= 40: strength = 1
        elif blkWh <= 24:
            if d >= 8: strength = 1
            if d >= 16: strength = 2
            if d >= 32: strength = 3
        elif blkWh <= 32:
            strength = 1
            if d >= 4: strength = 2
            if d >= 32: strength = 3
        else:
            strength = 3
    else:
        if blkWh <= 8:
            if d >= 40: strength = 1
            if d >= 64: strength = 2
        elif blkWh <= 16:
            if d >= 20: strength = 1
            if d >= 48: strength = 2
        elif blkWh <= 24:
            if d >= 4: strength = 3
        else:
            strength = 3
    return strength

def upsample_sel(w, h, filterType, delta):
    d = abs(delta); blkWh = w + h
    if d <= 0 or d >= 40: return 0
    if filterType == 0: return int(blkWh <= 16)
    return int(blkWh <= 8)

def edge_filter(buf, sz, strength):
    if strength == 0: return
    edge = [buf[i - 1] for i in range(sz)]
    for i in range(1, sz):
        s = 0
        for j in range(5):
            k = clip3(0, sz - 1, i - 2 + j)
            s += Intra_Edge_Kernel[strength - 1][j] * edge[k]
        buf[i - 1] = (s + 8) >> 4

def edge_upsample(buf, numPx, bd):
    dup = [0] * (numPx + 3)
    dup[0] = buf[-1]
    for i in range(-1, numPx): dup[i + 2] = buf[i]
    dup[numPx + 2] = buf[numPx - 1]
    buf[-2] = dup[0]
    for i in range(numPx):
        s = -dup[i] + (9 * dup[i + 1]) + (9 * dup[i + 2]) - dup[i + 3]
        s = clip3(0, (1 << bd) - 1, round2(s, 4))
        buf[2 * i - 1] = s
        buf[2 * i] = dup[i + 2]

def directional(Above, Left, x, y, haveLeft, haveAbove, mode, angleDelta, w, h, maxX, maxY, bd, eef, filterType):
    AboveRow = dict(Above); LeftCol = dict(Left)
    pAngle = Mode_To_Angle[mode] + angleDelta * 3
    upsampleAbove = upsampleLeft = 0
    if eef:
        if pAngle != 90 and pAngle != 180:
            if pAngle > 90 and pAngle < 180 and (w + h) >= 24:
                c = round2(LeftCol[0] * 5 + AboveRow[-1] * 6 + AboveRow[0] * 5, 4)
                LeftCol[-1] = c; AboveRow[-1] = c
            if haveAbove:
                strength = strength_sel(w, h, filterType, pAngle - 90)
                numPx = min(w, maxX - x + 1) + (h if pAngle < 90 else 0) + 1
                edge_filter(AboveRow, numPx, strength)
            if haveLeft:
                strength = strength_sel(w, h, filterType, pAngle - 180)
                numPx = min(h, maxY - y + 1) + (w if pAngle > 180 else 0) + 1
                edge_filter(LeftCol, numPx, strength)
        upsampleAbove = upsample_sel(w, h, filterType, pAngle - 90)
        numPx = w + (h if pAngle < 90 else 0)
        if upsampleAbove: edge_upsample(AboveRow, numPx, bd)
        upsampleLeft = upsample_sel(w, h, filterType, pAngle - 180)
        numPx = h + (w if pAngle > 180 else 0)
        if upsampleLeft: edge_upsample(LeftCol, numPx, bd)
    dx = dy = None
    if pAngle < 90: dx = Dr_Intra_Derivative[pAngle]
    elif 90 < pAngle < 180: dx = Dr_Intra_Derivative[180 - pAngle]
    if 90 < pAngle < 180: dy = Dr_Intra_Derivative[pAngle - 90]
    elif pAngle > 180: dy = Dr_Intra_Derivative[270 - pAngle]
    pred = [[0] * w for _ in range(h)]
    for i in range(h):
        for j in range(w):
            if pAngle < 90:
                idx = (i + 1) * dx
                base = (idx >> (6 - upsampleAbove)) + (j << upsampleAbove)
                shift = ((idx << upsampleAbove) >> 1) & 0x1F
                maxBaseX = (w + h - 1) << upsampleAbove
                if base < maxBaseX:
                    pred[i][j] = round2(AboveRow[base] * (32 - shift) + AboveRow[base + 1] * shift, 5)
                else:
                    pred[i][j] = AboveRow[maxBaseX]
            elif 90 < pAngle < 180:
                idx = (j << 6) - (i + 1) * dx
                base = idx >> (6 - upsampleAbove)
                if base >= -(1 << upsampleAbove):
                    shift = ((idx << upsampleAbove) >> 1) & 0x1F
                    pred[i][j] = round2(AboveRow[base] * (32 - shift) + AboveRow[base + 1] * shift, 5)
                else:
                    idx = (i << 6) - (j + 1) * dy
                    base = idx >> (6 - upsampleLeft)
                    shift = ((idx << upsampleLeft) >> 1) & 0x1F
                    pred[i][j] = round2(LeftCol[base] * (32 - shift) + LeftCol[base + 1] * shift, 5)
            elif pAngle > 180:
                idx = (j + 1) * dy
                base = (idx >> (6 - upsampleLeft)) + (i << upsampleLeft)
                shift = ((idx << upsampleLeft) >> 1) & 0x1F
                pred[i][j] = round2(LeftCol[base] * (32 - shift) + LeftCol[base + 1] * shift, 5)
            elif pAngle == 90:
                pred[i][j] = AboveRow[j]
            else:
                pred[i][j] = LeftCol[i]
    return pred, upsampleAbove, upsampleLeft

def arrays(w, h, bd, salt):
    mask = (1 << bd) - 1
    span = 2 * (w + h) + 8
    A = {i: 0 for i in range(-2, span - 2)}; L = dict(A)
    for i in range(-1, w + h):
        A[i] = (((i * 73) + (salt * 19) + ((i & 3) * 150)) * 23) & mask
        L[i] = (((i * 59) + (salt * 7) + ((i & 2) * 210)) * 31) & mask
    L[-1] = A[-1]
    return A, L

CASES = [
  # mode, delta, w, h, bd, eef, ft, hl, ha, x, maxX, y, maxY, salt
  (3, 0, 8, 8, 8, 1, 0, 1, 1, 8, 255, 8, 255, 1),       # D45: above/left strength 1
  (8, -2, 4, 4, 8, 1, 0, 1, 1, 4, 255, 4, 255, 2),      # 61: above upsampled (numPx w+h)
  (4, 1, 16, 16, 8, 1, 1, 1, 1, 16, 255, 16, 255, 3),   # 138: corner filter, strengths 3
  (5, 0, 4, 8, 8, 1, 0, 1, 1, 4, 255, 8, 255, 4),       # 113: above upsampled, left strength 1
  (6, -3, 8, 4, 8, 1, 1, 1, 1, 8, 255, 4, 255, 5),      # 148: strengths 2 / 1, ft 1
  (7, 2, 8, 16, 8, 1, 0, 1, 1, 8, 255, 16, 255, 6),     # 209: strengths 3 / 2
  (7, -3, 4, 4, 8, 1, 0, 1, 1, 4, 255, 4, 255, 7),      # 194: left upsampled (numPx h+w)
  (3, 3, 16, 8, 8, 0, 0, 1, 1, 16, 255, 8, 255, 8),     # 54, no edge filter
  (8, 0, 16, 16, 8, 1, 0, 1, 1, 40, 45, 16, 255, 9),    # 67, above numPx cut by maxX
  (4, -1, 8, 16, 8, 1, 0, 0, 1, 8, 255, 16, 21, 10),    # 132, no left; corner filter
  (8, -3, 4, 4, 10, 1, 0, 1, 1, 4, 255, 4, 255, 11),    # 58, 10-bit upsample (clip)
  (3, 0, 64, 64, 8, 1, 0, 1, 1, 64, 1023, 64, 1023, 12),  # 45, 64x64
  (6, 2, 32, 8, 12, 1, 1, 1, 1, 32, 1023, 8, 1023, 13),   # 163, 12-bit
  (7, 0, 16, 32, 10, 1, 1, 1, 0, 16, 1023, 32, 40, 14),   # 203, no above, left numPx cut by maxY
  (6, 3, 8, 8, 8, 1, 0, 1, 1, 8, 255, 8, 255, 15),      # 166: left upsampled inside (90, 180)
  (4, -3, 4, 8, 8, 1, 0, 1, 1, 4, 255, 8, 255, 16),     # 126: above upsampled inside (90, 180)
  (8, -2, 4, 4, 8, 1, 0, 1, 1, 4, 255, 4, 255, 1),      # 61, salt 1: the upsample clips at 0 and at 255
  (4, -3, 4, 8, 8, 1, 0, 1, 1, 4, 255, 8, 255, 7),      # 126, salt 7: the upsample clips at 0 and at 255
]
if __name__ == '__main__':
    for (mode, delta, w, h, bd, eef, ft, hl, ha, x, maxX, y, maxY, salt) in CASES:
        A, L = arrays(w, h, bd, salt)
        pred, ua, ul = directional(A, L, x, y, hl, ha, mode, delta, w, h, maxX, maxY, bd, eef, ft)
        flat = [v for r in pred for v in r]
        cs = sum(v * (k + 1) for k, v in enumerate(flat))
        print('mode=%d delta=%d %dx%d bd=%d eef=%d ft=%d hl=%d ha=%d x=%d maxX=%d y=%d maxY=%d salt=%d -> cs=%d p0=%d plast=%d ua=%d ul=%d'
              % (mode, delta, w, h, bd, eef, ft, hl, ha, x, maxX, y, maxY, salt, cs, flat[0], flat[-1], ua, ul))
