#!/usr/bin/env python3
"""drishti's H.264 benchmarks (0.9.7): decode against ffmpeg and openh264, encode against x264 and openh264, speed,
compression and a target bitrate. The results and how to read them are in docs/benchmarks.md; AV1's are scripts/bench.py's.

DECODE. The first 200 pictures of foreman (JVT's CI1_FT_B as JM decodes it, 352x288) coded by x264 (Baseline, and High with
B pictures and CABAC) and by openh264, and testsrc2 at 1280x720 by x264; then every in-scope vector of the JVT suite, one
process each. drishti through programs/bench-h264.cyr, `ffmpeg -threads 1` into its null muxer, openh264's h264dec into
/dev/null (the Baseline streams: it does not decode every B picture as the spec says). Each made stream is decoded once more
by programs/h264-conformance.cyr, and its pictures must be ffmpeg's, byte for byte, or the run fails.

ENCODE. scripts/h264-bd.py's clips foreman, mobile and mobile2 (real footage, 30 pictures of 352x288, one key frame) at QP
22, 27, 32 and 37, through that script's own command lines: drishti deciding everything and deciding the least that makes P
pictures (decide 8), x264 medium, veryfast and ultrafast (Baseline, tuned for PSNR, no adaptive quantisation), openh264 at its
highest and lowest complexity. Every stream is decoded by ffmpeg and scored against the clip.

A TARGET. foreman and mobile2, 90 pictures, at 200, 600 and 1800 kb/s: drishti's VBR, x264's --bitrate (one pass) and
openh264's -rc 1: how far the bits are from the target, and the PSNR.

TIME is CPU seconds (user + system) of each process, from wait4. What takes under a second runs five times and keeps the
least; drishti's encodes run side by side (BENCH_JOBS, default 8), after everything else has run alone.

Usage: scripts/h264-bench.py            (about three minutes on 16 threads)
       BENCH_ONLY=decode|encode|target  (one part)
Needs ffmpeg, x264, h264enc, h264dec and the JVT vectors in build/h264-vectors (make conformance-h264 fetches them).
Exit 0: every measurement was made and every check held; 1 otherwise.
"""
import hashlib
import importlib.util
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
DEC = os.path.join(ROOT, 'build', 'drishti-bench-h264')
ENC = os.path.join(ROOT, 'build', 'drishti-bench-h264-enc')
JOBS = int(os.environ.get('BENCH_JOBS', '8'))
ONLY = os.environ.get('BENCH_ONLY', '')
WORK = os.path.join(ROOT, 'build', 'h264-bench' + ONLY)
QPS = (22, 27, 32, 37)
ENCODERS = ('drishti', 'drishti least', 'x264 medium', 'x264 veryfast', 'x264 ultrafast', 'openh264 2', 'openh264 0')


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'scripts', path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BD = load('h264_bd', 'h264-bd.py')


