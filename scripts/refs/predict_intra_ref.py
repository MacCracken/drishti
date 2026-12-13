#!/usr/bin/env python3
"""predict_intra (7.11.2) reference-sample construction, transcribed from the spec text, driving the directional
port (directional_ref.py) on a textured plane; known answers for tests/av1_intra.tcyr's driver edge cases."""
import directional_ref as D
def tex(x, y): return (((x * 41) + (y * 97) + (((x ^ y) & 5) * 60)) * 19) & 255
def predict(mode, delta, w, h, x, y, hl, ha, har, hbl, eef, ft, mi_cols, mi_rows, bd=8):
    maxX = mi_cols * 4 - 1; maxY = mi_rows * 4 - 1
    span = 2 * (w + h) + 8
    A = {i: 0 for i in range(-2, span - 2)}; L = dict(A)
    for i in range(w + h):
        if ha == 0 and hl == 1: A[i] = tex(x - 1, y)
        elif ha == 0 and hl == 0: A[i] = (1 << (bd - 1)) - 1
        else:
            aboveLimit = min(maxX, x + (2 * w if har else w) - 1)
            A[i] = tex(min(aboveLimit, x + i), y - 1)
    for i in range(w + h):
        if hl == 0 and ha == 1: L[i] = tex(x, y - 1)
        elif hl == 0 and ha == 0: L[i] = (1 << (bd - 1)) + 1
        else:
            leftLimit = min(maxY, y + (2 * h if hbl else h) - 1)
            L[i] = tex(x - 1, min(leftLimit, y + i))
    if ha and hl: c = tex(x - 1, y - 1)
    elif ha: c = tex(x, y - 1)
    elif hl: c = tex(x - 1, y)
    else: c = 1 << (bd - 1)
    A[-1] = c; L[-1] = c
    pred, ua, ul = D.directional(A, L, x, y, hl, ha, mode, delta, w, h, maxX, maxY, bd, eef, ft)
    return pred
CASES = [
  (7, 0, 8, 8, 8, 8, 1, 1, 0, 0, 1, 0, 16, 16),     # D203: LeftCol repeats row y+h-1 past h
  (7, 0, 8, 8, 8, 8, 1, 1, 0, 1, 1, 0, 16, 16),     # D203, below-left available: no repeat
  (3, 0, 8, 8, 8, 8, 1, 1, 0, 0, 1, 0, 16, 16),     # D45: AboveRow repeats column x+w-1 past w
  (3, 0, 8, 8, 8, 8, 1, 1, 1, 0, 1, 0, 16, 16),     # D45, above-right available
  (8, 0, 8, 8, 56, 8, 1, 1, 1, 0, 1, 0, 16, 16),    # D67 at the right edge: aboveLimit = maxX
  (7, 2, 8, 8, 8, 56, 1, 1, 0, 1, 1, 0, 16, 16),    # 209 at the bottom edge: leftLimit = maxY
  (4, 0, 8, 8, 8, 8, 1, 0, 0, 0, 1, 1, 16, 16),     # D135, no above: AboveRow = the sample left of the block
  (4, 0, 8, 8, 8, 8, 0, 1, 0, 0, 1, 1, 16, 16),     # D135, no left: LeftCol = the sample above the block
  (6, -1, 16, 4, 16, 4, 1, 1, 0, 0, 1, 0, 16, 16),  # 154, 16x4
]
if __name__ == '__main__':
    for c in CASES:
        pred = predict(*c)
        w, h = c[2], c[3]
        flat = [v for r in pred for v in r]
        print(c, 'cs=%d first=%d last=%d' % (sum(v * (k + 1) for k, v in enumerate(flat)), flat[0], flat[-1]))
