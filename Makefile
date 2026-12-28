# Makefile for drishti
#
# Most commands delegate to the `cyrius` CLI, which reads cyrius.cyml.
# drishti is a pure-Cyrius CPU library — no C, no FFI, no libav* — so
# every target is host-runnable.
#
# Quick reference:
#   make test           — CPU-only tests (globs ALL tests/*.tcyr suites)
#   make build          — build and run programs/smoke.cyr, a consumer of dist/drishti.cyr; no #inline dropped
#   make bench          — run tests/*.bcyr benchmarks
#   make bench-codecs   — drishti against dav1d, aomdec, aomenc and rav1e (docs/benchmarks.md)
#   make bench-h264     — drishti against ffmpeg, x264 and openh264 (docs/benchmarks.md)
#   make conformance-h264 — the H.264 gate: JVT vectors vs JM, other encoders' streams and drishti's own vs ffmpeg + openh264
#   make fuzz           — run tests/*.fcyr mutation harnesses
#   make dist           — regenerate dist/drishti.cyr via `cyrius distlib`
#   make dist-check     — dist/drishti.cyr is current with src/ (`cyrius distlib --check`; writes nothing)
#   make lint / fmt-check / vet  — quality gates (src, programs, every tests/ suite and harness)
#   make version-check  — VERSION / cyrius.cyml / CHANGELOG / drishti_version() agree
#   make test-all       — version-check + dist-check + dup-check + build (the dist consumer) + CPU tests + fuzz
#   make clean          — scrub build/
#
# Adapted from chitra's Makefile (the codec-lib convention repo).

CYRIUS ?= cyrius

# ---------------------------------------------------------------------------
# Lib-wiring guard — refuses to build if lib/ is a symlink to a cyrius
# checkout (causes cross-repo writes when an agent edits lib/*.cyr).
# lib/ must be a real directory populated by `cyrius deps`.
# ---------------------------------------------------------------------------
.PHONY: check-lib-wiring
check-lib-wiring:
	@if [ -L lib ]; then \
		echo "ERROR: lib/ is a symlink ($$(readlink lib))."; \
		echo "       drishti's lib/ must be a real directory populated by"; \
		echo "       'cyrius deps'. Fix: rm lib && mkdir lib && cyrius deps"; \
		exit 1; \
	fi

# ---------------------------------------------------------------------------
# Library gates
# ---------------------------------------------------------------------------

.PHONY: build
build: check-lib-wiring
	@mkdir -p build
	@# an #inline the compiler drops (a body past 64 tokens, an attribute not above its fn) is a call again and only a
	@# warning: the speed it was put there for is lost, so it fails the build
	@out=$$($(CYRIUS) build programs/smoke.cyr build/drishti-smoke 2>&1); st=$$?; echo "$$out"; [ $$st -eq 0 ] || exit 1; \
	if echo "$$out" | grep -qE '#inline (ignored|applies to a fn)'; then echo "build: #inline dropped (above)"; exit 1; fi
	@echo "smoke: $$(wc -c < build/drishti-smoke) bytes"
	@# RUN it — building alone never executed a single assertion, so the smoke
	@# program's stale version check rotted undetected from 0.7.1 to 0.7.125.
	@# It includes dist/drishti.cyr, as a consumer does: this is the gate that the
	@# bundle compiles and answers (dist-check, that it is current with src/).
	@./build/drishti-smoke || { echo "smoke: FAILED"; exit 1; }
	@echo "smoke: OK"

