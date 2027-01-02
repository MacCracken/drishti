#!/usr/bin/env python3
"""Compression of drishti's VP8 and VP9 encoders against libvpx's vpxenc (0.11.8): the figures that the README, the CHANGELOG and docs/benchmarks.md give, to be made
again, and the bar that `make conformance-vp8` and `make conformance-vp9` hold them to (section bd).

  scripts/vpx-bd.py vp8|vp9 [--only REGEX] [--jobs N] [--prog PATH] [--set "look=0"] [--pins] [--vpxenc PATH]

Eight clips of 60 pictures: real footage, out of the output of two of the JVT's H.264 streams and five of the JCT-VC's H.265 streams (`make conformance-h264` and `make
conformance-h265` fetch them; here they are pictures and no more), and one that is five pieces of these in a row. Each is coded at four targets by drishti (programs/vp8-enc.cyr,
vp9-enc.cyr: VBR, told how many pictures there are, every decision, VP9 looking ahead by groups of eight) and by vpxenc at the same four: --good --cpu-used=0, two passes, a lag of 25
with altref pictures, VBR, --tune=psnr. The targets are what one pass of vpxenc took at a fixed quantizer: 14, 24, 36 and 50 for VP8, 20, 30, 42 and 54 for VP9.

Bits are the frames' bytes in the file; PSNR is luma's, of the squared error over all of the clip, measured on ffmpeg's decode, of both. Printed: the Bjontegaard difference in
bits at equal PSNR, negative where drishti needs fewer.

vpxenc's numbers are pinned (VPXENC), for it takes a minute and a half a point in plain C; one point of each clip is made again and held to them. --pins makes all of them, and
prints both tables. It counts bits, so the machine's load changes nothing. Needs ffmpeg and ref/libvpx-c/vpxenc (scripts/refs/vpx_ref.py build).
"""
import argparse
import hashlib
import importlib.util
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
_spec = importlib.util.spec_from_file_location('conflib', os.path.join(ROOT, 'scripts', 'conflib.py'))
conflib = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(conflib)
WORK = os.path.join(ROOT, 'build', 'vpx-bd')
ENCODER = os.path.join(ROOT, 'ref', 'libvpx-c', 'vpxenc')
FRAMES = 60
H264 = os.path.join(ROOT, 'build', 'h264-vectors')
H265 = os.path.join(ROOT, 'build', 'h265-streams')
# name: where it comes from, its size, the SHA-256 of its 60 pictures
CLIPS = {
    'foreman': ('CI1_FT_B', 352, 288, 'c407c570f27afe8937854d60c1a55e62f4c3d4802488e0494f6c5b3a568f19cd'), 'calendar': ('HCBP2_HHI_A', 352, 288, 'bbb57dccaaeeb1498a0c66158d50b89f1221e4b969d21ae03cea681f832bf89d'), 'horses': ('RPLM_A_qualcomm_4', 416, 240, '689b7d13949888ddc087739cfddccffc278ace90aa69c2307fed82dac9978120'),
    'bubbles': ('HRD_A_Fujitsu_3', 416, 240, '819f9d7b642383deb70a54b57d7eb37344264a6f9d096b54c0d11041408a61a3'), 'basket': ('OPFLAG_A_Qualcomm_1', 416, 240, 'd68cb972d9a6715e0ab5d5879e0a0623f3c989d3d5391495c6a223f4952ecd19'), 'square': ('SAO_A_MediaTek_4', 416, 240, '300662586f7bbf1af8ce0587c2bdb52b05882f3c7196f3778b0f894fa13bb099'),
    'fade': ('WP_A_Toshiba_3', 416, 240, '18f87fd9fdda3d26f33a420f9115c16a2697e2e496f8693cb39155cc275b1cb2'), 'cuts': ((), 416, 240, 'cd33c0568ac3cc0e67082298205588f7d3ee64165f61810feaf1fd29e2c761bd')}