def timed(cmd, cwd=None, repeat=5):
    """( the output, the least CPU seconds ) of cmd, run again while a run is under a second, `repeat` times at most."""
    best, out = None, b''
    for _ in range(repeat):
        with tempfile.TemporaryFile() as f:
            p = subprocess.Popen(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            _, status, ru = os.wait4(p.pid, 0)
            p.returncode = os.waitstatus_to_exitcode(status)
            f.seek(0)
            out = f.read()
        if p.returncode != 0:
            raise SystemExit('h264-bench: %s exits %d: %s' % (' '.join(cmd), p.returncode, out[-600:].decode('latin-1')))
        cpu = ru.ru_utime + ru.ru_stime
        best = cpu if best is None else min(best, cpu)
        if cpu > 1:
            break
    return out.decode('latin-1'), best


def jobdir():
    d = tempfile.mkdtemp(dir=WORK)
    os.makedirs(os.path.join(d, 'build'))
    return d


# ---------------------------------------------------------------- decode
def drishti_decode(path, repeat=5):
    d = jobdir()
    os.symlink(path, os.path.join(d, 'build', 'bench-input.264'))
    out, cpu = timed([DEC], d, repeat)
    shutil.rmtree(d)
    if 'SUMMARY ok' not in out:
        raise SystemExit('h264-bench: drishti on %s: %s' % (path, out))
    return int(re.search(r'frames=(\d+)', out)[1]), cpu


def ffmpeg_decode(path, repeat=5):
    return timed(['ffmpeg', '-v', 'error', '-threads', '1', '-i', path, '-f', 'null', '-'], None, repeat)[1]


def vector(row):
    """One JVT vector: ( pictures, drishti's CPU, ffmpeg's )."""
    name = row
    gate = load('gate', 'conformance-h264.py')
    v = next(v for v in gate.load_manifest() if v.name == name)
    d = jobdir()
    path = os.path.join(d, 'v.264')
    with gate.zipfile.ZipFile(os.path.join(ROOT, 'build', 'h264-vectors', v.zip)) as z, open(path, 'wb') as f:
        f.write(z.read(v.stream))
    n, cpu = drishti_decode(path, 1)
    ff = ffmpeg_decode(path, 1)
    shutil.rmtree(d)
    return n, cpu, ff


def decode():
    print('## Decode\n')
    clip200 = os.path.join(WORK, 'foreman200.yuv')
    BD.INTER_N = 200
    os.rename(BD.clip('foreman', True, WORK)[0], clip200)
    test = os.path.join(WORK, 'test720.yuv')
    timed(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=30', '-frames:v', '60', '-pix_fmt', 'yuv420p',
           '-f', 'rawvideo', '-y', test], None, 1)
    x264 = ['x264', '--quiet', '--threads', '1', '--crf', '26', '--fps', '30', '--input-res']
    made = [('x264 Baseline', clip200, '352x288', 200, x264 + ['352x288', '--profile', 'baseline', '-o'], True),
            ('x264 High (B, CABAC, 8x8)', clip200, '352x288', 200, x264 + ['352x288', '--profile', 'high', '-o'], False),
            ('openh264, QP 28', clip200, '352x288', 200, None, True),
            ('x264 High, testsrc2', test, '1280x720', 60, x264 + ['1280x720', '--profile', 'high', '-o'], False)]
    gate = load('gate', 'conformance-h264.py')
    timed(['cyrius', 'build', 'programs/h264-conformance.cyr', gate.PROG], ROOT, 1)
    print('| stream | bytes | drishti | ffmpeg | openh264 | drishti / ffmpeg | drishti / openh264 |\n|---|---:|---:|---:|---:|---:|---:|')
    for k, (what, yuv, size, pics, cmd, both) in enumerate(made):
        out = os.path.join(WORK, 's%d.264' % k)
        if cmd:
            timed(cmd + [out, yuv], None, 1)
        else:
            d = jobdir()
            with open(os.path.join(d, 'enc.cfg'), 'w') as f:
                f.write(BD.ENC_CFG.format(w=352, h=288, src=yuv, out=out, n=pics, period=0))
            with open(os.path.join(d, 'layer0.cfg'), 'w') as f:
                f.write(BD.LAYER_CFG.format(w=352, h=288))
            timed(['h264enc', 'enc.cfg', '-lqp', '0', '28', '-rc', '-1'], d, 1)
            shutil.rmtree(d)
        with open(out, 'rb') as f:
            stream = f.read()
        d = jobdir()
        r, err = gate.run_drishti(d, stream, False)
        with open(os.path.join(d, 'build', 'h264-out.yuv'), 'rb') as f:
            ours = hashlib.md5(f.read()).hexdigest()
        shutil.rmtree(d)
        ff = subprocess.run(['ffmpeg', '-v', 'error', '-i', out, '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'], capture_output=True).stdout
        if err or hashlib.md5(ff).hexdigest() != ours:
            raise SystemExit('h264-bench: drishti decodes %s to other pictures than ffmpeg' % what)
        got, t = drishti_decode(out)
        if got != pics:
            raise SystemExit('h264-bench: %d pictures of %s, not %d' % (got, what, pics))
        tf = ffmpeg_decode(out)
        to = timed(['h264dec', out, '/dev/null'])[1] if both else None
        print('| %s, %s, %d pictures | %s | %.2f s (%.0f pictures/s) | %.3f s | %s | %.1fx | %s |' % (
            what, size, pics, '{:,}'.format(len(stream)), t, pics / t, tf, '%.3f s' % to if to else '', t / tf,
            '%.1fx' % (t / to) if to else ''), flush=True)
    vecs = [v.name for v in gate.load_manifest() if v.in_scope]   # (one drishti refuses ends the run)
    with ProcessPoolExecutor(JOBS) as ex:
        got = list(ex.map(vector, vecs))
    t, tf = sum(g[1] for g in got), sum(g[2] for g in got)
    print('| the %d in-scope JVT vectors, %s pictures, one process each | | %.1f s | %.1f s | | %.1fx | |' % (
        len(got), '{:,}'.format(sum(g[0] for g in got)), t, tf, t / tf))


