#!/usr/bin/env -S python3 -P
"""drishti VP8 conformance gate (0.11.0): VP8 streams drishti did NOT produce, judged by decoders drishti had no hand in: libvpx, the
reference decoder (scripts/refs/vpx_ref.py builds it in ref/), and ffmpeg's own, which shares nothing with it.

The streams are the 62 that libvpx's own suite decodes, every one in drishti's scope: tests/vp8/vectors.tsv pins each and the .md5
beside it, an MD5 for each picture that is shown (scripts/vpx-manifest.py made it).

SECTIONS:
  tables   the tables of src/vp8_prob.cyr are what scripts/refs/vp8_ref.py takes from the RFC's text.
  decode   every stream through the streaming decoder: each picture has its published MD5, and nothing stops it; and once more in
           memory full of garbage, what the decoder frees poisoned.
  bools    every stream, by a driver that says what it reads (VBOOL_TRACE): every bool of every partition with its probability is the
           one libvpx reads there, and so is every frame, whole macroblocks of it, those that are not shown too, and the golden, the
           altref and the last picture behind it.
  random   2,000 streams of small pictures, fifty a case, drawn by a port of the RFC's decoding process (scripts/refs/vp8_ref.py) for what
           the 62 do not have. The port says which bools it wrote and what the pictures are (scripts/refs/vp8_pic_ref.py): drishti has all of
           those; libvpx has them too, as in `bools`, and ffmpeg has the pictures. Where one of these two is known to read something
           otherwise than the RFC's own decoder (`said` in the port says what and why) it is not asked. One case more counts what the port saw
           happen in all of them, and how many rest on the port alone: no more and no less than when the figures were written down.
  damaged  the 14 streams of tests/vp8/seeds, each 60 times with bits turned and frames cut, lost or exchanged: the port says which
           frames are to be refused, and drishti refuses those and no other; what it decodes, put together again, is judged as in `random`.
  large    the same of 12 streams whose pictures are up to 16,383 samples wide or high, two a case; in some of them vectors add up until
           16 bits do not hold them, and the section is red without.
  invalid  the streams libvpx is tested to refuse without harm (tests/vp8/invalid.tsv), judged as `damaged`'s are.
  joined   12 files of three to five of the 62 one behind the other, all but the last cut off somewhere, of more than one size: one
           decoder goes through each file, every picture has the MD5 published for it, and every line is libvpx's.
  vpxenc   clips of ffmpeg's sources encoded here by libvpx's own encoder at each of its speeds and with each of its tools: the port reads
           and makes them, and all is judged as in `random`. A clip whose stream has not what it is there for is none.
  rewrite  every stream of the 62, and 500 drawn ones, read to what its frames say and written again by drishti's writers (src/vp8_write.cyr):
           libvpx makes the same pictures of it, shown or not, and refers to the same ones. How many frames have the very bytes that the other
           encoder wrote is said, and in the 62 it is no fewer than when the figure was written down.
  enc      drishti's own encoder (src/vp8_enc.cyr, 0.11.5) over drawn clips of ffmpeg's sources, of every size and setting, twelve a case,
           key frames and pictures predicted from one, two or three others, and over a few large ones: libvpx (every bool, and every picture with those not shown), ffmpeg and drishti's decoder have the
           encoder's reconstruction, picture for picture; the small ones are judged choice by choice too (scripts/refs/vp8_enc_ref.py: whether it
           chose what costs least, and found each vector that its search has to find); each frame's header has what was asked for; and the
           encoder's memory is bounded. Between them the clips have every kind of macroblock and of frame there is (`enc-all`).
  rate     its rate control (0.11.8): streams with a target, in every mode, of ffmpeg's sources and of footage out of the 62, judged as enc's
           are; and the index of every frame, the trial, and each attempt that was given up are those that a second controller comes to
           over the stream's own sizes (scripts/refs/vpx_rate_ref.py); the same pictures at the same indices, with no target, are the
           same bytes; the bits are the target's, or the index is the last there is on the way to it; and no buffer runs dry but for a
           key frame. `rate-model`: the model is the fit of the measured curves, and the steps are the RFC's.
  bd       its compression (0.11.8): eight clips of footage at four targets each, beside vpxenc's two passes at the same (scripts/vpx-bd.py). `bd-all`: over all
           of them drishti needs no more bits at equal PSNR, of no clip a quarter more, and of each what it needed when its figure was pinned.

A CASE THAT DID NOT RUN IS NOT A PASS (scripts/conflib.py): each ends MATCHED, REGRESSED or SKIPPED, and one that could not be judged is
REGRESSED.

EXIT: 0 = every case ran and matched; 1 = a regression or an unjudgeable case; 2 = no regression, but something was skipped (no network for
a stream, no ffmpeg, no libvpx, no text of the RFC). VP8_CONF_ALLOW_SKIP=1 accepts a partial run (exit 0).

ENVIRONMENT:
  VP8_CONF_ONLY      a regex: run only the cases whose name matches
  VP8_CONF_SECTIONS  comma list of tables,decode,bools,random,damaged,large,invalid,joined,vpxenc,rewrite,enc,rate,bd (default all)
  VP8_CONF_JOBS      parallel cases (default: the CPU count)
  VP8_CONF_KEEP=1    keep the work directories (build/vp8-conformance/)
"""
import hashlib
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))


def load(name, *path):
    if name in sys.modules:
        return sys.modules[name]
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = importlib.util.module_from_spec(sp)
    sys.modules[name] = m
    sp.loader.exec_module(m)
    return m


lib = load('conflib', 'scripts', 'conflib.py')
bd = load('vpx_bd', 'scripts', 'vpx-bd.py')
ref = load('vp8_ref', 'scripts', 'refs', 'vp8_ref.py')
pic = load('vp8_pic_ref', 'scripts', 'refs', 'vp8_pic_ref.py')
vpx = load('vpx_ref', 'scripts', 'refs', 'vpx_ref.py')
choices = load('vp8_enc_ref', 'scripts', 'refs', 'vp8_enc_ref.py')
rates = load('vpx_rate_ref', 'scripts', 'refs', 'vpx_rate_ref.py')
WORK = os.path.join(ROOT, 'build', 'vp8-conformance')
SEEDS_AT = os.path.join(ROOT, 'tests', 'vp8', 'seeds')
VDIR = os.path.join(ROOT, 'build', 'vpx-vectors')
PROG = os.path.join(ROOT, 'build', 'drishti-vp8-conformance')
PROG_AGAIN = os.path.join(ROOT, 'build', 'drishti-vp8-rewrite')
PROG_ENC = os.path.join(ROOT, 'build', 'drishti-vp8-enc')
PROG_BOOLS = os.path.join(ROOT, 'build', 'drishti-vp8-bools')   # the same with VBOOL_TRACE
URL = 'https://storage.googleapis.com/downloads.webmproject.org/test_data/libvpx/'
CASES = {'tables': 1, 'decode': 62, 'bools': 62, 'random': 41, 'damaged': 14, 'large': 6, 'invalid': 5, 'joined': 12, 'vpxenc': 92, 'rewrite': 73, 'enc': 55, 'rate': 16, 'bd': 33}
SEEDS = 50       # random streams a case, of all but the last
LARGE = 2
REDRAWN = 10
OWN = 12         # clips a case of drishti's encoder
JUDGED = 90      # up to so many macroblocks, each as often as pictures it may be predicted from, each choice of a clip is judged
SAME = 1600      # frames of the 62 that drishti's writers make byte for byte again
HURT = 60        # damaged streams a case
THINGS = 637     # what the 2,000 have between them, as the port counts it (Stream.saw), no more and no less
PORT = 1         # and how many of them rest on it alone: libvpx and ffmpeg are both known to read them otherwise
SHORT = 30       # pictures: a stream of more is not joined to others
JOINED = 12
TIMEOUT = 300    # seconds a program may take over one stream
ENCODER = os.path.join(vpx.PLAIN, 'vpxenc')


