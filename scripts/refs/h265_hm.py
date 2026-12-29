#!/usr/bin/env python3
"""scripts/refs/h265_hm.py: HM, the H.265 reference decoder, built here as a judge (0.10.x). Not a port, and nothing of
HM is in this repository: it is cloned into the gitignored ref/ (BSD licence, ref/hm/COPYING), at a pinned commit.

  h265_hm.py build            clone (or check) ref/hm, add the trace, build both programs
  h265_hm.py trace S OUT      decode stream S with the trace on, into OUT (a file or a fifo)
  h265_hm.py data S BINS VALUES    the same with the trace of the slice data (HM_DATA and HM_VALUES, below)
  h265_hm.py pictures S OUT   the same with the pictures' hashes (HM_PICS, below)
  h265_hm.py check S          trace S and hold the trace to 9.3.4.3 (below)

Two programs come out, in ref/hm/bin: TAppDecoderStatic, HM as it is, and TAppDecoderAnalyserStatic, HM's own
bit-counting decoder, whose every read names its syntax element. The trace is a line for each of those reads, printed
by the few lines this script puts into the counting functions; the plain decoder does not contain them.

THE TRACE (HM_BINS=OUT):
  # I NAME                    the element classes, once
  c I RANGE AFTER BIN         a bin of the arithmetic decoder: ivlCurrRange before it, and after it before
                              renormalization (9.3.4.3.2; of class CABAC_TRM_BITS: 9.3.4.3.5's terminate bins)
  c 4 512 510 0               the engine initialized (9.3.2.6): a slice segment, tile or wavefront row begins
  e I N VALUE                 N bits read past the contexts: bypass bins (9.3.4.3.4), PCM samples, alignment
  h NAME N VALUE              a syntax element of a header, by HM's name for it

THE TRACE OF THE SLICE DATA (0.10.1), for a machine: words of 32 bits, the lowest byte first, bits 28 to 31 the kind. What
drishti's driver writes of its own parse (programs/h265-conformance.cyr), so that the two compare as bytes. In both files
  F  all ones, then PicOrderCntVal, slice_segment_address, slice_type: a slice segment begins
HM_DATA=OUT, each bin:
  1  a bin of the arithmetic decoder: bit 0 the bin, 1 to 9 ivlCurrRange after it, 10 to 18 before it (as `c` above),
     19 to 26 the element class
  2  the engine initialized
  3  a bypass bin in bit 0, one word each
  4  a PCM sample in bits 0 to 15
HM_VALUES=OUT, what they come to:
  5  the sample adaptive offset of a CTU that does not merge, of a component that has one: cIdx in bits 24 to 27,
     SaoTypeIdx in 16, sao_band_position or SaoEoClass in 0 to 7; then SaoOffsetVal[ 1..4 ] + 64, a byte each
  8  a transform unit, before anything is read of its blocks: log2TrafoSize in bits 16 to 19, IntraPredModeY in 0 to 7;
     its place in luma samples of the picture, x and y of 16 bits
  6  a transform block, once it is read: cIdx in bits 24 to 27, bit 20 transform_skip_flag, its size's log2 in 16 to 19,
     the number of its levels that are not 0 in 0 to 15; its place in the picture in samples of its component, x and y of 16 bits; then each such level,
     by rows: xC + yC * size in bits 0 to 15, TransCoeffLevel in 16 to 31
  7  a coding unit, once it is read: log2CbSize in bits 24 to 27, bit 23 MODE_INTRA, 20 to 22 PartMode, 19
     cu_transquant_bypass_flag, 18 pcm_flag, 0 to 7 QpY; its place in luma samples as above; of an intra one
     IntraPredModeY of its four quarters, a byte each, then IntraPredModeC; with pcm_flag instead of
     these the sum of i * pcm_sample_luma[ i - 1 ], and that of i * pcm_sample_chroma[ i - 1 ], i from 1 on. In P and B
     slices (0.10.3) bit 17 is cu_skip_flag, and behind an inter one come its prediction units:
  9  a prediction unit: nPbW in bits 0 to 7, nPbH in 8 to 15, bit 16 merge_flag, 17 to 19 merge_idx, 20 and 21 predFlagL0 and
     predFlagL1; its place as above; and for each list it uses, but with merge_flag the first: MvdLX, refIdxLX in bits 0 to 7
     with mvp_lX_flag in 8, mvLX: a vector is two words, x and y, of 16 bits each (so that none is F's)
HM_SUMS=OUT (0.10.3): instead of the words a line for each segment, as text: PicOrderCntVal, slice_segment_address,
slice_type, then of the bins and of the values how many words and, in hexadecimal, x over them: 7 at first, and with each word w
x * 1000003 ^ w in 64 bits

THE PICTURES (0.10.2; HM_PICS=OUT): a line for each picture and each of the three states it goes through, in the order they
are decoded in:
  PicOrderCntVal, how many of its slices are no I slices, the state (0 as constructed, before the in-loop filters; 1 after
  the deblocking filter; 2 after the sample adaptive offset, as it is output and referred to), and the MD5 of its Y, Cb and
  Cr, each over the samples as D.3.20 arranges them: by rows, one byte each at 8 bits, else two, the lowest first

WHAT `check` HOLDS, with nothing taken from HM: a decision's range must split into its two parts as Table 9-52 allows for
its quarter (read from the standard's text, build/h265-spec/h265-202601.txt: the PDF of ITU-T H.265 (V11) (01/2026), free
of charge from https://www.itu.int/rec/T-REC-H.265, each page's text as PyMuPDF gives it behind a "<<<PAGE n>>>" line),
and each range must be the last one renormalized: so no bin is missing from the trace and none is there twice."""
import hashlib
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HM = os.path.join(ROOT, 'ref', 'hm')
BUILD = os.path.join(ROOT, 'ref', 'hm-build')
SPEC = os.path.join(ROOT, 'build', 'h265-spec', 'h265-202601.txt')
URL = 'https://vcgit.hhi.fraunhofer.de/jvet/HM.git'
TAG = 'HM-20.0'
COMMIT = 'ecca89fb3fef93d7154aebd5ced6f70dc559b5b5'
HEADER = 'source/Lib/TLibCommon/TComCodingStatistics.h'
MARK = '/* drishti: scripts/refs/h265_hm.py */'

