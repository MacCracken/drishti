#!/usr/bin/env -S python3 -I
"""scripts/tools-test.py — the scripts that check drishti, checked (0.9.8).

A gate that passes when it judged nothing is worse than none, and nothing else here runs the gates' own failure paths.
Each case copies what it needs of the repository into a directory of its own, plants the fault a script is there to
catch, and asks for the red: the exit code, and the words that say why. The sound tree must be green first, or the red
would prove nothing. No case needs the network, a vector, ffmpeg or a compiler (a program the scripts call is a stub,
first in PATH), so all of them run in CI, in seconds; and none can come to need one unseen: PLAIN is all it is given of
the machine's programs, here as there.

Usage: scripts/tools-test.py [REGEX]     (make tools-test; only the cases whose name matches)
Exit 0: every case held; 1 otherwise, or when no case matches.
"""
import contextlib
import functools
import hashlib
import importlib.util
import io
import json
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import traceback
import types
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
CASES = []
# every program of the machine a case may call; what else there is to be is a stub of its own (0.11.0's first CI run:
# a case that asked for ffmpeg held wherever one was installed)
PLAIN = ('awk basename bash cat chmod cmp comm cp cut date diff dirname env expr find flock git grep head ln ls make '
         'md5sum mkdir mkfifo mktemp mv nproc od printf python3 readlink realpath rm rmdir sed seq sh sha256sum sleep sort stat tail '
         'tee test timeout touch tr true uname uniq wc xargs').split()


def case(fn):
    CASES.append(fn)
    return fn


def expect(ok, what):
    if not ok:
        raise AssertionError(what)


class Tree:
    """A directory with copies of some of the repository's files, and stubs of the programs its scripts call."""

    def __init__(self, at, *paths):
        self.at = at
        for p in paths:
            src, to = os.path.join(ROOT, p), os.path.join(at, p)
            os.makedirs(os.path.dirname(to), exist_ok=True)
            if os.path.isdir(src):
                shutil.copytree(src, to)
            else:
                shutil.copy2(src, to)
        self.bin = os.path.join(at, 'stub-bin')
        os.makedirs(self.bin)

    def path(self, *p):
        return os.path.join(self.at, *p)

    def read(self, p):
        with open(self.path(p), encoding='utf-8') as f:
            return f.read()

    def write(self, p, text):
        os.makedirs(os.path.dirname(self.path(p)), exist_ok=True)
        with open(self.path(p), 'w', encoding='utf-8') as f:
            f.write(text)

    def edit(self, p, old, new):
        """The file p with `old`, which it holds once, made `new`."""
        s = self.read(p)
        expect(s.count(old) == 1, '%s holds %r %d times, not once' % (p, old, s.count(old)))
        self.write(p, s.replace(old, new))

    def stub(self, name, body):
        """A program `name`, first in PATH: a shell script."""
        self.write(os.path.join('stub-bin', name), '#!/bin/sh\n' + body)
        os.chmod(os.path.join(self.bin, name), 0o755)

    def run(self, *cmd, env=None, timeout=120):
        """( exit code, what it printed )."""
        e = {k: v for k, v in os.environ.items() if not k.startswith(('H264_CONF_', 'H265_CONF_', 'VP8_CONF_', 'VP9_CONF_', 'CONFORMANCE_', 'BENCH_'))}
        e.update(PATH=self.bin + os.pathsep + e['PATH'], **(env or {}))
        r = subprocess.run(cmd, cwd=self.at, env=e, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout)
        return r.returncode, r.stdout.decode('utf-8', 'replace')

    def green(self, *cmd, **kw):
        rc, out = self.run(*cmd, **kw)
        expect(rc == 0, '%s exits %d on the sound tree: %s' % (cmd[0], rc, out[-600:]))
        return out

    def red(self, says, *cmd, **kw):
        """cmd must fail, and say `says`."""
        rc, out = self.run(*cmd, **kw)
        expect(rc != 0, '%s exits 0: %s' % (cmd[0], out[-600:]))
        expect(says in out, '%s fails without saying "%s": %s' % (cmd[0], says, out[-600:]))
        return out


# ---------------------------------------------------------------- an argument that is refused changes nothing
@case
def bench_only_checked_first(at):
    """h264-bench.py's work directory has BENCH_ONLY in its name, and is deleted at the start (TIDY-5)."""
    t = Tree(at, 'scripts')
    t.stub('cyrius', 'exit 0\n')
    t.write('build/victim/keep-me', '')
    os.makedirs(t.path('build', 'h264-bench'))
    for word in ('/../victim', 'decoed'):
        t.red('BENCH_ONLY is', 'python3', '-I', 'scripts/h264-bench.py', env={'BENCH_ONLY': word})
    expect(os.path.exists(t.path('build', 'victim', 'keep-me')), 'BENCH_ONLY=/../victim deleted a directory')
    expect(sorted(os.listdir(t.path('build'))) == ['h264-bench', 'victim'], 'it left %s' % os.listdir(t.path('build')))


@case
def bd_no_clip(at):
    """h264-bd.py --only with a name no clip has: said before anything is built (TIDY-5)."""
    t = Tree(at, 'scripts')
    t.stub('cyrius', 'touch built; exit 1\n')
    for tool in ('ffmpeg', 'x264', 'h264enc'):
        t.stub(tool, 'exit 1\n')
    t.red('matches no clip', 'python3', '-I', 'scripts/h264-bd.py', '--only', 'nomatch')
    expect(not os.path.exists(t.path('built')), 'it built the driver first')


# ---------------------------------------------------------------- a name defined twice, a module left out
@case
def dup_check(at):
    """dup-check.sh: a second function, global or enum member of one name, however it is written (TIDY-8)."""
    t = Tree(at, 'scripts/dup-check.sh', 'src')
    dup = ('bash', 'scripts/dup-check.sh')
    out = t.green(*dup)
    m = re.search(r'\((\d+) functions, (\d+) globals, (\d+) enum members', out)
    expect(m and min(map(int, m.groups())) > 100, 'it read next to nothing: ' + out)
    sound = t.read('src/ivf.cyr')
    # (the first is as src/h264_trace.cyr has it, which the compiler lets pass without a word)
    for name, more in (('DR_TR_LEN', 'var DR_TR_LEN = 0;'),
                       ('DR_TR_LEN', 'private\nvar DR_TR_LEN = 0;'),
                       ('DR_TR_LEN', 'public var DR_TR_LEN[4];'),
                       ('DR_TR_LEN', 'var DR_X1 = 0; var DR_TR_LEN = 0;'),
                       ('DR_ERR_OOM', 'var DR_ERR_OOM = 9;'),                      # an enum member of src/drishti.cyr
                       ('DR_ERR_OOM', 'enum DrX { DR_X1 = 1; DR_ERR_OOM = 9; }'),
                       ('DR_ERR_OOM', 'const DR_ERR_OOM = 9;'),
                       ('DR_ERR_OOM', 'enum DrX { DR_ERR_OOM; DR_X1 = 1; }'),               # (a member without a value)
                       ('DR_ERR_OOM', 'enum DrX { DR_X1, DR_ERR_OOM }'),
                       ('drishti_version', 'fn drishti_version(): i64 { return 1; }'),
                       ('drishti_version', '#inline fn drishti_version(): i64 { return 1; }'),
                       ('drishti_version', '#deprecated("x") #pure pub fn drishti_version(): i64 { return 1; }'),
                       ('drishti_version', '#deprecated ("use f(x)") fn drishti_version(): i64 { return 1; }'),
                       ('drishti_version', 'const fn drishti_version(): i64 { return 1; }'),
                       ('DR_TR_LEN', '#deprecated("use f(x)") var DR_TR_LEN = 0;'),   # (no word from the compiler)
                       ('DR_X1', 'fn dr_x(): i64 { return "}{\\"".len; }  # {\nvar DR_X1 = 1;\nvar DR_X1 = 1;')):
        t.write('src/ivf.cyr', sound + '\n' + more + '\n')
        t.red('  %s: ' % name, *dup)
    t.write('src/ivf.cyr', sound + '\nfn dr_x(): i64 { var DR_ERR_OOM = 1; return 0; }\n')   # a local is no such thing
    t.green(*dup)
    t.write('src/ivf.cyr', sound + '\n# fn drishti_version(): i64 { return 1; }\n')   # nor is a comment
    t.green(*dup)
    t.write('src/ivf.cyr', sound + '\nfn dr_x(): i64 { return 0;\n')
    t.red('do not balance', *dup)
    # and one that nothing names, where there is more than src to ask
    t.write('src/ivf.cyr', sound)
    for d in ('tests', 'programs', 'docs'):
        os.symlink(os.path.join(ROOT, d), t.path(d))
    for f in os.listdir(os.path.join(ROOT, 'scripts')):
        if f != 'dup-check.sh':
            os.symlink(os.path.join(ROOT, 'scripts', f), t.path('scripts', f))
    t.green(*dup)
    t.write('src/ivf.cyr', sound + '\nfn dr_nobody_' + 'asks(): i64 { return 0; }\n')
    t.red('  dr_nobody_' + 'asks: fn src/ivf.cyr:', *dup)


@case
def heads_check(at):
    """heads-check.py: a module that takes from another than its head names, or from none that it names (0.11.10)."""
    t = Tree(at, 'scripts/heads-check.py', 'src')
    heads = ('python3', '-I', 'scripts/heads-check.py')
    out = t.green(*heads)
    expect(re.search(r'ok \((\d+) modules', out) and int(re.search(r'\((\d+)', out)[1]) > 40, 'it read next to nothing: ' + out)
    for f, old, new, said in (
            ('vp8_mode', 'src/frame.cyr (dr_clip3),', '', 'takes dr_clip3 from src/frame.cyr, and'),
            ('vp8_ftx', 'Depends on src/vp8_recon.cyr', 'Depends on src/rc.cyr, src/vp8_recon.cyr', 'nothing from it'),
            ('vp9_enc', ', and src/vp9_enc_p.cyr and\n', ', and\n', 'from src/vp9_enc_p.cyr, a later module'),
            ('vp9_look', 'Depends on', 'It uses', 'takes DR_ERR_BOUNDS from src/drishti.cyr'),
            ('ivf', '\nenum DrIvfLimits {', '\nfn dr_x(): i64 { return vp8_mv(1, 2); }\nenum DrIvfLimits {', 'from src/vp8_mode.cyr, a later')):
        sound = t.read('src/%s.cyr' % f)
        expect(sound.count(old) == 1, '%s.cyr has no longer one %r' % (f, old))
        t.write('src/%s.cyr' % f, sound.replace(old, new))
        t.red(said, *heads)
        t.write('src/%s.cyr' % f, sound)
    t.write('src/ivf.cyr', t.read('src/ivf.cyr') + '\n# vp8_mv is another family\'s\n')   # a comment takes nothing
    t.green(*heads)


@case
def dist_check(at):
    """dist-check.sh: a module wired in src/main.cyr and not in cyrius.cyml, or out of order there, or in neither; a
    stale bundle; one that uses names it does not define (TIDY-1)."""
    t = Tree(at, 'scripts/dist-check.sh', 'src', 'cyrius.cyml')
    sound = "echo '  current: dist/drishti.cyr'\n"
    t.stub('cyrius', sound)
    check = ('bash', 'scripts/dist-check.sh')
    t.green(*check)
    toml, wiring = t.read('cyrius.cyml'), t.read('src/main.cyr')
    line = '    "src/h264_deblock.cyr",\n'
    t.edit('cyrius.cyml', line, '')
    t.red('< src/h264_deblock.cyr', *check)
    before = '    "src/h264_ftx.cyr",\n'
    t.write('cyrius.cyml', toml.replace(line, '').replace(before, line + before))
    t.red('in the same order', *check)
    t.write('cyrius.cyml', toml.replace(line, line * 2))
    t.red('in the same order', *check)
    t.write('cyrius.cyml', toml.replace(line, ''))
    t.edit('src/main.cyr', 'include "src/h264_deblock.cyr"\n', '')
    t.red('> src/h264_deblock.cyr', *check)
    t.write('cyrius.cyml', toml)
    t.write('src/main.cyr', wiring)
    t.stub('cyrius', "echo 'warn: distlib: dist/.check-drishti.cyr: 3 name(s) still undefined after ...'\n" + sound)
    t.red('a consumer cannot build with it', *check)
    t.stub('cyrius', "echo '  STALE: dist/drishti.cyr'; exit 1\n")
    t.red('did not find dist/drishti.cyr current', *check)
    t.stub('cyrius', 'exit 0\n')
    t.red('did not find dist/drishti.cyr current', *check)


@case
def version_check(at):
    """version-check.sh: a version that one file has otherwise, and a workflow that installs another toolchain than the
    pinned one (TIDY-3)."""
    files = ('VERSION', 'cyrius.cyml', 'CHANGELOG.md', 'README.md', 'src', 'docs/development/state.md', '.github/workflows')
    t = Tree(at, 'scripts/version-check.sh', *files)
    check = ('bash', 'scripts/version-check.sh')
    t.green(*check)
    now = t.read('VERSION').strip()
    pinned = 'cyrius/$CYRIUS_VERSION/scripts'
    for p, old, new, says in (
            ('VERSION', now, now + '9', 'missing from CHANGELOG.md'),
            ('CHANGELOG.md', '## [%s]' % now, '## [0.0.1]', 'missing from CHANGELOG.md'),
            ('README.md', '## Status — ' + now, '## Status — 0.0.1', "README.md's status heading"),
            ('README.md', '## Status — ' + now, '## News', "README.md's status heading"),
            ('README.md', ' × `src/h265_*.cyr`', '0 × `src/h265_*.cyr`', 'src/h265_*.cyr'),
            ('README.md', ' × `src/vp9*.cyr`', '0 × `src/vp9*.cyr`', 'src/vp9*.cyr'),
            ('cyrius.cyml', '"src/ivf.cyr",', '', "state.md's Source heading"),
            ('docs/development/state.md', '| `src/ivf.cyr`', '| `src/fvi.cyr`', "state.md's Source table"),
            ('src/drishti.cyr', 'fn drishti_version(', 'fn drishti_edition(', 'could not read'),
            ('.github/workflows/ci.yml', pinned, 'cyrius/main/scripts', 'takes the toolchain from elsewhere'),
            ('.github/workflows/release.yml', pinned, 'cyrius/6.7.24/scripts', 'takes the toolchain from elsewhere'),
            ('.github/workflows/release.yml', 'CYRIUS_VERSION="$CYRIUS_VERSION" sh', 'CYRIUS_VERSION=6.7.24 sh',
             'takes the toolchain from elsewhere'),
            ('.github/workflows/ci.yml', pinned, 'patra/main/scripts', 'does not fetch the installer')):
        sound = t.read(p)
        t.edit(p, old, new)
        t.red(says, *check)
        t.write(p, sound)
    t.green(*check)


@case
def workflow_rights(at):
    """.github/workflows: every workflow may only read, but for the release job; no checkout leaves its token behind;
    every action is pinned to a commit (TIDY-3)."""
    at = os.path.join(ROOT, '.github', 'workflows')
    for f in sorted(os.listdir(at)):
        with open(os.path.join(at, f), encoding='utf-8') as s:
            text = re.sub(r'(?m)[ ]*(?:^|[ ])#.*$', '', s.read())
        top, jobs = text.split('\njobs:\n')
        expect(re.search(r'(?m)^permissions:\n  contents: read\n(?! )', top), f + ' does not open with contents: read')
        writes = re.findall(r'(?m)^ +[a-z-]+: write(?:-all)?$', text)
        release = jobs[jobs.index('\n  release:\n'):] if f == 'release.yml' else ''
        expect(writes == (['      contents: write'] if release else []), '%s may write: %s' % (f, writes))
        expect('permissions:\n      contents: write\n' in release or not release, 'the release job may not write')
        uses = re.findall(r'(?m)^ +- uses: (\S+)$((?:\n {8,}.*)*)', jobs) + re.findall(r'(?m)^ {8}uses: (\S+)$()', jobs)
        loose = [u for u, _ in uses if not re.search(r'@[0-9a-f]{40}$', u)]
        expect(not loose, '%s: an action that is not pinned: %s' % (f, loose))
        for u, more in uses:
            if u.startswith('actions/checkout@'):
                expect('persist-credentials: false' in more, f + ': a checkout keeps its token')


# ---------------------------------------------------------------- each codec by itself
@case
def each_codec_by_itself(at):
    """test-codec.py: every suite and harness is in one group, and CI has a job for each group; a suite that fails, or
    asserts nothing, fails its group and is named, and the others run all the same."""
    t = load('test-codec.py')
    every = [f for f in os.listdir(os.path.join(ROOT, 'tests')) if f.endswith(('.tcyr', '.fcyr'))]
    listed = [os.path.basename(f) for g in t.GROUPS for f in t.files(('tcyr', 'fcyr'), (g,))]
    expect(sorted(listed) == sorted(every), 'in no group, or in two: %s' % (set(every) ^ set(listed) or 'a file twice'))
    expect([t.group(f) for f in ('av1_enc.tcyr', 'h265.fcyr', 'av1.tcyr', 'av2_new.tcyr', 'bits.tcyr')]
           == ['av1', 'h265', 'av1', 'core', 'core'], 'the groups')
    with open(os.path.join(ROOT, '.github', 'workflows', 'ci.yml'), encoding='utf-8') as f:
        ci = f.read()
    parts = re.findall(r'(?m)^        part: \[(.*)\]$', ci)
    expect(len(parts) == 1 and parts[0].split(', ') == ['checks'] + list(t.GROUPS), 'the jobs of CI: %s' % parts)
    expect('run: make "test-$PART"\n' in ci and "if: matrix.part != 'checks'" in ci, 'CI does not run a part of its own')
    expect('run: make programs\n' in ci and 'run: make lint fmt-check vet\n' in ci, 'CI does not compile the programs, or lint')
    steps = re.split(r'(?m)^      - (?=name|uses)', ci)[1:]   # a step whose part there is not is skipped, and the job green
    odd = [x.split('\n')[0] for x in steps if re.search(r'(?m)^        if: ', x) and not re.search(r"(?m)^        if: matrix\.part (==|!=) 'checks'$", x)]
    expect(not odd, 'steps of no part of CI: %s' % odd)
    tree = Tree(at, 'scripts/test-codec.py')
    for f in ('av1_a.tcyr', 'av1_b.tcyr', 'av1_c.fcyr', 'h264.tcyr', 'odd.tcyr'):
        tree.write('tests/' + f, '')
    tree.stub('cyrius', 'echo "$2" >> ran; case "$2" in *_a.*) echo "0 passed, 1 failed (1 total)"; exit 1;; *odd*) exit 0;; esac\n'
              'echo "3 passed, 0 failed (3 total)"\n')
    run = lambda *a: ('python3', '-I', 'scripts/test-codec.py') + a
    out = tree.red('1 failed: av1_a.tcyr', *run('av1'))
    expect('6 assertions' in out and len(tree.read('ran').split()) == 3, 'the others of the group: ' + out)
    expect('h264: 1 files, 3 assertions, 0 failed' in tree.green(*run('h264')), 'another codec is not held up')
    tree.red('1 failed: odd.tcyr', *run('core'))
    tree.red('h265 has nothing to run', *run('h265'))
    tree.red('which of core, av1', *run('av2'))
    tree.red('2 failed: ', *run('--suites', 'all'))
    expect('1 files, 3 assertions' in tree.green(*run('--fuzz', 'all')), 'the harnesses alone')


# ---------------------------------------------------------------- a reference that is not there
@case
def programs_compile(at):
    """make programs, which nothing else of CI does: red when a program, a bench or the gate's traced build does not compile, and
    it says which."""
    t = Tree(at, 'Makefile')
    for f in ('programs/a.cyr', 'programs/h265-conformance.cyr', 'programs/vp8-conformance.cyr', 'programs/vp9-conformance.cyr', 'tests/b.bcyr'):
        t.write(f, '')
    t.stub('cyrius', 'case "$*" in *"$BREAK"*) echo no; exit 1;; esac\n')
    make = ('make', 'programs', 'CYRIUS=cyrius')
    t.green(*make, env={'BREAK': 'nothing'})
    for f in ('programs/a.cyr', 'tests/b.bcyr', '-D H265_TRACE_BINS programs/h265-conformance.cyr', '-D VBOOL_TRACE programs/vp8-conformance.cyr',
              '-D VBOOL_TRACE programs/vp9-conformance.cyr'):
        t.red('programs: %s does not build' % f, *make, env={'BREAK': f})


@case
def oom_reference(at):
    """oom-sweep.sh: the fault-free decode must equal every line of an md5 file that says something (TIDY-7)."""
    t = Tree(at, 'scripts/oom-sweep.sh')
    # a harness of two allocations and three units, the second without an output
    t.write('build/drishti-conformance', '''#!/bin/sh
k=$(cat build/conformance-input.oom)
echo "oom: fail-at $k allocations 2"
printf a > build/conformance-out-1.yuv
if [ "$k" = 0 ]; then printf b > build/conformance-out-3.yuv; else echo "frame 2 DECODE-FAILED err=9"; exit 1; fi
''')
    os.chmod(t.path('build/drishti-conformance'), 0o755)
    t.write('s.ivf', 'x')
    a, b = '0cc175b9c0f1b6a831c399e269772661', '92eb5ffee6ae2fec3ad71c777531578f'   # md5 of 'a' and 'b'
    sweep = ('bash', 'scripts/oom-sweep.sh', 'sweep', 's', 's.ivf', 'full', '')
    for text in ('%s\n-\n%s\n' % (a, b), '%s\n-\n%s' % (a, b)):
        t.write('s.md5', text)
        expect('N=2 runs=2 OOM=2' in t.green(*sweep, 's.md5'), 'the sound sweep says something else')
    for text in ('', '-\n', a + '\n', '%s\n-\n' % a, '%s\n-\n%s\n' % (a, a), '%s\n%s\n%s\n' % (a, b, b),
                 '%s\n-\n%s\n%s\n' % (a, b, a)):
        t.write('s.md5', text)
        t.red('BASELINE-MISMATCH', *sweep, 's.md5')
    t.write('s.md5', '%s\n-\n%s\n' % (a, b))
    t.red('BASELINE-MISMATCH', *sweep, 'no-such.md5')
    t.edit('build/drishti-conformance', 'allocations 2', 'allocations 0')   # no allocation to fail: nothing was tried
    t.red('N=0 runs=0', *sweep, 's.md5')


# ---------------------------------------------------------------- a table and the script that makes it
@case
def jvt_manifest_header(at):
    """tests/h264/jvt.tsv opens with the lines its generator prints (TIDY-14)."""
    t = Tree(at, 'scripts', 'tests/h264/jvt.tsv')
    os.makedirs(t.path('zips'))
    make = ('python3', '-I', 'scripts/h264-jvt-manifest.py', 'zips', '/dev/null')
    printed = [line for line in t.red('NOT WHOLE: 0 zips', *make).splitlines() if line.startswith('#')]
    head = [line for line in t.read('tests/h264/jvt.tsv').splitlines() if line.startswith('#')]
    expect(printed == head, 'the generator prints %s' % [line for line in printed if line not in head])
    # a zip it cannot tell the stream of is left out, and that is no success
    with zipfile.ZipFile(t.path('zips', 'two.zip'), 'w') as z:
        z.writestr('a.264', 'x')
        z.writestr('b.264', 'x')
    t.red('left out: two', *make)


# ---------------------------------------------------------------- what cannot be made again
@case
def clean_spares_the_caches(at):
    """make clean deletes what the build makes again, and leaves the vectors, the standards and what a person put in
    build/; distclean deletes it all, but not what a link in it points to (TIDY-6)."""
    t = Tree(at, 'Makefile')
    kept = ['vectors/v.ivf', 'vectors/invalid/i.ivf', 'h264-vectors/v.zip', 'h264-spec/h264-202606.txt', 'spec-dl/a.md',
            'fuzz/found-1.ivf', 'departures/cache.json', 'h264-review-093/tool.py', 'notes.log']
    made = ['drishti-smoke', 'drishti-h264-enc', 'conformance/src.yuv', 'conformance/par/c1/x', 'conformance-input.ivf',
            'conformance-out-1.yuv', 'h264-conformance/decode/x', 'h264-bd/1/x', 'h264-bench/x', 'h264-benchdecode/x',
            'bench/x', 'bench-vpx.x/build/bench-input.ivf', 'vpx-bd/x/in.yuv', 'vp8-conformance/x', 'vp9-conformance/x', 'oom/sites.txt', 'enc-out.ivf', 'h264-out.yuv', 'h264-enc.264', 'tools-test.x/y'] + [
        'h265-%s' % x for x in ('conformance/x', 'input.265', 'trace.txt', 'sums.txt', 'data.bin', 'pictures.txt', 'out.yuv', 'out2.yuv',
                              'words', 'check', 'highest', 'again')]
    for name in sorted(x for x in os.listdir(os.path.join(ROOT, 'programs')) if x.startswith(('vp8', 'vp9'))):   # (whatever the drivers of these two read and write)
        with open(os.path.join(ROOT, 'programs', name)) as f:
            made += set(re.findall(r'"build/([\w.-]+)"', f.read())) - set(made)
    for p in kept + made:
        t.write(os.path.join('build', p), '')
    t.write('elsewhere/v.zip', '')
    os.symlink('../elsewhere', t.path('build', 'link'))
    t.green('make', 'clean')
    lost = [p for p in kept if not os.path.exists(t.path('build', p))]
    left = [p for p in made if os.path.exists(t.path('build', p))]
    expect(not lost and not left, 'clean deleted %s and left %s' % (lost, left))
    t.green('make', 'distclean')
    expect(not os.path.exists(t.path('build')) and os.path.exists(t.path('elsewhere', 'v.zip')), 'distclean')


@case
def examples_name_each_family(at):
    """docs/examples/README.md names a program that turns a stream of each family that decodes into pictures, by a link that
    leads somewhere."""
    with open(os.path.join(ROOT, 'docs', 'examples', 'README.md')) as f:
        rows = re.findall(r'^\| an? (AV1|H\.26\d)[^|]*\| (?:raw pictures|a raw file a picture) \| \[`[^`]*`\]\(([^)]*)\)', f.read(), re.M)
    expect([k for k, _ in rows] == ['AV1', 'H.264', 'H.265'], 'the families with a decoding program: %s' % rows)
    lost = [p for _, p in rows if not os.path.exists(os.path.join(ROOT, 'docs', 'examples', p))]
    expect(not lost, 'no such program: %s' % lost)


@case
def spec_text_pinned(at):
    """h264-spec-text.py: a text that is not the pinned one is not used, nor made of another PDF; the gate's cases that
    read it are skipped without it, and fail on another (TIDY-6)."""
    t = Tree(at, 'scripts/h264-spec-text.py', 'scripts/conformance-h264.py', 'tests/h264/jvt.tsv')
    make = ('python3', '-I', 'scripts/h264-spec-text.py')
    t.red('https://www.itu.int/rec/T-REC-H.264', *make)
    t.write('build/h264-spec/h264-202606.pdf', 'no pdf')
    t.red('another edition', *make)
    g = load('conformance-h264.py')
    g.ROOT = at
    case = ('p-x', 'BA1_Sony_D', 0, 0, 0, 40)
    got = g.port_case(*case)
    expect(got[2] == 'SKIPPED' and 'scripts/h264-spec-text.py' in got[3], 'without the text: %s' % (got,))
    t.write('build/h264-spec/h264-202606.txt', 'half of it')
    expect(g.port_case(*case)[2] == 'REGRESSED', 'with another text: %s' % (g.port_case(*case),))
    expect(g.rate_port_case('r-x')[2] == 'REGRESSED', 'with another text: %s' % (g.rate_port_case('r-x'),))
    t.red('another edition', *make)


@case
def spec_text_pinned_h265(at):
    """h265-spec-text.py, the same of H.265's; and conformance-h265.py stops over another text before it judges by it."""
    t = Tree(at, 'scripts/h264-spec-text.py', 'scripts/h265-spec-text.py')
    make = ('python3', '-I', 'scripts/h265-spec-text.py')
    t.red('https://www.itu.int/rec/T-REC-H.265', *make)
    t.write('build/h265-spec/h265-202601.pdf', 'no pdf')
    t.red('another edition', *make)
    t.write('build/h265-spec/h265-202601.txt', 'half of it')
    t.red('h265-spec-text: ', *make)
    g = load('conformance-h265.py')
    g.WORK, g.HM = at, os.path.join(at, 'no-hm')
    g.PROG = g.PROG_BINS = g.PROG_PICTURES = g.PROG_DECODE = os.path.join(at, 'built')
    g.subprocess = types.SimpleNamespace(run=lambda *a, **k: open(g.PROG, 'w').close() or types.SimpleNamespace(returncode=0, stdout='', stderr=''))
    g.lib.run, whole, asked = lambda jobs, workers: asked.append(1) or [], g.lib.run, []
    text = g.load('h265_spec_text', 'scripts', 'h265-spec-text.py').text
    was, text.TEXT = text.TEXT, t.path('build/h265-spec/h265-202601.txt')
    env = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith('H265_CONF_')}
    try:
        for secs, stops in (('data,random', True), ('data', False)):
            os.environ.update(H265_CONF_SECTIONS=secs, H265_CONF_ONLY='^(NUT_A|random-1$)')
            asked[:] = []
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = g.main()
            expect(stops == ('not the pinned text' in out.getvalue()) and stops != bool(asked) and code == 1, '%s over another text: %s' % (secs, out.getvalue()))
    finally:
        g.lib.run, text.TEXT = whole, was
        for k in ('H265_CONF_SECTIONS', 'H265_CONF_ONLY'):
            os.environ.pop(k, None)
        os.environ.update(env)


# ---------------------------------------------------------------- a port nobody can find
@case
def ports_listed(at):
    """scripts/refs/README.md says of each of H.265's, VP8's and VP9's ports what it covers and what asserts it. (AV1's older
    ones are not all there.)"""
    with open(os.path.join(ROOT, 'scripts', 'refs', 'README.md'), encoding='utf-8') as f:
        rows = re.findall(r'(?m)^\| `(\w+\.py)` \|', f.read())
    ports = [f for f in sorted(os.listdir(os.path.join(ROOT, 'scripts', 'refs'))) if re.fullmatch(r'(h265|vp8|vp9)_\w*ref\.py|vpx_rate_ref\.py', f)]
    expect(len(ports) >= 16, 'scripts/refs holds %d ports of H.265, VP8 and VP9' % len(ports))
    lost = [f for f in ports if rows.count(f) != 1]
    expect(not lost, 'without a row of their own in scripts/refs/README.md: ' + ', '.join(lost))


@case
def guides_name_each_gate(at):
    """docs/guides: whoever changes a codec is told of every gate there is, by name."""
    with open(os.path.join(ROOT, 'Makefile'), encoding='utf-8') as f:
        gates = re.findall(r'(?m)^(conformance[a-z0-9-]*):', f.read())
    expect(len(gates) >= 3, 'the Makefile has the gates %s' % gates)
    for guide in ('verification.md', 'getting-started.md'):
        with open(os.path.join(ROOT, 'docs', 'guides', guide), encoding='utf-8') as f:
            text = f.read()
        lost = [g for g in gates if '`make %s`' % g not in text]
        expect(not lost, 'docs/guides/%s does not name %s' % (guide, ', '.join(lost)))


