# How drishti verifies a spec transcription

A how-to for the loop used on every AV1 bite from 0.7.57 onward and on every one of the
families behind it (H.264's 0.9.x, H.265's 0.10.x, VP8's and VP9's 0.11.x). It is not
ceremony: each step below exists because skipping it shipped a real defect that the step
then caught. The failures are named so you can judge the technique
rather than take it on faith. Most examples are AV1's, where the loop was learned.

The core problem: **a codec is a transcription, and a transcription can be
self-consistently wrong.** Tests written from the same understanding as the code agree
with the code and prove nothing. Everything here is an attack on that.

## The loop

1. **Derive from the spec, citing the section.** Fetch the actual spec text (AV1:
   `AOMediaCodec/av1-spec`, raw.githubusercontent; H.264: the ITU's PDF, which
   `make h264-spec-text` turns into the text the ports read; H.265: the same,
   `make h265-spec-text`; VP8: RFC 6386, which
   `scripts/refs/vp8_ref.py` reads; VP9: the standard's PDF, whose words
   `scripts/refs/vp9_ref.py text` takes out), quote it in a comment, cross-check against ≥2 implementations
   (dav1d and libaom; JM, ffmpeg, openh264 and x264; HM, which
   `scripts/refs/h265_hm.py build` makes, ffmpeg and libde265; libvpx, which
   `scripts/refs/vpx_ref.py build` makes, and ffmpeg). Never port from one.
   Record the citation in [`docs/sources.md`](../sources.md).
2. **Write a spec-literal reference port** in `scripts/refs/` — transcribed from the
   spec *text*, never from the Cyrius. Generate the known answers from it. This is what
   makes the expected values an independent oracle instead of a restatement of the code.
   See [`scripts/refs/README.md`](../../scripts/refs/README.md).
3. **Implement**, family-prefixed, in a flat module.
4. **Mutation-verify every test.** Break the code on purpose; confirm the suite goes red;
   restore and confirm green + byte-identical. **A test you have not seen fail is not
   evidence.** This is the step that pays: it has caught more than the reviews.
5. **Adversarial review** (a `Workflow` with refute-by-default verifiers).
6. **Gate**: `make dist` first (`make build` compiles and runs the bundle), then `make test-all` (version-check,
   dist-check, dup-check, tools-test, build, programs, test, fuzz) and `make lint fmt-check vet`; and, for what touches a decoder
   or an encoder, `make conformance`, `make conformance-h264`, `make conformance-h265`, `make conformance-vp8` or
   `make conformance-vp9`, whose judges are other people's decoders. Report per-gate exit codes, never collapse to "green" while any is red.

```sh
python3 scripts/refs/nbctx_ref.py        # regenerate a port's known answers
```

## The failure modes, and what each costs

Each of these shipped green. Each is now a standing check.

### Circular tests — the fill and the check share an accessor

If `*_fill()` writes a table through the same accessor the test reads it back through, a
base/stride error **cancels out exactly**. At 0.7.73 two shipping-breaking CDF stride
bugs passed the entire 24k-assertion suite.

> **Do:** pin **absolute** offsets in a layout test derived from the documented layout,
> not from the accessor. Assert `accessor(cc, ROW_COUNT) - cc == <next group's base>` —
> that pins base *and* stride *and* row count in one line — and pin the last group's end
> to `*_SIZE`, so a field added later cannot silently overflow the alloc. Assert the
> trailing count/terminator slots too: those are exactly where an overlapping row's
> damage lands.

### Aliased fixtures — two things that always hold the same value

If two independent fields, planes, or arguments never differ in a fixture, **confusing
them is invisible**. This has bitten three times:

| Bite | Aliased | Survived |
|---|---|---|
| 0.7.76 | a `ref_count_ctx(a, b)` pair, where the histogram is symmetric | swapping the pair (inverts ctx 0↔2) passed the whole suite |
| 0.7.77 | `CompGroupIdxs` == `CompoundIdxs` in every fixture | reading the wrong plane, in both readers *and* the writer |
| 0.7.79 | a uniform, **square** fixture (`w4 == h4`) | the top-right probe's `w4`/`h4` swap; the 112 clamp; the 8×8 step |

> **Do:** give independent things **different** values, and **poison** the one a function
> must not read (`1 - v`, `3 - v`). Use a **non-square** block. Cover the boundary
> constant itself — `ref1 == INTRA_FRAME` was the sole input separating `>` from `>=`,
> never exercised, and live (5.11.28 sets exactly that).

### Digest blindness — an exhaustive sum is not exhaustive proof

