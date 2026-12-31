#!/usr/bin/env -S python3 -P
"""scripts/refs/vp9_fwd_ref.py: VP9's forward transforms and quantizer (0.11.6), the known answers of tests/vp9_ftx.tcyr.

The standard defines the decoder's half (8.6.2, 8.7): what is here is derived from it, and not from src/vp9_ftx.cyr. The port of the inverse
transforms (vp9_pic_ref.py) runs once and says each of its steps; a forward transform is these from the last to the first, each turned over:

  a turn ( B, SB )     x = c a - s b, y = s a + c b   becomes   a = c x + s y, b = c y - s x, each rounded once
  a sum and difference ( H, SH )                      itself, exact
  an order of numbers, a change of sign               the order back, itself

  --check    what src/vp9_ftx.cyr says of them: that this is the inverse but for a factor; that no value within a line of an inverse transform is more
             than sqrt( 2 ) times the most that comes out, nor than sqrt( 2 ) times the sum of what goes in; that two lanes of 32 bits have room for
             all that a forward one makes; that the quantizer's product and shift is the division; that a block comes back within what its steps
             allow; that a block that `fits` has no value the standard has no room for, and that 4x4 always does
  --answers  the known answers: sums over drawn blocks of every size and type
"""
import importlib.util
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    if name not in sys.modules:
        sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + '.py'))
        sys.modules[name] = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(sys.modules[name])
    return sys.modules[name]


pic = load('vp9_pic_ref')
MASK = (1 << 64) - 1
WHT = 4
TYPES = [(2, k) for k in range(5)] + [(3, k) for k in range(4)] + [(4, k) for k in range(4)] + [(5, 0)]
FITS = 23124
TOP = 66500      # no coefficient is more in the units of vp9_fwd
UP = {2: 5, 3: 3, 4: 1, 5: 0}   # what the differences are shifted by before the columns; and those of 32x32 are halved before the rows


# ---------------------------------------------------------------- one line

class Steps(pic.Line):
    """the steps of an inverse transform, as the port takes them"""

    def __init__(self, n):
        super().__init__(range(n), 64)
        self.steps = []

    def B(self, a, b, angle, flip):
        self.steps.append(('turn', a, b, pic.cos64(angle), pic.sin64(angle), flip))

    SB = B

    def H(self, a, b, flip):
        self.steps.append(('sum',) + ((b, a) if flip else (a, b)))

    def SH(self, a, b):
        self.steps.append(('sum', a, b))

    def put(self, i, v):
        self.steps.append(('sign', i))

    def order(self, f, *a):
        self.T = list(range(len(self.T)))
        f(*a)
        self.steps.append(('order', list(self.T)))

    def dct(self, n):   # (its first two lines are the order, the rest is dct_steps)
        self.order(lambda: setattr(self, 'T', [pic.brev(n, i) for i in range(1 << n)]))
        self.dct_steps(n)

    def adst_in(self, n):
        self.order(super().adst_in, n)

    def adst_out(self, n):
        self.order(super().adst_out, n)


def steps(n, sine, kept={}):
    if (n, sine) not in kept:
        s = Steps(1 << n)
        if sine:
            s.adst(n)
        else:
            s.dct(n)
        kept[n, sine] = s.steps
    return kept[n, sine]


def forward(line, n, sine, see=None):
    """1 << n numbers through the transform; see: is shown what is rounded, before it is"""
    def r(v):
        if see:
            see(v)
        return v + 8192 >> 14
    t = list(line)
    if sine and n == 2:   # 8.7.1.6 is one matrix: this is it turned over
        _, a, b, c, d = pic.SINPI
        return [r(a * t[0] + b * t[1] + c * t[2] + d * t[3]), r(c * (t[0] + t[1] - t[3])), r(d * t[0] - a * t[1] - c * t[2] + (d - a) * t[3]),
                r(b * t[0] - d * t[1] + c * t[2] + (b - d) * t[3])]
    for s in reversed(steps(n, sine)):
        if s[0] == 'turn':
            _, a, b, c, z, flip = s
            x, y = (t[b], t[a]) if flip else (t[a], t[b])
            t[a], t[b] = r(c * x + z * y), r(c * y - z * x)
        elif s[0] == 'sum':
            _, a, b = s
            t[a], t[b] = t[a] + t[b], t[a] - t[b]
        elif s[0] == 'sign':
            t[s[1]] = -t[s[1]]
        else:
            was = list(t)
            for i, k in enumerate(s[1]):
                t[k] = was[i]
    return t


