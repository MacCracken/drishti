# Makefile for drishti
#
# Most commands delegate to the `cyrius` CLI, which reads cyrius.cyml.
# drishti is a pure-Cyrius CPU library — no C, no FFI, no libav* — so
# every target is host-runnable.
#
# Quick reference:
#   make test           — CPU-only tests (globs ALL tests/*.tcyr suites)
#   make test-av1       — one codec's suites and fuzz harnesses: -core -av1 -h264 -h265 -vp8 -vp9
#   make build          — build and run programs/smoke.cyr, a consumer of dist/drishti.cyr; no #inline dropped
#   make bench          — run tests/*.bcyr benchmarks
#   make bench-codecs   — drishti against dav1d, aomdec, aomenc and rav1e (docs/benchmarks.md)
#   make bench-h264     — drishti against ffmpeg, x264 and openh264 (docs/benchmarks.md)
#   make bench-h265     — drishti's H.265 decoder against libde265 and ffmpeg, and its bar (docs/benchmarks.md)
#   make bench-vpx      — drishti's VP8 and VP9 decoders against libvpx without SIMD and ffmpeg, and their bar (docs/benchmarks.md)
#   make bench-vpx-encode — what a picture costs their encoders, beside vpxenc without SIMD (docs/benchmarks.md)
#   make conformance-h264 — the H.264 gate: JVT vectors vs JM, other encoders' streams and drishti's own vs ffmpeg + openh264
#   make conformance-h265 — the H.265 gate: the 147 streams of HEVC_v1 vs HM and ffmpeg, and what else was made for it
#   make conformance-vp8 — the VP8 gate: libvpx's 62 streams, 2,000 drawn ones and drishti's own, vs libvpx and ffmpeg
#   make conformance-vp9 — the VP9 gate: every bool of libvpx's 314 streams, and of 2,000 drawn ones, vs libvpx
#   make fuzz           — run tests/*.fcyr mutation harnesses
#   make dist           — regenerate dist/drishti.cyr via `cyrius distlib`
#   make dist-check     — dist/drishti.cyr is current with src/ and whole (scripts/dist-check.sh; writes nothing)
#   make lint / fmt-check / vet  — quality gates (src, programs, every tests/ suite and harness)
#   make version-check  — VERSION / cyrius.cyml / CHANGELOG / drishti_version() agree
#   make tools-test     — the gates' own scripts, given the faults they guard against (no network, no vectors)
#   make programs       — every program and bench harness compiles, the gates' drivers among them
#   make test-all       — version-check + dist-check + dup-check + tools-test + build (dist consumer) + programs + tests + fuzz
#   make h264-spec-text — build/h264-spec's text of the H.264 standard, from its PDF (what the gate's ports read)
#   make clean          — delete what the targets above build and leave behind in build/; the caches stay
#   make distclean      — delete build/ whole: the caches too, and whatever else was put there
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
	@rm -f build/drishti-smoke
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

.PHONY: programs
# Every program and bench harness compiles. The gates' drivers call the library's internals, and CI has no vectors to run
# a gate on: without this a changed signature breaks one unseen (0.10.7).
programs: check-lib-wiring
	@mkdir -p build
	@fail=0; for f in programs/*.cyr tests/*.bcyr '-D H265_TRACE_BINS programs/h265-conformance.cyr' \
		'-D VBOOL_TRACE programs/vp8-conformance.cyr' '-D VBOOL_TRACE programs/vp9-conformance.cyr' \
		'-D VP9_AGAIN programs/vp9-rewrite.cyr'; do \
		out=$$($(CYRIUS) build $$f build/drishti-program 2>&1) || { echo "$$out"; echo "programs: $$f does not build"; fail=1; }; \
	done; [ $$fail -eq 0 ] && echo "programs: every one builds"

.PHONY: test
# Every tests/*.tcyr, each a standalone suite with its own main(), side by side (TEST_JOBS at a time, the CPU count by
# default); all of them run, whatever fails.
test: check-lib-wiring
	@scripts/test-codec.py --suites all

# One codec by itself, its suites and its fuzz harnesses: what CI runs as a job each (0.10.0). core is what no codec's name
# begins: the shared modules, and what drives several codecs.
.PHONY: test-core test-av1 test-h264 test-h265 test-vp8 test-vp9
test-core: check-lib-wiring
	@scripts/test-codec.py core
test-av1: check-lib-wiring
	@scripts/test-codec.py av1
test-h264: check-lib-wiring
	@scripts/test-codec.py h264
test-h265: check-lib-wiring
	@scripts/test-codec.py h265
test-vp8: check-lib-wiring
	@scripts/test-codec.py vp8
test-vp9: check-lib-wiring
	@scripts/test-codec.py vp9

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

.PHONY: bench-h265
bench-h265:
	@scripts/h265-bench.py

.PHONY: bench-vpx
# VP8's and VP9's part of docs/benchmarks.md: needs ffmpeg, libvpx (scripts/refs/vpx_ref.py build) and its streams, which make
# conformance-vp8 and -vp9 fetch; scripts/vpx-bench.py vp8 for one of them
bench-vpx:
	@scripts/vpx-bench.py

.PHONY: bench-vpx-encode
# what a picture costs both encoders, beside vpxenc: some three minutes; its clips are those of scripts/vpx-bd.py
bench-vpx-encode:
	@scripts/vpx-bench.py encode

.PHONY: fuzz
# .fcyr harnesses are plain exit-0 programs — run through `cyrius test`
# (project-local convention; `cyrius fuzz` looks in fuzz/).
fuzz: check-lib-wiring
	@scripts/test-codec.py --fuzz all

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

# The H.265 arc's gate (0.10.0): the 147 JCT-VC conformance streams of version 1 and the 170 of the later versions,
# 250 MB fetched into build/h265-vectors by their pinned sums, against HM, the reference decoder (scripts/refs/h265_hm.py build: half a minute, once), and ffmpeg.
# Same exit codes; H265_CONF_ONLY / _SECTIONS / _JOBS / _ALLOW_SKIP as documented in the script.
.PHONY: conformance-h265
conformance-h265:
	@scripts/conformance-h265.py

# VP8's gate (0.11.0): the 62 streams libvpx's own suite decodes, 4 MB fetched into build/vpx-vectors by their pinned sums, and 2,012
# drawn from the RFC's text (build/vpx-spec/rfc6386.txt), damaged and invalid ones, several in one file, and 92 clips that libvpx's
# encoder makes there, against libvpx (scripts/refs/vpx_ref.py build: a minute, once) and ffmpeg;
# and how many bits its encoder takes beside vpxenc's (0.11.8). Some five minutes. Same exit codes; VP8_CONF_ONLY / _SECTIONS / _JOBS / _ALLOW_SKIP as documented in the script.
.PHONY: conformance-vp8
conformance-vp8:
	@scripts/conformance-vp8.py

# VP9's gate (0.11.1): what is read of the 314 streams libvpx's own suite decodes, 31 MB fetched as VP8's are, of 2,000 drawn from the
# standard's text (build/vpx-spec/vp9-spec.txt), of damaged and invalid ones, of several in one file and of 133 clips that libvpx's
# encoder makes there, against libvpx's trace; the clips against ffmpeg too; and what libvpx makes of 949 of them once drishti's
# writers have written them again (0.11.6); and how many bits its encoder takes beside vpxenc's (0.11.8: the longest part by
# far). Some twenty minutes. Same exit codes;
# VP9_CONF_ONLY / _SECTIONS / _JOBS / _ALLOW_SKIP as documented in the script.
.PHONY: conformance-vp9
conformance-vp9:
	@scripts/conformance-vp9.py

.PHONY: h264-spec-text h265-spec-text
h264-spec-text:
	@scripts/h264-spec-text.py
h265-spec-text:
	@scripts/h265-spec-text.py

# What lint and fmt-check read: the library, the programs, and every suite, fuzz and bench harness in tests/
# (the .fcyr / .bcyr harnesses were outside both gates until 0.8.12, and three had drifted from cyrius fmt).
QUALITY_FILES = src/*.cyr programs/*.cyr tests/*.tcyr tests/*.fcyr tests/*.bcyr tests/*/*.cyr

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
	@./scripts/heads-check.py

