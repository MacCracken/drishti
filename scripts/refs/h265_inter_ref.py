#!/usr/bin/env -S python3 -P
"""H.265's P and B pictures, spec-literal (ITU-T H.265 (V11) (01/2026): 8.3.5, 8.5.3 with 6.4.2, 8.5.4, 8.7.2.3, 8.7.2.4), over
the parse of h265_data_ref.py, the pictures of h265_pic_ref.py and the references of h265_refs_ref.py, for drishti's known
answers (0.10.3). Written from the standard's clauses, each under its number; nothing comes from HM, from another decoder or
from drishti's sources. HM is the judge of it: of every bin and vector (h265_hm.py, HM_DATA and HM_VALUES) and of every picture
in its three states (HM_PICS).

  h265_inter_ref.py random FIRST N   N random streams of an IDR picture and P and B pictures behind it: HM reads each as it was
                                     written, moves each block as the port says, and makes the port's pictures
  h265_inter_ref.py write SEED OUT   the random stream of a seed
  h265_inter_ref.py suite N          of N small random streams as few as have between them all that any of them has, for
                                     tests/h265/moves.cyr
  h265_inter_ref.py kernels          known answers of the filters and weights over drawn pictures, for tests/h265_inter.tcyr
  h265_inter_ref.py check REGEX [N]  the first N pictures (4) of the conformance streams so named: the port's words and pictures
                                     are HM's
"""
import collections
import hashlib
import importlib.util
import multiprocessing
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name, *path):
    if name in sys.modules:
        return sys.modules[name]
    sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, *path))
    m = importlib.util.module_from_spec(sp)
    sys.modules[name] = m
    sp.loader.exec_module(m)
    return m


data = load('h265_data_ref', 'h265_data_ref.py')
pics = load('h265_pic_ref', 'h265_pic_ref.py')
clip3 = pics.clip3
B, P, I = data.B, data.P, data.I

# a picture in a list: the Inter it is, its PicOrderCntVal, whether it is marked "used for long-term reference"
Ref = collections.namedtuple('Ref', 'pic poc long')
NO_MOTION = -1, (0, 0)   # refIdxLX -1, predFlagLX 0


def scaled(mv, td, tb, td_most=127, tb_most=127):   # (8-179) to (8-183)
    td, tb = clip3(-td_most - 1, td_most, td), clip3(-tb_most - 1, tb_most, tb)
    n = 16384 + (abs(td) >> 1)
    tx = n // td if td > 0 else -(n // -td)   # ("/" cuts towards zero)
    f = clip3(-4096, 4095, (tb * tx + 32) >> 6)
    return tuple(clip3(-32768, 32767, pics.sign(f * v) * ((abs(f * v) + 127) >> 8)) for v in mv)


def wrapped(v):   # (8-94), (8-95)
    u = (v + 65536) % 65536
    return u - 65536 if u >= 32768 else u


# 8.5.3.3.3.2, 8.5.3.3.3.3: the filters by the fraction, from the first sample they take, and where that is
LUMA = {1: (-3, (-1, 4, -10, 58, 17, -5, 1)), 2: (-3, (-1, 4, -11, 40, 40, -11, 4, -1)), 3: (-2, (1, -5, 17, 58, -10, 4, -1))}
CHROMA = {1: (-1, (-2, 58, 10, -2)), 2: (-1, (-4, 54, 16, -2)), 3: (-1, (-6, 46, 28, -4)), 4: (-1, (-4, 36, 36, -4)),
          5: (-1, (-4, 28, 46, -6)), 6: (-1, (-2, 16, 54, -4)), 7: (-1, (-2, 10, 58, -2))}


def interpolated(s, x, y, w, h, fx, fy, depth, filters):
    """the w x h predicted samples whose first is at the full sample ( x, y ) and the fraction ( fx, fy ), 14 bits each"""
    pw, ph = len(s[0]), len(s)
    shift1, shift2, shift3 = min(4, depth - 8), 6, max(2, 14 - depth)
    row = lambda j: s[clip3(0, ph - 1, j)]
    across = lambda q, i, f: sum(k * q[clip3(0, pw - 1, i + f[0] + n)] for n, k in enumerate(f[1]))
    if not fx and not fy:
        return [[row(y + j)[clip3(0, pw - 1, x + i)] << shift3 for i in range(w)] for j in range(h)]
    if not fy:
        return [[across(row(y + j), x + i, filters[fx]) >> shift1 for i in range(w)] for j in range(h)]
    at, f = filters[fy]
    if fx:
        rows, shift = [[across(row(y + j), x + i, filters[fx]) >> shift1 for i in range(w)] for j in range(at, h + at + len(f) - 1)], shift2
    else:
        rows, shift = [[row(y + j)[clip3(0, pw - 1, x + i)] for i in range(w)] for j in range(at, h + at + len(f) - 1)], shift1
    return [[sum(k * rows[j + n][i] for n, k in enumerate(f)) >> shift for i in range(w)] for j in range(h)]


def weighted(both, w, h, depth, table):
    """8.5.3.3.4: [(X, predSamplesLX)] as prediction samples. table: the denominator's logarithm and [(weight, offset)], or false"""
    shift1, q0 = max(2, 14 - depth), both[0][1]
    if table:   # 8.5.3.3.4.3
        rows, log2wd = table[1], table[0] + shift1
        if len(both) == 1:
            (g, o), = rows
            made = lambda i, j: ((q0[j][i] * g + (1 << (log2wd - 1))) >> log2wd) + o
        else:
            (g0, o0), (g1, o1), q1 = *rows, both[1][1]
            made = lambda i, j: (q0[j][i] * g0 + q1[j][i] * g1 + ((o0 + o1 + 1) << log2wd)) >> (log2wd + 1)
    elif len(both) == 1:   # 8.5.3.3.4.2
        made = lambda i, j: (q0[j][i] + (1 << (shift1 - 1))) >> shift1
    else:
        q1, shift2 = both[1][1], max(3, 15 - depth)
        made = lambda i, j: (q0[j][i] + q1[j][i] + (1 << (shift2 - 1))) >> shift2
    return [[clip3(0, (1 << depth) - 1, made(i, j)) for i in range(w)] for j in range(h)]


# Rules that are not the standard's, each of which some decoder could have. The motion of every block is derived by each as
# well, and where that is another motion the picture has told the rule from the standard's (`told apart`): so of streams that
# are chosen for what they have, some stream goes wrong by every one of them. (That B2 is asked when B0 and B1 say nothing is
# too rare for it: tests/h265_mv.tcyr has a case by hand, and the entries of Table 8-7 behind the ninth.)
WRONG = ('neighbour, DiffPicOrderCnt of its picture not cut', 'neighbour, of the wanted one not cut', 'collocated, of its picture not cut',
         'collocated, of the wanted one not cut', 'NoBackwardPredFlag of list 0', 'NoBackwardPredFlag of the first entries',
         'NoBackwardPredFlag of short-term pictures', 'NoBackwardPredFlag asked for the other list', 'long-term collocated scaled',
         "collocated, the kind of list 0's picture", 'merge region of the coding unit', 'order count of prevTid0Pic',
         'zero candidates by list 0', 'bottom right in the next row of CTBs')


