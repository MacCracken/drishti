#!/usr/bin/env python3
# scripts/bench.py — drishti's AV1 benchmarks (0.8.11): decode against dav1d and aomdec, encode against aomenc and
# rav1e, speed and compression. The results and how to read them are in docs/benchmarks.md.
#
# DECODE. Natural pictures (libaom's published av1-1-b8-02-allintra, 39 pictures at 352x288, as aomdec decodes it)
# encoded by aomenc, rav1e and SVT-AV1, then every published libaom vector in build/vectors. Each stream is decoded
# by drishti (programs/bench-decode.cyr), `dav1d --threads 1 --muxer null` and `aomdec --threads=1 --noblit`: none of
# them writes a picture. Each of the three natural streams is decoded once more by programs/conformance.cyr, and its
# frames must be dav1d's, byte for byte, or the run fails: a fast decoder that decodes wrongly measures nothing.
#
# ENCODE. The acceptance gate's two clips (scripts/conformance.sh ACC_CASES): the natural pictures' first six scaled
# to 176x144, and testsrc2 panned, six pictures at 176x144. Each encoder codes each clip at qindex 40, 80, 120, 160
# and 200, one thread:
#   drishti deciding nothing (decide 0, 8x8 blocks), and deciding what the acceptance gate's cases decide (32243711:
#     everything but intra block copy and scene cuts, blocks from 8x8), through programs/bench-encode.cyr;
#   `aomenc --good --cpu-used=8` and `aomenc --rt --cpu-used=8`, at --end-usage=q --cq-level=QINDEX/4, the acceptance
#     gate's command line (scripts/conformance.sh aompt);
#   `rav1e --speed 6` (its default) and `--speed 10`, at --quantizer QINDEX, --tune Psnr.
# Every stream is decoded by aomdec and by dav1d, which must agree; aomdec's output is scored against the clip: the
# file's bytes, and the squared error over every sample of every plane of every picture. The BD-rate is the
# acceptance gate's: log-rate interpolated linearly in PSNR over the two curves' common PSNR range at 201 points, its
# mean difference as a percentage. On the acceptance gate's configurations it must reproduce the gate's figures, which
# checks this script against the gate.
#
# TIME is CPU seconds (user + system) of each process, from wait4: on a machine running other work, a process's CPU
# time moves far less than its wall time. drishti's slow encodes run side by side (BENCH_JOBS, default 10), after
# every other process has run alone; the fast decodes and encodes run five times and keep the least.
#
# Usage: scripts/bench.py              (builds the programs, then both halves; about 4 minutes on 16 threads)
#        BENCH_ONLY=decode | encode    (one half)
#        BENCH_JOBS=N                  (drishti encodes at a time)
# Needs dav1d, aomdec, aomenc, rav1e, SvtAv1EncApp, ffmpeg and the published vectors in build/vectors
# (make conformance fetches them). Exit 0: every measurement was made and every check held; 1 otherwise.
import concurrent.futures
import glob
import hashlib
import math
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, 'build', 'bench')
VDIR = os.path.join(ROOT, 'build', 'vectors')
JOBS = int(os.environ.get('BENCH_JOBS', '10'))
ONLY = os.environ.get('BENCH_ONLY', '')
QS = [40, 80, 120, 160, 200]
DECIDE_ACC = 32243711
CORPUS = 242   # libaom's published vectors: scripts/conformance.sh PUBLISHED and PUBLISHED_MKV
REPEAT = 5   # runs of each fast decode or encode, the least CPU time kept

failures = []


def fail(msg):
    failures.append(msg)
    print('  FAILED: ' + msg, flush=True)


def run(cmd, cwd=None):
    """Run cmd; (exit code, output, CPU seconds of the process and its children, wall seconds)."""
    t = time.perf_counter()
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.stdout.read()
    _, status, ru = os.wait4(p.pid, 0)
    p.returncode = os.waitstatus_to_exitcode(status)
    return p.returncode, out.decode('utf-8', 'replace'), ru.ru_utime + ru.ru_stime, time.perf_counter() - t


