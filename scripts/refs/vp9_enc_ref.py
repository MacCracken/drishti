#!/usr/bin/env -S python3 -P
"""scripts/refs/vp9_enc_ref.py: whether drishti's VP9 encoder chose as it says it does (0.11.6): the rules stated in src/vp9_enc.cyr, worked out
again over the port of the standard (vp9_ref.py reads, vp9_pic_ref.py makes the pictures) and the transforms derived in vp9_fwd_ref.py. No decoder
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
PART, SUB, TX, YMODE, UVMODE, LOOP, FULL = 1, 2, 4, 8, 16, 32, 64
ALL = 63
YMODES, SUBMODES, UVMODES, ROUND, LAMBDA = 4, 5, 3, 48, 80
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


TREES = dict(mode=ref.INTRA_MODE, partition=ref.PARTITION, token=ref.TOKEN, tx8=ref.TX8, tx16=ref.TX16, tx32=ref.TX32)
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
        self.tx = self.skip = self.uv = self.mode = 0
        self.sub = [0] * 4
        self.levels = self.how = ([], [])   # of luma and of chroma: of each transform (its levels in the order of the scan, its coefficients by place),
        # and (its size, its scan, its context)
        self.ref, self.segment = [ref.INTRA, 0], 0     # (for the port's loop filter)


class Tried:
    """what a plane comes to with one mode: sums, contexts, transforms, samples"""

    def __init__(self, say, near):
        self.sse, self.rate, self.say, self.any, self.levels, self.how, self.near = 0, say, say, 0, [], [], near


class Encoder:
    def __init__(self, t, src, w, h, q, decide, tiles, rows):
        self.t, self.src, self.q, self.decide = t, src, q, decide
        self.w, self.h, self.cols, self.rows = w, h, w + 7 >> 3, h + 7 >> 3
        self.lossless = q == 0
        self.dc, self.ac = t.dc_q[8][q], t.ac_q[8][q]
        self.lam = self.ac * self.ac * LAMBDA >> 4
        self.root = math.isqrt(self.lam)
        self.p = ref.copied(t.default)
        self.tx_mode = 0 if self.lossless else 4 if decide & TX else 3
        self.rec = [[[0] * len(r) for r in p] for p in src]
        wide = self.cols + 7 & ~7
        self.above = [[0] * (2 * wide + 16), [0] * (wide + 8), [0] * (wide + 8)]
        self.above_part = [0] * (wide + 8)
        self.grid, self.blocks, self.costs, self.refused = {}, [], {}, 0   # refused: transforms worth their bits that a decoder may have no room for
        sb = self.cols + 7 >> 3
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
            p = self.p['coef'][probs[0]][probs[1]][0][band][ctx]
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

    def weigh(self, tx, plane, kind, ctx, levels):
        probs = tx, int(plane > 0)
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
        pred = self.predicted(plane, x, y, tx, mode, self.up is not None or y > y0, self.beside is not None or x > x0, right)
        src = [r[x:x + n] for r in self.src[plane][y:y + n]]
        w, h = self.inside(plane, x, y, n)

        def error(rows):
            return sse([r[:w] for r in rows[:h]], [r[:w] for r in src[:h]])
        kind = fwd.WHT if self.lossless else 0 if plane or tx == 3 else ref.TXFM[mode]
        order = 'default' if plane or tx == 3 or self.lossless else ref.KIND[mode]
        coefs = fwd.transform([[a - b for a, b in zip(r, t)] for r, t in zip(src, pred)], tx + 2, kind)
        lev, c = fwd.quantized(coefs, tx + 2, kind, self.dc, self.ac, ROUND, self.t.scans[tx, order])
        i, j, step = x - x0 >> 2, y - y0 >> 2, 1 << tx
        ctx = any(near[0][i:i + step]) + any(near[1][j:j + step])
        d, rate = error(pred), self.weigh(tx, plane, order, ctx, [])
        out = pred
        if lev:
            add, _ = pic.inverse(tx + 2, c, kind & 3, self.lossless, 8)
            made = [[min(255, max(0, a + b)) for a, b in zip(r, t)] for r, t in zip(pred, add)]
            dd, rr = error(made), self.weigh(tx, plane, order, ctx, lev)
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
        return self.ranked(guess, costs)[:some]

    def ranked(self, guess, costs):
        return sorted(range(10), key=lambda k: ((guess[k] << 8) + (self.root * costs[k] >> 6), k))

    def mode_costs(self, m, i):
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
        costs, best, kept = [tree('mode', self.t.kf_uv_mode[m.mode], k) for k in range(10)], None, None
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

    def block(self, r, c, size, limit):
        """J, D and R of the block, which is in place; or None"""
        m = Block(r, c, size)
        self.up = self.grid.get((r - 1, c))
        self.beside = self.grid.get((r, c - 1)) if c > self.col0 else None
        y, j = (self.subs if size < ref.B8 else self.luma)(m, limit)
        if y is None:
            return None
        uv = self.chroma(m, limit - j)
        if uv is None:
            return None
        p = self.p['skip'][(self.up.skip if self.up else 0) + (self.beside.skip if self.beside else 0)]
        m.skip = int(not y.any + uv.any)
        d = y.sse + uv.sse
        rate = y.say + uv.say + bit(p, 1) if m.skip else y.rate + uv.rate + bit(p, 0)
        m.levels, m.how = (y.levels, uv.levels), (y.how, uv.how)
        j = self.cost(d, rate)
        if j >= limit:
            return None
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
        p = self.t.kf_partition[ctx]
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
        self.seen = []

    def see_frame(self):
        self.read_by, self.seen = ref.copied(self.p), []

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
                        large.setdefault((tx, chroma, band, x), [0] * 11)[token] += 1
    return chosen(e.t, e.p, e.tx_mode, s.counted, large)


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
            for band in range(6):
                for x in range(3 if band == 0 else 6):
                    v, (zero, one, two), (none, some) = new[chroma][0][band][x], count['token'][tx][chroma][0][band][x], count['more'][tx][chroma][0][band][x]

                    def behind(q, c=large.get((tx, chroma, band, x), [])):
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


DEFAULTS = dict(q=60, qstep=0, decide=ALL, level=-1, sharp=0, tiles=0, rows=0, made=-1)


def frames(stream):
    return [f for chunk in ref.chunks(stream) for f in ref.superframe(chunk)]


def headers(stream, w, h, sets, tables=None):
    """how many frames there are, the header of each being what the settings ask for; or Wrong"""
    k, s, n = dict(DEFAULTS, **sets), ref.Stream(tables or ref.Tables()), 0
    for n, f in enumerate(frames(stream), 1):
        s.uncompressed_header(ref.Bits(f))
        q = (k['q'] + (n - 1) * k['qstep']) % 256
        sb = s.cols + 7 >> 3
        want = dict(frame_type=ref.KEY, show=1, profile=0, w=w, h=h, render=(w, h), resilient=0, color_space=0, color_range=0, depth=8, ssx=1, ssy=1, refresh=255,
                    refresh_context=1, parallel=0, context=0, sharp=k['sharp'], delta=0, q=q, q_delta=[0] * 3, segments=0, tile_rows=k['rows'],
                    tile_cols=max(min(k['tiles'], max(0, sb.bit_length() - 3)), next(i for i in range(7) if 64 << i >= sb)))
        if k['level'] >= 0 or not k['decide'] & LOOP or not q:
            want['level'] = 0 if not q else k['level'] if k['level'] >= 0 else q * 3 >> 4
        have = {x: getattr(s, x) for x in want}
        have['render'] = tuple(have['render'])
        bad = ['%s is %s and not %s' % (x, have[x], want[x]) for x in want if have[x] != want[x]]
        if bad:
            raise Wrong('frame %d, its header: %s' % (n - 1, '; '.join(bad)))
    return n


def judge(stream, yuv, sets, recon=None, tables=None, told=None):
    """how many blocks were decided, each as the stream has it; or Wrong. sets: the driver's settings; recon: what the encoder says the pictures are"""
    k, s = dict(DEFAULTS, **sets), Reading(tables or ref.Tables(), pic)
    n, blocks = 0, 0
    for f in frames(stream):
        for _ in [ref.one_frame(s, f, n)]:
            pass
        w, h = s.w, s.h
        if not n:
            headers(stream, w, h, sets, s.t)
        try:
            q = (k['q'] + n * k['qstep']) % 256
            e = Encoder(s.t, padded(yuv, w, h, n), w, h, q, k['decide'], k['tiles'], k['rows'])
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
            if recon is not None and got != recon[n * size:(n + 1) * size]:
                raise Wrong('the encoder says another picture')
        except Wrong as x:
            raise Wrong('frame %d: %s' % (n, x))
        if told is not None:
            told.append((e, s.level))
        n += 1
    if recon is not None and len(recon) != n * size:
        raise Wrong('%d frames, and %d bytes of pictures' % (n, len(recon)))
    return blocks


