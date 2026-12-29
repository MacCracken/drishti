#!/usr/bin/env -S python3 -P
"""The hashes of H.265's decoded picture hash SEI message (ITU-T H.265 (V11) (01/2026), D.3.20), spec-literal, for drishti's known
answers (0.10.5): (D-22) to (D-25) as they are written, and MD5 by Python's hashlib. Nothing comes from drishti's sources.

  h265_hash_ref.py kernels    planes drawn as tests/h265_hash.tcyr draws them, and their three hashes
  h265_hash_ref.py streams    small streams of x265's with a hash of each kind behind every picture, for tests/h265/hashed.cyr:
                              each decodes in HM, which finds every hash to be right
"""
import hashlib
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def picture_data(rows, depth):   # (D-22)
    out = bytearray()
    for row in rows:
        for v in row:
            out.append(v & 0xFF)
            if depth > 8:
                out.append(v >> 8)
    return out


def crc_val(data):   # (D-24)
    crc, data = 0xFFFF, bytes(data) + b'\0\0'
    for bit in range(len(data) * 8):
        msb = (crc >> 15) & 1
        val = (data[bit >> 3] >> (7 - (bit & 7))) & 1
        crc = (((crc << 1) + val) & 0xFFFF) ^ (msb * 0x1021)
    return crc


def checksum_val(rows, depth):   # (D-25)
    total = 0
    for y, row in enumerate(rows):
        for x, v in enumerate(row):
            mask = (x & 0xFF) ^ (y & 0xFF) ^ (x >> 8) ^ (y >> 8)
            total = (total + ((v & 0xFF) ^ mask)) & 0xFFFFFFFF
            if depth > 8:
                total = (total + ((v >> 8) ^ mask)) & 0xFFFFFFFF
    return total


def signed(v):
    return v - (1 << 64) if v >> 63 else v


def kernels():
    x = 91
    for w, h, depth in ((4, 1, 8), (4, 4, 8), (8, 8, 10), (12, 1, 8), (28, 2, 8), (60, 1, 8), (64, 1, 8), (28, 1, 9), (32, 1, 10), (64, 40, 8), (520, 3, 10), (4, 300, 9),
                        (264, 260, 8), (300, 270, 10)):
        rows = []
        for _ in range(h):
            row = []
            for _ in range(w):
                x = (x * 1103515245 + 12345) & 0x7FFFFFFF
                row.append((x >> 8) & ((1 << depth) - 1))
            rows.append(row)
        data = picture_data(rows, depth)
        d = hashlib.md5(data).digest()
        print('    kat_plane(%d, %d, %d, %d, %d, 0x%04X, 0x%08X);' % (
            w, h, depth, signed(int.from_bytes(d[:8], 'little')), signed(int.from_bytes(d[8:], 'little')), crc_val(data), checksum_val(rows, depth)))


HEAD = '''# tests/h265/hashed.cyr — small streams of x265 %s with a hash of each picture behind it (D.3.20): MD5, CRC and
# checksum, 8 and 10 bits, 0.10.5. Made by `scripts/refs/h265_hash_ref.py streams`, unchanged; HM finds every hash
# right. The including file has hx_add( hex ), which adds to a stream, and kat_hashed( type, pictures ), which takes the
# stream so far.
fn hashed_all(): i64 {'''


def streams():
    version = re.search(r'version (\S+)', subprocess.run(['x265', '--version'], capture_output=True, text=True).stderr).group(1)
    print(HEAD % version)
    n = 0
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build')) as d:
        at = lambda name: os.path.join(d, name)
        for kind, name in ((1, 'MD5'), (2, 'CRC'), (3, 'Checksum')):
            # (x265 4.4 writes wrong CRCs of the chroma of a picture that is not whole CTBs: HM and libde265 say so as well)
            for depth, pix, size in ((8, 'yuv420p', '64x64' if name == 'CRC' else '72x66'), (10, 'yuv420p10le', '64x64')):
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=%s:r=25' % size, '-frames:v', '4', '-pix_fmt', pix, at('i.yuv')], check=True)
                subprocess.run(['x265', '--input', at('i.yuv'), '--input-res', size, '--fps', '25', '--input-depth', str(depth), '-D', str(depth), '--pools', '1', '--frame-threads', '1',
                                '--hash', str(kind), '--qp', '40', '--bframes', '1', '--no-info', '-o', at('s.265')], check=True, capture_output=True)
                r = subprocess.run([os.path.join(ROOT, 'ref', 'hm', 'bin', 'TAppDecoderStatic'), '-b', at('s.265'), '-d', '0'], capture_output=True, text=True, check=True)
                if len(re.findall(r'\[%s:[^\]]*\(OK\)' % name, r.stdout)) != 4:
                    raise SystemExit('HM: ' + r.stdout)
                with open(at('s.265'), 'rb') as f:
                    h = f.read().hex()
                for k in range(0, len(h), 100):
                    print('    hx_add("%s");' % h[k:k + 100])
                print('    kat_hashed(%d, 4);' % (kind - 1))
                n += 1
    print('    return %d;   # how many\n}' % n)


if __name__ == '__main__':
    if sys.argv[1:] == ['kernels']:
        kernels()
    elif sys.argv[1:] == ['streams']:
        streams()
    else:
        raise SystemExit(__doc__)
