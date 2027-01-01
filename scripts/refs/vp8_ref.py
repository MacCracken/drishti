#!/usr/bin/env -S python3 -P
"""scripts/refs/vp8_ref.py: VP8 (RFC 6386) from the standard's text, not from src/vp8_*.cyr (0.11.0).

  vp8_ref.py tables           the tables of src/vp8_prob.cyr, from the RFC's text; the gate holds the file to them
  vp8_ref.py read FILE        every bool of an IVF file, a sum for each decoder of each frame, as scripts/refs/vpx_ref.py has
                              libvpx say it: that this port reads as libvpx does
  vp8_ref.py suite            tests/vp8/drawn.cyr: of 4,000 such streams as few as have between them all that the port saw
                              happen in any (`saw`), three times, and what libvpx or ffmpeg makes of them
  vp8_ref.py drawn SEED FILE  a stream drawn at random, which is a valid one: what the port reads is chosen as it asks for it

The text: build/vpx-spec/rfc6386.txt, https://www.rfc-editor.org/rfc/rfc6386.txt as it is (sha256 below)."""
import collections
import copy
import hashlib
import importlib.util
import multiprocessing
import os
import random
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SPEC = os.path.join(ROOT, 'build', 'vpx-spec', 'rfc6386.txt')
SPEC_SHA256 = 'c044997ae5e26f74dc28569f8866937412b2783e887c96e0c09372af78be411c'


def load(name):
    if name in sys.modules:
        return sys.modules[name]
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'scripts', 'refs', name + '.py'))
    m = sys.modules[name] = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def spec():
    """the RFC's lines, without the heads and feet of its pages"""
    if not os.path.exists(SPEC):
        raise SystemExit('vp8_ref: no %s: get https://www.rfc-editor.org/rfc/rfc6386.txt' % os.path.relpath(SPEC, ROOT))
    raw = open(SPEC, 'rb').read()
    if hashlib.sha256(raw).hexdigest() != SPEC_SHA256:
        raise SystemExit('vp8_ref: %s is not the pinned text' % os.path.relpath(SPEC, ROOT))
    return [x for x in raw.decode('utf-8').splitlines() if not re.match(r'Bankoski, et al\.|RFC 6386 ', x)]


def array(lines, head, n, nth=0):
    """the n numbers of the nth array whose declaration begins with `head`, signs with them; comments are not read"""
    at = [i for i, x in enumerate(lines) if x.strip().startswith(head)][nth]
    text = re.sub(r'/\*.*?\*/|//[^\n]*', '', '\n'.join(lines[at:at + 400]), flags=re.S)
    text = text[text.index('=') + 1:]
    got = [int(v) for v in re.findall(r'-?\b\d+\b', re.split(r';|---- End code block', text)[0])]
    if len(got) != n:
        raise SystemExit('vp8_ref: %s has %d numbers, not %d' % (head, len(got), n))
    return got


class Tables:
    def __init__(self):
        t = spec()
        self.coef = array(t, 'const Prob default_coeff_probs', 4 * 8 * 3 * 11)        # 13.5
        self.coef_update = array(t, 'const Prob coeff_update_probs', 4 * 8 * 3 * 11)  # 13.4
        self.kf_bmode = array(t, 'const Prob kf_bmode_prob [num', 10 * 10 * 9, 1)     # 11.5
        self.dc_q = array(t, 'static const int dc_qlookup', 128)                      # 14.1
        self.ac_q = array(t, 'static const int ac_qlookup', 128)
        self.mv = array(t, 'const MV_CONTEXT default_mv_context', 38)                 # 17.2
        self.mv_update = array(t, 'const MV_CONTEXT vp8_mv_update_probs', 38)
        self.kf_ymode = array(t, 'const Prob kf_ymode_prob', 4)                       # 11.2
        self.kf_uvmode = array(t, 'const Prob kf_uv_mode_prob', 3)                    # 11.4
        self.ymode = array(t, 'Prob ymode_prob', 4)                                   # 16.1
        self.uvmode = array(t, 'Prob uv_mode_prob', 3)
        self.bmode = array(t, 'const Prob bmode_prob', 9)
        self.contexts = array(t, 'const int vp8_mode_contexts', 24)                   # 16.3
        self.split = array(t, 'const Prob mvpartition_probs', 3)                      # 16.4
        self.submv = array(t, 'const Prob sub_mv_ref_prob', 15)
        self.partitions = array(t, 'const static int mv_partitions', 64)              # 20.13
        self.sixtap = array(t, 'const int filters', 48)                               # 18.3
        self.bilinear = array(t, 'const int BilinearFilters', 48)
        self.bands = array(t, 'const int coeff_bands', 16)                            # 13.3
        self.zigzag = array(t, 'static const unsigned int zigzag', 16)                # 20.16
        # Pcat1 to Pcat6, each up to its 0, and the first value of each range (13.2, 13.3)
        self.cats = [array(t, 'const Prob Pcat%d' % (k + 1), n)[:-1] for k, n in enumerate((2, 3, 4, 5, 6, 12))]
        self.bases = array(t, 'int categoryBase', 6)


# ---------------------------------------------------------------- what is read, as the RFC reads it

# The trees (8.1), as the RFC writes them: a positive entry is the next node, any other a value less 0
DC_PRED, V_PRED, H_PRED, TM_PRED, B_PRED = range(5)
NEAREST, NEAR, ZERO, NEW, SPLIT = range(5, 10)
B_DC, B_TM, B_VE, B_HE, B_LD, B_RD, B_VR, B_VL, B_HD, B_HU = range(10)
LEFT4, ABOVE4, ZERO4, NEW4 = range(4)
KF_YMODE = [-B_PRED, 2, 4, 6, -DC_PRED, -V_PRED, -H_PRED, -TM_PRED]                                          # 11.2
YMODE = [-DC_PRED, 2, 4, 6, -V_PRED, -H_PRED, -TM_PRED, -B_PRED]                                             # 16.1
UVMODE = [-DC_PRED, 2, -V_PRED, 4, -H_PRED, -TM_PRED]                                                        # 11.4
BMODE = [-B_DC, 2, -B_TM, 4, -B_VE, 6, 8, 12, -B_HE, 10, -B_RD, -B_VR, -B_LD, 14, -B_VL, 16, -B_HD, -B_HU]   # 11.2
SEGMENT = [2, 4, -0, -1, -2, -3]                                                                             # 10
MVREF = [-ZERO, 2, -NEAREST, 4, -NEAR, 6, -NEW, -SPLIT]                                                      # 16.2
PARTITION = [-3, 2, -2, 4, -0, -1]                                                                           # 16.4
SUBMV = [-LEFT4, 2, -ABOVE4, 4, -ZERO4, -NEW4]
SMALLMV = [2, 8, 4, 6, -0, -1, -2, -3, 10, 12, -4, -5, -6, -7]                                               # 17.1
EOB = 11
COEF = [-EOB, 2, -0, 4, -1, 6, 8, 12, -2, 10, -3, -4, 14, 16, -5, -6, 18, 20, -7, -8, -9, -10]               # 13.2


