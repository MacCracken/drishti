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

Copyright (c) 2016, Alliance for Open Media. BSD 2-Clause License (text below). drishti consults libaom 3.15.3,
checked out under `ref/` (not distributed).

**Adapted into Cyrius, in drishti's encoder** (each is a decision the AV1 spec leaves to the encoder, and each
follows libaom's good-quality encoder):
- `src/av1_enc_trellis.cyr` — the trellis: `av1/encoder/txb_rdopt.c` `av1_optimize_txb`, and the FP quantizer of
  `av1/encoder/av1_quantize.c`;
- `src/av1_enc_gm.cyr` — global motion estimation: `aom_dsp/flow_estimation/` (`disflow.c`, `corner_detect.c`,
  `ransac.c`), `aom_dsp/pyramid.c`, `av1/common/resize.c` `down2_symeven`, `av1/encoder/global_motion.c` and
  `global_motion_facade.c`;
- `src/av1_enc_pal.cyr` — the palette search's arithmetic: `av1/encoder/k_means_template.h`, `palette.c`,
  `intra_mode_search.c` `av1_count_colors`, and `encoder.c` `estimate_screen_content`;
- `src/av1_enc_lr.cyr` — the loop restoration search: `av1/encoder/pickrst.c` (`search_sgrproj`, `search_wiener`,
  `finer_search_wiener`, `search_switchable`);
- `src/av1_enc.cyr` — a local warp's motion vector refined: `av1/encoder/mcomp.c` `av1_refine_warped_mv`;
- `src/av1_rc.cyr` — the AOM_Q frame qindex ladder: `av1/encoder/ratectrl.c`.

**Adapted into Python and C, as test references** under `scripts/refs/`: `trellis_ref.py`, `gm_ref.py`,
`palette_ref.py`, `intrabc_enc_ref.py`, `qladder_ref.py`, `wiener_ref.py` and `warp_refine_ref.py` transcribe those
libaom functions, or take their known answers from libaom's own code. The `*_libaom.c` harnesses compile libaom's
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

Copyright (c) 2017-2023, the rav1e contributors. BSD 2-Clause License, its full text kept in `src/av1_rc.cyr`, where
rav1e's second-order Bessel follower (`src/rate.rs` `IIRBessel2`) is adapted. The rate controller's design also
follows rav1e's reservoir plan ([ADR 0004](docs/adr/0004-rate-control-reservoir-plan-over-drishtis-own-rate-curves.md)).

## dav1d — test references only

Copyright © 2018-2025, VideoLAN and dav1d authors. BSD 2-Clause License.
Nothing in `src/` is adapted from dav1d. Some test references under `scripts/refs/` (`mc_put8tap_ref.py`,
`emu_edge_ref.py`, `warp_filter_ref.py`, `upscale_filter_ref.py`) transcribe or parse dav1d's C so that a second
implementation can be held equal to the spec. dav1d is also one of the decoders `make conformance` compares against.
