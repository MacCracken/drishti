#!/usr/bin/env python3
"""superres_long_rows_ref.py — the known answers of tests/av1_superres.tcyr test_superres_upscale_long_rows (0.8.12):
five long rows at 8/10/12 bits, rough enough that Clip1 fires at 0 and at the maximum inside the interior span, upscaled
by superres_upscale_ref.spec_row (7.16, asserted equal to dav1d's resize_c there)."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from superres_upscale_ref import spec_row, spec_geometry, dav1d_resize_row
cases = [(40, 64, 8, 1), (40, 75, 10, 2), (33, 60, 12, 3), (57, 64, 8, 4), (16, 28, 8, 5)]
for sw, uw, bd, salt in cases:
    mask = (1 << bd) - 1
    # rough row: big alternating jumps so the 8-tap overshoots: Clip1 fires at 0 and at the maximum
    src = [(((i * 151) + (salt * 37) + ((i & 1) * 400) + ((i & 4) * 97)) * 29) & mask for i in range(sw)]
    step, x0 = spec_geometry(sw - 2, uw)        # geometry from a visible width 2 below the tap extent
    out = spec_row(src, sw - 1, uw, step, x0, bd)
    ref2 = dav1d_resize_row(src, sw, uw, step, x0, bd)
    assert out == ref2
    nint = 0
    for x in range(uw):
        srcX = -(1 << 14) + x0 + x * step
        b = srcX >> 14
        if 3 <= b <= sw - 5: nint += 1
    cs = sum(v * (k + 1) for k, v in enumerate(out))
    print('sw=%d uw=%d bd=%d salt=%d step=%d x0=%d cs=%d first=%d last=%d interior=%d edge=%d zeros=%d maxes=%d' % (
        sw, uw, bd, salt, step, x0, cs, out[0], out[-1], nint, uw - nint, out.count(0), out.count(mask)))
