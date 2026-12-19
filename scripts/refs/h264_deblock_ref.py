#!/usr/bin/env -S python3 -I
"""Spec-literal port of the H.264 deblocking filter for pictures of intra macroblocks (ITU-T Rec. H.264 (06/2026)
8.7), the known answers tests/h264_deblock.tcyr holds drishti's src/h264_deblock.cyr to.

Written from the spec, not from drishti: the spec's names and order, nothing optimised.
  8.7      the macroblock loop in address order; filterLeftMbEdgeFlag / filterTopMbEdgeFlag /
           filterInternalEdgesFlag from disable_deblocking_filter_idc (2: a neighbour in another slice is not
           available); luma edges 0, 4, 8, 12 vertical then horizontal (transform_size_8x8_flag 0), chroma edges 0
           and 4 at ChromaArrayType 1
  8.7.1    the eight samples across an edge (8-442 - 8-449), MbaffFrameFlag 0
  8.7.2    chroma bS from the luma edge, filterOffsetA / B of q0's slice, qPp / qPq (I_PCM: QPY 0), and
  8.7.2.1  bS for intra macroblocks in frames: 4 on a macroblock edge, else 3 (the inter cases come with 0.9.1)
  8.7.2.2  qPav, indexA / indexB, alpha / beta (Table 8-16), filterSamplesFlag
  8.7.2.3  bS < 4 (Table 8-17's tC0, tC, the delta, p'1 / q'1 for luma)
  8.7.2.4  bS 4 (the strong filter, chroma's p'0 / q'0 only)
at 8-bit samples. Tables 8-16 and 8-17 are images in the PDF, lost from its text layer: they were read from the
rendered page (and are checked here for the shape the spec gives them).

  8.7.2.1  for B partitions (0.9.2 bite 4, bS_b): the reference pictures and motion vectors of two inter
           partitions, either list, one or two vectors each

  --answers   print the known answers as Cyrius calls
  --bs-b      print 8.7.2.1's bS for pairs of B partitions as Cyrius calls
  --check     run the port's own checks and exit
"""
import random
import sys

BitDepth = 8


def Clip3(lo, hi, x):
    return lo if x < lo else hi if x > hi else x


def Clip1(x):
    return Clip3(0, (1 << BitDepth) - 1, x)


# Table 8-16, indexA / indexB 0..51 (0..15 are 0)
ALPHA = [0] * 16 + [4, 4, 5, 6, 7, 8, 9, 10, 12, 13,
                    15, 17, 20, 22, 25, 28, 32, 36, 40, 45, 50, 56, 63, 71, 80, 90, 101, 113, 127, 144, 162, 182, 203,
                    226, 255, 255]
BETA = [0] * 16 + [2, 2, 2, 3, 3, 3, 3, 4, 4, 4,
                   6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13, 14, 14, 15, 15, 16, 16, 17, 17, 18, 18]
# Table 8-17, t'C0 for bS 1, 2, 3, indexA 0..51
TC0 = {
    1: [0] * 23 + [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 6, 6, 7, 8, 9, 10, 11, 13],
    2: [0] * 21 + [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 5, 5, 6, 7, 8, 8, 10, 11, 12, 13, 15,
                   17],
    3: [0] * 17 + [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 6, 6, 7, 8, 9, 10, 11, 13, 14, 16,
                   18, 20, 23, 25],
}

QPC_TABLE = {30: 29, 31: 30, 32: 31, 33: 32, 34: 32, 35: 33, 36: 34, 37: 34, 38: 35, 39: 35, 40: 36, 41: 36,
             42: 37, 43: 37, 44: 37, 45: 38, 46: 38, 47: 38, 48: 39, 49: 39, 50: 39, 51: 39}   # Table 8-15


def QPC_of(QPY, qPOffset):   # 8.5.8, (8-311), QpBdOffsetC 0
    qPI = Clip3(0, 51, QPY + qPOffset)
    return qPI if qPI < 30 else QPC_TABLE[qPI]


