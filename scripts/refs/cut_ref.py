#!/usr/bin/env python3
"""cut_ref.py — key frames and THE SCENE CUT, checked from outside the encoder (0.8.10 bite 6; make conformance).

The spec decides no key frame: drishti's rules are its own (src/av1_enc.cyr, KEY FRAMES). This holds a stream to
them with nothing of drishti's: the pictures enc-check reports as key frames, libaom's RD cost from libaom's source
(av1/encoder/rd.c: av1_compute_rd_mult_based_on_qindex at an inter frame's def_inter_rd_multiplier, in doubles as
libaom computes it, then av1_compute_rd_mult's bit depth scaling; RDCOST from av1/encoder/rd.h; the distortion in
libaom's pixel units, a sum of squares scaled to 8 bits and times 16), libaom's own DC quantizer tables
(av1/common/quant_common.c), and the pictures aomdec decodes.

  --keys FR KEYINT KEYS TRIALS: KEYS the pictures coded as key frames ('0 8 16'), TRIALS 'k:kept,...' or '-' (the
      pictures tried as scene cuts, and 1 when the key frame was kept). Every key frame the interval schedules —
      picture 0, and with KEYINT > 0 the picture KEYINT after the last key frame of either kind — must be one and must
      not have been tried; any other key frame must be a trial that kept it; a trial that kept it must be one. Prints
      'keys ok N' (N key frames) or 'keys MISMATCH ...'.
  --trials W H BD FMT SRC DEC IVF TRIALS [RECODED]: TRIALS 'k:q:ib:is:kb:ks:kept,...', RECODED the pictures CBR coded
      again ('k,k,...' or '-'). For each trial: the attempt kept is the one whose RD cost at qindex q is lower — the
      key frame only when strictly lower; and, for a picture not coded again, the kept attempt's bits are its temporal
      unit's and its squared error DEC's picture k against SRC's (raw clips: FMT 0 monochrome, 1 4:2:0, 2 4:2:2, 3
      4:4:4; one byte a sample at BD 8, two little-endian above). Prints 'trials ok N' or 'trials MISMATCH ...'.
  --ibc-trials ...: --trials' arguments for INTRA BLOCK COPY's trials (0.8.10 bite 8), 'k:q:nb:ns:ib:is:kept' — the
      key frame coded without, then with allow_intrabc — held the same way at libaom's KEY frame multiplier
      (def_kf_rd_multiplier, 3.3 + 0.0015 q): the attempt with it kept only when its RD cost is strictly lower.
  --slice IVF K OUT: OUT, the IVF of IVF's temporal units from picture K on — what a decoder starting there reads.
"""
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_dc(path):
    src = open(path).read()

    def table(name):
        body = re.search(name + r'\[QINDEX_RANGE\] = \{(.*?)\};', src, re.S).group(1)
        v = [int(x) for x in re.findall(r'-?\d+', body)]
        assert len(v) == 256, (name, len(v))
        return v
    return {8: table('dc_qlookup_QTX'), 10: table('dc_qlookup_10_QTX'), 12: table('dc_qlookup_12_QTX')}


def rd_mult_inter(dc, bd, qindex, kf=False):
    """libaom av1_compute_rd_mult_based_on_qindex for an inter frame (neither key, golden nor alt-ref) — or, with kf,
    a key frame (def_kf_rd_multiplier, 3.3 for 3.2; 0.8.10 bite 8) — then av1_compute_rd_mult's scaling to the bit
    depth; at least 1"""
    q = dc[bd][qindex]
    rdmult = int(float(q * q) * ((3.3 if kf else 3.2) + (0.0015 * float(q))))
    if bd == 10:
        rdmult = (rdmult + 8) >> 4
    elif bd == 12:
        rdmult = (rdmult + 128) >> 8
    return max(rdmult, 1)


def rd_cost(dc, bd, qindex, bits, sse, kf=False):
    """RDCOST( rdmult, rate, dist ): rate in 1/512 bits (AV1_PROB_COST_SHIFT 9), dist the sum of squares rounded to
    8 bits and times 16 (libaom's pixel distortion), times 2^RDDIV_BITS (7)"""
    rate = bits << 9
    sh = 2 * (bd - 8)
    dist = sse if sh == 0 else ((sse + (1 << (sh - 1))) >> sh)
    dist <<= 4
    return ((rate * rd_mult_inter(dc, bd, qindex, kf) + 256) >> 9) + (dist << 7)


def ivf_tus(path):
    b = open(path, 'rb').read()
    hl = struct.unpack('<H', b[6:8])[0]
    p, out = hl, []
    while p + 12 <= len(b):
        n = struct.unpack('<I', b[p:p + 4])[0]
        out.append((b[p:p + 12], b[p + 12:p + 12 + n]))
        p += 12 + n
    return b[:hl], out


