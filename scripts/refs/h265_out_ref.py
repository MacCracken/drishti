#!/usr/bin/env -S python3 -P
"""The output order of H.265's decoded picture buffer, spec-literal (ITU-T H.265 (V11) (01/2026): C.5.2.2 to C.5.2.4, with
8.3.1 and 8.3.2 as scripts/refs/h265_refs_ref.py has them), for drishti's known answers (0.10.2): over streams of small
pictures of I slices, decoded in another order than they are shown in, of several sequences, some of whose pictures are
kept for reference, are not for output (pic_output_flag), or go unseen (no_output_of_prior_pics_flag); and, where they have
temporal sub-layers, for each choice of the highest one to decode (8.1.1, clause 10; 0.10.4). Nothing comes from
HM or from drishti's sources; the streams' slice data are drawn by h265_data_ref.py.

  h265_out_ref.py random FIRST N   N random streams: what HM writes, picture by picture, is what the port says is output
  h265_out_ref.py suite N          the first N, for tests/h265/orders.cyr: with a sum over which pictures each unit leaves
                                   ready for output, by their order counts
"""
import hashlib
import importlib.util
import multiprocessing
import os
import random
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
pics = load('h265_pic_ref', 'scripts', 'refs', 'h265_pic_ref.py')
ps = pics.ps
TRAIL_N, TRAIL_R, RADL_N, RADL_R, RASL_N, RASL_R = 0, 1, 6, 7, 8, 9
BLA_W_LP, IDR_W_RADL, IDR_N_LP, CRA, EOS = 16, 19, 20, 21, 36
EOB = 37


class Still(pics.Decoded):
    """a picture some of whose slices are P slices, of which nothing but the syntax counts: their blocks are not predicted"""

    def motion(self, xc, yc, size, x, y, w, h, k, merge, idx, uses, mvd, refs, mvp):
        return (max(refs[0], 0), (0, 0)), (-1, (0, 0))


class Buffer:
    """C.5.2: the decoded pictures, each { poc, ref, wait, count }, and the order counts output so far"""

    def __init__(self):
        self.pics, self.out = [], []

    def bump(self):   # C.5.2.4
        first = min((p for p in self.pics if p['wait']), key=lambda p: p['poc'])
        self.out.append(first)
        first['wait'] = False
        self.clear()

    def clear(self):
        self.pics = [p for p in self.pics if p['wait'] or p['ref']]

    def late(self, sps):
        waiting = [p for p in self.pics if p['wait']]
        most = sps['reorder'] + sps['latency_plus1'] - 1   # (7-9)
        return len(waiting) > sps['reorder'] or (sps['latency_plus1'] and any(p['count'] >= most for p in waiting))

    def before(self, sps, kind, no_rasl, no_prior, kept):   # C.5.2.2; kept: the order counts of the picture's RPS
        irap = 16 <= kind <= 23
        for p in self.pics:   # 8.3.2
            p['ref'] = p['ref'] and p['poc'] in kept and not (irap and no_rasl)
        if irap and no_rasl:
            if kind == CRA or no_prior:
                self.pics = []
            else:
                self.clear()
                while self.pics:
                    self.bump()
            return
        self.clear()
        while any(p['wait'] for p in self.pics) and (self.late(sps) or len(self.pics) >= sps['dpb']):
            self.bump()

    def after(self, sps, poc, output, name):   # C.5.2.3
        if output:
            for p in self.pics:
                if p['wait'] and p['poc'] > poc:
                    p['count'] += 1
        self.pics.append(dict(poc=poc, ref=True, wait=bool(output), count=0, name=name))
        while self.late(sps):
            self.bump()

    def flush(self):
        while any(p['wait'] for p in self.pics):
            self.bump()


