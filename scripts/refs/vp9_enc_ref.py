#!/usr/bin/env -S python3 -P
"""scripts/refs/vp9_enc_ref.py: whether drishti's VP9 encoder chose as it says it does: the rules stated in src/vp9_enc.cyr, src/vp9_enc_p.cyr and
src/vp9_me.cyr, worked out again over the port of the standard (vp9_ref.py reads, vp9_pic_ref.py makes the pictures) and the transforms derived in vp9_fwd_ref.py. No decoder
can judge this: a stream with the worse of two modes decodes as well.

  vp9_enc_ref.py judge STREAM.ivf SOURCE.yuv [name=number ...]    settings as the driver has them (programs/vp9-enc.cyr): all that differ from its own
  vp9_enc_ref.py suite        tests/vp9/encoded.cyr: of clips made by a rule that tests/vp9_enc.tcyr has too, what build/drishti-vp9-enc makes,
                              once each stream has passed the judge and the port's pictures are the encoder's own

It is a second encoder: it takes the source, and decides each superblock over the picture as it comes to be, by the least J = D * 4096 + lambda * R / 256,
the first of those that are as good; then every block that the port reads out of the stream has to be the one it decided, with its size, transform,
modes and every coefficient. Then the frame: each probability that is sent is the one that costs least with what says so, and the
filter's level is where the search ends. And each setting has done what it says: `headers` holds every frame's header to what was asked
for, by the port's reading of it, in streams of any size."""
import functools
import importlib.util
import math
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def load(name):
    if name not in sys.modules:
        sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'scripts', 'refs', name + '.py'))
        sys.modules[name] = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(sys.modules[name])
    return sys.modules[name]


ref, pic, fwd = load('vp9_ref'), load('vp9_pic_ref'), load('vp9_fwd_ref')
COST = [2048] + [math.floor(256 * math.log2(256 / n) + 0.5) for n in range(1, 257)]   # of a value whose odds are n in 256, 1/256 of a bit
PART, SUB, TX, YMODE, UVMODE, LOOP, INTER, FULL = 1, 2, 4, 8, 16, 32, 64, 256
SCENE, ALL = 512, 639
YMODES, SUBMODES, UVMODES, ROUND, LAMBDA = 4, 5, 3, 48, 80
VECTORS, GOLDEN, PARTS, OWN, FINE = 2, 4, 12, 10, 200
ENOUGH = 6   # of 8192: how much of the squared factor a sample's squared error may be where a square is not divided
HEX, AROUND, LONG = 16, 2, 16376   # the search's
MOST = 1 << 62
WHOLE, HALVES, BESIDE, FOUR = range(4)


class Wrong(Exception):
    pass


def bit(p, b):
    return COST[256 - p if b else p]


def way(t, leaf, start=0):
    """the bools that lead to a leaf of a tree: (which probability, 0 or 1) each"""
    for b in (0, 1):
        v = t[start + b]
        if v <= 0:
            if -v == leaf:
                return [(start >> 1, b)]
        else:
            more = way(t, leaf, v)
            if more is not None:
                return [(start >> 1, b)] + more
    return None


class Memo(dict):
    def __missing__(self, k):
        self[k] = got = way(TREES[k[0]], k[1])
        return got


TREES = dict(binary=ref.BINARY, inter=ref.INTER_MODE, filter=ref.INTERP_FILTER, joint=ref.MV_JOINT, cls=ref.MV_CLASS, fr=ref.MV_FR, mode=ref.INTRA_MODE, partition=ref.PARTITION, token=ref.TOKEN, tx8=ref.TX8, tx16=ref.TX16, tx32=ref.TX32)
WAYS = Memo()


def tree(name, p, leaf):
    return sum(bit(p[i], b) for i, b in WAYS[name, leaf])


def satd4(d):
    """the 16 sums of a 4x4 block's differences by Hadamard's matrix, their magnitudes, halved"""
    def turn(a, b, c, e):
        s, t, u, v = a + b, a - b, c + e, c - e
        return s + u, t + v, s - u, t - v
    rows = [turn(*r) for r in d]
    return sum(abs(v) for col in zip(*rows) for v in turn(*col)) >> 1


def satd(a, b):
    """...of blocks of any size: 4x4 by 4x4"""
    return sum(satd4([[a[y + i][x + j] - b[y + i][x + j] for j in range(4)] for i in range(4)]) for y in range(0, len(a), 4) for x in range(0, len(a[0]), 4))


def sse(a, b):
    return sum((u - v) ** 2 for r, t in zip(a, b) for u, v in zip(r, t))


class Block:
    """a block that is decided"""

    def __init__(self, row, col, size):
        self.row, self.col, self.size = row, col, size
        self.tx = self.skip = self.uv = self.mode = self.filter = 0
        self.mvs = [[(0, 0)] * 4, [(0, 0)] * 4]
        self.sub = [0] * 4
        self.levels = self.how = ([], [])   # of luma and of chroma: of each transform (its levels in the order of the scan, its coefficients by place),
        # and (its size, its scan, its context)
        self.ref, self.segment = [ref.INTRA, 0], 0     # (for the port's loop filter)


class Tried:
    """what a plane comes to with one mode: sums, contexts, transforms, samples"""

    def __init__(self, say, near):
        self.sse, self.rate, self.say, self.any, self.levels, self.how, self.near = 0, say, say, 0, [], [], near


class Blind:
    def add(self, _):
        pass


class Grid(dict):
    """the blocks by the 8x8 they cover: grid[ row, column ], and grid[ row ][ column ] as the port asks"""
    def __missing__(self, row):
        return Row(self, row)


class Row:
    def __init__(self, grid, row):
        self.grid, self.row = grid, row

    def __getitem__(self, col):
        return self.grid.get((self.row, col))


class View(ref.Stream):
    """the port over a picture that is being decided: contexts and vectors of a block by those beside it. s: the port that has read the
    frame; had: what that one had before it"""
    def __init__(self, s, had, grid):
        for name in ('t', 'rows', 'cols', 'tile_cols', 'hp', 'use_prev', 'bias', 'index', 'reference_mode'):
            setattr(self, name, getattr(s, name))
        self.near = [None, None]
        if self.reference_mode:
            self.fixed, self.var = s.fixed, s.var
        self.prev, self.slots, self.grid, self.saw = had['prev'], had['slots'], grid, Blind()


class Before:
    """what an inter frame is decided with: the port's state before it, how many pictures may be referred to, and the vectors found last"""
    def __init__(self, s, refs, hints):
        self.s, self.had, self.refs, self.hints = s, s.had, refs, hints
        self.best = 1   # the picture that the 8x8 decided last seemed best from


