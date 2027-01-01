#!/usr/bin/env python3
"""scripts/icount.py — run a program under a user-space instructions-retired counter (perf_event_open, so no perf
binary is needed; perf_event_paranoid <= 2), plus its rusage CPU time (0.8.12). Instructions retired do not depend on
the machine's load (CPU time on a shared machine varied up to 40% run to run), so they compare two builds of the same
program reliably: 0.8.12's optimization rounds and its report measure with this.

  scripts/icount.py CWD PROGRAM [OUT]  ->  prints "instr=<n> cycles=<n> cpu=<s> rc=<rc>"

The program runs in CWD with no arguments (drishti's benchmark programs read build/bench-input.* there); its stdout
and stderr go to OUT, or nowhere. Exit 0 iff the program's own exit was 0: a count of a run that failed measures
nothing. Linux on x86-64 (perf_event_open is syscall 298 there).
"""
import ctypes, os, struct, sys

libc = ctypes.CDLL(None, use_errno=True)
NR_PERF_EVENT_OPEN = 298

def attr(config):
    # struct perf_event_attr, size 112 (VER5): type, size, config, sample_period, sample_type, read_format, flags...
    flags = (1 << 0) | (1 << 1) | (1 << 5) | (1 << 6) | (1 << 12)   # disabled, inherit, excl kernel, excl hv, enable_on_exec
    b = struct.pack('IIQQQQQ', 0, 112, config, 0, 0, 0, flags)
    return ctypes.create_string_buffer(b + b'\0' * (112 - len(b)), 112)

def run(cwd, prog, out=None):
    """prog: a program without arguments, or a list of it and them"""
    argv = [prog] if isinstance(prog, str) else prog
    if out is not None:
        out = os.path.abspath(out)   # the child opens it after moving into cwd
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(w)
        os.read(r, 1)
        os.chdir(cwd)
        fd = os.open(out or os.devnull, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        os.dup2(fd, 1)
        os.dup2(fd, 2)
        try:
            os.execv(argv[0], argv)
        finally:
            os._exit(127)
    os.close(r)
    fds = []
    for cfg in (1, 0):   # instructions, cycles
        a = attr(cfg)
        fd = libc.syscall(NR_PERF_EVENT_OPEN, a, pid, -1, -1, 0)
        if fd < 0:
            raise OSError(ctypes.get_errno(), 'perf_event_open')
        fds.append(fd)
    os.write(w, b'x')
    os.close(w)
    _, st, ru = os.wait4(pid, 0)
    vals = [struct.unpack('Q', os.read(fd, 8))[0] for fd in fds]
    for fd in fds:
        os.close(fd)
    return vals[0], vals[1], ru.ru_utime + ru.ru_stime, os.waitstatus_to_exitcode(st)

if __name__ == '__main__':
    i, c, cpu, rc = run(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    print('instr=%d cycles=%d cpu=%.3f rc=%d' % (i, c, cpu, rc))
    sys.exit(1 if rc else 0)