class Reader:
    """the bool decoder (7.3) over data; every bool is kept as vpx_ref.py's words have it"""

    def __init__(self, data, who):
        self.data, self.at, self.value, self.range, self.count, self.who = data, 0, 0, 255, 0, who
        self.said = []
        for _ in range(2):
            self.value = (self.value << 8) | self.byte()

    def byte(self):
        self.at += 1
        return self.data[self.at - 1] if self.at <= len(self.data) else 0

    def past(self):
        """whether a bit from behind the data has come in: more shifts than VP9's BoolMaxBits (its 9.2.1), 8 * sz - 8; of no data, any"""
        return bool(self.said) and 8 * (self.at - 2) + self.count > 8 * len(self.data) - 8

    def rest(self):
        """whether anything but zeros is left behind the last bool: VP9's padding (its 9.2.3)"""
        return bool(self.value & 255 or any(self.data[self.at:]))

    def bool(self, p, name=None):
        split = 1 + (((self.range - 1) * p) >> 8)
        bit = int(self.value >= split << 8)
        if bit:
            self.range -= split
            self.value -= split << 8
        else:
            self.range = split
        while self.range < 128:
            self.value <<= 1
            self.range <<= 1
            self.count += 1
            if self.count == 8:
                self.count = 0
                self.value |= self.byte()
        self.said.append((bit, p))
        return bit


class Writer:
    """in place of a Reader: what is read is made up. choose( name, p ) gives the bool, or None for a draw by p; bytes( )
    is what the bool encoder (7.3) makes of them"""

    def __init__(self, choose, r, who):
        self.choose, self.r, self.who, self.said = choose, r, who, []

    def bool(self, p, name=None):
        bit = self.choose(name, p) if self.choose else None
        if bit is None:
            bit = int(self.r.random() * 256 >= p)
        self.said.append((bit, p))
        return bit

    def bytes(self):
        out, bottom, rng, count = bytearray(), 0, 255, 24

        def carry():
            i = len(out) - 1
            while out[i] == 255:
                out[i] = 0
                i -= 1
            out[i] += 1
        for bit, p in self.said:
            split = 1 + (((rng - 1) * p) >> 8)
            if bit:
                bottom += split
                rng -= split
            else:
                rng = split
            while rng < 128:
                rng <<= 1
                if bottom & (1 << 31):
                    carry()
                bottom = (bottom << 1) & 0xffffffff
                count -= 1
                if count == 0:
                    out.append(bottom >> 24)
                    bottom &= (1 << 24) - 1
                    count = 8
        if bottom & (1 << (32 - count)):   # flush_bool_encoder
            carry()
        bottom = (bottom << (count & 7)) & 0xffffffff
        for _ in range(count >> 3):
            bottom = (bottom << 8) & 0xffffffff
        for _ in range(4):
            out.append(bottom >> 24)
            bottom = (bottom << 8) & 0xffffffff
        return bytes(out)


def literal(b, n, name=None):
    v = 0
    for _ in range(n):
        v = (v << 1) | b.bool(128, name)
    return v


def signed(b, n, name):
    v = literal(b, n, name)
    return -v if b.bool(128, name) else v


def maybe(b, n, name):
    return signed(b, n, name) if b.bool(128, name + '?') else 0


def tree(b, t, p, name, start=0):   # (its first bool has a name of its own, for who chooses)
    i = t[start + b.bool(p[start >> 1], name if start else name + '0')]
    while i > 0:
        i = t[i + b.bool(p[i >> 1], name)]
    return -i


def s16(v):
    return ((v + 32768) & 65535) - 32768


# ---------------------------------------------------------------- the transforms (14.3, 14.4), each step stored in 16 bits

class Wide(Exception):
    """a number that 16 bits do not hold"""


def wrap(v):
    return s16(v)


def held(v):
    if v != s16(v):
        raise Wide
    return v


def walsh(c, keep=wrap):
    """vp8_short_inv_walsh4x4_c"""
    c, t, out = [keep(v) for v in c], [0] * 16, [0] * 16
    for i in range(4):
        a1, b1, c1, d1 = c[i] + c[12 + i], c[4 + i] + c[8 + i], c[4 + i] - c[8 + i], c[i] - c[12 + i]
        t[i], t[4 + i], t[8 + i], t[12 + i] = keep(a1 + b1), keep(c1 + d1), keep(a1 - b1), keep(d1 - c1)
    for i in range(0, 16, 4):
        a1, b1, c1, d1 = t[i] + t[i + 3], t[i + 1] + t[i + 2], t[i + 1] - t[i + 2], t[i] - t[i + 3]
        out[i:i + 4] = [keep(v) >> 3 for v in (a1 + b1 + 3, c1 + d1 + 3, a1 - b1 + 3, d1 - c1 + 3)] if keep is held else \
            [(v + 3) >> 3 for v in (a1 + b1, c1 + d1, a1 - b1, d1 - c1)]
    return out


def idct(c, keep=wrap):
    """short_idct4x4llm_c: the residue, by rows"""
    def pair(x, y):
        got = (x * 35468 >> 16) - (y + (y * 20091 >> 16)), x + (x * 20091 >> 16) + (y * 35468 >> 16)
        return tuple(held(v) for v in got + (2 * x, 2 * y))[:2] if keep is held else got   # (ffmpeg's SIMD doubles x and y)
    c, t, out = [keep(v) for v in c], [0] * 16, [0] * 16
    for i in range(4):
        a1, b1, (c1, d1) = c[i] + c[8 + i], c[i] - c[8 + i], pair(c[4 + i], c[12 + i])
        if keep is held:
            held(a1), held(b1)
        t[i], t[12 + i], t[4 + i], t[8 + i] = keep(a1 + d1), keep(a1 - d1), keep(b1 + c1), keep(b1 - c1)
    for i in range(0, 16, 4):
        a1, b1, (c1, d1) = t[i] + t[i + 2], t[i] - t[i + 2], pair(t[i + 1], t[i + 3])
        for k, v in ((0, a1 + d1), (3, a1 - d1), (1, b1 + c1), (2, b1 - c1)):
            if keep is held:
                held(v + 4)
            out[i + k] = (v + 4) >> 3
    return out


