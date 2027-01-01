# 0005 — Scene cuts: the encoder's own RD comparison, not a source detector

**Status**: Accepted
**Date**: 2026-12-05

## Context

Until 0.8.10 bite 6 drishti coded one key frame, the first picture; every other picture was an inter frame. A scene
cut was coded as an inter frame of intra blocks (with `AV1ENC_DECIDE_INTRA`), and from bite 5 a CBR picture that
would run the buffer dry at a cut was coded again at a higher qindex.

Bite 6 adds key frames after the first: an interval, a forced key frame, and a key frame at a scene cut. The first two
are mechanics (libaom and rav1e both have them). The third is a decision, and there are three ways to make it:
- **a source detector** — libaom's real-time encoder measures a sum of absolute differences between the source and
  the last source (`av1_rc_scene_detection_onepass_rt`), but only to adjust rate control: it places no key frame;
  rav1e's fast detector compares downscaled pictures against an adaptive threshold, on its lookahead;
- **first-pass statistics** — libaom's two-pass and lookahead encoders test each picture as a key frame candidate from
  intra and inter error ratios (`test_candidate_kf`); rav1e's standard detector estimates intra and inter costs on a
  lookahead;
- **the encoder's own decision** — code the picture both ways and keep the cheaper.

drishti has no lookahead and codes one picture at a time.

### What was measured

Key frames at the cuts against the encoder as it was, by encoding the clip whole against split at every cut (at a fixed
qindex a split is exactly a key frame there, its sequence header and restarted order hints included), 176x144, qindex
60 to 220, BD-rate:

| clip | cuts | decide 255 | deciding everything |
|---|---|---|---|
| natural montage (`av1-1-b8-02-allintra`, 39 pictures) | 11 | −5.78% | −3.59% |
| Big Buck Bunny, window A (60 pictures) | 1 | −3.83% | −1.64% |
| Big Buck Bunny, window B (40 pictures) | 1 | −2.79% | −1.27% |

At a cut the key frame codes the picture itself at about the same rate — often fewer bytes — and 10 to 15% less
squared error than an inter frame of intra blocks; every picture after it refers to the new scene alone. Deciding
everything, the inter frames' own tools close part of that gap, and the gain is smaller.

A key frame where there is no cut costs (Butterfly, 64 pictures of continuous natural motion): every 16 pictures
+0.65% at decide 255 and +3.18% deciding everything; every 32, −0.33% and +0.64%.

An inter frame's share of intra cells, read off the decoded streams, separates cuts from everything else: 0.71 to 1.00
at every cut, at decide 255, 511 and 767; at most 0.42 elsewhere on continuous motion, and up to 0.92 on the montage's
fastest motion within a shot.

## Decision

**A scene cut is the encoder's own RD decision.** With `AV1ENC_DECIDE_KEYFRAME` (and `AV1ENC_DECIDE_INTRA`, without
which an inter frame has no intra blocks), a picture coded as an inter frame of which at least half the area its
search coded intra is coded again as a key frame at the same qindex; both attempts' pictures are filtered, and the key
frame is kept when its RD cost — libaom's RDCOST over the whole picture at the inter frames' multiplier — is strictly
lower.

- The half says only when to try: the RD cost decides. A threshold on intra share misses no cut measured (every one is
  above 0.7) and tries few pictures that are not cuts; one that is tried and is not a cut keeps its inter frame unless
  a key frame truly codes it better.
