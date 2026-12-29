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
           the 62 do not have: the port says which bools it wrote, and drishti and libvpx read those; the pictures are libvpx's as above and
           ffmpeg's. Where one of these two is known to read something otherwise than the RFC's own decoder (`said` in the port says what
           and why) the other alone judges. One case more counts what the port saw happen in all of them, and how many nobody judges: no
           more and no less than when the figures were written down.
  large    the same of 12 streams whose pictures are up to 16,383 samples wide or high, two a case.

A CASE THAT DID NOT RUN IS NOT A PASS (scripts/conflib.py): each ends MATCHED, REGRESSED or SKIPPED, and one that could not be judged is
REGRESSED.

EXIT: 0 = every case ran and matched; 1 = a regression or an unjudgeable case; 2 = no regression, but something was skipped (no network for
a stream, no ffmpeg, no libvpx, no text of the RFC). VP8_CONF_ALLOW_SKIP=1 accepts a partial run (exit 0).

ENVIRONMENT:
  VP8_CONF_ONLY      a regex: run only the cases whose name matches
  VP8_CONF_SECTIONS  comma list of tables,decode,bools,random,large (default all)
  VP8_CONF_JOBS      parallel cases (default: the CPU count)
  VP8_CONF_KEEP=1    keep the work directories (build/vp8-conformance/)
