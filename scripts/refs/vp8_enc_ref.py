#!/usr/bin/env -S python3 -P
"""scripts/refs/vp8_enc_ref.py: whether drishti's VP8 encoder chose as it says it does (0.11.5): the rules stated at the head of
src/vp8_enc.cyr, worked out again over the port of RFC 6386 (vp8_ref.py reads, vp8_pic_ref.py makes the pictures) and the transforms derived in
vp8_fwd_ref.py. No decoder can judge this: a stream with the worse of two modes decodes as well.

  vp8_enc_ref.py judge STREAM.ivf SOURCE.yuv [name=number ...]    q is the stream's; decide=15 level=-1 as the driver has them (programs/vp8-enc.cyr)
  vp8_enc_ref.py suite        tests/vp8/encoded.cyr: of clips made by a rule that tests/vp8_enc.tcyr has too, what build/drishti-vp8-enc makes,
                              once each stream has passed the judge and the port's pictures are the encoder's own

At every macroblock each choice that `decide` allows is made over the picture as it stands there, its levels, its samples, its bits by the
probabilities the frame began with, and the least J = D * 256 + lambda * R / 256 has to be what the stream has, the first of those that are
as good: its modes and every level. Then the frame: each probability that is sent pays for itself and none is left out that would, the
one that says a macroblock is skipped, and the filter's level is where the search from the last one ends."""
import importlib.util
import math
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
pic = load('vp8_pic_ref', 'scripts', 'refs', 'vp8_pic_ref.py')
fwd = load('vp8_fwd_ref', 'scripts', 'refs', 'vp8_fwd_ref.py')
COST = [2048] + [math.floor(256 * math.log2(256 / n) + 0.5) for n in range(1, 257)]
Y, SUB, UV, LOOP = 1, 2, 4, 8
ROUND, LAMBDA = 43, 118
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


