#!/usr/bin/env python3
"""scripts/refs/h265_hm.py: HM, the H.265 reference decoder, built here as a judge (0.10.x). Not a port, and nothing of
HM is in this repository: it is cloned into the gitignored ref/ (BSD licence, ref/hm/COPYING), at a pinned commit.

  h265_hm.py build            clone (or check) ref/hm, add the trace, build both programs
  h265_hm.py trace S OUT      decode stream S with the trace on, into OUT (a file or a fifo)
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

WHAT `check` HOLDS, with nothing taken from HM: a decision's range must split into its two parts as Table 9-52 allows for
its quarter (read from the standard's text, build/h265-spec/h265-202601.txt: the PDF of ITU-T H.265 (V11) (01/2026), free
of charge from https://www.itu.int/rec/T-REC-H.265, each page's text as PyMuPDF gives it behind a "<<<PAGE n>>>" line),
and each range must be the last one renormalized: so no bin is missing from the trace and none is there twice."""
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
''' % MARK

# the start of each counting function's body, and what is printed there
PRINTS = [
    (r'static Void IncrementStatisticEP\(const TComCodingStatisticsClassType &stat, const Int numBits, const Int value\)\s*\{',
     ' if (FILE *f = dr_trace_file()) { fprintf(f, "e %d %d %d\\n", int(stat.type), numBits, value); }'),
    (r'static Void IncrementStatisticEP\(const std::string &str, const Int numBits, const Int value\)\s*\{',
     ' if (FILE *f = dr_trace_file()) { fprintf(f, "h %s %d %d\\n", str.c_str(), numBits, value); }'),
    (r'static Void IncrementStatisticEP\(const TChar \*pKey, const Int numBits, const Int value\)\s*\{',
     ' if (FILE *f = dr_trace_file()) { fprintf(f, "h %s %d %d\\n", pKey, numBits, value); }'),
    (r'static Void UpdateCABACStat\(const TComCodingStatisticsClassType &stat, UInt uiRangeBefore, UInt uiRangeAfter, Int val\)\s*\{',
     ' if (FILE *f = dr_trace_file()) { fprintf(f, "c %d %u %u %d\\n", int(stat.type), uiRangeBefore, uiRangeAfter, val); }'),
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


def build():
    if not os.path.isdir(HM):
        run(['git', 'clone', '-q', '-c', 'advice.detachedHead=false', '--depth', '1', '--branch', TAG, URL, HM])
    head = run(['git', '-C', HM, 'rev-parse', 'HEAD'], stdout=subprocess.PIPE).stdout.decode().strip()
    if head != COMMIT:
        raise SystemExit('h265_hm: ref/hm is at %s, not %s (%s)' % (head, COMMIT, TAG))
    path = os.path.join(HM, HEADER)
    text = run(['git', '-C', HM, 'show', 'HEAD:' + HEADER], stdout=subprocess.PIPE).stdout.decode('latin-1')
    at = text.index('class TComCodingStatisticsClassType')
    text = text[:at] + OPEN + '\n' + text[at:]
    for head_re, line in PRINTS:
        text, n = re.subn(head_re, lambda m, line=line: m.group(0) + line, text)
        if n != 1:
            raise SystemExit('h265_hm: %d places for %s' % (n, head_re[:60]))
    text = text.replace('#include <stdio.h>', '#include <stdio.h>\n#include <stdlib.h>', 1)
    if open(path, encoding='latin-1').read() != text:   # (left alone when it is so: nothing to build again)
        open(path, 'w', encoding='latin-1').write(text)
    run(['cmake', '-S', HM, '-B', BUILD, '-DCMAKE_BUILD_TYPE=Release'], stdout=subprocess.DEVNULL)
    jobs = os.environ.get('HM_JOBS', str(max(1, (os.cpu_count() or 2) // 2)))
    run(['nice', 'make', '-C', BUILD, '-j' + jobs, 'TAppDecoder', 'TAppDecoderAnalyser'], stdout=subprocess.DEVNULL)
    print('h265_hm: built ' + ' and '.join(os.path.relpath(program(n), ROOT)
                                            for n in ('TAppDecoderStatic', 'TAppDecoderAnalyserStatic')))


def trace(stream, out):
    run([program('TAppDecoderAnalyserStatic'), '-b', stream, '-d', '0'], stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, env=dict(os.environ, HM_BINS=out))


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
                trace(stream, fifo)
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
        trace(a[1], a[2])
    elif len(a) == 2 and a[0] == 'check':
        sys.exit(0 if check(a[1]) else 1)
    else:
        raise SystemExit(__doc__)
