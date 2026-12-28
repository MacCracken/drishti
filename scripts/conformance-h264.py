#!/usr/bin/env -S python3 -I
"""drishti H.264 conformance gate (0.9.0): decode H.264 streams drishti did NOT
produce and judge them against decoders drishti had no hand in.

WHY: every other check in this repo is drishti against itself, or against an
oracle transcribed from the same reading of the spec as the code. This gate
judges drishti against the JM reference decoder's output and syntax traces (the
JVT conformance vectors of ITU-T H.264.1), and against ffmpeg and openh264 where
both agree (streams x264 and openh264 encode here).

TWELVE SECTIONS (refs: see REFS_PORT below):
  trace    every vector whose zip carries a syntax trace with header elements:
           drishti's trace mode (every SPS / PPS / slice header element it reads)
           against the trace, element by element, name and value; and where the
           trace is a JM DECODER trace, every slice-data element of each slice
           drishti parses (I, P and B, CAVLC and CABAC) with its bit position too. Seven trace
           formats are read (JM decoder and encoder traces, and five
           contributors' own, two of them FRExt's, `member#sand` and `member#pana`,
           which print every slice-data element without its position: 0.9.3); a trace with no header elements has no case. Where
           a trace prints a codeword, the value is decoded from it. A manifest
           trace entry `member#prefix` declares a trace that prints only the first
           picture's headers, `member#novui` one that prints no VUI, `member#nopos` one whose bit positions are not
           the stream's; TRACE_EXCEPTIONS lists elements a trace gets wrong,
           each checked against the stream's own bytes.
  fftrace  every vector: the same comparison against ffmpeg's own header trace
           (trace_headers, its CBS parser), a second reference beside the vector's
           trace and the only one for vectors that ship none.
  rewrite  every vector (0.9.4, the encode lane's writers): each SPS, PPS and
           slice header parsed, written back by drishti and compared with the
           stream's own bits, and each macroblock of every CAVLC I and P slice
           in scope likewise: see rewrite_case.
  decode   every vector: drishti's decoder against the reference YUV in the zip,
           held to the EXPECTATION its manifest line states (below).
  memory   the in-scope vectors of up to MEMORY_YUV bytes of output (every one
           with H264_CONF_MEMORY=all, for a release cut), three times through
           ONE decoder whose freed memory is poisoned (0.9.3): the third pass must equal the reference
           YUV frame for frame and take nothing from the global allocator (the
           memory bound: src/h264_dec.cyr, MEMORY; ADR 0002).
  gen      x264 and openh264 encodes made here, judged against ffmpeg's decode,
           which must first equal openh264's (h264dec), or for B pictures GStreamer's
           Vulkan decoder's — else the case cannot be judged, and that is a failure, not a pass. Each case's header elements
           are also checked against ffmpeg's own header trace (trace_headers), and
           each case proves, on ffmpeg's reading, the property it exists for.

  enc      drishti's own encoder (0.9.4): each case's stream decoded by ffmpeg
           told to stop at any error, by openh264 and by drishti, each of which
           must give the encoder's reconstruction byte for byte, and read for
           what no decoder complains of: see enc_case.
  rate     its rate control (0.9.7): streams with a target, judged as enc's are
           and then held to it: every QP is the replayed controller's, the bits
           meet the target and the level's limits: see RATE_CASES.
  matrix   its pictures from 2 x 2 samples to 354 x 290 (0.9.7), each size with
           settings of its own, judged as enc's and rate's are: see MATRIX_W.
  bd       its compression (0.9.5): eleven BD-rates against openh264's encoder, of
           real footage and testsrc2, measured here and held to pinned figures: see
           BD_CASES.

  invalid  mutants of the seed streams (tests/h264/seeds/; the same ones every
           run), drishti against ffmpeg told to stop at any error (0.9.3):
           see invalid_case.

EXPECTATIONS (tests/h264/jvt.tsv, and the GEN_CASES table below) are a RATCHET:
  all              every frame of the reference decodes, and no more frames
  prefix N REASON  exactly the reference's first N frames decode, then the decoder
                   refuses the stream for REASON (an h264_refusal_name)
  refuse REASON    the same with N = 0: refused before any picture
  first N          every frame decodes, and the reference's first N are they (a
                   vector whose reference holds more pictures than its stream)
A case that does BETTER than its expectation fails too, so an expectation cannot
go stale. Since 0.9.3 every in-scope case is `all` (or `first N`): the refusals
left are the out-of-scope vectors', each held to its reason.

A CASE THAT DID NOT RUN IS NOT A PASS. A section named wrongly, a run of no
case at all, and a whole section with other than its known number of cases
(CASES) fail. Every case ends MATCHED, REGRESSED or
SKIPPED, and a case that ran but could not be judged (a vector whose bytes are
not the pinned ones, a reference of the wrong size, two reference decoders that
disagree) is REGRESSED. Nothing is scored from an earlier run's files: each case
works in a fresh directory.

EXIT: 0 = every case ran and matched; 1 = a regression or an unjudgeable case;
2 = no regression, but something was skipped (no network for a vector, no
x264 / ffmpeg / openh264, not the standard's text: scripts/h264-spec-text.py).
H264_CONF_ALLOW_SKIP=1 accepts a partial run (exit 0, printed INCOMPLETE).

ENVIRONMENT:
  H264_CONF_ONLY      a regex: run only the cases whose name matches
  H264_CONF_SECTIONS  comma list of trace,fftrace,refs,rewrite,decode,memory,gen,enc,rate,matrix,bd,invalid (default all)
  H264_CONF_JOBS      parallel cases (default: the CPU count)
  H264_CONF_MEMORY    all: the memory section over every in-scope vector
  H264_CONF_VECTORS   where the JVT zips are cached (default build/h264-vectors)
  H264_CONF_KEEP=1    keep the work directories (build/h264-conformance/)
  H264_CONF_JVT_BASE  where the JVT folders are fetched from (the ITU site by default)
"""
import fcntl
import hashlib
import importlib.util
import math
import os
import random
import re
import resource
import shutil
import subprocess
import sys
import zipfile
from fractions import Fraction
import multiprocessing
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
WORK = os.path.join(ROOT, 'build', 'h264-conformance')
VDIR = os.environ.get('H264_CONF_VECTORS', os.path.join(ROOT, 'build', 'h264-vectors'))
PROG = os.path.join(ROOT, 'build', 'drishti-h264-conformance')
ENC_PROG = os.path.join(ROOT, 'build', 'drishti-h264-enc')
MANIFEST = os.path.join(ROOT, 'tests', 'h264', 'jvt.tsv')
JVT_BASE = os.environ.get('H264_CONF_JVT_BASE', 'https://www.itu.int/wftp3/av-arch/jvt-site/draft_conformance')
ONLY = re.compile(os.environ.get('H264_CONF_ONLY', ''))
ALL_SECTIONS = ('trace', 'fftrace', 'refs', 'rewrite', 'decode', 'memory', 'gen', 'enc', 'rate', 'matrix', 'bd', 'invalid')
SECTIONS = set(os.environ.get('H264_CONF_SECTIONS', ','.join(ALL_SECTIONS)).split(','))
JOBS = int(os.environ.get('H264_CONF_JOBS', str(os.cpu_count() or 4)))
KEEP = os.environ.get('H264_CONF_KEEP') == '1'
# the memory section decodes a vector three times: by default only those whose reference holds at most this many bytes
# (up to 150 QCIF or 37 CIF pictures)
MEMORY_YUV = 1 << 62 if os.environ.get('H264_CONF_MEMORY') == 'all' else 5702400
ALLOW_SKIP = os.environ.get('H264_CONF_ALLOW_SKIP') == '1'
# The cases each section has, run whole: a case that quietly stops existing (a vector whose check returns nothing) would
# otherwise leave a run that still says "0 REGRESSED" (the 0.9.3 cut's review). Change a number here with the case.
CASES = {'trace': 109, 'fftrace': 205, 'refs': 129, 'rewrite': 206, 'decode': 206, 'memory': 102 if MEMORY_YUV == 1 << 62 else 50, 'gen': 59, 'enc': 99, 'rate': 26, 'matrix': 96, 'bd': 11,
         'invalid': 15}
TIMEOUT = 900   # seconds per drishti run

# ---------------------------------------------------------------------------
# Header syntax elements, by their names in the spec's syntax tables (7.3.2.1.1,
# 7.3.2.1.1.1, 7.3.2.2, 7.3.3, 7.3.3.1-7.3.3.3, E.1.1, E.1.2). This list is
# written from the SPEC, not from drishti's source: the trace check compares the
# sequence of these elements, so an element drishti failed to read shows as a
# misalignment. The constraint and reserved bits are left out (the traces split
# and name them five different ways); so are the NAL header and trailing bits.
# ---------------------------------------------------------------------------
HEADER_ELEMENTS = set('''
profile_idc constraint_set0_flag constraint_set1_flag constraint_set2_flag level_idc seq_parameter_set_id
chroma_format_idc separate_colour_plane_flag bit_depth_luma_minus8 bit_depth_chroma_minus8
qpprime_y_zero_transform_bypass_flag seq_scaling_matrix_present_flag seq_scaling_list_present_flag delta_scale
log2_max_frame_num_minus4 pic_order_cnt_type log2_max_pic_order_cnt_lsb_minus4 delta_pic_order_always_zero_flag
offset_for_non_ref_pic offset_for_top_to_bottom_field num_ref_frames_in_pic_order_cnt_cycle offset_for_ref_frame
max_num_ref_frames gaps_in_frame_num_value_allowed_flag pic_width_in_mbs_minus1 pic_height_in_map_units_minus1
frame_mbs_only_flag mb_adaptive_frame_field_flag direct_8x8_inference_flag frame_cropping_flag
frame_crop_left_offset frame_crop_right_offset frame_crop_top_offset frame_crop_bottom_offset
vui_parameters_present_flag
aspect_ratio_info_present_flag aspect_ratio_idc sar_width sar_height overscan_info_present_flag
overscan_appropriate_flag video_signal_type_present_flag video_format video_full_range_flag
colour_description_present_flag colour_primaries transfer_characteristics matrix_coefficients
chroma_loc_info_present_flag chroma_sample_loc_type_top_field chroma_sample_loc_type_bottom_field
timing_info_present_flag num_units_in_tick time_scale fixed_frame_rate_flag nal_hrd_parameters_present_flag
vcl_hrd_parameters_present_flag low_delay_hrd_flag pic_struct_present_flag bitstream_restriction_flag
motion_vectors_over_pic_boundaries_flag max_bytes_per_pic_denom max_bits_per_mb_denom
log2_max_mv_length_horizontal log2_max_mv_length_vertical max_num_reorder_frames max_dec_frame_buffering
cpb_cnt_minus1 bit_rate_scale cpb_size_scale bit_rate_value_minus1 cpb_size_value_minus1 cbr_flag
initial_cpb_removal_delay_length_minus1 cpb_removal_delay_length_minus1 dpb_output_delay_length_minus1
time_offset_length
pic_parameter_set_id entropy_coding_mode_flag bottom_field_pic_order_in_frame_present_flag
num_slice_groups_minus1 slice_group_map_type run_length_minus1 top_left bottom_right
slice_group_change_direction_flag slice_group_change_rate_minus1 pic_size_in_map_units_minus1 slice_group_id
num_ref_idx_l0_active_minus1 num_ref_idx_l1_active_minus1 weighted_pred_flag weighted_bipred_idc
pic_init_qp_minus26 pic_init_qs_minus26 chroma_qp_index_offset deblocking_filter_control_present_flag
constrained_intra_pred_flag redundant_pic_cnt_present_flag transform_8x8_mode_flag
pic_scaling_matrix_present_flag pic_scaling_list_present_flag second_chroma_qp_index_offset
first_mb_in_slice slice_type colour_plane_id frame_num field_pic_flag bottom_field_flag idr_pic_id
pic_order_cnt_lsb delta_pic_order_cnt_bottom delta_pic_order_cnt redundant_pic_cnt
direct_spatial_mv_pred_flag num_ref_idx_active_override_flag
ref_pic_list_modification_flag_l0 ref_pic_list_modification_flag_l1 modification_of_pic_nums_idc
abs_diff_pic_num_minus1 long_term_pic_num
luma_log2_weight_denom chroma_log2_weight_denom luma_weight_l0_flag luma_weight_l0 luma_offset_l0
chroma_weight_l0_flag chroma_weight_l0 chroma_offset_l0 luma_weight_l1_flag luma_weight_l1 luma_offset_l1
chroma_weight_l1_flag chroma_weight_l1 chroma_offset_l1
no_output_of_prior_pics_flag long_term_reference_flag adaptive_ref_pic_marking_mode_flag
memory_management_control_operation difference_of_pic_nums_minus1 long_term_frame_idx
max_long_term_frame_idx_plus1
cabac_init_idc slice_qp_delta sp_for_switch_flag slice_qs_delta disable_deblocking_filter_idc
slice_alpha_c0_offset_div2 slice_beta_offset_div2 slice_group_change_cycle
'''.split())

# The names the corpus's traces use where they differ from the spec's (older
# editions of the spec, and each contributor's own spelling).
SYNONYMS = {
    'num_ref_frames': 'max_num_ref_frames',
    'num_of_ref_frames': 'max_num_ref_frames',
    'constrained_set0_flag': 'constraint_set0_flag',
    'constrained_set1_flag': 'constraint_set1_flag',
    'constrained_set2_flag': 'constraint_set2_flag',
    'pic_height_in_mbs_minus1': 'pic_height_in_map_units_minus1',
    'pic_order_present_flag': 'bottom_field_pic_order_in_frame_present_flag',
    'entropy_coding_mode': 'entropy_coding_mode_flag',
    'num_ref_idx_l0_default_active_minus1': 'num_ref_idx_l0_active_minus1',
    'num_ref_idx_l1_default_active_minus1': 'num_ref_idx_l1_active_minus1',
    'num_ref_idx_override_flag': 'num_ref_idx_active_override_flag',
    'ref_pic_list_reordering_flag_l0': 'ref_pic_list_modification_flag_l0',
    'ref_pic_list_reordering_flag_l1': 'ref_pic_list_modification_flag_l1',
    'reordering_of_pic_nums_idc': 'modification_of_pic_nums_idc',
    'adaptive_ref_pic_buffering_flag': 'adaptive_ref_pic_marking_mode_flag',
    'delta_pic_order_cnt[0]': 'delta_pic_order_cnt',
    'delta_pic_order_cnt[1]': 'delta_pic_order_cnt',
    'delta_pic_order_cnt_0': 'delta_pic_order_cnt',
    'delta_pic_order_cnt_1': 'delta_pic_order_cnt',
    'gaps_in_frame_num_allowed_flag': 'gaps_in_frame_num_value_allowed_flag',          # ffmpeg
    'pic_order_count_type': 'pic_order_cnt_type',                                       # JVC
    'weighted_prediction_flag': 'weighted_pred_flag',                                   # JVC
    'adaptive_ref_pic_buffering_mode_flag': 'adaptive_ref_pic_marking_mode_flag',        # VTC
    'num_reorder_frames': 'max_num_reorder_frames',                                     # JM
    'reordering_of_pic_num_idc': 'modification_of_pic_nums_idc',                        # Mcubeworks
    'deblocking_filter_parameters_present_flag': 'deblocking_filter_control_present_flag',  # SVA
    'num_ref_pic_active_fwd_minus1': 'num_ref_idx_l0_active_minus1',                    # SVA
    'num_ref_pic_active_bwd_minus1': 'num_ref_idx_l1_active_minus1',
    'lossless_qpprime_y_zero_flag': 'qpprime_y_zero_transform_bypass_flag',            # older JM
    'max_long_term_pic_idx_plus1': 'max_long_term_frame_idx_plus1',                    # older JM
    'long_term_pic_idx': 'long_term_frame_idx',
    'required_frame_num_update_behaviour_flag': 'gaps_in_frame_num_value_allowed_flag',  # older JM (SVA)
    'reordering_of_pic_nums_idc_l0': 'modification_of_pic_nums_idc',                    # Toshiba
    'reordering_of_pic_nums_idc_l1': 'modification_of_pic_nums_idc',
    'abs_diff_pic_num_minus1_l0': 'abs_diff_pic_num_minus1',
    'abs_diff_pic_num_minus1_l1': 'abs_diff_pic_num_minus1',
    'long_term_pic_num_l0': 'long_term_pic_num',
    'long_term_pic_num_l1': 'long_term_pic_num',
    'entropy_coding_flag': 'entropy_coding_mode_flag',                                  # Sand Video (Broadcom)
    'lossless_qpprime_matrix_present_flag': 'qpprime_y_zero_transform_bypass_flag',
    'qpprime_y_0_transform_bypass_flag': 'qpprime_y_zero_transform_bypass_flag',        # Sony's FRExt JM
    'deblocking_filter_variables_present_flag': 'deblocking_filter_control_present_flag',   # VTC
    'chroma_weight_l0_u': 'chroma_weight_l0', 'chroma_weight_l0_v': 'chroma_weight_l0',   # Toshiba
    'chroma_offset_l0_u': 'chroma_offset_l0', 'chroma_offset_l0_v': 'chroma_offset_l0',
    'chroma_weight_l1_u': 'chroma_weight_l1', 'chroma_weight_l1_v': 'chroma_weight_l1',
    'chroma_offset_l1_u': 'chroma_offset_l1', 'chroma_offset_l1_v': 'chroma_offset_l1',
    # JM labels these two in swapped order (vertical first); the spec reads horizontal first. Both sides compare
    # them under one name, in the order read.
    'log2_max_mv_length_horizontal': 'log2_max_mv_length',
    'log2_max_mv_length_vertical': 'log2_max_mv_length',
}
HEADER_ELEMENTS.add('log2_max_mv_length')
VUI_ELEMENTS = set('''
aspect_ratio_info_present_flag aspect_ratio_idc sar_width sar_height overscan_info_present_flag overscan_appropriate_flag
video_signal_type_present_flag video_format video_full_range_flag colour_description_present_flag colour_primaries
transfer_characteristics matrix_coefficients chroma_loc_info_present_flag chroma_sample_loc_type_top_field
chroma_sample_loc_type_bottom_field timing_info_present_flag num_units_in_tick time_scale fixed_frame_rate_flag
nal_hrd_parameters_present_flag vcl_hrd_parameters_present_flag low_delay_hrd_flag pic_struct_present_flag
bitstream_restriction_flag motion_vectors_over_pic_boundaries_flag max_bytes_per_pic_denom max_bits_per_mb_denom
log2_max_mv_length max_num_reorder_frames max_dec_frame_buffering cpb_cnt_minus1 bit_rate_scale cpb_size_scale
bit_rate_value_minus1 cpb_size_value_minus1 cbr_flag initial_cpb_removal_delay_length_minus1
cpb_removal_delay_length_minus1 dpb_output_delay_length_minus1 time_offset_length
'''.split())

# Descriptors (7.3, E.1): where a trace prints an element's codeword, its value is decoded from the codeword, not
# taken from the trace's own value column (the SVA traces print num_ref_idx_lX_active_minus1 one low).
SE_ELEMENTS = set('''
offset_for_non_ref_pic offset_for_top_to_bottom_field offset_for_ref_frame pic_init_qp_minus26 pic_init_qs_minus26
chroma_qp_index_offset second_chroma_qp_index_offset delta_pic_order_cnt_bottom delta_pic_order_cnt slice_qp_delta
slice_qs_delta slice_alpha_c0_offset_div2 slice_beta_offset_div2 luma_weight_l0 luma_offset_l0 chroma_weight_l0
chroma_offset_l0 luma_weight_l1 luma_offset_l1 chroma_weight_l1 chroma_offset_l1 delta_scale
'''.split())
U_ELEMENTS = set('''
profile_idc constraint_set0_flag constraint_set1_flag constraint_set2_flag level_idc frame_num pic_order_cnt_lsb
aspect_ratio_idc sar_width sar_height video_format colour_primaries transfer_characteristics matrix_coefficients
num_units_in_tick time_scale bit_rate_scale cpb_size_scale initial_cpb_removal_delay_length_minus1
cpb_removal_delay_length_minus1 dpb_output_delay_length_minus1 time_offset_length weighted_bipred_idc
slice_group_id colour_plane_id slice_group_change_cycle
'''.split())


def codeword_value(name, bits):
    """The value of `name` coded as the bit string `bits`, or None."""
    if not bits or set(bits) - {'0', '1'}:
        return None
    if name in U_ELEMENTS or '_flag' in name:   # ref_pic_list_modification_flag_l0 is a flag too
        return int(bits, 2)
    lz = len(bits) - len(bits.lstrip('0'))
    if len(bits) != 2 * lz + 1:
        return None
    k = (1 << lz) - 1 + (int(bits[lz + 1:], 2) if lz else 0)
    if name in SE_ELEMENTS:
        return (k + 1) // 2 if k & 1 else -(k // 2)
    return k

# Vectors ffmpeg cannot read, so the fftrace section has no case for them: vector -> why.
FFTRACE_EXCEPTIONS = {
    'FM2_SVA_C': 'ffmpeg opens no stream from it (flexible macroblock ordering, which ffmpeg does not support); its own '
                 'SVA trace is checked in the trace section',
}

# Element-level errors IN A TRACE, each checked against the stream's own bytes and kept out of that vector's
# comparison: (vector, element) -> why.
TRACE_EXCEPTIONS = {
    ('SVA_NL1_B', 'direct_8x8_inference_flag'):
        "the trace shows direct_8x8_inference_flag 1; the SPS codes 0 (RBSP bit 57 of 42 e0 15 96 53 05 89 88), as "
        "ffmpeg reads it too",
    ('CANL1_TOSHIBA_G', 'constraint_set1_flag'):
        "the trace shows constraint_set1_flag 0 in picture 3's SPS; every SPS NAL of the stream is 27 4d 40 0c ..., "
        "constraint_set1_flag 1",
    ('FRExt_MMCO4_Sony_B', 'memory_management_control_operation'):
        "the trace prints no memory_management_control_operation but runs its codeword into its operand's (0010100100: "
        "operation 4, then max_long_term_frame_idx_plus1 3); the operands compare here, the operations with ffmpeg's "
        "trace (fftrace)",
}

LINE_FORMATS = [
    # JM decoder trace:  @3B  : pic_height_in_map_units_minus1  :   8 : (7)  : [0001001]
    ('jmdec', re.compile(r'^@[0-9A-Fa-f]+\s*:\s*(?P<name>.+?)\s*:\s*(?P<val>-?\d*)\s*:\s*\(')),
    # JM encoder trace, optionally with a decimal position (SVA):
    #   SPS: profile_idc   01000010 ( 66)      @0     SPS: profile_idc  01011000 ( 88)
    # (SVA's position runs into the prefix from six digits on: "@112021SH: ..."; JVC writes some names with spaces:
    # "PPS: weighted prediction flag")
    ('jmenc', re.compile(r'^(?:@\d+\s*)?(?:SPS|PPS|SH|VUI|HRD):\s*(?P<name>[A-Za-z_][\w\[\] ]*?)\s+(?P<bits>[01]*)\s*'
                         r'\(\s*(?P<val>-?\d+)\s*\)')),
    # Toshiba:  PicNum, MbAdrs, Byte, Bit, Value, Name
    ('csv', re.compile(r'^\s*\d+,\s*\d+,\s*\d+,\s*\d+,\s*(?P<val>-?\d+),\s*(?P<name>[A-Za-z_][\w\[\]]*)\s*$')),
    # VTC:  @56   seq_parameter_set_id = 1 ue ( 0)      @32  profile_idc = 01001101 u(8)
    ('vtc', re.compile(r'^@\d+\s+(?P<name>\S+)\s*=\s*(?P<bits>[01]+)\s+(?P<desc>u\(\d+\)|ue\s*\(\s*(?P<ue>-?\d+)\s*\)|se\s*\(\s*(?P<se>-?\d+)\s*\))')),
]


def trace_elements(lines):
    """(name, value) of every header syntax element in a trace, in order."""
    out = []
    in_sei = False   # JM traces SEI payloads too (buffering_period's seq_parameter_set_id): not header elements
    for raw in lines:
        line = raw.rstrip('\r\n')
        if line.startswith('<<< Begin SEI'):
            in_sei = True
            continue
        if in_sei:
            if line.startswith('>>> END SEI') or line.startswith('>>> End SEI') or line.startswith('>>> End Nal'):
                in_sei = False
            continue
        for kind, rx in LINE_FORMATS:
            m = rx.match(line)
            if not m:
                continue
            name = re.sub(r'(\[\w*\])+$', '', m.group('name').strip())   # run_length_minus1[i] -> run_length_minus1
            name = name.replace(' ', '_')
            if kind == 'vtc':
                if m.group('desc').startswith('u('):
                    val = str(int(m.group('bits'), 2))
                else:
                    val = m.group('ue') if m.group('ue') is not None else m.group('se')
            else:
                val = m.group('val')
            name = SYNONYMS.get(name, name)
            if kind == 'jmenc':
                cv = codeword_value(name, m.group('bits'))
                if cv is not None:
                    val = str(cv)
            if name in HEADER_ELEMENTS and val != '':
                out.append((name, int(val)))
            break
    return out


def ff_trace_elements(text):
    """(name, value) of every SPS / PPS / slice header element in ffmpeg's trace_headers output (its CBS parser:
    a third reading of the syntax, independent of drishti and JM). The Extradata block is skipped: the raw H.264
    demuxer repeats the stream's first SPS / PPS there."""
    out = []
    section = None
    in_extradata = False
    nal_type = 0
    for line in text.splitlines():
        m = re.match(r'^\[trace_headers @ [^\]]+\] (.*)$', line)
        if not m:
            continue
        body = m.group(1).strip()
        if body == 'Extradata':
            in_extradata = True
            continue
        if body.startswith('Packet:'):
            in_extradata = False
            continue
        if in_extradata:
            continue
        m2 = re.match(r'^(\d+)\s+(\S+)\s+([01]+)\s+=\s+(-?\d+)$', body)
        if not m2:
            section = body
            continue
        if section not in ('Sequence Parameter Set', 'Picture Parameter Set', 'Slice Header'):
            continue
        if m2.group(2) == 'nal_unit_type':
            nal_type = int(m2.group(4))
        if section == 'Slice Header' and nal_type == 19:
            continue   # an auxiliary coded picture's slice: decoders may ignore them (7.4.1.2.3), drishti does
        name = re.sub(r'(\[\w*\])+$', '', m2.group(2))
        name = SYNONYMS.get(name, name)
        if name in HEADER_ELEMENTS:
            out.append((name, int(m2.group(4))))
    return out


def stream_facts(elements):
    """Facts a generated case exists for, read from a header trace: pictures, slices per picture, the slices' QPs
    (SliceQPY, 7-32), slice types, deblocking settings (an absent element is 0), cropping, profile, entropy coder."""
    f = {'pictures': 0, 'slices_per_pic': 0, 'qp': set(), 'slice_type': set(), 'deblock_idc': set(),
         'alpha': set(), 'beta': set(), 'crop': 0, 'profile': None, 'entropy': set(), 'max_refs': 0,
         'num_ref_active': 0, 'rplm': 0, 'rplm_long': 0, 'mmco': 0, 'long_term': 0, 'cip': 0, 'idrs': 0,
         'nonref': 0, 'weighted': 0, 'direct': set(), 'bref': 0, 'bipred': set(), 't8': set(), 'scaling': 0,
         'lists': set(), 'cqp': set(), 'b_run': 0}

    init_qp = 0
    l0_default = 0
    slices = []
    n_in_pic = 0
    for name, v in elements:
        # the reference facts (0.9.1): max_num_ref_frames, the largest list 0 a slice uses, a list modification,
        # adaptive marking, a long-term reference, constrained_intra_pred_flag
        # an IDR slice codes idr_pic_id, a reference slice dec_ref_pic_marking() (7.3.3): the header elements say both
        if name == 'idr_pic_id' and slices:
            slices[-1]['idr'] = 1
        elif name in ('long_term_reference_flag', 'adaptive_ref_pic_marking_mode_flag') and slices:
            slices[-1]['ref'] = 1
        elif name == 'luma_weight_l0_flag' and v == 1:
            f['weighted'] = 1   # a luma weight coded: explicit weighted prediction with something to weigh
        elif name == 'max_num_ref_frames':
            f['max_refs'] = max(f['max_refs'], v)
        elif name == 'num_ref_idx_l0_default_active_minus1':
            l0_default = v
        elif name == 'num_ref_idx_active_override_flag' and slices:
            slices[-1]['override'] = v
        elif name == 'num_ref_idx_l0_active_minus1' and slices:
            slices[-1]['l0'] = v
        elif name == 'modification_of_pic_nums_idc' and v != 3:
            f['rplm'] = 1
            if v == 2:
                f['rplm_long'] = 1   # a long-term frame moved in a list: one is in it
        elif name == 'memory_management_control_operation' and v != 0:
            f['mmco'] = 1
            if v in (3, 6):
                f['long_term'] = 1
        elif name == 'long_term_reference_flag' and v:
            f['long_term'] = 1
        elif name == 'constrained_intra_pred_flag':
            f['cip'] = max(f['cip'], v)
        elif name == 'direct_spatial_mv_pred_flag':
            f['direct'].add(v)   # (0.9.2 bite 4: B slices, by direct prediction mode)
        elif name == 'weighted_bipred_idc':
            f['bipred'].add(v)
        elif name == 'transform_8x8_mode_flag':
            f['t8'].add(v)
        elif name in ('seq_scaling_matrix_present_flag', 'pic_scaling_matrix_present_flag') and v:
            f['scaling'] = 1
        elif name in ('seq_scaling_list_present_flag', 'pic_scaling_list_present_flag'):
            f['lists'].add(v)   # coded lists, absent ones (Table 7-2's fall-back), or both
        elif name == 'chroma_qp_index_offset':
            f['cqp'].add(v)
        if name == 'slice_type' and slices and v % 5 in (0, 3):
            slices[-1]['p'] = 1
            slices[-1]['l0_default'] = l0_default
        if name == 'slice_type' and slices and v % 5 == 1:
            slices[-1]['b'] = 1
        if name == 'profile_idc':
            f['profile'] = v
        elif name == 'frame_cropping_flag':
            f['crop'] = max(f['crop'], v)
        elif name == 'entropy_coding_mode_flag':
            f['entropy'].add(v)
        elif name == 'pic_init_qp_minus26':
            init_qp = v
        elif name == 'first_mb_in_slice':
            if v == 0:
                f['pictures'] += 1
                n_in_pic = 0
            n_in_pic += 1
            f['slices_per_pic'] = max(f['slices_per_pic'], n_in_pic)
            slices.append({'deblock_idc': 0, 'alpha': 0, 'beta': 0, 'first': 1 if v == 0 else 0})
        elif slices and name == 'slice_type':
            f['slice_type'].add(v)
        elif slices and name == 'slice_qp_delta':
            f['qp'].add(26 + init_qp + v)
        elif slices and name == 'disable_deblocking_filter_idc':
            slices[-1]['deblock_idc'] = v
        elif slices and name == 'slice_alpha_c0_offset_div2':
            slices[-1]['alpha'] = v
        elif slices and name == 'slice_beta_offset_div2':
            slices[-1]['beta'] = v
    run = 0
    for sl in slices:
        if sl.get('first'):
            run = run + 1 if sl.get('b') else 0
            f['b_run'] = max(f['b_run'], run)   # B pictures one after another, in decoding order
            f['idrs'] += sl.get('idr', 0)
            f['nonref'] += 1 - sl.get('ref', 0)
            if sl.get('b') and sl.get('ref'):
                f['bref'] += 1   # a B picture kept for reference (a co-located picture with two lists' motion)
        if sl.get('p'):
            n = (sl['l0'] if sl.get('override') else sl['l0_default']) + 1
            f['num_ref_active'] = max(f['num_ref_active'], n)
        f['deblock_idc'].add(sl['deblock_idc'])
        f['alpha'].add(sl['alpha'])
        f['beta'].add(sl['beta'])
    return f


