# 0004 — Rate control: a reservoir plan over drishti's own rate curves, integer only

**Status**: Accepted
**Date**: 2026-12-04

## Context

0.8.10's outcome is a target bitrate hit across CBR, VBR and CQ. Bite 2 made each picture's qindex settable and
measured libaom's one-pass AOM_Q ladder not to pay, so the controller starts from one qindex for every frame. drishti
encodes one picture at a time with no lookahead (`av1_encoder_encode`): the controller is one-pass.

Two implementations were read in full:
- **libaom** (`av1/encoder/ratectrl.c`, one pass). It models bits per macroblock as k × factor / q, with one
  correction factor per frame type, damped toward each frame's measured ratio. CBR steers q by the buffer level, with
  limits on how far q moves per frame. One-pass VBR with no lookahead targets each frame's share of the bitrate and
  never corrects for what earlier frames overspent: `vbr_rate_correction` needs first-pass statistics.
- **rav1e** (`src/rate.rs`, from Theora and Daala; integer throughout). It models log2 bits as a scale plus log2
  pixels minus an exponent times log2 q, per frame type, with exponents fitted by regression. Its plan picks the
  quantizer at which the next N frames, key frames included, are predicted to spend exactly the reservoir: N frames'
  share plus whatever is left over. A second-order Bessel follower tracks the scale. The base quantizer moves at most
  ±25% a frame, and the first frame of each type is encoded twice, a trial to calibrate the model.

Measured before choosing (176x144, aomenc 3.15.3, `--passes=1 --lag-in-frames=0`): libaom's good-quality VBR missed
its target by −62% to +70% across three clips and five targets. Its realtime CBR came within about 10% at 200 to 800
kb/s, on a 77-picture natural clip and on 33-picture clips at middle targets. (Corrected in bite 5, below: the
natural clip first measured was garbled.)

drishti's own rate curves were measured too: three sources (natural pictures, a testsrc2 pan, a mandelbrot pan) at
sixteen qindices, deciding nothing, motion and references, and everything. **They are not power laws.** The exponent of
bits ∝ step^−e runs from about 0.5 at small steps to 1.3 at large ones, on every clip and both frame types. That is
neither libaom's 1 nor one rav1e exponent.

## Decision

**drishti's controller is rav1e's reservoir plan over a model fitted to drishti's own curves, integer only
(`src/av1_rc.cyr`; `AV1ENC_RC_VBR`).**

- **The model.** log2 bits = S[t] + log2 pixels + B[t]·L + C[t]·L², L the log2 of the quantizer step normalized to 8
  bits. B and C (curvature about −0.08 for both types) were fitted by least squares over every measured curve, with
  one offset per clip. Only the scale S adapts. A single shape fits all three decide levels to within 0.25 log2 RMS;
  the clip-to-clip spread, up to 1.5 log2, is what S absorbs.
