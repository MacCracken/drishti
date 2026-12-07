# drishti — AV1 benchmarks

Measured at 0.8.11 by [`scripts/bench.py`](../scripts/bench.py), which anyone can re-run: it builds the two
benchmark programs ([`programs/bench-decode.cyr`](../programs/bench-decode.cyr),
[`programs/bench-encode.cyr`](../programs/bench-encode.cyr)), makes every stream and clip it measures, checks every
output, and prints the figures below. It needs dav1d, aomdec, aomenc, rav1e, SvtAv1EncApp, ffmpeg and the published
vectors that `make conformance` fetches.

**The short version:** drishti decodes and encodes correctly and slowly. Nothing in it is optimized yet: it is
written for correctness against the spec, uses no SIMD, and runs on one thread. Speed is not in the
0.8.x charter; this page measures where it starts.

Measured 2026-12-07 on an AMD Ryzen 7 5800H (8 cores, 16 threads), with libaom 3.15.3, dav1d 1.5.5, rav1e 0.8.1
and SVT-AV1 4.3.0 (for its streams only); the run took 22 minutes.

## Decode

drishti takes **240 to 302 times dav1d's CPU time** on the natural streams, and 139 to 161 times aomdec's, at 1.9
to 2.9 pictures a second at 352x288. Over the published corpus, where most streams are a few pictures and tiny, it takes
177 and 85 times.

| stream | bytes | drishti | dav1d | aomdec | drishti / dav1d | drishti / aomdec |
|---|---:|---:|---:|---:|---:|---:|
| natural, 352x288, 39 pictures, `aomenc --good --cpu-used=6 --cq-level=32` | 180,924 | 18.89 s (2.1 pictures/s) | 0.063 s | 0.123 s | 301x | 154x |
| the same, `rav1e --speed 6 --quantizer 100` | 230,415 | 20.76 s (1.9 pictures/s) | 0.069 s | 0.129 s | 302x | 161x |
| the same, `SvtAv1EncApp --preset 8 --crf 35` | 195,013 | 13.63 s (2.9 pictures/s) | 0.057 s | 0.098 s | 240x | 139x |
| all 242 published libaom vectors, 611 pictures, one process each | | 375.3 s | 2.12 s | 4.43 s | 177x | 85x |

drishti decoded each of the three natural streams to dav1d's frames, byte for byte, and all three decoders decoded
all 242 vectors.

## Encode

Deciding what the acceptance gate decides (32243711: every decision but intra block copy and scene cuts), drishti
**compresses better than rav1e** at its default speed (−17.29% BD-rate on natural
pictures, −45.18% on the synthetic pan) and better than `aomenc --rt`. It is **within +3.77% and −7.25% of
`aomenc --good`**. It takes **1,000 to 2,600 times aomenc --good's CPU time**, 700 to 1,300 times rav1e's at its
default speed, and 0.014 to 0.018 pictures a second at 176x144. Deciding nothing, drishti codes about 20 pictures a
second, within a factor of two of aomenc's good-quality speed. For the same PSNR its streams are then three to five
times the size (deciding what the gate decides needs 69.75% and 81.09% fewer bytes).

The two clips, at qindex 40, 80, 120, 160 and 200 (30 pictures each, CPU seconds over all five):

| natural pictures | CPU | pictures/s | bytes at q40 / 80 / 120 / 160 / 200 |
|---|---:|---:|---|
| drishti, deciding nothing (decide 0, 8x8 blocks) | 1.50 s | 19.9 | 48844 / 35034 / 24173 / 13700 / 5965 |
| drishti, deciding what the gate decides (32243711) | 2201.59 s | 0.0136 | 23738 / 14448 / 8722 / 4258 / 1860 |
| `aomenc --good --cpu-used=8` | 0.85 s | 35.4 | 21698 / 12114 / 7079 / 4664 / 2800 |
| `aomenc --rt --cpu-used=8` | 0.19 s | 160.8 | 33042 / 22725 / 15090 / 9120 / 6062 |
| `rav1e --speed 6 --tune Psnr` | 1.75 s | 17.2 | 21437 / 12611 / 7306 / 3867 / 1724 |
| `rav1e --speed 10 --tune Psnr` | 0.70 s | 42.8 | 28810 / 17848 / 10577 / 4815 / 1899 |

| testsrc2 panned | CPU | pictures/s | bytes at q40 / 80 / 120 / 160 / 200 |
|---|---:|---:|---|
| drishti, deciding nothing (decide 0, 8x8 blocks) | 1.42 s | 21.1 | 41298 / 31609 / 23686 / 15473 / 8315 |
| drishti, deciding what the gate decides (32243711) | 1660.93 s | 0.0181 | 9976 / 8179 / 7085 / 5054 / 3086 |
| `aomenc --good --cpu-used=8` | 1.68 s | 17.8 | 11614 / 9013 / 7110 / 4429 / 2575 |
| `aomenc --rt --cpu-used=8` | 0.17 s | 173.9 | 21752 / 16139 / 12414 / 8245 / 5005 |
| `rav1e --speed 6 --tune Psnr` | 2.42 s | 12.4 | 16271 / 11965 / 8787 / 5542 / 3035 |
| `rav1e --speed 10 --tune Psnr` | 0.92 s | 32.8 | 30843 / 21873 / 15017 / 8452 / 4008 |

drishti deciding what the gate decides, against each (BD-rate, negative = fewer bytes for the same PSNR; the PSNR
range both curves cover; drishti's CPU time over the other's):

| against | natural pictures | testsrc2 panned |
|---|---|---|
| drishti deciding nothing | −69.75% (29.00–45.21 dB), 1463x | −81.09% (34.79–48.10 dB), 1171x |
| `aomenc --good --cpu-used=8` | **+3.77%** (30.82–45.79 dB), 2601x | **−7.25%** (34.79–53.71 dB), 987x |
| `aomenc --rt --cpu-used=8` | −36.25% (32.03–46.31 dB), 11803x | −70.84% (34.79–40.54 dB), 9629x |
| `rav1e --speed 6 --tune Psnr` | **−17.29%** (29.00–43.45 dB), 1260x | **−45.18%** (34.79–49.12 dB), 686x |
| `rav1e --speed 10 --tune Psnr` | −47.78% (29.00–42.87 dB), 3138x | −77.14% (34.79–44.30 dB), 1815x |

The four figures against aomenc are the acceptance gate's to the hundredth (`make conformance`, 0.8.10's cut:
+3.77%, −36.25%, −7.25%, −70.84%): the script and the gate agree. Every stream decoded identically in aomdec and
dav1d.

**What the encode figures cover:** two clips of six pictures at 176x144, single pass, one thread. aomenc and rav1e
are built for far larger pictures, longer clips, lookahead and threads, none of which this measures. drishti codes
in display order with no lookahead, so a longer clip would favour aomenc and rav1e, whose frame structures pay off
over more pictures.

## Why drishti is slow

No part of drishti has been optimized for speed. Every sample goes through the spec's arithmetic one at a time, with no
SIMD and no threads, and the encoder tries each candidate as a full trial through the decoder's
own code. That is how its streams are held bit-exact. dav1d and libaom are built around hand-written SIMD
and threads. Speed is not in the 0.8.x charter, and no arc on the [roadmap](development/roadmap.md) optimizes
it yet; 0.13.x captures these benchmarks for every family.

## How it measures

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
