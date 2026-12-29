#!/usr/bin/env -S python3 -P
"""Make tests/h265/told/: the streams of tests/h265_told.tcyr, each of which lost something that one strict rule tells, and one
that x265 writes past a range (0.10.7).

Usage: scripts/h265-told.py [OUTDIR]     (default tests/h265/told)

x265's, of ffmpeg's testsrc2, with a unit left out or hit; x265 4.4 and ffmpeg 9.1 gave those that are committed. The suite
says what each must end in. Prints for each file whether it was there already, byte for byte."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'tests', 'h265', 'told')
SPS, PPS = 33, 34


def units(b):
    out, at = [], b.find(b'\0\0\1')
    while at >= 0:
        end = b.find(b'\0\0\1', at + 3)
        out.append(b[at + 3:end if end >= 0 else len(b)].rstrip(b'\0'))
        at = end
    return out


def kind(u):
    return (u[0] >> 1) & 63


def encoded(options, pictures, source='testsrc2=s=64x64:r=25'):
    with tempfile.TemporaryDirectory() as d:
        y4m, out = os.path.join(d, 'i.y4m'), os.path.join(d, 'o.265')
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', source, '-frames:v', str(pictures), '-pix_fmt', 'yuv420p', y4m],
                       check=True, stdin=subprocess.DEVNULL)
        subprocess.run(['x265', '--log-level', 'error', '--no-info', '--input', y4m, '-o', out, '--no-scenecut', '--b-adapt', '0'] +
                       options.split(), check=True, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(out, 'rb') as f:
            return units(f.read())


def halves():
    """three IDR pictures of two slices, a delimiter before each: the second slice of one and the first of the next lost"""
    us = encoded('--preset fast --keyint 1 --slices 2 --ctu 16 --aud --qp 44', 3, 'testsrc2=s=64x136:r=25')
    slices = [i for i, u in enumerate(us) if kind(u) < 32]
    return [u for i, u in enumerate(us) if i not in slices[1:3]]


def pps():
    """two encodes with one PPS number, the filter's offsets others: the second PPS hit, so that it has another number"""
    small = '--preset fast --ctu 16 --bframes 0 --qp 40 --deblock '
    us = encoded(small + '6:6', 2) + encoded(small + '-6:-6', 2)
    second = [i for i, u in enumerate(us) if kind(u) == PPS][1]
    us[second] = us[second][:2] + b'\x45\x71' + us[second][4:]
    return us


def second_sps_lost(first, second):
    return encoded(first, 2 if '--bframes 0' in first else 5) + [u for u in encoded(second, 5) if kind(u) != SPS]


def buffer():
    """the second encode keeps more pictures than the first one's SPS has room for"""
    small = '--preset fast --ctu 16 --bframes 0 '
    return second_sps_lost(small + '--ref 1 --qp 40', small + '--ref 3 --qp 22 --scaling-list default')


def layers():
    """the second encode has a sub-layer that the first one's SPS does not"""
    small = '--preset fast --ctu 16 --ref 3 --bframes 3 --b-pyramid 1 '
    return second_sps_lost(small + '--qp 40', small + '--qp 22 --temporal-layers 2 --scaling-list default')


def groups():
    """nothing lost: diff_cu_qp_delta_depth 1 where the coding blocks' sizes leave 0, as x265 writes it, and its MD5"""
    return encoded('--bframes 0 --ctu 32 --min-cu-size 32 --qp 51 --fovea-delta 5 --hash 1', 1, 'testsrc2=s=320x240:r=25,crop=64:64')


for make in (halves, pps, buffer, layers, groups):
    path = os.path.join(OUT, make.__name__ + '.265')
    stream = b''.join(b'\0\0\0\1' + u for u in make())
    was = open(path, 'rb').read() if os.path.exists(path) else None
    with open(path, 'wb') as f:
        f.write(stream)
    print('%-7s %5d bytes, %s' % (make.__name__, len(stream), 'new' if was is None else 'as it was' if was == stream else 'OTHER than it was'))
