#!/usr/bin/env python3
"""scripts/h264-spec-text.py — the text of the H.264 standard, from its PDF (0.9.8).

scripts/refs/h264_cavlc_ref.py, h264_cabac_ref.py and rc_ref.py read their tables from the standard's own text, and
make conformance-h264 judges drishti's encoder by them: without build/h264-spec/h264-202606.txt its port cases are
SKIPPED. The standard is not ours to give away, so neither file is in the repository:

  1. get ITU-T H.264 (V16) (06/2026) as a PDF from https://www.itu.int/rec/T-REC-H.264 (free of charge);
  2. put it at build/h264-spec/h264-202606.pdf, or name it: scripts/h264-spec-text.py PDF

The text is every page's, as PyMuPDF gives it (python3 -m pip install pymupdf), behind a line "<<<PAGE n>>>". The ports
read the tables cell by cell, a cell a line, so the PDF and the text are both held to their sums: another edition, or
a PyMuPDF that takes the pages apart otherwise (1.28.0 made the pinned one), is said to be that and written nowhere.

Exit 0: the text is there and is the pinned one; 1 otherwise.
"""
import hashlib
import os
import sys

NAME, EDITION = 'h264', 'ITU-T H.264 (06/2026), from https://www.itu.int/rec/T-REC-H.264'   # (scripts/h265-spec-text.py sets its own)
BEFORE = '\n'   # what stands before each page's line
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
DIR = os.path.join(ROOT, 'build', 'h264-spec')
PDF = os.path.join(DIR, 'h264-202606.pdf')
TEXT = os.path.join(DIR, 'h264-202606.txt')
PDF_SHA256 = '028cf2cfefd6083ced98d3acb0b586d9328e1631c13d6f21057ad54c569b1b79'
TEXT_SHA256 = '3a58d8f3f5504a10fb6ef0a1f80ceeefd295895621fe029a1f38eb90c7ad33ce'


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def missing():
    """What keeps the text from being used: None, or ( 'missing' or 'bad', why )."""
    if not os.path.exists(TEXT):
        return 'missing', 'no %s: scripts/%s-spec-text.py makes it from the PDF' % (os.path.relpath(TEXT, ROOT), NAME)
    if sha256(TEXT) != TEXT_SHA256:
        return 'bad', '%s is not the pinned text: scripts/%s-spec-text.py makes it anew' % (os.path.relpath(TEXT, ROOT), NAME)
    return None


def main():
    if missing() is None:
        print('%s-spec-text: %s is there, and is the pinned text' % (NAME, TEXT))
        return 0
    pdf = sys.argv[1] if len(sys.argv) > 1 else PDF
    if not os.path.exists(pdf):
        print('%s-spec-text: no %s (%s)' % (NAME, pdf, EDITION))
        return 1
    if sha256(pdf) != PDF_SHA256:
        print('%s-spec-text: %s has sha256 %s, not %s: another edition, or a damaged download' % (
            NAME, pdf, sha256(pdf), PDF_SHA256))
        return 1
    try:
        import fitz   # PyMuPDF
    except ImportError:
        print('%s-spec-text: needs PyMuPDF (python3 -m pip install pymupdf)' % NAME)
        return 1
    with fitz.open(pdf) as doc:
        text = ''.join(BEFORE + '<<<PAGE %d>>>\n' % (k + 1) + page.get_text() for k, page in enumerate(doc)).encode()
    if hashlib.sha256(text).hexdigest() != TEXT_SHA256:
        print('%s-spec-text: this PyMuPDF (%s) takes the pages apart otherwise than 1.28.0, which made the pinned '
              'text; nothing written' % (NAME, fitz.VersionBind))
        return 1
    os.makedirs(DIR, exist_ok=True)
    part = '%s.part.%d' % (TEXT, os.getpid())
    with open(part, 'wb') as f:
        f.write(text)
    os.replace(part, TEXT)
    print('%s-spec-text: %s, %d bytes' % (NAME, TEXT, len(text)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
