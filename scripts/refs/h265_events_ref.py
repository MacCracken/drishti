#!/usr/bin/env -S python3 -P
"""What an H.265 decoder gives, says and leaves behind where a decode begins, is joined, loses something, gets another SPS or
another choice of the sub-layers (0.10.7): the table of docs/api.md, "Where a stream does not come whole", as rows for
tests/h265_events.tcyr. The streams are written here from the standard's text (ITU-T H.265 (V11) (01/2026), 7.3 and 9.3): pictures
of one CTU of 16x16, an I slice's of one flat block, a P slice's skipped. What a row expects is said by hand, by 8.1.3, 8.3.1, 8.3.2 and
C.5.2.2 and where they have no word (a stream that breaks 7.4.2.4.2, a join, a loss) by the table's own rules; HM is asked for the
rows whose stream is whole.

  h265_events_ref.py suite    tests/h265/events.cyr
  h265_events_ref.py hm       the rows HM can judge: its pictures are the row's

THE STREAM: pictures named 0..18 in output order. 0 4 2 1 3: an IDR picture and four behind it (0 to 4 in order). Then X, picture 8, which is an
IDR picture (kind i), a CRA picture whose leading pictures are RASL (c) or RADL (d), or a trailing picture (t), with 6 5 7 behind it, shown
before it; 12 10 9 11 13, trailing. Then picture 17, a CRA picture, with RASL pictures 15 14 16, and 18. 1, 3, 5, 7, 9, 11, 14, 16 are of
sub-layer 1, and no picture refers to them. In decoding order the pictures have the places 0..18.
A second stream of the kind c has the places 20..38 and the names 20..38 (a join).

A ROW: a kind; what is done, in words: s<n> the parameter sets, the SPS as variation n has it; v<n> its VPS and SPS alone and q<n> its PPS;
y<n> none of them, but the pictures behind it are coded under them; <a>-<b> or <a> the pictures at these places of the stream of the kind, and
x<a>-<b> the same, an IDR or CRA picture's no_output_of_prior_pics_flag 1; k<a> the same of one trailing picture, a bit of whose
nal_unit_type is turned: a RASL picture; e an end of sequence unit;
f a flush, r a reset, u a resume; h<n> the highest sub-layer; o a sequence of 4:4:4, of names 40 and 41; then the names of the pictures that come
out; and what is said, in order: a push's error (once), a flush's code that is not its error's, the flush at the end last.
"""
import importlib.util
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def load(name, *path):
    if name in sys.modules:
        return sys.modules[name]
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = importlib.util.module_from_spec(sp)
    sys.modules[name] = m
    sp.loader.exec_module(m)
    return m


data = load('h265_data_ref', 'scripts', 'refs', 'h265_data_ref.py')
TRAIL_N, TRAIL_R, RADL_N, RADL_R, RASL_N, RASL_R = 0, 1, 6, 7, 8, 9
IDR, CRA = 19, 21
VPS, SPS, PPS, EOS = 32, 33, 34, 36
NAMES = {'BAD_SLICE': 54, 'MISSING_PS': 55, 'SPS_CHANGED': 56, 'MISSING_REF': 59, 'NO_IRAP': 62, 'LOST': 63, 'UNSUPPORTED': 7}
PLAIN = dict(w=16, bits=6, id=0, vps=0, below=(5, 3, 0), dpb=(6, 3, 0), clock=25, level=120, range=0, sets=0, sao=0, window=0, depth=8,
             chroma=1, pps=0)
VARY = [('nothing', {}), ('short-term reference picture sets', dict(sets=2)), ('vui_time_scale', dict(clock=30)), ('no VUI', dict(clock=0)),
        ('video_full_range_flag', dict(range=1)), ('general_level_idc', dict(level=123)), ('sps_max_latency_increase_plus1', dict(dpb=(6, 3, 3))),
        ('sps_max_num_reorder_pics', dict(dpb=(6, 4, 0))), ('sps_max_dec_pic_buffering_minus1', dict(dpb=(8, 3, 0))),
        ('its number', dict(id=3)), ('conformance window', dict(window=2)), ('sample_adaptive_offset_enabled_flag', dict(sao=1)),
        ('log2_max_pic_order_cnt_lsb_minus4', dict(bits=8)), ('pic_width_in_luma_samples', dict(w=32)), ('bit_depth_luma_minus8', dict(depth=10)),
        ('the PPS is another', dict(pps=1))]
