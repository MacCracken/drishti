#!/usr/bin/env python3
"""H.264 CABAC (ITU-T H.264 clause 9.3), spec-literal, for drishti's known answers.

Every table is read from the spec's own text (build/h264-spec/h264-202606.txt, scripts/h264-spec-text.py):
  Tables 9-12 .. 9-33   m and n of every context variable (9.3.1.1), per initialisation type: I (and SI) slices,
                        cabac_init_idc 0, 1, 2
  Table 9-36            the bin strings of mb_type in I slices (9.3.2.5)
  Table 9-43            ctxIdxInc of significant_coeff_flag (frame) and last_significant_coeff_flag of an 8x8 block
                        (ctxBlockCat 5; 0.9.3)
  Table 9-44            rangeTabLPS (9.3.3.2.1)
  Table 9-45            transIdxLPS / transIdxMPS (9.3.3.2.1.1)
and checked for structure (every ctxIdx of a table's range exactly once, every pStateIdx once, Table 9-36 prefix-free
over every mb_type 0..25). The engine (9.3.1.2, 9.3.3.2.1 - 9.3.3.2.4), the binarizations drishti's known answers
exercise and residual_block_cabac() (7.3.5.3.3 with 9.3.3.1.3) are transcribed from the clauses, never from an
implementation; ffmpeg's tables (libavcodec/h264_cabac.c, cabac.c) are a cross-check of the text's reading only.

  scripts/refs/h264_cabac_ref.py --emit               the Cyrius table fill for src/h264_cabac.cyr
  scripts/refs/h264_cabac_ref.py --emit-8x8           the same for Table 9-43 (ctxBlockCat 5, 0.9.3)
  scripts/refs/h264_cabac_ref.py --answers            the known answers, as text
  scripts/refs/h264_cabac_ref.py --answers-cyr        the same as the Cyrius calls tests/h264_cabac.tcyr embeds
  scripts/refs/h264_cabac_ref.py --check-ffmpeg DIR   the tables against ffmpeg's h264_cabac.c and cabac.c in DIR
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPEC = os.path.join(ROOT, 'build', 'h264-spec', 'h264-202606.txt')
NCTX = 1024
NTYPES = 4   # initialisation type: 0 I (and SI) slices, 1 + cabac_init_idc for P, SP and B slices


def spec_lines():
    with open(SPEC, encoding='utf-8') as f:
        return [l.rstrip('\n') for l in f]


def num(tok):
    """A table cell as an int (the PDF's minus is U+2212), or None for 'na'; raises on anything else."""
    t = tok.replace('−', '-').strip()
    if t == 'na':
        return None
    if not re.fullmatch(r'-?\d+', t):
        raise ValueError('not a number: %r' % tok)
    return int(t)


def is_num(tok):
    try:
        num(tok)
        return True
    except ValueError:
        return False


def table_cells(lines, title_re, end_re):
    """The cells (non-empty lines, stripped) of a table's body, the page furniture removed: the <<<PAGE N>>>
    markers, the running header 'Rec. ITU-T H.264 ...', and the printed page number (N - 24)."""
    start = None
    for i, l in enumerate(lines):
        if i > 3000 and re.match(title_re, l.strip()):   # past the table of contents
            start = i
            break
    if start is None:
        raise SystemExit('table not found: ' + title_re)
    cells = []
    page_no = None
    for l in lines[start + 1:]:
        s = l.strip()
        if re.match(end_re, s):
            break
        m = re.match(r'<<<PAGE (\d+)>>>', s)
        if m:
            page_no = str(int(m.group(1)) - 24)
            continue
        if not s or s.startswith('Rec. ITU-T'):
            continue
        if page_no is not None and s == page_no:
            page_no = None
            continue
        cells.append(s)
    return cells


# ---------------------------------------------------------------------------
# Tables 9-12 .. 9-33: m and n
# ---------------------------------------------------------------------------
RANGES = {12: (0, 10), 13: (11, 23), 14: (24, 39), 15: (40, 53), 16: None, 17: (60, 69), 18: (70, 104),
          19: (105, 165), 20: (166, 226), 21: (227, 275), 22: (277, 337), 23: (338, 398), 24: (402, 459),
          25: (460, 483), 26: (484, 571), 27: (572, 659), 28: (660, 717), 29: (718, 775), 30: (776, 863),
          31: (864, 951), 32: (952, 1011), 33: (1012, 1023)}
TABLE_CTX = dict((k, list(range(v[0], v[1] + 1))) for k, v in RANGES.items() if v)
TABLE_CTX[16] = list(range(54, 60)) + [399, 400, 401]


def parse_rows(_cells, nn):
    """Tables 9-12 .. 9-17: a ctxIdx row, then per initialisation type an 'm' row and an 'n' row, labelled
    'I slices' or with the cabac_init_idc value, or unlabelled (one set for every slice type). Their columns are
    narrow: a two-digit negative value wraps inside its cell ("-4" over "6" for -46), and the PDF's text layer
    gives the two lines as two cells, so these tables are read from the PDF page itself, by the words' positions
    (row_table_cells), the cells of each column joined top to bottom."""
    cells = row_table_cells(nn)
    i = cells.index('ctxIdx') + 1
    ctxs = []
    while cells[i] != '/ctxIdx':
        ctxs.append(num(cells[i]))
        i += 1
    i += 1
    out = {}
    label = 'all'
    while i < len(cells):
        c = cells[i]
        if c in ('I slices', 'I and SI slices'):
            label = 0
            i += 1
            continue
        if c in ('0', '1', '2'):
            label = 1 + int(c)
            i += 1
            continue
        if c == 'm':
            ms = [num(x) for x in cells[i + 1:i + 1 + len(ctxs)]]
            if cells[i + 1 + len(ctxs)] != 'n':
                raise SystemExit('Table 9-%d: no n row after m' % nn)
            ns = [num(x) for x in cells[i + 2 + len(ctxs):i + 2 + 2 * len(ctxs)]]
            types = range(NTYPES) if label == 'all' else [label]
            for t in types:
                for c2, m, n in zip(ctxs, ms, ns):
                    if (m is None) != (n is None):
                        raise SystemExit('Table 9-%d ctxIdx %d: m and n disagree on na' % (nn, c2))
                    if m is not None:
                        if (c2, t) in out:
                            raise SystemExit('Table 9-%d: ctxIdx %d type %d twice' % (nn, c2, t))
                        out[(c2, t)] = (m, n)
            i += 2 + 2 * len(ctxs)
            continue
        i += 1   # a header cell ('Value of cabac_init_idc', 'Initialization variables', ...)
    return ctxs, out


PDF = os.path.join(ROOT, 'build', 'h264-spec', 'h264-202606.pdf')


def row_table_cells(nn):
    """A row-layout table (9-12 .. 9-17) rebuilt from the PDF's words and their boxes: its title is "Table 9-NN –
    Values ..."; the first row of numbers at or below the 'ctxIdx' header gives the columns (a cell's words are the
    words whose horizontal centre is nearest its column's number); each data row is the band from its label ('m' or
    'n', left of the columns) down to the next label, its section the last label further left ('I' slices, or the
    cabac_init_idc 0 / 1 / 2) at or above it; a cell's words are joined top to bottom. Returned in the text reader's
    form: 'ctxIdx', the numbers, then the section tags, labels and rows in order."""
    import fitz   # PyMuPDF (python3 -P: it lives in the user site)
    doc = fitz.open(PDF)
    title = 'Table 9-%d' % nn
    for pno in range(230, 290):
        words = doc[pno].get_text('words')
        by_line = {}
        for w in words:
            by_line.setdefault((round(w[1]), w[5], w[6]), []).append(w)
        tw = None
        for ln in by_line.values():
            t = [w[4] for w in sorted(ln, key=lambda w: w[0])]
            for k in range(len(t) - 3):
                if t[k:k + 4] == ['Table', '9-%d' % nn, '\u2013', 'Values']:
                    tw = ln[0]
        if tw is None:
            continue
        y_title = tw[1]
        nxt = [w[1] for w in words if w[4] == 'Table' and w[1] > y_title + 5]
        y_end = min(nxt) if nxt else 1e9
        body = [w for w in words if y_title + 5 < w[1] < y_end]
        yh = min(w[1] for w in body if w[4] == 'ctxIdx')
        rows = {}
        for w in body:
            rows.setdefault(round(w[1]), []).append(w)
        cols = None
        for y in sorted(rows):
            if y < yh - 2:
                continue
            nums = [w for w in rows[y] if is_num(w[4])]
            if len(nums) >= 3:
                cols = sorted(nums, key=lambda w: w[0])
                y_cols = y
                break
        centres = [(w[0] + w[2]) / 2 for w in cols]
        x_first = cols[0][0]
        labels = sorted((w for w in body if w[4] in ('m', 'n') and w[1] > y_cols and w[2] < x_first),
                        key=lambda w: w[1])
        sections = [w for w in body if w[1] > y_cols and w[2] < labels[0][0] and w[4] in ('0', '1', '2', 'I')]
        out = ['ctxIdx'] + [w[4] for w in cols] + ['/ctxIdx']   # a section tag may be a number: end the list
        last_tag = None
        for k, lab in enumerate(labels):
            sec = [w for w in sections if w[1] <= lab[1] + 2]
            if sec:
                top = max(sec, key=lambda w: w[1])
                tag = 'I slices' if top[4] == 'I' else top[4]
                if tag != last_tag:
                    out.append(tag)
                    last_tag = tag
            y0 = lab[1] - 2
            if k + 1 < len(labels):
                y1 = labels[k + 1][1] - 2
            else:
                # the last row: as tall as the one before it (the page's running footer follows)
                y1 = min(y_end, lab[1] + (lab[1] - labels[k - 1][1]) - 2)
            cell_words = [[] for _ in cols]
            for w in body:
                if y0 <= w[1] < y1 and w[0] > lab[2] + 5:
                    cx = (w[0] + w[2]) / 2
                    j = min(range(len(centres)), key=lambda q: abs(centres[q] - cx))
                    cell_words[j].append(w)
            out.append(lab[4])
            for j, cw in enumerate(cell_words):
                txt = ''.join(w[4] for w in sorted(cw, key=lambda w: (round(w[1]), w[0])))
                if not txt:
                    raise SystemExit('%s: an empty cell, column %s row %s' % (title, cols[j][4], lab[4]))
                out.append(txt)
        return out
    raise SystemExit('%s not found in the PDF' % title)


def parse_columns(cells, nn):
    """Tables 9-18 .. 9-33: rows of ( ctxIdx, m, n for I slices, m, n for cabac_init_idc 0, 1, 2 ), two rows to a
    line. The header ends with sixteen m / n cells; a page that repeats it is skipped the same way."""
    vals = []
    in_header = True   # a header (its cabac_init_idc labels 0 1 2 0 1 2 are numbers too) ends with 16 m / n cells
    i = 0
    while i < len(cells):
        # (Table 9-33's header prints one of them as "N")
        if cells[i] == 'm' and [c.lower() for c in cells[i:i + 16]] == ['m', 'n'] * 8:
            in_header = False
            i += 16
            continue
        if cells[i] == 'ctxIdx':
            in_header = True   # the header again, on a continuation page
        elif is_num(cells[i]) and not in_header:
            vals.append(num(cells[i]))
        i += 1
    if len(vals) % 9:
        raise SystemExit('Table 9-%d: %d cells, not rows of 9' % (nn, len(vals)))
    out = {}
    ctxs = []
    for r in range(0, len(vals), 9):
        row = vals[r:r + 9]
        c = row[0]
        ctxs.append(c)
        for t in range(NTYPES):
            m, n = row[1 + 2 * t], row[2 + 2 * t]
            if (m is None) != (n is None):
                raise SystemExit('Table 9-%d ctxIdx %d: m and n disagree on na' % (nn, c))
            if m is not None:
                if (c, t) in out:
                    raise SystemExit('Table 9-%d: ctxIdx %d type %d twice' % (nn, c, t))
                out[(c, t)] = (m, n)
    return ctxs, out


# Errata of the printed tables (the 06/2026 edition's PDF, checked on its page, not only its text layer): Table 9-26
# prints ctxIdx 541's row as "641", between the rows of 540 and 542 (641 is Table 9-27's). Applied only there.
ERRATA_CTX = {26: (641, 541, 540, 542)}


def apply_ctx_erratum(nn, ctxs, vals):
    if nn not in ERRATA_CTX:
        return ctxs, vals
    bad, good, before, after = ERRATA_CTX[nn]
    k = ctxs.index(bad)
    # in the two-rows-a-line order, the row before it in its own column is two places back
    if good in ctxs or ctxs[k - 2] != before or ctxs[k + 2] != after:
        raise SystemExit('Table 9-%d: the erratum %d -> %d no longer applies' % (nn, bad, good))
    ctxs = ctxs[:k] + [good] + ctxs[k + 1:]
    vals = dict(((good if c == bad else c, t), v) for (c, t), v in vals.items())
    return ctxs, vals


def read_mn(lines):
    """mn[ctxIdx][type] = ( m, n ), or None where the spec gives none (a context that slice type never uses)."""
    mn = [[None] * NTYPES for _ in range(NCTX)]
    for nn in range(12, 34):
        end = r'^Table 9-%d –' % (nn + 1)
        cells = table_cells(lines, r'^Table 9-%d – Values of variables m and n' % nn, end)
        ctxs, vals = (parse_rows if nn <= 17 else parse_columns)(cells, nn)
        ctxs, vals = apply_ctx_erratum(nn, ctxs, vals)
        if sorted(ctxs) != TABLE_CTX[nn]:
            raise SystemExit('Table 9-%d: ctxIdx %s, expected %s..%s' % (nn, sorted(ctxs)[:4], TABLE_CTX[nn][0],
                                                                       TABLE_CTX[nn][-1]))
        for (c, t), v in vals.items():
            if mn[c][t] is not None:
                raise SystemExit('ctxIdx %d type %d in two tables' % (c, t))
            mn[c][t] = v
    # Table 9-11: which contexts each slice type initialises. 0..10 SI / I (and so given for all); 11..59 P, SP, B
    # only; 276 none (end_of_slice_flag and I_PCM's bin: DecodeTerminate, no context); every other one every type.
    for c in range(NCTX):
        for t in range(NTYPES):
            want = c != 276 and not (11 <= c <= 59 and t == 0)
            if (mn[c][t] is not None) != want:
                raise SystemExit('ctxIdx %d type %d: %s, Table 9-11 says %s' % (c, t, mn[c][t], want))
    return mn


# ---------------------------------------------------------------------------
# Tables 9-44 and 9-45
# ---------------------------------------------------------------------------
def read_range_lps(lines):
    cells = table_cells(lines, r'^Table 9-44 – Specification of rangeTabLPS', r'^Table 9-45 –')
    vals = [num(c) for c in cells if is_num(c)]
    # the header's qCodIRangeIdx labels 0 1 2 3 0 1 2 3 come first
    if vals[:8] != [0, 1, 2, 3, 0, 1, 2, 3]:
        raise SystemExit('Table 9-44: unexpected header %s' % vals[:8])
    vals = vals[8:]
    if len(vals) != 64 * 5:
        raise SystemExit('Table 9-44: %d values' % len(vals))
    tab = [None] * 64
    for r in range(0, len(vals), 5):
        s = vals[r]
        if tab[s] is not None:
            raise SystemExit('Table 9-44: pStateIdx %d twice' % s)
        tab[s] = vals[r + 1:r + 5]
    if None in tab:
        raise SystemExit('Table 9-44: a pStateIdx missing')
    return tab


def read_trans(lines):
    cells = table_cells(lines, r'^Table 9-45 – State transition table', r'^9\.3\.3\.2\.2')
    rows = {'pStateIdx': [], 'transIdxLPS': [], 'transIdxMPS': []}
    cur = None
    for c in cells:
        if c in rows:
            cur = c
        elif cur and is_num(c):
            rows[cur].append(num(c))
    if rows['pStateIdx'] != list(range(64)):
        raise SystemExit('Table 9-45: pStateIdx row %s' % rows['pStateIdx'][:5])
    if len(rows['transIdxLPS']) != 64 or len(rows['transIdxMPS']) != 64:
        raise SystemExit('Table 9-45: short rows')
    return rows['transIdxLPS'], rows['transIdxMPS']


# ---------------------------------------------------------------------------
# Table 9-36: mb_type in I slices
# ---------------------------------------------------------------------------
def read_mbtype_i(lines):
    cells = table_cells(lines, r'^Table 9-36 – Binarization for macroblock types in I slices',
                        r'^(Table 9-37 –|binIdx)')
    bins = {}
    cur = None
    for c in cells:
        m = re.match(r'^(\d+) \((I_NxN|I_16x16_\d_\d_\d|I_PCM)\)$', c)
        if m:
            cur = int(m.group(1))
            bins[cur] = ''
        elif cur is not None and c in ('0', '1'):
            bins[cur] += c
    if sorted(bins) != list(range(26)):
        raise SystemExit('Table 9-36: mb_type values %s' % sorted(bins))
    strs = list(bins.values())
    for a in strs:
        for b in strs:
            if a != b and b.startswith(a):
                raise SystemExit('Table 9-36: %s is a prefix of %s' % (a, b))
    return bins


def read_b_bins(lines, title_re, end_re, nvals):
    """The B-slice rows of Table 9-37 (mb_type, values 0..22 and the Intra prefix) or 9-38 (sub_mb_type, 0..12):
    value -> bin string; checked prefix-free (the Intra prefix, value -1, among them) and complete."""
    cells = table_cells(lines, title_re, end_re)
    i = cells.index('B slice') + 1
    bins = {}
    cur = None
    while i < len(cells) and cells[i] != 'binIdx':
        c = cells[i]
        m = re.match(r'^(\d+) \((B_\w+)\)$', c)
        if m:
            cur = int(m.group(1))
            bins[cur] = ''
        elif c.startswith('23 to 48'):
            cur = -1
            bins[cur] = ''
        elif cur is not None and c in ('0', '1'):
            bins[cur] += c
        i += 1
    want = set(range(nvals)) | ({-1} if nvals == 23 else set())
    if set(bins) != want:
        raise SystemExit('%s: values %s' % (title_re, sorted(bins)))
    strs = list(bins.values())
    for a in strs:
        for b in strs:
            if a != b and b.startswith(a):
                raise SystemExit('%s: %s is a prefix of %s' % (title_re, a, b))
    return bins


def read_sig8(lines):
    """Table 9-43: levelListIdx 0..62 -> ( significant_coeff_flag ctxIdxInc of a frame macroblock, of a field one,
    last_significant_coeff_flag ctxIdxInc ). The table prints two groups of four cells a row and runs over a page
    break (a second title): every title's cells, in fours, each levelListIdx exactly once."""
    starts = [i for i, l in enumerate(lines) if i > 3000 and l.strip().startswith('Table 9-43 – Mapping of scanning')]
    if len(starts) != 2:
        raise SystemExit('Table 9-43: %d titles, not 2' % len(starts))
    out = {}
    for start in starts:
        cells = []
        for l in lines[start + 1:]:
            t = l.strip()
            if not t:
                continue
            if re.fullmatch(r'\d+', t):
                cells.append(int(t))
            elif cells:
                break   # past the body (the page marker, or the clause after the table)
        if len(cells) % 4:
            raise SystemExit('Table 9-43: %d cells under one title' % len(cells))
        for k in range(0, len(cells), 4):
            if cells[k] in out:
                raise SystemExit('Table 9-43: levelListIdx %d twice' % cells[k])
            out[cells[k]] = tuple(cells[k + 1:k + 4])
    if sorted(out) != list(range(63)):
        raise SystemExit('Table 9-43: levelListIdx %s' % sorted(out))
    if max(v[0] for v in out.values()) > 14 or max(v[2] for v in out.values()) > 8:
        raise SystemExit('Table 9-43: a ctxIdxInc past its contexts (402..416, 417..425)')
    return [out[i] for i in range(63)]


def dec_bins_table(e, ctx_of_bin, table):
    """Decode bins one by one, compared after each with every string of `table` (9.3.3): the value matched."""
    s = ''
    while True:
        s += str(e.decision(ctx_of_bin(len(s), s)))
        for v, bs in table.items():
            if bs == s:
                return v
        if len(s) > 8:
            raise SystemExit('bins %s match nothing' % s)


def dec_mbtype_b(e, ctx, inc0, table_b, table_i):
    """mb_type of a B slice (Table 9-37's B rows): the prefix by ctxIdxOffset 27 (bin 0 ctxIdxInc the caller's,
    9.3.3.1.1.3; bin 1 3; bin 2 ( b1 != 0 ) ? 4 : 5; bins >= 3 5: Tables 9-39, 9-41), then for the Intra prefix
    Table 9-36's string under ctxIdxOffset 32 (as 17's: bin 0 0, bin 1 DecodeTerminate, bins 2, 3 1, 2, bin 4
    ( b3 != 0 ) ? 2 : 3, bins >= 5 3), the value 23 + the Intra one."""
    def cb(k, s):
        if k == 0:
            return ctx[27 + inc0]
        if k == 1:
            return ctx[27 + 3]
        if k == 2:
            return ctx[27 + (4 if s[1] != '0' else 5)]   # Table 9-41: ( b1 != 0 ) ? 4 : 5
        return ctx[27 + 5]
    v = dec_bins_table(e, cb, table_b)
    if v != -1:
        return v
    s = ''
    while True:
        k = len(s)
        if k == 0:
            b = e.decision(ctx[32])
        elif k == 1:
            b = e.terminate()
        elif k == 2:
            b = e.decision(ctx[32 + 1])
        elif k == 3:
            b = e.decision(ctx[32 + 2])
        elif k == 4:
            b = e.decision(ctx[32 + (2 if s[3] != '0' else 3)])
        else:
            b = e.decision(ctx[32 + 3])
        s += str(b)
        for v, bs in table_i.items():
            if bs == s:
                return 23 + v


def dec_sub_mb_type_b(e, ctx, table):
    """sub_mb_type of a B slice (Table 9-38's B rows, ctxIdxOffset 36: bin 0 0, bin 1 1, bin 2 ( b1 != 0 ) ? 2 : 3,
    bins 3, 4, 5 3)."""
    def cb(k, s):
        if k == 0:
            return ctx[36]
        if k == 1:
            return ctx[37]
        if k == 2:
            return ctx[36 + (2 if s[1] != '0' else 3)]
        return ctx[39]
    return dec_bins_table(e, cb, table)


# ---------------------------------------------------------------------------
# The engine (9.3.1.2, 9.3.3.2), over a bit string
# ---------------------------------------------------------------------------
class Engine:
    def __init__(self, data, pos, R, LPS, MPS):
        self.bits = ''.join('{:08b}'.format(b) for b in data)
        self.pos = pos
        self.R, self.LPS, self.MPS = R, LPS, MPS
        self.err = None

    def read_bit(self):
        if self.pos >= len(self.bits):
            self.err = 'truncated'
            return 0
        b = int(self.bits[self.pos])
        self.pos += 1
        return b

    def init_engine(self):
        """9.3.1.2: codIRange 510, codIOffset read_bits( 9 ); 510 and 511 forbidden."""
        self.range = 510
        self.offset = 0
        for _ in range(9):
            self.offset = (self.offset << 1) | self.read_bit()
        if self.offset >= 510:
            self.err = 'offset'

    def renorm(self):
        while self.range < 256:
            self.range <<= 1
            self.offset = (self.offset << 1) | self.read_bit()

    def decision(self, ctx):
        """9.3.3.2.1: ctx is [ pStateIdx, valMPS ], updated in place (9.3.3.2.1.1)."""
        s, mps = ctx
        q = (self.range >> 6) & 3
        lps = self.R[s][q]
        self.range -= lps
        if self.offset >= self.range:
            b = 1 - mps
            self.offset -= self.range
            self.range = lps
        else:
            b = mps
        if b == mps:
            ctx[0] = self.MPS[s]
        else:
            if s == 0:
                ctx[1] = 1 - mps
            ctx[0] = self.LPS[s]
        self.renorm()
        return b

    def bypass(self):
        """9.3.3.2.3."""
        self.offset = (self.offset << 1) | self.read_bit()
        if self.offset >= self.range:
            self.offset -= self.range
            return 1
        return 0

    def terminate(self):
        """9.3.3.2.4."""
        self.range -= 2
        if self.offset >= self.range:
            return 1
        self.renorm()
        return 0


def init_ctx(mn, t, qp):
    """9.3.1.1 (9-5): every context variable of initialisation type t at SliceQPY qp ([ pStateIdx, valMPS ], or
    None where the type has none)."""
    out = []
    for c in range(NCTX):
        if mn[c][t] is None:
            out.append(None)
            continue
        m, n = mn[c][t]
        pre = max(1, min(126, ((m * max(0, min(51, qp))) >> 4) + n))
        out.append([63 - pre, 0] if pre <= 63 else [pre - 64, 1])
    return out


# ---------------------------------------------------------------------------
# The binarizations the known answers exercise (9.3.2 with 9.3.3.1)
# ---------------------------------------------------------------------------
def dec_mbtype_i(e, ctx, inc0, table):
    """mb_type of an I slice (ctxIdxOffset 3): bins decoded one by one and compared, after each, with every bin
    string of Table 9-36 (9.3.3). ctxIdxInc: bin 0 the caller's (9.3.3.1.1.3), bin 1 ctxIdx 276 (DecodeTerminate),
    bins 2, 3 3 + 3, 3 + 4, bins 4, 5 by 9.3.3.1.2 (Table 9-41), bins >= 6 3 + 7 (Table 9-39)."""
    s = ''
    while True:
        k = len(s)
        if k == 0:
            b = e.decision(ctx[3 + inc0])
        elif k == 1:
            b = e.terminate()
        elif k == 2:
            b = e.decision(ctx[3 + 3])
        elif k == 3:
            b = e.decision(ctx[3 + 4])
        elif k == 4:
            b = e.decision(ctx[3 + (5 if s[3] != '0' else 6)])
        elif k == 5:
            b = e.decision(ctx[3 + (6 if s[3] != '0' else 7)])
        else:
            b = e.decision(ctx[3 + 7])
        s += str(b)
        for v, bs in table.items():
            if bs == s:
                return v
        if k > 7:
            raise SystemExit('mb_type bins %s match nothing' % s)


def dec_unary_capped(e, ctx_of_bin, cap):
    """U binarization (9.3.2.1): the count of 1 bins before a 0; None past cap 1 bins."""
    v = 0
    while e.decision(ctx_of_bin(v)) == 1:
        v += 1
        if v > cap:
            return None
    return v


def dec_mb_qp_delta(e, ctx, inc0):
    """mb_qp_delta (ctxIdxOffset 60): U of the mapped value (9.3.2.7, Table 9-3), bin 0 ctxIdxInc the caller's
    (9.3.3.1.1.5), bin 1 2, bins >= 2 3 (Table 9-39). The mapped value k is ( -1 )^( k + 1 ) Ceil( k / 2 )."""
    k = dec_unary_capped(e, lambda i: ctx[60 + (inc0 if i == 0 else (2 if i == 1 else 3))], 52)
    if k is None:
        return None
    return (k + 1) // 2 if k % 2 else -(k // 2)


def dec_chroma_mode(e, ctx, inc0):
    """intra_chroma_pred_mode (ctxIdxOffset 64): TU cMax 3, bin 0 the caller's ctxIdxInc (9.3.3.1.1.8), bins 1, 2
    ctxIdxInc 3."""
    v = 0
    while v < 3 and e.decision(ctx[64 + (inc0 if v == 0 else 3)]) == 1:
        v += 1
    return v


def dec_rem4x4(e, ctx):
    """rem_intra4x4_pred_mode (ctxIdxOffset 69): FL cMax 7, three bins, the first the least significant (9.3.2.4)."""
    v = 0
    for i in range(3):
        v |= e.decision(ctx[69]) << i
    return v


def dec_mb_skip(e, ctx, inc):
    """mb_skip_flag of a P / SP slice (ctxIdxOffset 11): FL cMax 1, ctxIdxInc the caller's (9.3.3.1.1.1)."""
    return e.decision(ctx[11 + inc])


def dec_mbtype_p(e, ctx, table_i):
    """mb_type of a P / SP slice (Table 9-37): the prefix by ctxIdxOffset 14 (bin 0 ctxIdxInc 0, bin 1 1, bin 2
    ( b1 != 1 ) ? 2 : 3, Tables 9-39 / 9-41) — 000 P_L0_16x16, 011 P_L0_L0_16x8, 010 P_L0_L0_8x16, 001 P_8x8 — or 1
    and the suffix, Table 9-36's string by ctxIdxOffset 17 (bin 0 ctxIdxInc 0, bin 1 DecodeTerminate, bins 2, 3 1, 2,
    bin 4 ( b3 != 0 ) ? 2 : 3, bins >= 5 3), the value 5 + the Intra one."""
    if e.decision(ctx[14]) == 0:
        b1 = e.decision(ctx[15])
        b2 = e.decision(ctx[14 + (2 if b1 != 1 else 3)])
        return {(0, 0): 0, (1, 1): 1, (1, 0): 2, (0, 1): 3}[(b1, b2)]
    s = ''
    while True:
        k = len(s)
        if k == 0:
            b = e.decision(ctx[17])
        elif k == 1:
            b = e.terminate()
        elif k == 2:
            b = e.decision(ctx[17 + 1])
        elif k == 3:
            b = e.decision(ctx[17 + 2])
        elif k == 4:
            b = e.decision(ctx[17 + (2 if s[3] != '0' else 3)])
        else:
            b = e.decision(ctx[17 + 3])
        s += str(b)
        for v, bs in table_i.items():
            if bs == s:
                return 5 + v


def dec_sub_mb_type_p(e, ctx):
    """sub_mb_type of a P / SP slice (Table 9-38, ctxIdxOffset 21, bins 0, 1, 2 ctxIdxInc 0, 1, 2): 1 P_L0_8x8,
    00 P_L0_8x4, 011 P_L0_4x8, 010 P_L0_4x4."""
    if e.decision(ctx[21]) == 1:
        return 0
    if e.decision(ctx[22]) == 0:
        return 1
    return 2 if e.decision(ctx[23]) == 1 else 3


def dec_ref_idx(e, ctx, inc0):
    """ref_idx_lX (ctxIdxOffset 54): U, bin 0 ctxIdxInc the caller's (9.3.3.1.1.6), bin 1 4, bins >= 2 5; None past
    32 1 bins."""
    return dec_unary_capped(e, lambda i: ctx[54 + (inc0 if i == 0 else (4 if i == 1 else 5))], 32)


def dec_mvd(e, ctx, comp, inc0):
    """mvd_lX[ ][ ][ comp ] (ctxIdxOffset 40 / 47): UEG3, signedValFlag 1, uCoff 9 (9.3.2.3): the TU prefix of cMax 9
    (bin 0 ctxIdxInc the caller's, 9.3.3.1.1.7; bins 1, 2, 3 3, 4, 5; bins >= 4 6), then the EG3 suffix and the sign
    by DecodeBypass. None past the range -2^15 .. 2^15 - 1 or a suffix of more than 16 unary bins."""
    off = 40 if comp == 0 else 47
    p = 0
    while p < 9 and e.decision(ctx[off + (inc0 if p == 0 else min(p + 2, 6))]) == 1:
        p += 1
    v = p
    if p == 9:
        k = 3
        while e.bypass() == 1:
            v += 1 << k
            k += 1
            if k > 19:
                return None
        while k > 0:
            k -= 1
            v += e.bypass() << k
    if v != 0 and e.bypass() == 1:
        v = -v
    if v < -32768 or v > 32767:
        return None
    return v


# Table 9-40's ctxIdxBlockCatOffset, ctxBlockCat 0..4
CBF_CAT = [0, 4, 8, 12, 16]
SIG_CAT = [0, 15, 29, 44, 47]
ABS_CAT = [0, 10, 20, 30, 39]
SIG8 = None   # Table 9-43 (read_sig8), for ctxBlockCat 5


def residual_ctx(cat):
    """The first ctxIdx (ctxIdxOffset + ctxIdxBlockCatOffset) of a frame block's significant_coeff_flag,
    last_significant_coeff_flag and coeff_abs_level_minus1: Table 9-34's ctxIdxOffset 105, 166, 227 for ctxBlockCat
    below 5 with Table 9-40's offsets; 402, 417, 426 for ctxBlockCat 5 (offset 0)."""
    if cat == 5:
        return 402, 417, 426
    return 105 + SIG_CAT[cat], 166 + SIG_CAT[cat], 227 + ABS_CAT[cat]


def sig_last_inc(cat, i):
    """9.3.3.1.3: ctxIdxInc of significant_coeff_flag[ i ] and last_significant_coeff_flag[ i ]."""
    if cat == 5:
        return SIG8[i][0], SIG8[i][2]   # Table 9-43, frame coded
    if cat == 3:
        return min(i, 2), min(i, 2)     # (9-22), NumC8x8 1
    return i, i                         # (9-21)


def dec_residual(e, ctx, cat, cbf_inc, start, end, max_num):
    """residual_block_cabac( coeffLevel, startIdx, endIdx, maxNumCoeff ) (7.3.5.3.3) for ctxBlockCat 0..5, frame
    coded, ChromaArrayType 1 (NumC8x8 1). coded_block_flag is coded unless maxNumCoeff is 64 (then inferred 1,
    7.4.5.3.3), its ctxIdxInc the caller's (9.3.3.1.1.9); the rest by 9.3.3.1.3: significant / last ctxIdxInc
    levelListIdx (Min( levelListIdx, 2 ) for ctxBlockCat 3, Table 9-43 for 5), and coeff_abs_level_minus1 by
    numDecodAbsLevelEq1 / Gt1 (9-23, 9-24), its UEG0 suffix (uCoff 14) bypass-coded.
    Returns ( coded_block_flag, coeffLevel ) or ( None, reason )."""
    level = [0] * max_num
    csig, clast, cabs = residual_ctx(cat)
    if max_num != 64:
        cbf = e.decision(ctx[85 + CBF_CAT[cat] + cbf_inc])
        if not cbf:
            return 0, level
    sig = [0] * max_num
    num_coeff = end + 1
    i = start
    while i < num_coeff - 1:
        isig, ilast = sig_last_inc(cat, i)
        sig[i] = e.decision(ctx[csig + isig])
        if sig[i]:
            if e.decision(ctx[clast + ilast]):
                num_coeff = i + 1
        i += 1
    sig[num_coeff - 1] = 1
    eq1 = 0
    gt1 = 0
    for i in range(num_coeff - 1, start - 1, -1):
        if not sig[i]:
            continue
        # coeff_abs_level_minus1: prefix TU cMax 14 (contexts), suffix the EG0 part (bypass), 9.3.2.3
        inc0 = 0 if gt1 else min(4, 1 + eq1)
        incn = 5 + min(4 - (1 if cat == 3 else 0), gt1)
        p = 0
        while p < 14 and e.decision(ctx[cabs + (inc0 if p == 0 else incn)]) == 1:
            p += 1
        v = p
        if p == 14:
            k = 0
            while e.bypass() == 1:
                v += 1 << k
                k += 1
                if k > 16:
                    return None, 'level escape'
            while k > 0:
                k -= 1
                v += e.bypass() << k
        sign = e.bypass()
        level[i] = (v + 1) * (1 - 2 * sign)
        if v + 1 > 32768 - (0 if sign else 1):
            return None, 'level range'
        if v == 0:
            eq1 += 1
        else:
            gt1 += 1
    return 1, level


# ---------------------------------------------------------------------------
# --emit
# ---------------------------------------------------------------------------
def s64(v):
    v &= (1 << 64) - 1
    return v - (1 << 64) if v >> 63 else v


def packed_mn(mn, c):
    """ctxIdx c's four ( m, n ) pairs as one i64: byte 2t m, byte 2t + 1 n (two's complement), ( 0, 0 ) where the
    type has none."""
    v = 0
    for t in range(NTYPES):
        m, n = mn[c][t] if mn[c][t] is not None else (0, 0)
        v |= (m & 255) << (16 * t)
        v |= (n & 255) << (16 * t + 8)
    return s64(v)


def packed_state(R, LPS, MPS, s):
    """pStateIdx s: bytes 0..3 rangeTabLPS[ s ][ 0..3 ], byte 4 transIdxLPS, byte 5 transIdxMPS."""
    return R[s][0] | (R[s][1] << 8) | (R[s][2] << 16) | (R[s][3] << 24) | (LPS[s] << 32) | (MPS[s] << 40)


def b_tables(lines):
    tb = read_b_bins(lines, r'^Table 9-37 – Binarization for macroblock types in P, SP, and B slices',
                     r'^(Table 9-38|For P, SP, and B slices the specification)', 23)
    ts = read_b_bins(lines, r'^Table 9-38 – Binarization for sub-macroblock types', r'^(9\.3\.2\.6|Table 9-39)', 13)
    return tb, ts


def emit_b(tb, ts):
    """The B rows of Tables 9-37 and 9-38 as entries value | ( length << 16 ) | ( bits << 24 ), the bits MSB first
    (value -1, the Intra prefix, as 255): mb_type at 0..23, sub_mb_type at 24..36."""
    print('    # B slices: mb_type (Table 9-37, the Intra prefix as 255) at 0..23, sub_mb_type (Table 9-38) at 24..36')
    ents = [(v, b) for v, b in sorted(tb.items(), key=lambda x: (x[0] < 0, x[0]))] + sorted(ts.items())
    vals = ['%d' % ((v & 255) | (len(b) << 16) | (int(b, 2) << 24)) for v, b in ents]
    for off in range(0, len(vals), 4):
        chunk = vals[off:off + 4]
        if len(chunk) == 4:
            print('    dr_fill4(bt, %d, %s);' % (off, ', '.join(chunk)))
        else:
            for k, v in enumerate(chunk):
                print('    store64(bt + (%d * 8), %s);' % (off + k, v))


def emit_8x8(sig8):
    """Table 9-43 as 64 entries significant (frame) | ( last << 8 ) by levelListIdx, entry 63 (not in the table: the
    last coefficient's significance is inferred) 0."""
    vals = ['%d' % (f | (l << 8)) for f, _fld, l in sig8] + ['0']
    print('    # ctxBlockCat 5 (Table 9-43): significant_coeff_flag ctxIdxInc (frame) | ( last_ ... ctxIdxInc << 8 )')
    for off in range(0, 64, 8):
        print('    dr_fill8(t8, %d, %s);' % (off, ', '.join(vals[off:off + 8])))


def emit(mn, R, LPS, MPS):
    # four a line (dr_fill4): a line of eight would pass lint's 120 columns
    print('    # m / n of ctxIdx 0..1023 (Tables 9-12 .. 9-33), 4 initialisation types packed per i64')
    for off in range(0, NCTX, 4):
        vals = ', '.join(str(packed_mn(mn, c)) for c in range(off, off + 4))
        print('    dr_fill4(mn, %d, %s);' % (off, vals))
    print('    # pStateIdx 0..63: rangeTabLPS (Table 9-44), transIdxLPS, transIdxMPS (Table 9-45)')
    for off in range(0, 64, 4):
        vals = ', '.join(str(packed_state(R, LPS, MPS, s)) for s in range(off, off + 4))
        print('    dr_fill4(st, %d, %s);' % (off, vals))


# ---------------------------------------------------------------------------
# --answers
# ---------------------------------------------------------------------------
class Rng:
    """A 64-bit LCG (Knuth's MMIX constants): the same stream every run."""
    def __init__(self, seed):
        self.s = seed

    def next(self, n):
        self.s = (self.s * 6364136223846793005 + 1442695040888963407) & ((1 << 64) - 1)
        return (self.s >> 33) % n


def answers(mn, R, LPS, MPS, mbt):
    # the tables, by weighted checksums over absolute positions (a misplaced row changes them)
    sm = 0
    for c in range(NCTX):
        for t in range(NTYPES):
            m, n = mn[c][t] if mn[c][t] is not None else (0, 0)
            sm = (sm * 31 + (m & 255) * 7 + (n & 255) + c * 13 + t) % 2147483647
    ss = 0
    for s in range(64):
        for q in range(4):
            ss = (ss * 31 + R[s][q] + s * 5 + q) % 2147483647
        ss = (ss * 31 + LPS[s] * 3 + MPS[s]) % 2147483647
    print('sum mn %d' % sm)
    print('sum states %d' % ss)
    # context initialisation: every ctxIdx of every type at four QPs, summed; and a few pinned
    for qp in (0, 17, 26, 51, 60, -3):
        for t in range(NTYPES):
            st = init_ctx(mn, t, qp)
            h = 0
            for c in range(NCTX):
                v = 0 if st[c] is None else st[c][0] * 2 + st[c][1]
                h = (h * 33 + v + c) % 2147483647
            print('init %d %d %d' % (t, qp, h))
    # the engine: random data, a random sequence of decisions (over 8 contexts with random states), bypasses and
    # terminations; after each, the bin, codIRange, codIOffset and the bit position
    rng = Rng(0x264CABAC)
    for case in range(24):
        n = 8 + rng.next(40)
        data = bytes(rng.next(256) for _ in range(n))
        e = Engine(data, 0, R, LPS, MPS)
        e.init_engine()
        ctxs = [[rng.next(64), rng.next(2)] for _ in range(8)]
        init = ' '.join('%d' % (c[0] * 2 + c[1]) for c in ctxs)
        ops = []
        out = []
        while e.err is None and len(ops) < 60 and e.pos < len(e.bits) - 16:
            k = rng.next(20)
            if k < 14:
                i = rng.next(8)
                b = e.decision(ctxs[i])
                ops.append('d%d' % i)
            elif k < 19:
                b = e.bypass()
                ops.append('b')
            else:
                b = e.terminate()
                ops.append('t')
                if b:
                    out.append('%d,%d,%d,%d' % (b, e.range, e.offset, e.pos))
                    break
            out.append('%d,%d,%d,%d' % (b, e.range, e.offset, e.pos))
        print('engine %s | %s | %s | %s | %s' % (data.hex(), init, ' '.join(ops), ' '.join(out),
                                                ' '.join('%d' % (c[0] * 2 + c[1]) for c in ctxs)))
    # binarizations: mb_type (I), mb_qp_delta, intra_chroma_pred_mode, rem_intra4x4_pred_mode, each from contexts
    # initialised at a random type and QP over random data
    for case in range(48):
        n = 12
        data = bytes(rng.next(256) for _ in range(n))
        t = 0
        qp = rng.next(52)
        ctx = init_ctx(mn, t, qp)
        e = Engine(data, 0, R, LPS, MPS)
        e.init_engine()
        what = case % 4
        inc = rng.next(3)
        if what == 0:
            v = dec_mbtype_i(e, ctx, inc, mbt)
            name = 'mbtype'
        elif what == 1:
            v = dec_mb_qp_delta(e, ctx, inc % 2)
            name = 'qpdelta'
        elif what == 2:
            v = dec_chroma_mode(e, ctx, inc)
            name = 'chroma'
        else:
            v = dec_rem4x4(e, ctx)
            name = 'rem'
        if v is None or e.err:
            continue
        print('bin %d %s %d %d %d %d %d %d' % (what, data.hex(), qp, inc if what != 1 else inc % 2, v, e.range,
                                              e.offset, e.pos))
    # the P slice's binarizations (0.9.2 bite 2): contexts of a P slice (cabac_init_idc 0..2) at a random QP; what 4
    # mb_skip_flag, 5 mb_type, 6 sub_mb_type, 7 ref_idx, 8 mvd x, 9 mvd y; per kind a quota: mb_type 6 P and 6 Intra,
    # sub_mb_type 3 of each, ref_idx 6 of 0 / 1 and 6 past 1, each mvd 6 of |v| < 9 and 6 through the EG3 suffix
    def kind_of(what, v):
        if what == 5:
            return 'intra' if v >= 5 else 'p'
        if what == 6:
            return 'sub%d' % v
        if what == 7:
            return 'small' if v <= 1 else 'big'
        if what >= 8:
            return 'short' if abs(v) < 9 else 'escape'
        return 'any'
    quota = {4: {'any': 12}, 5: {'p': 6, 'intra': 6}, 6: {'sub0': 3, 'sub1': 3, 'sub2': 3, 'sub3': 3},
             7: {'small': 6, 'big': 6}, 8: {'short': 6, 'escape': 6}, 9: {'short': 6, 'escape': 6}}
    for what in range(4, 10):
        have = dict((k, 0) for k in quota[what])
        tries = 0
        while any(have[k] < quota[what][k] for k in have):
            tries += 1
            if tries > 400000:
                raise SystemExit('P binarization %d: quota not met' % what)
            n = 14
            t = 1 + rng.next(3)
            qp = rng.next(52)
            ctx = init_ctx(mn, t, qp)
            if what in (7, 8, 9) and rng.next(2):
                # contexts leaning to 1 bins, so long prefixes occur
                for c in range(40, 60):
                    ctx[c] = [rng.next(20) + 40, 1]
            data = bytes(rng.next(256) for _ in range(n))
            # the states the decode starts from (it adapts them)
            states = ' '.join('%d' % (ctx[c][0] * 2 + ctx[c][1]) for c in range(40, 60)) if what >= 7 else '-'
            e = Engine(data, 0, R, LPS, MPS)
            e.init_engine()
            inc = rng.next(3 if what in (4, 8, 9) else 4)
            if what == 4:
                v = dec_mb_skip(e, ctx, inc)
            elif what == 5:
                v = dec_mbtype_p(e, ctx, mbt)
                inc = 0
            elif what == 6:
                v = dec_sub_mb_type_p(e, ctx)
                inc = 0
            elif what == 7:
                v = dec_ref_idx(e, ctx, inc)
            else:
                v = dec_mvd(e, ctx, what - 8, inc)
            if v is None or e.err:
                continue
            k = kind_of(what, v)
            if have[k] >= quota[what][k]:
                continue
            have[k] += 1
            print('pbin %d %s %d %d %d %d %d %d %d | %s' % (what, data.hex(), t, qp, inc, v, e.range, e.offset, e.pos,
                                                          states))
    # the B slice's binarizations (0.9.2 bite 3): contexts of a B slice; what 10 mb_skip_flag (ctxIdx 24 + inc), 11
    # mb_type (inc 0..2), 12 sub_mb_type; by quota: every mb_type 0..22 at least once and Intra ones, every
    # sub_mb_type
    tb, ts = b_tables(spec_lines())
    quota = {10: {'any': 8}, 11: dict([('v%d' % v, 1) for v in range(23)] + [('intra', 4)]),
             12: dict(('v%d' % v, 1) for v in range(13))}
    for what in (10, 11, 12):
        have = dict((k, 0) for k in quota[what])
        tries = 0
        while any(have[k] < quota[what][k] for k in have):
            tries += 1
            if tries > 400000:
                raise SystemExit('B binarization %d: quota %s' % (what, have))
            t = 1 + rng.next(3)
            qp = rng.next(52)
            ctx = init_ctx(mn, t, qp)
            if rng.next(2):
                # contexts leaning one way, so long strings occur
                for c in range(24, 40):
                    ctx[c] = [rng.next(30) + 20, rng.next(2)]
            states = ' '.join('%d' % (ctx[c][0] * 2 + ctx[c][1]) for c in range(24, 40))
            data = bytes(rng.next(256) for _ in range(14))
            e = Engine(data, 0, R, LPS, MPS)
            e.init_engine()
            inc = rng.next(3)
            if what == 10:
                v = e.decision(ctx[24 + inc])
                k = 'any'
            elif what == 11:
                v = dec_mbtype_b(e, ctx, inc, tb, mbt)
                k = 'intra' if v >= 23 else 'v%d' % v
            else:
                inc = 0
                v = dec_sub_mb_type_b(e, ctx, ts)
                k = 'v%d' % v
            if e.err or have[k] >= quota[what][k]:
                continue
            have[k] += 1
            print('bbin %d %s %d %d %d %d %d %d %d | %s' % (what, data.hex(), t, qp, inc, v, e.range, e.offset, e.pos,
                                                          states))
    # residual_block_cabac: each ctxBlockCat with its list bounds, random type / QP / coded_block_flag ctxIdxInc; per
    # ctxBlockCat 2 uncoded blocks, 8 coding at least two coefficients and 2 with a level past 14 (the UEG0 suffix)
    bounds = {0: (0, 15, 16), 1: (0, 14, 15), 2: (0, 15, 16), 3: (0, 3, 4), 4: (0, 14, 15)}
    want = {'none': 2, 'some': 8, 'escape': 2}
    for cat in range(5):
        have = dict((k, 0) for k in want)
        tries = 0
        while any(have[k] < want[k] for k in want):
            tries += 1
            if tries > 200000:
                raise SystemExit('ctxBlockCat %d: no answers of every kind' % cat)
            n = 6 + rng.next(60)
            data = bytes(rng.next(256) for _ in range(n))
            t = rng.next(4)
            qp = rng.next(52)
            ctx = init_ctx(mn, t, qp)
            e = Engine(data, 0, R, LPS, MPS)
            e.init_engine()
            if e.err:
                continue
            inc = rng.next(4)
            start, end, mx = bounds[cat]
            cbf, level = dec_residual(e, ctx, cat, inc, start, end, mx)
            if cbf is None or e.err:
                continue
            nz = sum(1 for x in level if x)
            kind = 'none' if cbf == 0 else ('escape' if max(abs(x) for x in level) > 15 else
                                           ('some' if nz >= 2 else None))
            if kind is None or have[kind] >= want[kind]:
                continue
            have[kind] += 1
            print('resid %d %d %d %d %s | %s | %d %d %d' % (cat, t, qp, inc, data.hex(),
                                                           ' '.join(str(x) for x in level), e.range, e.offset, e.pos))
    answers_8x8(mn, R, LPS, MPS)


def answers_8x8(mn, R, LPS, MPS):
    """0.9.3: transform_size_8x8_flag (ctxIdx 399 + ctxIdxInc 0..2, a bbin-style line `t8`) and ctxBlockCat 5 blocks
    (64 coefficients, no coded_block_flag). The blocks by quota: 6 of at least 8 coefficients, 3 whose last
    coefficient is levelListIdx 63 (inferred: every significant_coeff_flag up to 62 read), 3 with a level past 14.
    Context states lean to significant and not last, so that long blocks occur."""
    rng = Rng(0x26408080)
    for inc in (0, 1, 2, 0, 1, 2):
        data = bytes(rng.next(256) for _ in range(4))
        t = rng.next(4)
        qp = rng.next(52)
        ctx = init_ctx(mn, t, qp)
        e = Engine(data, 0, R, LPS, MPS)
        e.init_engine()
        if e.err:
            raise SystemExit('transform_size_8x8_flag: an engine error')
        v = e.decision(ctx[399 + inc])
        print('t8 %s %d %d %d %d %d %d %d' % (data.hex(), t, qp, inc, v, e.range, e.offset, e.pos))
    want = {'some': 6, 'full': 3, 'escape': 3}
    have = dict((k, 0) for k in want)
    tries = 0
    while any(have[k] < want[k] for k in want):
        tries += 1
        if tries > 200000:
            raise SystemExit('ctxBlockCat 5: quota %s' % have)
        data = bytes(rng.next(256) for _ in range(60 + rng.next(60)))
        t = rng.next(4)
        qp = rng.next(52)
        ctx = init_ctx(mn, t, qp)
        lean = rng.next(2)
        if lean:
            for c in range(402, 417):
                ctx[c] = [rng.next(30), 1]
            for c in range(417, 426):
                ctx[c] = [40 + rng.next(20), 0]
        e = Engine(data, 0, R, LPS, MPS)
        e.init_engine()
        if e.err:
            continue
        states = ' '.join('%d' % (ctx[c][0] * 2 + ctx[c][1]) for c in range(402, 436))
        cbf, level = dec_residual(e, ctx, 5, 0, 0, 63, 64)
        if cbf is None or e.err:
            continue
        nz = sum(1 for x in level if x)
        kind = 'full' if level[63] else ('escape' if max(abs(x) for x in level) > 15 else ('some' if nz >= 8 else None))
        if kind is None or have[kind] >= want[kind]:
            continue
        have[kind] += 1
        print('resid8 %d %d %s | %s | %s | %d %d %d' % (t, qp, data.hex(), states, ' '.join(str(x) for x in level),
                                                       e.range, e.offset, e.pos))


# ---------------------------------------------------------------------------
# --check-ffmpeg
# ---------------------------------------------------------------------------
def c_array(text, name):
    m = re.search(re.escape(name) + r'[^=]*=\s*\{', text)
    if not m:
        raise SystemExit('ffmpeg: %s not found' % name)
    i = m.end()
    depth = 1
    j = i
    while depth:
        if text[j] == '{':
            depth += 1
        elif text[j] == '}':
            depth -= 1
        j += 1
    body = re.sub(r'/\*.*?\*/', '', text[i:j - 1], flags=re.S)
    body = re.sub(r'//[^\n]*', '', body)
    return [int(x) for x in re.findall(r'-?\d+', body)]


def check_ffmpeg(d, mn, R, LPS, MPS):
    src = open(os.path.join(d, 'h264_cabac.c')).read()
    vi = c_array(src, 'cabac_context_init_I[1024][2]')
    vp = c_array(src, 'cabac_context_init_PB[3][1024][2]')
    if len(vi) != 2048 or len(vp) != 3 * 2048:
        raise SystemExit('ffmpeg: table sizes %d %d' % (len(vi), len(vp)))
    n = 0
    for c in range(NCTX):
        for t in range(NTYPES):
            if mn[c][t] is None:
                continue
            ff = (vi[2 * c], vi[2 * c + 1]) if t == 0 else (vp[(t - 1) * 2048 + 2 * c], vp[(t - 1) * 2048 + 2 * c + 1])
            if ff != mn[c][t]:
                raise SystemExit('ctxIdx %d type %d: the spec %s, ffmpeg %s' % (c, t, mn[c][t], ff))
            n += 1
    # (a uint8_t array whose source writes 128 as -128: compare modulo 256)
    tab = [v & 255 for v in c_array(open(os.path.join(d, 'cabac.c')).read(), 'ff_h264_cabac_tables')]
    # cabac.c's layout: 512 renormalisation shifts, then rangeTabLPS as [ q ][ 2 * pStateIdx + valMPS ] (128 per q),
    # then the state transitions over ( pStateIdx << 1 | valMPS ): LPS mirrored below 128, MPS from 128
    for s in range(64):
        for q in range(4):
            for mps in range(2):
                if tab[512 + q * 128 + 2 * s + mps] != R[s][q]:
                    raise SystemExit('rangeTabLPS[ %d ][ %d ]: the spec %d, ffmpeg %d' % (
                        s, q, R[s][q], tab[512 + q * 128 + 2 * s + mps]))
        for mps in range(2):
            st = 2 * s + mps
            want_mps = 2 * MPS[s] + mps
            want_lps = 2 * LPS[s] + ((1 - mps) if s == 0 else mps)
            got_mps = tab[1024 + 128 + st]
            got_lps = tab[1024 + 127 - st]
            if got_mps != want_mps or got_lps != want_lps:
                raise SystemExit('state %d valMPS %d: the spec MPS %d LPS %d, ffmpeg %d %d' % (
                    s, mps, want_mps, want_lps, got_mps, got_lps))
    # Table 9-43: [ MB_FIELD ][ 63 ] and [ 63 ]
    so = c_array(src, 'significant_coeff_flag_offset_8x8[2][63]')
    lo = tab[512 + 4 * 2 * 64 + 4 * 64:]   # cabac.c's last table, after the state transitions
    if so[:63] != [v[0] for v in SIG8] or so[63:126] != [v[1] for v in SIG8] or lo[:63] != [v[2] for v in SIG8]:
        raise SystemExit('Table 9-43: the spec and ffmpeg differ')
    print('ffmpeg agrees: %d ( m, n ) pairs, rangeTabLPS, transIdxLPS / transIdxMPS, Table 9-43' % n)


def answers_cyr(text):
    """The known answers as Cyrius: each line's text fed in chunks of at most 100 characters (kt), then its runner
    (kat_sum / kat_init / kat_engine / kat_bin / kat_resid) parses it."""
    for line in text.splitlines():
        kind, rest = line.split(' ', 1)
        for k in range(0, len(rest), 100):
            print('    kt("%s");' % rest[k:k + 100])
        print('    kat_%s();' % kind)


def main():
    lines = spec_lines()
    mn = read_mn(lines)
    R = read_range_lps(lines)
    LPS, MPS = read_trans(lines)
    mbt = read_mbtype_i(lines)
    global SIG8
    SIG8 = read_sig8(lines)
    if '--emit-8x8' in sys.argv:
        emit_8x8(SIG8)
    if '--emit' in sys.argv:
        emit(mn, R, LPS, MPS)
    if '--emit-b' in sys.argv:
        emit_b(*b_tables(lines))
    if '--answers' in sys.argv:
        answers(mn, R, LPS, MPS, mbt)
    if '--answers-cyr' in sys.argv:
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            answers(mn, R, LPS, MPS, mbt)
        answers_cyr(buf.getvalue())
    if '--check-ffmpeg' in sys.argv:
        check_ffmpeg(sys.argv[sys.argv.index('--check-ffmpeg') + 1], mn, R, LPS, MPS)
    if len(sys.argv) == 1:
        print(__doc__)


if __name__ == '__main__':
    main()