# Slice-data elements (0.9.0 bite 2) compared against JM's DECODER traces, which print each with its position:
# the macroblock layer's syntax elements, and three values JM prints that are derived (most_probable_mode and
# intra4x4_pred_mode per 4x4 block, without a position; coeff_level, each level's value at its level_prefix).
MB_ELEMENTS = set('''
mb_type prev_intra4x4_pred_mode_flag
rem_intra4x4_pred_mode intra_chroma_pred_mode coded_block_pattern mb_qp_delta coeff_token trailing_ones_sign_flag
coeff_level total_zeros run_before most_probable_mode intra4x4_pred_mode mb_skip_run sub_mb_type ref_idx mvd
mb_skip_flag end_of_slice_flag coded_block_flag significant_coeff_flag last_significant_coeff_flag
coeff_abs_level_minus1 coeff_sign_flag intra_16x16_decision pcm_sample
transform_size_8x8_flag prev_intra8x8_pred_mode_flag rem_intra8x8_pred_mode intra8x8_pred_mode
'''.split())
# Under CABAC (0.9.2) JM's trace prints a bin string, not a codeword, for coded_block_pattern (compared by value:
# CodedBlockPatternLuma + 16 * CodedBlockPatternChroma), "+++ end_of_slice_flag of MB n" for end_of_slice_flag, and
# no most_probable_mode / intra4x4_pred_mode lines. Each element's position is the engine's bitstream pointer,
# which reads one bit at a time in JM as in 9.3.3.2.2. JM builds differ: newer ones print an Intra mb_type's bin 0
# as "intra_16x16_decision" and mb_type at the position after it, older ones mb_type at bin 0's position; drishti
# traces the newer form, and for a trace of the older the comparison moves its mb_type back (ours_mb_units). An
# I_PCM macroblock's samples compare under one name (JM builds print pcm_sample_luma / _chroma or
# pcm_coding_pixel), its alignment bits on neither side (one line or one a bit; the samples' positions pin them).
# And in a CABAC P (or B) slice some JM builds print no mb_type for an Intra macroblock: its next element
# (prev_intra4x4_pred_mode_flag, intra_chroma_pred_mode; for I_PCM its alignment line when it has alignment bits,
# else its first sample) takes mb_type's position, its own value (0.9.2 bite 2: CABA2_Sony_E, 531 times). jm_hides_p_intra_type tells that style by an mb_skip_flag of 0 followed
# directly by such an element; for it, ours_mb_units folds drishti's trace the same way.
P_INTRA_FIRST = {'prev_intra4x4_pred_mode_flag', 'intra_chroma_pred_mode', 'pcm_sample', 'transform_size_8x8_flag'}
PCM_SAMPLE_NAMES = {'pcm_sample_luma', 'pcm_sample_chroma', 'pcm_coding_pixel'}
PCM_ALIGN_NAMES = {'pcm_alignment_zero_bit', 'pcm_alignment_bits'}
UNPOSITIONED = {'most_probable_mode', 'intra4x4_pred_mode', 'intra8x8_pred_mode'}
# Table 9-4(a), the Intra_4x4 / Intra_8x8 column (codeNum 0..47), as scripts/refs/h264_cavlc_ref.py reads it from
# the spec. JM builds differ in what they print for coded_block_pattern (some the mapped value, older ones the
# codeNum), so both sides compare its codeNum: JM's decoded from the codeword it prints, drishti's mapped back.
CBP_INTRA = [47, 31, 15, 0, 23, 27, 29, 30, 7, 11, 13, 14, 39, 43, 45, 46, 16, 3, 5, 10, 12, 19, 21, 26, 28, 35, 37,
             42, 44, 1, 2, 4, 8, 17, 18, 20, 24, 6, 9, 22, 25, 32, 33, 34, 36, 40, 38, 41]
CBP_INTRA_CODE = {v: k for k, v in enumerate(CBP_INTRA)}
# Table 9-4(a)'s Inter column, read the same way: an Inter macroblock's coded_block_pattern (P slices, 0.9.1)
CBP_INTER = [0, 16, 1, 2, 4, 8, 32, 3, 5, 10, 12, 15, 47, 7, 11, 13, 14, 6, 9, 31, 35, 37, 42, 44, 33, 34, 36, 40, 39,
             43, 45, 46, 17, 18, 20, 24, 19, 21, 26, 28, 23, 27, 29, 30, 22, 25, 38, 41]
CBP_INTER_CODE = {v: k for k, v in enumerate(CBP_INTER)}


def ue_of(bits):
    """The ue(v) codeword's codeNum, or None when `bits` is not one (a CABAC trace's bin string)."""
    lz = len(bits) - len(bits.lstrip('0'))
    if not bits or len(bits) != 2 * lz + 1:
        return None
    return (1 << lz) - 1 + (int(bits[lz + 1:], 2) if lz else 0)


def jmdec_mb_units(lines):
    """Per NAL unit of a JM decoder trace, its slice-data elements as (position or None, name, value)."""
    # JM prints a block's FIRST non-trailing-one level, when the block has fewer than three trailing ones, as read
    # by its VLC function — BEFORE 9.2.2 step 7 (levelCode + 2), which JM's decoder applies afterwards as one
    # step away from zero (ldecod's `level += (level > 0) ? 1 : -1`). That printed value is turned into the
    # level 9.2.2 gives (levelVal), which is what drishti traces.
    # Sony's FRExt JM (0.9.3) prints no "initialize" line: a CABAC slice is known there by its PPS's
    # entropy_coding_mode_flag. Its positions are its own engine's (the 9 bits of codIOffset not counted, and each
    # renormalisation put off to the next bin), so its manifest line says `nopos`: names and values alone compare.
    units = []
    cur = None
    adjust_next = False
    ecm = 0
    cabac = False
    for raw in lines:
        if raw.startswith('+'):
            continue   # (that build's engine log, a line a bin)
        line = raw.rstrip('\r\n')
        if line.startswith('<<< Begin Nal Unit'):
            cur = []
            units.append(cur)
            cabac = False
            continue
        if cur is None:
            continue
        # (a bit string past 32 is cut short: "[0111...]")
        m = re.match(r'^@([0-9A-Fa-f]+)\s*:\s*(.+?)\s*:\s*(-?\d*)\s*:\s*\(\s*\d+\s*\)\s*:\s*\[([01]*)(?:\.\.\.)?\]', line)
        if m:
            name = m.group(2).strip()
            val = m.group(3)
            if name == 'entropy_coding_mode_flag':
                ecm = int(val)
            if name in ('mb_type', 'mb_skip_flag') and ecm == 1:
                cabac = True
            pos = int(m.group(1), 16)
            t = re.match(r'coeff_token \(total_coeff =\s*(\d+) / t1s =\s*(\d+)\)', name)
            if name == 'initialize':
                cabac = True   # the arithmetic decoding engine's start (9.3.1.2): a CABAC slice
            if name.startswith('+++ end_of_slice_flag'):
                name = 'end_of_slice_flag'
            if name in PCM_SAMPLE_NAMES:
                name = 'pcm_sample'
            if name in PCM_ALIGN_NAMES:
                continue
            if name == 'mb_transform_size_8x8_flag':
                name = 'transform_size_8x8_flag'
            if name == 'coded_block_pattern' and cabac:
                cur.append((pos, 'coded_block_pattern', int(val)))
            elif name == 'coded_block_pattern':
                cur.append((pos, 'coded_block_pattern_codenum', ue_of(m.group(4))))
            elif t:
                cur.append((pos, 'coeff_token', int(t.group(1)) * 4 + int(t.group(2))))
                adjust_next = int(t.group(2)) < 3
            elif name == 'trailing_ones_sign' and m.group(4) in ('0', '1'):
                # JM builds print the sign (+1 / -1) or the flag (0 / 1): the codeword bit is the flag either way
                cur.append((pos, 'trailing_ones_sign_flag', int(m.group(4))))
            elif name == 'coeff_level' and val != '':
                v = int(val)
                if adjust_next:
                    v = v + (1 if v > 0 else -1)
                    adjust_next = False
                cur.append((pos, name, v))
            elif name in MB_ELEMENTS and val != '':
                cur.append((pos, name, int(val)))
            continue
        m = re.match(r'^\s*most_probable_mode (\d+) / intra(\d)x\d_pred_mode : (\d+)', line)
        if m:
            cur.append((None, 'most_probable_mode', int(m.group(1))))
            cur.append((None, 'intra%sx%s_pred_mode' % (m.group(2), m.group(2)), int(m.group(3))))
    return units


def jm_hides_p_intra_type(jmu):
    """True for a JM trace that prints no mb_type for an Intra macroblock of a CABAC P / B slice (P_INTRA_FIRST)."""
    for unit in jmu:
        for a, b in zip(unit, unit[1:]):
            if a[1] == 'mb_skip_flag' and a[2] == 0 and b[1] in P_INTRA_FIRST:
                return True
    return False


def ours_mb_units(path, i16_decision=True, p_intra_hidden=False, cbf8x8=True):
    """iter_mb_units as a list."""
    return list(iter_mb_units(path, i16_decision, p_intra_hidden, cbf8x8))


def iter_mb_units(path, i16_decision=True, p_intra_hidden=False, cbf8x8=True):
    """Per NAL unit of drishti's trace: whether its slice data was parsed, and its slice-data elements. Without
    `i16_decision` (a JM build whose trace prints none), each intra_16x16_decision is dropped and the mb_type after it
    takes its position. With `p_intra_hidden`, an Intra mb_type of a CABAC P slice (5 and up, Table 7-13) is dropped
    and the next element takes its position. An 8x8 block codes no coded_block_flag under CABAC ("# cbf8x8"); JM
    prints the inferred 1 at the position of the block's first element, so `cbf8x8` adds it."""
    cur = None
    infer = False     # an 8x8 block begins: its inferred coded_block_flag goes before the next element
    p_slice = False   # the unit's slice_type is a P one (slice_type % 5 == 0, Table 7-6)
    b_slice = False   # a B one (slice_type % 5 == 1)
    cabac = False     # the unit's slice data is CABAC ("# cabac")
    mb_type = 0
    pos0 = None       # an intra_16x16_decision's position, for the mb_type after it
    hidden = None     # a hidden Intra mb_type's position, for the element after it
    with open(path) as f:
        for line in f:
            if line.startswith('# nal'):
                if cur is not None:
                    yield cur
                cur = [False, []]
                p_slice = False
                b_slice = False
                cabac = False
                continue
            if line.startswith('# cabac'):
                cabac = True
                continue
            if line.startswith('# data'):
                cur[0] = True
                continue
            if line.startswith('# cbf8x8'):
                infer = cbf8x8
                continue
            if line.startswith('#'):
                continue
            p = line.split()
            if infer:
                cur[1].append((int(p[0]), 'coded_block_flag', 1))
                infer = False
            if p[1] in PCM_SAMPLE_NAMES:
                p[1] = 'pcm_sample'
            if p[1] in PCM_ALIGN_NAMES:
                # (an I_PCM's alignment bits, when there are any, are what takes a hidden mb_type's position in JM's
                # trace: the samples keep their own; CAPM3_Sony_D)
                hidden = None
                continue
            if p[1] == 'intra_16x16_decision' and not i16_decision:
                pos0 = int(p[0])
                continue
            if p[1] == 'mb_type' and not i16_decision and pos0 is not None:
                p[0] = str(pos0)
                pos0 = None
            if p_intra_hidden and cabac and p[1] == 'mb_type' and (
                    (p_slice and int(p[2]) >= 5) or (b_slice and int(p[2]) >= 23)):
                hidden = int(p[0])
                continue
            if hidden is not None and p[1] in P_INTRA_FIRST:
                p[0] = str(hidden)
                hidden = None
            if p[1] == 'slice_type':
                p_slice = int(p[2]) % 5 == 0
                b_slice = int(p[2]) % 5 == 1
            if p[1] == 'mb_type':
                mb_type = int(p[2])
            if p[1] == 'coded_block_pattern' and cabac:
                cur[1].append((int(p[0]), 'coded_block_pattern', int(p[2])))
            elif cabac and p[1] in UNPOSITIONED:
                continue   # JM prints no derived Intra4x4PredMode lines for a CABAC slice
            elif p[1] == 'coded_block_pattern':
                # Table 9-4's Inter column for a P slice's mb_type 0..4 (Table 7-13), else the Intra one
                code = CBP_INTER_CODE if (p_slice and mb_type < 5) or (b_slice and mb_type < 23) else CBP_INTRA_CODE
                cur[1].append((int(p[0]), 'coded_block_pattern_codenum', code[int(p[2])]))
            elif p[1] in MB_ELEMENTS:
                cur[1].append((None if p[1] in UNPOSITIONED else int(p[0]), p[1], int(p[2])))
    if cur is not None:
        yield cur


# Two contributors' own trace formats in the FRExt folder (0.9.3), each printing every slice-data element's value.
# "SAND VIDEO" (Broadcom): `name : value : length` (a codeword's value, then for CAVLC the derived value on a line of
# its own), no positions and no end_of_slice_flag. Panasonic: `@position  name: value  [ bits ]`, the position
# counting the whole file. What they get wrong, each checked against the streams: SAND VIDEO prints a CABAC
# intra_chroma_pred_mode only when it is 0 (brcm_freh3: 8,090 lines, every one 0), so a nonzero one is dropped from
# drishti's side (its bins are still held: every element after it must line up), and ref_idx's te(v) codeword as it
# stands, a range of 1 coding ref_idx as one INVERTED bit (9.1.2; freh1_b: every ref_idx line has length 1);
# Panasonic's traces end in one NAL unit more than their streams hold (21 and 25 start codes), empty. Each generator yields, per NAL unit, its header elements and its slice-data elements, both
# as ( name, value ), so a trace of hundreds of megabytes is compared without being held.
SAND_NAMES = {
    'VLC Coded Block Pattern': 'coded_block_pattern_codenum', 'level value': 'coeff_level',
    'total_zero value': 'total_zeros', 'run_before value': 'run_before', 'mvd_l0': 'mvd', 'mvd_l1': 'mvd',
    'ref_idx_l0': 'ref_idx', 'ref_idx_l1': 'ref_idx',
}
SAND_CODEWORDS = {'coeff_token', 'total_zeros', 'run_before', 'level_prefix', 'level_suffix'}
PANA_NAMES = {
    'mb type': 'mb_type', 'cbp': 'coded_block_pattern_codenum', 'Total zeros': 'total_zeros',
    'run before': 'run_before', 'Intra Chroma Pred': 'intra_chroma_pred_mode', 'Sub Mb Type': 'sub_mb_type',
    'MB skip flag': 'mb_skip_flag', 'coeff_abs_val_minus1': 'coeff_abs_level_minus1', 'Ref Idx L0': 'ref_idx',
    'Ref Idx L1': 'ref_idx', 'ref_idx_L0': 'ref_idx', 'ref_idx_L1': 'ref_idx', 'ref_idx_l0': 'ref_idx',
    'ref_idx_l1': 'ref_idx', 'trailing_ones_sign': 'trailing_ones_sign_flag',
    'SPS profile': 'profile_idc', 'SPS level': 'level_idc', 'SPS Seq Param Set Id': 'seq_parameter_set_id',
    'PPS Seq Param Set Id': 'seq_parameter_set_id', 'PPS Pic Param Set Id': 'pic_parameter_set_id',
    'PPS slice_init_qp_minus26': 'pic_init_qp_minus26', 'PPS slice_init_qp_s_minus26': 'pic_init_qs_minus26',
    'PPS deblocking_flr_para_present_flag': 'deblocking_filter_control_present_flag',
    'lossless_qp0_flag': 'qpprime_y_zero_transform_bypass_flag',
}


def sand_units(lines):
    """A SAND VIDEO trace's NAL units: ( header elements, slice-data elements )."""
    cur = None
    for raw in lines:
        if ':' not in raw:
            if raw.startswith('<<< Begin NAL Unit'):
                if cur is not None:
                    yield cur
                cur = ([], [])
            continue
        if cur is None:
            continue
        if raw.startswith('VLC tab'):
            m = re.match(r'VLC tab: \d+, TC: (\d+), T1: (\d+)', raw)
            cur[1].append(('coeff_token', int(m.group(1)) * 4 + int(m.group(2))))
            continue
        parts = [x.strip() for x in raw.split(':')]
        name = parts[0]
        if name in SAND_CODEWORDS:
            continue
        val = next((x for x in parts[1:] if x), '')
        if not re.fullmatch(r'-?\d+', val):
            continue
        name = SAND_NAMES.get(name, name)
        if name == 'ref_idx' and parts[2] == '1':
            cur[1].append((name, 1 - int(val)))   # te(v), range 1: the bit printed, inverted (9.1.2)
            continue
        if name in MB_ELEMENTS or name == 'coded_block_pattern_codenum':
            cur[1].append((name, int(val)))
            continue
        name = SYNONYMS.get(name, name)
        if name in HEADER_ELEMENTS:
            cur[0].append((name, int(val)))
    if cur is not None:
        yield cur


def pana_units(lines):
    """A Panasonic trace's NAL units: ( header elements, slice-data elements )."""
    cur = None
    for raw in lines:
        if raw.startswith('**** *** Decoding NAL unit'):
            if cur is not None:
                yield cur
            cur = ([], [])
            continue
        if cur is None or not raw.startswith('@'):
            continue
        line = re.sub(r'^@\d+\s*', '', raw.rstrip('\r\n'))
        line = re.sub(r'\s*\[[01 .]*\]?\s*$', '', line)   # the bits (cut short in a long line)
        m = re.match(r'(?:VLC\d\s+NumCoeff=\s*(\d+)\s+T1s=\s*(\d+)|CHR_DC: total coeff:\s*(\d+) t1s:\s*(\d+))$', line)
        if m:
            tc, t1 = (m.group(1), m.group(2)) if m.group(1) is not None else (m.group(3), m.group(4))
            cur[1].append(('coeff_token', int(tc) * 4 + int(t1)))
            continue
        m = re.match(r'LEVVLC\d\s+Level\s*:\s*(-?\d+)$', line)
        if m:
            cur[1].append(('coeff_level', int(m.group(1))))
            continue
        m = re.match(r'(.+?)\s*:\s*(-?\d+)$', line)
        if not m:
            continue
        name = re.sub(r'(\[\d+\])+$', '', m.group(1))
        val = int(m.group(2))
        if re.match(r'mvd(_l[01] \([01]\))?$', name):
            name = 'mvd'
        name = PANA_NAMES.get(name, name)
        name = re.sub(r'^(SPS|PPS|SH) ', '', name)
        if name in MB_ELEMENTS or name == 'coded_block_pattern_codenum':
            cur[1].append((name, val))
            continue
        name = SYNONYMS.get(name, name)
        if name in HEADER_ELEMENTS:
            cur[0].append((name, val))
    if cur is not None:
        yield cur


FOREIGN = {'sand': sand_units, 'pana': pana_units}


def foreign_trace_case(v, z, member, kind, trace_path):
    """The trace section for a trace in one of FOREIGN's formats: the header elements of the whole stream and every
    slice-data element of every slice drishti parses, names and values. ( verdict, detail )."""
    ours_h = ours_elements(trace_path)
    h = 0
    n_el = 0
    n_sl = 0
    n_8x8 = 0
    ours = iter_mb_units(trace_path, False, False, False)
    with z.open(member) as f:
        k = -1
        for k, (head, theirs) in enumerate(FOREIGN[kind](l.decode('latin-1') for l in f)):
            if ours_h[h:h + len(head)] != head:
                q = next((i for i, (a, b) in enumerate(zip(ours_h[h:], head)) if a != b), len(ours_h) - h)
                return 'REGRESSED', 'NAL %d header element %d: drishti %s, trace %s' % (
                    k, q, ours_h[h + q:h + q + 1], head[q:q + 1])
            h += len(head)
            unit = next(ours, None)
            if unit is None and not head and not theirs:
                continue   # (an empty unit past the stream's end: Panasonic's)
            if unit is None:
                return 'REGRESSED', 'drishti traced %d NAL units, the trace more' % k
            if not unit[0]:
                continue
            n_sl += 1
            mine = [(name, val) for _, name, val in unit[1] if name not in UNPOSITIONED]
            if kind == 'sand':
                # (this format prints no end_of_slice_flag, and no nonzero intra_chroma_pred_mode under CABAC)
                cabac = any(e[0] == 'end_of_slice_flag' for e in mine)
                mine = [e for e in mine if e[0] != 'end_of_slice_flag' and
                        not (cabac and e[0] == 'intra_chroma_pred_mode' and e[1] != 0)]
            if mine != theirs:
                q = next((i for i, (a, b) in enumerate(zip(mine, theirs)) if a != b), min(len(mine), len(theirs)))
                return 'REGRESSED', 'NAL %d slice-data element %d: drishti %s, trace %s (after %s)' % (
                    k, q, mine[q:q + 1], theirs[q:q + 1], mine[max(q - 4, 0):q])
            n_el += len(mine)
            n_8x8 += sum(1 for name, val in mine if name == 'transform_size_8x8_flag' and val == 1)
    if next(ours, None) is not None:
        return 'REGRESSED', 'the trace has %d NAL units, drishti more' % (k + 1)
    if h != len(ours_h) or h == 0:
        return 'REGRESSED', 'the trace has %d header elements, drishti %d' % (h, len(ours_h))
    return 'MATCHED', '%d header elements, %d slice-data elements in %d slices, %d macroblocks with ' \
        'transform_size_8x8_flag 1' % (h, n_el, n_sl, n_8x8)


def unparsed(v, path):
    """Why drishti's trace of an in-scope vector is no evidence: a slice whose data it did not parse ("# no-data"), or no
    slice at all; or None. (The comparisons skip a slice without data, as an out-of-scope stream's must be.)"""
    if not v.in_scope:
        return None
    with open(path) as f:
        marks = [line.split()[1] for line in f if line.startswith(('# data', '# no-data'))]
    if not marks or 'no-data' in marks:
        return '%d of %d slices of an in-scope stream were not parsed' % (marks.count('no-data'), len(marks))
    return None


def ours_elements(path):
    out = []
    with open(path) as f:
        for line in f:
            if line.startswith('#'):
                continue
            p = line.split()
            name = SYNONYMS.get(p[1], p[1])
            if name in HEADER_ELEMENTS:
                out.append((name, int(p[2])))
    return out


# ---------------------------------------------------------------------------
# The manifest: one JVT vector per line (tests/h264/jvt.tsv).
# ---------------------------------------------------------------------------
class Vector:
    def __init__(self, fields):
        (self.name, self.folder, self.sha256, self.stream, self.yuv, self.trace, self.w, self.h,
         self.expect) = fields[:9]
        self.scope = fields[9] if len(fields) > 9 else 'in'   # documentation: what the final expectation is
        self.in_scope = self.scope.split()[0] == 'in'         # ("in", or "in (a note)"; not "interlaced")
        # "zip:variant" names one of several streams in a zip (alphaconformanceG holds three)
        self.w = int(self.w)
        self.h = int(self.h)
        self.zip = self.name.split(':')[0] + '.zip'


# ---------------------------------------------------------------------------
# The refs section (0.9.1): reference picture marking (8.2.5) and P-slice list 0 (8.2.4) on every progressive vector.
# drishti's driver traces its own ("# refs" after each picture's marking and each "non-existing" frame, "# list0" for
# each P slice); scripts/refs/h264_refs_ref.py, a spec-literal port, computes the same from the header elements the
# trace and fftrace sections hold to JM and ffmpeg; and ffmpeg's decoder states its marking (-debug mmco). drishti's
# events must equal the port's one for one, the "non-existing" frames' states included; the port's state after each
# picture's marking must be ffmpeg's (repeats dropped) — but across a gap in frame_num ffmpeg infers at most
# max_num_ref_frames frames (h264_slice.c: the same references at the end, other frames between), so in a stream
# with gaps the port's states must appear in ffmpeg's sequence, in order.
# ---------------------------------------------------------------------------
REFS_PORT = os.path.join(ROOT, 'scripts', 'refs', 'h264_refs_ref.py')
# vectors ffmpeg cannot decode: their marking is held to the port alone. name -> why
REFS_FF_EXCEPTIONS = {
    'FM1_BT_B': 'ffmpeg does not implement flexible macroblock ordering ("FMO is not implemented" on 22 slices) and '
                'decodes no picture whole',
}


def refs_state(shorts, longs):
    return ('refs', tuple(sorted(shorts)), tuple(sorted(longs)))


def ours_ref_events(path):
    """drishti's reference events from its trace: refs / list0 / off / error."""
    ev = []
    with open(path) as f:
        for line in f:
            if not line.startswith(('# refs', '# list0', '# list1', '# gaprefs')):
                continue
            w = line.split()
            if w[1] == 'refs-off':
                ev.append(('off',))
            elif w[1] == 'refs-error':
                ev.append(('error', w[2] if len(w) > 2 else '?'))
            elif w[1] in ('refs', 'gaprefs'):
                ev.append((w[1],) + refs_state([int(x[1:]) for x in w[2:] if x[0] == 's'],
                                               [tuple(int(y) for y in x[1:].split(':')) for x in w[2:]
                                                if x[0] == 'l'])[1:])
            else:
                ev.append((w[1], tuple(w[2:])))
    return ev


def port_ref_events(path):
    """The port's events for the same trace."""
    r = subprocess.run([sys.executable, '-I', REFS_PORT, path], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError('the refs port failed: ' + r.stderr[-300:])
    ev = []
    for line in r.stdout.splitlines():
        w = line.split()
        if w[0] in ('refs', 'gaprefs'):
            a, b = line[len(w[0]) + 1:].split('|')
            ev.append((w[0],) + refs_state([int(x) for x in a.split()],
                                           [tuple(int(y) for y in x.split(':')) for x in b.split()])[1:])
        elif w[0] in ('list0', 'list1'):
            ev.append((w[0], tuple(w[1:])))
        elif w[0] == 'off':
            ev.append(('off',))
        else:
            ev.append(('error', line[6:]))
    return ev


def ff_mmco_states(stream_path):
    """ffmpeg's reference states (its short- and long-term lists, -debug mmco) through its decode of the stream, one
    thread. The stream-info probe decodes the first pictures before the decoder thread starts, in a context of its
    own whose address the decode's may reuse (CABAST3_Sony_E's first reading under load once merged the two): only
    the lines after the decoder thread's "Starting thread..." count."""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-threads', '1', '-debug', 'mmco', '-i', stream_path, '-f', 'null',
                        '-'], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
    lines = r.stderr.splitlines()
    start = [k for k, line in enumerate(lines) if re.search(r'\[dec:h264 @ 0x[0-9a-f]+\] Starting thread', line)]
    if not start:
        raise RuntimeError('cannot judge: ffmpeg printed no decoder thread start')
    states = []
    cur = None
    mode = 0
    for line in lines[start[0] + 1:]:
        m = re.match(r'^\[h264 @ (0x[0-9a-f]+)\] ', line)
        if not m:
            continue
        line = line[m.end():]
        if line.startswith('short term list:'):
            cur = [[], []]
            mode = 0
            continue
        if line.startswith('long term list:'):
            mode = 1
            continue
        e = re.match(r'^(\d+) fn:(\d+) poc:(-?\d+)', line)
        if e and cur is not None:
            if mode == 0:
                cur[0].append(int(e.group(2)))
            else:
                cur[1].append((int(e.group(1)), int(e.group(2))))
            continue
        if cur is not None and mode == 1:
            states.append(refs_state(cur[0], cur[1]))
            cur = None
    if cur is not None:
        states.append(refs_state(cur[0], cur[1]))
    return states


