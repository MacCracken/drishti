# Cutting a release

What is done at the end of each release, in this order. The rules for what a release is stand in the
[roadmap](../development/roadmap.md) (§ *How releases are cut*); how a change is verified, in
[verification.md](verification.md). The user starts each release, pushes `main`, and pushes the tag when CI is green: the tag
starts the release workflow. A commit of a finished bite is local, and only where the user has allowed it for the arc.

1. **The outcome holds.** The roadmap's sentence for the release is true, and a gate says so.
2. **Planted faults.** Every small fault of the new code, one at a time; each that no suite notices is looked at, and noticed or
   shown to change nothing.
3. **A fresh review**, by somebody who has not seen the work, on a frozen copy (never in the live tree): wrong output, memory, the
   contract as the pages have it, faults the tests do not see, untrue sentences. What it finds is repaired before the next step.
4. **The long gates of the families that did not change**, side by side on a frozen copy, while the pages are written:
   `H264_CONF_MEMORY=all make conformance-h264` and `make conformance-h265` (20 minutes each), `make conformance` (45 minutes on all
   threads, 95 with five workers). Say in `state.md` in which files the final code differs from that copy.
5. **The version**, in all of these together: `VERSION`; `drishti_version()` in `src/drishti.cyr`; `tests/drishti.tcyr`; the `tag =`
   line of `docs/guides/getting-started.md`; the heading in `CHANGELOG.md`; README's *Status* line and *Gates*; the entry at the
   head of `state.md`; the roadmap's row and the arc table. Then `make dist`, always after the last edit of a source.
   `make version-check` holds most of them.
6. **The gates of the family that changed**, whole, on the final code; and its fuzzer for some 24,000 mutants with seeds of its own
   (`FUZZ_HARNESS=vp9 scripts/fuzz-campaign.sh 6 4000 SEED`).
7. **`make test`, then `make fuzz`**, a minute each, with nothing heavy beside them.
8. **What CI does**: every step of the `checks` job (`.github/workflows/ci.yml`) in a clean clone with no video tool in reach, for
   CI has none; and the changed suites for aarch64 (`cyrius build --aarch64 tests/X.tcyr OUT; qemu-aarch64 OUT`).
9. **The figures** go into README and `state.md` from the gates' own texts, after the gates have ended and never before.
   `grep -rn XX docs README.md` finds placeholders.
10. **Commit, `main` forward** (`git merge --ff-only`), and tell the user the two commands: the push, and behind a green CI the tag.
11. **Clean up** what the work left: its temporary trees, and nothing of any other project. `/tmp` is a memory disk that all of the
    user's projects share: work with `TMPDIR=$PWD/build/tmp`, and do not list, judge or remove what others have there.
