# drishti — benchmarks

AV1's come first, then [H.264's](#h264-098), [H.265's](#h265-0107) and [VP8's and VP9's](#vp8-and-vp9-0114).

## AV1 (0.8.12)

Measured at 0.8.12 by [`scripts/bench.py`](../scripts/bench.py), which anyone can re-run: it builds the two
benchmark programs ([`programs/bench-decode.cyr`](../programs/bench-decode.cyr),
[`programs/bench-encode.cyr`](../programs/bench-encode.cyr)), makes every stream and clip it measures, checks every
output, and prints the figures below. It needs dav1d, aomdec, aomenc, rav1e, SvtAv1EncApp, ffmpeg and the published
vectors that `make conformance` fetches.

**The short version:** drishti decodes and encodes correctly and slowly. 0.8.12's P(-1) pass made the first
optimization pass: decode retires five to six and a half times fewer instructions than at 0.8.11, and encode two to
two and a half times fewer, every stream bit-exact as before ([Profiling](#profiling)). It is still written for
correctness against the spec, uses no SIMD, and runs on one thread.

Measured 2026-12-13 on an AMD Ryzen 7 5800H (8 cores, 16 threads), with libaom 3.15.3, dav1d 1.5.5, rav1e 0.8.1
and SVT-AV1 4.3.0 (for its streams only); the run took 4 minutes. Compare releases by the instruction counts under
[Profiling](#profiling), not by the CPU seconds here: dav1d's own time on these streams was half 0.8.11's run's, so
that machine was more loaded, and CPU time under load moves.

### Decode

drishti takes **36 to 40 times dav1d's CPU time** on the natural streams, and 19 to 23 times aomdec's, at 30 to 32
pictures a second at 352x288. Over the published corpus, where most streams are a few pictures and tiny, it takes
22 and 11 times. (At 0.8.11: 240 to 302 times dav1d's, and 177 over the corpus.)

| stream | bytes | drishti | dav1d | aomdec | drishti / dav1d | drishti / aomdec |
|---|---:|---:|---:|---:|---:|---:|
| natural, 352x288, 39 pictures, `aomenc --good --cpu-used=6 --cq-level=32` | 180,924 | 1.28 s (30.5 pictures/s) | 0.033 s | 0.062 s | 39x | 21x |
| the same, `rav1e --speed 6 --quantizer 100` | 230,415 | 1.31 s (29.8 pictures/s) | 0.037 s | 0.068 s | 36x | 19x |
| the same, `SvtAv1EncApp --preset 8 --crf 35` | 195,013 | 1.21 s (32.2 pictures/s) | 0.030 s | 0.054 s | 40x | 23x |
| all 242 published libaom vectors, 611 pictures, one process each | | 28.2 s | 1.29 s | 2.56 s | 22x | 11x |

drishti decoded each of the three natural streams to dav1d's frames, byte for byte, and all three decoders decoded
all 242 vectors.

### Encode

Deciding what the acceptance gate decides (32243711: every decision but intra block copy and scene cuts), drishti
**compresses better than rav1e** at its default speed (−17.29% BD-rate on natural
pictures, −45.18% on the synthetic pan) and better than `aomenc --rt`. It is **within +3.77% and −7.25% of
`aomenc --good`**. It takes **550 to 1,400 times aomenc --good's CPU time**, 390 to 680 times rav1e's at its
default speed, and 0.044 to 0.058 pictures a second at 176x144. Deciding nothing, drishti codes about 75 pictures a
second, faster than aomenc's good-quality speed; for the same PSNR its streams are then three to five times the
size (deciding what the gate decides needs 69.75% and 81.09% fewer bytes). The compression figures are 0.8.11's to
the hundredth: 0.8.12 codes the same bytes.

The two clips, at qindex 40, 80, 120, 160 and 200 (30 pictures each, CPU seconds over all five):

| natural pictures | CPU | pictures/s | bytes at q40 / 80 / 120 / 160 / 200 |
|---|---:|---:|---|
| drishti, deciding nothing (decide 0, 8x8 blocks) | 0.40 s | 75.1 | 48844 / 35034 / 24173 / 13700 / 5965 |
| drishti, deciding what the gate decides (32243711) | 680.63 s | 0.0441 | 23738 / 14448 / 8722 / 4258 / 1860 |
| `aomenc --good --cpu-used=8` | 0.48 s | 62.4 | 21698 / 12114 / 7079 / 4664 / 2800 |
| `aomenc --rt --cpu-used=8` | 0.10 s | 294.7 | 33042 / 22725 / 15090 / 9120 / 6062 |
| `rav1e --speed 6 --tune Psnr` | 1.00 s | 30.0 | 21437 / 12611 / 7306 / 3867 / 1724 |
| `rav1e --speed 10 --tune Psnr` | 0.39 s | 77.0 | 28810 / 17848 / 10577 / 4815 / 1899 |

| testsrc2 panned | CPU | pictures/s | bytes at q40 / 80 / 120 / 160 / 200 |
|---|---:|---:|---|
| drishti, deciding nothing (decide 0, 8x8 blocks) | 0.38 s | 78.3 | 41298 / 31609 / 23686 / 15473 / 8315 |
| drishti, deciding what the gate decides (32243711) | 517.90 s | 0.0579 | 9976 / 8179 / 7085 / 5054 / 3086 |
| `aomenc --good --cpu-used=8` | 0.94 s | 31.8 | 11614 / 9013 / 7110 / 4429 / 2575 |
| `aomenc --rt --cpu-used=8` | 0.09 s | 330.8 | 21752 / 16139 / 12414 / 8245 / 5005 |
| `rav1e --speed 6 --tune Psnr` | 1.33 s | 22.6 | 16271 / 11965 / 8787 / 5542 / 3035 |
| `rav1e --speed 10 --tune Psnr` | 0.49 s | 61.8 | 30843 / 21873 / 15017 / 8452 / 4008 |

drishti deciding what the gate decides, against each (BD-rate, negative = fewer bytes for the same PSNR; the PSNR
range both curves cover; drishti's CPU time over the other's):

| against | natural pictures | testsrc2 panned |
|---|---|---|
| drishti deciding nothing | −69.75% (29.00–45.21 dB), 1704x | −81.09% (34.79–48.10 dB), 1351x |
| `aomenc --good --cpu-used=8` | **+3.77%** (30.82–45.79 dB), 1416x | **−7.25%** (34.79–53.71 dB), 550x |
| `aomenc --rt --cpu-used=8` | −36.25% (32.03–46.31 dB), 6687x | −70.84% (34.79–40.54 dB), 5711x |
| `rav1e --speed 6 --tune Psnr` | **−17.29%** (29.00–43.45 dB), 681x | **−45.18%** (34.79–49.12 dB), 389x |
| `rav1e --speed 10 --tune Psnr` | −47.78% (29.00–42.87 dB), 1747x | −77.14% (34.79–44.30 dB), 1066x |

The four figures against aomenc are the acceptance gate's to the hundredth (`make conformance`, 0.8.10's cut:
+3.77%, −36.25%, −7.25%, −70.84%): the script and the gate agree. Every stream decoded identically in aomdec and
dav1d.

**What the encode figures cover:** two clips of six pictures at 176x144, single pass, one thread. aomenc and rav1e
are built for far larger pictures, longer clips, lookahead and threads, none of which this measures. drishti codes
in display order with no lookahead, so a longer clip would favour aomenc and rav1e, whose frame structures pay off
over more pictures.

### Why drishti is slow

0.8.12 made one optimization pass, held bit-exact throughout. It rewrote the loop filters (CDEF, loop restoration,
deblocking), the inverse and forward transforms, motion compensation and warp, superres, intra prediction, the
symbol decoder and coefficient contexts, the bit writer and the motion field. Spec-literal ports under
`scripts/refs/` hold most of the rewrites (seven of them new in 0.8.12); the symbol coder, the coefficient contexts
and the bit writer are held against 0.8.11's forms transcribed into the suites, and CDEF's direction search against
0.8.11's code. Every published vector still decodes bit-exact, and every encoded stream is byte-identical to
0.8.11's.

It is still scalar: no SIMD, no threads, and the encoder tries each candidate as a full trial through the
decoder's own code, which is how its streams are held bit-exact. dav1d and libaom are built around hand-written SIMD
and threads. What is left is spread thin, no function over 13% of decode by its own time: CDEF's interior kernel, motion
compensation, coefficient decoding, the transforms, intra prediction, and the encoder's RD search. No arc on the
[roadmap](development/roadmap.md) optimizes further yet; 0.13.x captures these benchmarks for every family.

### Profiling

Two tools under `scripts/`, both for a machine with no perf and binaries with no symbols:

- **`scripts/profile.py`** samples a running drishti program through ptrace, walks the frame-pointer chain, and
  names each frame from the compiler's `CYRIUS_SYMS` map: a flat and an inclusive profile by function.
- **`scripts/icount.py`** counts the instructions a program retires (`perf_event_open`, user space). The count is
  the same from run to run, unlike CPU time on a shared machine, so it is how two builds are compared.

Instructions retired, the 0.8.11 build against 0.8.12's on the same inputs:

| Workload | 0.8.11 | 0.8.12 | Fewer |
|---|---:|---:|---:|
| decode, natural 352x288 x 39, aomenc's stream | 113.45 G | 18.18 G | 6.24x |
| decode, the same, rav1e's stream | 125.77 G | 19.58 G | 6.42x |
| decode, the same, SVT-AV1's stream | 85.05 G | 16.95 G | 5.02x |
| decode, av1-1-b8-02-allintra | 142.45 G | 24.70 G | 5.77x |
| encode, 176x144 x 6, deciding nothing | 2.25 G | 1.14 G | 1.97x |
| encode, 176x144 x 6, the key frame's decisions (31) | 62.33 G | 28.51 G | 2.19x |
| encode, 176x144 x 2, what the acceptance gate decides | 301.07 G | 124.84 G | 2.41x |

### How it measures

- **Time** is the CPU seconds (user + system) of each process, from `wait4`. Other work was running on the machine
  while these figures were taken; a process's CPU time moves far less than its wall time under that load, though
  sharing a core's caches still inflates it somewhat. The decodes of the three natural streams and the fast encodes ran
  five times each, keeping the least; the corpus ran once per vector; drishti's encodes ran once, ten side by side,
  after every other process had run alone.
- **One thread everywhere.** drishti has no threads. dav1d runs with `--threads 1`, aomdec with `--threads=1`,
  aomenc with `--threads=1 --row-mt=0`, rav1e with `--threads 1`. dav1d and libaom both thread well, so on a
  multi-core machine the gap in wall time is wider than the figures here.
- **No output.** The decoders write nothing: dav1d `--muxer null`, aomdec `--noblit`, drishti's benchmark program
  decodes and counts. Its time includes building the decoder's tables and reading the file (a few milliseconds).
  drishti's encode time is its process's CPU time too, so it includes building the tables and reading the pictures,
  a fraction of a second against minutes. (The program also prints the time inside the encoder, `encode_ns`, which
  the script does not use.)
- **Every output checked.** The three natural streams decode in drishti (through `programs/conformance.cyr`) to
  dav1d's frames, byte for byte, and every encoded stream decodes identically in aomdec and dav1d; any mismatch
  fails the run. A fast decoder that decodes wrongly measures nothing.
- **Compression** is the acceptance gate's: the file's bytes against PSNR over every sample of every plane of every
  picture, five qindexes (40, 80, 120, 160, 200; aomenc's `--cq-level` is the qindex over 4, as libaom maps it), and
  the BD-rate over the two curves' common PSNR range. On the gate's own configurations the script reproduces the
  gate's figures, which checks one against the other.

The clips are small because drishti's encoder is slow. They are the acceptance gate's (`scripts/conformance.sh`
`ACC_CASES`): natural pictures (libaom's published `av1-1-b8-02-allintra`, trees against the sky, the first six of
39 scaled to 176x144) and ffmpeg's testsrc2 panned, six pictures at 176x144.

## H.264 (0.9.8)

Measured by [`scripts/h264-bench.py`](../scripts/h264-bench.py), which anyone can re-run: three minutes, one part at a
time with `BENCH_ONLY=decode`, `encode` or `target`. It needs ffmpeg, x264, openh264's `h264enc` and `h264dec`, and the
JVT vectors that `make conformance-h264` fetches. The programs it times are
[`programs/bench-h264.cyr`](../programs/bench-h264.cyr) and [`programs/bench-h264-enc.cyr`](../programs/bench-h264-enc.cyr).

**The short version:** decoding takes 3.5 to 5 times ffmpeg's CPU time and 7 times openh264's, 440 to 575 pictures a second
at 352x288. The encoder needs fewer bits than openh264 and x264 `medium` for the same quality, and meets a bitrate as
exactly as openh264 does, at some 46 times x264 `medium`'s CPU time and 160 times openh264's: 5.5 pictures a second.

Measured 2026-12-28 on an AMD Ryzen 7 5800H (8 cores, 16 threads) with ffmpeg 9.1, x264 0.165 r3222 and openh264 2.7.0,
other work running beside it (a load of 4 to 7 on 16 threads). One thread each. 0.9.7 took 100.6 s for the JVT vectors
and 107.1 s for the encodes, under more load; by instructions, which no load changes, 0.9.8 takes 35% to 40% fewer to
decode clips like these and 29% to 52% fewer to encode them, for the same bytes (CHANGELOG).

### Decode

| stream | bytes | drishti | ffmpeg | openh264 | drishti / ffmpeg | drishti / openh264 |
|---|---:|---:|---:|---:|---:|---:|
| foreman, 352x288, 200 pictures, x264 Baseline | 265,655 | 0.35 s (575 pictures/s) | 0.100 s | 0.051 s | 3.5x | 6.9x |
| the same, x264 High (B pictures, CABAC, 8x8) | 239,757 | 0.46 s (438 pictures/s) | 0.119 s | | 3.8x | |
| the same, openh264 at QP 28 | 356,736 | 0.38 s (530 pictures/s) | 0.102 s | 0.054 s | 3.7x | 6.9x |
| testsrc2, 1280x720, 60 pictures, x264 High | 505,714 | 0.80 s (75 pictures/s) | 0.154 s | | 5.2x | |
| the 102 in-scope JVT vectors, 14,569 pictures, one process each | | 54.5 s | 16.6 s | | 3.3x | |

drishti decoded each of the four made streams to ffmpeg's pictures, byte for byte. openh264 is not timed where there are B
pictures, which it does not all decode as the standard says (`docs/sources.md`).

### Encode

foreman, mobile and mobile2 (JVT footage, 352x288, 30 pictures each) at QP 22, 27, 32 and 37, one key frame, one
reference, x264 and openh264 without adaptive quantisation: the settings the gate's `bd` section holds. CPU time is
over all twelve encodes; the last three columns are the bits drishti deciding everything needs against that encoder at
equal luma PSNR (BD-rate, negative: fewer).

| encoder | CPU | pictures/s | foreman | mobile | mobile2 |
|---|---:|---:|---:|---:|---:|
| drishti, deciding everything (`H264ENC_DECIDE_ALL`) | 65.83 s | 5.5 | | | |
| drishti, whole-macroblock motion alone (8) | 12.73 s | 28.3 | −20.47% | −11.08% | −21.38% |
| x264 `medium`, Baseline | 1.42 s | 252.6 | **−11.68%** | **−3.54%** | **−4.90%** |
| x264 `veryfast`, Baseline | 0.52 s | 698.4 | −22.46% | −10.01% | −16.27% |
| x264 `ultrafast`, Baseline | 0.27 s | 1330.3 | −67.42% | −60.74% | −72.76% |
| openh264, complexity 2 (its highest) | 0.42 s | 855.7 | **−29.79%** | **−20.23%** | **−26.03%** |
| openh264, complexity 0 | 0.36 s | 1000.3 | −31.06% | −20.76% | −27.37% |

The three figures against openh264 at complexity 2 are the gate's, to the hundredth.

### A target bitrate

Ninety pictures, each encoder told the bitrate and nothing else of the clip but, drishti, its length (one pass each;
x264 with the three references `medium` takes, the others with one): how far the bits came from the target, and the
luma PSNR.

| clip, target | drishti, VBR | x264 `medium`, `--bitrate` | openh264, `-rc 1` |
|---|---:|---:|---:|
| foreman, 200 kb/s | +0.2%, 36.36 dB | −3.2%, 35.35 dB | +0.5%, 34.38 dB |
| foreman, 600 kb/s | +0.1%, 43.86 dB | −4.9%, 42.42 dB | +0.1%, 40.95 dB |
| foreman, 1800 kb/s | +0.1%, 50.33 dB | −2.8%, 49.66 dB | −0.4%, 47.48 dB |
| mobile2, 200 kb/s | +0.5%, 26.49 dB | −6.5%, 25.93 dB | +0.3%, 25.15 dB |
| mobile2, 600 kb/s | +0.5%, 32.03 dB | −5.1%, 32.51 dB | +0.2%, 30.04 dB |
| mobile2, 1800 kb/s | +0.3%, 38.84 dB | −3.8%, 40.47 dB | −0.0%, 36.27 dB |

At the same bits drishti's pictures are 1.3 to 2.9 dB better than openh264's. Two clips say little of x264's rate control, whose
strengths (lookahead, the macroblock tree, adaptive quantisation) are off here or have nothing to look ahead to.

### Why the encoder is slow

It has no SIMD and no threads, and it weighs every candidate by the bits the writer itself counts and the samples the
decoder itself would show: four partitions of each P macroblock, every Intra mode, each with its real residual. That is
where the compression comes from. Since 0.9.8 it leaves out a candidate that could not win even without any error, which
changes no stream. The shortcuts that skip some that could were measured at 0.9.5 and cost 0.6% to 2.4% in bits; they
were left out.

## H.265 (0.10.7)

Measured by [`scripts/h265-bench.py`](../scripts/h265-bench.py) (`make bench-h265`), which anyone can re-run: about a minute, with
ffmpeg, libde265's `dec265` and the conformance streams that `make conformance-h265` fetches. The program it times is
[`programs/bench-h265.cyr`](../programs/bench-h265.cyr). drishti decodes H.265 and does not encode it.

**The short version:** drishti takes as much CPU time as libde265 without its SIMD, scalar code against scalar code; 1.8
to 1.9 times that of libde265 with it, and 2.3 times ffmpeg's. At 1920x1080 that is 33 pictures a second on one
thread for B pictures, 11 to 14 for intra pictures at a high rate.

| stream | bytes | pictures | drishti | libde265, no SIMD | libde265 | ffmpeg | drishti over the first | over ffmpeg |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AMP_D_Hisilicon_3 (1920x1080, B pictures) | 715,534 | 100 | 3.07 s (33/s) | 3.18 s | 1.34 s | 0.83 s | 0.96x | 3.71x |
| PICSIZE_B_Bossen_1 (8440x1056, B pictures) | 337,246 | 10 | 1.26 s (8/s) | 1.27 s | 0.60 s | 0.42 s | 0.99x | 2.99x |
| RPLM_A_qualcomm_4 (416x240, B pictures) | 206,075 | 300 | 0.45 s (669/s) | 0.42 s | 0.23 s | 0.19 s | 1.06x | 2.32x |
| WP_MAIN10_B_Toshiba_3 (416x240, 10 bits, weights) | 36,263 | 256 | 0.38 s (669/s) | 0.29 s | 0.28 s | 0.14 s | 1.33x | 2.77x |
| SAODBLK_B_MainConcept_4 (1016x760, 500 pictures) | 4,416,089 | 500 | 5.73 s (87/s) | 5.01 s | 3.37 s | 2.31 s | 1.15x | 2.48x |
| ENTP_A_QUALCOMM_1 (1920x1080, intra slices, high rate) | 2,623,324 | 24 | 1.73 s (14/s) | 1.52 s | 1.13 s | 0.54 s | 1.13x | 3.20x |
| DELTAQP_A_BRCM_4 (1920x1088, very high rate) | 9,487,729 | 96 | 2.55 s (38/s) | 2.30 s | 1.47 s | 1.02 s | 1.11x | 2.50x |
| all 147 | 59,064,497 | 9203 | 63.34 s (145/s) | 62.41 s | 34.97 s | 28.02 s | 1.01x | 2.26x |

Measured 2026-12-29 on an AMD Ryzen 7 5800H (8 cores, 16 threads) with libde265 1.1.3 and ffmpeg 9.1, four streams at
a time beside other work (a load of 6 on 16 threads): the seconds move with that, the ratios little (over all streams
1.01, 1.02 and 1.05 in three runs; of a single short stream up to 1.4).

**The bar.** `make bench-h265` fails when drishti takes more than 1.5 times libde265's time without SIMD over all 147
streams. 0.10.5 took 2.24, 0.10.6 1.27.

**By instructions**, which no load changes (`scripts/icount.py`), twelve of the streams took 445 billion with 0.10.5, 231
with 0.10.6 and 202 with 0.10.7: 40% of 0.10.5's for 1920x1080 with B pictures, 50% at very high rates. On ordinary video inter
prediction is the largest part still: what is left to gain there is SIMD's, which is planned for after v1.0.

## VP8 and VP9 (0.11.4)

Measured by [`scripts/vpx-bench.py`](../scripts/vpx-bench.py) (`make bench-vpx`), which anyone can re-run: some two minutes, with ffmpeg, libvpx as
`scripts/refs/vpx_ref.py build` makes it, and the streams that `make conformance-vp8` and `-vp9` fetch. The program it times is
[`programs/bench-vpx.cyr`](../programs/bench-vpx.cyr). Their encoders are measured [below](#the-encoders-of-vp8-and-vp9-against-vpxenc-0118).

**The short version:** over all of libvpx's own test streams drishti takes 1.45 times the CPU time of libvpx without its SIMD for VP8, and 1.12 times
for VP9, one thread each. Beside ffmpeg's decoders, which have SIMD, it takes 0.45 and 1.26 times theirs; VP8's streams are so small that much of ffmpeg's
time is its start.

| VP8 stream | bytes | pictures | drishti | libvpx, no SIMD | ffmpeg | drishti over the first | over ffmpeg |
|---|---:|---:|---:|---:|---:|---:|---:|
| vp80-00-comprehensive-008.ivf (1432x888) | 47,323 | 2 | 0.02 s (83/s) | 0.02 s | 0.07 s | 1.29x | 0.37x |
| vp80-05-sharpness-1438.ivf (176x144) | 30,573 | 11 | 0.02 s (457/s) | 0.02 s | 0.08 s | 1.25x | 0.30x |
| vp80-02-inter-1418.ivf (176x144) | 110,907 | 108 | 0.11 s (943/s) | 0.08 s | 0.08 s | 1.47x | 1.37x |
| vp80-00-comprehensive-014.ivf (175x143, high rate) | 196,808 | 49 | 0.05 s (1049/s) | 0.03 s | 0.08 s | 1.45x | 0.58x |
| all 62 | 3,562,037 | 1932 | 2.03 s (949/s) | 1.41 s | 4.50 s | 1.45x | 0.45x |

| VP9 stream | bytes | pictures | drishti | libvpx, no SIMD | ffmpeg | drishti over the first | over ffmpeg |
|---|---:|---:|---:|---:|---:|---:|---:|
| vp90-2-00-quantizer-00.webm (352x288, the finest quantizer) | 148,198 | 2 | 0.03 s (61/s) | 0.02 s | 0.08 s | 2.14x | 0.42x |
| vp90-2-00-quantizer-32.webm (352x288) | 17,194 | 2 | 0.01 s (196/s) | 0.01 s | 0.07 s | 1.36x | 0.15x |
| vp90-2-09-aq2.webm (352x288, segments) | 129,312 | 100 | 0.24 s (417/s) | 0.21 s | 0.11 s | 1.14x | 2.11x |
| vp90-2-08-tile-4x4.webm (1440x1080, sixteen tiles) | 159,992 | 5 | 0.22 s (23/s) | 0.19 s | 0.12 s | 1.19x | 1.82x |
| vp91-2-04-yuv444.webm (4:4:4) | 16,114 | 10 | 0.07 s (144/s) | 0.07 s | 0.09 s | 1.02x | 0.76x |
| vp92-2-20-10bit-yuv420.webm (10 bits) | 12,690 | 10 | 0.02 s (574/s) | 0.01 s | 0.09 s | 1.60x | 0.19x |
| all 314 | 25,668,127 | 4876 | 49.73 s (98/s) | 44.36 s | 39.51 s | 1.12x | 1.26x |

Measured 2027-01-01 on an AMD Ryzen 7 5800H (8 cores, 16 threads) with libvpx 1.17.0 and ffmpeg 9.1, the least of two runs each, four streams at a time
beside other work (a load of 9 on 16 threads). A ratio moves with that by some hundredths, up to 0.1 at a load of 14: a picture's samples are
16 bits wide here, and what else is in the caches counts.

**The bar.** `make bench-vpx` fails when drishti takes more than 1.5 times libvpx's time without SIMD over all the streams of either codec. 0.11.3 took
about twice what 0.11.4 does. By instructions, which no load changes, it is 1.45 times libvpx's for VP8 and 1.06 for VP9 (0.11.9: 1.47 and 1.12).

**Where it is slowest:** at very high rates, where nearly all of the time goes into reading coefficients bool by bool, and no two at once: VP9's
`vp90-2-09-subpixel-00.ivf` takes 1.97 times libvpx's. The filters and predictions take four samples to a word already; what is left to gain there is SIMD's, which is planned
for after v1.0.

## The encoders of VP8 and VP9 against vpxenc (0.11.8)

Measured by [`scripts/vpx-bd.py`](../scripts/vpx-bd.py), which anyone can re-run; `make conformance-vp8` and `make conformance-vp9` measure the same again
(section `bd`) and hold both encoders to it. Eight clips of 60 pictures, real footage, each coded at four targets by drishti (`VPxENC_RC_VBR`, told how many
pictures come, every decision, VP9 with `vp9_encoder_set_lookahead(enc, 8)`) and by `vpxenc --good --cpu-used=0` in two passes with a lag of 25 and altref pictures.
The Bjontegaard difference in bits at equal luma PSNR, on ffmpeg's decode of both; below 0 drishti needs fewer.

| clip | VP8's targets, kb/s | VP8 | VP9's targets, kb/s | VP9 |
|---|---|---:|---|---:|
| foreman (352x288): a man who talks, a camera held in the hand | 532, 402, 251, 121 | -23.7% | 493, 311, 129, 53 | -13.4% |
| calendar (352x288): a toy train before a calendar | 1730, 1173, 658, 283 | +21.1% | 1464, 780, 323, 121 | -12.8% |
| horses (416x240): riders, a camera that follows | 1347, 947, 543, 261 | -8.2% | 1126, 652, 293, 126 | -11.7% |
| bubbles (416x240): children and soap bubbles | 1109, 798, 471, 219 | -3.0% | 818, 524, 249, 94 | -8.5% |
| basket (416x240): a basketball game | 593, 411, 234, 109 | -9.1% | 498, 285, 123, 51 | -13.4% |
| square (416x240): tables on a square, from above | 1358, 905, 464, 172 | +15.5% | 921, 472, 171, 70 | -11.5% |
| fade (416x240): a hillside that goes dark | 190, 139, 93, 53 | -9.8% | 117, 71, 36, 18 | -14.3% |
| cuts (416x240): five pieces of these, one after another | 1064, 762, 446, 209 | +8.9% | 849, 510, 238, 101 | -0.2% |
| **on average** | | **-1.1%** | | **-10.8%** |

**The bar** (0.11.8): on average no more bits than vpxenc, and for no clip a quarter more. vpxenc sees all of a clip before it codes any of it; drishti goes through it once.
Where VP8 loses, `calendar` and `square`, little moves and there is much detail: altref pictures out of what is to come, which drishti's VP8 encoder does not have, pay there. VP9 without its
lookahead takes 4.6% more bits than vpxenc on average, and 39% more on `square`.

**What it costs** (`make bench-vpx-encode`, some three minutes), at the second target of `foreman` and of `basket`, beside both passes of the same vpxenc built without its SIMD. Instructions
do not change with what else the machine does; times do (a load of 13 on 16 threads here):

| | drishti, a picture | pictures a second | over vpxenc, no SIMD: instructions | CPU time |
|---|---:|---:|---:|---:|
| VP8, foreman at 402 kb/s | 0.92 billion instructions | 10.27 | 2.23x | 2.29x |
| VP8, basket at 411 kb/s | 0.80 billion instructions | 12.53 | 2.35x | 1.93x |
| VP9, foreman at 311 kb/s | 7.48 billion instructions | 1.35 | 0.94x | 0.80x |
| VP9, basket at 285 kb/s | 4.91 billion instructions | 2.15 | 0.77x | 0.67x |

There is no scale of speeds: with every decision asked for, each is weighed by what it costs and what it loses ([fewer take less](api.md#encoding-vp8-srcvp8_enccyr)). `--cpu-used=0` is vpxenc's slowest and best but for `--best`. Its SIMD, which drishti has none of before v1.0, makes VP9's
five times as fast and VP8's twice (one clip, the same bytes).
