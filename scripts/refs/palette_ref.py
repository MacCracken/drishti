#!/usr/bin/env python3
"""palette_ref.py — the encoder's palette colour analysis, from libaom's source (0.8.10 bite 7; tests/av1_enc_pal).

The spec decides no palette: which colours a block's palette holds and which index each sample takes are the
encoder's. drishti's follow libaom's search (src/av1_enc_pal.cyr), and this transcribes libaom's arithmetic, literally:

  av1/encoder/k_means_template.h   calc_dist / av1_calc_indices / calc_centroids (an empty cluster reseeded from a
                                   sample by av1/encoder/random.h's lcg_rand16, seeded with the first sample) /
                                   av1_k_means (two buffers, stopping when the centroids repeat or the distance grows,
                                   then keeping the better of the last two)
  av1/encoder/intra_mode_search.c  av1_count_colors / av1_count_colors_highbd (the colours, and above 8 bits the
                                   8-bit bins that gate the search)
  av1/encoder/palette.c            find_top_colors, optimize_palette_colors (a centroid within 4 << (BitDepth - 8) of
                                   a cached colour takes it), remove_duplicates, the starting centroids of
                                   perform_k_means_palette_search and av1_rd_pick_palette_intra_sbuv, the chroma
                                   centroids sorted by U, av1_get_palette_delta_bits_v
  av1/encoder/bitstream.c          write_palette_colors_uv's choice of delta-coded V colours (strictly fewer bits)
  av1/encoder/encoder.c            estimate_screen_content: allow_screen_content_tools when more than a tenth of the
                                   picture is 16x16 luma blocks of two to four colours (8-bit bins above 8 bits)

  --libaom [N]   compiles scripts/refs/palette_libaom.c against ref/aom-build/libaom.a (ref/README.md) and holds the
                 k-means, the indices and the colour counts here to libaom's own over N random cases (default 3000)
  --answers      the known answers tests/av1_enc_pal.tcyr pins (its inputs from the LCG below, made alike there)
"""
import os
import random
import subprocess
import sys
from functools import cmp_to_key

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PALETTE_MAX_SIZE = 8


