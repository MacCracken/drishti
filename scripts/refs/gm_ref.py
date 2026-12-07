#!/usr/bin/env python3
# gm_ref.py — libaom's global motion estimation at good quality speed 6, transcribed (0.8.10 bite 12).
#
# The spec decides no global motion: a frame header codes gm_params[ ref ] (5.9.24) and every GLOBALMV block warps
# with them (7.11.3.1). What libaom's encoder codes is its estimate, and this is that estimate, transcribed from
# ref/aom (95f2f18) — the oracle for src/av1_enc_gm.cyr, held in turn to libaom's own compiled code by --libaom
# (gm_libaom.c, built against ref/aom-build/libaom.a with AOM_SIMD_CAPS_MASK=0, the C paths):
#   aom_dsp/pyramid.c          the 8-bit luma pyramid: levels min(12, max(msb(min(w, h)) - 3, 1)), each from the
#                              last by av1/common/resize.c down2_symeven ({56, 12, -3, -1}, rows then columns)
#   third_party/fastfeat       FAST-9 corners (the segment test: 9 contiguous of the 16 circle samples all brighter
#                              than p + b or all darker than p - b), their scores by fast9_corner_score's binary
#                              search, and nonmax.c's suppression; corner_detect.c keeps at most MAX_CORNERS by score
#   aom_dsp/flow_estimation/disflow.c   the DIS flow field, coarse to fine down to pyramid level 1, then each
#                              corner's flow interpolated (bicubic) and refined on level 0: the correspondences
#   aom_dsp/flow_estimation/ransac.c    ROTZOOM by RANSAC (av1/encoder/random.h lcg_pick, seeded by the count),
#                              mathutils.h's least squares
#   av1/encoder/global_motion.c         av1_convert_model_to_params, the inlier segment map, the identity's and the
#                              warp's segmented SAD, av1_is_enough_erroradvantage
#   av1/encoder/global_motion_facade.c  compute_global_motion_for_ref_frame and gm_get_params_cost
# Every double operation is done in the order libaom's C does it: Python floats are IEEE doubles, and libaom's
# -std=c11 build contracts no multiply-add, so each result is the same double.
#
# Usage:
#   gm_ref.py             the known answers for tests/av1_enc_gm.tcyr (the generated pictures below)
#   gm_ref.py --libaom    every stage held to libaom's own code on generated pictures (needs ref/aom-build)
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
from warp_driver_ref import warp_pred_block   # the spec warp (7.11.3.5), verified against the decoder
from setup_shear_ref import setup_shear       # setupShear (7.11.3.6): warpValid and the four shears

WARPEDMODEL_PREC_BITS = 16
GM_TRANS_PREC_BITS = 6
GM_ABS_TRANS_BITS = 12
GM_ALPHA_PREC_BITS = 15
GM_ABS_ALPHA_BITS = 12
GM_TRANS_PREC_DIFF = WARPEDMODEL_PREC_BITS - GM_TRANS_PREC_BITS
GM_ALPHA_PREC_DIFF = WARPEDMODEL_PREC_BITS - GM_ALPHA_PREC_BITS
GM_TRANS_DECODE_FACTOR = 1 << GM_TRANS_PREC_DIFF
GM_ALPHA_DECODE_FACTOR = 1 << GM_ALPHA_PREC_DIFF
GM_TRANS_MAX = 1 << GM_ABS_TRANS_BITS
GM_ALPHA_MAX = 1 << GM_ABS_ALPHA_BITS
SUBEXPFIN_K = 3
AV1_PROB_COST_SHIFT = 9
IDENTITY, TRANSLATION, ROTZOOM, AFFINE = 0, 1, 2, 3

# pyramid.h / disflow.h / disflow.c / corner_detect.h / ransac.c / global_motion*.h
MIN_PYRAMID_SIZE_LOG2 = 3
DISFLOW_PYRAMID_LEVELS = 12
DOWNSAMPLE_LEVEL = 2               # speed_features.c: gm_sf.downsample_level at speed 6
FAST_BARRIER = 18
MAX_CORNERS = 4096
PATCH = 8                          # DISFLOW_PATCH_SIZE
PATCH_CENTER = PATCH // 2 - 1      # DISFLOW_PATCH_CENTER
DERIV_SCALE_LOG2 = 3
STEP_THRESH = 1.0 / 8.0            # DISFLOW_STEP_SIZE_THRESOLD
MAX_ITR = 4
INTERP_BITS = 14
DOWNSAMPLE_SHIFT = 3
BORDER_INNER = (PATCH >> 1) >> DOWNSAMPLE_SHIFT     # 0
BORDER_OUTER = 2
UPSAMPLE_CENTER_OFFSET = ((1 << DOWNSAMPLE_SHIFT) - 1) // 2   # 3
UPSCALE = [[-3 / 128., 29 / 128., 111 / 128., -9 / 128.], [-9 / 128., 111 / 128., 29 / 128., -3 / 128.]]
INLIER_THRESHOLD_SQUARED = 1.25 * 1.25
NUM_TRIALS = 20
NUM_REFINES = 5
MINPTS = 2                         # ROTZOOM
MINPTS_MULTIPLIER = 5
WARP_ERROR_BLOCK_LOG = 5
WARP_ERROR_BLOCK = 32
FEAT_COUNT_TR = 3
SEG_COUNT_TR = 48
ERRORADV_TR = 0.65                 # erroradv_tr[ 0 ]: gm_erroradv_tr_level 0 below 720p
ERRORADV_PROD_TR = 20000.0


def msb(n):
    return n.bit_length() - 1


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def floor_int(x):
    # (int)floor(x) for the finite doubles the flow reaches
    i = int(x)
    if float(i) > x:
        i -= 1
    return i


def rint(x):
    # C rint under round-to-nearest-even (Python's round on a float is that)
    return round(x)


def to_int32(x):
    # (int32_t)x on x86-64: cvttsd2si truncates, and a value outside int32 (or NaN) becomes INT32_MIN
    if x != x or x >= 2147483648.0 or x <= -2147483649.0:
        return -2147483648
    return int(x)


# ---- the pyramid (pyramid.c fill_pyramid, resize.c av1_resize_plane_to_half / down2_symeven) ----
DOWN2 = [56, 12, -3, -1]


def down2_symeven(inp, length):
    # the three parts of down2_symeven read the same samples as this clamped form (each part's clamps are the only
    # ones its indices need); start_offset 0, FILTER_BITS 7
    out = []
    i = 0
    while i < length:
        s = 1 << 6
        for j in range(4):
            s += (inp[max(i - j, 0)] + inp[min(i + 1 + j, length - 1)]) * DOWN2[j]
        s >>= 7
        out.append(clamp(s, 0, 255))
        i += 2
    return out


def pyramid_levels(w, h):
    return min(DISFLOW_PYRAMID_LEVELS, max(msb(min(w, h)) - MIN_PYRAMID_SIZE_LOG2, 1))


def pyramid(luma, w, h, bd, n_levels):
    # layer 0: the luma at 8 bits (pyr_row[ x ] = frame_row[ x ] >> (bit_depth - 8)); each layer (w >> L) x (h >> L)
    # from the last's top-left (2 (w >> L)) x (2 (h >> L)) samples. Layers are lists of rows.
    sh = bd - 8
    layers = [[[v >> sh for v in row] for row in luma]]
    for lv in range(1, n_levels):
        tw, th = w >> lv, h >> lv
        prev = layers[lv - 1]
        inter = [down2_symeven(prev[r][:2 * tw], 2 * tw) for r in range(2 * th)]
        cols = [down2_symeven([inter[r][c] for r in range(2 * th)], 2 * th) for c in range(tw)]
        layers.append([[cols[c][r] for c in range(tw)] for r in range(th)])
    return layers


def px(layer, w, h, x, y):
    # a layer's border is its edge replicated (pyramid.c fill_border, aom_extend_frame_borders for layer 0)
    return layer[clamp(y, 0, h - 1)][clamp(x, 0, w - 1)]


# ---- FAST-9 (third_party/fastfeat) ----
CIRCLE = [(0, 3), (1, 3), (2, 2), (3, 1), (3, 0), (3, -1), (2, -2), (1, -3), (0, -3), (-1, -3), (-2, -2),
          (-3, -1), (-3, 0), (-3, 1), (-2, 2), (-1, 3)]   # make_offsets: (dx, dy)


def fast9_is_corner(img, x, y, b):
    p = img[y][x]
    cb = p + b
    c_b = p - b
    ring = [img[y + dy][x + dx] for (dx, dy) in CIRCLE]
    for test in (lambda v: v > cb, lambda v: v < c_b):
        run = 0
        for k in range(32):
            if test(ring[k & 15]):
                run += 1
                if run >= 9:
                    return True
            else:
                run = 0
    return False