def draw_order(r):
    """[(NAL unit type, PicOrderCntVal, pic_output_flag, no_output_of_prior_pics_flag, the order counts kept for reference,
    TemporalId)], None an end of sequence unit; and an SPS's numbers"""
    size = r.randint(1, 6)
    sps = dict(dpb=size, reorder=r.randint(0, size - 1), latency_plus1=r.choice((0, 0, 1, 2, 3, 5)), bits=r.choice((4, 5, 6, 10)), below=[])
    for _ in range(r.choice((0, 0, 1, 2))):   # sub-layers below the highest, whose numbers do not count
        d = r.randint(1, size)
        size = min(size, d)
        sps['below'].insert(0, (d, r.randint(0, min(d - 1, sps['below'][0][1] if sps['below'] else sps['reorder'])), r.choice((0, 1, 4))))
    least = lower(sps, 0)['dpb'] - 1   # what a picture of sub-layer 0 may keep
    out, hidden = [], r.random() < 0.3
    for k in range(r.randint(2, 5)):
        kind = r.choice((IDR_W_RADL, IDR_N_LP, CRA, CRA, BLA_W_LP))
        if k and (kind == CRA and r.random() < 0.6 or r.random() < 0.2):
            out.append(None)
        lead = r.choice((0, 1, 2)) if kind != IDR_N_LP and r.random() < 0.6 else 0
        poc = 0 if kind in (IDR_W_RADL, IDR_N_LP) else r.randint(lead, r.choice((9, (1 << sps['bits']) - 1)))
        first = k == 0 or kind != CRA or out[-1] is None
        if not first:   # (a CRA picture inside a sequence goes on with its order counts)
            poc = max(p[1] for p in out if p) + lead + r.randint(1, 3)
        out.append((kind, poc, 1, int(k > 0 and r.random() < 0.3), [], 0))
        marked = [poc]
        last, of = poc, {}   # of: the TemporalId of those that have one above 0
        rasl = kind != IDR_W_RADL and r.random() < 0.7
        for q in range(lead):   # leading pictures, shown before it: RASL ones are not decoded where it begins a sequence
            kept = [p for p in marked if r.random() < 0.8][-least:] if least else []
            out.append((r.choice((RASL_N, RASL_R) if rasl else (RADL_N, RADL_R)), last - lead + q, 1, 0, kept, 0))
            marked = kept + ([] if rasl and first else [last - lead + q])
        marked = [p for p in marked if p == last]   # (8.3.2: what follows the IRAP picture both ways keeps none from before it)
        for _ in range(r.randint(0, 5)):
            group = list(range(last + 1, last + 1 + r.randint(1, 4)))
            last = group[-1]
            decoded = [group.pop()]
            r.shuffle(group)
            for poc in decoded + group:
                # (8.3.2: a set has none of a higher sub-layer; C.4, 6: and no more than there is room for without those)
                of[poc] = tid = r.randint(0, len(sps['below']))
                most = lower(sps, tid)['dpb'] - 1
                kept = [p for p in marked if of.get(p, 0) <= tid and r.random() < 0.6][-most:] if most else []
                out.append((r.choice((TRAIL_N, TRAIL_R)), poc, int(not hidden or r.random() < 0.7), 0, kept, tid))
                marked = kept + [poc]
    return sps, out


def lower(sps, tid):
    """the numbers of an SPS when no sub-layer above tid is decoded"""
    if tid >= len(sps['below']):
        return sps
    d, reorder, latency = sps['below'][tid]
    return dict(sps, dpb=d, reorder=reorder, latency_plus1=latency)


