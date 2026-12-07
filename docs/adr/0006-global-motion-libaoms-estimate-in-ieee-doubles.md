# 0006 — Global motion: libaom's estimate, in IEEE doubles

**Status**: Accepted
**Date**: 2026-12-06

## Context

The spec decides no global motion. A frame header codes a model for each reference (5.9.24), and every GLOBALMV
block of 8x8 or more off a reference whose model is ROTZOOM or AFFINE is warped by it (7.11.3.1). drishti has decoded
global motion since 0.7 and its header writer codes every model type, but until 0.8.10 bite 12 its encoder coded the
identity everywhere.

Bite 9 measured what that costs on libaom. Given back to a libaom that departs from its good quality speed 6 as
drishti does, global motion is worth −1.16% BD-rate on average over six natural clips, and −3.66% on a bus pan. It
was the last departure the measurement named.

Three things make this a real choice.

**Which estimate.** An encoder has to find the model. libaom's default method (`default_global_motion_method`) is
DIS optical flow (`aom_dsp/flow_estimation/disflow.c`). It builds a luma pyramid, finds FAST-9 corners, computes a
coarse-to-fine flow field, takes each corner's correspondence from it, fits ROTZOOM by RANSAC, and keeps a fit when
the warp's error over the inliers' blocks is far enough under the identity's for its rate. The older method matches
corners by correlation instead of flow, and so do rav1e's and SVT-AV1's own methods. A transcription of libaom's
default is what bite 9 measured, and libaom's compiled code can serve as its known answer.

**Floating point.** libaom computes the flow, the least-squares fits, RANSAC's errors and the error ratio in IEEE
doubles. Everything drishti computed before this bite is in integers, including the rate controller (ADR 0004).

**What is kept.** libaom keeps a model on its error advantage alone, with no RD test.

## Decision

**drishti estimates global motion as libaom's good quality speed 6 does, transcribed in IEEE doubles in libaom's
order of operations, and keeps a model as libaom does.**

- **The arithmetic.** libaom's computation uses only +, −, ×, ÷, comparisons, fabs, floor and rint (half to even),
  and IEEE 754 defines each of these exactly: one correctly rounded result. Cyrius's f64 builtins compute those same
  results on the same bit patterns. This was probed against Python's IEEE doubles: `f64_round` is `rint`, `f64_floor`
  is `floor` on infinities, NaN and −0 too, and `f64_to` truncates. libaom's release build (`-O3 -std=c11`) contracts
  no multiply-add, so a transcription that keeps libaom's order is bit-exact. `gm_ref.py --libaom` shows it is,
  stage by stage, against libaom's compiled C (run with `AOM_SIMD_CAPS_MASK=0`). Outside int32's range, which no real
  fit reaches, libaom's x86 build turns a double into INT32_MIN and wraps its int32 subtraction. drishti does the
  same, explicitly.
- **Deterministic on every target.** None of the operations used depends on the platform: Cyrius's polyfilled
  functions (exp, log, sin) are not used, and the conversions are explicit. A stream drishti encodes is the same on
  any machine.
- **The estimate.** It follows libaom's speed-6 settings and libaom's references for a frame no ARF boosts: at most the
  nearest two, stopping at the first that keeps no model. A kept model is ROTZOOM; libaom searches no other type.
  drishti's references are those its inter decision tries, each frame once. libaom disables duplicate references the
  same way.
- **No RD test.** A model is coded when libaom's test keeps it. Each block then chooses GLOBALMV, warped by it, by RD
  as it chooses every mode. Coding a picture twice to test the model would double the inter frames' time, for a
  decision every block already makes.
- **Once a picture.** The models are estimated on the first header built for an inter picture, and set on every header
  built for it after that (the rate controller's recodes). They do not depend on the qindex.

### What was measured

Deciding what the acceptance gate decides (32243711: everything but intra block copy and scene cuts) against the
same without global motion (15466495), qindex 40 to 200, BD-rate (`rdcase`'s arithmetic):

| clip | drishti's global motion | libaom's, given back to it (bite 9) |
|---|---|---|
| trees, 176x144, six pictures (the acceptance clip) | −1.20% | −1.09% |
| bus pan, 352x288, four pictures | −2.78% | −3.66% |
| soccer, 352x288, two pictures | 0.00% (no model kept) | 0.00% |
| testsrc2 panned, 176x144, six pictures | −0.55% | — |
| the acceptance clip's first picture turned and zoomed more each picture | −14.69% | — |

drishti gains about what libaom gains where both were measured, and gains most where the motion is a camera's.

## Consequences

- **Positive** — the encoder codes the last tool bite 9 measured, as libaom would, and the stream is known to equal
  what libaom's own estimate decides wherever drishti feeds it the same pictures.
- **Positive** — every stage has a known answer from libaom's compiled code, not from a reading of it.
- **Negative** — drishti now has floating-point code. It is confined to `src/av1_enc_gm.cyr`, which uses only the
  exactly rounded operations, and any change to it must keep libaom's order of operations: reordering a sum changes
  the bits. The suite pins every double the transcription computes.
- **Negative** — the estimate costs time on every inter picture with the bit: two pyramids, a flow field and RANSAC
  per reference tried.
- **Neutral** — libaom's real encoder dispatches SIMD versions of the flow and resize functions, which need not equal
  the C versions bit for bit. drishti's estimate is libaom's C estimate. It is not necessarily what an `aomenc`
  binary computes on a machine with AVX2.

## Alternatives considered

- **An integer estimator of drishti's own** (block motion vectors fitted by integer least squares, say). It is
  deterministic without any floating-point argument, but it has no known answer and it is not what bite 9 measured:
  its gains would need measuring from nothing.
- **libaom's feature-matching method** (corner correlation, `corner_match.c`). It is also in doubles (it uses sqrt), it
  is not libaom's default, and libaom's comments note that DIS flow is faster and better "in practically all cases".
- **Keeping a model by RD** (coding the picture with and without it). This is bite 8's choice for intra block copy,
  where one flag turns three filters off for the whole frame. Here every block already chooses, and the
  error-advantage test already weighs the model's rate.
