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
  tables   the tables of src/vp9_tab.cyr are what vp9_ref.py takes from the standard's text; and the known answers in tests/vp9 are what the ports
           make of them now (GENERATED).
  bools    every stream, by a driver that says what it reads (VBOOL_TRACE): every line is libvpx's, and the pictures a player gets by
           vp9_decoder_decode are as many as have an MD5 published, and have it. And once more in memory full of garbage, by the decoder as it is
           shipped, built without the trace: the same, but for the lines of its bools, which it cannot say (0.11.10: until then no section ran it).
  random   2,000 streams, fifty a case, drawn by the port for what the 314 do not have. drishti's lines and libvpx's are the
           port's, pictures too. One case more counts what the port saw happen in all of them: no more and no less than when the figure was written.
  large    the same of 18 streams whose frames are up to 65,536 samples wide or high, two a case, but that their pictures are libvpx's word
           alone (the port would take minutes); there are 32 and 64 columns of tiles in some, and vectors with candidates in every part of what is behind the first 1,024 blocks of eight, across and down.
  damaged  the 16 streams of tests/vp9/seeds, each 50 times with bits turned and frames cut, lost or exchanged. The port says which
           frames are to be refused: drishti refuses those and no other, and has the port's lines of the rest. libvpx has them too up
           to the first that is refused, and refuses that one as well, but where the port says why it does not (LAXER). The code that
           drishti refuses a frame with is the one for the port's reason (CODES).
  invalid  the streams libvpx is tested to refuse without harm (tests/vp9/invalid.tsv), judged as `damaged`'s are; by libvpx alone, up to the
           first frame that is refused, where they are too large for the port.
  joined   20 files of three to five of the 314 one behind the other, all but the last cut off somewhere, not all of one size, depth and chroma
           format: one decoder goes through each file, every picture a player gets has the MD5 published for it, and every line is libvpx's.
  vpxenc   clips of ffmpeg's sources encoded here by libvpx's own encoder: each of its speeds, every profile, each of its tools. The lines are the port's
           and libvpx's, and a player's pictures ffmpeg's. A clip whose stream has not what it is there for is none.
  rewrite  the 306 streams of the 314 that have 8 bits a sample, and what of 1,000 drawn ones has, read to what their frames say and written again by
           drishti's writers (src/vp9_write.cyr): libvpx reads as many frames in what comes out, and makes the same picture of each, shown or not. A
           value may be said another way than it was, and then the probabilities adapt another way (8.4): a count that is wrong in the writers would
           leave the next frame unreadable. One case more: how many frames are the very bytes they were, as many as when the figure was written.
  enc      drishti's own encoder (src/vp9_enc.cyr, src/vp9_enc_p.cyr) over drawn clips of ffmpeg's sources, of every size and setting, twelve a case, over clips
           whose textures move and whose scenes come back (`moving`), and pictures as wide, as high and of as many tiles as there are: what drishti's
           decoder, libvpx and ffmpeg make of each stream is the encoder's reconstruction, picture for picture, and at index 0 the source itself; the small
           ones, and all that move, are judged choice by choice too (scripts/refs/vp9_enc_ref.py: whether it chose as it says it does), and in all of them every
           frame's header says what the settings asked for (its `headers`). The encoder's memory is bounded. Between them the clips have blocks and
           transforms of every size and from every reference, and so have those that are judged (`enc-all`).
  rate     its rate control (0.11.8): streams with a target, in every mode, with pictures ahead of their turn and without, judged as enc's are; and the
           index of every frame, the trial, and each attempt that was given up are those that a second controller comes to over the stream's own sizes
           (scripts/refs/vpx_rate_ref.py); the same pictures at the same indices, with no target, are the same bytes; the bits are the target's;
           and no buffer runs dry but for a key frame. `rate-model`: the model is the fit of the measured curves, and the steps are the standard's.
  matrix   every kind of size and every setting (0.11.9): each of the 64 ways that a picture may end within a block of eight, and of the 64 numbers of
           such blocks in the last superblock, 96 sizes under settings chosen so that any two values of any two of them are together in some
           clip, and settings that change before any picture; judged as enc's and rate's are. `matrix-all`: between them the clips have what
           settings can bring about.
  bd       its compression (0.11.8): eight clips of footage at four targets each, beside vpxenc's two passes at the same (scripts/vpx-bd.py). `bd-all`: over all
           of them drishti needs no more bits at equal PSNR, of no clip a quarter more, and of each what it needed when its figure was pinned.

A CASE THAT DID NOT RUN IS NOT A PASS (scripts/conflib.py): each ends MATCHED, REGRESSED or SKIPPED, and one that could not be judged is
REGRESSED.

EXIT: 0 = every case ran and matched; 1 = a regression or an unjudgeable case; 2 = no regression, but something was skipped (no network for
a stream, no libvpx, no text of the standard). VP9_CONF_ALLOW_SKIP=1 accepts a partial run (exit 0).

ENVIRONMENT:
  VP9_CONF_ONLY      a regex: run only the cases whose name matches
  VP9_CONF_SECTIONS  comma list of tables,bools,random,damaged,large,invalid,joined,vpxenc,rewrite,enc,rate,matrix,bd (default all)
  VP9_CONF_JOBS      parallel cases (default: the CPU count)
  VP9_CONF_KEEP=1    keep the work directories (build/vp9-conformance/)
