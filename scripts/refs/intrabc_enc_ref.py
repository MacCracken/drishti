#!/usr/bin/env python3
"""intrabc_enc_ref.py — the encoder's intra block copy (0.8.10 bite 8; tests/av1_enc_ibc), shares NO code with drishti.

The spec decides neither whether a frame allows intra block copy nor which displacement vector (DV) a block takes:
both are the encoder's. Two parts, each written from its source and never from drishti's Cyrius:

THE GATE — libaom's estimate_screen_content (av1/encoder/encoder.c), transcribed literally: over the 16x16 luma blocks
wholly inside the picture, counts_1 those of two to four colours (av1_count_colors / _highbd: 8-bit bins above 8 bits)
and counts_2 those of them whose per-pixel variance (av1/encoder/encodeframe.c av1_get_perpixel_variance: the block's
aom_variance16x16 / aom_highbd_{8,10,12}_variance16x16 against the flat AV1_VAR_OFFS, Round2( var, 8 )) is above
kVarThresh 0; then
    allow_screen_content_tools = counts_1 * 256 * 10 > area
    allow_intrabc = allow_screen_content_tools && counts_2 * 256 * 12 > area
aom_dsp/variance.c: the 8-bit variance is sse - sum * sum / 256 (unsigned, never negative); above 8 bits the sum of
squares and the sum are rounded first — Round2( sse, 4 ) and Round2( sum, 2 ) at 10 bits, 8 and 4 at 12 (the sum
signed: an arithmetic shift) — and the variance floored at 0. --libaom holds this to libaom's own compiled functions.

THE SEARCH — drishti's design, documented in src/av1_enc_ibc.cyr and transcribed here from that documentation:
the candidates of the luma block at (MiRow, MiCol) of bw x bh samples (x = MiCol * 4, y = MiRow * 4), each a
whole-sample displacement (dx, dy) — the DV ( 8 dy, 8 dx ) — that is_mv_valid (6.10.25, imported from the
spec-literal intrabc_ref.py) accepts and that lies in one of libaom's two regions (av1/encoder/rdopt.c
rd_pick_intrabc_mode_sb, sb the superblock's side, sbRow / sbCol the block's superblock):
    ABOVE: dx in [ MiColStart * 4 - x, MiColEnd * 4 - x - bw ], dy in [ MiRowStart * 4 - y, sbRow * sb - y - bh ]
    LEFT:  dx in [ MiColStart * 4 - x, sbCol * sb - x - bw ],
           dy in [ MiRowStart * 4 - y, Min( (sbRow + 1) * sb, MiRowEnd * 4 ) - y - bh ]
Its cost: the SAD of the source's block (its samples inside the visible luma plane) against the reconstruction at the
displacement, plus spb times the estimated bits of the DV's difference from the reference DV (each component d, in
1/8 samples: 1 for 0, else 3 + floor( log2( |d| >> 1 ) ) — src/av1_enc.cyr av1_enc_mv_bits). The candidates, in
order:
    REF   the reference DV itself
    HASH  the cheapest exact match in the SOURCE: the block's anchor is its first 8x8 window, at offsets (ox, oy)
          multiples of 8 inside its visible part, in raster order, whose samples are not all one value (none: no
          candidate); every 8x8 window of the source at (px, py), raster order, equal to the anchor — at most
          HASH_CAP of them examined — places the block at (px - ox, py - oy), which must lie inside the visible plane,
          equal the block sample for sample over its visible part, and be valid and in a region; the cheapest is kept,
          the first on a tie
    ABOVE, LEFT   a pattern search in each region from the reference DV clamped into it: at each step s = 8, 4, 2, 1
          the eight neighbours (-s,-s) (-s,0) (-s,+s) (0,-s) (0,+s) (+s,-s) (+s,0) (+s,+s) of the centre (dy, dx),
          the centre moving to the cheapest strictly cheaper valid one in the region until none is; then every
          position within 3 of it (rows then columns, -3..3), the cheapest kept, the first on a tie. Positions that
          are not valid or not in the region are never costed; a centre never valid leaves no candidate.
Duplicates of an earlier candidate are dropped.

Run with no argument for the known answers tests/av1_enc_ibc.tcyr pins, --libaom [N] for the libaom check.
"""
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from intrabc_ref import is_mv_valid  # noqa: E402  (the spec port; shares no code with drishti)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HASH_CAP = 1024
BW = [4, 4, 8, 8, 8, 16, 16, 16, 32, 32, 32, 64, 64, 64, 128, 128, 4, 16, 8, 32, 16, 64]
BH = [4, 8, 4, 8, 16, 8, 16, 32, 16, 32, 64, 32, 64, 128, 64, 128, 16, 4, 32, 8, 64, 16]


