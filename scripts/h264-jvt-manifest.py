#!/usr/bin/env -S python3 -I
"""Build tests/h264/jvt.tsv, the manifest scripts/conformance-h264.py reads,
from the JVT conformance zips (ITU-T H.264.1, the AVCv1 and FRExt folders).

Usage: scripts/h264-jvt-manifest.py ZIPDIR FETCHED > tests/h264/jvt.tsv
  ZIPDIR   the downloaded zips
  FETCHED  lines "<folder> <zip>" (which folder each zip came from)

For each vector it pins the zip's sha256 and names the members the gate
reads: the bitstream, the reference YUV (JM's decoded output) and the syntax
trace. Where a zip holds two YUVs the choice is fixed here, by rule:
  *-norpt.yuv   is chosen over *.yuv: the other applies pic_struct frame
                repetition (3:2 pull-down), a display process, not decoding
  *_nogray.yuv  is chosen over *.yuv: the other pads the cropped picture
                back to the coded size with gray
The output size is ffprobe's (cropped) width and height.

THE SCOPE COLUMN (0.9.x: progressive, 8-bit, 4:2:0; no FMO / ASO / redundant
slices / SP / SI / data partitioning) is classified from sources drishti had
no hand in: ffmpeg's header trace (trace_headers: frame_mbs_only_flag,
chroma_format_idc, the bit depths, qpprime_y_zero_transform_bypass_flag,
num_slice_groups_minus1, redundant_pic_cnt, slice_type, slice order), a raw
scan of the NAL unit types (data partitions), and the vector's own readme.
ffprobe gives the output size only (it reports a monochrome stream as yuv420p,
and a 3:2 pull-down's pic_struct as a field order).
THE EXPECTATION COLUMN is the ratchet for the decoder as it stands; this
script seeds it from a decode run of drishti's program, and prints to stderr
every vector whose refusal does not agree with the independent scope, for a
person to resolve before the manifest is committed.

Exit 0: every zip has its line; 1: a zip was left out (stderr says why), or there was none.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PROG = os.path.join(ROOT, 'build', 'drishti-h264-conformance')
STREAM_RX = re.compile(r'\.(264|jsv|26l|avc|h264|jvt|bit|bits)$', re.I)
YUV_RX = re.compile(r'(\.yuv|_rec\.qcif|\.qcif)$', re.I)
TRACE_RX = re.compile(r'(trace|\.trc$)', re.I)
TRACE_NOT = re.compile(r'(mv_?trace|block_trace)', re.I)
README_RX = re.compile(r'readme', re.I)
sys.path.insert(0, os.path.join(ROOT, 'scripts'))


# REVIEWED DECISIONS, applied over what the script derives; each with its reason. Fields: trace_mode (appended
# to the trace member as "#mode"), trace (the member, or '-'), scope, w / h (the output size), stream / yuv (members), extra (more lines for one
# zip, as (variant, stream, yuv, trace, w, h, scope) — named "zip:variant").
MANUAL = {
    'CVPCMNL1_SVA_C': {'trace_mode': 'prefix', 'why': "SVA's trace prints the first picture's headers only"},
    'CVPCMNL2_SVA_C': {'trace_mode': 'prefix', 'why': "SVA's trace prints the first picture's headers only"},
    'sp2_bt_b': {'trace_mode': 'novui', 'why': "BT's encoder trace prints no VUI (the SPS codes about 40 bits of it)"},
    'MR2_MW_A': {'trace': '-', 'why': "the Mcubeworks encoder trace logs picture 15 twice (an encoder retry), the first "
                 "time without the MMCO the stream codes; ffmpeg and drishti read the stream alike (fftrace)"},
    # FRExt traces in two contributors' own formats (scripts/conformance-h264.py FOREIGN) and Sony's (0.9.3): the High
    # vectors whose 8x8 syntax they hold element by element. The other Broadcom zips carry traces in the same format,
    # up to 1.4 GB each: not gated, the pictures of those vectors are
    'FRExt1_Panasonic_D': {'trace': 'FRExt1_Panasonic_trace.txt', 'trace_mode': 'pana', 'why': 'CAVLC, the 8x8 transform'},
    'FRExt3_Panasonic_E': {'trace': 'FRExt3_Panasonic_trace.txt', 'trace_mode': 'pana', 'why': 'CABAC, both transforms'},
    'brcm_freh3': {'trace': 'Freh3.trc', 'trace_mode': 'sand', 'why': 'CABAC, the 8x8 transform'},
    'freh1_b': {'trace': 'Freh1_B.trc', 'trace_mode': 'sand', 'why': 'CAVLC, direct_8x8_inference_flag 0'},
    'freh12_b': {'trace': 'Freh12_B.trc', 'trace_mode': 'sand', 'why': 'CABAC, direct_8x8_inference_flag 0'},
    'FRExt_MMCO4_Sony_B': {'trace': 'FRExt_MMCO4_Sony_B/FRExt_MMCO4_Sony_B.log', 'trace_mode': 'nopos', 'why': "a JM "
                           "decoder trace named .log, its CABAC positions its own engine's, not the stream's"},
    'FM1_BT_B': {'scope': 'fmo', 'why': 'flexible macroblock ordering; its zip carries no readme'},
    'FM2_SVA_C': {'w': 176, 'h': 144, 'why': 'ffprobe cannot open an FMO stream; QCIF per its readme (17 frames of '
                  '38016 bytes in its YUV)'},
    'alphaconformanceG': {
        'stream': 'alphaconformanceG/test8b43.264', 'yuv': 'alphaconformanceG/test8b43.yuv',
        'why': 'three streams in one zip (its readme): the foreground alone (test8b43, High 4:2:0, 43 frames), the '
               'alpha alone (test7a43.264patched, monochrome) and the two combined with auxiliary pictures',
        # the alpha stream's trace is of the stream BEFORE its SPS was patched (profile 77 -> 100): not usable
        'extra': [('alpha', 'alphaconformanceG/test7a43.264patched', 'alphaconformanceG/test7a43.yuv', '-',
                   960, 544, 'chroma-format'),
                  # the combined stream's PRIMARY pictures are the foreground stream's: ffmpeg's decode of it is a byte
                  # prefix of test8b43.yuv (its first 40 frames of 43; checked 0.9.0 bite 4), so JM's foreground YUV
                  # judges them frame by frame. It codes 40 pictures against a reference of 43, so decoded whole its
                  # expectation is `first 40` (0.9.1 bite 3), not `all`
                  ('combined', 'alphaconformanceG/alphaconformanceG.264', 'alphaconformanceG/test8b43.yuv', '-', 960,
                   544, 'in (the primary pictures; their auxiliary pictures are ignored, 7.4.1.2.3)', 40)]},
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def pick_yuv(names):
    c = [n for n in names if YUV_RX.search(n)]
    if len(c) == 1:
        return c[0], None
    for tag in ('-norpt.yuv', '_nogray.yuv'):
        t = [n for n in c if n.lower().endswith(tag)]
        if len(t) == 1:
            return t[0], None
    return None, 'reference YUV ambiguous: %s' % c


def readme_scope(text):
    """The out-of-scope reasons a readme states (lower-case keys)."""
    t = text.lower()
    why = set()
    if re.search(r'frame/field coding\s*:\s*(field|mb adaptive|paff|mbaff|frame/field|picture adaptive)', t) \
            or re.search(r'picture structure\s*(:|\s)\s*(field|mbaff|paff)', t) \
            or re.search(r'\b(mbaff|paff)\b\s*:?\s*(yes|on)\b', t):
        why.add('interlaced')
    m = re.search(r'(?:number )?slice groups\s*:?\s*(\d+)', t)
    if (m and int(m.group(1)) > 1) or re.search(r'\bfmo\s*:\s*(yes|used|on|type)', t):
        why.add('fmo')
    if re.search(r'arbitrary slice order\s*:?\s*(yes|on)', t) or re.search(r'\baso\s*:\s*(yes|on)', t):
        why.add('aso')
    if re.search(r'redundant slices?\s*:?\s*(yes|on)', t):
        why.add('redundant')
    if re.search(r'slice types?\s*:?[^\n]*\b(sp|si)\b', t):
        why.add('sp-si')
    if 'data partition' in t and not re.search(r'data partition\w*\s*:?\s*(no|off)', t):
        why.add('data-partition')
    return why


def ffprobe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height,pix_fmt,profile,field_order', '-of', 'json', path],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    try:
        return json.loads(r.stdout)['streams'][0]
    except (KeyError, IndexError, ValueError):
        return {}


def ff_scope(path, conf):
    """The out-of-scope reasons ffmpeg's own header trace (trace_headers, its CBS parser) shows, and whether it
    traced anything: interlaced, chroma-format, bit-depth, lossless, fmo, redundant, sp-si, aso."""
    r = subprocess.run(['ffmpeg', '-v', 'debug', '-f', 'h264', '-i', path, '-c', 'copy', '-bsf:v', 'trace_headers',
                        '-f', 'null', '-'], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
    el = conf.ff_trace_elements(r.stderr)
    why = set()
    last_first = -1
    for name, v in el:
        if name == 'frame_mbs_only_flag' and v == 0:
            why.add('interlaced')
        if name == 'chroma_format_idc' and v != 1:
            why.add('chroma-format')
        if name in ('bit_depth_luma_minus8', 'bit_depth_chroma_minus8') and v != 0:
            why.add('bit-depth')
        if name == 'qpprime_y_zero_transform_bypass_flag' and v != 0:
            why.add('lossless')
        if name == 'num_slice_groups_minus1' and v > 0:
            why.add('fmo')
        if name == 'redundant_pic_cnt' and v > 0:
            why.add('redundant')
        if name == 'slice_type' and v % 5 in (3, 4):
            why.add('sp-si')
        if name == 'first_mb_in_slice':
            if 0 < v < last_first:      # within a picture (a new one starts at 0), slices out of order
                why.add('aso')
            last_first = v
    return why, bool(el)


def nal_types(stream):
    """The nal_unit_types an Annex-B stream holds (a raw scan)."""
    out = set()
    for m in re.finditer(b'\x00\x00\x01', stream):
        if m.end() < len(stream):
            out.add(stream[m.end()] & 31)
    return out


def drishti_decode(stream):
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build')) as wd:
        os.makedirs(os.path.join(wd, 'build'))
        with open(os.path.join(wd, 'build', 'h264-input.264'), 'wb') as f:
            f.write(stream)
        r = subprocess.run([PROG], cwd=wd, capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
    frames = 0
    reason = None
    failure = None
    for line in r.stdout.splitlines():
        m = re.match(r'REFUSED unit \d+ type \d+ reason (\S+)', line)
        if m:
            reason = m.group(1)
        if line.startswith('FAILED') or line.startswith('SCAN-FAILED'):
            failure = line
        m = re.match(r'SUMMARY frames=(\d+)', line)
        if m:
            frames = int(m.group(1))
    return frames, reason, failure


def readme_crcs():
    """name.zip -> CRC32 of the zip, from the H.264.1 (2010) readme's listing (build/h264-spec/readme.txt, made
    from the AVCv1 folder's 00readme_H.264.1(2010).html), when it is there."""
    crcs = {}
    path = os.path.join(ROOT, 'build', 'h264-spec', 'readme.txt')
    if not os.path.exists(path):
        return crcs
    t = [x.strip() for x in open(path, encoding='latin-1').read().split('\n')]
    for i, x in enumerate(t):
        if x.endswith('.zip') and i + 1 < len(t) and re.fullmatch(r'[0-9A-Fa-f]{8}', t[i + 1]):
            crcs[x] = int(t[i + 1], 16)
    return crcs


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    zipdir, fetched = sys.argv[1], sys.argv[2]
    lines, lost = 0, []   # the zips a line was printed for, and those left out
    crcs = readme_crcs()
    folder = {}
    with open(fetched) as f:
        for line in f:
            p = line.split()
            if len(p) == 2:
                folder[p[1]] = p[0]
    for zn in crcs:
        folder.setdefault(zn, 'AVCv1')   # the listing is that folder's
    import importlib.util
    spec = importlib.util.spec_from_file_location('conf', os.path.join(ROOT, 'scripts', 'conformance-h264.py'))
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    print('# tests/h264/jvt.tsv — the JVT conformance vectors (ITU-T H.264.1) scripts/conformance-h264.py gates.')
    print('# Made by scripts/h264-jvt-manifest.py, then reviewed by hand; edit the expect column as the decoder grows.')
    print('# Columns (tab-separated): name folder sha256 stream yuv trace width height expect scope')
    print('#   expect: all | first N | prefix N REASON | refuse REASON   (the ratchet: see conformance-h264.py)')
    print("#   scope:  in, or the out-of-scope reasons (from ffmpeg's header trace, the NAL types and the readme, "
          'not drishti)')
    for zn in sorted(os.listdir(zipdir), key=str.lower):
        if not zn.endswith('.zip'):
            continue
        name = zn[:-4]
        path = os.path.join(zipdir, zn)
        if zn in crcs:
            import zlib
            with open(path, 'rb') as f:
                c = zlib.crc32(f.read())
            if c != crcs[zn]:
                # a valid zip that is not the 2010 listing's: the folder holds a later upload (the Hi422 vectors were
                # re-zipped into folders); pinned by its sha256 alone, and the person reviewing the manifest checks it
                print('%s: CRC32 %08X, the H.264.1 (2010) readme lists %08X: a later upload, pinned by sha256 alone'
                      % (name, c, crcs[zn]), file=sys.stderr)
        else:
            print('%s: not in the H.264.1 (2010) listing; pinned by its sha256 alone' % name, file=sys.stderr)
        z = zipfile.ZipFile(path)
        names = [n for n in z.namelist() if not n.endswith('/')]
        man = MANUAL.get(name, {})
        streams = [n for n in names if STREAM_RX.search(n)]
        if 'stream' in man:
            streams = [man['stream']]
        if len(streams) != 1:
            print('%s: bitstream ambiguous: %s' % (name, streams), file=sys.stderr)
            lost.append(name)
            continue
        yuv, why = pick_yuv(names)
        if 'yuv' in man:
            yuv, why = man['yuv'], None
        if yuv is None:
            if [n for n in names if YUV_RX.search(n)]:
                print('%s: %s' % (name, why), file=sys.stderr)
                lost.append(name)
                continue
            yuv = '-'   # no reference YUV in the zip: the gate can hold the vector to a refusal only
            print('%s: no reference YUV: held to a refusal only' % name, file=sys.stderr)
        traces = [n for n in names if TRACE_RX.search(n) and not TRACE_NOT.search(n) and not n.endswith('.csv')]
        trace = '-'
        if len(traces) == 1:
            with z.open(traces[0]) as f:
                head = [l.decode('latin-1') for _, l in zip(range(200000), f)]
            if conf.trace_elements(head):
                trace = traces[0]
        elif len(traces) > 1:
            print('%s: trace ambiguous: %s' % (name, traces), file=sys.stderr)
        readme = ''
        for n in names:
            if README_RX.search(n):
                readme += z.read(n).decode('latin-1')
        stream = z.read(streams[0])
        with tempfile.NamedTemporaryFile(suffix='.264', dir=os.path.join(ROOT, 'build')) as tf:
            tf.write(stream)
            tf.flush()
            fp = ffprobe(tf.name)
        # the scope from two sources drishti had no hand in: the readme, and ffmpeg's header trace (and the NAL
        # types, by a raw scan, for data partitioning)
        scope = readme_scope(readme)
        with tempfile.NamedTemporaryFile(suffix='.264', dir=os.path.join(ROOT, 'build')) as tf:
            tf.write(stream)
            tf.flush()
            ffwhy, ffok = ff_scope(tf.name, conf)
        scope |= ffwhy
        if not ffok:
            print('%s: ffmpeg traced no header; its scope is the readme\'s alone' % name, file=sys.stderr)
        if nal_types(stream) & {2, 3, 4}:
            scope.add('data-partition')
        frames, reason, failure = drishti_decode(stream)
        if failure:
            expect = 'FAILED'
            print('%s: drishti failed: %s' % (name, failure), file=sys.stderr)
        elif reason is None:
            expect = 'all'
        elif frames == 0:
            expect = 'refuse ' + reason
        else:
            expect = 'prefix %d %s' % (frames, reason)
        if reason is None and scope:
            print('%s: drishti decodes it whole, the independent scope says %s' % (name, sorted(scope)), file=sys.stderr)
        if reason is not None and reason not in scope:
            print('%s: drishti refuses "%s", the independent scope says %s' % (name, reason, sorted(scope) or 'in'),
                  file=sys.stderr)
        if 'trace' in man:
            trace = man['trace']
        if 'trace_mode' in man and trace != '-':
            trace = trace + '#' + man['trace_mode']
        scope_s = man.get('scope', ','.join(sorted(scope)) or 'in')
        w = man.get('w', fp.get('width', 0))
        h = man.get('h', fp.get('height', 0))
        digest = sha256(path)
        print('\t'.join([name, folder.get(zn, '?'), digest, streams[0], yuv, trace, str(w), str(h), expect, scope_s]))
        lines += 1
        if zn not in folder:
            print('%s: %s does not say which folder it came from' % (name, fetched), file=sys.stderr)
        for extra in man.get('extra', []):
            (variant, xs, xy, xt, xw, xh, xscope) = extra[:7]
            first = extra[7] if len(extra) > 7 else None   # the stream codes the reference's first N frames only
            frames, reason, failure = drishti_decode(z.read(xs))
            if failure:
                xexpect = 'FAILED'
            elif reason is None and first is not None:
                xexpect = 'first %d' % first
                if frames != first:
                    print('%s:%s: decoded %d frames whole, the MANUAL table says %d' % (name, variant, frames, first),
                          file=sys.stderr)
            elif reason is None:
                xexpect = 'all'
            elif frames == 0:
                xexpect = 'refuse ' + reason
            else:
                xexpect = 'prefix %d %s' % (frames, reason)
            print('\t'.join([name + ':' + variant, folder.get(zn, '?'), digest, xs, xy, xt, str(xw), str(xh),
                             xexpect, xscope]))
    if lost or lines == 0:
        print('h264-jvt-manifest: NOT WHOLE: %d zips have their lines, left out: %s' % (
            lines, ', '.join(lost) or 'none'), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
