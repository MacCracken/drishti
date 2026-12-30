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

THE TRACE (VPX_TRACE=OUT) of VP8: for each frame in the order they are decoded in
  F N KEY SHOW VERSION W H    its number from 0 on, 1 for a key frame, show_frame, the version, and its size
  b I COUNT SUM               bool decoder I: 0 the frame header's and the modes' (the first partition), 1 on the partitions
                              of the tokens; how many bools it read, and x over them as words (below), in hexadecimal: 7
                              at first, and with each word w x * 1000003 ^ w in 64 bits
  p NEW GOLDEN ALTREF LAST    the frame, and the three it leaves to refer to, each as x over its samples: Y, U and V by rows,
                              whole macroblocks, so also what is cut off for display. A frame that is not shown has its
                              line too
or, for a frame that is not decoded to its end:
  E N
THE TRACE of VP9, x and the frame's number as above:
  F N KEY SHOW PROFILE W H
  h ...                       the uncompressed header and what the compressed one says of the frame, in the order of vp9_says
                              below; what a header does not have is 0 in it
  s ...                       the segmentation of a frame that has it: vp9_says_segments
  b I BYTES COUNT SUM         bool decoder I: 0 the compressed header's, then the tiles', by rows. What lies in the tile after the
                              marker bit (9.2.1), which is a bool like the others
  t I COUNT SUM               ...and the coefficients of tile I that are not 0: how many, and x over their place in the block and,
                              from bit 16 on, 32 bits of their value times its factor (8.6.2)
  m BLOCKS SEGMENTS           x over what is said of each 8x8 of the frame, by rows (vp9_modes); and over the segment map that the next
                              frame finds (PrevSegmentIds)
  c P0 P1 P2 P3               x over each of the four saved contexts, in the order of vp9_context
or, for one that shows a frame which is there (show_existing_frame),
  X N SLOT
and behind either
  p Y U V                     x over the samples of each plane of its picture by rows, in whole 8x8 of luma, so also what is cut off for
                              display
