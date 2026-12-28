#!/usr/bin/env python3
"""scripts/refs/h265_ps_ref.py: known answers for src/h265_ps.cyr (0.10.0), from the standard's text and equations.

  h265_ps_ref.py tables     Table 7-6, read from build/h265-spec/h265-202601.txt (scripts/refs/h265_hm.py says how that
                            is made), as the little-endian words h265_sl_default_8x8 stores
  h265_ps_ref.py rps        random chains of short-term reference picture sets: each coded as st_ref_pic_set( ) (7.3.7),
                            its derivation by (7-59) to (7-70) written out as they stand, and a sum over all of them,
                            for tests/h265_ps.tcyr. The bits are written here, so the parser reads what drishti did not
                            write.
  h265_ps_ref.py sets       parameter sets out of the conformance streams, as few as hold every syntax element that any
                            of the 147 streams' sets hold: each one's bytes, a sum over ffmpeg's reading of it (every
                            element's position, name and value, as src/trace.cyr writes them), and, where it has scaling
                            lists, a sum over ScalingList and the DCs by 7.3.4 and (7-42), (7-43) from those elements

The equations, 7.4.8:
  (7-59) RefRpsIdx = stRpsIdx - ( delta_idx_minus1 + 1 )
  (7-60) deltaRps = ( 1 - 2 * delta_rps_sign ) * ( abs_delta_rps_minus1 + 1 )
  (7-61) i = 0
         for( j = NumPositivePics[ RefRpsIdx ] - 1; j >= 0; j-- ) {
           dPoc = DeltaPocS1[ RefRpsIdx ][ j ] + deltaRps
           if( dPoc < 0 && use_delta_flag[ NumNegativePics[ RefRpsIdx ] + j ] ) {
             DeltaPocS0[ stRpsIdx ][ i ] = dPoc
             UsedByCurrPicS0[ stRpsIdx ][ i++ ] = used_by_curr_pic_flag[ NumNegativePics[ RefRpsIdx ] + j ] } }
         if( deltaRps < 0 && use_delta_flag[ NumDeltaPocs[ RefRpsIdx ] ] ) {
           DeltaPocS0[ stRpsIdx ][ i ] = deltaRps
           UsedByCurrPicS0[ stRpsIdx ][ i++ ] = used_by_curr_pic_flag[ NumDeltaPocs[ RefRpsIdx ] ] }
         for( j = 0; j < NumNegativePics[ RefRpsIdx ]; j++ ) {
           dPoc = DeltaPocS0[ RefRpsIdx ][ j ] + deltaRps
           if( dPoc < 0 && use_delta_flag[ j ] ) {
             DeltaPocS0[ stRpsIdx ][ i ] = dPoc
             UsedByCurrPicS0[ stRpsIdx ][ i++ ] = used_by_curr_pic_flag[ j ] } }
         NumNegativePics[ stRpsIdx ] = i
  (7-62) the same for S1 with S0 and S1 changed over, dPoc > 0 and deltaRps > 0
  (7-65) to (7-70) DeltaPocS0[ stRpsIdx ][ i ] = -( delta_poc_s0_minus1[ i ] + 1 ), or less than the entry before by
         that; DeltaPocS1 likewise above 0"""
import importlib.util
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPEC = os.path.join(ROOT, 'build', 'h265-spec', 'h265-202601.txt')


def table_7_6():
    lines = [x.strip() for x in open(SPEC, encoding='utf-8')]
    at = [i for i, x in enumerate(lines) if x.startswith('Table 7-6 ') and '....' not in x][-1]
    rows, row = {'0..2': [], '3..5': []}, None
    for x in lines[at + 1:]:
        if x.startswith('The four-dimensional array ScalingFactor'):
            break
        m = re.search(r'\[ 1\.\.3 \]\[ (0\.\.2|3\.\.5) \]\[ i \]', x)
        if m:
            row = rows[m.group(1)]
        elif re.fullmatch(r'i( . \d+)?', x):
            row = None   # a line of indices follows
        elif row is not None and re.fullmatch(r'\d+( \d+)*', x):   # (the text has some cells joined to one line)
            row.extend(int(c) for c in x.split())
    for k, v in rows.items():
        if len(v) != 64:
            raise SystemExit('Table 7-6: %d values for matrixId %s' % (len(v), k))
    return rows['0..2'], rows['3..5']


def tables():
    for name, v in zip(('intra', 'inter'), table_7_6()):
        for i in range(0, 64, 8):
            print('%s i = %2d..%2d  %d' % (name, i, i + 7, int.from_bytes(bytes(v[i:i + 8]), 'little')))