"""
import functools
import hashlib
import importlib.util
import json
import math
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
choices = load('vp9_enc_ref', 'scripts', 'refs', 'vp9_enc_ref.py')
rates = load('vpx_rate_ref', 'scripts', 'refs', 'vpx_rate_ref.py')
WORK = os.path.join(ROOT, 'build', 'vp9-conformance')
SEEDS_AT = os.path.join(ROOT, 'tests', 'vp9', 'seeds')
PROG = os.path.join(ROOT, 'build', 'drishti-vp9-bools')
PROG_PLAIN = os.path.join(ROOT, 'build', 'drishti-vp9-conformance')   # the same without VBOOL_TRACE
PROG_AGAIN = os.path.join(ROOT, 'build', 'drishti-vp9-rewrite')
PROG_ENC = os.path.join(ROOT, 'build', 'drishti-vp9-enc')
CASES = {'tables': 4, 'bools': 314, 'random': 41, 'damaged': 16, 'large': 10, 'invalid': 28, 'joined': 20, 'vpxenc': 133, 'rewrite': 327, 'enc': 66, 'rate': 21, 'matrix': 113, 'bd': 33}
GENERATED = {'pics.cyr': ('vp9_pic_ref.py', 'suite'), 'leaves.cyr': ('vp9_ref.py', 'leaves'), 'drawn.cyr': ('vp9_ref.py', 'suite')}   # of tests/vp9, and by which port
SEEDS = 50       # random streams a case, of all but the last
HURT = 50        # damaged streams a case
LARGE = 2        # large streams a case, of all but the last
LONG = 200       # pictures: a stream of more is a long one
JOINED = 20      # files of several streams
REDRAWN = 20     # cases of random streams that are written again; those of 8 bits,
EIGHT = 643      # and how many of them there are
KEPT = (33, 1 << 20)   # bytes the encoder may keep: for each luma sample of whole superblocks (ADR 0003), and besides
OWN = 12         # clips a case of drishti's encoder
MOVING = 6       # and of those that move
JUDGED = 5200    # luma samples of all pictures of a clip, those of inter frames five times, for it to be judged choice by choice
SAME = 907       # frames that come out of drishti's writers as the bytes they were: no fewer, and no more, or nobody wrote them
MOST = 1 << 20   # luma samples of an invalid stream's frames, for the port to read it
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
         'no reference of a size that can be scaled': (79,), 'a reference of another format': (79,),
         'a block whose chroma has no size': (1, 82), 'a small block in a segment that is skipped': (1, 82),
         'a block that refers to a frame whose size cannot be scaled': (1, 79), 'a vector out of its range': (1, 83)}


def manifest():
    with open(os.path.join(ROOT, 'tests', 'vp9', 'vectors.tsv')) as f:
        return [gate8.Vector(x) for x in f if not x.startswith('#')]


def driven(wd, stream, poison=False, plain=False):
    """drishti's driver over the IVF file, plain: the one built without the trace: (its lines, the SUMMARY, [ a chunk's number, the MD5 of the picture a player gets of it ]), or
    (None, what went wrong)"""
    build = os.path.join(wd, 'build')
    shutil.rmtree(build, ignore_errors=True)
    os.makedirs(build)
    with open(os.path.join(build, 'vp9-input.ivf'), 'wb') as f:
        f.write(stream)
    if poison:
        open(os.path.join(build, 'vp9-poison'), 'w').close()
    r = subprocess.run([PROG_PLAIN if plain else PROG], cwd=wd, capture_output=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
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
    if v.name in GENERATED:
        return gate8.generated('vp9', v.name, GENERATED[v.name])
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
        runs = [ex.submit(driven, os.path.join(wd, 'used' if poison else 'clean'), stream, poison, poison) for poison in (False, True)]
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
        bad = gate8.first_difference(*([x for x in lines if not poison or x[0] not in 'bt'] for lines in (got[0], theirs)))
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


def hurt(wd, stream, want, did):
    """a file of which some frames are to be refused, as the port has it in `want`: None when drishti refuses those and no other and has the port's
    lines of the rest, and libvpx has them too up to the first that is refused; or what differs"""
    got, why = driven(wd, stream)
    if got is None:
        return why
    mine = by_frame(got[0])
    undefined(want, mine)
    said = ['read' if x[0][0] != 'E' else 'passed' if x[0].endswith(' 77') else 'refused' for x in mine]
    if said != [w for w, _ in want]:
        return 'its frames are %s and not %s' % (said, [w for w, _ in want])
    for w in said:
        did[w] += 1
    did['pictures'] += sum(x[-1][0] == 'p' for x in mine)
    did['vague'] += sum(x[-1] == 'p -' for x in mine)
    for x, (w, y) in zip(mine, want):
        if w == 'refused' and int(x[0].split()[2]) not in CODES.get(y, (81,)):
            return 'it has error %s for: %s' % (x[0].split()[2], y)
    bad = gate8.first_difference([y for x, (w, _) in zip(mine, want) if w == 'read' for y in x], [y for w, x in want if w == 'read' for y in x])
    if bad:
        return 'drishti and the port, %s' % bad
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
        return 'libvpx reads another frame before number %d' % min(first, at)
    if stray and at <= first:
        did['strays'] += 1
    elif first == len(said):
        did['whole'] += 1
        if code or len(theirs) != first:
            return 'libvpx refuses what drishti reads (exit %d, %d frames)' % (code, len(theirs))
    elif want[first][1] in LAXER:
        did['laxer'] += 1
    elif not code or len(theirs) > first and theirs[first][0][0] != 'E':
        return 'libvpx reads frame %d, which is refused: %s' % (first, want[first][1])
    return None


def tally():
    return dict.fromkeys(('read', 'passed', 'refused', 'pictures', 'vague', 'strays', 'whole', 'laxer'), 0)


def damaged_case(v, wd):
    tables, did, others = ref.Tables(), tally(), []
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
        bad = hurt(wd, stream, want, did)
        if bad:
            return 'mutant %d: %s' % (k, bad)
    if not did['read'] or not did['refused']:
        return 'not every kind of frame was there: %s' % did
    return True, '%d frames read, %d pictures, %d of them not defined, %d refused, %d passed over; of %d streams %d have nothing refused, and of %d libvpx is known to refuse less' % (
        did['read'], did['pictures'], did['vague'], did['refused'], did['passed'], HURT, did['whole'], did['laxer']) + (
        ', and %d end where it refuses more' % did['strays'] if did['strays'] else '')


def by_runs(wd, stream, mine, said):
    """a file without the port: drishti's lines by frame and what became of each. vpxdec ends with the first frame that it cannot decode, so
    each run of frames that drishti reads between two that it does not is given to it by itself (such a run begins with a frame that needs none
    before it), and with the one behind it that was refused: libvpx has drishti's lines of the run, and refuses that one. None, or what differs"""
    frames = [f for c in ref.chunks(stream) for f in ref.superframe(c) or [c]]
    if len(frames) != len(said):
        return 'cannot judge: %d frames, and %d are told of' % (len(frames), len(said))
    number = lambda f: [f[0].split(' ', 2)[2] if x is f[0] and x.count(' ') > 1 else x for x in f]   # (its number is another here)
    at = 0
    while at < len(said):
        if said[at] == 'passed':
            at += 1
            continue
        end = at
        while end < len(said) and said[end] == 'read':
            end += 1
        refused = end < len(said) and said[end] == 'refused'
        path = os.path.join(wd, 'run.ivf')
        with open(path, 'wb') as f:
            f.write(ivf(frames[at:end + refused]))
        theirs, code = traced(wd, path)
        theirs = [f for f in by_frame(theirs) if f[0][0] != 'E']
        if [number(f) for f in theirs] != [number(f) for f in mine[at:end]] or bool(code) != refused:
            return 'libvpx reads %d of the %d frames from number %d on, or other ones, and ends with exit %d' % (len(theirs), end - at, at, code)
        at = end + refused
    return None


def invalid_case(v, wd):
    path, why = v.file()
    if path is None:
        return why
    with open(path, 'rb') as f:
        stream = ivf(list(ref.chunks(f.read())))
    did = tally()
    try:
        want = list(ref.outcomes(stream, ref.Tables(), pic, MOST))
    except ref.TooLarge:
        want = None
    if want is not None:
        bad = hurt(wd, stream, want, did)
        if bad:
            return bad
    else:   # too large for the port: libvpx says what is to be read
        got, why = driven(wd, stream)
        if got is None:
            return why
        mine = by_frame(got[0])
        said = ['read' if x[0][0] != 'E' else 'passed' if x[0].endswith(' 77') else 'refused' for x in mine]
        for x in said:
            did[x] += 1
        bad = by_runs(wd, stream, mine, said)
        if bad:
            return bad
    if not did['refused'] and not did['passed']:
        return 'nothing of it is refused'
    return True, '%d frames refused, %d read, %d passed over%s' % (did['refused'], did['read'], did['passed'], '' if want is not None else ', libvpx alone the judge')


def ivf(chunks):
    return ref.vp8.ivf(chunks, 16, 16).replace(b'VP80', b'VP90', 1)


def kinds(data):
    """the chunks of a file, and the format and the size of its first frame"""
    chunks, s = list(ref.chunks(data)), ref.Stream(ref.Tables())
    s.most = 1 << 32
    try:
        s.uncompressed_header(ref.Bits(ref.superframe(chunks[0])[0]))
    except ref.Refused:
        pass
    return chunks, (s.w, s.h, s.depth, s.ssx, s.ssy)


def joined_case(v, wd):
    vectors = manifest()
    parts, why = v.parts([x for x in vectors if x.name[:4] != 'vp90'] * 6 + vectors, kinds)   # (the few of other formats have a chance)
    if parts is None:
        return why
    stream = ivf([c for chunks, _, n in parts for c in chunks[:n]])
    got, why = driven(wd, stream)
    if got is None:
        return why
    if ' passed 0 error 0 ' not in got[1]:
        return got[1]
    theirs, code = traced(wd, os.path.join(wd, 'build', 'vp9-input.ivf'))
    bad = 'libvpx does not decode it' if code else gate8.first_difference(got[0], theirs)
    if bad:
        return bad
    at, want, shown = 0, [], showing(stream, theirs)
    for chunks, sums, n in parts:
        here = [k for k in shown if at <= k < at + n]
        want += zip(here, sums)
        at += n
    if got[2] != want:
        return 'a player gets %d pictures of %d, the first wrong one that of chunk %s' % (len(got[2]), len(want), [b[0] for a, b in zip(got[2], want) if a != b][:1])
    return True, '%d streams, %d chunks, %d pictures' % (len(parts), at, len(want))


def by_ffmpeg(stream):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-threads', '1', '-c:v', 'vp9', '-i', stream, '-map', '0:v:0', '-noautoscale', '-fps_mode', 'passthrough', '-f', 'framemd5', '-'],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    return [x.split(',')[-1].strip() for x in r.stdout.splitlines() if x and x[0] != '#']


# the fields of a line h (scripts/refs/vpx_ref.py) that a clip may be there for
SAYS = {'resilient': 0, 'intra_only': 1, 'depth': 3, 'color': 4, 'ssx': 6, 'ssy': 7, 'hp': 17, 'filter': 18, 'parallel': 20, 'ctx': 21, 'level': 22, 'sharp': 23, 'q': 31,
        'cols': 35, 'rows': 36, 'tx': 37, 'refs': 38}


def elements(stream, lines):
    """what a stream has: NAME=VALUE of each of SAYS in any frame, and profile, hidden, existing, segments, temporal, sizes (how many) and superframe"""
    had, sizes = set(), set()
    for x in map(str.split, lines):
        if x[0] == 'h':
            had |= {'%s=%s' % (name, x[1 + k]) for name, k in SAYS.items()}
        elif x[0] == 'F':
            had |= {'profile=' + x[4], 'hidden=%d' % (x[3] == '0'), 'key=' + x[2]}
            sizes.add(tuple(x[5:7]))
        elif x[0] == 's':
            had |= {'segments=1', 'temporal=' + x[2]}
        elif x[0] == 'X':
            had.add('existing=1')
    return had | {'sizes=%d' % len(sizes)} | ({'superframe=1'} if any(len(ref.superframe(c) or ()) > 1 for c in ref.chunks(stream)) else set())