# (kind, what is done, the pictures, what is said)
ROWS = '''
# a decode begins
{i} s0 5-18 = 5-18 = 
c s0 5-18 = 8-18 = 
d s0 5-18 = 5-18 = 
t s0 5-18 = 17-18 = 
c s0 0-4 f 5-18 = 0-4 8-18 = 
c s0 0-4 r s0 5-18 = 0 8-18 = 
c s0 0-4 u 5-18 = 0 8-18 = 
t s0 0-4 u 5-18 = 0 17-18 = 
i 5-13 s0 14-18 = 17-18 = MISSING_PS
c 5-13 s0 14-18 = 17-18 = MISSING_PS
d 5-13 s0 14-18 = 17-18 = MISSING_PS
t 5-13 s0 14-18 = 17-18 = 
c v0 5-13 q0 14-18 = 17-18 = MISSING_PS
c 5-9 s0 10-18 = 17-18 = MISSING_PS
c 5-18 = none = MISSING_PS
t 5-13 = none = NO_IRAP
c s0 0-4 r 5-13 f s0 14-18 = 0 17-18 = MISSING_PS
c s0 0-4 e 5-18 = 0-1 8-18 = 
i s0 0-4 e 5-18 = 0-18 = 
i s0 0-4 x5-18 = 0-1 5-18 = 
t s0 0-4 e 5-18 = 0-4 = BAD_SLICE
# an SPS that differs, X in its place
c s0 0-4 s0 5-18 = 0-18 = 
c s0 0-4 s1 5-18 = 0-18 = 
c s0 0-4 s1 5-13 s0 14-18 = 0-18 = 
{c} s0 0-4 s{2-14} 5-18 = 0-4 8-18 = LOST
{i} s0 0-4 s{1-14} 5-18 = 0-18 = 
{d} s0 0-4 s{1-14} 5-18 = 0-18 = 
{t} s0 0-4 s{1-14} 5-18 = 0-4 = SPS_CHANGED
c s0 0-4 e s{1-14} 5-18 = 0-1 8-18 = 
# joins
c s0 0-4 14-18 = 0-4 17-18 = LOST
c s0 0-4 s1 14-18 = 0-4 17-18 = LOST
c s0 0-4 s2 14-18 = 0-4 17-18 = LOST
c s0 0-4 e s0 14-18 = 0-1 17-18 = 
c s0 0-18 s0 25-38 = 0-18 28-38 = LOST
c s0 0-18 s13 25-38 = 0-18 28-38 = LOST
c s0 0-18 e s0 25-38 = 0-15 28-38 = 
c s0 0-18 s0 20-38 = 0-18 20-38 = 
c s0 0-18 s0 x25-38 = 0-18 28-38 = LOST
c s0 0-13 34-38 = 0-13 34-38 = 
c s0 0-13 s5 34-38 = 0-13 37-38 = LOST
# a loss: the pictures by their places
c s0 1-18 = 8-18 = 
{i} s0 0-4 6-18 = 0-4 = MISSING_REF
{c} s0 0-4 6-18 = 0-4 = MISSING_REF
i s0 0-5 7-18 = 0-4 8 = MISSING_REF
c s0 0-5 7-18 = 0-4 8-18 = LOST
d s0 0-5 7-18 = 0-4 8 = MISSING_REF
c s0 0-7 9-18 = 0-6 8-18 = 
c s0 0 2-18 = 0 = MISSING_REF
c s0 0-8 10-18 = 0-8 = MISSING_REF
c s0 0-10 12-18 = 0-8 10-18 = 
c s0 0-12 14-18 = 0-12 17-18 = LOST
i s0 0-13 15-18 = 0-13 = MISSING_REF
i s0 0-13 15-17 = 0-13 = LOST
c s0 5-13 15-17 = 8-13 = LOST
i s0 0-1 10-18 = 0 9-11 4 13-18 = 
c s0 5-10 k11 12-18 = 8 10-18 = LOST
i s0 5-10 k11 12-18 = 5-8 10-18 = LOST
c s0 0-4 y15 5-18 = 0-4 = MISSING_PS
c s0 0-4 y15 5-13 u s0 14-18 = 0-1 17-18 = MISSING_PS
c s0 0 2-4 f u 5-18 = 0 8-18 = MISSING_REF
c s0 0 2-4 u 5-18 = 8-18 = MISSING_REF
# a picture that is sent twice
c s0 0-5 5-18 = 0-4 8 8-18 = LOST
d s0 0-5 5-18 = 0-4 8 5-18 = 
i s0 0-5 5-18 = 0-4 8 5-18 = 
t s0 0-5 5-18 = 0-4 8 = BAD_SLICE
c s0 0-6 6-18 = 0-4 6 8-18 = LOST
d s0 0-6 6-18 = 0-4 6 8 = BAD_SLICE
c s0 0-3 3-18 = 0-2 4 = BAD_SLICE
# the sub-layers
{icdt} h0 s0 0-18 = 0 2 4 6 8 10 12-13 15 17-18 = 
c s0 0-4 h0 5-18 = 0-4 6 8 10 12-13 15 17-18 = 
c s0 0-9 h0 10-18 = 0-8 10 12-13 15 17-18 = 
c s0 0-4 h0 h6 5-18 = 0-18 = 
c s0 0-4 h0 5 h6 6-18 = 0-4 6 8 10 12-13 15 17-18 = 
c h0 s0 0-4 h1 5-18 = 0 2 4 6 8 10 12-13 15 17-18 = 
i h0 s0 0-4 h1 5-18 = 0 2 4-18 = 
c h0 s0 0-4 f h1 5-18 = 0 2 4 8-18 = 
# an unsupported sequence
c o s0 5-18 = none = UNSUPPORTED
c o u s0 5-18 = 8-18 = UNSUPPORTED
c s0 0-4 o f u s0 5-18 = 0-4 8-18 = UNSUPPORTED
'''


