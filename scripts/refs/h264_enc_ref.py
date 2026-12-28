#!/usr/bin/env -S python3 -I
"""A whole H.264 encoder in Python (0.9.4 intra pictures, 0.9.5 P pictures): the known answers tests/h264_enc.tcyr and
tests/h264_enc_p.tcyr hold src/h264_enc.cyr's and src/h264_enc_p.cyr's decisions to, bit for bit.

An encoder's decisions are its own, so no reference decoder can say a wrong one is wrong: a stream coded with the worse
of two modes decodes perfectly. This is the second opinion. It is written from the RULES src/h264_enc.cyr states (its
header: what is weighed, in what order, at what cost), over the spec-literal ports and nothing of drishti's:
  scripts/refs/h264_intra_ref.py   prediction, scaling, the inverse transforms (8.3, 8.5)
  scripts/refs/h264_fwd_ref.py     the forward transforms and the quantiser
  scripts/refs/h264_cavlc_ref.py   the CAVLC tables read from the spec's text (Tables 9-4, 9-5, 9-7 to 9-10)
  scripts/refs/h264_inter_ref.py   the samples between the reference picture's (8.4.2.2)
  scripts/refs/h264_deblock_ref.py the loop filter (8.7): a P picture refers to filtered ones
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

P PICTURES (src/h264_me.cyr, src/h264_enc_p.cyr). Their lambda has 0.68 for 0.85. Their macroblocks are decided in this
order, before 1 to 4 above (whose R is one bit more there: the mb_skip_run of 0 that follows a macroblock that is not
skipped):
  a. P_Skip, R what ue( mb_skip_run ) grows by;
  b. P_L0_16x16, then with decide bit 16 P_L0_L0_16x8, P_L0_L0_8x16 and P_8x8, each partition at the vector and the
     reference searches find. A search minimises 256 * SAD + lambdaME * bits( mvd ), lambdaME =
     Round( 256 * sqrt( 0.68 * 2^( ( QP - 12 ) / 3 ) ) ), over whole samples: the predicted vector rounded, 0, the
     neighbours A, B and C (D without C), and what the last picture had at this macroblock, the next and the one below,
     each rounded and held in the window; then a hexagon ( -2, 0 ) ( -1, -2 ) ( 1, -2 ) ( 2, 0 ) ( 1, 2 ) ( -1, 2 )
     around the best, at most 16 times and until nothing improves; then the eight around it, row by row. Then with SATD
     for SAD: that vector, then rings of eight at two quarter samples and at one, each at most twice and until nothing
     improves. In a hexagon or a ring every point is taken from the centre it began with.
     The window: the macroblock at most 24 samples outside the picture (at the far ends a quarter less), the vector in
     the level's range (A.3.1 k and l; from level 6 on 512 samples across and 128 down, E.2.1's suggestion).
     Every reference held is searched, lambdaME * the bits of its ref_idx_l0 (te(v)) added, the first of the cheapest
     taken. For the second and later references of P_L0_16x16 the first one's vector, times the reference's age in
     pictures, joins what the search starts from. Any other partition's search starts from its prediction, 0 and the
     vector P_L0_16x16 found for that reference. With decide bit 32 each quarter of P_8x8 is, after P_L0_8x8 (whose
     sub_mb_type takes one bit), cut as 8x4, 4x8 and 4x4 from the reference it found, each piece's search starting from
     its prediction, 0 and the 8x8's vector, the least sum of the searches' costs, the sub_mb_type's bits and the
     reference's once taken. P_8x8 is P_8x8ref0 where there are several references and every quarter takes the first.
     What the level does not allow is no candidate: from level 3.1 on more than 16 motion vectors in two macroblocks one
     after another (a macroblock may have what the last one left of 16, and 15 at most, so that the next can be skipped;
     a quarter what leaves one to each quarter after it); up to level 3 a cut quarter that reads more than 576 samples
     of its reference, counted as ( width + 5 + 1 ) * ( height + 5 + 1 ) of the whole samples its pieces span.
     A type's residual: each 4x4 luma block its levels (rounding offset 18/64) or none, by J; each 8x8 quarter coded or not,
     by J with the bits of its blocks; chroma DC and AC, DC alone or nothing, by J with the bits of its blocks (a tie to
     the less coded). Then the macroblock with what was kept, if anything was; then with nothing.

  --answers   the known answers, as Cyrius calls (intra pictures); --p-answers those of P pictures
  --lambda    the multiplier at every QP
  --fits      12,000 sets of levels around the edge of 8.5.12's ranges: how many are refused, and the answers' digest
"""
import concurrent.futures
import copy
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
inter, loop = port('h264_inter_ref'), port('h264_deblock_ref')
CT, TZ4, TZ22, TZ24, RB, CBP, MBT = vlc.tables()
CBP_CODE = {CBP[k][0]: k for k in range(48)}   # Table 9-4(a), the Intra_4x4 column
CBP_INTER = {CBP[k][1]: k for k in range(48)}   # its Inter column
ROUND = 21
ROUND_P = 18


def lam(qp, c=0.85):
    return int(256 * c * 2 ** ((qp - 12) / 3) + 0.5)


def lam_me(qp):
    return int(256 * (0.68 * 2 ** ((qp - 12) / 3)) ** 0.5 + 0.5)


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
        # a P macroblock ('P', 'skip'): mb_type, the reference index of each quarter, the vector of each 4x4 block
        self.mbt = 0
        self.ref = [0] * 4
        self.sub = [0] * 4
        self.mv = [(0, 0)] * 16


