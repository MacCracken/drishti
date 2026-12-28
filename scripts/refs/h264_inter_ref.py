#!/usr/bin/env python3
"""A spec-literal port of H.264's fractional sample interpolation for a frame (8.4.2.2.1, luma, Figure 8-4, Tables
8-11 / 8-12, Equations 8-239 - 8-261; 8.4.2.2.2, chroma at ChromaArrayType 1, 8-227 - 8-230 and 8-262 - 8-270),
8 bits. Written from the spec text, sample by sample under the spec's own names, not from drishti's
src/h264_recon.cyr: the known answers of tests/h264_recon.tcyr (the corpus of 0.9.1 bite 3 holds the whole inter
path to JM's output; these hold the interpolation alone, in CI).

The reference picture is filled by the LCG of scripts/refs/h264_intra_ref.py, but NOT square (a width / height mix-up
must show): 48 x 32 luma and 24 x 16 Cb, Cr, from x = ( x * 1103515245 + 12345 ) & 0x7fffffff, each sample
( x >> 16 ) & 255, Y then Cb then Cr, rows in order.

The same planes are also filled with PATTERNS that take the filters to both ends of their range, which samples at
random do not reach: pattern 1 is 255 where the product of the two 6-tap filters' signs, centred on column 8 and row 8
(and every 6th from there), is positive and 0 elsewhere, so b1, h1 and j1 reach their greatest values there and their
least ones beside it; pattern 2 is its inverse, so j1 reaches its least; pattern 3 is 255 everywhere.

Usage: h264_inter_ref.py --answers   (print the known answers as Cyrius calls)
       h264_inter_ref.py --blocks    (whole blocks of every size, every fraction digested together; 0.9.3 bite 5)
       h264_inter_ref.py --wp        (8.4.2.3.2's explicit weighting, one list)
       h264_inter_ref.py --temporal  (8.4.1.2.3's temporal direct vectors, frames; 0.9.2 bite 4)
       h264_inter_ref.py --implicit  (8.4.3's implicit weights, frames; 0.9.2 bite 4b)
       h264_inter_ref.py --wp2       (8-276: a bi-predicted sample under explicit or implicit weights; bite 4b)
       h264_inter_ref.py --check     (self-checks)
"""
import sys

W, H = 48, 32            # PicWidthInSamplesL, PicHeightInSamplesL (refPicHeightEffectiveL: a frame)
WC, HC = 24, 16          # PicWidthInSamplesC, PicHeightInSamplesC


def lcg_planes(seed):
    x = seed
    planes = []
    for (w, h) in ((W, H), (WC, HC), (WC, HC)):
        pl = [[0] * w for _ in range(h)]
        for y in range(h):
            for xx in range(w):
                x = (x * 1103515245 + 12345) & 0x7fffffff
                pl[y][xx] = (x >> 16) & 255
        planes.append(pl)
    return planes


def Clip3(lo, hi, v):
    return lo if v < lo else hi if v > hi else v


def Clip1Y(v):
    return Clip3(0, 255, v)


# Table 8-11: ( xDZL, yDZL ) of each integer sample Z
DZ = {'A': (0, -2), 'B': (1, -2), 'C': (0, -1), 'D': (1, -1), 'E': (-2, 0), 'F': (-1, 0), 'G': (0, 0), 'H': (1, 0),
      'I': (2, 0), 'J': (3, 0), 'K': (-2, 1), 'L': (-1, 1), 'M': (0, 1), 'N': (1, 1), 'P': (2, 1), 'Q': (3, 1),
      'R': (0, 2), 'S': (1, 2), 'T': (0, 3), 'U': (1, 3)}


