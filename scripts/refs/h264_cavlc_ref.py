#!/usr/bin/env python3
"""H.264 CAVLC, spec-literal (0.9.0 bite 2): the tables READ FROM THE SPEC TEXT
and the residual block syntax transcribed from it, never from drishti's Cyrius.

Source: ITU-T Rec. H.264 (V16) (06/2026), as text in build/h264-spec/h264-202606.txt
(scripts/h264-spec-text.py makes it from the PDF; gitignored, required here):
  Table 7-11   macroblock types for I slices
  Table 9-4(a) coded_block_pattern from codeNum, ChromaArrayType 1 or 2 (me(v), 9.1.2)
  Table 9-5    coeff_token -> TotalCoeff, TrailingOnes, six columns by nC (9.2.1)
  Table 9-7/8  total_zeros, 4x4 blocks, tzVlcIndex 1..15 (9.2.3)
  Table 9-9    total_zeros, chroma DC 2x2 (a) and 2x4 (b)
  Table 9-10   run_before by zerosLeft

The residual_block_cavlc( coeffLevel, startIdx, endIdx, maxNumCoeff ) syntax
(7.3.5.3.2) with 9.2.2 / 9.2.2.1 (levels) and 9.2.3 (runs), transcribed:

  coeff_token
  if( TotalCoeff( coeff_token ) > 0 ) {
    if( TotalCoeff( coeff_token ) > 10 && TrailingOnes( coeff_token ) < 3 ) suffixLength = 1
    else suffixLength = 0
    for( i = 0; i < TotalCoeff( coeff_token ); i++ )
      if( i < TrailingOnes( coeff_token ) ) {
        trailing_ones_sign_flag;  levelVal[ i ] = 1 - 2 * trailing_ones_sign_flag
      } else {
        level_prefix
        levelCode = ( Min( 15, level_prefix ) << suffixLength )
        if( suffixLength > 0 || level_prefix >= 14 ) { level_suffix; levelCode += level_suffix }
        if( level_prefix >= 15 && suffixLength == 0 ) levelCode += 15
        if( level_prefix >= 16 ) levelCode += ( 1 << ( level_prefix - 3 ) ) - 4096
        if( i == TrailingOnes( coeff_token ) && TrailingOnes( coeff_token ) < 3 ) levelCode += 2
        if( levelCode % 2 == 0 ) levelVal[ i ] = ( levelCode + 2 ) >> 1
        else levelVal[ i ] = ( -levelCode - 1 ) >> 1
        if( suffixLength == 0 ) suffixLength = 1
        if( Abs( levelVal[ i ] ) > ( 3 << ( suffixLength - 1 ) ) && suffixLength < 6 ) suffixLength++
      }
    if( TotalCoeff( coeff_token ) < endIdx - startIdx + 1 ) { total_zeros; zerosLeft = total_zeros }
    else zerosLeft = 0
    for( i = 0; i < TotalCoeff( coeff_token ) - 1; i++ ) {
      if( zerosLeft > 0 ) { run_before; runVal[ i ] = run_before } else runVal[ i ] = 0
      zerosLeft = zerosLeft - runVal[ i ]
    }
    runVal[ TotalCoeff( coeff_token ) - 1 ] = zerosLeft
    coeffNum = -1
    for( i = TotalCoeff( coeff_token ) - 1; i >= 0; i-- ) {
      coeffNum += runVal[ i ] + 1;  coeffLevel[ startIdx + coeffNum ] = levelVal[ i ]
    }
  }

  level_suffix's size (9.2.2 step 2): 4 when level_prefix == 14 and suffixLength == 0,
  level_prefix - 3 when level_prefix >= 15, else suffixLength.
  tzVlcIndex = TotalCoeff( coeff_token ) (9.2.3); the 4x4 table is used when
  maxNumCoeff is not 4 or 8, Table 9-9(a) when it is 4, (b) when it is 8.

THE REFUSALS (what a conforming stream cannot hold; each an error here and in
the Cyrius): a codeword in no table; TotalCoeff above maxNumCoeff (9.2.1: and
not 16 when maxNumCoeff is 15); total_zeros above endIdx - startIdx + 1 -
TotalCoeff (a coefficient past the block); run_before above zerosLeft;
level_prefix above 19 (11 + bitDepth, 9.2.2.1's NOTE; the level range below
binds long before); a level outside the 8-bit coefficient range
[-2^15, 2^15 - 1] (8.5.12's "range of integer values from -2^(7 + bitDepth)").

Usage:
  scripts/refs/h264_cavlc_ref.py            the tables' checks, then a summary
  scripts/refs/h264_cavlc_ref.py --emit     the Cyrius table fills for src/h264_cavlc.cyr
  scripts/refs/h264_cavlc_ref.py --answers  known answers for tests/h264_cavlc.tcyr
"""
import os
import random
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SPEC = os.path.join(ROOT, 'build', 'h264-spec', 'h264-202606.txt')


