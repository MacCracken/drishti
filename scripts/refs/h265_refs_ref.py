#!/usr/bin/env -S python3 -I
"""Which pictures refer to which: a spec-literal port of H.265's picture order count (8.3.1), reference picture set
(8.3.2) and reference picture lists (8.3.4), with the pictures 8.1.3 leaves out, over a stream's header elements as HM or
ffmpeg reads them. Written from the standard's text (V11, 01/2026) and nothing of drishti's; a picture is its order count
here, a "slot" there. scripts/conformance-h265.py holds drishti's decoded picture buffer to it, and it to HM's own log.

  Refs( ).unit( type, tid, unit )   one NAL unit; the lines it gives, as programs/h265-conformance.cyr writes them:
     # pic POC short M.. long M.. before R.. after R.. lt R..     behind a picture's first segment: who is marked, who is
                                                                  referred to ("-": a picture that never came)
     # lists l0 R.. l1 R..                                        behind a P or B slice segment
     # dropped                                                    a picture that is not decoded

  h265_refs_ref.py chains    random chains of pictures for test_chains( ) in tests/h265_dpb.tcyr: rows of numbers that say
                             what a header does, and a sum over what the port makes of each chain
"""
import copy
import random
import sys

B, P, I = 0, 1, 2
BLA_W_LP, IDR_W_RADL, IDR_N_LP, CRA, RSV_IRAP_23 = 16, 19, 20, 21, 23
RADL_N, RADL_R, RASL_N, RASL_R = 6, 7, 8, 9