class Judge(pic.Pictures):
    def __init__(self, tables, decide):
        super().__init__(tables)
        self.decide, self.weighed, self.level_from = decide, 0, None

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
        """a prediction of whole planes, with its residue or without: (J, whether blocks have tokens, levels). above, left: 4 or 2 + 2"""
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
        bare = self.j(d0, mode + none)
        if not any(map(any, out + first)):
            return bare, [[0] * 16] * len(out), [[0] * 16], preds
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
        full = self.j(sum(sse(p, s) for p, s in zip(rec, srcs)), mode + rate)
        if full < bare:
            return full, out, first, rec
        return bare, [[0] * 16] * len(out), [[0] * 16], preds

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
        a, v, sub, out, d, r = self.a9[:4], self.l9[:4], [], [], 0, mode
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
                say, dc_ac = tree(ref.BMODE, odds, b), self.f[3]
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
            sub.append(best[3])
            out.append(best[4])
            a[i & 3] = v[i >> 2] = int(any(best[4]))
            self.put(0, px, py, best[5])
            if self.j(d, r) >= limit:
                break
        for k, row in enumerate(keep):
            p[16 * y + k][16 * x:16 * x + 16] = row
        return (self.j(d, r), sub, out) if len(sub) == 16 and self.j(d, r) < limit else (MOST, None, None)

    def intra_choice(self, m, x, y):
        """(J of luma, its mode, its blocks' modes, levels of 16 blocks, Y2's), and (J of chroma, its mode, levels)"""
        up, left, best, uv = bool(y), bool(x), (MOST,), (MOST,)
        srcs = [self.of(k, 8 * x, 8 * y, 8) for k in (1, 2)]
        for mode in range(4 if self.decide & UV else 1):
            preds = [pic.whole(mode, 8, *self.edges(k, 8, x, y), up, left) for k in (1, 2)]
            say = tree(ref.UVMODE, self.t.kf_uvmode if self.key else self.uvp, mode)
            j, lev, _, _ = self.planes_choice(2, preds, srcs, self.a9[4:8], self.l9[4:8], 0, say)
            if j < uv[0]:
                uv = (j, mode, lev)
        trees = (ref.KF_YMODE, self.t.kf_ymode) if self.key else (ref.YMODE, self.yp)
        src = self.of(0, 16 * x, 16 * y, 16)
        for mode in range(4 if self.decide & Y else 1):
            pred = pic.whole(mode, 16, *self.edges(0, 16, x, y), up, left)
            j, lev, two, _ = self.planes_choice(0, [pred], [src], self.a9[:4], self.l9[:4], 1, tree(*trees, mode))
            if j < best[0]:
                best = (j, mode, None, lev, two[0])
        if self.decide & SUB:
            j, sub, lev = self.subs_choice(m, x, y, tree(*trees, ref.B_PRED), best[0])
            if j < best[0]:
                best = (j, ref.B_PRED, sub, lev, [0] * 16)
        return best, uv

    def macroblock(self, m, x, y, see):
        if not x:
            self.l9 = [0] * 9
        self.a9 = self.above[x]
        luma, chroma = self.intra_choice(m, x, y)
        had = [c for _, c in m.blocks] or [[0] * 16] * (24 + (m.y != ref.B_PRED))
        y2 = m.y not in (ref.B_PRED, ref.SPLIT)
        kinds = [1] * y2 + [0 if y2 else 3] * 16 + [2] * 8
        had = [[v // self.f[k][i > 0] for i, v in enumerate(c)] for k, c in zip(kinds, had)]
        want = [luma[4]] * y2 + luma[3] + chroma[2]
        if (m.y, m.uv) != (luma[1], chroma[1]) or m.y == ref.B_PRED and m.sub != luma[2]:
            raise Wrong('macroblock %d, %d: modes %s %s %s, the best are %s %s %s' % (x, y, m.y, m.uv, m.sub, luma[1], chroma[1], luma[2]))
        if had != want:
            i = [a != b for a, b in zip(had, want)].index(True)
            raise Wrong('macroblock %d, %d, block %d of kind %d: levels %s, and not %s' % (x, y, i, kinds[i], had[i], want[i]))
        if m.skip != (not any(map(any, want))):
            raise Wrong('macroblock %d, %d: skip %d' % (x, y, m.skip))
        self.skips += m.skip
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

    # ---- a frame

    def begins(self, s, key, src):
        """before its macroblocks: the probabilities that stand before it says others"""
        self.key, self.src, self.skips = key, src, 0
        self.coef, self.yp, self.uvp = (list(s.coef), list(s.ymode), list(s.uvmode)) if not key else (list(s.t.coef), list(s.t.ymode), list(s.t.uvmode))
        self.counts = [[0, 0] for _ in self.coef]

    def odds(self, n0, n1):
        return min(max((n0 * 256 + (n0 + n1 >> 1)) // (n0 + n1), 1), 255) if n0 + n1 else 128

    def frame(self, s, key, auto):
        """s has read the frame"""
        self.f = s.factors(0)
        self.lam = self.f[0][1] ** 2 * LAMBDA >> 4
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
            want = x if less > 2048 + COST[256 - flag] - COST[flag] else old
            if new != want:
                raise Wrong('probability %d of tokens is %d and was %d; %d is worth it' % (i, new, old, want))
        planes = self.planes
        if auto and self.decide & LOOP:
            got = self.search(s, key, s.q * 3 >> 3 if self.level_from is None else self.level_from)
            if got != level:
                raise Wrong('the filter has the level %d, and %d is where the search ends' % (level, got))
            self.level_from = level
        elif auto and level != s.q * 3 >> 3:
            raise Wrong('the level %d is not three eighths of the index' % level)
        self.filtered(s, key, planes, level)
        for k in (1, 2, 3):   # (of a key frame; a picture is what was made, filtered)
            if self.refs.get(k) is planes:
                self.refs[k] = self.planes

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


def judge(stream, yuv, decide=15, level=-1, recon=None, tables=None):
    """how many macroblocks were weighed, each as the stream has it; or Wrong. recon: what the encoder says the pictures are"""
    s = ref.Stream(tables or ref.Tables())
    g, n = Judge(s.t, decide), 0
    for f in ref.ivf_frames(stream):
        tag = int.from_bytes(f[:3], 'little')
        key = not tag & 1
        w, h = (int.from_bytes(f[i:i + 2], 'little') & 0x3fff for i in (6, 8)) if key else (s.w, s.h)
        g.begins(s, key, padded(yuv, w, h, n))
        one = ref.ivf([f], w, h)
        for _ in ref.read(one, s):
            pass
        try:
            g.frame(s, key, level < 0)
            if recon is not None:
                size = w * h + 2 * ((w + 1) // 2) * ((h + 1) // 2)
                if shown(g.planes, w, h) != recon[n * size:(n + 1) * size]:
                    raise Wrong('the port has another picture')
        except Wrong as x:
            raise Wrong('frame %d: %s' % (n, x))
        n += 1
    if recon is not None and len(recon) != n * size:
        raise Wrong('%d frames, and %d bytes of pictures' % (n, len(recon)))
    return g.weighed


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
    # a texture that moves by quarters of a sample: between the values of a lattice of 8 samples
    u, v = 4 * x + k * (seed % 23 - 11 >> (p > 0)) + 4096, 4 * y + k * (seed % 17 - 8 >> (p > 0)) + 4096
    i, j, f, g = u >> 5, v >> 5, u & 31, v & 31
    top = mix(i, j, s) * (32 - f) + mix(i + 1, j, s) * f
    low = mix(i, j + 1, s) * (32 - f) + mix(i + 1, j + 1, s) * f
    return top * (32 - g) + low * g + 512 >> 10


def clip(seed, w, h, kind, frames):
    return bytes(sample(seed, p, kind, k, x, y, w) for k in range(frames) for p in range(3)
                 for y in range((h + 1) // 2 if p else h) for x in range((w + 1) // 2 if p else w))


NAMES = 'q qstep decide level sharp parts version keyint force'.split()
CLIPS = [   # seed, w, h, kind, frames, then NAMES
    (1, 48, 48, 0, 2, 30, 0, 15, -1, 0, 1, 0, 0, 0), (2, 48, 48, 1, 1, 60, 0, 15, -1, 0, 1, 0, 0, 0), (3, 64, 32, 2, 2, 20, 0, 15, -1, 0, 2, 0, 0, 0),
    (4, 33, 47, 3, 2, 45, 0, 15, -1, 3, 1, 0, 0, 0), (5, 48, 48, 4, 2, 10, 90, 15, -1, 0, 8, 0, 0, 0), (6, 1, 1, 1, 3, 0, 60, 15, -1, 0, 4, 0, 0, 0),
    (7, 17, 80, 0, 1, 0, 0, 15, -1, 0, 1, 0, 0, 0), (8, 80, 17, 4, 1, 127, 0, 15, -1, 7, 1, 0, 0, 0), (9, 48, 48, 0, 1, 40, 0, 0, -1, 0, 1, 0, 0, 0),
    (10, 48, 48, 0, 1, 40, 0, 1, -1, 0, 1, 0, 0, 0), (11, 48, 48, 4, 1, 40, 0, 2, -1, 0, 1, 0, 0, 0), (12, 48, 48, 0, 1, 40, 0, 4, 30, 5, 1, 0, 0, 0),
    (13, 48, 48, 4, 1, 80, 0, 8, -1, 0, 1, 0, 0, 0), (14, 48, 32, 0, 2, 50, 0, 15, -1, 0, 1, 1, 0, 0), (15, 48, 32, 4, 2, 50, 0, 15, -1, 0, 1, 2, 0, 0),
    (16, 48, 32, 0, 2, 50, 0, 15, 63, 0, 1, 3, 0, 0), (17, 32, 32, 1, 1, 0, 0, 15, 0, 0, 1, 0, 0, 0), (18, 64, 64, 4, 1, 25, 0, 15, -1, 1, 4, 0, 0, 0),
]


def fold(x, data):
    for v in data:
        x = (x * 1000003 ^ v) & pic.MASK
    return x


def suite():
    import subprocess
    import tempfile
    out = ['# tests/vp8/encoded.cyr — made by scripts/refs/vp8_enc_ref.py suite, which says what the clips are and has judged',
           '# every choice in the streams. Not to be edited. ve_clip( seed, width, height, kind, frames,',
           '# %s, the bytes of its frames,' % ', '.join(NAMES), '# x over them, x over its pictures )', 'fn ve_clips(): i64 {']
    tables = ref.Tables()
    for c in CLIPS:
        with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build')) as d:
            os.makedirs(d + '/build')
            yuv = clip(*c[:5])
            with open(d + '/build/vp8-enc.yuv', 'wb') as f:
                f.write(yuv)
            with open(d + '/build/vp8-enc.cfg', 'w') as f:
                f.write(' '.join('%s=%d' % x for x in [('w', c[1]), ('h', c[2]), ('frames', c[4])] + list(zip(NAMES, c[5:]))))
            r = subprocess.run([os.path.join(ROOT, 'build', 'drishti-vp8-enc')], cwd=d, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit('%s: the driver says %s' % (c, r.stdout))
            with open(d + '/build/vp8-enc.ivf', 'rb') as f, open(d + '/build/vp8-enc-recon.yuv', 'rb') as g:
                stream, recon = f.read(), g.read()
        try:
            judge(stream, yuv, c[7], c[8], recon, tables)
        except Wrong as x:
            raise SystemExit('%s: %s' % (c, x))
        data = b''.join(ref.ivf_frames(stream))
        out.append('    ve_clip(%s, %d, %d,\n      %d);' % (', '.join(str(v) if v >= 0 else '0 - %d' % -v for v in c), len(data), ref_s64(fold(7, data)), ref_s64(fold(7, recon))))
    return '\n'.join(out + ['    return %d;' % len(CLIPS), '}', ''])


def ref_s64(v):
    return v - (1 << 64) if v >> 63 else v


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['suite']:
        with open(os.path.join(ROOT, 'tests', 'vp8', 'encoded.cyr'), 'w') as f:
            f.write(suite())
        raise SystemExit(0)
    if len(a) < 3 or a[0] != 'judge':
        raise SystemExit(__doc__)
    with open(a[1], 'rb') as f, open(a[2], 'rb') as g:
        k = dict(x.split('=') for x in a[3:])
        try:
            print('%d macroblocks are as they should be' % judge(f.read(), g.read(), int(k.get('decide', 15)), int(k.get('level', -1))))
        except Wrong as x:
            raise SystemExit('wrong: %s' % x)
