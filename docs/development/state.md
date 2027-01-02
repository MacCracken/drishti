# drishti — Current State

> Refreshed every release. CLAUDE.md is preferences/process/procedures
> (durable); this file is **state** (volatile) — versions, counts,
> sizes, in-flight work.

## Version

**0.11.10** — cut 2027-01-01. **VP8 and VP9 are audited, and the arc is closed**: the P(-1) pass over both lines, as 0.8.12, 0.9.8 and 0.10.7 were. The report, with every finding, what was sound and what was measured:
[`docs/audit/2027-01-01-vp8-vp9-p1-audit.md`](../audit/2027-01-01-vp8-vp9-p1-audit.md). Nine auditors, then three fresh reviewers, each commit a repair or a speed-up by itself.
- **Nothing wrong in what a sound stream makes**, of either decoder or encoder. What was wrong: an IVF recording that was lost whole at 1 GiB; a VP9 picture wider than 16,384 samples that could not be kept; an index that never came to rest in noise, and targets that came at the wrong moment of a
  group; VP8 key frames of more than some 950,000 macroblocks, which were refused; a decode begun at an intra-only frame that ended in an error; pictures coded three times where twice is enough; and a gate that never ran VP9's decoder as it is shipped.
- **Faster**: with a target VP8's encoder takes 45 to 48% fewer instructions and VP9's 24 to 25%, at a fixed index 42 to 47% and 20 to 23% for the same bytes; the decoders 1.7% and 5.1% fewer.
- **Nearly all streams with a target are others than 0.11.9's** (rate control): steadier, and 1.05% and 10.75% fewer bits than two passes of vpxenc, where it was 1.02% and 10.32% (VP9 looking ahead by groups of eight; without, which is the default, 4.6% more).
- **Both points left open are judged**, and stay as they are: nothing but zeros behind the last bool of VP9's data, and where VP8 cuts a segment's index (below, and `docs/sources.md`).
- **What the pass teaches the next one**: an auditor's patch is taken when its author has said the last word, not when the file is there; a check's answer is read before a commit, not behind it (`build/vpx-tools/before-commit.sh` refuses); a saving measured over five short clips was a loss over eight long ones; and
  of two auditors' repairs of the same rule one was enough.
- **Gates at the cut:** make test 114 suites, 140,702 assertions; fuzz 7,546 over nineteen harnesses; `make conformance-vp9` 1126 / 0 / 0 and `make conformance-vp8` 600 / 0 / 0; `make conformance` 9311 / 0 / 0 / 0, `make conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`) and `make conformance-h265` 1400 / 0 / 0 on frozen copies, behind which of what those three use only `src/rc.cyr` and the version changed: H.264's sections `rate` and `matrix` (122) and AV1's 35 steps with a target (1,139 checks) again on the last one; `make bench-vpx` 1.45 and 1.12 times libvpx without SIMD; 48,000 mutants of VP8's and VP9's seeds and 17,200 drawn configurations of both encoders (4.6 million checks);
  the changed suites on aarch64 under qemu; every step of CI's `checks` job in a clean clone without a video tool in reach.

**0.11.9** — cut 2027-01-01. **The VP8 and VP9 family is complete**: round-trip clean over every kind of size and setting, documented, benchmarked. Bites, each committed as it landed: the matrix, the fuzzers and the list of what is
left out; the encoders' benchmark, and what planted faults and a fresh review found. **The outcome holds**, and the gates say so. The library's code is 0.11.8's but for one line, a
repair in VP8's encoder (below): everything new holds it.
- **The matrix** (the gates' section `matrix`). Sizes: each of the 256 ways a picture may end within a macroblock for VP8; for VP9 each of the 64 within a block of 8, and of the 64 numbers of such blocks in the last superblock. Settings: 96
  sizes, under values chosen so that any two of any two settings are together somewhere (2,654 and 3,110 pairs, in 97 and 96 clips); `scripts/tools-test.py` counts that by itself. Changes: before any picture, the first too, any of 16 settings: the
  drivers read them behind "@k".
- **Who judges changes**: the Python encoders take their settings picture by picture, the second controller (`rc_ref.py`) takes another target, buffer and mode, written from the stated rules, and CBR's buffer is counted a third time by the
  gate itself. All three agreed with the encoders from the first run on, but for one thing that the judge had wrong (where a group begins when a third reference is allowed).
- **The fuzzers** (`tests/vp8_enc.fcyr`, `vp9_enc.fcyr`): 320 and 160 configurations in `make fuzz`, some 120,000 checks; campaigns of 19,400 more configurations with other seeds, 4.6 million checks, found nothing.
- **Planted faults** in what the settings do: 28 of meaning. What they showed: VP8's references could stay those of the start, and no suite, fuzzer or matrix noticed, for golden is renewed every eight frames and the clips had eight; there are
  long clips now, and a test. A buffer set again right behind the mode was the one order that the drivers never took.
- **The list of what is left out** ([after-v1.md](after-v1.md#vp8-and-vp9)): 32 items, by going through every control of `vp8cx.h` and `vp8dx.h`, every field of the configuration and every option of vpxenc and vpxdec.
- **What a fresh reviewer found** (854 streams of a generator of their own, 16,900 pictures, sizes to 65536 a side, settings drawn to 2^63: no stream that decoders read differently, no crash, 1.8 billion loads and stores and none
  outside a block). One fault: **VP8's CBR buffer ran dry with more than one token partition**, for the picture shown again was written with all of them (69 bytes with eight, 20 with one). Gate and fuzzer had both excused such a picture
  whatever its size, by the same wrong sentence; now each has a bound for it, a bit for a macroblock at the picture's edge and an eighth of one for the others. Of the reviewer's 22 planted faults two were seen by nothing at all
  (a refused picture that uses up a forced key frame, a hidden index that cannot be taken back) and one only by H.264's suite (the twelve pictures' worth that stay of a debt): each has its test, and the fuzzers hand in refused pictures
  behind a forced key frame and feed a lookahead again that was flushed. VP9's index 0 was never entered in mid-stream by the matrix: 32 clips do, held to their source, among them still ones with a sample in 4,001 that is one off,
  for only those show a block that loses what costs less to lose. And a dozen sentences of `docs/api.md` and after-v1.md were untrue or missing.
- **Gates at the cut:** make test 114 suites, 140,350 assertions; fuzz 7,546 over nineteen harnesses; `make conformance-vp9` 1123 / 0 / 0 and `make conformance-vp8` 598 / 0 / 0; `make conformance` 9311 / 0 / 0 / 0, `make conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`) and `make conformance-h265` 1400 / 0 / 0
  on a frozen copy of bite 2, behind which only VP8's encoder and VP8's and VP9's gates changed; `make
  bench-vpx` 1.41 and 1.19; 48,000 mutants of VP8's and VP9's seeds; the changed suites on aarch64 under qemu; every step of CI's `checks` job in a clean clone without a video tool in reach.

**0.11.8** — cut 2027-01-01. **VP8 and VP9 hit a target bitrate, and are measured against vpxenc.** Bites, each committed as it landed: rate control for both; key
frames where scenes begin; VP9's lookahead, and the bar; what the reviews found. **The outcome holds**, and the gates say so: at the same targets as two passes of `vpxenc --good --cpu-used=0`, over eight clips
of real footage, VP8 takes 1.0% fewer bits at equal quality and VP9, looking ahead, 10.3% fewer.
- **One controller for four encoders** (`src/rc.cyr`, ADR 0004). What is VP8's and VP9's of it is a model, fitted to 21 curves each, and the steps of their indices. New in it: a picture attempt
  by attempt (`dr_rc_open`, `dr_rc_again`), so that no encoder writes the loop again; a key frame finer than the plan (two thirds of a doubling: 4.4% fewer bits); a frame ahead of its turn,
  with bits of its own; a scene that begins with a key frame measures the clip anew.
- **A picture that fits at no index** is the last one again: these formats have no levels, so CBR's buffer is all that limits one. In VP9 that is one byte.
- **VP9 chooses by itself which pictures to code ahead** (`src/vp9_look.cyr`; the user's wish, 2026-12-31): the last of every group of eight, but where the light changes. Of 56 groups 40 gain;
  a fade loses in every one, and its blocks all go the same way, which no cut and no motion does. 12% fewer bits than without. Until the hidden picture is shown, none is coded finer than it: two seconds of a still scene were 18% over their target by one picture at the
  end that was.
- **Key frames where scenes begin**: a picture whose inter frame came out intra, fifteen sixteenths of it, is weighed as a key frame too. At a half, as in AV1, a fade lost 10%.
- **The bar** (`scripts/vpx-bd.py`, the gates' section `bd`): on average no more bits than vpxenc, for no clip a quarter more, and for none more than it needed when it was pinned. The user was told of it
  and did not ask for another; two numbers in the script say it. The worst today: VP8 21.7% on `calendar`, VP9 0.4% on `cuts`.
- **What planted faults and two looks by a fresh reviewer found.** Of some 2,100 small faults each that lived was looked at, and noticed since or shown to change nothing. One of them, in the lookahead, showed
  that its copies were taken from wherever the caller's memory came from, and lost when the caller used that again. The reviewer's first look ran 820 drawn streams, 16,700 pictures, every setter with drawn values, and found no
  stream that decoders read differently and no byte touched that was not the encoder's. It did find two faults of the controller that AV1 and H.264 have had since 0.8.10 and 0.9.7: savings under a target that was out of
  reach were spent under the next one, twentyfold at worst, and a long clip that was told its length only ran up debts where scenes change; a chunk two bytes larger than the buffer held; and four places where the gates judged
  wrongly or not at all. The second look (642 streams that look ahead, 157 failed allocations, 3.2 billion loads and stores: nothing) found that **the repair of the first was worse than the fault**: with a new account at every
  new target, who sets one before each picture came to five times of it. And that **seven of the gates' 25 sources drew other pictures at every run** (`life` and `cellauto` without a seed, `gradients` without
  colours, `nullsrc` under noise), since 0.11.5: a case was red or green by chance. All of it is repaired, each with a test that was red before.
- **A number that did not fit led to the best gain.** One clip came out 18% over its target where the gate had only asked for equal quality: the plan had coded a last picture finer than the hidden one it refers to.
  Without that VP9 went from 8.1% to 10.3% fewer bits than vpxenc.
- **How far ahead the plan looks** was guessed twice (to the clip's end, then four seconds) and measured once: over eight lengths and three kinds of footage two seconds are best, by 17 to 31% where scenes change.
- **What was tried and left out**: finer golden pictures (the best strength for each clip and index, known beforehand, would save 0.65%); a hidden picture 12 or 16 ahead (13% and 8% more bits than 8).
- **Gates at the cut:** make test 114 suites, 140,297 assertions; fuzz 7,524 over seventeen harnesses; `make conformance-vp9` 1010 / 0 / 0 and `make conformance-vp8` 472 / 0 / 0; `make conformance` 9311 / 0 / 0 / 0, `make
  conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`) and `make conformance-h265` 1400 / 0 / 0 on a frozen copy of bite 3, after which the controller changed (`src/rc.cyr`): AV1's 28 steps with a target (1,077 checks), H.264's sections `rate` and
  `matrix` (122), and VP8's and VP9's `rate` (16 and 21) again on the released sources.
  (VP8's and VP9's whole gates ran one line of `src/rc.cyr` before that, a line that did nothing. In VP9's three clips of less than a second were further under their target than allowed: the new rule's doing, worth 6.2%
  of the bits on such clips, so the limits moved and the section ran again); `make
  bench-vpx` 1.42 and 1.20; 48,000 mutants of VP8's and VP9's seeds; the changed suites on aarch64 under qemu; every step of CI's `checks` job in a clean clone without a video tool in reach.

**0.11.7** — cut 2026-12-31. **drishti emits VP9 inter pictures that others decode**, and what they make of them is the encoder's own
reconstruction. Bites, each committed as it landed: a motion search and blocks from one earlier picture; small blocks, the mean of two
pictures, pictures coded ahead of their turn; what planted faults and a fresh review found. **The outcome holds.** At a fixed quantizer:
rate control for both encoders, and the bar for quality, are 0.11.8's.
- **The search** (`src/vp9_me.cyr`): whole samples by plain differences from the vectors at hand, a hexagon, the ring around it; then halves,
  quarters and eighths by the transformed differences of what a decoder predicts, along a cross and the corners it points to. A vector's cost
  is read from a table of 16,384 differences each way, made once a frame. New vectors stay where a decoder does not cut them.
- **A block** (`src/vp9_enc_p.cyr`) is guessed at by twelve vectors, twenty where it may take the mean of two pictures; two of them are weighed in full,
  with each transform size and without a residue, and an intra block where its best guess is near. Four rules spare work, together 44% of the
  instructions for 0.7% of the bits; `VP9ENC_DECIDE_FULL` lifts all but one (the search's cross).
- **References**: the last picture, a golden one every four frames (0.9% fewer bits than every eight), the golden one before that. That altref's
  sign bias is always set, so that a block may take two pictures, saves 0.6% even where all of them are past ones.
- **A picture ahead of its turn** (`vp9_encoder_encode_ahead`) is the caller's to ask for: one in eight took 12% fewer bits on a scan over a page and 9% more
  on a hand-held camera (17 pictures of each, one quantizer for all). When to do it is a question for 0.11.8.
- **What no decoder says**: a frame without loss had blocks without a residue whose few wrong samples cost less than what would have mended them;
  libvpx and ffmpeg agreed with the encoder on every one of them. Only the source shows it. A transform reaching over the frame's edge took its residue there from what the last trial
  had left: legal, and another stream by chance. Now what was predicted is repeated there, as the source is.
- **How choices are held**: the second encoder in Python (`scripts/refs/vp9_enc_ref.py`) searches, predicts and decides every inter block again. It agreed at its first
  complete run, block for block. 126 clips are pinned that way, and the gate judges 229 of its 563.
- **How good it is so far** (`build/vpx-tools/bd9.py` with `INTER=1`, luma, twelve pictures of each of five clips at four fixed quantizers): 4.6% fewer bits than
  `vpxenc --good --cpu-used=0` in one pass that looks at nothing ahead (`--lag-in-frames=0`; 0.7 to 10.4% by clip), for 3.3 to 5.2 times its instructions without SIMD (`mobile`, index
  160 and 40). vpxenc with two passes and hidden pictures of its own has not been measured against yet; that comparison, and the bar, are 0.11.8's.
- **What planted faults and a fresh review found.** Of 2,558 small faults 267 lived; most change nothing that can be seen, and code that did nothing is
  gone. Two of the others would have written broken streams from states that no clip reached: a block whose first vector needed no residue and whose second did, and
  contexts left behind by a residue that lost. Clips were sought fault by fault (`seek9.py`, which draws inter clips now), and which probabilities an inter frame sends is
  tested by drawn counts, for small clips send one in a hundred frames. The review coded some 11,000 pictures of its own, 6,000 of them by an encoder that decides at random, up to 17,000
  samples a side, and found **no wrong stream, no loss at index 0, no byte touched that was not its own**. What it did find: the gate judged one block from a golden
  picture and five from two pictures, of some 2,500; nothing held index 0 to the source; no inter frame in the gate was wider than 1,100 samples; the second vector weighed in full
  was often the first again; and seven sentences were untrue. All of it is repaired. Of its 70 faults of meaning 19 lived; of 83 planted in the
  final code one does, which changes where a search begins in the first block behind a hidden frame.
- **Gates at the cut:** make test 111 suites, 139,487 assertions; fuzz 7,524 over seventeen harnesses; `make conformance-vp9`
  954 / 0 / 0 and `make conformance-vp8` 420 / 0 / 0 on the released sources; `make conformance` 9311 / 0 / 0 / 0, `make
  conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`) and `make conformance-h265` 1400 / 0 / 0 on a frozen copy with the same
  sources; `make bench-vpx` 1.40 and 1.19; 48,000 mutants of VP8's and VP9's seeds; the changed
  suites on aarch64 under qemu; every step of CI's `checks` job in a clean clone without a video tool in reach.

**0.11.6** — cut 2026-12-31. **drishti emits VP9 key frames that others decode**, and what they make of them is the encoder's own
reconstruction. Bites, each committed as it landed: the writers; the forward transforms and the quantizer; the encoder. **The outcome
holds.** Key frames alone, profile 0, at a fixed quantizer: pictures predicted from others are 0.11.7's, rate control 0.11.8's.
- **The writers** (`src/vp9_write.cyr`) are the decoder's parse the other way, inter frames too. libvpx's 306 streams of 8 bits and 643
  drawn ones, read to records and written again, give libvpx the same pictures (the gate's `rewrite`). An encoder has to keep the chain
  of saved contexts of who reads it, for counts decide them (8.4).
- **The forward transforms** (`src/vp9_ftx.cyr`) are the port's inverse ones, recorded and run from the last step to the first, two
  lines at a time in a word. **What no decoder checks**: every value inside an inverse transform has 16 bits (8.6.2), and where it
  needs more libvpx's C, its SIMD and ffmpeg each show something else. No value within a line is more than the root of 2 times the
  most that comes out of it, so looking at what the rows and the columns gave is enough (`vp9_fits`). Black and white noise by a
  coarse step does need more; such a transform is not used.
- **The encoder** (`src/vp9_enc.cyr`) decides over a decoder's records. Each square is tried whole, in four and in halves, each
  block with the modes that seem best by transformed differences, from the largest transform down until one brings nothing better.
  Levels stand in coded order on a stack, so a choice that wins is moved down and nothing is walked twice.
- **How choices are held**: a second encoder in Python over the port of the standard (`scripts/refs/vp9_enc_ref.py`), which decides
  the whole picture again; every block, coefficient, probability and filter level that the port reads has to be its own. The two
  agreed at the first run.
- **A first look at how good it is** (`build/vpx-tools/bd9.py`, luma, three pictures of each of five clips at four fixed quantizers):
  1.9% fewer bits than `vpxenc --good --cpu-used=0` with every frame a key frame; on one of them (`mobile`, index 100) it took 2.3
  times vpxenc's CPU time without SIMD. All modes and sizes weighed in full (`VP9ENC_DECIDE_FULL`) save 0.6% more and take twice the time. The third
  probability of a token answers for all larger levels too, which is worth 0.3%. The comparison that counts, and the bar, are 0.11.8's.
- **What planted faults and a fresh review found.** Of 3,257 small faults in the encoder 347 lived at first. Small clips never have
  enough of anything for a transform size's probability to be worth sending, so that choice is tested by itself, with drawn counts,
  against the Python one; clips for the rest were sought fault by fault. What still lives changes nothing that can be seen, and code
  that did nothing is gone. The review coded 28,600 pictures of its own, 12,651 of them by an encoder that decides at random, and found no
  stream that a decoder reads differently and no memory touched that was not its own. What it did find: the filter's level was
  chosen by luma alone, which smeared chroma where luma was flat; no test noticed `vp9_fits` left out for chroma, a setting that could
  not be taken back, a refusal that stopped the encoder, or a buffer two kilobytes short (the clips run with red zones now, VP8's
  too); and three sentences were untrue. All of it is repaired, and each of its 52 faults of meaning that changes anything is red.
- **Gates at the cut:** make test 111 suites, 139,084 assertions; fuzz 7,524 over seventeen harnesses; `make conformance-vp9`
  939 / 0 / 0 and `make conformance-vp8` 420 / 0 / 0 on the released sources; `make conformance` 9311 / 0 / 0 / 0, `make
  conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`) and `make conformance-h265` 1400 / 0 / 0 on a frozen copy from which those
  differ in VP9's encoder and nothing else; `make bench-vpx` 1.44 and 1.24; 48,000 mutants of VP8's and VP9's seeds; the changed
  suites on aarch64 under qemu; every step of CI's `checks` job in a clean clone without a video tool in reach.

**0.11.5** — cut 2026-12-31. **drishti emits VP8 that others decode**, key frames and inter frames, and what they make of it is
the encoder's own reconstruction. Bites, each committed as it landed: the writers with key frames; the pictures predicted from
others; what planted faults and a fresh review found. **The outcome holds.** At a fixed quantizer so far: rate control, and the
bar for quality, are 0.11.8's.
- **The writers** (`src/vp8_write.cyr`) are the decoder's parse the other way. One walk writes, weighs or counts, so what an
  encoder weighs is what it writes. libvpx's 62 streams and 500 drawn ones, read to records and written again, give libvpx the
  same pictures (the gate's `rewrite`); 1,600 of the 62's 1,934 frames come out byte for byte, the others with something said once
  that was said twice.
- **The encoder** decides over a decoder's records (`src/vp8_enc.cyr`): prediction, transforms and filter are that decoder's
  functions, so there is no second reconstruction that could differ. A frame is decided first, then its probabilities chosen by
  what was counted, then it is written. Inter macroblocks (`src/vp8_enc_p.cyr`): no motion, the neighbours' vectors and a new one
  from each of up to three pictures, in up to sixteen pieces, with tokens or skipped, or intra. The search (`src/vp8_me.cyr`) ends
  on quarter samples of what a decoder predicts.
- **Derived, then measured.** The forward transforms follow from the RFC's inverse. lambda follows from theory and did not hold:
  five eighths of it is best over five clips, by 2% of the bits.
- **How choices are held**, which no decoder can judge: a second encoder in Python over the port of the RFC
  (`scripts/refs/vp8_enc_ref.py`) weighs every choice again, looks for every vector again, and holds each stream of the suite and
  the small ones of the gate to it. The two agreed on inter frames at the first run; with any one rule changed they part (lambda
  by 1 in 74 is noticed).
- **A first look at how good it is** (`build/vpx-tools/bd8.py`, luma, five clips of 30 pictures at four fixed quantizers): 2.5%
  fewer bits than `vpxenc --good --cpu-used=0` in one pass without a lag, with all three references; 1.8% more with the last
  picture alone. At about four times its CPU time without SIMD. The comparison that counts, and the bar, are 0.11.8's.
- **What planted faults and a fresh review found.** Of 5,677 small faults in the new files, 549 lived at first in the encoder, the
  search, the transforms and the metrics; the suite asks for the rarer turns by name now, and those that still live change nothing
  that can be seen. The review coded some 55,000 frames of its own, 26,000 of them by an encoder that decides at random, and no
  decoder read one differently, nor did anything leave its memory. What it did find: behind a jump of the quantizer index the
  filter's level took several frames to follow, which it looks for from the frame's own index now; a first partition that is too
  long cost coefficients 4 to 40 dB, where now its own bits weigh more and modes become plainer; and nothing held a frame's header
  to the settings that were asked for, which the gate and the suite's judge now do. Of 561 faults more in what that changed 77
  lived, and one of them mattered: no test had a partition run out of memory while it grew, where one line stops a stream cut
  short from being returned as a good one.
- **Gates at the cut:** make test 108 suites, 138,531 assertions; fuzz 7,524 over seventeen harnesses; `make conformance-vp8`
  420 / 0 / 0 on the released sources; `make conformance` 9311 / 0 / 0 / 0, `make conformance-vp9` 563 / 0 / 0, `make conformance-h264`
  1263 / 0 / 0 (`H264_CONF_MEMORY=all`) and `make conformance-h265` 1400 / 0 / 0 on frozen copies from which those differ in the files
  of VP8's encoder and nothing else; `make bench-vpx` 1.41 and 1.19; 24,000 mutants of VP8's seeds; the changed suites on
  aarch64 under qemu; every step of CI's `checks` job in a clean clone without a video tool in reach.

**0.11.4** — cut 2026-12-31. **Both decoders are hardened and fast enough to use.** The bar, the user's: at most 1.5 times libvpx's CPU time
without its SIMD. VP8 takes 1.43 times it over its 62 streams, VP9 1.22 over its 314; before, about 3 and 1.8 to 3. Bites, each committed as
it landed: VP9's memory; the streams nobody judged yet; the speed; and what a fresh review found.
- **Memory, with a proof** (ADR 0002). VP9's pictures are 11 frames at most, each less than four times the largest picture's bytes: with all
  else less than 140 bytes a luma sample in 4:2:0. The worst a search finds is 38.5 pictures of 44. The caller's size limit counts
  whole superblocks where a frame is all edge: one of 65,536 x 1 took 64 times what the limit let through.
- **Streams nobody judged yet**, three sections more in both gates: the 33 that libvpx is tested to refuse without harm; 32 files of
  several streams one behind the other, of other sizes, depths and formats, cut off anywhere; and 225 clips that libvpx's own encoder
  makes there. All of it matched as it was: nothing had to be repaired.
- **Behind an error** VP9 goes on at a key frame, or at an intra-only one that begins its context anew, which is each that libvpx's encoder writes.
  libvpx goes on at any, by probabilities that lost frames may have changed. It stays so, and `docs/api.md` says it.
- **Speed.** Most of it is four samples at a time in a word: both loop filters (between columns the samples are laid on their side
  first, `dr_turn4`), VP8's six taps and transform, VP9's residue and intra prediction. What an edge in a flat area would be is known
  before anything is moved. Tokens are read with the bool decoder's state in locals, and those of two and more by one function for both
  codecs. VP9's loop filter asks each block once. A reference of another size takes two multiplications a sample, not eight.
- **How the speed is held.** Each kernel was compared with the one it replaced over 60,000 to 1.5 million random and extreme cases before that was
  deleted; the suites hold what is new (no lane has to do with the next; each short way comes to what the long one does); and
  every stream still gives its published MD5s and libvpx's bools.
- **What planted faults and a fresh review found.** Of 10,406 small faults in the changed files, and 2,542 once more in three
  released ones, those that lived disable a shortcut or touch what nobody reads, but for two places, both noticed now: the lowest levels of
  VP9's filter; and the bool encoder, which 0.11.5 writes with, whose carry no test had ever made (it takes 16 ones in a row). Its bytes
  are held to the RFC's now, 201 carries among them, and to one exact number that has none; nothing was wrong. The review compared old kernels with new on 13 million edges and a million
  blocks, and drishti with libvpx on some 2,000 streams more, without a wrong picture, and nothing was out of place in ten billion
  checked loads and stores. What it did find: two frames of an invalid stream that nobody judged, three faults that no suite would
  have noticed, a figure of memory that left out the records of blocks, and "two to three times" where it is about twice.
- **Gates at the cut:** make test 103 suites, 137,943 assertions; fuzz 7,524 over seventeen harnesses; `make conformance-vp9` 563 / 0 / 0,
  `make conformance-vp8` 295 / 0 / 0 and `make conformance` 9311 / 0 / 0 / 0 on the released sources; `make conformance-h264` 1263 / 0 / 0
  (`H264_CONF_MEMORY=all`) and `make conformance-h265` 1400 / 0 / 0 on a frozen copy from which those differ in VP8's loop filter and
  the version; `make bench-vpx` 1.43 and 1.22; 48,000 mutants of VP8's and VP9's seeds; the changed suites
  on aarch64 under qemu; every step of CI's `checks` job in a clean clone without a video tool in reach.

**0.11.3** — cut 2026-12-30. **VP9 decodes**: each of libvpx's 314 streams, in every profile, gives the MD5 published for every
picture, through the function a player calls. Bites, each committed as it landed: the pictures and the decoder with what holds
them to libvpx; what planted faults found; and what a fresh review found.
- **What there is.** `src/vp9_inter.cyr` (8.5.2): one or two references, four filters of 8 taps, four samples at a time in a word,
  references from a sixteenth to twice a frame's size. `vp9_decoder_*` (`src/vp9_dec.cyr`): a chunk in, its picture out, hidden,
  repeated and layered ones as libvpx gives them, and what a picture says of how it is to be shown.
- **How it is judged.** libvpx's trace has a sum of every picture, the hidden ones too: 5,041 of the 314 streams are its own.
  The port of the standard makes inter pictures as well; nothing had to be read otherwise than it is written, and port, libvpx
  and drishti agreed at the first try on the streams and on 9,885 pictures of 2,000 drawn ones, whose references come in every
  step from 1 to 32 sixteenths. The gate's driver decodes each file a second time as a player does.
- **What planted faults found.** Of 3,111 in the new module, the block walk, the decoder and the loop filter, 200 lived. Most
  change nothing that can be seen; those that could matter are noticed now (four results below zero side by side in one word, a
  reference scaled one way alone, a vector that is cut in a smaller reference, a shown slot's own size). The loop filter's rules
  for inter blocks, which nobody could judge in 0.11.2, are held by the streams.
- **A drawn stream that broke the standard.** One of the large ones differed from libvpx: a transform's value had no room
  (8.6.2), and the standard has no picture of it. Large streams are drawn without pictures, so nobody had looked; they keep to
  coefficients that fit now.
- **What a fresh review found.** No wrong picture in some 30,000 more, of drawn streams with a new size at most frames, of 992 of
  vpxenc's with its settings at random and of 74 layered ones, and nothing out of place in 10.9 billion checked loads and stores
  of hostile streams. What it did find: three faults that no test would have noticed (how a hidden picture asks to be shown, the
  key flag behind an intra-only frame, the last rows of the working memory), all three noticed now; a size said of a picture that
  an error kept back, and an intra-only frame passed over only when it was whole, both repaired; the pool at 33 times the largest
  picture, not 24 (0.11.4's); and sentences of the API's page that were short of the truth.
- **Speed.** Not worked on (0.11.4), and measured roughly, in cycles beside other work: 1.9 to 2.6 times libvpx without SIMD on
  seven streams of the suite.
- **Gates at the cut:** make test 103 suites, 137,792 assertions; fuzz 7,524 over seventeen harnesses; `make conformance-vp9`
  382 / 0 / 0 and `make conformance-vp8` 186 / 0 / 0; `make conformance` 9311 / 0 / 0 / 0, `make conformance-h264` 1263 / 0 / 0
  (`H264_CONF_MEMORY=all`) and `make conformance-h265` 1400 / 0 / 0, all three whole on a frozen copy from which the final code
  differs in VP9's own files and the version; 48,000 mutants of VP9's seeds; the changed suites on aarch64 under qemu; every step
  of CI's `checks` job in a clean clone without a video tool in reach.

**0.11.2** — cut 2026-12-29. **VP9's key and intra-only pictures are bit-exact**, in every profile: the 470 of libvpx's 314
streams, shown or hidden, are libvpx's sample for sample, and each that a player gets has its published MD5. Bites, each committed as
it landed: the pictures with what holds them to libvpx; what planted faults found; and what a fresh review found. **The outcome
holds.** Inter frames are read and have no picture yet.
- **How it is judged.** A port of the standard's text (`scripts/refs/vp9_pic_ref.py`) makes each picture a sample at a time, and
  found nothing to be read otherwise than it is written. It draws 2,000 streams with coefficients that fit (8.6.2), 3,864 intra
  pictures with every mode, size and neighbourhood, every transform and every way of the filter: drishti, libvpx and the port
  agree on all of them. `tests/vp9_recon.tcyr` asks each small function by itself, at the ends of its range.
- **What planted faults found.** Of 3,042 in the four new files and 1,016 in the decoder's, 215 were seen by no suite at
  first. Those that could matter are seen now: constants of the longest transforms, which a sample's cut had hidden; a filter's
  extremes; a row written below a square; chroma's edges where the frame ends in the middle of its eight samples. The last only
  shows in memory that looks like samples: beside the pattern a suite fills it with no edge is ever filtered.
- **What a fresh review found.** No wrong picture in some 24,400 more, 842 of its streams vpxenc's of odd sizes, segments, filter
  settings, every format and depth; nothing out of place in 319,000 pictures made with every load and store checked, of hostile
  streams from 1x1 to 65,536 a side. What it did find: the pool's memory where sizes change is more than the ADR said, a limit
  counts a frame's samples and not its superblocks' (both said there now, and 0.11.4's), a condition of the standard's on turns
  of 45 degrees that the port did not ask for, and inexact words.
- **Speed.** Not worked on (0.11.4): 3.3 to 3.8 times the cycles of libvpx without SIMD for key frames of 640x360.
- **For 0.11.3**: the loop filter's rules for inter blocks (which level a mode has, edges without coefficients) are written and
  judged by nobody yet; the faults that wait for it are in the gitignored `build/vpx-tools/unseen-0112.txt`.
- **Gates at the cut:** make test 103 suites, 137,689 assertions; fuzz 7,523 over seventeen harnesses; `make conformance-vp9`
  382 / 0 / 0 and `make conformance-vp8` 186 / 0 / 0; `make conformance` 9311 / 0 / 0 / 0, `make conformance-h264` 1263 / 0 / 0
  (`H264_CONF_MEMORY=all`) and `make conformance-h265` 1400 / 0 / 0, all three whole on a frozen copy from which the final code
  differs in the version and a comment; 24,000 mutants of VP9's seeds; the changed suites on aarch64 under qemu; every step of
  CI's `checks` job in a clean clone without a video tool in reach.

**0.11.1** — cut 2026-12-29. **Every VP9 header, and every bool of the tiles, is read as libvpx reads them**: 314 of 314
streams, line for line of a trace that has every header field, 313 million bools with their probabilities, every coefficient,
what is said of each 8x8, the segment maps and the saved probabilities. Bites, each committed as it landed: the reading with
what holds it to libvpx; what planted faults found; and what an independent review found. **The outcome holds.** There is no
picture yet.
- **How it is judged.** A port of the standard's text (`scripts/refs/vp9_ref.py`), written before the Cyrius and held to
  libvpx on 313 of the streams (the last is too long for it), draws 2,000 others for what the 314 do not have: 1,459 things
  between them, every format of the four profiles, up to 16 columns of tiles, references of another size, contexts begun anew
  and left; and 16 more with frames of up to 65,536 samples a side and 64 columns. drishti, libvpx and the port agree on every
  line of all of them, and drishti and libvpx on 1,149 streams of vpxenc's
  with settings drawn at random.
- **A decision.** Behind the last bool of a decoder the standard has nothing but zeros. libvpx and ffmpeg do not ask for it;
  drishti does. Every stream of libvpx's suite keeps to it, and of 6,400 single bits turned 90% are refused with it and 42%
  without. `docs/sources.md` has this and each other place where the text is wrong, silent or stricter than decoders are.
- **What planted faults found.** Of 5,373 small ones 392 were seen by no suite. Those that could matter have tests now: wrong
  headers at the decoder itself, tile columns where they change, references that differ in one thing of their format, vectors at
  the ends of their range, every context of the references for every pair of neighbours. The rest change nothing.
- **What two fresh reviews found.** No stream read wrongly, in some 6,000 more of three generators and 87 encodes of features
  not tried before, held to libvpx; and nothing out of place in 1.6 x 10^10 checked loads and stores. What they did find: an
  intra-only frame by a context that no frame saved stopped the decoder again behind a reset, where it is to be passed over;
  three places where the standard and decoders differ were not on the page; and eight planted faults that nothing saw. One
  changes nothing; the others were in frames wider or higher than any stream has, counts past 16 bits, the limit for frames
  that are not key frames, and memory that runs out: the gate has a section `large` for the first, the suites the rest. The
  gate asks for the code of each refusal too now.
- **Speed.** Neither measured nor worked on: that is 0.11.4's.
- **Gates at the cut:** make test 102 suites, 137,407 assertions; fuzz 7,522 over seventeen harnesses; `make conformance-vp9`
  381 / 0 / 0 and `make conformance-vp8` 186 / 0 / 0; `make conformance` 9311 / 0 / 0 / 0, `make conformance-h264` 1263 / 0 / 0
  (`H264_CONF_MEMORY=all`) and `make conformance-h265` 1400 / 0 / 0, all three whole on a frozen copy from which the final code
  differs in VP8's and VP9's own files and the version; 120,000 mutants of VP9's seeds; VP9's suites on aarch64 under qemu; every
  step of CI's `checks` job in a clean clone without a video tool in reach.

**0.11.0** — cut 2026-12-29. **VP8 decodes: 62 of 62 streams to the MD5 of every picture**, and every one of their 36 million
bools is the one libvpx reads. Bites, each committed as it landed: the decoder with what holds it to libvpx; the pages, the
smoke test and the gate's own checks; and what planted faults and an independent review found. **The outcome holds.**
- **How it is judged.** The 62 streams leave much out (the RFC has rules none of them needs), so a port of the RFC's decoder
  (`scripts/refs/vp8_ref.py`, `vp8_pic_ref.py`) draws others: 2,000 small ones with 637 things between them, 12 of up to
  16,383 samples a side, 840 damaged ones. The port makes every one's bools and pictures itself, and libvpx and ffmpeg judge
  them too but where one is known to read something otherwise than the RFC's decoder (`docs/sources.md`): 1 of the 2,000 rests
  on the port alone.
- **What planted faults and three reviewers found.** No wrong picture of a stream the standard settles, and nothing unsafe in
  1.1 x 10^10 checked accesses. A choice was wrong: where a segment's quantizer index leaves 0..127 the RFC's decoder and
  ffmpeg cut it after the deltas, libvpx before, and libvpx's encoder writes such streams: they lost 16 dB. drishti does as
  libvpx now, against the RFC's source. A damaged inter frame behind a reset stopped the decoder where the page has it passed
  over; a frame whose unused token partitions are empty was refused; the memory was said to be four pictures, and is up to
  five times that where sizes change. Of 4,424 planted faults 295 were seen by no suite, 20 of them faults of the cuts at the
  ends of a range: `tests/vp8_recon.tcyr` holds those now, and `tests/vp8.tcyr` cuts every partition where the last byte that
  counts is. The gate could pass without its run in used memory (the driver says now which it had) and let ffmpeg off for 173
  of 219 streams it reads alike.
- **Speed.** Neither measured nor worked on: that is 0.11.4's.
- **Gates at the cut:** make test 100 suites, 136,781 assertions; fuzz 7,513 over sixteen harnesses; `make conformance-vp8`
  186 / 0 / 0; `make conformance` 9311 / 0 / 0 / 0, `make conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`) and `make
  conformance-h265` 1400 / 0 / 0, all three whole on a frozen copy from which the final code differs in VP8's own files and in
  comments; VP8's five suites on aarch64 under qemu; build / programs / lint / fmt-check / vet / version-check / dist-check /
  dup-check / tools-test exit 0.

**0.10.7** — cut 2026-12-29. **H.265 closes: the P(-1) pass over the line** ([the report](../audit/2026-12-29-h265-p1-audit.md)).
Bites, each committed as it landed: where a stream does not come whole; header and motion rules; speed; the gate, the suites and
CI; the pages; and what the fresh review of all that found. **The outcome holds.**
- **What was found.** 96 findings by twelve auditors and their refuters: 8 of medium weight, 83 low, 5 refuted. No wrong picture
  of a conforming stream and no crash. A seek gave pictures other pictures' times, one damaged slice could cost the rest of a
  stream, joined pieces stopped the decoder or came out in the wrong order. One set of rules replaces five auditors' repairs that
  undid one another: a table in `docs/api.md`, played by `tests/h265_events.tcyr`.
- **What the fresh review found.** 33 more, four of medium weight, two of them this pass's own doing: a new error that threw
  away the rest of the caller's buffer, and an H.264 suite left red by the last bite but one. All repaired. Five wishes for
  leniency were refuted by streams whose only sign of a loss is the strict rule (`tests/h265_told.tcyr`, and
  `tests/h265_events.tcyr` for another SPS inside a sequence): look there before making a rule milder.
- **Speed.** 231 to 202 billion instructions for 0.10.6's twelve streams; 1.01 to 1.05 times libde265's CPU time without its SIMD.
- **Gates at the cut:** make test 95 suites, 136,446 assertions; fuzz 7,494 over thirteen harnesses; `make conformance-h265`
  1400 / 0 / 0; `make conformance` 9311 / 0 / 0 / 0 and `make conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`), all
  whole on a frozen copy of the final code; `make bench-h265` 1.01 of the 1.5 there may be; build / programs / lint /
  fmt-check / vet / version-check / dist-check / dup-check / tools-test exit 0.

**0.10.6** — cut 2026-12-29. **H.265 in half the time.** Bites, each committed as it landed: the sample arithmetic of inter
prediction, the transform and the loop filters, four samples at a time; intra prediction, the coefficients and the second filter
pass; and what an independent review and planted faults found. Over the 147 streams 1.3 times libde265's CPU time without
SIMD, where 0.10.5 took 2.24 (the bar, the user's: 1.5). **The outcome holds.**
- **What the review found.** One defect, of this release's own: packed SAO let a value that nobody wrote reach the sample beside
  it, so that a decoder in a caller's used memory gave other pictures for 75 of 147 streams, without an error. Every check was
  blind to it, for the global heap gives zeros: poisoning fills new kept memory now, and the gate decodes every stream so.
  Beside it 190 million blocks, old functions against new, without a difference. Of 4,450 planted faults six showed something
  no test saw; each has its test. Tools: `build/h265-review-106`.
- **Gates at the cut:** make test 92 suites, 132,513 assertions; fuzz 7,492 over thirteen harnesses; `make conformance-h265`
  1399 / 0 / 0, its `decode` in memory full of garbage too; `make conformance` 9311 / 0 / 0 / 0 and `make conformance-h264`
  1263 / 0 / 0 (`H264_CONF_MEMORY=all`), all whole on a frozen copy of the final code; `make bench-h265` 1.27 of the 1.5 there
  may be; build / lint / fmt-check / vet / version-check / dist-check / tools-test exit 0; every program builds.

**0.10.5** — cut 2026-12-28. **The H.265 decoder is hardened.** Bites, each committed as it landed: pictures held to the hashes
their stream has of them (`src/h265_hash.cyr`); a flush behind an error that gives the whole pictures that waited; seeds, a
corpus fuzzer and damaged streams judged by three other decoders, which found a picture that came out of a flush with nothing
in it, a bite old, and four kinds of damage that streams show and nobody said; a bound on memory that has a proof; and what
two independent reviews found. **The outcome holds.**
- **What the reviews found.** No crash, no access outside a block, no unfinished picture, in nearly 59,000 runs of damaged, joined
  and misused streams. In the decoder: a memory bound that a caller could walk past by moving the size limit; a last picture
  that came out unchecked behind an error; `H265_ERR_NO_IRAP` staying; a conforming level 8.5 stream refused with the words "no
  level has one". In the evidence: 26 of 128 planted faults seen by nothing, four of them past `damaged`, which did not judge
  what a flush adds; a seed named open-gop without a leading picture; a gate that passed with a libde265 that only exits. All
  repaired, each with its test seen red. Tools: `build/h265-review-105/{A,B}`.
- **Gates at the cut:** make test 92 suites, 132,474 assertions (70,454 of them one search for sizes that break the memory bound);
  fuzz 7,492 over thirteen harnesses; `make conformance-h265` 1399 / 0 / 0 (hm 147, ff 147, refs 147, data 147, random 41,
  pictures 147, drawn 41, decode 147, layers 42, order 21, moves 21, x265 164, damaged 17, scope 170); `make conformance`
  9311 / 0 / 0 / 0 and `make conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`), all whole on a frozen copy of the
  final code; build / lint / fmt-check / vet / version-check / dist-check / tools-test exit 0; every program builds. Besides,
  120,000 mutants through the corpus fuzzer with its last oracles, and 350,000 before those.

**0.10.4** — cut 2026-12-28. **H.265 beyond what its suite asks.** Bites, each committed as it landed: a caller's choice of the
highest temporal sub-layer (`h265_decoder_set_highest_tid`), judged by HM's option `-t` over 42 choices of 20 conformance streams
and 4,000 random ones; x265's streams in the gate, 164 clips encoded on the spot and held to what most of four outside
readings make of them; and what an independent review found. **The outcome holds.**
The review found no wrong picture while one choice stands and no crash. It found that a choice raised in mid-stream could meet
an old PPS in silence (every PPS is kept now, whatever its sub-layer), six planted faults no suite saw, and 22 clips of the
new section that were others at every run. All repaired (CHANGELOG).
- **Gates at the cut:** make test 90 suites, 60,006 assertions; fuzz 7,484 over twelve harnesses; `make conformance-h265`
  1382 / 0 / 0 (hm 147, ff 147, refs 147, data 147, random 41, pictures 147, drawn 41, decode 147, layers 42, order 21, moves
  21, x265 164, scope 170); `make conformance` 9311 / 0 / 0 / 0 and `make conformance-h264` 1263 / 0 / 0
  (`H264_CONF_MEMORY=all`), all whole on frozen copies of the final code; build / lint / fmt-check / vet / version-check /
  dist-check / tools-test exit 0; every program builds.

**0.10.3** — cut 2026-12-28. **H.265 decodes Main and Main 10 whole: all 147 conformance streams of version 1, bit for bit.**
Bites, each committed as it landed: HM's P and B slices as numbers, every bin, vector and picture, and a port of the
standard's text that writes such streams at random (`scripts/refs/h265_inter_ref.py`); the slices' data (`src/h265_cu.cyr`),
their motion (`src/h265_mv.cyr`) and their prediction (`src/h265_inter.cyr`), with the gate comparing every slice and picture;
what planted faults showed of the evidence; and what three independent reviews found. **The outcome holds, and more:** 85
streams were due and 147 decode, for what 0.10.4 to 0.10.6 were to add is written in the same clauses. A reference picture
that is not in the buffer is an error (`H265_ERR_MISSING_REF`), and nothing is made up for it.
The reviews found no conforming stream decoded wrongly and no crash. They found a bound on the picture buffer that was none (7
KB took 3.56 GB; there since 0.10.2), x265 streams with three temporal layers shown out of order (they break C.4, and the
other decoders order them), 22 of 393 planted faults that no suite saw, and five ways to have the gate pass a decoder it
had not looked at. All repaired, each with a witness (CHANGELOG).
- **Gates at the cut:** make test 90 suites, 59,506 assertions; fuzz 7,483 over twelve harnesses; `make conformance-h265`
  1176 / 0 / 0 (hm 147, ff 147, refs 147, data 147, random 41, pictures 147, drawn 41, decode 147, order 21, moves 21, scope
  170); `make conformance` 9311 / 0 / 0 / 0 and `make conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`), each whole on a
  frozen copy: AV1's from bite 5, behind which nothing of the library changed but a comment; H.264's from bite 6; H.265's from
  the cut's own tree. build / lint / fmt-check / vet / version-check / dist-check / tools-test exit 0; every program builds.

**0.10.2** — cut 2026-12-28. **H.265 decodes its first pictures: those of I slices, bit for bit.** Bites, each committed as it
landed: HM's pictures in the three states they go through, and a port of clause 8 that makes the same
(`scripts/refs/h265_pic_ref.py`); the pictures (`src/h265_intra.cyr`, `src/h265_itx.cyr`, `src/h265_recon.cyr`,
`src/h265_deblock.cyr`, `src/h265_sao.cyr`), their output in order (`src/h265_dpb.cyr`, held to a port of C.5.2 that HM
agrees with) and the streaming decoder (`src/h265_dec.cyr`), with four sections more of the gate; and what three
independent reviews found. **The outcome holds, and more:** the 14 streams of I slices alone decode to their published MD5
(one of them was 0.10.5's), and every picture of I slices in the 147, 451 of them, tiles, wavefronts and 10 bits among
them, is HM's as constructed, deblocked and offset. At the first P or B slice the decoder stops with "not-yet".
The reviews found no conforming picture made wrongly and no crash from a stream's bytes, but pictures lost at an end of
bitstream, a buffer of any size at a stream's wish (78 KB took 3.43 GB), a picture sent twice decoded twice, and 51 of 323
planted faults that no suite saw, most in the streaming decoder's rarer paths; and a gate that passed a decoder which called
everything "not-yet". All repaired, each with a witness (CHANGELOG).
- **Gates at the cut:** make test 88 suites, 57,576 assertions; fuzz 7,482 over twelve harnesses; `make conformance-h265`
  1155 / 0 / 0 (hm 147, ff 147, refs 147, data 147, random 41, pictures 147, drawn 41, decode 147, order 21, scope 170);
  `make conformance` 9311 / 0 / 0 / 0 and `make conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`), all whole on one
  frozen copy of the final code; build / lint / fmt-check / vet / version-check / dist-check / tools-test exit 0; every
  program builds.

**0.10.1** — cut 2026-12-28. **H.265's I slices are read to their last bit, as HM reads them.** Bites, each committed as it
landed: HM's slice data as words, and a port of the standard's text that reads such data and writes them at random
(`scripts/refs/h265_data_ref.py`); CABAC, residual coding and the slice segment data (`src/h265_cabac.cyr`,
`src/h265_residual.cyr`, `src/h265_cu.cyr`) with two sections of the gate; and what three independent reviews found.
**The outcome holds:** all 1,062 slice segments of I slices in the 147 streams, tiles, wavefronts and dependent segments
among them, equal HM's reading in every bin with its range and in every level, mode, QpY, SAO parameter and PCM sample.
The reviews found no conforming slice read wrongly and no crash from a stream's bytes, but memory without bound under
pictures that grow, damage called by the wrong name or passed over, a gate that did not mind its driver's errors, and 27
planted faults that no suite saw, most in what must be refused. All repaired, each with a witness. What comes out are
records a CTU at a time; no picture is decoded yet: 0.10.2 makes the first.
- **Gates at the cut:** make test 86 suites, 51,714 assertions; fuzz 7,485 over eleven harnesses; `make conformance-h265`
  799 / 0 / 0 (hm 147, ff 147, refs 147, data 147, random 41, scope 170); `make conformance` 9311 / 0 / 0 / 0 and
  `make conformance-h264` 1263 / 0 / 0 (`H264_CONF_MEMORY=all`) on a copy with this version number, after which only
  H.265's files, tests and documents changed; build / lint / fmt-check / vet / version-check / dist-check / tools-test
  exit 0; every program builds.

**0.10.0** — cut 2026-12-28. **H.265 begins: every header read, on a gate that cannot lie.** Six bites, each committed as
it landed: the unit scanner, emulation prevention and trace moved to the core, for both families (`src/nal.cyr`,
`src/trace.cyr`); the parameter sets whole (`src/h265_ps.cyr`); every slice segment header under the sets its picture has,
and the picture hash (`src/h265_slice.cyr`, `src/h265_sei.cyr`); order counts, reference picture sets and lists as numbers
(`src/h265_dpb.cyr`); the 170 streams of the later versions, 68 refused by name; and what three independent reviews found.
**The outcome holds:** 1,473,536 header elements of the 147 streams of version 1 equal HM's reading and ffmpeg's as far as
that goes, and the reference logic equals a port written from the standard, itself equal to HM's log of 9,235 pictures. The
reviews found no element read wrongly and no crash from a stream's bytes, but conforming streams refused whole (a Main
stream with an idle screen content extension, a predicted reference set past the picture buffer), streams read under the
wrong sets, state that a caller could lose, and 20 planted faults that no test saw. All repaired, each with a witness.
No picture is decoded yet: 0.10.1 parses the slices' data, 0.10.2 shows the first. **CI tests each codec by itself** (the
user's wish, 2026-12-28): a job each for core, AV1, H.264, H.265 and VP8/VP9 beside one for the checks.
- **Gates at the cut:** make test 84 suites, 51,002 assertions; fuzz 7,468 over ten harnesses; `make conformance` 9311 / 0 / 0 / 0;
  `make conformance-h264` 1263 / 0 / 0 with every in-scope vector in bounded memory (`H264_CONF_MEMORY=all`);
  `make conformance-h265` 611 / 0 / 0 (hm 147, ff 147, refs 147, scope 170). All whole, on the final code; bench / build / lint /
  fmt-check / vet / version-check / dist-check / dup-check / tools-test exit 0; every program builds.

**0.9.8** — cut 2026-12-28. **The closed line audited, repaired and made faster: H.264's P(-1) pass, as 0.8.12 was
AV1's.** Nine bites, each committed as it landed: the roadmap past v1.0; eight exact speed changes; the repairs of 84
audit findings in four lanes (the decoder, the encoder with the macroblock layer, the core with AV1's changes, the tools
and documents); and the repairs of 50 more from six fresh reviewers (`docs/audit/2026-12-28-h264-p1-audit.md`). No wrong
picture of a conforming stream, no crash on hostile input and no illegal stream had shipped; what had: AV1's IVF files
with the timebase upside down, streams refused that others play (x264's I_PCM under CABAC, streams joined end to end, 8K
drained once an access unit), a few forbidden streams decoded wrongly without a word, null handles followed, and gates
that could pass having judged nothing. H.264 decodes in 35% to 40% fewer instructions and encodes in 29% to 52% fewer,
the same bytes. **What changes for a caller:** a decode begins at an IDR picture, null handles are errors, the text
functions return a `cstring`, `h264_decoder_sps` is new, and some twenty functions nobody called are gone (CHANGELOG).
- **Gates at the cut:** make test 81 suites, 48,630 assertions; fuzz 7,457 over eight harnesses; `make conformance` 9311 / 0 / 0 / 0;
  `make conformance-h264` 1263 / 0 / 0 (trace 109, fftrace 205, refs 129, rewrite 206, decode 206, memory 102, gen 59, enc 99,
  rate 26, matrix 96, bd 11, invalid 15), every in-scope vector in bounded memory (`H264_CONF_MEMORY=all`). Both gates whole,
  on the final code; bench / build / lint / fmt-check / vet / version-check / dist-check / dup-check / tools-test exit 0; every
  program builds.

**0.9.7** — cut 2026-12-27. **H.264 closes: a target bitrate, within the level's limits on bits.** Four bites, each
committed as it landed, and the arc-end audit: the rate controller AV1 had is the core's (`src/rc.cyr`); H.264's encoder
codes to a target (VBR, CBR through a buffer, CQ) with every access unit within what A.3.1 allows its level
(`src/h264_rate.cyr`), coding a picture again when it must and bare when nothing else fits; its streams are held over 96
geometries and fuzzed; `docs/api.md` and `docs/benchmarks.md` cover the family. Four independent reviews
(`docs/audit/2026-12-27-h264-arc-end.md`) found no stream that breaks the standard and no crash, but a buffer's account
that did not survive a change of target, size or mode (AV1's too), a short CBR buffer stuck at a fifth of its target, a
debt after fixed-QP pictures that froze the picture for as long, and claims that were not so. All repaired, each with a
witness; and two old faults of AV1's, an allocation failure that crashed its rate-controlled encoder among them.
**The outcome holds:** reachable targets are met within 0.6% on steady footage, every stream of the gate decodes to the
reconstruction in ffmpeg, openh264 (below level 6) and drishti.
- **Gates at the cut:** make test 78 suites, 47,014 assertions; fuzz 7,456 over eight harnesses; `make conformance` 9311 / 0 / 0 / 0;
  `make conformance-h264` 1257 / 0 / 0 (trace 109, fftrace 205, refs 129, rewrite 206, decode 206, memory 102, gen 57, enc 97,
  rate 26, matrix 96, bd 11, invalid 13), every in-scope vector in bounded memory (`H264_CONF_MEMORY=all`). Both gates whole,
  on the final code; bench / build / lint / fmt-check / vet / version-check / dist-check / dup-check exit 0; every program builds.

**0.9.6** — cut 2026-12-26. **The toolchain (cyrius 6.7.24), and drishti inside a caller's allocation scope.** No H.264
work: the arc's close moves to 0.9.7. Since cyrius 6.7.19 a program can send every `alloc()` to an allocator of its own
and reuse the memory; drishti's lazily built tables, and what an instance or a writer grew by, went with it. The tables
are the process's own now (`dr_alloc_process`: two chunks of the freelist heap), and an instance grows in the allocator
it was made in, whatever scope is open when it is called (`dr_alloc_home`, `dr_alloc_grow`; ADR 0002's amendment). The
bundle needs cyrius 6.7.19 or newer. No picture and no stream changes.
- **Gates at the cut:** make test 77 suites, 46,681 assertions; fuzz 7,448; `make conformance` 9311 / 0 / 0 / 0;
  `make conformance-h264` 1135 / 0 / 0, with every decode case in bounded memory (`H264_CONF_MEMORY=all`). Both gates whole,
  on the final code.

**0.9.5** — cut 2026-12-20. **H.264: inter frames others decode, smaller than openh264's.** Three bites, each committed as
it landed (the user tags): the P macroblock writer (`src/h264_mbw.cyr`), the parser's inverse on all 8,817 CAVLC P slices
of the corpus; P pictures (`src/h264_me.cyr`, `src/h264_enc_p.cyr`): key frames at an interval or on demand, 1 to 8
references, a motion search to quarter samples, every partition, all by rate and distortion within the level's limits on
motion vectors; and the cut, three independent reviews. They found no illegal stream and no reconstruction a decoder does
not give, but macroblock writers that took four kinds of record they promise to refuse, vectors at level 6 longer than
E.2.1 advises, and evidence with holes: 17 planted faults that every test and the gate let through, five of which broke a
limit or a decoder's picture. All repaired, each with a witness. **The outcome holds:** every stream of the gate decodes to
the encoder's reconstruction in ffmpeg, openh264 and drishti, every decision equals the independent Python encoder's, and
the gate measures the compression: 21.8% fewer bits than openh264 at its highest complexity over five clips (one
reference; luma BD-rate), 6.9% fewer than x264 medium. Not promised before 0.9.7's rate control: a level's limits on bits.
- **Gates at the cut:** make test 76 suites, 46,420 assertions; fuzz 7,448; `make conformance-h264` 1135 / 0 / 0
  (with every decode case in bounded memory); `make conformance` 9311 / 0 / 0 / 0 on bite 2's tree, whose AV1 and shared
  sources the cut leaves alone but for the version number.

**0.9.4** — cut 2026-12-19. **H.264: drishti emits streams others decode.** Four bites, each committed as it landed (the
user tags): the writers (`src/h264_hdrw.cyr`, `src/h264_mbw.cyr`, the CAVLC block writer), each the exact inverse of its
parser on the whole JVT corpus; the forward transforms, the quantiser and the encoder (`src/h264_ftx.cyr`,
`src/h264_enc.cyr`): Constrained Baseline intra pictures, every choice by rate and distortion; 29% fewer instructions for
the same bits; and the cut, three independent reviews. They found no crash in valid use, but a picture at QP 49 to 51 whose
saturated blocks broke 8.5.12's 16-bit rule, so that ffmpeg and openh264 showed another sample than the reconstruction; a
level that ignored A.3.1's shortest time between pictures; a search that stopped too early; the last reconstruction, given
back as a source, coding a black picture; and writers that took records they promise to refuse. All repaired, each with a
witness. **The outcome holds:** every stream of the gate decodes to the encoder's reconstruction in ffmpeg, openh264 and
drishti, and every decision equals an independent Python encoder's, bit for bit. Not promised before 0.9.7's rate control:
a level's limits on bits.
- **Gates at the cut:** make test 74 suites, 46,130 assertions; fuzz 7,448; `make conformance-h264` 1070 / 0 / 0
  (trace 109, fftrace 205, refs 129, rewrite 206, decode 206, memory 102, gen 57, enc 43, invalid 13; the memory section
  over every in-scope vector); `make conformance` (AV1) 9311 / 0 / 0 / 0 on e1f187b (no AV1 or shared source has changed
  since but the version number); bench / build / lint / fmt-check / vet / version-check / dist-check / dup-check exit 0;
  dist stamped 0.9.4; every program builds.

**0.9.3** — cut 2026-12-19. **H.264: High decodes, and the decoder is hardened.** Six bites, each committed as it
landed (the user tags): the 8x8 transform's syntax under both coders, held to six FRExt traces; Intra_8x8, the 8x8
transform, scaling matrices and the 8x8 deblocking edges; the memory bound and every parse range held at both ends;
hostile streams (13 judged seeds, corpus-guided fuzzing, 520 invalid streams against ffmpeg, every allocation failed
in turn; `h264_decoder_reset`, `h264_decoder_set_frame_size_limit`); speed (new module `src/h264_inter.cyr`; P
pictures in 10.3 times fewer instructions, B in 8.3); and the cut, three independent reviews. The reviews found no
decoding defect and no reachable crash, but a legal stream ending in zero bytes losing its last picture, a memory
claim too strong for pictures that grow, 14 mutants no suite killed and a gate that passed runs judging nothing; all
repaired, each with a witness. **The outcome holds: decode is done.** Every in-scope vector of the JVT suite decodes
every frame bit-exact to JM (102 streams), and every other one is refused with its reason.
- **Gates at the cut:** make test 70 suites, 45,575 assertions; fuzz 7,448; `make conformance-h264` 821 / 0 / 0 in 10
  minutes (trace 109, fftrace 205, refs 129, decode 206, memory 102, gen 57, invalid 13, the memory section over every
  in-scope vector); `make conformance` (AV1) 9311 / 0 / 0 / 0, in two runs (the CHANGELOG says which part ran on which
  tree); bench / build / lint / fmt-check / vet / version-check / dist-check / dup-check exit 0; dist stamped 0.9.3;
  every program builds.

**0.9.2** — cut 2026-12-18. **H.264: Main decodes.** Six bites, each committed as it landed (the user tags): CABAC
and I slices (new module `src/h264_cabac.cyr`, its tables read from the spec by `scripts/refs/h264_cabac_ref.py` and
checked against ffmpeg's); CABAC P slices and explicit weighted P prediction; B slices parsed under both coders with
RefPicList1; B pictures decoded (direct prediction spatial and temporal over each reference picture's kept motion,
both lists' motion vectors, bi-prediction, the bS of B edges); weighted B prediction (implicit and explicit); and the
cut, three independent reviews in worktrees of their own, which found no pixel-level deviation and no reachable crash
but evidence missing — a size limit whose removal would overrun a table, the co-located picture's list-1 motion, a
long-term RefPicList1[ 0 ], direct_8x8_inference_flag 0, a frame's Min( top, bottom ) order count, range edges — each
now held by a test that kills its mutant; and an I_PCM alignment bit of 1 now refused. **The outcome holds:** every
in-scope Main vector of the JVT suite decodes every frame bit-exact to JM (79 vectors `all`), every CABAC and B slice
of the corpus parses as JM's traces say, and 47 x264 / openh264 encodes match their judges; B pictures are judged by
ffmpeg (one thread) and GStreamer's Vulkan decoder, openh264 not decoding them as the spec says, ffmpeg departing
from it in two documented places. The in-scope streams drishti cannot finish yet need the 8x8 transform or a scaling
matrix (0.9.3).
- **Gates at the cut:** make test 69 suites, 44,687 assertions, 257 s; fuzz 7,442 (families: 14,988 H.264 slice headers, 1,216
  pictures, 0 oracle failures); `make conformance-h264` 690 / 0 / 0 in 12.1 minutes (trace 103, fftrace 205, refs
  129, decode 206, gen 47); `make conformance` (AV1) 9311 / 0 / 0 / 0 in 43 minutes; bench / build / lint /
  fmt-check / vet / version-check / dist-check / dup-check exit 0; dist stamped 0.9.2; every program builds.

**0.9.1** — cut 2026-12-16. **H.264: Constrained Baseline decodes.** Four bites, each committed as it landed (the
user tags): the P macroblock layer, held symbol by symbol to JM's traces; reference pictures (marking with every
mmco, long-term references, the gaps in frame_num, RefPicList0 with its modifications, C.4's output-order buffer),
held by the gate's new `refs` section to a spec-literal port (`scripts/refs/h264_refs_ref.py`) and the port to
ffmpeg's decoder; P pictures (motion vectors 8.4.1, quarter- and eighth-sample prediction 8.4.2.2, constrained intra
prediction beside inter macroblocks, the inter edges' bS); and the cut, three independent reviews in worktrees of
their own whose findings were repaired: an out-of-bounds read (an IDR picture with nal_ref_idc 0 kept the old
references, and a P picture then predicted from a smaller frame), three resource bombs (gap inference O(gap) per
picture, every picture of a buffer held until the push returned, kept per-slice tables), a regression of bite 2 (the
end-of-stream flush releasing too few pictures), and a gate hole (a refs case with an empty trace skipped silently).
**The outcome holds:** every in-scope Constrained Baseline vector of the JVT suite decodes every frame bit-exact to
JM (40 vectors `all`), and 16 x264 / openh264 Baseline P encodes match ffmpeg and openh264; every in-scope stream
drishti cannot finish yet is refused `not-yet` at the first slice that needs B slices, CABAC, weighted prediction,
the 8x8 transform or a scaling matrix. API change: `h264_decoder_push_annexb` takes an `out_used` argument and stops
after the unit that leaves a picture ready.
- **Gates at the cut:** make test 68 suites, 44,363 assertions, 253 s; fuzz 7,442 (families: 8,790 H.264 slice
  headers, 746 pictures, 0 oracle failures); `make conformance-h264` 673 / 0 / 0 in 9.4 minutes (trace 103, fftrace
  205, refs 129, decode 206, gen 30); `make conformance` (AV1) 9311 / 0 / 0 / 0 in 43 minutes; bench / build / lint
  / fmt-check / vet / version-check / dist-check / dup-check exit 0; dist stamped 0.9.1; every program builds.

**0.9.0** — cut 2026-12-15. **H.264's first pictures.** The H.264 arc (0.9.x) began at the scope the user set,
openh264 parity (progressive 8-bit 4:2:0 Constrained Baseline / Main / High; everything else refused with a reason),
with a budget of about a dozen batches, two dozen at most. Five bites, each committed as it landed (the user tags):
the gate first and the header layer (`make conformance-h264`: the JVT suite of ITU-T H.264.1 against its own traces,
ffmpeg's header trace and JM's output, and x264 / openh264 encodes where ffmpeg and openh264 agree); the I-slice
macroblock layer and CAVLC, held symbol by symbol to JM's decoder traces; intra reconstruction, picture order count
and cropped output; the deblocking filter; and the cut, three independent reviews in worktrees of their own whose
findings were repaired (a heap overrun in a table fill, a picture released out of its place after a stop, a gate
that passed a crashing refusal case, a 910 MB picture from a 32-byte SPS) and whose test gaps were closed. **The
outcome holds:** every CAVLC intra picture in scope decodes bit-exact to JM (9 JVT vectors every frame, 45 more their
leading intra pictures, 14 generated encodes); every in-scope stream drishti cannot finish yet is refused `not-yet` at
the first slice that needs P / B slices, CABAC, the 8x8 transform or a scaling matrix.
- **Gates at the cut:** make test 68 suites, 44,052 assertions, 267 s; fuzz 7,442; `make conformance-h264` 528 / 0 /
  0 in 9 minutes; `make conformance` (AV1) 9311 / 0 / 0 / 0 in 45 minutes; bench / build / lint / fmt-check / vet /
  version-check / dist-check / dup-check exit 0; dist stamped 0.9.0; every program builds.

**0.8.12** — cut 2026-12-13. **Past AV1's dozen, by the user's decision:** a final P(-1) pass over the
closed AV1 line (the first-party standard's audit, hardening, refactor and optimization sweep) before the H.264 arc.
The audit: seven auditors in worktrees of their own (stream parse and the decoder API, block decode, reconstruction
and post-filters, the encoder and its API, the shared core and the other families' parsers, refactor and test quality,
measured optimization), then two refuting verifiers: 88 findings, all confirmed (1 critical, 5 high, 20 medium, 62
low), repaired in bites, each code repair's regression test failing on the unrepaired code first. The report:
[`docs/audit/2026-12-12-audit.md`](../audit/2026-12-12-audit.md). Bites, newest first (each committed as it landed,
under the user's 0.8.11 permission; the user tags):
- **Gates at the cut:** make test 62 suites, 43,116 assertions (+2,470 since 0.8.11), 268 s; fuzz 7,439 over six
  harnesses (+5); bench / vet / lint (133 targets) / fmt-check / version-check / dist-check / dup-check exit 0; dist
  stamped 0.8.12; all seven programs build; the decode check (242 published vectors + 49 streams + 3 natural) on
  every frame; conformance on the final code 9311/0/0/0 in 50 minutes, 16 cases at a time (126 at 0.8.11);
  bench-codecs every check held (run before REV-DEC-5's repair, which none of its streams reaches). Four passes: the
  first two failed fmt-check, test (two stale tests) and lint (a long comment); the third was clean until the docs
  check found REV-DEC-5; after its repair, conformance and every gate again.
- Bite 8 (the cut), **the fresh review's repairs**: two reviewers with none of the audit's conclusions, each followed
  by a refuting verifier, found 9 (REV-DEC-1..4, REV-ENC-1..5; the audit's own ENC-n are other findings), all
  repaired, and a check of the cut's docs against the code a tenth (REV-DEC-5). A changed sequence header no longer
  has to start at a shown key frame (bite 3's rule, which refused streams libaom and dav1d both decode): any key
  frame, or an intra-only frame, starts the new sequence, and the change forgets every reference slot, its record
  and its frame (REV-DEC-5: the first repair kept the frames, so `show_existing_frame` of a slot the new sequence had
  not refilled showed the old sequence's picture); a frame waiting for its tile groups is dropped, not latched as
  `AV1_ERR_BAD_SEQ`. The invalid-stream gate scores a unit libaom decodes (`.res` 0) that drishti refuses, up to
  libaom's first failing unit, as REGRESSED. `scripts/dup-check.sh` parses enums by brace; `make lint` fails on
  lint's exit status; `av1_encoder_encode_ivf` checks the whole clip before coding; the inter suite's children have
  alarms.
- Bite 7, **the second optimization round**: prediction (MC kernel and gather, warp, scaled MC, superres, intra),
  entropy and coefficients (a windowed symbol decoder, contexts once a block, u16 pre-carry, a byte-step bit
  writer), frame-level (the motion field once a frame, `dr_fill` for byte-loop memsets, the encoder's CDEF search
  once an 8x8, CDEF's interior kernel). Against 0.8.11: decode 5.02-6.42x fewer instructions on the natural streams,
  encode 1.97-2.41x, every stream identical. Gates: make test 62 suites 43,066 in 433 s; fuzz 7,439; conformance
  subset 1,915/0/0/0.
- Bite 6, **one definition of each shared thing**: `dr_fill8` / `dr_fill19` / `dr_fill22` for ten table-fill
  copies; five enum members defined twice reduced to one; `scripts/dup-check.sh` (functions AND enum members; `make
  lint`, `make dup-check`, `make test-all`, CI); `av1_tile_limits` / `av1_gm_param_prec` shared by the header parser
  and writer; test seams marked. Gates: make test 62 suites 42,401; fuzz 7,439; header-rewrite / GM / tile conformance
  subset 375 matched.
- Bite 5, **gates that did not gate, test gaps closed, the suites inside CI's limit**: `programs/smoke.cyr` compiles
  and runs `dist/drishti.cyr`; `make dist-check`; `make test-all` = version-check dist-check build test fuzz; CI runs
  version-check, the dist check, the smoke binary and `make fuzz`; lint / fmt cover the harnesses; `make vet` audits
  `src/main.cyr`; `av1_enc_comp` / `_key` / `_inter` batched and parallel (235 -> 108 s, 146 -> 93 s, 135 -> 107 s,
  assertions unchanged). Gates: make test 62 suites 42,401; fuzz 7,439.
- Bite 4, **the decoder refuses what libaom and dav1d both refuse, and the encoder keeps its contract**: reference
  slots holding no frame or another format, frame ids, unshowable frames, a dead tile stopping at its next superblock
  (10.5 s / 699 MB -> 0.09 s / 121 MB); the encoder refuses a sample above the bit depth (an out-of-bounds write into
  its arena, the audit's one critical), keeps the last picture's record across a refusal, bounds its rate budget;
  writers refuse what they would write as something else. New suite `tests/av1_refuse.tcyr`. Gates: make test 62
  suites 42,350; fuzz 7,439; decode / invalid / reproducer / SVC / GOP conformance 2,264/0/0/0, encoder 104/0/0/0.
- Bite 3, **the decoder's memory bound made true** (ADR 0002 amended): the pool regrows an idle frame and the arena
  replaces a small chunk, geometrically; the OBU walk allocates nothing; header parses and every tile after a frame's
  first released (`dr_arena_mark` / `dr_arena_release`); film grain stripes grow geometrically; `dr_frame_new`'s
  border capped (`DR_FRAME_MAX_BORDER`, 256) and the arena's rounding wrap closed (`DR_ALLOC_MAX`); a changed sequence
  header must start at a shown key frame; `av1_decode_obus` is the decoder's own walk. Gates: make test 61 suites
  41,719; fuzz 7,439; the memory / invalid / LST / SVC / reproducer / OOM conformance subset 1,251/0/0/0.
- Bite 2, **the H.264, H.265, VP8 and VP9 parsers hardened, and fuzzed**: the bool decoder's end of buffer at VP9
  9.2's BoolMaxBits (a tight partition was refused); one dimension cap, `DR_FRAME_MAX_DIM`, for every family; the
  H.264 final emulation-prevention byte; VP9 / VP8 / H.265 header refusals libvpx and the H.265 spec make; new fuzz
  harness `tests/families.fcyr`. Gates: make test 61 suites 41,451; fuzz 7,439 over six harnesses; lint / fmt / vet /
  version / distlib --check OK.
- Bite 1, **the loop filters and the inverse transform** (CDEF, loop restoration, deblocking, the 2D inverse
  transform, rewritten exact): decode takes 2.93-3.88x fewer instructions on the natural 352x288 streams; held by
  two new spec-literal ports (`scripts/refs/loopfilters_ref.py`, `itx_ref.py`) driving the production functions;
  the LR and deblocking coverage guards; `scripts/profile.py`, a ptrace sampling profiler over `CYRIUS_SYMS`. Gates:
  make test 61 suites 41,265; fuzz 7,434; lint / fmt / vet / version / distlib --check / bench OK; the 242 published
  vectors + 49 streams bit-exact.

**0.8.11** — cut 2026-12-07. **AV1 CLOSES**: the last of the dozen releases the AV1 line was given (0.8.0–0.8.11),
round-trip clean on both lanes, documented, benchmarked and audited. The user lets each bite be committed as it lands
and tags the release. Bites, in the CHANGELOG newest first: 1 the encoder at every size and in every format the
decode lane covers (`f8c53df`); 2 encode-side fuzzing, `tests/av1_enc.fcyr` (`c1faae2`); 3 `docs/api.md`
(`67da69f`); `NOTICE.md`, the code adapted from libaom, rav1e and dav1d with their licences (`15e25de`, the user's
decision: attribution, no BSD terms on drishti); 4 benchmarks against dav1d, aomdec, aomenc and rav1e,
`docs/benchmarks.md` (`d6fe2a9`); 5 the reconciliation and the arc-end audit (the cut).
- **Gates at the cut:** make test 61 suites, 40,646 assertions (+4 since 0.8.10), 789 s; fuzz 7,434 (+5); bench /
  vet / lint / fmt / version-check / distlib --check OK; dist regenerated (stamped 0.8.11; the copy committed with bite
  5 was stale, refused by `distlib --check`); all seven programs build; no duplicate function names; `make conformance`
  9311/0/0/0 on the cut tree in 126 min, 16 at a time (+210, bite 1's cases); acceptance natural +3.77% / −36.25%,
  testsrc2 −7.25% / −70.84%.
- **The arc-end audit** (four read-only agents: the public docs, the plan and state docs, the release notes, the source
  comments with their spec citations; then two fixing agents): overstated or stale claims in every doc (17 in the public
  docs, 13 in the release notes, about 11 groups in the plan and state docs), each fixed by hand; stale notes in about
  30 modules and about 150 wrong spec citations (91 a chapter numbered by the spec's file name, one too high), fixed in
  49 files and checked comment-only by stripping comments and strings and comparing the code with the last commit; three
  malformed streams refused `DR_ERR_UNSUPPORTED` (a valid stream outside drishti's scope), now the corrupt-frame codes
  libaom gives them — a tile group that does not start at the next tile `DR_ERR_BAD_HEADER`, a `primary_ref_frame` slot
  with no saved CDFs `AV1_ERR_BAD_FRAME` at the tile inherit and at the frame-end save — each site mutation-verified; a
  test (`tests/av1_decode.tcyr`) that from 0.7.116 passed on `av1_decode_frame`'s no-DPB refusal and never reached the
  inherit it named, now split into both; fuzz check 9017 (`av1_encoder_set_frames_left` negative) and `FZ_ONLY`'s count
  fixed. Not edited: CLAUDE.md (the user's).

**0.8.10** — cut 2026-12-06 (the user's git). The fifth encode batch: a target bitrate is HIT (VBR, CBR, CQ), and
the tools libaom's good quality speed 6 had that drishti lacked — key frames at an interval and at scene cuts,
palettes, intra block copy, eighth-sample vectors, the trellis, a local warp's refined vector, global motion — with
the encoder's memory bounded and `make conformance` run side by side. Twelve bites, listed in the CHANGELOG newest
first; committed as `c1d2538`, `dd9f5cf`, `9e7fc14`, `6adc98c`, `6eb8572`, `c3f7d57`, `ee1f2ff`, `21b2c14`, `5a1dce2`,
`9166962` + `85509f7`, `b415c55` (the runner and bite 11), `e945b4e` (bite 12) and `4bb4b63` (the acceptance bars).
Against libaom 3.15.3 deciding everything: natural pictures +3.77% against `aomenc --cpu-used=8` (+14.79% at 0.8.9)
and −36.25% against `--rt`; testsrc2 −7.25% and −70.84%.
- **Gates at the cut:** make test 61 suites, 40,642 assertions (+3,669 since 0.8.9; eight new suites), 780 s; fuzz
  7,429; bench / vet / lint / fmt / version-check / distlib --check OK; dist regenerated (stamped 0.8.10); all five
  programs build; no duplicate function names; `make conformance` 9101/0/0/0 on the cut tree in 99 min, 16 at a time.
- **The conformance runner** (`scripts/conformance.sh`): `CONFORMANCE_JOBS=N` cases at a time (default the core
  count), each in a directory of its own (`build/conformance/par/cK`), printed in the script's order with its counts
  added as the cases before it finish — a parallel run prints a serial run's lines; `CONFORMANCE_ONLY=<ERE>` runs only
  the cases whose name (function and arguments) matches; `CONFORMANCE_LIST=1` lists the names (with a filter, the ones
  it would run). `rdcase`'s curve reuse moved to files and waits for the case computing the curve; the OOM section, the
  generated corpus and the committed reproducers' header group run in the script's shell (`M`); the header tail waits
  for every case before it (`B`). A case that does not finish is REGRESSED; timeouts are three times longer at N > 1.
  895 steps. On an export of `85509f7` an unfiltered run 16 at a time printed exactly the serial run's 1,820 lines
  (8777/0/0/0) in 63 min, against 241 serially (that run shared the machine with bite 11's tests for part of it).
- **The acceptance bars re-set** (after bite 12; `scripts/conformance.sh` ACC_CASES): each the measured value
  rounded outward to a multiple of 5 — natural pictures +5% against `aomenc --cpu-used=8` (was +25%; measured
  +3.77%) and −35% against `--rt` (was −15%; −36.25%), testsrc2 −5% (was +5%; −7.25%) and −70% (was −55%; −70.84%).
  The aomenc is libaom 3.15.3; an upgrade re-measures them. The four cases pass alone, and a canary bar at −71 fails:
  "REGRESSED (BD-rate -70.84%, not at most -71%)".
- Bite 12, **global motion** (`AV1ENC_DECIDE_GM`, 16777216; everything is 33554431; new module `src/av1_enc_gm.cyr`,
  `av1_egm_*`; [ADR 0006](../adr/0006-global-motion-libaoms-estimate-in-ieee-doubles.md)): each inter picture's
  models are libaom's good quality speed 6 estimate — DIS optical flow on an 8-bit luma pyramid, FAST-9 corners on
  level 2, each corner's correspondence, RANSAC ROTZOOM, and the error advantage test over the inliers' 32x32 blocks —
  against the inter decision's nearest one or two references, kept models coded and every GLOBALMV block of 8x8 or
  more warped by them. Computed in IEEE doubles in libaom's order (drishti's first floating point; Cyrius's f64
  builtins are IEEE's, probed), estimated once a picture and set on every header built for it. `scripts/refs/
  gm_ref.py` holds every stage to libaom's compiled code (`gm_libaom.c`, `AOM_SIMD_CAPS_MASK=0`): 13 pyramids, 12 FAST
  images, 31 estimates, 5 capped corner lists, 9 segment maps, 265 RANSACs and 300 conversions equal, every double to
  the bit. −1.20% on the acceptance clip, −2.78% bus, 0 soccer, −0.55% the testsrc2 pan, −14.69% a turned and zoomed
  natural picture (libaom's own −1.09% / −3.66% / 0). Suite `av1_enc_gm` 430; 95 mutants, 93 killed, 2 equivalent.
  enc-check `GM` and INTER `gmframes` / `gmcells`; conformance `_zoom` and `rdcase` KIND 420nz.
  Gates: make test 61 suites 40,642 (775 s; `av1_enc_gm` alone 32 s, 0.13 GB); fuzz 7,429; bench / vet / lint /
  fmt / version-check / distlib --check OK; dist regenerated; conformance 9101/0/0/0 in 106 min, 16 at a time (+186:
  +63 the eleven global motion cases, +123 the three RD cases); RD −1.20 / −0.55 / −14.69 against −1 / 0 / −10;
  acceptance natural +3.77% / −36.25%, testsrc2 −7.25% / −70.84%; encode time unchanged (the acceptance clip at
  q120: 234.5 s against 235.6 s).
- Bite 11, **a local warp's NEWMV refined** (`AV1ENC_DECIDE_WARP_REFINE`, 8388608, with the motion modes; everything
  is 16777215; in `src/av1_enc.cyr`, `av1_enc_wr*`): libaom's `av1_refine_warped_mv` (a diamond of eighth samples, a
  quarter without high precision, at most 8 steps; each vector weighed by its warp's luma variance plus `mv_err_cost`,
  inside libaom's subpel limits) before a NEWMV's local warp is tried; the refined vector trialled beside the unrefined
  and kept by RD. `scripts/refs/warp_refine_ref.py` holds the loop (its text extracted from libaom's `mcomp.c`), the
  variance, the limits and `mv_err_cost` to libaom's own code: 8101 cases equal. −3.42% on the acceptance clip, −0.32%
  bus, −0.42% soccer, −0.11% the testsrc2 pan (libaom's own −3.32% / −0.33% / −0.22%). Suite `av1_enc_wr` 82; 44
  mutants, 36 killed, 8 survivors classified (CHANGELOG). enc-check `WARPREF ... unfit=` (0 the only right answer).
  Gates: make test 60 suites 40,212 (750 s; `av1_enc_wr` alone 12 s, 0.06 GB); fuzz 7,429; bench / vet / lint /
  fmt / version-check / distlib --check OK; dist regenerated; conformance 8915/0/0/0 in 81 min, 16 at a time (+138:
  +76 the eleven refinement cases, +62 the two RD cases); RD −3.42 / −0.11 against −2.5 / 0; acceptance natural
  +5.10% / −35.44%, testsrc2 −6.72% / −70.59%.
- Bite 10, **the trellis** (`AV1ENC_DECIDE_TRELLIS`, 4194304; everything is 8388607; new module
  `src/av1_enc_trellis.cyr`): libaom's FP quantizer (the nearest level) and `av1_optimize_txb` on every transform block
  of every frame but a lossless one, in every RD trial, at libaom's good-quality settings, each symbol costed by the
  estimator; all_zero and dc_sign at the decoder's contexts through an overlay of the pass's earlier transform blocks,
  checked against the stream by the symbol writer (`enc-check` TRELLIS `ctx_bad`, 0 everywhere). `scripts/refs/
  trellis_ref.py` transcribes it over the spec's scans and contexts and holds it to libaom's own compiled
  `av1_optimize_txb` (`trellis_libaom.c`): 3000 random blocks equal. −3.73% on the acceptance clip, −3.25% bus, −4.11%
  soccer (libaom's own −3.16% / −3.05% / −3.33%); +1.31% on the testsrc2 pan, where libaom's gains −0.27% — chroma,
  cause open. libaom's speed-6 arrangement (final pass only) −1.54% / +0.66%. Suite `av1_enc_trellis` 153; 42 mutants,
  40 killed, 1 equivalent, 1 held by conformance (the natural RD bar). Next: "WORK TO BE DONE" under In-flight / next.
  Gates: make test 59 suites 40,130 (707 s; `av1_enc_trellis` alone 45 s, 0.15 GB); fuzz 7,429; bench / vet / lint /
  fmt / version-check / distlib --check OK; dist regenerated; conformance 8777/0/0/0 in 241 min, run the session
  after (+138: +76 the eleven trellis cases, +62 the two RD cases; part of it beside bite 11's tests, so the time
  overstates); RD −3.73 / +1.31 against −3 / +2; acceptance natural +8.55% / −33.49%, testsrc2 −6.68% / −70.76%.
- Bite 9, **the natural-motion gap measured on libaom, and eighth-sample motion vectors** (`AV1ENC_DECIDE_HP`, 2097152;
  everything is 4194303). `scripts/departures.py` (+ `departures-libaom.patch`, switches on a copy of ref/aom) puts
  libaom's good-quality speed 6 through drishti's departures one at a time on six natural clips: with all of them libaom
  codes the acceptance clip +12.22% (drishti +14.80%); given back one at a time, trellis −2.86% mean, eighth-sample
  vectors −2.28%, a local warp's NEWMV searched again −1.41% (−3.32% on the acceptance clip), global motion −1.16%;
  extended partitions, 4x4 blocks and the dual filter 0. Eighth-sample vectors closed: libaom's rule (an inter frame
  below qindex 128), an eighth-sample step in the search, its rate estimate, and the half- and quarter-sample bests
  NEWMV trials too (with the eighth-sample vector alone they gained nothing deciding everything: the filter search had
  bought most of what they give). −1.85% on the acceptance clip, −1.53% soccer, −1.53% bus, −0.10% the testsrc2 pan;
  acceptance natural +12.53% / −31.35%, testsrc2 −8.01% / −71.40%. `enc-check` reports `hp` / `eighth`, the vector probe
  each frame's `allow_high_precision_mv`; `rdcase` reuses a curve for either configuration. Suite `av1_enc_hp` 61; 19
  mutants, 12 killed, 3 equivalent, 4 held by conformance (checked). Next: trellis.
  Gates: make test 58 suites 39,977 (658 s; `av1_enc_hp` alone 2 s, 0.13 GB); fuzz 7,429; bench / vet / lint /
  fmt / version-check / distlib --check OK; dist regenerated; conformance 8639/0/0/0 in 184 min (−427: +71 the ten
  eighth-sample cases, +92 the two RD cases, −30 the acceptance reusing their curves, −560 the 22 curves no longer
  encoded twice; two cases the full run refused as vacuous, replaced, and the replacements run alone).
- Bite 8, **intra block copy: a key frame coded with it too and kept by RD, each block's vector by RD**
  (`AV1ENC_DECIDE_INTRABC`, 1048576; everything is 2097151). A key frame libaom's `estimate_screen_content` allows it
  on is coded again with `allow_intrabc` (filters off) and kept when its whole-picture RD cost at the key frame
  multiplier is strictly lower (`av1_encoder_ibc_trial`). Such a frame runs on the inter lane; each block is decided as
  a key frame's, then tries the vectors of `src/av1_enc_ibc.cyr` (the reference, the source's cheapest exact match
  from one 8x8 window table, a pattern search in each of libaom's two regions, every one `is_mv_valid`), each an exact
  trial: no transform split, DCT_DCT. `scripts/refs/intrabc_enc_ref.py` (the gate held to libaom's compiled variance;
  the search's known answers); `cut_ref.py --ibc-trials` holds each trial in conformance; `enc-check` reports `ibc` /
  `ibcells` and an IBC trial line. Found before landing: the type search flag left on for a block copy, and a key
  frame leaf that never said intra (a stale block copy coded from a reused partition slot; the self-check found it on
  real clips). A correction: `aomenc --cpu-used=8` searches no intra block copy (libaom's speed 3 and up), so 0.8.9's
  synthetic gap was palettes alone. Key frames: icons over testsrc2 −30.30%, testsrc2 352x288 −3.19%, 176x144
  −0.36%; the panned 176x144 testsrc2 clip deciding everything 0.00% (the trial keeps the frame without: the same
  stream), so the acceptance is unchanged (good −7.93%, rt −71.40%). Suite
  `av1_enc_ibc` 119; 55 mutants, 43 killed, 9 equivalent, 3 ties.
  Gates: make test 57 suites 39,916 (683 s; `av1_enc_ibc` alone 58 s, 0.14 GB); fuzz 7,429; bench / vet / lint /
  fmt / version-check / distlib --check OK; dist regenerated; conformance 9066/0/0/0 in 155 min (+60: the nine intra
  block copy cases and the two intra block copy RD cases).
- Bite 7, **palettes: screen content tools, and each block's palette decided by RD** (`AV1ENC_DECIDE_PALETTE`,
  524288; everything is 1048575). The sequence lets each frame choose (`seq_choose_screen_content_tools`); a key frame
  by libaom's `estimate_screen_content` over its picture, its inter frames inherit. libaom's speed-6 palette search
  (`src/av1_enc_pal.cyr`: k-means, top colours, cache bias, the 2..64 gate, the chroma sort, the V coding —
  `scripts/refs/palette_ref.py`, held to libaom's own compiled code), each candidate an exact trial; the best luma
  palette joins TOPY; leaves keep colours, maps remade from the source; `av1_pal_install` before each residual pass;
  `enc-check` reports `sct` / `paly` / `paluv`. Fixed on the way: an inter block stores `PaletteSizes` 0
  (`av1_pal_clear`; the inter partition search had left a palette candidate's, a desync conformance caught). testsrc2:
  −48.11% BD-rate on a key frame alone, −27.20% deciding everything; against `aomenc --cpu-used=8` testsrc2 −7.93%
  (+27.17% at 0.8.9), natural unchanged. Suite `av1_enc_pal` 282; 52 mutants, 47 killed, 4 equivalent, 1 an exact
  tie.
  Gates: make test 56 suites 39,797 (627 s; `av1_enc_pal` alone 30 s, 0.13 GB); fuzz 7,429; bench / vet / lint /
  fmt / version-check / distlib --check OK; dist regenerated; conformance 9006/0/0/0 in 148 min (+104: the fourteen
  palette cases and the two palette RD cases, less 30 frames the acceptance cases now share with `rd420p`).
- Bite 6, **key frames: the interval, a forced key frame, and scene cuts decided by RD**
  ([ADR 0005](../adr/0005-scene-cuts-by-the-encoders-own-rd-comparison.md)). `av1_encoder_set_key_interval` /
  `force_key` / `last_key` (libaom's one-pass rules; default none after the first, every earlier stream unchanged); a
  key frame restarts the order hint, the ring and GOLDEN's interval and the AOM_Q ladder, with a sequence header in
  front, so from it a stream is a fresh encoder's. `AV1ENC_DECIDE_KEYFRAME` (262144; everything is 524287): an inter
  frame at least half intra is coded again as a key frame at its qindex and the lower RD cost (libaom's RDCOST at the
  inter multiplier) kept; the frame end split (`av1_frame_dec_filter` / `_save`); `av1_encoder_cut_trial` /
  `intra_cells`; the window counts the interval's key frames, a cut's key frame is an inter frame to the controller
  (`av1_rc_key_restart`). Fixed on the way: `av1_intra_store_block` writes `RefFrame[ 0 ]` (the inter partition
  search left inter references under intra blocks, so the gate under-counted cuts; no stream changed with the
  decision off), held to the stream by `test_cut_count` and `enc-check`'s `icells_eq`. Montage BD −5.90% at decide
  255, −3.68% deciding everything; Butterfly nothing tried. Suite `av1_enc_key` 734; 41 mutants, all killed.
  Gates: make test 55 suites 39,507 (563 s; `av1_enc_key` alone 110 s, 0.26 GB); fuzz 7,429; bench / vet / lint /
  fmt / version-check / distlib --check OK; dist regenerated; conformance 8902/0/0/0 in 129 min (+259, the nine key
  frame cases).
- Bite 5, **rate control on natural pictures: the model refitted, and CBR's buffer held at scene cuts** (ADR 0004's
  bite 5 section; a fix). Bites 3 and 4 had measured "natural pictures" on `av1-1-b8-02-allintra` decoded at 352x288
  and read unscaled as 176x144 (four strips of a frame to each picture): three of the twelve fitted curves, every
  natural figure they published, the libaom comparison's natural clip. The conformance `_nat` cases scale their source
  and were never affected; the real source is a montage, a cut every 3 to 6 pictures. Refitted: C (−5757, −5928), B
  (10870, 3126), S0 105131, KI −7956. On real natural pictures a 250 ms CBR buffer then ran dry at every target, at
  scene cuts (a cut ~3x its share); now a CBR picture that would run the buffer dry is coded again
  (`av1_rc_recode_q`, up to `AV1ENC_RECODE_MAX` 8 attempts, the one-frame driver split into `av1_enc_frame_code` / `av1_enc_frame_commit` (the unused `av1_enc_frame` wrapper removed at 0.8.12),
  `av1_encoder_rc_recodes` / `_recode`, `enc-check` prints them, `rc_ref.py --replay` replays them). 64 pictures: no
  buffer dry anywhere; natural VBR / CBR told within 2.3%, the pans within 0.5%; untold through 6 s natural +14% to
  +21%. Suite 1205; recode mutants all killed but one equivalent. Gates: make test 54 suites 38,200 (465 s); fuzz
  7,429; bench / vet / lint / fmt / version-check / distlib --check OK; dist regenerated; conformance 8643/0/0/0 in
  124 min (one natural 250 ms CBR case recodes one attempt).
- Bite 4, **rate control: CBR and CQ** on bite 3's plan (ADR 0004's bite 4 section): `AV1ENC_RC_CBR` keeps libaom's
  leaky bucket (`av1_encoder_set_buffer`, 6000 / 4000 ms by default; the plan steers it back to its start, overflow
  lost, a hard limit holds each picture's prediction to half the fullness, past the step clamp); `AV1ENC_RC_CQ` is VBR
  with a floor at the encoder's qindex. On the pans no buffer underflow through 6 s, 1 s or 250 ms; CQ never below
  its floor, spending less where it binds (bite 4's natural-picture figures were a garbled clip's, and a 250 ms
  buffer ran dry at real scene cuts: bite 5). Suite 829; 29 mutants all killed; conformance `_cbr` / `_cq` cases. Gates:
  make test 54 suites 37,824 (456 s); fuzz 7,429; bench / vet / lint / fmt / version-check / distlib --check OK; dist
  regenerated; conformance 8643/0/0/0 in 124 min.
- Bite 3, **rate control: VBR** ([ADR 0004](../adr/0004-rate-control-reservoir-plan-over-drishtis-own-rate-curves.md);
  `src/av1_rc.cyr`'s controller, `AV1ENC_RC_VBR`): `av1_encoder_set_bitrate` / `set_q_range` / `set_frames_left`,
  `av1_encoder_rc_trial`; one pass, no lookahead, integers only. A quadratic log-rate model fitted to drishti's own
  curves (they are not power laws), rav1e's reservoir plan over the pictures still to come (the clip's rest when told,
  `av1_encoder_encode_ivf` tells it), rav1e's trial encode of the key frame, Bessel follower and 5/4 step limit
  (rav1e's follower transcribed, its BSD 2-Clause notice kept in the module). 64 pictures at 176x144, refitted in bite
  5: every target 100-1600 kb/s within 2.2% on natural pictures and 0.5% on the pans; deciding everything, short clips
  miss more (the last frame). `scripts/refs/rc_ref.py` (the controller again, the constants refitted from the curves
  it embeds, `--replay`); suite 617 assertions; `make conformance` `_vbr` cases held to the replay and to
  `VBR_TOL_BP`. Gates: make
  test 54 suites 37,612 (501 s); fuzz 7,429; bench / vet / lint / fmt / version-check / distlib --check OK; dist
  regenerated; conformance 8253/0/0/0 in 135 min.
- Bite 2, **each picture's qindex and libaom's AOM_Q ladder** (new module `src/av1_rc.cyr`, new suite
  `tests/av1_enc_rc.tcyr`): `av1_encoder_set_qindex` sets the qindex for the pictures after it, and
  `av1_encoder_set_rc` picks `AV1ENC_RC_FIXED` (every picture at it; the default, streams unchanged) or `AV1ENC_RC_Q`
  (libaom's one-pass AOM_Q ladder around it: the key frame at 1/4 of its quantizer step, picture k at
  delta_rate[ k % 8 ] = 1/2, 1, 17/20, 1, 7/10, 1, 17/20, 1 of it — `av1_rc_ladder_qindex`, exact integers equal to
  libaom's doubles at all 4,608 level / factor / depth cases, `scripts/refs/qladder_ref.py`). New
  `av1_encoder_encode_ivf` (an IVF file through an encoder the caller set up; `av1_encode_ivf` is it on a new one);
  `enc-check` takes an RC field and prints each frame's qindex. **Measured not to pay**: against the flat qindex the
  ladder costs +5.25% / +3.33% BD-rate on 17-picture natural / testsrc2 clips and gains -12.36% on a mandelbrot pan
  (decide 96; deciding everything over six pictures +3.91% / +6.32% / -4.74%), and libaom's own one-pass encoder the
  same way (+3.23% / +4.10% / -3.66%); the key frame's quarter step
  is the whole gain, the inter pattern costs +4.2% to +7.8% on every clip. So FIXED stays the default. Held by
  `make conformance`: every encoder case's per-frame `base_q_idx` (the probe's) is Q, or with `_rcq` the port's
  ladder; seven `_rcq` cases decode in aomdec and dav1d to the reconstruction, one's lossless key frame the source.
  Gates: make test 54 suites 37,301 (454 s); fuzz 7,429; bench / vet / lint / fmt / version-check / distlib --check
  OK; dist regenerated; conformance 7771/0/0/0 in 114 min.
- Bite 1, **the encoder's memory bound** ([ADR 0003](../adr/0003-encoder-memory-the-decoders-arena-and-pool.md)): each
  `av1_encoder_encode` call is scoped to the encoder's arena and frame pool, rewound and swept at the call's start
  with the reference slots' frames rooted (`av1_encoder_frame_start`); the encoder (under `dr_persist`), its sequence
  header (`AV1E_SEQBUF`) and the block / candidate arenas (`AV1E_BARENA` / `CARENA`, now `av1_enc_new` arguments) are
  kept. What a call returns is valid until the next call; `av1_encode_ivf` copies its reconstructions with the new
  `dr_frame_clone`. A clip settles by its sixth to eighth picture and takes nothing after (was 1.5 MB a frame at
  176x144 deciding nothing, 7.7-28 MB deciding everything); streams byte-identical. A new `av1_enc_inter` section
  holds the bound; the five encoder suites and `enc-check` run poisoned; every encoder OOM sweep runs unpoisoned,
  `av1_enc`'s forked per run, `av1_enc_inter`'s seven in background children (suite 135 s of make test's 300 s).
  A poisoned `dr_arena_reset` now fills only what was handed out since the last reset (`DR_ARENA_CLEAN`; the whole
  chain still reads 0xA5 after it): filling the whole chain at every trial's rewind made a poisoned encode a third
  slower (47.5 s against 36.2 s, now 35.8 s). Gates: make test 53 suites 36,995 (447 s); fuzz 7,429; bench /
  vet / lint / fmt / version-check / distlib --check OK; dist regenerated; conformance 7709/0/0/0 in 120 min.

**0.8.9** — cut 2026-12-03, tagged 0.8.9 (user's git).
The fourth encode batch, full RDO: eleven bites and the acceptance, listed in the CHANGELOG newest first.
**An inter frame's block may be intra, inter-intra (smooth or wedge),
compound — averaged, distance-weighted, wedge- or difference-masked — or single-reference in the OBMC or local warp
motion mode, and chooses its interpolation filter, its partition tree is searched, and every frame is deblocked,
CDEF-filtered and restored at searched strengths, each restoration unit with the Wiener or the self-guided filter.**
- **The acceptance, measured** (after bite 11): drishti deciding everything (`decide` 262143) against libaom 3.15.3's
  aomenc, BD-rate over qindex 40 to 200, both scored by aomdec's output. Against `aomenc --cpu-used=8` — aomenc's
  good-quality usage, where speeds 6 to 9 code identically, so speed 6 — −3.19% (mandelbrot) to +31.23% (scene cut);
  natural pictures +14.79% (176x144), +18.33% (CIF), +4.93% (thirty pictures). Against real-time speed 8
  (`--rt --cpu-used=8`) −24.20% to −60.45% on every clip. Key frames alone are at parity with aomenc's (within 2% on
  natural and mandelbrot pictures); the gap on synthetic clips is mostly palettes, which drishti did not code then
  (testsrc2 +27.17% → +6.32% without aomenc's; aomenc at that speed searches no intra block copy, which turning it
  off could not change — found 0.8.10 bite 8); drishti's frame structure is not the gap (aomenc in it is
  ahead by much the same). What remains is inter coding of natural motion, cause not yet measured. drishti takes
  hundreds to thousands of times aomenc's encode time. Gated: a `make conformance` section holds the natural pictures
  and testsrc2 against both (at most +25% / −15% and +40% / −40%).
- Bite 11, **the motion modes** (`AV1ENC_DECIDE_MOTION_MODE` = 131072, within the inter decision 32 / 64 / 128 turn on;
  `decide` 262143 decides everything): the sequence enables warped motion and every inter frame codes
  is_motion_mode_switchable and allow_warped_motion; every single-reference candidate is tried again with OBMC and
  with LOCALWARP where read_motion_mode's gate lets the block take them (`av1_enc_mm_allowed`; LOCALWARP only where the
  decoder's model warps), each a full trial, as libaom's motion_mode_rd; the record setter `av1_fb_set_motion_mode`;
  `av1_write_motion_mode` now refuses a mode the gate cannot code; the decoder's grid keeps each block's motion mode
  (`AV1MIR_MOTIONMODE`). BD-rate added to motion and references -8.66% / -3.59% / -1.52% / -1.46% (natural,
  mandelbrot, testsrc2, cut), added to everything else -6.42% / +0.09% / -0.21% / +0.28% (gated: three against 96, the
  natural one against everything); about 1.9x the encode time at `decide` 96, 5% more with everything on. New suite
  `tests/av1_enc_mm.tcyr`, whose self-check holds every decision to two exact invariants (its own cost; no motion
  mode cheaper).
- Bite 10, **inter-intra** (`AV1ENC_DECIDE_INTERINTRA` = 65536, within the inter decision 32 / 64 / 128 turn on;
  `decide` 131071 decides everything): the sequence enables inter-intra, and every single-reference candidate of 8x8 to
  32x32 is tried again with smooth inter-intra in its best mode and wedge inter-intra in its best mode and wedge, each
  a full trial, picked first through the decoder's own blend of the candidate's inter prediction and each mode's intra
  one (`av1_enc_ii_pick`); the record setter `av1_fb_set_interintra`. BD-rate added to motion and references -10.68% /
  -2.30% / -6.04% / -0.85% (testsrc2, mandelbrot, cut, natural), added to everything else -4.62% / +0.03% / -3.28% /
  -0.28% (gated); about 2.5x the encode time at `decide` 96, 17% more with everything on.
- Bite 9, **the compound types** (`AV1ENC_DECIDE_COMPOUND_TYPE` = 32768, with 512; `decide` 65535 decides everything):
  the sequence enables masked and distance-weighted compound, and every compound candidate is tried again as
  COMPOUND_DISTANCE, COMPOUND_WEDGE and COMPOUND_DIFFWTD in libaom's av1_compound_type_rd order, each a full trial, a
  masked type's mask (32 wedges, or both mask types) picked first through the decoder's own blend of the two
  references' intermediate predictions (`av1_enc_comp_mask`, `av1_enc_mask_select`); the record setter
  `av1_fb_set_comp_type`. BD-rate added to average compound -3.14% / -3.40% / -1.65% / -1.30% (testsrc2, mandelbrot,
  cut, natural), added to everything else -2.08% / -3.03% / -1.65% / -0.75% (gated); about 2.6x the encode time at
  `decide` 608, half again with everything on. Inter-intra and the motion modes follow.
- Bite 8, **the Wiener restoration search and RESTORE_SWITCHABLE** (`AV1ENC_DECIDE_WIENER` = 16384; `decide` 32767
  decides everything): each unit's Wiener filter searched in libaom's search_wiener shape at its good-quality speed 0
  (5x5 window; the statistics, the separable solve, the rounding and the identity score libaom's own integers —
  checked against libaom's compiled `pickrst.c`, `scripts/refs/wiener_ref.py` — the statistics formed from one
  integral image per lag over the decoder's samples, the refinement against the decoder's error); with 8192 too, a
  plane of more than one unit may be RESTORE_SWITCHABLE (search_switchable), each plane's type among the four by RD.
  BD-rate added to everything else -0.37% / -0.24% on the mandelbrot and cut clips, 0.00% on testsrc2 (the self-guided
  filter takes every unit), +0.20% on natural pictures (the key frame alone -1.03%); alone against nothing -3.42% /
  -3.22% (gated, a natural clip from the published corpus among the cases); without the bit every stream is bite 7's.
- Bite 7, **the loop restoration search, self-guided** (`AV1ENC_DECIDE_LOOP_RESTORATION` = 8192; `decide` 16383
  decides everything): `enable_restoration`, every frame's lr_params and each unit's RESTORE_SGRPROJ set and weights
  searched in libaom's av1_pick_filter_restoration shape at speed 0 (a new module, `src/av1_enc_lr.cyr`:
  `av1_enc_lr_pick`), the box filters and the error the decoder's own; the units coded into bite 6's symbol-log replay
  at a marker per superblock (`av1_enc_log_replay`, which now codes CDEF's literals too). BD-rate against everything
  else -6.3% / -3.0% on 176x144 clips, -0.2% on mandelbrot and on CIF (CDEF took that gain), -0.3% on a key frame
  alone; against nothing -8.7% to -11.8% (gated); about a fifth more encode time. Wiener and RESTORE_SWITCHABLE came
  in bite 8.
- Bite 6, **the CDEF strength search** (`AV1ENC_DECIDE_CDEF` = 4096; `decide` 8191 decides everything):
  `enable_cdef`, every frame's cdef_params and each 64x64's cdef_idx searched in libaom's av1_cdef_search shape
  (`av1_enc_cdef_pick`) through the decoder's own CDEF on the deblocked frame; the tile coded with cdef_bits 0 while
  its symbol coder logs every symbol and marks each literal (`av1_sym_enc_log_start` / `_mark`), then coded again
  from the log with the chosen literals (`av1_sym_encode_q`). BD-rate against no CDEF -9.7% to -20.4% on 176x144
  clips, -5.7% on CIF, -1.7% on a key frame alone (gated); about twice the encode time.
- Bite 5, **the deblocking level search** (`AV1ENC_DECIDE_LOOP_FILTER` = 2048; `decide` 4095 decides everything):
  every frame's loop_filter_level[ 0..3 ] searched by SSE (`av1_enc_lf_pick` / `_search`, libaom's
  av1_pick_filter_level walk), each try the decoder's own filter (`av1_deblock_pass`, split out of `av1_deblock`) on
  the coded frame, the plane put back after. BD-rate against no deblocking -3.7% to -4.7% on 176x144 clips, -10.0% on
  CIF, -2.9% on a key frame alone (gated).
- Bite 4, **interpolation-filter selection** (`AV1ENC_DECIDE_FILTER` = 1024; `decide` 2047 decides everything): the
  inter frames SWITCHABLE (5.9.10), the decided candidate retried with EIGHTTAP_SMOOTH and _SHARP where it codes a
  filter (`av1_enc_cand_needs_filter`), the cheapest kept; the record setters take a SWITCHABLE frame and
  `av1_fb_set_interp` sets a block's filter. BD-rate against the regular filter -0.5% to -1.6% (gated); about 5% more
  encode time.
- Bite 3, **compound prediction** (`AV1ENC_DECIDE_COMPOUND` = 512; `decide` 1023 decides everything; needs the
  references bit): `reference_select` on a frame whose references hold two frames (`av1_enc_compound_header`, with
  SkipModeFrame[ ] recorded); each block of 8x8 or more tries every codable pair of distinct frames (LAST with LAST2 /
  LAST3 / GOLDEN, LAST2 / LAST3 with ALTREF) at GLOBAL_GLOBAL / NEAREST_NEAREST / NEAR_NEAR and, with the motion bit,
  NEW_NEW / NEAREST_NEW / NEW_NEAREST from the single-reference searches (`av1_enc_comp_cands`, `av1_fb_set_compound`),
  COMPOUND_AVERAGE. BD-rate against motion and references alone -4.9% / -4.7% on scrolled clips (gated), -0.7% on a
  scene cut; about one and a half times the encode time.
- Bite 2, **the partition search on inter frames** (`AV1ENC_DECIDE_INTER_PARTITION` = 256; `decide` 511 decides
  everything): the key frame's partition search run on each inter superblock, its blocks decided as the inter frame
  decides one (`av1_enc_block_inter` now searchable: the estimator, a plan leaf holding an inter candidate or an intra
  block's modes, `av1_enc_block_any` dispatching on the frame); the MV grid's "decoded this frame" flag reset between
  candidates (`av1_enc_mv_avail_reset`); two exact speed-ups (the within-node bound, a row-pointer whole-sample SAD),
  every stream md5-identical with and without them. BD-rate against the same decisions in fixed 8x8 blocks -5.1% /
  -10.9% on 176x144 scrolled clips, -15.8% on CIF (-7.3% / -17.9% / -23.4% over the inter frames alone), gated;
  six to eight times the encode time of fixed 8x8 blocks.
- Bite 1, **intra blocks in inter frames** (`AV1ENC_DECIDE_INTRA` = 128; `decide` 255 decides everything): each inter
  frame block intra or inter by RD — the intra candidate the key frame's luma and chroma mode searches, written and
  costed in the inter frame's syntax (`av1_enc_write_mode_info` / `_tx_size` dispatch on an inter tile); coded as the
  decoder's intra fork (`av1_enc_intra_final`). BD-rate against motion and references alone -4.9% / -1.9% on scrolled
  clips, -11.9% on a scene cut; without the bit every stream is 0.8.8's byte for byte (md5-gated).

Gates after bite 11: 53 suites, 36,973 assertions; fuzz 7,429; everything else green; `make conformance`
7645 matched / 0 known-gap / 0 regressed / 0 skipped (92 minutes). 50 modules: bite 7 added `src/av1_enc_lr.cyr`;
bites 8 to 11 none (bite 8 one reference port, `scripts/refs/wiener_ref.py`; bite 9 one suite,
`tests/av1_enc_comp.tcyr`, which bite 10's inter-intra tests joined; bite 11 one suite, `tests/av1_enc_mm.tcyr`).
After the acceptance (no source change): its four `make conformance` cases pass run alone, at the measured values.

`drishti_version()` = 8009.

**ALL gates green at the cut:** 53 suites with **36,973** suite + **7,429** fuzz assertions (4 fuzz
harnesses), bench, vet, lint, fmt-check, version-check, `distlib --check`, all five programs build, and
`make conformance` at **7709 matched / 0 known-gap / 0 regressed / 0 skipped** (was 5109 at 0.8.8; 121
minutes), including 158 clips drishti encodes with inter frames, the BD-rate cases on its decisions and the four
acceptance cases against aomenc. One new module (50): `av1_enc_lr`; three new suites, `av1_enc_lr`, `av1_enc_comp`
and `av1_enc_mm`. NEXT: 0.8.10 (roadmap).

**0.8.8** — cut 2026-12-01, tagged 0.8.8 (user's git). **drishti
encodes video: a key frame, then inter frames with their motion searched and each block's mode and reference chosen
by rate and distortion**, every frame decoding in `aomdec` and dav1d to drishti's reconstruction. The third encode
batch. Four bites, listed in the CHANGELOG newest first:
- **reference selection** (`AV1ENC_DECIDE_REFS` = 64): a ring of the three previous pictures in slots 0–2 (LAST / LAST2
  / LAST3) and a GOLDEN picture in slot 3 (the key frame, then every 16th picture); each block tries every distinct
  reference, each with its own MV stack and motion search, by RD trials; -4.0% / -6.8% BD-rate against motion alone;
- **motion estimation and the inter mode decision** (`AV1ENC_DECIDE_MOTION` = 32): an eight-point pattern search, an
  exhaustive ±3 window, half- and quarter-sample refinement by the decoder's own MC (`av1_enc_motion_search`); each
  block's mode among GLOBALMV / NEARESTMV / NEARMV / NEWMV by RD trials off the decoder's own MV stack, at libaom's
  inter-frame multiplier (`av1_rd_mult_inter`); -42.2% / -51.8% BD-rate against zero motion;
- **the inter frame encoder**: `av1_encoder_new` / `av1_encoder_encode` / `av1_encode_ivf`, the residual coded and skip
  decided; the reconstruction the decoder's (`av1_inter_predict`, the hook in `av1_transform_block_inter`, the
  decoder's frame end and 7.20 update); failures sticky;
- **the inter frame header writer**: every frame type written against the reference state; every frame header of the
  corpus rewritten bit-exact, a census of the writer's branches gated.

Without an inter `decide` bit each stream is the earlier bite's byte for byte (`tests/repro/enc-inter-d0.md5`,
`enc-inter-motion.md5`).

`drishti_version()` = 8008.

**ALL gates green:** 50 suites with **35,830** suite + **7,429** fuzz assertions (4 fuzz harnesses), bench, vet, lint,
fmt-check, version-check, `distlib --check`, all five programs build, and `make conformance` at **5109 matched / 0
known-gap / 0 regressed / 0 skipped** (was 4664), including 34 clips drishti encodes with inter frames and four inter
BD-rate cases. No new module (49); one new suite, `av1_enc_inter`. NEXT: 0.8.9 (roadmap).

**0.8.7** — cut 2026-11-19, tagged 0.8.7 (user's git). **drishti decides: the keyframe encoder chooses its
partition tree, each block's intra modes and its luma transform by rate and distortion**, for 14.9–56.9% fewer bytes
than 0.8.6's fixed DC_PRED at the same PSNR, every decided stream decoding in `aomdec` and dav1d to drishti's
reconstruction. The second encode batch. Four bites, listed newest first in the CHANGELOG:
- the RD partition search (`av1_enc_search`; `decide` bit 16, ALL = 31): NONE / SPLIT / HORZ / VERT per square region
  against the estimator, the chosen tree coded with every block decided in full, and a test-only self-check
  (`av1_enc_set_verify`) of its state; -31.7% against fixed DC on mandelbrot CIF, -3.3% to -9.9% against the best
  fixed block size;
- the luma transform size and each transform block's type (`decide` bits 4 and 8), searched against the decoder's own
  reconstruction; the intra lane records TxTypes (decode-neutral);
- the luma and chroma mode search (`decide` bits 1 and 2): 13 luma modes, filter intra, angle deltas, 13 chroma modes,
  CfL and its alphas; `decide` 0 is the 0.8.6 encoder byte for byte (gated by md5); the block arena that bounds the
  encoder's memory (the 0.8.6 encoder leaked the decoder's per-transform-block scratch);
- rate and distortion (`src/av1_rd.cyr`, new module 49) and the symbol coder's estimator.

Decoder change: 4:2:2 partitions with no chroma shape are refused (`AV1_ERR_BAD_BLOCK` = 16), where they decoded
silently with chroma unreconstructed (committed reproducer `tests/repro/refused/vert-422-64x64`).

`drishti_version()` = 8007.

**ALL gates green:** 49 suites with **35,283** suite + **7,422** fuzz assertions (4 fuzz harnesses), bench, vet,
lint, fmt-check, version-check, `distlib --check`, all five programs build, and `make conformance` at **4664
matched / 0 known-gap / 0 regressed / 0 skipped** (was 4486), including six BD-rate checks of the decisions. One new
module (49): `av1_rd`. NEXT: 0.8.8 (roadmap).

**0.8.6** — cut 2026-11-18, tagged 0.8.6 (user's git). **drishti encodes: a picture in, a standalone `.ivf` that
`aomdec` and dav1d decode to exactly drishti's reconstruction, at both superblock sizes.** The first encode batch.
Six bites, listed newest first in the CHANGELOG:
- the encode lane at 128x128 superblocks (the plan-driven tile writer's sbSize branch ran for the first time);
- the keyframe encoder (`src/av1_enc.cyr`): fixed square blocks, DC_PRED, the largest transform; its reconstruction
  is the decoder's own code through one hook in `av1_transform_block`; sixteen pictures gated against aomdec / dav1d,
  lossless ones back to the source;
- the header, OBU and tile group writers (`src/av1_hdrw.cyr`): a record they accept is its parse, word for word;
  every sequence and intra frame header of 471 corpus streams rewritten bit-exact;
- the quantizer (`src/av1_fquant.cyr`, libaom's dead-zone rules in exact arithmetic);
- the forward transform (`src/av1_ftx.cyr`, bit-exact with libaom's);
- the streams libaom and dav1d refuse, refused for libaom's reason (header ends 5.3.4 / 5.3.5, the `segment_id`
  range 6.10.8; carried from 0.8.5).

`drishti_version()` = 8006.

**ALL gates green:** 48 suites with **34,853** suite + **7,422** fuzz assertions (4 fuzz harnesses), bench, vet,
lint, fmt-check, version-check, `distlib --check`, all five programs build, and `make conformance` at **4486
matched / 0 known-gap / 0 regressed / 0 skipped** (was 3971). Four new modules (48): `av1_ftx`, `av1_fquant`,
`av1_hdrw`, `av1_enc`. Decoder changes, all decode-neutral: a reduced still picture records `error_resilient_mode`
1 (libaom and dav1d do), the `AV1TILE_EKEY` encoder hook, and `av1_frame_tile_setup` split out of
`av1_frame_dec_tile`. NEXT: 0.8.7 (roadmap).

**0.8.5** — cut 2026-11-16, tagged 0.8.5 (user's git). **Decode is conformance-clean, and hardened: all 242
published libaom vectors decode bit-exact on every frame, and the decode path is fuzzed and fault-injected.** The
last decode batch. Twelve bites, listed newest first in the CHANGELOG:
- the MV and superres reference ports restored (five unwitnessed MV-scan lines found and pinned);
- the MC reference ports restored (dav1d's H-only rounding constant found untested, now pinned);
- corpus-guided fuzzing of the streaming decoder, with `av1_decoder_set_frame_size_limit` and `av1_decoder_reset`
  (found a large-scale tile output escaping the size limit);
- the warp `LS_MAT` clamp settled: none exists, none is needed;
- the memory bound: per-frame arena, frame pool, slot-owned saved data ([ADR 0002](../adr/0002-decoder-memory-frame-arena-and-pool.md));
- OOM fault injection on every allocation (~45 unchecked allocations and silent OOM mis-decodes fixed);
- the reconstruct guard; the 8.2.6 symbol-range bound; the 8.2.4 exit process in full;
- superres at small widths (the `Min(16, UpscaledWidth)` floor);
- libaom's invalid-stream corpus gated; the FULL published corpus gated, every frame.

`drishti_version()` = 8005.

**ALL gates green:** 44 suites with **31,882** suite + **7,416** fuzz assertions (3 fuzz harnesses), bench, vet,
lint, fmt-check, version-check, `distlib --check`, all three programs build, and `make conformance` at **3971
matched / 0 known-gap / 0 regressed / 0 skipped** (was 3314). No new module (44). CARRIED to 0.8.6: two kinds of
stream libaom and dav1d refuse that drishti decodes (libaom `--aq-mode=2 --cq-level=0`; SVT-AV1 with chroma qindex
offsets).

**0.8.4** — cut 2026-11-15, tagged 0.8.4 (user's git). **Every AV1 coding tool decodes; the rejects left are
deliberate.** Five bites, listed newest first in the CHANGELOG:
- scalability: operating point selection and 5.3.1's `drop_obu` in both OBU walks (it never rejected: every layer
  was decoded whatever the point);
- large scale tile: `OBU_TILE_LIST` against application-supplied anchors (tile lists were silently skipped);
- intra block copy, on the inter lane, with `is_mv_valid` enforced;
- film grain synthesis on the output (grain streams decoded grain-free, silently);
- quantizer matrices, both lanes (the 4 known gaps close).

`drishti_version()` = 8004.

**ALL gates green:** 44 suites with **31,447** suite + **7,410** fuzz assertions, bench, vet, lint, fmt-check,
version-check, `distlib --check`, all three programs build, and `make conformance` at **3314 matched / 0
known-gap / 0 regressed / 0 skipped** (was 1950 / 4). New modules `src/av1_qm.cyr`, `src/av1_grain.cyr` and
`src/av1_lst.cyr` make 44. The only `DR_ERR_UNSUPPORTED` left are defensive (malformed or out-of-order tile groups, a
missing saved CDF context, references in another format, unreachable mode combinations), a tile list outside
large-scale tile mode, and encode-lane plans the writer cannot code.

**0.8.3** — cut 2026-11-15, tagged 0.8.3 (user's git). **Real streams in every shape: long GOPs and the full
geometry/format matrix decode bit-exact vs `aomdec`, as a standing matrix in `make conformance`.** Seven bites,
listed newest first in the CHANGELOG:
- 10/12-bit across every chroma format, gated (no decoder change), plus SVT-AV1 open-GOP intra-only frames;
- the dimension sweep, and OBMC's overlap no longer trimmed to the visible plane;
- the `compound_idx` context's order-hint term (the `av1-1-b8-05-mv` / `--cpu-used=0` desync);
- monochrome / 4:4:4 / 4:2:2 at 8-bit, gated (no decoder change);
- superres taps clamp at the MI-aligned width (they read the overhang columns);
- the decode allocation covers the superblock grid (a 128-SB heap overflow; the odd-MI inter chroma divergence);
- the streaming decoder `av1_decoder_*`, which lifts the harness's 9-frame cap and scores every published frame.

`drishti_version()` = 8003.

**ALL gates green:** 39 suites with **30,962** suite + **7,410** fuzz assertions, bench, vet, lint, fmt-check,
version-check, `distlib --check`, all three programs build, and `make conformance` at **1950 matched / 4
known-gap / 0 regressed / 0 skipped** (was 214). The 4 known gaps are still the `--enable-qm=1` frames, held as
clean rejects until 0.8.4. No new module (41).

**0.8.2** — cut 2026-11-13, tagged 0.8.2 (user's git). **The first AV1 batch release: no `DR_ERR_UNSUPPORTED`
on a stock `aomenc` stream at any preset, on a gate that cannot score a non-run as a pass.** Ten bites, listed
newest first in the CHANGELOG:
- the gate hardening;
- delta-q / delta-lf;
- block-level lossless;
- the intra-in-inter `tx_depth` context;
- every segmentation map config and feature;
- the quantizer-matrix REJECT;
- multi-tile decoding (the context tile; the shared `REF0S` grid);
- bounded cdef fills;
- palette mode (the stock default encode libaom's screen-content detector flags).

`drishti_version()` = 8002.

**ALL gates green:** 39 suites with **30,872** suite + **7,410** fuzz assertions, bench, vet, lint, fmt-check,
version-check, `distlib --check`, and `make conformance` at **214 matched / 4 known-gap / 0 regressed / 0
skipped** (was 33). The 4 known gaps are `--enable-qm=1` frames, held as clean rejects. The new module
`src/av1_palette.cyr` makes 41 modules.

**0.8.1** — cut 2026-11-13, tagged 0.8.1 (user's git). **Toolchain patch: cyrius 6.7.9 -> 6.7.18, and
`lib/` re-synced to the 6.7.18 bundled snapshot** (plain `cyrius lib sync --full`; no `--relock` this
time, because 6.7.18 refuses the build BEFORE touching the lock when the pin moved and `lib/` is stale).
- `lib/` is byte-identical to the snapshot: 66 files changed, 8 of the 12 undeclared bundles moved.
- No decoder logic changed. `drishti_version()` = 8001.
- The undeclared bundles are proven inert: dropping all twelve leaves the smoke binary byte-identical.
- **ALL gates green:** 38 suites with **30,301** suite + **7,410** fuzz assertions, bench, vet, lint,
  fmt-check, version-check, `distlib --check`, and `make conformance` (strict: **33 / 0 / 0**).
- The roadmap is not refreshed in this cut.

**0.8.0** — cut 2026-11-13, tagged 0.8.0 (user's git). **Toolchain release: cyrius 6.6.20 -> 6.7.9 (the
6.7.x language minor), and `lib/` re-synced to the 6.7.9 bundled snapshot** (`cyrius lib sync --relock
--full`). `lib/` is byte-identical to the snapshot: 67 files changed, the twelve undeclared bundles current.
No decoder logic changed, and the toolchain needed no source change.
- The whole tree compiles clean under 6.7.9, which now refuses a wrong argument count. That makes it the
  first build to PROVE every call site's arity across src/, programs/ and all 41 harnesses.
- **ALL gates green:** 38 suites with **30,301** suite + **7,410** fuzz assertions, bench, vet, lint,
  fmt-check, version-check, `distlib --check`, and `make conformance` (strict: **33 matched / 0 known-gap /
  0 regressed**).
- **API: `drishti_version()` is WIDENED to `MAJOR*1000000 + MINOR*1000 + PATCH`** (each 0..999), so 0.8.0
  returns 8000. The old `*10000 + *100` form overflowed at PATCH 100 and would have returned 800 here,
  BELOW 0.7.131's 831. Ordering holds across the change, since the old maximum was 831. version-check now
  refuses a component past 999.
- The roadmap is not refreshed in this cut.

**0.7.131** — cut 2026-11-13, tagged 0.7.131 (user's git). **Toolchain patch: cyrius 6.6.2 -> 6.6.20, and
`lib/` re-synced to the 6.6.20 bundled snapshot** (`cyrius lib sync --relock --full`: byte-identical to the
snapshot, and the twelve held-back undeclared bundles are current). No decoder logic changed.
**`make lint` and `make fmt-check` are green again.** Both had been red since 0.7.130.
- lint: four stale "Deferred" comments that the 6.6.20 linter now catches were reworded, and three
  over-120-column lines were wrapped.
- fmt-check: 49 files got a whitespace-only `cyrius fmt` re-indent (937 lines). All 45 program and
  harness binaries are byte-identical before and after.
**ALL gates green:** 38 suites with **30,300** suite + **7,410** fuzz assertions, bench, vet, lint,
fmt-check, version-check, `distlib --check`, and `make conformance` (strict: **33 matched / 0 known-gap /
0 regressed**). New tool-generated files: `cyrius.lock` and `dist/drishti.deps`. The roadmap's toolchain
references (still "6.6.2") were not refreshed in this cut.

**0.7.130** — cut 2026-09-10. Toolchain patch, cyrius 6.4.78 -> 6.6.2 (the `Result`/`Option` value form);
no source change was needed. `dist/` was not regenerated at this cut, and this file was not refreshed.

**0.7.129** — cut 2026-07-26, tagged 0.7.129 (user's git). **AV1 DECODE IS CONFORMANCE-CLEAN ON THE GATE:
`make conformance` = 33 matched / 0 KNOWN-GAP / 0 regressed. Every case — all eight published libaom
vectors, the generated corpus WITH and WITHOUT loop filters, and the committed reproducers — is BIT-EXACT
against `aomdec`, keyframes and INTER frames alike.** The release's acceptance test ("an inter frame decodes
bit-exact; the inter xfails become hard cases") is met in full.
FIVE DEFECTS, all previously mis-filed under two invented names ("inter reconstruction rounding" and "inter
entropy desync"), and NONE of them was what its name suggested:
(1) **the temporal-MV scan had never run** — `av1_mvctx_set_use_ref_frame_mvs` had ZERO CALLERS, so
`av1_temporal_scan` (written 0.7.104) was dead code on every frame ever decoded; ZeroMvContext stayed 0
where the scan sets it to 1, selecting the wrong `zero_mv` CDF row — same decoded value, different
arithmetic range, silent drift. (2) **the deblocker filtered every block at the INTRA level** — `is_intra`
was hardcoded 1 and `av1_lf_strength` was called with `AV1_INTRA_FRAME, 0, 0`, so 7.14.5's reference and
mode deltas never reached the filter; a new `AV1TILE_REF0S` grid carries `RefFrame[0]` across the
`main.cyr` module boundary. (3) **saved CDF bundles carried their adaptation counters** across a frame
boundary, so an inheriting frame adapted at rate 5 where libaom uses 3. (4) **`warpEstimation`'s
least-squares constants were wrong** — `LS_STEP` 2 instead of 8 and the downshift 2 instead of 4 — so every
warped block built a different affine fit from the SAME samples. (5) **`LoopfilterTxSizes` was stamped with
the block's uniform tx size on VAR-TX blocks**, giving the deblocker the wrong width at internal transform
edges.
**THE METHOD IS THE TRANSFERABLE PART.** Every hypothesis formed from drishti's own output was WRONG —
motion-mode gating, sub-8x8 chroma, the partition context, `order_hint`/`ref_frame_idx` parsing, tile
geometry. All five real defects came from diffing against an INSTRUMENTED libaom built into `ref/`
(`CONFIG_INSPECTION=1 -DCONFIG_ACCOUNTING=1`), patched to log what it actually uses: every
`aom_read_symbol` as `(nsymbs, cdf0, value)`, the contexts at `read_inter_mode`, and `wmmat` per warp
block. Diffing symbol streams took the search from "a frame fails somewhere" to "symbol #4969, same value,
different CDF". `ref/inspect-ctx.patch` is kept for reuse. **A trap worth remembering: libaom's own
`--accounting` is PARTIAL instrumentation** (it logs 15 partition symbols for a tree that needs 21, and
zero `read_skip_txfm` on an all-skip frame) — its per-block VALUE dumps are reliable, its symbol counts are
not. And `av1_warp_affine_c` never runs on x86 unless `AOM_SIMD_CAPS_MASK=0` forces the scalar path.
**A SHARED-DERIVATION FAILURE, exactly as `docs/guides/verification.md` warns:**
`scripts/refs/warp_estimation_ref.py` carried the SAME `LS_STEP` misreading as the Cyrius, so the
known-answers it generated agreed with a wrong decoder and 43 assertions passed against wrong values for
the whole warp arc. The port was corrected FIRST, the KATs regenerated from it, and libaom broke the tie.
A spec-literal port is necessary and NOT sufficient. NEW GATE CASE: `tests/repro/inter-6frame.ivf` with
per-frame `aomdec` MD5s, all six frames hard, running WITHOUT libaom. 38 suites, **30,300** suite +
**7,410** fuzz, all six gates green. STILL OPEN: the encode lane has never run at 128 superblocks
(roadmap G0-equivalent), `av1_read_cdef`/`av1_write_cdef` fill loops are unbounded, and conformance-harness
hardening — plus everything in 0.7.130 onward. [[av1-decode-remaining-tracks]]

**0.7.128** — cut 2026-07-26, tagged 0.7.128 (user's git). **TWO KEYFRAME DEFECTS CLOSED, BOTH MEMORY-SHAPED
RATHER THAN SPEC-SHAPED; ALL EIGHT PUBLISHED VECTORS BIT-EXACT. Toolchain pin 6.4.46 -> 6.4.78.**
`make conformance` 17 matched / 6 known-gap -> **25 matched / 2 known-gap / 0 regressed** (the 2 are inter
frames, INTER-FRAME PIXEL DRIFT/INTER-FRAME SYMBOL DESYNC). **the CDEF-grid heap overflow** — the last two published keyframe gaps and the committed 192x160 reproducer — was a
HEAP BUFFER OVERFLOW, not a spec misreading: `av1_clear_cdef`'s `use_128` branch stored `-1` at `[r][c+16]`,
`[r+16][c]`, `[r+16][c+16]` UNBOUNDED against a CdefIdx grid flattened to exactly `rows*stride` i64 and
allocated LAST in `av1_tile_grids_new`. With a headerless bump allocator the overflow lands in whatever came
next — the mutable CDF blob directly on the CDEF-off reproducers, the 56-byte CDEF read context then the blob
on a CDEF-enabled stream, the MV grid on an inter frame — so a CDF row went non-monotone and the decoder
desynced reading a table it had corrupted itself. Two prior sessions were spent re-deriving
`Default_Partition_W128_Cdf` and the partition machinery, all of which was correct. The "content-dependence"
was an ADDRESS CALCULATION: the landing offset is a pure function of `MiCols*MiRows`, so the PASSING control
(e2d-160x160) was overflowing too — it merely poisoned a context that stream never read. Fixed by bounding
both axes and threading `AV1TILE_FMI_ROWS` through both lanes. **the CfL edge-chroma bug** — found by the adversarial review OF
that fix, and the more important of the two — a keyframe whose luma height/8 is odd (`MiRows % 4 == 2`: 136,
152, 168, 184 ...) decoded WRONG CHROMA on ordinary video. `av1_predict_chroma_from_luma` bounded `MaxLumaW/H`
against the VISIBLE luma plane, but those come from the last luma transform block (5.11.35) and a bottom/right
edge block legitimately OVERHANGS, so 7.11.5 averaged the last visible row in place of the reconstructed
overhang — shifting `lumaAvg` and therefore every sample of the block including the visible ones. Chroma-only,
max |delta| 2. Fixed to bound against the true ALLOCATED extent, `alloc + border`; note `alloc == visible`
whenever the height is already a multiple of 8, which is exactly the affected class, so the border term is
load-bearing (48 aomenc geometries: visible bound 20 divergent, alloc alone 20, alloc+border **0**).
**WHY EIGHT-OF-EIGHT COULD NOT SEE IT: every published libaom height is a multiple of 16, and the generated
corpus was hardcoded 64x64.** `make conformance` gained an `oddmi` section (160x136, 288x152, both SB sizes).
WITNESSES, all libaom-free and against hand-computed oracles: `test_clear_cdef_bounds` +
`test_clear_cdef_axes` (7 mutants, 7 red) and `test_cfl_overhang_extent` / `_w` / `test_cfl_maxluma_hostile`
(5 mutants, 5 red). **BOTH witnesses were initially too weak and mutation caught it both times** — a 16-word
canary flew under a 433-word overflow; a single geometry could not distinguish `<` from `<=` or an axis swap;
the CfL witness drove only the height axis and only the legitimate path. Three new failure modes are in
`docs/guides/verification.md` (check buffer adjacency before re-deriving a spec table; a canary must span the
blast radius; one geometry cannot pin a two-axis bound) plus the corpus lesson — **an exhausted corpus is not
a correct decoder**. Also: the harness's ffmpeg bail `exit 0`'d past a nonzero `$fail`, which would have made
the xfail->hard promotions hollow. 38 suites, **30,288** suite + **7,410** fuzz, all six gates green.
TOOLCHAIN: pin 6.4.46 -> 6.4.78 (unmoved since 0.7.7) with `lib/` re-synced — note `cyrius lib sync --full`
leaves `niyama`/`yantra` behind despite reporting them synced, so those two were copied by hand; both the
pin-drift and lib-shadow build warnings are now gone. STILL OPEN: INTER-FRAME PIXEL DRIFT/INTER-FRAME SYMBOL DESYNC (inter), loop-filter ref/mode deltas (silently-wrong-pixels
on inter deblocking), per-superblock delta-q / delta-lf, temporal segmentation, and the encode lane has never run at 128 superblocks (roadmap encoder 128-SB coverage).
[[av1-decode-remaining-tracks]]

**0.7.127** — cut 2026-07-23, tagged 0.7.127 (user's git). **E2d DIAGNOSIS + COMMITTED REPRODUCER +
DOCUMENTATION SWEEP.** No functional decode change. E2d (the last keyframe gap) is now a 1.8 KB
reproducible case with a long refuted-causes list: committed `tests/repro/e2d-192x160.ivf` (fails) vs
`e2d-160x160.ivf` (passes) with their aomdec reference MD5s, wired into `make conformance` as a
hard-gate/xfail pair that RUNS WITHOUT libaom. REFUTED this cut: every partition family, tx64/paeth/
angle-delta (incidental — max-partition-size=32 precludes TX_64X64 and still fails), CDF-update mode,
geometry alone (content is the trigger). VERIFIED spec-correct: partition ctx, bsl->CDF selection, the
8-symbol bsl-5 alphabet, both synth psum sets, av1_cdf_update's rate. `Default_Partition_W128_Cdf`
cross-checked BYTE-IDENTICAL vs official libaom + dav1d + libgav1 + the spec annex (values, row order,
alphabet) — eliminated as a cause. TRAP RECORDED: the mozilla/aom GitHub mirror is a stale 2017 research
fork with entirely different partition CDFs. Doc sweep removed claims 0.7.125/126 falsified: the roadmap's
HONEST STATUS block still said "NO real AV1 inter FRAME has ever decoded" and "zero external vectors have
ever been run" (both false; rewritten for 0.7.126), Phase C marked DONE, and this file's "Picking this up
cold" handoff block was still dated 0.7.106 naming scaled-ref MC (shipped 0.7.110) as next — rewritten with
the current priority order AND the refuted-hypothesis list. Also corrected av1_noncoeffcdf/av1_tile/
av1_intermode headers and docs/sources.md. The historical per-version log below is deliberately UNCHANGED.
38 suites, **30,246** suite + **7,410** fuzz, all six gates green; `make conformance` 17 matched /
6 known-gap / 0 regressed. [[av1-decode-remaining-tracks]]

**0.7.126** — cut 2026-07-22, tagged 0.7.126 (user's git). **PHASE E — FIRST EXTERNAL CONFORMANCE, AND
128x128 SUPERBLOCKS DECODE. Six PUBLISHED libaom vectors decode their keyframe BIT-EXACTLY.** E1 built the
harness (programs/conformance.cyr + vector-probe.cyr, scripts/conformance.sh, `make conformance`): libaom
encodes and aomdec produces the reference pixels, so the reference cannot collude with drishti's own reading
of the spec — the blind spot every prior gate had. It immediately found that libaom DEFAULTS to
use_128x128_superblock, so drishti's 64x64-only SB loop rejected the ENTIRE published corpus. E2a fixed that
in three bites: (1) Default_Partition_W128_Cdf + the 8-symbol bsl-5 alphabet (HORZ_4/VERT_4 forbidden at 128)
+ a 128-capable BlockDecoded grid (stride 18->34); ncc 1839->1875 and the C1 bundle 7208->7244. (2) the
5.11.34 sbMask (31 vs 15, via a new AV1TILE_SB128) at the two sites that hardcoded `& 15`, plus the 64x64
residual chunk split in BOTH residual drivers. (3) the un-gate — the SB loop derives sbSize/sbSize4 from the
flag and the blanket reject is deleted. RESULT: size-16x16/32x32/64x64, quantizer-32, cdfupdate and mv all
match their PUBLISHED reference MD5s byte for byte. Also fixed: programs/smoke.cyr had hardcoded
`drishti_version() != 700` and had been FAILING since the version passed 700 — undetected because `make build`
never RAN it; it now runs in the gate. STILL OPEN: E2d — a 128-SB decode defect that a controlled sweep
proved is NOT lossless and NOT loop restoration (both original attributions REFUTED); minimal reproducer now
in the gate: the same 352x288 source with only `--sb-size` differing matches at 64 and desyncs at 128. Needs
partial SB coverage in BOTH dimensions but is also content-dependent. E2b (inter reconstruction rounding,
max|d| 2..4, reproduces with CDEF+deblocking both off) and E2c (inter entropy desync) remain. 38 suites,
**30,246** suite + **7,410** fuzz, all six gates green; `make conformance` 16 matched / 5 known-gap /
0 regressed. [[av1-decode-remaining-tracks]]

**0.7.125** — cut 2026-07-21, tagged 0.7.125 (user's git). **PHASE D1 — SEGMENTATION decodes end-to-end to
PIXELS (intra + inter).** The full spatial-config segment-id path: `Default_Segment_Id_Cdf[3][8]` added to the
ncc blob (1812→1839; the C1 saved-CDF bundle grows in lockstep 7181→7208, all downstream offsets +27);
`av1_neg_deinterleave` (9.2.4) + `av1_read/write_segment_id` (5.11.11 spatial predictor — pred/ctx/clamp);
`intra_segment_id` (5.11.9) + `inter_segment_id` (5.11.10) wired with the SegIdPreSkip ordering; a tile-scoped
`AV1TILE_SEGIDS` map grid stamped per block; a per-block `AV1TILE_CUR_QINDEX` (via `av1_get_qindex_ignore_delta`)
feeding BOTH `av1_transform_block` + `av1_transform_block_inter` so a segment's `SEG_LVL_ALT_Q` changes its
dequant. Keyframe fh carried in `AV1TILE_SEG_FH` (distinct from `AV1TILE_FH`). SCOPE: `av1_seg_supported`
decodes only update_map=1/temporal=0/update_data=1 (+ no lossless-boundary-crossing segment); the temporal /
copied-map / feature-inheritance configs REJECT cleanly (need a DPB-saved seg map — follow-on). WITNESSES
(teeth-verified): a 2-segment inter frame (`test_seg_per_segment_qindex`) + a 2-segment keyframe
(`test_intra_seg_per_segment_qindex`) reconstruct different pixels per segment; plus neg_deinterleave spec
pins, neg_interleave inverse, pred/ctx oracle, the gate + SegIdPreSkip/LastActiveSegId derivation, and a
hostile out-of-range segment symbol clamped. Adversarially reviewed (5 lenses × find→verify, 18 agents): 2/13
confirmed — FIXED the encode/decode skip-block mirror (a skip block's segment_id is DERIVED = pred by the
decoder; a plan claiming ≠ pred now surfaces DR_ERR_BOUNDS, witnessed); the other (frame-level DeltaQ*Dc/Ac
per-plane deltas passed as 0 to dequant) — PRE-EXISTING + orthogonal (it affects non-segmented frames equally,
not a D1 regression) — is fixed in the NEXT cut, on top of this one, NOT in 0.7.125 (see CHANGELOG
`[Unreleased]`). 38 suites, **30,085** suite + **7,410** fuzz, all six gates green at this cut. STILL OPEN:
D1 temporal follow-on, per-SB delta-q/lf (D2), a conformance harness (Phase E). [[av1-decode-remaining-tracks]]

**[Unreleased, on top of 0.7.125]** — **frame-level per-plane DeltaQ*Dc/Ac deltas (7.12.2) now reach the
dequant** (the second confirmed D1-review finding; PRE-EXISTING, not a D1 regression). Both
`av1_transform_block` and `av1_transform_block_inter` thread the per-plane delta via
`av1_plane_dc_delta`/`av1_plane_ac_delta` (av1_quant.cyr — DC = DeltaQYDc/UDc/VDc by plane, AC = 0 luma /
DeltaQUAc/VAc chroma), each reading it off the fh its own lane already resolves qindex from (SEG_FH intra /
AV1TILE_FH inter; fh==0 → deltas 0, the pre-fix behaviour for a bare test tile). Applied only on the
non-lossless path (a lossless block keeps dc_q(0)/ac_q(0) for its WHT; also shields the deltas-blind
qindex==0 lossless shortcut from a hostile base_q-0-with-delta stream). WITNESSED intra + inter (a non-zero
DeltaQYDc reconstructs at the shifted DC quant vs a delta-0 oracle) + a plane→field selection unit test, all
teeth-verified. 38 suites, **30,105** suite assertions, all six gates green.

**0.7.124** — cut 2026-07-21, tagged 0.7.124 (user's git). **MIXED-TILE BlockDecoded FIX — closes the C2
reconstruction follow-on.** av1_transform_block_inter never raised BlockDecoded, so a DIRECTIONAL intra
block whose above-right/below-left neighbour was a prior INTER block in the same SB read have_ar/have_bl=0
(fallback) instead of the decoded neighbour — a SILENT mis-prediction for mixed inter+intra tiles. Fix: new
av1_bd_mark_block marks an inter block's whole footprint (all planes, skip AND non-skip) in BlockDecoded at
the end of av1_decode_block_inter, using the SAME SB-relative plane-4x4 coords as the intra
av1_transform_block (base_r=(r&15)>>suby etc.), clamped to the tile window. Decode-only (the encode never
predicts). WITNESS (test_mixed_tile_blockdecoded): a 64x64 SB split into four 32x32 — TL/TR/BR skip-inter
(MV 0 → = ref), BL a D45 DIRECTIONAL intra whose above-right is the INTER block TR. Decoding with two refs
differing ONLY in TR's region, BL's pixels change (it reads TR's bottom row via have_ar=1); TEETH-verified —
neutering av1_bd_mark_block makes BL ignore TR (bl_diff=0). Small localized fix, teeth-decisive, no full
workflow review (proportionate). 38 suites, **29,801** suite + **7,410** fuzz, all six gates green. STILL
OPEN: segmentation/delta-q (Phase D — the next big gate for a real inter frame), a conformance harness
(Phase E). [[av1-arc-cannot-close-yet]]

**0.7.123** — cut 2026-07-21, tagged 0.7.123 (user's git). **C2 RECONSTRUCTION — an intra block inside an
inter frame now decodes to PIXELS.** The mode-info fork (0.7.122) read the intra Av1ModeInfo into AV1FB_MI;
this reconstructs it. DECODE (av1_decode_block_inter is_inter=0 branch): build an Av1Block from that mode
info (availability incl. sub-8x8 chroma avail_uc/avail_lc, the intra read_tx_size) and run the KEYFRAME
driver av1_residual (intra predict + coeff + reconstruct, skip-aware — av1_transform_block gates coeff reads
on AV1MI_SKIP). ENCODE: write intra tx_size + a NEW av1_residual_intra_encode (the IS_INTER=0 analogue of
av1_residual_inter_encode, reusing the shared coeff-encode leaf with the intra ttx context; no var-tx). New
av1_intra_store_mode/av1_intra_store_block write is_inter=0 / RefFrame[0]=INTRA / RefFrame[1]=NONE into the
MV grid + the intra YModes/UVModes grids. WITNESS (test_intra_block_reconstruct): a 32x32 DC intra block +
DC+AC residual at the tile origin (no neighbours → DC=128) round-trips av1_encode_inter_tile →
av1_decode_inter_tile == an independent DC-predict + av1_reconstruct oracle, residual demonstrably moving
pixels off 128. Teeth: neutering EITHER the encode residual driver OR the decode av1_residual reddens the
oracle match. Adversarially reviewed (8 agents, 4 lenses): **0 confirmed, 4 refuted** (all the same lossless
tx-size concern, harmless since lossless is frame-global — no ctx-dependent symbol, deblock off); the one
real inconsistency it surfaced (lossless encode stored max_rect vs decode TX_4X4) is FIXED. **KNOWN
LIMITATION (roadmap C2 follow-on):** av1_transform_block_inter never sets BlockDecoded, so a DIRECTIONAL
intra block whose above-right/below-left neighbour is a prior INTER block in the same SB reads fallback
availability — correct for the witnessed case, not reachable in a full frame yet (segmentation etc. reject a
mixed inter frame earlier). 38 suites, **29,799** suite + **7,410** fuzz, all six gates green. STILL OPEN:
the mixed-tile BlockDecoded fix, segmentation/delta-q (Phase D), conformance harness (Phase E); a real .ivf
does not decode past its first few non-key frames. [[av1-arc-cannot-close-yet]]

**0.7.122** — cut 2026-07-21, tagged 0.7.122 (user's git). **C2 — the intra-block fork inside an inter
frame (intra_block_mode_info, 5.11.24): the MODE-INFO half.** An inter frame's block can be intra
(is_inter=0); that fork was rejected. Now its mode-info decodes: a new neighbour-free Size-Group Y-mode CDF
(Default_Y_Mode_Cdf[4][13], appended to the ncc blob at 1756 → blob grows 1756→1812, so the C1 saved-CDF
bundle layout shifts +56 in LOCKSTEP — validated by the sentinel round-trip); av1_read_y_mode/write_y_mode;
av1_read_intra_block_mode_info/write (Y-mode + angle + uv + cfl + filter-intra, REUSING the keyframe intra
reads) into an embedded Av1ModeInfo on the block record (AV1FB_MI); wired into av1_inter_frame_mode_info on
BOTH lanes (new has_chroma/enable_filter_intra/lossless params). RefFrame[0]=INTRA, RefFrame[1]=NONE. SCOPE
(user chose this split): mode-info READ/WRITE only — the RECONSTRUCTION (intra predict + residual for an
intra block in an inter tile) is the coupled follow-on, so av1_decode_block_inter/encode reject is_inter=0
at RECONSTRUCTION (the reject MOVED from mode-info). WITNESS: test_intra_block_mode_info (round-trips all
fields, 4 scenarios × 4 Size-Groups, both CDF modes), test_ymode_cdf_valid (well-formed + exact spec
spot-values), an integration round-trip through av1_inter_frame_mode_info. Teeth: 13→12 symbol count
desyncs; a corrupted blob value reddens the spot-check. CDF SOURCING: the Y-mode values are from the AV1
spec additional-tables annex (10.additional.tables.md), extraction validated BYTE-IDENTICAL against the
already-committed Default_Cfl_Sign_Cdf (libaom mirrors were unreachable — a known limitation). 38 suites,
**29,793** suite + **7,410** fuzz, all six gates green. STILL OPEN: the intra-block RECONSTRUCTION (the C2
follow-on), segmentation/delta-q (Phase D), conformance harness (Phase E); a real .ivf does not decode past
its first few non-key frames. Next: the C2 reconstruction (intra block → pixels). [[av1-arc-cannot-close-yet]]

**0.7.121** — cut 2026-07-20, tagged 0.7.121 (user's git). **CROSS-FRAME CDF INHERITANCE (C1) — the 7.20
save / 7.21 load, implemented + witnessed**, plus the sign-bias MV-negation witness (Phase C). CDF
inheritance: a non-key frame whose primary_ref_frame != NONE starts its six adaptive-CDF families from the
DPB slot ref_frame_idx[primary_ref_frame]'s saved bundle instead of the defaults; every frame saves its
exit context into refresh_frame_flags-marked slots. New per-slot AV1REF_SAVED_CDF bundle (Av1RefState);
av1_cdf_bundle_new/save/load + av1_tile_inherit_cdfs (BOTH lanes) in av1_intertile.cyr; the save loop in
av1_frame_dec_finish. The blanket primary_ref!=NONE reject is LIFTED; a primary_ref selecting a slot with
no saved bundle rejects at the inherit (malformed). disable_frame_end_update_cdf=1 saves the frame's
INITIAL context (q-bucket defaults or the inherited source bundle), reconstructed tile-independently — so
an adapting AVIF still (reduced forces the flag) is NOT rejected. An adapting non-tile0 context_update_tile_id
is rejected (only tile0 retained — a later bite). WITNESSES: test_cdf_inheritance (frame2 compressed against
frame1's ADAPTED CDFs decodes only WITH inheritance, desyncs against defaults; save pinned to frame1's actual
adapted coeff CDFs), test_cdf_bundle_roundtrip (all six families save+load exact, ASYMMETRIC per-family
sentinels — catches the symmetric-load bug the inheritance round-trip cannot), test_cdf_save_populates_slots
(finish-save respects refresh_frame_flags + saves initial defaults), test_cdf_multitile_ctx_rejected. **A
16-agent adversarial review (5 lenses) found 8 REAL issues** — the multi-tile context_update_tile_id
mis-save, the AVIF over-reject I introduced, an OOM null-deref, and three witness-coverage gaps — ALL fixed
here and re-verified by mutation (the review earned its keep on a silent-corruption-prone module). The
sign-bias negation witness (test_inter_tile_signbias_negation): a 4-SB tile where a NEARESTMV block's
predictor is the NEGATED MV of a cross-bias ALTREF neighbour; decoded MI-grid MV + pixels flip with ALTREF's
order hint (mutation-verified necessary AND sufficient). 38 suites, **29,593** suite + **7,410** fuzz
assertions, all six gates green. STILL OPEN: the intra-block fork inside an inter frame (C2, rejected),
segmentation / delta-q (Phase D), a conformance harness (Phase E); a real .ivf does not decode past its first
few non-key frames; the "encoder" is a plan-driven bitstream writer. Next: C2 (intra fork). [[av1-arc-cannot-close-yet]]

**0.7.120** — cut 2026-07-20, tagged 0.7.120 (user's git). **COMPOUND / BACKWARD-REF INTER FRAME DECODES
THROUGH THE STREAM** (Phase C). Rolls up three commit-stacked bites: (1) the realistic order-hint header
(seq enable_order_hint=1, explicit primary_ref_frame f(3), order_hint, get_relative_dist non-zero on
decoded data for the first time — test_inter_oh_header_parseback + test_inter_stream_motion_oh); (2)
`RefFrameSignBias` derived + wired (spec 7.20, the **signed** get_relative_dist > 0, NOT av1_ref_dist's
Abs) into a new AV1TILE_SIGNBIAS buffer on both lanes and onto the per-block MV context — av1_mvctx_set_signbias
previously had ZERO callers, so the compound MV-candidate dedup silently saw all-forward bias (safe only
while no decoded frame had a backward ref); (3) the payoff — **test_inter_stream_compound_oh** drives a real
GOP through av1_decode_stream: KEY → content A (slot 0, order_hint 2, forward) → content B (slot 1,
order_hint 8, **backward**) → a compound AVERAGE frame (reference_select=1, LAST→slot 0, ALTREF→slot 1). The
decoded frame == an independent av1_mc_pred_compound(A,B) oracle AND differs from either single-ref MC (both
refs demonstrably contribute); the sign-bias derivation runs on genuine live DPB order hints for the first
time. TEETH: the compound oracle is live (a 1-unit MV perturbation reddens 1728 px); forcing the parser to
drop reference_select reddens ONLY this stream test while the tile-level test_ir_compound (sets the field
directly, no parse) stays green — the guard is on the frame-header parse path, not an aliased oracle. **NOT
DONE, stated plainly:** witnessing the sign bias actually **negate** an MV in the candidate dedup needs a
cross-bias inter NEIGHBOUR (an isolated block has an empty candidate stack → zero predictor → bias-invariant),
so that remains a later bite; cross-frame CDF inheritance, the intra-block fork, and segmentation still
reject; a real .ivf still does not decode past its first few non-key frames. The "encoder" is a plan-driven
bitstream writer; no external conformance vector has been run. 38 suites, **29,553** suite + **7,410** fuzz
assertions, all six gates green. (The 0.7.119 entry below reads "1,140 fuzz" — a stale copy predating
0.7.118's decode-path fuzzing, which raised it to 7,410; corrected here and in the README.) Next: the
sign-bias MV-negation witness, then cross-frame CDF inheritance (Phase C), then segmentation/delta-q (Phase
D), then a conformance harness (Phase E). See docs/development/roadmap.md "HONEST STATUS". [[av1-arc-cannot-close-yet]]

**0.7.119** — cut 2026-07-20, tagged 0.7.119 (user's git). **FIRST MOTION-WITNESSING INTER FRAME DECODE
FROM REAL BYTES** (Phase C part 1). Preceded by a scoping workflow that CORRECTED my own premise: a
degenerate inter frame ALREADY decoded E2E (test_inter_stream_e2e) — but over a FLAT-128 reference (intra
encode lane is skip-only), so MC of any MV yields 128 and the `==128` check survives skipping MC entirely.
NO decode had ever witnessed motion; that was the real gap, not "an inter frame decodes at all." So my
earlier "no inter frame has ever decoded" was too strong — corrected in the docs. TWO coupled tests, one
release: **C1a** (test_inter_stream_content) — a NON-FLAT reference from a stream via a non-skip inter
residual (the only content-producing encode path), proving the residual survives the full av1_decode_stream
route (only ever record-tested on hand-built tiles). TX_MODE_LARGEST + DC AND AC (DC-only is flat). Teeth:
zeroing the residual -> flat. **C1b** (test_inter_stream_motion) — KEY(flat) -> INTER(content) -> INTER(pure
MC of content by a small integer MV); decoded motion frame == independent MC of the content ref AND differs
from the unshifted content. Teeth: dropping the decode-side MV reddens both (2624 px diverge). Content
snapshotted via the 2-frame prefix before the DPB refresh overwrites it. **NOT DONE, stated plainly:** the
header is still the DEGENERATE one (error_resilient=1, enable_order_hint=0) — the realistic order-hint parse
path (explicit primary_ref_frame f(3), order_hint, get_relative_dist, RefFrameSignBias) is the NEXT bite.
The oracle shares av1_mc_pred_block, so this pins WIRING not MC math (same scope as test_inter_tile_e2e).
Single-ref forward-only SIMPLE only; compound/backward refs OUT (RefFrameSignBias never derived —
av1_mvctx_set_signbias has 0 callers); CDF inheritance / intra fork / segmentation / delta still reject. A
real .ivf does NOT decode past its first non-key frame. LESSON: the scoping workflow caught that my own
"no inter frame decodes" was imprecise — a degenerate one did; what was missing was a motion-WITNESSING
decode. Verify claims against a running test, not memory of the arc. 38 suites, **29,508** suite + **1,140**
fuzz, all six gates green. Next (Phase C part 2): the realistic order-hint-enabled header — seq
enable_order_hint=1 + per-frame order_hint + explicit primary_ref_frame=7, exercising get_relative_dist and
the order-hint machinery on a decoded frame for the first time. [[av1-arc-cannot-close-yet]]

**0.7.118** — cut 2026-07-20, tagged 0.7.118 (user's git). **THE AV1 DECODE PATH IS NOW FUZZED**
(roadmap item 12). The 0.7.116 audit found the only fuzz harness (tests/drishti.fcyr) contained ZERO
codec symbols — IVF + generic bit readers only, so "fuzz from day one" was true only of the container.
tests/av1_decode.fcyr hammers av1_decode_obus / av1_decode_stream / the OBU iterator with mutated OBU
streams and asserts the trust-no-input contract: never crash, never OOB, never hang; every outcome is a
valid frame or a documented DR_ERR_* / AV1-family (band 10..29) code. PASSES from a real
reduced-still-picture keyframe seed: single-byte mutation across the whole stream x interesting values;
every truncation prefix; OBU leb128 size-field attacks; 400 random-garbage rounds + all-zeros/all-ones;
300 rounds corrupting ONLY the tile payload with headers valid, so the mutation reaches the symbol
decoder / partition walk / reconstruction. +6,270 fuzz assertions (1,140 -> 7,410). THE HARNESS WAS
CANARY-VERIFIED (the "test the harness before the code" discipline): removing the OBU obu_size<=remaining
guard makes a lying size yield an OOB payload and the harness's per-OBU "payload inside buffer" assertion
reddens (rc=174). FINDING worth recording: the DEEP decode path is STRUCTURALLY safe, not guard-based —
the arithmetic decoder reads size-matched CDFs, so garbage always decodes to in-range symbols and in-range
eob/coeff positions; removing a reconstruction-origin guard did NOT OOB from fuzz because the MI-bounded
partition walk + the frame border make it unreachable for a header-bounded frame. Two harness false
alarms fixed while building it: my known-code list first omitted the AV1 family band 10..29 (a harness
bug, not a decoder bug — the decoder correctly returns AV1_ERR_BAD_SEQ/BAD_FRAME on malformed headers).
38 suites, **29,494** suite + **7,410** fuzz assertions, all six gates green. Next remaining AV1 items
(roadmap): cross-frame CDF inheritance + intra_block_mode_info (module-sized, unblock real inter frames),
then the conformance-vector harness (the gating item). [[av1-arc-cannot-close-yet]]

**0.7.117** — cut 2026-07-20, not yet tagged (user's git). **TEST HARDENING — the compound-warp lane
dispatch was UNTESTED.** The 0.7.116 audit flagged (item 16) that a use_warp0<->use_warp1 swap in
av1_mc_pred_compound SURVIVED THE ENTIRE SUITE across four test files; I confirmed it by mutation before
trusting the finding. The per-reference warp gating had no witness. Code was correct all along — a
coverage hole, not a bug. WHY INVISIBLE: every compound-warp test used ONE frame + ONE model for both
refs, so warping ref0 == warping ref1 pixel-for-pixel, and the "mixed lane" test only asserted the two
mixed cases DIFFER — symmetric, and AVERAGE is commutative, so a swap merely EXCHANGES them and every
symmetric assertion passes both ways. THE FIX: distinct content for the two refs, then pin
mixed(ref0=warp, ref1=trans) to an ABSOLUTE oracle. Threshold-free: the finals-averaged oracle
double-rounds vs combining intermediates (~26 LSB inherent gap), so rather than a magic tolerance the
assertion is `dcorrect < dswapped` — m10 tracks the correct lane (~26) closer than the swapped one
(~119). Swap now reddens (1 failure). DEFERRED WITH REASON: the audit also suggested replacing the
linear-ramp it_ref_frame (27 sites); most are decode-vs-oracle comparisons where a shared ramp hides
nothing, and the filter-sensitive tests (BILINEAR/OBMC/sub-8x8) already carry non-linear refs — a blanket
swap would churn hardcoded goldens for little gain, so it stays a per-test fix. LESSON: "they differ" is
not a lane test when the operation is commutative and the swap exchanges the operands — pin to an
absolute oracle, and a relative-ordering assertion (closer-to-correct-than-to-wrong) beats a magic
tolerance when the oracle is only approximate. 38 suites, **29,494** suite + **1,140** fuzz assertions,
all six gates green. Next: decode-path fuzzing (roadmap item 12 — the cheapest confidence win, and the
one the audit showed the "fuzz from day one" claim had overstated).

**0.7.116** — cut 2026-07-20, tagged 0.7.116 (user's git). **ARC AUDIT + SILENT-MIS-DECODE REJECTS + the
stale-band fix. THE 0.7.x AV1 ARC DOES NOT CLOSE.** A full adversarial audit (doc claims / remaining gates /
deferrals / test quality / charter, 21 agents, every critical+major finding independently re-verified)
returned canClose=FALSE, and not close. **CORRECTNESS:** (a) inter prediction no longer leaves the MI-grid
overhang band stale — the plane loop clamped to the visible frame, so on any frame whose dims are not a
multiple of 8 the band [FrameWidth, MiCols*4) was never written, while spec/dav1d/libaom all predict the
NOMINAL extent into padded storage and that band IS read back (av1_cdef_get_at gates on cand_r < mi_rows,
not plane dims; av1_deblock walks the full MI grid). DrFrame now carries its ALLOCATED extent (152->200
bytes); writers bound against it, reference reads still clamp to VISIBLE. Witnessed on BOTH axes — the
width half only became testable after adding a RIGHT-cut (28x32) fixture, since a 32-wide frame has no
horizontal overhang. (b) SEVEN silent mis-decodes converted to clean rejects at the shared chokepoint:
primary_ref_frame != PRIMARY_REF_NONE on a non-key frame (cross-frame CDF inheritance unimplemented — such
a frame decoded its FIRST symbol with wrong probabilities and returned DR_OK on garbage, and essentially
every non-key frame a real encoder emits sets it), segmentation_enabled, delta_q_present, delta_lf_present,
allow_intrabc, allow_screen_content_tools. **A STRUCTURALLY BROKEN GATE:** `make lint` COULD NOT FAIL ON
DEFERRALS — Makefile matched only `^\s*warn ` while cyrlint prints "N untracked deferrals" and itself exits
0 on them; the gate had been reporting success with 8 present. Fixed; all 8 resolved (6 STALE, describing
work landed 0.7.92-0.7.113; 2 false positives). This is the THIRD broken measuring instrument this arc
(after the tail-piped gate check and the mutation scorer whose regex never matched) — see
[[verify-the-harness-before-the-code]]. **DOCS:** "THE INTER MODE-INFO READ LAYER IS COMPLETE" was STILL
false, the exact string the 0.7.79 audit flagged, for the same structural reason (av1_intermode.cyr rejects
segmentation/delta-q/delta-lf/the intra fork before reading anything); nine sites still said only
scaled-ref/BILINEAR remained (landed 0.7.108/0.7.110); state.md carried TWO mutually inconsistent assertion
totals ~1000 lines apart, one 588 short; "fuzzed from day one" was overstated — the single harness contains
ZERO codec symbols and the 1,140 figure has not moved in 64 releases. **THE VERDICT:** the roadmap's
criterion (decode conformance-clean + encode round-trip-clean) is unmet on both halves. NO external
conformance vector has ever been run — every AV1 test decodes bytes drishti's own writer produced, which
docs/guides/verification.md itself says proves nothing about a bug shared by both lanes. The "encoder" is a
plan-replay BITSTREAM WRITER with no forward transform, quantiser, mode decision, motion search or rate
control. And an inter FRAME still does not decode. Accurate statement: **0.7.x delivers a complete profile-0
keyframe decoder and a complete set of inter-prediction PRIMITIVES; inter frames, conformance, decode-path
fuzzing and a real encoder all remain.** roadmap.md now carries the 16 itemised remaining items with sizes.
38 suites, **29,492** suite + **1,140** fuzz assertions, all six gates green. LESSON: the arc-end audit
found MORE than any single bite's review, because it asked "is this claim true?" of prose that had been
re-read dozens of times without being checked against code — [[av1-arc-end-audit]]'s premise, confirmed.

**0.7.115** — cut 2026-07-20, tagged 0.7.115 (user's git). **INTER-INTRA BLOCKS MAY OVERHANG THE FRAME
EDGE — THE LAST TRACKED AV1 DECODE GAP CLOSES.** Both the decode reject and its encoder mirror are gone.
av1_intra.cyr: av1_intra_predict keeps its EXACT signature as a wrapper (Cyrius does not hard-fail a wrong
ARG COUNT, so changing it would have silently broken a dozen call sites) and delegates to a new
av1_intra_predict_gen taking (out_buf, out_stride) — the same split av1_warp_pred_gen/av1_warp_pred_block
already use; only the writeback branches, the reference edges still come from the frame. av1_mc.cyr: a new
Av1_McIntra scratch; av1_mc_pred_interintra_w predicts the intra half into it at the NOMINAL stride and the
blend reads values from there. **WHY STAGING RATHER THAN RELYING ON 0.7.114's PADDING:** the padding makes
the nominal intra write SAFE, but writing it to the frame would leave a RAW, UNBLENDED intra prediction in
the overhang band — different from what every other inter block leaves there, since the plain inter path
clamps. Staging keeps an edge-cut inter-intra block touching exactly the pixels a plain inter block touches,
so this bite changes no behaviour outside the blocks it enables. PROOF: a 32x28 4:2:0 fixture (MI grid 32
rows vs a visible 28) with a BLOCK_16X16 inter-intra block at pixel (16,16) overhanging by 4 luma rows,
across four mode/wedge combinations. TWO assertions carry it — the visible region must actually be BLENDED
(differ from a plain-inter MC) and the overhang band must be left UNTOUCHED. MUTATIONS (3, all red):
reverting the staging writes exactly 64 samples into that band (16 cols x 4 rows, matching the review's
independent measurement); re-inserting the decode gate; re-inserting the encoder mirror.
**A FIXTURE MISTAKE WORTH RECORDING:** the first attempt failed with DR_ERR_BOUNDS at encode and I chased
the edge cut, then the MI-row count, before finding the real cause — the fixture never set
AV1_SEQ_ENABLE_INTERINTRA. Isolating with a no-edge-cut control (which also failed) is what ruled the edge
out in one step; guessing at the geometry twice cost more than that control would have. ALSO: an unscoped
`sed -i` while debugging rewrote a shared tile-construction line in FIVE other tests — `sed -i` over a test
file applies to every match, and the pattern was not unique. Use a python replace scoped to the function's
byte range, and always re-run the whole suite after a debugging edit. **KNOWN GAP, NOW TRACKED RATHER THAN
LATENT:** the plain inter path CLAMPS predictions to the visible plane, so for a frame whose dims are not a
multiple of 8 the band [FrameWidth, MiCols*4) is never written by inter prediction. Spec/dav1d/libaom all
predict over the NOMINAL extent into padded storage, and that band IS read back — av1_cdef_get_at gates
availability on cand_r < mi_rows rather than the plane dims, and av1_deblock iterates the full MI grid — so
an edge-cut INTER frame can differ from a conformant decoder in visible pixels via CDEF taps. Intra
keyframes do NOT have this problem (av1_intra_predict writes the nominal extent). Fixing it needs
av1_mc_pred_block's bounds guard to bound against the ALLOCATED extent rather than the visible plane, which
likely means storing alloc_w/alloc_h on DrFrame. 38 suites, **29,462** suite + **1,140** fuzz assertions,
all six gates green. Next: **the stale overhang band above**, then conformance vectors + the encode lane.

**0.7.114** — cut 2026-07-20, tagged 0.7.114 (user's git). **SECURITY: HEAP BUFFER OVERFLOW IN THE AV1
INTRA DECODE PATH.** A conformant keyframe whose dimensions are not a multiple of the superblock size
could make the decoder write PAST THE END of a plane allocation and still return DR_OK. Measured: a 64x40
mono keyframe with one legal PARTITION_NONE/BLOCK_64X64 block wrote **2048 bytes** beyond the buffer.
THE DEFECT: prediction writes a block's NOMINAL extent through the deliberately-unchecked dr_frame_set,
and that extent exceeds the visible frame two ways — (1) MiCols*MI_SIZE already exceeds FrameWidth by up
to 7 samples (MiCols = 2*((W+7)>>3)); (2) a block may overhang the MI grid by a further half-1 MI units
because decode_partition only requires the block's HALF to be inside (has_rows/has_cols) — 7 MI = 28 luma
samples for a BLOCK_64X64. The decode border was 8. For 64x40 the buffer held 56 rows while the block
wrote 64, so rows 48..63 landed outside. **NOTHING CAUGHT IT BECAUSE EVERY FIXTURE IN THE CORPUS WAS A
MULTIPLE OF 64** — no test block had ever overhung. Reachable from ORDINARY video, not just crafted input.
THE FIX: dr_frame_new_ext allocates to an explicit (alloc_w, alloc_h) while REPORTING the visible dims;
dr_frame_new is now a wrapper passing visible for both, so every other caller is unchanged. The AV1
decode path allocates to the MI GRID (av1_decode_alloc_w/_h, which max() against the visible dims rather
than trusting two header fields to agree) with a 32-sample border, covering the 28-sample worst case.
(SUPERSEDED in 0.8.3: 128x128 superblocks raised the worst case to 60 samples, and the allocation is now the
SUPERBLOCK grid — see the 0.8.3 CHANGELOG.)
Reported plane dims untouched, so CDEF/LR/superres/output crop still measure the visible frame. NOT merely
defensive padding: the overhang band is READ BACK by deblocking and CDEF into visible output, so clamping
the write would have produced WRONG PIXELS rather than a fix (the intra-parity lens established this, with
the spec + dav1d + libaom all blending over the nominal extent into padded storage). dr_frame_new_ext also
reorders its guards so an oversize frame reports OVERSIZE rather than being masked by the new
alloc-consistency BOUNDS check. PROOF: a canary alloc'd immediately after the plane buffer, with the
ADJACENCY ITSELF asserted so the test fails loudly rather than quietly stopping witnessing if the
allocator changes. Reverting the border to 8 clobbers exactly 256 u64 words = 2048 bytes — matching the
original probe AND an independent hand calculation (three concordant measurements). MUTATIONS (5 on the
decode site, all red) incl. **border 27 vs 32**, one below the worst case, pinning the BOUND and not just
its sufficiency. HOW IT WAS FOUND: an adversarial review of the INTER-INTRA overhang gate. The gate's
premise — "plain intra blocks survive an overhang" — was FALSE; the gate is sound but over-strict, and
the real bug was in the path nobody was looking at. LESSON: a gate's stated justification is a hypothesis,
not evidence; this one had been read past for many releases. Also: a corpus whose fixtures all share an
alignment cannot witness ANY alignment-dependent bug — the 64-multiple habit hid this for the whole arc.
38 suites, **29,442** suite + **1,140** fuzz assertions, all six gates green. Next: **the inter-intra
overhang gate itself** — now that the allocation covers the nominal extent, lift it and blend over the
NOMINAL w x h (what spec/dav1d/libaom all do) rather than the clamped extent; note the plain-inter clamp
at av1_intertile.cyr leaves the same band stale for every edge-cut inter block and is part of that bite.

**0.7.113** — cut 2026-07-20, tagged 0.7.113 (user's git). **SUB-8x8 CHROMA SIBLING-MV PREDICTION (spec
5.11.5 compute_prediction) — the sibling-span gate is LIFTED on both lanes.** At 4:2:0 four BLOCK_4X4 luma
blocks share ONE 4x4 chroma unit, and the spec does NOT predict it with a single MV: it emits FOUR 2x2
quadrants, each borrowing the MV of the sibling whose luma quarter it covers, read from the MI grid at
(candRow+r, candCol+c). Only the bottom-right sibling (odd MiRow AND odd MiCol) carries the chroma, so it
performs all four. Affects ORDINARY content (4x4/4x8/8x4 at 4:2:0 are common) and was previously rejected
outright rather than guessed. av1_intertile.cyr: the 0.7.112 emission loop is now LIVE — when the plane's
residual extent exceeds one prediction (only when a luma dim is 4 AND that axis is subsampled) each quadrant
reads its own sibling's cell for ref / MV / interp filters. Everything the block-level machinery adds is
spec-impossible at these sizes (inter-intra needs MiSize>=BLOCK_8X8 per 5.11.28; warp needs a nominal plane
block >=8x8 which a 2x2 quadrant never is), and a COMPOUND sibling has no single MV to lend so it is rejected
rather than silently borrowing list 0. New av1_inter_some_use_intra transcribes the someUseIntra scan (which
collapses the borrow to one whole-extent prediction when any covered cell is intra), CLIPPED to the grid —
blocks legitimately overhang the frame-sized MI grid and av1_mv_grid_cell is unchecked pointer arithmetic, so
an unclipped scan is an OOB read at the frame edge. PROOF: a 32x32 4:2:0 tile whose nested plan reaches four
BLOCK_4X4 leaves at MI (6..7,6..7) with FOUR DISTINCT MVs, each with a distinct dx+2*dy, against a NON-LINEAR
reference — itw_ctx420's x+2y ramp shifts by exactly dx+2*dy so two MVs sharing that sum give identical
pixels and the fixture would witness NOTHING (the 0.7.101 OBMC trap); the test also asserts the quadrants are
pairwise distinct so a later edit cannot make them alias. A second fixture gives each sibling a DUAL FILTER
pair with a sub-pel MV, since at 2x2 both w<=4 and h<=4 and the narrow remap collapses EIGHTTAP with SHARP —
only mixing EIGHTTAP against EIGHTTAP_SMOOTH makes the borrowed dir0/dir1 pair observable. MUTATIONS: 14 run,
**13 red** (both baseX/baseY forms, both candRow/candCol maskings, the wrong-sibling swap, forcing the
single-prediction path, borrowing list 1, the swapped filter pair, and all four someUseIntra leaf properties).
**TWO RESULTS WORTH RECORDING:** (a) reverting the 0.7.112 storage hoist NOW TURNS THIS RED (12 of 16 chroma
pixels), retroactively supplying the witness that bite could not have — the carrier's own unwritten cell reads
as INTRA_FRAME, someUseIntra fires and the prediction collapses; (b) the DRIVER's someUseIntra call SURVIVES
DELETION and is REPORTED AS UNWITNESSED — drishti's inter tile decode has no is_inter==0 path so no sibling
can be intra in a well-formed stream. Transcribed anyway (the spec has it; a future intra-in-inter bite makes
it live; and it is what turns a missing hoist into a collapsed prediction rather than a borrow of garbage) and
pinned by a DIRECT LEAF TEST rather than a claimed stream witness. ALSO FIXED: a citation I FABRICATED in
0.7.107 — av1_mc.cyr cited "6.10.22" for predW = Block_Width[MiSize] >> subX; no source supports that number,
I invented it while paraphrasing a verifier's file:line reference. Now names compute_prediction. 38 suites,
**29,418** suite + **1,140** fuzz assertions, all six gates green. Next: **the inter-intra frame-edge
overhang** (av1_intra_predict writes the NOMINAL extent unclamped) — the last tracked AV1 decode gap; then
conformance vectors + the encode lane.

**0.7.112** — cut 2026-07-19, tagged 0.7.112 (user's git). **compute_prediction GROUNDWORK — OUTPUT-NEUTRAL.**
Two prerequisites for the sub-8x8 chroma sibling-MV bite, landed together because NEITHER is independently
verifiable. Preceded by a multi-source understand workflow (spec 5.11.33 compute_prediction + 5.11.38
get_plane_residual_size, dav1d recon_tmpl.c, libaom reconinter_template.inc) with three adversarial lenses;
the ordering lens REFUTED the draft plan's mutation list as unsound, and the fixture lens CONFIRMED the
central fixture EMPIRICALLY by building it in an isolated git worktree and running it.
**(a) STORAGE LOOP 1 HOISTED above prediction** (av1_inter_store_mode split out of av1_inter_store_block,
called before the plane loop on both lanes). The spec's decode_block writes YModes/RefFrames/Mvs/InterpFilters
BEFORE compute_prediction() and the rest after residual(); drishti deferred BOTH to block end, equivalent only
while nothing read the grid mid-block. **REQUIRED FOR LUMA, not just the sub-8x8 chroma case that motivated
it:** compute_prediction's someUseIntra scan reads RefFrames at (candRow+r, candCol+c) and at LUMA
candRow/candCol ARE the block's own MiRow/MiCol; the grid is zero-initialised and AV1_INTRA_FRAME==0, so a
block that has not written its own cell reads ITSELF as intra -> geometry collapses, MV reads (0,0).
**(b) THE PLANE LOOP RESTATED IN SPEC TERMS** — planeSz/num4x4W/H/baseX/baseY/predW/predH with the spec's y/x
emission loop present but DEGENERATE (exactly one iteration for every currently-decodable block; predW x predH
differs from the num4x4*4 extent only when a luma dim is 4 AND that axis is subsampled — precisely the gated
sibling-span cases). OBMC moved OUTSIDE the emission loop (byte-identical while degenerate; per-quadrant it
would blend neighbours in up to 4x). Plus a BLOCK_INVALID guard: Subsampled_Size really does carry a -1
sentinel and av1_num_4x4_w would index OOB — unreachable for a legal stream, now a clean DR_ERR_BOUNDS.
**VERIFICATION, STATED PRECISELY BECAUSE MOST OF IT IS NOT MUTATION-COVERABLE YET:** the hoist has NO
available mutation witness and I CONFIRMED THAT BY BUILDING IT — reverting it leaves the whole suite green,
because nothing reads the grid mid-block today, which is exactly why it is output-neutral. NOT reported as
mutation-verified. For the loop restatement 2 of 7 mutations redden — the ones breaking COVERAGE (stepping by
a constant instead of predW/predH overlaps and overruns). The other five survive for a STRUCTURAL reason, not
a coverage gap: **while every sub-prediction shares ONE MV, the loop's PARTITIONING is unobservable**, because
splitting a translation MC into exactly-tiling sub-blocks with the same MV reproduces identical pixels — so
swapping n4w/n4h in the bounds, or taking predH from the wrong axis, still tile exactly and still survive.
Two more are proven tautologies under the gate ((c>>sx)*4 == (c*4)>>sx whenever bw4>=2, hence even MiCol) and
one is vacuous (Block_Width[planeSz] vs Block_Width[MiSize]>>subX differ on exactly the six gated sizes). ALL
become witnessable in the NEXT bite, where the quadrants carry DIFFERENT MVs. Evidence here = the
byte-identical suite (29,400 unchanged, ~1000 inter assertions incl. e2e pixel comparisons) + the two coverage
mutations. LESSON: an output-neutral restatement of a loop is only witnessed in its COVERAGE, never its
PARTITIONING, until the per-part inputs actually differ — do not claim otherwise. 38 suites, **29,400** suite
+ **1,140** fuzz assertions, all six gates green. Next: **lift the sibling-span gate and make the emission
loop live — per-quadrant chroma prediction borrowing each sibling's MV from the MI grid.** The fixture is
already proven constructible (four BLOCK_4X4 at MI (6..7,6..7) with four distinct MVs round-trip and each
luma quadrant is bit-exact vs its own-MV oracle); note that a GREEN LUMA witness is NOT evidence for the
hoist — luma reads the block's own ib and never touches the grid, so only a CHROMA comparison can redden it.

**0.7.111** — cut 2026-07-19, tagged 0.7.111 (user's git). **WITNESSES FOR THE is_scaled GATES THAT 0.7.110
MADE LOAD-BEARING.** Tests only, no shipped-code change. Until scaled references decoded these gates were
OUTCOME-NEUTRAL (a scaled ref was rejected by the MC layer whatever the warp gate decided), and **all three
were confirmed to SURVIVE mutation before these tests were written** — the honest way to find out what B5
actually needed. tests/av1_intertile.tcyr: three GLOBALWARP witnesses for spec 7.11.3.1 step 7's
`is_scaled(refFrame)==0` condition on useWarp==2 — the single-ref model build and EACH compound lane.
Dropping a conjunct makes that lane build a global model and call av1_warp_pred_gen on a scaled ref, which
still correctly refuses, latching DR_ERR_UNSUPPORTED where pixels were expected. The compound pair uses
exactly ONE scaled ref each (ref0-scaled / ref1-scaled) because a both-scaled fixture cannot tell the two
gates apart; the two orientations are additionally asserted to give DIFFERENT pixels. New it_ref_frame_scaled
(32x32, NON-LINEAR fill — it_ref_frame's x+2y gradient is reproduced exactly by every AV1 sub-pel filter and
so cannot distinguish predictions; the same trap 0.7.108 hit in the BILINEAR e2e). Plus a TWO-SOURCES-OF-TRUTH
test: "is this reference scaled?" is answered from Av1RefState METADATA (what av1_is_scaled reads -> GATES
warp) and from the DPB DrFrame's real PIXEL dims (what av1_mc_pred_core measures -> drives MC GEOMETRY).
Both disagreement directions pinned: metadata claiming UNSCALED over half-size pixels gives a clean latched
DR_ERR_UNSUPPORTED from the warp path; metadata claiming SCALED over full-size pixels decodes to the unscaled
global-MV translation. Hostile input must yield a sticky error or correct-per-pixels output, never a crash.
MUTATIONS: the three gates each red INDEPENDENTLY (1 failing assert each for the compound pair, confirming
the isolation), plus the warp-relax mutation caught by BOTH the gw-scaled reject assert and meta/pixel case A.
**THE LOCALWARP HALF NEEDED NOTHING — it was already fully witnessed**, and finding that out mattered: it
rests on a DIFFERENT mechanism (read_motion_mode 5.11.27 refuses to code the motion_mode symbol at all when
is_scaled(RefFrame[0]) — a SYMBOL-SCHEDULE property, not a prediction one), already covered on both lanes in
tests/av1_intermode.tcyr by the 0xA5 marker idiom plus an independent decode-side conformance test built from
the leaf writers (so a gate bug shared by the driver and its inverse cannot cancel). The original plan
conflated the two mechanisms; doing so would have produced a redundant test AND left the three GLOBALWARP
gates unwitnessed. LESSON: when a plan says "witness gate X", first MUTATE to find out which parts are
already covered — the answer here was "the half the plan emphasised, and none of the half it mentioned in
passing". 38 suites, **29,400** suite + **1,140** fuzz assertions, all six gates green. Next: the AV1 arc's
remaining decode gaps are the sub-8x8 chroma sibling-span and the inter-intra edge overhang (both cleanly
rejected, both tracked in roadmap.md), then conformance vectors + the encode lane.

**0.7.110** — cut 2026-07-19, tagged 0.7.110 (user's git). **SCALED-REFERENCE MC IS WIRED — the last
MC-GEOMETRY track closes.** A block whose reference differs in size from the current frame now decodes to
correctly scaled pixels instead of DR_ERR_UNSUPPORTED. Every motion mode (SIMPLE/OBMC/LOCALWARP/GLOBALWARP),
every compound and masked form, the full temporal-MV arc, every interpolation filter, and now every reference
geometry are in. **NOT "the inter arc is complete" — I wrote that first and it was an OVERCLAIM caught by
auditing the gates instead of re-reading my own prose ([[av1-arc-end-audit]]'s standing lesson, recurring).
TWO inter-prediction gaps remain, both still DR_ERR_UNSUPPORTED in av1_intertile.cyr:** (a) a sub-8x8 block
whose CHROMA UNIT SPANS SIBLING blocks (subx && bw4==1, or suby && bh4==1) — the spec's compute_prediction
predicts the full even-aligned chroma unit using the SIBLINGS' MVs from the MI grid, drishti predicts per
block; rejected on GEOMETRY ALONE before any symbol is read, so never silent garbage; (b) an INTER-INTRA
block OVERHANGING the frame edge — av1_intra_predict writes the NOMINAL extent without clamping to the plane.
The compound-type and motion-mode gates beside them are DEFENSIVE, not scope limits (a 2-value alphabet and a
3-value enum; unreachable from a conformant bitstream). av1_intertile.cyr's scope comment still listed OBMC,
compound, inter-intra and scaled MC as pending bites — re-derived from the actual gates this bite.
av1_mc_pred_core: the reference gate SPLIT BY KIND — bit-depth/subsampling mismatch stays a PERMANENT
DR_ERR_UNSUPPORTED (incomparable sample grids); EXACT dim equality is the fast-path selector; any difference
runs av1_mc_scale_valid then av1_mc_put_8tap_scaled. A non-conformant ratio (ref >2x larger or >16x smaller on
either axis) is now DR_ERR_BAD_HEADER — a bitstream violation, not an unsupported feature. WARP DELIBERATELY
KEEPS REJECTING a scaled ref, on TWO INDEPENDENT spec mechanisms that are NOT the same rule (the spec-fidelity
lens's correction): 7.11.3.1 step 7 gates useWarp==2 on is_scaled==0, while LOCALWARP is unreachable because
read_motion_mode (5.11.27) refuses to code the motion_mode symbol when is_scaled(RefFrame[0]). COMPOUND with
ONE ref scaled and one not now produces pixels on both lanes — NO code change needed (av1_mc_pred_compound
already routes each ref through av1_mc_pred_core independently), and it is genuinely reachable: 7.11.3.1
evaluates useWarp inside the per-refList loop, so ref0 can warp while ref1 scale-translates. PROOF: the five
fixtures that used to assert DR_ERR_UNSUPPORTED are now correctness KATs, chief among them **THE
CHROMA-COLLISION TRIPLE** — luma 23x17 / 23x18 / 24x17 ALL collide to 12x9 chroma against a 24x18 frame at
4:2:0, so the chroma PLANE dims are identical in all three; because 7.11.3.3 derives the scale factors from
LUMA the three must give THREE DIFFERENT results, and deriving them from plane dims collapses the checksums to
one value (mutation W1, red). That is exactly the case the old gate rejected because getting it wrong emits
plausible wrong chroma with no error. Compound anchored by AVERAGE-of-self vs the verified single-ref scaled
prediction + a mixed lane differing from both all-unscaled and all-scaled. MUTATIONS (8, all red): plane-vs-luma
scale factors, stepX/stepY swap, startX/startY swap, chroma sub forced to 0, dropping scale_valid, keeping the
old blanket reject (dead-path check), relaxing the warp reject, and dropping the compound flag.
**ONE DOCUMENTED NON-WITNESS:** the fast-path selector is EXACT dim equality, not "does the scale factor round
to 1<<14". Those genuinely differ — a 32768-wide frame with a 32767-wide ref rounds to a unit factor while
lastX still differs, so the unscaled path would read one column past the ref's last valid column at the right
edge. But it is UNREACHABLE here: dr_frame_new caps dims at DR_FRAME_MAX_DIM=16384 and the rounding cannot
collapse below 32768 (scale_factor==1<<14 needs (ref-cur)*16384 inside a window of half-width <= cur/2 <= 8192,
which no nonzero step of 16384 enters; the smallest cur where ref==cur-1 rounds to unit is exactly 32768, twice
the cap). The test pins the CAP and the ARITHMETIC rather than asserting it from a comment — per the 0.7.98
lesson I BUILT the witness first and it fails at frame allocation, not at the gate. The exact selector is kept
as the strictly safer form. 38 suites, **29,373** suite + **1,140** fuzz assertions, all six gates green.
Next: **B5 = witness the is_scaled gates that just became load-bearing** (the GLOBALWARP pixel witness and the
LOCALWARP symbol-not-consumed witness are DIFFERENT mechanisms and need separate fixtures; plus the
metadata-vs-pixel-dims disagreement case — Av1RefState governs gating, the DrFrame governs MC geometry).

**0.7.109** — cut 2026-07-19, tagged 0.7.109 (user's git). **THE SCALED CONVOLVE KERNEL (spec 7.11.3.4 with a
non-unit step) — OUTPUT-NEUTRAL, not yet wired.** The largest and riskiest bite of the track; only the wiring
(B4) and the is_scaled gate witnesses (B5) remain before inter frames decode end-to-end. av1_mc.cyr:
av1_mc_put_8tap_scaled — a SEPARATE kernel, not a put_8tap flag, because a non-unit step changes the sub-pel
PHASE from sample to sample so the filter row must be re-selected inside both loops; that also means the source
window is no longer a fixed rectangle (at the 2x bound a 128-wide block reads 262 source samples), so the
emu_edge gather serving the unscaled path (AV1_MC_MAX_GATHER=135) CANNOT be reused — the kernel clamps PER TAP
straight out of the DrFrame (av1_mc_8tap_clipped, clip INSIDE the tap loop) and needs no gather buffer at all.
Rounding family 6-ib / 6+ib / 6 mirrors put_8tap so the two agree bit-for-bit at step 1024. Phase 0 is inline
in both passes because drishti's table DROPS the spec's phase-0 identity row (index p is the spec's p+1): the
identity makes the H dot px<<ib and the V dot av1_round2(m, ib), sampling the CENTRE tap (t==3). New
Av1_McScaledMid (262*128 i64) with a DEDICATED lazy allocator — kept out of av1_mc_drv_scratch whose OOM check
is one disjunction (a partial failure there returns DR_OK with the pointer still 0 -> a wild write to address
0). PROOF: **K1, the identity differential, needs NO golden** — at scale 1<<14 the geometry gives step 1024 and
startX=(pos16<<6)+32, so the scaled kernel must reproduce the already-trusted av1_mc_pred_block bit-for-bit.
NOT a tautology: put_8tap picks one filter row per block and takes FUSED rounding shortcuts on its 1D branches
while the scaled kernel always materialises the intermediate and re-derives the phase per sample, so the 15
cases deliberately include H-only / V-only / integer to exercise all three fused branches, plus overhang cases
that cross the gather boundary (emu_edge padding vs per-tap Clip3). Then 15 genuinely-scaled KATs from
scripts/refs/scaled_mc_ref.py (spec convention) + a hostile-input table. MUTATIONS: 22 run, **21 red**. Both
spec asymmetries are pinned — the H pass uses the FULL startY while the V pass uses only (startY & 1023), and
the -3 tap offset belongs to the H source column ONLY — plus every shift, both phase-0 identities, the hoisted
clip, and the filter-set axis selection. **Removing the w/h cap SEGFAULTS (rc 139)**, concretely proving the
memory-safety lens right that an intermediateHeight-only reject is insufficient: (h-1)*stepY is an i64 multiply
and h-1==2^54 with stepY==1024 wraps the product to exactly 0 -> intermediateHeight 8 passes any height-only
check while the V loop runs 2^54 iterations off the end. A test pins that wrap directly.
**THE ONE SURVIVOR, recorded not glossed:** deleting the scratch's DR_ERR_OOM null-check leaves every test
green — alloc never fails under test and drishti has NO allocator fault-injection harness, so NO DR_ERR_OOM
branch anywhere in the repo is mutation-covered. A real repo-wide coverage gap; noted at the allocator, and a
candidate for the 0.11.x audit arc. 38 suites, **29,324** suite + **1,140** fuzz assertions, all six gates
green. Next: **B4 = wire the scaled path into av1_mc_pred_core (bit-depth/subsampling stay HARD rejects, exact
dims become the unscaled fast-path selector, any dim difference runs av1_mc_scale_valid then the scaled kernel;
warp KEEPS rejecting a scaled ref) — the OUTPUT-CHANGING bite that closes the inter arc; then B5 the gate
witnesses.**

**0.7.108** — cut 2026-07-19, tagged 0.7.108 (user's git). **BILINEAR MC (output-CHANGING, lifts an explicit
reject) + the 7.11.3.3 SCALING GEOMETRY (output-neutral leaves).** Two halves of the last inter track; only
scaled-reference MC now remains. **BILINEAR:** av1_mc_filter_set gained `f == 3 -> set 5` and
av1_mc_pred_core's reject is gone (filter guard widened 0..2 -> 0..3). NO table work — drishti set 5 already
IS the halved bilinear kernel {0,0,0,64-4p,4p,0,0,0}; I verified all 720 coefficients against the spec under
the permutation (spec 3->drishti 5, 4->3, 5->4). The branch precedes the narrow remap because spec 7.11.3.4's
`w <= 4` branch has NO else — BILINEAR is never remapped. Reachable ONLY via the frame header's
interpolation_filter f(2) (SWITCHABLE's alphabet is 3 symbols); av1_read_interp_filters copies the frame-level
value to both dirs. PROOF scripts/refs/bilinear_mc_ref.py — deliberately in the SPEC convention (16 phases,
rows summing 128, spec InterRound0/1) rather than drishti's halved dav1d one, so agreement PROVES the
halving-plus-reduced-shift equivalence instead of assuming it; its table is MACHINE-GENERATED from the
digest-pinned spec markdown (md5 51249ad9) with a verify_against_spec() re-derivation; and it REPRODUCES ALL
17 pre-existing driver KATs before emitting the new ones — which also re-establishes the provenance those
tests lost when mc_driver_ref.py's scratchpad was wiped. 14 new driver KATs (b01-b14) + an e2e + direct
set-selection asserts. MUTATIONS (6, all red) incl. the LATENT-MIS-DECODE (delete the f==3 branch -> wrong
pixels, no error) and the ORDERING (move it after the dim remap -> only narrow blocks break).
**GEOMETRY:** av1_mc_scale_valid / _scaled_step / _scaled_start / _scaled_last / _scaled_mid_h, plus
av1_scale_factor EXTRACTED into av1_frame.cyr (av1_is_scaled computed it inline twice; is_scaled and the MC
geometry now share one derivation). scripts/refs/scaled_geom_ref.py cross-checks every startX against
libaom's DIFFERENT algebraic form (av1_scaled_x / SCALE_EXTRA_OFF) over 2688 combinations. 15 KATs; 13
mutations, all red. Max intermediateHeight over the whole legal space is EXACTLY 262 with the vertical read
topping out at 261 — zero slack, so B3's buffer sizing is an immediate-OOB risk, not a latent one.
**TWO ALIASED-FIXTURE DEFECTS FOUND AND FIXED — both mine, both caught by mutation, not by reading:**
(a) the e2e inter harness could not distinguish interpolation filters AT ALL — ir_ref fills with x+2*y, a
LINEAR RAMP, and every AV1 sub-pel filter reproduces a linear function exactly, so BILINEAR == EIGHTTAP ==
SHARP bit-for-bit. The first BILINEAR e2e assertion passed for the wrong reason; only the paired
`decode != EIGHTTAP oracle` half failed. New ir_ref_hc (non-linear, high-contrast). Same secretly-an-identity
trap as OBMC 0.7.101. (b) the conformance fixtures were SQUARE (fw==fht), so rewriting the HEIGHT condition to
test fw passed green; now deliberately non-square and both axis-swap mutations redden. **AND A DOC CLAIM I GOT
WRONG AND MUTATION CORRECTED:** I wrote that the halfSample terms cancel at 1:1 so an unscaled fixture cannot
witness EITHER — false. Dropping ONE breaks 1:1 too; only the JOINT drop is invisible there (residue
8*(scale-(1<<14))). The comment now says that, and G13 confirms the joint drop reddens exactly g04-g15 and
leaves g01-g03 green. LESSONS: (a) Round2Signed is witnessable ONLY at an exact tie — av1_round2 is arithmetic
so it agrees everywhere else; a merely-NEGATIVE input is not enough (0.7.103's half-boundary lesson recurring),
so g15 is tuned to baseX == -408704 == -1597*256+128. (b) A complementary oracle that calls the function under
test witnesses WIRING, not MATHS — recorded in the e2e test itself, mutation-demonstrated both ways. 38 suites,
**29,129** suite + **1,140** fuzz assertions, all six gates green. Next: **B3 = the scaled convolve kernel
(unwired; carries the memory-safety lens's mandatory w/h/step guards — (h-1)*stepY WRAPS i64 so an
intermediateHeight-only reject is insufficient), then B4 the wiring, B5 the is_scaled gate witnesses.**

**0.7.107** — cut 2026-07-19, tagged 0.7.107 (user's git). **FILTER-SET + REFERENCE-GEOMETRY LEAVES — an
OUTPUT-NEUTRAL refactor opening the LAST inter track (scaled-reference / BILINEAR MC).** Preceded by a
multi-source understand workflow (spec 7.11.3.3/7.11.3.4 + Subpel set map re-fetched from AOMediaCodec/av1-spec,
dav1d mc_tmpl.c/tables.c, libaom convolve.c/scale.c/decodeframe.c — all md5-pinned in scratchpad/srcs/) whose
adjudicated derivation was checked by four adversarial lenses; three confirmed, the memory-safety lens REFUTED
the draft plan (see B3's carried-forward guards below). av1_mc.cyr: `av1_mc_filter_set(filt, dim)` — the
7.11.3.4 set selection lifted out of put_8tap, TOTAL by construction (a leading `& 3` keeps every input inside
0..AV1_SUBPEL_SETS-1; av1_mc_subpel_row bounds-checks nothing and the blob is exactly 6*15*8 i64) — which also
CLOSES a latent OOB: the horizontal set was masked (`filter_type & 3`) but the vertical was a bare
`filter_type >> 2`, unbounded above (unreachable today, the caller range-guards filt to 0..2). And
`av1_mc_ref_compat` (bit-depth + subsampling — a PERMANENT reject on every path) / `av1_mc_ref_unscaled`
(exact LUMA dims + the plane's own), split along the seam where the callers diverge: B4 lets the TRANSLATION
path accept a dim mismatch while WARP must keep rejecting it (spec 7.11.3.1 step 7 for GLOBALWARP; the
read_motion_mode syntax gate for LOCALWARP — two DISTINCT mechanisms, per the spec-fidelity lens). PROOF: the
existing suite passing BYTE-IDENTICALLY (38 suites / 28,890 / 1,140 unchanged, only av1_mc.cyr touched) IS the
neutrality proof; then `test_filter_set_selection` pins the leaf directly on the two cases no kernel fixture
reaches — dim==2 (REACHABLE: predW = Block_Width[MiSize] >> subX, so a BLOCK_4X4 luma block's 4:2:0 chroma is
2 samples wide) and a hostile filt x dim sweep asserting the result never leaves the table. MUTATIONS (10, all
red): the `& 3` mask, `dim<=4`->`dim<4`, `dim<=4`->`dim<=2`, `3+(f&1)`->`3+(f&3)`, narrow base 3->4, the two
axis swaps (dims w<->h, filter halves h<->v), both luma conjuncts INDEPENDENTLY, and the bit-depth conjunct.
THE FIXTURE TRAP THIS BITE FOUND AND CLOSED: luma 24x18 vs 23x17 differs in BOTH dims, so the chroma-collision
reject fired even with one luma conjunct deleted — a symmetric fixture witnessing the PAIR but neither half
(the 0.7.76 ref_count_ctx lesson exactly). All four of 24x18/23x18/24x17/23x17 collide to 12x9 chroma at
4:2:0, so width-only and height-only references now pin each conjunct alone (both mutations confirmed SURVIVING
before the fixtures were added). Doc defects fixed (all three verified against the fetched spec): Subpel_Filters
cited to 7.11.3.4 (7.11.3.2 is the ROUNDING-VARIABLES process); the dav1d convention described as HALVED
coefficients with correspondingly reduced shifts — bit-identical to spec since Round2(2s,n)==Round2(s,n-1) for
the arithmetic-shift av1_round2 and every spec tap is even — INDEPENDENTLY of the extra intermediate_bits its
2-pass kernel carries (a kernel property, not a table property); set 5 named BILINEAR (spec set 3), a genuine
2-tap kernel, not "scaled-bilinear", with the set-order map (drishti->spec 3->4, 4->5, 5->3) written out; and
the stale warp-table MD5 pin re-recorded (c764ff07 as fetched 2026-07-18 vs fbf72ee5 on master 2026-07-19 —
byte-identical rows, stale provenance not data divergence). 38 suites, **28,905** suite + **1,140** fuzz
assertions, all green. **INCIDENT — I REPORTED "gates green" WHEN fmt-check WAS RED.** `make fmt-check` was
failing on the COMMITTED 0.7.106 tree (av1_mc.cyr + av1_mv.cyr); my session-start check piped `make lint` to
`tail`, which discards the exit code and showed only a passing tail. Separately my first mutation harness
scored `grep -oE "^[0-9]+ failed"`, which NEVER matches (the failed count is mid-line, not line-start), so
three mutations were scored SURVIVED that were in fact RED — caught only by running a deliberately blatant
mutation as a harness sanity check. LESSONS: (a) NEVER pipe a gate through `tail`/`head` — use the EXIT CODE;
(b) a mutation harness must itself be sanity-checked against a known-red mutation BEFORE any survivor is
believed, because a broken scorer reports universal survival, which reads exactly like thorough-but-clean;
(c) [[av1-arc-end-audit]] applies — do not report green while a gate is red. fmt-check is now green for the
first time in the arc. Next: **B1 = BILINEAR (un-gate filt==3; the table already exists at set 5, so it is
selection + reject-lift only), then B2 scaling-geometry leaves, B3 the scaled convolve kernel, B4 the wiring,
B5 the is_scaled gate witnesses.**

**0.7.106** — cut 2026-07-18, tagged 0.7.106 (user's git). **COMPOUND GLOBAL_GLOBALMV WARP — a latent-mis-
decode FIX.** A compound (2-ref) GLOBAL_GLOBALMV block whose refs carry >TRANSLATION global models was
previously translation-MC'd SILENTLY (warp_valid gated on is_comp==0); now each ref WARPS at INTERMEDIATE
precision + the existing combine runs unchanged. 3-source confirmed (spec 7.11.3.5 + dav1d warp_affine_8x8t_c
+ libaom av1_warp_affine_c): compound warp vertical = Round2(sum,7) NO Clip1 (vs single-ref
Clip1(Round2(sum,7+ib))), horizontal unchanged (7-ib) — lands at bit_depth+ib intermediate byte-identical to
compound put_8tap (Round2,6), so the combine is producer-agnostic; per-REFERENCE gating (mixed reachable: one
warps while the other translation-MCs); only GLOBAL_GLOBALMV reaches it (LOCALWARP is single-ref only); no
rounding offset (drishti plain Round2). av1_mc.cyr: av1_warp_affine_8x8 + a `compound` flag (intermediate vs
final vertical); av1_warp_pred_gen + a `compound` param + a DEDICATED Av1_McWarp8 kernel-output scratch (was
Av1_McTmp — decoupled so the compound path write-backs into BOTH McTmp/McOut without a self-copy); av1_warp_
pred_block + the inter-intra warp pass compound=0 (unchanged); av1_mc_pred_compound + (wm0,wm1,use_warp0,
use_warp1) — each ref warps into its intermediate buffer or translation-MCs, the two warps INDEPENDENT
(av1_warp_pred_gen touches neither McTmp nor McOut internally: kernel=McWarp8, gather=McRect/McGather,
mid=McMid). av1_mv.cyr: a 2nd reusable warp-model scratch (av1_warp_model_scratch2) — a compound block needs
both refs' models live at once. av1_intertile.cyr av1_decode_block_inter: the GLOBALWARP model-build gained a
compound branch (wm0 from ref0 in scratch, wm1 from ref1 in scratch2, each gated GmType>TRANSLATION &&
!force_int && !is_scaled); the plane loop passes per-ref use_warp0/1 = warp_valid_r && nominal-plane>=8x8; the
is_comp==0 restriction LIFTED. The ENCODER uses a GIVEN residual + does NOT predict -> decode-only change, no
encoder mirror. PROOF: test_mc_compound_warp direct complementary-oracle anchored to the VERIFIED single-ref
warp (compound(AVERAGE,R,R,warp,warp) == av1_warp_pred_block(R) within +-1 — a wrong intermediate shift blows
the diff far past 1) + warp!=translation + a MIXED (ref0 warps, ref1 translates) per-ref-independence witness;
test_ir_compound_global_warp e2e (a compound GLOBAL_GLOBALMV block with two DISTINCT warp models decodes == a
compound warp-warp reference + != translation-compound). MUTATIONS (8, all red): the compound vertical round
7->8, the no-Clip1 branch, both av1_mc_pred_compound per-ref branches, the dispatch use_warp0/1 gates, the
compound model-build GLOBAL_GLOBALMV gate, and the ref1-model source (av1_ib_ref(ib,1) — needed DISTINCT GMs
to witness, identical GMs masked it). 38 suites, **28,890** suite + **1,140** fuzz assertions, all green.
LESSON: a shared warp fn re-parameterized TWICE (write-back target 0.7.105 + a dedicated McWarp8 kernel scratch
0.7.106) now serves single-ref-final / inter-intra-final / compound-intermediate paths with one wrapper each;
a compound-warp witness needs DISTINCT per-ref models (identical GMs make the ref1-source mutation invisible),
and the AVERAGE-of-self==single-ref anchor pins the intermediate precision without a fresh ref port. Next:
scaled-reference / BILINEAR MC (the last inter-prediction track before inter frames decode end-to-end).

**0.7.105** — cut 2026-07-18, tagged 0.7.105 (user's git). **INTER-INTRA WARP-BLEND.** Un-defers the
`is_ii && warp_valid` reject (installed by 0.7.100's review): a GLOBALMV inter-intra block whose ref carries a
>TRANSLATION global model (useWarp==2 / GLOBALWARP) now WARPS the inter part per plane + blends the intra
instead of returning DR_ERR_UNSUPPORTED. 3-source confirmed (spec 7.11.3.1 + dav1d recon_tmpl.c + libaom
reconinter.c): the useWarp derivation has NO inter-intra exception — the inter part warps exactly as a plain
warp block (same per-plane >=8x8 gate: luma warps, 4x4 chroma at 4:2:0 falls back to translation), and since
inter-intra is isCompound==0 (InterPostRound==0) the inter samples are final-precision either way, so the
Round2(mask*intra + (64-mask)*inter, 6) blend is byte-identical. Inter-intra is never LOCALWARP
(read_motion_mode forces SIMPLE) so only GLOBALWARP is reachable. av1_mc.cyr: av1_warp_pred_gen (the former
av1_warp_pred_block body + (out_buf, out_stride); the per-8x8 kernel writes Av1_McTmp, the write-back targets
the frame or a block-relative buffer — so the inter-intra path warps into Av1_McOut for the blend;
av1_warp_pred_block is now a thin frame-write wrapper, all 9 callers unchanged); av1_mc_pred_interintra_w (the
former av1_mc_pred_interintra body + (wm, use_warp): warp the inter into Av1_McOut when the plane warps else
av1_mc_pred_core; intra + mask + blend UNCHANGED; av1_mc_pred_interintra is the translation-form wrapper).
av1_intertile.cyr av1_decode_block_inter: the is_ii && warp_valid reject REMOVED; the plane loop computes
use_warp = warp_valid && nominal-plane>=8x8 once and passes it to both the plain-inter and inter-intra paths.
The encoder uses a GIVEN residual (av1_fb_resid) and does NOT predict, so this decode-only change needs no
encoder mirror. PROOF: the 0.7.100 gw-ii e2e test now asserts the block DECODES (was rejected) + its 32x32
skip block == a direct warp-blend reference (av1_warp_model_from_global + av1_mc_pred_interintra_w use_warp=1);
+ a direct complementary-oracle test ii_warp_orch_case (av1_mc_pred_interintra_w(use_warp=1) pixel-exact vs
Round2(mask*intra + (64-mask)*WARPED, 6), the warped inter from the VERIFIED av1_warp_pred_block) at the origin
AND a non-origin (8,8) block (witnesses the block-relative write-back offset) + a warp!=translation
differential. MUTATIONS (5, all red): the use_warp branch, the dispatch per-plane gate, the -x and -y
write-back offsets, the McTmp/McOut kernel target (also breaks the plain-warp path). 38 suites, **28,881**
suite + **1,140** fuzz assertions, all green. LESSON: parameterizing a shared warp fn (write-back target +
kernel scratch McOut->McTmp) let the inter-intra path reuse the verified warp kernel with ONE thin wrapper +
zero call-site churn; the complementary-oracle pattern (warp inter via the verified av1_warp_pred_block, then
recompute the blend) validates the new path without a fresh ref port. Next: compound GLOBAL_GLOBALMV warp,
then scaled-reference/BILINEAR MC.

**0.7.104** — cut 2026-07-18, tagged 0.7.104 (user's git). **THE TEMPORAL SCAN (temporal-MV Bite 3) — the
first OUTPUT-CHANGING temporal-MV bite.** The last find_mv_stack deferral: when use_ref_frame_mvs is set,
find_mv_stack now reads the current frame's MotionFieldMvs (built by motion_field_estimation, 0.7.103), folds
projected temporal MVs into the candidate stack, and derives ZeroMvContext — closing the temporal-MV arc
(producer 0.7.102 → estimation 0.7.103 → scan 0.7.104). av1_mv.cyr: av1_temporal_scan (7.10.2.5 — step 2/4 by
dim<64/≥64, bound Min(bw4/bh4,16), + 3 extension samples for a block in [8×8,64×64) gated on check_sb_border
using MiRow&15/MiCol&15); av1_add_tpl_ref_mv (7.10.2.6 — mvRow/Col|1, is_inside FIRST, y8/x8=>>1, the
LOAD-BEARING ZeroMvContext state machine: unconditional=1 at origin BEFORE the sentinel, lower_mv_precision
AFTER the sentinel BEFORE the |cand-gmv|>=16 test, the refine is an ASSIGN that may reset 1→0; single reads
RefFrame[0], compound reads both planes at the same cell needing BOTH valid; reads an ALREADY-projected MV, NO
re-projection); av1_tpl_stack_append (dedup/append weight FIXED 2, NO NewMvCount, list-0 dedup single / 4-comp
compound, cap 8) + a reusable Av1_TplScratch for lower_mv_precision; wired into av1_find_mv_stack between the
REF_CAT_LEVEL weighting and scan_point(-1,-1), gated on use_ref_frame_mvs. 3-source reconciled (spec 7.10.2.5/6
+ dav1d refmvs.c + libaom mvref_common.c) via a workflow. PROOF scripts/refs/tmvs_scan_ref.py spec-literal
oracle + ctx-level KATs (origin state machine sentinel-leaves-1 / far-refines-1 / near-RESETS-0; lower inside
the scan; grid+extension+dedup; temporal dedups a spatial entry; compound both-valid/one-sentinel/distinct-
list1; check_sb_border isolated from is_inside via a 2-SB frame; is_inside isolated via a sub-tile; the
use_ref_frame_mvs gate e2e through find_mv_stack). MUTATIONS (12, all red): is_inside, unconditional ZeroMvCtx
set, single+compound sentinels, lower, the >=16 threshold, the refine reset-to-0, append weight, dedup weight,
check_sb_border, compound list-1 dedup, the sample step; the mvRow/Col|1 is UN-WITNESSABLE by construction
((X|1)>>1==X>>1 + even SB-aligned tile bounds). Existing find_mv_stack tests use use_ref_frame_mvs=0 → no
regression. 38 suites, **28,870** suite + **1,140** fuzz assertions, all green. LESSON: a temporal witness
cell is silently skipped when is_inside/check_sb_border fails, the cell is sentinel, or it dedup-matches an
existing entry — the sentinel/dedup analogue of the earlier "projected off-grid" masking; isolate each gate
(a sub-tile isolates is_inside from check_sb_border and vice versa). Next: **inter-intra + GLOBALWARP
warp-blend, compound GLOBAL_GLOBALMV warp, then scaled-reference/BILINEAR MC.**

**0.7.103** — cut 2026-07-18, tagged 0.7.103 (user's git). **motion_field_estimation (temporal-MV Bite 2).**
The full projection process (spec 7.9) that builds MotionFieldMvs — the per-8×8 pre-scaled temporal-MV field
the scan (7.10.2.5/6, Bite 3) will read — landed OUTPUT-NEUTRAL in two de-risked steps. **2a (leaves):** the
pure arithmetic as un-wired KAT'd leaves (the warp_estimation/setup_shear pattern). av1_mv.cyr: Div_Mult[32]
(spec 7.9.3, floor(16384/i), formula-generated + KAT-anchored to the 32 spec values); av1_get_mv_projection
(clippedDenom=Min(31,den), clippedNum=Clip3(-31,31,num), each comp Clip3(-16383,16383, Round2Signed(mv*cn*
DivMult[cd], 14)) — USES av1_round2_signed NOT plain round2, product fits i64 so no int32 overflow trick);
av1_mv_project_pos (7.9.4 project — offset8 negate-shift-negate with LOGICAL >> on the positive operand, -1
outside the window); av1_get_block_position (PosY8 maxOff 0 / PosX8 maxOff 8). **2b (driver + projection +
scratch + hook):** av1_mv_projection (7.9.2 — per-ref, early-rejects on resolution change / KEY / INTRA_ONLY
/ null saved field; per cell posValid = |refToCur|≤31 && |refOffset|≤31 && refOffset>0; the position-finder
projection carries *dstSign, the per-dst stored projections do NOT; reads drishti's compact per-8×8 saved
field at (y8,x8) directly since the producer pre-sampled the odd 2*y8+1 rows); av1_motion_field_estimation
(7.9.1 driver — init to -32768 sentinel, then LAST(-1) if useLast / BWDREF(+1) / ALTREF2(+1) / ALTREF(+1) /
LAST2(-1) with the useLast + refStamp bookkeeping; only BWDREF/ALTREF2/ALTREF decrement refStamp, ALTREF +
LAST2 gated on refStamp≥0); a reusable module-global MotionFieldMvs scratch ([8][h8][w8][2], resized only on
growth, header-stamped h8/w8); the frame-start hook in av1_tile_set_inter_ctx behind a use_ref_frame_mvs
gate. THE DIRECTIONAL TRAP (3-source reconciled vs a re-fetched spec 7.9 + dav1d refmvs.c): refToCur =
dist(OrderHints[src], OrderHint) and the inner refToDst = dist(OrderHint, OrderHints[dst]) use OPPOSITE
argument order. PROOF scripts/refs/{mv_projection_ref.py, tmvs_est_ref.py} spec-literal oracles + KATs: the
leaves KAT (half-boundary Round2Signed vs Round2 -16 vs -15, non-64-multiple negate-shift-negate 7 vs 6, all
window rejects); the estimation KAT (a 2-ref 8×8 scenario, every MotionFieldMvs cell vs the oracle — LAST→
(0,1), BWDREF→(2,3), ALTREF2 empty-field drives refStamp to -1 so ALTREF+LAST2 skip, their cells stay
sentinel) + a direct-call gate test (dimension / KEY / INTRA_ONLY / null / refOffset≤0 / |refToCur|>31).
MUTATIONS (13, all red): Div_Mult generator, Round2Signed->Round2, num clip, den clamp, negate-shift-negate;
both refStamp≥0 gates, useLast, *dstSign placement, both get_relative_dist arg orders, the >INTRA cell guard,
the KEY/dimension/null gates, the sentinel value, both posValid distance gates. Output-neutral (nothing reads
MotionFieldMvs yet — the full suite staying green IS the no-regression proof). 38 suites, **28,810** suite +
**1,140** fuzz assertions, all green. LESSONS: av1_round2 is ARITHMETIC (>>>) so it AGREES with round2_signed
except at half-boundaries (the witness needs a ties-away case); a would-contribute witness cell needs a SMALL
in-window MV or the projected position lands off-grid and get_block_position rejects it, masking a removed
refStamp/posValid gate (three mutations first SURVIVED for exactly this reason). Next: **Bite 3 = the
temporal scan (7.10.2.5/6) — read MotionFieldMvs in find_mv_stack, add temporal candidates + ZeroMvContext;
the output-CHANGING bite (needs a 2-frame fixture with a non-degenerate MotionFieldMvs).**

**0.7.102** — cut 2026-07-18, tagged 0.7.102 (user's git). **Temporal-MV PRODUCER (Bite 1 of 3).** The
first piece of temporal motion-vector prediction (the sole remaining find_mv_stack deferral). At inter-frame
decode end, the per-8x8 motion field is saved into the DPB slots the frame refreshes, so a FUTURE frame can
read it as temporal candidates (spec 7.19 storage + 7.20 save). OUTPUT-NEUTRAL — nothing reads it yet (the
projection/motion_field_estimation is 0.7.103, the scan 0.7.104), so every existing test staying green IS
the proof it changed no decode behavior. av1_mv.cyr: av1_mv_save_field — per 8x8 cell (y8,x8) samples the MI
grid at (2*y8+1, 2*x8+1); list0 THEN list1 NO-break (list1 OVERWRITES list0 when it also qualifies); keep
{ref,mv} iff ref>INTRA && get_relative_dist<0 (display-past) && |mv|<=4095 (REFMVS_LIMIT); else NONE. Compact
self-indexed field (AV1SMF_H8/W8/REF + variable MV). av1_frame.cyr: AV1REF_SAVED_MF per-slot storage
(AV1REF_SIZE 4096->4160) + av1_ref_saved_mf/set. av1_decode.cyr: the save hook in av1_frame_dec_finish (alloc
one buffer, reduce tile0's MI grid, alias into every refreshed slot; intra frames leave null). Reconciled vs
spec + a FETCHED dav1d refmvs.c (save_tmvs) + libaom (3-source understand workflow); drishti follows the
SPEC's per-ref pre-scaled MotionFieldMvs layout (0.7.103), NOT dav1d's single-field deferred scaling (a
documented future memory optimization). PROOF: scripts/refs/tmvs_save_ref.py spec-literal oracle + a 2x4-field
KAT with ASYMMETRIC witnesses (list1-overwrites-list0, list0-survives, future->NONE, intra->NONE, REFMVS
4095-kept/4096-rejected each component, 8x8 ODD-cell sampling vs an even decoy) asserted cell-by-cell + a
frame-level save-hook aliasing test. MUTATIONS (6): list preference, dist<0 direction, REFMVS boundary,
2*y8+1 sampling, hook-fires, buffer-aliasing. 38 suites, **28,516** suite + **1,140** fuzz assertions, all
green. Next: **Bite 2 = motion_field_estimation (7.9 — Div_Mult table + get_mv_projection + the projection
onto the 8x8 grid, order-hint scaled), still output-neutral; then Bite 3 = the temporal scan (7.10.2.5/6).**

**0.7.101** — cut 2026-07-18, tagged 0.7.101 (user's git). **OBMC — overlapped block motion compensation
(spec 7.11.3.9/10).** The SECOND inter motion mode after LOCALWARP: an OBMC block decodes to overlap-blended
pixels (its own MC smoothed at the top/left edges with the above-row + left-col neighbours). The mode-info
read (av1_read_use_obmc) was already wired; the inter tile decode used to REJECT AV1_MM_OBMC. av1_mc.cyr:
the Obmc_Mask table (av1_obmc_mask_tbl self-indexed [64], own-weights == 64 - dav1d_obmc_masks) +
av1_obmc_mask(len,i) + av1_mc_out_buf() (scratch handle). av1_intertile.cyr: av1_obmc_predict (two-pass) +
av1_obmc_overlap (per-neighbour MC via av1_mc_pred_core compound=0 + in-place blend Round2(m*own+(64-m)*nb,6),
above indexes mask by ROW/left by COL, table from NOMINAL extent). ABOVE pass gated mi_row>ROW_START AND
plane residual size>=BLOCK_8X8; LEFT pass gated mi_col>COL_START, NO size gate (the spec asymmetry — a 4:2:0
8x8-luma block blends its LEFT chroma neighbour but not ABOVE). Scan: odd cells x|1/y|1, step4=clip3(2,16,·),
up to min(4, mi_width/height_log2) inter neighbours, intra stepped over. Neighbour MC uses the NEIGHBOUR's
interp filters. Sequential in-place (above then left; top-left corner blends twice). AV1_MM_OBMC admitted in
decode+encode gates; an OBMC block is always single-ref/non-interintra/non-warp (read_motion_mode forces
SIMPLE otherwise) so it took the plain translation MC. Reconciled vs spec + cached dav1d recon_tmpl.c obmc +
libaom (3-source understand workflow; the one disagreement — chroma above-gate asymmetry — resolved to spec).
PROOF (tests/av1_intertile.tcyr + scripts/refs/obmc_ref.py spec-literal oracle, integer-MV MC = shift):
test_obmc_e2e (4-SB tile, BR OBMC decodes == ref checksum 375934 + spots); test_obmc_mask (62 entries vs
64-dav1d); test_obmc_chroma_gate (direct call, luma above blends / chroma above skipped / chroma left
blends); test_obmc_edge_gate (top/left-edge passes skipped). MUTATIONS (8): mask table, blend orientation,
mask orientation (row/col), blend rounding, chroma above-gate, above mi_row>ROW_START, left mi_col>COL_START,
the intra step-over / REF0>INTRA skip (a multi-neighbour A/B-intra/C/D scan; the unconditional advance is
the never-infinite-loop guard). THE REVIEW (2 dims, verify): NO shipped-code defects — spec-conformance
found []. 7 CONFIRMED findings, all test-COVERAGE gaps (minor/nit); closed the intra-step-over + the stale
comment; DEFERRED (code verified spec-correct, need new fixture infra): the x|1 odd-cell probe (4-wide
neighbour), step4 clip [2,16] bounds (4-/128-wide), mask-length NOMINAL-vs-clamped (non-8-aligned edge),
fractional-MV + neighbour interp filter (un-witnessable with integer MVs — 8-tap is identity), the top-edge
gate witness robustness (rides the OOB bounds-guard; a cross-tile row makes it deterministic). INCIDENT: a
review agent ran `git checkout` on the shared live tree (reverting uncommitted work) then restored from a
md5-verified backup — [[review-agents-need-worktree-isolation]] still applies; isolate review worktrees.
LESSON: gradient x+2y makes own==nb when dx+2*dy coincide -> a blend is secretly identity + witnesses
nothing; the ref-anchored checksum + DISTINCT-contribution MVs are the guard. 38 suites, **28,483** suite +
**1,140** fuzz assertions, all green. Next: **the temporal MV scan (7.10.2.5/6, needs the DPB's saved motion
fields), then compound GLOBAL_GLOBALMV + inter-intra warp-blend, then scaled-reference/BILINEAR MC.**

**0.7.100** — cut 2026-07-18, tagged 0.7.100 (user's git). **GLOBALWARP — the global-motion warp path
(spec 7.11.3.1 useWarp==2).** A single-ref GLOBALMV block whose reference carries a >TRANSLATION global
model now decodes to GLOBALLY-WARPED pixels (previously it fell through to a translation MC). Second warp
mode after LOCALWARP (0.7.98), reusing the whole verified warp pixel path. av1_mv.cyr:
av1_warp_model_from_global — gm_params[ref][0..5] ARE the warp matrix wmmat[0..5] (1<<16 precision, the
layout warp_estimation produces), so NO least-squares: copy them, set AV1WM_VALID=1 (a global model has no
estimation det — realizability rides entirely on AV1WM_SHEARVALID), run setup_shear -> globalValid.
av1_intertile.cyr: the per-block model build (LOCALWARP-only before) gains an else branch — a
SIMPLE-motion-mode single-ref (is_comp==0) block with YMode==GLOBALMV, GmType[ref0]>TRANSLATION,
!force_integer_mv, !is_scaled builds the global model + warp_valid=shearValid. The EXISTING per-plane gate
(warp_valid && nw>=8 && nh>=8) then warps with the model, else av1_mc_pred_block; block>=8x8 comes from the
nominal nw>=8 gate. Fallback: Mv[0] IS the global MV (assign_mv/GlobalMvs), so <8x8 / shearValid==0 / scaled
blocks translate correctly. Reconciled vs dav1d recon_tmpl.c gmv_warp_allowed (GmType>TRANSLATION &&
!force_integer_mv && shear-valid && !is_scaled; per-block imin(bw4,bh4)>1 && GLOBALMV) — GLOBAL warp does
NOT need allow_warped_motion (that gates LOCALWARP). Compound GLOBAL_GLOBALMV (each ref warped + blended) is
a DEFERRED follow-on (the compound path doesn't warp yet). PROOF (tests/av1_intertile.tcyr): a ROTZOOM
GLOBALMV block decodes == a DIRECT warp_pred_block on a model from the same gm_params (complementary oracle,
proves WIRING) AND != the global-MV translation; a GmType==TRANSLATION control that translates; a
NEWMV-with-rotzoom-GM control that still translates by its own MV; a warp_model_from_global KAT. MUTATIONS:
admit-TRANSLATION reddens the trans control; widen-YMode reddens the NEWMV control; warp_valid=0 reddens the
positive test; shearValid->VALID reddens the unrealizable control; drop-!force_integer_mv reddens the
force-int control; drop the inter-intra reject reddens the reject test. THE REVIEW (2 dims, adversarial
verify): 1 MAJOR — a GLOBALMV INTER-INTRA block whose global model would warp was silently translation-
blended (the is_ii dispatch precedes the warp gate; dav1d warps the inter part THEN blends). FIXED by
REJECTING it (is_ii && warp_valid -> DR_ERR_UNSUPPORTED; warp-blend deferred). Plus 4 coverage gaps: the
shearValid fallback, force_integer_mv, and the KAT's wmmat[3]/[4] are now witnessed; the !is_scaled conjunct
is UN-WITNESSABLE in the current codebase (both av1_warp_pred_block AND the translation av1_mc_pred_block
reject a scaled ref identically -> the gate is outcome-neutral until scaled-ref MC lands) so it's kept +
documented. LESSON: gm_params ARE wmmat (no least-squares); the global model's realizability rides on
setup_shear's shearValid, NOT the always-1 VALID; a would-warp block that a mode can't warp (inter-intra,
compound) must REJECT, not silently translate. 38 suites, **28,395** assertions + **1,140** fuzz, all green.
Next: **OBMC + the temporal
scan (needs the DPB's deferred saved MVs); compound GLOBAL_GLOBALMV warp; scaled-reference/BILINEAR MC.**

**0.7.99** — cut 2026-07-18, not yet tagged (user's git). **Closed the three deferred 0.7.98 useWarp-gate
coverage witnesses** (TEST-ONLY; shipped code unchanged, was already spec-correct). The 0.7.98 review flagged
three gate boundaries no SB-aligned fixture could distinguish; this bite builds a nested-SPLIT harness
(shared `itw_ctx420` 4:2:0 helper) to place small / edge-cut LOCALWARP blocks and witness each
(tests/av1_intertile.tcyr): `chroma8` — a 16×16-luma warp block whose chroma nominal `nw==8` **warps** (kills
F2b `(bw4*4)>>sx` → `>>(sx+1)`); `chroma4` — an 8×8-luma block whose 4×4 chroma **translates** while luma
warps (kills the loose `nw>=4` side); `edge_chroma` — a 16×16 block bottom-cut in a 32×28 frame (chroma
clamped 8×6, nominal `nh==8`) that still **warps the visible strip** (kills gating on the CLAMPED `w`/`h`).
Complementary-oracle (decoded == direct `warp_pred_block`, ≠ translation); neighbour MVs kept within the
add_sample threshold (16 for ≤16×16) so the models are genuine **num≥2** affines, not force-kept degenerates.
MUTATION-VERIFIED: `>>(sx+1)` reddens chroma8+chroma4+edge; the clamped-gate reddens edge only; `nw>=4`
reddens chroma4 only. 38 suites, **28,358** assertions + **1,140** fuzz, all green. LESSON: the warp-sample
add_sample threshold is `clip3(16,112,max(bw,bh))` — for any ≤16×16 block that clamps to **16**, so a
synthetic warp fixture needs neighbour MVs with `|Δmv| ≤ 16` (vs the block Mv) to produce VALID (non-degenerate)
samples; larger MVs are force-kept as a single degenerate sample (valid det≠0 but often shear-unrealizable at
8×8). Next: **GLOBALWARP (the global-motion warp path, useWarp==2 + gm_params), then OBMC + the temporal scan**.

**0.7.98** — cut 2026-07-18, tagged 0.7.98 (user's git). **LOCALWARP DECODES TO PIXELS (the warp milestone).**
A LOCALWARP inter block now decodes end-to-end to WARPED pixels: the inter tile decode builds the local warp
model (warp_estimation 0.7.93 → setup_shear 0.7.94) and predicts each plane through av1_warp_pred_block
(0.7.97). Wires the whole warp arc (samples→model→shear→filter→warped block). av1_intertile.cyr (spec 7.11.3.1
useWarp): the motion-mode gate admits SIMPLE + LOCALWARP (OBMC out); once per LOCALWARP block the model is
built from the tile's find_warp_samples output (AV1TILE_WS, filled during mode-info with the same Mv[0]);
per plane, dispatch av1_warp_pred_block iff warpValid AND the plane's NOMINAL block >= 8x8, else the existing
translation av1_mc_pred_block (a 4x4 chroma at 4:2:0 translates while luma warps). Encode gate mirrors.
Av1_WarpModelScratch (av1_mv.cyr) avoids per-block alloc. warpValid = AV1WM_VALID (estimation det!=0) &&
AV1WM_SHEARVALID, with setup_shear GATED on AV1WM_VALID. 0.7.98 LESSONS: (a) **THE det==0 GUARD IS
LOAD-BEARING and REACHABLE** — I mistakenly declared it un-witnessable (det>0 for any sample); the review
CORRECTED it: find_warp_samples FORCE-KEEPS its sole large-MV neighbour via the NUM=1 "no small MV, return
the first large one" case (av1_mv.cyr:1351), and that force-kept sample then FAILS warp_estimation's per-axis
LS_MV_MAX (256) inlier filter → all accumulators 0 → det==0 → AV1WM_VALID==0. So a LOCALWARP block whose Mv[0]
is >= 256 (1/8-pel) from every neighbour reaches det==0; without the guard the identity default passes
setup_shear (wmmat[2]=65536>0) → shearValid=1 → a spurious zero-motion COPY instead of the block-MV
translation. GENERAL: NumSamples (find_warp_samples output) != estimation inliers — the force-keep path admits
a sample that estimation's own LS_MV_MAX then discards. Do NOT declare a guard un-witnessable without BUILDING
the witness ("a test you have not seen fail is not evidence" applies to un-witnessability claims too). (b) the
useWarp >=8 gate uses the NOMINAL subsampled dims (bw4*4)>>sx, NOT the edge-clamped w/h; dispatch on the
clamped w/h (warp_pred_block crops). (c) GLOBALWARP (useWarp==2, gm_params) is a DEFERRED follow-on — a
GLOBALMV block with GmType>TRANSLATION currently gets motion_mode SIMPLE and decodes as translation. THE PROOF
(tests/av1_intertile.tcyr): a 4-SB tile where SB4 (LOCALWARP) finds SB2 (above)+SB3 (left) as samples and
decodes == a DIRECT warp_estimation+setup_shear+warp_pred_block on the post-decode samples (complementary
oracle: math pinned by the 0.7.93/94/97 Python refs; this proves WIRING) AND != translation MC; a det==0 case
(far-MV block → translation, witnessing the guard); a 4:2:0 chroma case (32x32 chroma warps == direct chroma
warp != translation). MUTATIONS: the gate, the >=8 dispatch, the warp-vs-translation branch, the estimation MV
arg, the setup_shear result, the AV1WM_VALID guard, and the chroma dispatch all go red. THE REVIEW (2 dims,
worktree-isolated, verified): 1 MAJOR (the det==0 guard reachability + the wrong "un-witnessable" doc) — FIXED
(the det==0 regression test); 2 MINOR test-coverage gaps DEFERRED (code verified-correct via 0.7.97 chroma
KATs + reconciliation): the 8x8-chroma-boundary gate / 4x4-chroma fallback (need a 16x16- / 8x8-luma block)
and the edge-overhang nominal-vs-clamped gate (need a non-multiple-frame block) — both need a SPLIT-partition
test harness (roadmap.md). Next: **GLOBALWARP (the global-motion warp path, useWarp==2 + gm_params), then OBMC
+ the temporal scan**. **Prior: WARP PREDICTION DRIVER (0.7.97).**

**0.7.97** — **WARP PREDICTION DRIVER.** The block-level warp
motion compensation (spec 7.11.3.5) — per 8x8 sub-block it projects the block centre through the warp model
to the integer source position + sub-pixel phase seeds, gathers the padded reference, calls the 0.7.96 kernel,
and writes back cropped. Handles luma + subsampled chroma. This assembles the whole warp pixel path
(model→shear→filter→warped-block); only the LOCALWARP tile-decode un-gate remains. Verified STANDALONE like
av1_mc_pred_block. av1_mc.cyr: av1_warp_pred_block(dst,ref,plane,x,y,w,h,wm) — loops 8x8 plane-pixel
sub-blocks; per sub-block src=(centre)<<sub → project through wmmat (av1_warp_model_param 0..5) → x4=>>>sub →
ix4=>>>16, sx4=&0xffff → seed mx=(sx4-4*alpha-7*beta)&~0x3f, my=(sy4-4*gamma-4*delta)&~0x3f; gather 15x15 at
(ix4-7,iy4-7) via the rect-copy+av1_mc_emu_edge pattern; call av1_warp_affine_8x8; write the 8x8 output back
CROPPED (only cells within the block → 4x4 chroma / non-mult-of-8 write just their valid cells). Chroma lifts
the centre <<sub into the LUMA grid the wmmat is defined in, drops the projection >>>sub back; shear+wmmat are
plane-independent (setup_shear derives them once). Reuses Av1_McRect/Gather/Out scratch + the emu_edge pattern
(like av1_mc_pred_core). Reconciled vs spec + the CACHED dav1d recon_tmpl.c warp_affine (authoritative) +
libaom; oracle scripts/refs/warp_driver_ref.py reuses the 0.7.96 kernel ref. 0.7.97 LESSONS: (a) the SEED FOLD
is -4*alpha-7*BETA (H pass spans 15 rows → beta origin i1=-7) and -4*gamma-4*DELTA (V pass spans 8) — the
7-vs-4 asymmetry is INVISIBLE to a symmetric model, so the KATs use an ASYMMETRIC model (alpha!=beta AND
gamma!=delta); the kernel starts its loop at r=0 so the DRIVER must pre-fold (kernel does NOT). (b) the &~0x3f
(=(0-64)) mask is a PROVEN no-op given setup_shear's mult-of-64 reduction (the sub-64 residue never carries in
the kernel's offs=64+Round2(tmx,10)); applied anyway to match dav1d/libaom + the ported kernel. (c) the
arithmetic >>>16/>>>sub matter ONLY when the projection goes NEGATIVE (a block near a frame edge projecting
off-frame) — witnessed by a strongly-negative-translation model (both axes off-frame); a logical shift there
yields a huge positive index. (d) the residue masks (sx4/sy4 & 0xffff) are only witnessed when the residue
>= 32768 (bit 15 set) — the neg model's residues cross it. (e) TWO self-inflicted KAT/model mismatches
surfaced mid-loop (updated the ref-port model + KAT but forgot the test's model builder) — the ref port is the
oracle only when the test's inputs match it EXACTLY. THE PROOF (tests/av1_mc_driver.tcyr): 9 KATs — luma
8x8/16x16/edge, 4:2:0 chroma 8x8 + a 4x4 crop, 12-bit, a strong-neg projection (arith-shift + residue-mask
witness), + a crop-confinement assert. MUTATIONS, 18 killed: the seed fold (each 4/7/4/4 factor via the
asymmetric model), the projection, the gather geometry (ix4-7/iy4-7/soff=48), all four arithmetic shifts, both
residue masks, the chroma <<sub lift, the write-back crop (row+col). THE REVIEW (2 dims, worktree-isolated,
patch-applied, verified): the per-8x8 derivation (vs cached dav1d) + memory-safety/chroma/gather/crop/off-frame
CLEAN — no findings in either dimension. Next: **un-gate LOCALWARP — wire warp_estimation→setup_shear→
av1_warp_pred_block into the inter tile decode so warped inter blocks decode to pixels; then OBMC + the
temporal scan**. **Prior: BLOCK WARP KERNEL (0.7.96).**

**0.7.96** — **BLOCK WARP KERNEL.** The per-8x8 warp
motion-compensation kernel (spec 7.11.3.5) — a two-pass separable filter applying the warp model's shear
params (0.7.94) through the Warped_Filters table (0.7.95) to produce warped reference pixels. The pixel stage
of the warp arc; the model→shear→filter→warp-pixels chain is complete bar the block-level driver. Verified
STANDALONE like put_8tap (0.7.58), NOT yet wired. av1_mc.cyr: av1_warp_affine_8x8(dst,doff,dstride, src,soff,
sstride, alpha,beta,gamma,delta, mx,my, bit_depth) — H pass: 15 rows x 8 cols into a signed `mid`, phase
mx+beta*r stepping +alpha per col, offs=64+av1_round2(tmx,10) (ARITHMETIC — tmx may go negative), the 8-tap
dot rounded av1_round2(.,7-ib); V pass: 8x8, phase my+delta*r stepping +gamma per col, dot over mid rows
r..r+7, dr_clip1(av1_round2(.,7+ib)). ib=4 (8/10-bit) / 2 (12-bit). Reuses av1_mc_8tap + av1_warp_filter_row
(0.7.95) + av1_round2 + dr_clip1 + the put_8tap mid scratch. Reconciled vs spec + the CACHED dav1d
warp_affine_8x8_c (authoritative) + libaom; oracle scripts/refs/warp_affine_ref.py ported from the dav1d
kernel. 0.7.96 LESSON / THE TRAP: the warp table is SPEC-LITERAL (rows sum to 128), so the rounds are the FULL
7±ib — NOT put_8tap's 6±ib (whose subpel table is HALVED to sum 64). Copying put_8tap's shift corrupts every
warped pixel; this is the single easiest transcription bug and it's why the reconciliation pinned it. THE
PROOF (tests/av1_mc_kernel.tcyr): 5 KATs vs the ref port — zero-shear identity (offs 64 → filter
[0,0,0,127,1,0,0,0]), a varying-offs shear, a NEGATIVE-phase case (offs Round2 goes negative → witnesses the
arithmetic shift), a 12-bit case (ib=2 → 5/9 rounds), a big-negative-shear case (offs down to 28). MUTATIONS,
11 killed: the 7±ib rounds, the arithmetic-shift offs (a logical shift both reds K4 AND OOB-crashes on the
negative-tmx K5), the per-row/per-col alpha/beta/gamma/delta step assignment, the signed mid, the -3/+3 tap
offsets, the offs centre (64), the 12-bit ib. THE REVIEW (2 dims, worktree-isolated, patch-applied, verified):
fixed-point (vs cached dav1d) + memory-safety CLEAN, no confirmed findings; the one raised concern (unchecked
offs into the 193-row table) REFUTED — the kernel deliberately trusts the driver's warpValid gate to keep
offs∈[0,192], exactly as it trusts the emu_edge gather for source coords and as put_8tap does (contract
correct + documented; enforcing the bound is the driver's job). Next: **the warp DRIVER (7.11.3.5 setup) —
the mx/my/dx/dy derivation from wmmat, the per-8x8 sub-block loop, the emu_edge gather, and the LOCALWARP
un-gate — which finally makes warped inter blocks decode to pixels; then OBMC + the temporal scan**. **Prior:
WARP FILTER TABLE (0.7.95).**

**0.7.95** — **WARP FILTER TABLE.** The Warped_Filters[193][8]
interpolation table (spec 7.11.3.5) — the signed 8-tap filter, indexed by the 1/64 sub-pixel warp offset
offs∈[0,192], that the warp block-predict (next bite) applies. Table-only bite (like Subpel_Filters 0.7.57),
NOT yet consumed. av1_mc.cyr: av1_warp_filter_tbl (lazy 193*8 i64 blob, 193 av1_wfill8 rows) +
av1_warp_filter(offs,tap)/_row(offs) accessors + the AV1_WARPEDPIXEL_PREC_SHIFTS(=64)/AV1_WARPEDDIFF_PREC_BITS
(=10) constants the coming offs map (offs=Round2(sx,10)+64) needs. dav1d stores this SPEC-LITERAL (positive
centre, each row sums to +128=1<<FILTER_BITS) — UNLIKE its NEGATED resize / HALVED subpel neighbours in the
same file (a convention trap, flagged inline). THE DATA PATH: a web-enabled multi-source pass established the
table is a RAW CONSTANT with NO generation formula (all of spec/libaom/dav1d carry it literally), and
re-fetched dav1d src/tables.c to disk; the 1544 signed values were MACHINE-GENERATED (never hand-typed) from
that MD5-verified source (MD5 c764ff07aecee5aba2348072f285059b) — dav1d writes some negatives as '- N'
(minus-space), which a naive tokenizer silently drops (corrupts ~17 rows), so a DETERMINISTIC parser gated on
the digest is the only safe path. Oracle scripts/refs/warp_filter_ref.py (embeds the table + asserts the MD5).
THE PROOF (tests/av1_mc.tcyr): every one of 193 rows sums to 128 (catches a transpose); reversal symmetry
row[i]==reverse(row[192-i]) i=1..191 with row[192]==row[191] (guard-tail sentinel, NOT mirror of row 0);
anchor spot values at PINNED [row][tap] offsets vs the ref port (incl. a raw-blob absolute-offset read that
can't hide a consistent accessor bug); a full position-weighted checksum 19083838 over all 1544 coeffs.
MUTATIONS: a single-coefficient change AND a row-sum-preserving within-row swap both go red. THE REVIEW
(worktree-isolated, patch-applied): accessor/storage offsets, the exact alloc size (12352 bytes), OOM
handling, the block_warp constants, no symbol shadowing, the ref-port MD5 anchor — all CLEAN, no defects
(the reviewer's own accessor mutation confirmed the tests are non-circular). 0.7.95 LESSON: for a big
constant table with no in-session source and NO formula, the disciplined path is not memory-reconstruction
(hallucination risk for 1544 values) — it is re-FETCH the reference source, verify a cryptographic digest
(MD5), then MACHINE-GENERATE both the Cyrius and the ref port from that verified file, gating on the digest +
structural invariants; a from-memory 8-tuple is never trusted. Next: **block_warp (7.11.3.5) — the per-pixel
warp using the model+shear+filter, then un-gate LOCALWARP; then OBMC + the temporal scan**. **Prior: SETUP
SHEAR (0.7.94).**

**0.7.94** — **SETUP SHEAR (warp shear params + realizability).**
The process (spec 7.11.3.6) turning a warp model's wmmat[2..5] into the four shear params alpha/beta/gamma/
delta + a warpValid flag — the second warp step, consumed by block_warp (7.11.3.5, later). Reuses the 0.7.93
resolve_divisor/Div_Lut verbatim (small delta); pure derivation (no bitstream symbol → no encoder inverse),
NOT wired to pixels yet. Un-defers the shear-realizability rejection 0.7.93 flagged. av1_mv.cyr adds
av1_setup_shear: guard wmmat[2]<=0 (is_affine_valid — also protects resolve_divisor from FloorLog2(0)) →
resolve_divisor on wmmat[2] (the x-scale, NOT the determinant; RAW output, UNLIKE warp_estimation's
-WARPEDMODEL_PREC_BITS rescale — divShift>=14 so no <0 fixup) → alpha0/beta0/gamma0/delta0 (INT16-clamped;
v=m4*65536, w=m3*m4) → reduce each to a multiple of 1<<WARP_PARAM_REDUCE_BITS(=64) → warpValid=0 if
4|alpha|+7|beta|>=65536 or 4|gamma|+4|delta|>=65536. Av1WarpModel grew (AV1WM_ALPHA..DELTA + a separate
AV1WM_SHEARVALID; SIZE 56→96) + accessors. 3-source reconciled (spec+libaom+dav1d, UNANIMOUS;
scripts/refs/setup_shear_ref.py the oracle, reusing the checksum-pinned resolve_divisor). THE PROOF
(tests/av1_mv.tcyr): 17 KATs — identity→all-zero+valid, three real warp_estimation outputs (4 distinct
params each), the wmmat[2]<=0 guard (zero AND negative), the reduce (100→128), both INT16 clamp bounds, and
BOTH realizability checks pinned from BOTH directions at their exact boundaries (each of the 4/7/4/4 coeffs +
the >= comparator). MUTATIONS, 19 killed (divisor input / raw-shift / every param formula / reduce / all
four validity coeffs increase AND decrease / both >= / guard); lone survivor a PROVABLY-EQUIVALENT ±1 in the
INT16 clamp bound (the granularity-64 reduce absorbs it — clamp PRESENCE separately witnessed by removing it).
THE REVIEW (2 dims, worktree-isolated, patch-applied, verified): fixed-point + memory-safety CLEAN; one MINOR
coverage gap found + closed (the gamma/delta coeffs were un-witnessed for an INCREASE — the sole reject case
bad_gd is symmetric; added gamma/delta boundary cases AND, by the same logic, the alpha/beta increase cases —
shipped code was spec-correct). 0.7.94 LESSON: a SYMMETRIC boundary case (gamma==delta) pins neither
coefficient's magnitude; a validity coefficient needs BOTH a reject-at-exact-boundary case (catches decrease)
AND a pass-just-under-boundary case (catches increase) to be fully mutation-covered. Next: **the warp-filter
table (dav1d_mc_warp_filter[193][8]) + block_warp (7.11.3.5) + OBMC + the temporal scan**. **Prior: WARP
ESTIMATION (0.7.93).**

**0.7.93** — **WARP ESTIMATION (local warp model).** The
least-squares solve (spec 7.11.3.8) turning the find_warp_samples CandList into a 6-param affine
LocalWarpParams[0..5] + LocalValid — the direct consumer of the 0.7.79 warp-sample leaves, and the first
half of the warp arc. Like setup_global_mv it is a pure DERIVATION (no bitstream symbol → no encoder
inverse) and NOT yet wired to pixels (LOCALWARP motion stays gated in av1_intertile until the warp-MC bite
that needs the warp-filter table). av1_mv.cyr adds: av1_div_lut_tbl (the lazy 257-entry Div_Lut[i]=round(2^22/
(256+i)); anchors [0]=16384=2^14, [256]=8192=2^13, exact — no tie ever occurs) + av1_resolve_divisor (7.11.3.7:
n=FloorLog2(|D|), f=(n>8)?Round2(e,n-8):e<<(8-n), divShift=n+14, divFactor=±Div_Lut[f], f∈[0,256] guarded);
the LS macros av1_ls_square/product1/product2 (Tikhonov +1, exact >>2 — arithmetic >>> on the SIGNED product
numerators); av1_warp_mult_clip (Round2Signed(v*divFactor, divShift) then a diag/nondiag Clip3 window); and
av1_warp_estimation (accumulate symmetric 2x2 A + Bx/By over samples with the LS_MV_MAX per-sample guard →
det==0 is the SOLE LocalValid=0 exit → Cramer solve scaled by resolve_divisor → diag clamp near 1<<16 /
nondiag near 0 → translation wmmat[0..1] anchored at the block center, ±2^23 clamp). CandList is ALREADY
1/8-pel (add_sample) so NO extra *8. Av1WarpModel record (av1_warp_model_new/_valid/_param). 4-source
reconciled (spec+libaom+dav1d+focused-divisor → adjudication; scripts/refs/warp_estimation_ref.py the
spec-literal oracle). DEFERRED (un-witnessable by a self-consistent test → conformance-vector bite,
roadmap "warp"): the libaom LS_MAT_MIN/MAX accumulator clamp (existence+bounds unverified) and the
shear-realizability rejection (get_shear_params ~7.11.3.6, a SEPARATE post-process). THE PROOF
(tests/av1_mv.tcyr): Div_Lut via 9 anchored spot values + a full 257-entry sum/position-weighted-checksum
digest (defeats the circular per-entry accessor test); resolve_divisor over 2^n±1 boundaries (witnessing
f=0, f=256, negative D); 13 warp KATs vs the ref port — identity/translation, a clean 4-distinct-param
affine, the LS_MV_MAX guard (BOTH horizontal and vertical conjuncts), all four clamp bounds (diag
57345/73727, nondiag ±8191), the divShift<0 rescale branch (det=1 single sample), the ±2^23 translation
clamp, a single-sample + a small negative-product case, det==0→invalid. MUTATIONS, 16 killed (Div_Lut
rounding / resolve shift+branch / every LS macro / Cramer products / both clamp bounds / guard / translation
anchor / invalidation / signed rounding); the lone survivor is a PROVABLY-EQUIVALENT >-vs->= at the n=8
divisor branch (e<<0 == Round2(e,0) == e). 0.7.93 LESSON: symmetric 4-sample vectors MASKED the
arithmetic-shift + signed-rounding bugs via an i64-overflow coincidence (two ~4.6e18 logical-shift terms
summed just past i64-max and wrapped back to the correct value) — a SINGLE-sample and a small 2-sample case
witness them cleanly. THE REVIEW (3 dims, worktree-isolated, patch-applied, every finding verified): math +
memory-safety CLEAN; three MINOR test-coverage gaps found + closed (divShift<0 branch, the vertical guard
conjunct, the translation-clamp bound MAGNITUDE — all with the shipped code confirmed spec-correct; new
K/CV/TC KATs now fail red under the matching mutation). Next: **warp MC (the warp-filter table) + OBMC + the
temporal scan**. **Prior: WEDGE INTER-INTRA (0.7.92).**

**0.7.92** — **WEDGE INTER-INTRA PREDICTION.** The second (and
final) interintra variant: a single-ref inter block with the interintra flag AND wedge_interintra==1 blends
its inter MC with an INTRA prediction through a WEDGE mask from the compound codebook (0.7.90) rather than a
smooth mask (0.7.91) — completing the masked-interintra family (every AV1 interintra mode now decodes). Small
delta reusing verified machinery. av1_mc.cyr: av1_mc_pred_interintra gains is_wedge/wedge_idx params — the
WEDGE branch builds the codebook mask on LUMA only (plane 0) at the NOMINAL block size with wedge_sign forced
0 (interintra never signals a sign) and CHROMA SUBSAMPLES the plane-0 mask via av1_diffwtd_mask_at (exactly
like compound wedge — UNLIKE smooth, which regenerates per plane); the blend is the same FINAL-precision
Round2(m*intra + (64-m)*inter, 6) — no ib, no Clip1 — reused verbatim from 0.7.91. Un-gate both lanes for
WEDGE interintra (the wedge_interintra==0 reject removed from both; overhang + non-SIMPLE motion stay, gates
still mirror); the decode dispatch threads av1_interintra_wedge + av1_interintra_wedge_idx (wedge_idx is
entropy-bounded [0,15] → shape*16+idx ∈ [0,47] never OOBs the 48-entry codebook). 3-source verified
(interintra.md §3). THE PROOF (tests/av1_mc_driver.tcyr, av1_intertile.tcyr): a LUMA orchestration test
building the wedge mask INDEPENDENTLY (av1_wedge_mask_build) + integer-MV-0 inter + av1_intra_predict into a
temp frame, recomputing the blend (catches wrong mask/shift/operand without sharing the MC blend); a 4:2:0
CHROMA case whose oracle 2x2-averages the luma mask MANUALLY (independent of av1_diffwtd_mask_at), run over
BOTH a row-invariant VERTICAL wedge (idx6) AND an OBLIQUE wedge (idx1=O63, band crossing the bottom-right
quadrant) so the plane==0 build-guard is witnessed; a decode round-trip (32x32 via SPLIT, WEDGE idx0/idx6)
equal to the oracle AND differing from pure-inter. Mutations, 0 survivors: the is_wedge mask-build branch,
the subsampled chroma read, the forced wedge_sign, the decode-dispatch wedge threading, and the plane==0
build guard each go red. THE REVIEW (worktree-isolated, patch-applied): the wedge-interintra delta CLEAN —
build/read branches match, plane-0-before-chroma ordering guaranteed by the decode plane loop (Av1_McMask
survives the intervening intra/inter calls), gates mirror + codebook index bounded, SMOOTH unregressed; no
correctness/memory-safety findings. One mutation-coverage gap flagged + closed: the sole chroma case (idx6)
is a row-invariant wedge whose constant bottom-right quadrant lets a mask erroneously rebuilt-at-chroma
reproduce the correct subsamples — the added oblique idx1 case makes the plane==0 guard fail red under
mutation. Next: **OBMC/warp + the temporal scan**. **Prior: SMOOTH INTER-INTRA (0.7.91).**

**0.7.91** — **SMOOTH INTER-INTRA PREDICTION.** A single-ref
inter block with the interintra flag (ref1==INTRA) blends its inter MC prediction with an INTRA prediction
of the same block via a smooth mask. Unlike compound (two inter preds at intermediate precision), inter-intra
crosses the inter/intra boundary — the keyframe intra predictor (av1_intra_predict) is invoked UNCHANGED from
the inter tile path. Scope = SMOOTH interintra (II_DC/V/H/SMOOTH); WEDGE interintra deferred to 0.7.92; a
frame-edge OVERHANG is refused (av1_intra_predict writes the NOMINAL block, no write-clamp). av1_mc.cyr:
av1_ii_weight (the 128-entry Ii_Weights_1d monotone 60..1 table) + av1_ii_smooth_mask_build (sizeScale =
128/Max(w,h); II_DC=flat 32, II_V=row Ii_Weights[i*scale], II_H=col [j*scale], II_SMOOTH=[Min(i,j)*scale];
m weights INTRA). CHROMA REGENERATES the mask at the chroma block size, NOT subsampled from luma (a cross-
source discrepancy — 4:2:0 32x32 V chroma row0 = 60, not the averaged 56). av1_mc_pred_interintra: inter ->
Av1_McOut at FINAL precision (av1_mc_pred_core compound=0), intra -> frame (av1_intra_predict; II_SMOOTH->
SMOOTH_PRED=9), blend reads intra back = Round2(m*intra + (64-m)*inter, 6) — NO ib, NO Clip1 (both preds at
pixel precision, convex combo stays in range; the compound ib+6/Clip1 combine would corrupt it). Un-gate both
lanes for SMOOTH interintra. 3-source verified (interintra.md). THE PROOF (tests/av1_mc_driver.tcyr,
av1_intertile.tcyr): the smooth mask vs a 28-checksum pin (size x mode) vs the new spec-literal
scripts/refs/interintra_ref.py; an orchestration test running av1_intra_predict INDEPENDENTLY into a temp
frame + integer-MV-0 inter (== ref pixel) + the ref-verified mask, recomputing the blend (catches wrong
shift/clip/operand-order without sharing the blend); a 4:2:0 CHROMA case witnessing regeneration; a decode
round-trip (32x32 via SPLIT, DC/V/SMOOTH) equal to the oracle AND differing from pure-inter. Mutations, 0
survivors: the blend shift/operand/mode-remap/chroma-regen/inter-precision die in the driver's INDEPENDENT
orchestration oracle (the round-trip shares av1_mc_pred_interintra), the decode dispatch dies in the
round-trip. THE REVIEW (2 dims, worktree-isolated): math CLEAN (Ii_Weights + V/H orientation + chroma regen +
blend precision + mode remap), invocation+gate+memory-safety CLEAN (av1_intra_predict arg positions +
avail_u/avail_l wiring, intra-then-inter-then-blend ordering no-clobber, overhang gate sufficient incl.
chroma, buffers bounded). One CONFIRMED finding FIXED: (F1) the encode gate mirrored the wedge+motion rejects
but NOT the decode's overhang reject (an overhanging interintra block would encode but decode-reject) — the
encode gate now mirrors it in full. Next: **WEDGE interintra (0.7.92), OBMC/warp + the temporal scan**.
**Prior: COMPOUND WEDGE (masked) (0.7.90).**
The first inter path that codes coefficients: a non-skip inter block decodes with the reconstructed residual
ADDED onto the MC prediction. Scope = UNIFORM tx (TX_MODE_LARGEST / ONLY_4X4, one uniform tx per plane);
var-tx (TX_MODE_SELECT recursion) stays a cleanly-gated later bite. The coeff loop was already inter-ready
(txb_skip/eob/coeff_base/br/dc_sign CDFs are set-agnostic) — the only NEW machinery is the inter
TRANSFORM-TYPE reads: `av1_transform_type_decode/encode` gained the is_inter branch (reads/writes
`inter_tx_type`, placed BEFORE the set dispatch — the tx-set enum COLLIDES INTER_1==INTRA_1); new
Default_Inter_Tx_Type_Set1/2/3 CDFs (spec §10, 3-source verified) into av1_noncoeffcdf's TWO-tier blob (static
builder 1636→1695 AND the av1_ncdf_new copy 1634→1693 — the ship-green-wrong trap); Tx_Type_Inter_Inv_Set1/2/3
+ Tx_Type_In_Set_Inter[4][16] into av1_txtype; compute_tx_type inter-chroma co-location (the block's single
luma TxType via AV1TTC_LUMA_TXTYPE, since <=64x64 uniform blocks have one luma tx). The DRIVER
(av1_intertile): av1_transform_block_inter + av1_residual_inter (NO intra predict; coeffs is_inter=1 +
reconstruct-onto-MC) + the paired encode lane (reads a per-block residual plan via the new AV1FB_RESID slot),
wired behind a VAR-TX gate (skip==0 && TX_MODE_SELECT && sub_size>BLOCK_4X4 && base_q!=0 → UNSUPPORTED, both
lanes). Av1BlockInfo grew 224→232 (a layout-guard test caught it). THE PROOF (tests/av1_intertile.tcyr, 166):
non-skip blocks round-trip with pixels EXHAUSTIVELY equal to an INDEPENDENT oracle (MC + reconstruct composed
from verified leaves with KNOWN planted coeffs/tx types) — per set (INTER_1/2/3), mono + 4:2:0, zero-residual
== pure MC; the 4:2:0 case caught a tx-type-vs-tx-size bug in the TEST oracle (decoder was right). Plus
tx-type round-trip, compute_tx_type matching scripts/refs/inter_residual_ref.py, absolute-offset CDF/table
pins, the var-tx gate. 11 mutations, 11 killed, 0 survivors. THE REVIEW (14 agents, 4 dims, worktree-isolated) confirmed 5+2 findings, all folded: the MAJOR was round-trip circularity (wrong interior CDF/membership/inverse values SURVIVED — every test round-trips through drishti's own encoder; fixed with FULL absolute-offset pins of all 59 CDF + 30 inverse + 64 membership entries vs the ref, killing the 3 survivors); a real encode/decode chroma-tx-type DESYNC when the luma tx is all-zero (no transform_type symbol written -> decoder derives DCT_DCT; the encoder now matches, byte-comparison witnessed); lossless chroma LFTX clamped to TX_4X4; reduced_tx_set threaded from the fh (latent fix) + covered; rectangular tx-set + the one-luma-tx-per-block co-location precondition pinned. The pre-existing use_128x128_superblock gap (read but ungated → a 128-SB stream silently mis-parsed as 64x64, returning DR_OK on garbage) is now FIXED: av1_frame_dec_new latches DR_ERR_UNSUPPORTED at the one chokepoint every decode path (intra+inter) shares, before any tile runs (test_frame_decode_sb128_rejected, mutation-verified — removing the gate flips UNSUPPORTED→DR_OK). Inter suite 166->343. Next: **the VAR-TX inter residual**
(read_var_tx_size + txfm_split CDF + transform_tree + the full per-4x4 TxTypes grid), then compound/OBMC/warp
+ the temporal scan. **Prior: THE INTER TILE DECODE — THE MILESTONE.**
A genuine AV1 inter frame decodes END-TO-END: raw bytes → the complete mode-info decode → motion-
compensated pixels from a DPB reference, through decode_block/decode_tile AND av1_decode_stream. NEW
module `src/av1_intertile.cyr` (after av1_dpb, the enum-visibility rule; the block/tile dispatchers
forward into it): av1_tile_set_inter_ctx + av1_decode_block_inter (5.11.15 driver → the skip scope
gate → compute_prediction per plane via av1_mc_pred_block from av1_dpb_ref_frame → the 5.11.4 storage
loops) + the paired encoder + the inter tile drivers (four per-tile adaptive inter CDF families).
Av1Tile grew 424→544 (the inter context + AV1TILE_IERR — a STICKY inter-lane error latch: the partition
walk discards block returns, so gate errors latch per block and the tile driver surfaces them).
Av1FrameDec carries DPB+refs; av1_frame_dec_group routes non-intra frames (UNSUPPORTED without a DPB);
av1_decode_stream threads its DPB+refs into both OBU paths. SCOPE (each gated UNSUPPORTED,
roadmap-tracked): non-skip inter residual / compound / inter-intra blend / OBMC-warp / scaled refs.
THE PROOF (tests/av1_intertile.tcyr, 98): gradient-reference tiles decode with pixels EXHAUSTIVELY
equal to an INDEPENDENT av1_mc_pred_block computation — integer (4096 px), sub-pel, dual-filter,
a 2x2-SB 128x128 frame with four MVs (16384 px; both neighbour-threading directions + per-quadrant
MI values), 4:2:0 THREE-PLANE two-SB (per-plane exhaustive oracles), GOLDEN→slot-3 reference
SELECTION over a decoy slot 0, and a NON-SB-aligned 48x48 frame (extent clamps + raw border-zero
probes); the spot KAs initially had the MV sign BACKWARDS and the exhaustive oracle overruled the
author, as designed. Plus the BYTE-STREAM layer: bit-exact non-still SEQ + KEY + INTER header builders
(parse-back verified, every byte consumed, KEY + INTER field pins incl. heights) through
av1_decode_stream — two frames from pure bytes. THE REVIEW (36 agents, 4 slices) confirmed 16 findings,
all folded in-cut — the MAJOR was a real spec deviation the mono monoculture hid: sub-8x8 blocks whose
chroma unit SPANS SIBLINGS (compute_prediction predicts the full unit from sibling MVs) emitted stale
chroma as DR_OK; now geometry-GATED UNSUPPORTED on both lanes before any symbol work (the sibling-MV
loop is its own bite, roadmap.md), witnessed by a leaf-built 4:2:0 payload. Also fixed: lossless
skip-inter TxSize (read_tx_size's TX_4X4 early-out, both lanes), the ICDEF cdef-plan slot (copied, and
a plan-less cdef-wired encode is refused, never a null deref), and eight test-adequacy repairs.
26 mutations total: 24 killed (13 original + 13 review-hardening, two of which forced their own test
strengthening: write-side LFTX pin, two-SB chroma), 2 TRACKED residuals (skip-ctx threading is
value-lucky while all blocks skip; in-tile skip-mode ctx only at zero — both become killable with the
non-skip bite; roadmap.md). Recorded, not in-cut: reset_block_context's absolute-vs-rebased strips
(pre-existing intra-lane, inert all-skip; flagged for the non-skip bite) — **FIXED post-cut
(unreleased)**: rebased tile-relative to match the 0.7.50 coeff-ctx convention, witnessed by a
windowed-tile sentinel pin + a decode-level non-first-tile test, both mutation-verified (CHANGELOG
Unreleased). Next: **the NON-SKIP INTER
RESIDUAL** (var-tx reads + inter coeffs — makes the residuals real and the two tracked residuals
killable), then compound/OBMC/warp + the temporal scan.
**Prior: INTER_FRAME_MODE_INFO 0.7.83
(spec 5.11.15), THE OUTER DISPATCH.** The last mode-info layer before the inter tile decode:
`src/av1_intermode.cyr` adds the Skip_Mode CDF (§10, refcdf blob 168→177, per-value absolute pins),
**av1_read_skip_mode(_sym)** (the full 5.11.11 six-condition gate), **av1_read_is_inter** (the 5.11.15
four-way selection over the renamed _sym leaf), the **Av1BlockInfo** record and the
**av1_inter_frame_mode_info** driver + inverse — neighbour preamble at the spec position, then the
0.7.82 orchestrator; segmentation reads / delta-q/lf / the intra fork gate hard as DR_ERR_UNSUPPORTED
CONSUMING NOTHING (each roadmap-tracked; the cdef splice mirrors intra's 0.7.32 record). Verified
against `scripts/refs/inter_frame_ref.py`; **25 mutations, 0 survivors** (14 author + 11 review) — two
UNSUPPORTED-gate mutants INITIALLY SURVIVED plain return-code asserts (a dropped gate lands on
UNSUPPORTED via the downstream intra fork by accident) and died only to marker-only streams proving zero
consumption; two harness patterns aliased into the writer's identical gate block, caught as PATTERN
ERRORs. The 4-slice adversarial review (which survived an API-outage marathon — SIX all-529 void
completions correctly discarded before the seventh ran 38 agents) confirmed **17 findings (7 major),
0 refuted — all closed in-cut**: the writer silently desynced on gate-uncodable records (skip_mode /
is_inter / the skip-coupling now surface DR_ERR_BOUNDS — the unrepresentable-record convention's third
catch); the cdef splice was UNEXERCISED in both drivers (now driven with a live ctx: the decoded index
must LAND in the reader's grid, a skip=1 block must leave it untouched); the seg-feature closures were
FALSELY VERIFIED — asserts after the marker prove nothing, and even per-case trailing literals pass by
EC luck on one high-probability binary symbol (measured twice) — the deterministic kill PLANTS a
skip_mode SYMBOL value 1 after the gated call so a wrongly-consuming gate fails BY VALUE; the 5.11.15
REF_FRAME-beats-GLOBALMV priority pinned both-features-active; leaf-built OUTER conformance (skip-mode
form at nonzero ctx + the F5 schedule at 4x8 with threaded skip ctx) killed the symmetric ctx/size/
threading mutants; the Av1BlockInfo layout pinned absolutely. Next: **the INTER
TILE DECODE** (the milestone), then intra_block_mode_info in inter frames + the deferred reads.
**Prior: INTER_BLOCK_MODE_INFO 0.7.82
(spec 5.11.23), THE ORCHESTRATOR.** Every inter subsystem from 0.7.62–0.7.81 composes into the complete
per-block decode: read_ref_frames → isCompound → find_mv_stack (the refs + GLOBAL-MV candidates are
installed into the scan ctx HERE — they depend on the just-decoded refs) → YMode (skip_mode
NEAREST_NEARESTMV / seg SKIP|GLOBALMV GLOBALMV / @@compound_mode / the new_mv chain) → DRL → assign_mv →
read_interintra_mode (its RefFrame[1]=INTRA side-effect applied BETWEEN stages) → read_motion_mode
(post-ii ref1) → read_compound_type → the interp tail. **Av1InterBlock** output record (layout pinned);
**av1_write_inter_block_mode_info** + the av1_write_assign_mv_* family (the full inverse); four new seq
accessors. A DEVELOPMENT-CAUGHT writer bug (the marker caught it pre-review): the inverse keyed the
5.11.28 side-effect on SETREF1 — a READER output — desyncing ref1; now keyed on the interintra flag
gated !isCompound && !skip_mode, as the spec assigns it. Verified against
`scripts/refs/inter_block_ref.py` (the 5.11.23 SYMBOL SCHEDULE: group order/presence, get_mode,
has_nearmv, DRL read counts; 11 labeled schedules). 12 full-path round-trips behind the 0xA5 marker
(incl. a TRANSLATION global vector (1,2) pinning the set_global wiring, the skip_mode marker-only
stream, skip-beats-seg, and the interintra→ref1→motion-mode-SIMPLE interaction end-to-end). ALL
MUTATION-VERIFIED — **20 mutations, 0 survivors** (12 author: set_refs drop 40 / global install 2 /
order flips 4+47 / DRL 7 / list swaps 4+6 / side-effect drops 4+3+1+1 / default corrupt 2; 8
review-driven: mv_ctx wiring / position swaps ×2 / set_global reorder / ref1-guard revert / en_dual
mis-wire / force_int drop / mi_size hardcode). The 4-slice adversarial review confirmed **15 findings
(4 major), 1 refuted — all closed in-cut**: the writer's interintra side-effect lacked the full 5.11.28
gate (now DR_ERR_BOUNDS on an uncodable record); the REF PORT ITSELF had three wrong rows (4/8/10 —
inputs copied across rows, caught by reviewers re-deriving each case; the known-answer source is code
too and needs per-case derivation); and the systemic fixture monocultures (square positions +
IDENTITY/TRANSLATION models left the global-MV threading DEAD WIRING; identical-default MV CDFs made the
mv_ctx wiring round-trip-invisible — pinned via the adaptation-count slots; seq enables / precision /
mi_size never varied; the II-wedge + CT-group paths never crossed the orchestrator; no leaf-built
conformance schedule). One more Cyrius arg-count silent-miswire hit during hardening (ib_rt_at called
with 12 args for 14 params — caught by the probe discipline, the 0.7.77 lesson again). Next:
**inter_frame_mode_info** (5.11.15 — the outer dispatch), then the INTER TILE DECODE (the milestone).
**Prior: READ_REF_FRAMES 0.7.81 (spec
5.11.25), the reference dispatcher + seg_feature_active (5.11.14).** `src/av1_frame.cyr` adds
**av1_seg_feature_active** (segmentation_enabled && FeatureEnabled[seg][feature]; out-of-range indices
read NOTHING and report inactive) + the missing SEG_LVL_SKIP=6 / SEG_LVL_GLOBALMV=7 constants.
`src/av1_intermode.cyr` adds the **av1_read_ref_frames** DISPATCHER — three no-symbol paths in spec order
(skip_mode → the SkipModeFrame pair; active SEG_LVL_REF_FRAME → its parse-clipped FeatureData ref
VERBATIM incl. the 0 = INTRA datum, + NONE; active SEG_LVL_SKIP or SEG_LVL_GLOBALMV → LAST + NONE), else
@@comp_mode gated on `reference_select && min(bw4, bh4) >= 2` (forced SINGLE otherwise, no symbol) into
the 0.7.69 compound / 0.7.68 single tree with the 0.7.75/0.7.76-derived contexts, ctx records filled into
a lazily-allocated PERSISTENT scratch (av1_rrf_scratch — no per-call arena growth, the 0.7.60 lesson) —
plus the gate-replaying **av1_write_ref_frames** inverse (is_comp = r1 > INTRA_FRAME: NONE=-1 and
INTRA_FRAME=0 both classify single). Verified against a NEW committed spec-literal port
(`scripts/refs/ref_frames_ref.py`: the dispatch + seg_feature_active, 15 labeled cases incl. BOTH
priority orderings — skip_mode beats seg REF_FRAME; REF_FRAME beats SKIP on the same segment). Tests:
every path round-tripped both ways behind the 0xA5 literal marker; decode-side CONFORMANCE streams
hand-built with the LEAF writers (the forced-SINGLE gate codes NO comp_mode at 4x8/8x4 and codes it at
the exact 8x8 boundary); FeatureData boundary values 0/7 verbatim; guard boundaries pinned at BOTH edges
(segment_id -1/0/7/8, MiSize -1/21/22/25); adaptive-CDF lockstep; writer guard parity. ALL
MUTATION-VERIFIED — **16 mutations, 0 survivors** (every dispatch path dropped / wrong feature's data /
the reference_select gate / min `>=2`→`>=1` and `>=3` / inverted comp_mode dispatch / the single path fed
the COMPOUND ctx filler / skip-pair index swap / writer + PAIRED SEG_REF drops — the ref-port-pinned
expectations catch the paired one / both index guards / seg_feature_active ignoring segmentation_enabled).
One harness pattern initially ALIASED into the motion-mode pair's identical guard+skip sequence — caught
as a PATTERN ERROR by 0.7.80's unique-anchor discipline, re-anchored, killed. The 4-slice adversarial
review confirmed **9 findings (2 major, 7 minor — all test/precondition classes, 0 wrong decodes), all
closed in-cut** with 11 more killed mutants (28 total): the writer's comp_mode gate pinned through
PAIRED round-trips at 8x8/4x8/ref_select-off; a nonzero comp_mode_ctx fixture (the shared nb aliased
every ctx to 0); absolute-slot pins for SEG_LVL_SKIP/GLOBALMV (circular through the constants
otherwise); the writer now surfaces an unrepresentable compound pair as DR_ERR_BOUNDS instead of DR_OK +
an unparseable stream; r1==INTRA_FRAME boundary, writer negative-edge guards, non-vacuous
planted-alias probes for seg_feature_active's first-invalid edges, and the AV1CCTX_SIZE layout contract.
A mid-run notification carrying an unverifiable "result" (empty output file, journal still running, its
central claim failing live reproduction) was DISCARDED — only the journal-backed completion was
recorded. Next: the
**inter_block_mode_info orchestrator** (5.11.23 — pure composition, every part now exists), then
inter_frame_mode_info (5.11.15), and the inter tile decode. **Prior: the read_motion_mode gating driver +
is_scaled 0.7.80 (`av1_frame.cyr` av1_is_scaled 14-bit rounded ratios + the full 5.11.27 gate over the
_sym leaves + warp samples, vs `scripts/refs/motion_mode_ref.py`; 21 author + 5 reviewer mutations all
killed; the review found 2 MAJOR test-adequacy gaps — the y_mode restriction untested + guard boundaries
unpinned — closed in-cut); the warp-sample leaves `av1_mv.cyr` 0.7.79 (7.10.4 find_warp_samples /
add_sample + has_overlappable_candidates, vs `scripts/refs/warp_samples_ref.py`, 8 mutations all killed
after the uniform-square-fixture lesson); the gating orchestrators
`av1_intermode.cyr` 0.7.78; the last three CDF contexts 0.7.77
(EVERY inter context is now derived);
reference-context family 0.7.76

neighbour CDF contexts 0.7.75
(the first un-deferral);
MI-grid population `av1_mv.cyr` 0.7.74
(closes the
producer→consumer loop); read_compound_type `av1_intermode.cyr` 0.7.73
(every inter mode-info SYMBOL READ is in —
the read_ref_frames / inter_block_mode_info orchestrators that compose them are not); inter-intra reads 0.7.72; interp filter + motion mode
0.7.71; compound mode path 0.7.70; compound reference path 0.7.69; reference-selection
reads (single) 0.7.68; single-prediction inter mode reads
0.7.67; MV component decode 0.7.66; find_mv_stack driver `av1_mv.cyr` 0.7.65; spatial neighbour scans 0.7.64;
MV candidate stack 0.7.63; MV-prediction foundation 0.7.62; DPB / ref-frame buffer `av1_dpb.cyr` 0.7.61; MC
driver `av1_mc_pred_block` 0.7.60; `emu_edge` 0.7.59; `put_8tap` 0.7.58; Subpel_Filters 0.7.57; superres
0.7.52–0.7.56; multi-tile 0.7.47–0.7.51; 10-bit 0.7.46 — 3 of 4 decode tracks done, inter underway.** Next
on the inter track: the INTER TILE DECODE that lets
`av1_decode_stream` decode a genuine inter frame
referencing the DPB through the MC driver, then the temporal scan (needs the DPB's deferred saved MVs) +
scaled-reference/BILINEAR MC + OBMC/warp; plus film-grain synthesis; then conformance + the encode-lane
completion. The remaining distance to 1.0: AV1 closes in 0.8.x (ten batches, 0.8.2 → 0.8.11, decode
then encode), then the other per-codec arcs (0.9.x H.264 → 0.11.x VP8/VP9), audit (0.12.x) and
freeze/docs (0.13.x), each batched. See [`CHANGELOG.md`](../../CHANGELOG.md)
+ [`roadmap.md`](roadmap.md).

> **Start here if you are new**: [`docs/guides/verification.md`](../guides/verification.md)
> — the verification loop every AV1 bite follows and, more importantly, the failure modes
> that shipped green without it (circular tests, aliased fixtures, digest blindness,
> silently-shadowed duplicate names). Build/test cleanly with
> `CYRIUS_NO_WARN_PIN_DRIFT=1 CYRIUS_NO_WARN_SHADOW_LIB=1`.
>
> **Gate discipline** (2026-07-11): `make lint` is part of the green bar and is
> reported by its actual exit code — never folded into "green" while red. A
> >120-char line had silently failed it since the entropy-decoder work; fixed in
> 0.7.29. A full doc-claim audit + deferral squash is scheduled for the 0.7.x
> close-out (see roadmap.md / memory).

## Toolchain

- **Cyrius pin**: `6.7.24` (in `cyrius.cyml [package].cyrius`). History:
  6.4.46 at 0.7.7 (when `>>>` landed), 6.4.78 at 0.7.128, 6.6.2 at 0.7.130,
  6.6.20 at 0.7.131, 6.7.9 at 0.8.0, 6.7.18 at 0.8.1, 6.7.24 at 0.9.6. From
  6.7.10 on, a moved pin with a stale `lib/` STOPS the build (`cyrius lib
  sync --full` fixes it), and a wrong argument count is a hard compile
  error. 55 small functions are marked `#inline` (since 0.9.8); 31 of the marks
  are honoured from 6.7.23 on, and an older toolchain warns and runs slower.
  Since 0.9.6 drishti calls 6.7.19's allocation scopes (`alloc_push`, `alloc_pop`, and the
  stdlib's own `_alloc_scope`), so the bundle needs 6.7.19 or newer. Under
  the 6.6.x+ wrapper the pin **selects** the toolchain: `cyrius --version`
  reports `manifest-pin`, and that exact version runs, regardless of the
  newer wrapper at `~/.cyrius/bin`. Build, test and lint run with no
  pin-drift or lib-shadow warnings at this pin.
  - `cyrius fmt <file>` **rewrites in place** in 6.6.x. Use `--check` or
    `--dry` to report only.
  - The 6.6.x formatter's continuation indent is 2 spaces per open paren
    (4 accepted). The tree was brought into line at 0.7.131.
- **`lib/`**: a real directory (never a symlink; `make check-lib-wiring`
  enforces it), **committed**, and byte-identical to the pinned toolchain's
  bundled snapshot. It is refreshed with `cyrius lib sync --full`, plus
  `--relock` when a build under a just-moved pin has already locked the old
  rows. `cyrius.lock` records a sha256 per file (`cyrius deps --verify`).

## Source (122 `[lib]` modules, in `[lib]` dependency order)

| Module | Family | Surface |
|--------|--------|---------|
| `src/drishti.cyr` | core `dr_` | error record + reserved code bands, `drishti_version()` (`MAJOR*1000000 + MINOR*1000 + PATCH`), the allocators and the frame arena, format sniff (`dr_sniff`) |
| `src/bits.cyr` | core `dr_` | MSB-first bitreader / bitwriter with sticky errors; leb128 / uvlc / ue / se / su / ns read + write, FloorLog2, little-endian byte helpers |
| `src/nal.cyr` | core `dr_` | the NAL layer H.264 and H.265 share (0.10.0): the Annex B scanner (`dr_annexb_*`), emulation prevention out and in |
| `src/trace.cyr` | core `dr_` (`dr_tr_*`) | the syntax trace (0.10.0, H.264's until then): every element a parser reads, as "position name value" lines, for the gates to hold to JM's and HM's |
| `src/ivf.cyr` | core `dr_ivf_` | IVF read / write (AV01 / VP80 / VP90) |
| `src/frame.cyr` | core `dr_frame_` | shared YUV planar frame (DrFrame): 1 or 3 planes of 16-bit samples, subsampling, border, `dr_clip1`, `dr_frame_block_inside`; the frame pool the decoder's memory bound draws on |
| `src/metric.cyr` | `dr_` | how far two blocks of samples are apart, and a square root (0.11.5; the first two were H.264's until then): the sum of absolute differences, of transformed ones, the squared error; for encoders of 8-bit video |
| `src/rc.cyr` | `dr_` (`dr_rc_*`) | the rate controller every encoder shares (0.9.7; AV1's own from 0.8.10): the reservoir plan over a family's fitted rate curves (ADR 0004), the trial, the follower, CBR's buffer, CQ's floor, a format's own limit on a picture's bits, the recode |
| `src/av1_obu.cyr` | `av1_` | OBU header parse, iterator walk and header write (5.3.1–5.3.3); trailing-bits / byte-alignment checks (5.3.4 / 5.3.5); the `drop_obu` operating-point test |
| `src/av1_seq.cyr` | `av1_` | `sequence_header_obu` (5.5.1–5.5.5) → Av1Seq, every field; `choose_operating_point` |
| `src/av1_frame.cyr` | `av1_` | uncompressed frame header (5.9.2–5.9.31) for every frame type → Av1FrameHeader; the eight-slot reference state (7.8 `set_frame_refs`, the 7.20 metadata save, the 7.21 loads); `av1_is_scaled` (5.11.27), `av1_seg_feature_active` (5.11.14) |
| `src/av1_hdrw.cyr` | `av1_` (`av1_hdrw_*`) | header writers: sequence header, every frame header type, OBU / tile-group framing; each the exact inverse of its parser, record for record |
| `src/av1_symbol.cyr` | `av1_` | symbol decoder (8.2) + its exact-inverse encoder, the rate estimator, the symbol log / replay the filter searches code through, and the `_bool` subexp family (5.11.58) |
| `src/av1_itx.cyr` | `av1_` | inverse transforms (7.13): DCT 4–64, ADST 4–16, identity, WHT, and the 2D driver |
| `src/av1_intra.cyr` | `av1_` | intra prediction (7.11.2): DC / PAETH / SMOOTH ×3, directional with the edge filter and upsample, recursive filter-intra; chroma-from-luma (7.11.5) |
| `src/av1_quant.cyr` | `av1_` | dequantization (7.12.2): Dc / Ac_Qlookup (8 / 10 / 12-bit), `get_qindex`, `get_dc_quant` / `get_ac_quant`, the per-plane delta selection |
| `src/av1_qm.cyr` | `av1_` (`av1_qm_*`) | quantizer matrices (7.12.3 step 1b, 9.5): packed fundamental matrices expanded by 9.5.2; `av1_qm_matrix` picks a transform block's |
| `src/av1_recon.cyr` | `av1_` | reconstruct (7.12.3): dequantization with the QM path, `dqDenom`, the 2D inverse transform, FLIPADST flips, the `Clip1` add behind the block-write guard |
| `src/av1_ftx.cyr` | `av1_` (`av1_ftx_*`) | forward transform (encoder): the 7.13 inverses transposed at 12-bit, bit-exact with libaom's |
| `src/av1_fquant.cyr` | `av1_` (`av1_fquant_*`) | quantizer (encoder): libaom's dead-zone rules in exact integers, at the decoder's own steps and matrix weights |
| `src/av1_scan.cyr` | `av1_` | coefficient scans: `get_scan` (5.11.41) + the 32 Default / Mrow / Mcol tables (9.2) |
| `src/av1_coeff.cyr` | `av1_` | coefficient level contexts (8.3.2): `get_tx_class`, `get_coeff_base_ctx`, `get_br_ctx`, the eob_pt context, their offset tables |
| `src/av1_coeffcdf.cyr` | `av1_` | default coefficient CDFs (9.4): all seven families × 4 quantizer buckets |
| `src/av1_noncoeffcdf.cyr` | `av1_` | default non-coefficient CDFs (9.4) other than the inter-mode families: partition (W8–W128), skip, intra modes, CfL, angle, filter-intra, tx size / type / partition, restoration type, segment id, delta q / lf, palette, intrabc; `av1_ncdf_new` |
| `src/av1_modeinfo.cyr` | `av1_` | `intra_frame_mode_info` (5.11.7) decode + inverse encode: segment id (5.11.9 / 5.11.19), skip (5.11.11), delta q / lf (5.11.12 / 5.11.13), intra modes, angles, CfL, filter-intra, `read_cdef` / `clear_cdef` (5.11.55 / 5.11.56); the block-size conversion tables (9.3) and `get_plane_residual_size` (5.11.38) |
| `src/av1_palette.cyr` | `av1_` (`av1_pal_*`) | palette: `palette_mode_info` (5.11.46) with `get_palette_cache`, `palette_tokens` (5.11.49) with `get_palette_color_context` (5.11.50), the 7.11.4 prediction; decode + plan-driven encode |
| `src/av1_txsize.cyr` | `av1_` | `read_tx_size` (5.11.15, the intra branch of 5.11.16) + inverse, its `tx_depth` context; Max_Tx_Size_Rect / Max_Tx_Depth / Split_Tx_Size / Tx_Size_Sqr tables |
| `src/av1_txtype.cyr` | `av1_` | `transform_type` (5.11.47), `get_tx_set` (5.11.48), `compute_tx_type` (5.11.40), intra and inter sets; decode + inverse |
| `src/av1_coeffs.cyr` | `av1_` | `coeffs()` (5.11.39) decode + exact-inverse encode; the txb_skip / dc_sign contexts (8.3.2) and the per-tile adaptive coefficient CDFs |
| `src/av1_residual.cyr` | `av1_` | `residual()` (5.11.34) with 64x64 chunking, `transform_block` (5.11.35: intra / CfL / palette prediction → coeffs → reconstruct), `get_tx_size` (5.11.37), `get_filter_type` (7.11.2.8); the Av1Tile record and its frame-addressed MI grids |
| `src/av1_partition.cyr` | `av1_` | `decode_partition` (5.11.4) / `decode_block` (5.11.5) at both superblock sizes, `intra_segment_id` (5.11.8), the per-block setup; hands inter-lane blocks to `av1_decode_block_inter`; paired encode walk |
| `src/av1_lr.cyr` | `av1_` | loop restoration (7.17): the frame process and 7.17.1 `loop_restore_block`, self-guided (7.17.2 / 7.17.3) and Wiener (7.17.4–7.17.6) filters; `read_lr` / `read_lr_unit` (5.11.57 / 5.11.58) + writers |
| `src/av1_tile.cyr` | `av1_` | `decode_tile` (5.11.2): context clears (6.10.2), the superblock loop (clear_cdef, read_lr, delta reset, decode_partition), the per-tile CDF / symbol-coder setup; intra-lane tile drivers, decode and encode |
| `src/av1_deblock.cyr` | `av1_` | deblocking (7.14): filter size / strength / limits with the delta-lf and segment levels, the sample filters, the edge loop, `av1_deblock` / `av1_deblock_pass` |
| `src/av1_cdef.cyr` | `av1_` | CDEF (7.15): direction search, `constrain`, tap filter, block process and frame driver, with the MI-grid coverage guard |
| `src/av1_superres.cyr` | `av1_` | superres upscaling (7.16): Upscale_Filter, the row filter, step / x0 geometry, per-plane frame upscale |
| `src/av1_grain.cyr` | `av1_` (`av1_grain_*`) | film grain synthesis (7.18.3), stripe by stripe onto the output copy |
| `src/av1_mc.cyr` | `av1_` | inter prediction kernels (7.11.3): Subpel_Filters, unscaled and scaled 8-tap MC, edge emulation, block warp and Warped_Filters, wedge / difference-weight / inter-intra / distance-weight masks, mask blend, OBMC masks, compound and intrabc prediction |
| `src/av1_mv.cyr` | `av1_` | MV prediction: `find_mv_stack` (7.10.2, temporal scan included), motion-field estimation (7.9) and MV storage (7.19), `has_overlappable_candidates` / `find_warp_samples` (7.10.3 / 7.10.4), warp estimation and `setupShear` (7.11.3.6–7.11.3.8); the MI-grid storage loops of 5.11.5 |
| `src/av1_intermode.cyr` | `av1_` | inter mode info: `read_skip_mode` (5.11.10), `inter_frame_mode_info` (5.11.18), `is_inter` (5.11.20), `inter_block_mode_info` (5.11.23), 5.11.25–5.11.32 (references, `assign_mv`, motion mode, inter-intra, compound type, `read_mv`); their 8.3.2 contexts and 9.4 CDFs; every read's inverse writer and the encoder's record setters |
| `src/av1_decode.cyr` | `av1_` | decode spine: `av1_decode_obus` (single-frame OBU walk, FRAME-OBU split 5.10), tile-group parse (5.11.1), header-end checks, Av1FrameDec (multi-tile, multi-group frames), the 7.4 filter pipeline (deblock → CDEF → superres → LR) |
| `src/av1_dpb.cyr` | `av1_` (`av1_dpb_*` / `av1_decoder_*`) | DPB pixel ring (7.20 / 7.21); the streaming decoder Av1Decoder (operating point, frame-size limit, memory bound, film-grain output); `av1_decode_stream` |
| `src/av1_lst.cyr` | `av1_` (`av1_lst_*` / `av1_tile_list_*`) | large scale tile (7.3, 5.12): `tile_list_obu` parse, `av1_decode_tile_list` against application-supplied anchors |
| `src/av1_intertile.cyr` | `av1_` | inter-lane tile decode + encode: `decode_block`'s inter branch, `compute_prediction` (5.11.33), OBMC (7.11.3.9 / 7.11.3.10), `read_var_tx_size` (5.11.17) and `transform_tree` (5.11.36), intrabc (5.11.7, `is_mv_valid` 6.10.25), the cross-frame CDF bundle (7.20 save / 7.21 load) |
| `src/av1_rd.cyr` | `av1_` (`av1_rd_*`) | rate and distortion: SSE in libaom's units, RDCOST, libaom's key and inter frame multipliers |
| `src/av1_enc_trellis.cyr` | `av1_` (`av1_etr_*`) | the trellis: libaom's `av1_optimize_txb` at good quality, each symbol costed by the estimator |
| `src/av1_enc_gm.cyr` | `av1_` (`av1_egm_*`) | global motion estimation: libaom's at good-quality speed 6 (pyramid, FAST-9 corners, DIS flow, RANSAC ROTZOOM, refinement) in IEEE doubles (ADR 0006) |
| `src/av1_rc.cyr` | `av1_` (`av1_rc_*`) | rate control, AV1's part: libaom's AOM_Q ladder, the step of each qindex and the model fitted to AV1's rate curves; the controller itself is `src/rc.cyr` (0.9.7) |
| `src/av1_enc_pal.cyr` | `av1_` (`av1_epal_*`) | palette colour search (libaom's k-means, colour counts, top colours, optimise, dedupe) and the screen-content detector |
| `src/av1_enc_ibc.cyr` | `av1_` (`av1_eibc_*`) | intra block copy vector search: the reference DV, an 8x8-window hash search, pattern searches in the above and left regions |
| `src/av1_enc.cyr` | `av1_` (`av1_enc_*` / `av1_encoder_*`) | the encoder: key and inter frames, each `AV1ENC_DECIDE_*` decision by RD through the decoder's own reconstruction (the deblocking levels by SSE, global motion by libaom's error-advantage test), the reference ring, key frames and scene cuts, the rate-control modes, the filters' symbol-log replay, IVF output |
| `src/av1_enc_lr.cyr` | `av1_` (`av1_enc_lr_*`) | loop restoration search: libaom's `av1_pick_filter_restoration` at speed 0 (self-guided, Wiener, switchable) through the decoder's own filters |
| `src/h264_nal.cyr` | `h264_` | the NAL unit header, read and traced; whole units composed for the byte stream; the family's error band (30-49) |
| `src/h264_ps.cyr` | `h264_` | SPS (7.3.2.1.1) and PPS (7.3.2.2) in full, every branch: the High fields with their scaling lists kept as coded, all three POC types, VUI with HRD (Annex E), the slice group map syntax, the High tail by `more_rbsp_data()`; faithful, not scoped (crop math, the 16384 cap) |
| `src/h264_slice.cyr` | `h264_` (`h264_ps_store_*` / `h264_sh_*`) | the parameter-set store (7.4.1.2.1) and `slice_header()` (7.3.3) in full: list modification, the weight table with its inferred weights, reference marking, every 7.4.3 range (0.9.0) |
| `src/h264_hdrw.cyr` | `h264_` (`h264_hdrw_*`, `h264_*_write`, `h264_*_same`) | the header writers (0.9.4): SPS with scaling lists, VUI and HRD, PPS with the High tail, slice headers of every type, each the inverse of its parser; each reads back what it wrote and refuses a record that would return as another (a PPS with slice groups is `DR_ERR_UNSUPPORTED`) |
| `src/h264_cavlc.cyr` | `h264_` (`h264_cavlc_*`) | CAVLC (9.2): `residual_block_cavlc()` with its refusals, and its writer (0.9.4: the same tables looked up by value, or the bits only measured), the me(v) `coded_block_pattern` map both ways; tables generated from the spec's text by `scripts/refs/h264_cavlc_ref.py --emit` (0.9.0 bite 2) |
| `src/h264_cabac.cyr` | `h264_` (`h264_cabac_*`) | CABAC (9.3): the context variables' initialisation (9.3.1.1), the arithmetic decoding engine (9.3.1.2, 9.3.3.2: DecodeDecision / Bypass / Terminate; renormalized in one step since 0.9.8), the binarizations whose contexts need no neighbour (an Intra mb_type, mb_qp_delta, intra_chroma_pred_mode, the Intra_4x4 mode pair, end_of_slice_flag) and `residual_block_cabac()`; tables generated from the spec by `scripts/refs/h264_cabac_ref.py`, checked against ffmpeg's (0.9.2 bite 1); 8x8 blocks (ctxBlockCat 5, Table 9-43) and transform_size_8x8_flag (0.9.3 bite 1) |
| `src/h264_mb.cyr` | `h264_` (`h264_pic_*` / `h264_mb_*` / `h264_mbc_*` / `h264_mv_*` / `h264_mot_*`) | `slice_data()` of I, P and B slices under CAVLC and CABAC (CABAC's ctxIdxInc from the neighbours, 9.3.3.1.1) and `macroblock_layer()` (I_NxN 4x4, Intra_16x16, I_PCM; P_Skip, the P_L0 partitions, P_8x8 / P_8x8ref0; B_Skip, B_Direct_16x16, the B partitions over L0 / L1 / Bi, B_8x8 with B_Direct_8x8): neighbours, nC, Intra4x4PredMode (with constrained intra prediction), QP; motion vectors (8.4.1) of both lists, direct prediction spatial and temporal (8.4.1.2) over the co-located picture's kept motion (`h264_pic_save_motion`); the picture's macroblock records and coefficient scratch (0.9.0 bite 2; P 0.9.1 bites 1 and 3; CABAC 0.9.2 bites 1 and 2; B parsed bite 3, their motion bite 4; transform_size_8x8_flag, Intra8x8PredMode and LumaLevel8x8 0.9.3 bite 1) |
| `src/h264_mbw.cyr` | `h264_` (`h264_mbw_*`) | the macroblock layer writer (0.9.4): `macroblock_layer()` of Intra macroblocks under CAVLC (I_NxN 4x4 and 8x8, Intra_16x16, I_PCM) from the parser's own record and coefficients; since 0.9.5 P macroblocks (every type of Table 7-13, the motion vector differences worked out from the record's vectors) and `mb_skip_run` around them |
| `src/h264_inter.cyr` | `h264_` (`h264_mc_*`) | inter sample prediction of a rectangle of one motion vector (8.4.2.2: quarter-sample luma, eighth-sample chroma, four samples at a time in 64-bit words) and the weighted combination of one or two (8.4.2.3: default, explicit, implicit) (0.9.3 bite 5; sample by sample in `h264_recon` before) |
| `src/h264_me.cyr` | `h264_` (`h264_me_*`) | motion estimation (0.9.5, the encode lane): a reference picture's four filtered planes (whole samples and the three kinds of half samples, past every edge), the window a vector may point into (A.3.1 k, l), the search (predictions, a hexagon, half and quarter sample rings) |
| `src/h264_recon.cyr` | `h264_` (`h264_recon_*` / `h264_rc_*`) | reconstruction of one macroblock: Intra_4x4 / Intra_8x8 / Intra_16x16 / chroma prediction (8.3, with constrained intra prediction), I_PCM, an Inter macroblock cut into the largest rectangles that predict alike, the inverse scans, QPC, the level scales of the scaling lists in force (Table 7-2's fall-back rules), the DC transforms, the residual scaling and the 4x4 and 8x8 transforms (8.5), Clip1 into the picture (0.9.0 bite 3; inter 0.9.1 bite 3; High 0.9.3 bite 2) |
| `src/h264_ftx.cyr` | `h264_` (`h264_ftx_*` / `h264_fq_*`) | the forward 4x4 transform, the DC transforms and the quantiser (0.9.4), derived from the decoder's scaling by `scripts/refs/h264_fwd_ref.py`; levels capped at +-2063 (A.2.1) |
| `src/h264_deblock.cyr` | `h264_` (`h264_deblock_*` / `h264_db_*`) | the deblocking filter of a picture (8.7): the edge loop with disable_deblocking_filter_idc 0 / 1 / 2, bS per segment (4 / 3 intra; 2 coefficients; 1 or 0 by the partitions' reference pictures and one or two motion vectors, P and B), the thresholds of Tables 8-16 / 8-17, the bS < 4 and bS 4 filters, the 8x8 transform's edges (0.9.0 bite 4; inter edges 0.9.1 bite 3; B edges 0.9.2 bite 4; 8x8 0.9.3 bite 2; bS once a segment, thresholds once an edge, bite 5) |
| `src/h264_dpb.cyr` | `h264_` (`h264_dpb_*`) | the decoded picture buffer: picture order count of all three types with mmco 5 (8.2.1); reference marking (8.2.5: sliding window, mmco 1-6, long-term, the gaps in frame_num and their "non-existing" frames); RefPicList0 of P slices and both lists of B slices (8.2.4); each reference picture's motion kept for direct prediction (`h264_dpb_motion`); C.4's output-order DPB (Max( 1, max_dec_frame_buffering ) buffers counting references, bumping, direct output, `no_output_of_prior_pics_flag`); cropped DrFrame views from a DrFramePool; after a stopped decode, only the pictures `max_num_reorder_frames` proves in place (the conformance driver's best effort aside) (0.9.0; references 0.9.1 bite 2; B lists 0.9.2 bite 3, kept motion bite 4) |
| `src/h264_dec.cyr` | `h264_` (`h264_decoder_*`) | the streaming decoder: NAL units in, pictures out (`h264_decoder_output`, `h264_decoder_flush`); the 0.9.x scope decided at activation, out-of-scope streams refused with a reason (`h264_decoder_refusal`); I, P and B slices under CAVLC and CABAC decoded, Constrained Baseline, Main and High, and each picture deblocked; picture assembly (a picture whole before the next, arbitrary slice order refused); memory bounded by two arenas and kept buffers (MEMORY there); `h264_decoder_reset`, `h264_decoder_set_frame_size_limit` (0.9.0; P 0.9.1; Main 0.9.2; High 0.9.3) |
| `src/h264_rate.cyr` | `h264_` (`h264_rate_*`, `h264_hrd_*`) | rate control, H.264's part (0.9.7): the QPs' steps, the model fitted to H.264's rate curves, and the level's limits on bits (A.3.1 c, d, i, j) as a leaky bucket |
| `src/h264_enc_p.cyr` | `h264_` (`h264_enc_p_*`) | the encoder's P macroblocks (0.9.5): P_Skip, 16x16, 16x8, 8x16 and 8x8 with its quarters cut, each partition's vector and reference searched, the type by rate and distortion, the Inter residual decided block by block, quarter by quarter, then as a whole; the level's limits on motion vectors |
| `src/h264_enc.cyr` | `h264_` (`h264_encoder_*` / `h264_enc_*`) | the encoder (0.9.4): pictures in, an Annex B access unit and the reconstruction out; Constrained Baseline, every picture IDR, or (0.9.5, H264ENC_DECIDE_P) P pictures between key frames; Intra_16x16, Intra_4x4, chroma modes and I_PCM by rate and distortion (H264ENC_DECIDE_*); memory bounded by an arena and a frame pool (ADR 0003) |
| `src/h265_nal.cyr` | `h265_` | the two-byte NAL unit header, the unit types, the family's error band (50-69) |
| `src/h265_ps.cyr` | `h265_` | VPS, SPS and PPS whole (0.10.0): profile_tier_level, scaling lists, short-term reference picture sets, VUI, HRD, range extensions; held to HM and ffmpeg over the 147 streams |
| `src/h265_slice.cyr` | `h265_` (`h265_ps_store_*` / `h265_act_*` / `h265_sh_*`) | the parameter-set store, the sets a picture is under with its tiles (6.5.1) and what is refused by name, `slice_segment_header()` (7.3.6) whole (0.10.0) |
| `src/h265_sei.cyr` | `h265_` (`h265_sei_*`) | the decoded picture hash message (D.3.20): MD5, CRC or checksum of each component (0.10.0) |
| `src/h265_hash.cyr` | `h265_` (`h265_hash_*`, `h265_md5_*`, `h265_crc_plane`, `h265_checksum_plane`) | those three of a decoded picture's planes, and whether it is the one a hash is of (0.10.5) |
| `src/h265_dpb.cyr` | `h265_` (`h265_dpb_*`) | the decoded picture buffer: as numbers (0.10.0) picture order count (8.3.1), the reference picture set and every mark (8.3.2), both reference picture lists (8.3.4), RASL and other pictures not decoded (8.1.3); since 0.10.2 the frames, pooled, and C.5.2's output order, cropped; the highest sub-layer decoded and its numbers (0.10.4) |
| `src/h265_cabac.cyr` | `h265_` (`h265_cabac_*`) | CABAC (0.10.1): the context variables, their initialisation, storage and synchronization (9.3.2), and the arithmetic decoder, which reads ahead 16 to 47 bits; `H265_TRACE_BINS` has every bin traced |
| `src/h265_residual.cyr` | `h265_` (`h265_residual*`) | residual_coding( ) (7.3.8.11; 0.10.1): a transform block's levels, as words of place and value, with sign data hiding |
| `src/h265_cu.cyr` | `h265_` (`h265_sd_*`) | slice_segment_data( ) (7.3.8; 0.10.1, P and B slices 0.10.3), a CTU at a time, with tiles, wavefronts and dependent segments: SAO, coding units with their modes, I_PCM and QpY, transform units, as records |
| `src/h265_mv.cyr` | `h265_` (`h265_mv_*`) | motion vectors and reference indices (8.5.3.2; 0.10.3): merge mode, vector prediction, the collocated picture, and the motion a picture keeps for the units, the filter and the pictures behind it |
| `src/h265_itx.cyr` | `h265_` (`h265_residual_add`, `h265_idct`, `h265_scaling_*`) | scaling factors (7.4.5), scaling and the inverse transforms of 4 to 32, the DST, transform skip and lossless blocks, added to the prediction (8.6.2 to 8.6.4, 8.6.7; 0.10.2) |
| `src/h265_intra.cyr` | `h265_` (`h265_intra_*`) | intra sample prediction (8.4.4.2; 0.10.2): the neighbours with what is missing put in, their two filters, planar, DC and the 33 angles |
| `src/h265_inter.cyr` | `h265_` (`h265_mc_*`) | inter sample prediction (8.5.3.3; 0.10.3): 8 taps for luma, 4 for chroma, four samples at a time, rounding, averages and weights |
| `src/h265_recon.cyr` | `h265_` (`h265_recon_*`) | a CTU's records made samples (8.4.4.1; 0.10.2, inter units 0.10.3): who is available, the chroma QPs, I_PCM, prediction and transform units; and what the filters want to know of it: bS 0 to 2, QpY, what is left alone, each slice's settings |
| `src/h265_deblock.cyr` | `h265_` (`h265_db_*`, `h265_deblock`) | the deblocking filter of a whole picture (8.7.2; 0.10.2): luma's strong and weak filters, chroma's, over the borders of slices and tiles as they say |
| `src/h265_sao.cyr` | `h265_` (`h265_sao*`) | the sample adaptive offset (8.7.3; 0.10.2), a row of CTBs at a time out of a copy of it: bands, and edges with the neighbours that do not count |
| `src/h265_dec.cyr` | `h265_` (`h265_decoder_*`) | the streaming decoder (0.10.2): NAL units or a byte stream in, pictures out in output order, of all temporal sub-layers or the lower ones a caller asks for (0.10.4); what it refuses and why |
| `src/vpx_bool.cyr` | `vbool_` | the boolean coder VP8 and VP9 share (RFC 6386 7.3, VP9 9.2), decoder and encoder; the decoder reads ahead up to 6 bytes (0.11.0), its end of buffer at VP9 9.2's BoolMaxBits; several bools at once, a tree's value, a large token (0.11.4); `VBOOL_TRACE` has every bool traced |
| `src/vp8.cyr` | `vp8_` | the frame tag and a key frame's start (9.1): parsed, built, written |
| `src/vp8_prob.cyr` | `vp8_` (`VP8P_*`, `VP8T_*`) | the RFC's tables (0.11.0), written by `scripts/refs/vp8_ref.py` out of its text, and the probabilities a stream carries from frame to frame |
| `src/vp8_hdr.cyr` | `vp8_` (`Vp8State`) | the frame header (9.2 to 9.11, 19.2; 0.11.0): segments, the filter's deltas, quantizer indices, what is refreshed and copied, the probabilities; and what of it lasts |
| `src/vp8_mode.cyr` | `vp8_` (`Vp8Mb`) | a macroblock's segment, prediction modes, reference and vectors (8, 11, 16, 17; 0.11.0) |
| `src/vp8_token.cyr` | `vp8_` | the coefficients (13; 0.11.0), dequantized (14.1) as they are read |
| `src/vp8_recon.cyr` | `vp8_` | the transforms (14), intra prediction (12), inter prediction by six taps or two (18; 0.11.0), all four samples at a time (0.11.4) |
| `src/vp8_loop.cyr` | `vp8_` | the loop filter (15; 0.11.0), simple and normal, over a whole picture, four places of an edge at a time (0.11.4) |
| `src/vp8_dec.cyr` | `vp8_` (`vp8_decoder_*`) | the streaming decoder (0.11.0): a frame's bytes in, its picture out; golden and altref pictures, memory bounded by a frame pool |
| `src/vp8_write.cyr` | `vp8_` (`Vp8Put`, `Vp8Whole`) | what the decoder reads, written (0.11.5): a frame's header, its macroblocks' modes and vectors, its tokens; the same walk weighs them, counts them by their probabilities, or writes them |
| `src/vp8_ftx.cyr` | `vp8_` (`Vp8Quant`) | the forward transforms, derived from the RFC's inverse ones (`scripts/refs/vp8_fwd_ref.py`), and the quantizer (0.11.5) |
| `src/vp8_me.cyr` | `vp8_` (`Vp8Me`) | motion search (0.11.5): whole samples by differences, then halves and quarters by the transformed differences of what a decoder predicts |
| `src/vp8_rate.cyr` | `vp8_` (`vp8_rate_*`) | what is VP8's of the rate controller (0.11.8): the steps of its indices, and the model of its encoder's rate curves |
| `src/vp8_enc.cyr` | `vp8_` (`vp8_encoder_*`) | the encoder (0.11.5): a picture in, a frame out; the macroblocks of a key frame, what tokens cost, the probabilities worth sending, the filter's level |
| `src/vp8_enc_p.cyr` | `vp8_` | a macroblock of an inter frame (0.11.5): by one vector or several, from up to three pictures, or an intra one; skipped or not |
| `src/vp9.cyr` | `vp9_` | the front of the uncompressed header (6.2 to 6.2.4): what a frame says of the stream without the one before it |
| `src/vp9_tab.cyr` | `vp9_` (`VP9T_*`) | the standard's tables (0.11.1), written by `scripts/refs/vp9_ref.py` out of its text; the scans with each place's neighbours and band |
| `src/vp9_prob.cyr` | `vp9_` (`VP9P_*`, `VP9C_*`) | the probabilities of a frame, how often each value was read, and the adaptation of the one by the other (8.3, 8.4; 0.11.1) |
| `src/vp9_hdr.cyr` | `vp9_` (`Vp9State`) | a chunk's frames (Annex B), both headers (6.2, 6.3), and what of them lasts from frame to frame (0.11.1) |
| `src/vp9_mv.cyr` | `vp9_` (`Vp9Mi`, `Vp9Tile`) | what is kept of a block and of the tile that is read; motion vector candidates and vectors (6.5, 6.4.19; 0.11.1) |
| `src/vp9_mode.cyr` | `vp9_` | what a block says before its coefficients, with the contexts of its neighbours (6.4.5 to 6.4.17, 9.3.2; 0.11.1) |
| `src/vp9_token.cyr` | `vp9_` | the coefficients of a transform (6.4.24 to 6.4.26; 0.11.1), with their factors (8.6.1) as they are read |
| `src/vp9_itx.cyr` | `vp9_` (`VP9X_*`) | the inverse transforms (8.7; 0.11.2): cosine of 4 to 32, sine of 4 to 16, Walsh-Hadamard, onto the picture |
| `src/vp9_intra.cyr` | `vp9_` (`VP9I_*`) | intra prediction (8.5.1; 0.11.2): ten modes, and what stands for samples that are not there |
| `src/vp9_inter.cyr` | `vp9_` (`VP9IP_*`, `VP9RF_*`) | inter prediction (8.5.2; 0.11.3): where a vector points, four filters of 8 taps, references of another size, the mean of two |
| `src/vp9_recon.cyr` | `vp9_` | a block: an inter one predicted, then transform by transform an intra one predicted, the coefficients read, their residue added (6.4.21, 8.6.2; 0.11.2) |
| `src/vp9_loop.cyr` | `vp9_` | the loop filter over a whole picture (8.8; 0.11.2), four places of an edge at a time, and what it asks of a block, once for each (0.11.4) |
| `src/vp9_dec.cyr` | `vp9_` (`vp9_decoder_*`) | the streaming decoder (0.11.3): a chunk in, its picture out; and under it a frame decoded: memory, tiles, partitions, blocks (6.1, 6.4; 0.11.1), its picture and which slot holds which (0.11.2) |
| `src/vp9_write.cyr` | `vp9_` (`Vp9Put`, `Vp9Whole`) | what the decoder reads, written (0.11.6): both headers, tiles, partitions, blocks and tokens of a frame; the same walk weighs them and counts them as the decoder does |
| `src/vp9_ftx.cyr` | `vp9_` (`Vp9Quant`) | the forward transforms, derived from the standard's inverse ones (`scripts/refs/vp9_fwd_ref.py`), the quantizer, and whether a decoder has room for what comes of it (`vp9_fits`; 0.11.6) |
| `src/vp9_me.cyr` | `vp9_` (`Vp9Me`, `Vp9MvCost`) | motion estimation (0.11.7): the vector of a luma block into another picture, whole samples by plain differences, parts by transformed ones, and what a vector costs |
| `src/vp9_rate.cyr` | `vp9_` (`vp9_rate_*`) | what is VP9's of the rate controller (0.11.8): the steps of its indices, and the model of its encoder's rate curves |
| `src/vp9_enc.cyr` | `vp9_` (`vp9_encoder_*`) | the encoder (0.11.6): a picture in, a frame out; how a superblock is divided, transform sizes and modes, what tokens cost, the probabilities worth sending, the filter's level |
| `src/vp9_enc_p.cyr` | `vp9_` (`vp9_encoder_*`'s inter frames) | the blocks of an inter frame (0.11.7): which picture and which vector, the filter, the residue or none, or an intra block; which pictures are kept to refer to |
| `src/vp9_look.cyr` | `vp9_` (`vp9_encoder_set_lookahead`, `vp9_encoder_held`) | the encoder's lookahead (0.11.8): the pictures it holds back, in groups, and whether the last of a group is coded ahead of its turn |

`src/main.cyr` is the include wiring point (no code): it includes these 122 modules in this order, mirroring
`cyrius.cyml [lib].modules`.

## Gates

- `make test-core`, `-av1`, `-h264`, `-h265`, `-vp8`, `-vp9` (0.10.0) — one codec's suites and fuzz harnesses, side by side
  (`scripts/test-codec.py`; `TEST_JOBS`); CI's jobs. `make test` and `make fuzz` are all the suites and all the harnesses.
- `make conformance-vp8` (0.11.0) — VP8's gate: the 62 streams libvpx's own suite decodes (`tests/vp8/vectors.tsv`, cached in
  the gitignored `build/vpx-vectors/`), each picture to its published MD5, in memory full of garbage too (`decode`); every
  bool of every partition with its probability, every frame, shown or not, and each reference picture against a traced libvpx
  (`bools`; `scripts/refs/vpx_ref.py` builds it in `ref/`); 2,000 streams drawn by a port of the RFC's text, for what the 62
  do not have, bools and pictures held to the port, libvpx and ffmpeg (`random`: `scripts/refs/vp8_ref.py`, `vp8_pic_ref.py`);
  840 damaged ones, of which the port says what is to be refused (`damaged`); 12 of up to 16,383 samples a side (`large`); the
  tables against the RFC's text (`tables`). Since 0.11.4 also the 5 streams libvpx is tested to refuse without harm
  (`tests/vp8/invalid.tsv`; `invalid`), 12 files of several streams one behind the other (`joined`), and 92 clips that libvpx's
  encoder makes there, judged by the port, libvpx and ffmpeg (`vpxenc`). Since 0.11.5 the 62 and 500 drawn streams read and
  written again (`rewrite`), and 499 clips through drishti's encoder, judged by libvpx, ffmpeg and drishti's decoder, each
  header held to what was asked for, the small ones choice by choice by a second encoder in Python (`enc`). Since 0.11.8 its rate
  control, by a second controller (`rate`), and its bits beside two passes of vpxenc's (`bd`); since 0.11.9 every kind of size,
  any two settings together and settings that change in mid-stream (`matrix`). Some five minutes.
- `make conformance-vp9` (0.11.1) — VP9's gate: each of the 314 streams libvpx's own suite decodes
  (`tests/vp9/vectors.tsv`, cached as VP8's are), every header field, bool, coefficient, block, segment map and saved
  probability held to a traced libvpx, and every picture, shown or not (0.11.2, 0.11.3), those that a player gets to their
  published MD5 too, in memory full of garbage as well (`bools`); 2,000 streams drawn by a port of the
  standard's text for what the 314 do not have, held to the port and libvpx (`random`: `scripts/refs/vp9_ref.py`,
  `vp9_pic_ref.py`); 18 with frames of up to 65,536 samples a side (`large`); 800 damaged ones, of which the port says what
  is to be refused, and libvpx with it but where it is known to be laxer (`damaged`); the tables against the text (`tables`).
  Since 0.11.4 also 28 streams that libvpx is tested to refuse without harm (`tests/vp9/invalid.tsv`; `invalid`), 20 files of
  several streams of other sizes, depths and formats one behind the other (`joined`), and 133 clips that libvpx's encoder
  makes there, in every profile and with each of its tools (`vpxenc`). Since 0.11.6 the 306 streams of 8 bits and 643 drawn ones
  read and written again (`rewrite`), and 576 clips through drishti's encoder, judged by libvpx, ffmpeg and drishti's
  decoder, each header held to what was asked for, the small ones choice by choice by a second encoder in Python (`enc`); and
  `rate`, `bd` and `matrix` as VP8's. Some twenty minutes.
- `make bench-vpx` (0.11.4) — VP8's and VP9's decoders over all of libvpx's streams against libvpx without SIMD, and ffmpeg; red
  when either takes more than 1.5 times libvpx's CPU time over its streams together (`scripts/vpx-bench.py`).
- `make conformance-h265` (0.10.0) — the H.265 arc's gate: the 147 streams of the JCT-VC folder HEVC_v1
  (`tests/h265/hevc_v1.tsv`, cached in the gitignored `build/h265-vectors/`), every parameter set, slice segment header
  and picture hash element by element against HM's trace (`hm`) and ffmpeg's (`ff`); every order count, reference mark
  and list against `scripts/refs/h265_refs_ref.py`, and that against HM's log (`refs`); the data of every slice, their
  bins with the ranges and what they come to with every vector, against HM's by a sum a segment (`data`, 0.10.1; P and B
  slices 0.10.3), and those of 400 random streams of I slices (`random`: `scripts/refs/h265_data_ref.py` writes them);
  every picture as constructed, deblocked and offset against HM's (`pictures`, 0.10.2), and 400 random ones against HM's and
  `scripts/refs/h265_pic_ref.py`'s (`drawn`); every stream through the streaming decoder, to its published MD5 (`decode`),
  and 400 random ones in another order than they are shown in, to HM's file (`order`); 400 random streams of P and B
  slices in all of these, against HM and `scripts/refs/h265_inter_ref.py` (`moves`, 0.10.3); 20 streams up to each temporal sub-layer
  below their highest, to HM's file for the same choice (`layers`, 0.10.4); 165 clips encoded by x265 on the spot, to what
  most of HM, ffmpeg, libde265 and x265's own reconstruction make of them (`x265`, 0.10.4); 1,020 damaged streams beside HM,
  ffmpeg and libde265 (`damaged`, 0.10.5); and the 170 streams of the later versions (`tests/h265/beyond.tsv`),
  refused by the name ffmpeg's reading gives or read and decoded like the others (`scope`). It builds the driver twice,
  once with `-D H265_TRACE_BINS`: the values are those of the build without. About five minutes on 16 threads, once HM's
  readings are kept in `build/h265-hm/`. `H265_CONF_ONLY`, `_SECTIONS`, `_JOBS`. Exit 0 / 1 / 2.
- `make conformance-h264` (0.9.0) — the H.264 arc's gate: the JVT vectors (`tests/h264/jvt.tsv`, cached in the
  gitignored `build/h264-vectors/`, fetched and sha256-checked by the script) against their own syntax traces,
  ffmpeg's header trace and the JM reference YUV under a ratchet expectation per vector, and x264 / openh264
  encodes against ffmpeg + openh264. Exit 0 / 1 / 2. About 9 minutes on 16 threads (bite 2's slice-data
  comparison reads JM's largest traces). At 0.9.0 bite 4: 528 / 0 / 0 (9.5 minutes). Since 0.9.1 a `refs` section
  holds every progressive vector's reference marking, gap frames and list 0 to `scripts/refs/h264_refs_ref.py` and
  the port to ffmpeg's `-debug mmco`; a case whose drishti trace is empty is REGRESSED unless the port also finds no
  frame to judge. Sections and vectors: `H264_CONF_SECTIONS`, `H264_CONF_ONLY` (a regex). Since 0.9.2 B cases are
  judged by ffmpeg with one thread and GStreamer's Vulkan decoder (`judge:vulkan`; skipped where it is missing).
  The driver's trace mode holds the whole trace in memory: `MV1_BRCM_D` peaks at 3.6 GB (a 1.5 GB trace; 30 MB in
  decode mode), so `H264_CONF_JOBS` at the CPU count can exhaust a small host (the 0.9.2 cut's review).
  Since 0.9.4 two sections hold the encode lane: `rewrite` (every vector's headers and CAVLC I slices, and since 0.9.5
  its CAVLC P slices, parsed and written back, its totals pinned) and `enc` (drishti's streams through ffmpeg, openh264
  and drishti, and the rules no decoder complains of: three of Baseline's, and since 0.9.5 the level's limits on motion
  vectors, each worked out again from the stream). Since 0.9.5 `bd` holds its compression: eleven BD-rates against
  openh264's `h264enc`, measured by the gate (`scripts/h264-bd.py`'s functions) and pinned; openh264 2.7.0's, so a new
  openh264 that moves them all is the first thing to rule out.
  Since 0.9.7 `rate` holds 18 streams coded with a target (every QP to a second controller's, the same bytes at the same
  QPs without one, the target, the level's limits on bits by Annex C's times) and `matrix` 96 geometries, each with
  settings of its own. At 0.9.8: 1263 cases with the memory section whole.
- `make build` — the smoke codes and decodes AV1, H.264, and VP8 and VP9 (0.11.10) through `dist/drishti.cyr`, decodes
  two pictures each of others' H.265 (0.10.7), VP8 (0.11.0) and VP9 (0.11.3), and takes a number through the bool coder
  VP8 and VP9 share, exit 0; a dropped `#inline` fails it (0.9.8)
- `make tools-test` (0.9.8) — the scripts that judge drishti, each given the faults it is there to catch
- `make test` — per-suite counts are NOT duplicated here; the current totals live in the newest version entry above, which is refreshed every cut (run `make test` for the current
  per-suite breakdown — the biggest suites are av1_intermode ~4,255, av1_recon ~4,209,
  av1_coeffs ~3,851, av1_coeffcdf ~3,450, av1_mv ~2,157, av1_mc_driver ~703, av1_intertile
  ~660; an exact per-suite list is deliberately not pinned here since it moves every bite)
- `make fuzz` — **7,546 assertions** over nineteen harnesses (the container/VLC layer, the AV1 decode path, mutated
  real streams of AV1, H.264, H.265, VP8 and VP9, AV1's header writers, all four encoders, the H.264 / H.265 / VP8 / VP9 parsers,
  H.265's slice data and its streaming decoder), no crash/hang, all exits known codes. (The figures up to 0.10.1's 7,485
  counted a line of each harness's runner as well.)
- `make bench` — bitreader/VLC numbers in CHANGELOG
- `make bench-codecs` — drishti against dav1d, aomdec, aomenc and rav1e: speed and compression
  ([`docs/benchmarks.md`](../benchmarks.md), 0.8.12)
- `make fmt-check` — exit 0; `make lint` — exit 0, clean for **every** module (all 227
  targets — `src/*.cyr`, `programs/*.cyr`, `tests/*.tcyr`, `tests/*.fcyr`, `tests/*.bcyr`, `tests/*/*.cyr` — report 0 untracked
  deferrals + 0 warnings, and each parses: lint fails on lint's own exit status since 0.8.12), not just the AV1
  ones. No tracked lint deferrals are outstanding and no line of a lint target exceeds 120 chars. (An earlier note here named three "pre-existing deferrals" at
  `h264_ps.cyr:59` / `vpx_bool.cyr:104` / `tests/av1_frame.tcyr:55` — none is a deferral or a
  length violation. The note was wrong; removed by the 0.7.79 doc-claim audit.)
- `cyrius distlib` — `dist/drishti.cyr` verified compile-clean via a
  consumer-style build; `make dist-check` (0.8.12) runs `cyrius distlib --check`, which refused the stale copy
  committed with 0.8.11's bite 5, and `programs/smoke.cyr` compiles and runs the bundle itself
- `make dup-check` (0.8.12, also run by `make lint`) — `scripts/dup-check.sh`: no function, enum member or global (0.9.8) is
  defined twice in `src/` (cyrius keeps the last definition with only a warning), and no function is there that nothing
  in the repository names (0.10.7); and `scripts/heads-check.py` (0.11.10): the heads of the shared modules and of VP8's and
  VP9's name the modules that they take from
- **adversarial spec reviews** — field-by-field cross-checks against the
  AV1 spec markdown: the frame-header parser (12 slices → 1 confirmed
  critical, the tile-count overflow, fixed + regressed), the symbol
  coder (5 slices → clean), the inverse transform (5 slices → clean), and
  intra prediction (non-directional 4 slices + directional 4 slices +
  filter-intra 4 slices + chroma-from-luma 5 slices incl. a libaom/dav1d
  multi-source cross-check → all clean), and dequantization (5 slices:
  per-value Dc/Ac table diffs + 7.12.2 logic + libaom cross-check → all
  clean; one refuted robustness note prompted a proactive depth-clamp
  backstop), and the reconstruct glue (5 slices: dequant step + dqDenom/
  flip/add + integration/safety + libaom multi-source + independent
  known-answer recompute → all clean, no defects), and the coefficient
  scan orders (4 slices: per-value default/mrow/mcol table diffs +
  get_scan selection + libaom cross-check → all clean), and the
  coefficient level contexts (4 slices: coeff_base/coeff_br logic +
  Coeff_Base_Ctx_Offset diff + libaom txb_common cross-check +
  known-answer recompute → all clean), and the default coefficient CDFs
  (7 slices across two cuts: per-family table diffs of all 15,996 values +
  accessor arithmetic + format/libaom token_cdfs cross-check → all clean),
  and the coeffs() reading loop (4 slices: decode conformance + encode
  symmetry + per-symbol CDF/context selection + libaom decodetxb
  cross-check → 3 clean + 1 real finding, an unbounded golomb loop, fixed),
  and the adaptive coeff-CDF context (3 slices: copy/accessor offsets +
  refactor + adaptation lockstep + libaom → all clean), and the default
  non-coeff CDFs (3 slices: per-table diff of all 19 tables + accessor
  offsets + libaom entropymode cross-check → all clean), and the intra
  mode-info reads (5 slices: syntax/read-order fidelity + CDF-selection
  contexts + per-value block-table diff + encode/decode inversion +
  hostile-input safety, each cross-checked against the spec markdown → all
  clean, no findings), and the intra tx-size read (4 slices: read_tx_size
  fidelity + tx_depth ctx/cdf-family dispatch + per-value table diff +
  hostile-input safety → all clean, no findings), and the transform-type
  seam (5 slices: transform_type fidelity + compute_tx_type/get_tx_set +
  per-value table diff + the coeffs splice/Tx_Size_Sqr move + hostile-input
  safety → all clean, no findings), and the residual driver (5 slices:
  transform_block orchestration + residual loop/get_tx_size + BlockDecoded/
  availability + coordinate/subsampling math + hostile-input safety → all
  clean, no findings), and the partition tree (5 slices: decode_partition
  dispatch + decode_block orchestration + partition symbol/ctx + tables/grids
  + encode-symmetry/safety → 4 clean + 1 real finding, an unclamped MI-grid
  write that was OOB for an edge block on a non-64-aligned frame, fixed +
  regression-tested), and the tile/frame loop (4 slices: decode_tile SB loop
  + CDF/symbol/qbucket wiring + clear-context + encode-symmetry/safety → all
  clean, no findings), and get_filter_type (2 slices: derivation incl. the
  chroma subsampling neighbour-position math + wiring/safety → all clean), and
  the deblock kernels (2 slices: filter fidelity + strength/safety → the review
  independently flagged the narrow-filter arithmetic-shift bug, already fixed
  proactively, verifier confirmed the fix → no surviving findings), and the
  deblock edge loop + driver (2 slices: edge-loop/driver fidelity +
  LoopfilterTxSizes write/hostile-frame safety → all clean, no findings), and
  the MC driver (`av1_mc_pred_block`, 5 slices, each finding adversarially
  verified: geometry reduction of 7.11.3.3 + gather/emu_edge composition +
  filter-set/rounding equivalence + hostile-input safety + tests/spec-literal-
  reference/dav1d cross-derivation → 3 confirmed defects, ALL FIXED this cut —
  a **critical** i64-overflow bypass of the block-inside-plane guard reaching
  the unchecked write-back (OOB write), a **major** scaled-chroma-ref acceptance
  emitting wrong pixels, and a **minor** per-call arena alloc in the put_8tap
  H+V path; plus 2 refuted test-coverage suggestions), and the DPB / ref-frame
  buffer (`av1_dpb.cyr`, 5 slices, each finding adversarially verified: reference
  frame update 7.20 + loading 7.21 + the inter-hook/multi-frame walk + hostile-input
  safety + tests/dav1d-libaom cross-derivation → **NO findings** — reviewers
  confirmed the aliasing pixel store is behaviorally identical to the spec's
  per-slot copy since every decode yields a fresh never-mutated frame, the
  load→update→output ordering matches decode-frame-wrapup, and the unit tests pin
  the bit-to-slot / frame_to_show / refFrame-LAST mappings with distinct frames),
  and the MV-prediction foundation (`av1_mv.cyr`, 4 slices, each finding
  adversarially verified: setup_global_mv guards+translation / rotzoom-affine
  projection+i64-overflow / lower_mv_precision+composition / tests+libaom-dav1d
  cross-check → **NO findings** — reviewers hand-recomputed the affine projections
  from the spec pseudocode and confirmed the matrix indices, the arithmetic-vs-logical
  shift kinds, the Round2Signed rounding, and the overflow bounds (~2^41 « 2^63);
  the 2 refuted coverage suggestions were folded into the suite), and the MV
  candidate stack (`av1_mv.cyr`, 4 slices, each finding adversarially verified:
  search-stack add 7.10.2.8/9 / sorting+swap 7.10.2.11 / has_newmv+lower_mv_comp
  refactor+record-layout / tests+libaom-dav1d cross-check → **NO findings** —
  reviewers hand-traced the bubble sort for stability, verified the RefStackMv
  flattening idx*4+list*2+comp never OOBs, and confirmed the lower_mv_comp refactor
  reproduces 7.10.2.10 component-for-component; the 2 refuted coverage suggestions —
  a compound sort + a dedup-after-lowering case — were folded into the suite), and
  the spatial neighbour scans (`av1_mv.cyr`, 4 slices, each finding adversarially
  verified: scan_row/col geometry+parity+len-step / scan_point+add_ref+search-stack
  selection / record-layout+OOB+hang safety / tests+libaom-dav1d cross-check → **NO
  findings** — reviewers hand-traced the deltaRow/deltaCol parity math, proved the
  is_inside gate before every grid read prevents OOB and that len≥1 prevents an
  infinite loop, and confirmed the single-dispatch checks RefFrame[0] against BOTH
  neighbour lists; the 4 refuted coverage suggestions were folded in — 3 parity/
  compound cases + the tile⊆grid OOB invariant documented at av1_mvctx_set_tile),
  and the find_mv_stack driver (`av1_mv.cyr`, 5 slices, each finding adversarially
  verified: driver orchestration+FoundMatch-sequence / extra_search+add_extra /
  context+clamp / record-layout+OOB+hang safety / tests+libaom-dav1d cross-check →
  **NO findings** — reviewers traced the exact scan/FoundMatch ordered sequence,
  verified the extended-context offsets never overlap or OOB, and confirmed the
  sign-bias negation + the global-fill-not-counted rule + the clamp arithmetic
  against the spec; the 4 refuted coverage suggestions — z=2 DrlCtx, sign-bias,
  negative clamp, distinct-append — were folded into the suite), and the MV
  component decode (`av1_intermode.cyr`, 4 slices, each finding adversarially
  verified: CDF tables+layout / decode fidelity 5.11.32 / encoder-inverse /
  tests+libaom-dav1d cross-check+safety → **NO findings** — reviewers
  per-value-diffed all nine MV CDF families against §10, proved the 286-entry
  blob layout tiles [0,286) with no overlap or OOB, and checked the decode against
  the 5.11.32 magnitude formula INDEPENDENTLY of the self-round-trip; the 1 refuted
  finding — a latent encoder OOB for the unreachable |diff|≥16385 — was hardened
  with a defensive mv_class clamp), and the single-prediction inter mode reads
  (`av1_intermode.cyr`, 4 slices, each finding adversarially verified: read_inter_mode
  +CDFs / read_drl_idx / assign_mv+safety / tests+libaom-dav1d cross-check → **NO
  findings** — because a self-round-trip cannot catch a SHARED encode/decode bug,
  reviewers per-value-diffed the New_Mv/Zero_Mv/Ref_Mv/Drl_Mode CDFs vs §10, verified
  the 5.11.32 decode independently, hand-traced the DRL encoder-inverse pairs, and
  confirmed assign_mv's pos never OOBs given RefMvIdx<NumMvFound + the find_mv_stack
  slot padding), and the single-prediction reference-selection reads (`av1_intermode.cyr`,
  3 slices, each finding adversarially verified: CDF tables+layout / single_ref
  tree+encoder-inverse / is_inter+safety+tests+libaom-dav1d → **NO findings** —
  reviewers per-value-diffed all 22 Is_Inter/Single_Ref CDFs vs §10, verified the
  p1..p6→RefFrame tree against the spec, and confirmed the §9 CDF-index mapping
  (p1→j0 … p6→j5) INDEPENDENTLY of the self-round-trip), and the compound reference
  path (`av1_intermode.cyr`, 3 slices, each finding adversarially verified: CDF
  tables+grown-layout / decode tree / encoder-inverse+comp_mode+tests+libaom-dav1d →
  **NO findings** — reviewers byte-for-byte diffed all five compound CDF families vs
  §10, confirmed the 66→168 blob tiles with no overlap/OOB, verified the decode tree
  for every leaf, and hand-traced the encoder's unidir/bidir classification + its
  inverse for all 16 pairs — INDEPENDENTLY of the self-round-trip), and the compound
  mode path (`av1_intermode.cyr`, 4 slices, each finding adversarially verified:
  compound_mode CDF+ctx / get_mode / assign_mv+drl / tests+libaom-dav1d → **NO
  findings** — reviewers byte-for-byte diffed the Compound_Mode CDF vs §10, built the
  full get_mode truth table from the spec (asymmetric modes not list-swapped,
  cross-checked vs libaom's compound_ref0/ref1_mode LUTs), confirmed assign_mv's
  per-list predictors + read order, and proved the two DRL branches are mutually
  exclusive across all 12 modes — INDEPENDENTLY of the self-round-trip), and the
  interp filter + motion mode reads (`av1_intermode.cyr` 0.7.71, 3 slices, each
  finding adversarially verified: blob layout + accessor arithmetic / read semantics
  vs spec / test adequacy → **3 findings, ALL refuted, 0 confirmed** — a refute-agent
  independently re-diffed all 54 new CDF rows vs §10 + libaom's
  default_switchable_interp/motion_mode/obmc_cdf, exact match, and confirmed the
  341-slot layout has no overlap/OOB for any ctx/MiSize + the 3/2/3 alphabets +
  AV1_MM_* ordering; the refuted "self-round-trip is value-blind" coverage note was
  folded in anyway as an exhaustive per-row §10 diff over all three tables), and the
  inter-intra reads (`av1_intermode.cyr` 0.7.72, 3 slices, each finding adversarially
  verified: blob layout + accessor arithmetic / read semantics vs spec / values-vs-§10
  + test adequacy → **4 findings, ALL refuted, 0 confirmed** — a refute-agent
  independently re-diffed all four §10 tables against the new av1_iicdf blob (exact
  match) + confirmed the 464-slot tiling has no overlap/OOB for any valid ctx/MiSize;
  the ctx=Size_Group-1 "negative offset for size-group-0 blocks" concern was refuted as
  a spec-mandated caller-gated precondition — interintra is only read for
  BLOCK_8X8..BLOCK_32X32 (all Size_Group≥1), matching the file's caller-trusted leaf
  convention, and a clamp would DEVIATE from the spec formula; a refuted Wedge_Inter_Intra
  coverage note was folded in anyway as an all-22-row check), the MI-grid population
  (`av1_mv.cyr` 0.7.74, 4 slices, each finding adversarially verified: spec fidelity /
  bounds safety / producer-consumer contract / test adequacy → **6 findings, ALL refuted,
  0 confirmed** — but the tests slice's two refuted findings were FACTUALLY right and
  closed real verification gaps: av1_mi_store_mode's footprint was unverified, and
  isCompound was never exercised at the real single-ref NONE=-1. Both tests added and
  PROVEN to bite by re-running the mutations with them disabled: 0 failures before, 10
  and 2 after. A third refuted finding caught STALE MUTATION COUNTS in the draft docs,
  re-measured), and the read_motion_mode gating driver + is_scaled
  (0.7.80, 4 slices in isolated worktrees with the uncommitted bite copied in +
  sawCode tripwires all green, every finding verified by two refute agents that
  REPRODUCE in their own worktree: 5.11.27 gate fidelity line-by-line / is_scaled vs
  spec + libaom scale.c cross-derivation incl. a hand recompute of the 32767/32768
  rounding edge / encoder-inverse + desync + the duplicate-name grep / test adequacy
  with NEW reviewer-invented mutants → **6 findings, 5 CONFIRMED, all fixed in-cut**:
  (1) note — dist/ was stale mid-review (regenerated as part of the release flow,
  re-verified); (2) MAJOR — the global gate's y_mode RESTRICTION was untested: an
  `if (1)` mutant for the GLOBALMV-family check survived the whole suite because
  every beyond-TRANSLATION fixture used a GLOBALMV-family mode; closed with
  NEWMV + ROTZOOM/AFFINE warp-branch cases (kills: 4); (3) MAJOR — the hostile
  guards were tested one value per side only, so three off-by-one mutants survived
  TOGETHER (`>=` ALTREF rejecting the last valid ref / a weakened mi_size guard
  accepting 22 and negatives / is_scaled `>= 7` misreporting the last valid slot);
  closed with boundary cases at ALTREF / MiSize 21 / 22 / -1 / slot 7 (kills:
  3/1/1); (4) minor — the divide-by-zero backstop had zero coverage, its deletion
  survived; closed with fw=0 / fht=0 cases (the mutant now CRASHES the suite,
  SIGFPE); (5) note — a stale mm_rt comment describing the retired MiSize-21
  marker, fixed. The 1 REFUTED finding died to the best kind of evidence: a refute
  agent fetched the spec's own YMode table (07.bitstream.semantics.md,
  NEARESTMV=14..NEW_NEWMV=25) proving the ref port's numbering is the spec's, not
  an implementation copy. THE LESSON (0.7.74's, sharpened): re-running the author's
  own mutation list proves nothing new — these reviewers invented mutants the
  author had not; "each gate driven both ways" is NOT "each CONDITION of each gate
  driven both ways", and guards need pinning at BOTH boundary values, not one
  hostile value per side), and read_compound_type
  (`av1_intermode.cyr` 0.7.73, 4 slices, each finding adversarially verified: driver
  control flow vs spec / encoder-inverse + desync / blob layout + values-vs-§10 / test
  adequacy → **4 findings, 2 CONFIRMED** — the two highest-risk slices (driver flow,
  encoder inverse) found NOTHING, but the tests slice proved BY MUTATION that the
  "exhaustive per-row §10 diff" was CIRCULAR: fill and check share the accessor, so a
  self-consistent base/stride error cancels out, and the row-checkers skipped the
  adaptation-count slot that an ascending fill clobbers on overlap — two stride-3→2
  mutations left the whole suite GREEN. Fixed (count-slot asserts + absolute-offset
  layout tests for all three blobs) and re-verified by re-running the mutations
  (7/23/23/2/23 failures, previously 0). Also fixed a field comment overclaiming
  wedge_index validity on the non-compound interintra-wedge path)

## Dependencies

- stdlib only: string, fmt, alloc, io, vec, str, syscalls, assert, bench
- No external crate deps. No C. No FFI.

## Consumers

None yet — registered targets: tarang, tazama, jalwa, aethersafta
(they arrive at the families' decode milestones).

## In-flight / next

### Picking up at 0.12.0 (handoff of 0.11.10)

**Where we are.** All five formats are closed and audited: AV1, H.264, H.265, and with 0.11.10 VP8 and VP9. Nothing is half done. **Next comes 0.12.x, the audit across the families** ([roadmap](roadmap.md), § 0.12.x), then the freeze (0.13.x, whose API is the
1.x one) and 1.0. The user starts each arc, and its releases are planned with them first: how many there are to be, what is in scope.

**What the passes over the single families left for the one across them:**
- `scripts/heads-check.py` (0.11.10) holds what a module's head says it depends on, for VP8, VP9 and the shared modules. Over the others it would show 12 lines for H.265, 65 for H.264 and 318 for AV1, most of whose heads say one file or none.
- A null buffer with a length is `DR_ERR_BOUNDS` in `av1_decoder_decode`, `vp8_decoder_decode` and `vp9_decoder_decode`, and read in `h264_decoder_push_annexb` and `h265_decoder_push_annexb` (0.11.0's review).
- What the gates of VP8 and VP9 learned in 0.11.10 is worth asking of the others: does any run judge the build that is shipped; does a second run delete what it is to write; are the generated known answers made again and compared; does a fault of meaning have a suite that sees it, or the gate alone?
- The rate controller's first two users have the follower as it was measured with them: whether an index that never comes to rest (0.11.10, RC-1) is met in AV1 and H.264 too is not tried.

**What the user has decided for the arc of VP8 and VP9 (2026-12-29 to 31), and it stands:** decode all of both formats, encode VP8, and VP9's profile 0; libvpx may be built in the gitignored `ref/`, nothing of it enters the repository; no SIMD and no threads before v1.0; at most 1.5 times libvpx's CPU
time without its SIMD (`make bench-vpx`); VP9 chooses by itself which pictures to code ahead; each codec is tested by itself. The bar for quality (section `bd`) was proposed to the user at 0.11.8, who did not ask for another. The API may still change freely, up to 0.13.x. Commits were granted for the arc; **no push and no tag**: those are the user's
(`CLAUDE.md`). Never `gh`; `curl` where needed.

**What 0.11.8 found out, that the next work on rate or quality needs:**
- The controller's rules are in `src/rc.cyr`'s head and ADR 0004's amendment; the second one is `Controller.picture` in `scripts/refs/rc_ref.py`. A rule changes in both, or the gates say so.
- A hidden picture 8 ahead beats 12 and 16; three quarters of a doubling finer beats a half and a whole one. In three of eight clips the first group behind the key frame took 17 to 24% more bits
  with one ahead: whether to leave it out there is not tried.
- VP8 loses to vpxenc where little moves and there is much detail (`calendar` +21.1%, `square` +15.5%); vpxenc has altref pictures there.
- The plan looks two seconds ahead, also where the clip's length is told. A scene's key frame is still not foreseen: a long clip with a scene every 12 pictures is 4% over its target.

**What is known of the encoders' insides** (0.11.7):
- Behind each frame VP9's encoder has a decoder's state, all of it but the pictures' addresses: `tests/vp9_enc.tcyr` compares them (`state`). Keep that.
- The filter's level is looked for from this frame's index alone, sixteen up and down first: as good as trying all 64 over the five clips.
- **What a picture ahead of its turn is worth** (17 pictures, one in eight): `mobile2` -11.9%, at three quarters of the index -14.2%; `foreman` +9.2% and +10.7%.
- **Vectors in eighths** pay on one of five clips (`mobile`, 3.8%) and cost 0.1 to 0.7% on others; a frame could say which it is (`VP9ENC_FINE` is a quantizer index).
- **A third vector weighed in full**: 0.24% fewer bits for 11% more work. The two pictures of a pair are searched each by itself; searching one with the other fixed is not tried.
- **Measured and left aside** (BD-rate over five clips, instructions): **a frame decided twice, the second time by the probabilities that the
  first came to, saves 1.0% for twice the time**, and 3 to 4% of a page of text, more than weighing everything (`VP9ENC_DECIDE_FULL`) does; three modes weighed in full and not four, 0.4% more bits for 17% less work;
  no two halves beside one another where one above the other was no gain, 0.7% for 26%; dividing in two only where dividing in four was near, 0.3% for 13%;
  no square divided whose one inter block leaves, in each 8x8 of each plane, less than 6 / 8192 of the squared factor a sample: 12.5% less work, and over five clips of twelve pictures 0.09% fewer bits, but over the eight of
  `scripts/vpx-bd.py` 0.23% more, `calendar` 1.35% (0.11.10: taken, measured and taken back).
- **What costs most** (0.11.10; eight pictures of `foreman` at 311 kb/s, `build/vpx-tools/encprof.py`): the search and the guesses, 14% transformed differences, 18% interpolation, 5% plain differences; `dr_sse` 5%, `vp9_quant` 5%, the last step of the inverse transforms 4%. VP8's spends most in the same places.
  A picture that stands still costs about as much as a key frame, for 40 to 400 bytes: where the source is sample for sample the last one nothing can be gained by dividing (an experiment took a ninth of the work on one still clip and 63% on another; it needs 3 bytes a sample more, and a thought about hidden pictures). Coefficients are not yet chosen by what they cost (a trellis), which other
  encoders gain some percent with.

What an encoder needs to know that writes with it:
- A frame's records are the decoder's (`Vp9Tile`'s grid, `Vp9Mi`); its levels stand one behind the other as they are coded, in the order of the scan.
- `vp9_count_frame` counts as the decoder does and says what the tiles cost; then the probabilities are chosen, the frame written, and
  `vp9_refresh_probs` called on the encoder's own state: whoever reads the stream has those contexts, and no others.
- A header cannot say every change: one of vectors only to an odd number, those of chroma modes never, those of what the frame does not use neither
  (`r_settle` in `tests/vp9/again.cyr`).
- A block that is to be skipped has the transform size that is not said for it; else it has to say "no coefficients" for each transform
  (`vp9_write_mode_info`). The mode of a small block's last part counts for the loop filter.

**What proved right in both encoders:**
- **The writers first**, each the other half of a function of the decoder: one walk through the syntax that writes, weighs or counts, by where a
  probability stands. Other people's streams read to records and written again are the best judge there is of them, before there is an encoder.
- **The encoder over a decoder's records**, so that prediction, transforms, residue and filter are the decoder's.
- **The second encoder in Python** over the port: written from the stated rules, it finds what no decoder can. It is slow (64x64 of a key frame in seven
  seconds): keep its clips small and judge them side by side.
- **A choice that needs many counts to matter** (which probabilities are sent) is tested by itself, with drawn counts, against the same function in Python.
The judges are libvpx and ffmpeg. `docs/sources.md` says where decoders read VP9 otherwise than the standard; an encoder keeps clear of all of it.

**Judged at 0.11.10, and kept:** behind the last bool of VP9's compressed header and of every tile drishti takes nothing but zeros (9.2.3), stricter than libvpx and ffmpeg (`vbool_dec_rest_is_zero`; `docs/sources.md` has what it tells, and what sparing two bytes would cost);
and VP8 cuts a segment's quantizer index before the deltas are added, as libvpx does and the RFC's own decoder does not.

**What there is to work with.** `docs/guides/verification.md` is how a change is held; `docs/guides/releasing.md` how a release is cut,
step by step. Gitignored and in the main checkout: `ref/libvpx-trace`, `ref/libvpx-c` with `vpxenc` (made by `scripts/refs/vpx_ref.py
build`), `build/vpx-vectors` (the streams), `build/vpx-spec` (both standards), and **`build/vpx-tools`, whose `HOW.txt` says what each
tool is**: all streams to their MD5s in seconds, every line of VP9's against libvpx, planted faults, a profile beside libvpx's, the
cut. The reviewers' instrumented decoders and encoders are in `build/review-0110` to `-0119` (`w/HOW.txt`), and those of 0.11.10 in `build/p1-01110` (`audit/md`, `audit/work/<ID>/probes`, `review/md`, `review/work`). For the encoder: `enc8.py` (one clip), `enc8all.py` (drawn clips
against both judges), `judge8.py` (against the Python encoder), `bd8.py` (bits at equal quality, against vpxenc or another build), `variant.sh` (a build with
other constants), `plant.sh` (one fault); for VP9's `enc9k.py`, `enc9all.py`, `bd9.py` (which keeps what it measured), `rd11.py` (the eight clips of `scripts/vpx-bd.py`, with what it measured kept), `rate11.py` (how near the target), `variant9.sh`, `seek9.py` (a clip that shows a fault). A new worktree needs `ref`,
`build/vpx-vectors`, `build/vpx-spec` and `build/vpx-tools` linked from the main checkout.

**What went wrong before, so that it need not again.**
- Values of more than 8 + BitDepth bits in a VP9 transform have no defined picture (8.6.2): drishti, libvpx and its SIMD each make
  another. Before calling a difference a fault, ask the port: it says `p -`.
- ffmpeg is no judge of VP9's intra-only frames with a `frame_context_idx` other than 0, nor of several things in VP8
  (`docs/sources.md`). vpxenc asks questions on its standard input (`-y`), and with `--resize-allowed=1` and two passes it now and
  then writes a stream that libvpx itself cannot decode. Behind `--rt` a `--cpu-used` above 0 goes by the clock in VP8: another stream each time.
- Data that begin with a byte of 255 leave the bool decoder a value outside its range: what comes of them is defined nowhere, and two
  ways of reading that agree on everything else may part there (0.11.4).
- A suite in memory full of garbage hides faults of a filter with thresholds, for nothing there is flat: run it in used memory too.
- A buffer's size needs a case that uses all of it. A sum over 16-bit pieces must include the top ones, or `>>` for `>>>` passes.
- In a word of lanes: a lane below 0 borrows from the next, also where its result is thrown away; and a step that writes some lanes and
  not others has to begin from what the step before it wrote (both in 0.11.4, both seen by the old kernel against the new).
- Speed: a time moves with what else the machine does, and a ratio of times with the cache it leaves; instructions do not
  (`insnall.py`). The compiler does not fold a product whose bit 63 is set, and gives registers to the first five locals that live to a
  loop's end.
- A constant that theory gives is a place to begin: measure it (lambda, 0.11.5). A search's own limits need cases of their own, or a fault in them shows nowhere.
- A sweep over failing allocations reaches only the buffers that its input makes grow (0.11.5). A setting is not tested until something
  reads it out of the stream. And a suite that is red already calls every planted fault noticed: see it green first.
- Small clips never have enough of anything for a rare choice to pay (0.11.6): seek a clip for a fault that lives (`seek9.py`), or test the choice by itself.
- `make dist` comes after the last edit of a source; a gate's figure goes on a page after the gate has ended.
- A test clip whose pictures grow lighter by chance has no picture coded ahead (0.11.8): look at what the source does before calling an encoder wrong. And a slow machine's time limit made
  a planted-fault run call sound runs noticed: 120 seconds, not 15.
- Whatever an encoder keeps beyond a call has to come from where its own memory does (`dr_alloc_scope` with its arena, then `dr_alloc_keep`), and a test has to use the caller's memory again between calls.

### What the closed arcs left that still holds

> **Where AV1 stands (0.8.12, cut 2026-12-13): the AV1 arc is CLOSED, and its P(-1) pass is done.** drishti decodes AV1
> conformance-clean against libaom (every frame of the 242 published vectors, every profile, depth, format and tool)
> and encodes it round-trip clean: every picture and clip it codes decodes in `aomdec`, dav1d and drishti to exactly
> its reconstruction, at every size and in every format. 0.8.12 audited, hardened, refactored and optimized the
> closed line: 88 findings (`docs/audit/2026-12-12-audit.md`), 85 repaired, two left unchanged (PARSE-9 by design,
> PARSE-14 measured) and one (PARSE-12) open for the user; a fresh review's 9 more and the cut's tenth, all repaired;
> and decode 5 to 6.4 times fewer instructions than 0.8.11 (encode 2 to 2.4), every valid stream unchanged. It is still
> slow next to dav1d and aomenc (`docs/benchmarks.md`): one thread, no SIMD. What is NOT done or measured is listed
> under HONEST STATUS in `docs/development/roadmap.md`; read it before any claim of "complete".
>
> **Where H.265 stands.** H.265 closed at 0.10.7 with its P(-1)
> pass; what the auditors and reviewers made, each finding with its probe and its verdict, is in the gitignored
> `build/p1-0107/` (`audit/md`, `audit/work/<ID>`, `review/verdicts.md`, `review/work`). From 0.10.7: what the decoder does
> where a stream is not whole is one set of rules, and to change one means to change its row
> (`scripts/refs/h265_events_ref.py`) and the table of `docs/api.md` with it; what is missing without an error is said by
> h265_decoder_passed: H265DEC_PASSED while no picture could begin (no IRAP picture, or one without its sets), H265DPB_LOST in
> the picture buffer for a lost picture and the leading pictures left out for one; an error is for what a picture that comes
> needs, and for one that is not whole. The frames of H.265 are not zeroed (`dr_frame_pool_set_raw`), which rests on no
> picture coming out or being referred to before all its CTUs are there. From 0.10.6: in packed code a lane whose result is
> thrown away still carries into the next, so what is read must be bounded even where it does not count; each kernel's ranges
> stand by its code. A change to one is held by the old function against the new over random and extreme blocks (the review's
> `diff.cyr`, `build/h265-review-106`), and by `make bench-h265` for its speed. From 0.10.5: the decoder's state beside the
> picture's is flags in `src/h265_dec.cyr` (ENDED, PASSED, CLOSED, OTHERS), each cleared where its comment says; a picture
> that has begun counts none of its CTBs until its first segment's data are begun (H265SD_DONE -1), and the flush rests on
> that. From 0.10.4: the choice of the highest sub-layer is three numbers in the picture buffer (0.10.7): what the caller asks
> for, what the sequence began with, whose buffer it has, and what is decoded (`H265DPB_WANTED`, `_HIGHEST`, `_DECODED`). From
> 0.10.3:
> A CTU goes through three stages that know nothing of each other: its data become records (`h265_sd_ctu`; no bin depends on
> a vector), the records get their vectors (`h265_mv_ctu`), and the samples follow (`h265_recon_ctu`, which calls
> `src/h265_inter.cyr`). A picture's motion is two grids of 4x4 blocks, one for the decoder, and what a later picture may ask
> for is copied to its slot's own store of 16x16 blocks. A segment that parses but runs over the next one still
> keeps that one out. (Whoever lets a picture go on behind an error must
> clear its motion where a CTB is decoded again: intra units leave the grids as they are, for each CTB is decoded once.)
> The ports: `scripts/refs/h265_inter_ref.py` over `h265_pic_ref.py` (clause 8) and `h265_data_ref.py` (the parse), and
> `h265_out_ref.py` (C.5.2); the first one's `suite N` makes `tests/h265/moves.cyr`, whose streams are chosen by what the port
> saw happen in them (`saw`, `show`), so a case that no suite reaches is best closed there: record it, and make the suite
> again. HM's quirks as a judge are written where the gate evens them out; the reviewers' tools are in the gitignored
> `build/h265-review-103/`, `-102/` and `-101/` and, from 0.10.0, `build/h264-review-097/`. What the three codecs still lack
> is on the roadmap for after v1.0 (`docs/development/after-v1.md`, which counts it).
> H.264 closed at 0.9.7 (2026-12-27) and had its P(-1) pass at 0.9.8. Its tools are in the gitignored `build/p1-098/`:
> `tools/f.py` and `g.py` print a finding with its verdict, `tools/ptest.sh` and `pfuzz.sh` run the suites and harnesses
> in parallel, `measure.py` the instruction table (`final.json` is 0.9.8's), `audit/work` and `review/` the reviewers' own.
> H.264's figures and limits, for whoever returns to it:
> The encoder's limits: one QP a picture, the same for key frames and P pictures (finer key frames measured at 0.9.7: no
> gain on average); no HRD parameters or SEI in the stream; no lookahead; no scene cuts of its own (a picture of a new scene is a P picture of Intra
> macroblocks until the caller forces a key frame); levels not optimised (no trellis); 5.5
> pictures a second at 352x288 deciding everything, and the shortcuts that would save some were measured and left out (CHANGELOG, 0.9.5 bite 2).
> Known limits carried forward: the decoder is scalar and single-threaded (3.5 to 5 times
> ffmpeg's CPU time on one thread, docs/benchmarks.md); the DPB's size is a policy (max_dec_frame_buffering as JM;
> `src/h264_dpb.cyr` h264_dpb_size_of says what it changes), held to 696,320 macroblocks whatever the level; each DPB
> slot that held a reference picture keeps its motion (208 bytes a macroblock); pictures that grow can take about five
> times what the largest size alone needs (5.07 GB measured against 1.02), because a pool
> frame freed at a size change is not regrown at once (`src/frame.cyr`, shared with AV1); POC types 1 and 2 with non-reference pictures are held by
> unit tests only. B pictures are judged by
> ffmpeg (one thread) and GStreamer's Vulkan decoder (`judge:vulkan`; this machine's AMD VCN): openh264 does not
> decode them as the spec says, and ffmpeg departs from the spec in the places docs/sources.md lists. JM's decoder, which would
> settle such cases, is not built here (building downloaded code needs the user's permission). The corpus is cached
> in the gitignored `build/h264-vectors/` (the spec PDF in `build/h264-spec/`). As each bite lands, regenerate
> `tests/h264/jvt.tsv` (`scripts/h264-jvt-manifest.py`; hand-made decisions go in its MANUAL table) and move
> GEN_CASES; crafted streams come from `scripts/refs/h264_cabac_enc_ref.py` (its CRAFTED table and options).
> 0.9.7's tools are in the gitignored `build/h264-review-097/`: the reviewers' in `A` (a stream checker with its own HRD,
> random campaigns) and `B` (random API sequences between unreadable pages, the controller in a checked 64-bit type);
> `snap.sh` (a frozen copy to gate), `mut.py` with its lists (planted faults), `pin.py` (the gate's pins), `rate.py` (targets
> over clips, replayed).
> 0.9.5's tools are in the gitignored `build/h264-review-095/`: the reviewers' in `A`, `B` and `C`; `gates.sh` and
> `commit.sh` (gate a snapshot, commit the files it holds), `mut2.py`, `recheck.py`, `expose.py` with `zz_find.cyr` (mutants;
> the same over random sequences), `pport.py` (the port against drishti), `variants.sh` (the BD-rate of a change),
> `samebits.sh` (two builds, the same streams?), `meaning2.py` (33 faults of meaning: which does no suite catch?),
> `bulk.py` (the port against drishti over random sequences with every setting), `mem.py` and `pin.py` (the gate's pins).
> The 0.9.4 cut's reviewers left theirs in the gitignored `build/h264-review-094/`: `A` a stream checker in C and a replay
> of every encoder decision, `B` random API use between unreadable pages, `C` attacks on the gate and planted faults; and
> the author's runners: `mut2.py` (mutants), `recheck.py` (given mutants again), `expose.py` (the same over random
> pictures), `attacks.py` (the gate's attacks again), `regen.py` (the port's answers into `tests/h264_enc.tcyr`).
> The 0.9.3 cut's reviewers left their tools in the gitignored `build/h264-review-093/`: a random stream generator for
> the whole decoder (`A/rnd3.py`, run by `A/run.py` against ffmpeg), worth making a gate of its own, a builder of a
> decoder whose every buffer lies between unreadable pages (`B/mkguard.py`), and witnesses (`C/`).
>
> **0.9.5, bite by bite:** bite 1 = **the P macroblock writer**, held by the gate's `rewrite` section. Bite 2 = **P
> pictures**: the search, the partitions, the references, the choices, held by `enc` (with every motion vector worked out
> again for the level's limits), by `scripts/refs/h264_enc_ref.py`'s P half, and by the new `bd` section, the compression
> against openh264's encoder. Bite 3 = **the cut**.
>
> **0.9.4, bite by bite:** bite 1 = **the writers**: `src/h264_hdrw.cyr`, `src/h264_mbw.cyr` and the CAVLC block
> writer, held by the gate's `rewrite` section to the JVT corpus bit for bit. Bite 2 = **the encoder**:
> `src/h264_ftx.cyr` and `src/h264_enc.cyr`, `programs/h264-enc.cyr`, held by the gate's `enc` section to three
> decoders and, for its choices, to `scripts/refs/h264_enc_ref.py`. Measured against other encoders' intra coding
> (five clips, QP 22 to 37, luma BD-rate): 3.6% fewer bits than openh264 at its highest complexity, 1.4% fewer than
> x264 medium, 1.5% more than x264 veryslow (which optimises its levels; drishti does not yet): `scripts/h264-bd.py`.
> Bite 3 = **speed**: the same bits in 29% fewer instructions, intra decoding in 12% fewer (CIF footage at QP 27). Bite 4
> = **the cut**: three reviews, their findings repaired, the gate no longer believing the programs it judges.
>
> **0.9.3, bite by bite:** bite 1 = **the 8x8 transform's syntax** in both entropy coders, every slice of the 22 High
> vectors parsed whole and six of their traces held element by element (two contributors' formats the gate now reads);
> a slice of an 8x8-transform PPS was parsed, then refused. Bite 2 = **High decodes**: Intra_8x8, the 8x8 transform,
> scaling matrices with their fall-back rules, the deblocking edges; the 22 FRExt vectors bit-exact to JM, so every
> in-scope JVT vector decodes every frame, and the refusal `not-yet` is retired. Bite 3 = **the memory
> bound** (two arenas a decoder, a store that owns its sets, geometric growth, the DPB held to Table A-1's largest) and
> every parse range held at both ends. Bite 4 = **hostile streams**: 13 judged seeds,
> corpus-guided fuzzing, 520 invalid streams against ffmpeg, every allocation failed in turn; `h264_decoder_reset` and
> `h264_decoder_set_frame_size_limit`. Bite 5 = **speed**: P pictures decode in 10.3 times fewer instructions, B in
> 8.3, intra in 1.7 (the deblocking filter cost more than inter prediction). Bite 6 = the cut.
>
> **WORK TO BE DONE — 2026-12-28.** In order:
>
> 1. **0.10.1** (above).
> 2. **CI:** check it after the user pushes (`curl` the Actions API: `/repos/MacCracken/drishti/actions/runs`; job
>    logs need the user). The gates need the corpora and stay off CI.
> 3. **The user's decisions the audit left open** (`docs/audit/2026-12-12-audit.md` § Open): `av1_decode_stream`'s
>    per-call decoder (PARSE-12); 5.6's temporal delimiter forgetting a pending frame header; one process-wide encoder
>    for the one-shot calls (ENC-4's option a); libaom's "Invalid value of current_frame_id", not probed against dav1d.
> 4. **Open question, measure before fixing (not charter work):** why the trellis costs +1.31% on the testsrc2 pan
>    where libaom's own trellis gains −0.27%. The function is libaom's, block for block; chroma takes most of the
>    loss. Not the cause: libaom's speed-6 arrangement, the dead-zone start, libaom treating screen content
>    differently.
> 5. **Speed, if wanted later:** what is left is spread thin (CDEF's interior kernel, MC, coefficient decoding, the
>    transforms, intra, the encoder's RD search; no function over 13% of decode by its own time).
>    `scripts/profile.py` and `scripts/icount.py` are the instruments. SIMD and threads are not in any arc's charter
>    yet.
> 6. **What AV1 and H.264 lack**, the AV1 encoder's limits among it: on the roadmap for after v1.0, chosen from
>    `docs/development/after-v1.md` with the user.
>
> **0.8.9 (cut 2026-12-03), bite by bite:** bite 1 = **intra blocks in inter frames** (128). Bite 2 = **the inter
> partition search** (256). Bite 3 = **compound prediction** (512). Bite 4 = **the interpolation filter** (1024).
> Bite 5 = **the deblocking levels** (2048). Bite 6 = **CDEF** (4096). Bite 7 = **loop restoration, self-guided**
> (8192; new module `av1_enc_lr`). Bite 8 = **the Wiener filter and RESTORE_SWITCHABLE** (16384). Bite 9 = **the
> compound types** (32768). Bite 10 = **inter-intra** (65536). Bite 11 = **the motion modes, OBMC and local warp**
> (131072). Then **the acceptance**: against `aomenc --rt --cpu-used=8` −24% to −60% on every clip, against
> `aomenc --cpu-used=8` (good-quality speed 6) −3% to +31%, gated. LESSONS: self-checks that recompute through the
> same helper agree with themselves; known answers must be able to see the fault (all-skip, lossless, blurred);
> exact speed-ups before cutting the search's decisions; check what an anchor's speed setting actually does in its
> source.
>
> **0.8.8 (cut 2026-12-01), bite by bite:** bite 1 = **the inter frame header writer** (every frame type against the
> reference state; the corpus rewritten bit-exact; a branch census gated). Bite 2 = **the inter frame encoder**
> (`av1_encoder_new` / `av1_encoder_encode`; GLOBALMV + residual + skip; the reconstruction the decoder's inter lane).
> Bite 3 = **motion estimation** (`AV1ENC_DECIDE_MOTION`; -42.2% / -51.8% vs zero motion; found the aperture trough and
> the diagonal valley by known answers, and one quantizer point misleading twice). Bite 4 = **reference selection**
> (`AV1ENC_DECIDE_REFS`; a LAST / LAST2 / LAST3 ring + GOLDEN; -4.0% / -6.8% vs motion alone). LESSONS: a search's
> known answers need a texture it can follow; judge quality by BD over the range; a mutation runner needs a canary.
>
> **0.8.7 (cut 2026-11-19), bite by bite:** bite 1 = **rate and distortion**: the symbol coder's ESTIMATOR (each
> symbol validated as the coder does, then costed in 1/512 bits under the CDFs as they stand, nothing coded and no
> CDF adapted; within 0.05% of the coded length on seeded streams) and `src/av1_rd.cyr` (libaom's key-frame RD
> multiplier, its RDCOST and distortion scaling in exact arithmetic), against `scripts/refs/rd_ref.py`. Bite 2 =
> **intra mode decision**: `decide` on `av1_encode_keyframe`, each candidate a trial of the decoder's own residual
> pass over a plane mask (`AV1BLK_PLANE_SKIP`); FOUND the 0.8.6 encoder leaking the decoder's per-transform-block
> scratch (it ran outside any arena), now a block arena. Bite 3 = **tx size + per-tx-block type**, searched inside
> the encode hook against the decoder's reconstruction, under a candidate arena. Bite 4 = **the RD partition search**:
> two phases per superblock (search against the estimator with cheaper decisions, then code the plan with full
> ones), restoring only coefficient contexts and BlockDecoded between candidates; the self-check
> `av1_enc_set_verify` is the only witness of that state management, since a wrong restore still yields a valid
> stream. FOUND the decoder silently decoding 4:2:2 partitions with no chroma shape (aomdec: "Block size 32x64
> invalid with this subsampling mode"), now `AV1_ERR_BAD_BLOCK`. BD-rate is gated in `make conformance` (decide 15
> against 0: -14.9%, -56.9%, -21.6%, -42.7%; decide 31 against 15: -9.9%, -3.3%). Mutants: 31 / 31 / 28 / 20, every
> survivor equivalent, quality-only or speed-only. LESSON: a by-construction known answer must list EVERY exact
> candidate (filter intra reproduces stripes exactly, as V_PRED does).
>
> **0.8.6 (cut 2026-11-18), bite by bite:** bite 1 = **the two stream kinds 0.8.5 carried, refused where and why libaom
> refuses them** (libaom 3.15.3 `--aq-mode=2 --cq-level=0`; SVT-AV1 4.2 / 4.3 with chroma qindex offsets; libaom and
> dav1d refuse both). Three checks decide them:
> - NEW, the ends of the headers: 5.3.4 `trailing_bits` after a sequence / frame header OBU, 5.3.5
>   `byte_alignment` after a frame OBU's header and a tile group's header. drishti never looked at those bits. The
>   SVT-AV1 frame headers fail them (aomdec: "byte_alignment() is not all 0 bits"); `AV1_ERR_BAD_TRAILING` = 15.
> - NEW, 6.10.8's `segment_id` range, which drishti used to CLAMP (libaom refuses: "Corrupted segment_ids"; dav1d
>   uses segment 0); `AV1_ERR_BAD_SEGMENT_ID` = 14.
> - Since 0.8.5 bite 4, the tile exit process (aomdec: "Failed to decode tile data"), which already refused the
>   other `--aq-mode=2` encodes.
>
> A 90-stream sweep matched `aomdec` unit for unit, in verdict and reason. A new "refused streams" section of
> `make conformance` gates three committed reproducers (`tests/repro/refused/`) by their error code; it was
> canary-tested. All 28 mutants were killed. Every hand-built test header lacked its trailing bits, and now gets them
> from the new `av1_obu_write_trailing_bits`. Gate: 3974 matched / 0 / 0 / 0. ENVIRONMENT: SVT-AV1 was upgraded to
> 4.3.0 on 2026-11-17; 4.2.0 is in the pacman cache. Bite 1 also gave `AV1_ERR_BAD_TRAILING` the value 13, already
> `AV1_ERR_BAD_TX`'s (src/av1_itx.cyr); found in bite 2, it is 15, and a test now asserts the AV1 codes distinct.
>
> Bite 2 = **the forward transform** (`src/av1_ftx.cyr`, new module, 45): the TRANSPOSE of the spec's inverse at the
> spec's own constants (7.13.2.3 / .7 / .8 steps reversed and transposed, ADST4 as `Round2( M^T T, 12 )`, the WHT by
> its exact inverse lifting), with the 2D undoing 7.13.3 + the 7.12.3 flips and libaom's placement of the 2D scale.
> `scripts/refs/fwd_txfm_ref.py` proves every 1D forward the exact transpose of the inverse and checks it BIT-EXACT
> against libaom's own forward transform compiled from `ref/` (`scripts/refs/fwd_txfm_libaom.c`), on every kernel,
> all 193 legal (size, type) pairs and the lossless WHT, once libaom's 10..13-bit cosines are set to the spec's 12.
> `tests/av1_ftx.tcyr` (1,625 assertions); 25 mutants killed (one equivalent inside the 2D lossless path, so the WHT
> kernel is pinned alone); bench `tests/av1_ftx.bcyr` (the forward ~13% faster than the inverse).
>
> Bite 3 = **the quantiser** (`src/av1_fquant.cyr`, new module, 46): the inverse of 7.12.3 at the decoder's own steps
> (`get_dc_quant` / `get_ac_quant`, the step-1b matrix weight), libaom's dead-zone B rule set (zbin 84 / 80, round
> 48, 64 / 64 at qindex 0) in EXACT integer arithmetic, capped where the decoder would clamp. `scripts/refs/quant_ref.py`
> asserts its properties over every qindex / depth / dqDenom and checks it against libaom's own quantizer compiled from
> `ref/` (`scripts/refs/quant_libaom.c`): equal wherever libaom's 16-bit reciprocal divides exactly (90,954), libaom
> only ever rounding UP elsewhere (630, numerators from ~55,000). Lossless blocks pass through end to end exactly.
> `tests/av1_fquant.tcyr` (473); 21 mutants killed but one equivalent.
>
> Bite 4 = **the header writers** (`src/av1_hdrw.cyr`, new module, 47): `av1_seq_write` (all of 5.5) and
> `av1_frame_write_uncompressed_header` (5.9.2 for KEY / INTRA_ONLY / show_existing; inter -> `DR_ERR_UNSUPPORTED`,
> roadmap 0.8.8), each the exact inverse of its parser, writing from the SAME record. Also the OBU, tile group and
> frame OBU writers; the encoder's records `av1_seq_init`, `av1_fh_init_key` and `av1_fh_set_tiles_uniform`; and
> `dr_uvlc_write`.
>
> THE CONTRACT: an accepted record is the record its parser reads back, word for word. That makes every field the
> syntax does NOT code (slots past a count, values a condition drops, derived values) a refusal unless it holds what
> the parser leaves. Testing found leaks of each kind, and the fuzz harness found the operating point slots.
>
> Evidence:
> - every sequence and intra frame header of 471 corpus streams (34 reproducers, 242 published, 195 generated)
>   rewritten to its exact bits, 1 EQUIV;
> - five writer-only keyframe streams, each decoded by drishti identically to aomdec, with dav1d agreeing (flat
>   picture, 64x64 SB);
> - hand-packed known answers.
>
> `tests/av1_hdrw.tcyr` (557) and `tests/av1_hdrw.fcyr` (6,000 random records); 145 mutants killed.
>
> Decoder change, decode-neutral: a reduced still picture records `error_resilient_mode` 1, as libaom and dav1d do.
> Gate: 4450 / 0 / 0 / 0 (+476: the header-writer sections). New program `programs/hdr-rewrite.cyr`.
>
> Bite 5 = **the keyframe encoder** (`src/av1_enc.cyr`, new module, 48): `av1_encode_keyframe(src, base_q_idx,
> block_size, ...)` returns a temporal unit (TD + sequence header OBU + frame OBU) and the reconstruction;
> `av1_encode_keyframe_ivf` wraps it as an `.ivf`. The decisions are fixed: one key frame in one tile at 64x64 SB, a
> fixed square block size (SPLIT at edges), DC_PRED everywhere, the largest transform, the bite-2/3 transform and
> quantizer, and skip when the levels are all zero.
>
> THE RECONSTRUCTION IS THE DECODER'S OWN: `AV1TILE_EKEY` makes `av1_transform_block` take its levels from
> `av1_enc_tx_levels` rather than `coeffs()`; the encoder runs the decoder's `av1_residual`, and gets its frame and tile
> from the decoder's setup (`av1_frame_dec_new`; `av1_frame_tile_setup`, split out of `av1_frame_dec_tile`). Each block
> takes two passes: a residual pass that records levels, then a symbol pass.
>
> Evidence:
> - a "keyframe encoder" section of `make conformance` (`programs/enc-check.cyr`) encodes ten ffmpeg pictures in
>   every format and depth; drishti's decode == the reconstruction, aomdec == drishti, dav1d == aomdec, and lossless
>   aomdec output == the source file;
> - canary-tested with a DC rounding bug shared by both lanes: green in-process, red at aomdec.
>
> `tests/av1_enc.tcyr` (95 whole encodes: lossless gives the source back, lossy decode == reconstruction, the
> decoder's MI grids checked cell by cell). 37 mutants: 30 killed, 7 equivalent under the fixed decisions (listed in
> the CHANGELOG). Gate: 4472 / 0 / 0 / 0 (+22).
>
> Bite 6 = **the encode lane at 128x128 superblocks**. `av1_encode_keyframe(src, q, block_size, sb128, ...)` adds the
> 128x128 SB loop, `BLOCK_128X128` blocks, the four-unit `clear_cdef` and 4x record storage. The partition tree's W128
> CDF, the BlockDecoded mask and the 5.11.34 64x64 chunking were already the decoder's code. The plan-driven
> `av1_encode_tile` ran its sbSize branch for the first time (`tests/av1_tile.tcyr`: a 128x128 block and a split tree,
> plus 8 LR units at 4 per SB).
>
> Six `_s128` cases joined the "keyframe encoder" conformance section, each probe-checked for
> `use_128x128_superblock` (canary-tested). The 64x64- and 128x128-SB encodes reconstruct the same picture for every
> block size up to 64x64. 11 mutants: 9 killed, 2 equivalent. Gate: 4486 / 0 / 0 / 0 (+14).
>
> **0.8.6's acceptance outcome holds:** a standalone `.ivf` that `aomdec` decodes, at both superblock sizes. Every
> 0.8.6 roadmap item is done. Next: the 0.8.6 cut (version sync), then 0.8.7.
>
> **0.8.5 (cut 2026-11-16), bite by bite:** bite 1 = **the FULL published corpus gated** — all 242 vectors of libaom's
> `test_vectors.cc`, every frame bit-exact with NO decoder change (217 newly gated: every quantizer and size vector,
> and `intra_only-intrabc-extreme-dv`). `check_published` now also fails a frame output past the last md5 line,
> canary-tested. Gate: 3748 matched / 0 / 0 / 0.
>
> Bite 2 = **libaom's invalid-stream corpus gated**: the 23 streams of `test/invalid_file_test.cc` with their
> `.res`. They are fed header-normalised (version 0, header size 32, fourcc AV01), because libaom's test ignores the
> IVF header and the real aomdec / dav1d refuse these at the container. No crash, no hang; 21 match
> `aomdec --keep-going` unit for unit. FOUND, held as KNOWN GAPS (`INVALID_XFAIL_UNITS`):
> - the 8.2.4 exit-process trailing-bit / zero-padding check, which drishti's `av1_sym_dec_exit` never made
>   (`invalid-oss-fuzz-10227`; libaom `check_trailing_bits_after_symbol_coder` and dav1d refuse);
> - the superres minimum width: libaom and dav1d take `FrameWidth = max(formula, Min(16, UpscaledWidth))`
>   (Annex A: FrameWidth >= 16), drishti the bare formula (`invalid-oss-fuzz-10117`). This also mis-decodes
>   libaom's OWN superres encodes below 32 samples wide: 24x24 / 30x40 match only on the keyframe, 16x16 fails.
>
> Deliberate: `invalid-oss-fuzz-10779`'s final OBU without `obu_size` (libaom refuses, dav1d and drishti decode, the
> same pixels), so dav1d is its reference (`INVALID_DAV1D_REF`). Gate: 3832 matched / 2 known-gap / 0 / 0 at bite 2.
>
> Bite 3 = **superres at small widths FIXED**:
> - `av1_superres_downscaled_width` floors 5.9.8's FrameWidth at `Min(16, UpscaledWidth)`, as libaom
>   (`calculate_scaled_size_helper`) and dav1d (`src/obu.c`) do;
> - `av1_fh_superres_scaled` (FrameWidth != UpscaledWidth, libaom `av1_superres_scaled`, dav1d `width[0] !=
>   width[1]`) now gates the 7.16 upscale and read_lr's unit scaling, where `use_superres` used to (at equal widths
>   7.16 would shift a sample).
>
> Neither rule changes a frame that meets Annex A. libaom's superres encodes 8 to 30 wide now decode bit-exact: ten
> cases and the reproducers `srmin-24x24` / `srmin-16x16`. TRAP: dav1d 1.5.4 decodes NOTHING of an equal-width
> superres stream ("Cannot allocate memory"), so those are judged against aomdec alone. Gate: 3929 / 1 / 0 / 0
> (10117 unit 1 left the known gaps).
>
> Bite 4 = **the 8.2.4 exit process in full**: `av1_sym_dec_exit` now enforces the trailing 1 bit and the zero
> padding too (it checked only SymbolMaxBits >= -14), so `invalid-oss-fuzz-10227` is refused as libaom and dav1d
> refuse it, and the gate holds NO known gap. The check exposed an ENCODER-lane bug: a C1 test plan with a zero at
> its EOB scan position made `coeff_base_eob` code -1 (reading `cdf[-1]`), and the round-trip compared two equally
> desynced decodes. `av1_sym_encode` now refuses any symbol outside [0, n). `scripts/refs/symbol_exit_ref.py` gives
> hand-derived known answers. Gate: 3930 / 0 / 0 / 0.
>
> Bite 5 = **the symbol-range bound**: 8.2.6's precondition (N > 1, `cdf[ N-1 ] == 1 << 15`, and every entry read in
> `[0, 1 << 15]`) is checked on every symbol in both lanes (`av1_sym_cdf_ok` + the per-entry check in the search),
> `DR_ERR_BOUNDS` on a violation. Only a wrong N or a CDF overwritten in memory can break it (cf. E2d). The
> terminator alone was NOT enough (an entry above 1 << 15 mid-CDF leaves a meaningless range); an entry of -1 is
> the witness only the per-entry check catches. Gate: 3930 / 0 / 0 / 0.
>
> Bite 6 = **the reconstruct guard**: `dr_frame_block_inside` (a block inside the plane's memory, allocation +
> border, overflow-safe) is checked before every block-level frame write: reconstruct (7.12.3) and intra / CfL /
> palette prediction (MC already had its own). The intra lane used to DROP `av1_transform_block`'s result in
> `av1_residual` (and `decode_block` dropped `av1_residual`'s), so a refused write or a prediction OOM vanished. It now
> reaches the tile through the symbol decoder's sticky error (`av1_sym_dec_fail`). It caught `dir_flat` in
> `tests/av1_intra.tcyr` writing 8 rows past a border-0 frame (fixed). The CfL / reconstruct result checks are
> equivalent for BOUNDS and kept for OOM, for the OOM-injection bite to witness. Gate: 3930 / 0 / 0 / 0.
>
> Bite 7 = **OOM fault injection**: every `src/` allocation goes through `dr_alloc` (`src/drishti.cyr`), and
> `dr_alloc_fail_at(k)` fails the k-th call once. `dr_alloc_sweep` is the shared in-process witness (each module's
> suite sweeps its own operations); `scripts/oom-sweep.sh` + the `make conformance` oom section fail every
> allocation SITE of ten committed reproducers (a site-tagged harness copy traces them), 157 of 199 sites — every one
> the decode lane reaches. The rule: a failed allocation stops the decode with `DR_ERR_OOM`; a crash, a changed
> picture, another code or a silent success is a defect. It found ~45 unchecked allocations (per-block / per-sample
> scratch, now persistent and built by `av1_tables_init`, which `av1_tile_new` and the QM frame path call), crashes in
> lazy tables, SILENT mis-decodes (QM table cached one byte low; lazy palette / segmentation contexts read as absent;
> motion-field save skipped and estimation dropped), and dropped / mislabelled errors on both lanes (encode-lane
> refusals were dropped by the partition walk). ALSO FOUND, roadmapped not fixed: the arena grows ~35–60 bytes per
> pixel per decoded frame and is never reclaimed (~100 MB per 1080p frame). Gate: 3940 / 0 / 0 / 0.
>
> Bite 8 = **the memory bound**: while `av1_decoder_decode` runs, `dr_alloc` serves from the decoder's `DrArena`,
> rewound (and, in `make conformance`, POISONED with 0xA5) at every frame start; `dr_frame_new` takes from its
> `DrFramePool`, swept at every frame start with the reference slots, last decoded / shown frames, anchors and grain
> output as roots; what outlives a frame is `dr_alloc_keep` / `dr_persist_begin` (64 lazy tables, the grain context,
> the decoder), and the reference slots now own COPIES of their saved blocks. RULE for new code
> ([architecture note 001](../architecture/001-allocation-lifetimes.md)): inside a decoder, `dr_alloc` memory dies at
> the next frame start. API: the returned frame is valid until the next call. Every committed reproducer, four passes
> through one decoder: bit-exact every pass, 0 bytes after pass 2 (a gate section). FOUND: arena zeroing is
> load-bearing (code reads fresh memory before writing it); the stdlib memset / memcpy are byte loops (word-wise
> `dr_fill` / `dr_copy` made the bound free). Gate: 3971 / 0 / 0 / 0.
>
> Bite 9 = **the warp `LS_MAT` clamp, settled: none exists, none is needed.** libaom's `LS_MAT_MIN` / `MAX` are
> debug asserts (compiled out of release); the spec and dav1d bound nothing. `scripts/refs/warp_ls_bounds_ref.py`
> proves from the 7.10.4 geometry (|sx|, |sy| <= 1024, multiples of 8; |sx - dx| < 256; <= 8 samples) that every
> sum stays within [-2621400, 2637880], so 32-bit decoders never overflow and drishti's 64-bit sums equal theirs,
> and that det is a multiple of 16 (the `divShift < 0` branch, where libaom's int16_t would wrap, never runs).
> An assert-enabled, instrumented libaom (`ref/aom-build-ls`, `AOMLS` print) over the whole corpus: 44,206
> estimations, 0 aborts, max sum 709,332. `av1_warp_ls_accumulate` factored out for the test. Gate: 3971 / 0 / 0 / 0.
>
> Bite 10 = **corpus-guided fuzzing**: `tests/av1_corpus.fcyr` (in `make fuzz`, 160 mutants) mutates 18 committed
> reproducers (structure-aware: OBU headers / sizes / first payload bytes, unit drop / dup / swap / splice across
> streams, truncation, insertion) and keeps mutants with new outcome signatures. Oracles: no crash or hang (alarm),
> FENCED units (each against a PROT_NONE page, trailing then leading), documented + sticky codes, sane frames, the
> same outcome poisoned and plain (released pool frames now poisoned too), clean seeds reproduced after
> `av1_decoder_reset`. NEW APIs: `av1_decoder_set_frame_size_limit` (DR_ERR_OVERSIZE) and `av1_decoder_reset`.
> FOUND: a large-scale tile list's output frame escaped the frame size limit (fixed). `scripts/fuzz-campaign.sh`
> runs long parallel campaigns. Gate: 3971 / 0 / 0 / 0.
>
> Bite 11 = **the MC reference ports, restored**: `scripts/refs/mc_subpel_ref.py`, `mc_put8tap_ref.py` and
> `emu_edge_ref.py` replace the lost dav1d-only scratch ports behind `tests/av1_mc.tcyr`, `av1_mc_kernel.tcyr` and
> `av1_mc_emu_edge.tcyr`; each transcribes the SPEC and dav1d and asserts them equal (the table halved from the
> spec's, `--dav1d` = dav1d's `tables.c` entry for entry; the two-pass convolve = `put_8tap_c` on 6,108 blocks; the
> per-sample clamp = `emu_edge_c` on 186,624 fetches). `bilinear_mc_ref.py` already re-derives the driver's 17.
> FOUND: dav1d's H-only rounding constant (`intermediate_rnd`, 34 / 40 at 12 bit) was untested: 34 -> 32 survived
> every kernel case, because the test plane's linear rows give each block one residue mod 64. Three boundary cases
> now pin it (one on a new nonlinear plane per depth, carrying the residues 63 - rnd and 64 - rnd, so every wrong
> value is caught, the port checks all 63). Also: the MC kernels were cited to 7.11.3.2 (rounding variables), now
> 7.11.3.4. STILL DEAD: the MV ports (`mv_ref` / `mvscan_ref` / `mvdriver_ref`) and the superres ones (`resize_ref`
> / `upscale_geom` / `sr_ref`), roadmapped (restored in bite 12). No `src/` behaviour change (one comment). 44
> suites, 31,855 suite + 7,416 fuzz assertions. Gate: 3971 / 0 / 0 / 0.
>
> Bite 12 = **the MV and superres reference ports, restored**: `scripts/refs/mv_ref.py` (global MV, lowering,
> Round2Signed; libaom's forms = the spec on 64,579 legal inputs, differing only on two illegal ones, one of them a
> test case), `find_mv_stack_ref.py` (the spatial 7.10.2 process; spec-only by design, docstring says why),
> `upscale_filter_ref.py` (64 checksums; `--dav1d` = `dav1d_resize_filter` negated) and `superres_upscale_ref.py`
> (dav1d `resize_c` / `scale_fac` / `get_upscale_x0` = 7.16 on 525,824 width pairs + 20,000 rows; asserts the
> MI-clamp answers `superres_ref.py` only printed). No citation points at a lost generator now. FOUND: five
> Cyrius mutants surviving `tests/av1_mv.tcyr` — the far-scan parity terms (S14 / S15 laid one MV over the cell a
> wrong probe hits; no odd-column `scan_col(-3)` case) and both compound extra-search combine branches D7 does not
> take — killed by S14 / S15 decoys and new S17, D11, D12. Also: sort / extra search / add extra MV candidate were
> cited 7.10.2.13 / .11 / .12 since 0.7.63; the spec numbers them .11 / .12 / .13 (comments + docs fixed).
> No `src/` behaviour change (comments only). 44 suites, 31,882 suite + 7,416 fuzz assertions. Gate: 3971 / 0 /
> 0 / 0. 0.8.5 was cut after this bite.
>
> **READ FIRST:** [`docs/guides/verification.md`](../guides/verification.md), then the roadmap's
> HONEST STATUS block and the batched release plan (0.8.5 → 0.8.11).
>
> **THE ONE HABIT THAT MATTERS, and 0.7.129 is the proof.** drishti's own round-trips and
> hand-written oracles SHARE the implementation's reading of the spec, so they cannot catch a
> misreading. In 0.7.129 EVERY hypothesis formed from drishti's own output was wrong — motion-mode
> gating, sub-8x8 chroma, the partition context, `order_hint`/`ref_frame_idx` parsing, tile
> geometry. All five real defects came from diffing against an INSTRUMENTED libaom. And
> `scripts/refs/warp_estimation_ref.py` carried the SAME misreading as the Cyrius, so 43
> assertions passed against a wrong decoder for the whole warp arc: **a spec-literal port is
> necessary and not sufficient.**
>
> **THE TOOL, kept in `ref/` (gitignored, survives a reboot):** libaom built from source with
> `-DCONFIG_INSPECTION=1 -DCONFIG_ACCOUNTING=1`, plus `ref/inspect-ctx.patch`, which makes it log
> what it ACTUALLY uses. Re-apply and rebuild (`make -C ref/aom-build -j$(nproc) inspect`) whenever
> something diverges. The three probes that did the work:
>   * every `aom_read_symbol` as `(nsymbs, cdf0, value)` — diff the streams and you get the exact
>     symbol index where two decoders part company. This is the single highest-value instrument.
>   * the contexts at `read_inter_mode` — separates "wrong context" from "wrong CDF".
>   * `wmmat` + shear params per 8x8 warp block — separates the warp model from the warp kernel.
>
> **TRAPS THAT COST TIME IN 0.7.129 — do not re-learn these:**
>   * libaom's `--accounting` is PARTIAL instrumentation. It logged 15 partition symbols for a tree
>     that provably needs 21, and ZERO `read_skip_txfm` on an all-skip frame. Its per-block VALUE
>     dumps (`--blockSize`, `--skip`, `--mode`, `--motion_mode`) are reliable; its symbol counts are
>     not. Patch `aom_read_symbol` instead.
>   * `av1_warp_affine_c` never executes on x86 — libaom dispatches to SIMD. Force the scalar path
>     with `AOM_SIMD_CAPS_MASK=0` or your probe silently never fires.
>   * A decoder trace PAST a desync is fiction. Only the FIRST divergence is evidence; block sizes
>     printed after it are garbage (this produced a whole dead-end sub-8x8-chroma theory).
>   * Before 0.8.3, `programs/conformance.cyr` decoded each PREFIX separately, so a symbol log held
>     repeated passes. Since 0.8.3 bite 1 it streams once per temporal unit, so the log is one pass;
>     an instrumented libaom `inspect` run, though, may omit its `-1 -1 -1` init marker and the final
>     frame's last symbols. Check that the two streams realign before calling a tail difference real.
>   * An encoder flag that changes the BITSTREAM is not a controlled experiment. Check the stream
>     md5 before concluding anything from `--enable-X=0`.
>
> **0.8.2 shipped: "no `DR_ERR_UNSUPPORTED` on a stock `aomenc` stream at any preset, on a gate that
> cannot score a non-run as a pass"** (the roadmap table has the batch). **What it contains:**
> - **the gate:** `make conformance` exits 0 only when every case ran fresh and matched, 2 when
>   anything was skipped;
> - **per-superblock delta-q / delta-lf, both lanes:** libaom delta streams are bit-exact on every
>   frame;
> - **block-level lossless from `LosslessArray[segment_id]`, both lanes:** libaom mixed-lossless streams
>   are bit-exact;
> - **the "segmentation" inter divergence:** it was the intra-in-inter `tx_depth` context ignoring inter
>   neighbours. libaom AQ streams with segmented inter frames are now bit-exact;
> - **temporal / copied segmentation:** `load_previous` (segment features and loop-filter deltas from the
>   primary reference), `PrevSegmentIds` + a per-slot `SavedSegmentIds`, the `seg_id_predicted` read, and
>   the copied map. libaom variance-AQ runs (copied map + inherited data), realtime cyclic-refresh runs
>   (`temporal_update` 1), rav1e (inherited features) and SVT-AV1 are bit-exact on every frame, and
>   `make conformance` is **114 / 0 / 0 / 0** — the first gate with non-libaom encoders. CAVEAT: libaom's
>   inheritance is semantically trivial (empty inherited features; its encoder never codes
>   `seg_id_predicted` = 1), so the p = 1 path is unit-witnessed only, and rav1e is the external
>   `load_previous` witness;
> - **the last two segment features:** the `SEG_LVL_ALT_LF_Y_V + i` deblock level (7.14.5) and the
>   `SEG_LVL_SKIP` skip force (5.11.11) on both lanes. Segmentation now gates nothing, and
>   `av1_seg_supported` is gone. libaom realtime ROI-skip streams (SKIP + ALT_LF -63, API-only) are
>   committed as `tests/repro/roi-skip-*` and bit-exact. CAVEAT: their ALT_LF is invisible (smooth skipped
>   copies), so the level add is unit-witnessed only;
> - **palette (screen-content tools) decodes on both lanes** (`src/av1_palette.cyr`): the stock default
>   `aomenc` encode of ordinary content, which libaom's detector marks as screen content, is bit-exact, as
>   are screen-tuned streams with chroma palettes and palettes inside inter frames. `allow_intrabc` still
>   rejects (0.8.4);
> - **quantizer matrices now REJECT** where one could apply (they decoded silently wrong): `make conformance`
>   is **142 / 4 known-gap / 0 / 0**, the 4 being the `qmon` frames held until roadmap 0.8.4 implements them;
>
> - **the cross-frame CDF follow-ons:** the context tile's CDFs are snapshotted (any `context_update_tile_id`,
>   not just 0), a show_existing KEY re-saves its CDFs and gm params into every slot, and the `REF0S` grid is
>   shared across tiles (tile >= 1 of an inter frame stored through an uninitialised pointer). libaom
>   2/4/2x2-tile, 128-SB multi-tile and frame-parallel streams are bit-exact: `make conformance` is
>   **196 / 4 known-gap / 0 / 0**. CAVEAT: no libaom config tried emits a show_existing KEY, so that save is
>   unit-witnessed only;
>
> - **the cdef fill loops are bounded** (`av1_cdef_fill`, both lanes): memory-safe on their own, no longer
>   only by the forced-partition invariant. Output-neutral: `make conformance` stays 196 / 4 / 0 / 0.
>
> Palette was pulled in from 0.8.4 so the acceptance line holds. What a stock encoder can still produce and
> drishti rejects needs a non-default flag: `--enable-qm=1` (quantizer matrices) and `--tune-content=screen`
> keyframes using intrabc, both 0.8.4.
>
> **0.8.3 shipped: "real streams in every shape"** (the roadmap table has the batch). **What it contains:**
> - **the streaming decoder** (`av1_decoder_*`, bite 1): `programs/conformance.cyr` decodes once per temporal
>   unit with no frame cap (the old 9-unit `CONF_MAX_FRAMES` prefix re-decode is gone) and writes the
>   `aomdec --rawvideo` layout as `build/conformance-out-<k>.yuv`; long GOPs and every published frame are scored;
> - **the superblock-grid decode allocation** (bite 2): the MI-grid allocation let a 128x128 intra block write
>   past the plane's border (a heap overflow), and trimmed an edge inter block's MC so 4 chroma rows picked the
>   4-tap filter (the filed 160x136 odd-MI divergence);
> - **the superres tap clamp** (bite 3): the 7.16 `maxX` is the MI-aligned width, so taps read the overhang;
> - **monochrome / 4:4:4 / 4:2:2** (bite 4) and **10/12-bit** (bite 7), gated with no decoder change; libaom's
>   monochrome `.md5`s checksum I420 with neutral chroma (`1 << (bd - 1)`);
> - **the `compound_idx` context** (bite 5): `fwd == bck` over the block's two references was a constant 0 since
>   0.7.77, which desynced `av1-1-b8-05-mv` and `--cpu-used=0` streams;
> - **the dimension sweep** (bite 6), which found OBMC's overlap still trimmed to the visible plane.
>
> CAVEAT: no encoder tried emits a `show_existing` KEY frame (libaom `--enable-fwd-kf` included; SVT-AV1's open
> GOP, gated as `svtopen_176x144`, shows INTRA_ONLY frames instead), so the full 7.21 reload is unit-witnessed
> only.
>
> **0.8.4 shipped: "every AV1 coding tool decodes"** (the roadmap table has the batch): intra block copy,
> quantizer matrices (the `qmon_*` case's 4 known gaps became matches), film-grain synthesis (it was silently
> skipped, not rejected), scalability / operating-point select + `drop_obu` (it decoded every layer, never
> rejected), and large-scale tile / `OBU_TILE_LIST` (also silently skipped before). The rejects left are deliberate
> and listed in the 0.8.4 CHANGELOG.
>
> **0.8.4 bites (cut 2026-11-15):** bite 1 = **quantizer matrices DONE**. `src/av1_qm.cyr` (42 modules) holds the
> packed fundamentals, expanded once by the 9.5.2 subsampling. `av1_dequant_block` / `av1_reconstruct_qm` apply
> step 1b, and both lanes pick the matrix per transform block via `av1_qm_matrix`. `scripts/refs/qm_ref.py` proves
> the table against the spec markdown and libaom. TRAP: libaom stores its table TRANSPOSED, so never copy it into
> the spec's `i * tw + j`. The 4 `qmon` known gaps decode, and 13 more QM cases plus two reproducers are gated:
> 2092 matched / 0 known-gap / 0 regressed / 0 skipped.
>
> Bite 2 = **film grain DONE**. Before it, every grain stream decoded GRAIN-FREE with no error (0/10 on both
> published grain vectors), and the docs had wrongly listed grain as a reject. Now:
> - every `film_grain_params` element is kept in a block in the frame header (`AV1FH_GRAIN`, `Av1FgOff`);
> - each slot saves a pointer to it (`AV1REF_SAVED_GRAIN`), loaded for `update_grain = 0` (seed kept) and for
>   `show_existing_frame`;
> - `src/av1_grain.cyr` (43 modules) synthesises 7.18.3 stripe by stripe onto the decoder's reused output frame;
>   `av1_decoder_emit` is the hook, and the DPB stays clean.
>
> `scripts/refs/grain_ref.py --crosscheck` validated the port against `aomdec --skip-film-grain` before it was
> trusted. 27 grain cases, three reproducers and both published grain vectors are gated: 2383 matched / 0 / 0 / 0.
> Grain's `clip_to_restricted_range` reads the newly stored `matrix_coefficients`.
>
> Bite 3 = **intra block copy DONE**. An `allow_intrabc` intra frame decodes on the INTER lane (an intrabc block is an
> inter block; its neighbours' contexts must see one):
> - `av1_intra_frame_mode_info_ibc` reads the keyframe syntax plus `use_intrabc`;
> - the DV is found by `find_mv_stack( 0 )` against `INTRA_FRAME` plus `av1_intrabc_default_pred`, read by
>   `av1_intrabc_read_dv` (`MV_INTRABC_CONTEXT`), and checked by `av1_intrabc_dv_valid` (`is_mv_valid` is enforced);
> - it predicts from the current frame, reading to the MI grid (`av1_mc_pred_block_ext`);
> - `Default_Intrabc_Cdf` grew the non-coefficient blob to 2518 words, and the bundle offsets shifted by 3.
>
> NOT EXTERNALLY WITNESSED: the MI-grid read extent and `MV_INTRABC_CONTEXT`. libaom never aims a DV into the
> overhang and never lets an inter frame inherit an intrabc keyframe's CDFs; both are pinned by unit tests.
> 14 intrabc cases and four reproducers are gated: 2425 matched / 0 / 0 / 0.
>
> Bite 4 = **large-scale tile DONE**. Before it, both OBU walks SKIPPED a tile list OBU without a word. Now the
> streaming decoder has a large-scale tile mode:
> - `av1_decoder_set_large_scale_tile` turns it on and `av1_decoder_set_anchor` supplies `AnchorFrames`;
> - in the mode a frame header is the camera header, kept but not decoded;
> - `src/av1_lst.cyr` (44 modules) decodes each tile list entry through `av1_frame_dec_tile` (split out of
>   `av1_frame_dec_group`). The anchor sits in `ref_frame_idx[ 0 ]` of a SCRATCH DPB, with that slot re-described in a
>   scratch copy of the reference metadata. Tiles decode with no CDF adaptation and no filters, and land in raster
>   order;
> - outside the mode a tile list is `DR_ERR_UNSUPPORTED` in both walks.
>
> TRAP: the frame grids are only spec-equivalent when FRESH. A list may decode the same tile window twice, and the
> second decode read the first's "decoded" markers and `CdefIdx`, failing with `DR_ERR_BOUNDS`.
> `av1_tile_grids_reset_window` resets the window before each entry. Any future "decode a tile again in one frame
> context" path needs the same.
>
> NOT EXTERNALLY WITNESSED: the scratch slot's re-description (the decoder's slot always holds a same-size anchor in
> real streams); a unit test makes it stale and checks the output is unchanged. libaom's lightfield tools (built in
> `ref/aom-build/examples`) need at least 4 anchors and output 64x64 8-bit 4:2:0 tiles only. Five configurations and
> two reproducers are gated: 2487 matched / 0 / 0 / 0.
>
> Bite 5 = **scalability DONE**. It never REJECTED: drishti decoded every layer whatever the operating point, which
> equals libaom at point 0 (it holds every layer in every libaom stream), so the published svc-L1T2 / L2T1 / L2T2
> vectors already matched. Now:
> - `av1_obu_in_operating_point` (5.3.1 `drop_obu`) runs in both OBU walks;
> - `av1_seq_choose_operating_point` returns the request, or 0 when the sequence has no such point, as libaom and
>   dav1d do;
> - `av1_decoder_set_operating_point` (0..31) takes effect at the next sequence header and is re-chosen at each one;
> - output is unchanged: a call's last shown frame, so a whole temporal unit gives its highest spatial layer in the
>   point and one layer packet per call gives each layer.
>
> TRAPS: aomdec's `%6` output names a file by its INPUT frame, so a dropped unit leaves a gap — pair by name, never
> by count. dav1d outputs EVERY layer by default (`--alllayers 1`): compare with `--alllayers 0` for whole temporal
> units. svc_encoder_rtc writes one IVF frame per layer packet; ffmpeg's `av1_frame_merge` regroups them byte for
> byte. libaom's published svc vectors code the base layer with NO extension header: never dropped, but no stream can
> show that clause (it reads as layer 0,0, which every point holds), so only the unit sweep witnesses it.
> Eight generated configurations at every operating point in two packings, the published vectors at every point, and
> two reproducers are gated: 3314 matched / 0 / 0 / 0. That completes 0.8.4's bite list.
>
> **Known-and-tracked at 0.8.3 / 0.8.4, RESOLVED in 0.8.6 bite 6:** the encode lane had never run at 128
> superblocks; it now does, gated by the `_s128` encode cases.

The **intra still-picture decode MILESTONE is COMPLETE (0.7.25)** — profile-0
AV1 keyframes decode end-to-end to pixels. Per-release history is in
[`CHANGELOG.md`](../../CHANGELOG.md); the current picture:

**Done — every AV1 decode primitive is in:** OBU/sequence/frame-header
parse; the multi-symbol adaptive-CDF arithmetic coder (dec + enc); the
**complete intra-prediction layer** (7.11.2 + 7.11.5 — DC/PAETH/SMOOTH,
full directional + edge filter/upsample, filter-intra, chroma-from-luma);
the inverse transform (7.13); dequantization (7.12.2) and the reconstruct
glue (7.12.3) — **first pixels** from a coefficient array; and the
**complete coefficient decode** — scan orders (5.11.41), level contexts
(8.3.2), all 7 default coeff CDF families, and the `coeffs()` reading loop
(5.11.39, decode + inverse encode) with an adaptive per-tile CDF context,
so a transform block decodes **end-to-end in both `disable_cdf_update`
modes** (round-trip tested).

**Done — the block/partition decode** (the 7-bite, leaf-to-root sequence
that reached a decoded keyframe, mapped by a multi-agent scoping pass;
scope + tables per bite are in the review transcript / CHANGELOG):

1. **non-coeff CDF tables** — `av1_noncoeffcdf.cyr` **[done 0.7.19]**
2. **mode-info reads** — `av1_modeinfo.cyr`: `intra_frame_mode_info` intra
   branch — `read_skip`, `intra_frame_y_mode` (above/left `Intra_Mode_Context`
   ctx), `uv_mode` (CfL-allowed selection), `read_cfl_alphas`, `angle_delta`
   (directional), `filter_intra` use/mode — decode + inverse encode +
   the `Av1ModeInfo` orchestrator, consuming the 0.7.19 CDFs. Shipped with
   the shared block-size conversion tables (Block_Width/Height,
   Mi_Width/Height_Log2, Num_4x4_*, Size_Group, Intra_Mode_Context,
   Subsampled_Size). Round-trip tested (both CDF modes + adaptive
   multi-block). The YModes/Skips neighbour grids are caller inputs, wired by
   the tile/frame loop (bite 7). **[done 0.7.20]**
3. **tx-size reads** — `av1_txsize.cyr`: `read_tx_size` / `tx_depth` symbol +
   its ctx (`(aboveW>=maxTxW)+(leftH>=maxTxH)`, neighbour-tx inputs) + the
   `maxTxDepth → Tx8/16/32/64` cdf dispatch; tables Max_Tx_Size_Rect /
   Max_Tx_Depth / Split_Tx_Size (+ av1_tx_width/height). Decode + inverse
   encode, round-trip tested (both CDF modes + adaptive). The InterTxSizes
   grid write is a caller concern (bite 5/7). **[done 0.7.21]**
4. **`compute_tx_type`** — `av1_txtype.cyr` spliced INTO
   `av1_coeffs_decode`/`_encode` (between all_zero and get_scan): retired the
   `PlaneTxType` caller-input; reads `intra_tx_type` (Set1/Set2 CDFs, ctx
   `[Tx_Size_Sqr][intraDir]`) + `get_tx_set` + `compute_tx_type`
   (`Mode_To_Txfm` for chroma). `Tx_Size_Sqr` moved to `av1_txsize`; coeffs
   take `cc`+`ncc`+`Av1TxTypeCtx` and return the computed tx type. Coeffs
   round-trip stayed green (DCT_DCT via `base_q=0` = byte-identical stream).
   **[done 0.7.22]**
5. **residual driver** — `av1_residual.cyr`: `residual()`/`transform_block()`
   (5.11.34/36) — per tx block, predict_intra → coeffs() → reconstruct() into
   a DrFrame; CfL (predict_chroma_from_luma) + MaxLumaW/H; the BlockDecoded
   availability grid (haveAboveRight/haveBelowLeft); get_tx_size; the Av1Tile +
   Av1Block decode contexts (populated by bite 7). A transform block decodes
   end-to-end to pixels; verified by concrete DC/skip/eob checks + a
   driver-vs-manual reconstruct consistency test. **[done 0.7.23]**
6. **`decode_partition` tree + `decode_block`** — `av1_partition.cyr`: the
   partition symbol/ctx + split_or_horz/vert synthesized CDFs +
   Partition_Subsize; all 10 partition types; per block mode-info → tx-size →
   residual + the MiSizes/YModes/Skips/InterTxSizes grid writes; paired encode
   lane. A full partition tree round-trips. The adversarial review caught +
   fixed an OOB MI-grid write for edge blocks on non-64-aligned frames.
   **[done 0.7.24]**
7. **tile/frame loop** — `av1_tile.cyr`: `decode_tile` (clear_above/left +
   the SB loop + clear_block_decoded_flags + decode_partition), the
   `av1_decode_intra_tile` driver (init the CDF contexts av1_ncdf_new +
   av1_ccdf_new with the base_q_idx bucket, init_symbol), + a paired encode
   driver — drives into a `DrFrame` = **first fully decoded keyframe**;
   verified by a 2-superblock varied-partition round-trip (both CDF modes).
   **[done 0.7.25 — MILESTONE close.]**

**The AV1 inter layer — NEARLY COMPLETE** (every MC geometry, motion mode, compound/masked form, interpolation filter and reference geometry is in (scaled-reference MC wired 0.7.110, BILINEAR 0.7.108); inter FRAMES decode end-to-end as of 0.7.119-0.7.125 (intra fork 0.7.122/123, segmentation 0.7.125); they still DIVERGE from an external reference (recon rounding E2b + entropy desync E2c) and delta-q/delta-lf reject; the
full list of what is now IN, in build order): the MC leaf kernels
(`put_8tap` 0.7.58, `emu_edge` 0.7.59), the **MC driver** that composes them
(`av1_mc_pred_block` 0.7.60 — single-ref/unscaled/translation-only/non-compound),
the **reference-frame buffer/DPB** (`av1_dpb.cyr` 0.7.61 — the 8-slot pixel
FrameStore + ref update 7.20 / loading 7.21 + the `av1_dpb_ref_frame` MC hook +
the `av1_decode_stream` multi-frame walk), the **MV-prediction foundation**
(`av1_mv.cyr` 0.7.62 — the `Av1Mv` representation + `av1_lower_mv_precision` 7.10.2.10
+ `av1_setup_global_mv` 7.10.2.1, the global-motion candidate), the **MV candidate
stack** (`av1_mv.cyr` 0.7.63 — `Av1MvStack` + `av1_mv_stack_add` search-stack dedup/
append 7.10.2.8/9 + the stable `av1_mv_stack_sort` 7.10.2.11 + `has_newmv`), and the
**spatial neighbour scans** (`av1_mv.cyr` 0.7.64 — `av1_mv_scan_row`/`_col`/`_point`
7.10.2.2/3/4 + `av1_add_ref_mv_candidate` 7.10.2.7 + the search-stack selection, reading
the `Av1MvCtx`/`Av1MiRec` grid), and the **`find_mv_stack` driver** (`av1_mv.cyr` 0.7.65 —
`av1_find_mv_stack` 7.10.2 + `av1_mv_extra_search`/`_add_extra` 7.10.2.12/13 +
`av1_mv_context_and_clamping` 7.10.2.14 + `av1_clamp_mv_row`/`_col`, the full candidate list
+ NewMv/RefMv/Zero/DRL contexts; temporal deferred), the **inter mode-info MV component decode**
(`av1_intermode.cyr` 0.7.66 — the MV CDF family + `av1_read_mv`/`_read_mv_component` 5.11.32 +
the paired encoder, turning the entropy stream + `PredMv` into a `Mv`), and the **single-prediction
inter mode reads** (`av1_intermode.cyr` 0.7.67 — `av1_read_inter_mode`/`_read_drl_idx`/
`av1_assign_mv_single` 5.11.32 + the New/Zero/Ref/Drl CDFs, composing the find_mv_stack contexts +
candidate stack + `read_mv` into a decoded inter YMode + Mv), the **reference-selection reads**
(`av1_intermode.cyr` 0.7.68 — `av1_read_is_inter` 5.11.30 + `av1_read_single_ref` 5.11.25 + the
Is_Inter/Single_Ref CDFs, decoding the single `RefFrame[0]`), the **compound reference path**
(`av1_intermode.cyr` 0.7.69 — `av1_read_comp_mode` + `av1_read_compound_ref` 5.11.25 + the Comp_Mode/
Comp_Ref_Type/Comp_Ref/Comp_Bwd_Ref/Uni_Comp_Ref CDFs, decoding all 16 compound reference pairs), and
the **compound mode path** (`av1_intermode.cyr` 0.7.70 — `av1_read_compound_mode` + `av1_get_mode` +
`av1_assign_mv_compound` 5.11.32 + the Compound_Mode CDF, the two-list mode/MV decode), the **interp
filter + motion mode reads** (`av1_intermode.cyr` 0.7.71 — `av1_read_interp_filter` 5.11.30 +
`av1_read_motion_mode`/`av1_read_use_obmc` 5.11.27 + the Interp_Filter/Motion_Mode/Use_Obmc CDFs), and the
**inter-intra reads** (`av1_intermode.cyr` 0.7.72 — `av1_read_interintra`/`_interintra_mode`/
`_wedge_interintra`/`_wedge_index` 5.11.28 + the new av1_iicdf blob of Inter_Intra/Inter_Intra_Mode/
Wedge_Inter_Intra/Wedge_Index CDFs) are in, as are read_compound_type (0.7.73), the MI-grid population
(0.7.74), every neighbour CDF context (0.7.75-0.7.77), the interintra/interp gating orchestrators (0.7.78)
the warp samples (0.7.79), the full read_motion_mode gating driver + is_scaled (0.7.80), the
read_ref_frames dispatcher + seg_feature_active (0.7.81) and THE 5.11.23 ORCHESTRATOR itself
(inter_block_mode_info, 0.7.82) — the complete per-block inter mode-info decode is ONE CALL now.
inter_frame_mode_info (5.11.15, 0.7.83), the inter tile decode (0.7.84+), the temporal-MV arc (0.7.102–104),
compound (0.7.87–90), inter-intra (0.7.91–92), and all four warp forms + OBMC (0.7.93–106) are ALL now in.
What is NOT in: **scaled-reference/BILINEAR MC** (the last inter-prediction track — a scaled ref uses a
scaled MV + a BILINEAR filter, spec 7.11.3.3); plus film-grain synthesis; then conformance + the encode-lane
completion. (In-loop filters — deblocking,
CDEF, loop restoration — plus superres and 10/12-bit are already complete.) The deferred,
feature-gated pieces (128×128 SBs, palette, intrabc, segmentation, active
delta-q/lf, frame-end CDF save/average, the non-skip residual-encode lane)
fold in with the inter / conformance work. (`get_filter_type` was completed
in 0.7.26.)

Full per-codec arc plan + the audit/freeze arcs in
[`roadmap.md`](roadmap.md). Nothing else in flight.

## Working rhythm

A release is a batch of bites with one stated outcome ([roadmap](roadmap.md), § *How releases are cut*). Each bite is one coherent
piece: derived from the standard (the section cited beside the code, two implementations read beside it) → written in a flat module
with its family's prefix, wired into `src/main.cyr` **and** `cyrius.cyml [lib].modules` in dependency order → given known answers by a
port of the standard's text in `scripts/refs/`, never by the Cyrius → broken on purpose, a fault at a time, until the suites see
what matters → committed locally where the user has allowed it. A fresh review comes before the cut, and the cut goes by
[`docs/guides/releasing.md`](../guides/releasing.md). **The user pushes, tags, and starts each release.** Large tables are generated
out of the standard's text and held to it by the gate, never typed.