.PHONY: dup-check
# a function, global or enum member defined twice in src/ (cyrius keeps the last definition, and warns at most): 0.8.12;
# and a module's head that does not name the modules it takes from: 0.11.10
dup-check:
	@./scripts/dup-check.sh
	@./scripts/heads-check.py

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

# dist/drishti.cyr must be what `make dist` would write from src/ now, hold every module src/main.cyr wires, and define
# every name it uses: non-zero, and nothing written, when it is stale or short. (test-all ran `dist` until 0.8.12, which
# rewrote a stale bundle instead of reporting it; distlib alone passes one that lacks a module, 0.9.8.)
.PHONY: dist-check
dist-check:
	@CYRIUS="$(CYRIUS)" scripts/dist-check.sh

.PHONY: version-check
version-check:
	@./scripts/version-check.sh

# the scripts that guard the rest must go red when they should (scripts/tools-test.py; seconds): 0.9.8
.PHONY: tools-test
tools-test:
	@./scripts/tools-test.py

.PHONY: test-all
test-all: version-check dist-check dup-check tools-test build programs test fuzz

# What the targets and the scripts make again: the programs, the work directories, the programs' fixed inputs and
# outputs. By name, so that the rest of build/ stays: the vectors (build/vectors, build/h264-vectors: 2.9 GB of
# downloads), the standards (build/h264-spec, build/spec-dl), what a fuzz campaign found (build/fuzz), measured points
# (build/departures), and what a reviewer keeps there. (`clean` deleted build/ whole until 0.9.8.)
BUILT = build/drishti-* build/tools-test.* build/bench build/h264-bench* build/h264-bd build/conformance build/oom \
        build/h264-conformance build/conformance-input.* build/conformance-out-*.yuv build/enc-input.* \
        build/enc-out.ivf build/hdr-rewrite-input.ivf build/hdr-rewrite.emit build/writer-*.ivf build/bench-input.* \
        build/bench-out.ivf build/h264-input.* build/h264-out.yuv build/h264-trace.txt build/h264-rewrite.bin \
        build/h264-enc.* build/h264-enc-recon.yuv build/h265-conformance build/h265-input.265 build/h265-trace.txt \
        build/h265-sums.txt build/h265-data.bin build/h265-pictures.txt build/h265-out.yuv build/h265-out2.yuv \
        build/h265-words build/h265-check build/h265-highest build/h265-again build/vp8-conformance build/vp8-input.ivf \
        build/vp8-out.yuv build/vp8-frames.txt build/vp8-bools.bin build/vp8-poison build/vp8-words build/vp8-again.ivf build/vp8-enc.* \
        build/vp8-enc-recon.yuv \
        build/vp9-conformance build/vp9-input.ivf build/vp9-frames.txt build/vp9-out.yuv build/vp9-out.txt \
        build/vp9-poison build/vp9-again.ivf build/vp9-enc.* build/vp9-enc-recon.yuv build/vpx-bd build/bench-vpx.*

.PHONY: clean
clean:
	rm -rf $(BUILT)

.PHONY: distclean
distclean:
	rm -rf build
