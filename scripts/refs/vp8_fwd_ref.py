#!/usr/bin/env -S python3 -I
"""scripts/refs/vp8_fwd_ref.py: VP8's forward transforms and quantizer (0.11.5), the known answers of tests/vp8_ftx.tcyr.

RFC 6386 defines the decoder's half (14.1, 14.3): what is here is derived from it, not read in it, and not from src/vp8_ftx.cyr.

  the inverse transform   x = ( T W T^t + 4 ) >> 3 but for its roundings, T's columns ( 1 1 1 1 ), ( c s -s -c ), ( 1 -1 -1 1 ), ( s -c c -s ),
                          c = sqrt( 2 ) cos( pi / 8 ) = 1 + 20091 / 65536, s = sqrt( 2 ) sin( pi / 8 ) = 35468 / 65536
  of Y2                   D = ( A Y A + 3 ) >> 3, A = ( 1 1 1 1 ), ( 1 1 -1 -1 ), ( 1 -1 -1 1 ), ( 1 -1 1 -1 )

  --check    T^t T = 4 I and A A = 4 I, so that W = T^t x T / 2 and Y = A D A / 2 give x and D back; how far the transform in whole numbers
             is from that; that the quantizer's product and shift is the division, for every w and every factor there is; and that x comes back
             through the RFC's inverse, by the port (vp8_pic_ref.py), within what the step allows
  --answers  the known answers: sums over drawn blocks, by quantizer and rounding
"""
import importlib.util
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
C, S = math.sqrt(2) * math.cos(math.pi / 8), math.sqrt(2) * math.sin(math.pi / 8)
T = [[1, C, 1, S], [1, S, -1, -C], [1, -S, -1, C], [1, -C, 1, -S]]
A = [[1, 1, 1, 1], [1, 1, -1, -1], [1, -1, -1, 1], [1, -1, 1, -1]]


def turned(m):
    return [list(r) for r in zip(*m)]


def mul(a, b):
    return [[sum(x * y for x, y in zip(r, c)) for c in zip(*b)] for r in a]


def way(v, up):
    """four numbers through T^t, four times as large where up is 1; the products in 1/16384, rounded to the nearest (half up)"""
    a, b, c, d = v[0] + v[3], v[1] + v[2], v[1] - v[2], v[0] - v[3]
    sh = 12 if up else 14
    k = 4 if up else 1
    return [k * (a + b), (21407 * d + 8867 * c + (1 << (sh - 1))) >> sh, k * (a - b), (8867 * d - 21407 * c + (1 << (sh - 1))) >> sh]


def forward(x):
    """8 W of the 4x4 differences x, columns first"""
    first = turned([way(col, 1) for col in turned(x)])
    return [way(row, 0) for row in first]


def level(w, factor, per, rounding):
    step = factor * per
    a = (abs(w) + ((step * rounding) >> 7)) // step
    return -a if w < 0 else a


class Draw:
    """the suite's generator"""
    def __init__(self, seed):
        self.x = seed

    def __call__(self, n):
        m = (1 << 64) - 1
        self.x ^= (self.x << 13) & m
        self.x ^= self.x >> 7
        self.x ^= (self.x << 17) & m
        return (self.x >> 20) % n


def fold(h, v):
    return ((h ^ (v & ((1 << 64) - 1))) * 0x100000001B3) & ((1 << 64) - 1)


ORDER = [0, 1, 4, 8, 5, 2, 3, 6, 9, 12, 13, 10, 7, 11, 14, 15]   # RFC 6386 13: zigzag, the coefficient of each place
PLACE = [ORDER.index(i) for i in range(16)]
FACTORS = [(4, 4), (4, 5), (20, 22), (58, 79), (157, 284), (8, 8), (314, 440), (132, 284)]


def block(draw, kind):
    """a source block and its prediction: noise, near one another, flat, or as far apart as they can be"""
    if kind == 0:
        return [[draw(256) for _ in range(4)] for _ in range(4)], [[draw(256) for _ in range(4)] for _ in range(4)]
    if kind == 1:
        p = [[draw(256) for _ in range(4)] for _ in range(4)]
        return [[min(255, max(0, v + draw(17) - 8)) for v in r] for r in p], p
    if kind == 2:
        a, b = draw(256), draw(256)
        if draw(8) == 0:
            a, b = 255 * draw(2), 255 * draw(2)
        return [[a] * 4 for _ in range(4)], [[b] * 4 for _ in range(4)]
    x = [[255 * draw(2) for _ in range(4)] for _ in range(4)]
    return x, [[255 - v for v in r] for r in x]