class Mb:
    """what the first partition says of a macroblock; what lies outside the frame is one that says nothing"""

    def __init__(self):
        self.y, self.uv, self.ref, self.skip, self.mv = DC_PRED, DC_PRED, 0, 0, (0, 0)
        self.sub = [B_DC] * 16
        self.mvs = None


class Stream:
    """the state from frame to frame, and the reading of one (9.2 to 19.3)"""

    def __init__(self, tables):
        self.t = tables
        self.w = self.h = 0
        self.saw = set()   # what has happened in the frames so far, for who chooses among streams
        self.seg_before, self.seg_ever, self.wrapped, self.version = 1, False, False, 0

    def key(self):
        t = self.t
        self.coef, self.mvp, self.ymode, self.uvmode = list(t.coef), list(t.mv), list(t.ymode), list(t.uvmode)
        self.seg_abs, self.seg_q, self.seg_lf, self.seg_prob = 0, [0] * 4, [0] * 4, [255] * 3
        self.lf_ref, self.lf_mode, self.bias = [0] * 4, [0] * 4, [0] * 4

    def header(self, b, key):
        t = self.t
        if key:
            self.key()
            self.color = b.bool(128, 'color')
            self.clamping = b.bool(128, 'clamp')
        self.seg_map = 0
        self.seg = b.bool(128, 'seg')
        if self.seg:
            self.seg_map = b.bool(128, 'seg_map')
            if b.bool(128, 'seg_data'):
                self.seg_abs = b.bool(128, 'seg_abs')
                self.seg_q = [maybe(b, 7, 'seg_q') for _ in range(4)]
                self.seg_lf = [maybe(b, 6, 'seg_lf') for _ in range(4)]
            if self.seg_map:
                self.seg_prob = [literal(b, 8, 'seg_prob') if b.bool(128, 'seg_prob?') else 255 for _ in range(3)]
        self.simple = b.bool(128, 'simple')
        self.level = literal(b, 6, 'level')
        self.sharp = literal(b, 3, 'sharp')
        self.adjust = b.bool(128, 'adjust')
        if self.adjust and b.bool(128, 'adjust_new'):
            for deltas in (self.lf_ref, self.lf_mode):
                for i in range(4):
                    if b.bool(128, 'lf_delta?'):
                        deltas[i] = signed(b, 6, 'lf_delta')
        self.parts = 1 << literal(b, 2, 'parts')
        self.q = literal(b, 7, 'q')
        self.q_delta = [maybe(b, 4, 'q_delta') for _ in range(5)]
        self.new_gf = self.new_arf = 1
        self.copy_gf = self.copy_arf = 0
        if not key:
            self.new_gf = b.bool(128, 'new_gf')
            self.new_arf = b.bool(128, 'new_arf')
            if not self.new_gf:
                self.copy_gf = literal(b, 2, 'copy_gf')
            if not self.new_arf:
                self.copy_arf = literal(b, 2, 'copy_arf')
            self.bias[2] = b.bool(128, 'bias')
            self.bias[3] = b.bool(128, 'bias')
        self.keep = b.bool(128, 'keep')
        self.saved = None if self.keep else (list(self.coef), list(self.mvp), list(self.ymode), list(self.uvmode))
        self.new_last = 1 if key else b.bool(128, 'new_last')
        see = self.saw.add
        if self.seg:
            see(('segments', 'map' if self.seg_map else 'reset' if key else 'kept', self.seg_abs))
            if any(self.seg_q):
                see(('segment q', self.seg_abs, min(self.seg_q) < 0, max(self.seg_q) > 0))
            if self.level and any(self.seg_lf):
                see(('segment level', self.seg_abs, min(self.seg_lf) < 0, max(self.seg_lf) > 0))
        see(('filter', self.simple, self.level > 0, (self.sharp + 3) // 4))
        see(('partitions', self.parts))
        for i, v in enumerate(self.q_delta):
            see(('q delta', i, (v > 0) - (v < 0)))
        if not key:
            see(('golden', self.new_gf, self.copy_gf))
            see(('altref', self.new_arf, self.copy_arf))
            see(('last', self.new_last))
        see(('version', self.version))
        see(('kept', self.keep, key))
        for i, p in enumerate(t.coef_update):
            if b.bool(p, 'coef?'):
                self.coef[i] = literal(b, 8, 'coef')
        self.can_skip = b.bool(128, 'can_skip')
        if self.can_skip:
            self.p_skip = literal(b, 8, 'p_skip')
        see(('says skip', self.can_skip, key))
        if not key:
            self.p_intra, self.p_last, self.p_gf = (literal(b, 8, n) for n in ('p_intra', 'p_last', 'p_gf'))
            if b.bool(128, 'ymode?'):
                self.ymode = [literal(b, 8, 'ymode_p') for _ in range(4)]
            if b.bool(128, 'uvmode?'):
                self.uvmode = [literal(b, 8, 'uvmode_p') for _ in range(3)]
            for i, p in enumerate(t.mv_update):
                if b.bool(p, 'mv?'):
                    x = literal(b, 7, 'mv_p')
                    self.mvp[i] = x << 1 if x else 1

    def mv_part(self, b, p):   # 17.1
        a = 0
        if b.bool(p[0], 'mv_long'):
            for i in (0, 1, 2, 9, 8, 7, 6, 5, 4):
                a += b.bool(p[9 + i], 'mv_bit') << i
            if not a & 0xfff0 or b.bool(p[9 + 3], 'mv_bit'):
                a += 8
        else:
            a = tree(b, SMALLMV, p[2:9], 'mv_small')
        return -a if a and b.bool(p[1], 'mv_sign') else a

    def read_mv(self, b, best):   # its parts doubled, as the vectors are kept (18.1)
        row = best[0] + 2 * self.mv_part(b, self.mvp[:19])
        col = best[1] + 2 * self.mv_part(b, self.mvp[19:])
        if (s16(row), s16(col)) != (row, col):
            self.wrapped = True
            self.saw.add('a vector past 16 bits')
        return s16(row), s16(col)

    def near(self, m, above, left, corner):   # vp8_find_near_mvs, 16.3
        mvs, cnt, at = [(0, 0)] * 4, [0] * 4, 0
        for k, (o, weight) in enumerate(((above, 2), (left, 2), (corner, 1))):
            if not o.ref:
                continue
            if o.mv == (0, 0):
                cnt[0 if k else at] += weight
                continue
            v = o.mv if self.bias[o.ref] == self.bias[m.ref] else (s16(-o.mv[0]), s16(-o.mv[1]))
            if k == 0 or v != mvs[at]:
                at += 1
                mvs[at] = v
            if v != o.mv:
                self.saw.add(('turned', k))
            cnt[at] += weight
        if cnt[3] and mvs[at] == mvs[1]:
            cnt[1] += 1
            self.saw.add('the third vector is the first')
        cnt[3] = ((above.y == SPLIT) + (left.y == SPLIT)) * 2 + (corner.y == SPLIT)
        if cnt[2] > cnt[1]:
            self.saw.add('near and nearest exchanged')
            cnt[1], cnt[2], mvs[1], mvs[2] = cnt[2], cnt[1], mvs[2], mvs[1]
        if cnt[1] >= cnt[0]:
            mvs[0] = mvs[1]
        for i in range(4):
            self.saw.add(('count', i, cnt[i]))
        return mvs, cnt

    def clamp(self, v, x, y):   # vp8_clamp_mv: a macroblock outside the frame, in eighths
        def cut(a, place, n):
            return min(max(a, -(place * 16 << 3) - 128), ((n - 1 - place) * 16 << 3) + 128)
        out = cut(v[0], y, self.rows), cut(v[1], x, self.cols)
        for i in (0, 1):
            if out[i] != v[i]:
                self.saw.add(('clamped', i, out[i] > v[i]))
        return out

    def split(self, b, m, above, left, best):   # 16.4
        part = tree(b, PARTITION, self.t.split, 'partition')
        where = self.t.partitions[16 * part:16 * part + 16]
        m.mvs = [None] * 16

        def of(o, i):
            return o.mvs[i] if o.y == SPLIT else o.mv
        for j in range(max(where) + 1):
            k = where.index(j)
            lv = m.mvs[k - 1] if k & 3 else of(left, k + 3)
            av = m.mvs[k - 4] if k > 3 else of(above, k + 12)
            if lv == av:
                ctx = 4 if av == (0, 0) else 3
            else:
                ctx = 2 if av == (0, 0) else 1 if lv == (0, 0) else 0
            how = tree(b, SUBMV, self.t.submv[3 * ctx:3 * ctx + 3], 'submv')
            self.saw.add(('piece', part, how))
            self.saw.add(('piece by', ctx, how))
            v = lv if how == LEFT4 else av if how == ABOVE4 else (0, 0) if how == ZERO4 else self.read_mv(b, best)
            for i in range(16):
                if where[i] == j:
                    m.mvs[i] = v
        m.mv = m.mvs[15]

    def macroblock(self, b, x, y, key):   # macroblock_header( ), 19.3
        t, m = self.t, Mb()
        outside = Mb()
        above = self.mbs[y - 1][x] if y else outside
        left = self.mbs[y][x - 1] if x else outside
        corner = self.mbs[y - 1][x - 1] if x and y else outside
        if self.seg_map:
            self.map[y][x] = tree(b, SEGMENT, self.seg_prob, 'segment')
        elif key:
            self.map[y][x] = 0
        if self.can_skip:
            m.skip = b.bool(self.p_skip, 'skip')
        if key:   # 11
            m.y = tree(b, KF_YMODE, t.kf_ymode, 'kf_ymode')
            if m.y == B_PRED:
                for i in range(16):
                    a = m.sub[i - 4] if i > 3 else above.sub[i + 12]
                    v = m.sub[i - 1] if i & 3 else left.sub[i + 3]
                    m.sub[i] = tree(b, BMODE, t.kf_bmode[90 * a + 9 * v:], 'bmode')
            else:
                m.sub = [{DC_PRED: B_DC, V_PRED: B_VE, H_PRED: B_HE, TM_PRED: B_TM}[m.y]] * 16
            m.uv = tree(b, UVMODE, t.kf_uvmode, 'uvmode')
        elif not b.bool(self.p_intra, 'inter'):   # 16.1
            m.y = tree(b, YMODE, self.ymode, 'ymode')
            if m.y == B_PRED:
                m.sub = [tree(b, BMODE, t.bmode, 'bmode') for _ in range(16)]
            m.uv = tree(b, UVMODE, self.uvmode, 'uvmode')
        else:   # 16.2, 16.3
            m.ref = 2 + b.bool(self.p_gf, 'gf') if b.bool(self.p_last, 'last') else 1
            mvs, cnt = self.near(m, above, left, corner)
            m.y = tree(b, MVREF, [t.contexts[4 * cnt[i] + i] for i in range(4)], 'mvref')
            best = self.clamp(mvs[0], x, y)
            if m.y == NEAREST:
                m.mv = self.clamp(mvs[1], x, y)
            elif m.y == NEAR:
                m.mv = self.clamp(mvs[2], x, y)
            elif m.y == NEW:
                m.mv = self.read_mv(b, best)
            elif m.y == SPLIT:
                self.split(b, m, above, left, best)
        self.mbs[y][x] = m
        self.see_mb(m, x, y, key)
        if self.version == 3 and m.ref and m.y != SPLIT:
            # what libvpx makes of the vector: no further out than its border is wide, then half of it in whole samples for chroma,
            # which may round it to just outside again: then no chroma is predicted there, and old samples stay
            for v, at, n in zip(m.mv, (y, x), (self.rows, self.cols)):
                low, high = -(at * 128), (n - 1 - at) * 128
                v = low - 128 if v < low - 152 else high + 128 if v > high + 144 else v
                if not low - 152 <= 2 * (int((v + (1 if v >= 0 else -1)) / 2) & ~7) <= high + 144:
                    self.skips = True
        return m

    def see_mb(self, m, x, y, key):
        see, up, left, last = self.saw.add, y > 0, x > 0, x == self.cols - 1
        if not m.ref:
            see(('chroma', m.uv, up, left))
            if m.y != B_PRED:
                see(('luma', m.y, up, left, key))
            else:
                for i, mode in enumerate(m.sub):
                    see(('sub', mode, i < 4 and not up, not i & 3 and not left, ('last' if last else 'beyond') if i & 3 == 3 else ''))
            return
        see(('from', m.ref, m.y))
        kind = 'two' if self.version else 'six'
        luma = m.mvs if m.y == SPLIT else [m.mv] * 16
        for i, v in enumerate(luma):
            see(('vector', kind, v[0] & 7, v[1] & 7, m.y == SPLIT))
            for k, (at, n) in enumerate(((y * 16 + (i >> 2) * 4, self.rows * 16), (x * 16 + (i & 3) * 4, self.cols * 16))):
                at += v[k] >> 3
                see(('reaches', k, 'far before' if at < -8 else 'before' if at < 2 else 'far behind' if at > n + 4 else 'behind' if at > n - 7 else 'in'))
        for i in (0, 2, 8, 10):
            s = [sum(luma[i + k][c] for k in (0, 1, 4, 5)) for c in (0, 1)]
            v = [(s_ + 4 >> 3 if s_ >= 0 else -(4 - s_ >> 3)) & (~7 if self.version == 3 else ~0) for s_ in s]
            see(('chroma vector', kind, v[0] & 7, v[1] & 7))

    def factors(self, seg):   # 14.1, and dequant_init of 20.4: by the kind of block (13.3) its dc and its ac factor
        t = self.t

        def of(table, q):
            self.saw.add(('index', table is t.dc_q, self.seg, (q > 127) - (q < 0)))
            return table[min(max(q, 0), 127)]
        q, d = self.q, self.q_delta
        if self.seg:   # (cut before the deltas are added, as libvpx has it: docs/sources.md)
            q = self.seg_q[seg] + (0 if self.seg_abs else q)
            self.saw.add(('segment index', self.seg_abs, (q > 127) - (q < 0), any(d)))
            q = min(max(q, 0), 127)
        y = of(t.dc_q, q + d[0]), of(t.ac_q, q)
        return [y, (2 * of(t.dc_q, q + d[1]), max(of(t.ac_q, q + d[2]) * 155 // 100, 8)),
                (min(of(t.dc_q, q + d[3]), 132), of(t.ac_q, q + d[4])), y]

    def block(self, b, kind, ctx, first):   # 13.2, 13.3
        t, i, coefs, start = self.t, first, [0] * 16, 0
        while i < 16:
            at = ((kind * 8 + t.bands[i]) * 3 + ctx) * 11
            token = tree(b, COEF, self.coef[at:at + 11], 'token', start)
            if token == EOB:
                break
            v = token
            self.saw.add(('token', kind, token))
            if token > 4:
                v = 0
                for p in t.cats[token - 5]:
                    v = 2 * v + b.bool(p, 'extra')
                v += t.bases[token - 5]
            ctx, start = min(v, 2), 0 if v else 2
            if v and b.bool(128, 'sign'):
                v = -v
            coefs[t.zigzag[i]] = v
            i += 1
        if i == 16:
            self.saw.add(('to the end', v != 0))
        return coefs, i > first

    def residue(self, b, m, x, left, seg):   # residual_data( ), 19.3
        above, y2 = self.above[x], m.y not in (B_PRED, SPLIT)
        factors = self.factors(seg)

        def times(kind, got):   # its coefficients times their factors
            self.coded.append((kind, [v * factors[kind][i > 0] for i, v in enumerate(got[0])]))
            return got[1]
        self.saw.add(('skipped', m.skip, y2, above[8], left[8]))
        m.seg, m.any, m.blocks, had = seg, False, [], len(self.coded)
        if m.skip:
            for o in (above, left):
                o[:8] = [0] * 8
                if y2:
                    o[8] = 0
            return
        if y2:
            above[8] = left[8] = times(1, self.block(b, 1, above[8] + left[8], 0))
        for i in range(24):
            a, v = (i & 3, i >> 2) if i < 16 else (4 + (i - 16 >> 2) * 2 + (i & 1), 4 + (i - 16 >> 2) * 2 + (i >> 1 & 1))
            kind = 2 if i > 15 else 0 if y2 else 3
            above[a] = left[v] = times(kind, self.block(b, kind, above[a] + left[v], int(kind == 0)))
            m.any = m.any or above[a]
        m.any, m.blocks = bool(m.any or y2 and above[8]), self.coded[had:]

    def narrow(self):
        """whether every number of the frame's transforms fits in 16 bits as it is"""
        try:
            for i, (kind, c) in enumerate(self.coded):
                if kind == 1:
                    dc = walsh(c, held)
                    for (_, o), v in zip(self.coded[i + 1:i + 17], dc):
                        o[0] = v
                else:
                    idct(c, held)
        except Wide:
            self.saw.add('more than 16 bits')
            return False
        return True

    def frame(self, key, size, first, tokens):
        """one frame: first is its first partition's source, tokens( n ) gives those of the n token partitions"""
        if key:
            self.w, self.h = size
            self.cols, self.rows = (self.w + 15) // 16, (self.h + 15) // 16
            self.map = [[0] * self.cols for _ in range(self.rows)]
        self.header(first, key)
        parts = tokens(self.parts)
        self.sizes = [len(p.data) for p in parts if hasattr(p, 'data')]   # (of a stream that is drawn there are none yet)
        self.mbs = [[None] * self.cols for _ in range(self.rows)]
        self.above = [[0] * 9 for _ in range(self.cols)]
        self.coded, self.skips, self.wrapped = [], False, False
        for y in range(self.rows):
            left = [0] * 9
            for x in range(self.cols):
                m = self.macroblock(first, x, y, key)
                self.residue(parts[y % self.parts], m, x, left, self.map[y][x])
        if self.seg and not self.seg_map and any(   # (and it shows: by coefficients, or by the filter)
                m.any and self.factors(m.seg) != self.factors(0) or self.level and self.seg_lf[m.seg] != self.seg_lf[0] for row in self.mbs for m in row):
            self.saw.add(('a segment map stays', 'to a frame' if self.seg_before else 'over a frame without segments'))
        if self.saved:
            self.coef, self.mvp, self.ymode, self.uvmode = self.saved
        return [first] + parts


def ivf_frames(b):
    at = int.from_bytes(b[6:8], 'little')
    while at + 12 <= len(b):
        n = int.from_bytes(b[at:at + 4], 'little')
        yield b[at + 12:at + 12 + n]
        at += 12 + n


def ivf(frames, w, h):
    out = b'DKIF' + b''.join(v.to_bytes(n, 'little') for v, n in ((0, 2), (32, 2))) + b'VP80'
    out += b''.join(v.to_bytes(n, 'little') for v, n in ((w, 2), (h, 2), (30, 4), (1, 4), (len(frames), 4), (0, 4)))
    return out + b''.join(len(f).to_bytes(4, 'little') + i.to_bytes(8, 'little') + f for i, f in enumerate(frames))


def total(said, who):
    """x over a decoder's bools, as vpx_ref.py's line b has it"""
    x = 7
    for bit, p in said:
        x = (x * 1000003 ^ (bit | p << 1 | who << 9)) & 0xffffffffffffffff
    return 'b %d %d %016x' % (who, len(said), x)


def read(data, s=None):
    """the lines b of every frame of an IVF file, read by this port as the stream s"""
    s = s or Stream(Tables())
    for f in ivf_frames(data):
        tag = int.from_bytes(f[:3], 'little')
        key, size, at, s.version = not tag & 1, None, 3, tag >> 1 & 7
        if key:
            size, at = tuple(int.from_bytes(f[i:i + 2], 'little') & 0x3fff for i in (6, 8)), 10
        first = at + (tag >> 5)

        def tokens(n):
            out, p = [], first + 3 * (n - 1)
            for i in range(n):
                size = int.from_bytes(f[first + 3 * i:first + 3 * i + 3], 'little') if i < n - 1 else len(f) - p
                out.append(Reader(f[p:p + size], i + 1))
                p += size
            return out
        yield [total(b.said, b.who) for b in s.frame(key, size, Reader(f[at:first], 0), tokens)]


def spares(f, tables):
    """of each of a key frame's partitions that serves a row, and of the first: which it is, and how many of the bytes at its end are not
    needed (Reader.past)"""
    s, size, first = Stream(tables), tuple(int.from_bytes(f[i:i + 2], 'little') & 0x3fff for i in (6, 8)), 10 + (int.from_bytes(f[:3], 'little') >> 5)
    s.version = f[0] >> 1 & 7

    def tokens(n):
        ends = [first + 3 * (n - 1)]
        for i in range(n - 1):
            ends.append(ends[-1] + int.from_bytes(f[first + 3 * i:first + 3 * i + 3], 'little'))
        return [Reader(f[a:b], i + 1) for i, (a, b) in enumerate(zip(ends, ends[1:] + [len(f)]))]
    got = s.frame(True, size, Reader(f[10:first], 0), tokens)
    return [(b.who, len(b.data) - (8 * (b.at - 2) + b.count + 15) // 8) for b in got[:s.rows + 1]]


def outcomes(data, tables):
    """of each frame of an IVF file of damaged ones what a decoder is to do that conceals nothing: 'decoded', 'passed' for one with no
    key frame before it, or 'refused', and then the ones up to the next key frame are passed"""
    s, on = Stream(tables), False
    for f in ivf_frames(data):
        tag = int.from_bytes(f[:3], 'little')
        key, size, at, s.version = not tag & 1, None, 3, tag >> 1 & 7
        first = (10 if key else 3) + (tag >> 5)
        good = len(f) >= 3 and s.version < 4 and first <= len(f)
        if key and good:
            size, at = tuple(int.from_bytes(f[i:i + 2], 'little') & 0x3fff for i in (6, 8)), 10
            good = f[3:6] == b'\x9d\x01\x2a' and min(size) > 0
        if not key and not on:
            yield 'passed'
            continue
        if good:
            lies = []

            def tokens(n):
                p, out = first + 3 * (n - 1), []
                for i in range(n):
                    size = int.from_bytes(f[first + 3 * i:first + 3 * i + 3], 'little') if i < n - 1 else len(f) - p
                    if size < 0 or p + size > len(f):
                        lies.append(i)
                    out.append(Reader(f[p:p + max(size, 0)], i + 1))
                    p += size
                return out
            read_ = s.frame(key, size, Reader(f[at:first], 0), tokens)
            good = not any(b.past() for b in read_) and not lies and 0 not in s.sizes[:s.rows] and 3 not in (s.copy_gf, s.copy_arf)
        on = good
        yield 'decoded' if good else 'refused'


def damaged(data, others, r):
    """a file with one to three of its frames damaged, or gone, or another file's in its place; small pictures stay small"""
    fs = list(map(bytearray, ivf_frames(data)))
    for _ in range(r.randint(1, 3)):
        f, how = r.choice(fs), r.choice(('bit', 'bit', 'bit', 'start', 'start', 'cut', 'gone', 'again', 'other', 'byte'))
        if how in ('bit', 'start'):
            i = r.randrange(8 * min(len(f), 14 if how == 'start' else len(f)))
            f[i >> 3] ^= 1 << (i & 7)
        elif how == 'byte':
            f[r.randrange(len(f))] = r.choice((0, 1, 127, 128, 255))
        elif how == 'cut':
            del f[r.randrange(1, len(f) + 1):]
        elif how == 'gone' and len(fs) > 1:
            fs.remove(f)
        elif how == 'again':
            fs.insert(fs.index(f), bytearray(f))
        elif how == 'other':
            fs[fs.index(f)] = bytearray(r.choice(list(ivf_frames(r.choice(others)))))
    for f in fs:   # (a picture of 16383 lines is `large`'s, and slow here)
        if len(f) > 9 and not f[0] & 1:
            f[7] &= 0xc0
            f[9] &= 0xc0
    return ivf(fs, int.from_bytes(data[12:14], 'little'), int.from_bytes(data[14:16], 'little'))


# ---------------------------------------------------------------- streams drawn at random

def said(s, key):
    """which of libvpx 1.17.0 and ffmpeg 9.1 make something else of the frame just read than this port does (docs/sources.md says why)"""
    out = set()
    if s.seg:
        base = [v + (0 if s.seg_abs else s.q) for v in s.seg_q]
        # libvpx cuts a segment's index to 0..127 before it adds the deltas of 9.6; the RFC's decoder and ffmpeg cut the sum alone
        if any(min(max(b + d, 0), 127) != min(max(min(max(b, 0), 127) + d, 0), 127) for b in base for d in s.q_delta):
            out.add('ffmpeg')
        # ffmpeg cuts a level only once it has added the deltas of 9.4; the other two behind the segment's as well
        level = [v + (0 if s.seg_abs else s.level) for v in s.seg_lf]
        if s.level and s.adjust and any(v != min(max(v, 0), 63) for v in level):
            out.add('ffmpeg')
        # the segment map stays until one is sent, or a key frame begins it anew. In ffmpeg it stays over a key frame, and goes
        # with a frame that has no segments
        if not s.seg_map and (key or not s.seg_before) and s.seg_ever:
            out.add('ffmpeg')
        s.seg_ever = s.seg_ever or any(map(any, s.map))   # (until one has said other than 0, every map is the same)
    s.seg_before = s.seg
    if s.wrapped:   # a vector past 16 bits is one of the other sign (its parts are 16 bits in the RFC's decoder and in libvpx)
        out.add('ffmpeg')
    # an empty token partition that no row needs: nothing to ffmpeg, and to libvpx only behind all that are not empty
    if 0 in s.sizes:
        out.add('ffmpeg')
        if any(s.sizes[s.sizes.index(0):]):
            out.add('libvpx')
    # where the golden picture is to become the altref one and that one another, the RFC's decoder and libvpx change the altref one
    # first; ffmpeg gives each what was there before the frame
    if s.copy_gf == 2 and s.copy_arf:
        out.add('ffmpeg')
    if s.skips:
        out.add('libvpx')
    # what does not fit in 16 bits wraps (14.1, 14.3, 14.4), but not in ffmpeg's transforms for SIMD
    if not s.narrow():
        out.add('ffmpeg')
    return out


class Drawn:
    """what is chosen of a stream; all else is drawn by the probabilities it is coded with"""

    def __init__(self, seed):
        self.r = r = random.Random(seed)
        self.alone = set()   # who reads something in it otherwise than this port (`said` above)
        self.version = r.choice((0, 0, 0, 1, 2, 3))
        self.versions = r.random() < 0.1   # every frame another
        self.tokens = r.choice(('few', 'few', 'few', 'drawn', 'drawn', 'drawn', 'none', 'half'))
        self.plain = r.random() < 0.85   # a frame that somebody is known to read otherwise is drawn again
        self.motion, self.way, self.at = r.choice(('near', 'near', 'drawn', 'half')), r.getrandbits(1), 0
        self.clamp = r.getrandbits(1)
        self.plan = {}

    def put(self, name, v, n):
        self.plan[name] = [v >> i & 1 for i in reversed(range(n))]

    def choose(self, name, p):
        if self.plan.get(name):
            return self.plan[name].pop(0)
        r = self.r
        if name == 'token0' and self.tokens in ('few', 'none'):
            return int(r.random() < (0.35 if self.tokens == 'few' else 0.02))
        if name in ('token', 'extra') and self.tokens == 'half':
            return r.getrandbits(1)
        if self.motion == 'far':   # every vector new, long, and the same way: they add up until 16 bits do not hold them
            if name in ('inter', 'mv_long', 'mv_bit'):
                return int(r.random() < 0.97)
            if name == 'mv_sign':
                return self.way
            if name in ('mvref0', 'mvref'):   # MVREF: 1, 1, 1, 0
                self.at = 1 if name == 'mvref0' else self.at + 1
                return int(self.at < 4)
        if name == 'mv_long' and self.motion == 'near':
            return int(r.random() < 0.03)
        if name in ('mv_bit', 'mv_long') and self.motion == 'half':
            return r.getrandbits(1)
        return None

    def size(self):
        r = self.r
        return r.choice(((r.randint(1, 80), r.randint(1, 80)), (r.randint(1, 20), r.randint(1, 20)), (r.randint(1, 200), r.randint(1, 40)),
                         (16 * r.randint(1, 5), 16 * r.randint(1, 5))))

    def frame(self, s, key, size):
        """the bytes of one frame, and its bools"""
        before = {k: copy.deepcopy(v) for k, v in vars(s).items() if k not in ('t', 'mbs', 'coded')}
        for left in range(40 if self.plain else 1, 0, -1):
            out = self.one(s, key, size)
            alone = said(s, key)
            if not alone or left == 1:
                break
            vars(s).update(copy.deepcopy(before))
        self.alone |= alone
        return out

    def one(self, s, key, size):
        r = self.r
        self.plan = {}
        if r.random() < 0.25:
            self.put('level', 0, 6)
        self.put('clamp', self.clamp, 1)   # (ffmpeg's command takes it for the range of the samples, and converts them where it changes)
        if not key:
            gf, arf = r.choice((0, 0, 1, 2)), r.choice((0, 0, 1, 2))
            self.put('copy_gf', gf, 2)
            self.put('copy_arf', arf, 2)
            self.put('new_last', int(r.random() < 0.8), 1)
        if self.versions:
            self.version = r.randint(0, 3)
        s.version = self.version
        b = s.frame(key, size, Writer(self.choose, r, 0), lambda n: [Writer(self.choose, r, i + 1) for i in range(n)])
        first, parts = b[0].bytes(), [x.bytes() for x in b[1:]]
        tag = (0 if key else 1) | self.version << 1 | int(r.random() < 0.85) << 4 | len(first) << 5
        out = tag.to_bytes(3, 'little')
        if key:
            out += b'\x9d\x01\x2a' + b''.join((v | r.randint(0, 3) << 14).to_bytes(2, 'little') for v in size)
        return out + first + b''.join(len(x).to_bytes(3, 'little') for x in parts[:-1]) + b''.join(parts), b


def drawn(seed, tables, large=False):
    """of small pictures, or of one side to the end of its 14 bits (9.1): (the IVF file, by frame the lines of vpx_ref.py for its bools and
    its pictures, which judges make other pictures of it, what was seen in it)"""
    d, s = Drawn(seed), Stream(tables)
    made = load('vp8_pic_ref').Pictures(tables)
    if large:
        side = d.r.choice((16383, 16368, 8193, d.r.randint(4096, 16383)))
        if seed % 3 == 0:
            d.motion, d.plain = 'far', False   # (ffmpeg has other pictures of these, and no drawing again helps)
        d.size = lambda: (side, d.r.randint(1, 16)) if seed & 1 else (d.r.randint(1, 16), side)
    size = first = d.size()
    frames, sums = [], []
    for i in range(3 if large else d.r.randint(2, 8)):
        key = i == 0 or d.r.random() < 0.12
        if key and i and d.r.random() < 0.7:
            size = d.size()
        f, b = d.frame(s, key, size)
        frames.append(f)
        sums.append([total(x.said, x.who) for x in b] + [made.make(s, key)])
    s.saw |= {('alone', a) for a in d.alone}
    return ivf(frames, *first), sums, d.alone, {tuple(map(plain, x)) if isinstance(x, tuple) else x for x in s.saw}


def plain(v):
    return int(v) if isinstance(v, bool) else v


# ---------------------------------------------------------------- the suite tests/vp8.tcyr: tests/vp8/drawn.cyr

MOST = 700    # bytes of a stream of the suite
FROM = 4000   # seeds it is chosen among
EACH = 3      # streams that have a thing, where so many do


def candidate(seed):
    b, _, alone, saw = drawn(seed, candidate.tables)
    return seed, len(b), alone, saw


def pictures(b, alone):
    """the pictures an IVF file shows, one behind the other, as a judge makes them that is not in `alone`; None without one"""
    with tempfile.NamedTemporaryFile(suffix='.ivf') as f:
        f.write(b)
        f.flush()
        if 'libvpx' not in alone:
            cmd = [os.path.join(ROOT, 'ref', 'libvpx-c', 'vpxdec'), '--i420', '--rawvideo', '-o', '-', f.name]
        elif 'ffmpeg' not in alone:
            cmd = ['ffmpeg', '-v', 'error', '-threads', '1', '-i', f.name, '-noautoscale', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-']
        else:
            return None
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True)
        if r.returncode:
            raise SystemExit('vp8_ref: ' + ' '.join(cmd[:2]) + ': ' + r.stderr.decode()[-200:])
        return r.stdout


def fold(x, v):
    return (x * 1000003 ^ v) & 0xffffffffffffffff


def suite():
    """as few of the streams of FROM seeds as have between them all that any has, each thing EACH times"""
    candidate.tables = tables = Tables()
    with multiprocessing.get_context('fork').Pool(max(1, (os.cpu_count() or 2) // 2)) as pool:
        got = [c for c in pool.imap(candidate, range(FROM), 20) if c[1] <= MOST and len(c[2]) < 2]
    want = collections.Counter(x for c in got for x in c[3])
    things = len(want)
    want = {x: min(n, EACH) for x, n in want.items()}
    chosen = []
    while want:
        best = max(got, key=lambda c: (sum(x in want for x in c[3]), -c[1]))
        chosen.append(best[0])
        got.remove(best)
        for x in best[3] & want.keys():
            want[x] -= 1
            if not want[x]:
                del want[x]
    out = ['# tests/vp8/drawn.cyr — made by scripts/refs/vp8_ref.py suite, which says what the streams are. Not to be edited.',
           '# vd_part( hex ) an IVF file, in parts; vd_stream( its seed, how many frames it has, x over the sums of their bools, how',
           '# many bytes the pictures it shows have, x over them ), x as in the lines of scripts/refs/vpx_ref.py. Who made the',
           '# pictures: libvpx, or ffmpeg where libvpx is known to read something otherwise. %d things are in them.' % things,
           '# vd_cut( a partition of the first frame, how many of its last bytes no bool needs )', 'fn vd_streams(): i64 {']
    for seed in sorted(chosen):
        b, sums, alone, _ = drawn(seed, tables)
        x = 7
        for frame in sums:
            for line in frame[:-1]:
                x = fold(x, int(line.split()[3], 16))
        y, p = 7, pictures(b, alone)
        for v in p:
            y = fold(y, v)
        h = b.hex()
        out += ['    vd_part("%s");' % h[i:i + 104] for i in range(0, len(h), 104)]
        out += ['    vd_cut(%d, %d);' % x for x in spares(next(ivf_frames(b)), tables)]
        out.append('    vd_stream(%d, %d, %d, %d, %d);' % (seed, len(sums), s64(x), len(p), s64(y)))
    return '\n'.join(out + ['    return %d;   # how many' % len(chosen), '}'])


def s64(v):
    return v - (1 << 64) if v >> 63 else v


def words(b):
    """the bytes as signed numbers of 64 bits, the lowest byte first"""
    b = bytes(b) + bytes(-len(b) % 8)
    return [int.from_bytes(b[i:i + 8], 'little', signed=True) for i in range(0, len(b), 8)]


def fill(name, what, b):
    """a function that writes the bytes b"""
    w = words(b)
    out = ['# %s' % what, 'fn %s(t): i64 {' % name]
    while len(w) % 4:
        w.append(0)
    for i in range(0, len(w), 4):
        out.append('    dr_fill4(t, %d, %s);' % (i, ', '.join(map(str, w[i:i + 4]))))
    return out + ['    return 0;', '}']


def le16(v):
    return b''.join((x & 65535).to_bytes(2, 'little') for x in v)


def tables():
    t = Tables()
    out = fill('vp8_fill_coef', 'default_coeff_probs (13.5): by block type, band, context and place in the tree', t.coef)
    out += fill('vp8_fill_coef_update', 'coeff_update_probs (13.4), laid out alike', t.coef_update)
    out += fill('vp8_fill_kf_bmode', 'kf_bmode_prob (11.5): by the mode above, the mode on the left and the place in the tree', t.kf_bmode)
    out += fill('vp8_fill_q', 'dc_qlookup, then ac_qlookup (14.1), 16 bits each', le16(t.dc_q + t.ac_q))
    out += fill('vp8_fill_mv', 'default_mv_context (17.2), row then column; then vp8_mv_update_probs', t.mv + t.mv_update)
    return '\n'.join(out)


if __name__ == '__main__':
    if sys.argv[1:] == ['tables']:
        print(tables())
    elif sys.argv[1:] == ['suite']:
        print(suite())
    elif len(sys.argv) == 3 and sys.argv[1] == 'read':
        for lines in read(open(sys.argv[2], 'rb').read()):
            print('\n'.join(lines))
    elif len(sys.argv) == 4 and sys.argv[1] == 'drawn':
        with open(sys.argv[3], 'wb') as f:
            f.write(drawn(int(sys.argv[2]), Tables())[0])
    else:
        raise SystemExit(__doc__)
