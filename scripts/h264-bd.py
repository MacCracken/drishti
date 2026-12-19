#!/usr/bin/env python3
"""Intra compression of drishti's H.264 encoder against x264 and openh264 (0.9.4): the figures the CHANGELOG and
docs/development/state.md give, to be made again.

  scripts/h264-bd.py [--jobs N] [--only REGEX] [--verbose]

Five clips: pictures of four JVT vectors' decoded output (real footage, from build/h264-vectors, which
`make conformance-h264` fetches) and three of ffmpeg's testsrc2. Each is coded all-intra at a fixed QP of 22, 27, 32 and
37 by drishti (programs/h264-enc.cyr, deciding everything), by x264 (--profile baseline --tune psnr --aq-mode 0 --keyint 1
--ipratio 1, presets medium and veryslow) and by openh264's h264enc (complexity 2, its highest; no adaptive quantisation,
scene or background detection). Bits are the NAL units' but SEI; PSNR is measured on ffmpeg's decode. Printed: the
Bjontegaard difference in bits at equal PSNR, luma's and all three planes', negative where drishti needs fewer.

It counts bits, so the machine's load does not change it. Needs numpy, ffmpeg, x264 and h264enc.
"""
import argparse
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
WORK = os.path.join(ROOT, 'build', 'h264-bd')
PROG = os.path.join(ROOT, 'build', 'drishti-h264-enc')
QPS = (22, 27, 32, 37)
# name: ( vector, every how many pictures, how many )
CLIPS = {'foreman': ('CI1_FT_B', 40, 6), 'mobile': ('CVWP1_TOSHIBA_E', 15, 6), 'mobile2': ('HCBP2_HHI_A', 40, 6),
         'harbour': ('CVPCMNL2_SVA_C', 1, 2), 'testsrc2': (None, 1, 3)}
OTHERS = ('x264 medium', 'x264 veryslow', 'openh264')
ENC_CFG = '''UsageType 0
SourceWidth {w}
SourceHeight {h}
InputFile {src}
OutputFile {out}
MaxFrameRate 25
FramesToBeEncoded {n}
TemporalLayerNum 1
IntraPeriod 1
RCMode -1
EnableFrameSkip 0
NumLayers 1
LayerCfg layer0.cfg
'''
LAYER_CFG = 'FrameWidth {w}\nFrameHeight {h}\nFrameRateOut 25\nProfileIdc 66\nQP 26\nSliceMode 0\n'


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, **kw)


def clip(name):
    """( path, w, h, pictures ) of a clip, made in the work directory."""
    vec, step, n = CLIPS[name]
    path = os.path.join(WORK, name + '.yuv')
    if vec is None:
        r = run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=352x288:rate=30', '-frames:v', str(n), '-pix_fmt',
                 'yuv420p', '-f', 'rawvideo', '-y', path])
        if r.returncode:
            raise SystemExit('ffmpeg made no testsrc2')
        return path, 352, 288, n
    with open(os.path.join(ROOT, 'tests', 'h264', 'jvt.tsv')) as f:
        row = next(l.rstrip('\n').split('\t') for l in f if l.startswith(vec + '\t'))
    w, h = int(row[6]), int(row[7])
    size = w * h * 3 // 2
    z = os.path.join(ROOT, 'build', 'h264-vectors', vec + '.zip')
    if not os.path.exists(z):
        raise SystemExit('no %s: make conformance-h264 fetches it' % z)
    with zipfile.ZipFile(z) as zf:
        d = zf.read(row[4])
    with open(path, 'wb') as f:
        for k in range(n):
            f.write(d[k * step * size:(k * step + 1) * size])
    if os.path.getsize(path) != n * size:
        raise SystemExit('%s holds fewer pictures than the clip takes' % vec)
    return path, w, h, n


