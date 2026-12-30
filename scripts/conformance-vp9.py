#!/usr/bin/env -S python3 -P
"""drishti VP9 conformance gate (0.11.1): VP9 streams drishti did NOT produce. What it reads of them is held, every bool with its
probability, to what libvpx reads, the reference decoder (scripts/refs/vpx_ref.py builds it in ref/), and to a port of the standard's
text (scripts/refs/vp9_ref.py, vp9_pic_ref.py). So are the pictures (0.11.2; those of inter frames 0.11.3), and to the MD5 published for
each that is shown.

The streams are the 314 that libvpx's own suite decodes, in all four profiles, every one in drishti's scope: tests/vp9/vectors.tsv
pins each (scripts/vpx-manifest.py made it).

WHAT IS HELD TO WHAT: the lines of libvpx's trace (vpx_ref.py, THE TRACE of VP9): for each frame every field of its headers; for each
bool decoder how many bools it gave, and a sum over them and their probabilities; for each tile a sum over the coefficients that are
not 0, with their factors; for the frame a sum over the size, modes, references, vectors, filter, transform size, segment and skip
flag of each 8x8, one over the segment map and one over each of the four saved contexts, which is the adaptation (8.4); and for each
frame, shown or not, and each that shows one again, a sum over the samples of each plane.

SECTIONS:
  tables   the tables of src/vp9_tab.cyr are what vp9_ref.py takes from the standard's text.
  bools    every stream, by a driver that says what it reads (VBOOL_TRACE): every line is libvpx's, and the pictures a player gets by
           vp9_decoder_decode are as many as have an MD5 published, and have it. And once more in memory full of garbage: the same.
  random   2,000 streams, fifty a case, drawn by the port for what the 314 do not have. drishti's lines and libvpx's are the
           port's, pictures too. One case more counts what the port saw happen in all of them: no more and no less than when the figure was written.
  large    the same of 18 streams whose frames are up to 65,536 samples wide or high, two a case, but that their pictures are libvpx's word
           alone (the port would take minutes); there are 32 and 64 columns of tiles in some, and vectors with candidates in every part of what is behind the first 1,024 blocks of eight, across and down.
  damaged  the 16 streams of tests/vp9/seeds, each 50 times with bits turned and frames cut, lost or exchanged. The port says which
           frames are to be refused: drishti refuses those and no other, and has the port's lines of the rest. libvpx has them too up
           to the first that is refused, and refuses that one as well, but where the port says why it does not (LAXER). The code that
           drishti refuses a frame with is the one for the port's reason (CODES).

A CASE THAT DID NOT RUN IS NOT A PASS (scripts/conflib.py): each ends MATCHED, REGRESSED or SKIPPED, and one that could not be judged is
REGRESSED.

EXIT: 0 = every case ran and matched; 1 = a regression or an unjudgeable case; 2 = no regression, but something was skipped (no network for
a stream, no libvpx, no text of the standard). VP9_CONF_ALLOW_SKIP=1 accepts a partial run (exit 0).

ENVIRONMENT:
  VP9_CONF_ONLY      a regex: run only the cases whose name matches
  VP9_CONF_SECTIONS  comma list of tables,bools,random,damaged,large (default all)
  VP9_CONF_JOBS      parallel cases (default: the CPU count)
  VP9_CONF_KEEP=1    keep the work directories (build/vp9-conformance/)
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
from concurrent.futures import ThreadPoolExecutor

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
gate8 = load('conformance_vp8', 'scripts', 'conformance-vp8.py')   # what a stream of the list is, and the first line that differs
ref = load('vp9_ref', 'scripts', 'refs', 'vp9_ref.py')
pic = load('vp9_pic_ref', 'scripts', 'refs', 'vp9_pic_ref.py')
vpx = load('vpx_ref', 'scripts', 'refs', 'vpx_ref.py')
WORK = os.path.join(ROOT, 'build', 'vp9-conformance')
SEEDS_AT = os.path.join(ROOT, 'tests', 'vp9', 'seeds')
PROG = os.path.join(ROOT, 'build', 'drishti-vp9-bools')
CASES = {'tables': 1, 'bools': 314, 'random': 41, 'damaged': 16, 'large': 10}
SEEDS = 50       # random streams a case, of all but the last
HURT = 50        # damaged streams a case
LARGE = 2        # large streams a case, of all but the last
LONG = 200       # pictures: a stream of more is a long one
THINGS = 2179    # what the 2,000 have between them, as the port counts it (Stream.saw), no more and no less
TIMEOUT = 300    # seconds a program may take over one stream
# why a frame is refused that libvpx reads: it hardly looks at what is behind the bools of a decoder, nor at whether the sizes of an index
# are those of what is before it (docs/sources.md)
LAXER = {ref.PADDING, 'index', 'something behind a frame that is shown again'}
# what the large streams have to have between them, as the port notes it
FAR = {"('tiles', %d, %d)" % (c, r) for c in (5, 6) for r in (0, 1, 2)} | {"('candidate behind', %d, 0)" % k for k in range(1, 8)} | {
    "('candidate behind', 0, %d)" % k for k in range(1, 8)}
# the codes of src/drishti.cyr for the port's reasons, 81 for each other one. A tile that goes on behind its last bool has garbage in it,
# and drishti says that it ends early (1) where the port names the garbage.
CODES = {'the header ends early': (1,), 'a compressed header that ends early': (1,), 'a tile that ends early': (1,), 'bools behind the end': (1,), 'index': (1,),
         'reserved_zero': (3,), 'something behind a frame that is shown again': (3,), '4:2:0 in profile 1 or 3, or reserved_zero': (3, 6),
         'RGB in profile 0 or 2': (6,), 'header_size_in_bytes': (6,), 'tile_cols_log2': (6,), 'frame_marker': (75,), 'frame_sync_code': (76,),
         'no frame to show': (78,), 'a reference that is not there': (78,), 'no reference of a size that can be scaled': (79,), 'a reference of another format': (79,),
         ref.NO_PROBS: (80,), 'a block whose chroma has no size': (1, 82), 'a small block in a segment that is skipped': (1, 82),
         'a block that refers to a frame whose size cannot be scaled': (1, 79), 'a vector out of its range': (1, 83)}


def manifest():
    with open(os.path.join(ROOT, 'tests', 'vp9', 'vectors.tsv')) as f:
        return [gate8.Vector(x) for x in f if not x.startswith('#')]


def driven(wd, stream, poison=False):
    """drishti's driver over the IVF file: (its lines, the SUMMARY, [ a chunk's number, the MD5 of the picture a player gets of it ]), or
    (None, what went wrong)"""
    build = os.path.join(wd, 'build')
    shutil.rmtree(build, ignore_errors=True)
    os.makedirs(build)
    with open(os.path.join(build, 'vp9-input.ivf'), 'wb') as f:
        f.write(stream)
    if poison:
        open(os.path.join(build, 'vp9-poison'), 'w').close()
    r = subprocess.run([PROG], cwd=wd, capture_output=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    last = r.stdout.decode('latin-1').strip().splitlines()[-1:]
    if r.returncode or not last or not last[0].startswith('SUMMARY used=%d ' % poison):   # (it says which memory it had)
        return None, 'the driver ended with exit %d: %s' % (r.returncode, last)
    if not last[0].endswith(' unlike 0'):
        return None, 'a player gets another picture than the last that is to be shown: ' + last[0]
    sums = []
    with open(os.path.join(build, 'vp9-out.txt')) as f, open(os.path.join(build, 'vp9-out.yuv'), 'rb') as y:
        for line in f:
            n, size = map(int, line.split())
            b = y.read(size)
            if len(b) != size:
                return None, 'a picture is cut short'
            sums.append((n, hashlib.md5(b).hexdigest()))
        if y.read(1):
            return None, 'more pictures than it lists'
    with open(os.path.join(build, 'vp9-frames.txt')) as f:
        return (f.read().splitlines(), last[0], sums), None


def traced(wd, stream):
    """libvpx over the file: (its lines, its exit code)"""
    out = os.path.join(wd, 'vpx.txt')
    if os.path.exists(out):
        os.remove(out)
    code = vpx.trace(stream, VPX_TRACE=out)
    if not os.path.exists(out):
        return [], code
    with open(out) as f:
        return f.read().splitlines(), code


def by_frame(lines):
    out = []
    for x in lines:
        if x[0] in 'FXE':
            out.append([])
        out[-1].append(x)
    return out


def showing(data, lines):
    """the numbers of the chunks a player gets a picture of: those with a frame that is to be shown (Annex B)"""
    at, out = 0, []
    shows = [f[0][0] == 'X' or f[0].split()[3] == '1' for f in by_frame(lines)]
    for n, chunk in enumerate(ref.chunks(data)):
        k = len(ref.superframe(chunk))
        if any(shows[at:at + k]):
            out.append(n)
        at += k
    return out


def tables_case(v, wd):
    want = ref.tables()
    with open(os.path.join(ROOT, 'src', 'vp9_tab.cyr')) as f:
        have = f.read()
    at, to = have.find('# vp9_ref.py tables {\n'), have.find('\n# }\n')
    if at < 0 or have[at + len('# vp9_ref.py tables {\n'):to] != want:
        return 'the tables of src/vp9_tab.cyr are not those of the standard'
    return True, '%d lines' % len(want.splitlines())


def bools_case(v, wd):
    files, why = v.files()
    if files is None:
        return why
    with open(files[0], 'rb') as f:
        data = f.read()
    stream = ref.vp8.ivf(list(ref.chunks(data)), 16, 16)
    # (the few long ones, which the others would wait for, are decoded in both kinds of memory at the same time)
    with ThreadPoolExecutor(3 if v.pictures > LONG else 1) as ex:
        libvpx = ex.submit(traced, wd, files[0])
        runs = [ex.submit(driven, os.path.join(wd, 'used' if poison else 'clean'), stream, poison) for poison in (False, True)]
    theirs, code = libvpx.result()
    if code or not theirs:
        return 'libvpx does not decode it'
    shown = showing(data, theirs)
    if len(shown) != len(files[1]):
        return '%d pictures are shown, and there are %d MD5s' % (len(shown), len(files[1]))
    want = list(zip(shown, files[1]))
    for poison in (False, True):
        got, why = runs[poison].result()
        if got is None:
            return why
        bad = gate8.first_difference(got[0], theirs)
        if bad or ' passed 0 error 0 ' not in got[1]:
            return (bad or got[1]) + (', in used memory' if poison else '')
        if got[2] != want:
            wrong = next((a for a, b in zip(want, got[2]) if a != b), (min(len(want), len(got[2])),))[0]
            return 'the picture of chunk %d is another than was published%s' % (wrong, ', in used memory' if poison else '')
    n = sum(int(x.split()[3]) for x in theirs if x.startswith('b '))
    return True, '%d frames, %d bools, %d pictures published' % (sum(x[0] in 'FX' for x in theirs), n, len(want))


def random_case(v, wd):
    tables, frames, pictures, seen, sums = ref.Tables(), 0, 0, set(), set()
    for seed in v.seeds:
        stream, wrote, saw = ref.drawn(seed, tables, v.kind == 'large')
        want = [x for f in wrote for x in f]
        seen |= saw
        sums.add(hashlib.sha256(stream).hexdigest())
        got, why = driven(wd, stream)
        if got is None:
            return 'seed %d: %s' % (seed, why)
        mine = got[0]
        if v.kind == 'large':   # (the port made no pictures)
            mine = [x for x in mine if x[0] != 'p']
        bad = gate8.first_difference(mine, want)
        if bad:
            return 'seed %d: drishti and the port, %s' % (seed, bad)
        if [n for n, _ in got[2]] != showing(stream, want):
            return 'seed %d: a player gets pictures of the chunks %s' % (seed, [n for n, _ in got[2]])
        theirs, code = traced(wd, os.path.join(wd, 'build', 'vp9-input.ivf'))
        bad = 'it does not decode' if code else gate8.first_difference(got[0], theirs)
        if bad:
            return 'seed %d: drishti and libvpx, %s' % (seed, bad)
        frames += len(wrote)
        pictures += sum(x[0] == 'p' for x in got[0])
    with open(os.path.join(WORK, 'had-' + v.name), 'w') as f:   # (for `variety`)
        json.dump([sorted(map(repr, seen)), sorted(sums)], f)
    return True, '%d frames of %d streams, %d pictures' % (frames, len(v.seeds), pictures)


def variety(cases):
    """what the random streams had between them, or the large ones, when all of them were judged"""
    seen, streams, sec = set(), set(), cases[0].kind
    for v in cases:
        path = os.path.join(WORK, 'had-' + v.name)
        if not os.path.exists(path):
            return sec, sec + '-all', 'REGRESSED', 'not all of them were judged'
        with open(path) as f:
            a, b = json.load(f)
        seen, streams = seen | set(a), streams | set(b)
    if sec == 'large':
        lack = sorted(FAR - seen)
        return sec, 'large-all', 'REGRESSED' if lack or len(streams) != len(cases) * LARGE else 'MATCHED', (
            '%d different streams' % len(streams) + (', and none has %s' % ', '.join(lack) if lack else ''))
    got = '%d different streams, %d things in them' % (len(streams), len(seen))
    right = (len(streams), len(seen)) == (len(cases) * SEEDS, THINGS)
    return 'random', 'random-all', 'MATCHED' if right else 'REGRESSED', got if right else got + ', not %d and %d' % (len(cases) * SEEDS, THINGS)


def undefined(want, *others):
    """the frames of each of the others with the port's `p -` in place of their picture where the standard has none (vp9_pic_ref.py)"""
    for f, (what, lines) in enumerate(want):
        if what == 'read' and lines[-1] == 'p -':
            for o in others:
                if f < len(o) and o[f][-1][0] == 'p':
                    o[f][-1] = 'p -'


