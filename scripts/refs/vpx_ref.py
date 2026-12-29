#!/usr/bin/env python3
"""scripts/refs/vpx_ref.py: libvpx, the reference decoder of VP8 and VP9, built here as a judge (0.11.x). Not a port, and
nothing of libvpx is in this repository: it is cloned into the gitignored ref/ (BSD licence, ref/libvpx/LICENSE), at a pinned
commit.

  vpx_ref.py build            clone (or check) ref/libvpx, add the trace, build both programs
  vpx_ref.py trace S OUT      decode stream S (IVF or WebM) with the trace on, into OUT
  vpx_ref.py bools S OUT      the same with every bool (VPX_BOOLS, below)

Two builds come out, neither with SIMD (--target=generic-gnu): ref/libvpx-c, libvpx as it is, the yardstick for speed; and
ref/libvpx-trace, which writes what it reads. The lines this script puts into the source are under DRISHTI_TRACE, which the
first is built without.

THE TRACE (VPX_TRACE=OUT), of VP8 so far: for each frame in the order they are decoded in
  F N KEY SHOW VERSION W H    its number from 0 on, 1 for a key frame, show_frame, the version, and its size
  b I COUNT SUM               bool decoder I: 0 the frame header's and the modes' (the first partition), 1 on the partitions
                              of the tokens; how many bools it read, and x over them as words (below), in hexadecimal: 7
                              at first, and with each word w x * 1000003 ^ w in 64 bits
  p NEW GOLDEN ALTREF LAST    the frame, and the three it leaves to refer to, each as x over its samples: Y, U and V by rows,
                              whole macroblocks, so also what is cut off for display. A frame that is not shown has its
                              line too
or, for a frame that is not decoded to its end:
  E N
VPX_BOOLS=OUT: the words themselves, 32 bits, the lowest byte first, a frame's decoders one behind the other: bit 0 the bool,
bits 1 to 8 its probability, 9 to 12 I. A frame begins with all ones."""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
REF = os.path.join(ROOT, 'ref')
VPX = os.path.join(REF, 'libvpx')
PLAIN, TRACED = os.path.join(REF, 'libvpx-c'), os.path.join(REF, 'libvpx-trace')
URL = 'https://chromium.googlesource.com/webm/libvpx'
TAG = 'v1.17.0'
COMMIT = '6df3ec34557879fff673706f4a1d9fbd0f3a6f0e'
MARK = '// drishti: scripts/refs/vpx_ref.py'
SET = ('--target=generic-gnu', '--disable-docs', '--disable-unit-tests', '--enable-vp9-highbitdepth', '--disable-multithread')