def luma_sample(refY, xIntL, yIntL, xFracL, yFracL):
    """8.4.2.2.1 for one sample."""
    def at(dx, dy):   # (8-239), (8-240)
        return refY[Clip3(0, H - 1, yIntL + dy)][Clip3(0, W - 1, xIntL + dx)]
    Z = {k: at(*d) for k, d in DZ.items()}
    tap = lambda a, b, c, d, e, f: a - 5 * b + 20 * c + 20 * d - 5 * e + f
    # b1 / h1 (8-241, 8-242); s1 the b1 of the row below (through K L M N P Q), m1 the h1 of the column right
    # (through B D H N S U)
    b1 = tap(Z['E'], Z['F'], Z['G'], Z['H'], Z['I'], Z['J'])
    h1 = tap(Z['A'], Z['C'], Z['G'], Z['M'], Z['R'], Z['T'])
    s1 = tap(Z['K'], Z['L'], Z['M'], Z['N'], Z['P'], Z['Q'])
    m1 = tap(Z['B'], Z['D'], Z['H'], Z['N'], Z['S'], Z['U'])
    # j1 (8-245) from the vertical intermediates cc, dd, h1, m1, ee, ff of the columns -2 .. 3 (each a vertical
    # 6-tap over rows -2 .. 3, as h1 is)
    vert = lambda dx: tap(at(dx, -2), at(dx, -1), at(dx, 0), at(dx, 1), at(dx, 2), at(dx, 3))
    cc, dd, ee, ff = vert(-2), vert(-1), vert(2), vert(3)
    j1 = tap(cc, dd, h1, m1, ee, ff)
    # the same j1 by 8-246 (rows -2 .. 3 of horizontal intermediates): "these yield an equal result"
    horiz = lambda dy: tap(at(-2, dy), at(-1, dy), at(0, dy), at(1, dy), at(2, dy), at(3, dy))
    assert j1 == tap(horiz(-2), horiz(-1), b1, s1, horiz(2), horiz(3))
    b = Clip1Y((b1 + 16) >> 5)       # (8-243)
    h = Clip1Y((h1 + 16) >> 5)       # (8-244)
    j = Clip1Y((j1 + 512) >> 10)     # (8-247)
    s = Clip1Y((s1 + 16) >> 5)       # (8-248)
    m = Clip1Y((m1 + 16) >> 5)       # (8-249)
    G, H_, M = Z['G'], Z['H'], Z['M']
    a = (G + b + 1) >> 1             # (8-250)
    c = (H_ + b + 1) >> 1            # (8-251)
    d = (G + h + 1) >> 1             # (8-252)
    n = (M + h + 1) >> 1             # (8-253)
    f = (b + j + 1) >> 1             # (8-254)
    i = (h + j + 1) >> 1             # (8-255)
    k = (j + m + 1) >> 1             # (8-256)
    q = (j + s + 1) >> 1             # (8-257)
    e = (b + h + 1) >> 1             # (8-258)
    g = (b + m + 1) >> 1             # (8-259)
    p = (h + s + 1) >> 1             # (8-260)
    r = (m + s + 1) >> 1             # (8-261)
    table = {(0, 0): G, (0, 1): d, (0, 2): h, (0, 3): n, (1, 0): a, (1, 1): e, (1, 2): i, (1, 3): p,
             (2, 0): b, (2, 1): f, (2, 2): j, (2, 3): q, (3, 0): c, (3, 1): g, (3, 2): k, (3, 3): r}   # Table 8-12
    return table[(xFracL, yFracL)]


def luma_block(refY, xAL, yAL, mv, w=4, h=4):
    """8.4.2.2's luma loop for a w x h block at ( xAL, yAL ) with motion vector mv (quarter samples)."""
    out = []
    for yL in range(h):
        for xL in range(w):
            xIntL = xAL + (mv[0] >> 2) + xL    # (8-223); Python's >> is arithmetic, as the spec's
            yIntL = yAL + (mv[1] >> 2) + yL    # (8-224)
            out.append(luma_sample(refY, xIntL, yIntL, mv[0] & 3, mv[1] & 3))   # (8-225), (8-226)
    return out


def chroma_sample(refC, xC_pic, yC_pic, mvC):
    """8.4.2.2 then 8.4.2.2.2 for the chroma sample whose picture location is ( xC_pic, yC_pic ) = ( xAL / 2 + xC,
    yAL / 2 + yC ): ChromaArrayType 1, a frame (mvCLX = mvLX, 8-221 / 8-222)."""
    xIntC = xC_pic + (mvC[0] >> 3)     # (8-227)
    yIntC = yC_pic + (mvC[1] >> 3)     # (8-228)
    xFracC = mvC[0] & 7                # (8-229)
    yFracC = mvC[1] & 7                # (8-230)
    xA = Clip3(0, WC - 1, xIntC)       # (8-262)
    xB = Clip3(0, WC - 1, xIntC + 1)   # (8-263)
    yA = Clip3(0, HC - 1, yIntC)       # (8-266)
    yC = Clip3(0, HC - 1, yIntC + 1)   # (8-268)
    A, B, C, D = refC[yA][xA], refC[yA][xB], refC[yC][xA], refC[yC][xB]
    return ((8 - xFracC) * (8 - yFracC) * A + xFracC * (8 - yFracC) * B + (8 - xFracC) * yFracC * C
            + xFracC * yFracC * D + 32) >> 6   # (8-270)


