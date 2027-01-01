#!/usr/bin/env bash
# scripts/fuzz-campaign.sh WORKERS ITERATIONS [FIRST_SEED] — a long corpus-guided fuzzing campaign (0.8.5).
#
# FUZZ_HARNESS=av1 (the default) fuzzes the AV1 decoder, FUZZ_HARNESS=h264 the H.264 one (0.9.3), FUZZ_HARNESS=h265
# the H.265 one (0.10.5), FUZZ_HARNESS=vp8 the VP8 one (0.11.0), FUZZ_HARNESS=vp9 the VP9 one (0.11.1);
# FUZZ_HARNESS=vp8_enc and vp9_enc the two encoders (0.11.9), whose ITERATIONS are drawn configurations and not mutants.
# Builds tests/<harness>_corpus.fcyr (an encoder's: tests/<harness>.fcyr) once and runs WORKERS copies in parallel, each in its own directory under
# build/fuzz/ with a fuzz.cfg of "seed iterations 1": worker i fuzzes from seed FIRST_SEED + i. In save mode every
# mutant is written to the worker's fuzz-cur.ivf (.264, .265) before it is decoded, and one that fails an oracle to fuzz-bad.*,
# so whatever kills a worker (a crash, a SIGALRM hang) or trips an oracle is on disk. A worker that does not end
# cleanly keeps its directory and has its input copied to build/fuzz/found-<seed>.ivf. Exit 0 iff every one of the
# WORKERS ended cleanly, its ITERATIONS mutants decoded. `make fuzz` runs the same harness for a short fixed campaign;
# this is the long one.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
W=${1:-4} N=${2:-1000} S0=${3:-1}
for a in "$W" "$N" "$S0"; do
    case "$a" in '' | *[!0-9]* | 0) echo "fuzz-campaign: '$a' is not a count from 1 up"; exit 2 ;; esac
done
mkdir -p build/fuzz
H=${FUZZ_HARNESS:-av1}
SRC=${H}_corpus SAID='corpus fuzz' OF=mutants
case "$H" in
    av1 | vp8 | vp9) EXT=ivf ;; h264) EXT=264 ;; h265) EXT=265 ;;
    vp8_enc | vp9_enc) EXT=log SRC=$H SAID='encoder fuzz' OF=configurations ;;   # (no input: its log names the configuration)
    *) echo "fuzz-campaign: no harness $H"; exit 2 ;;
esac
export EXT SAID OF
rm -f build/fuzz/corpus-fuzz   # (a build that says it is done and writes nothing must not leave the last one's, another codec's perhaps)
cyrius build "tests/$SRC.fcyr" build/fuzz/corpus-fuzz > build/fuzz/build.log 2>&1 && [ -x build/fuzz/corpus-fuzz ] || {
    echo "fuzz-campaign: the harness did not build (build/fuzz/build.log)"; exit 2; }
work() {
    local s=$1 n=$2 d="build/fuzz/w$1" rc
    rm -rf "${d:?}"; mkdir -p "$d"
    ln -s "$ROOT/tests" "$d/tests"
    echo "$s $n 1" > "$d/fuzz.cfg"
    (cd "$d" && ../corpus-fuzz > log 2>&1); rc=$?
    if [ "$rc" -eq 0 ] && ! grep -q "$SAID: $n $OF" "$d/log"; then
        # (a harness that read no fuzz.cfg, or no seed, ends cleanly too: 0.9.8)
        echo "worker seed=$s: DID NOT FUZZ (its log names no $n $OF: $d/log)"
    elif [ "$rc" -eq 0 ] && ! grep -q FZBAD "$d/log"; then
        echo "worker seed=$s: ok ($(grep -o "$SAID: .*" "$d/log"))"; rm -rf "${d:?}"
    else
        local what="rc=$rc"; [ "$rc" -eq 142 ] && what="HANG (SIGALRM)"; [ "$rc" -eq 139 ] && what="CRASH (SIGSEGV)"
        if [ "$EXT" = log ]; then cp "$d/log" "build/fuzz/found-$s.log"
        elif [ -f "$d/fuzz-bad.$EXT" ]; then cp "$d/fuzz-bad.$EXT" "build/fuzz/found-$s.$EXT"
        else cp "$d/fuzz-cur.$EXT" "build/fuzz/found-$s.$EXT" 2>/dev/null; fi
        echo "worker seed=$s: FOUND $what $(grep -m3 FZBAD "$d/log" | tr '\n' ' ') -> build/fuzz/found-$s.$EXT"
    fi
}
export -f work; export ROOT
seq "$S0" $((S0 + W - 1)) | xargs -P "$W" -I{} bash -c "work {} $N" | tee build/fuzz/campaign.log
ENDED=$(grep -c '^worker seed=[0-9]*: ok' build/fuzz/campaign.log)
[ "$ENDED" -eq "$W" ] || { echo "fuzz-campaign: $ENDED of $W workers ended cleanly"; exit 1; }
