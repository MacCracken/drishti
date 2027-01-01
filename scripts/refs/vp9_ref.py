#!/usr/bin/env -S python3 -P
"""scripts/refs/vp9_ref.py: the reading of VP9 from the standard's text, not from src/vp9_*.cyr (0.11.1).

  vp9_ref.py tables           the tables of src/vp9_tab.cyr, from the text; the gate holds the file to them
  vp9_ref.py suite            tests/vp9/drawn.cyr: of 2,000 such streams as few as have between them all that the port saw happen in
                              any (`saw`), and x over what it reads of each (`text_sum`)
  vp9_ref.py leaves           tests/vp9/leaves.cyr: the contexts of the references (9.3.2) for all that can be above and on the left
  vp9_ref.py drawn SEED FILE  a stream drawn at random, which is a valid one: what the port reads is chosen as it asks for it
  vp9_ref.py read FILE        what every frame of a file says, IVF or WebM, in the lines of scripts/refs/vpx_ref.py's trace: that this
                              port reads as libvpx does (with the pictures: scripts/refs/vp9_pic_ref.py read)

  vp9_ref.py text             build/vpx-spec/vp9-spec.txt, which all of these read: the words of the "VP9 Bitstream & Decoding
                              Process Specification" v0.7 of 2017-02-22, out of its PDF beside it, by PyMuPDF

WHERE THE TEXT IS WRONG OR SILENT, and libvpx's trace says what is meant (docs/sources.md): the probabilities of a partition in an
intra frame and in another are exchanged (9.3.2); a special case of more_coefs is announced and not described (9.3.4), and there is
none: it is counted when it is read; the sizes in a superframe's index stand with their lowest byte first (Annex B.2.1)."""
import hashlib
import importlib.util
import multiprocessing
import os
import random
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PDF = os.path.join(ROOT, 'build', 'vpx-spec', 'vp9-bitstream-specification-v0.7-20170222-draft.pdf')
SPEC = os.path.join(ROOT, 'build', 'vpx-spec', 'vp9-spec.txt')
SPEC_SHA256 = 'f9f7f56254fdd6e73517acad90c45cfeb33c562239bbccda40024bd1ad2449dd'


def load(name):
    if name in sys.modules:
        return sys.modules[name]
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'scripts', 'refs', name + '.py'))
    m = sys.modules[name] = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


vp8 = load('vp8_ref')   # the bool decoder and encoder, which VP9 shares, and how a tree is read
literal, tree = vp8.literal, vp8.tree
MASK = (1 << 64) - 1


# ---------------------------------------------------------------- the tables (9.3.1, 10)

def spec():
    """the text's lines, without the heads and feet of its pages"""
    if not os.path.exists(SPEC):
        raise SystemExit('vp9_ref: no %s: `vp9_ref.py text`, of the PDF' % os.path.relpath(SPEC, ROOT))
    with open(SPEC, 'rb') as f:
        raw = f.read()
    if hashlib.sha256(raw).hexdigest() != SPEC_SHA256:
        raise SystemExit('vp9_ref: %s is not the pinned text' % os.path.relpath(SPEC, ROOT))
    lines = [x.rstrip() for x in raw.decode('utf-8').splitlines()]
    foot = re.compile(r'VP9 Bitstream & Decoding Process Specification - v0\.7 |Copyright © 2017 Google, Inc\.')
    out = []
    for i, x in enumerate(lines):
        beside = any(foot.match(y) for y in lines[max(0, i - 2):i] + lines[i + 1:i + 3])   # (a page's number stands beside them)
        if not (foot.match(x) or beside and re.fullmatch(r'\s*\d+', x)):
            out.append(x)
    return out


def array(lines, name, n):
    """the n numbers of the array `name`"""
    at = [i for i, x in enumerate(lines) if re.match(re.escape(name) + r'\s*\[.*(=|\]$)', x.strip()) and '= {' in ' '.join(lines[i:i + 2])]
    if len(at) != 1:
        raise SystemExit('vp9_ref: %d arrays of the name %s' % (len(at), name))
    text = re.sub(r'/\*.*?\*/|//[^\n]*', '', '\n'.join(lines[at[0]:at[0] + 900]), flags=re.S)
    text, depth, end = text[text.index('=') + 1:], 0, 0
    for end, c in enumerate(text):
        depth += (c == '{') - (c == '}')
        if c == '}' and depth == 0:
            break
    got = [int(v) for v in re.findall(r'-?\b\d+\b', text[:end])]
    if len(got) != n:
        raise SystemExit('vp9_ref: %s has %d numbers, not %d' % (name, len(got), n))
    return got


def shaped(v, *dims):
    """the flat list v as lists of lists"""
    for d in reversed(dims[1:]):
        v = [v[i:i + d] for i in range(0, len(v), d)]
    return v


# What a frame may change of the probabilities, in the order they are kept and summed: name, dimensions
CONTEXT = (('y_mode', 4, 9), ('uv_mode', 10, 9), ('partition', 16, 3), ('coef', 4, 2, 2, 6, 6, 3), ('interp_filter', 4, 2), ('inter_mode', 7, 3),
           ('is_inter', 4), ('comp_mode', 5), ('single_ref', 5, 2), ('comp_ref', 5), ('tx8', 2, 1), ('tx16', 2, 2), ('tx32', 2, 3), ('skip', 3),
           ('mv_joint', 3), ('mv_sign', 2), ('mv_class', 2, 10), ('mv_class0_bit', 2), ('mv_bits', 2, 10), ('mv_class0_fr', 2, 2, 3), ('mv_fr', 2, 3),
           ('mv_class0_hp', 2), ('mv_hp', 2))


class Tables:
    def __init__(self):
        t = spec()
        self.scans = {}   # by the transform's size and its kind
        for size, n in enumerate((4, 8, 16)):
            for kind in ('default', 'col', 'row'):
                self.scans[size, kind] = array(t, '%s_scan_%dx%d' % (kind, n, n), n * n)
        self.scans[3, 'default'] = array(t, 'default_scan_32x32', 1024)
        self.pareto = shaped(array(t, 'pareto_table', 128 * 8), 128, 8)
        self.kf_partition = shaped(array(t, 'kf_partition_probs', 48), 16, 3)
        self.kf_y_mode = shaped(array(t, 'kf_y_mode_probs', 900), 10, 10, 9)
        self.kf_uv_mode = shaped(array(t, 'kf_uv_mode_probs', 90), 10, 9)
        self.inv_map = array(t, 'inv_map_table', 255)
        self.band4, self.band8 = array(t, 'coefband_4x4', 16), array(t, 'coefband_8x8plus', 1024)
        self.energy = array(t, 'energy_class', 12)
        self.mv_ref = shaped(array(t, 'mv_ref_blocks', 13 * 16), 13, 8, 2)
        self.extra = shaped(array(t, 'extra_bits', 33), 11, 3)
        self.wide, self.high = array(t, 'num_4x4_blocks_wide_lookup', 13), array(t, 'num_4x4_blocks_high_lookup', 13)
        self.group = array(t, 'size_group_lookup', 13)
        self.filters = shaped(array(t, 'subpel_filters', 4 * 16 * 8), 4, 16, 8)   # 8.5.2.4
        self.mode_2_counter = array(t, 'mode_2_counter', 14)
        self.dc_q = quantizers(t, 'dc_qlookup')   # 8.6.1
        self.ac_q = quantizers(t, 'ac_qlookup')
        tx = shaped(array(t, 'default_tx_probs', 4 * 2 * 3), 4, 2, 3)
        self.default = {'tx8': [x[:1] for x in tx[1]], 'tx16': [x[:2] for x in tx[2]], 'tx32': tx[3]}
        for name, *dims in CONTEXT:
            if name not in self.default:
                n = 1
                for d in dims:
                    n *= d
                self.default[name] = shaped(array(t, 'default_%s_prob%s' % (name, '' if name in ONE else 's'), n), *dims)


ONE = {'skip', 'is_inter', 'comp_mode', 'comp_ref', 'single_ref', 'mv_sign', 'mv_bits', 'mv_class0_bit', 'mv_class0_hp', 'mv_hp'}   # "..._prob", not "_probs"


def quantizers(t, name):
    v = shaped(array(t, name, 3 * 256), 3, 256)
    return {8: v[0], 10: v[1], 12: v[2]}



def copied(p):
    return {k: copy(v) for k, v in p.items()}


def copy(v):
    return [copy(x) for x in v] if isinstance(v, list) else v


def flat(v):
    if isinstance(v, list):
        for x in v:
            yield from flat(x)
    else:
        yield v


# ---------------------------------------------------------------- the trees (9.3.1)

NONE, HORZ, VERT, SPLIT = range(4)
PARTITION = [-NONE, 2, -HORZ, 4, -VERT, -SPLIT]
DC, V, H, D45, D135, D117, D153, D207, D63, TM, NEARESTMV, NEARMV, ZEROMV, NEWMV = range(14)
INTRA_MODE = [-DC, 2, -TM, 4, -V, 6, 8, 12, -H, 10, -D135, -D117, -D45, 14, -D63, 16, -D153, -D207]
SEGMENT = [2, 4, 6, 8, 10, 12, 0, -1, -2, -3, -4, -5, -6, -7]
BINARY = [0, -1]
TX32, TX16, TX8 = [-0, 2, -1, 4, -2, -3], [-0, 2, -1, -2], [-0, -1]
INTER_MODE = [-(ZEROMV - NEARESTMV), 2, -(NEARESTMV - NEARESTMV), 4, -(NEARMV - NEARESTMV), -(NEWMV - NEARESTMV)]
INTERP_FILTER = [-0, 2, -1, -2]
MV_JOINT = [-0, 2, -1, 4, -2, -3]
MV_CLASS = [-0, 2, -1, 4, 6, 8, -2, -3, 10, 12, -4, -5, -6, 14, 16, 18, -7, -8, -9, -10]
MV_FR = [-0, 2, -1, 4, -2, -3]
TOKEN = [-0, 2, -1, 4, 6, 10, -2, 8, -3, -4, 12, 14, -5, -6, 16, 18, -7, -8, -9, -10]
SMALL_TOKEN = [0, 0, -0, 4, -1, -2]   # 8.4.3

# block sizes (7.4.3); 6.4.22, 6.4.23 and subsize_lookup (10.2) by their sides in samples
SIDES = [(4, 4), (4, 8), (8, 4), (8, 8), (8, 16), (16, 8), (16, 16), (16, 32), (32, 16), (32, 32), (32, 64), (64, 32), (64, 64)]
B8, B64 = 3, 12
KEY, NON_KEY = 0, 1
INTRA, LAST, GOLDEN, ALTREF = range(4)
ALT_Q, ALT_L, REF_FRAME, SKIP = range(4)
FEATURE_BITS, FEATURE_SIGNED = (8, 6, 2, 0), (1, 1, 0, 0)
SINGLE, COMPOUND, SELECT = range(3)
SWITCHABLE = 4
TXFM = [0, 1, 2, 0, 3, 1, 2, 2, 1, 3] + [0] * 4   # mode2txfm_map (10.2): DCT_DCT, ADST_DCT, DCT_ADST, ADST_ADST by the mode
KIND = [('default', 'row', 'col', 'default')[x] for x in TXFM]   # the scan by it (6.4.25)
CAT = [[], [159], [165, 145], [173, 148, 140], [176, 155, 140, 135], [180, 157, 141, 134, 130],
       [254, 254, 254, 252, 249, 243, 230, 196, 177, 153, 140, 133, 130, 129]]   # 6.4.26


class Refused(Exception):
    """what a stream that keeps to the standard does not have"""


PADDING = 'padding that is not zero'
NO_PROBS = 'probabilities that are not there'
ABSENT = {NO_PROBS, 'a reference that is not there', 'no frame to show'}   # what a frame asks for from before the one that reading began with
MOST = 1 << 18   # samples of a damaged frame that is read here


