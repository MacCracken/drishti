# 001 — Inside a decoder or an encoder, `dr_alloc` memory dies at the next frame start

**True since 0.8.5** for AV1's streaming decoder ([ADR 0002](../adr/0002-decoder-memory-frame-arena-and-pool.md)) and
**since 0.8.10** for its encoder ([ADR 0003](../adr/0003-encoder-memory-the-decoders-arena-and-pool.md)); for H.264's,
below, since 0.9.3 and 0.9.4, and for VP8's and VP9's since 0.11.0. "The decoder" and "the encoder" are AV1's until
then.

While `av1_decoder_decode` runs, every `dr_alloc` is served from the decoder's frame arena (`dr_alloc_scope`). The
arena is rewound when the next frame starts: a frame header (`FRAME_HEADER` or `FRAME`, outside large-scale tile
mode), a tile list, or a call with no frame pending. **Anything allocated with `dr_alloc` during a decode is
therefore dead by the next frame**, whatever pointer still refers to it.

So a new allocation that must outlive its frame has to say so:

| It is... | Allocate it with |
|---|---|
| a lazily-built table or persistent scratch, cached in a module global | `dr_alloc_process` (0.9.6): the process's own, out of reach of a caller's allocation scope |
| one block a decoder or encoder keeps for itself | `dr_alloc_keep`, while the instance's arena is the open one (`dr_alloc_scope`): it then grows where the instance was made |
| a larger buffer for a record that keeps one (a writer) | `dr_alloc_grow`, with `dr_alloc_home`'s answer from when the record was made |
| an object graph built by code that calls plain `dr_alloc` (a context, a model) | `dr_persist_begin()` … `dr_persist_end()` |
| something a reference slot keeps | the slot setters (`av1_ref_set_saved_*`), which copy into the slot's own buffer |
| something the decoder keeps (a header) | a decoder-owned buffer (`av1_decoder_own_copy`) |
| a frame | `dr_frame_new`: the decoder's pool owns it, and the decoder roots it if it must survive the next frame start |

Four more things follow from this and are easy to break:

- **Read an OBU's header fields before the next `av1_obu_next`.** The record `av1_obu_iter_obu` returns is the
  iterator's own (0.8.12), refilled by every yield. `av1_decoder_decode_in` copies `ext`, `tid` and `sid` into locals
  at the top of each iteration.
- **Some scratch dies before its frame does** (0.8.12). The decoder releases what it no longer needs inside a frame
  with `dr_arena_mark` / `dr_arena_release`: a sequence header's and a camera header's parse (once copied into
  `AV1DEC_SEQBUF` / `AV1DEC_CAMBUF`), a tile group's own parse, and every tile after the frame's first (in
  `av1_frame_dec_group` and in a tile list). So a tile must leave what a later tile, the loop filters or the frame
  end reads only in the shared grids (TILE0's), in the frame-decode context, or in an object allocated before its
  mark, as the frame's saved CDF context is. `make conformance` poisons what a release frees, so a missed escape is
  an md5 mismatch, as for a reset.
- **The returned frame is valid until the next call** on the same decoder. A frame no root holds is reused by a
  later frame.
- **A pooled frame is rooted only if `av1_decoder_frame_start` says so.** A new kind of frame the decoder keeps
  across frames (beyond the slots, the last decoded and last shown frames, the anchors and the grain output) needs
  a root there.

**The encoder (0.8.10) works the same way.** While `av1_encoder_encode` runs, every `dr_alloc` is served from the
encoder's arena, and every frame comes from its pool. Each call codes one frame, so the frame start is the start of
the call: the arena is rewound, and the pool keeps only the reference slots' frames. The temporal unit and the
reconstruction a call returns are valid until the next call on the same encoder, refused or not. A caller that keeps
them copies them: the bytes, and `dr_frame_clone` for the frame. `av1_encode_ivf` copies its reconstructions.
What an encoder keeps:

| It is... | Kept by |
|---|---|
| the encoder itself (record, reference state, DPB, arenas, pool) | `av1_encoder_new`, under `dr_persist_begin` / `dr_persist_end` |
| the sequence header | a copy in the encoder's own buffer (`AV1E_SEQBUF`) |
| the block and candidate arenas `av1_enc_new`'s passes rewind | the encoder (`AV1E_BARENA` / `AV1E_CARENA`), passed in |
| what a reference slot keeps | the slot setters, as in a decoder |

Outside those calls nothing changes: `dr_alloc` is the stdlib's `alloc()`, as it always was, and so are the one-shot
entry points (`av1_decode_frame`, `av1_decode_obus`) — `av1_decode_obus` runs the decoder's walk over a decoder with no
arena or pool (`av1_decoder_new_unbounded`, 0.8.12).

**The H.264 decoder (0.9.3)** works the same way a NAL unit at a time. While `h264_decoder_push` runs, every `dr_alloc`
is served from the one of its two arenas that does not hold the last slice's header, rewound first. So:

| It is... | It lives |
|---|---|
| a unit's RBSP, its bit reader, a parameter set's parse | until the next SPS, PPS or slice unit |
| a slice's header (`h264_decoder_last_slice`), with its mmco and list-modification tables | until the second such unit after it |
| an SPS or PPS from the store | until its id is sent again: the buffer is the store's, overwritten in place |
| anything a picture, the DPB or a later slice needs | allocate it with `dr_alloc_keep`, once, and reuse it |

`h264_decoder_flush` rewinds no arena, so it must allocate nothing that is not kept. It opens one all the same (0.9.6),
so that what it keeps, the last picture's motion, grows where the decoder was made.

**The H.264 encoder (0.9.4)** has one arena, rewound as each `h264_encoder_encode` starts, and one frame pool, swept then;
the pool's roots are the source just given (which may be the last call's reconstruction) and the reference pictures held.
So:

| It is... | It lives |
|---|---|
| the bits, the NAL units, the access unit returned, and those of every attempt when rate control codes a picture again | until the next call |
| the padded source, the reconstruction returned | until the next call, but for a reconstruction that is a reference |
| the encoder's record, its parameter sets, the macroblock records, the last picture's vectors, the rate controller | as long as the encoder: made in `h264_encoder_new` or at the first picture |
| a reference's filtered planes (`src/h264_me.cyr`) | as long as the encoder, taken when a picture first searches that many references |

**VP8's and VP9's (0.11.x)** are the simplest: one arena each, which their decoder rewinds at every frame (of VP9 at
every frame of a chunk) and their encoder at every call. In a decoder next to nothing is taken there, the frame tag's record
or the header's bit reader: what a frame is read into was taken with `dr_alloc_keep`, and grows with `dr_alloc_room`. So:

| It is... | It lives |
|---|---|
| a decoder's state, its records, its maps and working memory | as long as the decoder, and is used again for each frame |
| the picture returned | until the next call; longer only as one that later pictures refer to |
| the bool encoders, the frame returned, and those of every attempt when a picture is coded again | until the encoder's next call |
| the records and levels of a frame, the padded source, the picture that the loop filter is tried on, the rate controller, the tables of costs | as long as the encoder |
| the pictures that VP9's lookahead holds | as long as the encoder: taken at the second picture, inside the encoder's own scope (`vp9_look_room`), for that call may come in any scope of the caller's |

**How a mistake shows up.** `make conformance` poisons the arena at every reset: after it the whole arena reads 0xA5
(the reset fills what was handed out since the last one; the rest still reads 0xA5 from that one). It then
checks every output against its reference, including the memory-bound section, which feeds each committed
reproducer four times through one decoder. A pointer into reclaimed memory reads garbage, and an md5 fails. A
missed escape is a wrong picture, not a crash, so run `make conformance` after touching anything a decoder
allocates.

The same holds for the encoder: seven of its thirteen suites (`av1_enc`, `av1_enc_key`, `av1_enc_inter`, `av1_enc_lr`,
`av1_enc_comp`, `av1_enc_mm`, `av1_enc_rc`), `enc-check` and the encoder fuzz harness run poisoned, so a pointer an
encoder kept past its next call reads 0xA5. Their streams must then still match the md5 anchors, and must still decode,
in drishti, `aomdec` and dav1d, to the encoder's reconstruction. Run the encoder suites and `make conformance` after
touching anything an encoder allocates.

H.264's are held the same way. `make conformance-h264`'s `memory` section decodes 50 of the 102 vectors in scope, those
of the smaller outputs (every one with `H264_CONF_MEMORY=all`), three times through one decoder, poisoned, and wants the
reference's pictures and no new memory from the third; `programs/h264-enc.cyr` codes every `enc`, `rate` and `matrix` case poisoned.
The two fuzz harnesses compare a poisoned run with a plain one, or run poisoned, and tests of `tests/h264_dec.tcyr`,
`h264_enc`, `h264_enc_p` and `h264_rate` turn the poison on.