class Bits:
    def __init__(self):
        self.s = ''

    def u(self, n, v):
        self.s += format(v, '0%db' % n) if n else ''

    def ue(self, v):
        b = format(v + 1, 'b')
        self.s += '0' * (len(b) - 1) + b

    def bytes(self):
        s = self.s + '1'
        s += '0' * (-len(s) % 8)
        return bytes(int(s[i:i + 8], 2) for i in range(0, len(s), 8))


def derive_predicted(ref, delta_rps, used, use):
    """(7-61) and (7-62), as they stand: ref and the result are ( DeltaPocS0, UsedS0, DeltaPocS1, UsedS1 )"""
    s0, u0, s1, u1 = ref
    neg, pos = len(s0), len(s1)
    num = neg + pos
    a, b, c, d = [], [], [], []
    for j in range(pos - 1, -1, -1):
        dpoc = s1[j] + delta_rps
        if dpoc < 0 and use[neg + j]:
            a.append(dpoc)
            b.append(used[neg + j])
    if delta_rps < 0 and use[num]:
        a.append(delta_rps)
        b.append(used[num])
    for j in range(neg):
        dpoc = s0[j] + delta_rps
        if dpoc < 0 and use[j]:
            a.append(dpoc)
            b.append(used[j])
    for j in range(neg - 1, -1, -1):
        dpoc = s0[j] + delta_rps
        if dpoc > 0 and use[j]:
            c.append(dpoc)
            d.append(used[j])
    if delta_rps > 0 and use[num]:
        c.append(delta_rps)
        d.append(used[num])
    for j in range(pos):
        dpoc = s1[j] + delta_rps
        if dpoc > 0 and use[neg + j]:
            c.append(dpoc)
            d.append(used[neg + j])
    return a, b, c, d


def one_set(r, w, idx, num, sets, most):
    """a random set coded into w, and what it is; None when the draw is not allowed"""
    pred = idx > 0 and r.random() < 0.7
    if idx:
        w.u(1, int(pred))
    if pred:
        back = 1
        if idx == num:
            back = r.randint(1, idx)
            w.ue(back - 1)
        delta = r.choice([-1, 1]) * r.choice([1, 1, 2, 3, 4, 8, r.randint(1, 40), 32768])
        ref = sets[idx - back]
        w.u(1, int(delta < 0))
        w.ue(abs(delta) - 1)
        used, use = [], []
        for _ in range(len(ref[0]) + len(ref[2]) + 1):
            f = int(r.random() < 0.6)
            k = 1 if f else int(r.random() < 0.5)
            w.u(1, f)
            if not f:
                w.u(1, k)
            used.append(f)
            use.append(k)
        out = derive_predicted(ref, delta, used, use)
        return out if len(out[0]) + len(out[2]) <= most else None
    neg = r.randint(0, most)
    pos = r.randint(0, most - neg)
    w.ue(neg)
    w.ue(pos)
    out = ([], [], [], [])
    for n, side, sign in ((neg, 0, -1), (pos, 2, 1)):
        d = 0
        for _ in range(n):
            step = r.choice([1, 1, 2, r.randint(1, 30), 32768 if r.random() < 0.02 else 5])
            d += sign * step
            f = r.getrandbits(1)
            w.ue(step - 1)
            w.u(1, f)
            out[side].append(d)
            out[side + 1].append(f)
    return out


def chain(seed):
    """(most, num, coded bytes, the sets): num sets of an SPS, then one of a slice header (stRpsIdx = num)"""
    r = random.Random(seed)
    most = r.randint(1, 15)
    num = r.choice([1, 2, 3, 5, 8, 13, 64])
    w, sets = Bits(), []
    for idx in range(num + 1):
        while True:
            keep = w.s
            s = one_set(r, w, idx, num, sets, most)
            if s is not None:
                break
            w.s = keep
        sets.append(s)
    return most, num, w.bytes(), sets


def mix(x, v):
    return ((x * 1000003) ^ (v & 0xFFFFFFFFFFFFFFFF)) & 0xFFFFFFFFFFFFFFFF


def digest(sets):
    x = 7
    for s0, u0, s1, u1 in sets:
        x = mix(mix(x, len(s0)), len(s1))
        for d, u in list(zip(s0, u0)) + list(zip(s1, u1)):
            x = mix(mix(x, d), u)
    return x


def rps():
    for seed in range(1, 13):
        most, num, b, sets = chain(seed)
        h = b.hex()
        print('    rps_begin(%d, %d);' % (most, num))
        for i in range(0, len(h), 96):
            print('    rps_hex("%s");' % h[i:i + 96])
        x = digest(sets)
        print('    rps_kat(%d);' % (x - (1 << 64) if x >> 63 else x))


