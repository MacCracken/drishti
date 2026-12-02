#!/usr/bin/env python3
"""wiener_ref.py — known answers for the Wiener restoration search's arithmetic, from libaom's OWN code.

The AV1 spec defines the Wiener filter a decoder applies (7.17.4 / 7.17.5), not how an encoder picks its taps.
drishti's search (src/av1_enc_lr.cyr, AV1ENC_DECIDE_WIENER) ports libaom's search_wiener at speed 0
(av1/encoder/pickrst.c). Its last step — refining the taps against the filtered unit's error — is checked against
drishti's own decoder; its first steps have no decoder to check against:

  * the window statistics (av1_compute_stats): M, the source against each sample of the window, and H, the window's
    samples against each other, each about the unit's mean (its CDEF output's, truncated), divided by 4 at 10 bits
    and 16 at 12, toward zero;
  * the separable symmetric filter fitted to them (wiener_decompose_sep_sym: four rounds of update_a_sep_sym and
    update_b_sep_sym, each an integer Gaussian elimination, linsolve_wiener, with its own pivoting, overflow scaling
    and truncating divisions);
  * the rounding to coded taps (finalize_sym_filter: round half away from zero, an int16_t store, the tap ranges;
    a 5-tap window's taps moved in);
  * compute_score, the filter's x'Hx - 2x'M less the identity filter's.

This script makes the planes, runs libaom's own functions on them (scripts/refs/wiener_libaom.c, compiled against
ref/, which #includes pickrst.c for its statics) and prints what they return. Nothing here is transcribed from
drishti; the planes come from an LCG that tests/av1_enc_lr.tcyr reproduces (lw_planes), so the suite rebuilds each
plane, runs drishti's statistics (over the decoder's samples: on a plane with one stripe those are libaom's
replicated border exactly), its solve, rounding and score, and asserts these numbers.

Asserted here, on libaom's output: H is symmetric, and so are the solved filters; every coded tap is inside its range (Wiener_Taps_Min / Max), the
centre tap the rest of the unit gain; a 5-tap window's outer taps are 0; the digests fit an i64.

  python3 scripts/refs/wiener_ref.py          # build the harness, run the cases, check, summarise
  python3 scripts/refs/wiener_ref.py --emit   # print the suite's assertions (test_lw_libaom)
"""
import os
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HARNESS = os.path.join(REPO, "build", "wiener_libaom")
TAP_MIN = (-5, -23, -17)    # Wiener_Taps_Min (5.11.58; libaom's WIENER_FILT_TAP{0,1,2}_MINV)
TAP_MAX = (10, 8, 46)       # Wiener_Taps_Max

# (seed, width, height, bit depth, window, kind): kind 0 the source plus noise, 1 its horizontal 3-sample mean plus
# noise, 2 its vertical, 3 the source itself. Every plane at most 56 rows: one stripe, so the decoder's samples are
# the plane with its border replicated, as libaom's statistics read it.
CASES = [
    (1, 64, 48, 8, 7, 0),
    (2, 64, 48, 8, 7, 1),
    (3, 80, 40, 10, 7, 2),
    (4, 48, 56, 12, 7, 1),
    (5, 64, 48, 8, 5, 0),
    (6, 40, 32, 10, 5, 2),
    (7, 56, 40, 12, 5, 1),
    (8, 64, 32, 8, 7, 3),
    (9, 33, 17, 8, 7, 2),
]


def planes(w, h, bd, kind, seed):
    """the dgd (reconstruction) and source planes, row-major — the LCG and formulas lw_planes reproduces"""
    st = [seed]

    def rnd():
        st[0] = (st[0] * 1103515245 + 12345) & 0x7FFFFFFF
        return st[0] >> 8

    mx = (1 << bd) - 1
    sh = bd - 8

    def clip(v):
        return 0 if v < 0 else (mx if v > mx else v)

    r = 16 << sh
    src = []
    for y in range(h):
        for x in range(w):
            base = ((x * 5 + y * 3) << sh) & mx
            src.append(clip(base + (rnd() % (2 * r + 1)) - r))
    r2 = 8 << sh
    dgd = []
    for y in range(h):
        for x in range(w):
            if kind == 1:
                b = (src[y * w + max(x - 1, 0)] + src[y * w + x] + src[y * w + min(x + 1, w - 1)]) // 3
            elif kind == 2:
                b = (src[max(y - 1, 0) * w + x] + src[y * w + x] + src[min(y + 1, h - 1) * w + x]) // 3
            else:
                b = src[y * w + x]
            if kind != 3:
                b = b + (rnd() % (2 * r2 + 1)) - r2
            dgd.append(clip(b))
    return dgd, src