- **The plan (rav1e).** Each frame's qindex is the one at which the model predicts the pictures still to come to cost
  their share of the target plus the bits not yet spent. When the clip's length is known (`av1_encoder_encode_ivf`
  tells it), the window is the clip's rest, so a known clip is planned to its end (two seconds at most since 0.11.8). Otherwise it is two seconds'
  worth. The closer of the two qindices around the budget wins (libaom's `find_closest_qindex_by_rate`).
- **The trial (rav1e).** Nothing measures a clip before its first picture, and the key frame's prior was off by up to
  1.3 log2. So the key frame is coded once at the prior's choice, the model is calibrated on its size, and it is coded
  again at the qindex then chosen. A key frame refreshes every reference slot, so nothing of the trial survives. A
  fixed encoder at the same qindex codes it byte for byte the same.
- **The follower (rav1e).** After the first inter frame, which moves halfway from its prior, the inter scale goes
  through rav1e's Bessel follower, its delay growing from 10 frames to 30. A first-order update at a gain of 1/4
  followed noise. Simulated over the measured curves, the follower steadies q by about a quarter (0.089 log2 a
  picture against 0.116), its worst miss +1.85% against +1.25%. (Bite 3 reported it halving the jitter of a
  four-picture cycle on the natural clip; that cycle was the garbled clip's, bite 5.)
- **The step (rav1e).** An inter frame's quantizer step stays within 5/4 of the last frame's. Without the clamp, the
  last frames of a known clip pay off everything owed and q spikes, by up to 2.6 log2 on a 17-picture clip.
- **One qindex for all frame types** (bite 2's measurement).
- **Integers only.** log2 and exp2 are in Q16, the Bessel follower in Q24 as rav1e's. `scripts/refs/rc_ref.py` writes
  the controller out again from this design and agrees with the Cyrius exactly. Its `--replay` predicts every frame's
  qindex of a stream from the stream's own sizes and the trial. `make conformance` holds each rate-controlled stream to
  that, and to its target.

## Consequences

- **Positive** — on real encodes (176x144, 64 pictures, motion and references decided) every target from 100 to
  1600 kb/s came within 2.2% on natural pictures and within 0.5% on the two pans (bite 5's figures), and the key
  frame lands at the inter frames' qindex. A target out
  of reach pins the qindex range's bound, which is visible in the stream. The controller is deterministic and
  replayable: a stream proves its own qindices.
- **Negative** — the last frame of a clip has no frame after it to absorb its miss. Where single frames vary a lot,
  that miss is the clip's: up to 4.2% over 12 pictures at 176x144 deciding everything, and +11.3% over 32 pictures of
  a 64x48 pan at 120 kb/s, where q falls to the range's bottom and the model's prediction with it. On natural
  pictures, whose scene cuts cost more than predicted while cheap surprises are smaller, debt builds through a clip
  and the 5/4 step keeps the last pictures from repaying all of it: +2.1% over 64 pictures at 1600 kb/s. The trial
  costs one extra key-frame encode per clip. The model's shape is drishti's encoder's today: a change that bends the
  rate curves (palette, intra block copy) may want a refit. The step clamp trades the last fraction of a short clip's
  accuracy for steadier quality.
- **Neutral** — the window, the follower's delays, the step and the gains are named constants.

## CBR and CQ (bite 4, 2026-12-04)

The same plan, one rule each (`AV1ENC_RC_CBR`, `AV1ENC_RC_CQ`):
- **CBR keeps libaom's leaky bucket.** The buffer starts `initial_ms` full and holds at most `size_ms`; the defaults
  are libaom's 4000 and 6000. Each picture takes its bits and the channel adds a picture's share. The plan steers the
  buffer back to its start, and whatever the channel brings past the size is lost. When the clip's length is not
  told, the window is the buffer's length in pictures.
- **CBR's hard limit** (after rav1e's): after the plan's choice, the qindex rises, past the step clamp if it must,
  until the picture's prediction is at most half the buffer's fullness. A picture twice its prediction then still
  fits. libaom has no such limit: it lets its worst quality climb as the buffer falls.
- **CQ is libaom's AOM_CQ**: VBR with a floor at the encoder's qindex. Where the floor binds, the target becomes a
  ceiling.

Measured before building (libaom 3.15.3 one pass, no lookahead): libaom's CBR streams never underflow its own model
at reachable targets, and over 33 pictures their rate is up to 25% off, spent from the 4 s it starts with. Measured
after (drishti, 64 pictures, motion and references decided) on the two pans: no buffer underflowed, through 6 s, 1 s
or 250 ms. Untold, as a stream, the buffer's reserve is spent and repaid over the buffer's length, not the clip's.
Bite 4's natural-picture figures, and its finding that no buffer ran dry, came from the garbled clip: on real
natural pictures a 250 ms buffer ran dry at scene cuts (bite 5, below).

## Bite 5 (2026-12-04): the natural clip, the refit, and the recode

**The error.** Bites 3 and 4 measured "natural pictures" on libaom's `av1-1-b8-02-allintra` decoded at 352x288 and
read unscaled as 176x144: every picture was four strips of one frame. Three of the twelve curves the model is fitted
to came from it, as did every natural figure the two bites published and the natural clip of the libaom comparison.
The conformance `_nat` cases scale their source and were never affected. The real source is itself a montage of short
shots, a scene cut every 3 to 6 pictures.

**The refit.** The three curves measured again on the source scaled; the same least-squares fit gives C (−5757,
−5928), B (10870, 3126), S0 105131, KI −7956, at a fit within 0.25 log2 RMS. On real encodes it is equal or slightly
better than bite 3's constants on every clip and measure.

**The recode.** On real natural pictures a 250 ms CBR buffer ran dry at every target, always at a scene cut: a cut
coded as an inter frame of intra blocks costs three times or more its prediction, past the hard limit's margin of
twice. So the encoder measures each CBR picture before it keeps it, and codes again one that would run the buffer dry,
at the smallest qindex whose prediction FROM THAT ATTEMPT (its size moved along the model's shape) is at most half the
fullness (`av1_rc_recode_q`), up to eight attempts. Each attempt starts from the state the first did, nothing of a
discarded one is kept (the reference update runs only on the attempt kept), and a discarded attempt teaches the
controller nothing. The attempts are reported (`av1_encoder_rc_recode`), and `rc_ref.py --replay` replays them.

- **Why a recode, not a wider margin.** A margin of three or four times the prediction would cost every picture of
  every clip quality, to cover the few that are cuts; and no margin bounds a cut's cost. The recode costs a second
  encode of the pictures that need it: on natural pictures through 250 ms, one a clip.
- **Why not detect cuts first.** libaom's real-time CBR detects a scene change from the source and raises its
  qindex before coding it (`av1_encodedframe_overshoot_cbr`). drishti has no source detector, and the coded size is
  the measure the buffer cares about. libaom's good-quality recode loop is the same idea as drishti's
  (`encode_with_recode_loop`: a frame over its size limit coded again higher).
- **Measured:** no buffer runs dry at any target, through 6 s, 1 s or 250 ms, told or untold; on natural pictures
  through 250 ms one picture a clip is recoded, a cut, at about half its first size, and the lowest fullness is 1 to
  12 ms. Nothing else is recoded. Told, CBR's rate comes within 2.3% on natural pictures and 0.5% on the pans; untold
  through 6 s a 64-picture natural clip comes in 14% to 21% over, its reserve spent over the buffer's length and its
  cuts' debt besides.

## Key frames (bite 6, 2026-12-05)

Key frames after the first ([ADR 0005](0005-scene-cuts-by-the-encoders-own-rd-comparison.md)) reach the plan two
ways. The interval's are foreseen: the window counts them (`av1_rc_window_keys`, as rav1e's `guess_frame_subtypes`
does; rav1e also ends its window at the last of them, drishti keeps it whole). A scene cut's is not: the controller
chose an inter frame's qindex for it, so it stays an inter frame to the controller (coded again by CBR, learned and
counted as one), and only the interval is counted from it (`av1_rc_key_restart`). Learning those as key frames took
the cost of cuts out of the inter scale, which bite 5 measured carries it: the montage through CBR missed its target
by 5.35%, now 2.50%. `rc_ref.py --replay` replays both.

## Alternatives considered

- **libaom's one-pass controller.** In VBR it never repays what it overspends without first-pass statistics, which
  is the −62% to +70% measured above. Its CBR is a buffer heuristic built around realtime speed features and doubles.
- **rav1e's model as it is.** A power law per type, with exponents chosen by bits-per-pixel class from rav1e's
  regression. drishti's curves bend: one exponent mispredicts at both ends of the range.
- **A second adaptive parameter (the slope).** Too noisy to track from one measurement a frame.
- **Repaying debt over a minimum span** (not the clip's rest). On 64 pictures it cut the end spike at a cost of up to
  2% in rate. On 17 pictures it cost 12%.

## Amendment (0.9.7): the controller is every family's

H.264's encoder needed the same thing AV1's had: a one-pass plan with no lookahead over a model of its own rate curves.
Its curves were measured (five clips, eighteen QPs, three decide levels) and the quadratic fits them too, with other
coefficients. So the controller moved to the core as `src/rc.cyr` (`dr_rc_*`, where this record says `av1_rc_*`), instead
of being written a second time. What differs is data: the log2 step of each quantizer index, the model's constants and the
step an inter frame may take (`dr_rc_set_step`, `dr_rc_set_model`). AV1's stay in `src/av1_rc.cyr`, whose functions with a
bit depth bind them. ADR 0001 keeps the entropy coders apart because their overlap was never proved; here it was the
whole of the code.

Three things were added for H.264:

- **A limit on the next picture's bits, in any mode** (`dr_rc_set_limit`): what the level allows it. It works as CBR's
  buffer does, and with it when there are both: the pick keeps the prediction under half of it, the recode codes a
  picture past it again. AV1's encoder sets none.
- **The lesson apart from the account** (`dr_rc_learn`, `dr_rc_spend`; `dr_rc_update` is both). AV1's encoder learns the
  attempt it keeps. H.264's learned that too at first, and a review found CBR through a tenth of a second stuck at a
  fifth of its target for good: the attempt kept is coarser than its reference, comes out far smaller than its QP says
  of the clip, and the next picture's QP was then too low again, every picture coded twice. H.264's now learns the first
  attempt and spends the last. AV1's does not have the fault (the same clips through the same buffers: 88% to 99% of
  the target, at most 4 pictures of 48 recoded), its indices being finer, and stays as it was measured.
- **A buffer that survives a change** (0.9.7's reviews; AV1's too). The bits off target are a buffer's fullness only
  against the start they are counted from. A new target or size moved that start: at a tenth of the bitrate a full buffer
  read as deep in debt (191 pictures frozen) or as twenty times its size (a picture of five seconds' bits). Now it
  keeps the bits it holds, up to its new size, and CBR entered from another mode begins as it starts.
- **The step per family.** rav1e's 5/4 is 2 QPs here and answers a cut slowly: over a montage of four unlike scenes
  the rate came 14% to 39% over the target with 2, 0% to 9% with 3, within 1.1% (7% at the lowest rate) with 6, and no
  better with 10 or 51. On steady footage all are equal, so H.264 has 6, a doubling. AV1 keeps 5/4: its encoder answers a
  cut with a key frame (ADR 0005), and its figures were measured with it.

**Why the level's limits have a way out that always works.** They are part of what `level_idc` claims (A.3.1), and a
higher QP alone cannot promise them: all-intra noise at level 1's own bitrate does not fit at QP 51. So the last resort
codes nothing: a P picture of P_Skip alone is its reference again, a key frame of DC prediction alone is 8 bits a
macroblock and some 40 bytes of parameter sets and headers. That fits what arrives between two pictures at every size
of level 1 at its fastest rate, where it is tightest (3,648 sizes and rates, 46 bits to spare at the least), if A.3.1's
two buffers are kept apart: the parameter sets count in the whole stream's (1200 MaxBR), not in the slices' (1000). openh264's encoder answers the same case by leaving the picture out; a repeated one keeps the
picture count, so a caller's timestamps stay its own.

**A picture over the level at a fixed QP is no debt.** The buffer was first carried below empty after one, so a target
set later froze the picture until the channel had made up whatever the fixed QP had spent, 20 seconds in a review's
case. The standard was broken by that picture and freezing does not mend it; the count begins anew after it.

## Amendment (0.11.8): VP8 and VP9

Both encoders take the controller as it is, with the log2 steps of their indices and models fitted to 21 curves each of their own (seven clips,
three decide levels: 0.19 and 0.25 log2 RMS for VP8's key and inter frames, 0.27 and 0.34 for VP9's), and an inter frame's step within a doubling, as
H.264's. What is new:

- **One picture, attempt by attempt, is the controller's** (`dr_rc_open`, `dr_rc_again`), not written again in each encoder. AV1's and H.264's
  encoders keep their own loops, which were measured with them. The lesson is the first attempt's, as H.264's.
- **The trial may be an inter frame.** A target set in the middle of a stream measures the clip by the next picture, whatever it is.
- **The last resort.** VP8 and VP9 have no levels, so CBR's buffer is all that limits a picture. One that no index makes small enough is the picture
  before it again: in VP8 a frame of skipped macroblocks without the loop filter, in VP9 the byte of `show_existing_frame`, which changes nothing of a
  decoder's state.
- **A key frame is finer than the plan's index**, by two thirds of a doubling of the step, and by less where key frames come close to one another. Bite 2 of
  0.8.10 and 0.9.4 found a finer key frame not to pay on average in AV1 and H.264; in VP8 it does. Over eight clips of real footage, 33 pictures each, at four
  indices, five strengths: 4.4% fewer bits at two thirds, 10 to 19% where little moves, 1 to 3% more where all does. What decides it is how much
  of a picture's error the next one has, which was measured too; but one constant has nearly all of the gain.
- **Golden pictures are not.** The same grid for a golden picture every eight frames: the best strength for each clip and each index, known beforehand,
  would save 0.65%. So there is no such type in the controller.
- **A frame ahead of its turn is a type of its own** (`DRRC_AHEAD`): its scale is learned apart, it is three quarters of a doubling finer than the plan, its bits are
  counted in the plan beside those of the pictures, and the channel brings nothing for it. (Against half a doubling, which was the first guess, three quarters save 1.7% over eight clips, a whole one 1.6%
  and nothing at all costs 10% over four.) It leaves eleven bytes of CBR's buffer, for what is shown with it takes that much at least; without them a chunk ran the buffer dry by 16 bits (the release's review).
  Until it is shown, no picture is coded finer than it: those before it are predicted from it and cost little, so the plan's model takes a finer index for cheap, and it is not. Two seconds of a scene that stands
  still ended 18% over their target by one picture of 30,000 bits, the last but one, and end 3% under it with the rule. It saves 2.1% over the eight clips, 11.9% of that one.
- **VP9's encoder looks ahead by itself** (`vp9_encoder_set_lookahead`), so the decision above ("no lookahead") holds for the controller alone: it still learns of a picture when it is coded. The last
  picture of every group of eight is coded ahead. Of 56 groups of eight pictures in eight clips, coded both ways and compared at equal error, 40 took fewer bits so. Nine took over 10% more: five of them in the
  one clip that is a fade, which lost in every one of its groups, up to 64%; three the first groups of their clips, 17 to 24%; and one more. In the fade the light changes: 98 to 100% of a picture's 16x16 blocks go the same way, against 76% at the hardest cut and about half elsewhere. That is the whole of the test (`vp9_look_light`).

Two rules changed for every family (the release's review, with long clips):

- **A new target takes over two seconds of the account at most** in VBR and CQ, of savings as of debts. The bits off the old one were carried over as they were. Where the old target had been out of reach they were worth many seconds of the new
  one: after 2 Mb/s, 20 kb/s were overspent twentyfold for as long as anybody looked. Nothing of the account at all was the first repair, and worse: a caller who
  sets a target before every picture, a little other each time, then never paid a debt, and came to five times the target. CBR's buffer keeps what it holds.
- **The window is two seconds at most**, the length told or not. It was the clip's rest where that was told, so a debt was paid back over all of it; with key frames that nobody foresees, at scenes, every one of
  them added to a debt that was never due. Of a clip told to have 20,000 pictures the first 480, a scene every 12, 24 and 48 pictures: 137%, 119% and 108% of the target; with two seconds 104%, 101% and 99%. In
  clips of 150 to 360 pictures (VP8, eight lengths, squared error times bits) two seconds are 17% better than none where a scene comes every 12 pictures and 31% where one comes every three, at every length;
  four seconds 4% worse and 12% better, ten 4% and 1% better. In steady footage they all are the same within 0.5%. What it costs: where a still half comes before a moving one, 7 to 12% more error, for less of what
  the still half saved is left. A told length still counts at the end, where the window shrinks with the pictures and the bits come out even. CBR, where the length is not told, looks as far as its buffer, as before.

Three rules were changed by the P(-1) pass (0.11.10), for these two families alone:

- **The scale has no momentum** (`dr_rc_lesson`). The follower is of the second order: after its input turns it goes on for some frames the way it went. Where a picture's bits fall much faster with the index than the model says,
  that and the plan drove each other on: of a still picture with a sensor's noise at 30 kb/s (64x64) one picture had 200 bits and another 3,000, the index between 15 and 31 in VP8, every nine pictures, for as long as 1,200 pictures were
  looked at. Now the follower's last two outputs are made one before each frame, and nothing stays of the way it went. In four such stills of 800 pictures the index moves 0.4 to 0.9 a picture behind the 400th, where it moved 1.8 to 3.6.
  The release's first repair, to hold the scale between what it was and what the last frame measures, is as steady, but it follows what most frames measure and not their mean: where a picture stays for three to ten pictures (an
  animation, a screen; 24 clips of 240 pictures, each at three targets, the length told) the one that has bits was hardly heard, and the debt fell due at the end: 0.9 dB less at equal rate than before it, 1.3 dB in the last second. Without
  momentum those clips are as they were. What that costs: a clip that gets harder picture by picture is followed later (VP8, eight clips of 120 pictures: 0.4% more bits at equal quality, 2.1% in the worst).
  (A clip of steady noise whose length is told still ends a little over its target, 0.35% at 240 pictures and 1.2% at 60: its last picture alone has one share left, goes far finer by the model's slope, and takes 2.4 to 4.7.)
- **The index of the hidden picture holds those before it only as long as the plan is the same.** A target raised twentyfold in the middle of a group changed nothing until its end; nor did another mode, a wider range or
  a lower floor. A target with up to an eighth more bits is the same plan: who sets another before every picture, by 2%, ended up to 9% of the target above who sets one.
- **Nothing is measured by a picture that is there already, and nothing is coded ahead before there is a measure.** A target that came just before such a showing had 128 bits for its trial, and 37 pictures' bits went into one frame.

And one that was noted at 0.11.9: a hidden picture that is left out is no frame, so the next one's step is counted from the one before it. Tried and left: to learn nothing of the showings of hidden pictures, which are a
few bytes each and pull the scale down in every group. The index swings less then, and the eight clips take 0.9% more bits.

What it comes to, eight clips of 60 pictures, each at four targets, the length told: VP8 within 1.2% (0.11.10); VP9, as measured at 0.11.8, 0.4% off on
average and 1.3% at most, 1.3% on average where it looks ahead (most on the clip of cuts, 5.7% under at 0.11.10). vpxenc's two passes, same targets: 5.1% on average.
At equal quality drishti's VP8 takes 1.1% fewer bits than they do and its VP9 10.8% fewer (`scripts/vpx-bd.py`; the gates hold both to it).
