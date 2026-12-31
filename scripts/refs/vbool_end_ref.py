#!/usr/bin/env python3
"""vbool_end_ref.py — the VP8/VP9 boolean decoder's END OF BUFFER (0.8.12), spec-literal, for tests/vpx_bool.tcyr.

Transcribed from the TEXTS, never from drishti's Cyrius:

  RFC 6386 7.3 (the encoder that makes the streams), verbatim arithmetic:
      split = 1 + (((range - 1) * prob) >> 8)
      bool 1: bottom += split; range -= split      bool 0: range = split
      while (range < 128) { range <<= 1; if (bottom & (1 << 31)) add_one_to_output(...);
                            bottom <<= 1; if (!--bit_count) { *buffer++ = bottom >> 24; bottom &= 0xffffff;
                            bit_count = 8; } }
      flush_bool_encoder: carry if bottom & (1 << (32 - bit_count)); bottom <<= bit_count & 7;
                          c = bit_count >> 3; while (--c >= 0) bottom <<= 8; c = 4;
                          while (--c >= 0) { *buffer++ = bottom >> 24; bottom <<= 8; }

  VP9 Bitstream & Decoding Process Specification v0.6, 9.2:
      9.2.1 init_bool( sz ): "The variable BoolValue is read using the f(8) parsing process. The variable BoolRange
            is set to 255. The variable BoolMaxBits is set to 8 * sz - 8." (then a marker bool, which the generic
            coder does not read)
      9.2.2 read_bool( p ): split = 1 + (((BoolRange - 1) * p) >> 8); BoolValue < split -> 0, BoolRange = split;
            else 1, BoolRange -= split, BoolValue -= split. "While BoolRange is less than 128 ... If BoolMaxBits > 0,
            newBit is read using the f(1) parsing process; BoolMaxBits -= 1. Otherwise, newBit is set equal to 0.
            It is a requirement of bitstream conformance that this never happens."

  libvpx vpx_dsp/bitreader.h vpx_reader_has_error (and vp8/decoder/dboolhuff.h vp8dx_bool_error): an error once
  the decode has "tried to decode bits after the end of stream", i.e. once the total renormalisation shift count S
  exceeds 8 * sz - 8 (sz == 0: at once).

Every known answer tests/vpx_bool.tcyr pins is ASSERTED here; 2000 random flushed streams are asserted to decode clean
with at least one bit of BoolMaxBits to spare (the module header's 8 * len - 8 >= S + 1).

The DRAWN streams (0.11.4) are the encoder's bytes, and where the decoder stands in them, for a series of bools that
this file and the suite draw alike from one generator. The encoder is judged twice: against the RFC's, above, and
against what an arithmetic coder is, one exact number (exact(), below), which has no carry to forget.
"""
import random
import re
import sys


CARRIES = []     # of every carry, the bytes of 255 that it went over


def encode(syms):
    """RFC 6386 7.3: (prob, bit) pairs -> flushed bytes."""
    out = bytearray()
    rng, bottom, bit_count = 255, 0, 24

    def add_one():
        i = len(out) - 1
        while out[i] == 255:
            out[i] = 0
            i -= 1
        out[i] += 1
        CARRIES.append(len(out) - 1 - i)

    for prob, b in syms:
        split = 1 + (((rng - 1) * prob) >> 8)
        if b:
            bottom += split
            rng -= split
        else:
            rng = split
        while rng < 128:
            rng <<= 1
            if bottom & (1 << 31):
                add_one()
            bottom = (bottom << 1) & 0xFFFFFFFF
            bit_count -= 1
            if bit_count == 0:
                out.append((bottom >> 24) & 0xFF)
                bottom &= 0xFFFFFF
                bit_count = 8
    c = bit_count
    v = bottom
    if v & (1 << (32 - c)):
        add_one()
    v = (v << (c & 7)) & 0xFFFFFFFF
    c >>= 3
    while c > 0:
        c -= 1
        v = (v << 8) & 0xFFFFFFFF
    for _ in range(4):
        out.append((v >> 24) & 0xFF)
        v = (v << 8) & 0xFFFFFFFF
    return bytes(out)


