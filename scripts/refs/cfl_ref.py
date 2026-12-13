#!/usr/bin/env python3
"""Spec-literal port of AV1 7.11.5 (predict chroma from luma), transcribed from the spec text, on a textured luma
plane (every sample distinct along both axes) and a textured DC chroma block, for 4:4:4 / 4:2:2 / 4:2:0 / 4:4:0."""
def round2(x, n): return x if n == 0 else (x + (1 << (n - 1))) >> n
def round2signed(x, n): return round2(x, n) if x >= 0 else -round2(-x, n)
def clip1(x, bd): return max(0, min((1 << bd) - 1, x))

def cfl(luma, chroma, sx, sy, startX, startY, log2w, log2h, alpha, maxLumaW, maxLumaH, bd):
    w, h = 1 << log2w, 1 << log2h
    L = [[0] * w for _ in range(h)]
    lumaAvg = 0
    for i in range(h):
        lumaY = (startY + i) << sy
        lumaY = min(lumaY, maxLumaH - (1 << sy))
        for j in range(w):
            lumaX = (startX + j) << sx
            lumaX = min(lumaX, maxLumaW - (1 << sx))
            t = 0
            for dy in range(sy + 1):
                for dx in range(sx + 1):
                    t += luma[lumaY + dy][lumaX + dx]
            v = t << (3 - sx - sy)
            L[i][j] = v
            lumaAvg += v
    lumaAvg = round2(lumaAvg, log2w + log2h)
    out = {}
    for i in range(h):
        for j in range(w):
            dc = chroma[startY + i][startX + j]
            scaledLuma = round2signed(alpha * (L[i][j] - lumaAvg), 6)
            out[(startX + j, startY + i)] = clip1(dc + scaledLuma, bd)
    return out

def lumav(x, y, bd): return (((x * 29) + (y * 83) + ((x * y) & 7) * 31) * 7) & ((1 << bd) - 1)
def chromav(x, y, bd): return (((x * 11) + (y * 5)) * 13 + (1 << (bd - 1)) - 40) & ((1 << bd) - 1)

CASES = [  # sx, sy, startX, startY, log2w, log2h, alpha, maxLumaW, maxLumaH, bd
    (1, 1, 4, 2, 2, 2, 7, 64, 64, 8),       # 4:2:0
    (1, 0, 2, 4, 3, 2, -11, 64, 64, 8),     # 4:2:2
    (0, 0, 4, 4, 2, 3, 16, 64, 64, 10),     # 4:4:4, 10-bit
    (0, 1, 8, 2, 3, 2, -5, 64, 64, 8),      # 4:4:0
    (1, 1, 8, 8, 3, 3, 13, 26, 22, 12),     # 4:2:0, luma extent clamps both axes, 12-bit
]
if __name__ == '__main__':
    for (sx, sy, x0, y0, lw, lh, alpha, mw, mh, bd) in CASES:
        LW, LH = 64, 64
        luma = [[lumav(x, y, bd) for x in range(LW)] for y in range(LH)]
        chroma = [[chromav(x, y, bd) for x in range(LW)] for y in range(LH)]
        out = cfl(luma, chroma, sx, sy, x0, y0, lw, lh, alpha, mw, mh, bd)
        w, h = 1 << lw, 1 << lh
        cs = sum(out[(x0 + j, y0 + i)] * (i * w + j + 1) for i in range(h) for j in range(w))
        vals = list(out.values())
        print('sx=%d sy=%d x0=%d y0=%d lw=%d lh=%d alpha=%d mw=%d mh=%d bd=%d cs=%d first=%d last=%d zeros=%d maxes=%d' % (
            sx, sy, x0, y0, lw, lh, alpha, mw, mh, bd, cs, out[(x0, y0)], out[(x0 + w - 1, y0 + h - 1)],
            vals.count(0), vals.count((1 << bd) - 1)))