def cases():
    """Luma: every one of the 16 fractions at blocks inside the picture, at its corners, and reaching past each
    edge (clamped), with negative and positive vectors; chroma: every one of the 64 fractions at a few places."""
    luma = []
    places = [(8, 8), (0, 0), (44, 28), (0, 28), (44, 0), (12, 4), (28, 28), (36, 12)]
    ints = [(0, 0), (-3, 2), (5, -4), (-40, -40), (40, 40), (1, 1)]
    seed = 7
    for pi, (xa, ya) in enumerate(places):
        for ii, (ix, iy) in enumerate(ints):
            for xf in range(4):
                for yf in range(4):
                    if (xf + yf + pi + ii) % 3 == 0 or (pi == 0 and ii == 0):   # a spread, every fraction at (8, 8)
                        luma.append((seed, xa, ya, ix * 4 + xf, iy * 4 + yf))
    chroma = []
    cplaces = [(4, 4), (0, 0), (23, 15), (7, 0), (15, 15), (20, 3)]
    for ci, (xc, yc) in enumerate(cplaces):
        for xf in range(8):
            for yf in range(8):
                if ci == 0 or (xf + yf + ci) % 4 == 0:
                    ix, iy = [(0, 0), (-2, -3), (3, 2), (-9, 11), (5, -1), (6, 6)][ci]
                    chroma.append((seed, 1 + (xf + yf) % 2, xc, yc, ix * 8 + xf, iy * 8 + yf))
    return luma, chroma


def answers():
    out = []
    planes = lcg_planes(7)
    luma, chroma = cases()
    out.append('    # h264_inter_ref.py --answers: lumakat(seed, xAL, yAL, mvx, mvy, hex of the 16 samples)')
    for (seed, xa, ya, mx, my) in luma:
        v = luma_block(planes[0], xa, ya, (mx, my))
        out.append('    lumakat(%d, %d, %d, %d, %d, "%s");' % (seed, xa, ya, mx, my, ''.join('%02x' % t for t in v)))
    out.append('    # chromakat(seed, plane, x, y, mvx, mvy, sample)')
    for (seed, pl, xc, yc, mx, my) in chroma:
        out.append('    chromakat(%d, %d, %d, %d, %d, %d, %d);' % (seed, pl, xc, yc, mx, my,
                                                                   chroma_sample(planes[pl], xc, yc, (mx, my))))
    return out


def pattern_planes(k):
    neg = lambda t: (t - 8 + 2) % 6 in (1, 4)     # the -5 taps of ( 1, -5, 20, 20, -5, 1 ) centred at 8
    val = {1: lambda x, y: 0 if neg(x) != neg(y) else 255, 2: lambda x, y: 255 if neg(x) != neg(y) else 0,
           3: lambda x, y: 255}[k]
    return [[[val(x, y) for x in range(w)] for y in range(h)] for (w, h) in ((W, H), (WC, HC), (WC, HC))]


