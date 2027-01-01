#!/usr/bin/env python3
"""scripts/heads-check.py [FAMILY...] — what a module's head says under "Depends on" is what it takes from (0.11.10; make dup-check).

A module has no include lines: its head is where a reader learns what it stands on, and src/main.cyr's order hangs by
that. Nobody notices a sentence that has grown old, for everything compiles: 26 of the 43 heads that are held here were
wrong, and one hid that its module took a function from a later one. So each function, global, constant and enum member
that a module uses is looked up where it is defined. The modules found have to be those that the sentence names
("src/x.cyr"), or those before it where it says "the whole of VP8 before it"; one that comes later has to be named.

Held are the shared modules and VP8's and VP9's. Of the other families (FAMILY: av1, h264, h265) most heads say less
than all, or nothing. Exit 0 iff no sentence is wrong."""
import os
import re
import sys

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
HELD = ['drishti', 'bits', 'nal', 'trace', 'ivf', 'frame', 'metric', 'rc', 'vpx', 'vp8', 'vp9']
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])\'|#[^\n]*|[A-Za-z_]\w*|[{};,]|[^\s"\'#A-Za-z_{};,]+')


def words(text):
    """Its tokens, without strings, characters, comments and attributes."""
    return [t for t in TOKEN.findall(text) if t[0] not in '"\'#']


def defined(tokens):
    """The names it defines: what stands behind fn, var, const, enum and struct outside every brace, and an enum's members."""
    names, depth, inside = set(), 0, False
    for i, t in enumerate(tokens):
        if t == '{':
            depth += 1
        elif t == '}':
            depth -= 1
        elif depth == 0 and t in ('fn', 'var', 'const', 'enum', 'struct'):
            names.add(tokens[i + 1])
            inside = t == 'enum'
        elif depth == 1 and inside and tokens[i - 1] in '{;,' and re.match(r'[A-Za-z_]', t):
            names.add(t)
    return names


def said(text):
    """What its head says under "Depends on", up to the end of the sentence; '' where it says nothing."""
    head = re.match(r'(?:#[^\n]*\n)*', text)[0]
    head = '\n'.join(re.sub(r'^#', '', x).strip() for x in head.split('\n'))
    m = re.search(r'Depends on\s(.*?)(?:\.\s|\n\n|\Z)', head, re.S)
    return ' '.join(m[1].split()) if m else ''


def main(families):
    modules = re.findall(r'^include "src/(\w+)\.cyr"', open('src/main.cyr', encoding='utf-8').read(), re.M)
    text = {m: open('src/%s.cyr' % m, encoding='utf-8').read() for m in modules}
    tokens = {m: words(text[m]) for m in modules}
    home = {n: m for m in modules for n in defined(tokens[m])}
    wrong = looked = 0
    for i, m in enumerate(modules):
        if m.split('_')[0] not in families:
            continue
        looked += 1
        uses = {}
        for t in tokens[m]:
            if home.get(t, m) != m:
                uses.setdefault(home[t], []).append(t)
        sentence = said(text[m])
        named = set(re.findall(r'src/(\w+)\.cyr', sentence))
        before = re.search(r'the whole of (\w+) before it', sentence)
        whole = {x for x in modules[:i] if before and x.split('_')[0] == before[1].lower().replace('.', '')}
        for x in sorted(set(uses) - named - whole, key=modules.index):
            later = ', a later module' if modules.index(x) > i else ''
            print('heads-check: src/%s.cyr takes %s from src/%s.cyr%s, and its head does not say so' % (m, uses[x][0], x, later))
            wrong += 1
        for x in sorted(named - set(uses)):
            print('heads-check: src/%s.cyr says that it depends on src/%s.cyr, and takes nothing from it' % (m, x))
            wrong += 1
    if not looked:
        print('heads-check: no module looked at')
        return 1
    if not wrong:
        print('heads-check: ok (%d modules take from those their heads name)' % looked)
    return wrong > 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:] or HELD))