class Vp9Bool:
    """VP9 9.2, one bit at a time; shifts counts S for libvpx's has_error point."""

    def __init__(self, data):
        self.data, self.pos = data, 0
        self.value = self.f(8) if len(data) >= 1 else 0
        self.rng = 255
        self.max_bits = 8 * len(data) - 8
        self.shifts = 0

    def f(self, n):
        v = 0
        for _ in range(n):
            byte = self.data[self.pos >> 3]
            v = (v << 1) | ((byte >> (7 - (self.pos & 7))) & 1)
            self.pos += 1
        return v

    def read_bool(self, p):
        split = 1 + (((self.rng - 1) * p) >> 8)
        if self.value < split:
            self.rng = split
            b = 0
        else:
            self.rng -= split
            self.value -= split
            b = 1
        while self.rng < 128:
            if self.max_bits > 0:
                nb = self.f(1)
                self.max_bits -= 1
            else:
                nb = 0
            self.rng *= 2
            self.value = (self.value << 1) + nb
            self.shifts += 1
        return b

    def has_error(self):
        return len(self.data) == 0 or self.shifts > 8 * len(self.data) - 8


SYMS = [(60, 1), (10, 1), (200, 0), (10, 0), (10, 1), (250, 1), (10, 0), (250, 1), (128, 0), (10, 1), (60, 0),
        (128, 1)]


def run(data, probs):
    d = Vp9Bool(data)
    bits = [d.read_bool(p) for p in probs]
    return d, bits


