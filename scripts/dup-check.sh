#!/usr/bin/env bash
# scripts/dup-check.sh — a name defined twice in src/ (0.8.12). Cyrius resolves a duplicate fn or enum member to its
# LAST definition for every use, textually earlier ones included, and only warns (for enums, only when the values
# differ): a later edit to one copy silently changes the other module's arithmetic. Exit 0 iff every function and every
# enum member in src/*.cyr is defined once.
set -euo pipefail
cd "$(dirname "$0")/.."
fns=$(grep -hoE '^fn [a-z0-9_]+' src/*.cyr | sort | uniq -d || true)
# enum members, parsed by brace: a block runs from the text after `enum NAME {` to the first `}` (the same line for a
# one-line enum), comments stripped; each `;`-separated piece that starts NAME = is a member. (0.8.12's first form went
# by line and never saw a member on the header line: five one-line enums went unchecked, the fresh review's REV-ENC-1.)
enums=$(awk '
    function emit(body,   n, parts, i, m) {
        n = split(body, parts, ";")
        for (i = 1; i <= n; i++) {
            if (match(parts[i], /^[ \t]*[A-Z][A-Z0-9_]*[ \t]*=/)) {
                m = substr(parts[i], RSTART, RLENGTH); gsub(/[ \t=]/, "", m); print m
            }
        }
    }
    {
        line = $0; sub(/#.*/, "", line)
        if (!inb && line ~ /^enum [A-Za-z0-9_]+ *\{/) { inb = 1; body = ""; line = substr(line, index(line, "{") + 1) }
        if (inb) {
            e = index(line, "}")
            if (e > 0) { body = body ";" substr(line, 1, e - 1); inb = 0; emit(body) }
            else { body = body ";" line }
        }
    }' src/*.cyr | sort | uniq -d || true)
rc=0
if [ -n "$fns" ]; then echo "dup-check: functions defined twice:"; echo "$fns"; rc=1; fi
if [ -n "$enums" ]; then echo "dup-check: enum members defined twice:"; echo "$enums"; rc=1; fi
nfn=$(grep -hoE '^fn [a-z0-9_]+' src/*.cyr | wc -l)
[ $rc -eq 0 ] && echo "dup-check: ok ($nfn functions, every enum member once)"
exit $rc
