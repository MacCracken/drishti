#!/usr/bin/env -S python3 -P
"""scripts/refs/vp8_pic_ref.py: the pictures of VP8 (RFC 6386 12, 14.5, 15, 18, 9.7) from the standard's text, not from
src/vp8_*.cyr (0.11.0).

  vp8_pic_ref.py read FILE    the lines p of every frame of an IVF file, as scripts/refs/vpx_ref.py has libvpx say them
  vp8_pic_ref.py suite        tests/vp8/leaves.cyr: what each of the small functions a picture is made of gives for numbers at
                              the ends of their ranges, which streams seldom have; tests/vp8_recon.tcyr asks drishti's for the same

vp8_ref.py reads a frame; this makes it, a sample at a time, as the RFC writes it: every block by itself, both passes of a
filter always, every cut where the RFC has one. With it each stream that is drawn has a judge, also where libvpx and ffmpeg both read
something in their own way (`said` there)."""
import importlib.util
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def load(name, *path):
    if name in sys.modules:
        return sys.modules[name]
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = sys.modules[name] = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


ref = load('vp8_ref', 'scripts', 'refs', 'vp8_ref.py')
MASK = 0xffffffffffffffff


def clamp255(v):
    return 0 if v < 0 else 255 if v > 255 else v


# ---------------------------------------------------------------- intra prediction (12.2, 12.3)

def whole(mode, n, A, L, P, up, left):
    """an n x n block by one of the four modes for all of it, by rows. A, L, P: as the RFC names them, with what stands for them outside
    the frame; up, left: whether they are in it"""
    if mode == ref.DC_PRED:
        s, shf = (sum(A) if up else 0) + (sum(L) if left else 0), {16: 4, 8: 3}[n] + (up and left)
        return [[(s + (1 << (shf - 1))) >> shf if up or left else 128] * n for _ in range(n)]
    if mode == ref.V_PRED:
        return [list(A) for _ in range(n)]
    if mode == ref.H_PRED:
        return [[L[r]] * n for r in range(n)]
    return [[clamp255(L[r] + A[c] - P) for c in range(n)] for r in range(n)]


def subblock(mode, A, L, P):
    """subblock_intra_predict. A: eight samples above, L: four on the left"""
    def avg3(x, y, z):
        return (x + y + y + z + 2) >> 2

    def avg2(x, y):
        return (x + y + 1) >> 1
    E = [L[3], L[2], L[1], L[0], P] + A[:4]
    e3, e2 = lambda i: avg3(E[i - 1], E[i], E[i + 1]), lambda i: avg2(E[i], E[i + 1])
    AP, LP = [P] + A, [P] + L
    a3, a2 = lambda i: avg3(AP[i], AP[i + 1], AP[i + 2]), lambda i: avg2(A[i], A[i + 1])
    l3, l2 = lambda i: avg3(LP[i], LP[i + 1], LP[i + 2]), lambda i: avg2(L[i], L[i + 1])
    if mode == ref.B_DC:
        return [[(sum(A[:4]) + sum(L) + 4) >> 3] * 4] * 4
    if mode == ref.B_TM:
        return [[clamp255(L[r] + A[c] - P) for c in range(4)] for r in range(4)]
    if mode == ref.B_VE:
        return [[a3(c) for c in range(4)]] * 4
    if mode == ref.B_HE:
        return [[l3(0)] * 4, [l3(1)] * 4, [l3(2)] * 4, [avg3(L[2], L[3], L[3])] * 4]
    if mode == ref.B_LD:
        d = [a3(i) for i in range(1, 7)] + [avg3(A[6], A[7], A[7])]
        return [d[r:r + 4] for r in range(4)]
    if mode == ref.B_RD:
        return [[e3(4 - r + c) for c in range(4)] for r in range(4)]
    if mode == ref.B_VR:
        return [[e2(4), e2(5), e2(6), e2(7)], [e3(4), e3(5), e3(6), e3(7)], [e3(3), e2(4), e2(5), e2(6)], [e3(2), e3(4), e3(5), e3(6)]]
    if mode == ref.B_VL:
        return [[a2(0), a2(1), a2(2), a2(3)], [a3(1), a3(2), a3(3), a3(4)], [a2(1), a2(2), a2(3), a3(5)], [a3(2), a3(3), a3(4), a3(6)]]
    if mode == ref.B_HD:
        return [[e2(3), e3(4), e3(5), e3(6)], [e2(2), e3(3), e2(3), e3(4)], [e2(1), e3(2), e2(2), e3(3)], [e2(0), e3(1), e2(1), e3(2)]]
    last = avg3(L[2], L[3], L[3])   # B_HU_PRED
    return [[l2(0), l3(1), l2(1), l3(2)], [l2(1), l3(2), l2(2), last], [l2(2), last, L[3], L[3]], [L[3]] * 4]