OPEN = '''%s
inline FILE *dr_trace_file()   // (not static: one file for the whole program)
{
  static FILE *f = 0;
  static bool tried = false;
  if (!tried)
  {
    tried = true;
    const char *n = getenv("HM_BINS");
    if (n) { f = fopen(n, "w"); }
    if (f)
    {
      setvbuf(f, 0, _IOFBF, 1 << 20);
      for (int i = 0; i < STATS__NUM_STATS; i++) { fprintf(f, "# %%d %%s\\n", i, getName(TComCodingStatisticsType(i))); }
    }
  }
  return f;
}
inline FILE *dr_data_file(int which)   // 0 the bins, 1 the values
{
  static FILE *f[2] = { 0, 0 };
  static bool tried = false;
  if (!tried)
  {
    tried = true;
    for (int i = 0; i < 2; i++)
    {
      const char *n = getenv(i ? "HM_VALUES" : "HM_DATA");
      if (n) { f[i] = fopen(n, "wb"); }
      if (f[i]) { setvbuf(f[i], 0, _IOFBF, 1 << 20); }
    }
  }
  return f[which];
}
struct DrSums   // of the segment at hand: how many words of each kind, and a sum over them
{
  FILE *f;
  bool on;
  int poc, address, type;
  unsigned long long n[2], x[2];
  DrSums() : f(0), on(false)
  {
    const char *name = getenv("HM_SUMS");
    if (name) { f = fopen(name, "w"); }
  }
  void done()
  {
    if (f && on) { fprintf(f, "%%d %%d %%d %%llu:%%016llx %%llu:%%016llx\\n", poc, address, type, n[0], x[0], n[1], x[1]); }
    on = false;
  }
  ~DrSums() { done(); if (f) { fclose(f); } }
};
inline DrSums &dr_sums() { static DrSums s; return s; }
inline bool dr_data_on(int which) { return dr_data_file(which) || dr_sums().f; }
inline void dr_word(int which, unsigned w)
{
  DrSums &s = dr_sums();
  if (s.f) { s.n[which]++; s.x[which] = (s.x[which] * 1000003ull) ^ w; }
  FILE *f = dr_data_file(which);
  if (!f) { return; }
  for (int i = 0; i < 4; i++) { putc_unlocked((w >> (8 * i)) & 255, f); }
}
inline void dr_segment(int poc, int address, int type)
{
  DrSums &s = dr_sums();
  s.done();
  for (int i = 0; i < 2; i++) { dr_word(i, ~0u); dr_word(i, poc); dr_word(i, address); dr_word(i, type); }
  s.on = true;
  s.poc = poc; s.address = address; s.type = type;
  s.n[0] = s.n[1] = 0;
  s.x[0] = s.x[1] = 7;
}
inline void dr_data_ep(int type, int n, int v)   // bypass bins, the first the highest; what lies between substreams is left out
{
  if (!dr_data_on(0)) { return; }
  if (type == STATS__CABAC_PCM_CODE_BITS) { dr_word(0, (4u << 28) | unsigned(v)); return; }
  if (type == STATS__CABAC_PCM_ALIGN_BITS || type == STATS__BYTE_ALIGNMENT_BITS || type == STATS__TRAILING_BITS || type < STATS__CABAC_INITIALISATION) { return; }
  for (int i = n - 1; i >= 0; i--) { dr_word(0, (3u << 28) | ((unsigned(v) >> i) & 1)); }
}
inline void dr_data_bin(int type, unsigned before, unsigned after, int v)
{
  if (before == 512) { dr_word(0, 2u << 28); return; }
  dr_word(0, (1u << 28) | (unsigned(type) << 19) | (before << 10) | (after << 1) | unsigned(v));
}
''' % MARK

