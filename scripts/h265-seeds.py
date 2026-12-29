#!/usr/bin/env -S python3 -P
"""Make tests/h265/seeds/: small real H.265 streams, the seeds of tests/h265_corpus.fcyr and of the gate's section `damaged`
(0.10.5).

Usage: scripts/h265-seeds.py [OUTDIR]     (default tests/h265/seeds)

Between them they use most of the decoder's tools. Twelve are x265's, of ffmpeg's testsrc2; five are drawn by the port
scripts/refs/h265_inter_ref.py (tools x265 does not use: tiles, dependent slice segments, I_PCM, long-term reference pictures,
luma and chroma of two depths). Every picture has its hash behind it (D.3.20), of all three kinds.

A seed is written only when HM decodes it, finds every hash right, and writes the file that a second reader makes of it: of
x265's streams libde265 or ffmpeg, of a port's the port. Beside each NAME.265, its line in seeds.tsv: name, pictures, width,
height, the digest of the agreed pictures (d = ( 31 d + sample + index ) mod 2^31 over every sample as it is shown, Y, Cb, Cr)
and how it was made. The harness holds every clean seed to that digest."""
import hashlib
import importlib.util
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'tests', 'h265', 'seeds')
HM = os.path.join(ROOT, 'ref', 'hm', 'bin', 'TAppDecoderStatic')
P = '--keyint 60 --no-scenecut --b-adapt 0 '
# name, pictures, size, depth, x265's options, a filter behind the source
SEEDS = [
    ('intra', 2, '64x64', 8, '--keyint 1 --qp 34 --hash 1', ''),
    ('p-refs-amp', 5, '72x66', 8, P + '--bframes 0 --ref 3 --rect --amp --qp 34 --subme 4 --hash 1', ''),
    ('b-pyramid', 7, '64x64', 8, P + '--bframes 3 --qp 36 --ref 3 --hash 2', ''),
    ('weights-10', 6, '64x64', 10, P + '--bframes 2 --weightp --weightb --qp 34 --hash 3', ',fade=out:1:5'),
    ('slices', 4, '64x136', 8, P + '--bframes 1 --slices 2 --ctu 16 --qp 36 --hash 1', ''),
    ('wavefronts', 4, '80x64', 8, P + '--bframes 1 --wpp --ctu 16 --qp 34 --hash 3', ''),
    ('lossless-tskip', 3, '32x32', 8, P + '--bframes 0 --cu-lossless --tskip --qp 22 --ctu 32 --hash 1', ''),
    ('scaling', 4, '64x64', 10, P + '--bframes 1 --scaling-list default --qp 30 --hash 1', ''),
    ('open-gop', 9, '64x64', 8, '--keyint 6 --min-keyint 1 --open-gop --bframes 2 --b-adapt 0 --qp 38 --hash 1', ''),
    ('sub-layers', 9, '64x64', 8, P + '--bframes 3 --temporal-layers 3 --qp 38 --hash 1', ''),
    ('filters-10', 5, '64x64', 10, P + '--bframes 2 --sao --deblock 3:-3 --cbqpoffs 6 --crqpoffs -6 --aq-mode 2 --qg-size 16 --crf 34 --hash 3', ''),
    ('refresh', 5, '80x64', 8, '--intra-refresh --keyint 4 --bframes 0 --ctu 16 --constrained-intra --qp 34 --hash 1', ''),
]


def load(name, *path):
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = sys.modules[name] = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def run(cmd, **k):
    return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=300, **k)


def read(path):
    if not os.path.exists(path):
        return None
    with open(path, 'rb') as f:
        return f.read()


def digest(yuv, wide):
    d, n = 0, len(yuv) // (1 + wide)
    for i in range(n):
        d = (d * 31 + (yuv[2 * i] | yuv[2 * i + 1] << 8 if wide else yuv[i]) + i) % 2147483648
    return d


def judged(wd, stream, second):
    """(HM's file, how many pictures) when it finds every hash right and `second`, a function of the stream's path that gives a list
    of files, has the same one"""
    at = os.path.join(wd, 's.265')
    with open(at, 'wb') as f:
        f.write(stream)
    if os.path.exists(at + '.yuv'):
        os.remove(at + '.yuv')
    r = run([HM, '-b', at, '-d', '0', '-o', at + '.yuv'], text=True)
    pictures, right = len(re.findall(r'^POC', r.stdout, re.M)), len(re.findall(r'\(OK\)\]', r.stdout))
    yuv = read(at + '.yuv')
    if r.returncode or not yuv or right != pictures:
        raise SystemExit('HM: %d pictures, %d hashes right, exit %d' % (pictures, right, r.returncode))
    if yuv not in second(at):
        raise SystemExit('no second reader agrees with HM')
    return yuv, pictures


def two(at):
    run(['dec265', '-q', '-o', at + '.de', at])
    run(['ffmpeg', '-v', 'error', '-y', '-threads', '1', '-i', at, '-fps_mode', 'passthrough', '-f', 'rawvideo', at + '.ff'])
    return [read(at + '.de'), read(at + '.ff')]