def fast9_score(img, x, y, bstart):
    bmin, bmax = bstart, 255
    b = (bmax + bmin) // 2
    while True:
        if fast9_is_corner(img, x, y, b):
            bmin = b
        else:
            bmax = b
        if bmin == bmax - 1 or bmin == bmax:
            return bmin
        b = (bmin + bmax) // 2


def nonmax(corners, scores):
    sz = len(corners)
    if sz < 1:
        return [], []
    last_row = corners[-1][1]
    row_start = [-1] * (last_row + 1)
    prev_row = -1
    for i in range(sz):
        if corners[i][1] != prev_row:
            row_start[corners[i][1]] = i
            prev_row = corners[i][1]
    out, out_s = [], []
    point_above = 0
    point_below = 0
    for i in range(sz):
        score = scores[i]
        px_, py_ = corners[i]
        if i > 0 and corners[i - 1][0] == px_ - 1 and corners[i - 1][1] == py_ and scores[i - 1] >= score:
            continue
        if i < sz - 1 and corners[i + 1][0] == px_ + 1 and corners[i + 1][1] == py_ and scores[i + 1] >= score:
            continue
        sup = False
        if py_ > 0 and row_start[py_ - 1] != -1:
            if corners[point_above][1] < py_ - 1:
                point_above = row_start[py_ - 1]
            while corners[point_above][1] < py_ and corners[point_above][0] < px_ - 1:
                point_above += 1
            j = point_above
            while corners[j][1] < py_ and corners[j][0] <= px_ + 1:
                x = corners[j][0]
                if (x == px_ - 1 or x == px_ or x == px_ + 1) and scores[j] >= score:
                    sup = True
                    break
                j += 1
        if sup:
            continue
        if py_ + 1 < last_row + 1 and row_start[py_ + 1] != -1 and point_below < sz:
            if corners[point_below][1] < py_ + 1:
                point_below = row_start[py_ + 1]
            while point_below < sz and corners[point_below][1] == py_ + 1 and corners[point_below][0] < px_ - 1:
                point_below += 1
            j = point_below
            while j < sz and corners[j][1] == py_ + 1 and corners[j][0] <= px_ + 1:
                x = corners[j][0]
                if (x == px_ - 1 or x == px_ or x == px_ + 1) and scores[j] >= score:
                    sup = True
                    break
                j += 1
        if sup:
            continue
        out.append(corners[i])
        out_s.append(scores[i])
    return out, out_s


def fast9_detect_nonmax(img, w, h, b):
    corners = []
    for y in range(3, h - 3):
        for x in range(3, w - 3):
            if fast9_is_corner(img, x, y, b):
                corners.append((x, y))
    scores = [fast9_score(img, x, y, b) for (x, y) in corners]
    return nonmax(corners, scores)


def corner_list(layers, w, h):
    # corner_detect.c compute_corner_list at downsample_level 2 (clamped to the pyramid), in level-0 samples
    lv = min(DOWNSAMPLE_LEVEL + 1, len(layers)) - 1
    lw, lh = w >> lv, h >> lv
    pts, scores = fast9_detect_nonmax(layers[lv], lw, lh, FAST_BARRIER)
    if len(pts) <= MAX_CORNERS:
        return [(x << lv, y << lv) for (x, y) in pts]
    hist = [0] * 256
    for s in scores:
        hist[s] += 1
    threshold, found = -1, 0
    for bucket in range(255, -1, -1):
        if found + hist[bucket] > MAX_CORNERS:
            threshold = bucket
            break
        found += hist[bucket]
    return [(x << lv, y << lv) for (x, y), s in zip(pts, scores) if s > threshold]


# ---- DIS flow (disflow.c) ----
def cubic_kernel_dbl(x):
    x2 = x * x
    x3 = x2 * x
    return [-0.5 * x + x2 - 0.5 * x3, 1.0 - 2.5 * x2 + 1.5 * x3, 0.5 * x + 2.0 * x2 - 1.5 * x3,
            -0.5 * x2 + 0.5 * x3]


def cubic_kernel_int(x):
    return [int(rint(k * (1 << INTERP_BITS))) for k in cubic_kernel_dbl(x)]


def cubic_dbl(p, k):
    return k[0] * p[0] + k[1] * p[1] + k[2] * p[2] + k[3] * p[3]


def sobel(layer, lw, lh, x, y, d):
    # sobel_filter on the 8x8 patch at (x, y): dir 1 is d/dx ({1, 0, -1} across, {1, 2, 1} down), dir 0 d/dy
    a, bk = [1, 0, -1], [1, 2, 1]
    hk = a if d else bk
    vk = bk if d else a
    tmp = {}
    for yy in range(-1, PATCH + 1):
        for xx in range(PATCH):
            tmp[(yy, xx)] = sum(hk[k] * px(layer, lw, lh, x + xx + k - 1, y + yy) for k in range(3))
    out = [0] * (PATCH * PATCH)
    for yy in range(PATCH):
        for xx in range(PATCH):
            v = sum(vk[k] * tmp[(yy + k - 1, xx)] for k in range(3))
            out[yy * PATCH + xx] = ((v + 32768) & 0xFFFF) - 32768   # int16_t
    return out


def flow_vector(src, ref, lw, lh, x, y, u, v, dx, dy):
    u_int = floor_int(u)
    v_int = floor_int(v)
    hk = cubic_kernel_int(u - float(floor_int(u)))
    vk = cubic_kernel_int(v - float(floor_int(v)))
    x0 = clamp(x + u_int, -9, lw)
    y0 = clamp(y + v_int, -9, lh)
    tmp = {}
    for i in range(-1, PATCH + 2):
        yw = y0 + i
        for j in range(PATCH):
            xw = x0 + j
            arr = [px(ref, lw, lh, xw - 1 + t, yw) for t in range(4)]
            s = hk[0] * arr[0] + hk[1] * arr[1] + hk[2] * arr[2] + hk[3] * arr[3]
            tmp[(i, j)] = (s + (1 << (INTERP_BITS - 6 - 1))) >> (INTERP_BITS - 6)
    b0 = b1 = 0
    rb = INTERP_BITS + 6 - DERIV_SCALE_LOG2
    for i in range(PATCH):
        for j in range(PATCH):
            arr = [tmp[(i - 1, j)], tmp[(i, j)], tmp[(i + 1, j)], tmp[(i + 2, j)]]
            r = vk[0] * arr[0] + vk[1] * arr[1] + vk[2] * arr[2] + vk[3] * arr[3]
            warped = (r + (1 << (rb - 1))) >> rb
            dt = warped - (px(src, lw, lh, x + j, y + i) << 3)
            b0 += dx[i * PATCH + j] * dt
            b1 += dy[i * PATCH + j] * dt
    return b0, b1


def flow_at_point(src, ref, x, y, lw, lh, u, v):
    dx = sobel(src, lw, lh, x, y, 1)
    dy = sobel(src, lw, lh, x, y, 0)
    t0 = t1 = t3 = 0
    for k in range(PATCH * PATCH):
        t0 += dx[k] * dx[k]
        t1 += dx[k] * dy[k]
        t3 += dy[k] * dy[k]
    m0, m1, m2, m3 = float(t0 + 1), float(t1), float(t1), float(t3 + 1)
    det = (m0 * m3) - (m1 * m2)
    det_inv = 1 / det
    i0, i1, i2, i3 = m3 * det_inv, -m1 * det_inv, -m2 * det_inv, m0 * det_inv
    for _ in range(MAX_ITR):
        b0, b1 = flow_vector(src, ref, lw, lh, x, y, u, v, dx, dy)
        su = i0 * float(b0) + i1 * float(b1)
        sv = i2 * float(b0) + i3 * float(b1)
        u += clamp(su * 1.0, -2.0, 2.0)
        v += clamp(sv * 1.0, -2.0, 2.0)
        if abs(su) + abs(sv) < STEP_THRESH:
            break
    return u, v


class Flow:
    # alloc_flow_field: the level-0 field (w >> 3) x (h >> 3), stride width + 4, two border columns and rows each
    # side, calloc'd; u and v share one layout. Indexed as C indexes it (row * stride + col from the field's origin).
    def __init__(self, w, h):
        self.width = w >> DOWNSAMPLE_SHIFT
        self.height = h >> DOWNSAMPLE_SHIFT
        self.stride = self.width + 2 * BORDER_OUTER
        size = self.stride * (self.height + 2 * BORDER_OUTER)
        self.org = BORDER_OUTER * self.stride + BORDER_OUTER
        self.u = [0.0] * size
        self.v = [0.0] * size