def damaged_case(v, wd):
    tables, did, laxer, whole = ref.Tables(), dict.fromkeys(('read', 'passed', 'refused'), 0), 0, 0
    others, strays, pictures, vague = [], 0, 0, 0
    for name in sorted(os.listdir(SEEDS_AT)):
        if name.endswith('.ivf'):
            with open(os.path.join(SEEDS_AT, name), 'rb') as f:
                others.append(f.read())
    with open(os.path.join(SEEDS_AT, v.name + '.ivf'), 'rb') as f:
        seed = f.read()
    k = drawn = 0
    while drawn < HURT:
        r, k = random.Random('%s %d' % (v.name, k)), k + 1
        stream = ref.damaged(seed, others, r)
        try:
            want = list(ref.outcomes(stream, tables, pic))
        except ref.TooLarge:   # (a size of thousands: the port would take minutes)
            continue
        drawn += 1
        got, why = driven(wd, stream)
        if got is None:
            return 'mutant %d: %s' % (k, why)
        mine = by_frame(got[0])
        undefined(want, mine)
        said = ['read' if x[0][0] != 'E' else 'passed' if x[0].endswith(' 77') else 'refused' for x in mine]
        if said != [w for w, _ in want]:
            return 'mutant %d: its frames are %s and not %s' % (k, said, [w for w, _ in want])
        for w in said:
            did[w] += 1
        pictures += sum(x[-1][0] == 'p' for x in mine)
        vague += sum(x[-1] == 'p -' for x in mine)
        for x, (w, y) in zip(mine, want):
            if w == 'refused' and int(x[0].split()[2]) not in CODES.get(y, (81,)):
                return 'mutant %d: it has error %s for: %s' % (k, x[0].split()[2], y)
        bad = gate8.first_difference([y for x, (w, _) in zip(mine, want) if w == 'read' for y in x], [y for w, x in want if w == 'read' for y in x])
        if bad:
            return 'mutant %d: drishti and the port, %s' % (k, bad)
        # libvpx: vpxdec ends with the first frame that it cannot decode
        theirs, code = traced(wd, os.path.join(wd, 'build', 'vp9-input.ivf'))
        theirs = by_frame(theirs)
        undefined(want, theirs)
        first = next((i for i, w in enumerate(said) if w != 'read'), len(said))
        # (it refuses a chunk whose last byte looks like that of an index and is not: B.4 has it be a frame)
        stray = at = 0
        for c in ref.chunks(stream):
            if ref.stray(c):
                stray = 1
                break
            at += len(ref.superframe(c) or [c])
        if theirs[:min(first, at)] != mine[:min(first, at)]:
            return 'mutant %d: libvpx reads another frame before number %d' % (k, min(first, at))
        if stray and at <= first:
            strays += 1
        elif first == len(said):
            whole += 1
            if code or len(theirs) != first:
                return 'mutant %d: libvpx refuses what drishti reads (exit %d, %d frames)' % (k, code, len(theirs))
        elif want[first][1] in LAXER:
            laxer += 1
        elif not code or len(theirs) > first and theirs[first][0][0] != 'E':
            return 'mutant %d: libvpx reads frame %d, which is refused: %s' % (k, first, want[first][1])
    if not did['read'] or not did['refused']:
        return 'not every kind of frame was there: %s' % did
    return True, '%d frames read, %d pictures, %d of them not defined, %d refused, %d passed over; of %d streams %d have nothing refused, and of %d libvpx is known to refuse less' % (
        did['read'], pictures, vague, did['refused'], did['passed'], HURT, whole, laxer) + (', and %d end where it refuses more' % strays if strays else '')