A sum (and often the per-value histogram) over a **symmetric** sweep is **invariant**
under the very permutation you are trying to catch. Enumerating 26,244 combinations did
not catch a swapped pair, because the distribution was symmetric.

> **Do:** treat digests as a distribution check, not a correctness check. Assert
> **direction** explicitly — drive each context to both its low and high value. The
> poisoned known answers carry the weight; the digest catches what they miss.

### Self-round-trips cannot catch a shared bug

`encode → decode` through the same CDF passes for **any** monotone table ending at 32768.
A wrong default value is fully symmetric and invisible.

> **Do:** diff every default table per-value against §10 (that is the ground truth), and
> keep the round-trip for what it does prove: encoder/decoder inverse-ness.

The same trap one level up: 0.8.5's memory-bound test fed a stream five times through one decoder
and required every pass to equal pass 1. A mutant that dropped the reference slots from the frame
pool's roots corrupted pass 1 as well, and every pass agreed with it. The test went red only once
the oracle was an independent decoder, one with no arena and no pool (the old memory model).

> **Do:** a "same as the first run" check needs a first run that was right. Compare with an
> independent decoder, or with the reference md5s.

### Gated code — a closed gate must consume nothing

If reader and writer disagree about how many symbols a *closed* gate consumes, the
arithmetic decoder desyncs **silently**.

> **Do:** write a **marker symbol after the gated block** and assert it decodes. Any
> disagreement fails loudly. (0.7.78.)

### Reused records — every field must be written unconditionally

`av1_nbctx_setup` wrote its cached fields only inside the `avail` branches, so a **reused**
record (one per block, as the tile decode will hold) let an unavailable neighbour inherit
the *previous* block's values. Found at 0.7.77.

> **Do:** default every output field at the top and write it unconditionally. Test by
> decoding into a deliberately **dirtied** record and asserting a fresh-record result.

### A duplicate name only warns

The modules ship as one file, `dist/drishti.cyr`, and one namespace: a file's `private` line does not separate them
there. Cyrius takes a duplicate `fn` name's **last definition for every use and only warns**. At 0.7.78 a new driver
collided with an existing leaf — no error. Convention: **leaf = `_sym` suffix, driver = plain name**
(`av1_read_compound_type_sym` / `av1_read_compound_type`).

```sh
make dup-check      # every function, global, constant and enum member of src/, once
```

### A symbol desync is not always a misparse — check buffer adjacency first

The CDEF-grid heap overflow cost two sessions. A 128-superblock keyframe desynced at
`av1_sym_dec_exit`, so the
search went where a desync usually lives: the partition CDF, the bsl-5 alphabet, the
context derivations, the tile geometry. `Default_Partition_W128_Cdf` was cross-checked
byte-identical against four independent sources. All of it was correct. The actual cause
was `av1_clear_cdef` storing `-1` **past the end of the CdefIdx grid**, into whatever the
bump allocator had handed out next — the CDF blob directly on the CDEF-off reproducers, the
CDEF read context then the blob on a CDEF-enabled stream, the MV grid on an inter frame. A
CDF row went non-monotone and the decoder desynced reading a table it had corrupted itself.

Two properties made it invisible. The allocator is a **headerless bump allocator**, so
everything past the bump pointer *is* the blast radius and there is no guard page or header
to trip — and which object gets hit varies with the stream, so the symptom moves. And the
overflow's landing offset is a pure function of the frame's `MiCols * MiRows`, so whether it
desynced depended on whether that stream ever read the poisoned context — which reads as
"content-dependent" and sends you hunting for a content-dependent *parse* bug. The passing
control frame was overflowing too.

> **Do:** when a desync's *preceding* pixels are correct, the fault is in what is read —
> which includes the tables being read from. Before re-deriving a spec table, check whether
> anything writes near the buffer that holds it: `grep` the module's `alloc(` sites, and
> confirm every store into a flattened 2-D grid is bounded on **both** axes. A spec that
> writes a conceptual 2-D array tolerates an out-of-frame write; a flattened one does not.

### A canary must span the blast radius

The bounds witness for the above first used a 16-word canary after the grid. It caught the
in-bounds *row aliasing* and reported green for the actual heap overflow — which reaches 433
words past the grid and so flew clean over a 16-word canary. Found by mutation, not by
review.

> **Do:** compute the maximum out-of-bounds index the defect can reach, size the canary to
> cover it, and **assert that arithmetic in the test** alongside the adjacency assert. Then
> mutate each bound separately — a mutant that breaks only the row bound must redden a
> different assertion than one that breaks only the column bound, or you have one witness
> wearing two hats.

