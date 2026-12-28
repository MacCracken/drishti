#!/usr/bin/env python3
"""Compression of drishti's H.264 encoder against x264 and openh264 (0.9.4 intra pictures, 0.9.5 P pictures): the figures
the CHANGELOG and docs/development/state.md give, to be made again.

  scripts/h264-bd.py [--inter] [--jobs N] [--only REGEX] [--verbose] [--prog PATH] [--base PATH]

INTRA (the default). Five clips: pictures of four JVT vectors' decoded output (real footage, from build/h264-vectors, which
`make conformance-h264` fetches) and three of ffmpeg's testsrc2. Each is coded all-intra at a fixed QP of 22, 27, 32 and
37 by drishti (programs/h264-enc.cyr, deciding everything), by x264 (--profile baseline --tune psnr --aq-mode 0 --keyint 1
--ipratio 1, presets medium and veryslow) and by openh264's h264enc (complexity 2, its highest; no adaptive quantisation,
scene or background detection). Bits are the NAL units' but SEI; PSNR is measured on ffmpeg's decode. Printed: the
Bjontegaard difference in bits at equal PSNR, luma's and all three planes', negative where drishti needs fewer.

INTER (--inter). The first INTER_N pictures of four vectors' output as they follow each other (real footage, three of CIF
and one of 960 x 544), and of testsrc2: one IDR picture, then P pictures, every encoder at the same fixed QP for both. x264 --bframes 0 --ref as many
references as drishti holds, --weightp 0, --no-mbtree --scenecut 0; openh264 --iper 0 with one temporal layer.

--prog measures another build of programs/h264-enc.cyr than the tree's; --base one more build beside the others (a change
against what it changes), --alone without x264 and openh264.

It counts bits, so the machine's load does not change it. Needs ffmpeg, x264 and h264enc. `make conformance-h264`'s bd
section measures through these functions too, against openh264 alone.
"""
import argparse
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
WORK = os.path.join(ROOT, 'build', 'h264-bd')
PROG = os.path.join(ROOT, 'build', 'drishti-h264-enc')
QPS = (22, 27, 32, 37)
# name: ( vector, every how many pictures, how many )
CLIPS = {'foreman': ('CI1_FT_B', 40, 6), 'mobile': ('CVWP1_TOSHIBA_E', 15, 6), 'mobile2': ('HCBP2_HHI_A', 40, 6),
         'harbour': ('CVPCMNL2_SVA_C', 1, 2), 'testsrc2': (None, 1, 3)}
OTHERS = ('x264 medium', 'x264 veryslow', 'openh264')
INTER_N = 30
# ( progressive footage, looked at: MV1_BRCM_D, the other long one past CIF, is interlaced )
INTER_CLIPS = {'foreman': 'CI1_FT_B', 'mobile': 'CVWP1_TOSHIBA_E', 'mobile2': 'HCBP2_HHI_A', 'studio': 'alphaconformanceG',
               'testsrc2': None}
ENC_CFG = '''UsageType 0
SourceWidth {w}
SourceHeight {h}
InputFile {src}
OutputFile {out}
MaxFrameRate 25
FramesToBeEncoded {n}
TemporalLayerNum 1
IntraPeriod {period}
RCMode -1
EnableFrameSkip 0
NumLayers 1
LayerCfg layer0.cfg
'''
LAYER_CFG = 'FrameWidth {w}\nFrameHeight {h}\nFrameRateOut 25\nProfileIdc 66\nQP 26\nSliceMode 0\n'


SQUARE = [i * i for i in range(256)] + [(i - 511) ** 2 for i in range(256, 511)]   # of -255 .. 255, as a list index


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, **kw)