class Vector:
    def __init__(self, line):
        self.name, self.sha, self.md5_sha, n = line.rstrip('\n').split('\t')
        self.pictures = int(n)

    def files(self):
        """(the stream, the MD5s of its pictures), or (None, why not)"""
        os.makedirs(VDIR, exist_ok=True)
        got = []
        for name, sha in ((self.name, self.sha), (self.name + '.md5', self.md5_sha)):
            path, why = lib.fetch(VDIR, name, sha, URL + name)
            if path is None:
                return None, why
            got.append(path)
        with open(got[1]) as f:
            sums = [x.split()[0] for x in f]
        return (got[0], sums), None


class Seeds:
    def __init__(self, kind, k, n):
        self.kind, self.seeds, self.name = kind, range(k * n, (k + 1) * n), '%s-%d' % (kind, k)


class Whole:
    def __init__(self, name):
        self.name = name


class Invalid:
    def __init__(self, line):
        self.name, self.sha = line.rstrip('\n').split('\t')

    def file(self):
        return lib.fetch(VDIR, self.name, self.sha, URL + self.name)


class Joined:
    """three to five of the manifest's streams, by the number k; what a stream is like is for `kinds` to say"""
    def __init__(self, k):
        self.name, self.k = 'joined-%d' % k, k

    def parts(self, vectors, kinds):
        """([ stream, its MD5s, how many of its chunks ], None), or (None, why not): not all of one kind"""
        r = random.Random('joined %d' % self.k)
        vectors = [v for v in vectors if v.pictures <= SHORT]
        while True:
            out, kind = [], set()
            for v in r.sample(vectors, r.randint(3, 5)):
                files, why = v.files()
                if files is None:
                    return None, why
                with open(files[0], 'rb') as f:
                    data = f.read()
                chunks, k = kinds(data)
                kind.add(k)
                out.append([chunks, files[1], r.randint(1, len(chunks))])
            if len(kind) > 1:
                out[-1][2] = len(out[-1][0])
                return out, None


# Clips of ffmpeg's sources, which are the same every time
SOURCES = {'test': 'testsrc2=s={0}:r=25', 'zoom': 'mandelbrot=s={0}:r=25', 'life': 'life=s={0}:mold=10:r=25:ratio=0.3:seed=7:death_color=#C83232:life_color=#00ff00',
           'fade': 'testsrc2=s={0}:r=25,fade=out:2:10', 'cuts': 'testsrc2=s={0}:r=25,hue=h=90*floor(n/5),rotate=2*floor(n/5)', 'flat': 'gradients=s={0}:r=25:seed=3:speed=0.02:c0=red:c1=blue'}


class Clip:
    def __init__(self, name, source, size, options, has='', frames=12, pix='yuv420p'):
        self.name, self.source, self.size, self.options, self.has, self.frames, self.pix = name, source, size, options, has, frames, pix