def group_gaps(events):
    """The events with each run of "gaprefs" (one gap's inferred frames) as one ('gap', [ states ])."""
    out = []
    for e in events:
        if e[0] == 'gaprefs':
            if out and out[-1][0] == 'gap':
                out[-1][1].append(e)
            else:
                out.append(('gap', [e]))
        else:
            out.append(e)
    return out


def state_changes(events):
    """The marking states in order, each repeat of the one before dropped, the empty one dropped."""
    out = []
    for e in events:
        if e[0] != 'refs' or (not e[1] and not e[2]):
            continue
        if not out or out[-1] != e:
            out.append(e)
    return out


def refs_case(v, wd, stream):
    """The refs section's verdict on one vector."""
    r, err = run_drishti(wd, stream, True)
    if r is None:
        return ('refs', v.name, 'REGRESSED', err)
    if r.returncode != 0:
        return ('refs', v.name, 'REGRESSED', 'trace run exit %d: %s' % (
            r.returncode, r.stdout.strip().splitlines()[-1:] if r.stdout else ''))
    trace = os.path.join(wd, 'build', 'h264-trace.txt')
    # (the port derives its events from the headers in this same trace: an empty one would leave both with nothing)
    why = 'drishti traced no header element' if not ours_elements(trace) else unparsed(v, trace)
    if why:
        return ('refs', v.name, 'REGRESSED', why)
    ours = ours_ref_events(trace)
    port = port_ref_events(trace)
    if not port or port[0] == ('off',):
        # fields from the first slice on (the port's own reading of the headers): past the 0.9.x scope, no frame to
        # judge. drishti must agree: a trace that says nothing where the port judges frames is a regression (the
        # 0.9.1 cut's review: with the trace lines gone, every case vanished and the section still passed)
        if ours and ours[0] != ('off',):
            return ('refs', v.name, 'REGRESSED', 'drishti traces %d events where the port judges none' % len(ours))
        return None
    if not ours:
        return ('refs', v.name, 'REGRESSED', 'drishti traced no reference event; the port %d' % len(port))
    # drishti infers only the last Max( max_num_ref_frames, 1 ) frames of a gap (src/h264_dpb.cyr h264_dpb_gaps), the
    # port every frame 7-26 names: the states BETWEEN differ (drishti's first frames still meet the references before
    # the gap, which the whole gap slides out earlier), the state after the gap's last frame must not; each of
    # drishti's gap blocks no longer than the port's. Every other event (each picture's marking state, each list) one
    # for one
    go, gp = group_gaps(ours), group_gaps(port)
    for k, (a, b) in enumerate(zip(go, gp)):
        if a[0] == 'gap' and b[0] == 'gap':
            if not a[1] or len(a[1]) > len(b[1]) or a[1][-1] != b[1][-1]:
                return ('refs', v.name, 'REGRESSED', 'gap block %d: drishti ends %s (%d frames), the port %s (%d)' % (
                    k, a[1][-1:], len(a[1]), b[1][-1], len(b[1])))
        elif a != b:
            return ('refs', v.name, 'REGRESSED', 'event %d: drishti %s, the port %s' % (k, a, b))
    if len(go) != len(gp):
        return ('refs', v.name, 'REGRESSED', 'drishti %d events, the port %d' % (len(go), len(gp)))
    bad = [e for e in ours if e[0] == 'error']
    if bad:
        return ('refs', v.name, 'REGRESSED', 'a conformance stream refused: %s' % (bad[0],))
    detail = '%d marking states, %d lists' % (sum(1 for e in ours if e[0] in ('refs', 'gaprefs')),
                                              sum(1 for e in ours if e[0] in ('list0', 'list1')))
    why = FFTRACE_EXCEPTIONS.get(v.name) or REFS_FF_EXCEPTIONS.get(v.name)
    if why:
        return ('refs', v.name, 'MATCHED', detail + ' (no ffmpeg reading: ' + why + ')')
    if shutil.which('ffmpeg') is None:
        # (here, not at the start: what differs from the port is a regression, ffmpeg or none)
        return ('refs', v.name, 'SKIPPED', 'no ffmpeg (the port agrees: %s)' % detail)
    sp = os.path.join(wd, 'build', 'h264-input.264')
    mine = state_changes(port)
    verdict = refs_against_ffmpeg(v, port, ours, mine, state_changes(ff_mmco_states(sp)))
    if verdict[2] == 'MATCHED':
        return verdict
    # one more reading: under the gate's parallel load ffmpeg's states for the two Sony streams that mix I, P and B
    # slices in a picture (CABAST3_Sony_E, CABASTBR3_Sony_B) now and then come out with long-term frames neither
    # stream marks (its readme: no long-term references, no MMCO), never in isolation, with or without the decoder-
    # thread split. A port fault differs in every reading; a reading that differs from the one before is ffmpeg's,
    # so only a second reading that matches passes (said so)
    second = refs_against_ffmpeg(v, port, ours, mine, state_changes(ff_mmco_states(sp)))
    if second[2] == 'MATCHED':
        return second[:3] + (second[3] + '; the first ffmpeg reading differed: ' + verdict[3],)
    return verdict


def refs_against_ffmpeg(v, port, ours, mine, ff):
    """The port's marking states against one ffmpeg reading of them."""
    detail = '%d marking states, %d lists' % (sum(1 for e in ours if e[0] in ('refs', 'gaprefs')),
                                              sum(1 for e in ours if e[0] in ('list0', 'list1')))
    gaps = sum(1 for e in port if e[0] == 'gaprefs')
    if gaps:
        # the port's states in ffmpeg's sequence, in order (ffmpeg's own between them: its frames for the gaps)
        j = 0
        for k, a in enumerate(mine):
            while j < len(ff) and ff[j] != a:
                j += 1
            if j == len(ff):
                return ('refs', v.name, 'REGRESSED', 'marking state %d %s: not in ffmpeg\'s states after the last '
                        'matched' % (k, a[1:]))
            j += 1
        return ('refs', v.name, 'MATCHED', detail + ', %d states in ffmpeg\'s order (%d "non-existing" frames)' % (
            len(mine), gaps))
    if ours[-1] == ('off',):
        ff = ff[:len(mine)]   # fields after a progressive start: judged as far as the frames go
    for k, (a, b) in enumerate(zip(mine, ff)):
        if a != b:
            return ('refs', v.name, 'REGRESSED', 'marking state %d: the port %s, ffmpeg %s' % (k, a[1:], b[1:]))
    if len(mine) != len(ff):
        return ('refs', v.name, 'REGRESSED', 'the port %d marking states, ffmpeg %d' % (len(mine), len(ff)))
    return ('refs', v.name, 'MATCHED', detail + ', %d states as ffmpeg' % len(ff))


# ---------------------------------------------------------------------------
# The rewrite section (0.9.4): the writers of the encode lane (src/h264_hdrw.cyr, src/h264_mbw.cyr,
# src/h264_cavlc.cyr) against streams other encoders wrote. The driver's REWRITE mode parses each SPS, PPS and slice
# header, writes the record back and compares the bits with the stream's; then the same for each macroblock of every
# CAVLC I and P (0.9.5) slice drishti parses. Two things may differ, each where it is known to: a PPS whose scaling list ends early
# (the record does not say that it did: REWRITE_EQUIV, by vector), and a PPS with slice groups, which the writer
# refuses (its vectors are out of scope for it). The whole section's totals are pinned, so units that quietly stop being
# compared show.
# ---------------------------------------------------------------------------
# The driver's word is not taken for any of it (0.9.4's review blinded its comparison, and the section passed): it hands
# over the bits it wrote (build/h264-rewrite.bin), and they are compared here with the stream's, taken apart here.
def rbsp_of(unit):
    """The RBSP of a NAL unit after its header byte (7.3.1), and the bits up to and with its stop bit."""
    r = re.sub(b'\x00\x00\x03', b'\x00\x00', bytes(unit[1:]))
    t = r.rstrip(b'\x00')
    return r, len(t) * 8 - (len(bin(t[-1])) - len(bin(t[-1]).rstrip('0'))) if t else 0


def rewrite_bits(path, stream):
    """( {kind: units whose written bits are the stream's}, {kind: units written}, units of types 7, 8 and 1 / 5 in the
    stream, the first difference ) from the driver's output."""
    us = nal_units(stream)
    same, n, first = {}, {}, None
    with open(path, 'rb') as f:
        d = f.read()
    at = 0
    while at < len(d):
        k, kind, bits = (int.from_bytes(d[at + 4 * i:at + 4 * i + 4], 'little') for i in range(3))
        got = d[at + 12:at + 12 + (bits + 7) // 8]
        at += 12 + (bits + 7) // 8
        r, stop = rbsp_of(us[k])
        n[kind] = n.get(kind, 0) + 1
        whole, rest = bits // 8, bits % 8
        ok = len(got) == (bits + 7) // 8 and bits > 0 and got[:whole] == r[:whole] and (
            rest == 0 or (len(r) > whole and (got[whole] ^ r[whole]) >> (8 - rest) == 0))
        if kind != 3 and bits != stop:
            ok = False
        if (us[k][0] & 31) not in {1: (7,), 2: (8,), 3: (1, 5), 4: (1, 5), 5: (1,)}[kind]:
            ok = False
        if ok:
            same[kind] = same.get(kind, 0) + 1
        elif first is None and kind != 2:
            first = 'unit %d, kind %d: %d bits written are not the stream\'s' % (k, kind, bits)
    types = [u[0] & 31 for u in us if u]
    return same, n, (types.count(7), types.count(8), types.count(1) + types.count(5)), first


REWRITE_EQUIV = {'FRExt1_Panasonic_D': 3, 'FRExt2_Panasonic_C': 13, 'FRExt3_Panasonic_E': 7, 'FRExt4_Panasonic_B': 5}
REWRITE_TOTALS = {'sps': 622, 'pps': 6490, 'headers': 29029, 'data': 638, 'mbs': 99579, 'fmo': 16, 'pdata': 8817,
                  'skip': 258717, 'p16x16': 569589, 'p16x8': 108485, 'p8x16': 120334, 'p8x8': 129105,
                  'p8x8ref0': 92423, 'pintra': 124753}


def rewrite_case(v, wd, stream):
    r, err = run_drishti(wd, stream, False, rewrite=True)
    if r is None:
        return ('rewrite', v.name, 'REGRESSED', err)
    m = re.search(r'^SUMMARY sps=(\d+)/(\d+) pps=(\d+)/(\d+) headers=(\d+)/(\d+) data=(\d+)/(\d+) mbs=(\d+) equiv=(\d+) '
                  r'fmo=(\d+) diff=(\d+) pdata=(\d+)/(\d+) skip=(\d+) p16x16=(\d+) p16x8=(\d+) p8x16=(\d+) p8x8=(\d+) '
                  r'p8x8ref0=(\d+) pintra=(\d+)$', r.stdout, re.M)
    if not m:
        return ('rewrite', v.name, 'REGRESSED', 'the driver printed no SUMMARY (exit %d)' % r.returncode)
    sps, nsps, pps, npps, hd, nhd, da, nda, mbs, equiv, fmo, diff, pd, npd, *pmbs = [int(x) for x in m.groups()]
    bad = [l for l in r.stdout.splitlines() if l.startswith('DIFF')]
    if diff or r.returncode != 0 or bad:
        return ('rewrite', v.name, 'REGRESSED', bad[0] if bad else 'exit %d, %d differ' % (r.returncode, diff))
    if equiv != REWRITE_EQUIV.get(v.name, 0) or any(l.startswith('EQUIV sps') for l in r.stdout.splitlines()):
        return ('rewrite', v.name, 'REGRESSED', '%d units in another coding of the same record, not %d' % (
            equiv, REWRITE_EQUIV.get(v.name, 0)))
    if fmo and v.in_scope:
        return ('rewrite', v.name, 'REGRESSED', 'the writer refused %d parameter sets of an in-scope stream' % fmo)
    if sps != nsps or pps + equiv + fmo != npps or hd != nhd or da != nda or pd != npd or nsps == 0 or nhd == 0:
        return ('rewrite', v.name, 'REGRESSED', 'counts do not add up: ' + m.group(0))
    same, n, inside, first = rewrite_bits(os.path.join(wd, 'build', 'h264-rewrite.bin'), stream)
    if first:
        return ('rewrite', v.name, 'REGRESSED', first)
    if tuple(same.get(k, 0) for k in range(1, 6)) != (sps, pps, hd, da, pd) or n.get(2, 0) != pps + equiv:
        return ('rewrite', v.name, 'REGRESSED', 'the driver counts %s identical, the bits it wrote are %s of %s' % (
            (sps, pps, hd, da, pd), same, n))
    if inside != (nsps, npps, nhd):
        return ('rewrite', v.name, 'REGRESSED', 'the stream holds %s SPS, PPS and slices, the driver saw %s' % (
            inside, (nsps, npps, nhd)))
    return ('rewrite', v.name, 'MATCHED', 'sps=%d pps=%d headers=%d data=%d mbs=%d fmo=%d pdata=%d skip=%d p16x16=%d '
            'p16x8=%d p8x16=%d p8x8=%d p8x8ref0=%d pintra=%d bit-identical%s' % (
                nsps, npps, nhd, nda, mbs, fmo, npd, *pmbs, ', %d PPS another coding' % equiv if equiv else ''))


