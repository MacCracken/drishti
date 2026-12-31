# 0002 — Decoder memory: a frame arena and a frame pool, not per-object freeing

**Status**: Accepted
**Date**: 2026-11-15

## Context

drishti allocates from the Cyrius stdlib allocator, a bump allocator with no `free`. That was harmless while
drishti decoded a frame or two per process. It is not harmless for a streaming decoder. 0.8.5 measured every
decoded frame allocating ~35–60 bytes per pixel that nothing ever reclaimed: ~5.7 MB for a 352x288 frame, which
extrapolates to ~100 MB for a 1080p one. The allocations were tiles, MI grids, CDF contexts, per-block records, the
reconstruction and its CDEF, loop-restoration and upscaled copies. A long or large stream ends in a real out-of-memory.

Almost all of that memory is dead once its frame is decoded. A few things outlive the frame:
- the reconstructed frames the reference slots hold;
- the blocks the slots save (motion field, CDF bundle, segmentation map, film-grain parameters);
- the sequence header, the camera header in large-scale tile mode, and the shown frame until the caller reads it;
- the lazily-built tables and persistent scratch.

Before 0.8.5 those were pointers into the same never-freed memory, so nothing had to know which was which.

## Decision

**A streaming decoder serves each frame's working memory from an arena it rewinds at every frame start, takes its
frames from a pool it sweeps at every frame start, and keeps only what outlives a frame.**

- **The arena.** `dr_alloc` is the one allocation funnel (0.8.5 bite 7). While `av1_decoder_decode` runs it is
  scoped to the decoder's `DrArena`. The arena is a chain of chunks that `dr_arena_reset` rewinds, keeping the chain,
  so a stream settles at its high-water mark. Allocations are zeroed, as fresh bump memory always was.
- **The frame pool.** While the pool is active, `dr_frame_new` takes from the decoder's `DrFramePool`. At each frame
  start the decoder sweeps it, then roots what it still holds: the eight reference slots, the last decoded and last
  shown frames, the anchors, and the grain output. A free frame whose plane buffers are large enough is laid out
  again and zeroed; H.265's are not (0.10.7), for a picture of its is output or referred to only when every CTU of it
  was decoded, which writes every sample.
- **Kept memory.** What outlives a frame is allocated with `dr_alloc_keep` or inside
  `dr_persist_begin` / `dr_persist_end`.
- **Slot copies.** A reference slot's saved blocks are the slot's own copies, made at the save. They used to be
  pointers to the frame decoder's buffers.

The returned frame is valid until the next `av1_decoder_decode` call on the same decoder.

## Consequences

- **Positive** — a decoder's memory is bounded. Every committed reproducer, fed four times through one decoder,
  takes no bytes from the global allocator after its second pass (`make conformance`, "the memory bound"). The
  bound needs no `free` and no ownership tracking at ~200 allocation sites: only the escapes are marked, and they
  were few.
- **Negative** — every allocation that outlives a frame must be kept. One that is not is a use-after-reset: a
  silent wrong picture, not a crash. `make conformance` poisons the arena at every reset (0xA5) and checks every
  output against its reference, so a missed escape shows as an md5 mismatch. Mutation testing confirmed it for each
  root and each copy. The returned frame's lifetime shortens from "for ever" to "until the next call", which is an
  API contract change. Saving copies costs a memcpy per refreshed slot: 63 KB for a CDF bundle, more for a
  segmentation map.
- **Neutral** — the arena's high-water mark includes per-block scratch that could be persistent (as CDEF, deblocking
  and loop restoration's became in bite 7); hoisting the rest would shrink it. The one-shot entry points
  are not bounded: `av1_decode_frame` and `av1_decode_obus` take from the global allocator, and `av1_decode_stream`
  builds and abandons a decoder per call (see the amendment); the streaming decoder is the bounded API.

## Alternatives considered

