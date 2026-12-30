#!/usr/bin/env -S python3 -P
"""scripts/refs/vp9_pic_ref.py: the pictures of VP9 (8.5, 8.6.2, 8.7, 8.8) from the standard's text, not from src/vp9_*.cyr (0.11.2; those
of inter frames 0.11.3).

  vp9_pic_ref.py read FILE    what vp9_ref.py read says of every frame, with the line p of scripts/refs/vpx_ref.py's trace, its picture
  vp9_pic_ref.py suite        tests/vp9/pics.cyr: what each of the functions a picture is made of gives for numbers at the ends of their
                              ranges, which streams seldom have; tests/vp9_recon.tcyr asks drishti's for the same

vp9_ref.py reads a frame and calls this where the standard has predict_inter( ), predict_intra( ) and reconstruct( ) (6.4.21), and when
all of it is read; it makes the picture a sample at a time, as the text writes it: each transform by its butterflies, every filter by its own
masks. What a value of a transform has no room for (8 + BitDepth bits, 8.6.2 and 8.7.1.1) no conforming stream has: `wide`."""
import importlib.util
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MASK = 0xffffffffffffffff
V, H, D45, D135, D117, D153, D207, D63, TM = range(1, 10)   # the intra modes behind DC_PRED (7.4.5)
COS64 = (16384, 16364, 16305, 16207, 16069, 15893, 15679, 15426, 15137, 14811, 14449, 14053, 13623, 13160, 12665, 12140, 11585, 11003, 10394, 9760, 9102, 8423, 7723,
         7005, 6270, 5520, 4756, 3981, 3196, 2404, 1606, 804, 0)   # 8.7.1.1
SINPI = (0, 5283, 9929, 13377, 15212)   # SINPI_k_9, 8.7.1.6
DCT_DCT, ADST_DCT, DCT_ADST, ADST_ADST = range(4)
WIDE = 'a value that the transform has no room for'


def other(name):
    """another of the ports, which stand beside this one"""
    if name not in sys.modules:
        sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'scripts', 'refs', name + '.py'))
        sys.modules[name] = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(sys.modules[name])
    return sys.modules[name]


def round2(x, n):
    return x + (1 << n - 1) >> n if n else x


def clip3(lo, hi, x):
    return lo if x < lo else hi if x > hi else x


def brev(n, x):
    return sum((x >> i & 1) << n - 1 - i for i in range(n))


def cos64(angle):
    a = angle & 127
    return COS64[a] if a <= 32 else -COS64[64 - a] if a <= 64 else -COS64[a - 64] if a <= 96 else COS64[128 - a]


def sin64(angle):
    return cos64(angle - 32)


# ---------------------------------------------------------------- the transforms of one dimension (8.7.1)

