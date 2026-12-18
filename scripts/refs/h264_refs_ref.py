#!/usr/bin/env python3
"""A spec-literal port of H.264's reference picture marking and P-slice list 0 for FRAMES — ITU-T H.264 (06/2026)
8.2.4.1 (picture numbers), 8.2.4.2.1 (the initial list of a P or SP slice in a frame), 8.2.4.3 (its modification),
8.2.5.1 / 8.2.5.3 / 8.2.5.4 (marking: the sliding window and the memory management control operations), 8.2.5.2
with 7.4.3's PrevRefFrameNum and Equation 7-26 (the gaps in frame_num) and 7.4.1.2.4 (the first slice of a picture).
Written from the spec text, not from drishti's src/h264_dpb.cyr: the known answer the conformance gate holds drishti's
lists to (scripts/conformance-h264.py, the `refs` section), while ffmpeg's own marking (its `-debug mmco` states)
holds this port's.

Input: drishti's syntax trace of a stream (programs/h264-conformance.cyr in TRACE mode writes it), whose header
elements the gate already holds to JM's and ffmpeg's readings. Output, one event per line, in the order the driver
traces its own:
    refs <short-term FrameNums, ascending> | <long-term LongTermFrameIdx:FrameNum, ascending>
        after each picture's marking (every picture)
    gaprefs <the same>         after each "non-existing" frame (8.2.5.2)
    list0 <entries>            for each P or SP slice: s<FrameNum>, l<LongTermFrameIdx>, - ("no reference picture")
    list0 / list1 <entries>    for each B slice (8.2.4.2.3, by PicOrderCnt, which this port derives itself, 8.2.1)
    off                        at the first slice of a field-capable SPS (frame_mbs_only_flag 0): frames only
    error <why>                a stream asking for what is not there; nothing follows
Usage: h264_refs_ref.py TRACE
"""
import sys

MMCO_ARGS = ('difference_of_pic_nums_minus1', 'long_term_pic_num', 'long_term_frame_idx',
             'max_long_term_frame_idx_plus1')


class Bad(Exception):
    pass


def units(path):
    """Each NAL unit of the trace: (nal_unit_type, [(name, value)] of its header elements, '# data' excluded on)."""
    out = []
    cur = None
    for line in open(path):
        if line.startswith('# nal '):
            cur = [int(line.split()[3]), [], True]
            out.append(cur)
            continue
        if cur is None:
            continue
        if line.startswith('# data') or line.startswith('# no-data'):
            cur[2] = False   # the slice data's elements follow: not header
            continue
        if line.startswith('#'):
            continue
        p = line.split()
        if cur[2] and len(p) == 3:
            cur[1].append((p[1], int(p[2])))
    return [(t, el) for t, el, _ in out]


def first(el, name, default=None):
    for n, v in el:
        if n == name:
            return v
    return default


class Slice:
    """The fields of slice_header() (7.3.3) the marking and the lists read, in syntax order."""

    def __init__(self, el):
        self.nal_ref_idc = first(el, 'nal_ref_idc')
        self.nal_unit_type = first(el, 'nal_unit_type')
        self.idr = self.nal_unit_type == 5
        self.slice_type = first(el, 'slice_type') % 5
        self.pps_id = first(el, 'pic_parameter_set_id')
        self.frame_num = first(el, 'frame_num')
        self.field_pic_flag = first(el, 'field_pic_flag', 0)
        self.bottom_field_flag = first(el, 'bottom_field_flag', 0)
        self.idr_pic_id = first(el, 'idr_pic_id', 0)
        self.pic_order_cnt_lsb = first(el, 'pic_order_cnt_lsb', 0)
        self.delta_pic_order_cnt_bottom = first(el, 'delta_pic_order_cnt_bottom', 0)
        d = [v for n, v in el if n == 'delta_pic_order_cnt']
        self.delta_pic_order_cnt = (d + [0, 0])[:2]
        self.override = first(el, 'num_ref_idx_active_override_flag', 0)
        self.l0_m1 = first(el, 'num_ref_idx_l0_active_minus1') if self.override else None
        self.l1_m1 = first(el, 'num_ref_idx_l1_active_minus1') if self.override else None
        self.long_term_reference_flag = first(el, 'long_term_reference_flag', 0)
        self.adaptive = first(el, 'adaptive_ref_pic_marking_mode_flag', 0)
        self.rplm = {0: [], 1: []}
        self.mmco = []
        ctx = None
        for n, v in el:
            if n == 'ref_pic_list_modification_flag_l0':
                ctx = 0
            elif n == 'ref_pic_list_modification_flag_l1':
                ctx = 1
            elif n == 'memory_management_control_operation':
                ctx = 'm'
                if v != 0:
                    self.mmco.append({'op': v})
            elif ctx in (0, 1) and n == 'modification_of_pic_nums_idc':
                if v != 3:
                    self.rplm[ctx].append([v, None])
            elif ctx in (0, 1) and n in ('abs_diff_pic_num_minus1', 'long_term_pic_num'):
                self.rplm[ctx][-1][1] = v
            elif ctx == 'm' and n in MMCO_ARGS:
                self.mmco[-1][n] = v
            else:
                ctx = None


