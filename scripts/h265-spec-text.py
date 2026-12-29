#!/usr/bin/env python3
"""scripts/h265-spec-text.py — the text of the H.265 standard, from its PDF (0.10.7), as scripts/h264-spec-text.py makes
H.264's: what scripts/refs/h265_*.py read their tables from, and without which the sections random, drawn, order and moves of
make conformance-h265 are SKIPPED. ITU-T H.265 (V11) (01/2026), free of charge from https://www.itu.int/rec/T-REC-H.265, goes
to build/h265-spec/h265-202601.pdf, or is named: scripts/h265-spec-text.py PDF. Exit 0: the text is there and is the pinned
one; 1 otherwise."""
import importlib.util
import os
import sys

_sp = importlib.util.spec_from_file_location('h264_spec_text_for_h265', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'h264-spec-text.py'))
text = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(text)
text.NAME, text.EDITION, text.BEFORE = 'h265', 'ITU-T H.265 (V11) (01/2026), from https://www.itu.int/rec/T-REC-H.265', ''
text.DIR = os.path.join(text.ROOT, 'build', 'h265-spec')
text.PDF, text.TEXT = os.path.join(text.DIR, 'h265-202601.pdf'), os.path.join(text.DIR, 'h265-202601.txt')
text.PDF_SHA256 = '78b093480e178a2b99d8cb7499934240f359c50c6d09568f8be651bc1151d4d2'
text.TEXT_SHA256 = 'a6b2cac6e2baba4a894256d8b101022a15250c8f218e8713103687537f79245a'
missing = text.missing

if __name__ == '__main__':
    sys.exit(text.main())