# ---------------------------------------------------------------- a run that did nothing
@case
def suites_assert(at):
    """`cyrius test` passes a program that exits 0 and never calls assert_summary(), and one of skips alone: no suite
    and no fuzz harness here is either. (One that calls it must have asserted something.)"""
    suites = [f for f in sorted(os.listdir(os.path.join(ROOT, 'tests'))) if f.endswith(('.tcyr', '.fcyr'))]
    expect(len(suites) > 50, 'tests/ holds %d suites' % len(suites))
    for f in suites:
        with open(os.path.join(ROOT, 'tests', f), encoding='utf-8') as s:
            code = re.sub(r'#.*', '', s.read())
        expect('assert_summary();' in code, 'tests/%s does not call assert_summary()' % f)
        expect('assert_skip(' not in code, 'tests/%s skips' % f)


@case
def fuzz_campaign(at):
    """fuzz-campaign.sh: a worker that ends cleanly and decoded other than the mutants it was told to."""
    t = Tree(at, 'scripts/fuzz-campaign.sh')
    os.makedirs(t.path('tests'))
    t.stub('cyrius', 'cp harness.sh "$3"; chmod +x "$3"\n')
    run = ('bash', 'scripts/fuzz-campaign.sh', '2', '30')
    t.write('harness.sh', '#!/bin/sh\nread seed n save < fuzz.cfg; echo "corpus fuzz: $n mutants, 5 mutations"\n')
    t.green(*run)
    for body in ('', 'echo "corpus fuzz: 3 mutants, 5 mutations"', 'echo "corpus fuzz: 0 mutants"'):
        t.write('harness.sh', '#!/bin/sh\n%s\n' % body)
        t.red('0 of 2 workers ended cleanly', *run)
    t.write('harness.sh', '#!/bin/sh\necho "FZBAD x"; echo "corpus fuzz: 30 mutants"\n')
    t.red('FOUND', *run)
    # an encoder's: configurations, and its log is what is kept
    enc = dict(FUZZ_HARNESS='vp9_enc')
    t.write('harness.sh', '#!/bin/sh\nread seed n save < fuzz.cfg; echo "  encoder fuzz: $n configurations, 9 checks"\n')
    t.green(*run, env=enc)
    t.red('0 of 2 workers ended cleanly', *run)
    t.write('harness.sh', '#!/bin/sh\necho "  FZBAD: configuration 7"; echo "encoder fuzz: 30 configurations"\n')
    t.red('found-1.log', *run, env=enc)
    with open(t.path('build/fuzz/found-1.log')) as f:
        expect('configuration 7' in f.read(), 'the log that names it')
    t.red('no harness h264_enc', *run, env=dict(FUZZ_HARNESS='h264_enc'))
    t.write('harness.sh', '#!/bin/sh\nread seed n save < fuzz.cfg; echo "corpus fuzz: $n mutants"\n')
    t.green(*run)
    t.stub('cyrius', 'echo OK\n')                    # (that harness still lies there)
    t.red('the harness did not build', *run, env=dict(FUZZ_HARNESS='vp9'))


# ---------------------------------------------------------------- a decoder that fails
def load(name):
    spec = importlib.util.spec_from_file_location('tested', os.path.join(ROOT, 'scripts', name))
    mod = sys.modules['tested'] = importlib.util.module_from_spec(spec)   # (named, or its worker processes cannot be)
    spec.loader.exec_module(mod)
    return mod


# a server that takes its time: the file of the URL's last part, from ./server, in four pieces; each call is in ./asked
SLOW_CURL = '''while [ $# -gt 0 ]; do case "$1" in -o) out=$2; shift ;; http*) url=$1 ;; esac; shift; done
echo "$url" >> asked
from="server/${url##*/}"
[ -f "$from" ] || exit 22
n=$(wc -c < "$from"); b=$((n / 4 + 1))
: > "$out"
for k in 0 1 2 3; do tail -c +$((k * b + 1)) "$from" | head -c $b >> "$out"; sleep 0.1; done
'''


@case
def one_download_h264(at):
    """conformance-h264.py: processes that want one zip at once download it once, and what an interrupted download left
    goes; a cache that has it is not written to (TIDY-2)."""
    t = Tree(at, 'scripts/conformance-h264.py', 'tests/h264/jvt.tsv')
    t.stub('curl', SLOW_CURL)
    t.write('server/v.zip', 'the zip' * 1000)
    t.write('ask.py', '''
import importlib.util, sys
spec = importlib.util.spec_from_file_location('gate', 'scripts/conformance-h264.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
g.VDIR = 'cache'
print(g.fetch(g.Vector(['v', sys.argv[1], sys.argv[2], '', '', '', '16', '16', 'all'])))
''')
    digest = hashlib.sha256(b'the zip' * 1000).hexdigest()
    t.write('cache/v.zip.part', 'x')
    t.write('cache/v.zip.part.1', 'x')
    ask = 'python3 -I ask.py AVCv1 %s' % digest
    out = t.green('sh', '-c', '%s & %s & %s & wait' % (ask, ask, ask))
    expect(out.count("('cache/v.zip', None)") == 3, 'three asked, and got: ' + out)
    expect(len(t.read('asked').split()) == 1, 'it was downloaded %d times' % len(t.read('asked').split()))
    expect(sorted(os.listdir(t.path('cache'))) == ['.locks', 'v.zip'], 'left: %s' % os.listdir(t.path('cache')))
    shutil.rmtree(t.path('cache', '.locks'))
    t.green('sh', '-c', ask)
    expect(os.listdir(t.path('cache')) == ['v.zip'], 'a cache that had the file was written to')
    # damaged where it lies: fetched anew; not what is pinned, twice: said, and not kept; no folder named: the first
    # that has it; not there: skipped
    t.write('cache/v.zip', 'the zit')
    expect("('cache/v.zip', None)" in t.green('sh', '-c', ask), 'a damaged zip in the cache')
    out = t.green('python3', '-I', 'ask.py', 'AVCv1', '0' * 64)
    expect("(None, 'bad: " in out, 'other bytes than the pinned: ' + out)
    expect(not os.path.exists(t.path('cache', 'v.zip')), 'other bytes than the pinned were kept')
    t.write('asked', '')
    t.green('python3', '-I', 'ask.py', '?', digest)
    expect(t.read('asked').endswith('/AVCv1/v.zip\n'), 'it asked for ' + t.read('asked'))
    os.remove(t.path('cache', 'v.zip'))
    os.remove(t.path('server', 'v.zip'))
    expect("(None, 'skip: " in t.green('sh', '-c', ask), 'a zip that cannot be had')


@case
def one_download_av1(at):
    """conformance.sh: the same of a published vector, its md5 file and an invalid stream (TIDY-2)."""
    t = Tree(at, 'scripts/conformance.sh')
    t.stub('curl', SLOW_CURL)
    fns = re.findall(r'^(?:have|fetch_\w+)\(\) \{(?:.*\}(?:[ ]+#.*)?$|[^\n]*\n(?:.*\n)*?\})',
                     t.read('scripts/conformance.sh'), re.M)
    t.write('fetch.sh', 'set -u; VDIR=cache; AOM_BASE=http://x\n%s\n' % '\n'.join(fns))
    t.write('server/v.ivf', 'the vector' * 1000)
    t.write('server/v.ivf.md5', 'its md5')
    t.write('cache/v.ivf.part', 'x')
    t.write('cache/v.ivf.md5.part.1', 'x')
    ask = '( . ./fetch.sh; %s && echo got )'
    for want in ('fetch_vec v', 'fetch_invalid v.ivf'):
        out = t.green('bash', '-c', ' & '.join([ask % want] * 3) + ' & wait')
        expect(out == 'got\n' * 3, 'three asked for %s, and got: %s' % (want, out))
    asked = t.read('asked').split()
    expect(asked == ['http://x/v.ivf', 'http://x/v.ivf.md5', 'http://x/v.ivf'], 'they were downloaded so: %s' % asked)
    expect(sorted(os.listdir(t.path('cache'))) == ['.locks', 'invalid', 'v.ivf', 'v.ivf.md5'],
           'left: %s' % os.listdir(t.path('cache')))
    for p in ('cache/v.ivf', 'cache/invalid/v.ivf'):
        expect(t.read(p) == t.read('server/v.ivf'), p + ' is not what the server has')
    os.remove(t.path('server', 'v.ivf.md5'))
    os.remove(t.path('cache', 'v.ivf.md5'))
    expect(t.run('bash', '-c', ask % 'fetch_vec v')[0] != 0, 'a vector without its md5 file was called available')


@case
def gate_av1_judges(at):
    """conformance.sh: a program that crashes once its frames are written, a reference that says less than the stream or
    nothing, a filter that matches no case, a run whose every case was skipped: none of them is a pass; and the steps it
    has are the ones it is held to."""
    t = Tree(at, 'scripts/conformance.sh', 'scripts/oom-sweep.sh', 'tests/repro')
    t.stub('cyrius', 'mkdir -p build; cp harness.sh "$3"; chmod +x "$3"\n')
    for tool in ('aomenc', 'aomdec', 'curl', 'ffmpeg'):
        t.stub(tool, 'exit 1\n')
    harness = '''#!/bin/sh
for k in 1 2 3; do echo "frame $k decoded"; printf $k > build/conformance-out-$k.yuv; done
'''
    t.write('harness.sh', harness)
    lines = [hashlib.md5(b'%d' % k).hexdigest() for k in (1, 2, 3)]
    md5 = 'tests/repro/lst-256x256.md5'
    t.write(md5, '\n'.join(lines) + '\n')
    gate = ('bash', 'scripts/conformance.sh')
    for jobs in ('1', '2'):
        one = {'CONFORMANCE_ONLY': 'repro_lst lst-256x256', 'CONFORMANCE_JOBS': jobs}
        t.write('harness.sh', harness)
        t.write(md5, '\n'.join(lines) + '\n')
        expect('matched=3 ' in t.green(*gate, env=one), 'the sound case')
        t.write('harness.sh', harness + 'kill -SEGV $$\n')
        t.red('a crash', *gate, env=one)
        t.write('harness.sh', harness)
        t.write(md5, '\n'.join(lines[:2]) + '\n')
        t.red('3 units, 2 lines of md5s', *gate, env=one)
        t.write('harness.sh', '#!/bin/sh\n')
        t.write(md5, '')
        t.red('it judged nothing', *gate, env=one)
        t.red('matches no case', *gate, env=dict(one, CONFORMANCE_ONLY='no such case'))
        one.update(CONFORMANCE_ONLY='size-16x16$', CONFORMANCE_ALLOW_SKIP='1')
        out = t.red('nothing was judged', *gate, env=one)
        expect('skipped=1 ' in out, 'a vector that cannot be had was not skipped')
    # (a full disk: a case's counts, which the parallel run adds up from files, cannot be written)
    t.edit('scripts/conformance.sh', '> "$CONF_OUT/$CONF_K.cnt"', '> /dev/full')
    t.red('its counts are lost', *gate, env={'CONFORMANCE_ONLY': 'repro_lst lst-256x256', 'CONFORMANCE_JOBS': '2'})
    steps = t.green(*gate, env={'CONFORMANCE_LIST': '1'}).splitlines()
    steps = [line for line in steps if not line.startswith(('---', '===', 'conformance:'))]
    pin = re.search(r'^CONF_STEPS=(\d+)$', t.read('scripts/conformance.sh'), re.M)
    expect(len(steps) == int(pin[1]), 'a run has %d steps, CONF_STEPS says %s' % (len(steps), pin[1]))
    expect(len(set(steps)) == len(steps), 'a step runs twice')


@case
def gate_h264_counts(at):
    """conformance-h264.py: a whole section has its known cases, each once, a skip among them or not; a partial run says
    that it is one; H264_CONF_MEMORY misspelled is refused."""
    def run(verdict, allow=False, only=''):
        g = load('conformance-h264.py')
        g.WORK, g.PROG, g.ENC_PROG = at, os.path.join(at, 'prog'), os.path.join(at, 'enc')
        g.SECTIONS, g.JOBS, g.ALLOW_SKIP, g.ONLY = {'decode'}, 2, allow, re.compile(only)
        g.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(returncode=0))
        names = [v.name for v in g.load_manifest()]
        g.CASES['decode'] = len(names)
        g.jvt_case = lambda v, sec: verdict(names.index(v.name), v.name)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = g.main()
        return rc, out.getvalue()
    sound = lambda k, name: ('decode', name, 'MATCHED', '')
    rc, out = run(sound)
    expect(rc == 0 and ' 0 REGRESSED, 0 skipped (sections decode alone)' in out, 'the sound run: ' + out[-300:])
    rc, out = run(lambda k, name: sound(k, name) if k < 3 else None, only='x')
    expect(rc == 0 and '3 matched' in out and 'H264_CONF_ONLY=x alone' in out, 'a filtered run: ' + out[-300:])
    skip = lambda k, name: ('decode', name, 'SKIPPED', '') if k == 0 else sound(k, name)
    expect(run(skip)[0] == 2 and run(skip, True)[0] == 0, 'a skip')
    for what, verdict in (('a case lost', lambda k, name: sound(k, name) if k else None),
                          ('a case lost beside a skip', lambda k, name: skip(k, name) if k != 5 else None),
                          ('one case twice, another never', lambda k, name: sound(k, name if k else 'BA1_Sony_D'))):
        expect(run(verdict, True)[0] == 1, what + ' passes')
    expect(run(lambda k, name: ('decode', name, 'SKIPPED', ''), True)[0] == 2, 'a run of skips alone passes')
    t = Tree(at, 'scripts/conformance-h264.py', 'tests/h264/jvt.tsv')
    t.red('H264_CONF_MEMORY is all or nothing', 'python3', '-I', 'scripts/conformance-h264.py',
          env={'H264_CONF_MEMORY': 'ALL'})


@case
def gate_without_ffmpeg(at):
    """conformance-h264.py: with no ffmpeg an fftrace case is skipped, and a refs case once drishti's events are the
    port's: one that differs from the port is a regression all the same (TIDY-4). With it, a driver that crashes is."""
    g = load('conformance-h264.py')
    g.WORK = at
    g.shutil = types.SimpleNamespace(which=lambda tool: None, rmtree=shutil.rmtree)
    zipped = os.path.join(at, 'v.zip')
    with zipfile.ZipFile(zipped, 'w') as z:
        z.writestr('v.264', b'\0\0\1\x67')
    v = g.Vector(['v', 'AVCv1', '', 'v.264', '-', '-', '16', '16', 'all', 'in'])
    g.fetch = lambda v: (zipped, None)
    g.run_drishti = lambda wd, stream, trace: (types.SimpleNamespace(returncode=0, stdout=''), None)
    g.ours_elements = lambda trace: [('profile_idc', 66)]
    g.unparsed = lambda v, trace: None
    port = [('refs', (0,), ()), ('list0', ('s0',))]
    g.port_ref_events = lambda trace: port
    g.ours_ref_events = lambda trace: port
    expect(g.jvt_case(v, 'fftrace')[2:] == ('SKIPPED', 'no ffmpeg'), 'fftrace: %s' % (g.jvt_case(v, 'fftrace'),))
    expect(g.jvt_case(v, 'refs')[2] == 'SKIPPED', 'refs: %s' % (g.jvt_case(v, 'refs'),))
    g.ours_ref_events = lambda trace: port[:1]
    expect(g.jvt_case(v, 'refs')[2] == 'REGRESSED', 'refs, drishti not as the port: %s' % (g.jvt_case(v, 'refs'),))
    # with it: the headers alike, and the driver crashed once it had written them
    g.shutil.which = lambda tool: tool
    g.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stderr=''), DEVNULL=0)
    g.ff_trace_elements = g.ours_elements

    def driver(rc):
        def run(wd, stream, trace):
            os.makedirs(os.path.join(wd, 'build'), exist_ok=True)
            open(os.path.join(wd, 'build', 'h264-trace.txt'), 'w').close()
            return types.SimpleNamespace(returncode=rc, stdout=''), None
        g.run_drishti = run
        return g.jvt_case(v, 'fftrace')
    expect(driver(0)[2] == 'MATCHED', 'fftrace: %s' % (driver(0),))
    expect(driver(-11)[2] == 'REGRESSED', 'fftrace, the driver crashed: %s' % (driver(-11),))


# a stand-in for one H.265 stream: an SPS and a slice, as HM's and ffmpeg's readings and drishti's trace have them
SPS265 = [('sps_video_parameter_set_id', 4, 0), ('log2_max_pic_order_cnt_lsb_minus4', 1, 0), ('sps_extension_4bits', 4, 0)]
SLICE265 = [('first_slice_segment_in_pic_flag', 1, 1), ('slice_pic_parameter_set_id', 1, 0), ('slice_qp_delta', 5, -3)]


def judged_h265(at, hm=None, ff=None, mine=None, code=None):
    """the verdicts of conformance-h265.py's sections hm and ff on that stream, some reading of it changed"""
    g = load('conformance-h265.py')
    g.WORK = at
    v = g.Vector('v\t0\tv.bit\t0\t9\t1')
    v.stream = lambda: (b'\0\0\1\x42\1x\0\0\1\x26\1x', None)
    whole = [list(SPS265), list(SLICE265)]

    def placed(unit, end):
        out, pos = [], 16
        for name, n, value in unit:
            out.append((pos, name, n, value))
            pos += n
        return out + ([(pos, end, 1, 1)] if end else [])
    theirs = [placed(SPS265, None), placed(SLICE265, g.ALIGNMENT)]
    own = [[33, [e[:2] + e[3:] for e in theirs[0]], None, [], 0], [19, [e[:2] + e[3:] for e in theirs[1]], code, [], 0]]
    g.hm_units = lambda v, stream: (hm(whole) if hm else whole, None)
    g.ff_units = lambda path: ff(list(zip(('SPS', 'slice'), theirs))) if ff else list(zip(('SPS', 'slice'), theirs))
    g.ours = lambda v, stream, sec: (mine(own) if mine else own, None)
    return [g.case(v, sec)[2:] for sec in ('hm', 'ff')]


@case
def gate_h265_judges(at):
    """conformance-h265.py: drishti's reading equal to both judges' matches, and one that differs from one of them in a
    name, a value, a length, a place, a unit or an error does not; nor does a run in which nothing was compared."""
    os.makedirs(os.path.join(at, 'x'))
    got = judged_h265(at)
    expect([v for v, _ in got] == ['MATCHED', 'MATCHED'], 'the sound reading: %s' % got)

    def changed(u, e, k, value):
        def f(units):
            units = [list(x) for x in units]
            row = list(units[u][1] if isinstance(units[u][0], int) else units[u])
            row[e] = row[e][:k] + (value,) + row[e][k + 1:]
            if isinstance(units[u][0], int):
                units[u][1] = row
            else:
                units[u] = row
            return units
        return f
    for what, sections, args in (
            ('a value HM reads otherwise', 'hm', dict(hm=changed(1, 2, 2, -4))),
            ('a length', 'hm', dict(hm=changed(1, 1, 1, 3))),
            ("the length of a slice's last element", 'hm', dict(hm=changed(1, 2, 1, 6))),
            ('a name', 'hm', dict(hm=changed(0, 1, 0, 'x'))),
            ('a unit HM does not have', 'hm', dict(hm=lambda u: u[:1])),
            ('nothing read by HM', 'hm', dict(hm=lambda u: [])),
            ('nothing read by ffmpeg', 'ff', dict(ff=lambda u: [])),
            ('nothing read by anyone', 'hm ff', dict(hm=lambda u: [], ff=lambda u: [], mine=lambda u: [])),
            ("a value of drishti's", 'hm ff', dict(mine=changed(1, 2, 2, -4))),
            ('a place', 'ff', dict(mine=changed(1, 1, 0, 18))),
            ("where a slice's data begin", 'ff', dict(mine=changed(1, 3, 0, 24))),
            ('a unit drishti does not have', 'hm ff', dict(mine=lambda u: u[:1])),
            ('a unit that does not parse', 'hm ff', dict(code=54))):
        got = dict(zip(('hm', 'ff'), judged_h265(at, **args)))
        for sec in sections.split():
            expect(got[sec][0] == 'REGRESSED', '%s passes in %s: %s' % (what, sec, got[sec]))
    # what is evened out is the judges' ways, and no more: HM's second reading of a picture's first segment, SEI units
    # it keeps back, its hashes byte by byte
    g = load('conformance-h265.py')
    one, two = ('slice', SLICE265), ('slice', SLICE265[:1] + [('slice_pic_parameter_set_id', 3, 1)])
    expect(g.once([one, one, one, two[:1] + (two[1][:1],), two]) == [one, one, two], 'pictures read twice')
    expect(g.once([one, two, one]) == [one, two, one], 'pictures read once')
    expect(g.apart(SLICE265 + [('payload_type', 8, 132)]) == [SLICE265, [('payload_type', 8, 132)]], 'SEI kept back')
    crc = [('hash_type', 8, 1)] + [('picture_crc', 8, b) for b in (1, 2, 3, 4, 5, 6)]
    expect(g.whole_hashes(crc) == [('hash_type', 8, 1)] + [('picture_crc', 16, x) for x in (0x102, 0x304, 0x506)], 'CRCs')


@case
def gate_h265_scope(at):
    """conformance-h265.py: a stream outside the scope matches when each segment is refused for the reason its sets give
    and the table names, and not when one is read, refused for another, or the table says otherwise."""
    g = load('conformance-h265.py')
    g.load('h265_slice_ref', 'scripts', 'refs', 'h265_slice_ref.py')
    g.WORK = at
    unit = sys.modules['h265_slice_ref'].Unit
    stream = b'\0\0\1\x42\1s\0\0\1\x44\1p' + b'\0\0\1\x26\1\xAF\1\1\1\1\1\1\1\1'   # first, no_output 0, PPS 0

    def told(expect_, chroma=2, said='chroma-format', error=7, out=(0, '', 7, 'chroma-format', None)):
        g.decoded = lambda stream, wd: out
        v = g.Beyond('RExt\tv\t0\tv.bit\t%s\t1' % expect_)
        v.stream = lambda: (stream, None)
        sps = unit([(0, 'sps_seq_parameter_set_id', 0), (0, 'chroma_format_idc', chroma)])
        known = dict(zip(g.raw_units(stream), (sps, unit([(0, 'pps_seq_parameter_set_id', 0)]))))
        g.sets_ff = lambda stream, path: known
        g.ours = lambda v, s, sec: ([[33, [], None, [], 0], [34, [], None, [], 0],
                                     [19, [], error, ['# refused ' + said] if error == 7 else [], 0]], None)
        return g.scope_case(v)[2]
    expect(told('chroma-format') == 'MATCHED', 'the sound refusal')
    for what, args in (('another name', dict(said='bit-depth')), ('a slice that is read', dict(error=None)),
                       ('a slice that is broken', dict(error=54)), ('sets that give no reason', dict(chroma=1))):
        expect(told('chroma-format', **args) == 'REGRESSED', what + ' passes')
    for out in ((0, '', 7, 'bit-depth', None), (1, '', 7, 'chroma-format', None), (3, '', 0, 'none', None), (None,) * 4 + ('exit 1',)):
        expect(told('chroma-format', out=out) == 'REGRESSED', 'a streaming decoder that says %s passes' % (out,))
    expect(told('screen-content') == 'REGRESSED', 'a table of another reason passes')
    expect(told('nothing') == 'REGRESSED', 'a table that says there is nothing passes')
    g.sets_ff = lambda stream, path: None
    v = g.Beyond('RExt\tv\t0\tv.bit\tchroma-format\t1')
    v.stream = lambda: (stream, None)
    expect(g.scope_case(v)[2] == 'SKIPPED', 'without ffmpeg')
    off = unit([(0, 'chroma_format_idc', 1), (0, 'sps_scc_extension_flag', 1), (0, 'palette_mode_enabled_flag', 0)])
    expect(g.refusal(off, unit([])) is None, 'an extension with its tools off')


@case
def gate_h265_data(at):
    """conformance-h265.py: the sections of the slices' data match when the words of every segment are HM's, by their number and
    sum, and not when one differs, which is then named, or a segment is missing, or either side could not be judged."""
    g = load('conformance-h265.py')
    ref = g.load('h265_data_ref', 'scripts', 'refs', 'h265_data_ref.py')
    g.WORK, g.HM_KEPT, g.HM = at, os.path.join(at, 'kept'), os.path.join(at, 'hm')
    g.PROG, g.PROG_BINS = os.path.join(at, 'values'), os.path.join(at, 'bins')
    v = g.Vector('v\t0\tv.bit\t0\t9\t1')
    v.stream = lambda: (b'x', None)
    good = [(-1, 0, ref.I, [2 << 28, 7], [5, 6]), (-1, 4, ref.P, [1], []), (0, 0, ref.B, [9], [8])]

    def program(path, body):
        with open(path, 'w') as f:
            f.write('#!/bin/sh\n' + body)
        os.chmod(path, 0o755)

    def told(hm=good, mine=good, errors=0, code=0, hm_code=0, sec='data', v=v):
        """each program writes its sums, and its words where they are asked for"""
        shutil.rmtree(g.HM_KEPT, ignore_errors=True)
        said = [[], []]
        for side, segments in enumerate((hm, mine)):
            for k in (3, 4):
                name = os.path.join(at, 'words-%d-%d' % (side, k))
                with open(name, 'wb') as f:
                    for s_ in segments:
                        f.write(ref.packed([0xFFFFFFFF] + [x & 0xFFFFFFFF for x in s_[:3]] + s_[k]))
                with open(name + '.sums', 'w') as f:
                    for s_ in segments:
                        f.write(' '.join(map(str, s_[:3] + (tuple(map(g.summed, s_[3:])) if side == 0 else (g.summed(s_[k]),)))) + '\n')
                said[side].append(name)
        program(g.HM, '[ -n "$HM_SUMS" ] && cat %s.sums > "$HM_SUMS"\n[ -n "$HM_DATA" ] && cat %s > "$HM_DATA" && cat %s > "$HM_VALUES"\nexit %d\n'
                % (said[0][0], *said[0], hm_code))
        for path, name in ((g.PROG_BINS, said[1][0]), (g.PROG, said[1][1])):
            program(path, 'cat %s.sums > build/h265-sums.txt\n[ -e build/h265-words ] && cat %s > build/h265-data.bin\n'
                    'echo SUMMARY nals=1 errors=%d\nexit %d\n' % (name, name, errors, code))
        return g.case(v, sec)[2:]

    def other(n, k, words):
        return [x[:k] + (words,) + x[k + 1:] if i == n else x for i, x in enumerate(good)]
    expect(told() == ('MATCHED', '3 segments, 7 words'), 'the sound reading: %s' % (told(),))
    for what, args, says in (
            ('a bin', dict(mine=other(0, 3, [2 << 28, 8])), 'POC -1, segment 0, bins: word 1 of 2'),
            ('a value', dict(mine=other(2, 4, [7])), 'POC 0, segment 0, values: word 0 of 1'),
            ('a word less', dict(mine=other(0, 3, [2 << 28])), 'bins: word 1 of 1 (2)'),
            ('a word more, of 0', dict(mine=other(1, 4, [0])), 'POC -1, segment 4, values: word 0 of 1 (0)'),
            ('a segment less', dict(mine=good[:2]), 'drishti no more'),
            ('a segment more', dict(hm=good[:2]), 'no more, drishti'),
            ('a slice of another type', dict(mine=[good[0], (-1, 4, ref.B, [1], []), good[2]]), 'segment 1: (-1, 4, 1), drishti (-1, 4, 0)'),
            ('no slice at all', dict(hm=[], mine=[]), 'cannot judge'),
            ('a segment that does not parse', dict(errors=1), 'errors=1'),
            ('a driver that fails', dict(code=1), 'exit 1'),
            ('an HM that dies', dict(hm_code=1), 'HM stopped')):
        got = told(**args)
        expect(got[0] == 'REGRESSED' and says in got[1], '%s: %s' % (what, got))
    # (where HM's words begin: a mark of all ones, but not a PicOrderCntVal of -1, nor levels that look like one askew)
    raw = ref.packed([0xFFFFFFFF, 0xFFFFFFFF, 0, 2, 0xFFFF0001, 0x0001FFFF, 0xFFFFFFFF, 3, 0, 1])
    expect([x[:3] for x in ref.split(raw)] == [(-1, 0, 2), (3, 0, 1)] and len(ref.split(raw)[0][3]) == 8, 'the segments')
    was = ref.SPEC, ref.Tables, ref.random_stream
    # the random streams: HM must read what was written, too
    ref.SPEC, ref.Tables = g.HM, lambda: None
    wrote = types.SimpleNamespace(words=[2 << 28, 7], values=[5, 6])
    ref.random_stream = lambda seed, tables: (b'%d' % seed, [(0, wrote)], None, None, None)
    one = [(0, 0, ref.I, [2 << 28, 7], [5, 6])]

    def random_():
        return told(hm=one, mine=one, sec='random', v=g.Seeds(0))
    try:
        expect(random_() == ('MATCHED', '10 segments, 40 words'), 'random streams: %s' % (random_(),))
        wrote.values = [5, 7]
        expect(random_() == ('REGRESSED', 'seed 1: HM does not read what was written'), 'written: %s' % (random_(),))
        ref.SPEC = os.path.join(at, 'none')
        expect(random_()[0] == 'SKIPPED', 'without the standard')
    finally:
        ref.SPEC, ref.Tables, ref.random_stream = was   # (the ports of the cases behind this one build on them)
    g.HM = os.path.join(at, 'no-hm')
    expect(g.case(v, 'data')[2] == 'SKIPPED', 'without HM')


