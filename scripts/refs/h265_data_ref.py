#!/usr/bin/env -S python3 -P
"""Slice segment data of H.265, spec-literal (ITU-T H.265 (V11) (01/2026): 7.3.8, 7.4.9, 9.3, with 6.4.1, 6.5,
8.4.2, 8.4.3 and 8.6.1 for what the parse needs or leaves), for drishti's known answers (0.10.1). The tables are read out
of the standard's text (build/h265-spec, scripts/refs/h265_hm.py says how that is made); the syntax is written from its
clauses, each under its number; nothing comes from HM, from another decoder or from drishti's sources.

One walk over the syntax serves both ways: over a Reader it decodes (9.3.4.3), over a Writer it draws every bin at random
and encodes it (9.3.5). So the streams this writes hold what the conformance streams do not, small enough for a suite.
What it makes of a segment is two lists of words, those of HM's slice data trace (h265_hm.py says which): every bin with
the range before and after it; and every transform block's levels, coding unit's modes and QpY, and CTU's SAO.

  h265_data_ref.py tables            src/h265_cabac.cyr's tables, as its fill has them
  h265_data_ref.py contexts          a sum over the context variables' initial states, for tests/h265_cabac.tcyr
  h265_data_ref.py faulty            streams with one thing each that the standard forbids, for tests/h265_cu.tcyr
  h265_data_ref.py check [REGEX]     the port over every I slice of the conformance streams: its words are HM's
  h265_data_ref.py random FIRST N    N random streams of FIRST's seed and on: HM reads each as it was written
  h265_data_ref.py write SEED OUT    the random stream of a seed
  h265_data_ref.py suite N           of N small random streams as few as have all that any of them has, for
                                     tests/h265/streams.cyr: each with a sum over its bins' words and one over its values'
"""
import array
import importlib.util
import multiprocessing
import os
import random
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SPEC = os.path.join(ROOT, 'build', 'h265-spec', 'h265-202601.txt')
B, P, I = 0, 1, 2   # Table 7-7


def load(name, *path):
    if name in sys.modules:
        return sys.modules[name]
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = importlib.util.module_from_spec(sp)
    sys.modules[name] = m
    sp.loader.exec_module(m)
    return m


# ---------------------------------------------------------------------------
# The tables of 9.3, out of the text
# ---------------------------------------------------------------------------
def spec_lines():
    with open(SPEC, encoding='utf-8') as f:
        lines = [x.strip() for x in f]
    out, page = [], None
    for x in lines:   # without the pages' furniture: the marks, the running title, the printed number (PAGE - 18)
        m = re.match(r'<<<PAGE (\d+)>>>', x)
        if m:
            page = str(int(m.group(1)) - 18)
        elif x.startswith('Rec. ITU-T H.265') or not x:
            continue
        elif x == page:
            page = None
        else:
            out.append(x)
    return out


def body(lines, title, end):
    """the words between a table's title and the next one's, past the table of contents"""
    at = [i for i, x in enumerate(lines) if re.match(title, x) and '....' not in x]
    out = []
    for x in lines[at[-1] + 1:]:
        if re.match(end, x):
            return out
        out += x.split()
    raise SystemExit('no end of ' + title)


def init_values(lines):
    """{table: [initValue of ctxIdx 0, 1, ...]} of Tables 9-5 to 9-37"""
    out = {}
    for t in range(5, 38):
        words = body(lines, r'Table 9-%d – Values of initValue' % t, r'Table 9-%d – ' % (t + 1))
        rows, now = [], []
        for w in words:
            if w == 'initValue' or re.fullmatch(r'\d+', w):
                now.append(w)
            elif rows or 'initValue' in now:
                raise SystemExit('Table 9-%d: %s' % (t, w))
            else:
                now = []   # (a word of the header, "ctxIdx of ...")
        idx, val = [], []
        while now:   # ctxIdx..., initValue, as many values
            k = now.index('initValue')
            idx += [int(w) for w in now[:k]]
            val += [int(w) for w in now[k + 1:2 * k + 1]]
            now = now[2 * k + 1:]
        if idx != list(range(len(idx))) or len(val) != len(idx) or not val or max(val) > 255:
            raise SystemExit('Table 9-%d: ctxIdx %s' % (t, idx))
        out[t] = val
    return out


# Table 9-4: an element's table and its ctxIdx for initType 0, 1 and 2, those of the I slices' elements and, for the
# engine's tables, the others'. (ctxIdx 12 to 14 of Table 9-22 and 126 to 131 of Table 9-29 are the range extensions'.)
TABLE_9_4 = {
    'sao_merge_flag': (5, ((0, 0), (1, 1), (2, 2))), 'sao_type_idx': (6, ((0, 0), (1, 1), (2, 2))),
    'split_cu_flag': (7, ((0, 2), (3, 5), (6, 8))), 'cu_transquant_bypass_flag': (8, ((0, 0), (1, 1), (2, 2))),
    'cu_skip_flag': (9, (None, (0, 2), (3, 5))), 'pred_mode_flag': (10, (None, (0, 0), (1, 1))),
    'part_mode': (11, ((0, 0), (1, 4), (5, 8))), 'prev_intra_luma_pred_flag': (12, ((0, 0), (1, 1), (2, 2))),
    'intra_chroma_pred_mode': (13, ((0, 0), (1, 1), (2, 2))), 'rqt_root_cbf': (14, (None, (0, 0), (1, 1))),
    'merge_flag': (15, (None, (0, 0), (1, 1))), 'merge_idx': (16, (None, (0, 0), (1, 1))),
    'inter_pred_idc': (17, (None, (0, 4), (5, 9))), 'ref_idx': (18, (None, (0, 1), (2, 3))),
    'mvp_flag': (19, (None, (0, 0), (1, 1))), 'split_transform_flag': (20, ((0, 2), (3, 5), (6, 8))),
    'cbf_luma': (21, ((0, 1), (2, 3), (4, 5))), 'cbf_chroma': (22, ((0, 3), (4, 7), (8, 11))),
    'abs_mvd_greater0_flag': (23, (None, (0, 0), (2, 2))), 'abs_mvd_greater1_flag': (23, (None, (1, 1), (3, 3))),
    'cu_qp_delta_abs': (24, ((0, 1), (2, 3), (4, 5))), 'transform_skip_flag_luma': (25, ((0, 0), (1, 1), (2, 2))),
    'transform_skip_flag_chroma': (25, ((3, 3), (4, 4), (5, 5))),
    'last_sig_coeff_x_prefix': (26, ((0, 17), (18, 35), (36, 53))), 'last_sig_coeff_y_prefix': (27, ((0, 17), (18, 35), (36, 53))),
    'coded_sub_block_flag': (28, ((0, 3), (4, 7), (8, 11))), 'sig_coeff_flag': (29, ((0, 41), (42, 83), (84, 125))),
    'coeff_abs_level_greater1_flag': (30, ((0, 23), (24, 47), (48, 71))),
    'coeff_abs_level_greater2_flag': (31, ((0, 5), (6, 11), (12, 17))),
}


def check_9_4(init):
    """every ctxIdx of every table is one element's for one initType, but the range extensions'"""
    seen = {}
    for name, (t, ranges) in TABLE_9_4.items():
        n = {r[1] - r[0] for r in ranges if r}
        assert len(n) == 1 or name == 'part_mode', name   # (one bin in an I slice)
        for r in ranges:
            for i in range(r[0], r[1] + 1) if r else ():
                assert (t, i) not in seen, (name, t, i)
                seen[t, i] = name
    left = [(t, i) for t in init for i in range(len(init[t])) if (t, i) not in seen and t < 32]
    assert left == [(22, 12), (22, 13), (22, 14)] + [(29, i) for i in range(126, 132)], left


def range_lps(lines):
    v = [int(w) for w in body(lines, r'Table 9-52 – ', r'Table 9-53 – ') if re.fullmatch(r'\d+', w)]
    assert v[:8] == [0, 1, 2, 3, 0, 1, 2, 3], v[:8]
    rows = {v[i]: v[i + 1:i + 5] for i in range(8, 8 + 320, 5)}
    assert sorted(rows) == list(range(64)) and len(v) == 328
    return [rows[s] for s in range(64)]


def transitions(lines):
    rows, now = {'pStateIdx': [], 'transIdxLps': [], 'transIdxMps': []}, None
    for w in body(lines, r'Table 9-53 – ', r'9\.3\.4\.3\.3'):
        if w in rows:
            now = w
        elif re.fullmatch(r'\d+', w) and now:
            rows[now].append(int(w))
    assert rows['pStateIdx'] == list(range(64)) and len(rows['transIdxLps']) == len(rows['transIdxMps']) == 64
    return rows['transIdxLps'], rows['transIdxMps']


def ctx_idx_map(lines):
    w = body(lines, r'Table 9-50 – ', r'9\.3\.4\.2\.6')
    v = [int(x) for x in w if re.fullmatch(r'\d+', x)]
    assert v[:15] == list(range(15)) and len(v) == 30, v
    return v[15:]


def chroma_modes(lines):
    """Table 8-2: modeIdx of intra_chroma_pred_mode 0..3, and the luma mode it gives way to 34 for"""
    w = body(lines, r'Table 8-2 – ', r'Table 8-3 – ')
    v = [x for x in w if re.fullmatch(r'\d+|X', x)]
    v = v[-25:]   # five rows: intra_chroma_pred_mode, then for IntraPredModeY 0, 26, 10, 1, X
    rows = [v[i:i + 5 + 0] for i in range(0, 25, 5)]
    return rows


class Tables:
    def __init__(self):
        lines = spec_lines()
        self.init = init_values(lines)
        check_9_4(self.init)
        self.lps = range_lps(lines)
        self.trans_lps, self.trans_mps = transitions(lines)
        self.map = ctx_idx_map(lines)


# ---------------------------------------------------------------------------
# 6.5: the scans, as (x, y) in the order of the scan
# ---------------------------------------------------------------------------
def diag_scan(blk):   # (6-11)
    out, x, y = [], 0, 0
    while len(out) < blk * blk:
        while y >= 0:
            if x < blk and y < blk:
                out.append((x, y))
            y -= 1
            x += 1
        y, x = x, 0
    return out


def scan_order(log2, idx):
    blk = 1 << log2
    if idx == 0:
        return diag_scan(blk)
    if idx == 1:   # (6-12)
        return [(x, y) for y in range(blk) for x in range(blk)]
    return [(x, y) for x in range(blk) for y in range(blk)]   # (6-13)


SCAN = {(l, i): scan_order(l, i) for l in range(4) for i in range(3)}

# the element classes of HM's trace ("# N NAME" at its head)
CLASS = {'cu_skip_flag': 6, 'merge_flag': 7, 'merge_idx': 8, 'mvp_flag': 9, 'pred_mode_flag': 12, 'inter_pred_idc': 14,
         'ref_idx': 15, 'abs_mvd_greater0_flag': 16, 'abs_mvd_greater1_flag': 16, 'rqt_root_cbf': 19,
         'cu_transquant_bypass_flag': 5, 'split_cu_flag': 10, 'part_mode': 11, 'prev_intra_luma_pred_flag': 13, 'mpm_idx': 13,
         'rem_intra_luma_pred_mode': 13, 'intra_chroma_pred_mode': 13, 'split_transform_flag': 18, 'cu_qp_delta_abs': 20,
         'cu_qp_delta_sign_flag': 20, 'cbf_chroma': 22, 'cbf_luma': 22, 'transform_skip_flag_luma': 24,
         'transform_skip_flag_chroma': 24, 'last_sig_coeff_x_prefix': 25, 'last_sig_coeff_y_prefix': 25,
         'last_sig_coeff_suffix': 25, 'coded_sub_block_flag': 26, 'sig_coeff_flag': 27, 'coeff_abs_level_greater1_flag': 28,
         'coeff_abs_level_greater2_flag': 29, 'coeff_sign_flag': 30, 'coeff_abs_level_remaining': 31, 'sao_merge_flag': 32,
         'sao_type_idx': 32, 'sao_offset_abs': 32, 'sao_offset_sign': 32, 'sao_band_position': 32, 'sao_eo_class': 32,
         'terminate': 33}


class Bad(Exception):
    """the data say what the standard forbids"""


class Unjudged(Exception):
    """HM did not say (an Exception: a worker of a Pool that exits leaves its case waited for for ever)"""