def fill_borders(f, org, width, height, stride):
    left, right, top, bottom = BORDER_INNER, width - BORDER_INNER - 1, BORDER_INNER, height - BORDER_INNER - 1
    for i in range(top, bottom + 1):
        lv = f[org + i * stride + left]
        for j in range(-BORDER_OUTER, left):
            f[org + i * stride + j] = lv
    for i in range(top, bottom + 1):
        rv = f[org + i * stride + right]
        for j in range(right + 1, width + BORDER_OUTER):
            f[org + i * stride + j] = rv
    tr = org + top * stride - BORDER_OUTER
    for i in range(-BORDER_OUTER, top):
        r = org + i * stride - BORDER_OUTER
        f[r:r + width + 2 * BORDER_OUTER] = f[tr:tr + width + 2 * BORDER_OUTER]
    br = org + bottom * stride - BORDER_OUTER
    for i in range(bottom + 1, height + BORDER_OUTER):
        r = org + i * stride - BORDER_OUTER
        f[r:r + width + 2 * BORDER_OUTER] = f[br:br + width + 2 * BORDER_OUTER]


def upscale(f, org, cw, ch, stride, tmp, torg):
    half = 2
    for i in range(ch):
        for j in range(cw):
            left = 0.0
            for k in range(-half, half):
                left += f[org + i * stride + (j + k)] * UPSCALE[0][k + half]
            tmp[torg + i * stride + 2 * j] = 2.0 * left
            right = 0.0
            for k in range(-(half - 1), half + 1):
                right += f[org + i * stride + (j + k)] * UPSCALE[1][k + (half - 1)]
            tmp[torg + i * stride + 2 * j + 1] = 2.0 * right
    for i in range(-BORDER_OUTER, 0):
        tmp[torg + i * stride:torg + i * stride + 2 * cw] = tmp[torg:torg + 2 * cw]
    for i in range(ch, ch + BORDER_OUTER):
        b = torg + (ch - 1) * stride
        tmp[torg + i * stride:torg + i * stride + 2 * cw] = tmp[b:b + 2 * cw]
    for i in range(ch):
        for j in range(2 * cw):
            top = 0.0
            for k in range(-half, half):
                top += tmp[torg + (i + k) * stride + j] * UPSCALE[0][k + half]
            f[org + (2 * i) * stride + j] = top
            bot = 0.0
            for k in range(-(half - 1), half + 1):
                bot += tmp[torg + (i + k) * stride + j] * UPSCALE[1][k + (half - 1)]
            f[org + (2 * i + 1) * stride + j] = bot


def flow_field(src_l, ref_l, w, h, n_levels, flow):
    st = flow.stride
    tmp, torg = None, 0
    if n_levels >= 2:
        l1h = (h >> 1) >> DOWNSAMPLE_SHIFT
        tmp = [0.0] * ((l1h + 2 * BORDER_OUTER) * st)
        torg = BORDER_OUTER * st
    for lv in range(n_levels - 1, 0, -1):
        cw, ch = w >> lv, h >> lv
        fw, fh = cw >> DOWNSAMPLE_SHIFT, ch >> DOWNSAMPLE_SHIFT
        for i in range(BORDER_INNER, fh - BORDER_INNER):
            for j in range(BORDER_INNER, fw - BORDER_INNER):
                idx = flow.org + i * st + j
                cx = (j << DOWNSAMPLE_SHIFT) + UPSAMPLE_CENTER_OFFSET - PATCH_CENTER
                cy = (i << DOWNSAMPLE_SHIFT) + UPSAMPLE_CENTER_OFFSET - PATCH_CENTER
                flow.u[idx], flow.v[idx] = flow_at_point(src_l[lv], ref_l[lv], cx, cy, cw, ch,
                                                         flow.u[idx], flow.v[idx])
        fill_borders(flow.u, flow.org, fw, fh, st)
        fill_borders(flow.v, flow.org, fw, fh, st)
        upscale(flow.u, flow.org, fw, fh, st, tmp, torg)
        upscale(flow.v, flow.org, fw, fh, st, tmp, torg)
        uw, uh = fw << 1, fh << 1
        nw, nh = (w >> (lv - 1)) >> DOWNSAMPLE_SHIFT, (h >> (lv - 1)) >> DOWNSAMPLE_SHIFT
        if nw > uw:
            for i in range(uh):
                ix = flow.org + i * st + uw
                flow.u[ix] = flow.u[ix - 1]
                flow.v[ix] = flow.v[ix - 1]
        if nh > uh:
            for j in range(nw):
                ix = flow.org + uh * st + j
                flow.u[ix] = flow.u[ix - st]
                flow.v[ix] = flow.v[ix - st]


def bicubic_one(f, base, stride, hk, vk):
    t = [cubic_dbl([f[base + i * stride - 1 + q] for q in range(4)], hk) for i in range(-1, 3)]
    return cubic_dbl(t, vk)


def correspondences(src_l, ref_l, w, h, corners, flow):
    out = []
    for (x0, y0) in corners:
        x = x0 - UPSAMPLE_CENTER_OFFSET
        y = y0 - UPSAMPLE_CENTER_OFFSET
        fx = x >> DOWNSAMPLE_SHIFT
        sx = (x & 7) / 8.0
        fy = y >> DOWNSAMPLE_SHIFT
        sy = (y & 7) / 8.0
        if fx < 1 or fx + 2 >= flow.width:
            continue
        if fy < 1 or fy + 2 >= flow.height:
            continue
        hk = cubic_kernel_dbl(sx)
        vk = cubic_kernel_dbl(sy)
        base = flow.org + fy * flow.stride + fx
        u = bicubic_one(flow.u, base, flow.stride, hk, vk)
        v = bicubic_one(flow.v, base, flow.stride, hk, vk)
        u, v = flow_at_point(src_l[0], ref_l[0], x0 - PATCH_CENTER, y0 - PATCH_CENTER, w, h, u, v)
        out.append((float(x0), float(y0), x0 + u, y0 + v))
    return out


# ---- RANSAC (ransac.c, random.h, mathutils.h) ----
def lcg_randint(state, n):
    state[0] = (state[0] * 1103515245 + 12345) & 0xFFFFFFFF
    return (state[0] * n) >> 32


def lcg_pick(n, k, state):
    out = []
    for _ in range(k):
        while True:
            v = lcg_randint(state, n)
            if v not in out:
                break
        out.append(v)
    return out


def linsolve(n, A, b):
    x = [0.0] * n
    for k in range(n - 1):
        for i in range(n - 1, k, -1):
            if abs(A[(i - 1) * n + k]) < abs(A[i * n + k]):
                for j in range(n):
                    A[i * n + j], A[(i - 1) * n + j] = A[(i - 1) * n + j], A[i * n + j]
                b[i], b[i - 1] = b[i - 1], b[i]
        for i in range(k, n - 1):
            if abs(A[k * n + k]) < 1.0E-16:
                return None
            c = A[(i + 1) * n + k] / A[k * n + k]
            for j in range(n):
                A[(i + 1) * n + j] -= c * A[k * n + j]
            b[i + 1] -= c * b[k]
    for i in range(n - 1, -1, -1):
        if abs(A[i * n + i]) < 1.0E-16:
            return None
        c = 0.0
        for j in range(i + 1, n):
            c += A[i * n + j] * x[j]
        x[i] = (b[i] - c) / A[i * n + i]
    return x


def find_rotzoom(pts, idx):
    mat = [0.0] * 16
    y = [0.0] * 4

    def acc(a, bv):
        for i in range(4):
            for j in range(4):
                mat[i * 4 + j] += a[i] * a[j]
        for i in range(4):
            y[i] += a[i] * bv

    for i in idx:
        sx, sy, dx, dy = pts[i]
        acc([1.0, 0.0, sx, sy], dx)
        acc([0.0, 1.0, sy, -sx], dy)
    x = linsolve(4, mat, y)
    if x is None:
        return None
    return [x[0], x[1], x[2], x[3], -x[3], x[2]]


def score_affine(mat, pts):
    inl, sse = [], 0.0
    for i, (x1, y1, x2, y2) in enumerate(pts):
        pxv = mat[2] * x1 + mat[3] * y1 + mat[0]
        pyv = mat[4] * x1 + mat[5] * y1 + mat[1]
        ddx = pxv - x2
        ddy = pyv - y2
        e = ddx * ddx + ddy * ddy
        if e < INLIER_THRESHOLD_SQUARED:
            inl.append(i)
            sse += e
    return inl, sse


def better(n_a, sse_a, n_b, sse_b):
    if n_a > n_b:
        return True
    if n_a < n_b:
        return False
    return sse_a < sse_b