class Inter(pics.Decoded):
    """a picture whose slices may be P and B slices. samples: whether they are made. before: the order count of prevTid0Pic"""

    def __init__(self, tables, sps, pps, poc, samples=True, before=0):
        super().__init__(tables, sps, pps)
        self.poc, self.samples_on = poc, samples
        self.before, self.wrong, self.header = before, None, None   # wrong: the rule of WRONG gone by
        n = len(self.is_pcm)
        self.m = [None] * n        # of the blocks of 4x4: ( ( RefIdxL0, MvL0 ), ( RefIdxL1, MvL1 ) ), None in intra units
        self.edge = None
        self.coded = [0] * n       # in a luma transform block with a level that is not 0
        self.parts = {}            # PartMode of the inter coding units, by their place
        self.par_merge = pps.get('log2_parallel_merge_level_minus2') + 2
        self.others = 0            # how many slices are no I slices

    def begin_slice(self, address, h, lists=None, weights=None):
        """lists: ( RefPicList0, RefPicList1 ) of Refs; weights: for each list, six numbers an entry (h265_slice_ref.weights)
        and the two denominators, or None"""
        super().begin_slice(address, h)
        kind = h.get('slice_type')
        if kind == I:
            return
        self.others += 1
        s = self.slices[address]
        s['lists'], s['weights'] = lists, weights
        s['temporal'] = h.get('slice_temporal_mvp_enabled_flag')
        if s['temporal']:   # 8.3.5
            s['from_l0'] = h.get('collocated_from_l0_flag', 1)
            s['col'] = lists[0 if kind == P or s['from_l0'] else 1][h.get('collocated_ref_idx')].pic
        # (of a picture that is prevTid0Pic for those behind it the two are one, in a decoder that has them mixed up)
        self.other_poc = self.before if self.header and not self.header.nal else self.poc
        ahead = lambda refs, poc=self.poc: all(r.poc <= poc for r in refs)
        s['no_backward'] = {None: ahead(lists[0] + lists[1]), 'NoBackwardPredFlag of list 0': ahead(lists[0]),
                            'NoBackwardPredFlag of the first entries': ahead(lists[0][:1] + lists[1][:1]),
                            'NoBackwardPredFlag of short-term pictures': ahead([r for x in lists for r in x if not r.long]),
                            'order count of prevTid0Pic': ahead(lists[0] + lists[1], self.other_poc)}

    # -- 6.4.2 ----------------------------------------------------------------
    def at(self, x, y):
        return (y >> 2) * self.w4 + (x >> 2)

    def motion_at(self, pb, xn, yn):
        """the motion of the prediction block over ( xn, yn ) where it is available to the block pb, else None"""
        xc, yc, size, x, y, w, h, k = pb
        if xc <= xn < xc + size and yc <= yn < yc + size:
            there = not (w << 1 == size and h << 1 == size and k == 1 and yc + h <= yn and xc + w > xn)
        else:
            there = self.available(x, y, xn, yn)
        return self.m[self.at(xn, yn)] if there and self.is_inter[self.at(xn, yn)] else None

    # -- 8.5.3.2.1 --------------------------------------------------------------
    def motion(self, xc, yc, size, x, y, w, h, k, merge, idx, uses, mvd, refs, mvp):
        pb = xc, yc, size, x, y, w, h, k
        m = self.derived(pb, merge, idx, mvd, refs, mvp)
        seen = self.seen
        for wrong in WRONG:
            if ('told apart', wrong) not in seen:
                self.wrong, self.seen = wrong, set()
                if self.derived(pb, merge, idx, mvd, refs, mvp) != m:
                    seen.add(('told apart', wrong))
        self.wrong, self.seen = None, seen
        self.parts[xc, yc] = self.part
        for j in range(y >> 2, (y + h) >> 2):
            at = j * self.w4 + (x >> 2)
            self.m[at:at + (w >> 2)] = [m] * (w >> 2)
        if self.samples_on:
            self.predict(x, y, w, h, m)
        return m

    def derived(self, pb, merge, idx, mvd, refs, mvp):
        if merge:
            m = self.merged_motion(pb, idx)
        else:
            m = []
            for i in (0, 1):
                if refs[i] < 0:
                    m.append(NO_MOTION)
                    continue
                p = self.predictors(pb, i, refs[i])[mvp[i]]
                m.append((refs[i], tuple(wrapped(a + b) for a, b in zip(p, mvd[i]))))
                self.saw('vector from', *self.came[mvp[i]])
                self.saw('vector', tuple(a + b != c for a, b, c in zip(p, mvd[i], m[-1][1])))
            m = tuple(m)
        return m

    # -- 8.5.3.2.2 to 8.5.3.2.5 ---------------------------------------------------
    def merged_motion(self, pb, idx):
        xc, yc, size, x, y, w, h, k = pb
        s, of, small = self.slice, self.part, w + h == 12
        if self.par_merge > 2 and size == 8:   # (8-110) to (8-113)
            x, y, w, h, k = xc, yc, size, size, 0
            pb = xc, yc, size, x, y, w, h, k
        level = self.par_merge
        xr, yr = (xc, yc) if self.wrong == 'merge region of the coding unit' else (x, y)
        same = lambda xn, yn: xr >> level == xn >> level and yr >> level == yn >> level
        found = {}
        for name, xn, yn, never in (('A1', x - 1, y + h - 1, of in (2, 6, 7) and k == 1), ('B1', x + w - 1, y - 1, of in (1, 4, 5) and k == 1),
                                    ('B0', x + w, y - 1, False), ('A0', x - 1, y + h, False), ('B2', x - 1, y - 1, False)):
            m = self.motion_at(pb, xn, yn)
            found[name] = None if same(xn, yn) or never else m
            self.saw('neighbour', name, m is not None, same(xn, yn), never)
        use = dict(found)   # availableFlagN: those that are not another's equal
        for name, others in (('B1', 'A1'), ('B0', 'B1'), ('A0', 'A1'), ('B2', 'A1 B1')):
            for o in others.split():
                if found[name] is not None and found[name] == found[o]:
                    self.saw('equal', name, o)
                    use[name] = None
        if use['B2'] is not None and all(use[n] is not None for n in ('A0', 'A1', 'B0', 'B1')):
            self.saw('four')
            use['B2'] = None
        out = [(n, use[n]) for n in ('A1', 'B1', 'B0', 'A0', 'B2') if use[n] is not None]
        col = [self.temporal(x, y, w, h, i, 0) if i == 0 or s['kind'] == B else None for i in (0, 1)]
        if any(c is not None for c in col):
            out.append(('Col', tuple(NO_MOTION if c is None else (0, c) for c in col)))
            self.saw('col', len(out), *(c is not None for c in col))
        orig, most = len(out), s['merge']
        if s['kind'] == B and 1 < orig < most:   # 8.5.3.2.4
            for n in range(orig * (orig - 1)):
                a, b = out[(0, 1, 0, 2, 1, 2, 0, 3, 1, 3, 2, 3)[n]][1][0], out[(1, 0, 2, 0, 2, 1, 3, 0, 3, 1, 3, 2)[n]][1][1]
                if a[0] >= 0 and b[0] >= 0:
                    if s['lists'][0][a[0]].poc != s['lists'][1][b[0]].poc or a[1] != b[1]:
                        out.append(('combined %d' % n, (a, b)))
                    else:
                        self.saw('combined, alike')
                if len(out) == most:
                    break
        n = min(s['refs']) if s['kind'] == B and self.wrong != 'zero candidates by list 0' else s['refs'][0]
        zero = 0
        while len(out) < most:   # 8.5.3.2.5
            r = zero if zero < n else 0
            out.append(('zero %d' % min(zero, 3), ((r, (0, 0)), (r, (0, 0)) if s['kind'] == B else NO_MOTION)))
            zero += 1
        name, m = out[idx]
        self.saw('merge', name, s['kind'], idx, most)
        if m[0][0] >= 0 and m[1][0] >= 0 and small:   # (8-126), (8-127)
            self.saw('one of two')
            m = m[0], NO_MOTION
        return m

    # -- 8.5.3.2.6, 8.5.3.2.7 -----------------------------------------------------
    def predictors(self, pb, X, ref):
        xc, yc, size, x, y, w, h, k = pb
        lists, wrong = self.slice['lists'], self.wrong
        want = lists[X][ref]
        poc = self.other_poc if wrong == 'order count of prevTid0Pic' else self.poc
        cut = tuple(1 << 40 if wrong == w else 127 for w in WRONG[:2])

        def exact(m):   # (8-171), (8-172)
            for i in (X, 1 - X):
                if m[i][0] >= 0 and lists[i][m[i][0]].poc == want.poc:
                    return m[i][1]
            return None

        def other(m):   # (8-173) to (8-183)
            for i in (X, 1 - X):
                if m[i][0] >= 0 and lists[i][m[i][0]].long == want.long:
                    r, v = lists[i][m[i][0]], m[i][1]
                    if r.poc != want.poc and not r.long and not want.long and poc != r.poc:   # (nor is it with the right one)
                        self.saw('scaled', self.poc < r.poc, self.poc < want.poc)
                        return scaled(v, poc - r.poc, poc - want.poc, *cut)
                    self.saw('not scaled', r.poc == want.poc, r.long)
                    return v
            return None
        a01 = [self.motion_at(pb, x - 1, y + h), self.motion_at(pb, x - 1, y + h - 1)]
        b012 = [self.motion_at(pb, xn, yn) for xn, yn in ((x + w, y - 1), (x + w - 1, y - 1), (x - 1, y - 1))]
        beside = any(m is not None for m in a01)
        came = [None, None]

        def first(of, ms):
            for k, m in enumerate(ms):
                v = None if m is None else of(m)
                if v is not None:
                    # (which neighbour, of which list, and whether its vector goes to another picture)
                    came[len(ms) - 2] = 'AB'[len(ms) - 2], k, m[X][0] >= 0, exact(m) is None, beside
                    return v
            return None
        a = first(exact, a01)
        if a is None:
            a = first(other, a01)
        b = first(exact, b012)
        if not any(m is not None for m in a01):   # isScaledFlagLX 0
            if b is not None:
                a, came[0] = b, came[1]
            b = first(other, b012)
        out = [v for v in (a, b) if v is not None]
        self.came = [w for v, w in zip((a, b), came) if v is not None]
        if len(out) == 2 and out[0] == out[1]:
            out.pop(), self.came.pop()
        self.saw('predictors', a is not None, b is not None, a == b, any(m is not None for m in a01))
        if len(out) < 2:
            c = self.temporal(x, y, w, h, X, ref)
            self.saw('temporal', len(out), c is not None)
            if c is not None:
                out.append(c)
                self.came.append(('temporal', len(out)))
        self.came += [('zero', len(out))] * 2
        return (out + [(0, 0)] * 2)[:2]

    # -- 8.5.3.2.8, 8.5.3.2.9 -----------------------------------------------------
    def temporal(self, x, y, w, h, X, ref):
        if not self.slice['temporal']:
            return None
        xb, yb = x + w, y + h
        v = None
        if (y >> self.ctb == yb >> self.ctb or self.wrong == WRONG[-1]) and yb < self.h and xb < self.w:
            v = self.collocated(xb >> 4 << 4, yb >> 4 << 4, X, ref)
        self.saw('bottom right', v is not None, y >> self.ctb == yb >> self.ctb, yb < self.h, xb < self.w)
        if v is None:
            v = self.collocated((x + (w >> 1)) >> 4 << 4, (y + (h >> 1)) >> 4 << 4, X, ref)
        return v

    def collocated(self, xc, yc, X, ref):
        s, col, wrong = self.slice, self.slice['col'], self.wrong
        m = col.m[col.at(xc, yc)]
        if m is None:
            return None
        if m[0][0] < 0:
            n = 1
        elif m[1][0] < 0:
            n = 0
        else:
            forward = s['no_backward'].get(wrong, s['no_backward'][None])
            n = X if forward else s['from_l0']
            if wrong == 'NoBackwardPredFlag asked for the other list':
                n = X if forward else 1 - s['from_l0']
            self.saw('col of two', forward, n)
        theirs = col.slices[col.slice_at(xc, yc)]['lists']
        was, now = theirs[n][m[n][0]], s['lists'][X][ref]
        long = was.long
        if wrong == "collocated, the kind of list 0's picture":
            long = m[0][0] >= 0 and theirs[0][m[0][0]].long
        if long != now.long:
            self.saw('col of another kind', now.long)
            return None
        cd, d = col.poc - was.poc, (self.other_poc if wrong == 'order count of prevTid0Pic' else self.poc) - now.poc
        self.saw('col scaled', now.long, cd == d, cd > 0, d > 0)
        if (now.long and wrong != 'long-term collocated scaled') or cd == d or not cd:
            return m[n][1]
        return scaled(m[n][1], cd, d, *(1 << 40 if wrong == w else 127 for w in WRONG[2:4]))

    # -- 8.5.3.3 ------------------------------------------------------------------
    def predict(self, x, y, w, h, m):
        s = self.slice
        weigh = self.pps.get('weighted_pred_flag' if s['kind'] == P else 'weighted_bipred_flag')
        for c in range(3):
            k, depth, both = int(c > 0), self.depth[c > 0], []
            for i in (0, 1):
                r, (vx, vy) = m[i]
                if r < 0:
                    continue
                ref, f = s['lists'][i][r].pic.s[c], 2 + k   # quarters of a luma sample are eighths of a chroma sample
                both.append((i, interpolated(ref, (x >> k) + (vx >> f), (y >> k) + (vy >> f), w >> k, h >> k, vx & ((1 << f) - 1),
                                             vy & ((1 << f) - 1), depth, CHROMA if k else LUMA)))
                if c < 2:
                    self.saw('fraction', c, vx & ((1 << f) - 1), vy & ((1 << f) - 1))
            table = None
            if weigh:
                at = lambda i: 6 * m[i][0] + 2 * c
                table = s['weights'][2 + k], [(s['weights'][i][at(i)], s['weights'][i][at(i) + 1] << (depth - 8)) for i, _ in both]
                self.saw('weights', c, len(both), table[0])
            made = weighted(both, w >> k, h >> k, depth, table)
            self.saw('clipped', c, len(both), bool(weigh), min(map(min, made)) == 0, max(map(max, made)) == (1 << depth) - 1)
            for j, row in enumerate(made):
                self.s[c][(y >> k) + j][x >> k:(x + w) >> k] = row

    # -- 8.5.4: what is added to the prediction -----------------------------------------
    def block_made(self, xt, yt, log2, c_idx, mode):
        if c_idx == 0 and 0 in self.blocks:
            self.fill(self.coded, xt, yt, 1 << log2, 1)
        if not self.samples_on:
            return
        if self.intra:
            return self.intra_block(xt, yt, log2, c_idx, mode)
        n = 1 << log2
        if c_idx in self.blocks:
            self.constructed(xt, yt, log2, c_idx, [self.s[c_idx][yt + j][xt:xt + n] for j in range(n)])

    # -- 8.7.2.3, 8.7.2.4 --------------------------------------------------------------
    def prediction_edges(self, x0, y0, log2, hor):
        part, n = self.parts.get((x0, y0), 0), 1 << log2
        self.between = part, log2
        cut = {1: (1, 2), 4: (1, 1), 5: (1, 3), 2: (0, 2), 6: (0, 1), 7: (0, 3)}.get(part, (hor, 2) if part == 3 else None)
        if cut is None or cut[0] != hor:
            return set()
        d = n * cut[1] // 4
        return {(x0 + i, y0 + d) if hor else (x0 + d, y0 + i) for i in range(0, n, 4)}

    def strength(self, x, y, hor, transform):
        q, p = self.at(x, y), self.at(x, y - 1) if hor else self.at(x - 1, y)
        if not self.is_inter[p] or not self.is_inter[q]:
            return 2
        if transform and (self.coded[p] or self.coded[q]):
            return 1
        far = lambda a, b: abs(a[0] - b[0]) >= 4 or abs(a[1] - b[1]) >= 4
        both = []
        for at, xx, yy in ((p, x - (not hor), y - hor), (q, x, y)):
            lists = self.slices[self.slice_at(xx, yy)]['lists']
            both.append([(lists[i][r].poc, v) for i, (r, v) in enumerate(self.m[at]) if r >= 0])
        a, b = both
        if sorted(r for r, _ in a) != sorted(r for r, _ in b):
            bs, why = 1, 'pictures'
        elif len(a) == 1:
            bs, why = int(far(a[0][1], b[0][1])), 'one'
        elif a[0][0] != a[1][0]:
            if a[0][0] != b[0][0]:
                b = b[::-1]
            bs, why = int(far(a[0][1], b[0][1]) or far(a[1][1], b[1][1])), 'two pictures'
        else:
            straight = far(a[0][1], b[0][1]) or far(a[1][1], b[1][1])
            crossed = far(a[0][1], b[1][1]) or far(a[1][1], b[0][1])
            bs, why = int(straight and crossed), 'one picture twice, %d %d' % (straight, crossed)
        self.show('strength', transform, why, bs)
        self.edge = ('between', *self.between, bs, bool(self.coded[p] or self.coded[q])) if not transform else None
        if self.edge and not bs and (not self.edge[-1] or self.differs(x, y, hor)):
            self.show(*self.edge)
        return bs

    def differs(self, x, y, hor):   # (levels beside an edge that is no transform edge: whether bS 1 would change a sample there)
        rows = [self.s[0][j][:] for j in range(max(y - 4, 0), y + 4)]
        super().luma_edge(x, y, hor, self.heads[self.slice_at(x, y)], 1)
        now = self.s[0][max(y - 4, 0):y + 4]
        self.s[0][max(y - 4, 0):y + 4] = rows
        return now != rows

    def luma_edge(self, x, y, hor, head, bs):   # (an edge between prediction units alone counts for the suite where it changes a sample)
        rows = [self.s[0][j][max(x - 4, 0):x + 4] for j in range(max(y - 4, 0), y + 4)]
        super().luma_edge(x, y, hor, head, bs)
        if self.edge and bs == 1 and rows != [self.s[0][j][max(x - 4, 0):x + 4] for j in range(max(y - 4, 0), y + 4)]:
            self.show(*self.edge)
        self.edge = None


