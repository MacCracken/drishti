# NOTICE — code drishti adapts from other projects

drishti is licensed **GPL-3.0-only** ([`LICENSE`](LICENSE)), all of it, including what this page lists. Every part
of drishti is written in Cyrius. Most of it is derived from the AV1 specification. Some parts adapt code from other
open-source codecs into Cyrius, and this page records which parts and those projects' licences. The licences are
kept here as attribution, as they ask; none of them is applied to drishti's own files, and nothing here relicenses
any part of drishti.

Each source file that adapts one of these projects says so in its header comment and names the functions it follows.
[`docs/sources.md`](docs/sources.md) gives the detail: which implementation each module was checked against, and
which choices are drishti's own.

## libaom — the AV1 reference codec

Copyright (c) 2016, Alliance for Open Media. BSD 2-Clause License (text below). drishti reads libaom's source at
commit 95f2f18 (2026-07-10; 3.14.1 in its CMakeLists), checked out under `ref/` and not distributed. The gates run
libaom 3.15.3's `aomenc` and `aomdec`.

**Adapted into Cyrius, in drishti's encoder.** Each is a decision the AV1 spec leaves to the encoder, and each
follows libaom's good-quality encoder: its code transcribed, or its rules and constants followed exactly.
- `src/av1_enc_trellis.cyr` — the trellis: `av1/encoder/txb_rdopt.c` `av1_optimize_txb`, and the FP quantizer of
  `av1/encoder/av1_quantize.c`;
- `src/av1_enc_gm.cyr` — global motion estimation: `aom_dsp/flow_estimation/` (`disflow.c`, `corner_detect.c`,
  `ransac.c`), `aom_dsp/pyramid.c`, `av1/common/resize.c` `down2_symeven`, `av1/encoder/global_motion.c` and
  `global_motion_facade.c`;
- `src/av1_enc_pal.cyr` — the palette search's arithmetic: `av1/encoder/k_means_template.h`, `palette.c`,
  `intra_mode_search.c` `av1_count_colors`, and `encoder.c` `estimate_screen_content`;
- `src/av1_enc_lr.cyr` — the loop restoration search: `av1/encoder/pickrst.c` (`search_sgrproj`, `search_wiener`,
  `finer_search_wiener`, `search_switchable`);
- `src/av1_enc.cyr`:
  - a local warp's motion vector refined: `av1/encoder/mcomp.c` `av1_refine_warped_mv`;
  - the motion search's costs: `mcomp.c` `mv_err_cost` and `compute_motion_cost`, `av1/encoder/rd.c`
    `init_me_luts_bd` (SAD per bit);
  - the deblocking level search: `av1/encoder/picklpf.c` `search_filter_level`, `try_filter_frame`;
  - the CDEF search: `av1/encoder/pickcdef.c` `search_one_dual`, `joint_strength_search_dual`;
- `src/av1_rc.cyr` — the AOM_Q frame qindex ladder: `av1/encoder/ratectrl.c`;
- `src/rc.cyr` — CBR's buffer (`ratectrl.c` `update_buffer_level`), its default size and start, and the nearer of two
  quantizers (`find_closest_qindex_by_rate`): the rules, not the code;
- `src/av1_fquant.cyr` — the quantizer's rounding and dead zone: `av1/encoder/av1_quantize.c`
  `av1_build_quantizer`, `aom_dsp/quantize.c` `aom_highbd_quantize_b_helper_c`, and libaom's default factors;
- `src/av1_rd.cyr` — the RD cost and multipliers: `av1/encoder/rd.h` `RDCOST`, `rd.c`
  `av1_compute_rd_mult_based_on_qindex`, the inter multiplier, and `tx_search.c`'s distortion scaling;
- `src/av1_ftx.cyr` — where the forward transform's shifts fall: `av1_fwd_txfm_shift_ls` (the transform itself is
  the spec's inverse, transposed).

**Adapted into Python and C, as test references** under `scripts/refs/`: `trellis_ref.py`, `gm_ref.py`,
`palette_ref.py`, `intrabc_enc_ref.py`, `qladder_ref.py`, `wiener_ref.py`, `warp_refine_ref.py`, `quant_ref.py`,
`rd_ref.py` and `cut_ref.py` transcribe those libaom functions or rules, or take their known answers from libaom's
own code; `qm_ref.py` and `rc_ref.py` read libaom's tables from its source. Other references cite libaom only as a
cross-check. The `*_libaom.c` harnesses compile libaom's
source from `ref/` and call it.
`scripts/departures-libaom.patch` is a patch to libaom itself.

```
Copyright (c) 2016, Alliance for Open Media. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:

1. Redistributions of source code must retain the above copyright
   notice, this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright
   notice, this list of conditions and the following disclaimer in
   the documentation and/or other materials provided with the
   distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS
FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT,
INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING,
BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT
LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN
ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
```

libaom also ships the Alliance for Open Media Patent License 1.0 (its `PATENTS` file), which covers AV1
implementations.

## FAST corner detection — libaom's `third_party/fastfeat`

Copyright (c) 2006, 2008 Edward Rosten. BSD 3-Clause License, its full text kept in `src/av1_enc_gm.cyr` where
FAST-9's score search and its non-maximum suppression are adapted.

## rav1e — rate control

Copyright (c) 2017-2023, the rav1e contributors. BSD 2-Clause License, its full text kept in `src/rc.cyr`, where
rav1e's second-order Bessel follower (`src/rate.rs` `IIRBessel2`) is adapted; `scripts/refs/rc_ref.py` transcribes it
too. The rate controller's design also
follows rav1e's reservoir plan ([ADR 0004](docs/adr/0004-rate-control-reservoir-plan-over-drishtis-own-rate-curves.md)).

## dav1d — tables and forms in the decoder's motion compensation and superres

Copyright © 2018-2025, VideoLAN and dav1d authors. BSD 2-Clause License.
- `src/av1_mc.cyr` — the subpixel and warp filter tables, the spec's values taken in dav1d's layout from dav1d's
  `src/tables.c` (`dav1d_mc_subpel_filters`, `dav1d_mc_warp_filter`), and the edge fetch and the 8-tap convolve in
  dav1d's form (`emu_edge_c`, `put_8tap_c`);
- `src/av1_superres.cyr` — the upscale filter table, dav1d's `dav1d_resize_filter` negated to the spec's values.

Some test references under `scripts/refs/` (`mc_put8tap_ref.py`, `emu_edge_ref.py`, `warp_filter_ref.py`,
`upscale_filter_ref.py`) transcribe or parse dav1d's C so that a second implementation can be held equal to the spec.
dav1d is also one of the decoders `make conformance` compares against.