class Refs:
    def __init__(self, slices):
        self.s = slices          # h265_slice_ref: 7.4.7's and 7.4.8's derivations
        self.sps, self.pps = {}, {}
        self.dpb = {}            # PicOrderCntVal: 'short' or 'long', of the pictures marked as references
        self.first = True        # the next picture is the first in the bitstream, or behind an end of sequence
        self.begun = False       # an IRAP picture has come since
        self.no_rasl_output = 0
        self.tid0 = 0            # PicOrderCntVal of prevTid0Pic
        self.drop = True

    def unit(self, t, tid, u):
        if t == 33:
            self.sps[u.get('sps_seq_parameter_set_id')] = (u, self.s.sps_sets(u))
        elif t == 34:
            self.pps[u.get('pps_pic_parameter_set_id')] = u
        elif t in (36, 37):
            self.first, self.begun = True, False
        elif t < 10 or 16 <= t < 22:
            return self.segment(t, tid, u)
        return []

    def segment(self, t, tid, u):
        out = []
        if u.get('first_slice_segment_in_pic_flag'):
            pps = self.pps[u.get('slice_pic_parameter_set_id')]
            self.now = pps, self.sps[pps.get('pps_seq_parameter_set_id')]
            out.append(self.picture(t, tid, u))
        if not u.get('dependent_slice_segment_flag'):
            self.slice = u
        if not self.drop and self.slice.get('slice_type') != I:
            out.append(self.lists(self.slice))
        return out

    def picture(self, t, tid, u):
        pps, (sps, sets) = self.now
        irap = BLA_W_LP <= t <= RSV_IRAP_23
        if irap:
            self.no_rasl_output = t != CRA or self.first
            self.first, self.begun = False, True
        self.drop = not self.begun or (t in (RASL_N, RASL_R) and self.no_rasl_output)
        if self.drop:
            return '# dropped'
        # 8.3.1
        most = 1 << (sps.get('log2_max_pic_order_cnt_lsb_minus4') + 4)
        lsb = u.get('slice_pic_order_cnt_lsb')
        if irap and self.no_rasl_output:
            msb = 0
        else:
            prev_lsb = self.tid0 % most
            prev_msb = self.tid0 - prev_lsb
            if lsb < prev_lsb and prev_lsb - lsb >= most // 2:
                msb = prev_msb + most
            elif lsb > prev_lsb and lsb - prev_lsb > most // 2:
                msb = prev_msb - most
            else:
                msb = prev_msb
        poc = msb + lsb
        # 8.3.2
        if irap and self.no_rasl_output:
            self.dpb = {}
        st_before, st_after, st_foll, lt_curr, lt_foll = [], [], [], [], []
        if t not in (IDR_W_RADL, IDR_N_LP):   # (8-5)
            (s0, used0, s1, used1), _ = self.s.short_term(u, sps, sets)
            for d, used in zip(s0, used0):
                (st_before if used else st_foll).append(poc + d)
            for d, used in zip(s1, used1):
                (st_after if used else st_foll).append(poc + d)
            for x, used, there, cycle in self.s.long_term(u, sps):
                if there:
                    x += poc - cycle * most - (poc & (most - 1))
                (lt_curr if used else lt_foll).append((x, there))

        def reference(x, there):   # (8-6)
            hits = [q for q in self.dpb if (q if there else q & (most - 1)) == x]
            assert len(hits) < 2, 'two pictures for one long-term entry'
            return hits[0] if hits else None
        lt_curr = [reference(*e) for e in lt_curr]
        lt_foll = [reference(*e) for e in lt_foll]
        for q in lt_curr + lt_foll:
            if q is not None:
                self.dpb[q] = 'long'
        st = [[q if self.dpb.get(q) == 'short' else None for q in e] for e in (st_before, st_after, st_foll)]   # (8-7)
        named = set(lt_curr + lt_foll + st[0] + st[1] + st[2])
        self.dpb = {q: m for q, m in self.dpb.items() if q in named}
        self.curr = st[0], st[1], lt_curr
        if t in (RASL_N, RASL_R) and None in st[0] + st[1] + lt_curr:   # (drishti's rule, 8.1.3's by other means: joined at its CRA)
            self.drop, self.no_rasl_output = True, True
            return '# dropped'
        out = '# pic %d' % poc
        for m in ('short', 'long'):
            out += ' ' + ' '.join([m] + [str(q) for q in sorted(self.dpb) if self.dpb[q] == m])
        for name, e in zip(('before', 'after', 'lt'), self.curr):
            out += ' ' + ' '.join([name] + ['-' if q is None else str(q) for q in e])
        assert poc not in self.dpb, 'two pictures of one order count'
        self.dpb[poc] = 'short'   # (once decoded: 8.1.3)
        if tid == 0 and t not in (RADL_N, RADL_R, RASL_N, RASL_R) and not (t < 16 and t % 2 == 0):
            self.tid0 = poc
        return out

    def lists(self, u):   # 8.3.4
        pps = self.now[0]
        before, after, lt = self.curr
        out = '# lists'
        for x, temp in ((0, before + after + lt), (1, after + before + lt)):
            n = 0
            if x == 0 or u.get('slice_type') == B:
                n = u.get('num_ref_idx_l%d_active_minus1' % x, pps.get('num_ref_idx_l%d_default_active_minus1' % x)) + 1
            size = max(n, len(temp))
            temp = (temp * size)[:size] if n else []
            entries = u.all('list_entry_l%d' % x)
            chosen = [temp[k] for k in entries] if u.get('ref_pic_list_modification_flag_l%d' % x) else temp[:n]
            out += ' ' + ' '.join(['l%d' % x] + ['-' if q is None else str(q) for q in chosen])
        return out


class Drawn:
    """a slice header, or a parameter set, drawn: what Refs asks a Unit for"""

    def __init__(self, **v):
        self.v, self.entries = v, {}

    def get(self, name, absent=0):
        return self.v.get(name, absent)

    def all(self, name):
        return self.entries.get(name, [])


class DrawnSlices:
    """stands for h265_slice_ref: a drawn header has its sets as they are"""

    @staticmethod
    def short_term(u, sps, sets):
        return u.st, 0

    @staticmethod
    def long_term(u, sps):
        return u.lt