def clips():
    """What vpxenc makes: each speed at sizes of all kinds, every profile, then its tools one by one, with what the stream must have (`elements`). A
    stream of no options has none of it; where no header says whether an option was followed there is none."""
    Clip, out, sizes = gate8.Clip, [], '16x16 34x18 64x64 90x68 176x144 208x120 130x210 322x34 1x1 175x143'.split()
    speeds = ['--best'] + ['--good --cpu-used=%d' % n for n in range(6)] + ['--rt --cpu-used=%d' % n for n in range(4, 10)]
    for k, speed in enumerate(speeds):
        for n in range(5):
            size = sizes[(k + 3 * n) % len(sizes)]
            out.append(Clip('%s-%s' % (speed.replace('--', '').replace(' cpu-used=', ''), size), 'life' if size == '1x1' else list(gate8.SOURCES)[(k + n) % 6], size,
                            '%s --passes=%d --end-usage=%s --cq-level=%d --target-bitrate=%d' % (speed, 1 if speed[2] == 'r' else 1 + (k + n) % 2, ('q', 'cq', 'vbr')[k % 3], (8, 20, 36, 56)[(k + n) % 4],
                                                                                                (2000, 400, 100)[(k + 2 * n) % 3])))
    for depth, profile in ((8, 1), (10, 3), (12, 3)):
        for f in ('422', '440', '444'):
            for how, speed in (('good', '--good --cpu-used=2'), ('rt', '--rt --cpu-used=7')):
                pix = 'yuv%sp%s' % (f, '' if depth == 8 else '%dle' % depth)
                out.append(Clip('%s-%s' % (pix, how), 'zoom' if how == 'rt' else 'test', '130x74' if f == '444' else '90x68', '%s --profile=%d --i%s --bit-depth=%d --input-bit-depth=%d' % (speed, profile, f, depth, depth),
                                'profile=%d depth=%d ssx=%d ssy=%d' % (profile, depth, f == '422', f == '440'), 10, pix))
    for depth in (10, 12):
        for how, speed in (('good', '--good --cpu-used=1'), ('rt', '--rt --cpu-used=6'), ('lossless', '--lossless=1')):
            out.append(Clip('yuv420p%dle-%s' % (depth, how), 'life', '130x74', '%s --profile=2 --bit-depth=%d --input-bit-depth=%d' % (speed, depth, depth), 'profile=2 depth=%d' % depth, 10, 'yuv420p%dle' % depth))
    live = '--rt --cpu-used=7 --end-usage=cbr --lag-in-frames=0 '
    for name, options, has in (
            ('lossless', '--lossless=1', 'q=0 tx=0'), ('q0', '--min-q=0 --max-q=0', ''), ('q63', '--min-q=63 --max-q=63', 'q=255'), ('sharp7', '--sharpness=7', ''),
            ('parallel', '--frame-parallel=1', 'parallel=1'), ('resilient', '--error-resilient=1', 'resilient=1'), ('no-loop', '--disable-loopfilter=2', '!level=1 level=0'),
            ('aq1', '--aq-mode=1 --cq-level=30 --end-usage=q', 'segments=1'), ('aq2', '--aq-mode=2 --target-bitrate=100 --end-usage=vbr', 'segments=1'), ('aq3', live + '--aq-mode=3 --target-bitrate=100', 'segments=1'),
            ('aq4', '--aq-mode=4', 'segments=1'), ('altref-aq', '--alt-ref-aq=1 --aq-mode=0', ''), ('keys', '--kf-max-dist=3', ''), ('all-key', '--kf-max-dist=0', '!key=0'), ('no-key', '--disable-kf', ''),
            ('screen', live + '--tune-content=screen', ''), ('screen-good', '--tune-content=screen', ''), ('film', '--tune-content=film', ''), ('ssim', '--tune=ssim', ''),
            ('noise', live + '--noise-sensitivity=2', ''), ('static', live + '--static-thresh=1000', ''), ('boost', live + '--gf-cbr-boost=100', ''), ('periodic', live + '--frame-boost=1', ''),
            ('bt2020', '--color-space=bt2020', 'color=5'), ('no-tpl', '--enable-tpl=0', ''), ('one-pass', '--passes=1', ''), ('kf-filter', '--enable-keyframe-filtering=1 --lag-in-frames=12', ''),
            ('level', '--target-level=10', ''), ('row-mt', '--row-mt=1', '')):
        out.append(Clip(name, 'cuts' if 'key' in name else 'test', '176x144', options, has))
    out += [Clip('columns2', 'test', '512x34', '--tile-columns=1', 'cols=1'), Clip('columns4', 'zoom', '1024x18', '--tile-columns=2 --cpu-used=4', 'cols=2', 6),
            Clip('columns4-rt', 'test', '1100x34', '--rt --cpu-used=8 --tile-columns=2', 'cols=2', 6), Clip('rows2', 'test', '66x130', '--tile-rows=1', 'rows=1'),
            Clip('rows4', 'zoom', '66x258', '--tile-rows=2', 'rows=2'), Clip('rows2-thin', 'life', '90x66', '--tile-rows=2 --rt --cpu-used=5', 'rows=1'),
            Clip('columns-rows', 'cuts', '520x130', '--tile-columns=1 --tile-rows=1 --cpu-used=5 --frame-parallel=1', 'cols=1 rows=1 parallel=1', 6),
            Clip('starved', 'cuts', '176x144', live + '--target-bitrate=20 --drop-frame=60 --buf-sz=200 --buf-initial-sz=100 --buf-optimal-sz=150', 'q=255', 30),
            Clip('resized', 'zoom', '208x176', '--resize-allowed=1 --resize-width=104 --resize-height=88', '')]
    for n, (source, size, options, has) in enumerate((('test', '176x144', '--lag-in-frames=16 --end-usage=vbr --target-bitrate=200', ''), ('life', '90x68', '--lag-in-frames=25 --good --cpu-used=1', ''),
                                                      ('zoom', '90x68', '--lag-in-frames=12 --good --cpu-used=1 --arnr-maxframes=7 --arnr-strength=5 --arnr-type=3', ''), ('test', '130x74', '--lag-in-frames=25 --cpu-used=0', 'refs=2'))):
        out.append(Clip('altref%d' % n, source, size, '--passes=2 --auto-alt-ref=1 ' + options, 'hidden=1 superframe=1 ' + has, 30))
    for n in (2, 6):
        out.append(Clip('layers%d' % n, 'test', '90x68', '--passes=2 --auto-alt-ref=%d --lag-in-frames=25 --good --cpu-used=1' % n, 'hidden=1 superframe=1 existing=1', 34))
    return out


def vpxenc_case(v, wd):
    stream, why = gate8.encoded(v, wd, 'vp9')
    if stream is None:
        return why
    got, why = driven(wd, stream)
    if got is None:
        return why
    if ' passed 0 error 0 ' not in got[1]:
        return got[1]
    want = list(ref.outcomes(stream, ref.Tables(), pic, MOST))
    mine = by_frame(got[0])
    undefined(want, mine)
    if any(w != 'read' for w, _ in want):
        return 'cannot judge: the port does not read frame %d' % [w for w, _ in want].index('refused')
    bad = gate8.first_difference([x for f in mine for x in f], [x for _, f in want for x in f])
    if bad:
        return 'drishti and the port, %s' % bad
    theirs, code = traced(wd, os.path.join(wd, 'clip.ivf'))
    bad = 'it does not decode' if code else gate8.first_difference(got[0], theirs)
    if bad:
        return 'libvpx, %s' % bad
    theirs = by_ffmpeg(os.path.join(wd, 'clip.ivf'))
    if theirs != [x for _, x in got[2]] or not theirs:
        return 'ffmpeg has %d pictures, a player %d, the first other one %s' % (len(theirs), len(got[2]), [n for n, (a, (_, b)) in enumerate(zip(theirs, got[2])) if a != b][:1])
    why = gate8.lacks(v, elements(stream, got[0]))
    if why:
        return why
    return True, '%d frames, %d pictures, %d bytes' % (len(mine), len(theirs), len(stream))