def load_manifest():
    vecs = []
    with open(MANIFEST) as f:
        for line in f:
            if not line.strip() or line.startswith('#'):
                continue
            fields = line.rstrip('\n').split('\t')
            if len(fields) < 9:
                raise SystemExit('h264 conformance: malformed manifest line: ' + line)
            vecs.append(Vector(fields))
    return vecs


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def fetch(v):
    """The vector's zip, verified against its pinned sha256: (path, None), or
    (None, 'skip: ...') when it cannot be fetched, or (None, 'bad: ...').

    Cases side by side want the same zip (three of alphaconformanceG's stand next to each other in the manifest), and so
    may another run of the gate: one process at a time downloads a file, under a lock of the file's own, and those that
    waited find it there (0.9.8: they wrote one .part between them). A whole file is only read, so a cache that needs
    nothing is not written to."""
    path = os.path.join(VDIR, v.zip)
    if os.path.exists(path) and sha256_file(path) == v.sha256:
        return path, None
    locks = os.path.join(VDIR, '.locks')   # (they stay: to delete one is to take it from under who waits for it)
    os.makedirs(locks, exist_ok=True)
    with open(os.path.join(locks, v.zip), 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if os.path.exists(path):
            if sha256_file(path) == v.sha256:
                return path, None
            os.remove(path)
        for old in os.listdir(VDIR):       # what an interrupted download left: nobody else holds this file's lock
            if old.startswith(v.zip + '.part'):
                os.remove(os.path.join(VDIR, old))
        return download(v, path)


def download(v, path):
    """fetch, once the file's lock is held and the file is not there."""
    if shutil.which('curl') is None:
        return None, 'skip: no curl to fetch %s with' % v.zip
    part = '%s.part.%d' % (path, os.getpid())
    # (a "?" in the manifest: its maker was not told which folder the zip came from. In a URL it starts a query, and a
    # server answers that with its index, not with a zip)
    for folder in (v.folder,) if v.folder != '?' else ('AVCv1', 'FRExt'):
        url = '%s/%s/%s' % (JVT_BASE, folder, v.zip)
        got = None
        for attempt in range(2):   # one retry: a transfer can come back damaged with curl reporting success
            r = subprocess.run(['curl', '-sf', '--max-time', '900', '-o', part, url], stdin=subprocess.DEVNULL)
            if r.returncode != 0 or not os.path.exists(part):
                if os.path.exists(part):
                    os.remove(part)
                break
            got = sha256_file(part)
            if got == v.sha256:
                os.replace(part, path)
                return path, None
            os.remove(part)
        else:
            return None, 'bad: %s has sha256 %s twice, the manifest pins %s' % (v.zip, got, v.sha256)
    return None, 'skip: cannot fetch ' + url


def run_drishti(wd, stream_bytes, trace, loop=False, sound=False, rewrite=False):
    os.makedirs(os.path.join(wd, 'build'), exist_ok=True)
    with open(os.path.join(wd, 'build', 'h264-input.264'), 'wb') as f:
        f.write(stream_bytes)
    if trace:
        open(os.path.join(wd, 'build', 'h264-input.trace'), 'w').close()
    if loop:
        open(os.path.join(wd, 'build', 'h264-input.loop'), 'w').close()
    if sound:
        open(os.path.join(wd, 'build', 'h264-input.sound'), 'w').close()
    if rewrite:
        open(os.path.join(wd, 'build', 'h264-input.rewrite'), 'w').close()
    try:
        r = subprocess.run([PROG], cwd=wd, capture_output=True, text=True, timeout=TIMEOUT,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None, 'TIMEOUT after %d s' % TIMEOUT
    return r, None


def driver_finished(r):
    """None when the decode-mode driver ran to its end: a SUMMARY line, and the exit code its outcome means (0 for a
    whole stream, 1 after a refusal or a failure). Else why not: a crash after a REFUSED line must not pass as the
    refusal (0.9.0 review: 152 of the decode cases are refusals, and a segfault in the flush still matched them)."""
    frames, refusal, failure = parse_decode(r.stdout)
    if not any(line.startswith('SUMMARY ') for line in r.stdout.splitlines()):
        return 'the driver printed no SUMMARY (exit %d): it did not finish' % r.returncode
    want = 1 if (refusal or failure) else 0
    if r.returncode != want:
        return 'the driver exited %d, not %d' % (r.returncode, want)
    return None


def parse_decode(stdout):
    """(frames, refusal reason or None, failure text or None) from decode mode."""
    frames = 0
    refusal = None
    failure = None
    for line in stdout.splitlines():
        m = re.match(r'REFUSED unit \d+ type \d+ reason (\S+)', line)
        if m:
            refusal = m.group(1)
        if line.startswith('FAILED') or line.startswith('SCAN-FAILED'):
            failure = line
        m = re.match(r'SUMMARY frames=(\d+)', line)
        if m:
            frames = int(m.group(1))
    return frames, refusal, failure


def parse_expect(text):
    p = text.split()
    if p == ['all']:
        return ('all', None, None)
    if len(p) == 2 and p[0] == 'first':
        # decoded whole, exactly N frames, each the reference's frame at its place: a stream that codes fewer
        # pictures than its reference holds (the generator's MANUAL table names N, with the reason)
        return ('first', int(p[1]), None)
    if len(p) == 3 and p[0] == 'prefix':
        return ('prefix', int(p[1]), p[2])
    if len(p) == 2 and p[0] == 'refuse':
        return ('prefix', 0, p[1])
    raise SystemExit('h264 conformance: bad expectation "%s"' % text)


def judge_frames(wd, ref_bytes, w, h, expect, frames, refusal, failure):
    """MATCHED / REGRESSED verdict of a decode against a reference YUV."""
    fsize = w * h + 2 * ((w // 2) * (h // 2))
    if fsize <= 0 or len(ref_bytes) % fsize != 0:
        return 'REGRESSED', 'reference is %d bytes, not a whole number of %dx%d 4:2:0 frames' % (
            len(ref_bytes), w, h)
    nref = len(ref_bytes) // fsize
    out_path = os.path.join(wd, 'build', 'h264-out.yuv')
    out = b''
    if os.path.exists(out_path):
        with open(out_path, 'rb') as f:
            out = f.read()
    if len(out) % fsize != 0:
        return 'REGRESSED', 'drishti wrote %d bytes, not a whole number of frames' % len(out)
    nout = len(out) // fsize
    if nout != frames:
        return 'REGRESSED', 'drishti reported %d frames and wrote %d' % (frames, nout)
    first_bad = None
    for k in range(min(nout, nref)):
        if out[k * fsize:(k + 1) * fsize] != ref_bytes[k * fsize:(k + 1) * fsize]:
            first_bad = k
            break
    kind, n, reason = expect
    if kind in ('prefix', 'first') and n > nref:
        return 'REGRESSED', 'cannot judge: the expectation names %d frames, the reference holds %d' % (n, nref)
    if first_bad is not None:
        return 'REGRESSED', 'frame %d differs from the reference (%d frames out, %d in the reference)' % (
            first_bad, nout, nref)
    if kind == 'first':
        if failure or refusal:
            return 'REGRESSED', 'expected %d frames whole; got %d, then %s' % (
                n, nout, failure or ('refused: ' + refusal))
        if nout != n:
            return 'REGRESSED', 'expected %d frames, got %d' % (n, nout)
        return 'MATCHED', '%d frames (the reference\'s first %d of %d)' % (nout, n, nref)
    if kind == 'all':
        if failure or refusal:
            return 'REGRESSED', 'expected every frame; got %d of %d, then %s' % (
                nout, nref, failure or ('refused: ' + refusal))
        if nout != nref:
            return 'REGRESSED', 'expected %d frames, got %d' % (nref, nout)
        return 'MATCHED', '%d frames' % nout
    if failure:
        return 'REGRESSED', 'expected %d frames then refusal "%s"; got %d then %s' % (n, reason, nout, failure)
    if refusal != reason or nout != n:
        return 'REGRESSED', 'expected %d frames then refusal "%s"; got %d frames then %s' % (
            n, reason, nout, ('refusal "%s"' % refusal) if refusal else 'no refusal')
    return 'MATCHED', '%d frames, then refused: %s' % (nout, reason)


# ---------------------------------------------------------------------------
# JVT cases
# ---------------------------------------------------------------------------
def jvt_case(v, section):
    if not ONLY.search(v.name):
        return None
    path, why = fetch(v)
    if path is None:
        if why.startswith('skip'):
            return (section, v.name, 'SKIPPED', why)
        return (section, v.name, 'REGRESSED', why)
    wd = os.path.join(WORK, section, v.name)
    shutil.rmtree(wd, ignore_errors=True)
    z = zipfile.ZipFile(path)
    try:
        stream = z.read(v.stream)
        if section == 'trace':
            if v.trace == '-':
                return None
            r, err = run_drishti(wd, stream, True)
            if r is None:
                return (section, v.name, 'REGRESSED', err)
            if r.returncode != 0:
                return (section, v.name, 'REGRESSED', 'trace run exit %d: %s' % (
                    r.returncode, r.stdout.strip().splitlines()[-1:] if r.stdout else ''))
            fails = [l for l in r.stdout.splitlines() if 'FAILED' in l]
            why = unparsed(v, os.path.join(wd, 'build', 'h264-trace.txt'))
            if why:
                return (section, v.name, 'REGRESSED', why)
            ours = ours_elements(os.path.join(wd, 'build', 'h264-trace.txt'))
            member, _, mode = v.trace.partition('#')
            mode = set(mode.split(',')) if mode else set()
            if mode & set(FOREIGN):
                verdict, detail = foreign_trace_case(v, z, member, (mode & set(FOREIGN)).pop(),
                                                     os.path.join(wd, 'build', 'h264-trace.txt'))
                if verdict == 'MATCHED' and fails:
                    verdict, detail = 'REGRESSED', fails[0]
                return (section, v.name, verdict, detail)
            with z.open(member) as f:
                jm = trace_elements(l.decode('latin-1') for l in f)
            if not jm:
                return (section, v.name, 'REGRESSED', 'the trace %s holds no header element' % member)
            skip = {el for (vn, el) in TRACE_EXCEPTIONS if vn == v.name}
            if 'novui' in mode:
                # the manifest declares this trace prints no VUI (BT's encoder traces): compared without it
                skip |= VUI_ELEMENTS
            if skip:
                ours = [e for e in ours if e[0] not in skip]
                jm = [e for e in jm if e[0] not in skip]
            if 'prefix' in mode and len(jm) < len(ours):
                # the manifest declares this trace ends early (it prints the first picture's headers only)
                ours = ours[:len(jm)]
            for k, (a, b) in enumerate(zip(ours, jm)):
                if a != b:
                    return (section, v.name, 'REGRESSED', 'element %d: drishti %s=%d, trace %s=%d' % (
                        k, a[0], a[1], b[0], b[1]))
            if len(ours) != len(jm):
                return (section, v.name, 'REGRESSED', 'drishti read %d header elements, the trace %d '
                        '(next: drishti %s, trace %s)%s' % (len(ours), len(jm), ours[len(jm):len(jm) + 1],
                                                            jm[len(ours):len(ours) + 1],
                                                            (' ' + fails[0]) if fails else ''))
            if fails:
                return (section, v.name, 'REGRESSED', fails[0])
            # the slice data, against a JM decoder trace (the format that prints every slice-data element)
            with z.open(member) as f:
                head = f.read(65536)
            detail = '%d header elements' % len(ours)
            if re.search(rb'@[0-9A-Fa-f]+\s*: mb_type', head) or b'<<< Begin Nal Unit' in head:
                with z.open(member) as f:
                    jmu = jmdec_mb_units(l.decode('latin-1') for l in f)
                style = any(e[1] == 'intra_16x16_decision' for unit in jmu for e in unit)
                ou = ours_mb_units(os.path.join(wd, 'build', 'h264-trace.txt'), style, jm_hides_p_intra_type(jmu))
                if len(jmu) != len(ou):
                    return (section, v.name, 'REGRESSED', 'the trace has %d NAL units, drishti %d' % (len(jmu), len(ou)))
                n_el = 0
                n_sl = 0
                for k, (has, mine) in enumerate(ou):
                    if not has:
                        continue
                    n_sl += 1
                    theirs = jmu[k]
                    for q, (a, b) in enumerate(zip(mine, theirs)):
                        if a[1] != b[1] or a[2] != b[2] or ('nopos' not in mode and a[0] is not None
                                                            and b[0] is not None and a[0] != b[0]):
                            return (section, v.name, 'REGRESSED', 'NAL %d slice-data element %d: drishti %s, '
                                    'trace %s' % (k, q, a, b))
                    if len(mine) != len(theirs):
                        return (section, v.name, 'REGRESSED', 'NAL %d: drishti read %d slice-data elements, the '
                                'trace %d' % (k, len(mine), len(theirs)))
                    n_el += len(mine)
                detail += ', %d slice-data elements in %d slices' % (n_el, n_sl)
            return (section, v.name, 'MATCHED', detail)
        if section == 'refs':
            return refs_case(v, wd, stream)
        if section == 'rewrite':
            return rewrite_case(v, wd, stream)
        if section == 'fftrace' and v.name in FFTRACE_EXCEPTIONS:
            return None
        if section == 'fftrace':
            if shutil.which('ffmpeg') is None:
                return (section, v.name, 'SKIPPED', 'no ffmpeg')
            # ffmpeg's reading of every header (its CBS parser), for every vector: a second reference beside the
            # vector's own trace, and the only one for the vectors that ship none
            sp = os.path.join(wd, 'stream.264')
            os.makedirs(wd, exist_ok=True)
            with open(sp, 'wb') as f:
                f.write(stream)
            r = subprocess.run(['ffmpeg', '-v', 'debug', '-f', 'h264', '-i', sp, '-c', 'copy', '-bsf:v',
                                'trace_headers', '-f', 'null', '-'], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, timeout=600)
            ff = ff_trace_elements(r.stderr)
            if not ff:
                return (section, v.name, 'REGRESSED', 'cannot judge: ffmpeg traced no header')
            r, err = run_drishti(os.path.join(wd, 'd'), stream, True)
            if r is None:
                return (section, v.name, 'REGRESSED', err)
            # every unit drishti parses must parse: headers, and the slice data of the slices it reads
            failed = [l for l in r.stdout.splitlines() if 'FAILED' in l]
            if failed or r.returncode != 0:
                return (section, v.name, 'REGRESSED', failed[0] if failed else 'trace run exit %d' % r.returncode)
            why = unparsed(v, os.path.join(wd, 'd', 'build', 'h264-trace.txt'))
            if why:
                return (section, v.name, 'REGRESSED', why)
            ours = ours_elements(os.path.join(wd, 'd', 'build', 'h264-trace.txt'))
            for k, (a, b) in enumerate(zip(ours, ff)):
                if a != b:
                    return (section, v.name, 'REGRESSED', 'element %d: drishti %s=%d, ffmpeg %s=%d' % (
                        k, a[0], a[1], b[0], b[1]))
            if len(ours) != len(ff):
                return (section, v.name, 'REGRESSED', 'drishti read %d header elements, ffmpeg %d (next: drishti %s, '
                        'ffmpeg %s)' % (len(ours), len(ff), ours[len(ff):len(ff) + 1], ff[len(ours):len(ours) + 1]))
            nd = 0
            with open(os.path.join(wd, 'd', 'build', 'h264-trace.txt')) as f:
                nd = sum(1 for line in f if line.startswith('# data'))
            return (section, v.name, 'MATCHED', '%d header elements, %d slices\' data parsed' % (len(ours), nd))
        if section == 'memory':
            expect = parse_expect(v.expect)
            if expect[0] == 'prefix':
                return None   # a stream drishti refuses: no second pass
            if z.getinfo(v.yuv).file_size > MEMORY_YUV:
                return None
            r, err = run_drishti(wd, stream, False, loop=True)
            if r is None:
                return (section, v.name, 'REGRESSED', err)
            why = driver_finished(r)
            took = [int(m.group(1)) for m in re.finditer(r'^PASS \d bytes=(\d+)$', r.stdout, re.M)]
            if why or len(took) != 3:
                return (section, v.name, 'REGRESSED', why or 'the driver finished %d passes of 3' % len(took))
            if took[2] != took[1]:
                return (section, v.name, 'REGRESSED', 'the third pass took %d bytes more (%s)' % (took[2] - took[1], took))
            verdict, detail = judge_frames(wd, z.read(v.yuv), v.w, v.h, expect, parse_decode(r.stdout)[0], None, None)
            return (section, v.name, verdict, detail + (', %.1f MB held, none taken by the third pass' % (took[2] / 1e6)
                                                        if verdict == 'MATCHED' else ''))
        # decode
        r, err = run_drishti(wd, stream, False)
        if r is None:
            return (section, v.name, 'REGRESSED', err)
        why = driver_finished(r)
        if why:
            return (section, v.name, 'REGRESSED', why)
        frames, refusal, failure = parse_decode(r.stdout)
        expect = parse_expect(v.expect)
        if v.yuv == '-' and (expect[0] != 'prefix' or expect[1] != 0):
            return (section, v.name, 'REGRESSED', 'cannot judge: no reference YUV for "%s"' % v.expect)
        if expect[0] == 'prefix' and expect[1] == 0:
            # a refusal before any picture: no frame to compare, so the reference is not read (the out-of-scope
            # vectors' references are 4:2:2, 4:4:4 or 16-bit samples, not this gate's 4:2:0 8-bit frames)
            if failure or refusal != expect[2] or frames != 0:
                return (section, v.name, 'REGRESSED', 'expected refusal "%s"; got %d frames then %s' % (
                    expect[2], frames, failure or ('refusal "%s"' % refusal if refusal else 'no refusal')))
            if v.scope.startswith('in') and v.yuv != '-':
                # an in-scope vector's reference (and an interlaced one's) must already be whole 4:2:0 8-bit frames of the manifest's size, so
                # a wrong member or size shows now, not when its pictures first decode
                fsize = v.w * v.h + 2 * ((v.w // 2) * (v.h // 2))
                n = z.getinfo(v.yuv).file_size
                if fsize <= 0 or n % fsize != 0:
                    return (section, v.name, 'REGRESSED', 'the reference %s is %d bytes, not whole %dx%d frames' % (
                        v.yuv, n, v.w, v.h))
            return (section, v.name, 'MATCHED', 'refused before any picture: %s' % refusal)
        ref = z.read(v.yuv)
        verdict, detail = judge_frames(wd, ref, v.w, v.h, expect, frames, refusal, failure)
        return (section, v.name, verdict, detail)
    finally:
        z.close()
        if not KEEP:
            shutil.rmtree(wd, ignore_errors=True)


# ---------------------------------------------------------------------------
# Generated cases: name, encoder, frames, WxH, the encoder's own options, and the
# expectation. The source is ffmpeg's testsrc2 (deterministic). Every reference
# is made fresh by ffmpeg AND openh264's h264dec (judge:vulkan: GStreamer's Vulkan
# decoder, for B pictures), which must agree byte for byte. "has:NAME=VALUE" among the options: a slice-data element the
# stream must hold, which no header shows, read in drishti's trace.
# ---------------------------------------------------------------------------
GEN_CASES = [
    # (name, encoder, frames, width, height, encoder options, expectation, guard). The GUARD proves the case holds
    # the property it exists for, read from ffmpeg's header trace (not drishti's). x264 codes I pictures below the
    # --qp it is given (its ipratio), and turns deblocking off by itself where the QP makes the filter a no-op.
    # openh264's DECODER departs from the spec in two places the 0.9.1 cut's review found, so "where ffmpeg and
    # openh264 agree" cannot judge them, and no case here has them: an I_PCM macroblock's chroma qPp under a positive
    # chroma_qp_index_offset (8.7.2: "the value of QPC that corresponds to a value of 0 for QPY", offset applied), and
    # the bS between slices whose RefPicList0 differ (8.7.2.1's NOTE 1: by picture, not index). There drishti matches
    # ffmpeg and the spec-literal ports.
    # all-intra Constrained Baseline: CAVLC, Intra_4x4 / Intra_16x16, deblocking on (0.9.0 bite 4 decodes them)
    ('x264-intra-qcif', 'x264', 5, 176, 144, '--profile baseline --keyint 1 --qp 26', 'all',
     lambda f: f['pictures'] == 5 and f['slice_type'] <= {2, 7} and f['profile'] == 66 and f['deblock_idc'] == {0}),
    ('x264-intra-qp10', 'x264', 3, 176, 144, '--profile baseline --keyint 1 --qp 10', 'all',
     lambda f: max(f['qp']) <= 10),
    ('x264-intra-qp45', 'x264', 3, 176, 144, '--profile baseline --keyint 1 --qp 45', 'all',
     lambda f: min(f['qp']) >= 40 and f['deblock_idc'] == {0}),
    ('x264-intra-nodeblock', 'x264', 3, 176, 144, '--profile baseline --keyint 1 --qp 30 --no-deblock',
     'all', lambda f: f['deblock_idc'] == {1}),
    # 0.9.0 bite 3, the deblocking filter off: cropping (neither dimension a multiple of 16: 13 x 8 and 3 x 2
    # macroblocks), slices (the neighbours a slice boundary takes away), a QP whose residual clips, and
    # openh264's encoder
    ('x264-intra-crop-nodeblock', 'x264', 3, 200, 120, '--profile baseline --keyint 1 --qp 24 --no-deblock', 'all',
     lambda f: f['crop'] == 1 and f['deblock_idc'] == {1}),
    ('x264-intra-odd-nodeblock', 'x264', 3, 34, 18, '--profile baseline --keyint 1 --qp 20 --no-deblock', 'all',
     lambda f: f['crop'] == 1 and f['deblock_idc'] == {1}),
    ('x264-intra-slices-nodeblock', 'x264', 3, 352, 288, '--profile baseline --keyint 1 --qp 28 --slices 4 '
     '--no-deblock', 'all', lambda f: f['slices_per_pic'] == 4 and f['deblock_idc'] == {1}),
    ('x264-intra-qp45-nodeblock', 'x264', 3, 176, 144, '--profile baseline --keyint 1 --qp 45 --no-deblock', 'all',
     lambda f: min(f['qp']) >= 40 and f['deblock_idc'] == {1}),
    ('openh264-intra-nodeblock', 'openh264', 5, 176, 144, '-iper 1 -rc -1 -lqp 0 26 -deblockIdc 1', 'all',
     lambda f: f['pictures'] == 5 and f['slice_type'] <= {2, 7} and f['deblock_idc'] == {1}),
    ('x264-intra-deblock-offsets', 'x264', 3, 176, 144, '--profile baseline --keyint 1 --qp 34 --deblock -3:2',
     'all', lambda f: f['alpha'] == {-3} and f['beta'] == {2} and f['deblock_idc'] == {0}),
    ('x264-intra-slices', 'x264', 3, 352, 288, '--profile baseline --keyint 1 --qp 28 --slices 4',
     'all', lambda f: f['slices_per_pic'] == 4 and f['deblock_idc'] == {0}),
    # cropping: neither dimension a multiple of 16
    ('x264-intra-crop', 'x264', 3, 200, 120, '--profile baseline --keyint 1 --qp 28', 'all',
     lambda f: f['crop'] == 1 and f['deblock_idc'] == {0}),
    ('x264-intra-odd', 'x264', 3, 34, 18, '--profile baseline --keyint 1 --qp 28', 'all',
     lambda f: f['crop'] == 1 and f['deblock_idc'] == {0}),
    ('openh264-intra-qcif', 'openh264', 5, 176, 144, '-iper 1 -rc -1 -lqp 0 26', 'all',
     lambda f: (f['pictures'] == 5 and f['slice_type'] <= {2, 7} and f['profile'] == 66
                and f['deblock_idc'] == {0})),
    # 0.9.1 bite 3, P pictures (Constrained Baseline): motion vectors, quarter- and eighth-sample prediction, the
    # inter edges' bS, several reference frames, long-term ones (openh264's LTR), constrained intra prediction,
    # cropping and odd sizes (prediction reaching past the picture's edges), slices
    # CABAC I slices (0.9.2 bite 1): Main, all-intra
    ('x264-cabac-intra', 'x264', 5, 176, 144, '--profile main --keyint 1 --qp 26', 'all',
     lambda f: f['entropy'] == {1} and f['slice_type'] <= {2, 7} and f['profile'] == 77),
    ('x264-cabac-intra-qp10', 'x264', 3, 176, 144, '--profile main --keyint 1 --qp 10', 'all',
     lambda f: f['entropy'] == {1} and f['slice_type'] <= {2, 7} and max(f['qp']) <= 10),
    ('x264-cabac-intra-qp45', 'x264', 3, 176, 144, '--profile main --keyint 1 --qp 45', 'all',
     lambda f: f['entropy'] == {1} and f['slice_type'] <= {2, 7} and min(f['qp']) >= 40),
    ('x264-cabac-intra-crop-slices', 'x264', 3, 200, 120, '--profile main --keyint 1 --qp 28 --slices 3', 'all',
     lambda f: f['entropy'] == {1} and f['crop'] == 1 and f['slices_per_pic'] == 3),
    ('openh264-cabac-intra', 'openh264', 5, 176, 144, '-iper 1 -rc -1 -lqp 0 26 -cabac 1 -dprofile 0 77', 'all',
     lambda f: f['entropy'] == {1} and f['slice_type'] <= {2, 7}),
    # CABAC P slices and explicit weighted P prediction (0.9.2 bite 2): x264 Main without B frames, many references
    # and every partition; weights from a fade (x264 --weightp 2), under CABAC and under CAVLC; openh264's CABAC
    ('x264-cabac-p', 'x264', 12, 176, 144, '--profile main --bframes 0 --keyint 60 --qp 26 --ref 3 --partitions all '
     '--subme 7 --weightp 0', 'all', lambda f: f['entropy'] == {1} and 0 in {t % 5 for t in f['slice_type']}
                                     and f['num_ref_active'] >= 2),
    ('x264-cabac-p-weighted', 'x264', 12, 176, 144, '--profile main --bframes 0 --keyint 60 --qp 26 --weightp 2 '
     'src:fade=t=out:st=0.04:d=0.4', 'all', lambda f: f['entropy'] == {1} and f['weighted'] == 1),
    ('x264-cavlc-p-weighted', 'x264', 12, 176, 144, '--profile main --no-cabac --bframes 0 --keyint 60 --qp 26 '
     '--weightp 2 src:fade=t=in:st=0:d=0.4', 'all', lambda f: f['entropy'] == {0} and f['weighted'] == 1),
    ('openh264-cabac-p', 'openh264', 16, 176, 144, '-iper 60 -rc -1 -lqp 0 28 -cabac 1 -dprofile 0 77', 'all',
     lambda f: f['entropy'] == {1} and 0 in {t % 5 for t in f['slice_type']}),
    ('x264-p-qcif', 'x264', 12, 176, 144, '--profile baseline --keyint 60 --qp 26', 'all',
     lambda f: f['slice_type'] & {0, 5} and f['profile'] == 66 and f['deblock_idc'] == {0}),
    ('x264-p-refs', 'x264', 12, 176, 144, '--profile baseline --keyint 60 --qp 28 --ref 4 --partitions all '
     '--subme 7', 'all', lambda f: f['max_refs'] >= 4 and f['num_ref_active'] >= 2),
    ('x264-p-motion', 'x264', 10, 352, 288, '--profile baseline --keyint 60 --qp 27 --ref 3 --partitions all '
     '--me umh --merange 32', 'all', lambda f: f['slice_type'] & {0, 5} and f['max_refs'] >= 3),
    ('x264-p-nodeblock', 'x264', 10, 176, 144, '--profile baseline --keyint 60 --qp 30 --no-deblock', 'all',
     lambda f: f['slice_type'] & {0, 5} and f['deblock_idc'] == {1}),
    ('x264-p-deblock-offsets', 'x264', 10, 176, 144, '--profile baseline --keyint 60 --qp 34 --deblock -2:3', 'all',
     lambda f: f['slice_type'] & {0, 5} and f['alpha'] == {-2} and f['beta'] == {3}),
    ('x264-p-crop', 'x264', 10, 200, 120, '--profile baseline --keyint 60 --qp 28 --partitions all', 'all',
     lambda f: f['slice_type'] & {0, 5} and f['crop'] == 1),
    ('x264-p-odd', 'x264', 10, 34, 18, '--profile baseline --keyint 60 --qp 24 --partitions all', 'all',
     lambda f: f['slice_type'] & {0, 5} and f['crop'] == 1),
    ('x264-p-slices', 'x264', 8, 352, 288, '--profile baseline --keyint 60 --qp 28 --slices 4', 'all',
     lambda f: f['slice_type'] & {0, 5} and f['slices_per_pic'] == 4),
    ('x264-p-cip', 'x264', 10, 176, 144, '--profile baseline --keyint 60 --qp 28 --constrained-intra', 'all',
     lambda f: f['slice_type'] & {0, 5} and f['cip'] == 1),
    ('x264-p-qp45', 'x264', 10, 176, 144, '--profile baseline --keyint 60 --qp 45', 'all',
     lambda f: f['slice_type'] & {0, 5} and min(f['qp']) >= 40),
    ('x264-p-qp10', 'x264', 6, 176, 144, '--profile baseline --keyint 60 --qp 10', 'all',
     lambda f: f['slice_type'] & {0, 5} and max(f['qp']) <= 10),
    ('x264-p-idr', 'x264', 12, 176, 144, '--profile baseline --keyint 4 --min-keyint 4 --scenecut 0 --qp 28 --ref 2',
     'all', lambda f: f['slice_type'] & {0, 5} and f['pictures'] == 12 and f['idrs'] == 3),
    ('openh264-p-qcif', 'openh264', 12, 176, 144, '-iper 60 -rc -1 -lqp 0 26', 'all',
     lambda f: f['slice_type'] & {0, 5} and f['profile'] == 66),
    ('openh264-p-refs', 'openh264', 16, 176, 144, '-iper 60 -rc -1 -lqp 0 28 cfg:TemporalLayerNum=4 '
     'cfg:NumRefFrame=4', 'all', lambda f: (f['slice_type'] & {0, 5} and f['max_refs'] >= 2
                                           and f['num_ref_active'] >= 2 and f['nonref'] >= 1 and f['rplm'] == 1)),
    ('openh264-p-ltr', 'openh264', 16, 176, 144, '-iper 60 -rc -1 -lqp 0 28 -ltr 1 -ltrnum 2 -ltrper 4', 'all',
     lambda f: f['slice_type'] & {0, 5} and f['long_term'] == 1 and f['mmco'] == 1 and f['rplm_long'] == 1),
    ('openh264-p-nodeblock', 'openh264', 10, 176, 144, '-iper 60 -rc -1 -lqp 0 30 -deblockIdc 1', 'all',
     lambda f: f['slice_type'] & {0, 5} and f['deblock_idc'] == {1}),
    # B pictures without weighted prediction (0.9.2 bite 4): spatial and temporal direct, under CABAC and CAVLC, B
    # pictures kept for reference (b-pyramid: a co-located picture whose motion holds both lists and direct
    # derivations), several references, every partition, slices and cropping (x264's --direct temporal still codes
    # some slices spatial, so a temporal case asks for one temporal slice). Judged by ffmpeg and GStreamer's
    # Vulkan decoder (judge:vulkan): openh264's decoder does not decode B pictures as the spec says
    ('x264-cabac-b-spatial', 'x264', 16, 176, 144, '--profile main --keyint 60 --qp 26 --bframes 3 --b-adapt 0 '
     '--b-pyramid none --direct spatial --no-weightb --weightp 0 --ref 3 --partitions all judge:vulkan', 'all',
     lambda f: f['entropy'] == {1} and 1 in {t % 5 for t in f['slice_type']} and f['direct'] == {1}
     and f['bipred'] == {0}),
    ('x264-cabac-b-temporal', 'x264', 16, 176, 144, '--profile main --keyint 60 --qp 26 --bframes 3 --b-adapt 0 '
     '--b-pyramid normal --direct temporal --no-weightb --weightp 0 --ref 3 --partitions all judge:vulkan', 'all',
     lambda f: f['entropy'] == {1} and 0 in f['direct'] and f['bref'] >= 1 and f['bipred'] == {0}),
    ('x264-cavlc-b-temporal', 'x264', 16, 176, 144, '--profile main --no-cabac --keyint 60 --qp 28 --bframes 2 '
     '--b-adapt 0 --b-pyramid none --direct temporal --no-weightb --weightp 0 --ref 2 judge:vulkan', 'all',
     lambda f: f['entropy'] == {0} and f['direct'] == {0} and f['bipred'] == {0}),
    ('x264-cavlc-b-spatial-pyramid', 'x264', 16, 176, 144, '--profile main --no-cabac --keyint 60 --qp 28 '
     '--bframes 3 --b-adapt 0 --b-pyramid normal --direct spatial --no-weightb --weightp 0 --ref 3 judge:vulkan',
     'all', lambda f: f['entropy'] == {0} and f['direct'] == {1} and f['bref'] >= 1 and f['bipred'] == {0}),
    ('x264-b-motion', 'x264', 12, 352, 288, '--profile main --keyint 60 --qp 27 --bframes 3 --b-adapt 2 '
     '--direct auto --no-weightb --weightp 0 --ref 4 --partitions all --me umh --merange 32 --subme 9 judge:vulkan',
     'all', lambda f: 1 in {t % 5 for t in f['slice_type']} and f['bipred'] == {0} and f['num_ref_active'] >= 2),
    ('x264-b-crop-slices', 'x264', 12, 200, 120, '--profile main --keyint 60 --qp 28 --bframes 2 --b-adapt 0 '
     '--direct temporal --no-weightb --weightp 0 --slices 3 judge:vulkan', 'all',
     lambda f: f['crop'] == 1 and f['slices_per_pic'] == 3 and 0 in f['direct'] and f['bipred'] == {0}),
    # weighted B prediction (0.9.2 bite 4b): x264's --weightb is implicit (weighted_bipred_idc 2), here with B
    # pictures as references (b-pyramid: pairs at uneven distances), and under CAVLC beside explicitly weighted P
    # pictures over a fade. x264 codes no explicit B weights: the crafted streams and CVWP2 hold weighted_bipred_idc 1
    ('x264-cabac-b-implicit', 'x264', 16, 176, 144, '--profile main --keyint 60 --qp 26 --bframes 3 --b-adapt 0 '
     '--b-pyramid normal --direct auto --weightb --weightp 0 --ref 3 --partitions all judge:vulkan', 'all',
     lambda f: f['entropy'] == {1} and f['bipred'] == {2} and f['bref'] >= 1),
    ('x264-cavlc-b-implicit-fade', 'x264', 16, 176, 144, '--profile main --no-cabac --keyint 60 --qp 26 --bframes 2 '
     '--b-adapt 0 --weightb --weightp 2 src:fade=t=out:st=0.04:d=0.6 judge:vulkan', 'all',
     lambda f: f['entropy'] == {0} and f['bipred'] == {2} and f['weighted'] == 1),
    # reference pictures 34 order counts apart (0.9.8): DistScaleFactor's Abs( td / 2 ) (8-197) changes its value from
    # td 17 on, which at two counts a picture is a run of 10 B pictures, and an implicit weight from td 34, a run of 16.
    # No vector and no other case shows the term
    ('x264-cabac-b-far', 'x264', 40, 176, 144, '--profile main --keyint 250 --scenecut 0 --qp 30 --bframes 16 '
     '--b-adapt 0 --b-pyramid none --direct temporal --weightb --weightp 0 --ref 2 judge:vulkan', 'all',
     lambda f: f['b_run'] == 16 and 0 in f['direct'] and f['bipred'] == {2} and f['bref'] == 0),
    # High (0.9.3 bite 2): the 8x8 transform with Intra_8x8, under CABAC and CAVLC, I, P and B pictures; scaling
    # matrices (x264's JVT preset, and lists of its own); quantisers whose residual clips and whose is coarse; cropping,
    # slices, constrained intra prediction, a chroma QP offset
    ('x264-high-intra', 'x264', 5, 176, 144, '--profile high --keyint 1 --qp 26', 'all',
     lambda f: f['profile'] == 100 and f['t8'] == {1} and f['entropy'] == {1} and f['scaling'] == 0),
    ('x264-high-intra-cavlc-qp12', 'x264', 3, 200, 120, '--profile high --no-cabac --keyint 1 --qp 12', 'all',
     lambda f: f['t8'] == {1} and f['entropy'] == {0} and f['crop'] == 1 and max(f['qp']) <= 12),
    ('x264-high-intra-cqm-qp44', 'x264', 3, 176, 144, '--profile high --keyint 1 --qp 44 --cqm jvt', 'all',
     lambda f: f['t8'] == {1} and f['scaling'] == 1 and min(f['qp']) >= 38),
    ('x264-high-p', 'x264', 12, 176, 144, '--profile high --bframes 0 --keyint 60 --qp 26 --ref 3 --partitions all '
     '--subme 7 --weightp 0', 'all', lambda f: f['t8'] == {1} and f['entropy'] == {1} and f['num_ref_active'] >= 2),
    ('x264-high-p-cavlc-cqm', 'x264', 12, 176, 144, '--profile high --no-cabac --bframes 0 --keyint 60 --qp 28 --ref 2 '
     '--partitions all --cqm jvt', 'all', lambda f: f['t8'] == {1} and f['entropy'] == {0} and f['scaling'] == 1),
    ('x264-high-p-cqm-own', 'x264', 10, 176, 144, '--profile high --bframes 0 --keyint 60 --qp 27 '
     '--cqm4 10,12,14,16,18,20,22,24,26,28,30,32,34,36,38,40 --cqm8 ' + ','.join(str(9 + k) for k in range(64)),
     'all', lambda f: f['t8'] == {1} and f['scaling'] == 1 and 1 in f['lists']),
    ('x264-high-p-cip-slices', 'x264', 10, 352, 288, '--profile high --bframes 0 --keyint 60 --qp 28 --slices 3 '
     '--constrained-intra --chroma-qp-offset -6', 'all',
     lambda f: f['t8'] == {1} and f['cip'] == 1 and f['slices_per_pic'] == 3 and f['cqp'] != {0}),
    ('x264-high-b', 'x264', 16, 176, 144, '--profile high --keyint 60 --qp 26 --bframes 3 --b-adapt 0 --b-pyramid '
     'normal --direct auto --weightb --weightp 0 --ref 3 --partitions all judge:vulkan', 'all',
     lambda f: f['t8'] == {1} and f['entropy'] == {1} and f['bref'] >= 1 and 1 in {t % 5 for t in f['slice_type']}),
    ('x264-high-b-cqm', 'x264', 16, 200, 120, '--profile high --keyint 60 --qp 30 --bframes 2 --b-adapt 0 --direct '
     'temporal --cqm jvt --weightp 0 --ref 2 judge:vulkan', 'all',
     lambda f: f['t8'] == {1} and f['scaling'] == 1 and 0 in f['direct'] and f['crop'] == 1),
    ('x264-high-b-cavlc-cqm', 'x264', 12, 176, 144, '--profile high --no-cabac --keyint 60 --qp 24 --bframes 3 '
     '--b-adapt 0 --direct spatial --cqm jvt --weightp 0 --partitions all judge:vulkan', 'all',
     lambda f: f['t8'] == {1} and f['entropy'] == {0} and f['scaling'] == 1 and f['direct'] == {1}),
    # I_PCM as x264 codes it under CABAC (0.9.8): without psychovisual decisions at a low QP, some of its
    # pcm_alignment_zero_bits 1 (7.4.5 has them 0; every decoder here ignores them)
    ('x264-cabac-pcm-align', 'x264', 30, 176, 144, '--profile high --crf 4 --tune psnr judge:vulkan '
     'has:pcm_alignment_zero_bit=1', 'all', lambda f: f['entropy'] == {1} and 1 in {t % 5 for t in f['slice_type']}),
]


def make_source(wd, frames, w, h, vf=None):
    """testsrc2 at w x h, through the filter `vf` when a case names one ("src:FILTER", e.g. a fade, for weighted
    prediction to have something to weigh)."""
    src = os.path.join(wd, 'src.yuv')
    lavfi = 'testsrc2=size=%dx%d:rate=25' % (w, h) + ((',' + vf) if vf else '')
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', lavfi, '-frames:v', str(frames),
                        '-pix_fmt', 'yuv420p', '-f', 'rawvideo', src],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    if r.returncode != 0 or not os.path.exists(src):
        return None
    return src


OPENH264_CFG = '''UsageType 0
SourceWidth {w}
SourceHeight {h}
InputFile {src}
OutputFile {out}
MaxFrameRate 25
FramesToBeEncoded {n}
TemporalLayerNum 1
IntraPeriod 1
RCMode -1
EnableFrameSkip 0
NumLayers 1
LayerCfg layer0.cfg
'''
OPENH264_LAYER = '''FrameWidth {w}
FrameHeight {h}
FrameRateOut 25
ProfileIdc 66
QP 26
SliceMode 0
'''


def encode(wd, enc, frames, w, h, opts, out):
    vf = [o[4:] for o in opts.split() if o.startswith('src:')]
    opts = ' '.join(o for o in opts.split() if not o.startswith('src:'))
    src = make_source(wd, frames, w, h, vf[0] if vf else None)
    if src is None:
        return 'ffmpeg could not make the source'
    if enc == 'x264':
        cmd = ['x264', '--quiet', '--input-res', '%dx%d' % (w, h), '--fps', '25', '--frames', str(frames)]
        cmd += opts.split() + ['-o', out, src]
        r = subprocess.run(cmd, cwd=wd, capture_output=True, stdin=subprocess.DEVNULL, timeout=300)
    else:
        # "cfg:Key=Value" options go into enc.cfg (keys the command line does not take, e.g. NumRefFrame)
        extra = ''.join('%s %s\n' % tuple(o[4:].split('=', 1)) for o in opts.split() if o.startswith('cfg:'))
        with open(os.path.join(wd, 'enc.cfg'), 'w') as f:
            f.write(OPENH264_CFG.format(w=w, h=h, src=src, out=out, n=frames) + extra)
        with open(os.path.join(wd, 'layer0.cfg'), 'w') as f:
            f.write(OPENH264_LAYER.format(w=w, h=h))
        cmd = ['h264enc', 'enc.cfg'] + [o for o in opts.split() if not o.startswith('cfg:')]
        r = subprocess.run(cmd, cwd=wd, capture_output=True, stdin=subprocess.DEVNULL, timeout=300)
    if r.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) == 0:
        return '%s failed (exit %d): %s' % (enc, r.returncode, r.stderr[-300:])
    return None


def vulkan_decoder():
    """1 when GStreamer's Vulkan H.264 decoder (a hardware decoder, independent of ffmpeg's code) is present."""
    if shutil.which('gst-launch-1.0') is None or shutil.which('gst-inspect-1.0') is None:
        return 0
    r = subprocess.run(['gst-inspect-1.0', 'vulkanh264dec'], capture_output=True, stdin=subprocess.DEVNULL,
                       timeout=60)
    return 1 if r.returncode == 0 else 0


def gen_case(c):
    name, enc, frames, w, h, opts, expect, guard = c
    if not ONLY.search(name):
        return None
    # the second judge: openh264's decoder, or (judge:vulkan) the Vulkan one, for B pictures openh264 does not
    # decode as the spec says (0.9.2 bite 4: it differs from ffmpeg, the Vulkan decoder and JM's YUV on them)
    vulkan = 'judge:vulkan' in opts.split()
    has = [o[4:].split('=', 1) for o in opts.split() if o.startswith('has:')]
    opts = ' '.join(o for o in opts.split() if o != 'judge:vulkan' and not o.startswith('has:'))
    for tool in ('ffmpeg', 'gst-launch-1.0' if vulkan else 'h264dec', 'x264' if enc == 'x264' else 'h264enc'):
        if shutil.which(tool) is None:
            return ('gen', name, 'SKIPPED', 'no ' + tool)
    if vulkan and not vulkan_decoder():
        return ('gen', name, 'SKIPPED', 'no GStreamer vulkanh264dec')
    wd = os.path.join(WORK, 'gen', name)
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(wd)
    try:
        out = os.path.join(wd, 'stream.264')
        err = encode(wd, enc, frames, w, h, opts, out)
        if err:
            return ('gen', name, 'REGRESSED', 'cannot judge: ' + err)
        ff = os.path.join(wd, 'ref-ffmpeg.yuv')
        # one thread: ffmpeg's frame threading mis-decoded a temporal-direct B picture whose co-located picture had
        # slices with different lists (0.9.2 bite 4; single-threaded it matched the Vulkan decoder and drishti)
        r = subprocess.run(['ffmpeg', '-v', 'error', '-threads', '1', '-y', '-i', out, '-f', 'rawvideo', '-pix_fmt',
                            'yuv420p', ff], capture_output=True, stdin=subprocess.DEVNULL, timeout=300)
        if r.returncode != 0:
            return ('gen', name, 'REGRESSED', 'cannot judge: ffmpeg failed to decode')
        oh = os.path.join(wd, 'ref-openh264.yuv')
        judge2 = 'openh264'
        if vulkan:
            judge2 = 'the Vulkan decoder'
            r = subprocess.run(['gst-launch-1.0', '-q', 'filesrc', 'location=' + out, '!', 'h264parse', '!',
                                'vulkanh264dec', '!', 'vulkandownload', '!', 'videoconvert', '!',
                                'video/x-raw,format=I420', '!', 'filesink', 'location=' + oh], capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=300, cwd=wd)
        else:
            r = subprocess.run(['h264dec', out, oh], capture_output=True, stdin=subprocess.DEVNULL, timeout=300,
                               cwd=wd)
        if not os.path.exists(oh):
            return ('gen', name, 'REGRESSED', 'cannot judge: %s wrote nothing' % judge2)
        with open(ff, 'rb') as f:
            ref = f.read()
        with open(oh, 'rb') as f:
            ref2 = f.read()
        if ref != ref2:
            return ('gen', name, 'REGRESSED', 'cannot judge: ffmpeg and %s disagree (%d / %d bytes)' % (
                judge2, len(ref), len(ref2)))
        fsize = w * h + 2 * ((w // 2) * (h // 2))
        if len(ref) != frames * fsize:
            return ('gen', name, 'REGRESSED', 'cannot judge: the references hold %d bytes, not %d frames' % (
                len(ref), frames))
        with open(out, 'rb') as f:
            stream = f.read()
        # ffmpeg's reading of every header: the case's property, and drishti's parse against it
        r = subprocess.run(['ffmpeg', '-v', 'debug', '-i', out, '-c', 'copy', '-bsf:v', 'trace_headers', '-f', 'null',
                            '-'], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
        ff = ff_trace_elements(r.stderr)
        if not ff:
            return ('gen', name, 'REGRESSED', 'cannot judge: ffmpeg traced no header')
        if not guard(stream_facts(ff)):
            return ('gen', name, 'REGRESSED', 'the stream lacks the property the case exists for: %s' % stream_facts(ff))
        tw = os.path.join(wd, 'trace')
        r, err = run_drishti(tw, stream, True)
        if r is None or r.returncode != 0:
            return ('gen', name, 'REGRESSED', err or 'trace run exit %d' % r.returncode)
        ours = ours_elements(os.path.join(tw, 'build', 'h264-trace.txt'))
        for el, v in has:
            with open(os.path.join(tw, 'build', 'h264-trace.txt'), encoding='utf-8') as f:
                if not any(line.split()[1:] == [el, v] for line in f):
                    return ('gen', name, 'REGRESSED', 'the stream lacks the element the case exists for: %s %s' % (el, v))
        for k, (a, b) in enumerate(zip(ours, ff)):
            if a != b:
                return ('gen', name, 'REGRESSED', 'header element %d: drishti %s=%d, ffmpeg %s=%d' % (
                    k, a[0], a[1], b[0], b[1]))
        if len(ours) != len(ff):
            return ('gen', name, 'REGRESSED', 'drishti read %d header elements, ffmpeg %d' % (len(ours), len(ff)))
        r, err = run_drishti(wd, stream, False)
        if r is None:
            return ('gen', name, 'REGRESSED', err)
        why = driver_finished(r)
        if why:
            return ('gen', name, 'REGRESSED', why)
        nf, refusal, failure = parse_decode(r.stdout)
        verdict, detail = judge_frames(wd, ref, w, h, parse_expect(expect), nf, refusal, failure)
        return ('gen', name, verdict, detail)
    finally:
        if not KEEP:
            shutil.rmtree(wd, ignore_errors=True)


# ---------------------------------------------------------------------------
# The encoder (0.9.4; P pictures 0.9.5). Each case: ( name, source, W, H, frames, QP, decide, more config, what its stream
# must hold ): the kinds of macroblock ("16", "4", "pcm", "skip", "p16x16", "p16x8", "p8x16", "p8x8"), "m16" / "mc", a
# prediction mode other than DC, "quarter", a motion vector of quarter samples, "cut", a sub-macroblock of more than one
# partition, "ref1", a reference index past 0, "ref6", one of 6, "ref0", a P_8x8ref0; and those that come up to a limit of the
# level: "pair" at least 15 vectors in two macroblocks, "pair16" all 16, "across" at least 13 in the last of a picture and
# the first of the next, "rect" a cut quarter reading more than 500 samples, "down" a vector within 2 samples of MaxVmvR. The source is a filter graph of ffmpeg's, deterministic; QP -1 codes
# picture k at QP k % 52 (QPSTEP: ( QP + k * QPSTEP ) % 52); decide is H264ENC_DECIDE_*: 1 the Intra_16x16 mode, 2 Intra_4x4, 4 the chroma mode, 8 P
# pictures, 16 partitions, 32 sub-macroblock partitions; more config is FPSN FPSD [ DEBLOCK ALPHA BETA [ KEYINT FORCE
# [ REFS [ QPSTEP ] ] ] ].
#
# WHAT EACH CASE ASKS:
#   * ffmpeg (one thread, -err_detect explode -xerror, and not one message at warning level), openh264's h264dec and
#     drishti's decoder each give the encoder's reconstruction, byte for byte;
#   * ffmpeg's reading of every header is drishti's, and says Constrained Baseline, each picture of the type asked for (an
#     IDR picture first, every KEYINT and at FORCE, the others P), idr_pic_id differing from one IDR picture to the next,
#     frame_num counting from each, no reordering, as many reference frames as the pictures use, and the lowest level that
#     holds the pictures at their rate and those references (Table A-1, written out here again: LEVELS);
#   * the rules no decoder complains of, read in drishti's trace of the stream (which the trace section holds to JM's): no
#     level a level_prefix of 15 cannot code (A.2.1), no I_PCM sample of 0 (A.2.1), no macroblock_layer( ) of more than
#     3200 bits (A.3.1); and of its motion vectors, worked out here from their differences (8.4.1.3): none past the
#     level's range (A.3.1 k, l), no more of them in two macroblocks one after another than MaxMvsPer2Mb (A.3.1 m; the
#     last of a picture and the first of the next too), no sub-macroblock reading more than MaxSubMbRectSize (A.3.3 f),
#     none longer than the stream's own VUI says (E.2.1);
#   * the encoder did what it was told: each slice's QP and loop filter controls, and no mode its decide does not allow;
#   * the case holds what it exists for, and no picture takes memory from the global allocator once every reference the
#     stream uses has been searched (QP -1 aside: a lower QP needs a longer buffer);
#   * the stream is as small and the reconstruction as near the source, in luma and in chroma, as ENC_QUALITY says they
#     were, within 3% and 0.2 dB. The errors are measured HERE, between the source made here and the pictures the three
#     decoders agree on (0.9.4's review: a program that coded the negative of every picture and said its error was 0
#     passed when its own figure was believed).
# The cases named p-... are judged by scripts/refs/h264_enc_ref.py instead, a whole encoder of its own: the slice drishti
# codes of a 96 x 80 piece of real footage (a picture of a JVT vector's output) must be the port's, bit for bit; and of the
# pp-... the slices of three pictures of a 64 x 48 piece, the second and third P.
# A source "raw:NAME" is tests/h264/enc/NAME.yuv.
# ---------------------------------------------------------------------------
TEST2 = 'testsrc2=size=%dx%d:rate=30'
NOISE = "nullsrc=size=%dx%d:rate=30,format=yuv420p,geq=lum='random(1)*256':cb='random(2)*256':cr='random(3)*256'"
ZERO = "color=size=%dx%d:rate=30,format=yuv420p,geq=lum='if(mod(X+Y*3+N,7),0,255)':cb='if(mod(X*Y,3),0,255)':cr=0"
FRACTAL = 'mandelbrot=size=%dx%d:rate=30:start_scale=0.4,format=yuv420p'
FLAT = 'color=c=0x406080:size=%dx%d:rate=30,format=yuv420p'
# a still fractal seen through a moving window (a fraction of a sample each way, by scaling), the same zooming, and one
# moving 22 and 13 samples a picture, past the edges of the window it came from
PAN = ("mandelbrot=size=1536x1024:rate=30:start_scale=0.5:end_scale=0.5:maxiter=300,crop=1200:800:x='40+n*9':y='30+n*5',"
       'scale=600:400:flags=bicubic,crop=%d:%d:60:40,format=yuv420p')
ZOOM = 'mandelbrot=size=%dx%d:rate=30:start_scale=0.6:end_scale=0.3:end_pts=40:maxiter=300,format=yuv420p'
# the same seen through a window that drops faster by 10 samples every picture, to 80; one that comes back to the same place
# every seventh picture, so that the picture seven before is the best reference
DROP = "mandelbrot=size=1024x768:rate=30:start_scale=0.5:end_scale=0.5:maxiter=300,crop=%d:%d:x=200:y='20+5*n*(n+1)',format=yuv420p"
CYCLE = "mandelbrot=size=1024x768:rate=30:start_scale=0.5:end_scale=0.5:maxiter=300,crop=%d:%d:x='20+97*mod(n\\,7)':y='200+31*mod(n\\,7)',format=yuv420p"
FAST = "mandelbrot=size=1024x768:rate=30:start_scale=0.5:end_scale=0.5:maxiter=300,crop=%d:%d:x='200+n*22':y='300-n*13',format=yuv420p"
ENC_CASES = [
    ('e-plain', TEST2, 176, 144, 3, 28, 0, '', '16'),
    ('e-i16', TEST2, 176, 144, 3, 28, 1, '', '16 m16'),
    ('e-i4', TEST2, 176, 144, 3, 28, 2, '', '16 4'),
    ('e-chroma', TEST2, 176, 144, 3, 28, 4, '', '16 mc'),
    ('e-all-q0', TEST2, 176, 144, 3, 0, 7, '', '16 4'),
    ('e-all-q10', FRACTAL, 176, 144, 3, 10, 7, '', '16 4'),
    ('e-all-q20', FRACTAL, 352, 288, 3, 20, 7, '', '16 4 m16 mc'),
    ('e-all-q30', FRACTAL, 352, 288, 3, 30, 7, '', '16 4 m16 mc'),
    ('e-all-q40', TEST2, 352, 288, 3, 40, 7, '', '16 4'),
    ('e-all-q51', TEST2, 352, 288, 3, 51, 7, '', '16 4'),
    ('e-every-qp', TEST2, 64, 48, 104, -1, 7, '', '16 4 pcm'),
    ('e-noise-q0', NOISE, 80, 64, 3, 0, 7, '', 'pcm'),
    ('e-noise-q17', NOISE, 80, 64, 3, 17, 7, '', '16 4 pcm'),
    ('e-noise-plain', NOISE, 80, 64, 3, 4, 0, '', 'pcm'),
    ('e-noise-q30', NOISE, 80, 64, 3, 30, 7, '', '4'),
    ('e-zero-samples', ZERO, 64, 64, 3, 0, 7, '', 'pcm'),
    ('e-flat', FLAT, 128, 96, 3, 24, 7, '', '16'),
    ('e-2x2', TEST2, 2, 2, 3, 20, 7, '', ''),
    ('e-16x16', TEST2, 16, 16, 3, 20, 7, '', ''),
    ('e-crop-34x18', TEST2, 34, 18, 3, 24, 7, '', ''),
    ('e-crop-354x290', TEST2, 354, 290, 3, 26, 7, '', '16 4'),
    ('e-tall-18x400', TEST2, 18, 400, 3, 24, 7, '', ''),
    ('e-wide-1022x30', TEST2, 1022, 30, 3, 24, 7, '', ''),
    ('e-no-deblock', TEST2, 176, 144, 3, 36, 7, '0 0 0', '16 4'),
    ('e-deblock-strong', TEST2, 176, 144, 3, 36, 7, '0 1 1 6 6', '16 4'),
    ('e-deblock-weak', TEST2, 176, 144, 3, 36, 7, '0 1 1 -6 -5', '16 4'),
    ('e-25fps', TEST2, 352, 288, 3, 34, 7, '25 1', '16 4'),
    ('e-ntsc', TEST2, 720, 480, 2, 34, 7, '30000 1001', '16 4'),
    ('e-120fps', TEST2, 176, 144, 3, 34, 7, '120 1', '16 4'),
    ('e-240fps', TEST2, 176, 144, 3, 34, 7, '240 1', '16 4'),
    ('e-1080p', TEST2, 1920, 1080, 2, 34, 7, '60 1', '16 4 m16 mc'),
    ('e-4096x2176', TEST2, 4096, 2176, 1, 40, 0, '', '16'),
    # pictures whose saturated blocks, rounded up, leave 16 bits inside the inverse transform (8.5.12.2's h): decoders
    # that compute in 16 bits, as that rule lets them, then show another sample than the reconstruction (0.9.4's review)
    ('e-range-q51', 'raw:range-32x16-qp51', 32, 16, 1, 51, 7, '', ''),
    ('e-range-q50', 'raw:range-32x16-qp50', 32, 16, 1, 50, 7, '0 0 0', ''),
    ('e-range-q50-plain', 'raw:range-32x16-qp50', 32, 16, 1, 50, 0, '0 0 0', ''),
    ('e-range-q49', 'raw:range-32x16-qp49', 32, 16, 1, 49, 7, '0 0 0', ''),
    ('e-range-q49-plain', 'raw:range-32x16-qp49', 32, 16, 1, 49, 0, '0 0 0', ''),
    # an Intra_4x4 macroblock and a P one that would win at 3215 and 3256 bits, past A.3.1's 3200: I_PCM each (0.9.8)
    ('e-over3200-i4', 'raw:over3200-i4-16x16-qp6', 16, 16, 1, 6, 7, '', 'pcm'),
    ('e-p-over3200', 'raw:over3200-p-16x16-q15-0', 16, 16, 2, 15, 63, '0 1 1 0 0 0 0 1 37', ''),
    # P pictures (0.9.5): motion alone, then each more the encoder may decide
    ('e-p-plain', TEST2, 176, 144, 6, 28, 8, '', '16 skip p16x16'),
    ('e-p-intra', TEST2, 176, 144, 5, 28, 15, '', '16 4 skip p16x16 quarter'),
    ('e-p-parts', TEST2, 176, 144, 5, 28, 31, '', 'skip p16x16 p16x8 p8x16 p8x8'),
    ('e-p-all-q28', TEST2, 352, 288, 5, 28, 63, '', '16 4 skip p16x16 p16x8 p8x16 p8x8 quarter cut'),
    ('e-p-q0', TEST2, 176, 144, 4, 0, 63, '', 'p16x16 p8x8 cut'),
    ('e-p-q12', PAN, 176, 144, 5, 12, 63, '', 'p16x16 p16x8 p8x16 p8x8 quarter cut'),
    ('e-p-q24', ZOOM, 352, 288, 5, 24, 63, '', '4 skip p16x16 p16x8 p8x16 p8x8 quarter cut'),
    ('e-p-q40', PAN, 352, 288, 6, 40, 63, '', 'skip p16x16 p8x8'),
    ('e-p-q51', TEST2, 352, 288, 5, 51, 63, '', 'skip p16x16'),
    ('e-p-every-qp', PAN, 64, 48, 104, -1, 63, '', 'pcm 4 skip p16x16 p16x8 p8x16 p8x8 quarter cut'),
    ('e-p-noise-q4', NOISE, 80, 64, 4, 4, 63, '', 'pcm'),
    ('e-p-noise-q20', NOISE, 80, 64, 4, 20, 63, '', 'p8x8 cut'),
    ('e-p-flat', FLAT, 128, 96, 20, 24, 63, '', 'skip'),
    ('e-p-keyint', TEST2, 176, 144, 14, 30, 63, '0 1 1 0 0 5 7', '16 4 skip p16x16 p8x8'),
    ('e-p-long', TEST2, 64, 64, 40, 34, 63, '', 'skip p16x16'),
    ('e-p-2x2', TEST2, 2, 2, 4, 20, 63, '', ''),
    ('e-p-crop-34x18', PAN, 34, 18, 6, 24, 63, '', 'p16x16'),
    ('e-p-crop-354x290', PAN, 354, 290, 4, 26, 63, '', 'p16x16 p8x8 quarter'),
    ('e-p-fast', FAST, 320, 192, 5, 26, 63, '', 'p16x16 skip'),
    ('e-p-no-deblock', TEST2, 176, 144, 5, 36, 63, '0 1 0', 'skip p16x16'),
    ('e-p-deblock-strong', PAN, 176, 144, 5, 36, 63, '0 1 1 6 6', 'skip p16x16'),
    ('e-p-deblock-weak', PAN, 176, 144, 5, 36, 63, '0 1 1 -6 -5', 'skip p16x16'),
    ('e-p-15fps-level1', FAST, 176, 144, 5, 30, 63, '15 1', 'p16x16'),
    ('e-p-1080p', TEST2, 1920, 1080, 4, 34, 63, '60 1', 'skip p16x16 p8x8'),
    # several references, key frames among them; level 6, the first at which small pictures meet the 16 vectors two
    # macroblocks may have from level 3.1 on
    ('e-p-refs2', PAN, 176, 144, 6, 26, 63, '0 1 1 0 0 0 0 2', 'p8x8 cut ref1 ref0'),
    ('e-p-refs4-keyint', TEST2, 176, 144, 13, 26, 63, '0 1 1 0 0 6 0 4', 'p8x8 cut ref1 ref0'),
    ('e-p-refs8', TEST2, 352, 288, 11, 30, 63, '0 1 1 0 0 0 0 8', 'p8x8 ref1 ref0'),
    ('e-p-refs3-noise', NOISE, 80, 64, 5, 24, 63, '0 1 1 0 0 0 0 3', 'p8x8 cut ref1'),
    ('e-p-level6', NOISE, 80, 64, 5, 22, 63, '200 1 1 0 0 0 0 2', 'p8x8 cut ref1'),
    ('e-p-level6-pan', PAN, 176, 144, 5, 16, 63, '240 1', 'p16x16 p8x8 cut'),
    ('e-p-refs3-force2', TEST2, 50, 78, 9, 24, 63, '0 1 1 0 0 0 2 3', 'p8x8 ref1'),
    ('e-p-refs8-force4', PAN, 80, 64, 16, 28, 63, '0 1 1 0 0 0 4 8', 'p8x8 ref1'),
    ('e-p-refs8-keyint3', TEST2, 64, 48, 12, 28, 63, '0 1 1 0 0 3 0 8', 'skip'),
    # streams that come up to each limit of the level, where an encoder that forgot it would pass it (0.9.5's review: no case
    # did). "moving:" is the second encoder's moving source (its seed, kind, motion, split)
    ('e-p-down64', DROP, 176, 144, 9, 26, 63, '15 1', 'down'),
    ('e-p-cycle', CYCLE, 176, 144, 16, 28, 63, '0 1 1 0 0 0 0 8', 'ref6'),
    ('e-p-720p-level31', TEST2, 1280, 720, 3, 24, 63, '30 1', 'pair16 p8x8 cut'),
    ('e-p-pair-level6', 'moving:60364 3 8 0 4', 48, 32, 4, 17, 63, '200 1 1 0 0 0 0 3', 'pair16 cut'),
    ('e-p-across', 'moving:60217 3 8 8 4', 32, 32, 4, 23, 63, '200 1', 'across cut'),
    ('e-p-across-refs3', 'moving:60424 3 -2 3 4', 16, 32, 4, 19, 63, '200 1 1 0 0 0 0 3', 'across cut'),
    ('e-p-rect', 'moving:60132 2 10 11 4', 48, 48, 3, 12, 63, '172 1', 'rect cut'),
    ('e-p-rect2', 'moving:60306 2 26 2 4', 48, 48, 3, 8, 63, '172 1', 'rect cut'),
    # a QP that jumps (picture k at ( QP + k * QPSTEP ) % 52), and what 16 bits may not hold in an Inter block (8.5.12)
    ('e-p-qp-jumps', TEST2, 176, 144, 8, 30, 63, '0 1 1 0 0 0 0 2 17', 'skip p16x16 p8x8'),
    ('e-p-qp-jumps2', PAN, 176, 144, 8, 22, 63, '0 1 1 0 0 0 0 1 29', 'p16x16 p8x8'),
    ('e-p-range-q51', 'raw:range-p-16x16-q51', 16, 16, 2, 0, 8, '0 1 1 0 0 0 0 1 51', ''),
    ('e-p-range-q50', 'raw:range-p-16x16-q50', 16, 16, 2, 0, 63, '0 1 1 0 0 0 0 1 50', ''),
]
# of each case: the stream's bytes, the luma and the chroma PSNR
ENC_QUALITY = {
    'e-plain': (12230, 43.10, 39.36), 'e-i16': (11063, 43.08, 39.36), 'e-i4': (10168, 43.17, 39.36),
    'e-chroma': (10813, 43.10, 39.54), 'e-all-q0': (26407, 85.80, 72.53), 'e-all-q10': (27631, 53.59, 52.95),
    'e-all-q20': (48087, 48.06, 46.80), 'e-all-q30': (26560, 39.85, 39.06), 'e-all-q40': (7479, 34.05, 34.44),
    'e-all-q51': (4445, 26.29, 32.10), 'e-every-qp': (119238, 27.72, 32.24), 'e-noise-q0': (23254, 77.95, 99.00),
    'e-noise-q17': (22398, 50.29, 50.84), 'e-noise-plain': (23254, 77.95, 99.00),
    'e-noise-q30': (12815, 32.24, 33.93), 'e-zero-samples': (18622, 48.80, 49.59), 'e-flat': (234, 99.00, 99.00),
    'e-2x2': (138, 99.00, 99.00), 'e-16x16': (768, 44.34, 41.99), 'e-crop-34x18': (1578, 40.82, 38.14),
    'e-crop-354x290': (18790, 47.60, 43.94), 'e-tall-18x400': (2817, 45.82, 42.59),
    'e-wide-1022x30': (4292, 52.16, 48.99), 'e-no-deblock': (5286, 35.03, 33.60),
    'e-deblock-strong': (5289, 31.27, 33.34), 'e-deblock-weak': (5289, 35.17, 33.70),
    'e-25fps': (11476, 39.55, 38.31), 'e-ntsc': (16696, 40.31, 39.53), 'e-120fps': (6178, 36.74, 35.72),
    'e-240fps': (6175, 36.74, 35.72), 'e-1080p': (68716, 41.03, 40.84), 'e-4096x2176': (100132, 37.74, 37.26),
    'e-range-q51': (37, 17.12, 99.00), 'e-range-q50': (84, 16.18, 99.00), 'e-range-q50-plain': (420, 57.16, 99.00),
    'e-range-q49': (92, 15.77, 99.00), 'e-range-q49-plain': (445, 25.87, 99.00), 'e-p-plain': (10310, 42.80, 38.72),
    'e-p-intra': (7766, 42.81, 38.95), 'e-p-parts': (6755, 42.74, 39.29), 'e-p-all-q28': (14599, 46.26, 42.04),
    'e-p-q0': (20469, 77.43, 70.48), 'e-p-q12': (45677, 50.70, 50.00), 'e-p-q24': (31226, 44.68, 43.16),
    'e-p-q40': (5187, 30.19, 29.95), 'e-p-q51': (1775, 26.25, 27.74), 'e-p-every-qp': (54559, 35.92, 34.71),
    'e-p-noise-q4': (30939, 79.20, 73.18), 'e-p-noise-q20': (25859, 42.52, 43.40), 'e-p-flat': (269, 99.00, 99.00),
    'e-p-keyint': (18464, 40.63, 37.97), 'e-p-long': (7769, 31.85, 30.62), 'e-p-2x2': (74, 99.00, 99.00),
    'e-p-crop-354x290': (30330, 41.01, 39.87), 'e-p-fast': (19665, 41.97, 40.29),
    'e-p-no-deblock': (3465, 34.83, 33.04), 'e-p-deblock-strong': (3371, 30.09, 29.52),
    'e-p-deblock-weak': (3302, 30.63, 29.69), 'e-p-15fps-level1': (6143, 39.27, 38.74),
    'e-p-refs2': (14510, 39.33, 37.83), 'e-p-refs4-keyint': (19141, 44.66, 40.90), 'e-p-refs8': (22998, 44.13, 40.88),
    'e-p-refs3-noise': (27181, 38.47, 39.06), 'e-p-level6': (29760, 40.51, 40.85),
    'e-p-level6-pan': (36057, 47.70, 46.89), 'e-p-crop-34x18': (1913, 38.09, 38.02),
    'e-p-refs3-force2': (3160, 43.25, 40.40), 'e-p-refs8-force4': (11339, 35.23, 34.23),
    'e-p-refs8-keyint3': (3772, 39.96, 37.28), 'e-p-1080p': (87530, 41.22, 40.40),
    'e-p-down64': (14741, 41.97, 40.09), 'e-p-cycle': (16551, 42.57, 41.12),
    'e-p-720p-level31': (81292, 51.21, 49.02), 'e-p-pair-level6': (7845, 42.82, 45.48),
    'e-p-across': (3884, 38.21, 39.17), 'e-p-across-refs3': (2417, 40.83, 43.14), 'e-p-rect': (1601, 54.14, 51.81),
    'e-p-rect2': (2321, 55.61, 55.48), 'e-p-qp-jumps': (12439, 36.57, 33.72), 'e-p-qp-jumps2': (40181, 38.12, 34.66),
    'e-p-range-q51': (426, 16.30, 99.00), 'e-p-range-q50': (434, 28.40, 99.00),
    'e-over3200-i4': (416, 49.27, 49.81), 'e-p-over3200': (812, 65.68, 66.19),
    'r-vbr-foreman': (56215, 42.43, 48.67), 'r-vbr-mobile': (180284, 35.04, 39.48),
    'r-vbr-untold': (199340, 36.20, 40.31), 'r-vbr-scenes': (112485, 31.45, 38.00),
    'r-vbr-keyint': (74664, 43.98, 49.23), 'r-vbr-refs3': (36732, 43.48, 45.48),
    'r-vbr-intra': (187582, 35.28, 39.88), 'r-vbr-range': (11455, 29.61, 31.93),
    'r-vbr-plenty': (59062, 54.14, 50.69), 'r-cbr': (58278, 42.80, 49.01), 'r-cbr-scenes': (108653, 32.45, 38.60),
    'r-cbr-starved': (2745, 13.01, 24.77), 'r-cbr-keyint': (226000, 36.12, 40.44), 'r-cq': (20554, 39.62, 45.57),
    'r-cq-bound': (49948, 32.20, 37.47), 'r-level1-noise': (37331, 11.08, 10.80),
    'r-level1-grey': (40030, 10.80, 11.56), 'r-level31-burst': (846412, 42.76, 41.55),
    'r-cbr-short': (15725, 29.31, 34.31), 'r-level1-tight': (43257, 10.90, 11.76), 'r-cbr-key': (71653, 30.08, 38.07),
    'r-cbr-key-top': (36799, 28.84, 36.74), 'r-level1-cq': (37331, 11.08, 10.80),
    'r-level1-cbr': (37331, 11.08, 10.80), 'r-level1-first': (31259, 13.27, 12.79), 'm-2x2': (107, 99.00, 99.00),
    'm-2x6': (192, 38.82, 37.18), 'm-2x16': (228, 22.60, 46.37), 'm-2x18': (83, 21.57, 38.59),
    'm-2x48': (552, 60.75, 50.92), 'm-2x50': (346, 49.64, 45.59), 'm-2x66': (782, 30.69, 34.99),
    'm-2x290': (3359, 13.27, 15.82), 'm-4x2': (145, 50.93, 55.12), 'm-4x6': (498, 53.18, 57.16),
    'm-4x16': (119, 23.01, 29.02), 'm-4x18': (306, 52.44, 47.46), 'm-4x48': (461, 40.08, 40.55),
    'm-4x50': (196, 31.34, 30.51), 'm-4x66': (733, 10.87, 11.59), 'm-4x290': (308, 46.36, 45.90),
    'm-14x2': (513, 39.75, 39.45), 'm-14x6': (91, 15.80, 29.19), 'm-14x16': (708, 51.84, 51.46),
    'm-14x18': (147, 22.10, 28.94), 'm-14x48': (1464, 29.69, 32.08), 'm-14x50': (256, 10.44, 7.97),
    'm-14x66': (2394, 53.76, 56.97), 'm-14x290': (285, 51.19, 46.48), 'm-16x2': (75, 34.65, 31.44),
    'm-16x6': (1031, 54.49, 54.53), 'm-16x16': (146, 25.00, 31.74), 'm-16x18': (413, 33.13, 33.17),
    'm-16x48': (552, 11.79, 11.63), 'm-16x50': (1542, 33.67, 38.92), 'm-16x66': (2031, 26.07, 33.90),
    'm-16x290': (106, 27.00, 35.33), 'm-18x2': (1090, 51.84, 60.68), 'm-18x6': (289, 30.11, 31.52),
    'm-18x16': (1045, 37.50, 35.31), 'm-18x18': (1249, 48.15, 50.14), 'm-18x48': (815, 39.64, 44.43),
    'm-18x50': (2081, 36.27, 41.19), 'm-18x66': (456, 28.70, 32.89), 'm-18x290': (1864, 44.36, 43.38),
    'm-30x2': (504, 39.88, 44.91), 'm-30x6': (776, 31.90, 32.53), 'm-30x16': (469, 16.22, 16.79),
    'm-30x18': (369, 21.18, 31.33), 'm-30x48': (1959, 32.01, 38.83), 'm-30x50': (336, 35.16, 34.77),
    'm-30x66': (401, 21.38, 25.51), 'm-30x290': (43807, 72.75, 73.72), 'm-32x2': (326, 33.32, 39.60),
    'm-32x6': (215, 10.27, 8.63), 'm-32x16': (987, 26.03, 33.78), 'm-32x18': (1456, 27.45, 35.87),
    'm-32x48': (2069, 29.56, 33.75), 'm-32x50': (285, 22.93, 26.65), 'm-32x66': (10475, 69.62, 99.00),
    'm-32x290': (1452, 35.52, 37.81), 'm-34x2': (524, 17.07, 17.83), 'm-34x6': (1330, 35.14, 39.99),
    'm-34x16': (1000, 32.68, 39.53), 'm-34x18': (144, 20.17, 27.09), 'm-34x48': (418, 22.10, 24.94),
    'm-34x50': (9737, 25.47, 31.88), 'm-34x66': (366, 30.34, 38.71), 'm-34x290': (2495, 55.38, 49.61),
    'm-62x2': (144, 29.80, 33.76), 'm-62x6': (1178, 44.76, 47.37), 'm-62x16': (489, 21.59, 28.01),
    'm-62x18': (2128, 47.60, 46.57), 'm-62x48': (1169, 11.39, 10.90), 'm-62x50': (204, 21.91, 33.26),
    'm-62x66': (10517, 34.73, 37.01), 'm-62x290': (2561, 53.14, 47.09), 'm-98x2': (185, 20.01, 30.77),
    'm-98x6': (536, 31.94, 29.34), 'm-98x16': (274, 25.50, 25.86), 'm-98x18': (9062, 42.60, 46.69),
    'm-98x48': (4725, 52.70, 58.82), 'm-98x50': (11825, 28.16, 36.80), 'm-98x66': (599, 26.51, 26.87),
    'm-98x290': (34780, 40.84, 40.75), 'm-130x2': (1154, 22.54, 33.08), 'm-130x6': (140, 25.52, 28.13),
    'm-130x16': (1135, 23.69, 31.45), 'm-130x18': (3154, 49.58, 51.83), 'm-130x48': (13361, 25.23, 33.49),
    'm-130x50': (622, 26.64, 26.41), 'm-130x66': (12110, 29.47, 32.07), 'm-130x290': (152184, 27.56, 29.37),
    'm-354x2': (520, 28.56, 33.28), 'm-354x6': (6625, 32.45, 35.36), 'm-354x16': (658, 29.79, 30.10),
    'm-354x18': (4645, 42.59, 38.34), 'm-354x48': (3443, 37.36, 35.24), 'm-354x50': (15852, 27.57, 31.09),
    'm-354x66': (110313, 29.45, 31.06), 'm-354x290': (43445, 57.17, 53.78),
}
# Table A-1: level_idc, MaxMBPS, MaxFS, MaxDpbMbs, MaxVmvR, MaxMvsPer2Mb (0: none); and Table A-3's MaxSubMbRectSize, 576
# up to level 3, none after
LEVELS = [(10, 1485, 99, 396, 64, 0), (11, 3000, 396, 900, 128, 0), (12, 6000, 396, 2376, 128, 0),
          (13, 11880, 396, 2376, 128, 0), (20, 11880, 396, 2376, 128, 0), (21, 19800, 792, 4752, 256, 0),
          (22, 20250, 1620, 8100, 256, 0), (30, 40500, 1620, 8100, 256, 32), (31, 108000, 3600, 18000, 512, 16),
          (32, 216000, 5120, 20480, 512, 16), (40, 245760, 8192, 32768, 512, 16), (41, 245760, 8192, 32768, 512, 16),
          (42, 522240, 8704, 34816, 512, 16), (50, 589824, 22080, 110400, 512, 16), (51, 983040, 36864, 184320, 512, 16),
          (52, 2073600, 36864, 184320, 512, 16), (60, 4177920, 139264, 696320, 8192, 16),
          (61, 8355840, 139264, 696320, 8192, 16), (62, 16711680, 139264, 696320, 8192, 16)]


def lowest_level(w, h, num, den, nref=0, bps=0):
    """A.3.1 a, b, e, f and h, and i for a stream of bps bits a second: the frame size, each side, between pictures Max( PicSizeInMbs / MaxMBPS, fR ), fR 1 / 172 s
    and from level 6 on 1 / 300, and the decoded picture buffer's nref frames."""
    wm, hm = (w + 15) // 16, (h + 15) // 16
    for idc, mbps, fs, dpb, _, _ in LEVELS:
        if (wm * hm <= fs and max(wm, hm) ** 2 <= 8 * fs and wm * hm * num <= mbps * den
                and num <= (300 if idc >= 60 else 172) * den and nref * wm * hm <= dpb
                and bps <= load_rate_port().H264_LEVELS[idc][1] * 1000):
            return idc
    return None


class Motion:
    """The motion vectors of a P picture of one slice, from its macroblock types, reference indices and differences
    (8.4.1.1, 8.4.1.3), macroblock by macroblock in order."""
    PARTS = {0: [(0, 0, 16, 16)], 1: [(0, 0, 16, 8), (0, 8, 16, 8)], 2: [(0, 0, 8, 16), (8, 0, 8, 16)]}
    SUBS = {0: [(0, 0, 8, 8)], 1: [(0, 0, 8, 4), (0, 4, 8, 4)], 2: [(0, 0, 4, 8), (4, 0, 4, 8)],
            3: [(0, 0, 4, 4), (4, 0, 4, 4), (0, 4, 4, 4), (4, 4, 4, 4)]}

    def __init__(self, wm):
        self.wm, self.at, self.grid = wm, 0, {}   # the 4x4 blocks decided, by place: None (Intra) or ( refIdx, mv )

    def near(self, x, y, right=0):
        """The block holding luma sample ( x, y ): False when it is not available, (-1, (0, 0)) for an Intra one."""
        if x < 0 or x >= self.wm * 16 or (x // 4, y // 4) not in self.grid:
            return False
        return self.grid[(x // 4, y // 4)]

    def predict(self, x, y, w, ref, shape=None, part=0):
        mx, my = self.at % self.wm * 16, self.at // self.wm * 16
        a, b, c = self.near(mx + x - 1, my + y), self.near(mx + x, my + y - 1), self.near(mx + x + w, my + y - 1)
        if not c:
            c = self.near(mx + x - 1, my + y - 1)
        one = {('wide', 0): b, ('wide', 1): a, ('tall', 0): a, ('tall', 1): c}.get((shape, part))
        if one and one[0] == ref:
            return one[1]
        if not b and not c and a:
            b = c = a
        three = [n or (-1, (0, 0)) for n in (a, b, c)]
        same = [n for n in three if n[0] == ref]
        if len(same) == 1:
            return same[0][1]
        return tuple(sorted(n[1][k] for n in three)[1] for k in (0, 1))

    def put(self, x, y, w, h, what):
        mx, my = self.at % self.wm * 4, self.at // self.wm * 4
        for j in range(y // 4, (y + h) // 4):
            for i in range(x // 4, (x + w) // 4):
                self.grid[(mx + i, my + j)] = what

    def skip(self):
        mx, my = self.at % self.wm * 16, self.at // self.wm * 16
        a, b = self.near(mx - 1, my), self.near(mx, my - 1)
        mv = (0, 0)
        if a and b and (0, (0, 0)) not in (a, b):
            mv = self.predict(0, 0, 16, 0)
        self.put(0, 0, 16, 16, (0, mv))
        self.at += 1
        return [mv], 0

    def intra(self):
        self.put(0, 0, 16, 16, (-1, (0, 0)))
        self.at += 1
        return [], 0

    def inter(self, mbt, subs, refs, mvds):
        """Its vectors, and the largest ( xIntmax - xIntmin + 6 ) * ( yIntmax - yIntmin + 6 ) of a sub-macroblock of more
        than one partition (A.3.3 f)."""
        parts = []
        if mbt < 3:
            for k, (x, y, w, h) in enumerate(self.PARTS[mbt]):
                parts.append((x, y, w, h, refs[k] if refs else 0, (None, 'wide', 'tall')[mbt], k, None))
        else:
            for q in range(4):
                for x, y, w, h in self.SUBS[subs[q]]:
                    parts.append((q % 2 * 8 + x, q // 2 * 8 + y, w, h, refs[q] if refs else 0, None, 0, q if subs[q] else None))
        out, spans = [], {}
        for (x, y, w, h, ref, shape, part, q), d in zip(parts, zip(mvds[::2], mvds[1::2])):
            p = self.predict(x, y, w, ref, shape, part)
            mv = (p[0] + d[0], p[1] + d[1])
            self.put(x, y, w, h, (ref, mv))
            out.append(mv)
            if q is not None:
                spans.setdefault(q, []).append((x + (mv[0] >> 2), x + w - 1 + (mv[0] >> 2), y + (mv[1] >> 2),
                                                y + h - 1 + (mv[1] >> 2)))
        rect = [(max(v[1] for v in s) - min(v[0] for v in s) + 6) * (max(v[3] for v in s) - min(v[2] for v in s) + 6)
                for s in spans.values()]
        if len(mvds) != 2 * len(parts):
            return None, 0
        self.at += 1
        return out, max(rect + [0])


P_KINDS = ('p16x16', 'p16x8', 'p8x16', 'p8x8', 'p8x8')


def enc_rules(path, wm):
    """A.2.1, A.3.1 and A.3.3 over drishti's trace of a stream of pictures wm macroblocks wide: ( what its macroblocks are,
    None ), or ( None, the rule broken ). What they are: the number of each kind, the prediction modes seen, Intra_16x16's
    and chroma's, and how many motion vectors were of quarter samples."""
    kinds = {'16': 0, '4': 0, 'pcm': 0, 'skip': 0, 'p16x16': 0, 'p16x8': 0, 'p8x16': 0, 'p8x8': 0, 'i16 modes': set(),
             'chroma modes': set(), 'quarter': 0, 'cut': 0, 'ref1': 0, 'ref6': 0, 'ref0': 0, 'pair': 0, 'pair16': 0, 'across': 0,
             'rect': 0, 'down': 0}
    slices = ended = 0
    level = slice_type = None
    said = [15, 15]           # log2_max_mv_length_horizontal, _vertical (E.2.1)
    motion = before = None    # the P picture's Motion; the last macroblock's number of vectors
    mb = None                 # the macroblock being read: where it begins, its mb_type, sub_mb_types, ref_idxs, mvds

    def judge(got):
        """The vectors and the rectangle of the macroblock just whole."""
        nonlocal before
        mvs, rect = got
        if mvs is None:
            return 'a macroblock with another number of vectors than its type has'
        _, _, _, _, vmax, per2 = next(v for v in LEVELS if v[0] == level)
        for mv in mvs:
            if any(not -(1 << said[k]) <= mv[k] < 1 << said[k] for k in (0, 1)):
                return 'a motion vector of %s quarter samples where the VUI says 2^%d and 2^%d at most' % (mv, *said)
            if not -4 * vmax <= mv[1] < 4 * vmax or not -8192 <= mv[0] < 8192:
                return 'a motion vector of %s quarter samples at level %d' % (mv, level)
            kinds['quarter'] += (mv[0] | mv[1]) & 1
            kinds['down'] += abs(mv[1]) >= 4 * vmax - 8
        if per2 and before is not None and before + len(mvs) > per2:
            return '%d motion vectors in two macroblocks at level %d' % (before + len(mvs), level)
        if level <= 30 and rect > 576:
            return 'a sub-macroblock that reads %d samples at level %d' % (rect, level)
        pair = (before or 0) + len(mvs)
        kinds['pair'] += pair >= 15
        kinds['pair16'] += pair == 16
        kinds['across'] += pair >= 13 and motion is not None and motion.at == 1   # (the first macroblock of a picture)
        kinds['rect'] += rect > 500
        before = len(mvs)
        return None

    def finish(pos):
        """The macroblock being read ends at bit pos."""
        nonlocal mb
        if mb is None:
            return None
        at, mbt, subs, refs, mvds = mb
        mb = None
        if pos - at > 3200:
            return 'a macroblock of %d bits' % (pos - at)
        if mbt is None:
            return judge(motion.intra() if motion else ([], 0))
        return judge(motion.inter(mbt, subs, refs, mvds))
    with open(path) as f:
        for line in f:
            why = None
            if line.startswith('#'):
                if line.startswith('# data'):
                    slices += 1
                    motion = Motion(wm) if slice_type % 5 == 0 else None
                if line.startswith('# end'):
                    ended += 1
                    why = finish(int(line.split()[2]))   # the stop bit: where the slice's last macroblock ends
                if why:
                    return None, why
                continue
            pos, name, val = line.split()
            pos, val = int(pos), int(val)
            if name == 'level_idc':
                level = val
            elif name in ('log2_max_mv_length_horizontal', 'log2_max_mv_length_vertical'):
                said[name.endswith('vertical')] = val
            elif name == 'slice_type':
                slice_type = val
            elif name == 'mb_skip_run':
                why = finish(pos)
                kinds['skip'] += val
                for _ in range(val):
                    why = why or judge(motion.skip())
            elif name == 'mb_type':
                why = finish(pos)
                if motion and val < 5:
                    mb = (pos, val, [], [], [])
                    kinds[P_KINDS[val]] += 1
                    kinds['ref0'] += val == 4
                else:
                    mb = (pos, None, [], [], [])
                    val -= 5 if motion else 0
                    kinds['4' if val == 0 else 'pcm' if val == 25 else '16'] += 1
                    if 0 < val < 25:
                        kinds['i16 modes'].add((val - 1) % 4)
            elif name in ('sub_mb_type', 'ref_idx', 'mvd'):
                mb[{'sub_mb_type': 2, 'ref_idx': 3, 'mvd': 4}[name]].append(val)
                kinds['cut'] += name == 'sub_mb_type' and val > 0
                kinds['ref1'] += name == 'ref_idx' and val > 0
                kinds['ref6'] += name == 'ref_idx' and val == 6
            elif name == 'intra_chroma_pred_mode':
                kinds['chroma modes'].add(val)
            elif name == 'mb_qp_delta' and val != 0:
                why = 'an mb_qp_delta of %d: every macroblock is asked for at the picture\'s QP' % val
            elif name == 'coeff_level' and abs(val) > 2063:
                why = 'a level of %d, past level_prefix 15' % val
            elif name in ('pcm_sample_luma', 'pcm_sample_chroma') and val == 0:
                why = 'an I_PCM sample of 0'
            if why:
                return None, why
    if slices == 0 or ended != slices:
        return None, '%d of %d slices read to their end' % (ended, slices)
    return kinds, None


SQUARE = [i * i for i in range(256)] + [(i - 511) ** 2 for i in range(256, 511)]   # of -255 .. 255, as a list index


def plane_psnr(a, b, frames, w, h):
    """( the luma PSNR, the chroma PSNR, the squared errors of Y, U and V ) of two raw 4:2:0 clips, measured here."""
    ysize, csize = w * h, (w // 2) * (h // 2)
    err = [0, 0, 0]
    at = 0
    for _ in range(frames):
        for p, n in ((0, ysize), (1, csize), (2, csize)):
            err[p] += sum(map(SQUARE.__getitem__, map(int.__sub__, a[at:at + n], b[at:at + n])))
            at += n

    def db(e, n):
        return 99.0 if e == 0 else 10 * math.log10(65025 * n / e)
    return db(err[0], frames * ysize), db(err[1] + err[2], 2 * frames * csize), err


def run_bounded(cmd, cwd, most):
    """The command run in cwd, with at most `most` bytes of address space when most is not 0: the kernel refuses it more."""
    def bound():
        if most:
            resource.setrlimit(resource.RLIMIT_AS, (most, most))
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT,
                          preexec_fn=bound)


def ffmpeg_complaints(said):
    """What ffmpeg says at -v warning of a stream it decodes to raw pictures, but for two warnings about its own output, not
    the stream: the raw encoder's of a bitrate a few samples a second make, and the raw muxer's of timestamps two pictures
    share in its time base at 120 pictures a second and more."""
    out, own = [], False
    for line in said.strip().splitlines():
        if re.match(r'\s*Last message repeated \d+ times', line) and own:
            continue
        own = re.match(r'\[vost#0:0/rawvideo @ \w+\] \[enc:rawvideo @ \w+\] The bitrate parameter is set too low\.', line) or re.match(
            r'\[rawvideo @ \w+\] Application provided invalid, non monotonically increasing dts to muxer in stream 0: ', line)
        if not own:
            out.append(line)
    return '\n'.join(out)


def spec_text(sec, name):
    """None when the standard's text, from which the ports read their tables, is there and is the pinned one; or the
    verdict on a case that needs it (scripts/h264-spec-text.py makes it)."""
    spec = importlib.util.spec_from_file_location('h264_spec_text', os.path.join(ROOT, 'scripts', 'h264-spec-text.py'))
    text = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(text)
    why = text.missing()
    if why is None:
        return None
    if why[0] == 'missing':
        return (sec, name, 'SKIPPED', why[1])
    return (sec, name, 'REGRESSED', 'cannot judge: ' + why[1])


def load_port():
    """scripts/refs/h264_enc_ref.py, the second encoder."""
    spec = importlib.util.spec_from_file_location('h264_enc_ref', os.path.join(ROOT, 'scripts', 'refs', 'h264_enc_ref.py'))
    port = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(port)
    return port


# ---------------------------------------------------------------------------
# Rate control (0.9.7): drishti's encoder with a target. Each stream goes through all an enc case does (three decoders, the
# headers, the rules no decoder checks), and then:
#   * scripts/refs/rc_ref.py's controller, run over the stream's own sizes and what the driver says of the attempts no
#     stream shows, comes to the QP of every picture, to every attempt given up, and to every picture coded bare;
#   * the same pictures coded at those QPs, with no target, give the same bytes: nothing of an attempt given up is left in
#     the stream (a stream with a bare picture has no such twin);
#   * the level's limits on bits hold, by hrd_rules: the spec's times in exact fractions, not the encoder's bucket;
#   * H264ENC_RC_CBR's buffer never runs dry, but at a key frame at the range's top and the bare pictures that pay for it; H264ENC_RC_CQ codes nothing below its floor; no QP leaves the range;
#   * the target is met within the case's own limit, or, where the case says it is out of reach, the QP says so;
#   * the case does what it is there for (`want`: recode, bare, grey, a scene of each).
# ( name, source, w, h, frames, qp, decide, more, want as an enc case's, how far the bits may be from the target in %, what
# must have happened ). more: FPSN FPSD DEBLOCK ALPHA BETA KEYINT FORCE REFS QPSTEP RC BPS BUFMS INITMS QMIN QMAX LEFT.
# ---------------------------------------------------------------------------
RC_VBR, RC_CBR, RC_CQ = 1, 2, 3
RATE_CASES = [
    ('r-vbr-foreman', 'cut:CI1_FT_B 0 96 64', 176, 144, 90, 26, 255, '30 1 1 0 0 0 0 0 0 1 150000 0 0 0 51 1', 'P', 1.0, ''),
    ('r-vbr-mobile', 'cut:CVWP1_TOSHIBA_E 0 96 64', 176, 144, 90, 26, 255, '25 1 1 0 0 0 0 0 0 1 400000 0 0 0 51 1', 'P', 1.0, ''),
    ('r-vbr-untold', 'cut:HCBP2_HHI_A 0 80 48', 176, 144, 150, 26, 255, '30000 1001 1 0 0 0 0 0 0 1 300000 0 0 0 51 0', 'P', 8.0, ''),
    ('r-vbr-scenes', 'scenes', 176, 144, 90, 26, 255, '30 1 1 0 0 0 0 0 0 1 300000 0 0 0 51 1', 'P', 3.0, ''),
    ('r-vbr-keyint', 'cut:CI1_FT_B 60 128 96', 176, 144, 90, 26, 255, '30 1 1 0 0 24 0 0 0 1 200000 0 0 0 51 1', 'P', 2.0, ''),
    ('r-vbr-refs3', 'cut:HCBP2_HHI_A 100 128 96', 96, 80, 48, 26, 255, '15 1 1 0 0 0 0 3 0 1 90000 0 0 0 51 1', 'P', 3.0, ''),
    ('r-vbr-intra', 'cut:HCBP2_HHI_A 0 80 48', 176, 144, 30, 26, 7, '10 1 1 0 0 0 0 0 0 1 500000 0 0 0 51 1', '4', 2.0, ''),
    ('r-vbr-range', 'cut:CVWP1_TOSHIBA_E 30 32 32', 96, 80, 40, 26, 255, '30 1 1 0 0 0 0 0 0 1 60000 0 0 20 34 1', 'P', None, 'top'),
    ('r-vbr-plenty', TEST2, 96, 80, 40, 26, 255, '30 1 1 0 0 0 0 0 0 1 1900000 0 0 12 51 1', 'P', None, 'bottom'),
    # (untold, so that its plan is the buffer's length and its stream none of VBR's)
    ('r-cbr', 'cut:CI1_FT_B 0 96 64', 176, 144, 90, 26, 255, '30 1 1 0 0 0 0 0 0 2 150000 1500 1000 0 51 0', 'P', 12.0, ''),
    # (key frames the buffer cannot hold: coded again up to the range's top, and there kept)
    ('r-cbr-key', 'scenes', 176, 144, 60, 26, 255, '30 1 1 0 0 12 0 0 0 2 300000 250 200 0 51 1', 'P', None, 'recode keycode'),
    ('r-cbr-key-top', 'scenes', 176, 144, 60, 26, 255, '30 1 1 0 0 12 0 0 0 2 150000 250 200 0 40 1', 'P', None, 'recode keylate'),
    ('r-cbr-scenes', 'scenes', 176, 144, 90, 26, 255, '30 1 1 0 0 0 0 0 0 2 300000 250 200 0 51 1', 'P', 8.0, 'recode'),
    ('r-cbr-starved', 'scenes', 176, 144, 60, 26, 255, '30 1 1 0 0 0 0 0 0 2 9000 500 500 0 51 0', 'P', None, 'recode bare top'),
    ('r-cbr-keyint', 'cut:CVWP1_TOSHIBA_E 0 96 64', 176, 144, 90, 26, 255, '25 1 1 0 0 25 0 0 0 2 500000 1000 500 0 51 0', 'P', 8.0, ''),
    # (a tenth of a second: learning a recoded picture's own size, this one stuck at a fifth of its target, 0.9.7's review)
    ('r-cbr-short', 'cut:CVWP1_TOSHIBA_E 0 96 64', 96, 80, 60, 26, 255, '30 1 1 0 0 0 0 0 0 2 64000 100 100 0 51 0', 'P', 8.0, ''),
    ('r-cq', 'cut:CI1_FT_B 0 96 64', 176, 144, 60, 30, 255, '30 1 1 0 0 0 0 0 0 3 2000000 0 0 0 51 1', 'P', None, 'floor'),
    ('r-cq-bound', 'cut:HCBP2_HHI_A 0 80 48', 176, 144, 60, 24, 255, '30 1 1 0 0 0 0 0 0 3 200000 0 0 0 51 1', 'P', 2.0, ''),
    # the level's limits: noise at level 1's MaxBR, P pictures and all intra; a burst of it after flat pictures, whose
    # unspent bits the plan would give it, past MinCR's limit at 60 pictures a second
    ('r-level1-noise', NOISE, 176, 144, 40, 26, 255, '15 1 1 0 0 0 0 0 0 1 64000 0 0 0 40 1', '', None, 'recode past'),
    # (in the other two modes as well)
    ('r-level1-cq', NOISE, 176, 144, 40, 20, 255, '15 1 1 0 0 0 0 0 0 3 64000 0 0 0 40 1', '', None, 'recode past'),
    ('r-level1-cbr', NOISE, 176, 144, 40, 20, 255, '15 1 1 0 0 0 0 0 0 2 64000 0 0 0 40 1', '', None, 'recode past'),
    # (the first access unit's own limit, A.3.1 c)
    ('r-level1-first', NOISE, 80, 64, 20, 26, 255, '15 1 1 0 0 0 0 0 0 1 64000 0 0 0 20 1', '', None, 'recode'),
    ('r-level1-grey', NOISE, 176, 144, 40, 26, 7, '15 1 1 0 0 0 0 0 0 1 64000 0 0 0 51 1', '', None, 'recode bare'),
    # (bare key frames of 400 bits, most of them parameter sets, where item i's share is 387 and item j's 465)
    ('r-level1-tight', NOISE, 48, 48, 300, 26, 7, '165 1 1 0 0 0 0 0 0 1 300 0 0 0 51 1', '', None, 'bare'),
    ('r-level31-burst', 'burst:1 40', 640, 240, 46, 26, 255, '60 1 1 0 0 0 0 0 0 1 13000000 0 0 0 51 1', '', None, 'recode mincr'),
]


def load_rate_port():
    """scripts/refs/rc_ref.py, the controller and Table A-1's limits on bits."""
    if 'rc_ref' not in PORTS:
        spec = importlib.util.spec_from_file_location('rc_ref', os.path.join(ROOT, 'scripts', 'refs', 'rc_ref.py'))
        PORTS['rc_ref'] = importlib.util.module_from_spec(spec)
        sys.path.insert(0, os.path.join(ROOT, 'scripts', 'refs'))
        spec.loader.exec_module(PORTS['rc_ref'])
    return PORTS['rc_ref']


def rate_port_case(name):
    """rc_ref.py --h264: Table A-1 as the spec's text prints it, the model from its curves; and the answers it prints are the
    ones tests/h264_rate.tcyr asserts."""
    if not ONLY.search(name):
        return None
    why = spec_text('rate', name)   # (Table A-1 is read from the spec)
    if why:
        return why
    r = subprocess.run([sys.executable, '-P', os.path.join(ROOT, 'scripts', 'refs', 'rc_ref.py'), '--h264'], capture_output=True,
                       text=True, timeout=300)
    if r.returncode != 0:
        return ('rate', name, 'REGRESSED', 'rc_ref.py --h264 exits %d: %s' % (r.returncode, r.stderr[-200:]))
    if 'NOT CHECKED' in r.stdout:
        return ('rate', name, 'REGRESSED', 'cannot judge: rc_ref.py --h264 did not read Table A-1')
    with open(os.path.join(ROOT, 'tests', 'h264_rate.tcyr')) as f:
        suite = f.read()
    lost = [d for d in re.findall(r'digest (\d{4,})', r.stdout) if d not in suite]
    scales = [m for m in re.findall(r'scales (-?\d+) (-?\d+), off', r.stdout) if '%s, %s,' % m not in suite]
    if lost or scales:
        return ('rate', name, 'REGRESSED', 'the suite asserts other answers than the port prints: %s' % (lost + scales))
    return ('rate', name, 'MATCHED', 'Table A-1 as the spec prints it, the model as its curves give it, the suite\'s answers the port\'s')


PORTS = {}
# What a rate-controlled case's encoder takes from the global allocator once its references have settled (bytes): the working
# memory of more attempts, or larger ones, than any picture before. Nothing in the cases not named.
RATE_KEPT = {
    'r-vbr-scenes': 65552, 'r-cbr-key': 65552, 'r-cbr-scenes': 65552, 'r-level31-burst': 3357208,
}
SCENES = (('CI1_FT_B', 96, 64), ('CVWP1_TOSHIBA_E', 96, 64), ('HCBP2_HHI_A', 80, 48))   # three clips and a corner of each


def rate_source(source, w, h, frames, path):
    """frames pictures of w x h into path: 'cut:VECTOR k x y', the piece at ( x, y ) of a vector's pictures from the k-th on;
    'scenes', pieces of three vectors by turns, 12, 7, 9, 15 and 5 pictures of each; 'burst:SEED N', N flat pictures and
    then noise. None, or what went wrong ('skip...' for a vector that cannot be had)."""
    if source.startswith('burst:'):
        seed, flat = map(int, source[6:].split())
        rng = random.Random(seed)
        with open(path, 'wb') as f:
            for k in range(frames):
                f.write(bytes([100]) * (w * h * 3 // 2) if k < flat else rng.randbytes(w * h * 3 // 2))
        return None
    if source == 'scenes':
        runs, k, i = [], 0, 0
        while k < frames:
            n = min((12, 7, 9, 15, 5)[i % 5], frames - k)
            runs.append((*SCENES[i % 3], k, n))
            k, i = k + n, i + 1
    else:
        vec, k, x, y = source[4:].split()
        runs = [(vec, int(x), int(y), int(k), frames)]
    with open(path, 'wb') as out:
        for vec, x, y, k, n in runs:
            v = next(v for v in load_manifest() if v.name == vec)
            z, why = fetch(v)
            if z is None:
                return why
            size = v.w * v.h * 3 // 2
            with zipfile.ZipFile(z) as zf, zf.open(v.yuv) as f:
                f.seek(k * size)
                for _ in range(n):
                    pic, at = f.read(size), 0
                    for s in (1, 2, 2):
                        pw = v.w // s
                        for r in range(y // s, (y + h) // s):
                            out.write(pic[at + r * pw + x // s:at + r * pw + (x + w) // s])
                        at += pw * (v.h // s)
    return None


def access_units(stream):
    """Each access unit of an Annex B stream of one-slice pictures: ( all its bits, its VCL NAL units' bits, the sum of its
    NumBytesInNALunit, whether it is an IDR one )."""
    out, begun = [], False
    at = [m.start() for m in re.finditer(b'\x00\x00\x01', stream)] + [len(stream)]
    for a, b in zip(at, at[1:]):
        if b < len(stream) and stream[b - 1] == 0:
            b -= 1                                      # the next start code's zero_byte
        zero = a > 0 and stream[a - 1] == 0
        kind, size = stream[a + 3] & 31, b - a - 3
        if not begun:
            out.append([0, 0, 0, False])
        begun = kind not in (1, 5)
        au = out[-1]
        au[0] += 8 * (size + 3 + zero)
        au[2] += size
        if kind in (1, 5):
            au[1] += 8 * size
            au[3] = kind == 5
    return [tuple(au) for au in out]


def hrd_rules(stream, level, mbs, num, den):
    """None when the stream keeps the level's limits on bits at num / den pictures a second, else the first it breaks:
    A.3.1 c and d; i and j through the hypothetical reference decoder of Annex C, for the VCL NAL units at 1000 times
    Table A-1's MaxBR and MaxCPB and for the whole stream at 1200 times (E.2.2, no HRD parameters in the stream), its
    initial_cpb_removal_delay the longest the buffer allows. Times are exact fractions of a second."""
    max_mbps, max_br, max_cpb, min_cr = load_rate_port().H264_LEVELS[level]
    aus = access_units(stream)
    tick = Fraction(den, num)
    fr = Fraction(1, 300 if level >= 60 else 172)
    for n, au in enumerate(aus):
        most = 384 * (max_mbps * tick if n else max(mbs, fr * max_mbps)) / min_cr
        if au[2] > most:
            return 'access unit %d is of %d bytes, %d at most (MinCR %d)' % (n, au[2], most, min_cr)
    for col, factor, what in ((1, 1000, 'VCL'), (0, 1200, 'NAL')):
        rate, size = factor * max_br, factor * max_cpb
        delay = Fraction(size, rate)
        taf = Fraction(0)
        arrive = []
        for n, au in enumerate(aus):
            due = delay + n * tick                      # tr,n( n ): C-7, C-9
            tai = max(taf, due - delay) if n else taf   # C-3, C-4
            taf = tai + Fraction(au[col], rate)         # C-6
            if taf > due:
                return 'access unit %d is whole %.4f s after it is due (%s HRD: MaxBR %d, MaxCPB %d)' % (
                    n, taf - due, what, max_br, max_cpb)
            arrive.append((tai, taf, au[col]))
        for n in range(len(aus)):                       # the buffer as access unit n leaves it: never past its size
            due, held = delay + n * tick, 0
            for tai, taf, bits in arrive[n:]:
                if tai >= due:
                    break
                held += bits if taf <= due else (due - tai) * rate
            if held > size:
                return 'the buffer holds %d bits of %d when access unit %d is due (%s)' % (held, size, n, what)
    return None


# ---------------------------------------------------------------------------
# The geometry matrix (0.9.7): twelve widths by eight heights, from 2 samples to past CIF, on and off whole macroblocks and
# one macroblock wide or high, every one with settings of its own: which decisions, how many references, key frames at an
# interval or forced, the QP and its step, the loop filter, the frame rate, and in every fourth rate control in one of its
# modes. The draws are fixed by the seed; each setting meets every width and every height. A case is judged as enc's and
# rate's are, its pinned quality too.
# ---------------------------------------------------------------------------
MATRIX_W = (2, 4, 14, 16, 18, 30, 32, 34, 62, 98, 130, 354)
MATRIX_H = (2, 6, 16, 18, 48, 50, 66, 290)
MATRIX_SOURCES = ('testsrc2=size=400x320:rate=30,crop=%d:%d:20:12', 'mandelbrot=size=400x320:rate=30:start_scale=0.4,'
                  'format=yuv420p,crop=%d:%d:22:14', "nullsrc=size=%dx%d:rate=30,format=yuv420p,geq=lum='random(1)*256':"
                  "cb='random(2)*256':cr='random(3)*256'", 'cut:CI1_FT_B 100 0 0', 'cut:HCBP2_HHI_A 60 0 0')


def matrix_cases():
    out = []
    rng = random.Random(907)
    for i, w in enumerate(MATRIX_W):
        for j, h in enumerate(MATRIX_H):
            source = MATRIX_SOURCES[(i + j) % 5]
            if source.startswith('cut:') and (w > 352 or h > 288):
                source = MATRIX_SOURCES[0]
            # (steps with no factor in common with a list's length: every entry at every width and at every height)
            decide = (63, 15, 7, 31, 8, 24, 0, 62)[(3 * i + j) % 8]
            frames, refs = 3 + rng.randrange(4), (1, 2, 3, 4, 8, 1)[(i + 5 * j) % 6]
            keyint, force = (0, 0, 2, 3)[(i + 3 * j) % 4], (0, 0, 2)[(i + j) % 3]
            on, a, b = ((1, 0, 0), (1, 0, 0), (0, 0, 0), (1, 6, 6), (1, -6, -6), (1, 3, -5))[(5 * i + j) % 6]
            num, den = ((0, 1), (25, 1), (30000, 1001), (60, 1), (120, 1), (240, 1), (1, 5))[(i + 3 * j) % 7]
            qp, step = rng.randrange(52), (0, 0, 5, 11)[rng.randrange(4)]
            opts = [num, den, on, a, b, keyint, force if force < frames else 0, refs, step]
            name = 'm-%dx%d' % (w, h)
            if (i + j) % 4 == 3:
                # a target of between a fiftieth and three bits a sample
                bps = max(300, int(w * h * (num or 30) / den * math.exp(rng.uniform(math.log(0.02), math.log(3)))))
                mode = (RC_VBR, RC_CBR, RC_CQ)[rng.randrange(3)]
                opts[8] = opts[6] = 0
                opts += [mode, bps] + ([rng.choice((100, 500, 3000))] * 2 if mode == RC_CBR else [0, 0]) + [0, 51, rng.randrange(2)]
                out.append((rate_case, ((name, source, w, h, frames, qp, decide, ' '.join(map(str, opts)), '', None, ''),)))
            else:
                out.append((enc_case, ((name, source, w, h, frames, qp, decide, ' '.join(map(str, opts)), ''),)))
    return out


def over_level(stream, level, mbs, num, den):
    """How many access units take more than the level allows, as the encoder counts them (src/h264_rate.cyr)."""
    lim, n = load_rate_port().H264Limits(level, mbs, num, den), 0
    for whole, vcl, _, key in access_units(stream):
        over = whole - vcl - (24 if key else 32)        # its parameter sets', their start codes with them
        n += whole > lim.room(over)
        lim.take(whole, over)
    return n


def rate_case(c):
    name, source, w, h, frames, qp, decide, more, want, most, must = c
    if not ONLY.search(name):
        return None

    def judge(c, wd, src, stream, said, keys, over, idc):
        """( each picture's QP by the port, what is wrong or None, what to say )"""
        port = load_rate_port()
        opts = [int(x) for x in more.split()]
        num, den, _, _, _, keyint, _, _, _, mode, bps, buf_ms, init_ms, qmin, qmax, left = opts
        if num == 0:
            num = 30   # (no rate given: 30 a second, den 1)
        aus = access_units(stream)
        bits = [au[0] for au in aus]
        if len(aus) != frames or [k for k, au in enumerate(aus) if au[3]] != keys:
            return [], '%d access units, the IDR ones not %s' % (len(aus), keys), ''
        trial = re.findall(r'^RC trial qp=(\d+) bits=(\d+)$', said, re.M)
        if len(trial) != 1:
            return [], 'the driver tells of %d trials' % len(trial), ''
        gave, bares = {}, {int(k) for k in re.findall(r'^RC bare pic=(\d+)$', said, re.M)}
        for k, q, b in re.findall(r'^RC recode pic=(\d+) qp=(\d+) bits=(\d+)$', said, re.M):
            gave.setdefault(int(k), []).append((int(q), int(b)))
        if not set(gave) | bares <= set(range(frames)):
            return [], 'the driver tells of pictures the clip does not have: %s' % sorted((set(gave) | bares) - set(range(frames))), ''
        buf = (buf_ms, init_ms) if buf_ms else (6000, 4000)
        ctl = port.H264Controller(w, h, bps, num, den, qmin, qmax, left=frames if left else 0,
                                  mode={RC_VBR: port.VBR, RC_CBR: port.CBR, RC_CQ: port.CQ}[mode], buf_ms=buf[0], init_ms=buf[1],
                                  floor=qp, keyint=keyint if decide & 8 else 1)
        lim = port.H264Limits(idc, ((w + 15) // 16) * ((h + 15) // 16), num, den)
        qps, why = port.h264_replay(ctl, lim, bits, [au[0] - au[1] - (24 if au[3] else 32) for au in aus], [au[3] for au in aus], tuple(map(int, trial[0])), gave, bares)
        if why:
            return qps, 'the controller replayed: ' + why, ''
        if over:
            return qps, '%d pictures over the level with a target set' % over, ''
        # (past the range only a picture that its top did not make fit)
        out = [(k, q) for k, q in enumerate(qps) if q < qmin or (q > qmax and qmax not in [g[0] for g in gave.get(k, [])])]
        if out or (mode == RC_CQ and min(qps) < min(qp, qmax)):
            return qps, 'QPs outside what they may be: %s, the least %d' % (out[:5], min(qps)), ''
        lowest, late = None, []
        if mode == RC_CBR:
            full, size = bps * buf[1] // 1000, bps * buf[0] // 1000
            for k, b in enumerate(bits):
                lowest = full - b if lowest is None else min(lowest, full - b)
                late += [(k, b, full)] if b > full else []
                # (but by a key frame no QP makes small enough, and a bare picture while the channel makes that up)
                if b > full and not (k in keys and qps[k] == qmax) and k not in bares:
                    return qps, 'picture %d takes %d bits of the %d in the buffer' % (k, b, full), ''
                full = min(full - b + bps * den // num, size)
        miss = 100.0 * (sum(bits) * num / den / frames / bps - 1)
        if most is not None and abs(miss) > most:
            return qps, '%.2f%% off the target of %d bits a second' % (miss, bps), ''
        happened = {'recode': bool(gave), 'bare': bool(bares), 'top': max(qps) == qmax, 'past': max(qps) > qmax,
                    'keycode': any(k in gave for k in keys),
                    'keylate': any(qps[k] == qmax and b > r for k, b, r in late if k in keys), 'bottom': min(qps) == qmin,
                    'floor': qps.count(qp) > frames // 2 and miss < 0,
                    'mincr': any(b > 0.9 * lim.next and lim.next < lim.size[0] for b in [x for g in gave.values() for _, x in g])}
        for what in must.split():
            if not happened[what]:
                return qps, 'nothing of what the case exists for (%s): given up %s, bare %s, QPs %s' % (
                    what, gave, sorted(bares), qps), ''
        # The same pictures at the same QPs, no target but the level it asks for, are the same bytes, up to the first bare
        # one. And what no stream shows is measured, not believed: the trial, and attempts given up (the first and last
        # picture's that have any, and four between), each coded for itself behind the pictures kept before it.
        whole = min(bares, default=frames)
        rec = os.path.join(wd, 'build', 'h264-enc-recon.yuv')
        os.rename(rec, rec + '.kept')

        def coded(at):
            with open(os.path.join(wd, 'build', 'h264-enc.qps'), 'wb') as f:
                f.write(bytes(at))
            with open(os.path.join(wd, 'build', 'h264-enc.cfg'), 'w') as f:
                f.write('%d %d %d -2 %d %s\n' % (w, h, len(at), decide, ' '.join(map(str, opts[:9] + [0, bps]))))
            with open(os.path.join(wd, 'build', 'h264-enc.yuv'), 'wb') as f:
                f.write(src[:len(at) * (w * h * 3 // 2)])
            r = subprocess.run([ENC_PROG], cwd=wd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
            with open(os.path.join(wd, 'build', 'h264-enc.264'), 'rb') as f:
                return f.read() if r.returncode == 0 else b''
        try:
            kept = sum(bits[:whole]) // 8
            if whole and coded(qps[:whole]) != stream[:kept]:
                return qps, 'coded at the same QPs with no target the stream is another', ''
            given = [(k, q, b) for k in sorted(gave) if k <= whole for q, b in gave[k]]
            given = [given[i * (len(given) - 1) // 5] for i in range(6)] if len(given) > 6 else given
            for k, q, b in [(0, *map(int, trial[0]))] + given:
                got = access_units(coded(qps[:k] + [q]))
                if len(got) != k + 1 or got[k][0] != b:
                    return qps, 'picture %d coded at %d takes %d bits, not the %d the driver tells' % (
                        k, q, got[k][0] if len(got) > k else -1, b), ''
        finally:
            with open(os.path.join(wd, 'build', 'h264-enc.yuv'), 'wb') as f:
                f.write(src)
            os.rename(rec + '.kept', rec)
        return qps, None, '%+.2f%% off %d kb/s, QP %d..%d, %d given up, %d bare%s; ' % (
            miss, bps // 1000, min(qps), max(qps), sum(map(len, gave.values())), len(bares),
            '' if lowest is None else ', the buffer at %d bits at least' % lowest)
    return enc_case((name, source, w, h, frames, qp, decide, more, want), judge)


# The address space a case of 12 pictures or more needs beside its input, in MB. It is given 4 more, by the kernel (run_bounded):
# an encoder that took a megabyte a picture and kept it would run out, whatever it said of itself (0.9.5's review: the
# driver's own count, kept=, was believed). Where a pin is too small for a sound change, the case says the encoder fails.
ENC_MEMORY = {
    'r-cbr-short': 20.4, 'r-level1-tight': 20.1, 'e-every-qp': 18.9, 'e-p-every-qp': 18.9, 'e-p-flat': 19.0,
    'e-p-keyint': 18.8, 'e-p-long': 19.1, 'e-p-refs4-keyint': 18.9, 'e-p-refs8-force4': 19.3,
    'e-p-refs8-keyint3': 19.3, 'e-p-cycle': 18.8, 'r-vbr-foreman': 17.8, 'r-vbr-mobile': 17.8, 'r-vbr-untold': 15.4,
    'r-vbr-scenes': 17.8, 'r-vbr-keyint': 17.8, 'r-vbr-refs3': 20.6, 'r-vbr-intra': 20.0, 'r-vbr-range': 20.7,
    'r-vbr-plenty': 20.7, 'r-cbr': 17.8, 'r-cbr-scenes': 17.8, 'r-cbr-starved': 18.9, 'r-cbr-keyint': 17.8,
    'r-cq': 18.9, 'r-cq-bound': 18.9, 'r-level1-noise': 19.6, 'r-level1-grey': 19.6, 'r-level31-burst': 27.3,
    'r-cbr-key': 18.9, 'r-cbr-key-top': 18.9, 'r-level1-cq': 19.6, 'r-level1-cbr': 19.6, 'r-level1-first': 21.0,
}


def enc_case(c, rated=None):
    """One stream of drishti's encoder, judged as the section's header says; rated: a rate-controlled one's judge
    (rate_case), asked for its QPs and for what else is wrong with it."""
    name = c[0]
    sec = 'matrix' if name.startswith('m-') else 'rate' if rated else 'enc'
    name, source, w, h, frames, qp, decide, more, want = c
    if not ONLY.search(name):
        return None
    for tool in ('ffmpeg', 'h264dec'):
        if shutil.which(tool) is None:
            return (sec, name, 'SKIPPED', 'no ' + tool)
    wd = os.path.join(WORK, sec, name)
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(os.path.join(wd, 'build'))
    try:
        yuv = os.path.join(wd, 'build', 'h264-enc.yuv')
        fsize = w * h * 3 // 2
        if source.startswith('raw:'):
            shutil.copy(os.path.join(ROOT, 'tests', 'h264', 'enc', source[4:] + '.yuv'), yuv)
        elif source.startswith('moving:'):
            why = spec_text(sec, name)   # (the port reads its tables from the spec)
            if why:
                return why
            seed, kind, vx, vy, split = map(int, source[7:].split())
            with open(yuv, 'wb') as f:
                for pic in load_port().moving(seed, w // 16, h // 16, kind, frames, vx, vy, split):
                    f.write(b''.join(bytes(r) for p in pic for r in p))
        elif source.startswith(('cut:', 'scenes', 'burst:')):
            why = rate_source(source, w, h, frames, yuv)
            if why:
                return (sec, name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
        else:
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', source % (w, h), '-frames:v', str(frames),
                            '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-y', yuv], capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=300)
        if not os.path.exists(yuv) or os.path.getsize(yuv) != frames * fsize:
            return (sec, name, 'REGRESSED', 'cannot judge: no source of %d pictures' % frames)
        with open(os.path.join(wd, 'build', 'h264-enc.cfg'), 'w') as f:
            f.write('%d %d %d %d %d %s\n' % (w, h, frames, qp, decide, more))
        # (the pictures are read before the program runs: one that rewrote its input would be judged by what it left)
        with open(yuv, 'rb') as f:
            src = f.read()
        if frames >= 12 and name not in ENC_MEMORY:
            return (sec, name, 'REGRESSED', 'cannot judge: no pinned memory')
        r = run_bounded([ENC_PROG], wd, len(src) + int((ENC_MEMORY[name] + 4) * 1e6) if frames >= 12 else 0)
        with open(yuv, 'rb') as f:
            if f.read() != src:
                return (sec, name, 'REGRESSED', 'the encode driver changed its input')
        m = re.search(r'^SUMMARY frames=(\d+) bytes=(\d+) i16=(\d+) i4=(\d+) pcm=(\d+) skip=(\d+) p16x16=(\d+) '
                      r'p16x8=(\d+) p8x16=(\d+) p8x8=(\d+) keys=(\d+) sse_y=(\d+) sse_u=(\d+) sse_v=(\d+) kept=(\d+) level=(\d+) over=(\d+)$', r.stdout, re.M)
        if r.returncode != 0 or not m:
            return (sec, name, 'REGRESSED', 'the encoder exits %d: %s' % (r.returncode, r.stdout[-200:]))
        said = r.stdout
        _, nbytes, n16, n4, npcm, nskip, np, nwide, ntall, nquad, nkeys, sse_y, sse_u, sse_v, kept, idc, over = [int(x) for x in m.groups()]
        out = os.path.join(wd, 'build', 'h264-enc.264')
        with open(out, 'rb') as f:
            stream = f.read()
        with open(os.path.join(wd, 'build', 'h264-enc-recon.yuv'), 'rb') as f:
            rec = f.read()
        if len(stream) != nbytes or len(rec) != frames * fsize:
            return (sec, name, 'REGRESSED', 'the encoder wrote %d and %d bytes' % (len(stream), len(rec)))
        # the three decoders
        r = subprocess.run(['ffmpeg', '-v', 'warning', '-threads', '1', '-err_detect', 'explode', '-xerror', '-i', out, '-f',
                            'rawvideo', '-pix_fmt', 'yuv420p', '-fps_mode', 'passthrough', '-'], capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=300)
        told = ffmpeg_complaints(r.stderr.decode('latin-1'))
        if r.returncode != 0 or told:
            return (sec, name, 'REGRESSED', 'ffmpeg complains (exit %d): %s' % (r.returncode, told[:200]))
        if r.stdout != rec:
            return (sec, name, 'REGRESSED', 'ffmpeg decodes other pictures than the reconstruction (%d / %d bytes)' % (
                len(r.stdout), len(rec)))
        oh = os.path.join(wd, 'openh264.yuv')
        subprocess.run(['h264dec', out, oh], capture_output=True, stdin=subprocess.DEVNULL, timeout=300, cwd=wd)
        judges = 'ffmpeg, openh264 and drishti decode'
        if not os.path.exists(oh) or os.path.getsize(oh) == 0:
            # openh264 2.7 decodes no stream of level 6 or above (the same stream relabelled 5.2 it does)
            if stream[7] < 60:
                return (sec, name, 'REGRESSED', 'openh264 decodes nothing')
            judges = 'ffmpeg and drishti decode (openh264 takes no level %d)' % stream[7]
        else:
            with open(oh, 'rb') as f:
                if f.read() != rec:
                    return (sec, name, 'REGRESSED', 'openh264 decodes other pictures than the reconstruction')
        r, err = run_drishti(os.path.join(wd, 'd'), stream, False)
        if r is None:
            return (sec, name, 'REGRESSED', err)
        why = driver_finished(r)
        if why:
            return (sec, name, 'REGRESSED', why)
        got, refusal, failure = parse_decode(r.stdout)
        with open(os.path.join(wd, 'd', 'build', 'h264-out.yuv'), 'rb') as f:
            if refusal or failure or got != frames or f.read() != rec:
                return (sec, name, 'REGRESSED', 'drishti decodes other pictures than its encoder reconstructed')
        # the headers, as ffmpeg reads them and as drishti does
        r = subprocess.run(['ffmpeg', '-v', 'debug', '-i', out, '-c', 'copy', '-bsf:v', 'trace_headers', '-f', 'null', '-'],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
        ff = ff_trace_elements(r.stderr)
        tw = os.path.join(wd, 'trace')
        r, err = run_drishti(tw, stream, True)
        if r is None or r.returncode != 0:
            return (sec, name, 'REGRESSED', err or 'trace run exit %d' % r.returncode)
        trace = os.path.join(tw, 'build', 'h264-trace.txt')
        if not ff or ours_elements(trace) != ff:
            return (sec, name, 'REGRESSED', 'ffmpeg reads other headers than drishti')
        vals = {}
        for el, v in ff:
            vals.setdefault(el, []).append(v)
        told_more = [int(x) for x in more.split()] + [0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0][len(more.split()):]
        num, den = told_more[:2]
        if num == 0:
            den = 1   # (no rate given: 30 a second)
        # the key frames asked for: the first picture, each keyint-th after one, the forced one; all without P pictures
        keyint, force, refs, step, _, bps = told_more[5:11]
        keys, last = [], None
        for k in range(frames):
            if k == 0 or decide & 8 == 0 or (keyint and k - last >= keyint) or (force and k == force):
                keys.append(k)
                last = k
        nref = max(refs, 1) if decide & 8 else 0
        told = dict(profile_idc={66}, constraint_set0_flag={1}, constraint_set1_flag={1}, entropy_coding_mode_flag={0},
                    max_num_reorder_frames={0}, pic_order_cnt_type={2}, max_num_ref_frames={nref},
                    max_dec_frame_buffering={nref}, weighted_pred_flag={0}, num_slice_groups_minus1={0},
                    redundant_pic_cnt_present_flag={0},
                    level_idc={lowest_level(w, h, num or 30, den, nref, bps)}, timing_info_present_flag={1 if num else 0})
        # (both lengths go by this name here; at level 6 what E.2.1's note suggests, said where there are vectors)
        told['log2_max_mv_length'] = {11, 9} if nref and max(told['level_idc']) >= 60 else {15}
        if num:
            told.update(time_scale={2 * num}, num_units_in_tick={den})
        for el, v in told.items():
            if set(vals.get(el, [])) != v:
                return (sec, name, 'REGRESSED', '%s is %s, not %s' % (el, sorted(set(vals.get(el, []))), sorted(v)))
        ids = vals.get('idr_pic_id', [])
        if len(ids) != len(keys) or any(a == b for a, b in zip(ids, ids[1:])):
            return (sec, name, 'REGRESSED', 'idr_pic_id %s over %d IDR pictures' % (ids[:8], len(keys)))
        if nkeys != len(keys):
            return (sec, name, 'REGRESSED', 'the encoder says %d key frames, of %s' % (nkeys, keys))
        # the level's limits on bits (A.3.1 c, d, i, j): a fixed QP does not promise them, and says when it breaks them
        # (and its count is the one its own stream gives)
        wrong = hrd_rules(stream, idc, ((w + 15) // 16) * ((h + 15) // 16), num or 30, den)
        count = over_level(stream, idc, ((w + 15) // 16) * ((h + 15) // 16), num or 30, den)
        if idc != max(told['level_idc']) or (wrong and over == 0) or over != count:
            return (sec, name, 'REGRESSED', 'level %d, %d pictures over it by the encoder\'s count, %d by the stream: %s' % (
                idc, over, count, wrong))
        qps = [((qp + k * step) if qp >= 0 else k) % 52 for k in range(frames)]
        note = ''
        if rated:
            qps, why, note = rated(c, wd, src, stream, said, keys, over, idc)
            if why:
                return (sec, name, 'REGRESSED', why)
        # each picture as it was asked for: its QP, and the loop filter's controls
        on, alpha, beta = told_more[2:5]
        since = [k - max(j for j in keys if j <= k) for k in range(frames)]   # the pictures since the last key frame
        asked = dict(slice_type=[7 if k in keys else 5 for k in range(frames)],
                     frame_num=[since[k] % 16 for k in range(frames)],
                     # each P picture's list: the pictures since the key frame, nref at most, said where that is fewer
                     num_ref_idx_active_override_flag=[int(n < nref) for n in since if n],
                     # (the PPS's default, which goes by this name here too, is in front of each key frame)
                     num_ref_idx_l0_active_minus1=[(n or max(nref, 1)) - 1 for n in since if n < max(nref, 1)],
                     ref_pic_list_modification_flag_l0=[0 for n in since if n],
                     adaptive_ref_pic_marking_mode_flag=[0 for n in since if n],
                     slice_qp_delta=[q - 26 for q in qps],
                     disable_deblocking_filter_idc=[1 - on] * frames,
                     slice_alpha_c0_offset_div2=[alpha] * frames if on else [], slice_beta_offset_div2=[beta] * frames if on else [])
        for el, v in asked.items():
            if vals.get(el, []) != v:
                return (sec, name, 'REGRESSED', '%s is %s, not the %s asked for' % (el, vals.get(el, [])[:60], v[:60]))
        # what no decoder complains of
        kinds, broken = enc_rules(trace, (w + 15) // 16)
        if broken:
            return (sec, name, 'REGRESSED', broken)
        # nothing decided that was not to be
        if ((decide & 1 == 0 and not kinds['i16 modes'] <= {2}) or (decide & 2 == 0 and kinds['4'])
                or (decide & 4 == 0 and not kinds['chroma modes'] <= {0})
                or (decide & 16 == 0 and nwide + ntall + nquad) or (decide & 32 == 0 and kinds['cut'])):
            return (sec, name, 'REGRESSED', 'decide %d, yet %s' % (decide, kinds))
        mbs = frames * ((w + 15) // 16) * ((h + 15) // 16)
        counts = (n16, n4, npcm, nskip, np, nwide, ntall, nquad)
        if tuple(kinds[k] for k in ('16', '4', 'pcm', 'skip', 'p16x16', 'p16x8', 'p8x16', 'p8x8')) != counts or sum(counts) != mbs:
            return (sec, name, 'REGRESSED', 'the encoder counts %s macroblocks, the stream holds %s of %d' % (
                counts, kinds, mbs))
        for k in want.split():
            if (kinds[k] == 0 if k in kinds else not (kinds['i16 modes'] - {2} if k == 'm16' else kinds['chroma modes'] - {0})):
                return (sec, name, 'REGRESSED', 'no macroblock of the kind the case exists for (%s): %s' % (k, kinds))
        psnr, cpsnr, err = plane_psnr(src, rec, frames, w, h)
        if err != [sse_y, sse_u, sse_v]:
            return (sec, name, 'REGRESSED', 'the encoder says its squared errors are %s; they are %s' % (
                [sse_y, sse_u, sse_v], err))
        if name not in ENC_QUALITY:
            return (sec, name, 'REGRESSED', 'cannot judge: no pinned quality (%d bytes, %.2f dB, %.2f dB)' % (
                nbytes, psnr, cpsnr))
        pb, py, pc = ENC_QUALITY[name]
        if nbytes > pb * 1.03 or psnr < py - 0.2 or cpsnr < pc - 0.2:
            return (sec, name, 'REGRESSED', '%d bytes, luma %.2f dB, chroma %.2f dB; it was %d, %.2f, %.2f' % (
                nbytes, psnr, cpsnr, pb, py, pc))
        if (kept != 0 and qp >= 0 and told_more[8] == 0 and not rated) or (rated and kept > RATE_KEPT.get(name, 0)):
            return (sec, name, 'REGRESSED', '%d bytes taken from the global allocator once it should have settled' % kept)
        return (sec, name, 'MATCHED', note + '%d frames, %d bytes, %.2f dB, chroma %.2f; i16 %d i4 %d pcm %d%s: %s the '
                'reconstruction' % (frames, nbytes, psnr, cpsnr, n16, n4, npcm,
                                    ' skip %d p %d %d %d %d' % (nskip, np, nwide, ntall, nquad) if decide & 8 else '', judges))
    finally:
        if not KEEP:
            shutil.rmtree(wd, ignore_errors=True)


# ( name, vector, its picture, the piece's corner, QP )
PORT_CASES = [
    # (the first two: an Intra_4x4 search that stops too early, as it did, codes these pieces otherwise)
    ('p-ba1-q40', 'BA1_Sony_D', 0, 16, 40, 40), ('p-cimw-q36', 'CI_MW_D', 0, 0, 32, 36),
    ('p-ci1-q24', 'CI1_FT_B', 40, 128, 64, 24), ('p-cvwp1-q28', 'CVWP1_TOSHIBA_E', 15, 160, 128, 28),
    ('p-hcbp2-q36', 'HCBP2_HHI_A', 40, 64, 160, 36), ('p-pcm720-q18', 'CVPCMNL2_SVA_C', 0, 480, 320, 18),
]
# ( name, vector, its first picture, every how many, the piece's corner, QP, references, the QP's step a picture, the loop
# filter's on, alpha and beta ): three pictures of 64 x 48, two of them P
PORT_P_CASES = [
    ('pp-ci1-q24', 'CI1_FT_B', 30, 1, 144, 80, 24, 1, 0, (1, 0, 0)),
    ('pp-ci1-q34', 'CI1_FT_B', 100, 3, 176, 112, 34, 2, 0, (1, 0, 0)),
    ('pp-cvwp1-q22', 'CVWP1_TOSHIBA_E', 10, 1, 160, 128, 22, 1, 0, (1, 0, 0)),
    ('pp-cvwp1-q30', 'CVWP1_TOSHIBA_E', 40, 2, 64, 176, 30, 2, 0, (1, 0, 0)),
    ('pp-hcbp2-q27', 'HCBP2_HHI_A', 20, 1, 80, 160, 27, 2, 0, (1, 0, 0)),
    ('pp-hcbp2-q38', 'HCBP2_HHI_A', 150, 2, 208, 64, 38, 1, 0, (1, 0, 0)),
    ('pp-ci1-jumps', 'CI1_FT_B', 200, 1, 96, 96, 40, 2, 37, (1, 2, -1)),
    ('pp-cvwp1-jumps', 'CVWP1_TOSHIBA_E', 60, 1, 208, 64, 20, 1, 12, (1, -3, 4)),
    ('pp-hcbp2-jumps', 'HCBP2_HHI_A', 90, 1, 144, 128, 18, 2, 24, (0, 0, 0)),
]

# ---------------------------------------------------------------------------
# Compression against openh264's encoder (0.9.5): ( name, clip, P pictures or intra ones, references, the BD-rates it had:
# at equal luma PSNR, and at equal PSNR of all three planes ). scripts/h264-bd.py codes the clip at four QPs with both
# encoders, decodes both with ffmpeg and measures (its header: the clips, openh264's settings, the integral).
#   * A case fails when drishti needs more bits against openh264's than it did by more than BD_SLACK points, on either
#     measure (0.9.5's review: an encoder that codes no chroma scores better on luma's alone), and when it needs fewer by
#     more than that: it got better, so the pins move, or a later fall back to them would not show.
#   * The reference is held too: BD_OPENH264, its bits and luma PSNR at each QP, openh264 2.7.0's h264enc at complexity 2.
#     Another openh264, or one run otherwise, is said to be that and not drishti's doing.
# ---------------------------------------------------------------------------
BD_SLACK = 1.0
BD_CASES = [
    ('bd-intra-foreman', 'foreman', False, 1), ('bd-intra-mobile', 'mobile', False, 1),
    ('bd-intra-mobile2', 'mobile2', False, 1), ('bd-intra-harbour', 'harbour', False, 1),
    ('bd-intra-testsrc2', 'testsrc2', False, 1),
    ('bd-p-foreman', 'foreman', True, 1), ('bd-p-mobile', 'mobile', True, 1), ('bd-p-mobile2', 'mobile2', True, 1),
    ('bd-p-studio', 'studio', True, 1), ('bd-p-testsrc2', 'testsrc2', True, 1), ('bd-p3-mobile2', 'mobile2', True, 3),
]
BD_PINS = {
    'bd-intra-foreman': (-3.02, -3.04), 'bd-intra-mobile': (-3.55, -3.45), 'bd-intra-mobile2': (-5.12, -4.86),
    'bd-intra-harbour': (-2.57, -2.61), 'bd-intra-testsrc2': (-3.95, -3.54), 'bd-p-foreman': (-29.79, -28.99),
    'bd-p-mobile': (-20.23, -20.08), 'bd-p-mobile2': (-26.03, -25.87), 'bd-p-studio': (-12.69, -11.74),
    'bd-p-testsrc2': (-20.33, -20.92), 'bd-p3-mobile2': (-40.91, -40.97),
}
BD_OPENH264 = {   # by clip, intra or P: ( bits, luma PSNR ) at QP 22, 27, 32 and 37
    ('foreman', False): [(509344, 44.383), (328056, 40.864), (212608, 37.528), (140168, 34.358)],
    ('mobile', False): [(1856672, 42.345), (1483096, 37.498), (927384, 32.316), (637200, 28.361)],
    ('mobile2', False): [(1768280, 41.189), (1259984, 36.731), (865768, 32.537), (553616, 28.301)],
    ('harbour', False): [(2619824, 42.677), (1796368, 38.474), (1093896, 34.555), (703112, 31.328)],
    ('testsrc2', False): [(183784, 51.826), (141384, 47.014), (108152, 41.813), (80816, 37.508)],
    ('foreman', True): [(810952, 42.715), (461584, 39.392), (254248, 35.831), (141856, 32.629)],
    ('mobile', True): [(4827288, 39.231), (2662752, 34.864), (1229376, 30.762), (478528, 27.072)],
    ('mobile2', True): [(2876968, 39.649), (1573472, 35.395), (786840, 31.404), (361600, 27.482)],
    ('studio', True): [(2672912, 44.521), (1466840, 41.357), (803144, 38.101), (459560, 35.047)],
    ('testsrc2', True): [(899336, 49.967), (651792, 45.495), (465016, 40.802), (287792, 36.305)],
}


def bd_case(name, clip, inter, refs):
    if not ONLY.search(name):
        return None
    for tool in ('ffmpeg', 'h264enc'):
        if shutil.which(tool) is None:
            return ('bd', name, 'SKIPPED', 'no ' + tool)
    spec = importlib.util.spec_from_file_location('h264_bd', os.path.join(ROOT, 'scripts', 'h264-bd.py'))
    bd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bd)
    vec = bd.INTER_CLIPS[clip] if inter else bd.CLIPS[clip][0]
    if vec is not None:
        path, why = fetch(next(v for v in load_manifest() if v.name == vec))
        if path is None:
            return ('bd', name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
    wd = os.path.join(WORK, 'bd', name)
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(wd)
    try:
        made = bd.clip(clip, inter, wd)
        curves = [[bd.point(wd, made, enc, qp, inter, ENC_PROG, 255 if inter else 7, refs) for qp in bd.QPS]
                  for enc in ('openh264', 'drishti')]
        # (a curve that does not fall with the QP, or two that share no quality, would integrate to nonsense)
        for c in curves:
            if any(a[0] <= b[0] or a[1] <= b[1] for a, b in zip(c, c[1:])):
                return ('bd', name, 'REGRESSED', 'cannot judge: bits and PSNR do not fall with the QP: %s' % c)
        share = min(c[0][1] for c in curves) - max(c[-1][1] for c in curves)
        if share < 5:
            return ('bd', name, 'REGRESSED', 'cannot judge: the curves share %.1f dB' % share)
        theirs = [(c[0], round(c[1], 3)) for c in curves[0]]
        known = BD_OPENH264.get((clip, inter))
        if known is None:
            return ('bd', name, 'REGRESSED', 'cannot judge: openh264 not pinned %r: %r' % ((clip, inter), theirs))
        if any(abs(x[0] - y[0]) > y[0] * 0.002 or abs(x[1] - y[1]) > 0.02 for x, y in zip(theirs, known)):
            return ('bd', name, 'REGRESSED', 'cannot judge: openh264 codes this clip otherwise than the one pinned: %s, not '
                    '%s' % (theirs, known))
        rates = [bd.bd_rate(*curves, k) for k in (1, 2)]
        if name not in BD_PINS:
            return ('bd', name, 'REGRESSED', 'cannot judge: no pinned rates (%.2f, %.2f)' % tuple(rates))
        for rate, pin, what in zip(rates, BD_PINS[name], ('luma PSNR', 'PSNR of all planes')):
            if abs(rate - pin) > BD_SLACK:
                return ('bd', name, 'REGRESSED', '%+.2f%% bits against openh264 at equal %s; it was %+.2f%%%s' % (
                    rate, what, pin, '' if rate > pin else ': better, so move the pin'))
        return ('bd', name, 'MATCHED', '%+.2f%% bits against openh264 at equal luma PSNR, %+.2f%% at all planes\' (pinned '
                '%+.2f%%, %+.2f%%), %d pictures %dx%d, %d reference%s' % (*rates, *BD_PINS[name], made[3], made[1], made[2],
                                                                         refs, 's' * (refs > 1)))
    finally:
        if not KEEP:
            shutil.rmtree(wd, ignore_errors=True)


def port_case(name, vec, k, x, y, qp, step=1, n=1, w=96, h=80, refs=1, dq=0, db=(1, 0, 0), force=0):
    if not ONLY.search(name):
        return None
    why = spec_text('enc', name)   # (the port reads its tables from the spec)
    if why:
        return why
    v = next(v for v in load_manifest() if v.name == vec)
    path, why = fetch(v)
    if path is None:
        return ('enc', name, 'SKIPPED' if why.startswith('skip') else 'REGRESSED', why)
    pics = []
    with zipfile.ZipFile(path) as z, z.open(v.yuv) as f:
        f.read(k * (v.w * v.h * 3 // 2))
        for _ in range(n):
            d = f.read(v.w * v.h * 3 // 2)
            f.read((step - 1) * (v.w * v.h * 3 // 2))
            planes, at = [], 0
            for c, (pw, ph) in enumerate(((v.w, v.h), (v.w // 2, v.h // 2), (v.w // 2, v.h // 2))):
                s = 2 if c else 1
                planes.append([list(d[at + (y // s + r) * pw + x // s:][:w // s]) for r in range(h // s)])
                at += pw * ph
            pics.append(planes)
    wd = os.path.join(WORK, 'enc', name)
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(os.path.join(wd, 'build'))
    decide = 7 if n == 1 else 63
    try:
        with open(os.path.join(wd, 'build', 'h264-enc.yuv'), 'wb') as f:
            f.write(b''.join(bytes(r) for planes in pics for p in planes for r in p))
        with open(os.path.join(wd, 'build', 'h264-enc.cfg'), 'w') as f:
            f.write('%d %d %d %d %d 0 1 %d %d %d 0 %d %d %d\n' % (w, h, n, qp, decide, *db, force, refs, dq))
        r = subprocess.run([ENC_PROG], cwd=wd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
        if r.returncode != 0:
            return ('enc', name, 'REGRESSED', 'the encoder exits %d: %s' % (r.returncode, r.stdout[-200:]))
        with open(os.path.join(wd, 'build', 'h264-enc.264'), 'rb') as f:
            # (a NAL unit's last byte is not 0, 7.4.1: a zero there is the next start code's)
            us = [u for u in (bytes(u).rstrip(b'\x00') for u in nal_units(f.read())) if u[0] & 31 in (1, 5)]
        port = load_port()
        want, coded = port.encode(pics, w // 16, h // 16, [(qp + i * dq) % 52 for i in range(n)], decide,
                                  lowest_level(w, h, 30, 1, refs * (n > 1)), 0, refs, force, db)
        same = [rbsp_of(u)[0] == x for u, x in zip(us, want)]
        if len(us) != n or not all(same):
            return ('enc', name, 'REGRESSED', 'the port codes %s bytes, drishti %s, and not the same' % (
                [len(x) for x in want], [len(u) for u in us]))
        kinds = [('i16', '16'), ('i4', '4'), ('pcm', 'pcm')] + [('skip', 'skip'), ('p', 'P')] * (n > 1)
        return ('enc', name, 'MATCHED', '%d bytes of %s\'s picture %d%s, the port\'s bit for bit; %s' % (
            sum(map(len, want)), vec, k, ' and %d after it' % (n - 1) if n > 1 else '',
            ' '.join('%s %d' % (t, sum(m.kind == kind for p in coded for m in p.mbs)) for t, kind in kinds)))
    finally:
        if not KEEP:
            shutil.rmtree(wd, ignore_errors=True)


# ---------------------------------------------------------------------------
# Invalid streams (0.9.3): INVALID_PER mutants of each seed, made by a generator seeded with its name, so the same every
# run. Each is decoded by drishti and by ffmpeg (one thread, -err_detect explode, any message at warning level a
# complaint). What the gate asks:
#   * the driver finishes: a SUMMARY line and the exit code its outcome means (no crash, no hang);
#   * both decode it without complaint: the same pictures, byte for byte;
#   * drishti stops and ffmpeg does not: allowed (drishti refuses what breaks the syntax or loses a reference, where
#     ffmpeg conceals it: a frame_num gap without gaps_in_frame_num_value_allowed_flag, a slice sent twice, slice data
#     running past the picture's last macroblock, a Main stream's PPS with a High tail), but the pictures drishti showed
#     before it stopped must be ffmpeg's first ones: those h264_decoder_flush releases, proven to come first in the
#     stream's output order (the decode section's best effort is not: with units swapped, a picture can be missing
#     between two it holds);
#   * both stop: the pictures drishti showed before must be ffmpeg's first ones or the undamaged seed's (ffmpeg drops or
#     damages a picture in 6 of them where drishti shows the seed's own);
#   * the split of each seed's mutants over these outcomes is INVALID_SPLIT's: a decoder that refuses more than it did,
#     or a flush that shows less, changes it;
#   * drishti alone decodes it: REGRESSED, a stream the decoder should have refused and decoded silently instead —
#     unless it is in INVALID_LENIENT, with why drishti is right to.
# Two of ffmpeg's habits are not complaints about the stream. It says "no frame!" of an access unit without a picture
# (parameter sets or an end unit alone). And it drops a PPS that comes before its SPS, where the standard asks for the
# two only once a slice uses them (7.4.1.2.1): such a mutant is judged on ffmpeg's decode of the same units with each
# run of parameter sets in the order SPS, PPS.
# ---------------------------------------------------------------------------
INVALID_PER = 40
INVALID_LENIENT = {
}
# of each seed's mutants: those both decode, those both stop at, those drishti alone stops at; and the pictures shown
# before a stop, in both together
INVALID_SPLIT = {
    'cabac-b-pyramid': (9, 21, 10, 32),
    'cabac-p-weighted': (7, 23, 10, 33),
    'cavlc-b-spatial': (12, 25, 3, 23),
    'cavlc-i': (15, 24, 1, 2),
    'cavlc-p-layers': (10, 25, 5, 78),
    'cavlc-p-ltr': (6, 27, 7, 65),
    'cavlc-p-slices': (4, 35, 1, 43),
    'craft-a': (7, 32, 1, 0),
    'craft-b-lt': (3, 36, 1, 9),
    'craft-b-w1': (3, 37, 0, 12),
    'cabac-pcm': (12, 26, 2, 10),           # (0.9.8, as the next)
    'high-cabac-i-noise': (21, 17, 2, 5),
    'high-cabac-b-cqm': (6, 22, 12, 15),
    'high-cabac-i': (17, 18, 5, 3),
    'high-cavlc-p-crop': (6, 27, 7, 20),
}


def nal_units(d):
    at = [(m.start(), m.end()) for m in re.finditer(b'\x00\x00\x01', d)]
    return [bytearray(d[b:(at[k + 1][0] if k + 1 < len(at) else len(d))]) for k, (_, b) in enumerate(at)]


def mutant(rng, seed):
    """One or two mutations of a seed's NAL units: ( units, what was done )."""
    us = [bytearray(u) for u in seed]
    what = []
    for _ in range(rng.choice([1, 1, 2])):
        t = rng.randrange(len(us))
        u = us[t]
        op = rng.randrange(8)
        if op == 0:
            k = rng.randrange(len(u) * 8)
            u[k >> 3] ^= 1 << (k & 7)
            what.append('bit %d of unit %d flipped' % (k, t))
        elif op == 1:
            k = rng.randrange(min(12, len(u)))
            v = rng.choice([0, 1, 127, 128, 255, 16, 64, rng.randrange(256)])
            u[k] = v
            what.append('byte %d of unit %d set to %d' % (k, t, v))
        elif op == 2:
            v = rng.choice([1, 5, 7, 8, 9, 10, 11, 12, 6])
            u[0] = (u[0] & 0xe0) | v
            what.append('unit %d made type %d' % (t, v))
        elif op == 3:
            v = rng.randrange(4)
            u[0] = (u[0] & 0x9f) | (v << 5)
            what.append('unit %d given nal_ref_idc %d' % (t, v))
        elif op == 4:
            n = rng.randrange(1, len(u) + 1)
            del u[n:]
            what.append('unit %d cut to %d bytes' % (t, n))
        elif op == 5 and len(us) > 1:
            del us[t]
            what.append('unit %d dropped' % t)
        elif op == 6:
            us.insert(t, bytearray(u))
            what.append('unit %d repeated' % t)
        elif op == 7 and len(us) > 1:
            v = rng.randrange(len(us))
            us[t], us[v] = us[v], us[t]
            what.append('units %d and %d swapped' % (t, v))
    return us, '; '.join(what) or 'nothing'


def ffmpeg_strict(wd, path):
    """( its first complaint or None, its YUV )."""
    out = os.path.join(wd, 'ff.yuv')
    if os.path.exists(out):
        os.remove(out)
    # (every picture once: a damaged num_units_in_tick is another frame rate, for which ffmpeg would repeat pictures)
    r = subprocess.run(['ffmpeg', '-v', 'warning', '-threads', '1', '-y', '-f', 'h264', '-err_detect', 'explode', '-i', path,
                        '-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', out], capture_output=True,
                       text=True, stdin=subprocess.DEVNULL, timeout=120)
    said = [re.sub(r'^(\[[^\]]*\] )+', '', l) for l in r.stderr.splitlines() if l.strip()
            and 'Estimating duration' not in l and 'missing picture in access unit' not in l]   # (the demuxer's remarks)
    remark = bool(said) and all(l == 'no frame!' or 'Error submitting packet to decoder' in l for l in said)
    if remark:
        said = []
    y = b''
    if os.path.exists(out):
        with open(out, 'rb') as f:
            y = f.read()
    if said or not y or (r.returncode != 0 and not remark):
        return (said or ['no output'])[0], y
    return None, y


def sets_in_order(us):
    """The units with each run of parameter sets reordered, SPSs (type 7) before PPSs (8)."""
    out, run = [], []
    for u in us + [None]:
        if u is not None and len(u) > 0 and u[0] & 31 in (7, 8):
            run.append(u)
            continue
        out += sorted(run, key=lambda x: x[0] & 31)
        run = []
        if u is not None:
            out.append(u)
    return out


def seed_frame_size(name):
    """The bytes of one 4:2:0 picture of a seed, from tests/h264/seeds/seeds.tsv."""
    with open(os.path.join(ROOT, 'tests', 'h264', 'seeds', 'seeds.tsv'), encoding='utf-8') as f:
        w, h = next(map(int, l.split('\t')[2:4]) for l in f if l.split('\t')[0] == name)
    return w * h + 2 * (((w + 1) // 2) * ((h + 1) // 2))


def invalid_case(name):
    if not ONLY.search(name):
        return None
    if shutil.which('ffmpeg') is None:
        return ('invalid', name, 'SKIPPED', 'no ffmpeg')
    wd = os.path.join(WORK, 'invalid', name)
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(wd)
    try:
        with open(os.path.join(ROOT, 'tests', 'h264', 'seeds', name + '.264'), 'rb') as f:
            seed = nal_units(f.read())
        rng = random.Random('0.9.3 ' + name)
        n = dict.fromkeys(('same', 'both', 'stopped', 'lenient', 'shown'), 0)
        p = os.path.join(wd, 'm.264')
        with open(p, 'wb') as f:
            f.write(b''.join(b'\x00\x00\x01' + bytes(u) for u in seed))
        said, clean = ffmpeg_strict(wd, p)
        if said is not None:
            return ('invalid', name, 'REGRESSED', 'cannot judge: ffmpeg says of the undamaged seed: ' + said)
        fsize = seed_frame_size(name)
        for k in range(INVALID_PER):
            us, what = mutant(rng, seed)
            data = b''.join(b'\x00\x00\x01' + bytes(u) for u in us)
            at = 'mutant %d (%s): ' % (k, what)
            with open(p, 'wb') as f:
                f.write(data)
            out = os.path.join(wd, 'build', 'h264-out.yuv')
            if os.path.exists(out):
                os.remove(out)
            r, err = run_drishti(wd, data, False, sound=True)
            if r is None:
                return ('invalid', name, 'REGRESSED', at + err)
            why = driver_finished(r)
            if why:
                return ('invalid', name, 'REGRESSED', at + why)
            ours = b''
            if os.path.exists(out):
                with open(out, 'rb') as f:
                    ours = f.read()
            stopped = r.returncode != 0
            if stopped:
                n['shown'] += len(ours) // fsize
            said, theirs = ffmpeg_strict(wd, p)
            if said is not None and re.match(r'sps_id \d+ out of range', said):
                with open(p, 'wb') as f:
                    f.write(b''.join(b'\x00\x00\x01' + bytes(u) for u in sets_in_order(us)))
                said, theirs = ffmpeg_strict(wd, p)
            if not stopped and said is None:
                if ours != theirs:
                    return ('invalid', name, 'REGRESSED', at + 'both decode it, to different pictures')
                n['same'] += 1
            elif stopped and said is None:
                if theirs[:len(ours)] != ours:
                    return ('invalid', name, 'REGRESSED', at + 'the pictures shown before the stop are not ffmpeg\'s first')
                n['stopped'] += 1
            elif stopped:
                if theirs[:len(ours)] != ours and clean[:len(ours)] != ours:
                    return ('invalid', name, 'REGRESSED', at + 'the pictures shown before the stop are neither ffmpeg\'s '
                            'first nor the seed\'s')
                n['both'] += 1
            elif (name, k) in INVALID_LENIENT:
                n['lenient'] += 1
            else:
                return ('invalid', name, 'REGRESSED', at + 'decoded whole; ffmpeg: ' + said)
        got = (n['same'], n['both'], n['stopped'], n['shown'])
        detail = '%d mutants: %d decode as in ffmpeg, %d stop in both, %d in drishti alone, %d decode in drishti alone; ' \
            '%d pictures shown before a stop' % (INVALID_PER, n['same'], n['both'], n['stopped'], n['lenient'], n['shown'])
        if got != INVALID_SPLIT.get(name):
            return ('invalid', name, 'REGRESSED', 'the split is not %s: %s' % (INVALID_SPLIT.get(name), detail))
        return ('invalid', name, 'MATCHED', detail)
    finally:
        if not KEEP:
            shutil.rmtree(wd, ignore_errors=True)


JOB_LIST = []


def run_job(i):
    """Job i of JOB_LIST; one that raises cannot be judged: it is REGRESSED with the exception, and the run goes on."""
    fn, args = JOB_LIST[i]
    try:
        return fn(*args)
    except Exception as ex:   # noqa: BLE001 — the harness reports, never hides, a broken case
        name = args[0] if isinstance(args[0], str) else args[0].name if hasattr(args[0], 'name') else args[0][0]
        sec = {enc_case: 'enc', rate_case: 'rate', rate_port_case: 'rate', port_case: 'enc', bd_case: 'bd', gen_case: 'gen', invalid_case: 'invalid'}.get(fn) or args[1]
        sec = 'matrix' if name.startswith('m-') else sec
        return (sec, name, 'REGRESSED', 'cannot judge: %s: %s' % (type(ex).__name__, ex))


def main():
    unknown = SECTIONS - set(ALL_SECTIONS)
    if unknown:
        print('h264 conformance: no section %s (there are %s)' % (', '.join(sorted(unknown)), ', '.join(ALL_SECTIONS)))
        return 1
    if os.environ.get('H264_CONF_MEMORY', '') not in ('', 'all'):   # (another word would run the short section, unsaid)
        print('h264 conformance: H264_CONF_MEMORY is all or nothing, not %s' % os.environ['H264_CONF_MEMORY'])
        return 1
    os.chdir(ROOT)
    os.makedirs(WORK, exist_ok=True)
    for prog in (PROG, ENC_PROG):   # (a build that says it is done and writes nothing must not leave the last one's)
        if os.path.exists(prog):
            os.remove(prog)
    b = subprocess.run(['cyrius', 'build', 'programs/h264-conformance.cyr', PROG], capture_output=True, text=True)
    if b.returncode != 0:
        print('h264 conformance: driver build FAILED\n' + b.stdout[-2000:] + b.stderr[-2000:])
        return 1
    vecs = load_manifest()
    jobs = []
    for sec in ('trace', 'fftrace', 'refs', 'rewrite', 'decode', 'memory'):
        if sec in SECTIONS:
            jobs += [(jvt_case, (v, sec)) for v in vecs]
    if 'gen' in SECTIONS:
        jobs += [(gen_case, (c,)) for c in GEN_CASES]
    if SECTIONS & {'enc', 'rate', 'matrix', 'bd'}:
        b = subprocess.run(['cyrius', 'build', 'programs/h264-enc.cyr', ENC_PROG], capture_output=True, text=True)
        if b.returncode != 0:
            print('h264 conformance: encode driver build FAILED\n' + b.stdout[-2000:] + b.stderr[-2000:])
            return 1
    if 'bd' in SECTIONS:
        jobs += [(bd_case, c) for c in BD_CASES]   # (first: the longest cases)
    if 'rate' in SECTIONS:
        jobs += [(rate_case, (c,)) for c in RATE_CASES] + [(rate_port_case, ('r-port',))]
    if 'matrix' in SECTIONS:
        jobs += matrix_cases()
    if 'enc' in SECTIONS:
        jobs += [(enc_case, (c,)) for c in ENC_CASES] + [(port_case, c) for c in PORT_CASES]
        jobs += [(port_case, (name, vec, k, x, y, qp, step, 3, 64, 48, refs, dq, db))
                 for name, vec, k, step, x, y, qp, refs, dq, db in PORT_P_CASES]
    if 'invalid' in SECTIONS:
        seeds = os.listdir(os.path.join(ROOT, 'tests', 'h264', 'seeds'))
        jobs += [(invalid_case, (s[:-4],)) for s in sorted(seeds) if s.endswith('.264')]
    # worker PROCESSES, forked once the job list is made (a job's lambda guard does not pickle: each gets an index).
    # With threads every trace was compared under one interpreter lock, most of the gate's time (0.9.3)
    JOB_LIST.extend(jobs)
    with ProcessPoolExecutor(max_workers=JOBS, mp_context=multiprocessing.get_context('fork')) as ex:
        results = list(ex.map(run_job, range(len(jobs))))
    counts = {'MATCHED': 0, 'REGRESSED': 0, 'SKIPPED': 0}
    for res in results:
        if res is None:
            continue
        sec, name, verdict, detail = res
        counts[verdict] += 1
        print('%-9s %-7s %-34s %s' % (verdict, sec, name, detail))
    # whole sections have the cases they are known to have, each once, whatever was skipped (a case is known to be one
    # before it is skipped, but for a vector that could not be fetched: a section with a skip may have more, not fewer)
    if not ONLY.pattern:
        for sec in [x for x in ALL_SECTIONS if x in SECTIONS]:
            mine = [res for res in results if res is not None and res[0] == sec]
            skipped = any(res[2] == 'SKIPPED' for res in mine)
            if len({res[1] for res in mine}) < CASES[sec] or (len(mine) != CASES[sec] and not skipped):
                counts['REGRESSED'] += 1
                print('REGRESSED %-7s the section ran %d cases, %d by name, not its %d' % (
                    sec, len(mine), len({res[1] for res in mine}), CASES[sec]))
            if sec == 'rewrite' and all(res[2] == 'MATCHED' for res in mine):
                got = {k: sum(int(re.search(r'\b%s=(\d+)' % k, res[3]).group(1)) for res in mine) for k in REWRITE_TOTALS}
                if got != REWRITE_TOTALS:
                    counts['REGRESSED'] += 1
                    print('REGRESSED rewrite the section compared %s, not %s' % (got, REWRITE_TOTALS))
    part = [] if SECTIONS == set(ALL_SECTIONS) else ['sections ' + ','.join(x for x in ALL_SECTIONS if x in SECTIONS)]
    part += ['H264_CONF_ONLY=' + ONLY.pattern] if ONLY.pattern else []
    print('h264 conformance: %d matched, %d REGRESSED, %d skipped%s' % (
        counts['MATCHED'], counts['REGRESSED'], counts['SKIPPED'], ' (' + ', '.join(part) + ' alone)' if part else ''))
    if counts['MATCHED'] == 0 and counts['REGRESSED'] == 0 and counts['SKIPPED'] > 0:
        print('h264 conformance: EVERY CASE WAS SKIPPED: nothing was judged')
        return 2
    if sum(counts.values()) == 0:
        print('h264 conformance: NO CASE RAN (H264_CONF_ONLY matches none): nothing was judged')
        return 1
    if counts['REGRESSED'] > 0:
        return 1
    if counts['SKIPPED'] > 0:
        if ALLOW_SKIP:
            print('h264 conformance: INCOMPLETE (skips accepted by H264_CONF_ALLOW_SKIP=1)')
            return 0
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