def block_cases():
    """Luma blocks of 4, 8 and 16 samples each way and chroma ones of 2, 4 and 8: inside the picture; with the samples
    the filters read (two before the block, three after it) ending exactly on each border and one past it; and far
    outside. ( seed or pattern, w, h, xAL, yAL, the vector's integer part )."""
    luma, chroma = [], []
    for w in (4, 8, 16):
        for h in (4, 8, 16):
            xa, ya = (16, 8) if w == 16 else (20, 12)
            at = [(7, 8, 8), (7, 2, 2), (7, 1, 2), (7, 2, 1), (7, W - w - 6, H - h - 3), (7, W - w - 5, H - h - 3),
                  (7, W - w - 3, H - h - 2), (7, -300, -200), (7, 300, 200), (7, -w - 1, 5), (7, W - 2, H - 1),
                  (1, 8, 8), (2, 8, 8), (3, 8, 8)]
            luma += [(s, w, h, xa, ya, x - xa, y - ya) for (s, x, y) in at]
    for w in (2, 4, 8):
        for h in (2, 4, 8):
            at = [(7, 5, 4), (7, 0, 0), (7, -1, 0), (7, 0, -1), (7, WC - w - 1, HC - h - 1), (7, WC - w, HC - h - 1),
                  (7, WC - w - 1, HC - h), (7, -100, 90), (7, 100, -90), (1, 7, 6), (3, 7, 6)]
            chroma += [(s, 1 + (w + h + x) % 2, w, h, 8, 4, x - 8, y - 4) for (s, x, y) in at]
    return luma, chroma


def digest(d, v):
    for t in v:
        d = (d * 31 + t) % 2147483648
    return d


def blocks():
    planes = {7: lcg_planes(7), 1: pattern_planes(1), 2: pattern_planes(2), 3: pattern_planes(3)}
    luma, chroma = block_cases()
    out = ['    # h264_inter_ref.py --blocks: lumablk(seed or pattern, w, h, xAL, yAL, the vector in whole samples x, y,',
           '    # digest of the samples in raster order at the 16 fractions, yFracL within xFracL)']
    for (s, w, h, xa, ya, ix, iy) in luma:
        d = 0
        for xf in range(4):
            for yf in range(4):
                d = digest(d, luma_block(planes[s][0], xa, ya, (ix * 4 + xf, iy * 4 + yf), w, h))
        out.append('    lumablk(%d, %d, %d, %d, %d, %d, %d, %d);' % (s, w, h, xa, ya, ix, iy, d))
    out.append('    # chromablk(seed or pattern, plane, w, h, x, y, the vector in whole samples x, y, digest at the 64'
               ' fractions)')
    for (s, pl, w, h, xc, yc, ix, iy) in chroma:
        d = 0
        for xf in range(8):
            for yf in range(8):
                d = digest(d, [chroma_sample(planes[s][pl], xc + x, yc + y, (ix * 8 + xf, iy * 8 + yf))
                               for y in range(h) for x in range(w)])
        out.append('    chromablk(%d, %d, %d, %d, %d, %d, %d, %d, %d);' % (s, pl, w, h, xc, yc, ix, iy, d))
    return out


def weighted_one_list(v, w, o, logWD):
    """8.4.2.3.2, a prediction from one list (8-270 .. 8-272 at BitDepth 8: o * ( 1 << ( BitDepth - 8 ) ) is o):
    Clip1( ( ( v * w + 2^( logWD - 1 ) ) >> logWD ) + o ) when logWD >= 1, else Clip1( v * w + o ). The spec's >> of
    a negative product is arithmetic, as Python's is."""
    if logWD >= 1:
        return Clip1Y(((v * w + (1 << (logWD - 1))) >> logWD) + o)
    return Clip1Y(v * w + o)