@case
def gate_h265_refs(at):
    """conformance-h265.py: the reference pictures match when drishti's marks and lists are the port's, and the port's pictures,
    sub-layers and lists HM's log: one that is not, a picture more or less in the log, or an HM that dies is a regression."""
    g = load('conformance-h265.py')
    g.WORK, g.HM_KEPT, g.HM_PLAIN = at, os.path.join(at, 'kept'), os.path.join(at, 'hm')
    was = {n: sys.modules.get(n) for n in ('h265_slice_ref', 'h265_refs_ref')}
    v = g.Vector('v\t0\tv.bit\t0\t9\t1')
    v.stream = lambda: (b'\0\0\1\x42\1s\0\0\1\x26\1i\0\0\1\x02\2p', None)   # an SPS, an IDR picture, one of sub-layer 1
    port = [[], ['# pic 0 short long before after lt'], ['# pic 4 short 0 long before 0 after lt', '# lists l0 0 l1']]
    log = [(0, 0, 'I', '', ''), (4, 1, 'P', '0 ', '')]

    class Refs:
        drop = False

        def __init__(self, slices):
            self.said = iter(port)

        def unit(self, t, tid, u):
            return next(self.said)
    sys.modules['h265_slice_ref'] = types.SimpleNamespace(I=2, Unit=list)
    sys.modules['h265_refs_ref'] = types.SimpleNamespace(Refs=Refs)
    g.hm_units = lambda v, stream: ([[('sps_video_parameter_set_id', 4, 0)], [('first_slice_segment_in_pic_flag', 1, 1), ('slice_type', 3, 2)],
                                     [('first_slice_segment_in_pic_flag', 1, 1), ('slice_type', 3, 1)]], None)

    def told(mine=port, log=log, code=0):
        shutil.rmtree(g.HM_KEPT, ignore_errors=True)
        with open(g.HM_PLAIN, 'w') as f:
            f.write('#!/bin/sh\n%s\nexit %d\n' % ('\n'.join("echo 'POC %4d TId: %d ( %s-SLICE, QP 30 ) [DT  0.001] [L0 %s] [L1 %s] '" % x for x in log), code))
        os.chmod(g.HM_PLAIN, 0o755)
        g.ours = lambda v, stream, sec: ([[t, [], None, lines, 0] for t, lines in zip((33, 19, 1), mine)], None)
        return g.case(v, 'refs')[2:]
    try:
        expect(told() == ('MATCHED', '5 lines'), 'the sound reading: %s' % (told(),))
        for what, args, says in (
                ('another mark', dict(mine=port[:2] + [[port[2][0].replace('long', '0 long'), port[2][1]]]), 'unit 2: '),
                ('another list', dict(mine=port[:2] + [[port[2][0], '# lists l0 0 0 l1']]), 'unit 2: '),
                ('no picture where there is one', dict(mine=port[:1] + [[]] + port[2:]), 'unit 1: '),
                ('an order count HM has otherwise', dict(log=[log[0], (5,) + log[1][1:]]), 'picture 1: '),
                ('a sub-layer', dict(log=[log[0], (4, 0) + log[1][2:]]), 'picture 1: '),
                ('a list', dict(log=[log[0], log[1][:3] + ('0 0 ', '')]), 'picture 1: '),
                ('a picture HM does not have', dict(log=log[:1]), 'picture 1: no more'),
                ('one the port does not have', dict(log=log + [(8, 0, 'P', '4 ', '')]), 'picture 2: '),
                ('an HM that dies', dict(code=1), 'HM stopped')):
            got = told(**args)
            expect(got[0] == 'REGRESSED' and says in got[1], '%s: %s' % (what, got))
        os.remove(g.HM_PLAIN)
        shutil.rmtree(g.HM_KEPT)
        expect(g.case(v, 'refs')[2] == 'SKIPPED', 'without HM')
    finally:
        for n, m in was.items():
            if m is None:
                del sys.modules[n]
            else:
                sys.modules[n] = m


@case
def gate_h265_wiring(at):
    """conformance-h265.py: what stands between a program and a verdict: how the three others are asked of a damaged stream, a hash
    that one of the judges reads otherwise, a stream with nothing for drishti of which a picture comes out, and what the run's exit
    says of a case that was skipped."""
    g = load('conformance-h265.py')
    t = Tree(at)
    # what HM, ffmpeg and libde265 say of a mutant: each its own file, none of them the last mutant's, and HM's hashes counted
    g.HM_PLAIN = os.path.join(t.bin, 'hm')
    path, was = t.path('m.265'), os.environ['PATH']
    os.environ['PATH'] = t.bin + os.pathsep + was
    try:
        t.stub('hm', 'printf h > "$6"; echo "[MD5:x,(***ERROR***)] Got multiple decoded picture hash [MD5:x,(OK)]"; exit 1\n')
        t.stub('ffmpeg', 'for a; do o=$a; done; printf f > "$o"; echo complains >&2\n')
        t.stub('dec265', 'printf d > "$3"\n')
        expect(g.others(at, path) == ((b'h', 1, 2), (b'f', True), b'd'), 'the three: %s' % (g.others(at, path),))
        for name in ('hm', 'ffmpeg', 'dec265'):
            t.stub(name, 'exit 0\n')
        expect(g.others(at, path) == ((b'', 0, 0), (b'', False), b''), 'the files of the mutant before: %s' % (g.others(at, path),))
    finally:
        os.environ['PATH'] = was
    # a picture's hash is an element like another
    sei = [('hash_type', 8, 0), ('picture_md5', 8, 7)]
    for one, sec in ((dict(hm=lambda u: u + [[('payload_type', 8, 132)] + sei[:1] + [('picture_md5', 8, 8)]]), 0),
                     (dict(ff=lambda u: u + [('SEI', [(16, *sei[0]), (24, 'picture_md5', 8, 8)])]), 1)):
        got = judged_h265(at, mine=lambda u: u + [[40, [(16, 'hash_type', 0), (24, 'picture_md5', 7)], None, [], 0]], **one)[sec]
        expect(got[0] == 'REGRESSED' and 'picture_md5' in got[1], 'a hash that is read otherwise: %s' % (got,))
    # a stream whose base layer has no picture
    g = load('conformance-h265.py')
    g.WORK = at
    v = g.Beyond('SHVC\tv\t0\tv.bit\tnothing\t0')
    v.stream = lambda: (b'\0\0\1\x42\x09s', None)   # (an SPS of layer 1)
    g.ours = lambda v, s, sec: ([[33, [], None, [], 1]], None)
    for out, verdict in (((0, '', 62, 'none', None), 'MATCHED'), ((1, '', 62, 'none', None), 'REGRESSED'), ((0, '', 0, 'none', None), 'REGRESSED')):
        g.decoded = lambda stream, wd: out
        expect(g.scope_case(v)[2] == verdict, 'nothing in the base layer, of which comes %s' % (out,))
    # the exit of a run one of whose cases was skipped
    g.PROG = g.PROG_BINS = g.PROG_PICTURES = g.PROG_DECODE = os.path.join(at, 'built')
    g.HM = os.path.join(at, 'no-hm')
    g.subprocess = types.SimpleNamespace(run=lambda *a, **k: open(g.PROG, 'w').close() or types.SimpleNamespace(returncode=0, stdout='', stderr=''))
    run, g.lib.run = g.lib.run, lambda jobs, workers: [('hm', 'a', 'MATCHED', ''), ('hm', 'b', 'SKIPPED', 'no HM')]
    env = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith('H265_CONF_')}
    try:
        for allow, want in ((None, 2), ('0', 2), ('1', 0)):
            os.environ.update(H265_CONF_ONLY='^NUT_A', H265_CONF_SECTIONS='hm', **({} if allow is None else {'H265_CONF_ALLOW_SKIP': allow}))
            with contextlib.redirect_stdout(io.StringIO()):
                code = g.main()
            expect(code == want, 'a skip, H265_CONF_ALLOW_SKIP %s: exit %s' % (allow, code))
    finally:
        g.lib.run = run
        for k in ('H265_CONF_ONLY', 'H265_CONF_SECTIONS', 'H265_CONF_ALLOW_SKIP'):
            os.environ.pop(k, None)
        os.environ.update(env)


@case
def gate_h265_driver(at):
    """conformance-h265.py, from the command line, over one stream whose HM, compiler and driver are stubs: green when all
    say the same, red when either build of the driver fails, says that something did not parse, is not there, is the
    other build again, or was left there by an earlier run."""
    t = Tree(at, 'scripts')
    os.makedirs(t.path('build/h265-vectors/HEVC_v1'))
    zipped = t.path('build/h265-vectors/HEVC_v1/v.zip')
    with zipfile.ZipFile(zipped, 'w') as z:
        z.writestr('v.bit', b'\0\0\1\x26\1x')
    with open(zipped, 'rb') as f:
        t.write('tests/h265/hevc_v1.tsv', 'v\t%s\tv.bit\t0\t9\t1\n' % hashlib.sha256(f.read()).hexdigest())
    t.write('tests/h265/beyond.tsv', '')
    t.write('tests/h265/seeds/seeds.tsv', '')
    for name, text in (('bins', '0 0 2 1:0a\n'), ('values', '0 0 2 1:0b\n'), ('both', '0 0 2 1:0a 1:0b\n')):
        t.write(name, text)
    t.write('ref/hm/bin/TAppDecoderAnalyserStatic', '#!/bin/sh\n[ -n "$HM_SUMS" ] && cp %s "$HM_SUMS"\nfor f in "$HM_DATA" "$HM_VALUES"; do [ -n "$f" ] && : > "$f"; done\nexit 0\n' % t.path('both'))
    os.chmod(t.path('ref/hm/bin/TAppDecoderAnalyserStatic'), 0o755)

    def compiler(bins='bins', errors=0, code=0, write=True):   # what `cyrius build` makes: a driver that knows its answer
        body = ('kind=values; for a; do [ "$a" = H265_TRACE_BINS ] && kind=%s; out=$a; done\n' % bins)
        if write:
            body += ('printf \'#!/bin/sh\\ncp %s/%%s build/h265-sums.txt\\necho SUMMARY nals=1 ctus=1 errors=%d\\nexit %d\\n\' $kind > $out\n'
                     'chmod +x $out\n' % (t.at, errors, code))
        t.stub('cyrius', body + 'exit 0\n')
    gate = ('python3', '-I', 'scripts/conformance-h265.py')
    env = {'H265_CONF_SECTIONS': 'data', 'H265_CONF_ONLY': '^v$'}
    compiler()
    t.red('h265_hm.py build', *gate, env=env)   # (an HM of before there was a mark)
    t.write('ref/hm/bin/made-by', 'the lines of another h265_hm.py\n')
    t.red('h265_hm.py build', *gate, env=env)
    t.write('ref/hm/bin/made-by', load('refs/h265_hm.py').recipe())
    hm = load('refs/h265_hm.py')   # (and the mark is of all that is put into HM)
    for part in ('COMMIT', 'OPEN', 'PRINTS', 'BLOCKS'):
        whole, was = hm.recipe(), getattr(hm, part)
        setattr(hm, part, was[:-1])
        expect(hm.recipe() != whole, 'another %s, and the same mark' % part)
        setattr(hm, part, was)
    expect('1 matched, 0 REGRESSED' in t.green(*gate, env=env), 'the sound run')
    for what, args, says in (('a driver that fails', dict(code=1), 'ended with exit 1'),
                             ('a segment that does not parse', dict(errors=1), 'errors=1'),
                             ('the define that does not take', dict(bins='values'), 'v '),
                             ('a build that writes nothing, the last one still there', dict(write=False), 'driver build FAILED')):
        compiler(**args)
        t.red(says, *gate, env=env)
    # a stream of a later version that decodes is held to all that one of the first is
    g, asked = load('conformance-h265.py'), []
    v = g.Beyond('RExt\tv\t0\tv.bit\tdecodes\t1')
    whole, g.case = g.case, lambda v, sec: asked.append(sec) or (sec, v.name, 'MATCHED', '')
    g.done = lambda *a: (a[0], a[1].name, 'MATCHED', a[2])
    v.stream = lambda: (b'x', None)
    for out, hm, verdict in (((3, 'm', 0, 'none', None), 'm', 'MATCHED'), ((3, 'm', 0, 'none', None), 'n', 'REGRESSED'),
                             ((0, 'm', 0, 'none', None), 'm', 'REGRESSED'),
                             ((1, 'm', 7, 'bit-depth', None), 'm', 'REGRESSED'), ((1, 'm', 57, 'none', None), 'm', 'REGRESSED'),
                             ((None,) * 4 + ('exit 1',), 'm', 'REGRESSED')):
        g.decoded, g.hm_file, asked[:] = lambda stream, wd: out, lambda stream, wd: (hm, None), []
        got = g.scope_case(v)
        expect(got[2] == verdict, 'a stream that decodes, %s where HM has %s: %s' % (out, hm, got))
        expect(asked == ['hm', 'ff', 'refs', 'data', 'pictures'], 'a stream that decodes: %s' % asked)
    g.case = whole


