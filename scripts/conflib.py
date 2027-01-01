"""scripts/conflib.py: what a conformance gate needs whatever it judges: a pinned file fetched once, cases side by side,
a verdict that cannot call nothing a pass, and what two encoders' points say of each other (bd_rate). Used by the gates of
H.265 (0.10.0), VP8 and VP9, by scripts/h264-bd.py and scripts/vpx-bd.py; not run by itself.

A CASE is a function and its arguments; it returns (section, name, verdict, detail) with verdict MATCHED, REGRESSED or
SKIPPED, or None where the section has no such case. What ran but could not be judged is REGRESSED."""
import contextlib
import fcntl
import hashlib
import math
import multiprocessing
import os
import subprocess
import traceback
from concurrent.futures import ProcessPoolExecutor


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


@contextlib.contextmanager
def held(folder, name):
    """one process at a time inside, of all that make folder/name: cases side by side, and other runs"""
    locks = os.path.join(folder, '.locks')   # (they stay: to delete one is to take it from under who waits for it)
    os.makedirs(locks, exist_ok=True)
    with open(os.path.join(locks, name), 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def fetch(folder, name, sha256, url):
    """folder/name, its bytes the pinned ones, downloaded where it is missing: (path, None), or (None, 'skip: ...') when
    it cannot be fetched, or (None, 'bad: ...') when what came is something else. Cases side by side, and other runs,
    may want the same file: one process at a time downloads it, under a lock of the file's own, and the others find it
    there. A whole file is only read, so a cache that needs nothing is not written to."""
    path = os.path.join(folder, name)
    if os.path.exists(path) and sha256_file(path) == sha256:
        return path, None
    with held(folder, name):
        if os.path.exists(path):
            if sha256_file(path) == sha256:
                return path, None
            os.remove(path)
        for old in os.listdir(folder):   # what an interrupted download left: nobody else holds this file's lock
            if old.startswith(name + '.part'):
                os.remove(os.path.join(folder, old))
        part = '%s.part.%d' % (path, os.getpid())
        try:
            r = subprocess.run(['curl', '-fsSL', '--retry', '3', '--max-time', '600', '-o', part, url],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL)
        except OSError as e:
            return None, 'skip: no curl (%s)' % e
        if r.returncode != 0:
            if os.path.exists(part):
                os.remove(part)
            return None, 'skip: %s not fetched (%s)' % (name, r.stderr.strip()[-100:])
        got = sha256_file(part)
        if got != sha256:
            os.remove(part)
            return None, 'bad: %s is not the pinned file (sha256 %s)' % (name, got)
        os.replace(part, path)
        return path, None


_JOBS = []


def _run(i):
    fn, args = _JOBS[i]
    try:
        return fn(*args)
    except (Exception, SystemExit):
        return ('?', ' '.join([fn.__name__] + [str(getattr(a, 'name', a)) for a in args]), 'REGRESSED', 'the case itself failed: ' + traceback.format_exc()[-300:])


def run(jobs, workers):
    """The jobs' results in order, from worker processes forked once the list is made (nothing needs to pickle)."""
    _JOBS[:] = jobs
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('fork')) as ex:
        return list(ex.map(_run, range(len(jobs))))


def verdict(title, results, cases, partial, allow_skip):
    """Print every case and the sum, and return the exit code: 0 every case matched, 1 a regression or nothing judged,
    2 no regression but a skip (0 with allow_skip). cases: {section: how many it has}, held where the whole sections
    ran (partial is None); else partial says what kept this run from being whole."""
    counts = {'MATCHED': 0, 'REGRESSED': 0, 'SKIPPED': 0}
    results = [r for r in results if r is not None]
    for sec, name, v, detail in results:
        counts[v] += 1
        print('%-9s %-7s %-34s %s' % (v, sec, name, detail))
    if partial is None or partial.startswith('sections'):
        for sec, n in cases.items():
            names = [r[1] for r in results if r[0] == sec]
            if len(names) != n or len(set(names)) != n:
                counts['REGRESSED'] += 1
                print('REGRESSED %-7s the section ran %d cases, %d by name, not its %d' % (sec, len(names), len(set(names)), n))
    print('%s: %d matched, %d REGRESSED, %d skipped%s' % (
        title, counts['MATCHED'], counts['REGRESSED'], counts['SKIPPED'], ' (%s alone)' % partial if partial else ''))
    if counts['REGRESSED']:
        return 1
    if not counts['MATCHED']:
        print('%s: nothing was judged' % title)
        return 2 if counts['SKIPPED'] else 1
    if counts['SKIPPED']:
        if allow_skip:
            print('%s: INCOMPLETE (skips accepted)' % title)
            return 0
        return 2
    return 0


def area(xs, ys, lo, hi):
    """The integral from lo to hi of the cubic through the four points ( xs, ys ), by Newton's divided differences."""
    c = list(ys)
    for j in range(1, 4):
        for i in range(3, j - 1, -1):
            c[i] = (c[i] - c[i - 1]) / (xs[i] - xs[i - j])
    poly = [0.0] * 4   # its coefficients, the constant first
    for k in range(3, -1, -1):   # p = p * ( x - xs[ k ] ) + c[ k ]
        poly = [c[k] - xs[k] * poly[0]] + [poly[i - 1] - xs[k] * poly[i] for i in range(1, 4)]
    return sum(a * (hi ** (i + 1) - lo ** (i + 1)) / (i + 1) for i, a in enumerate(poly))


def bd_rate(a, b, k):
    """b's bits against a's at equal PSNR ( column k ), percent: the cubic through log bits over PSNR of each ( four points,
    so it goes through them ), integrated over the PSNRs both reach."""
    pa, pb = [r[k] for r in a], [r[k] for r in b]
    lo, hi = max(min(pa), min(pb)), min(max(pa), max(pb))
    gap = area(pb, [math.log(r[0]) for r in b], lo, hi) - area(pa, [math.log(r[0]) for r in a], lo, hi)
    return (math.exp(gap / (hi - lo)) - 1) * 100
