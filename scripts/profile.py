#!/usr/bin/env python3
"""scripts/profile.py — a sampling profiler for drishti's programs (0.8.12).

drishti's binaries carry no symbols and the machine may have no perf, so this samples the way perf would: it starts
the program as its own child, seizes it with ptrace, and every INTERVAL seconds interrupts it, reads its registers and
walks its frame-pointer chain (every Cyrius function opens with `push %rbp; mov %rsp, %rbp`, so [rbp] is the caller's
rbp and [rbp+8] its return address). Addresses are named from the symbol map the compiler writes under CYRIUS_SYMS.

  scripts/profile.py [--interval S] [--top N] [--cwd DIR] [--callers FN]... SYMS -- PROGRAM [ARGS...]

Build the program with its map first:   CYRIUS_SYMS=build/x.syms cyrius build programs/bench-decode.cyr build/x

Prints, over every sample: SELF (the function the program was in) and TOTAL (the function anywhere on the stack,
counted once a sample), each as a share of all samples; with --callers FN, who called FN in the samples it was in.
A function's first instruction (before its push) is charged to the function, its caller not yet on the chain; that
is one instruction in thousands. The program's own exit code is returned, or 1 for a program too short to be sampled.
"""
import bisect
import ctypes
import os
import signal
import subprocess
import sys
import time

PTRACE_GETREGS, PTRACE_CONT, PTRACE_DETACH = 12, 7, 17
PTRACE_SEIZE, PTRACE_INTERRUPT = 0x4206, 0x4207
REG_RBP, REG_RIP, REG_RSP = 4, 16, 19          # word offsets in struct user_regs_struct (x86_64)
MAX_DEPTH = 256

libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.restype = ctypes.c_long
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]


def ptrace(req, pid, addr=0, data=0):
    r = libc.ptrace(req, pid, ctypes.c_void_p(addr), ctypes.c_void_p(data))
    if r == -1:
        e = ctypes.get_errno()
        raise OSError(e, '%s (ptrace %#x)' % (os.strerror(e), req))
    return r


def load_syms(path):
    rows = []
    with open(path) as f:
        for line in f:
            p = line.split()
            if len(p) >= 2:
                rows.append((int(p[0], 16), p[1]))
    rows.sort()
    return [a for a, _ in rows], [n for _, n in rows]


def main(argv):
    interval, top, cwd, callers = 0.002, 40, None, []
    i = 0
    while i < len(argv) and argv[i] != '--' and argv[i].startswith('--'):
        if argv[i] == '--interval':
            interval = float(argv[i + 1]); i += 2
        elif argv[i] == '--top':
            top = int(argv[i + 1]); i += 2
        elif argv[i] == '--cwd':
            cwd = argv[i + 1]; i += 2
        elif argv[i] == '--callers':
            callers.append(argv[i + 1]); i += 2
        else:
            raise SystemExit('profile: unknown flag ' + argv[i])
    if i >= len(argv) or '--' not in argv[i:]:
        raise SystemExit(__doc__)
    syms = argv[i]
    cmd = argv[argv.index('--', i) + 1:]
    addrs, names = load_syms(syms)
    if not addrs:
        raise SystemExit('profile: empty symbol map ' + syms)

    def name(a):
        k = bisect.bisect_right(addrs, a) - 1
        return names[k] if k >= 0 else '?%x' % a

    proc = subprocess.Popen(cmd, cwd=cwd)
    pid = proc.pid
    ptrace(PTRACE_SEIZE, pid)
    mem = os.open('/proc/%d/mem' % pid, os.O_RDONLY)
    regs = (ctypes.c_ulonglong * 27)()
    self_n, total_n, caller_n = {}, {}, {c: {} for c in callers}
    samples = 0
    status = None
    t0 = time.monotonic()
    while True:
        time.sleep(interval)
        try:
            ptrace(PTRACE_INTERRUPT, pid)
        except OSError:
            pass
        # wait for our stop; pass on any signal the program receives meanwhile
        while True:
            _, st = os.waitpid(pid, 0)
            if os.WIFEXITED(st) or os.WIFSIGNALED(st):
                status = st
                break
            sig = os.WSTOPSIG(st)
            if (st >> 16) == 0x80:                                          # PTRACE_EVENT_STOP: our interrupt
                break
            ptrace(PTRACE_CONT, pid, 0, sig)                               # a real signal: deliver it
        if status is not None:
            break
        ptrace(PTRACE_GETREGS, pid, 0, ctypes.addressof(regs))
        rip, rbp = regs[REG_RIP], regs[REG_RBP]
        chain = [rip]
        for _ in range(MAX_DEPTH):
            if rbp == 0 or rbp & 7:
                break
            try:
                b = os.pread(mem, 16, rbp)
            except OSError:
                break
            if len(b) < 16:
                break
            nrbp = int.from_bytes(b[:8], 'little')
            ret = int.from_bytes(b[8:], 'little')
            if ret == 0:
                break
            chain.append(ret - 1)
            if nrbp <= rbp:
                break
            rbp = nrbp
        fns = [name(a) for a in chain]
        samples += 1
        self_n[fns[0]] = self_n.get(fns[0], 0) + 1
        for f in set(fns):
            total_n[f] = total_n.get(f, 0) + 1
        for c in callers:
            if c in fns:
                k = fns.index(c)
                up = fns[k + 1] if k + 1 < len(fns) else '(root)'
                caller_n[c][up] = caller_n[c].get(up, 0) + 1
        try:
            ptrace(PTRACE_CONT, pid)
        except OSError:
            pass
    os.close(mem)
    wall = time.monotonic() - t0
    rc = os.WEXITSTATUS(status) if os.WIFEXITED(status) else 128 + os.WTERMSIG(status)
    print('profile: %d samples over %.1f s, exit %d' % (samples, wall, rc))
    if samples == 0:
        return rc or 1   # (over before the first sample: nothing was measured)
    print('%-7s %-7s %s' % ('self%', 'total%', 'function (by self)'))
    for f, n in sorted(self_n.items(), key=lambda kv: -kv[1])[:top]:
        print('%6.2f  %6.2f  %s' % (100.0 * n / samples, 100.0 * total_n.get(f, 0) / samples, f))
    print('%-7s %-7s %s' % ('total%', 'self%', 'function (by total)'))
    for f, n in sorted(total_n.items(), key=lambda kv: -kv[1])[:top]:
        print('%6.2f  %6.2f  %s' % (100.0 * n / samples, 100.0 * self_n.get(f, 0) / samples, f))
    for c in callers:
        print('callers of %s (%% of all samples):' % c)
        for f, n in sorted(caller_n[c].items(), key=lambda kv: -kv[1])[:top]:
            print('  %6.2f  %s' % (100.0 * n / samples, f))
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