# ---------------------------------------------------------------- the gate
def count_bins(blk, bd):
    return len({v >> (bd - 8) for v in blk})


def var16(blk, bd):
    """aom_variance16x16 / aom_highbd_{10,12}_variance16x16 of the 256 samples against 128 << (bd - 8), then
    av1_get_perpixel_variance's ROUND_POWER_OF_TWO( var, 8 ): (variance, per-pixel)"""
    off = 128 << (bd - 8)
    sse = sum((v - off) ** 2 for v in blk)
    s = sum(v - off for v in blk)
    if bd == 10:
        sse = (sse + 8) >> 4
        s = (s + 2) >> 2          # Python >> on a negative int is arithmetic, as libaom's on int64_t
    elif bd == 12:
        sse = (sse + 128) >> 8
        s = (s + 8) >> 4
    var = sse - (s * s) // 256    # s * s >= 0: // is C's / here
    if var < 0:
        var = 0
    return var, (var + 128) >> 8


def screen_counts(y, w, h, bd):
    c1 = c2 = 0
    for r in range(0, h - 15, 16):
        for c in range(0, w - 15, 16):
            blk = [y[(r + i) * w + c + j] for i in range(16) for j in range(16)]
            if 1 < count_bins(blk, bd) <= 4:
                c1 += 1
                if var16(blk, bd)[1] > 0:
                    c2 += 1
    return c1, c2


def screen_ibc(y, w, h, bd):
    c1, c2 = screen_counts(y, w, h, bd)
    sct = int(c1 * 256 * 10 > w * h)
    return sct, int(sct and c2 * 256 * 12 > w * h), c1, c2


# ---------------------------------------------------------------- the search
def mv_bits(d):
    q = abs(d) >> 1
    return 1 if q == 0 else 3 + q.bit_length() - 1


class Pic:
    """a luma plane of w x h visible samples, read anywhere inside aw x ah (the MI grid's extent: a reconstruction)"""

    def __init__(self, w, h, data, aw=None, ah=None):
        self.w, self.h = w, h
        self.aw, self.ah = aw or w, ah or h
        self.d = data            # row-major, aw x ah

    def at(self, x, y):
        return self.d[y * self.aw + x]


def regions(mi_row, mi_col, bsize, geo):
    rs, re, cs, ce, sb128 = geo['rs'], geo['re'], geo['cs'], geo['ce'], geo['sb128']
    sb = 128 if sb128 else 64
    mib = sb // 4
    x, y = mi_col * 4, mi_row * 4
    bw, bh = BW[bsize], BH[bsize]
    sb_row, sb_col = mi_row // mib, mi_col // mib
    above = (cs * 4 - x, ce * 4 - x - bw, rs * 4 - y, sb_row * sb - y - bh)
    left = (cs * 4 - x, sb_col * sb - x - bw, rs * 4 - y, min((sb_row + 1) * sb, re * 4) - y - bh)
    return above, left


def in_reg(reg, dy, dx):
    return reg[0] <= dx <= reg[1] and reg[2] <= dy <= reg[3]


