#!/usr/bin/env python3
"""loopfilters_ref.py — spec-literal ports of the three in-loop filters' sample processes (0.8.12), the known answers
for the suites that pin drishti's optimized forms of them.

0.8.12 rewrote the three filters for speed (row pointers, taps hoisted per block, regions instead of 4x4 blocks), so
the suites now drive the PRODUCTION entry points and assert against these ports, transcribed from the AV1 spec text
(AOMediaCodec/av1-spec, 08.decoding.process.md), never from the Cyrius:

  --deblock  7.14.6.2 filter mask, 7.14.6.3 narrow filter, 7.14.6.4 wide filter, as 7.14.6.1 dispatches them, on one
             line of 14 samples (p6 .. q6)                                  -> tests/av1_deblock.tcyr test_lf_sample_ref
  --cdef     7.15.3 cdef_filter with cdef_get_at / is_inside_filter_region / constrain, one 8x8 (plane-scaled) block
                                                                            -> tests/av1_cdef.tcyr test_filter_ref
  --lr       7.17 the whole loop restoration process, block by block as the spec walks it (7.17.1 loop_restore_block,
             7.17.2 self-guided, 7.17.3 box filter, 7.17.4 Wiener, 7.17.5 coefficients, 7.17.6 get_source_sample)
                                                                            -> tests/av1_lr.tcyr test_lr_process_ref

Every fixture is the texture tex(seed, x, y, bd) below, which the suites compute the same way, so a case is fully
described by its arguments. Run with no argument for all three.
"""
import sys

# ---------------------------------------------------------------------------------------------------------------------
# the shared fixture: a texture with smooth gradients, a 23-periodic ripple and sparse +90 spikes (so constrain
# saturates and masks trip somewhere), scaled to the bit depth with the low bits used
def tex(seed, x, y, bd):
    v = 60 + ((x * 37 + y * 91 + seed * 53 + ((x * y + seed) % 23) * 13) % 97)
    if (x * 7 + y * 3 + seed) % 29 == 0:
        v += 90
    return (v << (bd - 8)) + ((x + 2 * y + seed) % (1 << (bd - 8)))


def clip3(lo, hi, v):
    return lo if v < lo else (hi if v > hi else v)


def round2(x, n):
    return x if n == 0 else (x + (1 << (n - 1))) >> n      # Python >> floors: the spec's arithmetic shift


def floor_log2(x):
    s = 0
    while x > 1:
        x >>= 1
        s += 1
    return s