def must(cmd, cwd=None, what=''):
    rc, out, cpu, wall = run(cmd, cwd)
    if rc != 0:
        raise SystemExit('bench: %s failed (exit %d): %s\n%s' % (what or cmd[0], rc, ' '.join(cmd), out[-2000:]))
    return out, cpu, wall


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


def jobdir(name):
    """A directory of its own, with the build/ the fixed-path programs read and write."""
    d = os.path.join(WORK, 'jobs', name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, 'build'))
    return d


def build_programs():
    for prog, out in (('bench-decode', 'drishti-bench-decode'), ('bench-encode', 'drishti-bench-encode'),
                      ('conformance', 'drishti-conformance')):
        must(['cyrius', 'build', 'programs/%s.cyr' % prog, 'build/%s' % out], cwd=ROOT, what='cyrius build ' + prog)


def natural_cif():
    """The 39 natural pictures at 352x288, 4:2:0, as aomdec decodes the published vector."""
    src = os.path.join(VDIR, 'av1-1-b8-02-allintra.ivf')
    if not os.path.exists(src):
        raise SystemExit('bench: no %s (make conformance fetches the published vectors)' % src)
    out = os.path.join(WORK, 'natural_352x288.yuv')
    must(['aomdec', '--rawvideo', '-o', out, src])
    return out


def to_y4m(yuv, w, h, out):
    must(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '%dx%d' % (w, h),
          '-r', '30', '-i', yuv, '-pix_fmt', 'yuv420p', '-strict', '-1', out])


# ---------------------------------------------------------------------------------------------------------------------
# DECODE

def time_decoders(ivf, name, repeat):
    """CPU seconds and shown frames for drishti, dav1d and aomdec on one stream; None for a decoder that failed."""
    d = jobdir('dec_' + name)
    shutil.copy(ivf, os.path.join(d, 'build', 'bench-input.ivf'))
    res = {}
    best = None
    frames = None
    for _ in range(1):   # drishti once: its CPU time is seconds, not milliseconds
        rc, out, cpu, _ = run([os.path.join(ROOT, 'build', 'drishti-bench-decode')], cwd=d)
        if rc != 0 or 'SUMMARY ok' not in out:
            best = None
            break
        frames = int(out.split('frames=')[1].split()[0])
        best = cpu if best is None else min(best, cpu)
    res['drishti'] = best
    cmds = {'dav1d': ['dav1d', '--threads', '1', '--muxer', 'null', '-q', '-i', ivf, '-o', '/dev/null'],
            'aomdec': ['aomdec', '--threads=1', '--noblit', ivf]}
    for k, cmd in cmds.items():
        best = None
        for _ in range(repeat):
            rc, _, cpu, _ = run(cmd)
            if rc != 0:
                best = None
                break
            best = cpu if best is None else min(best, cpu)
        res[k] = best
    return res, frames


def drishti_matches_dav1d(ivf, name):
    """drishti's frames (programs/conformance.cyr), concatenated, are dav1d's output byte for byte."""
    d = jobdir('chk_' + name)
    shutil.copy(ivf, os.path.join(d, 'build', 'conformance-input.ivf'))
    rc, out, _, _ = run([os.path.join(ROOT, 'build', 'drishti-conformance')], cwd=d)
    if rc != 0:
        return False
    k = 1
    h = hashlib.md5()
    while os.path.exists(os.path.join(d, 'build', 'conformance-out-%d.yuv' % k)):
        h.update(open(os.path.join(d, 'build', 'conformance-out-%d.yuv' % k), 'rb').read())
        k += 1
    ref = os.path.join(d, 'dav1d.yuv')
    must(['dav1d', '-q', '-i', ivf, '-o', ref])
    return k > 1 and h.hexdigest() == md5(ref)