# the start of each counting function's body, and what is printed there
PRINTS = [
    (r'static Void IncrementStatisticEP\(const TComCodingStatisticsClassType &stat, const Int numBits, const Int value\)\s*\{',
     ' dr_data_ep(int(stat.type), numBits, value); if (FILE *f = dr_trace_file()) { fprintf(f, "e %d %d %d\\n", int(stat.type), numBits, value); }'),
    (r'static Void IncrementStatisticEP\(const std::string &str, const Int numBits, const Int value\)\s*\{',
     ' if (FILE *f = dr_trace_file()) { fprintf(f, "h %s %d %d\\n", str.c_str(), numBits, value); }'),
    (r'static Void IncrementStatisticEP\(const TChar \*pKey, const Int numBits, const Int value\)\s*\{',
     ' if (FILE *f = dr_trace_file()) { fprintf(f, "h %s %d %d\\n", pKey, numBits, value); }'),
    (r'static Void UpdateCABACStat\(const TComCodingStatisticsClassType &stat, UInt uiRangeBefore, UInt uiRangeAfter, Int val\)\s*\{',
     ' dr_data_bin(int(stat.type), uiRangeBefore, uiRangeAfter, val); if (FILE *f = dr_trace_file()) { fprintf(f, "c %d %u %u %d\\n", int(stat.type), uiRangeBefore, uiRangeAfter, val); }'),
]