# ---------------------------------------------------------------------------
# 9.3.4.3 and 9.3.5: the arithmetic decoder and encoder, over the same context variables
# ---------------------------------------------------------------------------
class Reader:
    fault = None

    def __init__(self, tables, data):
        self.t, self.data, self.pos, self.end = tables, data, 0, 8 * len(data)
        self.words, self.values = [], []

    def read_bits(self, n):
        v = 0
        for _ in range(n):
            if self.pos >= self.end:
                raise Bad('past the end')
            v = (v << 1) | ((self.data[self.pos >> 3] >> (7 - (self.pos & 7))) & 1)
            self.pos += 1
        return v

    def start(self, what=''):   # 9.3.2.6
        self.range, self.offset = 510, self.read_bits(9)
        if self.offset >= 510:
            raise Bad('ivlOffset %d' % self.offset)
        self.words.append(2 << 28)

    def decision(self, name, c, want=None):   # 9.3.4.3.2
        s, mps = c
        before = self.range
        lps = self.t.lps[s][(before >> 6) & 3]
        self.range -= lps
        if self.offset >= self.range:
            v = 1 - mps
            self.offset -= self.range
            self.range = lps
        else:
            v = mps
        after = self.range
        move(self.t, c, v)
        while self.range < 256:
            self.range <<= 1
            self.offset = (self.offset << 1) | self.read_bits(1)
        self.words.append((1 << 28) | (CLASS[name] << 19) | (before << 10) | (after << 1) | v)
        return v

    def bypass(self, name, want=None):   # 9.3.4.3.4
        self.offset = (self.offset << 1) | self.read_bits(1)
        v = 0
        if self.offset >= self.range:
            v, self.offset = 1, self.offset - self.range
        self.words.append((3 << 28) | v)
        return v

    def terminate(self, want=None, what=''):   # 9.3.4.3.5
        before = self.range
        self.range -= 2
        v = int(self.offset >= self.range)
        self.words.append((1 << 28) | (CLASS['terminate'] << 19) | (before << 10) | ((2 if v else self.range) << 1) | v)
        while not v and self.range < 256:
            self.range <<= 1
            self.offset = (self.offset << 1) | self.read_bits(1)
        if v and not (self.data[(self.pos - 1) >> 3] >> (7 - ((self.pos - 1) & 7))) & 1:
            raise Bad('the last bit is no 1')
        return v

    def finish(self):   # rbsp_slice_segment_trailing_bits( ) behind its stop bit, which was the engine's last
        self.align()
        if any(self.data[self.pos >> 3:]):
            raise Bad('data behind the end')

    def align(self, v=0):   # to the next byte, over bits of 0
        if self.pos & 7 and self.read_bits(8 - (self.pos & 7)):
            raise Bad('alignment')

    def sample(self, n):
        v = self.read_bits(n)
        self.words.append((4 << 28) | v)
        return v

    def plan(self, bins):
        pass


def move(t, c, v):   # 9.3.4.3.2.2
    if v == c[1]:
        c[0] = t.trans_mps[c[0]]
    else:
        if c[0] == 0:
            c[1] = 1 - c[1]
        c[0] = t.trans_lps[c[0]]


class Writer:
    """draws a bin that nothing asks for by the odds of its element, `odds`: {name: probability of 1}"""

    def __init__(self, tables, rng, odds):
        self.t, self.rng, self.odds, self.bits, self.asked = tables, rng, odds, [], []
        self.words, self.values = [], []
        self.fault = None   # what it does against the standard (faulty)

    def start(self, what=''):   # 9.3.5.2
        if self.fault == 'offset' + what:
            self.bits += [1] * 16
            raise Bad('ivlOffset 511')
        self.low, self.range, self.first, self.outstanding = 0, 510, True, 0
        self.words.append(2 << 28)

    def plan(self, bins):   # the next bins, whatever the odds
        self.asked = list(bins)

    def draw(self, name, want):
        if self.asked:
            return self.asked.pop(0)
        return int(self.rng.random() < self.odds.get(name, 0.5)) if want is None else want

    def put(self, b):   # PutBit
        if self.first:
            self.first = False
        else:
            self.bits.append(b)
        self.bits += [1 - b] * self.outstanding
        self.outstanding = 0

    def renorm(self):   # 9.3.5.4
        while self.range < 256:
            if self.low < 256:
                self.put(0)
            elif self.low >= 512:
                self.low -= 512
                self.put(1)
            else:
                self.low -= 256
                self.outstanding += 1
            self.range <<= 1
            self.low <<= 1

    def decision(self, name, c, want=None):   # 9.3.5.3
        v = self.draw(name, want)
        s, mps = c
        before = self.range
        lps = self.t.lps[s][(before >> 6) & 3]
        self.range -= lps
        if v != mps:
            self.low += self.range
            self.range = lps
        self.words.append((1 << 28) | (CLASS[name] << 19) | (before << 10) | (self.range << 1) | v)
        move(self.t, c, v)
        self.renorm()
        return v

    def bypass(self, name, want=None):   # 9.3.5.5
        v = self.draw(name, want)
        self.low = (self.low << 1) + (self.range if v else 0)
        if self.low >= 1024:
            self.put(1)
            self.low -= 1024
        elif self.low < 512:
            self.put(0)
        else:
            self.low -= 512
            self.outstanding += 1
        self.words.append((3 << 28) | v)
        return v

    def terminate(self, want, what=''):   # 9.3.5.6
        before = self.range
        self.range -= 2
        if want:
            self.low += self.range
            self.range = 2
            after = 2
            self.renorm()
            self.put((self.low >> 9) & 1)
            self.bits += [(self.low >> 8) & 1, int(self.fault != what + ' stop bit')]
        else:
            after = self.range
            self.renorm()
        self.words.append((1 << 28) | (CLASS['terminate'] << 19) | (before << 10) | (after << 1) | want)
        return want

    def align(self, v=0):
        self.bits += [v] * (-len(self.bits) % 8)

    def sample(self, n):
        v = self.rng.getrandbits(n)
        if self.odds.get('pcm_flat'):   # near the middle
            v = (1 << (n - 1)) + (v % (2 * self.odds['pcm_flat'] + 1) - self.odds['pcm_flat'] if n > 5 else 0)
        self.bits += [(v >> (n - 1 - i)) & 1 for i in range(n)]
        self.words.append((4 << 28) | v)
        return v

    def finish(self):
        pass

    def data(self):
        self.align(int(self.fault == 'end alignment'))
        return bytes(int(''.join(map(str, self.bits[i:i + 8])), 2) for i in range(0, len(self.bits), 8))


# the bin strings of 9.3.3, for the Writer's plans
def tr(v, cmax):   # 9.3.3.2 with cRiceParam 0
    return [1] * v + ([0] if v < cmax else [])


def egk(v, k):   # 9.3.3.3
    out = []
    while v >= (1 << k):
        out.append(1)
        v -= 1 << k
        k += 1
    out.append(0)
    return out + [(v >> i) & 1 for i in range(k - 1, -1, -1)]


def mvd_bins(v):   # mvd_coding( ), 7.3.8.9
    a = [abs(x) for x in v]
    out = [int(x > 0) for x in a] + [int(x > 1) for x in a if x > 0]
    for x, y in zip(a, v):
        out += egk(x - 2, 1) if x > 1 else []
        out += [int(y < 0)] if x else []
    return out


def qp_delta_bins(v):   # 9.3.3.10
    return tr(min(v, 5), 5) + (egk(v - 5, 0) if v >= 5 else [])


def remaining_bins(v, rice):   # 9.3.3.11
    if v < (4 << rice):
        return tr(v >> rice, 4) + [(v >> i) & 1 for i in range(rice - 1, -1, -1)]
    return [1] * 4 + egk(v - (4 << rice), rice + 1)


# ---------------------------------------------------------------------------
# A picture, and its slice segments' data
# ---------------------------------------------------------------------------
INTRA, NONE = 1, None