class Picture:
    after = 0    # what an Intra macroblock's mb_type and bits gain in a P slice (PPicture)
    itype = 0

    def __init__(self, src, wm, hm, qp, decide, db=(1, 0, 0)):
        self.src, self.wm, self.hm, self.qp, self.decide, self.db = src, wm, hm, qp, decide, db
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
            out = ue(self.itype + 1 + mb.i16 + 4 * mb.cbpc + (12 if mb.cbpl else 0)) + ue(mb.cmode)
        elif mb.kind == 'P':
            out = ue(mb.mbt) + self.mvd_bits(addr, mb) + ue(CBP_INTER[mb.cbpc * 16 + mb.cbpl])
        else:
            out = ue(self.itype)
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
        mb = MB()
        best = self.inter(addr)
        dcd, crec = self.chroma(addr, mb)
        for mode in range(4) if self.decide & 1 else (2,):
            got = self.i16(addr, mb, mode)
            if got is None:
                continue
            bits = self.mb_bits(addr, mb)
            j = 256 * (got[0] + dcd) + self.L * (len(bits) + self.after)
            if len(bits) <= 3200 and (best is None or j < best[0]):
                best = (j, copy.deepcopy(mb), bits, got[1] + crec)
        if self.decide & 2:
            mb.luma = [[0] * 16 for _ in range(16)]
            d, rec = self.i4(addr, mb)
            bits = self.mb_bits(addr, mb)
            j = 256 * (d + dcd) + self.L * (len(bits) + self.after)
            if len(bits) <= 3200 and (best is None or j < best[0]):
                best = (j, copy.deepcopy(mb), bits, rec + crec)
        d, pcm, prec = 0, [], []
        for plane, n in ((0, 16), (1, 8), (2, 8)):
            X, Y = addr % self.wm * n, addr // self.wm * n
            for y in range(n):
                for x in range(n):
                    v = self.src[plane][Y + y][X + x]
                    pcm.append(max(v, 1))
                    prec.append((plane, X + x, Y + y, max(v, 1)))
                    d += v == 0
        pos += len(self.run_bits())
        if best is None or 256 * d + self.L * (9 + -(pos + 9) % 8 + 3072 + self.after) < best[0]:
            mb = MB()
            mb.kind = 'pcm'
            self.mbs.append(mb)
            for plane, x, y, v in prec:
                self.rec[plane][y][x] = v
            head = ue(self.itype + 25)
            head += '0' * (-(pos + len(head)) % 8)
            return self.flush_run() + head + ''.join(format(v, '08b') for v in pcm)
        self.mbs.append(best[1])
        self.put(best[3])
        if best[1].kind == 'skip':
            self.run += 1
            return ''
        return self.flush_run() + best[2]

    # (an I slice's: no mb_skip_run, nothing but Intra)
    def inter(self, addr):
        return None

    def run_bits(self):
        return ''

    def flush_run(self):
        return ''

    def db_bits(self):
        """disable_deblocking_filter_idc and the two offsets (7.3.3), db ( on, slice_alpha_c0_offset_div2, _beta_ )."""
        on, a, b = self.db
        return ue(0) + se(a) + se(b) if on else ue(1)

    def deblocked(self):
        """The picture as the next one refers to it: filtered (8.7)."""
        on, a, b = self.db
        mbs = []
        for m in self.mbs:
            mbs.append(dict(slice=0, idc=1 - on, offA=2 * a, offB=2 * b, qp=self.qp, pcm=m.kind == 'pcm', inter=m.kind in ('P', 'skip'),
                            tc=m.tc, ref=[self.ids[r] if m.kind in ('P', 'skip') else None for r in m.ref], mv=m.mv))
        S = [[row[:] for row in p] for p in self.rec]
        loop.deblock_picture(self.wm, self.hm, S, mbs, 0, 0)
        return S

    ids = [None]

    def slice_rbsp(self, idr_pic_id):
        """The IDR slice's RBSP: the header h264_enc.cyr's parameter sets ask for (7.3.3), the data, the trailing bits."""
        s = ue(0) + ue(7) + ue(0) + '0000' + ue(idr_pic_id) + '00' + se(self.qp - 26) + self.db_bits()
        for addr in range(self.wm * self.hm):
            s += self.code_mb(addr, len(s))
        s += '1'
        s += '0' * (-len(s) % 8)
        return bytes(int(s[i:i + 8], 2) for i in range(0, len(s), 8))


SATD_H = [[1, 1, 1, 1], [1, 1, -1, -1], [1, -1, -1, 1], [1, -1, 1, -1]]   # Hadamard's 4x4 matrix


def satd(a, b, w, h):
    """The magnitudes of H d H over each 4x4 block of the w x h difference d = a - b, summed and halved."""
    total = 0
    for y0 in range(0, h, 4):
        for x0 in range(0, w, 4):
            d = [[a[y0 + i][x0 + j] - b[y0 + i][x0 + j] for j in range(4)] for i in range(4)]
            t = dec.matmul(dec.matmul(SATD_H, d), SATD_H)   # (H is its own transpose)
            total += sum(abs(v) for row in t for v in row)
    return total // 2


class Reference:
    """A reference picture: its filtered samples, and the predictions made from them (8.4.2.2), each worked out once."""
    def __init__(self, planes, wm, hm, ident):
        self.p, self.w, self.h, self.id = planes, wm * 16, hm * 16, ident
        self.luma = {}

    def at(self, x, y, vx, vy, w, h):
        inter.W, inter.H = self.w, self.h
        out = []
        for j in range(h):
            row = []
            for i in range(w):
                k = (x + i + (vx >> 2), y + j + (vy >> 2), vx & 3, vy & 3)
                if k not in self.luma:
                    self.luma[k] = inter.luma_sample(self.p[0], *k)
                row.append(self.luma[k])
            out.append(row)
        return out

    def chroma(self, c, x, y, vx, vy, w, h):
        inter.WC, inter.HC = self.w // 2, self.h // 2
        return [[inter.chroma_sample(self.p[c], x + i, y + j, (vx, vy)) for i in range(w)] for j in range(h)]


# Table A-1's MaxVmvR up to each level, and what A.3.1 l allows across; from level 6 on the 128 and 512 of E.2.1's note
VMAX = [(10, 2048, 64), (20, 2048, 128), (30, 2048, 256), (52, 2048, 512), (62, 512, 128)]