class Line:
    """the arrays T and S, and the functions on them"""

    def __init__(self, values, bits):
        self.T, self.S, self.most, self.wide = list(values), [0] * len(values), 1 << bits - 1, False

    def put(self, i, v):
        self.T[i] = v
        self.wide |= not -self.most <= v < self.most

    def B(self, a, b, angle, flip):
        T = self.T
        if angle & 31 == 16:   # (what a turn of 45 degrees may add up first, before one multiplication for both)
            self.wide |= any(not -self.most <= v < self.most for v in (T[a] + T[b], T[a] - T[b]))
        x, y = T[a] * cos64(angle) - T[b] * sin64(angle), T[a] * sin64(angle) + T[b] * cos64(angle)
        if flip:
            x, y = y, x
        self.put(a, round2(x, 14))
        self.put(b, round2(y, 14))

    def H(self, a, b, flip):
        if flip:
            a, b = b, a
        x, y = self.T[a], self.T[b]
        self.put(a, x + y)
        self.put(b, x - y)

    def SB(self, a, b, angle, flip):
        T, S = self.T, self.S
        S[a], S[b] = T[a] * cos64(angle) - T[b] * sin64(angle), T[a] * sin64(angle) + T[b] * cos64(angle)
        if flip:
            S[a], S[b] = S[b], S[a]

    def SH(self, a, b):
        x, y = self.S[a], self.S[b]
        self.put(a, round2(x + y, 14))
        self.put(b, round2(x - y, 14))

    def dct(self, n):   # 8.7.1.2, 8.7.1.3
        c = list(self.T)
        self.T = [c[brev(n, i)] for i in range(1 << n)]
        self.dct_steps(n)

    def dct_steps(self, n):
        n0, n1, n2, n3 = 1 << n, 1 << n - 1, 1 << n - 2, 1 << n >> 3
        if n == 2:
            self.B(0, 1, 16, 1)
        else:
            self.dct_steps(n - 1)
        for i in range(n2):
            self.B(n1 + i, n0 - 1 - i, 32 - brev(5, n1 + i), 0)
        if n >= 3:
            for i in range(n3):
                for j in range(2):
                    self.H(n1 + 4 * i + 2 * j, n1 + 1 + 4 * i + 2 * j, j)
        if n == 5:
            for i in range(2):
                for j in range(2):
                    self.B(n0 - n + 3 - n2 * j - 4 * i, n1 + n - 4 + n2 * j + 4 * i, 28 - 16 * i + 56 * j, 1)
            for i in range(2):
                for j in range(4):
                    self.H(n1 + n3 * j + i, n1 + n2 - 5 + n3 * j - i, j & 1)
        if n >= 4:
            for i in range((n == 5) + 1):
                for j in range(2):
                    self.B(n0 - n + 2 - i - n2 * j, n1 + n - 3 + i + n2 * j, 24 + 48 * j, 1)
            for i in range(2 * n - 6):
                for j in range(2):
                    self.H(n1 + n2 * j + i, n1 + n2 - 1 + n2 * j - i, j & 1)
        if n >= 3:
            for i in range(n3):
                self.B(n0 - n3 - 1 - i, n1 + n3 + i, 16, 1)
        for i in range(n1):
            self.H(i, n0 - 1 - i, 0)

    def adst_in(self, n):   # 8.7.1.4
        c, n0 = list(self.T), 1 << n
        for i in range(n0 >> 1):
            self.T[2 * i], self.T[2 * i + 1] = c[n0 - 1 - 2 * i], c[2 * i]

    def adst_out(self, n):   # 8.7.1.5
        t = list(self.T)
        for i in range(1 << n):
            v = [i >> n - 1 - k & 1 for k in range(n)]   # a, b, c, d
            self.T[i] = t[sum((v[k] ^ v[k - 1] if k else v[0]) << k for k in range(n))]

    def adst4(self):   # 8.7.1.6
        t, (_, s1, s2, s3, s4) = self.T, SINPI
        v = t[0] - t[2] + t[3]
        self.wide |= not -self.most <= v < self.most
        x0, x1, x2, x3 = s1 * t[0] + s4 * t[2] + s2 * t[3], s2 * t[0] - s1 * t[2] - s4 * t[3], s3 * v, s3 * t[1]
        for i, s in enumerate((x0 + x3, x1 + x3, x2, x0 + x1 - x3)):
            self.put(i, round2(s, 14))

    def adst8(self):   # 8.7.1.7
        self.adst_in(3)
        for i in range(4):
            self.SB(2 * i, 1 + 2 * i, 30 - 8 * i, 1)
        for i in range(4):
            self.SH(i, 4 + i)
        for i in range(2):
            self.SB(4 + 3 * i, 5 + i, 24 - 16 * i, 1)
        for i in range(2):
            self.SH(4 + i, 6 + i)
        for i in range(2):
            self.H(i, 2 + i, 0)
        for i in range(2):
            self.B(2 + 4 * i, 3 + 4 * i, 16, 1)
        self.adst_out(3)
        for i in range(4):
            self.put(1 + 2 * i, -self.T[1 + 2 * i])

    def adst16(self):   # 8.7.1.8
        self.adst_in(4)
        for i in range(8):
            self.SB(2 * i, 1 + 2 * i, 31 - 4 * i, 1)
        for i in range(8):
            self.SH(i, 8 + i)
        for i in range(4):
            self.SB(8 + 2 * i, 9 + 2 * i, 28 - 16 * i, 1)
        for i in range(4):
            self.SH(8 + i, 12 + i)
        for i in range(4):
            self.H(i, 4 + i, 0)
        for i in range(2):
            for j in range(2):
                self.SB(4 + 8 * i + 3 * j, 5 + 8 * i + j, 24 - 16 * j, 1)
        for i in range(2):
            for j in range(2):
                self.SH(4 + 8 * j + i, 6 + 8 * j + i)
        for i in range(2):
            for j in range(2):
                self.H(8 * j + i, 2 + 8 * j + i, 0)
        for i in range(2):
            for j in range(2):
                self.B(2 + 4 * j + 8 * i, 3 + 4 * j + 8 * i, 48 + 64 * (i ^ j), 0)
        self.adst_out(4)
        for i in range(2):
            for j in range(2):
                self.put(1 + 12 * j + 2 * i, -self.T[1 + 12 * j + 2 * i])

    def wht(self, shift):   # 8.7.1.10
        a, c, d, b = (x >> shift for x in self.T)
        a += c
        d -= b
        e = a - d >> 1
        b, c = e - b, e - c
        a -= b
        d += c
        for i, v in enumerate((a, b, c, d)):
            self.put(i, v)

    def adst(self, n):
        {2: self.adst4, 3: self.adst8, 4: self.adst16}[n]()


def inverse(n, coefs, kind, lossless, depth):
    """8.7.2: what is added to the prediction, by rows, from the coefficients { place: value }; and whether a value has no room"""
    n0, bits, wide = 1 << n, 8 + depth, False
    rows = [[0] * n0 for _ in range(n0)]
    for at, v in coefs.items():
        rows[at >> n][at & n0 - 1] = v
        wide |= not -(1 << bits - 1) <= v < 1 << bits - 1

    def through(line, shift, adst):
        nonlocal wide
        if not any(line):
            return line
        t = Line(line, bits)
        if lossless:
            t.wht(shift)
        elif adst:
            t.adst(n)
        else:
            t.dct(n)
        wide |= t.wide
        return t.T
    rows = [through(r, 2, kind in (DCT_ADST, ADST_ADST)) for r in rows]
    cols = [through([r[j] for r in rows], 0, kind in (ADST_DCT, ADST_ADST)) for j in range(n0)]
    shift = 0 if lossless else min(6, n + 2)
    return [[round2(cols[j][i], shift) for j in range(n0)] for i in range(n0)], wide