def encoded(v, wd, codec):
    """(the stream that libvpx's encoder makes of the clip v, None), or (None, why not)"""
    at, (w, h) = os.path.join(wd, 'i.yuv'), v.size.split('x')
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', SOURCES[v.source].format(v.size), '-frames:v', str(v.frames), '-pix_fmt', v.pix, '-f', 'rawvideo', at],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    if r.returncode:
        return None, 'cannot judge: ffmpeg makes no clip'
    out = os.path.join(wd, 'clip.ivf')
    r = subprocess.run([ENCODER, '--codec=' + codec, '--ivf', '-q', '-y', '--threads=1', '--width=' + w, '--height=' + h, *v.options.split(), '-o', out, at], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    if r.returncode or not os.path.exists(out):
        return None, 'cannot judge: vpxenc makes no stream: ' + ' '.join(r.stderr.split())[-160:]
    with open(out, 'rb') as f:
        return f.read(), None


def lacks(v, had):
    """what the clip v is there for and its stream has not (NAME=VALUE), or has and is not to have (behind a !); None when all is well"""
    for x in v.has.split():
        if (x.lstrip('!') in had) == (x[0] == '!'):
            return 'cannot judge: the stream has %s%s' % ('' if x[0] == '!' else 'no ', x.lstrip('!'))
    return None


def clips():
    """What vpxenc makes: each speed at sizes of all kinds, then its tools one by one, with elements of a frame's header as ffmpeg names them, or hidden=1
    for a picture that is not shown. A stream of no options has none of those; where no header says whether an option was followed there is none."""
    out, sizes = [], '16x16 34x18 64x64 90x68 176x144 208x120 130x210 322x34 1x1 175x143'.split()
    speeds = ['--best'] + ['--good --cpu-used=%d' % n for n in range(6)] + ['--rt --cpu-used=-%d' % n for n in (1, 3, 4, 5, 6, 8, 10, 12, 16)]   # (behind --rt one above 0 goes by the clock)
    for k, speed in enumerate(speeds):
        for n in range(4):
            size = sizes[(k + 3 * n) % len(sizes)]
            out.append(Clip('%s-%s' % (speed.replace('--', '').replace(' cpu-used=', '').replace('-', ''), size), 'life' if size == '1x1' else list(SOURCES)[(k + n) % 6], size,
                            '%s --passes=%d --end-usage=cq --cq-level=%d --target-bitrate=%d' % (speed, 1 if speed[2] == 'r' else 1 + (k + n) % 2, (8, 20, 36, 56)[(k + n) % 4], (2000, 400, 100)[(k + 2 * n) % 3])))
    live = '--rt --cpu-used=-6 --end-usage=cbr --lag-in-frames=0 '
    for name, options, has in (
            ('version1', '--profile=1', 'profile=1 loop_filter_type=1'), ('version2', '--profile=2', 'profile=2'), ('version3', '--profile=3', 'profile=3 loop_filter_type=1'),
            ('parts2', '--token-parts=1', 'log2_token_partitions=1'), ('parts4', '--token-parts=2', 'log2_token_partitions=2'), ('parts8', '--token-parts=3', 'log2_token_partitions=3'),
            ('sharp1', '--sharpness=1', 'loop_filter_sharpness=1'), ('sharp7', '--sharpness=7', 'loop_filter_sharpness=7'),
            ('q0', '--min-q=0 --max-q=0', 'base_qindex=0 y2dc_delta_q=4'), ('q63', '--min-q=63 --max-q=63', 'base_qindex=127'),
            ('keys', '--kf-max-dist=3', ''), ('all-key', '--kf-max-dist=0', '!frame_type=1'), ('no-key', '--disable-kf', ''),
            ('resilient', '--error-resilient=1', 'refresh_entropy_probs=0'), ('partitions', '--error-resilient=2 --token-parts=2', 'refresh_entropy_probs=0'),
            ('resilient-both', '--error-resilient=3 --lag-in-frames=0', 'refresh_entropy_probs=0'), ('ssim', '--tune=ssim', ''),
            ('cbr', live + '--target-bitrate=100', 'segmentation_enable=1 update_segment_map=1'), ('screen', live + '--screen-content-mode=1', 'segmentation_enable=1'),
            ('screen2', live + '--screen-content-mode=2', 'segmentation_enable=1'), ('denoise', live + '--noise-sensitivity=4', 'segmentation_enable=1'),
            ('static', live + '--static-thresh=1000', ''), ('boost', live + '--gf-cbr-boost=100', 'segmentation_enable=1')):
        out.append(Clip(name, 'cuts' if 'key' in name else 'test', '176x144', options, has))
    out += [Clip('starved', 'cuts', '176x144', live + '--target-bitrate=30 --drop-frame=60 --buf-sz=200 --buf-initial-sz=100 --buf-optimal-sz=150', 'base_qindex=127', 30),   # (frames of no bytes, or none at all)
            Clip('resized', 'zoom', '208x176', '--resize-allowed=1 --resize-width=104 --resize-height=88', '')]
    for n, (source, size, options) in enumerate((('test', '176x144', '--lag-in-frames=16 --end-usage=vbr --target-bitrate=200'), ('life', '90x68', '--lag-in-frames=25 --good --cpu-used=1'),
                                                 ('zoom', '90x68', '--lag-in-frames=12 --good --cpu-used=1 --arnr-maxframes=7 --arnr-strength=5 --arnr-type=3'))):
        out.append(Clip('altref%d' % n, source, size, '--passes=2 --auto-alt-ref=1 ' + options, 'hidden=1 ref_frame_sign_bias_alternate=1 refresh_alternate_frame=1 refresh_last_frame=0', 30))
    return out


def manifest():
    with open(os.path.join(ROOT, 'tests', 'vp8', 'vectors.tsv')) as f:
        return [Vector(x) for x in f if not x.startswith('#')]


def invalid(codec):
    with open(os.path.join(ROOT, 'tests', codec, 'invalid.tsv')) as f:
        return [Invalid(x) for x in f if not x.startswith('#')]


def driven(prog, wd, stream, poison=False):
    """drishti's driver over the stream (its bytes, or a path): (the lines of its frames, the MD5 of each picture shown, the SUMMARY), or
    (None, what went wrong)"""
    build = os.path.join(wd, 'build')
    shutil.rmtree(build, ignore_errors=True)
    os.makedirs(build)
    at = os.path.join(build, 'vp8-input.ivf')
    if isinstance(stream, bytes):
        with open(at, 'wb') as f:
            f.write(stream)
    else:
        os.symlink(stream, at)
    if poison:
        open(os.path.join(build, 'vp8-poison'), 'w').close()
    r = subprocess.run([prog], cwd=wd, capture_output=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    last = r.stdout.decode('latin-1').strip().splitlines()[-1:]
    if r.returncode or not last or not last[0].startswith('SUMMARY used=%d ' % poison):   # (it says which memory it had)
        return None, 'the driver ended with exit %d: %s' % (r.returncode, last)
    with open(os.path.join(build, 'vp8-frames.txt')) as f:
        lines = f.read().splitlines()
    sums = []
    with open(os.path.join(build, 'vp8-out.yuv'), 'rb') as f:
        for line in lines:
            if line.startswith('F ') and line.split()[3] == '1':
                w, h = map(int, line.split()[5:7])
                n = w * h + 2 * ((w + 1) // 2) * ((h + 1) // 2)
                b = f.read(n)
                if len(b) != n:
                    return None, 'a picture is cut short'
                sums.append(hashlib.md5(b).hexdigest())
        if f.read(1):
            return None, 'more pictures than its lines say'
    return (lines, sums, last[0]), None


def first_difference(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return 'line %d: drishti %s, the other %s' % (i + 1, x, y)
    return None if len(a) == len(b) else '%d lines, the other %d' % (len(a), len(b))


def traced(wd, stream):
    """libvpx's lines of the stream"""
    out = os.path.join(wd, 'vpx.txt')
    if os.path.exists(out):
        os.remove(out)
    code = vpx.trace(stream, VPX_TRACE=out)
    if code or not os.path.exists(out):
        return None
    with open(out) as f:
        return f.read().splitlines()


def by_ffmpeg(stream):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-threads', '1', '-c:v', 'vp8', '-i', stream, '-map', '0:v:0', '-noautoscale', '-fps_mode', 'passthrough', '-f', 'framemd5', '-'],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    return [x.split(',')[-1].strip() for x in r.stdout.splitlines() if x and x[0] != '#']


def decode_case(v, wd):
    files, why = v.files()
    if files is None:
        return why
    for poison in (False, True):
        got, why = driven(PROG, wd, files[0], poison)
        if got is None:
            return why
        lines, sums, summary = got
        if not summary.endswith(' passed=0 error=0'):
            return summary
        wrong = [i for i, (a, b) in enumerate(zip(sums, files[1])) if a != b]
        if wrong or len(sums) != len(files[1]) or len(sums) != v.pictures:
            return '%d pictures of %d, the first wrong one %s%s' % (len(sums), v.pictures, wrong[:1], ', in used memory' if poison else '')
    return True, '%d pictures' % v.pictures


def bools_case(v, wd):
    files, why = v.files()
    if files is None:
        return why
    got, why = driven(PROG_BOOLS, wd, files[0])
    if got is None:
        return why
    theirs = traced(wd, files[0])
    if theirs is None:
        return 'libvpx does not decode it'
    bad = first_difference(got[0], theirs)
    if bad:
        return bad
    n = sum(int(x.split()[2]) for x in theirs if x.startswith('b '))
    return True, '%d frames, %d bools' % (sum(x.startswith('F ') for x in theirs), n)


def judged(wd, stream, alone, said, asked):
    """None when each of the two judges that is not in `alone` makes of the stream what drishti's driver `said`, or what differs"""
    at = os.path.join(wd, 'judged.ivf')
    with open(at, 'wb') as f:
        f.write(stream)
    lines, sums, _ = said
    theirs = traced(wd, at)
    if theirs is None:
        return 'libvpx, it does not decode'
    if 'libvpx' in alone:   # (its pictures are others, and the bools the same)
        lines, theirs = ([x for x in y if x.startswith('b ')] for y in (lines, theirs))
    else:
        asked['libvpx'] += 1
    bad = first_difference(lines, theirs)
    if bad:
        return 'libvpx, %s' % bad
    if 'ffmpeg' not in alone:
        asked['ffmpeg'] += 1
        theirs = by_ffmpeg(at)
        if theirs != sums:
            return 'ffmpeg has %d pictures, drishti %d, the first other one %s' % (
                len(theirs), len(sums), [i for i, (a, b) in enumerate(zip(sums, theirs)) if a != b][:1])
    return None


def ported(wd, frames, tables, asked):
    """drishti over frames that all decode, held to the port, which reads and makes them, and to the two judges: what the driver said of
    them, or (None, what differs)"""
    clean, s, alone = ref.ivf(frames, 64, 64), ref.Stream(tables), set()
    wrote, made = [], pic.Pictures(tables)
    for f, b in zip(frames, ref.read(clean, s)):
        wrote += b + [made.make(s, not f[0] & 1)]
        alone |= ref.said(s, not f[0] & 1)
    said, why = driven(PROG_BOOLS, wd, clean)
    bad = why or first_difference([x for x in said[0] if x[0] in 'bp'], wrote)
    if bad:
        return None, 'drishti and the port, %s' % bad
    bad = judged(wd, clean, alone, said, asked)
    return (None, bad) if bad else (said, None)


def hurt(wd, stream, tables, asked, did):
    """a file of which some frames are to be refused: None when drishti refuses those that the port does and no other, and has of the rest what
    it has without them; or what differs"""
    got, why = driven(PROG_BOOLS, wd, stream)
    if got is None:
        return why
    want = list(ref.outcomes(stream, tables))
    said = [{'F': 'decoded', 'E': 'passed' if x.endswith(' 71') else 'refused'}[x[0]] for x in got[0] if x[0] in 'FE']
    if said != want:
        return 'its frames are %s and not %s' % (said, want)
    for x in want:
        did[x] += 1
    good = [f for f, x in zip(ref.ivf_frames(stream), want) if x == 'decoded']
    if not good:
        return None
    said, why = ported(wd, good, tables, asked)
    if why:
        return why
    if [x for x in got[0] if x[0] in 'bp'] != [x for x in said[0] if x[0] in 'bp']:
        return 'other frames than without those it refuses'
    return None


def rewritten(wd, stream):
    """the stream (a path) through the rewrite driver: (where the new one is, its frames, how many of them have the same bytes), or
    (None, what went wrong)"""
    build = os.path.join(wd, 'build')
    shutil.rmtree(build, ignore_errors=True)
    os.makedirs(build)
    os.symlink(stream, os.path.join(build, 'vp8-input.ivf'))
    r = subprocess.run([PROG_AGAIN], cwd=wd, capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    m = re.fullmatch(r'SUMMARY frames=(\d+) same=(\d+) error=0', r.stdout.strip())
    if r.returncode or not m:
        return None, 'the rewrite driver ended with exit %d: %s' % (r.returncode, r.stdout.strip()[-200:])
    return (os.path.join(build, 'vp8-again.ivf'), int(m[1]), int(m[2])), None


def rewrite_case(v, wd):
    """a stream of the manifest, or `v.seeds` drawn ones: what libvpx makes of it before and behind drishti's writers"""
    if isinstance(v, Vector):
        files, why = v.files()
        if files is None:
            return why
        streams = [files[0]]
    else:
        tables, streams = ref.Tables(), []
        for seed in v.seeds:
            streams.append(os.path.join(wd, '%d.ivf' % seed))
            with open(streams[-1], 'wb') as f:
                f.write(ref.drawn(seed, tables, False)[0])
    frames = same = 0
    for stream in streams:
        got, why = rewritten(wd, stream)
        if got is None:
            return '%s: %s' % (os.path.basename(stream), why)
        before, behind = ([x for x in traced(wd, x) or [] if x[0] in 'Fp'] for x in (stream, got[0]))
        if not before:
            return '%s: libvpx does not decode it' % os.path.basename(stream)
        bad = first_difference(behind, before)
        if bad:
            return '%s: behind the writers and before them, %s' % (os.path.basename(stream), bad)
        if sum(x[0] == 'F' for x in before) != got[1]:
            return '%s: %d frames written, libvpx has %d' % (os.path.basename(stream), got[1], sum(x[0] == 'F' for x in before))
        frames, same = frames + got[1], same + got[2]
    return True, '%d frames, %d of them the same bytes' % (frames, same)


class Own:
    """a clip for drishti's encoder: what ffmpeg makes it of, and the driver's settings (programs/vp8-enc.cyr)"""
    def __init__(self, source, w, h, frames, **sets):
        self.source, self.w, self.h, self.frames, self.sets = source, w, h, frames, sets
        self.again = self.all = self.cuts = False   # whether it is there to be coded again, a partition being too long; to be judged however long it is; for its scenes

    def judged(self):
        """whether it is small enough to be judged choice by choice: the judge looks for every vector again"""
        d = self.sets.get('decide', 63)
        return self.all or ((self.w + 15) // 16) * ((self.h + 15) // 16) * (1 + (self.frames - 1) * (self.sets.get('refs', 3) if d & 16 else 1)) <= JUDGED

    def __str__(self):
        return '%s %dx%d, %d frames, %s' % (self.source.split('=')[0], self.w, self.h, self.frames, ' '.join('%s=%d' % x for x in self.sets.items()))


# (the same every time: `life`, `cellauto` and `gradients` draw what they are not told, and `nullsrc` alone is memory that nobody has written)
OWN_SOURCES = ('testsrc2=s={0}x{1}:r=30', 'mandelbrot=s={0}x{1}:r=30', 'life=s={0}x{1}:r=30:mold=10:ratio=0.1:seed=1:death_color=#C83232:life_color=#00ff00',
               'cellauto=s={0}x{1}:r=30:rule=110:seed=1', 'color=c=gray:s={0}x{1}:r=30,noise=alls=100:allf=t', 'color=c=gray:s={0}x{1}:r=30,noise=alls=12:allf=t',
               'smptebars=s={0}x{1}:r=30', 'gradients=s={0}x{1}:r=30:speed=0.05:seed=1:c0=red:c1=blue', 'color=c=white:s={0}x{1}:r=30')


def joined(frames, *names):
    """a source of several, so many pictures of each: another scene every so many"""
    return ''.join('%s=s={0}x{1}:r=30%s,format=yuv420p,trim=end_frame=%d,setpts=PTS-STARTPTS[v%d];' % (
        name, {'gradients': ':speed=0.05:seed=1:c0=red:c1=blue', 'zoneplate': ':kx2=200:ky2=150:kt=3'}.get(name, ''), frames, k) for k, name in enumerate(names)) + \
        ''.join('[v%d]' % k for k in range(len(names))) + 'concat=n=%d[out0]' % len(names)


# some of these scenes begin with a key frame, for that costs less, and some do not
CUTS = joined(7, 'gradients', 'zoneplate', 'mandelbrot', 'testsrc')
# scenes that come back after others, which the last picture knows nothing of, but golden or altref does
RETURN = "nullsrc=s={0}x{1}:r=30,geq=lum='128+100*sin(X/(3+mod(N*N\\,5)))*cos(Y/(5+mod(N*N\\,5)))':cb='128+40*sin(Y/9+mod(N*N\\,5))':cr=128"


def own(seed):
    """one drawn clip: a third are small enough to be judged choice by choice"""
    r = random.Random('enc %d' % seed)
    w, h = [lambda: (r.randint(1, 52), r.randint(1, 52)), lambda: (r.randint(16, 200), r.randint(16, 200)), lambda: (r.randint(1, 17), r.randint(100, 300))][seed % 3]()
    decide = r.choice((63, 63, 63, 63, 31, 15, r.randint(0, 63)))
    frames = r.choice((1, 3, 5)) if seed % 3 == 0 else r.choice((1, 3, 6, 10, 19))
    return Own(r.choice(OWN_SOURCES).format(max(w, 16), max(h, 16)), w, h, frames, refs=r.choice((1, 2, 3, 3)),
               q=r.choice((0, 1, 5, 20, 40, 60, 90, 127, r.randint(0, 127))), qstep=r.choice((0, 0, 37)), made=r.choice((-1, -1, -1, 0, 127)), decide=decide, level=r.choice((-1, -1, -1, 0, 63, r.randint(1, 62))),
               sharp=r.choice((0, 0, r.randint(1, 7))), parts=r.choice((1, 1, 2, 4, 8)), version=r.choice((0, 0, 0, 1, 2, 3)), keyint=r.choice((0, 0, 0, 1, 3, 7)), force=r.choice((0, 0, 0, 2)))


class Owns:
    def __init__(self, name, clips):
        self.name, self.clips = name, clips


def owns():
    out = [Owns('own-%d' % k, [own(s) for s in range(k * OWN, (k + 1) * OWN)]) for k in range(40)]
    for w, h, sets in ((640, 360, dict(q=20)), (1280, 720, dict(q=50, parts=8)), (1920, 1080, dict(q=90, parts=4)), (3840, 2160, dict(q=30, parts=2)), (16383, 16, dict(q=60)), (16, 16383, dict(q=60, parts=8))):
        out.append(Owns('own-%dx%d' % (w, h), [Own('testsrc2=s=%dx%d:r=30' % (w, h), w, h, 3, **sets)]))
    # so many macroblocks of B_PRED that the first partition is longer than its size can say, until its bits weigh more
    out.append(Owns('own-too-long', [Own('color=c=gray:s=5008x4500:r=30,noise=alls=100:allf=t', 5008, 4500, 1, q=4, decide=15)]))
    out[-1].clips[0].again = True
    # long enough for golden and altref to be other pictures than the last and each other, with a key frame on the way, and judged all the same
    for k, source in enumerate((OWN_SOURCES[0], OWN_SOURCES[2], OWN_SOURCES[5], OWN_SOURCES[7])):
        out.append(Owns('own-long-%d' % k, [Own(source.format(32, 32), 32, 32, 20 + k, q=30 + 20 * k, refs=2 + (k & 1), force=3 * (k > 1))]))
        out[-1].clips[0].all = True
    out.append(Owns('own-return', [Own(RETURN.format(112, 80), 112, 80, 24, q=60, decide=63)]))
    # scenes that change, one of them judged choice by choice
    out.append(Owns('own-scenes', [Own(CUTS.format(w, h), w, h, n, **sets) for w, h, n, sets in ((96, 64, 28, dict(q=30)), (160, 112, 23, dict(q=60, refs=2)), (80, 75, 23, dict(q=80, parts=2)),
                                                                                                 (64, 64, 16, dict(q=40, keyint=9)), (112, 64, 23, dict(q=30, version=1)))]))
    out.append(Owns('own-scenes-judged', [Own(joined(8, 'mandelbrot', name).format(32, 32), 32, 32, 11, q=60) for name in ('gradients', 'testsrc')]))
    for c in out[-2].clips + out[-1].clips:
        c.cuts, c.all = True, c.w == 32
    return out


def coded(c, wd, tables, asked):
    """the clip c through drishti's encoder, judged by all three decoders: ( the stream, its reconstruction, the source's path, what the driver said,
    its SUMMARY ), or what is wrong. What a decoder makes of it is the encoder's own reconstruction, to every one of them"""
    at = os.path.join(wd, 'enc')
    shutil.rmtree(at, ignore_errors=True)
    os.makedirs(os.path.join(at, 'build'))
    files = {x: os.path.join(at, 'build', 'vp8-enc' + x) for x in ('.yuv', '.cfg', '.ivf', '-recon.yuv')}
    of = ['-i', os.path.join(VDIR, c.source)] if c.source.endswith('.ivf') else ['-f', 'lavfi', '-i', c.source]
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y'] + of + ['-vf', 'scale=%d:%d,format=yuv420p' % (c.w, c.h), '-frames:v', str(c.frames), '-f', 'rawvideo',
                        files['.yuv']], stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT)
    size = c.w * c.h + 2 * ((c.w + 1) // 2) * ((c.h + 1) // 2)
    if r.returncode or os.path.getsize(files['.yuv']) != size * c.frames:
        return 'cannot judge: ffmpeg makes no clip %s' % c
    r, last, got = driver(at, c, c.sets)
    if r.returncode or not last.startswith('SUMMARY frames=%d ' % c.frames):
        return '%s: the encoder ended with exit %d: %s' % (c, r.returncode, last)
    # what is kept is bounded by the picture (22 bytes a luma sample of whole macroblocks), what a call works with by the frame it makes, and by
    # those it made on the way there
    most = 22 * 256 * ((c.w + 15) // 16) * ((c.h + 15) // 16) + 10 * got['largest'] + (1 << 19)
    if got['taken'] > most + sum(int(b) for b in re.findall(r'^(?:TRIAL|GAVE) \d+ \d+ (\d+)$', r.stdout, re.M)):
        return '%s: it took %d bytes of memory, and %d are the most' % (c, got['taken'], most)
    with open(files['.ivf'], 'rb') as f, open(files['-recon.yuv'], 'rb') as g:
        stream, recon = f.read(), g.read()
    want = [hashlib.md5(recon[i:i + size]).hexdigest() for i in range(0, len(recon), size)]
    said, why = driven(PROG_BOOLS, wd, stream)
    if said is None:
        return '%s: %s' % (c, why)
    if said[1] != want or len(want) != c.frames:
        return "%s: drishti's decoder has %d pictures, the encoder %d, the first other one %s" % (c, len(said[1]), len(want), [i for i, (a, b) in enumerate(zip(said[1], want)) if a != b][:1])
    why = judged(wd, stream, (), said, asked)
    return '%s: %s' % (c, why) if why else (stream, recon, files['.yuv'], r.stdout, got)


def driver(at, c, sets):
    """the encoder's driver over the clip that is there, set so: how it ended, its last line, and that line's numbers"""
    with open(os.path.join(at, 'build', 'vp8-enc.cfg'), 'w') as f:
        f.write('w=%d h=%d frames=%d %s\n' % (c.w, c.h, c.frames, ' '.join('%s=%d' % x for x in sets.items())))
    r = subprocess.run([PROG_ENC], cwd=at, capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    last = (r.stdout.strip().splitlines() or [''])[-1]
    return r, last, {k: int(n) for k, n in re.findall(r'(\w+)=(-?\d+)', last)}


def scened(c, sets, stream, recon, yuv, said):
    """the settings, and which frames became key frames because a scene begins with them, and were tried for that; or Wrong"""
    if 'SCENE ' not in said:
        return sets
    with open(yuv, 'rb') as f:
        scenes, tried = choices.tried(said, sets, stream, recon, f.read(), c.w, c.h)
    return dict(sets, scenes=scenes, tried=tried)


def weighed(c, sets, tables, stream, recon, yuv, said):
    """whether each setting has done what it says, and, where the clip is small enough, each choice is the one that costs least: how many macroblocks
    were judged; or Wrong"""
    if choices.headers(stream, c.w, c.h, sets, tables) != c.frames:
        raise choices.Wrong('other frames in the stream')
    if not c.judged():
        return 0
    with open(yuv, 'rb') as f:
        return choices.judge(stream, f.read(), sets, recon, tables, prices=choices.priced(said))


def enc_case(v, wd):
    """drishti's encoder over the clips"""
    tables, asked, tot, small, cuts = ref.Tables(), {'libvpx': 0, 'ffmpeg': 0}, {}, 0, 0
    for c in v.clips:
        made = coded(c, wd, tables, asked)
        if isinstance(made, str):
            return made
        stream, recon, yuv, said, got = made
        if c.again and not choices.priced(said):
            return '%s: it fits, and was to be too long' % c
        try:
            sets = scened(c, c.sets, stream, recon, yuv, said)
            cuts += len(sets.get('scenes', ()))
            small += weighed(c, sets, tables, stream, recon, yuv, said)
        except choices.Wrong as x:
            return '%s: %s' % (c, x)
        for k, n in got.items():
            tot[k] = tot.get(k, 0) + n
    if v.clips[0].cuts and not cuts:
        return "none of its scenes begins with a key frame"
    with open(os.path.join(WORK, 'had-' + v.name), 'w') as f:   # (for `everything`)
        json.dump(dict(tot, judged=small), f)
    return True, '%d frames of %d clips, %d macroblocks judged%s' % (tot['frames'], len(v.clips), small, ', %d scenes' % cuts if cuts else '')


# ---- rate control

VBR, CBR, CQ = 1, 2, 3                               # VP8ENC_RC_*
FOOTAGE = 'vp80-00-comprehensive-001.ivf'            # a person who talks, 176 x 144, 29 pictures, out of the 62
# the name, the source, its size, how many pictures; how far from the target the bits may be, in percent (None: the clip is there for something else);
# and the settings
RATES = [
    ('footage-vbr', FOOTAGE, 176, 144, 29, 4, dict(bps=80000, told=1)),
    ('footage-low', FOOTAGE, 176, 144, 29, 4, dict(bps=35000, told=1, parts=4)),
    ('footage-high', FOOTAGE, 176, 144, 29, 4, dict(bps=180000, told=1, fpsn=30000, fpsd=1001)),
    ('footage-untold', FOOTAGE, 176, 144, 29, None, dict(bps=60000, fpsn=25, keyint=11)),
    ('footage-cbr', FOOTAGE, 176, 144, 29, 4, dict(bps=50000, told=1, rc=CBR, buf=500, init=300)),
    ('footage-cq', FOOTAGE, 176, 144, 29, None, dict(bps=40000, rc=CQ, q=31, keyint=20)),
    ('pan-keys', OWN_SOURCES[1], 160, 96, 12, 5, dict(bps=700000, told=1, decide=15)),
    ('pattern-cbr', OWN_SOURCES[0], 176, 144, 40, 5, dict(bps=250000, told=1, rc=CBR, buf=250, init=250, version=1)),
    ('late', FOOTAGE, 176, 144, 29, None, dict(bps=45000, q=10, **{'from': 9}, force=20)),
    ('noise-dry', OWN_SOURCES[4], 96, 80, 24, None, dict(bps=60000, rc=CBR, buf=300, init=300, qmax=110)),
    ('cut-again', "testsrc2=s={0}x{1}:r=30,geq=lum='if(lt(N,7),128,lum(X,Y))':cb='cb(X,Y)':cr='cr(X,Y)'", 64, 48, 12, None, dict(bps=40000, rc=CBR, buf=200, init=150, refs=1)),
    ('scenes', CUTS, 128, 96, 28, 6, dict(bps=200000, told=1)),
    ('scenes-cbr', CUTS, 96, 64, 24, None, dict(bps=100000, rc=CBR, buf=250, init=200, keyint=19)),
    ('small-dry', OWN_SOURCES[4], 48, 32, 8, None, dict(bps=30000, rc=CBR, buf=200, init=200, refs=2)),
]


class Rate(Own):
    def __init__(self, name, source, w, h, frames, within, sets):
        super().__init__(source.format(w, h), w, h, frames, **sets)
        self.name, self.within, self.all = name, within, w * h * frames < 40000


def rate_model(v, wd):
    """the model and the steps"""
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'refs', 'vpx_rate_ref.py'), 'vp8'], capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode:
        return 'vpx_rate_ref.py: ' + r.stderr.strip()[-300:]
    return (True, r.stdout.split('\n')[3]) if "the standard's" in r.stdout else 'cannot judge: the steps were not held to the RFC'


def rate_case(c, wd):
    if isinstance(c, Whole):
        return rate_model(c, wd)
    if c.source.endswith('.ivf') and not os.path.exists(os.path.join(VDIR, c.source)):
        return 'skip: no %s (the section decode fetches it)' % c.source
    made = coded(c, wd, ref.Tables(), {'libvpx': 0, 'ffmpeg': 0})
    if isinstance(made, str):
        return made
    stream, recon, yuv, said, got = made
    frames, s, sets = ref.ivf_frames(stream), ref.Stream(ref.Tables()), dict(c.sets)
    shown = []
    bares = [int(x) for x in re.findall(r'^BARE (\d+)$', said, re.M)]
    for k, f in enumerate(frames):
        key, at = not f[0] & 1, 3 if f[0] & 1 else 10
        s.version = f[0] >> 1 & 7
        s.header(ref.Reader(f[at:at + (int.from_bytes(f[:3], 'little') >> 5)], 0), key)
        shown.append((s.q, len(f) * 8, k in bares, key))
    trial = [tuple(map(int, x)) for x in re.findall(r'^TRIAL (\d+) (-?\d+) (\d+)$', said, re.M)]
    gave = {}
    for k, q, b in re.findall(r'^GAVE (\d+) (\d+) (\d+)$', said, re.M):
        gave.setdefault(int(k), []).append((int(q), int(b)))
    first, mode = sets.get('from', 0), sets.get('rc', VBR)
    if len(trial) != 1 or trial[0][0] != first or not set(gave) <= set(range(first, len(shown))):
        return 'the trials are %s, with picture %d there is to be one; attempts at %s' % (trial, first, sorted(gave))
    num, den = sets.get('fpsn', 30), sets.get('fpsd', 1)
    ctl = rates.Vp8Controller(c.w, c.h, sets['bps'], num, den, sets.get('qmin', 0), sets.get('qmax', 127), left=c.frames if sets.get('told') else 0,
                              mode={VBR: rates.VBR, CBR: rates.CBR, CQ: rates.CQ}[mode], buf_ms=sets.get('buf', 6000), init_ms=sets.get('init', 4000), floor=sets.get('q', 30)).as_encoder(
                                  1 if not sets.get('decide', 63) & 16 else sets.get('keyint', 0))
    for q, _, _, key in shown[:first]:               # (at the encoder's own index, before the target)
        if q != sets['q']:
            return 'a frame at %d before there is a target, not at %d' % (q, sets['q'])
        ctl.count(rates.KEY if key else rates.INTER)
    once = [k for k, x in enumerate(shown) if k not in gave and (k != first or trial[0][1] == x[0])]
    try:
        more = scened(c, dict(sets, qs=[x[0] for x in shown], bares=bares, once=once), stream, recon, yuv, said)
    except choices.Wrong as x:
        return str(x)
    # (those that were better key frames, and which of them are: of one that fitted nowhere there is nothing)
    scenes = {x[0]: x[3:] for x in (tuple(map(int, x)) for x in re.findall(r'^SCENE (\d+) [01] (-?\d+) (-?\d+) (\d+) (\d+)$', said, re.M)) if x[2] < x[1]}
    why = rates.replay(ctl, [('picture %d' % k, rates.KEY if key and k not in scenes else rates.INTER, q, bits, bare, gave.get(k, []), 0, scenes.get(k)) for k, (q, bits, bare, key) in
                             enumerate(shown) if k >= first], trial[0][1:])
    if why:
        return 'the controller comes to something else: %s' % why
    # the same pictures at the same indices: the same bytes, where none is bare
    if not bares:
        at = os.path.join(wd, 'enc')
        with open(os.path.join(at, 'build', 'vp8-enc.q'), 'wb') as f:
            f.write(bytes(x[0] + 128 * (k in scenes) for k, x in enumerate(shown)))
        r, last, _ = driver(at, c, dict({k: v for k, v in sets.items() if k not in ('bps', 'rc', 'told', 'buf', 'init', 'from')}, listed=1, decide=sets.get('decide', choices.ALL) & ~choices.SCENE))
        with open(os.path.join(at, 'build', 'vp8-enc.ivf'), 'rb') as f:
            if r.returncode or f.read() != stream:
                return 'coded at the same indices it is another stream: %s' % last
    try:
        small = weighed(c, more, ref.Tables(), stream, recon, yuv, said)
    except choices.Wrong as x:
        return str(x)
    bits = [x[1] for x in shown]
    share = sets['bps'] * den / num
    off = 100 * (sum(bits[first:]) / (share * len(bits[first:])) - 1)
    if c.within is not None and abs(off) > c.within:
        return '%+.2f%% off the target, and %s%% are allowed' % (off, c.within)
    dry = 0
    if mode == CBR:
        full = sets['bps'] * sets.get('init', 4000) // 1000
        for k, (q, b, bare, key) in enumerate(shown):
            dry += b > full and not bare and (not key or k in scenes)    # (a bare one is as small as any can be)
            full = min(full - b + sets['bps'] * den // num, sets['bps'] * sets.get('buf', 6000) // 1000)
        if dry:
            return '%d frames took more than the buffer held' % dry
    with open(os.path.join(WORK, 'had-' + c.name), 'w') as f:   # (for `all_rates`)
        json.dump(dict(gave=sum(map(len, gave.values())), bare=len(bares), judged=small, scenes=len(scenes), modes=1 << mode), f)
    return True, '%d frames at %d to %d, %+.2f%% off the target, %d attempts given up, %d bare, %d scenes, %d macroblocks judged' % (
        len(shown), min(x[0] for x in shown[first:]), max(x[0] for x in shown), off, sum(map(len, gave.values())), len(bares), len(scenes), small)


class Point:
    """one of the 32 points by which drishti's encoder is measured against vpxenc (scripts/vpx-bd.py)"""
    def __init__(self, codec, clip, i):
        self.codec, self.clip, self.i, self.name = codec, clip, i, 'bd-%s-%d' % (clip, i)


def points(codec):
    return [Point(codec, clip, i) for clip in bd.CLIPS for i in range(4)]


def bd_case(v, wd, prog=None, work=None):
    try:
        got = bd.point(v.codec, v.clip, v.i, wd, prog or PROG_ENC)
    except bd.Missing as x:
        return 'skip: %s' % x
    except ValueError as x:
        return str(x)
    with open(os.path.join(work or WORK, 'had-' + v.name), 'w') as f:   # (for `bar`)
        json.dump(got, f)
    rate, size, db = bd.VPXENC[v.codec][v.clip][v.i]
    return True, '%d kb/s: %d bytes, %.2f dB; vpxenc %d, %.2f' % (rate, *got, size, db)


def bar(codec, cases, work=None):
    """whether drishti's encoder needs no more bits than vpxenc's over all the clips, and of none much more"""
    had = {}
    for v in cases:
        path = os.path.join(work or WORK, 'had-' + v.name)
        if os.path.exists(path):
            with open(path) as f:
                had.setdefault(v.clip, []).append(tuple(json.load(f)))
    right, what = bd.held(codec, had)
    return 'bd', 'bd-all', 'MATCHED' if right else 'REGRESSED', what


def all_rates(cases):
    """whether the streams with a target had between them what a controller can do"""
    had = []
    for v in cases:
        path = os.path.join(WORK, 'had-' + v.name)
        if isinstance(v, Rate):
            if not os.path.exists(path):
                return 'rate', 'rate-all', 'REGRESSED', 'not all of them were judged'
            with open(path) as f:
                had.append(json.load(f))
    gave, bare, small, scenes = (sum(x[k] for x in had) for k in ('gave', 'bare', 'judged', 'scenes'))
    modes = [sum(x['modes'] == 1 << m for x in had) for m in (VBR, CBR, CQ)]
    how = 'MATCHED' if gave - bare >= 3 and bare >= 3 and small >= 100 and scenes >= 4 and all(modes) else 'REGRESSED'
    return 'rate', 'rate-all', how, '%d attempts given up, %d bare frames, %d scenes, %d macroblocks judged, modes %s' % (gave, bare, scenes, small, modes)


def everything(cases):
    """whether drishti's streams had between them what an encoder can make: of a kind that none has, nothing has been judged"""
    tot = {}
    for v in cases:
        path = os.path.join(WORK, 'had-' + v.name)
        if not os.path.exists(path):
            return 'enc', 'enc-all', 'REGRESSED', 'not all of them were judged'
        with open(path) as f:
            for k, n in json.load(f).items():
                tot[k] = tot.get(k, 0) + n
    lacks = [k for k in ('whole', 'sub', 'bare', 'inter', 'split', 'golden', 'altref', 'keys', 'judged') if tot.get(k, 0) < 100]
    return 'enc', 'enc-all', 'REGRESSED' if lacks else 'MATCHED', 'fewer than 100 of: %s' % ', '.join(lacks) if lacks else \
        '%d macroblocks intra by one mode, %d of B_PRED, %d by one vector, %d by several (%d from golden, %d from altref), %d without a coefficient; %d judged' % tuple(
            tot[k] for k in ('whole', 'sub', 'inter', 'split', 'golden', 'altref', 'bare', 'judged'))


def the_same(results):
    """whether the frames of the 62 that are the same bytes are as many as there were"""
    got = [re.search(r', (\d+) of them the same bytes$', r[3]) for r in results if r[0] == 'rewrite' and not r[1].startswith('drawn-')]
    if not all(got):
        return 'rewrite', 'rewrite-all', 'REGRESSED', 'not all of them were judged'
    n = sum(int(m[1]) for m in got)
    return 'rewrite', 'rewrite-all', 'MATCHED' if n >= SAME else 'REGRESSED', '%d frames of the 62 are the same bytes%s' % (n, '' if n >= SAME else ', not %d' % SAME)


def damaged_case(v, wd):
    tables, asked, did = ref.Tables(), {'libvpx': 0, 'ffmpeg': 0}, dict.fromkeys(('decoded', 'passed', 'refused'), 0)
    others = []
    for name in sorted(os.listdir(SEEDS_AT)):
        if name.endswith('.ivf'):
            with open(os.path.join(SEEDS_AT, name), 'rb') as f:
                others.append(f.read())
    with open(os.path.join(SEEDS_AT, v.name + '.ivf'), 'rb') as f:
        whole = f.read()
    for k in range(HURT):
        stream = ref.damaged(whole, others, random.Random('%s %d' % (v.name, k)))
        bad = hurt(wd, stream, tables, asked, did)
        if bad:
            return 'mutant %d: %s' % (k, bad)
    if not all(did.values()) or not all(asked.values()):
        return 'not every kind of frame was there: %s, %s' % (did, asked)
    return True, '%d frames decoded, %d refused, %d passed over; of %d streams libvpx judged %d and ffmpeg %d' % (
        did['decoded'], did['refused'], did['passed'], HURT, asked['libvpx'], asked['ffmpeg'])


def invalid_case(v, wd):
    path, why = v.file()
    if path is None:
        return why
    with open(path, 'rb') as f:
        stream = f.read()
    did = dict.fromkeys(('decoded', 'passed', 'refused'), 0)
    bad = hurt(wd, stream, ref.Tables(), {'libvpx': 0, 'ffmpeg': 0}, did)
    if bad:
        return bad
    if not did['refused']:
        return 'nothing of it is refused'
    return True, '%d frames refused, %d decoded, %d passed over' % (did['refused'], did['decoded'], did['passed'])


def kinds(data):
    """the frames of a file, and how large the first is"""
    frames = list(ref.ivf_frames(data))
    return frames, bytes(frames[0][6:10])


def joined_case(v, wd):
    parts, why = v.parts(manifest(), kinds)
    if parts is None:
        return why
    frames, want = [], []
    for chunks, sums, n in parts:
        frames += chunks[:n]
        want += sums[:sum(f[0] >> 4 & 1 for f in chunks[:n])]
    stream = ref.ivf(frames, 64, 64)
    got, why = driven(PROG_BOOLS, wd, stream)
    if got is None:
        return why
    if not got[2].endswith(' passed=0 error=0'):
        return got[2]
    if got[1] != want:
        return '%d pictures of %d, the first wrong one %s' % (len(got[1]), len(want), [i for i, (a, b) in enumerate(zip(got[1], want)) if a != b][:1])
    theirs = traced(wd, os.path.join(wd, 'build', 'vp8-input.ivf'))
    bad = 'libvpx does not decode it' if theirs is None else first_difference(got[0], theirs)
    if bad:
        return bad
    return True, '%d streams, %d frames, %d pictures' % (len(parts), len(frames), len(want))


def header_elements(path):
    """what ffmpeg reads in the frames' headers: NAME=VALUE for each"""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-v', 'verbose', '-i', path, '-c', 'copy', '-bsf:v', 'trace_headers', '-f', 'null', '-'], capture_output=True, text=True, errors='replace',
                       stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    return {'%s=%s' % x for x in re.findall(r'^\[trace_headers @ [^\]]+\] +\d+ +(\S+) +[01]+ = (-?\d+)$', r.stderr, re.M)}


def vpxenc_case(v, wd):
    stream, why = encoded(v, wd, 'vp8')
    if stream is None:
        return why
    frames, asked = [f for f in ref.ivf_frames(stream) if f], {'libvpx': 0, 'ffmpeg': 0}
    said, why = ported(wd, frames, ref.Tables(), asked)
    if why:
        return why
    if not said[2].endswith(' passed=0 error=0'):
        return said[2]
    says = [x.split() for x in said[0] if x[0] == 'F']
    had = header_elements(os.path.join(wd, 'clip.ivf')) | {'hidden=1' for x in says if x[3] == '0'} | {'sizes=%d' % len({tuple(x[5:7]) for x in says})}
    why = lacks(v, had)
    if why:
        return why
    return True, '%d frames of %d pictures, %d bytes%s' % (len(frames), v.frames, len(stream), ''.join(', but %s' % k for k, n in asked.items() if not n))


def random_case(v, wd):
    tables, frames, asked = ref.Tables(), 0, {'libvpx': 0, 'ffmpeg': 0}
    seen, on_port, sums_ = set(), 0, set()
    for seed in v.seeds:
        stream, wrote, alone, saw = ref.drawn(seed, tables, v.kind == 'large')
        seen |= saw
        on_port += len(alone) == 2
        sums_.add(hashlib.sha256(stream).hexdigest())
        got, why = driven(PROG_BOOLS, wd, stream)
        if got is None:
            return 'seed %d: %s' % (seed, why)
        bad = first_difference([x for x in got[0] if x[0] in 'bp'], [x for frame in wrote for x in frame])
        if bad:
            return 'seed %d: drishti and the port, %s' % (seed, bad)
        bad = judged(wd, stream, alone, got, asked)
        if bad:
            return 'seed %d: %s' % (seed, bad)
        frames += sum(x.startswith('F ') for x in got[0])
    with open(os.path.join(WORK, 'had-' + v.name), 'w') as f:   # (for `variety`)
        json.dump([sorted(map(repr, seen)), on_port, sorted(sums_)], f)
    if not asked['libvpx']:   # (an excuse that leaves the port alone everywhere is too wide)
        return 'libvpx judged none of them'
    return True, '%d frames of %d streams, judged by libvpx %d and by ffmpeg %d' % (frames, len(v.seeds), asked['libvpx'], asked['ffmpeg'])


def wraps(cases):
    """whether the large streams that were judged had what only they can have"""
    for v in cases:
        path = os.path.join(WORK, 'had-' + v.name)
        if os.path.exists(path):
            with open(path) as f:
                if 'past 16 bits' in f.read():
                    return True
    return False


def variety(cases):
    """what the random streams had between them, when all of them were judged"""
    seen, alone, streams = set(), 0, set()
    for v in cases:
        path = os.path.join(WORK, 'had-' + v.name)
        if not os.path.exists(path):
            return 'random', 'random-all', 'REGRESSED', 'not all of them were judged'
        with open(path) as f:
            a, b, c = json.load(f)
        seen, alone, streams = seen | set(a), alone + b, streams | set(c)
    got = '%d different streams, %d things in them, %d on the port alone' % (len(streams), len(seen), alone)
    right = (len(streams), len(seen), alone) == (len(cases) * SEEDS, THINGS, PORT)
    return 'random', 'random-all', 'MATCHED' if right else 'REGRESSED', got if right else got + ', not %d, %d and %d' % (len(cases) * SEEDS, THINGS, PORT)


def tables_case(v, wd):
    want = ref.tables()
    with open(os.path.join(ROOT, 'src', 'vp8_prob.cyr')) as f:
        have = f.read()
    at, to = have.find('# vp8_ref.py tables {\n'), have.find('\n# }\n')
    if at < 0 or have[at + len('# vp8_ref.py tables {\n'):to] != want:
        return 'the tables of src/vp8_prob.cyr are not those of the RFC'
    return True, '%d lines' % len(want.splitlines())


RUN = {'tables': tables_case, 'decode': decode_case, 'bools': bools_case, 'random': random_case, 'damaged': damaged_case, 'large': random_case, 'invalid': invalid_case, 'joined': joined_case,
       'vpxenc': vpxenc_case, 'rewrite': rewrite_case, 'enc': enc_case, 'rate': rate_case, 'bd': bd_case}
NEED = {'bools': ('libvpx',), 'damaged': ('libvpx', 'ffmpeg', 'rfc'), 'random': ('libvpx', 'ffmpeg', 'rfc'), 'large': ('libvpx', 'ffmpeg', 'rfc'), 'tables': ('rfc',), 'decode': (),
        'invalid': ('libvpx', 'ffmpeg', 'rfc'), 'joined': ('libvpx',), 'vpxenc': ('libvpx', 'encoder', 'ffmpeg', 'rfc'), 'rewrite': ('libvpx', 'rfc'), 'enc': ('libvpx', 'ffmpeg', 'rfc'), 'rate': ('libvpx', 'ffmpeg', 'rfc'), 'bd': ('encoder', 'ffmpeg')}


def case(v, sec):
    os.makedirs(WORK, exist_ok=True)
    absent = {'libvpx': not os.path.exists(os.path.join(vpx.TRACED, 'vpxdec')) and 'no libvpx (scripts/refs/vpx_ref.py build)',
             'encoder': not os.path.exists(ENCODER) and "no vpxenc of libvpx's (scripts/refs/vpx_ref.py build)", 'ffmpeg': not shutil.which('ffmpeg') and 'no ffmpeg', 'rfc': not os.path.exists(ref.SPEC) and 'no text of RFC 6386 (scripts/refs/vp8_ref.py)'}
    why = [absent[x] for x in NEED[sec] if absent[x]]
    if why:
        return sec, v.name, 'SKIPPED', why[0]
    wd = tempfile.mkdtemp(prefix=sec + '-', dir=WORK)
    try:
        got = RUN[sec](v, wd)
    finally:
        if os.environ.get('VP8_CONF_KEEP') != '1':
            shutil.rmtree(wd)
    if isinstance(got, tuple):
        return sec, v.name, 'MATCHED', got[1]
    if got.startswith('skip: '):
        return sec, v.name, 'SKIPPED', got[6:]
    return sec, v.name, 'REGRESSED', got


def main():
    sections = os.environ.get('VP8_CONF_SECTIONS', ','.join(CASES)).split(',')
    unknown = [s for s in sections if s not in CASES]
    if unknown:
        print('vp8 conformance: no section %s (there are %s)' % (', '.join(unknown), ', '.join(CASES)))
        return 1
    only = os.environ.get('VP8_CONF_ONLY', '')
    for prog, source, how in ((PROG, 'vp8-conformance', []), (PROG_BOOLS, 'vp8-conformance', ['-D', 'VBOOL_TRACE']), (PROG_AGAIN, 'vp8-rewrite', []), (PROG_ENC, 'vp8-enc', [])):
        if os.path.exists(prog):   # (a build that says it is done and writes nothing must not leave the last one's)
            os.remove(prog)
        b = subprocess.run(['cyrius', 'build'] + how + ['programs/%s.cyr' % source, prog], cwd=ROOT, capture_output=True, text=True)
        if b.returncode != 0 or not os.path.exists(prog):
            print('vp8 conformance: driver build FAILED\n' + b.stdout[-2000:] + b.stderr[-2000:])
            return 1
    if os.path.exists(os.path.join(vpx.TRACED, 'vpxdec')) and not vpx.current(vpx.TRACED):
        print('vp8 conformance: ref/libvpx-trace is not what scripts/refs/vpx_ref.py makes now: run `scripts/refs/vpx_ref.py build`')
        return 1
    draws = [Seeds('random', k, SEEDS) for k in range(CASES['random'] - 1)]
    of = {'tables': [Whole('rfc6386')], 'decode': manifest(), 'bools': manifest(),
          'random': draws, 'damaged': [Whole(n[:-4]) for n in sorted(os.listdir(SEEDS_AT)) if n.endswith('.ivf')],
          'large': [Seeds('large', k, LARGE) for k in range(CASES['large'])],
          'invalid': invalid('vp8'), 'joined': [Joined(k) for k in range(JOINED)], 'vpxenc': clips(),
          'rewrite': manifest() + [Seeds('drawn', k, SEEDS) for k in range(REDRAWN)], 'enc': owns(), 'rate': [Whole('rate-model')] + [Rate(*x) for x in RATES], 'bd': points('vp8')}
    jobs = [(case, (v, s)) for s in CASES if s in sections for v in of[s] if re.search(only, v.name)]
    for v in draws + of['large'] + of['enc'] + of['rate'] + of['bd']:
        if os.path.exists(os.path.join(WORK, 'had-' + v.name)):
            os.remove(os.path.join(WORK, 'had-' + v.name))
    results = lib.run(jobs, int(os.environ.get('VP8_CONF_JOBS', str(os.cpu_count() or 4))))
    if 'random' in sections and re.search(only, 'random-all'):
        ran = [r for r in results if r[0] == 'random']
        results.append(('random', 'random-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else variety(draws))
    if 'large' in sections and not only and any(r[0] == 'large' and r[2] == 'MATCHED' for r in results) and not wraps(of['large']):
        results.append(('large', 'large-all', 'REGRESSED', 'no vector of theirs leaves 16 bits'))
    if 'rewrite' in sections and re.search(only, 'rewrite-all'):
        ran = [r for r in results if r[0] == 'rewrite']
        results.append(('rewrite', 'rewrite-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else the_same(ran))
    if 'enc' in sections and re.search(only, 'enc-all'):
        ran = [r for r in results if r[0] == 'enc']
        results.append(('enc', 'enc-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else everything(of['enc']))
    if 'rate' in sections and re.search(only, 'rate-all'):
        ran = [r for r in results if r[0] == 'rate']
        results.append(('rate', 'rate-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else all_rates(of['rate']))
    if 'bd' in sections and re.search(only, 'bd-all'):
        ran = [r for r in results if r[0] == 'bd']
        results.append(('bd', 'bd-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else bar('vp8', of['bd']))
    partial = 'sections ' + ','.join(sections) if set(sections) != set(CASES) else None
    if only:
        partial = 'VP8_CONF_ONLY=' + only + (', ' + partial if partial else '')
    return lib.verdict('vp8 conformance', results, {s: CASES[s] for s in sections}, partial, os.environ.get('VP8_CONF_ALLOW_SKIP') == '1')


if __name__ == '__main__':
    sys.exit(main())
