#!/usr/bin/env -S python3 -P
"""H.265's intra pictures, spec-literal (ITU-T H.265 (V11) (01/2026): 8.4.4, 8.6, 8.7), for drishti's known answers
(0.10.2): the samples as they are constructed, after the deblocking filter, and after the sample adaptive offset. The
tables are read out of the standard's text, the processes written from its clauses, each under its number; nothing comes
from HM, from another decoder or from drishti's sources. The parse is scripts/refs/h265_data_ref.py's, over which this one
hangs what the clauses make of the elements.

  h265_pic_ref.py tables              the tables as src/h265_itx.cyr, src/h265_intra.cyr, src/h265_recon.cyr and
                                      src/h265_deblock.cyr have them, shown to be the standard's
  h265_pic_ref.py random FIRST N      N random streams of FIRST's seed and on, of one picture each, with scaling lists,
                                      deblocking offsets and slices' own chroma QPs: HM's picture in each of its three
                                      states (scripts/refs/h265_hm.py, HM_PICS) is the port's
  h265_pic_ref.py check [REGEX [N]]   the same for the first N pictures of I slices (1) of each conformance stream whose
                                      pictures have at most 416x240 samples
  h265_pic_ref.py write SEED OUT      the random stream of a seed
  h265_pic_ref.py kernels             sums over what the processes make of random blocks, for tests/h265_recon.tcyr
  h265_pic_ref.py suite N             of N small random streams as few as have all that any of them has, for
                                      tests/h265/pictures.cyr: each with a sum over its picture in each state
"""
import array
import hashlib
import importlib.util
import multiprocessing
import os
import random
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def load(name, *path):
    if name in sys.modules:
        return sys.modules[name]
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = importlib.util.module_from_spec(sp)
    sys.modules[name] = m
    sp.loader.exec_module(m)
    return m


data = load('h265_data_ref', 'scripts', 'refs', 'h265_data_ref.py')
ps = load('h265_ps_ref', 'scripts', 'refs', 'h265_ps_ref.py')
STATES = ('constructed', 'deblocked', 'offset')


# ---------------------------------------------------------------------------
# The tables of clause 8, out of the text
# ---------------------------------------------------------------------------
def number(x):
    return int(x.replace('−', '-').replace(' ', ''))


def between(lines, title, end):
    at = [i for i, x in enumerate(lines) if re.match(title, x) and '....' not in x][-1]
    for n, x in enumerate(lines[at + 1:]):
        if re.match(end, x):
            return lines[at + 1:at + 1 + n]
    raise SystemExit('no end of ' + title)


def rows_of(lines, *names):
    """a table's rows, told by their first cell, a cell a line: {name: [the cells behind it, over all the table's parts]}"""
    out, row = {n: [] for n in names}, None
    for x in lines:
        if x in out:
            row = out[x]
        elif row is not None and x:
            row.append(x)
    return out


def matrix(lines, title, size):
    out = []
    at = [i for i, x in enumerate(lines) if re.match(title, x)][0]
    for x in lines[at + 1:]:
        m = re.fullmatch(r'\{ ?(.*\d)\}', x)
        if m:
            out.append([number(v) for v in m.group(1).split()])
        if len(out) == size:
            return out


class Tables(data.Tables):
    def __init__(self):
        super().__init__()
        lines = data.spec_lines()
        t = rows_of(between(lines, 'Table 8-5 – ', 'Table 8-6 further'), 'predModeIntra', 'intraPredAngle')
        self.angle = {int(m): number(v) for m, v in zip(t['predModeIntra'], t['intraPredAngle']) if v != '-'}
        t = rows_of(between(lines, 'Table 8-6 – ', 'The variable disableIntraBoundaryFilter'), 'predModeIntra', 'invAngle')
        self.inv_angle = {int(m): number(v) for m, v in zip(t['predModeIntra'], t['invAngle']) if v != '-'}
        assert sorted(self.angle) == list(range(2, 35)) and sorted(self.inv_angle) == list(range(11, 26))
        left, right = matrix(lines, r'transMatrixCol0to15 =', 32), matrix(lines, r'transMatrixCol16to31 =', 32)
        # as printed: a row for each n, m along it (8-319), (8-321): transMatrix[ m ][ n ] is dct[ n ][ m ]
        self.dct = [a + b for a, b in zip(left, right)]
        self.dst = matrix(lines, r'transMatrix = *$', 4)
        assert [len(x) for x in self.dct] == [32] * 32 and [len(x) for x in self.dst] == [4] * 4
        t = rows_of(between(lines, 'Table 8-10 – ', r'8\.6\.2'), 'qPi', 'QpC')
        assert t['qPi'][0] == '< 30' and t['QpC'][0] == '= qPi' and t['QpC'][-1] == '= qPi − 6' and t['qPi'][-1] == '> 43'
        self.qpc = {int(a): int(b) for a, b in zip(t['qPi'][1:-1], t['QpC'][1:-1])}
        assert sorted(self.qpc) == list(range(30, 44))
        t = rows_of(between(lines, 'Table 8-12 – ', r'8\.7\.2\.5\.4'), 'Q', 'β′', 'tC′')
        q = [int(v) for v in t['Q']]
        assert q == list(range(54))
        self.beta = [int(v) for v in t['β′'] if v != '-']
        self.tc = [int(v) for v in t['tC′']]
        assert len(self.beta) == 52 and len(self.tc) == 54
        t = rows_of(between(lines, 'Table 8-13 – ', '9'), 'hPos[ 0 ]', 'hPos[ 1 ]', 'vPos[ 0 ]', 'vPos[ 1 ]')
        self.pos = {c: [(number(t['hPos[ %d ]' % k][c]), number(t['vPos[ %d ]' % k][c])) for k in (0, 1)] for c in range(4)}


def clip3(lo, hi, x):
    return max(lo, min(hi, x))


def sign(x):
    return (x > 0) - (x < 0)


# ---------------------------------------------------------------------------
# 8.4.4.2: intra sample prediction. p: {( x, y ): the sample, or None where it is not available for intra prediction}
# ---------------------------------------------------------------------------
def substituted(p, n, depth):   # 8.4.4.2.2
    order = [(-1, y) for y in range(2 * n - 1, -2, -1)] + [(x, -1) for x in range(2 * n)]
    if all(p[at] is None for at in order):
        return {at: 1 << (depth - 1) for at in order}
    p = dict(p)
    if p[order[0]] is None:
        p[order[0]] = next(p[at] for at in order if p[at] is not None)
    for before, at in zip(order, order[1:]):
        if p[at] is None:
            p[at] = p[before]
    return p