class Picture:
    """sps, pps: whatever has get(name, absent) and all(name) of a parameter set's elements (h265_slice_ref.Unit)"""

    def __init__(self, tables, sps, pps):
        self.t, self.sps, self.pps = tables, sps, pps
        g, p = sps.get, pps.get
        self.min_cb = g('log2_min_luma_coding_block_size_minus3') + 3   # (7-10) and on
        self.ctb = self.min_cb + g('log2_diff_max_min_luma_coding_block_size')
        self.min_tb = g('log2_min_luma_transform_block_size_minus2') + 2
        self.max_tb = self.min_tb + g('log2_diff_max_min_luma_transform_block_size')
        self.w, self.h = g('pic_width_in_luma_samples'), g('pic_height_in_luma_samples')
        size = 1 << self.ctb
        self.wc, self.hc = (self.w + size - 1) >> self.ctb, (self.h + size - 1) >> self.ctb
        self.depth = (g('bit_depth_luma_minus8') + 8, g('bit_depth_chroma_minus8') + 8)
        self.qp_bd = 6 * (self.depth[0] - 8)
        self.pcm = g('pcm_enabled_flag')
        if self.pcm:
            self.pcm_min = g('log2_min_pcm_luma_coding_block_size_minus3') + 3
            self.pcm_max = self.pcm_min + g('log2_diff_max_min_pcm_luma_coding_block_size')
            self.pcm_depth = (g('pcm_sample_bit_depth_luma_minus1') + 1, g('pcm_sample_bit_depth_chroma_minus1') + 1)
        self.min_qg = self.ctb - p('diff_cu_qp_delta_depth')   # Log2MinCuQpDeltaSize
        self.sync = p('entropy_coding_sync_enabled_flag')
        self.tiles()
        n = self.wc * self.hc
        self.slice_addr = [None] * n   # SliceAddrRs of the slice of each CTB, by its address
        m4 = (self.wc << (self.ctb - 2)), (self.hc << (self.ctb - 2))
        self.w4 = m4[0]
        self.ct_depth = [0] * (m4[0] * m4[1])   # by blocks of 4x4
        self.mode_y = [1] * (m4[0] * m4[1])
        self.is_pcm = [0] * (m4[0] * m4[1])
        self.is_inter = [0] * (m4[0] * m4[1])   # CuPredMode MODE_INTER or MODE_SKIP
        self.is_skip = [0] * (m4[0] * m4[1])
        self.slices = {}   # of each P or B slice, by its SliceAddrRs, what the syntax of its data asks
        self.seen = set()   # what the data had, for the choice of a suite's streams
        self.sao_ctb = [None] * n   # {cIdx: (SaoTypeIdx, sao_band_position or SaoEoClass, SaoOffsetVal[ 1..4 ])} of a CTB read
        self.qp_y = [0] * (m4[0] * m4[1])

    def begin_slice(self, address, header):
        """the slice whose SliceAddrRs is `address` has this header: what its data and its picture want of it"""
        kind = header.get('slice_type')
        if kind != I:
            init = header.get('cabac_init_flag')
            self.slices[address] = dict(
                kind=kind, init=(2 if init else 1) if kind == P else (1 if init else 2),   # (9-7)
                merge=5 - header.get('five_minus_max_num_merge_cand'), zero=header.get('mvd_l1_zero_flag'),
                refs=[header.get('num_ref_idx_l%d_active_minus1' % x, self.pps.get('num_ref_idx_l%d_default_active_minus1' % x)) + 1
                      if x == 0 or kind == B else 0 for x in (0, 1)])

    def saw(self, *what):
        self.seen.add(what)

    def tiles(self):   # 6.5.1
        p = self.pps.get
        cols, rows = p('num_tile_columns_minus1') + 1, p('num_tile_rows_minus1') + 1
        if p('uniform_spacing_flag', 1):   # (6-3), (6-4)
            cw = [((i + 1) * self.wc) // cols - (i * self.wc) // cols for i in range(cols)]
            rh = [((j + 1) * self.hc) // rows - (j * self.hc) // rows for j in range(rows)]
        else:
            cw = [v + 1 for v in self.pps.all('column_width_minus1')]
            cw.append(self.wc - sum(cw))
            rh = [v + 1 for v in self.pps.all('row_height_minus1')]
            rh.append(self.hc - sum(rh))
        assert min(cw) > 0 and min(rh) > 0
        self.rs_to_ts, self.ts_to_rs, self.tile = [0] * (self.wc * self.hc), [], []
        y0 = 0
        for j, h in enumerate(rh):
            x0 = 0
            for i, w in enumerate(cw):
                for y in range(y0, y0 + h):
                    for x in range(x0, x0 + w):
                        self.rs_to_ts[y * self.wc + x] = len(self.ts_to_rs)
                        self.ts_to_rs.append(y * self.wc + x)
                        self.tile.append(j * cols + i)   # TileId[ ts ]
                x0 += w
            y0 += h

    def zs(self, x, y):   # MinTbAddrZs of the block over ( x, y ), (6-10)
        n = self.ctb - self.min_tb
        a = self.rs_to_ts[(y >> self.ctb) * self.wc + (x >> self.ctb)] << (2 * n)
        x, y = x >> self.min_tb, y >> self.min_tb
        for i in range(n):
            m = 1 << i
            a += (m * m if m & x else 0) + (2 * m * m if m & y else 0)
        return a

    def available(self, xc, yc, xn, yn):   # 6.4.1
        if xn < 0 or yn < 0 or xn >= self.w or yn >= self.h or self.zs(xn, yn) > self.zs(xc, yc):
            return False
        a = (yn >> self.ctb) * self.wc + (xn >> self.ctb)
        c = (yc >> self.ctb) * self.wc + (xc >> self.ctb)
        return self.slice_addr[a] == self.slice_addr[c] and self.tile[self.rs_to_ts[a]] == self.tile[self.rs_to_ts[c]]

    def contexts(self):   # 9.3.2.2
        out = {}
        for name, (t, ranges) in TABLE_9_4.items():
            r = ranges[self.init_type]
            if r is None:
                continue
            row = []
            for i in range(r[0], r[1] + 1):
                v = self.t.init[t][i]
                m, n = (v >> 4) * 5 - 45, ((v & 15) << 3) - 16   # (9-4), (9-5)
                pre = min(max(((m * min(max(self.slice_qp, 0), 51)) >> 4) + n, 1), 126)   # (9-6)
                row.append([pre - 64, 1] if pre > 63 else [63 - pre, 0])
            out[name] = row
        return out

    def copy(self, ctx):
        return {k: [list(c) for c in v] for k, v in ctx.items()}

    # -- 7.3.8.1 ------------------------------------------------------------
    def segment(self, coder, address, slice_addr, dependent, slice_qp, sao_y, sao_c, stop=None):
        """slice_segment_data( ) of a segment, of an I slice if begin_slice said nothing else of it. stop: the address in the
        tile scan behind its last CTU, for a Writer. Gives that address; the segment's words are coder.words and coder.values, the ends of its substreams self.ends."""
        c = self.c = coder
        self.slice = self.slices.get(slice_addr) or dict(kind=I, init=0)
        self.address, self.addr, self.slice_qp, self.sao_on, self.init_type = address, slice_addr, slice_qp, (sao_y, sao_c), self.slice['init']
        ts = self.rs_to_ts[address]
        first, self.ends, self.done, self.closed = True, [], 0, False   # done: the CTUs read, each with what ends it
        while True:
            rs = self.ts_to_rs[ts]
            self.slice_addr[rs] = slice_addr
            x, y = rs % self.wc, rs // self.wc
            tile_first = ts == 0 or self.tile[ts] != self.tile[ts - 1]
            row_first = x == 0 or self.tile[ts] != self.tile[self.rs_to_ts[rs - 1]]
            if first:
                mid, inside, crossed = not row_first, not tile_first, False
                self.mid = self.mid if dependent else mid
                self.inside = self.inside if dependent else inside
                self.had = (self.had[0] or mid, self.had[1] or inside) if dependent else (False, False)
                cols = self.pps.get('num_tile_columns_minus1') + 1
                self.saw('start tile', min(self.tile[ts] % cols, 3), min(self.tile[ts] // cols, 3))
            elif tile_first:   # 6.3.1
                if self.inside or inside:
                    raise Bad('a %s goes on into another tile' % ('slice' if self.inside else 'segment'))
                crossed = True
            if self.sync and row_first and self.mid:   # 7.4.3.3.1
                raise Bad('a slice goes on into another row of CTBs')
            if self.sync and row_first and mid:
                raise Bad('a segment goes on into another row of CTBs')
            if not first:   # what goes on behind a dependent segment that began inside a row, or a tile
                self.saw('goes on', bool(self.sync and row_first), tile_first, self.had)
            self.saw('over tiles', bool(dependent), tile_first, first, self.tile[self.rs_to_ts[slice_addr]] != self.tile[ts])
            if first or tile_first or (self.sync and row_first):   # 9.3.1, 9.3.2.1
                right = x + 1 < self.wc and self.tile[self.rs_to_ts[rs + 1]] == self.tile[ts]
                self.saw('start', first, bool(dependent), tile_first, bool(self.sync and row_first), right, slice_qp < 0, slice_qp > 30)
                if tile_first:
                    self.ctx = self.contexts()
                elif self.sync and row_first:
                    at = x << self.ctb, y << self.ctb
                    if self.available(at[0], at[1], at[0] + (1 << self.ctb), at[1] - (1 << self.ctb)):
                        self.saw('wpp', first, bool(dependent), x > 0, x > 0 and slice_addr % self.wc == x)
                        self.ctx = self.copy(self.wpp)
                    else:
                        self.ctx = self.contexts()
                elif dependent:
                    self.ctx = self.copy(self.ds)
                else:
                    self.ctx = self.contexts()
                c.start('' if first else ' of a subset')
            if tile_first or (self.sync and row_first) or (first and not dependent):   # 8.6.1, step 1
                self.prev_qp = slice_qp
            first = False
            self.rs, self.ts = rs, ts
            if sao_y or sao_c:
                self.sao(x, y)
            self.quadtree(x << self.ctb, y << self.ctb, self.ctb, 0)
            if self.sync and (rs % self.wc == 1 or (rs > 1 and self.tile[ts] != self.tile[self.rs_to_ts[rs - 2]])):
                self.wpp = self.copy(self.ctx)   # 9.3.1
            end = c.terminate(int(ts + 1 == stop) if stop else None, 'end')
            ts += 1
            if end:
                self.closed = True
                c.finish()
                if crossed and ts < len(self.ts_to_rs) and self.tile[ts] == self.tile[ts - 1]:   # 6.3.1
                    raise Bad('a segment ends inside a tile it did not begin in')
                self.done += 1
                self.saw('end', self.at_bit(c), bool(self.pps.get('dependent_slice_segments_enabled_flag')))
                break
            if ts >= len(self.ts_to_rs):
                raise Bad('no end of the segment')
            rs = self.ts_to_rs[ts]
            if self.tile[ts] != self.tile[ts - 1] or (self.sync and (
                    rs % self.wc == 0 or self.tile[ts] != self.tile[self.rs_to_ts[rs - 1]])):
                if not c.terminate(0 if c.fault == 'subset' else 1, 'subset'):
                    raise Bad('end_of_subset_one_bit')
                self.saw('subset', self.at_bit(c))
                c.align(int(c.fault == 'subset alignment'))   # byte_alignment( ): its bit of 1 was the engine's last (9.3.4.3.5)
                self.ends.append(len(c.bits) // 8 if isinstance(c, Writer) else c.pos // 8)
            self.done += 1
        if self.pps.get('dependent_slice_segments_enabled_flag'):
            self.ds = self.copy(self.ctx)
        return ts

    # -- the bins of an element ---------------------------------------------
    def bin(self, name, inc=0, want=None):
        v = self.c.decision(name, self.ctx[name][inc], want)
        self.seen.add((name, inc, v))
        return v

    @staticmethod
    def at_bit(c):
        return (len(c.bits) if isinstance(c, Writer) else c.pos) & 7

    def by(self, name, n=1):   # n bypass bins, the first the highest
        v = 0
        for _ in range(n):
            v = (v << 1) | self.c.bypass(name)
        return v

    # -- 7.3.8.3, 7.4.9.3 ---------------------------------------------------
    def sao(self, rx, ry):
        if rx > 0 and self.rs > self.addr and self.tile[self.ts] == self.tile[self.rs_to_ts[self.rs - 1]]:
            if self.bin('sao_merge_flag'):
                self.saw('sao left', self.sao_on)
                self.sao_ctb[self.rs] = self.sao_ctb[self.rs - 1]
                return
        else:
            self.saw('no sao left', rx > 0, self.rs > self.addr)
        if ry > 0 and self.rs - self.wc >= self.addr and self.tile[self.ts] == self.tile[self.rs_to_ts[self.rs - self.wc]]:
            if self.bin('sao_merge_flag'):
                self.saw('sao up', self.sao_on)
                self.sao_ctb[self.rs] = self.sao_ctb[self.rs - self.wc]
                return
        else:
            self.saw('no sao up', ry > 0, self.rs - self.wc >= self.addr)
        kind = eo = 0
        out, mine = [], {}
        for c_idx in range(3):
            if not self.sao_on[c_idx > 0]:
                continue
            if c_idx < 2:
                kind = 0
                if self.bin('sao_type_idx'):   # TR, cMax 2: the first bin by context, the second bypassed
                    kind = 1 + self.by('sao_type_idx')
            if not kind:
                continue
            cmax = (1 << (min(self.depth[c_idx > 0], 10) - 5)) - 1
            offset = []
            for _ in range(4):
                v = 0
                while v < cmax and self.by('sao_offset_abs'):
                    v += 1
                offset.append(v)
            if kind == 1:
                offset = [-v if v and self.by('sao_offset_sign') else v for v in offset]
                aux = self.by('sao_band_position', 5)
            else:
                offset = offset[:2] + [-v for v in offset[2:]]
                if c_idx < 2:
                    eo = self.by('sao_eo_class', 2)
                aux = eo
            self.saw('sao', c_idx, kind, cmax, cmax in offset, -cmax in offset, self.sao_on)
            self.saw('sao aux', kind, aux)
            self.saw('sao depth', c_idx, self.depth[0] > self.depth[1], self.depth[0] < self.depth[1], cmax in map(abs, offset))
            out += [(5 << 28) | (c_idx << 24) | (kind << 16) | aux, sum((v + 64) << (8 * i) for i, v in enumerate(offset))]
            mine[c_idx] = kind, aux, offset
        self.sao_ctb[self.rs] = mine
        self.c.values += out

    # -- 7.3.8.4 ------------------------------------------------------------
    def quadtree(self, x0, y0, log2, depth):
        size = 1 << log2
        if x0 + size <= self.w and y0 + size <= self.h and log2 > self.min_cb:
            inc = 0   # 9.3.4.2.2
            for xn, yn in ((x0 - 1, y0), (x0, y0 - 1)):
                inc += self.available(x0, y0, xn, yn) and self.ct_depth[(yn >> 2) * self.w4 + (xn >> 2)] > depth
            split = self.bin('split_cu_flag', inc)
            edge = x0 & ((1 << self.ctb) - 1) == 0, y0 & ((1 << self.ctb) - 1) == 0
            self.saw('split', log2, inc, edge, self.available(x0, y0, x0 - 1, y0), self.available(x0, y0, x0, y0 - 1))
        else:
            self.saw('no split flag', log2 > self.min_cb, x0 + size > self.w, y0 + size > self.h)
            split = int(log2 > self.min_cb)
        if self.pps.get('cu_qp_delta_enabled_flag') and log2 >= self.min_qg:
            self.qp_coded, self.qp_delta = False, 0
        if log2 >= self.min_qg:   # a quantization group begins: 8.6.1
            self.qg = x0, y0
            self.last_qp = self.prev_qp
        if split:
            x1, y1 = x0 + size // 2, y0 + size // 2
            self.quadtree(x0, y0, log2 - 1, depth + 1)
            if x1 < self.w:
                self.quadtree(x1, y0, log2 - 1, depth + 1)
            if y1 < self.h:
                self.quadtree(x0, y1, log2 - 1, depth + 1)
            if x1 < self.w and y1 < self.h:
                self.quadtree(x1, y1, log2 - 1, depth + 1)
        else:
            self.unit(x0, y0, log2, depth)

    def fill(self, a, x0, y0, size, v):
        for y in range(y0 >> 2, (y0 + size) >> 2):
            at = y * self.w4 + (x0 >> 2)
            a[at:at + (size >> 2)] = [v] * (size >> 2)

    # -- 7.3.8.5 ------------------------------------------------------------
    def unit(self, x0, y0, log2, depth):
        c, size = self.c, 1 << log2
        self.bypass = self.bin('cu_transquant_bypass_flag') if self.pps.get('transquant_bypass_enabled_flag') else 0
        skip, self.intra = 0, 1
        if self.slice['kind'] != I:
            inc = sum(bool(self.available(x0, y0, xn, yn) and self.is_skip[(yn >> 2) * self.w4 + (xn >> 2)])
                      for xn, yn in ((x0 - 1, y0), (x0, y0 - 1)))   # 9.3.4.2.2
            skip = self.bin('cu_skip_flag', inc)
            self.saw('skip', skip, inc, self.available(x0, y0, x0 - 1, y0), self.available(x0, y0, x0, y0 - 1))
            self.intra = 0 if skip else self.bin('pred_mode_flag')
        self.fill(self.is_skip, x0, y0, size, skip)
        self.fill(self.is_inter, x0, y0, size, 1 - self.intra)
        self.fill(self.ct_depth, x0, y0, size, depth)
        if not self.intra:
            return self.inter_unit(x0, y0, log2, depth, skip)
        part = 0   # PART_2Nx2N; PART_NxN is 3 (Table 7-10)
        if log2 == self.min_cb and not self.bin('part_mode'):   # Table 9-45: "1", "0"
            part = 3
        pcm = 0
        if not part and self.pcm and self.pcm_min <= log2 <= self.pcm_max:
            pcm = c.terminate(int(c.rng.random() < c.odds.get('pcm_flag', 0.2)) if isinstance(c, Writer) else None, 'pcm')
        self.fill(self.is_pcm, x0, y0, size, pcm)
        if pcm:
            self.saw('pcm', log2, self.at_bit(c))
            self.saw('pcm depth', self.pcm_depth)
            c.align(int(c.fault == 'pcm alignment'))
            luma = [c.sample(self.pcm_depth[0]) for _ in range(size * size)]
            chroma = [c.sample(self.pcm_depth[1]) for _ in range(size * size // 2)]
            c.start(' behind pcm')   # 9.3.1
            self.fill(self.mode_y, x0, y0, size, 1)
            sums = [sum((i + 1) * v for i, v in enumerate(q)) & 0xFFFFFFFF for q in (luma, chroma)]
            self.samples = luma, chroma
        else:
            half = size // 2 if part else size
            at = [(x0 + i, y0 + j) for j in range(0, size, half) for i in range(0, size, half)]
            prev = [self.bin('prev_intra_luma_pred_flag') for _ in at]
            modes = []
            for (x, y), flag in zip(at, prev):
                if flag:   # mpm_idx, TR of cMax 2
                    k = 0
                    while k < 2 and self.by('mpm_idx'):
                        k += 1
                else:
                    k = self.by('rem_intra_luma_pred_mode', 5)
                modes.append(self.luma_mode(x, y, flag, k))
                self.fill(self.mode_y, x, y, half, modes[-1])
            if len(modes) == 1:
                modes *= 4
            m = 4   # Table 9-46
            if self.bin('intra_chroma_pred_mode'):
                m = self.by('intra_chroma_pred_mode', 2)
            chroma = modes[0]   # Table 8-2
            if m < 4:
                chroma = (0, 26, 10, 1)[m]
                if chroma == modes[0]:
                    chroma = 34
            self.saw('chroma', m, chroma == 34)
            sums = [sum(m << (8 * i) for i, m in enumerate(modes)), chroma]
            self.mode_c = chroma
        self.unit_qp(x0, y0, size)
        if not pcm:
            self.max_depth = self.sps.get('max_transform_hierarchy_depth_intra') + (part == 3)
            self.split_first = part == 3
            self.cu = x0, y0, size
            self.transform_tree(x0, y0, x0, y0, log2, 0, 0, 1, 1)
        qp = self.qp_y[(y0 >> 2) * self.w4 + (x0 >> 2)]
        self.prev_qp = qp
        c.values += [(7 << 28) | (log2 << 24) | (1 << 23) | (part << 20) | (self.bypass << 19) | (pcm << 18) | (qp & 255),
                    x0 | (y0 << 16)] + sums

    # -- the rest of 7.3.8.5 for CuPredMode MODE_INTER and MODE_SKIP, and 7.3.8.6 ------------
    def inter_unit(self, x0, y0, log2, depth, skip):
        c, size, part = self.c, 1 << log2, 0
        if not skip:   # Table 9-45
            if not self.bin('part_mode', 0):
                part = 1 if self.bin('part_mode', 1) else 2
                if log2 == self.min_cb:
                    if log2 > 3 and part == 2 and not self.bin('part_mode', 2):
                        part = 3
                elif self.sps.get('amp_enabled_flag') and not self.bin('part_mode', 3):
                    part = 2 * part + 2 + self.by('part_mode')
            self.saw('part', part, log2 == self.min_cb, log2)
        self.part, self.max_depth, self.split_first = part, self.sps.get('max_transform_hierarchy_depth_inter'), False
        self.fill(self.is_pcm, x0, y0, size, 0)
        self.fill(self.mode_y, x0, y0, size, 1)   # (8.4.2: candIntraPredModeX is INTRA_DC beside it)
        half, less = size // 2, size // 4
        at = {0: [(0, 0, size, size)], 1: [(0, 0, size, half), (0, half, size, half)], 2: [(0, 0, half, size), (half, 0, half, size)],
              3: [(x, y, half, half) for y in (0, half) for x in (0, half)],
              4: [(0, 0, size, less), (0, less, size, size - less)], 5: [(0, 0, size, size - less), (0, size - less, size, less)],
              6: [(0, 0, less, size), (less, 0, size - less, size)], 7: [(0, 0, size - less, size), (size - less, 0, less, size)]}[part]
        words = []
        for k, (x, y, w, h) in enumerate(at):
            words += self.prediction_unit(x0, y0, size, x0 + x, y0 + y, w, h, k, skip, depth)
        self.unit_qp(x0, y0, size)
        tree = not skip and (1 if part == 0 and self.merged else self.bin('rqt_root_cbf'))
        self.saw('root', part == 0 and self.merged, tree)
        if tree:
            self.cu = x0, y0, size
            self.transform_tree(x0, y0, x0, y0, log2, 0, 0, 1, 1)
        qp = self.qp_y[(y0 >> 2) * self.w4 + (x0 >> 2)]
        self.saw('inter qp', skip, bool(tree), self.pps.get('cu_qp_delta_enabled_flag') and self.qp_coded and self.qp_delta != 0)
        self.prev_qp = qp
        c.values += [(7 << 28) | (log2 << 24) | (part << 20) | (self.bypass << 19) | (skip << 17) | (qp & 255), x0 | (y0 << 16)] + words

    def prediction_unit(self, xc, yc, size, x, y, w, h, k, skip, depth):
        s = self.slice
        merge = 1 if skip else self.bin('merge_flag')
        idx, uses, mvd, refs, mvp = 0, 0, [(0, 0), (0, 0)], [-1, -1], [0, 0]
        if merge:
            if s['merge'] > 1 and self.bin('merge_idx'):   # TR
                idx = 1
                while idx < s['merge'] - 1 and self.by('merge_idx'):
                    idx += 1
        else:
            uses = 1   # predFlagL0 in bit 0, predFlagL1 in bit 1
            if s['kind'] == B:   # Table 9-47
                if w + h != 12 and self.bin('inter_pred_idc', depth):
                    uses = 3
                else:
                    uses = 1 + self.bin('inter_pred_idc', 4)
            for i in (0, 1):
                if not uses >> i & 1:
                    continue
                refs[i] = 0
                while refs[i] < s['refs'][i] - 1:   # TR
                    if not (self.bin('ref_idx', refs[i]) if refs[i] < 2 else self.by('ref_idx')):
                        break
                    refs[i] += 1
                if not (i == 1 and s['zero'] and uses == 3):
                    mvd[i] = self.mvd()
                mvp[i] = self.bin('mvp_flag')
        self.merged = merge
        self.saw('prediction', w, h, merge, idx, uses)
        self.saw('lists', s['kind'], *(min(n, 4) for n in s['refs']))
        for i, v in enumerate(refs):
            self.saw('ref index', i, min(v, 4), v == s['refs'][i] - 1, bool(s['zero'] and uses == 3))
        said = self.motion(xc, yc, size, x, y, w, h, k, merge, idx, uses, mvd, refs, mvp)   # 8.5.3.2: ( refIdxLX, mvLX ) for X 0 and 1
        uses = sum((r >= 0) << i for i, (r, _) in enumerate(said))
        word = lambda v: [v[0] & 0xFFFF, v[1] & 0xFFFF]
        out = [(9 << 28) | w | (h << 8) | (merge << 16) | (idx << 17) | (uses << 20), x | (y << 16)]
        for i, (r, mv) in enumerate(said):
            if r >= 0:
                out += ([] if merge else word(mvd[i])) + [r | (mvp[i] << 8)] + word(mv)
        return out

    def mvd(self):   # 7.3.8.9, 7.4.9.9
        if isinstance(self.c, Writer):
            self.c.plan(mvd_bins(self.draw_mvd()))
        more = [self.bin('abs_mvd_greater0_flag') for _ in range(2)]
        two = [self.bin('abs_mvd_greater1_flag') if g else 0 for g in more]
        out = []
        for g, t in zip(more, two):
            v = g
            if t:   # EG1
                k, v = 1, 2
                while self.by('abs_mvd_minus2'):
                    v += 1 << k
                    k += 1
                    if k > 31:
                        raise Bad('abs_mvd_minus2')
                v += self.by('abs_mvd_minus2', k)
            if g and self.by('mvd_sign_flag'):
                v = -v
            if not -32768 <= v <= 32767:
                raise Bad('MvdLX %d' % v)
            out.append(v)
        self.saw('mvd', *((v > 0) - (v < 0) for v in out))
        for i, v in enumerate(out):
            self.saw('mvd size', i, len(bin(abs(v))) - 2, v in (-32768, 32767))
        return tuple(out)

    def draw_mvd(self):
        r = self.c.rng
        far = r.choice((0, 1, 4, 16, 40, 40, 200))
        return tuple(r.choice((-32768, 32767, 20000)) if far == 200 and r.random() < 0.3 else r.randint(-far, far) for _ in range(2))

    def luma_mode(self, x, y, flag, k):   # 8.4.2
        cand = []
        for xn, yn in ((x - 1, y), (x, y - 1)):
            at = (yn >> 2) * self.w4 + (xn >> 2)
            if not self.available(x, y, xn, yn) or self.is_pcm[at]:
                cand.append(1)
            elif yn < y and yn < (y >> self.ctb) << self.ctb:
                cand.append(1)
            else:
                cand.append(self.mode_y[at])
        a, b = cand
        for (xn, yn), v in zip(((x - 1, y), (x, y - 1)), cand):
            if xn >= 0 and yn >= 0:
                at = (yn >> 2) * self.w4 + (xn >> 2)
                self.saw('cand', yn < y, self.available(x, y, xn, yn), self.is_pcm[at], v == self.mode_y[at], (x if xn < x else y) >> self.ctb << self.ctb == (x if xn < x else y))
        self.saw('mpm both', a if a == b and (a < 4 or a > 32) else None)
        self.saw('mpm', a == b, a < 2, b < 2, a == 0 or b == 0, a == 1 or b == 1, flag, k if flag else sum(k + i >= m for i, m in enumerate(sorted((a, b)))))
        if a == b:
            if a < 2:
                mpm = [0, 1, 26]
            else:
                mpm = [a, 2 + ((a + 29) % 32), 2 + ((a - 2 + 1) % 32)]
        else:
            mpm = [a, b, 0 if 0 not in (a, b) else 1 if 1 not in (a, b) else 26]
        if flag:
            return mpm[k]
        for m in sorted(mpm):
            k += k >= m
        return k

    def unit_qp(self, x0, y0, size):   # 8.6.1
        xq, yq = self.qg
        ctb = x0 >> self.ctb, y0 >> self.ctb
        pred = 0
        for xn, yn in ((xq - 1, yq), (xq, yq - 1)):
            if self.available(x0, y0, xn, yn) and (xn >> self.ctb, yn >> self.ctb) == ctb:
                pred += self.qp_y[(yn >> 2) * self.w4 + (xn >> 2)]
            else:
                pred += self.last_qp
        pred = (pred + 1) >> 1
        delta = self.qp_delta if self.pps.get('cu_qp_delta_enabled_flag') else 0
        qp = (pred + delta + 52 + 2 * self.qp_bd) % (52 + self.qp_bd) - self.qp_bd   # (8-283)
        self.saw('qp', self.qp_bd, pred + delta > 51, pred + delta < -self.qp_bd, qp < 0)
        self.saw('qp group', (xq >> self.ctb << self.ctb) == xq, (yq >> self.ctb << self.ctb) == yq, (x0, y0) == (xq, yq), delta != 0, size > (1 << self.min_qg))
        self.fill(self.qp_y, x0, y0, size, qp)

    # -- 7.3.8.8 ------------------------------------------------------------
    def transform_tree(self, x0, y0, xb, yb, log2, depth, blk, cb, cr):
        """cb, cr: cbf_cb and cbf_cr at ( xBase, yBase ), one deeper in the tree than this one"""
        whole = not self.intra and self.max_depth == 0 and self.part != 0 and depth == 0   # interSplitFlag, 7.4.9.8
        if not self.intra:
            self.saw('inter tree', whole, log2, depth, self.max_depth)
        if self.min_tb < log2 <= self.max_tb and depth < self.max_depth and not (self.split_first and depth == 0) and not whole:
            split = self.bin('split_transform_flag', 5 - log2)
        else:
            split = int(log2 > self.max_tb or (self.split_first and depth == 0) or whole)
            self.saw('no split_transform_flag', log2, log2 > self.max_tb, log2 > self.min_tb, depth < self.max_depth, depth == 0)
        if log2 > 2:
            cb = self.bin('cbf_chroma', depth) if cb else 0
            cr = self.bin('cbf_chroma', depth) if cr else 0
            self.saw('cbf', depth, cb, cr)
        if split:
            half = 1 << (log2 - 1)
            for k, (x, y) in enumerate(((x0, y0), (x0 + half, y0), (x0, y0 + half), (x0 + half, y0 + half))):
                self.transform_tree(x, y, x0, y0, log2 - 1, depth + 1, k, cb, cr)
        else:
            luma = 1
            if self.intra or depth or cb or cr:
                luma = self.bin('cbf_luma', int(depth == 0))
            self.transform_unit(x0, y0, xb, yb, log2, luma, blk, cb, cr)

    # -- 7.3.8.10 -----------------------------------------------------------
    def transform_unit(self, x0, y0, xb, yb, log2, luma, blk, cb, cr):
        self.c.values += [(8 << 28) | (log2 << 16) | (self.mode_y[(y0 >> 2) * self.w4 + (x0 >> 2)] if self.intra else 0), x0 | (y0 << 16)]
        self.saw('unit', log2, luma, cb, cr, blk == 3, self.pps.get('cu_qp_delta_enabled_flag') and self.qp_coded)
        if not (luma or cb or cr):   # (of a luma block of 4x4 the chroma of all four: cbfDepthC, xC, yC)
            return
        self.delta_qp()
        if luma:
            self.residual(x0, y0, log2, 0)
        if log2 > 2:
            if cb:
                self.residual(x0, y0, log2 - 1, 1)
            if cr:
                self.residual(x0, y0, log2 - 1, 2)
        elif blk == 3:
            if cb:
                self.residual(xb, yb, 2, 1)
            if cr:
                self.residual(xb, yb, 2, 2)

    def delta_qp(self):   # 7.3.8.14, 7.4.9.14
        if not self.pps.get('cu_qp_delta_enabled_flag') or self.qp_coded:
            return
        self.qp_coded = True
        low, high = -(26 + self.qp_bd // 2), 25 + self.qp_bd // 2
        if isinstance(self.c, Writer):
            d = self.c.rng.choice((low, high, self.c.rng.randint(low, high), self.c.rng.randint(-7, 7), 0))
            d = {'delta low': low - 1, 'delta high': high + 1, 'delta far': 1000}.get((self.c.fault or '').split(',')[0], d)
            self.c.plan(qp_delta_bins(abs(d)) + ([int(d < 0)] if d else []))
        v = 0
        while v < 5 and self.bin('cu_qp_delta_abs', int(v > 0)):
            v += 1
        if v == 5:
            k = 0
            while self.by('cu_qp_delta_abs'):
                v += 1 << k
                k += 1
                if k > 31:
                    raise Bad('cu_qp_delta_abs')
            v += self.by('cu_qp_delta_abs', k)
        if v and self.by('cu_qp_delta_sign_flag'):
            v = -v
        if not low <= v <= high:
            raise Bad('CuQpDeltaVal %d' % v)
        self.saw('delta', self.qp_bd, v in (low, high), v < 0, min(abs(v), 5) == 5)
        self.qp_delta = v
        self.unit_qp(*self.cu)

    # -- 7.3.8.11 -----------------------------------------------------------
    def residual(self, x0, y0, log2, c_idx):
        c, chroma, skip = self.c, int(c_idx > 0), 0
        if self.pps.get('transform_skip_enabled_flag') and not self.bypass and log2 <= 2:
            skip = self.bin('transform_skip_flag_chroma' if chroma else 'transform_skip_flag_luma')
        # last_sig_coeff_x_prefix, _y_prefix: TR; 9.3.4.2.3
        offset, shift = (15, log2 - 2) if chroma else (3 * (log2 - 2) + ((log2 - 1) >> 2), (log2 + 1) >> 2)
        last = []
        for name in ('last_sig_coeff_x_prefix', 'last_sig_coeff_y_prefix'):
            v = 0
            while v < 2 * log2 - 1 and self.bin(name, (v >> shift) + offset):
                v += 1
            last.append(v)
        for i in (0, 1):   # (7-74) to (7-77)
            v = last[i]
            if v > 3:
                n = (v >> 1) - 1
                last[i] = (1 << n) * (2 + (v & 1)) + self.by('last_sig_coeff_suffix', n)
        scan = 0   # 7.4.9.11
        if self.intra and (log2 == 2 or (log2 == 3 and not chroma)):
            mode = self.mode_c if chroma else self.mode_y[(y0 >> 2) * self.w4 + (x0 >> 2)]
            scan = 2 if 6 <= mode <= 14 else 1 if 22 <= mode <= 30 else 0
        if scan == 2:
            last.reverse()   # (7-78)
        self.saw('block', log2, chroma, scan, self.bypass)
        self.saw('last', log2, chroma, last[0] == (1 << log2) - 1, last[1] == (1 << log2) - 1)
        inner, outer = SCAN[2, scan], SCAN[log2 - 2, scan]
        last = tuple(last)
        last_sub = outer.index((last[0] >> 2, last[1] >> 2))
        last_pos = inner.index((last[0] & 3, last[1] & 3))
        coded, level = {}, {}   # coded_sub_block_flag; TransCoeffLevel by ( yC, xC )
        side = (1 << (log2 - 2)) - 1
        greater1_ctx, begun = 1, False   # 9.3.4.2.6: what the last sub-block that had such a flag left
        for i in range(last_sub, -1, -1):
            xs, ys = outer[i]
            right, below = coded.get((xs + 1, ys), 0), coded.get((xs, ys + 1), 0)
            infer = 0
            flag = 1
            if 0 < i < last_sub:
                flag = self.bin('coded_sub_block_flag', 2 * chroma + min(right + below, 1))   # 9.3.4.2.4
                infer = 1
            coded[xs, ys] = flag
            sig = []   # the positions n of the levels that are not 0
            n = 15
            if i == last_sub:
                sig, n = [last_pos], last_pos - 1
            while n >= 0:
                if flag and (n > 0 or not infer):
                    if self.bin('sig_coeff_flag', self.sig_ctx(log2, chroma, scan, xs, ys, inner[n], right + 2 * below)):
                        sig.append(n)
                        infer = 0
                elif flag:   # (n 0, and nothing before it: 7.4.9.11)
                    sig.append(0)
                n -= 1
            if not sig:
                self.saw('empty', i == 0)
                continue
            self.saw('sub-block', log2, chroma, scan, min(len(sig), 9), i == last_sub, i == 0)
            ctx_set = 2 if i > 0 and not chroma else 0   # 9.3.4.2.6
            if begun and greater1_ctx == 0:
                ctx_set += 1
            begun, greater1_ctx = True, 1
            g1, last_g1 = {}, None
            for n in sig[:8]:
                g1[n] = self.bin('coeff_abs_level_greater1_flag', 4 * ctx_set + min(3, greater1_ctx) + 16 * chroma)
                if g1[n] and last_g1 is None:
                    last_g1 = n
                if greater1_ctx > 0:   # what the next of the flags, here or in another sub-block, finds
                    greater1_ctx = 0 if g1[n] else greater1_ctx + 1
            hidden = not self.bypass and sig[0] - sig[-1] > 3 and self.pps.get('sign_data_hiding_enabled_flag')
            self.saw('signs', bool(hidden), sig[0] - sig[-1] > 3, bool(self.bypass), len(sig) == 16)
            g2 = 0
            if last_g1 is not None:
                g2 = self.bin('coeff_abs_level_greater2_flag', ctx_set + 4 * chroma)   # 9.3.4.2.7
            sign = [self.by('coeff_sign_flag') for _ in sig[:-1]] + [0 if hidden else self.by('coeff_sign_flag')]
            total, rice, before = 0, 0, 0
            for k, n in enumerate(sig):
                base = 1 + g1.get(n, 0) + (g2 if n == last_g1 else 0)
                if base == ((3 if n == last_g1 else 2) if k < 8 else 1):
                    if before > 3 * (1 << rice):   # (9-24)
                        rice = min(rice + 1, 4)
                    base += self.remaining(rice, base)
                    before = base
                total += base
                v = -base if sign[k] else base
                if hidden and k == len(sig) - 1 and total % 2:
                    v = -v
                if not -32768 <= v <= 32767:
                    raise Bad('TransCoeffLevel %d' % v)
                self.saw('level', v == 32767, v == -32768, abs(v) > 255, hidden and k == len(sig) - 1 and total % 2)
                level[(ys << 2) + inner[n][1], (xs << 2) + inner[n][0]] = v
        self.block = skip, level   # (of the transform block read last)
        at = (x0 >> chroma) | ((y0 >> chroma) << 16)
        c.values += [(6 << 28) | (c_idx << 24) | (skip << 20) | (log2 << 16) | len(level), at]
        c.values += [(y << log2) + x | ((level[y, x] & 0xFFFF) << 16) for y, x in sorted(level)]

    def sig_ctx(self, log2, chroma, scan, xs, ys, p, prev):   # 9.3.4.2.5
        xp, yp = p
        if log2 == 2:
            s = self.t.map[(yp << 2) + xp]
        elif xs + ys + xp + yp == 0:
            s = 0
        else:
            if prev == 0:
                s = 2 if xp + yp == 0 else 1 if xp + yp < 3 else 0
            elif prev == 1:
                s = 2 if yp == 0 else 1 if yp == 1 else 0
            elif prev == 2:
                s = 2 if xp == 0 else 1 if xp == 1 else 0
            else:
                s = 2
            if chroma:
                s += 9 if log2 == 3 else 12
            else:
                s += 3 * (xs + ys > 0) + ((9 if scan == 0 else 15) if log2 == 3 else 21)
        return s + 27 * chroma

    def remaining(self, rice, base):   # 9.3.3.11
        if isinstance(self.c, Writer):
            r = self.c.rng
            most = 32768 - base   # (-32768 is a level, 32768 none, and the sign is not known yet: a stream with one is thrown away)
            v = r.choice((r.randint(0, 3), r.randint(0, 40), r.randint(0, 40), r.randint(0, 600), r.randint(0, 600), r.choice((most, most - 1, most - 1, r.randint(0, most))))) if r.random() < 0.95 else r.randint(0, 40)
            if self.c.odds.get('dense'):
                v = 0
            if self.c.odds.get('remaining'):
                v = r.randint(0, self.c.odds['remaining'])
            v = {'level high': most, 'level low': most + 1, 'level far': 1 << 23}.get(self.c.fault, v)
            self.c.plan(remaining_bins(v, rice))
        v = 0
        while v < 4 and self.by('coeff_abs_level_remaining'):
            v += 1
        if v < 4:
            self.saw('remaining', rice, v)
            return (v << rice) + self.by('coeff_abs_level_remaining', rice)
        k, v = rice + 1, 4 << rice
        while self.by('coeff_abs_level_remaining'):
            v += 1 << k
            k += 1
            if k > 31:
                raise Bad('coeff_abs_level_remaining')
        self.saw('remaining', rice, 4 + k)
        return v + self.by('coeff_abs_level_remaining', k)


# ---------------------------------------------------------------------------
# The conformance streams' I slices, against HM's own words
# ---------------------------------------------------------------------------
def split(raw):
    """a file of HM's slice data trace as [(PicOrderCntVal, slice_segment_address, slice_type, the segment's words)]"""
    marks, at = [], raw.find(MARK)
    while at >= 0:
        if at % 4 == 0:
            marks.append(at)
            at += 16   # (over the header: a PicOrderCntVal of -1 is all ones too)
        else:
            at += 4 - at % 4
        at = raw.find(MARK, at)
    out = []
    for a, b in zip(marks, marks[1:] + [len(raw)]):
        poc, address, kind = (int.from_bytes(raw[a + 4 * i:a + 4 * i + 4], 'little', signed=True) for i in (1, 2, 3))
        out.append((poc, address, kind, raw[a + 16:b]))
    return out


MARK = b'\xff' * 4


def hm_words(hm, stream):
    """HM's words for the stream in the file `stream`: [(PicOrderCntVal, slice_segment_address, slice_type, bins, values)]"""
    names = [stream + '.bins', stream + '.values']
    code = subprocess.run([hm, '-b', stream, '-d', '0'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL, env=dict(zip(('HM_DATA', 'HM_VALUES'), names))).returncode
    out = []
    for name in names:
        with open(name, 'rb') as f:
            out.append(split(f.read()))
        os.remove(name)
    if code:
        raise Unjudged('HM stopped with exit %d' % code)
    if [s[:3] for s in out[0]] != [s[:3] for s in out[1]]:
        raise Unjudged('HM names other segments in its two files')
    return [b + v[3:] for b, v in zip(*out)]


def packed(words):
    return array.array('I', words).tobytes()


def differ(mine, theirs):
    """where two lists of words part, the second packed, in words of a message; None where they do not"""
    if packed(mine) == theirs:
        return None
    n = next((i for i, w in enumerate(mine) if packed([w]) != theirs[4 * i:4 * i + 4]), len(mine))
    return 'word %d of %d (%d): %s, not %s' % (n, len(mine), len(theirs) // 4, [hex(w) for w in mine[n:n + 3]],
                                               [hex(w) for w in array.array('I', theirs[4 * n:4 * n + 12])])


def segments(gate, slices, refs, v, stream):
    """[(unit, PicOrderCntVal, header, SPS, PPS, slice_qp, SliceAddrRs, data, header)] of the I slices' segments that are decoded"""
    theirs, why = gate.hm_units(v, stream)
    if theirs is None:
        raise Unjudged(why)
    theirs = iter([u for u in gate.hm_kinds(theirs) if u[0] in ('SPS', 'PPS', 'slice')])
    port, out, poc, own = refs.Refs(slices), [], None, None
    for k, u in enumerate(gate.raw_units(stream)):
        t, tid = (u[0] >> 1) & 63, (u[1] & 7) - 1
        e = []
        if gate.kind(t) in ('SPS', 'PPS', 'slice'):
            read = next(theirs)[1]
            e = [(0, name, value) for name, _, value in read]
        x = slices.Unit(e)
        for line in port.unit(t, tid, x):
            if line.startswith('# pic '):
                poc = int(line.split()[2])
        if gate.kind(t) != 'slice' or port.drop:
            continue
        pps, (sps, _) = port.now
        if not x.get('dependent_slice_segment_flag'):
            own = x
        if own.get('slice_type') != I:
            continue
        rbsp = re.sub(b'\0\0\3', b'\0\0', u[2:])
        begin = (sum(n for _, n, _ in read) + 8) // 8
        out.append((k, poc, x, own, sps, pps, rbsp[begin:]))
    return out


def check_one(name):
    try:
        return checked(name)
    except Exception as e:
        return name, '%s: %s' % (type(e).__name__, e), 0, 0


def checked(name):
    gate, slices, refs, tables = work()
    v = next(v for v in gate.manifest() if v.name == name)
    stream, why = v.stream()
    if stream is None:
        return name, why, 0, 0
    path = os.path.join(gate.WORK, 'data-' + name)
    with open(path, 'wb') as f:
        f.write(stream)
    hm = [s for s in hm_words(gate.HM, path) if s[2] == I]
    os.remove(path)
    mine = segments(gate, slices, refs, v, stream)
    if len(hm) != len(mine) or not hm:
        return name, '%d segments, HM %d' % (len(mine), len(hm)), 0, 0
    pic, bins = None, 0
    for (k, poc, x, own, sps, pps, data), (hm_poc, hm_address, _, hm_bins, hm_values) in zip(mine, hm):
        address = x.get('slice_segment_address')
        if pic is None or x.get('first_slice_segment_in_pic_flag') or pic.poc != poc:
            pic = Picture(tables, sps, pps)
            pic.poc = poc
        r = Reader(tables, data)
        try:
            pic.segment(r, address, own.get('slice_segment_address'), x.get('dependent_slice_segment_flag'),
                        26 + pps.get('init_qp_minus26') + own.get('slice_qp_delta'), own.get('slice_sao_luma_flag'),
                        own.get('slice_sao_chroma_flag'))
            why = None if r.pos and not any(data[(r.pos + 7) // 8:]) else 'data behind the end'
        except Bad as e:
            why = 'bad: %s' % e
        if (poc, address) != (hm_poc, hm_address):
            why = 'HM has segment %d of POC %d' % (hm_address, hm_poc)
        for name2, w, theirs in (('bins', r.words, hm_bins), ('values', r.values, hm_values)):
            d = differ(w, theirs)
            if d and (not why or why.startswith('bad')):
                why = '%s, %s%s' % (name2, d, '; ' + why if why else '')
        if why:
            return name, 'unit %d, POC %d, segment %d: %s' % (k, poc, address, why), 0, 0
        bins += len(r.words) + len(r.values)
    return name, None, len(mine), bins


WORK = []


def work():
    if not WORK:
        slices = load('h265_slice_ref', 'scripts', 'refs', 'h265_slice_ref.py')
        WORK.extend((slices.gate, slices, load('h265_refs_ref', 'scripts', 'refs', 'h265_refs_ref.py'), Tables()))
        os.makedirs(slices.gate.WORK, exist_ok=True)
    return WORK


def check(pattern):
    gate = work()[0]
    todo = sorted((v for v in gate.manifest() if re.search(pattern, v.name)), key=lambda v: -v.size)
    bad = segs = words = 0
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) - 4)) as pool:
        for name, why, n, w in pool.imap_unordered(check_one, [v.name for v in todo]):
            if why:
                bad += 1
                print('%s: %s' % (name, why), flush=True)
            segs, words = segs + n, words + w
    print('%d streams, %d segments of I slices, %d words: %s' % (len(todo), segs, words, '%d BAD' % bad if bad else 'all as HM has them'))
    return not bad and bool(todo)



# ---------------------------------------------------------------------------
# Random streams of one I picture
# ---------------------------------------------------------------------------
class Set:
    """a parameter set or a header, drawn: its elements by name, and its bits"""

    def __init__(self):
        self.e, self.bits = [], []

    def get(self, name, absent=0):
        return next((v for n, v in self.e if n == name), absent)

    def all(self, name):
        return [v for n, v in self.e if n == name]

    def u(self, n, name, v):
        assert 0 <= v < (1 << n), (name, v)
        self.e.append((name, v))
        self.bits += [(v >> (n - 1 - i)) & 1 for i in range(n)]
        return v

    def ue(self, name, v):   # 9.2
        self.e.append((name, v))
        n = (v + 1).bit_length()
        self.bits += [0] * (n - 1) + [((v + 1) >> (n - 1 - i)) & 1 for i in range(n)]
        return v

    def se(self, name, v):
        self.ue(name, 2 * v - 1 if v > 0 else -2 * v)
        self.e[-1] = (name, v)
        return v

    def trailing(self):   # 7.3.2.11, 7.3.2.12
        self.bits.append(1)
        self.bits += [0] * (-len(self.bits) % 8)
        return bytes(int(''.join(map(str, self.bits[i:i + 8])), 2) for i in range(0, len(self.bits), 8))


def prevented(rbsp):   # 7.3.1.1
    out, zeros = bytearray(), 0
    for b in rbsp:
        if zeros >= 2 and b <= 3:
            out.append(3)
            zeros = 0
        out.append(b)
        zeros = zeros + 1 if b == 0 else 0
    return bytes(out)


def ptl(s):
    """profile_tier_level( 1, 0 ): the range extensions' profile, though none of their tools is used, at level 4: Main and
    Main 10 have no tile of less than 256x64 samples (A.3.2, A.3.3), level 5 no CTB of 16 (A.4.1), and HM insists"""
    s.u(2, 'general_profile_space', 0), s.u(1, 'general_tier_flag', 0), s.u(5, 'general_profile_idc', 4)
    s.u(32, 'general_profile_compatibility_flags', 1 << 27)
    s.u(4, 'source_flags', 9), s.u(32, 'reserved', 0), s.u(12, 'reserved', 0), s.u(8, 'general_level_idc', 120)


def draw_lists(x, s):
    """scaling_list_data( ) (7.3.4) into the set s"""
    for size in range(4):
        for matrix in range(0, 6, 3 if size == 3 else 1):
            if not s.u(1, 'scaling_list_pred_mode_flag', int(x.random() < 0.6)):
                s.ue('scaling_list_pred_matrix_id_delta', x.randint(0, matrix // (3 if size == 3 else 1)))
                continue
            now, flat = 8, x.random() < 0.3
            if size > 1:
                now = x.choice((1, 16, 255, x.randint(1, 255)))
                s.se('scaling_list_dc_coef_minus8', now - 8)
            for _ in range(16 if size == 0 else 64):
                want = 16 if flat else x.choice((x.randint(1, 255), x.randint(8, 40), min(255, now + 3)))
                s.se('scaling_list_delta_coef', (want - now + 128) % 256 - 128)
                now = want


def draw_deblocking(x, s, name):
    """whether an SPS's pictures, or a slice, is not deblocked, and the offsets if it is"""
    if not s.u(1, name + '_deblocking_filter_disabled_flag', int(x.random() < 0.25)):
        for what in ('beta', 'tc'):
            s.se('%s_%s_offset_div2' % (name, what), x.choice((0, 6, -6, x.randint(-6, 6))))


def draw_sets(r, small=False, wide=False, x=None, m=None):
    """a VPS, an SPS and a PPS of a small picture, with whatever the I slices of Main 10 may have. x: where the draws come from
    of what only the pictures depend on; m: of what P and B slices have; without it there is none of that"""
    vps, sps, pps = Set(), Set(), Set()
    vps.u(4, 'id', 0), vps.u(2, 'base_layer', 3), vps.u(6, 'layers', 0), vps.u(3, 'sub_layers', 0), vps.u(1, 'nesting', 1)
    vps.u(16, 'reserved', 0xFFFF)
    ptl(vps)
    held = 5 if m else 0   # pictures beside the current one
    vps.u(1, 'ordering', 1), vps.ue('dpb', held), vps.ue('reorder', held), vps.ue('latency', 0)
    vps.u(6, 'max_layer_id', 0), vps.ue('layer_sets', 0), vps.u(1, 'timing', 0), vps.u(1, 'extension', 0)
    both = r.random() < 0.12   # wavefronts within tiles that have a tile to their left: hardly ever drawn otherwise
    ctb = 4 if both else r.choice((4, 4, 5, 5, 6, 6, 6))
    min_cb = r.choice([k for k in range(3, ctb + 1) for _ in range(7 - k)])
    min_tb = r.randint(2, min(min_cb - 1, 5))
    max_tb = r.randint(min_tb, min(ctb, 5))
    # 7.4.3.2.1: MinCbLog2SizeY > MinTbLog2SizeY; a coding block splits into transform blocks no deeper than it can
    unit = 1 << min_cb
    most = {4: 48, 5: 72, 6: 136}[ctb] if small else {4: 80, 5: 128, 6: 200}[ctb]
    w, h = (unit * r.randint(1, max(1, most // unit)) for _ in range(2))
    if both:
        w, h = 16 * r.randint(3, 5), 16 * r.randint(2, 3)
    if wide:
        w, h = 272, 272
    depth = r.choice(((8, 8), (8, 8), (8, 8), (10, 10), (9, 9), (10, 9), (8, 10), (10, 8)))
    sps.u(4, 'vps', 0), sps.u(3, 'sub_layers', 0), sps.u(1, 'nesting', 1)
    ptl(sps)
    sps.ue('sps_seq_parameter_set_id', 0), sps.ue('chroma_format_idc', 1)
    sps.ue('pic_width_in_luma_samples', w), sps.ue('pic_height_in_luma_samples', h), sps.u(1, 'conformance_window_flag', 0)
    sps.ue('bit_depth_luma_minus8', depth[0] - 8), sps.ue('bit_depth_chroma_minus8', depth[1] - 8)
    sps.ue('log2_max_pic_order_cnt_lsb_minus4', 4 if m else 0), sps.u(1, 'ordering', 1)
    sps.ue('dpb', held), sps.ue('reorder', held), sps.ue('latency', 0)
    sps.ue('log2_min_luma_coding_block_size_minus3', min_cb - 3), sps.ue('log2_diff_max_min_luma_coding_block_size', ctb - min_cb)
    sps.ue('log2_min_luma_transform_block_size_minus2', min_tb - 2)
    sps.ue('log2_diff_max_min_luma_transform_block_size', max_tb - min_tb)
    sps.ue('max_transform_hierarchy_depth_inter', m.randint(0, ctb - min_tb) if m else 0), sps.ue('max_transform_hierarchy_depth_intra', r.randint(0, ctb - min_tb))
    if sps.u(1, 'scaling_list_enabled_flag', int(bool(x) and x.random() < 0.5)):
        if sps.u(1, 'sps_scaling_list_data_present_flag', int(x.random() < 0.6)):
            draw_lists(x, sps)
    sps.u(1, 'amp_enabled_flag', m.getrandbits(1) if m else 0)
    sps.u(1, 'sample_adaptive_offset_enabled_flag', int(r.random() < 0.6))
    if sps.u(1, 'pcm_enabled_flag', int(r.random() < 0.4)):
        sps.u(4, 'pcm_sample_bit_depth_luma_minus1', r.randint(0, depth[0] - 1))
        sps.u(4, 'pcm_sample_bit_depth_chroma_minus1', r.randint(0, depth[1] - 1))
        low = r.randint(min(min_cb, 5), min(ctb, 5))   # 7.4.3.2.1
        high = r.randint(low, min(ctb, 5))
        sps.ue('log2_min_pcm_luma_coding_block_size_minus3', low - 3), sps.ue('log2_diff_max_min_pcm_luma_coding_block_size', high - low)
        sps.u(1, 'pcm_loop_filter_disabled_flag', r.getrandbits(1))
    sps.ue('num_short_term_ref_pic_sets', 0)
    if sps.u(1, 'long_term_ref_pics_present_flag', int(bool(m) and m.random() < 0.4)):
        sps.ue('num_long_term_ref_pics_sps', 0)
    sps.u(1, 'sps_temporal_mvp_enabled_flag', int(bool(m) and m.random() < 0.8)), sps.u(1, 'strong_intra_smoothing_enabled_flag', r.getrandbits(1))
    sps.u(1, 'vui_parameters_present_flag', 0), sps.u(1, 'sps_extension_present_flag', 0)

    wc, hc = -(-w >> ctb), -(-h >> ctb)
    pps.ue('pps_pic_parameter_set_id', 0), pps.ue('pps_seq_parameter_set_id', 0)
    pps.u(1, 'dependent_slice_segments_enabled_flag', int(r.random() < 0.5)), pps.u(1, 'output_flag_present_flag', 0)
    pps.u(3, 'num_extra_slice_header_bits', 0), pps.u(1, 'sign_data_hiding_enabled_flag', int(r.random() < 0.6))
    pps.u(1, 'cabac_init_present_flag', m.getrandbits(1) if m else 0)
    for n in ('num_ref_idx_l0_default_active_minus1', 'num_ref_idx_l1_default_active_minus1'):
        pps.ue(n, m.randint(0, 3) if m else 0)
    bd = 6 * (depth[0] - 8)
    pps.se('init_qp_minus26', r.choice((0, r.randint(-(26 + bd), 25)))), pps.u(1, 'constrained_intra_pred_flag', r.getrandbits(1))
    pps.u(1, 'transform_skip_enabled_flag', r.getrandbits(1))
    if pps.u(1, 'cu_qp_delta_enabled_flag', int(r.random() < 0.6)):
        pps.ue('diff_cu_qp_delta_depth', r.randint(0, ctb - min_cb))
    pps.se('pps_cb_qp_offset', r.randint(-12, 12)), pps.se('pps_cr_qp_offset', r.randint(-12, 12))
    pps.u(1, 'pps_slice_chroma_qp_offsets_present_flag', int(bool(x) and x.random() < 0.5))
    for n in ('weighted_pred_flag', 'weighted_bipred_flag'):
        pps.u(1, n, int(bool(m) and m.random() < 0.35))
    pps.u(1, 'transquant_bypass_enabled_flag', int(r.random() < 0.4))
    tiles = int(both or (wc * hc > 1 and r.random() < 0.4))
    pps.u(1, 'tiles_enabled_flag', tiles), pps.u(1, 'entropy_coding_sync_enabled_flag', int(both or r.random() < 0.35))
    if tiles:
        cols, rows = (2, 1) if both else (r.randint(1, wc), r.randint(1, hc))
        if cols * rows == 1:   # 7.4.3.3.1
            cols, rows = (2, 1) if wc > 1 else (1, 2)
        pps.ue('num_tile_columns_minus1', cols - 1), pps.ue('num_tile_rows_minus1', rows - 1)
        if not pps.u(1, 'uniform_spacing_flag', r.getrandbits(1)):
            for n, size, name in ((cols, wc, 'column_width_minus1'), (rows, hc, 'row_height_minus1')):
                cut = sorted(r.sample(range(1, size), n - 1))
                for a, b in zip([0] + cut, cut):
                    pps.ue(name, b - a - 1)
        pps.u(1, 'loop_filter_across_tiles_enabled_flag', r.getrandbits(1))
    pps.u(1, 'pps_loop_filter_across_slices_enabled_flag', r.getrandbits(1))
    if pps.u(1, 'deblocking_filter_control_present_flag', int(bool(x) and x.random() < 0.7)):
        pps.u(1, 'deblocking_filter_override_enabled_flag', x.getrandbits(1))
        draw_deblocking(x, pps, 'pps')
    if pps.u(1, 'pps_scaling_list_data_present_flag', int(bool(x) and x.random() < 0.4)):
        draw_lists(x, pps)
    pps.u(1, 'lists_modification_present_flag', m.getrandbits(1) if m else 0)
    pps.ue('log2_parallel_merge_level_minus2', m.choice((0, 0, 0, m.randint(0, ctb - 2))) if m else 0)
    pps.u(1, 'slice_segment_header_extension_present_flag', 0), pps.u(1, 'pps_extension_present_flag', 0)
    return vps, sps, pps


def draw_segments(r, pic):
    """[(first address in the tile scan, dependent)] of a picture's segments, as 7.4.7.1 lets them be: whole tiles or
    within one; under wavefronts, from inside a row of CTBs to its end at most"""
    n = len(pic.ts_to_rs)
    dep_ok = pic.pps.get('dependent_slice_segments_enabled_flag')
    tile_starts = [ts for ts in range(n) if ts == 0 or pic.tile[ts] != pic.tile[ts - 1]]
    how = r.random()   # below 0.3: segments of whole tiles; below 0.6: slices of whole tiles, dependent segments within them
    whole, within = how < 0.3, 0.3 <= how < 0.6 and dep_ok
    odds = r.choice((0, 0.05, 0.2, 0.6))
    out = []
    row_from = slice_from = None   # a segment, or a slice, that began inside a row
    for ts in range(n):
        rs = pic.ts_to_rs[ts]
        row = rs % pic.wc == 0 or ts == 0 or pic.tile[ts] != pic.tile[pic.rs_to_ts[rs - 1]]
        start = ts in tile_starts
        cut, own = ts == 0 or r.random() < odds, not dep_ok or r.random() < 0.5 or ts == 0
        if whole and len(tile_starts) > 1:
            cut = ts == 0 or (start and r.random() < 0.5)
        elif within and len(tile_starts) > 1:
            cut, own = cut or start, ts == 0 or (start and r.random() < 0.4)
        elif start and len(tile_starts) > 1:
            cut, own = True, True
        if pic.sync and row:
            if slice_from:
                cut, own = True, True
            elif row_from:
                cut = True
            row_from = slice_from = False
        if cut:
            out.append((ts, not own))
            if pic.sync and not row:
                row_from = True
                slice_from = slice_from or own
    return out


def random_stream(seed, tables, small=False, full=None, make=None):
    """(the byte stream, [(address, its Writer, SliceQpY, SAO flags, SliceAddrRs, dependent, data)], Picture, SPS, PPS).
    make: the Picture's class, for one that decodes: the stream then has what only pictures depend on as well"""
    for go in range(100):   # (one with a level of 32768 in it is drawn again)
        try:
            return drawn_stream(random.Random(seed * 1000 + go), tables, small, full, make, random.Random('%d %d' % (seed, go)))
        except Bad:
            pass
    raise SystemExit('seed %d: no stream' % seed)


# streams that are as full as can be, or large: the sets they want, and their odds, 1 and more for always, below 0 for never
FULL = {
    # one CTU of 64x64, every sample with a level of 1, in transform blocks as large as they come
    'levels': (lambda p: p.ctb == 6 and p.w == p.h == 64 and p.max_tb == 5 and p.pps.get('sign_data_hiding_enabled_flag'),
               dict({n: 2 for n in ('cbf_luma', 'cbf_chroma', 'coded_sub_block_flag', 'sig_coeff_flag', 'last_sig_coeff_x_prefix',
                                    'last_sig_coeff_y_prefix', 'last_sig_coeff_suffix')},
                    dense=1, pcm_flag=-1, coeff_abs_level_greater1_flag=-1, split_cu_flag=-1, split_transform_flag=-1)),
    # one CTU of 64 coding units, each of four transform units
    'units': (lambda p: p.ctb == 6 and p.w == p.h == 64 and p.min_cb == 3,
              dict(split_cu_flag=2, part_mode=-1, pcm_flag=-1, cbf_luma=0.1, cbf_chroma=0.1)),
    # 289 CTUs in many slices: places past 255 samples, slices that begin past CTB 255, PCM samples past byte 1023
    'wide': (lambda p: p.ctb == 4 and p.min_cb == 3 and p.pcm and p.pcm_min == 3 and min(p.pcm_depth) > 5 and not p.sync
             and p.pps.get('dependent_slice_segments_enabled_flag'),
             dict(cbf_luma=0.03, cbf_chroma=0.03, split_cu_flag=0.2, pcm_flag=0.02)),
    # tiles and slices that the sample adaptive offset crosses or not, side by side (h265_pic_ref.py)
    'corners': (lambda p: p.wc > 2 and p.hc > 1 and p.sps.get('sample_adaptive_offset_enabled_flag') and p.pps.get('tiles_enabled_flag')
                and p.pps.get('loop_filter_across_tiles_enabled_flag') and p.pps.get('pps_loop_filter_across_slices_enabled_flag'), {}),
}


# what makes pictures that a filter finds something to do in: few levels, small ones, samples near the middle
CALM = dict(cbf_luma=0.25, cbf_chroma=0.25, coded_sub_block_flag=0.1, sig_coeff_flag=0.1, coeff_abs_level_greater1_flag=0.1,
            last_sig_coeff_x_prefix=0.3, last_sig_coeff_y_prefix=0.3, remaining=2, pcm_flat=3)


def drawn_stream(r, tables, small, full, make=None, x=None):
    make, x = make or Picture, x if make else None
    vps, sps, pps = draw_sets(r, small, full == 'wide', x)
    while full and not FULL[full][0](Picture(tables, sps, pps)):
        vps, sps, pps = draw_sets(r, small, full == 'wide', x)
    pic = make(tables, sps, pps)
    o = {'split_cu_flag': r.choice((0.3, 0.6, 0.9)), 'cbf_luma': r.choice((0.2, 0.6, 0.95)), 'cbf_chroma': r.choice((0.2, 0.6, 0.95)),
         'sig_coeff_flag': r.choice((0.1, 0.4, 0.9)), 'coded_sub_block_flag': r.choice((0.2, 0.7)), 'part_mode': r.choice((0.3, 0.7)),
         'split_transform_flag': r.choice((0.2, 0.6)), 'cu_transquant_bypass_flag': 0.3, 'sao_merge_flag': 0.3, 'sao_offset_abs': r.choice((0.5, 0.9, 0.97)),
         'coeff_abs_level_greater1_flag': r.choice((0.2, 0.6, 0.95)), 'coeff_abs_level_greater2_flag': r.choice((0.3, 0.8)),
         'last_sig_coeff_x_prefix': r.choice((0.4, 0.75, 0.95)), 'last_sig_coeff_y_prefix': r.choice((0.4, 0.75, 0.95)), 'pcm_flag': 0.3}
    o.update(FULL[full][1] if full else {})
    o.update(CALM if x and x.random() < 0.7 else {})
    units = [b'\x40\x01' + vps.trailing(), b'\x42\x01' + sps.trailing(), b'\x44\x01' + pps.trailing()]
    more, out = coded_picture(r, x, tables, pic, sps, pps, o)
    units += more
    return b''.join(b'\0\0\0\1' + u[:2] + prevented(u[2:]) for u in units), out, pic, sps, pps


def coded_picture(r, x, tables, pic, sps, pps, o, inter=None):
    """(the NAL units of a picture, what random_stream says of its segments). o: the odds of its bins. inter: what the headers of
    its slices have if it is no IDR picture (h265_inter_ref.py)"""
    units, begin = [], draw_segments(r, pic)
    out, bits, own = [], 0, None
    while (1 << bits) < pic.wc * pic.hc:
        bits += 1
    for (ts, dependent), nxt in zip(begin, begin[1:] + [(len(pic.ts_to_rs), 0)]):
        address = pic.ts_to_rs[ts]
        sh = Set()
        sh.u(1, 'first_slice_segment_in_pic_flag', int(ts == 0))
        if not inter:
            sh.u(1, 'no_output_of_prior_pics_flag', 0)
        sh.ue('slice_pic_parameter_set_id', 0)
        if ts:
            if pps.get('dependent_slice_segments_enabled_flag'):
                sh.u(1, 'dependent_slice_segment_flag', int(dependent))
            sh.u(bits, 'slice_segment_address', address)
        if not dependent:
            sh.ue('slice_type', inter.slice_type() if inter else I)
            if inter:
                inter.pictures(sh)
            sao = [sh.u(1, n, int(r.random() < 0.7)) if sps.get('sample_adaptive_offset_enabled_flag') else 0
                   for n in ('slice_sao_luma_flag', 'slice_sao_chroma_flag')]
            if inter:
                inter.prediction(sh)
            base = 26 + pps.get('init_qp_minus26')
            qp = base + sh.se('slice_qp_delta', r.choice((0, r.randint(-pic.qp_bd - base, 51 - base))))
            if pps.get('pps_slice_chroma_qp_offsets_present_flag'):
                for n in ('cb', 'cr'):
                    of = pps.get('pps_%s_qp_offset' % n)
                    sh.se('slice_%s_qp_offset' % n, x.randint(max(-12, -12 - of), min(12, 12 - of)))
            off = pps.get('pps_deblocking_filter_disabled_flag')
            if pps.get('deblocking_filter_override_enabled_flag') and sh.u(1, 'deblocking_filter_override_flag', x.getrandbits(1)):
                draw_deblocking(x, sh, 'slice')
                off = sh.get('slice_deblocking_filter_disabled_flag')
            if pps.get('pps_loop_filter_across_slices_enabled_flag') and (sao[0] or sao[1] or not off):
                sh.u(1, 'slice_loop_filter_across_slices_enabled_flag', r.getrandbits(1))
            own = address, qp, sao
            if inter:
                inter.begin(address, sh)
            else:
                pic.begin_slice(address, sh)
        c = Writer(tables, r, o)
        pic.segment(c, address, own[0], dependent, own[1], own[2][0], own[2][1], stop=nxt[0])
        data = c.data()
        if pps.get('tiles_enabled_flag') or pps.get('entropy_coding_sync_enabled_flag'):
            sizes = [len(prevented(b'\1' + data[:e])) for e in pic.ends]   # (as sent: 7.4.7.1)
            sizes = [b - a for a, b in zip([1] + sizes, sizes)]
            sh.ue('num_entry_point_offsets', len(sizes))
            if sizes:
                n = max(v - 1 for v in sizes).bit_length() or 1
                sh.ue('offset_len_minus1', n - 1)
                for v in sizes:
                    sh.u(n, 'entry_point_offset_minus1', v - 1)
        head = sh.trailing()
        units.append((bytes([inter.nal << 1, 1]) if inter else b'\x26\x01') + head + data)
        out.append((address, c, own[1], own[2], own[0], int(dependent), data))
    return units, out


def random_one(seed, small=False, full=None):
    """what HM and the port's own Reader make of a random stream; (seed, why not or None, words)"""
    if not WORK:
        WORK.extend((load('h265_slice_ref', 'scripts', 'refs', 'h265_slice_ref.py').gate, None, None, Tables()))
        os.makedirs(WORK[0].WORK, exist_ok=True)
    gate, tables = WORK[0], WORK[3]
    stream, segs, pic, sps, pps = random_stream(seed, tables, small, full)
    path = os.path.join(gate.WORK, 'random-%d' % seed)
    with open(path, 'wb') as f:
        f.write(stream)
    try:
        hm = hm_words(gate.HM, path)
    except Unjudged as e:
        return seed, str(e), 0
    again = Picture(tables, sps, pps)
    if len(hm) != len(segs):
        return seed, '%d segments, HM %d' % (len(segs), len(hm)), 0
    for (address, c, qp, sao, addr, dependent, data), (_, hm_address, _, hm_bins, hm_values) in zip(segs, hm):
        r = Reader(tables, data)
        again.segment(r, address, addr, dependent, qp, sao[0], sao[1])
        for what, w, theirs in (('HM, bins', c.words, hm_bins), ('HM, values', c.values, hm_values),
                                ('the Reader, bins', c.words, packed(r.words)), ('the Reader, values', c.values, packed(r.values))):
            d = 'address %d' % hm_address if hm_address != address else differ(w, theirs)
            if d:
                return seed, 'segment %d: %s: %s' % (address, what, d), 0
        if r.pos + 7 < 8 * len(data):
            return seed, 'segment %d: the Reader ends at bit %d of %d' % (address, r.pos, 8 * len(data)), 0
    os.remove(path)
    return seed, None, sum(len(s[1].words) + len(s[1].values) for s in segs)


def randoms(first, n):
    bad = words = 0
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) - 4)) as pool:
        for seed, why, w in pool.imap_unordered(random_one, range(first, first + n)):
            words += w
            if why:
                bad += 1
                print('seed %d: %s' % (seed, why), flush=True)
    print('%d random streams, %d words: %s' % (n, words, '%d BAD' % bad if bad else 'all as HM reads them'))
    return not bad and n > 0


# the context variables in the order src/h265_cabac.cyr keeps them (enum H265Ctx)
ORDER = ('sao_merge_flag', 'sao_type_idx', 'split_cu_flag', 'cu_transquant_bypass_flag', 'cu_skip_flag', 'pred_mode_flag', 'part_mode',
         'prev_intra_luma_pred_flag', 'intra_chroma_pred_mode', 'rqt_root_cbf', 'merge_flag', 'merge_idx', 'inter_pred_idc', 'ref_idx',
         'mvp_flag', 'split_transform_flag', 'cbf_luma', 'cbf_chroma', 'abs_mvd_greater0_flag', 'abs_mvd_greater1_flag',
         'cu_qp_delta_abs', 'transform_skip_flag_luma', 'transform_skip_flag_chroma', 'last_sig_coeff_x_prefix',
         'last_sig_coeff_y_prefix', 'coded_sub_block_flag', 'sig_coeff_flag', 'coeff_abs_level_greater1_flag',
         'coeff_abs_level_greater2_flag')


def ctx_row(t, kind):
    """[initValue] of every context variable for an initType, 154 (equiprobable) where it has none"""
    out = []
    for name in ORDER:
        table, ranges = TABLE_9_4[name]
        n = max(r[1] - r[0] + 1 for r in ranges if r)
        r = ranges[kind]
        row = t.init[table][r[0]:r[1] + 1] if r else []
        out += row + [154] * (n - len(row))
    return out


def signed64(v):
    return v - (1 << 64) if v >> 63 else v


def emit():
    t = Tables()
    at = 0
    for name in ORDER:
        n = max(r[1] - r[0] + 1 for r in TABLE_9_4[name][1] if r)
        print('    H265CTX_%s = %d;   # %d' % (name.upper(), at, n))
        at += n
    print('    # %d context variables' % at)
    fills = [('it', ctx_row(t, k) + [154] * (-at % 32)) for k in range(3)]
    words, off = [], 0
    for _, row in fills:
        words += [sum(v << (8 * i) for i, v in enumerate(row[j:j + 8])) for j in range(0, len(row), 8)]
    st = [sum(v << (8 * i) for i, v in enumerate(t.lps[s] + [t.trans_lps[s], t.trans_mps[s]])) for s in range(64)]
    for name, w in (('it', words), ('st', st)):
        for i in range(0, len(w), 4):
            print('    dr_fill4(%s, %d, %s);' % (name, i, ', '.join(str(signed64(v)) for v in w[i:i + 4])))
    print('ctxIdxMap: %d' % sum(v << (4 * i) for i, v in enumerate(t.map)))



# ---------------------------------------------------------------------------
# The suites' streams: of many small random ones as few as have, between them, all that any of them has
# ---------------------------------------------------------------------------
def small_one(seed, full=None):
    stream, segs, pic, _, _ = random_stream(seed, WORK[3], True, full)
    return seed, stream, pic.seen, segs


def summed(ref, words):
    x = 7
    for w in words:
        x = ref.mix(x, w)
    return ref.signed(x)


FULL_SEEDS = {'levels': 5, 'units': 1, 'wide': 1}
FLIPPED = 32    # the small streams whose every bit is turned: those of one segment and fewer than 220 bytes, from the first on
UNREAD, WRONG = 1, 57   # DR_ERR_TRUNCATED, H265_ERR_BAD_DATA


def flips(seed):
    """a sum over what a decoder makes of a small stream's data with each of their bits turned: DR_OK or the error, and
    how many CTUs it read first"""
    ref = load('h265_ps_ref', 'scripts', 'refs', 'h265_ps_ref.py')
    _, segs, _, sps, pps = random_stream(seed, WORK[3], True)
    (address, _, qp, sao, addr, dependent, data), = segs
    x = 7
    for bit in range(8 * len(data)):
        turned = bytearray(data)
        turned[bit >> 3] ^= 128 >> (bit & 7)
        pic, said = Picture(WORK[3], sps, pps), 0
        try:
            pic.segment(Reader(WORK[3], bytes(turned)), address, addr, dependent, qp, sao[0], sao[1])
        except Bad as e:
            said = UNREAD if str(e) == 'past the end' else WRONG
        x = ref.mix(ref.mix(x, said), pic.done)
    return seed, ref.signed(x)


def suite(n):
    ref = load('h265_ps_ref', 'scripts', 'refs', 'h265_ps_ref.py')
    WORK.extend((load('h265_slice_ref', 'scripts', 'refs', 'h265_slice_ref.py').gate, None, None, Tables()))
    os.makedirs(WORK[0].WORK, exist_ok=True)
    with multiprocessing.get_context('fork').Pool(max(1, (os.cpu_count() or 2) - 4)) as pool:
        found = pool.map(small_one, range(1, n + 1), chunksize=8)
        want = set().union(*(f[2] for f in found))
        print('%d streams have %d things' % (n, len(want)), file=sys.stderr)
        left, chosen = set(want), []
        while left:
            best = max(found, key=lambda f: (len(f[2] & left) / (len(f[1]) + 60), -f[0]))
            chosen.append(best)
            left -= best[2]
        chosen = [(('seed %d' % f[0]), f[0], f) for f in sorted(chosen)]
        full = [(what, -1 - i, small_one(seed, what)) for i, (what, seed) in enumerate(FULL_SEEDS.items())]
        asked = [(f[0], True) for _, _, f in chosen] + [(seed, True, what) for what, seed in FULL_SEEDS.items()]
        bad = [r for r in pool.starmap(random_one, asked) if r[1]]
        turned = pool.map(flips, [k for _, k, f in chosen if len(f[1]) < 220 and len(f[3]) == 1][:FLIPPED], chunksize=1)
    if bad:   # (each is what HM reads, or there is no suite)
        raise SystemExit(bad)
    print(SUITE_HEAD % n)
    every = full + chosen
    for i, (what, number, (_, stream, _, segs)) in enumerate(every):
        if i % 40 == 0:
            print('%sfn streams_%d(): i64 {' % ('    return 0;\n}\n' if i else '', i // 40))
        words = [w for s in segs for w in [s[0]] + s[1].words]
        values = [w for s in segs for w in [s[0]] + s[1].values]
        print('    # %s: %d segments, %d bins' % (what, len(segs), len(words) - len(segs)))
        h = stream.hex()
        for k in range(0, len(h), 100):
            print('    hx_add("%s");' % h[k:k + 100])
        print('    kat_stream(%d, %d, %d);' % (number, summed(ref, words), summed(ref, values)))
    print('    return 0;\n}\nfn streams_all(): i64 {')
    for k in range((len(every) + 39) // 40):
        print('    streams_%d();' % k)
    print('    return %d;   # how many\n}' % len(every))
    print('# every bit of a small stream\'s data turned, one at a time: a sum over the error and the CTUs read before it')
    print('fn flips_all(): i64 {')
    for seed, x in turned:
        print('    kat_flips(%d, %d);' % (seed, x))
    print('    return %d;\n}' % len(turned))
    print('%d streams, %d bytes' % (len(every), sum(len(c[2][1]) for c in every)), file=sys.stderr)


def contexts():
    """a sum over every context variable at SliceQpY -12 to 51, for each initType: pStateIdx * 2 + valMps in ORDER"""
    ref = load('h265_ps_ref', 'scripts', 'refs', 'h265_ps_ref.py')
    pic = Picture.__new__(Picture)
    pic.t = Tables()
    for kind in range(3):
        x = 7
        for qp in range(-12, 52):
            pic.init_type, pic.slice_qp = kind, qp
            ctx = pic.contexts()
            for name in ORDER:
                for s, mps in ctx.get(name, []):
                    x = ref.mix(x, 2 * s + mps)
        print('    kat_contexts(%d, %d);' % (kind, ref.signed(x)))


# what a Writer does against the standard, and what the Reader says of it
FAULTS = {'delta low': r'CuQpDeltaVal -27', 'delta high': r'CuQpDeltaVal 26', 'delta low, 10 bits': r'CuQpDeltaVal -33',
          'delta high, 10 bits': r'CuQpDeltaVal 32', 'delta far': r'CuQpDeltaVal -?1000', 'level high': r'TransCoeffLevel 32768',
          'level low': r'TransCoeffLevel -32769', 'level far': r'TransCoeffLevel', 'offset': r'ivlOffset', 'offset behind pcm': r'ivlOffset',
          'offset of a subset': r'ivlOffset', 'pcm stop bit': r'the last bit', 'pcm alignment': r'alignment',
          'subset': r'end_of_subset_one_bit', 'subset stop bit': r'the last bit', 'subset alignment': r'alignment',
          'end stop bit': r'the last bit', 'end alignment': r'alignment', 'no end': r'no end', 'tile of a slice': r'a slice goes on into another tile',
          'tile of a slice, later': r'a slice goes on into another tile', 'tile of a segment': r'a segment goes on into another tile',
          'end in a tile': r'a segment ends inside a tile', 'row of a slice': r'a slice goes on into another row',
          'row of a slice, later': r'a slice goes on into another row', 'row of a segment': r'a segment goes on into another row'}


def faulty_segments(fault, pic, dep_ok):
    """[(first CTU, dependent, the CTU behind the last)] in the tile scan for a fault, the fault in the last; None where
    the picture is not one for it"""
    n, tiles = len(pic.ts_to_rs), len(set(pic.tile))
    if fault.endswith('10 bits') and pic.depth[0] != 10 or 'segment' in fault + ('segment' if 'later' in fault else '') and not dep_ok:
        return None
    second = pic.tile.index(1) if tiles > 1 else n   # where the second tile begins
    if fault.startswith('row'):
        if not pic.sync or tiles > 1 or pic.wc < 2 or pic.hc < 2:
            return None
        second = pic.wc   # (or the second row)
    elif fault.startswith(('tile', 'end in')):
        if pic.sync or tiles < 2 or second < 2 or (fault == 'end in a tile' and pic.tile[second + 1:second + 2] != [1]):
            return None
    elif 'subset' in fault:
        if not pic.sync and tiles < 2:
            return None
    elif fault == 'no end':
        return None if pic.sync else [(0, 0, n + 1)]
    if fault == 'end in a tile':
        return [(0, 0, second + 1)]
    if fault in ('row of a slice', 'tile of a slice'):
        return [(1, 0, n)]
    if 'later' in fault:   # the slice began inside, its first segment ends in time, and a second goes on
        return [(1, 0, second), (second, 1, n)]
    if fault in ('row of a segment', 'tile of a segment'):
        return [(0, 0, 1), (1, 1, n)]
    return [(0, 0, n)]


def faulty():
    """for each fault a small stream of one, as calls for tests/h265_cu.tcyr: the port's own Reader finds it. Where the
    fault does not end the writing the rest is as it should be, so that nothing else is wrong; where it does, some bins
    follow, for what a decoder that saw nothing would go on with"""
    tables = Tables()
    for fault, reason in FAULTS.items():
        best, said = None, []
        for seed in range(1, 700):
            r = random.Random(seed)
            sets = draw_sets(r, True)
            pic, again = (Picture(tables, sets[1], sets[2]) for _ in range(2))
            plan = faulty_segments(fault, pic, sets[2].get('dependent_slice_segments_enabled_flag'))
            if plan is None:
                continue
            datas, why = [], None
            own = pic.ts_to_rs[plan[0][0]]
            for k, (ts, dependent, stop) in enumerate(plan):
                head = pic.ts_to_rs[ts], own, dependent, 26, 0, 0
                c = Writer(tables, r, {'pcm_flag': 0.5})
                c.fault = fault if k == len(plan) - 1 else None
                try:
                    pic.segment(c, *head, stop=stop)
                except Bad:   # (as the Reader will)
                    for _ in range(24 if hasattr(c, 'low') and not pic.closed else 0):
                        c.bypass('coeff_sign_flag')
                datas.append((head, c.data()))
                try:
                    again.segment(Reader(tables, datas[-1][1]), *head)
                except Bad as e:
                    why = str(e)
                    break
            said.append(why)
            size = sum(len(d) for _, d in datas)
            if why is None or len(datas) < len(plan) or not re.match(reason, why) or (best and best[0] <= size):
                continue
            best = size, seed, sets, datas, why
        if best is None:
            raise SystemExit('%s: no stream of it, only %s' % (fault, said))
        _, seed, sets, datas, why = best
        print('    # %s: seed %d, %s' % (fault, seed, why))
        parts = [('sps', sets[1].trailing(), ''), ('pps', sets[2].trailing(), '')]
        parts += [('before', d, '%d, %d, %d' % h[:3]) for h, d in datas[:-1]]
        parts.append(('data', datas[-1][1], '%d, %d, %d, "%s"' % (datas[-1][0][:3] + (fault,))))
        for what, b, args in parts:
            h = b.hex()
            for k in range(0, len(h), 100):
                print('    hx_add("%s");' % h[k:k + 100])
            print('    bad_%s(%s);' % (what, args))


SUITE_HEAD = '''# tests/h265/streams.cyr — small random H.265 streams of one I picture each, for tests/h265_cabac.tcyr,
# tests/h265_cu.tcyr and tests/h265_data.fcyr (0.10.1). Made by `scripts/refs/h265_data_ref.py suite %d`, unchanged: a
# port of the slice data's syntax written from the standard's text drew and encoded them; HM reads each as written.
# They were chosen to have between them whatever so many streams have: every context variable of an I slice with both
# values, block sizes and scans, tiles, wavefronts, dependent segments, I_PCM, lossless blocks, bit depths 8 to 10,
# levels to 16 bits, QPs at both ends. The first three are full: a CTU of 64x64 with a level at every sample, one of 64
# coding units and 256 transform units, and a picture of 289 CTUs.
#
# The including file has hx_add( hex ), which adds to a stream, and kat_stream( number, bins, values ), which takes the
# stream so far: a sum over each segment's address and words, of its bins and of its values (tests/h265/words.cyr). Who
# calls flips_all has kat_flips( number, sum ).'''


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['faulty']:
        faulty()
        sys.exit(0)
    if a == ['contexts']:
        contexts()
        sys.exit(0)
    if a == ['tables']:
        emit()
        sys.exit(0)
    if a[:1] == ['check'] and len(a) < 3:
        sys.exit(0 if check(a[1] if len(a) > 1 else '') else 1)
    if a[:1] == ['suite'] and len(a) == 2:
        suite(int(a[1]))
        sys.exit(0)
    if a[:1] == ['random'] and len(a) == 3:
        sys.exit(0 if randoms(int(a[1]), int(a[2])) else 1)
    if a[:1] == ['write'] and len(a) == 3:
        with open(a[2], 'wb') as f:
            f.write(random_stream(int(a[1]), Tables())[0])
        sys.exit(0)
    raise SystemExit(__doc__)