def bench_decode():
    print('=== DECODE: CPU seconds, one thread, nothing written ===', flush=True)
    nat = natural_cif()
    y4m = os.path.join(WORK, 'natural_352x288.y4m')
    to_y4m(nat, 352, 288, y4m)
    streams = []
    s = os.path.join(WORK, 'nat_aomenc.ivf')
    must(['aomenc', '--codec=av1', '-w', '352', '-h', '288', '--i420', '--fps=30/1', '--limit=39', '--threads=1',
          '--good', '--cpu-used=6', '--end-usage=q', '--cq-level=32', '--ivf', '-o', s, nat], what='aomenc')
    streams.append(('aomenc --good --cpu-used=6 --cq-level=32', s))
    s = os.path.join(WORK, 'nat_rav1e.ivf')
    must(['rav1e', y4m, '-o', s, '--speed', '6', '--quantizer', '100', '--threads', '1', '-y'], what='rav1e')
    streams.append(('rav1e --speed 6 --quantizer 100', s))
    s = os.path.join(WORK, 'nat_svt.ivf')
    must(['SvtAv1EncApp', '-i', y4m, '-b', s, '--preset', '8', '--crf', '35', '--lp', '1'], what='SvtAv1EncApp')
    streams.append(('SvtAv1EncApp --preset 8 --crf 35', s))
    rows = []
    for label, ivf in streams:
        name = os.path.basename(ivf)[:-4]
        if not drishti_matches_dav1d(ivf, name):
            fail('%s: drishti does not decode it to dav1d\'s frames' % name)
            continue
        res, frames = time_decoders(ivf, name, REPEAT)
        if None in res.values():
            fail('%s: a decoder failed (%s)' % (name, res))
            continue
        rows.append((label, os.path.getsize(ivf), frames, res))
        print('  %-44s %8d bytes %3d frames  drishti %7.2f s  dav1d %6.3f s  aomdec %6.3f s  (%.0fx dav1d, %.0fx '
              'aomdec)' % (label, os.path.getsize(ivf), frames, res['drishti'], res['dav1d'], res['aomdec'],
                           res['drishti'] / res['dav1d'], res['drishti'] / res['aomdec']), flush=True)
    return rows, bench_corpus(sorted(glob.glob(os.path.join(VDIR, '*.ivf'))))


def bench_corpus(vecs):
    """The published corpus: every vector, once each, summed over those every decoder decodes. drishti decodes them all
    (docs/api.md), so one it does not is a failure here; one dav1d or aomdec refuses is left out, and said."""
    tot = {'drishti': 0.0, 'dav1d': 0.0, 'aomdec': 0.0}
    nframes = 0
    used = 0
    skipped = []
    if len(vecs) != CORPUS:
        fail('the corpus: %d vectors in %s, not %d (make conformance fetches them)' % (len(vecs), VDIR, CORPUS))
    for v in vecs:
        name = os.path.basename(v)[:-4]
        res, frames = time_decoders(v, name, 1)
        refused = [k for k in tot if res[k] is None]
        if 'drishti' in refused:
            fail('%s: %s did not decode it' % (name, ', '.join(refused)))
            continue
        if refused:
            skipped.append('%s (%s)' % (name, ', '.join(refused)))
            continue
        used += 1
        nframes += frames
        for k in tot:
            tot[k] += res[k]
    if used < CORPUS // 2:
        fail('the corpus: only %d of %d vectors decoded by all three' % (used, CORPUS))
        return used, len(vecs), nframes, tot, skipped
    print('  published corpus: %d of %d vectors, %d frames  drishti %.1f s  dav1d %.2f s  aomdec %.2f s  (%.0fx '
          'dav1d, %.0fx aomdec)' % (used, len(vecs), nframes, tot['drishti'], tot['dav1d'], tot['aomdec'],
                                    tot['drishti'] / tot['dav1d'], tot['drishti'] / tot['aomdec']), flush=True)
    if skipped:
        print('  not counted (the decoder named failed on them): %s' % ', '.join(skipped))
    return used, len(vecs), nframes, tot, skipped


# ---------------------------------------------------------------------------------------------------------------------
# ENCODE

