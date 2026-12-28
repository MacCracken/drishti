#!/usr/bin/env -S python3 -I
"""Known answers for src/h265_slice.cyr (tests/h265_slice.tcyr), from outside drishti: slice segment headers of the
conformance streams that between them hold every element, and every value of every flag, that any slice of the 147 streams
holds. The elements are ffmpeg's reading (its trace_headers, as scripts/conformance-h265.py takes it); what the standard
derives from them is written out here from its text (V11, 01/2026): the reference picture sets (7.4.8), the long-term
pictures (7-52), NumPicTotalCurr (7-57), SliceQpY (7-54), MaxNumMergeCand (7-53), the weights and offsets (7.4.7.3) and
what is inferred for an element that is not sent (7.4.7.1). Nothing here comes from drishti's sources.

  h265_slice_ref.py real    the tables of test_real_slices( )
  h265_slice_ref.py seeds   the first units of twelve streams, each slice cut a few bytes behind its header: the seeds of
                            H.265's streams in tests/families/fuzz.cyr (tests/h265.fcyr)
"""
import importlib.util
import multiprocessing
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def load(name, path):
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
    m = importlib.util.module_from_spec(sp)
    sys.modules[name] = m
    sp.loader.exec_module(m)
    return m


ps = load('h265_ps_ref', 'scripts/refs/h265_ps_ref.py')
gate = ps.gate()
B, P, I = 0, 1, 2   # Table 7-7


class Unit:
    """a unit's elements in order"""

    def __init__(self, elements):
        self.e = [(n, v) for _, n, v in elements]
        self.first = {}
        for n, v in self.e:
            self.first.setdefault(n, v)

    def get(self, name, absent=0):
        return self.first.get(name, absent)

    def all(self, name):
        return [v for n, v in self.e if n == name]


def st_ref_pic_set(e, i, idx, num, sets):
    """the set whose elements begin at e[i]: ((S0 deltas, used, S1 deltas, used), where they end) (7.3.7, 7.4.8)"""
    def take(name):
        nonlocal i
        assert e[i][0] == name, (e[i], name)
        i += 1
        return e[i - 1][1]
    if idx and take('inter_ref_pic_set_prediction_flag'):
        back = take('delta_idx_minus1') + 1 if idx == num else 1
        sign = take('delta_rps_sign')
        delta = (1 - 2 * sign) * (take('abs_delta_rps_minus1') + 1)
        ref = sets[idx - back]
        used, use = [], []
        for _ in range(len(ref[0]) + len(ref[2]) + 1):
            used.append(take('used_by_curr_pic_flag'))
            use.append(1 if used[-1] else take('use_delta_flag'))
        return ps.derive_predicted(ref, delta, used, use), i
    neg, pos = take('num_negative_pics'), take('num_positive_pics')
    out = ([], [], [], [])
    for n, side, sign, name in ((neg, 0, -1, 's0'), (pos, 2, 1, 's1')):
        d = 0
        for _ in range(n):
            d += sign * (take('delta_poc_%s_minus1' % name) + 1)
            out[side].append(d)
            out[side + 1].append(take('used_by_curr_pic_%s_flag' % name))
    return out, i


def sps_sets(sps):
    sets = []
    num = sps.get('num_short_term_ref_pic_sets')
    i = [n for n, _ in sps.e].index('num_short_term_ref_pic_sets') + 1
    for k in range(num):
        s, i = st_ref_pic_set(sps.e, i, k, num, sets)
        sets.append(s)
    return sets


def clip3(lo, hi, x):
    return max(lo, min(hi, x))


