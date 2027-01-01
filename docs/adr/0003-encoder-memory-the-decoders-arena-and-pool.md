# 0003 — Encoder memory: the decoder's arena and pool, and output valid until the next call

**Status**: Accepted
**Date**: 2026-12-03

## Context

[ADR 0002](0002-decoder-memory-frame-arena-and-pool.md) bounded the streaming decoder's memory in 0.8.5. The encoder
(`av1_encoder_new` / `av1_encoder_encode`, 0.8.8) was left out: every frame it coded took its memory from the stdlib
bump allocator, which never frees. Measured at 0.8.10's start, an encoder grew by about 1.5 MB a frame at 176x144
deciding nothing, 3.2 MB at 352x288, and 7.7 to 28 MB a frame, still rising, deciding everything. Rate control
(roadmap 0.8.10) needs long clips, and a 30-frame CIF clip deciding everything would have taken gigabytes.

The encoder runs the decoder's per-frame machinery: `av1_frame_dec_new`, a tile, the frame end
(`av1_frame_dec_finish`) and the 7.20 reference update (`av1_dpb_update`). Since 0.8.5 that machinery already
distinguishes memory that dies with its frame from memory that outlives it. Only the encoder's own escapes were
unmarked:
- the sequence header, made from the first picture;
- the two block arenas `av1_enc_new` created for every frame, whose chunks come straight from the global allocator.

The 0.8.9 CI failure added urgency. The OOM sweeps re-ran whole encodes in one process, and the encoder's leak took
one suite to 40 GB.

## Decision

**An encoder serves each frame's working memory from its own arena and its frames from its own pool, exactly as the
streaming decoder does, and what it returns is valid until its next call.**

- **One frame per call.** Every `av1_encoder_encode` call codes one frame, so the frame start is the start of the
  call (`av1_encoder_frame_start`). The pool is swept and the eight reference slots' frames are rooted. The arena is
  rewound, and so are the block and candidate arenas. The whole call is scoped to the arena (`dr_alloc_scope`) and
  the pool (`dr_frame_pool_use`), which are restored on every return.
- **Kept memory.** These outlive frames:
  - the encoder's record, reference state, DPB, arenas and pool (`av1_encoder_new`, under `dr_persist`);
  - the sequence header, copied into `AV1E_SEQBUF`;
  - the slots' saved blocks, which are the decoder's own copies already.
- **The block arenas belong to the encoder.** `av1_enc_new` now takes them as arguments instead of making two
  per frame.
- **The output contract.** The temporal unit and the reconstruction are valid until the next call on the same
  encoder, refused or not. A caller that keeps them copies them: `dr_frame_clone` for a frame. `av1_encode_ivf`
  returns all its reconstructions, so it copies each one. `av1_encode_keyframe` makes an encoder for one call, so its
  output is never reclaimed.

## Consequences

- **Positive** — an encoder's memory is bounded. A clip settles once the reference ring holds distinct frames and the
  arena reaches its high-water mark: by the sixth picture at 176x144 with motion and references, and by the eighth
  deciding everything. After that, frames take nothing from the global allocator. Streams are byte-identical:
  the md5 anchors hold, and so does every encoder case of `make conformance`. A test section holds the bound for
  three configurations.
- **Negative** — every allocation is zeroed by the arena. Bump memory came back zero for free, and large scratch buffers
  that a small picture barely touches used to stay virtual. A real encode does not pay for it. Deciding everything at
  176x144 over three pictures takes 36.2 s against 0.8.9's 37.8 s, because the arena reuses memory the leaking allocator
  kept taking fresh. The test suites do pay: their OOM sweeps create thousands of short-lived encoders, and `av1_enc`'s
  sweeps peaked at 11 GB until each run was forked. A missed escape is a silent wrong stream, not a crash. So seven of the
  encoder suites run poisoned (0xA5 at every reset; `av1_enc`, `_key`, `_inter`, `_lr`, `_comp`, `_mm`, `_rc`), and so do
  `enc-check` in `make conformance` and the encoder fuzz harness. A poisoned reset first filled its arena's whole chain.
  The search rewinds its arenas at every trial, so that made a poisoned encode a third slower (47.5 s). Now a reset fills
  only what was handed out since the last one (35.8 s). The OOM sweeps run unpoisoned: they witness failure codes, not
  lifetimes. Callers that kept output across calls had to change: the suites' run helpers now copy what they keep.
- **Neutral** — the frame arena's high-water mark includes per-frame scratch sized for the worst case (block records,
  level storage, partition nodes). Holding that scratch in the encoder instead would shrink both the mark and the
  zeroing.

## Bite 6 (2026-12-05): two attempts in one call

A picture tried as a scene cut ([ADR 0005](0005-scene-cuts-by-the-encoders-own-rd-comparison.md)) is coded twice in
one call, as an inter frame and as a key frame, and both attempts' frames and scratch stay in the call's arena until
the next call rewinds it; a CBR recode after it adds its own. The bound still holds per call. The allocation-failure
sweep in `tests/av1_enc_key.tcyr` runs through a trial, and every failure is `DR_ERR_OOM`.