class TooLarge(Exception):
    """a damaged stream that would take this port too long"""


class Bits:
    """f( n ) (9.1) over a frame's bytes"""

    def __init__(self, data):
        self.data, self.at = data, 0

    def f(self, n, name=None):
        v = 0
        for _ in range(n):
            if self.at >= 8 * len(self.data):
                raise Refused('the header ends early')
            v = v << 1 | self.data[self.at >> 3] >> (7 - (self.at & 7)) & 1
            self.at += 1
        return v


class Block:
    """what a block says; each 8x8 it covers refers to it"""

    def __init__(self, row, col, size):
        self.row, self.col, self.size = row, col, size
        self.segment = self.skip = self.tx = self.filter = self.uv = self.mode = 0
        self.ref = [INTRA, 0]
        self.sub = [DC] * 4
        self.mvs = [[(0, 0)] * 4, [(0, 0)] * 4]   # BlockMvs[ refList ][ block ]


class Slot:
    """what a frame that can be referred to is (8.10); picture: vp9_pic_ref.py's, or None"""

    def __init__(self, w, h, ssx, ssy, depth, picture=None):
        self.w, self.h, self.format, self.picture = w, h, (ssx, ssy, depth), picture

    def __deepcopy__(self, _):   # (it stays as it is from here on)
        return self


