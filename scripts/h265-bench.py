#!/usr/bin/env python3
"""drishti's H.265 decode benchmark (0.10.6): the 147 conformance streams of version 1 against libde265, without its SIMD and with,
and ffmpeg. The results and how to read them are in docs/benchmarks.md; H.264's are scripts/h264-bench.py's.

Each stream is decoded once by each decoder, one process and one thread each: drishti through programs/bench-h265.cyr, which writes
nothing; `dec265 -q`, and with `-0` (--noaccel); `ffmpeg -threads 1` into its null muxer. TIME is CPU seconds (user + system) of the
process, from wait4. Whether the pictures are right is the gate's question (make conformance-h265); here a stream that drishti
does not decode to its end fails the run.

Printed: the streams of ROWS, one a kind, and all 147 together; then drishti's time over that of libde265 without SIMD, the bar of
0.10.6 (BAR), for all together and for the worst of those that take libde265 a fifth of a second or more. A ratio is steadier than
a time: other work on the machine slows them all.

Usage: scripts/h265-bench.py      (about a minute; BENCH_JOBS, default 4, streams at a time)
Needs ffmpeg, dec265 and the streams in build/h265-vectors (make conformance-h265 fetches them).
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
PROG = os.path.join(ROOT, 'build', 'drishti-bench-h265')
JOBS = int(os.environ.get('BENCH_JOBS', '4'))
BAR = 1.5
ROWS = (('AMP_D_Hisilicon_3', '1920x1080, B pictures'), ('PICSIZE_B_Bossen_1', '8440x1056, B pictures'), ('RPLM_A_qualcomm_4', '416x240, B pictures'),
        ('WP_MAIN10_B_Toshiba_3', '416x240, 10 bits, weights'), ('SAODBLK_B_MainConcept_4', '1016x760, 500 pictures'),
        ('ENTP_A_QUALCOMM_1', '1920x1080, intra slices, high rate'), ('DELTAQP_A_BRCM_4', '1920x1088, very high rate'))


def gate():
    spec = importlib.util.spec_from_file_location('gate', os.path.join(ROOT, 'scripts', 'conformance-h265.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def timed(cmd, cwd=None):
    """(CPU seconds, exit code, output) of cmd"""
    with tempfile.TemporaryFile() as f:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        _, status, ru = os.wait4(p.pid, 0)
        p.returncode = os.waitstatus_to_exitcode(status)
        f.seek(0)
        return ru.ru_utime + ru.ru_stime, p.returncode, f.read().decode('latin-1')


def one(v):
    stream, why = v.stream()
    if stream is None:
        raise SystemExit('h265-bench: %s: %s' % (v.name, why))
    d = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(d, 'build'))
        path = os.path.join(d, 'build', 'bench-input.265')
        with open(path, 'wb') as f:
            f.write(stream)
        cpu, code, out = timed([PROG], d)
        if code or 'SUMMARY ok' not in out:
            raise SystemExit('h265-bench: drishti on %s: exit %d, %s' % (v.name, code, out[-300:]))
        rest = [timed(cmd)[0] for cmd in (['dec265', '-q', '-0', '-T', '6', path], ['dec265', '-q', '-T', '6', path],
                                          ['ffmpeg', '-v', 'error', '-threads', '1', '-i', path, '-f', 'null', '-'])]
    finally:
        shutil.rmtree(d)
    return v.name, len(stream), int(re.search(r'frames=(\d+)', out)[1]), [cpu, *rest]


def main():
    for tool in ('ffmpeg', 'dec265'):
        if shutil.which(tool) is None:
            print('h265-bench: no ' + tool)
            return 1
    r = subprocess.run(['cyrius', 'build', 'programs/bench-h265.cyr', PROG], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        print('h265-bench: the program did not build:\n' + r.stdout + r.stderr)
        return 1
    with ThreadPoolExecutor(JOBS) as ex:
        got = {name: (size, n, t) for name, size, n, t in ex.map(one, gate().manifest())}
    print('| stream | bytes | pictures | drishti | libde265, no SIMD | libde265 | ffmpeg | drishti over the first | over ffmpeg |\n'
          '|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    every = [sum(t[k] for _, _, t in got.values()) for k in range(4)]
    for what, size, n, t in [('%s (%s)' % (name, what), *got[name]) for name, what in ROWS] + [
            ('all %d' % len(got), sum(g[0] for g in got.values()), sum(g[1] for g in got.values()), every)]:
        print('| %s | %s | %d | %.2f s (%.0f/s) | %.2f s | %.2f s | %.2f s | %.2fx | %.2fx |' % (
            what, format(size, ','), n, t[0], n / t[0], *t[1:], t[0] / t[1], t[0] / t[3]))
    worst = max((t[0] / t[1], name) for name, (_, _, t) in got.items() if t[1] >= 0.2)
    held = every[0] / every[1] <= BAR
    print('\ndrishti takes %.2f times the CPU of libde265 without SIMD over all of them (the bar: %.1f), %.2f at most (%s)' % (
        every[0] / every[1], BAR, *worst))
    return 0 if held else 1


if __name__ == '__main__':
    sys.exit(main())