class PPicture(Picture):
    after, itype = 1, 5

    def __init__(self, src, wm, hm, qp, decide, refs, last, level, nref, db=(1, 0, 0)):
        super().__init__(src, wm, hm, qp, decide, db)
        self.refs, self.last, self.run = refs, last, 0   # refs: the newest first; last: the last picture's macroblocks
        self.ids = [r.id for r in refs]
        self.level, self.nref = level, nref
        self.L, self.Lme = lam(qp, 0.68), lam_me(qp)
        self.hmax, self.vmax = next((h, v) for top, h, v in VMAX if level <= top)

    def run_bits(self):
        return ue(self.run)

    def flush_run(self):
        b = ue(self.run)
        self.run = 0
        return b

    # --------------------------------------------------------- motion vector prediction (8.4.1.3, 6.4.11.7, 6.4.12)
    def near_mv(self, addr, cur, done, xN, yN):
        """The partition holding luma location ( xN, yN ): None when not available, else ( refIdxL0, mvL0 ), -1 and 0 for
        one not predicted from list 0. done: the 4x4 blocks of the current macroblock that have their vectors."""
        near = self.nb(addr)
        if yN > 15 or (xN > 15 and yN >= 0):
            return None
        who = ('D' if yN < 0 else 'A') if xN < 0 else 'C' if xN > 15 else 'B' if yN < 0 else None
        if who is None:
            mb = cur
        elif who in near:
            mb = self.mbs[near[who]]
        else:
            return None
        blk = next(b for b in range(16) if dec.luma4x4_xy(b) == (xN % 16 // 4 * 4, yN % 16 // 4 * 4))
        if who is None and blk not in done:
            return None
        if mb.kind not in ('P', 'skip'):
            return -1, (0, 0)
        return mb.ref[blk // 4], mb.mv[blk]

    def mvp(self, addr, cur, done, x, y, w, shape, part, ref):
        """mvpL0 of the partition at ( x, y ), predPartWidth w, its reference index ref (8.4.1.3)."""
        A, B, C = (self.near_mv(addr, cur, done, *at) for at in ((x - 1, y), (x, y - 1), (x + w, y - 1)))
        if C is None:
            C = self.near_mv(addr, cur, done, x - 1, y - 1)
        got = {n: v if v is not None else (-1, (0, 0)) for n, v in (('A', A), ('B', B), ('C', C))}
        for name in {('16x8', 0): 'B', ('16x8', 1): 'A', ('8x16', 0): 'A', ('8x16', 1): 'C'}.get((shape, part), ''):
            if got[name][0] == ref:   # (8-203 - 8-206)
                return got[name][1]
        if B is None and C is None and A is not None:   # 8.4.1.3.1, (8-207 - 8-210)
            got['B'] = got['C'] = got['A']
        same = [n for n in 'ABC' if got[n][0] == ref]
        if len(same) == 1:   # (8-211)
            return got[same[0]][1]
        return tuple(sorted(got[n][1][k] for n in 'ABC')[1] for k in (0, 1))   # (8-212), (8-213)

    def skip_mv(self, addr, cur):
        """8.4.1.1."""
        A, B = self.near_mv(addr, cur, (), -1, 0), self.near_mv(addr, cur, (), 0, -1)
        if A is None or B is None or A == (0, (0, 0)) or B == (0, (0, 0)):
            return 0, 0
        return self.mvp(addr, cur, (), 0, 0, 16, None, 0, 0)

    def te(self, ref):
        """ref_idx_l0 (9.1): nothing with one reference, the bit inverted with two, else ue(v)."""
        return '' if len(self.refs) == 1 else '10'[ref] if len(self.refs) == 2 else ue(ref)

    @staticmethod
    def cut(sub):
        """The sub-macroblock partitions of Table 7-17: ( x, y, width, height ) in the 8x8 quarter."""
        return [[(0, 0, 8, 8)], [(0, 0, 8, 4), (0, 4, 8, 4)], [(0, 0, 4, 8), (4, 0, 4, 8)],
                [(0, 0, 4, 4), (4, 0, 4, 4), (0, 4, 4, 4), (4, 4, 4, 4)]][sub]

    def partitions(self, mb):
        """( x, y, width, height, shape, mbPartIdx ) of each partition in decoding order."""
        if mb.mbt < 3:
            return [[(0, 0, 16, 16, None, 0)], [(0, 0, 16, 8, '16x8', 0), (0, 8, 16, 8, '16x8', 1)],
                    [(0, 0, 8, 16, '8x16', 0), (8, 0, 8, 16, '8x16', 1)]][mb.mbt]
        return [(q % 2 * 8 + x, q // 2 * 8 + y, w, h, None, 0) for q in range(4) for x, y, w, h in self.cut(mb.sub[q])]

    @staticmethod
    def blocks(x, y, w, h):
        return [b for b in range(16) if x <= dec.luma4x4_xy(b)[0] < x + w and y <= dec.luma4x4_xy(b)[1] < y + h]

    def mvd_bits(self, addr, mb):
        """mb_pred( ) (7.3.5.1) or sub_mb_pred( ) (7.3.5.2)."""
        out = ''
        if mb.mbt < 3:
            out += ''.join(self.te(mb.ref[self.blocks(x, y, 4, 4)[0] // 4]) for x, y, *_ in self.partitions(mb))
        else:
            out += ''.join(ue(t) for t in mb.sub)
            out += ''.join(self.te(r) for r in mb.ref) if mb.mbt == 3 else ''
        done = []
        for x, y, w, h, shape, part in self.partitions(mb):
            b = self.blocks(x, y, w, h)
            px, py = self.mvp(addr, mb, done, x, y, w, shape, part, mb.ref[b[0] // 4])
            out += se(mb.mv[b[0]][0] - px) + se(mb.mv[b[0]][1] - py)
            done = done + b
        return out

    # --------------------------------------------------------- the search
    def search(self, addr, ref, x, y, w, h, pred, hints):
        mx, my = addr % self.wm * 16, addr // self.wm * 16
        src = [row[mx + x:mx + x + w] for row in self.src[0][my + y:my + y + h]]
        W, H = self.wm * 16, self.hm * 16
        lo = (max(-4 * self.hmax, -4 * (mx + 24)), max(-4 * self.vmax, -4 * (my + 24)))
        hi = (min(4 * self.hmax - 1, 4 * (W - 16 - mx + 24) - 1), min(4 * self.vmax - 1, 4 * (H - 16 - my + 24) - 1))
        best = [None, None]

        def weigh(v, dist):
            if not all(lo[k] <= v[k] <= hi[k] for k in (0, 1)):
                return False
            j = 256 * dist(src, ref.at(mx + x, my + y, v[0], v[1], w, h), w, h)
            j += self.Lme * len(se(v[0] - pred[0]) + se(v[1] - pred[1]))
            if best[0] is None or j < best[0]:
                best[:] = [j, v]
                return True
            return False

        def sad(a, b, w, h):
            return sum(abs(a[i][j] - b[i][j]) for i in range(h) for j in range(w))

        def around(points, dist):
            c = best[1]
            return any([weigh((c[0] + dx, c[1] + dy), dist) for dx, dy in points])
        for v in [pred, (0, 0)] + hints:
            r = tuple(min(max((v[k] + 2) // 4, -(-lo[k] // 4)), hi[k] // 4) * 4 for k in (0, 1))
            weigh(r, sad)
        for _ in range(16):
            if not around([(-8, 0), (-4, -8), (4, -8), (8, 0), (4, 8), (-4, 8)], sad):
                break
        ring = [(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dx, dy) != (0, 0)]
        around([(4 * dx, 4 * dy) for dx, dy in ring], sad)
        v = best[1]
        best[0] = None
        weigh(v, satd)
        for step in (2, 1):
            for _ in range(2):
                if not around([(step * dx, step * dy) for dx, dy in ring], satd):
                    break
        return best

    # --------------------------------------------------------- the candidates
    def predict(self, addr, mb):
        """The macroblock's predictions of each 4x4 block, luma in luma4x4BlkIdx order, then Cb's and Cr's four."""
        mx, my = addr % self.wm * 16, addr // self.wm * 16
        out = []
        for b in range(16):
            x, y = dec.luma4x4_xy(b)
            r = self.refs[mb.ref[b // 4]]
            out.append((0, (mx + x, my + y), r.at(mx + x, my + y, *mb.mv[b], 4, 4)))
        for c in (1, 2):
            for q in range(4):
                x, y = mx // 2 + q % 2 * 4, my // 2 + q // 2 * 4
                rows = [[0] * 4 for _ in range(4)]
                for k in range(4):   # (each 4x4 luma block's 2x2 chroma samples by its own vector)
                    dx, dy = k % 2 * 2, k // 2 * 2
                    got = self.refs[mb.ref[q]].chroma(c, x + dx, y + dy, *mb.mv[4 * q + k], 2, 2)
                    for j in range(2):
                        rows[dy + j][dx:dx + 2] = got[j]
                out.append((c, (x, y), rows))
        return out

    def inter(self, addr):
        best = None
        mb = MB()
        mb.kind = 'skip'
        mb.mv = [self.skip_mv(addr, mb)] * 16
        pred = self.predict(addr, mb)
        d = sum(self.sse(c, *at, p, None) for c, at, p in pred)
        j = 256 * d + self.L * (len(ue(self.run + 1)) - len(ue(self.run)))
        best = (j, mb, '', [(c, at, p, None) for c, at, p in pred])
        hints = []
        mb = MB()
        C = self.near_mv(addr, mb, (), 16, -1)
        for got in (self.near_mv(addr, mb, (), -1, 0), self.near_mv(addr, mb, (), 0, -1),
                    C if C is not None else self.near_mv(addr, mb, (), -1, -1)):
            if got is not None and got[0] >= 0:
                hints.append(got[1])
        for a in (addr, addr + 1 if (addr + 1) % self.wm else None, addr + self.wm):
            if a is not None and a < self.wm * self.hm and self.last[a].kind in ('P', 'skip'):
                hints.append(self.last[a].mv[0])
        before = self.vectors(self.mbs[-1] if self.mbs else self.last[-1])
        budget = 16 if self.level < 31 else min(15, 16 - before)
        whole = []    # P_L0_16x16's vector from each reference
        for mbt in range(4) if self.decide & 16 else (0,):
            if budget < (1, 2, 2, 4)[mbt]:
                continue
            mb = MB()
            mb.kind, mb.mbt, mb.mv = 'P', mbt, [(0, 0)] * 16
            done = []
            if mbt < 3:
                for x, y, w, h, shape, part in self.partitions(mb):
                    self.best_ref(addr, mb, done, x, y, w, h, shape, part, hints, whole)
                    done = done + self.blocks(x, y, w, h)
            else:
                for q in range(4):
                    others = sum(len(self.cut(t)) for t in mb.sub[:q]) + 3 - q
                    self.quarter(addr, mb, done, q, budget - others, whole)
                    done = done + self.blocks(q % 2 * 8, q // 2 * 8, 8, 8)
                if len(self.refs) > 1 and mb.ref == [0] * 4:
                    mb.mbt = 4
            best = self.weigh(addr, mb, best)
        return best

    @staticmethod
    def vectors(mb):
        """MvCnt (8.4.1)."""
        if mb.kind not in ('P', 'skip'):
            return 0
        return 1 if mb.kind == 'skip' else (1, 2, 2)[mb.mbt] if mb.mbt < 3 else sum((1, 2, 2, 4)[t] for t in mb.sub)

    def put_mv(self, mb, x, y, w, h, ref, mv):
        mb.mv = list(mb.mv)
        for b in self.blocks(x, y, w, h):
            mb.mv[b], mb.ref[b // 4] = mv, ref

    def best_ref(self, addr, mb, done, x, y, w, h, shape, part, hints, whole):
        """A partition's vector and reference; its cost."""
        best = None
        for r, ref in enumerate(self.refs):
            if (w, h) == (16, 16):
                start = hints + ([(whole[0][0] * (r + 1), whole[0][1] * (r + 1))] if r else [])
            else:
                start = [whole[r]]
            p = self.mvp(addr, mb, done, x, y, w, shape, part, r)
            j, v = self.search(addr, ref, x, y, w, h, p, start)
            j += self.Lme * len(self.te(r))
            if (w, h) == (16, 16):
                whole.append(v)
            if best is None or j < best[0]:
                best = (j, r, v)
        self.put_mv(mb, x, y, w, h, best[1], best[2])
        return best[0]

    def quarter(self, addr, mb, done, q, most, whole):
        x0, y0 = q % 2 * 8, q // 2 * 8
        j = self.best_ref(addr, mb, done, x0, y0, 8, 8, None, 0, None, whole) + self.Lme * len(ue(0))
        ref, v8 = mb.ref[q], mb.mv[4 * q]
        best = (j, 0, mb.mv[4 * q:4 * q + 4])
        for sub in (1, 2, 3) if self.decide & 32 else ():
            if len(self.cut(sub)) > most:
                continue
            j, now, xs, ys = self.Lme * len(ue(sub) + self.te(ref)), list(done), [], []
            for x, y, w, h in self.cut(sub):
                p = self.mvp(addr, mb, now, x0 + x, y0 + y, w, None, 0, ref)
                jp, v = self.search(addr, self.refs[ref], x0 + x, y0 + y, w, h, p, [v8])
                self.put_mv(mb, x0 + x, y0 + y, w, h, ref, v)
                now += self.blocks(x0 + x, y0 + y, w, h)
                j += jp
                xs += [x + (v[0] >> 2), x + w - 1 + (v[0] >> 2)]
                ys += [y + (v[1] >> 2), y + h - 1 + (v[1] >> 2)]
            reads = (max(xs) - min(xs) + 6) * (max(ys) - min(ys) + 6)
            if j < best[0] and (self.level > 30 or reads <= 576):
                best = (j, sub, mb.mv[4 * q:4 * q + 4])
        mb.sub[q] = best[1]
        mb.mv[4 * q:4 * q + 4] = best[2]

    def weigh(self, addr, mb, best):
        """The macroblock with its motion set: its residual decided, then nothing coded."""
        pred = self.predict(addr, mb)
        bare = [self.sse(c, *at, p, None) for c, at, p in pred]
        kept = [None] * 24
        total = 0
        mb.tc, mb.cbpl = [0] * 16, 0
        for q in range(4):
            dq = bq = 0
            for b in range(4 * q, 4 * q + 4):
                _, at, p = pred[b]
                nC = self.nC(addr, mb, 0, b)
                lv, _ = fwd.block4x4(self.resid(0, *at, p), self.qp, ROUND_P, False)
                d, bits, got = bare[b], len(cavlc([0] * 16, nC, 16)), None
                if any(lv) and fwd.fits(lv, self.qp, False):
                    r = dec.residual4x4(lv, self.qp, False)
                    dr, br = self.sse(0, *at, p, r), len(cavlc(lv, nC, 16))
                    if 256 * dr + self.L * br < 256 * d + self.L * bits:
                        d, bits, got = dr, br, r
                mb.luma[b] = lv if got else [0] * 16
                mb.tc[b] = sum(v != 0 for v in mb.luma[b])
                kept[b] = got
                dq += d
                bq += bits
            d0 = sum(bare[4 * q:4 * q + 4])
            if any(mb.tc[4 * q:4 * q + 4]) and 256 * dq + self.L * bq < 256 * d0:
                mb.cbpl |= 1 << q
            else:
                dq = d0
                for b in range(4 * q, 4 * q + 4):
                    mb.luma[b], mb.tc[b], kept[b] = [0] * 16, 0, None
            total += dq
        dchroma = self.chroma_residual(addr, mb, pred[16:], bare[16:], kept)
        if mb.cbpl or mb.cbpc:
            bits = self.mb_bits(addr, mb)
            j = 256 * (total + dchroma) + self.L * (len(bits) + 1)
            if len(bits) <= 3200 and j < best[0]:
                best = (j, copy.deepcopy(mb), bits, [(c, at, p, r) for (c, at, p), r in zip(pred, kept)])
        mb = copy.deepcopy(mb)
        mb.cbpl = mb.cbpc = 0
        mb.luma, mb.tc = [[0] * 16 for _ in range(16)], [0] * 16
        mb.cdc, mb.cac = [[0] * 4 for _ in range(2)], [[[0] * 15 for _ in range(4)] for _ in range(2)]
        bits = self.mb_bits(addr, mb)
        j = 256 * sum(bare) + self.L * (len(bits) + 1)
        if j < best[0]:
            best = (j, mb, bits, [(c, at, p, None) for c, at, p in pred])
        return best

    def chroma_residual(self, addr, mb, pred, bare, kept):
        levels = []
        for c in range(2):
            got = [fwd.block4x4(self.resid(1 + c, *pred[4 * c + b][1], pred[4 * c + b][2]), self.qpc, ROUND_P, True)
                   for b in range(4)]
            w = [g[1] for g in got]
            levels.append((fwd.chroma_dc([w[:2], w[2:]], self.qpc, ROUND_P), [g[0][1:] for g in got]))
        none = [0] * 15
        best = (256 * sum(bare), 0, sum(bare), [None] * 8)
        for cc in (1, 2):
            if not any(any(dc) if cc == 1 else any(any(a) for a in ac) for dc, ac in levels):
                continue
            mb.cbpc = cc
            mb.cdc = [dc for dc, _ in levels]
            mb.cac = [ac if cc == 2 else [none] * 4 for _, ac in levels]
            d, rs = 0, []
            for c in range(2):
                dcc = dec.chroma_dc([mb.cdc[c][:2], mb.cdc[c][2:]], self.qpc)
                for b in range(4):
                    r = dec.residual4x4([dcc[b // 2][b % 2]] + mb.cac[c][b], self.qpc, True)
                    d += self.sse(1 + c, *pred[4 * c + b][1], pred[4 * c + b][2], r)
                    rs.append(r)
            j = 256 * d + self.L * len(self.chroma_bits(addr, mb))
            if j < best[0]:
                best = (j, cc, d, rs)
        _, mb.cbpc, d, rs = best
        if mb.cbpc == 0:
            mb.cdc = [[0] * 4 for _ in range(2)]
        if mb.cbpc < 2:
            mb.cac = [[none] * 4 for _ in range(2)]
        kept[16:] = rs
        return d

    def slice_rbsp(self, frame_num):
        """A P picture's slice: nal_ref_idc 2, every reference held in its list as it comes, the sliding window."""
        n = len(self.refs)   # (num_ref_idx_active_override_flag where that is fewer than the PPS says)
        s = ue(0) + ue(5) + ue(0) + format(frame_num, '04b') + ('0' if n == self.nref else '1' + ue(n - 1)) + '0' + '0'
        s += se(self.qp - 26) + self.db_bits()
        for addr in range(self.wm * self.hm):
            s += self.code_mb(addr, len(s))
        if self.run:
            s += self.flush_run()
        s += '1'
        s += '0' * (-len(s) % 8)
        return bytes(int(s[i:i + 8], 2) for i in range(0, len(s), 8))


def encode(srcs, wm, hm, qps, decide, level, keyint=0, nref=1, force=0, db=(1, 0, 0)):
    """The pictures one after another: the first an IDR picture, so is every keyint-th after one, and number force (0: none);
    the others P pictures of the nref pictures before them, back to the last IDR one. ( the slices' RBSPs, the Picture
    of each )."""
    out, pics, refs, keys, fnum = [], [], [], 0, 0
    for k, src in enumerate(srcs):
        if k == 0 or (keyint and since >= keyint) or (force and k == force):
            pic, fnum, since, refs = Picture(src, wm, hm, qps[k], decide, db), 0, 0, []
            out.append(pic.slice_rbsp(keys % 2))
            keys += 1
        else:
            fnum += 1
            pic = PPicture(src, wm, hm, qps[k], decide, refs, pics[-1].mbs, level, nref, db)
            out.append(pic.slice_rbsp(fnum % 16))
        since += 1
        pics.append(pic)
        refs = ([Reference(pic.deblocked(), wm, hm, k)] + refs)[:nref]
    return out, pics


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


def moving(seed, wm, hm, kind, n, vx, vy, split):
    """n pictures of a source( ) four macroblocks larger each way, seen through a window that starts 32 samples in and
    moves by ( vx, vy ) half samples a picture (tests/h264_enc_p.tcyr fx_moving, the same integers); chroma by as many
    half samples of its own, rounded down to whole ones after the luma's. A half sample across is the mean of two.
    split: which luma samples move the other way, ( -vx, -vy ): 1 every other 8 rows, 2 every other 8 columns, 3 a
    checkerboard of 8x8, 4 of 4x4; 0 none."""
    big = source(seed, wm + 4, hm + 4, kind)
    out = []
    for k in range(n):
        pic = []
        for p in range(3):
            s = 8 if p else 16
            rows = []
            for y in range(hm * s):
                row = []
                for x in range(wm * s):
                    lx, ly = x * 16 // s, y * 16 // s
                    other = (0, ly >> 3, lx >> 3, (lx ^ ly) >> 3, (lx ^ ly) >> 2)[split] & 1
                    mx, my = (-vx * k, -vy * k) if other else (vx * k, vy * k)
                    ox, oy = 32 + (mx >> 1), 32 + (my >> 1)
                    if p:
                        ox, oy = ox >> 1, oy >> 1
                    row.append((big[p][y + oy][x + ox] + big[p][y + oy][x + ox + (mx & 1)] + 1) >> 1)
                rows.append(row)
            pic.append(rows)
        out.append(pic)
    return out


def cropped(pics, w, h):
    """The pictures with only their first w x h luma samples their own, the last column and row repeated past them."""
    return [[[[p[min(y, h // s - 1)][min(x, w // s - 1)] for x in range(len(p[0]))] for y in range(len(p))]
             for s, p in zip((1, 2, 2), pic)] for pic in pics]


def level_of(wm, hm, fps, nref):
    """Table A-1's lowest level for wm x hm macroblocks at fps pictures a second, nref of them held: the small ones, and
    level 6, the first that has more than 172 a second."""
    if fps > 172:
        return 60
    return next(idc for idc, mbps, fs, dpb in ((10, 1485, 99, 396), (11, 3000, 396, 900), (12, 6000, 396, 2376),
                                               (13, 11880, 396, 2376), (21, 19800, 792, 4752),
                                               (22, 20250, 1620, 8100), (30, 40500, 1620, 8100),
                                               (31, 108000, 3600, 18000))
                if wm * hm <= fs and max(wm, hm) ** 2 <= 8 * fs and wm * hm * fps <= mbps and nref * wm * hm <= dpb)


P_CASES = [   # seed, kind, wm, hm, pictures, motion in half samples, split, QP, decide, key interval, references, rate
    # motion alone, then each more the encoder may decide
    (711, 0, 3, 3, 3, 12, 12, 0, 22, 8, 0, 1, 30), (719, 0, 3, 2, 18, 1, 0, 0, 36, 8, 0, 1, 30),
    (701, 0, 3, 2, 3, 3, -1, 0, 28, 15, 0, 1, 30), (702, 2, 4, 3, 3, 5, 4, 0, 24, 15, 0, 1, 30),
    (706, 1, 3, 1, 3, 1, 0, 0, 12, 15, 0, 1, 30), (714, 1, 2, 2, 2, 2, 0, 0, 0, 15, 0, 1, 30),
    (713, 0, 2, 2, 3, 6, -2, 0, 51, 15, 0, 1, 30), (712, 3, 2, 2, 3, -3, -3, 0, 4, 15, 0, 1, 30),
    (715, 2, 4, 2, 4, 17, -8, 0, 32, 15, 3, 1, 30), (717, 0, 5, 2, 2, 28, 3, 0, 27, 15, 0, 1, 30),
    (718, 2, 3, 3, 3, -30, 30, 0, 16, 15, 0, 1, 30), (721, 1, 2, 2, 3, 0, 0, 0, 24, 10, 0, 1, 30),
    # partitions: the halves, the quarters, the quarters cut
    (731, 0, 3, 2, 3, 6, 2, 1, 26, 24, 0, 1, 30), (732, 0, 3, 2, 3, 4, -6, 2, 26, 31, 0, 1, 30),
    (733, 0, 3, 3, 3, 8, 4, 3, 22, 31, 0, 1, 30), (734, 1, 2, 2, 3, 6, 2, 3, 30, 31, 0, 1, 30),
    (735, 1, 3, 2, 3, 2, 2, 4, 26, 63, 0, 1, 30), (736, 1, 3, 2, 3, 12, -8, 4, 20, 63, 0, 1, 30),
    (737, 0, 3, 3, 3, 4, 6, 4, 16, 63, 0, 1, 30), (738, 2, 4, 2, 3, 10, 10, 3, 18, 63, 0, 1, 30),
    (739, 3, 3, 2, 3, 6, -4, 1, 34, 63, 0, 1, 30), (740, 3, 2, 3, 3, -5, 7, 2, 28, 56, 0, 1, 30),
    (741, 1, 3, 2, 3, 24, 20, 4, 24, 63, 0, 1, 30), (742, 1, 2, 2, 2, 30, -30, 4, 14, 63, 0, 1, 30),
    # several references: more held than there are yet, key frames between
    (751, 0, 3, 2, 5, 3, 3, 0, 28, 63, 0, 2, 30), (752, 1, 2, 2, 5, 2, 6, 3, 30, 63, 0, 3, 30),
    (753, 2, 3, 3, 4, 5, -5, 1, 20, 31, 0, 3, 30), (754, 1, 3, 1, 10, 1, 1, 4, 32, 63, 4, 2, 30),
    (755, 3, 2, 2, 10, 1, -1, 2, 26, 63, 0, 8, 30), (756, 0, 2, 2, 6, 0, 0, 0, 24, 63, 0, 4, 30),
    (757, 1, 2, 3, 4, 4, 4, 3, 36, 15, 0, 2, 30),
    # level 6: two macroblocks hold 16 vectors at most (from level 3.1 on, Table A-1)
    (761, 1, 4, 2, 3, 6, 4, 4, 18, 63, 0, 1, 200), (762, 1, 3, 3, 3, 8, -4, 4, 24, 63, 0, 2, 200),
    (763, 1, 4, 2, 3, 2, 4, 3, 22, 31, 0, 1, 200), (764, 0, 3, 3, 4, 6, 2, 4, 12, 63, 0, 1, 173),
    # each of these shows a fault planted in the encoder that every sequence above let through (of 3,500 tried)
    (21304, 2, 1, 2, 2, 2, 1, 3, 3, 63, 2, 3, 30),
    (5516, 1, 4, 3, 3, -4, -11, 3, 48, 63, 0, 3, 200), (5676, 3, 2, 2, 3, 0, 6, 3, 50, 63, 0, 1, 30),
    (5137, 1, 2, 2, 2, -4, -3, 2, 26, 63, 0, 2, 200), (5823, 2, 1, 2, 4, 0, -1, 1, 0, 63, 0, 1, 30),
    (5226, 3, 4, 2, 4, -2, -8, 1, 47, 63, 0, 1, 200), (5638, 2, 1, 2, 3, -8, -10, 3, 10, 63, 0, 2, 30),
    (5871, 3, 2, 3, 4, -3, 1, 1, 29, 63, 0, 3, 200), (5057, 2, 3, 3, 3, 1, -2, 3, 11, 61, 0, 3, 30),
    (5626, 2, 3, 3, 3, -4, -3, 2, 30, 63, 0, 1, 30), (5603, 0, 3, 2, 3, -10, 12, 1, 1, 63, 0, 3, 30),
    (5738, 3, 4, 2, 3, 3, -1, 0, 15, 63, 0, 3, 200), (5612, 3, 2, 1, 4, 2, -2, 2, 50, 63, 2, 3, 30),
    (5447, 2, 2, 3, 3, 10, 8, 3, 22, 63, 0, 3, 30), (5742, 3, 4, 2, 4, 2, 2, 4, 49, 63, 0, 2, 30),
]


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
    # an Intra_4x4 macroblock of 3215 bits that would cost less than I_PCM (0.9.8's audit: many samples of 0, which
    # I_PCM codes as 1)
    ('over3200-i4-16x16-qp6', 1, 1, 6, 7),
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


KINDS = (('16', 0), ('4', 0), ('pcm', 0), ('skip', 0), ('P', 0), ('P', 1), ('P', 2), ('P', 3))   # h264_encoder_mbs's


def p_answer(c):
    """One case: the slices' bytes and digest, and the P pictures' macroblocks by kind."""
    seed, kind, wm, hm, n, vx, vy, split, qp, decide, keyint, nref, fps = c
    srcs = moving(seed, wm, hm, kind, n, vx, vy, split)
    rb, pics = encode(srcs, wm, hm, [qp] * n, decide, level_of(wm, hm, fps, nref), keyint, nref)
    mbs = [m for p in pics if isinstance(p, PPicture) for m in p.mbs]
    kinds = [sum((m.kind, min(m.mbt, 3) if m.kind == 'P' else 0) == k for m in mbs) for k in KINDS]
    return sum(map(len, rb)), digest_of(rb), kinds


P_MORE = [   # seed, kind, w, h (samples), pictures, motion in half samples, split, QP and its step a picture (modulo
    # 52), decide, key interval, forced key frame, references, rate, the loop filter's on, alpha, beta
    # key frames forced, alone and between an interval's; then what shows the faults 0.9.5's review found no test for, and
    # more of meaning rather than of a token: a limit not kept, or not across pictures, a lambda left at the last key
    # frame's, settings dropped in P pictures, references not searched
    (801, 0, 48, 32, 6, 3, 1, 1, 24, 0, 63, 0, 2, 3, 30, 1, 0, 0),
    (802, 1, 32, 32, 7, 2, -2, 3, 28, 5, 63, 3, 2, 2, 30, 1, 2, -1),
    (803, 2, 34, 18, 5, 4, 3, 2, 30, 50, 31, 0, 1, 8, 30, 0, 0, 0),
    (804, 3, 18, 46, 6, 1, 2, 4, 22, 3, 63, 4, 3, 3, 60, 1, -6, 6),
    (60695, 3, 16, 4, 4, -3, 4, 2, 44, 2, 63, 0, 0, 2, 30, 1, -2, -5),
    (60218, 2, 6, 18, 4, 5, -7, 0, 46, 24, 63, 0, 0, 2, 30, 1, 0, -5),
    (60052, 3, 32, 16, 4, 2, -1, 4, 21, 0, 63, 0, 0, 2, 200, 1, 0, 0),
    (60364, 3, 48, 32, 4, 8, 0, 4, 17, 0, 63, 0, 0, 3, 200, 1, 0, 0),
    (60560, 2, 20, 32, 3, 4, 6, 1, 19, 29, 63, 0, 0, 3, 30, 1, 3, 5),
    (60132, 2, 48, 48, 3, 10, 11, 4, 12, 0, 63, 0, 0, 1, 172, 1, 0, 0),
    (60306, 2, 48, 48, 3, 26, 2, 4, 8, 0, 63, 0, 0, 1, 172, 1, 0, 0),
    (60481, 1, 48, 32, 4, -6, -1, 4, 19, 0, 63, 0, 0, 2, 200, 1, 0, 0),
    (60424, 3, 16, 32, 4, -2, 3, 4, 19, 0, 63, 0, 0, 3, 200, 1, 0, 0),
    (60665, 2, 6, 2, 3, 3, 8, 1, 48, 20, 63, 0, 0, 3, 30, 0, 0, 0),
    (60872, 2, 4, 4, 4, 3, 5, 1, 24, 17, 63, 0, 0, 2, 30, 1, -5, -5),
    (60436, 3, 16, 16, 4, 8, 2, 4, 23, 0, 63, 0, 0, 1, 200, 1, 0, 0),
    (60199, 0, 32, 16, 4, 1, -7, 4, 17, 0, 63, 0, 0, 1, 200, 1, 0, 0),
    (60217, 3, 32, 32, 4, 8, 8, 4, 23, 0, 63, 0, 0, 1, 200, 1, 0, 0),
    # 240 macroblocks at 172 a second: level 3.1, the first to limit the vectors of two macroblocks and the last that a
    # fault could take for level 3
    (805, 3, 256, 240, 2, 8, 2, 4, 23, 0, 63, 0, 0, 1, 172, 1, 0, 0),
    # a motion of 31.5 samples over a smooth picture, 16 moves of the hexagon: a search that stops after 14, 15 or 17
    # chooses otherwise
    (903, 2, 80, 64, 2, 63, 0, 0, 24, 0, 63, 0, 0, 1, 30, 1, 0, 0),
    # choices within a bit of the fewest a macroblock can take (0.9.8: the encoder tries nothing that such a floor says
    # cannot win, and each of these is coded otherwise when one floor is a bit too high): of a P type weighed, of an
    # Intra_16x16 mode, of Intra_4x4's blocks
    (8999, 2, 16, 32, 3, -6, -6, 0, 35, 0, 63, 0, 0, 1, 30, 1, 0, 0),
    (4787, 0, 16, 32, 1, 2, 5, 0, 39, 0, 7, 0, 0, 1, 30, 1, 0, 0),
    (3771, 2, 16, 16, 1, 1, 4, 2, 9, 29, 7, 0, 0, 1, 30, 1, 0, 0),
    # and choices within 8 units of squared error of where the encoder stops looking (0.9.8; of 10,000 tried): each of
    # these is coded otherwise when one of those tests stops that much too early, or a quarter's cut a bit a piece
    (4698, 2, 16, 16, 3, 5, -1, 2, 0, 0, 63, 0, 0, 1, 30, 1, 0, 0),
    (6386, 0, 32, 32, 2, -3, -4, 0, 3, 51, 63, 0, 0, 1, 30, 1, 0, 0),
    (2277, 2, 48, 16, 2, -3, 2, 2, 0, 0, 63, 0, 0, 1, 200, 1, 0, 0),
    (6220, 0, 16, 16, 1, -4, 5, 4, 19, 28, 7, 0, 0, 1, 30, 1, 0, 0),
    (372, 0, 16, 16, 2, -2, -5, 3, 35, 0, 29, 0, 0, 1, 30, 1, 0, 0),
    (734, 2, 16, 16, 2, 0, 2, 0, 10, 0, 63, 0, 0, 1, 30, 1, 0, 0),
    (3075, 0, 16, 16, 2, -4, -2, 0, 19, 14, 63, 0, 0, 2, 30, 1, 0, 0),
    (7639, 0, 16, 32, 1, -6, 3, 3, 38, 0, 7, 0, 0, 1, 30, 1, 0, 0),
    (7786, 0, 16, 16, 3, 3, -6, 3, 34, 25, 63, 0, 0, 1, 30, 1, 0, 0),
    (177, 0, 16, 32, 2, 6, 4, 3, 1, 0, 63, 0, 0, 1, 30, 1, 0, 0),
    (561, 0, 48, 16, 2, 4, 1, 0, 2, 16, 63, 0, 0, 1, 30, 1, 0, 0),
    (1955, 1, 48, 16, 3, 2, 3, 3, 8, 3, 63, 0, 0, 2, 30, 1, 0, 0),
    (6819, 0, 32, 48, 2, -2, 2, 2, 0, 0, 63, 0, 0, 2, 30, 1, 0, 0),
]


def p_more_answer(c):
    seed, kind, w, h, n, vx, vy, split, qp, dq, decide, keyint, force, nref, fps, on, a, b = c
    wm, hm = (w + 15) // 16, (h + 15) // 16
    srcs = cropped(moving(seed, wm, hm, kind, n, vx, vy, split), w, h)
    rb, _ = encode(srcs, wm, hm, [(qp + k * dq) % 52 for k in range(n)], decide, level_of(wm, hm, fps, nref), keyint, nref,
                   force, (on, a, b))
    return sum(map(len, rb)), digest_of(rb)


P_RAW = [   # tests/h264/enc/<name>.yuv, wm, hm, pictures, QP and its step, decide
    # a picture of 1 and 255 coded exactly, then one 4x4 block of it moved by up to 254 each way, whose levels at QP 50 and
    # 51 would leave 16 bits (8.5.12): 0.9.5's review found them by climbing, no random residual comes near
    ('range-p-16x16-q51', 1, 1, 2, 0, 51, 8), ('range-p-16x16-q51', 1, 1, 2, 0, 51, 63),
    ('range-p-16x16-q50', 1, 1, 2, 0, 50, 8), ('range-p-16x16-q50', 1, 1, 2, 0, 50, 63),
    # a P macroblock of 3256 bits that would cost less than I_PCM (QP 15, then 0; 0.9.8's audit)
    ('over3200-p-16x16-q15-0', 1, 1, 2, 15, 37, 63),
    # floors again (P_MORE), in pictures built for them: a macroblock that a P_L0_16x16 of 5 bits codes exactly, or a
    # P_8x16 of 9, a P_8x8 of 19, an Intra_16x16 of 9, an Intra_4x4 of 28, its vectors or modes those predicted, while
    # the best before it costs less than a bit more
    ('floor-p5-16x48-q4-48', 1, 3, 2, 4, 44, 63), ('floor-p9-16x48-q3-45', 1, 3, 2, 3, 42, 63),
    ('floor-p19-16x48-q7-49', 1, 3, 2, 7, 42, 63), ('floor-i16-16x32-q6-43', 1, 2, 2, 6, 37, 63),
    ('floor-i4-32x32-q6-50', 2, 2, 2, 6, 44, 63),
    # chroma 128 and in each 4x4 block one basis pattern of Cf, a multiple of it that quantises to a level by one
    # rounding and QP and to none by another (Inter against Intra, QPC against QP): a macroblock whose chroma an encoder
    # passes over by the wrong bound loses the level (0.9.8's review). A P picture's after a flat one, and a key one's
    ('none-p-16x16-q39-22', 1, 1, 2, 39, 0, 63), ('none-i-16x16-q51-3', 1, 1, 1, 51, 0, 63),
]


def p_raw_answer(c):
    name, wm, hm, n, qp, dq, decide = c
    d = open(os.path.join(HERE, '..', '..', 'tests', 'h264', 'enc', name + '.yuv'), 'rb').read()
    assert len(d) == n * wm * hm * 384
    srcs, at = [], 0
    for _ in range(n):
        pic = []
        for s in (16, 8, 8):
            pic.append([list(d[at + y * wm * s:at + (y + 1) * wm * s]) for y in range(hm * s)])
            at += wm * hm * s * s
        srcs.append(pic)
    rb, _ = encode(srcs, wm, hm, [(qp + k * dq) % 52 for k in range(n)], decide, level_of(wm, hm, 30, 1))
    return sum(map(len, rb)), digest_of(rb)


def digest_of(rb):
    d = 0
    for b in rb:
        for k, v in enumerate(b):
            d = (d * 31 + v + k) % (1 << 40)
    return d


def p_answers():
    print('    # h264_enc_ref.py --p-answers: (seed, source kind, macroblocks wide, high, pictures, motion x, y, split, QP,')
    print('    # decide, key interval, references, pictures a second) -> the slices\' RBSPs, all bytes and digest; then the P')
    print('    # pictures\' macroblocks: Intra_16x16, I_NxN, I_PCM, P_Skip, P_L0_16x16, 16x8, 8x16, 8x8')
    with concurrent.futures.ProcessPoolExecutor(int(os.environ.get('JOBS', os.cpu_count() or 4))) as ex:
        for c, (size, d, kinds) in zip(P_CASES, ex.map(p_answer, P_CASES)):
            args = ', '.join(str(v) if v >= 0 else '0 - %d' % -v for v in c)
            print('    pkat(%s,\n      %d, %d, %s);' % (args, size, d, ', '.join(map(str, kinds))))
        print('    # (seed, source kind, w, h, pictures, motion x, y, split, QP, its step, decide, key interval, forced key')
        print('    # frame, references, pictures a second, the loop filter on, alpha, beta) -> bytes, digest')
        for c, (size, d) in zip(P_MORE, ex.map(p_more_answer, P_MORE)):
            print('    pkat2(%s, %d, %d);' % (', '.join(str(v) if v >= 0 else '0 - %d' % -v for v in c), size, d))
        print('    # (a file of pictures, macroblocks wide, high, pictures, QP, its step, decide) -> bytes, digest')
        for c, (size, d) in zip(P_RAW, ex.map(p_raw_answer, P_RAW)):
            print('    pkat_raw("tests/h264/enc/%s.yuv", %s);' % (c[0], ', '.join(map(str, c[1:] + (size, d)))))


if __name__ == '__main__':
    if '--p-answers' in sys.argv:
        p_answers()
    elif '--lambda' in sys.argv:
        print([lam(q) for q in range(52)])
        print([lam(q, 0.68) for q in range(52)])
        print([lam_me(q) for q in range(52)])
    elif '--fits' in sys.argv:
        print('%d %d' % fits_digest())
    else:
        answers()