class Encoder:
    def __init__(self, t, src, w, h, q, decide, tiles, rows, before=None):
        self.t, self.src, self.q, self.decide = t, src, q, decide
        self.w, self.h, self.cols, self.rows = w, h, w + 7 >> 3, h + 7 >> 3
        self.lossless = q == 0
        self.dc, self.ac = t.dc_q[8][q], t.ac_q[8][q]
        self.lam = self.ac * self.ac * LAMBDA >> 4
        self.root = math.isqrt(self.lam)
        self.before, self.p = before, ref.copied(before.had['saved'] if before else t.default)
        self.cells, self.sums, self.apart = {}, {}, {}
        self.tx_mode = 0 if self.lossless else 4 if decide & TX else 3
        self.rec = [[[0] * len(r) for r in p] for p in src]
        wide = self.cols + 7 & ~7
        self.above = [[0] * (2 * wide + 16), [0] * (wide + 8), [0] * (wide + 8)]
        self.above_part = [0] * (wide + 8)
        self.grid, self.blocks, self.costs, self.refused = Grid(), [], {}, 0   # refused: transforms worth their bits that a decoder may have no room for
        sb = self.cols + 7 >> 3
        self.view = View(before.s, before.had, self.grid) if before else None
        least, most = 0, 1
        while 64 << least < sb:
            least += 1
        while sb >> most >= 4:
            most += 1
        self.tile_cols, self.tile_rows = min(max(tiles, least), most - 1), rows

        def at(i, n, log):
            return min((i * (n + 7 >> 3) >> log) << 3, n)
        for i in range(1 << self.tile_rows):
            for k in range(1 << self.tile_cols):
                self.col0 = at(k, self.cols, self.tile_cols)
                if before:
                    self.view.col0, self.view.col1 = self.col0, at(k + 1, self.cols, self.tile_cols)
                for r in range(at(i, self.rows, self.tile_rows), at(i + 1, self.rows, self.tile_rows), 8):
                    self.left, self.left_part = [[0] * 16, [0] * 8, [0] * 8], [0] * 8
                    for c in range(self.col0, at(k + 1, self.cols, self.tile_cols), 8):
                        self.square(r, c, 3, MOST)

    def cost(self, d, r):
        return (d << 12) + (self.lam * r >> 8)

    # -------------------------------- a transform

    def tokens(self, tx, plane, kind, ctx, levels):
        """what each place of a transform says: (band, context, whether more_coefs is asked, the level or None for no more)"""
        t, n, cache, out, check = self.t, 4 << tx, {}, [], True
        scan, bands = t.scans[tx, kind], t.band8 if tx else t.band4
        for c, pos in enumerate(scan):
            if c:
                i, j = divmod(pos, n)
                over, before = pos - n, pos - 1
                if i and j:
                    two = (over, over) if kind == 'col' else (before, before) if kind == 'row' else (over, before)
                else:
                    two = (over, over) if i else (before, before)
                ctx = 1 + cache[two[0]] + cache[two[1]] >> 1
            if c == len(levels):
                return out + [(bands[c], ctx, True, None)]
            a = abs(levels[c])
            out.append((bands[c], ctx, check, a))
            cache[pos] = (a > 0) + (a > 1) + (a > 2) + (a > 4) + (a > 10)
            check = a > 0
        return out

    def token(self, probs, band, ctx, check, a):
        """what one of them costs"""
        key = probs, band, ctx, check, a
        if key not in self.costs:
            p = self.p['coef'][probs[0]][probs[1]][probs[2]][band][ctx]
            if a is None:
                v = bit(p[0], 0)
            else:
                token = (a > 0) + (a > 1) + (a > 2) + (a > 3) + (a > 4) + (a > 6) + (a > 10) + (a > 18) + (a > 34) + (a > 66)
                v = (bit(p[0], 1) if check else 0) + tree('token', ref.Stream.pareto(self, p), token)
                if a:
                    cat, _, least = self.t.extra[token]
                    bits = ref.CAT[cat]
                    v += 256 + sum(bit(q, a - least >> len(bits) - 1 - k & 1) for k, q in enumerate(bits))
            self.costs[key] = v
        return self.costs[key]

    def weigh(self, tx, plane, kind, ctx, levels, inter=0):
        probs = tx, int(plane > 0), inter
        return sum(self.token(probs, *v) for v in self.tokens(tx, plane, kind, ctx, levels))

    def inside(self, plane, x, y, n):
        """how much of the n samples across and down from x, y of a plane is in the frame's 8x8"""
        s = plane > 0
        return min(n, (self.cols * 8 >> s) - x), min(n, (self.rows * 8 >> s) - y)

    def predicted(self, plane, x, y, tx, mode, up, left, right):
        s = plane > 0
        a, l, corner = pic.neighbours(self.rec[plane], x, y, 4 << tx, (self.cols * 8 >> s) - 1, (self.rows * 8 >> s) - 1, left, up, right and tx == 0, 8)
        return pic.intra(mode, 4 << tx, a, l, corner, up, left, 8)

    def put(self, plane, x, y, rows):
        for r, v in zip(self.rec[plane][y:], rows):
            r[x:x + len(v)] = v

    def step(self, got, plane, m, x, y, x0, y0, tx, mode, right):
        """the transform at x, y (samples of the plane) of the block that begins at x0, y0"""
        n, near = 4 << tx, got.near[max(0, plane - 1)]
        w, h = self.inside(plane, x, y, n)
        inter = int(m.ref[0] > ref.INTRA)
        if inter:   # it is there already; outside the frame's 8x8 its last samples again
            pred = [r[x:x + w] + r[x + w - 1:x + w] * (n - w) for r in self.rec[plane][y:y + h]]
            pred += pred[-1:] * (n - h)
        else:
            pred = self.predicted(plane, x, y, tx, mode, self.up is not None or y > y0, self.beside is not None or x > x0, right)
        src = [r[x:x + n] for r in self.src[plane][y:y + n]]

        def error(rows):
            return sse([r[:w] for r in rows[:h]], [r[:w] for r in src[:h]])
        kind = fwd.WHT if self.lossless else 0 if plane or tx == 3 or inter else ref.TXFM[mode]
        order = 'default' if plane or tx == 3 or self.lossless or inter else ref.KIND[mode]
        coefs = fwd.transform([[a - b for a, b in zip(r, t)] for r, t in zip(src, pred)], tx + 2, kind)
        lev, c = fwd.quantized(coefs, tx + 2, kind, self.dc, self.ac, ROUND, self.t.scans[tx, order])
        i, j, step = x - x0 >> 2, y - y0 >> 2, 1 << tx
        ctx = any(near[0][i:i + step]) + any(near[1][j:j + step])
        d, rate = error(pred), self.weigh(tx, plane, order, ctx, [], inter)
        out = pred
        if lev:
            add, _ = pic.inverse(tx + 2, c, kind & 3, self.lossless, 8)
            made = [[min(255, max(0, a + b)) for a, b in zip(r, t)] for r, t in zip(pred, add)]
            dd, rr = error(made), self.weigh(tx, plane, order, ctx, lev, inter)
            worth, fits = self.lossless or self.cost(dd, rr) < self.cost(d, rate), fwd.fits(c, tx + 2, kind)
            self.refused += worth and not fits
            if worth and fits:
                d, rate, out = dd, rr, made
            else:
                lev, c = [], {}
        self.put(plane, x, y, out)
        for v, at, some in ((near[0], i, (w + 3) // 4), (near[1], j, (h + 3) // 4)):
            for k in range(step):
                v[at + k] = int(bool(lev) and k < some)
        got.any += bool(lev)
        got.sse += d
        got.rate += rate
        got.levels.append((lev, c))
        got.how.append((tx, order, ctx))

    # -------------------------------- a block

    def near(self, m, chroma):
        """the contexts of the block's planes as they are before it"""
        w, h = (max(8, v) >> 2 for v in ref.SIDES[m.size])
        c, r = m.col, m.row & 7
        if not chroma:
            return [(self.above[0][2 * c:2 * c + w], self.left[0][2 * r:2 * r + h])]
        return [(self.above[k][c:c + w // 2], self.left[k][r:r + h // 2]) for k in (1, 2)]

    def plane(self, got, plane, m, tx, limit):
        """all its transforms; J, or None as soon as that is not below limit"""
        s, n = plane > 0, 4 << tx
        w, h = (max(8, v) >> s for v in ref.SIDES[m.size])
        x0, y0 = m.col * 8 >> s, m.row * 8 >> s
        xs, ys = self.inside(plane, x0, y0, 64)
        for y in range(y0, y0 + min(h, ys), n):
            for x in range(x0, x0 + min(w, xs), n):
                mode = m.uv if plane else m.sub[(y >> 2 & 1) * 2 + (x >> 2 & 1)] if tx == 0 else m.mode
                self.step(got, plane, m, x, y, x0, y0, tx, mode, x + n < x0 + w)
                if self.cost(got.sse, got.rate) >= limit:
                    return None
        return self.cost(got.sse, got.rate)

    def guess(self, plane, x, y, x0, y0, tx, mode, right):
        pred = self.predicted(plane, x, y, tx, mode, self.up is not None or y > y0, self.beside is not None or x > x0, right)
        w, h = self.inside(plane, x, y, 4 << tx)
        return satd([r[:w] for r in pred[:h]], [r[x:x + w] for r in self.src[plane][y:y + h]])

    def as_source(self, plane, x, y, n):
        self.put(plane, x, y, [r[x:x + n] for r in self.src[plane][y:y + n]])

    def order(self, m, planes, tx, costs, bit, some):
        """the modes that are weighed"""
        if not self.decide & bit:
            return [0]
        if self.decide & FULL:
            return list(range(10))
        return self.ranked(self.guesses(m, planes, tx), costs)[:some]

    def guesses(self, m, planes, tx):
        guess = [0] * 10
        for plane in planes:
            s, n = plane > 0, 4 << tx
            w, h = (max(8, v) >> s for v in ref.SIDES[m.size])
            x0, y0 = m.col * 8 >> s, m.row * 8 >> s
            xs, ys = self.inside(plane, x0, y0, 64)
            for mode in range(10):
                for y in range(y0, y0 + min(h, ys), n):
                    for x in range(x0, x0 + min(w, xs), n):
                        guess[mode] += self.guess(plane, x, y, x0, y0, tx, mode, x + n < x0 + w)
                        self.as_source(plane, x, y, n)
        return guess

    def ranked(self, guess, costs):
        return sorted(range(10), key=lambda k: ((guess[k] << 8) + (self.root * costs[k] >> 6), k))

    def mode_costs(self, m, i):
        if self.before:
            return [tree('mode', self.p['y_mode'][self.t.group[m.size]], k) for k in range(10)]
        above = m.sub[i - 2] if i > 1 else self.up.sub[2 + i] if self.up else 0
        left = m.sub[i - 1] if i & 1 else self.beside.sub[i + 1] if self.beside else 0
        return [tree('mode', self.t.kf_y_mode[above][left], k) for k in range(10)]

    def largest(self, size):
        return min(3, {4: 0, 8: 1, 16: 2, 32: 3, 64: 4}[min(ref.SIDES[size])])

    def tx_cost(self, m, tx):
        most = self.largest(m.size)
        if self.tx_mode < 4 or not most:
            return 0
        above = self.up.tx if self.up and not self.up.skip else most
        left = self.beside.tx if self.beside and not self.beside.skip else most
        above, left = above if self.up else left if self.beside else most, left if self.beside else above
        name = {1: 'tx8', 2: 'tx16', 3: 'tx32'}[most]
        return tree(name, self.p[name][int(above + left > most)], tx)

    def saved(self, m, planes):
        """the block's samples in the frame's 8x8"""
        out = []
        for plane in planes:
            s = plane > 0
            w, h = (max(8, v) >> s for v in ref.SIDES[m.size])
            out.append((plane, m.col * 8 >> s, m.row * 8 >> s, [r[m.col * 8 >> s:(m.col * 8 >> s) + w] for r in self.rec[plane][m.row * 8 >> s:(m.row * 8 >> s) + h]]))
        return out

    def luma(self, m, limit):
        tx, best, kept = min(self.largest(m.size), self.tx_mode), None, None
        costs = self.mode_costs(m, 0)
        modes = self.order(m, (0,), tx, costs, YMODE, YMODES)
        for tx in range(tx, -1 if self.decide & TX else tx - 1, -1):
            had = limit
            for mode in modes:
                m.mode, m.sub = mode, [mode] * 4
                got = Tried(costs[mode] + self.tx_cost(m, tx), self.near(m, False))
                j = self.plane(got, 0, m, tx, limit)
                if j is not None:
                    limit, best, kept = j, (got, mode, tx), self.saved(m, (0,))
            if best and limit == had and not self.decide & FULL:
                break
        if not best:
            return None, limit
        for v in kept:
            self.put(*v)
        got, m.mode, m.tx = best
        m.sub = [m.mode] * 4
        return got, limit

    def subs(self, m, limit):
        across, down = (v >> 2 for v in ref.SIDES[m.size])
        x0, y0, say, near = m.col * 8, m.row * 8, 0, self.near(m, False)
        for y in range(0, 2, down):
            for x in range(0, 2, across):
                costs, least, best = self.mode_costs(m, 2 * y + x), MOST, None
                cells = [(x, y)] + [(1, y)] * (across == 2) + [(x, 1)] * (down == 2)
                modes = [0] if not self.decide & YMODE else list(range(10))
                if self.decide & YMODE and not self.decide & FULL:
                    guess = [0] * 10
                    for mode in range(10):
                        for k, (i, j) in enumerate(cells):
                            guess[mode] += self.guess(0, x0 + 4 * i, y0 + 4 * j, x0, y0, 0, mode, i == 0 and k == 0)
                            self.as_source(0, x0 + 4 * i, y0 + 4 * j, 4)
                    modes = self.ranked(guess, costs)[:SUBMODES]
                for mode in modes:
                    got = Tried(costs[mode], [(list(near[0][0]), list(near[0][1]))])
                    for k, (i, j) in enumerate(cells):
                        self.step(got, 0, m, x0 + 4 * i, y0 + 4 * j, x0, y0, 0, mode, i == 0 and k == 0)
                    v = self.cost(got.sse, got.rate)
                    if v < least:
                        least, best = v, (mode, got.near, self.saved(m, (0,)))
                mode, near, samples = best
                for v in samples:
                    self.put(*v)
                for i, j in cells:
                    m.sub[2 * j + i] = mode
                say += costs[mode]
        m.mode, m.tx = m.sub[3], 0
        got = Tried(say, self.near(m, False))
        j = self.plane(got, 0, m, 0, limit)
        return (got, j) if j is not None else (None, limit)

    def chroma(self, m, limit):
        w = min(max(8, v) for v in ref.SIDES[m.size]) >> 1
        tx = min(m.tx, {4: 0, 8: 1, 16: 2, 32: 3}[w])
        odds = self.p['uv_mode'] if self.before else self.t.kf_uv_mode
        costs, best, kept = [tree('mode', odds[m.mode], k) for k in range(10)], None, None
        for mode in self.order(m, (1, 2), tx, costs, UVMODE, UVMODES):
            m.uv = mode
            got = Tried(costs[mode], self.near(m, True))
            if self.plane(got, 1, m, tx, limit) is not None:
                j = self.plane(got, 2, m, tx, limit)
                if j is not None:
                    limit, best, kept = j, (got, mode), self.saved(m, (1, 2))
        if not best:
            return None
        for v in kept:
            self.put(*v)
        m.uv = best[1]
        return best[0]

    def own(self, m, limit, here):
        """the block predicted from its own picture: (luma, chroma, J, D, R), or None; here: what it costs to say that it is one"""
        y, j = (self.subs if m.size < ref.B8 else self.luma)(m, limit)
        if y is None:
            return None
        uv = self.chroma(m, limit - j)
        if uv is None:
            return None
        p = self.p['skip'][self.skip_ctx()]
        m.skip = int(not y.any + uv.any)
        d = y.sse + uv.sse
        rate = here + (y.say + uv.say + bit(p, 1) if m.skip else y.rate + uv.rate + bit(p, 0))
        j = self.cost(d, rate)
        return (y, uv, j, d, rate) if j < limit else None

    def skip_ctx(self):
        return (self.up.skip if self.up else 0) + (self.beside.skip if self.beside else 0)

    # -------------------------------- a block of an inter frame

    def moved_cell(self, f, plane, x, y, py, px, kind):
        """the 4x4 samples at x, y of a plane from the picture f by a vector in sixteenths of its samples"""
        key = f, plane, (y << 4) + py, (x << 4) + px, kind
        if key not in self.cells:
            slot, s = self.view.slots[self.view.index[f - 1]], plane > 0
            self.cells[key] = pic.interpolated(slot.picture.planes[plane], (slot.w + s >> s) - 1, (slot.h + s >> s) - 1, key[3], key[2], 16, 16, 4, 4, self.t.filters[kind], 8)
        return self.cells[key]

    def kept(self, m, plane, v):
        w, h = (max(8, x) >> 3 for x in ref.SIDES[m.size])
        return pic.kept(v[0], m.row, h, self.rows, int(plane > 0)), pic.kept(v[1], m.col, w, self.cols, int(plane > 0))

    def places(self, m, plane):
        """the 4x4 of the block that are inside the frame's 8x8: (x, y, which 4x4 of a small block)"""
        s = plane > 0
        x0, y0 = m.col * 8 >> s, m.row * 8 >> s
        w, h = (max(8, v) >> s for v in ref.SIDES[m.size])
        xs, ys = self.inside(plane, x0, y0, 64)
        return [(x, y, 0 if s else (y - y0 >> 1) + (x - x0 >> 2) & 3) for y in range(y0, y0 + min(h, ys), 4) for x in range(x0, x0 + min(w, xs), 4)]

    def made(self, m, plane, x, y, block, kind):
        """the 4x4 samples at x, y of a plane as the block's record has them predicted"""
        small, s, cells = m.size < ref.B8, int(plane > 0), []
        for j, f in enumerate(m.ref):
            if f > ref.INTRA:
                v = pic.chosen(m.mvs[j], block, small, s, s)
                cells.append(self.moved_cell(f, plane, x, y, *self.kept(m, plane, v), kind))
        return cells[0] if len(cells) == 1 else [[a + b + 1 >> 1 for a, b in zip(*rows)] for rows in zip(*cells)]

    def look(self, m, kind, places=None):
        """how far luma lies from what the block's record predicts, by transformed differences; places: of those 4x4 alone"""
        total, small = 0, m.size < ref.B8
        for x, y, block in places or self.places(m, 0):
            key = x, y, kind, tuple((f, self.kept(m, 0, m.mvs[j][block if small else 0])) for j, f in enumerate(m.ref) if f > ref.INTRA)
            if key not in self.sums:
                cell = self.made(m, 0, x, y, block, kind)
                self.sums[key] = satd4([[a - b for a, b in zip(self.src[0][y + i][x:x + 4], cell[i])] for i in range(4)])
            total += self.sums[key]
        return total

    def differs(self, f, v, places):
        """...from the picture f by a vector of whole samples, plain differences"""
        slot, total = self.view.slots[self.view.index[f - 1]], 0
        for x, y, _ in places:
            key = f, x, y, v
            if key not in self.apart:
                at = [min(max(x + (v[1] >> 3) + i, 0), slot.w - 1) for i in range(4)]
                rows = [slot.picture.planes[0][min(max(y + (v[0] >> 3) + i, 0), slot.h - 1)] for i in range(4)]
                self.apart[key] = sum(abs(a - r[k]) for r, o in zip(rows, self.src[0][y:y + 4]) for a, k in zip(o[x:x + 4], at))
            total += self.apart[key]
        return total

    def vector_cost(self, v, best):
        """what NEWMV says of v (6.4.19, 6.4.20)"""
        p, fine = self.p, self.view.hp and self.view.small(best)
        diff = v[0] - best[0], v[1] - best[1]
        sum_ = tree('joint', p['mv_joint'], (diff[0] != 0) * 2 + (diff[1] != 0))
        for i, d in enumerate(diff):
            if d:
                sum_ += bit(p['mv_sign'][i], d < 0)
                d = abs(d) - 1
                cls = max(0, (d >> 3).bit_length() - 1)
                sum_ += tree('cls', p['mv_class'][i], cls)
                whole = (d >> 3) - (1 << cls if cls else 0)
                if cls:
                    sum_ += sum(bit(p['mv_bits'][i][k], whole >> k & 1) for k in range(cls)) + tree('fr', p['mv_fr'][i], d >> 1 & 3)
                else:
                    sum_ += bit(p['mv_class0_bit'][i], whole) + tree('fr', p['mv_class0_fr'][i][whole], d >> 1 & 3)
                if fine:
                    sum_ += bit(p['mv_hp' if cls else 'mv_class0_hp'][i], d & 1)
        return sum_

    def seems(self, total, rate):
        return (total << 8) + (self.root * rate >> 6)

    def search(self, m, f, hands, best, whole, places):
        """the vector of those 4x4 that is found in the picture f: (it, the least cost of a whole one so far)"""
        def reach(at, size, n, by):
            return max(-(at + size << 6), -LONG, by - LONG + 7 & -8), min(n - at << 6, LONG, by + LONG & -8)
        w, h = (max(8, x) >> 3 for x in ref.SIDES[m.size])
        (lor, hir), (loc, hic) = reach(m.row, h, self.rows, best[0]), reach(m.col, w, self.cols, best[1])
        at = [None, MOST]

        def attempt(v, far):
            if not (lor <= v[0] <= hir and loc <= v[1] <= hic):
                return False
            j = self.seems(0, self.vector_cost(v, best))
            if j < at[1]:
                j += far(v) << 8
            if j < at[1]:
                at[:] = v, j
                return True
            return False

        def plain(v):
            return self.differs(f, v, places)
        trial = Block(m.row, m.col, m.size)
        trial.ref = [f, 0]

        def fine(v):
            trial.mvs = [[v] * 4, [(0, 0)] * 4]
            return self.look(trial, 0, places)
        for v in hands:
            attempt((min(max(v[0] + 4 & -8, lor), hir), min(max(v[1] + 4 & -8, loc), hic)), plain)
        for _ in range(HEX):
            row, col = at[0]
            if not sum([attempt((row + 8 * y, col + 8 * x), plain) for x, y in ((-2, 0), (-1, -2), (1, -2), (2, 0), (1, 2), (-1, 2))]):
                break
        row, col = at[0]
        for y in (-8, 0, 8):
            for x in (-8, 0, 8):
                if x or y:
                    attempt((row + y, col + x), plain)
        whole = min(whole, at[1])
        if self.decide & FULL or at[1] * 8 <= whole * PARTS:
            at[1] = MOST
            attempt(at[0], fine)
            for step in (4, 2, 1) if self.view.hp and self.view.small(best) else (4, 2):
                for _ in range(AROUND):
                    row, col = at[0]
                    across, down = ([step * x for x in (-1, 1) if attempt((row + step * x * dy, col + step * x * dx), fine)] for dy, dx in ((0, 1), (1, 0)))
                    for y in down[-1:] or (-step, step) if across or down else ():
                        for x in across[-1:] or (-step, step):
                            attempt((row + y, col + x), fine)
                    if not across and not down:
                        break
        return at[0], whole

    def say_source(self, m):
        """what an inter block says of the pictures that it comes from, and of its filter"""
        v, p, f = self.view, self.p, m.ref[0]
        two, total = m.ref[1] > ref.INTRA, 0
        if v.reference_mode == ref.SELECT:
            total += bit(p['comp_mode'][v.ctx_comp_mode()], two)
        if two:
            total += bit(p['comp_ref'][v.ctx_comp_ref()], m.ref[1 - v.bias[v.fixed]] != v.var[0])
        else:
            total += bit(p['single_ref'][v.ctx_single(ref.LAST)][0], f > ref.LAST)
            if f > ref.LAST:
                total += bit(p['single_ref'][v.ctx_golden()][1], f == ref.ALTREF)
        left = self.beside.filter if self.beside and self.beside.ref[0] > ref.INTRA else 3
        above = self.up.filter if self.up and self.up.ref[0] > ref.INTRA else 3
        return total + tree('filter', p['interp_filter'][left if left == above or above == 3 else above if left == 3 else 3], m.filter)

    def say_mode(self, mode, vectors, near):
        """...and of one mode, with what NEWMV says: the vectors, and by which each is coded"""
        return tree('inter', self.p['inter_mode'][self.view.mode_context], mode - ref.NEARESTMV) + (sum(self.vector_cost(*x) for x in zip(vectors, near)) if mode == ref.NEWMV else 0)

    def parts_of(self, m):
        """the parts of a small block: (which 4x4 it begins with, all of them)"""
        w, h = (v >> 2 for v in ref.SIDES[m.size])
        return [(2 * y + x, [2 * (y + i) + x + j for i in range(h) for j in range(w)]) for y in range(0, 2, h) for x in range(0, 2, w)]

    def small_mode(self, m, block, v):
        """the mode that says the vector v of that part, those before it being in the record: none, the nearest, the near one, or itself"""
        self.view.append_sub8x8(m, block, 0)
        nearest, near = self.view.near[0]
        return ref.ZEROMV if v == (0, 0) else ref.NEARESTMV if v == nearest else ref.NEARMV if v == near else ref.NEWMV

    def say(self, m, near):
        """what an inter block says of where it comes from; near: by which vector NEWMV is coded in each picture"""
        by = [near[f] for f in m.ref if f > ref.INTRA]
        if m.size >= ref.B8:
            return self.say_source(m) + self.say_mode(m.mode, [v[0] for v in m.mvs], by)
        return self.say_source(m) + sum(self.say_mode(self.small_mode(m, b, m.mvs[0][b]), [m.mvs[0][b]], by) for b, _ in self.parts_of(m))

    def small(self, m, f, near):
        """a small block out of the picture f: its vectors into the record; what it seems to cost"""
        view = self.view
        m.ref, m.filter, m.mvs = [f, 0], 0, [[(0, 0)] * 4, [(0, 0)] * 4]
        near[f] = best = view.best_ref(m, view.find_mv_refs(m, f, -1, True)[0])
        total, places = self.seems(0, self.say_source(m)), self.places(m, 0)
        for block, cells in self.parts_of(m):
            here = [places[k] for k in cells]
            view.append_sub8x8(m, block, 0)
            nearest, other = view.near[0]
            v, _ = self.search(m, f, [nearest, other, (0, 0), self.before.hints[f]], best, MOST, here)
            tried = []
            for x in (nearest, other, (0, 0), v):
                mode = self.small_mode(m, block, x)
                for k in cells:
                    m.mvs[0][k] = x
                tried.append((self.seems(self.look(m, 0, here), self.say_mode(mode, [x], [best])), len(tried), mode, x))
                for k in cells:
                    m.mvs[0][k] = (0, 0)
            j, _, m.mode, x = min(tried)
            total += j
            for k in cells:
                m.mvs[0][k] = x
        return total

    def moved(self, m, near, limit):
        """the block by the pictures and vectors in its record, weighed in full: as own( )"""
        least = None
        for kind in range(3):
            m.filter = kind
            j = self.seems(self.look(m, kind) if any((v[0] | v[1]) & 7 for x in m.mvs for v in x) else 0, self.say(m, near))
            if least is None or j < least[0]:
                least = j, kind
        m.filter = least[1]
        say = self.say(m, near) + bit(self.p['is_inter'][self.view.ctx_is_inter()], 1)
        d, planes = 0, (0, 1, 2)
        for plane in planes:
            for x, y, block in self.places(m, plane):
                cell = self.made(m, plane, x, y, block, m.filter)
                self.put(plane, x, y, cell)
                d += sse(cell, [r[x:x + 4] for r in self.src[plane][y:y + 4]])
        pred, odds = self.saved(m, planes), self.p['skip'][self.skip_ctx()]
        rate = say + bit(odds, 1)
        j = MOST if self.lossless and d else self.cost(d, rate)
        most = min(limit, j)
        # its residue: the transform size by luma, then chroma
        m.skip, best, kept, room = 0, None, None, most
        large = min(self.largest(m.size), self.tx_mode, 3)
        for tx in range(large, -1 if self.decide & TX else large - 1, -1):
            for x in pred:
                self.put(*x)
            got = Tried(say + bit(odds, 0) + self.tx_cost(m, tx), self.near(m, False))
            cost = self.plane(got, 0, m, tx, room)
            if cost is not None:
                room, best, kept = cost, (got, tx), self.saved(m, (0,))
            elif best and not self.decide & FULL:
                break
        if best:
            y, m.tx = best
            for x in kept + pred[1:]:
                self.put(*x)
            uv, tx = Tried(0, self.near(m, True)), min(m.tx, {4: 0, 8: 1, 16: 2, 32: 3}[max(8, min(ref.SIDES[m.size])) >> 1])
            if self.plane(uv, 1, m, tx, most - room) is not None and self.plane(uv, 2, m, tx, most - room) is not None and y.any + uv.any:
                dd, rr = y.sse + uv.sse, y.rate + uv.rate
                if self.cost(dd, rr) < most:
                    return y, uv, self.cost(dd, rr), dd, rr
        if j >= limit:
            return None
        for x in pred:
            self.put(*x)
        m.skip, m.tx = 1, large
        y, uv = Tried(0, self.near(m, False)), Tried(0, self.near(m, True))
        for side in y.near + uv.near:
            for x in side:
                x[:] = [0] * len(x)
        return y, uv, j, d, rate

    def either(self, m, limit):
        """a block of an inter frame: as own( )"""
        view, here = self.view, self.p['is_inter'][self.view.ctx_is_inter()]
        guesses, whole, near, small = [], MOST, {}, m.size < ref.B8
        if small:   # one for each picture, or for the one alone that the whole 8x8 seemed best from
            for f in range(1, self.before.refs + 1) if self.decide & FULL else (self.before.best,):
                j = self.small(m, f, near)
                guesses.append((j, f, m.ref, m.mode, m.mvs))
        else:
            vectors, m.filter = {}, 0
            for f in range(1, self.before.refs + 1):
                found = [view.best_ref(m, x) for x in view.find_mv_refs(m, f, -1, True)]
                near[f] = found[0]
                v, whole = self.search(m, f, found + [(0, 0), self.before.hints[f]], found[0], whole, self.places(m, 0))
                self.before.hints[f] = v
                vectors[f] = found + [(0, 0), v]
            for pair in [[f, 0] for f in vectors] + ([[1, 3], [2, 3]] if view.reference_mode else []):
                m.ref = pair
                for k, m.mode in enumerate((ref.NEARESTMV, ref.NEARMV, ref.ZEROMV, ref.NEWMV)):
                    m.mvs = [[vectors[f][k] if f else (0, 0)] * 4 for f in pair]
                    guesses.append((self.seems(self.look(m, 0), self.say(m, near)), len(guesses), pair, m.mode, m.mvs))
        best, guesses = None, sorted(guesses)
        if not small:
            self.before.best = guesses[0][2][0]
        first = [x for k, x in enumerate(guesses) if small or not any((x[2], x[4]) == (o[2], o[4]) for o in guesses[:k])]   # (no two alike)
        for _, _, m.ref, m.mode, m.mvs in first[:1 if small else VECTORS]:
            got = self.moved(m, near, limit)
            if got:
                limit = got[2]
                best = got, (m.ref, m.mode, m.mvs, m.filter, m.skip, m.tx), self.saved(m, (0, 1, 2))
        m.ref, m.mode, m.mvs, m.filter, m.skip, m.tx = [ref.INTRA, 0], 0, [[(0, 0)] * 4, [(0, 0)] * 4], 0, 0, 0
        if not best or not best[1][4] and self.near_enough(m, guesses[0][0]):
            got = self.own(m, limit, bit(here, 0))
            if got:
                return got
        if not best:
            return None
        got, (m.ref, m.mode, m.mvs, m.filter, m.skip, m.tx), kept = best
        m.sub, m.uv = [0] * 4, 0
        for x in kept:
            self.put(*x)
        return got

    def near_enough(self, m, seems):
        """whether an intra block is worth weighing beside a vector that was guessed at `seems`"""
        if self.decide & FULL:
            return True
        guess = self.guesses(m, (0,), min(self.largest(m.size), self.tx_mode, 3))
        return min(guess) * 2048 <= seems * OWN

    def settled(self, log):
        """whether a square that is one block without residue, its error small in each 8x8 and plane, need not be divided"""
        m = self.blocks[-1]
        if m.ref[0] <= ref.INTRA or not m.skip or self.decide & FULL:
            return False
        most = self.ac * self.ac * ENOUGH
        for p, n in ((0, 8), (1, 4), (2, 4)):
            for y in range(m.row * n, min(self.rows, m.row + (1 << log)) * n, n):
                for x in range(m.col * n, min(self.cols, m.col + (1 << log)) * n, n):
                    if sse([r[x:x + n] for r in self.rec[p][y:y + n]], [r[x:x + n] for r in self.src[p][y:y + n]]) * 8192 > most * n * n:
                        return False
        return True

    def block(self, r, c, size, limit):
        """J, D and R of the block, which is in place; or None"""
        m = Block(r, c, size)
        self.up = self.grid.get((r - 1, c))
        self.beside = self.grid.get((r, c - 1)) if c > self.col0 else None
        if self.before:
            self.view.up, self.view.left = self.up, self.beside
            self.view.beside()
        got = self.either(m, limit) if self.before else self.own(m, limit, 0)
        if not got:
            return None
        y, uv, j, d, rate = got
        m.levels, m.how = (y.levels, uv.levels), (y.how, uv.how)
        w, h = (max(8, v) >> 2 for v in ref.SIDES[size])
        for k, got, n in ((0, y.near[0], 1), (1, uv.near[0], 0), (2, uv.near[1], 0)):
            self.above[k][c << n:(c << n) + (w >> 1 - n)] = got[0]
            self.left[k][(r & 7) << n:((r & 7) << n) + (h >> 1 - n)] = got[1]
        for i in range(r, min(self.rows, r + (h >> 1))):
            for k in range(c, min(self.cols, c + (w >> 1))):
                self.grid[i, k] = m
        self.blocks.append(m)
        return j, d, rate

    # -------------------------------- a square

    def state(self, r, c, n, samples):
        ctx = [list(v) for v in self.above + [self.above_part] + self.left + [self.left_part]]
        if not samples:
            return ctx, None, None, len(self.blocks)
        grid = {(i, k): self.grid[i, k] for i in range(r, min(self.rows, r + n)) for k in range(c, min(self.cols, c + n))}
        rec = [[r_[c * 8 >> s:(c + n) * 8 >> s] for r_ in self.rec[p][r * 8 >> s:(r + n) * 8 >> s]] for p, s in ((0, 0), (1, 1), (2, 1))]
        return ctx, grid, rec, list(self.blocks)

    def restore(self, r, c, v):
        ctx, grid, rec, blocks = v
        a = [list(x) for x in ctx]
        self.above, self.above_part, self.left, self.left_part = a[:3], a[3], a[4:7], a[7]
        if grid is None:
            del self.blocks[blocks:]
            return
        self.grid.update(grid)
        for p, rows in enumerate(rec):
            self.put(p, c * 8 >> (p > 0), r * 8 >> (p > 0), rows)
        self.blocks = list(blocks)

    def square(self, r, c, log, limit):
        n = 1 << log
        half = n >> 1
        rows, cols = r + half < self.rows, c + half < self.cols
        ctx = log * 4 + (self.left_part[r & 7] >> 3 - log & 1) * 2 + (self.above_part[c] >> 3 - log & 1)
        p = (self.p['partition'] if self.before else self.t.kf_partition)[ctx]
        ways = [how for how, there in ((WHOLE, rows and cols), (FOUR, True), (HALVES, cols), (BESIDE, rows)) if there]
        if log == 0 and not self.decide & SUB:
            ways = [WHOLE]
        elif log and not self.decide & PART:
            ways = [min(ways)]
        before, best = self.state(r, c, n, False), None
        for how in ways:
            self.restore(r, c, before)
            if rows and cols:
                say = tree('partition', p, how)
            elif cols:
                say = bit(p[1], int(how == FOUR))
            elif rows:
                say = bit(p[2], int(how == FOUR))
            else:
                say = 0
            got = self.parts(r, c, log, how, say, limit)
            if got:
                limit = got[0]
                best = got, self.state(r, c, n, True)
                if how == WHOLE and self.settled(log):
                    break
        if not best:
            self.restore(r, c, before)
            return None
        self.restore(r, c, best[1])
        return best[0]

    def parts(self, r, c, log, how, say, limit):
        half, d, rate = (1 << log) >> 1, 0, say
        size = 3 + 3 * log - how
        corners = {WHOLE: [(0, 0)], HALVES: [(0, 0), (half, 0)], BESIDE: [(0, 0), (0, half)], FOUR: [(0, 0), (0, half), (half, 0), (half, half)]}[how]
        for y, x in corners if log else [(0, 0)]:
            if r + y >= self.rows or c + x >= self.cols:
                continue
            room = limit - self.cost(d, rate)
            if room <= 0:
                return None
            got = self.square(r + y, c + x, log - 1, room) if how == FOUR and log else self.block(r + y, c + x, size, room)
            if not got:
                return None
            d, rate = d + got[1], rate + got[2]
        j = self.cost(d, rate)
        if j >= limit:
            return None
        if how != FOUR or not log:
            w, h = ref.SIDES[size]
            for i in range(1 << log):
                self.above_part[c + i] = 15 >> {4: 0, 8: 1, 16: 2, 32: 3, 64: 4}[w]
                self.left_part[(r & 7) + i] = 15 >> {4: 0, 8: 1, 16: 2, 32: 3, 64: 4}[h]
        return j, d, rate


# ---------------------------------------------------------------- a frame

@functools.lru_cache(None)
def code_bits(v, was):
    """how many bits say that a probability is v and no longer was (6.3.3 to 6.3.6): of the values of deltaProb that say it the first"""
    for d in range(254):
        if ref.Stream.remapped(HEAD, d, was) == v:
            return 5 if d < 16 else 6 if d < 32 else 8 if d < 64 else 10 if d < 129 else 11
    raise Wrong('no way to say %d for %d' % (v, was))


class HEAD:
    """what vp9_ref.py's remapped( ) asks of its stream"""
    t = None


def better(was, n0, n1, more=None):
    """the probability by which n0 bools of 0 and n1 of 1 are written, and how much it saves; more( p ): what else goes by it"""
    if not n0 + n1:
        return was, 0

    def cost(p):
        return n0 * COST[p] + n1 * COST[256 - p] + (more(p) if more and n1 else 0)
    stay = cost(was) + bit(252, 0)
    least, got = stay, was
    for v in range(1, 256):
        if v != was:
            j = cost(v) + bit(252, 1) + 256 * code_bits(v, was)
            if j < least:
                least, got = j, v
    return got, stay - least


class Reading(ref.Stream):
    """the port, and what of a stream it says to whom judges it"""

    def __init__(self, tables, pictures=None):
        super().__init__(tables, pictures)
        self.seen, self.had = [], {}

    def see_frame(self):
        self.read_by, self.seen = ref.copied(self.p), []
        self.had = dict(saved=ref.copied(self.saved[self.context]), prev=self.prev, slots=list(self.slots))

    def block(self, r, c, size):
        self.coded = []
        super().block(r, c, size)

    def tokens(self, m, plane, tx, index, ctx, inter):
        got = super().tokens(m, plane, tx, index, ctx, inter)
        self.coded.append((plane, self.coefs))
        return got

    def see(self, m):
        m.coded = self.coded
        self.seen.append(m)

    def end(self):
        self.counted = self.count
        super().end()


def probabilities(e, s):
    """those that the frame is to be written by, from how often the port has read each value"""
    # the bools behind a token of two and more go by one probability: how often each token was said
    large = {}
    for m in e.blocks:
        if m.skip:
            continue
        for chroma, transforms in enumerate(m.levels):
            for (tx, kind, ctx), (lev, _) in zip(m.how[chroma], transforms):
                for band, x, _, a in e.tokens(tx, chroma, kind, ctx, lev):
                    if a and a > 1:
                        token = 2 + (a > 2) + (a > 3) + (a > 4) + (a > 6) + (a > 10) + (a > 18) + (a > 34) + (a > 66)
                        large.setdefault((tx, chroma, int(m.ref[0] > ref.INTRA), band, x), [0] * 11)[token] += 1
    p = chosen(e.t, e.p, e.tx_mode, s.counted, large)
    if e.before:
        chosen_p(p, s.counted)
    return p


INTER_SETS = (('inter_mode', 'inter'), ('interp_filter', 'filter'), ('is_inter', 'binary'), ('single_ref', 'binary'), ('comp_mode', 'binary'), ('comp_ref', 'binary'), ('y_mode', 'mode'), ('partition', 'partition'))


def chosen_p(p, count):
    """those that a key frame has not"""
    for name, t in INTER_SETS:
        by_tree(TREES[t], p[name], count[name], t == 'binary')


def by_tree(t, p, count, single):
    """the probabilities p, lists of any depth, for how often each leaf of the tree was read; single: each is a tree of its own"""
    if isinstance(p[0], list):
        for v, c in zip(p, count):
            by_tree(t, v, c, single)
        return
    if single:
        for i, c in enumerate(count):
            p[i], _ = better(p[i], *c)
        return

    def node(i):
        n = [count[-v] if v <= 0 else node(v) for v in t[i:i + 2]]
        p[i >> 1], _ = better(p[i >> 1], *n)
        return sum(n)
    node(0)


def chosen(t, before, tx_mode, count, large):
    p, HEAD.t = ref.copied(before), t
    for i in range(3):
        p['skip'][i], _ = better(p['skip'][i], *count['skip'][i])
    if tx_mode == 4:
        for name in ('tx8', 'tx16', 'tx32'):
            for v, c in zip(p[name], count[name]):
                for i in range(len(v)):
                    v[i], _ = better(v[i], c[i], sum(c[i + 1:]))
    for tx in range(min(tx_mode, 3) + 1):
        new, saved = ref.copy(p['coef'][tx]), 0
        for chroma in range(2):
            for inter in range(2):
                for band in range(6):
                    for x in range(3 if band == 0 else 6):
                        v, (zero, one, two), (none, some) = new[chroma][inter][band][x], count['token'][tx][chroma][inter][band][x], count['more'][tx][chroma][inter][band][x]

                        def behind(q, c=large.get((tx, chroma, inter, band, x), [])):
                            r = ref.Stream.pareto(HEAD, [0, 0, q])
                            return sum(k * sum(bit(r[i], b) for i, b in WAYS['token', token][2:]) for token, k in enumerate(c) if k)
                        v[0], a = better(v[0], none, some)
                        v[1], b = better(v[1], zero, one + two)
                        v[2], d = better(v[2], one, two, behind)
                        saved += a + b + d
        if saved > 396 * bit(252, 0):
            p['coef'][tx] = new
    return p


def filtered(e, s, level, planes):
    """the decided picture through the port's loop filter at a level: those planes"""
    f, had = pic.Picture(s), s.level
    f.planes = [[list(r) for r in p] if k in planes else p for k, p in enumerate(e.rec)]
    s.level = level
    if level:
        f.lookup = pic.levels(s)
        for row in range(0, s.rows, 8):
            for col in range(0, s.cols, 8):
                for plane in planes:
                    for way_ in range(2):
                        f.superblock(plane, way_, row, col)
    s.level = had
    return f.planes


def search(e, s):
    """the level of the loop filter that the encoder finds: by the error of all three planes"""
    def behind(at):
        if not 0 <= at <= 63:
            return MOST
        planes = filtered(e, s, at, (0, 1, 2))
        return sum(sse([r[:e.cols * n] for r in p[:e.rows * n]], [r[:e.cols * n] for r in o[:e.rows * n]]) for p, o, n in zip(planes, e.src, (8, 4, 4)))
    level = e.q * 3 >> 4
    best = behind(level)
    for step in (16, 8, 4, 2, 1):
        start = level
        for at in (start - step, start + step):
            d = behind(at)
            if d < best:
                best, level = d, at
    return level


def padded(yuv, w, h, n):
    """picture n of the file, in whole superblocks"""
    size, out = w * h + 2 * ((w + 1) // 2) * ((h + 1) // 2), []
    at = n * size
    for k in range(3):
        pw, ph, m = (w, h, 64) if not k else ((w + 1) // 2, (h + 1) // 2, 32)
        W, H = (w + 63) // 64 * m, (h + 63) // 64 * m
        rows = [list(yuv[at + r * pw:at + (r + 1) * pw]) for r in range(ph)]
        rows = [r + r[-1:] * (W - pw) for r in rows]
        out.append(rows + rows[-1:] * (H - ph))
        at += pw * ph
    return out


DEFAULTS = dict(q=60, qstep=0, decide=ALL, level=-1, sharp=0, tiles=0, rows=0, made=-1, refs=3, keyint=0, force=0, ahead=0, aheadq=-1, look=0, light=lambda a, b: False)


class Coded:
    """a frame that is to be: which picture, whether it is shown, a key frame, its quantizer index, its references' slots and those it goes into; now: the settings
    it is coded with; again: whether it is no more than the last picture, shown again"""
    def __init__(self, picture, show, key, q, index, refresh, now, again=False):
        self.picture, self.show, self.key, self.q, self.index, self.refresh, self.now, self.again = picture, show, key, q, index, refresh, now, again


def over(k, pictures):
    """the settings that each picture is coded with: k, and what changes before it and those before it (k['at']: by picture; its key is the picture's alone)"""
    out, now = [], {x: v for x, v in k.items() if x != 'at'}
    for n in range(pictures):
        now = dict(now, **{x: v for x, v in k.get('at', {}).get(n, {}).items() if x != 'key'})
        out.append(now)
    return out


def forced(k):
    """the pictures that are key frames because they are asked for"""
    return {k['force']} - {0} | {n for n, x in k.get('at', {}).items() if x.get('key')}


def early(k, pictures):
    """with which pictures a frame is coded ahead of its turn, or would be had it not been left out, and how many pictures later that one is"""
    order = plan(dict(k, drops=()), pictures)
    return {b.picture: a.picture - b.picture for a, b in zip(order, order[1:]) if not a.show}


def light(yuv, w, h, a, b):
    """whether the light changes from picture a to picture b (src/vp9_look.cyr): the mean of luma by four levels or more, and of sixteen blocks of 16x16 or more, whole
    ones, seven in eight the same way by more than two"""
    size, far = w * h + 2 * ((w + 1) // 2) * ((h + 1) // 2), []
    for y in range(0, h - 15, 16):
        for x in range(0, w - 15, 16):
            one, two = (sum(sum(yuv[n * size + (y + r) * w + x:n * size + (y + r) * w + x + 16]) for r in range(16)) for n in (a, b))
            far.append(two - one)
    up = 1 if sum(far) > 0 else -1
    return len(far) >= 16 and up * sum(far) >= 4 * 256 * len(far) and 8 * sum(up * d > 2 * 256 for d in far) >= 7 * len(far)


def plan(k, pictures):
    """the frames that the settings ask for, in the order they are coded. Of a stream with a target k has, too: qs, of each picture its frame's index and that of the
    one ahead of its turn; bares, the pictures that are the one before shown again; drops, those with which a frame ahead of its turn was left out; once, those whose first attempt is the one that stayed. Where it looks ahead by
    itself (look) k has light, which says of two pictures whether the light changes from the one to the other. blind: the picture that measures the clip for a new target, with
    which none is coded ahead"""
    group = 0                                                  # how many pictures of the group are still to come
    out, since, age, gold, slot, left = [], 0, 0, 1, False, 0   # age: of golden; slot: whether altref is a picture that was coded ahead; left: how many are shown before it
    keys = forced(k)
    for n, now in enumerate(over(k, pictures)):
        q, early = k['qs'][n] if 'qs' in k else ((now['q'] + n * k['qstep']) % 256, now['aheadq'])
        if not n or n in keys or not k['decide'] & INTER or now['keyint'] and since >= now['keyint'] or n in k.get('scenes', ()):
            out.append(Coded(n, 1, True, q, [0, 0, 0], 255, now))
            since, age, gold, slot, left, group = 1, 1, 1, False, -1, 0
            continue
        behind = min(k['ahead'] - 1, pictures - 1 - n) if k['ahead'] and now['refs'] == 3 and (n - 1) % k['ahead'] == 0 else 0
        if k['look']:
            if not group:                                      # (without a third picture to refer to there are none)
                group = 1 if now['refs'] < 3 else min([k['look'], pictures - n] + [x - n for x in keys if x > n] + [now['keyint'] - since] * (now['keyint'] > 0))
                if n == k.get('blind'):
                    group = 1
                behind = group - 1 if group > 2 and not k['light'](n, n + group - 1) else 0
            group -= 1
        if n == k.get('blind'):
            behind = 0
        if behind > 0 and n not in k.get('drops', ()):
            slot, left = True, behind
            out.append(Coded(n + left, 0, False, early if early >= 0 else q, [0, gold, 3 - gold], 8, now))
        if n in k.get('bares', ()):
            out.append(Coded(n, 1, False, q, None, 0, now, True))
            since, age, left = since + 1, age + 1, left - 1
            continue
        index, refresh = [0, gold, 3 if slot else 3 - gold], 1
        if age >= GOLDEN and left <= 0:
            age, gold, slot = 0, 3 - gold, False
            refresh |= 1 << gold
        out.append(Coded(n, 1, False, q, index, refresh, now))
        since, age, left = since + 1, age + 1, left - 1
    return out


def frames(stream):
    return [f for chunk in ref.chunks(stream) for f in ref.superframe(chunk)]


def together(order):
    """the frames of each chunk: a shown one, and the hidden one before it"""
    out, had = [], []
    for c in order:
        had.append(c)
        if c.show:
            out.append(had)
            had = []
    return out


def headers(stream, w, h, sets, tables=None):
    """how many pictures there are, the header of each frame being what the settings ask for, and each hidden one in a chunk with the next; or Wrong"""
    k, s, n = dict(DEFAULTS, **sets), ref.Stream(tables or ref.Tables()), 0
    chunks = [list(ref.superframe(chunk)) for chunk in ref.chunks(stream)]
    order = plan(k, len(chunks))
    if [len(v) for v in chunks] != [len(v) for v in together(order)]:
        raise Wrong('its chunks have %s frames' % [len(v) for v in chunks])
    for n, (f, c) in enumerate(zip([f for v in chunks for f in v], order), 1):
        if c.again:
            if f != b'\x88':
                raise Wrong('frame %d, which is the last picture again: %s' % (n - 1, f[:4].hex()))
            continue
        s.uncompressed_header(ref.Bits(f))
        key, index, refresh, q, k = c.key, c.index, c.refresh, c.q, c.now
        for i in range(8):
            if refresh >> i & 1:
                s.slots[i] = ref.Slot(s.w, s.h, 1, 1, 8)
        sb = s.cols + 7 >> 3
        want = dict(frame_type=ref.KEY if key else 1 - ref.KEY, show=c.show, profile=0, w=w, h=h, render=(w, h), resilient=0, color_space=0, color_range=0, depth=8, ssx=1, ssy=1, refresh=refresh,
                    refresh_context=1, parallel=0, context=0, sharp=k['sharp'], delta=0, q=q, q_delta=[0] * 3, segments=0, tile_rows=k['rows'],
                    tile_cols=max(min(k['tiles'], max(0, sb.bit_length() - 3)), next(i for i in range(7) if 64 << i >= sb)))
        if k['level'] >= 0 or not k['decide'] & LOOP or not q:
            want['level'] = 0 if not q else k['level'] if k['level'] >= 0 else q * 3 >> 4
        if not key:
            want.update(intra_only=0, reset=0, index=index, bias=[0, 0, 0, int(k['refs'] == 3)], hp=int(q < FINE), filter=ref.SWITCHABLE)
        have = {x: getattr(s, x) for x in want}
        have['render'] = tuple(have['render'])
        bad = ['%s is %s and not %s' % (x, have[x], want[x]) for x in want if have[x] != want[x]]
        if bad:
            raise Wrong('frame %d, its header: %s' % (n - 1, '; '.join(bad)))
    return len(chunks)


def tried(said, sets, stream, recon, yuv, w, h):
    """the driver's lines SCENE: ( the pictures whose frames became key frames, those that were tried ), each held to what it says: the one that costs less, unless it fitted
    nowhere (bares), which at a fixed index costs what it is said to, by its bytes and, where the picture is whole squares of 8x8, its squared error; or Wrong"""
    lines, k = [tuple(map(int, x.split()[1:])) for x in said.splitlines() if x.startswith('SCENE ')], dict(DEFAULTS, **sets)
    if lines and not (k['decide'] & SCENE and k['decide'] & INTER):
        raise Wrong('a scene that nobody asked for')
    chunks, size = list(ref.chunks(stream)), w * h + 2 * ((w + 1) // 2) * ((h + 1) // 2)
    for n, is_key, inter, key, q, bits in lines:
        if is_key != (key < inter) and not ('qs' in k and not is_key and n in k.get('bares', ())):
            raise Wrong('picture %d is %s key frame for a scene, which costs %d as an inter frame and %d as one' % (n, 'a' if is_key else 'no', inter, key))
        if len(ref.superframe(chunks[n])) > 1:
            raise Wrong('picture %d was tried for a scene, and comes with a hidden one' % n)
        if 'qs' not in k:
            if is_key and bits != 8 * len(chunks[n]):
                raise Wrong('picture %d, a key frame for a scene, has %d bits and not %d' % (n, 8 * len(chunks[n]), bits))
            if not w % 8 and not h % 8:
                far = sum((a - b) ** 2 for a, b in zip(recon[n * size:(n + 1) * size], yuv[n * size:(n + 1) * size]))
                f = ref.Tables().ac_q[8][q]
                cost = (far << 12) + ((f * f * LAMBDA >> 4) * (len(chunks[n]) * 2048) >> 8)
                if cost != (key if is_key else inter):
                    raise Wrong('picture %d costs %d, and is said to cost %d' % (n, cost, key if is_key else inter))
    return [x[0] for x in lines if x[1]], [x[0] for x in lines]


def judge(stream, yuv, sets, recon=None, tables=None, told=None):
    """how many blocks were decided, each as the stream has it; or Wrong. sets: the driver's settings; recon: what the encoder says the pictures are"""
    k, s = dict(DEFAULTS, **sets), Reading(tables or ref.Tables(), pic)
    n, blocks, order, seen = 0, 0, plan(k, len(list(ref.chunks(stream)))), 0
    for f, c in zip(frames(stream), order):
        for _ in [ref.one_frame(s, f, n)]:
            pass
        w, h = s.w, s.h
        if not n:
            headers(stream, w, h, sets, s.t)
        if c.show and not c.key and not c.again and ('qs' not in k or c.picture in k.get('once', ())) and k['decide'] & SCENE:
            own = sum(m.ref[0] == ref.INTRA for row in s.grid for m in row)
            alone = n == 0 or order[n - 1].show      # (behind a hidden one in the same chunk no scene is looked for)
            if (alone and 16 * own >= 15 * s.cols * s.rows) != (c.picture in k.get('tried', ())):
                raise Wrong('frame %d: %d of %d squares are intra, and it was %stried as a key frame' % (n, own, s.cols * s.rows, '' if c.picture in k.get('tried', ()) else 'not '))
        if c.again:
            if recon is not None and recon[seen * size:(seen + 1) * size] != recon[(seen - 1) * size:seen * size]:
                raise Wrong('frame %d: the picture shown again is another one' % n)
            n, seen = n + 1, seen + 1
            continue
        try:
            q, key, k = c.q, c.key, c.now
            hints = [(0, 0)] * 4 if key else hints
            e = Encoder(s.t, padded(yuv, w, h, c.picture), w, h, q, k['decide'], k['tiles'], k['rows'], None if key else Before(s, k['refs'], hints))
            blocks += same(e, s)
            for name, v in probabilities(e, s).items():
                if v != s.read_by[name]:
                    raise Wrong('the probabilities %s are not those that cost least' % name)
            level = 0 if e.lossless else k['level'] if k['level'] >= 0 else search(e, s) if k['decide'] & LOOP else q * 3 >> 4
            if s.level != level:
                raise Wrong('the filter has level %d and not %d' % (s.level, level))
            if s.picture.wide:
                raise Wrong(pic.WIDE)
            got = shown(filtered(e, s, level, (0, 1, 2)), w, h)
            if got != shown(s.picture.planes, w, h):
                raise Wrong('its picture is another one')
            size = len(got)
            if c.show:
                if recon is not None and got != recon[seen * size:(seen + 1) * size]:
                    raise Wrong('the encoder says another picture')
                seen += 1
        except Wrong as x:
            raise Wrong('frame %d: %s' % (n, x))
        if told is not None:
            told.append((e, s.level, c.show))
        n += 1
    if recon is not None and len(recon) != seen * size:
        raise Wrong('%d pictures, and %d bytes of them' % (seen, len(recon)))
    return blocks


def same(e, s):
    """how many blocks there are, decided and read alike"""
    for a, b in zip(e.blocks, s.seen):
        here = 'the block at row %d, column %d' % (b.row, b.col)
        for name in ('row', 'col', 'size', 'ref', 'tx', 'skip') + (('sub', 'uv') if a.ref[0] == ref.INTRA else ('mode', 'filter', 'mvs')):
            if getattr(a, name) != getattr(b, name):
                raise Wrong('%s has %s %s and not %s' % (here, name, getattr(b, name), getattr(a, name)))
        want = [] if a.skip else [c for part in a.levels for _, c in part]
        if want != [c for _, c in b.coded]:
            raise Wrong('%s has other coefficients' % here)
    if len(e.blocks) != len(s.seen):
        raise Wrong('%d blocks and not %d' % (len(s.seen), len(e.blocks)))
    return len(e.blocks)


def shown(planes, w, h):
    return b''.join(bytes(r[:v]) for p, v, u in zip(planes, (w, (w + 1) // 2, (w + 1) // 2), (h, (h + 1) // 2, (h + 1) // 2)) for r in p[:u])


# ---------------------------------------------------------------- the clips of tests/vp9_enc.tcyr

def mix(x, y, s):
    v = (x * 73856093 ^ y * 19349663 ^ s * 83492791) & 0xffffffff
    return (v * 2654435761 & 0xffffffff) >> 16 & 255


def sample(seed, p, kind, k, x, y, w):
    """sample x, y of plane p of picture k"""
    s, a, b = seed + 1000 * p, 1 + seed % 7, 1 + seed % 5
    if kind == 6:     # squares of 32 samples of luma, each of another kind: blocks of every size
        kind = (2, 0, 4, 1)[(x >> 5 - (p > 0)) + (y >> 5 - (p > 0)) + seed & 3]
    if kind == 0:     # ramps with an edge, a little noise
        return min(40 + x * a + y * b + mix(x, y, s + 7 * k) % 5 + 90 * (x + (y >> 1) > seed % w), 255)
    if kind == 1:     # noise
        return mix(x, y, s + 7 * k)
    if kind == 2:     # nearly flat
        return min(60 + (x * a + y * b >> 4) + k, 255)
    if kind == 3:     # zeros, and a sample here and there
        return mix(x, y, s + 7 * k) if mix(y, x, s) & 3 == 0 else 0
    if kind == 5:     # black and white noise
        return 255 * (mix(x, y, s + 7 * k) & 1)
    if kind == 7:     # stripes at a slope, with a little noise
        return 60 + 120 * (x * (a - 4) + y * (b - 2) + 4096 >> 3 & 1) + (mix(x, y, s + 7 * k) & 7)
    if kind == 8:     # columns of 32 samples of luma, each of its own brightness, with a little noise: blocks twice as high as wide
        return 40 + 60 * ((x >> 5 - (p > 0)) + seed & 3) + (mix(x, y, s + 7 * k) & 3)
    if kind == 9:     # a ramp where from the second picture on a sample here and there is one more
        return min(40 + x * a + y * b, 200) + (k > 0 and mix(x, y, s + 7 * k) == 9 and mix(y, x, s + k) < 16)
    if kind == 11:    # a hill that goes far from picture to picture
        x, y = x << (p > 0), y << (p > 0)
        return 255 - min((x - 10 - k * (1 + seed % 45)) ** 2 + (y - 12 - k * (seed % 19)) ** 2 >> 3, 215)
    if kind == 10:    # the texture below, of one of four scenes, two of which come back
        s, kind = s + 50 * (0, 1, 0, 2, 3, 0)[k % 6], 4
    # a texture that moves by quarters of a sample: between the values of a lattice of 8 samples
    u, v = 4 * x + k * (seed % 23 - 11 >> (p > 0)) + 4096, 4 * y + k * (seed % 17 - 8 >> (p > 0)) + 4096
    i, j, f, g = u >> 5, v >> 5, u & 31, v & 31
    top = mix(i, j, s) * (32 - f) + mix(i + 1, j, s) * f
    low = mix(i, j + 1, s) * (32 - f) + mix(i + 1, j + 1, s) * f
    return top * (32 - g) + low * g + 512 >> 10


def clip(seed, w, h, kind, n):
    return bytes(sample(seed, p, kind, k, x, y, w) for k in range(n) for p in range(3)
                 for y in range((h + 1) // 2 if p else h) for x in range((w + 1) // 2 if p else w))


NAMES = 'q qstep decide level sharp tiles rows made refs keyint force ahead aheadq'.split()
CLIPS = [   # seed, w, h, kind, frames, then NAMES
    (1, 64, 64, 6, 1, 60, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (2, 64, 64, 6, 1, 160, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (3, 72, 40, 0, 2, 100, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (4, 40, 72, 4, 1, 30, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (5, 48, 48, 1, 1, 120, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (6, 48, 48, 2, 2, 80, 40, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (7, 48, 48, 3, 1, 140, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (8, 64, 64, 7, 1, 110, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (9, 48, 32, 7, 1, 20, 0, 63, -1, 3, 0, 0, -1, 3, 0, 0, 0, -1), (10, 32, 48, 7, 1, 200, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (11, 56, 56, 4, 1, 220, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (12, 64, 64, 2, 1, 255, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    # as far from any prediction as can be, by coarse steps: transforms that a decoder may have no room for
    (13, 64, 64, 5, 1, 255, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (14, 32, 32, 5, 1, 235, 0, 319, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (15, 64, 64, 5, 1, 255, 0, 0, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    # nothing lost, and the finest step there is
    (16, 35, 21, 0, 2, 0, 1, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (17, 24, 24, 1, 1, 0, 0, 319, 40, 0, 0, 0, -1, 3, 0, 0, 0, -1), (18, 32, 32, 5, 1, 1, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (19, 16, 16, 1, 1, 0, 0, 0, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    # each decision by itself, and all but one
    (20, 64, 64, 6, 1, 90, 0, 0, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (21, 64, 64, 6, 1, 90, 0, 1, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (22, 40, 40, 6, 1, 90, 0, 2, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (23, 64, 64, 6, 1, 90, 0, 4, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (24, 64, 64, 6, 1, 90, 0, 8, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (25, 64, 64, 6, 1, 90, 0, 16, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (26, 64, 64, 6, 1, 90, 0, 32, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (27, 48, 48, 4, 1, 90, 0, 3, 20, 5, 0, 0, -1, 3, 0, 0, 0, -1),
    (28, 48, 48, 4, 1, 90, 0, 62, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (29, 48, 48, 4, 1, 90, 0, 61, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (30, 48, 48, 4, 1, 90, 0, 59, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (31, 48, 48, 4, 1, 90, 0, 55, 0, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (32, 48, 48, 4, 1, 90, 0, 47, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (33, 48, 48, 4, 1, 90, 0, 31, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (34, 40, 40, 6, 1, 90, 0, 319, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (35, 32, 32, 4, 1, 90, 0, 299, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    # sides of every kind: one sample, one more than a block or a superblock, and less
    (36, 1, 1, 1, 3, 100, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (37, 65, 9, 0, 1, 70, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (38, 9, 65, 0, 1, 70, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (39, 39, 47, 1, 1, 150, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (40, 73, 25, 4, 1, 60, 0, 63, -1, 7, 0, 0, -1, 3, 0, 0, 0, -1), (41, 25, 89, 7, 1, 60, 0, 63, -1, 0, 0, 2, -1, 3, 0, 0, 0, -1), (42, 17, 130, 4, 1, 120, 0, 63, -1, 0, 0, 1, -1, 3, 0, 0, 0, -1), (43, 57, 63, 6, 1, 45, 0, 0, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (51, 128, 64, 8, 2, 120, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (52, 64, 64, 8, 2, 60, 0, 31, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    # where a small mistake shows: in what dividing a square costs, in what lies beside it, and over the frame's edges
    (105, 69, 26, 0, 2, 120, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (131, 104, 72, 2, 2, 60, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (158, 104, 56, 0, 2, 240, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (161, 40, 72, 4, 1, 120, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (184, 112, 56, 6, 1, 120, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (196, 88, 56, 6, 1, 210, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (391, 72, 56, 0, 2, 180, 0, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    # squares that are divided because the frame ends, down to small blocks; all sizes and modes weighed; chroma that a decoder may have no room for
    (116, 72, 72, 5, 2, 90, 0, 62, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (123, 24, 64, 0, 1, 60, 0, 319, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (302, 128, 64, 5, 1, 255, 0, 4, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (215, 88, 40, 4, 1, 150, 0, 1, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),   # (its last byte would look like the end of a superframe's index)
    # tiles beside one another, as many as there may be, and rows of them, some with nothing in them
    (44, 456, 8, 4, 1, 100, 0, 63, -1, 0, 6, 0, -1, 3, 0, 0, 0, -1), (45, 520, 16, 0, 1, 130, 0, 1, -1, 0, 1, 1, -1, 3, 0, 0, 0, -1), (46, 24, 24, 0, 1, 90, 0, 63, -1, 0, 3, 2, -1, 3, 0, 0, 0, -1),
    (53, 448, 8, 0, 1, 140, 0, 1, -1, 0, 6, 0, -1, 3, 0, 0, 0, -1),   # (one superblock less than two tiles want)
    # another index than the encoder was made with, and one that jumps
    (47, 32, 32, 4, 3, 40, 0, 63, -1, 0, 0, 0, 200, 3, 0, 0, 0, -1), (48, 32, 32, 4, 4, 230, 70, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (49, 40, 24, 0, 4, 250, 253, 63, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (50, 48, 48, 4, 2, 180, 0, 63, 63, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    # inter frames: vectors in quarters and eighths, all three references, other sizes of blocks
    (60, 64, 64, 6, 2, 100, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (61, 48, 48, 4, 3, 60, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (62, 40, 56, 4, 4, 20, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (63, 48, 32, 10, 7, 50, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (66, 48, 48, 7, 3, 150, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (67, 56, 24, 8, 3, 199, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (68, 24, 24, 10, 13, 80, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (69, 24, 24, 10, 10, 80, 0, 127, -1, 0, 0, 0, -1, 1, 0, 0, 0, -1), (70, 24, 24, 10, 10, 80, 0, 127, -1, 0, 0, 0, -1, 2, 0, 0, 0, -1),
    (90, 64, 64, 4, 3, 200, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (91, 64, 64, 2, 3, 120, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (92, 32, 64, 0, 3, 230, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    # nothing lost, though a block without residue would cost less
    (200, 64, 64, 9, 2, 0, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (65, 32, 32, 1, 2, 0, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    # key frames between them, asked for and by their count
    (71, 16, 16, 4, 10, 120, 0, 127, -1, 0, 0, 0, -1, 3, 4, 0, 0, -1), (72, 16, 16, 10, 9, 100, 0, 127, -1, 0, 0, 0, -1, 3, 0, 3, 0, -1),
    # with one decision less, or none but where a block comes from, and with all there is to weigh
    (73, 72, 72, 4, 2, 127, 0, 64, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (74, 56, 56, 4, 2, 90, 0, 65, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (75, 64, 64, 7, 2, 90, 0, 68, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (76, 32, 32, 4, 3, 90, 0, 383, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (77, 40, 40, 6, 2, 60, 0, 123, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (78, 24, 40, 10, 5, 140, 0, 95, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    # sides of every kind, tiles, an index that jumps, coarse steps far from any prediction
    (79, 1, 1, 1, 3, 100, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (80, 39, 47, 4, 3, 90, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (81, 17, 130, 4, 2, 120, 0, 127, -1, 0, 0, 1, -1, 3, 0, 0, 0, -1),
    (82, 456, 8, 4, 2, 100, 0, 127, -1, 0, 6, 0, -1, 3, 0, 0, 0, -1), (83, 40, 24, 4, 5, 250, 253, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (84, 48, 40, 5, 2, 255, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (85, 32, 32, 4, 3, 40, 0, 127, -1, 0, 0, 0, 200, 3, 0, 0, 0, -1), (86, 73, 25, 10, 4, 170, 0, 127, 20, 4, 0, 0, -1, 3, 0, 0, 0, -1),
    # a picture coded ahead of its turn, now and then: with key frames between, finer, over what is lossless, and where there are too few references for one
    (87, 40, 40, 4, 6, 80, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 5, -1), (88, 24, 24, 10, 14, 60, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 4, 30), (89, 16, 16, 4, 12, 100, 0, 127, -1, 0, 0, 0, -1, 3, 5, 0, 3, -1),
    (93, 24, 16, 4, 5, 0, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 3, 0), (94, 16, 24, 10, 6, 90, 9, 127, -1, 0, 0, 0, -1, 2, 0, 0, 3, -1), (95, 48, 48, 4, 4, 150, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 3, 100),
    # small blocks with vectors of their own, and the mean of two pictures
    (96, 40, 40, 6, 3, 25, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (97, 32, 48, 4, 5, 15, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (98, 24, 24, 7, 5, 40, 0, 383, -1, 0, 0, 0, -1, 3, 0, 0, 4, -1),
    # a key frame while a later picture is ahead, and between pictures that move: nothing of before it counts; one ahead without loss among others with it
    (99, 16, 16, 4, 12, 100, 0, 127, -1, 0, 0, 0, -1, 3, 0, 3, 10, -1), (106, 32, 32, 11, 7, 60, 0, 127, -1, 0, 0, 0, -1, 3, 4, 0, 0, -1), (107, 24, 24, 4, 4, 90, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 3, 0),
    # where a small mistake shows, sought fault by fault: in which parts of a small block a filter counts, how vectors are begun with, corners of the search, what is left of what lost
    (407, 24, 40, 8, 4, 10, 0, 127, -1, 0, 0, 0, -1, 1, 0, 0, 3, -1), (499, 16, 32, 4, 3, 110, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, 40), (125, 16, 24, 0, 3, 0, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 3, 40),
    (311, 16, 16, 4, 3, 10, 0, 383, -1, 0, 0, 0, -1, 2, 0, 0, 0, 40), (704, 40, 40, 4, 2, 0, 0, 127, -1, 0, 0, 0, -1, 1, 0, 0, 0, -1), (734, 24, 40, 11, 2, 110, 0, 383, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
    (242, 24, 32, 11, 2, 150, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, 40), (936, 40, 24, 8, 2, 0, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, 40), (553, 24, 16, 0, 4, 10, 0, 127, -1, 0, 0, 0, -1, 2, 0, 0, 0, -1),
    (381, 16, 40, 10, 3, 30, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (984, 40, 24, 11, 3, 0, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, 40), (945, 40, 40, 6, 2, 30, 0, 383, -1, 0, 0, 0, -1, 3, 0, 0, 0, 40),
    (345, 40, 40, 0, 4, 30, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1), (968, 31, 6, 6, 3, 0, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, 40), (431, 40, 72, 6, 2, 60, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 3, -1),
    (621, 40, 40, 6, 2, 190, 0, 127, -1, 0, 0, 0, -1, 1, 0, 0, 3, 40), (995, 40, 16, 4, 2, 0, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 3, 40), (577, 64, 64, 11, 3, 250, 0, 127, -1, 0, 0, 0, -1, 3, 0, 0, 0, 40),
    # far on the right, in the second of two tiles
    (108, 1152, 8, 10, 3, 100, 0, 65, -1, 0, 1, 0, -1, 3, 0, 0, 0, -1), (664, 1152, 8, 10, 2, 20, 0, 65, -1, 0, 0, 0, -1, 3, 0, 0, 0, -1),
]


def fold(x, data):
    for v in data:
        x = (x * 1000003 ^ v) & pic.MASK
    return x


def ref_s64(v):
    return v - (1 << 64) if v >> 63 else v


def kinds(told):
    """what vp9_encoder_blocks says of the frames: blocks of each size, transforms' sizes, blocks to skip, blocks from each reference, and from two; of those that are shown"""
    n = [0] * 22
    for e in [e for e, _, show in told if show]:
        for m in e.blocks:
            n[m.size] += 1
            n[13 + m.tx] += 1
            n[17] += m.skip
            if m.ref[0] > ref.INTRA:
                n[17 + m.ref[0]] += 1
                n[21] += m.ref[1] > ref.INTRA
    return n


def times(i, j, seed):
    """how often a value was read: none, a few, many"""
    v = mix(i, j, seed)
    return 0 if v < 60 else v & 15 if v < 120 else v if v < 200 else v * mix(j, i, seed)


def choices():
    """the lines of tests/vp9_enc.tcyr's ve_choice( seed, tx_mode, x over the probabilities ): counts drawn by a rule"""
    t, out = ref.Tables(), []
    for seed in range(8):
        def n(i, j):
            return times(i, j, seed)
        mode = (4, 4, 4, 3, 2, 1, 0, 4)[seed]
        count = {'skip': [[n(i, j) for j in range(2)] for i in range(3)], 'tx8': [[n(10 + i, j) for j in range(2)] for i in range(2)], 'tx16': [[n(20 + i, j) for j in range(3)] for i in range(2)],
                 'tx32': [[n(30 + i, j) for j in range(4)] for i in range(2)], 'token': ref.shape((4, 2, 2, 6, 6, 3)), 'more': ref.shape((4, 2, 2, 6, 6, 2))}
        large = {}
        for tx in range(4):
            for chroma in range(2):
                for band in range(6):
                    for x in range(3 if band == 0 else 6):
                        at = 100 + (tx * 4 + chroma * 2) * 36 + band * 6 + x
                        zero, one = n(at, 0), n(at, 1)
                        c = [0, 0] + [n(at, k) >> 4 for k in range(2, 11)]
                        count['token'][tx][chroma][0][band][x] = [zero, one, sum(c)]
                        count['more'][tx][chroma][0][band][x] = [n(at, 12), n(at, 13)]
                        large[tx, chroma, 0, band, x] = c
        p = chosen(t, t.default, mode, count, large)
        flat = [v for tx in range(4) for chroma in range(2) for inter in range(2) for band in range(6) for x in range(3 if band == 0 else 6) for v in p['coef'][tx][chroma][inter][band][x]]
        flat += list(ref.flat([p['tx8'], p['tx16'], p['tx32'], p['skip']]))
        out.append('    ve_choice(%d, %d, %d);' % (seed, mode, ref_s64(fold(7, flat))))
    return [v.replace(', -', ', 0 - ') for v in out]


def choices_p():
    """...and of ve_choice_p( seed, x ): of what a key frame has not; each set of counts is a row"""
    t, out = ref.Tables(), []
    for seed in range(4):
        row, count, p = 300, {}, ref.copied(t.default)
        for name, sets, leaves in (('inter_mode', 7, 4), ('interp_filter', 4, 3), ('is_inter', 4, 2), ('single_ref', 10, 2), ('comp_mode', 5, 2), ('comp_ref', 5, 2), ('y_mode', 4, 10), ('partition', 16, 4)):
            count[name] = [[times(row + i, j, seed) for j in range(leaves)] for i in range(sets)]
            row += sets
        count['single_ref'] = [count['single_ref'][i:i + 2] for i in range(0, 10, 2)]
        chosen_p(p, count)
        out.append('    ve_choice_p(%d, %d);' % (seed, ref_s64(fold(7, [v for name, _ in INTER_SETS for v in ref.flat(p[name])]))))
    return [v.replace(', -', ', 0 - ') for v in out]


def pinned(c):
    """(the line of a clip: what the driver makes of it, once it has passed the judge, or None; why it has not; what it had)"""
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build')) as d:
        os.makedirs(d + '/build')
        yuv = clip(*c[:5])
        with open(d + '/build/vp9-enc.yuv', 'wb') as f:
            f.write(yuv)
        with open(d + '/build/vp9-enc.cfg', 'w') as f:
            f.write(' '.join('%s=%d' % x for x in [('w', c[1]), ('h', c[2]), ('frames', c[4])] + list(zip(NAMES, c[5:]))))
        r = subprocess.run([os.path.join(ROOT, 'build', 'drishti-vp9-enc')], cwd=d, capture_output=True, text=True)
        if r.returncode:
            return None, '%s: the driver says %s' % (c, r.stdout), None
        with open(d + '/build/vp9-enc.ivf', 'rb') as f, open(d + '/build/vp9-enc-recon.yuv', 'rb') as g:
            stream, recon = f.read(), g.read()
    told, start = [], time.time()
    try:
        judge(stream, yuv, dict(zip(NAMES, c[5:])), recon, told=told)
    except Wrong as x:
        return None, '%s: %s' % (c, x), None
    data = b''.join(ref.chunks(stream))
    n = kinds(told)
    line = '    ve_clip(%s, %d, %d,\n      %d, %d);' % (', '.join(str(v) if v >= 0 else '0 - %d' % -v for v in c), len(data), ref_s64(fold(7, data)), ref_s64(fold(7, recon)), ref_s64(fold(7, n)))
    return line.replace(', -', ', 0 - ').replace('      -', '      0 - '), None, (n, sum(e.refused for e, _, _ in told), {v for _, v, _ in told}, {m.uv for e, _, _ in told for m in e.blocks},
                                                                                {v for e, _, _ in told for m in e.blocks for v in m.sub}, time.time() - start)


def suite():
    out = ['# tests/vp9/encoded.cyr — made by scripts/refs/vp9_enc_ref.py suite, which says what the clips are and has judged',
           '# every choice in the streams. Not to be edited. ve_clip( seed, width, height, kind, frames,',
           '# %s,' % ', '.join(NAMES), '# the bytes of its chunks, x over them, x over its pictures, x over what vp9_encoder_blocks says of them )', 'fn ve_clips(): i64 {']
    with ProcessPoolExecutor(min(len(CLIPS), max((os.cpu_count() or 2) - 2, 1))) as ex:
        # (the longest first)
        order = sorted(range(len(CLIPS)), key=lambda i: -CLIPS[i][1] * CLIPS[i][2] * CLIPS[i][4] * (1 + 7 * ((CLIPS[i][7] & INTER) > 0) * (CLIPS[i][4] > 1)))
        done = dict(zip(order, ex.map(pinned, [CLIPS[i] for i in order])))
        got = [done[i] for i in range(len(CLIPS))]
    print('%d s for the longest: %s' % max((had[-1], c[0]) for c, (_, _, had) in zip(CLIPS, got) if had))
    if any(why for _, why, _ in got):
        raise SystemExit('\n'.join(why for _, why, _ in got if why))
    # between them they have all that there is to choose
    n = [sum(v) for v in zip(*(had[0] for _, _, had in got))]
    refused, levels, uv, luma = sum(had[1] for _, _, had in got), *(set().union(*(had[k] for _, _, had in got)) for k in (2, 3, 4))
    print('blocks %s, %d transforms refused, filter levels %s' % (n, refused, sorted(levels)))
    if min(n) < 10 or not refused or len(uv) < 10 or len(luma) < 10 or not {0, 63} <= levels:
        raise SystemExit('the clips have not all that they are there for: chroma modes %s, luma modes %s' % (sorted(uv), sorted(luma)))
    return '\n'.join(out + [line for line, _, _ in got] + ['    return %d;' % len(CLIPS), '}', '# ve_choice( seed, tx_mode, x over the probabilities that are sent )',
                                                          'fn ve_choices(): i64 {'] + choices() + choices_p() + ['    return 0;', '}', ''])


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['suite']:
        got = suite()   # (before the file is opened: what does not pass leaves the old one)
        with open(os.path.join(ROOT, 'tests', 'vp9', 'encoded.cyr'), 'w') as f:
            f.write(got)
        raise SystemExit(0)
    if len(a) < 3 or a[0] != 'judge':
        raise SystemExit(__doc__)
    with open(a[1], 'rb') as f, open(a[2], 'rb') as g:
        k = dict(x.split('=') for x in a[3:])
        try:
            print('%d blocks are as they should be' % judge(f.read(), g.read(), {x: int(v) for x, v in k.items()}))
        except Wrong as x:
            raise SystemExit('wrong: %s' % x)
