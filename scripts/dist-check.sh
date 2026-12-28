#!/usr/bin/env bash
# scripts/dist-check.sh — dist/drishti.cyr is the whole library, and is current (0.9.8; make dist-check and CI).
#
#  1. Every module of src/ is wired in src/main.cyr, which the suites compile, and in cyrius.cyml's [lib].modules, which
#     the bundle is made of, in the same order. A module in the first and not in the second is tested and not shipped.
#  2. dist/drishti.cyr is what `cyrius distlib` writes from src/ now, and defines every name it uses: of an undefined
#     one distlib only warns.
#
# Nothing is written. Exit 0 iff both hold.
set -euo pipefail
cd "$(dirname "$0")/.."
rc=0
wired=$(sed -n 's/^include "\(src\/.*\)"[[:space:]]*\(#.*\)\{0,1\}$/\1/p' src/main.cyr)
shipped=$(awk '/^\[/ { on = ($0 == "[lib]") } on' cyrius.cyml \
    | sed -n 's/^[[:space:]]*"\(src\/.*\)",\{0,1\}[[:space:]]*$/\1/p')
there=$(printf '%s\n' src/*.cyr | grep -vx src/main.cyr)
if [ -z "$wired" ] || [ "$wired" != "$shipped" ]; then
    echo "dist-check: src/main.cyr (<) and cyrius.cyml [lib].modules (>) do not list the modules in the same order:"
    diff <(echo "$wired") <(echo "$shipped") | grep '^[<>]' || true
    rc=1
fi
if [ "$(sort <<< "$wired")" != "$(sort <<< "$there")" ]; then
    echo "dist-check: src/main.cyr (<) does not include the modules src/ holds (>), each once:"
    diff <(sort <<< "$wired") <(sort <<< "$there") | grep '^[<>]' || true
    rc=1
fi
out=$(${CYRIUS:-cyrius} distlib --check 2>&1) || rc=1
echo "$out"
if grep -q 'still undefined' <<< "$out"; then
    echo "dist-check: dist/drishti.cyr uses names it does not define: a consumer cannot build with it"
    rc=1
fi
if ! grep -q 'current: dist/drishti.cyr' <<< "$out"; then
    echo "dist-check: distlib did not find dist/drishti.cyr current"
    rc=1
fi
[ $rc -ne 0 ] || echo "dist-check: ok ($(wc -l <<< "$wired") modules)"
exit $rc
