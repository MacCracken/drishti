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
"""
import random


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


if __name__ == '__main__':
    main()
