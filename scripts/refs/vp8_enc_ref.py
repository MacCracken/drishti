#!/usr/bin/env -S python3 -P
"""scripts/refs/vp8_enc_ref.py: whether drishti's VP8 encoder chose as it says it does (0.11.5): the rules stated at the head of
src/vp8_enc.cyr, worked out again over the port of RFC 6386 (vp8_ref.py reads, vp8_pic_ref.py makes the pictures) and the transforms derived in
vp8_fwd_ref.py. No decoder can judge this: a stream with the worse of two modes decodes as well.

  vp8_enc_ref.py judge STREAM.ivf SOURCE.yuv [name=number ...]    settings as the driver has them (programs/vp8-enc.cyr): all that differ from its own
  vp8_enc_ref.py suite        tests/vp8/encoded.cyr: of clips made by a rule that tests/vp8_enc.tcyr has too, what build/drishti-vp8-enc makes,
                              once each stream has passed the judge and the port's pictures are the encoder's own

At every macroblock each choice that `decide` allows is made over the picture as it stands there, its levels, its samples, its bits by the
probabilities the frame began with, and the least J = D * 256 + lambda * R / 256 has to be what the stream has, the first of those that are
as good: its modes, its vectors, which the search as src/vp8_me.cyr tells it has to find, and every level. Then the frame: each probability that is sent pays for itself and none is left out that would, the
one that says a macroblock is skipped, and the filter's level is where the search ends. And each setting has done what it says: `headers`
holds every frame's header to what was asked for, by the port's reading of it, in streams of any size.

A frame that had to be coded again, its first partition having been too long, is judged by the price the encoder says it was coded at (the
driver's lines PRICE): what a bit of that partition weighs."""
import importlib.util
import math
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def load(name, *path):
    if name in sys.modules:
        return sys.modules[name]
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = sys.modules[name] = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


ref = load('vp8_ref', 'scripts', 'refs', 'vp8_ref.py')
pic = load('vp8_pic_ref', 'scripts', 'refs', 'vp8_pic_ref.py')
fwd = load('vp8_fwd_ref', 'scripts', 'refs', 'vp8_fwd_ref.py')
COST = [2048] + [math.floor(256 * math.log2(256 / n) + 0.5) for n in range(1, 257)]
Y, SUB, UV, LOOP, P, SPLIT, SCENE, ALL = 1, 2, 4, 8, 16, 32, 64, 127
GOLDEN, HEX, TWICE, FAR, LONG = 8, 16, 2, 2046, 32760
PAD = 20         # samples outside the picture that a prediction's plane has: a macroblock may lie its own size outside
ROUND, LAMBDA = 43, 74
MOST = 1 << 62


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
        self[k] = got = way(*k)
        return got


WAYS = Memo()


def tree(t, p, leaf, start=0):
    return sum(bit(p[i], b) for i, b in WAYS[(tuple(t), leaf, start)])


def sse(a, b):
    return sum((v - w) ** 2 for r, s in zip(a, b) for v, w in zip(r, s))


def sad(a, b):
    return sum([abs(v - w) for r, s in zip(a, b) for v, w in zip(r, s)])


def satd(a, b):
    """of each 4x4 block of the differences the 16 sums H d H, H of +-1, their magnitudes; the total halved, rounded down"""
    total = 0
    d = [[v - w for v, w in zip(r, s)] for r, s in zip(a, b)]
    for y in range(0, len(d), 4):
        rows = d[y:y + 4]
        for x in range(0, len(d[0]), 4):
            t = []
            for r in rows:
                p, q, u, v = r[x:x + 4]
                e, f, g, h = p + q, p - q, u + v, u - v
                t.append((e + g, f + h, e - g, f - h))
            for p, q, u, v in zip(*t):
                e, f, g, h = p + q, p - q, u + v, u - v
                total += abs(e + g) + abs(f + h) + abs(e - g) + abs(f - h)
    return total // 2


def component(p, v):
    """the bits of one part of a vector (17.1), twice so many quarters: read_mvcomponent by the 19 probabilities p"""
    a = abs(v) >> 1
    if a < 8:
        cost = bit(p[0], 0) + tree(ref.SMALLMV, p[2:9], a)
    else:
        cost = bit(p[0], 1) + sum(bit(p[9 + i], a >> i & 1) for i in (0, 1, 2, 4, 5, 6, 7, 8, 9)) + (bit(p[12], a >> 3 & 1) if a > 15 else 0)
    return cost + (bit(p[1], v < 0) if a else 0)


def component_bools(v):
    """which of the 19 it asks, and what they say"""
    a = abs(v) >> 1
    if a < 8:
        out = [(0, 0)] + [(2 + i, b) for i, b in WAYS[(tuple(ref.SMALLMV), a, 0)]]
    else:
        out = [(0, 1)] + [(9 + i, a >> i & 1) for i in range(10) if i != 3] + ([(12, a >> 3 & 1)] if a > 15 else [])
    return out + ([(1, int(v < 0))] if a else [])


class Choice:
    """luma or chroma as one way to code it has it: J, the squared error, the bits with its mode's, those of the mode alone, the error without
    a residue, the levels of its blocks and Y2's, its samples"""
    def __init__(self, j, d, rate, say, bare, lev, two, rec):
        self.j, self.d, self.rate, self.say, self.bare, self.lev, self.two, self.rec, self.mode, self.sub = j, d, rate, say, bare, lev, two, rec, None, None

    def has(self):
        return any(map(any, self.lev + [self.two]))

    def without(self):
        return Choice(None, self.bare, None, self.say, self.bare, [[0] * 16] * len(self.lev), [0] * 16, None)


class Search:
    """src/vp8_me.cyr's, told again: the vector of w x h samples at x, y of the source into the picture `old`"""
    def __init__(self, g, old, x, y, w, h, coded_by, window):
        self.g, self.old, self.x, self.y, self.w, self.h, self.by = g, old, x, y, w, h, coded_by
        self.src = [r[x:x + w] for r in g.src[0][y:y + h]]
        (a, b), (c, d) = window
        self.low = max(-LONG, a, coded_by[0] - FAR + 7 & ~7), max(-LONG, c, coded_by[1] - FAR + 7 & ~7)
        self.high = min(LONG, b, coded_by[0] + FAR & ~7), min(LONG, d, coded_by[1] + FAR & ~7)
        self.hands = [coded_by]

    def attempt(self, v, whole):
        if any(not a <= c <= b for a, c, b in zip(self.low, v, self.high)):
            return False
        rate = self.g.lamm * sum(self.g.vector_bits(v, self.by)) >> 8
        if rate >= self.j:
            return False
        got = self.g.predict(self.old, 0, self.x, self.y, self.w, self.h, v)
        j = ((sad if whole else satd)(self.src, got) << 8) + rate
        if j >= self.j:
            return False
        self.j, self.v = j, v
        return True

    def ring(self, step, whole):
        r, c = self.v
        return any([self.attempt((r + a * step, c + b * step), whole) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b])

    def run(self):
        self.j, self.v = MOST, None
        for v in self.hands:
            self.attempt(tuple(min(max(c + 4 & ~7, a), b) for a, c, b in zip(self.low, v, self.high)), True)
        for _ in range(HEX):
            r, c = self.v
            if not any([self.attempt((r + 8 * a, c + 8 * b), True) for b, a in ((-2, 0), (-1, -2), (1, -2), (2, 0), (1, 2), (-1, 2))]):
                break
        self.ring(8, True)
        self.j = MOST
        self.attempt(self.v, False)
        for step in (4, 2):
            for _ in range(TWICE):
                if not self.ring(step, False):
                    break
        return self.j, self.v


def smallest(cols, rows):
    """as many bytes as a frame with nothing in it may have: its headers, a bit for each macroblock with a single neighbour that stands still, and an eighth of one for the
    others (8.3: a zero vector at 135 or 234 in 256)"""
    return 21 + (cols + rows + 7) // 8 + cols * rows // 48