# weights / offsets / denominators to answer for: the defaults (identity), the ends of 7.4.3.2's ranges (-128 ..
# 127), logWD 0 (no rounding) and 7, negative weights (the arithmetic shift; -1 and -2 are next to the 0
# from which h264_mc_weigh_one weights four samples at a time: 0.9.8), clipping at both ends
WP_CASES = [(1, 0, 0), (32, 0, 5), (128 // 2, 0, 6), (-128, 127, 7), (127, -128, 7), (-3, 200, 0), (5, -9, 0),
            (40, -7, 5), (-40, 255, 5), (13, 3, 3), (127, 127, 1), (-128, -128, 1), (0, 64, 4), (77, 0, 6),
            (-1, 10, 1), (-2, 10, 3)]


def wp_answers():
    """wpkat( w, o, logWD, digest, v of 0, v of 128, v of 255 ): the digest over v = 0..255 of ( d * 31 + out + v )
    mod 2^31."""
    out = ['    # h264_inter_ref.py --wp: wpkat(w, o, logWD, digest over v 0..255, at v 0, 128, 255)']
    for (w, o, ld) in WP_CASES:
        d = 0
        for v in range(256):
            d = (d * 31 + weighted_one_list(v, w, o, ld) + v) % 2147483648
        out.append('    wpkat(%d, %d, %d, %d, %d, %d, %d);' % (w, o, ld, d, weighted_one_list(0, w, o, ld),
                                                              weighted_one_list(128, w, o, ld),
                                                              weighted_one_list(255, w, o, ld)))
    return out


def Abs(x):
    return -x if x < 0 else x


def div(a, b):
    """The spec's "/": integer division with truncation toward zero (5.7: 7 / 4 and -7 / -4 are 1, -7 / 4 is -1)."""
    q = Abs(a) // Abs(b)
    return q if (a < 0) == (b < 0) else -q


def DiffPicOrderCnt(picA, picB):   # (8-207 of 8.2.1, frames: PicOrderCnt( picA ) - PicOrderCnt( picB ))
    return picA - picB


def temporal(currPicOrField, pic0, pic1, long0, mvCol):
    """8.4.1.2.3 for a frame macroblock, given the PicOrderCnt of the current picture, of pic0 = RefPicList0[ refIdxL0 ]
    and of pic1 = RefPicList1[ 0 ], whether refIdxL0 refers to a long-term reference picture, and mvCol: ( mvL0, mvL1 ).
    The spec's >> is arithmetic, as Python's is."""
    if long0 or DiffPicOrderCnt(pic1, pic0) == 0:
        return (mvCol, (0, 0))   # (8-195), (8-196)
    tb = Clip3(-128, 127, DiffPicOrderCnt(currPicOrField, pic0))   # (8-201)
    td = Clip3(-128, 127, DiffPicOrderCnt(pic1, pic0))   # (8-202)
    tx = div(16384 + Abs(div(td, 2)), td)   # (8-197)
    DistScaleFactor = Clip3(-1024, 1023, (tb * tx + 32) >> 6)   # (8-198)
    mvL0 = tuple((DistScaleFactor * c + 128) >> 8 for c in mvCol)   # (8-199)
    mvL1 = tuple(a - c for a, c in zip(mvL0, mvCol))   # (8-200)
    return (mvL0, mvL1)


# ( current POC, pic0's, pic1's, long-term, mvCol ): between the two (the usual), both before or both after the
# current picture (tb past td), negative and odd vectors (the arithmetic shift, the rounding), td odd (Abs( td / 2 )
# truncated), tb and td past -128 .. 127 (clipped), DistScaleFactor past -1024 .. 1023 (clipped), a long-term pic0
# and DiffPicOrderCnt( pic1, pic0 ) 0 (mvCol and 0), the ends of the vector range
TEMPORAL_CASES = [(2, 0, 6, 0, (30, -18)), (7, 2, 4, 0, (69, -28)), (7, 0, 4, 0, (2, 0)), (1, 0, 3, 0, (-5, 7)),
                  (10, 4, 6, 0, (13, -13)), (-3, -8, 5, 0, (-101, 64)), (5, 6, 9, 0, (40, 40)),
                  (300, 0, 2, 0, (17, -3)), (0, 200, -100, 0, (9, 9)), (127, 0, 1, 0, (3, -3)),
                  (-128, 0, 1, 0, (-3, 3)), (4, 0, 8, 1, (-7, 5)), (4, 6, 6, 0, (11, -12)), (4, 2, 2, 1, (1, 1)),
                  (3, 0, 7, 0, (-2048, 2047)), (1, 0, 2, 0, (-1, 1)), (6, 0, 5, 0, (-32768, 32767)),
                  (2, 1, 0, 0, (8, -8)),
                  # (0.9.2 bite 4, from its mutation run) tb 128, one past its clip; td 33 with tb clipped at -128;
                  # td -128 (Abs of a negative half); DistScaleFactor at 1023 with a vector of 256 (the clip shows)
                  (128, 0, -130, 0, (256, -256)), (-140, 0, 33, 0, (256, -256)), (-140, 0, -130, 0, (256, -256)),
                  (-140, 0, -32, 0, (256, -256)),
                  # (the 0.9.2 cut's review) td -9: Abs( td / 2 ) 4 (truncation, not td >> 1); DistScaleFactor clipped
                  # at -1024 with a vector that shows it; the + 32 of 8-198 deciding a step
                  (8, 0, -9, 0, (256, -256)), (-128, 0, 1, 0, (256, -256)), (8, 0, 9, 0, (256, -256)),
                  # (0.9.8) the term Abs( td / 2 ), which no case above and no conformance vector shows: td 34 at tb 26,
                  # DistScaleFactor 196, and 195 without it; td 31 at tb 17 needs all of its 15, td 11 at tb 9 no more
                  # than its 5
                  (26, 0, 34, 0, (256, -256)), (17, 0, 31, 0, (256, -256)), (9, 0, 11, 0, (256, -256))]


def temporal_answers():
    out = ['    # h264_inter_ref.py --temporal: tdkat(cur poc, pic0 poc, pic1 poc, pic0 long-term, mvCol x, y, '
           'mvL0 x, y, mvL1 x, y)']
    for (cur, p0, p1, lt, mv) in TEMPORAL_CASES:
        a, b = temporal(cur, p0, p1, lt, mv)
        out.append('    tdkat(%d, %d, %d, %d, %d, %d, %d, %d, %d, %d);' % (cur, p0, p1, lt, mv[0], mv[1], a[0], a[1],
                                                                          b[0], b[1]))
    return out


def implicit_weights(currPicOrField, pic0, pic1, long0, long1):
    """8.4.3 for implicitModeFlag 1 (weighted_bipred_idc 2, a bi-predicted partition) in a frame, given the
    PicOrderCnt of the current picture, of pic0 = RefPicList0[ refIdxL0 ] and of pic1 = RefPicList1[ refIdxL1 ], and
    whether each is long-term: ( w0C, w1C ) (logWDC 5, o0C = o1C = 0 by 8-277 - 8-279, for every component)."""
    if DiffPicOrderCnt(pic1, pic0) == 0 or long0 or long1:
        return (32, 32)   # (8-280), (8-281)
    tb = Clip3(-128, 127, DiffPicOrderCnt(currPicOrField, pic0))   # (8-201)
    td = Clip3(-128, 127, DiffPicOrderCnt(pic1, pic0))   # (8-202)
    tx = div(16384 + Abs(div(td, 2)), td)   # (8-197)
    DistScaleFactor = Clip3(-1024, 1023, (tb * tx + 32) >> 6)   # (8-198)
    if (DistScaleFactor >> 2) < -64 or (DistScaleFactor >> 2) > 128:
        return (32, 32)
    return (64 - (DistScaleFactor >> 2), DistScaleFactor >> 2)   # (8-282), (8-283)


def weighted_bi(p0, p1, w0, w1, o0, o1, logWD):
    """(8-276) at 8 bits: Clip1( ( ( p0 * w0 + p1 * w1 + 2^logWD ) >> ( logWD + 1 ) ) + ( ( o0 + o1 + 1 ) >> 1 ) )."""
    return Clip1Y(((p0 * w0 + p1 * w1 + (1 << logWD)) >> (logWD + 1)) + ((o0 + o1 + 1) >> 1))


# ( current POC, pic0's, pic1's, pic0 long-term, pic1 long-term ): the current picture between them, both before it
# (pic1 the nearer, then the farther), both after, a negative DistScaleFactor, DistScaleFactor >> 2 past 128 and below
# -64 (32 / 32), equal order counts, each long-term (beside the same pair short-term, whose w1 is 16, not 32: the
# mutation run of 0.9.2 bite 4b found the first long-term cases at a pair whose computed weight IS 32), w1 of -65 and
# 129, one past each end of the range kept (the 0.9.2 cut's review), td odd, tb and td clipped; and (0.9.8) td 34, where
# Abs( td / 2 ) first changes a weight at order counts two a picture (w1 49, and 48 without it)
IMPLICIT_CASES = [(2, 0, 4, 0, 0), (7, 6, 4, 0, 0), (7, 0, 6, 0, 0), (7, 4, 6, 0, 0), (7, 6, 0, 0, 0),
                  (7, 0, 2, 0, 0), (1, 0, 3, 0, 0), (5, 8, 12, 0, 0), (9, 4, 2, 0, 0), (3, 3, 3, 0, 0),
                  (2, 0, 8, 0, 0), (2, 0, 8, 1, 0), (2, 0, 8, 0, 1),
                  (-55, 0, 54, 0, 0), (67, 0, 33, 0, 0), (300, 0, 200, 0, 0), (-50, 100, -100, 0, 0), (4, 0, 9, 0, 0),
                  (-3, 1, 2, 0, 0), (10, 9, 8, 0, 0), (26, 0, 34, 0, 0)]

# ( w0, w1, o0, o1, logWD ): implicit's ( 64 - w, w ) at logWD 5, explicit pairs at the ends of 8-298 (-128 and 128;
# 127 at logWD 7), negative weights (the arithmetic shift), odd and negative offset sums ( o0 + o1 + 1 ) >> 1,
# logWD 0 (2^0 added, >> 1) and 7, clipping at both ends
WP2_CASES = [(32, 32, 0, 0, 5), (96, -32, 0, 0, 5), (-10, 74, 0, 0, 5), (128, 0, 0, 0, 6), (-20, 90, 0, 0, 6),
             (64, 64, 0, 0, 6), (100, 27, -128, 127, 7), (-128, 0, 127, 127, 7), (1, 1, 0, 0, 0), (3, -2, 7, 0, 0),
             (40, -7, -9, -4, 4), (13, 50, 127, 127, 2), (-50, 30, 100, 127, 5), (17, 17, 1, 0, 1)]


def implicit_answers():
    out = ['    # h264_inter_ref.py --implicit: ikat(cur poc, pic0 poc, pic1 poc, pic0 long-term, pic1 long-term, w0, w1)']
    for c in IMPLICIT_CASES:
        out.append('    ikat(%d, %d, %d, %d, %d, %d, %d);' % (c + implicit_weights(*c)))
    return out


def wp2_answers():
    """w2kat( w0, w1, o0, o1, logWD, digest, at (0, 0), (255, 255), (200, 31) ): the digest over p0, p1 = 0..255 of
    ( d * 31 + out + p0 + p1 ) mod 2^31, p0 outer."""
    out = ['    # h264_inter_ref.py --wp2: w2kat(w0, w1, o0, o1, logWD, digest over p0, p1 0..255, at (0, 0), (255, 255),'
           ' (200, 31))']
    for (w0, w1, o0, o1, ld) in WP2_CASES:
        d = 0
        for a in range(256):
            for b in range(256):
                d = (d * 31 + weighted_bi(a, b, w0, w1, o0, o1, ld) + a + b) % 2147483648
        out.append('    w2kat(%d, %d, %d, %d, %d, %d, %d, %d, %d);' % (
            w0, w1, o0, o1, ld, d, weighted_bi(0, 0, w0, w1, o0, o1, ld), weighted_bi(255, 255, w0, w1, o0, o1, ld),
            weighted_bi(200, 31, w0, w1, o0, o1, ld)))
    return out


def lanes():
    """src/h264_inter.cyr's four-lane arithmetic, written out on Python's integers (a sum past 64 bits, or one below 0,
    fails), over every value b1 / h1 and j1 can take (every lane at once: the value, both ends, and one more): the
    biased sums, the shifts and THE CLIP; and h264_mc_weigh_one's, over every sample and weight that takes that path."""
    ONE = 0x0001000100010001

    def word(v):
        assert 0 <= v < 1 << 64
        return v

    def pos(v):
        return v & word(((v >> 15) & ONE) * 0x7FFF)

    def clip(v, bias):   # h264_mc_clip( v + H264_MC_80 ), or _336
        v = pos(word(v + (0x8000 - bias) * ONE))
        return (v | word(((v >> 8) & ONE) * 255)) & 0x00FF00FF00FF00FF

    for t in range(-2550, 10711):
        ts = [t, -2550, 10710, (t * 7) % 13261 - 2550]
        v = sum((x + 2560 + 16) << (16 * i) for i, x in enumerate(ts))
        assert clip((v >> 5) & 0x07FF07FF07FF07FF, 80) == sum(Clip1Y((x + 16) >> 5) << (16 * i) for i, x in enumerate(ts))
    lo, hi = -214200, 475320
    for j in range(lo, hi + 1):
        js = [j, lo, hi, (j * 7 - lo) % (hi - lo + 1) + lo]
        b = [x + 81920 + (256 << 10) + 512 for x in js]
        assert min(b) >= 0 and max(b) < 1 << 32
        v = (((b[0] | b[2] << 32) >> 10) & 0x000003FF000003FF) | ((((b[1] | b[3] << 32) >> 10) & 0x000003FF000003FF) << 16)
        assert clip(v, 336) == sum(Clip1Y((x + 512) >> 10) << (16 * i) for i, x in enumerate(js))
    # the weights 0 .. 127 (128 with an offset of 0 is the identity, taken before); the offsets' both ends, 0 and beside
    for ld in range(8):
        half = (1 << (ld - 1)) if ld >= 1 else 0
        mask = (65535 >> ld) * ONE
        for wt in range(128):
            for v0 in range(0, 256, 2):
                vs = [v0, v0 + 1, 255 - v0, 0 if v0 & 2 else 255]
                q0 = (word(sum(x << (16 * i) for i, x in enumerate(vs)) * wt + half * ONE) >> ld) & mask
                for o in (-128, -1, 0, 1, 127):
                    q = pos(word(q0 + (o + 32768) * ONE))
                    e = pos(word((255 + 32768) * ONE - q))
                    want = sum(weighted_one_list(x, wt, o, ld) << (16 * i) for i, x in enumerate(vs))
                    assert word(255 * ONE - e) == want


def check():
    lanes()
    # 8.4.3 by hand: current 7 between nothing, pic0 6, pic1 4: tb 1, td -2, tx -8192, DistScaleFactor -128 -> w1 -32
    assert implicit_weights(7, 6, 4, 0, 0) == (96, -32)
    # equal weights are the default prediction, ( a + b + 1 ) >> 1
    assert all(weighted_bi(a, b, 32, 32, 0, 0, 5) == (a + b + 1) >> 1 for a in range(0, 256, 5) for b in range(256))
    # the worked examples of 8.4.1.2.3 by hand: tb 2, td 6 -> tx 2731, DistScaleFactor ( 5462 + 32 ) >> 6 = 85
    assert temporal(2, 0, 6, 0, (30, -18)) == ((10, -6), (-20, 12))
    assert div(-7, 4) == -1 and div(-7, -4) == 1 and div(7, 4) == 1
    planes = lcg_planes(7)
    Y = planes[0]
    # an integer vector copies; a vector far outside reads the clamped corner
    assert luma_block(Y, 8, 8, (0, 0)) == [Y[8 + y][8 + x] for y in range(4) for x in range(4)]
    assert luma_block(Y, 0, 0, (-400, -400)) == [Y[0][0]] * 16
    assert chroma_sample(planes[1], 3, 5, (0, 0)) == planes[1][5][3]
    # the patterns reach both ends of b1, h1 and j1 (-2550 .. 10710; -214200 .. 475320)
    tap = lambda v: v[0] - 5 * v[1] + 20 * v[2] + 20 * v[3] - 5 * v[4] + v[5]
    b1 = lambda p, x, y: tap([p[y][x + t] for t in range(-2, 4)])
    j1 = lambda p, x, y: tap([b1(p, x, y + t) for t in range(-2, 4)])
    p1, p2 = pattern_planes(1)[0], pattern_planes(2)[0]
    b1s = [b1(p1, x, y) for y in range(8, 24) for x in range(8, 24)]
    j1s = [j1(p, x, y) for p in (p1, p2) for y in range(8, 24) for x in range(8, 24)]
    assert (min(b1s), max(b1s)) == (-2550, 10710) and (min(j1s), max(j1s)) == (-214200, 475320)
    # a constant picture stays constant at every fraction
    flat = [[77] * W for _ in range(H)]
    for xf in range(4):
        for yf in range(4):
            assert luma_block(flat, 4, 4, (xf, yf)) == [77] * 16
    print('h264_inter_ref: checks pass')


if __name__ == '__main__':
    if '--answers' in sys.argv:
        print('\n'.join(answers()))
    elif '--blocks' in sys.argv:
        print('\n'.join(blocks()))
    elif '--wp' in sys.argv:
        print('\n'.join(wp_answers()))
    elif '--temporal' in sys.argv:
        print('\n'.join(temporal_answers()))
    elif '--implicit' in sys.argv:
        print('\n'.join(implicit_answers()))
    elif '--wp2' in sys.argv:
        print('\n'.join(wp2_answers()))
    else:
        check()