VPX_BOOLS=OUT: the words themselves, 32 bits, the lowest byte first, a frame's decoders one behind the other: bit 0 the bool,
bits 1 to 8 its probability, from 9 on I. A frame begins with all ones."""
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
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
void dr_trace_begin(void);
FILE *dr_trace_end(void);
int dr_trace_number(void);
void dr_trace_reader(const void *br, size_t bytes);
void dr_trace_coef(const void *br, int at, int32_t v);
void dr_trace_slot(int i, int slot);
int dr_trace_slot_of(int i);
void dr_trace_readers(FILE *o);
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
enum { DR_READERS = 257 };   /* the header's, and 4 rows of 64 tiles */
static struct { const void *br; uint32_t *w; size_t n, cap, bytes, coefs; uint64_t x, y; } dr_r[DR_READERS];
static int dr_n, dr_open, dr_frame = -1, dr_init, dr_slots[3];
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
void dr_trace_reader(const void *br, size_t bytes) {
  if (dr_n == DR_READERS) abort();
  dr_r[dr_n].br = br;
  dr_r[dr_n].n = dr_r[dr_n].coefs = 0;
  dr_r[dr_n].bytes = bytes;
  dr_r[dr_n].x = dr_r[dr_n].y = 7;
  dr_n++;
}
static int dr_which(const void *br) {
  static int last;
  int i = dr_n - 1;
  if (last < dr_n && dr_r[last].br == br && (last == dr_n - 1 || last > 0)) return last;
  while (i >= 0 && dr_r[i].br != br) i--;
  if (i < 0) abort();
  return last = i;
}
void dr_trace_bool(const void *br, int prob, int bit) {
  int i = dr_which(br);
  uint32_t w = (uint32_t)(bit | (prob << 1) | (i << 9));
  dr_r[i].x = dr_r[i].x * 1000003 ^ w;
  if (dr_words) {
    if (dr_r[i].n == dr_r[i].cap) {
      dr_r[i].cap = dr_r[i].cap ? 2 * dr_r[i].cap : 65536;
      dr_r[i].w = realloc(dr_r[i].w, 4 * dr_r[i].cap);
    }
    dr_r[i].w[dr_r[i].n] = w;
  }
  dr_r[i].n++;
}
void dr_trace_coef(const void *br, int at, int32_t v) {
  int i = dr_which(br);
  dr_r[i].y = dr_r[i].y * 1000003 ^ ((uint64_t)at | (uint64_t)(uint32_t)v << 16);
  dr_r[i].coefs++;
}
void dr_trace_slot(int i, int slot) { dr_slots[i] = slot; }
int dr_trace_slot_of(int i) { return dr_slots[i]; }
int dr_trace_number(void) { return dr_frame; }
FILE *dr_trace_end(void) {
  dr_open = 0;
  if (dr_words) {
    const uint32_t ones = 0xffffffffu;
    int i;
    fwrite(&ones, 4, 1, dr_words);
    for (i = 0; i < dr_n; i++) fwrite(dr_r[i].w, 4, dr_r[i].n, dr_words);
  }
  return dr_out;
}
void dr_trace_readers(FILE *o) {
  int i;
  for (i = 0; i < dr_n; i++) {
    fprintf(o, "b %d %zu %zu %016llx\n", i, dr_r[i].bytes, dr_r[i].n, (unsigned long long)dr_r[i].x);
    if (i) fprintf(o, "t %d %zu %016llx\n", i, dr_r[i].coefs, (unsigned long long)dr_r[i].y);
  }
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
  if (!dr_trace_end()) return;
  fprintf(dr_out, "F %d %d %d %d %d %d\n", dr_frame, cm->frame_type == KEY_FRAME, cm->show_frame, cm->version, cm->Width, cm->Height);
  for (i = 0; i < dr_n; i++) fprintf(dr_out, "b %d %zu %016llx\n", i, dr_r[i].n, (unsigned long long)dr_r[i].x);
  fprintf(dr_out, "p %016llx %016llx %016llx %016llx\n", (unsigned long long)dr_picture(&cm->yv12_fb[cm->new_fb_idx]),
          (unsigned long long)dr_picture(&cm->yv12_fb[cm->gld_fb_idx]), (unsigned long long)dr_picture(&cm->yv12_fb[cm->alt_fb_idx]),
          (unsigned long long)dr_picture(&cm->yv12_fb[cm->lst_fb_idx]));
  fflush(dr_out);
}
#else
typedef int dr_trace_nothing;   /* (no translation unit is empty) */
#endif
'''
# VP9's part, which knows its records: put into vp9_decoder.c in front of the function that decodes a frame
VP9 = r'''#ifdef DRISHTI_TRACE   ''' + MARK + r'''
static uint64_t dr_x(uint64_t x, uint64_t v) { return x * 1000003 ^ v; }
static uint64_t dr_xs(uint64_t x, const void *p, size_t n) {
  const uint8_t *b = (const uint8_t *)p;
  while (n--) x = dr_x(x, *b++);
  return x;
}
static uint64_t vp9_context(const FRAME_CONTEXT *f) {
  uint64_t x = 7;
  int t, i, j, k, c;
  x = dr_xs(x, f->y_mode_prob, sizeof(f->y_mode_prob));
  x = dr_xs(x, f->uv_mode_prob, sizeof(f->uv_mode_prob));
  x = dr_xs(x, f->partition_prob, sizeof(f->partition_prob));
  for (t = 0; t < 4; t++) for (i = 0; i < 2; i++) for (j = 0; j < 2; j++) for (k = 0; k < 6; k++)
    for (c = 0; c < (k ? 6 : 3); c++) x = dr_xs(x, f->coef_probs[t][i][j][k][c], 3);
  x = dr_xs(x, f->switchable_interp_prob, sizeof(f->switchable_interp_prob));
  x = dr_xs(x, f->inter_mode_probs, sizeof(f->inter_mode_probs));
  x = dr_xs(x, f->intra_inter_prob, sizeof(f->intra_inter_prob));
  x = dr_xs(x, f->comp_inter_prob, sizeof(f->comp_inter_prob));
  x = dr_xs(x, f->single_ref_prob, sizeof(f->single_ref_prob));
  x = dr_xs(x, f->comp_ref_prob, sizeof(f->comp_ref_prob));
  x = dr_xs(x, f->tx_probs.p8x8, sizeof(f->tx_probs.p8x8));
  x = dr_xs(x, f->tx_probs.p16x16, sizeof(f->tx_probs.p16x16));
  x = dr_xs(x, f->tx_probs.p32x32, sizeof(f->tx_probs.p32x32));
  x = dr_xs(x, f->skip_probs, sizeof(f->skip_probs));
  x = dr_xs(x, f->nmvc.joints, sizeof(f->nmvc.joints));
  for (i = 0; i < 2; i++) {   /* sign, classes, class0, bits, class0_fp, fp, class0_hp, hp */
    const nmv_component *m = &f->nmvc.comps[i];
    x = dr_x(x, m->sign);
    x = dr_xs(x, m->classes, sizeof(m->classes));
    x = dr_xs(x, m->class0, sizeof(m->class0));
    x = dr_xs(x, m->bits, sizeof(m->bits));
    x = dr_xs(x, m->class0_fp, sizeof(m->class0_fp));
    x = dr_xs(x, m->fp, sizeof(m->fp));
    x = dr_x(dr_x(x, m->class0_hp), m->hp);
  }
  return x;
}
/* of each 8x8: size, mode, chroma mode, transform size, the two references, filter and skip, 8 bits each from the lowest
   on; its segment; and for each of its four 4x4 the mode, or the vectors, 32 bits each, the row's half first. What a kind
   of block does not have is 0 */
static uint64_t vp9_modes(const VP9_COMMON *cm) {
  uint64_t x = 7;
  int r, c, i;
  for (r = 0; r < cm->mi_rows; r++) for (c = 0; c < cm->mi_cols; c++) {
    const MODE_INFO *m = cm->mi_grid_visible[r * cm->mi_stride + c];
    const int inter = m->ref_frame[0] > INTRA_FRAME, two = m->ref_frame[1] > INTRA_FRAME;
    x = dr_x(x, (uint64_t)m->sb_type | (uint64_t)m->mode << 8 | (uint64_t)(inter ? 0 : m->uv_mode) << 16 | (uint64_t)m->tx_size << 24 |
             (uint64_t)m->ref_frame[0] << 32 | (uint64_t)(two ? m->ref_frame[1] : 0) << 40 | (uint64_t)(inter ? m->interp_filter : 0) << 48 |
             (uint64_t)m->skip << 56);
    x = dr_x(x, m->segment_id);
    for (i = 0; i < 4; i++) {
      const int_mv *v = m->sb_type < BLOCK_8X8 ? m->bmi[i].as_mv : m->mv;
      if (inter) x = dr_x(x, (uint64_t)v[0].as_int | (uint64_t)(two ? v[1].as_int : 0) << 32);
      else x = dr_x(x, m->sb_type < BLOCK_8X8 ? m->bmi[i].as_mode : m->mode);
    }
  }
  return x;
}
static void vp9_says(FILE *o, const VP9Decoder *pbi) {
  const VP9_COMMON *cm = &pbi->common;
  const int key = cm->frame_type == KEY_FRAME, intra = key || cm->intra_only;
  int i;
  fprintf(o, "h %d %d %d %d %d %d %d %d %d", cm->error_resilient_mode, key ? 0 : cm->intra_only, key ? 0 : cm->reset_frame_context, cm->bit_depth,
          cm->color_space, cm->color_range, cm->subsampling_x, cm->subsampling_y, pbi->refresh_frame_flags);
  for (i = 0; i < 3; i++) fprintf(o, " %d", intra ? 0 : dr_trace_slot_of(i));
  for (i = 1; i < 4; i++) fprintf(o, " %d", cm->ref_frame_sign_bias[i]);
  fprintf(o, " %d %d %d %d", cm->render_width, cm->render_height, intra ? 0 : cm->allow_high_precision_mv, intra ? 0 : cm->interp_filter);
  fprintf(o, " %d %d %d", cm->refresh_frame_context, cm->frame_parallel_decoding_mode, cm->frame_context_idx);
  fprintf(o, " %d %d %d", cm->lf.filter_level, cm->lf.sharpness_level, cm->lf.mode_ref_delta_enabled);
  for (i = 0; i < 4; i++) fprintf(o, " %d", cm->lf.ref_deltas[i]);
  for (i = 0; i < 2; i++) fprintf(o, " %d", cm->lf.mode_deltas[i]);
  fprintf(o, " %d %d %d %d", cm->base_qindex, cm->y_dc_delta_q, cm->uv_dc_delta_q, cm->uv_ac_delta_q);
  fprintf(o, " %d %d %d %d\n", cm->log2_tile_cols, cm->log2_tile_rows, cm->tx_mode, intra ? 0 : cm->reference_mode);
}
static void vp9_says_segments(FILE *o, const struct segmentation *s) {
  int i, j;
  if (!s->enabled) return;
  fprintf(o, "s %d %d", s->update_map, s->update_map && s->temporal_update);
  for (i = 0; i < 7; i++) fprintf(o, " %d", s->update_map ? s->tree_probs[i] : 0);
  for (i = 0; i < 3; i++) fprintf(o, " %d", s->update_map ? s->pred_probs[i] : 0);
  fprintf(o, " %d", s->abs_delta);
  for (i = 0; i < 8; i++) for (j = 0; j < 4; j++) {   /* a feature's value, or - where it is not on */
    if (s->feature_mask[i] >> j & 1) fprintf(o, " %d", s->feature_data[i][j]);
    else fprintf(o, " -");
  }
  fprintf(o, "\n");
}
/* each plane of the picture by its samples, in whole 8x8 of luma: more than is shown, and what prediction and the loop
   filter may ask for */
static void vp9_picture(FILE *o, const YV12_BUFFER_CONFIG *b) {
  const uint8_t *const at[3] = { b->y_buffer, b->u_buffer, b->v_buffer };
  int i, r, c;
  fprintf(o, "p");
  for (i = 0; i < 3; i++) {
    const int w = i ? b->uv_width : b->y_width, h = i ? b->uv_height : b->y_height, stride = i ? b->uv_stride : b->y_stride;
    const int high = (b->flags & YV12_FLAG_HIGHBITDEPTH) != 0;
    uint64_t x = 7;
    for (r = 0; r < h; r++) for (c = 0; c < w; c++)
      x = dr_x(x, high ? CONVERT_TO_SHORTPTR(at[i])[(ptrdiff_t)r * stride + c] : at[i][(ptrdiff_t)r * stride + c]);
    fprintf(o, " %016llx", (unsigned long long)x);
  }
  fprintf(o, "\n");
}
static void dr_trace_vp9(const VP9Decoder *pbi) {
  const VP9_COMMON *cm = &pbi->common;
  FILE *o = dr_trace_end();
  int i;
  if (!o) return;
  if (cm->show_existing_frame) {
    fprintf(o, "X %d %d\n", dr_trace_number(), dr_trace_slot_of(0));
  } else {
    fprintf(o, "F %d %d %d %d %d %d\n", dr_trace_number(), cm->frame_type == KEY_FRAME, cm->show_frame, cm->profile, cm->width, cm->height);
    vp9_says(o, pbi);
    vp9_says_segments(o, &cm->seg);
    dr_trace_readers(o);
    fprintf(o, "m %016llx %016llx\nc", (unsigned long long)vp9_modes(cm),
            (unsigned long long)dr_xs(7, cm->last_frame_seg_map, (size_t)cm->mi_rows * cm->mi_cols));
    for (i = 0; i < 4; i++) fprintf(o, " %016llx", (unsigned long long)vp9_context(&cm->frame_contexts[i]));
    fprintf(o, "\n");
  }
  vp9_picture(o, cm->frame_to_show);
  fflush(o);
}
#endif
'''
INCLUDE = '#ifdef DRISHTI_TRACE   %s\n#include "vpx_dsp/drishti_trace.h"\n#endif\n' % MARK
# (file, the text it goes in front of, what)
BLOCKS = [
    ('vp8/decoder/dboolhuff.h', 'typedef size_t VP8_BD_VALUE;\n', INCLUDE),
    ('vp8/decoder/dboolhuff.h', '  {\n    const unsigned char shift = vp8_norm[(unsigned char)range];\n', '  dr_trace_bool(br, probability, (int)bit);\n'),
    ('vp8/decoder/dboolhuff.c', '  br->user_buffer_end = source ? source + source_sz : source;\n', '  dr_trace_reader(br, source_sz);\n'),
    ('vp8/decoder/detokenize.c', '  br->range += br->range;\n', '  dr_trace_bool(br, 128, v != value_to_sign);\n'),   # (a sign, read apart)
    ('vp8/decoder/onyxd_if.c', '  retcode = vp8_decode_frame(pbi);\n', '  dr_trace_begin();\n'),
    ('vp8/decoder/onyxd_if.c', '  if (cm->show_frame) {\n    cm->current_video_frame++;\n', '  dr_trace_vp8(cm);\n'),
    ('vpx_dsp/bitreader.h', 'typedef size_t BD_VALUE;\n', INCLUDE),
    ('vpx_dsp/bitreader.h', '  r->value = value;\n  r->count = count;\n  r->range = range;\n', '  dr_trace_bool(r, prob, (int)bit);\n'),
    ('vpx_dsp/bitreader.c', '    vpx_reader_fill(r);\n    return vpx_read_bit(r) != 0;  // marker bit\n', '    dr_trace_reader(r, size);\n'),
    # (the coefficients are read by a reader of their own)
    ('vp9/decoder/vp9_detokenize.c', '    return 1;\n  }\n  *range = split;\n', '    dr_trace_bool(r, prob, 1);\n'),
    ('vp9/decoder/vp9_detokenize.c', '  return 0;\n}\n\nstatic INLINE int read_coeff(', '  dr_trace_bool(r, prob, 0);\n'),
    ('vp9/decoder/vp9_detokenize.c', '    ++c;\n    ctx = get_coef_context(nb, token_cache, c);\n    dqv = dq[1];\n', '    dr_trace_coef(r, scan[c], dqcoeff[scan[c]]);\n'),
    ('vp9/decoder/vp9_decodeframe.c', '        const int idx = cm->ref_frame_map[ref];\n', '        dr_trace_slot(i, ref);\n'),
    ('vp9/decoder/vp9_decodeframe.c', '    ref_cnt_fb(frame_bufs, &cm->new_fb_idx, frame_to_show);\n', '    {\n      struct vpx_read_bit_buffer q = *rb;\n      q.bit_offset -= 3;\n      dr_trace_slot(0, vpx_rb_read_literal(&q, 3));\n    }\n'),
    ('vp9/decoder/vp9_decoder.c', 'int vp9_receive_compressed_data(VP9Decoder *pbi, size_t size,\n', VP9),
    ('vp9/decoder/vp9_decoder.c', '  vp9_decode_frame(pbi, source, source + size, psource);\n', '  dr_trace_begin();\n'),
    ('vp9/decoder/vp9_decoder.c', '  // Update progress in frame parallel decode.\n  cm->last_width = cm->width;\n', '  dr_trace_vp9(pbi);\n'),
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
            files[name] = files[name].replace(before, (line if line in (INCLUDE, VP9) else '#ifdef DRISHTI_TRACE   %s\n%s#endif\n' % (MARK, line)) + before)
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
