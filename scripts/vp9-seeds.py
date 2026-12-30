#!/usr/bin/env -S python3 -P
"""Make tests/vp9/seeds/: small real VP9 streams, what tests/vp9_corpus.fcyr and the gate's section `damaged` begin with (0.11.1).

Usage: scripts/vp9-seeds.py [OUTDIR]     (default tests/vp9/seeds)

Twelve are vpxenc's, of ffmpeg's testsrc2; four are drawn by the port scripts/refs/vp9_ref.py, for what vpxenc does not do. Each has
what it is there for, as the port reads it (NEEDS), and is written only when libvpx reads it as the port does, every line of its
trace. Beside each NAME.ivf, its line in seeds.tsv: name, frames, x over those lines (x * 1000003 ^ byte, begun as 7) and how it was
made."""
import importlib.util
import multiprocessing
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'tests', 'vp9', 'seeds')
Q = '--passes=1 --good --end-usage=q --min-q=24 --max-q=50 --cq-level=36 --kf-max-dist=99 '
TWO = '--passes=2 --good --cpu-used=0 --auto-alt-ref=1 --lag-in-frames=16 --kf-max-dist=99 '


def has(*what):   # of each there is a thing the port saw that begins with it
    return lambda saw: all(any(x[:len(w)] == w for x in saw) for w in what)


# name, pictures, size, pixel format, vpxenc's options, a filter behind the source, what the port has to have seen
SEEDS = [
    ('key-frames', 3, '64x64', 'yuv420p', Q + '--kf-max-dist=1', '', has(('format', 0, 8, 1, 1, 'key'))),
    ('inter', 8, '72x66', 'yuv420p', Q + '--cpu-used=0 --lag-in-frames=0 --frame-parallel=0', '', has(('adapted', 128), ('previous vectors', True))),
    ('altref', 24, '96x64', 'yuv420p', TWO + '--end-usage=q --cq-level=45 --frame-parallel=0', ',fade=out:0:20', has(('comp_ref',), ('comp_mode',))),
    ('segments', 8, '96x96', 'yuv420p', '--passes=1 --rt --cpu-used=5 --aq-mode=3 --end-usage=cbr --target-bitrate=60 --lag-in-frames=0 --kf-max-dist=99', '', has(('segments', 1))),
    ('lossless', 2, '40x40', 'yuv420p', '--passes=1 --good --lossless=1 --kf-max-dist=99', '', has(('lossless', True))),
    ('columns', 4, '516x20', 'yuv420p', Q + '--tile-columns=1', '', has(('tiles', 1))),
    ('rows', 4, '48x200', 'yuv420p', Q + '--tile-rows=2', '', has(('tiles', 0, 2))),
    ('resilient', 6, '64x64', 'yuv420p', Q + '--error-resilient=1', '', has(('frame', 'inter', 1, 1))),
    ('turning', 6, '64x64', 'yuv420p', Q + '--cpu-used=0', ',rotate=t/3:c=gray', has(('refers',))),
    ('profile-1', 4, '48x48', 'yuv444p', Q + '--profile=1 --i444', '', has(('format', 1, 8, 0, 0, 'inter'))),
    ('profile-2', 4, '48x48', 'yuv420p10le', Q + '--profile=2 --bit-depth=10 --input-bit-depth=10', '', has(('format', 2, 10, 1, 1, 'inter'))),
    ('profile-3', 4, '48x48', 'yuv422p12le', Q + '--profile=3 --i422 --bit-depth=12 --input-bit-depth=12', '', has(('format', 3, 12, 1, 0, 'inter'))),
]
# and of the port's: the shortest that is no trifle
NEEDS = [
    ('intra-only', lambda saw: not has(('format', 0, 8, 1, 1, 'key'))(saw) and has(('format', 0, 8, 1, 1, 'intra'), ('format', 0, 8, 1, 1, 'inter'))(saw)),
    ('shown-again', has(('shown again',), ('comp_ref',), ('adapted', 112, 0))),
    ('scaled', has(('scaled', 2, 1), ('size of', 1))),
    ('features', lambda saw: all(any(x[0] == 'segment' and x[2][i] == 1 and x[3] for x in saw if len(x) == 4 and isinstance(x[2], tuple)) for i in (2, 3)) and
     has(('segment', 'predicted', 1))(saw)),
]