# ---------------------------------------------------------------------------
# Reading tables from the spec text: one cell per line; page footers are a
# '<<<PAGE n>>>' marker, 'Rec. ITU-T H.264 ...' and the printed page number
# (n - 24), in either order, which are skipped exactly (a cell can be '001').
# ---------------------------------------------------------------------------
def spec_lines():
    if not os.path.exists(SPEC):
        sys.exit('h264_cavlc_ref: %s is required (scripts/h264-spec-text.py makes it from the PDF)' % SPEC)
    return open(SPEC, encoding='utf-8').read().split('\n')


def cells_between(lines, start, end, skip_words=()):
    out = []
    page_no = None
    for raw in lines[start:end]:
        t = raw.strip()
        if not t:
            continue
        m = re.match(r'<<<PAGE (\d+)>>>', t)
        if m:
            page_no = str(int(m.group(1)) - 24)
            continue
        if t.startswith('Rec. ITU-T H.264'):
            continue
        if page_no is not None and t == page_no:
            page_no = None
            continue
        if t in skip_words:
            continue
        out.append(t)
    return out


def body_title(lines, title, after=20000):
    return [i for i, l in enumerate(lines) if l.startswith(title) and i > after][0]


def code(cell):
    c = cell.replace(' ', '')
    if c in ('-', '–', 'na'):
        return None
    assert re.fullmatch(r'[01]+', c), cell
    return c


def read_coeff_token(lines):
    start = body_title(lines, 'Table 9-5 – coeff_token mapping')
    end = [i for i, l in enumerate(lines) if i > start and l.startswith('9.2.2')][0]
    hdr = ('TrailingOnes', '( coeff_token )', 'TotalCoeff', '0 <= nC < 2', '2 <= nC < 4', '4 <= nC < 8',
           '8 <= nC', 'nC = = −1', 'nC = = −2', 'Table 9-5 – coeff_token mapping to TotalCoeff( coeff_token ) '
           'and TrailingOnes( coeff_token )')
    cells = cells_between(lines, start, end, hdr)
    cells = [c for c in cells if not c.startswith('Table 9-5')]
    assert len(cells) % 8 == 0, len(cells)
    cols = [[] for _ in range(6)]
    for r in range(0, len(cells), 8):
        t1, tc = int(cells[r]), int(cells[r + 1])
        for k in range(6):
            c = code(cells[r + 2 + k])
            if c is not None:
                cols[k].append((c, t1, tc))
    return cols


def read_rows(lines, title, ncols, keyfn=int, endtitle=None, hdr=()):
    start = body_title(lines, title)
    end = [i for i, l in enumerate(lines) if i > start + 2 and (l.startswith(endtitle) if endtitle else False)][0]
    cells = cells_between(lines, start + 1, end, hdr)
    rows = {}
    for r in range(0, len(cells), ncols + 1):
        rows[keyfn(cells[r])] = [code(c) for c in cells[r + 1:r + 1 + ncols]]
    return rows