.PHONY: test
# Globs ALL tests/*.tcyr so codec-family suites (av1.tcyr, h264.tcyr, …)
# are picked up automatically as they land; each is a standalone suite
# with its own main(). Per-file loop so the first failing suite stops the
# run. (The aggregate `cyrius test`'s exit code is non-zero on a failed
# suite since 6.7.x, which CI's Test step relies on; it was 0 at 6.4.43.)
test: check-lib-wiring
	@for f in tests/*.tcyr; do $(CYRIUS) test "$$f" || exit 1; done

.PHONY: bench
bench: check-lib-wiring
	@for f in tests/*.bcyr; do $(CYRIUS) bench "$$f" || exit 1; done

.PHONY: bench-codecs
# drishti against dav1d and aomdec (decode) and aomenc and rav1e (encode), speed and compression: the figures in
# docs/benchmarks.md. About 4 minutes on 16 threads (22 at 0.8.11); needs those tools, SvtAv1EncApp, ffmpeg and the
# published vectors in build/vectors (make conformance fetches them).
bench-codecs:
	@scripts/bench.py

.PHONY: bench-h264
# the H.264 half of docs/benchmarks.md, three minutes: needs ffmpeg, x264, h264enc, h264dec and the JVT vectors in
# build/h264-vectors (make conformance-h264 fetches them); BENCH_ONLY=decode|encode|target for one part
bench-h264:
	@scripts/h264-bench.py

.PHONY: fuzz
# .fcyr harnesses are plain exit-0 programs — run them through
# `cyrius test` (project-local convention; `cyrius fuzz` looks in fuzz/).
fuzz: check-lib-wiring
	@for f in tests/*.fcyr; do $(CYRIUS) test "$$f" || exit 1; done

# Decode streams drishti did NOT produce and compare pixels against libaom's own
# decoder — the only gate here whose reference drishti cannot have colluded with.
# A case that did not run is not a pass: exit 0 = every case ran and matched,
# 1 = a regression, 2 = something was skipped (no libaom/ffmpeg/network).
# CONFORMANCE_ALLOW_SKIP=1 accepts a partial run on a machine without libaom.
.PHONY: conformance
conformance:
	@scripts/conformance.sh

# The H.264 arc's gate (0.9.0): the JVT conformance vectors (ITU-T H.264.1) against JM's reference YUV and JM's
# syntax traces; x264 and openh264 encodes against ffmpeg and openh264 (B pictures: a Vulkan decoder) where both
# agree; invalid streams against ffmpeg; drishti's own encoder decoded by both, its rate control, 96 geometries, its
# compression against openh264's. Same exit codes as
# `make conformance`; H264_CONF_ONLY / _SECTIONS / _JOBS / _ALLOW_SKIP as documented in the script.
.PHONY: conformance-h264
conformance-h264:
	@scripts/conformance-h264.py

# What lint and fmt-check read: the library, the programs, and every suite, fuzz and bench harness in tests/
# (the .fcyr / .bcyr harnesses were outside both gates until 0.8.12, and three had drifted from cyrius fmt).
QUALITY_FILES = src/*.cyr programs/*.cyr tests/*.tcyr tests/*.fcyr tests/*.bcyr

.PHONY: lint
lint:
	@fail=0; \
	for f in $(QUALITY_FILES); do \
		out=$$($(CYRIUS) lint $$f 2>&1); st=$$?; echo "$$out"; \
		[ $$st -eq 0 ] || { echo "lint: $$f exits $$st (it does not parse, so it was not linted)"; fail=1; }; \
		echo "$$out" | grep -qE '^\s*warn ' && fail=1; \
		echo "$$out" | grep -qE '^[1-9][0-9]* untracked deferrals' && fail=1; \
	done; \
	[ $$fail -eq 0 ] || { echo "lint: warnings present"; exit 1; }
	@./scripts/dup-check.sh

.PHONY: dup-check
# a function or enum member defined twice in src/ (cyrius keeps the last definition, warn-only): 0.8.12
dup-check:
	@./scripts/dup-check.sh

.PHONY: fmt-check
fmt-check:
	@# cyrius 6.x's `fmt <file> --check` reports formatting via the EXIT
	@# CODE only (0 = clean, non-zero = needs fmt). The file goes BEFORE
	@# the --check flag. It exits 0 on a file that does not parse: `make
	@# lint` is the parse gate (it fails on lint's exit status, 0.8.12).
	@fail=0; \
	for f in $(QUALITY_FILES); do \
		if ! $(CYRIUS) fmt $$f --check > /dev/null 2>&1; then \
			echo "needs fmt: $$f"; fail=1; \
		fi; \
	done; \
	[ $$fail -eq 0 ] || { echo "fmt: drift detected"; exit 1; }

.PHONY: vet
# the library's own include chain (0.8.12: programs/smoke.cyr now includes dist/drishti.cyr, which vet reads as an
# untrusted, non-source dependency; the modules src/main.cyr wires are what vet audits)
vet:
	$(CYRIUS) vet src/main.cyr

.PHONY: dist
dist:
	$(CYRIUS) distlib

# dist/drishti.cyr must be what `make dist` would write from src/ now: non-zero, and nothing written, when it is
# stale. (test-all ran `dist` until 0.8.12, which rewrote a stale bundle instead of reporting it.)
.PHONY: dist-check
dist-check:
	$(CYRIUS) distlib --check

.PHONY: version-check
version-check:
	@./scripts/version-check.sh

.PHONY: test-all
test-all: version-check dist-check dup-check build test fuzz

.PHONY: clean
clean:
	rm -rf build/
