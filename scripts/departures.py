#!/usr/bin/env python3
"""departures.py — drishti's departures from libaom, measured on libaom (0.8.10 bite 9).

At 0.8.9's acceptance drishti's inter frames of natural pictures trailed `aomenc --cpu-used=8` by +5% to +18% BD-rate,
key frames at parity. drishti departs from libaom's good-quality speed 6 (what --cpu-used=8 codes) in several tools;
this script measures what each is worth by putting libaom through it, one at a time:

  * SINGLE: libaom's anchor with one of drishti's departures — the BD-rate it costs libaom;
  * ALL: libaom with every departure at once (and with drishti's flat frame structure too: display order, no
    lookahead, no temporal model, one qindex for every frame) — how much of drishti's gap the departures explain;
  * LEAVE-ONE-OUT: that encoder with one tool given back — what closing that departure alone is worth to an encoder
    that otherwise departs as drishti does. This is the table that names what drishti should close first.

The departures: no global motion, no temporal MVs (use_ref_frame_mvs), no extended partitions, no 4x4 blocks, no dual
filter, no trellis (coefficient optimization), quarter-sample vectors only (allow_high_precision_mv 0), the largest
transform for every block of an inter frame (TX_MODE_LARGEST), and a local warp's NEWMV not searched again
(av1_refine_warped_mv). The first six are aomenc flags; the last three are switches departures-libaom.patch adds to a
copy of libaom's source (environment variables DRP_QPEL, DRP_INTER_TXL, DRP_WARP_NOREFINE; DRP_HP_CURQ / DRP_HP_ALWAYS
replace libaom's learned eighth-sample rule with its qindex < 128 fallback / with always).

Scoring is conformance's: each configuration at qindex 40..200 (--cq-level q / 4, one thread, --end-usage=q), the IVF
file's bytes, the squared error of aomdec's output over every sample of every picture, PSNR pooled by sample count,
BD-rate as log-rate linear in PSNR over 201 points of the curves' overlap (scripts/conformance.sh rdcase).

Needs: ref/aom (ref/README.md), cmake and a C compiler, aomenc / aomdec / ffmpeg on PATH (the system aomenc is the
anchor, as in make conformance), and build/vectors (the published corpus). Builds the patched aomenc in
build/departures/, caches every point in build/departures/cache.json.

    scripts/departures.py [--jobs N] [--clips trees176,bus352,...] [--table single|all|loo|every]
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "build", "departures")
VDIR = os.environ.get("CONFORMANCE_VECTORS", os.path.join(ROOT, "build", "vectors"))
PATCH = os.path.join(ROOT, "scripts", "departures-libaom.patch")
PAT = os.path.join(WORK, "aomenc")
SYS = "aomenc"
QS = [40, 80, 120, 160, 200]

# the natural clips: (published vector, aomdec flags, frames, scale to W x H or None)
CLIPS = {
    "trees176": ("av1-1-b8-02-allintra.ivf", [], 6, (176, 144)),   # the acceptance section's natural clip
    "trees352": ("av1-1-b8-02-allintra.ivf", [], 6, None),
    "trees176x30": ("av1-1-b8-02-allintra.ivf", [], 30, (176, 144)),
    "bus352": ("av1-1-b8-06-mfmv.ivf", [], 4, None),                # a street, a bus, a pan
    "hall352": ("av1-1-b8-23-film_grain-50.ivf", ["--skip-film-grain"], 10, None),   # a still hallway
    "soccer352": ("av1-1-b8-00-quantizer-00.ivf", [], 2, None),
}
G = ["--good", "--cpu-used=8"]
DEPS = {   # name: (aomenc flags, patched-build environment)
    "gm": (["--enable-global-motion=0"], {}),
    "tmv": (["--enable-ref-frame-mvs=0"], {}),
    "ext": (["--enable-ab-partitions=0", "--enable-1to4-partitions=0"], {}),
    "b4x4": (["--min-partition-size=8"], {}),
    "dual": (["--enable-dual-filter=0"], {}),
    "trellis": (["--disable-trellis-quant=1"], {}),
    "hp": ([], {"DRP_QPEL": "1"}),
    "intertx": ([], {"DRP_INTER_TXL": "1"}),
    "warpref": ([], {"DRP_WARP_NOREFINE": "1"}),
}
FLAT = ["--lag-in-frames=0", "--enable-tpl-model=0", "--deltaq-mode=0", "--min-q={cq}", "--max-q={cq}"]
CFGS = {"good8": (SYS, G, {}), "p:good8": (PAT, G, {}), "p:flat": (PAT, G + FLAT, {})}
for _k, (_f, _e) in DEPS.items():
    CFGS[f"p:no-{_k}"] = (PAT, G + _f, _e)
for _base, _extra in (("p:all", []), ("p:fall", FLAT)):
    for _give in [None, *DEPS]:
        _fl, _en = list(G + _extra), {}
        for _k, (_f, _e) in DEPS.items():
            if _k != _give:
                _fl += _f
                _en.update(_e)
        CFGS[_base if _give is None else f"{_base}-{_give}"] = (PAT, _fl, _en)


def build():
    if os.path.exists(PAT):
        return
    src = os.path.join(WORK, "aom-src")
    if not os.path.isdir(os.path.join(ROOT, "ref", "aom")):
        sys.exit("departures: no ref/aom (see ref/README.md)")
    shutil.rmtree(src, ignore_errors=True)
    shutil.copytree(os.path.join(ROOT, "ref", "aom"), src, ignore=shutil.ignore_patterns(".git"))
    bdir = os.path.join(WORK, "aom-build")
    for cmd, cwd in ((["patch", "-p1", "-i", PATCH], src),
                     (["cmake", "-S", src, "-B", bdir, "-DENABLE_TESTS=0", "-DENABLE_DOCS=0", "-DENABLE_TOOLS=0",
                       "-DCMAKE_BUILD_TYPE=Release"], None),
                     (["make", "-C", bdir, f"-j{os.cpu_count()}", "aomenc"], None)):
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"departures: {cmd[0]} failed:\n{(r.stdout + r.stderr)[-2000:]}")
    shutil.copy(os.path.join(bdir, "aomenc"), PAT)


def clip_yuv(name):
    ivf, dflags, fr, scale = CLIPS[name]
    out = os.path.join(WORK, f"{name}.yuv")
    if not os.path.exists(out):
        raw = os.path.join(WORK, f"{name}.raw.yuv")
        subprocess.run(["aomdec", "--rawvideo", *dflags, "-o", raw, os.path.join(VDIR, ivf)], check=True,
                       capture_output=True)
        vf = ["-vf", f"scale={scale[0]}:{scale[1]}"] if scale else []
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", "352x288",
                        "-i", raw, *vf, "-frames:v", str(fr), "-pix_fmt", "yuv420p", "-f", "rawvideo", out],
                       check=True)
        os.remove(raw)
    w, h = scale if scale else (352, 288)
    return out, w, h, fr


def point(job):
    clip, cf, q = job
    yuv, w, h, fr = clip_yuv(clip)
    binary, flags, env = CFGS[cf]
    base = os.path.join(WORK, f"{clip}.{cf.replace(':', '_')}.{q}")
    flags = [f.replace("{cq}", str(q // 4)) for f in flags]
    r = subprocess.run([binary, "--codec=av1", "-w", str(w), "-h", str(h), "--i420", "--fps=30/1", f"--limit={fr}",
                        "--threads=1", "--row-mt=0", *flags, "--end-usage=q", f"--cq-level={q // 4}",
                        "--disable-warning-prompt", "--ivf", "-o", base + ".ivf", yuv],
                       capture_output=True, stdin=subprocess.DEVNULL, env=dict(os.environ, **env))
    if r.returncode != 0:
        return job, {"err": r.stderr.decode(errors="replace")[-300:]}
    subprocess.run(["aomdec", "--rawvideo", "-o", base + ".yuv", base + ".ivf"], check=True, capture_output=True)
    a = open(yuv, "rb").read()
    b = open(base + ".yuv", "rb").read()
    os.remove(base + ".yuv")
    if len(a) != len(b):
        return job, {"err": f"aomdec wrote {len(b)} bytes, not {len(a)}"}
    return job, {"bytes": os.path.getsize(base + ".ivf"), "sse": sum((x - y) * (x - y) for x, y in zip(a, b)),
                 "n": len(a)}


def curve(cache, clip, cf):
    pts = []
    for q in QS:
        p = cache[f"{clip}/{cf}/{q}"]
        psnr = 99.0 if p["sse"] == 0 else 10 * math.log10(255 * 255 * p["n"] / p["sse"])
        pts.append((psnr, math.log(p["bytes"])))
    return sorted(pts)


def lr(c, x):
    for (a, ra), (b, rb) in zip(c, c[1:]):
        if a <= x <= b:
            return ra + (0 if b == a else (x - a) / (b - a)) * (rb - ra)
    return None


def bd(c0, c1):
    """BD-rate of curve c1 against c0, in percent (conformance.sh rdcase's arithmetic)."""
    lo, hi = max(c0[0][0], c1[0][0]), min(c0[-1][0], c1[-1][0])
    acc = sum(lr(c1, lo + (hi - lo) * k / 200) - lr(c0, lo + (hi - lo) * k / 200) for k in range(201))
    return (math.exp(acc / 201) - 1) * 100


def table(cache, clips, title, rows):
    print(f"\n{title}")
    print(f"{'':16s}" + "".join(f"{c:>13s}" for c in clips) + f"{'mean':>9s}")
    for label, base, cf in rows:
        v = [bd(curve(cache, c, base), curve(cache, c, cf)) for c in clips]
        print(f"{label:16s}" + "".join(f"{x:+13.2f}" for x in v) + f"{sum(v) / len(v):+9.2f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--clips", default=",".join(CLIPS))
    ap.add_argument("--table", default="every", choices=["single", "all", "loo", "every"])
    a = ap.parse_args()
    clips = a.clips.split(",")
    os.makedirs(WORK, exist_ok=True)
    build()
    for c in clips:
        clip_yuv(c)
    cfgs = ["good8", "p:good8"]
    if a.table in ("single", "every"):
        cfgs += [f"p:no-{k}" for k in DEPS]
    if a.table in ("all", "every"):
        cfgs += ["p:flat", "p:all", "p:fall"]
    if a.table in ("loo", "every"):
        cfgs += ["p:fall"] + [f"p:fall-{k}" for k in DEPS]
    cache_f = os.path.join(WORK, "cache.json")
    cache = json.load(open(cache_f)) if os.path.exists(cache_f) else {}
    jobs = [(c, cf, q) for c in clips for cf in dict.fromkeys(cfgs) for q in QS if f"{c}/{cf}/{q}" not in cache]
    with ProcessPoolExecutor(a.jobs) as ex:
        for (c, cf, q), r in ex.map(point, jobs):
            if "err" in r:
                sys.exit(f"departures: {c} {cf} q{q}: {r['err']}")
            cache[f"{c}/{cf}/{q}"] = r
    json.dump(cache, open(cache_f, "w"), indent=0)
    table(cache, clips, "the patched build against the system's anchor (should be about 0)",
          [("p:good8", "good8", "p:good8")])
    if a.table in ("single", "every"):
        table(cache, clips, "SINGLE: what each departure costs libaom (BD-rate against its anchor)",
              [(f"no {k}", "p:good8", f"p:no-{k}") for k in DEPS])
    if a.table in ("all", "every"):
        table(cache, clips, "ALL: libaom with every departure (against its anchor)",
              [("flat structure", "p:good8", "p:flat"), ("all departures", "p:good8", "p:all"),
               ("both", "p:good8", "p:fall")])
    if a.table in ("loo", "every"):
        table(cache, clips, "LEAVE-ONE-OUT: one tool given back to libaom with every departure and the flat structure",
              [(f"give back {k}", "p:fall", f"p:fall-{k}") for k in DEPS])


if __name__ == "__main__":
    main()