def unwht(line):
    """what gives the line back through 8.7.1.10 (with no shift)"""
    a, b, c, d = line
    a, d = a + b, d - c   # (before the last two steps)
    e = a - d >> 1
    b, c = e - b, e - c
    return [a - c, c, d + b, b]


def turned(m):
    return [list(r) for r in zip(*m)]


def transform(x, n, kind):
    """the differences x, by rows, in the units of vp9_fwd"""
    if kind == WHT:
        return [[4 * v for v in unwht(r)] for r in turned([unwht(c) for c in turned(x)])]
    cols = [forward([v << UP[n] for v in c], n, kind & 1) for c in turned(x)]
    if n == 5:
        cols = [[v + 1 >> 1 for v in c] for c in cols]
    return [forward(r, n, kind >> 1) for r in turned(cols)]


# ---------------------------------------------------------------- the quantizer

def level(w, factor, n, rounding):
    step = factor << 5 - n
    a = (abs(w) + (step * rounding >> 7)) // step
    return -a if w < 0 else a


def quantized(w, n, kind, dc, ac, rounding, scan):
    """the levels in the order of the scan up to the last that is not 0, and the coefficients by place"""
    if kind == WHT:
        lev = [w[at >> n][at & (1 << n) - 1] // 4 for at in scan]
    else:
        lev = [level(w[at >> n][at & (1 << n) - 1], ac if at else dc, n, rounding) for at in scan]
    while lev and lev[-1] == 0:
        lev.pop()
    c = {}
    for at, v in zip(scan, lev):
        if v:
            c[at] = (abs(v) * (4 if kind == WHT else ac if at else dc) >> (n == 5)) * (-1 if v < 0 else 1)
    return lev, c


def fits(c, n, kind):
    """vp9_fits: from the sum of the coefficients, or from what the rows and the columns give"""
    s = sum(abs(v) for v in c.values())
    if s <= FITS:
        return True
    if kind == 0 and set(c) == {0}:
        return s < 32768
    n0 = 1 << n
    rows = [[c.get(i * n0 + j, 0) for j in range(n0)] for i in range(n0)]

    def through(r, sine):
        t = pic.Line(r, 64)
        if sine:
            t.adst(n)
        else:
            t.dct(n)
        return t.T
    rows = [through(r, kind >> 1) if any(r) else r for r in rows]
    if max(abs(v) for r in rows for v in r) > FITS:
        return False
    shift = min(6, n + 2)
    return max(abs(pic.round2(v, shift)) for col in turned(rows) for v in through(col, kind & 1)) <= FITS >> shift


# ---------------------------------------------------------------- the known answers

class Draw:
    """the suite's generator"""

    def __init__(self, seed):
        self.x = seed

    def __call__(self, n):
        self.x ^= (self.x << 13) & MASK
        self.x ^= self.x >> 7
        self.x ^= (self.x << 17) & MASK
        return (self.x >> 20) % n


def fold(h, v):
    return ((h ^ (v & MASK)) * 0x100000001B3) & MASK


def block(draw, n, kind):
    """a block and its prediction: noise, near one another, flat, black and white against white and black, stripes and squares of these"""
    r = range(1 << n)
    if kind == 0:
        return [[draw(256) for _ in r] for _ in r], [[draw(256) for _ in r] for _ in r]
    if kind == 1:
        p = [[draw(256) for _ in r] for _ in r]
        return [[min(255, max(0, v + draw(17) - 8)) for v in q] for q in p], p
    if kind == 2:
        a, b = draw(256), draw(256)
        if draw(4) == 0:
            a, b = 255 * draw(2), 255 * draw(2)
        return [[a] * (1 << n) for _ in r], [[b] * (1 << n) for _ in r]
    if kind == 3:
        x = [[255 * draw(2) for _ in r] for _ in r]
    else:
        a, b, k, m = 1 + draw(1 << n), 1 + draw(1 << n), draw(1 << n), draw(1 << n)
        x = [[255 * ((i + k) // a + (j + m) // b & 1) for j in r] for i in r]
    return x, [[255 - v for v in q] for q in x]


def answers():
    tables = load('vp9_ref').Tables()
    dcs, acs = tables.dc_q[8], tables.ac_q[8]
    draw = Draw(88172645463325252)
    h, hd, fit, none, most = 0xCBF29CE484222325, 0xCBF29CE484222325, 0, 0, 0
    for i in range(1400):
        n, kind = TYPES[i % 14]
        a, b = block(draw, n, i // 14 % 5)
        q, rounding = 1 + draw(255), (0, 21, 43, 64)[draw(4)]
        w = transform([[u - v for u, v in zip(r, t)] for r, t in zip(a, b)], n, kind)
        for r in w:
            for v in r:
                h = fold(h, v)
                most = max(most, abs(v))
        scan = tables.scans[n - 2, ('default', 'row', 'col', 'default', 'default')[kind]]
        lev, c = quantized(w, n, kind, dcs[q], acs[q], rounding, scan)
        for v in lev:
            hd = fold(hd, v)
        for at in range(1 << 2 * n):
            hd = fold(hd, c.get(at, 0))
        places = 0
        for at in c:
            places |= at
        hd = fold(hd, len(lev) | places << 16 | sum(abs(v) for v in c.values()) << 32)
        ok = fits(c, n, kind)
        hd = fold(hd, ok)
        fit += not ok
        none += not lev
    return h, hd, none, fit, most


# ---------------------------------------------------------------- what src/vp9_ftx.cyr says

class Linear(pic.Line):
    """each value that a line keeps, as what it has of each number that goes in"""

    def __init__(self, n):
        self.T = [[float(i == j) for j in range(n)] for i in range(n)]
        self.S, self.kept = [None] * n, [list(v) for v in self.T]

    def mix(self, a, x, b, y):
        return [a * u + b * v for u, v in zip(x, y)]

    def put(self, i, v):
        self.T[i] = [-u for u in self.T[i]] if v is None else v
        self.kept.append(self.T[i])

    def turn(self, a, b, angle, flip):
        c, z, T = pic.cos64(angle) / 16384, pic.sin64(angle) / 16384, self.T
        x, y = self.mix(c, T[a], -z, T[b]), self.mix(z, T[a], c, T[b])
        return (y, x) if flip else (x, y)

    def B(self, a, b, angle, flip):
        if angle & 31 == 16:
            self.kept += [self.mix(1, self.T[a], 1, self.T[b]), self.mix(1, self.T[a], -1, self.T[b])]
        x, y = self.turn(a, b, angle, flip)
        self.put(a, x)
        self.put(b, y)

    def H(self, a, b, flip):
        if flip:
            a, b = b, a
        x, y = self.T[a], self.T[b]
        self.put(a, self.mix(1, x, 1, y))
        self.put(b, self.mix(1, x, -1, y))

    def SB(self, a, b, angle, flip):
        self.S[a], self.S[b] = self.turn(a, b, angle, flip)

    def SH(self, a, b):
        x, y = self.S[a], self.S[b]
        self.put(a, self.mix(1, x, 1, y))
        self.put(b, self.mix(1, x, -1, y))

    def adst4(self):
        s = [v / 16384 for v in pic.SINPI]
        self.kept.append([1.0, 0.0, -1.0, 1.0])
        for i, v in enumerate(([s[1], s[3], s[4], s[2]], [s[2], s[3], -s[1], -s[4]], [s[3], 0.0, -s[3], s[3]], [s[1] + s[2], -s[3], s[4] - s[1], s[2] - s[4]])):
            self.put(i, v)

    def adst8(self):
        self.signed(super().adst8, (1, 3, 5, 7), 3)

    def adst16(self):
        self.signed(super().adst16, (1, 3, 13, 15), 4)

    def signed(self, f, which, n):
        """the port's last lines change signs, of numbers: here of lists"""
        put, out = self.put, self.adst_out

        def then(m):
            out(m)
            self.put = lambda i, v: None
        self.adst_out = then
        T = self.T

        class List(list):
            def __neg__(self):
                return self
        self.T = [List(v) for v in T]
        self.mix = lambda a, x, b, y: List(a * u + b * v for u, v in zip(x, y))
        f()
        self.put = put
        self.kept = [list(v) for v in self.kept]
        self.T = [[-u for u in v] if i in which else list(v) for i, v in enumerate(self.T)]


def check():
    for n, sine in [(2, 0), (3, 0), (4, 0), (5, 0), (2, 1), (3, 1), (4, 1)]:
        n0 = 1 << n
        s = Linear(n0)
        if sine:
            s.adst(n)
        else:
            s.dct(n)
        m = s.T   # m[ i ][ k ]: how much the number k gives of the sample i
        for i in range(n0):
            for k in range(n0):
                if not sine:
                    e = math.cos(math.pi * (2 * i + 1) * k / (2 * n0)) * (math.sqrt(.5) if k == 0 else 1)
                elif n == 2:
                    e = math.sin(math.pi * (i + 1) * (2 * k + 1) / 9) * 2 * math.sqrt(2) / 3
                else:
                    e = math.sin(math.pi * (2 * i + 1) * (2 * k + 1) / (4 * n0))
                assert abs(m[i][k] - e) < 2e-4, (n, sine, i, k)
        big = 1 << 30
        for i in range(n0):   # the forward one is m turned over
            t = forward([big * (i == j) for j in range(n0)], n, sine)
            assert all(abs(t[k] / big - m[i][k]) < 1e-6 for k in range(n0))
        # the columns of m are at right angles and sqrt( n / 2 ) long: so its inverse is 2 / n of it turned over
        for k in range(n0):
            for j in range(n0):
                assert abs(sum(m[i][k] * m[i][j] for i in range(n0)) - n0 / 2 * (k == j)) < 2e-3
        out = max(sum(abs(sum(v[k] * m[i][k] for k in range(n0))) for i in range(n0)) * 2 / n0 for v in s.kept)
        into = max(abs(u) for v in s.kept for u in v)
        print('%s of %2d: a value within a line is at most %.4f times the most that comes out, %.4f times the sum of what goes in' % (
            ('cosines', 'sines')[sine], n0, out, into))
        assert out < math.sqrt(2) + 1e-3 and into < math.sqrt(2) + 1e-3
    assert FITS * (math.sqrt(2) + 1e-3) + 32 < 32768

    # two lanes: the most of either sign that can stand before a rounding, columns then rows, by what each number that goes in can be at most
    class Most:
        """a number as what it has of each that goes in"""
        def __init__(self, v):
            self.v = v

        def __add__(self, o):
            return Most([a + b for a, b in zip(self.v, o.v)]) if isinstance(o, Most) else self

        def __sub__(self, o):
            return Most([a - b for a, b in zip(self.v, o.v)])

        def __neg__(self):
            return Most([-a for a in self.v])

        def __mul__(self, k):
            return Most([k * a for a in self.v])
        __rmul__ = __mul__

        def __rshift__(self, k):
            return Most([a / (1 << k) for a in self.v])
    for n, kind in TYPES:
        if kind == WHT:
            continue
        n0 = 1 << n
        before = [0]

        def see(v):
            before[0] = max(before[0], sum(abs(a) * b for a, b in zip(v.v, bound)))
        unit = [Most([float(i == j) for j in range(n0)]) for i in range(n0)]
        bound = [255 << UP[n]] * n0
        t = forward(unit, n, kind & 1, see)
        bound = [max(sum(abs(a) * b for a, b in zip(v.v, bound)) for v in t) / (1 + (n == 5)) + 40] * n0
        t = forward(unit, n, kind >> 1, see)
        top = max(sum(abs(a) * b for a, b in zip(v.v, bound)) for v in t)
        print('%2d x %2d, type %d: %.3f of a lane before a rounding, coefficients up to %d' % (n0, n0, kind, (before[0] + 8192) / 2 ** 31, top))
        assert before[0] + 8192 + 40 * 16384 < 2 ** 31 and top < TOP

    # the division: | w | + r is below TOP + a step
    tables = load('vp9_ref').Tables()
    dcs, acs = tables.dc_q[8], tables.ac_q[8]
    for f in sorted(set(dcs + acs)):
        for n in range(2, 6):
            step = f << 5 - n
            m, high = (1 << 31) // step + 1, TOP + step
            assert high * step < 1 << 31   # (so it is exact: m * step - 2^31 is at most a step)
            for v in range(0, high, 499):
                assert v * m >> 31 == v // step
            for k in range(high // step):
                for v in (k * step + step - 1, k * step):
                    assert v * m >> 31 == v // step

    # there and back
    rnd, wide, no = random.Random(3), 0, 0
    for i in range(int(os.environ.get('BLOCKS', 1400))):
        n, kind = TYPES[i % 14]
        n0 = 1 << n
        a, b = block(rnd.randrange, n, rnd.randrange(5))
        x = [[u - v for u, v in zip(r, t)] for r, t in zip(a, b)]
        w = transform(x, n, kind)
        q = rnd.choice((1, 2, 40, 120, 200, 255))
        scan = tables.scans[n - 2, ('default', 'row', 'col', 'default', 'default')[kind]]
        lev, c = quantized(w, n, kind, dcs[q], acs[q], 64, scan)
        back, over = pic.inverse(n, c, kind & 3, kind == WHT, 8)
        ok = fits(c, n, kind)
        wide += over
        no += not ok
        assert not (ok and over), 'a block that fits has a value that is too wide'
        assert ok or n > 2
        assert max(map(abs, lev), default=0) < 1 << 14
        err = sum((u - v) ** 2 for r, t in zip(x, back) for u, v in zip(r, t))
        if kind == WHT:
            assert err == 0
        elif ok:   # half a step for each coefficient, an eighth of it in samples; and what is rounded, half a sample and some
            allowed = (math.sqrt((n0 * n0 - 1) * acs[q] ** 2 + dcs[q] ** 2) / 16 + n0 * .75) ** 2
            assert err <= allowed, (n, kind, q, err, allowed)
    print('of the blocks drawn %d do not fit, %d have a value that is too wide' % (no, wide))
    # 4x4 whatever the block and the step: what comes out of the rows and of the columns, and a whole step off in each coefficient
    for m in ([[math.cos(math.pi * (2 * i + 1) * k / 8) * (math.sqrt(.5) if k == 0 else 1) for k in range(4)] for i in range(4)],
              [[math.sin(math.pi * (i + 1) * (2 * k + 1) / 9) * 2 * math.sqrt(2) / 3 for k in range(4)] for i in range(4)]):
        up, across = max(sum(abs(m[i][k]) for i in range(4)) for k in range(4)), max(sum(abs(v) for v in r) for r in m)
        assert 8 * 255 * up + 1828 * across + 8 < FITS and 16 * 255 + 1828 * across ** 2 + 16 < FITS


if __name__ == '__main__':
    if sys.argv[1:] == ['--check']:
        check()
    elif sys.argv[1:] == ['--answers']:
        print('%#x %#x none %d do not fit %d most %d' % answers())
    else:
        sys.exit(__doc__)
