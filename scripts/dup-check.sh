#!/usr/bin/env bash
# scripts/dup-check.sh — a name defined twice in src/ (0.8.12). Cyrius resolves a duplicate fn or enum member to its
# LAST definition for every use, textually earlier ones included, and only warns (for enums, only when the values
# differ): a later edit to one copy silently changes the other module's arithmetic. Exit 0 iff every function and every
# enum member in src/*.cyr is defined once.
set -euo pipefail
cd "$(dirname "$0")/.."
fns=$(grep -hoE '^fn [a-z0-9_]+' src/*.cyr | sort | uniq -d || true)
enums=$(awk '/^enum [A-Za-z0-9_]+ *\{/ { inb = 1; next } inb && /^\}/ { inb = 0; next }
             inb { if (match($0, /^[ \t]*[A-Z][A-Z0-9_]*[ \t]*=/)) { s = substr($0, RSTART, RLENGTH); gsub(/[ \t=]/, "", s); print s } }' \
        src/*.cyr | sort | uniq -d || true)
rc=0
if [ -n "$fns" ]; then echo "dup-check: functions defined twice:"; echo "$fns"; rc=1; fi
if [ -n "$enums" ]; then echo "dup-check: enum members defined twice:"; echo "$enums"; rc=1; fi
[ $rc -eq 0 ] && echo "dup-check: ok ($(grep -hoE '^fn [a-z0-9_]+' src/*.cyr | wc -l) functions, every enum member once)"
exit $rc
