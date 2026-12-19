#!/usr/bin/env -S python3 -I
"""A whole H.264 intra encoder in Python (0.9.4): the known answers tests/h264_enc.tcyr holds src/h264_enc.cyr's
decisions to, bit for bit.

An encoder's decisions are its own, so no reference decoder can say a wrong one is wrong: a stream coded with the worse
of two modes decodes perfectly. This is the second opinion. It is written from the RULES src/h264_enc.cyr states (its
header: what is weighed, in what order, at what cost), over the spec-literal ports and nothing of drishti's:
  scripts/refs/h264_intra_ref.py   prediction, scaling, the inverse transforms (8.3, 8.5)
  scripts/refs/h264_fwd_ref.py     the forward transforms and the quantiser
  scripts/refs/h264_cavlc_ref.py   the CAVLC tables read from the spec's text (Tables 9-4, 9-5, 9-7 to 9-10)
and the macroblock syntax, the neighbours, nC and the predicted modes transcribed again here (7.3.5, 6.4.11, 9.2.1,
8.3.1.1). Nothing is optimised, and nothing is cut short: every candidate is coded whole and its bits are counted from
its bit string.

THE RULES: J = 256 * D + lambda * R, lambda = Round( 256 * 0.85 * 2^( ( QP - 12 ) / 3 ) ); a candidate replaces the best
only when it costs strictly less. A macroblock is decided in this order:
  1. chroma: intra_chroma_pred_mode 0..3 (0 alone without decide bit 4), R its ue(v) and its residual blocks' bits;
  2. Intra_16x16: Intra16x16PredMode 0..3 (2 alone without decide bit 1), R the whole macroblock's bits;
  3. with decide bit 2, Intra_4x4: each block in turn, modes 0..8, for each mode first no levels at all, then its
     quantised levels when there are any, R the mode's bits (1 or 4) and the block's; then the macroblock's whole R;
  4. I_PCM, R its mb_type (9 bits), the zero bits to the next byte of the slice, and 3072; it wins when it costs strictly
     less, or when nothing above may be coded.
What may not be coded is no candidate: a macroblock of more than 3200 bits (A.3.1), and levels whose decoding leaves
the ranges of 8.5.12 at any step (h264_fwd_ref.py fits). The rounding offset is 21/64.

  --answers   the known answers, as Cyrius calls
  --lambda    the multiplier at every QP
  --fits      12,000 sets of levels around the edge of 8.5.12's ranges: how many are refused, and the answers' digest
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def port(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


dec, fwd, vlc = port('h264_intra_ref'), port('h264_fwd_ref'), port('h264_cavlc_ref')
CT, TZ4, TZ22, TZ24, RB, CBP, MBT = vlc.tables()
CBP_CODE = {CBP[k][0]: k for k in range(48)}   # Table 9-4(a), the Intra_4x4 column
ROUND = 21


def lam(qp):
    return int(256 * 0.85 * 2 ** ((qp - 12) / 3) + 0.5)


# --------------------------------------------------------------------------- bit strings
def ue(k):
    b = bin(k + 1)[2:]
    return '0' * (len(b) - 1) + b


def se(v):
    return ue(2 * v - 1 if v > 0 else -2 * v)


def cavlc(levels, nC, maxNumCoeff):
    """residual_block_cavlc of levels[ 0..maxNumCoeff ) (7.3.5.3.2, 9.2), by searching the spec's tables for each
    element's codeword; the levels by trying each level_prefix of 9.2.2.1 until one gives the level back."""
    nz = [i for i, v in enumerate(levels) if v]
    tc = len(nz)
    seq = [levels[i] for i in reversed(nz)]
    t1 = 0
    while t1 < min(3, tc) and abs(seq[t1]) == 1:
        t1 += 1
    out = next(c for c, a, b in CT[vlc.nc_column(nC)] if (a, b) == (t1, tc))
    if tc == 0:
        return out
    suffixLength = 1 if tc > 10 and t1 < 3 else 0
    for i, v in enumerate(seq):
        if i < t1:
            out += '1' if v < 0 else '0'
            continue
        want = 2 * v - 2 if v > 0 else -2 * v - 1   # levelCode
        for prefix in range(20):
            size = 4 if prefix == 14 and suffixLength == 0 else prefix - 3 if prefix >= 15 else suffixLength
            base = min(15, prefix) << suffixLength
            if prefix >= 15 and suffixLength == 0:
                base += 15
            if prefix >= 16:
                base += (1 << (prefix - 3)) - 4096
            if i == t1 and t1 < 3:
                base += 2
            if base <= want < base + (1 << size):
                out += '0' * prefix + '1' + (format(want - base, '0%db' % size) if size else '')
                break
        else:
            raise ValueError('level %d' % v)
        if suffixLength == 0:
            suffixLength = 1
        if abs(v) > 3 << (suffixLength - 1) and suffixLength < 6:
            suffixLength += 1
    zeros = nz[-1] + 1 - tc
    if tc < maxNumCoeff:
        table = TZ22 if maxNumCoeff == 4 else TZ4
        out += next(c for c, z in table[tc] if z == zeros)
    left = zeros
    for i in range(tc - 1):
        if left > 0:
            run = nz[tc - 1 - i] - nz[tc - 2 - i] - 1
            out += next(c for c, r in RB[min(left, 7)] if r == run)
            left -= run
    return out


