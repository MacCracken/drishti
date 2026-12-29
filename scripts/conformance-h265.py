#!/usr/bin/env -S python3 -I
"""drishti H.265 conformance gate (0.10.0): H.265 streams drishti did NOT produce, judged by decoders drishti had no
hand in: HM, the reference decoder (scripts/refs/h265_hm.py builds it in ref/), and ffmpeg.

The streams are the 147 of the JCT-VC folder HEVC_v1 (ITU-T H.265.1, version 1), every one in drishti's scope:
tests/h265/hevc_v1.tsv pins each zip, names the stream in it and the MD5 of its pictures. And the 170 of the later versions' folders, RExt, SCC, MV-HEVC, SHVC
and 3D-HEVC: tests/h265/beyond.tsv says of each why drishti refuses it, or that it does not (scripts/h265-manifest.py
made both, and says what each column is).

SECTIONS:
  hm       every stream: each header element drishti reads (its trace, src/trace.cyr) against HM's own reading: the
           same units, and in each the same elements in the same order, names, values and lengths in bits (but the last
           of a parameter set, whose length nothing of drishti's says).
  ff       every stream: the same against ffmpeg's trace_headers (its CBS parser), a second reading independent of HM,
           which also gives each element's bit position in its unit, to the alignment bit a slice's data begin behind.
  refs     every stream: each picture's order count, which pictures are marked as references and which it refers to, and
           each slice's two lists (8.3.1, 8.3.2, 8.3.4), against a port of those clauses (scripts/refs/h265_refs_ref.py)
           over HM's reading of the headers; and the port against HM's own log: the pictures it decodes, in order, with
           their counts, sub-layers and lists. (No outside reader says which pictures are marked: the marks rest on the
           port, and show in HM's log where a later picture refers to one.)
  data     every stream: the data of each slice segment (0.10.1; P and B slices 0.10.3) against HM's: every bin with the
           arithmetic decoder's range before and after it (one build of the driver has them traced), and out of the build
           a decoder in use has what they come to, every SAO parameter that is sent, transform unit, level, prediction
           mode, QpY and PCM sample, prediction unit, vector difference, reference index and motion vector
           (tests/h265/words.cyr); and the data end where the slice segment does. Both sides give a segment's words by
           their number and a sum over them (HM_SUMS); where one differs they are asked for the words. (What a CTB takes
           from another's SAO is not in HM's trace: tests/h265_cu.tcyr holds it to the other's.)
  random   the same over 400 random streams of small pictures, ten a case, for what the suite's do not have: made by a port
           of the slice data's syntax (scripts/refs/h265_data_ref.py) that says itself what they hold, and so does HM. One
           case more counts the streams the others judge: 400 different ones, with as many things between them as when the
           figure was written down, no more and no less.
  pictures every stream: each of its pictures (0.10.2; P and B slices 0.10.3; programs/h265-pictures.cyr) against HM's, by the MD5 of each component, in the three states a picture goes through: as constructed, after
           the deblocking filter, after the sample adaptive offset; and no unit fails.
  drawn    the same over 400 random pictures, ten a case, by the port of clause 8 (scripts/refs/h265_pic_ref.py), whose
           pictures they must be as well: with scaling lists, deblocking offsets and slices' own chroma QPs, tiles,
           wavefronts and slices that filters cross or do not; and through the streaming decoder, to HM's file. One case more
           counts them as well.
  decode   every stream through the streaming decoder (0.10.2; src/h265_dec.cyr, programs/h265-decode.cyr): it comes out
           whole, to the published MD5 of all its pictures in output order; and once more with each picture held to the hash the
           stream has of it (0.10.5), as many as HM finds right; and by a decoder made in memory full of garbage, what it
           frees poisoned, to the same pictures; behind a reset without a byte more of memory, all of it within ADR 0002's bound.
  layers   every stream whose pictures are of several temporal sub-layers, the later versions' base layers among them, decoded up
           to each but its highest (0.10.4; h265_decoder_set_highest_tid): what comes out is HM's file for the same choice, and
           fewer pictures than of the whole.
  order    400 random streams of small pictures of I slices, twenty a case, most of which are decoded in another order than
           they are shown in (scripts/refs/h265_out_ref.py): what the streaming decoder puts out is HM's file, picture for
           picture, and so for each lower choice of the highest sub-layer. One case more counts them.
  moves    400 random streams of small pictures of I, P and B slices (0.10.3), twenty a case, by a port of the standard's
           inter prediction (scripts/refs/h265_inter_ref.py): data, pictures and the streaming decoder's file as above, to
           HM's and to the port's: with long-term pictures, lists changed and to 15 entries, weights, vectors to the ends of
           their range, constrained intra prediction, tiles, wavefronts, 8 to 10 bits. One case more counts
           them, and has a block that goes wrong by each of the port's WRONG rules.
  x265     165 clips encoded here by x265 (0.10.4): each preset at ten sizes, its tools one by one, temporal layers and
           each lower choice of them, 8 and 10 bits. What drishti makes is what most of four others do, HM, ffmpeg,
           libde265 and x265's own reconstruction, of whom one may be alone; and the stream has what it is there for, where a header says so.
  damaged  1,020 mutants of 17 small streams that have a hash behind every picture (tests/h265/seeds, 0.10.5), sixty a case, with
           the hashes asked and not: what comes out before a stop is what the stream, HM, ffmpeg or libde265 begins with, and
           what the flush adds is in the order of one of them; with the hashes asked nothing comes out but the stream's own
           pictures, and nothing that does not without; a stream that decodes whole has the right ones, or a hash says so, or
           another decoder makes the same; and where HM decodes the same whole and finds a hash wrong, or none, so does
           drishti. The three are first asked for the stream as it is (APART: who does not decode which). What became of
           each mutant is written down (DAMAGE).
  scope    every stream of the later versions: each slice segment is refused, by the name of the first reason of
           `refusal` that its SPS and PPS give as ffmpeg reads them, and the names are the table's; or, where the table
           says "decodes" (tools of Main and Main 10 alone, or a base layer of them), hm, ff, refs, data and pictures hold for it, and the
           streaming decoder makes HM's file of it; and
           "nothing" (no picture in the base layer) that none was found, and the flush says H265_ERR_NO_IRAP.
What is compared: every VPS, SPS and PPS, every slice segment's header and data, every picture hash, whole.

A CASE THAT DID NOT RUN IS NOT A PASS (scripts/conflib.py): a section has 147 cases, random and drawn 41, layers 42, order and moves 21, x265 165, damaged 17, scope 170, each ends MATCHED, REGRESSED or
SKIPPED, and one that could not be judged is REGRESSED. Nothing is scored from an earlier run's files but HM's header
elements, log, pictures' hashes and sums of the slice data's words, kept under build/h265-hm by the sum of the stream and of the HM that
read it.

EXIT: 0 = every case ran and matched; 1 = a regression or an unjudgeable case; 2 = no regression, but something was
skipped (no network for a zip, no HM, no ffmpeg, x265 or dec265, no text of the standard for the random streams). H265_CONF_ALLOW_SKIP=1 accepts a partial run (exit 0).

ENVIRONMENT:
  H265_CONF_ONLY      a regex: run only the streams whose name matches
  H265_CONF_SECTIONS  comma list of hm,ff,refs,data,random,pictures,drawn,decode,layers,order,moves,x265,damaged,scope (default all)
  H265_CONF_JOBS      parallel cases (default: the CPU count)
  H265_CONF_VECTORS   where the zips are cached, a directory for each folder (default build/h265-vectors)
  H265_CONF_KEEP=1    keep the work directories (build/h265-conformance/)
"""
import gzip
import hashlib
import importlib.util
import inspect
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))


def load(name, *path):
    if name in sys.modules:   # (the ports load this script too: one conflib for all, whose jobs the workers look up)
        return sys.modules[name]
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = importlib.util.module_from_spec(sp)
    sys.modules[name] = m   # (the worker processes look a function up by its module)
    sp.loader.exec_module(m)
    return m


lib = load('conflib', 'scripts', 'conflib.py')
WORK = os.path.join(ROOT, 'build', 'h265-conformance')
VDIR = os.environ.get('H265_CONF_VECTORS', os.path.join(ROOT, 'build', 'h265-vectors'))
PROG = os.path.join(ROOT, 'build', 'drishti-h265-conformance')
PROG_PICTURES = os.path.join(ROOT, 'build', 'drishti-h265-pictures')
PROG_DECODE = os.path.join(ROOT, 'build', 'drishti-h265-decode')
PROG_BINS = os.path.join(ROOT, 'build', 'drishti-h265-bins')   # the same with H265_TRACE_BINS
HM = os.path.join(ROOT, 'ref', 'hm', 'bin', 'TAppDecoderAnalyserStatic')
HM_PLAIN = os.path.join(ROOT, 'ref', 'hm', 'bin', 'TAppDecoderStatic')
HM_KEPT = os.path.join(ROOT, 'build', 'h265-hm')
MANIFEST = os.path.join(ROOT, 'tests', 'h265', 'hevc_v1.tsv')
BEYOND = os.path.join(ROOT, 'tests', 'h265', 'beyond.tsv')
URL = 'https://www.itu.int/wftp3/av-arch/jctvc-site/bitstream_exchange/draft_conformance/%s/%s.zip'
CASES = {'hm': 147, 'ff': 147, 'refs': 147, 'data': 147, 'random': 41, 'pictures': 147, 'drawn': 41, 'decode': 147,
         'layers': 42, 'order': 21, 'moves': 21, 'x265': 165, 'damaged': 17, 'scope': 170}
SEEDS = 10   # random streams a case, of all but the last
THINGS = 1469   # what the 400 have between them, as the port counts it (random_stream's Picture.seen), no more and no less
SHOWN = 863    # and what the 400 pictures of `drawn` have, as their port counts it (Decoded.shown)
ORDERED = 87   # and what the 400 streams of `order` have (h265_out_ref's things)
MOVED = 1095   # and the 400 of `moves`, of what P and B slices alone have (h265_inter_ref.OWN)
TIMEOUT = 600   # seconds a program may take over one stream
UNSUPPORTED = 7   # DR_ERR_UNSUPPORTED

# HM's and ffmpeg's names for what the standard calls otherwise
OTHER_NAMES = {
    'strong_intra_smoothing_enable_flag': 'strong_intra_smoothing_enabled_flag',
    'pcm_loop_filter_disable_flag': 'pcm_loop_filter_disabled_flag',
    'scaling_list_delta_coeff': 'scaling_list_delta_coef',
    'general_reserved_zero_bit': 'general_inbld_flag',   # (its name where the profile has no layers)
    'chroma_offset_l0': 'delta_chroma_offset_l0',
    'chroma_offset_l1': 'delta_chroma_offset_l1',
}
HASHES = {'hash_type', 'picture_md5', 'picture_crc', 'picture_checksum'}   # what is compared of an SEI unit
# not compared: the end of a unit, and what no decoder of this version reads (7.4.3.2.1, 7.4.3.3.1)
DROPPED = {'rbsp_stop_one_bit', 'rbsp_alignment_zero_bit', 'sps_extension_data_flag', 'pps_extension_data_flag',
           'extension_data', 'alignment_bit_equal_to_zero'}
ALIGNMENT = 'alignment_bit_equal_to_one'   # of a slice's header: ffmpeg gives it, HM does not
# the kinds of unit, by the first element of HM's reading and by ffmpeg's title
KINDS = {'vps_video_parameter_set_id': 'VPS', 'sps_video_parameter_set_id': 'SPS', 'pps_pic_parameter_set_id': 'PPS',
         'first_slice_segment_in_pic_flag': 'slice', 'payload_type': 'SEI'}
FF_KINDS = {'Video Parameter Set': 'VPS', 'Sequence Parameter Set': 'SPS', 'Picture Parameter Set': 'PPS',
            'Slice Segment Header': 'slice', 'Suffix Supplemental Enhancement Information': 'SEI'}


def kind(t):
    """the kind of a unit of nal_unit_type t, None for what is not compared"""
    return {32: 'VPS', 33: 'SPS', 34: 'PPS', 40: 'SEI'}.get(t, 'slice' if t < 10 or 16 <= t < 22 else None)


