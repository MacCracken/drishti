#!/usr/bin/env -S python3 -P
"""drishti's VP8 and VP9 decode benchmark (0.11.4): the 62 and 314 streams of libvpx's own suite against libvpx without its SIMD, which
scripts/refs/vpx_ref.py builds in ref/, and ffmpeg's own decoders. The results and how to read them are in docs/benchmarks.md.

Each stream is decoded by each decoder, one process and one thread each, nothing written: drishti through programs/bench-vpx.cyr;
`vpxdec --threads=1 --noblit`; `ffmpeg -threads 1` into its null muxer. The files are made IVF first where they are WebM, for all three.
TIME is CPU seconds (user + system) of the process, from wait4. Whether the pictures are right is the gates' question (make conformance-vp8,
-vp9); here a stream that drishti does not decode to its end, or with another number of pictures than were published, fails the run.

THE BAR, for each codec by itself: over all its streams together drishti takes at most BAR times the CPU time of libvpx without SIMD. drishti
and libvpx take turns, ROUNDS times, and the least of each counts: other work on the machine makes a time longer and never shorter.

THE ENCODERS (0.11.9): `scripts/vpx-bench.py encode` codes two of the clips of scripts/vpx-bd.py at their second target with both encoders, as that script does for
quality, beside both passes of vpxenc without its SIMD. CPU seconds, and instructions (scripts/icount.py), which other work on the machine does not change.

Usage: scripts/vpx-bench.py [encode] [vp8|vp9]      (BENCH_JOBS, default 4, streams at a time; BENCH_ROUNDS, default 2; BENCH_ALL=1 for a row of each)
Needs ffmpeg, libvpx (scripts/refs/vpx_ref.py build) and the streams in build/vpx-vectors (make conformance-vp8 and -vp9 fetch them).
Exit 0: every stream decoded and the bar held; 1 otherwise.
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PROG = os.path.join(ROOT, 'build', 'drishti-bench-vpx')
JOBS = int(os.environ.get('BENCH_JOBS', '4'))
ROUNDS = int(os.environ.get('BENCH_ROUNDS', '2'))
BAR = 1.5
LEAST = 0.1   # seconds of libvpx's: a stream that takes it less says little by itself
ROWS = {'vp8': (('vp80-00-comprehensive-008.ivf', '1432x888'), ('vp80-05-sharpness-1438.ivf', '176x144'), ('vp80-02-inter-1418.ivf', '176x144'), ('vp80-00-comprehensive-014.ivf', '175x143, high rate')),
        'vp9': (('vp90-2-00-quantizer-00.webm', '352x288, the finest quantizer'), ('vp90-2-00-quantizer-32.webm', '352x288'), ('vp90-2-09-aq2.webm', '352x288, segments'),
                ('vp90-2-08-tile-4x4.webm', '1440x1080, sixteen tiles'), ('vp91-2-04-yuv444.webm', '4:4:4'), ('vp92-2-20-10bit-yuv420.webm', '10 bits'))}


def load(name, *path):
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = sys.modules[name] = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def timed(cmd, cwd=None):
    """(CPU seconds, exit code, output) of cmd"""
    with tempfile.TemporaryFile() as f:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        _, status, ru = os.wait4(p.pid, 0)
        p.returncode = os.waitstatus_to_exitcode(status)
        f.seek(0)
        return ru.ru_utime + ru.ru_stime, p.returncode, f.read().decode('latin-1')


def one(v, codec, gate, vpxdec):
    """(the stream's name, its bytes, its pictures, the seconds of drishti, libvpx and ffmpeg)"""
    files, why = v.files()
    if files is None:
        raise SystemExit('vpx-bench: %s: %s' % (v.name, why))
    with open(files[0], 'rb') as f:
        data = f.read()
    chunks = list(gate.ref.ivf_frames(data)) if codec == 'vp8' else list(gate.ref.chunks(data))
    d = tempfile.mkdtemp(dir=os.path.join(ROOT, 'build'), prefix='bench-vpx.')
    try:
        os.makedirs(os.path.join(d, 'build'))
        path = os.path.join(d, 'build', 'bench-input.ivf')
        ivf = gate.ref.ivf(chunks, 16, 16) if codec == 'vp8' else gate.ivf(chunks)
        with open(path, 'wb') as f:
            f.write(ivf)
        best = [None, None]
        for _ in range(ROUNDS):
            cpu, code, out = timed([PROG], d)
            m = re.search(r'pictures=(\d+)', out)
            if code or 'SUMMARY ok' not in out or m is None or int(m[1]) != v.pictures:
                raise SystemExit('vpx-bench: drishti on %s: exit %d, %s' % (v.name, code, out[-300:]))
            theirs, code, out = timed([vpxdec, '--threads=1', '--noblit', path])
            if code:
                raise SystemExit('vpx-bench: vpxdec on %s: exit %d, %s' % (v.name, code, out[-300:]))
            best = [t if b is None else min(b, t) for b, t in zip(best, (cpu, theirs))]
        cpu, code, out = timed(['ffmpeg', '-v', 'error', '-threads', '1', '-c:v', codec, '-i', path, '-f', 'null', '-'])
    finally:
        shutil.rmtree(d)
    return v.name, len(data), v.pictures, [*best, cpu]


def codec_run(codec):
    """its table; whether the bar held"""
    gate = load('conformance_' + codec, 'scripts', 'conformance-%s.py' % codec)
    vpx = load('vpx_ref', 'scripts', 'refs', 'vpx_ref.py')
    vpxdec = os.path.join(vpx.PLAIN, 'vpxdec')
    if not os.path.exists(vpxdec) or not vpx.current(vpx.PLAIN):
        raise SystemExit('vpx-bench: no libvpx, or not the one scripts/refs/vpx_ref.py makes now: run `scripts/refs/vpx_ref.py build`')
    vectors = gate.manifest()
    with ThreadPoolExecutor(JOBS) as ex:
        got = {name: (size, n, t) for name, size, n, t in ex.map(lambda v: one(v, codec, gate, vpxdec), vectors)}
    print('| %s stream | bytes | pictures | drishti | libvpx, no SIMD | ffmpeg | drishti over the first | over ffmpeg |\n|---|---:|---:|---:|---:|---:|---:|---:|' % codec.upper())
    every = [sum(t[k] for _, _, t in got.values()) for k in range(3)]
    rows = ROWS[codec] if os.environ.get('BENCH_ALL') != '1' else [(name, '%.0f%% of the time' % (100 * t[0] / every[0])) for name, (_, _, t) in sorted(got.items(), key=lambda x: -x[1][2][0])]
    for what, size, n, t in [('%s (%s)' % (name, what), *got[name]) for name, what in rows] + [
            ('all %d' % len(got), sum(g[0] for g in got.values()), sum(g[1] for g in got.values()), every)]:
        print('| %s | %s | %d | %.2f s (%.0f/s) | %.2f s | %.2f s | %.2fx | %.2fx |' % (what, format(size, ','), n, t[0], n / max(t[0], .001), *t[1:], t[0] / max(t[1], .001), t[0] / max(t[2], .001)))
    worst = max([(t[0] / t[1], name) for name, (_, _, t) in got.items() if t[1] >= LEAST], default=(0, 'none takes long enough'))
    print('\n%s: drishti takes %.2f times the CPU of libvpx without SIMD over all of them (the bar: %.1f), %.2f at most (%s)\n' % (codec.upper(), every[0] / every[1], BAR, *worst))
    return every[0] / every[1] <= BAR


def encoders(which):
    """what one picture costs each encoder, beside vpxenc's"""
    bd, icount = load('vpx_bd', 'scripts', 'vpx-bd.py'), load('icount', 'scripts', 'icount.py')
    print('| | drishti, a picture | pictures a second | over vpxenc, no SIMD: instructions | CPU time |\n|---|---:|---:|---:|---:|')
    for codec in which:
        prog = os.path.join(ROOT, 'build', 'drishti-%s-enc' % codec)
        r = subprocess.run(['cyrius', 'build', 'programs/%s-enc.cyr' % codec, prog], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            print('vpx-bench: the driver did not build:\n' + r.stdout + r.stderr)
            return 1

        def one_clip(name):
            rate = bd.VPXENC[codec][name][1][0]
            with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
                bd.told(codec, name, rate, a, bd.SETS[codec])
                return name, rate, icount.run(a, prog), icount.run(b, bd.asked(codec, name, rate, b))
        with ThreadPoolExecutor(JOBS) as ex:
            for name, rate, ours, theirs in ex.map(one_clip, ('foreman', 'basket')):
                if ours[3] or theirs[3]:
                    print('vpx-bench: %s, %s: an encoder ended with exit %d, %d' % (codec, name, ours[3], theirs[3]))
                    return 1
                print('| %s, %s at %d kb/s | %.2f billion instructions | %.2f | %.2fx | %.2fx |' % (codec.upper(), name, rate, ours[0] / bd.FRAMES / 1e9, bd.FRAMES / ours[2], ours[0] / theirs[0], ours[2] / theirs[2]))
    return 0


def main():
    encode = sys.argv[1:2] == ['encode']
    which = sys.argv[1 + encode:] or ['vp8', 'vp9']
    if [x for x in which if x not in ROWS]:
        print(__doc__)
        return 1
    if shutil.which('ffmpeg') is None:
        print('vpx-bench: no ffmpeg')
        return 1
    if encode:
        return encoders(which)
    if os.path.exists(PROG):
        os.remove(PROG)
    r = subprocess.run(['cyrius', 'build', 'programs/bench-vpx.cyr', PROG], cwd=ROOT, capture_output=True, text=True)
    if r.returncode or not os.path.exists(PROG):
        print('vpx-bench: the program did not build:\n' + r.stdout + r.stderr)
        return 1
    return 0 if all([codec_run(c) for c in which]) else 1


if __name__ == '__main__':
    sys.exit(main())
