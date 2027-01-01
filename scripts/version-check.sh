#!/usr/bin/env bash
# Verify version consistency across VERSION, cyrius.cyml, CHANGELOG.md, README.md, and that the workflows install the
# toolchain cyrius.cyml pins.
# `version = "${file:VERSION}"` in the manifest means VERSION is the single
# source of truth — the check below enforces that downstream references
# (CHANGELOG header, README's status heading) agree.
#
# Wired into `make test-all` so drift cannot escape CI.
# Adapted from chitra/scripts/version-check.sh.

set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"

FILE_VERSION=$(tr -d '[:space:]' < VERSION)
fail=0

# Allow the manifest to either inline the version or template it from VERSION.
# The manifest's `version = "${file:VERSION}"` form is valid — so we only
# diff when the manifest has a literal version string.
if grep -qE '^version = "[0-9]' cyrius.cyml; then
    MANIFEST_VERSION=$(grep -E '^version = "' cyrius.cyml | head -1 | sed -E 's/version = "([^"]*)"/\1/')
    if [ "$FILE_VERSION" != "$MANIFEST_VERSION" ]; then
        echo "  FAIL: VERSION ($FILE_VERSION) != cyrius.cyml ($MANIFEST_VERSION)"
        fail=1
    fi
fi

if ! grep -q "^## \[$FILE_VERSION\]" CHANGELOG.md; then
    echo "  FAIL: version $FILE_VERSION missing from CHANGELOG.md"
    fail=1
fi

# README's status heading, "## Status — X.Y.Z: ..." (until 0.9.8 a "Version:" line was looked for, which README did
# not have, and its absence passed)
README_VERSION=$(sed -n 's/^## Status — \([0-9][0-9.]*\).*/\1/p' README.md | head -1)
if [ "$README_VERSION" != "$FILE_VERSION" ]; then
    echo "  FAIL: README.md's status heading says '$README_VERSION', not $FILE_VERSION"
    fail=1
fi

# How many modules a family has, in README's table, and all of them, over state.md's list of them (0.10.7: one was a
# release behind, the other two)
for f in av1 h264 h265; do
    if ! grep -qF "$(ls src/"$f"_*.cyr | wc -l) × \`src/${f}_*.cyr\`" README.md; then
        echo "  FAIL: README.md's table does not say that there are $(ls src/"$f"_*.cyr | wc -l) src/${f}_*.cyr"
        fail=1
    fi
done
for f in vp8 vp9; do
    if ! grep -qF "$(ls src/"$f"*.cyr | wc -l) × \`src/${f}*.cyr\`" README.md; then
        echo "  FAIL: README.md's table does not say that there are $(ls src/"$f"*.cyr | wc -l) src/${f}*.cyr"
        fail=1
    fi
done
MODULES=$(sed -n '/^modules = \[/,/^\]/p' cyrius.cyml | grep -c '"src/')
if ! grep -qF "## Source ($MODULES \`[lib]\` modules" docs/development/state.md; then
    echo "  FAIL: docs/development/state.md's Source heading does not say $MODULES modules, as cyrius.cyml lists"
    fail=1
fi

# and the rows of that list stand in the manifest's order, as it says
listed() { sed -n "s/$1/\\1/p" "$2"; }
if [ "$(listed '^| `src\/\([a-z0-9_]*\)\.cyr`.*' docs/development/state.md)" != "$(listed '^ *"src\/\([a-z0-9_]*\)\.cyr".*' cyrius.cyml)" ]; then
    echo "  FAIL: docs/development/state.md's Source table is not in the order of cyrius.cyml's modules"
    fail=1
fi

# drishti_version() in src/drishti.cyr packs MAJOR*1000000 + MINOR*1000 + PATCH,
# each component 0..999 — keep it in lockstep with the VERSION file. (Widened at
# 0.8.0: the old MAJOR*10000 + MINOR*100 + PATCH overflowed once PATCH hit 100.)
# A component past 999 would overflow into its neighbour again, so refuse it.
if ! echo "$FILE_VERSION" | grep -qE '^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$'; then
    echo "  FAIL: VERSION ($FILE_VERSION) must be MAJOR.MINOR.PATCH with each component 0..999"
    echo "        (drishti_version() packs MAJOR*1000000 + MINOR*1000 + PATCH)"
    fail=1
fi
PACKED=$(echo "$FILE_VERSION" | awk -F. '{ print $1*1000000 + $2*1000 + $3 }')
# `|| true`: without it a failed grep trips `set -e` + pipefail and the script
# exits 1 with NO message, so the branch below could never say why.
CODE_PACKED=$(grep -A1 'fn drishti_version' src/drishti.cyr | grep -oE 'return [0-9]+' | awk '{print $2}' || true)
if [ -z "$CODE_PACKED" ]; then
    echo "  FAIL: could not read 'return N;' on the line after 'fn drishti_version' in src/drishti.cyr"
    fail=1
elif [ "$PACKED" != "$CODE_PACKED" ]; then
    echo "  FAIL: drishti_version() returns $CODE_PACKED but VERSION $FILE_VERSION packs to $PACKED"
    fail=1
fi

# The toolchain's installer comes from the tag cyrius.cyml pins, read there at run time: not from cyrius's main, which
# changes without a commit here (it had, 0.9.8), and with no version written in a workflow.
for f in .github/workflows/ci.yml .github/workflows/release.yml; do
    if ! grep -qF '/MacCracken/cyrius/$CYRIUS_VERSION/scripts/install.sh' "$f"; then
        echo "  FAIL: $f does not fetch the installer of the toolchain cyrius.cyml pins"
        fail=1
    fi
done
STRAY=$(grep -rnE 'MacCracken/cyrius/|CYRIUS_VERSION=' .github/workflows | grep -vF \
    -e '/MacCracken/cyrius/$CYRIUS_VERSION/' -e 'CYRIUS_VERSION="$(grep ' -e 'CYRIUS_VERSION="$CYRIUS_VERSION"' || true)
if [ -n "$STRAY" ]; then
    echo "  FAIL: a workflow takes the toolchain from elsewhere than the tag cyrius.cyml pins:"
    echo "$STRAY"
    fail=1
fi

if [ $fail -eq 0 ]; then
    echo "  OK: version $FILE_VERSION in VERSION, cyrius.cyml, CHANGELOG.md, README.md and drishti_version()"
fi

exit $fail