# --------------------------------------------------------------------------- the picture
class MB:
    def __init__(self):
        self.kind = None          # '4', '16', 'pcm'
        self.modes = [2] * 16     # Intra4x4PredMode
        self.i16 = 2
        self.cmode = 0
        self.luma = [[0] * 16 for _ in range(16)]
        self.dc = [0] * 16
        self.cdc = [[0] * 4 for _ in range(2)]
        self.cac = [[[0] * 15 for _ in range(4)] for _ in range(2)]
        self.tc = [0] * 16        # TotalCoeff, luma; chroma
        self.ctc = [[0] * 4 for _ in range(2)]
        self.cbpl = 0
        self.cbpc = 0


class Picture:
    def __init__(self, src, wm, hm, qp, decide):
        self.src, self.wm, self.hm, self.qp, self.decide = src, wm, hm, qp, decide
        self.rec = [[[0] * (wm * 16) for _ in range(hm * 16)]] + [[[0] * (wm * 8) for _ in range(hm * 8)] for _ in range(2)]
        self.mbs = []
        self.L = lam(qp)
        self.qpc = dec.QPC_of(qp, 0)

    def nb(self, addr):
        """mbAddrA, B, C, D available to macroblock addr, one slice (6.4.9)."""
        x, y = addr % self.wm, addr // self.wm
        out = {}
        if x > 0:
            out['A'] = addr - 1
        if y > 0:
            out['B'] = addr - self.wm
            if x < self.wm - 1:
                out['C'] = addr - self.wm + 1
            if x > 0:
                out['D'] = addr - self.wm - 1
        return out

    def samples(self, plane, X, Y, pts):
        return {(x, y): self.rec[plane][Y + y][X + x] for x, y in pts}

    def nC(self, addr, cur, plane, blk):
        """9.2.1: plane 0 luma (luma4x4BlkIdx), 1 / 2 chroma (chroma4x4BlkIdx)."""
        size = 16 if plane == 0 else 8
        x, y = dec.luma4x4_xy(blk) if plane == 0 else ((blk % 2) * 4, (blk // 2) * 4)
        near = self.nb(addr)
        n = []
        for dx, dy, who in ((-1, 0, 'A'), (0, -1, 'B')):
            xn, yn = x + dx, y + dy
            mb = cur
            if xn < 0 or yn < 0:
                if who not in near:
                    continue
                mb = self.mbs[near[who]]
                xn, yn = xn % size, yn % size
            if mb.kind == 'pcm':
                n.append(16)
            elif plane == 0:
                n.append(mb.tc[next(b for b in range(16) if dec.luma4x4_xy(b) == (xn // 4 * 4, yn // 4 * 4))])
            else:
                n.append(mb.ctc[plane - 1][yn // 4 * 2 + xn // 4])
        return (n[0] + n[1] + 1) >> 1 if len(n) == 2 else n[0] if n else 0

    def mpm(self, addr, cur, blk):
        """predIntra4x4PredMode (8.3.1.1)."""
        x, y = dec.luma4x4_xy(blk)
        near = self.nb(addr)
        got = []
        for dx, dy, who in ((-1, 0, 'A'), (0, -1, 'B')):
            xn, yn = x + dx, y + dy
            mb = cur
            if xn < 0 or yn < 0:
                if who not in near:
                    return 2
                mb = self.mbs[near[who]]
                xn, yn = xn % 16, yn % 16
            got.append(mb.modes[next(b for b in range(16) if dec.luma4x4_xy(b) == (xn // 4 * 4, yn // 4 * 4))]
                       if mb.kind == '4' else 2)
        return min(got)

    # --------------------------------------------------------- syntax (7.3.5)
    def chroma_bits(self, addr, mb):
        out = ''
        if mb.cbpc:
            for c in range(2):
                out += cavlc(mb.cdc[c], -1, 4)
        mb.ctc = [[0] * 4 for _ in range(2)]
        if mb.cbpc == 2:
            for c in range(2):
                for b in range(4):
                    out += cavlc(mb.cac[c][b], self.nC(addr, mb, 1 + c, b), 15)
                    mb.ctc[c][b] = sum(v != 0 for v in mb.cac[c][b])
        return out

    def mb_bits(self, addr, mb):
        if mb.kind == '16':
            out = ue(1 + mb.i16 + 4 * mb.cbpc + (12 if mb.cbpl else 0)) + ue(mb.cmode)
        else:
            out = ue(0)
            for b in range(16):
                p = self.mpm(addr, mb, b)
                m = mb.modes[b]
                out += '1' if m == p else '0' + format(m if m < p else m - 1, '03b')
            out += ue(mb.cmode) + ue(CBP_CODE[mb.cbpc * 16 + mb.cbpl])
        mb.tc = [0] * 16
        if mb.kind == '16' or mb.cbpl or mb.cbpc:
            out += se(0)   # mb_qp_delta
        if mb.kind == '16':
            out += cavlc(mb.dc, self.nC(addr, mb, 0, 0), 16)
        for b in range(16):
            if mb.cbpl >> (b // 4) & 1:
                lv = mb.luma[b]
                out += cavlc(lv, self.nC(addr, mb, 0, b), len(lv))
                mb.tc[b] = sum(v != 0 for v in lv)
        return out + self.chroma_bits(addr, mb)

    # --------------------------------------------------------- the candidates
    def sse(self, plane, X, Y, pred, r):
        s = 0
        for y in range(4):
            for x in range(4):
                s += (self.src[plane][Y + y][X + x] - dec.Clip1(pred[y][x] + (r[y][x] if r else 0))) ** 2
        return s

    def resid(self, plane, X, Y, pred):
        return [[self.src[plane][Y + y][X + x] - pred[y][x] for x in range(4)] for y in range(4)]

    def chroma(self, addr, mb):
        mx, my = addr % self.wm * 8, addr // self.wm * 8
        near = self.nb(addr)
        av = {g for g, who in (('L', 'A'), ('T', 'B'), ('TL', 'D')) if who in near}
        pts = [(x, -1) for x in range(8) if 'T' in av] + [(-1, y) for y in range(8) if 'L' in av]
        pts += [(-1, -1)] if 'TL' in av else []
        best = None
        for mode in range(4) if self.decide & 4 else (0,):
            d = 0
            cdc, cac, rec = [], [], []
            for c in range(2):
                pred = dec.intra_chroma_pred(mode, self.samples(1 + c, mx, my, pts), av)
                if pred is None:
                    break
                sub = [[row[(b % 2) * 4:(b % 2) * 4 + 4] for row in pred[(b // 2) * 4:(b // 2) * 4 + 4]] for b in range(4)]
                at = [(mx + (b % 2) * 4, my + (b // 2) * 4) for b in range(4)]
                got = [fwd.block4x4(self.resid(1 + c, *at[b], sub[b]), self.qpc, ROUND, True) for b in range(4)]
                ac = [g[0][1:] for g in got]
                w = [g[1] for g in got]
                dc = fwd.chroma_dc([w[:2], w[2:]], self.qpc, ROUND)
                dcc = dec.chroma_dc([dc[:2], dc[2:]], self.qpc)
                for b in range(4):
                    assert fwd.fits([dcc[b // 2][b % 2]] + ac[b], self.qpc, True)   # (h264_fwd_ref.py check_ranges)
                    r = dec.residual4x4([dcc[b // 2][b % 2]] + ac[b], self.qpc, True)
                    d += self.sse(1 + c, *at[b], sub[b], r)
                    rec.append((1 + c, at[b], sub[b], r))
                cdc.append(dc)
                cac.append(ac)
            else:
                mb.cdc, mb.cac, mb.cmode = cdc, cac, mode
                mb.cbpc = 2 if any(any(b) for c in cac for b in c) else 1 if any(any(x) for x in cdc) else 0
                j = 256 * d + self.L * len(ue(mode) + self.chroma_bits(addr, mb))
                if best is None or j < best[0]:
                    best = (j, d, cdc, cac, mode, mb.cbpc, rec)
        _, d, mb.cdc, mb.cac, mb.cmode, mb.cbpc, rec = best
        return d, rec

    def i16(self, addr, mb, mode):
        mx, my = addr % self.wm * 16, addr // self.wm * 16
        near = self.nb(addr)
        av = {g for g, who in (('L', 'A'), ('T', 'B'), ('TL', 'D')) if who in near}
        pts = [(x, -1) for x in range(16) if 'T' in av] + [(-1, y) for y in range(16) if 'L' in av]
        pts += [(-1, -1)] if 'TL' in av else []
        pred = dec.intra16x16_pred(mode, self.samples(0, mx, my, pts), av)
        if pred is None:
            return None
        sub, at, wd = [], [], [[0] * 4 for _ in range(4)]
        for b in range(16):
            x, y = dec.luma4x4_xy(b)
            sub.append([row[x:x + 4] for row in pred[y:y + 4]])
            at.append((mx + x, my + y))
            lv, dc = fwd.block4x4(self.resid(0, *at[b], sub[b]), self.qp, ROUND, True)
            mb.luma[b] = lv[1:]
            wd[y // 4][x // 4] = dc
        mb.kind, mb.i16 = '16', mode
        mb.dc = fwd.luma_dc(wd, self.qp, ROUND)
        mb.cbpl = 15 if any(any(b) for b in mb.luma) else 0
        dcy = dec.luma_dc(dec.inverse_scan4x4(mb.dc), self.qp)
        d, rec = 0, []
        for b in range(16):
            x, y = dec.luma4x4_xy(b)
            if not fwd.fits([dcy[y // 4][x // 4]] + mb.luma[b], self.qp, True):
                return None
            r = dec.residual4x4([dcy[y // 4][x // 4]] + mb.luma[b], self.qp, True)
            d += self.sse(0, *at[b], sub[b], r)
            rec.append((0, at[b], sub[b], r))
        return d, rec

    def put(self, rec):
        for plane, (X, Y), pred, r in rec:
            for y in range(4):
                for x in range(4):
                    self.rec[plane][Y + y][X + x] = dec.Clip1(pred[y][x] + (r[y][x] if r else 0))

    def i4(self, addr, mb):
        mx, my = addr % self.wm * 16, addr // self.wm * 16
        avmb = set(self.nb(addr))
        mb.kind, mb.tc, mb.dc = '4', [0] * 16, [0] * 16
        total, recs = 0, []
        for b in range(16):
            x, y = dec.luma4x4_xy(b)
            at = (mx + x, my + y)
            av = dec.intra4x4_avail(b, avmb)
            pts = []
            for g, ps in (('L', [(-1, k) for k in range(4)]), ('T', [(k, -1) for k in range(4)]), ('TL', [(-1, -1)]),
                          ('TR', [(k, -1) for k in range(4, 8)])):
                pts += ps if g in av else []
            p = self.samples(0, *at, pts)
            nC, mpm = self.nC(addr, mb, 0, b), self.mpm(addr, mb, b)
            best = None
            for mode in range(9):
                pred = dec.intra4x4_pred(mode, p, av)
                if pred is None:
                    continue
                mbits = 1 if mode == mpm else 4
                lv, _ = fwd.block4x4(self.resid(0, *at, pred), self.qp, ROUND, False)
                for cand in ([0] * 16, lv):
                    if cand is lv and (not any(lv) or not fwd.fits(lv, self.qp, False)):
                        continue
                    r = dec.residual4x4(cand, self.qp, False) if any(cand) else None
                    d = self.sse(0, *at, pred, r)
                    j = 256 * d + self.L * (mbits + len(cavlc(cand, nC, 16)))
                    if best is None or j < best[0]:
                        best = (j, d, mode, cand, pred, r)
            _, d, mb.modes[b], mb.luma[b], pred, r = best
            mb.tc[b] = sum(v != 0 for v in mb.luma[b])
            total += d
            recs.append((0, at, pred, r))
            self.put(recs[-1:])
        mb.cbpl = sum(1 << q for q in range(4) if any(mb.tc[4 * q:4 * q + 4]))
        return total, recs

    def code_mb(self, addr, pos):
        """The macroblock's bits, the slice data's bit position (within the RBSP) being pos; its samples into rec."""
        import copy
        mb = MB()
        dcd, crec = self.chroma(addr, mb)
        best = None
        for mode in range(4) if self.decide & 1 else (2,):
            got = self.i16(addr, mb, mode)
            if got is None:
                continue
            bits = self.mb_bits(addr, mb)
            j = 256 * (got[0] + dcd) + self.L * len(bits)
            if len(bits) <= 3200 and (best is None or j < best[0]):
                best = (j, copy.deepcopy(mb), bits, got[1])
        if self.decide & 2:
            mb.luma = [[0] * 16 for _ in range(16)]
            d, rec = self.i4(addr, mb)
            bits = self.mb_bits(addr, mb)
            j = 256 * (d + dcd) + self.L * len(bits)
            if len(bits) <= 3200 and (best is None or j < best[0]):
                best = (j, copy.deepcopy(mb), bits, rec)
        d, pcm, prec = 0, [], []
        for plane, n in ((0, 16), (1, 8), (2, 8)):
            X, Y = addr % self.wm * n, addr // self.wm * n
            for y in range(n):
                for x in range(n):
                    v = self.src[plane][Y + y][X + x]
                    pcm.append(max(v, 1))
                    prec.append((plane, X + x, Y + y, max(v, 1)))
                    d += v == 0
        if best is None or 256 * d + self.L * (9 + -(pos + 9) % 8 + 3072) < best[0]:
            mb = MB()
            mb.kind = 'pcm'
            self.mbs.append(mb)
            for plane, x, y, v in prec:
                self.rec[plane][y][x] = v
            head = ue(25)
            head += '0' * (-(pos + len(head)) % 8)
            return head + ''.join(format(v, '08b') for v in pcm)
        self.mbs.append(best[1])
        self.put(best[3] + crec)
        return best[2]

    def slice_rbsp(self, idr_pic_id):
        """The IDR slice's RBSP: the header h264_enc.cyr's parameter sets ask for (7.3.3), the data, the trailing bits."""
        s = ue(0) + ue(7) + ue(0) + '0000' + ue(idr_pic_id) + '00' + se(self.qp - 26) + ue(0) + se(0) + se(0)
        for addr in range(self.wm * self.hm):
            s += self.code_mb(addr, len(s))
        s += '1'
        s += '0' * (-len(s) % 8)
        return bytes(int(s[i:i + 8], 2) for i in range(0, len(s), 8))


def source(seed, wm, hm, kind):
    """The test's pictures (tests/h264_enc.tcyr fx_source, the same integers): kind 0 ramps and edges with a little
    noise, 1 noise alone, 2 smooth, 3 zeros and noise."""
    x = [seed]

    def rnd():
        x[0] = (x[0] * 1103515245 + 12345) & 0x7fffffff
        return x[0] >> 8
    out = []
    for plane in range(3):
        n = 16 if plane == 0 else 8
        a, b = rnd() % 7 + 1, rnd() % 5 + 1
        e = rnd() % (wm * n)
        rows = []
        for y in range(hm * n):
            row = []
            for px in range(wm * n):
                r = rnd()
                if kind == 1:
                    v = r & 255
                elif kind == 2:
                    v = 60 + ((px * a + y * b) >> 2)
                elif kind == 3:
                    v = 0 if r & 3 else (r >> 3) & 255
                else:
                    v = 40 + px * a + y * b + (90 if px + (y >> 1) > e else 0) + r % 5
                row.append(min(v, 255))
            rows.append(row)
        out.append(rows)
    return out


CASES = [   # seed, kind, wm, hm, QP, decide
    (11, 0, 3, 3, 28, 0), (12, 0, 3, 3, 28, 1), (13, 0, 3, 3, 28, 2), (14, 0, 3, 3, 28, 4), (15, 0, 3, 3, 28, 7),
    (16, 0, 4, 2, 10, 7), (17, 0, 2, 4, 40, 7), (18, 0, 3, 3, 51, 7), (19, 0, 3, 2, 0, 7), (20, 2, 3, 3, 20, 7),
    (21, 2, 3, 3, 36, 7), (22, 1, 2, 2, 30, 7), (23, 1, 3, 2, 17, 7), (24, 1, 2, 2, 4, 1), (25, 3, 2, 2, 8, 7),
    (26, 3, 3, 2, 24, 7), (27, 0, 1, 4, 22, 7), (28, 0, 4, 1, 22, 7), (29, 0, 1, 1, 26, 7), (30, 1, 3, 2, 20, 3),
    (31, 0, 5, 3, 33, 7), (32, 2, 4, 3, 12, 6),
    # pictures where the chroma modes' ue(v) decides: one costed a step wrong changes the stream
    (206, 2, 3, 2, 30, 4), (208, 0, 3, 2, 38, 4), (210, 0, 3, 2, 38, 4), (210, 0, 3, 2, 30, 4),    # where the chroma blocks' neighbour counts do (dropped; the other component's; another block's), and a tie
    (301, 0, 3, 2, 16, 4), (302, 1, 3, 2, 26, 4), (300, 2, 3, 2, 40, 4),
    # each of these shows a fault planted in the encoder that every picture above let through (of 1,200 tried): the
    # rate's chroma counts and lists, the corner sample of a macroblock below the first, the search's early end, the
    # cost of an I_PCM macroblock's zeros
    (2024, 0, 3, 2, 28, 7), (2010, 3, 3, 2, 19, 7), (2039, 1, 3, 2, 22, 6), (2047, 3, 3, 2, 51, 6),
    (2044, 2, 3, 2, 4, 7), (2045, 3, 3, 2, 25, 2), (2108, 0, 3, 2, 28, 7), (2082, 3, 3, 2, 19, 7), (2001, 0, 3, 2, 16, 4),
]


RAW = [   # tests/h264/enc/<name>.yuv (0.9.4's review: pictures built to break a rule), wm, hm, QP, decide
    ('range-32x16-qp51', 2, 1, 51, 7), ('range-32x16-qp50', 2, 1, 50, 7), ('range-32x16-qp50', 2, 1, 50, 0),
    ('range-32x16-qp49', 2, 1, 49, 7), ('range-32x16-qp49', 2, 1, 49, 0), ('range-32x16-qp49', 2, 1, 51, 2),
    ('i4cut-16x16-qp35', 1, 1, 35, 7), ('pcmest-16x16-qp19', 1, 1, 19, 7),
    # macroblocks of just under and just over 3200 bits; Intra_4x4 that only just wins
    ('under3200-16x16-qp0', 1, 1, 0, 7),
    ('over3200-16x16-qp4', 1, 1, 4, 7),
    ('close-16x16-qp16', 1, 1, 16, 7),
    ('close-16x16-qp12', 1, 1, 12, 7),
]


def raw_source(name, wm, hm):
    d = open(os.path.join(HERE, '..', '..', 'tests', 'h264', 'enc', name + '.yuv'), 'rb').read()
    assert len(d) == wm * hm * 384
    out, at = [], 0
    for n in (16, 8, 8):
        out.append([list(d[at + y * wm * n:at + (y + 1) * wm * n]) for y in range(hm * n)])
        at += wm * hm * n * n
    return out


def fits_digest(n=12000):
    """h264_fwd_ref.py's fits over n sets of levels around the edge of the range, QP 41 to 51: how many it refuses, and
    the digest of every answer."""
    x, d, no = 4242, 0, 0

    def rnd():
        nonlocal x
        x = (x * 1103515245 + 12345) & 0x7fffffff
        return x >> 8
    for k in range(n):
        qp, bypass = 41 + k % 11, k // 11 & 1
        amp = 1 + 160 // 2 ** ((qp - 41) // 2) // (1 + k % 5)
        lst = [0] * 16
        for _ in range(1 + rnd() % 6):
            at = rnd() % 16
            lst[at] = rnd() % (2 * amp + 1) - amp
        if bypass:
            lst[0] = rnd() % 70001 - 35000
        ok = fwd.fits(lst, qp, bool(bypass))
        no += not ok
        d = (d * 31 + ok + k) % (1 << 40)
    return no, d


def digest(b):
    d = 0
    for k, v in enumerate(b):
        d = (d * 31 + v + k) % (1 << 40)
    return d


def answers():
    print('    # h264_enc_ref.py --answers: (seed, source kind, macroblocks wide, high, QP, decide) -> the slice RBSP\'s')
    print('    # bytes and digest, the macroblocks coded Intra_16x16, I_NxN, I_PCM')
    for seed, kind, wm, hm, qp, decide in CASES:
        pic = Picture(source(seed, wm, hm, kind), wm, hm, qp, decide)
        b = pic.slice_rbsp(0)
        n = [sum(m.kind == k for m in pic.mbs) for k in ('16', '4', 'pcm')]
        print('    kat(%d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d);' % (seed, kind, wm, hm, qp, decide, len(b), digest(b), *n))
    for name, wm, hm, qp, decide in RAW:
        pic = Picture(raw_source(name, wm, hm), wm, hm, qp, decide)
        b = pic.slice_rbsp(0)
        n = [sum(m.kind == k for m in pic.mbs) for k in ('16', '4', 'pcm')]
        print('    kat_raw("tests/h264/enc/%s.yuv", %d, %d, %d, %d, %d, %d, %d, %d, %d);' % (
            name, wm, hm, qp, decide, len(b), digest(b), *n))


if __name__ == '__main__':
    if '--lambda' in sys.argv:
        print([lam(q) for q in range(52)])
    elif '--fits' in sys.argv:
        print('%d %d' % fits_digest())
    else:
        answers()