# ---------------------------------------------------------------- inter prediction (18.1 to 18.3)

def interp(fil, p):
    """one sample from six"""
    return clamp255((sum(a * b for a, b in zip(fil, p)) + 64) >> 7)


def avg(s):
    return (s + 4) >> 3 if s >= 0 else -((-s + 4) >> 3)


def predicted(rows, x, y, w, h, mv, taps, see=None):
    """w x h samples at x, y of a plane by the vector mv (row, column, in eighths) from the plane `rows` of another picture, whose samples
    go on without end outside it. taps: eight filters of six"""
    H, W = len(rows), len(rows[0])
    x, y, hf, vf = x + (mv[1] >> 3), y + (mv[0] >> 3), mv[1] & 7, mv[0] & 7
    at = [min(max(x + i, 0), W - 1) for i in range(-2, w + 3)]
    temp = []
    for r in range(-2, h + 3):
        row = rows[min(max(y + r, 0), H - 1)]
        s = [row[i] for i in at]
        temp.append([interp(taps[hf], s[c:c + 6]) for c in range(w)] if hf else s[2:-3])
    if not vf:   # (the degenerate filter gives the sample itself)
        return temp[2:-3]
    return [[interp(taps[vf], [temp[r + i][c] for i in range(6)]) for c in range(w)] for r in range(h)]


# ---------------------------------------------------------------- the loop filter (15.2 to 15.4)

def c8(v):
    return -128 if v < -128 else 127 if v > 127 else v


def common_adjust(outer, s, k, see=None):
    """s: samples less 128 in a line, k: the first behind the edge. Changes two of them; what it took off"""
    p1, p0, q0, q1 = s[k - 2:k + 2]
    a = (c8(p1 - q1) if outer else 0) + 3 * (q0 - p0)
    if see:
        see(('adjusts', outer, (a > 127) - (a < -128)))
    a = c8(a)
    b, a = c8(a + 3) >> 3, c8(a + 4) >> 3
    if see and (c8(q0 - a) != q0 - a or c8(p0 + b) != p0 + b):
        see(('adjusted past the end', outer))
    s[k], s[k - 1] = c8(q0 - a), c8(p0 + b)
    return a


def simple_segment(s, k, edge, see=None):
    p1, p0, q0, q1 = s[k - 2:k + 2]
    if abs(p0 - q0) * 2 + abs(p1 - q1) // 2 <= edge:
        common_adjust(True, s, k, see)


def normal_segment(s, k, edge, inner, threshold, between, see=None):
    """subblock_filter, or between macroblocks MBfilter, for the eight samples about k"""
    p3, p2, p1, p0, q0, q1, q2, q3 = s[k - 4:k + 4]
    if abs(p0 - q0) * 2 + abs(p1 - q1) // 2 > edge or max(abs(p3 - p2), abs(p2 - p1), abs(p1 - p0), abs(q3 - q2), abs(q2 - q1), abs(q1 - q0)) > inner:
        return
    high = abs(p1 - p0) > threshold or abs(q1 - q0) > threshold
    if see:
        see(('filters', between, high, threshold))
    if not between:
        a = (common_adjust(high, s, k, see) + 1) >> 1
        if not high:
            s[k + 1], s[k - 2] = c8(q1 - a), c8(p1 + a)
    elif high:
        common_adjust(True, s, k, see)
    else:
        w = c8(c8(p1 - q1) + 3 * (q0 - p0))
        for i, by in ((0, 27), (1, 18), (2, 9)):
            a = c8((by * w + 63) >> 7)
            s[k + i], s[k - 1 - i] = c8(s[k + i] - a), c8(s[k - 1 - i] + a)