def same(e, s):
    """how many blocks there are, decided and read alike"""
    for a, b in zip(e.blocks, s.seen):
        here = 'the block at row %d, column %d' % (b.row, b.col)
        for name in ('row', 'col', 'size', 'tx', 'sub', 'uv', 'skip'):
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
    # a texture that moves by quarters of a sample: between the values of a lattice of 8 samples
    u, v = 4 * x + k * (seed % 23 - 11 >> (p > 0)) + 4096, 4 * y + k * (seed % 17 - 8 >> (p > 0)) + 4096
    i, j, f, g = u >> 5, v >> 5, u & 31, v & 31
    top = mix(i, j, s) * (32 - f) + mix(i + 1, j, s) * f
    low = mix(i, j + 1, s) * (32 - f) + mix(i + 1, j + 1, s) * f
    return top * (32 - g) + low * g + 512 >> 10


def clip(seed, w, h, kind, n):
    return bytes(sample(seed, p, kind, k, x, y, w) for k in range(n) for p in range(3)
                 for y in range((h + 1) // 2 if p else h) for x in range((w + 1) // 2 if p else w))


NAMES = 'q qstep decide level sharp tiles rows made'.split()
CLIPS = [   # seed, w, h, kind, frames, then NAMES
    (1, 64, 64, 6, 1, 60, 0, 63, -1, 0, 0, 0, -1), (2, 64, 64, 6, 1, 160, 0, 63, -1, 0, 0, 0, -1), (3, 72, 40, 0, 2, 100, 0, 63, -1, 0, 0, 0, -1), (4, 40, 72, 4, 1, 30, 0, 63, -1, 0, 0, 0, -1),
    (5, 48, 48, 1, 1, 120, 0, 63, -1, 0, 0, 0, -1), (6, 48, 48, 2, 2, 80, 40, 63, -1, 0, 0, 0, -1), (7, 48, 48, 3, 1, 140, 0, 63, -1, 0, 0, 0, -1), (8, 64, 64, 7, 1, 110, 0, 63, -1, 0, 0, 0, -1),
    (9, 48, 32, 7, 1, 20, 0, 63, -1, 3, 0, 0, -1), (10, 32, 48, 7, 1, 200, 0, 63, -1, 0, 0, 0, -1), (11, 56, 56, 4, 1, 220, 0, 63, -1, 0, 0, 0, -1), (12, 64, 64, 2, 1, 255, 0, 63, -1, 0, 0, 0, -1),
    # as far from any prediction as can be, by coarse steps: transforms that a decoder may have no room for
    (13, 64, 64, 5, 1, 255, 0, 63, -1, 0, 0, 0, -1), (14, 32, 32, 5, 1, 235, 0, 127, -1, 0, 0, 0, -1), (15, 64, 64, 5, 1, 255, 0, 0, -1, 0, 0, 0, -1),
    # nothing lost, and the finest step there is
    (16, 35, 21, 0, 2, 0, 1, 63, -1, 0, 0, 0, -1), (17, 24, 24, 1, 1, 0, 0, 127, 40, 0, 0, 0, -1), (18, 32, 32, 5, 1, 1, 0, 63, -1, 0, 0, 0, -1), (19, 16, 16, 1, 1, 0, 0, 0, -1, 0, 0, 0, -1),
    # each decision by itself, and all but one
    (20, 64, 64, 6, 1, 90, 0, 0, -1, 0, 0, 0, -1), (21, 64, 64, 6, 1, 90, 0, 1, -1, 0, 0, 0, -1), (22, 40, 40, 6, 1, 90, 0, 2, -1, 0, 0, 0, -1), (23, 64, 64, 6, 1, 90, 0, 4, -1, 0, 0, 0, -1),
    (24, 64, 64, 6, 1, 90, 0, 8, -1, 0, 0, 0, -1), (25, 64, 64, 6, 1, 90, 0, 16, -1, 0, 0, 0, -1), (26, 64, 64, 6, 1, 90, 0, 32, -1, 0, 0, 0, -1), (27, 48, 48, 4, 1, 90, 0, 3, 20, 5, 0, 0, -1),
    (28, 48, 48, 4, 1, 90, 0, 62, -1, 0, 0, 0, -1), (29, 48, 48, 4, 1, 90, 0, 61, -1, 0, 0, 0, -1), (30, 48, 48, 4, 1, 90, 0, 59, -1, 0, 0, 0, -1), (31, 48, 48, 4, 1, 90, 0, 55, 0, 0, 0, 0, -1),
    (32, 48, 48, 4, 1, 90, 0, 47, -1, 0, 0, 0, -1), (33, 48, 48, 4, 1, 90, 0, 31, -1, 0, 0, 0, -1), (34, 40, 40, 6, 1, 90, 0, 127, -1, 0, 0, 0, -1), (35, 32, 32, 4, 1, 90, 0, 107, -1, 0, 0, 0, -1),
    # sides of every kind: one sample, one more than a block or a superblock, and less
    (36, 1, 1, 1, 3, 100, 0, 63, -1, 0, 0, 0, -1), (37, 65, 9, 0, 1, 70, 0, 63, -1, 0, 0, 0, -1), (38, 9, 65, 0, 1, 70, 0, 63, -1, 0, 0, 0, -1), (39, 39, 47, 1, 1, 150, 0, 63, -1, 0, 0, 0, -1),
    (40, 73, 25, 4, 1, 60, 0, 63, -1, 7, 0, 0, -1), (41, 25, 89, 7, 1, 60, 0, 63, -1, 0, 0, 2, -1), (42, 17, 130, 4, 1, 120, 0, 63, -1, 0, 0, 1, -1), (43, 57, 63, 6, 1, 45, 0, 0, -1, 0, 0, 0, -1),
    (51, 128, 64, 8, 2, 120, 0, 63, -1, 0, 0, 0, -1), (52, 64, 64, 8, 2, 60, 0, 31, -1, 0, 0, 0, -1),
    # where a small mistake shows: in what dividing a square costs, in what lies beside it, and over the frame's edges
    (105, 69, 26, 0, 2, 120, 0, 63, -1, 0, 0, 0, -1), (131, 104, 72, 2, 2, 60, 0, 63, -1, 0, 0, 0, -1), (158, 104, 56, 0, 2, 240, 0, 63, -1, 0, 0, 0, -1), (161, 40, 72, 4, 1, 120, 0, 63, -1, 0, 0, 0, -1),
    (184, 112, 56, 6, 1, 120, 0, 63, -1, 0, 0, 0, -1), (196, 88, 56, 6, 1, 210, 0, 63, -1, 0, 0, 0, -1), (391, 72, 56, 0, 2, 180, 0, 63, -1, 0, 0, 0, -1),
    # squares that are divided because the frame ends, down to small blocks; all sizes and modes weighed; chroma that a decoder may have no room for
    (116, 72, 72, 5, 2, 90, 0, 62, -1, 0, 0, 0, -1), (123, 24, 64, 0, 1, 60, 0, 127, -1, 0, 0, 0, -1), (302, 128, 64, 5, 1, 255, 0, 4, -1, 0, 0, 0, -1),
    (215, 88, 40, 4, 1, 150, 0, 1, -1, 0, 0, 0, -1),   # (its last byte would look like the end of a superframe's index)
    # tiles beside one another, as many as there may be, and rows of them, some with nothing in them
    (44, 456, 8, 4, 1, 100, 0, 63, -1, 0, 6, 0, -1), (45, 520, 16, 0, 1, 130, 0, 1, -1, 0, 1, 1, -1), (46, 24, 24, 0, 1, 90, 0, 63, -1, 0, 3, 2, -1),
    (53, 448, 8, 0, 1, 140, 0, 1, -1, 0, 6, 0, -1),   # (one superblock less than two tiles want)
    # another index than the encoder was made with, and one that jumps
    (47, 32, 32, 4, 3, 40, 0, 63, -1, 0, 0, 0, 200), (48, 32, 32, 4, 4, 230, 70, 63, -1, 0, 0, 0, -1), (49, 40, 24, 0, 4, 250, 253, 63, -1, 0, 0, 0, -1), (50, 48, 48, 4, 2, 180, 0, 63, 63, 0, 0, 0, -1),
]


def fold(x, data):
    for v in data:
        x = (x * 1000003 ^ v) & pic.MASK
    return x


def ref_s64(v):
    return v - (1 << 64) if v >> 63 else v


def kinds(told):
    """what vp9_encoder_blocks says of the frames: blocks of each size, transforms' sizes, blocks to skip"""
    n = [0] * 18
    for e, _ in told:
        for m in e.blocks:
            n[m.size] += 1
            n[13 + m.tx] += 1
            n[17] += m.skip
    return n


def choices():
    """the lines of tests/vp9_enc.tcyr's ve_choice( seed, tx_mode, x over the probabilities ): counts drawn by a rule"""
    t, out = ref.Tables(), []
    for seed in range(8):
        def n(i, j):   # none, a few, many
            v = mix(i, j, seed)
            return 0 if v < 60 else v & 15 if v < 120 else v if v < 200 else v * mix(j, i, seed)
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
                        large[tx, chroma, band, x] = c
        p = chosen(t, t.default, mode, count, large)
        flat = [v for tx in range(4) for chroma in range(2) for inter in range(2) for band in range(6) for x in range(3 if band == 0 else 6) for v in p['coef'][tx][chroma][inter][band][x]]
        flat += list(ref.flat([p['tx8'], p['tx16'], p['tx32'], p['skip']]))
        out.append('    ve_choice(%d, %d, %d);' % (seed, mode, ref_s64(fold(7, flat))))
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
    told = []
    try:
        judge(stream, yuv, dict(zip(NAMES, c[5:])), recon, told=told)
    except Wrong as x:
        return None, '%s: %s' % (c, x), None
    data = b''.join(frames(stream))
    n = kinds(told)
    line = '    ve_clip(%s, %d, %d,\n      %d, %d);' % (', '.join(str(v) if v >= 0 else '0 - %d' % -v for v in c), len(data), ref_s64(fold(7, data)), ref_s64(fold(7, recon)), ref_s64(fold(7, n)))
    return line.replace(', -', ', 0 - ').replace('      -', '      0 - '), None, (n, sum(e.refused for e, _ in told), {v for _, v in told}, {m.uv for e, _ in told for m in e.blocks},
                                                                                {v for e, _ in told for m in e.blocks for v in m.sub})


def suite():
    out = ['# tests/vp9/encoded.cyr — made by scripts/refs/vp9_enc_ref.py suite, which says what the clips are and has judged',
           '# every choice in the streams. Not to be edited. ve_clip( seed, width, height, kind, frames,',
           '# %s, the bytes of its frames, x over them,' % ', '.join(NAMES), '# x over its pictures, x over what vp9_encoder_blocks says of them )', 'fn ve_clips(): i64 {']
    with ProcessPoolExecutor(min(len(CLIPS), max((os.cpu_count() or 2) - 2, 1))) as ex:
        got = list(ex.map(pinned, CLIPS))
    if any(why for _, why, _ in got):
        raise SystemExit('\n'.join(why for _, why, _ in got if why))
    # between them they have all that there is to choose
    n = [sum(v) for v in zip(*(had[0] for _, _, had in got))]
    refused, levels, uv, luma = sum(had[1] for _, _, had in got), *(set().union(*(had[k] for _, _, had in got)) for k in (2, 3, 4))
    print('blocks %s, %d transforms refused, filter levels %s' % (n, refused, sorted(levels)))
    if min(n) < 3 or not refused or len(uv) < 10 or len(luma) < 10 or not {0, 63} <= levels:
        raise SystemExit('the clips have not all that they are there for: chroma modes %s, luma modes %s' % (sorted(uv), sorted(luma)))
    return '\n'.join(out + [line for line, _, _ in got] + ['    return %d;' % len(CLIPS), '}', '# ve_choice( seed, tx_mode, x over the probabilities that are sent )',
                                                          'fn ve_choices(): i64 {'] + choices() + ['    return 0;', '}', ''])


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