# ---------------------------------------------------------------- intra prediction (8.5.1)

def intra(mode, size, above, left, corner, have_above, have_left, depth):
    """size x size samples by rows. above: 2 * size samples, left: size of them, corner: aboveRow[ -1 ]"""
    n, lg = range(size), size.bit_length() - 1
    A, L = (lambda i: above[i] if i >= 0 else corner), left

    def avg2(a, b):
        return a + b + 1 >> 1

    def avg3(a, b, c):
        return a + 2 * b + c + 2 >> 2
    p = [[0] * size for _ in n]
    if mode == V:
        return [above[:size] for _ in n]
    if mode == H:
        return [[left[i]] * size for i in n]
    if mode == D207:
        p[size - 1] = [L[size - 1]] * size
        for i in range(size - 1):
            p[i][0] = avg2(L[i], L[i + 1])
        for i in range(size - 2):
            p[i][1] = avg3(L[i], L[i + 1], L[i + 2])
        p[size - 2][1] = L[size - 2] + 3 * L[size - 1] + 2 >> 2
        for i in reversed(range(size - 1)):
            for j in range(2, size):
                p[i][j] = p[i + 1][j - 2]
        return p
    if mode == D45:
        return [[avg3(A(i + j), A(i + j + 1), A(i + j + 2)) if i + j + 2 < size * 2 else A(2 * size - 1) for j in n] for i in n]
    if mode == D63:
        return [[avg3(A(i // 2 + j), A(i // 2 + j + 1), A(i // 2 + j + 2)) if i & 1 else avg2(A(i // 2 + j), A(i // 2 + j + 1)) for j in n] for i in n]
    if mode == D117:
        for j in n:
            p[0][j] = avg2(A(j - 1), A(j))
        p[1][0] = avg3(L[0], A(-1), A(0))
        for j in range(1, size):
            p[1][j] = avg3(A(j - 2), A(j - 1), A(j))
        p[2][0] = avg3(A(-1), L[0], L[1])
        for i in range(3, size):
            p[i][0] = avg3(L[i - 3], L[i - 2], L[i - 1])
        for i in range(2, size):
            for j in range(1, size):
                p[i][j] = p[i - 2][j - 1]
        return p
    if mode == D135:
        p[0][0] = avg3(L[0], A(-1), A(0))
        for j in range(1, size):
            p[0][j] = avg3(A(j - 2), A(j - 1), A(j))
        p[1][0] = avg3(A(-1), L[0], L[1])
        for i in range(2, size):
            p[i][0] = avg3(L[i - 2], L[i - 1], L[i])
        for i in range(1, size):
            for j in range(1, size):
                p[i][j] = p[i - 1][j - 1]
        return p
    if mode == D153:
        p[0][0] = avg2(L[0], A(-1))
        for i in range(1, size):
            p[i][0] = avg2(L[i - 1], L[i])
        p[0][1] = avg3(L[0], A(-1), A(0))
        p[1][1] = avg3(A(-1), L[0], L[1])
        for i in range(2, size):
            p[i][1] = avg3(L[i - 2], L[i - 1], L[i])
        for j in range(2, size):
            p[0][j] = avg3(A(j - 3), A(j - 2), A(j - 1))
        for i in range(1, size):
            for j in range(2, size):
                p[i][j] = p[i - 1][j - 2]
        return p
    if mode == TM:
        return [[clip3(0, (1 << depth) - 1, A(j) + L[i] - A(-1)) for j in n] for i in n]
    if have_left and have_above:
        v = sum(left) + sum(above[:size]) + size >> lg + 1
    elif have_left or have_above:
        v = sum(left if have_left else above[:size]) + (1 << lg - 1) >> lg
    else:
        v = 1 << depth - 1
    return [[v] * size for _ in n]


def neighbours(f, x, y, size, last_x, last_y, have_left, have_above, on_right, depth):
    """aboveRow, leftCol and aboveRow[ -1 ] of the square at x, y of the plane f; on_right: whether what is above on the right counts"""
    base = 1 << depth - 1
    if have_above:
        up = f[y - 1]
        above = [up[min(last_x, x + i)] for i in range(size)]
        above += [up[min(last_x, x + i)] for i in range(size, 2 * size)] if on_right else [above[-1]] * size
        corner = up[min(last_x, x - 1)] if have_left else base + 1
    else:
        above, corner = [base - 1] * 2 * size, base - 1
    return above, [f[min(last_y, y + i)][x - 1] for i in range(size)] if have_left else [base + 1] * size, corner


# ---------------------------------------------------------------- inter prediction (8.5.2)

def mean(values, n):   # round_mv_comp_q2( ), round_mv_comp_q4( ), whose division is towards 0
    v = sum(values)
    return -((-v + n // 2) // n) if v < 0 else (v + n // 2) // n


def chosen(mvs, block, small, sx, sy):   # 8.5.2.1; sx, sy: the subsampling of the plane
    if not small or not sx and not sy:
        of = (block,)
    elif not sx:
        of = (block, block + 2)
    elif not sy:
        of = (block, block + 1)
    else:
        of = (0, 1, 2, 3)
    return tuple(mean([mvs[i][k] for i in of], len(of)) if len(of) > 1 else mvs[block][k] for k in (0, 1))


def kept(v, at, size, n, sub):
    """8.5.2.2 of one part of a vector: v in sixteenths of the plane's samples, cut; at, size, n: MiRow, the block's height and MiRows, or
    those across"""
    far = (4 + (size * 8 >> sub)) << 4   # INTERP_EXTEND, SUBPEL_BITS
    return clip3((-(at * 8 * 16) >> sub) - far, ((n - size - at) * 8 * 16 >> sub) + far - 16, 2 * v >> sub)


def scaled(at, v, sub, ref, size):
    """8.5.2.3 of one dimension: where the block at `at` of its plane begins in the reference, and a sample's step, in sixteenths; ref,
    size: the luma sides of the reference and of the frame"""
    scale = (ref << 14) // size
    base, luma = at * scale >> 14, at << sub
    frac = (16 * luma * scale >> 14) & 15
    return (base << 4) + (v * scale >> 14) + frac, 16 * scale >> 14


def interpolated(f, last_x, last_y, x, y, xs, ys, w, h, filters, depth):
    """8.5.2.4: w x h samples of the plane f from x, y on in steps of xs, ys; filters: subpel_filters[ interp_filter ]"""
    top = (1 << depth) - 1

    def through(taps, v):   # (a taps' row of 128 and zeros is the sample itself)
        return clip3(0, top, round2(sum(a * b for a, b in zip(taps, v)), 7)) if taps[3] != 128 else v[3]
    cols = [(filters[x + xs * c & 15], (x + xs * c >> 4) - (x >> 4)) for c in range(w)]
    across = [clip3(0, last_x, (x >> 4) - 3 + i) for i in range(cols[-1][1] + 8)]
    mid = []
    for r in range(((h - 1) * ys + (y & 15) >> 4) + 8):   # (as many rows as are asked for below)
        row = f[clip3(0, last_y, (y >> 4) + r - 3)]
        row = [row[i] for i in across]
        mid.append([through(taps, row[at:at + 8]) for taps, at in cols])
    out = []
    for r in range(h):
        p = (y & 15) + ys * r
        taps, rows = filters[p & 15], mid[p >> 4:(p >> 4) + 8]
        out.append([through(taps, v) for v in zip(*rows)] if taps[3] != 128 else rows[3])
    return out


# ---------------------------------------------------------------- the loop filter of one line of samples (8.8.5)

def strength(level, sharp):   # 8.8.4: limit, blimit, thresh
    shift = 2 if sharp > 4 else 1 if sharp else 0
    limit = clip3(1, 9 - sharp, level >> shift) if sharp else max(1, level >> shift)
    return limit, 2 * (level + 2) + limit, level >> 4


def masks(p, q, limit, blimit, thresh, size, depth):
    """8.8.5.1. p, q: eight samples, the ones at the edge first (only four of each where size is not 2)"""
    s = depth - 8
    hev = abs(p[1] - p[0]) > thresh << s or abs(q[1] - q[0]) > thresh << s
    m = any(abs(v[i + 1] - v[i]) > limit << s for v in (p, q) for i in range(3)) or abs(p[0] - q[0]) * 2 + abs(p[1] - q[1]) // 2 > blimit << s
    flat = size >= 1 and all(abs(v[i] - v[0]) <= 1 << s for v in (p, q) for i in range(1, 4))
    flat2 = size >= 2 and all(abs(v[i] - v[0]) <= 1 << s for v in (p, q) for i in range(4, 8))
    return hev, not m, flat, flat2


def narrow(p, q, hev, depth):   # 8.8.5.2
    half = 0x80 << depth - 8

    def c(v):
        return clip3(-(1 << depth - 1), (1 << depth - 1) - 1, v)
    ps1, ps0, qs0, qs1 = p[1] - half, p[0] - half, q[0] - half, q[1] - half
    f = c(ps1 - qs1) if hev else 0
    f = c(f + 3 * (qs0 - ps0))
    f1, f2 = c(f + 4) >> 3, c(f + 3) >> 3
    p, q = list(p), list(q)
    q[0], p[0] = c(qs0 - f1) + half, c(ps0 + f2) + half
    if not hev:
        f = round2(f1, 1)
        q[1], p[1] = c(qs1 - f) + half, c(ps1 + f) + half
    return p, q


def broad(p, q, lg):   # 8.8.5.3
    n = (1 << lg - 1) - 1
    at = lambda i: q[i] if i >= 0 else p[-1 - i]
    f = {}
    for i in range(-n, n):
        f[i] = round2(at(i) + sum(at(clip3(-(n + 1), n, i + j)) for j in range(-n, n + 1)), lg)
    return [f.get(-1 - i, v) for i, v in enumerate(p)], [f.get(i, v) for i, v in enumerate(q)]


def filtered(p, q, limit, blimit, thresh, size, depth):
    """8.8.5: what becomes of the samples on both sides of an edge, and which filter it was"""
    hev, some, flat, flat2 = masks(p, q, limit, blimit, thresh, size, depth)
    if not some:
        return p, q, 'none'
    if size == 0 or not flat:
        return narrow(p, q, hev, depth) + ('narrow, high' if hev else 'narrow',)
    if size == 1 or not flat2:
        return broad(p, q, 3) + ('of 8',)
    return broad(p, q, 4) + ('of 16',)


def levels(s):   # 8.8.1: LvlLookup[ segment ][ ref ][ mode ] of the stream s
    out = []
    shift = s.level >> 5
    for i in range(8):
        v = s.level
        f = s.features[i][1] if s.segments else None   # SEG_LVL_ALT_L
        if f is not None:
            v = clip3(0, 63, f if s.absolute else f + s.level)
        if not s.delta:
            out.append([[v] * 2 for _ in range(4)])
        else:
            out.append([[clip3(0, 63, v + (s.ref_delta[r] << shift) + (s.mode_delta[k] << shift if r else 0)) for k in range(2)] for r in range(4)])
    return out


# ---------------------------------------------------------------- a picture

class Picture:
    """CurrFrame; s: the vp9_ref.Stream that reads it"""

    def __init__(self, s):
        self.s, self.wide, self.line = s, False, None
        w, h = (s.cols + 7 & ~7) * 8, (s.rows + 7 & ~7) * 8   # (a transform may reach over the frame's edge)
        self.planes = [[[0] * (w >> x) for _ in range(h >> y)] for x, y in ((0, 0), (s.ssx, s.ssy), (s.ssx, s.ssy))]
        self.type = {}

    def predict(self, m, plane, x, y, have_left, have_above, not_on_right, tx, index):   # 8.5.1
        s, f, size = self.s, self.planes[plane], 4 << tx
        mode = m.uv if plane else m.mode if m.size >= 3 else m.sub[index]
        sx, sy = (s.ssx, s.ssy) if plane else (0, 0)
        last_x, last_y = (s.cols * 8 >> sx) - 1, (s.rows * 8 >> sy) - 1
        above, left, corner = neighbours(f, x, y, size, last_x, last_y, have_left, have_above, not_on_right and tx == 0, s.depth)
        if have_above and tx == 0 and mode in (D45, D63):
            s.saw.add(('above on the right', mode, bool(not_on_right), min(2, max(0, x + 2 * size - 1 - last_x) >> 2)))
        for i, row in enumerate(intra(mode, size, above, left, corner, have_above, have_left, s.depth)):
            f[y + i][x:x + size] = row
        s.saw.add(('predicted', mode, tx, bool(have_above), bool(have_left)))
        if have_above and x + size - 1 > last_x or have_left and y + size - 1 > last_y:
            s.saw.add(('predicted over the edge', mode, tx, x + size - 1 > last_x, y + size - 1 > last_y))

    def inter(self, m, plane, x, y, w, h, block):   # 8.5.2: predict_inter( )
        s, f, preds, see = self.s, self.planes[plane], [], self.s.saw.add
        sx, sy = (s.ssx, s.ssy) if plane else (0, 0)
        high, wide = (max(1, v[m.size] // 2) for v in (s.t.high, s.t.wide))
        for j in range(1 + (m.ref[1] > 0)):
            slot = s.slots[s.index[m.ref[j] - 1]]
            self.wide |= slot.picture.wide
            mv = chosen(m.mvs[j], block, m.size < 3, sx, sy)
            row, col = kept(mv[0], m.row, high, s.rows, sy), kept(mv[1], m.col, wide, s.cols, sx)
            if m.size < 3 and (sx or sy):
                v = [m.mvs[j][i][k] for k in (0, 1) for i in (range(4) if sx and sy else (block, block + 2 - sx))]
                n = len(v) // 2
                see(('mean', n, sum(v[:n]) < 0, abs(sum(v[:n])) % n, sum(v[n:]) < 0, abs(sum(v[n:])) % n))
            if (row, col) != (2 * mv[0] >> sy, 2 * mv[1] >> sx):
                see(('vector cut', row != 2 * mv[0] >> sy, col != 2 * mv[1] >> sx))
            (px, xs), (py, ys) = scaled(x, col, sx, slot.w, s.w), scaled(y, row, sy, slot.h, s.h)
            last_x, last_y = (slot.w + sx >> sx) - 1, (slot.h + sy >> sy) - 1
            def at(px, py):
                return interpolated(slot.picture.planes[plane], last_x, last_y, px, py, xs, ys, w, h, s.t.filters[m.filter], s.depth)
            preds.append(at(px, py))
            if (xs, ys) != (16, 16):   # (in a picture of this one's size nothing is seen of a cut: all of the block is beyond an edge)
                if row != 2 * mv[0] >> sy and at(px, scaled(y, 2 * mv[0] >> sy, sy, slot.h, s.h)[0]) != preds[-1]:
                    see(('the cut shows', 'down', row < 2 * mv[0] >> sy, sy))
                if col != 2 * mv[1] >> sx and at(scaled(x, 2 * mv[1] >> sx, sx, slot.w, s.w)[0], py) != preds[-1]:
                    see(('the cut shows', 'across', col < 2 * mv[1] >> sx, sx))
            see(('moved', m.filter, bool(px & 15), bool(py & 15), xs == 16 and ys == 16, plane > 0, s.depth > 8))
            see(('from outside', px >> 4 < 3, py >> 4 < 3, (px + (w - 1) * xs >> 4) + 4 > last_x, (py + (h - 1) * ys >> 4) + 4 > last_y, xs == 16 and ys == 16))
            see(('step', xs, 0))
            see(('step', ys, 1))
            for at, sub, a, b, down in ((x, sx, slot.w, s.w, 0), (y, sy, slot.h, s.h, 1)):
                scale = (a << 14) // b
                see(('the size', down, a != b, scale == 1 << 14, scale >> 10 == 16, sub and (at << 4) * scale >> 14 & 15 != (at << 5) * scale >> 14 & 15))
            see(('sides', w, h, len(preds), xs == 16 and ys == 16))
        if m.size < 3:
            see(('of a small block', plane > 0, sx, sy, block))
        for i in range(h):
            f[y + i][x:x + w] = preds[0][i] if len(preds) == 1 else [a + b + 1 >> 1 for a, b in zip(preds[0][i], preds[1][i])]

    def reconstruct(self, plane, x, y, tx, coefs, kind):   # 8.6.2
        s, f, most = self.s, self.planes[plane], (1 << self.s.depth) - 1
        add, wide = inverse(tx + 2, coefs, kind, s.lossless, s.depth)
        self.wide |= wide
        s.saw.add(('transformed', tx, 'WHT' if s.lossless else kind))
        for i, row in enumerate(add):
            to = f[y + i]
            for j, v in enumerate(row):
                to[x + j] = clip3(0, most, to[x + j] + v)

    # the loop filter (8.8)

    def loop(self):
        s = self.s
        if not s.level:
            return
        self.lookup = levels(s)
        for row in range(0, s.rows, 8):
            for col in range(0, s.cols, 8):
                for plane in range(3):
                    for way in range(2):
                        self.superblock(plane, way, row, col)

    def superblock(self, plane, way, row, col):   # 8.8.2
        s = self.s
        sx, sy = (s.ssx, s.ssy) if plane else (0, 0)
        sub, length = (sy, 64 >> sx) if way else (sx, 64 >> sy)
        for edge in range(16 >> sub):
            for i in range(0, length, 4):   # (what is asked is the same for four samples)
                x, y = (col * 8 + (i << sx), row * 8 + edge * (4 << sy)) if way else (col * 8 + edge * (4 << sx), row * 8 + (i << sy))
                if x >= 8 * s.cols or y >= 8 * s.rows or not (y if way else x):   # onScreen
                    continue
                r, c = y >> 3 >> sy << sy, x >> 3 >> sx << sx
                m = s.grid[r][c]
                tx = s.uv_tx(m) if plane else m.tx
                block = max(6, m.size) if sub else m.size   # BLOCK_16X16
                at_block = (y % (8 * max(1, s.t.high[block] // 2)) if way else x % (8 * max(1, s.t.wide[block] // 2))) == 0
                if way and sx and s.cols & 1 and edge & 1 and x + 8 >= s.cols * 8:
                    at_tx = False
                else:
                    at_tx = edge % (1 << tx) == 0
                if not (at_block or at_tx and (m.ref[0] <= 0 or not m.skip)):
                    continue
                # 8.8.3
                size = 1 if tx == 0 and edge % 8 == 0 else min(2, tx)
                if size == 2 and (sy and y >> 3 == s.rows - 1 if way else sx and x >> 3 == s.cols - 1):
                    size = 1
                level = self.lookup[m.segment][m.ref[0]][m.mode in (10, 11, 13)]   # 8.8.4
                if not level:
                    continue
                for k in range(4):
                    self.sample(plane, (x >> sx) + (k if way else 0), (y >> sy) + (0 if way else k), way, *strength(level, s.sharp), size)

    def sample(self, plane, x, y, way, limit, blimit, thresh, size):   # 8.8.5
        f, n = self.planes[plane], 8 if size == 2 else 4
        if way:
            p, q = [f[y - 1 - i][x] for i in range(n)], [f[y + i][x] for i in range(n)]
        else:
            p, q = [f[y][x - 1 - i] for i in range(n)], f[y][x:x + n]
        p, q, how = filtered(p, q, limit, blimit, thresh, size, self.s.depth)
        self.s.saw.add(('filtered', how, size, way, plane > 0))
        if how != 'none':
            for i in range(n):
                if way:
                    f[y - 1 - i][x], f[y + i][x] = p[i], q[i]
                else:
                    f[y][x - 1 - i], f[y][x + i] = p[i], q[i]

    def told(self):
        """the line p: each plane, in whole 8x8 of luma; `p -` where a value had no room, for then the standard has no picture"""
        s, out = self.s, 'p'
        if self.wide or self.line:
            return self.line or 'p -'
        for plane, rows in enumerate(self.planes):
            w, h = (s.cols * 8 >> s.ssx, s.rows * 8 >> s.ssy) if plane else (s.cols * 8, s.rows * 8)
            x = 7
            for r in rows[:h]:
                for v in r[:w]:
                    x = (x * 1000003 ^ v) & MASK
            out += ' %016x' % x
        self.line = out
        return out


# ---------------------------------------------------------------- the suite tests/vp9_recon.tcyr: tests/vp9/pics.cyr

class Draw:
    """the numbers of tests/vp9_recon.tcyr: each side draws them in the same order"""

    def __init__(self, seed):
        self.x, self.sum = seed, 7

    def below(self, n):
        self.x = (self.x * 1103515245 + 12345) & 0x7fffffff
        return (self.x >> 8) % n

    def sample(self, depth):   # near one of the ends, or any
        k, top = self.below(3), (1 << depth) - 1
        return self.below(4) if k == 0 else top - self.below(4) if k == 1 else self.below(top + 1)

    def coef(self, depth):   # a small one, an end of what fits or of 32 bits, any
        k, e = self.below(4), 1 << depth + 7
        if k == 0:
            return self.below(81) - 40
        if k == 1:
            return (-e, e - 1, e >> 1, -(e >> 1), 1, 0, -(1 << 31), (1 << 31) - 1)[self.below(8)]
        return self.below(4096) - 2048 if k == 2 else self.below(65536) - 32768

    def fold(self, v):
        self.sum = (self.sum * 1000003 ^ v & 0xffff) & MASK


TYPES = [(2, k) for k in range(5)] + [(3, k) for k in range(4)] + [(4, k) for k in range(4)] + [(5, 0)]


def leaf_transforms(d):
    for i in range(1400):
        depth, (lg, kind) = 8 + 2 * (i % 3), TYPES[i % 14]
        n, w, h, how = 1 << lg, 1 << d.below(lg + 1), 1 << d.below(lg + 1), d.below(4)
        coefs = {}
        for k in range(w * h if how == 3 else (1, 3, 10)[how]):   # (all of a corner of the block, or some places in it)
            at = (k // w) * n + k % w if how == 3 else d.below(h) * n + d.below(w)
            coefs[at] = d.coef(depth)
        add, _ = inverse(lg, coefs, kind & 3, kind == 4, depth)
        for row in add:
            v = d.sample(depth)
            for j, a in enumerate(row):
                d.fold(clip3(0, (1 << depth) - 1, (v ^ j & 3) + a))


def leaf_lines(d):
    """a line of a transform alone, all of what comes out: a sample is cut to its range, and hides what is little beside it"""
    for i in range(7000):
        lg, kind = TYPES[i % 14]
        line = Line([d.coef(12) if d.below(4) else 0 for _ in range(1 << lg)], 64)
        if kind == 4:
            line.wht(i // 14 % 2 * 2)
        elif kind & 1:
            line.adst(lg)
        else:
            line.dct(lg)
        for v in line.T:
            for shift in (0, 16, 32):
                d.fold(v >> shift)


def leaf_intra(d):
    for i in range(3000):
        mode, size, depth = i % 10, 4 << d.below(4), 8 + 2 * d.below(3)
        up, left, right = d.below(8) > 0, d.below(8) > 0, d.below(2) and size == 4
        cols, rows = 4 + 4 * d.below(size // 2 + 1), 4 + 4 * d.below(size // 4 + 1)
        near, e, top = d.below(2), d.sample(depth), (1 << depth) - 1

        def one():
            return min(top, e + d.below(3)) if near else d.sample(depth)
        f = [[one() for _ in range(2 * size + 1)]] + [[one()] for _ in range(size)]
        f = [r + [0] * (2 * size + 1 - len(r)) for r in f]
        above, col, corner = neighbours(f, 1, 1, size, cols, rows, left, up, right, depth)
        for row in intra(mode, size, above, col, corner, up, left, depth):
            for v in row:
                d.fold(v)


def leaf_loop(d):
    for _ in range(4000):
        s, size, level, sharp = 2 * d.below(3), d.below(3), 63 - d.below(63) // (1 + d.below(4)), max(0, d.below(16) - 8)
        for _ in range(4 << d.below(2)):
            how, top = d.below(5), (256 << s) - 1
            e, step = d.below(top + 1), d.below(3 * level + 8) << s
            v = []
            for i in range(16):   # p7 to p0, q0 to q7: any, flat, a step between two that are nearly flat, one that is less so
                x = d.sample(8 + s) if how == 0 else e + (d.below((3, 3, 3, 9, 3)[how]) - 1 << s) + d.below(1 << s) + (step if how > 1 and i > 7 else 0)
                v.append(clip3(0, top, x))
            if how == 4:   # (away from the edge as fast as the limit has it, so that p1 - q1 is as large as it can be)
                sign = 1 - 2 * d.below(2)
                v = [0] * 7 + [e, e + sign * (d.below(66) << s)] + [0] * 7
                for i in range(1, 8):
                    far = level - 1 if i == 1 else 0
                    v[7 - i], v[8 + i] = v[8 - i] - sign * (far + d.below(level + 2 - far) << s), v[7 + i] + sign * (far + d.below(level + 2 - far) << s)
                v = [clip3(0, top, x) for x in v]
            p, q, _ = filtered(v[7::-1], v[8:], *strength(level, sharp), size, 8 + s)
            for x in p[::-1] + q:
                d.fold(x)


def leaf_levels(d):
    class S:
        pass
    for _ in range(600):
        s = S()
        s.level, s.delta, s.segments, s.absolute = d.below(64), d.below(4) > 0, d.below(4) > 0, d.below(2)
        s.ref_delta, s.mode_delta = [d.below(127) - 63 for _ in range(4)], [d.below(127) - 63 for _ in range(2)]
        s.features = [[None, (d.below(127) - 63 if d.below(2) else None)] for _ in range(8)]
        for seg in levels(s):
            for ref in seg:
                for v in ref:
                    d.fold(v)


def leaf_inter(d):
    """blocks out of planes that end anywhere around them, by every filter; four in five of samples that are the highest where a tap of
    the block's first samples is above 0, and else 0, or the other way round: then the sums are as large as they can be; or where the
    taps of the first four together are, so that all four are cut at once"""
    every = other('vp9_ref').Tables().filters
    for i in range(1600):
        depth, filters, most = 8 + 2 * d.below(3), every[d.below(4)], i % 40 == 39   # (most: all the working memory there is)
        w, h = 4 << d.below(3), 4 << d.below(3)
        if d.below(40) == 0:
            w, h = 64, 4 << d.below(5)
        if most:
            w = h = 64
        pw, ph = 1 + d.below(2 * w + 12), 1 + d.below(2 * h + 12)
        xs = ys = 16
        if d.below(3) == 0:
            one, close = d.below(4), d.below(2)   # (one way alone, or both; every step, or 15 to 17)
            xs, ys = [(15 + d.below(3) if close else 1 + d.below(32)) if one != k else 16 for k in (1, 0)]
        px, py = d.below(16 * (pw + w + 16)) - 16 * (w + 8), d.below(16 * (ph + h + 16)) - 16 * (h + 8)
        whole = d.below(6)   # (at whole samples one way, or both)
        px, py = px & ~15 if whole in (0, 2) else px, py & ~15 if whole in (1, 2) else py
        how, turned, top = d.below(5), d.below(2), (1 << depth) - 1
        if most:
            xs, ys, px, py, how = 32, 32, px | 15, py | 15, how & 3
        if how == 4:   # (the smooth filter near a whole sample is the one that can have four below 0 side by side)
            filters, pw, xs = every[1], 2 * w + 12, 16
            px = 16 * (3 + d.below(4)) + (1, 2, 14, 15)[d.below(4)]
        f = []
        for y in range(ph):
            f.append([])
            for x in range(pw):
                j, taps = x - (px >> 4) + 3, filters[px & 15]
                a, b = taps[j & 7] > 0, filters[py & 15][y - (py >> 4) + 3 & 7] > 0
                if how == 4:
                    a = sum(taps[j - i] for i in range(4) if 0 <= j - i < 8) > 0
                f[-1].append(d.sample(depth) if how == 0 else top * ((a, b, a == b, a)[how - 1] ^ turned))
        two, there = d.below(2), d.sample(depth)
        got = interpolated(f, pw - 1, ph - 1, px, py, xs, ys, w, h, filters, depth)
        for i, row in enumerate(got):
            for j, v in enumerate(row):
                d.fold((there ^ i + j & 3) + v + 1 >> 1 if two else v)


def leaf_places(d):
    """where a vector points: half of them near the ones that are cut, into references from a sixteenth of the frame's size to twice it"""
    for _ in range(6000):
        sub, size, n = d.below(2), 1 << d.below(4), 1 + d.below(300)
        at, v = d.below(n), d.below(32767) - 16383
        far, near = 64 + (size * 128 >> sub), d.below(4)
        if near < 2:
            v = ((-(at * 128 >> sub) - far, ((n - size - at) * 128 >> sub) + far - 16)[near] << sub) // 2 + d.below(7) - 3
        v = kept(v, at, size, n, sub)
        frame = 8 * n - d.below(8)
        ref = 1 + d.below(2 * frame)
        if 16 * ref < frame:
            ref = frame
        p, step = scaled((at * 8 >> sub) + 4 * d.below(2), v, sub, ref, frame)
        for x in (v, v >> 16, p, p >> 16, p >> 48, step):
            d.fold(x)
        log = 1 + d.below(2)
        d.fold(mean([d.below(41) - 20 for _ in range(1 << log)], 1 << log))


LEAVES = (leaf_transforms, leaf_intra, leaf_loop, leaf_levels, leaf_lines, leaf_inter, leaf_places)


def suite():
    out = ['# tests/vp9/pics.cyr — made by scripts/refs/vp9_pic_ref.py suite. Not to be edited. What tests/vp9_recon.tcyr is to',
           '# come to in each of its parts, where it stands behind it, and the number drawn last.', 'fn vp_known(i): i64 {']
    for i, leaf in enumerate(LEAVES):
        d = Draw(i + 1)
        leaf(d)
        out.append('    if (i == %d) { return %d; }   # %s' % (i, d.sum - (1 << 64) if d.sum >> 63 else d.sum, leaf.__name__[5:]))
        out.append('    if (i == %d) { return %d; }' % (i + 100, d.x))
    return '\n'.join(out + ['    return 0;', '}'])


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'read':
        ref = other('vp9_ref')
        with open(sys.argv[2], 'rb') as file:
            for lines in ref.read(file.read(), ref.Stream(ref.Tables(), sys.modules['__main__'])):
                print('\n'.join(lines))
    elif sys.argv[1:] == ['suite']:
        print(suite())
    else:
        raise SystemExit(__doc__)