def one(job):
    name, (src, w, h, n), enc, qp = job
    d = os.path.join(WORK, '%s-%s-%d' % (name, enc.replace(' ', '-'), qp))
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, 'build'))
    out = os.path.join(d, 'o.264')
    if enc == 'drishti':
        os.symlink(src, os.path.join(d, 'build', 'h264-enc.yuv'))
        with open(os.path.join(d, 'build', 'h264-enc.cfg'), 'w') as f:
            f.write('%d %d %d %d 7\n' % (w, h, n, qp))
        run([PROG], cwd=d)
        out = os.path.join(d, 'build', 'h264-enc.264')
    elif enc.startswith('x264'):
        run(['x264', '--quiet', '--profile', 'baseline', '--preset', enc.split()[1], '--tune', 'psnr', '--aq-mode', '0',
             '--keyint', '1', '--ipratio', '1', '--qp', str(qp), '--threads', '1', '--input-res', '%dx%d' % (w, h), '--fps',
             '30', '-o', out, src])
    else:
        with open(os.path.join(d, 'enc.cfg'), 'w') as f:
            f.write(ENC_CFG.format(w=w, h=h, src=src, out=out, n=n))
        with open(os.path.join(d, 'layer0.cfg'), 'w') as f:
            f.write(LAYER_CFG.format(w=w, h=h))
        run(['h264enc', 'enc.cfg', '-lqp', '0', str(qp), '-rc', '-1', '-complexity', '2', '-aq', '0', '-scene', '0', '-bgd',
             '0'], cwd=d)
    dec = run(['ffmpeg', '-v', 'error', '-threads', '1', '-i', out, '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-']).stdout
    size = w * h * 3 // 2
    if len(dec) != n * size:
        raise SystemExit('%s at QP %d on %s: %d bytes decoded, not %d pictures' % (enc, qp, name, len(dec), n))
    with open(src, 'rb') as f:
        a = np.frombuffer(f.read(), np.uint8).astype(np.int64).reshape(n, size)
    sq = (a - np.frombuffer(dec, np.uint8).astype(np.int64).reshape(n, size)) ** 2
    with open(out, 'rb') as f:
        units = [u for u in re.split(b'\x00\x00\x00?\x01', f.read()) if u]
    bits = 8 * sum(len(u) + 4 for u in units if u[0] & 31 != 6)
    shutil.rmtree(d, ignore_errors=True)

    def db(s, c):
        return 10 * math.log10(65025 * c / max(int(s), 1))
    return bits, db(sq[:, :w * h].sum(), n * w * h), db(sq.sum(), n * size)


def bd_rate(a, b, k):
    """b's bits against a's at equal PSNR ( column k ), percent: a cubic through log bits over PSNR, integrated."""
    pa, pb = [r[k] for r in a], [r[k] for r in b]
    lo, hi = max(min(pa), min(pb)), min(max(pa), max(pb))
    ia, ib = (np.polyint(np.polyfit(p, [math.log(r[0]) for r in c], 3)) for p, c in ((pa, a), (pb, b)))
    gap = (np.polyval(ib, hi) - np.polyval(ib, lo)) - (np.polyval(ia, hi) - np.polyval(ia, lo))
    return (math.exp(gap / (hi - lo)) - 1) * 100


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--only', default='')
    ap.add_argument('--verbose', action='store_true')
    opt = ap.parse_args()
    for t in ('ffmpeg', 'x264', 'h264enc'):
        if shutil.which(t) is None:
            raise SystemExit('no ' + t)
    os.makedirs(WORK, exist_ok=True)
    b = subprocess.run(['cyrius', 'build', 'programs/h264-enc.cyr', PROG], cwd=ROOT, capture_output=True, text=True)
    if b.returncode:
        raise SystemExit('the encode driver does not build\n' + b.stdout[-1500:] + b.stderr[-1500:])
    names = [c for c in CLIPS if re.search(opt.only, c)]
    made = {c: clip(c) for c in names}
    jobs = [(c, made[c], e, q) for c in names for e in ('drishti',) + OTHERS for q in QPS]
    with ThreadPoolExecutor(opt.jobs) as ex:
        res = dict(zip(((j[0], j[2], j[3]) for j in jobs), ex.map(one, jobs)))
    if opt.verbose:
        for key, r in res.items():
            print('%-10s %-14s QP %d: %9d bits, luma %.2f dB, all %.2f dB' % (key + r))
    total = {e: [] for e in OTHERS}
    for c in names:
        mine = [res[(c, 'drishti', q)] for q in QPS]
        line = '%-10s' % c
        for e in OTHERS:
            v = [bd_rate([res[(c, e, q)] for q in QPS], mine, k) for k in (1, 2)]
            total[e].append(v)
            line += '  %s %+.2f%% (all planes %+.2f%%)' % (e, *v)
        print(line)
    print('%-10s' % 'mean' + ''.join('  %s %+.2f%% (all planes %+.2f%%)' % (e, *np.mean(total[e], axis=0)) for e in OTHERS))
    for c in names:
        os.remove(made[c][0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