### One geometry cannot pin a two-axis bound

The same witness then passed three more mutants: `<=` on either bound, and the two axes
**swapped**. Its geometry (stride 48, rows 40) was the reproducer's, which felt like the
authoritative choice — but no origin in it evaluates either predicate at exact equality
(`r+16` is 48 against rows 40, strictly greater), so off-by-one survives; and the two bounds
never disagree at any origin, so swapping them changes nothing. A second geometry (stride 80,
rows 48) fixes both: origins exist where `r+16 == rows` and `c+16 == stride` exactly, and the
bounds sit on opposite sides of a superblock boundary so a swap writes out of bounds.

> **Do:** for a bound on two axes, pick the geometry to make the axes **disagree**, and
> include an origin that lands exactly ON each boundary. The geometry that reproduces the bug
> is documentation; it is not automatically the geometry that pins the fix. Mutate `<`→`<=`
> and swap the axes — if either survives, the witness is measuring one axis twice.

### An exhausted corpus is not a correct decoder

The eight published libaom vectors all decoded their keyframe bit-exactly, and the natural
reading was "the keyframe path is externally verified." It wasn't. **Every published height
is a multiple of 16**, and `scripts/conformance.sh`'s generated corpus was hardcoded to
64x64 — so no case in the gate had a bottom block that overhangs the frame. A sweep of 48
ordinary `aomenc` geometries found 20 of them decoding with wrong chroma (the CfL
edge-chroma bug), a defect
present the whole time in a code path the corpus structurally could not reach.

This is the fixture-alignment monoculture again (every fixture a multiple of 64 hid a heap
overflow), one level out: the habit of assuming an *external* corpus is unbiased. libaom's
vectors were chosen to exercise *features*, not geometries.

> **Do:** when a gate goes all-green, ask what its inputs have in COMMON rather than what
> they cover. Vary the axis nobody chose deliberately — dimensions, alignment, subsampling,
> bit depth — and sweep it against the external reference before believing the green. A
> conformance pass bounds the corpus; only a sweep bounds the decoder.

### A stream that sets a flag does not exercise the feature

The 0.8.2 temporal-segmentation cases each proved, through `vector-probe`, that their stream
carried the property they were added for: a copied segment map, `temporal_update` = 1. All
decoded bit-exact. Then the mutation run broke `load_previous`, the frame-end map save and
`PrevSegmentIds` itself, and **every one of those streams stayed green.** An instrumented
scratch decoder showed why. libaom's copied maps inherit an EMPTY feature set, so every block is
segment 0 whatever the map says. And libaom's encoder never codes `seg_id_predicted` = 1: its
`write_inter_segment_id` writes a field the encoder only ever zeroes. The flag was set and the
semantics were never reached.

The fix was a different encoder. rav1e's inter frames inherit five non-zero ALT_Q features
over hundreds of non-skip blocks. With that stream in the gate, breaking `load_previous` reddens
8 of 9 frames. The p = 1 path stays unit-witnessed, because no available encoder writes it.

> **Do:** a property guard must test the CONSEQUENCE, not the flag. Say "some inter frame
> inherits a non-empty feature set", not "`update_data` is 0". Before trusting a feature's
> external witness, mutate the feature and check that the stream goes red. If it stays green,
> instrument the decoder (a scratch copy, never `src/`) to see what the stream actually
> exercises, and look for another encoder that exercises more.

The next bite hit the same wall one level down. libaom's realtime ROI map enables SEG_LVL_SKIP and
ALT_LF on segment 1 of every inter frame, and codes no block into segment 1. A frame header that
enables a feature says nothing about whether any block uses it. Count the blocks.

### Defence in depth makes each check an equivalent mutant

0.8.5's OOM fault injection made every allocation fail in turn and mutation-verified the checks it
added. Three deletions stayed green, and none was a missing test. The deblocker's persistent scratch is
checked twice: `av1_tables_init` builds it when a tile is created, and `av1_deblock` checks it again on
entry. Delete either check and the other still stops the decode with `DR_ERR_OOM`. The pair holds, but
each check alone is an EQUIVALENT mutant. The witness deletes the init term and then the entry check,
with a control that deletes only the init term and must stay green.

The first witness stream for that pair was `srmin-16x16`, and it stayed green for a plainer reason:
its frames have loop-filter level 0, so the deblocker returns before it reaches its scratch. So does
`inter-6frame`'s. A stream that never runs a stage cannot witness the stage, which is the flag lesson
above in another form.