def hash_unit(tid, components, prevented):   # a suffix SEI unit with an MD5 for each component (D.2.20, D.3.20)
    body = bytes([132, 1 + 16 * 3, 0]) + b''.join(hashlib.md5(c).digest() for c in components) + b'\x80'
    return bytes([40 << 1, tid + 1]) + prevented(body)


# what of its SPS and PPS, and of what happened in it, each of the port's streams is there for
NEEDS = {
    'tiles': lambda s, p, seen: p.get('tiles_enabled_flag') and p.get('num_tile_columns_minus1') and p.get('loop_filter_across_tiles_enabled_flag', 1),
    'dependent': lambda s, p, seen: p.get('dependent_slice_segments_enabled_flag') and p.get('entropy_coding_sync_enabled_flag'),
    'pcm-lists': lambda s, p, seen: any(x[0] == 'pcm' for x in seen) and s.get('scaling_list_enabled_flag') and p.get('transquant_bypass_enabled_flag')
    and s.get('bit_depth_luma_minus8') == s.get('bit_depth_chroma_minus8'),
    'long-term': lambda s, p, seen: any(x[0] == 'delta_poc_msb_cycle_lt' for x in seen) and any(x[:2] == ('col scaled', True) for x in seen),
    'depths': lambda s, p, seen: s.get('bit_depth_luma_minus8') != s.get('bit_depth_chroma_minus8'),
}


def of_seed(seed):
    """(the seed, how long its stream is, which of NEEDS it meets)"""
    inter = sys.modules['h265_inter_ref']
    _, slices, _, tables = inter.work()
    units, made, sps, pps = inter.random_stream(seed, tables, slices)
    seen = set().union(*(p.seen for p, _, _ in made))
    return seed, sum(map(len, units)), {n for n, need in NEEDS.items() if len(made) > 2 and need(sps, pps, seen)}


def drawn():
    """the ports' streams: (name, the stream with its hashes, its pictures' file as the port has it, bytes a sample, width, height, how)"""
    inter = load('h265_inter_ref', 'scripts', 'refs', 'h265_inter_ref.py')
    _, slices, _, tables = inter.work()
    with multiprocessing.get_context('fork').Pool(max(1, (os.cpu_count() or 2) - 4)) as p:
        found = p.map(of_seed, range(1, 700), chunksize=8)
    for name in NEEDS:   # the shortest of those that are no trifle
        seed = min((size, seed) for seed, size, has in found if name in has and 900 < size < 6000)[1]
        units, made, sps, _ = inter.random_stream(seed, tables, slices)
        out, at = units[:3], 3
        for p, said, states in made:   # each picture's segments, and the hash of what they come to
            out += units[at:at + len(said)] + [hash_unit(0, states[2], lambda b: b)]
            at += len(said)
        wide = max(sps.get('bit_depth_luma_minus8'), sps.get('bit_depth_chroma_minus8')) > 0
        yuv = b''
        for p, _, states in sorted(made, key=lambda m: m[0].poc):
            for c, comp in enumerate(states[2]):
                narrow = wide and sps.get('bit_depth_luma_minus8' if c == 0 else 'bit_depth_chroma_minus8') == 0
                yuv += b''.join(bytes([v, 0]) for v in comp) if narrow else comp
        yield (name, inter.stream_of(out), yuv, wide, sps.get('pic_width_in_luma_samples'), sps.get('pic_height_in_luma_samples'),
               'h265_inter_ref.py %d, with MD5s' % seed)


def main():
    rows = []
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build')) as wd:
        for name, n, size, depth, options, behind in SEEDS:
            pix = 'yuv420p' if depth == 8 else 'yuv420p10le'
            at = lambda x: os.path.join(wd, x)
            run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=%s:r=25%s' % (size, behind), '-frames:v', str(n), '-pix_fmt', pix, '-f', 'rawvideo', at('i.yuv')], check=True)
            run(['x265', '--input', at('i.yuv'), '--input-res', size, '--fps', '25', '--input-depth', str(depth), '-D', str(depth), '--pools', '1', '--frame-threads', '1', '--no-info',
                 *options.split(), '-o', at('x.265')], check=True)
            stream = read(at('x.265'))
            yuv, pictures = judged(wd, stream, two)
            w, h = map(int, size.split('x'))
            rows.append((name, stream, pictures, w, h, digest(yuv, depth > 8), 'x265 ' + options + behind))
        for name, stream, yuv, wide, w, h, how in drawn():
            _, pictures = judged(wd, stream, lambda at: [yuv])
            rows.append((name, stream, pictures, w, h, digest(yuv, wide), how))
    with open(os.path.join(OUT, 'seeds.tsv'), 'w') as f:
        f.write('# tests/h265/seeds: made and judged by scripts/h265-seeds.py (name, pictures, w, h, digest of the samples, how)\n')
        for name, stream, pictures, w, h, d, how in rows:
            with open(os.path.join(OUT, name + '.265'), 'wb') as g:
                g.write(stream)
            f.write('\t'.join(map(str, (name, pictures, w, h, d, how))) + '\n')
            print('%-16s %5d bytes, %d pictures of %dx%d' % (name, len(stream), pictures, w, h))


if __name__ == '__main__':
    main()
