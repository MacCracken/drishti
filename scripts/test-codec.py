#!/usr/bin/env -S python3 -I
"""scripts/test-codec.py: the suites and fuzz harnesses of one codec, or of all, side by side (0.10.0). CI runs a job for
each codec with it (.github/workflows/ci.yml), so that one codec's tests neither wait for another's nor hide them.

  scripts/test-codec.py GROUP...            core, av1, h264, h265, vp8, vp9, or all  (make test-av1, ...)
  scripts/test-codec.py --suites GROUP...   tests/*.tcyr alone                       (make test)
  scripts/test-codec.py --fuzz GROUP...     tests/*.fcyr alone                       (make fuzz)
  scripts/test-codec.py --list GROUP...     say which, run nothing

A file's codec is its name's first part (av1_enc.tcyr, h265.fcyr). What has no codec's name is core: the shared modules,
and what drives several codecs at once. So every file is in one group, and a new one cannot be in none.
TEST_JOBS: how many at a time (default: the CPU count). Every one runs, whatever fails; the end of a failed one's output
is printed. EXIT: 0 all passed, 1 something failed, or a group has nothing."""
import glob
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
CODECS = ('av1', 'h264', 'h265', 'vp8', 'vp9')
GROUPS = ('core',) + CODECS


def group(path):
    first = re.split(r'[_.]', os.path.basename(path))[0]
    return first if first in CODECS else 'core'


def files(kinds, groups):
    """the files of these kinds in these groups, the largest first: they take longest, and the last to end is short"""
    out = [f for k in kinds for f in glob.glob(os.path.join(ROOT, 'tests', '*.' + k)) if group(f) in groups]
    return sorted(out, key=lambda f: (-os.path.getsize(f), f))


def run(path):
    """(exit code, assertions that passed, seconds, output) of one, by `cyrius test`, which knows both kinds"""
    t = time.monotonic()
    r = subprocess.run(['cyrius', 'test', os.path.relpath(path, ROOT)], cwd=ROOT, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = r.stdout.decode('utf-8', 'replace')
    n = re.findall(r'(\d+) passed, (\d+) failed \(\d+ total\)', out)
    passed = int(n[-1][0]) if n else 0
    # a suite that ends well without having asserted anything has not been one
    return (r.returncode or (0 if passed else 1)), passed, time.monotonic() - t, out


def main(args):
    kinds, listing = ('tcyr', 'fcyr'), False
    if args and args[0] in ('--suites', '--fuzz', '--list'):
        kinds = {'--suites': ('tcyr',), '--fuzz': ('fcyr',)}.get(args[0], kinds)
        listing = args[0] == '--list'
        args = args[1:]
    if not args or any(a not in GROUPS + ('all',) for a in args):
        print('test-codec: which of %s, or all?' % ', '.join(GROUPS))
        return 1
    groups = GROUPS if 'all' in args else tuple(args)
    todo = files(kinds, groups)
    for g in groups:
        if not any(group(f) == g for f in todo) and set(groups) != set(GROUPS):
            print('test-codec: %s has nothing to run' % g)
            return 1
    if listing or not todo:
        print('\n'.join(os.path.basename(f) for f in todo))
        return 0 if todo else 1
    failed, total = [], 0
    with ThreadPoolExecutor(int(os.environ.get('TEST_JOBS') or os.cpu_count() or 1)) as ex:
        for f, (rc, n, secs, out) in zip(todo, ex.map(run, todo)):
            name = os.path.basename(f)
            print('%-6s %-24s %6d assertions %6.1f s' % ('FAILED' if rc else 'ok', name, n, secs), flush=True)
            total += n
            if rc:
                failed.append(name)
                print('\n'.join('    ' + x for x in out.rstrip().split('\n')[-40:]), flush=True)
    print('test-codec %s: %d files, %d assertions, %d failed%s' % (
        ' '.join(args), len(todo), total, len(failed), ': ' + ' '.join(failed) if failed else ''))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