- The share is the coded inter frame's own: every encode `make conformance` runs holds the encoder's count to the
  cells the decoder reads intra (`enc-check`'s `icells_eq`). The first version read a grid the inter frames' partition
  search had written into, and under-counted the very cuts it was for (the CHANGELOG's bite 6 fix).
- It needs no source statistic, no threshold on a sum of differences, and no lookahead.
- It costs one more attempt's time and memory at the pictures it tries (a key frame is cheaper to code than an inter
  frame deciding everything).
- The decoder's frame end is split in two (`av1_frame_dec_filter`, `av1_frame_dec_save`) so both attempts' pictures
  can be compared before one is kept: only the kept attempt saves into the reference slots.

Measured against the same encoder without it (176x144, qindex 60 to 220, BD-rate):

| clip | decide 255 | deciding everything |
|---|---|---|
| natural montage | −5.90% | −3.68% |
| Big Buck Bunny, window A | −3.83% (the cut kept, nothing else tried: the split's streams) | −1.91% (at qindex 220 the inter frame kept) |
| Big Buck Bunny, window B | −2.79% (the same) | −1.27% (the split's streams) |
| Butterfly | nothing tried: every stream byte for byte the same | nothing tried |

**To the rate controller a cut kept as a key frame is the inter frame it chose a qindex for**: it codes again (CBR),
learns and counts as one, and only the interval restarts there (`av1_rc_key_restart`, `dr_rc_key_restart` in
`src/rc.cyr` since 0.9.7: ADR 0004's amendment). Learning those pictures as key
frames instead took the cost of cuts out of the inter scale, which bite 5 measured carries it, and on the montage
through CBR a target was missed by 5.35%; now by 2.50%.

**The interval and the forced key frame are libaom's one-pass rules** (`set_key_frame`): a key frame for the first
picture, one forced (`av1_encoder_force_key`, libaom's `FRAMEFLAGS_KEY`), and one `av1_encoder_set_key_interval`
pictures after the last key frame of either kind. The default is none after the first, so every stream before bite 6
is unchanged; libaom's `kf_max_dist` defaults to 9999, rav1e's maximum interval to 240. What the encoder counts by
picture restarts at every key frame, as libaom's `frame_number` does: the order hint, the reference ring and GOLDEN's
interval, the AOM_Q ladder's `delta_rate`; and the sequence header goes in front of every key frame, as libaom's
`av1_pack_bitstream` writes it. The plan counts the interval's key frames in its window, as rav1e's
`guess_frame_subtypes` does.

## Consequences

- At a cut, deciding the cut gains 2.79% to 5.90% at decide 255 and 1.27% to 3.68% deciding everything; where there
  is no cut nothing is tried (Butterfly: every stream byte for byte the same).
- A clip of short shots gets many key frames (the montage: 14 to 16 after the first in 39 pictures at decide 255, 11
  to 14 deciding everything), each a place a decoder may start.
- An encoder told an interval puts a key frame there whatever the content: every 16 pictures costs +0.65% at decide
  255 and +3.18% deciding everything; every 32, about nothing and +0.64%.
- The gate depends on intra blocks: without `AV1ENC_DECIDE_INTRA` no picture is tried.
- A picture the encoder tries holds both attempts' working memory in that call (ADR 0003's arena, until the call
  ends).

## Alternatives considered

- **A source detector** (libaom real-time's SAD, rav1e's fast mode): a threshold on content, which fast motion and
  cuts overlap on (the montage's mean absolute difference: 32 within a shot, 33 at a cut); and it decides without
  knowing what either coding costs.
- **Always trying a key frame**: no gate at all, but a second encode of every picture.
- **Learning a cut's key frame as a key frame** (the first version): measured to miss a CBR target by 5.35% on the
  montage.
- **rav1e's window ending at its last key frame**: drishti keeps the whole window; a window cut short before each key
  frame swings the qindex at the end of every group, as it does at the end of a clip.

## Amendment (0.11.8): VP8 and VP9

The same decision in both encoders (`VP8ENC_DECIDE_SCENE`, `VP9ENC_DECIDE_SCENE`), with two differences.

- **Fifteen sixteenths, not a half.** At the four cuts of a montage 94% to 100% of an inter frame's macroblocks come out intra. In a fade towards black,
  at fine indices, up to 93% do: with a threshold of a half such pictures were tried, some won by their own cost, and the clip lost 10% for the references and
  the probabilities that a key frame throws away. Nothing else came near.
- **To the controller it is a new beginning**, not the inter frame it chose an index for. AV1 found that to miss its target by more; here it is the other way: the
  follower takes ten pictures and more to believe in another scene, the index went from 29 to 88 and back within a montage of 60 pictures, and the clip took
  9% more bits for the same quality. The key frame, coded at the inter frame's index, is the trial of the new scene (`dr_rc_scene`); the bits off target stay.

At a fixed index the decision itself is worth little in either codec (-0.3% and +0.4% on the montage): it is the controller that gains by it, and a player that can
begin there.