- **A real allocator with `free`** (a free list, or refcounting). Every one of ~200 allocation sites would need a
  matching release on every path, error paths included. drishti's error paths abandon records by design, so every
  error path would have to be rewritten. That is a large, error-prone change for no benefit over freeing a whole
  frame at once.
- **`alloc_reset` per frame** (the stdlib's whole-heap reset). It also frees the decoder, the lazily-built tables
  and the application's own memory.
- **Two arenas, alternating per frame.** An object would then survive exactly one extra frame. But a single
  `av1_decoder_decode` call can span several frames (a hidden frame plus a shown one, or two spatial layers). The
  OBU iterator, the shown frame and the sequence header would die mid-call.
- **Frames copied into slot-owned buffers, no pool.** That means a whole-frame copy per refreshed slot (eight on a
  keyframe), where the pool costs nothing beyond its sweep.
- **Persistent per-block scratch alone** (bite 7's approach). It bounds only the per-block allocations. The
  frame-sized ones (frames, grids, CDF contexts) dominate, and they are per frame by nature.

## Amendment (0.8.12): what the bound covers

The 0.8.12 audit found four ways a stream could still grow a decoder for ever. Each is closed inside the model above: reuse, geometric regrowth, and scratch rewound sooner.

- **Growing frame sizes.** The pool reused a free frame only when every plane buffer already fit, else it registered a new one; the arena linked a new chunk in front of one too small. A stream whose frame size grows (each coded video sequence may pick one) kept the sum of every size it had seen. Now a free pooled frame that is IDLE (neither taken nor held for `DR_FPOOL_IDLE`, 2, sweeps) is regrown for a larger request with its plane count: each plane buffer too small is replaced by one of at least twice its capacity. A too-small arena chunk is replaced by one at least twice its size. What growth abandons is a doubling series per pooled frame and per chain position, under twice the final size. Only idle frames are regrown: regrowing a frame the last frames used left a smaller request without one, and streams that mix frame sizes then took up to six passes through one decoder to settle (the memory-bound gate requires two). The film grain context's stripe buffers grow geometrically too, and only for the planes a frame has.
- **OBUs while a frame header waits.** Nothing rewinds the arena while a FRAME_HEADER waits for its tile groups. The OBU walk allocated a record and a bit reader per OBU, and every sequence header and large-scale-tile camera header allocated its parse, so padding or repeated headers grew the arena without bound. The walk now allocates nothing: the record is the iterator's own. The header parses are released as soon as the decoder holds its own copy.
- **Per-tile state.** A tile's CDF families, symbol decoder and scratch (~160-300 KB) are dead once it is decoded, but the arena kept every tile's until the frame ended: a 4096-tile frame needed a 1.95 GB arena. Every tile after the frame's first (the first owns the frame's shared grids) is now released once decoded, in a tile group and in a tile list. The tile-group table is made once a frame, and each group's own parse is released.
- These releases are a scoped rewind of the arena, `dr_arena_mark` / `dr_arena_release`: everything allocated since the mark is dead after the release, and it is poisoned when poisoning is on, as at a reset. It is the frame start's rewind applied to a shorter span, not new ownership. Whatever must outlive the span is either allocated before the mark (the frame's saved CDF context is allocated before the tile it snapshots) or copied out (the headers).

The decision stands. "A long stream settles at a fixed footprint" now means: the footprint its largest frames need (under twice that while sizes keep growing), whatever number of OBUs, tiles or tile groups its frames carry.

## Amendment (0.9.3): the H.264 decoder

`h264_decoder_*` follows the decision, with three differences its stream allows.

- **Two arenas, alternating per unit.** Rejected above for AV1, where one call can span several frames. An H.264 push is
  one NAL unit, and exactly one thing outlives it: the last slice's header, which the next slice's picture boundary and
  the finished picture's marking read. So the arena that does not hold that header is always free to rewind. A unit
  that is not a slice uses the same spare arena and leaves the header where it is.
