# drishti — what the closed families leave out

The inventory behind [the roadmap's § After v1.0](roadmap.md#after-v10--what-the-closed-families-leave-out): every
feature of AV1 and H.264, and of the library around them, that drishti does not have at 0.9.7, of H.265 at 0.10.7, and of VP8 and VP9
at 0.11.9.
Made on 2026-12-27 by
two readers of the code and the specs and a third who checked them. Nothing here is a bug, and nothing here is
promised: it is the list to choose from. An item is small, medium or large by the shape of the code today, a
judgement. File and line numbers are 0.9.7's (`0893f28`); 0.9.8's audit changed what some items say and added one, and
0.10.7's added H.265's, 0.11.9 VP8's and VP9's.

177 items: 51 AV1, 57 H.264, 15 H.265, 32 VP8 and VP9, 22 of all and the library.

## AV1

### Decoder

- **All spatial layers of a scalable stream as output** (small).
  Today: The operating point can be chosen (av1_decoder_set_operating_point, src/av1_dpb.cyr:368), but of a unit
  showing several spatial layers only the last one shown comes out, with no layer id (src/av1_dpb.cyr:164-167).
  Worth: Conferencing servers and layer debugging. Falls out of the output queue almost for free.
  Defined by: AV1 spec 7.18.1; libaom AV1D_SET_OUTPUT_ALL_LAYERS, dav1d --alllayers
- **The length-delimited stream format (Annex B), read and written** (small).
  Today: Neither. The walk reads the low-overhead format alone (src/av1_obu.cyr:372 on); no temporal_unit( ) /
  frame_unit( ) parser or writer exists, and dr_sniff knows IVF and NAL start codes only (src/drishti.cyr:566). The
  encoder always writes obu_size (av1_obu_write, src/av1_hdrw.cyr:1609).
  Worth: Files and transports that use it, and conformance streams shipped in it (see the Argon item).
  Defined by: AV1 spec Annex B; libaom AV1D_SET_IS_ANNEXB and --annexb, dav1d's annexb demuxer
- **Film grain as a choice: off, or its parameters handed over** (small).
  Today: Always applied to a shown frame that carries it (av1_decoder_emit, src/av1_dpb.cyr:432-451). There is no
  switch and no accessor for the parameters. The clean frame can be had from av1_decoder_last_decoded, after the
  synthesis has been paid for.
  Worth: Transcoders (grain should not be coded again), a GPU applying the grain, and speed: noise synthesis is about
  6% of decode on grain streams (docs/audit/2026-12-12-audit.md:236).
  Defined by: AV1 spec 7.18.3; libaom AV1D_SET_SKIP_FILM_GRAIN, dav1d --filmgrain
- **A strict decoding mode, and the audit's open decoding decisions** (small).
  Today: drishti decodes what dav1d decodes where libaom refuses: a golomb prefix past 20 bits, a motion vector of 1
  << 14, a frame larger than the sequence's maximum. There is no switch to refuse them. Two more points were left
  open: AV1 5.6's rule that a temporal delimiter forgets a pending frame header is not followed, and libaom's "Invalid
  value of current_frame_id" check is not made, nor was dav1d's behaviour on it probed.
  Worth: Stream checkers and encoder authors, who want a non-conforming stream refused. A player wants today's
  behaviour.
  Defined by: AV1 spec 5.6, 5.9.2 (current_frame_id), 6.8.2; dav1d's strict_std_compliance setting; libaom's refusals
- **Going on after a damaged picture: resume at the next key frame, or conceal** (medium).
  Today: Any error is latched and every later call returns it (src/av1_dpb.cyr:492, :420-425) until av1_decoder_reset,
  which also forgets the sequence header (:327-352). Finding the next key frame is the caller's work, and nothing is
  concealed.
  Worth: Live streams and damaged files: a player resumes instead of stopping. Concealment proper is a policy choice
  and may be refused for good. H.264's decoder behaves the same.
  Defined by: Not defined by the spec; libaom's decoder goes on after an error (aomdec --keep-going)
- **Decoding less on purpose: key frames or reference frames only, chosen tiles, loop filters skipped, hidden frames
  shown** (medium).
  Today: None of it: every frame of the operating point is decoded whole with every filter. Tile-wise decoding exists
  only inside large-scale tile mode (src/av1_lst.cyr:114).
  Worth: Thumbnails, scrubbing and fast preview; it matters more while decode costs 36 to 40 times dav1d's CPU time
  (docs/benchmarks.md).
  Defined by: dav1d --decodeframetype, --inloopfilters, --outputinvisible; libaom AV1_SET_DECODE_TILE_ROW / _COL
- **Pictures larger than 16384 samples a side** (medium).
  Today: Refused with DR_ERR_OVERSIZE when the frame is made (src/frame.cyr:43, :116). The syntax allows up to 65536 a
  side; 16384 is the largest any numbered level allows.
  Worth: Little: only streams at level 31 (no limit), such as very large stills or panoramas. The cap is a deliberate
  guard against dimension bombs.
  Defined by: AV1 spec 5.5.1 (f(16) frame sizes), Annex A.3

### Encoder

- **Temporal motion vectors** (small).
  Today: enable_ref_frame_mvs stays 0 in the sequence header (never set: src/av1_hdrw.cyr:336-359,
  src/av1_enc.cyr:5194) and use_ref_frame_mvs 0 in every frame. The decoder has the motion field process.
  Worth: Measured by giving the tool back to libaom: -0.25% BD-rate on the mean of six clips, -0.84% on the acceptance
  clip (CHANGELOG.md:2628).
  Defined by: AV1 spec 5.9.2 use_ref_frame_mvs, 7.9
- **Skip mode** (small).
  Today: skip_mode_present is always coded 0, even where the frame allows it: the two frames are derived and then not
  used (src/av1_enc.cyr:5942-5957).
  Worth: Still backgrounds with compound prediction, chiefly once there are backward references. No measured figure.
  Defined by: AV1 spec 5.9.22, 5.11.10
- **Extended partitions (HORZ_A / _B, VERT_A / _B, HORZ_4, VERT_4)** (small).
  Today: The search tries NONE, SPLIT, HORZ and VERT only (av1_enc_part_candidates, src/av1_enc.cyr:4390-4430). The
  code that places the other shapes' blocks exists (:4301).
  Worth: 0.00% on six clips against libaom's speed 6, which never uses them there (CHANGELOG.md:2629); they pay only
  at libaom's slower speeds.
  Defined by: AV1 spec 5.11.4
- **A separate interpolation filter for each direction (the dual filter)** (small).
  Today: enable_dual_filter is left 0; one filter serves both directions, and smooth and sharp are tried on the
  winning candidate alone (src/av1_enc.cyr:2075-2081, :3233-3256).
  Worth: 0.00% against libaom's speed 6 on six clips (CHANGELOG.md:2629).
  Defined by: AV1 spec 5.5.1 enable_dual_filter, 5.11.23 interp_filter
- **Chroma quantizer offsets** (small).
  Today: separate_uv_delta_q and every plane delta are 0 (src/av1_hdrw.cyr:336, :1426): chroma always takes luma's
  qindex, and the caller cannot say otherwise.
  Worth: Balancing colour against luma, for 4:4:4 and screen content above all. No figure.
  Defined by: AV1 spec 5.9.12 (delta_q_u_dc and its fellows), 5.5.2; libaom --enable-chroma-deltaq
- **Still-picture streams** (small).
  Today: av1_encode_keyframe writes an ordinary sequence header: still_picture and reduced_still_picture_header stay 0
  (src/av1_hdrw.cyr:336-359), with nothing to ask for either. The writer codes both flags (:169-170).
  Worth: AVIF images, and a few bytes on each.
  Defined by: AV1 spec 5.5.1; AVIF asks for still_picture; rav1e --still-picture
- **What the stream says of its pictures: colour, range, chroma position, render size, HDR metadata** (small).
  Today: Always colour unspecified, limited range, chroma position unknown, render size equal to the frame's
  (src/av1_hdrw.cyr:357-359, :1440; the rest zeroed at :336). No setter exists, and no metadata OBU writer.
  Worth: Full-range, BT.2020, PQ or HLG sources are coded correctly and then shown wrong, because the stream cannot
  say what they are. The first thing an HDR or screen-capture consumer meets.
  Defined by: AV1 spec 5.5.2, 5.9.6, 5.8; rav1e --range, --primaries, --transfer, --matrix, --mastering-display,
  --content-light
- **Timing in the stream** (small).
  Today: timing_info_present_flag is always 0, so the frame rate given to av1_encoder_set_bitrate serves rate control
  and the IVF helpers' header (0.9.8) only; no presentation times, no decoder model, and nothing in the OBUs. H.264's encoder states its rate in the VUI (h264_encoder_set_frame_rate,
  src/h264_enc.cyr:320).
  Worth: Raw OBU playback at the right speed.
  Defined by: AV1 spec 5.5.3-5.5.5, 5.9.31
- **Motion search beyond 64 samples** (small).
  Today: The search is clamped to 64 whole samples each way from the zero vector, predictors included
  (AV1ENC_ME_RANGE, src/av1_enc.cyr:95, :2382, :2394), with no coarse search on smaller pictures.
  Worth: Fast motion at 720p and above, where 64 samples a picture is ordinary. Unseen today: every measured clip is
  352x288 or smaller.
  Defined by: The spec allows vectors up to 1 << 14 eighth samples; libaom's search ranges
- **The whole motion vector candidate list** (small).
  Today: NEARMV is tried at index 1 only and NEWMV against the first predictor only (src/av1_enc.cyr:3154, :3163);
  compound tries six of the eight modes, never NEAR_NEWMV or NEW_NEARMV (av1_enc_comp_cands, :2569-2623).
  Worth: Cheaper vectors where neighbours move differently. No figure in the tree; libaom searches these.
  Defined by: AV1 spec 5.11.23 (new_mv, drl_mode), 7.10.2
- **Global motion beyond rotation and zoom** (small).
  Today: Only ROTZOOM models are estimated, for at most the two nearest references, with no refinement
  (src/av1_enc.cyr:6097-6103; src/av1_enc_gm.cyr:29, :40). AFFINE and TRANSLATION are never coded; the header writer
  can code them.
  Worth: Shear and perspective-like camera moves. ROTZOOM itself gave -1.20% on natural pictures and -14.69% on a
  turned and zoomed one (CHANGELOG, 0.8.10 bite 12).
  Defined by: AV1 spec 5.9.24, 7.11.3.6
- **Whole-sample motion vectors for screen content** (small).
  Today: force_integer_mv is always coded 0 on inter frames, screen content included (src/av1_enc.cyr:5229-5230;
  src/av1_hdrw.cyr:1518).
  Worth: Scrolling and moving windows in a screen capture (aethersafta): cheaper vectors, no sub-sample search. No
  figure.
  Defined by: AV1 spec 5.9.2 force_integer_mv, 5.5.1 seq_force_integer_mv
- **The loop filters' finer controls** (small).
  Today: loop_filter_sharpness is 0 and the reference / mode deltas are off (src/av1_hdrw.cyr:1426, :1472); the luma
  Wiener filter keeps its outermost tap 0 (src/av1_enc_lr.cyr:43); chroma restoration units are always luma's size
  (:7). The caller cannot switch or bias deblocking, as H.264's can (h264_encoder_set_deblock, src/h264_enc.cyr:331).
  Worth: Little: the 7-tap luma Wiener filter was measured a wash (CHANGELOG.md:3955-3959). Sharpness is a matter of
  taste for detailed sources.
  Defined by: AV1 spec 5.9.11, 5.9.20, 5.11.58
- **A least distance between key frames chosen at scene cuts** (small).
  Today: With AV1ENC_DECIDE_KEYFRAME every inter picture at least half of whose cells were coded intra is tried again
  as a key frame, however soon after the last one (av1_enc_cut_due, src/av1_enc.cyr:5057-5061, called at :6193 with
  only k != 0). The caller can set the greatest interval (av1_encoder_set_key_interval) but no least one, and nothing
  tells a flash from a cut.
  Worth: Clips of short shots and flashes: the montage gets 14 to 16 key frames after the first in 39 pictures
  (docs/adr/0005, line 94). Segmented streaming wants key frames kept apart. H.264 will need the same once it finds
  its own scene cuts.
  Defined by: Encoder's choice; libaom --kf-min-dist, rav1e --min-keyint, x264 --min-keyint
- **The remaining frame header switches the encoder never uses** (small).
  Today: disable_cdf_update, disable_frame_end_update_cdf (set only for reduced still-picture headers,
  src/av1_hdrw.cyr:1444), frame_refs_short_signaling and reduced_tx_set stay 0, because the frame record is zeroed
  (src/av1_hdrw.cyr:1426) and no line of src/av1_enc*.cyr sets them. Tiles, when there are several, can be laid out
  uniformly only (av1_fh_set_tiles_uniform, src/av1_hdrw.cyr:1548).
  Worth: Little on their own. Frozen CDFs matter for fast encoding and for decoding frames in parallel; short
  signaling saves a few bits a frame. Listed so that the tool list is complete.
  Defined by: AV1 spec 5.9.2, 7.8, 5.9.15 (uniform_tile_spacing_flag); libaom --cdf-update-mode, --frame-parallel,
  --reduced-tx-type-set
- **Rate control with look-ahead or two passes, a peak rate, frame dropping** (medium).
  Today: One pass, no look-ahead (src/rc.cyr:5-6). VBR has a target and no peak; CBR recodes a picture that would run
  the buffer dry (up to 8 tries, AV1ENC_RECODE_MAX) and never drops or shrinks one.
  Worth: Streaming and capture. CBR not told the clip's length overshoots by up to 21% on natural pictures at a 6 s
  buffer, 3.6% at 250 ms (docs/development/roadmap.md:180-182).
  Defined by: Not in the spec; libaom --passes=2, --drop-frame, --maxsection-pct; rav1e --first-pass / --second-pass
- **Probabilities and state carried from picture to picture (a primary reference frame)** (medium).
  Today: Every frame codes primary_ref_frame = NONE, so each starts from the default CDFs and default loop-filter,
  segment and global-motion state (src/av1_hdrw.cyr:1432; src/av1_enc.cyr:4775). The header writer already codes the
  other case (src/av1_hdrw.cyr:1353).
  Worth: Bits on every inter frame, most on small pictures at low rates, for almost no encoding time. No measured
  figure in the tree.
  Defined by: AV1 spec 5.9.2 primary_ref_frame, 7.20 load_cdfs / load_previous
- **Transform size and type on inter frames (and on intra block copies)** (medium).
  Today: Inter frames are TX_MODE_LARGEST (src/av1_enc.cyr:6034) and their luma transforms DCT_DCT, intra blocks in
  them included; none of the inter transform sets is tried and no transform tree is split. A block copy on a key frame
  codes txfm_split 0 and DCT_DCT (src/av1_enc.cyr:3997-3998).
  Worth: The size alone, given back to libaom: -0.27% mean, up to -1.46% (CHANGELOG.md:2627). The type was not
  measured.
  Defined by: AV1 spec 5.11.16-17 (read_block_tx_size, read_var_tx_size), 5.11.47-48
- **Blocks under 8x8** (medium).
  Today: av1_encoder_new takes 8x8 as its smallest block (src/av1_enc.cyr:4870) and the search never goes below it, on
  key or inter frames.
  Worth: Fine detail, text and small pictures at high quality. 0.00% against libaom's speed 6 on six clips
  (CHANGELOG.md:2629).
  Defined by: AV1 spec 5.11.4, 5.11.5 (4x4 to 16x4 blocks, chroma shared between them)
- **Several tiles, and pictures past one tile's limit** (medium).
  Today: Every frame is one tile. A picture wider than 4096 samples, or of more superblocks than MAX_TILE_AREA allows,
  is refused with DR_ERR_UNSUPPORTED (src/av1_hdrw.cyr:1453-1455). The writers can already code any uniform layout
  (av1_fh_set_tiles_uniform :1548, av1_tile_group_write :1639), used by the suites only.
  Worth: Pictures past 4096 x 2304 (5K, 8K, wide captures) cannot be coded at all; and tiles are the natural unit for
  encoding on several threads.
  Defined by: AV1 spec 5.9.15, 5.11.1
- **Quantizer matrices** (medium).
  Today: using_qmatrix is never set (src/av1_hdrw.cyr:1426) and the trellis is written for no matrix
  (src/av1_enc_trellis.cyr:10). The decoder applies them.
  Worth: Visual quality, chiefly on still pictures. No figure in the tree.
  Defined by: AV1 spec 5.9.12, 7.12.3; libaom --enable-qm
- **Superres, resized references, and a change of picture size within a stream** (medium).
  Today: enable_superres and frame_size_override are never set (src/av1_hdrw.cyr:336, :1426), and a picture of another
  size or format than the first is refused with DR_ERR_BOUNDS (src/av1_enc.cyr:6138). The header writer codes both
  cases and the decoder decodes them.
  Worth: Very low rates, and conferencing that adapts its resolution without a new key frame.
  Defined by: AV1 spec 5.9.5-5.9.8, 7.11.3.3, 7.16; libaom --superres-mode, --resize-mode
- **Film grain coded as parameters** (medium).
  Today: film_grain_params_present is never set (src/av1_hdrw.cyr:336). No table from the caller, no photon noise, no
  estimation or denoising. The syntax writer exists (av1_hdrw_film_grain, src/av1_hdrw.cyr:887).
  Worth: Grainy and noisy footage at a fraction of the bits. rav1e, which this encoder replaces, takes a table or a
  photon-noise strength, and that part is small; estimating the grain is the larger one.
  Defined by: AV1 spec 5.9.30; rav1e --photon-noise and --film-grain-table; libaom --denoise-noise-level
- **A level and tier the stream states and keeps** (medium).
  Today: seq_level_idx is always 31 (no limit stated) at tier 0 (src/av1_hdrw.cyr:318, :338), and nothing checks
  picture size, rate, tile or bit limits against a level. H.264's encoder picks the lowest level that fits and holds
  its bit limits (h264_encoder_level, _over_level, src/h264_enc.cyr:393, :400).
  Worth: Hardware decoders, browsers and container codecs strings read the level to decide whether they can play the
  stream.
  Defined by: AV1 spec Annex A.3; the decoder model (Annex E); rav1e --level, libaom --target-seq-level-idx
- **Scalable encoding (temporal and spatial layers)** (medium).
  Today: One operating point and no OBU extension header: every frame is written with ext, temporal_id and spatial_id
  0 (src/av1_enc.cyr:5406). The OBU writers take all three.
  Worth: Conferencing, where a server forwards each viewer the layers that fit. The decoder already decodes scalable
  streams.
  Defined by: AV1 spec 5.3.3, 6.4.1, 5.8.5-5.8.6; libaom's svc_encoder_rtc
- **Intra-only frames, forward key frames, switch frames** (medium).
  Today: Only shown key frames and shown inter frames are made (av1_encoder_frame_header, src/av1_enc.cyr:6024). The
  header writer codes every other type, held by the corpus rewrite.
  Worth: Adaptive streaming that switches rendition without a key frame (switch frames), and open groups of pictures
  that cost less at a seek point.
  Defined by: AV1 spec 5.9.2, 7.21; libaom --enable-fwd-kf, --sframe-dist; rav1e --switch-frame-interval
- **Resilience to loss: error-resilient inter frames, gradual intra refresh, several tile groups, redundant headers,
  references of the caller's choice** (medium).
  Today: Inter frames are never error resilient (src/av1_hdrw.cyr:1517), frame ids and redundant frame headers are
  never written, a frame is always one frame OBU holding one tile group (src/av1_enc.cyr:5406), and what each picture
  refers to or refreshes is fixed.
  Worth: Live sending over lossy networks: recovery without a full key frame. No registered consumer asks for it yet.
  Defined by: AV1 spec 5.9.2 (error_resilient_mode, current_frame_id), 5.10-5.11.1; libaom --error-resilient,
  --num-tile-groups, --mtu-size
- **Motion searched for the prediction it serves (OBMC, both halves of a compound, wedges, each filter)** (medium).
  Today: A NEWMV is searched once per reference on the plain prediction, then reused for OBMC, compound, wedge and
  inter-intra; only a local warp searches again (src/av1_enc.cyr:2091, :2104, :2116).
  Worth: No figure in the tree: libaom's speed 6 does not search OBMC or wedges either (CHANGELOG.md:2631), so it only
  moves drishti past that speed.
  Defined by: Encoder choice; libaom's joint_motion_search, interinter_compound_motion_search,
  av1_single_motion_search
- **Large-scale tile encoding and tile lists** (medium).
  Today: The encoder writes neither; the decoder reads both (src/av1_lst.cyr).
  Worth: Light-field data only. Listed so that the tool list is complete; no consumer.
  Defined by: AV1 spec 5.12, 7.3; libaom's lightfield_encoder example
- **A coding structure with look-ahead: hidden alt-ref pictures, a pyramid, backward references, temporal filtering**
  (large).
  Today: Every picture is coded as it arrives and shown: show_frame is always 1 (src/av1_hdrw.cyr:1429). References
  are a ring of the last three pictures plus GOLDEN every 16th; BWDREF, ALTREF2 and ALTREF all name GOLDEN and four of
  the eight slots are never used apart (av1_enc_ref_structure, src/av1_enc.cyr:5961). No show_existing_frame, no
  source filtering.
  Worth: The largest compression gap measured on some content: libaom held to drishti's structure costs +38% BD-rate
  on a still hallway, against -0.13% on the acceptance clip (CHANGELOG.md:2616-2617).
  Defined by: AV1 spec 5.9.2, 7.20, 7.21; libaom lag-in-frames, auto-alt-ref, arnr, tpl; rav1e's reordering and RDO
  lookahead
- **A quantizer for each block: segmentation, delta-q, delta-lf, adaptive quantization, a caller's region map**
  (large).
  Today: One qindex a picture. Segmentation, delta_q_present and delta_lf_present are never set (the frame record is
  zeroed at src/av1_hdrw.cyr:1426 and no line of src/av1_enc.cyr sets them); the caller has no region or active map.
  Worth: Visual quality at a given rate, faces or a presenter favoured, and cyclic refresh for real-time use. No
  figure in the tree; it lowers PSNR, so it needs another metric to be judged.
  Defined by: AV1 spec 5.9.14, 5.9.17, 5.9.18, 5.11.9, 5.11.35-36; libaom --aq-mode, --deltaq-mode, its ROI and active
  maps
- **Tuning for the eye** (large).
  Today: Every decision weighs squared error alone (av1_rd_sse, src/av1_enc.cyr:5080-5089; the trellis at PSNR tuning,
  src/av1_enc_trellis.cyr:10). No SSIM, VMAF or psychovisual mode and nothing to choose one; the gates score PSNR
  only.
  Worth: Anyone judging by eye, at low rates above all. Wants block-level quantizers first, and a second metric in the
  gate.
  Defined by: Encoder choice; rav1e --tune psychovisual (its default), libaom --tune, --tune-content

### What a caller is offered

- **Metadata OBUs handed to the caller (HDR light levels, mastering display, T.35 / HDR10+, timecode, scalability)**
  (small).
  Today: Skipped whole and unread. The decoder's walk handles only the sequence header, frame header, frame, tile
  group and tile list types (src/av1_dpb.cyr:476 says the rest are skipped; branches :528-677). The type exists only
  as a constant and a name (src/av1_obu.cyr:60, :248). No parser, no accessor.
  Worth: A player showing HDR (tarang, jalwa) cannot tone-map without them, and a remuxer or transcoder loses them. No
  figure in the tree.
  Defined by: AV1 spec 5.8 / 6.7 (metadata_obu and its five types); dav1d attaches content_light, mastering_display
  and itut_t35 to the picture
- **Colour description, level and tier through the API** (small).
  Today: color_primaries, transfer_characteristics, seq_level_idx and seq_tier are parsed and kept in the sequence
  record (src/av1_seq.cyr:200-201, :350) but have no accessor; nor have its time_scale and
  num_units_in_display_tick. Matrix coefficients, colour range and chroma position
  have one (:457-495) that docs/api.md does not name; it offers only av1_decoder_seq(dec).
  Worth: Every player and converter to RGB: BT.601, 709 and 2020, PQ and HLG, full and limited range all look alike to
  a consumer today.
  Defined by: AV1 spec 5.5.1, 5.5.2 / 6.4.2
- **What a shown picture is: render size, frame type, presentation time, layer** (small).
  Today: render_size and frame_presentation_time are parsed (src/av1_frame.cyr:775, :1895), but the frame header is
  dropped once the frame is done (src/av1_dpb.cyr:613, :644, :675) and no decoder call reports either, nor key frame
  or not, order hint, or temporal / spatial layer. H.264 at least gives h264_decoder_output_poc
  (src/h264_dec.cyr:439).
  Worth: Players: the display size of a stream coded with resizing, seek points, frame pacing from the stream itself.
  Defined by: AV1 spec 5.9.6 (render_size), 5.9.2 (temporal_point_info), 5.3.3; libaom AV1D_GET_DISPLAY_SIZE,
  AOMD_GET_FRAME_FLAGS
- **Every shown picture of a buffer (an output queue), and a raw OBU file cut into temporal units** (small).
  Today: av1_decoder_decode returns only the LAST frame its buffer shows; the others are counted
  (av1_decoder_shown_count) and lost (src/av1_dpb.cyr:450, :678-681). A raw .obu file given whole therefore yields one
  picture, and nothing cuts it at its temporal delimiters. H.264 has push / output / flush (src/h264_dec.cyr:212,
  :437, :450).
  Worth: Consumers whose container hands over more than one temporal unit at a time, and one calling pattern for both
  families.
  Defined by: AV1 spec 5.6, 7.5, 7.18; dav1d's send_data / get_picture and its section5 demuxer
- **The codec configuration record (av1C), the codecs string, and unit payloads fit for MP4 / WebM / AVIF** (small).
  Today: No av1C reader or writer and no av01.P.LLT.DD string anywhere in src. The encoder gives each unit whole,
  temporal delimiter included, with the sequence header only inside key frames' units (src/av1_enc.cyr:5402-5406); it
  has no call for the sequence header OBU alone.
  Worth: Whoever writes the container library or muxes in tazama or aethersafta. The container stays out of scope;
  this record is the codec's own part.
  Defined by: AV1 Codec ISO Media File Format Binding (av1C; it says temporal delimiters should be left out of
  samples); AVIF
- **Encoder settings and reports H.264's encoder has** (small).
  Today: The frame rate is an argument of av1_encoder_set_bitrate and has no setter of its own, so a clip at a fixed
  quality states its rate through a target it does not want. No accessor for the sticky error, the last picture's
  qindex, or its blocks by kind, and no setter for how many references are searched or how often GOLDEN is refreshed
  (16, fixed: src/av1_enc.cyr:86). H.264 has
  h264_encoder_err, _last_qp, _mbs and _set_refs (src/h264_enc.cyr:340, :381, :438, :369).
  Worth: A consumer driving both families the same way; without the last qindex it cannot see what rate control did
  except by parsing the stream.
  Defined by: Not in the spec; drishti's own H.264 surface
- **One-shot decode calls that give their memory back** (small).
  Today: av1_decode_stream builds a whole decoder on every call and abandons it: an arena of at least 1 MiB, a frame
  pool, frames, reference state (src/av1_dpb.cyr:693-704). av1_decode_obus does the same without an arena
  (src/av1_dpb.cyr:718-740). Nothing is ever freed. The AV1 list's item on taking an instance back names only the
  encoder's one-shot calls. This is the audit's PARSE-12, left open as the user's decision because bounding it changes
  what callers may keep.
  Worth: A program that decodes many stills or short clips the simple way. The way round today is one av1_decoder_new
  and av1_decoder_reset.
  Defined by: No clause; drishti's own contract. The encoder's counterpart is ENC-4 option (a), a process-wide
  encoder.

### Speed

- **Encoder speed levels, down to real time** (large).
  Today: The only control is which decide bits are on, each searched by full trials. Everything on: 0.044 to 0.058
  pictures a second at 176x144; nothing on: about 75 a second, for three to five times the bytes (docs/benchmarks.md).
  Worth: Every use but offline tests: 550 to 1,400 times aomenc --good's CPU time and 390 to 680 times rav1e's default
  today. Pruned and modelled searches come before SIMD.
  Defined by: Encoder choice; aomenc --cpu-used 0-11, rav1e --speed 0-10

### Evidence

- **The encoder over many sizes in every format, as H.264's matrix does** (small).
  Today: The sweep over sixteen sizes from 1x1 is at 4:2:0 and 8 bits only, deciding nothing and deciding everything.
  The other formats and depths are coded at a few fixed sizes (scripts/conformance.sh:836 on, 1054 on). The random
  fuzzer covers every format from 1x1 to 48x48 but is judged by drishti's own decoder alone (tests/av1_enc.fcyr).
  H.264's gate has 96 geometries, each with settings of its own, judged by other decoders.
  Worth: Odd sizes with 4:2:2, 4:4:4 and monochrome at 10 and 12 bits are where edge handling differs. A fault there
  that encoder and decoder share would show only to aomdec and dav1d.
  Defined by: No clause; aomdec and dav1d as judges
- **Allocation failures at the decoder sites the gate does not reach** (small).
  Today: The gate's fault injection makes 167 of the decode lane's 315 allocation sites fail, most of them at sampled
  occurrences. The other 148 are reached by no stream of that section, though each suite sweeps its own module
  in-process.
  Worth: The promise that a failed allocation is reported and never crashes. An older fault of this kind in AV1's
  rate-controlled encoder was found only at 0.9.7 (docs/audit/2026-12-27-h264-arc-end.md, finding 8). It could be
  taken by the 0.12.x audit arc.
  Defined by: No clause; scripts/oom-sweep.sh
- **Large pictures and long clips** (medium).
  Today: The largest picture either half of the gate codes or decodes is 640x360 decoding and 512x288 encoding; the
  longest encoded clip is 64 pictures. Every BD-rate figure comes from clips of 352x288 or less, most of them six
  pictures at 176x144.
  Worth: All the compression and rate control claims, and the memory bounds, at the sizes people use. Needs the
  encoder's speed first; decoding large streams can be gated now.
  Defined by: Annex A levels 4.0 to 6.x as the sizes to cover; published 720p to 2160p test clips
- **The Argon streams, and the syntax no stream here reaches (the full list)** (medium).
  Today: The gate names three more: frame_refs_short_signaling, and TRANSLATION and AFFINE global motion models
  (scripts/conformance.sh:2323-2325, HDR_CENSUS_UNREACHED). These come beside delta_lf_multi 1
  (scripts/conformance.sh:2822), the full reload of a shown-again key frame (scripts/conformance.sh:156-157) and a
  segment's loop filter level (docs/development/state.md:2850).
  Worth: These six are exactly what an exhaustive stream set would settle. Until then a fault in them would pass the
  gate.
  Defined by: AV1 spec 5.9.2 and 7.8 (short signaling), 5.9.24 (global motion types); Argon Streams AV1

## H.264

### Decoder

- **Progressive pictures in a stream that allows fields (frame_mbs_only_flag 0, no field or MBAFF picture coded)**
  (small).
  Today: Refused with DR_ERR_UNSUPPORTED, reason "interlaced", from the SPS alone, whether or not a field is ever
  coded: h264_dec_scope tests h264_sps_frame_mbs_only( sps ) == 0 (src/h264_dec.cyr:184), and h264_mb_parseable
  refuses it again (src/h264_mb.cyr:2031). The picture size sum (src/h264_dec.cyr, h264_dec_picture_start) and the
  cropped view (src/h264_dpb.cyr h264_dpb_view, CropUnitY 2) assume a map unit is a macroblock.
  Worth: Broadcast and disc streams coded progressive under an interlaced SPS: x264 names 25p and 30p Blu-ray as the
  use. The cheapest first step of the interlaced work, since every picture is a frame. Not counted: how many of the 77
  vectors refused as interlaced would then decode.
  Defined by: 7.4.2.1.1 (PicHeightInMapUnits, CropUnitY), 7.3.3 (field_pic_flag), 7.3.4 (MbaffFrameFlag); x264's
  b_fake_interlaced
- **Monochrome (4:0:0)** (small).
  Today: Refused with DR_ERR_UNSUPPORTED, H264_REFUSE_CHROMA_FORMAT, as any chroma_format_idc but 1
  (src/h264_dec.cyr:186; src/h264_mb.cyr:2032). The parsers read it (ChromaArrayType 0 leaves the chroma weights out:
  src/h264_slice.cyr), and a DrFrame can hold one plane (docs/api.md:81).
  Worth: The one tool of progressive 8-bit High that is refused: a stream conforming to Progressive High may be
  monochrome. JVT vectors it would open: the alpha stream of alphaconformanceG, and HPCVMOLQ_BRCM_B and
  HPCAMOLQ_BRCM_B. Security and medical cameras, alpha layers.
  Defined by: A.2.4 (the High profile itself allows chroma_format_idc 0 to 1), Table 6-1, 7.3.5 (no chroma syntax),
  9.1.2 (coded_block_pattern's mapping for ChromaArrayType 0)
- **Redundant coded slices, at least ignored** (small).
  Today: The first slice with redundant_pic_cnt > 0 stops the decoder: DR_ERR_UNSUPPORTED, H264_REFUSE_REDUNDANT
  (src/h264_dec.cyr:192). The primary picture, which is whole without it, is given up too.
  Worth: Baseline streams sent over lossy links would decode by dropping these slices; using them to replace a lost
  primary slice is a second step, with concealment. No JVT vector uses them (CHANGELOG.md:1317).
  Defined by: Definitions ("Redundant coded pictures have no normative effect on the decoding process"), 7.4.3, A.2.1
- **Auxiliary coded pictures (alpha)** (small).
  Today: Ignored: the SPS extension (nal_unit_type 13) and auxiliary slices (19) return DR_OK unread
  (src/h264_dec.cyr:208-209, 235). The caller is not told there was an alpha layer.
  Worth: Compositing with transparent video. alphaconformanceG in the gate carries one: its primary pictures are held
  today, its alpha never decoded in place. Needs monochrome first.
  Defined by: 7.3.2.1.2, 7.4.2.1.2 (alpha_opaque_value and the rest), 7.4.1.2.3; A.2 lets a decoder ignore them
- **Pictures more than 16384 samples on a side** (small).
  Today: DR_ERR_OVERSIZE from the SPS parse: H264_PS_MAX_MBS_MINUS1 = 1023 macroblocks a side (src/h264_ps.cyr:165),
  DR_FRAME_MAX_DIM. Level 6 to 6.2 allow 1055 macroblocks, 16880 samples.
  Worth: Hardly anyone: extreme panoramas. A stated departure from levels 6 to 6.2, for the record.
  Defined by: A.3.1 (Sqrt( MaxFS * 8 ) a side), Table A-1
- **Decoding less on purpose: key pictures or reference pictures only, the loop filter skipped** (small).
  Today: No option: every slice pushed is decoded and every picture deblocked (h264_dec_finish calls
  h264_deblock_picture always, src/h264_dec.cyr). The only settings are the frame size limit and reset. A caller can
  leave out units with nal_ref_idc 0 itself, but docs/api.md does not say so.
  Worth: Thumbnails, scrubbing, and keeping up on a slow machine: 1280x720 decodes at 75 pictures a second on one core
  (docs/benchmarks.md:175). The AV1 list has this item, H.264's does not.
  Defined by: 7.4.1 (nal_ref_idc 0 pictures are never referred to); ffmpeg's skip_frame and skip_loop_filter
- **Bit depths above 8 (High 10, Progressive High 10, High 10 Intra)** (medium).
  Today: Refused with DR_ERR_UNSUPPORTED, H264_REFUSE_BIT_DEPTH (src/h264_dec.cyr:187-188). Prediction, reconstruction
  and deblocking clip to 8 bits as a literal (dr_clip1( v, 8 ): src/h264_recon.cyr:489, 1064;
  src/h264_deblock.cyr:173-174). The slice QP already allows QpBdOffsetY (src/h264_slice.cyr) and frames hold 16-bit
  samples.
  Worth: 10-bit H.264 files (much archived animation is x264 High 10) and professional cameras. JVT: 2 vectors refused
  for depth alone and 11 more that need it with another format or interlace; 7 of the Professional_profiles folder
  (PPH10I*) were never fetched.
  Defined by: A.2.5, A.2.5.1, A.2.8; 7.4.2.1.1 (QpBdOffset), 7.4.5 (mb_qp_delta's range), 8.5.8, 8.7.2.2; JM, x264,
  ffmpeg
- **4:2:2 chroma (High 4:2:2, High 4:2:2 Intra)** (medium).
  Today: Refused with DR_ERR_UNSUPPORTED, H264_REFUSE_CHROMA_FORMAT (src/h264_dec.cyr:186).
  Worth: Broadcast contribution and editing formats (AVC-Intra 100, XAVC). It wants 10-bit with it. JVT: 24 vectors
  need another chroma format, most of them Sony's Hi422 set; 7 more (PPH422I*) in Professional_profiles were never
  fetched.
  Defined by: A.2.6, A.2.9; 8.3.4 (8x16 chroma prediction), 8.5.11.1 and 8.5.11.2 (2x4 chroma DC), 9.2.1 (nC -2), 8.7
  (chroma edges); JM, ffmpeg
- **Baseline's error-resilience tools: slice groups (FMO) and arbitrary slice order (ASO)** (medium).
  Today: FMO: DR_ERR_UNSUPPORTED, H264_REFUSE_FMO, when num_slice_groups_minus1 > 0 (src/h264_dec.cyr:191). ASO:
  H264_REFUSE_ASO when a slice starts before the last one of its picture (297). The PPS parser reads all seven map
  types but keeps only the type and its change parameters, not run_length_minus1, the rectangles or slice_group_id
  (src/h264_hdrw.cyr:23-25).
  Worth: Without them drishti decodes Constrained Baseline, not Baseline. Old video conferencing and mobile streams.
  JVT: FM1_BT_B and FM2_SVA_C refused outright, FM1_FT_E after 119 pictures. No vector in the corpus uses ASO
  (CHANGELOG.md:1317), so its refusal is held by the unit suite alone.
  Defined by: 8.2.2 (macroblock to slice group map), 7.3.2.2, A.2.1 (Baseline allows both), 7.4.3
- **The Extended profile: SP and SI slices, slice data partitioning** (medium).
  Today: SP / SI: DR_ERR_UNSUPPORTED, H264_REFUSE_SP_SI (src/h264_dec.cyr:194), the slice header parsed in full.
  Partitions A, B, C (nal_unit_type 2 to 4): H264_REFUSE_DATA_PARTITION before any parse (231-232).
  Worth: Close to none in the field; for completeness of the suite: SP1_BT_A and sp2_bt_b stop after 10 pictures. No
  vector uses partitioning (CHANGELOG.md:1317). The whole profile also needs FMO, ASO and interlace.
  Defined by: A.2.3; 8.6, 8.6.1, 8.6.2 (SP / SI decoding); 7.3.2.9.1 to 7.3.2.9.3; JM
- **Concealment, and carrying on after a damaged or lost unit** (medium).
  Today: Any failure is sticky: every later push returns the same code (src/h264_dec.cyr, h264_decoder_push). A lost
  picture is H264_ERR_BAD_REF where frame_num gaps are not allowed (src/h264_dpb.cyr:917), a lost slice
  H264_ERR_MISSING_MB. The only way on is h264_decoder_reset, which also forgets every parameter set
  (src/h264_dec.cyr:146); nothing finds the next key picture for the caller.
  Worth: Live streaming, conferencing and broadcast capture, where a lost packet must cost a blemish and not the
  stream. openh264, the library this family replaces, offers eight concealment settings. A first step is small: skip
  to the next IDR picture keeping the parameter sets.
  Defined by: No normative process; 8.2.5.2 (gaps in frame_num); openh264's ERROR_CON_* methods, ffmpeg's error
  resilience
- **Random access where there is no IDR picture (recovery point, open GOP, gradual refresh)** (medium).
  Today: A decode starts at an IDR picture and nowhere else (0.9.8): after h264_decoder_new or h264_decoder_reset a
  first slice of another type is H264_ERR_BAD_REF. Until then a later I picture decoded, and so did what followed when
  it needed nothing from before the entry; where a B picture's lists lacked such a frame, an index meant for it took
  another picture, a wrong one with no error. The recovery point SEI message is ignored with the rest. An x264
  --open-gop stream with one IDR picture so plays from its start alone. Doing it rightly means refusing or filling
  what refers to pictures from before the entry, B lists and marking commands among them.
  Worth: Tuning into broadcast and seeking in open-GOP files (x264's --open-gop, Blu-ray), and joining streams coded
  with periodic intra refresh, which may hold no second IDR picture at all.
  Defined by: D.1.8 and D.2.8 (recovery_frame_cnt; NOTE 3: infer missing references as mid-grey pictures); ffmpeg
- **Film grain from the film grain characteristics SEI message** (medium).
  Today: Ignored with every SEI message (src/h264_dec.cyr:208). AV1's decoder applies its film grain.
  Worth: Few streams carry it; players that want the picture as mastered. Optional by the standard. After SEI parsing.
  Defined by: D.1.21, D.2.21; SMPTE RDD 5; ffmpeg's h274 synthesis
- **Interlaced: field pictures and picture-adaptive frame/field (PAFF)** (large).
  Today: Refused with DR_ERR_UNSUPPORTED, H264_REFUSE_INTERLACED (src/h264_dec.cyr:81, 184). The slice header parses
  field_pic_flag and bottom_field_flag (src/h264_slice.cyr); picture order count, reference lists, marking, prediction
  and deblocking are for frames alone (src/h264_dpb.cyr:14-15).
  Worth: Broadcast, DVB and Blu-ray 1080i, camcorder footage. The Main and High profiles include interlaced coding, so
  a player cannot claim either whole without it. 77 of the 104 JVT streams held as out of scope are refused for
  interlace (tests/h264/jvt.tsv), PAFF and MBAFF together: by far the largest gap in the suite.
  Defined by: 8.2.1 (field order counts), 8.2.4.2.2, 8.2.4.2.4, 8.2.4.2.5 (field lists), 8.2.5, 8.4.2.1, 8.4.2.2.2,
  8.7, and the field scans of 8.5.6 and 8.5.7; JM, ffmpeg
- **Interlaced: macroblock-adaptive frame/field coding (MBAFF)** (large).
  Today: Refused with DR_ERR_UNSUPPORTED, H264_REFUSE_INTERLACED (src/h264_dec.cyr:81, 184). The flag is parsed
  (src/h264_ps.cyr, mb_adaptive_frame_field_flag); neighbour derivation, CABAC contexts and motion prediction are
  written for frames without MBAFF (src/h264_mb.cyr:6, 305, 401).
  Worth: The same users as PAFF: many broadcast encoders use it. Part of the same 77 refused JVT streams. It touches
  every neighbour rule, so it is best taken after PAFF.
  Defined by: 7.3.4, 6.4.12.2, 8.3.1.2, 8.4.1.2, 8.4.1.3, 8.7, 9.3.3.1.1; JM, ffmpeg
- **4:4:4 (High 4:4:4 Predictive, High 4:4:4 Intra, CAVLC 4:4:4 Intra), separate colour planes and lossless
  macroblocks** (large).
  Today: Refused with DR_ERR_UNSUPPORTED: H264_REFUSE_CHROMA_FORMAT for chroma_format_idc 3 with or without
  separate_colour_plane_flag (src/h264_dec.cyr:185-186), H264_REFUSE_LOSSLESS for qpprime_y_zero_transform_bypass_flag
  (190). colour_plane_id is parsed (src/h264_slice.cyr).
  Worth: Screen recordings (x264's lossless and yuv444 outputs) and mastering. No vector for it is in the gate: 20 or
  so of the 38 in the suite's Professional_profiles folder (PPH444*, PPCV444*) are, and none was fetched.
  Defined by: A.2.7, A.2.10, A.2.11; 8.5.5, 8.5.15 (transform bypass), 8.3.4.5, 7.3.5.3 (Cb and Cr coded as luma),
  CABAC's Cb and Cr block categories (9.3.3.1); JM, x264, ffmpeg
- **Multiview coding (MVC: Stereo High, Multiview High)** (large).
  Today: The second view's units are ignored: prefix NAL (14), subset SPS (15) and coded slice extension (20) return
  DR_OK unread (src/h264_dec.cyr:208-211, 235). The base view is what comes out.
  Worth: 3D Blu-ray and stereo cameras. The suite's MVC folder holds 20 vectors, none fetched. The base view needs
  interlace for part of them. (Depth, Annexes H and I, is a further step with no known user.)
  Defined by: Annex G (G.7, G.8, G.10.1.1 Multiview High, G.10.1.2 Stereo High); JM, JMVC
- **Scalable coding (SVC: spatial, quality and temporal layers)** (large).
  Today: Enhancement layers are ignored as MVC's units are (src/h264_dec.cyr:208-211, 235); the base layer decodes.
  There is no choice of layer or operating point, which AV1's decoder has (av1_decoder_set_operating_point).
  Worth: Conferencing streams (openh264's encoder can make up to 4 spatial and 4 temporal layers). The suite's SVC
  folder is its largest, 73 vectors, none fetched.
  Defined by: Annex F (F.8 decoding, F.10.1.1 Scalable Baseline, F.10.1.2 Scalable High); JSVM; openh264 encodes it

### Encoder

- **Scene cuts found by the encoder** (small).
  Today: A new scene is a P picture of Intra macroblocks until the caller calls h264_encoder_force_key
  (h264_enc_key_due, src/h264_enc.cyr:429: the first picture, the interval, or a forced one). AV1's encoder has it:
  AV1ENC_DECIDE_KEYFRAME, ADR 0005.
  Worth: Seekable files and better first pictures of a scene. AV1's gained -5.90% BD-rate on a natural montage
  (docs/development/roadmap.md, 0.8.10). H.264's montage of four clips comes 1% to 9% over its target today
  (CHANGELOG.md:22).
  Defined by: Encoder's choice; x264 (--scenecut), openh264 (bEnableSceneChangeDetect)
- **Weighted prediction of P pictures** (small).
  Today: Not used: weighted_pred_flag is always 0 (the zeroed PPS record, src/h264_enc.cyr:571-576). The slice header
  writer already codes pred_weight_table (src/h264_hdrw.cyr:481) and the decoder applies it.
  Worth: Fades and flashes, where motion search alone fails and macroblocks fall back to Intra. No measured figure in
  the tree.
  Defined by: 7.3.3.2, 8.4.2.3.2; A.2.2 (Main; Baseline forbids it); x264 (--weightp)
- **More than eight reference pictures** (small).
  Today: H264ENC_REFS_MAX = 8 (src/h264_enc.cyr:88; h264_encoder_set_refs refuses more).
  Worth: Small pictures with repeating content. The tree measured three against one: a gain on one clip, a cost of
  0.5% to 1.1% on two (CHANGELOG.md:248-249), so little is expected.
  Defined by: A.3.1 item h (up to 16 frames); x264 (--ref 16)
- **A new size, frame rate or reference count in mid-stream** (small).
  Today: Size: DR_ERR_BOUNDS for any but the first picture's (src/h264_enc.cyr:1225). Frame rate and references:
  refused after the first picture (319, 368). Bitrate, QP and mode may change. The caller must make a new encoder,
  whose memory drishti never gives back.
  Worth: Conferencing and live streaming that step the resolution down with the bandwidth. openh264 does it.
  Defined by: 7.4.1.2.1 (a new SPS at an IDR picture), C.4.4; openh264 ("dynamic changes to" size and frame rate
  through SetOption), x264_encoder_reconfig
- **Pictures skipped to hold the bitrate** (small).
  Today: The controller always codes a picture: what fits at no QP is coded "bare", all P_Skip, some 10 bytes, or a
  grey key frame (src/h264_enc.cyr:1179, 1396). It never tells the caller to send nothing and never skips early to
  spare quality.
  Worth: Very low bitrates in conferencing: fewer, better pictures in place of coarse ones. Close to what bare
  pictures do already, so mostly a policy and a flag.
  Defined by: Encoder's choice; openh264 (bEnableFrameSkip, on by its RC modes)
- **A peak rate of its own for VBR (maximum bitrate and buffer apart from the target)** (small).
  Today: H264ENC_RC_VBR is held only to the level's MaxBR and MaxCPB (src/h264_rate.cyr), chosen from the size and the
  target; h264_encoder_set_buffer applies to CBR alone. No constant-quality mode with a cap: H264ENC_RC_CQ is a target
  with a QP floor.
  Worth: Streaming services: capped VBR is how adaptive ladders are made. The level is far looser than any service's
  cap.
  Defined by: C.1, A.3.1 i and j; x264 (--vbv-maxrate, --vbv-bufsize, --crf-max), openh264 (iMaxBitrate)
- **Colour, range, aspect ratio and the display's side data in the stream** (small).
  Today: The VUI is always written with the colour unspecified, no aspect ratio, no range flag and no chroma location
  (src/h264_enc.cyr:546-550), and there is no setter. The VUI writer already codes every one of them
  (src/h264_hdrw.cyr:245). No SEI: no mastering display, light level, frame packing, orientation or captions, and no
  access unit delimiter. A transcode of a 4:3, full-range source comes out with both unknown; the decoder hands them
  over since 0.9.8 (h264_decoder_sps), so the setters are what is missing, for AV1's encoder too: to be gone through
  before 0.13.x.
  Worth: Every consumer that writes files or streams: players show wrong colours or shape when it is missing. The VUI
  part is a few setters; MPEG-TS asks for the delimiter. openh264 has the VUI part.
  Defined by: E.1.1, E.2.1; D.1.6, D.1.26, D.1.27, D.1.29, D.1.31, D.1.32; 7.3.2.4; x264 (vui, mastering_display,
  content_light_level, b_aud), openh264 (the bVideoSignalTypePresent group, aspect ratio)
- **A mode for screen content** (small).
  Today: None: the decide bits are the same for every source. The motion search starts from the prediction, zero, and
  the neighbours' and the last picture's vectors, then climbs a hexagon of 16 moves at most (src/h264_me.cyr:15-25,
  37), so a long jump of a scroll is found only when a hint is near it.
  Worth: Screen sharing and recording. H.264 has no palette or block copy, so the gain is a hash or scroll search in
  the reference. AV1's encoder has its screen tools.
  Defined by: Encoder's choice; openh264 (SCREEN_CONTENT_REAL_TIME with scroll detection), x264 (--tune stillimage,
  --me esa)
- **A more thorough motion search** (small).
  Today: One fixed search: SAD hexagon, a ring, then SATD half and quarter rings run at most twice
  (src/h264_me.cyr:15-25, 37-38), luma only; a vector may take a macroblock at most 24 samples outside the picture
  (36). Sub-partitions keep the 8x8's reference (src/h264_enc_p.cyr, h264_enc_p_quarter). No vector is refined by the
  real cost.
  Worth: Small on what was measured: against x264 veryslow, which has all of it, drishti needs 0.2% fewer bits by luma
  and 0.9% more counting chroma (CHANGELOG.md:247-250). Fast sport and large pictures were not measured.
  Defined by: Encoder's choice; x264 (--me umh/esa/tesa, --subme 7 to 11, chroma ME)
- **Parameter sets as the caller wants them: their ids, and whether they are repeated** (small).
  Today: The SPS and PPS ids are always 0 (the records are zeroed, src/h264_enc.cyr:h264_enc_sps and h264_enc_pps),
  and both sets go in front of every key frame (h264_enc_unit, src/h264_enc.cyr:1562). No setting changes either. The
  encoder never writes an end of sequence or end of stream unit.
  Worth: Joining streams of several encoders into one, MP4 files that keep the sets only in the sample entry, and
  conference servers that switch between senders. It belongs beside the MP4 framing item.
  Defined by: 7.3.2.1, 7.3.2.2, 7.4.1.2.1, 7.3.2.5, 7.3.2.6; x264's i_sps_id and b_repeat_headers, openh264's
  eSpsPpsIdStrategy
- **CABAC** (medium).
  Today: entropy_coding_mode_flag is always 0 (h264_enc_pps, src/h264_enc.cyr:569-571); every writer refuses a CABAC
  slice with DR_ERR_UNSUPPORTED (src/h264_mbw.cyr:223, 390, 462). src/h264_cabac.cyr is a decoder alone; the only
  encoder is the test port scripts/refs/h264_cabac_enc_ref.py. The encoder weighs choices by bits the CAVLC writer
  counts, so it needs an estimator over context states.
  Worth: Fewer bits at every rate for the same choices. openh264's encoder has it (the gate makes such streams:
  scripts/conformance-h264.py:1615, 1626), so this is a gap against the library being replaced. No measured figure in
  the tree.
  Defined by: 9.3, 9.3.4 (encoding, informative); A.2.2; x264, openh264 (iEntropyCodingModeFlag 1)
- **The 8x8 transform and Intra_8x8 (High profile)** (medium).
  Today: transform_8x8_mode_flag is never set (the PPS record is zeroed: src/h264_enc.cyr:571-576), and
  src/h264_ftx.cyr holds 4x4 transforms alone. The CAVLC macroblock writer already codes transform_size_8x8_flag and
  8x8 residuals (src/h264_mbw.cyr:247, 405).
  Worth: Detailed pictures and larger sizes, 720p and up. No measured figure in the tree.
  Defined by: A.2.4; 8.3.2, 8.5.13; x264 (--8x8dct, i8x8)
- **Trellis quantisation** (medium).
  Today: A fixed dead zone: rounding offset 21/64 for Intra, 18/64 for Inter blocks (src/h264_enc.cyr:84-85). A 4x4
  block keeps all its levels or none (h264_enc_p_luma, src/h264_enc_p.cyr:118; h264_enc_i4_block); no single level is
  weighed.
  Worth: The tree's nearest figures: x264 veryslow, which does this, needs 1.5% fewer bits than drishti for intra
  pictures (CHANGELOG.md:364), and AV1's trellis gave -3.25% to -4.11% on natural clips.
  Defined by: Encoder's choice; x264 (--trellis 1, 2), JM's RDOQ, AV1's own src/av1_enc_trellis.cyr
- **A QP for each macroblock: adaptive quantisation, and the caller's own QP map** (medium).
  Today: One QP a picture: every macroblock record takes the slice's (src/h264_enc.cyr:1119), so mb_qp_delta is always
  written 0. The writer itself can code any step (src/h264_mbw.cyr:121).
  Worth: Better looking pictures at the same bits, faces and flat areas above all; regions of interest for
  conferencing. Both reference encoders have it on by default or offer it, and the tree's comparisons switch it off in
  them (docs/benchmarks.md:184).
  Defined by: 7.4.5 (mb_qp_delta); x264 (--aq-mode, --aq-strength, quant offsets, mb_info), openh264
  (bEnableAdaptiveQuant, background detection)
- **Long-term references, and recovery from loss without a key frame** (medium).
  Today: Every picture is a short-term reference and the sliding window drops the oldest (h264_enc_hold,
  src/h264_enc.cyr:1497). No memory management operation and no list modification is ever written, though the header
  writers can (src/h264_hdrw.cyr:465, 507).
  Worth: Conferencing: after a loss the encoder predicts from a picture the receiver is known to hold, instead of
  sending a key frame. Also static scenes and uncovered background. openh264 has it, so it is a gap against the
  library replaced.
  Defined by: 7.3.3.1, 7.3.3.3, 8.2.5.4, 8.2.4.3; openh264 (bEnableLongTermReference, ENCODER_LTR_RECOVERY_REQUEST,
  marking feedback), x264_encoder_invalidate_reference
- **Several slices a picture: by count, by macroblocks, by bytes** (medium).
  Today: One slice, always from macroblock 0 to the last (src/h264_enc.cyr:2, 1361; first_mb_in_slice left 0). The
  deblocking option disable_deblocking_filter_idc 2 is therefore not offered either (h264_encoder_set_deblock takes on
  or off).
  Worth: RTP and WebRTC, where a slice should fit a packet and a loss should cost a strip, and the way to encode one
  picture on several threads. openh264 has four slice modes.
  Defined by: 7.3.3, 7.4.3; x264 (--slices, --slice-max-size, --slice-max-mbs), openh264 (SM_FIXEDSLCNUM, SM_RASTER,
  SM_SIZELIMITED, uiMaxNalSize)
- **Temporal layers and pictures that may be dropped** (medium).
  Today: Every picture is a reference (nal_ref_idc 3 or 2: src/h264_enc.cyr:585, 592) and refers to the last ones.
  pic_order_cnt_type 2 (533) would itself allow no two non-reference pictures in a row.
  Worth: Conference servers that forward a lower frame rate to a weak receiver without coding again. openh264 has it.
  Defined by: 7.4.1 (nal_ref_idc), 8.2.1.3; Annex F's prefix NAL unit for temporal_id; openh264 (iTemporalLayerNum up
  to 4)
- **Periodic intra refresh, and key pictures that are not IDR pictures** (medium).
  Today: The only Intra pictures are IDR pictures (h264_enc_sh, src/h264_enc.cyr:579-585). No column of forced Intra
  macroblocks, no open GOP, no recovery point SEI, and constrained_intra_pred_flag always 0.
  Worth: Low-delay streaming through a small buffer: no burst at a key frame. In CBR today a key frame that fits the
  level but not the buffer is kept, and the pictures after it pay (docs/api.md:334-335).
  Defined by: D.2.8, 7.4.2.2 (constrained_intra_pred_flag); x264 (--intra-refresh, --open-gop, --constrained-intra)
- **HRD parameters, buffering SEI and filler for a strict CBR stream** (medium).
  Today: The encoder keeps to the level's buffers but declares nothing: nal_hrd and vcl_hrd flags stay 0, no SEI unit
  and no filler is ever written (src/h264_enc.cyr:546-566, 1562). H264ENC_RC_CBR lets the channel idle. The SPS writer
  can code both HRDs (src/h264_hdrw.cyr:223).
  Worth: Broadcast, cable and Blu-ray, whose multiplexers require them.
  Defined by: E.1.2, E.2.2, D.1.2, D.1.3, C.1, 7.3.2.7 (filler); x264 (--nal-hrd vbr/cbr, --filler), openh264
  (iPaddingFlag)
- **Scaling matrices, a chroma QP offset, and psychovisual tuning** (medium).
  Today: Never used: no scaling list, chroma_qp_index_offset 0 (the zeroed PPS: src/h264_enc.cyr:571-576), and choices
  are made by squared error alone (h264_enc_cost, the header's THE COST). No denoising of the source.
  Worth: How pictures look at low rates, not PSNR; the tree judges by PSNR only, so a perceptual measure has to come
  with it. Scaling matrices need the High profile.
  Defined by: 7.3.2.1.1.1, 7.4.2.2; x264 (--cqm, --chroma-qp-offset, --psy-rd, --nr, --tune), openh264
  (bEnableDenoise)
- **B pictures** (large).
  Today: Not coded: pictures are I or P (h264_enc_sh, src/h264_enc.cyr:579), pic_order_cnt_type is always 2 (533),
  max_num_reorder_frames always 0 (565), profile_idc always 66 (527). The macroblock writer refuses a B macroblock
  with DR_ERR_UNSUPPORTED (src/h264_mbw.cyr:31, 223, 389-390). The slice header writer already writes B slices, and
  the decoder predicts them.
  Worth: The largest step in compression left, with CABAC. No figure in the tree: drishti is measured against x264
  Baseline only. openh264 has none, so it is beyond the charter.
  Defined by: A.2.2; 8.4.1.2 (direct), 8.4.2.3 (bi-prediction), 8.2.1.1; x264 (--bframes, --b-adapt, --b-pyramid,
  --direct, --weightb)
- **Lookahead and macroblock-tree rate allocation** (large).
  Today: None: one picture in, one access unit out, and the controller plans from the past alone (src/rc.cyr:4, "one
  pass, no lookahead"). The encoder has no way to hold pictures back or to be drained at the end.
  Worth: Large on still or slowly moving content and near scene cuts. Untold its length, a clip carries its key
  frame's debt: 6% over the target across 5 seconds at 300 kb/s (CHANGELOG.md:23). x264's comparisons in the tree have
  it off or unused (docs/benchmarks.md:215-216).
  Defined by: Encoder's choice; x264 (--rc-lookahead, --mbtree, --b-adapt)
- **Spatial layers and simulcast from one input** (large).
  Today: None: one size an encoder, and a picture of another size is refused with DR_ERR_BOUNDS
  (src/h264_enc.cyr:1225). A caller can run several encoders, with nothing shared and no scaler.
  Worth: Conferencing servers. openh264 has both forms; simulcast with a downscaler and shared motion is the useful
  half today, SVC syntax has few receivers.
  Defined by: Annex F (F.10.1.1 Scalable Baseline); openh264 (iSpatialLayerNum up to 4, bSimulcastAVC)
- **Other formats: 4:2:2, 4:4:4, monochrome, 10 bits, lossless** (large).
  Today: h264_enc_source_ok refuses all but three 8-bit planes of 4:2:0 with DR_ERR_BOUNDS (src/h264_enc.cyr:608-611).
  QP 0 is not lossless. AV1's encoder takes every format and depth and codes lossless.
  Worth: Intermediate and archive files, screen recordings with sharp colour. The decoder must have each first, since
  the encoder reconstructs with the decoder's code.
  Defined by: A.2.5 to A.2.11, 8.5.15; x264 (i_csp, i_bitdepth, QP 0)
- **Interlaced encoding** (large).
  Today: Not coded: frame_mbs_only_flag is always 1 (src/h264_enc.cyr:537) and there is no way to say the source is
  interlaced.
  Worth: Archives of interlaced tape and broadcast delivery. openh264 has none. After interlaced decoding.
  Defined by: 7.3.4, 8.2.1, D.2.3 (pic_struct); x264 (--tff, --bff, --fake-interlaced)

### What a caller is offered

- **Low-delay output by max_num_reorder_frames** (small).
  Today: A picture comes out only when the DPB is full, at an IDR picture or mmco 5, or at a flush.
  max_num_reorder_frames is read, but used only to decide what a stopped decode may release (src/h264_dpb.cyr:279,
  1338). A picture also counts as finished only when the next one's first slice arrives (src/h264_dec.cyr:282), though
  all its macroblocks are decoded, and an access unit delimiter does not end it (235).
  Worth: Players and conferencing: up to max_dec_frame_buffering + 1 pictures of delay that the stream says it does
  not need. The documented way round (a flush after each access unit) is right only for streams without reordering.
  Defined by: C.4.5.3 (bumping, today's rule), E.2.1 (max_num_reorder_frames), 7.4.1.2.3 (what begins an access unit);
  openh264 and ffmpeg's low-delay mode. (Since 0.9.8 the number also holds back a picture that a buffer size coded too
  small gives up too soon; it never makes one come sooner.)
- **What the stream says about its pictures: colour, range, aspect ratio, frame rate, profile and level** (small).
  Today: The VUI is parsed whole into the SPS record and has accessors (h264_sps_colour_primaries, _video_full_range,
  _sar_width, _time_scale: src/h264_ps.cyr), but the decoder never reads them, h264_decoder_output returns samples
  alone. h264_decoder_sps(dec) gives the SPS of the last slice decoded, and docs/api.md names its accessors (0.9.8).
  Left: output lags decoding, and nothing ties a picture handed out after a change of sequence to the SPS it was coded
  under.
  Worth: Every consumer that shows a picture: without the matrix, range and aspect ratio it guesses the colours and
  the shape (full range against limited, BT.601 against BT.709).
  Defined by: E.1.1, E.2.1, 7.4.2.1.1; openh264's DECODER_OPTION_GET_SAR_INFO, _PROFILE, _LEVEL
- **A caller's timestamp carried through the decoder** (small).
  Today: h264_decoder_push takes a unit and nothing else (src/h264_dec.cyr:212); the output side offers the picture
  and its PicOrderCnt (437, 439). Pictures leave in another order than they came, so the caller must match them up
  itself.
  Worth: Every player and transcoder of a stream with B pictures: presentation times belong to access units in
  decoding order.
  Defined by: No clause; openh264 (uiInBsTimeStamp, uiOutBsTimeStamp), ffmpeg (pts)
- **MP4's framing: length-prefixed units and the avcC record, both ways** (small).
  Today: Decode: Annex B, or one unit at a time with its length field already taken off by the caller
  (docs/api.md:252-253). No splitter for length-prefixed samples and no reader of avcC. Encode: Annex B only
  (h264_enc_unit, src/h264_enc.cyr:1562), and no call gives the SPS and PPS on their own; the caller must cut them out
  of a key frame.
  Worth: Anything that reads or writes MP4, MKV, FLV or WebRTC's SDP. Demuxing stays out of drishti's scope
  (docs/development/roadmap.md:398); this is only the framing of the units.
  Defined by: ISO/IEC 14496-15 (avcC); x264's b_annexb 0 and x264_encoder_headers, openh264's EncodeParameterSets
- **A whole clip, or one picture, in one call** (small).
  Today: None for H.264: the caller runs h264_encoder_encode picture by picture and joins the units. AV1 has
  av1_encode_ivf, av1_encoder_encode_ivf, av1_encode_keyframe and av1_encode_keyframe_ivf (src/av1_enc.cyr:6327-6421),
  which also check every picture first and tell the controller the clip's length.
  Worth: Small tools, thumbnails and tests; the same calls for both families.
  Defined by: No clause; AV1's API in this tree
- **A level or profile asked for by the caller** (small).
  Today: The level is always the lowest that holds the size, rate, references and target (h264_enc_level,
  src/h264_enc.cyr); it can be read after the first picture (h264_encoder_level) but not set or capped. Level 1b is
  never used (447-448). The profile is always Constrained Baseline (527-528).
  Worth: Conferencing and devices that negotiate a level (SDP's profile-level-id) and must refuse to go past it before
  coding begins.
  Defined by: A.3.1, Table A-1; x264 (--level, --profile), openh264 (uiLevelIdc, uiProfileIdc)
- **What a picture handed out is: key or not, picture type, QP, reference or not** (small).
  Today: h264_decoder_output gives the samples and h264_decoder_output_poc the order count (src/h264_dec.cyr:437-439),
  and nothing else. h264_decoder_last_slice (src/h264_dec.cyr:164) is the header of the last slice pushed, not of the
  picture handed out, which with B pictures is another one. AV1's list has the same item; H.264's does not.
  Worth: Players and editors that build a seek index or step to key frames, and analysis tools. It fits with the
  caller's timestamp item, since both are fields kept with a DPB slot.
  Defined by: 7.4.1, 7.4.3 (nal_ref_idc, slice_type, frame_num, idr_pic_id); openh264's DECODER_OPTION_IS_REF_PIC,
  _FRAME_NUM, _IDR_PIC_ID, _TEMPORAL_ID; ffmpeg's pict_type and key frame flag
- **A whole clip or one picture decoded in one call** (small).
  Today: Only the streaming calls exist: push, output, flush (src/h264_dec.cyr:212, 437, 450, 486). AV1 has
  av1_decode_stream and av1_decode_obus (src/av1_dpb.cyr:704, 736). The H.264 list has the encoder's half of this item
  only.
  Worth: Thumbnails, small tools, tests, and the same calls for both families.
  Defined by: No clause; AV1's API in this tree
- **SEI messages through the API** (medium).
  Today: All SEI units are ignored unread (src/h264_dec.cyr:208, 235): no parser exists for any of them. The same for
  access unit delimiters and filler data.
  Worth: Players and transcoders: closed captions, HDR, rotation of phone footage, 3D packing, 3:2 pull-down and
  timecodes. As a minimum, hand the caller the payloads by type.
  Defined by: 7.3.2.3, D.1 and D.2: picture timing with pic_struct and timecodes (D.2.3), buffering period (D.2.2),
  T.35 user data (D.2.6: captions, HDR10+), unregistered user data (D.2.7), recovery point (D.2.8), frame packing
  (D.2.26), display orientation (D.2.27), mastering display (D.2.29), content light level (D.2.31), alternative
  transfer (D.2.32)

### Speed

- **Speed settings between fast and full** (small).
  Today: Six decide bits (src/h264_enc.cyr:76-82) give in practice two speeds: whole-macroblock motion alone, 28.3
  pictures a second at 352x288, and everything, 5.5 (docs/benchmarks.md). Intra choices are left out only where
  they could not cost less (0.9.8; the stream is the same). The shortcuts measured at 0.9.5 were left out and are not offered.
  Worth: Anything near real time: openh264 at its highest complexity codes 856 pictures a second on the same clips,
  x264 medium 253. The shortcuts' prices are known: +0.9% for early P_Skip, +0.8% to 2.4% for partitions only where
  8x8 wins, +0.6% to 1.8% for Intra only where its SATD comes near (CHANGELOG.md:260-261).
  Defined by: Encoder's choice; x264's ten presets, openh264's three complexities

### Evidence

- **The base layer of a real MVC or SVC stream decoded in the gate** (small).
  Today: docs/api.md:266 says the base layer decodes, but the only witness is hand-made one-byte units of types 14,
  15, 19 and 20 being ignored (tests/h264_hdr.tcyr, test_dec_stream). No stream of the suite's MVC (20) and SVC (73)
  folders was fetched, nor of Professional_profiles (38): the manifest covers the main and FRExt folders alone.
  0.9.8's audit decoded 16 of the MVC streams (14 equal to ffmpeg on every picture, 2 refused as interlaced) and 10
  SVC layer streams (all equal); none is in the gate.
  Worth: Whoever plays a conferencing or 3D stream: the claim is untested. Pinning the three folders also shows each
  refusal on a real stream, as the 104 others are.
  Defined by: ITU-T H.264.1's MVC, SVC and Professional_profiles folders (build/h264-spec/readme.txt)
- **JM's reference decoder built as a judge** (small).
  Today: Not built (it needs the maintainer's permission). B pictures are judged by one-thread ffmpeg and this
  machine's Vulkan decoder, since openh264 does not decode them all as the standard says; ffmpeg departs from the
  standard in the places docs/sources.md lists. Level 6 streams of the encoder have ffmpeg and drishti alone.
  Worth: It settles the two disputed cases without one machine's hardware, and it is the judge that interlaced, 4:4:4,
  SP / SI and MVC work would need.
  Defined by: ITU-T H.264.2 (JM)
- **Random whole-decoder streams, and order count types 1 and 2 with non-reference pictures, in the gate** (small).
  Today: The random stream generator that compared 3,099 streams with ffmpeg at 0.9.3 lies in the gitignored
  build/h264-review-093/A and runs in no gate; nor do those of 0.9.8's audit, which compared 7,123 x264 and 1,121
  openh264 streams with ffmpeg and found one defect. pic_order_cnt_type 1 and 2 with non-reference pictures are held by
  unit tests alone; no stream has them.
  Worth: A change to the decoder (interlace, depth, SIMD) is held today by a fixed corpus and mutated seeds; this
  catches what neither exercises.
  Defined by: 8.2.1.2, 8.2.1.3; the whole decoding process
- **The encoder measured on large pictures, long clips and with the others' tools on** (small).
  Today: Compression is measured at 352x288 over 30 pictures, bitrates over 90 at most (docs/benchmarks.md:183, 200),
  with adaptive quantisation off in x264 and openh264, one reference, and x264 at Baseline. Larger sizes are coded in
  the gate for correctness only. PSNR is the only measure.
  Worth: Whoever chooses drishti over x264: nothing says how it does at 720p or 1080p, over a minute, or against x264
  High as people run it.
  Defined by: No clause; scripts/h264-bd.py, scripts/h264-bench.py

## H.265

Added by 0.10.7's audit (2026-12-29), against libde265 1.1.3, which this family replaces, and ffmpeg 9.1's hevc decoder;
file and line numbers are 0.10.7's. An encoder is out of the family's charter (ADR 0001), and so is not an item.

### Decoder

- **Range extensions: 4:2:2 and 4:4:4 chroma, 12 bits and more, and their coding tools** (large).
  Today: Refused by name at the first slice that needs one (`chroma-format`, `bit-depth`, `range-extension`:
  h265_refusal_of, src/h265_slice.cyr:165). Of the 49 streams of that kind in the scope section 2 decode, which use
  none of it.
  Worth: Editing and archive formats, screen sharing; the user's first choice for after v1.0.
  Defined by: 7.3.2.2.2, 7.3.2.3.2, A.3.5; libde265 decodes them in part, ffmpeg whole
- **Monochrome (4:0:0) alone** (medium).
  Today: Refused as `chroma-format`, though a DrFrame can hold one plane.
  Worth: Alpha and depth pictures, and HEIF, which codes them so. The least of the range extensions.
  Defined by: 6.2, 7.3.8.8, A.3.5
- **Screen content coding: palette, intra block copy, adaptive colour transform** (large).
  Today: Refused as `screen-content`: 15 streams of the scope section.
  Worth: Remote desktops. Few encoders write it.
  Defined by: 7.3.8.13, 8.6.1, 8.6.8, A.3.7
- **Upper layers: a second view (MV-HEVC), a larger picture (SHVC), depth, alpha as an auxiliary layer** (large).
  Today: Units above layer 0 are passed over (h265_dec_ignores, src/h265_dec.cyr:228), and the caller is not told that
  there were any. The base layer decodes.
  Worth: Stereo video, and the alpha that phones' and Apple's encoders write.
  Defined by: Annexes F to I; ffmpeg's view_ids
- **Making up what is missing: a lost reference picture, a lost part of one** (medium).
  Today: A list that has a picture which is not there is H265_ERR_MISSING_REF (src/h265_mv.cyr:153), a picture that is
  not whole H265_ERR_MISSING_CTB; the caller resumes at the next IRAP picture (h265_decoder_resume).
  Worth: A player that would rather show something. A policy choice, and may be refused for good.
  Defined by: 8.3.3 for BLA and CRA pictures alone; libde265 makes one up and warns (de265_get_warning)
- **Decoding less on purpose: IRAP or reference pictures alone, no deblocking, no sample adaptive offset** (small).
  Today: Temporal sub-layers can be left out (h265_decoder_set_highest_tid); every picture that is decoded is filtered.
  Worth: Thumbnails, scrubbing, slow machines.
  Defined by: libde265's DISABLE_DEBLOCKING and DISABLE_SAO parameters; ffmpeg's skip_frame and skip_loop_filter
- **Pictures more than 16384 samples on a side** (small).
  Today: DR_ERR_OVERSIZE at the SPS (src/h265_ps.cyr:816), by the one cap every family's frames have.
  Worth: Little: levels 6 to 6.2 allow 16,888, 6.3 25,328, and 7 to 7.2 33,776; streams that long and narrow are rare.
  Defined by: A.4.1
- **The default display window** (small).
  Today: Read and dropped (src/h265_ps.cyr:718). The conformance window is cropped to.
  Worth: Little; encoders seldom write one, and players mostly do not follow it.
  Defined by: E.2.1, E.3.1; ffmpeg's apply_defdispwin
- **Fields joined to frames, and which of the two a field is** (medium).
  Today: Each field comes out as a picture of half the height, and h265_sps_field_seq says that they are fields. Which
  is the top one stands in the picture timing SEI message, which is not read.
  Worth: Broadcast streams.
  Defined by: D.2.3, D.3.3 (pic_struct); HM writes frames

### What a caller is offered

- **What a picture that comes out is: IRAP or not, its type, TemporalId, QP, and the SPS it was coded under** (small).
  Today: Its order count, the caller's tag, and whether a hash held it. h265_decoder_sps is that of the picture begun
  last, which at a change of sequence is ahead of the one that comes out.
  Worth: Players at a change of colours or size; analysis.
  Defined by: libde265's de265_get_image_NAL_header, de265_get_image_full_range_flag and the three beside it
- **MP4's framing: length-prefixed units and the hvcC record** (small).
  Today: The caller takes the length fields off and pushes the record's parameter sets first.
  Worth: Every file that is not a bare byte stream. H.264's list has the same item.
  Defined by: ISO/IEC 14496-15; `dec265 -n`
- **SEI messages by type: mastering display, content light level, the alternative transfer, T.35 (captions, HDR10+),
  time codes, orientation, film grain; and Dolby Vision's units of type 62** (medium).
  Today: Every message but the picture's hash is passed over (src/h265_dec.cyr, h265_decoder_push).
  Worth: HDR that is tone-mapped as its maker meant.
  Defined by: Annex D; ffmpeg gives them as side data
- **Pictures held without a copy, or put into the caller's memory; 8-bit planes** (medium).
  Today: A picture is valid until the next call and 16 bits a sample; dr_frame_copy keeps it. (The common list has the
  same of all families.)
  Worth: A player's memory traffic.
  Defined by: libde265's de265_set_image_allocation_functions, and its 8-bit planes

### Speed

- **SIMD kernels, and threads: wavefronts, tiles, frames** (large).
  Today: None; docs/benchmarks.md has what that costs against libde265 with SIMD and ffmpeg. H.265's wavefronts and
  tiles are made for threads.
  Worth: 4K in real time.
  Defined by: 6.5.1, 9.3.2.2 (WPP); libde265's de265_start_worker_threads

### Evidence

- **Streams of hardware encoders and of devices in the gate, and a part of the gate in CI** (medium).
  Today: The gate has the published streams, x265's and the port's; 0.10.7's audit gave the decoder more than 750
  streams of one GPU's encoder once, by hand. CI has the suites and the fuzzers alone.
  Worth: Other makers' encoders are where other habits show.
  Defined by: No clause

## VP8 and VP9

Added by 0.11.9 (2027-01-01), against libvpx 1.17.0, which this family replaces: every control of its `vp8cx.h` and `vp8dx.h`, every
field of its encoder's configuration and every option of `vpxenc` and `vpxdec` was gone through, what serves its own tests and
tools left aside; file and line numbers are 0.11.9's.
All of both formats decodes, so the decoders' list is of conveniences; the encoders' is of quality, speed and uses.

### Decoder

- **Fewer layers than a stream has: up to a spatial layer, or up to a temporal one** (small).
  Today: Every frame of a chunk is decoded and the last one shown comes out (vp9_decoder_decode, src/vp9_dec.cyr:468); the
  caller can leave chunks out, and the frames of a superframe's index, by its own reading.
  Worth: Video calls: one stream sent once, and decoded at the size a window has.
  Defined by: libvpx's VP9_DECODE_SVC_SPATIAL_LAYER; `vpxdec --svc-decode-layer`
- **Making up what is missing: a lost or damaged frame hidden by what was before it** (medium).
  Today: The first error stops the decoder; the caller goes on at the next key frame (vp8_decoder_reset, vp9_decoder_reset).
  Worth: Video calls over networks that lose packets. A policy choice, and may be refused for good.
  Defined by: No clause; libvpx's VPX_CODEC_USE_ERROR_CONCEALMENT (VP8 alone), VP8D_GET_FRAME_CORRUPTED
- **VP8's post-processing: deblocking, blocks of a macroblock, noise added, quality taken from the picture before** (medium).
  Today: None; the picture is the format's own.
  Worth: Old streams at very low rates look better; no reference, and no MD5, has it.
  Defined by: No clause; libvpx's VP8_SET_POSTPROC; `vpxdec --postproc`, `--mfqe`
- **Decoding less on purpose: no loop filter, key frames alone** (small).
  Today: Every frame that is decoded is filtered; vp8_decoder_key_frame says which chunks a caller may begin at.
  Worth: Thumbnails, scrubbing, slow machines.
  Defined by: libvpx's VP9_SET_SKIP_LOOP_FILTER
- **Pictures at the size the stream asks for** (medium).
  Today: The caller is told (vp8_decoder_scale_x and _y, vp9_decoder_render_width and _height) and scales.
  Worth: Streams of calls that lower their size for a while. libvpx's decoder does not do it either; `vpxdec --scale` does.
  Defined by: RFC 6386, 9.1; VP9, 7.2.6
- **A VP8 frame in pieces: its partitions one by one; frames whose partitions are encrypted** (small).
  Today: A frame is one buffer.
  Worth: Packets as RTP brings them; old protected streams. The second may be refused for good.
  Defined by: libvpx's VPX_CODEC_USE_INPUT_FRAGMENTS, VPXD_SET_DECRYPTOR
- **The pictures a decoder refers to, read and set by the caller** (small).
  Today: They are the decoder's own.
  Worth: Tests, and repair of a call's state by another way than a key frame.
  Defined by: libvpx's VP8_SET_REFERENCE, VP8_COPY_REFERENCE, VP9_GET_REFERENCE

### Encoder

- **VP8: pictures coded ahead of their turn, hidden, out of what is to come** (medium).
  Today: altref is the golden picture before the last golden one (src/vp8_enc.cyr:64); the encoder looks at nothing ahead.
  Worth: The largest loss against vpxenc: 21.1% more bits on `calendar`, 15.5% on `square` (docs/benchmarks.md). VP9's
  lookahead (src/vp9_look.cyr) is the model: there it saves 12%.
  Defined by: RFC 6386, 9.7 (show_frame); libvpx's VP8E_SET_ENABLEAUTOALTREF
- **Hidden and key pictures filtered over time before they are coded** (medium).
  Today: They are the source's own samples.
  Worth: Noise is not coded into what every later picture refers to; some percent on noisy footage.
  Defined by: Encoder's choice; libvpx's ARNR settings, VP9E_SET_KEY_FRAME_FILTERING
- **VP9: hidden pictures within hidden ones, groups as long as their content allows, how much each block is worth to those
  that refer to it** (medium).
  Today: One hidden picture a group, groups of one length set by the caller, none in a fade (src/vp9_look.cyr:99).
  Worth: libvpx gains some percent by each. In three of eight clips the first group behind a key frame would be better without.
  Defined by: Encoder's choice; `vpxenc --auto-alt-ref=2` and above, `--min-gf-interval`, `--enable-tpl`
- **Two passes, or rate control that looks ahead** (medium).
  Today: One pass that learns of a picture when it is coded (ADR 0004); a scene's key frame is not foreseen, and a long clip with a
  scene every 12 pictures ends 4% over its target.
  Worth: Bits where they are needed before they are needed. The common list has the same of all families.
  Defined by: Encoder's choice; `vpxenc --passes=2`, `--bias-pct`, `--minsection-pct`, `--maxsection-pct`, `--corpus-complexity`,
  the factors behind `--use-vizier-rc-params`
- **Golden pictures finer than the others, under CBR or at a fixed index** (small).
  Today: A golden picture is coded as any other is (every eighth in VP8, every fourth in VP9); key frames and hidden ones are finer, and
  the hidden one's index at a fixed one can be set.
  Worth: Calls with little motion, which hide nothing and seldom have a key frame: what is fine in one picture stays for the next ones.
  Defined by: Encoder's choice; libvpx's VP8E_SET_GF_CBR_BOOST_PCT, VP9E_SET_GF_CBR_BOOST_PCT, VP9E_SET_FRAME_PERIODIC_BOOST
- **A quantizer that changes within a frame: segments by detail, by motion, for a region the caller names, or refreshed in
  turn** (medium).
  Today: Neither encoder writes segments; a frame has one index. Both decoders read them.
  Worth: Better looking pictures at the same bits, faces and flat areas above all; calls without large key frames.
  Defined by: RFC 6386, 9.3; VP9, 6.2.11; libvpx's aq-mode 1 to 4, VP9E_SET_ALT_REF_AQ, VP8E_SET_ROI_MAP, VP9E_SET_ROI_MAP,
  active maps
- **Coefficients chosen by what they cost (a trellis)** (medium).
  Today: Each is rounded by itself (vp8_quant, src/vp8_ftx.cyr:109; vp9_quant, src/vp9_ftx.cyr:606). AV1's encoder here has one.
  Worth: Some percent in every encoder that does it.
  Defined by: Encoder's choice
- **A frame decided twice, the second time by the probabilities that the first came to** (small).
  Today: Once, by those of the frame before.
  Worth: 1.0% fewer bits for twice the time in VP9, 3 to 4% of a page of text (measured at 0.11.7).
  Defined by: Encoder's choice
- **Speeds: from the best there is to real time** (large).
  Today: One speed, near vpxenc's slowest; what is decided can be switched off (VP8ENC_DECIDE_*, VP9ENC_DECIDE_*), not searched less.
  Worth: Calls, live streams, long films. Needs threads and SIMD too.
  Defined by: Encoder's choice; `vpxenc --cpu-used`, `--rt`, VP8E_SET_STATIC_THRESHOLD
- **Other goals than squared error: SSIM, screens, film grain; noise taken out first** (medium).
  Today: Squared error alone.
  Worth: How pictures look at low rates. A perceptual measure has to come first.
  Defined by: Encoder's choice; libvpx's tune, tune-content, screen-content-mode, noise-sensitivity
- **The offsets of the other quantizers: of DC, of chroma, of VP8's Y2** (small).
  Today: All 0; both decoders read them.
  Worth: Chroma at low rates.
  Defined by: RFC 6386, 9.6; VP9, 6.2.9; libvpx's VP9E_SET_DELTA_Q_UV
- **Pictures left out, or coded smaller, to keep a rate** (medium).
  Today: CBR shows the last picture again where none fits; the size of a stream's pictures is the first one's. VP9 predicts from
  references of another size, which the decoder has (src/vp9_inter.cyr) and the encoder does not use; VP8 changes size at key frames.
  Worth: Calls over a line that gets worse.
  Defined by: VP9, 6.2.5, 8.5.2.3; libvpx's rc_dropframe_thresh, VP9E_SET_POSTENCODE_DROP, rc_resize_allowed, VP8E_SET_SCALEMODE; the common
  list has a change of size
- **Bounds on one picture: how far over or under, a key frame's most, an inter frame's most; how full CBR's buffer is to be** (small).
  Today: CBR's buffer alone, and a key frame that has to be one may go past it. Its size and its start can be set; what it is steered to cannot.
  Worth: Lines with little delay.
  Defined by: libvpx's undershoot and overshoot, rc_buf_optimal_sz, VP8E_SET_MAX_INTRA_BITRATE_PCT, VP9E_SET_MAX_INTER_BITRATE_PCT,
  VP9E_SET_DISABLE_OVERSHOOT_MAXQ_CBR
- **What a frame refers to and what it replaces, chosen by the caller, and no loop filter where nothing refers to it; temporal and spatial
  layers** (large).
  Today: The encoder's own order (src/vp9_enc_p.cyr:40, src/vp8_enc.cyr:64). Layers need it, and references of another size.
  Worth: Video calls of many, recovery from loss without a key frame.
  Defined by: libvpx's frame flags (VP8_EFLAG_*), temporal layers, VP9E_SET_SVC, VP9E_SET_DISABLE_LOOPFILTER's 1
- **Streams that survive loss: no context from the frame before, no adaptation behind it** (small).
  Today: error_resilient_mode 0, frame_parallel_decoding_mode 0, every frame's contexts kept (vp9_enc_header, src/vp9_enc.cyr:1299).
  Worth: A lost frame costs its picture and not all that follow; decoders may begin a frame before the last is done.
  Defined by: VP9, 7.2; RFC 6386, 19.2; `vpxenc --error-resilient`, `--frame-parallel`, VP8_EFLAG_NO_UPD_ENTROPY
- **VP9's other profiles: 4:2:2, 4:4:0, 4:4:4, 10 and 12 bits** (medium).
  Today: Profile 0 (vp9_enc_takes, src/vp9_enc.cyr:1813). The decoder has all four. The user's decision for this arc (2026-12-29).
  Worth: HDR, and editing.
  Defined by: VP9, 7.2; `vpxenc --profile`, `--bit-depth`
- **What the stream says of its pictures: colours, range, the size to show them at** (small).
  Today: VP9's color_space 0, color_range 0 and render_size the frame's own; VP8's colour bit 0, no scaling asked for.
  Worth: A player that shows BT.709 as BT.709. The caller's container can say it meanwhile.
  Defined by: VP9, 7.2.2, 7.2.6; RFC 6386, 9.1, 9.2
- **VP9's levels: held to one, or told which one a stream needs** (small).
  Today: Neither; drishti's H.264 encoder has them.
  Worth: Hardware decoders.
  Defined by: VP9, Annex A; `vpxenc --target-level`, VP9E_GET_LEVEL
- **Key frames not too close together; VP9's intra-only frames** (small).
  Today: An interval at which one comes at the latest, and scenes at any distance. No intra-only frame is written.
  Worth: Flashes that are no scenes; a place to begin that costs a viewer nothing who is there already.
  Defined by: `vpxenc --kf-min-dist`; VP9, 7.2
- **A rate controller of the caller's** (small).
  Today: The caller can set each picture's index (vp8_encoder_set_q, vp9_encoder_set_q and _set_ahead_q); not within a picture, nor be asked.
  Worth: Services with a model of their own.
  Defined by: libvpx's VP9E_SET_EXTERNAL_RATE_CONTROL, VP8E_SET_RTC_EXTERNAL_RATECTRL

### What a caller is offered

- **What a frame was: its index, its filter's level, which references it used and replaced** (small).
  Today: A decoder says whether it was a key frame; an encoder its index, its kind and its blocks, and not the level it chose for the filter.
  Worth: Analysis, and calls that repair themselves.
  Defined by: libvpx's VPXD_GET_LAST_QUANTIZER, VP8D_GET_LAST_REF_USED, VP8D_GET_LAST_REF_UPDATES, VP9E_GET_LOOPFILTER_LEVEL
- **WebM and Matroska, read and written** (medium).
  Today: IVF; the caller takes frames out of a container and puts them in.
  Worth: Nearly every VP8 and VP9 file there is. tarang's work, if it has a container library by then.
  Defined by: The Matroska specification (RFC 9559); `vpxenc`'s and `vpxdec`'s default
- **A VP8 frame's partitions as they are written** (small).
  Today: A frame is one buffer.
  Worth: Packets that end where a partition does.
  Defined by: libvpx's VPX_CODEC_USE_OUTPUT_PARTITION

### Speed

- **SIMD kernels, and threads: VP8's token partitions, VP9's tiles and rows of superblocks** (large).
  Today: None. Decoding takes 1.45 and 1.12 times the CPU time of libvpx without its SIMD; encoding 2.3 times the instructions of
  vpxenc without SIMD for VP8, 0.8 to 0.9 times for VP9 (docs/benchmarks.md).
  Worth: Larger pictures in real time, and encoding at all at their size.
  Defined by: RFC 6386, 9.5; VP9, 6.4; libvpx's row-mt

### Evidence

- **Streams of other makers' encoders: of hardware, of browsers' calls** (small).
  Today: libvpx's own test streams, vpxenc's of every setting, drawn ones and drishti's.
  Worth: Other makers' encoders are where other habits show.
  Defined by: No clause

## All families, and the library

### Encoder

- **The decisions changed in mid-stream, and an encoder that keeps to a time budget** (small).
  Today: The decide bits are given to av1_encoder_new and h264_encoder_new and stored once (src/av1_enc.cyr:4909,
  src/h264_enc.cyr:211). No setter changes them, nor AV1's smallest block size and superblock size. An encoder that
  falls behind cannot be told to do less without starting a new one and coding a key frame.
  Worth: Live encoding on a machine whose load moves. It is the companion of the two speed level items, small once
  those exist.
  Defined by: Encoder's choice; openh264's ENCODER_OPTION_COMPLEXITY, x264_encoder_reconfig, libaom's AOME_SET_CPUUSED
- **Two-pass rate control** (medium).
  Today: src/rc.cyr:4: one pass. The first picture is coded twice as a trial (dr_rc_calibrate) and the clip's length
  can be told; no statistics of a first pass are written or read, in H.264 or AV1.
  Worth: Files and archives: the bits go where the clip needs them. H.264 meets steady targets within 0.6% in one
  pass, so the gain is in quality across scenes, which nothing here has measured.
  Defined by: Encoder's choice; x264 (--pass 1/2, --qcomp), libaom's two passes
- **Variable frame rate: timestamps in rate control and in the stream** (medium).
  Today: The controller counts a constant picture rate (dr_rc_set_target, src/rc.cyr:323), and H.264's VUI says
  fixed_frame_rate_flag 1 (src/h264_enc.cyr:555). h264_encoder_encode and av1_encoder_encode take no time.
  Worth: Screen capture, phones and conferencing, whose pictures come unevenly: a target counted by pictures misses in
  bits a second.
  Defined by: E.2.1 (fixed_frame_rate_flag), D.2.3; x264 (b_vfr_input, timebase), openh264 (RC_TIMESTAMP_MODE)
- **A constant-quality mode (as x264's CRF)** (medium).
  Today: H.264 has a fixed QP, and CQ, which is a target bitrate with a QP floor (src/h264_enc.cyr:89-92). AV1 has a
  fixed qindex, the same CQ, and AV1ENC_RC_Q, libaom's ladder around a qindex, which was measured not to pay
  (src/av1_enc.cyr:4931). None varies the quantizer with the content to hold a quality without a target, and none can
  cap such a mode at a rate.
  Worth: Files and archives, where most people name a quality and not a bitrate. It pays only with adaptive
  quantisation or look-ahead, so it comes after them.
  Defined by: Encoder's choice; x264 --crf and --crf-max, libaom --end-usage=q with its look-ahead

### What a caller is offered

- **A codec instance taken back or started over for another clip** (small).
  Today: No encoder of either family has a reset, and a clip of another size or format needs a new one, whose memory
  is never given back; each one-shot AV1 call keeps a whole encoder's working set. Decoders have a reset
  (src/av1_dpb.cyr:327, src/h264_dec.cyr:139) but no free either.
  Worth: A long-running service coding many clips grows without bound unless it wraps each in an allocator scope of
  its own (docs/api.md, Your heap).
  Defined by: Not in the specs
- **The same names for the same things in both families** (small).
  Today: av1_decoder_error beside h264_decoder_err and h264_encoder_err; AV1ENC_DECIDE_ALL is the five key-frame
  decisions (31) where H264ENC_DECIDE_ALL is everything, and everything has no name for AV1 (33554431);
  av1_decoder_new takes a reference state that callers pass as 0, h264_decoder_new takes nothing; dr_ivf_writer_init
  gives 0 without a reason where dr_ivf_reader_init has an error out. (0.9.8's review.)
  Worth: A consumer learns one pattern, not two. Renaming is free until 0.13.x and a break after it, so this is gone
  through before the freeze.
  Defined by: No clause; docs/api.md's own conventions
- **Memory that follows a change of picture size** (small).
  Today: A frame freed at a size change is not regrown at once and has a new one beside it, so a stream whose size
  changes takes more than its largest size needs: five times in the worst H.264 stream found (5.07 GB against 1.02,
  ADR 0002), under twice for AV1. (0.9.8's audit.)
  Worth: Adaptive streaming, where the size changes every few seconds, on a machine with little memory.
  Defined by: No clause
- **IVF read and written as a stream** (small).
  Today: The reader takes a whole file in memory (dr_ivf_reader_init, src/ivf.cyr:138) and the writer builds the whole
  file in memory, up to 1 GiB (DR_IVF_MAX_TOTAL, src/ivf.cyr:60).
  Worth: Long files and pipes. Small, and VP8 / VP9 will share it.
  Defined by: libvpx's ivfdec / ivfenc read and write frame by frame
- **Names for the families' own error codes** (small).
  Today: dr_err_name gives one string for the whole of a family's band: AV1 error for 10-29, H.264 error for 30-49
  (src/drishti.cyr:539-540), though each code is documented where it is defined (src/av1_seq.cyr:51-58).
  Worth: A log line that says bad trailing bits rather than AV1 error. H.264 already names its refusals
  (h264_refusal_name).
  Defined by: Not in the spec
- **Input in pieces: bytes as they arrive, cut anywhere** (small).
  Today: Neither decoder keeps an unfinished unit. h264_decoder_push_annexb takes a buffer's end as a unit's end, so
  "a unit cut in two is two damaged ones" (docs/api.md:252). av1_decoder_decode wants whole OBUs: one cut short is an
  error that is latched (src/av1_dpb.cyr:680). Either way the decoder stops until a reset.
  Worth: Reading a raw stream from a pipe, a socket or a large file in blocks. Today every caller writes its own start
  code search and buffer. The H.264 half is small, since h264_scan_* exists; docs/guides/getting-started.md has it as
  code to copy (0.9.8).
  Defined by: H.264 B.1 (the byte stream), AV1 spec 5.3.1; ffmpeg's parsers join pieces
- **What a stream is before decoding it, and being told when it changes** (small).
  Today: dr_sniff answers only IVF, Annex B or unknown (src/drishti.cyr:565-583). It cannot tell H.264 from H.265 in
  an Annex B stream, nor recognise a raw AV1 OBU file. No documented call reads the size, profile, level, depth and
  format from the headers alone; av1_seq_parse and h264_sps_parse exist but docs/api.md names neither. Neither decoder
  reports that a new sequence header or SPS took effect, so the caller must compare each picture's shape.
  Worth: Players choosing a decoder and refusing a size before allocating, and any consumer that rebuilds its output
  when the format changes in mid-stream.
  Defined by: AV1 spec 5.5, H.264 7.3.2.1; dav1d_parse_sequence_header and dav1d_get_event_flags, libaom's
  aom_codec_peek_stream_info
- **Quality and coding statistics from the encoders (PSNR, SSIM, bits by kind)** (small).
  Today: None. No PSNR or SSIM routine is in src; the squared error of a picture is worked out only inside AV1's scene
  cut trial (av1_enc_frame_sse, src/av1_enc.cyr:5080). H.264 reports the last QP and the macroblocks by kind, AV1 the
  rate controller's trials and little else. The caller gets the reconstruction and must measure it itself.
  Worth: Anyone choosing a bitrate or watching a live encode. SSIM would also give the gates the second measure that
  any tuning for the eye needs.
  Defined by: No clause; libaom's AOM_CODEC_PSNR_PKT, x264's per-picture PSNR and SSIM (x264_image_properties_t),
  openh264's ENCODER_OPTION_GET_STATISTICS
- **Where in the stream an error lies** (small).
  Today: A failure is a bare code. docs/api.md's error record has a detail field, but drishti never fills it:
  dr_err_new is called nowhere in src except by dr_err (src/drishti.cyr:498-508). No byte offset, unit type or picture
  number is given, and AV1's decoder does not report its position in the buffer. There is no log callback.
  Worth: Whoever has to say why a file does not play. It belongs with the item on names for the families' error codes.
  Defined by: No clause; dav1d's logger and dav1d_get_decode_error_data_props, openh264's trace callback
- **Other sample layouts in and out: 8-bit planes, NV12 / P010, RGB, Y4M** (medium).
  Today: A DrFrame is planar 16-bit little-endian samples whatever the depth (src/frame.cyr:15), as the encoders'
  input too. There is no 8-bit, interleaved or RGB form, no conversion, and no Y4M writer.
  Worth: Every consumer that puts 8-bit video on a screen converts sample by sample today, at twice the memory
  bandwidth.
  Defined by: Not in the specs; aomenc --nv12, dav1d's 8-bit planes and yuv4mpeg2 muxer
- **Pictures held without a copy, and the caller's own buffers** (medium).
  Today: What a call returns lives until the next call on that instance; keeping it means dr_frame_clone, a whole
  copy. A frame can be neither held, released nor backed by memory the caller supplies (src/frame.cyr has no such
  constructor).
  Worth: Players that queue a few pictures ahead of display, and decoding straight into shared or mapped memory.
  Defined by: dav1d's reference-counted pictures and picture allocator; libaom's external frame buffers;
  libvpx's vpx_codec_set_frame_buffer_functions, VP9_SET_BYTE_ALIGNMENT
- **What the decoder knows of each block: QP, modes, motion vectors, references** (medium).
  Today: Not offered. The records exist inside (the MI grids of AV1's tile, H.264's macroblock records behind
  h264_decoder_pic, src/h264_dec.cyr:477), but docs/api.md names none of them, and they are dead or overwritten once
  the picture is done.
  Worth: Stream analysers, transcoders that reuse the motion already coded, and drishti's own debugging. No registered
  consumer asks for it yet.
  Defined by: No clause; libaom's inspection callback and AOMD_GET_LAST_QUANTIZER, ffmpeg's exported motion vectors
  and encoding parameters
- **Callbacks: parts of a picture as they are ready, progress, and a way to stop a call** (medium).
  Today: None: src takes no function from a caller for any of these. A decoded picture is given only when it is whole
  and filtered, a coded one only when its unit is complete. A call cannot be interrupted, and an AV1 encode call can
  last a long time: 0.044 to 0.058 pictures a second at 176x144 deciding everything (docs/benchmarks.md), so a large
  picture takes many minutes.
  Worth: Low-delay sending slice by slice (after several slices or tiles exist), and applications that must show
  progress or cancel an encode.
  Defined by: No clause; x264's nalu_process (each slice as it is coded), ffmpeg's draw_horiz_band

### Speed

- **SIMD kernels** (large).
  Today: None: every kernel in both families is scalar.
  Worth: The largest part of the gap on one thread: AV1 decode at 36 to 40 times dav1d, H.264 decode at 3.5 to 5
  times ffmpeg and 7 times openh264 (docs/benchmarks.md).
  Defined by: Bit-exact to the scalar code; dav1d's, libaom's and openh264's kernels as reference
- **Threads: tiles, superblock rows, frames, and instances on different threads** (large).
  Today: None, and not thread-safe either: the current arena and frame pool are process-wide, so two decoders cannot
  run on two threads at once.
  Worth: Playback of large pictures and several streams side by side; every encoder this replaces has it. Making
  separate instances safe is the first, smaller step.
  Defined by: dav1d's frame and tile threading, libaom --threads and row-mt, x264's frame threads

### Evidence

- **Streams from hardware encoders and real devices** (small).
  Today: AV1's gate holds streams of libaom, rav1e and SVT-AV1; H.264's holds the JVT suite and encodes by x264 and
  openh264. No stream of a hardware encoder (NVENC, VAAPI, a phone, a camera) is in either gate: scripts name none.
  0.9.8's audit decoded 10 of AMD's encoder and 31 files of ffmpeg's FATE suite as ffmpeg does, by hand.
  Worth: Players meet these streams most. They use other combinations of slices, parameter sets, reference marking and
  ignored units than the software encoders do. A few short pinned files for each family would do.
  Defined by: No clause
- **Other platforms built and tested: aarch64 Linux, AGNOS, Windows, macOS** (medium).
  Today: CI runs on ubuntu-latest alone (.github/workflows/ci.yml:17), and all gates on x86-64 Linux. The toolchain
  has aarch64, Windows and AGNOS back ends. 0.9.6 repaired exits by a literal 60 found when a test was built for AGNOS
  (CHANGELOG.md:158), but no gate builds for any of them. Ten suites passed under qemu for aarch64 in 0.9.8's audit.
  Worth: drishti exists for AGNOS, and consumers run on it; phones and single-board computers are aarch64.
  Defined by: No clause; cyrius's cross targets
- **The conformance gates in CI** (medium).
  Today: CI builds, tests and fuzzes; make conformance and make conformance-h264 run by hand on one machine, because
  they need the vectors and the other decoders.
  Worth: The maintainer: a push that breaks decoding of a published vector shows only at the next cut. A small pinned
  subset would do.
  Defined by: No clause
