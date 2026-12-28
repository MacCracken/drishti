#!/usr/bin/env bash
# scripts/dup-check.sh — a name defined twice in src/ (0.8.12; module globals 0.9.8). Every module is one namespace in
# dist/drishti.cyr, whatever a file's `private` line says. Of two definitions of one name Cyrius takes the LAST for
# every use, textually earlier ones included, and only warns; of two globals, or a global and an enum member, that
# start with the same value it says nothing, and the two modules share one word. Exit 0 iff every function, global,
# constant, enum member, enum and struct in src/*.cyr has a name of its own: they are one list here.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -I - src/*.cyr <<'PY'
import re
import sys

# What is a string, a character or a comment is dropped, what is left read by brace: a definition starts a statement
# outside every brace, and an enum member is each `NAME =` inside an enum's. (By line, 0.8.12's first form never saw a
# member on the header line: five one-line enums went unchecked, the fresh review's REV-ENC-1.)
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])\'|#[^\n]*|[{};\n]|[^"\'#{};\n]+|.', re.S)
TOP = re.compile(r'\s*(?:(?:pub|public|private)\s+)*(fn|var|const|enum|struct)\s+(\w+)')
names, count, rc = {}, {}, 0
for path in sys.argv[1:]:
    with open(path, encoding='utf-8') as f:
        text = f.read()
    depth, inside, piece, line = 0, None, '', 1

    def end():
        """The piece read so far, a whole statement: outside every brace, or of an enum's body."""
        m = TOP.match(piece) if depth == 0 else re.match(r'\s*(\w+)\s*=', piece) if inside == 'enum' else None
        if m:
            kind, name = m.groups() if depth == 0 else ('enum member', m[1])
            names.setdefault(name, []).append('%s %s:%d' % (kind, path, line))
            count[kind] = count.get(kind, 0) + 1
        return m
    for t in TOKEN.findall(text):
        if t in '{};':
            m = end()
            if t == '{':
                inside = (m[1] if m else 'other') if depth == 0 else inside
                depth += 1
            elif t == '}':
                depth -= 1
            piece = ''
        elif t[0] not in '"\'#':
            piece += t
        line += t.count('\n')
    if depth != 0:
        print('dup-check: %s: its braces do not balance' % path)
        rc = 1
    # (a plain count by line must find no more than was read, or the reading above lost some)
    for kind in ('fn', 'var', 'enum'):
        there = len(re.findall(r'^%s ' % kind, text, re.M))
        read = sum(w.startswith('%s %s:' % (kind, path)) for at in names.values() for w in at)
        if there > read:
            print('dup-check: %s: read %d of its %d lines that start with %s' % (path, read, there, kind))
            rc = 1
twice = sorted(n for n, at in names.items() if len(at) > 1)
if twice:
    print('dup-check: names defined twice:')
    for n in twice:
        print('  %s: %s' % (n, ', '.join(names[n])))
    rc = 1
if not count.get('fn'):
    print('dup-check: no function read')
    rc = 1
if rc == 0:
    print('dup-check: ok (%d functions, %d globals, %d enum members: every name once)' % (
        count['fn'], count.get('var', 0) + count.get('const', 0), count.get('enum member', 0)))
sys.exit(rc)
PY