> **Do:** choose each mutation's witness by TRACED reach: the stream must actually make the call the
> mutation breaks (`scripts/oom-sweep.sh` traces every allocation site). For a check with a backstop,
> mutate the pair and keep a control that must stay green. The OOM tooling: `dr_alloc_fail_at(k)` fails
> the k-th allocation once. `dr_alloc_sweep` sweeps an in-process operation. `scripts/oom-sweep.sh
> sweep NAME IVF sites` fails every allocation site of a stream, a fresh process per k.

### A read past the input is invisible until something makes it fault

0.8.5's corpus fuzzer checked everything it could see: no crash, documented error codes, sticky
errors, the same pictures with and without poisoned memory. Then a planted bug, the OBU iterator's
size bound deleted, survived 300 mutants. The iterator read past the end of its input into heap that
was mapped, so nothing crashed, and both runs read the same garbage, so nothing differed. Cyrius has
no address sanitizer.

The fix is the electric-fence technique. Each input unit is copied into its own mapping with its last
byte against a `PROT_NONE` page, so the first byte read past it faults. The second run puts the unit
after a leading guard page instead, so a read before it faults too. The same planted bug then died
with SIGSEGV within the first mutants, and planted one-byte over- and under-reads both died.

> **Do:** before trusting a fuzzer's silence, plant the bugs it exists to find — a missing bound, an
> out-of-range code, state leaking across a reset — and watch each one go red. An oracle on outputs
> cannot see a bad read whose value never reaches an output; make that read fault.

### A write past a block is invisible until the block has a red zone

The 0.9.8 audit planted five buffers too small in the H.264 lane: macroblock records grown on a picture's width alone, a
list of frames whose capacity was never raised, room for 33 of 66 mmcos. Four of the five passed every suite, the fuzzer
and the gate sections run on them. The writes landed in the next block, and nothing that block held came out in an
answer. A size check beside each would hold those four and say nothing of the next buffer.

`dr_alloc_set_guard(1)` (THE GUARD, `src/drishti.cyr`) puts a red zone after every block drishti takes, whichever
allocator it comes from: 0xDB from the first byte past the last one asked for, an eighth of the block wide, 256 bytes to
64 KiB, so that a write striding by rows does not step over it. `dr_alloc_guard_check(&size)` looks at all of them and
names the first block written past, by its number in the order they were taken, and its size; an arena's blocks are looked
at as it rewinds, a pooled frame's as it is given back or laid out again. `tests/guard.tcyr` decodes and encodes with it
on; `tests/h264_corpus.fcyr` and `tests/h264_enc.fcyr` look after every mutant and every configuration, the harnesses of the
header layers (`tests/families/fuzz.cyr`) at every eighth input. To find the call behind a number, have a scratch copy's `dr_guard_block` store to address 0 when `Dr_Guard_Num`
reaches it, and walk the frame pointers of the crash against the compiler's symbol map (`CYRIUS_SYMS`), as
`scripts/profile.py` does.

It sees what the streams make drishti write. A buffer cut short is seen only when something comes near its end, so the
suite's pictures grow in height alone, are far higher than wide and far wider than high, hold 16 references, code zeros
and noise. At 0.9.8 each of the 367 places drishti takes a block was cut an eighth short, one at a time: 329 turned the
suite or the header fuzzing red. The other 38 are mostly arrays sized for a limit no stream there comes near (room for
33 list entries where a frame uses 17), records whose last fields those streams leave alone, and code only the encode
lane's own suites call. The guard does not see reads, a stack buffer or a module global, or the unused end of a kept
buffer made for a larger picture.

> **Do:** give a new buffer a stream in `tests/guard.tcyr` that fills it, then cut it an eighth short and watch the suite
> name it. Turn the mode on before the instance is made (a block taken earlier has no zone), and off before a caller's
> scope or `alloc_reset` takes memory back.

### A spec-literal reference port is necessary and NOT sufficient

The loop above says known answers come from a port in `scripts/refs/`, never from the Cyrius.
That is right, and it is not enough. `scripts/refs/warp_estimation_ref.py` and the Cyrius were
written from the same reading of 7.11.3.8, and both used `LS_STEP = 2` where the reference
implementation uses 8. The port generated known-answers that a wrong decoder reproduced exactly,
so **43 assertions passed against wrong values for the entire warp arc** — through multiple
adversarial reviews. Found in 0.7.129 only by diffing `wmmat` against an instrumented libaom.

The port removes the *implementation* from the loop. It does not remove **you** — and you are
the shared component between the port and the code.