# Streams with a PPS before the SPS it names, which 7.4.2.4.2 allows and ffmpeg's trace_headers does not take: it is given
# the same units with the VPSs first, then the SPSs, then the PPSs, and drishti's are compared in that order
FF_SORTED = {'RPS_C_ericsson_5', 'VPSSPSPPS_A_MainConcept_1'}
ORDER = {'VPS': 0, 'SPS': 1, 'PPS': 2}
# What ffmpeg does not read, and HM alone judges: the streams whose SPSs have an sps_3d_extension( ), the one whose SPS
# has more pictures to reorder than its buffer holds, against 7.4.3.2.1, and the one of whose pps_multilayer_extension( )
# it stops at a value
FF_NOT = {'3D-HEVC', 'ADAPTRES_A_ERICSSON_1', 'SIM_B_IDCC_1'}
# The stream whose unequal bit depths ffmpeg refuses: it reads its first parameter sets, and nothing behind them
FF_SETS_ONLY = {'TSUNEQBD_A_MAIN10_Technicolor_2'}


class Vector:
    folder, size = 'HEVC_v1', 0

    def __init__(self, line):
        self.name, self.sha256, self.member, self.md5, size, layers = line.rstrip('\n').split('\t')
        self.size, self.layers = int(size), int(layers)

    def stream(self):
        """(the byte stream, None) or (None, why not)"""
        path, why = lib.fetch(os.path.join(VDIR, self.folder), self.name + '.zip', self.sha256, URL % (self.folder, self.name))
        if path is None:
            return None, why
        with zipfile.ZipFile(path) as z:
            return z.read(self.member), None


LAYERED = ('MV-HEVC', 'SHVC', '3D-HEVC')


class Beyond(Vector):
    """a stream of a later version: `expect` is "decodes", "nothing" (no picture in its base layer), or the reasons its
    slices are refused for, in a row"""

    def __init__(self, line):
        self.folder, self.name, self.sha256, self.member, self.expect, layers = line.rstrip('\n').split('\t')
        self.layers = int(layers)


class Lower:
    """a stream decoded up to a temporal sub-layer below its highest"""

    def __init__(self, v, highest):
        self.of, self.highest, self.name, self.folder, self.size = v, highest, '%s-t%d' % (v.name, highest), v.folder, v.size


def manifest(path=MANIFEST, row=Vector):
    with open(path) as f:
        return [row(x) for x in f if not x.startswith('#')]


def joined(unit):
    """A unit's elements (name, length, value) with the 43 bits behind frame_only_constraint_flag as one element: which
    names they bear depends on the profile, and each decoder cuts them its own way (7.3.3)."""
    out, i = [], 0
    while i < len(unit):
        out.append(unit[i])
        m = re.match(r'(general|sub_layer)_frame_only_constraint_flag$', unit[i][0])
        i += 1
        if m:
            v = n = 0
            while n < 43 and i < len(unit):
                v, n, i = (v << unit[i][1]) | unit[i][2], n + unit[i][1], i + 1
            out.append((m.group(1) + '_constraint_43bits', n, v))
    return out


def extension_bits(unit):
    """HM reads sps_extension_4bits and the two flags before it as six flags of one name"""
    out, six = [], 0
    for name, n, v in unit:
        m = re.match(r'(sps|pps)_extension_6bits$', name)
        if m is None:
            out.append((name, n, v))
        elif six < 2:
            out.append((m.group(1) + ('_3d_extension_flag', '_scc_extension_flag')[six], 1, v))
        elif six == 2:
            out.append((m.group(1) + '_extension_4bits', 1, v))
        else:
            out[-1] = (out[-1][0], out[-1][1] + 1, (out[-1][2] << 1) | v)
        six = six + 1 if m else 0
    return out


