#!/usr/bin/env -S python3 -P
"""Make tests/vp8/seeds/: small real VP8 streams, the seeds of tests/vp8_corpus.fcyr and what other suites decode (0.11.0).

Usage: scripts/vp8-seeds.py [OUTDIR]     (default tests/vp8/seeds)

Ten are vpxenc's, of ffmpeg's testsrc2; four are drawn by the port scripts/refs/vp8_ref.py, for what vpxenc does not do. Each has
what it is there for, as the port reads it (NEEDS), and is written only when libvpx and ffmpeg, which share nothing, make the
same pictures of it. Beside each NAME.ivf, its line in seeds.tsv: name, frames, pictures that are shown, the digest of these
(d = ( 31 d + sample + index ) mod 2^31 over every sample as it is shown, Y, U, V) and how it was made."""
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'tests', 'vp8', 'seeds')
Q = '--passes=1 --end-usage=q --min-q=20 --max-q=44 --cq-level=32 '
# name, pictures, size, vpxenc's options, a filter behind the source, what the port has to have seen
SEEDS = [
    ('key-frames', 3, '64x64', Q + '--good --kf-max-dist=1', '', lambda s, n: s.keys == n),
    ('golden', 9, '72x66', Q + '--good --cpu-used=0 --kf-max-dist=99', '', lambda s, n: ('golden', 1, 0) in s.saw),
    ('altref', 24, '64x48', '--passes=2 --good --cpu-used=0 --auto-alt-ref=1 --lag-in-frames=16 --arnr-maxframes=3 --target-bitrate=60 --kf-max-dist=99', '',
     lambda s, n: s.hidden and any(x[:2] == ('from', 3) for x in s.saw)),
    ('segments', 8, '64x64', '--passes=1 --rt --cpu-used=-5 --error-resilient=1 --end-usage=cbr --target-bitrate=80 --kf-max-dist=99', '',
     lambda s, n: any(x[0] == 'segments' for x in s.saw)),
    ('split', 6, '64x64', Q + '--best --kf-max-dist=99', ',rotate=t/3:c=gray', lambda s, n: any(x[0] == 'piece' and x[1] == 3 for x in s.saw)),
    ('partitions', 4, '48x136', Q + '--good --token-parts=3 --kf-max-dist=99', '', lambda s, n: ('partitions', 8) in s.saw),
    ('sharp', 5, '64x64', Q + '--good --sharpness=6 --kf-max-dist=99', '', lambda s, n: ('filter', 0, True, 2) in s.saw),
    ('version-1', 5, '64x64', Q + '--good --profile=1 --kf-max-dist=99', '', lambda s, n: ('version', 1) in s.saw),
    ('version-2', 5, '64x64', Q + '--good --profile=2 --kf-max-dist=99', '', lambda s, n: ('version', 2) in s.saw),
    ('version-3', 5, '64x64', Q + '--good --profile=3 --kf-max-dist=99', '', lambda s, n: ('version', 3) in s.saw),
]
# and of the port's: the shortest that is no trifle and that nobody reads otherwise
NEEDS = [
    ('sizes', lambda s: s.keys > 2 and s.sizes > 2),
    ('no-skip', lambda s: ('says skip', 0, True) in s.saw and ('says skip', 0, False) in s.saw),
    ('map-kept', lambda s: ('segments', 'kept', 1) in s.saw and ('segments', 'map', 1) in s.saw),
    ('far', lambda s: ('reaches', 0, 'far before') in s.saw and ('reaches', 1, 'far behind') in s.saw and ('altref', 0, 2) in s.saw),
]


def load(name, *path):
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = sys.modules[name] = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


ref = load('vp8_ref', 'scripts', 'refs', 'vp8_ref.py')


def digest(samples):
    d = 0
    for i, v in enumerate(samples):
        d = (d * 31 + v + i) % 2147483648
    return d


def seen(stream, tables):
    """the stream as the port reads it, and how many key frames, hidden frames and sizes it has"""
    s = ref.Stream(tables)
    s.saw.clear()
    s.keys = s.hidden = 0
    sizes = set()
    for f, _ in zip(ref.ivf_frames(stream), ref.read(stream, s)):
        s.keys += not f[0] & 1
        s.hidden += not f[0] >> 4 & 1
        sizes.add((s.w, s.h))
    s.sizes = len(sizes)
    return s


def judged(stream):
    """the pictures of it that libvpx and ffmpeg both make, one behind the other"""
    a, b = ref.pictures(stream, set()), ref.pictures(stream, {'libvpx'})
    if a != b or not a:
        raise SystemExit('vp8-seeds: libvpx and ffmpeg do not make the same of it')
    return a


def main():
    tables, rows = ref.Tables(), []
    with tempfile.TemporaryDirectory() as wd:
        for name, n, size, options, behind, need in SEEDS:
            y4m, out = os.path.join(wd, 'i.y4m'), os.path.join(wd, 'o.ivf')
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=%s:r=25%s' % (size, behind), '-frames:v', str(n), '-pix_fmt', 'yuv420p', y4m],
                           check=True, stdin=subprocess.DEVNULL)
            subprocess.run([os.path.join(ROOT, 'ref', 'libvpx-c', 'vpxenc'), '--codec=vp8', '--ivf', '--threads=1', *options.split(), '--fpf=' + os.path.join(wd, 'fpf'), '-o', out, y4m]
                           if '--passes=2' in options else
                           [os.path.join(ROOT, 'ref', 'libvpx-c', 'vpxenc'), '--codec=vp8', '--ivf', '--threads=1', *options.split(), '-o', out, y4m],
                           check=True, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with open(out, 'rb') as f:
                stream = f.read()
            if not need(seen(stream, tables), n):
                raise SystemExit('vp8-seeds: %s has not what it is there for' % name)
            rows.append((name, stream, 'vpxenc %s, testsrc2=s=%s%s, %d pictures' % (options, size, behind, n)))
    found = {}
    for seed in range(3000):
        stream, _, alone, _ = ref.drawn(seed, tables)
        if alone or not 600 < len(stream) < 1500:
            continue
        s = seen(stream, tables)
        for name, need in NEEDS:
            if name not in found and need(s):   # (one stream is one seed, whatever else it has)
                found[name] = (stream, 'vp8_ref.py drawn %d' % seed)
                break
        if len(found) == len(NEEDS):
            break
    rows += [(name, *found[name]) for name, _ in NEEDS]
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    with open(os.path.join(OUT, 'seeds.tsv'), 'w') as f:
        f.write('# tests/vp8/seeds: made and judged by scripts/vp8-seeds.py (name, frames, pictures, digest of the samples, how)\n')
        for name, stream, how in rows:
            with open(os.path.join(OUT, name + '.ivf'), 'wb') as g:
                g.write(stream)
            frames = list(ref.ivf_frames(stream))
            shown = sum(x[0] >> 4 & 1 for x in frames)
            f.write('\t'.join(map(str, (name, len(frames), shown, digest(judged(stream)), how))) + '\n')
            print('%-12s %6d bytes, %d frames, %d pictures' % (name, len(stream), len(frames), shown))


if __name__ == '__main__':
    main()