@case
def gate_h265_pictures(at):
    """conformance-h265.py: the pictures match when each is HM's in each of its states, and not when a component of one differs
    in any, one is missing or of other slices, a unit failed, the driver did, or there was none to judge; and the random
    ones only when they are the port's as well."""
    g = load('conformance-h265.py')
    ref = g.load('h265_pic_ref', 'scripts', 'refs', 'h265_pic_ref.py')
    g.WORK, g.HM_KEPT, g.HM = at, os.path.join(at, 'kept'), os.path.join(at, 'hm')
    g.PROG_PICTURES = os.path.join(at, 'driver')
    out = {'decoded': (1, 'm', 0, 'none', None), 'hm': ('m', None)}   # the streaming decoder's file, and HM's
    g.decoded, g.hm_file = lambda stream, wd: out['decoded'], lambda stream, wd: out['hm']
    open(g.HM, 'w').close()
    v = g.Vector('v\t0\tv.bit\t0\t9\t1')
    v.stream = lambda: (b'x', None)
    good = [(poc, poc // 4, state, ['%dy%d' % (poc, state), 'u', 'v']) for poc in (0, 4) for state in range(3)]

    def told(mine=good, hm=good[:3] + [(a, 9 * b, c, d) for a, b, c, d in good[3:]], error=0, code=0, count=None, sec='pictures', v=v):
        shutil.rmtree(g.HM_KEPT, ignore_errors=True)
        text = ''.join('%d %d %d %s\n' % (a, b, c, ','.join(d)) for a, b, c, d in mine)
        with open(g.PROG_PICTURES, 'w') as f:
            f.write("#!/bin/sh\ncat > build/h265-pictures.txt <<'E'\n%sE\necho SUMMARY pictures=%d error=%d\nexit %d\n" % (
                text, len(mine) // 3 if count is None else count, error, code))
        os.chmod(g.PROG_PICTURES, 0o755)

        def pictures(hm_, path):
            if isinstance(hm, str):
                raise ref.data.Unjudged(hm)
            return hm
        ref.hm_pictures = pictures
        return g.case(v, sec)[2:]
    expect(told() == ('MATCHED', '2 pictures'), 'the sound reading: %s' % (told(),))

    def wrong(k, c):
        out = [(a, b, s_, d[:]) for a, b, s_, d in good]
        out[k][3][c] = 'x'
        return out
    for what, args, says in (
            ('luma as constructed', dict(mine=wrong(0, 0)), 'picture 0, POC 0, constructed: Y differ'),
            ('Cb as deblocked', dict(mine=wrong(4, 1)), 'picture 1, POC 4, deblocked: Cb differ'),
            ('Cr as offset', dict(mine=wrong(5, 2)), 'POC 4, offset: Cr differ'),
            ('a picture less', dict(mine=good[:3]), '2 pictures, drishti 1'),
            ('a picture more', dict(hm=good[:3]), '1 pictures, drishti 2'),
            ('lines missing', dict(mine=good[:5], count=2), 'drishti 1'),
            ('another order', dict(mine=good[3:] + good[:3]), 'drishti has POC 4'),
            ('P slices where HM has I slices', dict(mine=good[:3] + [(a, 0, c, d) for a, b, c, d in good[3:]]), 'drishti has POC 4'),
            ('a unit that fails', dict(error=57), 'error=57'),
            ('a driver that fails', dict(code=1), 'exit 1'),
            ('no picture at all', dict(mine=[], hm=[]), 'cannot judge'),
            ('an HM that dies', dict(hm='HM stopped'), 'HM stopped'),
            ('an HM without a state', dict(hm=good[:2]), 'HM does not have each picture in three states')):
        got = told(**args)
        expect(got[0] == 'REGRESSED' and says in got[1], '%s: %s' % (what, got))
    os.remove(g.HM)
    expect(told()[0] == 'SKIPPED', 'without HM: %s' % (told(),))
    open(g.HM, 'w').close()
    # the random pictures: HM's must be the port's
    spec, tables, stream = ref.data.SPEC, ref.Tables, ref.data.random_stream
    md5 = [[hashlib.md5(b'%d%d' % (state, c)).hexdigest() for c in range(3)] for state in range(3)]
    one = [(0, 0, state, md5[state]) for state in range(3)]
    made = [[b'%d%d' % (state, c) for c in range(3)] for state in range(3)]
    pic = types.SimpleNamespace(w=8, h=8, states=lambda: made, shown=set())
    ref.data.SPEC, ref.Tables = g.HM, lambda: None
    ref.data.random_stream = lambda seed, *a: (b'%d' % seed, [], pic, None, None)
    try:
        def drawn(**k):
            return told(sec='drawn', v=g.Seeds(0), **k)
        expect(drawn(mine=one, hm=one) == ('MATCHED', '10 pictures, 640 luma samples'), 'random pictures: %s' % (drawn(mine=one, hm=one),))
        expect(drawn(mine=one[:2] + [good[2]], hm=one)[0] == 'REGRESSED', "random pictures that are not HM's")
        for what, how in (('another file', (1, 'n', 0, 'none', None)), ('no picture', (0, 'm', 0, 'none', None)),
                          ('a refusal', (1, 'm', 7, 'bit-depth', None)), ('a driver that fails', (None,) * 4 + ('exit 1',))):
            out['decoded'] = how
            expect(drawn(mine=one, hm=one)[0] == 'REGRESSED', 'random pictures, of which the streaming decoder makes ' + what)
        out['decoded'], out['hm'] = (1, 'm', 0, 'none', None), (None, 'HM stopped')
        expect(drawn(mine=one, hm=one)[0] == 'REGRESSED', 'random pictures whose file HM does not write')
        out['hm'] = 'm', None
        made[1][2] = b'other'
        expect(drawn(mine=one, hm=one) == ('REGRESSED', 'seed 1: HM does not make the picture the port makes'), "HM's that are not the port's")
        expect(drawn(mine=[], hm=[])[0] == 'REGRESSED', 'random pictures that are none')
        pic.shown = {(0,)}
        expect(told(sec='drawn', v=g.randoms(g.Seeds, 'drawn')[0])[0] == 'REGRESSED', 'random pictures that lack what they had')
        ref.data.SPEC = os.path.join(at, 'none')
        expect(drawn()[0] == 'SKIPPED', 'without the standard')
    finally:
        ref.data.SPEC, ref.Tables, ref.data.random_stream = spec, tables, stream


@case
def gate_vp8(at):
    """conformance-vp8.py: a stream matches by its published MD5s in both kinds of memory, by libvpx's trace, by the port's bools and by each
    judge that is not known to read it otherwise; and by nothing less."""
    g = load('conformance-vp8.py')
    ref, vpx = g.ref, g.vpx
    g.WORK, g.PROG, g.PROG_BOOLS, vpx.TRACED = at, os.path.join(at, 'driver'), os.path.join(at, 'driver'), os.path.join(at, 'traced')
    ref.SPEC = os.path.join(at, 'rfc')
    there = {'ffmpeg'}
    g.shutil = types.SimpleNamespace(which=lambda tool: tool if tool in there else None, rmtree=shutil.rmtree)
    os.makedirs(vpx.TRACED)
    for name in (os.path.join(vpx.TRACED, 'vpxdec'), ref.SPEC, os.path.join(at, 'v')):
        open(name, 'w').close()
    good = ['F 0 1 1 0 3 1', 'b 0 9 0a', 'b 1 9 0b', 'p 1 1 1 1', 'F 1 0 0 0 3 1', 'b 0 9 0c', 'b 1 9 0d', 'p 2 1 1 2', 'F 2 0 1 0 3 1', 'b 0 9 0e', 'b 1 9 0f', 'p 3 1 1 3']
    pics = [b'abcdefg', b'ABCDEFG']   # 3x1: a row of three, and two of two
    sums = [hashlib.md5(x).hexdigest() for x in pics]
    v = types.SimpleNamespace(name='v', kind='random', seeds=range(1), pictures=2, files=lambda: ((os.path.join(at, 'v'), sums), None))

    def driver(lines=good, yuv=b''.join(pics), summary='SUMMARY used=%d frames=3 pictures=2 passed=0 error=0', code=0, used=None, sees=True):
        with open(g.PROG, 'w') as f:
            f.write("#!/bin/sh\ncat > build/vp8-frames.txt <<'E'\n%s\nE\nprintf %%s '%s' > build/vp8-out.yuv\n" % ('\n'.join(lines), yuv.decode()))
            if used is not None:
                f.write("[ -e build/vp8-poison ] && printf %%s '%s' > build/vp8-out.yuv\n" % used.decode())
            f.write("u=0; [ -e build/vp8-poison ] && u=%d\nprintf '%s\\n' $u\nexit %d\n" % (sees, summary, code))
        os.chmod(g.PROG, 0o755)

    def told(sec, **k):
        driver(**k)
        return g.case(v, sec)[2:]
    expect(told('decode') == ('MATCHED', '2 pictures'), 'the sound reading: %s' % (told('decode'),))
    for what, k, says in (
            ('another picture', dict(yuv=b'abcdefgABCDEFx'), '2 pictures of 2, the first wrong one [1]'),
            ('another picture in used memory alone', dict(used=b'xbcdefgABCDEFG'), 'in used memory'),
            ('a picture less', dict(lines=good[:8], yuv=pics[0]), '1 pictures of 2'),
            ('a picture cut short', dict(yuv=b'abcdefgABC'), 'cut short'),
            ('samples too many', dict(yuv=b'abcdefgABCDEFGh'), 'more pictures than its lines say'),
            ('a stream that stops it', dict(summary='SUMMARY used=%d frames=3 pictures=2 passed=0 error=1'), 'error=1'),
            ('a frame passed over', dict(summary='SUMMARY used=%d frames=3 pictures=2 passed=1 error=0'), 'passed=1'),
            ('a driver that fails', dict(code=1), 'exit 1'), ('one that says nothing', dict(summary=''), 'exit 0'),
            ('one that does not see that its memory is to be used', dict(sees=False), 'SUMMARY used=0')):
        got = told('decode', **k)
        expect(got[0] == 'REGRESSED' and says in got[1], '%s: %s' % (what, got))
    v.pictures = 3
    expect(told('decode')[0] == 'REGRESSED', 'fewer pictures than the manifest has')
    v.pictures = 2
    v.files = lambda: ((os.path.join(at, 'v'), sums[:1]), None)
    expect(told('decode')[0] == 'REGRESSED', 'a picture of which no sum is published')
    v.files = lambda: (None, 'skip: no network')
    expect(told('decode') == ('SKIPPED', 'no network'), 'a stream that is not there')
    v.files = lambda: (None, 'another file')
    expect(told('decode') == ('REGRESSED', 'another file'), 'a stream that is another')
    v.files = lambda: ((os.path.join(at, 'v'), sums), None)

    libvpx = {'lines': good, 'code': 0}

    def trace(stream, **out):
        with open(out['VPX_TRACE'], 'w') as f:
            f.write('\n'.join(libvpx['lines']) + '\n')
        return libvpx['code']
    vpx.trace = trace
    expect(told('bools')[0] == 'MATCHED', 'the sound trace: %s' % (told('bools'),))
    for i in range(len(good)):   # (a line of any kind)
        expect(told('bools', lines=good[:i] + [good[i] + '1'] + good[i + 1:], yuv=b''.join(pics) if good[i][0] != 'F' else b'')[0] == 'REGRESSED', 'line %d is another' % i)
    expect('8 lines, the other 12' in told('bools', lines=good[:8], yuv=pics[0])[1], 'a frame less')
    libvpx['code'] = 1
    expect(told('bools')[0] == 'REGRESSED', 'a libvpx that fails')
    libvpx['code'] = 0

    # streams drawn at random, and damaged ones: what the port says of each is made up here
    port = {'alone': set(), 'wrote': [[x for x in good if x[0] in 'bp']]}
    ref.Tables, ref.drawn = lambda: None, lambda seed, tables, large=False: (b'%d' % seed, port['wrote'], port['alone'], {('a', seed)})
    ffmpeg = {'sums': sums}
    g.by_ffmpeg = lambda stream: ffmpeg['sums']
    other = good[:3] + ['p 9 9 9 9'] + good[4:]

    def judged(sec, lines=good, theirs=good, ff=sums, alone=(), says=None):
        libvpx['lines'], ffmpeg['sums'], port['alone'] = theirs, ff, set(alone)
        got = told(sec, lines=lines)
        expect(got[0] == ('REGRESSED' if says else 'MATCHED') and (says or '') in got[1], '%s, alone %s: %s' % (sec, alone, got))
    SEED = [b'\0' * 32 + b'\4\0\0\0' + b'\0' * 8 + b'\0\1\2\3']
    g.SEEDS_AT, g.HURT = at, 2
    with open(os.path.join(at, 'v.ivf'), 'wb') as f:
        f.write(SEED[0])
    end = {'frames': ['decoded', 'passed', 'decoded', 'refused', 'decoded']}
    ref.damaged, ref.outcomes = lambda *a: b'x', lambda stream, tables: end['frames']
    ref.ivf_frames, ref.ivf, ref.Stream, ref.said = lambda b: [b'\0'] * 5, lambda *a: b'y', lambda t: None, lambda s, key: port['alone']
    ref.read = lambda b, s: [[x for x in y if x[0] == 'b'] for y in ([port['wrote'][0][i:i + 3] for i in (0, 3, 6)])]
    g.pic.Pictures = lambda tables: types.SimpleNamespace(make=lambda s, key, n=iter(range(10 ** 6)): port['wrote'][0][2 + 3 * (next(n) % 3)])
    hurt = good[:4] + ['E 1 71'] + good[4:8] + ['E 3 1'] + good[8:]
    plain = g.driven   # (the damaged file is one stream, and what is left of it another)
    for sec in ('random', 'large', 'damaged'):
        if sec == 'damaged':
            g.driven = lambda prog, wd, stream, poison=False: plain(prog, wd, stream) if stream == b'y' else ((hurt, sums, ''), None)
        judged(sec)
        judged(sec, theirs=other, says='libvpx, line 4')
        none = 'not every kind' if sec == 'damaged' else None   # (there every judge is to have had something)
        judged(sec, theirs=other, alone=['libvpx'], says=none or 'libvpx judged none')
        libvpx['code'] = 1
        judged(sec, alone=['libvpx'], says='libvpx, it does not decode')
        libvpx['code'] = 0
        judged(sec, theirs=other[:1] + ['b 0 9 1a'] + other[2:], alone=['libvpx'], says='libvpx, line 1')
        judged(sec, ff=sums[:1], says='ffmpeg has 1 pictures')
        judged(sec, ff=[sums[1], sums[1]], says='the first other one [0]')
        judged(sec, ff=[], says='ffmpeg has 0 pictures')   # (one that says nothing agrees with nothing)
        judged(sec, ff=[], alone=['ffmpeg'], says=none)
        for wrong in ('b 0 9 ff', 'p 1 1 1 2'):   # (another bool, another picture)
            port['wrote'] = [[wrong if x[0] == wrong[0] else x for x in good if x[0] in 'bp']]
            judged(sec, says='drishti and the port')
        port['wrote'] = [[x for x in good if x[0] in 'bp']]
    for frames in (['decoded'] * 5, ['decoded', 'refused', 'decoded', 'refused', 'decoded'], end['frames'][:4]):
        was, end['frames'] = end['frames'], frames
        judged('damaged', says='its frames are')
        end['frames'] = was
    was, hurt[4], end['frames'] = (hurt[4], end['frames']), 'E 1 1', ['decoded', 'refused', 'decoded', 'refused', 'decoded']
    judged('damaged', says='not every kind of frame was there')             # (none is passed over)
    hurt[4], end['frames'] = was
    hurt[3] = 'p 7 7 7 7'
    judged('damaged', says='other frames than without')
    g.driven = plain
    # what they had between them: every one judged, and the figures as written down
    draws = [types.SimpleNamespace(name='r%d' % k, kind='random', seeds=range(k, k + 1)) for k in range(2)]
    g.SEEDS, g.THINGS, g.PORT = 1, 2, 0
    libvpx['lines'], ffmpeg['sums'], port['alone'] = good, sums, set()
    driver()
    expect(g.variety(draws)[2] == 'REGRESSED', 'none of them judged')
    for d in draws:
        expect(g.case(d, 'random')[2] == 'MATCHED', 'a sound one')
    expect(g.variety(draws)[2] == 'MATCHED', 'all of them: %s' % (g.variety(draws),))
    g.THINGS = 3
    expect(g.variety(draws)[2] == 'REGRESSED', 'a thing less than there was')
    g.THINGS, g.PORT = 2, 1
    expect(g.variety(draws)[2] == 'REGRESSED', 'another number that rests on the port alone')
    expect(not g.wraps(draws), 'none of them leaves 16 bits')
    with open(os.path.join(at, 'had-r1'), 'w') as f:
        f.write('["past 16 bits"]')
    expect(g.wraps(draws) and not g.wraps(draws[:1]), 'one of them does')
    ref.tables = lambda: 'x'
    expect(told('tables')[0] == 'REGRESSED', "tables that are not the RFC's")
    with open(os.path.join(ROOT, 'src', 'vp8_prob.cyr')) as f:
        text = f.read()
    ref.tables = lambda: text[text.index('tables {\n') + 9:text.index('\n# }\n')]
    expect(told('tables')[0] == 'MATCHED', 'the tables as they are')
    there.clear()
    for sec in ('random', 'large', 'damaged'):
        expect(told(sec) == ('SKIPPED', 'no ffmpeg'), '%s without ffmpeg: %s' % (sec, told(sec)))
    expect(told('decode')[0] == told('bools')[0] == told('tables')[0] == 'MATCHED', 'what needs no ffmpeg')
    there.add('ffmpeg')
    os.remove(ref.SPEC)
    expect(told('tables')[0] == told('random')[0] == told('damaged')[0] == 'SKIPPED', 'without the RFC')
    os.remove(os.path.join(vpx.TRACED, 'vpxdec'))
    expect(told('bools')[0] == 'SKIPPED' and told('decode')[0] == 'MATCHED', 'without libvpx')


@case
def gate_vp8_rewrite(at):
    """conformance-vp8.py's `rewrite`: a stream behind drishti's writers has every picture it had before them, by libvpx, and no fewer frames
    with the very bytes than there were"""
    g = load('conformance-vp8.py')
    g.WORK, g.PROG_AGAIN, g.vpx.TRACED, g.ref.SPEC = at, os.path.join(at, 'driver'), os.path.join(at, 'traced'), os.path.join(at, 'rfc')
    os.makedirs(g.vpx.TRACED)
    two = g.ref.ivf([b'one', b'two'], 3, 1)          # (and written again, the first of them as it was)
    for name, b in ((os.path.join(g.vpx.TRACED, 'vpxdec'), b''), (g.ref.SPEC, b''), (os.path.join(at, 'v'), two), (os.path.join(at, 'again'), g.ref.ivf([b'one', b'three'], 3, 1))):
        with open(name, 'wb') as f:
            f.write(b)
    good = ['F 0 1 1 0 3 1', 'b 0 9 0a', 'p 1 1 1 1', 'F 1 0 0 0 3 1', 'b 0 9 0c', 'p 2 1 1 2']
    v = g.Vector('v\t0\t0\t2\n')
    v.files = lambda: ((os.path.join(at, 'v'), []), None)
    says = {'before': good, 'behind': good}
    g.traced = lambda wd, stream: says['behind' if stream.endswith('vp8-again.ivf') else 'before']

    def told(summary='SUMMARY frames=2 same=1 error=0', code=0, v=v, **lines):
        says.update({'before': good, 'behind': good}, **lines)
        with open(g.PROG_AGAIN, 'w') as f:
            f.write("#!/bin/sh\n[ -e build/vp8-input.ivf ] || exit 9\ncp '%s' build/vp8-again.ivf\necho '%s'\nexit %d\n" % (os.path.join(at, 'again'), summary, code))
        os.chmod(g.PROG_AGAIN, 0o755)
        return g.case(v, 'rewrite')
    expect(told()[2:] == ('MATCHED', '2 frames, 1 of them the same bytes'), 'the sound one: %s' % (told(),))
    expect(told(behind=good[:1] + ['b 0 8 0a'] + good[2:])[2] == 'MATCHED', 'other bools may say the same')
    for what, k, why in (('another picture', dict(behind=good[:2] + ['p 1 2 1 1'] + good[3:]), 'line 2'), ('a frame less', dict(behind=good[:3]), '2 lines, the other 4'),
                         ('one that libvpx cannot read', dict(behind=None), '0 lines, the other 4'), ('one that it never could', dict(before=None, behind=None), 'does not decode'),
                         ('a driver that stops', dict(summary='SUMMARY frames=2 same=1 error=1'), 'exit 0'), ('one that fails', dict(code=1), 'exit 1'),
                         ('one that leaves out a frame', dict(summary='SUMMARY frames=1 same=1 error=0'), '1 frames written'),
                         ('one that says of itself what is not so', dict(summary='SUMMARY frames=2 same=2 error=0'), 'says that 2 frames are the same bytes, and 1 are')):
        got = told(**k)
        expect(got[2] == 'REGRESSED' and why in got[3], '%s: %s' % (what, got))
    g.ref.Tables, g.ref.drawn = lambda: None, lambda seed, tables, large: (two,)
    drawn = g.Seeds('drawn', 1, 3)
    expect(told(v=drawn)[1:] == ('drawn-1', 'MATCHED', '6 frames, 3 of them the same bytes'), 'three drawn ones: %s' % (told(v=drawn),))
    g.SAME = 3
    whole = lambda *n: [('rewrite', 'v%d' % i, 'MATCHED', '9 frames, %d of them the same bytes' % x) for i, x in enumerate(n)] + [('rewrite', 'drawn-0', 'MATCHED', '9 frames, 9 of them the same bytes')]
    expect(g.the_same(whole(1, 2))[2] == 'MATCHED' and g.the_same(whole(1, 1))[2] == g.the_same(whole(1, 3))[2] == 'REGRESSED', 'as many as there were')
    expect(g.the_same(whole(5) + [('rewrite', 'v9', 'REGRESSED', 'line 3')])[2] == 'REGRESSED', 'one that was not judged')
    os.remove(os.path.join(g.vpx.TRACED, 'vpxdec'))
    expect(told()[2] == 'SKIPPED', 'without libvpx')


@case
def gate_vp8_enc(at):
    """conformance-vp8.py's `enc`: drishti's stream matches when its own decoder, libvpx, ffmpeg and, of a small one, the judge of its choices all
    hold with it; and what no clip had has not been judged"""
    g = load('conformance-vp8.py')
    g.WORK, g.PROG_ENC, g.vpx.TRACED, g.ref.SPEC = at, 'encoder', os.path.join(at, 'traced'), os.path.join(at, 'rfc')
    os.makedirs(g.vpx.TRACED)
    for name in (os.path.join(g.vpx.TRACED, 'vpxdec'), g.ref.SPEC):
        open(name, 'w').close()
    there = {'ffmpeg'}
    g.shutil = types.SimpleNamespace(which=lambda tool: tool if tool in there else None, rmtree=shutil.rmtree)
    g.ref.Tables = lambda: None
    pics = [b'abcdefg', b'ABCDEFG']   # 3x1: a row of three, and two of one
    pics = [x[:7] for x in pics]
    sums = [hashlib.md5(x).hexdigest() for x in pics]
    now = {}

    def run(how, cwd=None, **k):
        if how[0] == 'ffmpeg':
            with open(how[-1], 'wb') as f:
                f.write(b'.' * now['source'])
            return types.SimpleNamespace(returncode=now['ffmpeg'], stdout='', stderr='')
        with open(os.path.join(cwd, 'build', 'vp8-enc.cfg')) as f:
            now['cfg'] = f.read()
        for name, data in (('.ivf', b'stream'), ('-recon.yuv', now['recon'])):
            with open(os.path.join(cwd, 'build', 'vp8-enc' + name), 'wb') as f:
                f.write(data)
        return types.SimpleNamespace(returncode=now['code'], stdout=now['says'], stderr='')
    g.subprocess = types.SimpleNamespace(run=run, DEVNULL=0)
    g.driven = lambda prog, wd, stream: ((['F'], now['decoded'], ''), None) if stream == b'stream' else (None, 'another stream')
    g.judged = lambda wd, stream, alone, said, asked: now['judges'] if not alone else 'nobody is to be left out'

    def judge(stream, yuv, sets, recon, tables, prices):
        now['asked'] = sets, recon, prices
        if now['choice']:
            raise g.choices.Wrong(now['choice'])
        return 40

    def headers(stream, w, h, sets, tables):
        now['held'] = stream, w, h, sets
        if now['header']:
            raise g.choices.Wrong(now['header'])
        return now['frames']
    g.choices.judge, g.choices.headers = judge, headers
    v = g.Owns('own-0', [g.Own('testsrc2=s=16x16', 3, 1, 2, q=7, decide=25, refs=2)] * 3)

    def told(v=v, **k):
        now.clear()
        now.update(dict(source=14, ffmpeg=0, code=0, recon=b''.join(pics), decoded=sums, judges=None, choice=None, asked=None, header=None, frames=2,
                        says='SUMMARY frames=2 bytes=6 whole=90 sub=40 bare=40 inter=40 split=40 golden=40 altref=40 keys=40 sse_y=1 sse_u=1 sse_v=1 largest=100 taken=531888\n'), **k)
        return g.case(v, 'enc')[2:]
    expect(told() == ('MATCHED', '6 frames of 3 clips, 120 macroblocks judged'), 'the sound one: %s' % (told(),))
    expect(now['asked'] == (dict(q=7, decide=25, refs=2), b''.join(pics), {}) and now['held'] == (b'stream', 3, 1, dict(q=7, decide=25, refs=2)) and now['cfg'] == 'w=3 h=1 frames=2 q=7 decide=25 refs=2\n', 'as it was asked: %s' % now)
    expect(g.everything([v])[2] == 'MATCHED', 'and enough of each kind: %s' % (g.everything([v]),))
    for what, k, why in (('no clip', dict(ffmpeg=1), 'cannot judge'), ('half a clip', dict(source=7), 'cannot judge'), ('an encoder that fails', dict(code=1), 'exit 1'),
                         ('one that stops', dict(says='SUMMARY stopped: encode 5\n'), 'stopped'), ('one frame of two', dict(says='SUMMARY frames=1 taken=0\n'), 'exit 0'),
                         ('one that takes a byte too many', dict(says='SUMMARY frames=2 largest=100 taken=531889\n'), 'it took 531889 bytes'), ('another picture', dict(decoded=[sums[0]] * 2), 'the first other one [1]'),
                         ('a picture less', dict(decoded=sums[:1]), 'has 1 pictures'), ('a reconstruction less', dict(recon=pics[0]), 'the encoder 1'),
                         ('a picture less of both', dict(decoded=sums[:1], recon=pics[0]), 'the encoder 1'),
                         ('a judge that has another', dict(judges='libvpx, line 3'), 'libvpx, line 3'), ('a choice that costs more', dict(choice='macroblock 1'), 'macroblock 1'),
                         ('a setting without effect', dict(header='sharp is 0'), 'sharp is 0'), ('a frame too many', dict(frames=3), 'other frames')):
        got = told(**k)
        expect(got[0] == 'REGRESSED' and why in got[1], '%s: %s' % (what, got))
    expect(told(v=g.Owns('own-1', [g.Own('testsrc2=s=16x16', 3, 1, 2, q=7)]))[0] == 'MATCHED' and now['asked'][0] == dict(q=7), 'all that it can decide is what it decides')
    again = g.Own('testsrc2=s=16x16', 3, 1, 2, q=7)
    again.again = True
    expect(told(v=g.Owns('own-3', [again])) == ('REGRESSED', '%s: it fits, and was to be too long' % again), 'one that is there to be coded again, and is not')
    expect(told(v=g.Owns('own-3', [again]), says='PRICE 1 16\nSUMMARY frames=2 largest=100 taken=0\n')[0] == 'MATCHED' and now['asked'][2] == {1: 16}, 'and is: at its price')
    scenes = g.Owns('own-4', [g.Own('testsrc2=s=16x16', 3, 1, 2, q=7)])
    scenes.clips[0].cuts = True
    expect('none of its scenes' in told(v=scenes)[1], 'scenes that the encoder takes no notice of')
    g.choices.tried = lambda said, *k: ([1], [1])
    expect(told(v=scenes, says='SCENE 1 1 9 8 7 6\nSUMMARY frames=2 largest=100 taken=0\n') == ('MATCHED', '2 frames of 1 clips, 40 macroblocks judged, 1 scenes'), 'and one of them')
    long = dict(v=g.Owns('own-2', [g.Own('testsrc2=s=16x16', 3, 1, 60, q=7)]), source=420, recon=b''.join(pics) * 30, decoded=sums * 30, choice='it was asked',
                says='SUMMARY frames=60 largest=100 taken=0\n')
    long['frames'] = 60
    expect(told(**long) == ('MATCHED', '60 frames of 1 clips, 0 macroblocks judged') and now['asked'] is None, 'a long one is not judged so: %s' % (told(**long),))
    long['v'].clips[0].all = True
    expect(told(**long)[0] == 'REGRESSED' and now['asked'], 'but where it is to be')
    with open(os.path.join(at, 'had-own-0'), 'w') as f:
        f.write('{"whole": 900, "sub": 900, "bare": 900, "inter": 900, "split": 900, "golden": 900, "altref": 99, "keys": 900, "judged": 900}')
    expect(g.everything([v])[2:] == ('REGRESSED', 'fewer than 100 of: altref'), 'a kind that is missing: %s' % (g.everything([v]),))
    os.remove(os.path.join(at, 'had-own-0'))
    expect(g.everything([v])[2] == 'REGRESSED', 'one that was not judged')
    expect(len(g.owns()) == g.CASES['enc'] - 1 and len({str(c) for o in g.owns() for c in o.clips}) > 450, 'as many as there are to be, and not one of them twice')
    there.clear()
    expect(told()[0] == 'SKIPPED', 'without ffmpeg')


def rate_rest(g, at):
    """what the sections `rate` and `matrix` of both gates do besides the streams with a target: the model, a clip whose footage is not there, and which judge a clip of
    the matrix goes to. (It puts stubs in the gate's place: the last thing a case does)"""
    eight, ran, fine = getattr(g, 'gate8', g), {}, "1\n2\n3\nthe steps are the standard's\n"
    was, g.subprocess = g.subprocess, types.SimpleNamespace(run=lambda how, **k: types.SimpleNamespace(**ran))
    for code, out, says in ((0, fine, ''), (1, fine, 'no fit'), (0, '1\n2\n3\n4\n', 'cannot judge')):
        ran.update(returncode=code, stdout=out, stderr='no fit')
        got = g.rate_case(eight.Whole('rate-model'), at)
        expect(says in got if says else got == (True, "the steps are the standard's"), 'the model, %s: %s' % (says or 'which fits', got))
    g.subprocess, eight.VDIR = was, at
    expect(g.rate_case(g.Rate(*next(x for x in g.RATES if x[1] == g.FOOTAGE)), at).startswith('skip: no ' + g.FOOTAGE), 'footage that is not there')
    nine, free, target = eight is not g, g.Own('a', 16, 16, 2, q=7), g.Own('a', 16, 16, 2, q=7, bps=9000)
    g.coded = lambda *a: now['coded']
    g.followed = lambda *a: now['followed']
    g.weighed = lambda *a: (5, []) if nine else 5
    g.ref.chunks, g.ref.superframe = lambda stream: [], lambda chunk: []
    now = dict(coded=(b'', bytes(768), bytes(768), '', {}), followed=dict(gave=3, shown=[], first=0, qs=[], bits=[]))
    expect(g.judge_clip(free, at)['judged'] == 5 and g.judge_clip(target, at)['gave'] == 3 and 'judged' not in g.judge_clip(target, at), 'a clip with a target, and one without')
    now['followed'] = 'the controller comes to something else'
    expect(g.judge_clip(target, at) == now['followed'] and g.judge_clip(free, at)['judged'] == 5, 'a target that is missed')
    if nine:                                         # (at index 0 nothing may be lost)
        now['coded'] = b'', bytes(768), bytes(767) + b'x', '', {}
        expect('picture 1 is not what it was' in g.judge_clip(g.Own('a', 16, 16, 2, q=0), at) and g.judge_clip(free, at)['judged'] == 5, 'something lost')
    now['coded'] = 'no clip'
    expect(g.judge_clip(free, at) == g.judge_clip(target, at) == 'no clip', 'one that is not made')


@case
def gate_vp8_rate(at):
    """conformance-vp8.py's `rate`: a stream with a target matches when its indices, its trial and its attempts are those the controller comes to, the same
    indices give the same bytes, the bits are the target's and the buffer holds them; and what no stream had is missed"""
    g = load('conformance-vp8.py')
    R, now = g.rates, {}
    g.WORK = at
    os.makedirs(os.path.join(at, 'enc', 'build'))

    class Stream:
        def __init__(self, tables):
            self.n = -1

        def header(self, reader, key):
            self.n += 1
            self.q = now['qs'][self.n]
    g.ref = types.SimpleNamespace(Tables=lambda: None, Stream=Stream, Reader=lambda b, p: None, ivf_frames=lambda stream: now['frames'])

    def settle(c, size):
        """what an encoder whose pictures are of these sizes makes of the clip"""
        s, lines = c.sets, []
        ctl = R.Vp8Controller(c.w, c.h, s['bps'], s.get('fpsn', 30), 1, left=c.frames if s.get('told') else 0, mode={1: R.VBR, 2: R.CBR}[s.get('rc', 1)],
                              buf_ms=s.get('buf', 6000), init_ms=s.get('init', 4000), floor=30).as_encoder(0)
        now.clear()
        now.update(qs=[], frames=[], bares=[])
        mode, own = s.get('rc', 1), s.get('q', 30)
        for k in range(c.frames):
            x = s.get('at', {}).get(k, {})           # (each as the page says it, and not by the gate's own `change`)
            if 'bps' in x:
                ctl.set_target(x['bps'], 30, 1)
            if 'buf' in x:
                ctl.set_buffer(x['buf'], x['init'])
            if 'rc' in x:
                mode = x['rc']
                ctl.set_mode({0: R.VBR, 1: R.VBR, 2: R.CBR}[mode])
            own = x.get('q', own)
            if not mode:
                now['qs'].append(own)
                now['frames'].append(bytes([1, 0, 0]) + bytes(size(k, own, False) - 3))
                ctl.count(R.INTER)
                continue
            q, bare, gave = ctl.picture(R.KEY if not k else R.INTER, lambda at, empty: 8 * size(k, at, empty))
            lines += ['TRIAL 0 %d %d' % ctl.trial] * (not k) + ['GAVE %d %d %d' % (k, *x) for x in gave] + ['BARE %d' % k] * bare
            now['qs'].append(q)
            now['bares'] += [k] * bare
            now['frames'].append(bytes([bool(k), 0, 0]) + bytes(size(k, q, bare) - 3))
        now.update(said='\n'.join(lines) + '\n', again=b'stream', choice=None)

    def coded(c, wd, tables, asked):
        with open(os.path.join(wd, 'enc', 'build', 'vp8-enc.ivf'), 'wb') as f:
            f.write(b'stream')
        return now.get('coded') or (b'stream', b'', '', now['said'], {})

    def driver(there, c, sets):
        now['listed'] = sets
        with open(os.path.join(there, 'build', 'vp8-enc.q'), 'rb') as f:
            now['q'] = list(f.read())
        if now['again'] is not None:
            with open(os.path.join(there, 'build', 'vp8-enc.ivf'), 'wb') as f:
                f.write(now['again'])
        return types.SimpleNamespace(returncode=now.get('ends', 0)), '', {}

    def weighed(c, sets, *rest):
        now['weighed'] = sets
        if now['choice']:
            raise g.choices.Wrong(now['choice'])
        return 7
    g.coded, g.driver, g.weighed = coded, driver, weighed
    size = lambda k, q, bare: 20 if bare else 40 + (90000 if not k else 20000) // (q + 20)
    vbr = g.Rate('vbr', 'a', 64, 64, 30, 4, dict(bps=80000, told=1))
    settle(vbr, size)
    sound = dict(now)
    got = g.rate_case(vbr, at)
    expect(got is not None and got[0] is True and '7 macroblocks judged' in got[1], 'the sound one: %s' % (got,))
    expect(now['q'] == now['qs'] == now['weighed']['qs'] and now['listed'] == dict(listed=1, decide=63, at={}) and now['weighed']['bares'] == [], 'coded again at its indices, and its choices judged by them')

    def wrong(c, why, **k):
        now.clear()
        now.update(sound, **k)
        got = g.rate_case(c, at)
        expect(isinstance(got, str) and why in got, '%s: %s' % (why, got))
    qs, said = sound['qs'], sound['said']
    wrong(vbr, 'the controller comes to something else', qs=qs[:9] + [qs[9] + 1] + qs[10:])
    wrong(vbr, 'the controller comes to something else', frames=sound['frames'][:4] + [sound['frames'][4] + bytes(900)] + sound['frames'][5:])
    wrong(vbr, 'the trials are []', said='')
    wrong(vbr, 'the trials are', said=said + 'TRIAL 4 9 9\n')
    wrong(vbr, 'the trials are [(1, ', said=said.replace('TRIAL 0 ', 'TRIAL 1 '))
    wrong(vbr, 'the controller comes to something else', said=said.replace('TRIAL 0 ', 'TRIAL 0 1'))
    wrong(vbr, 'the controller comes to something else', said=said + 'GAVE 3 9 999\n')
    wrong(vbr, 'the controller comes to something else', said=said + 'BARE 3\n')
    wrong(vbr, 'another stream', again=b'strean')
    for k in (dict(again=None), dict(again=b'stream', ends=3)):   # (the first run's stream still lies there)
        wrong(vbr, 'the encoder ended with exit %d' % k.get('ends', 0), **k)
    wrong(vbr, 'macroblock 3', choice='macroblock 3')
    wrong(vbr, 'no clip', coded='no clip')
    tight = g.Rate('tight', 'a', 64, 64, 30, 0.0001, vbr.sets)
    wrong(tight, 'off the target')
    dry = g.Rate('dry', 'a', 64, 64, 30, None, dict(bps=20000, rc=2, buf=300, init=300))
    hard = lambda k, q, bare: 20 if bare else 150 + 20000 // (q + 20)
    settle(dry, hard)
    got = g.rate_case(dry, at)
    expect(got[0] is True and now['bares'] and 'listed' not in now, 'bare frames are not coded again at an index: %s' % (got,))
    was = g.rates.replay
    g.rates.replay = lambda *a: None                 # (a controller that forgets its buffer, in the encoder and in the judge alike)
    sound = dict(now, frames=[x + bytes(400) for x in now['frames']])
    wrong(dry, 'is the last one again, in ')         # (and in many bytes)
    sound = dict(now, said=re.sub('BARE.*\n', '', now['said']), frames=[x + bytes(400) for x in now['frames']])
    wrong(dry, 'more than the buffer held')
    g.rates.replay = was
    # settings that change: the target, then CBR through a buffer, an index, and the target again; each at its picture and no other
    told = {5: dict(bps=60000), 11: dict(buf=60, init=45, rc=2), 17: dict(rc=0, q=77), 22: dict(rc=1, bps=90000)}
    moved = lambda at: g.Rate('moved', 'a', 64, 64, 30, None, dict(bps=80000, told=1, at=at))
    settle(moved(told), size)
    sound = dict(now)
    got = g.rate_case(moved(told), at)
    expect(got[0] is True and now['qs'][17:22] == [77] * 5 and now['listed'] == dict(listed=1, decide=63, at={5: {}, 11: {}, 17: {}, 22: {}}), 'the sound one that changes: %s, %s' % (got, now.get('listed')))
    for k, x, why in ((5, 6, 'the controller'), (11, 12, 'the controller'), (17, 16, 'without a target, and not at 77'), (22, 21, 'the controller')):
        wrong(moved({x if n == k else n: y for n, y in told.items()}), why)
    wrong(moved(told | {11: dict(rc=2)}), 'the controller')
    wrong(moved(told), 'attempts at [18]', said=sound['said'] + 'GAVE 18 9 999\n')
    cases = [g.Whole('rate-model'), vbr, dry]
    expect(g.all_rates(cases)[2] == 'REGRESSED', 'no stream in the third mode')
    with open(os.path.join(at, 'had-tight'), 'w') as f:
        f.write('{"gave": 9, "bare": 3, "judged": 100, "scenes": 4, "modes": 8}')
    expect(g.all_rates(cases + [tight])[2] == 'MATCHED', 'enough of everything: %s' % (g.all_rates(cases + [tight]),))
    os.remove(os.path.join(at, 'had-dry'))
    expect(g.all_rates(cases + [tight])[2] == 'REGRESSED', 'one that was not judged')
    expect(len(g.RATES) + 2 == g.CASES['rate'] and len({x[0] for x in g.RATES}) == len(g.RATES), 'as many as there are to be')
    rate_rest(g, at)


@case
def gate_vpx_scenes(at):
    """`tried` of vp8_enc_ref.py and vp9_enc_ref.py: what the encoder says of a scene is held to the stream, the picture and the source; and the replay of the
    controller knows a key frame that an inter frame became"""
    steps = [4 + n for n in range(256)]              # (made up: the standards' text need not be there)
    f = steps[40]
    for name, unit, shift, weight, table in (('vp8', 16, 8, 74, steps), ('vp9', 8, 12, 80, {8: steps})):
        c = load('refs/%s_enc_ref.py' % name)
        size = unit * unit * 3 // 2
        frames = [b'k' * 50, b'i' * 9, b'k' * 30, b'i' * 9]
        c.ref = types.SimpleNamespace(Tables=lambda: types.SimpleNamespace(ac_q=table), ivf_frames=lambda s: frames, chunks=lambda s: frames, superframe=lambda b: [b])
        yuv, recon = bytes(size * 4), bytes(size * 2) + bytes([2] * 10 + [0] * (size - 10)) + bytes(size)
        cost = (40 << shift) + ((f * f * weight >> 4) * (30 * 2048) >> 8)
        told = lambda line, sets={}: c.tried('TRIAL 0 1 2\n' + line + '\n', sets, b'', recon, yuv, unit, unit)
        good = 'SCENE 2 1 %d %d 40 240' % (cost + 1, cost)
        expect(told(good) == ([2], [2]), '%s: the sound one: %s' % (name, told(good)))
        expect(told('SCENE 1 0 %d %d 40 999' % ((f * f * weight >> 4) * (9 * 2048) >> 8, 1 << 60)) == ([], [1]), '%s: one that stays an inter frame' % name)
        for what, line, sets in (('one that costs more', 'SCENE 2 1 %d %d 40 240' % (cost, cost), {}), ('one that costs less, and is not taken', 'SCENE 2 0 %d %d 40 240' % (cost + 1, cost), {}),
                                 ('other bits', good[:-3] + '248', {}), ('another error', 'SCENE 2 1 %d %d 40 240' % (cost + 9, cost + 8), {}), ('nobody asked', good, dict(decide=63 if name == 'vp8' else 127))):
            try:
                told(line, sets)
            except c.Wrong:
                continue
            expect(False, '%s: %s passes' % (name, what))
        expect(told('SCENE 2 1 9 8 40 1', dict(qs=[1] * 4)) == ([2], [2]), '%s: with a target the index is another behind it, and the replay holds the bits' % name)
    R = load('refs/vpx_rate_ref.py')
    for size, stays in ((lambda q: 90000 // (q + 20), False), (lambda q: 40000, True)):
        ctl, frames, trial = R.Vp8Controller(64, 64, 90000, 30, 1).as_encoder(0), [], None
        for k in range(8):
            first = []
            q, bare, gave = ctl.picture(R.INTER if k else R.KEY, lambda at, empty: 8 * size(at) // (1 if k in (0, 5) else 9), k == 5 and (lambda at: first.append(at) or 8 * size(at)))
            frames.append(('picture %d' % k, R.INTER if k else R.KEY, q, 8 * size(q) // (1 if k in (0, 5) else 9), bare, gave, 0, (first[0], 8 * size(first[0])) if first else None))
            trial = trial or ctl.trial
        again = lambda frames: R.replay(R.Vp8Controller(64, 64, 90000, 30, 1).as_encoder(0), frames, trial)
        expect(again(frames) is None, 'the replay of a stream with a scene: %s' % again(frames))
        expect(again(frames[:5] + [frames[5][:7] + (None,)] + frames[6:]) is not None, 'a scene that nobody speaks of')
        expect(again(frames[:5] + [frames[5][:7] + ((frames[5][7][0] + 1, frames[5][7][1]),)] + frames[6:]) is not None, 'one tried at another index')


@case
def gate_vp8_headers(at):
    """vp8_enc_ref.py's `headers`: a stream whose every frame says what was asked for passes, and one with any field otherwise does not"""
    g = load('refs/vp8_enc_ref.py')
    said = []

    class Stream:   # (what the frames say is `said`; the port reads them otherwise)
        saved = None

        def __init__(self, tables):
            pass

        def header(self, reader, key):
            vars(self).update(said[reader])
    g.ref.Stream, g.ref.Reader, g.ref.Tables, g.ref.ivf_frames = Stream, lambda data, at: data[0], lambda: None, lambda stream: stream
    sets = dict(q=120, qstep=3, sharp=5, level=9, parts=4, version=1, force=4, keyint=9, refs=3)

    def right(n, **k):
        """n frames as the settings want them: the fourth picture is forced to be a key frame, and golden is renewed eight behind that"""
        said.clear()
        stream = []
        for i in range(n):
            key = i in (0, 4, 13)
            said.append(dict(color=0, clamping=0, q=(120 + 3 * i) % 128, sharp=5, level=9, simple=1, parts=4, keep=1, new_last=1, seg=0, adjust=0, new_gf=int(key or i == 12), new_arf=int(key), copy_gf=0,
                             copy_arf=2 * (i == 12), q_delta=[0] * 5, can_skip=1, bias=[0] * 4))
            tag = (0 if key else 1) | 1 << 1 | 1 << 4 | 40 << 5
            stream.append(tag.to_bytes(3, 'little') + (b'\x9d\x01\x2a' + (33).to_bytes(2, 'little') + (17).to_bytes(2, 'little') if key else b'') + bytes([i]) * 40)
        return stream

    def told(stream, **k):
        try:
            return g.headers(stream, 33, 17, dict(sets, **k), 'tables')
        except g.Wrong as x:
            return str(x)
    expect(told(right(16)) == 16, 'the sound one: %s' % told(right(16)))
    for i in (0, 4, 12, 15):
        for x in ('q', 'sharp', 'level', 'simple', 'parts', 'keep', 'new_last', 'seg', 'adjust', 'new_gf', 'new_arf', 'copy_gf', 'copy_arf', 'can_skip', 'q_delta', 'bias'):
            stream = right(16)
            was = said[i][x]
            said[i][x] = [1] + was[1:] if isinstance(was, list) else was ^ 1
            got = str(told(stream))
            expect(got.startswith('frame %d, its header: %s is %s and not %s' % (i, x, said[i][x], was)), '%s of frame %d: %s' % (x, i, got))
    for x in ('color', 'clamping'):                  # (which a key frame alone says)
        stream = right(16)
        said[4][x] = 1
        expect(str(told(stream)).startswith('frame 4, its header: %s is 1 and not 0' % x), '%s: %s' % (x, told(stream)))
    for x, v in (('q', 121), ('qstep', 4), ('sharp', 0), ('level', 0), ('parts', 1), ('version', 3), ('force', 0), ('force', 5), ('keyint', 0), ('keyint', 8), ('refs', 1), ('refs', 2), ('decide', 15), ('first', 39)):
        expect('its header' in str(told(right(16), **{x: v})), 'another %s' % x)
    expect(told(right(16), level=-1) == 16, "a level that is the encoder's")
    expect('level is 9 and not 45' in str(told(right(16), level=-1, decide=55)), 'and one that is three eighths of the index')
    for what, at, bit in (('hidden', 0, 1 << 4), ('of another version', 0, 1 << 2), ('of another width', 6, 1), ('scaled', 7, 64), ('of another height', 8, 1)):
        stream = right(16)
        stream[4] = stream[4][:at] + bytes([stream[4][at] ^ bit]) + stream[4][at + 1:]
        expect(str(told(stream)).startswith('frame 4, its header'), 'one that is %s: %s' % (what, told(stream)))


@case
def gate_vpx_streams(at):
    """what conformance-vp8.py and -vp9.py make of invalid files, of several streams in one and of clips that libvpx's encoder makes (0.11.4): each
    can go red, and what is no witness of anything is not a pass"""
    for name in ('conformance-vp8.py', 'conformance-vp9.py'):
        nine = name.endswith('vp9.py')
        g = load(name)
        g8, ref = g.gate8 if nine else g, g.ref
        wd = os.path.join(at, 'nine' if nine else 'eight')
        g.WORK, g.vpx.TRACED, ref.SPEC, g8.ENCODER = wd, os.path.join(wd, 'traced'), os.path.join(wd, 'text'), os.path.join(wd, 'vpxenc')
        os.makedirs(g.vpx.TRACED)
        os.makedirs(os.path.join(wd, 'build'))
        there = {'ffmpeg'}
        g.shutil = types.SimpleNamespace(which=lambda tool: tool if tool in there else None, rmtree=shutil.rmtree)
        for f in (os.path.join(g.vpx.TRACED, 'vpxdec'), ref.SPEC, g8.ENCODER):
            open(f, 'w').close()
        file = os.path.join(wd, 'file')
        make = g.ivf if nine else lambda chunks: ref.ivf(chunks, 64, 64)

        def told(sec, v, says=None):
            got = g.case(v, sec)[2:]
            expect(got[0] == ('REGRESSED' if says else 'MATCHED') and (says or '') in got[1], '%s %s, %s: %s' % (name, sec, says, got))
        with open(file, 'wb') as f:
            f.write(make([b'\0abc', b'\0def']))

        # invalid ones: something of them is refused
        v, end = types.SimpleNamespace(name='v', file=lambda: (file, None)), {'why': None, 'refused': 1, 'large': False}

        def hurt(wd_, stream, *a):
            a[-1]['refused'] += end['refused']
            return end['why']
        sound_hurt, g.hurt = g.hurt, hurt
        if nine:
            def outcomes(*a):
                if end['large']:
                    raise ref.TooLarge
                return []
            ref.outcomes = outcomes
        ref.Tables = lambda: None
        told('invalid', v)
        end['refused'] = 0
        told('invalid', v, 'nothing of it is refused')
        end.update(refused=1, why='its frames are')
        told('invalid', v, 'its frames are')
        v.file = lambda: (None, 'skip: no network')
        expect(g.case(v, 'invalid')[2:] == ('SKIPPED', 'no network'), 'one that is not there')
        v.file = lambda: (file, None)
        g8.manifest = g.manifest = lambda: []
        if nine:   # too large for the port: libvpx is the judge, of each run of frames between two that are refused
            end['large'] = True
            first, second = ['F 0 1 1 0 8 8', 'p 1 2 3'], ['F 1 0 1 0 8 8', 'p 4 5 6']
            again = ['F 0 0 1 0 8 8', 'p 4 5 6']   # (the second, read by itself: another number)
            lines, runs = {'x': None}, {}
            g.driven = lambda wd_, stream, poison=False: ((lines['x'], 'SUMMARY used=0 frames 2 passed 0 error 0 unlike 0', []), None)

            def traced(wd_, path):
                with open(path, 'rb') as f:
                    return runs[b' '.join(ref.chunks(f.read()))]
            g.traced = traced
            both, one, two = b'\0abc \0def', b'\0abc', b'\0def'
            for x, by, says in (
                    (first + ['E 1 1'], {both: (first + ['E 1'], 1)}, None), (first + ['E 1 1'], {both: (first, 1)}, None), (['E 0 1'] + second, {one: ([], 1), two: (again, 0)}, None),
                    (['E 0 1', 'E 1 77'], {one: ([], 1)}, None), (first + ['E 1 1'], {both: (first + second, 0)}, 'libvpx reads 2 of the 1 frames'),
                    (first + ['E 1 1'], {both: (first, 0)}, 'ends with exit 0'), (['F 0 1 1 0 8 8', 'p 1 2 4', 'E 1 1'], {both: (first, 1)}, 'libvpx reads 1 of the 1 frames'),
                    (['E 0 1'] + second, {one: ([], 1), two: (again[:1] + ['p 4 5 7'], 0)}, 'from number 1 on'), (['E 0 1'] + second, {one: ([], 1), two: ([], 1)}, 'libvpx reads 0 of the 1 frames'),
                    (['E 0 1'] + second, {one: (first, 0), two: (again, 0)}, 'from number 0 on'), (first + second, {both: (first + second, 0)}, 'nothing of it is refused'),
                    (first, {}, 'cannot judge: 2 frames, and 1 are told of')):
                lines['x'] = x
                runs.clear()
                runs.update(by)
                told('invalid', v, says)
            end['large'] = False
        g.hurt = sound_hurt

        # several in one file: a cut one, then a whole one, all of whose pictures come with the MD5s of each
        key = b'\x10' if not nine else b'\x82'
        parts = [[[key + b'a', key + b'b', key + b'c'], ['a', 'b', 'c'], 2], [[key + b'd', key + b'e'], ['d', 'e'], 2]]
        v = types.SimpleNamespace(name='j', parts=lambda vectors, kinds: (parts, None))
        if nine:
            says = [x for n in range(4) for x in ('F %d 1 1 0 8 8' % n, 'p %d 0 0' % n)]
            good, error = [(n, x) for n, x in enumerate('abde')], ' passed 0 error %d '
        else:
            says, good, error = ['F %d 1 1 0 8 8' % n for n in range(4)], list('abde'), ' passed=0 error=%d'

        def joined(sums=None, theirs=None, code=0, stops=0, says_=None):
            text = says if theirs is None else theirs
            if nine:
                g.driven = lambda wd_, stream, poison=False: ((says, 'x' + error % stops, good if sums is None else sums), None)
                g.traced = lambda wd_, path: (text, code)
            else:
                g.driven = lambda prog, wd_, stream, poison=False: ((says, good if sums is None else sums, 'x' + error % stops), None)
                g.traced = lambda wd_, path: None if code else text
            told('joined', v, says_)
        joined()
        joined(good[:3], says_='the first wrong one' if nine else '3 pictures of 4')
        joined(good[:2] + [good[3], good[2]], says_='the first wrong one')
        joined(theirs=says[:-1] + ['p 9'], says_='line')
        joined(code=1, says_='libvpx does not decode it')
        joined(stops=1, says_='error')
        v.parts = lambda vectors, kinds: (None, 'skip: no network')
        expect(g.case(v, 'joined')[2:] == ('SKIPPED', 'no network'), 'streams that are not there')
        # what is joined: files of more than one kind, the last of them whole, the same every time
        stock = [types.SimpleNamespace(name='%d' % n, pictures=n, files=lambda n=n: ((file, ['%d' % n]), None)) for n in range(1, 40)]
        turn = iter(range(10 ** 6))
        for k in range(20):
            got, why = g8.Joined(k).parts(stock, lambda data: ([b'1', b'2', b'3'], next(turn) // 4))
            expect(why is None and 3 <= len(got) <= 5 and got[-1][2] == 3 and all(1 <= n <= 3 and int(sums[0]) <= g8.SHORT for _, sums, n in got), 'what is joined: %s' % (got,))
        first = [g8.Joined(k).parts(stock, lambda data: ([b'1'] * 9, id(data)))[0] for k in (3, 3, 4)]
        expect(first[0] == first[1] != first[2], 'the same every time')

        # clips: made, read by every judge alike, and with what they are there for
        clip = g8.Clip('c', 'test', '16x16', '--good', 'sharp=1 !key=0')
        made = {'why': None}
        g8.encoded = lambda v_, wd_, codec: (None, made['why']) if made['why'] else (make([b'\x10a', b'', b'\x10b']), None)
        had = {'x': {'sharp=1'}}
        if nine:
            other, port, ff = {'theirs': says}, {'x': [('read', says[k:k + 2]) for k in range(0, 8, 2)]}, {'x': list('abde')}
            g.driven = lambda wd_, stream, poison=False: ((says, 'x' + error % other.get('stops', 0), good), None)
            g.traced = lambda wd_, path: (other['theirs'], other.get('code', 0))
            ref.outcomes, g.by_ffmpeg, g.elements = lambda *a: list(port['x']), lambda path: ff['x'], lambda stream, lines: had['x']
            told('vpxenc', clip)
            for where, x, says_ in ((other, {'theirs': says[:-1] + ['p 9 9 9']}, 'libvpx, line 8'), (other, {'code': 1}, 'libvpx, it does not decode'), (other, {'stops': 1}, 'error 1'),
                                    (port, {'x': port['x'][:3] + [('read', ['F 3 1 1 0 8 8', 'p 7 7 7'])]}, 'drishti and the port, line 8'),
                                    (port, {'x': port['x'][:3] + [('refused', 'why')]}, 'the port does not read frame 3'), (ff, {'x': []}, 'ffmpeg has 0 pictures'),
                                    (ff, {'x': list('abdf')}, 'the first other one [3]'), (ff, {'x': list('abd')}, 'ffmpeg has 3 pictures')):
                was = dict(where)
                where.update(x)
                told('vpxenc', clip, says_)
                where.clear()
                where.update(was)
        else:
            asked, port = [], {'x': ((['F 0 1 1 0 8 8', 'F 1 0 0 0 8 8'], [], 'x' + error % 0), None)}
            g.ported = lambda wd_, frames, tables, asked_: (asked.append(frames), port['x'])[1]
            g.header_elements = lambda path: had['x']
            told('vpxenc', clip)
            expect(asked == [[b'\x10a', b'\x10b']], 'a frame of no bytes is none')
            clip.has += ' hidden=1'
            told('vpxenc', clip)
            port['x'] = (None, 'ffmpeg has 1 pictures')
            told('vpxenc', clip, 'ffmpeg has 1 pictures')
            port['x'] = ((['F 0 1 1 0 8 8'], [], 'x' + error % 1), None)
            told('vpxenc', clip, 'error=1')
            port['x'] = ((['F 0 1 1 0 8 8'], [], 'x' + error % 0), None)
            told('vpxenc', clip, 'the stream has no hidden=1')
            clip.has = 'sharp=1 !key=0'
        for x, says_ in (({'key=1'}, 'the stream has no sharp=1'), ({'sharp=1', 'key=0'}, 'the stream has key=0')):
            had['x'] = x
            told('vpxenc', clip, says_)
        made['why'] = 'cannot judge: no clip'
        told('vpxenc', clip, 'no clip')
        expect(len({c.name for c in g.clips()}) == g.CASES['vpxenc'] and all(c.source in g8.SOURCES for c in g.clips()), 'the clips by name')
        there.clear()
        expect(g.case(clip, 'vpxenc')[2:] == ('SKIPPED', 'no ffmpeg'), 'without ffmpeg')
        os.remove(g8.ENCODER)
        expect(g.case(clip, 'vpxenc')[2] == 'SKIPPED', 'without the encoder')
    # the encoder that makes nothing, and what makes it a clip
    g = load('conformance-vp8.py')
    clip, ran = g.Clip('c', 'zoom', '34x18', '--good --cpu-used=1', '', 5, 'yuv444p'), []

    def run(how, **k):
        ran.append(how)
        fails = len(ran) in fail
        if how[0] != 'ffmpeg' and fails == odd:
            with open(how[how.index('-o') + 1], 'wb') as f:
                f.write(b'stream')
        return types.SimpleNamespace(returncode=int(fails), stderr='')
    g.subprocess, g.ENCODER = types.SimpleNamespace(run=run, DEVNULL=0), 'vpxenc'
    none = (None, 'cannot judge: vpxenc makes no stream: ')
    for fail, odd, want in (((), False, (b'stream', None)), ((1,), False, (None, 'cannot judge: ffmpeg makes no clip')), ((2,), False, none),
                            ((2,), True, none), ((), True, none)):   # (one that fails and leaves a part, one that is well and leaves nothing)
        ran.clear()
        for f in os.listdir(at):
            if f == 'clip.ivf':
                os.remove(os.path.join(at, f))
        expect(g.encoded(clip, at, 'vp9') == want, 'encoded: %s' % (want,))
        expect('34x18' in ran[0][ran[0].index('-i') + 1] and ran[0][ran[0].index('-pix_fmt') + 1] == 'yuv444p' and '5' in ran[0], 'the clip as it is asked for')
    ran.clear()
    fail, odd = (), False
    g.encoded(clip, at, 'vp9')
    expect({'--codec=vp9', '--good', '--cpu-used=1', '--width=34', '--height=18', '--threads=1'} <= set(ran[1]), 'the encoder as it is asked: %s' % ran[1])


def made_once(g, *names):
    """the lists of a gate's clips, which are the same each time it runs, and take two seconds: once for all of a case's runs"""
    for name in names:
        setattr(g, name, functools.lru_cache(None)(getattr(g, name)))


@case
def gate_vpx_generated(at):
    """the known answers that a port makes are held to it: a file changed by hand, a port that has changed, one that fails"""
    port, answers = os.path.join(at, 'port.py'), os.path.join(at, 'answers.cyr')
    for name in ('conformance-vp8.py', 'conformance-vp9.py'):
        g = load(name)
        g.NEED['tables'], g.WORK, g.GENERATED = (), at, {answers: (port, 'suite')}
        v = getattr(g, 'gate8', g).Whole(answers)
        for says, code, holds, fine in (('one', 0, 'one', True), ('one', 0, 'two', False), ('one', 3, 'one', False)):
            with open(port, 'w') as f:
                f.write('import sys\nprint(%r if sys.argv[1:] == ["suite"] else "")\nsys.exit(%d)\n' % (says, code))
            with open(answers, 'w') as f:
                f.write(holds + '\n')
            got = g.case(v, 'tables')[2:]
            expect(got[0] == ('MATCHED' if fine else 'REGRESSED') and (fine or 'is not what' in got[1]), '%s, %s, exit %d: %s' % (name, holds, code, got))


@case
def gate_vp8_command(at):
    """conformance-vp8.py from the command line: it judges nothing by a driver that did not build or a libvpx of another script, and a part of
    it is not all of it"""
    t = Tree(at, 'scripts')
    data = b'x'
    t.write('build/vpx-vectors/v', 'x')
    t.write('build/vpx-vectors/v.md5', hashlib.md5(b'abcdefg').hexdigest() + '  v-3x1-0001.i420\n')
    with open(t.path('build/vpx-vectors/v.md5'), 'rb') as f:
        t.write('tests/vp8/vectors.tsv', '# name\nv\t%s\t%s\t1\n' % (hashlib.sha256(data).hexdigest(), hashlib.sha256(f.read()).hexdigest()))
    os.makedirs(t.path('tests/vp8/seeds'))
    t.write('tests/vp8/invalid.tsv', '# name\n')

    def compiler(write=True, code=0):
        body = 'for a; do out=$a; done\n'
        if write:
            body += ("cat > $out <<'X'\n#!/bin/sh\necho 'F 0 1 1 0 3 1' > build/vp8-frames.txt\nprintf abcdefg > build/vp8-out.yuv\n"
                     'echo SUMMARY used=$([ -e build/vp8-poison ] && echo 1 || echo 0) frames=1 pictures=1 passed=0 error=0\nX\nchmod +x $out\n')
        t.stub('cyrius', body + 'exit %d\n' % code)
    gate, one = ('python3', '-I', 'scripts/conformance-vp8.py'), {'VP8_CONF_SECTIONS': 'decode', 'VP8_CONF_ONLY': '^v$'}
    compiler()
    expect('1 matched, 0 REGRESSED' in t.green(*gate, env=one), 'the sound run')
    t.red('no section decoed', *gate, env=dict(one, VP8_CONF_SECTIONS='decoed'))
    t.red('', *gate, env=dict(one, VP8_CONF_ONLY='nothing-has-this-name'))
    t.write('ref/libvpx-trace/vpxdec', '')
    t.red('vpx_ref.py build', *gate, env=one)   # (no mark on it, or another's)
    t.write('ref/libvpx-trace/made-by', 'another\n')
    t.red('vpx_ref.py build', *gate, env=one)
    t.write('ref/libvpx-trace/made-by', load('refs/vpx_ref.py').recipe())
    t.green(*gate, env=one)
    # all of the sections, each case a stub: the number of cases there are to be, and what the random ones had between them
    g = load('conformance-vp8.py')
    g.WORK, g.SEEDS_AT = t.path('build/work'), t.path('tests/vp8/seeds')
    made_once(g, 'owns', 'sizes', 'long', 'matrix')
    for n in range(14):
        t.write('tests/vp8/seeds/s%d.ivf' % n, '')
    g.subprocess = types.SimpleNamespace(run=lambda how, **k: (open(how[-1], 'w').close(), types.SimpleNamespace(returncode=0))[1], DEVNULL=0)
    g.PROG, g.PROG_BOOLS, g.PROG_AGAIN, g.PROG_ENC, g.vpx.TRACED = (t.path('build/' + x) for x in ('p', 'q', 'r', 's', 'none'))
    g.manifest = lambda: [types.SimpleNamespace(name='v%d' % n) for n in range(62)]
    g.case = lambda v, sec: (sec, v.name, 'MATCHED', '')
    g.lib.run = lambda jobs, n: [f(*a) for f, a in jobs]
    had = []

    def variety(cases):
        had.append(len(cases))
        return 'random', 'random-all', g.case(types.SimpleNamespace(name='all'), 'variety')[2], ''
    g.variety, g.wraps = variety, lambda cases: True
    g.the_same = lambda ran: ('rewrite', 'rewrite-all', g.case(types.SimpleNamespace(name='all'), 'the same')[2], '')
    g.everything = lambda ran: ('enc', 'enc-all', g.case(types.SimpleNamespace(name='all'), 'everything')[2], '')
    g.all_rates = lambda ran: ('rate', 'rate-all', g.case(types.SimpleNamespace(name='all'), 'all rates')[2], '')
    g.all_sizes = lambda ran, least: ('matrix', 'matrix-all', g.case(types.SimpleNamespace(name='all'), 'all sizes')[2] if len(ran) == 125 and least is g.MATRIX_LEAST else 'REGRESSED', '')
    g.bar = lambda codec, ran: ('bd', 'bd-all', g.case(types.SimpleNamespace(name='all'), 'bar')[2] if (codec, len(ran)) == ('vp8', 32) else 'REGRESSED', '')

    def main(**env):
        old = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith('VP8_CONF_')}
        os.environ.update(env)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                return g.main()
        finally:
            for k in env:
                del os.environ[k]
            os.environ.update(old)
    os.makedirs(g.WORK)
    left = [g.Seeds('random', 0, 1), g.Seeds('large', 0, 1), g.owns()[0], g.Rate(*g.RATES[0]), g.matrix()[0], g.points('vp8')[0]]
    for v in left:                                   # (what the last run had is not what this one has)
        t.write('build/work/had-' + v.name, '{}')
    expect(main() == 0 and had == [40], 'every case there is: %s, %s' % (main(), had))
    expect(not [x for x in os.listdir(g.WORK) if x.startswith('had-')], 'what the cases of another run had is still there')
    sound = g.case
    for sec in list(g.CASES) + ['variety', 'the same', 'everything', 'all rates', 'all sizes', 'bar']:
        g.case = lambda v, s, sec=sec: (s, v.name, 'REGRESSED' if s == sec else 'MATCHED', '')
        expect(main() == 1, 'a red one among %s' % sec)
        g.case = sound
    g.wraps = lambda cases: False
    expect(main() == 1, 'large streams without a vector past 16 bits')
    g.wraps = lambda cases: True
    for sec, n in g.CASES.items():
        g.CASES[sec] = n + 1
        if sec not in ('random', 'large'):   # (these are made by the number)
            expect(main() == 1, 'a case of %s fewer than there are to be' % sec)
        g.CASES[sec] = n
    compiler(write=False)   # (the last build's program is still there)
    t.red('driver build FAILED', *gate, env=one)
    compiler(code=1)
    t.red('driver build FAILED', *gate, env=one)


@case
def gate_vp9_rewrite(at):
    """conformance-vp9.py's `rewrite`: a stream behind drishti's writers has every picture it had before them, by libvpx, and no fewer frames
    with the very bytes than there were; and drawn streams of more than 8 bits are passed over"""
    g = load('conformance-vp9.py')
    g.WORK, g.PROG_AGAIN, g.vpx.TRACED, g.ref.SPEC = at, os.path.join(at, 'driver'), os.path.join(at, 'traced'), os.path.join(at, 'text')
    os.makedirs(g.vpx.TRACED)
    plain, deep = g.ivf([b'\x82one', b'\x86two']), g.ivf([b'\x82one', b'\x92two'])
    for name, b in ((os.path.join(g.vpx.TRACED, 'vpxdec'), b''), (g.ref.SPEC, b''), (os.path.join(at, 'v'), plain), (os.path.join(at, 'again'), g.ivf([b'\x82one', b'\x86three']))):
        with open(name, 'wb') as f:
            f.write(b)
    expect(g.eight(plain) and not g.eight(deep), 'profile 2 has more than 8 bits')
    good = ['F 0 1 1 0 3 1', 'b 0 9 9 0a', 'm 1 2', 'p 1 1 1', 'X 1 0', 'p 1 1 1']
    v = types.SimpleNamespace(name='v', pictures=2, files=lambda: ((os.path.join(at, 'v'), []), None))
    says = {'before': (good, 0), 'behind': (good, 0)}
    g.traced = lambda wd, stream: says['behind' if stream.endswith('vp9-again.ivf') else 'before']

    def told(summary='SUMMARY frames=2 same=1 alike=2 error=0', code=0, v=v, **lines):
        says.update({'before': (good, 0), 'behind': (good, 0)}, **lines)
        with open(g.PROG_AGAIN, 'w') as f:
            f.write("#!/bin/sh\n[ -e build/vp9-input.ivf ] || exit 9\ncp '%s' build/vp9-again.ivf\necho '%s'\nexit %d\n" % (os.path.join(at, 'again'), summary, code))
        os.chmod(g.PROG_AGAIN, 0o755)
        return g.case(v, 'rewrite')
    expect(told()[2:] == ('MATCHED', '2 frames of 1 streams, 1 of them the same bytes'), 'the sound one: %s' % (told(),))
    expect(told(behind=(good[:1] + ['b 0 8 8 0b', 'm 1 3'] + good[3:], 0))[2] == 'MATCHED', 'other bools may say the same')
    for what, k, why in (('another picture', dict(behind=(good[:3] + ['p 1 2 1'] + good[4:], 0)), 'line 2'), ('another hidden from who plays it', dict(behind=(['F 0 1 0 0 3 1'] + good[1:], 0)), 'line 1'),
                         ('a frame less', dict(behind=(good[:4], 0)), 'behind the writers'), ('one that libvpx cannot read', dict(behind=(good, 1)), 'exit 1'),
                         ('one that it never could', dict(before=(good, 1)), 'does not decode'), ('one of which it says nothing', dict(before=([], 0)), 'does not decode'),
                         ('a driver that stops', dict(summary='SUMMARY frames=2 same=1 alike=2 error=1'), 'exit 0'), ('one that fails', dict(code=1), 'exit 1'),
                         ('one that leaves out a frame', dict(summary='SUMMARY frames=1 same=1 alike=1 error=0'), '1 frames written'),
                         ('one that says of itself what is not so', dict(summary='SUMMARY frames=2 same=2 alike=2 error=0'), 'says that 2 frames are the same bytes, and 1 are')):
        got = told(**k)
        expect(got[2] == 'REGRESSED' and why in got[3], '%s: %s' % (what, got))
    g.ref.Tables, g.ref.drawn = lambda: None, lambda seed, tables, large: (deep if seed == 4 else plain,)
    drawn = g.gate8.Seeds('drawn', 1, 3)
    expect(told(v=drawn)[1:] == ('drawn-1', 'MATCHED', '4 frames of 2 streams, 2 of them the same bytes'), 'two of three drawn ones: %s' % (told(v=drawn),))
    g.SAME, g.EIGHT = 3, 5
    whole = lambda *n: [('rewrite', 'v%d' % i, 'MATCHED', '9 frames of 1 streams, %d of them the same bytes' % x) for i, x in enumerate(n)] + [('rewrite', 'drawn-0', 'MATCHED', '9 frames of 5 streams, 9 of them the same bytes')]
    expect(g.the_same(whole(1, 2))[2] == 'MATCHED' and g.the_same(whole(1, 1))[2] == g.the_same(whole(1, 3))[2] == 'REGRESSED', 'as many as there were')
    g.EIGHT = 6
    expect(g.the_same(whole(1, 2))[2] == 'REGRESSED', 'a drawn stream less')
    expect(g.the_same(whole(5) + [('rewrite', 'v9', 'REGRESSED', 'line 3')])[2] == 'REGRESSED', 'one that was not judged')
    os.remove(os.path.join(g.vpx.TRACED, 'vpxdec'))
    expect(told()[2] == 'SKIPPED', 'without libvpx')


@case
def gate_vp9(at):
    """conformance-vp9.py: a stream matches when each of its lines is libvpx's and a player's pictures have the MD5s, in both kinds of memory; a
    drawn one when both have the port's; and of a damaged one no more and no less is refused than the port says, and libvpx says so too but where it is known not to"""
    g = load('conformance-vp9.py')
    ref, vpx = g.ref, g.vpx
    g.WORK, g.PROG, vpx.TRACED, g.SEEDS_AT = at, os.path.join(at, 'driver'), os.path.join(at, 'traced'), os.path.join(at, 'seeds')
    g.PROG_PLAIN, ref.SPEC = os.path.join(at, 'plain'), os.path.join(at, 'text')
    os.makedirs(vpx.TRACED)
    os.makedirs(g.SEEDS_AT)
    chunk = b'\x80'
    ivf = ref.vp8.ivf([chunk] * 3, 16, 16)
    for name, b in ((os.path.join(vpx.TRACED, 'vpxdec'), b''), (ref.SPEC, b''), (os.path.join(at, 'v'), ivf), (os.path.join(g.SEEDS_AT, 'v.ivf'), ivf)):
        with open(name, 'wb') as f:
            f.write(b)
    good = [['F 0 1 1 0 8 8', 'h 0 0 0 8 0 0 1 1 1', 'b 0 9 5 0a', 'b 1 9 5 0b', 't 1 2 0c', 'm 0d 0e', 'c 1 2 3 4', 'p 5 6 7'],
            ['F 1 0 1 0 8 8', 'h 0 0 0 8 0 0 1 1 2', 'b 0 9 5 1a', 'b 1 9 5 1b', 't 1 2 1c', 'm 1d 1e', 'c 1 2 3 5', 'p 8 8 8'], ['X 2 0', 'p 5 6 7']]
    flat = [x for f in good for x in f]
    expect(g.showing(ivf, flat) == [0, 1, 2] and g.showing(ivf, [x.replace('F 1 0 1', 'F 1 0 0') for x in flat]) == [0, 2], 'the chunks that show a picture')
    md5 = [hashlib.md5(x).hexdigest() for x in (b'one', b'another', b'one')]
    v = types.SimpleNamespace(name='v', seeds=range(2), pictures=3, files=lambda: ((os.path.join(at, 'v'), md5), None))

    def driver(lines=flat, shipped=None, **k):
        """the two builds: the one without the trace has no bools and no tokens to speak of"""
        build(g.PROG, lines, **k)
        build(g.PROG_PLAIN, shipped or [x[0] + ' 1 0 7' if x[0] in 'bt' else x for x in lines], **k)

    def build(prog, lines, summary='SUMMARY used=%d frames 3 passed 0 error 0 unlike 0', code=0, used=None, sees=True, yuv='oneanotherone', sizes=((0, 3), (1, 7), (2, 3))):
        with open(prog, 'w') as f:
            f.write("#!/bin/sh\ncat > build/vp9-frames.txt <<'E'\n%s\nE\n" % '\n'.join(lines))
            f.write("printf %%s '%s' > build/vp9-out.yuv\nprintf '%s' > build/vp9-out.txt\n" % (yuv, ''.join(' %d %d\\n' % x for x in sizes)))
            if used is not None:
                f.write("[ -e build/vp9-poison ] && cat > build/vp9-frames.txt <<'E'\n%s\nE\n" % '\n'.join(used))
            f.write("u=0; [ -e build/vp9-poison ] && u=%d\nprintf '%s\\n' $u\nexit %d\n" % (sees, summary, code))
        os.chmod(prog, 0o755)
    libvpx = {'lines': flat, 'code': 0}

    def trace(stream, **out):
        if libvpx['lines'] is not None:
            with open(out['VPX_TRACE'], 'w') as f:
                f.write(''.join(x + '\n' for x in libvpx['lines']))
        return libvpx['code']
    vpx.trace = trace

    def told(sec, **k):
        driver(**k)
        return g.case(v, sec)[2:]
    expect(told('bools') == ('MATCHED', '3 frames, 20 bools, 3 pictures published'), 'the sound reading: %s' % (told('bools'),))
    for i in range(len(flat)):
        expect(told('bools', lines=flat[:i] + [flat[i] + '1'] + flat[i + 1:])[0] == 'REGRESSED', 'line %d is another' % i)
    for what, k, says in (
            ('a frame less', dict(lines=flat[:8]), '8 lines, the other 18'), ('a picture that is another', dict(yuv='oneanothertwo'), 'the picture of chunk 2'),
            ('one that is not there', dict(yuv='oneone', sizes=((0, 3), (2, 3))), 'the picture of chunk 1'), ('one that is cut', dict(yuv='onean'), 'cut short'),
            ('the last not there', dict(yuv='oneanother', sizes=((0, 3), (1, 7))), 'the picture of chunk 2'),
            ('one too many', dict(yuv='oneanotheroneone', sizes=((0, 3), (1, 7), (2, 3), (3, 3))), 'the picture of chunk 3'),
            ('one of another chunk', dict(sizes=((0, 3), (1, 7), (3, 3))), 'the picture of chunk 2'),
            ('a player that gets another', dict(summary='SUMMARY used=%d frames 3 passed 0 error 0 unlike 1'), 'a player gets another'),
            ('one more than it lists', dict(yuv='oneanotherone1'), 'more pictures'), ('another line in used memory alone', dict(used=flat[:-1] + ['p 5 6 8']), 'in used memory'),
            ('a stream that stops it', dict(summary='SUMMARY used=%d frames 3 passed 0 error 1 unlike 0'), 'error 1'),
            ('a frame passed over', dict(summary='SUMMARY used=%d frames 3 passed 1 error 0 unlike 0'), 'passed 1'),
            ('a driver that fails', dict(code=1), 'exit 1'), ('one that says nothing', dict(summary=''), 'exit 0'),
            ('one that does not see that its memory is to be used', dict(sees=False), 'SUMMARY used=0')):
        got = told('bools', **k)
        expect(got[0] == 'REGRESSED' and says in got[1], '%s: %s' % (what, got))
    for i, x in enumerate(flat):
        got = told('bools', shipped=flat[:i] + [x + '1'] + flat[i + 1:])
        expect(got[0] == ('MATCHED' if x[0] in 'bt' else 'REGRESSED') and (x[0] in 'bt' or 'in used memory' in got[1]), 'line %d is another as it is shipped: %s' % (i, got))
    expect(told('bools', shipped=flat[:8])[0] == 'REGRESSED', 'a frame less as it is shipped')
    v.files = lambda: ((os.path.join(at, 'v'), md5[:2]), None)
    expect('3 pictures are shown, and there are 2 MD5s' in told('bools')[1], 'fewer MD5s than pictures')
    v.files = lambda: ((os.path.join(at, 'v'), md5), None)
    for lines, code in ((flat, 1), (None, 0), ([], 0)):
        libvpx.update(lines=lines, code=code)
        expect(told('bools')[0] == 'REGRESSED', 'a libvpx that fails, or says nothing')
    libvpx.update(lines=flat, code=0)
    v.files = lambda: (None, 'skip: no network')
    expect(told('bools') == ('SKIPPED', 'no network'), 'a stream that is not there')
    v.files = lambda: (None, 'another file')
    expect(told('bools') == ('REGRESSED', 'another file'), 'a stream that is another')

    ref.Tables, ref.drawn = lambda: None, lambda seed, tables, large: (
        ivf + b'%d' % seed, [[x for x in f if x[0] != 'p'] for f in good] if large else good, {('large' if large else 'a', seed)})
    v.kind = 'random'
    expect(told('random')[0] == 'MATCHED', 'drawn streams: %s' % (told('random'),))
    got = told('random', sizes=((0, 3), (1, 7)), yuv='oneanother')
    expect(got[0] == 'REGRESSED' and 'a player gets pictures of the chunks [0, 1]' in got[1], 'a picture a player does not get: %s' % (got,))
    other = flat[:10] + ['b 0 9 5 ff'] + flat[11:]
    got = told('random', lines=other)
    expect(got[0] == 'REGRESSED' and 'drishti and the port, line 11' in got[1], 'drishti reads another: %s' % (got,))
    libvpx['lines'] = other
    got = told('random')
    expect(got[0] == 'REGRESSED' and 'libvpx' in got[1], 'libvpx reads another: %s' % (got,))
    libvpx.update(lines=flat, code=1)
    expect(told('random')[0] == 'REGRESSED', 'libvpx does not read it')
    libvpx['code'] = 0
    # what the drawn ones had between them
    draws = [types.SimpleNamespace(name='r%d' % k, seeds=range(k, k + 1), kind='random') for k in range(2)]
    g.SEEDS, g.THINGS = 1, 2
    driver()
    expect(g.variety(draws)[2] == 'REGRESSED', 'none of them judged')
    for d in draws:
        expect(g.case(d, 'random')[2] == 'MATCHED', 'a sound one')
    expect(g.variety(draws)[2] == 'MATCHED', 'all of them: %s' % (g.variety(draws),))
    for things in (1, 3):
        g.THINGS = things
        expect(g.variety(draws)[2] == 'REGRESSED', 'a thing more or less than there was')
    g.LARGE, g.FAR = 1, {"('large', 0)", "('large', 1)"}
    for d in draws:
        d.name, d.kind = 'l' + d.name, 'large'
    expect(g.variety(draws)[:3] == ('large', 'large-all', 'REGRESSED'), 'no large one judged')
    for d in draws:
        expect(g.case(d, 'large')[2] == 'MATCHED', 'a sound large one')
    expect(g.variety(draws)[2] == 'MATCHED', 'all of them: %s' % (g.variety(draws),))
    g.FAR.add('what none has')
    expect('and none has what none has' in g.variety(draws)[3] and g.variety(draws)[2] == 'REGRESSED', 'large ones that lack something')

    # damaged ones: by the port the second frame is refused, and the third passed over
    g.HURT = 2
    end = {'frames': [('read', good[0]), ('refused', 'why'), ('passed', None)]}
    ref.damaged, ref.outcomes, ref.stray = lambda *a: ivf, lambda stream, tables, pictures: list(end['frames']), lambda c: False
    g.CODES['why'] = (9,)
    hurt = good[0] + ['E 1 9', 'E 2 77']

    def judged(says=None, lines=hurt, theirs=good[0] + ['E 1'], code=1):
        libvpx.update(lines=theirs, code=code)
        got = told('damaged', lines=lines)
        expect(got[0] == ('REGRESSED' if says else 'MATCHED') and (says or '') in got[1], '%s: %s' % (says, got))
    judged()
    judged(theirs=good[0])                                                # (it ended before it had begun with the frame)
    judged('its frames are', lines=good[0] + ['E 1 9', 'E 2 9'])
    judged('its frames are', lines=flat)
    judged('it has error 8 for: why', lines=good[0] + ['E 1 8', 'E 2 77'])
    judged('drishti and the port', lines=good[0][:-1] + ['p 9', 'E 1 9', 'E 2 77'])
    judged('libvpx reads another frame', theirs=good[0][:-1] + ['p 9', 'E 1'])
    end['frames'][0] = 'read', good[0][:-1] + ['p -']                      # (a picture that the standard does not define)
    judged(lines=good[0][:-1] + ['p 9', 'E 1 9', 'E 2 77'], theirs=good[0][:-1] + ['p 8', 'E 1'])
    judged('drishti and the port', lines=good[0][:-1] + ['E 1 9', 'E 2 77'])
    end['frames'][0] = 'read', good[0]
    judged('libvpx reads frame 1', theirs=good[0] + good[1])
    judged('libvpx reads frame 1', theirs=good[0], code=0)
    end['frames'][1] = 'refused', ref.PADDING
    judged('it has error 9 for', theirs=good[0] + good[1])
    judged(lines=good[0] + ['E 1 81', 'E 2 77'], theirs=good[0] + good[1])
    # a chunk that libvpx alone refuses: what is before it is judged, and nothing behind it
    end['frames'][1] = 'refused', 'why'
    last = iter([False, True] * 9)
    ref.stray = lambda c: next(last)
    judged(theirs=good[0])
    ref.stray = lambda c: next(last)
    last = iter([False, True] * 9)
    judged('libvpx reads another frame before number 1', theirs=[good[0][0] + '9'] + good[0][1:])
    ref.stray = lambda c: True
    judged(theirs=[])
    ref.stray = lambda c: False
    end['frames'] = [('refused', 'why'), ('refused', 'why'), ('passed', None)]
    judged('not every kind of frame was there', lines=['E 0 9', 'E 1 9', 'E 2 77'], theirs=['E 0'])
    end['frames'] = [('read', f) for f in good]
    libvpx.update(lines=flat, code=0)
    expect(told('damaged')[0] == 'REGRESSED', 'nothing refused at all')
    mixed = iter([[('read', f) for f in good], [('read', good[0]), ('refused', 'why'), ('passed', None)]] * 9)
    ref.outcomes = lambda stream, tables, pictures: next(mixed)
    judged('its frames are')                                              # (one of the two is another, whichever the driver says)
    ref.outcomes = lambda stream, tables, pictures: [('read', f) for f in good]
    judged('another frame before number 3', lines=flat, theirs=good[0] + ['E 1'])
    judged('libvpx refuses what drishti reads', lines=flat, theirs=flat + ['E 3'])
    judged('libvpx refuses what drishti reads', lines=flat, theirs=flat, code=1)
    with open(os.path.join(ROOT, 'src', 'vp9_tab.cyr')) as f:
        text = f.read()
    ref.tables = lambda: 'x'
    expect(told('tables')[0] == 'REGRESSED', "tables that are not the standard's")
    ref.tables = lambda: text[text.index('tables {\n') + 9:text.index('\n# }\n')]
    expect(told('tables')[0] == 'MATCHED', 'the tables as they are')
    os.remove(ref.SPEC)
    expect(told('tables')[0] == told('random')[0] == told('damaged')[0] == 'SKIPPED', 'without the text')
    v.files = lambda: ((os.path.join(at, 'v'), md5), None)
    libvpx.update(lines=flat, code=0)
    expect(told('bools')[0] == 'MATCHED', 'which the streams do not need')
    os.remove(os.path.join(vpx.TRACED, 'vpxdec'))
    expect(told('bools')[0] == 'SKIPPED', 'without libvpx')


@case
def api_vpx(at):
    """docs/api.md names every call, decision, mode, colour and error code that a caller of VP8's and VP9's may use"""
    with open(os.path.join(ROOT, 'docs', 'api.md')) as f:
        page = f.read()
    n, lacks = 0, []
    for name in sorted(x for x in os.listdir(os.path.join(ROOT, 'src')) if x.startswith(('vp8', 'vp9'))):
        with open(os.path.join(ROOT, 'src', name)) as f:
            text = f.read()
        calls = re.findall(r'^fn (vp[89]_(?:decoder_\w+|encoder_\w+|err_name))\(', text, re.M)
        words = re.findall(r'^    (VP[89](?:ENC_RC|ENC_DECIDE|_ERR|_CS)_\w+)', text, re.M)
        for x in calls + words:
            n += 1
            short = '_' + '_'.join(x.split('_')[2:])           # (`_BT_709`, behind its first one)
            if x != 'VP9ENC_DECIDE_MOST' and not re.search(r'\b%s\b' % x, page) and not re.search(r'`%s\b' % short, page):
                lacks.append(x)
    expect(n > 100 and not lacks, '%d names, and not on the page: %s' % (n, ', '.join(lacks)))


@case
def gate_vpx_matrix(at):
    """the sections `matrix`: no two values of two settings that are never together, no way in which a picture ends that none has, no setting that does not change; what a
    case says of its clips, and what of too few"""
    a, b = load('conformance-vp8.py'), load('conformance-vp9.py')
    made_once(a, 'sizes', 'long', 'matrix')
    made_once(b, 'sizes', 'ahead', 'exact', 'matrix')
    for g, cells, levels in ((a, a.spread([dict(w=w, h=h) for w in a.MATRIX_W for h in a.MATRIX_H], a.MATRIX, 1194), a.MATRIX), (b, a.spread([dict(w=w, h=h) for w in b.MATRIX_W for h in b.MATRIX_H], b.MATRIX, 1219), b.MATRIX)):
        names = ['w', 'h'] + list(levels)
        of = dict(levels, w=g.MATRIX_W, h=g.MATRIX_H)
        lacks = [(n, x, m, y) for n in names for m in names if n < m for x in of[n] for y in of[m] if not any(c[n] == x and c[m] == y for c in cells)]
        expect(not lacks and len(cells) == len(g.matrix()), 'never together: %s' % lacks[:4])
        at_all = [x for v in g.matrix() + (g.ahead() + g.exact() if g is b else g.long()) for c in v.clips for x in c.sets['at'].values()]
        had = {n: sum(n in x for x in at_all) for x in at_all for n in x}
        want = {'q', 'level', 'sharp', 'refs', 'keyint', 'key', 'rc', 'bps', 'fpsn', 'fpsd', 'buf', 'init', 'qmin', 'qmax', 'left'} | ({'parts'} if g is a else {'tiles', 'rows', 'aheadq'})
        expect(set(had) == want and min(had.values()) >= 15, 'how often each changes: %s' % had)
        cases = g.sizes() + (g.ahead() + g.exact() if g is b else g.long()) + g.matrix()
        expect(len(cases) + 1 == g.CASES['matrix'] and len({v.name for v in cases}) == len(cases), 'as many as there are to be: %d' % len(cases))
        # (the values that are to be together are in force when the first picture is coded)
        expect(all(min(c.sets['at'], default=1) > 0 for v in g.matrix() for c in v.clips), 'nothing takes their place before that')
    at_0 = [x for v in b.exact() for c in v.clips for x in [b.choices.over(dict(b.choices.DEFAULTS, **c.sets), c.frames)]]
    expect(len(at_0) == 32 and sum(x[0]['q'] == 0 != x[2]['q'] and x[4]['q'] == 0 for x in at_0) == 16 and all(x[0]['q'] == x[5]['q'] == 0 for x in at_0), 'index 0, left and entered')
    expect(b.lossy(b'aabbcc', b'aaxbcx', 3, lambda k: k != 1) == 2 and b.lossy(b'aabbcc', b'aaxbcc', 3, lambda k: k != 1) is None, 'the picture that is not its source')
    expect([a.choices.smallest(*x) for x in ((1, 1), (28, 1), (32, 24))] == [22, 25, 44], 'as many bytes as a picture shown again may have')
    ends = lambda g, of: len({of(c) for v in g.sizes() for c in v.clips})
    expect(ends(a, lambda c: (c.w % 16, c.h % 16)) == 256, 'every end within a macroblock')
    expect(ends(b, lambda c: (c.w % 8, c.h % 8)) == 64 == ends(b, lambda c: ((c.w + 7) // 8 % 8, (c.h + 7) // 8 % 8)), 'every end within a block of 8, and of these within a superblock')
    # what the drivers read, what each picture is coded with, and CBR's buffer, counted by hand
    sets = dict(q=9, bps=30000, rc=2, buf=1000, init=500, at={2: dict(q=5, rc=0), 1: dict(bps=60000), 4: dict(rc=2, key=1)})
    expect(a.settings(sets) == 'q=9 bps=30000 rc=2 buf=1000 init=500 @1 bps=60000 @2 q=5 rc=0 @4 rc=2 key=1', 'the text: %s' % a.settings(sets))
    expect(a.modes(sets, 6) == [2, 2, 0, 0, 2, 2] and a.modes(dict(bps=9, at={3: dict(rc=3)}, **{'from': 2}), 5) == [0, 0, 1, 3, 3], 'the modes')
    for refs in (a.choices, b.choices):
        by = refs.over(dict(refs.DEFAULTS, **sets), 5)
        expect([x['q'] for x in by] == [9, 9, 5, 5, 5] and by[1]['bps'] == 60000 and 'at' not in by[0] and refs.forced(dict(refs.DEFAULTS, **dict(sets, force=3))) == {3, 4}, 'the settings of each picture')
    expect(a.without(sets, ('bps', 'rc')) == dict(q=9, buf=1000, init=500, at={1: {}, 2: dict(q=5), 4: dict(key=1)}), 'the settings but some')
    left = a.Buffer(sets, 2)                         # 15000 of 30000 bits, 1000 a picture
    expect(left.full == 15000 and not left.take(15000) and left.full == 1000 and left.take(1001) and left.full == 999, 'what a picture takes, and the channel brings')
    left.change(dict(bps=60000), 2)
    expect(left.full == 999 and not left.take(0) and left.full == 2999, 'another target: it holds what it held, and 2000 come')
    left.full = 59000
    expect(not left.take(0) and left.full == 60000, 'no more than its size')
    left.change(dict(buf=100, init=50), 2)
    expect(left.full == 6000, 'a smaller one')
    left.change({}, 0)
    left.change({}, 2)
    expect(left.full == 3000, 'entered again: as it starts')
    # the second controller, told of changes
    R = a.rates
    ctl = R.Vp8Controller(160, 96, 200000, 25, 1)
    ctl.off = 900000
    ctl.set_target(200000, 25, 1)
    expect(ctl.off == 900000, 'the same target')
    ctl.set_target(100000, 50, 1)
    expect(ctl.off == 200000 and ctl.bpt == 2000, 'two seconds of another: %d' % ctl.off)
    ctl.off = -10**9
    ctl.set_target(100000, 2, 1)
    expect(ctl.off == -600000, 'a debt, of twelve pictures: %d' % ctl.off)
    ctl.set_mode(R.CBR)
    ctl.set_buffer(1000, 250)
    expect((ctl.off, ctl.fullness()) == (0, 25000), 'as it starts, and another start')
    ctl.spend(R.INTER, 9, 20000)
    expect(ctl.fullness() == 55000, 'a picture of 20000, 50000 came')
    ctl.set_buffer(500, 500)
    expect(ctl.fullness() == 50000, 'a smaller one is full')
    ctl.set_target(20000, 2, 1)
    expect(ctl.fullness() == 10000, '...and with a lower target')
    # a case, and all of them
    a.WORK = at
    clips = [a.Own('a', 16, 16, 3, at={1: dict(q=3, refs=1)}), a.Own('b', 16, 16, 2)]
    v, said = a.Owns('m-1', clips), {clips[0]: dict(judged=5, gave=2, modes=2), clips[1]: dict(judged=1, scenes=1)}
    got = a.matrix_case(v, at, lambda c, wd: said[c])
    expect(got == (True, '5 pictures of 2 clips, 6 judged, 2 gave, 2 changes, 1 scenes'), 'what two clips had: %s' % (got,))
    expect(a.all_sizes([v], dict(judged=6, changes=2)) == ('matrix', 'matrix-all', 'MATCHED', '6 judged, 2 gave, 5 frames, 2 changes, 1 scenes'), 'enough: %s' % (a.all_sizes([v], {}),))
    expect(a.all_sizes([v], dict(judged=7, bare=1))[2:] == ('REGRESSED', '6 judged, and 7 are to be; 0 bare, and 1 are to be'), 'too few')
    said[clips[1]] = 'block 3'
    expect(a.matrix_case(v, at, lambda c, wd: said[c]) == '%s: block 3' % clips[1], 'a clip that is wrong')
    expect(a.all_sizes([v, a.Owns('m-2', clips)], {})[2] == 'REGRESSED', 'one that was not judged')


@case
def gate_vpx_clips(at):
    """the clips that VP8's and VP9's encoders are given are the same at every run (until 0.11.8 seven of 25 sources were not: what a run called wrong, the next one
    called right)"""
    a, b = load('conformance-vp8.py'), load('conformance-vp9.py')
    of = {c.source for g in (a, b) for v in g.owns() + g.sizes() + g.matrix() + (g.ahead() + g.exact() if g is b else g.long()) for c in v.clips if not c.source.startswith('rule=')} | {x[1] for g in (a, b) for x in g.RATES} | set(a.SOURCES.values())
    for text in of:
        for one in re.split(r'[;,]', re.sub(r'\\,|\([^()]*\)', '', text)):
            one = re.sub(r'^(\[\w+\])*', '', one)
            name = one.split('=')[0]
            expect(name not in ('life', 'cellauto') or 'seed=' in one, '%s draws' % one)
            expect(name != 'gradients' or all(x in one for x in (':seed=', ':c0=', ':c1=')), '%s draws' % one)
            expect(name != 'nullsrc' or 'nullsrc' in text and ',geq=' in text, '%s is what was in memory' % one)
    expect(len(of) > 20, 'of %d sources' % len(of))


@case
def gate_vpx_bar(at):
    """scripts/vpx-bd.py and the gates' section `bd`: what a point is, what is held to a pin, and when the bar is"""
    g = load('conformance-vp8.py')
    b = g.bd
    g.WORK = at
    expect(all(len(b.VPXENC[c]) == len(b.PINS[c]) == len(b.CLIPS) == 8 and all(len(x) == 4 for x in b.VPXENC[c].values()) for c in ('vp8', 'vp9')), 'eight clips, four points each')
    # a clip's points, `more` percent of the bits that vpxenc needs
    told = lambda more: {name: [(size * (100 + more.get(name, more.get('', 0))) / 100, db) for _, size, db in points] for name, points in b.VPXENC['vp8'].items()}
    pins, b.PINS = b.PINS, {'vp8': dict.fromkeys(b.CLIPS, -3.0)}
    right, what = b.held('vp8', told({'': -3}))
    expect(right and what.startswith('-3.00% bits against vpxenc: foreman -3.0, '), 'three percent fewer of all: %s' % what)
    for more, why in (({'': -3, 'cuts': -1}, 'cuts was -3.00%'), ({'': -3, 'fade': -5}, 'fade was -3.00%: better, so move the pin'), ({'': 1}, 'on average +1.00%, and +0% are the most'),
                      ({'': -6, 'square': 26}, 'square needs +26.0%, and +25% are the most')):
        b.PINS = {'vp8': dict.fromkeys(b.CLIPS, more[''])} if ' was ' not in why else b.PINS
        right, what = b.held('vp8', told(more))
        expect(not right and why in what, '%s: %s' % (why, what))
    b.PINS = {'vp8': dict.fromkeys(b.CLIPS, -3.0)}
    few = told({'': -3})
    few['cuts'] = few['cuts'][:3]
    expect(b.held('vp8', few) == (False, 'not all of them were measured') == b.held('vp8', {k: v for k, v in few.items() if k != 'cuts'}), 'a point that is missing')
    odd = told({'': -3})
    odd['cuts'][1] = odd['cuts'][0]
    expect('do not fall together' in b.held('vp8', odd)[1], 'two points that are one')
    near = told({'': -3})
    near['cuts'] = [(n, 36 + (db - 36) / 9) for n, db in near['cuts']]
    expect('share too little' in b.held('vp8', near)[1], 'curves of other qualities')
    # a case: one point, and of each clip's second vpxenc's too
    asked = []
    b.drishti = lambda *a: asked.append(a[:3] + a[4:]) or (1000, 40.0)
    b.vpxenc = lambda codec, name, rate, wd: asked.append('vpxenc') or b.VPXENC[codec][name][1][1:]
    cases = g.points('vp8')
    expect(len(cases) == 32 == g.CASES['bd'] - 1 and len({v.name for v in cases}) == 32, 'as many as there are to be')
    got = [g.bd_case(v, at) for v in cases]
    expect(all(x[0] is True for x in got) and asked.count('vpxenc') == 8, 'eight of vpxenc: %s' % got[:2])
    expect(asked[0] == ('vp8', 'foreman', b.VPXENC['vp8']['foreman'][0][0], g.PROG_ENC, ''), 'of the target, by the driver, as it is set: %s' % (asked[0],))
    asked.clear()
    g.bd_case(g.Point('vp9', 'foreman', 0), at, 'prog', at)
    expect(asked[0] == ('vp9', 'foreman', b.VPXENC['vp9']['foreman'][0][0], 'prog', 'look=8'), 'of VP9: %s' % (asked[0],))
    b.held = lambda codec, had: (had == {name: [(1000, 40.0)] * 4 for name in b.CLIPS}, codec)
    expect(g.bar('vp8', cases) == ('bd', 'bd-all', 'MATCHED', 'vp8'), 'all of them')
    os.remove(os.path.join(at, 'had-bd-fade-2'))
    expect(g.bar('vp8', cases)[2] == 'REGRESSED', 'one that was not measured')
    b.vpxenc = lambda codec, name, rate, wd: (b.VPXENC[codec][name][1][1] + 1, b.VPXENC[codec][name][1][2])
    expect('cannot judge: vpxenc makes' in g.bd_case(cases[1], at) and not os.path.exists(os.path.join(at, 'had-bd-fade-2')), 'another vpxenc')

    def gone(*a):
        raise b.Missing('no stream')
    b.drishti = gone
    expect(g.bd_case(cases[0], at) == 'skip: no stream', 'a stream that is not there')
    # the driver that a comparison by hand is made with (and scripts/vpx-bench.py's encoders): this build's, or none
    prog, real, writes = os.path.join(at, 'driver'), b.subprocess, {'x': 'new', 'code': 0}

    def compiler(how, **k):
        if writes['x']:
            with open(how[-1], 'w') as f:
                f.write(writes['x'])
        return types.SimpleNamespace(returncode=writes['code'], stdout='', stderr='')
    b.subprocess = types.SimpleNamespace(run=compiler)
    for what, code, fine in (('new', 0, True), ('', 0, False), ('new', 1, False)):
        with open(prog, 'w') as f:
            f.write('the last build')
        writes.update(x=what, code=code)
        try:
            b.built('vp8', prog)
            with open(prog) as f:
                expect(fine and f.read() == 'new', 'a driver of an older build')
        except SystemExit:
            expect(not fine, 'a build that is done')
    b.subprocess = real
    # the clips: another stream's pictures are none of them, and one that is not there says where it comes from
    b.H264 = b.H265 = at
    for name in ('foreman', 'horses', 'cuts'):
        try:
            b.footage(name)
            expect(False, 'a clip out of nothing')
        except b.Missing as x:
            expect('fetch them' in str(x), 'who fetches it')
    with zipfile.ZipFile(os.path.join(at, 'CI1_FT_B.zip'), 'w') as z:
        z.writestr('a.yuv', bytes(60 * 152064))
    try:
        b.footage('foreman')
        expect(False, 'black pictures for a clip')
    except ValueError as x:
        expect('is another clip' in str(x), 'another clip')
    b.PINS = pins


@case
def gate_vp9_rate(at):
    """conformance-vp9.py's `rate`, as gate_vp8_rate: with pictures ahead of their turn, which have indices and bits of their own, some left out, and
    pictures that are the last one again"""
    g = load('conformance-vp9.py')
    R, now = g.rates, {}
    g.WORK = at
    os.makedirs(os.path.join(at, 'enc', 'build'))

    class Stream:
        slots = [None] * 8
        refresh, w, h = 1, 8, 8

        def __init__(self, tables):
            self.n = -1

        def uncompressed_header(self, frame):
            self.n += 1
            self.q, self.frame_type = now['heads'][self.n]
    g.ref = types.SimpleNamespace(Tables=lambda: None, Stream=Stream, Bits=lambda b: b, Slot=lambda *a: a, KEY=0, chunks=lambda stream: [b''.join(c) + b'.' * (4 * (len(c) > 1)) for c in now['chunks']],
                                  superframe=lambda chunk: next(c for c in now['chunks'] if b''.join(c) + b'.' * (4 * (len(c) > 1)) == chunk))

    def settle(c, size):
        """what an encoder whose frames are of these sizes makes of the clip, a chunk of two frames having four bytes more"""
        s, lines = c.sets, []
        ctl = R.Vp9Controller(c.w, c.h, s['bps'], s.get('fpsn', 30), 1, left=c.frames if s.get('told') else 0, mode={1: R.VBR, 2: R.CBR, 3: R.CQ}[s.get('rc', 1)],
                              buf_ms=s.get('buf', 6000), init_ms=s.get('init', 4000), floor=60).as_encoder(0)
        now.clear()
        now.update(heads=[], chunks=[], qs=[])
        for k in range(c.frames):
            n, frames, had = s.get('ahead', 0), [], [0, -1]
            tag = bytes([k, 0])                      # (so that no two chunks are alike)
            if k < s.get('from', 0):                 # (before there is a target: at the encoder's index)
                now['heads'].append((s['q'], int(k > 0)))
                now['chunks'].append([tag + bytes(size(k, s['q'], 0) - 2)])
                now['qs'].append((s['q'], -1))
                ctl.count(R.INTER if k else R.KEY)
                continue
            left = min(n - 1, c.frames - 1 - k) if n and k and (k - 1) % n == 0 else 0
            if left > 0:
                ctl.every = left + 1
                q, bare, gave = ctl.picture(R.AHEAD, lambda at, empty: 8 * (not empty) * size(k, at, 1))
                lines += ['GAVE %d 1 %d %d' % (k, *x) for x in gave] + ['DROP %d' % k] * bare
                if not bare:
                    frames.append(tag + bytes(size(k, q, 1) - 2))
                    now['heads'].append((q, 1))
                    had[1] = q
            more = 4 * len(frames)
            q, bare, gave = ctl.picture(R.KEY if not k else R.INTER, lambda at, empty: 8 * (more + (1 if empty else size(k, at, 0))))
            lines += ['TRIAL %d %d %d' % (k, *ctl.trial)] * (k == s.get('from', 0)) + ['GAVE %d 0 %d %d' % (k, *x) for x in gave] + ['BARE %d' % k] * bare
            had[0] = q
            if not bare:
                now['heads'].append((q, int(k > 0)))
            frames.append(bytes([0x80 + k]) if bare else tag + bytes(size(k, q, 0) - 2))
            now['chunks'].append(frames)
            now['qs'].append(tuple(had))
        now.update(said='\n'.join(lines) + '\n', again=b'stream', choice=None)

    def driver(there, c, sets):
        now['listed'] = sets
        with open(os.path.join(there, 'build', 'vp9-enc.q'), 'rb') as f:
            now['q'] = list(f.read())
        if now['again'] is not None:
            with open(os.path.join(there, 'build', 'vp9-enc.ivf'), 'wb') as f:
                f.write(now['again'])
        return types.SimpleNamespace(returncode=now.get('ends', 0)), '', {}

    def weighed(c, sets, *rest):
        now['weighed'] = sets
        if now['choice']:
            raise g.choices.Wrong(now['choice'])
        return 7, []

    def coded(c, wd):
        with open(os.path.join(wd, 'enc', 'build', 'vp9-enc.ivf'), 'wb') as f:
            f.write(b'stream')
        return now.get('coded') or (b'stream', b'', b'', now['said'], {})
    g.coded, g.driver, g.weighed = coded, driver, weighed
    size = lambda k, q, ahead: 40 + (90000 if not k else 60000 if ahead else 20000) // (q + 20)
    vbr = g.Rate('vbr', 'a', 64, 64, 30, 5, dict(bps=90000, told=1, ahead=5))
    settle(vbr, size)
    sound = dict(now)
    got = g.rate_case(vbr, at)
    expect(got is not None and got[0] is True and '6 ahead of their turn' in got[1] and '7 blocks judged' in got[1], 'the sound one: %s' % (got,))
    expect(now['q'] == [x for k, (q, early) in enumerate(now['qs']) for x in (q, max(early, 0), 0, min(4, 29 - k) if early >= 0 else 0)] and now['weighed']['qs'] == now['qs'] and now['listed'] == dict(listed=1, decide=127, at={}), 'coded again at its indices, and its choices judged by them')

    def wrong(c, why, **k):
        now.clear()
        now.update(sound, **k)
        got = g.rate_case(c, at)
        expect(isinstance(got, str) and why in got, '%s: %s' % (why, got))
    heads, said, chunks, other = sound['heads'], sound['said'], sound['chunks'], 'the controller comes to something else'
    hidden = next(i for i, c in enumerate(chunks) if len(c) > 1)
    wrong(vbr, other, heads=heads[:9] + [(heads[9][0] + 1, 1)] + heads[10:])
    wrong(vbr, other, heads=heads[:hidden] + [(heads[hidden][0] + 1, 1)] + heads[hidden + 1:])      # (the one ahead of its turn)
    wrong(vbr, other, chunks=chunks[:hidden] + [[chunks[hidden][0] + bytes(300), chunks[hidden][1]]] + chunks[hidden + 1:])
    wrong(vbr, 'the trials are []', said='')
    wrong(vbr, other, said=said.replace('TRIAL 0 ', 'TRIAL 0 1'))
    wrong(vbr, other, said=said + 'GAVE 3 0 9 999\n')
    wrong(vbr, 'the trials are [(1, ', said=said.replace('TRIAL 0 ', 'TRIAL 1 '))
    wrong(g.Rate('late', 'a', 64, 64, 30, None, dict(vbr.sets, **{'from': 3})), 'attempts at [(1, 0)]', said=said.replace('TRIAL 0 ', 'TRIAL 3 ') + 'GAVE 1 0 9 999\n')
    wrong(vbr, 'another stream', again=b'strean')
    for k in (dict(again=None), dict(again=b'stream', ends=3)):   # (the first run's stream still lies there)
        wrong(vbr, 'the encoder ended with exit %d' % k.get('ends', 0), **k)
    wrong(vbr, 'block 3', choice='block 3')
    wrong(vbr, 'no clip', coded='no clip')
    wrong(g.Rate('tight', 'a', 64, 64, 30, 0.0001, vbr.sets), 'off the target')
    dry = g.Rate('dry', 'a', 64, 64, 30, None, dict(bps=20000, rc=2, buf=300, init=300, ahead=3))
    settle(dry, lambda k, q, ahead: (120 if k % 2 else 900) * (1 + ahead) + 20000 // (q + 20))
    got = g.rate_case(dry, at)
    had = json.load(open(os.path.join(at, 'had-dry')))
    expect(got[0] is True and had['bare'] and had['drops'] and had['hidden'] and 'listed' not in now, 'some again, some left out: %s, %s' % (got, had))
    was, sound = g.rates.replay, dict(now, said=re.sub('BARE.*\n', '', now['said']))
    g.rates.replay = lambda *a: None                 # (a controller that forgets its buffer, in the encoder and in the judge alike)
    sound['heads'] = [(9, int(k > 0)) for k in range(200)]
    sound['chunks'] = [[x + bytes(400) for x in c] for c in now['chunks']]
    wrong(dry, 'more than the buffer held')
    g.rates.replay = was
    # a target that comes later: until then each picture is at the encoder's index, and the source where that is 0
    for own in (77, 0):
        late = g.Rate('late', 'a', 64, 64, 30, None, dict(bps=90000, told=1, q=own, **{'from': 3}))
        settle(late, size)
        sound, same = dict(now), bytes(30)
        got = g.rate_case(late, at)
        expect(got[0] is True and now['qs'][:3] == [(own, -1)] * 3, 'the sound one that comes later: %s' % (got,))
        heads = sound['heads']
        wrong(late, 'picture 1 at [%d, -1] without a target, and not at [%d, -1]' % (own + 1, own), heads=heads[:1] + [(own + 1, 1)] + heads[2:])
        for k, x in ((1, 'picture 1 is not what it was, at index 0'), (4, None)):   # (the fifth has a target, and may lose something)
            now.clear()
            now.update(sound, coded=(b'stream', same, same[:k] + b'x' + same[k + 1:], sound['said'], {}))
            got = g.rate_case(late, at)
            expect(got == x if x and not own else got[0] is True, 'picture %d is another, index %d: %s' % (k, own, got))
    cases = [g.gate8.Whole('rate-model'), vbr, dry]
    expect(g.all_rates(cases)[2] == 'REGRESSED', 'no stream in the third mode')
    with open(os.path.join(at, 'had-tight'), 'w') as f:
        f.write('{"gave": 9, "bare": 3, "drops": 2, "hidden": 9, "scenes": 2, "nowhere": 1, "judged": 100, "modes": 8}')
    tight = g.Rate('tight', 'a', 64, 64, 30, None, {})
    expect(g.all_rates(cases + [tight])[2] == 'MATCHED', 'enough of everything: %s' % (g.all_rates(cases + [tight]),))
    os.remove(os.path.join(at, 'had-dry'))
    expect(g.all_rates(cases + [tight])[2] == 'REGRESSED', 'one that was not judged')
    expect(len(g.RATES) + 2 == g.CASES['rate'] and len({x[0] for x in g.RATES}) == len(g.RATES), 'as many as there are to be')
    rate_rest(g, at)


@case
def gate_vp9_enc(at):
    """conformance-vp9.py's `enc`: drishti's stream matches when its own decoder, libvpx, ffmpeg and, of a small one, the judge of its choices all
    hold with it; and what no clip had has not been judged"""
    g = load('conformance-vp9.py')
    g.WORK, g.PROG_ENC, g.vpx.TRACED, g.ref.SPEC = at, 'encoder', os.path.join(at, 'traced'), os.path.join(at, 'text')
    os.makedirs(g.vpx.TRACED)
    for name in (os.path.join(g.vpx.TRACED, 'vpxdec'), g.ref.SPEC):
        open(name, 'w').close()
    there = {'ffmpeg'}
    g.shutil = types.SimpleNamespace(which=lambda tool: tool if tool in there else None, rmtree=shutil.rmtree)
    g.ref.Tables = lambda: None
    pics = [b'abcdefg', b'ABCDEFG']   # 3x1: a row of three, and two of one
    sums = [hashlib.md5(x).hexdigest() for x in pics]
    now = {}

    def run(how, cwd=None, **k):
        if how[0] == 'ffmpeg':
            with open(how[-1], 'wb') as f:
                f.write(b'.' * now['source'])
            return types.SimpleNamespace(returncode=now['ffmpeg'], stdout='', stderr='')
        with open(os.path.join(cwd, 'build', 'vp9-enc.cfg')) as f:
            now['cfg'] = f.read()
        for name, data in (('.ivf', b'stream'), ('-recon.yuv', now['recon'])):
            with open(os.path.join(cwd, 'build', 'vp9-enc' + name), 'wb') as f:
                f.write(data)
        return types.SimpleNamespace(returncode=now['code'], stdout=now['says'], stderr='')
    g.subprocess = types.SimpleNamespace(run=run, DEVNULL=0)
    g.driven = lambda wd, stream: ((now['lines'], '', list(enumerate(now['decoded']))), None) if stream == b'stream' else (None, 'another stream')
    g.traced = lambda wd, stream: (now['libvpx'], now['exit'])
    g.by_ffmpeg = lambda stream: now['shown']

    def judge(stream, yuv, sets, recon, tables, told):
        now['asked'] = sets, recon
        if now['choice']:
            raise g.choices.Wrong(now['choice'])
        told += [(None, 9, True), (None, 9, False)]
        return 40

    def headers(stream, w, h, sets, tables):
        now['held'] = stream, w, h, sets
        if now['header']:
            raise g.choices.Wrong(now['header'])
        return now['frames']
    g.choices.judge, g.choices.headers, g.choices.kinds = judge, headers, lambda told: list(range(22))
    v = g.gate8.Owns('own-0', [g.Own('testsrc2=s=16x16', 3, 1, 2, q=7, decide=25, tiles=2)] * 3)
    says = 'SUMMARY frames=2 bytes=6 blocks=%s sse_y=1 sse_u=1 sse_v=1 largest=100 taken=%d\n'
    most = 33 * 4096 + 1000 + (1 << 20)

    def told(v=v, **k):
        now.clear()
        now.update(dict(source=14, ffmpeg=0, code=0, recon=b''.join(pics), decoded=sums, lines=['F', 'p'], libvpx=['F', 'p'], exit=0, shown=sums, choice=None, asked=None, header=None, frames=2,
                        says=says % (','.join(['40'] * 22), most)), **k)
        return g.case(v, 'enc')[2:]
    expect(told() == ('MATCHED', '3 clips, 120 blocks judged'), 'the sound one: %s' % (told(),))
    expect(now['cfg'] == 'w=3 h=1 frames=2 q=7 decide=25 tiles=2\n' and now['asked'] == (dict(q=7, decide=25, tiles=2), b''.join(pics)) and now['held'][1:3] == (3, 1), 'what is asked: %s' % now)
    expect(g.everything([v])[2] == 'REGRESSED', 'fewer blocks judged than there are to be')
    with open(os.path.join(at, 'had-own-0')) as f:
        had = json.load(f)
    expect(had == dict({str(k): 120 for k in range(22)}, judged=120, **{'judged %d' % k: 3 * k if k < 22 else 3 for k in range(23)}), 'what it had: %s' % had)
    least = dict({str(k): 100 for k in range(22)}, judged=3000, **{'judged %d' % k: 50 if 18 <= k < 22 else 20 if k == 22 else 5 for k in range(23)})
    for k in [None] + list(had):
        with open(os.path.join(at, 'had-own-0'), 'w') as f:
            json.dump(least if k is None else dict(least, **{k: least[k] - 1}), f)
        expect(g.everything([v])[2] == ('MATCHED' if k is None else 'REGRESSED'), 'too few of %s: %s' % (k, g.everything([v])))
    os.remove(os.path.join(at, 'had-own-0'))
    expect(g.everything([v])[2] == 'REGRESSED', 'a case that was not judged')
    for what, k in (('no clip', dict(ffmpeg=1)), ('a clip cut short', dict(source=13)), ('a driver that fails', dict(code=1)), ('another count of frames', dict(says=says.replace('frames=2', 'frames=1') % ('1', 1))),
                    ('nothing said', dict(says='')), ('too much memory', dict(says=says % ('1', most + 1))), ('a picture that is another one', dict(decoded=[sums[0], sums[0]])),
                    ('a picture less', dict(decoded=sums[:1])), ('a reconstruction less', dict(recon=pics[0], decoded=sums[:1], shown=sums[:1])), ('another line of libvpx', dict(libvpx=['F', 'q'])),
                    ('a line less', dict(libvpx=['F'])), ('libvpx refusing it', dict(exit=1)), ('ffmpeg with another picture', dict(shown=[sums[1], sums[0]])), ('ffmpeg with one less', dict(shown=sums[:1])),
                    ('a choice that is wrong', dict(choice='it chose badly')), ('a header that is wrong', dict(header='a setting is ignored')), ('frames that nobody asked for', dict(frames=3))):
        expect(told(**k)[0] == 'REGRESSED', '%s: %s' % (what, told(**k)))
    # at index 0 the pictures have to be the source's, which no decoder can say
    exact = g.gate8.Owns('own-2', [g.Own('testsrc2=s=16x16', 3, 1, 2, q=0)])
    expect(told(exact)[0] == 'REGRESSED' and 'picture 0 is not what it was' in told(exact)[1], 'something lost at index 0: %s' % (told(exact),))
    same = [b'.' * 7] * 2
    sound = dict(recon=b''.join(same), decoded=[hashlib.md5(x).hexdigest() for x in same], shown=[hashlib.md5(x).hexdigest() for x in same])
    expect(told(exact, **sound)[0] == 'MATCHED', 'nothing lost: %s' % (told(exact, **sound),))
    lost = [same[0], b'......,']
    expect('picture 1 is not what it was' in told(exact, recon=b''.join(lost), decoded=[hashlib.md5(x).hexdigest() for x in lost], shown=[hashlib.md5(x).hexdigest() for x in lost])[1], 'the last sample')
    # scenes that the encoder takes no notice of, and a lookahead that codes more or fewer pictures ahead of their turn than there are to be
    scenes, looks = (g.gate8.Owns(name, [g.Own('testsrc2=s=16x16', 3, 1, 2, q=7, **k)]) for name, k in (('own-4', {}), ('own-5', dict(look=3))))
    scenes.clips[0].cuts, looks.clips[0].early = True, 1
    expect('none of its scenes' in told(scenes)[1], 'no scene: %s' % (told(scenes),))
    g.choices.tried = lambda said, *k: ([1], [1])
    expect(told(scenes, says='SCENE 1 1 9 8 7 6\n' + says % (','.join(['40'] * 22), most))[0] == 'MATCHED', 'and one of them')
    for n in (1, 0, 2):
        g.choices.early = lambda k, frames: dict.fromkeys(range(n), 2)
        got = told(looks)
        expect(got[0] == 'MATCHED' if n == 1 else '%d frames ahead of their turn, and 1 are to be' % n in got[1], '%d ahead: %s' % (n, got))
    # a clip that is made by a rule, whatever its size, is judged
    ruled = g.gate8.Owns('moving-9', [g.Own('rule=4', 90, 90, 2, q=7)])
    expect(ruled.clips[0].judged(), 'which move')
    large = g.gate8.Owns('own-1', [g.Own('testsrc2=s=80x66', 80, 66, 1, q=7)])
    now.clear()
    expect(not large.clips[0].judged() and g.Own('x', 80, 65, 1).judged() and not g.Own('x', 80, 65, 1, decide=383).judged(), 'which are judged')
    expect(g.Own('x', 80, 10, 2).judged() and not g.Own('x', 80, 11, 2).judged() and g.Own('x', 80, 32, 2, keyint=1).judged() and g.Own('x', 80, 32, 2, decide=63).judged(),
           '...of inter frames fewer')
    there.clear()
    expect(told()[0] == 'SKIPPED', 'without ffmpeg')


@case
def gate_vp9_headers(at):
    """vp9_enc_ref.py's `headers`: a stream whose every frame says what was asked for passes, and one with any field otherwise does not"""
    g = load('refs/vp9_enc_ref.py')
    said = []

    class Stream:   # (what the frames say is `said`; the port reads them otherwise)
        def __init__(self, tables):
            self.slots = [None] * 8

        def uncompressed_header(self, bits):
            vars(self).update(said[bits])
    g.ref.Stream, g.ref.Bits, g.ref.Tables, g.ref.chunks, g.ref.superframe = Stream, lambda data: data, lambda: None, lambda stream: stream, lambda chunk: chunk
    chunks = []   # (the frames of each, where not every one is by itself)
    sets = dict(q=250, qstep=3, sharp=5, level=9, tiles=6, rows=1, decide=63)
    whole = dict(frame_type=0, show=1, profile=0, w=1000, h=17, render=[1000, 17], resilient=0, color_space=0, color_range=0, depth=8, ssx=1, ssy=1, refresh=255, refresh_context=1, parallel=0,
                 context=0, sharp=5, delta=0, q_delta=[0] * 3, segments=0, tile_rows=1, tile_cols=2, cols=125)   # (16 superblocks: four tiles)

    def right():
        """three frames as the settings want them: the index goes on by three, and begins again behind 255; at 0 there is no filter"""
        said[:] = [dict(whole, q=(250 + 3 * i) % 256, level=9 if i != 2 else 0 if (250 + 3 * i) % 256 == 0 else 9) for i in range(3)]
        return range(3)

    def told(**k):
        try:
            return g.headers(chunks or [[i] for i in range(len(said))], 1000, 17, dict(sets, **k), 'tables')
        except g.Wrong as x:
            return str(x)
    right()
    expect(said[2]['q'] == 0 and said[2]['level'] == 0 and told() == 3, 'the sound one: %s' % told())
    for i in range(3):
        for x in ('frame_type', 'show', 'profile', 'w', 'h', 'render', 'resilient', 'color_space', 'color_range', 'depth', 'ssx', 'ssy', 'refresh', 'refresh_context', 'parallel', 'context', 'sharp', 'delta',
                  'q', 'q_delta', 'segments', 'tile_rows', 'tile_cols', 'level'):
            right()
            was = said[i][x]
            said[i][x] = [1] + was[1:] if isinstance(was, list) else was ^ 1
            expect(str(told()).startswith('frame %d, its header: %s is ' % (i, x)), '%s of frame %d: %s' % (x, i, told()))
    right()
    for x, v in (('q', 249), ('qstep', 4), ('sharp', 0), ('level', 0), ('tiles', 1), ('rows', 2)):
        expect('its header' in str(told(**{x: v})), 'another %s' % x)
    expect(told(tiles=2) == 3 and told(tiles=3) == 3, 'as many tiles as there may be')
    expect(told(level=-1) == 3, "a level that is the encoder's")
    expect('level is 9 and not 46' in str(told(level=-1, decide=31)), 'and one that is three sixteenths of the index')
    for cols, n in ((8, 0), (56, 0), (57, 1), (64, 1), (120, 1), (121, 2), (512, 4), (513, 4), (8192, 6)):   # (6.2.14: 256 samples wide at least, 4096 at most)
        right()
        for f in said:
            f.update(cols=cols, tile_cols=n)
        expect(told() == 3, '%d columns of 8x8 in 2^%d tiles: %s' % (cols, n, told()))
    # inter frames: the slots that they refer to, golden and altref by turns, a new one every four frames; and key frames, by the count and asked for
    def inter(keys=(0,), n=11, refresh=((4, 5), (8, 3))):
        said[:] = [dict(whole, q=100, level=9, frame_type=int(i not in keys), refresh=255 if i in keys else dict(refresh).get(i, 1), intra_only=0, reset=0, bias=[0, 0, 0, 1], hp=1, filter=4,
                        index=[0, 2, 1] if 4 < i < 9 else [0, 1, 2]) for i in range(n)]

    def of(q=100, **k):
        return told(q=q, qstep=0, decide=127, **k)
    inter()
    expect(of() == 11, 'eleven frames, ten of them inter ones: %s' % of())
    expect('frame 1, its header: frame_type is 1 ' in str(told(q=100, qstep=0)), 'where none was asked for')
    for i in (1, 4, 6, 10):
        for x, v in (('frame_type', 0), ('refresh', 7), ('intra_only', 1), ('reset', 1), ('bias', [0] * 4), ('hp', 0), ('filter', 0), ('index', [0, 0, 0])):
            inter()
            said[i][x] = v
            expect(str(of()).startswith('frame %d, its header: %s is ' % (i, x)), '%s of frame %d: %s' % (x, i, of()))
    inter()
    for f in said:
        f.update(q=200, hp=0)
    expect(of(q=200) == 11, 'no eighths from 200 on')
    inter((0, 3, 6, 9), refresh=())
    for f in said:
        f['index'] = [0, 1, 2]
    expect(of(keyint=3) == 11 and 'frame_type' in str(of()) and 'frame_type' in str(of(keyint=4)), 'a key frame every three: %s' % of(keyint=3))
    inter((0, 9), refresh=((4, 5), (8, 3)))
    said[10]['index'] = [0, 1, 2]
    expect(of(force=9) == 11 and 'frame_type' in str(of(force=8)), 'one that was asked for: %s' % of(force=9))
    inter()
    expect('bias is ' in str(of(refs=2)), 'pairs of pictures where there are only two')
    for f in said:
        f['bias'] = [0] * 4
    expect(of(refs=2) == 11 and of(refs=1) == 11 and 'bias is ' in str(of(refs=3)), 'and none of them: %s' % of(refs=2))
    # six pictures, the fifth coded ahead of its turn, with the second: altref until it has been shown, and golden stays as long
    def hidden():
        inter(n=7, refresh=((1, 8), (5, 5)))
        chunks[:] = [[0], [1, 2], [3], [4], [5], [6]]
        said[1].update(show=0, q=140, index=[0, 1, 2])
        for i in range(2, 6):
            said[i]['index'] = [0, 1, 3]
        said[6]['index'] = [0, 2, 1]
    hidden()
    expect(of(ahead=4, aheadq=140) == 6, 'six pictures of seven frames: %s' % of(ahead=4, aheadq=140))
    expect('its chunks have ' in str(of(aheadq=140)) and 'its chunks have ' in str(of(ahead=4, aheadq=140, refs=2)) and 'its chunks have ' in str(of(ahead=3, aheadq=140)), 'where none was asked for')
    expect('q is 140 and not 100' in str(of(ahead=4)), 'at the quantizer of the others')
    for i, x, v in ((1, 'show', 1), (1, 'refresh', 1), (1, 'index', [0, 1, 3]), (2, 'index', [0, 1, 2]), (2, 'show', 0), (5, 'refresh', 1), (5, 'index', [0, 1, 2]), (6, 'index', [0, 1, 3])):
        hidden()
        said[i][x] = v
        expect(str(of(ahead=4, aheadq=140)).startswith('frame %d, its header: %s is ' % (i, x)), '%s of frame %d: %s' % (x, i, of(ahead=4, aheadq=140)))
    hidden()
    chunks[:] = [[0], [1], [2], [3], [4], [5, 6]]
    expect('its chunks have ' in str(of(ahead=4, aheadq=140)), 'a hidden frame in a chunk of its own')
    chunks[:] = []
    right()
    for f in said:
        f.update(cols=8192, tile_cols=4)
    expect(told(tiles=0) == 3, 'no fewer than there have to be')


@case
def gate_vp9_command(at):
    """conformance-vp9.py from the command line: a driver that did not build, a libvpx of another script, a part that is not all of it"""
    t = Tree(at, 'scripts')
    data = b'x'
    t.write('build/vpx-vectors/v', 'x')
    t.write('build/vpx-vectors/v.md5', 'y\n')
    t.write('tests/vp9/vectors.tsv', '# name\nv\t%s\t%s\t1\n' % (hashlib.sha256(data).hexdigest(), hashlib.sha256(b'y\n').hexdigest()))
    for n in range(16):
        t.write('tests/vp9/seeds/s%d.ivf' % n, '')
    g = load('conformance-vp9.py')
    g.WORK, g.SEEDS_AT, g.vpx.TRACED = t.path('build/work'), t.path('tests/vp9/seeds'), t.path('build/none')
    made_once(g, 'owns', 'sizes', 'ahead', 'exact', 'matrix')
    g.PROG, g.PROG_PLAIN, g.PROG_AGAIN, g.PROG_ENC = (t.path('build/' + x) for x in ('p', 'q', 'r', 's'))
    built = {'code': 0, 'writes': True}

    def run(how, **k):
        if built['writes']:
            open(how[-1], 'w').close()
        return types.SimpleNamespace(returncode=built['code'], stdout='', stderr='')
    g.subprocess = types.SimpleNamespace(run=run, DEVNULL=0)
    g.manifest = lambda: [types.SimpleNamespace(name='vp9%d-%d' % (2 * (n > 305), n), pictures=n) for n in range(314)]   # (8 of more than 8 bits)
    g.case = lambda v, sec: (sec, v.name, 'MATCHED', '')
    g.lib.run = lambda jobs, n: [f(*a) for f, a in jobs]
    had = []

    def variety(cases):
        had.append(len(cases))
        return cases[0].kind, cases[0].kind + '-all', g.case(types.SimpleNamespace(name='all'), 'variety')[2], ''
    g.variety = variety
    g.the_same = lambda ran: ('rewrite', 'rewrite-all', g.case(types.SimpleNamespace(name='all'), 'the same')[2], '')
    g.everything = lambda cases: ('enc', 'enc-all', g.case(types.SimpleNamespace(name='all'), 'everything')[2] if len(cases) == 65 else 'REGRESSED', '')
    g.all_rates = lambda cases: ('rate', 'rate-all', g.case(types.SimpleNamespace(name='all'), 'all rates')[2] if len(cases) == 20 else 'REGRESSED', '')
    g.gate8.all_sizes = lambda ran, least, work: ('matrix', 'matrix-all', g.case(types.SimpleNamespace(name='all'), 'all sizes')[2] if (len(ran), work) == (112, g.WORK) and least is g.MATRIX_LEAST else 'REGRESSED', '')
    g.gate8.bar = lambda codec, ran, work: ('bd', 'bd-all', g.case(types.SimpleNamespace(name='all'), 'bar')[2] if (codec, len(ran), work) == ('vp9', 32, g.WORK) else 'REGRESSED', '')

    def main(**env):
        old = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith('VP9_CONF_')}
        os.environ.update(env)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                return g.main()
        finally:
            for k in env:
                del os.environ[k]
            os.environ.update(old)
    os.makedirs(g.WORK)
    left = [g.gate8.Seeds('random', 0, 1), g.gate8.Seeds('large', 0, 1), g.owns()[0], g.Rate(*g.RATES[0]), g.matrix()[0], g.gate8.points('vp9')[0]]
    for v in left:
        with open(os.path.join(g.WORK, 'had-' + v.name), 'w') as f:
            f.write('{}')
    expect(main() == 0 and had == [40, 9], 'every case there is: %s, %s' % (main(), had))
    expect(not [x for x in os.listdir(g.WORK) if x.startswith('had-')], 'what the cases of another run had is still there')
    sound = g.case
    for sec in list(g.CASES) + ['variety', 'the same', 'everything', 'all rates', 'all sizes', 'bar']:
        g.case = lambda v, s, sec=sec: (s, v.name, 'REGRESSED' if s == sec else 'MATCHED', '')
        expect(main() == 1, 'a red one among %s' % sec)
        g.case = sound
    for sec, n in g.CASES.items():
        g.CASES[sec] = n + 1
        if sec not in ('random', 'large'):   # (these are made by the number)
            expect(main() == 1, 'a case of %s fewer than there are to be' % sec)
        g.CASES[sec] = n
    expect(main(VP9_CONF_SECTIONS='bolls') == 1, 'a section that there is not')
    expect(main(VP9_CONF_ONLY='nothing-has-this-name') != 0, 'no case at all')
    expect(main(VP9_CONF_ONLY='^vp90-1$') == 0, 'one alone')
    os.makedirs(g.vpx.TRACED)
    open(os.path.join(g.vpx.TRACED, 'vpxdec'), 'w').close()
    expect(main() == 1, 'a libvpx that nobody vouches for')
    with open(os.path.join(g.vpx.TRACED, 'made-by'), 'w') as f:
        f.write(g.vpx.recipe())
    expect(main() == 0, 'one that this script made')
    built['writes'] = False   # (the last build's program is still there)
    expect(main() == 1, 'a build that writes nothing')
    built.update(writes=True, code=1)
    expect(main() == 1, 'a build that fails')


@case
def gate_h265_decode(at):
    """conformance-h265.py: a stream matches by the MD5 of what the streaming decoder writes, and by nothing else. The random
    ones in another order: when it is HM's file."""
    g = load('conformance-h265.py')
    ref = g.load('h265_out_ref', 'scripts', 'refs', 'h265_out_ref.py')
    g.WORK, g.PROG_DECODE, g.HM_PLAIN, g.HM_KEPT = at, os.path.join(at, 'driver'), os.path.join(at, 'hm'), os.path.join(at, 'kept')
    md5 = hashlib.md5(b'pictures').hexdigest()

    def told(says='pictures', error=0, refusal='none', code=0, sec='decode', hm='pictures', hm_code=0, held=2, right=2, late='', twice='pictures', memory=900000, more=0, says_held=3):
        """held: how many pictures the driver holds to a hash when it is asked; right: how many HM does; late: what else it does then;
        twice: its pictures of the stream the second time, and memory and more: what it takes for one and for that; says_held: how many of the pictures it says were held to one"""
        asked = 'printf %s > build/h265-out2.yuv; n=0; e=%d\n[ -e build/h265-check ] && { n=%d; %s\n}\n' % (twice, error, held, late or ':')
        for name, body in ((g.PROG_DECODE, 'printf %s > build/h265-out.yuv\n%secho SUMMARY pictures=3 error=$e refusal=%s hashes=$n held=%d first=1 memory=%d more=%d\nexit %d' % (says, asked, refusal, says_held if right else 0, memory, more, code)),
                           (g.HM_PLAIN, '[ "$6" ] && printf %s > "$6"\necho "%s[MD5:12,34,56,(***ERROR***)]"\nexit %d' % (hm, '[MD5:12,34,56,(OK)]' * right, hm_code))):
            with open(name, 'w') as f:
                f.write('#!/bin/sh\n%s\n' % body)
            os.chmod(name, 0o755)
        g.hm_units, g.hm_kinds = lambda v, s: ([], None), lambda units: [('SPS', [('pic_width_in_luma_samples', 5, 64), ('pic_height_in_luma_samples', 5, 64)])]
        v = g.Orders(0) if sec == 'order' else g.Vector('v\t0\tv.bit\t%s\t9\t1' % md5)
        v.stream = lambda: (b'x', None)
        return g.case(v, sec)[2:]
    expect(told() == ('MATCHED', '3 pictures, the published MD5, 2 held to a hash, 220 bytes a sample'), 'the sound reading: %s' % (told(),))
    expect(told(held=0, right=0)[0] == 'MATCHED', 'a stream without hashes')
    for what, args, says in (
            ('a hash that is not checked', dict(held=1), '[1] checked, HM finds 2 right'), ('one too many', dict(held=3), '[3] checked'),
            ('other pictures the second time', dict(twice='others'), 'in memory full of garbage'), ('more memory for them', dict(more=8), '8 bytes more'),
            ('more than there may be', dict(memory=4000000), 'the most there may be'),
            ('a picture that says it was not checked', dict(says_held=2), '2 of 3 pictures say'),
            ('a picture that its hash says is another', dict(late='e=60'), "60, 'none'"), ('other pictures then', dict(late='printf other > build/h265-out.yuv'), 'with hashes'),
            ('another picture', dict(says='others'), 'published'),
            ('an error', dict(error=57), 'error 57'),
            ('a refusal', dict(error=7, refusal='bit-depth'), 'refusal bit-depth'),
            ('a driver that fails', dict(code=1), 'exit 1')):
        got = told(**args)
        expect(got[0] == 'REGRESSED' and says in got[1], '%s: %s' % (what, got))
    spec, tables, drawn = ref.data.SPEC, ref.pics.Tables, ref.drawn
    ref.data.SPEC, ref.pics.Tables, ref.drawn = __file__, lambda: None, lambda seed, tables: ([b'x'], [], {}, 0, (0, 0), set(), [], [[]] * (seed % 2))
    try:
        expect(told(sec='order') == ('MATCHED', '20 streams, 90 pictures'), 'random orders: %s' % (told(sec='order'),))
        lower = 'pictures$([ -e build/h265-highest ] && cat build/h265-highest)', 'pictures$([ $8 -ge 0 ] && echo $8)'
        expect(told(sec='order', says=lower[0], hm=lower[1])[0] == 'MATCHED', 'other pictures of a lower sub-layer, and HM has them')
        for what, args in (('a lower sub-layer that drishti ignores', dict(hm=lower[1])), ('one that HM would', dict(says=lower[0])),
                           ('another order', dict(hm='erutcip')), ('an error', dict(error=57)), ('an HM that dies', dict(hm_code=1))):
            expect(told(sec='order', **args)[0] == 'REGRESSED', what)
        # and they are 400 of their own, with all they had
        g.ORDERED = 5
        for what, make, had, verdict in (('400 streams', lambda seed: seed, lambda seed: {seed % 5}, 'MATCHED'),
                                         ('one stream 400 times', lambda seed: 7, lambda seed: {seed % 5}, 'REGRESSED'),
                                         ('streams that lack something', lambda seed: seed, lambda seed: {seed % 4}, 'REGRESSED')):
            ref.drawn = lambda seed, tables: ([b'%d' % make(seed)], [], {}, 0, (0, 0), had(seed), [], [])
            expect(g.order_case(g.randoms(g.Orders, 'order')[0])[2] == verdict, what)
    finally:
        ref.data.SPEC, ref.pics.Tables, ref.drawn = spec, tables, drawn


@case
def gate_h265_layers(at):
    """conformance-h265.py: a stream decoded up to a sub-layer below its highest matches when the file is HM's for the same choice
    and has fewer pictures than the whole: not when drishti passes the choice over, or both do, or the table is wrong. The
    table's streams give the section its cases."""
    g = load('conformance-h265.py')
    g.WORK, g.PROG_DECODE, g.HM_PLAIN = at, os.path.join(at, 'driver'), os.path.join(at, 'hm')
    unit = lambda t, tid: b'\0\0\1' + bytes([t << 1, tid + 1, 0x80])

    def told(asks='[ -e build/h265-highest ] && t=$(cat build/h265-highest)', hm='t=$8', error=0, layers=3, highest=1, tids=(0, 2, 1), code=0, held='$((t+1))', late=':', name_='v'):
        """held: how many pictures drishti says were held to a hash when it is asked to; late: what else it does then"""
        for name, body in ((g.PROG_DECODE, 't=2\ne=%d\n%s\nh=0\n[ -e build/h265-check ] && { h=%s; %s\n}\nprintf %%s$t p > build/h265-out.yuv\necho SUMMARY pictures=$((t+1)) error=$e refusal=none hashes=$h held=$h first=0 memory=1 more=0' % (error, asks, held, late)),
                           (g.HM_PLAIN, 't=2\n%s\nprintf %%s$t p > "$6"\nexit %d' % (hm, code))):
            with open(name, 'w') as f:
                f.write('#!/bin/sh\n%s\n' % body)
            os.chmod(name, 0o755)
        v = g.Lower(g.Vector('%s\t0\tv.bit\t0\t9\t%d' % (name_, layers)), highest)
        v.of.stream = lambda: (unit(33, 0) + b''.join(unit(1, t) for t in tids), None)
        return g.case(v, 'layers')[2:]
    expect(told() == ('MATCHED', '2 pictures of 3'), 'the sound reading: %s' % (told(),))
    expect(told(highest=0) == ('MATCHED', '1 pictures of 3'), 'the lowest')
    expect(told(held='0', name_=min(g.UNHASHED))[0] == 'MATCHED', 'a stream without hashes')
    for what, args, says in (
            ('drishti passes it over', dict(asks=':'), 'other pictures than HM'),
            ('both do', dict(asks=':', hm=':'), 'as many of all'),
            ('an error', dict(error=57), 'error 57'),
            ('an HM that dies', dict(code=1), 'HM stopped'),
            ('a picture without its hash', dict(held='1'), '1 of the pictures held'), ('a hash that is another picture\'s', dict(late='e=60'), '60, '),
            ('other pictures with the hashes', dict(late='t=0'), 'with hashes'),
            ('fewer sub-layers than the table has', dict(tids=(0, 1)), 'cannot judge'),
            ('the highest itself', dict(highest=2), 'cannot judge')):
        got = told(**args)
        expect(got[0] == 'REGRESSED' and says in got[1], '%s: %s' % (what, got))
    n = sum(v.layers - 1 for v in g.manifest() + [b for b in g.manifest(g.BEYOND, g.Beyond) if b.expect == 'decodes'])
    expect(n == g.CASES['layers'] == 42, 'the tables have %d lower choices' % n)


@case
def gate_h265_x265(at):
    """conformance-h265.py: an x265 stream matches when drishti's file is what three of the four others make of it, and up to a lower
    sub-layer what HM and libde265 both do: it says who is alone, and where nobody is most there is no verdict. A stream without
    what it is for, or none, is no pass. The cases have names of their own, and are as many as the section says."""
    g = load('conformance-h265.py')
    g.WORK, was = at, g.shutil.which
    unit = lambda t, tid: b'\0\0\1' + bytes([t << 1, tid + 1, 0x80])

    def told(has='amp=1', tids=(0,), votes='aaaa', low='aa', mine='a', mine_low='a', error=0, why=None, gone=None):
        def encoded(v, wd):
            with open(os.path.join(wd, 's.265'), 'wb') as f:
                f.write(unit(33, 0) + b''.join(unit(1, t) for t in tids))
            return why
        names = 'HM', 'libde265', 'ffmpeg', "x265's own"
        g.encoded, g.ff_units = encoded, lambda path: [('SPS', [(20, 'amp', 1, 1)])]
        g.readings = lambda v, wd, stream, highest: {n: None if x == '-' else x for n, x in zip(names, votes if highest is None else low)}
        g.decoded = lambda stream, wd, highest=None: (3 if highest is None else 1, mine if highest is None else mine_low, error, 'none', None)
        g.shutil.which = lambda tool: None if os.path.basename(tool) == gone else tool
        return g.case(g.Encoded(('v', 'test', '64x64', 3, 8, '', has)), 'x265')[2:]
    try:
        expect(told() == ('MATCHED', '3 pictures'), 'the sound reading: %s' % (told(),))
        expect(told(votes='abaa') == ('MATCHED', '3 pictures (libde265 makes others)'), 'one alone: %s' % (told(votes='abaa'),))
        expect(told(votes='aa-a')[0] == 'MATCHED', 'one that makes nothing')
        expect(told(has='!amp=0')[0] == told(has='')[0] == 'MATCHED', 'one without what it must not have')
        expect(told(tids=(0, 1, 2)) == ('MATCHED', '5 pictures, 2 choices of the sub-layer'), 'sub-layers: %s' % (told(tids=(0, 1, 2)),))
        for what, args, says in (
                ('other pictures', dict(mine='b'), 'other pictures than HM'), ('those of the one alone', dict(votes='abaa', mine='b'), 'than HM, ffmpeg'),
                ('an error', dict(error=57), 'error 57'), ('two against two', dict(votes='aabb'), 'cannot judge'), ('no two alike', dict(votes='abcd'), 'cannot judge'),
                ('nobody makes any', dict(votes='----'), 'cannot judge'), ('others of a sub-layer', dict(tids=(0, 1), mine_low='b'), 'up to sub-layer 0'),
                ('two who differ on a sub-layer', dict(tids=(0, 1), low='ab'), 'cannot judge'), ('a stream without its tool', dict(has='amp=0'), 'has no amp=0'),
                ('without its sub-layer', dict(has='tid:1'), 'has no tid:1'), ('one with what it must not have', dict(has='!amp=1'), 'has amp=1'), ('no stream', dict(why='x265 made no stream'), 'made no stream')):
            got = told(**args)
            expect(got[0] == 'REGRESSED' and says in got[1], '%s: %s' % (what, got))
        for tool in ('x265', 'ffmpeg', 'dec265', 'TAppDecoderStatic'):
            expect(told(gone=tool) == ('SKIPPED', 'no ' + tool), 'without ' + tool)
    finally:
        g.shutil.which = was
    rows = g.encodes()
    expect(len(rows) == len({r[0] for r in rows}) == g.CASES['x265'], 'the cases: %d' % len(rows))
    expect({r[5].split()[1] for r in rows if r[5].startswith('--preset')} == set(g.PRESETS) and all(r[4] in (8, 10) for r in rows), 'presets and depths')


@case
def gate_h265_damaged(at):
    """conformance-h265.py: what may become of a damaged stream, and what may not; a case is as many mutants as it says, and what
    became of them is what is written down, for every seed. Pictures are letters here, a byte each."""
    g = load('conformance-h265.py')

    def told(plain, held=None, hm=(b'abcd', 0, 0), ff=(b'abcd', False), de=b'abcd'):
        return g.damage(b'abcd', plain, held or plain, hm, ff, de, 1)
    for what, args, kind in (
            ('every picture', ((b'abcd', 0, 1),), 'right'), ('one that is not there', ((b'abd', 0, 1),), 'lost'),
            ('a wrong one, by its hash', ((b'abXd', 0, 1), (b'ab', 60, 1), (b'abXd', 1, 1)), 'hash'),
            ('or a hash that is broken', ((b'abcd', 0, 1), (b'ab', 1, 1)), 'hash'),
            ('a wrong one that HM makes too, and does not come out with the hashes asked', ((b'abXd', 0, 1), (b'abd', 0, 1), (b'abXd', 0, 0)), 'others'),
            ('a stop, and what the flush adds', ((b'abd', 57, 1), (b'ab', 60, 1), (b'abX', -6, 0), (b'ab', True)), 'stops'),
            ('a stop', ((b'abc', 57, 2), None, (b'abX', -6, 0), (b'ab', True)), 'stops'),
            ('a stop where all others go on', ((b'ab', 54, 2),), 'strict'),
            ('a loss that HM does not see', ((b'abd', 0, 1), (b'ab', 60, 1), (b'abd', 0, 0)), 'hash')):
        expect(told(*args) == (kind, None), '%s: %s' % (what, told(*args)))
    for what, args, says in (
            ('others come first', ((b'acb', 57, 2),), "nobody's first"), ('a picture of its own', ((b'abZ', 57, 3),), "nobody's first"),
            ('one of its own at the flush', ((b'abZ', 57, 2),), "nobody's in this order"), ('the last first there', ((b'adc', 57, 1),), "nobody's in this order"),
            ('one with the hashes asked', ((b'abcd', 0, 1), (b'abZ', 57, 2)), "not the seed's"),
            ('a wrong one with them, that HM makes too', ((b'abXd', 0, 1), None, (b'abXd', 0, 0)), "not the seed's"),
            ('one more with them', ((b'abc', 57, 1), (b'abcd', 57, 1)), 'add a picture'), ('another first one', ((b'abcd', 57, 2), (b'bcd', 57, 2)), 'change their order'),
            ('another error with them', ((b'abc', 57, 1), (b'ab', 54, 1)), 'but 54'),
            ('whole, to pictures of its own', ((b'abZd', 0, 1), (b'ab', 0, 1)), "nobody's in this order"),
            ('whole, to some of another\'s, a wrong one among them', ((b'aXd', 0, 1), (b'ad', 0, 1), (b'abXd', 0, 0)), 'whole, to pictures'),
            ('a hash that only HM finds wrong', ((b'abXd', 0, 1), (b'abd', 0, 1), (b'abXd', 1, 1)), 'drishti none'),
            ('one that HM finds right', ((b'abcd', 0, 1), (b'ab', 60, 1)), 'drishti does not'),
            ('another error for the asking', ((b'abcd', 0, 1), (b'ab', 57, 1)), 'error 57')):
        got = told(*args)
        expect(got[0] is None and says in got[1], '%s: %s' % (what, got))
    seeds = g.seeds()
    expect(len(seeds) == g.CASES['damaged'] and {s.name for s in seeds} == set(g.DAMAGE), 'the seeds: %d' % len(seeds))
    expect(all(sum(x[:6]) == g.MUTANTS for x in g.DAMAGE.values()), 'as many as there are mutants')
    a, b = [g.mutant(random.Random(k), [b'abcdefgh'] * 4) for k in (5, 5)], g.mutant(random.Random(6), [b'abcdefgh'] * 4)
    expect(a[0] == a[1] and a[0] != b, 'a mutant is the same every time')
    g.WORK, was = at, g.shutil.which
    v = seeds[0]
    clean, theirs = b'ab' * 8, {}
    g.others = lambda wd, path: ((theirs.get('HM', clean), 0, 0), (theirs.get('ffmpeg', clean), False), theirs.get('libde265', clean))
    each = lambda *became: hashlib.sha256(repr([x for x in became for _ in range(60 // len(became))]).encode()).hexdigest()[:12]
    all_right = each(('right', (2, 0, 1), (2, 0, 1)))
    g.shutil.which = lambda tool: tool
    try:
        for out, error, now, verdict, says in ((clean, 0, (60, 0, 0, 0, 0, 0, 0, all_right), 'MATCHED', '60 mutants: 60 right'), (clean, 0, (59, 1, 0, 0, 0, 0, 0, all_right), 'REGRESSED', 'not as it was'),
                                               (clean, 0, (60, 0, 0, 0, 0, 0, 0, each(('right', (2, 0, 1), (2, 0, 2)))), 'REGRESSED', 'not as it was'),
                                               (b'xy' * 8, 0, (0, 0, 0, 60, 0, 0, 0, all_right), 'REGRESSED', 'mutant 0'),
                                               (clean, 'HM', None, 'REGRESSED', 'cannot judge: HM'), (clean, 'ffmpeg', None, 'REGRESSED', 'cannot judge: ffmpeg'),
                                               (clean, 'libde265', None, 'REGRESSED', 'cannot judge: libde265')):
            runs = []
            theirs.clear()
            if error:
                theirs[error], error = b'', 0

            def decoded(b, wd, highest=None, checked=None):
                os.makedirs(os.path.join(wd, 'build'), exist_ok=True)
                runs.append(b)
                with open(os.path.join(wd, 'build', 'h265-out.yuv'), 'wb') as f:
                    f.write(clean if len(runs) == 1 else out)
                if checked is not None:
                    checked.append(v.pictures)
                g.SAID.update(first=1, memory=0, more=0)
                return v.pictures, 'm', error, 'none', None
            g.decoded, g.DAMAGE[v.name] = decoded, now
            got = g.case(v, 'damaged')[2:]
            expect(got[0] == verdict and says in got[1], 'a case: %s' % (got,))
            expect(verdict != 'MATCHED' or len(runs) == 121, 'how often drishti is asked: %d' % len(runs))
    finally:
        g.shutil.which = was


@case
def gate_h265_moves(at):
    """conformance-h265.py: a random stream of P and B slices matches when drishti's data, pictures and file are HM's, and HM's
    data and pictures are the port's: any of the five that is not is a regression; and the streams are different ones."""
    g = load('conformance-h265.py')
    ref = g.load('h265_inter_ref', 'scripts', 'refs', 'h265_inter_ref.py')
    g.WORK = at
    was = ref.data.SPEC, ref.work, ref.random_stream, ref.stream_of
    ref.data.SPEC, ref.work = __file__, lambda: (None, None, None, None)
    coder = types.SimpleNamespace(words=[1, 2], values=[3])
    states = [[b'%d%d' % (n, c) for c in range(3)] for n in range(3)]
    pic = types.SimpleNamespace(poc=4, seen={('merge', 1)}, shown={('strength', 1)})
    ref.random_stream = lambda seed, *a: ([b'%d' % seed], [(pic, [(0, coder)], states)], None, None)
    ref.stream_of = lambda units: units[0]
    sums = [(4, 0, 1, g.summed([1, 2]), g.summed([3]))]
    drawn = [(4, 1, [(4, n, ','.join(hashlib.md5(b).hexdigest() for b in state)) for n, state in enumerate(states)])]

    def told(data=None, sums=sums, pictures=None, drawn=drawn, file=(1, 'm', 0, 'none', None), hm=('m', None), v=g.Moves(0)):
        g.data_case = lambda v, a, b, wd: (data, 1, 3)
        g.hm_sums = lambda stream, path: (sums, None)
        g.pictures_case = lambda a, b, wd: (pictures, drawn)
        g.decoded, g.hm_file = lambda stream, wd: file, lambda stream, wd: hm
        return g.case(v, 'moves')[2:]
    try:
        expect(told() == ('MATCHED', '20 streams, 20 pictures, 60 words'), 'the sound reading: %s' % (told(),))
        for what, args, says in (
                ("drishti's data", dict(data='bins: word 1'), 'bins: word 1'),
                ("HM's data, the port's not", dict(sums=[sums[0][:4] + (g.summed([4]),)]), 'moves a block elsewhere'),
                ("drishti's pictures", dict(pictures='Y differ'), 'Y differ'),
                ("HM's pictures, the port's not", dict(drawn=[(4, 1, [(4, n, 'x,y,z') for n in range(3)])]), 'the pictures the port makes'),
                ('a picture less out', dict(file=(0, 'm', 0, 'none', None)), '0 pictures of 1'),
                ('an error', dict(file=(1, 'm', 59, 'none', None)), 'error 59'),
                ('another file', dict(hm=('n', None)), 'another file than HM'),
                ('an HM that dies', dict(hm=(None, 'HM stopped')), 'HM stopped')):
            got = told(**args)
            expect(got[0] == 'REGRESSED' and says in got[1], '%s: %s' % (what, got))
        counted = g.randoms(g.Moves, 'moves')[0]
        pic.seen |= {('told apart', w) for w in ref.WRONG} | {('sao', k) for k in range(99)}   # (and what I slices have as well)
        g.MOVED = 2 + len(ref.WRONG)
        expect(told(v=counted)[0] == 'MATCHED', '400 streams of their own: %s' % (told(v=counted),))
        for g.MOVED, what in ((1 + len(ref.WRONG), 'more'), (3 + len(ref.WRONG), 'less')):
            expect(told(v=counted)[0] == 'REGRESSED', 'streams with %s than they had pass' % what)
        g.MOVED = 2 + len(ref.WRONG)
        pic.seen = (pic.seen - {('told apart', ref.WRONG[3])}) | {('merge', 2)}
        got = told(v=counted)
        expect(got[0] == 'REGRESSED' and ref.WRONG[3] in got[1], 'no block that goes wrong by a rule: %s' % (got,))
        pic.seen = (pic.seen - {('merge', 2)}) | {('told apart', ref.WRONG[3])}
        ref.stream_of = lambda units: b'7'
        expect(told(v=counted)[0] == 'REGRESSED', 'one stream 400 times passes')
        g.data_case = lambda v, a, b, wd: ('skip: no HM', 0, 0)
        expect(g.case(g.Moves(0), 'moves')[2] == 'SKIPPED', 'without HM')
        ref.data.SPEC = os.path.join(at, 'none')
        expect(told()[0] == 'SKIPPED', 'without the standard')
    finally:
        ref.data.SPEC, ref.work, ref.random_stream, ref.stream_of = was


@case
def gate_h265_variety(at):
    """conformance-h265.py: random streams that are one stream, or that lack what they had, are no pass."""
    g = load('conformance-h265.py')
    ref = g.load('h265_data_ref', 'scripts', 'refs', 'h265_data_ref.py')
    spec, tables, stream = ref.SPEC, ref.Tables, ref.random_stream
    ref.SPEC, ref.Tables = __file__, lambda: None

    def told(make):
        ref.random_stream = lambda seed, tables: (b'%d' % make(seed), [], types.SimpleNamespace(seen={(make(seed), i) for i in range(9)}), None, None)
        return g.random_case(g.randoms(g.Seeds, 'random')[0])[2]
    try:
        g.THINGS = 3600
        expect(told(lambda seed: seed) == 'MATCHED', '400 streams of their own')
        expect(told(lambda seed: 7) == 'REGRESSED', 'one stream 400 times passes')
        for g.THINGS, what in ((3601, 'less'), (3599, 'more')):
            expect(told(lambda seed: seed) == 'REGRESSED', 'streams with %s than they had pass' % what)
    finally:
        ref.SPEC, ref.Tables, ref.random_stream = spec, tables, stream


@case
def gate_h265_seeds(at):
    """conformance-h265.py: the cases of each section of random streams judge 400 different seeds between them, and those are what
    its variety counts: cases that all have the same twenty are seen there. A run of what counts alone asks nothing of
    drishti, and is no pass; nor is a driver that changes the stream it was given."""
    g = load('conformance-h265.py')
    for kind, sec, size in ((g.Moves, 'moves', 20), (g.Orders, 'order', 20), (g.Seeds, 'random', 10), (g.Seeds, 'drawn', 10)):
        counted, *cases = g.randoms(kind, sec)
        expect(len(cases) == g.CASES[sec] - 1 == 400 // size and all(len(c.seeds) == size for c in cases), '%s: %d cases' % (sec, len(cases)))
        expect(sorted(s for c in cases for s in c.seeds) == list(range(1, 401)), sec + ': the seeds')
        expect(sorted(counted.seeds) == list(range(1, 401)), sec + ': what is counted')
        first = cases[0].seeds
        for c in cases:
            c.seeds = first
        expect(sorted(set(g.Variety(cases).seeds)) == sorted(first), sec + ': the same seeds in every case are counted as if they were more')
    g.WORK = at
    for body, sound in (('true', True), ('echo more >> build/h265-input.265', False), ('rm build/h265-input.265; echo x > build/h265-input.265', False)):
        with open(os.path.join(at, 'driver'), 'w') as f:
            f.write('#!/bin/sh\n%s\n' % body)
        os.chmod(os.path.join(at, 'driver'), 0o755)
        try:
            g.driven(os.path.join(at, 'driver'), b'stream', os.path.join(at, 'wd'))
            passed = True
        except ValueError:
            passed = False
        expect(passed == sound, 'a driver that does: ' + body)
    asked = []
    g.lib.run = lambda jobs, workers: asked.append(jobs) or []
    g.PROG = g.PROG_BINS = g.PROG_PICTURES = g.PROG_DECODE = os.path.join(at, 'built')
    g.HM = os.path.join(at, 'no-hm')
    g.subprocess = types.SimpleNamespace(run=lambda *a, **k: open(g.PROG, 'w').close() or types.SimpleNamespace(returncode=0, stdout='', stderr=''))
    os.environ['H265_CONF_ONLY'] = 'variety'
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = g.main()
    finally:
        del os.environ['H265_CONF_ONLY']
    expect(code == 1 and not asked and 'nothing of drishti' in out.getvalue(), 'a run of what counts alone: exit %s, %s' % (code, out.getvalue()))


@case
def gate_h265_kept(at):
    """conformance-h265.py: what HM said of a stream is kept by the stream and by the HM: another HM is asked again, and another
    stream has a place of its own."""
    g = load('conformance-h265.py')
    ref = g.load('h265_pic_ref', 'scripts', 'refs', 'h265_pic_ref.py')
    g.WORK, g.HM_KEPT, g.HM = at, os.path.join(at, 'kept'), os.path.join(at, 'hm')
    was, path = ref.hm_pictures, os.path.join(at, 's')
    open(path, 'w').close()
    try:
        for n in (5, 6):
            with open(g.HM, 'w') as f:
                f.write('#!/bin/sh\nprintf "0 0 2 1:%d 1:%d\\n" > "$HM_SUMS"\n' % (n, n))
            os.chmod(g.HM, 0o755)
            ref.hm_pictures = lambda hm, path: [(n, 0, state, ['a']) for state in range(3)]
            for stream in (b'x', b'y'):
                expect(g.hm_sums(stream, path)[0] == [(0, 0, 2, '1:%d' % n, '1:%d' % n)], 'the sums of the HM before')
                expect(g.hm_pictures(stream, path)[0][0][0] == n, 'the pictures of the HM before')
        kept = [x.rsplit('.', 1)[-1] for x in os.listdir(g.HM_KEPT) if '.' in x[1:]]
        expect(kept.count('sums') == 4 and len(kept) == 8, 'two streams read by two HMs, kept as: %s' % sorted(os.listdir(g.HM_KEPT)))
        # the gate's own hand in the file: one that writes otherwise is not given what this one kept
        t = Tree(os.path.join(at, 'other'), 'scripts/conformance-h265.py')
        t.edit('scripts/conformance-h265.py', "' % (poc, others, state", "' % (poc + 1, others, state")
        spec = importlib.util.spec_from_file_location('other_gate', t.path('scripts/conformance-h265.py'))
        o = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(o)
        o.HM_KEPT, o.HM = g.HM_KEPT, g.HM
        expect(o.hm_pictures(b'x', path)[0][0][0] == 7, 'another writer is given what the one before kept')
        expect(g.hm_pictures(b'x', path)[0][0][0] == 6, 'and the first what the other did')
        ref.hm_pictures = lambda hm, path: [(9, 0, state, ['a']) for state in range(3)]   # and the port that reads HM's lines
        expect(g.hm_pictures(b'x', path)[0][0][0] == 9, 'another reader is given what the one before kept')
    finally:
        ref.hm_pictures = was


@case
def gate_h265_one_reading(at):
    """conformance-h265.py: the sections of one stream, side by side on an empty cache, read it with HM once and whole; an
    HM that dies is a failure at once, and leaves nothing behind that a later run would take for a reading."""
    t = Tree(at, 'scripts/conformance-h265.py', 'scripts/conflib.py')
    hm = 'echo run >> %s; printf "e 3 16 0\\nh a 1 1\\n" > "$HM_BINS"; sleep 0.3; printf "h b 2 3\\n" > "$HM_BINS"'
    t.write('ref/hm/bin/TAppDecoderAnalyserStatic', '#!/bin/sh\n' + hm % t.path('asked') + '\n')
    os.chmod(t.path('ref/hm/bin/TAppDecoderAnalyserStatic'), 0o755)
    t.write('ask.py', '''
import importlib.util, os, sys, types
spec = importlib.util.spec_from_file_location('gate', 'scripts/conformance-h265.py')
g = sys.modules['gate'] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
os.makedirs(g.WORK, exist_ok=True)
print(getattr(g, sys.argv[1] if len(sys.argv) > 1 else 'hm_units')(types.SimpleNamespace(name='v'), b'x'))
''')
    ask = 'python3 -I ask.py'
    out = t.green('sh', '-c', '%s & %s & %s & wait' % (ask, ask, ask), timeout=60)
    expect(out.count("([[('a', 1, 1), ('b', 2, 3)]], None)") == 3, 'three asked, and got: ' + out)
    expect(t.read('asked') == 'run\n', 'HM ran %d times' % t.read('asked').count('run'))
    gate = t.read('scripts/conformance-h265.py')
    t.write('scripts/conformance-h265.py', gate.replace("line[0] == 'h'", "line[:3] == 'h b'"))
    out = t.green('sh', '-c', ask, timeout=60)
    expect("([[('b', 2, 3)]], None)" in out, 'another reader is given what the one before kept: ' + out)
    t.write('scripts/conformance-h265.py', gate)
    expect(t.green('sh', '-c', ask, timeout=60).count("('a', 1, 1)") == 1 and t.read('asked') == 'run\n' * 2, 'the first again: HM ran %d times' % t.read('asked').count('run'))
    t.write('ref/hm/bin/TAppDecoderStatic', '#!/bin/sh\necho run >> %s; sleep 0.3; echo POC\n' % t.path('logged'))   # (its log as well)
    os.chmod(t.path('ref/hm/bin/TAppDecoderStatic'), 0o755)
    out = t.green('sh', '-c', '%s & %s & %s & wait' % ((ask + ' hm_said',) * 3), timeout=60)
    expect(out.count("('POC\\n', None)") == 3 and t.read('logged') == 'run\n', 'three asked for the log, HM ran %d times, and got: %s' % (t.read('logged').count('run'), out))
    os.remove(t.path('build/h265-hm/' + next(x for x in os.listdir(t.path('build/h265-hm')) if x.endswith('.log.gz'))))
    t.write('ref/hm/bin/TAppDecoderAnalyserStatic', '#!/bin/sh\nprintf "e 3 16 0\\n" > "$HM_BINS"; kill -9 $$\n')
    out = t.green('sh', '-c', ask, timeout=60)   # (another HM, another key)
    expect('HM stopped with exit -9' in out, 'an HM that died: ' + out)
    left = [x for x in os.listdir(t.path('build/h265-hm')) if x != '.locks']
    expect(len(left) == 2 and all(x.endswith('.gz') for x in left), 'left: %s' % left)


@case
def held_or_not(at):
    """this program: a case that fails, breaks or ends the program did not hold, and the next one is run"""
    for e, holds in ((None, True), (AssertionError('x'), False), (ValueError('x'), False), (SystemExit(0), False)):
        def some(at, e=e):
            if e:
                raise e
        with contextlib.redirect_stdout(io.StringIO()) as out:
            got = held(some)
        expect(got == holds and ('FAILED' in out.getvalue()) != holds, '%r: %s, %s' % (e, got, out.getvalue()))


@case
def verdict_of_nothing(at):
    """conflib.py: a section short of its cases, a case twice, nothing judged and skips alone are no pass; a filtered run
    says what it was; a case that throws is a regression that names its stream."""
    load('conformance-h265.py')
    lib = sys.modules['conflib']

    def told(results, partial=None, allow=False):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            return lib.verdict('t', results, {'s': 2}, partial, allow), out.getvalue()
    a, b, skip = ('s', 'a', 'MATCHED', ''), ('s', 'b', 'MATCHED', ''), ('s', 'b', 'SKIPPED', '')
    expect(told([a, b])[0] == 0, 'the sound run')
    for what, results, want in (('a case lost', [a], 1), ('a case twice', [a, a], 1), ('nothing', [], 1), ('a skip', [a, skip], 2)):
        expect(told(results)[0] == want, '%s: exit %d' % (what, told(results)[0]))
    expect(told([a, skip], None, True)[0] == 0 and 'INCOMPLETE' in told([a, skip], None, True)[1], 'a skip accepted')
    expect(told([('s', 'a', 'SKIPPED', ''), skip], None, True)[0] == 2, 'skips alone, accepted')
    expect(told([a], 'ONLY=a')[0] == 0 and '(ONLY=a alone)' in told([a], 'ONLY=a')[1], 'a filtered run')
    expect(told([a], 'sections s')[0] == 1, 'a section that is named, short of a case')

    for e in (ValueError('x'), SystemExit('x')):   # (a port that finds no table in the standard's text ends the second way)
        def broken(v, sec):
            raise e
        lib._JOBS[:] = [(broken, (types.SimpleNamespace(name='AMP_A'), 'hm'))]
        r = lib._run(0)
        expect(r[2] == 'REGRESSED' and 'AMP_A hm' in r[1], 'a case that throws: %s' % (r,))


@case
def bench_vector_lost(at):
    """bench.py: a published vector drishti does not decode is a failure that names it, one another decoder refuses is
    left out and named with it, and a cache of fewer vectors than there are is no corpus (TIDY-13)."""
    vecs = ['/v/%03d.ivf' % k for k in range(242)]

    def told(lost, vecs=vecs):
        b = load('bench.py')
        b.time_decoders = lambda ivf, name, repeat: (
            {k: None if lost.get(name) == k else 1.0 for k in ('drishti', 'dav1d', 'aomdec')}, 2)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            used = b.bench_corpus(vecs)[0]
        return b.failures, out.getvalue(), used
    bad, out, used = told({})
    expect(not bad and used == 242 and 'not counted' not in out, 'the sound corpus: %s' % bad)
    bad, out, used = told({'007': 'drishti'})
    expect(len(bad) == 1 and '007: drishti did not decode it' in bad[0], 'drishti lost a vector: %s' % bad)
    bad, out, used = told({'007': 'dav1d'})
    expect(not bad and used == 241 and '007 (dav1d)' in out, 'dav1d refused one: %s, %s' % (bad, out))
    bad, out, used = told({}, vecs[:200])
    expect(len(bad) == 1 and '200 vectors' in bad[0], 'a cache of 200 vectors: %s' % bad)
    bad, out, used = told({}, [])
    expect(len(bad) == 2, 'an empty cache: %s' % bad)


@case
def bench_vpx_bar(at):
    """vpx-bench.py: the bar is each codec's over all its streams; a stream that drishti gives another number of pictures of, or does not
    decode, is no figure but an end; the least of the rounds counts (0.11.4)"""
    b = load('vpx-bench.py')
    b.ROOT = at
    os.makedirs(os.path.join(at, 'build'))
    with open(os.path.join(at, 'v'), 'wb') as f:
        f.write(b'data')
    v = types.SimpleNamespace(name='v', pictures=3, files=lambda: ((os.path.join(at, 'v'), []), None))
    gate = types.SimpleNamespace(ref=types.SimpleNamespace(ivf_frames=lambda d: [d], chunks=lambda d: [d], ivf=lambda c, w, h: b''.join(c)), ivf=lambda c: b'nine' + b''.join(c))
    seen, out = [], {'drishti': [(2.0, 0, 'pictures=3 \nSUMMARY ok'), (1.0, 0, 'pictures=3 \nSUMMARY ok')], 'vpxdec': [(1.5, 0, ''), (3.0, 0, '')], 'ffmpeg': [(5.0, 0, '')]}

    def one(codec, **k):
        left = {x: list(k.get(x, y)) for x, y in out.items()}

        def timed(cmd, cwd=None):
            who = 'drishti' if cmd[0] == b.PROG else os.path.basename(cmd[0])
            if who == 'drishti':
                with open(os.path.join(cwd, 'build', 'bench-input.ivf'), 'rb') as f:
                    seen.append(f.read())
            return left[who].pop(0)
        b.timed = timed
        try:
            return b.one(v, codec, gate, 'x/vpxdec')
        except SystemExit as e:
            return str(e)
    expect(one('vp8') == ('v', 4, 3, [1.0, 1.5, 5.0]) and seen[-1] == b'data', 'the sound run: %s' % (one('vp8'),))
    expect(one('vp9')[3] == [1.0, 1.5, 5.0] and seen[-1] == b'ninedata', 'and one of VP9')
    expect('drishti on v: exit 0' in one('vp8', drishti=[(1.0, 0, 'pictures=2 \nSUMMARY ok')]), 'a picture less')
    expect('exit 1' in one('vp8', drishti=[(1.0, 1, 'pictures=3 \nSUMMARY decode-error')]), 'a stream that it does not decode')
    expect('vpxdec on v' in one('vp8', vpxdec=[(1.0, 1, '')]), 'one that libvpx does not')
    v.files = lambda: (None, 'skip: no network')
    expect('no network' in one('vp8'), 'one that is not there')
    expect(not [x for x in os.listdir(os.path.join(at, 'build')) if x.startswith('bench-vpx.')], 'its work directories are gone')
    # the bar
    vpx = types.SimpleNamespace(PLAIN=at, current=lambda path: True)
    names = [n for n, _ in b.ROWS['vp8']]
    time = {'t': 1.4}
    b.load = lambda name, *path: vpx if name == 'vpx_ref' else types.SimpleNamespace(manifest=lambda: [types.SimpleNamespace(name=n) for n in names])
    b.one = lambda x, codec, g, dec: (x.name, 10, 1, [time['t'] * (2 if x.name == names[0] else 0.5), 1.0, 1.0])
    open(os.path.join(at, 'vpxdec'), 'w').close()

    def held(t):
        time['t'] = t
        with contextlib.redirect_stdout(io.StringIO()) as text:
            return b.codec_run('vp8'), text.getvalue()
    ok, text = held(1.7)     # (one of the four at 3.4, the others at 0.85: 1.49 all together)
    expect(ok and '1.49 times' in text and '3.40 at most (%s)' % names[0] in text, 'within the bar: %s' % text[-200:])
    expect(not held(1.75)[0], 'and past it')
    vpx.current = lambda path: False
    try:
        held(1.0)
        expect(False, 'a libvpx of another script')
    except SystemExit as e:
        expect('vpx_ref.py build' in str(e), 'which says what to do')


def held(c):
    modules = set(sys.modules)
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build'), prefix='tools-test.') as at:
        try:
            c(at)
            print('  %-28s ok' % c.__name__)
            return True
        except AssertionError as ex:
            print('  %-28s FAILED: %s' % (c.__name__, ex))
        except (Exception, SystemExit):   # noqa: BLE001 — a case that breaks, or ends the program, is a case that did not hold
            print('  %-28s FAILED:\n%s' % (c.__name__, traceback.format_exc()))
        finally:
            for name in set(sys.modules) - modules:   # (what a case put in place of a script's functions is not the next one's)
                if getattr(sys.modules[name], '__file__', None) and sys.modules[name].__file__.startswith(ROOT):
                    del sys.modules[name]
    return False


def main():
    only = re.compile(sys.argv[1] if len(sys.argv) > 1 else '')
    todo = [c for c in CASES if only.search(c.__name__)]
    if not todo:
        print('tools-test: no case matches %s' % only.pattern)
        return 1
    os.makedirs(os.path.join(ROOT, 'build'), exist_ok=True)
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build'), prefix='tools-test.') as plain:
        for tool in PLAIN:
            if shutil.which(tool):
                os.symlink(shutil.which(tool), os.path.join(plain, tool))
        os.environ['PATH'] = plain
        bad = sum(not held(c) for c in todo)
    print('tools-test: %d of %d cases held' % (len(todo) - bad, len(todo)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