CUTS = (('horses', 0, 13), ('square', 5, 9), ('basket', 10, 17), ('bubbles', 20, 11), ('fade', 0, 10))     # ( clip, its first picture, how many )
SETS = {'vp8': '', 'vp9': 'look=8'}
AGAIN = 1                 # the point that vpxenc makes again
# THE BAR (set for 0.11.8): over the clips no more bits than vpxenc on average, and no clip more than a quarter more
MEAN, WORST = 0.0, 25.0
SLACK = 1.0               # a clip that needs more than it did by more than that has got worse; fewer: better, and the pin is to move
# by codec and clip: the four targets, in kilobits a second, and what vpxenc 1.17.0 makes of them: ( bytes, PSNR )
VPXENC = {
    'vp8': {
        'foreman': [(532, 129948, 40.375), (402, 98265, 38.354), (251, 64812, 36.611), (121, 34418, 34.212)],
        'calendar': [(1730, 363532, 38.777), (1173, 243576, 36.573), (658, 141464, 33.626), (283, 65294, 29.409)],
        'horses': [(1347, 328545, 41.348), (947, 232071, 39.241), (543, 132569, 36.144), (261, 64342, 32.292)],
        'bubbles': [(1109, 261069, 39.816), (798, 188567, 37.958), (471, 112317, 35.174), (219, 52616, 31.604)],
        'basket': [(593, 140562, 42.607), (411, 99895, 39.877), (234, 59991, 37.159), (109, 27490, 33.471)],
        'square': [(1358, 316977, 40.131), (905, 207864, 37.75), (464, 108590, 34.901), (172, 42114, 31.135)],
        'fade': [(190, 45530, 46.563), (139, 35018, 45.016), (93, 25900, 42.648), (53, 15767, 39.602)],
        'cuts': [(1064, 246958, 41.368), (762, 181264, 39.471), (446, 107206, 36.478), (209, 51119, 32.052)],
    },
    'vp9': {
        'foreman': [(493, 118932, 40.92), (311, 73723, 38.332), (129, 32356, 34.66), (53, 14407, 30.72)],
        'calendar': [(1464, 322251, 39.738), (780, 179966, 36.104), (323, 78269, 31.554), (121, 29750, 26.711)],
        'horses': [(1126, 281272, 42.977), (652, 162708, 39.596), (293, 73267, 34.663), (126, 31694, 29.668)],
        'bubbles': [(818, 205873, 41.287), (524, 130671, 37.868), (249, 61379, 32.949), (94, 24443, 29.326)],
        'basket': [(498, 125119, 44.818), (285, 71583, 41.301), (123, 30762, 35.655), (51, 14159, 31.6)],
        'square': [(921, 209277, 42.664), (472, 111294, 38.943), (171, 39491, 33.024), (70, 17300, 29.058)],
        'fade': [(117, 20999, 46.622), (71, 13459, 43.68), (36, 7484, 39.135), (18, 4736, 38.046)],
        'cuts': [(849, 210729, 43.082), (510, 125684, 39.619), (238, 58217, 34.454), (101, 25458, 29.574)],
    },
}
# and what drishti needs beside that, in percent
PINS = {
    'vp8': {'foreman': -23.69, 'calendar': 21.05, 'horses': -8.25, 'bubbles': -2.97, 'basket': -9.12, 'square': 15.47, 'fade': -9.84, 'cuts': 8.93},
    'vp9': {'foreman': -13.43, 'calendar': -12.83, 'horses': -11.73, 'bubbles': -8.53, 'basket': -13.42, 'square': -11.49, 'fade': -14.35, 'cuts': -0.23},
}


class Missing(Exception):
    """a clip whose stream is not there"""


def footage(name):
    """the 60 pictures of a clip, 4:2:0 in 8 bits, each plane by rows"""
    source, w, h, digest = CLIPS[name]
    size = w * h * 3 // 2
    if not source:
        data = b''.join(footage(x)[a * size:(a + n) * size] for x, a, n in CUTS)
    elif os.path.exists(os.path.join(H264, source + '.zip')):
        with zipfile.ZipFile(os.path.join(H264, source + '.zip')) as z:
            with z.open(next(x for x in z.namelist() if x.lower().endswith('.yuv'))) as f:
                data = f.read(FRAMES * size)
    elif os.path.exists(os.path.join(H265, source + '.265')):
        data = subprocess.run(['ffmpeg', '-v', 'error', '-i', os.path.join(H265, source + '.265'), '-frames:v', str(FRAMES), '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'],
                              stdin=subprocess.DEVNULL, capture_output=True).stdout
    else:
        raise Missing('no %s (`make conformance-h264` and `make conformance-h265` fetch them)' % source)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('%s is another clip: %d bytes, SHA-256 %s' % (name, len(data), hashlib.sha256(data).hexdigest()))
    return data