def limits(level, sharp, key):
    """15.4: the limit at the edges of macroblocks, inside them, the interior limit, the threshold of high variance"""
    inner = level
    if sharp:
        inner = min(inner >> (2 if sharp > 4 else 1), 9 - sharp)
    inner = inner or 1
    if key:
        high = 2 if level >= 40 else 1 if level >= 15 else 0
    else:
        high = 3 if level >= 40 else 2 if level >= 20 else 1 if level >= 15 else 0
    return (level + 2) * 2 + inner, level * 2 + inner, inner, high


class Pictures:
    """the pictures of a stream: each made of what vp8_ref.py's Stream has just read, and the three that are referred to"""

    def __init__(self, tables):
        self.t, self.refs, self.sums = tables, {}, {}
        self.taps = [[f[6 * i:6 * i + 6] for i in range(8)] for f in (tables.sixtap, tables.bilinear)]

    def sum(self, planes):
        if id(planes) not in self.sums:
            x = 7
            for p in planes:
                for row in p:
                    for v in row:
                        x = (x * 1000003 ^ v) & MASK
            self.sums[id(planes)] = x
        return self.sums[id(planes)]

    def make(self, s, key):
        """the frame's line p"""
        self.s, see = s, s.saw.add
        self.planes = [[bytearray(n * s.cols) for _ in range(n * s.rows)] for n in (16, 8, 8)]
        for y in range(s.rows):
            for x in range(s.cols):
                self.macroblock(s.mbs[y][x], x, y, see)
        if s.level:
            for y in range(s.rows):
                for x in range(s.cols):
                    self.filter(s.mbs[y][x], x, y, key, see)
        new = self.planes
        if s.copy_arf:   # 9.7, and reference_frames_update of 20.4: the altref picture first
            self.refs[3] = self.refs[s.copy_arf]
        if s.copy_gf:
            self.refs[2] = self.refs[1 if s.copy_gf == 1 else 3]
        for on, k in ((s.new_gf, 2), (s.new_arf, 3), (s.new_last, 1)):
            if on:
                self.refs[k] = new
        line = 'p ' + ' '.join('%016x' % self.sum(p) for p in (new, self.refs[2], self.refs[3], self.refs[1]))
        self.sums = {k: v for k, v in self.sums.items() if k in map(id, self.refs.values())}
        return line

    def put(self, plane, x, y, rows, residue=None):
        for r, row in enumerate(rows):
            self.planes[plane][y + r][x:x + len(row)] = bytes(row)

    def add(self, plane, x, y, residue, see):
        """14.5"""
        for r in range(4):
            row = self.planes[plane][y + r]
            for c in range(4):
                v = row[x + c] + residue[4 * r + c]
                if v != clamp255(v):
                    see(('residue', plane > 0, v > 0))
                row[x + c] = clamp255(v)

    def macroblock(self, m, x, y, see):
        blocks = [c for _, c in m.blocks]
        y2 = m.y not in (ref.B_PRED, ref.SPLIT)
        if blocks and y2:
            dc = ref.walsh(blocks[0])
            blocks = [[v] + c[1:] for v, c in zip(dc, blocks[1:17])] + blocks[17:]
        residue = [ref.idct(c) if any(c) else None for c in blocks] or [None] * 24
        see(('segment', m.seg))
        if not m.ref:
            for k, n, mode in ((0, 16, m.y), (1, 8, m.uv), (2, 8, m.uv)):
                p, px, py = self.planes[k], n * x, n * y
                if mode == ref.B_PRED:
                    self.subblocks(m, x, y, residue, see)
                    continue
                A = list(p[py - 1][px:px + n]) if y else [127] * n
                L = [p[py + r][px - 1] for r in range(n)] if x else [129] * n
                P = p[py - 1][px - 1] if x and y else 129 if y else 127
                if mode == ref.TM_PRED:
                    see(('TM past', n, min(L) + min(A) < P, max(L) + max(A) - P > 255))
                self.put(k, px, py, whole(mode, n, A, L, P, bool(y), bool(x)))
        else:
            self.inter(m, x, y, see)
        for i, r in enumerate(residue):
            if r is None or i < 16 and m.y == ref.B_PRED:
                continue
            if i < 16:
                self.add(0, 16 * x + 4 * (i & 3), 16 * y + 4 * (i >> 2), r, see)
            else:
                j = i - 16 & 3
                self.add(1 + (i - 16 >> 2), 8 * x + 4 * (j & 1), 8 * y + 4 * (j >> 1), r, see)

    def subblocks(self, m, x, y, residue, see):
        p, W = self.planes[0], 16 * self.s.cols
        beyond = [127] * 4 if not y else [p[16 * y - 1][16 * x + 15]] * 4 if 16 * x + 16 == W else list(p[16 * y - 1][16 * x + 16:16 * x + 20])
        for i in range(16):
            px, py = 16 * x + 4 * (i & 3), 16 * y + 4 * (i >> 2)
            A = list(p[py - 1][px:px + 4]) if py else [127] * 4
            A += beyond if i & 3 == 3 else list(p[py - 1][px + 4:px + 8]) if py else [127] * 4
            L = [p[py + r][px - 1] for r in range(4)] if px else [129] * 4
            P = p[py - 1][px - 1] if px and py else 129 if py else 127
            if m.sub[i] == ref.B_TM:
                see(('B_TM past', min(L) + min(A[:4]) < P, max(L) + max(A[:4]) - P > 255))
            self.put(0, px, py, subblock(m.sub[i], A, L, P))
            if residue[i]:
                self.add(0, px, py, residue[i], see)

    def inter(self, m, x, y, see):
        old, version = self.refs[m.ref], self.s.version
        taps = self.taps[version != 0]
        if m.y != ref.SPLIT:
            pieces, mvs = [(0, 0, 16, m.mv)], [m.mv] * 16
        else:
            pieces, mvs = [(4 * (i & 3), 4 * (i >> 2), 4, m.mvs[i]) for i in range(16)], m.mvs
        for dx, dy, n, mv in pieces:
            self.put(0, 16 * x + dx, 16 * y + dy, predicted(old[0], 16 * x + dx, 16 * y + dy, n, n, mv, taps))
        for i, first in enumerate((0, 2, 8, 10)):
            mv = [ref.s16(avg(sum(mvs[first + k][c] for k in (0, 1, 4, 5)))) & (~7 if version == 3 else ~0) for c in (0, 1)]
            px, py = 8 * x + 4 * (i & 1), 8 * y + 4 * (i >> 1)
            for k in (1, 2):
                self.put(k, px, py, predicted(old[k], px, py, 4, 4, mv, taps))

    def level(self, m):   # 9.3, 9.4, calculate_filter_parameters of 20.6
        s = self.s
        v = s.level
        if s.seg:
            v = min(max(s.seg_lf[m.seg] + (0 if s.seg_abs else v), 0), 63)
        if s.adjust:
            v += s.lf_ref[m.ref]
            if not m.ref:
                v += s.lf_mode[0] if m.y == ref.B_PRED else 0
            else:
                v += s.lf_mode[{ref.ZERO: 1, ref.SPLIT: 3}.get(m.y, 2)]
        return min(max(v, 0), 63)

    def filter(self, m, x, y, key, see):   # 15.1
        level = self.level(m)
        if not level:
            return
        for at in (15, 20, 40):
            if level in (at - 1, at):
                see(('level at', level, key, self.s.simple))
        edge, sub, inner, high = limits(level, self.s.sharp, key)
        insides = m.any or m.y in (ref.B_PRED, ref.SPLIT)
        for k, n in ((0, 16), (1, 8), (2, 8)):
            if k and self.s.simple:
                return
            p, px, py = self.planes[k], n * x, n * y
            for down in (0, 1):
                for i in range(0, n, 4):
                    if i and not insides or not i and not (y if down else x):
                        continue
                    limit, between = (sub, False) if i else (edge, True)
                    for j in range(n):
                        if down:
                            rows = range(max(py + i - 4, 0), py + i + 4)
                            line = [p[r][px + j] - 128 for r in rows]
                        else:
                            line = [v - 128 for v in p[py + j][px + i - 4:px + i + 4]]
                        if self.s.simple:
                            simple_segment(line, 4, limit, see)
                        else:
                            normal_segment(line, 4, limit, inner, high, between, see)
                        if down:
                            for r, v in zip(rows, line):
                                p[r][px + j] = v + 128
                        else:
                            p[py + j][px + i - 4:px + i + 4] = bytes(v + 128 for v in line)