- **The parameter-set store owns its sets.** 32 SPS and 256 PPS buffers of a fixed size, each made at its id's first
  set and overwritten by later ones; a set is parsed in the arena and copied, with its scaling lists and
  offset_for_ref_frame, only once it parsed whole.
- **The pool's size is bounded by the standard, not by slots.** The DPB holds what the SPS asks, at most 696,320
  macroblocks (Table A-1's largest MaxDpbMbs). It is not held to the declared level's: streams that understate it exist.
  Since 0.9.8 a picture the DPB gives up may wait a little longer for `max_num_reorder_frames` pictures (16 at most) to
  gather (`h264_dpb_settle`). Those count too: the DPB and the pictures so held together stay within the same 696,320
  macroblocks, and the bound is what it was.

What grows (the macroblock records, a slot's motion, and since 0.9.8 the pool's frames: `dr_frame_pool_set_most`) grows to
at least twice its size, up to the largest picture. But a frame freed at a size change is not regrown at once and has a
new one beside it, so a stream whose pictures change size can take more than its largest size alone needs. The worst found
is a stream of eleven sizes up to 544 x 256 macroblocks, 170 pictures: 5.07 GB allocated against 1.02 GB for the largest
size alone, five times (5.81 GB before the pool's frames had that limit; the 0.9.3 cut's review had seen 2.8 GB from three
sizes). It is bounded, but no figure here is a proven maximum.
`h264_decoder_set_frame_size_limit` is the caller's bound, and a caller with untrusted streams should set it. The
gate is `make conformance-h264`'s `memory` section and `fx_passes` in `tests/h264_dec.tcyr`: three passes through one
decoder, poisoned, the third equal to the reference and taking no memory.

## Amendment (0.10.2): the H.265 decoder

`h265_decoder_*` follows the decision as H.264's does, and is simpler in one place: one arena, rewound at every unit,
for a slice segment's header, which outlives its unit, has two buffers of its own that take turns.

- **The buffer is held to the largest any level has.** A.4.2 gives a level's picture buffer by the picture's size: 6
  pictures of the level's largest, or up to 16 smaller ones. The most luma samples that comes to is 855,638,016
  (`H265DPB_MOST`; level 7.2, six pictures of 142,606,336), 2.57 GB of frames. A stream whose SPS asks for more is
  `DR_ERR_OVERSIZE` before anything is taken. It is not held to its own level's, which streams understate. Before the
  0.10.2 cut's review it was not held at all: 78 KB of stream took 3.43 GB.
- **What a caller leaves counts too.** Pictures that are ready and not taken keep their frames, 17 of the largest size
  at most, or 64 (`h265_dpb_room`); a push beyond that is `DR_ERR_OVERSIZE`.
- **Growth is H.264's**, and so is its price: the grids, the filter's lines, the parameter sets' buffers and the pool's frames
  grow to twice their size at least, up to the largest picture or the caller's limit
  (`h265_decoder_set_frame_size_limit`). A stream whose pictures change size has taken 3.36 times what its largest alone
  needs, the worst a random search over sizes found. That is no proven maximum.

**With P and B slices (0.10.3)** three things are kept beside the frames: the motion of the picture being decoded, 12
bytes for 4x4 luma samples; what the edges between its units need, 14 bytes for 8x8 with what was there before; and
for each picture a later one may take vectors from, 16 bytes for 16x16, in its slot (`H265MV_STORES`, none where the
SPS has no temporal prediction). Measured on 1024x1024 and more: 4.1 bytes a luma sample for a decoder with one
picture, and 3.06 for each further one it holds, 3 of them the frame; 53 bytes a luma sample with all 17. The search
over sizes was repeated and found 3.21 times. The bound above was not one until this release: a picture whose
reference picture set is predicted from another could keep 16 pictures whatever the SPS had asked for, and 7 KB of
8192x8192 took 3.56 GB. What a picture keeps is now held to what the SPS asked for (C.4, 6; `h265_dpb_begin`): the
same stream ends at its second picture, at 271 MB.

One picture of 16384x16384 took 1.08 GB by itself (849 MB in 0.10.2), so here too the frame size limit is what bounds an
untrusted stream.
The witnesses are in `tests/h265_dec.tcyr`: every stream of the suite through one decoder twice, the second time
poisoned, takes no memory, and every allocation fails in turn.

**A bound with a proof (0.10.5).** Until now the H.265 decoder's memory had figures found by searching. For a caller
that calls `h265_decoder_output` after each push until it gives 0, it is less than 245 bytes a luma sample of the
largest picture, 528 a sample of its width, four times the longest NAL unit, and 2 MB, whatever sizes come in what
order and however often the caller changes its limit:

- **19 frames at most.** The pool makes one only when no free frame fits and none is idle, that is when every frame is
  held now, or was held or taken when the last picture began. What was held then is in the buffer's 17 slots (what
  became ready since came out of them), and one more was taken: 18, and the new one.