def ransac_rotzoom(pts):
    # ransac_internal for one desired motion. Returns (params, inlier points as (rint x, rint y)) or None
    n = len(pts)
    if n < MINPTS * MINPTS_MULTIPLIER or n == 0:
        return None
    min_inliers = max(int(0.1 * n), MINPTS)
    state = [n & 0xFFFFFFFF]
    best_n, best_sse, best_inl = 0, 0.0, []
    params = None
    for _ in range(NUM_TRIALS):
        idx = lcg_pick(n, MINPTS, state)
        p = find_rotzoom(pts, idx)
        if p is None:
            continue
        params = p
        inl, sse = score_affine(p, pts)
        if len(inl) < min_inliers:
            continue
        if better(len(inl), sse, best_n, best_sse):
            best_n, best_sse, best_inl = len(inl), sse, inl
    if best_n <= 0:
        return None
    for _ in range(NUM_REFINES):
        p = find_rotzoom(pts, best_inl)
        if p is None:
            return None
        params = p
        inl, sse = score_affine(p, pts)
        if len(inl) > best_n:
            best_n, best_sse, best_inl = len(inl), sse, inl
        else:
            break
    return params, [(rint(pts[i][0]), rint(pts[i][1])) for i in best_inl]


# ---- the model's parameters and its test (global_motion.c, global_motion_facade.c) ----
def convert_to_params(p):
    m = [0] * 6
    m[0] = to_int32(_floor(p[0] * (1 << GM_TRANS_PREC_BITS) + 0.5))
    m[1] = to_int32(_floor(p[1] * (1 << GM_TRANS_PREC_BITS) + 0.5))
    m[0] = clamp(m[0], -GM_TRANS_MAX, GM_TRANS_MAX) * GM_TRANS_DECODE_FACTOR
    m[1] = clamp(m[1], -GM_TRANS_MAX, GM_TRANS_MAX) * GM_TRANS_DECODE_FACTOR
    for i in range(2, 6):
        diag = (1 << GM_ALPHA_PREC_BITS) if i in (2, 5) else 0
        v = to_int32(_floor(p[i] * (1 << GM_ALPHA_PREC_BITS) + 0.5))
        v = clamp(wrap32(v - diag), -GM_ALPHA_MAX, GM_ALPHA_MAX)   # int32_t arithmetic: INT32_MIN - diag wraps
        m[i] = (v + diag) * GM_ALPHA_DECODE_FACTOR
    return m


def wrap32(v):
    return ((v + 2147483648) & 0xFFFFFFFF) - 2147483648


def _floor(x):
    # floor() of a double, as a double (NaN and the infinities pass through)
    if x != x or x in (float("inf"), float("-inf")) or abs(x) >= 4503599627370496.0:
        return x
    i = int(x)
    if float(i) > x:
        i -= 1
    return float(i)


def wmtype(m):
    one = 1 << WARPEDMODEL_PREC_BITS
    if m[5] == one and m[4] == 0 and m[2] == one and m[3] == 0:
        return IDENTITY if (m[1] == 0 and m[0] == 0) else TRANSLATION
    if m[2] == m[5] and m[3] == -m[4]:
        return ROTZOOM
    return AFFINE


def shear_ok(m):
    # av1_get_shear_params: wmmat[ 2 ] > 0, then setupShear's warpValid
    return m[2] > 0 and setup_shear(m)[0] == 1


def segment_map(inliers, sw, sh):
    seg = [0] * (sw * sh)
    for (x, y) in inliers:
        k = (y >> WARP_ERROR_BLOCK_LOG) * sw + (x >> WARP_ERROR_BLOCK_LOG)
        seg[k] = (seg[k] + 1) & 255
    cnt = 0
    for k in range(sw * sh):
        seg[k] = 1 if seg[k] >= FEAT_COUNT_TR else 0
        cnt += seg[k]
    if cnt < SEG_COUNT_TR:
        seg = [1] * (sw * sh)
    return seg


def segmented_error(ref, src, w, h, seg, sw):
    tot = 0
    for i in range(0, h, WARP_ERROR_BLOCK):
        for j in range(0, w, WARP_ERROR_BLOCK):
            if not seg[(i >> WARP_ERROR_BLOCK_LOG) * sw + (j >> WARP_ERROR_BLOCK_LOG)]:
                continue
            pw, ph = min(WARP_ERROR_BLOCK, w - j), min(WARP_ERROR_BLOCK, h - i)
            for r in range(ph):
                for c in range(pw):
                    tot += abs(src[i + r][j + c] - ref[i + r][j + c])
    return tot


def warp_error(m, ref, src, w, h, bd, seg, sw, best):
    # warp_error / highbd_warp_error at n_refinements 0: the segments' SAD of the warp in raster order, INT64_MAX
    # once it passes best
    valid, sh = setup_shear(m)
    if not (m[2] > 0 and valid):
        return 2 ** 63 - 1
    tot = 0
    for i in range(0, h, WARP_ERROR_BLOCK):
        for j in range(0, w, WARP_ERROR_BLOCK):
            if not seg[(i >> WARP_ERROR_BLOCK_LOG) * sw + (j >> WARP_ERROR_BLOCK_LOG)]:
                continue
            ww, wh = min(WARP_ERROR_BLOCK, w - j), min(WARP_ERROR_BLOCK, h - i)
            pred = warp_pred_block(ref, w, h, j, i, ww, wh, 0, 0, m, sh[0], sh[1], sh[2], sh[3], bd)
            for r in range(wh):
                for c in range(ww):
                    tot += abs(src[i + r][j + c] - pred[r][c])
            if tot > best:
                return 2 ** 63 - 1
    return tot


def recenter_nonneg(r, v):
    if v > (r << 1):
        return v
    if v >= r:
        return (v - r) << 1
    return ((r - v) << 1) - 1


def recenter_finite_nonneg(n, r, v):
    if (r << 1) <= n:
        return recenter_nonneg(r, v)
    return recenter_nonneg(n - 1 - r, n - 1 - v)


def count_quniform(n, v):
    if n <= 1:
        return 0
    l = msb(n) + 1
    m = (1 << l) - n
    return l - 1 if v < m else l


def count_subexpfin(n, k, v):
    count, i, mk = 0, 0, 0
    while True:
        b = k + i - 1 if i else k
        a = 1 << b
        if n <= mk + 3 * a:
            return count + count_quniform(n - mk, v - mk)
        t = v >= mk + a
        count += 1
        if t:
            i += 1
            mk += a
        else:
            return count + b


def count_signed_refsubexpfin(n, k, ref, v):
    ref += n - 1
    v += n - 1
    sn = (n << 1) - 1
    return count_subexpfin(sn, k, recenter_finite_nonneg(sn, ref, v))


def params_cost(m, ref_m):
    # gm_get_params_cost for a ROTZOOM model (the only type the facade keeps), in 1/512 bits
    c = count_signed_refsubexpfin(GM_ALPHA_MAX + 1, SUBEXPFIN_K, (ref_m[2] >> GM_ALPHA_PREC_DIFF) - (1 << GM_ALPHA_PREC_BITS),
                                  (m[2] >> GM_ALPHA_PREC_DIFF) - (1 << GM_ALPHA_PREC_BITS))
    c += count_signed_refsubexpfin(GM_ALPHA_MAX + 1, SUBEXPFIN_K, ref_m[3] >> GM_ALPHA_PREC_DIFF,
                                   m[3] >> GM_ALPHA_PREC_DIFF)
    for i in range(2):
        c += count_signed_refsubexpfin((1 << GM_ABS_TRANS_BITS) + 1, SUBEXPFIN_K, ref_m[i] >> GM_TRANS_PREC_DIFF,
                                       m[i] >> GM_TRANS_PREC_DIFF)
    return c << AV1_PROB_COST_SHIFT


IDENTITY_M = [0, 0, 1 << 16, 0, 0, 1 << 16]


def estimate(src, ref, w, h, bd, ref_m=IDENTITY_M, trace=None):
    # compute_global_motion_for_ref_frame for ROTZOOM at speed 6: the model kept for this reference (wmmat), or
    # None. trace, a dict, gets every stage.
    n_levels = pyramid_levels(w, h)
    sl = pyramid(src, w, h, bd, n_levels)
    rl = pyramid(ref, w, h, bd, n_levels)
    corners = corner_list(sl, w, h)
    flow = Flow(w, h)
    flow_field(sl, rl, w, h, n_levels, flow)
    pts = correspondences(sl, rl, w, h, corners, flow)
    if trace is not None:
        trace.update(levels=n_levels, layers=sl, corners=corners, pts=pts)
    r = ransac_rotzoom(pts)
    if r is None:
        return None
    params, inliers = r
    m = convert_to_params(params)
    if trace is not None:
        trace.update(params=params, inliers=inliers, wm=m)
    if not shear_ok(m) or wmtype(m) <= TRANSLATION:
        return None
    sw, sh = (w + WARP_ERROR_BLOCK - 1) >> WARP_ERROR_BLOCK_LOG, (h + WARP_ERROR_BLOCK - 1) >> WARP_ERROR_BLOCK_LOG
    seg = segment_map(inliers, sw, sh)
    rfe = segmented_error(ref, src, w, h, seg, sw)
    if trace is not None:
        trace.update(seg=seg, ref_error=rfe)
    if rfe == 0:
        return None
    m[4], m[5] = -m[3], m[2]                           # force_wmtype( ROTZOOM )
    thr = rint(rfe * ERRORADV_TR)                      # lrint
    we = warp_error(m, ref, src, w, h, bd, seg, sw, thr)
    if trace is not None:
        trace.update(warp_error=we)
    if wmtype(m) <= TRANSLATION:
        return None
    adv = float(we) / float(rfe)
    cost = params_cost(m, ref_m)
    if trace is not None:
        trace.update(adv=adv, cost=cost)
    if not (adv < ERRORADV_TR and adv * cost < ERRORADV_PROD_TR):
        return None
    return m                                           # adv < best_erroradv (0.65): the first and only model