def filter_set(p, q, chromaEdgeFlag, bS, filterOffsetA, filterOffsetB, qPp, qPq):
    """8.7.2 from the point bS, filterOffsetA / B and qPp / qPq are known: p[ 0..3 ], q[ 0..3 ] in; (p'[ 0..2 ],
    q'[ 0..2 ], filterSamplesFlag) out. ChromaArrayType 1 (chromaStyleFilteringFlag = chromaEdgeFlag)."""
    # 8.7.2.2
    qPav = (qPp + qPq + 1) >> 1   # (8-453)
    indexA = Clip3(0, 51, qPav + filterOffsetA)   # (8-454)
    indexB = Clip3(0, 51, qPav + filterOffsetB)   # (8-455)
    alpha = ALPHA[indexA] * (1 << (BitDepth - 8))   # (8-456) / (8-458)
    beta = BETA[indexB] * (1 << (BitDepth - 8))   # (8-457) / (8-459)
    filterSamplesFlag = (bS != 0 and abs(p[0] - q[0]) < alpha and abs(p[1] - p[0]) < beta and
                         abs(q[1] - q[0]) < beta)   # (8-460)
    chromaStyleFilteringFlag = chromaEdgeFlag   # (8-450), ChromaArrayType != 3
    pp = [p[0], p[1], p[2]]
    qq = [q[0], q[1], q[2]]
    if not filterSamplesFlag:   # (8-451), (8-452)
        return pp, qq, 0
    ap = abs(p[2] - p[0])   # (8-463)
    aq = abs(q[2] - q[0])   # (8-464)
    if bS < 4:   # 8.7.2.3
        tC0 = TC0[bS][indexA] * (1 << (BitDepth - 8))   # (8-461) / (8-462)
        if not chromaStyleFilteringFlag:
            tC = tC0 + (1 if ap < beta else 0) + (1 if aq < beta else 0)   # (8-465)
        else:
            tC = tC0 + 1   # (8-466)
        delta = Clip3(-tC, tC, ((((q[0] - p[0]) << 2) + (p[1] - q[1]) + 4) >> 3))   # (8-467)
        pp[0] = Clip1(p[0] + delta)   # (8-468)
        qq[0] = Clip1(q[0] - delta)   # (8-469)
        if not chromaStyleFilteringFlag and ap < beta:
            pp[1] = p[1] + Clip3(-tC0, tC0, (p[2] + ((p[0] + q[0] + 1) >> 1) - (p[1] << 1)) >> 1)   # (8-470)
        if not chromaStyleFilteringFlag and aq < beta:
            qq[1] = q[1] + Clip3(-tC0, tC0, (q[2] + ((p[0] + q[0] + 1) >> 1) - (q[1] << 1)) >> 1)   # (8-472)
    else:   # 8.7.2.4
        if not chromaStyleFilteringFlag and ap < beta and abs(p[0] - q[0]) < ((alpha >> 2) + 2):   # (8-476)
            pp[0] = (p[2] + 2 * p[1] + 2 * p[0] + 2 * q[0] + q[1] + 4) >> 3   # (8-477)
            pp[1] = (p[2] + p[1] + p[0] + q[0] + 2) >> 2   # (8-478)
            pp[2] = (2 * p[3] + 3 * p[2] + p[1] + p[0] + q[0] + 4) >> 3   # (8-479)
        else:
            pp[0] = (2 * p[1] + p[0] + q[1] + 2) >> 2   # (8-480)
        if not chromaStyleFilteringFlag and aq < beta and abs(p[0] - q[0]) < ((alpha >> 2) + 2):   # (8-483)
            qq[0] = (p[1] + 2 * p[0] + 2 * q[0] + 2 * q[1] + q[2] + 4) >> 3   # (8-484)
            qq[1] = (p[0] + q[0] + q[1] + q[2] + 2) >> 2   # (8-485)
            qq[2] = (2 * q[3] + 3 * q[2] + q[1] + q[0] + p[0] + 4) >> 3   # (8-486)
        else:
            qq[0] = (2 * q[1] + q[0] + p[1] + 2) >> 2   # (8-487)
    return pp, qq, 1