# ---------------------------------------------------------------- tests/vp8/leaves.cyr: the functions by themselves

class Draw:
    """the numbers of tests/vp8_recon.tcyr: each side draws them in the same order"""

    def __init__(self, seed):
        self.x, self.sum = seed, 7

    def below(self, n):
        self.x = (self.x * 1103515245 + 12345) & 0x7fffffff
        return (self.x >> 8) % n

    def coef(self):   # of 16 bits: a small one, one of the ends, any
        k = self.below(4)
        if k == 0:
            return self.below(81) - 40
        if k == 1:
            return (-32768, -32767, 32767, 32766, 16384, -16384, 1, 0)[self.below(8)]
        return self.below(4096) - 2048 if k == 2 else self.below(65536) - 32768

    def sample(self):
        k = self.below(3)
        return self.below(4) if k == 0 else 252 + self.below(4) if k == 1 else self.below(256)

    def fold(self, v):
        self.sum = ((self.sum * 1000003) ^ (v & 0xffff)) & MASK


def leaf_transforms(d, tables):
    for _ in range(4000):
        few = d.below(3)
        c = [d.coef() if few or i % 5 == 0 else 0 for i in range(16)]
        p = [d.sample() for _ in range(16)]
        for a, b in zip(p, ref.idct(c)):
            d.fold(clamp255(a + b))
        for a in p:
            d.fold(clamp255(a + ((c[0] + 4) >> 3)))
        for v in ref.walsh(c):
            d.fold(v)