# ---- generated pictures (the suite generates the same ones) ----
def lattice(i, j, seed):
    hsh = ((i * 73856093) ^ (j * 19349663) ^ seed) & 0xFFFFFFFF
    hsh = (hsh * 1103515245 + 12345) & 0x7FFFFFFF
    hsh = (hsh * 1103515245 + 12345) & 0x7FFFFFFF
    return (hsh >> 16) & 255


def texture(u, v, seed):
    # two octaves of a bilinear lattice, at 1/256 sample: spacing 16 (amplitude 3/4) and 8 (1/4); 0..255
    tot = 0
    for (lg, wgt, sd) in ((12, 3, seed), (11, 1, seed ^ 0x5A5A5A)):
        i, j = v >> lg, u >> lg
        fy, fx = (v >> (lg - 8)) & 255, (u >> (lg - 8)) & 255
        a = lattice(i, j, sd) * (256 - fx) + lattice(i, j + 1, sd) * fx
        b = lattice(i + 1, j, sd) * (256 - fx) + lattice(i + 1, j + 1, sd) * fx
        tot += wgt * ((a * (256 - fy) + b * fy + 32768) >> 16)
    return tot >> 2


def picture(w, h, bd, seed, a, b, c, d, e, f):
    # luma[ y ][ x ] = texture at (a x + b y + e, c x + d y + f), the map in 1/65536 (a, d one at 65536), the result
    # in bd bits
    out = []
    for y in range(h):
        row = []
        for x in range(w):
            u = (a * x + b * y + e) >> 8
            v = (c * x + d * y + f) >> 8
            row.append(texture(u, v, seed) << (bd - 8))
        out.append(row)
    return out


# ---- held to libaom (--libaom) ----
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def hx(d):
    return "%016x" % struct.unpack("<Q", struct.pack("<d", d))[0]


def unhx(s):
    return struct.unpack("<d", struct.pack("<Q", int(s, 16)))[0]


class Lcg:
    def __init__(self, seed):
        self.x = seed & 0x7FFFFFFF

    def next(self):
        self.x = (self.x * 1103515245 + 12345) & 0x7FFFFFFF
        return self.x >> 8


def noise(w, h, bd, rng, levels=None):
    if levels:
        return [[levels[rng.next() % len(levels)] for _ in range(w)] for _ in range(h)]
    return [[rng.next() & ((1 << bd) - 1) for _ in range(w)] for _ in range(h)]


def affine_pair(w, h, bd, seed, zoom, turn, tx, ty):
    # the source is the texture at identity; the reference the texture at B x, B a zoom by `zoom` and a turn by
    # `turn` (both in 1/65536) about the centre plus (tx, ty) samples (in 1/256): the model maps it back
    cs = 65536 - (turn * turn) // 131072
    a = (zoom * cs) >> 16
    b = -((zoom * turn) >> 16)
    c, d = -b, a
    cx, cy = w // 2, h // 2
    e = cx * 65536 - a * cx - b * cy + tx * 256
    f = cy * 65536 - c * cx - d * cy + ty * 256
    return picture(w, h, bd, seed, 65536, 0, 0, 65536, 0, 0), picture(w, h, bd, seed, a, b, c, d, e, f)


def estimate_cases():
    cases = []
    for (w, h, bd, seed, zoom, turn, tx, ty) in [
            (176, 144, 8, 7, 66846, 1114, 0, 0), (176, 144, 8, 11, 62259, 0, 0, 0), (176, 144, 8, 13, 65536, 2300, 0, 0),
            (176, 144, 8, 17, 65536, 0, 900, -300), (176, 144, 8, 19, 65536, 0, 0, 0), (176, 144, 10, 23, 68000, -1500, 200, 0),
            (176, 144, 12, 29, 63000, 800, -100, 300), (96, 64, 8, 31, 67000, 900, 0, 0), (99, 61, 8, 37, 66000, -700, 50, 50),
            (352, 288, 8, 41, 66500, 600, 100, -200), (64, 64, 8, 43, 70000, 2000, 0, 0), (40, 24, 8, 47, 66000, 500, 0, 0),
            (128, 72, 10, 53, 64000, -1200, 0, 0), (200, 120, 8, 59, 65800, 300, 1000, 0), (176, 144, 8, 61, 80000, 5000, 0, 0),
            (176, 144, 8, 67, 65536, 300, -10240, 2560), (176, 144, 8, 71, 65536, -300, 10240, -2560),
            (176, 144, 8, 73, 65536, 0, -16000, 0), (176, 144, 8, 79, 65536, 0, 16000, -9000),
            (176, 144, 8, 83, 68800, 8500, 0, 0), (176, 144, 8, 97, 72000, 8000, 0, 0)]:
        s, r = affine_pair(w, h, bd, seed, zoom, turn, tx, ty)
        cases.append((w, h, bd, s, r))
    # consecutive pictures of the natural clips scripts/departures.py decodes (each against the one before it)
    for (name, w, h, pairs) in (("bus352", 352, 288, (1, 3)), ("trees176", 176, 144, (1, 4)),
                                ("soccer352", 352, 288, (1,)), ("hall352", 352, 288, (5,)),
                                ("trees176x30", 176, 144, (12, 25))):
        path = os.path.join(ROOT, "build", "departures", name + ".yuv")
        if not os.path.exists(path):
            continue
        data = open(path, "rb").read()
        fs = w * h * 3 // 2
        for k in pairs:
            cur = [list(data[k * fs + r * w:k * fs + (r + 1) * w]) for r in range(h)]
            prev = [list(data[(k - 1) * fs + r * w:(k - 1) * fs + (r + 1) * w]) for r in range(h)]
            cases.append((w, h, 8, cur, prev))
    # unrelated pictures, and a reference that is noise
    cases.append((176, 144, 8, picture(176, 144, 8, 3, 65536, 0, 0, 65536, 0, 0),
                  picture(176, 144, 8, 5, 65536, 0, 0, 65536, 0, 0)))
    rng = Lcg(99)
    cases.append((96, 80, 8, picture(96, 80, 8, 9, 65536, 0, 0, 65536, 0, 0), noise(96, 80, 8, rng)))
    return cases


def ransac_cases():
    rng = Lcg(2024)
    cases = []
    for k in range(120):
        n = [0, 1, 9, 10, 11, 25, 60, 200][k % 8]
        th = ((rng.next() % 2001) - 1000) / 20000.0
        sc = 1.0 + ((rng.next() % 2001) - 1000) / 10000.0
        tx = ((rng.next() % 2001) - 1000) / 50.0
        ty = ((rng.next() % 2001) - 1000) / 50.0
        pts = []
        for i in range(n):
            x = float(rng.next() % 352)
            y = float(rng.next() % 288)
            if k % 11 == 3:
                x, y = 17.0, 23.0                      # one point repeated: singular
            if k % 13 == 5:
                y = 2.0 * x                            # collinear
            rx = sc * x - th * y + tx + ((rng.next() % 201) - 100) / 200.0
            ry = th * x + sc * y + ty + ((rng.next() % 201) - 100) / 200.0
            if rng.next() % 4 == 0:
                rx += (rng.next() % 41) - 20.0         # outliers
                ry += (rng.next() % 41) - 20.0
            pts.append((x, y, rx, ry))
        cases.append(pts)
    # residuals packed about the inlier radius: an exact model on whole-sample points, each point off it by a vector
    # whose squared length lies within 3% of INLIER_THRESHOLD_SQUARED (some exactly on it: 0.75, 1.0)
    for k in range(40):
        n = 30 + k
        tx, ty = float(rng.next() % 21 - 10), float(rng.next() % 21 - 10)
        pts = []
        for i in range(n):
            x, y = float(rng.next() % 300), float(rng.next() % 200)
            if i % 3 == 0:
                pts.append((x, y, x + tx, y + ty))
                continue
            r2 = INLIER_THRESHOLD_SQUARED * (0.97 + (rng.next() % 601) / 10000.0)
            if i % 7 == 1:
                ox, oy = 0.75, 1.0
            else:
                ox = ((rng.next() % 1001) / 1000.0) * (r2 ** 0.5)
                oy = (r2 - ox * ox) ** 0.5
            q = rng.next() % 4                         # every direction, so the refit stays on the exact model
            if q & 1:
                ox = -ox
            if q & 2:
                oy = -oy
            pts.append((x, y, x + tx + ox, y + ty + oy))
        cases.append(pts)
    # residuals exactly on the radius: whole-sample points, a quarter off an exact translation by (0.75, 1.0), squared
    # 1.5625 exactly, out under libaom's strict test; seeds where an inclusive test would decide otherwise
    for seed in (559, 569, 586, 592, 685):
        r = Lcg(seed)
        tx, ty = float(r.next() % 9 - 4), float(r.next() % 9 - 4)
        pts = []
        for i in range(24):
            x, y = float(r.next() % 64), float(r.next() % 64)
            pts.append((x, y, x + tx + 0.75, y + ty + 1.0) if i % 4 == 1 else (x, y, x + tx, y + ty))
        cases.append(pts)
    return cases