def rewritten(wd, stream):
    """the IVF file's bytes through the rewrite driver: (where the new one is, its frames, how many of them have the same bytes), or (None, what went wrong)"""
    build = os.path.join(wd, 'build')
    shutil.rmtree(build, ignore_errors=True)
    os.makedirs(build)
    with open(os.path.join(build, 'vp9-input.ivf'), 'wb') as f:
        f.write(stream)
    r = subprocess.run([PROG_AGAIN], cwd=wd, capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    m = re.fullmatch(r'SUMMARY frames=(\d+) same=(\d+) alike=\d+ error=0', r.stdout.strip())
    if r.returncode or not m:
        return None, 'the rewrite driver ended with exit %d: %s' % (r.returncode, r.stdout.strip()[-200:])
    again = os.path.join(build, 'vp9-again.ivf')
    with open(again, 'rb') as f:
        same = sum(a == b for a, b in zip(*([x for c in ref.chunks(data) for x in ref.superframe(c) or [c]] for data in (stream, f.read()))))
    if same != int(m[2]):                            # (what a driver says of itself is held to what it wrote)
        return None, 'the rewrite driver says that %s frames are the same bytes, and %d are' % (m[2], same)
    return (again, int(m[1]), same), None


def eight(stream):
    """whether every frame of the IVF file's bytes has 8 bits a sample (profiles 0 and 1)"""
    return all(f[0] >> 4 & 1 == 0 for chunk in ref.chunks(stream) for f in ref.superframe(chunk))   # (frame_marker, then the profile's low bit and its high one)


def rewrite_case(v, wd):
    """a stream of the manifest, or `v.seeds` drawn ones: what libvpx makes of it before and behind drishti's writers"""
    if hasattr(v, 'seeds'):
        tables, streams = ref.Tables(), []
        for seed in v.seeds:
            stream = ref.drawn(seed, tables, False)[0]
            if eight(stream):
                streams.append(('seed %d' % seed, stream))
    else:
        files, why = v.files()
        if files is None:
            return why
        with open(files[0], 'rb') as f:
            streams = [(v.name, ivf(list(ref.chunks(f.read()))))]
    frames = same = 0
    for name, stream in streams:
        got, why = rewritten(wd, stream)
        if got is None:
            return '%s: %s' % (name, why)
        before, behind = (traced(wd, x) for x in (os.path.join(wd, 'build', 'vp9-input.ivf'), got[0]))
        if before[1] or not before[0]:
            return '%s: libvpx does not decode it' % name
        before, behind = ([x for x in lines if x[0] in 'FXp'] + ['exit %d' % code] for lines, code in (before, behind))
        bad = gate8.first_difference(behind, before)
        if bad:
            return '%s: behind the writers and before them, %s' % (name, bad)
        n = sum(x[0] in 'FX' for x in before)
        if n != got[1]:
            return '%s: %d frames written, libvpx has %d' % (name, got[1], n)
        frames, same = frames + n, same + got[2]
    return True, '%d frames of %d streams, %d of them the same bytes' % (frames, len(streams), same)


def the_same(results):
    """whether the frames that are the same bytes are as many as there were, and the drawn streams"""
    got = [(r[1].startswith('drawn-'), re.fullmatch(r'\d+ frames of (\d+) streams, (\d+) of them the same bytes', r[3])) for r in results if r[0] == 'rewrite']
    if not all(m for _, m in got):
        return 'rewrite', 'rewrite-all', 'REGRESSED', 'not all of them were judged'
    n, drawn = sum(int(m[2]) for d, m in got if not d), sum(int(m[1]) for d, m in got if d)
    right = (n, drawn) == (SAME, EIGHT)
    return 'rewrite', 'rewrite-all', 'MATCHED' if right else 'REGRESSED', '%d frames of the 306 are the same bytes, %d drawn streams%s' % (
        n, drawn, '' if right else ', not %d and %d' % (SAME, EIGHT))


class Own(gate8.Own):
    """a clip for drishti's encoder: what ffmpeg makes it of, and the driver's settings (programs/vp9-enc.cyr)"""
    def judged(self):
        if self.source.startswith('rule=') or self.all:
            return True
        k = dict(choices.DEFAULTS, **self.sets)
        inter = self.frames - 1 if k['decide'] & choices.INTER and k['keyint'] != 1 else 0   # (which take the port some five times as long)
        hidden = sum(not c.show for c in choices.plan(k, self.frames))
        return self.w * self.h * (self.frames + 4 * inter + 5 * hidden) * (1 + (k['decide'] & choices.FULL > 0)) <= JUDGED


# pictures whose scenes come back after others, which one of a longer memory is predicted from, and one that moves
SCENES = (gate8.RETURN,
          "testsrc2=s={0}x{1}:r=30,scroll=h=0.03:v=0.02")
# ffmpeg's sources, and black and white noise, which is as far from any prediction as a picture can be
OWN_SOURCES = gate8.OWN_SOURCES + tuple(SCENES * 2) + tuple("nullsrc=s={0}x{1}:r=30,geq=lum='255*gt(random(%d)\\,0.5)':cb='255*gt(random(2)\\,0.5)':cr='255*gt(random(3)\\,0.5)'" % k for k in (1, 4))


def own(seed):
    """one drawn clip: a third are small enough to be judged choice by choice"""
    r = random.Random('enc %d' % seed)
    w, h = [lambda: (r.randint(1, 50), r.randint(1, 50)), lambda: (r.randint(16, 200), r.randint(16, 200)), lambda: r.choice((
        (r.randint(1, 17), r.randint(100, 300)), (r.randint(256, 1100), r.randint(1, 40))))][seed % 3]()
    decide = r.choice((127, 127, 127, 127, 383, 63, 64, r.randint(0, 127)))
    return Own(r.choice(OWN_SOURCES).format(max(w, 16), max(h, 16)), w, h, r.choice((1, 2, 3, 6)) if seed % 3 == 0 else r.choice((1, 2, 4, 9)),
               q=r.choice((0, 0, 1, 2, 20, 60, 100, 140, 180, 199, 200, 220, 255, r.randint(0, 255))), qstep=r.choice((0, 0, 77)), made=r.choice((-1, -1, -1, 0, 255)), decide=decide,
               level=r.choice((-1, -1, -1, 0, 63, r.randint(1, 62))), sharp=r.choice((0, 0, r.randint(1, 7))), tiles=r.choice((0, 0, 1, 2, 6)), rows=r.choice((0, 0, 1, 2)),
               refs=r.choice((3, 3, 2, 1)), keyint=r.choice((0, 0, 0, 1, 3)), force=r.choice((0, 0, 0, 2)), ahead=r.choice((0, 0, 3, 5)), aheadq=r.choice((-1, -1, 0, r.randint(0, 255))))


def moving(seed):
    """one of vp9_enc_ref.py's own kinds of clips, which give an encoder something to choose from: textures and hills that move, scenes that come back; all are judged"""
    r = random.Random('moving %d' % seed)
    kind, wide = r.choice((4, 4, 6, 7, 10, 10, 11)), r.random() < .3
    w, h = (r.randint(33, 64), r.randint(24, 40)) if wide else (r.randint(9, 36), r.randint(9, 36))
    frames = r.choice((2, 3)) if wide else r.choice((3, 5, 6, 7))
    return Own('rule=%d' % kind, w, h, frames, q=r.choice((0, 10, 25, 40, 60, 90, 120, 160, 200, 230)), decide=r.choice((127, 127, 127, 127, 383)), refs=r.choice((3, 3, 3, 3, 2, 1)),
               ahead=r.choice((0, 0, 2, 3, 4)), aheadq=r.choice((-1, -1, 0, 30)), keyint=r.choice((0, 0, 0, 4)), force=r.choice((0, 0, 0, 0, 3)), rows=r.choice((0, 0, 0, 1)))


FADE = 'testsrc2=s={0}x{1}:r=30,fade=t=in:s=1:n=16'      # (the light changes over the first two groups of eight)
LOOKS = (                                            # source, sides, pictures, how many frames ahead of their turn, settings
    (FADE, 96, 64, 31, 2, dict(q=90, look=8)), (FADE, 80, 72, 12, 0, dict(q=140, look=5)), (SCENES[1], 64, 80, 22, 5, dict(q=70, look=4, keyint=9, aheadq=40)),
    (SCENES[1], 100, 50, 19, 2, dict(q=110, look=16, force=7)), (SCENES[0], 48, 48, 9, 2, dict(q=50, look=3)), (gate8.CUTS, 96, 72, 23, 2, dict(q=100, look=8)),
    ('rule=10', 24, 24, 8, 2, dict(q=60, look=4)), ('rule=4', 32, 30, 7, 0, dict(q=80, look=3, refs=2)))


def owns():
    out = [gate8.Owns('own-%d' % k, [own(s) for s in range(k * OWN, (k + 1) * OWN)]) for k in range(40)]
    out += [gate8.Owns('moving-%d' % k, [moving(s) for s in range(k * MOVING, (k + 1) * MOVING)]) for k in range(12)]
    # scenes that change, half of the clips judged choice by choice
    out.append(gate8.Owns('own-scenes', [Own(gate8.CUTS.format(w, h), w, h, n, **sets) for w, h, n, sets in ((96, 64, 23, dict(q=60)), (128, 96, 23, dict(q=160, refs=2)), (72, 75, 23, dict(q=90)),
                                                                                                       (32, 24, 23, dict(q=60)), (24, 24, 9, dict(q=150, refs=2)))]))
    for c in out[-1].clips:
        c.cuts, c.all = True, c.w == 24
    # an encoder that chooses for itself which pictures are coded ahead of their turn, and how many it is to choose: where the light changes none, before key frames and at
    # the end as many as fit; two of them judged choice by choice
    out.append(gate8.Owns('own-look', [Own(source.format(w, h), w, h, n, **sets) for source, w, h, n, _, sets in LOOKS]))
    for c, x in zip(out[-1].clips, LOOKS):
        c.cuts, c.early = False, x[4]
    for w, h, frames, sets in ((640, 360, 2, dict(q=60)), (4100, 66, 3, dict(q=100, decide=65, tiles=1)), (66, 4100, 3, dict(q=140, decide=65, rows=1)), (1024, 576, 3, dict(q=130, decide=101, ahead=2)), (1280, 720, 1, dict(q=120, tiles=2)), (1920, 1080, 1, dict(q=200, tiles=6, rows=2, decide=41)), (3840, 2160, 2, dict(q=40, tiles=1, decide=32)),
                               (4097, 66, 1, dict(q=100, decide=5)), (65536, 8, 1, dict(q=100, tiles=6, decide=1)), (65535, 65, 1, dict(q=180, decide=0)), (9, 65536, 1, dict(q=100, rows=2, decide=1))):
        out.append(gate8.Owns('own-%dx%d' % (w, h), [Own('testsrc2=s=%dx%d:r=30' % (min(w, 4096), min(h, 4096)), w, h, frames, **sets)]))
    return out


def coded(c, wd):
    """the clip c through drishti's encoder, judged by all three decoders: ( the stream, its reconstruction, the source, what the driver said, its SUMMARY's
    fields ), or what is wrong. What a decoder makes of it is the encoder's own reconstruction, to every one of them"""
    at = os.path.join(wd, 'enc')
    shutil.rmtree(at, ignore_errors=True)
    os.makedirs(os.path.join(at, 'build'))
    files = {x: os.path.join(at, 'build', 'vp9-enc' + x) for x in ('.yuv', '.cfg', '.ivf', '-recon.yuv')}
    rule = re.fullmatch(r'rule=(\d+)', c.source)
    if rule:
        with open(files['.yuv'], 'wb') as f:
            f.write(choices.clip(c.w * c.h, c.w, c.h, int(rule[1]), c.frames))
    else:
        of = ['-i', os.path.join(gate8.VDIR, c.source)] if c.source.endswith('.webm') else ['-f', 'lavfi', '-i', c.source]
        r = subprocess.run(['ffmpeg', '-v', 'error', '-y'] + of + ['-vf', 'scale=%d:%d,format=yuv420p' % (c.w, c.h), '-frames:v', str(c.frames), '-f', 'rawvideo',
                            files['.yuv']], stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT)
    size = c.w * c.h + 2 * ((c.w + 1) // 2) * ((c.h + 1) // 2)
    if not rule and r.returncode or os.path.getsize(files['.yuv']) != size * c.frames:
        return 'cannot judge: ffmpeg makes no clip %s' % c
    r, last, got = driver(at, c, c.sets)
    if r.returncode or not last.startswith('SUMMARY frames=%d ' % c.frames):
        return '%s: the encoder ended with exit %d: %s' % (c, r.returncode, last)
    # what is kept is bounded by the picture, in whole superblocks, and the copies that a lookahead holds; what a call works with by the frame it makes, and by those it
    # made on the way there
    most = KEPT[0] * 4096 * ((c.w + 63) // 64) * ((c.h + 63) // 64) + 10 * int(got['largest']) + KEPT[1] + c.sets.get('look', 0) * (3 * (c.w + 15 & ~15) * (c.h + 1) + 1024)
    if int(got['taken']) > most + sum(int(x.split()[-1]) for x in r.stdout.splitlines() if x.startswith(('TRIAL ', 'GAVE '))):
        return '%s: it took %s bytes of memory, and %d are the most' % (c, got['taken'], most)
    with open(files['.ivf'], 'rb') as f, open(files['-recon.yuv'], 'rb') as g:
        stream, recon = f.read(), g.read()
    want = [hashlib.md5(recon[i:i + size]).hexdigest() for i in range(0, len(recon), size)]
    said, why = driven(wd, stream)
    if said is None:
        return '%s: %s' % (c, why)
    if [x for _, x in said[2]] != want or len(want) != c.frames:
        return "%s: drishti's decoder has %d pictures, the encoder %d, or another one" % (c, len(said[2]), len(want))
    theirs = traced(wd, files['.ivf'])
    bad = 'it does not decode it' if theirs[1] else gate8.first_difference(said[0], theirs[0])
    if bad:
        return '%s: libvpx, %s' % (c, bad)
    theirs = by_ffmpeg(files['.ivf'])
    if theirs != want:
        return '%s: ffmpeg has %d pictures, or another one' % (c, len(theirs))
    with open(files['.yuv'], 'rb') as f:
        return stream, recon, f.read(), r.stdout, got


def driver(at, c, sets):
    """the encoder's driver over the clip that is there, set so: how it ended, its last line, and that line's fields"""
    with open(os.path.join(at, 'build', 'vp9-enc.cfg'), 'w') as f:
        f.write('w=%d h=%d frames=%d %s\n' % (c.w, c.h, c.frames, gate8.settings(sets)))
    r = subprocess.run([PROG_ENC], cwd=at, capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    last = (r.stdout.strip().splitlines() or [''])[-1]
    return r, last, dict(re.findall(r'(\w+)=([-\d,]+)', last))


def lit(c, sets, yuv):
    """the settings, and of an encoder that looks ahead by itself where the light changes"""
    return dict(sets, light=functools.cache(functools.partial(choices.light, yuv, c.w, c.h))) if sets.get('look') else sets


def scened(c, sets, stream, recon, yuv, said):
    """the settings, and which pictures became key frames because a scene begins with them, and were tried for that; or Wrong"""
    if 'SCENE ' not in said:
        return sets
    scenes, tried = choices.tried(said, sets, stream, recon, yuv, c.w, c.h)
    return dict(sets, scenes=scenes, tried=tried)


def weighed(c, sets, tables, stream, recon, yuv):
    """whether each setting has done what it says, and, where the clip is small enough, each choice is the one that costs least: how many blocks were judged, and
    what the judge was told of them; or Wrong"""
    if choices.headers(stream, c.w, c.h, sets, tables) != c.frames:
        raise choices.Wrong('other frames in the stream')
    told = []
    return choices.judge(stream, yuv, sets, recon, tables, told) if c.judged() else 0, told


def enc_case(v, wd):
    """drishti's encoder over the clips"""
    tables, tot, judged, blocks, cuts = ref.Tables(), {}, {}, 0, 0
    for c in v.clips:
        made = coded(c, wd)
        if isinstance(made, str):
            return made
        stream, recon, yuv, said, got = made
        size = len(yuv) // c.frames
        k, shown = dict(choices.DEFAULTS, **c.sets), 0
        for frame in choices.plan(k, c.frames):   # (index 0 loses nothing, and no decoder can say that something was)
            if frame.show:
                if not frame.q and recon[shown * size:(shown + 1) * size] != yuv[shown * size:(shown + 1) * size]:
                    return '%s: picture %d is not what it was, at index 0' % (c, shown)
                shown += 1
        try:
            sets = scened(c, lit(c, c.sets, yuv), stream, recon, yuv, said)
            cuts += len(sets.get('scenes', ()))
            if c.sets.get('look'):
                with_one = len(choices.early(dict(choices.DEFAULTS, **sets), c.frames))
                if with_one != c.early:
                    return '%s: %d frames ahead of their turn, and %d are to be' % (c, with_one, c.early)
            n, told = weighed(c, sets, tables, stream, recon, yuv)
        except choices.Wrong as x:
            return '%s: %s' % (c, x)
        blocks += n
        for k, n in enumerate(choices.kinds(told) + [sum(not show for _, _, show in told)] if c.judged() else []):
            judged[k] = judged.get(k, 0) + n
        for k, n in enumerate(got['blocks'].split(',')):
            tot[k] = tot.get(k, 0) + int(n)
    if v.clips[0].cuts and not cuts:
        return "none of its scenes begins with a key frame"
    with open(os.path.join(WORK, 'had-' + v.name), 'w') as f:   # (for `everything`)
        json.dump(dict(tot, judged=blocks, **{'judged %d' % k: n for k, n in judged.items()}), f)
    return True, '%d clips, %d blocks judged%s' % (len(v.clips), blocks, ', %d scenes' % cuts if cuts else '')


# ---- rate control

VBR, CBR, CQ = 1, 2, 3                               # VP9ENC_RC_*
FOOTAGE = 'vp90-2-02-size-130x132.webm'              # a person who talks, 130 x 132, out of libvpx's own streams
# the name, the source, its size, how many pictures; how far from the target the bits may be, in percent (None: the clip is there for something else);
# and the settings. (Those with pictures ahead of their turn that are shorter than a second come out up to an eighth under their target: no picture is coded finer than the hidden
# one behind it, so the last ones cannot spend what is left. Over five clips of 20 pictures that is worth 6.2% of the bits at equal quality, and 3.6% off the target on average and not 4.7%)
RATES = [
    ('footage-vbr', FOOTAGE, 130, 132, 9, 8, dict(bps=150000, told=1)),
    ('footage-ahead', FOOTAGE, 130, 132, 9, 13, dict(bps=150000, told=1, ahead=4, fpsn=30000, fpsd=1001)),
    ('footage-cbr', FOOTAGE, 130, 132, 9, 8, dict(bps=120000, told=1, rc=CBR, buf=500, init=300, ahead=3)),
    ('footage-cq', FOOTAGE, 130, 132, 9, None, dict(bps=90000, rc=CQ, q=90, keyint=6)),
    ('scenes', SCENES[0], 96, 64, 24, 14, dict(bps=200000, told=1, ahead=5)),
    ('pan-untold', SCENES[1], 128, 96, 20, None, dict(bps=250000, fpsn=25, keyint=9, ahead=4, tiles=1)),
    ('pan-keys', OWN_SOURCES[1], 128, 96, 8, 6, dict(bps=900000, told=1, decide=63)),
    ('late', SCENES[1], 96, 96, 20, None, dict(bps=120000, q=60, **{'from': 7}, force=14, ahead=4, aheadq=30)),
    ('noise-dry', OWN_SOURCES[4], 96, 80, 20, None, dict(bps=40000, rc=CBR, buf=150, init=150, qmax=200, ahead=4)),
    ('drops', SCENES[1] + ',noise=alls=30:allf=t', 96, 80, 16, None, dict(bps=8000, rc=CBR, buf=120, init=120, ahead=3)),
    ('cuts', gate8.CUTS, 128, 96, 28, 8, dict(bps=250000, told=1)),
    ('cuts-cbr', gate8.CUTS, 96, 64, 24, None, dict(bps=70000, rc=CBR, buf=250, init=200, keyint=13, ahead=5)),
    ('look', FOOTAGE, 130, 132, 9, 13, dict(bps=150000, told=1, look=4)),
    ('look-fade', FADE, 96, 64, 30, None, dict(bps=150000, look=7, keyint=20)),
    ('small-look', 'rule=10', 24, 24, 9, None, dict(bps=30000, rc=CBR, buf=250, init=250, look=3)),
    # a target that begins where a frame would be coded ahead of its turn, and is not, and a scene that is better a key frame and fits nowhere
    ('late-ahead', SCENES[1], 96, 80, 14, None, dict(bps=150000, q=90, **{'from': 5}, ahead=4)),
    ('scene-dry', SCENES[1], 118, 85, 16, None, dict(bps=3000, rc=CBR, q=161, told=1, buf=500, init=0, ahead=5)),
    ('small-dry', 'rule=10', 24, 24, 9, None, dict(bps=9000, rc=CBR, buf=250, init=250, ahead=3)),
    ('small-cut', 'rule=7', 30, 22, 9, None, dict(bps=40000, rc=CBR, buf=300, init=250, refs=2)),
]


class Rate(Own):
    def __init__(self, name, source, w, h, frames, within, sets):
        super().__init__(source.format(max(w, 16), max(h, 16)), w, h, frames, **sets)
        self.name, self.within = name, within

    def judged(self):
        return self.source.startswith('rule=')


def rate_model(v, wd):
    """the model and the steps"""
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'refs', 'vpx_rate_ref.py'), 'vp9'], capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode:
        return 'vpx_rate_ref.py: ' + r.stderr.strip()[-300:]
    return (True, r.stdout.split('\n')[3]) if "the standard's" in r.stdout else "cannot judge: the steps were not held to the standard's text"


def followed(c, made, wd):
    """a stream that has a target, all of it or from some picture to some other: as VP8's gate has it, and the frames ahead of their turn have indices, attempts and bits of
    their own. What there was of each thing, or what is wrong"""
    stream, recon, yuv, said, _ = made
    sets, s, qs, mode = dict(c.sets), ref.Stream(ref.Tables()), [], gate8.modes(c.sets, c.frames)
    listed = lambda what: [tuple(map(int, x.split()[1:])) for x in said.splitlines() if x.startswith(what + ' ')]
    bares, drops = ([x[0] for x in listed(what)] for what in ('BARE', 'DROP'))
    trial, first, at = listed('TRIAL'), next(k for k, m in enumerate(mode) if m), sets.get('at', {})
    if not {x[0] for x in listed('GAVE')} | set(bares + drops) <= {k for k, m in enumerate(mode) if m}:
        return 'attempts at %s, bare %s, left out %s' % ([x[:2] for x in listed('GAVE')], bares, drops)
    chunks = list(ref.chunks(stream))
    scenes = {x[0]: x[4:] for x in listed('SCENE') if x[3] < x[2]}     # (those that were better key frames,
    begins = [k for k in scenes if k not in bares]                    # and which of them are: of one that fitted nowhere there is nothing)
    plain = dict(lit(c, sets, yuv), blind=trial[0][0] if trial else None)
    behind, inter = choices.early(dict(choices.DEFAULTS, **dict(plain, scenes=begins)), c.frames), sets.get('decide', 127) & choices.INTER
    ctl = rates.Vp9Controller(c.w, c.h, sets['bps'], sets.get('fpsn', 30), sets.get('fpsd', 1), sets.get('qmin', 1), sets.get('qmax', 255), left=c.frames if sets.get('told') else 0,
                              buf_ms=sets.get('buf', 6000), init_ms=sets.get('init', 4000), floor=sets.get('q', 60)).as_encoder(sets.get('keyint', 0) if inter else 1)
    left, own, pending, dry, bits = gate8.Buffer(sets, 0), choices.over(dict(choices.DEFAULTS, **sets), c.frames), [], 0, [8 * len(x) for x in chunks]
    for k, chunk in enumerate(chunks):
        gave, n = [[x[2:] for x in listed('GAVE') if x[:2] == (k, ahead)] for ahead in (0, 1)], 1 + behind.get(k, 0)
        parts, had, frames, key = ref.superframe(chunk), [0, -1], [], False
        if k in drops:
            frames.append(('the one ahead of picture %d' % k, rates.AHEAD, gave[1][-1][0], 0, True, gave[1], n, None))
        for i, f in enumerate(parts):
            early, again, size = i + 1 < len(parts), k in bares and i + 1 == len(parts), 8 * len(f)
            if again:
                had[0] = gave[0][-1][0]
            else:
                s.uncompressed_header(ref.Bits(f))
                for x in range(8):
                    if s.refresh >> x & 1:
                        s.slots[x] = ref.Slot(s.w, s.h, 1, 1, 8)
                had[early] = s.q
                key = not early and s.frame_type == ref.KEY
            if not early:
                size = 8 * (len(chunk) - sum(map(len, parts[:-1])))
            t = rates.AHEAD if early else rates.KEY if key and k not in scenes else rates.INTER
            frames.append(('the one ahead of picture %d' % k if early else 'picture %d' % k, t, had[early], size, again, gave[early], n, None if early else scenes.get(k)))
        qs.append(tuple(had))
        if k == sets.get('from', 0):
            ctl.set_mode(gate8.MODES[sets.get('rc', VBR)])
        gate8.change(ctl, at.get(k, {}), inter)
        left.change(at.get(k, {}), mode[k])
        if not mode[k]:                              # (at the encoder's own indices)
            q = (own[k]['q'] + k * own[k]['qstep']) % 256
            want = [q, (own[k]['aheadq'] if own[k]['aheadq'] >= 0 else q) if len(parts) > 1 else -1]
            if had != want:
                return 'picture %d at %s without a target, and not at %s' % (k, had, want)
            if len(parts) > 1:
                ctl.every = n
                ctl.early(had[1])
            ctl.count(rates.KEY if key else rates.INTER)
            continue
        # (the first picture there is a target for is coded once to measure the clip, but not one that is there already, coded ahead of its turn)
        if not pending and not ctl.shown(frames[-1][1]):
            pending.append(k)
            if [x[0] for x in trial] != pending:
                return 'the trials are %s, with picture %d there is to be one' % (trial, k)
        why = rates.replay(ctl, frames, trial[0][1:] if pending == [k] else None)
        if why:
            return 'the controller comes to something else: %s' % why
        # (a byte alone shows a picture again, and nothing is smaller)
        dry += left.take(bits[k]) and mode[k] == CBR and not (k in bares and bits[k] == 8) and not (key and k not in scenes)
    if trial and not pending:
        return 'the trials are %s, and there is to be none' % trial
    if dry:
        return '%d chunks took more than the buffer held' % dry
    bad = lossy(recon, yuv, c.frames, lambda k: not mode[k] and not qs[k][0])
    if bad is not None:
        return 'picture %d is not what it was, at index 0' % bad
    # the same pictures at the same indices: the same bytes, where no picture is shown again and none left out
    if not bares and not drops:
        there = os.path.join(wd, 'enc')
        with open(os.path.join(there, 'build', 'vp9-enc.q'), 'wb') as f:
            f.write(bytes(x for k, (q, early) in enumerate(qs) for x in (q, max(early, 0), k in begins, behind.get(k, 0))))
        again = os.path.join(there, 'build', 'vp9-enc.ivf')
        os.remove(again)                             # (the first run's stream is nobody's answer)
        r, last, _ = driver(there, c, dict(gate8.without(sets, gate8.RATED + ('ahead', 'look', 'aheadq')), listed=1, decide=sets.get('decide', choices.ALL) & ~choices.SCENE))
        if r.returncode or not os.path.exists(again):
            return 'coded at the same indices the encoder ended with exit %d: %s' % (r.returncode, last)
        with open(again, 'rb') as f:
            if f.read() != stream:
                return 'coded at the same indices it is another stream: %s' % last
    once = [k for k in range(c.frames) if not any(x[:2] == (k, 0) for x in listed('GAVE')) and (k not in pending or trial[0][1] == qs[k][0])]
    try:
        small, _ = weighed(c, scened(c, dict(plain, qs=qs, bares=bares, drops=drops, once=once), stream, recon, yuv, said), ref.Tables(), stream, recon, yuv)
    except choices.Wrong as x:
        return str(x)
    return dict(qs=qs, bits=bits, first=first, gave=len(listed('GAVE')), bare=len(bares), drops=len(drops), hidden=sum(len(ref.superframe(x)) > 1 for x in chunks), judged=small,
                exact=sum(not m and not x[0] for m, x in zip(mode, qs)), scenes=len(begins), nowhere=len(scenes) - len(begins), modes=sum(1 << m for m in set(mode)))


def rate_case(c, wd):
    if isinstance(c, gate8.Whole):
        return rate_model(c, wd)
    if c.source.endswith('.webm') and not os.path.exists(os.path.join(gate8.VDIR, c.source)):
        return 'skip: no %s (the section bools fetches it)' % c.source
    made = coded(c, wd)
    had = made if isinstance(made, str) else followed(c, made, wd)
    if isinstance(had, str):
        return had
    qs, bits, first = (had.pop(x) for x in ('qs', 'bits', 'first'))
    off = 100 * (sum(bits[first:]) / (c.sets['bps'] * c.sets.get('fpsd', 1) / c.sets.get('fpsn', 30) * len(bits[first:])) - 1)
    if c.within is not None and abs(off) > c.within:
        return '%+.2f%% off the target, and %s%% are allowed' % (off, c.within)
    with open(os.path.join(WORK, 'had-' + c.name), 'w') as f:   # (for `all_rates`)
        json.dump(had, f)
    return True, '%d pictures at %d to %d, %+.2f%% off the target, %d ahead of their turn, %d attempts given up, %d shown again, %d left out, %d scenes, %d blocks judged' % (
        len(bits), min(x[0] for x in qs[first:]), max(x[0] for x in qs), off, *(had[x] for x in ('hidden', 'gave', 'bare', 'drops', 'scenes', 'judged')))


# ---- the matrix (0.11.9), as VP8's gate has it: widths and heights on both sides of a block of 8 and a superblock, and with room for one tile, two and four

MATRIX_W, MATRIX_H = (1, 4, 8, 9, 63, 64, 66, 129, 200, 257, 520, 1030), (1, 8, 15, 64, 65, 72, 130, 290)
MATRIX = dict(source=('test', 'life', 'grain', 'pan', 'cuts', 'return'), q=(0, 1, 40, 120, 200, 255), decide=(639, 639, 639, 127, 63, 0, 64, 895), filter=((-1, 0), (-1, 5), (0, 0), (18, 3), (63, 7)),
              tiles=((0, 0), (1, 0), (2, 1), (6, 2)), refs=(1, 2, 3, 3, 3), keyint=(0, 0, 0, 1, 3, 7), order=((), ('ahead', 3), ('ahead', 5), ('look', 3), ('look', 8)), aheadq=(-1, 0, 30, 255),
              rc=gate8.MATRIX_RC, fps=gate8.FPS, buf=gate8.BUFFERS, range=((1, 255), (80, 180)), frames=(3, 5, 9))
DRAW = dict(gate8.rate_changes(1, 255), q=lambda r: dict(q=r.choice((0, r.randint(0, 255), r.randint(0, 255)))), filter=lambda r: dict(level=r.choice((-1, 0, r.randint(1, 63))), sharp=r.randint(0, 7)),
            tiles=lambda r: dict(tiles=r.randint(0, 6), rows=r.randint(0, 2)), refs=lambda r: dict(refs=r.randint(1, 3)), keyint=lambda r: dict(keyint=r.randint(0, 5)), key=lambda r: dict(key=1),
            aheadq=lambda r: dict(aheadq=r.choice((-1, r.randint(0, 255)))))     # what may change between pictures
MATRIX_OF = {'test': gate8.OWN_SOURCES[0], 'life': gate8.OWN_SOURCES[2], 'grain': gate8.OWN_SOURCES[5], 'pan': SCENES[1], 'cuts': gate8.SOON, 'return': SCENES[0]}
MATRIX_LEAST = dict(judged=400, scenes=2, hidden=60, gave=30, bare=8, drops=1, changes=500, exact=150)


def matrix():
    """twelve widths by eight heights, with settings in which any two values of any two are together somewhere"""
    cells = gate8.spread([dict(w=w, h=h) for w in MATRIX_W for h in MATRIX_H], MATRIX, 1219)
    rng, out = random.Random(1196), []
    for n, x in enumerate(cells):
        frames, sets = gate8.rated_clip(x, rng, DRAW)
        sets = dict(sets, tiles=x['tiles'][0], rows=x['tiles'][1], aheadq=x['aheadq'], **dict([x['order']] if x['order'] else []))
        out.append(gate8.Owns('m-%dx%d' % (x['w'], x['h']) + '-%d' % n * (n >= len(MATRIX_W) * len(MATRIX_H)),
                              [Own(MATRIX_OF[x['source']].format(max(x['w'], 16), max(x['h'], 16)), x['w'], x['h'], frames, **sets)]))
    return out


def sizes():
    """64 clips: every number of blocks of 8 in the last superblock, across with down, and every way in which the last of these blocks may be cut, across with down; half of
    them a superblock wider or higher"""
    rng, out = random.Random(1197), []
    for c in range(1, 9):
        of = [(8 * c - (3 * c + 5 * r) % 8 + 64 * rng.randint(0, 1), 8 * r - (c + 2 * r) % 8 + 64 * rng.randint(0, 1)) for r in range(1, 9)]
        out.append(gate8.Owns('sizes-%d' % c, [Own(rng.choice(OWN_SOURCES).format(max(w, 16), max(h, 16)), w, h, 4, q=rng.choice((0, 30, 120, 255)), refs=rng.randint(1, 3), **rng.choice((
            {}, dict(ahead=3), dict(look=3), dict(look=4), dict(rows=1)))) for w, h in of]))
    return out


def ahead():
    """24 clips of some length with pictures ahead of their turn, most by the encoder's own choice, and with whatever may change in between"""
    rng, out = random.Random(1198), []
    for n in range(4):
        clips = []
        for _ in range(6):
            w, h, (num, den) = rng.randint(17, 90), rng.randint(17, 90), rng.choice(gate8.FPS)
            sets = dict([rng.choice((('look', 3), ('look', 4), ('look', 8), ('look', 16), ('ahead', 4)))], q=rng.choice((20, 80, 160)), aheadq=rng.choice((-1, 15)), keyint=rng.choice((0, 0, 7)), rc=rng.randint(0, 3),
                        fpsn=num, fpsd=den, bps=max(4000, int(w * h * num / den * math.exp(rng.uniform(math.log(.02), math.log(1))))), at=gate8.changing(rng, 18, DRAW))
            clips.append(Own(MATRIX_OF[rng.choice(('test', 'pan', 'pan', 'grain', 'return'))].format(w, h), w, h, 18, **sets))
        out.append(gate8.Owns('ahead-%d' % (n + 1), clips))
    return out


# (a still picture, but for a sample in 4001, which is one off: it costs less to lose those than to send them, and at index 0 they are not to be lost)
SPECKS = "nullsrc=s={0}x{1}:r=30,geq=lum='100+20*mod(floor(X/9)+floor(Y/7)\\,3)+eq(mod(X*31+Y*1057+N*1501\\,4001)\\,0)':cb='128+eq(mod(X*13+Y*929+N*1057\\,4001)\\,0)':cr=128"


def exact():
    """32 clips at index 0, where every picture is the source, under each of the matrix's other settings that act there, drawn anew for each; of half of them some pictures in
    the middle have another index"""
    rng, out = random.Random(1199), []
    for n in range(4):
        clips = []
        for i in range(8):
            w, h, (tiles, rows) = rng.choice((rng.randint(1, 70), rng.randint(1, 70), rng.randint(257, 600))), rng.randint(1, 40), rng.choice(MATRIX['tiles'])
            sets = dict(q=0, decide=rng.choice(MATRIX['decide']), refs=rng.choice((1, 2, 3, 3)), keyint=rng.choice((0, 0, 1, 3)), tiles=tiles, rows=rows, sharp=rng.randint(0, 7), level=rng.choice((-1, 0, 40)),
                        aheadq=rng.choice((-1, 0, 90)), at={2: dict(q=rng.randint(1, 255)), 4: dict(q=0)} if i % 2 else {}, **dict([x] if (x := rng.choice(MATRIX['order'])) else []))
            if i % 4 == 3:
                w, h = rng.randint(257, 400), rng.randint(40, 90)
            source = SPECKS if i % 4 == 3 else MATRIX_OF[rng.choice(('test', 'pan', 'grain', 'return'))]
            clips.append(Own(source.format(max(w, 16), max(h, 16)), w, h, 7, **dict(sets, decide=sets['decide'] | 64 * (source is SPECKS))))
        out.append(gate8.Owns('exact-%d' % (n + 1), clips))
    return out


def lossy(recon, yuv, frames, at_0):
    """the first picture, of those coded at index 0, that is not the source; no decoder can say that something was lost"""
    size = len(yuv) // frames
    return next((k for k in range(frames) if at_0(k) and recon[k * size:(k + 1) * size] != yuv[k * size:(k + 1) * size]), None)


def judge_clip(c, wd):
    made = coded(c, wd)
    if isinstance(made, str):
        return made
    if any(gate8.modes(c.sets, c.frames)):
        had = followed(c, made, wd)
        return had if isinstance(had, str) else {k: n for k, n in had.items() if k not in ('qs', 'bits', 'first')}
    stream, recon, yuv, said, _ = made
    own = choices.over(dict(choices.DEFAULTS, **c.sets), c.frames)
    bad = lossy(recon, yuv, c.frames, lambda k: own[k]['q'] == 0)
    if bad is not None:
        return 'picture %d is not what it was, at index 0' % bad
    try:
        sets = scened(c, lit(c, c.sets, yuv), stream, recon, yuv, said)
        return dict(exact=sum(x['q'] == 0 for x in own), judged=weighed(c, sets, ref.Tables(), stream, recon, yuv)[0], scenes=len(sets.get('scenes', ())), hidden=sum(len(ref.superframe(x)) > 1 for x in ref.chunks(stream)))
    except choices.Wrong as x:
        return str(x)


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
    tot = {k: sum(x[k] for x in had) for k in ('gave', 'bare', 'drops', 'hidden', 'scenes', 'nowhere', 'judged')}
    modes = [sum(x['modes'] == 1 << m for x in had) for m in (VBR, CBR, CQ)]
    enough = all(n >= dict(gave=10, bare=3, drops=2, hidden=10, scenes=2, nowhere=1, judged=60)[k] for k, n in tot.items()) and all(modes)
    return 'rate', 'rate-all', 'MATCHED' if enough else 'REGRESSED', '%s, modes %s' % (', '.join('%s %d' % x for x in tot.items()), modes)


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
    names = ['%dx%d' % x for x in ref.SIDES] + ['transforms of %d' % (4 << k) for k in range(4)] + ['without a coefficient', 'from the last picture', 'from the golden one', 'from altref', 'from two pictures']
    lacks = [name for k, name in enumerate(names) if tot.get(str(k), 0) < 100] + ['judged'] * (tot.get('judged', 0) < 3000)
    # and what was judged choice by choice had of each, too: least of all of what the smallest clips have no room for
    lacks += ['judged: ' + name for k, name in enumerate(names + ['hidden frames']) if tot.get('judged %d' % k, 0) < (50 if 18 <= k <= 21 else 20 if k == 22 else 5)]
    return 'enc', 'enc-all', 'REGRESSED' if lacks else 'MATCHED', 'too few of: %s' % ', '.join(lacks) if lacks else \
        'blocks: ' + ', '.join('%d %s' % (tot[str(k)], name) for k, name in enumerate(names)) + '; %d judged, %s' % (
            tot['judged'], ', '.join('%d %s' % (tot['judged %d' % k], name) for k, name in enumerate(names + ['hidden frames']) if k > 17))


RUN = {'tables': tables_case, 'bools': bools_case, 'random': random_case, 'damaged': damaged_case, 'large': random_case, 'invalid': invalid_case, 'joined': joined_case, 'vpxenc': vpxenc_case,
       'rewrite': rewrite_case, 'enc': enc_case, 'rate': rate_case, 'matrix': lambda v, wd: gate8.matrix_case(v, wd, judge_clip, WORK), 'bd': lambda v, wd: gate8.bd_case(v, wd, PROG_ENC, WORK)}
NEED = {'tables': ('text',), 'bools': ('libvpx',), 'random': ('libvpx', 'text'), 'damaged': ('libvpx', 'text'), 'large': ('libvpx', 'text'), 'invalid': ('libvpx', 'text'),
        'joined': ('libvpx', 'text'), 'vpxenc': ('libvpx', 'encoder', 'ffmpeg', 'text'), 'rewrite': ('libvpx', 'text'), 'enc': ('libvpx', 'ffmpeg', 'text'), 'rate': ('libvpx', 'ffmpeg', 'text'), 'matrix': ('libvpx', 'ffmpeg', 'text'), 'bd': ('encoder', 'ffmpeg')}


def case(v, sec):
    os.makedirs(WORK, exist_ok=True)
    absent = {'libvpx': not os.path.exists(os.path.join(vpx.TRACED, 'vpxdec')) and 'no libvpx (scripts/refs/vpx_ref.py build)',
              'encoder': not os.path.exists(gate8.ENCODER) and "no vpxenc of libvpx's (scripts/refs/vpx_ref.py build)", 'ffmpeg': not shutil.which('ffmpeg') and 'no ffmpeg',
              'text': not os.path.exists(ref.SPEC) and "no text of VP9's standard (scripts/refs/vp9_ref.py)"}
    why = [absent[x] for x in NEED[sec] if absent[x]]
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
    if sec in ('bools', 'rewrite') and hasattr(v, 'pictures'):
        return (os.path.getsize(at) if os.path.exists(at) else 0) + (v.pictures > LONG) * 10000000
    if sec in ('enc', 'matrix'):
        if v.name.startswith('moving'):
            return 40000000
        return max(3000000, sum(c.w * c.h * c.frames * (1 + 9 * ((c.sets.get('decide', 63) & 5) == 5)) for c in v.clips))
    if sec == 'vpxenc':
        w, h = map(int, v.size.split('x'))
        return w * h * v.frames
    return 90000000 if sec == 'bd' or sec == 'tables' else 20000000 if sec == 'rate' else 300000


def main():
    sections = os.environ.get('VP9_CONF_SECTIONS', ','.join(CASES)).split(',')
    unknown = [s for s in sections if s not in CASES]
    if unknown:
        print('vp9 conformance: no section %s (there are %s)' % (', '.join(unknown), ', '.join(CASES)))
        return 1
    only = os.environ.get('VP9_CONF_ONLY', '')
    for prog, source, how in ((PROG, 'vp9-conformance', ['-D', 'VBOOL_TRACE']), (PROG_PLAIN, 'vp9-conformance', []), (PROG_AGAIN, 'vp9-rewrite', ['-D', 'VP9_AGAIN']), (PROG_ENC, 'vp9-enc', [])):
        if os.path.exists(prog):   # (a build that says it is done and writes nothing must not leave the last one's)
            os.remove(prog)
        b = subprocess.run(['cyrius', 'build'] + how + ['programs/%s.cyr' % source, prog], cwd=ROOT, capture_output=True, text=True)
        if b.returncode != 0 or not os.path.exists(prog):
            print('vp9 conformance: driver build FAILED\n' + b.stdout[-2000:] + b.stderr[-2000:])
            return 1
    if os.path.exists(os.path.join(vpx.TRACED, 'vpxdec')) and not vpx.current(vpx.TRACED):
        print('vp9 conformance: ref/libvpx-trace is not what scripts/refs/vpx_ref.py makes now: run `scripts/refs/vpx_ref.py build`')
        return 1
    draws = [gate8.Seeds('random', k, SEEDS) for k in range(CASES['random'] - 1)]
    of = {'tables': [gate8.Whole('spec')] + [gate8.Whole(x) for x in GENERATED], 'bools': manifest(), 'random': draws,
          'damaged': [gate8.Whole(n[:-4]) for n in sorted(os.listdir(SEEDS_AT)) if n.endswith('.ivf')],
          'large': [gate8.Seeds('large', k, LARGE) for k in range(CASES['large'] - 1)],
          'invalid': gate8.invalid('vp9'), 'joined': [gate8.Joined(k) for k in range(JOINED)], 'vpxenc': clips(),
          'rewrite': [v for v in manifest() if v.name.startswith(('vp90', 'vp91'))] + [gate8.Seeds('drawn', k, SEEDS) for k in range(REDRAWN)], 'enc': owns(), 'rate': [gate8.Whole('rate-model')] + [Rate(*x) for x in RATES], 'matrix': sizes() + ahead() + exact() + matrix(), 'bd': gate8.points('vp9')}
    jobs = [(case, (v, s)) for s in CASES if s in sections for v in of[s] if re.search(only, v.name)]
    for v in draws + of['large'] + of['enc'] + of['rate'] + of['matrix'] + of['bd']:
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
    if 'rewrite' in sections and re.search(only, 'rewrite-all'):
        ran = [r for r in results if r[0] == 'rewrite']
        results.append(('rewrite', 'rewrite-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else the_same(ran))
    if 'enc' in sections and re.search(only, 'enc-all'):
        ran = [r for r in results if r[0] == 'enc']
        results.append(('enc', 'enc-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else everything(of['enc']))
    if 'rate' in sections and re.search(only, 'rate-all'):
        ran = [r for r in results if r[0] == 'rate']
        results.append(('rate', 'rate-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else all_rates(of['rate']))
    if 'matrix' in sections and re.search(only, 'matrix-all'):
        ran = [r for r in results if r[0] == 'matrix']
        results.append(('matrix', 'matrix-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else gate8.all_sizes(of['matrix'], MATRIX_LEAST, WORK))
    if 'bd' in sections and re.search(only, 'bd-all'):
        ran = [r for r in results if r[0] == 'bd']
        results.append(('bd', 'bd-all', 'SKIPPED', 'they were') if ran and all(r[2] == 'SKIPPED' for r in ran) else gate8.bar('vp9', of['bd'], WORK))
    partial = 'sections ' + ','.join(sections) if set(sections) != set(CASES) else None
    if only:
        partial = 'VP9_CONF_ONLY=' + only + (', ' + partial if partial else '')
    return lib.verdict('vp9 conformance', results, {s: CASES[s] for s in sections}, partial, os.environ.get('VP9_CONF_ALLOW_SKIP') == '1')


if __name__ == '__main__':
    sys.exit(main())