def filtered(p, n, mode, c_idx, strong, depth):   # 8.4.4.2.3; also what was done
    if mode == 1 or n == 4:
        return p, 'none'
    if min(abs(mode - 26), abs(mode - 10)) <= {8: 7, 16: 1, 32: 0}[n]:
        return p, 'none'
    f = {(-1, -1): p[-1, -1], (-1, 2 * n - 1): p[-1, 2 * n - 1], (2 * n - 1, -1): p[2 * n - 1, -1]}
    near = [abs(p[-1, -1] + p[2 * n - 1, -1] - 2 * p[n - 1, -1]), abs(p[-1, -1] + p[-1, 2 * n - 1] - 2 * p[-1, n - 1])]
    limit = 1 << (depth - 5)
    if strong and c_idx == 0 and n == 32 and near[0] < limit and near[1] < limit:
        for i in range(63):   # (8-37), (8-39)
            f[-1, i] = ((63 - i) * p[-1, -1] + (i + 1) * p[-1, 63] + 32) >> 6
            f[i, -1] = ((63 - i) * p[-1, -1] + (i + 1) * p[63, -1] + 32) >> 6
        return f, 'strong'
    f[-1, -1] = (p[-1, 0] + 2 * p[-1, -1] + p[0, -1] + 2) >> 2   # (8-41)
    for i in range(2 * n - 1):   # (8-42), (8-44)
        f[-1, i] = (p[-1, i + 1] + 2 * p[-1, i] + p[-1, i - 1] + 2) >> 2
        f[i, -1] = (p[i - 1, -1] + 2 * p[i, -1] + p[i + 1, -1] + 2) >> 2
    return f, 'weak' + (' (%s, %s)' % (near[0] < limit, near[1] < limit) if strong and c_idx == 0 and n == 32 else '')


def predicted(t, p, n, mode, c_idx, depth):
    """predSamples as rows: [ y ][ x ]"""
    log2 = n.bit_length() - 1
    if mode == 0:   # (8-46)
        return [[((n - 1 - x) * p[-1, y] + (x + 1) * p[n, -1] + (n - 1 - y) * p[x, -1] + (y + 1) * p[-1, n] + n) >> (log2 + 1)
                 for x in range(n)] for y in range(n)]
    if mode == 1:   # (8-47)
        dc = (sum(p[x, -1] for x in range(n)) + sum(p[-1, y] for y in range(n)) + n) >> (log2 + 1)
        out = [[dc] * n for _ in range(n)]
        if c_idx == 0 and n < 32:
            for i in range(1, n):   # (8-49), (8-50)
                out[0][i] = (p[i, -1] + 3 * dc + 2) >> 2
                out[i][0] = (p[-1, i] + 3 * dc + 2) >> 2
            out[0][0] = (p[-1, 0] + 2 * dc + p[0, -1] + 2) >> 2
        return out
    angle, upright = t.angle[mode], mode >= 18   # 8.4.4.2.6
    # along: the side the reference array is of; across: the other one
    along = (lambda i: p[i, -1]) if upright else (lambda i: p[-1, i])
    across = (lambda i: p[-1, i]) if upright else (lambda i: p[i, -1])
    ref = {x: along(-1 + x) for x in range(n + 1)}
    if angle < 0:
        if (n * angle) >> 5 < -1:
            for x in range(-1, ((n * angle) >> 5) - 1, -1):
                ref[x] = across(-1 + ((x * t.inv_angle[mode] + 128) >> 8))
    else:
        for x in range(n + 1, 2 * n + 1):
            ref[x] = along(-1 + x)
    out = [[0] * n for _ in range(n)]
    for i in range(n):   # y where upright, else x
        idx, fact = ((i + 1) * angle) >> 5, ((i + 1) * angle) & 31
        for j in range(n):
            v = ((32 - fact) * ref[j + idx + 1] + fact * ref[j + idx + 2] + 16) >> 5 if fact else ref[j + idx + 1]
            if upright:
                out[i][j] = v
            else:
                out[j][i] = v
    if mode in (10, 26) and c_idx == 0 and n < 32:   # (8-60), (8-68)
        for i in range(n):
            v = clip3(0, (1 << depth) - 1, along(0) + ((across(i) - p[-1, -1]) >> 1))
            if upright:
                out[i][0] = v
            else:
                out[0][i] = v
    return out


# ---------------------------------------------------------------------------
# 8.6.2 to 8.6.4: the residual samples of a block. level: {( yC, xC ): TransCoeffLevel}
# ---------------------------------------------------------------------------
LEVEL_SCALE = (40, 45, 51, 57, 64, 72)
LOW, HIGH = -(1 << 15), (1 << 15) - 1