# ---------------------------------------------------------------------------------------------------------------------
# DEBLOCKING (7.14.6): line[k] for k = -7 .. 6 is the sample at (x + k dx, y + k dy); p_i = line[-(i + 1)], q_i = line[i]
def lf_sample(line, plane, filter_size, limit, blimit, thresh, bd):
    L = dict(line)
    q = [L[i] for i in range(7)]
    p = [L[-(i + 1)] for i in range(7)]
    thresh_bd = thresh << (bd - 8)
    hev = int(abs(p[1] - p[0]) > thresh_bd) | int(abs(q[1] - q[0]) > thresh_bd)
    if filter_size == 4:
        flen = 4
    elif plane != 0:
        flen = 6
    elif filter_size == 8:
        flen = 8
    else:
        flen = 16
    limit_bd = limit << (bd - 8)
    blimit_bd = blimit << (bd - 8)
    mask = 0
    mask |= abs(p[1] - p[0]) > limit_bd
    mask |= abs(q[1] - q[0]) > limit_bd
    mask |= abs(p[0] - q[0]) * 2 + abs(p[1] - q[1]) // 2 > blimit_bd
    if flen >= 6:
        mask |= abs(p[2] - p[1]) > limit_bd
        mask |= abs(q[2] - q[1]) > limit_bd
    if flen >= 8:
        mask |= abs(p[3] - p[2]) > limit_bd
        mask |= abs(q[3] - q[2]) > limit_bd
    filter_mask = mask == 0
    thr = 1 << (bd - 8)
    flat = 0
    if filter_size >= 8:
        mask = 0
        mask |= abs(p[1] - p[0]) > thr
        mask |= abs(q[1] - q[0]) > thr
        mask |= abs(p[2] - p[0]) > thr
        mask |= abs(q[2] - q[0]) > thr
        if flen >= 8:
            mask |= abs(p[3] - p[0]) > thr
            mask |= abs(q[3] - q[0]) > thr
        flat = int(mask == 0)
    flat2 = 0
    if filter_size >= 16:
        mask = 0
        for k in (6, 5, 4):
            mask |= abs(p[k] - p[0]) > thr
            mask |= abs(q[k] - q[0]) > thr
        flat2 = int(mask == 0)
    out = dict(L)
    if not filter_mask:
        return out, 'none'
    if filter_size == 4 or not flat:
        lo, hi = -(1 << (bd - 1)), (1 << (bd - 1)) - 1
        c4 = lambda v: clip3(lo, hi, v)
        base = 0x80 << (bd - 8)
        ps1, ps0, qs0, qs1 = p[1] - base, p[0] - base, q[0] - base, q[1] - base
        f = c4(ps1 - qs1) if hev else 0
        f = c4(f + 3 * (qs0 - ps0))
        f1 = c4(f + 4) >> 3
        f2 = c4(f + 3) >> 3
        out[0] = c4(qs0 - f1) + base
        out[-1] = c4(ps0 + f2) + base
        if not hev:
            f = round2(f1, 1)
            out[1] = c4(qs1 - f) + base
            out[-2] = c4(ps1 + f) + base
        return out, 'narrow hev%d' % hev
    log2size = 3 if (filter_size == 8 or not flat2) else 4
    n = 6 if log2size == 4 else (3 if plane == 0 else 2)
    n2 = 0 if (log2size == 3 and plane == 0) else 1
    F = {}
    for i in range(-n, n):
        t = 0
        for j in range(-n, n + 1):
            pp = clip3(-(n + 1), n, i + j)
            tap = 2 if abs(j) <= n2 else 1
            t += L[pp] * tap
        F[i] = round2(t, log2size)
    for i in range(-n, n):
        out[i] = F[i]
    return out, 'wide %d' % log2size


def lf_cases():
    """(name, plane, filter_size, limit, blimit, thresh, bd, p6..p0, q0..q6)"""
    S = lambda bd, xs: [(v << (bd - 8)) + (k % (1 << (bd - 8))) for k, v in enumerate(xs)]
    c = []
    c.append(('narrow hev0', 0, 4, 30, 100, 2, 8, [100] * 7, [140] * 7))
    c.append(('narrow hev1', 0, 4, 30, 100, 2, 8, [104] * 6 + [100], [140] * 7))
    c.append(('narrow negative', 0, 4, 30, 100, 2, 8, [140] * 7, [100] * 7))
    c.append(('blimit off', 0, 4, 10, 34, 2, 8, [100] * 7, [250] * 7))
    c.append(('limit off p2', 0, 8, 3, 100, 2, 8, [100, 100, 100, 100, 108, 101, 100], [105] * 7))
    c.append(('limit off q1', 0, 4, 3, 100, 2, 8, [100] * 7, [110, 114, 110, 110, 110, 110, 110]))
    c.append(('chroma limit off p2', 1, 8, 3, 100, 2, 8, [90, 95, 80, 150, 108, 100, 100], [104, 104, 104, 30, 70, 60, 50]))
    c.append(('luma wide 8', 0, 8, 10, 40, 2, 8, [100, 101, 100, 99, 100, 101, 100], [110, 111, 110, 109, 110, 110, 111]))
    c.append(('luma wide 14', 0, 16, 10, 40, 2, 8, [100, 101, 100, 99, 100, 101, 100], [108, 109, 108, 107, 108, 108, 109]))
    c.append(('luma 16 not flat2', 0, 16, 10, 40, 2, 8, [100, 103, 100, 99, 100, 101, 100], [108, 109, 108, 107, 108, 108, 109]))
    c.append(('luma 16 not flat', 0, 16, 10, 60, 2, 8, [100, 101, 100, 104, 100, 101, 100], [108, 109, 108, 107, 108, 108, 109]))
    c.append(('chroma wide 6', 1, 8, 10, 40, 2, 8, [90, 95, 80, 150, 100, 100, 101], [105, 104, 105, 30, 70, 60, 50]))
    c.append(('chroma narrow', 1, 8, 10, 40, 2, 8, [90, 95, 80, 150, 103, 100, 101], [105, 104, 105, 30, 70, 60, 50]))
    T = lambda bd, xs: [v << (bd - 8) for v in xs]
    c.append(('b10 luma wide 14', 0, 16, 10, 40, 2, 10, T(10, [100, 101, 100, 99, 100, 101, 100]), T(10, [108, 109, 108, 107, 108, 108, 109])))
    c.append(('b10 narrow hev1', 0, 4, 30, 100, 2, 10, S(10, [104] * 6 + [100]), S(10, [140] * 7)))
    c.append(('b12 narrow negative', 0, 8, 30, 100, 2, 12, S(12, [140, 150, 145, 141, 140, 141, 140]), S(12, [110, 109, 110, 111, 100, 90, 80])))
    c.append(('b12 chroma wide 6', 2, 8, 10, 40, 2, 12, T(12, [90, 95, 80, 150, 100, 100, 101]), T(12, [105, 104, 105, 30, 70, 60, 50])))
    return c