class Judge(pic.Pictures):
    def __init__(self, tables, decide, refs=3):
        super().__init__(tables)
        self.decide, self.many, self.weighed, self.level_from, self.dear = decide, refs, 0, None, 1
        self.said, self.hints, self.filtered_once, self.kinds, self.clamped, self.taken = (128, 32, 224, 128), {}, {}, [0] * 7, 0, 0
        self.empty = False                           # a frame with nothing in it (rate control)
        self.sent = self.both = self.bare_subs = 0   # whether new probabilities of luma's modes (1) and chroma's (2) were sent; frames with golden and altref; B_PRED without tokens

    # ---- what a block costs

    def block(self, kind, ctx, first, levels, note=None):
        """the bits of residual_block( ) (13.2, 13.3) by the frame's first probabilities; note( place in them, bool ) hears of each"""
        t, places = self.t, [levels[i] for i in self.t.zigzag]
        end = max([i + 1 for i in range(first, 16) if places[i]], default=first)
        cost, i, start = 0, first, 0
        while i < 16:
            at = ((kind * 8 + t.bands[i]) * 3 + ctx) * 11
            v = abs(places[i]) if i < end else None
            token = ref.EOB if v is None else v if v < 5 else 5 + max(k for k in range(6) if t.bases[k] <= v)
            for k, b in WAYS[(tuple(ref.COEF), token, start)]:
                cost += bit(self.coef[at + k], b)
                if note:
                    note(at + k, b)
            if v is None:
                break
            if token > 4:
                n = len(t.cats[token - 5])
                cost += sum(bit(p, (v - t.bases[token - 5]) >> (n - 1 - k) & 1) for k, p in enumerate(t.cats[token - 5]))
            cost += 256 * (v > 0)
            ctx, start = min(v, 2), 0 if v else 2
            i += 1
        return cost

    def j(self, d, r):
        return (d << 8) + (self.lam * r >> 8)

    # ---- a macroblock

    def of(self, k, x, y, n):
        """n x n samples of the source"""
        return [self.src[k][y + r][x:x + n] for r in range(n)]

    def levels(self, src, pred, kind, first):
        w = fwd.forward([[a - b for a, b in zip(r, s)] for r, s in zip(src, pred)])
        dc, ac = self.f[kind]
        out = [fwd.level(v, ac if i else dc, 8, ROUND) for i, v in enumerate(sum(w, []))]
        if first:
            out[0] = 0
        return out, w[0][0]

    def back(self, pred, coefs):
        r = ref.idct(coefs)
        return [[pic.clamp255(pred[y][x] + r[4 * y + x]) for x in range(4)] for y in range(4)]

    def planes_choice(self, kinds, preds, srcs, above, left, y2, mode):
        """a prediction of whole planes, with its residue or without: what of it a macroblock's cost is made of. above, left: 4 or 2 + 2"""
        n = len(preds[0]) // 4
        none, rate, out, dcs = 0, 0, [], []
        a, v = list(above), list(left)
        rec = [[list(r) for r in p] for p in preds]
        for c, (pred, src) in enumerate(zip(preds, srcs)):
            for i in range(n * n):
                x, y = i % n, i // n
                none += self.block(kinds, (above[c * n + x] if not y else 0) + (left[c * n + y] if not x else 0), y2, [0] * 16)
                cut = [[r[4 * x:4 * x + 4] for r in p[4 * y:4 * y + 4]] for p in (src, pred)]
                lev, dc = self.levels(*cut, kinds, y2)
                rate += self.block(kinds, a[c * n + x] + v[c * n + y], y2, lev)
                a[c * n + x] = v[c * n + y] = int(any(lev))
                out.append(lev)
                dcs.append(dc)
        first = [[0] * 16, 0][:1]
        if y2:
            z = fwd.mul(fwd.mul(fwd.A, [dcs[i:i + 4] for i in range(0, 16, 4)]), fwd.A)
            dc, ac = self.f[1]
            two = [fwd.level(w, ac if i else dc, 16, ROUND) for i, w in enumerate(sum(z, []))]
            ctx = self.a9[8] + self.l9[8]
            none += self.block(1, ctx, 0, [0] * 16)
            rate += self.block(1, ctx, 0, two)
            first = [two]
        d0 = sum(sse(p, s) for p, s in zip(preds, srcs))
        bare = Choice(self.j(d0, mode + none), d0, mode + none, mode, d0, [[0] * 16] * len(out), [0] * 16, preds)
        if not any(map(any, out + first)):
            return bare
        dc, ac = self.f[kinds]
        coefs = [[q * (ac if i else dc) for i, q in enumerate(lev)] for lev in out]
        if y2:
            dc, ac = self.f[1]
            for c, v in zip(coefs, ref.walsh([q * (ac if i else dc) for i, q in enumerate(first[0])])):
                c[0] = v
        for k, c in enumerate(coefs):
            plane, i = divmod(k, n * n)
            x, y = 4 * (i % n), 4 * (i // n)
            for r, row in enumerate(self.back([p[x:x + 4] for p in preds[plane][y:y + 4]], c)):
                rec[plane][y + r][x:x + 4] = row
        d1 = sum(sse(p, s) for p, s in zip(rec, srcs))
        full = Choice(self.j(d1, mode + rate), d1, mode + rate, mode, d0, out, first[0], rec)
        return full if full.j < bare.j else bare

    def edges(self, k, n, x, y):
        p, px, py = self.planes[k], n * x, n * y
        return (list(p[py - 1][px:px + n]) if y else [127] * n, [p[py + r][px - 1] for r in range(n)] if x else [129] * n,
                p[py - 1][px - 1] if x and y else 129 if y else 127)

    def subs_choice(self, m, x, y, mode, limit):
        """B_PRED: (J, modes, levels), or none that is less than the limit"""
        p, W = self.planes[0], 16 * self.s.cols
        keep = [bytes(p[16 * y + r][16 * x:16 * x + 16]) for r in range(16)]
        beyond = [127] * 4 if not y else [p[16 * y - 1][16 * x + 15]] * 4 if 16 * x + 16 == W else list(p[16 * y - 1][16 * x + 16:16 * x + 20])
        up, left = self.s.mbs[y - 1][x].sub if y else [0] * 16, self.s.mbs[y][x - 1].sub if x else [0] * 16
        a, v, sub, out, d, r, says = self.a9[:4], self.l9[:4], [], [], 0, mode, mode
        for i in range(16):
            px, py = 16 * x + 4 * (i & 3), 16 * y + 4 * (i >> 2)
            A = list(p[py - 1][px:px + 4]) if py else [127] * 4
            A += beyond if i & 3 == 3 else list(p[py - 1][px + 4:px + 8]) if py else [127] * 4
            L = [p[py + k][px - 1] for k in range(4)] if px else [129] * 4
            P = p[py - 1][px - 1] if px and py else 129 if py else 127
            src, ctx, best = self.of(0, px, py, 4), a[i & 3] + v[i >> 2], (MOST,)
            odds = self.t.kf_bmode[90 * (sub[i - 4] if i > 3 else up[i + 12]) + 9 * (sub[i - 1] if i & 3 else left[i + 3]):] if self.key else self.t.bmode
            for b in range(10):
                pred = pic.subblock(b, A, L, P)
                say, dc_ac = tree(ref.BMODE, odds, b) * self.dear, self.f[3]
                lev, _ = self.levels(src, pred, 3, 0)
                d0, r0 = sse(pred, src), say + self.block(3, ctx, 0, [0] * 16)
                one = (self.j(d0, r0), d0, r0, b, [0] * 16, pred)
                if any(lev):
                    rec = self.back(pred, [q * dc_ac[k > 0] for k, q in enumerate(lev)])
                    d1, r1 = sse(rec, src), say + self.block(3, ctx, 0, lev)
                    if self.j(d1, r1) < one[0]:
                        one = (self.j(d1, r1), d1, r1, b, lev, rec)
                if one[0] < best[0]:
                    best = one
            d, r = d + best[1], r + best[2]
            says += tree(ref.BMODE, odds, best[3]) * self.dear
            sub.append(best[3])
            out.append(best[4])
            a[i & 3] = v[i >> 2] = int(any(best[4]))
            self.put(0, px, py, best[5])
            if self.j(d, r) >= limit:
                break
        for k, row in enumerate(keep):
            p[16 * y + k][16 * x:16 * x + 16] = row
        if len(sub) < 16 or self.j(d, r) >= limit:
            return None
        c = Choice(self.j(d, r), d, r, says, d, out, [0] * 16, None)
        c.mode, c.sub = ref.B_PRED, sub
        return c

    def intra_choice(self, m, x, y):
        """the best luma and the best chroma from this very picture"""
        up, left, best, uv = bool(y), bool(x), None, None
        srcs = [self.of(k, 8 * x, 8 * y, 8) for k in (1, 2)]
        for mode in range(4 if self.decide & UV else 1):
            preds = [pic.whole(mode, 8, *self.edges(k, 8, x, y), up, left) for k in (1, 2)]
            c = self.planes_choice(2, preds, srcs, self.a9[4:8], self.l9[4:8], 0, tree(ref.UVMODE, self.t.kf_uvmode if self.key else self.uvp, mode) * self.dear)
            c.mode = mode
            if uv is None or c.j < uv.j:
                uv = c
        trees = (ref.KF_YMODE, self.t.kf_ymode) if self.key else (ref.YMODE, self.yp)
        src = self.of(0, 16 * x, 16 * y, 16)
        for mode in range(4 if self.decide & Y else 1):
            pred = pic.whole(mode, 16, *self.edges(0, 16, x, y), up, left)
            c = self.planes_choice(0, [pred], [src], self.a9[:4], self.l9[:4], 1, tree(*trees, mode) * self.dear)
            c.mode = mode
            if best is None or c.j < best.j:
                best = c
        if self.decide & SUB:
            best = self.subs_choice(m, x, y, tree(*trees, ref.B_PRED) * self.dear, best.j) or best
        return best, uv

    # ---- from another picture

    def predict(self, old, k, x, y, w, h, mv):
        """w x h samples at x, y of plane k by the vector mv: out of the whole plane filtered for its fraction, which is made once"""
        at = id(old), k, mv[0] & 7, mv[1] & 7
        if at not in self.filtered_once:
            H, W = len(old[k]), len(old[k][0])
            self.filtered_once[at] = pic.predicted(old[k], -PAD, -PAD, W + 2 * PAD, H + 2 * PAD, at[2:], self.taps[self.s.version != 0])
        rows = self.filtered_once[at]
        x, y = x + (mv[1] >> 3) + PAD, y + (mv[0] >> 3) + PAD
        if x < 0 or y < 0 or x + w > len(rows[0]) or y + h > len(rows):   # (a neighbour's vector may lead further out)
            return pic.predicted(old[k], x - PAD - (mv[1] >> 3), y - PAD - (mv[0] >> 3), w, h, mv, self.taps[self.s.version != 0])
        return [r[x:x + w] for r in rows[y:y + h]]

    def skip_bits(self, b):
        return bit(self.said[0], b) * self.dear

    def together(self, luma, uv, say):
        """J of both, `say` the bools of the rest but the one that says skipped"""
        if not luma.has() and not uv.has():
            return self.j(luma.d + uv.d, say + self.skip_bits(1) + luma.say + uv.say)
        return self.j(luma.d + uv.d, say + self.skip_bits(0) + luma.rate + uv.rate)

    def say(self, m, around, cnt, best):
        """what macroblock_header( ) says of the inter macroblock m, but whether it is skipped"""
        cost = bit(self.said[1], 1) + bit(self.said[2], m.ref > 1) + (bit(self.said[3], m.ref == 3) if m.ref > 1 else 0)
        cost += tree(ref.MVREF, [self.t.contexts[4 * cnt[i] + i] for i in range(4)], m.y)
        if m.y == ref.NEW:
            cost += sum(self.vector_bits(m.mv, best))
        if m.y == ref.SPLIT:
            cost += tree(ref.PARTITION, self.t.split, m.part)
            for k, l, a in self.pieces(m.part, m.mvs, around):
                cost += self.piece_bits(m.mvs[k], l, a, best)
        return cost

    def vector_bits(self, v, by):
        out = []
        for i in (0, 1):
            d = v[i] - by[i]
            if (i, d) not in self.parts_cost:   # (the frame's: `begins` forgets them)
                self.parts_cost[i, d] = component(self.mvp[19 * i:19 * i + 19], d)
            out.append(self.parts_cost[i, d])
        return out

    def pieces(self, part, mvs, around):
        """each piece's first block, and the vectors on its left and above it, while mvs is filled"""
        where, (above, left, _) = self.t.partitions[16 * part:16 * part + 16], around

        def of(o, i):
            return o.mvs[i] if o.y == ref.SPLIT else o.mv
        for j in range(max(where) + 1):
            k = where.index(j)
            yield k, mvs[k - 1] if k & 3 else of(left, k + 3), mvs[k - 4] if k > 3 else of(above, k + 12)

    def piece_odds(self, l, a):
        ctx = (4 if a == (0, 0) else 3) if l == a else 2 if a == (0, 0) else 1 if l == (0, 0) else 0
        return self.t.submv[3 * ctx:3 * ctx + 3]

    def piece_bits(self, v, l, a, best=None):
        odds = self.piece_odds(l, a)
        how = ref.LEFT4 if v == l else ref.ABOVE4 if v == a else ref.ZERO4 if v == (0, 0) else ref.NEW4
        return tree(ref.SUBMV, odds, how) + (sum(self.vector_bits(v, best)) if how == ref.NEW4 else 0)

    def weigh(self, m, x, y, around, cnt, best):
        """the inter macroblock m made whole: its cost, luma and chroma"""
        old, split = self.refs[m.ref], m.y == ref.SPLIT
        mvs = m.mvs if split else [m.mv] * 16
        if split:
            luma = [bytearray(16) for _ in range(16)]
            for i, v in enumerate(mvs):
                for r, row in enumerate(self.predict(old, 0, 16 * x + 4 * (i & 3), 16 * y + 4 * (i >> 2), 4, 4, v)):
                    luma[4 * (i >> 2) + r][4 * (i & 3):4 * (i & 3) + 4] = bytes(row)
        else:
            luma = self.predict(old, 0, 16 * x, 16 * y, 16, 16, m.mv)
        uv = [[bytearray(8) for _ in range(8)] for _ in range(2)]
        for i, first in enumerate((0, 2, 8, 10)):
            mv = tuple(ref.s16(pic.avg(sum(mvs[first + k][c] for k in (0, 1, 4, 5)))) & (~7 if self.s.version == 3 else ~0) for c in (0, 1))
            for k in (0, 1):
                for r, row in enumerate(self.predict(old, 1 + k, 8 * x + 4 * (i & 1), 8 * y + 4 * (i >> 1), 4, 4, mv)):
                    uv[k][4 * (i >> 1) + r][4 * (i & 1):4 * (i & 1) + 4] = bytes(row)
        a = self.planes_choice(3 if split else 0, [luma], [self.of(0, 16 * x, 16 * y, 16)], self.a9[:4], self.l9[:4], int(not split), 0)
        b = self.planes_choice(2, uv, [self.of(k, 8 * x, 8 * y, 8) for k in (1, 2)], self.a9[4:8], self.l9[4:8], 0, 0)
        say = self.say(m, around, cnt, best) * self.dear
        j = self.together(a, b, say)
        if a.has() or b.has():
            bare = self.j(a.bare + b.bare, say + self.skip_bits(1))
            if bare <= j:
                j, a, b = bare, a.without(), b.without()
        return j, a, b

    def inter_choice(self, x, y):
        """(J, the macroblock, luma, chroma) of the best from the pictures before"""
        s, out = self.s, ref.Mb()
        around = s.mbs[y - 1][x] if y else out, s.mbs[y][x - 1] if x else out, s.mbs[y - 1][x - 1] if x and y else out
        window = ((-(y + 1) * 128, (s.rows - y) * 128), (-(x + 1) * 128, (s.cols - x) * 128))
        kept, seen = (MOST,), []

        def beside(r):
            m = ref.Mb()
            m.ref = r
            mvs, cnt = s.near(m, *around)
            self.clamped += any(s.clamp(v, x, y) != v for v in mvs[1:3])
            return [s.clamp(v, x, y) for v in mvs[:3]], cnt

        def one(r, how, mv, mvs=None, part=None):
            m = ref.Mb()
            m.ref, m.y, m.mv, m.mvs, m.part = r, how, mv, mvs, part
            return m
        for r in range(1, self.many + 1):
            if any(self.refs[r] is o for o in seen):
                continue
            seen.append(self.refs[r])
            (best, near, next_), cnt = beside(r)
            tries = [(ref.ZERO, (0, 0))] + [(ref.NEAREST, near)] * (near != (0, 0)) + [(ref.NEAR, next_)] * (next_ not in ((0, 0), near))
            for how, v in tries:
                m = one(r, how, v)
                got = self.weigh(m, x, y, around, cnt, best)
                if got[0] < kept[0]:
                    kept = got[0], m, got[1], got[2]
            look = Search(self, self.refs[r], 16 * x, 16 * y, 16, 16, best, window)
            look.hands += [(0, 0), near, next_] + [self.hints[at] for at in ((x, y), (x + 1, y), (x, y + 1)) if at in self.hints]
            v = look.run()[1]
            if v not in ((0, 0), near, next_):
                m = one(r, ref.NEW, v)
                got = self.weigh(m, x, y, around, cnt, best)
                if got[0] < kept[0]:
                    kept = got[0], m, got[1], got[2]
        if self.decide & SPLIT and (kept[2].has() or kept[3].has()):
            r, whole = kept[1].ref, kept[1].mv
            (best, _, _), cnt = beside(r)
            better = False
            for part in range(4):
                if part == 3 and not better:
                    break
                where, mvs = self.t.partitions[16 * part:16 * part + 16], [None] * 16
                for k, l, a in self.pieces(part, mvs, around):
                    n = where.count(where[k])
                    w, h = {8: (16, 8) if part == 0 else (8, 16), 4: (8, 8), 1: (4, 4)}[n]
                    look = Search(self, self.refs[r], 16 * x + 4 * (k & 3), 16 * y + 4 * (k >> 2), w, h, best, window)
                    least = (MOST,)
                    for v in [l] + [a] * (a != l) + [(0, 0)] * (l != (0, 0) and a != (0, 0)):
                        j = (satd(look.src, self.predict(look.old, 0, look.x, look.y, w, h, v)) << 8) + (self.lamm * self.piece_bits(v, l, a) >> 8)
                        if j < least[0]:
                            least = j, v
                    look.hands += [whole, l, a]
                    j, v = look.run()
                    j += self.lamm * tree(ref.SUBMV, self.piece_odds(l, a), ref.NEW4) >> 8
                    if j < least[0]:
                        least = j, v
                    for i in range(16):
                        if where[i] == where[k]:
                            mvs[i] = least[1]
                m = one(r, ref.SPLIT, mvs[15], mvs, part)
                got = self.weigh(m, x, y, around, cnt, best)
                better = got[0] < kept[0]
                if better:
                    kept = got[0], m, got[1], got[2]
        return kept

    # ---- what the stream has

    def macroblock(self, m, x, y, see):
        if self.empty:
            if (m.ref, m.y, m.mv, bool(m.skip)) != (1, ref.ZERO, (0, 0), True):
                raise Wrong('macroblock %d, %d of a bare frame: reference %d, mode %d, vector %s, skip %d' % (x, y, m.ref, m.y, m.mv, m.skip))
            return super().macroblock(m, x, y, see)
        if not x:
            self.l9 = [0] * 9
        self.a9 = self.above[x]
        best = None
        if not self.key:
            j, best, luma, chroma = self.inter_choice(x, y)
        if best is None or luma.has() or chroma.has():
            a, b = self.intra_choice(m, x, y)
            if best is None or self.together(a, b, bit(self.said[1], 0) * self.dear) < j:
                best, luma, chroma = None, a, b
        had = (m.y, m.uv, m.sub if m.y == ref.B_PRED else None, 0) if not m.ref else (m.y, m.mv, m.mvs, m.ref)
        want = (luma.mode, chroma.mode, luma.sub, 0) if best is None else (best.y, best.mv, best.mvs, best.ref)
        if had != want:
            raise Wrong('macroblock %d, %d: %s, and the best is %s' % (x, y, had, want))
        y2 = m.y not in (ref.B_PRED, ref.SPLIT)
        kinds = [1] * y2 + [0 if y2 else 3] * 16 + [2] * 8
        had = [c for _, c in m.blocks] or [[0] * 16] * len(kinds)
        had = [[v // self.f[k][i > 0] for i, v in enumerate(c)] for k, c in zip(kinds, had)]
        want = [luma.two] * y2 + luma.lev + chroma.lev
        if had != want:
            i = [a != b for a, b in zip(had, want)].index(True)
            raise Wrong('macroblock %d, %d, block %d of kind %d: levels %s, and not %s' % (x, y, i, kinds[i], had[i], want[i]))
        if m.skip != (not any(map(any, want))):
            raise Wrong('macroblock %d, %d: skip %d' % (x, y, m.skip))
        if m.y in (ref.NEAREST, ref.NEAR):
            s, out = self.s, ref.Mb()
            v = s.near(m, s.mbs[y - 1][x] if y else out, s.mbs[y][x - 1] if x else out, s.mbs[y - 1][x - 1] if x and y else out)[0][1 + (m.y == ref.NEAR)]
            self.taken += v != m.mv
        self.skips += m.skip
        for k, one in enumerate((not m.ref and m.y != ref.B_PRED, m.y == ref.B_PRED, m.skip, m.ref and m.y != ref.SPLIT, m.y == ref.SPLIT, m.ref == 2, m.ref == 3)):
            self.kinds[k] += bool(one)
        self.whom[m.ref] += 1
        self.bare_subs += bool(not self.key and m.y == ref.B_PRED and m.skip)
        self.mvs_now[x, y] = m.mv
        if not self.key:
            self.modes(m, x, y, best)
        # which blocks have tokens; and how often each probability is asked
        for o in (self.a9, self.l9):
            if m.skip:
                o[:8] = [0] * 8
                o[8] = 0 if y2 else o[8]
        if not m.skip:
            def note(at, b):
                self.counts[at][b] += 1
            blocks = list(zip(kinds, want))
            if y2:
                self.block(1, self.a9[8] + self.l9[8], 0, blocks[0][1], note)
                self.a9[8] = self.l9[8] = int(any(blocks.pop(0)[1]))
            for i, (kind, lev) in enumerate(blocks):
                a, v = (i & 3, i >> 2) if i < 16 else (4 + (i - 16 >> 2) * 2 + (i & 1), 4 + (i - 16 >> 2) * 2 + (i >> 1 & 1))
                self.block(kind, self.a9[a] + self.l9[v], int(kind == 0), lev, note)
                self.a9[a] = self.l9[v] = int(any(lev))
        self.weighed += 1
        super().macroblock(m, x, y, see)

    def modes(self, m, x, y, best):
        """how often an inter frame's own probabilities of modes and vectors are asked"""
        if not m.ref:
            for i, b in WAYS[(tuple(ref.YMODE), m.y, 0)]:
                self.mode_counts[0][i][b] += 1
            for i, b in WAYS[(tuple(ref.UVMODE), m.uv, 0)]:
                self.mode_counts[1][i][b] += 1
            return
        s, out = self.s, ref.Mb()
        around = s.mbs[y - 1][x] if y else out, s.mbs[y][x - 1] if x else out, s.mbs[y - 1][x - 1] if x and y else out
        by = s.clamp(s.near(m, *around)[0][0], x, y)
        new = [m.mv] if m.y == ref.NEW else []
        if m.y == ref.SPLIT:
            new = [m.mvs[k] for k, l, a in self.pieces(best.part, m.mvs, around) if m.mvs[k] not in (l, a, (0, 0))]
        for v in new:
            for c in (0, 1):
                for i, b in component_bools(v[c] - by[c]):
                    self.mode_counts[2][19 * c + i][b] += 1

    # ---- a frame

    def begins(self, s, key, src):
        """before its macroblocks: the probabilities that stand before it says others"""
        self.key, self.src, self.skips, self.whom, self.mvs_now, self.filtered_once = key, src, 0, [0] * 4, {}, {}
        self.mvp = list(s.mvp) if not key else list(s.t.mv)
        self.parts_cost = {}
        self.mode_counts = [[[0, 0] for _ in range(n)] for n in (4, 3, 38)]
        self.coef, self.yp, self.uvp = (list(s.coef), list(s.ymode), list(s.uvmode)) if not key else (list(s.t.coef), list(s.t.ymode), list(s.t.uvmode))
        self.counts = [[0, 0] for _ in self.coef]

    def odds(self, n0, n1):
        return min(max((n0 * 256 + (n0 + n1 >> 1)) // (n0 + n1), 1), 255) if n0 + n1 else 128

    def frame(self, s, key, auto, price):
        """s has read the frame"""
        self.dear = price
        self.f = s.factors(0)
        self.lam = self.f[0][1] ** 2 * LAMBDA >> 4
        self.lamm = math.isqrt(self.lam * self.dear << 8)
        self.above = [[0] * 9 for _ in range(s.cols)]
        level = s.level
        s.level = 0   # (the filter's turn comes when it is known which level is best)
        self.make(s, key)
        s.level = level
        if s.p_skip != self.odds(s.rows * s.cols - self.skips, self.skips):
            raise Wrong('the probability of a macroblock not to be skipped is %d' % s.p_skip)
        for i, ((n0, n1), old, new, flag) in enumerate(zip(self.counts, self.coef, s.coef, s.t.coef_update)):
            x = self.odds(n0, n1) if n0 + n1 else old
            less = n0 * (COST[old] - COST[x]) + n1 * (COST[256 - old] - COST[256 - x])
            want = x if less > (2048 + COST[256 - flag] - COST[flag]) * self.dear else old
            if new != want:
                raise Wrong('probability %d of tokens is %d and was %d; %d is worth it' % (i, new, old, want))
        self.hints = self.mvs_now
        if not key:
            n = self.whom
            want = self.odds(n[0], sum(n[1:])), self.odds(n[1], n[2] + n[3]), self.odds(n[2], n[3])
            if (s.p_intra, s.p_last, s.p_gf) != want:
                raise Wrong('the probabilities of who a macroblock is from are %s, not %s' % ((s.p_intra, s.p_last, s.p_gf), want))
            self.said = (s.p_skip,) + want
            self.both += bool(n[2] and n[3])
            for name, old, new, counts in (('luma modes', self.yp, s.ymode, self.mode_counts[0]), ('chroma modes', self.uvp, s.uvmode, self.mode_counts[1])):
                best = [self.odds(*c) if sum(c) else o for c, o in zip(counts, old)]
                less = sum(n0 * (COST[o] - COST[x]) + n1 * (COST[256 - o] - COST[256 - x]) - 2048 for (n0, n1), o, x in zip(counts, old, best))
                self.sent |= (new != old) << (name == 'chroma modes')
                if new != (best if less > 0 else old):
                    raise Wrong('the probabilities of %s are %s and were %s: %s' % (name, new, old, best))
            for i, ((n0, n1), old, new, flag) in enumerate(zip(self.mode_counts[2], self.mvp, s.mvp, s.t.mv_update)):
                x = self.odds(n0, n1) & 254 or 1 if n0 + n1 else old
                less = n0 * (COST[old] - COST[x]) + n1 * (COST[256 - old] - COST[256 - x])
                if new != (x if less > 1792 + COST[256 - flag] - COST[flag] else old):
                    raise Wrong('probability %d of vectors is %d and was %d; %d is best' % (i, new, old, x))
        planes = self.planes
        if auto and self.decide & LOOP:
            got = self.search(s, key, s.q * 3 >> 3)
            if got != level:
                raise Wrong('the filter has the level %d, and %d is where the search ends' % (level, got))
        self.level_from = level
        self.filtered(s, key, planes, level)
        for k in (1, 2, 3):   # (of a key frame; a picture is what was made, filtered)
            if self.refs.get(k) is planes:
                self.refs[k] = self.planes

    def nothing(self, s):
        """s has read a frame with nothing in it: the last picture again. The next one goes by the probabilities and the filter of the one before"""
        self.empty, self.hints = True, {}
        self.make(s, False)
        self.empty = False

    def filtered(self, s, key, planes, level):
        was, s.level = s.level, level
        self.planes = [[bytearray(r) for r in p] for p in planes]
        for y in range(s.rows if level else 0):
            for x in range(s.cols):
                self.filter(s.mbs[y][x], x, y, key, lambda what: None)
        s.level = was
        return sse(self.planes[0], self.src[0])

    def search(self, s, key, at):
        planes, seen = self.planes, {}

        def of(level):
            if level not in seen:
                seen[level] = self.filtered(s, key, planes, level) if 0 <= level < 64 else MOST
            return seen[level]
        if self.level_from is not None and of(self.level_from) < of(at):
            at = self.level_from
        for step in (8, 4, 2, 1):
            best = at
            for one in (at - step, at + step):
                if of(one) < of(best):
                    best = one
            at = best
        self.planes = planes
        return at


def padded(yuv, w, h, n):
    """picture n of the file, in whole macroblocks"""
    size, out = w * h + 2 * ((w + 1) // 2) * ((h + 1) // 2), []
    at = n * size
    for k in range(3):
        pw, ph, m = (w, h, 16) if not k else ((w + 1) // 2, (h + 1) // 2, 8)
        W, H = (w + 15) // 16 * m, (h + 15) // 16 * m
        rows = [yuv[at + r * pw:at + (r + 1) * pw] for r in range(ph)]
        rows = [r + r[-1:] * (W - pw) for r in rows]
        out.append(rows + rows[-1:] * (H - ph))
        at += pw * ph
    return out


DEFAULTS = dict(q=30, qstep=0, decide=ALL, level=-1, sharp=0, parts=1, version=0, keyint=0, force=0, refs=3, made=-1, first=0)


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


def headers(stream, w, h, sets, tables=None):
    """how many frames there are, the header of each being what the settings ask for; or Wrong"""
    k, s, since, n = dict(DEFAULTS, **sets), ref.Stream(tables or ref.Tables()), 0, 0
    by, keys = over(k, sum(1 for _ in ref.ivf_frames(stream))), forced(k)
    for n, f in enumerate(ref.ivf_frames(stream), 1):
        k = by[n - 1]
        tag = int.from_bytes(f[:3], 'little')
        key, at = not tag & 1, 3 if tag & 1 else 10
        s.version = tag >> 1 & 7
        s.header(ref.Reader(f[at:at + (tag >> 5)], 0), key)
        due = n == 1 or not k['decide'] & P or n - 1 in keys or k['keyint'] and since >= k['keyint'] or n - 1 in k.get('scenes', ())
        since = 0 if key else since
        golden = not key and k['refs'] > 1 and since % GOLDEN == 0
        since += 1
        q = k['qs'][n - 1] if 'qs' in k else (k['q'] + (n - 1) * k['qstep']) % 128   # (qs: each frame's, of a stream with a target)
        bare = n - 1 in k.get('bares', ())
        want = dict(key=bool(due), shown=1, version=k['version'], q=q, sharp=k['sharp'], simple=k['version'] & 1, parts=1 if bare else k['parts'], keep=1, new_last=1, seg=0, adjust=0,
                    new_gf=int(key or golden), new_arf=int(key), copy_gf=0, copy_arf=2 * (golden and k['refs'] > 2), q_delta=[0] * 5, can_skip=1, bias=[0] * 4)
        have = dict({x: getattr(s, x) for x in want if hasattr(s, x) and x != 'key'}, key=key, shown=tag >> 4 & 1)
        if key:
            want['size'], have['size'] = (w, h), tuple(int.from_bytes(f[i:i + 2], 'little') for i in (6, 8))   # (and not to be scaled)
            want['color'], have['color'], want['clamping'], have['clamping'] = 0, s.color, 0, s.clamping   # (9.2: YUV, whose samples a decoder has to clamp)
        if bare or k['level'] >= 0 or not k['decide'] & LOOP:
            want['level'], have['level'] = 0 if bare else k['level'] if k['level'] >= 0 else q * 3 >> 3, s.level
        if bare:
            want['small'], have['small'] = True, len(f) <= smallest((w + 15) // 16, (h + 15) // 16)
        if k['first']:
            want['fits'], have['fits'] = True, tag >> 5 <= k['first']
        bad = ['%s is %s and not %s' % (x, have[x], want[x]) for x in want if have[x] != want[x]]
        if bad:
            raise Wrong('frame %d, its header: %s' % (n - 1, '; '.join(bad)))
        if s.saved:
            s.coef, s.mvp, s.ymode, s.uvmode = s.saved
    return n


def judge(stream, yuv, sets, recon=None, tables=None, told=None, prices=None):
    """how many macroblocks were weighed, each as the stream has it; or Wrong. sets: the driver's settings; recon: what the encoder says the pictures
    are; prices: of each frame that was coded again"""
    k, s = dict(DEFAULTS, **sets), ref.Stream(tables or ref.Tables())
    g, n, by = Judge(s.t, k['decide'], k['refs']), 0, over(k, sum(1 for _ in ref.ivf_frames(stream)))
    for f in ref.ivf_frames(stream):
        k = by[n]
        g.many = k['refs']
        tag = int.from_bytes(f[:3], 'little')
        key = not tag & 1
        w, h = (int.from_bytes(f[i:i + 2], 'little') & 0x3fff for i in (6, 8)) if key else (s.w, s.h)
        if not n:
            headers(stream, w, h, sets, s.t)
        g.begins(s, key, padded(yuv, w, h, n))
        one = ref.ivf([f], w, h)
        for _ in ref.read(one, s):
            pass
        try:
            own = sum(not m.ref for row in s.mbs for m in row)
            if not key and ('qs' not in k or n in k.get('once', ())) and k['decide'] & SCENE and (16 * own >= 15 * s.cols * s.rows) != (n in k.get('tried', ())):
                raise Wrong('%d macroblocks of %d are intra, and it was %stried as a key frame' % (own, s.cols * s.rows, '' if n in k.get('tried', ()) else 'not '))
            if n in k.get('bares', ()):
                g.nothing(s)
            else:
                g.frame(s, key, k['level'] < 0, (prices or {}).get(n, 1))
            if recon is not None:
                size = w * h + 2 * ((w + 1) // 2) * ((h + 1) // 2)
                if shown(g.planes, w, h) != recon[n * size:(n + 1) * size]:
                    raise Wrong('the port has another picture')
        except Wrong as x:
            raise Wrong('frame %d: %s' % (n, x))
        n += 1
    if recon is not None and len(recon) != n * size:
        raise Wrong('%d frames, and %d bytes of pictures' % (n, len(recon)))
    if told is not None:
        told += g.kinds + [g.clamped, g.taken, g.sent, g.both, g.bare_subs]
    return g.weighed


def tried(said, sets, stream, recon, yuv, w, h):
    """the driver's lines SCENE: ( the frames that became key frames, those that were tried ), each held to what it says: the one that costs less, unless it fitted
    nowhere (bares), which at a fixed index costs what it is said to, by its bytes and, where the picture is whole macroblocks, its squared error; or Wrong"""
    lines, k = [tuple(map(int, x.split()[1:])) for x in said.splitlines() if x.startswith('SCENE ')], dict(DEFAULTS, **sets)
    if lines and not (k['decide'] & SCENE and k['decide'] & P):
        raise Wrong('a scene that nobody asked for')
    frames, size = list(ref.ivf_frames(stream)), w * h + 2 * ((w + 1) // 2) * ((h + 1) // 2)
    for n, is_key, inter, key, q, bits in lines:
        if is_key and key >= inter:
            raise Wrong('frame %d is a key frame for a scene, which costs %d and not %d' % (n, key, inter))
        if is_key != (key < inter) and not ('qs' in k and n in k.get('bares', ())):
            raise Wrong('frame %d is no key frame for a scene, which costs %d and not %d' % (n, key, inter))
        if 'qs' not in k:
            if is_key and bits != 8 * len(frames[n]):
                raise Wrong('frame %d, a key frame for a scene, has %d bits and not %d' % (n, 8 * len(frames[n]), bits))
            if not w % 16 and not h % 16:
                far = sum((a - b) ** 2 for a, b in zip(recon[n * size:(n + 1) * size], yuv[n * size:(n + 1) * size]))
                f = ref.Tables().ac_q[q]
                cost = (far << 8) + ((f * f * LAMBDA >> 4) * (len(frames[n]) * 2048) >> 8)
                if cost != (key if is_key else inter):
                    raise Wrong('frame %d costs %d, and is said to cost %d' % (n, cost, key if is_key else inter))
    return [x[0] for x in lines if x[1]], [x[0] for x in lines]


def priced(said):
    """the driver's lines PRICE: of each frame that was coded again, what it was weighed by"""
    return {int(n): int(a) for n, a in re.findall(r'^PRICE (\d+) (\d+)$', said, re.M)}


def shown(planes, w, h):
    return b''.join(bytes(r[:v]) for p, v, u in zip(planes, (w, (w + 1) // 2, (w + 1) // 2), (h, (h + 1) // 2, (h + 1) // 2)) for r in p[:u])


# ---------------------------------------------------------------- the clips of tests/vp8_enc.tcyr

def mix(x, y, s):
    v = (x * 73856093 ^ y * 19349663 ^ s * 83492791) & 0xffffffff
    return (v * 2654435761 & 0xffffffff) >> 16 & 255


def sample(seed, p, kind, k, x, y, w):
    """sample x, y of plane p of picture k"""
    s, a, b = seed + 1000 * p, 1 + seed % 7, 1 + seed % 5
    if kind == 0:     # ramps with an edge, a little noise
        return min(40 + x * a + y * b + mix(x, y, s + 7 * k) % 5 + 90 * (x + (y >> 1) > seed % w), 255)
    if kind == 1:     # noise
        return mix(x, y, s + 7 * k)
    if kind == 2:     # nearly flat
        return min(60 + (x * a + y * b >> 2) + k, 255)
    if kind == 3:     # zeros, and a sample here and there
        return mix(x, y, s + 7 * k) if mix(y, x, s) & 3 == 0 else 0
    if kind == 7:     # two pictures that come and go: what golden and altref are for
        return min(mix(x >> 1, y >> 1, s + 50 * (k in (10, 11, 14, 15, 16, 17))) + (mix(x, y, s + 7 * k) & 1), 255)
    if kind == 10:    # ...and the right half of them another one than the left at the end: golden is for this half, altref for that
        scene = (k in (10, 11, 14, 15, 16, 17)) if 2 * x < (w + 1 >> (p > 0)) else {16: 1, 17: 2, 18: 1}.get(k, 0)
        return min(mix(x >> 1, y >> 1, s + 50 * scene) + (mix(x, y, s + 7 * k) & 1), 255)
    if kind == 11:    # slanting stripes, faint, that grow brighter
        return 128 if p else 90 + 3 * abs((x + y & 3) - 2) + 21 * k
    # a texture that moves by quarters of a sample: between the values of a lattice of 8 samples; 5: every other piece of 8 samples a side (4 of
    # chroma) the other way, with a little noise; 6: by whole samples, many of them
    dx, dy = seed % 23 - 11, seed % 17 - 8
    if kind == 5 and (x >> (3 - (p > 0))) + (y >> (3 - (p > 0))) & 1:
        dx, dy = -dy, dx + 3
    if kind == 6:
        dx, dy = 4 * dx + 40, 4 * dy - 36
    u, v = 4 * x + k * (dx >> (p > 0)) + 4096, 4 * y + k * (dy >> (p > 0)) + 4096
    i, j, f, g = u >> 5, v >> 5, u & 31, v & 31
    top = mix(i, j, s) * (32 - f) + mix(i + 1, j, s) * f
    low = mix(i, j + 1, s) * (32 - f) + mix(i + 1, j + 1, s) * f
    return min((top * (32 - g) + low * g + 512 >> 10) + (mix(x, y, s + 7 * k) & 3 if kind == 5 else 0), 255)


def broad(seed, p, x, y):
    """a texture with slopes of 32 samples, which a search can follow, and a little noise, which only the right vector has"""
    s, i, j, f, g = seed + 1000 * p, x >> 5, y >> 5, x & 31, y & 31
    top = mix(i, j, s) * (32 - f) + mix(i + 1, j, s) * f
    low = mix(i, j + 1, s) * (32 - f) + mix(i + 1, j + 1, s) * f
    return min((top * (32 - g) + low * g + 512 >> 10) + (mix(x, y, s) & 15), 255)


def jumps(seed, w, h, frames):
    """kind 8: each macroblock is a piece of the picture before, from up to 32 samples away; what one had, the one on its left (seed % 3 is 1) or
    above it (2) has in the next picture, or itself (0): where a search begins at the last picture's vectors it finds them"""
    a, b, sizes = seed % 3 == 1, seed % 3 == 2, ((w, h), ((w + 1) // 2, (h + 1) // 2), ((w + 1) // 2, (h + 1) // 2))
    now = [[[broad(seed, p, x, y) for x in range(pw)] for y in range(ph)] for p, (pw, ph) in enumerate(sizes)]
    out = []
    for k in range(frames):
        if k:
            was, now = now, []
            for p, (pw, ph) in enumerate(sizes):
                s, rows = 4 - (p > 0), []
                for y in range(ph):
                    row = []
                    for x in range(pw):
                        i, j = (x >> s) + k * a, (y >> s) + k * b
                        dx, dy = (mix(i, j, seed) & 63) - 32 >> (p > 0), (mix(i, j, seed + 1) & 63) - 32 >> (p > 0)
                        row.append(was[p][min(max(y + dy, 0), ph - 1)][min(max(x + dx, 0), pw - 1)])
                    rows.append(row)
                now.append(rows)
        out.append(b''.join(bytes(r) for p in now for r in p))
    return b''.join(out)


def shifts(seed, w, h, frames):
    """kind 9: every other picture is new, and the one behind it the same moved by 16 to 31 samples each way, all of it at once: past an edge, where
    its last samples repeat, the neighbours' vector leads further out than a macroblock's may"""
    out = []
    for k in range(frames):
        dx, dy = ((16 + (mix(k, i, seed) & 15)) * (1 - (mix(k, i, seed) >> 3 & 2)) * (k & 1) for i in (1, 2))
        for p, (pw, ph) in enumerate(((w, h), ((w + 1) // 2, (h + 1) // 2), ((w + 1) // 2, (h + 1) // 2))):
            out.append(bytes(broad(seed + (k & ~1), p, min(max(x + (dx >> (p > 0)), 0), pw - 1), min(max(y + (dy >> (p > 0)), 0), ph - 1)) for y in range(ph) for x in range(pw)))
    return b''.join(out)


def clip(seed, w, h, kind, frames):
    if kind == 8:
        return jumps(seed, w, h, frames)
    if kind == 9:
        return shifts(seed, w, h, frames)
    return bytes(sample(seed, p, kind, k, x, y, w) for k in range(frames) for p in range(3)
                 for y in range((h + 1) // 2 if p else h) for x in range((w + 1) // 2 if p else w))


NAMES = 'q qstep decide level sharp parts version keyint force refs made first'.split()
CLIPS = [   # seed, w, h, kind, frames, then NAMES. Key frames alone (decide 15 and less)
    (1, 48, 48, 0, 2, 30, 0, 15, -1, 0, 1, 0, 0, 0, 1, -1, 0), (2, 48, 48, 1, 1, 60, 0, 15, -1, 0, 1, 0, 0, 0, 1, -1, 0), (3, 64, 32, 2, 2, 20, 0, 15, -1, 0, 2, 0, 0, 0, 1, -1, 0),
    (4, 33, 47, 3, 2, 45, 0, 15, -1, 3, 1, 0, 0, 0, 1, -1, 0), (5, 48, 48, 4, 2, 10, 90, 15, -1, 0, 8, 0, 0, 0, 1, -1, 0), (6, 1, 1, 1, 3, 0, 60, 15, -1, 0, 4, 0, 0, 0, 1, -1, 0),
    (7, 17, 80, 0, 1, 0, 0, 15, -1, 0, 1, 0, 0, 0, 1, -1, 0), (8, 80, 17, 4, 1, 127, 0, 15, -1, 7, 1, 0, 0, 0, 1, -1, 0), (9, 48, 48, 0, 1, 40, 0, 0, -1, 0, 1, 0, 0, 0, 1, -1, 0),
    (10, 48, 48, 0, 1, 40, 0, 1, -1, 0, 1, 0, 0, 0, 1, -1, 0), (11, 48, 48, 4, 1, 40, 0, 2, -1, 0, 1, 0, 0, 0, 1, -1, 0), (12, 48, 48, 0, 1, 40, 0, 4, 30, 5, 1, 0, 0, 0, 1, -1, 0),
    (13, 48, 48, 4, 1, 80, 0, 8, -1, 0, 1, 0, 0, 0, 1, -1, 0), (14, 48, 32, 0, 2, 50, 0, 15, -1, 0, 1, 1, 0, 0, 1, -1, 0), (15, 48, 32, 4, 2, 50, 0, 15, -1, 0, 1, 2, 0, 0, 1, -1, 0),
    (16, 48, 32, 0, 2, 50, 0, 15, 63, 0, 1, 3, 0, 0, 1, -1, 0), (17, 32, 32, 1, 1, 0, 0, 15, 0, 0, 1, 0, 0, 0, 1, -1, 0), (18, 64, 64, 4, 1, 25, 0, 15, -1, 1, 4, 0, 0, 0, 1, -1, 0),
    (73, 48, 48, 0, 2, 127, 0, 15, -1, 0, 1, 0, 0, 0, 1, -1, 0),   # (its second picture is best with the highest level of the filter there is)
    # and pictures predicted from others: textures that move, some of them in pieces (5), up to two golden pictures
    (19, 64, 64, 5, 4, 30, 0, 63, -1, 0, 1, 0, 0, 0, 1, -1, 0), (20, 64, 48, 5, 4, 12, 0, 63, -1, 0, 2, 0, 0, 0, 3, -1, 0), (21, 48, 64, 4, 4, 50, 0, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0),
    (22, 48, 48, 5, 18, 70, 0, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0), (23, 48, 48, 5, 11, 45, 0, 63, -1, 2, 1, 0, 0, 0, 2, -1, 0), (24, 64, 64, 5, 3, 20, 0, 31, -1, 0, 1, 0, 0, 0, 1, -1, 0),
    (25, 48, 48, 5, 4, 35, 0, 63, -1, 0, 1, 1, 0, 0, 3, -1, 0), (26, 48, 48, 5, 4, 35, 0, 63, -1, 0, 1, 2, 0, 0, 3, -1, 0), (27, 48, 48, 5, 4, 35, 0, 63, -1, 0, 1, 3, 0, 0, 3, -1, 0),
    (28, 35, 21, 5, 6, 5, 31, 63, -1, 0, 1, 0, 3, 0, 3, -1, 0), (29, 21, 35, 0, 5, 60, 0, 63, -1, 0, 1, 0, 0, 2, 3, -1, 0), (30, 48, 48, 1, 3, 100, 0, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0),
    (31, 48, 32, 3, 4, 40, 0, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0), (32, 96, 32, 6, 4, 25, 0, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0), (33, 32, 96, 6, 4, 25, 0, 48, 20, 0, 1, 0, 0, 0, 3, -1, 0),
    (34, 1, 16, 5, 4, 0, 40, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0), (35, 48, 48, 2, 4, 90, 0, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0), (36, 32, 32, 7, 20, 40, 0, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0),
    (37, 32, 32, 7, 20, 40, 0, 63, -1, 0, 1, 0, 0, 0, 2, -1, 0), (39, 80, 64, 8, 5, 30, 0, 31, -1, 0, 1, 0, 0, 0, 1, -1, 0), (40, 80, 64, 8, 5, 30, 0, 31, -1, 0, 1, 0, 0, 0, 1, -1, 0),
    (41, 64, 80, 8, 5, 30, 0, 31, -1, 0, 1, 0, 0, 0, 1, -1, 0), (43, 64, 64, 8, 4, 50, 0, 63, -1, 0, 1, 0, 0, 0, 1, -1, 0),
    # two rows, or two columns: a neighbour's vector that leads further out than this macroblock's may, and is clamped (16.3); and chosen (9)
    (44, 64, 32, 8, 6, 30, 0, 63, -1, 0, 1, 0, 0, 0, 1, -1, 0), (45, 32, 64, 8, 6, 30, 0, 63, -1, 0, 1, 0, 0, 0, 1, -1, 0), (47, 80, 32, 8, 6, 60, 0, 31, -1, 0, 1, 0, 0, 0, 1, -1, 0),
    # modes that pay for their probabilities, B_PRED without a token, no filter, one reference where golden would be new, golden beside altref
    (53, 96, 80, 9, 4, 70, 0, 21, -1, 0, 1, 0, 0, 0, 1, -1, 0), (54, 64, 64, 9, 5, 90, 0, 22, -1, 0, 1, 0, 0, 0, 1, -1, 0), (55, 48, 48, 4, 3, 80, 0, 63, 0, 0, 1, 0, 0, 0, 1, -1, 0),
    (56, 32, 32, 4, 10, 60, 0, 63, -1, 0, 1, 0, 0, 0, 1, -1, 0), (57, 32, 32, 10, 20, 40, 0, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0),
    # another index than the encoder was made with, and one that jumps: the filter's level is this one's. A first partition that is too long: its bits
    # weigh more, up to the last weight but two. A key frame on the way: golden counts from it. A level and a sharpness that are asked for, key frames every seven
    (58, 48, 48, 4, 4, 4, 0, 63, -1, 0, 1, 0, 0, 0, 1, 127, 0), (59, 48, 48, 5, 4, 120, 12, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0), (60, 96, 96, 4, 1, 20, 0, 15, -1, 0, 1, 0, 0, 0, 1, -1, 25),
    (61, 80, 64, 8, 4, 30, 0, 63, -1, 0, 1, 0, 0, 0, 1, -1, 30), (62, 64, 64, 5, 2, 20, 0, 63, -1, 0, 2, 0, 0, 0, 1, -1, 16), (63, 32, 32, 7, 13, 50, 0, 63, -1, 0, 1, 0, 0, 3, 3, -1, 0),
    (75, 96, 64, 5, 3, 20, 0, 63, -1, 0, 1, 0, 0, 0, 1, -1, 60),
    # how often golden was chosen before altref; what sixteen modes cost where nothing else is said
    (127, 32, 32, 2, 14, 10, 0, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0), (415, 48, 32, 9, 3, 70, 30, 22, -1, 0, 1, 0, 0, 0, 1, -1, 0),
    (64, 48, 32, 5, 3, 60, 0, 63, 30, 5, 1, 0, 0, 0, 3, -1, 0), (65, 32, 16, 5, 9, 50, 0, 63, -1, 0, 1, 0, 7, 0, 1, -1, 0),
    (51, 80, 48, 9, 8, 50, 0, 31, -1, 0, 1, 0, 0, 0, 1, -1, 0), (52, 48, 80, 9, 8, 50, 0, 31, -1, 0, 1, 0, 0, 0, 1, -1, 0),
    # what is not looked at any more must not have been the best (0.11.10): an inter macroblock that is best as a skipped one though its tokens alone are
    # too dear, a B_PRED one without a token, a column of samples that ends below the picture
    (316, 16, 64, 2, 6, 90, 0, 63, -1, 0, 1, 0, 0, 0, 1, -1, 0), (816, 48, 64, 9, 2, 50, 0, 54, -1, 0, 1, 0, 0, 0, 2, -1, 0), (601, 32, 32, 5, 2, 8, 0, 63, -1, 0, 1, 0, 0, 0, 3, -1, 0),
    # ...nor what is left before its residue is made: one that is best without its tokens, which alone are too dear
    (980, 36, 3, 8, 6, 0, 0, 63, -1, 0, 1, 0, 0, 0, 1, -1, 0),
    # ...nor B_PRED given up where it would win the luma, and lose the macroblock that one mode for all of it would have won
    (81, 32, 48, 11, 2, 8, 13, 63, -1, 0, 1, 0, 0, 0, 1, -1, 0),
]


def searches(T):
    """the lines of tests/vp8_enc.tcyr's search known answers: a block of one drawn picture looked for in another, begun at drawn vectors, inside
    windows that end near them, at every size and version"""
    out, n = [], 0
    for i in range(80):
        r = [mix(i, k, 77) for k in range(24)]
        kind = (4, 5, 1, 8)[i & 3]
        cols, rows = 4, 3
        g = Judge.__new__(Judge)
        g.taps, g.filtered_once, g.parts_cost = [[f[6 * k:6 * k + 6] for k in range(8)] for f in (T.sixtap, T.bilinear)], {}, {}
        g.s = type('S', (), dict(version=(0, 0, 1, 3)[r[0] & 3]))
        g.src = [[[sample(100 + i, 0, kind, 0, x, y, 64) for x in range(64)] for y in range(48)]]
        old = [[bytes(sample(100 + i, 0, kind, 1 + (r[1] & 3), x, y, 64) for x in range(64)) for y in range(48)]]
        if kind == 8:   # slopes that lead a long way: this picture is the other one from up to 48 samples away
            dx, dy = (r[13] % 97) - 48, (r[14] % 49) - 24
            g.src = [[[broad(100 + i, 0, x + dx + 64, y + dy + 64) for x in range(64)] for y in range(48)]]
            old = [[bytes(broad(100 + i, 0, x + 64, y + 64) for x in range(64)) for y in range(48)]]
        g.mvp = [v if i % 5 else mix(k, i, 5) | 1 for k, v in enumerate(T.mv)]
        g.lamm = (r[2] * r[3] >> 2) + 1
        mx, my, size = r[4] % cols, r[5] % rows, (16, 16, 8, 4)[r[6] & 3]
        w, h = (size, size) if i % 7 else ((16, 8) if i & 1 else (8, 16))
        x, y = 16 * mx + (r[7] % (17 - w) & ~3), 16 * my + (r[8] % (17 - h) & ~3)
        # what it is coded by is where the window lets a vector be; or so far away, in a larger picture, that none near no motion can be said
        by = tuple(min(max(2 * (r[9 + k] - 128), -(at + 1) * 128), (n - at) * 128) for k, at, n in ((0, my, rows), (1, mx, cols)))
        if i % 9 == 0:
            by, cols, rows = (2000 + 2 * r[9], 2000 + 2 * r[10]), 40, 40
        hands = [(2 * (r[11 + 2 * k] - 128), 2 * (r[12 + 2 * k] - 128)) for k in range(r[23] % 7)]
        look = Search(g, old, x, y, w, h, by, ((-(my + 1) * 128, (rows - my) * 128), (-(mx + 1) * 128, (cols - mx) * 128)))
        look.hands += hands
        j, v = look.run()
        n += 1
        out.append('    ve_search(%d, %d, %d, %d, %d, %d, %d, %d, %d, %d);' % (i, x, y, w, h, len(hands), g.s.version, j, v[0], v[1]))
    return [line.replace(', -', ', 0 - ') for line in out], n


def fold(x, data):
    for v in data:
        x = (x * 1000003 ^ v) & pic.MASK
    return x


def pinned(c):
    """the line of a clip: what the driver makes of it, once it has passed the judge; or why it has not"""
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build')) as d:
        os.makedirs(d + '/build')
        yuv = clip(*c[:5])
        with open(d + '/build/vp8-enc.yuv', 'wb') as f:
            f.write(yuv)
        with open(d + '/build/vp8-enc.cfg', 'w') as f:
            f.write(' '.join('%s=%d' % x for x in [('w', c[1]), ('h', c[2]), ('frames', c[4])] + list(zip(NAMES, c[5:]))))
        r = subprocess.run([os.path.join(ROOT, 'build', 'drishti-vp8-enc')], cwd=d, capture_output=True, text=True)
        if r.returncode:
            return None, '%s: the driver says %s' % (c, r.stdout)
        with open(d + '/build/vp8-enc.ivf', 'rb') as f, open(d + '/build/vp8-enc-recon.yuv', 'rb') as g:
            stream, recon = f.read(), g.read()
    try:
        told = []
        prices = priced(r.stdout)
        judge(stream, yuv, dict(zip(NAMES, c[5:])), recon, told=told, prices=prices)
        if c[16] and not prices:
            return None, '%s: it was not coded again' % (c,)
        if c[0] in (44, 45, 47) and not told[7]:
            return None, '%s: no vector was clamped in it' % (c,)
        if c[0] == 53 and told[9] != 3 or c[0] == 57 and not told[10] or c[0] == 54 and not told[11]:
            return None, '%s: it has not what it is there for: %s' % (c, told)
        if c[0] in (51, 52) and not told[8]:
            return None, '%s: no clamped vector was chosen in it' % (c,)
    except Wrong as x:
        return None, '%s: %s' % (c, x)
    data = b''.join(ref.ivf_frames(stream))
    line = '    ve_clip(%s, %d, %d,\n      %d, %d);' % (', '.join(str(v) if v >= 0 else '0 - %d' % -v for v in c), len(data), ref_s64(fold(7, data)), ref_s64(fold(7, recon)), sum(
        n * 1000 ** k for k, n in enumerate(told[:6])))
    return line, None


def suite():
    out = ['# tests/vp8/encoded.cyr — made by scripts/refs/vp8_enc_ref.py suite, which says what the clips are and has judged',
           '# every choice in the streams. Not to be edited. ve_clip( seed, width, height, kind, frames,',
           '# %s, the bytes of its frames,' % ', '.join(NAMES),
           '# x over them, x over its pictures, the macroblocks of each kind: 1000 times as much for each )', 'fn ve_clips(): i64 {']
    with ProcessPoolExecutor(min(len(CLIPS), max((os.cpu_count() or 2) - 4, 1))) as ex:
        got = list(ex.map(pinned, CLIPS))
    if any(why for _, why in got):
        raise SystemExit('\n'.join(why for _, why in got if why))
    lines, n = searches(ref.Tables())
    return '\n'.join(out + [line for line, _ in got] + ['    return %d;' % len(CLIPS), '}', '# ve_search( its number, the block, the vectors it begins at, the version, its cost, the vector )',
                     'fn ve_searches(): i64 {'] + lines + ['    return %d;' % n, '}', ''])


def ref_s64(v):
    return v - (1 << 64) if v >> 63 else v


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['suite']:
        got = suite()   # (before the file is opened: what does not pass leaves the old one)
        with open(os.path.join(ROOT, 'tests', 'vp8', 'encoded.cyr'), 'w') as f:
            f.write(got)
        raise SystemExit(0)
    if len(a) < 3 or a[0] != 'judge':
        raise SystemExit(__doc__)
    with open(a[1], 'rb') as f, open(a[2], 'rb') as g:
        k = dict(x.split('=') for x in a[3:])
        try:
            print('%d macroblocks are as they should be' % judge(f.read(), g.read(), {x: int(v) for x, v in k.items()}))
        except Wrong as x:
            raise SystemExit('wrong: %s' % x)
