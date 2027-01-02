#!/usr/bin/env python3
"""rc_ref.py — drishti's RATE CONTROLLER (0.8.10 bite 3), transcribed from its design (src/rc.cyr's header,
docs/adr/0004): every known answer tests/av1_enc_rc.tcyr asserts for it, and the per-frame qindex `make conformance`
holds a rate-controlled stream's headers to (--replay).

The spec defines no encoder decision, and no implementation's controller is ported whole (ADR 0004 says what is
taken from libaom's and from rav1e's). What makes this file a check and not a copy:
  * the FIXED POINT is checked against floating point here: dr_rc_log2 never above log2 and short of it by less
    than 1.001 units of the last place,
    dr_rc_exp2 within its integer rounding of 2^y, its sixteen factors derived to 60 digits;
  * the controller is the design written out again, apart from the Cyrius: it is integer-only too, so the two agree
    exactly or not at all — and --replay reruns it over a stream's own frame sizes, so the qindex of every frame of a
    stream drishti coded is predicted from the sizes alone.

The AC tables are read from LIBAOM's source (ref/aom/av1/common/quant_common.c, as qladder_ref.py reads them);
drishti's are the spec's, so agreement cross-checks the two.

Usage:
  python3 scripts/refs/rc_ref.py           # the fixed-point checks, then the suite's known answers
  python3 scripts/refs/rc_ref.py --h264    # H.264's (0.9.7): its model, its levels' limits on bits, its scenarios
  python3 scripts/refs/rc_ref.py --replay BPS FPSN FPSD QMIN QMAX W H BD TRIAL_BITS IVF
                                           # the controller over a stream's sizes: the trial's qindex, each picture's,
                                           # the stream's bits (three lines): what make conformance expects
The source is ref/aom/av1/common/quant_common.c, relative to the repository root (--src PATH overrides it).
"""
import math
import os
import random
import re
import sys
from decimal import Decimal, getcontext

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qladder_ref import load_ac  # noqa: E402  (the same LIBAOM tables bite 2 reads)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---------------------------------------------------------------- fixed point (Q16)
def exp2_factors():
    """round(2^30 * 2^(2^-i)) for i = 1..16, at 60 digits."""
    getcontext().prec = 60
    return [int((Decimal(2) ** (Decimal(1) / Decimal(2 ** i)) * Decimal(2 ** 30)).to_integral_value(
        rounding='ROUND_HALF_EVEN')) for i in range(1, 17)]


EXP2_K = exp2_factors()


def log2_q16(x):
    """dr_rc_log2: 0 for x < 1; else the top bit's index n, and sixteen fraction bits by squaring the Q30 mantissa,
    each product truncated."""
    if x < 1:
        return 0
    n = x.bit_length() - 1
    m = (x >> (n - 30)) if n >= 30 else (x << (30 - n))
    f = 0
    for i in range(1, 17):
        m = (m * m) >> 30
        if m >= (1 << 31):
            m >>= 1
            f |= 1 << (16 - i)
    return (n << 16) + f


def exp2_q16(y):
    """dr_rc_exp2: round(2^(y / 65536)); 0 below -1.0; y held below 61.0."""
    if y >= (61 << 16):
        y = (61 << 16) - 1
    if y < -65536:
        return 0
    n = y >> 16                 # arithmetic (Cyrius >>>)
    f = y & 65535
    r = 1 << 30
    for i in range(1, 17):
        if f & (1 << (16 - i)):
            r = (r * EXP2_K[i - 1]) >> 30
    if n >= 30:
        return r << (n - 30)
    s = 30 - n
    return (r + (1 << (s - 1))) >> s


def lq(ac, q, bd):
    """av1_rc_lq: log2 of qindex q's AC step normalized to 8 bits, Q16."""
    return log2_q16(ac[bd][q]) - ((bd - 6) << 16)


def check_fixed_point():
    lo, hi = 0.0, 0.0
    rng = random.Random(1)
    xs = list(range(1, 5000)) + [rng.randrange(1, 1 << 62) for _ in range(50000)]
    xs += [(1 << k) + d for k in range(1, 62) for d in (-1, 0, 1)]
    for x in xs:
        e = math.log2(x) * 65536 - log2_q16(x)
        lo, hi = min(lo, e), max(hi, e)
    # never above log2( x ), and short of it by less than 1.001 units of the last place (the squarings' truncation,
    # and above 2^31 the mantissa's)
    assert lo >= 0 and hi < 1.001, (lo, hi)
    for y in range(-65536, 61 << 16, 331):
        v = exp2_q16(y)
        t = 2.0 ** (y / 65536)
        # the integer rounding of 2^y, plus the factors' truncation: below 2^-27 of the value
        assert abs(v - t) <= 0.5 + t * 2 ** -27, (y, v, t)
    print('fixed point: log2 short of log2 by [%.4f, %.4f] ulp over %d values; exp2 within its rounding' % (
        lo, hi, len(xs)))


# ---------------------------------------------------------------- the controller (the design, written out again)
KEY, INTER, AHEAD = range(3)     # (the last one is VP9's alone: 0.11.8)
# the model's constants (Q16): curvature C and slope B of log2( bits / pixel ) over log2( step ) per frame type, a key
# frame's prior scale, an inter frame's scale over a key frame's — model_fit( )'s, from CURVES (asserted in main)
MODEL_C = (-5757, -5928)
MODEL_B = (10870, 3126)
MODEL_S0 = 105131
MODEL_KI = -7956
GAIN_KEY = 32768            # a later key frame: half way
GAIN1 = 32768               # the first inter frame: half way from the prior
DELAY0, DELAY_MAX = 10, 30  # the inter follower's delay, growing a frame at a time
STEP_MAX = 21098            # log2( 5/4 ) in Q16: rav1e's per-frame clamp on its base quantizer
VBR, CBR, CQ = 0, 1, 2      # the modes (bite 4)
BUFMS0, INITMS0 = 6000, 4000  # CBR's buffer until set: libaom's rc_buf_sz, rc_buf_initial_sz
RECODE_MAX = 8              # CBR: a picture's attempts the encoder discards at most (bite 5)
WIN_MIN, WIN_MAX = 12, 1 << 20
BITS_MAX = 1 << 40
TAN = [0, 358, 722, 1098, 1491, 1910, 2365, 2868, 3437, 4096, 4881, 5850, 7094, 8784, 11254, 15286, 23230, 46817]