def exact(syms):
    """The same bytes with no carry anywhere: the bottom of the interval as one whole number, a bit longer with every
    shift, whose first bit is the first byte's top one; cut to the bytes that the RFC's flush leaves."""
    low, rng, shifts = 0, 255, 0
    for prob, b in syms:
        split = 1 + (((rng - 1) * prob) >> 8)
        if b:
            low += split
            rng -= split
        else:
            rng = split
        while rng < 128:
            rng <<= 1
            low <<= 1
            shifts += 1
    n = (shifts // 8 - 2 if shifts >= 24 else 0) + 4      # a byte for the 24th shift and every eighth from there on, and 4
    return (low << (8 * n - 8 - shifts)).to_bytes(n, 'big')


M64 = (1 << 64) - 1


class Draw:
    """The generator that the suite draws with, too."""

    def __init__(self):
        self.x = 88172645463325252

    def __call__(self, n):
        x = self.x
        x ^= (x << 13) & M64
        x ^= x >> 7
        x ^= (x << 17) & M64
        self.x = x
        return (x >> 20) % n


def drawn():
    """What tests/vpx_bool.tcyr's test_vbool_drawn has: a sum over 800 streams' bytes, and one over what the decoder
    says at every bool of them cut short or not: the bool, its place, and whether only zeros are left.

    A carry needs 16 ones in a row below the last byte, which bools at random come to once in some 100,000 bytes. So
    the bools of every fourth stream are read out of bytes with runs of zeros in them: the interval lies about such a
    number, from ..FF FF FF to ..00 00 00, until a bool or the flush takes it over."""
    draw = Draw()
    enc = dec = 0xCBF29CE484222325
    zeros = faults = total = 0

    def add(h, v):
        return ((h ^ (v & M64)) * 0x100000001B3) & M64

    CARRIES.clear()
    for i in range(800):
        syms = []
        target = None
        if i % 4 == 3:
            target = bytearray(40)
            run = 0
            for k in range(40):
                v = draw(256)
                if run > 0:
                    run -= 1
                    v = 0
                elif draw(4) == 0:
                    run = 2 + draw(5)
                target[k] = v
            target[0] &= 127                              # (255 would be above every range)
            target = Vp9Bool(bytes(target))
        for _ in range(draw(300)):
            p = draw(256)
            if i % 4 == 1:
                p = (0, 1, 254, 255)[p & 3]               # few shifts, or many at once
            b = draw(2)
            if i % 4 == 2:
                b = 1 if draw(256) >= p else 0            # as likely as it says it is
            if target:
                b = 0 if target.has_error() else target.read_bool(p)
            syms.append((p, b))
        out = encode(syms)
        assert out == exact(syms), i
        total += len(out)
        for v in out:
            enc = add(enc, v)
        enc = add(enc, len(out))
        data = out + bytes(draw(20)) if draw(2) else out[:draw(len(out) + 1)]
        if draw(4) == 0 and len(data):                    # one more bit somewhere, often in what is only padding
            k = draw(8 * len(data))
            data = bytearray(data)
            data[k >> 3] |= 128 >> (k & 7)
            data = bytes(data)
        d = Vp9Bool(data)
        whole = int.from_bytes(data, 'big')
        for p, _ in syms:
            if d.has_error():
                break
            b = d.read_bool(p)
            pos, rest = len(data), 0
            if not d.has_error():
                pos = min(len(data), 2 + (d.shifts >> 3))
                rest = 1 if whole & ((1 << (8 * len(data) - 8 - d.shifts)) - 1) == 0 else 0
            zeros += rest
            dec = add(dec, b | (rest << 1) | (pos << 2))
        faults += d.has_error()
    runs = [CARRIES.count(k) for k in range(max(CARRIES) + 1)]
    print('carries in them over 0, 1, 2 ... bytes of 255:', runs)
    assert len(runs) >= 3 and min(runs[:3]) > 0
    print('800 drawn streams: %d bytes, sum %#x; the decoder in them %#x; only zeros left %d times, past the end %d'
          % (total, enc, dec, zeros, faults))
    return total, enc, dec, zeros, faults


def main():
    probs = [p for p, _ in SYMS]
    want = [b for _, b in SYMS]
    full = encode(SYMS)
    print('flushed', full.hex())
    assert full.hex() == '49d9b4ec00'
    tight = full[:4]
    d, bits = run(tight, probs)
    print('tight 4 bytes: bits', bits, 'S', d.shifts, 'BoolMaxBits left', d.max_bits, 'has_error', d.has_error())
    assert bits == want and d.shifts == 24 and d.max_bits == 0 and not d.has_error()   # LAST VALID: S = 8*4 - 8
    b13 = d.read_bool(191)
    print('13th @191:', b13, 'S', d.shifts, 'has_error', d.has_error())
    assert b13 == 0 and d.shifts == 24 and not d.has_error()                            # no shift, still clean
    d, bits = run(tight, probs)
    b13 = d.read_bool(95)
    print('13th @95:', b13, 'S', d.shifts, 'has_error', d.has_error())
    assert b13 == 0 and d.shifts == 25 and d.has_error()                                # FIRST INVALID: 8*4 - 7
    d, bits = run(full[:3], probs)
    print('cut to 3 bytes: S', d.shifts, 'has_error', d.has_error())
    assert d.has_error()
    d, bits = run(bytes([0xFF]), [1, 1])
    assert bits == [1, 1] and d.shifts == 0 and not d.has_error()                      # 1 byte: BoolMaxBits = 0
    b3 = d.read_bool(255)
    print('1-byte ff: 1, 1, then @255 ->', b3, 'S', d.shifts, 'has_error', d.has_error())
    assert b3 == 1 and d.shifts == 7 and d.has_error()                                 # resolved, then latches
    assert Vp9Bool(b'').has_error()                                                    # 0 bytes: at once
    random.seed(1)
    spare = 99
    for _ in range(2000):
        sy = [(random.randint(0, 255), random.randint(0, 1)) for _ in range(random.randint(1, 60))]
        st = encode(sy)
        d, bits = run(st, [p for p, _ in sy])
        assert bits == [b for _, b in sy] and not d.has_error()
        spare = min(spare, 8 * len(st) - 8 - d.shifts)
    assert spare >= 1
    print('2000 random flushed streams decode clean; fewest spare bits', spare)
    want = drawn()
    suite = open(sys.path[0] + '/../../tests/vpx_bool.tcyr').read()
    pinned = [int(v, 0) for v in re.findall(r'assert_eq\(\w+, (\w+), "drawn: ', suite)]
    assert pinned == list(want), ('the suite has', pinned)


if __name__ == '__main__':
    main()