# the same for the slice data's blocks: a file of HM, the text a line of the trace goes in front of, and the line
INCLUDE = '#include "TLibCommon/TComCodingStatistics.h"\n'
STATE = '  dr_picture(pcPic, %d);\n'
BLOCKS = [
    ('source/Lib/TLibDecoder/TDecGop.cpp', '#include "TDecGop.h"\n', '''#include "TDecGop.h"
static void dr_picture(TComPic *pic, int state)
{
  static FILE *f = 0;
  static bool tried = false;
  if (!tried)
  {
    tried = true;
    const char *n = getenv("HM_PICS");
    if (n) { f = fopen(n, "w"); }
  }
  if (!f) { return; }
  int others = 0;
  for (UInt i = 0; i <= pic->getCurrSliceIdx(); i++) { others += !pic->getSlice(i)->isIntra(); }
  TComPictureHash h;
  const Int n = calcMD5(*pic->getPicYuvRec(), h, pic->getSlice(0)->getSPS()->getBitDepths());
  fprintf(f, "%d %d %d %s\\n", pic->getPOC(), others, state, hashToString(h, n).c_str());
  fflush(f);
}
'''),
    ('source/Lib/TLibDecoder/TDecGop.cpp', '  m_pcLoopFilter->loopFilterPic( pcPic );\n', STATE % 0),
    ('source/Lib/TLibDecoder/TDecGop.cpp', '  if( pcSlice->getSPS()->getUseSAO() )\n', STATE % 1),
    ('source/Lib/TLibDecoder/TDecGop.cpp', '  pcPic->compressMotion();\n', STATE % 2),
    ('source/Lib/TLibDecoder/TDecSlice.cpp', '#include "TDecSlice.h"\n', INCLUDE),
    ('source/Lib/TLibDecoder/TDecCu.cpp', '#include "TDecCu.h"\n', INCLUDE),
    ('source/Lib/TLibDecoder/TDecEntropy.cpp', '#include "TDecEntropy.h"\n', INCLUDE),
    ('source/Lib/TLibDecoder/TDecSlice.cpp', '  m_pcEntropyDecoder->resetEntropy      (pcSlice);\n',
     '  dr_segment(pcPic->getPOC(), startCtuRsAddr, pcSlice->getSliceType());\n'),
    ('source/Lib/TLibDecoder/TDecSlice.cpp', '    m_pcCuDecoder->decodeCtu     ( pCtu, isLastCtuOfSliceSegment );\n',
     '''    if (pcSlice->getSPS()->getUseSAO())
    {
      SAOBlkParam& p = (pcPic->getPicSym()->getSAOBlkParam())[ctuRsAddr];
      for (int c = 0; c < 3; c++)
      {
        if (p[c].modeIdc != SAO_MODE_NEW) { continue; }
        const bool band = p[c].typeIdc == SAO_TYPE_START_BO;
        const int aux = band ? p[c].typeAuxInfo : p[c].typeIdc - SAO_TYPE_START_EO;
        dr_word(1, (5u << 28) | (unsigned(c) << 24) | ((band ? 1u : 2u) << 16) | unsigned(aux));
        unsigned w = 0;
        for (int i = 0; i < 4; i++) { w |= unsigned(p[c].offset[band ? (aux + i) % MAX_NUM_SAO_CLASSES : i + (i > 1)] + 64) << (8 * i); }
        dr_word(1, w);
      }
    }
'''),
    ('source/Lib/TLibDecoder/TDecSbac.cpp',
     '''#if ENVIRONMENT_VARIABLE_DEBUG_AND_TEST
  printSBACCoeffData(uiPosLastX,''',
     '''  if (dr_data_on(1))
  {
    unsigned n = 0, l = 0;
    while ((1u << l) < uiWidth) { l++; }
    for (UInt i = 0; i < uiWidth * uiHeight; i++) { n += pcCoef[i] != 0; }
    dr_word(1, (6u << 28) | (unsigned(compID) << 24) | (unsigned(pcCU->getTransformSkip(uiAbsPartIdx, compID) != 0) << 20) | (l << 16) | n);
    const unsigned x = pcCU->getCUPelX() + g_auiRasterToPelX[g_auiZscanToRaster[uiAbsPartIdx]], y = pcCU->getCUPelY() + g_auiRasterToPelY[g_auiZscanToRaster[uiAbsPartIdx]];
    dr_word(1, (x >> pcCU->getPic()->getComponentScaleX(compID)) | ((y >> pcCU->getPic()->getComponentScaleY(compID)) << 16));
    for (UInt i = 0; i < uiWidth * uiHeight; i++) { if (pcCoef[i] != 0) { dr_word(1, i | (unsigned(pcCoef[i]) << 16)); } }
  }
'''),
    ('source/Lib/TLibDecoder/TDecEntropy.cpp', '    // transform_unit begin\n    UInt cbf[MAX_NUM_COMPONENT]={0,0,0};\n',
     '''    if (dr_data_on(1))
    {
      dr_word(1, (8u << 28) | (uiLog2TrafoSize << 16) | (pcCU->isIntra(uiAbsPartIdx) ? unsigned(pcCU->getIntraDir(CHANNEL_TYPE_LUMA, uiAbsPartIdx)) : 0));
      dr_word(1, (pcCU->getCUPelX() + g_auiRasterToPelX[g_auiZscanToRaster[uiAbsPartIdx]]) | ((pcCU->getCUPelY() + g_auiRasterToPelY[g_auiZscanToRaster[uiAbsPartIdx]]) << 16));
    }
'''),
    ('source/Lib/TLibDecoder/TDecCu.cpp', '  isLastCtuOfSliceSegment = xDecodeSliceEnd( pcCU, uiAbsPartIdx );\n',
     '''  if (dr_data_on(1))
  {
    const bool intra = pcCU->isIntra(uiAbsPartIdx);
    unsigned l = 0;
    while ((1u << l) < pcCU->getWidth(uiAbsPartIdx)) { l++; }
    dr_word(1, (7u << 28) | (l << 24) | (unsigned(intra) << 23) | (unsigned(pcCU->getPartitionSize(uiAbsPartIdx)) << 20)
      | (unsigned(pcCU->getCUTransquantBypass(uiAbsPartIdx)) << 19) | (unsigned(pcCU->getIPCMFlag(uiAbsPartIdx)) << 18) | (unsigned(pcCU->getQP(uiAbsPartIdx)) & 255)
      | (intra ? 0u : unsigned(pcCU->isSkipped(uiAbsPartIdx)) << 17));
    dr_word(1, (pcCU->getCUPelX() + g_auiRasterToPelX[g_auiZscanToRaster[uiAbsPartIdx]]) | ((pcCU->getCUPelY() + g_auiRasterToPelY[g_auiZscanToRaster[uiAbsPartIdx]]) << 16));
    if (intra)
    {
      const UInt q = pcCU->getPic()->getNumPartitionsInCtu() >> (2 * uiDepth + 2);
      unsigned w = 0;
      for (UInt i = 0; i < 4; i++) { w |= unsigned(pcCU->getIntraDir(CHANNEL_TYPE_LUMA, uiAbsPartIdx + i * q)) << (8 * i); }
      const unsigned c = pcCU->getIntraDir(CHANNEL_TYPE_CHROMA, uiAbsPartIdx);
      if (pcCU->getIPCMFlag(uiAbsPartIdx))
      {
        unsigned sum[2] = { 0, 0 }, k = 0;
        for (int i = 0; i < 3; i++)
        {
          const Pel *p = pcCU->getPCMSample(ComponentID(i)) + ((pcCU->getPic()->getMinCUWidth() * pcCU->getPic()->getMinCUHeight() * uiAbsPartIdx) >> (i ? 2 : 0));
          const unsigned n = (1u << (2 * l)) >> (i ? 2 : 0);
          for (unsigned j = 0; j < n; j++) { sum[i > 0] += (j + 1 + k) * p[j]; }
          k = i ? n : 0;
        }
        dr_word(1, sum[0]);
        dr_word(1, sum[1]);
      }
      else
      {
        dr_word(1, w);
        dr_word(1, c == DM_CHROMA_IDX ? w & 255 : c);
      }
    }
    for (int k = 0; !intra && k < (pcCU->getPartitionSize(uiAbsPartIdx) == SIZE_2Nx2N ? 1 : pcCU->getPartitionSize(uiAbsPartIdx) == SIZE_NxN ? 4 : 2); k++)
    {
      Int pw = 0, ph = 0;
      UInt at = 0;
      TComDataCU *sub = m_ppcCU[uiDepth];
      sub->copySubCU(pcCU, uiAbsPartIdx);
      sub->getPartIndexAndSize(k, at, pw, ph);
      at += uiAbsPartIdx;
      const unsigned dir = pcCU->getInterDir(at);
      dr_word(1, (9u << 28) | unsigned(pw) | (unsigned(ph) << 8) | (unsigned(pcCU->getMergeFlag(at)) << 16) | ((pcCU->getMergeFlag(at) ? unsigned(pcCU->getMergeIndex(at)) : 0u) << 17) | (dir << 20));
      dr_word(1, (pcCU->getCUPelX() + g_auiRasterToPelX[g_auiZscanToRaster[at]]) | ((pcCU->getCUPelY() + g_auiRasterToPelY[g_auiZscanToRaster[at]]) << 16));
      for (int x = 0; x < 2; x++)
      {
        if (!((dir >> x) & 1)) { continue; }
        const TComCUMvField *m = pcCU->getCUMvField(RefPicList(x));
        if (!pcCU->getMergeFlag(at)) { dr_word(1, unsigned(m->getMvd(at).getHor() & 65535)); dr_word(1, unsigned(m->getMvd(at).getVer() & 65535)); }
        dr_word(1, unsigned(m->getRefIdx(at)) | ((pcCU->getMergeFlag(at) ? 0u : unsigned(pcCU->getMVPIdx(RefPicList(x), at))) << 8));
        dr_word(1, unsigned(m->getMv(at).getHor() & 65535));
        dr_word(1, unsigned(m->getMv(at).getVer() & 65535));
      }
    }
  }
'''),
]