def gate():
    sp = importlib.util.spec_from_file_location('gate265', os.path.join(ROOT, 'scripts', 'conformance-h265.py'))
    m = importlib.util.module_from_spec(sp)
    sys.modules['gate265'] = m
    sp.loader.exec_module(m)
    return m


def units_of(args):
    """[(type, the unit's RBSP behind its header, ffmpeg's elements)] of one stream"""
    g, v = GATE, args
    stream, why = v.stream()
    if stream is None:
        raise SystemExit(why)
    if v.name in g.FF_SORTED:
        stream = g.sets_first(stream)
    path = os.path.join(g.WORK, 'sets-' + v.name)
    with open(path, 'wb') as f:
        f.write(stream)
    theirs = [(t, g.positioned(u)) for t, u in g.ff_units(path)]
    os.remove(path)
    raw = [u.rstrip(b'\0') for u in stream.split(b'\0\0\1')[1:]]
    raw = [((u[0] >> 1) & 63, u[2:]) for u in raw if (u[0] >> 1) & 63 in (32, 33, 34)]
    raw = raw[:len(theirs)]
    assert [t for t, _ in raw] == [t for t, _ in theirs]
    return [(t, re.sub(b'\0\0\3', b'\0\0', b), e) for (t, b), (_, e) in zip(raw, theirs)]


def scaling_lists(elements):
    """(ScalingList[ sizeId ][ matrixId ][ 0..63 ], the DCs) out of scaling_list_data( )'s elements in order"""
    it = iter([(n, v) for _, n, v in elements if n.startswith('scaling_list_') and n != 'scaling_list_enabled_flag'])
    intra, inter = table_7_6()

    def default(size, matrix):
        return [16] * 64 if size == 0 else (intra if matrix < 3 else inter)[:]

    lists = [[default(s, m) for m in range(6)] for s in range(4)]
    dc = [[16] * 6, [16] * 6]
    for size in range(4):
        for matrix in range(0, 6, 3 if size == 3 else 1):
            name, mode = next(it)
            assert name == 'scaling_list_pred_mode_flag'
            if not mode:
                delta = next(it)[1]
                if delta == 0:
                    lists[size][matrix] = default(size, matrix)
                    if size > 1:
                        dc[size - 2][matrix] = 16
                else:   # (7-42), (7-43)
                    ref = matrix - delta * (3 if size == 3 else 1)
                    lists[size][matrix] = lists[size][ref][:]
                    if size > 1:
                        dc[size - 2][matrix] = dc[size - 2][ref]
            else:
                nxt = 8
                if size > 1:
                    nxt = next(it)[1] + 8
                    dc[size - 2][matrix] = nxt
                for i in range(min(64, 1 << (4 + (size << 1)))):
                    nxt = (nxt + next(it)[1] + 256) % 256
                    lists[size][matrix][i] = nxt
    return lists, dc


def signed(x):
    return x - (1 << 64) if x >> 63 else x


def text_sum(elements):
    x = 7
    for b in ''.join('%d %s %d\n' % e for e in elements).encode():
        x = mix(x, b)
    return signed(x)


def sets():
    global GATE
    GATE = gate()
    os.makedirs(GATE.WORK, exist_ok=True)
    every = {}
    for v in GATE.manifest():
        for t, b, e in units_of(v):
            every.setdefault(b, (t, e, v.name))
    # an element's name, and for the flags that open a part, both values of it, are what a set may add
    feats = {b: {(t, n) for _, n, _ in e} | {(t, n, x) for _, n, x in e if n.endswith('_flag')} for b, (t, e, _) in every.items()}
    want = set().union(*feats.values())
    out = []
    while want:
        b = max(sorted(feats), key=lambda k: (len(feats[k] & want), -len(k)))
        want -= feats[b]
        out.append(b)
    for b in sorted(out, key=lambda k: (every[k][0], len(k))):
        t, e, name = every[b]
        print('    # %s' % name)
        h = b.hex()
        print('    ps_begin();')
        for i in range(0, len(h), 100):
            print('    ps_hex("%s");' % h[i:i + 100])
        x = 0
        if any(n == 'scaling_list_pred_mode_flag' for _, n, _ in e):
            lists, dc = scaling_lists(e)
            x = 7
            for c in [c for s in lists for m in s for c in m] + dc[0] + dc[1]:
                x = mix(x, c)
        print('    ps_kat(%d, %d, %d);' % (t, text_sum(e), signed(x)))


if __name__ == '__main__':
    if sys.argv[1:] == ['tables']:
        tables()
    elif sys.argv[1:] == ['rps']:
        rps()
    elif sys.argv[1:] == ['sets']:
        sets()
    else:
        raise SystemExit(__doc__)