def new_picture(prev, sh, sps):
    """7.4.1.2.4: sh begins a new primary coded picture after the slice prev."""
    if prev is None:
        return True
    if prev.frame_num != sh.frame_num or prev.pps_id != sh.pps_id:
        return True
    if prev.field_pic_flag != sh.field_pic_flag:
        return True
    if sh.field_pic_flag and prev.bottom_field_flag != sh.bottom_field_flag:
        return True
    if prev.nal_ref_idc != sh.nal_ref_idc and (prev.nal_ref_idc == 0 or sh.nal_ref_idc == 0):
        return True
    if sps['pic_order_cnt_type'] == 0:
        if prev.pic_order_cnt_lsb != sh.pic_order_cnt_lsb:
            return True
        if prev.delta_pic_order_cnt_bottom != sh.delta_pic_order_cnt_bottom:
            return True
    if sps['pic_order_cnt_type'] == 1 and prev.delta_pic_order_cnt != sh.delta_pic_order_cnt:
        return True
    if prev.idr != sh.idr:
        return True
    if sh.idr and prev.idr_pic_id != sh.idr_pic_id:
        return True
    return False


class Frame:
    def __init__(self, frame_num, nonexisting=False):
        self.poc = None                # PicOrderCnt( ) (8.2.1), None for a "non-existing" frame under type 0
        self.FrameNum = frame_num
        self.marking = 'short'         # "used for short-term reference" / "used for long-term reference" / None
        self.LongTermFrameIdx = None
        self.nonexisting = nonexisting