HEADER = 'vpx_dsp/drishti_trace.h'
TRACE = r'''#ifndef DRISHTI_TRACE_H_
#define DRISHTI_TRACE_H_
void dr_trace_begin(void);
void dr_trace_reader(const void *br);
void dr_trace_bool(const void *br, int prob, int bit);
void dr_trace_vp8(const void *common);
#endif
'''
SOURCE = 'vpx_dsp/drishti_trace.c'
CODE = r'''#ifdef DRISHTI_TRACE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "vp8/common/onyxc_int.h"
#include "vpx_dsp/drishti_trace.h"
enum { DR_READERS = 9 };
static struct { const void *br; uint32_t *w; size_t n, cap; } dr_r[DR_READERS];
static int dr_n, dr_open, dr_frame = -1, dr_init;
static FILE *dr_out, *dr_words;
static void dr_say_failed(void) { if (dr_open && dr_out) fprintf(dr_out, "E %d\n", dr_frame); }
void dr_trace_begin(void) {
  if (!dr_init) {
    dr_init = 1;
    if (getenv("VPX_TRACE")) dr_out = fopen(getenv("VPX_TRACE"), "w");
    if (getenv("VPX_BOOLS")) dr_words = fopen(getenv("VPX_BOOLS"), "wb");
    atexit(dr_say_failed);
  }
  dr_say_failed();
  dr_n = 0;
  dr_open = 1;
  dr_frame++;
}
void dr_trace_reader(const void *br) {
  if (dr_n == DR_READERS) abort();
  dr_r[dr_n].br = br;
  dr_r[dr_n++].n = 0;
}
void dr_trace_bool(const void *br, int prob, int bit) {
  int i = dr_n - 1;
  while (i >= 0 && dr_r[i].br != br) i--;
  if (i < 0) abort();
  if (dr_r[i].n == dr_r[i].cap) {
    dr_r[i].cap = dr_r[i].cap ? 2 * dr_r[i].cap : 65536;
    dr_r[i].w = realloc(dr_r[i].w, 4 * dr_r[i].cap);
  }
  dr_r[i].w[dr_r[i].n++] = (uint32_t)(bit | (prob << 1) | (i << 9));
}
static uint64_t dr_plane(uint64_t x, const uint8_t *p, int stride, int w, int h) {
  int r, c;
  for (r = 0; r < h; r++) for (c = 0; c < w; c++) x = x * 1000003 ^ p[r * stride + c];
  return x;
}
static uint64_t dr_picture(const YV12_BUFFER_CONFIG *b) {
  uint64_t x = dr_plane(7, b->y_buffer, b->y_stride, b->y_width, b->y_height);
  x = dr_plane(x, b->u_buffer, b->uv_stride, b->uv_width, b->uv_height);
  return dr_plane(x, b->v_buffer, b->uv_stride, b->uv_width, b->uv_height);
}
void dr_trace_vp8(const void *common) {
  const VP8_COMMON *cm = (const VP8_COMMON *)common;
  int i;
  dr_open = 0;
  if (dr_words) {
    const uint32_t ones = 0xffffffffu;
    fwrite(&ones, 4, 1, dr_words);
    for (i = 0; i < dr_n; i++) fwrite(dr_r[i].w, 4, dr_r[i].n, dr_words);
  }
  if (!dr_out) return;
  fprintf(dr_out, "F %d %d %d %d %d %d\n", dr_frame, cm->frame_type == KEY_FRAME, cm->show_frame, cm->version, cm->Width, cm->Height);
  for (i = 0; i < dr_n; i++) {
    uint64_t x = 7;
    size_t k;
    for (k = 0; k < dr_r[i].n; k++) x = x * 1000003 ^ dr_r[i].w[k];
    fprintf(dr_out, "b %d %zu %016llx\n", i, dr_r[i].n, (unsigned long long)x);
  }
  fprintf(dr_out, "p %016llx %016llx %016llx %016llx\n", (unsigned long long)dr_picture(&cm->yv12_fb[cm->new_fb_idx]),
          (unsigned long long)dr_picture(&cm->yv12_fb[cm->gld_fb_idx]), (unsigned long long)dr_picture(&cm->yv12_fb[cm->alt_fb_idx]),
          (unsigned long long)dr_picture(&cm->yv12_fb[cm->lst_fb_idx]));
  fflush(dr_out);
}
#else
typedef int dr_trace_nothing;   /* (no translation unit is empty) */
#endif
'''
INCLUDE = '#ifdef DRISHTI_TRACE   %s\n#include "vpx_dsp/drishti_trace.h"\n#endif\n' % MARK
# (file, the text it goes in front of, what)
BLOCKS = [
    ('vp8/decoder/dboolhuff.h', 'typedef size_t VP8_BD_VALUE;\n', INCLUDE),
    ('vp8/decoder/dboolhuff.h', '  {\n    const unsigned char shift = vp8_norm[(unsigned char)range];\n', '  dr_trace_bool(br, probability, (int)bit);\n'),
    ('vp8/decoder/dboolhuff.c', '  br->user_buffer_end = source ? source + source_sz : source;\n', '  dr_trace_reader(br);\n'),
    ('vp8/decoder/detokenize.c', '  br->range += br->range;\n', '  dr_trace_bool(br, 128, v != value_to_sign);\n'),   # (a sign, read apart)
    ('vp8/decoder/onyxd_if.c', '  retcode = vp8_decode_frame(pbi);\n', '  dr_trace_begin();\n'),
    ('vp8/decoder/onyxd_if.c', '  if (cm->show_frame) {\n    cm->current_video_frame++;\n', '  dr_trace_vp8(cm);\n'),
    ('vpx_dsp/vpx_dsp.mk', 'DSP_SRCS-yes += vpx_dsp.mk\n', None),
]