def draw(r, refs, bits, poc_now):
    """(unit type, TemporalId, header, its row of numbers) of a picture that may come next"""
    most = 1 << bits
    if refs.first:
        t = r.choice([16, 19, 20, 21, 21, 21, 1])
    else:
        t = r.choice([0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9] * 3 + [16, 17, 18, 19, 20, 21, 21])
    tid = 0 if t >= 16 else r.choice([0, 0, 0, 1, 2])
    poc = poc_now + r.choice([1, 1, 2, 3, 4, 8, -1, -2, -3, -5, most // 2, -most // 2, r.randint(-most, most)])
    u = Drawn(first_slice_segment_in_pic_flag=1)
    lsb = 0 if t in (19, 20) else poc % most
    u.v['slice_pic_order_cnt_lsb'] = lsb
    held = sorted(refs.dpb)
    st = ([], [], [], [])
    lt = []
    if t not in (19, 20):
        for q in held:
            what = r.random()
            if what < 0.62 and q != poc:
                side = 0 if q < poc else 2
                st[side].append(q - poc)
                st[side + 1].append(int(r.random() < 0.7))
            elif what < 0.82:
                there = int(r.random() < 0.5)
                cycle = ((poc - poc % most) - (q - q % most)) // most
                if cycle < 0:
                    continue
                lt.append([q % most, int(r.random() < 0.7), there, cycle if there else 0])
        if r.random() < 0.15:   # one that never came
            st[2].append(max(st[2] or [0]) + r.randint(1, 9))
            st[3].append(r.getrandbits(1))
        if r.random() < 0.1:
            lt.append([r.randrange(most), 1, 1, r.randint(0, 3)])
        order = sorted(range(len(st[0])), key=lambda i: -st[0][i])
        st = ([st[0][i] for i in order], [st[1][i] for i in order], st[2], st[3])
        order = sorted(range(len(st[2])), key=lambda i: st[2][i])
        st = (st[0], st[1], [st[2][i] for i in order], [st[3][i] for i in order])
    u.st, u.lt = st, [tuple(x) for x in lt]
    total = sum(st[1]) + sum(st[3]) + sum(x[1] for x in lt)
    if len(st[0]) + len(st[2]) + len(lt) > 15:
        return None
    kind = I if t >= 16 or total == 0 else r.choice([B, B, P])
    u.v['slice_type'] = kind
    row = [t, tid, lsb, len(st[0]), len(st[2])]
    for side in (0, 2):
        for d, used in zip(st[side], st[side + 1]):
            row += [d, used]
    row += [len(lt)] + [x for e in lt for x in e] + [kind]
    for x in range(2):
        n = 0 if kind == I or (x == 1 and kind == P) else r.choice([1, 2, 3, total, min(15, total + 2), 15])
        mod = int(n > 0 and total > 1 and r.random() < 0.4)
        u.v['num_ref_idx_l%d_active_minus1' % x] = n - 1
        u.v['ref_pic_list_modification_flag_l%d' % x] = mod
        u.entries['list_entry_l%d' % x] = [r.randrange(total) for _ in range(n)] if mod else []
        row += [n, mod] + u.entries['list_entry_l%d' % x]
    return t, tid, u, row


def chains():
    for seed in range(8):
        r = random.Random(seed)
        bits = [4, 4, 5, 6, 8, 4, 5, 16][seed]
        refs = Refs(DrawnSlices)
        sps = Drawn(log2_max_pic_order_cnt_lsb_minus4=bits - 4)
        x, n, now, seen = 7, 0, 0, {}
        print('    chain_begin(%d);' % bits)
        while n < 45:
            if n and r.random() < 0.04 and not refs.first:
                refs.unit(36, 0, None)
                print('    chain_end_of_sequence();')
            made = draw(r, refs, bits, now)
            if made is None:
                continue
            t, tid, u, row = made
            after = copy.deepcopy(refs)
            after.now = Drawn(), (sps, [])
            try:
                lines = [after.picture(t, tid, u)]
            except AssertionError:   # (what no stream may hold: drawn again)
                continue
            begins = 16 <= t <= 20 or (t == 21 and refs.first)
            if not after.drop and not begins and int(lines[0].split()[2]) in refs.dpb:
                continue   # (8.3.1: a count that a picture before it in the sequence has)
            if not after.drop and u.get('slice_type') != I:
                lines.append(after.lists(u))
            refs = after
            n += 1
            seen[lines[0].split()[1]] = seen.get(lines[0].split()[1], 0) + 1
            if not refs.drop:
                now = int(lines[0].split()[2])
            for b in ''.join(line + '\n' for line in lines).encode():
                x = ((x * 1000003) ^ b) & 0xFFFFFFFFFFFFFFFF
            print('    row("%s ");' % ' '.join(map(str, row)))
        print('    chain_is(%d);' % (x - (1 << 64) if x >> 63 else x))
        print(seed, seen, file=sys.stderr)


if __name__ == '__main__':
    if sys.argv[1:] == ['chains']:
        chains()
    else:
        raise SystemExit(__doc__)