def run_deblock():
    print('# DEBLOCK — av1_lf_sample (7.14.6.1): line p6..p0 q0..q6 after filtering')
    for name, plane, fs, limit, blimit, thresh, bd, ps, qs in lf_cases():
        line = {}
        for i in range(7):
            line[-(7 - i)] = ps[i]      # ps is p6 .. p0
            line[i] = qs[i]
        out, what = lf_sample(line, plane, fs, limit, blimit, thresh, bd)
        vals = [out[k] for k in range(-7, 7)]
        print('%-20s plane %d size %2d bd %2d -> %-12s %s' % (name, plane, fs, bd, what, ', '.join(map(str, vals))))


# ---------------------------------------------------------------------------------------------------------------------
# CDEF (7.15.3)
CDEF_DIRECTIONS = [
    [[-1, 1], [-2, 2]], [[0, 1], [-1, 2]], [[0, 1], [0, 2]], [[0, 1], [1, 2]],
    [[1, 1], [2, 2]], [[1, 0], [2, 1]], [[1, 0], [2, 0]], [[1, 0], [2, -1]],
]
CDEF_PRI_TAPS = [[4, 2], [3, 3]]
CDEF_SEC_TAPS = [[2, 1], [2, 1]]


def constrain(diff, threshold, damping):
    if not threshold:
        return 0
    damping_adj = max(0, damping - floor_log2(threshold))
    sign = -1 if diff < 0 else 1
    return sign * clip3(0, abs(diff), threshold - (abs(diff) >> damping_adj))