def leaf_intra(d, tables):
    for i in range(600):
        n, mode, up, left = (16, 8)[i & 1], i // 2 % 4, i // 8 % 2, i // 16 % 2
        near = d.below(2)   # (all of them at one end, or drawn one by one)
        e = d.sample()
        P, A, L = (e if near else d.sample() for _ in range(1)), [], []
        P = list(P)[0]
        A = [min(e + d.below(3), 255) if near else d.sample() for _ in range(n)]
        L = [max(e - d.below(3), 0) if near else d.sample() for _ in range(n)]
        for row in whole(mode, n, A if up else [127] * n, L if left else [129] * n, P if up and left else 129 if up else 127, bool(up), bool(left)):
            for v in row:
                d.fold(v)
    for i in range(3000):
        P, A, L = d.sample(), [d.sample() for _ in range(8)], [d.sample() for _ in range(4)]
        for row in subblock(i % 10, A, L, P):
            for v in row:
                d.fold(v)


def leaf_inter(d, tables):
    W, H = 32, 48
    taps = Pictures(tables).taps
    for i in range(1536):
        if i % 64 == 0:
            ends = d.below(3)
            rows = [bytearray(d.below(2) * 255 if ends else d.sample() for _ in range(W)) for _ in range(H)]
        n = (16, 8, 4)[i // 64 % 3]
        x, y = 4 * d.below(W // 4 - n // 4 + 1), 4 * d.below(H // 4 - n // 4 + 1)
        far = d.below(4)
        mv = tuple((((d.below(65536) - 32768) if far == 0 else 8 * (d.below(80) - 40)) & ~7) + k for k in (i & 7, i >> 3 & 7))
        for row in predicted(rows, x, y, n, n, mv, taps[i // 768]):
            for v in row:
                d.fold(v)


def leaf_loop(d, tables):
    for i in range(6000):
        whole_, kind = d.below(2), d.below(3)
        base, spread = d.sample(), (3, 12, 256)[d.below(3)]
        line = [clamp255(base + d.below(2 * spread + 1) - spread) for _ in range(8)]
        if d.below(2):   # a step at the edge
            step = d.below(256)
            line[4:] = [clamp255(v + step - 128) for v in line[4:]]
        limit, inner, high = d.below(256) if d.below(2) else 600, d.below(64) if d.below(2) else 255, d.below(4)
        s = [v - 128 for v in line]
        if kind == 0:
            simple_segment(s, 4, limit)
        else:
            normal_segment(s, 4, limit, inner, high, bool(whole_))
        for v in s:
            d.fold(v + 128)


def leaf_level(d, tables):
    """a macroblock with neighbours, by every level and sharpness, on key frames and others, by both filters; and every way to a level"""
    made, m = Pictures(tables), ref.Mb()
    s = made.s = ref.Stream(tables)
    s.cols = s.rows = 2
    s.seg = s.adjust = s.seg_abs = 0
    m.any, m.seg, m.y = False, 0, ref.V_PRED
    for level in range(64):
        for sharp in range(8):
            made.planes = [[bytearray(128 + d.below(9) + (r >> 2) * 3 + d.below(2) * d.below(24) for _ in range(n)) for r in range(n)] for n in (32, 16, 16)]
            s.level, s.sharp, s.simple, m.any = level, sharp, d.below(8) == 0, d.below(4) > 0
            made.filter(m, 1, 1, bool(d.below(2)), lambda _: None)
            for p in made.planes:
                for row in p:
                    for v in row:
                        d.fold(v)
    s.seg_lf, s.lf_ref, s.lf_mode = [0] * 4, [0] * 4, [0] * 4
    for _ in range(4000):
        s.level, s.seg, s.seg_abs, s.adjust, m.seg = 1 + d.below(63), d.below(4) > 0, d.below(2), d.below(4) > 0, d.below(4)
        for o in (s.seg_lf, s.lf_ref, s.lf_mode):
            o[:] = [d.below(127) - 63 for _ in range(4)]
        m.ref = d.below(4)
        m.y = (ref.NEAREST, ref.NEAR, ref.ZERO, ref.NEW, ref.SPLIT)[d.below(5)] if m.ref else d.below(5)
        d.fold(made.level(m))


def leaf_factors(d, tables):
    s = ref.Stream(tables)
    for _ in range(4000):
        s.q, s.seg, s.seg_abs = d.below(128), d.below(2), d.below(2)
        s.seg_q, s.q_delta = [d.below(255) - 127 for _ in range(4)], [d.below(31) - 15 for _ in range(5)]
        for seg in range(4):
            y, y2, uv, _ = s.factors(seg)
            for v in y + y2 + uv:
                d.fold(v)


LEAVES = (leaf_transforms, leaf_intra, leaf_inter, leaf_loop, leaf_level, leaf_factors)


def suite():
    tables = ref.Tables()
    out = ['# tests/vp8/leaves.cyr — made by scripts/refs/vp8_pic_ref.py suite. Not to be edited. What tests/vp8_recon.tcyr is to',
           '# come to in each of its parts, where it stands behind it, and the number drawn last.', 'fn vl_known(i): i64 {']
    for i, leaf in enumerate(LEAVES):
        d = Draw(i + 1)
        leaf(d, tables)
        out.append('    if (i == %d) { return %d; }   # %s' % (i, ref.s64(d.sum), leaf.__name__[5:]))
        out.append('    if (i == %d) { return %d; }' % (i + 100, d.x))
    return '\n'.join(out + ['    return 0;', '}'])


def read(data):
    """the line p of every frame of an IVF file"""
    s = ref.Stream(ref.Tables())
    pictures = Pictures(s.t)
    for f, _ in zip(ref.ivf_frames(data), ref.read(data, s)):
        yield pictures.make(s, not f[0] & 1)


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == 'read':
        with open(a[1], 'rb') as f:
            print('\n'.join(read(f.read())))
    elif a == ['suite']:
        print(suite())
    else:
        raise SystemExit(__doc__)