## Alternatives considered

- **Copy every output into fresh memory** (keep the old contract). That costs a frame copy and a temporal-unit copy
  per call, from the global allocator. The leak would stay, only smaller.
- **An unbounded mode for tests.** The suites would then test an encoder that consumers do not use. Poisoning the
  real one is the stronger check.
- **Arenas per frame without a pool.** The reconstruction, CDEF and loop-restoration frames are a frame's largest
  allocations, and the reference slots must keep some of them. Without a pool, each would need a whole-frame copy into
  a slot-owned buffer.

## Amendment (0.8.12): the bound is per encoder

The bound holds per encoder. The one-shot calls (`av1_encode_keyframe`, `av1_encode_ivf`, `av1_encode_keyframe_ivf`)
each make an encoder, and each call keeps it; a caller coding many pictures uses one encoder (`av1_encoder_force_key`
for independent key frames, byte for byte the one-shot's units). Measured: with every decision but the partition
searches, plus CBR and a key frame interval, the bound holds through scene-cut trials (`tests/av1_enc_rc.tcyr`
`test_rc_memory_bound`). The audit found the frame arena's chain growing at scene-cut trials with the partition
searches added, against 0.8.11's arena (a new chunk linked in front of one too small); 0.8.12 bite 3 replaces a
too-small chunk with one at least twice its size, which bounds that growth to a doubling series per chain position.
Measured after it, deciding everything (CBR, a key frame every 5, a 32x32 clip with a new scene every 7th picture,
poisoned): the encoder still takes chunks at the first scene-cut trials it meets (pictures 7, 14 and 35: 3.7, 4.2 and
2.1 MB), and the same 42 pictures coded a second time through the same encoder take nothing. The footprint is what the
largest frame's trials need, reached once; it is not reached by the fifth to eighth picture of every clip.

## Amendment (0.9.4 to 0.9.7): H.264's encoder

The same model, simpler, since H.264's encoder makes a picture in one place. Each call rewinds the encoder's one arena
(the bits, the NAL units, the access unit returned) and sweeps its frame pool, whose roots are the source given (it may be
the last call's reconstruction) and the reference pictures held. Kept for good: the encoder's record, its parameter
sets, the macroblock records, the last picture's vectors, the rate controller, and the filtered planes of as many
references as have been searched at once. Rate control codes a picture several times in one call (0.9.7): every attempt
writes the same reconstruction frame and the same bit writer, and its access unit comes from the call's arena, so the
arena settles at the most attempts' units a call has made. `tests/h264_rate.tcyr` `test_memory` holds that.

## Amendment (0.11.5): VP8's encoder

The same again, over a decoder of its own (`Vp8Dec`): its pool has the reconstruction and the pictures referred to, four
frames when each of the three is another one. Kept for good besides: the source in whole macroblocks and a picture the
loop filter is tried on, a record of 96 bytes and 800 bytes of levels for each macroblock (a frame is decided before it
is written, for its probabilities stand in front of what is read by them), the last picture's vectors. That is less than
22 bytes a luma sample of whole macroblocks. A call's arena has the bool encoders' buffers, which double, and the frame
that is returned: at most ten times the longest frame. `make conformance-vp8` holds every clip of its section `enc` to
the sum, and `tests/vp8_enc.tcyr` that nothing is taken once the pictures referred to have all been different.

## Amendment (0.11.6 to 0.11.8): VP9's encoder

The same over a `Vp9Dec`. Kept for good, for each luma sample of whole superblocks of 64x64: six bytes, the source and a
picture that the loop filter is tried on; 3.2 of levels; 1.8 of records; and three for each picture in the pool, which
are five, the last, the golden one, the one before it, the key frame (a key frame goes into all eight slots, and nothing
takes its place in the upper ones) and the one that is made. That is 26 bytes, 29 where pictures are coded ahead of their
turn, and three more for each picture of a lookahead's group; and less than a megabyte whatever the size. (Measured at
0.11.9, 24 pictures of 640x384 and of 1280x768: 25.97 bytes for each further sample, 52.97 with groups of eight.) A call's
arena has what VP8's has, twice where it makes two frames.

## Amendment (0.11.10): a picture that is tried as a key frame

Until 0.11.10 a picture that came out intra, and was tried as a key frame, was coded a third time by VP8's and by VP9's
encoder where the key frame cost more. What it was as an inter frame is kept now while the key frame is made: its records,
in the call's arena (0.4 bytes a sample in VP8, 0.9 in VP9), and its picture, one more in the pool from the first such
trial on. So the bounds that `make conformance-vp8` and `-vp9` hold every clip to are 25 bytes a luma sample for VP8 and 33
for VP9, beside what does not grow with the picture and the frames that a call makes: ten times the longest one for VP9,
twelve for VP8 (noise of 512x512 at index 10 takes ten and two fifths).