def answers():
    draw, h, hd, many, zeros = Draw(88172645463325252), 0xCBF29CE484222325, 0xCBF29CE484222325, 0, 0
    top = 0
    for i in range(4000):
        a, b = block(draw, i & 3)
        w = forward([[p - q for p, q in zip(r, t)] for r, t in zip(a, b)])
        for r in w:
            for v in r:
                h = fold(h, v)
                top = max(top, abs(v))
        dc, ac = FACTORS[draw(8)]
        rounding = (0, 21, 43, 64)[draw(4)]
        first = draw(2)
        lev = [[level(v, dc if (y, x) == (0, 0) else ac, 8, rounding) for x, v in enumerate(r)] for y, r in enumerate(w)]
        if first:
            lev[0][0] = 0
        behind = any(v for y, r in enumerate(lev) for x, v in enumerate(r) if (y, x) != (0, 0))
        some = behind or lev[0][0] != 0
        for y, r in enumerate(lev):
            for x, v in enumerate(r):
                hd = fold(hd, v)
                hd = fold(hd, v * (ac if (y, x) != (0, 0) else dc))
        hd = fold(hd, sum(1 << PLACE[4 * y + x] for y, r in enumerate(lev) for x, v in enumerate(r) if v))
        many += behind
        zeros += not some
    hy, most = 0xCBF29CE484222325, 0
    for i in range(2000):
        edge = 16320 >> (4 * (i % 3))
        d = [[draw(2 * edge + 1) - edge if i & 1 else edge * (2 * draw(2) - 1) for _ in range(4)] for _ in range(4)]
        if i % 50 == 0:
            d = [[edge] * 4 for _ in range(4)]
        y = mul(mul(A, d), A)
        dc, ac = FACTORS[5 + draw(2)]
        rounding = (0, 21, 43, 64)[draw(4)]
        some = 0
        for v, r in enumerate(y):
            for u, z in enumerate(r):
                n = level(z, ac if u or v else dc, 16, rounding)
                most = max(most, abs(n))
                hy = fold(fold(hy, z), n)
                some |= (n != 0) << PLACE[4 * v + u]
        hy = fold(hy, some)
    return h, hd, hy, many, zeros, top, most


def check():
    for m, name in ((mul(turned(T), T), 'T^t T'), (mul(A, A), 'A A')):
        assert all(abs(v - 4 * (i == j)) < 1e-12 for i, r in enumerate(m) for j, v in enumerate(r)), name
    assert round(C * 16384) == 21407 and round(S * 16384) == 8867
    rnd, worst = random.Random(1), 0
    for k in range(20000):
        x = [[rnd.choice((-255, 255)) if k & 1 else rnd.randint(-255, 255) for _ in range(4)] for _ in range(4)]
        exact = mul(mul(turned(T), x), T)
        worst = max(worst, max(abs(4 * e - v) for r, t in zip(exact, forward(x)) for e, v in zip(r, t)))
    print('8 W in whole numbers is within %.2f of the exact one' % worst)
    assert worst < 2.5
    # the division: | w | + r is below 2^15 for 8 W, 2^18 + 2^12 for 16 Y; exact where n * step < 2^31
    for factor in sorted({q for pair in FACTORS for q in pair} | set(range(4, 441))):
        for per, high in ((8, 1 << 15), (16, 16 * 16320 + 16 * 440)):
            step = factor * per
            if per == 8 and factor > 284:
                continue
            m = (1 << 31) // step + 1
            assert high * step < 1 << 31
            for n in list(range(0, high, 997)) + [k * step + e for k in range(high // step) for e in (-1, 0)]:
                assert n < 0 or (n * m) >> 31 == n // step
    # and back through the RFC's inverse
    sp = importlib.util.spec_from_file_location('vp8_ref', os.path.join(HERE, 'vp8_ref.py'))
    ref = importlib.util.module_from_spec(sp)
    sys.modules['vp8_ref'] = ref
    sp.loader.exec_module(ref)
    for dc, ac in FACTORS:
        if ac > 284:
            continue
        worst = 0
        for k in range(3000):
            x = [[rnd.choice((-255, 255)) if k & 1 else rnd.randint(-255, 255) for _ in range(4)] for _ in range(4)]
            c = [level(w, ac if i else dc, 8, 64) * (ac if i else dc) for i, w in enumerate(sum(forward(x), []))]
            worst = max(worst, sum((a - b) ** 2 for a, b in zip(ref.idct(c), sum(x, []))) / 16)
        print('factors %d and %d: a block comes back with a mean squared error of %.1f at most, %.1f the most that half a step each can be' % (
            dc, ac, worst, (dc * dc + 15 * ac * ac) / 256))
        assert worst <= (dc * dc + 15 * ac * ac) / 256 + 1 + ac / 8
    worst = 0
    for k in range(3000):
        d = [[rnd.randint(-2040, 2040) for _ in range(4)] for _ in range(4)]
        y = [level(w, 8, 16, 64) * 8 for w in sum(mul(mul(A, [[8 * v for v in r] for r in d]), A), [])]
        worst = max(worst, max(abs(a - b) for a, b in zip(ref.walsh(y), sum(d, []))))
    print('Y2 by a factor of 8: a first coefficient comes back within %d; 9 is the most there can be' % worst)
    assert worst <= 9


if __name__ == '__main__':
    if sys.argv[1:] == ['--check']:
        check()
    elif sys.argv[1:] == ['--answers']:
        print('%#x %#x %#x behind %d none %d top %d y2 %d' % answers())
    else:
        sys.exit(__doc__)
