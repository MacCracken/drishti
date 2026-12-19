#!/usr/bin/env python3
"""A spec-literal H.264 CABAC ENCODER for crafted test streams (0.9.2): the arithmetic encoder of clause 9.3.4
(9.3.4.1 - 9.3.4.5: EncodeDecision, RenormE with PutBit's carry, EncodeBypass, EncodeTerminate, EncodeFlush) over the
tables scripts/refs/h264_cabac_ref.py reads from the spec, and an I-slice macroblock layer whose ctxIdxInc rules
(9.3.3.1.1.3 - .9) are transcribed here from the clauses, independently of drishti's. It writes small Main-profile
pictures chosen for what CABAC's contexts depend on — I_PCM macroblocks beside coded ones (the engine restarting
after the samples, 9.3.1.2), chroma DC blocks coded in one component and not the other, mb_qp_delta != 0 up to the
last macroblock of a slice, several slices, Intra_4x4 modes the predicted mode misses (rem_intra4x4_pred_mode) — and
three that must be REFUSED: a cabac_alignment_one_bit of 0, a level of +32768, and a slice whose last bit read is
not its stop bit.

  scripts/refs/h264_cabac_enc_ref.py OUTDIR      write the streams to OUTDIR (one .264 each) and list them
                                                 (--only NAME,NAME: those alone; 0.9.3)
  scripts/refs/h264_cabac_enc_ref.py --bounds    (0.9.2 cut) the edges of mb_qp_delta's, mvd's and a coefficient
                                                 level's ranges, each encoded alone as Cyrius calls of
                                                 tests/h264_cabac.tcyr: the decoder must read the last valid value
                                                 back and refuse the first invalid one

A crafted stream is evidence only where ffmpeg and openh264 decode it alike (the caller checks: a mistake here would
show as their disagreement or their errors); a refusal witness only where the spec says so.
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import h264_cabac_ref as R   # noqa: E402


class BitWriter:
    def __init__(self):
        self.bits = []

    def u(self, n, v):
        for k in range(n - 1, -1, -1):
            self.bits.append((v >> k) & 1)

    def ue(self, v):
        v += 1
        n = v.bit_length()
        self.u(n - 1, 0)
        self.u(n, v)

    def se(self, v):
        self.ue(2 * v - 1 if v > 0 else -2 * v)

    def aligned(self):
        return len(self.bits) % 8 == 0

    def to_bytes(self):
        assert self.aligned()
        out = bytearray()
        for i in range(0, len(self.bits), 8):
            b = 0
            for x in self.bits[i:i + 8]:
                b = (b << 1) | x
            out.append(b)
        return bytes(out)


def nal(ref_idc, typ, rbsp):
    """A NAL unit behind a 4-byte start code, emulation prevention inserted (7.4.1)."""
    out = bytearray(b'\x00\x00\x00\x01')
    out.append((ref_idc << 5) | typ)
    z = 0
    for b in rbsp:
        if z >= 2 and b <= 3:
            out.append(3)
            z = 0
        out.append(b)
        z = z + 1 if b == 0 else 0
    return bytes(out)


class Encoder:
    """9.3.4: codILow, codIRange, firstBitFlag, bitsOutstanding, writing into a BitWriter."""
    def __init__(self, bw, tabs):
        self.bw = bw
        self.R, self.LPS, self.MPS = tabs
        self.init()

    def init(self):
        """9.3.4.1."""
        self.low = 0
        self.range = 510
        self.first = 1
        self.outstanding = 0

    def put_bit(self, b):
        """Figure 9-9."""
        if self.first:
            self.first = 0
        else:
            self.bw.u(1, b)
        while self.outstanding > 0:
            self.bw.u(1, 1 - b)
            self.outstanding -= 1

    def renorm(self):
        """9.3.4.3, Figure 9-8."""
        while self.range < 256:
            if self.low < 256:
                self.put_bit(0)
            elif self.low >= 512:
                self.low -= 512
                self.put_bit(1)
            else:
                self.low -= 256
                self.outstanding += 1
            self.range <<= 1
            self.low <<= 1

    def decision(self, ctx, b):
        """9.3.4.2, Figure 9-7; ctx is [ pStateIdx, valMPS ], updated by 9.3.3.2.1.1."""
        s, mps = ctx
        lps = self.R[s][(self.range >> 6) & 3]
        self.range -= lps
        if b != mps:
            self.low += self.range
            self.range = lps
            if s == 0:
                ctx[1] = 1 - mps
            ctx[0] = self.LPS[s]
        else:
            ctx[0] = self.MPS[s]
        self.renorm()

    def bypass(self, b):
        """9.3.4.4."""
        self.low <<= 1
        if b:
            self.low += self.range
        if self.low >= 1024:
            self.put_bit(1)
            self.low -= 1024
        elif self.low < 512:
            self.put_bit(0)
        else:
            self.low -= 512
            self.outstanding += 1

    def terminate(self, b):
        """9.3.4.5: a 1 flushes (EncodeFlush), its last bit the rbsp_stop_one_bit (or, for I_PCM, the bit before the
        alignment)."""
        self.range -= 2
        if b:
            self.low += self.range
            self.range = 2
            self.renorm()
            self.put_bit((self.low >> 9) & 1)
            self.bw.u(2, ((self.low >> 7) & 3) | 1)
        else:
            self.renorm()


# ---------------------------------------------------------------------------
# the picture: macroblocks of an I slice and their neighbours (6.4.8, 6.4.11, frames without MBAFF)
# ---------------------------------------------------------------------------
def blk_xy(blk):
    """6.4.3's inverse 4x4 luma scan."""
    return ((blk & 4) << 1) + ((blk & 1) << 2), (blk & 8) + ((blk & 2) << 1)