def load(name, *path):
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = sys.modules[name] = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


ref = load('vp9_ref', 'scripts', 'refs', 'vp9_ref.py')
vpx = load('vpx_ref', 'scripts', 'refs', 'vpx_ref.py')
pic = load('vp9_pic_ref', 'scripts', 'refs', 'vp9_pic_ref.py')
gate = load('conformance_vp9', 'scripts', 'conformance-vp9.py')


def held(name, stream, tables, need):
    """the lines of the stream, once libvpx has them too and it has what it is for"""
    s = ref.Stream(tables, pic)
    frames = list(ref.read(stream, s))
    if not need(s.saw):
        raise SystemExit('vp9-seeds: %s has not what it is for: %s' % (name, sorted({x[0] for x in s.saw})))
    with tempfile.TemporaryDirectory() as d:
        at, out = os.path.join(d, 's.ivf'), os.path.join(d, 'trace')
        with open(at, 'wb') as f:
            f.write(stream)
        code = vpx.trace(at, VPX_TRACE=out)
        with open(out) as f:
            theirs = gate.intra_alone(f.read().splitlines())
    if code or theirs != [x for f in frames for x in f]:
        raise SystemExit('vp9-seeds: libvpx reads %s otherwise than the port' % name)
    return frames


def encoded(n, size, pixels, options, behind):
    with tempfile.TemporaryDirectory() as d:
        source, out = os.path.join(d, 's.y4m'), os.path.join(d, 'o.ivf')
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=%s:rate=30%s' % (size, behind), '-frames:v', str(n), '-pix_fmt', pixels, '-strict', '-1',
                        source], check=True, stdin=subprocess.DEVNULL)
        subprocess.run([os.path.join(ROOT, 'ref', 'libvpx-c', 'vpxenc'), '--codec=vp9', '--ivf', '--threads=1', '--quiet', *options.split(),
                        *(['--fpf=' + os.path.join(d, 'fpf')] if '--passes=2' in options else []), '-o', out, source],
                       check=True, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        with open(out, 'rb') as f:
            return f.read()


def candidate(seed):
    stream, _, saw = ref.drawn(seed, candidate.tables)
    return seed, stream, saw


def main():
    tables, rows = ref.Tables(), []
    os.makedirs(OUT, exist_ok=True)

    def keep(name, stream, need, how):
        frames = held(name, stream, tables, need)
        with open(os.path.join(OUT, name + '.ivf'), 'wb') as f:
            f.write(stream)
        rows.append('%s\t%d\t%d\t%s' % (name, len(frames), ref.vp8.s64(ref.text_sum(frames)), how))
        print(name, len(stream), 'bytes,', len(frames), 'frames')
    for name, n, size, pixels, options, behind, need in SEEDS:
        keep(name, encoded(n, size, pixels, options, behind), need, 'testsrc2%s %s %s %s' % (behind, size, pixels, options.strip()))
    candidate.tables = tables
    with multiprocessing.get_context('fork').Pool(max(1, (os.cpu_count() or 2) * 3 // 4)) as pool:
        got = [c for c in pool.imap(candidate, range(900), 10) if 400 < len(c[1]) < 4000]
    for name, need in NEEDS:   # (one stream is one seed, whatever else it has)
        best = min((c for c in got if need(c[2])), key=lambda c: len(c[1]))
        got.remove(best)
        keep(name, best[1], need, 'vp9_ref.py drawn %d' % best[0])
    with open(os.path.join(OUT, 'seeds.tsv'), 'w') as f:
        f.write('# made by scripts/vp9-seeds.py, which says what is in it\n' + '\n'.join(rows) + '\n')


if __name__ == '__main__':
    main()