def run(cmd, **k):
    r = subprocess.run(cmd, **k)
    if r.returncode != 0:
        raise SystemExit('h265_hm: failed: ' + ' '.join(cmd))
    return r


def program(name):
    p = os.path.join(HM, 'bin', name)
    if not os.path.exists(p):
        raise SystemExit('h265_hm: no %s: run `scripts/refs/h265_hm.py build` first' % os.path.relpath(p, ROOT))
    return p


def recipe():
    """what the two programs are made of: the commit, and every line this script puts into it"""
    return hashlib.sha256(repr((COMMIT, OPEN, PRINTS, BLOCKS)).encode()).hexdigest() + '\n'


def current(at):
    """whether the programs in the directory `at` are those `build` makes now"""
    p = os.path.join(at, 'made-by')
    return os.path.exists(p) and open(p).read() == recipe()


def build():
    if not os.path.isdir(HM):
        run(['git', 'clone', '-q', '-c', 'advice.detachedHead=false', '--depth', '1', '--branch', TAG, URL, HM])
    head = run(['git', '-C', HM, 'rev-parse', 'HEAD'], stdout=subprocess.PIPE).stdout.decode().strip()
    if head != COMMIT:
        raise SystemExit('h265_hm: ref/hm is at %s, not %s (%s)' % (head, COMMIT, TAG))
    text = run(['git', '-C', HM, 'show', 'HEAD:' + HEADER], stdout=subprocess.PIPE).stdout.decode('latin-1')
    at = text.index('class TComCodingStatisticsClassType')
    text = text[:at] + OPEN + '\n' + text[at:]
    for head_re, line in PRINTS:
        text, n = re.subn(head_re, lambda m, line=line: m.group(0) + line, text)
        if n != 1:
            raise SystemExit('h265_hm: %d places for %s' % (n, head_re[:60]))
    text = text.replace('#include <stdio.h>', '#include <stdio.h>\n#include <stdlib.h>', 1)
    files = {HEADER: text}
    for name, before, line in BLOCKS:
        if name not in files:
            files[name] = run(['git', '-C', HM, 'show', 'HEAD:' + name], stdout=subprocess.PIPE).stdout.decode('latin-1').replace('\r\n', '\n')
        if files[name].count(before) != 1:
            raise SystemExit('h265_hm: %d places in %s for %s' % (files[name].count(before), name, before[:60]))
        line = '#if RExt__DECODER_DEBUG_BIT_STATISTICS   %s\n%s#endif\n' % (MARK, line)
        files[name] = files[name].replace(before, line + before)
    for name, text in files.items():
        path = os.path.join(HM, name)
        if open(path, encoding='latin-1').read() != text:   # (left alone when it is so: nothing to build again)
            open(path, 'w', encoding='latin-1').write(text)
    mark = os.path.join(HM, 'bin', 'made-by')
    if os.path.exists(mark):   # (a build that breaks off leaves programs that nobody vouches for)
        os.remove(mark)
    run(['cmake', '-S', HM, '-B', BUILD, '-DCMAKE_BUILD_TYPE=Release'], stdout=subprocess.DEVNULL)
    jobs = os.environ.get('HM_JOBS', str(max(1, (os.cpu_count() or 2) // 2)))
    run(['nice', 'make', '-C', BUILD, '-j' + jobs, 'TAppDecoder', 'TAppDecoderAnalyser'], stdout=subprocess.DEVNULL)
    with open(mark, 'w') as f:
        f.write(recipe())
    print('h265_hm: built ' + ' and '.join(os.path.relpath(program(n), ROOT)
                                            for n in ('TAppDecoderStatic', 'TAppDecoderAnalyserStatic')))


def trace(stream, **out):
    run([program('TAppDecoderAnalyserStatic'), '-b', stream, '-d', '0'], stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, env=dict(os.environ, **out))


def lps_table():
    """Table 9-52's columns: for each quarter of the range, the values rangeTabLps takes there"""
    if not os.path.exists(SPEC):
        raise SystemExit('h265_hm: no %s (see the head of this script)' % os.path.relpath(SPEC, ROOT))
    lines = [x.strip() for x in open(SPEC, encoding='utf-8')]
    at = [i for i, x in enumerate(lines) if x.startswith('Table 9-52') and '....' not in x]
    cells = []
    for x in lines[at[-1] + 1:]:
        if x.startswith('Table 9-53'):
            break
        if re.fullmatch(r'\d+', x):
            cells.append(int(x))
    if cells[:8] != [0, 1, 2, 3, 0, 1, 2, 3]:   # the header's qRangeIdx
        raise SystemExit('h265_hm: Table 9-52 begins %s' % cells[:8])
    rows = dict((cells[i], cells[i + 1:i + 5]) for i in range(8, 8 + (64 * 5), 5))
    if sorted(rows) != list(range(64)):
        raise SystemExit('h265_hm: Table 9-52 has rows %s' % sorted(rows))
    return [set(row[q] for row in rows.values()) for q in range(4)]


def hold(lines, cols):
    """(faults, bins, reads past the contexts, header elements, starts of the engine) of a trace's lines"""
    counts = {'c': 0, 'e': 0, 'h': 0}
    trm, bad, rng, starts = None, 0, None, 0
    for line in lines:
        p = line.split()
        if p[0] == '#':
            if p[2] == 'CABAC_TRM_BITS':
                trm = p[1]
            continue
        counts[p[0]] += 1
        if p[0] != 'c':
            continue
        before, after = int(p[2]), int(p[3])
        if before == 512:
            starts, rng = starts + 1, 510
            continue
        bad += before != rng
        if p[1] == trm:
            bad += after != (2 if p[4] == '1' else before - 2)
        else:
            col = cols[(before >> 6) & 3]
            bad += not (after in col or before - after in col)
        while after < 256:
            after <<= 1
        rng = after
    return bad, counts['c'] - starts, counts['e'], counts['h'], starts


def check(stream):
    cols = lps_table()
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'ref')) as d:
        fifo = os.path.join(d, 'bins')
        os.mkfifo(fifo)
        pid = os.fork()
        if pid == 0:
            try:
                trace(stream, HM_BINS=fifo)
                os._exit(0)
            except BaseException:
                os._exit(1)
        with open(fifo) as f:
            bad, bins, reads, heads, starts = hold(f, cols)
        failed = os.waitpid(pid, 0)[1] != 0
    ok = bad == 0 and starts > 0 and not failed
    print('%s: %d bins, %d reads past the contexts, %d header elements, %d starts of the engine: %s' % (
        os.path.basename(stream), bins, reads, heads, starts,
        'OK' if ok else 'HM FAILED' if failed else '%d BAD' % bad))
    return ok


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['build']:
        build()
    elif len(a) == 3 and a[0] == 'trace':
        trace(a[1], HM_BINS=a[2])
    elif len(a) == 4 and a[0] == 'data':
        trace(a[1], HM_DATA=a[2], HM_VALUES=a[3])
    elif len(a) == 3 and a[0] == 'pictures':
        trace(a[1], HM_PICS=a[2])
    elif len(a) == 2 and a[0] == 'check':
        sys.exit(0 if check(a[1]) else 1)
    else:
        raise SystemExit(__doc__)