def hm_read(stream, kept):
    """the elements of a stream as HM reads them, one a line and "n" before each unit's, into the file `kept`; why not, or
    None. The trace comes through a pipe that ends when HM does, whatever becomes of it."""
    r, w = os.pipe()
    part = kept + '.part.%d' % os.getpid()
    with tempfile.NamedTemporaryFile(suffix='.265', dir=WORK) as f:
        f.write(stream)
        f.flush()
        p = subprocess.Popen([HM, '-b', f.name, '-d', '0'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL, env={'HM_BINS': '/dev/fd/%d' % w}, pass_fds=(w,))
        os.close(w)
        with open(r) as t, gzip.open(part, 'wt', compresslevel=1) as g:
            for line in t:
                if line[0] == 'h':
                    g.write(line[2:])
                elif line.startswith('e 3 '):   # NAL_UNIT_HEADER_BITS: a unit begins
                    g.write('n\n')
        code = p.wait(timeout=TIMEOUT)
    if code != 0:
        os.remove(part)
        return 'HM stopped with exit %d' % code
    os.replace(part, kept)
    return None


def reader(*fns):
    """of a kept file's name: the first digits of the sum of what makes the file of HM's output, so that another reader reads anew"""
    return '-' + hashlib.sha256(''.join(map(inspect.getsource, fns)).encode()).hexdigest()[:8]


def hm_units(v, stream):
    """(the units HM read, each a list of (name, length, value), None) or (None, why not)"""
    if not os.path.exists(HM):
        return None, 'skip: no HM (scripts/refs/h265_hm.py build)'
    key = hashlib.sha256(stream).hexdigest()[:24] + '-' + lib.sha256_file(HM)[:12] + reader(hm_read)
    kept = os.path.join(HM_KEPT, key + '.gz')
    if not os.path.exists(kept):
        with lib.held(HM_KEPT, key + '.gz'):   # (the sections of a stream want it at once)
            why = None if os.path.exists(kept) else hm_read(stream, kept)
        if why is not None:
            return None, why
    out = []
    with gzip.open(kept, 'rt') as f:
        for line in f:
            if line == 'n\n':
                out.append([])
                continue
            name, n, value = line.rsplit(None, 2)   # (some of its names have spaces)
            name = name.split('[')[0]
            out[-1].append((OTHER_NAMES.get(name, name), int(n), int(value)))
    return out, None


def hm_log(v, stream):
    """(HM's log of the pictures it decodes: [(PicOrderCntVal, TemporalId, list 0, list 1)], None) or (None, why not)"""
    said, why = hm_said(v, stream)
    return None if said is None else [(int(m.group(1)), int(m.group(2)), m.group(3).split(), m.group(4).split()) for m in re.finditer(
        r'POC +(-?\d+) TId: (\d) \( .-SLICE, QP *-?\d+ \) \[DT[^]]*\] \[L0 ([-\d ]*)\] \[L1 ([-\d ]*)\]', said)], why


def hm_says(stream, kept, wd):
    """what HM prints of the stream, into the file `kept`; why not, or None"""
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(wd)
    with open(os.path.join(wd, 's.265'), 'wb') as f:
        f.write(stream)
    r = subprocess.run([HM_PLAIN, '-b', os.path.join(wd, 's.265'), '-d', '0'], capture_output=True, text=True,
                       errors='replace', stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    shutil.rmtree(wd, ignore_errors=True)
    if r.returncode != 0:
        return 'HM stopped with exit %d' % r.returncode
    part = kept + '.part.%d' % os.getpid()
    with gzip.open(part, 'wt') as g:
        g.write(r.stdout)
    os.replace(part, kept)
    return None


def hm_said(v, stream):
    """(what HM prints of the stream, None) or (None, why not)"""
    if not os.path.exists(HM_PLAIN):
        return None, 'skip: no HM (scripts/refs/h265_hm.py build)'
    key = hashlib.sha256(stream).hexdigest()[:24] + '-' + lib.sha256_file(HM_PLAIN)[:12]
    kept = os.path.join(HM_KEPT, key + '.log.gz')
    if not os.path.exists(kept):
        with lib.held(HM_KEPT, key + '.log.gz'):   # (refs and decode want it at once)
            why = None if os.path.exists(kept) else hm_says(stream, kept, os.path.join(WORK, 'log-' + v.name))
        if why is not None:
            return None, why
    with gzip.open(kept, 'rt') as f:
        return f.read(), None


def refs_case(v, stream, mine, theirs):
    """why the reference pictures are not what they should be, or None; and how many lines were compared"""
    slices = sys.modules['h265_slice_ref']
    port = sys.modules['h265_refs_ref'].Refs(slices)
    theirs = iter(theirs)
    log, n = [], 0
    for k, u in enumerate(raw_units(stream)):
        t, tid = (u[0] >> 1) & 63, (u[1] & 7) - 1
        if layer(u):
            continue
        e = []
        if kind(t) in ('SPS', 'PPS', 'slice'):
            e = [(0, name, value) for name, _, value in next(theirs)[1]]
        want = port.unit(t, tid, slices.Unit(e))
        if want != mine[k][3]:
            return 'unit %d: %s, drishti %s' % (k, want, mine[k][3]), 0
        n += len(want)
        for line in want:
            w = line.split()
            if w[1] == 'pic':
                log.append((int(w[2]), tid, [], []))
            elif w[1] == 'lists':
                log[-1] = log[-1][:2] + (w[3:w.index('l1')], w[w.index('l1') + 1:])
        if not port.drop and slices.I in [value for _, name, value in e if name == 'slice_type']:
            log[-1] = log[-1][:2] + ([], [])   # (HM's log has the lists of a picture's last slice)
    hm, why = hm_log(v, judged(v, stream))
    if hm is None:
        return why, 0
    if hm != log:
        return 'picture %s' % first_difference(hm, log).replace('element ', '').replace('drishti', 'the port'), 0
    return None, n + len(log)


def driven(prog, stream, wd, highest=None, check=False, again=False):
    """what a driver says of the stream (what it printed, its exit), in the case's directory wd, whose build/h265-input.265 is the
    stream. ffmpeg and HM may read that file behind it: a driver that changes it would have them judge something else. highest:
    the highest temporal sub-layer it is asked for, where it is asked; check: whether it holds pictures to their hashes; again: whether it decodes the
    stream twice more behind it, by the same decoder"""
    path = os.path.join(wd, 'build', 'h265-input.265')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if highest is not None:
        with open(os.path.join(wd, 'build', 'h265-highest'), 'w') as f:
            f.write('%d' % highest)
    if check:
        open(os.path.join(wd, 'build', 'h265-check'), 'w').close()
    if again:
        open(os.path.join(wd, 'build', 'h265-again'), 'w').close()
    with open(path, 'wb') as f:
        f.write(stream)
    r = subprocess.run([prog], cwd=wd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    with open(path, 'rb') as f:
        if f.read() != stream:
            raise ValueError('%s changed the stream it was given' % os.path.basename(prog))
    return r


def our_sums(stream, wd):
    """what drishti makes of the slices' data, a line of HM_SUMS (h265_hm.py) for each segment of a decoded picture:
    ([(PicOrderCntVal, segment address, slice_type, the bins' count and sum, the values')], None) or (None, why not); the
    case's directory wd is made anew"""
    shutil.rmtree(wd, ignore_errors=True)
    out = []
    for prog in (PROG_BINS, PROG):
        r = driven(prog, stream, wd)
        said = r.stdout.strip().split('\n')[-1]
        if r.returncode != 0 or not re.match(r'SUMMARY nals=\d+ .*errors=0$', said):   # (a segment refused is no segment read)
            return None, '%s ended with exit %d: %s' % (os.path.basename(prog), r.returncode, said[-160:])
        with open(os.path.join(wd, 'build', 'h265-sums.txt')) as f:
            out.append([x.split() for x in f])
    if [x[:3] for x in out[0]] != [x[:3] for x in out[1]]:
        return None, 'the two builds of the driver do not read the same segments'
    return [(int(a), int(b), int(c), bins, x[3]) for (a, b, c, bins), x in zip(*out)], None


def summed(words):
    """a list of words as HM_SUMS has it"""
    x = 7
    for w in words:
        x = (x * 1000003 ^ w) & 0xFFFFFFFFFFFFFFFF
    return '%d:%016x' % (len(words), x)


def hm_sums(stream, path):
    """([(PicOrderCntVal, segment address, slice_type, sum of the bins, sum of the values)] of the segments HM decodes, None) or
    (None, why not). The stream lies at `path`."""
    if not os.path.exists(HM):
        return None, 'skip: no HM (scripts/refs/h265_hm.py build)'
    kept = os.path.join(HM_KEPT, hashlib.sha256(stream).hexdigest()[:24] + '-' + lib.sha256_file(HM)[:12] + '.sums')
    if not os.path.exists(kept):
        os.makedirs(HM_KEPT, exist_ok=True)
        part = kept + '.part.%d' % os.getpid()
        code = subprocess.run([HM, '-b', path, '-d', '0'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                              env={'HM_SUMS': part}).returncode
        if code or not os.path.exists(part):
            if os.path.exists(part):
                os.remove(part)
            return None, 'HM stopped with exit %d' % code
        os.replace(part, kept)
    with open(kept) as f:
        return [(int(a), int(b), int(c), d, e) for a, b, c, d, e in (x.split() for x in f)], None


def first_word(n, wd, path):
    """where segment n of the case in wd parts from HM's, whose sums do: both sides once more, for the words"""
    ref = sys.modules['h265_data_ref']
    open(os.path.join(wd, 'build', 'h265-words'), 'w').close()
    read = ref.hm_words(HM, path)[n]
    for name, prog, theirs in (('bins', PROG_BINS, read[3]), ('values', PROG, read[4])):
        subprocess.run([prog], cwd=wd, stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
        with open(os.path.join(wd, 'build', 'h265-data.bin'), 'rb') as f:
            own = ref.split(f.read())[n][3]
        d = ref.differ(memoryview(own).cast('I').tolist(), theirs)
        if d:
            return '%s: %s' % (name, d)
    return 'other sums, the same words'


def data_case(v, stream, judged_, wd):
    """why the data of the stream's slices are not what HM reads, or None; and how many segments and words were compared"""
    mine, why = our_sums(stream, wd)
    if mine is None:
        return why, 0, 0
    path = os.path.join(wd, 'build', 'judged.265')
    with open(path, 'wb') as f:
        f.write(judged_)
    hm, why = hm_sums(judged_, path)
    if hm is None:
        return why, 0, 0
    if mine != hm:
        n = next((i for i, (a, b) in enumerate(zip(mine, hm)) if a != b), min(len(mine), len(hm)))
        if n in (len(mine), len(hm)) or mine[n][:3] != hm[n][:3]:
            return 'segment %d: %s, drishti %s' % (n, hm[n][:3] if n < len(hm) else 'no more', mine[n][:3] if n < len(mine) else 'no more'), 0, 0
        return 'POC %d, segment %d, %s' % (*mine[n][:2], first_word(n, wd, path)), 0, 0
    return None, len(mine), sum(int(x.split(':')[0]) for m in mine for x in m[3:])


STATES = 'constructed', 'deblocked', 'offset'


def hm_pictures(stream, path):
    """([(PicOrderCntVal, how many of its slices are no I slices, [as hm_pictures has it]) of each picture HM decodes], None) or
    (None, why not)"""
    if not os.path.exists(HM):
        return None, 'skip: no HM (scripts/refs/h265_hm.py build)'
    ref = sys.modules['h265_pic_ref']
    kept = os.path.join(HM_KEPT, hashlib.sha256(stream).hexdigest()[:24] + '-' + lib.sha256_file(HM)[:12] + reader(ref.hm_pictures, hm_pictures) + '.pics')
    if not os.path.exists(kept):
        try:
            read = ref.hm_pictures(HM, path)
        except ref.data.Unjudged as e:
            return None, str(e)
        os.makedirs(HM_KEPT, exist_ok=True)
        part = kept + '.part.%d' % os.getpid()
        with open(part, 'w') as f:
            for poc, others, state, md5 in read:
                f.write('%d %d %d %s\n' % (poc, others, state, ','.join(md5)))
        os.replace(part, kept)
    with open(kept) as f:
        read = [x.split() for x in f]
    if len(read) % 3 or any([x[2] for x in read[i:i + 3]] != ['0', '1', '2'] for i in range(0, len(read), 3)):
        return None, 'HM does not have each picture in three states'
    read = [read[i:i + 3] for i in range(0, len(read), 3)]
    return [(int(p[0][0]), int(p[0][1]), [(int(x[0]), int(x[2]), x[3]) for x in p]) for p in read], None


def pictures_case(stream, judged_, wd):
    """why the stream's pictures are not HM's, or None; and what they are, as HM has them"""
    shutil.rmtree(wd, ignore_errors=True)
    r = driven(PROG_PICTURES, stream, wd)
    said = r.stdout.strip().split('\n')[-1]
    m = re.match(r'SUMMARY pictures=(\d+) error=0$', said)
    if r.returncode != 0 or m is None:
        return '%s ended with exit %d: %s' % (os.path.basename(PROG_PICTURES), r.returncode, said[-160:]), []
    with open(os.path.join(wd, 'build', 'h265-pictures.txt')) as f:
        mine = [x.split() for x in f]
    mine = [(int(a), int(b) > 0, int(c), d) for a, b, c, d in mine]   # (HM counts the P and B segments otherwise)
    path = os.path.join(wd, 'build', 'judged.265')
    with open(path, 'wb') as f:
        f.write(judged_)
    hm, why = hm_pictures(judged_, path)
    if hm is None:
        return why, []
    if len(mine) != 3 * int(m.group(1)) or int(m.group(1)) != len(hm):
        return '%d pictures, drishti %d' % (len(hm), len(mine) // 3), []
    for n, (a, b) in enumerate(zip([(poc, others > 0, *x[1:]) for poc, others, p in hm for x in p], mine)):
        if a != b:
            wrong = [c for c, x, y in zip(('Y', 'Cb', 'Cr'), a[3].split(','), b[3].split(',')) if x != y]
            return 'picture %d, POC %d, %s: %s' % (n // 3, a[0], STATES[a[2]], ' and '.join(wrong) + ' differ' if a[:3] == b[:3]
                                                   else 'drishti has POC %d%s' % (b[0], ' with P or B slices' if b[1] else '')), []
    return None, hm


def decoded(stream, wd, highest=None, checked=None, again=False):
    """(how many pictures the streaming decoder puts out, their file's MD5, its error, the reason's name, None) or (None, .., why not).
    checked: a list, where the pictures are to be held to the stream's hashes: how many were is added to it"""
    shutil.rmtree(wd, ignore_errors=True)
    r = driven(PROG_DECODE, stream, wd, highest, checked is not None, again)
    said = r.stdout.strip().split('\n')[-1]
    m = re.match(r'SUMMARY pictures=(\d+) error=(\d+) refusal=(\S+) hashes=(\d+) held=(\d+) first=(\d+) memory=(\d+) more=(\d+)$', said)
    if r.returncode != 0 or m is None:
        return None, None, None, None, '%s ended with exit %d: %s' % (os.path.basename(PROG_DECODE), r.returncode, said[-160:])
    md5 = hashlib.md5()
    with open(os.path.join(wd, 'build', 'h265-out.yuv'), 'rb') as f:
        for part in iter(lambda: f.read(1 << 20), b''):
            md5.update(part)
    if checked is not None:
        checked.append(int(m.group(4)))
    SAID.update(held=int(m.group(5)), first=int(m.group(6)), memory=int(m.group(7)), more=int(m.group(8)))
    return int(m.group(1)), md5.hexdigest(), int(m.group(2)), m.group(3), None


def hm_file(stream, wd, highest=-1):
    """(the MD5 of the file of pictures HM writes, None) or (None, why not)"""
    if not os.path.exists(HM_PLAIN):
        return None, 'skip: no HM (scripts/refs/h265_hm.py build)'
    path = os.path.join(wd, 'build', 'judged')
    with open(path + '.265', 'wb') as f:
        f.write(stream)
    r = subprocess.run([HM_PLAIN, '-b', path + '.265', '-d', '0', '-o', path + '.yuv', '-t', str(highest)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    if r.returncode != 0 or not os.path.exists(path + '.yuv'):
        return None, 'HM stopped with exit %d' % r.returncode
    md5 = hashlib.md5()
    with open(path + '.yuv', 'rb') as f:
        for part in iter(lambda: f.read(1 << 20), b''):
            md5.update(part)
    return md5.hexdigest(), None


UNHASHED = {'AMP_A_Samsung_7', 'AMP_B_Samsung_7', 'SLLEV_A_VIDYO_1'}   # those of `layers` that have no hash of any picture


def layers_case(v):
    stream, why = v.of.stream()
    if stream is None:
        return ('layers', v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
    tids = {(u[1] & 7) - 1 for u in raw_units(stream) if (u[0] >> 1) & 63 < 32 and not layer(u)}
    if len(tids) != v.of.layers or v.highest >= max(tids):
        return ('layers', v.name, 'REGRESSED', 'cannot judge: pictures of the sub-layers %s, the table has %d' % (sorted(tids), v.of.layers))
    wd = os.path.join(WORK, 'layers-' + v.name)
    n, md5, error, refusal, why = decoded(stream, wd, v.highest)
    if why is None and (error, refusal) != (0, 'none'):
        why = 'error %d, refusal %s, behind %d pictures' % (error, refusal, n)
    if why is None:
        theirs, why = hm_file(judged(v.of, stream), wd, v.highest)
        if why is None and (md5 != theirs or not n):
            why = 'other pictures than HM writes of it'
    if why is None:   # the hashes of those that are passed over are nobody's; every picture that comes out has its own (but for the few streams without)
        checked = []
        again = decoded(stream, wd, v.highest, checked)
        if again != (n, md5, 0, 'none', None) or SAID['held'] != (0 if v.of.name in UNHASHED else n):
            why = 'with hashes: %s, %d of the pictures held to one' % (again, SAID['held'])
    if why is None:   # (and they are fewer: a decoder and a judge that both pass the choice over would agree as well)
        whole, _, _, _, why = decoded(stream, wd)
        if why is None and whole <= n:
            why = '%d pictures, and as many of all its sub-layers' % n
    if why is not None:
        return ('layers', v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
    return done('layers', v, '%d pictures of %d' % (n, whole))


# ---------------------------------------------------------------------------
# x265's streams (0.10.4): clips of ffmpeg's sources encoded here, one thread each so that a stream is the same every time
# ---------------------------------------------------------------------------
SOURCES = {'test': 'testsrc2=s={0}:r=25', 'zoom': 'mandelbrot=s={0}:r=25', 'life': 'life=s={0}:mold=10:r=25:ratio=0.3:seed=7:death_color=#C83232:life_color=#00ff00',
           'fade': 'testsrc2=s={0}:r=25,fade=out:2:12', 'flat': 'gradients=s={0}:r=25:seed=3:speed=0.02:c0=red:c1=blue'}   # (its colours are random but where they are given)
PRESETS = 'ultrafast superfast veryfast faster fast medium slow slower veryslow placebo'.split()


def encodes():
    """[(name, source, size, frames, depth, x265's options, what the stream must have)]: an element of a parameter set or slice
    segment header with its value, as ffmpeg's trace_headers names it, nal:TYPE or tid:TEMPORALID; or, behind a !, what it must
    not have. A case whose stream fails it is no case of what it is for. A stream of no options fails it as well, but for what x265
    does by itself (wavefronts, weights, IDR pictures alone in a short clip); where no header says whether an option was followed
    there is none."""
    out = []
    sizes = '64x64 66x66 90x68 130x74 176x144 208x120 258x130 322x182 416x240 640x96'.split()   # (whole CTBs, and cropped ones)
    for k, preset in enumerate(PRESETS):
        for n, size in enumerate(sizes):
            depth, crf = (8, 10)[(k + n) % 2], (16, 24, 30, 38)[(k + 3 * n) % 4]
            out.append(('%s-%s-%d' % (preset, size, depth), list(SOURCES)[(k + n) % 5], size, 14, depth, '--preset %s --crf %d' % (preset, crf), ''))
    for name, options, has in (
            ('amp', '--rect --amp --limit-modes', 'amp_enabled_flag=1'), ('tu-depth', '--tu-intra-depth 4 --tu-inter-depth 4', 'max_transform_hierarchy_depth_inter=3'),
            ('ctu16', '--ctu 16 --max-tu-size 16', 'log2_diff_max_min_luma_coding_block_size=1'), ('ctu32', '--ctu 32', 'log2_diff_max_min_luma_coding_block_size=2'),
            ('cu16', '--min-cu-size 16', 'log2_min_luma_coding_block_size_minus3=1'), ('cu32', '--min-cu-size 32 --qg-size 32', 'log2_min_luma_coding_block_size_minus3=2'),
            ('tu4', '--max-tu-size 4 --ctu 16', 'log2_diff_max_min_luma_transform_block_size=0'), ('tu8', '--max-tu-size 8', 'log2_diff_max_min_luma_transform_block_size=1'),
            ('refs', '--ref 6 --bframes 0 --subme 4', 'num_negative_pics=6'), ('merge1', '--max-merge 1', 'five_minus_max_num_merge_cand=4'),
            ('merge5', '--max-merge 5 --early-skip', 'five_minus_max_num_merge_cand=0'), ('no-tmvp', '--no-temporal-mvp', 'sps_temporal_mvp_enabled_flag=0'),
            ('constrained-intra', '--constrained-intra', 'constrained_intra_pred_flag=1'), ('no-hiding', '--no-signhide', 'sign_data_hiding_enabled_flag=0'),
            ('no-smoothing', '--no-strong-intra-smoothing', 'strong_intra_smoothing_enabled_flag=0'), ('tskip', '--tskip --qp 20', 'transform_skip_enabled_flag=1'),
            ('cu-lossless', '--cu-lossless --qp 12', 'transquant_bypass_enabled_flag=1'), ('lossless', '--lossless', 'transquant_bypass_enabled_flag=1'),
            ('scaling', '--scaling-list default', 'scaling_list_enabled_flag=1'), ('no-sao', '--no-sao', 'sample_adaptive_offset_enabled_flag=0'),
            ('sao-raw', '--sao --sao-non-deblock --no-wpp', ''), ('no-deblock', '--no-deblock --no-wpp', 'pps_deblocking_filter_disabled_flag=1'),   # (with SAO and wavefronts these two leave x265 4.4 waiting for ever)
            ('deblock-up', '--deblock 6:6', 'pps_beta_offset_div2=6'), ('deblock-down', '--deblock -6:-6', 'pps_tc_offset_div2=-6'),
            ('chroma-qp', '--cbqpoffs 12 --crqpoffs -12', 'pps_cb_qp_offset=12'), ('aq', '--aq-mode 3 --aq-strength 3 --qg-size 8', 'diff_cu_qp_delta_depth=3'),
            ('vbv', '--bitrate 200 --vbv-maxrate 200 --vbv-bufsize 100', ''), ('qp0', '--qp 0', 'slice_qp_delta=-26'),
            ('qp51', '--qp 51', 'slice_qp_delta=25'), ('wpp', '--wpp --ctu 16', 'entropy_coding_sync_enabled_flag=1'),
            ('open-gop', '--open-gop --keyint 5 --min-keyint 1 --bframes 3', 'nal:21'), ('idr-w-radl', '--radl 2 --keyint 6 --min-keyint 6 --no-open-gop --bframes 3', 'nal:19'),
            ('closed-gop', '--no-open-gop --keyint 5 --min-keyint 1 --bframes 2', '!nal:21'), ('refresh', '--intra-refresh --keyint 6 --bframes 0', ''),
            ('poc-bits', '--log2-max-poc-lsb 4', 'log2_max_pic_order_cnt_lsb_minus4=2'), ('b16', '--bframes 16 --b-adapt 0', ''),
            ('b-flat', '--bframes 4 --b-adapt 0 --b-pyramid 0', 'sps_max_num_reorder_pics=1'), ('p', '--bframes 0', 'sps_max_num_reorder_pics=0'),
            ('intra', '--keyint 1', '!slice_type=1'), ('hrd', '--hrd --aud --repeat-headers --bitrate 200 --vbv-maxrate 200 --vbv-bufsize 200 --keyint 5', 'vui_hrd_parameters_present_flag=1'),
            ('ends', '--eos --eob --repeat-headers --keyint 5 --min-keyint 5', 'nal:36'), ('fields', '--field --interlace tff', 'field_seq_flag=1')):
        out.append((name, 'test', '208x128', 14, 8, options, has))
    for name, source, size, depth, options, has in (
            ('weightp', 'fade', '208x120', 8, '--weightp --bframes 0', 'luma_weight_l0_flag=1'), ('weightp-10', 'fade', '176x144', 10, '--weightp --bframes 0', 'luma_weight_l0_flag=1'),
            ('weightb', 'fade', '208x120', 8, '--weightb --weightp --bframes 3', 'weighted_bipred_flag=1'), ('weightb-10', 'fade', '176x144', 10, '--weightb --weightp --bframes 3', 'weighted_bipred_flag=1'),
            ('lossless-10', 'life', '130x74', 10, '--lossless', 'transquant_bypass_enabled_flag=1'), ('tskip-10', 'life', '130x74', 10, '--tskip --qp 16', 'transform_skip_enabled_flag=1'),
            ('scaling-10', 'zoom', '176x144', 10, '--scaling-list default --qp 34', 'scaling_list_enabled_flag=1'), ('chroma-qp-10', 'life', '176x144', 10, '--cbqpoffs -12 --crqpoffs 12', 'pps_cr_qp_offset=12'),
            ('cu-lossless-10', 'life', '130x74', 10, '--cu-lossless --qp 10', 'transquant_bypass_enabled_flag=1'), ('wpp-10', 'zoom', '322x182', 10, '--wpp --ctu 32', 'entropy_coding_sync_enabled_flag=1'),
            ('slices', 'test', '322x258', 8, '--slices 3 --ctu 32', 'first_slice_segment_in_pic_flag=0'), ('slices-wpp', 'zoom', '322x258', 8, '--slices 2 --wpp --ctu 16', 'first_slice_segment_in_pic_flag=0'),
            ('smooth', 'flat', '322x182', 8, '--strong-intra-smoothing --qp 34', ''), ('smooth-10', 'flat', '322x182', 10, '--strong-intra-smoothing --qp 34', '')):
        out.append((name, source, size, 14, depth, options, has))
    out.append(('slices-wide', 'test', '1920x1080', 3, 8, '--slices 4 --ctu 16 --preset ultrafast --qp 40', 'slice_segment_address=6120'))   # (8160 CTBs: addresses of 13 bits)
    for layers, options in ((2, '--bframes 1 --b-pyramid 1'), (2, '--bframes 3 --b-pyramid 1'), (2, '--bframes 4 --b-pyramid 0'), (3, '--bframes 3'), (3, '--bframes 7 --b-adapt 0'),
                            (4, '--bframes 7 --b-adapt 0'), (4, '--bframes 7 --b-adapt 0 --open-gop --keyint 16'), (5, '--bframes 15 --b-adapt 0')):
        out.append(('layers%d-%s' % (layers, options.replace('--', '').replace(' ', '-')), 'test', '130x74', 34, 10 if layers % 2 else 8,
                    '--temporal-layers %d %s' % (layers, options), 'tid:%d' % (layers - 1)))
    return out


class Encoded:
    folder = 'x265'

    def __init__(self, row):
        self.name, self.source, self.size, self.frames, self.depth, self.options, self.has = row


def encoded(v, wd):
    """v's stream at wd/s.265 and x265's own reconstruction at wd/x265.yuv: None, or why not"""
    pix = 'yuv420p' if v.depth == 8 else 'yuv420p10le'
    at = lambda x: os.path.join(wd, x)
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', SOURCES[v.source].format(v.size), '-frames:v', str(v.frames), '-pix_fmt', pix, '-f', 'rawvideo', at('i.yuv')],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    if r.returncode:
        return 'ffmpeg makes no clip'
    r = subprocess.run(['x265', '--input', at('i.yuv'), '--input-res', v.size, '--fps', '25', '--input-depth', str(v.depth), '-D', str(v.depth), '--pools', '1', '--frame-threads', '1',
                        *v.options.split(), '-r', at('x265.yuv'), '-o', at('s.265')], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    if r.returncode or not os.path.exists(at('s.265')):
        return 'x265 made no stream: ' + ' '.join(r.stderr.split())[-160:]
    return None


def file_md5(path):
    if not os.path.exists(path):
        return None
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'md5').hexdigest()


def readings(v, wd, stream, highest):
    """{decoder: the MD5 of the file it makes of the stream, all of it or (highest) up to a sub-layer}: ffmpeg has no such choice,
    nor has x265's reconstruction"""
    at, out = lambda x: os.path.join(wd, x), {}
    out['HM'] = hm_file(stream, wd, -1 if highest is None else highest)[0]
    subprocess.run(['dec265', '-q', '-o', at('de.yuv')] + ([] if highest is None else ['-T', str(highest)]) + [at('s.265')], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    out['libde265'] = file_md5(at('de.yuv'))
    if highest is None:
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-threads', '1', '-i', at('s.265'), '-fps_mode', 'passthrough', '-f', 'rawvideo', at('ff.yuv')], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
        out['ffmpeg'], out["x265's own"] = file_md5(at('ff.yuv')), file_md5(at('x265.yuv'))
    for x in ('de.yuv', 'ff.yuv'):
        if os.path.exists(at(x)):
            os.remove(at(x))
    return out


def x265_case(v):
    for tool in ('x265', 'ffmpeg', 'dec265', HM_PLAIN):
        if shutil.which(tool) is None:
            return ('x265', v.name, 'SKIPPED', 'no ' + os.path.basename(tool))
    wd = os.path.join(WORK, 'x265-' + v.name)
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(os.path.join(wd, 'build'))
    why = encoded(v, wd)
    if why is not None:
        return ('x265', v.name, 'REGRESSED', 'cannot judge: ' + why)
    with open(os.path.join(wd, 's.265'), 'rb') as f:
        stream = f.read()
    slices = [((u[0] >> 1) & 63, (u[1] & 7) - 1) for u in raw_units(stream)]
    had = {'nal:%d' % t for t, _ in slices} | {'tid:%d' % t for k, t in slices if k < 32}
    had |= {'%s=%d' % (name, value) for _, unit in ff_units(os.path.join(wd, 's.265')) for _, name, _, value in unit}
    if v.has and (v.has.lstrip('!') in had) == (v.has[0] == '!'):
        return ('x265', v.name, 'REGRESSED', 'cannot judge: the stream has %s%s' % ('' if v.has[0] == '!' else 'no ', v.has.lstrip('!')))
    top, said, pictures = max(t for k, t in slices if k < 32), [], 0
    for highest in [None] + list(range(top)):
        theirs = readings(v, wd, stream, highest)
        best = max(set(theirs.values()) - {None}, key=list(theirs.values()).count, default=None)
        apart = [k for k, x in theirs.items() if x != best]
        if best is None or len(theirs) - len(apart) < (3 if highest is None else 2):
            return ('x265', v.name, 'REGRESSED', 'cannot judge: %s make %s' % (', '.join(theirs), [str(x)[:8] for x in theirs.values()]))
        n, md5, error, refusal, why = decoded(stream, os.path.join(wd, 'drishti'), highest)
        if why is None and (error or md5 != best):
            why = 'error %d, refusal %s, %d pictures' % (error, refusal, n) if error else 'other pictures than ' + ', '.join(k for k in theirs if k not in apart)
        if why is not None:
            return ('x265', v.name, 'REGRESSED', why + ('' if highest is None else ', up to sub-layer %d' % highest))
        pictures += n
        said += apart
    return done('x265', v, '%d pictures%s%s' % (pictures, ', %d choices of the sub-layer' % top if top else '', ' (%s makes others)' % ', '.join(said) if said else ''))


# ---------------------------------------------------------------------------
# Damaged streams (0.10.5): mutants of the small streams in tests/h265/seeds, each picture of which has its hash behind it
# ---------------------------------------------------------------------------
SEED_DIR = os.path.join(ROOT, 'tests', 'h265', 'seeds')
MUTANTS = 60   # of each seed
# what becomes of them, by the seed: how many decode whole and to the seed's pictures, all or (lost) but some that are not there;
# whole, but a hash says that a picture is wrong; whole and to other pictures, which another decoder makes as well; stop; stop
# where HM and ffmpeg both decode the seed's pictures and say nothing; how many pictures come out before the stops; and a sum of
# what each mutant became, with which error and how many pictures, the hashes asked and not
DAMAGE = {
    'intra': (28, 1, 6, 0, 25, 0, 7, 'a89bcd742864'), 'p-refs-amp': (11, 0, 10, 0, 38, 1, 73, '285b5b372b43'),
    'b-pyramid': (13, 0, 4, 0, 43, 0, 41, '3334221a794e'), 'weights-10': (12, 0, 17, 0, 31, 0, 22, '2b90a1cb9749'),
    'slices': (11, 0, 10, 0, 37, 2, 18, '358af5d1c99b'), 'wavefronts': (17, 0, 10, 0, 32, 1, 24, 'c7a63b4bd04e'),
    'lossless-tskip': (15, 0, 12, 0, 32, 1, 20, '646cd9c51592'), 'scaling': (15, 0, 19, 0, 26, 0, 9, '863335b894f0'),
    'open-gop': (12, 3, 17, 0, 28, 0, 60, '418aa5be467b'), 'sub-layers': (15, 0, 5, 0, 40, 0, 73, '73efcda5af4f'),
    'filters-10': (14, 0, 9, 0, 36, 1, 17, '27865ca32e77'), 'refresh': (15, 0, 9, 0, 35, 1, 61, 'e94e1a61b017'),
    'tiles': (9, 0, 9, 0, 42, 0, 0, '21b76232b561'), 'dependent': (13, 0, 4, 0, 43, 0, 0, '6d2fe70a3f16'),
    'pcm-lists': (7, 0, 9, 0, 44, 0, 2, 'fcc4b146e28f'), 'long-term': (4, 0, 5, 0, 51, 0, 0, '88a1089c65c4'),
    'depths': (18, 0, 12, 0, 30, 0, 0, '0b26128605fe'),
}


class Damaged:
    folder = 'damaged'

    def __init__(self, line):
        self.name, pictures, w, h, _, _ = line.rstrip('\n').split('\t')
        self.pictures, self.w, self.h = int(pictures), int(w), int(h)


def seeds():
    with open(os.path.join(SEED_DIR, 'seeds.tsv')) as f:
        return [Damaged(x) for x in f if not x.startswith('#')]


def mutant(r, seed):
    """one or two mutations of a stream's NAL units: (units, what was done)"""
    us, what = [bytearray(u) for u in seed], []
    for _ in range(r.choice((1, 1, 2))):
        t = r.randrange(len(us))
        u, op = us[t], r.randrange(9)
        it = 'unit %d (type %d)' % (t, (u[0] >> 1) & 63)
        if op == 0:
            k = r.randrange(len(u) * 8)
            u[k >> 3] ^= 1 << (k & 7)
            what.append('bit %d of %s turned' % (k, it))
        elif op == 1:
            k, x = r.randrange(min(12, len(u))), r.choice((0, 1, 127, 128, 255, 16, 64, r.randrange(256)))
            u[k] = x
            what.append('byte %d of %s made %d' % (k, it, x))
        elif op == 2:
            x = r.choice((0, 1, 8, 9, 16, 19, 20, 21, 32, 33, 34, 35, 36, 37, 40))
            u[0] = u[0] & 0x81 | x << 1
            what.append('%s made type %d' % (it, x))
        elif op == 3 and len(u) > 1:
            x = r.randrange(4)
            u[1] = u[1] & 0xF8 | (x + 1)
            what.append('%s given TemporalId %d' % (it, x))
        elif op == 4 and len(u) > 2:
            n = r.randrange(2, len(u))
            del u[n:]
            what.append('%s cut to %d bytes' % (it, n))
        elif op == 5 and len(us) > 1:
            del us[t]
            what.append('%s dropped' % it)
        elif op == 6:
            us.insert(t, bytearray(u))
            what.append('%s twice' % it)
        elif op == 7:
            x = r.randrange(len(us))
            us[t], us[x] = us[x], us[t]
            what.append('%s and unit %d swapped' % (it, x))
        elif op == 8:
            k = r.randrange(2, len(u) + 1)
            u[k:k] = bytes(r.randrange(256) for _ in range(r.randint(1, 4)))
            what.append('bytes put into %s' % it)
    return us, '; '.join(what) or 'nothing'


def others(wd, path):
    """what the three others make of a stream that may be damaged: (HM's file, its exit code, how many hashes it finds wrong or one
    too many behind a picture),
    ffmpeg's file and whether it complains, libde265's file"""
    at, hm, wrong = lambda x: os.path.join(wd, x), None, 0
    for x in ('hm.yuv', 'ff.yuv', 'de.yuv'):
        if os.path.exists(at(x)):
            os.remove(at(x))
    try:
        r = subprocess.run([HM_PLAIN, '-b', path, '-d', '0', '-o', at('hm.yuv')], capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=30)
        hm, wrong = r.returncode, r.stdout.count('***ERROR***') + r.stdout.count('Got multiple decoded picture hash')
    except subprocess.TimeoutExpired:
        pass
    r = subprocess.run(['ffmpeg', '-v', 'warning', '-threads', '1', '-err_detect', 'explode', '-y', '-f', 'hevc', '-i', path, '-fps_mode', 'passthrough', '-f', 'rawvideo', at('ff.yuv')],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    try:
        subprocess.run(['dec265', '-q', '-o', at('de.yuv'), path], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
    except subprocess.TimeoutExpired:
        pass
    said = [read_file(at(x)) for x in ('hm.yuv', 'ff.yuv', 'de.yuv')]
    return (said[0], hm, wrong), (said[1], bool(r.stderr.strip())), said[2]


def read_file(path):
    if not os.path.exists(path):
        return b''
    with open(path, 'rb') as f:
        return f.read()


def damage(clean, plain, held, hm, ff, de, size):
    """what became of a mutant: (one of DAMAGE's kinds, None), or (None, what must not be). clean: the seed's file; plain, held: drishti
    without and with the hashes asked, (its file, its error, how many pictures came out before the flush); hm, ff, de: as `others`
    has them; size: the bytes of a picture"""
    pictures = lambda b: [b[i:i + size] for i in range(0, len(b), size)]
    right, files = set(pictures(clean)), [clean, hm[0], ff[0], de]
    first = plain[0][:plain[2] * size]
    if not any(f[:len(first)] == first for f in files):
        return None, 'the %d pictures before the end or the stop are nobody\'s first' % plain[2]
    if not any(within(pictures(plain[0]), pictures(f)) for f in files):   # (what a flush adds behind a stop among them)
        return None, 'the pictures, those of the flush among them, are nobody\'s in this order'
    if not set(pictures(held[0])) <= right:   # (each has its hash: no mutant here loses that and damages the picture as well)
        return None, 'a picture comes out, with the hashes asked, that is not the seed\'s'
    if not within(pictures(held[0]), pictures(plain[0])) or pictures(held[0])[:held[2]] != pictures(plain[0])[:held[2]]:
        return None, 'the hashes asked add a picture, or change their order'
    if plain[1] and held[1] not in (plain[1], 1, 60):
        return None, 'error %d, but %d with the hashes asked' % (plain[1], held[1])
    if hm[1] in (0, 1) and hm[0] and plain[1] == 0 and hm[0] == plain[0]:   # both decode it whole, and alike
        if held[1] == 60 and hm[2] == 0 and plain[0] == clean:   # (of a picture that is not there drishti may see more)
            return None, 'every picture is right, and HM finds every hash so; drishti does not'
        if held[1] == 0 and hm[2] and not set(pictures(plain[0])) <= right:
            return None, 'HM finds %d hashes wrong; drishti none' % hm[2]
    if plain[1]:
        alone = hm[1] == 0 and not ff[1] and hm[0] == ff[0] == clean
        return 'strict' if alone else 'stops', None
    if held[1]:
        return ('hash', None) if held[1] in (1, 60) else (None, 'error %d for asking the hashes' % held[1])
    if plain[0] == clean:
        return 'right', None
    if set(pictures(plain[0])) <= right:
        return 'lost', None
    return ('others', None) if plain[0] in files[1:] else (None, 'whole, to pictures that nobody else makes')


def within(some, all_):
    """whether the pictures `some` are among all_, in its order"""
    rest = iter(all_)
    return all(any(x == y for y in rest) for x in some)


# a seed, and who of the three makes other pictures of it, whole as it is: there the others judge
APART = {('tiles', 'ffmpeg'), ('tiles', 'libde265'), ('dependent', 'ffmpeg'), ('long-term', 'ffmpeg'), ('long-term', 'libde265'), ('depths', 'ffmpeg')}


def damaged_case(v):
    for tool in ('ffmpeg', 'dec265', HM_PLAIN):
        if shutil.which(tool) is None:
            return ('damaged', v.name, 'SKIPPED', 'no ' + os.path.basename(tool))
    wd = os.path.join(WORK, 'damaged-' + v.name)
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(wd)
    stream = read_file(os.path.join(SEED_DIR, v.name + '.265'))
    drishti = lambda b, held: (decoded(b, os.path.join(wd, 'drishti'), None, held), read_file(os.path.join(wd, 'drishti', 'build', 'h265-out.yuv')))
    path, held = os.path.join(wd, 'm.265'), []
    (n, _, error, _, why), clean = drishti(stream, held)
    if why is not None or error or n != v.pictures or held[0] != n or len(clean) % n:
        return ('damaged', v.name, 'REGRESSED', 'the seed itself: %s pictures, error %s, %s held to a hash; %s' % (n, error, held, why))
    size, got, before, each = len(clean) // n, dict.fromkeys(('right', 'lost', 'hash', 'others', 'stops', 'strict'), 0), 0, []
    with open(path, 'wb') as f:   # each of the three can judge: it makes the seed's pictures of the seed, or is known not to
        f.write(stream)
    hm, ff, de = others(wd, path)
    for name, made in (('HM', hm[0]), ('ffmpeg', ff[0]), ('libde265', de)):
        if (made != clean) != ((v.name, name) in APART):
            return ('damaged', v.name, 'REGRESSED', 'cannot judge: %s makes %s pictures of the seed itself' % (name, 'other' if made != clean else 'the right'))
    for k in range(MUTANTS):
        us, what = mutant(random.Random('damage %s %d' % (v.name, k)), raw_units(stream))
        b = b''.join(b'\0\0\0\1' + bytes(u) for u in us)
        with open(path, 'wb') as f:
            f.write(b)
        runs = []
        for asked in (None, []):
            (n, _, error, _, why), out = drishti(b, asked)
            if why is not None:
                return ('damaged', v.name, 'REGRESSED', 'mutant %d (%s): %s' % (k, what, why))
            runs.append((out, error, SAID['first']))
        kind_, why = damage(clean, *runs, *others(wd, path), size)
        if why is not None:
            return ('damaged', v.name, 'REGRESSED', 'mutant %d (%s): %s' % (k, what, why))
        got[kind_] += 1
        before += runs[0][2] if runs[0][1] else 0
        each.append((kind_, *((len(out) // size, error, first) for out, error, first in runs)))
    said = '%d mutants: %d right, %d but for pictures that are not there, %d wrong by a hash, %d as another has them; %d stop, %d of them alone, behind %d pictures' % (
        MUTANTS, got['right'], got['lost'], got['hash'], got['others'], got['stops'] + got['strict'], got['strict'], before)
    now = (*got.values(), before, hashlib.sha256(repr(each).encode()).hexdigest()[:12])   # (which mutant became what, with what error)
    if now != DAMAGE.get(v.name):
        return ('damaged', v.name, 'REGRESSED', 'not as it was, %s but %s: %s' % (DAMAGE.get(v.name), now, said))
    return done('damaged', v, said)


SAID = {}   # what else the driver said of its last run: how many pictures came out before the flush, the bytes the decoder took,
# and how many more when it decoded the stream again
SAMPLE, WIDE, UNIT, FIXED = 245, 528, 4, 1 << 21   # ADR 0002's bound (0.10.5): bytes a luma sample of the largest picture, a sample
# of its width, a byte of the longest NAL unit, and besides


def decode_case(v, stream):
    n, md5, error, refusal, why = decoded(stream, os.path.join(WORK, 'decode-' + v.name))
    if why is None and (error, refusal) != (0, 'none'):
        why = 'error %d, refusal %s, behind %d pictures' % (error, refusal, n)
    elif why is None and md5 != v.md5:
        why = '%d pictures, MD5 %s, published %s' % (n, md5, v.md5)
    if why is None:   # once more, each picture held to its hash (0.10.5): as many as HM finds right, and the same file
        checked, wd = [], os.path.join(WORK, 'decode-' + v.name)
        again = decoded(stream, wd, None, checked, True)
        said, why = hm_said(v, judged(v, stream))
        if why is None:   # and by a decoder in memory full of garbage, what it frees poisoned: the same pictures; and no more memory
            value = lambda u, name: next(x for n_, _, x in u if n_ == name)
            sizes = [(value(u, 'pic_width_in_luma_samples'), value(u, 'pic_height_in_luma_samples')) for t, u in hm_kinds(hm_units(v, judged(v, stream))[0]) if t == 'SPS']
            bound = SAMPLE * max(w * h for w, h in sizes) + WIDE * max(w for w, _ in sizes) + UNIT * max(map(len, raw_units(stream)), default=0) + FIXED
            if file_md5(os.path.join(wd, 'build', 'h265-out2.yuv')) != md5 or SAID['more']:
                why = 'in memory full of garbage: other pictures, or %d bytes more behind a reset' % SAID['more']
            elif SAID['memory'] > bound:
                why = '%d bytes of memory, where %d are the most there may be' % (SAID['memory'], bound)
        if why is None:
            right = len(re.findall(r'\[(?:MD5|CRC|Checksum):[^\]]*\(OK\)\]', said))
            if again != (n, md5, 0, 'none', None) or checked != [right]:
                why = 'with hashes: %s, %s checked, HM finds %d right' % (again, checked, right)
            elif SAID['held'] != (n if right else 0):   # (each of these streams has one for every picture, or none at all)
                why = '%d of %d pictures say that they were held to a hash' % (SAID['held'], n)
    if why is not None:
        return ('decode', v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
    return done('decode', v, '%d pictures, the published MD5, %d held to a hash, %.0f bytes a sample' % (n, right, SAID['memory'] / max(w * h for w, h in sizes)))


class Orders:
    """twenty random streams"""
    folder = 'order'

    def __init__(self, k):
        self.seeds = range(1 + k * 20, 1 + (k + 1) * 20)
        self.name = 'order-%d' % self.seeds[0]


def order_case(v):
    ref = sys.modules['h265_out_ref']
    if not os.path.exists(ref.data.SPEC):
        return ('order', v.name, 'SKIPPED', "no text of the standard (scripts/refs/h265_hm.py says what it is)")
    tables, n = ref.pics.Tables(), 0
    if isinstance(v, Variety):
        sums, had, most = set(), set(), (CASES['order'] - 1) * 20
        for seed in v.seeds:
            r = ref.drawn(seed, tables)
            sums.add(hashlib.sha256(b''.join(r[0])).digest())
            had |= r[5]
        return varied('order', v, sums, had, most, ORDERED)
    for seed in v.seeds:
        r = ref.drawn(seed, tables)
        stream = b''.join(b'\0\0\0\1' + u for u in r[0])
        wd = os.path.join(WORK, 'order-' + v.name)
        for highest in [None] + list(range(len(r[7]))):   # (r[7]: what the port says of each sub-layer below the highest)
            k, md5, error, refusal, why = decoded(stream, wd, highest)
            if why is None and error:
                why = 'error %d, refusal %s' % (error, refusal)
            if why is None:
                theirs, why = hm_file(stream, wd, -1 if highest is None else highest)
                if why is None and (theirs != md5 or not k):
                    why = 'other pictures than HM writes, or in another order'
            if why is not None:
                return ('order', v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', 'seed %d, highest sub-layer %s: %s' % (seed, highest, why))
            n += k
    return done('order', v, '20 streams, %d pictures' % n)


def drawn_case(v):
    ref = sys.modules['h265_pic_ref']
    if not os.path.exists(ref.data.SPEC):
        return ('drawn', v.name, 'SKIPPED', "no text of the standard (scripts/refs/h265_hm.py says what it is)")
    tables, samples = ref.Tables(), 0
    if isinstance(v, Variety):
        sums, shown, n = set(), set(), (CASES['drawn'] - 1) * SEEDS
        for seed in v.seeds:
            stream, _, pic, _, _ = ref.data.random_stream(seed, tables, False, None, ref.Decoded)
            pic.states()
            sums.add(hashlib.sha256(stream).digest())
            shown |= pic.shown
        return varied('drawn', v, sums, shown, n, SHOWN)
    for seed in v.seeds:
        stream, _, pic, _, _ = ref.data.random_stream(seed, tables, False, None, ref.Decoded)
        why, hm = pictures_case(stream, stream, os.path.join(WORK, 'drawn-' + v.name))
        if why is None and len(hm) != 1:
            why = 'HM has %d pictures' % len(hm)
        if why is None:
            said = [','.join(hashlib.md5(b).hexdigest() for b in state) for state in pic.states()]
            if said != [x[2] for x in hm[0][2]]:
                why = 'HM does not make the picture the port makes'
        if why is None:   # (and the streaming decoder's file is HM's: whatever the depths and the tools)
            wd = os.path.join(WORK, 'drawn-' + v.name)
            k, md5, error, refusal, why = decoded(stream, wd)
            if why is None and (error or k != 1):
                why = 'the streaming decoder: %d pictures, error %d, refusal %s' % (k, error, refusal)
            if why is None:
                theirs, why = hm_file(stream, wd)
                if why is None and theirs != md5:
                    why = 'the streaming decoder makes another file than HM'
        if why is not None:
            return ('drawn', v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', 'seed %d: %s' % (seed, why))
        samples += pic.w * pic.h
    return done('drawn', v, '%d pictures, %d luma samples' % (SEEDS, samples))


class Moves:
    """twenty random streams of P and B slices"""
    folder = 'moves'

    def __init__(self, k):
        self.seeds = range(1 + k * 20, 1 + (k + 1) * 20)
        self.name = 'moves-%d' % self.seeds[0]


def moves_case(v):
    ref = sys.modules['h265_inter_ref']
    if not os.path.exists(ref.data.SPEC):
        return ('moves', v.name, 'SKIPPED', "no text of the standard (scripts/refs/h265_hm.py says what it is)")
    _, slices, _, tables = ref.work()
    if isinstance(v, Variety):
        sums, had, most = set(), set(), (CASES['moves'] - 1) * 20
        for seed in v.seeds:
            units, made, _, _ = ref.random_stream(seed, tables, slices)
            sums.add(hashlib.sha256(ref.stream_of(units)).digest())
            had |= {t for p, _, _ in made for t in p.seen | p.shown if str(t[0]) in ref.OWN}
        return varied('moves', v, sums, had, most, MOVED, [w for w in ref.WRONG if ('told apart', w) not in had])
    pictures = words = 0
    wd = os.path.join(WORK, 'moves-' + v.name)
    for seed in v.seeds:
        units, made, _, _ = ref.random_stream(seed, tables, slices)
        stream = ref.stream_of(units)
        why, _, w = data_case(v, stream, stream, wd)
        if why is None:   # drishti reads what HM reads: is it what was written, and where the port moves each block?
            said = [(p.poc, a, summed(c.words), summed(c.values)) for p, segments, _ in made for a, c, *_ in segments]
            hm, why = hm_sums(stream, os.path.join(wd, 'build', 'judged.265'))
            if why is None and [(a, b, *x) for a, b, _, *x in hm] != said:
                why = 'HM does not read what was written, or moves a block elsewhere'
        if why is None:
            why, hm = pictures_case(stream, stream, wd)
        if why is None and [(p.poc, [','.join(hashlib.md5(b).hexdigest() for b in state) for state in states]) for p, _, states in made] != [
                (poc, [x[2] for x in p]) for poc, _, p in hm]:
            why = 'HM does not make the pictures the port makes'
        if why is None:
            k, md5, error, refusal, why = decoded(stream, wd)
            if why is None and (error or k != len(made)):
                why = 'the streaming decoder: %d pictures of %d, error %d, refusal %s' % (k, len(made), error, refusal)
        if why is None:
            theirs, why = hm_file(stream, wd)
            if why is None and theirs != md5:
                why = 'the streaming decoder makes another file than HM'
        if why is not None:
            return ('moves', v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', 'seed %d: %s' % (seed, why))
        pictures, words = pictures + len(made), words + w
    return done('moves', v, '20 streams, %d pictures, %d words' % (pictures, words))


class Seeds:
    """ten random streams"""
    folder = 'random'

    def __init__(self, k):
        self.seeds = range(1 + k * SEEDS, 1 + (k + 1) * SEEDS)
        self.name = 'random-%d' % self.seeds[0]


class Variety:
    """what all of the random streams are between them: those that the other cases judge, and no others"""
    folder, name = 'random', 'random-variety'

    def __init__(self, cases):
        self.seeds = [seed for c in cases for seed in c.seeds]


def randoms(kind, sec):
    """the cases of a section of random streams, the longest first"""
    cases = [kind(k) for k in range(CASES[sec] - 1)]
    return [Variety(cases)] + cases


def varied(sec, v, sums, had, streams, things, lack=()):
    """the verdict of a section's variety: as many different streams as it says it judges, with as many things between them as
    when the figure was written down. More are no better than less: then the streams are others, and it is to be looked at"""
    what = '%d different streams of %d, %d things of %d' % (len(sums), streams, len(had), things)
    if len(sums) != streams or len(had) != things or lack:
        return (sec, v.name, 'REGRESSED', what + ''.join(', no block that goes wrong by "%s"' % x for x in lack))
    return (sec, v.name, 'MATCHED', '%d different streams, %d things' % (streams, things))


def random_case(v):
    ref = sys.modules['h265_data_ref']
    if not os.path.exists(ref.SPEC):
        return ('random', v.name, 'SKIPPED', "no text of the standard (scripts/refs/h265_hm.py says what it is)")
    tables, words, segs = ref.Tables(), 0, 0
    if isinstance(v, Variety):
        sums, things = set(), set()
        for seed in v.seeds:
            stream, _, pic, _, _ = ref.random_stream(seed, tables)
            sums.add(hashlib.sha256(stream).digest())
            things |= pic.seen
        return varied('random', v, sums, things, (CASES['random'] - 1) * SEEDS, THINGS)
    for seed in v.seeds:
        stream, written, _, _, _ = ref.random_stream(seed, tables)
        wd = os.path.join(WORK, 'random-' + v.name)
        why, n, w = data_case(v, stream, stream, wd)
        if why is None:
            hm, why = hm_sums(stream, os.path.join(wd, 'build', 'judged.265'))
            if why is None and [(a, summed(c.words), summed(c.values)) for a, c, *_ in written] != [(x[1], *x[3:]) for x in hm]:
                why = 'HM does not read what was written'
        if why is not None:
            return ('random', v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', 'seed %d: %s' % (seed, why))
        segs, words = segs + n, words + w
    return done('random', v, '%d segments, %d words' % (segs, words))


def layer(u):
    """nuh_layer_id"""
    return (u[0] & 1) << 5 | u[1] >> 3


def raw_units(stream):
    return [u.rstrip(b'\0') for u in stream.split(b'\0\0\1')[1:]]


def apart(unit):
    """HM keeps some SEI units until it has read the slice they stand by, and reads them then: no unit begins there"""
    i = next((i for i, e in enumerate(unit) if e[0] == 'payload_type'), 0)
    return [unit[:i], unit[i:]] if i else [unit]


def once(units):
    """HM finds where a picture ends by the first segment of the next, and reads that one's header again: each first
    segment but the stream's first is there twice, whole or as far as HM read it, then whole"""
    out, begun, i = [], False, 0
    while i < len(units):
        if units[i][0] == 'slice' and units[i][1][0][2] == 1:
            n = len(units[i][1])
            if begun and i + 1 < len(units) and units[i + 1][1][:n] == units[i][1]:
                i += 1
            begun = True
        out.append(units[i])
        i += 1
    return out


def whole_hashes(unit):
    """HM reads a picture's CRC and checksum a byte at a time"""
    size = {'picture_crc': 2, 'picture_checksum': 4}.get(unit[1][0]) if len(unit) > 1 else None
    if size is None:
        return unit
    out = unit[:1]
    for i in range(1, len(unit), size):
        v = 0
        for e in unit[i:i + size]:
            v = (v << 8) | e[2]
        out.append((unit[i][0], 8 * len(unit[i:i + size]), v))
    return out


def hm_kinds(units):
    """HM's reading as [(kind, what of its elements is compared)], a unit once"""
    units = [(KINDS[u[0][0]], u) for w in units for u in apart(w) if u and u[0][0] in KINDS]
    units = [(t, compared(t, extension_bits(joined(u)))) for t, u in once(units)]
    return [(t, whole_hashes(u)) for t, u in units if u]


def ff_units(path):
    """ffmpeg's reading: a list of (kind, elements as (position, name, length, value)), None without ffmpeg.
    Its Extradata block, where the demuxer repeats the first parameter sets, counts only where no packet follows: of a
    stream it does not decode (TSUNEQBD_A) it reads that much."""
    try:
        r = subprocess.run(['ffmpeg', '-hide_banner', '-v', 'debug', '-f', 'hevc', '-i', path, '-c', 'copy', '-bsf:v',
                            'trace_headers', '-f', 'null', '-'], capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL,
                           timeout=TIMEOUT)
    except FileNotFoundError:
        return None
    out, preamble, extradata, unit = [], [], False, None
    for line in r.stderr.splitlines():
        m = re.match(r'^\[trace_headers @ [^\]]+\] (.*)$', line)
        if m is None:
            continue
        body = m.group(1).strip()
        e = re.match(r'^(\d+)\s+(\S+)\s+([01]+)\s+=\s+(-?\d+)$', body)
        if e is None:
            if body == 'Extradata':
                extradata = True
            elif body.startswith('Packet:'):
                extradata = False
            if body == 'Decoded Picture Hash':   # (a title inside its SEI unit)
                continue
            unit = None
            if body in FF_KINDS:
                unit = []
                (preamble if extradata else out).append((FF_KINDS[body], unit))
        elif unit is not None and int(e.group(1)) >= 16:   # (the unit's header is not in drishti's trace)
            name = e.group(2).split('[')[0]
            unit.append((int(e.group(1)), OTHER_NAMES.get(name, name), len(e.group(3)), int(e.group(4))))
    return out or preamble


def sets_first(stream):
    """the stream with its VPSs first, then its SPSs, then its PPSs, then the rest"""
    units = raw_units(stream)
    units.sort(key=lambda u: ORDER.get(kind((u[0] >> 1) & 63), 3))
    return b''.join(b'\0\0\0\1' + u for u in units)


def ours(v, stream, sec):
    """drishti's reading: (a list of (NAL unit type, elements as (position, name, value), error or None, its lines on
    reference pictures, nuh_layer_id), None), or (None, why not); the stream lies at .../build/h265-input.265 of the case's directory"""
    wd = os.path.join(WORK, sec + '-' + v.name)
    shutil.rmtree(wd, ignore_errors=True)
    r = driven(PROG, stream, wd)
    said = r.stdout.strip().split('\n')[-1]
    m = re.match(r'SUMMARY nals=(\d+) .*errors=(\d+)$', said)
    if r.returncode != 0 or m is None:
        return None, 'the driver ended with exit %d: %s' % (r.returncode, said[-160:])
    out = []
    with open(os.path.join(wd, 'build', 'h265-trace.txt')) as f:
        for line in f:
            if line.startswith('# nal '):
                out.append([int(line.split()[3]), [], None, [], int(line.split()[4])])
            elif line.startswith('# error '):
                out[-1][2] = int(line.split()[2])
            elif line.startswith('#'):
                out[-1][3].append(line.strip())
            else:
                pos, name, value = line.split()
                out[-1][1].append((int(pos), name, int(value)))
    if len(out) != int(m.group(1)) or sum(u[2] is not None for u in out) != int(m.group(2)):
        return None, 'the trace has %d units, the driver says %s' % (len(out), said)
    return out, None


def first_difference(a, b):
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return 'element %d: %s, drishti %s' % (i, a[i] if i < len(a) else 'no more', b[i] if i < len(b) else 'no more')


def case(v, sec):
    if sec == 'scope':
        return scope_case(v)
    if sec == 'random':
        return random_case(v)
    if sec == 'drawn':
        return drawn_case(v)
    if sec == 'order':
        return order_case(v)
    if sec == 'moves':
        return moves_case(v)
    if sec == 'layers':
        return layers_case(v)
    if sec == 'x265':
        return x265_case(v)
    if sec == 'damaged':
        return damaged_case(v)
    stream, why = v.stream()
    if stream is None:
        return (sec, v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
    if sec == 'data':
        why, n, words = data_case(v, stream, judged(v, stream), os.path.join(WORK, sec + '-' + v.name))
        if why is not None:
            return (sec, v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
        if n == 0:
            return (sec, v.name, 'REGRESSED', 'cannot judge: no slice')
        return done(sec, v, '%d segments, %d words' % (n, words))
    if sec == 'decode':
        return decode_case(v, stream)
    if sec == 'pictures':
        why, hm = pictures_case(stream, judged(v, stream), os.path.join(WORK, sec + '-' + v.name))
        if why is None and not hm:
            why = 'cannot judge: no picture'
        if why is not None:
            return (sec, v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
        return done(sec, v, '%d pictures' % len(hm))
    mine, why = ours(v, stream, sec)
    if mine is None:
        return (sec, v.name, 'REGRESSED', why)
    failed = [(k, u[0], u[2]) for k, u in enumerate(mine) if u[2] is not None]
    if failed:
        return (sec, v.name, 'REGRESSED', 'unit %d (type %d) does not parse: error %d' % failed[0])
    if sec == 'refs':
        theirs, why = hm_units(v, judged(v, stream))
        if theirs is not None:
            theirs = [u for u in hm_kinds(theirs) if u[0] in ('SPS', 'PPS', 'slice')]
            why, n = refs_case(v, stream, mine, theirs)
        if why is not None:
            return (sec, v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
        if n == 0:
            return (sec, v.name, 'REGRESSED', 'cannot judge: no picture')
        return done(sec, v, '%d lines' % n)
    mine = [(kind(u[0]), u[1]) for u in mine if kind(u[0]) and u[1]]
    if v.folder in LAYERED:   # (what sps_multilayer_extension( ) and pps_multilayer_extension( ) say is for layers)
        mine = [(t, to_extensions(u)) for t, u in mine if t != 'VPS']
    if sec == 'hm':
        theirs, why = hm_units(v, judged(v, stream))
        if theirs is None:
            return (sec, v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
        theirs = hm_kinds(theirs)
        pairs = [(t, u, measured(m[1], u), m[0]) for (t, u), m in zip(theirs, mine)]
    else:
        path = os.path.join(WORK, sec + '-' + v.name, 'build', 'h265-input.265')
        if v.name in FF_SORTED:
            with open(path, 'wb') as f:
                f.write(sets_first(stream))
            mine.sort(key=lambda u: ORDER.get(u[0], 3))
        if v.name in FF_SETS_ONLY:
            mine = [u for u in mine if u[0] in ORDER]
        elif v.folder in LAYERED:
            with open(path, 'wb') as f:
                f.write(judged(v, stream))
        theirs = ff_units(path)
        if theirs is None:
            return (sec, v.name, 'SKIPPED', 'no ffmpeg')
        theirs = [(t, compared(t, positioned(u), 1)) for t, u in theirs]
        if v.folder in LAYERED:
            theirs = [(t, to_extensions(u)) for t, u in theirs]
        theirs = [(t, u) for t, u in theirs if u]
        pairs = [(t, u, m[1], m[0]) for (t, u), m in zip(theirs, mine)]
    if v.folder in LAYERED:   # (each has VPSs of its own: judged( ))
        theirs = [u for u in theirs if u[0] != 'VPS']
        pairs = [(t, u, m[1] if sec == 'ff' else measured(m[1], u), m[0]) for (t, u), m in zip(theirs, mine)]
    if len(theirs) != len(mine):
        return (sec, v.name, 'REGRESSED', '%d units, drishti %d' % (len(theirs), len(mine)))
    if not pairs:
        return (sec, v.name, 'REGRESSED', 'cannot judge: nothing to compare')
    n = 0
    for k, (t, u, m, mt) in enumerate(pairs):
        if t != mt or u != m:
            return (sec, v.name, 'REGRESSED', 'unit %d (%s, drishti %s), %s' % (k, t, mt, first_difference(u, m)))
        n += len(u)
    return done(sec, v, '%d units, %d elements' % (len(pairs), n))


RANGE_TOOLS = {
    'SPS': ('transform_skip_rotation_enabled_flag', 'transform_skip_context_enabled_flag', 'implicit_rdpcm_enabled_flag',
            'explicit_rdpcm_enabled_flag', 'extended_precision_processing_flag', 'intra_smoothing_disabled_flag',
            'high_precision_offsets_enabled_flag', 'persistent_rice_adaptation_enabled_flag',
            'cabac_bypass_alignment_enabled_flag'),
    'PPS': ('log2_max_transform_skip_block_size_minus2', 'cross_component_prediction_enabled_flag',
            'chroma_qp_offset_list_enabled_flag', 'log2_sao_offset_scale_luma', 'log2_sao_offset_scale_chroma')}


SCREEN_TOOLS = {
    'SPS': ('sps_curr_pic_ref_enabled_flag', 'palette_mode_enabled_flag', 'motion_vector_resolution_control_idc',
            'intra_boundary_filtering_disabled_flag', 'intra_boundary_filtering_disable_flag'),
    'PPS': ('pps_curr_pic_ref_enabled_flag', 'residual_adaptive_colour_transform_enabled_flag')}


def refusal(sps, pps):
    """why a picture under these sets is outside Main, Main Still Picture and Main 10, None when it is not: by the tools
    that are on, not by an extension being there (A.3.2, A.3.3)"""
    if sps.get('general_profile_space'):
        return 'profile-space'
    if any(sps.get(x) for x in SCREEN_TOOLS['SPS']) or any(pps.get(x) for x in SCREEN_TOOLS['PPS']):
        return 'screen-content'
    if sps.get('chroma_format_idc') != 1:
        return 'chroma-format'
    if max(sps.get('bit_depth_luma_minus8'), sps.get('bit_depth_chroma_minus8')) > 2:
        return 'bit-depth'
    if any(sps.get(x) for x in RANGE_TOOLS['SPS']) or any(pps.get(x) for x in RANGE_TOOLS['PPS']):
        return 'range-extension'
    return None


def slice_pps(u):
    """(first_slice_segment_in_pic_flag, slice_pic_parameter_set_id) of a slice segment's unit (7.3.6.1)"""
    b = ''.join('%08d' % int(bin(x)[2:]) for x in u[2:10])
    at = 2 if 16 <= (u[0] >> 1) & 63 < 24 else 1
    zeros = b.index('1', at) - at
    return b[0] == '1', int(b[at + zeros:at + 2 * zeros + 1], 2) - 1


# a VPS of one layer and seven sub-layers, but for its id (Main; vps_extension_flag 0)
PLAIN_VPS = bytes.fromhex('0c0cffff016000000300900000030000030078000015c090')


def judged(v, stream):
    """the stream as the judges are given it: of one with layers above the base the units of the base layer, whose
    pictures are all a decoder of version 1 decodes (7.4.2.2), and a plain VPS for each, for HM and ffmpeg both stop at
    extensions of the VPS they have no use for"""
    if v.folder not in LAYERED:
        return stream
    out = []
    for u in raw_units(stream):
        if not layer(u):
            if (u[0] >> 1) & 63 == 32:
                u = u[:2] + bytes([(u[2] & 0xF0) | PLAIN_VPS[0]]) + PLAIN_VPS[1:]
            out.append(b'\0\0\0\1' + u)
    return b''.join(out)


def sets_read(raw, path):
    """{unit: its elements} of the SPSs and PPSs among raw's (kind, unit), as ffmpeg reads them from the file `path`, made
    of these units; {} when it does not read each of them; None without ffmpeg"""
    with open(path, 'wb') as f:
        f.write(b''.join(b'\0\0\0\1' + u for _, u in raw))
    read = ff_units(path)
    if read is None:
        return None
    unit = sys.modules['h265_slice_ref'].Unit
    read = [(k, unit([(p, name, value) for p, name, _, value in e])) for k, e in read if k in ('SPS', 'PPS')]
    sets = [(k, u) for k, u in raw if k in ('SPS', 'PPS')]
    if [k for k, _ in read] != [k for k, _ in sets]:
        return {}
    return {u: x for (_, u), (_, x) in zip(sets, read)}


def sets_ff(stream, path):
    """{unit: its elements} of a stream's SPSs and PPSs as ffmpeg reads them; None without ffmpeg, {} where it does not
    read them all. Of a stream whose depth it does not decode it reads the sets before the first slice and no more: it
    is given each stretch from sets to slices on its own then"""
    raw = [(kind((u[0] >> 1) & 63), u) for u in raw_units(stream)]
    read = sets_read(raw, path)
    if read is None or read:
        return read
    at, lead = 0, []
    for i in range(1, len(raw) + 1):
        if i == len(raw) or (raw[i][0] in ORDER and raw[i - 1][0] not in ORDER):
            now = raw[at:i]
            if any(k == 'SPS' for k, _ in now):
                lead = [x for x in now if x[0] in ('VPS', 'SPS')]
            else:   # (PPSs of an SPS before)
                now = lead + now
            part = sets_read(now, path)
            if not part and any(k in ('SPS', 'PPS') for k, _ in now):
                return {}
            read.update(part)
            at = i
    return read


def sets_hm(v, stream):
    """the same as HM reads them; {} where it does not"""
    read, _ = hm_units(v, stream)
    unit = sys.modules['h265_slice_ref'].Unit
    read = [(k, unit([(0, name, value) for name, _, value in e])) for k, e in hm_kinds(read or []) if k in ('SPS', 'PPS')]
    raw = [(kind((u[0] >> 1) & 63), u) for u in raw_units(stream)]
    raw = [(k, u) for k, u in raw if k in ('SPS', 'PPS')]
    if [k for k, _ in read] != [k for k, _ in raw]:
        return {}
    return {u: x for (_, u), (_, x) in zip(raw, read)}


def refusals(stream, known):
    """[(NAL unit type, why it is refused or None)] of each slice segment, `known` the reading of its SPSs and PPSs"""
    raw = [(kind((u[0] >> 1) & 63), u) for u in raw_units(stream)]
    out, spss, ppss, why = [], {}, {}, None
    for k, u in raw:
        if k == 'SPS':
            spss[known[u].get('sps_seq_parameter_set_id')] = known[u]
        elif k == 'PPS':
            ppss[known[u].get('pps_pic_parameter_set_id')] = known[u]
        elif k == 'slice':
            first, pps = slice_pps(u)
            if first:
                pps = ppss[pps]
                why = refusal(spss[pps.get('pps_seq_parameter_set_id')], pps)
            out.append(((u[0] >> 1) & 63, why))
    return out


def scope_case(v):
    if v.expect == 'decodes':
        said = []
        for sec in ('hm', 'refs', 'data', 'pictures') if FF_NOT & {v.name, v.folder} else ('hm', 'ff', 'refs', 'data', 'pictures'):
            r = case(v, sec)
            if r[2] != 'MATCHED':
                return ('scope', v.name, r[2], '%s: %s' % (sec, r[3]))
            said.append(r[3])
        stream, _ = v.stream()
        wd = os.path.join(WORK, 'scope-' + v.name)
        n, md5, error, refusal, why = decoded(stream, wd)
        if why is None and (error, refusal) == (0, 'none'):
            theirs, why = hm_file(judged(v, stream), wd)
            if why is None and (md5 != theirs or not n):
                why = 'the streaming decoder makes another file than HM'
            said.append('%d pictures out' % n)
        elif why is None:
            why = 'the streaming decoder: error %d, refusal %s' % (error, refusal)
        if why is not None:
            return ('scope', v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
        return done('scope', v, 'decodes: ' + ', '.join(said[-3:]))
    stream, why = v.stream()
    if stream is None:
        return ('scope', v.name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
    mine, why = ours(v, stream, 'scope')
    if mine is None:
        return ('scope', v.name, 'REGRESSED', why)
    if v.expect == 'nothing':
        odd = [u[0] for u in mine if u[2] is not None or (kind(u[0]) == 'slice' and not u[4])]
        if odd or any(kind((u[0] >> 1) & 63) == 'slice' for u in raw_units(judged(v, stream))):
            return ('scope', v.name, 'REGRESSED', 'units of the base layer: types %s' % odd)
        n, _, error, refusal, why = decoded(stream, os.path.join(WORK, 'scope-' + v.name))
        if why is not None or n or error != 62:   # (H265_ERR_NO_IRAP)
            return ('scope', v.name, 'REGRESSED', why or 'the streaming decoder: %d pictures, error %d' % (n, error))
        return done('scope', v, 'no picture in the base layer, and the flush says so')
    known = sets_ff(judged(v, stream), os.path.join(WORK, 'scope-' + v.name, 'build', 'h265-input.265'))
    if known is None:
        return ('scope', v.name, 'SKIPPED', 'no ffmpeg')
    if not known:
        return ('scope', v.name, 'REGRESSED', 'cannot judge: ffmpeg does not read its parameter sets')
    theirs = refusals(judged(v, stream), known)
    failed = [(k, u[0], u[2]) for k, u in enumerate(mine) if u[2] is not None and kind(u[0]) != 'slice']
    if failed:
        return ('scope', v.name, 'REGRESSED', 'unit %d (type %d) does not parse: error %d' % failed[0])
    said = [(u[0], u[3][0][len('# refused '):] if u[2] == 7 and len(u[3]) == 1 else None) for u in mine if kind(u[0]) == 'slice'
            and not u[4]]
    if not said or said != theirs:
        return ('scope', v.name, 'REGRESSED', first_difference(theirs, said))
    reasons = ' '.join(dict.fromkeys(str(w) for _, w in said))
    if reasons != v.expect:
        return ('scope', v.name, 'REGRESSED', 'refused for %s, the table says %s' % (reasons, v.expect))
    n, _, error, refusal, why = decoded(stream, os.path.join(WORK, 'scope-' + v.name))
    if why is not None or (n, error, refusal) != (0, UNSUPPORTED, v.expect.split()[0]):
        return ('scope', v.name, 'REGRESSED', why or 'the streaming decoder: %d pictures, error %d, refusal %s' % (n, error, refusal))
    return done('scope', v, '%d segments refused: %s' % (len(said), reasons))


def done(sec, v, what):
    if os.environ.get('H265_CONF_KEEP') != '1':
        shutil.rmtree(os.path.join(WORK, sec + '-' + v.name), ignore_errors=True)
    return (sec, v.name, 'MATCHED', what)


def compared(t, unit, at=0):
    """what of a unit of kind t is compared; an element's name stands at `at`"""
    return [e for e in unit if (e[at] in HASHES if t == 'SEI' else e[at] not in DROPPED)]


def to_extensions(unit):
    """a parameter set's elements (position, name, value) up to its extension flags"""
    i = next((i for i, e in enumerate(unit) if re.match(r'[sp]ps_extension_4bits$', e[1])), len(unit))
    return unit[:i + 1]


def measured(unit, theirs):
    """drishti's elements (position, name, value) as HM's are, (name, length, value): a length is the way to the next
    position. Nothing stands behind the last to measure it by: it is given the length HM's has."""
    ends = [e[0] for e in unit[1:]] + ([unit[-1][0] + theirs[-1][1]] if unit and theirs else [0])
    return [(name, end - pos, value) for (pos, name, value), end in zip(unit, ends) if name != ALIGNMENT]


def positioned(unit):
    """ffmpeg's elements as drishti's trace has them: (position, name, value), the 43 bits joined, the end left out"""
    out, i = [], 0
    while i < len(unit):
        pos, name, n, v = unit[i]
        i += 1
        if name in DROPPED:
            continue
        out.append((pos, name, v))
        m = re.match(r'(general|sub_layer)_frame_only_constraint_flag$', name)
        if m and i < len(unit):
            at, v, n = unit[i][0], 0, 0
            while n < 43 and i < len(unit):
                v, n, i = (v << unit[i][2]) | unit[i][3], n + unit[i][2], i + 1
            out.append((at, m.group(1) + '_constraint_43bits', v))
    return out


def main():
    sections = os.environ.get('H265_CONF_SECTIONS', ','.join(CASES)).split(',')
    unknown = [s for s in sections if s not in CASES]
    if unknown:
        print('h265 conformance: no section %s (there are %s)' % (', '.join(unknown), ', '.join(CASES)))
        return 1
    only = os.environ.get('H265_CONF_ONLY', '')
    os.makedirs(WORK, exist_ok=True)
    for prog, how, source in ((PROG, [], 'h265-conformance'), (PROG_BINS, ['-D', 'H265_TRACE_BINS'], 'h265-conformance'),
                              (PROG_PICTURES, [], 'h265-pictures'), (PROG_DECODE, [], 'h265-decode')):
        if os.path.exists(prog):   # (a build that says it is done and writes nothing must not leave the last one's)
            os.remove(prog)
        b = subprocess.run(['cyrius', 'build'] + how + ['programs/%s.cyr' % source, prog], cwd=ROOT, capture_output=True,
                           text=True)
        if b.returncode != 0 or not os.path.exists(prog):
            print('h265 conformance: driver build FAILED\n' + b.stdout[-2000:] + b.stderr[-2000:])
            return 1
    hm = load('h265_hm', 'scripts', 'refs', 'h265_hm.py')
    if os.path.exists(HM) and not hm.current(os.path.dirname(HM)):   # (a changed patch is not judged by the HM of the one before)
        print('h265 conformance: ref/hm/bin is not the HM scripts/refs/h265_hm.py makes now: run `scripts/refs/h265_hm.py build`')
        return 1
    why = load('h265_spec_text', 'scripts', 'h265-spec-text.py').missing() if {'random', 'drawn', 'order', 'moves'} & set(sections) else None
    if why and why[0] == 'bad':   # (the ports read their tables from it: another edition's are others, or none)
        print('h265 conformance: ' + why[1])
        return 1
    load('h265_data_ref', 'scripts', 'refs', 'h265_data_ref.py')
    load('h265_pic_ref', 'scripts', 'refs', 'h265_pic_ref.py')
    load('h265_out_ref', 'scripts', 'refs', 'h265_out_ref.py')
    load('h265_inter_ref', 'scripts', 'refs', 'h265_inter_ref.py')
    load('h265_slice_ref', 'scripts', 'refs', 'h265_slice_ref.py')
    load('h265_refs_ref', 'scripts', 'refs', 'h265_refs_ref.py')
    vectors = [v for v in manifest() if re.search(only, v.name)]
    vectors.sort(key=lambda v: -v.size)   # the longest first: the last to end is then a short one
    beyond = [v for v in manifest(BEYOND, Beyond) if re.search(only, v.name)]
    drawn = [v for v in randoms(Seeds, 'random') if re.search(only, v.name)]
    lower = [Lower(v, t) for v in vectors + [b for b in beyond if b.expect == 'decodes'] for t in range(v.layers - 1)]
    of = {'damaged': [v for v in seeds() if re.search(only, v.name)], 'layers': lower, 'x265': [v for v in map(Encoded, encodes()) if re.search(only, v.name)], 'scope': beyond, 'random': drawn, 'drawn': drawn,
          'order': [v for v in randoms(Orders, 'order') if re.search(only, v.name)],
          'moves': [v for v in randoms(Moves, 'moves') if re.search(only, v.name)]}
    jobs = [(case, (v, s)) for s in CASES if s in sections for v in of.get(s, vectors)]
    if jobs and all(isinstance(v, Variety) for _, (v, _) in jobs):   # (they count the ports' streams)
        print('h265 conformance: nothing of drishti is asked (%s)' % ', '.join(v.name for _, (v, _) in jobs))
        return 1
    results = lib.run(jobs, int(os.environ.get('H265_CONF_JOBS', str(os.cpu_count() or 4))))
    partial = None
    if set(sections) != set(CASES):
        partial = 'sections ' + ','.join(sections)
    if only:
        partial = 'H265_CONF_ONLY=' + only + (', ' + partial if partial else '')
    return lib.verdict('h265 conformance', results, {s: CASES[s] for s in sections}, partial,
                       os.environ.get('H265_CONF_ALLOW_SKIP') == '1')


if __name__ == '__main__':
    sys.exit(main())