def clip(name, inter, work):
    """( path, w, h, pictures ) of a clip, made in the directory `work`."""
    vec, step, n = (INTER_CLIPS[name], 1, INTER_N) if inter else CLIPS[name]
    path = os.path.join(work, name + '.yuv')
    if vec is None:
        r = run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=352x288:rate=30', '-frames:v', str(n), '-pix_fmt',
                 'yuv420p', '-f', 'rawvideo', '-y', path])
        if r.returncode:
            raise RuntimeError('ffmpeg made no testsrc2')
        return path, 352, 288, n
    with open(os.path.join(ROOT, 'tests', 'h264', 'jvt.tsv')) as f:
        row = next(l.rstrip('\n').split('\t') for l in f if l.startswith(vec + '\t'))
    w, h = int(row[6]), int(row[7])
    size = w * h * 3 // 2
    z = os.path.join(ROOT, 'build', 'h264-vectors', vec + '.zip')
    if not os.path.exists(z):
        raise RuntimeError('no %s: make conformance-h264 fetches it' % z)
    with zipfile.ZipFile(z) as zf, zf.open(row[4]) as f, open(path, 'wb') as to:
        for _ in range(n):
            to.write(f.read(size))
            f.read((step - 1) * size)
    if os.path.getsize(path) != n * size:
        raise RuntimeError('%s holds fewer pictures than the clip takes' % vec)
    return path, w, h, n


def point(work, made, enc, qp, inter, prog, decide, refs):
    """One clip ( made: clip( )'s answer ) by one encoder at one QP: ( bits, luma PSNR, PSNR of all three planes ). enc:
    'drishti' or 'base' ( prog, a build of programs/h264-enc.cyr ), 'x264 PRESET', 'openh264'."""
    src, w, h, n = made
    d = tempfile.mkdtemp(dir=work)
    os.makedirs(os.path.join(d, 'build'))
    out = os.path.join(d, 'o.264')
    if enc in ('drishti', 'base'):
        os.symlink(src, os.path.join(d, 'build', 'h264-enc.yuv'))
        with open(os.path.join(d, 'build', 'h264-enc.cfg'), 'w') as f:
            f.write('%d %d %d %d %d 0 1 1 0 0 0 0 %d\n' % (w, h, n, qp, decide, refs))
        run([prog], cwd=d)
        out = os.path.join(d, 'build', 'h264-enc.264')
    elif enc.startswith('x264'):
        run(['x264', '--quiet', '--profile', 'baseline', '--preset', enc.split()[1], '--tune', 'psnr', '--aq-mode', '0',
             '--ipratio', '1', '--qp', str(qp), '--threads', '1', '--input-res', '%dx%d' % (w, h), '--fps', '30', '-o', out]
            + (['--keyint', 'infinite', '--bframes', '0', '--weightp', '0', '--no-mbtree', '--scenecut', '0', '--ref',
                str(refs)] if inter else ['--keyint', '1']) + [src])
    else:
        with open(os.path.join(d, 'enc.cfg'), 'w') as f:
            f.write(ENC_CFG.format(w=w, h=h, src=src, out=out, n=n, period=int(not inter)))
        with open(os.path.join(d, 'layer0.cfg'), 'w') as f:
            f.write(LAYER_CFG.format(w=w, h=h))
        run(['h264enc', 'enc.cfg', '-lqp', '0', str(qp), '-rc', '-1', '-complexity', '2', '-aq', '0', '-scene', '0', '-bgd',
             '0'], cwd=d)
    dec = run(['ffmpeg', '-v', 'error', '-threads', '1', '-i', out, '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-']).stdout
    size, luma = w * h * 3 // 2, w * h
    if len(dec) != n * size:
        raise RuntimeError('%s at QP %d on %s: %d bytes decoded, not %d pictures' % (enc, qp, os.path.basename(src), len(dec), n))
    sq = [0, 0]   # the luma's squared error, the chroma's
    with open(src, 'rb') as f:
        for k in range(n):
            a, b = f.read(size), dec[k * size:(k + 1) * size]
            for c, part in enumerate((slice(0, luma), slice(luma, size))):
                sq[c] += sum(map(SQUARE.__getitem__, map(int.__sub__, a[part], b[part])))
    with open(out, 'rb') as f:
        units = [u for u in re.split(b'\x00\x00\x00?\x01', f.read()) if u]
    bits = 8 * sum(len(u) + 4 for u in units if u[0] & 31 != 6)
    shutil.rmtree(d, ignore_errors=True)

    def db(e, count):
        return 10 * math.log10(65025 * count / max(e, 1))
    return bits, db(sq[0], n * luma), db(sq[0] + sq[1], n * size)