class Refs:
    def __init__(self):
        self.frames = []               # the reference frames (each "used for" short- or long-term reference)
        self.MaxLongTermFrameIdx = None   # "no long-term frame indices"
        self.PrevRefFrameNum = 0
        self.have_prev = False
        self.sps = None
        self.events = []
        # 8.2.1's state: prevPicOrderCntMsb / Lsb (type 0, of the previous reference picture), prevFrameNumOffset and
        # prevFrameNum (types 1 and 2, of the previous picture), and the current picture's values
        self.prevMsb = 0
        self.prevLsb = 0
        self.prevFrameNumOffset = 0
        self.prevFrameNum = 0
        self.cur = None

    # ---- 8.2.1 for a frame ----
    def order_count(self, frame_num, nal_ref_idc, idr, lsb, dbottom, d0, d1):
        """( TopFieldOrderCnt, BottomFieldOrderCnt, PicOrderCntMsb, FrameNumOffset ) of a frame."""
        sps = self.sps
        t = sps['pic_order_cnt_type']
        if t == 0:   # 8.2.1.1
            pMsb, pLsb = (0, 0) if idr else (self.prevMsb, self.prevLsb)
            MaxLsb = 1 << (sps['log2_max_pic_order_cnt_lsb_minus4'] + 4)
            if lsb < pLsb and pLsb - lsb >= MaxLsb // 2:
                msb = pMsb + MaxLsb                                           # (8-3)
            elif lsb > pLsb and lsb - pLsb > MaxLsb // 2:
                msb = pMsb - MaxLsb
            else:
                msb = pMsb
            top = msb + lsb                                                   # (8-4)
            return top, top + dbottom, msb, 0                                 # (8-5)
        if idr:
            fno = 0
        elif self.prevFrameNum > frame_num:
            fno = self.prevFrameNumOffset + self.MaxFrameNum                  # (8-6), (8-11)
        else:
            fno = self.prevFrameNumOffset
        if t == 1:   # 8.2.1.2
            cyc = sps['offset_for_ref_frame']
            absFrameNum = fno + frame_num if len(cyc) else 0                  # (8-7)
            if nal_ref_idc == 0 and absFrameNum > 0:
                absFrameNum -= 1
            if absFrameNum > 0:
                cnt = (absFrameNum - 1) // len(cyc)                           # (8-8)
                inCycle = (absFrameNum - 1) % len(cyc)
                expected = cnt * sum(cyc) + sum(cyc[:inCycle + 1])            # (8-9), (8-10)
            else:
                expected = 0
            if nal_ref_idc == 0:
                expected += sps['offset_for_non_ref_pic']
            top = expected + d0
            return top, top + sps['offset_for_top_to_bottom_field'] + d1, 0, fno
        # 8.2.1.3
        if idr:
            temp = 0
        elif nal_ref_idc == 0:
            temp = 2 * (fno + frame_num) - 1                                  # (8-12)
        else:
            temp = 2 * (fno + frame_num)
        return temp, temp, 0, fno

    def after_picture(self, frame_num, ref, has5, top, bot, msb, lsb, fno):
        """The "previous picture" state 8.2.1 reads, after each picture (a "non-existing" frame too)."""
        if has5:
            temp = min(top, bot)                                              # 8.2.1, after an mmco 5
            top, bot = top - temp, bot - temp
        self.prevFrameNumOffset = 0 if has5 else fno
        self.prevFrameNum = 0 if has5 else frame_num
        if ref and self.sps['pic_order_cnt_type'] == 0:
            self.prevMsb, self.prevLsb = (0, top) if has5 else (msb, lsb)
        return min(top, bot)

    # ---- 8.2.4.1 ----
    def FrameNumWrap(self, f, frame_num):
        if f.FrameNum > frame_num:     # (8-27)
            return f.FrameNum - self.MaxFrameNum
        return f.FrameNum

    def short(self):
        return [f for f in self.frames if f.marking == 'short']

    def long(self):
        return [f for f in self.frames if f.marking == 'long']

    def unmark(self, f):
        f.marking = None
        self.frames.remove(f)

    def trace(self, kind='refs'):
        s = sorted(f.FrameNum for f in self.short())
        lg = sorted((f.LongTermFrameIdx, f.FrameNum) for f in self.long())
        self.events.append('%s %s | %s' % (kind, ' '.join(map(str, s)), ' '.join('%d:%d' % x for x in lg)))

    # ---- 8.2.5.3 ----
    def sliding_window(self, frame_num):
        numShortTerm = len(self.short())
        numLongTerm = len(self.long())
        if numShortTerm + numLongTerm == max(self.sps['max_num_ref_frames'], 1):
            if numShortTerm == 0:
                raise Bad('the sliding window with no short-term frame')
            f = min(self.short(), key=lambda g: self.FrameNumWrap(g, frame_num))
            self.unmark(f)

    # ---- 8.2.5.4 ----
    def mmco(self, sh, cur):
        CurrPicNum = sh.frame_num      # a frame: CurrPicNum = frame_num
        cur_long = False
        for op in sh.mmco:
            o = op['op']
            if o in (1, 3):
                picNumX = CurrPicNum - (op['difference_of_pic_nums_minus1'] + 1)   # (8-39)
                xs = [f for f in self.short() if self.FrameNumWrap(f, sh.frame_num) == picNumX]
                if not xs:
                    raise Bad('mmco %d names no short-term frame (picNumX %d)' % (o, picNumX))
                x = xs[0]
            if o == 1:   # 8.2.5.4.1
                self.unmark(x)
            elif o == 2:   # 8.2.5.4.2
                xs = [f for f in self.long() if f.LongTermFrameIdx == op['long_term_pic_num']]
                if not xs:
                    raise Bad('mmco 2 names no long-term frame')
                self.unmark(xs[0])
            elif o == 3:   # 8.2.5.4.3
                if x.nonexisting:
                    raise Bad('mmco 3 names a "non-existing" frame')
                idx = op['long_term_frame_idx']
                if self.MaxLongTermFrameIdx is None or idx > self.MaxLongTermFrameIdx:
                    raise Bad('long_term_frame_idx past MaxLongTermFrameIdx')
                for f in list(self.long()):
                    if f.LongTermFrameIdx == idx:
                        self.unmark(f)
                x.marking = 'long'
                x.LongTermFrameIdx = idx
            elif o == 4:   # 8.2.5.4.4
                for f in list(self.long()):
                    if f.LongTermFrameIdx > op['max_long_term_frame_idx_plus1'] - 1:
                        self.unmark(f)
                if op['max_long_term_frame_idx_plus1'] == 0:
                    self.MaxLongTermFrameIdx = None
                else:
                    self.MaxLongTermFrameIdx = op['max_long_term_frame_idx_plus1'] - 1
            elif o == 5:   # 8.2.5.4.5
                for f in list(self.frames):
                    self.unmark(f)
                self.MaxLongTermFrameIdx = None
            elif o == 6:   # 8.2.5.4.6
                idx = op['long_term_frame_idx']
                if self.MaxLongTermFrameIdx is None or idx > self.MaxLongTermFrameIdx:
                    raise Bad('long_term_frame_idx past MaxLongTermFrameIdx')
                for f in list(self.long()):
                    if f.LongTermFrameIdx == idx:
                        self.unmark(f)
                cur.marking = 'long'
                cur.LongTermFrameIdx = idx
                cur_long = True
        return cur_long

    # ---- 8.2.5.1 for the picture whose slice is sh ----
    def finish(self, sh):
        top, bot, msb, fno = self.cur
        has5 = any(op['op'] == 5 for op in sh.mmco)
        poc = self.after_picture(sh.frame_num, sh.nal_ref_idc != 0, has5, top, bot, msb, sh.pic_order_cnt_lsb, fno)
        if sh.nal_ref_idc != 0:
            cur = Frame(sh.frame_num)
            cur.poc = poc
            if sh.idr:
                for f in list(self.frames):
                    self.unmark(f)
                if sh.long_term_reference_flag:
                    cur.marking = 'long'
                    cur.LongTermFrameIdx = 0
                    self.MaxLongTermFrameIdx = 0
                else:
                    self.MaxLongTermFrameIdx = None
            else:
                if sh.adaptive:
                    self.mmco(sh, cur)
                else:
                    self.sliding_window(sh.frame_num)
            has5 = any(op['op'] == 5 for op in sh.mmco)
            if has5:
                cur.FrameNum = 0   # 7.4.3: inferred frame_num 0 after the mmco 5
            self.frames.append(cur)
            if len(self.frames) > max(self.sps['max_num_ref_frames'], 1):
                raise Bad('more reference frames than max_num_ref_frames')
            self.PrevRefFrameNum = 0 if (sh.idr or has5) else sh.frame_num
        self.have_prev = True
        self.trace()

    # ---- 8.2.5.2 before the picture whose first slice is sh, then its order count (8.2.1) ----
    def begin(self, sh):
        self.gaps(sh)
        self.cur = self.order_count(sh.frame_num, sh.nal_ref_idc, sh.idr, sh.pic_order_cnt_lsb,
                                    sh.delta_pic_order_cnt_bottom, sh.delta_pic_order_cnt[0], sh.delta_pic_order_cnt[1])

    def gaps(self, sh):
        if sh.idr or not self.have_prev:
            return
        if sh.frame_num == self.PrevRefFrameNum or sh.frame_num == (self.PrevRefFrameNum + 1) % self.MaxFrameNum:
            return
        if not self.sps['gaps_in_frame_num_value_allowed_flag']:
            raise Bad('a gap in frame_num without gaps_in_frame_num_value_allowed_flag')
        UnusedShortTermFrameNum = (self.PrevRefFrameNum + 1) % self.MaxFrameNum   # (7-26)
        while UnusedShortTermFrameNum != sh.frame_num:
            self.sliding_window(UnusedShortTermFrameNum)
            g = Frame(UnusedShortTermFrameNum, nonexisting=True)
            if self.sps['pic_order_cnt_type'] != 0:
                # 8.2.5.2: its order count by 8.2.1, nal_ref_idc not 0, delta_pic_order_cnt[ 0 / 1 ] inferred 0
                top, bot, msb, fno = self.order_count(UnusedShortTermFrameNum, 1, False, 0, 0, 0, 0)
                g.poc = self.after_picture(UnusedShortTermFrameNum, True, False, top, bot, msb, 0, fno)
            self.frames.append(g)
            self.PrevRefFrameNum = UnusedShortTermFrameNum
            self.trace('gaprefs')
            UnusedShortTermFrameNum = (UnusedShortTermFrameNum + 1) % self.MaxFrameNum

    # ---- 8.2.4.2.1 and 8.2.4.3 for a P or SP slice ----
    def list0(self, sh, num_ref_idx_l0_active_minus1):
        if not [f for f in self.frames if not f.nonexisting]:
            raise Bad('a P slice with no reference frame')
        PicNum = lambda f: self.FrameNumWrap(f, sh.frame_num)                 # (8-28)
        LongTermPicNum = lambda f: f.LongTermFrameIdx                          # (8-29)
        init = sorted(self.short(), key=PicNum, reverse=True) + sorted(self.long(), key=LongTermPicNum)
        self.events.append('list0 ' + ' '.join(self.modify(sh, 0, init, num_ref_idx_l0_active_minus1 + 1)))

    # ---- 8.2.4.3, list X of n entries from the initial list `init` ----
    def modify(self, sh, X, init, n):
        PicNum = lambda f: self.FrameNumWrap(f, sh.frame_num)                 # (8-28)
        LongTermPicNum = lambda f: f.LongTermFrameIdx                          # (8-29)
        L = (init + [None] * n)[:n] + [None]   # one longer while modifying (8.2.4.3.1 NOTE 2)
        MaxPicNum = self.MaxFrameNum
        CurrPicNum = sh.frame_num
        refIdxLX = 0
        picNumLXPred = CurrPicNum
        for idc, v in sh.rplm[X]:
            if idc in (0, 1):
                if idc == 0:
                    picNumLXNoWrap = picNumLXPred - (v + 1)                    # (8-34)
                    if picNumLXNoWrap < 0:
                        picNumLXNoWrap += MaxPicNum
                else:
                    picNumLXNoWrap = picNumLXPred + (v + 1)                    # (8-35)
                    if picNumLXNoWrap >= MaxPicNum:
                        picNumLXNoWrap -= MaxPicNum
                picNumLXPred = picNumLXNoWrap
                picNumLX = picNumLXNoWrap - MaxPicNum if picNumLXNoWrap > CurrPicNum else picNumLXNoWrap   # (8-36)
                xs = [f for f in self.short() if PicNum(f) == picNumLX and not f.nonexisting]
                if not xs:
                    raise Bad('a modification names no short-term frame (picNumL%d %d)' % (X, picNumLX))
                pic = xs[0]
                F = lambda e: PicNum(e) if (e is not None and e.marking == 'short') else MaxPicNum
                target = picNumLX
            else:
                xs = [f for f in self.long() if LongTermPicNum(f) == v]
                if not xs:
                    raise Bad('a modification names no long-term frame')
                pic = xs[0]
                MaxLT = -1 if self.MaxLongTermFrameIdx is None else self.MaxLongTermFrameIdx
                F = lambda e: LongTermPicNum(e) if (e is not None and e.marking == 'long') else 2 * (MaxLT + 1)
                target = v
            for cIdx in range(n, refIdxLX, -1):                               # (8-37) / (8-38)
                L[cIdx] = L[cIdx - 1]
            L[refIdxLX] = pic
            refIdxLX += 1
            nIdx = refIdxLX
            for cIdx in range(refIdxLX, n + 1):
                if F(L[cIdx]) != target:
                    L[nIdx] = L[cIdx]
                    nIdx += 1
        words = []
        for e in L[:n]:
            if e is None:
                words.append('-')
            elif e.marking == 'long':
                words.append('l%d' % e.LongTermFrameIdx)
            else:
                words.append('s%d' % e.FrameNum)
        return words

    # ---- 8.2.4.2.3 and 8.2.4.3 for a B slice ----
    def lists_b(self, sh, n0, n1):
        if not [f for f in self.frames if not f.nonexisting]:
            raise Bad('a B slice with no reference frame')
        cur = min(self.cur[0], self.cur[1])                                  # PicOrderCnt( CurrPic )
        type0 = self.sps['pic_order_cnt_type'] == 0
        st = [f for f in self.short() if not (type0 and f.nonexisting)]
        poc = lambda f: f.poc
        L0 = sorted([f for f in st if f.poc < cur], key=poc, reverse=True) + \
            sorted([f for f in st if f.poc >= cur], key=poc)
        L1 = sorted([f for f in st if f.poc > cur], key=poc) + \
            sorted([f for f in st if f.poc <= cur], key=poc, reverse=True)
        lt = sorted(self.long(), key=lambda f: f.LongTermFrameIdx)
        L0 += lt
        L1 += lt
        if len(L1) > 1 and L1 == L0:
            L1[0], L1[1] = L1[1], L1[0]
        self.events.append('list0 ' + ' '.join(self.modify(sh, 0, L0, n0)))
        self.events.append('list1 ' + ' '.join(self.modify(sh, 1, L1, n1)))


