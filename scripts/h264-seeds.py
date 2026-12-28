#!/usr/bin/env python3
"""Make tests/h264/seeds/: small real H.264 streams, the seeds of tests/h264_corpus.fcyr (0.9.3).

Usage: scripts/h264-seeds.py [OUTDIR]     (default tests/h264/seeds)

Between them they use most of the decoder's tools: CAVLC and CABAC, I, P and B slices, several references with list
modification and memory management, long-term references, explicit and implicit weights, both direct modes, I_PCM,
several slices, constrained intra prediction, cropping, the 8x8 transform and scaling matrices. x264 and openh264 encode
ffmpeg's testsrc2; three more are crafted by scripts/refs/h264_cabac_enc_ref.py (tools neither encoder uses).

A seed is written only when two decoders drishti had no hand in agree on it byte for byte: ffmpeg (one thread), and
openh264 or, for B pictures, GStreamer's Vulkan decoder (which decodes nothing under about 64 samples a side). Beside
each NAME.264, its line in seeds.tsv: name, pictures, width, height, the digest of the agreed YUV (the suites': d = ( 31
d + byte + index ) mod 2^31) and how it was made. The harness holds every clean seed to that digest.
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'tests', 'h264', 'seeds')
H = '--profile high --keyint 60 '
M = '--profile main --keyint 60 '
B = '--profile baseline --keyint 60 '
# name, encoder, pictures, width, height, options, the second judge (o openh264, v Vulkan)
SEEDS = [
    ('cavlc-i', 'x264', 2, 48, 32, '--profile baseline --keyint 1 --qp 30', 'o'),
    ('cavlc-p-slices', 'x264', 5, 64, 48, B + '--qp 30 --ref 3 --partitions all --slices 2 --constrained-intra', 'o'),
    ('cavlc-p-ltr', 'openh264', 8, 64, 48, '-iper 60 -rc -1 -lqp 0 32 -ltr 1 -ltrnum 2 -ltrper 2', 'o'),
    ('cavlc-p-layers', 'openh264', 9, 64, 48, '-iper 60 -rc -1 -lqp 0 32 cfg:TemporalLayerNum=3 cfg:NumRefFrame=3', 'o'),
    ('cabac-p-weighted', 'x264', 6, 64, 48, M + '--bframes 0 --qp 30 --weightp 2 src:fade=t=out:st=0.04:d=0.2', 'o'),
    ('cabac-b-pyramid', 'x264', 7, 80, 64, M + '--qp 33 --bframes 3 --b-adapt 0 --b-pyramid normal --direct temporal '
     '--ref 3 --weightp 0', 'v'),
    ('cavlc-b-spatial', 'x264', 5, 80, 64, M + '--no-cabac --qp 33 --bframes 2 --b-adapt 0 --direct spatial --weightp 0',
     'v'),
    ('high-cabac-b-cqm', 'x264', 5, 80, 64, H + '--qp 33 --bframes 2 --b-adapt 0 --cqm jvt --partitions all --weightp 0',
     'v'),
    ('high-cavlc-p-crop', 'x264', 4, 50, 34, H + '--no-cabac --qp 30 --bframes 0 --cqm jvt --partitions all', 'o'),
    ('high-cabac-i', 'x264', 2, 48, 32, '--profile high --keyint 1 --qp 28', 'o'),
    # 0.9.8: I_PCM macroblocks between others in I and P slices, 1s among x264's alignment bits; and 8x8 blocks whose
    # last level is the 64th (tests/h264_cabac.tcyr decodes these two)
    ('cabac-pcm', 'x264', 3, 32, 32, M + '--bframes 0 --crf 4 --tune psnr --threads 1 '
     'src:noise=alls=20:allf=t:all_seed=5', 'o'),
    ('high-cabac-i-noise', 'x264', 2, 48, 32, '--profile high --partitions all --8x8dct --keyint 1 --qp 24 --no-deblock '
     '--threads 1 src:noise=alls=12:allf=t:all_seed=5', 'o'),
]
CRAFTED = [('craft-a', 'o'), ('craft-b-w1', 'v'), ('craft-b-lt', 'v')]   # I_PCM; explicit B weights; mmco 3 / 4


def run(cmd, cwd=None):
    return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=300, cwd=cwd)


def without_sei(d):
    """The stream with its SEI units dropped (x264 signs its streams in one) and 3-byte start codes."""
    at = [(m.start(), m.end()) for m in re.finditer(b'\x00\x00\x01', d)]
    out = b''
    for k, (_, b) in enumerate(at):
        e = at[k + 1][0] if k + 1 < len(at) else len(d)
        if d[b] & 31 != 6:
            out += b'\x00\x00\x01' + d[b:e].rstrip(b'\x00')
    return out


def judge(path, second, wd):
    """The YUV both decoders give, or None."""
    a, b = os.path.join(wd, 'a.yuv'), os.path.join(wd, 'b.yuv')
    for f in (a, b):
        if os.path.exists(f):
            os.remove(f)
    run(['ffmpeg', '-v', 'error', '-threads', '1', '-y', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'yuv420p', a])
    if second == 'o':
        run(['h264dec', path, b], cwd=wd)
    else:
        run(['gst-launch-1.0', '-q', 'filesrc', 'location=' + path, '!', 'h264parse', '!', 'vulkanh264dec', '!',
             'vulkandownload', '!', 'videoconvert', '!', 'video/x-raw,format=I420', '!', 'filesink', 'location=' + b])
    if not (os.path.exists(a) and os.path.exists(b)):
        return None
    ya, yb = open(a, 'rb').read(), open(b, 'rb').read()
    return ya if ya and ya == yb else None


def main():
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    import importlib.util
    spec = importlib.util.spec_from_file_location('conf', os.path.join(ROOT, 'scripts', 'conformance-h264.py'))
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    os.makedirs(OUT, exist_ok=True)
    rows, bad = [], 0
    with tempfile.TemporaryDirectory() as wd:
        made = []
        for name, enc, n, w, h, opts, second in SEEDS:
            p = os.path.join(wd, name + '.264')
            err = conf.encode(wd, enc, n, w, h, opts, p)
            if err:
                print(name, 'NOT MADE:', err)
                bad += 1
                continue
            made.append((name, p, w, h, second, '%s %s' % (enc, opts)))
        craft = os.path.join(wd, 'craft')
        os.makedirs(craft)
        run([sys.executable, os.path.join(ROOT, 'scripts', 'refs', 'h264_cabac_enc_ref.py'), craft,
             '--only', ','.join(n for n, _ in CRAFTED)])
        for name, second in CRAFTED:
            made.append((name, os.path.join(craft, name + '.264'), 0, 0, second, 'h264_cabac_enc_ref.py ' + name))
        for name, p, w, h, second, how in made:
            d = without_sei(open(p, 'rb').read())
            q = os.path.join(wd, 'judged.264')
            open(q, 'wb').write(d)
            y = judge(q, second, wd)
            if y is None:
                print(name, 'NOT KEPT: the two decoders disagree, or one wrote nothing')
                bad += 1
                continue
            if w == 0:
                r = run(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', q])
                w, h = [int(x) for x in r.stdout.decode().strip().split(',')[:2]]
            g = 0
            for i, x in enumerate(y):
                g = (g * 31 + x + i) % 2147483648
            open(os.path.join(OUT, name + '.264'), 'wb').write(d)
            rows.append('\t'.join([name, str(len(y) // (w * h * 3 // 2)), str(w), str(h), str(g), how]))
            print(name, len(d), 'bytes,', rows[-1].split('\t')[1], 'pictures')
    with open(os.path.join(OUT, 'seeds.tsv'), 'w') as f:
        f.write('# tests/h264/seeds: made and judged by scripts/h264-seeds.py (name, pictures, w, h, YUV digest, how)\n')
        f.write('\n'.join(rows) + '\n')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