RUN = {'tables': tables_case, 'bools': bools_case, 'random': random_case, 'damaged': damaged_case, 'large': random_case}
NEED = {'tables': ('text',), 'bools': ('libvpx',), 'random': ('libvpx', 'text'), 'damaged': ('libvpx', 'text'), 'large': ('libvpx', 'text')}


def case(v, sec):
    os.makedirs(WORK, exist_ok=True)
    lacks = {'libvpx': not os.path.exists(os.path.join(vpx.TRACED, 'vpxdec')) and 'no libvpx (scripts/refs/vpx_ref.py build)',
             'text': not os.path.exists(ref.SPEC) and "no text of VP9's standard (scripts/refs/vp9_ref.py)"}
    why = [lacks[x] for x in NEED[sec] if lacks[x]]
    if why:
        return sec, v.name, 'SKIPPED', why[0]
    wd = tempfile.mkdtemp(prefix=sec + '-', dir=WORK)
    try:
        got = RUN[sec](v, wd)
    finally:
        if os.environ.get('VP9_CONF_KEEP') != '1':
            shutil.rmtree(wd)
    if isinstance(got, tuple):
        return sec, v.name, 'MATCHED', got[1]
    if got.startswith('skip: '):
        return sec, v.name, 'SKIPPED', got[6:]
    return sec, v.name, 'REGRESSED', got


