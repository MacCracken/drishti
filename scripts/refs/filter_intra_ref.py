#!/usr/bin/env python3
"""Spec-literal port of AV1 7.11.2.3 (recursive filter intra prediction), with Intra_Filter_Taps transcribed from the
spec (section 7.11.2.3 / Additional tables). Generates known answers for tests/av1_intra.tcyr's filter-intra
checksum cases: the reference arrays are AboveRow[-1..w+h-1] / LeftCol[-1..w+h-1] built from fixed formulas."""
TAPS = [
 [[-6,10,0,0,0,12,0],[-5,2,10,0,0,9,0],[-3,1,1,10,0,7,0],[-3,1,1,2,10,5,0],
  [-4,6,0,0,0,2,12],[-3,2,6,0,0,2,9],[-3,2,2,6,0,2,7],[-3,1,2,2,6,3,5]],
 [[-10,16,0,0,0,10,0],[-6,0,16,0,0,6,0],[-4,0,0,16,0,4,0],[-2,0,0,0,16,2,0],
  [-10,16,0,0,0,0,10],[-6,0,16,0,0,0,6],[-4,0,0,16,0,0,4],[-2,0,0,0,16,0,2]],
 [[-8,8,0,0,0,16,0],[-8,0,8,0,0,16,0],[-8,0,0,8,0,16,0],[-8,0,0,0,8,16,0],
  [-4,4,0,0,0,0,16],[-4,0,4,0,0,0,16],[-4,0,0,4,0,0,16],[-4,0,0,0,4,0,16]],
 [[-2,8,0,0,0,10,0],[-1,3,8,0,0,6,0],[-1,2,3,8,0,4,0],[0,1,2,3,8,2,0],
  [-1,4,0,0,0,3,10],[-1,3,4,0,0,4,6],[-1,2,3,4,0,4,4],[-1,2,2,3,4,3,3]],
 [[-12,14,0,0,0,14,0],[-10,0,14,0,0,12,0],[-9,0,0,14,0,11,0],[-8,0,0,0,14,10,0],
  [-10,12,0,0,0,0,14],[-9,1,12,0,0,0,12],[-8,0,0,12,0,1,11],[-7,0,0,1,12,1,9]],
]
def round2(x, n): return (x + (1 << (n - 1))) >> n
def round2signed(x, n): return round2(x, n) if x >= 0 else -round2(-x, n)
def clip1(x, bd): return max(0, min((1 << bd) - 1, x))

def filter_intra(above, left, mode, w, h, bd):
    # above/left: dicts index -1..w+h-1
    w4, h2 = w >> 2, h >> 1
    pred = [[0] * w for _ in range(h)]
    for i2 in range(h2):
        for j4 in range(w4):
            p = [0] * 7
            for i in range(7):
                if i < 5:
                    if i2 == 0:
                        p[i] = above[(j4 << 2) + i - 1]
                    elif j4 == 0 and i == 0:
                        p[i] = left[(i2 << 1) - 1]
                    else:
                        p[i] = pred[(i2 << 1) - 1][(j4 << 2) + i - 1]
                else:
                    if j4 == 0:
                        p[i] = left[(i2 << 1) + i - 5]
                    else:
                        p[i] = pred[(i2 << 1) + i - 5][(j4 << 2) - 1]
            for i1 in range(2):
                for j1 in range(4):
                    pr = sum(TAPS[mode][(i1 << 2) + j1][i] * p[i] for i in range(7))
                    pred[(i2 << 1) + i1][(j4 << 2) + j1] = clip1(round2signed(pr, 4), bd)
    return pred

def refs(w, h, bd, salt):
    mask = (1 << bd) - 1
    # deliberately rough edges (big jumps between neighbours) so the filter's negative tap drives sums below 0 and
    # above the max: Clip1 at both ends and Round2Signed's negative branch are exercised.
    above = {i: ((i * 97 + salt * 31 + ((i & 1) * 200)) * 37) & mask for i in range(-1, w + h)}
    left = {i: ((i * 53 + salt * 17 + ((i & 2) * 90)) * 41) & mask for i in range(-1, w + h)}
    left[-1] = above[-1]
    return above, left

def checksum(pred, w, h):
    return sum(pred[r][c] * (r * w + c + 1) for r in range(h) for c in range(w))

if __name__ == '__main__':
    cases = [(0, 4, 4, 8, 1), (1, 8, 4, 8, 2), (2, 4, 8, 8, 3), (3, 16, 8, 8, 4), (4, 8, 16, 8, 5),
             (0, 32, 32, 8, 6), (4, 16, 16, 10, 7), (3, 8, 8, 12, 8), (2, 32, 16, 10, 9), (1, 4, 16, 12, 10)]
    for mode, w, h, bd, salt in cases:
        above, left = refs(w, h, bd, salt)
        pred = filter_intra(above, left, mode, w, h, bd)
        flat = [v for row in pred for v in row]
        lo = sum(1 for v in flat if v == 0)
        hi = sum(1 for v in flat if v == (1 << bd) - 1)
        neg = 0
        print('mode=%d w=%d h=%d bd=%d salt=%d cs=%d first=%d last=%d mid=%d zeros=%d maxes=%d' % (
            mode, w, h, bd, salt, checksum(pred, w, h), pred[0][0], pred[h - 1][w - 1], pred[h // 2][w // 2], lo, hi))