def convert_cases():
    rng = Lcg(77)
    cases = []
    big = [1e12, -1e12, 3.0e9, -2147483648.0 / 64, 2147483647.0 / 64, float("inf"), float("-inf"), float("nan")]
    for k in range(300):
        p = [((rng.next() % 200001) - 100000) / 100.0, ((rng.next() % 200001) - 100000) / 100.0]
        a = 1.0 + ((rng.next() % 40001) - 20000) / 100000.0
        b = ((rng.next() % 40001) - 20000) / 100000.0
        p += [a, b, -b, a]
        if k % 3 == 1:
            p[4] = ((rng.next() % 40001) - 20000) / 100000.0          # an affine fit
            p[5] = 1.0 + ((rng.next() % 40001) - 20000) / 100000.0
        if k % 17 == 2:
            p[k % 6] = big[k % len(big)]
        if k % 19 == 4:
            p[2] = p[2] - 1.5                                          # negative scale
        if k % 23 == 6:
            p[3] = (rng.next() % 9 - 4) * 0.5 / 32768.0                # x.5 at the rounding
        if k % 29 == 10:
            p[0] = 4294967295 / 128                                    # the int32 bounds exactly
        if k % 31 == 11:
            p[3] = -4294967299 / 65536
        cases.append(p)
    return cases