def blk_at(x, y):
    """6.4.13.1."""
    return 8 * (y // 8) + 4 * (x // 8) + 2 * ((y % 8) // 4) + ((x % 8) // 4)


class Pic:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.mbs = {}   # addr -> the macroblock's coded state

    def avail(self, n, cur):
        return n is not None and n in self.mbs and self.mbs[n]['slice'] == self.mbs[cur]['slice']

    def nb_mb(self, addr, which):
        """6.4.11.1: mbAddrA (which 0) / mbAddrB (1), or None."""
        if which == 0:
            n = addr - 1 if addr % self.w else None
        else:
            n = addr - self.w if addr >= self.w else None
        return n if self.avail(n, addr) else None

    def nb_luma(self, addr, blk, which):
        """6.4.11.4: ( mbAddrN or None, luma4x4BlkIdxN )."""
        x, y = blk_xy(blk)
        if which == 0:
            x -= 1
        else:
            y -= 1
        if x >= 0 and y >= 0:
            return addr, blk_at(x, y)
        n = self.nb_mb(addr, which)
        return n, (blk_at(x % 16, y % 16) if n is not None else None)

    def nb_chroma(self, addr, blk, which):
        """6.4.11.5 for 4:2:0 (four 4x4 blocks in raster order)."""
        x, y = (blk % 2) * 4, (blk // 2) * 4
        if which == 0:
            x -= 1
        else:
            y -= 1
        if x >= 0 and y >= 0:
            return addr, 2 * (y // 4) + x // 4
        n = self.nb_mb(addr, which)
        return n, (2 * ((y % 8) // 4) + (x % 8) // 4 if n is not None else None)


# ctxIdxInc by the neighbours (9.3.3.1.1), as the clauses state them
def inc_mb_type(pic, addr):
    """9.3.3.1.1.3, ctxIdxOffset 3: condTermFlagN 0 when not available or I_NxN."""
    return sum(1 for w in (0, 1) if pic.nb_mb(addr, w) is not None and pic.mbs[pic.nb_mb(addr, w)]['kind'] != 'I4')


def inc_chroma(pic, addr):
    """9.3.3.1.1.8: 0 when not available, Inter, I_PCM or intra_chroma_pred_mode 0."""
    t = 0
    for w in (0, 1):
        n = pic.nb_mb(addr, w)
        if n is not None and pic.mbs[n]['kind'] in ('I4', 'I16') and pic.mbs[n]['cmode'] != 0:
            t += 1
    return t


def inc_qpd(pic, addr):
    """9.3.3.1.1.5: prevMbAddr, the macroblock before in decoding order within the slice."""
    prev = addr - 1 if addr > 0 else None
    if prev is None or prev not in pic.mbs or pic.mbs[prev]['slice'] != pic.mbs[addr]['slice']:
        return 0
    m = pic.mbs[prev]
    if m['kind'] in ('PCM', 'PSKIP', 'BSKIP'):
        return 0
    if m['kind'] != 'I16' and m['cbp_l'] == 0 and m['cbp_c'] == 0:
        return 0
    return 1 if m['qpd'] != 0 else 0


def inc_cbp_luma(pic, addr, b8, bins):
    """9.3.3.1.1.4, ctxIdxOffset 73, with 6.4.11.2's neighbouring 8x8 blocks."""
    def term(n, b, cur):
        if n is None:
            return 0
        if n == addr:
            return 0 if bins[b] != 0 else 1
        m = pic.mbs[n]
        if m['kind'] == 'PCM':
            return 0
        if m['kind'] not in ('PSKIP', 'BSKIP') and (m['cbp_l'] >> b) & 1:
            return 0
        return 1
    xa, ya = (b8 % 2) * 8 - 1, (b8 // 2) * 8
    xb, yb = (b8 % 2) * 8, (b8 // 2) * 8 - 1
    na = addr if xa >= 0 else pic.nb_mb(addr, 0)
    ba = 2 * (ya // 8) + (xa % 16) // 8
    nb = addr if yb >= 0 else pic.nb_mb(addr, 1)
    bb = 2 * ((yb % 16) // 8) + xb // 8
    return term(na, ba, addr) + 2 * term(nb, bb, addr)


def inc_cbp_chroma(pic, addr, binidx):
    """9.3.3.1.1.4, ctxIdxOffset 77."""
    t = []
    for w in (0, 1):
        n = pic.nb_mb(addr, w)
        if n is not None and pic.mbs[n]['kind'] == 'PCM':
            t.append(1)
        elif n is None or pic.mbs[n]['kind'] in ('PSKIP', 'BSKIP'):
            t.append(0)
        elif binidx == 0 and pic.mbs[n]['cbp_c'] == 0:
            t.append(0)
        elif binidx == 1 and pic.mbs[n]['cbp_c'] != 2:
            t.append(0)
        else:
            t.append(1)
    return t[0] + 2 * t[1] + (4 if binidx == 1 else 0)


def inc_cbf(pic, addr, cat, blk=0, c=0):
    """9.3.3.1.1.9 for ctxBlockCat 0..4: an unavailable mbAddrN counts 1 for an Intra current macroblock, 0 for an
    Inter one; a skipped neighbour codes no transform block (transBlockN not available: 0)."""
    intra = pic.mbs[addr]['kind'] in ('I4', 'I16', 'PCM')
    t = []
    for w in (0, 1):
        if cat in (0, 3):
            n = pic.nb_mb(addr, w)
            trans = None
            if n is not None:
                m = pic.mbs[n]
                if cat == 0 and m['kind'] == 'I16':
                    trans = m['dc'][0]
                if cat == 3 and m['kind'] not in ('PCM', 'PSKIP', 'BSKIP') and m['cbp_c'] != 0:
                    trans = m['dc'][1 + c]
        elif cat == 4:
            n, bn = pic.nb_chroma(addr, blk, w)
            trans = None
            if n is not None:
                m = pic.mbs[n]
                if m['kind'] not in ('PCM', 'PSKIP', 'BSKIP') and m['cbp_c'] == 2:
                    trans = 1 if m['cac'][c][bn] else 0
        else:
            n, bn = pic.nb_luma(addr, blk, w)
            trans = None
            if n is not None:
                m = pic.mbs[n]
                if m['kind'] not in ('PCM', 'PSKIP', 'BSKIP') and (m['cbp_l'] >> (bn >> 2)) & 1:
                    trans = 1 if m['luma'][bn] else 0
        if n is None:
            t.append(1 if intra else 0)
        elif pic.mbs[n]['kind'] == 'PCM':
            t.append(1)
        elif trans is None:
            t.append(0)
        else:
            t.append(trans)
    return t[0] + 2 * t[1]


def loc(pic, addr, xn, yn):
    """6.4.12 for a frame: the macroblock holding luma location ( xn, yn ) relative to macroblock addr (None when not
    available; only A, B and the current macroblock are asked for) and ( xW, yW ) inside it."""
    if xn < 0 and 0 <= yn <= 15:
        n = pic.nb_mb(addr, 0)
    elif yn < 0 and 0 <= xn <= 15:
        n = pic.nb_mb(addr, 1)
    elif 0 <= xn <= 15 and 0 <= yn <= 15:
        n = addr
    else:
        n = None
    return n, xn % 16, yn % 16


SKIPS = ('PSKIP', 'BSKIP')


def inc_skip(pic, addr):
    """9.3.3.1.1.1: condTermFlagN 0 when mbAddrN is not available or mb_skip_flag of it is 1."""
    return sum(1 for w in (0, 1) if pic.nb_mb(addr, w) is not None and pic.mbs[pic.nb_mb(addr, w)]['kind'] not in SKIPS)


def pred_equal(m, q, X):
    """predModeEqualFlagN (9.3.3.1.1.6 / .7) of quarter q for list X: 0 for B_Skip / B_Direct_16x16 and a
    B_Direct_8x8 sub-macroblock, else whether its prediction uses list X (Pred_LX or BiPred); a P one is Pred_L0."""
    if m['kind'] == 'P':
        return X == 0
    pb = m['pred'][q]
    return pb != 4 and bool((pb >> X) & 1)


def inc_mbtype_b(pic, addr):
    """9.3.3.1.1.3, ctxIdxOffset 27: condTermFlagN 0 when not available, B_Skip or B_Direct_16x16."""
    t = 0
    for w in (0, 1):
        n = pic.nb_mb(addr, w)
        if n is not None and pic.mbs[n]['kind'] != 'BSKIP' and not (pic.mbs[n]['kind'] == 'B' and
                                                                     pic.mbs[n]['mbt'] == 0):
            t += 1
    return t


def inc_ref(pic, addr, x, y, X=0):
    """9.3.3.1.1.6 for list X of the partition whose top-left luma sample is ( x, y ): A ( x - 1, y ), B ( x, y - 1 );
    0 when not available, skipped, Intra, predModeEqualFlagN 0, or refIdxZeroFlagN ( ref_idx_lX of it not past 0 ); a
    partition of the current macroblock not coded yet is not available (6.4.11.7)."""
    t = []
    for (xn, yn) in ((x - 1, y), (x, y - 1)):
        n, xw, yw = loc(pic, addr, xn, yn)
        q = 2 * (yw // 8) + xw // 8
        if n is None or pic.mbs[n]['kind'] not in ('P', 'B') or not pred_equal(pic.mbs[n], q, X):
            t.append(0)
            continue
        r = pic.mbs[n]['ref' if X == 0 else 'ref1'][q]
        t.append(1 if r is not None and r > 0 else 0)
    return t[0] + 2 * t[1]


def inc_mvd(pic, addr, x, y, comp, X=0):
    """9.3.3.1.1.7 for list X: absMvdComp of A and B (0 when not available, skipped, Intra, predModeEqualFlagN 0, or
    not coded yet in the current macroblock); ctxIdxInc 0 for a sum below 3, 1 up to 32, 2 past (either one past 32
    is the sum past 32)."""
    a = []
    for (xn, yn) in ((x - 1, y), (x, y - 1)):
        n, xw, yw = loc(pic, addr, xn, yn)
        if n is None or pic.mbs[n]['kind'] not in ('P', 'B') or \
                not pred_equal(pic.mbs[n], 2 * (yw // 8) + xw // 8, X):
            a.append(0)
            continue
        v = pic.mbs[n]['mvd' if X == 0 else 'mvd1'][blk_at(xw, yw)]
        a.append(abs(v[comp]) if v is not None else 0)
    SUMS[a[0] + a[1]] = SUMS.get(a[0] + a[1], 0) + 1
    if a[0] > 32 or a[1] > 32 or a[0] + a[1] > 32:
        return 2
    return 1 if a[0] + a[1] > 2 else 0


SUMS = {}   # the absMvdComp sums met (the thresholds 2 | 3 and 32 | 33 are what a context mistake shows at)


# ---------------------------------------------------------------------------
# the syntax elements, encoded
# ---------------------------------------------------------------------------
def enc_residual(e, ctx, cat, inc, levels, start, end):
    """residual_block_cabac (7.3.5.3.3) of the list `levels` (maxNumCoeff entries); the ctxIdxInc as the decoder's
    port (scripts/refs/h264_cabac_ref.py dec_residual) states them."""
    nz = [i for i in range(start, end + 1) if levels[i]]
    e.decision(ctx[85 + R.CBF_CAT[cat] + inc], 1 if nz else 0)
    if not nz:
        return 0
    last = nz[-1]
    for i in range(start, end):
        if i > last:
            break
        li = min(i, 2) if cat == 3 else i
        s = 1 if levels[i] else 0
        e.decision(ctx[105 + R.SIG_CAT[cat] + li], s)
        if s:
            e.decision(ctx[166 + R.SIG_CAT[cat] + li], 1 if i == last else 0)
    eq1 = gt1 = 0
    for i in reversed(nz):
        v = abs(levels[i]) - 1
        inc0 = 0 if gt1 else min(4, 1 + eq1)
        incn = 5 + min(4 - (1 if cat == 3 else 0), gt1)
        for p in range(min(v, 14)):
            e.decision(ctx[227 + R.ABS_CAT[cat] + (inc0 if p == 0 else incn)], 1)
        if v < 14:
            e.decision(ctx[227 + R.ABS_CAT[cat] + (inc0 if v == 0 else incn)], 0)
        else:
            # UEG0's suffix (9.3.2.3, k 0), by EncodeBypass
            suf = v - 14
            k = 0
            while suf >= (1 << k):
                e.bypass(1)
                suf -= 1 << k
                k += 1
            e.bypass(0)
            while k > 0:
                k -= 1
                e.bypass((suf >> k) & 1)
        e.bypass(1 if levels[i] < 0 else 0)
        if v == 0:
            eq1 += 1
        else:
            gt1 += 1
    return len(nz)


def random_levels(rng, n, start, end, big):
    lv = [0] * n
    k = rng.choice([1, 1, 2, 3, 5, 8, n - start])
    for _ in range(k):
        i = rng.randrange(start, end + 1)
        a = rng.choice([1, 1, 1, 2, 2, 3, 4, 7])
        if big and rng.random() < 0.15:
            a = rng.randrange(15, 40)
        lv[i] = a if rng.random() < 0.5 else -a
    return lv


def enc_bins(e, ctx, bits, kind, inc0=0):
    """A B bin string (Table 9-37's or 9-38's B rows) by its contexts (Tables 9-39 / 9-41): kind 0, mb_type's prefix
    (ctxIdxOffset 27): bin 0 27 + inc0, bin 1 30, bin 2 ( b1 != 0 ) ? 31 : 32, bins >= 3 32; kind 1, sub_mb_type
    (36): bin 0 36, bin 1 37, bin 2 ( b1 != 0 ) ? 38 : 39, bins >= 3 39."""
    for k, ch in enumerate(bits):
        if kind == 0:
            c = 27 + inc0 if k == 0 else (30 if k == 1 else ((31 if bits[1] == '1' else 32) if k == 2 else 32))
        else:
            c = 36 if k == 0 else (37 if k == 1 else ((38 if bits[1] == '1' else 39) if k == 2 else 39))
        e.decision(ctx[c], int(ch))


def code_mb(pic, e, bw, ctx, addr, rng, qp_pred, opts, pslice=False, bslice=False):
    """One Intra macroblock (of an I slice, or of a P slice with `pslice`: mb_type's prefix 1, then Table 9-36's string
    under ctxIdxOffset 17), its choices random within what decoders must accept; returns its QPY."""
    m = pic.mbs[addr]
    # mb_type's bins 0.. by Table 9-39: ctxIdxOffset 3 (bin 0 by 9.3.3.1.1.3; 2, 3 3, 4; 4 b3 ? 5 : 6; 5 b3 ? 6 : 7;
    # 6 7) or 17 (bin 0 0; 2, 3 1, 2; 4 b3 ? 2 : 3; 5, 6 3); bin 1 DecodeTerminate
    sfx = 32 if bslice else 17   # the suffix's ctxIdxOffset in a B / P slice
    def tctx(k, b3):
        if not (pslice or bslice):
            return 3 + [None, None, 3, 4, 5 if b3 else 6, 6 if b3 else 7, 7][k]
        return sfx + [None, None, 1, 2, 2 if b3 else 3, 3, 3][k]
    b0ctx = sfx if (pslice or bslice) else 3 + inc_mb_type(pic, addr)
    x, y = addr % pic.w, addr // pic.w
    a = pic.nb_mb(addr, 0)
    b = pic.nb_mb(addr, 1)
    d = (addr - pic.w - 1) if (x > 0 and y > 0) else None
    d = d if pic.avail(d, addr) else None
    kind = rng.choices(['PCM', 'I16', 'I4'], weights=[opts['pcm'], 35, 50])[0]
    m.update(kind=kind, cbp_l=0, cbp_c=0, cmode=0, qpd=0, dc=[0, 0, 0], luma=[0] * 16, cac=[[0] * 4, [0] * 4],
             ref=[None] * 4, mvd=[None] * 16)
    if pslice:
        e.decision(ctx[14], 1)   # the P mb_type prefix of an Intra macroblock (Table 9-37)
    if bslice:
        enc_bins(e, ctx, BTAB[0][-1], 0, inc_mbtype_b(pic, addr))   # the B one, 111101
    # mb_type: bin 0, then the rest (Table 9-36, ctxIdxInc as Table 9-39)
    m['mbt'] = 0 if kind == 'I4' else 25
    if kind == 'I4':
        e.decision(ctx[b0ctx], 0)
    elif kind == 'PCM':
        e.decision(ctx[b0ctx], 1)
        e.terminate(1)
        while not bw.aligned():
            bw.u(1, 0)   # pcm_alignment_zero_bit
        for _ in range(256 + 128):
            bw.u(8, rng.randrange(1, 255))
        e.init()          # 9.3.1.2 / 9.3.4.1: after the samples
        return qp_pred
    else:
        modes = [2] + ([0] if b is not None else []) + ([1] if a is not None else []) + \
                ([3] if a is not None and b is not None and d is not None else [])
        mode = rng.choice(modes)
        cl = rng.choice([0, 15])
        cc = rng.choice([0, 1, 2])
        if opts.get('level') is not None:
            cc = max(cc, 1)   # the level goes in a chroma DC block
        m['cbp_l'], m['cbp_c'] = cl, cc
        e.decision(ctx[b0ctx], 1)
        e.terminate(0)
        e.decision(ctx[tctx(2, 0)], 1 if cl else 0)
        e.decision(ctx[tctx(3, 0)], 1 if cc else 0)
        b3 = 1 if cc else 0
        k = 4
        if cc:
            e.decision(ctx[tctx(4, 1)], 1 if cc == 2 else 0)
            k = 5
        e.decision(ctx[tctx(k, b3)], mode >> 1)
        e.decision(ctx[tctx(k + 1, b3)], mode & 1)
        m['mbt'] = 1 + mode + 4 * cc + (12 if cl else 0)   # Table 7-11
    if kind == 'I4':
        modes4 = [0] * 16
        for blk in range(16):
            bx, by = blk_xy(blk)
            na, ba = pic.nb_luma(addr, blk, 0)
            nb, bb = pic.nb_luma(addr, blk, 1)
            # 8.3.1.1: the predicted mode
            if na is None or nb is None:
                pred = 2
            else:
                ma = modes4[ba] if na == addr else (pic.mbs[na]['m4'][ba] if pic.mbs[na]['kind'] == 'I4' else 2)
                mb = modes4[bb] if nb == addr else (pic.mbs[nb]['m4'][bb] if pic.mbs[nb]['kind'] == 'I4' else 2)
                pred = min(ma, mb)
            allowed = [2] + ([0] if nb is not None else []) + ([1] if na is not None else [])
            mode = rng.choice(allowed)
            modes4[blk] = mode
            if mode == pred:
                e.decision(ctx[68], 1)
            else:
                e.decision(ctx[68], 0)
                rem = mode if mode < pred else mode - 1
                for k in range(3):
                    e.decision(ctx[69], (rem >> k) & 1)
        m['m4'] = modes4
    # intra_chroma_pred_mode: TU cMax 3
    cmodes = [0] + ([1] if a is not None else []) + ([2] if b is not None else []) + \
             ([3] if a is not None and b is not None and d is not None else [])
    cm = rng.choice(cmodes)
    inc = inc_chroma(pic, addr)
    for k in range(cm):
        e.decision(ctx[64 + (inc if k == 0 else 3)], 1)
    if cm < 3:
        e.decision(ctx[64 + (inc if cm == 0 else 3)], 0)
    m['cmode'] = cm
    return code_tail(pic, e, ctx, addr, rng, qp_pred, opts)


def code_cbp(pic, e, ctx, addr, rng, opts):
    """coded_block_pattern (9.3.2.6) of an Intra_4x4 or Inter macroblock, random."""
    m = pic.mbs[addr]
    cl = rng.randrange(16) if rng.random() < 0.85 else 0
    cc = rng.choice([0, 1, 2])
    if opts.get('level') is not None:
        cc = max(cc, 1)
    bins = [0, 0, 0, 0]
    for b8 in range(4):
        bins[b8] = (cl >> b8) & 1
        e.decision(ctx[73 + inc_cbp_luma(pic, addr, b8, bins)], bins[b8])
    m['cbp_l'] = cl   # (the prior bins of this macroblock were read from `bins` above)
    e.decision(ctx[77 + inc_cbp_chroma(pic, addr, 0)], 1 if cc else 0)
    if cc:
        e.decision(ctx[77 + inc_cbp_chroma(pic, addr, 1)], 1 if cc == 2 else 0)
    m['cbp_c'] = cc


def code_tail(pic, e, ctx, addr, rng, qp_pred, opts):
    """The rest of a coded macroblock: coded_block_pattern (Intra_4x4, Inter), mb_qp_delta, residual(); its QPY."""
    m = pic.mbs[addr]
    kind = m['kind']
    if kind in ('I4', 'P', 'B'):
        code_cbp(pic, e, ctx, addr, rng, opts)
    qp = qp_pred
    if kind == 'I16' or m['cbp_l'] or m['cbp_c']:
        dq = rng.choice([0, 0, 0, 1, -1, 2, -3, 4]) if opts['qpd'] else 0
        if not (opts['qpmin'] <= qp_pred + dq <= opts['qpmax']):
            dq = 0
        k = 2 * dq - 1 if dq > 0 else -2 * dq
        inc = inc_qpd(pic, addr)
        for i in range(k):
            e.decision(ctx[60 + (inc if i == 0 else (2 if i == 1 else 3))], 1)
        e.decision(ctx[60 + (inc if k == 0 else (2 if k == 1 else 3))], 0)
        m['qpd'] = dq
        qp = qp_pred + dq
        big = opts['big']
        if kind == 'I16':
            lv = random_levels(rng, 16, 0, 15, big) if rng.random() < 0.8 else [0] * 16
            m['dc'][0] = 1 if enc_residual(e, ctx, 0, inc_cbf(pic, addr, 0), lv, 0, 15) else 0
        for blk in range(16):
            if (m['cbp_l'] >> (blk >> 2)) & 1:
                if kind == 'I16':
                    lv = random_levels(rng, 15, 0, 14, big) if rng.random() < 0.7 else [0] * 15
                    m['luma'][blk] = enc_residual(e, ctx, 1, inc_cbf(pic, addr, 1, blk), lv, 0, 14)
                else:
                    lv = random_levels(rng, 16, 0, 15, big) if rng.random() < 0.7 else [0] * 16
                    m['luma'][blk] = enc_residual(e, ctx, 2, inc_cbf(pic, addr, 2, blk), lv, 0, 15)
        if m['cbp_c']:
            for c in range(2):
                lv = random_levels(rng, 4, 0, 3, big) if rng.random() < 0.6 else [0] * 4
                if opts.get('level') is not None and c == 0:
                    lv = [opts['level'], 0, 0, 0]
                m['dc'][1 + c] = 1 if enc_residual(e, ctx, 3, inc_cbf(pic, addr, 3, 0, c), lv, 0, 3) else 0
        if m['cbp_c'] == 2:
            for c in range(2):
                for blk in range(4):
                    lv = random_levels(rng, 15, 0, 14, big) if rng.random() < 0.6 else [0] * 15
                    m['cac'][c][blk] = enc_residual(e, ctx, 4, inc_cbf(pic, addr, 4, blk, c), lv, 0, 14)
    return qp


def enc_mvd(e, ctx, comp, inc, v):
    """mvd_l0[ ][ ][ comp ] = v: UEG3, signedValFlag 1, uCoff 9 (9.3.2.3); prefix contexts by Table 9-39 (bin 0
    `inc`, bins 1, 2, 3 3, 4, 5, bins >= 4 6), suffix and sign by EncodeBypass."""
    off = 40 if comp == 0 else 47
    a = abs(v)
    for i in range(min(a, 9)):
        e.decision(ctx[off + (inc if i == 0 else min(i + 2, 6))], 1)
    if a < 9:
        e.decision(ctx[off + (inc if a == 0 else min(a + 2, 6))], 0)
    else:
        suf = a - 9
        k = 3
        while suf >= (1 << k):
            e.bypass(1)
            suf -= 1 << k
            k += 1
        e.bypass(0)
        while k > 0:
            k -= 1
            e.bypass((suf >> k) & 1)
    if v != 0:
        e.bypass(1 if v < 0 else 0)


def enc_ref(e, ctx, inc, r):
    """ref_idx_l0 = r: U, bin 0 ctxIdxInc `inc`, bin 1 4, bins >= 2 5."""
    for i in range(r):
        e.decision(ctx[54 + (inc if i == 0 else (4 if i == 1 else 5))], 1)
    e.decision(ctx[54 + (inc if r == 0 else (4 if r == 1 else 5))], 0)


def rand_mvd(rng):
    k = rng.random()
    if k < 0.3:
        a = 0
    elif k < 0.55:
        a = rng.randrange(1, 5)
    elif k < 0.9:
        a = rng.randrange(5, 41)
    else:
        a = rng.randrange(41, 160)
    return a if rng.random() < 0.5 else -a


def code_pmb(pic, e, bw, ctx, addr, rng, qp_pred, opts, nref):
    """One macroblock of a P slice: mb_skip_flag, then P_Skip, an Intra macroblock (prefix 1), or a P type with its
    reference indices (all partitions first) and mvds (7.3.5.1, 7.3.5.2), then the tail; returns its QPY."""
    m = pic.mbs[addr]
    m.update(cbp_l=0, cbp_c=0, cmode=0, qpd=0, dc=[0, 0, 0], luma=[0] * 16, cac=[[0] * 4, [0] * 4],
             ref=[None] * 4, mvd=[None] * 16, kind=None)
    skip = rng.random() < opts['pskip']
    e.decision(ctx[11 + inc_skip(pic, addr)], 1 if skip else 0)
    if skip:
        m.update(kind='PSKIP', ref=[0] * 4, mvd=[(0, 0)] * 16)
        return qp_pred
    if rng.random() < opts['pintra']:
        return code_mb(pic, e, bw, ctx, addr, rng, qp_pred, opts, pslice=True)
    m['kind'] = 'P'
    mbt = rng.choice([0, 1, 2, 3, 3])
    b1, b2 = {0: (0, 0), 1: (1, 1), 2: (1, 0), 3: (0, 1)}[mbt]
    e.decision(ctx[14], 0)
    e.decision(ctx[15], b1)
    e.decision(ctx[16 if b1 == 0 else 17], b2)
    PCOUNT[mbt] = PCOUNT.get(mbt, 0) + 1
    if mbt < 3:
        parts = {0: [(0, 0, 16, 16)], 1: [(0, 0, 16, 8), (0, 8, 16, 8)], 2: [(0, 0, 8, 16), (8, 0, 8, 16)]}[mbt]
        for (x, y, pw, ph) in parts:
            r = rng.randrange(nref)
            if opts.get('badref') and nref > 1 and not opts.get('badref_done'):
                r = nref   # one past num_ref_idx_l0_active_minus1: a stream to refuse
                opts['badref_done'] = True
            if nref > 1:
                enc_ref(e, ctx, inc_ref(pic, addr, x, y), r)
            for q in range(4):
                if x <= (q % 2) * 8 < x + pw and y <= (q // 2) * 8 < y + ph:
                    m['ref'][q] = r
        for (x, y, pw, ph) in parts:
            v = (rand_mvd(rng), rand_mvd(rng))
            for comp in (0, 1):
                enc_mvd(e, ctx, comp, inc_mvd(pic, addr, x, y, comp), v[comp])
            for blk in range(16):
                bx, by = blk_xy(blk)
                if x <= bx < x + pw and y <= by < y + ph:
                    m['mvd'][blk] = v
    else:
        subs = [rng.randrange(4) for _ in range(4)]
        for st in subs:
            # Table 9-38: 1 P_L0_8x8, 00 P_L0_8x4, 011 P_L0_4x8, 010 P_L0_4x4 (ctxIdx 21, 22, 23)
            if st == 0:
                e.decision(ctx[21], 1)
            else:
                e.decision(ctx[21], 0)
                e.decision(ctx[22], 0 if st == 1 else 1)
                if st != 1:
                    e.decision(ctx[23], 1 if st == 2 else 0)
        for i in range(4):
            r = rng.randrange(nref)
            if nref > 1:
                enc_ref(e, ctx, inc_ref(pic, addr, (i % 2) * 8, (i // 2) * 8), r)
            m['ref'][i] = r
        for i in range(4):
            ox, oy = (i % 2) * 8, (i // 2) * 8
            st = subs[i]
            sw, sh = {0: (8, 8), 1: (8, 4), 2: (4, 8), 3: (4, 4)}[st]
            for k in range({0: 1, 1: 2, 2: 2, 3: 4}[st]):
                sx = ox + ((k % 2) * 4 if st == 3 else (k * 4 if st == 2 else 0))
                sy = oy + ((k // 2) * 4 if st == 3 else (k * 4 if st == 1 else 0))
                v = (rand_mvd(rng), rand_mvd(rng))
                for comp in (0, 1):
                    enc_mvd(e, ctx, comp, inc_mvd(pic, addr, sx, sy, comp), v[comp])
                for blk in range(16):
                    bx, by = blk_xy(blk)
                    if sx <= bx < sx + sw and sy <= by < sy + sh:
                        m['mvd'][blk] = v
    return code_tail(pic, e, ctx, addr, rng, qp_pred, opts)


PCOUNT = {}   # the P mb_types coded
BTAB = None   # the B rows of Tables 9-37 / 9-38 as the spec gives them (h264_cabac_ref.read_b_bins)

# Table 7-14: each B mb_type 1..21's partitions' predictions (1 L0, 2 L1, 3 Bi); 7-18: each sub_mb_type's prediction
# (4 Direct) and shape (sub-partition width, height)
B_PRED = {1: (1,), 2: (2,), 3: (3,)}
for _k, (_a, _b) in enumerate([(1, 1), (2, 2), (1, 2), (2, 1), (1, 3), (2, 3), (3, 1), (3, 2), (3, 3)]):
    B_PRED[4 + 2 * _k] = (_a, _b)
    B_PRED[5 + 2 * _k] = (_a, _b)
B_SUB = {0: (4, 8, 8), 1: (1, 8, 8), 2: (2, 8, 8), 3: (3, 8, 8), 4: (1, 8, 4), 5: (1, 4, 8), 6: (2, 8, 4), 7: (2, 4, 8),
         8: (3, 8, 4), 9: (3, 4, 8), 10: (1, 4, 4), 11: (2, 4, 4), 12: (3, 4, 4)}


def code_bmb(pic, e, bw, ctx, addr, rng, qp_pred, opts, nref):
    """One macroblock of a B slice (nref: the two lists' active counts): mb_skip_flag (ctxIdxOffset 24), then
    B_Skip, an Intra macroblock, or a B type — B_Direct_16x16, mb_pred (both lists' reference indices, then mvds,
    7.3.5.1) or B_8x8's sub_mb_pred (7.3.5.2) — and the tail; returns its QPY."""
    m = pic.mbs[addr]
    m.update(cbp_l=0, cbp_c=0, cmode=0, qpd=0, dc=[0, 0, 0], luma=[0] * 16, cac=[[0] * 4, [0] * 4], ref=[0] * 4,
             ref1=[0] * 4, mvd=[None] * 16, mvd1=[None] * 16, pred=[0] * 4, subs=[0] * 4, mbt=0, kind=None)
    skip = rng.random() < opts['bskip']
    e.decision(ctx[24 + inc_skip(pic, addr)], 1 if skip else 0)
    if skip:
        m.update(kind='BSKIP', pred=[4] * 4)
        DCOUNT[(SPATIAL[0], 'B_Skip')] = DCOUNT.get((SPATIAL[0], 'B_Skip'), 0) + 1
        return qp_pred
    if rng.random() < opts['pintra']:
        return code_mb(pic, e, bw, ctx, addr, rng, qp_pred, opts, bslice=True)
    mbt = rng.randrange(23)
    enc_bins(e, ctx, BTAB[0][mbt], 0, inc_mbtype_b(pic, addr))
    m.update(kind='B', mbt=mbt)
    BCOUNT[mbt] = BCOUNT.get(mbt, 0) + 1
    if mbt == 0:
        m['pred'] = [4] * 4
        DCOUNT[(SPATIAL[0], 'B_Direct_16x16')] = DCOUNT.get((SPATIAL[0], 'B_Direct_16x16'), 0) + 1
    elif mbt <= 21:
        preds = B_PRED[mbt]
        if len(preds) == 1:
            parts = [(0, 0, 16, 16)]
        elif (mbt - 4) % 2 == 0:
            parts = [(0, 0, 16, 8), (0, 8, 16, 8)]
        else:
            parts = [(0, 0, 8, 16), (8, 0, 8, 16)]
        cover = lambda x, y, pw, ph: [q for q in range(4) if x <= (q % 2) * 8 < x + pw and y <= (q // 2) * 8 < y + ph]
        for (x, y, pw, ph), pm in zip(parts, preds):
            for q in cover(x, y, pw, ph):
                m['pred'][q] = pm
        for X in (0, 1):
            for (x, y, pw, ph), pm in zip(parts, preds):
                r = 0
                if (pm >> X) & 1:
                    r = rng.randrange(nref[X])
                    if nref[X] > 1:
                        enc_ref(e, ctx, inc_ref(pic, addr, x, y, X), r)
                for q in cover(x, y, pw, ph):
                    m['ref' if X == 0 else 'ref1'][q] = r
        for X in (0, 1):
            for (x, y, pw, ph), pm in zip(parts, preds):
                if not (pm >> X) & 1:
                    continue
                v = (rand_mvd(rng), rand_mvd(rng))
                for comp in (0, 1):
                    enc_mvd(e, ctx, comp, inc_mvd(pic, addr, x, y, comp, X), v[comp])
                for blk in range(16):
                    bx, by = blk_xy(blk)
                    if x <= bx < x + pw and y <= by < y + ph:
                        m['mvd' if X == 0 else 'mvd1'][blk] = v
    else:
        subs = [rng.randrange(13) for _ in range(4)]
        m['subs'] = subs
        for st in subs:
            SUBCOUNT[st] = SUBCOUNT.get(st, 0) + 1
            if st == 0:
                DCOUNT[(SPATIAL[0], 'B_Direct_8x8')] = DCOUNT.get((SPATIAL[0], 'B_Direct_8x8'), 0) + 1
        for i, st in enumerate(subs):
            enc_bins(e, ctx, BTAB[1][st], 1)
            m['pred'][i] = B_SUB[st][0]
        for X in (0, 1):
            for i, st in enumerate(subs):
                r = 0
                pm = B_SUB[st][0]
                if pm != 4 and (pm >> X) & 1:
                    r = rng.randrange(nref[X])
                    if nref[X] > 1:
                        enc_ref(e, ctx, inc_ref(pic, addr, (i % 2) * 8, (i // 2) * 8, X), r)
                m['ref' if X == 0 else 'ref1'][i] = r
        for X in (0, 1):
            for i, st in enumerate(subs):
                pm, sw, sh = B_SUB[st]
                if pm == 4 or not (pm >> X) & 1:
                    continue
                ox, oy = (i % 2) * 8, (i // 2) * 8
                for sy in range(oy, oy + 8, sh):
                    for sx in range(ox, ox + 8, sw):
                        v = (rand_mvd(rng), rand_mvd(rng))
                        for comp in (0, 1):
                            enc_mvd(e, ctx, comp, inc_mvd(pic, addr, sx, sy, comp, X), v[comp])
                        for blk in range(16):
                            bx, by = blk_xy(blk)
                            if sx <= bx < sx + sw and sy <= by < sy + sh:
                                m['mvd' if X == 0 else 'mvd1'][blk] = v
    return code_tail(pic, e, ctx, addr, rng, qp_pred, opts)


BCOUNT = {}   # the B mb_types coded
SUBCOUNT = {}   # the B sub_mb_types coded
DCOUNT = {}   # direct predictions coded: ( direct_spatial_mv_pred_flag, B_Skip / B_Direct_16x16 / B_Direct_8x8 )
SPATIAL = [0]   # the direct_spatial_mv_pred_flag of the slice being coded
WCOUNT = {}   # explicit weights coded, by list (0.9.2 bite 4b)


def record_digest(pic, addrs, base):
    """What the parse must recover, as drishti's macroblock records hold it (tests/h264_dec.tcyr computes the same):
    per macroblock its kind (1 I_NxN, 2 Intra_16x16, 3 I_PCM, 4 P_Skip, 5 P, 6 B_Skip, 7 B), mb_type as coded
    (`base` added to an Intra one: 5 in a P slice, 23 in a B slice), its four sub_mb_type, both lists' ref_idx of
    each quarter, and both lists' mvd of each 4x4 block (16 bits each), into ( d * 31 + v + 7 ) mod 2^31."""
    code = {'I4': 1, 'I16': 2, 'PCM': 3, 'PSKIP': 4, 'P': 5, 'BSKIP': 6, 'B': 7}
    d = 0
    for a in addrs:
        m = pic.mbs[a]
        k = m['kind']
        vals = [code[k], (m['mbt'] + base) if k in ('I4', 'I16', 'PCM') else m.get('mbt', 0)]
        vals += list(m.get('subs', [0] * 4)) if k == 'B' and m['mbt'] == 22 else [0] * 4
        intra = k in ('I4', 'I16', 'PCM')
        vals += [0] * 4 if intra else [r or 0 for r in m.get('ref', [0] * 4)]
        vals += [0] * 4 if intra else [r or 0 for r in m.get('ref1', [0] * 4)]
        for lst in ('mvd', 'mvd1'):
            for blk in range(16):
                v = (m.get(lst) or [None] * 16)[blk] if not intra else None
                vals += [(v[0] & 65535) if v else 0, (v[1] & 65535) if v else 0]
        for v in vals:
            d = (d * 31 + v + 7) % 2147483648
    return d


def stream(seed, w, h, nslices, opts):
    """One IDR picture of w x h macroblocks in nslices slices: SPS, PPS, the slices. Returns ( bytes, notes )."""
    rng = random.Random(seed)
    mn = R.read_mn(R.spec_lines())
    lines = R.spec_lines()
    tabs = (R.read_range_lps(lines),) + R.read_trans(lines)
    out = b''
    s = BitWriter()
    s.u(8, 77)                 # profile_idc: Main
    s.u(8, 0)                  # constraint_set0..5_flag, reserved_zero_2bits
    s.u(8, 30 if opts.get('d8x8', 1) else 20)   # level_idc (Table A-4: direct_8x8_inference_flag 0 only below 3)
    s.ue(0)                    # seq_parameter_set_id
    s.ue(0)                    # log2_max_frame_num_minus4
    s.ue(2)                    # pic_order_cnt_type 2: output order = decoding order
    s.ue(4 if opts.get('npics', 1) > 1 else 1)   # max_num_ref_frames (the P pictures' references)
    s.u(1, 0)                  # gaps_in_frame_num_value_allowed_flag
    s.ue(w - 1)                # pic_width_in_mbs_minus1
    s.ue(h - 1)                # pic_height_in_map_units_minus1
    s.u(1, 1)                  # frame_mbs_only_flag
    s.u(1, opts.get('d8x8', 1))   # direct_8x8_inference_flag (0.9.2 cut: 0 makes direct motion per 4x4 block)
    s.u(1, 0)                  # frame_cropping_flag
    s.u(1, 0)                  # vui_parameters_present_flag
    s.u(1, 1)                  # rbsp_stop_one_bit
    while not s.aligned():
        s.u(1, 0)
    out += nal(3, 7, s.to_bytes())
    p = BitWriter()
    p.ue(0)                    # pic_parameter_set_id
    p.ue(0)                    # seq_parameter_set_id
    p.u(1, 1)                  # entropy_coding_mode_flag: CABAC
    p.u(1, 0)                  # bottom_field_pic_order_in_frame_present_flag
    p.ue(0)                    # num_slice_groups_minus1
    p.ue(0)                    # num_ref_idx_l0_default_active_minus1
    p.ue(0)                    # num_ref_idx_l1_default_active_minus1
    p.u(1, 0)                  # weighted_pred_flag
    p.u(2, opts.get('wbi', 0))  # weighted_bipred_idc (0.9.2 bite 4b: 1 explicit, 2 implicit)
    p.se(opts['qp'] - 26)      # pic_init_qp_minus26
    p.se(0)                    # pic_init_qs_minus26
    p.se(opts['cqp'])          # chroma_qp_index_offset
    p.u(1, 1)                  # deblocking_filter_control_present_flag
    p.u(1, 0)                  # constrained_intra_pred_flag
    p.u(1, 0)                  # redundant_pic_cnt_present_flag
    p.u(1, 1)
    while not p.aligned():
        p.u(1, 0)
    out += nal(3, 8, p.to_bytes())
    pic = Pic(w, h)
    n = w * h
    cuts = sorted(rng.sample(range(1, n), nslices - 1)) if nslices > 1 else []
    starts = [0] + cuts
    for si, first in enumerate(starts):
        last = (starts[si + 1] if si + 1 < len(starts) else n) - 1
        bw = BitWriter()
        bw.ue(first)               # first_mb_in_slice
        bw.ue(7)                   # slice_type: I (every slice of the picture)
        bw.ue(0)                   # pic_parameter_set_id
        bw.u(4, 0)                 # frame_num (log2_max_frame_num 4)
        bw.ue(0)                   # idr_pic_id
        bw.u(1, 0)                 # no_output_of_prior_pics_flag
        bw.u(1, 0)                 # long_term_reference_flag
        sqp = opts['qp'] + rng.choice([0, -2, 3])
        bw.se(sqp - opts['qp'])    # slice_qp_delta
        bw.ue(0)                   # disable_deblocking_filter_idc 0
        bw.se(0)                   # slice_alpha_c0_offset_div2
        bw.se(opts['beta'])        # slice_beta_offset_div2
        k = 0
        while not bw.aligned():
            # cabac_alignment_one_bit (one made 0 by request: a stream to refuse)
            bw.u(1, 0 if (opts.get('align0') and k == 0) else 1)
            k += 1
        if opts.get('align0') and k == 0:
            return None, 'the header ended aligned'
        ctx = R.init_ctx(mn, 0, sqp)
        e = Encoder(bw, tabs)
        qp = sqp
        for addr in range(first, last + 1):
            pic.mbs[addr] = {'slice': si}
            qp = code_mb(pic, e, bw, ctx, addr, rng, qp, opts)
            e.terminate(1 if addr == last else 0)   # end_of_slice_flag
        if opts.get('stop0') and si == len(starts) - 1:
            # the stop bit (the flush's last bit) made 0: the slice's last bit read is no longer a stop bit
            bw.bits[-1] = 0
        while not bw.aligned():
            bw.u(1, 0)
        out += nal(3, 5, bw.to_bytes())
    global BTAB
    BTAB = R.b_tables(R.spec_lines())
    for k in range(1, opts.get('npics', 1)):
        out += p_picture(rng, mn, tabs, w, h, k, nslices, opts)
    bnotes = {}
    if opts.get('bpic'):
        k = opts.get('npics', 1)
        data, bpic, bstarts = b_picture(rng, mn, tabs, w, h, k, nslices, opts)
        out += data
        first_slice = range(0, bstarts[1] if len(bstarts) > 1 else w * h)
        bnotes = {'bdigest': record_digest(bpic, first_slice, 23), 'bmbs': len(first_slice)}
    kinds = [pic.mbs[a]['kind'] for a in range(n)]
    if bnotes:
        return out, bnotes
    notes = {'pcm': kinds.count('PCM'), 'i16': kinds.count('I16'), 'i4': kinds.count('I4'),
             'qpd': sum(1 for a in range(n) if pic.mbs[a]['qpd']),
             'cbcr_dc_differ': sum(1 for a in range(n) if pic.mbs[a]['dc'][1] != pic.mbs[a]['dc'][2]),
             'slices': nslices,
             'qpd_at_slice_end': sum(1 for s0 in starts[1:] if pic.mbs[s0 - 1]['qpd'])}
    return out, notes


def p_picture(rng, mn, tabs, w, h, k, nslices, opts):
    """P picture k (frame_num k; POC type 2, every picture a reference, the sliding window over 4), in nslices
    slices, each with its own num_ref_idx_l0_active (1 .. the references there are) and cabac_init_idc."""
    pic = Pic(w, h)
    n = w * h
    cuts = sorted(rng.sample(range(1, n), nslices - 1)) if nslices > 1 else []
    starts = [0] + cuts
    out = b''
    for si, first in enumerate(starts):
        last = (starts[si + 1] if si + 1 < len(starts) else n) - 1
        nref = rng.randrange(1, min(k, 4) + 1)
        if opts.get('badref') and k >= 2:
            nref = 2   # two references there, and one ref_idx_l0 of 2 coded (code_pmb): past the range only
        idc = rng.randrange(3)
        sqp = opts['qp'] + rng.choice([0, -2, 3])
        bw = BitWriter()
        bw.ue(first)               # first_mb_in_slice
        bw.ue(5)                   # slice_type: P (every slice of the picture)
        bw.ue(0)                   # pic_parameter_set_id
        bw.u(4, k)                 # frame_num
        bw.u(1, 1)                 # num_ref_idx_active_override_flag
        bw.ue(nref - 1)            # num_ref_idx_l0_active_minus1
        bw.u(1, 0)                 # ref_pic_list_modification_flag_l0
        if opts.get('lt') and k == 2:
            # (0.9.2 cut, 'lt') P picture 1 made long-term: adaptive marking, mmco 4 (max_long_term_frame_idx_plus1 1)
            # then mmco 3 (difference_of_pic_nums_minus1 0: picNumX = 2 - 1, P picture 1, to long_term_frame_idx 0)
            bw.u(1, 1)             # adaptive_ref_pic_marking_mode_flag
            bw.ue(4)
            bw.ue(1)
            bw.ue(3)
            bw.ue(0)
            bw.ue(0)
            bw.ue(0)               # end
        else:
            bw.u(1, 0)             # adaptive_ref_pic_marking_mode_flag (nal_ref_idc 3): the sliding window
        bw.ue(idc)                 # cabac_init_idc
        bw.se(sqp - opts['qp'])    # slice_qp_delta
        bw.ue(0)                   # disable_deblocking_filter_idc 0
        bw.se(0)                   # slice_alpha_c0_offset_div2
        bw.se(opts['beta'])        # slice_beta_offset_div2
        while not bw.aligned():
            bw.u(1, 1)             # cabac_alignment_one_bit
        ctx = R.init_ctx(mn, 1 + idc, sqp)
        e = Encoder(bw, tabs)
        qp = sqp
        for addr in range(first, last + 1):
            pic.mbs[addr] = {'slice': si}
            qp = code_pmb(pic, e, bw, ctx, addr, rng, qp, opts, nref)
            e.terminate(1 if addr == last else 0)   # end_of_slice_flag
        while not bw.aligned():
            bw.u(1, 0)
        out += nal(3, 1, bw.to_bytes())
    return out


def b_picture(rng, mn, tabs, w, h, k, nslices, opts):
    """A non-reference B picture after the reference frames 0 .. k - 1 (frame_num k; POC type 2 puts it after them),
    in nslices slices, each with its own direct_spatial_mv_pred_flag, list sizes (1 .. the references there are)
    and cabac_init_idc. Returns ( its NAL units, its Pic, its slices' first addresses ). A temporal slice is
    conforming only while list 0 holds every picture the co-located P picture referred to: with the sliding window
    over max_num_ref_frames 4, at most 4 pictures before it (npics <= 4; at 5 the window drops one, and a decoder
    rightly refuses the slice: the 0.9.2 cut's review)."""
    pic = Pic(w, h)
    n = w * h
    cuts = sorted(rng.sample(range(1, n), nslices - 1)) if nslices > 1 else []
    starts = [0] + cuts
    out = b''
    avail = min(k, 4)
    for si, first in enumerate(starts):
        last = (starts[si + 1] if si + 1 < len(starts) else n) - 1
        nref = (rng.randrange(1, avail + 1), rng.randrange(1, avail + 1))
        idc = rng.randrange(3)
        sqp = opts['qp'] + rng.choice([0, -2, 3])
        spatial = rng.randrange(2)
        if 'direct' in opts:
            spatial = opts['direct'][si % len(opts['direct'])]   # (0.9.2 bite 4: each mode in every B picture)
        if spatial == 0:
            # temporal direct (8.4.1.2.3): "RefPicList0 shall contain" the picture the co-located block referred to,
            # any reference of RefPicList1[ 0 ]: the whole of list 0 (0.9.2 bite 4: a shorter one made the stream
            # non-conforming, which drishti refuses)
            nref = (avail, nref[1])
        bw = BitWriter()
        bw.ue(first)               # first_mb_in_slice
        bw.ue(6)                   # slice_type: B (every slice of the picture)
        bw.ue(0)                   # pic_parameter_set_id
        bw.u(4, k)                 # frame_num
        bw.u(1, spatial)           # direct_spatial_mv_pred_flag
        SPATIAL[0] = spatial
        bw.u(1, 1)                 # num_ref_idx_active_override_flag
        bw.ue(nref[0] - 1)         # num_ref_idx_l0_active_minus1
        bw.ue(nref[1] - 1)         # num_ref_idx_l1_active_minus1
        bw.u(1, 0)                 # ref_pic_list_modification_flag_l0
        if opts.get('lt'):
            bw.u(1, 1)             # ref_pic_list_modification_flag_l1: the long-term picture to RefPicList1[ 0 ]
            bw.ue(2)               # modification_of_pic_nums_idc 2
            bw.ue(0)               # long_term_pic_num 0
            bw.ue(3)
        else:
            bw.u(1, 0)             # ref_pic_list_modification_flag_l1
        if opts.get('wbi') == 1:
            # pred_weight_table() (7.3.3.2) for both lists. 8-298 bounds w0 + w1 of a bi-predicted partition to -128 ..
            # 128 (127 at logWD 7): denominators 0 .. 6 keep an inferred weight ( 2^logWD ) at 64 or less, and coded
            # weights in -64 .. 64, so every pair of entries obeys it; offsets over their whole range
            lwd, cwd = rng.randrange(7), rng.randrange(7)
            bw.ue(lwd)             # luma_log2_weight_denom
            bw.ue(cwd)             # chroma_log2_weight_denom
            for X in (0, 1):
                for i in range(nref[X]):
                    lf = 1 if rng.random() < 0.75 else 0
                    bw.u(1, lf)    # luma_weight_lX_flag
                    if lf:
                        bw.se(rng.randint(-64, 64))     # luma_weight_lX
                        bw.se(rng.randint(-128, 127))   # luma_offset_lX
                    cf = 1 if rng.random() < 0.75 else 0
                    bw.u(1, cf)    # chroma_weight_lX_flag
                    if cf:
                        for j in (0, 1):
                            bw.se(rng.randint(-64, 64))     # chroma_weight_lX
                            bw.se(rng.randint(-128, 127))   # chroma_offset_lX
                    WCOUNT['l1' if X else 'l0'] = WCOUNT.get('l1' if X else 'l0', 0) + lf + cf
        bw.ue(idc)                 # cabac_init_idc (nal_ref_idc 0: no dec_ref_pic_marking)
        bw.se(sqp - opts['qp'])    # slice_qp_delta
        bw.ue(0)                   # disable_deblocking_filter_idc 0
        bw.se(0)                   # slice_alpha_c0_offset_div2
        bw.se(opts['beta'])        # slice_beta_offset_div2
        while not bw.aligned():
            bw.u(1, 1)             # cabac_alignment_one_bit
        ctx = R.init_ctx(mn, 1 + idc, sqp)
        e = Encoder(bw, tabs)
        qp = sqp
        for addr in range(first, last + 1):
            pic.mbs[addr] = {'slice': si}
            qp = code_bmb(pic, e, bw, ctx, addr, rng, qp, opts, nref)
            e.terminate(1 if addr == last else 0)   # end_of_slice_flag
        while not bw.aligned():
            bw.u(1, 0)
        out += nal(0, 1, bw.to_bytes())
    return out, pic, starts


CRAFTED = [
    # name, seed, w, h, slices, options
    # (levels past 14 only below QP 26: higher, the inverse transform's intermediate values can pass the range
    # 8.5.12.1 bounds a conforming stream to, where decoders differ legitimately; craft-a once did, at QP 34)
    ('craft-a', 11, 5, 4, 2, {'qp': 22, 'cqp': 0, 'beta': 0, 'pcm': 15, 'qpd': True, 'qpmin': 16, 'qpmax': 26,
                             'big': True}),
    ('craft-b', 23, 6, 4, 3, {'qp': 28, 'cqp': 2, 'beta': -1, 'pcm': 20, 'qpd': True, 'qpmin': 18, 'qpmax': 38,
                             'big': False}),
    ('craft-c', 37, 4, 4, 1, {'qp': 20, 'cqp': -2, 'beta': 1, 'pcm': 25, 'qpd': True, 'qpmin': 14, 'qpmax': 30,
                             'big': True}),
    # CABAC P pictures (0.9.2 bite 2): an IDR picture then P pictures over up to four references, two slices each:
    # skipped macroblocks, every P partition and sub-partition, reference indices, mvds drawn so neighbour sums meet
    # 9.3.3.1.1.7's thresholds, Intra macroblocks (PCM among them) inside P slices
    ('craft-p-a', 101, 5, 4, 2, {'qp': 24, 'cqp': 0, 'beta': 0, 'pcm': 10, 'qpd': True, 'qpmin': 18, 'qpmax': 30,
                                'big': False, 'npics': 5, 'pskip': 0.2, 'pintra': 0.15}),
    ('craft-p-b', 202, 6, 4, 2, {'qp': 22, 'cqp': 1, 'beta': 0, 'pcm': 10, 'qpd': True, 'qpmin': 16, 'qpmax': 28,
                                'big': False, 'npics': 6, 'pskip': 0.1, 'pintra': 0.1}),
    # a CABAC B picture after an IDR picture and P pictures (0.9.2 bite 3): every B mb_type and sub_mb_type, both
    # lists' reference indices and mvds, B_Skip and Intra macroblocks; the parse held to what was coded (bdigest)
    ('craft-b-a', 1303, 8, 6, 2, {'qp': 24, 'cqp': 0, 'beta': 0, 'pcm': 8, 'qpd': True, 'qpmin': 18, 'qpmax': 30,
                                'big': False, 'npics': 4, 'pskip': 0.1, 'pintra': 0.1, 'bpic': True, 'bskip': 0.1,
                                'direct': [1, 0]}),
    ('craft-b-b', 3404, 9, 6, 2, {'qp': 22, 'cqp': 1, 'beta': 0, 'pcm': 8, 'qpd': True, 'qpmin': 16, 'qpmax': 28,
                                'big': False, 'npics': 3, 'pskip': 0.1, 'pintra': 0.08, 'bpic': True, 'bskip': 0.08,
                                'direct': [0, 1]}),
    # weighted B prediction (0.9.2 bite 4b): explicit tables for both lists (list 1's weights, which no JVT vector
    # in scope codes) and implicit weights over four references (pairs of every distance, the 32 / 32 fallbacks)
    # direct_8x8_inference_flag 0 (0.9.2 cut): every 4x4 block of a direct partition its own co-located block, at level
    # 2 (Table A-4 requires 1 from level 3); both direct modes, P pictures with every sub-partition before it
    ('craft-b-d0', 707, 6, 4, 2, {'qp': 24, 'cqp': 0, 'beta': 0, 'pcm': 5, 'qpd': True, 'qpmin': 18, 'qpmax': 30,
                                 'big': False, 'npics': 4, 'pskip': 0.05, 'pintra': 0.05, 'bpic': True, 'bskip': 0.2,
                                 'direct': [0, 1], 'd8x8': 0}),
    # a long-term reference in RefPicList1[ 0 ] (0.9.2 cut, 'lt'): P picture 2 makes P picture 1 long-term (mmco 4,
    # mmco 3), each B slice moves it to list 1's front (modification_of_pic_nums_idc 2): implicit weights fall back to
    # 32 / 32 (8.4.3), spatial direct's colZeroFlag needs a short-term RefPicList1[ 0 ] (8.4.1.2.2)
    ('craft-b-lt', 71, 6, 4, 2, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 5, 'qpd': True, 'qpmin': 20, 'qpmax': 32,
                                'big': False, 'npics': 3, 'pskip': 0.1, 'pintra': 0.05, 'bpic': True, 'bskip': 0.15,
                                'lt': True, 'direct': [0, 1], 'wbi': 2}),
    ('craft-b-lt-w1', 71, 6, 4, 2, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 5, 'qpd': True, 'qpmin': 20, 'qpmax': 32,
                                   'big': False, 'npics': 3, 'pskip': 0.1, 'pintra': 0.05, 'bpic': True,
                                   'bskip': 0.15, 'lt': True, 'direct': [1, 0], 'wbi': 1}),
    ('craft-b-w1', 2505, 6, 4, 2, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 5, 'qpd': True, 'qpmin': 20, 'qpmax': 32,
                                  'big': False, 'npics': 4, 'pskip': 0.1, 'pintra': 0.08, 'bpic': True, 'bskip': 0.1,
                                  'direct': [1, 0], 'wbi': 1}),
    # the same at seed 505: RefPicList1[ 0 ] is a P picture whose first slice has two references and whose last has
    # one, and the temporal slice's co-located blocks in that first slice name its second (8.4.1.2.3: MapColToList0 of
    # the picture THAT slice referred to). ffmpeg keeps one list per picture, the last slice's (h264_direct.c
    # ff_h264_direct_ref_list_init, ref_poc), and maps what it cannot find there to index 0 (fill_colmap, "bogus"):
    # it departs here, where the Vulkan decoder and drishti agree
    ('craft-b-w1-split', 505, 6, 4, 2, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 5, 'qpd': True, 'qpmin': 20,
                                       'qpmax': 32, 'big': False, 'npics': 4, 'pskip': 0.1, 'pintra': 0.08,
                                       'bpic': True, 'bskip': 0.1, 'direct': [1, 0], 'wbi': 1}),
    ('craft-b-w2', 606, 6, 4, 2, {'qp': 24, 'cqp': -1, 'beta': 0, 'pcm': 5, 'qpd': True, 'qpmin': 18, 'qpmax': 30,
                                 'big': False, 'npics': 4, 'pskip': 0.1, 'pintra': 0.08, 'bpic': True, 'bskip': 0.1,
                                 'direct': [0, 1], 'wbi': 2}),
]
REFUSE = [
    ('refuse-align0', 5, 2, 2, 1, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 0, 'qpd': False, 'qpmin': 26, 'qpmax': 26,
                                   'big': False, 'align0': True}),
    ('refuse-level32768', 7, 1, 1, 1, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 0, 'qpd': False, 'qpmin': 26,
                                       'qpmax': 26, 'big': False, 'level': 32768}),
    ('refuse-stop0', 3, 2, 1, 1, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 0, 'qpd': False, 'qpmin': 26, 'qpmax': 26,
                                  'big': False, 'stop0': True}),
    ('refuse-refidx', 9, 2, 2, 1, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 0, 'qpd': False, 'qpmin': 26, 'qpmax': 26,
                                   'big': False, 'npics': 3, 'pskip': 0.0, 'pintra': 0.0, 'badref': True}),
]


def bounds():
    """Each value encoded alone from contexts of initialisation type t at QP 26 (bin 0's ctxIdxInc 0), then
    EncodeFlush: mb_qp_delta 25 and -26 (7.4.5: -( 26 + QpBdOffsetY / 2 ) .. +( 25 + QpBdOffsetY / 2 ), 8 bits) and
    26, -27 past them; mvd_l0[ ][ ][ 0 ] 32767 and -32768 (7.4.5.1's range in quarter samples) and 32768, -32769;
    the first coefficient of a luma 4x4 block (ctxBlockCat 2) at 32767 and -32768 and 32768, -32769 (8-bit
    levels within -2^( 7 + bitDepth ) .. 2^( 7 + bitDepth ) - 1: 8.5.12's constraint). Prints bnd( kind, t, value,
    valid, HEX ): kind 0 mb_qp_delta, 1 mvd, 2 level; valid 1 in range, 0 out of range and its bin string refused
    where it is read, 2 out of range but a complete bin string of the binarization (mb_qp_delta 26 is Table 9-3's
    51: drishti reads U strings to 52, the range is the macroblock layer's check)."""
    lines = R.spec_lines()
    mn = R.read_mn(lines)
    tabs = (R.read_range_lps(lines),) + R.read_trans(lines)
    print('    # h264_cabac_enc_ref.py --bounds: bnd(kind 0 mb_qp_delta / 1 mvd / 2 level, init type, value, valid, HEX);')
    print('    #   valid 1 in range, 0 refused where read, 2 a complete bin string out of range (the caller refuses it)')
    cases = [(0, 0, 25, 1), (0, 0, -26, 1), (0, 0, 26, 2), (0, 0, -27, 0),
             (1, 1, 32767, 1), (1, 1, -32768, 1), (1, 1, 32768, 0), (1, 1, -32769, 0),
             (2, 0, 32767, 1), (2, 0, -32768, 1), (2, 0, 32768, 0), (2, 0, -32769, 0)]
    for kind, t, v, valid in cases:
        bw = BitWriter()
        e = Encoder(bw, tabs)
        ctx = R.init_ctx(mn, t, 26)
        if kind == 0:
            k = 2 * v - 1 if v > 0 else -2 * v   # Table 9-3's mapping
            for i in range(k):
                e.decision(ctx[60 + (0 if i == 0 else (2 if i == 1 else 3))], 1)
            e.decision(ctx[60 + (0 if k == 0 else (2 if k == 1 else 3))], 0)
        elif kind == 1:
            enc_mvd(e, ctx, 0, 0, v)
        else:
            enc_residual(e, ctx, 2, 0, [v] + [0] * 15, 0, 15)
        e.terminate(1)
        while not bw.aligned():
            bw.u(1, 0)
        print('    bnd(%d, %d, %d, %d, "%s");' % (kind, t, v, valid, bw.to_bytes().hex()))


def main():
    if '--bounds' in sys.argv:
        bounds()
        return
    d = sys.argv[1]
    os.makedirs(d, exist_ok=True)
    only = sys.argv[sys.argv.index('--only') + 1].split(',') if '--only' in sys.argv else None
    for name, seed, w, h, ns, opts in CRAFTED + REFUSE:
        if only is not None and name not in only:
            continue
        data, notes = stream(seed, w, h, ns, opts)
        tries = 0
        while data is None and tries < 50:
            # (an aligned header has no cabac_alignment_one_bit to make 0: the next seed)
            seed += 1000
            tries += 1
            data, notes = stream(seed, w, h, ns, opts)
        if data is None:
            print(name, 'NOT MADE:', notes)
            continue
        open(os.path.join(d, name + '.264'), 'wb').write(data)
        print(name, len(data), notes)
    print('B mb_types', dict(sorted(BCOUNT.items())))
    print('B sub_mb_types', dict(sorted(SUBCOUNT.items())))
    print('direct predictions (spatial, kind)', dict(sorted(DCOUNT.items())))
    print('explicit B weights coded (luma + chroma flags set)', dict(sorted(WCOUNT.items())))
    print('P mb_types', dict(sorted(PCOUNT.items())), 'mvd sums at the thresholds',
          dict((k, SUMS.get(k, 0)) for k in (2, 3, 32, 33)), 'past 32', sum(v for k, v in SUMS.items() if k > 32))


if __name__ == '__main__':
    main()