> **Do:** for any table, constant or rounding rule, check it against an INDEPENDENT
> implementation, not only against your own reading of the spec. When a KAT and the code
> disagree with an external decoder, **fix the port first**, regenerate the KATs from it, and
> say in the commit which source broke the tie.

### A limit no input comes near is not tested

The H.264 encoder keeps three limits on motion vectors that no decoder checks (0.9.5). The gate worked every vector out
again from the stream and held it to all three; the suite tested the function that knows each limit. A reviewer deleted
the call to one, and everything stayed green: the largest rectangle in any case was 459 samples where 576 is allowed, so
the sound encoder and the broken one wrote the same streams. Four more such faults passed the same way. An independent
port says as much as the settings it is run with: 50 sequences bit for bit, and not one moved its QP, so a lambda
stuck at the first picture's was invisible.

> **Do:** for each limit, print how near the inputs come to it, and keep one that reaches it. For each setting, a
> compared sequence that changes it midway. Then delete the check and watch something go red. And mutate the *gate*: a
> program that rewrites its own input, leaks, or reports numbers it made up must be refused. `make tools-test` plants
> such faults for the scripts that guard the rest (0.9.8): a case of its own for each way a gate was found to pass.

### Code in a page is compiled by nobody

The getting-started guide told a caller to strip an SPS's emulation prevention bytes and parse it, and did not say that
the NAL unit's header byte comes off first. Left in, a High stream is refused, and a Baseline one at level 4 parses, to
another size, with no error. No test could go red: none reads a page. The same page named a list of standard library
modules a consumer had to declare, when `cyrius deps` had long read them from the bundle's own sidecar.

> **Do:** put a page's code in the suite that runs it, and have the suite read the page (`tests/docs.tcyr`). Choose the
> input on which the wrong reading passes silently, not one that fails loudly. A figure in a page is code too: count it
> again in a test, or give the date it was measured.

### Instrument the reference, not just your own decoder

Every hypothesis formed from drishti's own output in 0.7.129 was wrong — motion-mode gating,
sub-8x8 chroma, the partition context, `order_hint` parsing, tile geometry. All five real
defects came from diffing against a libaom built with `-DCONFIG_INSPECTION=1
-DCONFIG_ACCOUNTING=1` and patched to log what it actually uses. `ref/inspect-ctx.patch` keeps
those probes; the highest-value one logs every `aom_read_symbol` as `(nsymbs, cdf0, value)`, so
a stream diff names the exact symbol index where two decoders part company.

Four traps, each of which cost real time:

- **libaom's `--accounting` is partial.** It logged 15 partition symbols for a tree that needs
  21, and zero `read_skip_txfm` on an all-skip frame. Per-block VALUE dumps are reliable; symbol
  counts are not. Patch the reader instead.
- **`av1_warp_affine_c` never runs on x86** — libaom dispatches to SIMD. `AOM_SIMD_CAPS_MASK=0`
  forces the scalar path, or your probe silently never fires.
- **A decoder trace past a desync is fiction.** Only the FIRST divergence is evidence. Block
  sizes printed after it are garbage, and they will happily support a whole false theory.
- **A flag that changes the bitstream is not a controlled experiment.** `--enable-X=0` re-encodes
  the stream; check the stream md5 before concluding anything from it.

> **Do:** when an external gate says "wrong" and your own tests say "right", stop reasoning about
> your code and go make the reference tell you what it did.

## Running an adversarial review

Spawn a `Workflow` whose slices attack different dimensions (spec fidelity / memory
safety / test adequacy), each finding checked by a **refute-by-default** verifier. Two
hard-won rules:

- **A worktree does not see uncommitted work.** Through 0.8.10 the user handled all git, so
  a bite was always uncommitted when reviewed (since 0.8.11 each bite is committed as it
  lands). At 0.7.76 the worktrees came up at the previous release and two slices reported the
  code "does not exist" — a review of the wrong version that reads exactly like a clean pass.
  Either copy the working-tree files into the worktree **and verify they landed**, or skip
  isolation and snapshot instead.
- **Without isolation, agents mutation-test in your live tree.** At 0.7.73/0.7.74 this
  produced phantom gate failures that were not reproducible. Snapshot
  (`md5sum src/*.cyr tests/*.tcyr > pre.md5`) and never take a gate reading while a
  workflow is in flight.

A review returning "0 confirmed" because the target was absent is **worse than no
review**. Always verify the agents saw the code.

## What good looks like

A bite is done when: the spec section is cited; a committed port generates the known
answers; every test has been **seen to fail** against a deliberate bug; the review's
findings are resolved or refuted on the merits; and every gate of step 6 reports its real
exit code, green.