def weight(v, sec):
    """how long a case takes, about, beside the others: a stream by its bytes, a case of the port's by what one of those is worth"""
    at = os.path.join(gate8.VDIR, v.name)
    if sec == 'bools':
        return (os.path.getsize(at) if os.path.exists(at) else 0) + (v.pictures > LONG) * 10000000
    return 300000


def main():
    sections = os.environ.get('VP9_CONF_SECTIONS', ','.join(CASES)).split(',')
    unknown = [s for s in sections if s not in CASES]
    if unknown:
        print('vp9 conformance: no section %s (there are %s)' % (', '.join(unknown), ', '.join(CASES)))
        return 1
    only = os.environ.get('VP9_CONF_ONLY', '')
    if os.path.exists(PROG):   # (a build that says it is done and writes nothing must not leave the last one's)
        os.remove(PROG)
    b = subprocess.run(['cyrius', 'build', '-D', 'VBOOL_TRACE', 'programs/vp9-conformance.cyr', PROG], cwd=ROOT, capture_output=True, text=True)
    if b.returncode != 0 or not os.path.exists(PROG):
        print('vp9 conformance: driver build FAILED\n' + b.stdout[-2000:] + b.stderr[-2000:])
        return 1
    if os.path.exists(os.path.join(vpx.TRACED, 'vpxdec')) and not vpx.current(vpx.TRACED):
        print('vp9 conformance: ref/libvpx-trace is not what scripts/refs/vpx_ref.py makes now: run `scripts/refs/vpx_ref.py build`')
        return 1
    draws = [gate8.Seeds('random', k, SEEDS) for k in range(CASES['random'] - 1)]
    of = {'tables': [gate8.Whole('spec')], 'bools': manifest(), 'random': draws,
          'damaged': [gate8.Whole(n[:-4]) for n in sorted(os.listdir(SEEDS_AT)) if n.endswith('.ivf')],
          'large': [gate8.Seeds('large', k, LARGE) for k in range(CASES['large'] - 1)]}
    jobs = [(case, (v, s)) for s in CASES if s in sections for v in of[s] if re.search(only, v.name)]
    for v in draws + of['large']:
        if os.path.exists(os.path.join(WORK, 'had-' + v.name)):
            os.remove(os.path.join(WORK, 'had-' + v.name))
    # (the longest streams first, for the last of them alone would keep one processor; told in the list's order)
    turn = sorted(range(len(jobs)), key=lambda i: -weight(*jobs[i][1]))
    told = lib.run([jobs[i] for i in turn], int(os.environ.get('VP9_CONF_JOBS', str(os.cpu_count() or 4))))
    results = [r for _, r in sorted(zip(turn, told), key=lambda x: x[0])]
    for sec in ('random', 'large'):
        if sec in sections and re.search(only, sec + '-all'):
            ran = [r for r in results if r[0] == sec]
            results.append((sec, sec + '-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else variety(of[sec]))
    partial = 'sections ' + ','.join(sections) if set(sections) != set(CASES) else None
    if only:
        partial = 'VP9_CONF_ONLY=' + only + (', ' + partial if partial else '')
    return lib.verdict('vp9 conformance', results, {s: CASES[s] for s in sections}, partial, os.environ.get('VP9_CONF_ALLOW_SKIP') == '1')


if __name__ == '__main__':
    sys.exit(main())