def picture_bytes(w, h, bd, fmt):
    cw, ch = (w + 1) >> 1, (h + 1) >> 1
    n = {0: w * h, 1: w * h + 2 * cw * ch, 2: w * h + 2 * cw * h, 3: 3 * w * h}[fmt]
    return n * (1 if bd == 8 else 2)


def sse_of(a, b, bd):
    if bd == 8:
        return sum((x - y) * (x - y) for x, y in zip(a, b))
    va = struct.unpack('<%dH' % (len(a) // 2), a)
    vb = struct.unpack('<%dH' % (len(b) // 2), b)
    return sum((x - y) * (x - y) for x, y in zip(va, vb))


def keys(args):
    fr, keyint = int(args[0]), int(args[1])
    ks = set(int(k) for k in args[2].split())
    trials = {}
    if args[3] != '-':
        for item in args[3].split(','):
            k, kept = (int(v) for v in item.split(':'))
            trials[k] = kept
    last = 0
    for k in range(fr):
        scheduled = k == 0 or (keyint > 0 and k - last >= keyint)
        if scheduled:
            if k not in ks:
                return 'keys MISMATCH picture %d: the interval schedules a key frame, the stream has none' % k
            if k in trials:
                return 'keys MISMATCH picture %d: a scheduled key frame was tried as a scene cut' % k
        elif k in ks and trials.get(k) != 1:
            return 'keys MISMATCH picture %d: a key frame neither scheduled nor a trial that kept one' % k
        elif k not in ks and trials.get(k) == 1:
            return 'keys MISMATCH picture %d: a trial kept a key frame the stream does not have' % k
        if k in ks:
            last = k
    return 'keys ok %d' % len(ks)


def trials(dc, args, kf=False):
    w, h, bd, fmt = (int(v) for v in args[:4])
    src, dec, ivf, spec = args[4], args[5], args[6], args[7]
    recoded = set() if len(args) < 9 or args[8] == '-' else set(int(k) for k in args[8].split(','))
    pb = picture_bytes(w, h, bd, fmt)
    s = open(src, 'rb').read()
    d = open(dec, 'rb').read()
    _, tus = ivf_tus(ivf)
    n = 0
    for item in spec.split(','):
        k, q, ib, i_s, kb, ks, kept = (int(v) for v in item.split(':'))
        want = 1 if rd_cost(dc, bd, q, kb, ks, kf) < rd_cost(dc, bd, q, ib, i_s, kf) else 0
        if kept != want:
            a, b = ('with intra block copy', 'without') if kf else ('key frame', 'inter frame')
            return 'trials MISMATCH picture %d: kept the attempt %s, the lower RD cost is the %s one\'s' % (
                k, a if kept else b, a if want else b)
        if k not in recoded:
            bits = len(tus[k][1]) * 8
            if (kb if kept else ib) != bits:
                return 'trials MISMATCH picture %d: the kept attempt %d bits, its temporal unit %d' % (
                    k, kb if kept else ib, bits)
            e = sse_of(s[k * pb:(k + 1) * pb], d[k * pb:(k + 1) * pb], bd)
            if (ks if kept else i_s) != e:
                return 'trials MISMATCH picture %d: the kept attempt\'s squared error %d, aomdec\'s picture %d' % (
                    k, ks if kept else i_s, e)
        n += 1
    return 'trials ok %d' % n


def slice_ivf(args):
    hdr, tus = ivf_tus(args[0])
    k0 = int(args[1])
    out = bytearray(hdr)
    struct.pack_into('<I', out, 24, len(tus) - k0)      # the IVF header's frame count
    for th, tu in tus[k0:]:
        out += th + tu
    open(args[2], 'wb').write(out)
    return 'sliced %d' % (len(tus) - k0)


def main():
    src = os.path.join(ROOT, 'ref', 'aom', 'av1', 'common', 'quant_common.c')
    if '--src' in sys.argv:
        i = sys.argv.index('--src')
        src = sys.argv[i + 1]
        del sys.argv[i:i + 2]
    op = sys.argv[1] if len(sys.argv) > 1 else ''
    if op == '--keys':
        print(keys(sys.argv[2:]))
    elif op == '--trials':
        print(trials(load_dc(src), sys.argv[2:]))
    elif op == '--ibc-trials':
        print(trials(load_dc(src), sys.argv[2:], True))
    elif op == '--slice':
        print(slice_ivf(sys.argv[2:]))
    else:
        # the known answers tests/av1_enc_key.tcyr holds av1_enc_cut_cost to: libaom's arithmetic, its tables
        dc = load_dc(src)
        for bd, q, bits, sse in ((8, 120, 1000, 0), (10, 120, 0, 4096), (8, 255, 34512, 701357), (8, 0, 1, 1),
                                 (12, 200, 25000, 123456789), (10, 60, 777, 5555)):
            print('cut cost bd %2d q %3d bits %6d sse %9d: rdmult %8d, cost %d' % (
                bd, q, bits, sse, rd_mult_inter(dc, bd, q), rd_cost(dc, bd, q, bits, sse)))


if __name__ == '__main__':
    main()