def cdiv(a, b):
    """C's integer division (truncating toward zero)"""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def lcg_rand16(state):
    """random.h: lcg_next, then (state / 65536) % 32768; returns (state, value)"""
    state = (state * 1103515245 + 12345) & 0xFFFFFFFF
    return state, (state // 65536) % 32768


def calc_dist(p, c, dim):
    if dim == 1:
        return abs(p[0] - c[0])
    return sum((p[t] - c[t]) * (p[t] - c[t]) for t in range(dim))


def calc_indices(data, cent, n, k, dim):
    """av1_calc_indices_dim{dim}_c: the nearest centroid (the first on a tie), and the total distance (dim 1: the
    squares of the absolute differences; dim 2: the squared distances)"""
    idx = [0] * n
    dist = 0
    for i in range(n):
        p = data[i * dim:(i + 1) * dim]
        m = calc_dist(p, cent[0:dim], dim)
        best = 0
        for j in range(1, k):
            t = calc_dist(p, cent[j * dim:(j + 1) * dim], dim)
            if t < m:
                m = t
                best = j
        idx[i] = best
        dist += m * m if dim == 1 else m
    return idx, dist


def calc_centroids(data, idx, n, k, dim):
    count = [0] * k
    sums = [0] * (k * dim)
    rand_state = data[0] & 0xFFFFFFFF          # (unsigned int)data[0]
    for i in range(n):
        j = idx[i]
        count[j] += 1
        for t in range(dim):
            sums[j * dim + t] += data[i * dim + t]
    out = [0] * (k * dim)
    for j in range(k):
        if count[j] == 0:
            rand_state, r = lcg_rand16(rand_state)
            s = r % n
            out[j * dim:(j + 1) * dim] = data[s * dim:(s + 1) * dim]
        else:
            for t in range(dim):
                out[j * dim + t] = cdiv(sums[j * dim + t] + (count[j] >> 1), count[j])   # DIVIDE_AND_ROUND
    return out


def k_means(data, cent, n, k, dim, max_itr=50):
    """av1_k_means_dim{dim}: the centroids it leaves in its first buffer (the caller's)"""
    mc = [list(cent[:k * dim]), [0] * (k * dim)]
    mi = [None, [0] * n]
    mi[0], this_dist = calc_indices(data, mc[0], n, k, dim)
    l = 0
    best_l = 0
    i = 0
    while i < max_itr:
        prev_dist = this_dist
        prev_l = l
        l = 0 if l == 1 else 1
        mc[l] = calc_centroids(data, mi[prev_l], n, k, dim)
        if mc[l] == mc[prev_l]:
            break
        mi[l], this_dist = calc_indices(data, mc[l], n, k, dim)
        if this_dist > prev_dist:
            best_l = prev_l
            break
        i += 1
    if i == max_itr:
        best_l = l
    return mc[1] if best_l != 0 else mc[0]


def count_colors(vals, bd):
    """(colours, bins): av1_count_colors at 8 bits (bins = colours); above, av1_count_colors_highbd"""
    colors = len(set(vals))
    if bd == 8:
        return colors, colors
    return colors, len(set(v >> (bd - 8) for v in vals))


def color_count_comp(a, b):
    if a[1] > b[1]:
        return -1
    if a[1] < b[1]:
        return 1
    if a[0] < b[0]:
        return -1
    return 1


def find_top_colors(vals, bd, n_colors):
    """find_top_colors over the block's histogram: the n_colors most frequent, by count then by value"""
    count_buf = [0] * (1 << bd)
    for v in vals:
        count_buf[v] += 1
    top = []
    for i in range(1 << bd):
        if count_buf[i] > 0:
            if len(top) < n_colors:
                top.append([i, count_buf[i]])
                if len(top) == n_colors:
                    top.sort(key=cmp_to_key(color_count_comp))
            elif count_buf[i] > top[n_colors - 1][1]:
                j = n_colors - 1
                while j >= 1 and count_buf[i] > top[j - 1][1]:
                    j -= 1
                top.insert(j, [i, count_buf[i]])
                top.pop()
    assert len(top) == n_colors
    return [t[0] for t in top]


def optimize_palette_colors(cache, cent, n, stride, bd):
    out = list(cent)
    if not cache:
        return out
    for i in range(0, n * stride, stride):
        min_diff = abs(out[i] - cache[0])
        idx = 0
        for j in range(1, len(cache)):
            d = abs(out[i] - cache[j])
            if d < min_diff:
                min_diff = d
                idx = j
        if min_diff <= (4 << (bd - 8)):
            out[i] = cache[idx]
    return out


def remove_duplicates(cent):
    s = sorted(cent)
    u = [s[0]]
    for v in s[1:]:
        if v != u[-1]:
            u.append(v)
    return u


def kmeans_start(lb, ub, n):
    """perform_k_means_palette_search's starting centroids (and each chroma plane's)"""
    return [lb + cdiv(cdiv((2 * i + 1) * (ub - lb), n), 2) for i in range(n)]


def sort_uv(cent, n):
    """the chroma centroids (U, V pairs) sorted by U: av1_rd_pick_palette_intra_sbuv's selection sort"""
    c = list(cent)
    for i in range(0, 2 * (n - 1), 2):
        min_idx = i
        min_val = c[i]
        for j in range(i + 2, 2 * n, 2):
            if c[j] < min_val:
                min_val = c[j]
                min_idx = j
        if min_idx != i:
            c[i], c[min_idx] = c[min_idx], c[i]
            c[i + 1], c[min_idx + 1] = c[min_idx + 1], c[i + 1]
    return c


def luma_candidate(vals, cache, bd, cent):
    """palette_rd_y's palette from candidate centroids: biased to the cache, deduplicated (sorted), then each sample's
    index; None when fewer than two colours remain"""
    c = remove_duplicates(optimize_palette_colors(cache, cent, len(cent), 1, bd))
    if len(c) < 2:
        return None
    idx, _ = calc_indices(vals, c, len(vals), len(c), 1)
    return c, idx


def chroma_candidate(us, vs, cache_u, bd, n):
    """one size of av1_rd_pick_palette_intra_sbuv: k-means over (U, V) from the planes' spans, the U colours biased to
    the U cache, sorted by U, then each sample's index; returns (U colours, V colours, indices)"""
    data = []
    for u, v in zip(us, vs):
        data += [u, v]
    su = kmeans_start(min(us), max(us), n)
    sv = kmeans_start(min(vs), max(vs), n)
    cent = []
    for i in range(n):
        cent += [su[i], sv[i]]
    cent = k_means(data, cent, len(us), n, 2)
    cent = sort_uv(optimize_palette_colors(cache_u, cent, n, 2, bd), n)
    idx, _ = calc_indices(data, cent, len(us), n, 2)
    return cent[0::2], cent[1::2], idx


def ceil_log2(x):
    return 0 if x < 2 else (x - 1).bit_length()


def v_delta(v, bd):
    """write_palette_colors_uv: the V colours delta-coded when that is strictly fewer bits than raw"""
    n = len(v)
    max_val = 1 << bd
    max_d = 0
    zero = 0
    for i in range(1, n):
        a = abs(v[i] - v[i - 1])
        d = min(a, max_val - a)
        max_d = max(max_d, d)
        zero += d == 0
    bits = max(ceil_log2(max_d + 1), bd - 4)
    return int(2 + bd + (bits + 1) * (n - 1) - zero < bd * n)


def screen_content(y, w, h, bd):
    """estimate_screen_content's allow_screen_content_tools over the luma plane y (row-major w x h)"""
    counts_1 = 0
    for r in range(0, h - 15, 16):
        for c in range(0, w - 15, 16):
            blk = [y[(r + i) * w + c + j] for i in range(16) for j in range(16)]
            n = count_colors(blk, bd)[1]
            if 1 < n <= 4:
                counts_1 += 1
    return int(counts_1 * 256 * 10 > w * h)


# ---- the tests' inputs: an LCG the suite runs alike (state' = state * 1103515245 + 12345 mod 2^32, value =
# (state' >> 16) % m), a fixed seed per case ----
def lcg_list(seed, count, m):
    s = seed & 0xFFFFFFFF
    out = []
    for _ in range(count):
        s = (s * 1103515245 + 12345) & 0xFFFFFFFF
        out.append((s >> 16) % m)
    return out


def answers():
    out = []
    # k-means, one dimension: 64 samples clustered about four levels, from the search's own starting centroids
    base = [16, 80, 160, 240]
    d1 = [base[x % 4] + (lcg_list(7 + x, 1, 9)[0] - 4) for x in lcg_list(11, 64, 1000)]
    for n in range(2, 9):
        c = k_means(d1, kmeans_start(min(d1), max(d1), n), 64, n, 1)
        out.append('kmeans1 n=%d %s' % (n, ' '.join(map(str, c))))
    # an empty cluster reseeded: two samples, five centroids
    out.append('kmeans1 empty %s' % ' '.join(map(str, k_means([3, 200], [0, 50, 100, 150, 250], 2, 5, 1))))
    # k-means, two dimensions: 48 (U, V) samples about three pairs
    pairs = [(40, 200), (128, 128), (220, 30)]
    d2 = []
    for x in lcg_list(23, 48, 3000):
        u, v = pairs[x % 3]
        j = lcg_list(31 + x, 2, 5)
        d2 += [u + j[0] - 2, v + j[1] - 2]
    for n in range(2, 6):
        us = d2[0::2]
        vs = d2[1::2]
        su = kmeans_start(min(us), max(us), n)
        sv = kmeans_start(min(vs), max(vs), n)
        cent = []
        for i in range(n):
            cent += [su[i], sv[i]]
        c = k_means(d2, cent, 48, n, 2)
        out.append('kmeans2 n=%d %s' % (n, ' '.join(map(str, c))))
    # the top colours of a histogram with ties (bd 8 and 10)
    t8 = lcg_list(41, 256, 12)
    t8 = [v * 20 for v in t8]
    out.append('top8 %s' % ' '.join(map(str, find_top_colors(t8, 8, 8))))
    t10 = [v * 77 for v in lcg_list(43, 300, 10)]
    out.append('top10 %s' % ' '.join(map(str, find_top_colors(t10, 10, 8))))
    out.append('count10 %d %d' % count_colors(t10, 10))
    # a luma candidate biased to a cache and deduplicated
    lc = luma_candidate(d1, [14, 83, 158, 300], 8, [15, 20, 81, 163, 242])
    out.append('luma %s | %s' % (' '.join(map(str, lc[0])), ' '.join(map(str, lc[1]))))
    # a chroma candidate (U cached)
    cu, cv, ci = chroma_candidate(d2[0::2], d2[1::2], [41, 126], 8, 3)
    out.append('chroma %s | %s | %s' % (' '.join(map(str, cu)), ' '.join(map(str, cv)), ' '.join(map(str, ci))))
    # k-means' edges: a round whose distance only ties (not a growth: k-means keeps going), seed 2; the round limit
    # reached (max_itr 1), seed 3. (The distance never grows: each round's centroids are the per-cluster integer
    # minimizers of squared error — the rounded mean, per dimension — or a reseeded empty cluster, which carries
    # nothing, and each sample then takes its nearest; so av1_k_means's growth branch is never reached.)
    e1 = lcg_list(2, 8, 3)
    out.append('kedge tie %s' % ' '.join(map(str, k_means(e1, kmeans_start(min(e1), max(e1), 2), 8, 2, 1))))
    e2 = [v * 30 for v in lcg_list(3, 32, 10)]
    out.append('kedge itr1 %s' % ' '.join(map(str, k_means(e2, kmeans_start(min(e2), max(e2), 6), 32, 6, 1, 1))))
    # ties: the first cached colour of two equally near; the first U of two equal ones
    out.append('optimize tie %s' % ' '.join(map(str, optimize_palette_colors([96, 104], [100], 1, 1, 8))))
    out.append('sort_uv tie %s' % ' '.join(map(str, sort_uv([50, 10, 30, 99, 50, 20], 3))))
    # V delta or raw
    for v, bd in (([10, 12, 12, 9], 8), ([0, 255], 8), ([100, 50, 200, 10, 90], 8), ([500, 510, 505], 10),
                  ([10, 30], 8), ([10, 10, 60], 8)):
        out.append('vdelta %s bd%d %d' % (' '.join(map(str, v)), bd, v_delta(v, bd)))
    return out


def libaom(cases):
    exe = os.path.join(ROOT, 'build', 'palette_libaom')
    lib = os.path.join(ROOT, 'ref', 'aom-build', 'libaom.a')
    if not os.path.exists(lib):
        print('SKIP --libaom: ref/aom-build/libaom.a not built (ref/README.md)')
        return 0
    os.makedirs(os.path.join(ROOT, 'build'), exist_ok=True)
    subprocess.run(['cc', '-O1', '-I', os.path.join(ROOT, 'ref', 'aom'), '-I', os.path.join(ROOT, 'ref', 'aom-build'),
                    os.path.join(ROOT, 'scripts', 'refs', 'palette_libaom.c'), lib, '-lm', '-lpthread', '-o', exe],
                   check=True)
    rng = random.Random(20261205)
    reqs = []
    want = []
    for _ in range(cases):
        kind = rng.randrange(3)
        dim = rng.randrange(1, 3)
        bd = rng.choice((8, 8, 10, 12))
        n = rng.choice((1, 2, 3, 16, 64, 256, 1024))
        k = rng.randrange(2, 9)
        levels = rng.randrange(1, 12)
        pal = [rng.randrange(1 << bd) for _ in range(levels)]
        noise = rng.choice((0, 0, 1, 3, 20))
        data = [max(0, min((1 << bd) - 1, rng.choice(pal) + rng.randint(-noise, noise))) for _ in range(n * dim)]
        if kind == 2:
            reqs.append('n %d %d %s' % (bd, n, ' '.join(map(str, data[:n]))))
            want.append('%d %d' % count_colors(data[:n], bd))
            continue
        if rng.randrange(2):
            cent = []
            for t in range(dim):
                p = data[t::dim]
                cent.append(kmeans_start(min(p), max(p), k))
            cent = [cent[t][i] for i in range(k) for t in range(dim)]
        else:
            cent = [rng.randrange(1 << bd) for _ in range(k * dim)]
        body = '%d %d %d' % (dim, n, k)
        if kind == 0:
            itr = rng.choice((1, 2, 5, 50))
            reqs.append('k %s %d %s %s' % (body, itr, ' '.join(map(str, data)), ' '.join(map(str, cent))))
            want.append(' '.join(map(str, k_means(data, cent, n, k, dim, itr))))
        else:
            reqs.append('i %s %s %s' % (body, ' '.join(map(str, data)), ' '.join(map(str, cent))))
            idx, dist = calc_indices(data, cent, n, k, dim)
            want.append(' '.join(map(str, [dist] + idx)))
    got = subprocess.run([exe], input='\n'.join(reqs) + '\n', capture_output=True, text=True, check=True).stdout
    got = got.strip().split('\n')
    bad = [i for i in range(cases) if got[i] != want[i]]
    if bad:
        i = bad[0]
        print('libaom MISMATCH %d of %d; first: %s\n  libaom: %s\n  port:   %s' % (len(bad), cases, reqs[i][:200],
                                                                               got[i][:200], want[i][:200]))
        return 1
    print('libaom ok %d' % cases)
    return 0


def main():
    op = sys.argv[1] if len(sys.argv) > 1 else ''
    if op == '--libaom':
        return libaom(int(sys.argv[2]) if len(sys.argv) > 2 else 3000)
    if op == '--answers':
        print('\n'.join(answers()))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
