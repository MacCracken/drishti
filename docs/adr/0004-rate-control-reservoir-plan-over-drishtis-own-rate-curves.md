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
its target by −62% to +152% across three clips and five targets. Its realtime CBR came within ±5% on a 156-picture
clip at 200 to 800 kb/s, and within about 10% on 33-picture clips at middle targets.

drishti's own rate curves were measured too: three sources (natural, a testsrc2 pan, a mandelbrot pan) at sixteen
qindices, deciding nothing, motion and references, and everything. **They are not power laws.** The exponent of
bits ∝ step^−e runs from about 0.5 at small steps to 1.3 at large ones, on every clip and both frame types. That is
neither libaom's 1 nor one rav1e exponent.

## Decision

**drishti's controller is rav1e's reservoir plan over a model fitted to drishti's own curves, integer only
(`src/av1_rc.cyr`; `AV1ENC_RC_VBR`).**

- **The model.** log2 bits = S[t] + log2 pixels + B[t]·L + C[t]·L², L the log2 of the quantizer step normalized to 8
  bits. B and C (curvature about −0.08 for both types) were fitted by least squares over every measured curve, with
  one offset per clip. Only the scale S adapts. A single shape fits all three decide levels to within 0.26 log2 RMS;
  the clip-to-clip spread, up to 1.5 log2, is what S absorbs.
- **The plan (rav1e).** Each frame's qindex is the one at which the model predicts the pictures still to come to cost
  their share of the target plus the bits not yet spent. When the clip's length is known (`av1_encoder_encode_ivf`
  tells it), the window is the clip's rest, so a known clip is planned to its end. Otherwise it is two seconds'
  worth. The closer of the two qindices around the budget wins (libaom's `find_closest_qindex_by_rate`).
- **The trial (rav1e).** Nothing measures a clip before its first picture, and the key frame's prior was off by up to
  1.3 log2. So the key frame is coded once at the prior's choice, the model is calibrated on its size, and it is coded
  again at the qindex then chosen. A key frame refreshes every reference slot, so nothing of the trial survives. A
  fixed encoder at the same qindex codes it byte for byte the same.
- **The follower (rav1e).** After the first inter frame, which moves halfway from its prior, the inter scale goes
  through rav1e's Bessel follower, its delay growing from 10 frames to 30. A first-order update at a gain of 1/4
  followed noise. On the natural clip q tracked a four-picture complexity cycle frame by frame. The follower halved
  the q jitter at the same accuracy.
- **The step (rav1e).** An inter frame's quantizer step stays within 5/4 of the last frame's. Without the clamp, the
  last frames of a known clip pay off everything owed and q spikes, by up to 2.6 log2 on a 17-picture clip.
- **One qindex for all frame types** (bite 2's measurement).
- **Integers only.** log2 and exp2 are in Q16, the Bessel follower in Q24 as rav1e's. `scripts/refs/rc_ref.py` writes
  the controller out again from this design and agrees with the Cyrius exactly. Its `--replay` predicts every frame's
  qindex of a stream from the stream's own sizes and the trial. `make conformance` holds each rate-controlled stream to
  that, and to its target.

## Consequences

- **Positive** — on real encodes (176x144, 64 pictures, motion and references decided) every reachable target from
  100 to 1600 kb/s came within 0.9% on three clips, and the key frame lands at the inter frames' qindex. A target out
  of reach pins the qindex range's bound, which is visible in the stream. The controller is deterministic and
  replayable: a stream proves its own qindices.
- **Negative** — the last frame of a clip has no frame after it to absorb its miss. Where single frames vary a lot,
  that miss is the clip's: up to about 5% on 12 to 32 pictures deciding everything, where frames come in at 0.1 to
  2.8 times their prediction. The trial costs one extra key-frame encode per clip. The model's shape is drishti's
  encoder's today: a change that bends the rate curves (palette, intra block copy) may want a refit. The step clamp
  trades the last fraction of a short clip's accuracy for steadier quality.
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
after (drishti, 64 pictures, motion and references decided): no buffer underflowed at any reachable target, with 6 s,
1 s and 250 ms buffers. Told the clip's length, the rate came within 0.9%. Untold, as a stream, it came within 2.3%
through a 250 ms buffer, 4.2% through 1 s and 8.9% through 6 s: the buffer's reserve is spent and repaid over the
buffer's own length, not the clip's.

## Alternatives considered

- **libaom's one-pass controller.** In VBR it never repays what it overspends without first-pass statistics, which
  is the −62% to +152% measured above. Its CBR is a buffer heuristic built around realtime speed features and doubles.
- **rav1e's model as it is.** A power law per type, with exponents chosen by bits-per-pixel class from rav1e's
  regression. drishti's curves bend: one exponent mispredicts at both ends of the range.
- **A second adaptive parameter (the slope).** Too noisy to track from one measurement a frame.
- **Repaying debt over a minimum span** (not the clip's rest). On 64 pictures it cut the end spike at a cost of up to
  2% in rate. On 17 pictures it cost 12%.