def run(cmd, **k):
    r = subprocess.run(cmd, **k)
    if r.returncode != 0:
        raise SystemExit('vpx_ref: failed: ' + ' '.join(cmd))
    return r


def recipe():
    """what the two builds are made of: the commit, how, and every line this script puts into it"""
    return hashlib.sha256(repr((COMMIT, SET, TRACE, CODE, BLOCKS)).encode()).hexdigest() + '\n'


def current(at):
    """whether the programs in the directory `at` are those `build` makes now"""
    p = os.path.join(at, 'made-by')
    return os.path.exists(p) and open(p).read() == recipe()


def program(traced):
    p = os.path.join(TRACED if traced else PLAIN, 'vpxdec')
    if not os.path.exists(p) or not current(os.path.dirname(p)):
        raise SystemExit('vpx_ref: no %s, or of another recipe: run `scripts/refs/vpx_ref.py build` first' % os.path.relpath(p, ROOT))
    return p


def build():
    if not os.path.isdir(VPX):
        run(['git', 'clone', '-q', '-c', 'advice.detachedHead=false', '--depth', '1', '--branch', TAG, URL, VPX])
    head = run(['git', '-C', VPX, 'rev-parse', 'HEAD'], stdout=subprocess.PIPE).stdout.decode().strip()
    if head != COMMIT:
        raise SystemExit('vpx_ref: ref/libvpx is at %s, not %s (%s)' % (head, COMMIT, TAG))
    files = {HEADER: TRACE, SOURCE: CODE}
    for name, before, line in BLOCKS:
        if name not in files:
            files[name] = run(['git', '-C', VPX, 'show', 'HEAD:' + name], stdout=subprocess.PIPE).stdout.decode()
        if files[name].count(before) != 1:
            raise SystemExit('vpx_ref: %d places in %s for %s' % (files[name].count(before), name, before[:60]))
        if line is None:
            files[name] = files[name].replace(before, before + 'DSP_SRCS-yes += drishti_trace.c\nDSP_SRCS-yes += drishti_trace.h\n')
        else:
            files[name] = files[name].replace(before, (line if line is INCLUDE else '#ifdef DRISHTI_TRACE   %s\n%s#endif\n' % (MARK, line)) + before)
    for name, text in files.items():
        path = os.path.join(VPX, name)
        if not os.path.exists(path) or open(path).read() != text:
            with open(path, 'w') as f:
                f.write(text)
    jobs = os.environ.get('VPX_JOBS', str(max(1, (os.cpu_count() or 2) // 2)))
    for at, more in ((PLAIN, ()), (TRACED, ('--extra-cflags=-DDRISHTI_TRACE', '--disable-vp8-encoder', '--disable-vp9-encoder'))):
        if current(at):
            continue
        os.makedirs(at, exist_ok=True)
        if os.path.exists(os.path.join(at, 'made-by')):   # (a build that breaks off leaves programs that nobody vouches for)
            os.remove(os.path.join(at, 'made-by'))
        run([os.path.join(VPX, 'configure'), *SET, *more], cwd=at, stdout=subprocess.DEVNULL)
        run(['nice', 'make', '-j' + jobs], cwd=at, stdout=subprocess.DEVNULL)
        with open(os.path.join(at, 'made-by'), 'w') as f:
            f.write(recipe())
    print('vpx_ref: built ' + ' and '.join(os.path.relpath(program(t), ROOT) for t in (False, True)))


def trace(stream, **out):
    """decode the stream by the traced build, what it writes where `out` says (VPX_TRACE, VPX_BOOLS); its exit code"""
    return subprocess.run([program(True), '--noblit', stream], env=dict(os.environ, **out), stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL).returncode


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['build']:
        build()
    elif len(a) == 3 and a[0] == 'trace':
        sys.exit(trace(a[1], VPX_TRACE=a[2]))
    elif len(a) == 3 and a[0] == 'bools':
        sys.exit(trace(a[1], VPX_BOOLS=a[2]))
    else:
        raise SystemExit(__doc__)