- **Each less than four of the largest picture's**, 3 bytes a sample, with all that its growth left behind. A buffer
  is replaced only when it is smaller than a picture, by one at least twice its size: the last is less than twice the
  largest picture, the one before it less than once, and those before that less than once together. 19 times 4 times 3
  are 228 bytes a sample. So the frames are not told the caller's limit, as they were in this release's first form: a
  limit set to each stream's own size, as from a container's header, stopped every growth there, and 64 streams of
  slowly rising sizes took 632 bytes a sample.
- **The grids** grow by the same rule: 0.75 bytes a sample of vectors and references, 0.22 for the filters, a 16-byte
  record for 16x16 samples in each slot, and 28 bytes a CTB, four times each: some 14 where a picture's sides are not
  multiples of 16. The filter's lines are 132 bytes a sample of width, and a unit's working memory is as long as the
  unit, both with the same factor. The parameter sets have two buffers each at most.

The worst that searches over patterns of sizes find is 18 frames and 64 of the largest picture in them, where the
proof has 19 and 76 (`test_bound` in `tests/h265_dpb.tcyr` comes to 59); the 147 conformance streams take 4 to 56
bytes a sample, and none takes a byte more the third time through one decoder, what it frees poisoned (the gate's
`decode`). **A caller that leaves pictures where they are** adds them to that: one that takes a single picture after
each unit had 33 frames at the worst found. A push is refused when 64 are ready, or more than 17 of the
largest size; one unit may make 17 ready.

**The largest picture is the caller's to say**, and where it does not it is the largest of any level that has a limit,
142,606,336 luma samples (level 7.2), as H.264's is its standard's; until 0.10.5 it was 16384x16384. Level 8.5 has
none (A.4.1): who wants such a stream sets a higher limit. By the bound the default is 35 GB, and one picture of it
takes 580 MB, for 14 KB of stream: a caller with untrusted streams sets `h265_decoder_set_frame_size_limit`. For the
samples of 1920x1088 the bound is 523 MB (a picture of so many may be 16384 wide); a stream of that size with 17
pictures takes 111 MB.

The one-shot entry points: `av1_decode_frame` and `av1_decode_obus` take from the global allocator. `av1_decode_obus` is the streaming decoder's walk over `av1_decoder_new_unbounded`, a decoder with no arena or pool. `av1_decode_stream` builds a whole (bounded) decoder per call and abandons it. Each keeps everything it took, for good: they are for tests and one-off decodes.

## Amendment (0.11.4): a bound with a proof for VP9

The VP9 decoder takes less than 140 bytes for each luma sample of the largest picture in 4:2:0, 272 in 4:4:4, 4 for each of a row,
and 128 KB, whatever sizes come in what order. The picture is counted in whole superblocks of 64x64, as it is made.