def build():
    src = os.path.join(REPO, "scripts", "refs", "wiener_libaom.c")
    lib = os.path.join(REPO, "ref", "aom-build", "libaom.a")
    if not os.path.exists(lib):
        sys.exit("wiener_ref.py: needs libaom built in ref/aom-build (see ref/README.md)")
    os.makedirs(os.path.dirname(HARNESS), exist_ok=True)
    subprocess.run(["cc", "-O1", "-I", os.path.join(REPO, "ref", "aom"), "-I", os.path.join(REPO, "ref", "aom-build"),
                    src, lib, "-lm", "-lpthread", "-o", HARNESS], check=True)


def run(case):
    seed, w, h, bd, win, kind = case
    dgd, src = planes(w, h, bd, kind, seed)
    req = "w %d %d %d %d %s %s\n" % (win, bd, w, h, " ".join(map(str, dgd)), " ".join(map(str, src)))
    out = subprocess.run([HARNESS], input=req, capture_output=True, text=True, check=True).stdout.split()
    v = list(map(int, out))
    w2 = win * win
    m, v = v[:w2], v[w2:]
    hm, v = v[:w2 * w2], v[w2 * w2:]
    a, v = v[:win], v[win:]
    b, v = v[:win], v[win:]
    vf, v = v[:7], v[7:]
    hf, v = v[:7], v[7:]
    score = v[0]
    assert len(v) == 1
    for i in range(w2):
        for j in range(w2):
            assert hm[i * w2 + j] == hm[j * w2 + i], ("H not symmetric", case, i, j)
    for f in (vf, hf):
        for t in range(3):
            assert TAP_MIN[t] <= f[t] <= TAP_MAX[t], ("tap out of range", case, f)
            assert f[t] == f[6 - t]
        assert f[3] == -2 * (f[0] + f[1] + f[2])
        if win == 5:
            assert f[0] == 0, ("5-tap window, outer tap", case, f)
    dig = {
        "sm": sum(m), "wm": sum((i + 1) * x for i, x in enumerate(m)),
        "sh": sum(hm), "wh": sum((i + 1) * x for i, x in enumerate(hm)),
    }
    for k, x in dig.items():
        assert -(1 << 63) <= x < (1 << 63), ("digest overflows i64", case, k)
    for f in (a, b):
        assert all(f[i] == f[win - 1 - i] for i in range(win)), ("solved filter not symmetric", case, f)
    return dig, a[:3], b[:3], vf[:3], hf[:3], score


def main():
    emit = "--emit" in sys.argv
    build()
    for case in CASES:
        dig, a, b, vf, hf, score = run(case)
        seed, w, h, bd, win, kind = case
        if emit:
            print("    lw_case(%d, %d, %d, %d, %d, %d);" % case)
            nm = "case %d (%dx%d %d-bit, %dx%d window, kind %d)" % (seed, w, h, bd, win, win, kind)
            for k in ("sm", "wm", "sh", "wh"):
                print("    assert_eq(Lw_%s, %d, \"%s: %s\");" % (k.capitalize(), dig[k], nm, k))
            print("    lw_solved(%d, %d, %d, %d, %d, %d, \"%s: the filters solved\");" % (tuple(a) + tuple(b) + (nm,)))
            print("    lw_taps(%d, %d, %d, %d, %d, %d, \"%s: the coded taps\");" % (tuple(vf) + tuple(hf) + (nm,)))
            print("    assert_eq(Lw_Score, %d, \"%s: compute_score\");" % (score, nm))
        else:
            print("case %d %dx%d bd %d win %d kind %d: vfilter %s hfilter %s score %d" % (seed, w, h, bd, win, kind,
                                                                                       vf, hf, score))
    if not emit:
        print("%d cases: libaom's statistics, solve, rounding and score; every check held" % len(CASES))


if __name__ == "__main__":
    main()