def weights(sh, x, refs, dy, dc):
    """[(LumaWeightLX, luma_offset_lX, ChromaWeightLX and ChromaOffsetLX of Cb, of Cr)] of list x"""
    names = ('delta_luma_weight_l%d' % x, 'luma_offset_l%d' % x, 'delta_chroma_weight_l%d' % x, 'delta_chroma_offset_l%d' % x)
    it = iter([v for n, v in sh.e if n in names])
    luma, chroma = sh.all('luma_weight_l%d_flag' % x), sh.all('chroma_weight_l%d_flag' % x)
    assert len(luma) == len(chroma) == refs
    out = []
    for i in range(refs):
        w = [1 << dy, 0, 1 << dc, 0, 1 << dc, 0]
        if luma[i]:
            w[0] += next(it)
            w[1] = next(it)
        if chroma[i]:
            for j in (2, 4):
                w[j] += next(it)
                w[j + 1] = clip3(-128, 127, (128 + next(it)) - ((128 * w[j]) >> dc))   # (7-58)
        out += w
    return out


def short_term(sh, sps, sets):
    """(the picture's short-term set, CurrRpsIdx) (7.4.7.1)"""
    names = [n for n, _ in sh.e]
    if 'short_term_ref_pic_set_sps_flag' not in names:   # an IDR picture
        return ([], [], [], []), 0
    if sh.get('short_term_ref_pic_set_sps_flag'):
        idx = sh.get('short_term_ref_pic_set_idx')
        return sets[idx], idx
    idx = len(sets)
    return st_ref_pic_set(sh.e, names.index('short_term_ref_pic_set_sps_flag') + 1, idx, idx, sets)[0], idx


def long_term(sh, sps):
    """[(PocLsbLt, UsedByCurrPicLt, delta_poc_msb_present_flag, DeltaPocMsbCycleLt)] (7.4.7.1)"""
    lt_sps, lt_own = sh.get('num_long_term_sps'), sh.get('num_long_term_pics')
    lt = []
    it = iter([(n, v) for n, v in sh.e if n in ('lt_idx_sps', 'poc_lsb_lt', 'used_by_curr_pic_lt_flag',
                                                'delta_poc_msb_present_flag', 'delta_poc_msb_cycle_lt')])
    for i in range(lt_sps + lt_own):
        if i < lt_sps:
            k = next(it)[1] if sps.get('num_long_term_ref_pics_sps') > 1 else 0
            poc, used = sps.all('lt_ref_pic_poc_lsb_sps')[k], sps.all('used_by_curr_pic_lt_sps_flag')[k]
        else:
            poc, used = next(it)[1], next(it)[1]
        there = next(it)[1]
        cycle = next(it)[1] if there else 0
        if i not in (0, lt_sps):
            cycle += lt[-1][3]
        lt.append((poc, used, there, cycle))
    return lt


def derived(sh, sps, pps):
    """what 7.4.7 makes of an independent segment's header, in the order of slice_values( ) in the suite"""
    t = sh.get('slice_type')
    b, inter = t == B, t != I
    rps, idx = short_term(sh, sps, sps_sets(sps))
    lt = long_term(sh, sps)
    names = [n for n, _ in sh.e]
    total = sum(rps[1]) + sum(rps[3]) + sum(x[1] for x in lt)
    r0 = sh.get('num_ref_idx_l0_active_minus1', pps.get('num_ref_idx_l0_default_active_minus1')) + 1 if inter else 0
    r1 = sh.get('num_ref_idx_l1_active_minus1', pps.get('num_ref_idx_l1_default_active_minus1')) + 1 if b else 0
    dbf_off = sh.get('slice_deblocking_filter_disabled_flag', pps.get('pps_deblocking_filter_disabled_flag'))
    v = [t, sh.get('pic_output_flag', 1), sh.get('slice_pic_order_cnt_lsb'), idx, len(rps[0]), len(rps[2])]
    for d, u in list(zip(rps[0], rps[1])) + list(zip(rps[2], rps[3])):
        v += [d, u]
    v += [len(lt)] + [x for e in lt for x in e]
    v += [sh.get('slice_temporal_mvp_enabled_flag'), sh.get('slice_sao_luma_flag'), sh.get('slice_sao_chroma_flag'), r0, r1]
    for x in '01':
        entries = sh.all('list_entry_l' + x)
        v += [sh.get('ref_pic_list_modification_flag_l' + x)] + entries
    v += [sh.get('mvd_l1_zero_flag'), sh.get('cabac_init_flag'), sh.get('collocated_from_l0_flag', 1),
          sh.get('collocated_ref_idx'), 5 - sh.get('five_minus_max_num_merge_cand') if inter else 0]
    v += [26 + pps.get('init_qp_minus26') + sh.get('slice_qp_delta'), sh.get('slice_cb_qp_offset'), sh.get('slice_cr_qp_offset')]
    v += [dbf_off, sh.get('slice_beta_offset_div2', pps.get('pps_beta_offset_div2')),
          sh.get('slice_tc_offset_div2', pps.get('pps_tc_offset_div2'))]
    v += [sh.get('slice_loop_filter_across_slices_enabled_flag', pps.get('pps_loop_filter_across_slices_enabled_flag')), total]
    if 'luma_log2_weight_denom' in names:
        dy = sh.get('luma_log2_weight_denom')
        dc = dy + sh.get('delta_chroma_log2_weight_denom')
        v += [1, dy, dc] + weights(sh, 0, r0, dy, dc) + (weights(sh, 1, r1, dy, dc) if b else [])
    else:
        v += [0]
    return v