def measure(path, yuv, w, h):
    """( the bytes of the frames in the IVF file at path, luma's PSNR of what ffmpeg makes of them )"""
    with open(path, 'rb') as f:
        data = f.read()
    at, total, size = 32, 0, w * h * 3 // 2
    while at < len(data):
        n = int.from_bytes(data[at:at + 4], 'little')
        at, total = at + 12 + n, total + n
    got = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-fps_mode', 'passthrough', '-'], stdin=subprocess.DEVNULL, capture_output=True).stdout
    if len(got) != len(yuv):
        raise ValueError('ffmpeg makes %d bytes of pictures, not %d' % (len(got), len(yuv)))
    square = [x * x for x in range(256)]
    far = sum(square[abs(a - b)] for k in range(0, len(yuv), size) for a, b in zip(yuv[k:k + w * h], got[k:k + w * h]))
    return total, 10 * math.log10(65025 * w * h * (len(yuv) // size) / max(far, 1))


def asked(codec, name, rate, wd):
    """how vpxenc is called for one point, its clip being in wd. rate: kilobits a second, or below 0 a quantizer, 0 to 63, in one pass"""
    _, w, h, _ = CLIPS[name]
    src, out = os.path.join(wd, 'in.yuv'), os.path.join(wd, 'out.ivf')
    with open(src, 'wb') as f:
        f.write(footage(name))
    how = ['--passes=2', '--lag-in-frames=25', '--auto-alt-ref=1', '--min-q=0', '--max-q=63', '--target-bitrate=%d' % rate, '--fpf=' + os.path.join(wd, 'fpf')]
    if rate < 0:
        how = ['--passes=1', '--lag-in-frames=0', '--auto-alt-ref=0', '--min-q=%d' % -rate, '--max-q=%d' % -rate, '--target-bitrate=100000']
    how += ['--aq-mode=0', '--tile-columns=0', '--frame-parallel=0'] if codec == 'vp9' else []
    return [ENCODER, '-y', '--codec=' + codec, '--good', '--cpu-used=0', '--end-usage=vbr', '--kf-max-dist=9999', '--drop-frame=0', '--tune=psnr', '--threads=1', '-w', str(w), '-h', str(h),
            '--i420', '--fps=30/1', '--ivf'] + how + ['-o', out, src]


def vpxenc(codec, name, rate, wd):
    """one point of vpxenc's"""
    how = asked(codec, name, rate, wd)
    r = subprocess.run(how, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if r.returncode:
        raise ValueError('vpxenc: ' + r.stderr.strip()[-300:])
    return measure(how[-2], footage(name), *CLIPS[name][1:3])


def told(codec, name, rate, wd, sets):
    """one point of drishti's: its driver's clip and settings into wd; the path of its files, up to the dot"""
    _, w, h, _ = CLIPS[name]
    os.makedirs(os.path.join(wd, 'build'))
    at = os.path.join(wd, 'build', codec + '-enc')
    with open(at + '.yuv', 'wb') as f:
        f.write(footage(name))
    with open(at + '.cfg', 'w') as f:
        f.write('w=%d h=%d frames=%d bps=%d told=1 %s\n' % (w, h, FRAMES, 1000 * rate, sets))
    return at


def drishti(codec, name, rate, wd, prog, sets):
    """one point of drishti's"""
    at = told(codec, name, rate, wd, sets)
    r = subprocess.run([prog], cwd=wd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if r.returncode:
        raise ValueError('the encoder ended with exit %d: %s' % (r.returncode, r.stdout[-200:]))
    return measure(at + '.ivf', footage(name), *CLIPS[name][1:3])


def point(codec, name, i, wd, prog, sets=None):
    """point i of a clip: ( bytes, PSNR ) of drishti's, vpxenc's being held to its pins where it is AGAIN; or ValueError, Missing"""
    rate, size, db = VPXENC[codec][name][i]
    if i == AGAIN:
        got = vpxenc(codec, name, rate, wd)
        if got[0] != size or abs(got[1] - db) > 0.001:
            raise ValueError('cannot judge: vpxenc makes %d bytes and %.3f dB of it, and not %d and %.3f' % (*got, size, db))
    return drishti(codec, name, rate, wd, prog, SETS[codec] if sets is None else sets)


def against(codec, name, points):
    """the bits that drishti needs beside vpxenc's at equal PSNR, in percent; or ValueError"""
    theirs = [x[1:] for x in VPXENC[codec][name]]
    for c in (points, theirs):
        if any(a[0] <= b[0] or a[1] <= b[1] for a, b in zip(c, c[1:])):
            raise ValueError('cannot judge: %s: bits and PSNR do not fall together: %s' % (name, c))
    if min(points[0][1], theirs[0][1]) - max(points[-1][1], theirs[-1][1]) < 5:
        raise ValueError('cannot judge: %s: the curves share too little' % name)
    return conflib.bd_rate(theirs, points, 1)


def held(codec, points):
    """points: of each clip its four; ( whether the bar is held and no clip has got worse, or better without its pin; what there is to say )"""
    if set(points) != set(CLIPS) or any(len(x) != 4 for x in points.values()):
        return False, 'not all of them were measured'
    try:
        got = {name: against(codec, name, points[name]) for name in CLIPS}
    except ValueError as x:
        return False, str(x)
    mean = sum(got.values()) / len(got)
    bad = ['on average %+.2f%%, and %+.0f%% are the most' % (mean, MEAN)] * (mean > MEAN)
    bad += ['%s needs %+.1f%%, and %+.0f%% are the most' % (x, v, WORST) for x, v in got.items() if v > WORST]
    for x, v in got.items():
        pin = PINS[codec][x]
        if abs(v - pin) > SLACK:
            bad.append('%s was %+.2f%%%s' % (x, pin, '' if v > pin else ': better, so move the pin'))
    return not bad, '%+.2f%% bits against vpxenc: %s%s' % (mean, ', '.join('%s %+.1f' % x for x in got.items()), ''.join('; ' + x for x in bad))


def built(codec, prog):
    """the encoder's driver, made anew: a build that says it is done and writes nothing must not leave the last one's"""
    if os.path.exists(prog):
        os.remove(prog)
    b = subprocess.run(['cyrius', 'build', 'programs/%s-enc.cyr' % codec, prog], cwd=ROOT, capture_output=True, text=True)
    if b.returncode or not os.path.exists(prog):
        raise SystemExit('vpx-bd: the driver does not build\n' + b.stdout[-2000:] + b.stderr[-2000:])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('codec', choices=('vp8', 'vp9'))
    ap.add_argument('--only', default='')
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--prog')
    ap.add_argument('--set', help="the driver's settings (default: %s)" % SETS)
    ap.add_argument('--pins', action='store_true')
    ap.add_argument('--vpxenc', help='another build of it: the same version makes the same bytes, with its assembler in a fifth of the time')
    opt = ap.parse_args()
    global ENCODER
    ENCODER = opt.vpxenc or ENCODER
    names = [x for x in CLIPS if re.search(opt.only, x)]
    if not names:
        raise SystemExit('vpx-bd: --only %s matches no clip (there are %s)' % (opt.only, ', '.join(CLIPS)))
    prog = os.path.abspath(opt.prog or os.path.join(ROOT, 'build', 'drishti-%s-enc' % opt.codec))
    if opt.prog is None:
        built(opt.codec, prog)
    os.makedirs(WORK, exist_ok=True)
    work = tempfile.mkdtemp(dir=WORK)

    def one(how, name, i, rate):
        wd = tempfile.mkdtemp(dir=work)
        try:
            return vpxenc(opt.codec, name, rate, wd) if how == 'vpxenc' else drishti(opt.codec, name, rate, wd, prog, SETS[opt.codec] if opt.set is None else opt.set)
        finally:
            shutil.rmtree(wd)
    try:
        with ThreadPoolExecutor(opt.jobs) as ex:
            if opt.pins:
                fixed = {(x, i): ex.submit(one, 'vpxenc', x, i, -q) for x in names for i, q in enumerate({'vp8': (14, 24, 36, 50), 'vp9': (20, 30, 42, 54)}[opt.codec])}
                rates = {k: max(1, round(v.result()[0] * 8 * 30 / FRAMES / 1000)) for k, v in fixed.items()}
                made = {k: ex.submit(one, 'vpxenc', *k, r) for k, r in rates.items()}
                VPXENC[opt.codec] = {x: [(rates[x, i], made[x, i].result()[0], round(made[x, i].result()[1], 3)) for i in range(4)] for x in names}
                for x in names:
                    print("        '%s': [%s]," % (x, ', '.join(map(str, VPXENC[opt.codec][x]))))
            runs = {(x, i): ex.submit(one, 'drishti', x, i, VPXENC[opt.codec][x][i][0]) for x in names for i in range(4)}
            got = {x: against(opt.codec, x, [runs[x, i].result() for i in range(4)]) for x in names}
    finally:
        shutil.rmtree(work)
    print("    '%s': {%s}" % (opt.codec, ', '.join("'%s': %.2f" % x for x in got.items())) if opt.pins else '\n'.join('%-10s %+.2f%%' % x for x in got.items()))
    print('on average %+.2f%%, at most %+.2f%%' % (sum(got.values()) / len(got), max(got.values())))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Missing as x:
        sys.exit('vpx-bd: %s' % x)