def cdef_filter(cur, plane, r, c, pri_str, sec_str, damping, dirn, mi_cols, mi_rows, subx, suby, bd):
    """cur(x, y) -> sample; returns out[i][j]"""
    coeff_shift = bd - 8
    sx = subx if plane > 0 else 0
    sy = suby if plane > 0 else 0
    x0 = (c * 4) >> sx
    y0 = (r * 4) >> sy
    w = 8 >> sx
    h = 8 >> sy

    def get_at(i, j, d, k, sign):
        y = y0 + i + sign * CDEF_DIRECTIONS[d][k][0]
        x = x0 + j + sign * CDEF_DIRECTIONS[d][k][1]
        cand_r = (y << sy) >> 2
        cand_c = (x << sx) >> 2
        if 0 <= cand_c < mi_cols and 0 <= cand_r < mi_rows:
            return True, cur(x, y)
        return False, 0

    out = [[0] * w for _ in range(h)]
    for i in range(h):
        for j in range(w):
            s = 0
            x = cur(x0 + j, y0 + i)
            mx = mn = x
            for k in range(2):
                for sign in (-1, 1):
                    av, p = get_at(i, j, dirn, k, sign)
                    if av:
                        s += CDEF_PRI_TAPS[(pri_str >> coeff_shift) & 1][k] * constrain(p - x, pri_str, damping)
                        mx, mn = max(p, mx), min(p, mn)
                    for dir_off in (-2, 2):
                        av, sv = get_at(i, j, (dirn + dir_off) & 7, k, sign)
                        if av:
                            s += CDEF_SEC_TAPS[(pri_str >> coeff_shift) & 1][k] * constrain(sv - x, sec_str, damping)
                            mx, mn = max(sv, mx), min(sv, mn)
            out[i][j] = clip3(mn, mx, x + ((8 + s - (1 if s < 0 else 0)) >> 4))
    return out


def cdef_cases():
    """(name, bd, subx, suby, plane, r, c, pri, sec, damping, dir, mi_cols, mi_rows, seed) on a 64x64 frame"""
    return [
        ('luma interior', 8, 1, 1, 0, 6, 4, 12, 4, 6, 2, 16, 16, 1),
        ('luma top-left', 8, 1, 1, 0, 0, 0, 10, 2, 5, 7, 16, 16, 2),
        ('luma bottom-right', 8, 1, 1, 0, 12, 14, 9, 1, 4, 4, 15, 13, 3),
        ('luma strong', 8, 1, 1, 0, 8, 8, 15, 4, 3, 1, 16, 16, 4),
        ('luma secondary only', 8, 1, 1, 0, 4, 10, 0, 4, 6, 6, 16, 16, 5),
        ('luma identity', 8, 1, 1, 0, 4, 6, 0, 0, 6, 3, 16, 16, 6),
        ('b10 420 u interior', 10, 1, 1, 1, 4, 6, 20, 8, 6, 5, 16, 16, 7),
        ('b10 420 v bottom-left', 10, 1, 1, 2, 14, 0, 36, 4, 7, 0, 16, 16, 8),
        ('b12 422 v interior', 12, 1, 0, 2, 2, 2, 64, 16, 8, 3, 16, 16, 9),
        ('b12 422 u left', 12, 1, 0, 1, 6, 0, 52, 32, 9, 6, 16, 16, 10),
        ('b10 444 u interior', 10, 0, 0, 1, 6, 6, 28, 8, 6, 7, 16, 16, 11),
    ]


def run_cdef():
    print('# CDEF — av1_cdef_filter (7.15.3): digest = sum over the block of (i * w + j + 1) * out, then out[0][0], '
          'out[h-1][w-1]')
    for name, bd, subx, suby, plane, r, c, pri, sec, damping, dirn, mic, mir, seed in cdef_cases():
        cur = lambda x, y, s=seed + 10 * plane, b=bd: tex(s, x, y, b)
        out = cdef_filter(cur, plane, r, c, pri, sec, damping, dirn, mic, mir, subx, suby, bd)
        h, w = len(out), len(out[0])
        dig = sum((i * w + j + 1) * out[i][j] for i in range(h) for j in range(w))
        print('%-22s digest %9d  first %5d  last %5d' % (name, dig, out[0][0], out[h - 1][w - 1]))