def dots(strong):
    # 4x4 blocks on a flat 20 every 20 samples, 65 a row: at level 2 each is one corner, scored 126 at 200 and 70 at
    # 120. `strong` at 200 then 60 at 120: with 4096 strong the cap's histogram reaches MAX_CORNERS exactly at score
    # 126 and keeps all 4096; with 4097 it passes it there and keeps none.
    w, h = 1332, 1312
    im = [[20] * w for _ in range(h)]
    for k in range(strong + 60):
        x, y = 16 + 20 * (k % 65), 16 + 20 * (k // 65)
        v = 200 if k < strong else 120
        for r in range(4):
            im[y + r][x:x + 4] = [v] * 4
    return im


def segmap_cases():
    # inlier sets for av1_compute_feature_segmentation_map: blocks with 2, 3 and 300 (past the uint8 count) inliers,
    # and exactly 47, 48 and 49 blocks qualifying
    rng = Lcg(808)
    cases = []
    for (w, h, nq, per) in ((352, 288, 47, 3), (352, 288, 48, 3), (352, 288, 49, 3), (352, 288, 10, 2),
                            (176, 144, 20, 300), (640, 360, 47, 4), (640, 360, 60, 3), (96, 64, 6, 3),
                            (352, 288, 55, -1)):
        sw, sh = (w + 31) >> 5, (h + 31) >> 5
        blocks = list(range(sw * sh))
        pts = []
        chosen = []
        while len(chosen) < min(nq, len(blocks)):
            b = blocks[rng.next() % len(blocks)]
            if b not in chosen:
                chosen.append(b)
        for ci, b in enumerate(chosen):
            bx, by = (b % sw) * 32, (b // sw) * 32
            # per -1: 3 each, the last five blocks 256 (the uint8 count wraps to 0: they drop out of the map)
            for _ in range(per if per >= 0 else (256 if ci >= len(chosen) - 5 else 3)):
                pts.append((min(bx + rng.next() % 32, w - 1), min(by + rng.next() % 32, h - 1)))
        for _ in range(rng.next() % 20):                # strays: one or two in a block
            pts.append((rng.next() % w, rng.next() % h))
        cases.append((w, h, pts))
    return cases


def ransac_result(pts):
    r = ransac_rotzoom(pts)
    if r is None:
        return None
    return r


def run_libaom():
    lib = os.path.join(ROOT, "ref", "aom-build", "libaom.a")
    facade = os.path.join(ROOT, "ref", "aom", "av1", "encoder", "global_motion_facade.c")
    if not (os.path.exists(facade) and os.path.exists(lib)):
        print("SKIP --libaom: ref/aom and ref/aom-build/libaom.a not built (ref/README.md)")
        return 2
    src = open(facade).read()
    a = src.find("static int gm_get_params_cost(")
    e = src.find("\n}\n", a)
    if a < 0 or e < 0:
        sys.exit("gm_ref.py: gm_get_params_cost not found in global_motion_facade.c")
    build = os.path.join(ROOT, "build")
    os.makedirs(build, exist_ok=True)
    inc = os.path.join(build, "gm_extract.inc")
    open(inc, "w").write(src[a:e + 3])
    exe = os.path.join(build, "gm_libaom")
    subprocess.run(["cc", "-O2", "-std=c11", "-I", os.path.join(ROOT, "ref", "aom"), "-I",
                    os.path.join(ROOT, "ref", "aom-build"), f'-DGM_EXTRACT="{inc}"',
                    os.path.join(ROOT, "scripts", "refs", "gm_libaom.c"), lib, "-lm", "-lpthread", "-o", exe],
                   check=True)
    env = dict(os.environ, AOM_SIMD_CAPS_MASK="0")
    rng = Lcg(5)
    pyr = [(176, 144, 8), (99, 61, 8), (64, 64, 10), (33, 17, 12), (16, 16, 8), (15, 9, 8), (1, 1, 8), (257, 31, 10),
           (352, 288, 8), (8, 200, 12)]
    pyr_imgs = [(w, h, bd, noise(w, h, bd, rng)) for (w, h, bd) in pyr]
    pyr_imgs.append((176, 144, 8, picture(176, 144, 8, 7, 65536, 0, 0, 65536, 0, 0)))
    pyr_imgs += [(64, 48, 8, suite_image(4, 64, 48, 8, 0)), (130, 70, 10, suite_image(4, 130, 70, 10, 0))]
    fast = []
    for (w, h, b, kind) in [(40, 30, 18, 0), (64, 48, 5, 0), (7, 7, 18, 0), (6, 9, 5, 0), (100, 80, 40, 0),
                            (64, 48, 18, 1), (90, 70, 10, 1), (44, 36, 18, 2), (88, 72, 18, 2), (50, 50, 1, 1),
                            (120, 90, 18, 0), (33, 21, 30, 1)]:
        if kind == 0:
            img = noise(w, h, 8, rng)
        elif kind == 1:
            img = noise(w, h, 8, rng, [0, 128, 255])                   # plateaus: equal scores side by side
        else:
            img = pyramid(picture(w * 4, h * 4, 8, 7 + w, 65536, 0, 0, 65536, 0, 0), w * 4, h * 4, 8, 3)[2]
        fast.append((w, h, b, img))
    est = estimate_cases()
    # corner lists past MAX_CORNERS: a large picture whose level 2 is busy
    def blocky(w, h, bd, seed):
        n = noise(w // 4 + 1, h // 4 + 1, bd, Lcg(seed))     # 4x4 blocks: level 2 is noise
        return [[n[y // 4][x // 4] for x in range(w)] for y in range(h)]

    big = [(1280, 720, 8, blocky(1280, 720, 8, 31)), (960, 544, 10, blocky(960, 544, 10, 37)),
           (1920, 1080, 8, blocky(1920, 1080, 8, 41)),
           (1332, 1312, 8, dots(4096)), (1332, 1312, 8, dots(4097))]
    rc = ransac_cases() + [suite_ransac(k) for k in range(100)]    # the suite's too
    cc = convert_cases()
    reqs = []
    for (w, h, bd, img) in pyr_imgs:
        reqs.append("p %d %d %d %s" % (w, h, bd, " ".join(str(v) for row in img for v in row)))
    for (w, h, b, img) in fast:
        reqs.append("f %d %d %d %s" % (w, h, b, " ".join(str(v) for row in img for v in row)))
    for (w, h, bd, s, r) in est:
        reqs.append("g %d %d %d %s %s" % (w, h, bd, " ".join(str(v) for row in s for v in row),
                                         " ".join(str(v) for row in r for v in row)))
    for (w, h, bd, img) in big:
        reqs.append("k %d %d %d %s" % (w, h, bd, " ".join(str(v) for row in img for v in row)))
    sm = segmap_cases()
    for (w, h, pts) in sm:
        reqs.append("m %d %d %d %s" % (w, h, len(pts), " ".join("%d %d" % p for p in pts)))
    for pts in rc:
        reqs.append("r %d %s" % (len(pts), " ".join(hx(v) for p in pts for v in p)))
    for p in cc:
        reqs.append("c %s" % " ".join(hx(v) for v in p))
    out = subprocess.run([exe], input="\n".join(reqs) + "\n", capture_output=True, text=True, check=True,
                         env=env).stdout.split("\n")
    li = 0
    bad = 0
    ncorn = npts = nmod = nkept = 0
    for (w, h, bd, img) in pyr_imgs:
        n = pyramid_levels(w, h)
        mine = pyramid(img, w, h, bd, n)
        theirs_n = int(out[li].split()[1])
        li += 1
        ok = theirs_n == n
        for lv in range(theirs_n):
            f = out[li].split()
            li += 1
            lw, lh = int(f[0]), int(f[1])
            if lv < n and ([lw, lh] != [w >> lv, h >> lv] or [int(v) for v in f[2:]] != [v for row in mine[lv] for v in row]):
                ok = False
        if not ok:
            bad += 1
            print("pyramid differs: %dx%d %d-bit" % (w, h, bd))
    for (w, h, b, img) in fast:
        f = [int(v) for v in out[li].split()]
        li += 1
        pts, scores = fast9_detect_nonmax(img, w, h, b)
        theirs = [(f[1 + 3 * i], f[2 + 3 * i], f[3 + 3 * i]) for i in range(f[0])]
        ncorn += len(pts)
        if theirs != [(x, y, s) for (x, y), s in zip(pts, scores)]:
            bad += 1
            print("FAST differs: %dx%d barrier %d (%d against %d)" % (w, h, b, len(pts), len(theirs)))
    for (w, h, bd, s, r) in est:
        C, P, R, M = (out[li + k].split() for k in range(4))
        li += 4
        tr = {}
        m = estimate(s, r, w, h, bd, trace=tr)
        ok = [(int(C[2 + 2 * i]), int(C[3 + 2 * i])) for i in range(int(C[1]))] == tr["corners"]
        ok = ok and [tuple(P[2 + 4 * i:6 + 4 * i]) for i in range(int(P[1]))] == \
            [tuple(hx(v) for v in p) for p in tr["pts"]]
        npts += len(tr["pts"])
        if R[1] == "1" and int(R[8]) > 0:
            ok = ok and "params" in tr and R[2:8] == [hx(v) for v in tr["params"]] and \
                [(int(R[9 + 2 * i]), int(R[10 + 2 * i])) for i in range(int(R[8]))] == tr["inliers"]
            nmod += 1
        else:
            ok = ok and "params" not in tr
        mf = M[1:]
        if len(mf) >= 6:
            ok = ok and [int(v) for v in mf[:6]] == convert_to_params(unhx_list(R[2:8]))
        if len(mf) >= 9:
            ok = ok and int(mf[8]) == tr.get("ref_error")
        if len(mf) >= 10:
            ok = ok and int(mf[9]) == tr.get("warp_error")
        if len(mf) >= 13:
            ok = ok and mf[10] == hx(tr["adv"]) and int(mf[11]) == tr["cost"]
            kept = int(mf[12]) == 1
            ok = ok and (kept == (m is not None)) and (not kept or [int(v) for v in mf[13:19]] == m)
            nkept += kept
        elif m is not None:
            ok = False
        if not ok:
            bad += 1
            print("estimate differs: %dx%d %d-bit" % (w, h, bd))
    nbig = 0
    for (w, h, bd, img) in big:
        K = out[li].split()
        li += 1
        mine = corner_list(pyramid(img, w, h, bd, min(DOWNSAMPLE_LEVEL + 1, pyramid_levels(w, h))), w, h)
        nbig += len(mine)
        if [(int(K[2 + 2 * i]), int(K[3 + 2 * i])) for i in range(int(K[1]))] != mine:
            bad += 1
            print("corner list differs: %dx%d (%d against %s)" % (w, h, len(mine), K[1]))
    for (w, h, pts) in sm:
        S = out[li].split()
        li += 1
        sw, sh = (w + 31) >> 5, (h + 31) >> 5
        if [int(v) for v in S[1:]] != segment_map(pts, sw, sh):
            bad += 1
            print("segment map differs: %dx%d, %d inliers" % (w, h, len(pts)))
    for pts in rc:
        R = out[li].split()
        li += 1
        r = ransac_rotzoom(pts)
        if R[1] == "1" and int(R[8]) > 0:
            ok = r is not None and R[2:8] == [hx(v) for v in r[0]] and \
                [(int(R[9 + 2 * i]), int(R[10 + 2 * i])) for i in range(int(R[8]))] == r[1]
        else:
            ok = r is None
        if not ok:
            bad += 1
            print("ransac differs: %d points" % len(pts))
    for p in cc:
        V = out[li].split()
        li += 1
        m = convert_to_params(p)
        ok = [int(v) for v in V[1:7]] == m and int(V[7]) == wmtype(m) and int(V[8]) == (1 if shear_ok(m) else 0)
        if wmtype(m) >= ROTZOOM:
            fm = m[:4] + [-m[3], m[2]]
            ok = ok and len(V) > 9 and int(V[9]) == params_cost(fm, IDENTITY_M)
        if not ok:
            bad += 1
            print("convert differs:", p, V[1:], m)
    print("libaom: %d pyramids, %d FAST images (%d corners), %d estimates (%d correspondences, %d models, %d kept), "
          "%d capped corner lists (%d corners), %d segment maps, %d RANSACs, %d conversions; %d differ"
          % (len(pyr_imgs), len(fast), ncorn, len(est), npts, nmod, nkept, len(big), nbig, len(sm), len(rc), len(cc),
             bad))
    return 1 if bad else 0


def unhx_list(v):
    return [unhx(s) for s in v]


# ---- the suite's known answers (tests/av1_enc_gm.tcyr generates the same inputs) ----
MASK64 = (1 << 64) - 1


def digest(vals, d=0):
    # ( d ^ v ) * 1099511628211 mod 2^64 over the values as 64-bit patterns
    for v in vals:
        d = ((d ^ (v & MASK64)) * 1099511628211) & MASK64
    return d


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def to_i64(u):
    return u - (1 << 64) if u >= (1 << 63) else u


def suite_image(kind, w, h, bd, seed):
    # kind 0 noise, 1 plateaus (0 / 128 / 255), 2 the texture at identity, 4 stripes: 255 where x mod 8 is 7, 0, 1 or
    # 2 (not both, for y), whose down2 sums fall below 0 where four dark samples have bright ones outside them
    if kind == 4:
        sset = (7, 0, 1, 2)
        return [[(255 if ((x % 8) in sset) != ((y % 8) in sset) else 0) << (bd - 8) for x in range(w)] for y in range(h)]
    if kind == 0:
        return noise(w, h, bd, Lcg(seed))
    if kind == 1:
        return noise(w, h, bd, Lcg(seed), [0, 128, 255])
    return picture(w, h, bd, seed, 65536, 0, 0, 65536, 0, 0)


PYR_CASES = [(176, 144, 8, 2, 7), (99, 61, 8, 0, 5), (64, 64, 10, 0, 6), (33, 17, 12, 0, 7), (16, 16, 8, 0, 8),
             (15, 9, 8, 0, 9), (1, 1, 8, 0, 10), (257, 31, 10, 0, 11), (8, 200, 12, 0, 12), (64, 48, 8, 4, 0),
             (130, 70, 10, 4, 0)]
FAST_CASES = [(40, 30, 18, 0, 21), (64, 48, 5, 0, 22), (7, 7, 18, 0, 23), (6, 9, 5, 0, 24), (100, 80, 40, 0, 25),
              (64, 48, 18, 1, 26), (90, 70, 10, 1, 27), (50, 50, 1, 1, 28), (120, 90, 18, 0, 29), (33, 21, 30, 1, 30),
              (44, 36, 18, 3, 31), (88, 72, 18, 3, 32)]
EST_CASES = [(176, 144, 8, 7, 66846, 1114, 0, 0), (176, 144, 8, 11, 62259, 0, 0, 0), (176, 144, 8, 13, 65536, 2300, 0, 0),
             (176, 144, 8, 17, 65536, 0, 900, -300), (176, 144, 8, 19, 65536, 0, 0, 0),
             (176, 144, 10, 23, 68000, -1500, 200, 0), (176, 144, 12, 29, 63000, 800, -100, 300),
             (96, 64, 8, 31, 67000, 900, 0, 0), (99, 61, 8, 37, 66000, -700, 50, 50),
             (352, 288, 8, 41, 66500, 600, 100, -200), (64, 64, 8, 43, 70000, 2000, 0, 0),
             (40, 24, 8, 47, 66000, 500, 0, 0), (128, 72, 10, 53, 64000, -1200, 0, 0),
             (200, 120, 8, 59, 65800, 300, 1000, 0), (176, 144, 8, 61, 80000, 5000, 0, 0),
             (176, 144, 8, 67, 65536, 300, -10240, 2560), (176, 144, 8, 71, 65536, -300, 10240, -2560),
             (176, 144, 8, 73, 65536, 0, -16000, 0), (176, 144, 8, 79, 65536, 0, 16000, -9000),
             (176, 144, 8, 83, 68800, 8500, 0, 0), (176, 144, 8, 97, 72000, 8000, 0, 0)]


def fast_image(kind, w, h, seed):
    if kind == 3:      # level 2 of the texture at four times the size
        return pyramid(picture(w * 4, h * 4, 8, seed, 65536, 0, 0, 65536, 0, 0), w * 4, h * 4, 8, 3)[2]
    return suite_image(kind, w, h, 8, seed)


def suite_ransac(k):
    # ten families by k mod 10, each coordinate one division of an integer (exact in any IEEE arithmetic):
    # 0..4 a ROTZOOM (A, B in 1/65536; T, U in 1/256) with errors in 1/256 and a quarter outliers, n 0 / 9 / 10 / 12 / 30
    #   (a repeated point at k mod 7 == 3, collinear points at k mod 5 == 4); 5 and 6 three quarters outliers, n 80 (the
    #   20th trial can win); 7 errors up to 2 samples, n 120 (refits keep adding inliers; seeded apart); 8 no model, n
    #   12 (the best fit holds only its own two points, an exact fit: its error 0); 9 an exact whole-sample translation
    #   with a quarter of the points off it by (0.75, 1.0), on the inlier radius exactly, n 24
    fam = k % 10
    r = Lcg(5026 + k) if fam == 7 else Lcg(3000 + k)
    n = [0, 9, 10, 12, 30, 80, 80, 120, 12, 24][fam]
    A = 65536 + (r.next() % 4001) - 2000
    B = (r.next() % 4001) - 2000
    T = (r.next() % 20001) - 10000
    U = (r.next() % 20001) - 10000
    if fam == 9:
        A, B, T, U = 65536, 0, ((r.next() % 9) - 4) * 256, ((r.next() % 9) - 4) * 256
    pts = []
    for i in range(n):
        x = r.next() % 300
        y = r.next() % 200
        if k % 7 == 3 and fam < 5:
            x, y = 17, 23
        if k % 5 == 4 and fam < 5:
            y = 2 * (x % 100)
        if fam == 8:
            pts.append((float(x), float(y), ((r.next() % 76800) * 256) / 65536, ((r.next() % 51200) * 256) / 65536))
            continue
        if fam == 9:
            e1, e2 = (192, 256) if i % 4 == 1 else (0, 0)
        elif fam == 7:
            e1 = (r.next() % 1025) - 512
            e2 = (r.next() % 1025) - 512
        else:
            e1 = (r.next() % 129) - 64
            e2 = (r.next() % 129) - 64
            o = r.next() % 4
            if (fam in (5, 6) and o != 0) or (fam < 5 and o == 0):
                e1 += ((r.next() % 41) - 20) * 256
                e2 += ((r.next() % 41) - 20) * 256
        pts.append((float(x), float(y), (A * x - B * y + T * 256 + e1 * 256) / 65536,
                    (B * x + A * y + U * 256 + e2 * 256) / 65536))
    return pts


BIG = [1e12, -1e12, 3e9, -2147483648 / 64, 2147483647 / 64, float("inf"), float("-inf"), float("nan")]


def suite_convert(k):
    r = Lcg(4000 + k)
    p0 = ((r.next() % 160001) - 80000) / 1000           # +-80 samples: mostly inside GM_TRANS_MAX's 64
    p1 = ((r.next() % 160001) - 80000) / 1000
    a = (100000 + (r.next() % 40001) - 20000) / 100000
    b = ((r.next() % 40001) - 20000) / 100000
    p = [p0, p1, a, b, -b, a]
    if k % 3 == 1:
        p[4] = ((r.next() % 40001) - 20000) / 100000
        p[5] = (100000 + (r.next() % 40001) - 20000) / 100000
    if k % 17 == 2:
        p[k % 6] = BIG[k % 8]
    if k % 19 == 4:
        p[2] = p[2] - 1.5
    if k % 23 == 6:
        p[3] = ((r.next() % 9) - 4) / 65536
    if k % 29 == 10:
        p[0] = 4294967295 / 128                         # * 64 + 0.5 is 2^31: past int32 by none
    if k % 31 == 11:
        p[3] = -4294967299 / 65536                      # * 32768 + 0.5 is -2^31 - 1
    return p


def emit():
    print("    # ---- generated by scripts/refs/gm_ref.py: do not edit ----")
    for (w, h, bd, kind, seed) in PYR_CASES:
        img = suite_image(kind, w, h, bd, seed)
        n = pyramid_levels(w, h)
        L = pyramid(img, w, h, bd, n)
        print("    gm_t_pyr(%d, %d, %d, %d, %d, %d, %d);" % (w, h, bd, kind, seed, n,
                                                          to_i64(digest(v for l in L for row in l for v in row))))
    for (w, h, b, kind, seed) in FAST_CASES:
        img = fast_image(kind, w, h, seed)
        pts, sc = fast9_detect_nonmax(img, w, h, b)
        print("    gm_t_fast(%d, %d, %d, %d, %d, %d, %d);" % (w, h, b, kind, seed, len(pts),
                                                           to_i64(digest(v for (x, y), s_ in zip(pts, sc)
                                                                         for v in (x, y, s_)))))
    for strong in (4096, 4097):
        L = pyramid(dots(strong), 1332, 1312, 8, 3)
        cl = corner_list(L, 1332, 1312)
        print("    gm_t_dots(%d, %d, %d);" % (strong, len(cl), to_i64(digest(v for c in cl for v in c))))
    for k, c in enumerate(EST_CASES):
        w, h, bd, seed, zoom, turn, tx, ty = c
        sp, rp = affine_pair(w, h, bd, seed, zoom, turn, tx, ty)
        emit_est("gm_t_est(%d, %d, %d, %d, %d, %d, %d, %d" % (w, h, bd, seed, zoom, turn, tx, ty), sp, rp, w, h, bd)
    for k in range(100):
        pts = suite_ransac(k)
        r = ransac_rotzoom(pts)
        if r is None:
            print("    gm_t_ransac(%d, 0, 0, 0);" % k)
        else:
            print("    gm_t_ransac(%d, %d, %d, %d);" % (k, len(r[1]), to_i64(digest(bits(v) for v in r[0])),
                                                        to_i64(digest(v for q in r[1] for v in q))))
    for k in range(120):
        p = suite_convert(k)
        m = convert_to_params(p)
        t = wmtype(m)
        cost = params_cost(m[:4] + [-m[3], m[2]], IDENTITY_M) if t >= ROTZOOM else -1
        print("    gm_t_conv(%d, %d, %d, %d, %d, %d, %d, %d, %d, %d);" % (k, *m, t, 1 if shear_ok(m) else 0, cost))
    for k, (w, h, pts) in enumerate(segmap_cases()):
        sw, sh = (w + 31) >> 5, (h + 31) >> 5
        sm = segment_map(pts, sw, sh)
        print("    gm_t_seg(%d, %d, %d, %d);" % (k, len(pts), sum(sm), to_i64(digest(sm))))
    print("    # ---- end of generated ----")


def emit_est(head, sp, rp, w, h, bd):
    tr = {}
    m = estimate(sp, rp, w, h, bd, trace=tr)
    cd = to_i64(digest(v for c in tr["corners"] for v in c))
    pd = to_i64(digest(bits(v) for q in tr["pts"] for v in q))
    ni = len(tr.get("inliers", [])) if "params" in tr else 0
    prd = to_i64(digest(bits(v) for v in tr["params"])) if "params" in tr else 0
    mm = m if m is not None else [0, 0, 0, 0, 0, 0]
    print("    %s," % head)
    print("      %d, %d, %d, %d, %d, %d," % (len(tr["corners"]), cd, len(tr["pts"]), pd, ni, prd))
    print("      %d, %d, %d, %d, %d, %d, %d, %d, %d, %d);" % (*mm, tr.get("ref_error", -1),
                                                            tr.get("warp_error", -1), tr.get("cost", -1),
                                                            1 if m is not None else 0))


if __name__ == "__main__":
    if "--libaom" in sys.argv[1:]:
        sys.exit(run_libaom())
    emit()