def run(path):
    r = Refs()
    spss = {}
    ppss = {}
    prev = None
    try:
        for t, el in units(path):
            if t == 7:
                sid = first(el, 'seq_parameter_set_id')
                spss[sid] = {n: first(el, n, 0) for n in ('log2_max_frame_num_minus4', 'pic_order_cnt_type',
                                                          'max_num_ref_frames', 'gaps_in_frame_num_value_allowed_flag',
                                                          'frame_mbs_only_flag', 'log2_max_pic_order_cnt_lsb_minus4',
                                                          'offset_for_non_ref_pic',
                                                          'offset_for_top_to_bottom_field')}
                spss[sid]['offset_for_ref_frame'] = [v for n, v in el if n == 'offset_for_ref_frame']
            elif t == 8:
                ppss[first(el, 'pic_parameter_set_id')] = (first(el, 'seq_parameter_set_id'),
                                                           first(el, 'num_ref_idx_l0_default_active_minus1'),
                                                           first(el, 'num_ref_idx_l1_default_active_minus1'))
            elif t in (1, 5):
                if first(el, 'slice_type') is None:
                    continue   # a header drishti could not read whole
                sh = Slice(el)
                sid, l0_default, l1_default = ppss[sh.pps_id]
                sps = spss[sid]
                if not sps['frame_mbs_only_flag']:
                    r.events.append('off')
                    return r.events
                if new_picture(prev, sh, sps):
                    if prev is not None:
                        r.finish(prev)
                    r.sps = sps
                    r.MaxFrameNum = 1 << (sps['log2_max_frame_num_minus4'] + 4)
                    r.begin(sh)
                if sh.slice_type in (0, 3):
                    r.list0(sh, sh.l0_m1 if sh.override else l0_default)
                if sh.slice_type == 1:
                    r.lists_b(sh, (sh.l0_m1 if sh.override else l0_default) + 1,
                              (sh.l1_m1 if sh.override else l1_default) + 1)
                prev = sh
        if prev is not None:
            r.finish(prev)
    except Bad as e:
        r.events.append('error ' + str(e))
    return r.events


if __name__ == '__main__':
    for ev in run(sys.argv[1]):
        print(ev)