def read_total_zeros(lines):
    """{tzVlcIndex: [(code, total_zeros)]} for 4x4, 2x2 and 2x4 blocks."""
    t7 = read_rows(lines, 'Table 9-7 – total_zeros tables for 4x4 blocks with tzVlcIndex 1 to 7', 7,
                   endtitle='Table 9-8', hdr=('total_zeros', 'tzVlcIndex', '1', '2', '3', '4', '5', '6', '7')
                   ) if False else None
    # Table 9-7: header "total_zeros tzVlcIndex 1..7", then rows "tz c1..c7" for tz 0..15
    s = body_title(lines, 'Table 9-7 – total_zeros tables for 4x4 blocks')
    e = body_title(lines, 'Table 9-8 – total_zeros tables for 4x4 blocks')
    c7 = cells_between(lines, s + 1, e)
    assert c7[:9] == ['total_zeros', 'tzVlcIndex', '1', '2', '3', '4', '5', '6', '7'], c7[:9]
    c7 = c7[9:]
    s9 = body_title(lines, 'Table 9-9 – total_zeros tables for chroma DC')
    c8 = cells_between(lines, e + 1, s9)
    assert c8[:10] == ['total_zeros', 'tzVlcIndex', '8', '9', '10', '11', '12', '13', '14', '15'], c8[:10]
    c8 = c8[10:]
    tz4 = {k: [] for k in range(1, 16)}
    for r in range(0, len(c7), 8):
        tz = int(c7[r])
        for k in range(7):
            c = code(c7[r + 1 + k])
            if c is not None:
                tz4[k + 1].append((c, tz))
    for r in range(0, len(c8), 9):
        tz = int(c8[r])
        for k in range(8):
            c = code(c8[r + 1 + k])
            if c is not None:
                tz4[k + 8].append((c, tz))
    # Table 9-9 (a) 2x2: tzVlcIndex 1..3, total_zeros 0..3; (b) 2x4: tzVlcIndex 1..7, total_zeros 0..7
    s10 = body_title(lines, 'Table 9-10 – Tables for run_before')
    c9 = cells_between(lines, s9 + 1, s10)
    a = c9.index('(a) Chroma DC 2x2 block (4:2:0 chroma sampling)')
    b = c9.index('(b) Chroma DC 2x4 block (4:2:2 chroma sampling)')
    ca = c9[a + 1:b]
    assert ca[:5] == ['total_zeros', 'tzVlcIndex', '1', '2', '3'], ca[:5]
    ca = ca[5:]
    tz22 = {k: [] for k in range(1, 4)}
    for r in range(0, len(ca), 4):
        tz = int(ca[r])
        for k in range(3):
            c = code(ca[r + 1 + k])
            if c is not None:
                tz22[k + 1].append((c, tz))
    cb = c9[b + 1:]
    assert cb[:9] == ['total_zeros', 'tzVlcIndex', '1', '2', '3', '4', '5', '6', '7'], cb[:9]
    cb = cb[9:]
    tz24 = {k: [] for k in range(1, 8)}
    for r in range(0, len(cb) - len(cb) % 8, 8):
        tz = int(cb[r])
        for k in range(7):
            c = code(cb[r + 1 + k])
            if c is not None:
                tz24[k + 1].append((c, tz))
    return tz4, tz22, tz24