"""
import hashlib
import importlib.util
import json
import os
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
ref = load('vp8_ref', 'scripts', 'refs', 'vp8_ref.py')
vpx = load('vpx_ref', 'scripts', 'refs', 'vpx_ref.py')
WORK = os.path.join(ROOT, 'build', 'vp8-conformance')
VDIR = os.path.join(ROOT, 'build', 'vpx-vectors')
PROG = os.path.join(ROOT, 'build', 'drishti-vp8-conformance')
PROG_BOOLS = os.path.join(ROOT, 'build', 'drishti-vp8-bools')   # the same with VBOOL_TRACE
URL = 'https://storage.googleapis.com/downloads.webmproject.org/test_data/libvpx/'
CASES = {'tables': 1, 'decode': 62, 'bools': 62, 'random': 41, 'large': 6}
SEEDS = 50       # random streams a case, of all but the last
LARGE = 2
THINGS = 562     # what the 2,000 have between them, as the port counts it (Stream.saw), no more and no less
NOBODY = 121     # and how many of them both judges are known to read otherwise
TIMEOUT = 300    # seconds a program may take over one stream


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


def manifest():
    with open(os.path.join(ROOT, 'tests', 'vp8', 'vectors.tsv')) as f:
        return [Vector(x) for x in f if not x.startswith('#')]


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
    if r.returncode or not last or not last[0].startswith('SUMMARY'):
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


def random_case(v, wd):
    tables, frames, asked = ref.Tables(), 0, {'libvpx': 0, 'ffmpeg': 0}
    seen, nobody, sums_ = set(), 0, set()
    for seed in v.seeds:
        stream, wrote, alone, saw = ref.drawn(seed, tables, v.kind == 'large')
        seen |= saw
        nobody += len(alone) == 2
        sums_.add(hashlib.sha256(stream).hexdigest())
        at = os.path.join(wd, 'drawn.ivf')
        with open(at, 'wb') as f:
            f.write(stream)
        got, why = driven(PROG_BOOLS, wd, stream)
        if got is None:
            return 'seed %d: %s' % (seed, why)
        lines, sums, _ = got
        wrote = [x for frame in wrote for x in frame]
        theirs = traced(wd, at)
        if theirs is None:
            return 'seed %d: libvpx does not decode it' % seed
        for who, said in (('drishti', lines), ('libvpx', theirs)):
            bad = first_difference([x for x in said if x.startswith('b ')], wrote)
            if bad:
                return 'seed %d: %s and the port, %s' % (seed, who, bad)
        if 'libvpx' not in alone:
            asked['libvpx'] += 1
            bad = first_difference(lines, theirs)
            if bad:
                return 'seed %d: libvpx, %s' % (seed, bad)
        if 'ffmpeg' not in alone:
            asked['ffmpeg'] += 1
            theirs = by_ffmpeg(at)
            if theirs != sums:
                return 'seed %d: ffmpeg has %d pictures, drishti %d, the first other one %s' % (
                    seed, len(theirs), len(sums), [i for i, (a, b) in enumerate(zip(sums, theirs)) if a != b][:1])
        frames += sum(x.startswith('F ') for x in lines)
    with open(os.path.join(WORK, 'had-' + v.name), 'w') as f:   # (for `variety`)
        json.dump([sorted(map(repr, seen)), nobody, sorted(sums_)], f)
    return True, '%d frames of %d streams, judged by libvpx %d and by ffmpeg %d' % (frames, len(v.seeds), asked['libvpx'], asked['ffmpeg'])


def variety(cases):
    """what the random streams had between them, when all of them were judged"""
    seen, nobody, streams = set(), 0, set()
    for v in cases:
        path = os.path.join(WORK, 'had-' + v.name)
        if not os.path.exists(path):
            return 'random', 'random-all', 'REGRESSED', 'not all of them were judged'
        with open(path) as f:
            a, b, c = json.load(f)
        seen, nobody, streams = seen | set(a), nobody + b, streams | set(c)
    got = '%d different streams, %d things in them, %d that nobody judges' % (len(streams), len(seen), nobody)
    right = (len(streams), len(seen), nobody) == (len(cases) * SEEDS, THINGS, NOBODY)
    return 'random', 'random-all', 'MATCHED' if right else 'REGRESSED', got if right else got + ', not %d, %d and %d' % (len(cases) * SEEDS, THINGS, NOBODY)


def tables_case(v, wd):
    want = ref.tables()
    with open(os.path.join(ROOT, 'src', 'vp8_prob.cyr')) as f:
        have = f.read()
    at, to = have.find('# vp8_ref.py tables {\n'), have.find('\n# }\n')
    if at < 0 or have[at + len('# vp8_ref.py tables {\n'):to] != want:
        return 'the tables of src/vp8_prob.cyr are not those of the RFC'
    return True, '%d lines' % len(want.splitlines())


RUN = {'tables': tables_case, 'decode': decode_case, 'bools': bools_case, 'random': random_case, 'large': random_case}
NEED = {'bools': ('libvpx',), 'random': ('libvpx', 'ffmpeg', 'rfc'), 'large': ('libvpx', 'ffmpeg', 'rfc'), 'tables': ('rfc',), 'decode': ()}


def case(v, sec):
    os.makedirs(WORK, exist_ok=True)
    lacks = {'libvpx': not os.path.exists(os.path.join(vpx.TRACED, 'vpxdec')) and 'no libvpx (scripts/refs/vpx_ref.py build)',
             'ffmpeg': not shutil.which('ffmpeg') and 'no ffmpeg', 'rfc': not os.path.exists(ref.SPEC) and 'no text of RFC 6386 (scripts/refs/vp8_ref.py)'}
    why = [lacks[x] for x in NEED[sec] if lacks[x]]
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
    for prog, how in ((PROG, []), (PROG_BOOLS, ['-D', 'VBOOL_TRACE'])):
        if os.path.exists(prog):   # (a build that says it is done and writes nothing must not leave the last one's)
            os.remove(prog)
        b = subprocess.run(['cyrius', 'build'] + how + ['programs/vp8-conformance.cyr', prog], cwd=ROOT, capture_output=True, text=True)
        if b.returncode != 0 or not os.path.exists(prog):
            print('vp8 conformance: driver build FAILED\n' + b.stdout[-2000:] + b.stderr[-2000:])
            return 1
    if os.path.exists(os.path.join(vpx.TRACED, 'vpxdec')) and not vpx.current(vpx.TRACED):
        print('vp8 conformance: ref/libvpx-trace is not what scripts/refs/vpx_ref.py makes now: run `scripts/refs/vpx_ref.py build`')
        return 1
    draws = [Seeds('random', k, SEEDS) for k in range(CASES['random'] - 1)]
    of = {'tables': [Whole('rfc6386')], 'decode': manifest(), 'bools': manifest(),
          'random': draws,
          'large': [Seeds('large', k, LARGE) for k in range(CASES['large'])]}
    jobs = [(case, (v, s)) for s in CASES if s in sections for v in of[s] if re.search(only, v.name)]
    for v in draws:
        if os.path.exists(os.path.join(WORK, 'had-' + v.name)):
            os.remove(os.path.join(WORK, 'had-' + v.name))
    results = lib.run(jobs, int(os.environ.get('VP8_CONF_JOBS', str(os.cpu_count() or 4))))
    if 'random' in sections and re.search(only, 'random-all'):
        ran = [r for r in results if r[0] == 'random']
        results.append(('random', 'random-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else variety(draws))
    partial = 'sections ' + ','.join(sections) if set(sections) != set(CASES) else None
    if only:
        partial = 'VP8_CONF_ONLY=' + only + (', ' + partial if partial else '')
    return lib.verdict('vp8 conformance', results, {s: CASES[s] for s in sections}, partial, os.environ.get('VP8_CONF_ALLOW_SKIP') == '1')


if __name__ == '__main__':
    sys.exit(main())