def clips():
    """The acceptance gate's two clips, 176x144 4:2:0, six pictures each (scripts/conformance.sh rdcase)."""
    nat = os.path.join(WORK, 'natural_352x288.yuv')
    if not os.path.exists(nat):
        nat = natural_cif()
    out = {}
    c = os.path.join(WORK, 'clip_natural.yuv')
    must(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '352x288', '-i', nat,
          '-vf', 'scale=176:144', '-frames:v', '6', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', c])
    out['natural'] = c
    c = os.path.join(WORK, 'clip_testsrc2.yuv')
    must(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=176x144:rate=30', '-vf',
          'scroll=horizontal=0.013:vertical=0.006', '-frames:v', '6', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', c])
    out['testsrc2'] = c
    for k, c in out.items():
        if os.path.getsize(c) != 176 * 144 * 3 // 2 * 6:
            raise SystemExit('bench: clip %s is %d bytes, not six 176x144 pictures' % (k, os.path.getsize(c)))
    return out


ENCODERS = [
    ('drishti0', 'drishti, deciding nothing (decide 0, 8x8 blocks)'),
    ('drishti', 'drishti, deciding everything the gate decides (32243711)'),
    ('aomgood', 'aomenc --good --cpu-used=8'),
    ('aomrt', 'aomenc --rt --cpu-used=8'),
    ('rav1e6', 'rav1e --speed 6 --tune Psnr'),
    ('rav1e10', 'rav1e --speed 10 --tune Psnr'),
]


def encode_point(clip_name, clip, enc, q, repeat=1):
    """(bytes, sse, samples, CPU seconds) of one encoder on one clip at one qindex, the least CPU time of `repeat`
    runs; decoded by aomdec and dav1d."""
    best = None
    for _ in range(repeat):
        r = encode_once(clip_name, clip, enc, q)
        if r is None:
            return None
        if best is not None and r[:3] != best[:3]:
            return None   # an encoder that codes the clip differently twice
        best = r if best is None or r[3] < best[3] else best
    return best


def encode_once(clip_name, clip, enc, q):
    d = jobdir('enc_%s_%s_q%d' % (clip_name, enc, q))
    ivf = os.path.join(d, 'out.ivf')
    if enc.startswith('drishti'):
        decide = DECIDE_ACC if enc == 'drishti' else 0
        shutil.copy(clip, os.path.join(d, 'build', 'bench-input.yuv'))
        with open(os.path.join(d, 'build', 'bench-input.cfg'), 'w') as f:
            f.write('176 144 8 1 %d 3 64 %d 6\n' % (q, decide))
        rc, out, cpu, _ = run([os.path.join(ROOT, 'build', 'drishti-bench-encode')], cwd=d)
        if rc != 0 or 'SUMMARY ok' not in out:
            return None
        shutil.move(os.path.join(d, 'build', 'bench-out.ivf'), ivf)
    elif enc.startswith('aom'):
        usage = '--good' if enc == 'aomgood' else '--rt'
        rc, _, cpu, _ = run(['aomenc', '--codec=av1', '-w', '176', '-h', '144', '--i420', '--fps=30/1', '--limit=6',
                             '--threads=1', '--row-mt=0', usage, '--cpu-used=8', '--end-usage=q',
                             '--cq-level=%d' % (q // 4), '--ivf', '-o', ivf, clip])
        if rc != 0:
            return None
    else:
        y4m = os.path.join(d, 'in.y4m')
        to_y4m(clip, 176, 144, y4m)
        rc, _, cpu, _ = run(['rav1e', y4m, '-o', ivf, '--speed', enc[5:], '--quantizer', str(q), '--tune', 'Psnr',
                             '--threads', '1', '-l', '6', '-y'])
        if rc != 0:
            return None
    a = os.path.join(d, 'aomdec.yuv')
    b = os.path.join(d, 'dav1d.yuv')
    if run(['aomdec', '--rawvideo', '-o', a, ivf])[0] != 0 or run(['dav1d', '-q', '-i', ivf, '-o', b])[0] != 0:
        return None
    src = open(clip, 'rb').read()
    dec = open(a, 'rb').read()
    if len(dec) != len(src) or dec != open(b, 'rb').read():
        return None
    sse = sum((x - y) * (x - y) for x, y in zip(src, dec))
    return os.path.getsize(ivf), sse, len(src), cpu


def bd_rate(ref, test):
    """The acceptance gate's BD-rate of curve test against curve ref (scripts/conformance.sh rdcase), in %."""
    def curve(pts):
        return [(10 * math.log10(255 * 255 * n / (s if s > 0 else 1)), math.log(b)) for b, s, n, _ in pts]
    c0, c1 = curve(ref), curve(test)

    def lr(c, x):
        for j in range(len(c) - 1):
            a, b = c[j][0], c[j + 1][0]
            if (a <= x <= b) or (b <= x <= a):
                t = 0 if b == a else (x - a) / (b - a)
                return c[j][1] + t * (c[j + 1][1] - c[j][1])
        return None
    lo = max(min(p for p, _ in c0), min(p for p, _ in c1))
    hi = min(max(p for p, _ in c0), max(p for p, _ in c1))
    if hi <= lo:
        return None, lo, hi
    acc = 0.0
    for k in range(201):
        x = lo + (hi - lo) * k / 200
        a, b = lr(c0, x), lr(c1, x)
        if a is None or b is None:
            return None, lo, hi
        acc += b - a
    return (math.exp(acc / 201) - 1) * 100, lo, hi


def bench_encode():
    print('=== ENCODE: the acceptance clips, 176x144, six pictures, qindex %s, one thread ===' % ' '.join(map(str, QS)),
          flush=True)
    cl = clips()
    tasks = [(c, e, q) for c in cl for e, _ in ENCODERS for q in QS]
    pts = {}
    slow = [t for t in tasks if t[1] == 'drishti']
    fast = [t for t in tasks if t[1] != 'drishti']
    for c, e, q in fast:   # alone, before the slow ones start
        pts[(c, e, q)] = encode_point(c, cl[c], e, q, REPEAT)
    with concurrent.futures.ThreadPoolExecutor(max_workers=JOBS) as ex:
        futs = {ex.submit(encode_point, c, cl[c], e, q): (c, e, q) for c, e, q in slow}
        for f in concurrent.futures.as_completed(futs):
            pts[futs[f]] = f.result()
            print('    %s %s q%d done' % futs[f], flush=True)
    bad = [k for k, v in pts.items() if v is None]
    for k in bad:
        fail('encode %s %s q%d: did not encode, or aomdec and dav1d disagree' % k)
    if bad:
        return None
    result = {}
    for c in cl:
        print('  %s:' % c)
        for e, label in ENCODERS:
            p = [pts[(c, e, q)] for q in QS]
            cpu = sum(x[3] for x in p)
            result[(c, e)] = p
            print('    %-58s %9.2f s for 30 pictures (%10.4f pictures/s)  bytes %s' % (
                label, cpu, 30 / cpu, ' '.join(str(x[0]) for x in p)), flush=True)
        for e, label in ENCODERS:
            if e == 'drishti':
                continue
            bd, lo, hi = bd_rate(result[(c, e)], result[(c, 'drishti')])
            if bd is None:
                fail('%s: no BD-rate against %s' % (c, e))
                continue
            sp = sum(x[3] for x in result[(c, 'drishti')]) / sum(x[3] for x in result[(c, e)])
            print('    drishti (32243711) against %-34s BD-rate %+7.2f%% over %.2f-%.2f dB, %8.0fx its CPU time'
                  % (label, bd, lo, hi, sp), flush=True)
    return result


def main():
    if ONLY not in ('', 'decode', 'encode'):
        raise SystemExit('bench: BENCH_ONLY is decode or encode, not %r' % ONLY)
    os.makedirs(WORK, exist_ok=True)
    for t in ('dav1d', 'aomdec', 'aomenc', 'rav1e', 'SvtAv1EncApp', 'ffmpeg', 'cyrius'):
        if shutil.which(t) is None:
            raise SystemExit('bench: %s not found' % t)
    build_programs()
    cpu = open('/proc/cpuinfo').read().split('model name')[1].split('\n')[0].split(':', 1)[1].strip()
    print('machine: %s; load average %s' % (cpu, ' '.join(open('/proc/loadavg').read().split()[:3])))
    if ONLY in ('', 'decode'):
        bench_decode()
    if ONLY in ('', 'encode'):
        bench_encode()
    print('load average at the end: %s' % ' '.join(open('/proc/loadavg').read().split()[:3]))
    if failures:
        print('bench: %d FAILED' % len(failures))
        return 1
    print('bench: every measurement made, every check held')
    return 0


if __name__ == '__main__':
    sys.exit(main())