# ---------------------------------------------------------------------------
# Random streams: an IDR picture of I slices, and pictures of I, P and B slices behind it
# ---------------------------------------------------------------------------
class Header:
    """what the slice headers of one picture have, drawn"""

    def __init__(self, m, slices, pic, held, past, nal):
        """held: {PicOrderCntVal: (Inter, long)} of the pictures that may stay; past: all there were. m: where the draws come from"""
        self.m, self.slices, self.pic, self.sps, self.pps = m, slices, pic, pic.sps, pic.pps
        self.nal, self.asked, pic.header = nal, set(), self   # asked: who is in a list of a slice
        poc, self.most = pic.poc, 1 << (self.sps.get('log2_max_pic_order_cnt_lsb_minus4') + 4)
        self.cycles = lambda q: poc // self.most - q // self.most   # DeltaPocMsbCycleLt (7-52)
        stay = [q for q in held if m.random() < 0.85] or list(held)
        self.short, self.long = {}, {}   # PicOrderCntVal: used_by_curr_pic flag
        for q in stay:
            if held[q][1] or (self.sps.get('long_term_ref_pics_present_flag') and m.random() < 0.3):
                self.long[q] = int(m.random() < 0.8)
            else:
                self.short[q] = int(m.random() < 0.85)
        if not any(self.short.values()) and not any(self.long.values()):
            q = m.choice(stay)
            (self.long if q in self.long else self.short)[q] = 1
        self.held = {q: (held[q][0], q in self.long) for q in stay}
        before = sorted((q for q in self.short if q < poc), reverse=True)
        after = sorted(q for q in self.short if q > poc)
        self.sides, self.late = (before, after), sorted(self.long, key=lambda q: m.random())
        two = {q for q in self.long if sum(p % self.most == q % self.most for p in past) > 1}   # 7.4.7.1: then the flag is 1
        self.msb = {q for q in self.long if q in two or (self.cycles(q) >= 0 and m.random() < 0.3)}
        if any(self.cycles(q) < 0 for q in two):
            raise data.Bad('a long-term picture whose order count cannot be sent')
        by_cycle = iter(sorted((q for q in self.late if q in self.msb), key=self.cycles))   # (each is sent as more than the one before)
        self.late = [next(by_cycle) if q in self.msb else q for q in self.late]
        used = [[q for q in side if self.short[q]] for side in self.sides]
        lt = [q for q in self.late if self.long[q]]
        self.temp = used[0] + used[1] + lt, used[1] + used[0] + lt   # RefPicListTemp0 and 1, once round (8.3.4)
        self.temporal = int(self.sps.get('sps_temporal_mvp_enabled_flag') and m.random() < 0.85)
        self.col = m.choice(self.temp[0])   # 7.4.7.1: the same picture for every slice

    def slice_type(self):
        self.kind = self.m.choice((P, P, B, B, B, B, I))
        return self.kind

    def pictures(self, sh):
        poc, most = self.pic.poc, self.most
        bits = most.bit_length() - 1
        sh.u(bits, 'slice_pic_order_cnt_lsb', poc % most), sh.u(1, 'short_term_ref_pic_set_sps_flag', 0)
        sh.ue('num_negative_pics', len(self.sides[0])), sh.ue('num_positive_pics', len(self.sides[1]))
        for side, sign, name in ((self.sides[0], -1, 's0'), (self.sides[1], 1, 's1')):
            at = poc
            for q in side:
                sh.ue('delta_poc_%s_minus1' % name, sign * (q - at) - 1), sh.u(1, 'used_by_curr_pic_%s_flag' % name, self.short[q])
                at = q
        if self.sps.get('long_term_ref_pics_present_flag'):
            sh.ue('num_long_term_pics', len(self.late))
            cycle = 0
            for q in self.late:
                sh.u(bits, 'poc_lsb_lt', q % most), sh.u(1, 'used_by_curr_pic_lt_flag', self.long[q])
                if sh.u(1, 'delta_poc_msb_present_flag', int(q in self.msb)):
                    sh.ue('delta_poc_msb_cycle_lt', self.cycles(q) - cycle)
                    cycle = self.cycles(q)
                    self.pic.saw('delta_poc_msb_cycle_lt', min(cycle, 2))
        if self.sps.get('sps_temporal_mvp_enabled_flag'):
            sh.u(1, 'slice_temporal_mvp_enabled_flag', self.temporal)

    def prediction(self, sh):
        if self.kind == I:
            return
        m, pps, total = self.m, self.pps, len(self.temp[0])
        lists, two = [], self.kind == B
        n = [pps.get('num_ref_idx_l%d_default_active_minus1' % x) + 1 for x in (0, 1)]
        if sh.u(1, 'num_ref_idx_active_override_flag', m.getrandbits(1)):
            for x in range(1 + two):
                n[x] = m.choice((1, 2, 3, 4, 4, 6, 15))   # 7.4.7.1: 15 at most
                sh.ue('num_ref_idx_l%d_active_minus1' % x, n[x] - 1)
        bits = (total - 1).bit_length()
        change = pps.get('lists_modification_present_flag') and total > 1
        for x in range(1 + two):
            temp = (self.temp[x] * 16)[:max(n[x], total)]
            entries = None
            if change and sh.u(1, 'ref_pic_list_modification_flag_l%d' % x, m.getrandbits(1)):
                entries = [m.randrange(total) for _ in range(n[x])]
                for e in entries:
                    sh.u(bits, 'list_entry_l%d' % x, e)
            lists.append([temp[e] for e in entries] if entries else temp[:n[x]])
        self.lists = [[Ref(self.held[q][0], q, self.held[q][1]) for q in one] for one in lists] + [[]] * (not two)
        self.asked |= {q for one in lists for q in one}
        if two:
            sh.u(1, 'mvd_l1_zero_flag', int(m.random() < 0.3))
        if pps.get('cabac_init_present_flag'):
            sh.u(1, 'cabac_init_flag', m.getrandbits(1))
        if self.temporal:
            where = [(x, k) for x, one in enumerate(lists) for k, q in enumerate(one) if q == self.col]
            if not where:
                raise data.Bad('no list has the picture all slices are to take motion from')
            x, k = m.choice(where)
            if two:
                sh.u(1, 'collocated_from_l0_flag', 1 - x)
            if n[x] > 1:
                sh.ue('collocated_ref_idx', k)
        self.weights = None
        if pps.get('weighted_bipred_flag' if two else 'weighted_pred_flag'):
            dy = sh.ue('luma_log2_weight_denom', m.randint(0, 7))
            dc = dy + sh.se('delta_chroma_log2_weight_denom', m.randint(-dy, 7 - dy))
            self.weights = []
            left = 24   # 7.4.7.3: the sum of the flags, two for chroma's
            for x in range(1 + two):
                flags = []
                for cost, name in ((1, 'luma_weight_l%d_flag'), (2, 'chroma_weight_l%d_flag')):
                    flags.append([])
                    for _ in range(n[x]):
                        flags[-1].append(sh.u(1, name % x, int(left >= cost and m.random() < 0.6)))
                        left -= cost * flags[-1][-1]
                for i in range(n[x]):
                    if flags[0][i]:
                        sh.se('delta_luma_weight_l%d' % x, m.choice((m.randint(-128, 127), m.randint(-9, 9)))), sh.se('luma_offset_l%d' % x, m.randint(-128, 127))
                    if flags[1][i]:
                        for _ in range(2):
                            sh.se('delta_chroma_weight_l%d' % x, m.choice((m.randint(-128, 127), m.randint(-9, 9))))
                            sh.se('delta_chroma_offset_l%d' % x, m.randint(-512, 511))
                self.weights.append(self.slices.weights(sh, x, n[x], dy, dc))
            self.weights += [[]] * (not two) + [dy, dc]
        sh.ue('five_minus_max_num_merge_cand', m.choice((0, 0, 0, 1, 2, 3, 4)))

    def begin(self, address, sh):
        self.pic.begin_slice(address, sh, *((self.lists, self.weights) if self.kind != I else ()))