def played(sps, order, highest=6):
    """(what each unit leaves output, by the index of its picture, and the end; whether no picture comes when one that follows
    it is out already, as in a stream whose SPS tells the truth). A picture is whole when the unit behind it comes, so what
    C.5.2.3 outputs then is that one's. Units above the sub-layer `highest` are not there (clause 10)."""
    sps = lower(sps, highest)
    b, said, sequence, seen, right = Buffer(), [], -1, 0, True
    fresh, skips, before = True, True, 0   # before: the order count of prevTid0Pic
    done = lambda: None   # C.5.2.3 for the picture before
    for n, unit in enumerate(order + [None]):
        if unit not in (None, EOB) and unit[5] > highest:
            said.append([])
            continue
        done()
        done = lambda: None
        if unit in (None, EOB):
            fresh = True
            if unit == EOB:   # 7.4.3.7: another bitstream follows, of whose first picture C.5.2.2 says nothing for this one's
                b.flush()
        else:
            kind, poc, output, no_prior, kept, tid = unit
            no_rasl = 16 <= kind <= 23 and (kind != CRA or fresh)
            if 16 <= kind <= 23:
                skips = no_rasl
            elif kind in (RASL_N, RASL_R) and skips:   # 8.1.3: neither decoded nor output
                said.append(b.out[seen:])
                seen = len(b.out)
                continue
            sequence += no_rasl
            fresh = False
            most = 1 << sps['bits']   # 8.3.1: that the count is what a decoder makes of its lowest bits
            msb = before - before % most
            if poc % most < before % most and before % most - poc % most >= most // 2:
                msb += most
            elif poc % most > before % most and poc % most - before % most > most // 2:
                msb -= most
            right = right and poc == (0 if no_rasl else msb) + poc % most
            before = before if tid or kind in (TRAIL_N, RADL_N, RADL_R, RASL_N, RASL_R) else poc
            right = right and not any(p['name'][0] == sequence and p['poc'] > poc for p in b.out)
            b.before(sps, kind, no_rasl, no_prior, kept)
            right = right and not any(p['name'][0] == sequence and p['poc'] > poc for p in b.out)
            done = lambda poc=poc, output=output, name=(sequence, n): b.after(sps, poc, output, name)
        if n == len(order):
            b.flush()
        said.append(b.out[seen:])
        seen = len(b.out)
    names = [(p['name'][0], p['poc']) for p in b.out]
    assert not right or names == sorted(names)
    return said, right