- **11 frames at most.** The pool makes one only when no free frame fits and none is idle, that is when every frame is held now, or was
  held or taken when the last picture began. What was held then is in the eight slots or is the picture that is to come out, and one
  more was taken: ten; and the new one.
- **Each less than four of the largest picture's**, as for H.265 (0.10.5): what is replaced was too small for a picture, by one at least twice its
  size. 11 times 4 times two bytes are 88 for each sample of a plane: 132 for one of luma in 4:2:0, 264 in 4:4:4. The pool is not
  told the caller's limit (`dr_frame_pool_set_most`), for the reason given there.
- **What a frame says of its blocks** grows by the same rule: 114 bytes for 64 samples, and 8 for 8 of a row, four times each.

The worst that a search over sizes, slots and pictures shown finds is 38.5 of the largest picture in 11 frames, where the proof has 44
(`test_bound` in `tests/vp9_dec.tcyr`). A stream of one size takes at most ten frames, 30 bytes a sample in 4:2:0.

**The limit counts superblocks where they count.** `vp9_decoder_set_frame_size_limit` compares the samples of the frame, which is what a caller
knows, and a frame of 65,536 x 1 took 64 times that. Since 0.11.4 a frame is refused, too, when its whole superblocks have more than four times the
limit's samples, and more than 2^18. No frame of 64 samples a side or more is refused by that alone, and none, however thin, whose
picture takes no more than one of 512 x 512. So a picture never has more than four times the limit's samples, or 2^18 where that is more.

## Amendment (0.11.3): the picture that comes out

`vp9_decoder_decode` holds one picture more, the one that it gives of a chunk, until the next chunk: a hidden frame behind it may
have taken it out of its slots. So ten are held at most, and where every frame has one size that is 30 bytes for each luma sample in
4:2:0, 60 in 4:4:4. A prediction works in 60 KB, whatever the frame's size.

## Amendment (0.11.2): VP9's pictures