def random_stream(seed, tables, slices, small=True):
    """(the NAL units, [(Inter, what random_stream says of its segments, its three states)], SPS, PPS)"""
    for go in range(100):
        try:
            return drawn_stream('%d %d' % (seed, go), tables, slices, small)
        except data.Bad:
            pass
    raise SystemExit('seed %d: no stream' % seed)


def drawn_stream(name, tables, slices, small):
    r, x, m = (random.Random('%s %s' % (k, name)) for k in 'rxm')
    vps, sps, pps = data.draw_sets(r, small, False, x, m)
    units = [b'\x40\x01' + vps.trailing(), b'\x42\x01' + sps.trailing(), b'\x44\x01' + pps.trailing()]
    o = dict(data.CALM, split_cu_flag=r.choice((0.2, 0.5, 0.8)), part_mode=r.choice((0.3, 0.6)), split_transform_flag=r.choice((0.2, 0.6)),
             cu_transquant_bypass_flag=0.15, sao_merge_flag=0.3, sao_offset_abs=0.5, coeff_abs_level_greater2_flag=0.3, pcm_flag=0.1,
             cu_skip_flag=m.choice((0.1, 0.3, 0.6)), pred_mode_flag=m.choice((0.05, 0.2)), merge_flag=m.choice((0.3, 0.6)), merge_idx=0.65,
             rqt_root_cbf=m.choice((0.3, 0.7)), inter_pred_idc=0.5, ref_idx=0.6)
    if r.random() < 0.3:
        o.update(cbf_luma=0.7, cbf_chroma=0.7, sig_coeff_flag=0.4)
    out, held, seen, before = [], {}, [], 0   # before: the order count of prevTid0Pic (8.3.1)
    wide = m.random() < 0.4   # pictures up to 120 from the last instead of 6
    for n in range(m.choice((2, 3, 3, 4, 5))):
        poc = 0
        if n:
            near = [q for q in range(max(0, max(seen) - 6), max(seen) + 5) if q not in seen and abs(q - before) < 120]
            if wide and m.random() < 0.7 or not near:
                near = [q for q in range(max(0, before - 120), before + 121) if q not in seen and abs(q - before) > 60]
            poc = m.choice(near)
        pic = Inter(tables, sps, pps, poc, before=before)
        header = None
        if n:
            header = Header(m, slices, pic, held, seen, m.choice((1, 1, 1, 0)))   # TRAIL_R, or TRAIL_N, which none refers to
            held = header.held
            pic.saw('picture', header.nal)
        more, said = data.coded_picture(r, x, tables, pic, sps, pps, o, header)
        units += more
        out.append((pic, said, pic.states()))
        seen.append(poc)
        if not n or header.nal:
            held, before = {**held, poc: (pic, False)}, poc
        while len(held) > 4:
            del held[m.choice(sorted(held))]
    return units, out, sps, pps