# THE MEASURED RATE CURVES the model is fitted to (0.8.10 bite 3; three natural curves re-measured in bite 5):
# enc-check at qindex Q, 176x144 4:2:0 8-bit, blocks 16x16, the first picture's bits and the mean of the others', per
# (set, source): (Q, key bits, inter mean). Sets: 'd96 17' motion and references decided, 17 pictures; 'd0' deciding
# nothing, 17; 'd96 64' motion and references, 64; 'all 6' everything decided (262143), 6. Sources: natural pictures
# (libaom's published av1-1-b8-02-allintra as aomdec decodes it, scaled to 176x144: a montage of short shots, a cut
# every 3 to 6 pictures; for 64 pictures its 39 forward, then back from the 38th), a testsrc2 pan, a mandelbrot pan
# (ffmpeg, scroll=horizontal=0.013:vertical=0.006). Bite 3 measured the natural curves of 'd0', 'd96 64' and 'all 6'
# on that decode UNSCALED — 352x288 pictures read as 176x144, four strips of one to each picture — and fitted the
# model to them; bite 5 measured them again. Every set's key frame at Q is then the same picture coded the same way,
# and its bits agree across the sets that decide the same for it ('d96 17', 'd0', 'd96 64').
CURVES = [
    ('d96 17', 'nat', [
        (16, 89328, 77360.5), (32, 69680, 55912.0), (48, 58360, 44814.0), (64, 50328, 37300.0), (80, 44248, 32134.5),
        (96, 39352, 27950.0), (112, 32432, 22202.0), (128, 26320, 17562.0), (144, 20936, 14069.0), (160, 15968,
        10465.5), (176, 11432, 7644.5), (192, 7944, 5501.5), (208, 5368, 3914.5), (224, 3424, 2857.5), (240, 2280,
        1960.0), (255, 1576, 1347.0)
    ]),
    ('d96 17', 'pan', [
        (16, 78560, 52953.0), (32, 63064, 41363.5), (48, 53760, 34972.5), (64, 47216, 30223.0), (80, 42352, 26680.5),
        (96, 38288, 24066.5), (112, 32384, 19970.5), (128, 27256, 16333.0), (144, 22600, 13559.0), (160, 18288,
        10207.5), (176, 14576, 7786.0), (192, 11056, 5479.5), (208, 7792, 3869.0), (224, 6056, 2625.0), (240, 4240,
        1773.5), (255, 3104, 1150.5)
    ]),
    ('d96 17', 'mpan', [
        (16, 74456, 49586.5), (32, 58192, 36162.5), (48, 49016, 29488.5), (64, 42472, 24856.5), (80, 37664, 21685.0),
        (96, 33608, 18954.5), (112, 27648, 15167.5), (128, 22248, 11891.0), (144, 17600, 9423.5), (160, 13512, 6721.5),
        (176, 9800, 4395.0), (192, 6728, 2575.5), (208, 4464, 1450.5), (224, 3112, 981.0), (240, 2248, 739.5), (255,
        1632, 601.5)
    ]),
    ('d0', 'nat', [
        (16, 89328, 103712.0), (32, 69680, 77750.0), (48, 58360, 63790.5), (64, 50328, 54246.0), (80, 44248, 47361.5),
        (96, 39352, 41729.0), (112, 32432, 33963.0), (128, 26320, 27259.5), (144, 20936, 21817.0), (160, 15968,
        16566.5), (176, 11432, 12070.5), (192, 7944, 8410.5), (208, 5368, 5682.0), (224, 3424, 3802.5), (240, 2280,
        2463.5), (255, 1576, 1656.5)
    ]),
    ('d0', 'pan', [
        (16, 78560, 106979.5), (32, 63064, 85298.5), (48, 53760, 72568.0), (64, 47216, 63665.5), (80, 42352, 57026.5),
        (96, 38288, 51522.5), (112, 32384, 43456.5), (128, 27256, 36488.5), (144, 22600, 30206.5), (160, 18288,
        23971.5), (176, 14576, 18304.5), (192, 11056, 13439.5), (208, 7792, 9498.0), (224, 6056, 6462.5), (240, 4240,
        4332.5), (255, 3104, 2834.5)
    ]),
    ('d0', 'mpan', [
        (16, 74456, 84596.0), (32, 58192, 64033.5), (48, 49016, 54155.0), (64, 42472, 47403.0), (80, 37664, 42345.0),
        (96, 33608, 38050.5), (112, 27648, 31681.0), (128, 22248, 25952.5), (144, 17600, 20942.0), (160, 13512,
        15836.0), (176, 9800, 10906.5), (192, 6728, 6740.0), (208, 4464, 3944.0), (224, 3112, 2350.5), (240, 2248,
        1534.5), (255, 1632, 1039.0)
    ]),
    ('d96 64', 'nat', [
        (16, 89328, 81315.3), (32, 69680, 58249.4), (48, 58360, 46400.5), (64, 50328, 38295.9), (80, 44248, 32895.0),
        (96, 39352, 28436.1), (112, 32432, 22237.7), (128, 26320, 17471.6), (144, 20936, 13835.3), (160, 15968,
        10320.3), (176, 11432, 7455.5), (192, 7944, 5314.3), (208, 5368, 3754.9), (224, 3424, 2675.0), (240, 2280,
        1851.7), (255, 1576, 1262.9)
    ]),
    ('d96 64', 'pan', [
        (16, 78560, 50410.9), (32, 63064, 39291.4), (48, 53760, 33218.5), (64, 47216, 28689.0), (80, 42352, 25504.1),
        (96, 38288, 22803.4), (112, 32384, 19086.6), (128, 27256, 15573.6), (144, 22600, 12862.9), (160, 18288, 9739.6),
        (176, 14576, 7158.0), (192, 11056, 5031.9), (208, 7792, 3452.7), (224, 6056, 2316.6), (240, 4240, 1604.1), (255,
        3104, 1092.8)
    ]),
    ('d96 64', 'mpan', [
        (16, 74456, 71686.5), (32, 58192, 52787.7), (48, 49016, 43222.2), (64, 42472, 36577.4), (80, 37664, 31854.5),
        (96, 33608, 27953.9), (112, 27648, 22347.0), (128, 22248, 17421.6), (144, 17600, 13705.7), (160, 13512, 9699.8),
        (176, 9800, 6194.4), (192, 6728, 3400.4), (208, 4464, 1762.9), (224, 3112, 1061.8), (240, 2248, 760.4), (255,
        1632, 595.7)
    ]),
    ('all 6', 'nat', [
        (16, 77944, 54905.6), (32, 59488, 38539.2), (48, 50136, 29777.6), (64, 43032, 24035.2), (80, 38592, 20342.4),
        (96, 34408, 17353.6), (112, 28944, 12960.0), (128, 24208, 9566.4), (144, 20000, 7177.6), (160, 15840, 4921.6),
        (176, 12440, 3484.8), (192, 8976, 2179.2), (208, 6032, 1481.6), (224, 4008, 1014.4), (240, 2336, 665.6), (255,
        1312, 452.8)
    ]),
    ('all 6', 'pan', [
        (16, 35824, 44372.8), (32, 30280, 33804.8), (48, 26432, 28209.6), (64, 23584, 24033.6), (80, 21720, 21318.4),
        (96, 20312, 18619.2), (112, 17488, 15105.6), (128, 15824, 12001.6), (144, 13016, 9580.8), (160, 11400, 7302.4),
        (176, 9160, 5097.6), (192, 7408, 3536.0), (208, 6000, 2376.0), (224, 4496, 1758.4), (240, 3184, 1219.2), (255,
        1928, 780.8)
    ]),
    ('all 6', 'mpan', [
        (16, 56376, 27552.0), (32, 43528, 19656.0), (48, 36880, 15764.8), (64, 32336, 13084.8), (80, 29296, 11299.2),
        (96, 26480, 9752.0), (112, 22392, 7676.8), (128, 19200, 5924.8), (144, 15672, 4713.6), (160, 12712, 3070.4),
        (176, 9616, 2035.2), (192, 7112, 1052.8), (208, 4784, 718.4), (224, 2816, 414.4), (240, 1800, 328.0), (255,
        1128, 334.4)
    ]),
]
MOTION_SETS = ("d96 17", "d96 64", "all 6")   # the sets whose inter frames search motion: KI is theirs

