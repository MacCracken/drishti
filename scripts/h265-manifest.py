#!/usr/bin/env python3
"""scripts/h265-manifest.py ZIPDIR > tests/h265/hevc_v1.tsv — the table of the H.265 conformance streams (0.10.0).
scripts/h265-manifest.py beyond DIR > tests/h265/beyond.tsv — that of the later versions' streams, below.

ZIPDIR holds the 147 zips of the JCT-VC folder HEVC_v1 (ITU-T H.265.1's streams for version 1):
https://www.itu.int/wftp3/av-arch/jctvc-site/bitstream_exchange/draft_conformance/HEVC_v1/ (124 MB). HM must be built
(scripts/refs/h265_hm.py build): each stream is decoded by it, and the MD5 written is the one the zip itself publishes
for the decoded pictures, found among its files by being HM's output's. A stream whose output no published MD5 is stops
the script: there is none.

Columns, tab-separated:
  name     the zip's name without its version number's meaning touched
  sha256   of the zip
  member   the byte stream in it
  md5      of every output picture, in output order, cropped, Y Cb Cr, one byte a sample at 8 bits and two above
  bytes    the length of that output
  layers   how many temporal sub-layers the pictures of its base layer are of (0.10.4)

beyond: DIR holds a directory for each of the folders RExt (49 zips), SCC (15), MV-HEVC (9), SHVC (70) and 3D-HEVC (27)
beside HEVC_v1. Columns: folder, name, sha256, member, and
  expect   why drishti refuses its slices, by the gate's rule (`refusal`) over ffmpeg's reading of its parameter sets, or
           HM's where ffmpeg does not read them (FF_NOT);
           "decodes": every slice of the base layer is of the tools of Main and Main 10; "nothing": it has none
  layers   as above"""
import hashlib
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
_sp = importlib.util.spec_from_file_location('h265_hm', os.path.join(ROOT, 'scripts', 'refs', 'h265_hm.py'))
hm = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(hm)

def layers(stream):
    """how many temporal sub-layers the slice segments of nuh_layer_id 0 in a byte stream are of"""
    heads = [h for h in re.findall(b'\0\0\1(..)', stream, re.S) if (h[0] >> 1) & 63 < 32 and not (h[0] & 1 or h[1] >> 3)]
    return len({h[1] & 7 for h in heads})


def one(path):
    name = os.path.basename(path)[:-4]
    data = open(path, 'rb').read()
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'ref')) as d:
        members = [m for m in z.namelist() if re.search(r'(?i)\.(bit|bin)$', m) and '__MACOSX' not in m]
        if len(members) != 1:
            raise SystemExit('%s: streams %s' % (name, members))
        stream = z.read(members[0])
        said = set()
        for m in z.namelist():
            if re.search(r'(?i)md5', os.path.basename(m)):
                said |= set(x.lower() for x in re.findall(r'\b[0-9a-fA-F]{32}\b', z.read(m).decode('latin-1')))
        f, yuv = (os.path.join(d, x) for x in ('s.265', 'o.yuv'))
        open(f, 'wb').write(stream)
        hm.run([hm.program('TAppDecoderStatic'), '-b', f, '-o', yuv, '-d', '0'], stdout=subprocess.DEVNULL)
        h = hashlib.md5()
        with open(yuv, 'rb') as y:
            for b in iter(lambda: y.read(1 << 20), b''):
                h.update(b)
        if h.hexdigest() not in said:
            raise SystemExit('%s: HM gives %s, the zip says %s' % (name, h.hexdigest(), sorted(said)))
        return '\t'.join([name, hashlib.sha256(data).hexdigest(), members[0], h.hexdigest(), str(os.path.getsize(yuv)), str(layers(stream))])


FOLDERS = {'RExt': 49, 'SCC': 15, 'MV-HEVC': 9, 'SHVC': 70, '3D-HEVC': 27}


def beyond_one(arg):
    folder, path = arg
    name = os.path.basename(path)[:-4]
    data = open(path, 'rb').read()
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build')) as d:
        members = [m for m in z.namelist() if re.search(r'(?i)\.(bit|bin|bits|hevc|265|hvc)$', m) and '__MACOSX' not in m]
        if len(members) != 1:
            raise SystemExit('%s: streams %s of %s' % (name, members, z.namelist()))
        stream = z.read(members[0])
        row = '\t'.join([folder, name, hashlib.sha256(data).hexdigest(), members[0], ''])
        v = gate.Beyond(row + '\t0')
        base = gate.judged(v, stream)
        if not any(gate.kind((u[0] >> 1) & 63) == 'slice' for u in gate.raw_units(base)):
            return row + 'nothing\t0'
        known = gate.sets_hm(v, base) if gate.FF_NOT & {folder, name} else gate.sets_ff(base, os.path.join(d, 's.265'))
        if not known:
            raise SystemExit('%s: its parameter sets are not read' % name)
        why = list(dict.fromkeys(str(w) for _, w in gate.refusals(base, known)))
        if (len(why) > 1 and 'None' in why):
            raise SystemExit('%s: %s' % (name, why))
        return row + ('decodes' if why == ['None'] else ' '.join(why)) + '\t%d' % layers(stream)


def beyond(top):
    global gate
    sp = importlib.util.spec_from_file_location('gate265', os.path.join(ROOT, 'scripts', 'conformance-h265.py'))
    gate = importlib.util.module_from_spec(sp)
    sys.modules['gate265'] = gate
    sp.loader.exec_module(gate)
    gate.load('h265_slice_ref', 'scripts', 'refs', 'h265_slice_ref.py')
    zips = [(d, os.path.join(top, d, x)) for d in FOLDERS for x in sorted(os.listdir(os.path.join(top, d))) if x.endswith('.zip')]
    if len(zips) != sum(FOLDERS.values()):
        raise SystemExit('%d zips, not %d' % (len(zips), sum(FOLDERS.values())))
    os.nice(10)
    with ThreadPoolExecutor(8) as ex:
        rows = list(ex.map(beyond_one, zips))
    print("# tests/h265/beyond.tsv — the conformance streams of H.265's later versions, which scripts/conformance-h265.py")
    print('# holds to their refusal (section scope). Made by scripts/h265-manifest.py beyond, which says what each column is.')
    print('# folder\tname\tsha256\tmember\texpect\tlayers')
    print('\n'.join(rows))


def main():
    if len(sys.argv) == 3 and sys.argv[1] == 'beyond':
        return beyond(sys.argv[2])
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    zips = sorted(os.path.join(sys.argv[1], x) for x in os.listdir(sys.argv[1]) if x.endswith('.zip'))
    if len(zips) != 147:
        raise SystemExit('%d zips, not 147' % len(zips))
    os.nice(10)
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as ex:
        rows = list(ex.map(one, zips))
    print('# tests/h265/hevc_v1.tsv — the H.265 conformance streams (ITU-T H.265.1, version 1) scripts/conformance-h265.py')
    print('# gates. Made by scripts/h265-manifest.py, which says what each column is.')
    print('# name\tsha256\tmember\tmd5\tbytes\tlayers')
    print('\n'.join(rows))


if __name__ == '__main__':
    main()