# ---------------------------------------------------------------------------------------------------------------------
# LOOP RESTORATION (7.17)
SGR_PARAMS = [
    [2, 12, 1, 4], [2, 15, 1, 6], [2, 18, 1, 8], [2, 21, 1, 9],
    [2, 24, 1, 10], [2, 29, 1, 11], [2, 36, 1, 12], [2, 45, 1, 13],
    [2, 56, 1, 14], [2, 68, 1, 15], [0, 0, 1, 5], [0, 0, 1, 8],
    [0, 0, 1, 11], [0, 0, 1, 14], [2, 30, 0, 0], [2, 75, 0, 0],
]
RESTORE_NONE, RESTORE_WIENER, RESTORE_SGRPROJ, RESTORE_SWITCHABLE = 0, 1, 2, 3
FILTER_BITS = 7


def count_units_in_frame(unit_size, frame_size):
    return max((frame_size + (unit_size >> 1)) // unit_size, 1)


def lr_process(curr, cdef, lr, P):
    """curr / cdef / lr: [plane][y][x]; P: the frame's restoration parameters (see lr_cases)"""
    bd = P['bd']
    for y in range(0, P['fh'], 4):
        for x in range(0, P['uw'], 4):
            for plane in range(P['np']):
                if P['rtype'][plane] != RESTORE_NONE:
                    loop_restore_block(curr, cdef, lr, P, plane, y >> 2, x >> 2, bd)


def loop_restore_block(curr, cdef, lr, P, plane, row, col, bd):
    luma_y = row * 4
    stripe_num = (luma_y + 8) // 64
    sx = P['subx'] if plane else 0
    sy = P['suby'] if plane else 0
    G = {}
    G['ssy'] = (-8 + stripe_num * 64) >> sy
    G['sey'] = G['ssy'] + (64 >> sy) - 1
    unit_size = P['usize'][plane]
    unit_rows = count_units_in_frame(unit_size, round2(P['fh'], sy))
    unit_cols = count_units_in_frame(unit_size, round2(P['uw'], sx))
    unit_row = min(unit_rows - 1, ((row * 4 + 8) >> sy) // unit_size)
    unit_col = min(unit_cols - 1, ((col * 4) >> sx) // unit_size)
    G['pex'] = round2(P['uw'], sx) - 1
    G['pey'] = round2(P['fh'], sy) - 1
    x = (col * 4) >> sx
    y = (row * 4) >> sy
    w = min(4 >> sx, G['pex'] - x + 1)
    h = min(4 >> sy, G['pey'] - y + 1)
    G.update(curr=curr[plane], cdef=cdef[plane], bd=bd)
    unit = P['units'][plane][unit_row][unit_col]
    if unit[0] == RESTORE_WIENER:
        wiener_filter(G, lr[plane], unit, x, y, w, h)
    elif unit[0] == RESTORE_SGRPROJ:
        self_guided_filter(G, lr[plane], unit, x, y, w, h)


def get_source_sample(G, x, y):
    x = min(G['pex'], x)
    x = max(0, x)
    y = min(G['pey'], y)
    y = max(0, y)
    if y < G['ssy']:
        y = max(G['ssy'] - 2, y)
        return G['curr'][y][x]
    elif y > G['sey']:
        y = min(G['sey'] + 2, y)
        return G['curr'][y][x]
    return G['cdef'][y][x]


def wiener_coefficient(coeff):
    f = [0] * 7
    f[3] = 128
    for i in range(3):
        f[i] = coeff[i]
        f[6 - i] = coeff[i]
        f[3] -= 2 * coeff[i]
    return f


def wiener_filter(G, out, unit, x, y, w, h):
    bd = G['bd']
    inter_round0 = 5 if bd == 12 else 3                   # 7.11.3.2, isCompound = 0
    inter_round1 = 9 if bd == 12 else 11
    vfilter = wiener_coefficient(unit[1][0])
    hfilter = wiener_coefficient(unit[1][1])
    offset = 1 << (bd + FILTER_BITS - inter_round0 - 1)
    limit = (1 << (bd + 1 + FILTER_BITS - inter_round0)) - 1
    inter = [[0] * w for _ in range(h + 6)]
    for r in range(h + 6):
        for c in range(w):
            s = 0
            for t in range(7):
                s += hfilter[t] * get_source_sample(G, x + c + t - 3, y + r - 3)
            v = round2(s, inter_round0)
            inter[r][c] = clip3(-offset, limit - offset, v)
    for r in range(h):
        for c in range(w):
            s = 0
            for t in range(7):
                s += vfilter[t] * inter[r + t][c]
            v = round2(s, inter_round1)
            out[y + r][x + c] = clip3(0, (1 << bd) - 1, v)


def box_filter(G, x, y, w, h, sset, pss):
    bd = G['bd']
    r = SGR_PARAMS[sset][pss * 2 + 0]
    if r == 0:
        return None
    eps = SGR_PARAMS[sset][pss * 2 + 1]
    n = (2 * r + 1) * (2 * r + 1)
    n2e = n * n * eps
    s = ((1 << 20) + n2e // 2) // n2e
    A, B = {}, {}
    for i in range(-1, h + 1):
        for j in range(-1, w + 1):
            a = b = 0
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    cv = get_source_sample(G, x + j + dx, y + i + dy)
                    a += cv * cv
                    b += cv
            a = round2(a, 2 * (bd - 8))
            d = round2(b, bd - 8)
            p = max(0, a * n - d * d)
            z = round2(p * s, 20)
            if z >= 255:
                a2 = 256
            elif z == 0:
                a2 = 1
            else:
                a2 = ((z << 8) + (z // 2)) // (z + 1)
            one_over_n = ((1 << 12) + (n // 2)) // n
            b2 = ((1 << 8) - a2) * b * one_over_n
            A[(i, j)] = a2
            B[(i, j)] = round2(b2, 12)
    F = [[0] * w for _ in range(h)]
    for i in range(h):
        shift = 4 if (pss == 0 and (i & 1)) else 5
        for j in range(w):
            a = b = 0
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if pss == 0:
                        weight = (6 if dx == 0 else 5) if ((i + dy) & 1) else 0
                    else:
                        weight = 4 if (dx == 0 or dy == 0) else 3
                    a += weight * A[(i + dy, j + dx)]
                    b += weight * B[(i + dy, j + dx)]
            v = a * G['cdef'][y + i][x + j] + b
            F[i][j] = round2(v, 8 + shift - 4)
    return F


def self_guided_filter(G, out, unit, x, y, w, h):
    bd = G['bd']
    sset = unit[1]
    flt0 = box_filter(G, x, y, w, h, sset, 0)
    flt1 = box_filter(G, x, y, w, h, sset, 1)
    w0, w1 = unit[2]
    w2 = (1 << 7) - w0 - w1
    r0 = SGR_PARAMS[sset][0]
    r1 = SGR_PARAMS[sset][2]
    for i in range(h):
        for j in range(w):
            u = G['cdef'][y + i][x + j] << 4
            v = w1 * u
            v += w0 * flt0[i][j] if r0 else w0 * u
            v += w2 * flt1[i][j] if r1 else w2 * u
            s = round2(v, 4 + 7)
            out[y + i][x + j] = clip3(0, (1 << bd) - 1, s)


def lr_cases():
    """Each case: a frame (luma uw x fh), its format, and per plane a FrameRestorationType, a unit size and each
    unit's (type, wiener [[v0,v1,v2],[h0,h1,h2]] | sgr set, xqd). Units are listed row by row, 2 x 2 everywhere."""
    W = RESTORE_WIENER
    G = RESTORE_SGRPROJ
    N = RESTORE_NONE
    return [
        ('420 b8 100x150', dict(uw=100, fh=150, np=3, subx=1, suby=1, bd=8,
                                rtype=[RESTORE_SWITCHABLE, W, G], usize=[64, 32, 32],
                                units=[[[(W, [[3, -7, 15], [-2, 10, -20]]), (G, 5, (-50, 60))],
                                        [(G, 12, (0, 40)), (N,)]],
                                       [[(W, [[0, 5, -12], [0, -3, 8]]), (W, [[0, 2, -6], [0, -4, 14]])],
                                        [(W, [[0, -1, 3], [0, 6, -17]]), (W, [[0, 0, 0], [0, 1, 2]])]],
                                       [[(G, 0, (-30, 50)), (G, 14, (-20, 95))],
                                        [(G, 9, (10, 20)), (G, 11, (0, 64))]]])),
        ('422 b12 180x140', dict(uw=180, fh=140, np=3, subx=1, suby=0, bd=12,
                                 rtype=[W, G, RESTORE_SWITCHABLE], usize=[64, 64, 64],
                                 units=[[[(W, [[1, -4, 9], [4, -12, 30]]), (W, [[-3, 8, -18], [2, 0, -5]]),
                                          (W, [[0, -2, 4], [-5, 11, -16]])],
                                         [(W, [[2, 2, 2], [-1, -1, -1]]), (W, [[0, 9, -2], [3, -9, 20]]),
                                          (W, [[-4, 6, -9], [1, 3, -12]])]],
                                        [[(G, 3, (-96, 31))], [(G, 15, (40, 88))]],
                                        [[(G, 2, (-60, 70))], [(W, [[0, 3, -11], [0, -2, 7]])]]])),
        ('444 b10 200x80', dict(uw=200, fh=80, np=3, subx=0, suby=0, bd=10,
                                rtype=[G, RESTORE_SWITCHABLE, W], usize=[128, 128, 128],
                                units=[[[(G, 4, (-40, 50)), (G, 13, (0, 72))]],
                                       [[(W, [[0, 4, -9], [0, -6, 10]]), (G, 8, (12, -20))]],
                                       [[(W, [[0, -3, 7], [0, 2, -4]]), (W, [[0, 1, 1], [0, 5, -13]])]]])),
        ('mono b8 70x200', dict(uw=70, fh=200, np=1, subx=1, suby=1, bd=8,
                                rtype=[RESTORE_SWITCHABLE], usize=[256],
                                units=[[[(G, 6, (-25, 45))]]])),
    ]


def lr_frames(P):
    pw = [P['uw']] + [round2(P['uw'], P['subx'])] * (P['np'] - 1)
    ph = [P['fh']] + [round2(P['fh'], P['suby'])] * (P['np'] - 1)
    curr = [[[tex(1 + 10 * p, x, y, P['bd']) for x in range(pw[p])] for y in range(ph[p])] for p in range(P['np'])]
    cdef = [[[tex(2 + 10 * p, x, y, P['bd']) for x in range(pw[p])] for y in range(ph[p])] for p in range(P['np'])]
    return curr, cdef, pw, ph


def run_lr():
    print('# LR — av1_lr_process (7.17): per plane, digest = sum of ((y * pw + x) % 1009 + 1) * LrFrame[y][x]')
    for name, P in lr_cases():
        curr, cdef, pw, ph = lr_frames(P)
        lr = [[row[:] for row in cdef[p]] for p in range(P['np'])]   # LrFrame = a copy of UpscaledCdefFrame
        lr_process(curr, cdef, lr, P)
        digs = []
        for p in range(P['np']):
            digs.append(sum(((y * pw[p] + x) % 1009 + 1) * lr[p][y][x] for y in range(ph[p]) for x in range(pw[p])))
        print('%-16s %s' % (name, ' '.join('%d' % d for d in digs)))
        spots = []
        for p in range(P['np']):
            for (x, y) in ((0, 0), (pw[p] - 1, ph[p] - 1), (pw[p] // 2, ph[p] // 2), (3, ph[p] - 2)):
                spots.append('p%d(%d,%d)=%d' % (p, x, y, lr[p][y][x]))
        print('    ' + ' '.join(spots))


if __name__ == '__main__':
    which = sys.argv[1:] or ['--deblock', '--cdef', '--lr']
    if '--deblock' in which:
        run_deblock()
    if '--cdef' in which:
        run_cdef()
    if '--lr' in which:
        run_lr()