def scaled(level, n, qp, depth, factor):   # 8.6.3
    shift = depth + (n.bit_length() - 1) + 10 - 15
    d = [[0] * n for _ in range(n)]
    for (y, x), v in level.items():
        m = factor[y][x] if factor else 16
        d[y][x] = clip3(LOW, HIGH, (((v * m * LEVEL_SCALE[qp % 6]) << (qp // 6)) + (1 << (shift - 1))) >> shift)
    return d


def transformed(m, x):   # 8.6.4.2: (8-315), (8-317): m[ j ] the coefficients of the j-th input, for a size whose rows of transMatrix they are
    y = [0] * len(x)
    for j, v in enumerate(x):
        if v:
            y = [a + v * b for a, b in zip(y, m[j])]
    return y


def residual(t, level, n, qp, depth, factor, skip, bypass, dst):
    """r, as rows"""
    if bypass:
        r = [[0] * n for _ in range(n)]
        for (y, x), v in level.items():
            r[y][x] = v
        return r
    d = scaled(level, n, qp, depth, factor)
    if skip:
        r = [[v << (5 + n.bit_length() - 1) for v in row] for row in d]   # (8-298)
    else:
        m = t.dst if dst else [row[:n] for row in t.dct[::32 // n]]   # (8-317): transMatrix[ i ][ j * 32 / nTbS ]
        g = [[clip3(LOW, HIGH, (v + 64) >> 7) for v in transformed(m, column)] for column in zip(*d)]   # (8-314), by columns
        r = [transformed(m, row) for row in zip(*g)]
    shift = 20 - depth
    return [[(v + (1 << (shift - 1))) >> shift for v in row] for row in r]   # (8-299)


def scaling_factors(lists, dc):   # (7-44) to (7-49), as rows, for matrixId 0 to 5
    out = {}
    for size in range(4):
        n, k = 4 << size, max(0, size - 1)   # (each value of an 8x8 list stands for 1 << k samples a side)
        scan = data.SCAN[2, 0] if size == 0 else data.SCAN[3, 0]
        for m in range(6):
            f = [[0] * n for _ in range(n)]
            for i, (x, y) in enumerate(scan):
                for j in range(1 << k):
                    for i2 in range(1 << k):
                        f[(y << k) + j][(x << k) + i2] = lists[size][m][i]
            if size > 1:
                f[0][0] = dc[size - 2][m]
            out[size, m] = f
    return out


# ---------------------------------------------------------------------------
# 8.7.2.5.3 to 8.7.2.5.8: an edge of four samples. s( i, k ): the sample i across the edge (q0 at 0, p0 at -1) and k along it
# ---------------------------------------------------------------------------
def luma_decisions(s, beta, tc):   # 8.7.2.5.3
    dp = [abs(s(-3, k) - 2 * s(-2, k) + s(-1, k)) for k in (0, 3)]
    dq = [abs(s(2, k) - 2 * s(1, k) + s(0, k)) for k in (0, 3)]
    if sum(dp) + sum(dq) >= beta:
        return 0, 0, 0
    strong = all(2 * (dp[i] + dq[i]) < (beta >> 2) and abs(s(-4, k) - s(-1, k)) + abs(s(0, k) - s(3, k)) < (beta >> 3)
                 and abs(s(-1, k) - s(0, k)) < (5 * tc + 1) >> 1 for i, k in enumerate((0, 3)))   # 8.7.2.5.6
    side = (beta + (beta >> 1)) >> 3
    return 2 if strong else 1, int(sum(dp) < side), int(sum(dq) < side)


def luma_sample(p, q, de, dep, deq, tc, top):   # 8.7.2.5.7: (p', q'), as many as are filtered
    p0, p1, p2, p3 = p
    q0, q1, q2, q3 = q
    if de == 2:
        return ([clip3(p0 - 2 * tc, p0 + 2 * tc, (p2 + 2 * p1 + 2 * p0 + 2 * q0 + q1 + 4) >> 3),
                 clip3(p1 - 2 * tc, p1 + 2 * tc, (p2 + p1 + p0 + q0 + 2) >> 2),
                 clip3(p2 - 2 * tc, p2 + 2 * tc, (2 * p3 + 3 * p2 + p1 + p0 + q0 + 4) >> 3)],
                [clip3(q0 - 2 * tc, q0 + 2 * tc, (p1 + 2 * p0 + 2 * q0 + 2 * q1 + q2 + 4) >> 3),
                 clip3(q1 - 2 * tc, q1 + 2 * tc, (p0 + q0 + q1 + q2 + 2) >> 2),
                 clip3(q2 - 2 * tc, q2 + 2 * tc, (p0 + q0 + q1 + 3 * q2 + 2 * q3 + 4) >> 3)])
    d = (9 * (q0 - p0) - 3 * (q1 - p1) + 8) >> 4   # (8-395)
    if abs(d) >= tc * 10:
        return [], []
    d = clip3(-tc, tc, d)
    a, b = [clip3(0, top, p0 + d)], [clip3(0, top, q0 - d)]
    if dep:
        a.append(clip3(0, top, p1 + clip3(-(tc >> 1), tc >> 1, (((p2 + p0 + 1) >> 1) - p1 + d) >> 1)))
    if deq:
        b.append(clip3(0, top, q1 + clip3(-(tc >> 1), tc >> 1, (((q2 + q0 + 1) >> 1) - q1 - d) >> 1)))
    return a, b


# ---------------------------------------------------------------------------
# A picture that is decoded as it is parsed
# ---------------------------------------------------------------------------
class Decoded(data.Picture):
    def __init__(self, tables, sps, pps):
        super().__init__(tables, sps, pps)
        self.s = [[[0] * (self.w >> k) for _ in range(self.h >> k)] for k in (0, 1, 1)]   # SL, SCb, SCr: [ yy ][ x ]
        self.zs_of, self.heads, self.cus, self.lossless = {}, {}, [], [0] * len(self.is_pcm)
        self.blocks, self.shown = {}, set()   # shown: what the picture had, for the choice of a suite's streams
        self.factors = None
        if sps.get('scaling_list_enabled_flag'):   # 7.4.5: the PPS's, the SPS's, or Tables 7-5 and 7-6
            of = pps if pps.get('pps_scaling_list_data_present_flag') else sps
            lists = [(0, n, v) for n, v in of.e] if of.get('scaling_list_pred_mode_flag', None) is not None else None
            if lists is None:   # (as if each were predicted from the default)
                lists = [(0, n, 0) for size in range(4) for _ in range(6 if size < 3 else 2)
                         for n in ('scaling_list_pred_mode_flag', 'scaling_list_pred_matrix_id_delta')]
            self.factors = scaling_factors(*ps.scaling_lists(lists))
            self.show('scaling', of is pps, of.get('scaling_list_pred_mode_flag', None) is None)

    def show(self, *what):
        self.shown.add(what)

    def zs(self, x, y):   # (kept: each is asked for often)
        at = x >> 2, y >> 2
        if at not in self.zs_of:
            self.zs_of[at] = super().zs(x, y)
        return self.zs_of[at]

    def begin_slice(self, address, h):
        super().begin_slice(address, h)
        g, p = h.get, self.pps.get
        off = g('slice_deblocking_filter_disabled_flag', p('pps_deblocking_filter_disabled_flag'))
        self.heads[address] = dict(
            qp=(0, p('pps_cb_qp_offset') + g('slice_cb_qp_offset'), p('pps_cr_qp_offset') + g('slice_cr_qp_offset')), off=off,
            beta=g('slice_beta_offset_div2', p('pps_beta_offset_div2')), tc=g('slice_tc_offset_div2', p('pps_tc_offset_div2')),
            across=g('slice_loop_filter_across_slices_enabled_flag', p('pps_loop_filter_across_slices_enabled_flag')))
        if self.sps.get('pcm_loop_filter_disabled_flag') or self.sps.get('sample_adaptive_offset_enabled_flag'):
            self.show('slice', off)

    # -- what the parse calls ------------------------------------------------
    def unit(self, x0, y0, log2, depth):
        self.cus.append((x0, y0, log2, []))
        super().unit(x0, y0, log2, depth)
        self.fill(self.lossless, x0, y0, 1 << log2, self.bypass)
        if self.is_pcm[(y0 >> 2) * self.w4 + (x0 >> 2)]:   # (8-12), (8-18), (8-19)
            n = 1 << log2
            luma, chroma = self.samples
            for c, q in enumerate((luma, chroma[:n * n // 4], chroma[n * n // 4:])):
                k, m = min(c, 1), n >> min(c, 1)
                for i, v in enumerate(q):
                    self.s[c][(y0 >> k) + i // m][(x0 >> k) + i % m] = v << (self.depth[k] - self.pcm_depth[k])

    def residual(self, x0, y0, log2, c_idx):
        super().residual(x0, y0, log2, c_idx)
        self.blocks[c_idx] = self.block

    def transform_unit(self, x0, y0, xb, yb, log2, luma, blk, cb, cr):
        self.blocks = {}
        super().transform_unit(x0, y0, xb, yb, log2, luma, blk, cb, cr)
        self.cus[-1][3].append((x0, y0, log2))
        self.block_made(x0, y0, log2, 0, self.mode_y[(y0 >> 2) * self.w4 + (x0 >> 2)])
        if log2 > 2 or blk == 3:
            if log2 == 2:
                x0, y0, log2 = xb, yb, 3
            for c in (1, 2):
                self.block_made(x0 // 2, y0 // 2, log2 - 1, c, self.intra and self.mode_c)

    def block_made(self, xt, yt, log2, c_idx, mode):   # (h265_inter_ref.py has the blocks of inter coding units)
        self.intra_block(xt, yt, log2, c_idx, mode)

    # -- 8.4.4.1, for a block that is not split -------------------------------
    def intra_block(self, xt, yt, log2, c_idx, mode):
        n, k, depth = 1 << log2, int(c_idx > 0), self.depth[c_idx > 0]
        s, p = self.s[c_idx], {}
        xy, yy = xt << k, yt << k
        constrained = self.pps.get('constrained_intra_pred_flag')
        for x, y in [(-1, y) for y in range(-1, 2 * n)] + [(x, -1) for x in range(2 * n)]:   # 8.4.4.2.1
            xn, yn = xt + x, yt + y
            p[x, y] = s[yn][xn] if self.available(xy, yy, xn << k, yn << k) and not (
                constrained and self.is_inter[(yn << k >> 2) * self.w4 + (xn << k >> 2)]) else None
        if constrained and any(self.is_inter):   # of each side: whether all, some or none of its samples count
            for side, at in (('below', [(-1, y) for y in range(n, 2 * n)]), ('left', [(-1, y) for y in range(n)]), ('corner', [(-1, -1)]),
                             ('above', [(x, -1) for x in range(n)]), ('right', [(x, -1) for x in range(n, 2 * n)])):
                there = [p[a] is not None for a in at]
                cut = [self.available(xy, yy, (xt + x) << k, (yt + y) << k) for x, y in at]   # (what would without the flag)
                self.show('apart', log2, k, side, sum(there) and (2 if all(there) else 1), sum(cut) and (2 if all(cut) else 1),
                          there[0], there[-1])
        there = [p[a] is not None for a in ((-1, 2 * n - 1), (-1, n), (-1, 0), (-1, -1), (0, -1), (n, -1), (2 * n - 1, -1))]
        self.show('neighbours', log2, k, tuple(there))
        p = substituted(p, n, depth)
        did = 'none'
        if c_idx == 0:
            p, did = filtered(p, n, mode, c_idx, self.sps.get('strong_intra_smoothing_enabled_flag'), depth)
        self.show('intra', log2, k, mode, did)
        self.constructed(xt, yt, log2, c_idx, predicted(self.t, p, n, mode, c_idx, depth))

    def constructed(self, xt, yt, log2, c_idx, pred):   # 8.6.2 and 8.6.7: the residual samples added to the predicted ones
        n, k, depth, s = 1 << log2, int(c_idx > 0), self.depth[c_idx > 0], self.s[c_idx]
        xy, yy = xt << k, yt << k
        res = None
        if c_idx in self.blocks:
            skip, level = self.blocks[c_idx]
            qp = self.qp_y[(yy >> 2) * self.w4 + (xy >> 2)]   # 8.6.1: (8-284) to (8-290)
            if c_idx:
                qp = clip3(-6 * (depth - 8), 57, qp + self.heads[self.addr]['qp'][c_idx])
                qp = qp if qp < 30 else qp - 6 if qp > 43 else self.t.qpc[qp]
            qp += 6 * (depth - 8)
            res = residual(self.t, level, n, qp, depth, self.factors and self.factors[log2 - 2, c_idx + 3 * (not self.intra)], skip, self.bypass,
                           self.intra and n == 4 and c_idx == 0)
            self.show('residual', log2, k, skip, self.bypass, 'dc' if set(level) == {(0, 0)} else 'more')
            self.show('qP', c_idx, qp)
        for y in range(n):   # 8.6.7
            row = s[yt + y]
            for x in range(n):
                v = pred[y][x] + (res[y][x] if res is not None else 0)
                row[xt + x] = clip3(0, (1 << depth) - 1, v)

    # -- 8.7.2 ----------------------------------------------------------------
    def slice_at(self, x, y):
        return self.slice_addr[(y >> self.ctb) * self.wc + (x >> self.ctb)]

    def tile_at(self, x, y):
        return self.tile[self.rs_to_ts[(y >> self.ctb) * self.wc + (x >> self.ctb)]]

    def tile_place(self, x, y):
        return divmod(self.tile_at(x, y), self.pps.get('num_tile_columns_minus1') + 1)[::-1]

    def unfiltered(self, x, y):   # a sample of the luma location ( x, y ) that no in-loop filter changes
        at = (y >> 2) * self.w4 + (x >> 2)
        return self.lossless[at] or (self.is_pcm[at] and self.sps.get('pcm_loop_filter_disabled_flag'))

    def deblock(self):
        for hor in (0, 1):
            for x0, y0, log2, tus in self.cus:
                head = self.heads[self.slice_at(x0, y0)]
                if head['off']:
                    continue
                xn, yn = (x0, y0 - 1) if hor else (x0 - 1, y0)
                edge = 1   # filterLeftCbEdgeFlag, filterTopCbEdgeFlag
                if xn < 0 or yn < 0:
                    edge = 0
                else:
                    tiles, slices = self.tile_at(xn, yn) != self.tile_at(x0, y0), self.slice_at(xn, yn) != self.slice_at(x0, y0)
                    if tiles and not self.pps.get('loop_filter_across_tiles_enabled_flag', 1):
                        edge = 0
                    if slices and not head['across']:
                        edge = 0
                    if tiles or slices:
                        self.show('border', hor, tiles, slices, edge, self.heads[self.slice_at(xn, yn)]['off'])
                flags = set()   # edgeFlags, for each four samples along the edges: where on the edge they begin
                for x, y, log2t in tus or [(x0, y0, log2)]:
                    if (y == y0 if hor else x == x0) and not edge:
                        continue
                    for i in range(0, 1 << log2t, 4):
                        flags.add((x + i, y) if hor else (x, y + i))
                for x, y in sorted(flags | self.prediction_edges(x0, y0, log2, hor), key=lambda a: a[::-1] if hor else a):
                    if (y if hor else x) % 8 == 0:
                        bs = self.strength(x, y, hor, (x, y) in flags)
                        if bs:
                            self.luma_edge(x, y, hor, head, bs)
                        if bs == 2 and (y if hor else x) % 16 == 0:   # (four samples of luma, two of chroma)
                            for c in (1, 2):
                                self.chroma_edge(x // 2, y // 2, hor, c, head)

    def prediction_edges(self, x0, y0, log2, hor):   # 8.7.2.3: PartMode is PART_2Nx2N, or an edge is a transform block's as well
        return set()

    def strength(self, x, y, hor, transform):   # 8.7.2.4: where every coding unit is intra
        return 2

    def edge_qp(self, x, y, hor):
        xp, yp = (x, y - 1) if hor else (x - 1, y)
        return (self.qp_y[(y >> 2) * self.w4 + (x >> 2)] + self.qp_y[(yp >> 2) * self.w4 + (xp >> 2)] + 1) >> 1

    def luma_edge(self, x, y, hor, head, bs):
        s, depth = self.s[0], self.depth[0]
        qp = self.edge_qp(x, y, hor)   # (8-347)
        beta = self.t.beta[clip3(0, 51, qp + (head['beta'] << 1))] << (depth - 8)
        tc = self.t.tc[clip3(0, 53, qp + 2 * (bs - 1) + (head['tc'] << 1))] << (depth - 8)
        at = (lambda i, k: (y + i, x + k)) if hor else (lambda i, k: (y + k, x + i))

        def get(i, k):
            yy, xx = at(i, k)
            return s[yy][xx]
        de, dep, deq = luma_decisions(get, beta, tc)
        self.show('luma edge', hor, de, dep, deq)
        self.show('edge qp', clip3(0, 51, qp + (head['beta'] << 1)))
        if not de:
            return
        keep = self.unfiltered(*at(-1, 0)[::-1]), self.unfiltered(x, y)
        for k in range(4):
            a, b = luma_sample([get(-1 - i, k) for i in range(4)], [get(i, k) for i in range(4)], de, dep, deq, tc, (1 << depth) - 1)
            self.show('luma line', de, len(a), len(b), bool(keep[0]), bool(keep[1]))
            for i, v in enumerate([] if keep[0] else a):
                yy, xx = at(-1 - i, k)
                s[yy][xx] = v
            for i, v in enumerate([] if keep[1] else b):
                yy, xx = at(i, k)
                s[yy][xx] = v

    def chroma_edge(self, x, y, hor, c, head):   # 8.7.2.5.5, 8.7.2.5.8
        s, depth = self.s[c], self.depth[1]
        qp = self.edge_qp(2 * x, 2 * y, hor) + self.pps.get('pps_%s_qp_offset' % ('cb', 'cr')[c - 1])   # (8-382)
        qp = qp if qp < 30 else qp - 6 if qp > 43 else self.t.qpc[qp]
        tc = self.t.tc[clip3(0, 53, qp + 2 + (head['tc'] << 1))] << (depth - 8)
        at = (lambda i, k: (y + i, x + k)) if hor else (lambda i, k: (y + k, x + i))
        yy, xx = at(-1, 0)
        keep = self.unfiltered(2 * xx, 2 * yy), self.unfiltered(2 * x, 2 * y)
        for k in range(2):
            p1, p0, q0, q1 = (s[a][b] for a, b in (at(i, k) for i in (-2, -1, 0, 1)))
            d = clip3(-tc, tc, (((q0 - p0) << 2) + p1 - q1 + 4) >> 3)
            self.show('chroma line', hor, sign(d), abs(d) == tc, bool(keep[0]), bool(keep[1]))
            if not keep[0]:
                yy, xx = at(-1, k)
                s[yy][xx] = clip3(0, (1 << depth) - 1, p0 + d)
            if not keep[1]:
                yy, xx = at(0, k)
                s[yy][xx] = clip3(0, (1 << depth) - 1, q0 - d)

    # -- 8.7.3 ----------------------------------------------------------------
    def offset(self):
        if not self.sps.get('sample_adaptive_offset_enabled_flag'):
            return
        made = [[row[:] for row in s] for s in self.s]
        for rs in range(self.wc * self.hc):
            for c, (kind, aux, offsets) in (self.sao_ctb[rs] or {}).items():
                self.offset_ctb(made[c], c, rs % self.wc, rs // self.wc, kind, aux, [0] + offsets)
        self.s = made

    def offset_ctb(self, made, c, rx, ry, kind, aux, val):   # 8.7.3.2
        s, k, depth = self.s[c], int(c > 0), self.depth[c > 0]
        n = 1 << (self.ctb - k)
        w, h, top = self.w >> k, self.h >> k, (1 << depth) - 1
        if kind == 1:
            band = [0] * 32
            for i in range(4):   # (8-414)
                band[(i + aux) & 31] = i + 1
        for y in range(ry * n, min(ry * n + n, h)):
            for x in range(rx * n, min(rx * n + n, w)):
                if self.unfiltered(x << k, y << k):
                    self.show('no offset', c, kind)
                    continue
                v = s[y][x]
                if kind == 1:
                    i = band[v >> (depth - 5)]
                else:
                    i, corner = 2, None
                    for dx, dy in self.t.pos[aux]:
                        xn, yn = x + dx, y + dy
                        why = self.across(x << k, y << k, xn << k, yn << k)
                        if dx and dy and xn // n != rx and yn // n != ry and 0 <= xn < w and 0 <= yn < h:   # over a corner of the CTB
                            sides = [self.across(x << k, y << k, a << k, b << k) is None for a, b in ((xn, y), (x, yn))]
                            corner = dx, dy, why is None, *sides
                        if why:
                            i = 0
                            if x in (rx * n, rx * n + n - 1) or y in (ry * n, ry * n + n - 1):
                                self.show('no edge', why, aux)
                            break
                        i += sign(v - s[yn][xn])
                    else:
                        i = {0: 1, 1: 2, 2: 0}.get(i, i)   # (8-412)
                made[y][x] = clip3(0, top, v + val[i])
                if val[i]:
                    self.show('offset', c, kind, i, not 0 <= v + val[i] <= top)
                if kind == 2 and corner:   # and what the sample would be if the corner's CTB counted when it does not, or not when it does
                    j = 2 + sum(sign(v - s[y + dy][x + dx]) for dx, dy in self.t.pos[aux])
                    if val[{0: 1, 1: 2, 2: 0}.get(j, j)]:
                        self.show('corner', *corner)

    def across(self, x, y, xn, yn):
        """why the sample at the luma location ( xn, yn ) is not compared with the one at ( x, y ), or None"""
        if xn < 0 or yn < 0 or xn >= self.w or yn >= self.h:
            return 'picture'
        a, b = self.slice_at(x, y), self.slice_at(xn, yn)
        if a != b:
            later = a if self.zs(xn, yn) < self.zs(x, y) else b
            if not self.heads[later]['across']:
                return 'slice', later == a
        if not self.pps.get('loop_filter_across_tiles_enabled_flag', 1) and self.tile_at(x, y) != self.tile_at(xn, yn):
            return 'tile', *(sum(b <= v for b in (1, 2)) if v else 0 for v in self.tile_place(max(x, xn), max(y, yn))), xn - x, yn - y
        return None

    # -- the three states ------------------------------------------------------
    def states(self):
        out = [self.samples_now()]
        self.deblock()
        out.append(self.samples_now())
        self.offset()
        out.append(self.samples_now())
        return out

    def samples_now(self):
        """each component's samples as D.3.20 arranges them"""
        return [b''.join(array.array('B' if self.depth[c > 0] == 8 else 'H', row).tobytes() for row in self.s[c]) for c in range(3)]


def hm_pictures(hm, path):
    """HM's pictures of the stream at `path`: [(PicOrderCntVal, slices that are no I slices, state, [MD5 of Y, Cb, Cr])]"""
    out = path + '.pics'
    code = subprocess.run([hm, '-b', path, '-d', '0'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                          env={'HM_PICS': out}).returncode
    if code:
        raise data.Unjudged('HM stopped with exit %d' % code)
    with open(out) as f:
        lines = [x.split() for x in f]
    os.remove(out)
    return [(int(a), int(b), int(c), d.split(',')) for a, b, c, d in lines]


def held(states, theirs):
    """what of a picture's states is not as HM has it, or None"""
    for state, samples, (_, _, n, md5) in zip(range(3), states, theirs):
        assert state == n
        mine = [hashlib.md5(b).hexdigest() for b in samples]
        if mine != md5:
            return '%s: component%s differ' % (STATES[state], ''.join(' ' + 'Y Cb Cr'.split()[i] for i in range(3) if mine[i] != md5[i]))
    return None


WORK = []


def work():
    if not WORK:
        gate = data.load('h265_slice_ref', 'scripts', 'refs', 'h265_slice_ref.py').gate
        WORK.extend((gate, Tables()))
        os.makedirs(gate.WORK, exist_ok=True)
    return WORK


def random_one(seed, small=False, full=None):
    """(seed, why the port's picture is not HM's or None, luma samples)"""
    gate, tables = work()
    stream, _, pic, _, _ = data.random_stream(seed, tables, small, full, Decoded)
    path = os.path.join(gate.WORK, 'picture-%d-%d' % (seed, os.getpid()))
    with open(path, 'wb') as f:
        f.write(stream)
    try:
        theirs = hm_pictures(gate.HM, path)
    except data.Unjudged as e:
        return seed, str(e), 0
    finally:
        os.remove(path)
    if len(theirs) != 3:
        return seed, '%d states' % len(theirs), 0
    return seed, held(pic.states(), theirs), pic.w * pic.h


def pool():
    return multiprocessing.get_context('fork').Pool(max(1, (os.cpu_count() or 2) - 4))


def randoms(first, n):
    bad = samples = 0
    with pool() as p:
        for seed, why, k in p.imap_unordered(random_one, range(first, first + n)):
            samples += k
            if why:
                bad += 1
                print('seed %d: %s' % (seed, why), flush=True)
    print('%d random pictures, %d luma samples: %s' % (n, samples, '%d BAD' % bad if bad else 'all as HM has them, in each state'))
    return not bad


# ---------------------------------------------------------------------------
# Known answers for drishti's suites. Both sides draw the same numbers: x -> ( 1103515245 * x + 12345 ) mod 2^31
# ---------------------------------------------------------------------------
class Draw:
    def __init__(self, seed):
        self.x = seed

    def __call__(self, n):   # 0 to n - 1
        self.x = (self.x * 1103515245 + 12345) & 0x7FFFFFFF
        return (self.x >> 8) % n


def summed(rows):
    x = 7
    for row in rows:
        for v in row:
            x = ps.mix(x, v)
    return ps.signed(x)


def field(r, depth, noise, n):
    """n samples that wander by at most `noise` from one to the next"""
    out, v = [], r(1 << depth)
    for _ in range(n):
        v = clip3(0, (1 << depth) - 1, v + r(2 * noise + 1) - noise)
        out.append(v)
    return out


def kernels():
    t = Tables()
    print('    # h265_intra_block: every mode of a block, each with neighbours of its own and any of them missing')
    seed = 0
    for log2 in (2, 3, 4, 5):
        for luma in (1, 0):
            for depth in (8, 9, 10):
                for strong in ((0, 1) if log2 == 5 and luma else (1,)):
                    seed, n, unit = seed + 1, 1 << log2, 4 if luma else 2
                    if log2 == 5 and not luma:   # (4:2:0 has none)
                        continue
                    r, x = Draw(seed), 7
                    for mode in range(35):
                        q = field(r, depth, (0, 1, 3, 40, 1 << depth)[r(5)], 4 * n + 1)
                        units = 2 * n // unit
                        there = [int(r(100) < odds) for odds in [(100, 100, 80, 50, 8, 0)[r(6)]] for _ in range(2 * units + 1)]
                        p = {}
                        for i, v in enumerate(q):   # in the order of 8.4.4.2.2
                            k = i // unit if i < 2 * n else units if i == 2 * n else units + 1 + (i - 2 * n - 1) // unit
                            p[(-1, 2 * n - 1 - i) if i <= 2 * n else (i - 2 * n - 1, -1)] = v if there[k] else None
                        p = substituted(p, n, depth)
                        if luma:
                            p, _ = filtered(p, n, mode, 0, strong, depth)
                        x = ps.mix(x, summed(predicted(t, p, n, mode, 1 - luma, depth)) & 0xFFFFFFFF)
                    print('    kat_intra(%d, %d, %d, %d, %d, %d);' % (seed, log2, luma, depth, strong, ps.signed(x)))
    print('    # h265_residual_add: blocks of 1 level to all of them, small and as large as they come, each kind')
    for kind, name in enumerate(('DCT', 'DST', 'SKIP', 'BYPASS')):
        for log2 in (2, 3, 4, 5):
            if log2 > 2 and name in ('DST', 'SKIP'):
                continue
            for depth in (8, 9, 10):
                seed, n = seed + 1, 1 << log2
                r, x = Draw(seed), 7
                for turn in range(24):
                    qp = r(52 + 6 * (depth - 8))
                    factor = [[1 + r(255) for _ in range(n)] for _ in range(n)] if r(3) == 0 else None
                    pred = [[r(1 << depth) for _ in range(n)] for _ in range(n)]
                    span, level = 1 + r(n), {}
                    for _ in range(1 if turn < 4 else 1 + r(span * span)):
                        y, c = r(span), r(span)
                        if turn < 2:
                            y = c = 0
                        big = (2, 20, 600, 65535)[r(4)]
                        v = r(big + 1) - ((big + 1) >> 1)
                        if (y, c) not in level:   # (0 too: a level that is none)
                            level[y, c] = v
                    res = residual(t, level, n, qp, depth, factor, name == 'SKIP', name == 'BYPASS', name == 'DST')
                    x = ps.mix(x, summed([[clip3(0, (1 << depth) - 1, pred[y][c] + res[y][c]) for c in range(n)] for y in range(n)]) & 0xFFFFFFFF)
                print('    kat_residual(%d, H265R_%s, %d, %d, %d);' % (seed, name, log2, depth, ps.signed(x)))
    print('    # h265_db_luma and h265_db_chroma: 400 edges each, both ways, with any thresholds')
    for depth in (8, 9, 10):
        for hor in (0, 1):
            seed += 1
            r, x = Draw(seed), 7
            for _ in range(400):
                q, tc = r(52), 0
                beta, tc = t.beta[q] << (depth - 8), t.tc[min(53, q + r(3))] << (depth - 8)
                noise = (0, 1, 2, 4, 9)[r(5)] << (depth - 8)
                lines = [field(r, depth, noise, 8) for _ in range(4)]
                if r(3):   # near each other, as the lines of a picture are
                    lines = [[clip3(0, (1 << depth) - 1, v + r(noise + 1)) for v in lines[0]] for _ in range(4)]
                step = r(3) * (r(12 << (depth - 8)))   # and a step over the edge
                lines = [q0[:4] + [clip3(0, (1 << depth) - 1, v + step) for v in q0[4:]] for q0 in lines]
                keep, top = (r(4) == 0, r(4) == 0), (1 << depth) - 1
                made = [q0[:] for q0 in lines]
                de, dep, deq = luma_decisions(lambda i, k: lines[k][4 + i], beta, tc)
                for k in range(4 if de else 0):
                    a, b = luma_sample(lines[k][3::-1], lines[k][4:], de, dep, deq, tc, top)
                    for i, v in enumerate([] if keep[0] else a):
                        made[k][3 - i] = v
                    for i, v in enumerate([] if keep[1] else b):
                        made[k][4 + i] = v
                x = ps.mix(x, summed(made) & 0xFFFFFFFF)
                made = [q0[:] for q0 in lines]
                for k in range(4):
                    p1, p0, q0, q1 = lines[k][2:6]
                    d = clip3(-tc, tc, (((q0 - p0) << 2) + p1 - q1 + 4) >> 3)
                    if not keep[0]:
                        made[k][3] = clip3(0, top, p0 + d)
                    if not keep[1]:
                        made[k][4] = clip3(0, top, q0 - d)
                x = ps.mix(x, summed(made) & 0xFFFFFFFF)
            print('    kat_edges(%d, %d, %d, %d);' % (seed, depth, hor, ps.signed(x)))
    print('    # h265_db_luma at its thresholds: the first or the last line just within one, at it and past it')
    for depth in (8, 9, 10):
        for hor in (0, 1):
            r, x, up, top = Draw(900 + 2 * depth + hor), 7, depth - 8, (1 << depth) - 1
            for _ in range(600):
                noise = (1 + r(3)) << up
                first = field(r, depth, noise, 8)
                lines = [[clip3(0, top, v + r(noise + 1)) for v in first] for _ in range(4)]
                p3, p2, p1, p0, q0, q1, q2, q3 = lines[3 * r(2)]
                bent, long, over = abs(p2 - 2 * p1 + p0) + abs(q2 - 2 * q1 + q0), abs(p3 - p0) + abs(q0 - q3), abs(p0 - q0)
                beta, tc, which = (90 + r(38)) << up, (12 + r(12)) << up, r(4)
                if which == 0:
                    beta = max(1, 8 * bent + 4 * r(3) - 4 + r(4))
                if which == 1:
                    beta = max(1, 8 * (long + r(3) - 1) + r(8))
                if which == 2:
                    tc = max(1, 2 * over // 5 + r(3))
                if which == 3:
                    beta = max(1, bent * 2 + r(5))
                made = [q[:] for q in lines]
                de, dep, deq = luma_decisions(lambda i, k: lines[k][4 + i], beta, tc)
                for k in range(4 if de else 0):
                    a, b = luma_sample(lines[k][3::-1], lines[k][4:], de, dep, deq, tc, top)
                    for i, v in enumerate(a):
                        made[k][3 - i] = v
                    for i, v in enumerate(b):
                        made[k][4 + i] = v
                x = ps.mix(x, summed(made) & 0xFFFFFFFF)
            print('    kat_limits(%d, %d, %d, %d);' % (900 + 2 * depth + hor, depth, hor, ps.signed(x)))
    print('    # h265_sao_edge and h265_sao_band: blocks of any size and offset, some of the CTBs around not to be compared with')
    for depth in (8, 9, 10):
        seed += 1
        r, x, top = Draw(seed), 7, (1 << depth) - 1
        for turn in range(200):
            w, h, kind = 4 * (1 + r(16)), 4 + r(13), 1 + r(2)
            noise = (1, 3, 12, 1 << depth)[r(4)]
            q = [field(r, depth, noise, w + 2) for _ in range(h + 2)]   # with a sample more all round
            aux, most = r(32 if kind == 1 else 4), (1 << (depth - 5)) - 1
            off = [0] + [r(2 * most + 1) - most for _ in range(4)]
            may = [int(i == 4 or r(4) > 0) for i in range(9)]
            made = [row[:] for row in q]
            band = [0] * 32
            for i in range(4):
                band[(i + aux) & 31] = i + 1
            for y in range(1, h + 1):
                for c in range(1, w + 1):
                    v, i = q[y][c], 2
                    if kind == 1:
                        i = band[v >> (depth - 5)]
                    else:
                        near = [(c + dx, y + dy) for dx, dy in t.pos[aux]]
                        for cn, yn in near:
                            i += sign(v - q[yn][cn])
                        if not all(may[3 * ((yn > 0) + (yn > h)) + (cn > 0) + (cn > w)] for cn, yn in near):
                            i = 2
                        i = {0: 1, 1: 2, 2: 0}.get(i, i)
                    made[y][c] = clip3(0, top, v + off[i])
            x = ps.mix(x, summed(made) & 0xFFFFFFFF)
        print('    kat_offsets(%d, %d, %d);' % (seed, depth, ps.signed(x)))
    print('    # blocks of one level, the first: 600 of 4x4 at each depth')
    for depth in (8, 9, 10):
        seed += 1
        r, x = Draw(seed), 7
        for _ in range(600):
            qp, v, pred = r(52 + 6 * (depth - 8)), r(61) - 30, r(1 << depth)
            res = residual(t, {(0, 0): v}, 4, qp, depth, None, False, False, False)
            x = ps.mix(x, clip3(0, (1 << depth) - 1, pred + res[3][3]))
        print('    kat_first(%d, %d, %d);' % (seed, depth, ps.signed(x)))
    print('    # the two filters of 32x32: 300 rows of neighbours at each depth, straight but for the middle samples')
    for depth in (8, 9, 10):
        seed += 1
        r, x, top = Draw(seed), 7, (1 << depth) - 1
        for _ in range(300):
            a, c, b, limit = r(top + 1), r(top + 1), r(top + 1), 1 << (depth - 5)
            q = [a] * 32 + [(a + c) >> 1] + [c] * 63 + [(b + c) >> 1] + [b] * 32
            for i, (e, m) in enumerate(((a, 32), (b, 96))):   # 2 * the middle sample is so far from the sum of the ends
                far = (limit + r(5) - 2) * (1 - 2 * r(2)) if r(3) else r(2 * limit) - limit
                q[m] = clip3(0, top, (e + c - far) >> 1)
                q[m - 1] = q[m + 1] = r(top + 1)
            p = {((-1, 63 - i) if i <= 64 else (i - 65, -1)): v for i, v in enumerate(q)}
            f, _ = filtered(p, 32, 0, 0, 1, depth)
            x = ps.mix(x, summed([[f[-1, 63 - i] for i in range(64)], [f[-1, -1]], [f[i, -1] for i in range(64)]]) & 0xFFFFFFFF)
        print('    kat_strong(%d, %d, %d);' % (seed, depth, ps.signed(x)))
    print('    # 7.4.5: ScalingFactor of every size and matrixId out of lists of any values')
    seed += 1
    r, x = Draw(seed), 7
    lists = [[[1 + r(255) for _ in range(64)] for _ in range(6)] for _ in range(4)]
    f = scaling_factors(lists, [[1 + r(255) for _ in range(6)] for _ in range(2)])
    for size in range(4):
        for m in range(6) if size < 3 else (0, 3):
            x = ps.mix(x, summed(f[size, m]) & 0xFFFFFFFF)
    print('    kat_factors(%d, %d);' % (seed, ps.signed(x)))
    print('    # Tables 8-12 and 8-10')
    print('    kat_tables(%d, %d);' % (summed([t.beta, t.tc]), summed([[qp if qp < 30 else qp - 6 if qp > 43 else t.qpc[qp] for qp in range(-24, 58)]])))


def tables():
    """that the tables as src/ has them are the standard's"""
    t = Tables()
    first = [row[0] for row in t.dct]

    def cosine(m, n):
        i = ((2 * m + 1) * n) & 127
        i = 128 - i if i > 64 else i
        return first[i] if i < 32 else -first[64 - i] if i > 32 else 0
    assert all(t.dct[n][m] == cosine(m, n) for n in range(32) for m in range(32))
    size = [0, 2, 5, 9, 13, 17, 21, 26, 32]
    for mode, a in t.angle.items():
        off = mode - 26 if mode >= 18 else 10 - mode
        assert abs(a) == size[abs(off)] and (a > 0) == (off > 0) and (a < 0) == (off < 0)
        if mode in t.inv_angle:
            assert -t.inv_angle[mode] == (8192 + size[abs(off)] // 2) // size[abs(off)]
    print('transMatrix[ 0 ][ 0..31 ], eight a word: ' + ' '.join('0x%016X' % int.from_bytes(bytes(first[i:i + 8]), 'little') for i in range(0, 32, 8)))
    print('intraPredAngle by the way from 10 or 26: %s, and invAngle 8192 over it' % size)
    print('QpC - 29 of qPi 30 to 43, 4 bits each: 0x%X' % sum((v - 29) << (4 * (q - 30)) for q, v in t.qpc.items()))
    print("beta': %s\ntC': %s" % (t.beta, t.tc))


def small_one(seed, full=None):
    """(seed, the stream, what its picture shows, a sum over it in each state)"""
    stream, _, pic, _, _ = data.random_stream(seed, WORK[1], True, full, Decoded)
    sums = []
    for samples in pic.states():
        x = 7
        for b in samples:
            x = ps.mix(x, int.from_bytes(hashlib.md5(b).digest()[:8], 'little'))
        sums.append(ps.signed(x))
    return seed, stream, pic.shown, sums


# what no small stream of so many has: a corner of a CTB that is not compared across though both CTBs beside it are, for
# the corner's slice comes later and says no, or is one CTB before; upper right, lower left, lower right (data.FULL)
CORNERS = 1005, 1217, 330


def suite(n):
    work()
    with pool() as p:
        found = p.map(small_one, range(1, n + 1), chunksize=8)
        want = set().union(*(f[2] for f in found))
        left, chosen = set(want), []
        while left:
            best = max(found, key=lambda f: (len(f[2] & left) / (len(f[1]) + 60), -f[0]))
            chosen.append(best)
            left -= best[2]
        chosen.sort()
        few = p.starmap(small_one, [(seed, 'corners') for seed in CORNERS])
        bad = [r for r in p.starmap(random_one, [(f[0], True) for f in chosen] + [(f[0], True, 'corners') for f in few]) if r[1]]
    had = [{t[1:3] for t in f[2] if t[0] == 'corner' and t[3:] == (False, True, True)} for f in few]
    if [d in h for d, h in zip(((1, -1), (-1, 1), (1, 1)), had)] != [True] * 3:
        raise SystemExit('CORNERS are not what they were: %s' % had)
    chosen += few
    if bad:   # (each is what HM makes of it, or there is no suite)
        raise SystemExit(bad)
    print(SUITE_HEAD % n)
    for i, (seed, stream, _, sums) in enumerate(chosen):
        if i % 40 == 0:
            print('%sfn pictures_%d(): i64 {' % ('    return 0;\n}\n' if i else '', i // 40))
        h = stream.hex()
        for k in range(0, len(h), 100):
            print('    hx_add("%s");' % h[k:k + 100])
        print('    kat_picture(%d, %d, %d, %d);' % (seed, *sums))
    print('    return 0;\n}\nfn pictures_first(): i64 { return pictures_0(); }   # some of them\nfn pictures_all(): i64 {')
    for k in range((len(chosen) + 39) // 40):
        print('    pictures_%d();' % k)
    print('    return %d;   # how many\n}' % len(chosen))
    print('%d streams have %d things; %d streams and %d more, %d bytes' % (n, len(want), len(chosen) - len(few), len(few), sum(len(c[1]) for c in chosen)), file=sys.stderr)


SUITE_HEAD = '''# tests/h265/pictures.cyr — small random H.265 streams of one I picture each, for tests/h265_recon.tcyr (0.10.2). Made
# by `scripts/refs/h265_pic_ref.py suite %d`, unchanged: a port of clause 8 written from the standard's text drew them
# and made their pictures; HM makes the same in each state. They were chosen to have between them whatever so many
# streams have: every mode with each block size, missing neighbours, both filters of them, scaling lists, transform
# skip, I_PCM and lossless blocks beside filtered ones, each decision of the deblocking filter, borders of slices and
# tiles with their filters on and off, both kinds of offset at each border and at each corner of a CTB, whatever the
# two CTBs beside the corner are, bit depths 8 to 10, QPs at both ends. The last three were looked for: their pictures
# have tiles, slices and corners that none of the others have.
#
# The including file has hx_add( hex ), which adds to a stream, and kat_picture( seed, constructed, deblocked, offset
# ), which takes the stream so far: a sum over the hashes of its picture's components in each state.'''


MOST = 416 * 240   # luma samples of a picture that `check` decodes


def check_one(args):
    try:
        return checked(*args)
    except Exception as e:
        return args[0], '%s: %s' % (type(e).__name__, e), 0


def checked(name, most):
    """(a conformance stream, what of its first `most` pictures of I slices is not HM's or None, how many there were)"""
    gate, tables = work()
    slices, refs = data.load('h265_slice_ref', 'scripts', 'refs', 'h265_slice_ref.py'), data.load('h265_refs_ref', 'scripts', 'refs', 'h265_refs_ref.py')
    v = next(v for v in gate.manifest() if v.name == name)
    stream, why = v.stream()
    if stream is None:
        return name, why, 0
    pics = []
    for k, poc, x, own, sps, pps, bits in data.segments(gate, slices, refs, v, stream):
        if sps.get('pic_width_in_luma_samples') * sps.get('pic_height_in_luma_samples') > MOST:
            return name, None, 0
        if x.get('first_slice_segment_in_pic_flag') or not pics or pics[-1][0] != poc:
            if len(pics) == most:
                break
            pics.append((poc, sps, pps, []))
        pics[-1][3].append((x, own, bits))
    path = os.path.join(gate.WORK, 'pictures-' + name)
    with open(path, 'wb') as f:
        f.write(stream)
    try:
        theirs = hm_pictures(gate.HM, path)
    finally:
        os.remove(path)
    theirs = [theirs[i:i + 3] for i in range(0, len(theirs), 3) if not theirs[i][1]]
    n = 0
    for poc, sps, pps, segs in pics:
        pic = Decoded(tables, sps, pps)
        for x, own, bits in segs:
            address = own.get('slice_segment_address')
            if x is own:
                pic.begin_slice(address, own)
            pic.segment(data.Reader(tables, bits), x.get('slice_segment_address'), address, x.get('dependent_slice_segment_flag'),
                        26 + pps.get('init_qp_minus26') + own.get('slice_qp_delta'), own.get('slice_sao_luma_flag'), own.get('slice_sao_chroma_flag'))
        if None in pic.slice_addr:   # (P or B slices beside)
            continue
        if n >= len(theirs) or theirs[n][0][0] != poc:
            return name, 'picture %d of I slices: POC %d, HM has %s' % (n, poc, theirs[n][0][0] if n < len(theirs) else 'no more'), 0
        why = held(pic.states(), theirs[n])
        if why:
            return name, 'POC %d, %s' % (poc, why), 0
        n += 1
    return name, None, n


def check(pattern, most):
    gate = work()[0]
    todo = sorted((v for v in gate.manifest() if re.search(pattern, v.name)), key=lambda v: -v.size)
    bad, n, streams = 0, 0, 0
    with pool() as p:
        for name, why, k in p.imap_unordered(check_one, [(v.name, most) for v in todo]):
            if why:
                bad += 1
                print('%s: %s' % (name, why), flush=True)
            n, streams = n + k, streams + (k > 0)
    print('%d pictures of I slices of %d streams (of %d asked): %s' % (n, streams, len(todo), '%d BAD' % bad if bad else 'all as HM has them, in each state'))
    return not bad and n > 0


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['kernels']:
        kernels()
        sys.exit(0)
    if a == ['tables']:
        tables()
        sys.exit(0)
    if a[:1] == ['suite'] and len(a) == 2:
        suite(int(a[1]))
        sys.exit(0)
    if a[:1] == ['check'] and len(a) < 4:
        sys.exit(0 if check(a[1] if len(a) > 1 else '', int(a[2]) if len(a) > 2 else 1) else 1)
    if a[:1] == ['random'] and len(a) == 3:
        sys.exit(0 if randoms(int(a[1]), int(a[2])) else 1)
    if a[:1] == ['write'] and len(a) == 3:
        with open(a[2], 'wb') as f:
            f.write(data.random_stream(int(a[1]), Tables(), False, None, Decoded)[0])
        sys.exit(0)
    raise SystemExit(__doc__)