def features(sh, slice_, v, t):
    f = {n for n, _ in sh.e} | {(n, x) for n, x in sh.e if n.endswith('_flag')} | {('type', slice_.get('slice_type'))}
    f |= {('unit', t)} | {('repeated', n) for n, _ in sh.e if len(sh.all(n)) > 1}
    f |= {(n, x < 0) for n, x in sh.e if x < 0}
    f |= {('lt', len(sh.all('poc_lsb_lt')) > 1, len(sh.all('lt_idx_sps')) > 1, len(sh.all('delta_poc_msb_cycle_lt')) > 1)}
    return f


def cases_of(v):
    """the segments of a stream that hold all its features: [(features, name, SPS, PPS, the segments it
    builds on: its picture's first and its slice's own, segment, ...)]"""
    if v.name in gate.FF_SORTED or v.name in gate.FF_SETS_ONLY:
        return []
    stream, why = v.stream()
    if stream is None:
        raise SystemExit(why)
    path = os.path.join(gate.WORK, 'slices-' + v.name)
    with open(path, 'wb') as f:
        f.write(stream)
    theirs = gate.ff_units(path)
    os.remove(path)
    raw = [u.rstrip(b'\0') for u in stream.split(b'\0\0\1')[1:]]
    raw = [u for u in raw if gate.kind((u[0] >> 1) & 63)]
    assert len(raw) == len(theirs), (v.name, len(raw), len(theirs))
    spss, ppss, now, slice_, first, own_first, have, out = {}, {}, None, None, None, None, set(), []
    for u, (k, e) in zip(raw, theirs):
        if k in ('VPS', 'SEI'):
            continue
        t, tid = (u[0] >> 1) & 63, (u[1] & 7) - 1
        head = u[2:] if k != 'slice' else u[2:2 + 4 * (e[-1][0] // 8 + 8)]   # (enough, whatever is taken out of it)
        rbsp = re.sub(b'\0\0\3', b'\0\0', head)
        el = gate.positioned(e)
        x = Unit(el)
        if k == 'SPS':
            spss[x.get('sps_seq_parameter_set_id')] = (rbsp, x)
            continue
        if k == 'PPS':
            ppss[x.get('pps_pic_parameter_set_id')] = (rbsp, x)
            continue
        one = [q for q in e if q[1] == 'alignment_bit_equal_to_one'][-1][0]
        data = (one + 8) // 8 - 2
        if x.get('first_slice_segment_in_pic_flag'):
            pps = ppss[x.get('slice_pic_parameter_set_id')]
            now = (spss[pps[1].get('pps_seq_parameter_set_id')], pps)
            first = None
        if not x.get('dependent_slice_segment_flag'):
            slice_ = (x, derived(x, now[0][1], now[1][1]), x.get('slice_segment_address'))
        f = features(x, slice_[0], slice_[1], t)
        me = (t, tid, rbsp[:data + 1])
        if not f <= have:
            have |= f
            own = [x.get('slice_segment_address'), slice_[2], x.get('num_entry_point_offsets'), data]
            before = [] if first is None else [first] + ([own_first] if x.get('dependent_slice_segment_flag')
                                                         and own_first != first else [])
            out.append((f, v.name, now[0][0], now[1][0], before, me, ps.text_sum(el), own + slice_[1]))
        first = first or me
        if not x.get('dependent_slice_segment_flag'):
            own_first = me
    return out


def real():
    os.makedirs(gate.WORK, exist_ok=True)
    with multiprocessing.Pool(8) as pool:
        found = [c for cs in pool.imap(cases_of, gate.manifest()) for c in cs]
    want = set().union(*(c[0] for c in found))
    out = []
    while want:
        c = max(found, key=lambda c: (len(c[0] & want), -len(c[2]) - len(c[3]) - len(c[5][2])))
        want -= c[0]
        out.append(c)

    def hexed(b):
        print('    hx_begin();')
        h = b.hex()
        for i in range(0, len(h), 100):
            print('    hx_add("%s");' % h[i:i + 100])
    for _, name, sps, pps, before, me, text, values in out:
        print('    # %s' % name)
        for b, call in ((sps, 'kat_sps()'), (pps, 'kat_pps()')):
            hexed(b)
            print('    %s;' % call)
        for b in before:
            hexed(b[2])
            print('    kat_before(%d, %d);' % b[:2])
        hexed(me[2])
        x = 7
        for q in values:
            x = ps.mix(x, q)
        print('    kat_slice(%d, %d, %d, %d);' % (me[0], me[1], text, ps.signed(x)))
    print('%d slices' % len(out), file=sys.stderr)


# streams that between them have every unit type, dependent slices, entry points, uneven tiles, long-term pictures, weights, lists,
# leading pictures, an end of sequence, HRD parameters and scaling lists: their first so many units
SEEDS = {'NUT_A_ericsson_5': 30, 'RAP_B_Bossen_2': 24, 'ENTP_A_QUALCOMM_1': 12, 'LTRPSPS_A_Qualcomm_1': 20, 'WP_B_Toshiba_3': 14,
         'PPS_A_qualcomm_7': 14, 'RPS_E_qualcomm_5': 20, 'HRD_A_Fujitsu_3': 14, 'DSLICE_A_HHI_5': 10, 'CAINIT_A_SHARP_4': 12, 'TILES_B_Cisco_1': 10, 'RPS_D_ericsson_6': 24}


def seeds():
    os.makedirs(gate.WORK, exist_ok=True)
    for v in gate.manifest():
        if v.name not in SEEDS:
            continue
        stream, why = v.stream()
        if stream is None:
            raise SystemExit(why)
        path = os.path.join(gate.WORK, 'seeds-' + v.name)
        with open(path, 'wb') as f:
            f.write(stream)
        heads = iter([e for k, e in gate.ff_units(path) if k == 'slice'])
        os.remove(path)
        out = b''
        for u in gate.raw_units(stream)[:SEEDS[v.name]]:
            if gate.kind((u[0] >> 1) & 63) == 'slice':
                one = [e for e in next(heads) if e[1] == 'alignment_bit_equal_to_one'][-1][0]
                want, zeros, i = (one + 8) // 8 + 3, 0, 0   # bytes, the prevention bytes not counted
                while want and i < len(u):
                    escape = zeros >= 2 and u[i] == 3
                    zeros = zeros + 1 if u[i] == 0 else 0
                    want -= not escape
                    i += 1
                u = u[:i] + b'\x80'
            out += b'\0\0\1' + u
        print('    # %s: its first %d units' % (v.name, SEEDS[v.name]))
        h = out.hex()
        for i in range(0, len(h), 96):
            print('    fam_hex_part("%s");' % h[i:i + 96])
        print('    fam_hex_done(FAM_H265_AB);')


if __name__ == '__main__':
    if sys.argv[1:] == ['real']:
        real()
    elif sys.argv[1:] == ['seeds']:
        seeds()
    else:
        raise SystemExit(__doc__)