def search(src, rec, mi_row, mi_col, bsize, geo, dvr, dvc, spb):
    """the candidates, in order: [(kind, dy, dx, cost)], kind 0 REF, 1 HASH, 2 ABOVE, 3 LEFT"""
    x, y = mi_col * 4, mi_row * 4
    bw, bh = BW[bsize], BH[bsize]
    vw, vh = min(bw, src.w - x), min(bh, src.h - y)
    above, left = regions(mi_row, mi_col, bsize, geo)

    def valid(dy, dx):
        return is_mv_valid(dy * 8, dx * 8, mi_row, mi_col, bsize, geo['hc'], geo['sx'], geo['sy'], geo['rs'],
                           geo['re'], geo['cs'], geo['ce'], geo['sb128'])

    def ok(dy, dx):
        return (in_reg(above, dy, dx) or in_reg(left, dy, dx)) and valid(dy, dx)

    def cost(dy, dx):
        sad = 0
        for j in range(vh):
            for i in range(vw):
                sad += abs(src.at(x + i, y + j) - rec.at(x + dx + i, y + dy + j))
        return sad + spb * (mv_bits(dy * 8 - dvr) + mv_bits(dx * 8 - dvc))

    out = []

    def add(kind, dy, dx, c):
        if any((o[1], o[2]) == (dy, dx) for o in out):
            return
        out.append((kind, dy, dx, c))

    # REF
    ry, rx = dvr >> 3, dvc >> 3
    if ok(ry, rx):
        add(0, ry, rx, cost(ry, rx))
    # HASH
    anchor = None
    for oy in range(0, vh - 7, 8):
        for ox in range(0, vw - 7, 8):
            win = [src.at(x + ox + i, y + oy + j) for j in range(8) for i in range(8)]
            if len(set(win)) > 1:
                anchor = (ox, oy, win)
                break
        if anchor:
            break
    if anchor:
        ox, oy, win = anchor
        best = None
        seen = 0
        for py in range(src.h - 7):
            for px in range(src.w - 7):
                if seen >= HASH_CAP:
                    break
                if [src.at(px + i, py + j) for j in range(8) for i in range(8)] != win:
                    continue
                seen += 1
                qx, qy = px - ox, py - oy
                if qx < 0 or qy < 0 or qx + vw > src.w or qy + vh > src.h:
                    continue
                if any(src.at(qx + i, qy + j) != src.at(x + i, y + j) for j in range(vh) for i in range(vw)):
                    continue
                dy, dx = qy - y, qx - x
                if not ok(dy, dx):
                    continue
                c = cost(dy, dx)
                if best is None or c < best[2]:
                    best = (dy, dx, c)
            if seen >= HASH_CAP:
                break
        if best:
            add(1, *best)
    # ABOVE, LEFT
    for kind, reg in ((2, above), (3, left)):
        if reg[1] < reg[0] or reg[3] < reg[2]:
            continue

        def okr(dy, dx):
            return in_reg(reg, dy, dx) and valid(dy, dx)

        cy = min(max(ry, reg[2]), reg[3])
        cx = min(max(rx, reg[0]), reg[1])
        bc = cost(cy, cx) if okr(cy, cx) else None
        for s in (8, 4, 2, 1):
            while True:
                nb = None
                for ddy, ddx in ((-s, -s), (-s, 0), (-s, s), (0, -s), (0, s), (s, -s), (s, 0), (s, s)):
                    ny, nx = cy + ddy, cx + ddx
                    if not okr(ny, nx):
                        continue
                    c = cost(ny, nx)
                    if (bc is None or c < bc) and (nb is None or c < nb[2]):
                        nb = (ny, nx, c)
                if nb is None:
                    break
                cy, cx, bc = nb
        if bc is None:
            continue
        fy, fx, fc = cy, cx, bc
        for ddy in range(-3, 4):
            for ddx in range(-3, 4):
                ny, nx = cy + ddy, cx + ddx
                if not okr(ny, nx):
                    continue
                c = cost(ny, nx)
                if c < fc:
                    fy, fx, fc = ny, nx, c
        add(kind, fy, fx, fc)
    return out