# ---------------------------------------------------------------- encode
def score(src, w, h, n, out):
    """( bits, luma PSNR, PSNR of all planes ) of the stream at out, by ffmpeg's decode."""
    size, luma = w * h * 3 // 2, w * h
    dec = subprocess.run(['ffmpeg', '-v', 'error', '-threads', '1', '-i', out, '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'],
                         capture_output=True).stdout
    if len(dec) != n * size:
        raise SystemExit('h264-bench: %s holds %d pictures, not %d' % (out, len(dec) // size, n))
    sq = [0, 0]
    with open(src, 'rb') as f:
        for k in range(n):
            a, b = f.read(size), dec[k * size:(k + 1) * size]
            for c, part in enumerate((slice(0, luma), slice(luma, size))):
                sq[c] += sum(map(BD.SQUARE.__getitem__, map(int.__sub__, a[part], b[part])))
    with open(out, 'rb') as f:
        units = [u for u in re.split(b'\x00\x00\x00?\x01', f.read()) if u]

    def db(e, count):
        return 10 * math.log10(65025 * count / max(e, 1))
    return 8 * sum(len(u) + 4 for u in units if u[0] & 31 != 6), db(sq[0], n * luma), db(sum(sq), n * size)


def encode_one(job):
    """One encode: ( bits, luma PSNR, all planes' PSNR, CPU seconds ). at: a QP, or with target True kb/s."""
    enc, (src, w, h, n), at, target = job
    d = jobdir()
    out = os.path.join(d, 'build', 'h264-enc.264')
    if enc.startswith('drishti'):
        os.symlink(src, os.path.join(d, 'build', 'h264-enc.yuv'))
        with open(os.path.join(d, 'build', 'h264-enc.cfg'), 'w') as f:
            f.write('%d %d %d %d %d %s\n' % (w, h, n, 26 if target else at, 8 if 'least' in enc else 255,
                                             '1 %d' % (at * 1000) if target else ''))
        cpu = timed([ENC], d)[1]
    elif enc.startswith('x264'):
        cpu = timed(['x264', '--quiet', '--profile', 'baseline', '--preset', enc.split()[1], '--tune', 'psnr', '--aq-mode', '0',
                     '--threads', '1', '--input-res', '%dx%d' % (w, h), '--fps', '30', '--keyint', 'infinite', '--scenecut', '0',
                     '--no-mbtree', '-o', out] + (['--bitrate', str(at)] if target else ['--ipratio', '1', '--qp', str(at), '--ref', '1'])
                    + [src])[1]
    else:
        with open(os.path.join(d, 'enc.cfg'), 'w') as f:
            f.write(BD.ENC_CFG.format(w=w, h=h, src=src, out=out, n=n, period=0).replace('MaxFrameRate 25', 'MaxFrameRate 30'))
        with open(os.path.join(d, 'layer0.cfg'), 'w') as f:
            f.write(BD.LAYER_CFG.format(w=w, h=h).replace('FrameRateOut 25', 'FrameRateOut 30'))
        cpu = timed(['h264enc', 'enc.cfg', '-complexity', enc.split()[1], '-aq', '0', '-scene', '0', '-bgd', '0']
                    + (['-rc', '1', '-tarb', str(at), '-ltarb', '0', str(at)] if target else
                       ['-rc', '-1', '-lqp', '0', str(at)]), d)[1]
    got = score(src, w, h, n, out)
    shutil.rmtree(d)
    return (*got, cpu)


def sweep(jobs):
    """encode_one over jobs: the others one at a time, then drishti's side by side."""
    res = {j: encode_one(jobs[j]) for j in jobs if not jobs[j][0].startswith('drishti')}
    mine = [j for j in jobs if jobs[j][0].startswith('drishti')]
    with ProcessPoolExecutor(JOBS) as ex:
        res.update(zip(mine, ex.map(encode_one, [jobs[j] for j in mine])))
    return res


def encode():
    print('\n## Encode\n')
    BD.INTER_N = 30
    clips = {c: BD.clip(c, True, WORK) for c in ('foreman', 'mobile', 'mobile2')}
    res = sweep({(c, e, q): (e, clips[c], q, False) for c in clips for e in ENCODERS for q in QPS})
    names = {'drishti': 'drishti, deciding everything', 'drishti least': 'drishti, the least (decide 8)', 'openh264 2':
             'openh264, complexity 2', 'openh264 0': 'openh264, complexity 0'}
    print('| encoder | CPU | pictures/s | drishti deciding everything against it: foreman | mobile | mobile2 |\n|---|---:|---:|---:|---:|---:|')
    for e in ENCODERS:
        cpu = sum(res[c, e, q][3] for c in clips for q in QPS)
        rates = [BD.bd_rate([res[c, e, q][:3] for q in QPS], [res[c, 'drishti', q][:3] for q in QPS], 1) for c in clips]
        print('| %s | %.2f s | %.1f | %s |' % (names.get(e, e), cpu, 30 * len(clips) * len(QPS) / cpu,
                                               ' | '.join('' if e == 'drishti' else '%+.2f%%' % r for r in rates)))


def target():
    print('\n## A target bitrate\n')
    BD.INTER_N = 90
    clips = {c: BD.clip(c, True, WORK) for c in ('foreman', 'mobile2')}
    encs = ('drishti', 'x264 medium', 'openh264 2')
    rates = (200, 600, 1800)
    res = sweep({(c, e, r): (e, clips[c], r, True) for c in clips for e in encs for r in rates})
    print('| clip, target | ' + ' | '.join(encs) + ' |\n|---|---:|---:|---:|')
    for c in clips:
        for r in rates:
            print('| %s, %d kb/s | %s |' % (c, r, ' | '.join('%+.1f%%, %.2f dB' % (
                100 * (res[c, e, r][0] * 30 / 90 / 1000 / r - 1), res[c, e, r][1]) for e in encs)))


def main():
    # (first: the work directory, deleted next, has the word in its name)
    if ONLY not in ('', 'decode', 'encode', 'target'):
        raise SystemExit('h264-bench: BENCH_ONLY is decode, encode or target, not %r' % ONLY)
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    os.chdir(ROOT)
    for prog, out in (('bench-h264', DEC), ('bench-h264-enc', ENC)):
        timed(['cyrius', 'build', 'programs/%s.cyr' % prog, out], ROOT, 1)
    for part in (decode, encode, target):
        if ONLY in ('', part.__name__):
            part()
    shutil.rmtree(WORK, ignore_errors=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