def solve(a, y):
    """least squares: the normal equations, Gaussian elimination with partial pivoting (floats)."""
    n = len(a[0])
    m = [[sum(r[i] * r[j] for r in a) for j in range(n)] + [sum(r[i] * v for r, v in zip(a, y))] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda i: abs(m[i][c]))
        m[c], m[p] = m[p], m[c]
        for i in range(n):
            if i != c and m[i][c] != 0:
                f = m[i][c] / m[c][c]
                m[i] = [u - f * w for u, w in zip(m[i], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


def model_fit(ac):
    """The model's constants from CURVES: per frame type, log2( bits / pixels ) = B L + C L^2 + one offset per (set,
    source), least squares, L = log2( ac_q( Q ) / 4 ); then S0 the mean of the key offsets, KI the mean of (inter offset
    - key offset) over MOTION_SETS. Each rounded to Q16."""
    npix = 176 * 144
    sets = [(t, c) for t, c, _ in CURVES]
    out = {}
    offs = {}
    for ft, col in ((KEY, 1), (INTER, 2)):
        a, y = [], []
        for si, (t, c, rows) in enumerate(CURVES):
            for row in rows:
                L = math.log2(ac[8][row[0]] / 4)
                a.append([L * L, L] + [1.0 if j == si else 0.0 for j in range(len(sets))])
                y.append(math.log2(row[col] / npix))
        x = solve(a, y)
        out[ft] = (round(x[0] * 65536), round(x[1] * 65536))
        offs[ft] = x[2:]
    s0 = round(sum(offs[KEY]) / len(sets) * 65536)
    mi = [i for i, (t, _) in enumerate(sets) if t in MOTION_SETS]
    ki = round(sum(offs[INTER][i] - offs[KEY][i] for i in mi) / len(mi) * 65536)
    return (out[KEY][0], out[INTER][0]), (out[KEY][1], out[INTER][1]), s0, ki


def follower_params(delay):
    """rav1e's iir_bessel2_get_parameters (src/rate.rs): (c0, c1, g), Q24. Transcribed from rav1e (BSD 2-Clause,
    Copyright (c) 2017-2023, the rav1e contributors; the license's full text is in src/rc.cyr above
    dr_rc_tan)."""
    alpha = (1 << 24) // delay
    i = min((alpha * 36) >> 24, 16)
    t0, t1 = TAN[i], TAN[i + 1]
    d = alpha * 36 - (i << 24)
    warp = max(((t0 << 32) + ((t1 - t0) << 8) * d) >> 32, 1)
    k1 = 3 * warp
    k2 = k1 * warp
    dd = ((((1 << 12) + k1) << 12) + k2 + 256) >> 9
    a = (k2 << 23) // dd
    ik2 = (1 << 48) // k2
    b1 = 2 * a * (ik2 - (1 << 24))
    b2 = (1 << 56) - ((4 * a) << 24) - b1
    return ((b1 + (1 << 31)) >> 32, (b2 + (1 << 31)) >> 32, (a + 128) >> 8)


def tdiv(a, b):
    """Cyrius's /: truncated toward zero."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


class Controller:
    qtop = 255                  # the last index there is
    trial = None                # the frame coded once to measure the clip: (index, bits)
    held = None                 # the plan that the index of the last one ahead of its turn came of: the target's bits a picture, and ways(); None: nobody's (0.11.10)
    spare = 0                   # what a frame ahead of its turn leaves of CBR's buffer (0.11.8)

    def __init__(self, ac, bd, w, h, bps, fps_num, fps_den, qmin=1, qmax=255, left=0, mode=VBR, buf_ms=BUFMS0,
                 init_ms=INITMS0, floor=0, keyint=0):
        self.ac, self.bd = ac, bd
        self.npix = w * h
        self.bpt = bps * fps_den // fps_num
        assert self.bpt >= 1
        assert self.bpt <= 2**40                          # dr_rc_set_target refuses more (0.8.12: DRRC_BPT_MAX)
        self.fpsn, self.fpsd = fps_num, fps_den
        self.qmin, self.qmax = qmin, qmax
        self.left = left
        self.C, self.B, s0, self.ki, self.step_max = self.model()
        self.S = [s0, s0 + self.ki, s0 + self.ki + 65536]
        self.fine, self.every, self.behind, self.hidden = [0] * 3, 0, 0, 0   # (hidden: the last one ahead of its turn, its index)
        self.limit = None       # the most bits the next picture may take beside CBR's buffer (0.9.7: H.264's levels)
        self.n = [0] * 3
        self.off = 0
        self.qprev = -1
        self.delay = 0
        self.c = (0, 0, 0)
        self.x = [0, 0]
        self.y = [0, 0]
        self.mode = mode
        self.buf_ms, self.init_ms = buf_ms, init_ms
        self.floor = floor
        self.bps = bps
        self.keyint = keyint    # bite 6: a key frame every keyint pictures (0: none), which the plan counts
        self.since = 0          # ...and the next picture's distance from the last key frame
        self.given = 0          # the pictures CBR's buffer has given since it was entered

    def buf_bits(self):
        return self.bps * self.buf_ms // 1000

    def init_bits(self):
        return self.bps * self.init_ms // 1000

    def fullness(self):
        return self.init_bits() + self.off

    def set_target(self, bps, fps_num, fps_den):
        """another target (0.11.8): CBR's buffer holds what it held, up to its new size, or its new start where no picture has left it yet; else two seconds of the
        new target, twelve pictures at least, are the most that stays of what was spent too little or too much"""
        held, was = self.fullness(), self.bpt
        self.bps, self.fpsn, self.fpsd, self.bpt = bps, fps_num, fps_den, bps * fps_den // fps_num
        assert 1 <= self.bpt <= 2**40
        if self.mode == CBR:
            self.refill(held)
        elif self.bpt != was:
            most = max(2 * fps_num // fps_den, WIN_MIN) * self.bpt
            self.off = max(-most, min(most, self.off))

    def set_buffer(self, buf_ms, init_ms):
        """another buffer: as with another target"""
        held, self.buf_ms, self.init_ms = self.fullness(), buf_ms, init_ms
        if self.mode == CBR:
            self.refill(held)

    def refill(self, held):
        self.off = (min(held, self.buf_bits()) if self.given else self.init_bits()) - self.init_bits()

    def set_mode(self, mode):
        """another mode: CBR entered from another one begins with its buffer as it starts"""
        if mode == CBR != self.mode:
            self.off = self.given = 0
        self.mode = mode

    def model(self):
        """the family's: C, B (per frame type), S0, KI, the step an inter frame may take; AV1's here"""
        return MODEL_C, MODEL_B, MODEL_S0, MODEL_KI, STEP_MAX

    def room(self, t=INTER):
        """what the next picture, of type t, may take: CBR's fullness, the format's limit, the lesser of both; None for neither"""
        rooms = [r for r in (self.fullness() - self.spare * (t == AHEAD) if self.mode == CBR else None, self.limit) if r is not None]
        return min(rooms) if rooms else None

    def shape(self, t, L):
        t = min(t, INTER)
        return ((self.B[t] * L) >> 16) + ((self.C[t] * ((L * L) >> 16)) >> 16)

    def lq(self, q):
        return lq(self.ac, q, self.bd)

    def bits(self, t, q, lnpix):
        return min(exp2_q16(self.S[t] + lnpix + self.shape(t, self.lq(q))), BITS_MAX)

    def window(self):
        w = max(self.buf_bits() // self.bpt if self.mode == CBR and not self.left else 2 * self.fpsn // self.fpsd, WIN_MIN)
        return min(w, WIN_MAX, self.left or w)            # (0.11.8: of a clip whose length is told no more than that)

    def window_keys(self, t, w):
        """the window's key frames (bite 6): this one when it is, and the interval's ahead — the pictures j = 1 .. w - 1
        after it whose distance d0 + j from the last key frame is a multiple of the interval"""
        nk = 1 if t == KEY else 0
        d0 = 0 if t == KEY else self.since
        if self.keyint > 0:
            nk += (d0 + w - 1) // self.keyint - d0 // self.keyint
        return nk

    def own(self, t, q):
        """the index of a frame of type t where the plan's is q: the least of the range whose step is at most `fine` finer"""
        return next(a for a in range(self.qmin, q + 1) if self.lq(a) >= self.lq(q) - self.fine[t] or a == q) if self.fine[t] and q > self.qmin else q

    def window_ahead(self, t, w):
        """the window's frames ahead of their turn: this one when it is, and those at a multiple of their interval from the last"""
        d = 0 if t == AHEAD else self.behind
        return (t == AHEAD) + sum((d + j) % self.every == 0 for j in range(1, w)) if self.every else int(t == AHEAD)

    def shown(self, t):
        """whether the next picture, of type t, is the one that was coded ahead of its turn, which is there but for its showing (0.11.10)"""
        return t == INTER and self.hidden and self.every and self.behind == self.every - 1

    def ways(self):
        """the settings beside the target that a plan goes by"""
        return self.mode, self.qmin, self.qmax, self.floor if self.mode == CQ else None

    def holds(self):
        """whether the pictures before the one ahead of its turn is shown are held to its index (0.11.10): as long as the plan is the one it came of, and
        the target has at most an eighth more bits a picture than it had"""
        return self.held is not None and self.held[1] == self.ways() and 8 * self.bpt <= 9 * self.held[0]

    def pick(self, t):
        lnpix = log2_q16(self.npix)
        w = self.window()
        nk = self.window_keys(t, w)
        na = self.window_ahead(t, w)
        ni = w - nk
        budget = max(w * self.bpt + self.off, w * 8)
        lo, hi = self.qmin, self.qmax
        if self.mode == CQ and self.floor > lo:
            lo = min(self.floor, hi)
        if t != KEY and self.n[INTER] > 0:
            l0 = self.lq(self.qprev)
            while lo < hi and self.lq(lo) < l0 - self.step_max:
                lo += 1
            while hi > lo and self.lq(hi) > l0 + self.step_max:
                hi -= 1

        blind = not self.n[KEY] + self.n[INTER]
        if t == INTER and self.every and (self.holds() or blind and self.shown(t)):   # (before one ahead of its turn is shown: no finer than that one)
            lo = max(lo, min(self.hidden, hi))

        def tot(q):
            return sum(n * self.bits(of, self.own(of, q), lnpix) for of, n in ((KEY, nk), (INTER, ni), (AHEAD, na)) if n)
        a, b = lo, hi
        while a < b:
            m = (a + b) >> 1
            if tot(m) > budget:
                a = m + 1
            else:
                b = m
        q = a
        if q > lo:
            under = budget - tot(q)
            if under >= 0 and tot(q - 1) - budget < under:
                q -= 1
        if self.room(t) is not None:
            # the hard limit: the frame predicted at most half of what it may take, past the clamp to the range's top
            cap = tdiv(self.room(t), 2)
            while q < self.qmax and self.bits(t, self.own(t, q), lnpix) > cap:
                q += 1
        return q

    def recode_q(self, t, q, bits, qmax=None):
        """THE RECODE (CBR, bite 5): q to keep an attempt of bits bits at q (the buffer holds it, or q is the range's
        top), else the smallest qindex above q whose prediction from the attempt — log2( bits ) moved along the model's
        shape — is at most half the fullness, the range's top at most."""
        full = self.room(t)
        qmax = self.qmax if qmax is None else qmax
        if full is None or bits <= full or q >= qmax:
            return q
        cap = tdiv(full, 2)
        if cap < 1:
            return qmax
        lb = log2_q16(bits) - self.shape(t, self.lq(q))
        lc = log2_q16(cap)
        q2 = q + 1
        while q2 < qmax and lb + self.shape(t, self.lq(q2)) > lc:
            q2 += 1
        return q2

    def measure(self, t, q, bits):
        return log2_q16(bits) - log2_q16(self.npix) - self.shape(t, self.lq(q))

    def calibrate(self, q, bits):
        m = self.measure(KEY, q, bits)
        self.S[:2] = [m, m + self.ki]
        self.follow()

    def follow(self):
        """until there has been one, a frame ahead of its turn is taken for two inter frames"""
        if not self.n[AHEAD]:
            self.S[AHEAD] = self.S[INTER] + 65536

    def step(self, x):
        c0, c1, g = self.c
        ya = ((x + self.x[0] * 2 + self.x[1]) * g + self.y[0] * c0 + self.y[1] * c1 + (1 << 23)) >> 24
        self.x = [x, self.x[0]]
        self.y = [ya, self.y[0]]
        return ya

    def update(self, t, q, bits):
        self.learn(t, q, bits)
        self.spend(t, q, bits)

    def learn(self, t, q, bits, still=False):
        m = self.measure(t, q, bits)
        n = self.n[t]
        if t != INTER:
            if n == 0:
                self.S[t] = m
                if t == KEY and self.n[INTER] == 0:
                    self.S[INTER] = m + self.ki
            else:
                self.S[t] += ((m - self.S[t]) * GAIN_KEY) >> 16
        else:
            s = self.S[INTER]
            if n == 0:
                s += ((m - s) * GAIN1) >> 16
                self.delay = DELAY0
                self.c = follower_params(DELAY0)
                self.x = [s << 8, s << 8]
                self.y = [s << 8, s << 8]
            else:
                if self.delay < DELAY_MAX and n >= self.delay:
                    self.delay += 1
                    self.c = follower_params(self.delay)
                if still:                                 # (0.11.10: VP8's and VP9's keeps nothing of the way it went)
                    self.y = [self.y[0]] * 2
                s = self.step(m << 8) >> 8
            self.S[INTER] = s
        self.n[t] = n + 1
        self.follow()

    def picture(self, t, attempt, scene=None):
        """ONE PICTURE of type t, as VP8's and VP9's encoders have it (0.11.8; src/rc.cyr dr_rc_open, dr_rc_again). attempt(
        q, bare ) codes it at index q, or with nothing in it, and says its bits. Returns the index of the one that stays,
        whether it is bare, and the attempts given up as too large, (q, bits) each. The rules: the first picture of all is
        coded once to measure the clip, and the scales are set by it, its own type's from what it came to; then it is coded at
        the index chosen anew, unless that is the same one. (One ahead of its turn is no trial.) Another scene: scene( q ), asked of an inter
        frame behind its first attempt, says None, or how many bits the key frame has that it is better coded as, at the same index: the scales are
        set by that as by a trial, no frame has been coded yet, and it is chosen for anew. What is learned is the first attempt that could stay. While a
        picture has more bits than it may have, it is coded again, coarser: a key frame up to the range's last index as far as
        the buffer goes, every other up to the last there is, and then bare; the ninth one at once at the last index. An inter frame between one ahead of its turn and its turn is no finer than that, as long as `holds` says so.
        The picture that was coded ahead of its turn is no trial when it is shown, nor learned of before there was one. An inter frame's follower has no
        momentum. Of a frame ahead of its turn that was left out the accounts keep nothing but that."""
        if t != AHEAD and self.behind >= self.every:
            self.every = 0                                # (the one that was foreseen has not come)
        plan = self.pick(t)
        q = self.own(t, plan)
        bits, sure = None, t == KEY
        if t == INTER and scene:
            first = attempt(q, False)
            there = scene(q)
            if there is not None:
                m = self.measure(KEY, q, there)
                if not self.n[KEY] + self.n[INTER] and not self.shown(t):
                    self.trial = (q, there)
                self.n, self.S[:2], t = [0, 0, 0], [m, m + self.ki], KEY
                self.follow()
                plan = self.pick(t)
                bits = there if self.own(t, plan) == q else attempt(self.own(t, plan), False)
                q = self.own(t, plan)
            else:
                was, attempt = attempt, lambda at, empty, left=[first]: left.pop() if left else was(at, empty)
        shown = self.shown(t) and not self.n[KEY] + self.n[INTER]
        if bits is None and t != AHEAD and not shown and not self.n[KEY] + self.n[INTER]:
            self.trial = (q, attempt(q, False))
            m = self.measure(t, *self.trial)
            self.S[:2] = [m, m + self.ki] if t == KEY else [m - self.ki, m]
            self.follow()
            plan = self.pick(t)
            if self.own(t, plan) == q:
                bits = self.trial[1]
            q = self.own(t, plan)
        if bits is None:
            bits = attempt(q, False)
        if not shown:
            self.learn(t, q, bits, True)
        top, gave, bare = self.qmax, [], False
        while self.room(t) is not None and bits > self.room(t):
            if q == top:
                if sure:
                    break
                if q == self.qtop:
                    gave.append((q, bits))
                    bits, bare, t = attempt(q, True), True, t if t == AHEAD else INTER
                    break
                top = self.qtop
            gave.append((q, bits))
            q = top if len(gave) > RECODE_MAX else self.recode_q(t, q, bits, top)
            bits = attempt(q, False)
            plan = max(plan, q)
        if t == AHEAD:
            self.hidden, self.held = 0 if bare else q, (self.bpt, self.ways())
        self.spend(t, self.qprev if t == AHEAD and bare else plan, bits)
        return q, bare, gave

    def spend(self, t, q, bits):
        """the accounts, of the picture kept"""
        self.off += (self.bpt if t != AHEAD else 0) - bits
        self.off = max(-2**60, min(2**60, self.off))      # held within +-DRRC_OFF_MAX (0.8.12), so the budget cannot wrap
        if self.mode == CBR:
            self.given += 1
            self.off = min(self.off, self.buf_bits() - self.init_bits())
        self.qprev = q
        if t == AHEAD:                                    # (beside the pictures: none of them is done by it)
            self.behind = 0
        else:
            self.count(t)

    def count(self, t):
        """a picture coded, by the controller's choice or not"""
        if self.left > 0:
            self.left -= 1
        self.since = 1 if t == KEY else self.since + 1
        self.hidden = 0 if t == KEY else self.hidden
        self.behind += 1

    def early(self, q):
        """a frame ahead of its turn, at the encoder's own index, which no picture of the controller's is held to, but its own showing where nothing was measured yet"""
        self.behind, self.hidden, self.held = 0, max(q, 1), None


# ---------------------------------------------------------------- H.264 (0.9.7)
# Table A-1 (ITU-T H.264 06/2026, A.3.1): level_idc: MaxMBPS, MaxBR, MaxCPB, MinCR
H264_LEVELS = {10: (1485, 64, 175, 2), 11: (3000, 192, 500, 2), 12: (6000, 384, 1000, 2), 13: (11880, 768, 2000, 2),
               20: (11880, 2000, 2000, 2), 21: (19800, 4000, 4000, 2), 22: (20250, 4000, 4000, 2),
               30: (40500, 10000, 10000, 2), 31: (108000, 14000, 14000, 4), 32: (216000, 20000, 20000, 4),
               40: (245760, 20000, 25000, 4), 41: (245760, 50000, 62500, 2), 42: (522240, 50000, 62500, 2),
               50: (589824, 135000, 135000, 2), 51: (983040, 240000, 240000, 2), 52: (2073600, 240000, 240000, 2),
               60: (4177920, 240000, 240000, 2), 61: (8355840, 480000, 480000, 2), 62: (16711680, 800000, 800000, 2)}
# THE MEASURED H.264 RATE CURVES (0.9.7): programs/h264-enc.cyr over the first 8 pictures of five clips (scripts/h264-bd.py's
# INTER_CLIPS) at a fixed QP, per ( clip, decide, pixels ): ( QP, the key frame's bits, the mean of the seven P pictures' ).
# decide 8 the 16x16 motion search alone, 15 every Intra choice with it, 63 everything. Below QP 12 the clips part ways (the
# fit's RMS there 0.63 log2 for P pictures against 0.46) and few targets lead: left out.
H264_CURVES = [
    ('foreman', 8, 101376, [(12, 239616, 71157.7), (15, 197448, 52478.9), (18, 162120, 38373.7),
        (21, 132616, 27818.3), (24, 106752, 19970.3), (27, 86768, 14330.3), (30, 68312, 10105.1),
        (33, 54512, 7174.9), (36, 41784, 4784), (39, 31432, 3217.1), (42, 22760, 2189.7), (45, 16880, 1525.7),
        (48, 11416, 936), (51, 8512, 637.7)]),
    ('foreman', 15, 101376, [(12, 174088, 63286.9), (15, 138104, 45868.6), (18, 109520, 33390.9),
        (21, 86800, 24242.3), (24, 68600, 17939.4), (27, 53952, 13614.9), (30, 41776, 9954.3), (33, 32352, 6875.4),
        (36, 24424, 4625.1), (39, 18624, 3067.4), (42, 14256, 2106.3), (45, 11208, 1561.1), (48, 8632, 1084.6),
        (51, 6128, 625.1)]),
    ('foreman', 63, 101376, [(12, 174088, 62594.3), (15, 138104, 45385.1), (18, 109520, 32804.6),
        (21, 86800, 23635.4), (24, 68600, 17562.3), (27, 53952, 13224), (30, 41776, 9710.9), (33, 32352, 6675.4),
        (36, 24424, 4533.7), (39, 18624, 3057.1), (42, 14256, 2173.7), (45, 11208, 1539.4), (48, 8632, 1060.6),
        (51, 6128, 622.9)]),
    ('mobile', 8, 101376, [(12, 538680, 365165.7), (15, 483632, 298316.6), (18, 413088, 237656),
        (21, 358040, 181870.9), (24, 309152, 130649.1), (27, 266208, 87101.7), (30, 198064, 53517.7),
        (33, 163568, 28801.1), (36, 125504, 14146.3), (39, 94592, 7193.1), (42, 70608, 4021.7), (45, 50040, 2446.9),
        (48, 35296, 1668.6), (51, 25792, 1276.6)]),
    ('mobile', 15, 101376, [(12, 463760, 365177.1), (15, 421904, 301941.7), (18, 359312, 241176),
        (21, 314640, 182883.4), (24, 273960, 131958.9), (27, 234736, 87275.4), (30, 168640, 53227.4),
        (33, 138384, 28683.4), (36, 103144, 14181.7), (39, 75368, 7090.3), (42, 55448, 4050.3), (45, 39672, 2534.9),
        (48, 29296, 1674.3), (51, 22048, 1286.9)]),
    ('mobile', 63, 101376, [(12, 463760, 355021.7), (15, 421904, 292448), (18, 359312, 233693.7),
        (21, 314640, 176845.7), (24, 273960, 126682.3), (27, 234736, 83270.9), (30, 168640, 50492.6),
        (33, 138384, 26706.3), (36, 103144, 13088), (39, 75368, 6530.3), (42, 55448, 3811.4), (45, 39672, 2448),
        (48, 29296, 1656), (51, 22048, 1290.3)]),
    ('mobile2', 8, 101376, [(12, 502840, 211802.3), (15, 419312, 166561.1), (18, 354704, 128051.4),
        (21, 298896, 95833.1), (24, 257664, 69156.6), (27, 218432, 47728), (30, 180024, 31587.4),
        (33, 155664, 19606.9), (36, 124256, 11992), (39, 84432, 7004.6), (42, 63016, 4267.4), (45, 43600, 2585.1),
        (48, 30720, 1674.3), (51, 21744, 1160)]),
    ('mobile2', 15, 101376, [(12, 430256, 210644.6), (15, 346872, 166029.7), (18, 293528, 127505.1),
        (21, 241496, 95057.1), (24, 214832, 68553.1), (27, 183728, 46453.7), (30, 151720, 31242.3),
        (33, 136368, 18748.6), (36, 99104, 11941.7), (39, 67960, 7016), (42, 47816, 4253.7), (45, 34512, 2548.6),
        (48, 24800, 1697.1), (51, 18008, 1117.7)]),
    ('mobile2', 63, 101376, [(12, 430256, 189609.1), (15, 346872, 146813.7), (18, 293528, 110381.7),
        (21, 241496, 80221.7), (24, 214832, 56429.7), (27, 183728, 36849.1), (30, 151720, 24302.9),
        (33, 136368, 14289.1), (36, 99104, 9602.3), (39, 67960, 5940.6), (42, 47816, 3784), (45, 34512, 2419.4),
        (48, 24800, 1697.1), (51, 18008, 1154.3)]),
    ('studio', 8, 522240, [(12, 1064552, 223905.1), (15, 752560, 103342.9), (18, 593752, 53798.9),
        (21, 460112, 32341.7), (24, 358136, 18988.6), (27, 278872, 11448), (30, 214096, 7158.9),
        (33, 161832, 4497.1), (36, 120136, 2857.1), (39, 91400, 1781.7), (42, 67120, 1150.9), (45, 49504, 665.1),
        (48, 37232, 372.6), (51, 31416, 224)]),
    ('studio', 15, 522240, [(12, 841208, 214158.9), (15, 585808, 98746.3), (18, 446448, 52443.4),
        (21, 330808, 31084.6), (24, 249816, 18381.7), (27, 188368, 11289.1), (30, 140400, 7070.9),
        (33, 104016, 4514.3), (36, 76808, 2868.6), (39, 59224, 1852.6), (42, 44200, 1120), (45, 33216, 674.3),
        (48, 24912, 368), (51, 20840, 176)]),
    ('studio', 63, 522240, [(12, 841208, 207236.6), (15, 585808, 93369.1), (18, 446448, 48518.9),
        (21, 330808, 28248), (24, 249816, 16917.7), (27, 188368, 10402.3), (30, 140400, 6812.6),
        (33, 104016, 4409.1), (36, 76808, 2848), (39, 59224, 1849.1), (42, 44200, 1105.1), (45, 33216, 676.6),
        (48, 24912, 386.3), (51, 20840, 178.3)]),
    ('testsrc2', 8, 101376, [(12, 141024, 56587.4), (15, 126240, 48456), (18, 109440, 41165.7), (21, 95472, 34950.9),
        (24, 81584, 29000), (27, 70512, 23690.3), (30, 60336, 19132.6), (33, 50336, 14232), (36, 42536, 8962.3),
        (39, 36168, 4971.4), (42, 29568, 2733.7), (45, 24864, 1656), (48, 21408, 1098.3), (51, 19208, 696)]),
    ('testsrc2', 15, 101376, [(12, 87392, 55019.4), (15, 78296, 47364.6), (18, 68672, 40675.4), (21, 60176, 34497.1),
        (24, 52120, 28763.4), (27, 44520, 23798.9), (30, 38296, 19139.4), (33, 30936, 13973.7), (36, 24816, 8750.9),
        (39, 21128, 5110.9), (42, 17296, 2558.9), (45, 14424, 1603.4), (48, 12464, 1388.6), (51, 11504, 733.7)]),
    ('testsrc2', 63, 101376, [(12, 87392, 46482.3), (15, 78296, 39865.1), (18, 68672, 33746.3), (21, 60176, 28715.4),
        (24, 52120, 23891.4), (27, 44520, 19338.3), (30, 38296, 15637.7), (33, 30936, 11678.9), (36, 24816, 7206.9),
        (39, 21128, 3891.4), (42, 17296, 2257.1), (45, 14424, 1349.7), (48, 12464, 1298.3), (51, 11504, 707.4)]),
]
# the model's constants, h264_model_fit's from H264_CURVES (asserted in h264_main)
H264_C, H264_B, H264_S0, H264_KI = (-2042, -3403), (-23152, -43588), 123478, -24085


class H264Controller(Controller):
    """src/h264_rate.cyr's: QPs for indices, QP / 6 their log2 step, 6 QPs at most from one inter frame to the next."""
    qtop = 51

    def __init__(self, w, h, bps, num, den, qmin=0, qmax=51, **kw):
        while num > 1 << 20 or den > 1 << 20:
            num, den = (num + 1) >> 1, (den + 1) >> 1
        super().__init__(None, 8, w, h, bps, num, den, qmin, qmax, **kw)

    def model(self):
        return H264_C, H264_B, H264_S0, H264_KI, (6 << 16) // 6

    def lq(self, q):
        return (q << 16) // 6


class H264Limits:
    """The level's limits on bits as the encoder keeps them (src/h264_rate.cyr's header): for its VCL NAL units a bucket of
    1000 MaxCPB bits, full at the start, 1000 MaxBR a second into it; for the whole stream one of 1200 times them; and
    A.3.1 c and d in bits. Each division rounded down. over: an access unit's bits that are not its slice's, a key
    frame's parameter sets with their start codes; the slice's own start code counts as its."""
    def __init__(self, level, mbs, num, den):
        mbps, br, cpb, cr = H264_LEVELS[level]
        # the longest initial_cpb_removal_delay the size allows, in whole ticks of 90 kHz (D.2)
        self.size = [90000 * cpb // br * br * unit // 90000 for unit in (1000, 1200)]
        self.full = list(self.size)
        self.share = [br * unit * den // num for unit in (1000, 1200)]
        most = 300 if level >= 60 else 172
        self.first = (384 // cr) * max(mbs * most, mbps) // most * 8
        self.next = (384 // cr) * mbps * min(den, num) // num * 8
        self.n = 0

    def room(self, over):
        return min(self.full[0] + over, self.full[1], self.next if self.n else self.first)

    def take(self, bits, over):
        # (after one larger than the buffer held, the next has the usual time: counted anew)
        self.full = [min(max(self.full[k] - (bits - over, bits)[k], 0) + self.share[k], self.size[k]) for k in (0, 1)]
        self.n += 1


def h264_replay(ctl, lim, sizes, overs, keys, trial, recodes, bares):
    """The encoder's loop (src/h264_enc.cyr h264_enc_rated) over what a stream and its driver show: each picture's bits, those
    of its parameter sets, whether it is a key frame, the trial's (qp, bits), {picture: [(qp, bits) given up]}, the pictures coded bare. Returns
    each picture's QP and what is wrong ('' for nothing): an attempt at another QP than the controller had come to, one
    given up that it would have kept, a picture kept that it would have coded again or bare, or a bare one it would not."""
    qps = []
    for k, (bits, over, key) in enumerate(zip(sizes, overs, keys)):
        t = KEY if key else INTER
        room = lim.room(over)
        ctl.limit = max(room, 1)
        q = ctl.pick(t)
        if k == 0:
            if q != trial[0]:
                return qps, 'the trial at %d, not %d' % (trial[0], q)
            ctl.calibrate(*trial)
            q = ctl.pick(t)
        given = list(recodes.get(k, []))
        n = 0
        b = given[0][1] if given else bits
        ctl.learn(t, q, b)                          # the first attempt's size: a later one's is not the clip's
        most = room if key else ctl.room()
        top = ctl.qmax
        while True:
            q2 = ctl.recode_q(t, q, b, top)
            if q2 == q:
                if b <= most or top == 51:
                    break
                top = 51
                continue
            if n >= RECODE_MAX:
                q2 = 51
            if n >= len(given) or given[n] != (q, b):
                return qps, 'picture %d kept at %d (%d bits, %d allowed): it would be coded again at %d' % (k, q, b, room, q2)
            n, q = n + 1, q2
            b = given[n][1] if n < len(given) else bits
        bare = b > most
        if bare:
            if n >= len(given) or given[n] != (q, b):
                return qps, 'picture %d kept at %d, %d bits of %d' % (k, q, b, most)
            n += 1
        if n != len(given) or bare != (k in bares):
            return qps, 'picture %d: %d attempts given up and bare %d, not %d and %d' % (k, len(given), k in bares, n, bare)
        ctl.spend(t, q, bits)
        lim.take(bits, over)
        qps.append(q)
    return qps, ''


def h264_model_fit():
    """model_fit's least squares over H264_CURVES, L = QP / 6: S0 and KI from the sets that decide the Intra choices."""
    out, offs = [], []
    for col in (1, 2):
        a, y = [], []
        for si, (_, _, npix, rows) in enumerate(H264_CURVES):
            for row in rows:
                L = row[0] / 6
                a.append([L * L, L] + [1.0 if j == si else 0.0 for j in range(len(H264_CURVES))])
                y.append(math.log2(row[col] / npix))
        x = solve(a, y)
        out.append((round(x[0] * 65536), round(x[1] * 65536)))
        offs.append(x[2:])
    m = [i for i, c in enumerate(H264_CURVES) if c[1] != 8]
    s0 = round(sum(offs[0][i] for i in m) / len(m) * 65536)
    ki = round(sum(offs[1][i] - offs[0][i] for i in m) / len(m) * 65536)
    return (out[0][0], out[1][0]), (out[0][1], out[1][1]), s0, ki


def h264_table_a1(path):
    """Table A-1 as the spec's text prints it, a value a line: level_idc: ( MaxMBPS, MaxBR, MaxCPB, MinCR )."""
    with open(path, encoding='utf-8') as f:
        text = f.read()
    at = text.index('consecutive MBs', text.index('ratio MinCR'))
    cells = [c.replace(' ', '') for c in text[at:at + 4000].split('\n')]
    cells = [c for c in cells if re.fullmatch(r'\d[\d.b]*|[-\u2212]', c)]
    out = {}
    for i in range(20):                             # twenty rows of nine: the level, eight columns
        lev, mbps, _, _, br, cpb, _, cr, _ = cells[i * 9:i * 9 + 9]
        if lev != '1b':
            out[int(lev.replace('.', '')) if '.' in lev else int(lev) * 10] = tuple(int(x) for x in (mbps, br, cpb, cr))
    return out


def h264_size(kind, k, q):
    """a synthetic picture's bits: k -1 the trial's; the step 2^( q / 6 ) roughly, in integers"""
    st = (16 + 3 * (q % 6)) << (q // 6)
    kk = max(k, 0)
    if kind == 1:                                   # complexity rising
        return (24000000 if kk == 0 else 6000000 + 200000 * kk) // (st + 60) + 37 * ((kk * 7) % 5)
    if kind == 2:                                   # a scene sixteen times harder from picture 8 on
        return (12000000 if kk == 0 else 2000000 if kk < 8 else 32000000) // (st + 40)
    if kind == 3:                                   # nothing at any QP but a floor the level has no room for
        return 40000 + 3000000 // (st + 40)
    return (30000000 if kk % 10 == 0 else 5000000 + 90000 * (kk % 10)) // (st + 50)   # a key frame every ten


H264_SCENARIOS = [
    # ( name, level_idc, w, h, bps, num, den, qmin, qmax, left, kind, types, the controller's other settings )
    ('A rising, 176x144, 300 kb/s at 30, 24 pictures told, level 1.2', 12, 176, 144, 300000, 30, 1, 0, 51, 24, 1,
     [KEY] + [INTER] * 23, {}),
    ('B a harder scene at 8, 352x288, 600 kb/s at 30000/1001, untold, level 1.3', 13, 352, 288, 600000, 30000, 1001, 0,
     51, 0, 2, [KEY] + [INTER] * 23, {}),
    ('C CBR, the same through 300 ms from 150: coded again', 13, 352, 288, 600000, 30, 1, 0, 51, 24, 2,
     [KEY] + [INTER] * 23, dict(mode=CBR, buf_ms=300, init_ms=150)),
    ('D level 1 and pictures of 40000 bits at least: bare', 10, 176, 144, 64000, 15, 1, 0, 40, 16, 3,
     [KEY] + [INTER] * 15, {}),
    ('E the same all intra: past 40 to 51, then grey', 10, 176, 144, 64000, 15, 1, 0, 40, 12, 3, [KEY] * 12, dict(keyint=1)),
    ('F CQ, a floor of 30, a key frame every 10', 20, 352, 288, 1000000, 25, 1, 0, 51, 30, 4,
     [KEY if k % 10 == 0 else INTER for k in range(30)], dict(mode=CQ, floor=30, keyint=10)),
]


def h264_encode_like(ctl, lim, sizes_of, types):
    """h264_enc_rated's loop over synthetic sizes: a bare picture 120 bits, or for a key frame 8 a
    macroblock and 40 bytes. Each
    picture's QP (100 more when bare), the trial, the attempts given up."""
    qs, trial, gave = [], None, []
    for k, t in enumerate(types):
        over = 320 if t == KEY else 0               # (parameter sets of 40 bytes with their start codes)
        room = lim.room(over)
        ctl.limit = max(room, 1)
        q = ctl.pick(t)
        if k == 0:
            trial = (q, sizes_of(-1, q))
            ctl.calibrate(*trial)
            q = ctl.pick(t)
        b = sizes_of(k, q)
        ctl.learn(t, q, b)
        most = room if t == KEY else ctl.room()
        top, n = ctl.qmax, 0
        while True:
            q2 = ctl.recode_q(t, q, b, top)
            if q2 == q:
                if b <= most or top == 51:
                    break
                top = 51
                continue
            if n >= RECODE_MAX:
                q2 = 51
            gave.append((k, q, b))
            q, b, n = q2, sizes_of(k, q2), n + 1
        if b > most:
            gave.append((k, q, b))
            b = 8 * lim.mbs + 320 if t == KEY else 120
            ctl.spend(t, q, b)
            q += 100
        else:
            ctl.spend(t, q, b)
        lim.take(b, over)
        qs.append(q)
    return qs, trial, gave


def h264_main():
    """--h264: the known answers tests/h264_rate.tcyr asserts."""
    fit = h264_model_fit()
    assert fit == (H264_C, H264_B, H264_S0, H264_KI), fit
    print('the model of %d curves: C %s, B %s, S0 %d, KI %d' % (len(H264_CURVES), *fit))
    spec = os.path.join(ROOT, 'build', 'h264-spec', 'h264-202606.txt')
    if os.path.exists(spec):
        table = h264_table_a1(spec)
        assert table == H264_LEVELS, [(k, table.get(k), v) for k, v in H264_LEVELS.items() if table.get(k) != v]
        print('Table A-1: MaxMBPS, MaxBR, MaxCPB and MinCR of 19 levels as the spec prints them')
    else:
        print('Table A-1: NOT CHECKED (no %s)' % spec)
    dg = 0
    for lev in H264_LEVELS:
        for v in H264_LEVELS[lev]:
            dg = (dg * 31 + v) % (1 << 40)
    print('Table A-1 digest %d' % dg)
    dg = 0
    for lev in H264_LEVELS:
        for mbs, num, den in ((99, 15, 1), (396, 30000, 1001), (3600, 172, 1), (8160, 1, 3), (1, 2147483647, 7158279)):
            lim = H264Limits(lev, mbs, num, den)
            for v in (*lim.size, *lim.share, lim.first, lim.next):
                dg = (dg * 31 + v) % (1 << 40)
    print('the limits of 19 levels at 5 sizes and rates, digest %d' % dg)
    ctl = H264Controller(176, 144, 300000, 30, 1)
    ln = log2_q16(176 * 144)
    print('predicted bits at QP 12 22 26 37 51: key %s, inter %s' % tuple(
        [ctl.bits(t, q, ln) for q in (12, 22, 26, 37, 51)] for t in (KEY, INTER)))
    for name, lev, w, h, bps, num, den, qmin, qmax, left, kind, types, extra in H264_SCENARIOS:
        ctl = H264Controller(w, h, bps, num, den, qmin, qmax, left=left, **extra)
        lim = H264Limits(lev, ((w + 15) // 16) * ((h + 15) // 16), num, den)
        lim.mbs = ((w + 15) // 16) * ((h + 15) // 16)
        qs, trial, gave = h264_encode_like(ctl, lim, lambda k, q: h264_size(kind, k, q), types)
        print('scenario %s\n  trial qp %d bits %d\n  qp %s\n  after: scales %d %d, off %d, the level\'s buffers %d %d' % (
            name, *trial, ' '.join(map(str, qs)), ctl.S[0], ctl.S[1], ctl.off, *lim.full))
        print('  given up: %d, digest %d; the first %s' % (
            len(gave), digest31([v for g in gave for v in g]), gave[:3]))


def digest31(vs):
    dg = 0
    for v in vs:
        dg = (dg * 31 + v) % (1 << 40)
    return dg


def encode_like(ctl, sizes_of, types):
    """the encoder's loop: picture k of type types[k] at the controller's choice, its bits sizes_of(k, q); the first
    key frame twice (the trial); a CBR picture that would run the buffer dry coded again (recode_q), each discarded
    attempt (k, q, bits) kept in ctl.recodes. Returns each picture's qindex, and the trial (q, bits)."""
    qs = []
    trial = None
    ctl.recodes = []
    for k, t in enumerate(types):
        q = ctl.pick(t)
        if k == 0 and t == KEY:
            tb = sizes_of(-1, q)
            trial = (q, tb)
            ctl.calibrate(q, tb)
            q = ctl.pick(t)
        b = sizes_of(k, q)
        n = 0
        while n < RECODE_MAX:
            q2 = ctl.recode_q(t, q, b)
            if q2 <= q:
                break
            ctl.recodes.append((k, q, b))
            q, b, n = q2, sizes_of(k, q2), n + 1
        ctl.update(t, q, b)
        qs.append(q)
    return qs, trial


# ---------------------------------------------------------------- the suite's known answers


def digests(ac):
    out = []
    out.append(('log2, x = 1..4096, position-weighted', sum((x * log2_q16(x)) for x in range(1, 4097))))
    out.append(('log2 around 2^20, x = 2^20-2048..2^20+2047', sum(((i + 1) * log2_q16((1 << 20) - 2048 + i))
                                                                  for i in range(4096))))
    d = 0
    for k in range(1, 62):
        for dd in (-1, 0, 1):
            d += k * log2_q16((1 << k) + dd)
    out.append(('log2 at 2^k - 1, 2^k, 2^k + 1, k = 1..61', d))
    # a 64-bit LCG (Knuth's MMIX constants), each value's top 62 bits
    v = 1
    d = 0
    for i in range(1000):
        v = (v * 6364136223846793005 + 1442695040888963407) & ((1 << 64) - 1)
        d += (i + 1) * log2_q16(v >> 2)
    out.append(('log2 of 1000 LCG values below 2^62', d))
    out.append(('exp2, y = -1.0..30.0 step 97/65536', sum(exp2_q16(y) for y in range(-65536, 30 << 16, 97))))
    out.append(('exp2 >> 20, y = 30.0..61.0 step 4093/65536', sum(exp2_q16(y) >> 20
                                                                  for y in range(30 << 16, 61 << 16, 4093))))
    for bd in (8, 10, 12):
        out.append(('lq at %d bits, position-weighted over q = 0..255' % bd, sum((q + 1) * lq(ac, q, bd)
                                                                                for q in range(256))))
    return out


def points():
    return [('log2(1)', log2_q16(1)), ('log2(2)', log2_q16(2)), ('log2(3)', log2_q16(3)),
            ('log2(2^62 - 1)', log2_q16((1 << 62) - 1)), ('log2(0)', log2_q16(0)),
            ('exp2(0)', exp2_q16(0)), ('exp2(1.0)', exp2_q16(65536)), ('exp2(-0.5)', exp2_q16(-32768)),
            ('exp2(-1.0)', exp2_q16(-65536)), ('exp2(-1.0 - 2^-16)', exp2_q16(-65537)),
            ('exp2(0.5)', exp2_q16(32768)), ('exp2(1.5)', exp2_q16(98304)), ('exp2(40.0)', exp2_q16(40 << 16)),
            ('exp2(61.0) (held below)', exp2_q16(61 << 16)), ('exp2(70.0) (held below)', exp2_q16(70 << 16))]


# SCENARIOS: a controller driven by sizes from an integer formula of the picture and its qindex (both sides compute it:
# tests/av1_enc_rc.tcyr rct_size), picture -1 the trial (picture 0's formula)
def size_of(ac, kind, k, q):
    kk = max(k, 0)
    a = ac[8][q]
    if kind == 1:      # complexity rising: a key frame, then inter frames a little dearer each
        base = 3000000 if kk == 0 else 900000 + 25000 * kk
        return base // (a + 16) + 37 * ((kk * 7) % 5)
    if kind == 2:      # heavy: far above the target at any qindex
        return 50000000 // (a + 4)
    if kind == 3:      # a four-picture cycle
        return (4000000 if kk == 0 else (1200000, 700000, 1500000, 900000)[kk % 4]) // (a + 10)
    if kind == 4:      # two key frames (pictures 0 and 10)
        return (5000000 if kk in (0, 10) else 600000 + 9000 * (kk % 10)) // (a + 8)
    if kind == 6:      # a key frame of 8000 bits at any qindex, then dear inter frames: the first inter frame moves far
        return 8000 if kk == 0 else 1200000 // (a + 12)
    if kind == 7:      # fifteen cheap inter frames, then dear ones: CBR's buffer fills past its size, then drains
        return (60000 if kk == 0 else (20000 if kk < 16 else 3000000)) // (a + 8)
    if kind == 8:      # a scene cut at picture 12: that one picture six times dearer (bite 5)
        return (3000000 if kk == 0 else (4800000 if kk == 12 else 800000)) // (a + 10)
    if kind == 9:      # a key frame every 10 pictures, five times an inter frame (bite 6)
        return (5000000 if kk % 10 == 0 else 1000000 + 9000 * (kk % 10)) // (a + 8)
    if kind == 10:     # a key frame every 8 pictures (bite 6)
        return (4000000 if kk % 8 == 0 else 700000) // (a + 10)
    # kind 5: a scene that turns 8x cheaper at picture 6 and back at 11: the clamp, both ways
    base = 2500000 if kk == 0 else (150000 if 6 <= kk < 11 else 1200000)
    return base // (a + 12)


SCENARIOS = [
    # (name, bd, w, h, bps, fps_num, fps_den, qmin, qmax, left, kind, types)
    ('A rising, 8-bit 176x144, 400 kb/s, 24 pictures told', 8, 176, 144, 400000, 30, 1, 1, 255, 24, 1,
     [KEY] + [INTER] * 23),
    ('B heavy, 10-bit 64x64, 20 kb/s, range 20..200', 10, 64, 64, 20000, 30, 1, 20, 200, 12, 2,
     [KEY] + [INTER] * 11),
    ('C a cycle, 8-bit 320x240, 1 Mb/s at 60000/1001, length not told', 8, 320, 240, 1000000, 60000, 1001, 1,
     255, 0, 3, [KEY] + [INTER] * 39),
    ('D two key frames, 12-bit 128x96, 300 kb/s at 25', 12, 128, 96, 300000, 25, 1, 1, 255, 20, 4,
     [KEY] + [INTER] * 9 + [KEY] + [INTER] * 9),
    ('E a cheap stretch, 8-bit 176x144, 300 kb/s: the step clamp both ways', 8, 176, 144, 300000, 30, 1, 1, 255, 16,
     5,
     [KEY] + [INTER] * 15),
    ('F rising at 5 pictures a second, length not told: the 12-picture window', 8, 176, 144, 60000, 5, 1, 1, 255, 0, 1,
     [KEY] + [INTER] * 19),
    ('G a fixed-size key frame: the first inter frame free of the step clamp', 8, 176, 144, 300000, 30, 1, 1, 255, 10,
     6, [KEY] + [INTER] * 9),
    # bite 4
    ('H CBR, a 150 ms buffer starting at 75: the hard limit', 8, 176, 144, 400000, 30, 1, 1, 255, 24, 1,
     [KEY] + [INTER] * 23, dict(mode=CBR, buf_ms=150, init_ms=75)),
    ('I CBR untold, a 500 ms buffer at 250: what overflows is lost', 8, 176, 144, 300000, 30, 1, 1, 255, 0, 7,
     [KEY] + [INTER] * 27, dict(mode=CBR, buf_ms=500, init_ms=250)),
    ('J CQ, the floor at 60', 8, 176, 144, 400000, 30, 1, 1, 255, 24, 1, [KEY] + [INTER] * 23,
     dict(mode=CQ, floor=60)),
    # bite 5
    ('K CBR, a scene cut at picture 12 through a 200 ms buffer: coded again', 8, 176, 144, 300000, 30, 1, 1, 255, 24,
     8, [KEY] + [INTER] * 23, dict(mode=CBR, buf_ms=200, init_ms=100)),
    # bite 6
    ('L a key frame every 10, 30 pictures told: the plan counts them', 8, 176, 144, 400000, 30, 1, 1, 255, 30, 9,
     [KEY if k % 10 == 0 else INTER for k in range(30)], dict(keyint=10)),
    ('M CBR untold, a key frame every 8 through a 500 ms buffer at 250', 8, 176, 144, 300000, 30, 1, 1, 255, 0, 10,
     [KEY if k % 8 == 0 else INTER for k in range(28)], dict(mode=CBR, buf_ms=500, init_ms=250, keyint=8)),
]
# bite 6: the window's key frames at their edges — (the interval, the distance since the last key frame, the type,
# the window)
WK_CASES = [(10, 0, KEY, 30), (10, 0, KEY, 31), (10, 0, KEY, 10), (10, 0, KEY, 11), (10, 9, INTER, 1),
            (10, 9, INTER, 2), (10, 1, INTER, 9), (10, 1, INTER, 10), (10, 11, INTER, 9), (10, 11, INTER, 10),
            (1, 0, KEY, 12), (1, 5, INTER, 12), (0, 3, INTER, 60), (240, 1, INTER, 1048576), (10, 7, KEY, 30)]


def scenario(ac, sc):
    name, bd, w, h, bps, fn, fd, qmin, qmax, left, kind, types = sc[:12]
    extra = sc[12] if len(sc) > 12 else {}
    ctl = Controller(ac, bd, w, h, bps, fn, fd, qmin, qmax, left, **extra)
    qs, trial = encode_like(ctl, lambda k, q: size_of(ac, kind, k, q), types)
    return qs, trial, ctl


def ivf_tus(path):
    import struct
    b = open(path, 'rb').read()
    p = struct.unpack('<H', b[6:8])[0]
    out = []
    while p + 12 <= len(b):
        n = struct.unpack('<I', b[p:p + 4])[0]
        out.append(b[p + 12:p + 12 + n])
        p += 12 + n
    return out


def tu_type(tu):
    """the controller's frame type of a temporal unit (bite 6): its frame OBU's frame_type (5.3.2 obu_header, 5.9.2:
    show_existing_frame, then frame_type, the payload's first bits when reduced_still_picture_header is 0, as drishti's
    always is), KEY for a KEY_FRAME and INTER otherwise; None for no frame"""
    p = 0
    while p < len(tu):
        h = tu[p]
        t, ext, has_size = (h >> 3) & 15, (h >> 2) & 1, (h >> 1) & 1
        p += 1 + ext
        sz = len(tu) - p
        if has_size:
            sz, sh = 0, 0
            while True:
                v = tu[p]
                p += 1
                sz |= (v & 127) << sh
                sh += 7
                if v < 128:
                    break
        if t in (3, 6):           # OBU_FRAME_HEADER, OBU_FRAME
            if tu[p] >> 7:
                return None       # show_existing_frame: no frame coded
            return KEY if ((tu[p] >> 5) & 3) == 0 else INTER
        p += sz
    return None


def replay(ac, args):
    """--replay BPS FPSN FPSD QMIN QMAX W H BD TRIAL_BITS IVF [MODE BUFMS INITMS FLOOR [RECODES [KEYINT]]]: the
    controller over a stream's own sizes and frame types (its temporal units, the clip's length told as
    av1_encoder_encode_ivf tells it), the trial's bits from enc-check, (bite 5) the attempts CBR discarded, from
    enc-check's RC recode lines: RECODES is 'k:q:bits,...' in the order coded, or '-' for none, and (bite 6) the key
    frame interval the plan counts on (0, none, when not given). Prints five lines: the trial's qindex; each picture's,
    space-separated; the stream's bits (its temporal units'); the buffer's underflows and its lowest fullness; and
    'recodes N' — with ' MISMATCH ...' when an attempt is not at the qindex the controller had come to, or a picture
    was kept that the controller would have coded again."""
    bps, fn, fd, qmin, qmax, w, h, bd, tbits = (int(v) for v in args[:9])
    tus = ivf_tus(args[9])
    sizes = [len(tu) * 8 for tu in tus]
    types = [tu_type(tu) for tu in tus]
    assert types and types[0] == KEY and None not in types, types
    keyint = int(args[15]) if len(args) >= 16 else 0
    mode, buf_ms, init_ms, floor = (int(v) for v in args[10:14]) if len(args) >= 14 else (VBR, BUFMS0, INITMS0, 0)
    recs = {}
    nrec = 0
    if len(args) >= 15 and args[14] != '-':
        for item in args[14].split(','):
            k, q, b = (int(v) for v in item.split(':'))
            recs.setdefault(k, []).append((q, b))
            nrec += 1
    ctl = Controller(ac, bd, w, h, bps, fn, fd, qmin, qmax, len(sizes), mode, buf_ms, init_ms, floor, keyint)
    out = []
    tq = None
    bad = ''
    last_key = 0
    for k, b in enumerate(sizes):
        t = types[k]
        # bite 6: a key frame nothing scheduled (not the first, not the interval's) is a scene cut the encoder coded as
        # an inter frame first: to the controller the inter frame it chose for — picked, recoded and learned as one —
        # with the interval counted from it (dr_rc_key_restart)
        scheduled = k == 0 or (keyint > 0 and k - last_key >= keyint)
        cut = t == KEY and not scheduled
        if t == KEY:
            last_key = k
        if cut:
            t = INTER
        q = ctl.pick(t)
        if k == 0:
            tq = q
            ctl.calibrate(q, tbits)
            q = ctl.pick(t)
        att = recs.get(k, [])
        for i, (aq, ab) in enumerate(att):
            q2 = ctl.recode_q(t, q, ab)
            if not bad and (aq != q or q2 <= q):
                bad = ' MISMATCH picture %d attempt %d at %d (the controller at %d, then %d)' % (k, i, aq, q, q2)
            q = q2
        if not bad and len(att) < RECODE_MAX and ctl.recode_q(t, q, b) != q:
            bad = ' MISMATCH picture %d kept at %d (%d bits): it would be coded again' % (k, q, b)
        ctl.update(t, q, b)
        if cut:
            ctl.since = 1
        out.append(q)
    if not bad and set(recs) - set(range(len(sizes))):
        bad = ' MISMATCH attempts for a picture the stream does not have'
    print(tq)
    print(' '.join(str(q) for q in out))
    print(sum(sizes))
    # CBR: the buffer as the controller models it (and libaom's update_buffer_level): before each picture's bits are
    # taken; an underflow when they exceed it
    full = ctl.bps * init_ms // 1000
    lo, under = full, 0
    for b in sizes:
        full -= b
        under += full < 0
        lo = min(lo, full)
        full = min(full + ctl.bpt, ctl.bps * buf_ms // 1000)
    print('%d %d' % (under, lo))
    print('recodes %d%s' % (nrec, bad))


def main():
    if '--h264' in sys.argv:
        return h264_main()
    src = os.path.join(ROOT, 'ref', 'aom', 'av1', 'common', 'quant_common.c')
    if '--src' in sys.argv:
        i = sys.argv.index('--src')
        src = sys.argv[i + 1]
        del sys.argv[i:i + 2]
    ac = load_ac(src)
    if len(sys.argv) > 1 and sys.argv[1] == '--replay':
        replay(ac, sys.argv[2:])
        return
    check_fixed_point()
    fit = model_fit(ac)
    assert fit == (MODEL_C, MODEL_B, MODEL_S0, MODEL_KI), fit
    print('model: C %s B %s S0 %d KI %d — the least-squares fit of CURVES (%d curves)' % (
        MODEL_C, MODEL_B, MODEL_S0, MODEL_KI, len(CURVES)))
    print('exp2 factors:', ' '.join(str(k) for k in EXP2_K))
    for name, v in points():
        print('  %-28s %d' % (name, v))
    for name, v in digests(ac):
        print('  %-60s %d' % (name, v))
    for d in (DELAY0, DELAY0 + 1, DELAY_MAX):
        print('  follower coefficients at delay %2d: c0 c1 g = %d %d %d' % ((d,) + follower_params(d)))
    assert STEP_MAX == round(math.log2(1.25) * 65536)
    print('step: log2( 5/4 ) in Q16 = %d; log2( round( 2^30.5 ) ) = %d (the mantissa squares to 2^31 exactly)' % (
        STEP_MAX, log2_q16(1518500250)))
    # the budget's floor: a tiny model, the bits off target driven to -10^9; the window of 60 must cost 480 bits
    ctl = Controller(ac, 8, 176, 144, 300000, 30, 1, 1, 255, 0)
    ctl.calibrate(255, 1)
    ctl.off = -1000000000
    print('floor: key scale %d, inter %d, the pick %d' % (ctl.S[0], ctl.S[1], ctl.pick(KEY)))
    # a tie: the budget exactly half way between two qindices' window predictions keeps the higher (cheaper)
    ctl = Controller(ac, 8, 176, 144, 300000, 30, 1, 1, 255, 0)
    ctl.off = 665944
    lnp = log2_q16(176 * 144)
    t95 = ctl.bits(KEY, 95, lnp) + 59 * ctl.bits(INTER, 95, lnp)
    t96 = ctl.bits(KEY, 96, lnp) + 59 * ctl.bits(INTER, 96, lnp)
    assert t95 - (60 * ctl.bpt + ctl.off) == (60 * ctl.bpt + ctl.off) - t96
    print('tie: off 665944, window 95 -> %d, 96 -> %d, the pick %d' % (t95, t96, ctl.pick(KEY)))
    # bite 4: CBR's hard limit at an exact tie (the plan alone picks 197; the limit climbs to 201, where the fullness
    # / 2 is a key frame's prediction exactly: kept), and
    # what VBR and CBR keep of 70 pictures of nothing (VBR every bit; CBR its buffer's room, 6 s - 4 s at 300 kb/s)
    ctl = Controller(ac, 8, 176, 144, 300000, 30, 1, 1, 255, 0, mode=CBR)
    ctl.off = -1186590
    print('cbr tie: fullness %d, a key frame at 201 %d bits, the pick %d' % (
        ctl.fullness(), ctl.bits(KEY, 201, log2_q16(176 * 144)), ctl.pick(KEY)))
    for mode in (VBR, CBR):
        ctl = Controller(ac, 8, 176, 144, 300000, 30, 1, 1, 255, 0, mode=mode)
        for _ in range(70):
            ctl.update(INTER, 100, 0)
        print('70 empty pictures, mode %d: off %d' % (mode, ctl.off))
    # bite 5: the recode at its edges. A 200 ms buffer at 100 holds 30000 bits: a picture of exactly that is kept, one
    # bit more is coded again; at the range's top it is kept, VBR keeps everything, and with nothing left (a fullness
    # of 1, half of it 0) the range's top. 31348 bits at 60 move to 125 at exactly the log of half the fullness: kept
    ctl = Controller(ac, 8, 176, 144, 300000, 30, 1, 1, 255, 0, mode=CBR, buf_ms=200, init_ms=100)
    print('recode: fullness %d; at 60, 30000 bits -> %d, 30001 -> %d, 90000 -> %d; 10^9 at 255 -> %d' % (
        ctl.fullness(), ctl.recode_q(INTER, 60, 30000), ctl.recode_q(INTER, 60, 30001), ctl.recode_q(INTER, 60, 90000),
        ctl.recode_q(INTER, 255, 10 ** 9)))
    lb = log2_q16(31348) - ctl.shape(INTER, ctl.lq(60))
    assert lb + ctl.shape(INTER, ctl.lq(125)) == log2_q16(tdiv(ctl.fullness(), 2))
    assert ctl.recode_q(INTER, 60, 31348) == 125
    print('recode tie: 31348 bits at 60 -> %d (log2 of half the fullness exactly)' % ctl.recode_q(INTER, 60, 31348))
    ctl.qmax = 150
    print('recode, the range [ 1, 150 ]: 90000 bits at 60 -> %d (its top)' % ctl.recode_q(INTER, 60, 90000))
    ctl.qmax = 255
    ctl.off = -29999
    print('recode: fullness %d, 2 bits at 60 -> %d; VBR, 10^9 bits at 60 -> %d' % (
        ctl.fullness(), ctl.recode_q(INTER, 60, 2), Controller(ac, 8, 176, 144, 300000, 30, 1, 1, 255, 0).recode_q(
            INTER, 60, 10 ** 9)))
    # an absurd measurement: a key frame of 2^62 - 1 bits at qindex 255. Every prediction is held at 2^40, so the
    # window's sum (12 pictures here) never wraps, and nothing fits the budget: the range's top
    ctl = Controller(ac, 8, 176, 144, 300000, 30, 1, 1, 255, 0)
    ctl.calibrate(255, (1 << 62) - 1)
    print('absurd: the key scale %d, the pick %d, a key frame predicted %d bits at qindex 1' % (
        ctl.S[0], ctl.pick(KEY), ctl.bits(KEY, 1, log2_q16(176 * 144))))
    ctl = Controller(ac, 8, 176, 144, 300000, 30, 1, 1, 255, 0)
    rows = []
    for ki, since, t, w in WK_CASES:
        ctl.keyint, ctl.since = ki, since
        rows.append('%d/%d/%s/%d->%d' % (ki, since, 'K' if t == KEY else 'I', w, ctl.window_keys(t, w)))
    print('window keys (interval/since/type/window): %s' % ' '.join(rows))
    for sc in SCENARIOS:
        qs, trial, ctl = scenario(ac, sc)
        print('scenario %s' % sc[0])
        print('  trial q %d bits %d' % trial)
        print('  q  %s' % ' '.join(str(q) for q in qs))
        print('  after: scales %d %d, off %d, delay %d' % (ctl.S[0], ctl.S[1], ctl.off, ctl.delay))
        if ctl.recodes:
            print('  recodes: %s' % ' '.join('%d:%d:%d' % r for r in ctl.recodes))


if __name__ == '__main__':
    main()