The pictures come out of a pool, as VP8's do. Nine are held at most, those of the eight slots that later frames may refer to (8.10)
and the one that is made, each of two bytes a sample in whole superblocks of 64x64: where every frame has one size, 27 bytes for
each luma sample in 4:2:0, 54 in 4:4:4. **Where sizes change it is more**: a picture that must grow is made twice as large as the
old one at least, and leaves that behind. 40 intra-only frames, of 900x1024 and then of 1024x1024, left ten pictures in the pool of
17 times the largest one's size together, and about 24 times that size had been taken (0.11.2's review); 60 of six sizes, each one
superblock past the room there was, took 32.65 times the largest (0.11.3's review). The bound, with a proof, is 0.11.4's (above).

A frame of a few bytes can ask for a picture of 2^28 samples, 800 MB, before its data turn out to be too short: who decodes what
they do not trust says `vp9_decoder_set_frame_size_limit`. It counts the samples of the frame, and a picture is made in whole superblocks: one of
65,536 x 1 samples takes as much as one of 65,536 x 64.

## Amendment (0.11.1): what is kept of a VP9 frame

An arena rewound at every frame holds the header's bit reader. What a frame says of its blocks is kept for it and the frame before, whose vectors are
candidates (8.10): a record of 48 bytes and a pointer for each 8x8 of both, and two segment maps, 114 bytes for 64 luma
samples; beside that 8 bytes for each 8x8 across, 27 KB of state and 5 KB for a block. The room grows with the largest frame, at
least twofold, and leaves the old one behind, so that all of it is less than four times what the largest frame needs.
`tests/vp9_dec.tcyr` holds the figures. A frame has at most 2^28 luma samples, 478 MB of this, or what
`vp9_decoder_set_frame_size_limit` says.

## Amendment (0.11.0): the VP8 decoder

`vp8_decoder_*` follows the decision in its simplest form: an arena rewound at every frame, which only the frame tag's record
comes from, and a frame pool. Its frames are not zeroed: one comes out, or is referred to, only when every macroblock of it
was decoded.

- **A stream of one size** takes four frames: the last, the golden and the altref picture and the one that is made, 12 bytes a
  luma sample of whole macroblocks. With them go two bytes for each macroblock (the segment map, and what the loop filter
  wants to know) and 208 for each in a row.
- **Where the size changes** it is less than 60 bytes a sample of the largest picture. The pool never holds more than five frames:
  when one is taken, four at most are held or were taken in this turn or the last, so that a fifth is idle. A frame that grows
  at least doubles, and leaves its old planes behind: with them it comes to less than four of the largest pictures. The worst stream found,
  164 frames in 64 KB, took 53 (0.11.0's review). `tests/vp8_dec.tcyr` holds both figures.
- `vp8_decoder_set_frame_size_limit` bounds the largest picture, and so all of it.

## Amendment (0.9.6): a caller that moves the heap

Kept memory came from `alloc()`, on the premise that `alloc()` is the global heap and lives as long as the process.
Since cyrius 6.7.19 it need not be: between `alloc_push(al)` and `alloc_pop()` a program sends every `alloc()` to an
allocator of its own, whose memory it reuses afterwards. A decoder first used inside such a scope built the constant
tables there, and every later decode in the process read whatever the caller had put in their place: an AV1 stream
refused with an allocation error, an H.264 decode that crashed. `alloc_reset()` always did the same. So kept memory is
now of two kinds.

- **The process's own** (the lazily built tables, the scratch every instance shares, the H.264 trace's text) is taken
  with `dr_alloc_process`, from the stdlib's freelist heap (`fl_calloc`), which neither a scope nor `alloc_reset()`
  touches. It is handed out in order from chunks of 2 MiB. The freelist maps every block over 4096 bytes on its own, 33
  of the tables are that large, and agnos gives each mapping at least 2 MiB of memory: a block for each table would take
  66 MiB there. All of both codecs' tables and scratch, 2,580,456 bytes, take two chunks. `dr_alloc_global_bytes`, which
  the memory-bound gates read, counts each block, not the chunk: were it the chunk, a scratch buffer taken again at every
  call would pass them until 2 MiB of it were gone.
- **An instance's own** stays with `dr_alloc_keep` and the arenas, and follows the instance. `dr_arena_new` records the
  allocator that `alloc()` went to when the instance was made (`DR_ARENA_HOME`): the global heap's, or that of the
  innermost scope. What the instance takes later comes from there, whatever scope its calls run in: none, the same one,
  or another inside it (`dr_alloc_keep_home`, `dr_alloc_from`). One made inside a scope dies with that scope's memory, so
  a caller can still contain a one-off decode. The four writers whose buffers grow (`DrBw`, `DrIvfWriter`, `VboolEnc`,
  `Av1SymEnc`) record the same when each is made, or the arena it was made in (`dr_alloc_home`, `dr_alloc_grow`): an IVF
  writer that outlives the scope each frame is encoded in is the plainest use of all.

Remembering only whether an instance was made on the global heap is not enough. A program that has an arena for each
connection and another for each step inside it makes its decoder in the first and calls it in the second, and the decoder
would grow in the second.

cyrius 6.7.24 has no function that names the open scope's allocator, so `dr_alloc_here` reads the stdlib's own variable
(`_alloc_scope`, `lib/alloc_scope.cyr`). That is the one place that does. Should cyrius rename it, the bundle stops
compiling with an undefined variable, and says so.

Static storage for the tables was considered: it needs no allocator at all. They and the scratch are 2.6 MB, which every
program that links drishti would carry as zero-filled data whether it decodes or not, with the compiler's
large-static-data warning in every consumer's build.

The limits: cyrius allows sixteen open scopes, and with all sixteen open an instance grows in the innermost, wherever it
was made. `alloc_reset()` still takes every instance with it. `tests/caller_heap.tcyr` holds all of this, and
`tests/drishti.tcyr` the two mechanisms alone.