def luma4x4BlkIdx(x, y):   # 6.4.13.1
    return 8 * (y // 8) + 4 * (x // 8) + 2 * ((y % 8) // 4) + ((x % 8) // 4)


def bS_luma(W, mbs, xq, yq, xp, yp):
    """8.7.2.1 for the luma samples q0 at ( xq, yq ) and p0 at ( xp, yp ) of a frame (MbaffFrameFlag 0, so
    mixedModeEdgeFlag 0), P pictures: an Intra side gives 4 on a macroblock edge and 3 inside one; else 2 when the 4x4
    luma transform block of p0 or of q0 holds non-zero coefficients (transform_size_8x8_flag 0); else 1 when the
    partitions of p0 and q0 use different reference PICTURES (NOTE 1: which picture, not which index) — one motion
    vector each, list 0 — or their vectors differ by 4 or more quarter samples in either component; else 0. The
    partition holding a sample: with transform_size_8x8_flag (t8) the transform block is the 8x8 one; its 8x8 quarter's reference picture (ref[ luma8x8BlkIdx ]), its 4x4 block's vector
    (mv[ luma4x4BlkIdx ]); an inter macroblock's record gives both, and tc[ luma4x4BlkIdx ] its blocks' counts."""
    mq = (yq // 16) * W + xq // 16
    mp = (yp // 16) * W + xp // 16
    mb_edge = mq != mp
    if not mbs[mq].get('inter') or not mbs[mp].get('inter'):
        return 4 if mb_edge else 3
    bq = luma4x4BlkIdx(xq % 16, yq % 16)
    bp = luma4x4BlkIdx(xp % 16, yp % 16)
    def coded(m, b):
        if m.get('t8'):
            return any(m['tc'][4 * (b // 4) + k] != 0 for k in range(4))   # the 8x8 luma transform block
        return m['tc'][b] != 0
    if coded(mbs[mq], bq) or coded(mbs[mp], bp):
        return 2
    rq = mbs[mq]['ref'][2 * ((yq % 16) // 8) + (xq % 16) // 8]
    rp = mbs[mp]['ref'][2 * ((yp % 16) // 8) + (xp % 16) // 8]
    if rq != rp:
        return 1
    (mxq, myq), (mxp, myp) = mbs[mq]['mv'][bq], mbs[mp]['mv'][bp]
    if abs(mxq - mxp) >= 4 or abs(myq - myp) >= 4:
        return 1
    return 0


def deblock_picture(W, H, S, mbs, cqp_cb, cqp_cr):
    """8.7 on a picture of W x H macroblocks: S = [ Y, Cb, Cr ] (lists of rows, modified in place); mbs[ addr ] =
    dict(slice, idc, offA, offB, qp, pcm) (offA / offB are FilterOffsetA / B: twice the _div2), Intra unless it has
    inter True, with tc[ 16 ], ref[ 4 ] and mv[ 16 ] (bS_luma)."""
    def qPz(addr, chroma, iCbCr):   # 8.7.2
        qpy = 0 if mbs[addr]['pcm'] else mbs[addr]['qp']
        if not chroma:
            return qpy
        return QPC_of(qpy, cqp_cb if iCbCr == 0 else cqp_cr)

    def edge(CurrMbAddr, chromaEdgeFlag, iCbCr, verticalEdgeFlag, E):
        """8.7.1 for the nE locations E[ k ] = (xEk, yEk)."""
        s = S[0] if not chromaEdgeFlag else S[1 + iCbCr]
        xI, yI = (CurrMbAddr % W) * 16, (CurrMbAddr // W) * 16   # 6.4.1
        xP, yP = (xI, yI) if not chromaEdgeFlag else (xI // 2, (yI + 2 - 1) // 2)
        dy = 1   # fieldModeInFrameFilteringFlag 0
        for (xE, yE) in E:
            if verticalEdgeFlag:
                q = [s[yP + dy * yE][xP + xE + i] for i in range(4)]   # (8-442)
                p = [s[yP + dy * yE][xP + xE - i - 1] for i in range(4)]   # (8-443)
                pz = (xP + xE - 1, yP + dy * yE)   # where p0 lies
            else:
                q = [s[yP + dy * (yE + i) - (yE % 2)][xP + xE] for i in range(4)]   # (8-444)
                p = [s[yP + dy * (yE - i - 1) - (yE % 2)][xP + xE] for i in range(4)]   # (8-445)
                pz = (xP + xE, yP + dy * (yE - 1) - (yE % 2))
            # bS (8.7.2.1): luma from q0 and p0's places; a chroma set takes the bS of the luma set of the same
            # direction holding luma sample ( SubWidthC * x, SubHeightC * y ), ( x, y ) its chroma q0 (8.7.2): that
            # luma sample is that set's q0, and its p0 the sample before it
            if not chromaEdgeFlag:
                xq, yq = (xP + xE, yP + dy * yE)
                bS = bS_luma(W, mbs, xq, yq, pz[0], pz[1])
            else:
                xq, yq = 2 * (xP + xE), 2 * (yP + dy * yE)
                bS = bS_luma(W, mbs, xq, yq, xq - 1, yq) if verticalEdgeFlag else bS_luma(W, mbs, xq, yq, xq, yq - 1)
            # the macroblocks of p0 and q0 (6.4.1 inverted); filterOffsetA / B are q0's slice's
            unit = 16 if not chromaEdgeFlag else 8
            mb_p = (pz[1] // unit) * W + (pz[0] // unit)
            mb_q = CurrMbAddr
            pp, qq, _ = filter_set(p, q, chromaEdgeFlag, bS, mbs[mb_q]['offA'], mbs[mb_q]['offB'],
                                   qPz(mb_p, chromaEdgeFlag, iCbCr), qPz(mb_q, chromaEdgeFlag, iCbCr))
            for i in range(3):
                if verticalEdgeFlag:
                    s[yP + dy * yE][xP + xE + i] = qq[i]   # (8-446)
                    s[yP + dy * yE][xP + xE - i - 1] = pp[i]   # (8-447)
                else:
                    s[yP + dy * (yE + i) - (yE % 2)][xP + xE] = qq[i]   # (8-448)
                    s[yP + dy * (yE - i - 1) - (yE % 2)][xP + xE] = pp[i]   # (8-449)

    for CurrMbAddr in range(W * H):
        mb = mbs[CurrMbAddr]
        # 6.4.11.1 (6.4.8: here every macroblock is decoded; "available" for idc 2 means in the same slice)
        mbAddrA = CurrMbAddr - 1 if CurrMbAddr % W != 0 else None
        mbAddrB = CurrMbAddr - W if CurrMbAddr >= W else None
        availA = mbAddrA is not None and mbs[mbAddrA]['slice'] == mb['slice']
        availB = mbAddrB is not None and mbs[mbAddrB]['slice'] == mb['slice']
        filterInternalEdgesFlag = mb['idc'] != 1
        filterLeftMbEdgeFlag = not (CurrMbAddr % W == 0 or mb['idc'] == 1 or (mb['idc'] == 2 and not availA))
        filterTopMbEdgeFlag = not (CurrMbAddr < W or mb['idc'] == 1 or (mb['idc'] == 2 and not availB))
        # luma: vertical edges left to right, then horizontal top to bottom
        if filterLeftMbEdgeFlag:
            edge(CurrMbAddr, 0, 0, 1, [(0, k) for k in range(16)])
        if filterInternalEdgesFlag:
            for xE in (8,) if mb.get('t8') else (4, 8, 12):   # 4 and 12 "when transform_size_8x8_flag is equal to 0"
                edge(CurrMbAddr, 0, 0, 1, [(xE, k) for k in range(16)])
        if filterTopMbEdgeFlag:
            edge(CurrMbAddr, 0, 0, 0, [(k, 0) for k in range(16)])
        if filterInternalEdgesFlag:
            for yE in (8,) if mb.get('t8') else (4, 8, 12):
                edge(CurrMbAddr, 0, 0, 0, [(k, yE) for k in range(16)])
        # chroma, Cb then Cr: the left edge, the internal edge 4, the top edge, the internal edge 4
        for iCbCr in range(2):
            if filterLeftMbEdgeFlag:
                edge(CurrMbAddr, 1, iCbCr, 1, [(0, k) for k in range(8)])
            if filterInternalEdgesFlag:
                edge(CurrMbAddr, 1, iCbCr, 1, [(4, k) for k in range(8)])
            if filterTopMbEdgeFlag:
                edge(CurrMbAddr, 1, iCbCr, 0, [(k, 0) for k in range(8)])
            if filterInternalEdgesFlag:
                edge(CurrMbAddr, 1, iCbCr, 0, [(k, 4) for k in range(8)])


# ---------------------------------------------------------------------------
# The test pictures: blocky, so edges filter. An LCG x = ( x * 1103515245 + 12345 ) & 0x7fffffff gives, per plane,
# first one base per 4x4 block (( x >> 16 ) & 255, blocks in raster order), then each sample in raster order its
# block's base plus ( ( x >> 16 ) % 7 ) - 3, clipped.
# ---------------------------------------------------------------------------
def blocky_planes(W, H, seed):
    x = seed
    planes = []
    for (w, h) in ((W * 16, H * 16), (W * 8, H * 8), (W * 8, H * 8)):
        bases = []
        for _ in range((w // 4) * (h // 4)):
            x = (x * 1103515245 + 12345) & 0x7fffffff
            bases.append((x >> 16) & 255)
        pl = [[0] * w for _ in range(h)]
        for yy in range(h):
            for xx in range(w):
                x = (x * 1103515245 + 12345) & 0x7fffffff
                pl[yy][xx] = Clip1(bases[(yy // 4) * (w // 4) + (xx // 4)] + ((x >> 16) % 7) - 3)
        planes.append(pl)
    return planes


def digest_of(vals):
    d = 0
    for k, v in enumerate(vals):
        d = (d * 31 + (v & 0xffff) + k) % (1 << 31)
    return d


def answers():
    rng = random.Random(0x264DEB10)
    out = []
    out.append('    # h264_deblock_ref.py --answers: fset(hex p0..p3 q0..q3, chroma, bS, offA, offB, qPp, qPq,')
    out.append('    # filterSamplesFlag, hex p\'0..2 q\'0..2)')
    n = 0
    while n < 320:
        chroma = n % 2
        bS = 1 + (n // 2) % 4
        qPp = rng.randrange(52)
        qPq = Clip3(0, 51, qPp + rng.randrange(-6, 7))
        offA = 2 * rng.randrange(-6, 7)
        offB = 2 * rng.randrange(-6, 7)
        # samples near an edge: a step of up to the alpha of the QP, slopes within beta often enough
        base = rng.randrange(256)
        step = rng.randrange(-40, 41)
        slope = rng.choice([0, 1, 2, 3, 6, 12])
        p = [Clip1(base + rng.randrange(-slope, slope + 1) * i + rng.randrange(-1, 2)) for i in range(4)]
        q = [Clip1(base + step + rng.randrange(-slope, slope + 1) * i + rng.randrange(-1, 2)) for i in range(4)]
        if rng.random() < 0.15:
            p = [rng.choice([0, 255]) for _ in range(4)]   # the extremes: Clip1
        pp, qq, flag = filter_set(p, q, chroma, bS, offA, offB, qPp, qPq)
        out.append('    fset("%s", %d, %d, %d, %d, %d, %d, %d, "%s");' % (
            ''.join('%02x' % v for v in p + q), chroma, bS, offA, offB, qPp, qPq, flag,
            ''.join('%02x' % v for v in pp + qq)))
        n += 1
    out.append('    # dtab(table 0 alpha / 1 beta / 2..4 tC0 for bS 1..3, hex: indexA 0..51, a byte each)')
    for k, t in enumerate((ALPHA, BETA, TC0[1], TC0[2], TC0[3])):
        h = ''.join('%02x' % v for v in t)
        out.append('    dtab(%d, "%s");' % (k, h))
    out.append('    # dmb(hex per macroblock: slice idc offA+12 offB+12 qp pcm, a byte each), then')
    out.append('    # dpic(W, H, seed, cqp_cb, cqp_cr, digest, Y[ 0 ][ 0 ], Cr[ last ][ last ])')
    for n in range(32):
        W, H = rng.choice([(3, 2), (2, 3), (4, 2), (1, 3), (3, 1)])
        if 4 <= n < 12:
            W, H = rng.choice([(3, 2), (4, 2), (3, 1)])   # rows of 3 or 4: a slice can start mid-row
        seed = rng.randrange(1, 1 << 30)
        cqp_cb = rng.randrange(-12, 13)
        cqp_cr = rng.randrange(-12, 13)
        nmb = W * H
        # slices: contiguous runs in address order, each with its own idc and offsets
        cuts = sorted(rng.sample(range(1, nmb), rng.randrange(0, min(3, nmb)))) if nmb > 1 else []
        if 4 <= n < 12:   # every slice idc 2, and one starting mid-row: its left and top edges meet other slices
            cuts = sorted(set(cuts) | {rng.choice([a for a in range(1, nmb) if a % W != 0])})
        mbs = []
        sl = 0
        params = {}
        for a in range(nmb):
            if a in cuts:
                sl += 1
            if sl not in params:
                idc = rng.choice([0, 0, 2, 1]) if n >= 12 else 2 if n >= 4 else 0
                params[sl] = (idc, 2 * rng.randrange(-6, 7), 2 * rng.randrange(-6, 7))
            idc, offA, offB = params[sl]
            mbs.append({'slice': sl, 'idc': idc, 'offA': offA, 'offB': offB,
                        'qp': rng.choice([rng.randrange(52), rng.randrange(28, 52)]), 'pcm': rng.random() < 0.12})
        S = blocky_planes(W, H, seed)
        deblock_picture(W, H, S, mbs, cqp_cb, cqp_cr)
        flat = [v for row in S[0] for v in row] + [v for row in S[1] for v in row] + [v for row in S[2] for v in row]
        hexmb = ''.join('%02x%02x%02x%02x%02x%02x' % (m['slice'], m['idc'], m['offA'] + 12, m['offB'] + 12, m['qp'],
                                                      1 if m['pcm'] else 0) for m in mbs)
        for i in range(0, len(hexmb), 96):
            out.append('    dmb("%s");' % hexmb[i:i + 96])
        out.append('    dpic(%d, %d, %d, %d, %d, %d, %d, %d);' % (W, H, seed, cqp_cb, cqp_cr, digest_of(flat),
                                                               S[0][0][0], S[2][-1][-1]))
    # P pictures (0.9.1): inter and intra macroblocks, coefficient counts, reference pictures by quarter and vectors
    # by block straddling the 4-quarter-sample threshold, under their own generator (the answers above unchanged)
    out.append('    # dmbp(hex per macroblock: slice idc offA+12 offB+12 qp kind (0 Intra_4x4, 1 I_PCM, 2 P), tc[ 16 ],')
    out.append('    # ref[ 4 ], then mv[ 16 ] x, y each + 128: a byte each), then dpicp(W, H, seed, cqp_cb, cqp_cr, digest,')
    out.append('    # Y[ 0 ][ 0 ], Cr[ last ][ last ])')
    rng = random.Random(0x264DEB11)
    for n in range(24):
        W, H = rng.choice([(3, 2), (2, 3), (4, 2), (2, 2)])
        seed = rng.randrange(1, 1 << 30)
        cqp_cb = rng.randrange(-12, 13)
        cqp_cr = rng.randrange(-12, 13)
        nmb = W * H
        cuts = sorted(rng.sample(range(1, nmb), rng.randrange(0, 2))) if n % 3 == 0 else []
        mbs = []
        sl = 0
        params = {}
        for a in range(nmb):
            if a in cuts:
                sl += 1
            if sl not in params:
                params[sl] = (rng.choice([0, 0, 0, 2]), 2 * rng.randrange(-3, 4), 2 * rng.randrange(-3, 4))
            idc, offA, offB = params[sl]
            kind = rng.choice([2, 2, 2, 2, 2, 0, 1])
            m = {'slice': sl, 'idc': idc, 'offA': offA, 'offB': offB, 'qp': rng.randrange(20, 46), 'pcm': kind == 1,
                 'kind': kind, 'inter': kind == 2, 'tc': [rng.choice([0, 0, 0, 0, 1, 3]) for _ in range(16)],
                 'ref': [rng.choice([5, 5, 5, 6]) for _ in range(4)], 'mv': [(0, 0)] * 16}
            base = (rng.randrange(-8, 9), rng.randrange(-8, 9))
            m['mv'] = [(base[0] + rng.choice([0, 0, 0, 3, 4, -4]), base[1] + rng.choice([0, 0, 0, 3, -3, 4]))
                       for _ in range(16)]
            mbs.append(m)
        S = blocky_planes(W, H, seed)
        deblock_picture(W, H, S, mbs, cqp_cb, cqp_cr)
        flat = [v for row in S[0] for v in row] + [v for row in S[1] for v in row] + [v for row in S[2] for v in row]
        hexmb = ''
        for m in mbs:
            hexmb += '%02x%02x%02x%02x%02x%02x' % (m['slice'], m['idc'], m['offA'] + 12, m['offB'] + 12, m['qp'],
                                                   m['kind'])
            hexmb += ''.join('%02x' % t for t in m['tc']) + ''.join('%02x' % r for r in m['ref'])
            hexmb += ''.join('%02x%02x' % (x + 128, y + 128) for (x, y) in m['mv'])
        for i in range(0, len(hexmb), 96):
            out.append('    dmbp("%s");' % hexmb[i:i + 96])
        out.append('    dpicp(%d, %d, %d, %d, %d, %d, %d, %d);' % (W, H, seed, cqp_cb, cqp_cr, digest_of(flat),
                                                                S[0][0][0], S[2][-1][-1]))
    print('\n'.join(out))


def answers_8x8():
    """0.9.3: P pictures as --answers makes them with transform_size_8x8_flag set on some macroblocks, Intra and Inter:
    dt8(mask of their addresses) before each dpicp."""
    rng = random.Random(0x264DEB88)
    out = ['    # h264_deblock_ref.py --answers-8x8: dmbp(...) as above, dt8(mask: bit a for macroblock a), dpicp(...)']
    for n in range(24):
        W, H = rng.choice([(3, 2), (2, 3), (4, 2), (2, 2)])
        seed = rng.randrange(1, 1 << 30)
        cqp_cb, cqp_cr = rng.randrange(-12, 13), rng.randrange(-12, 13)
        mbs = []
        for a in range(W * H):
            kind = rng.choice([2, 2, 2, 2, 0, 0, 1])
            base = (rng.randrange(-8, 9), rng.randrange(-8, 9))
            mbs.append({'slice': 0, 'idc': 0, 'offA': 2 * rng.randrange(-3, 4), 'offB': 2 * rng.randrange(-3, 4),
                        'qp': rng.randrange(20, 46), 'pcm': kind == 1, 'kind': kind, 'inter': kind == 2,
                        't8': kind != 1 and rng.random() < 0.65, 'tc': [rng.choice([0] * 9 + [1]) for _ in range(16)],
                        'ref': [rng.choice([5, 5, 5, 6]) for _ in range(4)],
                        'mv': [(base[0] + rng.choice([0, 0, 0, 3, 4]), base[1] + rng.choice([0, 0, 0, -3, 4]))
                               for _ in range(16)]})
        S = blocky_planes(W, H, seed)
        deblock_picture(W, H, S, mbs, cqp_cb, cqp_cr)
        flat = [v for pl in S for row in pl for v in row]
        hexmb = ''
        for m in mbs:
            hexmb += '%02x%02x%02x%02x%02x%02x' % (m['slice'], m['idc'], m['offA'] + 12, m['offB'] + 12, m['qp'], m['kind'])
            hexmb += ''.join('%02x' % t for t in m['tc']) + ''.join('%02x' % r for r in m['ref'])
            hexmb += ''.join('%02x%02x' % (x + 128, y + 128) for (x, y) in m['mv'])
        for i in range(0, len(hexmb), 96):
            out.append('    dmbp("%s");' % hexmb[i:i + 96])
        out.append('    dt8(%d);' % sum(1 << a for a, m in enumerate(mbs) if m['t8']))
        out.append('    dpicp(%d, %d, %d, %d, %d, %d, %d, %d);' % (W, H, seed, cqp_cb, cqp_cr, digest_of(flat),
                                                                S[0][0][0], S[2][-1][-1]))
    print('\n'.join(out))


def bS_b(P, Q):
    """8.7.2.1 between two inter partitions of a frame (mixedModeEdgeFlag 0) whose transform blocks hold no
    coefficients — the cases of bS 1 or 0, for any prediction. A partition is ( predFlagL0, predFlagL1, the picture
    each list refers to, each list's motion vector ); a list it does not use holds anything (it must not count).
    The spec's wording, condition by condition: NOTE 1, pictures compared as pictures, whichever list; NOTE 2, the
    number of motion vectors PredFlagL0 + PredFlagL1."""
    def used(X):
        return [(X['ref'][k], X['mv'][k]) for k in (0, 1) if X['pf'][k]]
    up, uq = used(P), used(Q)
    # "different reference pictures or a different number of motion vectors"
    if len(up) != len(uq) or sorted(r for r, _ in up) != sorted(r for r, _ in uq):
        return 1
    far = lambda a, b: abs(a[0] - b[0]) >= 4 or abs(a[1] - b[1]) >= 4
    if len(up) == 1:   # "one motion vector ... and one motion vector"
        return 1 if far(up[0][1], uq[0][1]) else 0
    (rp0, mp0), (rp1, mp1) = up   # list 0's, then list 1's
    (rq0, mq0), (rq1, mq1) = uq
    if rp0 != rp1:   # "two motion vectors and two different reference pictures": each picture's vectors compared
        for pic in (rp0, rp1):
            vp = mp0 if rp0 == pic else mp1
            vq = mq0 if rq0 == pic else mq1
            if far(vp, vq):
                return 1
        return 0
    # "two motion vectors for the same reference picture" each: both conditions
    same = far(mp0, mq0) or far(mp1, mq1)
    cross = far(mp0, mq1) or far(mp1, mq0)
    return 1 if (same and cross) else 0


def bs_b_answers():
    """bsbkat( pfP, pfQ, P's pictures L0 L1, Q's, P's vectors L0 x y L1 x y, Q's, bS ): hand-picked pairs for each
    condition, then pairs drawn over two pictures and vectors about the threshold of 4. A list a partition does not
    use is given a poison of its own side's (P picture 99, ( 999, -999 ); Q 98, ( -777, 555 )): it must not count."""
    def part(pf, r0, r1, m0, m1, side):
        # a list not used holds a poison of its own on each side (P: picture 99, (999, -999); Q: 98, (-777, 555)): the
        # same poison on both sides would hide a mutant that reads the unused list of both (the 0.9.2 cut's review)
        bad_r, bad_m = (99, (999, -999)) if side == 0 else (98, (-777, 555))
        return {'pf': pf, 'ref': (r0 if pf[0] else bad_r, r1 if pf[1] else bad_r),
                'mv': (m0 if pf[0] else bad_m, m1 if pf[1] else bad_m)}
    cases = [
        ((1, 0), 5, 0, (0, 0), (0, 0), (1, 0), 5, 0, (3, -3), (0, 0)),     # one each, same picture, near: 0
        ((1, 0), 5, 0, (0, 0), (0, 0), (0, 1), 0, 5, (0, 0), (0, 4)),      # L0 against L1, the same picture: by picture
        ((1, 0), 5, 0, (0, 0), (0, 0), (0, 1), 0, 6, (0, 0), (0, 0)),      # one each, other pictures: 1
        ((1, 1), 5, 6, (0, 0), (0, 0), (1, 0), 5, 0, (0, 0), (0, 0)),      # two against one: 1
        ((1, 1), 5, 6, (1, 2), (3, 4), (1, 1), 6, 5, (3, 4), (1, 2)),      # the pictures swapped between lists: 0
        ((1, 1), 5, 6, (0, 0), (8, 0), (1, 1), 6, 5, (0, 0), (8, 0)),      # swapped: near per list, far per picture
        ((1, 1), 5, 6, (0, 0), (0, 0), (1, 1), 5, 5, (0, 0), (0, 0)),      # {5, 6} against {5, 5}: 1
        ((1, 1), 5, 5, (0, 0), (8, 0), (1, 1), 5, 5, (8, 0), (0, 0)),      # one picture twice: crossed, near: 0
        ((1, 1), 5, 5, (0, 0), (8, 0), (1, 1), 5, 5, (0, 0), (8, 0)),      # straight near: 0
        ((1, 1), 5, 5, (0, 0), (8, 0), (1, 1), 5, 5, (4, 0), (4, 0)),      # far both ways: 1
        ((0, 1), 6, 6, (0, 0), (-2, 5), (0, 1), 0, 6, (0, 0), (-2, 1)),    # L1 alone each, vertical 4: 1
        ((1, 0), 5, 0, (2, 2), (0, 0), (0, 1), 0, 5, (0, 0), (3, 1)),      # L0 alone beside L1 alone, one picture, near: 0
    ]
    rnd = random.Random(42)
    for _ in range(160):
        pfs = [(1, 0), (0, 1), (1, 1)]
        pp = rnd.choice(pfs)
        pq = pp if rnd.random() < 0.7 else rnd.choice(pfs)
        pics = lambda: rnd.choice([5, 6])
        vec = lambda: (rnd.randint(-5, 5), rnd.randint(-5, 5))
        rp0, rp1 = pics(), pics()
        if rnd.random() < 0.85:   # mostly Q from P's pictures, maybe swapped, its vectors P's nudged
            rq0, rq1 = (rp0, rp1) if rnd.random() < 0.5 else (rp1, rp0)
        else:
            rq0, rq1 = pics(), pics()
        mp0, mp1 = vec(), vec()
        nudge = lambda v: (v[0] + rnd.choice([-4, -3, 0, 0, 0, 3, 4]), v[1] + rnd.choice([-4, -3, 0, 0, 0, 3, 4]))
        mq0, mq1 = nudge(mp0), nudge(mp1)
        if rnd.random() < 0.5:
            mq0, mq1 = mq1, mq0
        cases.append((pp, rp0, rp1, mp0, mp1, pq, rq0, rq1, mq0, mq1))
    print('    # h264_deblock_ref.py --bs-b: bsbkat(pfP, pfQ, picP L0, L1, picQ L0, L1, mvP L0 x, y, L1 x, y,')
    print('    #   mvQ L0 x, y, L1 x, y, bS); pf: bit 0 predFlagL0, bit 1 predFlagL1')
    tally = {0: 0, 1: 0}
    for (pp, rp0, rp1, mp0, mp1, pq, rq0, rq1, mq0, mq1) in cases:
        P, Q = part(pp, rp0, rp1, mp0, mp1, 0), part(pq, rq0, rq1, mq0, mq1, 1)
        b = bS_b(P, Q)
        tally[b] += 1
        f = lambda X: X['pf'][0] + 2 * X['pf'][1]
        print('    bsbkat(%d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d);' % (
            f(P), f(Q), P['ref'][0], P['ref'][1], Q['ref'][0], Q['ref'][1], P['mv'][0][0], P['mv'][0][1],
            P['mv'][1][0], P['mv'][1][1], Q['mv'][0][0], Q['mv'][0][1], Q['mv'][1][0], Q['mv'][1][1], b))
    print('    # %d pairs: bS 0 x %d, bS 1 x %d' % (len(cases), tally[0], tally[1]))


def check():
    # 8.7.2.1 for B partitions, by the hand-picked conditions of bs_b_answers
    P = {'pf': (1, 1), 'ref': (5, 5), 'mv': ((0, 0), (8, 0))}
    assert bS_b(P, {'pf': (1, 1), 'ref': (5, 5), 'mv': ((8, 0), (0, 0))}) == 0
    assert bS_b(P, {'pf': (1, 1), 'ref': (5, 5), 'mv': ((4, 0), (4, 0))}) == 1
    assert bS_b({'pf': (1, 0), 'ref': (5, 9), 'mv': ((0, 0), (99, 9))},
                {'pf': (0, 1), 'ref': (9, 5), 'mv': ((99, 9), (3, 3))}) == 0
    for t in (ALPHA, BETA, TC0[1], TC0[2], TC0[3]):
        assert len(t) == 52 and t == sorted(t), t
    assert ALPHA[15] == 0 and ALPHA[16] == 4 and ALPHA[51] == 255 and BETA[16] == 2 and BETA[51] == 18
    assert TC0[1][51] == 13 and TC0[2][51] == 17 and TC0[3][51] == 25
    assert all(TC0[1][i] <= TC0[2][i] <= TC0[3][i] for i in range(52))
    # the filter leaves a flat edge flat, and below indexA 16 changes nothing
    pp, qq, f = filter_set([90] * 4, [90] * 4, 0, 4, 0, 0, 40, 40)
    assert pp == [90] * 3 and qq == [90] * 3 and f == 1
    pp, qq, f = filter_set([90, 91, 92, 93], [94, 95, 96, 97], 0, 4, 0, 0, 10, 10)
    assert f == 0
    print('h264_deblock_ref: checks pass')


if __name__ == '__main__':
    if '--check' in sys.argv:
        check()
    elif '--answers' in sys.argv:
        answers()
    elif '--answers-8x8' in sys.argv:
        answers_8x8()
    elif '--bs-b' in sys.argv:
        bs_b_answers()
    else:
        print(__doc__)
