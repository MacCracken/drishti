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
        if n is not None and pic.mbs[n]['kind'] != 'PCM' and pic.mbs[n]['cmode'] != 0:
            t += 1
    return t


def inc_qpd(pic, addr):
    """9.3.3.1.1.5: prevMbAddr, the macroblock before in decoding order within the slice."""
    prev = addr - 1 if addr > 0 else None
    if prev is None or prev not in pic.mbs or pic.mbs[prev]['slice'] != pic.mbs[addr]['slice']:
        return 0
    m = pic.mbs[prev]
    if m['kind'] == 'PCM':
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
        if (m['cbp_l'] >> b) & 1:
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
        elif n is None:
            t.append(0)
        elif binidx == 0 and pic.mbs[n]['cbp_c'] == 0:
            t.append(0)
        elif binidx == 1 and pic.mbs[n]['cbp_c'] != 2:
            t.append(0)
        else:
            t.append(1)
    return t[0] + 2 * t[1] + (4 if binidx == 1 else 0)


def inc_cbf(pic, addr, cat, blk=0, c=0):
    """9.3.3.1.1.9 for ctxBlockCat 0..4 (the current macroblock is Intra: an unavailable mbAddrN counts 1)."""
    t = []
    for w in (0, 1):
        if cat in (0, 3):
            n = pic.nb_mb(addr, w)
            trans = None
            if n is not None:
                m = pic.mbs[n]
                if cat == 0 and m['kind'] == 'I16':
                    trans = m['dc'][0]
                if cat == 3 and m['kind'] != 'PCM' and m['cbp_c'] != 0:
                    trans = m['dc'][1 + c]
        elif cat == 4:
            n, bn = pic.nb_chroma(addr, blk, w)
            trans = None
            if n is not None:
                m = pic.mbs[n]
                if m['kind'] != 'PCM' and m['cbp_c'] == 2:
                    trans = 1 if m['cac'][c][bn] else 0
        else:
            n, bn = pic.nb_luma(addr, blk, w)
            trans = None
            if n is not None:
                m = pic.mbs[n]
                if m['kind'] != 'PCM' and (m['cbp_l'] >> (bn >> 2)) & 1:
                    trans = 1 if m['luma'][bn] else 0
        if n is None:
            t.append(1)
        elif pic.mbs[n]['kind'] == 'PCM':
            t.append(1)
        elif trans is None:
            t.append(0)
        else:
            t.append(trans)
    return t[0] + 2 * t[1]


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


def code_mb(pic, e, bw, ctx, addr, rng, qp_pred, opts):
    """One macroblock of an I slice, its choices random within what decoders must accept; returns its QPY."""
    m = pic.mbs[addr]
    x, y = addr % pic.w, addr // pic.w
    a = pic.nb_mb(addr, 0)
    b = pic.nb_mb(addr, 1)
    d = (addr - pic.w - 1) if (x > 0 and y > 0) else None
    d = d if pic.avail(d, addr) else None
    kind = rng.choices(['PCM', 'I16', 'I4'], weights=[opts['pcm'], 35, 50])[0]
    m.update(kind=kind, cbp_l=0, cbp_c=0, cmode=0, qpd=0, dc=[0, 0, 0], luma=[0] * 16, cac=[[0] * 4, [0] * 4])
    # mb_type: bin 0 (ctxIdx 3 + inc), then the rest (Table 9-36, ctxIdxInc as Table 9-39)
    if kind == 'I4':
        e.decision(ctx[3 + inc_mb_type(pic, addr)], 0)
    elif kind == 'PCM':
        e.decision(ctx[3 + inc_mb_type(pic, addr)], 1)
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
        e.decision(ctx[3 + inc_mb_type(pic, addr)], 1)
        e.terminate(0)
        e.decision(ctx[3 + 3], 1 if cl else 0)
        e.decision(ctx[3 + 4], 1 if cc else 0)
        if cc:
            e.decision(ctx[3 + 5], 1 if cc == 2 else 0)
        e.decision(ctx[3 + 6], mode >> 1)
        e.decision(ctx[3 + 7], mode & 1)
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
    if kind == 'I4':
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
    s.u(8, 30)                 # level_idc
    s.ue(0)                    # seq_parameter_set_id
    s.ue(0)                    # log2_max_frame_num_minus4
    s.ue(2)                    # pic_order_cnt_type 2: output order = decoding order
    s.ue(1)                    # max_num_ref_frames
    s.u(1, 0)                  # gaps_in_frame_num_value_allowed_flag
    s.ue(w - 1)                # pic_width_in_mbs_minus1
    s.ue(h - 1)                # pic_height_in_map_units_minus1
    s.u(1, 1)                  # frame_mbs_only_flag
    s.u(1, 1)                  # direct_8x8_inference_flag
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
    p.u(2, 0)                  # weighted_bipred_idc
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
    kinds = [pic.mbs[a]['kind'] for a in range(n)]
    notes = {'pcm': kinds.count('PCM'), 'i16': kinds.count('I16'), 'i4': kinds.count('I4'),
             'qpd': sum(1 for a in range(n) if pic.mbs[a]['qpd']),
             'cbcr_dc_differ': sum(1 for a in range(n) if pic.mbs[a]['dc'][1] != pic.mbs[a]['dc'][2]),
             'slices': nslices,
             'qpd_at_slice_end': sum(1 for s0 in starts[1:] if pic.mbs[s0 - 1]['qpd'])}
    return out, notes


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
]
REFUSE = [
    ('refuse-align0', 5, 2, 2, 1, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 0, 'qpd': False, 'qpmin': 26, 'qpmax': 26,
                                   'big': False, 'align0': True}),
    ('refuse-level32768', 7, 1, 1, 1, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 0, 'qpd': False, 'qpmin': 26,
                                       'qpmax': 26, 'big': False, 'level': 32768}),
    ('refuse-stop0', 3, 2, 1, 1, {'qp': 26, 'cqp': 0, 'beta': 0, 'pcm': 0, 'qpd': False, 'qpmin': 26, 'qpmax': 26,
                                  'big': False, 'stop0': True}),
]


def main():
    d = sys.argv[1]
    os.makedirs(d, exist_ok=True)
    for name, seed, w, h, ns, opts in CRAFTED + REFUSE:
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


if __name__ == '__main__':
    main()