class Bits:
    def __init__(self):
        self.s = ''

    def u(self, n, *values):
        for v in values:
            assert 0 <= v < 1 << n
            self.s += format(v, '0%db' % n)

    def ue(self, *values):
        for v in values:
            b = format(v + 1, 'b')
            self.s += '0' * (len(b) - 1) + b

    def end(self):   # rbsp_trailing_bits( ), byte_alignment( )
        s = self.s + '1'
        s += '0' * (-len(s) % 8)
        return int(s, 2).to_bytes(len(s) // 8, 'big')


def unit(kind, body, tid=0):
    return bytes([kind << 1, tid + 1]) + data.prevented(body)


def ptl(b, s):   # profile_tier_level( 1, 1 )
    b.u(8, 1), b.u(32, 0x60000000), b.u(4, 9), b.u(43, 0), b.u(1, 0), b.u(8, s['level']), b.u(16, 0)


def sets(s, which='vq'):
    v, q, p = Bits(), Bits(), Bits()
    layers = s['below'], s['dpb']

    def buffers(b):
        b.u(1, 1)
        for d, reorder, latency in layers:
            b.ue(d - 1, reorder, latency)
    v.u(4, s['vps']), v.u(2, 3), v.u(6, 0), v.u(3, 1), v.u(1, 0), v.u(16, 0xFFFF)
    ptl(v, s), buffers(v), v.u(6, 0), v.ue(0), v.u(1, 0, 0)
    q.u(4, s['vps']), q.u(3, 1), q.u(1, 0), ptl(q, s), q.ue(s['id'], s['chroma'])
    if s['chroma'] == 3:
        q.u(1, 0)
    q.ue(s['w'], 16), q.u(1, int(s['window'] > 0))
    if s['window']:
        q.ue(0, s['window'], 0, 0)
    q.ue(s['depth'] - 8, s['depth'] - 8, s['bits'] - 4), buffers(q)
    q.ue(1, 0, 0, 2, 0, 0), q.u(1, 0, 0, s['sao'], 0)   # CTBs of 16, transform blocks of 4 to 16; no lists, AMP or PCM
    q.ue(s['sets'])
    for i in range(s['sets']):   # one picture, i + 1 before
        if i:
            q.u(1, 0)
        q.ue(1, 0, i), q.u(1, 1)
    q.u(1, 0, 0, 0)   # no long-term pictures, temporal motion, strong smoothing
    q.u(1, int(s['clock'] > 0))
    if s['clock']:
        q.u(1, 0, 0, s['range'])
        if s['range']:
            q.u(3, 5), q.u(1, 1, 0)
        q.u(1, 0, 0, 0, 0, 0, 1), q.u(32, 1, s['clock']), q.u(1, 0, 0, 0)
    q.u(1, 0)
    p.ue(s['pps'], s['id']), p.u(1, 0, 1), p.u(3, 0), p.u(1, 0, 0), p.ue(0, 0, 0), p.u(1, 0, 0, 0), p.ue(0, 0), p.u(1, 0), p.u(2, 0), p.u(1, 0)
    p.u(1, 0, 0, 0, 0, 0, 0), p.ue(0), p.u(1, 0, 0)
    return [unit(k, b.end()) for k, b, w in ((VPS, v, 'v'), (SPS, q, 'v'), (PPS, p, 'q')) if w in which]


def ctu(tables, is_p, count):
    """the slice segment data: flat intra CTUs, or skipped ones"""
    def ctx(v):   # 9.3.2.2, SliceQpY 26
        m, n = (v >> 4) * 5 - 45, ((v & 15) << 3) - 16
        p = min(max(1, ((m * 26) >> 4) + n), 126)
        return [p - 64, 1] if p > 63 else [63 - p, 0]
    w = data.Writer(tables, None, {})
    w.start()
    t = tables.init
    skip, part, mpm, mode, luma, chroma = [ctx(t[9][k]) for k in range(3)], ctx(t[11][0]), ctx(t[12][0]), ctx(t[13][0]), ctx(t[21][1]), ctx(t[22][0])
    for k in range(count):
        if is_p:
            w.decision('cu_skip_flag', skip[int(k > 0)], 1)   # (then merge_idx, of one candidate)
        else:   # PART_2Nx2N; the first of the most probable modes; chroma's of luma; no residual
            w.decision('part_mode', part, 1), w.decision('prev_intra_luma_pred_flag', mpm, 1), w.bypass('mpm_idx', 0)
            w.decision('intra_chroma_pred_mode', mode, 0)
            w.decision('cbf_chroma', chroma, 0), w.decision('cbf_chroma', chroma, 0), w.decision('cbf_luma', luma, 0)
        w.terminate(int(k == count - 1))
    s = ''.join(map(str, w.bits))
    s += '0' * (-len(s) % 8)
    return int(s, 2).to_bytes(len(s) // 8, 'big')


def stream(kind):
    """the pictures by their places: (name, type, count, those it may refer to, those it keeps, sub-layer)"""
    o = 8 if kind == 'i' else 0
    l = [(0, IDR, 0, [], [], 0), (4, TRAIL_R, 4, [0], [], 0), (2, TRAIL_R, 2, [0, 4], [], 0), (1, TRAIL_N, 1, [0, 2], [4], 1), (3, TRAIL_N, 3, [2, 4], [], 1)]
    n, r = {'i': (RADL_N, RADL_R), 'd': (RADL_N, RADL_R), 'c': (RASL_N, RASL_R), 't': (TRAIL_N, TRAIL_R)}[kind]
    before = [4] if kind in 'ct' else []
    l += [(8, {'i': IDR, 't': TRAIL_R}.get(kind, CRA), 8 - o, before if kind == 't' else [], before if kind == 'c' else [], 0),
          (6, r, 6 - o, before + [8 - o], [], 0), (5, n, 5 - o, (before or [8 - o]) + [6 - o], [8 - o] if before else [], 1), (7, n, 7 - o, [6 - o, 8 - o], [], 1)]
    l += [(12, TRAIL_R, 12 - o, [8 - o], [], 0), (10, TRAIL_R, 10 - o, [8 - o, 12 - o], [], 0), (9, TRAIL_N, 9 - o, [8 - o, 10 - o], [12 - o], 1),
          (11, TRAIL_N, 11 - o, [10 - o, 12 - o], [], 1), (13, TRAIL_R, 16 - o, [12 - o], [], 0), (17, CRA, 20 - o, [], [16 - o], 0),
          (15, RASL_R, 18 - o, [16 - o, 20 - o], [], 0), (14, RASL_N, 17 - o, [16 - o, 18 - o], [20 - o], 1), (16, RASL_N, 19 - o, [18 - o, 20 - o], [], 1),
          (18, TRAIL_R, 24 - o, [20 - o], [], 0)]
    return l


def picture(tables, s, p, no_prior=0):
    name, kind, count, used, kept, tid = p
    b = Bits()
    b.u(1, 1)
    if kind >= 16:
        b.u(1, no_prior)
    b.ue(s['pps'], 1 if used else 2), b.u(1, 1)   # slice_type P or I, pic_output_flag
    if kind != IDR:
        b.u(s['bits'], count % (1 << s['bits'])), b.u(1, 0)
        if s['sets']:
            b.u(1, 0)
        below, above = sorted((q for q in used + kept if q < count), reverse=True), sorted(q for q in used + kept if q > count)
        b.ue(len(below), len(above))
        for side, sign in ((below, -1), (above, 1)):
            at = count
            for q in side:
                b.ue(sign * (q - at) - 1), b.u(1, int(q in used))
                at = q
    if s['sao']:
        b.u(1, 0, 0)
    if used:
        b.u(1, 1), b.ue(len(used) - 1), b.ue(4)   # the override: each of them in the list; one merging candidate
    b.ue(0)
    return unit(kind, b.end() + ctu(tables, bool(used), s['w'] // 16), tid)


def expanded():
    for line in ROWS.strip().splitlines():
        if line.startswith('#'):
            yield line[2:]
            continue
        kinds, rest = line.split(' ', 1)
        m = re.search(r'\{(\d+)-(\d+)\}', rest)
        for kind in kinds.strip('{}'):
            for n in range(int(m.group(1)), int(m.group(2)) + 1) if m else [None]:
                a, b, c = (rest if n is None else rest[:m.start()] + str(n) + rest[m.end():]).split('=')
                yield kind, a.split(), b.strip(), c.split()


def names(text):
    return [n for part in text.split() if part != 'none' for n in range(int(part.split('-')[0]), int(part.split('-')[-1]) + 1)]


def main(how):
    tables = data.Tables()
    base = {k: stream(k) for k in 'icdt'}
    base['c'] += [(0,) * 6] + [(p[0] + 20,) + p[1:] for p in base['c']]
    book, order, rows, hm = {}, [], [], [0, 0]

    def the(u):   # a unit, once in the file
        if u not in book:
            book[u] = len(order)
            order.append(u)
        return book[u]
    for row in expanded():
        if isinstance(row, str):
            rows.append(row)
            continue
        kind, does, out, says = row
        s, ops, plain, sizes = PLAIN, [], True, {}
        for t in does:
            m = re.fullmatch(r'([a-z]?)(\d*)(?:-(\d+))?', t)
            what, n, last = m.group(1), int(m.group(2) or 0), int(m.group(3) or m.group(2) or 0)
            if what in ('s', 'v', 'q', 'y'):   # (y: the pictures are coded so, and the sets do not come)
                s = dict(PLAIN, **VARY[n][1])
                ops += [(200, the(u)) for u in ([] if what == 'y' else sets(s, 'vq' if what == 's' else what))]
            elif what in ('', 'x'):   # (x: no_output_of_prior_pics_flag 1)
                ops += [(base[kind][k][0], the(picture(tables, s, base[kind][k], int(what == 'x' and base[kind][k][1] in (IDR, CRA))))) for k in range(n, last + 1)]
                sizes.update({base[kind][k][0]: (s['w'] - 2 * s['window']) * 24 for k in range(n, last + 1)})
            elif what == 'k':   # (TRAIL_N or TRAIL_R made RASL_N or RASL_R)
                u = picture(tables, s, base[kind][n])
                ops.append((base[kind][n][0], the(bytes([u[0] ^ 16]) + u[1:])))
            elif what == 'e':
                ops.append((200, the(unit(EOS, b''))))
            elif what == 'o':
                x = dict(PLAIN, chroma=3, id=2, pps=2)
                ops += [(200, the(u)) for u in sets(x)] + [(40, the(picture(tables, x, base['i'][0]))), (41, the(picture(tables, x, base['i'][1])))]
            else:
                ops.append((201 + 'fruh'.index(what), n))
                plain = plain and what == 'h' and not any(k < 200 for k, _ in ops) and n == 0
        rows.append((kind, does, ops, names(out), [NAMES[c] for c in says]))
        if how == 'hm' and plain and not says and does[0][0] in 'sh':
            hm[0] += 1
            hm[1] += asked(ops, sum(sizes[n] for n in names(out)), order, kind, does)
    if how == 'hm':
        print('HM: %d rows of whole streams, %d not as the row has it' % tuple(hm))
        return int(hm[1] > 0)
    print(HEAD)
    print('fn ev_units(): i64 {')
    for u in order:
        print('    ev_unit("%s");' % u.hex())
    print('    return %d;   # how many\n}' % len(order))
    print('fn ev_rows(): i64 {')
    n = 0
    for row in rows:
        if isinstance(row, str):
            print('    # ' + row)
            continue
        kind, does, ops, out, says = row
        n += 1
        h = lambda l: ''.join('%02x' % v for v in l)
        steps = h(v for o in ops for v in (o[0], *divmod(o[1], 256)))
        for k in range(0, len(steps), 96):
            print('    ev_does("%s");' % steps[k:k + 96])
        print('    ev_row("%s %s", "%s", "%s");' % (kind, ' '.join(does), h(out), h(says)))
    print('    return %d;   # how many\n}' % n)
    return 0


def asked(ops, size, order, kind, does):
    """1 when what HM writes has not the size of the pictures the row has (they are flat: which they are HM does not show)"""
    work = os.path.join(ROOT, 'build', 'h265-events')
    os.makedirs(work, exist_ok=True)
    f, y = os.path.join(work, 'x.265'), os.path.join(work, 'x.yuv')
    with open(f, 'wb') as out:
        out.write(b''.join(b'\0\0\1' + order[k] for name, k in ops if name < 201))
    if os.path.exists(y):
        os.remove(y)
    hm = os.path.join(ROOT, 'ref', 'hm', 'bin', 'TAppDecoderStatic')
    r = subprocess.run([hm, '-d', '8', '-b', f, '-o', y] + (['-t', '0'] if ops[0] == (204, 0) else []), capture_output=True, text=True)
    has = os.path.getsize(y) if os.path.exists(y) else 0
    if r.returncode or has != size:
        print('%s %s: HM exit %d, %d bytes, the row %d' % (kind, ' '.join(does), r.returncode, has, size))
    return int(r.returncode != 0 or has != size)


HEAD = '''# tests/h265/events.cyr — made by scripts/refs/h265_events_ref.py suite, which says what the rows are. Not to be edited.
# ev_unit( a unit ), each once; ev_does( what is done ), ev_row( the same in words, the pictures that come, what is
# said ). In bytes: what is done is three bytes a step, a picture's name or 200 for another unit and the unit's number,
# or 201 a flush, 202 a reset, 203 a resume, 204 the highest sub-layer and which.'''

if __name__ == '__main__':
    if sys.argv[1:] in (['suite'], ['hm']):
        sys.exit(main(sys.argv[1]))
    raise SystemExit(__doc__)
