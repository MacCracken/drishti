#!/usr/bin/env -S python3 -P
"""Make tests/vp8/vectors.tsv: libvpx's own test streams of VP8, pinned (0.11.0).

Usage: scripts/vpx-manifest.py      (needs ref/libvpx, scripts/refs/vpx_ref.py build, and fetches what is missing)

WHICH: those libvpx's own suite decodes, test/test_vectors.cc of the pinned commit. Each is held to the sha1 in its
test/test-data.sha1, and so is the .md5 beside it, one MD5 for each picture that is shown. A line of the table: name, sha256 of the
stream, sha256 of its .md5, how many pictures. The gate (scripts/conformance-vp8.py) fetches by the first two sums alone."""
import hashlib
import importlib.util
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
VPX = os.path.join(ROOT, 'ref', 'libvpx')
URL = 'https://storage.googleapis.com/downloads.webmproject.org/test_data/libvpx/'
DIR = os.path.join(ROOT, 'build', 'vpx-vectors')


def load(name, *path):
    sp = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = sys.modules[name] = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def libvpx(name):
    """a file of the pinned commit, whatever has been done to the tree"""
    ref = load('vpx_ref', 'scripts', 'refs', 'vpx_ref.py')
    return subprocess.run(['git', '-C', VPX, 'show', ref.COMMIT + ':' + name], capture_output=True, check=True).stdout.decode()


def got(name, sha1):
    path = os.path.join(DIR, name)
    if not os.path.exists(path):
        os.makedirs(DIR, exist_ok=True)
        subprocess.run(['curl', '-fsSL', '--retry', '3', '-o', path, URL + name], check=True, stdin=subprocess.DEVNULL)
    with open(path, 'rb') as f:
        data = f.read()
    if hashlib.sha1(data).hexdigest() != sha1:
        raise SystemExit('vpx-manifest: %s is not the one libvpx tests with' % name)
    return data


def main():
    sums = {n.lstrip('*'): s for s, n in (x.split() for x in libvpx('test/test-data.sha1').splitlines() if x.strip())}
    names = re.findall(r'"(vp80-[^"]+\.ivf)"', libvpx('test/test_vectors.cc'))
    with open(os.path.join(ROOT, 'tests', 'vp8', 'vectors.tsv'), 'w') as f:
        f.write('# libvpx\'s test streams of VP8, by scripts/vpx-manifest.py: name, sha256 of it, sha256 of its .md5, pictures\n')
        for n in names:
            stream, md5 = got(n, sums[n]), got(n + '.md5', sums[n + '.md5'])
            f.write('\t'.join((n, hashlib.sha256(stream).hexdigest(), hashlib.sha256(md5).hexdigest(), str(len(md5.splitlines())))) + '\n')
    print('%d streams' % len(names))


if __name__ == '__main__':
    main()