# ---------------------------------------------------------------- the known answers
def lcg_list(seed, count, m):
    s = seed & 0xFFFFFFFF
    out = []
    for _ in range(count):
        s = (s * 1103515245 + 12345) & 0xFFFFFFFF
        out.append((s >> 16) % m)
    return out


def text_pic(w, h, seed, m=5):
    """a page of text-like glyphs: 7 x 11 cells, each blank (0) or one of the glyphs 1..m-1 (lcg_list( seed, cells,
    m )) of 6 x 9 samples (values 250, 30, 140), as tests/av1_enc_ibc.tcyr builds it"""
    ncol, nrow = (w + 6) // 7, (h + 10) // 11
    chars = lcg_list(seed, ncol * nrow, m)
    glyph = lcg_list(seed + 1, 4 * 9 * 6, 3)
    pal = (250, 30, 140)
    d = []
    for y in range(h):
        for x in range(w):
            k = chars[(y // 11) * ncol + x // 7]
            gy, gx = y % 11, x % 7
            d.append(250 if k == 0 or gy >= 9 or gx >= 6 else pal[glyph[((k - 1) * 9 + gy) * 6 + gx]])
    return d


def noisy(d, seed):
    """d with every sample moved by -2..2 (lcg_list( seed, n, 5 ) - 2), clipped to 0..255"""
    nz = lcg_list(seed, len(d), 5)
    return [min(255, max(0, v + e - 2)) for v, e in zip(d, nz)]


def period8_pic(w, h, seed):
    """an 8 x 8 tile of two values (40, 200) repeated: every aligned window matches"""
    t = lcg_list(seed, 64, 2)
    return [(40, 200)[t[(y % 8) * 8 + x % 8]] for y in range(h) for x in range(w)]


def geo(w, h, sb128):
    mi_cols, mi_rows = 2 * ((w + 7) >> 3), 2 * ((h + 7) >> 3)
    return {'rs': 0, 're': mi_rows, 'cs': 0, 'ce': mi_cols, 'sb128': sb128, 'sx': 1, 'sy': 1, 'hc': 1}


# (label, picture kind, w, h, seed, noisy rec seed or 0, sb128, MiRow, MiCol, MiSize, dvr, dvc, spb)
SEARCH = [
    ('text 256x192, 8x8 at (20, 24)', 'text', 256, 192, 5, 0, 0, 20, 24, 3, -512, 0, 4),
    ('text 256x192, 16x16 at (32, 40)', 'text', 256, 192, 5, 0, 0, 32, 40, 6, -512, 0, 4),
    ('text 256x192, 16x16 at (32, 40), noisy reconstruction', 'text', 256, 192, 5, 9, 0, 32, 40, 6, -512, 0, 4),
    ('text 256x192, 16x16 at (32, 40), the reference in no region\'s rows: ABOVE from it clamped', 'text', 256, 192,
     5, 0, 0, 32, 40, 6, 0, -512, 4),
    ('text 512x192, 8x8 at (20, 80): the reference in its superblock row, 320 left — in LEFT alone', 'text', 512,
     192, 5, 0, 0, 20, 80, 3, 0, -2560, 4),
    ('text 512x192, 8x8 at (18, 80): the reference 320 left, ABOVE from it clamped to the row above', 'text', 512,
     192, 5, 0, 0, 18, 80, 3, 0, -2560, 4),
    ('text3 512x192, 8x8 at (46, 84): an exact match whose window is the picture\'s last 8 rows', 'text3', 512, 192,
     21, 0, 0, 46, 84, 3, 0, -2560, 4),
    ('text 256x192, 16x8 at (36, 8), reference far left', 'text', 256, 192, 7, 0, 0, 36, 8, 5, -256, -512, 6),
    ('text 512x256, 128x128 superblocks, 16x16 at (40, 8)', 'text', 512, 256, 11, 0, 1, 40, 8, 6, -1024, 0, 4),
    ('text 250x190, 16x16 at the bottom-right edge (44, 60)', 'text', 250, 190, 13, 0, 0, 44, 60, 6, -512, 0, 4),
    ('text 512x192, 16x16 at (16, 100): ABOVE settles in its last window, 3 from the pattern', 'text', 512, 192, 5,
     0, 0, 16, 100, 6, -512, 0, 4),
    ('text3 256x192, 16x16 at (20, 44): its first window flat, the anchor the next', 'text3', 256, 192, 21, 0, 0,
     20, 44, 6, -512, 0, 4),
    ('text3 256x192, 16x16 at (28, 48): an exact 16x16 match', 'text3', 256, 192, 21, 0, 0, 28, 48, 6, -512, 0, 4),
    ('period 8 512x320, 8x8 at (48, 64): more than HASH_CAP matches', 'period', 512, 320, 17, 0, 0, 48, 64, 3,
     -512, 0, 4),
]


def search_case(c):
    _, kind, w, h, seed, nseed, sb128, mr, mc, ms, dvr, dvc, spb = c
    g = geo(w, h, sb128)
    aw, ah = g['ce'] * 4, g['re'] * 4    # the MI grid's extent: the reconstruction's, the source its visible crop
    if kind == 'period':
        full = period8_pic(aw, ah, seed)
    else:
        full = text_pic(aw, ah, seed, 3 if kind == 'text3' else 5)
    src = Pic(w, h, [full[y * aw + x] for y in range(h) for x in range(w)])
    rec = Pic(aw, ah, noisy(full, nseed) if nseed else full)
    return search(src, rec, mr, mc, ms, g, dvr, dvc, spb)


def answers():
    out = []
    for c in SEARCH:
        out.append('search %s: %s' % (c[0], ' '.join('%d %d %d %d' % t for t in search_case(c))))
    global HASH_CAP
    cap = HASH_CAP
    HASH_CAP = 1 << 30
    out.append('search %s, UNCAPPED (not pinned; the cap must change it): %s' % (
        SEARCH[-1][0], ' '.join('%d %d %d %d' % t for t in search_case(SEARCH[-1]))))
    HASH_CAP = cap
    # the gate, per block: ( bins, var, per-pixel var ) for 16x16 blocks the suite builds the same way
    for bd, seed, m in ((8, 3, 4), (8, 5, 2), (10, 7, 3), (12, 9, 4), (10, 11, 2)):
        vals = lcg_list(seed, 4, 1 << bd)
        blk = [vals[v] for v in lcg_list(seed + 100, 256, m)]
        v, pp = var16(blk, bd)
        out.append('var16 bd%d seed%d m%d: bins %d var %d pp %d' % (bd, seed, m, count_bins(blk, bd), v, pp))
    # the edge of kVarThresh: a flat 16x16 with one sample raised by d (8 bits): per-pixel var 0 below, 1 at
    for d in (11, 12):
        blk = [100] * 256
        blk[0] = 100 + d
        out.append('var16 one-sample d%d: var %d pp %d' % (d, *var16(blk, 8)))
    # the rounding's edges (flat 0, the first sample d): the offset, the rounded sum of squares and sum, the floor
    for bd, d in ((10, 2), (12, 11), (10, 3), (12, 8), (10, 1)):
        blk = [0] * 256
        blk[0] = d
        out.append('var16 %d-bit flat 0 one-sample d%d: var %d pp %d' % (bd, d, *var16(blk, bd)))
    for d in (44, 46, 48):   # at 10 bits the rounded sums make the variance not monotonic in d
        blk = [400] * 256
        blk[0] = 400 + d
        out.append('var16 10-bit one-sample d%d: var %d pp %d' % (d, *var16(blk, 10)))

    # the rule at its edge, pictures as the suite builds them: (sct, ibc, counts_1, counts_2)
    def lcgblk(bd, seed, m):
        vals = lcg_list(seed, 4, 1 << bd)
        return [vals[v] for v in lcg_list(seed + 100, 256, m)]

    def pic(w, h, bd):
        return [((x * 7) + (y * 13)) & ((1 << bd) - 1) for y in range(h) for x in range(w)]

    def put(y, w, x0, y0, blk):
        for i in range(256):
            y[(y0 + i // 16) * w + x0 + i % 16] = blk[i]

    def flat(v, d):
        b = [v] * 256
        b[0] = v + d
        return b

    y = pic(64, 48, 8)
    out.append('screen 64x48 ramp: %s' % (screen_ibc(y, 64, 48, 8),))
    put(y, 64, 0, 0, lcgblk(8, 5, 2))
    out.append('screen 64x48 one block: %s' % (screen_ibc(y, 64, 48, 8),))
    for d in (11, 12, 0):
        put(y, 64, 16, 16, flat(100, d))
        out.append('screen 64x48 + flat%+d at (16,16): %s' % (d, screen_ibc(y, 64, 48, 8)))
    y = pic(48, 56, 8)
    put(y, 48, 0, 0, lcgblk(8, 5, 2))
    put(y, 48, 16, 16, flat(100, 11))
    out.append('screen 48x56 one counted block and one near-flat: %s' % (screen_ibc(y, 48, 56, 8),))
    y = pic(112, 48, 8)
    put(y, 112, 0, 0, lcgblk(8, 5, 2))
    put(y, 112, 32, 16, lcgblk(8, 3, 4))
    out.append('screen 112x48 two blocks: %s' % (screen_ibc(y, 112, 48, 8),))
    y = pic(64, 48, 10)
    put(y, 64, 0, 0, lcgblk(10, 11, 2))
    for d in (44, 48):
        put(y, 64, 16, 16, flat(400, d))
        out.append('screen 64x48 10-bit + flat%+d: %s' % (d, screen_ibc(y, 64, 48, 10)))
    return out


def libaom(cases):
    exe = os.path.join(ROOT, 'build', 'intrabc_libaom')
    lib = os.path.join(ROOT, 'ref', 'aom-build', 'libaom.a')
    if not os.path.exists(lib):
        print('SKIP --libaom: ref/aom-build/libaom.a not built (ref/README.md)')
        return 0
    subprocess.run(['cc', '-O1', '-I', os.path.join(ROOT, 'ref', 'aom'), '-I', os.path.join(ROOT, 'ref', 'aom-build'),
                    os.path.join(ROOT, 'scripts', 'refs', 'intrabc_libaom.c'), lib, '-lm', '-lpthread', '-o', exe],
                   check=True)
    rnd = random.Random(8)
    reqs, want = [], []
    for k in range(cases):
        bd = (8, 10, 12)[k % 3]
        mx = 1 << bd
        if k % 5 == 0:
            blk = [rnd.randrange(mx) for _ in range(256)]
        else:
            pal = [rnd.randrange(mx) for _ in range(rnd.randint(1, 5))]
            if k % 7 == 0:   # near-flat: per-pixel variance about the threshold
                base = rnd.randrange(mx - (32 << (bd - 8)))
                pal = [base, base + rnd.randint(0, 24 << (bd - 8))]
            blk = [rnd.choice(pal) for _ in range(256)]
            if k % 11 == 0:
                blk = [pal[0]] * 256
                blk[rnd.randrange(256)] = min(mx - 1, pal[0] + rnd.randint(1, 20 << (bd - 8)))
        reqs.append('v %d %s' % (bd, ' '.join(map(str, blk))))
        v, pp = var16(blk, bd)
        want.append('%d %d %d' % (count_bins(blk, bd), v, pp))
    res = subprocess.run([exe], input='\n'.join(reqs) + '\n', capture_output=True, text=True, check=True)
    got = res.stdout.split('\n')[:cases]
    bad = [i for i in range(cases) if got[i] != want[i]]
    if bad:
        i = bad[0]
        print('libaom MISMATCH %d of %d; first: %s\n  libaom: %s\n  port:   %s' % (len(bad), cases, reqs[i][:120],
                                                                             got[i], want[i]))
        return 1
    print('libaom ok %d' % cases)
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--libaom':
        return libaom(int(sys.argv[2]) if len(sys.argv) > 2 else 3000)
    for line in answers():
        print(line)
    return 0


if __name__ == '__main__':
    sys.exit(main())