def area(xs, ys, lo, hi):
    """The integral from lo to hi of the cubic through the four points ( xs, ys ), by Newton's divided differences."""
    c = list(ys)
    for j in range(1, 4):
        for i in range(3, j - 1, -1):
            c[i] = (c[i] - c[i - 1]) / (xs[i] - xs[i - j])
    poly = [0.0] * 4   # its coefficients, the constant first
    for k in range(3, -1, -1):   # p = p * ( x - xs[ k ] ) + c[ k ]
        poly = [c[k] - xs[k] * poly[0]] + [poly[i - 1] - xs[k] * poly[i] for i in range(1, 4)]
    return sum(a * (hi ** (i + 1) - lo ** (i + 1)) / (i + 1) for i, a in enumerate(poly))


def bd_rate(a, b, k):
    """b's bits against a's at equal PSNR ( column k ), percent: the cubic through log bits over PSNR of each ( four points,
    so it goes through them ), integrated over the PSNRs both reach."""
    pa, pb = [r[k] for r in a], [r[k] for r in b]
    lo, hi = max(min(pa), min(pb)), min(max(pa), max(pb))
    gap = area(pb, [math.log(r[0]) for r in b], lo, hi) - area(pa, [math.log(r[0]) for r in a], lo, hi)
    return (math.exp(gap / (hi - lo)) - 1) * 100


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--only', default='')
    ap.add_argument('--verbose', action='store_true')
    ap.add_argument('--inter', action='store_true')
    ap.add_argument('--prog')
    ap.add_argument('--base')
    ap.add_argument('--alone', action='store_true')
    ap.add_argument('--decide', type=int, help='H264ENC_DECIDE_* (default: everything)')
    ap.add_argument('--refs', type=int, default=1, help="reference pictures, drishti's and x264's (openh264 uses one)")
    opt = ap.parse_args()
    decide = opt.decide if opt.decide is not None else 255 if opt.inter else 7
    clips = INTER_CLIPS if opt.inter else CLIPS
    names = [c for c in clips if re.search(opt.only, c)]
    if not names:
        raise SystemExit('h264-bd: --only %s matches no clip (there are %s)' % (opt.only, ', '.join(clips)))
    others = OTHERS if opt.base is None else ('base',) if opt.alone else ('base',) + OTHERS
    for t in ('ffmpeg', 'x264', 'h264enc'):
        if shutil.which(t) is None:
            raise SystemExit('no ' + t)
    work = os.path.join(WORK, str(os.getpid()))
    os.makedirs(work, exist_ok=True)
    prog = {'drishti': os.path.abspath(opt.prog or PROG), 'base': opt.base and os.path.abspath(opt.base)}
    if not opt.prog:
        b = subprocess.run(['cyrius', 'build', 'programs/h264-enc.cyr', PROG], cwd=ROOT, capture_output=True, text=True)
        if b.returncode:
            raise SystemExit('the encode driver does not build\n' + b.stdout[-1500:] + b.stderr[-1500:])
    made = {c: clip(c, opt.inter, work) for c in names}
    keys = [(c, e, q) for c in names for e in ('drishti',) + others for q in QPS]
    with ProcessPoolExecutor(opt.jobs) as ex:
        res = dict(zip(keys, [f.result() for f in [
            ex.submit(point, work, made[c], e, q, opt.inter, prog.get(e), decide, opt.refs) for c, e, q in keys]]))
    if opt.verbose:
        for key, r in res.items():
            print('%-10s %-14s QP %d: %9d bits, luma %.2f dB, all %.2f dB' % (key + r))
    total = {e: [] for e in others}
    for c in names:
        mine = [res[(c, 'drishti', q)] for q in QPS]
        line = '%-10s' % c
        for e in others:
            v = [bd_rate([res[(c, e, q)] for q in QPS], mine, k) for k in (1, 2)]
            total[e].append(v)
            line += '  %s %+.2f%% (all planes %+.2f%%)' % (e, *v)
        print(line)
    print('%-10s' % 'mean' + ''.join('  %s %+.2f%% (all planes %+.2f%%)' % (
        e, *(sum(x) / len(x) for x in zip(*total[e]))) for e in others))
    shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