def read_run_before(lines):
    """{zerosLeft (1..6, 7 = '>6'): [(code, run_before)]}"""
    s = body_title(lines, 'Table 9-10 – Tables for run_before')
    e = [i for i, l in enumerate(lines) if i > s and l.startswith('9.2.4')][0]
    c = cells_between(lines, s + 1, e)
    assert c[:9] == ['run_before', 'zerosLeft', '1', '2', '3', '4', '5', '6', '>6'], c[:9]
    c = c[9:]
    rb = {k: [] for k in range(1, 8)}
    # rows 0..6: the key and a cell per column
    for row in range(7):
        r = row * 8
        assert c[r] == str(row), (row, c[r])
        for k in range(7):
            cc = code(c[r + 1 + k])
            if cc is not None:
                rb[k + 1].append((cc, row))
    # rows 7..14 code only in the '>6' column (every code there 4 bits or longer, so a 1- or 2-character cell is
    # a key); the text layer drops a '-' here and there (row 8 has five), so each row is read as its key and the
    # last cell before the next key
    rest = c[56:]
    keys = [i for i, t in enumerate(rest) if t in [str(v) for v in range(7, 15)] and len(t) <= 2]
    assert [rest[i] for i in keys] == [str(v) for v in range(7, 15)], [rest[i] for i in keys]
    for n, i in enumerate(keys):
        j = keys[n + 1] if n + 1 < len(keys) else len(rest)
        cells = rest[i + 1:j]
        assert all(t in ('-', '–') for t in cells[:-1]), cells
        rb[7].append((code(cells[-1]), 7 + n))
    return rb


def read_cbp_map(lines):
    """Table 9-4(a): codeNum -> (Intra_4x4 / Intra_8x8 cbp, Inter cbp), codeNum 0..47."""
    s = body_title(lines, 'Table 9-4 – Assignment of codeNum')
    c = cells_between(lines, s + 1, s + 400)
    b = c.index('(b) ChromaArrayType is equal to 0 or 3')
    # the (a) part's numbers, its header repeated at a page break dropped
    nums = [int(t) for t in c[:b] if re.fullmatch(r'\d+', t)]
    assert len(nums) == 48 * 3, len(nums)
    out = {}
    for r in range(48):
        k, intra, inter = nums[3 * r:3 * r + 3]
        assert k == r, (k, r)
        out[k] = (intra, inter)
    return out


def read_i_mb_types(lines):
    """Table 7-11: mb_type -> (name, MbPartPredMode, Intra16x16PredMode, cbp chroma, cbp luma)."""
    s = body_title(lines, 'Table 7-11 – Macroblock types for I slices', after=12000)
    hdr = ('mb_type', 'Name of mb_type', 'transform_size_8x8_flag', 'MbPartPredMode', '( mb_type, 0 )',
           'Intra16x16PredMode', 'CodedBlockPatternChroma', 'CodedBlockPatternLuma',
           'Table 7-11 – Macroblock types for I slices')
    c = cells_between(lines, s + 1, s + 300, hdr)
    i = 0
    out = {}
    while len(out) < 26:
        mt = int(c[i])
        name = c[i + 1]
        if name == 'I_NxN':
            out.setdefault(0, ('I_NxN', 'Intra_4x4 / Intra_8x8', None, None, None))
            i += 7
            continue
        if name == 'I_PCM':
            out[mt] = ('I_PCM', None, None, None, None)
            i += 7
            continue
        pm, i16, cc, cl = c[i + 3], int(c[i + 4]), int(c[i + 5]), int(c[i + 6])
        out[mt] = (name, pm, i16, cc, cl)
        i += 7
    return out


# ---------------------------------------------------------------------------
# Checks on what was read: the shapes the spec states, prefix-freeness, Kraft
# sums, and the 7-11 names agreeing with their columns.
# ---------------------------------------------------------------------------
def prefix_free(codes):
    s = sorted(codes)
    return all(not s[k + 1].startswith(s[k]) for k in range(len(s) - 1))


def kraft(codes):
    from fractions import Fraction
    return sum(Fraction(1, 2 ** len(c)) for c in codes)