def coded(r, tables, sps, order, width=16, inter=(), plain=False):
    """(the units of a stream of this order, the MD5 of each picture, the bytes of one, the clock tick and its time scale). width: a
    picture's, 16 to a slice. inter: which slices are of type P, (picture, slice), their data anything. plain: sets numbered 0, no
    cropping and no clock"""
    clock = [(r.randint(1, 1 << 30), r.randint(1, 1 << 30)) if r.random() < 0.5 else (0, 0) for _ in 'vs']   # the VPS's, the SPS's
    if r.random() < 0.15:   # half of one, which E.3.1 forbids: as none
        clock[1] = clock[1][0], 0
    ids = r.randint(0, 15), r.randint(0, 15), r.randint(0, 63)   # of the VPS, the SPS and the PPS
    if plain:
        ids, clock = (0, 0, 0), [(0, 0), (0, 0)]

    def timing(s, name, t):
        if s.u(1, name + '_timing_info_present_flag', int(t[0] > 0)):
            s.u(32, name + '_num_units_in_tick', t[0]), s.u(32, name + '_time_scale', t[1]), s.u(1, 'poc_proportional', 0)

    def sets():
        v, s, p = data.Set(), data.Set(), data.Set()
        layers = sps['below'] + [(sps['dpb'], sps['reorder'], sps['latency_plus1'])]

        def levels(s):   # profile_tier_level( ), nothing said of the sub-layers; then their picture buffers
            data.ptl(s)
            if len(layers) > 1:
                s.u(16, 'sub_layer flags', 0)

        def buffers(s):
            s.u(1, 'ordering', 1)
            for d, reorder, latency in layers:
                s.ue('dpb', d - 1), s.ue('reorder', reorder), s.ue('latency', latency)
        v.u(4, 'id', ids[0]), v.u(2, 'base_layer', 3), v.u(6, 'layers', 0), v.u(3, 'sub_layers', len(layers) - 1), v.u(1, 'nesting', int(len(layers) == 1))
        v.u(16, 'reserved', 0xFFFF)
        levels(v)
        buffers(v)
        v.u(6, 'max_layer_id', 0), v.ue('layer_sets', 0)
        timing(v, 'vps', clock[0])
        if clock[0][0]:
            v.ue('vps_num_hrd_parameters', 0)
        v.u(1, 'extension', 0)
        s.u(4, 'vps', ids[0]), s.u(3, 'sub_layers', len(layers) - 1), s.u(1, 'nesting', int(len(layers) == 1))
        levels(s)
        s.ue('id', ids[1]), s.ue('chroma_format_idc', 1), s.ue('pic_width_in_luma_samples', width), s.ue('pic_height_in_luma_samples', 16)
        if s.u(1, 'conformance_window_flag', int(r.random() < 0.5 and not plain)):
            for name in 'left right top bottom'.split():
                s.ue(name, r.randint(0, 3))
        s.ue('bit_depth_luma_minus8', 0), s.ue('bit_depth_chroma_minus8', 0), s.ue('log2_max_pic_order_cnt_lsb_minus4', sps['bits'] - 4)
        buffers(s)
        for name, value in (('log2_min_luma_coding_block_size_minus3', 1), ('log2_diff_max_min_luma_coding_block_size', 0),
                            ('log2_min_luma_transform_block_size_minus2', 0), ('log2_diff_max_min_luma_transform_block_size', 2),
                            ('inter', 0), ('max_transform_hierarchy_depth_intra', 0)):
            s.ue(name, value)
        s.u(1, 'scaling_list_enabled_flag', 0), s.u(1, 'amp', 0), s.u(1, 'sao', 0), s.u(1, 'pcm_enabled_flag', 0)
        s.ue('num_short_term_ref_pic_sets', 0), s.u(1, 'long_term', 0), s.u(1, 'tmvp', 0), s.u(1, 'strong_intra_smoothing_enabled_flag', 0)
        if s.u(1, 'vui_parameters_present_flag', int(clock[1][0] > 0)):   # (E.2.1: nothing but the timing)
            s.u(8, 'none', 0)
            timing(s, 'vui', clock[1])
            s.u(1, 'vui_hrd_parameters_present_flag', 0), s.u(1, 'bitstream_restriction_flag', 0)
        s.u(1, 'extension', 0)
        p.ue('id', ids[2]), p.ue('sps', ids[1]), p.u(1, 'dependent', 0), p.u(1, 'output_flag_present_flag', 1), p.u(3, 'extra', 0), p.u(1, 'hiding', 0)
        p.u(1, 'cabac_init', 0), p.ue('l0', 0), p.ue('l1', 0), p.se('init_qp_minus26', 0), p.u(1, 'constrained', 0), p.u(1, 'skip', 0)
        p.u(1, 'cu_qp', 0), p.se('cb', 0), p.se('cr', 0), p.u(1, 'slice_chroma', 0), p.u(2, 'weighted', 0), p.u(1, 'bypass', 0)
        p.u(1, 'tiles_enabled_flag', 0), p.u(1, 'sync', 0), p.u(1, 'across', 0), p.u(1, 'control', 0), p.u(1, 'lists', 0), p.u(1, 'mod', 0)
        p.ue('merge', 0), p.u(1, 'header_extension', 0), p.u(1, 'extension', 0)
        return v, s, p
    v, s, p = sets()
    units, md5 = [b'\x40\x01' + v.trailing(), b'\x42\x01' + s.trailing(), b'\x44\x01' + p.trailing()], {}
    left, right, top, bottom = (2 * s.get(n) for n in 'left right top bottom'.split())
    for n, unit in enumerate(order):
        if unit is None:
            units.append(bytes([EOS << 1, 1]))
            continue
        kind, poc, output, no_prior, kept, tid = unit
        pic = (Still if inter else pics.Decoded)(tables, s, p)
        for i in range(width // 16):
            h, is_p = data.Set(), (n, i) in inter
            h.u(1, 'first_slice_segment_in_pic_flag', int(i == 0))
            if 16 <= kind <= 23:
                h.u(1, 'no_output_of_prior_pics_flag', no_prior)
            h.ue('pps', ids[2])
            if i:
                h.u((width // 16 - 1).bit_length(), 'slice_segment_address', i)
            h.ue('slice_type', data.P if is_p else data.I), h.u(1, 'pic_output_flag', output)
            if kind not in (IDR_W_RADL, IDR_N_LP):
                h.u(sps['bits'], 'slice_pic_order_cnt_lsb', poc % (1 << sps['bits'])), h.u(1, 'short_term_ref_pic_set_sps_flag', 0)
                below, above = sorted((q for q in kept if q < poc), reverse=True), sorted(q for q in kept if q > poc)
                h.ue('num_negative_pics', len(below)), h.ue('num_positive_pics', len(above))   # (st_ref_pic_set( 0 ): 7.3.7)
                for side, sign in ((below, -1), (above, 1)):
                    at = poc
                    for q in side:
                        h.ue('delta_poc_minus1', sign * (q - at) - 1), h.u(1, 'used_by_curr_pic_flag', int(any(m == n for m, _ in inter)))
                        at = q
            if is_p:
                h.u(1, 'num_ref_idx_active_override_flag', 0), h.ue('five_minus_max_num_merge_cand', 0)
            h.se('slice_qp_delta', 0)
            pic.begin_slice(i, h)
            c = data.Writer(tables, r, dict(cbf_luma=0.5, sig_coeff_flag=0.1, coded_sub_block_flag=0.1, last_sig_coeff_x_prefix=0.3,
                                            last_sig_coeff_y_prefix=0.3, remaining=2, coeff_abs_level_greater1_flag=0.2))
            pic.segment(c, i, i, 0, 26, 0, 0, stop=i + 1)
            units.append(bytes([kind << 1, tid + 1]) + h.trailing() + c.data())
        pic.deblock()
        luma, chroma = (b''.join(bytes(row[left // k:(width - right) // k]) for q in planes for row in q[top // k:(16 - bottom) // k])
                        for k, planes in ((1, pic.s[:1]), (2, pic.s[1:])))
        md5[n] = hashlib.md5(luma + chroma).hexdigest()
    return [u[:2] + data.prevented(u[2:]) for u in units], md5, (width - left - right) * (16 - top - bottom) * 3 // 2, clock[clock[1][0] > 0 and clock[1][1] > 0]


def drawn(seed, tables):
    """a random stream whose pictures come out in the order of their counts, whatever the highest sub-layer decoded: (units, [the
    pictures each leaves output], MD5s, bytes a picture, the clock, what it had, what each unit leaves output if every end of
    sequence is one of the bitstream, and for each sub-layer but the highest what it leaves when none above is decoded)"""
    r = random.Random('order %d' % seed)
    while True:
        sps, order = draw_order(r)
        said, right = played(sps, order)
        less = [played(sps, order, tid) for tid in range(len(sps['below']))]
        ends = [next(u for u in reversed(order) if u and u[5] <= tid)[0] < 16 for tid in range(len(less) + 1)]
        if right and len(order) > 4 and any(said) and order[-1] and all(ends) and all(r for _, r in less):   # (HM leaves out an IRAP picture that ends the stream)
            break
    units, md5, size, clock = coded(r, tables, sps, order)
    ended, right = played(sps, [EOB if unit is None else unit for unit in order])
    assert right
    less = [[[], [], []] + s for s, _ in less]
    had = things(sps, said, units) | {('sub-layer alone', tid, len(less), sps['below'][tid][0] < sps['dpb'], sps['below'][tid][1] < sps['reorder'],
                                       bool(sps['below'][tid][2])) for tid in range(len(less))}
    had |= {('waits less', tid) for tid, s in enumerate(less) if [p['name'] for q in s for p in q] and sooner(said, s)}
    return units, [[], [], []] + said, md5, size, clock, had, [[], [], []] + ended, less


def sooner(said, less):
    """whether a picture comes out behind an earlier unit when the sub-layers above are not decoded"""
    at = [{p['name']: k for k, q in enumerate(s) for p in q} for s in (said, less[3:])]
    return any(at[1][n] < at[0].get(n, 1 << 30) for n in at[1])   # (or does not come out at all: it still waited at a picture that drops those)


def things(sps, said, units):
    """what a random stream had: kinds of units and pictures, how they came out"""
    types = [((u[0] >> 1) & 63, (u[1] & 7) - 1) for u in units]
    shown = [p['name'] for q in said for p in q]
    out = {('unit', t) for t, _ in types} | {('sub-layer', i, len(sps['below'])) for _, i in types}
    out |= {('at once', min(len(q), 3)) for q in said} | {('buffer', sps['dpb'], sps['reorder'], sps['latency_plus1'] > 0), ('bits', sps['bits'])}
    out |= {('count', p['poc'] < 0, p['poc'] > 255) for q in said for p in q}
    pictures = sum(t < 32 for t, _ in types)
    return out | {('another order', shown != sorted(shown)), ('all shown', len(shown) == pictures)}


def random_one(seed):
    gate, tables = pics.work()
    units, said, md5, size, *_, less = drawn(seed, tables)
    path = os.path.join(gate.WORK, 'order-%d' % seed)
    with open(path, 'wb') as f:
        f.write(b''.join(b'\0\0\0\1' + u for u in units))
    why, count, names = None, 0, {v: k for k, v in md5.items()}
    for tid, said in enumerate(less + [said]):
        r = subprocess.run([gate.HM_PLAIN, '-b', path, '-o', path + '.yuv', '-d', '0', '-t', str(tid)], capture_output=True, stdin=subprocess.DEVNULL)
        out = b''
        if os.path.exists(path + '.yuv'):
            with open(path + '.yuv', 'rb') as f:
                out = f.read()
            os.remove(path + '.yuv')
        want = [md5[p['name'][1]] for q in said for p in q]
        have = [hashlib.md5(out[i:i + size]).hexdigest() for i in range(0, len(out), size)]
        if want != have or r.returncode:
            why = why or 'highest sub-layer %d: output %s, HM %s (exit %d)' % (
                tid, [names[x] for x in want], [names.get(x, '?') for x in have], r.returncode)
        count += len(want)
    os.remove(path)
    return seed, why, count


def randoms(first, n):
    bad = shown = 0
    with pics.pool() as p:
        for seed, why, k in p.imap_unordered(random_one, range(first, first + n)):
            shown += k
            if why:
                bad += 1
                print('seed %d: %s' % (seed, why), flush=True)
    print('%d random streams, %d pictures output: %s' % (n, shown, '%d BAD' % bad if bad else 'all as HM writes them'))
    return not bad


HEAD = '''# tests/h265/orders.cyr — random H.265 streams of small pictures of I slices, decoded in another order than they are
# shown in, for tests/h265_dec.tcyr (0.10.2). Made by `scripts/refs/h265_out_ref.py suite %d`, unchanged: which
# pictures each unit leaves ready for output is what a port of C.5.2 says, and HM writes the same pictures in the same
# order. They are the first %d, and of the rest those that have what none before has: a kind of picture, a sub-layer,
# a buffer's sizes, how many pictures one unit leaves ready.
#
# The including file has hx_add( hex ), which adds to a stream, and kat_order( seed, pictures, when, what, tick, scale
# ), which takes the stream so far: how many pictures come out, a sum over the number of the unit behind which each
# does and its order count, one over the pictures' MD5s, cropped, Y, Cb and Cr as one, and vui_num_units_in_tick and
# vui_time_scale, the SPS's or else the VPS's (E.3.1), 0 without either. Behind it kat_ended( pictures, when, what ):
# the same if each end of sequence unit of the stream is an end of bitstream unit (7.4.3.7); and for a stream of several
# sub-layers kat_lower( highest, pictures, when, what ), the same when none above `highest` is decoded (0.10.4).
# orders_plain adds a stream of two pictures under the plainest sets, orders_layers one of two sequences of two
# sub-layers, orders_skipped and orders_second one each that has P slices, orders_hidden one with a picture that is not
# shown ahead of a CRA picture: they say of how many units.'''


def things_of(seed):
    return drawn(seed, pics.work()[1])[5]


FIRST = 40   # streams that the suite takes as they come


def suite(n):
    """the first streams, and of n those that add something to them"""
    _, tables = pics.work()
    with pics.pool() as p:
        had, seeds = set(), []
        for seed, found in enumerate(p.map(things_of, range(1, n + 1), chunksize=8), 1):
            if seed <= FIRST or not found <= had:
                seeds.append(seed)
                had |= found
        bad = [r for r in p.map(random_one, seeds) if r[1]]
    if bad:
        raise SystemExit(bad)
    print(HEAD % (n, FIRST))
    print('fn orders_all(): i64 {')
    for seed in seeds:
        units, said, md5, _, clock, _, ended, less = drawn(seed, tables)
        h = b''.join(b'\0\0\1' + u for u in units).hex()
        for k in range(0, len(h), 100):
            print('    hx_add("%s");' % h[k:k + 100])
        sums = []
        for how in (said, ended, *less):
            when = what = 7
            for k, q in enumerate(how):
                for p in q:
                    when = ps.mix(ps.mix(when, k), p['poc'])
                    what = ps.mix(what, int.from_bytes(bytes.fromhex(md5[p['name'][1]])[:8], 'little'))
            sums.append((sum(map(len, how)), ps.signed(when), ps.signed(what)))
        print('    kat_order(%d, %d, %d, %d, %d, %d);' % (seed, *sums[0], *clock))
        print('    kat_ended(%d, %d, %d);' % sums[1])
        for tid, s in enumerate(sums[2:]):
            print('    kat_lower(%d, %d, %d, %d);' % (tid, *s))
    print('    return %d;   # how many\n}' % len(seeds))
    sps = dict(dpb=3, reorder=1, latency_plus1=0, bits=4, below=[])
    idr, above = (IDR_W_RADL, 0, 1, 0, [], 0), (TRAIL_R, 1, 1, 0, [0], 1)
    for name, what, order, width, inter in (
            ('skipped', 'a CRA picture, a RASL picture of P slices, which is not decoded, and a trailing picture, of two slices each',
             [(CRA, 3, 1, 0, [], 0), (RASL_R, 2, 1, 0, [3], 0), (TRAIL_R, 4, 1, 0, [], 0)], 32, {(1, 0), (1, 1)}),
            ('second', 'an IDR picture of two I slices, and a trailing picture of an I slice and a P slice',
             [(IDR_W_RADL, 0, 1, 0, [], 0), (TRAIL_R, 1, 1, 0, [0], 0)], 32, {(1, 1)}),
            ('plain', 'an IDR picture and a trailing picture of 16x16, under sets numbered 0, not cropped and without a clock',
             [(IDR_W_RADL, 0, 1, 0, [], 0), (TRAIL_R, 1, 1, 0, [0], 0)], 16, ()),
            ('layers', 'an IDR picture, one of sub-layer 1, a CRA picture of the same sequence, one of sub-layer 1; and a sequence of two',
             [idr, above, (CRA, 3, 1, 0, [], 0), (TRAIL_R, 4, 1, 0, [3], 1), idr, above], 16, ()),
            ('hidden', 'pictures 0, 9 which is not shown, a CRA picture 7 of the same sequence (7.4.2.2), its RASL picture 5, and 12',
             [(IDR_W_RADL, 0, 1, 0, [], 0), (TRAIL_R, 9, 0, 0, [0], 0), (CRA, 7, 1, 0, [9], 0), (RASL_R, 5, 1, 0, [7, 9], 0),
              (TRAIL_R, 12, 1, 0, [7], 0)], 16, ())):
        numbers = dict(sps, below=[(2, 0, 0)]) if name == 'layers' else dict(sps, bits=6) if name == 'hidden' else sps
        units = coded(random.Random(name), tables, numbers, order, width, inter, name in ('plain', 'layers', 'hidden'))[0]
        print('# %s\nfn orders_%s(): i64 {' % (what, name))
        h = b''.join(b'\0\0\1' + u for u in units).hex()
        for k in range(0, len(h), 100):
            print('    hx_add("%s");' % h[k:k + 100])
        print('    return %d;   # units\n}' % len(units))


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['suite'] and len(a) == 2:
        suite(int(a[1]))
        sys.exit(0)
    if a[:1] == ['random'] and len(a) == 3:
        sys.exit(0 if randoms(int(a[1]), int(a[2])) else 1)
    raise SystemExit(__doc__)