class Stream:
    """the state from frame to frame, and the reading of one (6.1 to 6.5, 8.3, 8.4, 8.10, 9.3); pictures: vp9_pic_ref.py's module, which
    makes the pictures, or None"""

    def __init__(self, tables, pictures=None):
        self.t, self.pictures, self.picture = tables, pictures, None
        self.limit = None   # who draws a stream says how large a transform's coefficients may be together, as a part of what fits (8.6.2)
        self.slots = [None] * 8
        self.p, self.saved = None, [None] * 4
        self.w = self.h = self.last_show = self.frame_type = 0
        self.color_space = self.color_range = 0
        self.ssx, self.ssy, self.depth = 1, 1, 8
        self.prev = None
        self.saw, self.most = set(), 1 << 28

    # -------------------------------- the uncompressed header (6.2)

    def uncompressed_header(self, b):
        f = b.f
        if f(2, 'marker') != 2:
            raise Refused('frame_marker')
        self.profile = f(1, 'profile') + 2 * f(1, 'profile')
        if self.profile == 3 and f(1, 'reserved'):
            raise Refused('reserved_zero')
        self.existing = f(1, 'existing')
        if self.existing:
            self.shown = f(3, 'shown')
            if not self.slots[self.shown]:
                raise Refused('no frame to show')
            return
        self.last_type, self.frame_type = self.frame_type, f(1, 'frame_type')
        self.show, self.resilient = f(1, 'show'), f(1, 'resilient')
        self.intra_only = self.reset = 0
        self.index, self.bias, self.hp, self.filter = [0] * 3, [0] * 4, 0, 0
        if self.frame_type == KEY:
            self.sync(f)
            self.color(f)
            self.frame_size(f)
            self.render_size(f)
            self.refresh, self.intra = 255, 1
        else:
            self.intra_only = 0 if self.show else f(1, 'intra_only')
            self.intra = self.intra_only
            self.reset = 0 if self.resilient else f(2, 'reset')
            if self.intra_only:
                self.sync(f)
                if self.profile > 0:
                    self.color(f)
                else:
                    self.color_space, self.color_range, self.ssx, self.ssy, self.depth = 1, 0, 1, 1, 8
                self.refresh = f(8, 'refresh')
                self.frame_size(f)
                self.render_size(f)
            else:
                self.refresh = f(8, 'refresh')
                for i in range(3):
                    self.index[i] = f(3, 'index')
                    self.bias[LAST + i] = f(1, 'bias')
                self.size_with_refs(f)
                self.hp = f(1, 'hp')
                self.filter = SWITCHABLE if f(1, 'switchable') else (1, 0, 2, 3)[f(2, 'filter')]
        self.refresh_context, self.parallel = (f(1, 'refresh_context'), f(1, 'parallel')) if not self.resilient else (0, 1)
        self.context = f(2, 'context')
        if self.intra or self.resilient:
            self.past_independence()
            if self.frame_type == KEY or self.resilient or self.reset == 3:
                self.saved = [copied(self.p) for _ in range(4)]
            elif self.reset == 2:
                self.saved[self.context] = copied(self.p)
            self.context = 0
        self.level, self.sharp = f(6, 'level'), f(3, 'sharp')
        self.delta = f(1, 'delta')
        if self.delta and f(1, 'delta_update'):
            for deltas, name in ((self.ref_delta, 'ref_delta'), (self.mode_delta, 'mode_delta')):
                for i in range(len(deltas)):
                    if f(1, name + '?'):
                        deltas[i] = self.signed(f, 6, name)
        self.q = f(8, 'q')
        self.q_delta = [self.signed(f, 4, 'q_delta') if f(1, 'q_delta?') else 0 for _ in range(3)]   # y dc, uv dc, uv ac
        self.lossless = self.q == 0 and not any(self.q_delta)
        self.segmentation(f)
        self.tiles(f)
        self.header_size = f(16, 'header_size')
        if self.header_size == 0:
            raise Refused('header_size_in_bytes')

    @staticmethod
    def signed(f, n, name):   # s( n ): the value, then its sign
        v = f(n, name)
        return -v if f(1, name) else v

    @staticmethod
    def sync(f):
        if (f(8, 'sync0'), f(8, 'sync1'), f(8, 'sync2')) != (0x49, 0x83, 0x42):
            raise Refused('frame_sync_code')

    def color(self, f):   # 6.2.2
        self.depth = (12 if f(1, 'twelve') else 10) if self.profile >= 2 else 8
        self.color_space = f(3, 'color_space')
        odd = self.profile & 1
        if self.color_space != 7:
            self.color_range = f(1, 'color_range')
            self.ssx, self.ssy = (f(1, 'ssx'), f(1, 'ssy')) if odd else (1, 1)
            if odd and (self.ssx and self.ssy or f(1, 'reserved')):
                raise Refused('4:2:0 in profile 1 or 3, or reserved_zero')
        else:
            self.color_range = 1
            if not odd:
                raise Refused('RGB in profile 0 or 2')
            self.ssx = self.ssy = 0
            if f(1, 'reserved'):
                raise Refused('reserved_zero')

    def frame_size(self, f):
        w = f(16, 'width') + 1
        self.image_size(w, f(16, 'height') + 1)

    def render_size(self, f):
        self.render = self.w, self.h
        if f(1, 'render?'):
            w = f(16, 'render') + 1
            self.render = w, f(16, 'render') + 1

    def size_with_refs(self, f):   # 6.2.5, and what 7.2.5 asks of the three
        refs = [self.slots[i] for i in self.index]
        if None in refs:
            raise Refused('a reference that is not there')
        for i in range(3):
            if f(1, 'found'):
                self.saw.add(('size of', i))
                size = refs[i].w, refs[i].h
                break
        else:
            size = f(16, 'width') + 1,
            size += f(16, 'height') + 1,
        w, h = size
        fits = [2 * w >= r.w and 2 * h >= r.h and w <= 16 * r.w and h <= 16 * r.h for r in refs]
        if not any(fits):
            raise Refused('no reference of a size that can be scaled')
        if any(r.format != (self.ssx, self.ssy, self.depth) for r in refs):
            raise Refused('a reference of another format')
        self.fits = fits
        self.image_size(w, h)
        self.render_size(f)

    def image_size(self, w, h):   # 6.2.6, 7.2.6
        same = (w, h) == (self.w, self.h)
        if w * h > self.most:
            raise TooLarge
        self.cols, self.rows = (w + 7) >> 3, (h + 7) >> 3
        if not same:
            self.prev_segments = [[0] * self.cols for _ in range(self.rows)]
        self.resized = w != self.w, h != self.h
        self.use_prev = bool(same and self.last_show and not self.resilient and not (self.frame_type == KEY or self.intra_only))
        self.last_show = self.show
        self.w, self.h = w, h

    def past_independence(self):   # setup_past_independence( ), 7.2
        self.features, self.absolute = [[None] * 4 for _ in range(8)], 0
        self.prev_segments = [[0] * self.cols for _ in range(self.rows)]
        self.ref_delta, self.mode_delta = [1, 0, -1, -1], [0, 0]
        self.bias = [0] * 4
        self.p = copied(self.t.default)

    def segmentation(self, f):   # 6.2.11
        self.update_map = self.temporal = 0
        self.tree_probs, self.pred_probs = [0] * 7, [0] * 3
        self.segments = f(1, 'segments')
        if not self.segments:
            return
        self.update_map = f(1, 'update_map')
        if self.update_map:
            def prob(name):
                return f(8, name) if f(1, name + '?') else 255
            self.tree_probs = [prob('tree_prob') for _ in range(7)]
            self.temporal = f(1, 'temporal')
            self.pred_probs = [prob('pred_prob') if self.temporal else 255 for _ in range(3)]
        if f(1, 'update_data'):
            self.absolute = f(1, 'absolute')
            for i in range(8):
                for j in range(4):
                    self.features[i][j] = None
                    if f(1, 'feature?'):
                        v = f(FEATURE_BITS[j], 'feature%d' % j)
                        self.features[i][j] = -v if FEATURE_SIGNED[j] and f(1, 'feature_sign') else v

    def tiles(self, f):   # 6.2.13, 6.2.14
        wide = (self.cols + 7) >> 3
        low = high = 0
        while 64 << low < wide:
            low += 1
        high = 1
        while wide >> high >= 4:
            high += 1
        self.tile_cols = low
        while self.tile_cols < high - 1 and f(1, 'tile_cols'):
            self.tile_cols += 1
        if self.tile_cols > 6:
            raise Refused('tile_cols_log2')
        self.tile_rows = f(1, 'tile_rows')
        if self.tile_rows:
            self.tile_rows += f(1, 'tile_rows')

    # -------------------------------- the compressed header (6.3)

    def diff(self, b, v, name):   # diff_update_prob( ) for each number of v
        for i, x in enumerate(v):
            if isinstance(x, list):
                self.diff(b, x, name)
            elif b.bool(252, name + '?'):
                v[i] = self.remapped(self.term_subexp(b), x)

    @staticmethod
    def term_subexp(b):   # 6.3.4
        for n, base in ((4, 0), (4, 16), (5, 32)):
            if not b.bool(128, 'subexp'):
                return literal(b, n, 'subexp_val') + base
        v = literal(b, 7, 'subexp_val7')
        return v + 64 if v < 65 else (v << 1) - 1 + b.bool(128, 'subexp_val')

    def remapped(self, delta, prob):   # 6.3.5, 6.3.6
        if delta >= 255:
            raise Refused('deltaProb')

        def recentered(v, m):
            return v if v > 2 * m else m - (v + 1 >> 1) if v & 1 else m + (v >> 1)
        v, m = self.t.inv_map[delta], prob - 1
        return 1 + recentered(v, m) if m << 1 <= 255 else 255 - recentered(v, 254 - m)

    def compressed_header(self, b):
        p = self.p
        if self.lossless:
            self.tx_mode = 0
        else:
            self.tx_mode = literal(b, 2, 'tx_mode')
            if self.tx_mode == 3:
                self.tx_mode += b.bool(128, 'tx_select')
        if self.tx_mode == 4:
            for name in ('tx8', 'tx16', 'tx32'):
                self.diff(b, p[name], name)
        for size in range(min(self.tx_mode, 3) + 1):
            if b.bool(128, 'coefs?'):
                for i in range(2):
                    for j in range(2):
                        for k in range(6):
                            self.diff(b, p['coef'][size][i][j][k][0:3 if k == 0 else 6], 'coef')
        self.diff(b, p['skip'], 'skip')
        self.reference_mode = SINGLE
        if self.intra:
            return
        self.diff(b, p['inter_mode'], 'inter_mode')
        if self.filter == SWITCHABLE:
            self.diff(b, p['interp_filter'], 'interp_filter')
        self.diff(b, p['is_inter'], 'is_inter')
        if any(self.bias[i] != self.bias[1] for i in (2, 3)):   # 6.3.12
            if b.bool(128, 'non_single'):
                self.reference_mode = SELECT if b.bool(128, 'reference_select') else COMPOUND
                self.compound()
        if self.reference_mode == SELECT:
            self.diff(b, p['comp_mode'], 'comp_mode')
        if self.reference_mode != COMPOUND:
            self.diff(b, p['single_ref'], 'single_ref')
        if self.reference_mode != SINGLE:
            self.diff(b, p['comp_ref'], 'comp_ref')
        self.diff(b, p['y_mode'], 'y_mode')
        self.diff(b, p['partition'], 'partition')
        mv = self.mv_probs
        mv(b, p['mv_joint'])
        for i in range(2):
            for name in ('mv_sign', 'mv_class', 'mv_class0_bit', 'mv_bits'):
                mv(b, p[name], i)
        for i in range(2):
            mv(b, p['mv_class0_fr'], i)
            mv(b, p['mv_fr'], i)
        if self.hp:
            for i in range(2):
                mv(b, p['mv_class0_hp'], i)
                mv(b, p['mv_hp'], i)

    def mv_probs(self, b, v, only=None):   # update_mv_prob( ), 6.3.17
        for i, x in enumerate(v):
            if only is not None and i != only:
                continue
            if isinstance(x, list):
                self.mv_probs(b, x)
            elif b.bool(252, 'mv?'):
                v[i] = literal(b, 7, 'mv_prob') << 1 | 1

    def compound(self):   # 6.3.18
        if self.bias[LAST] == self.bias[GOLDEN]:
            self.fixed, self.var = ALTREF, (LAST, GOLDEN)
        elif self.bias[LAST] == self.bias[ALTREF]:
            self.fixed, self.var = GOLDEN, (LAST, ALTREF)
        else:
            self.fixed, self.var = LAST, (GOLDEN, ALTREF)

    # -------------------------------- a tile (6.4)

    def tile(self, b, row, col):
        def at(i, n, log2):   # get_tile_offset( )
            return min((i * ((n + 7) >> 3) >> log2) << 3, n)
        self.b = b
        if b.bool(128, 'marker'):
            raise Refused('the marker bit')
        self.col0, self.col1 = at(col, self.cols, self.tile_cols), at(col + 1, self.cols, self.tile_cols)
        for r in range(at(row, self.rows, self.tile_rows), at(row + 1, self.rows, self.tile_rows), 8):
            self.left_nz, self.left_part, self.left_pred = [[0] * 32 for _ in range(3)], [0] * 8, [0] * 8
            for c in range(self.col0, self.col1, 8):
                self.partition(r, c, 64)

    def partition(self, r, c, n):   # decode_partition( ); n: the side in samples
        if r >= self.rows or c >= self.cols:
            return
        num8, half = n >> 3, n >> 4
        has_rows, has_cols = r + half < self.rows, c + half < self.cols
        bsl = {8: 0, 16: 1, 32: 2, 64: 3}[n]
        above = left = 0
        for i in range(num8):
            above |= self.above_part[c + i]
            left |= self.left_part[(r + i) & 7]
        ctx = bsl * 4 + 2 * (left >> (3 - bsl) & 1) + (above >> (3 - bsl) & 1)
        probs = (self.t.kf_partition if self.intra else self.p['partition'])[ctx]
        self.side = n   # (for who chooses)
        if has_rows and has_cols:
            how = tree(self.b, PARTITION, probs, 'partition')
        elif has_cols:
            how = SPLIT if self.b.bool(probs[1], 'partition_horz') else HORZ
        elif has_rows:
            how = SPLIT if self.b.bool(probs[2], 'partition_vert') else VERT
        else:
            how = SPLIT
        self.count['partition'][ctx][how] += 1
        self.saw.add(('partition', n, how, has_rows, has_cols))
        sides = (n >> (how in (VERT, SPLIT)), n >> (how in (HORZ, SPLIT)))
        size = SIDES.index(sides)
        if size < B8 or how == NONE:
            self.block(r, c, size)
        elif how == HORZ:
            self.block(r, c, size)
            if has_rows:
                self.block(r + half, c, size)
        elif how == VERT:
            self.block(r, c, size)
            if has_cols:
                self.block(r, c + half, size)
        else:
            for y in (0, half):
                for x in (0, half):
                    self.partition(r + y, c + x, n >> 1)
        if n == 8 or how != SPLIT:
            for i in range(num8):
                self.above_part[c + i] = 15 >> {4: 0, 8: 1, 16: 2, 32: 3, 64: 4}[sides[0]]
                self.left_part[(r + i) & 7] = 15 >> {4: 0, 8: 1, 16: 2, 32: 3, 64: 4}[sides[1]]

    def plane_size(self, size, plane):   # get_plane_block_size( ), None for BLOCK_INVALID
        w, h = SIDES[size]
        s = (w >> (self.ssx if plane else 0), h >> (self.ssy if plane else 0))
        return s if s in SIDES else None

    def block(self, r, c, size):   # decode_block( )
        if size >= B8 and self.plane_size(size, 1) is None:
            raise Refused('a block whose chroma has no size')
        self.m = m = Block(r, c, size)
        self.up = self.grid[r - 1][c] if r > 0 else None
        self.left = self.grid[r][c - 1] if c > self.col0 else None
        self.intra_frame_mode_info(m) if self.intra else self.inter_frame_mode_info(m)
        total = self.residual(m)
        self.see(m)
        if m.ref[0] > INTRA and size >= B8 and total == 0:
            m.skip = 1
        w, h = (max(8, x) >> 3 for x in SIDES[size])
        for y in range(r, min(r + h, self.rows)):
            for x in range(c, min(c + w, self.cols)):
                self.grid[y][x] = m
                self.segment_ids[y][x] = m.segment

    def feature(self, m, j):   # FeatureData, or None where seg_feature_active( ) is not
        return self.features[m.segment][j] if self.segments else None

    def tx_size(self, m, select):   # 6.4.10
        most = min(3, {4: 0, 8: 1, 16: 2, 32: 3, 64: 4}[min(SIDES[m.size])])
        if not select or self.tx_mode != 4 or m.size < B8:
            return min(most, self.tx_mode, 3)
        above = self.up.tx if self.up and not self.up.skip else most
        left = self.left.tx if self.left and not self.left.skip else most
        if not self.left:
            left = above
        if not self.up:
            above = left
        ctx = int(above + left > most)
        name = {1: 'tx8', 2: 'tx16', 3: 'tx32'}[most]
        v = tree(self.b, {1: TX8, 2: TX16, 3: TX32}[most], self.p[name][ctx], 'tx_size')
        self.count[name][ctx][v] += 1
        self.saw.add(('transform', most, v, ctx))
        return v

    def read_skip(self, m):
        if self.feature(m, SKIP) is not None:
            return 1
        ctx = (self.up.skip if self.up else 0) + (self.left.skip if self.left else 0)
        v = self.b.bool(self.p['skip'][ctx], 'skip')
        self.count['skip'][ctx][v] += 1
        return v

    def modes(self, m, read):   # one for all of the block, or each of its parts
        if m.size >= B8:
            m.mode = read(0)
            m.sub = [m.mode] * 4
            return
        w, h = (x >> 2 for x in SIDES[m.size])
        for y in range(0, 2, h):
            for x in range(0, 2, w):
                v = read(y * 2 + x)
                for i in range(h):
                    for j in range(w):
                        m.sub[(y + i) * 2 + x + j] = v
        m.mode = v

    def intra_frame_mode_info(self, m):   # 6.4.6
        m.segment = tree(self.b, SEGMENT, self.tree_probs, 'segment') if self.segments and self.update_map else 0
        m.skip = self.read_skip(m)
        m.tx = self.tx_size(m, 1)

        def read(i):
            above = m.sub[i - 2] if i > 1 else self.up.sub[2 + i] if self.up else DC
            left = m.sub[i - 1] if i & 1 else self.left.sub[i + 1] if self.left else DC
            return tree(self.b, INTRA_MODE, self.t.kf_y_mode[above][left], 'intra_mode')
        self.modes(m, read)
        m.uv = tree(self.b, INTRA_MODE, self.t.kf_uv_mode[m.mode], 'uv_mode')

    def segment_id(self, m):   # inter_segment_id( ), 6.4.12
        if not self.segments:
            return 0
        w, h = (max(8, x) >> 3 for x in SIDES[m.size])
        before = min(self.prev_segments[y][x] for y in range(m.row, min(m.row + h, self.rows)) for x in range(m.col, min(m.col + w, self.cols)))
        if not self.update_map:
            self.saw.add(('segment', 'kept', before > 0))
            return before
        if not self.temporal:
            return tree(self.b, SEGMENT, self.tree_probs, 'segment')
        ctx = self.left_pred[m.row & 7] + self.above_pred[m.col]
        said = self.b.bool(self.pred_probs[ctx], 'segment_predicted')
        self.saw.add(('segment', 'predicted', said, before > 0, ctx))
        v = before if said else tree(self.b, SEGMENT, self.tree_probs, 'segment')
        for i in range(w):
            self.above_pred[m.col + i] = said
        for i in range(h):
            self.left_pred[m.row + i & 7] = said
        return v

    def beside(self):   # what 6.4.11 begins with
        a, v = self.up, self.left
        self.lref, self.aref = v.ref if v else [INTRA, 0], a.ref if a else [INTRA, 0]
        self.lintra, self.aintra = self.lref[0] <= INTRA, self.aref[0] <= INTRA
        self.lsingle, self.asingle = self.lref[1] <= 0, self.aref[1] <= 0

    def ctx_is_inter(self):
        if self.up and self.left:
            return 3 if self.lintra and self.aintra else int(self.lintra or self.aintra)
        return 2 * int(self.aintra if self.up else self.lintra) if self.up or self.left else 0

    def inter_frame_mode_info(self, m):   # 6.4.11
        self.beside()
        m.segment = self.segment_id(m)
        m.skip = self.read_skip(m)
        only = self.feature(m, REF_FRAME)
        if only is not None:
            inter = int(only != INTRA)
        else:
            ctx = self.ctx_is_inter()
            inter = self.b.bool(self.p['is_inter'][ctx], 'is_inter')
            self.count['is_inter'][ctx][inter] += 1
            self.saw.add(('is_inter', ctx))
        m.tx = self.tx_size(m, not m.skip or not inter)
        if inter:
            self.inter_block_mode_info(m, only)
            return
        ctx = self.t.group[m.size]   # 0 for the parts of a small one

        def read(i):
            y = tree(self.b, INTRA_MODE, self.p['y_mode'][ctx], 'intra_mode')
            self.count['y_mode'][ctx][y] += 1
            return y
        self.modes(m, read)
        m.uv = tree(self.b, INTRA_MODE, self.p['uv_mode'][m.mode], 'uv_mode')
        self.count['uv_mode'][m.mode][m.uv] += 1

    def ref_frames(self, m, only):   # read_ref_frames( ), 6.4.17
        if only is not None:
            m.ref = [only, 0]
            return
        b, p, count = self.b, self.p, self.count
        two = self.reference_mode == COMPOUND
        if self.reference_mode == SELECT:
            ctx = self.ctx_comp_mode()
            two = b.bool(p['comp_mode'][ctx], 'comp_mode')
            count['comp_mode'][ctx][two] += 1
            self.saw.add(('comp_mode', ctx))
        if two:
            i, ctx = self.bias[self.fixed], self.ctx_comp_ref()
            v = b.bool(p['comp_ref'][ctx], 'comp_ref')
            count['comp_ref'][ctx][v] += 1
            self.saw.add(('comp_ref', ctx, self.fixed))
            m.ref = [0, 0]
            m.ref[i], m.ref[1 - i] = self.fixed, self.var[v]
            return
        ctx = self.ctx_single(LAST)
        v = b.bool(p['single_ref'][ctx][0], 'single_ref')
        count['single_ref'][ctx][0][v] += 1
        self.saw.add(('single_ref_p1', ctx))
        m.ref = [LAST, 0]
        if v:
            ctx = self.ctx_golden()
            v = b.bool(p['single_ref'][ctx][1], 'single_ref')
            count['single_ref'][ctx][1][v] += 1
            self.saw.add(('single_ref_p2', ctx))
            m.ref = [ALTREF if v else GOLDEN, 0]

    def ctx_comp_mode(self):
        a, v, A, L, fixed = self.up, self.left, self.aref, self.lref, self.fixed
        if a and v:
            if self.asingle and self.lsingle:
                return (A[0] == fixed) ^ (L[0] == fixed)
            if self.asingle:
                return 2 + (A[0] == fixed or self.aintra)
            if self.lsingle:
                return 2 + (L[0] == fixed or self.lintra)
            return 4
        if a:
            return int(A[0] == fixed) if self.asingle else 3
        if v:
            return int(L[0] == fixed) if self.lsingle else 3
        return 1

    def ctx_comp_ref(self):
        a, v, A, L, fixed, var = self.up, self.left, self.aref, self.lref, self.fixed, self.var
        i = 1 - self.bias[fixed]   # VarRefIdx
        if a and v:
            if self.aintra and self.lintra:
                return 2
            if self.lintra:
                return 1 + 2 * (A[0 if self.asingle else i] != var[1])
            if self.aintra:
                return 1 + 2 * (L[0 if self.lsingle else i] != var[1])
            vrfa, vrfl = A[0 if self.asingle else i], L[0 if self.lsingle else i]
            if vrfa == vrfl and var[1] == vrfa:
                return 0
            if self.lsingle and self.asingle:
                if vrfa == fixed and vrfl == var[0] or vrfl == fixed and vrfa == var[0]:
                    return 4
                return 3 if vrfa == vrfl else 1
            if self.lsingle or self.asingle:
                vrfc, rfs = vrfa if self.lsingle else vrfl, vrfa if self.asingle else vrfl
                if vrfc == var[1] and rfs != var[1]:
                    return 1
                if rfs == var[1] and vrfc != var[1]:
                    return 2
                return 4
            return 4 if vrfa == vrfl else 2
        if not a and not v:
            return 2
        intra, single, R = (self.aintra, self.asingle, A) if a else (self.lintra, self.lsingle, L)
        if intra:
            return 2
        return 3 * (R[0] != var[1]) if single else 4 * (R[i] != var[1])

    def ctx_single(self, which):   # single_ref_p1
        a, v, A, L = self.up, self.left, self.aref, self.lref
        if a and v:
            if self.aintra and self.lintra:
                return 2
            if self.lintra or self.aintra:
                R, single = (A, self.asingle) if self.lintra else (L, self.lsingle)
                return 4 * (R[0] == LAST) if single else 1 + (LAST in R)
            if self.asingle and self.lsingle:
                return 2 * (A[0] == LAST) + 2 * (L[0] == LAST)
            if not self.asingle and not self.lsingle:
                return 1 + (LAST in A or LAST in L)
            rfs, crf = (A[0], L) if self.asingle else (L[0], A)
            return 3 + (LAST in crf) if rfs == LAST else int(LAST in crf)
        if not a and not v:
            return 2
        intra, single, R = (self.aintra, self.asingle, A) if a else (self.lintra, self.lsingle, L)
        if intra:
            return 2
        return 4 * (R[0] == LAST) if single else 1 + (LAST in R)

    def ctx_golden(self):   # single_ref_p2
        a, v, A, L = self.up, self.left, self.aref, self.lref
        if a and v:
            if self.aintra and self.lintra:
                return 2
            if self.lintra or self.aintra:
                R, single = (A, self.asingle) if self.lintra else (L, self.lsingle)
                if single:
                    return 3 if R[0] == LAST else 4 * (R[0] == GOLDEN)
                return 1 + 2 * (GOLDEN in R)
            if self.asingle and self.lsingle:
                if A[0] == LAST and L[0] == LAST:
                    return 3
                if A[0] == LAST:
                    return 4 * (L[0] == GOLDEN)
                if L[0] == LAST:
                    return 4 * (A[0] == GOLDEN)
                return 2 * (A[0] == GOLDEN) + 2 * (L[0] == GOLDEN)
            if not self.asingle and not self.lsingle:
                return 3 * (GOLDEN in A) if A == L else 2
            rfs, crf = (A[0], L) if self.asingle else (L[0], A)
            if rfs == GOLDEN:
                return 3 + (GOLDEN in crf)
            if rfs == ALTREF:
                return int(GOLDEN in crf)
            return 1 + 2 * (GOLDEN in crf)
        if not a and not v:
            return 2
        intra, single, R = (self.aintra, self.asingle, A) if a else (self.lintra, self.lsingle, L)
        if intra or R[0] == LAST and single:
            return 2
        return 4 * (R[0] == GOLDEN) if single else 3 * (GOLDEN in R)

    def inter_block_mode_info(self, m, only):   # 6.4.16
        b, p = self.b, self.p
        self.ref_frames(m, only)
        two = m.ref[1] > INTRA
        if not all(self.fits[r - 1] for r in m.ref if r > INTRA):   # 8.5.2.3
            raise Refused('a block that refers to a frame whose size cannot be scaled')
        self.best, self.near = [None] * 2, [None] * 2   # BestMv; NearestMv and NearMv
        for j in range(1 + two):
            found = self.find_mv_refs(m, m.ref[j], -1, j == 0)
            found = [self.best_ref(m, v) for v in found]
            self.near[j], self.best[j] = found, found[0]
        ctx = self.mode_context

        def mode():
            v = tree(b, INTER_MODE, p['inter_mode'][ctx], 'inter_mode')
            self.count['inter_mode'][ctx][v] += 1
            self.saw.add(('inter mode', v, ctx, m.size < B8, two))
            return NEARESTMV + v
        if self.feature(m, SKIP) is not None:
            m.mode = ZEROMV
            if m.size < B8:
                raise Refused('a small block in a segment that is skipped')
        elif m.size >= B8:
            m.mode = mode()
        m.filter = self.filter
        if self.filter == SWITCHABLE:
            left = self.left.filter if self.left and self.lref[0] > INTRA else 3
            above = self.up.filter if self.up and self.aref[0] > INTRA else 3
            c = left if left == above else above if left == 3 else left if above == 3 else 3
            m.filter = tree(b, INTERP_FILTER, p['interp_filter'][c], 'interp_filter')
            self.count['interp_filter'][c][m.filter] += 1
            self.saw.add(('filter', m.filter, c))
        if m.size >= B8:
            for j, v in enumerate(self.assign_mv(m.mode, two)):
                m.mvs[j] = [v] * 4
            return
        w, h = (x >> 2 for x in SIDES[m.size])
        for y in range(0, 2, h):
            for x in range(0, 2, w):
                m.mode = mode()
                if m.mode in (NEARESTMV, NEARMV):
                    for j in range(1 + two):
                        self.append_sub8x8(m, y * 2 + x, j)
                for j, v in enumerate(self.assign_mv(m.mode, two)):
                    for i in range(h):
                        for k in range(w):
                            m.mvs[j][(y + i) * 2 + x + k] = v

    def assign_mv(self, mode, two):   # 6.4.18
        out = []
        for j in range(1 + two):
            v = (0, 0)
            if mode == NEWMV:
                v = self.read_mv(j)
            elif mode in (NEARESTMV, NEARMV):
                v = self.near[j][mode - NEARESTMV]
            out.append(v)
        return out

    @staticmethod
    def small(v):   # use_mv_hp( )
        return abs(v[0]) >> 3 < 8 and abs(v[1]) >> 3 < 8

    def read_mv(self, j):   # 6.4.19
        b, p, best = self.b, self.p, self.best[j]
        hp = self.hp and self.small(best)
        joint = tree(b, MV_JOINT, p['mv_joint'], 'mv_joint')
        self.count['mv_joint'][joint] += 1
        v = (best[0] + (self.mv_part(0, hp) if joint in (2, 3) else 0), best[1] + (self.mv_part(1, hp) if joint in (1, 3) else 0))
        if not all(-(1 << 14) < x < (1 << 14) - 1 for x in v):
            raise Refused('a vector out of its range')
        return v

    def mv_part(self, i, hp):   # read_mv_component( ), 6.4.20
        b, p, count = self.b, self.p, self.count
        sign = b.bool(p['mv_sign'][i], 'mv_sign')
        count['mv_sign'][i][sign] += 1
        cls = tree(b, MV_CLASS, p['mv_class'][i], 'mv_class')
        count['mv_class'][i][cls] += 1
        self.saw.add(('vector class', i, cls, bool(hp)))

        def last(fr_probs, fr_count, hp_name):
            fr = tree(b, MV_FR, fr_probs, 'mv_fr')
            fr_count[fr] += 1
            v = b.bool(p[hp_name][i], 'mv_hp') if hp else 1
            count[hp_name][i][v] += 1   # (also where it is not read: 9.3, 9.3.4)
            return fr << 1 | v
        if cls == 0:
            d = b.bool(p['mv_class0_bit'][i], 'mv_bit')
            count['mv_class0_bit'][i][d] += 1
            v = (d << 3 | last(p['mv_class0_fr'][i][d], count['mv_class0_fr'][i][d], 'mv_class0_hp')) + 1
        else:
            d = 0
            for k in range(cls):
                bit = b.bool(p['mv_bits'][i][k], 'mv_bit')
                count['mv_bits'][i][k][bit] += 1
                d |= bit << k
            v = (2 << cls + 2) + (d << 3 | last(p['mv_fr'][i], count['mv_fr'][i], 'mv_hp')) + 1
        return -v if sign else v

    # -------------------------------- motion vector prediction (6.5)

    def inside(self, r, c):
        return 0 <= r < self.rows and self.col0 <= c < self.col1

    def clamped(self, m, v, border):   # clamp_mv_row( ), clamp_mv_col( )
        w, h = (max(8, x) >> 3 for x in SIDES[m.size])

        def cut(x, at, n, size):
            return min(max(x, -(at * 64) - border), (n - size - at) * 64 + border)
        out = cut(v[0], m.row, self.rows, h), cut(v[1], m.col, self.cols, w)
        if out != v:
            self.saw.add(('clamped', out[0] != v[0], out[1] != v[1], border))
        return out

    def find_mv_refs(self, m, ref, block, context=False):   # 6.5.1
        found, other, counter = [], False, 0

        def add(v, why):   # add_mv_ref_list( )
            if len(found) < 2 and v not in found:
                found.append(v)
                self.saw.add(('candidate', len(found), why))
                if max(m.row, m.col) > 1023:
                    self.saw.add(('candidate behind', m.row >> 10, m.col >> 10))
        places = [(m.row + dr, m.col + dc) for dr, dc in self.t.mv_ref[m.size]]
        for i, (r, c) in enumerate(places):
            if not self.inside(r, c):
                self.saw.add(('outside', c == self.col1, r == self.rows, self.tile_cols > 0))
                continue
            other, o = True, self.grid[r][c]
            if i < 2:
                counter += self.t.mode_2_counter[o.mode]
            if ref in o.ref:
                j = o.ref.index(ref)
                k = 3
                if len(set(o.mvs[j])) > 1:
                    self.saw.add(('of a small block', i, block))
                if i < 2 and block >= 0:
                    k = ((1, 2), (1, 3), (3, 2), (3, 3))[block][c == m.col]
                add(o.mvs[j][k], 'near' if i < 2 else 'far')
        before = self.prev[m.row][m.col] if self.use_prev else None
        if before and ref in before.ref:
            add(before.mvs[before.ref.index(ref)][3], 'before')

        def differs(o, why):   # if_diff_ref_frame_add_mv( )
            v = [o.mvs[j][3] for j in (0, 1)]
            for j in (0, 1):
                if o.ref[j] > INTRA and o.ref[j] != ref and (j == 0 or v[0] != v[1]):
                    turn = self.bias[o.ref[j]] != self.bias[ref]
                    add((-v[j][0], -v[j][1]) if turn else v[j], (why, 'turned' if turn else 'as it is'))
        if other:
            for r, c in places:
                if self.inside(r, c):
                    differs(self.grid[r][c], 'other')
        if before:
            differs(before, 'other before')
        if context:
            self.mode_context = {0: 2, 1: 3, 2: 4, 3: 1, 4: 3, 6: 0, 9: 5, 10: 5, 12: 5, 18: 6}[counter]   # counter_to_context
        found += [(0, 0)] * (2 - len(found))
        return [self.clamped(m, v, 128) for v in found]

    def best_ref(self, m, v):   # find_best_ref_mvs( ), 6.5.12
        if not self.hp or not self.small(v):
            v = tuple(x - (1 if x > 0 else -1) if x & 1 else x for x in v)
        return self.clamped(m, v, (160 - 4) << 3)

    def append_sub8x8(self, m, block, j):   # 6.5.14
        found = self.find_mv_refs(m, m.ref[j], block)
        mvs = m.mvs[j]
        if block == 0:
            out = found
        else:
            out = [mvs[2 if block == 3 else 0]]
            for v in ([mvs[1], mvs[0]] if block == 3 else []) + found + [(0, 0)]:
                if len(out) < 2 and v != out[0]:
                    out.append(v)
            out += [(0, 0)] * (2 - len(out))
        self.near[j] = out

    # -------------------------------- the coefficients (6.4.21 to 6.4.26)

    def uv_tx(self, m):
        if m.size < B8:
            return 0
        return min(m.tx, 3, {4: 0, 8: 1, 16: 2, 32: 3, 64: 4}[min(self.plane_size(m.size, 1))])

    def residual(self, m):
        total, size, inter = 0, max(m.size, B8), m.ref[0] > INTRA
        for plane in range(3):
            tx = self.uv_tx(m) if plane else m.tx
            step = 1 << tx
            w, h = (x >> 2 for x in self.plane_size(size, plane)) if size > B8 or not plane else (2 >> self.ssx, 2 >> self.ssy)
            sx, sy = (self.ssx, self.ssy) if plane else (0, 0)
            x0, y0 = m.col * 8 >> sx >> 2, m.row * 8 >> sy >> 2   # in fours of samples
            xs, ys = self.cols * 2 >> sx, self.rows * 2 >> sy
            above, left = self.above_nz[plane], self.left_nz[plane]
            if inter and self.picture:
                if m.size < B8:
                    for i in range(w * h):
                        self.picture.inter(m, plane, 4 * (x0 + i % w), 4 * (y0 + i // w), 4, 4, i)
                else:
                    self.picture.inter(m, plane, 4 * x0, 4 * y0, 4 * w, 4 * h, 0)
            index = 0
            for y in range(y0, y0 + h, step):
                for x in range(x0, x0 + w, step):
                    nonzero = 0
                    inside = x < xs and y < ys
                    if inside and self.picture and not inter:
                        self.picture.predict(m, plane, 4 * x, 4 * y, self.left is not None or x > x0, self.up is not None or y > y0, x - x0 + step < w, tx, index)
                    if inside and not m.skip:
                        a = any(above[i] for i in range(x, x + step) if i < xs)
                        v = any(left[i & 15] for i in range(y, y + step) if i < ys)
                        nonzero = self.tokens(m, plane, tx, index, a + v, inter)
                        if nonzero and self.picture:
                            self.picture.reconstruct(plane, 4 * x, 4 * y, tx, self.coefs, self.transform)
                            if self.limit and self.picture.wide:
                                raise Refused(self.pictures.WIDE)
                        total += nonzero
                        if nonzero and (x + step > xs or y + step > ys):
                            self.saw.add(('over the edge', x + step > xs and x > x0, y + step > ys and y > y0, plane > 0, tx))
                    for i in range(step):
                        above[x + i] = nonzero
                        left[y + i & 15] = nonzero
                    index += 1
        return total

    def factors(self, m, plane):   # 8.6.1
        q, d = self.q, self.q_delta
        v = self.feature(m, ALT_Q)
        if v is not None:
            q = min(max(v + (0 if self.absolute else q), 0), 255)

        def of(table, i):
            self.saw.add(('index', table is self.t.dc_q, (i > 255) - (i < 0)))
            return table[self.depth][min(max(i, 0), 255)]
        return of(self.t.dc_q, q + d[1 if plane else 0]), of(self.t.ac_q, q + (d[2] if plane else 0))

    def tokens(self, m, plane, tx, index, ctx, inter):
        b, t = self.b, self.t
        self.coefs = {}
        if plane or tx == 3 or tx == 0 and (self.lossless or inter):   # 6.4.25
            self.transform, kind = 0, 'default'
        else:
            mode = m.sub[index] if tx == 0 and m.size < B8 else m.mode
            self.transform, kind = TXFM[mode], KIND[mode]
        scan, n = t.scans[tx, kind], 4 << tx
        probs, counts, mores = (self.p['coef'][tx][plane > 0][inter], self.count['token'][tx][plane > 0][inter], self.count['more'][tx][plane > 0][inter])
        cache, check, c = {}, True, 0
        dc, ac = self.factors(m, plane)
        self.room = int(self.limit * (1 << self.depth + 7)) if self.limit else None
        self.saw.add(('coefficients', tx, kind, plane > 0, inter))
        for c, pos in enumerate(scan):
            band = (t.band8 if tx else t.band4)[c]
            if c:   # the neighbours, 9.3.2
                i, j = divmod(pos, n)
                over, before = pos - n, pos - 1
                if i and j:
                    two = (over, over) if kind == 'col' else (before, before) if kind == 'row' else (over, before)
                else:
                    two = (over, over) if i else (before, before)
                ctx = 1 + cache[two[0]] + cache[two[1]] >> 1
            p = probs[band][ctx]
            self.factor = (ac if pos else dc) / (1 + (tx == 3))
            if check:
                more = b.bool(p[0], 'more_coefs' if c else 'more_coefs0')
                mores[band][ctx][more] += 1
                if not more:
                    break
            token = tree(b, TOKEN, self.pareto(p), 'token')
            counts[band][ctx][min(2, token)] += 1
            cache[pos] = t.energy[token]
            check = token > 0
            if token:
                cat, extra, v = t.extra[token]
                bits = [255] * (self.depth - 8) + CAT[6] if cat == 6 else CAT[cat]
                for k, q in enumerate(bits):
                    self.with_bit = v + (1 << len(bits) - 1 - k)
                    v += b.bool(q, 'extra') << len(bits) - 1 - k
                if b.bool(128, 'sign'):
                    v = -v
                self.saw.add(('token', token, self.depth if cat == 6 else 0))
                v *= ac if pos else dc
                if tx == 3:
                    v = int(v / 2) if abs(v) < 1 << 50 else v
                self.coef_sum = (self.coef_sum * 1000003 ^ (pos | (v & 0xffffffff) << 16)) & MASK
                self.coef_n += 1
                self.coefs[pos] = v
                if self.limit:
                    self.room -= abs(v)
        else:
            c = len(scan)
            self.saw.add(('to the end', tx, check))
        return int(c > 0)

    def pareto(self, p):   # 9.3.2: the probabilities of the token's tree
        x, t = (p[2] - 1) // 2, self.t.pareto
        rest = t[x] if p[2] & 1 else [u + v >> 1 for u, v in zip(t[x], t[x + 1])]
        return [p[1], p[2]] + rest

    # -------------------------------- a frame (6.1, 8.1, 8.4.2, 8.10)

    def frame(self, bits, bools):
        """one frame; bits: its uncompressed header's source; bools( who, last ): that of the bool decoder `who`, who is 0 for the
        compressed header and a tile's number from 1 on"""
        self.uncompressed_header(bits)
        if self.existing:
            self.saw.add(('shown again', self.shown))
            return
        if not self.saved[self.context]:
            raise Refused(NO_PROBS)
        self.p = copied(self.saved[self.context])
        self.count = {name: shape(dims) for name, *dims in COUNTS}
        said = [bools(0, False)]
        if said[0].bool(128, 'marker'):
            raise Refused('the marker bit')
        self.compressed_header(said[0])
        self.exit(said[0])
        lines = self.says()
        self.see_frame()
        wide = (self.cols + 7) & ~7
        self.above_nz = [[0] * (2 * wide + 16) for _ in range(3)]
        self.above_part, self.above_pred = [0] * (wide + 8), [0] * (wide + 8)
        self.grid = [[None] * self.cols for _ in range(self.rows)]
        self.segment_ids = [[0] * self.cols for _ in range(self.rows)]
        self.picture = self.pictures.Picture(self) if self.pictures else None
        n, sums = 1 << self.tile_cols + self.tile_rows, [None]
        for i in range(n):
            said.append(bools(i + 1, i == n - 1))
            self.coef_sum, self.coef_n = 7, 0
            self.tile(said[-1], i >> self.tile_cols, i & (1 << self.tile_cols) - 1)
            self.exit(said[-1])
            sums.append('t %d %d %016x' % (i + 1, self.coef_n, self.coef_sum))
        self.said, self.sums, self.lines = said, sums, lines
        if self.picture:
            self.picture.loop()
        self.end()

    @staticmethod
    def exit(b):   # exit_bool( ), 9.2.3
        if hasattr(b, 'past') and b.past():
            raise Refused('bools behind the end')
        if hasattr(b, 'rest') and b.rest():
            raise Refused(PADDING)

    def end(self):   # refresh_probs( ), 6.1.2; 8.1; 8.10
        if not self.resilient and not self.parallel:
            self.adapt()
        if self.refresh_context:
            self.saved[self.context] = copied(self.p)
        if self.segments and self.update_map:
            self.prev_segments = self.segment_ids
        self.prev = self.grid
        for i in range(8):
            if self.refresh >> i & 1:
                self.slots[i] = Slot(self.w, self.h, self.ssx, self.ssy, self.depth, self.picture)

    def told(self):
        """the frame's lines, as vpx_ref.py's trace has them but for its number"""
        if self.existing:
            shown = self.slots[self.shown].picture
            return ['X %d' % self.shown] + ([shown.told()] if shown else [])
        lines = list(self.lines)
        for i, b in enumerate(self.said):
            x = 7
            for bit, p in b.said:
                x = (x * 1000003 ^ (bit | p << 1 | i << 9)) & MASK
            lines.append('b %d %d %d %016x' % (i, len(b.data), len(b.said), x))
            if i:
                lines.append(self.sums[i])
        x = 7
        for row in self.grid:
            for m in row:
                inter = m.ref[0] > INTRA
                v = [m.size | m.mode << 8 | (0 if inter else m.uv) << 16 | m.tx << 24 | m.ref[0] << 32 | m.ref[1] << 40 | m.filter << 48 | m.skip << 56, m.segment]
                v += [vector(m.mvs[0][i]) | vector(m.mvs[1][i]) << 32 for i in range(4)] if inter else m.sub
                for y in v:
                    x = (x * 1000003 ^ y) & MASK
        s = 7
        for v in flat(self.prev_segments):
            s = (s * 1000003 ^ v) & MASK
        lines.append('m %016x %016x' % (x, s))
        lines.append('c' + ''.join(' %016x' % context_sum(p) for p in self.saved))
        if self.picture:
            lines.append(self.picture.told())
        return lines

    def says(self):
        """its lines F, h and s"""
        v = [self.resilient, self.intra_only, self.reset, self.depth, self.color_space, self.color_range, self.ssx, self.ssy, self.refresh]
        v += self.index + self.bias[1:] + list(self.render) + [self.hp, self.filter, self.refresh_context, self.parallel, self.context]
        v += [self.level, self.sharp, self.delta] + self.ref_delta + self.mode_delta + [self.q] + self.q_delta
        v += [self.tile_cols, self.tile_rows, self.tx_mode, self.reference_mode]
        out = ['F %d %d %d %d %d' % (self.frame_type == KEY, self.show, self.profile, self.w, self.h), 'h ' + ' '.join(map(str, v))]
        if self.segments:
            v = [self.update_map, self.temporal] + self.tree_probs + self.pred_probs + [self.absolute]
            out.append('s ' + ' '.join(map(str, v)) + ''.join(' -' if x is None else ' %d' % x for f in self.features for x in f))
        return out

    def adapt(self):   # 8.4
        before, count = self.saved[self.context], self.count
        p = self.p

        def merged(pre, c0, c1, most, factor):   # 8.4.1
            den = c0 + c1
            prob = min(max((c0 * 256 + (den >> 1)) // den, 1), 255) if den else 128
            f = factor * min(den, most) // most
            return pre * (256 - f) + prob * f + 128 >> 8

        def by_tree(t, i, pre, c, out, most, factor):   # 8.4.2
            two = [c[-x] if x <= 0 else by_tree(t, x, pre, c, out, most, factor) for x in t[i:i + 2]]
            out[i >> 1] = merged(pre[i >> 1], *two, most, factor)
            return sum(two)
        factor = 112 if self.intra else 128 if self.last_type == KEY else 112
        self.saw.add(('adapted', factor, self.intra))
        for size in range(4):
            for i in range(2):
                for j in range(2):
                    for k in range(6):
                        for ctx in range(3 if k == 0 else 6):
                            pre, out = before['coef'][size][i][j][k][ctx], p['coef'][size][i][j][k][ctx]
                            by_tree(SMALL_TOKEN, 2, pre, count['token'][size][i][j][k][ctx], out, 24, factor)
                            by_tree(BINARY, 0, pre, count['more'][size][i][j][k][ctx], out, 24, factor)
        if self.intra:
            return
        self.p = p = dict(copied(before), coef=p['coef'])

        def one(pre, c, out, t):   # each list of probabilities by its tree; a number is a tree of its own
            if isinstance(pre[0], list):
                for x, y, z in zip(pre, c, out):
                    one(x, y, z, t)
            elif t is BINARY:
                for i, v in enumerate(pre):
                    out[i] = merged(v, *c[i], 20, 128)
            else:
                by_tree(t, 0, pre, c, out, 20, 128)
        for name, t in (('is_inter', BINARY), ('comp_mode', BINARY), ('comp_ref', BINARY), ('single_ref', BINARY), ('inter_mode', INTER_MODE), ('y_mode', INTRA_MODE),
                        ('uv_mode', INTRA_MODE), ('partition', PARTITION), ('skip', BINARY), ('interp_filter', INTERP_FILTER), ('tx8', TX8), ('tx16', TX16), ('tx32', TX32),
                        ('mv_joint', MV_JOINT), ('mv_sign', BINARY), ('mv_class', MV_CLASS), ('mv_class0_bit', BINARY), ('mv_bits', BINARY), ('mv_class0_fr', MV_FR),
                        ('mv_fr', MV_FR), ('mv_class0_hp', BINARY), ('mv_hp', BINARY)):
            if name == 'interp_filter' and self.filter != SWITCHABLE or name[:2] == 'tx' and self.tx_mode != 4 or name[-2:] == 'hp' and not self.hp:
                continue
            one(before[name], count[name], p[name], t)

    # -------------------------------- what has happened, for who chooses among streams

    def see(self, m):
        see, inter = self.saw.add, m.ref[0] > INTRA
        small = m.size < B8
        see(('block', m.size, m.tx, inter, bool(m.skip), bool(self.intra)))
        see(('beside', self.up is not None, self.left is not None, inter, bool(self.intra)))
        if not inter:
            for v in set(m.sub):
                see(('luma', v, small, bool(self.intra)))
            see(('chroma', m.uv, m.tx, self.ssx, self.ssy))
        else:
            see(('refers', tuple(m.ref), tuple(self.bias[1:])))
        if self.segments:
            see(('segment', m.segment, tuple(x is not None for x in self.features[m.segment]), inter))

    def see_frame(self):
        see, sign = self.saw.add, lambda v: (v > 0) - (v < 0)
        kind = 'key' if self.frame_type == KEY else 'intra' if self.intra else 'inter'
        see(('frame', kind, self.show, self.resilient, self.reset, self.refresh_context, self.parallel))
        see(('format', self.profile, self.depth, self.ssx, self.ssy, kind))
        see(('color', self.color_space, self.color_range))
        see(('context', self.context, kind))
        see(('tiles', self.tile_cols, self.tile_rows))
        see(('modes', self.tx_mode, self.reference_mode, self.filter, self.hp, kind))
        see(('lossless', self.lossless, bool(self.segments)))
        see(('previous vectors', self.use_prev, kind))
        see(('resized', self.resized, kind, bool(self.segments)))
        for i, v in enumerate(self.q_delta):
            see(('q delta', i, sign(v)))
        for i, v in enumerate(self.ref_delta + self.mode_delta):
            see(('filter delta', i, sign(v)))
        if self.segments:
            see(('segments', self.update_map, self.temporal, self.absolute, kind))
        if kind == 'inter':
            see(('scaled', len({(self.slots[i].w, self.slots[i].h) != (self.w, self.h) for i in self.index}), all(self.fits)))


COUNTS = (('y_mode', 4, 10), ('uv_mode', 10, 10), ('partition', 16, 4), ('interp_filter', 4, 3), ('inter_mode', 7, 4), ('tx8', 2, 2), ('tx16', 2, 3), ('tx32', 2, 4),
          ('is_inter', 4, 2), ('comp_mode', 5, 2), ('single_ref', 5, 2, 2), ('comp_ref', 5, 2), ('skip', 3, 2), ('mv_joint', 4), ('mv_sign', 2, 2), ('mv_class', 2, 11),
          ('mv_class0_bit', 2, 2), ('mv_class0_fr', 2, 2, 4), ('mv_class0_hp', 2, 2), ('mv_bits', 2, 10, 2), ('mv_fr', 2, 4), ('mv_hp', 2, 2),
          ('token', 4, 2, 2, 6, 6, 3), ('more', 4, 2, 2, 6, 6, 2))   # 8.3


def shape(dims):
    return [shape(dims[1:]) for _ in range(dims[0])] if len(dims) > 1 else [0] * dims[0]


def vector(v):
    return (v[0] & 65535) | (v[1] & 65535) << 16


def context_sum(p):
    """x over a context, what it has of contexts that no frame reads left out, and a component's vectors together: vp9_context in vpx_ref.py"""
    if not p:   # (none is there yet: libvpx's is all 0)
        p = {name: shape(dims) for name, *dims in CONTEXT}
    x = 7
    order = []
    for name, *_ in CONTEXT:
        if name == 'mv_sign':
            break
        v = p[name]
        order += flat([[k[0][:3]] + k[1:] for i in v for j in i for k in j] if name == 'coef' else v)
    for i in range(2):
        for name in ('mv_sign', 'mv_class', 'mv_class0_bit', 'mv_bits', 'mv_class0_fr', 'mv_fr', 'mv_class0_hp', 'mv_hp'):
            order += flat(p[name][i:i + 1])
    for v in order:
        x = (x * 1000003 ^ v) & MASK
    return x


# ---------------------------------------------------------------- streams drawn at random

class HeadWriter:
    """in place of Bits: what the uncompressed header has is made up. choose( name, n ) gives a value, or None for any"""

    def __init__(self, choose, r):
        self.choose, self.r, self.bits = choose, r, []

    def f(self, n, name=None):
        v = self.choose(name, n)
        if v is None:
            v = self.r.getrandbits(n) if n else 0
        self.bits += [v >> i & 1 for i in reversed(range(n))]
        return v

    def bytes(self, size=None):
        b = self.bits if size is None else self.bits[:-16] + [size >> i & 1 for i in reversed(range(16))]   # header_size_in_bytes, the last
        b = b + [0] * (-len(b) % 8)
        return bytes(sum(v << 7 - i for i, v in enumerate(b[k:k + 8])) for k in range(0, len(b), 8))


def ended(b):
    """a bool encoder's bytes as VP9 has them end (9.2.3): not in one that looks like a superframe's"""
    return b + b'\0' if b[-1] & 0xe0 == 0xc0 else b


class Drawn:
    """what is chosen of a stream; all else is drawn by the probabilities it is coded with"""

    def __init__(self, seed, tables, large=False):
        self.r = r = random.Random(seed)
        self.s = Stream(tables, None if large else load('vp9_pic_ref'))   # (large pictures are for libvpx to judge)
        self.format = self.any_format()
        self.shape = r.choice(('small',) * 9 + ('tiny',) * 3 + ('wide', 'wide', 'high', 'high', 'wider'))
        self.tokens = r.choice(('few', 'few', 'few', 'drawn', 'drawn', 'none', 'half'))
        self.motion = r.choice(('near', 'near', 'drawn', 'far'))
        self.updates = r.choice((0.01, 0.02, 0.1, 0.4))
        self.parts = r.choice((None, None, 0.2, 0.8))   # how often a partition is none
        self.node = 0
        self.plain = r.random() < 0.3                   # no segments, no resilience: the vectors of the frame before are used
        self.second = r.random() < 0.5                  # references on both sides, so that blocks may have two
        if large:   # (few blocks for so many samples)
            self.shape = r.choice(('across', 'down', 'columns'))
            self.tokens, self.parts = r.choice(('few', 'none')), r.choice((0.8, 0.95))

    def any_format(self):
        r = self.r
        profile = r.choice((0, 0, 0, 1, 2, 3))
        return profile, r.getrandbits(1), r.choice(((0, 0), (0, 1), (1, 0)))

    def size(self):
        r = self.r
        if self.shape == 'across':
            return r.choice((65536, r.randint(40000, 65535))), r.randint(1, 70)
        if self.shape == 'down':
            return r.randint(1, 70), r.choice((65536, r.randint(20000, 65535)))
        if self.shape == 'columns':
            return r.randint(8192, 24000), r.randint(1, 100)
        if self.shape == 'tiny':
            return r.randint(1, 20), r.randint(1, 20)
        if self.shape == 'wide':
            return r.randint(200, 1100), r.randint(1, 24)
        if self.shape == 'wider':   # (more than 64 superblocks: two columns of tiles at least)
            return r.randint(1500, 6000), r.randint(1, 10)
        if self.shape == 'high':
            return r.randint(1, 40), r.randint(60, 300)
        return r.randint(1, 140), r.randint(1, 140)

    # the uncompressed header

    def plan(self, first):
        """what kind of frame comes next, as the values its header is to have by their names"""
        r, s = self.r, self.s
        there = [i for i in range(8) if s.slots[i]]
        fit = [i for i in there if s.slots[i].format == (s.ssx, s.ssy, s.depth)]
        kind = r.choice(('inter',) * 12 + ('key', 'intra', 'intra', 'shown'))
        if first:
            kind = r.choice(('key',) * 9 + ('intra',))
        if kind == 'inter' and not fit or kind == 'shown' and not there:
            kind = 'key'
        if kind == 'key' and not first and r.random() < 0.5:
            self.format = self.any_format()
        profile, twelve, sub = self.format
        v = {'marker': [2], 'profile': [profile & 1, profile >> 1], 'reserved': [0, 0], 'existing': [int(kind == 'shown')], 'frame_type': [int(kind != 'key')],
             'sync0': [0x49], 'sync1': [0x83], 'sync2': [0x42], 'twelve': [twelve], 'ssx': [sub[0]], 'ssy': [sub[1]], 'intra_only': [int(kind == 'intra')],
             'header_size': [1]}
        v['color_space'] = [r.randint(0, 6) if profile & 1 == 0 or sub != (0, 0) else r.randint(0, 7)]
        v['show'] = [int(kind != 'intra' and r.random() < 0.8)]
        v['resilient'] = [int(not self.plain and r.random() < 0.12)]
        if kind == 'shown':
            v['shown'] = [r.choice(there)]
        if first and kind == 'intra':   # (it has to leave a context to begin with)
            v['resilient'], v['reset'] = [0], [3]
        w, h = self.size() if first or self.r.random() < 0.3 else (s.w, s.h)
        if not first and r.random() < 0.3:   # (one side alone)
            w, h = r.choice(((w, s.h), (s.w, h)))
        if kind == 'inter':
            index = [r.choice(fit) for _ in range(3)]
            v['index'], refs = index, [s.slots[i] for i in index]
            v['bias'] = [r.getrandbits(1) for _ in range(3)] if self.second else [0] * 3
            for size in [(w, h)] + [self.size() for _ in range(20)] + [(x.w, x.h) for x in refs]:
                fits = [2 * size[0] >= x.w and 2 * size[1] >= x.h and size[0] <= 16 * x.w and size[1] <= 16 * x.h for x in refs]
                if all(fits) or any(fits) and self.shape == 'tiny' and r.random() < 0.3:   # (few blocks: none may refer to the others)
                    break
            w, h = size
            v['refresh'] = [r.choice((0, 1, 1, 2, 4, 3, 1 << r.randrange(8), r.getrandbits(8)))]
        v['width'], v['height'] = [w - 1], [h - 1]
        if self.shape == 'columns':
            v['tile_cols'] = [1] * r.choice((5, 6))
        if self.plain:
            v['segments'] = [0]
        elif r.random() < 0.6:
            v['segments'] = [1]
        if r.random() < 0.93:
            v['q'] = [r.randint(1, 255)]
        else:
            v['q'], v['q_delta?'] = [0], [0] * r.choice((0, 3))
        if r.random() < 0.3:
            v['level'] = [0]
        self.values = v
        return kind

    def header(self, name, n):
        if self.values.get(name):
            return self.values[name].pop(0)
        r, s = self.r, self.s
        if name == 'feature?':   # (one segment in four has any; a reference, or none; none that small blocks may not have)
            self.feature_at = getattr(self, 'feature_at', -1) + 1
            return int(r.random() < 0.25)
        if name == 'feature_sign' and s.absolute:
            return 0
        if name in ('tree_prob', 'pred_prob'):
            return r.choice((0, 1, 255, r.getrandbits(8), r.getrandbits(8), r.getrandbits(8)))
        if name == 'found':   # (a size of a reference that the others can be scaled to)
            refs = [s.slots[i] for i in s.index]
            x = refs[getattr(self, 'found_at', 0)]
            self.found_at = (getattr(self, 'found_at', 0) + 1) % 3
            fits = all(2 * x.w >= y.w and 2 * x.h >= y.h and x.w <= 16 * y.w and x.h <= 16 * y.h for y in refs)
            v = int(fits and r.random() < 0.4)
            if v:
                self.found_at = 0
            return v
        return None

    # the bools

    def bools(self, name, p):
        r, s = self.r, self.s
        if name == 'marker':
            return 0
        if name[:10] == 'more_coefs' or name == 'token0':   # (what fits: no more, or 0, or 1)
            if s.room < s.factor:
                return 0
        if name == 'token' and s.room < 80 * s.factor or name == 'extra' and s.room < s.with_bit * s.factor:
            return 0
        if name[-1] == '?' and name != 'coefs?':
            return int(r.random() < self.updates)
        if name in ('tx_mode', 'tx_select') and self.values.get('q') is None:
            return int(r.random() < 0.8)
        if name[:9] == 'partition' and s.side > 8 and s.ssx != s.ssy:   # (halves whose chroma has no size, 7.4.3: another way)
            self.node = 0 if name == 'partition0' else self.node + 1
            if name == ('partition_vert' if s.ssx else 'partition_horz') or name == 'partition' and self.node == (2 if s.ssx else 1):
                return 1
        if name == 'partition0' and self.parts is not None:
            return int(r.random() >= self.parts)
        if name == 'is_inter' and s.m.size < B8 and s.feature(s.m, SKIP) is not None:   # (7.4.11)
            return 0
        if name == 'more_coefs0' and self.tokens in ('few', 'none'):
            return int(r.random() < (0.35 if self.tokens == 'few' else 0.02))
        if name in ('token', 'token0', 'extra') and self.tokens == 'half':
            return r.getrandbits(1)
        if name == 'more_coefs' and self.tokens == 'half':
            return int(r.random() < 0.7)
        if name in ('mv_class', 'mv_class0'):
            if self.motion == 'near':
                return int(r.random() < 0.3)
            if self.motion == 'far':
                return int(r.random() < 0.7)
        return None

    def frame(self, first):
        """a frame's bytes, and its lines"""
        r, s = self.r, self.s
        format = self.format
        for left in range(80, 0, -1):
            before = {k: vp8.copy.deepcopy(v) for k, v in vars(s).items() if k not in ('t', 'b', 'said', 'pictures', 'picture')}
            s.limit = r.choice((0.1, 0.5, 1, 1, 2, 4)) if left > 60 else 1   # (all in one place is 1: more may fit, or not)
            if not s.pictures:   # (and nobody looks)
                s.limit = min(s.limit, 1)
            self.format = format
            self.plan(first)
            self.found_at = 0
            head, made = HeadWriter(self.header, r), []

            def bools(who, last):
                made.append(vp8.Writer(self.bools, r, who))
                return made[-1]
            try:
                s.frame(head, bools)
                break
            except Refused:   # (a vector too long, say: another one)
                if left == 1:
                    raise
                vars(s).update(before)
        if s.existing:
            return head.bytes(), s.told()
        for b in made:
            b.data = ended(b.bytes())
        if r.random() < 0.1:   # padding, 9.2.3
            made[-1].data += bytes(r.randint(1, 9))
        out = head.bytes(len(made[0].data)) + made[0].data
        for b in made[1:-1]:
            out += len(b.data).to_bytes(4, 'big') + b.data
        return out + made[-1].data, s.told()


def drawn(seed, tables, large=False):
    """(an IVF file, by frame the lines of vpx_ref.py's trace, what was seen in it); large: of up to 65,536 samples a side"""
    d = Drawn(seed, tables, large)
    chunk, chunks_, lines = [], [], []
    n = d.r.randint(2, 4 if large else 8)
    for i in range(n):
        f, said = d.frame(i == 0)
        said[0] = '%s %d %s' % (said[0][0], i, said[0][2:])
        lines.append(said)
        chunk.append(f)
        shown = said[0][0] == 'X' or said[0].split()[3] == '1'
        if (shown or d.r.random() < 0.3 or i == n - 1 or len(chunk) == 8) and (i == n - 1 or d.r.random() < 0.9):
            chunks_.append(packed(chunk, d.r))
            chunk = []
    if chunk:
        chunks_.append(packed(chunk, d.r))
    size = tuple(min(int(x), 65535) for x in lines[0][0].split()[5:7])   # (an IVF file has 16 bits for it)
    return vp8.ivf(chunks_, *size).replace(b'VP80', b'VP90', 1), lines, {tuple(int(v) if isinstance(v, bool) else v for v in x) for x in d.s.saw}


def text_sum(frames):
    """x over the lines of the frames, an end of line behind each"""
    x = 7
    for b in ('\n'.join(y for f in frames for y in f) + '\n').encode():
        x = (x * 1000003 ^ b) & MASK
    return x


def packed(frames, r):
    """a chunk of these frames, a superframe where there is more than one (Annex B)"""
    if len(frames) == 1 and r.random() < 0.9:
        return frames[0]
    size = max((max(map(len, frames)).bit_length() + 7) // 8, r.randint(1, 4))
    mark = bytes((0xc0 | size - 1 << 3 | len(frames) - 1,))
    return b''.join(frames) + mark + b''.join(len(f).to_bytes(size, 'little') for f in frames) + mark


# ---------------------------------------------------------------- the suite tests/vp9.tcyr: tests/vp9/drawn.cyr

def contexts():
    """each context of a block's references, by what is above and on the left: none, an intra block, one of one reference, one of two"""
    s, sides = Stream(Tables()), [None, [0, 0], [1, 0], [2, 0], [3, 0]] + [[a, b] for a in (1, 2, 3) for b in (1, 2, 3) if a != b]
    out = ['# tests/vp9/leaves.cyr — made by scripts/refs/vp9_ref.py leaves. Not to be edited.',
           '# vl_contexts( which: 0 is_inter, 1 single_ref_p1, 2 single_ref_p2, 3 comp_mode, 4 comp_ref; CompFixedRef; its',
           '# sign_bias; a digit for each of 11 blocks above [ and 11 on the left ]: none, an intra one, one that refers to 1, 2',
           '# or 3, and to 1 and 2, 1 and 3, 2 and 1, 2 and 3, 3 and 1, 3 and 2; in two parts )', 'fn vl_all(): i64 {']

    def side(ref):
        if ref is None:
            return None
        b = Block(0, 0, B8)
        b.ref = ref
        return b

    def digits(which, fixed, bias, ctx):
        d = ''
        for a in sides:
            for v in sides:
                s.up, s.left = side(a), side(v)
                s.beside()
                d += str(int(ctx()))
        return ['    vl_contexts(%d, %d, %d, "%s",' % (which, fixed, bias, d[:66]), '      "%s");' % d[66:]]
    for i, ctx in enumerate((s.ctx_is_inter, lambda: s.ctx_single(LAST), s.ctx_golden)):
        out += digits(i, 0, 0, ctx)
    for fixed in (LAST, GOLDEN, ALTREF):
        for bias in (0, 1):
            s.bias = [0] * 4
            s.bias[fixed] = 1
            s.compound()   # (the one that lies on the other side is fixed)
            assert s.fixed == fixed
            if not bias:
                s.bias = [0, 1, 1, 1]
                s.bias[fixed] = 0
            if not bias:
                out += digits(3, fixed, 0, s.ctx_comp_mode)
            out += digits(4, fixed, bias, s.ctx_comp_ref)
    return '\n'.join(out + ['    return 0;', '}'])


BYTES = 1000   # of a stream of the suite, at most
FROM = 2000    # seeds it is chosen among
# and these, for what few have: that a candidate lies just right of the tile, and is none, changes a vector in it; that what of a
# block's lower transforms lies below the frame has no coefficients changes the context of a later one; that chroma has no edge of
# transforms where the frame ends in the middle of its eight samples; and that its widest filter gives way there
TOO = (1225, 506, 562, 18)


def candidate(seed):
    b, _, saw = drawn(seed, candidate.tables)
    return seed, len(b), saw


def spare(f, tables):
    """how many bytes at the end of a stream's first frame no bool needs (Reader.past)"""
    s = Stream(tables)
    one_frame(s, f, 0)
    b = s.said[-1]
    return len(b.data) - (8 * (b.at - 2) + b.count + 15) // 8


def written(seed):
    b, frames, _ = drawn(seed, candidate.tables)
    h, first = b.hex(), superframe(next(vp8.ivf_frames(b)))[0]
    return ['    vd_part("%s");' % h[i:i + 104] for i in range(0, len(h), 104)] + [
        '    vd_stream(%d, %d, %d, %d);' % (seed, len(frames), vp8.s64(text_sum(frames)), spare(first, candidate.tables))]


def suite():
    """as few of the streams of FROM seeds as have between them all that any has"""
    candidate.tables = Tables()
    with multiprocessing.get_context('fork').Pool(max(1, (os.cpu_count() or 2) * 3 // 4)) as pool:
        got = [c for c in pool.imap(candidate, range(FROM), 20) if c[1] <= BYTES]
        want = {x for c in got for x in c[2]}
        things, chosen = len(want), list(TOO)
        for c in [c for c in got if c[0] in TOO]:
            got.remove(c)
            want -= c[2]
        while want:
            best = max(got, key=lambda c: (len(want & c[2]) / (c[1] + 60), -c[0]))   # (60: what a stream costs besides)
            chosen.append(best[0])
            got.remove(best)
            want -= best[2]
        made = pool.map(written, sorted(chosen), 1)
    out = ['# tests/vp9/drawn.cyr — made by scripts/refs/vp9_ref.py suite, which says what the streams are. Not to be edited.',
           '# vd_part( hex ) an IVF file, in parts; vd_stream( its seed, how many frames it has, x over what the port reads of them,',
           '# in the lines of tests/vp9/says.cyr, how many bytes at the end of the first frame no bool needs ).',
           '# %d things are in them.' % things, 'fn vd_streams(): i64 {']
    for lines in made:
        out += lines
    return '\n'.join(out + ['    return %d;   # how many' % len(chosen), '}'])


# ---------------------------------------------------------------- the tables of src/vp9_tab.cyr

def placed(p):
    """a context as src/vp9_prob.cyr keeps it (VP9P_*): in the order of context_sum, but four bytes for each three of coef, contexts that
    are not read with them, and coef first"""
    out = []
    for k in flat([[[x + [0] for x in c] for c in j] for t in p['coef'] for i in t for j in i]):
        out.append(k)
    for name, *_ in CONTEXT:
        if name == 'mv_sign':
            break
        if name != 'coef':
            out += flat(p[name])
    for i in range(2):
        for name in ('mv_sign', 'mv_class', 'mv_class0_bit', 'mv_bits', 'mv_class0_fr', 'mv_fr', 'mv_class0_hp', 'mv_hp'):
            out += flat(p[name][i:i + 1])
    return out


def leaves(t):
    """a tree in bytes: the next node, or 128 and a value"""
    return [x if x > 0 else 128 - x for x in t]


TREES = (('intra_mode', INTRA_MODE), ('partition', PARTITION), ('segment', SEGMENT), ('inter_mode', INTER_MODE), ('interp_filter', INTERP_FILTER), ('mv_joint', MV_JOINT),
         ('mv_class', MV_CLASS), ('mv_fr', MV_FR), ('tx32', TX32), ('tx16', TX16), ('binary', BINARY))


def tables():
    t, out = Tables(), []
    order = [t.scans[size, kind] for size in range(3) for kind in ('default', 'col', 'row')] + [t.scans[3, 'default']]
    fill = vp8.fill
    out += fill('vp9_fill_scan', 'the scans (10.1), 16 bits a place: of 4x4 the default, the col and the row one, so 8x8 and 16x16; and of 32x32', vp8.le16([x for v in order for x in v]))
    out += fill('vp9_fill_pareto', 'pareto_table (10.3)', list(flat(t.pareto)))
    out += fill('vp9_fill_kf', 'kf_partition_probs, kf_y_mode_probs by the mode above and on the left, kf_uv_mode_probs (10.4)', list(flat([t.kf_partition, t.kf_y_mode, t.kf_uv_mode])))
    out += fill('vp9_fill_default', 'the probabilities a stream begins with (10.5), laid out as Vp9Probs has them', placed(t.default))
    out += fill('vp9_fill_q', 'dc_qlookup of 8, 10 and 12 bits, then ac_qlookup (8.6.1), 16 bits each', vp8.le16([x for v in (t.dc_q, t.ac_q) for d in (8, 10, 12) for x in v[d]]))
    out += fill('vp9_fill_inv_map', 'inv_map_table (6.3.5)', t.inv_map)
    out += fill('vp9_fill_mv_ref', 'mv_ref_blocks (6.5.1): by the size of the block eight places, down and across, 8 bits each with their sign', [x & 255 for x in flat(t.mv_ref)])
    out += fill('vp9_fill_filters', 'subpel_filters (8.5.2.4): by interp_filter and the sixteenth of a sample eight taps, 8 bits each, where -128 is 128', [x & 255 for x in flat(t.filters)])
    b = [x for _, v in TREES for x in leaves(v)]
    out += fill('vp9_fill_trees', 'the trees (9.3.1), one behind the other as Vp9Tables has them: a byte is the next node, or 128 and the value', b)
    return '\n'.join(out)


# ---------------------------------------------------------------- files

def webm_frames(b):
    """the payload of every block of a WebM file with one track (Matroska's elements: an id, a size, what is in it)"""
    MASTERS = {0x18538067, 0x1F43B675, 0xA0}   # Segment, Cluster, BlockGroup

    def number(at, keep):
        n = 9 - b[at].bit_length()
        v = int.from_bytes(b[at:at + n], 'big')
        return (v if keep else v & (1 << 7 * n) - 1), at + n, v & (1 << 7 * n) - 1 == (1 << 7 * n) - 1

    def walk(at, end):
        while at < end:
            what, at, _ = number(at, True)
            size, at, unknown = number(at, False)
            stop = end if unknown else min(at + size, end)
            if what in MASTERS:
                yield from walk(at, stop)
            elif what in (0xA3, 0xA1):   # SimpleBlock, Block: the track's number, two bytes of time, flags
                _, p, _ = number(at, False)
                if b[p + 2] & 6:
                    raise SystemExit('vp9_ref: a block with more than one frame in it')
                yield b[p + 3:stop]
            at = stop
    yield from walk(0, len(b))


def chunks(b):
    return vp8.ivf_frames(b) if b[:4] == b'DKIF' else webm_frames(b)


def superframe(b):
    """the frames of a chunk (Annex B)"""
    if b and b[-1] & 0xe0 == 0xc0:
        n, size = (b[-1] & 7) + 1, (b[-1] >> 3 & 3) + 1
        index = 2 + n * size
        if len(b) >= index and b[-index] == b[-1]:
            at, out = 0, []
            for i in range(n):
                k = len(b) - index + 1 + i * size
                v = int.from_bytes(b[k:k + size], 'little')
                out.append(b[at:at + v])
                at += v
                if v == 0 or at > len(b) - index:
                    return None   # (an index that lies)
            return out
    return [b] if b else []


def stray(b):
    """whether the chunk ends in what looks like the end of an index, and has none"""
    return bool(b) and b[-1] & 0xe0 == 0xc0 and superframe(b) == [b]


def one_frame(s, f, n):
    """the lines of the frame f, the nth, read by this port as the stream s"""
    bits, at = Bits(f), [None]

    def bools(who, last):
        if who == 0:
            at[0] = (bits.at + 7 >> 3) + s.header_size
            if at[0] > len(f):
                raise Refused('a compressed header that ends early')
            return vp8.Reader(f[at[0] - s.header_size:at[0]], 0)
        size = len(f) - at[0]
        if not last:
            size = int.from_bytes(f[at[0]:at[0] + 4], 'big')
            at[0] += 4
        at[0] += size
        if at[0] > len(f) or size == 0:
            raise Refused('a tile that ends early')
        return vp8.Reader(f[at[0] - size:at[0]], who)
    s.frame(bits, bools)
    if s.existing and any(f[bits.at + 7 >> 3:]):   # 6.1
        raise Refused('something behind a frame that is shown again')
    lines = s.told()
    lines[0] = '%s %d %s' % (lines[0][0], n, lines[0][2:])
    return lines


def read(data, s=None):
    """the lines of every frame of a file"""
    s, n = s or Stream(Tables()), 0
    for chunk in chunks(data):
        for f in superframe(chunk):
            yield one_frame(s, f, n)
            n += 1


def begins(f):
    """whether a frame by its first bits is one a decode can begin with"""
    b = Bits(bytes(f[:2]) + b'\0' * 2)
    b.f(2)
    if b.f(2) == 3:
        b.f(1)
    if b.f(1):
        return False
    key, show, _ = not b.f(1), b.f(1), b.f(1)
    return key or not show and bool(b.f(1))


def outcomes(data, tables, pictures=None, most=MOST):
    """of each frame of an IVF file of damaged ones what a decoder is to do that conceals nothing: its lines; or ('passed', None) for
    one that needs a frame before it where none was read (an intra-only one too, by a context that no frame saved; and one behind such a one
    that reading began with, for a key frame leaves nothing to ask for), or ('refused', why), and then the ones up to the next that needs
    none are passed"""
    s, on, n = Stream(tables, pictures), False, 0
    for chunk in chunks(data):
        frames = superframe(chunk)
        if frames is None:
            yield 'refused', 'index'
            s, on, n = Stream(tables, pictures), False, n + 1
            continue
        for f in frames:
            s.most = most
            if not on and not begins(f):
                yield 'passed', None
            else:
                try:
                    yield 'read', one_frame(s, f, n)
                    on = True
                except Refused as x:
                    yield ('passed', None) if str(x) in ABSENT else ('refused', str(x))
                    if str(x) != 'no frame to show':   # (without which nothing else is missing)
                        s, on = Stream(tables, pictures), False
            n += 1


def damaged(data, others, r):
    """a file with one to three of its frames damaged, or gone, or another file's in its place"""
    fs = [bytearray(c) for c in vp8.ivf_frames(data)]
    for _ in range(r.randint(1, 3)):
        f, how = r.choice(fs), r.choice(('bit', 'bit', 'bit', 'start', 'start', 'cut', 'end', 'gone', 'again', 'other', 'byte'))
        if how in ('bit', 'start', 'end'):
            i = r.randrange(8 * min(len(f), 14 if how == 'start' else 3 if how == 'end' else len(f)))
            f[-1 - (i >> 3) if how == 'end' else i >> 3] ^= 1 << (i & 7)
        elif how == 'byte':
            f[r.randrange(len(f))] = r.choice((0, 1, 127, 128, 255))
        elif how == 'cut':
            del f[r.randrange(1, len(f) + 1):]
        elif how == 'gone' and len(fs) > 1:
            fs.remove(f)
        elif how == 'again':
            fs.insert(fs.index(f), bytearray(f))
        elif how == 'other':
            fs[fs.index(f)] = bytearray(r.choice(list(vp8.ivf_frames(r.choice(others)))))
    return vp8.ivf(fs, 16, 16).replace(b'VP80', b'VP90', 1)


if __name__ == '__main__':
    if sys.argv[1:] == ['text']:
        import fitz
        with fitz.open(PDF) as d:
            text = '\n'.join(page.get_text() for page in d)
        with open(SPEC, 'w', encoding='utf-8') as f:
            f.write(text)
        spec()
    elif len(sys.argv) == 4 and sys.argv[1] == 'drawn':
        with open(sys.argv[3], 'wb') as f:
            f.write(drawn(int(sys.argv[2]), Tables())[0])
    elif sys.argv[1:] == ['leaves']:
        print(contexts())
    elif sys.argv[1:] == ['suite']:
        print(suite())
    elif sys.argv[1:] == ['tables']:
        print(tables())
    elif len(sys.argv) == 3 and sys.argv[1] == 'read':
        with open(sys.argv[2], 'rb') as f:
            for lines in read(f.read()):
                print('\n'.join(lines))
    else:
        raise SystemExit(__doc__)