def check(ct, tz4, tz22, tz24, rb, cbp, mbt):
    names = ['0<=nC<2', '2<=nC<4', '4<=nC<8', '8<=nC', 'nC=-1', 'nC=-2']
    want_n = [62, 62, 62, 62, 14, 30]
    for k in range(6):
        codes = [c for c, _, _ in ct[k]]
        assert len(codes) == want_n[k], (names[k], len(codes))
        assert prefix_free(codes), names[k]
        pairs = {(t1, tc) for _, t1, tc in ct[k]}
        maxtc = {4: 4, 5: 8}.get(k, 16)
        assert pairs == {(t1, tc) for tc in range(maxtc + 1) for t1 in range(min(3, tc) + 1)}, names[k]
    assert all(len(c) == 6 for c, _, _ in ct[3]), '8 <= nC is a 6-bit fixed-length code'
    for k in range(1, 16):
        assert prefix_free([c for c, _ in tz4[k]]), k
        assert sorted(t for _, t in tz4[k]) == list(range(17 - k)), ('tz4', k)

    for k in range(1, 4):
        assert sorted(t for _, t in tz22[k]) == list(range(5 - k)), ('tz22', k)
        assert prefix_free([c for c, _ in tz22[k]]), ('tz22', k)
    for k in range(1, 8):
        assert sorted(t for _, t in tz24[k]) == list(range(9 - k)), ('tz24', k)
        assert prefix_free([c for c, _ in tz24[k]]), ('tz24', k)
    for z in range(1, 8):
        assert prefix_free([c for c, _ in rb[z]]), z
        top = z if z <= 6 else 14
        assert sorted(r for _, r in rb[z]) == list(range(top + 1)), ('run_before', z)
    assert sorted(v[0] for v in cbp.values()) == list(range(48)), 'intra cbp a permutation'
    assert sorted(v[1] for v in cbp.values()) == list(range(48)), 'inter cbp a permutation'
    for mt in range(1, 25):
        name, pm, i16, cc, cl = mbt[mt]
        assert pm == 'Intra_16x16' and name == 'I_16x16_%d_%d_%d' % (i16, cc, cl // 15), (mt, mbt[mt])
        # the closed form drishti uses, checked against every row
        assert i16 == (mt - 1) % 4 and cc == ((mt - 1) // 4) % 3 and cl == (15 if mt >= 13 else 0), mt
    assert mbt[25][0] == 'I_PCM' and mbt[0][0] == 'I_NxN'


# ---------------------------------------------------------------------------
# The decoder, spec-literal. Bits are a '0'/'1' string; position an index.
# ---------------------------------------------------------------------------
class Bits:
    def __init__(self, s):
        self.s = s
        self.p = 0

    def u(self, n):
        if self.p + n > len(self.s):
            raise ValueError('truncated')
        v = int(self.s[self.p:self.p + n], 2) if n else 0
        self.p += n
        return v

    def vlc(self, table):
        """table: [(code, value...)] prefix-free; the matched entry's values."""
        for ent in table:
            c = ent[0]
            if self.s.startswith(c, self.p):
                self.p += len(c)
                return ent[1:]
        if len(self.s) - self.p < 16 and any(c.startswith(self.s[self.p:]) for c, *_ in table):
            raise ValueError('truncated')
        raise ValueError('bad code')


def nc_column(nC):
    if nC == -1:
        return 4
    if nC == -2:
        return 5
    if nC < 2:
        return 0
    if nC < 4:
        return 1
    if nC < 8:
        return 2
    return 3


def residual_block_cavlc(bits, nC, startIdx, endIdx, maxNumCoeff, T):
    """coeffLevel[ 0..maxNumCoeff ), and the elements read; raises ValueError on a refusal."""
    ct, tz4, tz22, tz24, rb = T
    coeffLevel = [0] * maxNumCoeff
    syms = []
    t1, tc = bits.vlc(ct[nc_column(nC)])
    syms.append(('coeff_token', tc * 4 + t1))
    if tc > maxNumCoeff or (maxNumCoeff == 15 and tc == 16):
        raise ValueError('TotalCoeff above maxNumCoeff')
    if tc == 0:
        return coeffLevel, syms
    suffixLength = 1 if (tc > 10 and t1 < 3) else 0
    levelVal = []
    for i in range(tc):
        if i < t1:
            f = bits.u(1)
            syms.append(('trailing_ones_sign_flag', f))
            levelVal.append(1 - 2 * f)
            continue
        level_prefix = 0
        while bits.u(1) == 0:
            level_prefix += 1
            if level_prefix > 19:
                raise ValueError('level_prefix above 11 + bitDepth')
        if level_prefix == 14 and suffixLength == 0:
            size = 4
        elif level_prefix >= 15:
            size = level_prefix - 3
        else:
            size = suffixLength
        level_suffix = bits.u(size) if size > 0 else 0
        levelCode = (min(15, level_prefix) << suffixLength) + level_suffix
        if level_prefix >= 15 and suffixLength == 0:
            levelCode += 15
        if level_prefix >= 16:
            levelCode += (1 << (level_prefix - 3)) - 4096
        if i == t1 and t1 < 3:
            levelCode += 2
        if levelCode % 2 == 0:
            v = (levelCode + 2) >> 1
        else:
            v = (-levelCode - 1) >> 1
        if v < -(1 << 15) or v > (1 << 15) - 1:
            raise ValueError('level outside the 8-bit coefficient range')
        syms.append(('coeff_level', v))
        levelVal.append(v)
        if suffixLength == 0:
            suffixLength = 1
        if abs(v) > (3 << (suffixLength - 1)) and suffixLength < 6:
            suffixLength += 1
    if tc < endIdx - startIdx + 1:
        if maxNumCoeff == 4:
            table = tz22[tc]
        elif maxNumCoeff == 8:
            table = tz24[tc]
        else:
            table = tz4[tc]
        (total_zeros,) = bits.vlc(table)
        syms.append(('total_zeros', total_zeros))
        if total_zeros > (endIdx - startIdx + 1) - tc:
            raise ValueError('total_zeros past the block')
        zerosLeft = total_zeros
    else:
        zerosLeft = 0
    runVal = []
    for i in range(tc - 1):
        if zerosLeft > 0:
            (run,) = bits.vlc(rb[min(zerosLeft, 7)])
            syms.append(('run_before', run))
            if run > zerosLeft:
                raise ValueError('run_before above zerosLeft')
            runVal.append(run)
        else:
            runVal.append(0)
        zerosLeft -= runVal[i]
    runVal.append(zerosLeft)
    coeffNum = -1
    for i in range(tc - 1, -1, -1):
        coeffNum += runVal[i] + 1
        coeffLevel[startIdx + coeffNum] = levelVal[i]
    return coeffLevel, syms


def tables():
    L = spec_lines()
    ct = read_coeff_token(L)
    tz4, tz22, tz24 = read_total_zeros(L)
    rb = read_run_before(L)
    cbp = read_cbp_map(L)
    mbt = read_i_mb_types(L)
    check(ct, tz4, tz22, tz24, rb, cbp, mbt)
    return ct, tz4, tz22, tz24, rb, cbp, mbt


# ---------------------------------------------------------------------------
# --emit: the Cyrius tables. Every VLC table is a list of (code, length, value)
# packed as code | (length << 20) | (value << 32) in one i64, longest last.
# ---------------------------------------------------------------------------
def emit(T):
    """The fill of src/h264_cavlc.cyr's tables: table ids 0..5 coeff_token by column (value TotalCoeff * 4 +
    TrailingOnes), 6..20 total_zeros 4x4 tzVlcIndex 1..15, 21..23 chroma DC 2x2 tzVlcIndex 1..3, 24..30 chroma DC
    2x4 tzVlcIndex 1..7, 31..37 run_before zerosLeft 1..6 and >6; each entry code | (length << 20) | (value << 32)."""
    ct, tz4, tz22, tz24, rb, cbp, mbt = T
    out = []

    def table(tid, label, ents):
        vals = ['%d' % (int(c, 2) | (len(c) << 20) | (v << 32)) for c, v in ents]
        out.append('    h264_cavlc_begin(%d);   # %s: %d codes' % (tid, label, len(vals)))
        for k in range(0, len(vals), 3):
            out.append('    ' + ' '.join('h264_cavlc_put(%s);' % x for x in vals[k:k + 3]))
    for k in range(6):
        table(k, 'coeff_token, nC column %d' % k, [(c, tc * 4 + t1) for c, t1, tc in ct[k]])
    for k in range(1, 16):
        table(5 + k, 'total_zeros 4x4, tzVlcIndex %d' % k, tz4[k])
    for k in range(1, 4):
        table(20 + k, 'total_zeros chroma DC 2x2, tzVlcIndex %d' % k, tz22[k])
    for k in range(1, 8):
        table(23 + k, 'total_zeros chroma DC 2x4, tzVlcIndex %d' % k, tz24[k])
    for z in range(1, 8):
        table(30 + z, 'run_before, zerosLeft %s' % (z if z <= 6 else '>6'), rb[z])
    out.append('    h264_cavlc_end();')
    out.append('    # coded_block_pattern, Table 9-4(a): codeNum 0..47 -> Intra_4x4 / Intra_8x8 | (Inter << 8)')
    vals = ['%d' % (cbp[k][0] | (cbp[k][1] << 8)) for k in range(48)]
    for k in range(0, 48, 4):
        out.append('    ' + ' '.join('h264_cavlc_cbp(%d, %s);' % (k + n, x) for n, x in enumerate(vals[k:k + 4])))
    print('\n'.join(out))


# ---------------------------------------------------------------------------
# --answers: known answers. Random bit strings (and strings biased to zeros,
# which reach the long codes and the level escapes) decoded by the port; each
# answer is the bits, the call's arguments, and the outcome: the error class,
# the bits consumed and the coefficients.
# ---------------------------------------------------------------------------
def answers(T, n=360, seed=0x264CA71C):
    ct, tz4, tz22, tz24, rb, cbp, mbt = T
    rng = random.Random(seed)
    shapes = [(0, 15, 16), (0, 14, 15), (0, 3, 4), (0, 7, 8)]   # 4x4, AC, chroma DC 2x2, 2x4
    print('    # h264_cavlc_ref.py --answers: (hex, nbits, nC, startIdx, endIdx, maxNumCoeff, err, used, '
          'digest, c0, c1, c2, c3)')
    out = 0
    kinds = {}
    while out < n:
        startIdx, endIdx, maxNumCoeff = shapes[out % 4]
        if maxNumCoeff == 4:
            nC = -1
        elif maxNumCoeff == 8:
            nC = -2
        else:
            nC = rng.choice([0, 1, 2, 3, 4, 5, 7, 8, 12, 16])
        nbits = rng.choice([24, 48, 96, 160])
        p0 = rng.choice([0.5, 0.5, 0.8, 0.93])
        s = ''.join('0' if rng.random() < p0 else '1' for _ in range(nbits))
        bits = Bits(s)
        err = 0
        try:
            coeffs, syms = residual_block_cavlc(bits, nC, startIdx, endIdx, maxNumCoeff, T[:5])
        except ValueError as ex:
            err = {'truncated': 1, 'bad code': 2}.get(str(ex), 3)
            coeffs = [0] * maxNumCoeff
        kinds[err] = kinds.get(err, 0) + 1
        used = bits.p if err == 0 else 0
        digest = 0
        for k, c in enumerate(coeffs):
            digest = (digest * 31 + (c & 0xffff) + k) % (1 << 31)
        h = '%0*x' % ((nbits + 3) // 4, int(s, 2))
        print('    kat("%s", %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d);' % (
            h, nbits, nC, startIdx, endIdx, maxNumCoeff, err, used, digest, coeffs[0], coeffs[1],
            coeffs[2] if maxNumCoeff > 2 else 0, coeffs[3] if maxNumCoeff > 3 else 0))
        out += 1
    # STRUCTURED: every level_prefix 0..20 on the first non-trailing-one level, from both starting suffix lengths
    # (TotalCoeff 1: suffixLength 0; TotalCoeff 11 with no trailing ones: 1), then random bits for the rest
    col0 = {(t1, tc): c for c, t1, tc in ct[0]}
    for start_tc in (1, 11):
        for lp in range(21):
            tail = ''.join(rng.choice('01') for _ in range(120))
            s = col0[(0, start_tc)] + '0' * lp + '1' + tail
            nbits = len(s) + (-len(s)) % 8   # whole bytes: the Cyrius reader's length is in bytes
            s = s + '0' * (nbits - len(s))
            bits = Bits(s)
            err = 0
            try:
                coeffs, syms = residual_block_cavlc(bits, 0, 0, 15, 16, T[:5])
            except ValueError as ex:
                err = {'truncated': 1, 'bad code': 2}.get(str(ex), 3)
                coeffs = [0] * 16
            kinds[err] = kinds.get(err, 0) + 1
            used = bits.p if err == 0 else 0
            digest = 0
            for k, c in enumerate(coeffs):
                digest = (digest * 31 + (c & 0xffff) + k) % (1 << 31)
            h = '%0*x' % (nbits // 4, int(s, 2))
            print('    kat("%s", %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d);' % (
                h, nbits, 0, 0, 15, 16, err, used, digest, coeffs[0], coeffs[1], coeffs[2], coeffs[3]))
    # TotalCoeff 16 from every column of nC >= 0, every TrailingOnes: refused in an AC block (maxNumCoeff 15,
    # 9.2.1), decoded in a 4x4 block (16)
    for k in range(4):
        col = {(t1, tc): c for c, t1, tc in ct[k]}
        nc = [0, 2, 4, 8][k]
        for t1 in range(4):
            for (s0, e0, m0) in ((0, 14, 15), (0, 15, 16)):
                tail = ''.join(rng.choice('01') for _ in range(140))
                s = col[(t1, 16)] + tail
                nbits = len(s) + (-len(s)) % 8
                s = s + '0' * (nbits - len(s))
                bits = Bits(s)
                err = 0
                try:
                    coeffs, syms = residual_block_cavlc(bits, nc, s0, e0, m0, T[:5])
                except ValueError as ex:
                    err = {'truncated': 1, 'bad code': 2}.get(str(ex), 3)
                    coeffs = [0] * m0
                kinds[err] = kinds.get(err, 0) + 1
                used = bits.p if err == 0 else 0
                digest = 0
                for q, c in enumerate(coeffs):
                    digest = (digest * 31 + (c & 0xffff) + q) % (1 << 31)
                h = '%0*x' % (nbits // 4, int(s, 2))
                print('    kat("%s", %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d);' % (
                    h, nbits, nc, s0, e0, m0, err, used, digest, coeffs[0], coeffs[1], coeffs[2], coeffs[3]))
    print('    # outcomes: %s' % sorted(kinds.items()), file=sys.stderr)


def main():
    T = tables()
    if '--emit' in sys.argv:
        emit(T)
        return
    if '--answers' in sys.argv:
        answers(T)
        return
    ct, tz4, tz22, tz24, rb, cbp, mbt = T
    print('Table 9-5: %s codes per column' % [len(c) for c in ct])
    print('Table 9-7/9-8: %d codes; 9-9(a) %d; 9-9(b) %d; 9-10 %d' % (
        sum(len(v) for v in tz4.values()), sum(len(v) for v in tz22.values()),
        sum(len(v) for v in tz24.values()), sum(len(v) for v in rb.values())))
    print('Table 9-4(a): 48 rows; Table 7-11: 26 types; every check holds')


if __name__ == '__main__':
    main()