def stream_of(units):
    return b''.join(b'\0\0\0\1' + u[:2] + data.prevented(u[2:]) for u in units)


# ---------------------------------------------------------------------------
# HM
# ---------------------------------------------------------------------------
WORK = []


def work():
    if not WORK:
        slices = load('h265_slice_ref', 'h265_slice_ref.py')
        WORK.extend((slices.gate, slices, load('h265_refs_ref', 'h265_refs_ref.py'), pics.Tables()))
        os.makedirs(slices.gate.WORK, exist_ok=True)
    return WORK


def judged(hm, path):
    """(HM's words of each segment, HM's pictures [(PicOrderCntVal, slices that are no I slices, state, MD5s)])"""
    names = [path + '.bins', path + '.values', path + '.pics']
    code = subprocess.run([hm, '-b', path, '-d', '0'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                          env=dict(zip(('HM_DATA', 'HM_VALUES', 'HM_PICS'), names))).returncode
    read = []
    for n in names:
        if os.path.exists(n):
            with open(n, 'rb') as f:
                read.append(f.read())
            os.remove(n)
    if code or len(read) < 3:
        raise data.Unjudged('HM stopped with exit %d' % code)
    bins, values = data.split(read[0]), data.split(read[1])
    lines = [x.split() for x in read[2].decode().split('\n') if x]
    return [b + v[3:] for b, v in zip(bins, values)], [(int(a), int(b), int(c), d.split(',')) for a, b, c, d in lines]


def compared(made, words, theirs):
    """why the pictures made, [(Inter, [(address, bins, values)], states or None)], are not HM's, or None"""
    k = 0
    for n, (pic, segments, states) in enumerate(made):
        for address, bins, values in segments:
            if k >= len(words) or words[k][:2] != (pic.poc, address):
                return 'picture %d, POC %d, segment %d: HM has %s' % (n, pic.poc, address, words[k][:2] if k < len(words) else 'no more')
            for name, mine, hm in (('bins', bins, words[k][3]), ('values', values, words[k][4])):
                why = data.differ(mine, hm)
                if why:
                    return 'picture %d, POC %d, segment %d (type %d), %s: %s' % (n, pic.poc, address, words[k][2], name, why)
            k += 1
        if states is not None:
            hm = theirs[3 * n:3 * n + 3]
            if len(hm) < 3 or (hm[0][0], hm[0][1] > 0) != (pic.poc, pic.others > 0):   # (HM counts segments)
                return 'picture %d, POC %d: HM has %s' % (n, pic.poc, hm[:1])
            why = pics.held(states, hm)
            if why:
                return 'picture %d, POC %d: %s' % (n, pic.poc, why)
    return None


def random_one(seed, small=True):
    """(seed, why HM does not have what the port has, or None, luma samples, what the stream had)"""
    gate, slices, _, tables = work()
    try:
        units, made, _, _ = random_stream(seed, tables, slices, small)
    except Exception as e:
        return seed, '%s: %s at line %d' % (type(e).__name__, e, e.__traceback__.tb_next.tb_lineno), 0, set()
    path = os.path.join(gate.WORK, 'inter-%d-%d' % (seed, os.getpid()))
    with open(path, 'wb') as f:
        f.write(stream_of(units))
    try:
        words, theirs = judged(gate.HM, path)
    except data.Unjudged as e:
        return seed, str(e), 0, set()
    finally:
        os.remove(path)
    why = compared([(p, [(a, c.words, c.values) for a, c, *_ in said], states) for p, said, states in made], words, theirs)
    if why is None and (len(theirs) != 3 * len(made) or len(words) != sum(len(said) for _, said, _ in made)):
        why = 'HM has %d pictures of %d' % (len(theirs) // 3, len(made))
    return seed, why, sum(p.w * p.h for p, _, _ in made), set().union(*(p.seen | p.shown for p, _, _ in made))


def randoms(first, n):
    bad = samples = 0
    had = set()
    with pics.pool() as p:
        for seed, why, k, things in p.imap_unordered(random_one, range(first, first + n)):
            samples += k
            had |= things
            if why:
                bad += 1
                print('seed %d: %s' % (seed, why), flush=True)
    print('%d random streams, %d luma samples, %d things: %s' % (n, samples, len(had), '%d BAD' % bad if bad else 'all as HM has them'))
    return not bad


# ---------------------------------------------------------------------------
# Known answers for drishti's suites
# ---------------------------------------------------------------------------
# what the I slices' suites (h265_data_ref.py, h265_pic_ref.py) do not have, by the first word
OWN = {'mvd', 'mvd size', 'lists', 'ref index', 'merge', 'prediction', 'inter tree', 'fraction', 'weights', 'part', 'neighbour',
       'strength', 'skip', 'col', 'col of two', 'col scaled', 'col of another kind', 'clipped', 'inter_pred_idc', 'bottom right',
       'predictors', 'temporal', 'root', 'equal', 'four', 'vector', 'scaled', 'not scaled', 'one of two', 'combined, alike',
       'cu_skip_flag', 'pred_mode_flag', 'part_mode', 'merge_flag', 'merge_idx', 'ref_idx', 'mvp_flag', 'rqt_root_cbf',
       'abs_mvd_greater0_flag', 'abs_mvd_greater1_flag', 'inter qp', 'apart', 'vector from', 'between', 'told apart', 'delta_poc_msb_cycle_lt', 'picture'}


def small_one(seed):
    """(seed, the stream, what it has, how many segments, [sums over the bins, the values, the three states, the output])"""
    _, slices, _, tables = work()
    units, made, _, _ = random_stream(seed, tables, slices)
    mix, sums = pics.ps.mix, []
    for k in (0, 1):
        x = 7
        for _, said, _ in made:
            for address, c, *_ in said:
                x = mix(x, address)
                for w in (c.words, c.values)[k]:
                    x = mix(x, w)
        sums.append(x)
    md5 = {(p.poc, n): [int.from_bytes(hashlib.md5(b).digest()[:8], 'little') for b in state] for p, _, states in made
           for n, state in enumerate(states)}
    for n in range(3):
        x = 7
        for p, _, _ in made:
            for v in md5[p.poc, n]:
                x = mix(x, v)
        sums.append(x)
    def shown(made):   # (one sequence, every picture of which is output)
        x = 7
        for poc in sorted(p.poc for p, _, _ in made):
            x = mix(x, poc)
            for v in md5[poc, 2]:
                x = mix(x, v)
        return x
    sums += [shown(made), shown(made[:1] + made[2:]) if len(made) > 2 else 0]
    before = 0
    for p, _, _ in made[2:]:   # and without the second picture, when the order counts of the others stay (8.3.1)
        if abs(p.poc - before) >= p.header.most // 2:
            sums[-1] = 0
            break
        if made[1][0].poc in p.header.asked:
            sums[-1] = 1
            break
        before = p.poc if p.header.nal else before
    had = {t for p, _, _ in made for t in p.seen | p.shown if str(t[0]) in OWN}
    # that a set names it all the same as one the picture may refer to: so the stream shows that it is gone (8.3.2, NOTE 4)
    told = sums[-1] not in (0, 1) and any({**p.header.short, **p.header.long}.get(made[1][0].poc) for p, _, _ in made[2:])
    return seed, stream_of(units), had, len(made), [pics.ps.signed(v) for v in sums], told


MOVES = '''# tests/h265/moves.cyr — small random H.265 streams of an I picture and up to four pictures of I, P and B slices
# behind it, for tests/h265_mv.tcyr, tests/h265_inter.tcyr and the streaming decoder's suite and fuzzing (0.10.3).
# Made by `scripts/refs/h265_inter_ref.py suite %d`, unchanged: a port of the standard's text drew them, moved their
# blocks and made their pictures; HM reads each bin, each vector and makes each picture the same. They were chosen
# to have between them whatever P and B slices have in so many streams: each PartMode and size, merge candidates of
# every kind and what keeps one out, vectors predicted from each neighbour, scaled or not, temporal ones, long-term
# pictures, lists of 1 to 15 entries, each fraction, weights, each bS and why, intra units that may not look at
# inter ones, 8 to 10 bits. For each of the port's WRONG rules (h265_inter_ref.py) one has a block that the rule
# moves elsewhere.
#
# The including file has hx_add( hex ), which adds to a stream, and kat_moves( seed, pictures, bins, values,
# constructed, deblocked, offset, output, without ), which takes the stream so far: sums over its slices' bins, over
# what they come to with every vector, over the hashes of its pictures' components in each state, in decoding order,
# and over the last again with their order counts, in output order. without: that last sum when the second picture
# never came; 1 when a later slice has it in a list, which is H265_ERR_MISSING_REF; 0 when it is not asked, for
# there is no third or the order counts behind it would be others. moves_told( seed ): that no list has it and a
# reference picture set does, which shows that it is missing.'''


def suite(n):
    work()
    with pics.pool() as p:
        found = p.map(small_one, range(1, n + 1), chunksize=8)
        want = set().union(*(f[2] for f in found))
        for wrong in WRONG:
            if ('told apart', wrong) not in want:
                raise SystemExit('no stream goes wrong by: ' + wrong)
        left, chosen = set(want), []
        while left:
            best = max(found, key=lambda f: (len(f[2] & left) / (len(f[1]) + 60), -f[0]))
            chosen.append(best)
            left -= best[2]
        chosen.sort()
        bad = [r for r in p.map(random_one, [f[0] for f in chosen]) if r[1]]
    if bad:   # (each is what HM makes of it, or there is no suite)
        raise SystemExit([r[:2] for r in bad])
    print(MOVES % n)
    for i, (seed, stream, _, k, sums, _) in enumerate(chosen):
        if i % 40 == 0:
            print('%sfn moves_%d(): i64 {' % ('    return 0;\n}\n' if i else '', i // 40))
        h = stream.hex()
        for a in range(0, len(h), 100):
            print('    hx_add("%s");' % h[a:a + 100])
        print('    kat_moves(%d, %d, %d, %d,\n      %d, %d, %d, %d, %d);' % (seed, k, *sums))
    print('    return 0;\n}\nfn moves_first(): i64 { return moves_0(); }   # some of them\nfn moves_all(): i64 {')
    for k in range((len(chosen) + 39) // 40):
        print('    moves_%d();' % k)
    print('    return %d;   # how many\n}' % len(chosen))
    print('fn moves_told(seed): i64 { return %s; }' % ' || '.join('(seed == %d)' % f[0] for f in chosen if f[5]))
    print('%d streams have %d things; %d streams, %d bytes' % (n, len(want), len(chosen), sum(len(c[1]) for c in chosen)), file=sys.stderr)


def kernels():
    """blocks predicted from drawn pictures of 40 x 36 samples (h265_mc_unit): from one or two, with weights or without"""
    seed = 1000
    for depth in ((8, 8), (9, 9), (10, 10), (8, 10)):
        for uses in (1, 2, 3):
            for weigh in (0, 1):
                for rough in (0, 1):   # samples that wander, or that are 0 or all ones: what a filter's ends are for
                    seed += 1
                    r, x = pics.Draw(seed), 7
                    ref = []
                    for _ in range(2):
                        ref.append([])
                        for c in range(3):
                            k, d = int(c > 0), depth[c > 0]
                            ref[-1].append([])
                            for _ in range(36 >> k):
                                row = pics.field(r, d, 1 << (d - 3), 40 >> k)
                                ref[-1][-1].append([((1 << d) - 1) * (v >> (d - 1)) for v in row] if rough else row)
                    for turn in range(64):
                        w, h = 4 * (1 + r(8)), 4 * (1 + r(8))
                        px, py = 4 * r(11 - w // 4), 4 * r(10 - h // 4)
                        v = [(r(400) - 200, r(400) - 200) if r(4) else (r(65536) - 32768, r(65536) - 32768) for _ in range(2)]
                        if turn < 16:
                            v = [(4 * r(5) + (turn & 3), 4 * r(5) + (turn >> 2)) for _ in range(2)]
                        table = [r(8), r(8)] + [[r(256) - 128 + (1 << r(8)), r(256) - 128] for _ in range(6)]
                        for c in range(3):
                            k, d, both = int(c > 0), depth[c > 0], []
                            for i in (0, 1):
                                if uses >> i & 1:
                                    f = 2 + k
                                    both.append((i, interpolated(ref[i][c], (px >> k) + (v[i][0] >> f), (py >> k) + (v[i][1] >> f), w >> k, h >> k,
                                                                 v[i][0] & ((1 << f) - 1), v[i][1] & ((1 << f) - 1), d, CHROMA if k else LUMA)))
                            x = pics.ps.mix(x, pics.summed(weighted(both, w >> k, h >> k, d, weigh and (
                                table[k], [(table[2 + c + 3 * i][0], table[2 + c + 3 * i][1] << (d - 8)) for i, _ in both]))) & 0xFFFFFFFF)
                    print('    kat_unit(%d, %d, %d, %d, %d, %d, %d);' % (seed, *depth, uses, weigh, rough, pics.ps.signed(x)))
    print('    # h265_mv_from, h265_mv_kept: vectors to pictures as far away as -128..127 and further')
    r, x = pics.Draw(78), 7
    for near in (1, 126, 127, 128, 129, 300, -1, -127, -128, -129, -130, -400):
        for far in (2, 126, 127, 128, 200, 5000, -3, -127, -128, -129, -7000):
            v = r(4000) - 2000, r(4000) - 2000
            s = scaled(v, far, near) if far != near else v
            x = pics.ps.mix(x, (s[0] & 0xFFFF) | (s[1] & 0xFFFF) << 16)
    print('    kat_far(%d);' % pics.ps.signed(x))
    print('    # h265_mv_scaled: sums over many vectors at every distance')
    x = 7
    r = pics.Draw(77)
    for td in list(range(-128, 0)) + list(range(1, 128)):
        for _ in range(12):
            tb = r(256) - 128
            v = r(65536) - 32768, r(65536) - 32768
            s = scaled(v, td, tb) if td != tb else v
            x = pics.ps.mix(x, (s[0] & 0xFFFF) | (s[1] & 0xFFFF) << 16)
    print('    kat_scaled(%d);' % pics.ps.signed(x))


# ---------------------------------------------------------------------------
# The conformance streams
# ---------------------------------------------------------------------------
class Sequence:
    """a stream's pictures, made one after another. header: a NAL unit's elements as HM reads them"""

    def __init__(self, tables, slices, refs):
        self.tables, self.slices, self.refs = tables, slices, refs.Refs(slices)
        self.pics, self.now, self.done = {}, None, []   # by PicOrderCntVal; the one at hand; those that are whole

    def close(self):
        if self.now:
            pic, segments = self.now
            self.done.append((pic, segments, pic.states()))
            self.pics[pic.poc] = pic
        self.now = None

    def unit(self, t, tid, x, rbsp, begin):
        if x.get('first_slice_segment_in_pic_flag'):
            self.close()
        lines = self.refs.unit(t, tid, x)
        if not lines or self.refs.drop:
            return
        pps, (sps, _) = self.refs.now
        lists = []
        for line in lines:
            if line.startswith('# pic '):
                poc = int(line.split()[2])
                self.pics = {q: p for q, p in self.pics.items() if q in self.refs.dpb}
                self.now = Inter(self.tables, sps, pps, poc), []
            elif line.startswith('# lists'):
                for w in line.split()[2:]:
                    if w in ('l0', 'l1'):
                        lists.append([])
                    else:
                        if w == '-':
                            raise data.Bad('a picture that is not there')
                        lists[-1].append(Ref(self.pics[int(w)], int(w), self.refs.dpb[int(w)] == 'long'))
        pic, segments = self.now
        if not x.get('dependent_slice_segment_flag'):
            self.own = x
            weights = None
            if 'luma_log2_weight_denom' in [n for n, _ in x.e]:
                dy = x.get('luma_log2_weight_denom')
                dc = dy + x.get('delta_chroma_log2_weight_denom')
                weights = [self.slices.weights(x, i, len(one), dy, dc) if one else [] for i, one in enumerate(lists)] + [dy, dc]
            pic.begin_slice(x.get('slice_segment_address'), x, *((lists, weights) if lists else ()))
        own, r = self.own, data.Reader(self.tables, rbsp[begin:])
        pic.segment(r, x.get('slice_segment_address'), own.get('slice_segment_address'), x.get('dependent_slice_segment_flag'),
                    26 + pps.get('init_qp_minus26') + own.get('slice_qp_delta'), own.get('slice_sao_luma_flag'), own.get('slice_sao_chroma_flag'))
        segments.append((x.get('slice_segment_address'), r.words, r.values))


def check_one(args):
    name, most = args
    try:
        return checked(name, most)
    except Exception as e:
        t = e.__traceback__
        while t.tb_next:
            t = t.tb_next
        return name, '%s: %s at %s:%d' % (type(e).__name__, e, os.path.basename(t.tb_frame.f_code.co_filename), t.tb_lineno), 0, set()


def checked(name, most):
    gate, slices, refs, tables = work()
    v = next(v for v in gate.manifest() if v.name == name)
    stream, why = v.stream()
    if stream is None:
        raise data.Unjudged(why)
    read, why = gate.hm_units(v, stream)
    if read is None:
        raise data.Unjudged(why)
    read = iter([u[1] for u in gate.hm_kinds(read) if u[0] in ('SPS', 'PPS', 'slice')])
    seq = Sequence(tables, slices, refs)
    for u in gate.raw_units(stream):
        t, tid, e = (u[0] >> 1) & 63, (u[1] & 7) - 1, []
        if gate.kind(t) in ('SPS', 'PPS', 'slice'):
            e = next(read)
        seq.unit(t, tid, slices.Unit([(0, n, w) for n, _, w in e]), re.sub(b'\0\0\3', b'\0\0', u[2:]), (sum(k for _, k, _ in e) + 8) // 8)
        if len(seq.done) >= most:
            break
    else:
        seq.close()
    path = os.path.join(gate.WORK, 'inter-' + name)
    with open(path, 'wb') as f:
        f.write(stream)
    try:
        words, theirs = judged(gate.HM, path)
    finally:
        os.remove(path)
    return name, compared(seq.done[:most], words, theirs), len(seq.done[:most]), set().union(*(p.seen | p.shown for p, _, _ in seq.done[:most]))


def check(pattern, most):
    gate = work()[0]
    todo = [v.name for v in gate.manifest() if re.search(pattern, v.name)]
    bad = n = 0
    had = set()
    with pics.pool() as p:
        for name, why, k, things in p.imap_unordered(check_one, [(x, most) for x in todo]):
            n, had, bad = n + k, had | things, bad + bool(why)
            print('%s: %s' % (name, why or '%d pictures' % k), flush=True)
    print('%d streams, %d pictures, %d things: %s' % (len(todo), n, len(had), '%d BAD' % bad if bad else 'all as HM has them'))
    return not bad and bool(todo)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['check'] and len(a) in (2, 3):
        sys.exit(0 if check(a[1], int((a + [4])[2])) else 1)
    if a[:1] == ['suite'] and len(a) == 2:
        suite(int(a[1]))
        sys.exit(0)
    if a == ['kernels']:
        kernels()
        sys.exit(0)
    if a[:1] == ['random'] and len(a) == 3:
        sys.exit(0 if randoms(int(a[1]), int(a[2])) else 1)
    if a[:1] == ['write'] and len(a) == 3:
        _, s_, _, t_ = work()
        with open(a[2], 'wb') as out_:
            out_.write(stream_of(random_stream(int(a[1]), t_, s_)[0]))
        sys.exit(0)
    raise SystemExit(__doc__)
