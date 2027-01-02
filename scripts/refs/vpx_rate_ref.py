#!/usr/bin/env python3
"""vpx_rate_ref.py vp8|vp9: what is VP8's and VP9's of drishti's rate controller (0.11.8; src/vp8_rate.cyr, src/vp9_rate.cyr), over
rc_ref.py's, which is the design of docs/adr/0004 written out again.

  * THE MODELS are fitted here, by least squares, to the rate curves measured with drishti's own encoders, and asserted to be what the
    sources have; the quantizers' tables, from which the steps come, are held to the standards' text where that is there
    (build/vpx-spec).
  * THE SCENARIOS: a picture's bits from an integer formula that both sides compute, through Controller.picture, which is written from
    the stated rules. tests/vp8_rate.tcyr and tests/vp9_rate.tcyr assert every index, every attempt and what is left.
  * replay: the controller run again over what a stream and its driver show. The gates (scripts/conformance-vp8.py and -vp9.py, section
    rate) hold the index of each frame to it.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rc_ref as rc  # noqa: E402
from rc_ref import AHEAD, CBR, CQ, INTER, KEY, VBR  # noqa: E402

# ac_qlookup of VP8 (RFC 6386, 14.1), index 0 to 127
VP8_AC = [*range(4, 58), *range(58, 117, 2), *range(119, 174, 3), *range(177, 230, 4), 234, 239, 245, *range(249, 285, 5)]

# ac_qlookup of VP9 for 8 bits (8.6.1), index 0 to 255
VP9_AC = [
    4, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35,
    36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63,
    64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91,
    92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 104, 106, 108, 110, 112, 114, 116, 118, 120, 122, 124, 126, 128,
    130, 132, 134, 136, 138, 140, 142, 144, 146, 148, 150, 152, 155, 158, 161, 164, 167, 170, 173, 176, 179, 182, 185,
    188, 191, 194, 197, 200, 203, 207, 211, 215, 219, 223, 227, 231, 235, 239, 243, 247, 251, 255, 260, 265, 270, 275,
    280, 285, 290, 295, 300, 305, 311, 317, 323, 329, 335, 341, 347, 353, 359, 366, 373, 380, 387, 394, 401, 408, 416,
    424, 432, 440, 448, 456, 465, 474, 483, 492, 501, 510, 520, 530, 540, 550, 560, 571, 582, 593, 604, 615, 627, 639,
    651, 663, 676, 689, 702, 715, 729, 743, 757, 771, 786, 801, 816, 832, 848, 864, 881, 898, 915, 933, 951, 969, 988,
    1007, 1026, 1046, 1066, 1087, 1108, 1129, 1151, 1173, 1196, 1219, 1243, 1267, 1292, 1317, 1343, 1369, 1396, 1423,
    1451, 1479, 1508, 1537, 1567, 1597, 1628, 1660, 1692, 1725, 1759, 1793, 1828]

# THE MEASURED RATE CURVES (0.11.8): the first 8 pictures of seven clips of real footage and a test pattern, looked at before they were used, by
# programs/vp8-enc.cyr at a fixed index; per ( clip, decide, pixels ): ( index, the key frame's bits, the mean of the seven inter
# frames' ). decide 16: inter frames by whole macroblocks, DC_PRED alone; 31: all but vectors for parts of a macroblock; 63: everything.
VP8_CURVES = [
    ('foreman', 16, 101376, [(0, 246304, 101358.9), (8, 140776, 37518.9), (16, 102232, 22668.6), (24, 82864, 16460.6),
        (32, 70432, 12904), (40, 61440, 10586.3), (48, 54600, 9051.4), (56, 47808, 7476.6), (64, 40024, 5739.4),
        (72, 34024, 4565.7), (80, 29392, 3840), (88, 24784, 3149.7), (96, 21072, 2516.6), (104, 18320, 2213.7),
        (112, 15616, 1886.9), (120, 13384, 1606.9), (127, 11712, 1460.6)]),
    ('foreman', 31, 101376, [(0, 206080, 98361.1), (8, 103128, 33464), (16, 70976, 20580.6), (24, 55520, 15469.7),
        (32, 46256, 12544), (40, 39072, 10481.1), (48, 34264, 8910.9), (56, 29512, 7272), (64, 24880, 5566.9),
        (72, 20768, 4429.7), (80, 18032, 3678.9), (88, 15808, 3037.7), (96, 14032, 2554.3), (104, 12392, 2122.3),
        (112, 10904, 1756.6), (120, 9568, 1561.1), (127, 8696, 1418.3)]),
    ('foreman', 63, 101376, [(0, 206080, 93896), (8, 103128, 31586.3), (16, 70976, 19310.9), (24, 55520, 14638.9),
        (32, 46256, 11915.4), (40, 39072, 10040), (48, 34264, 8494.9), (56, 29512, 6971.4), (64, 24880, 5411.4),
        (72, 20768, 4273.1), (80, 18032, 3630.9), (88, 15808, 2915.4), (96, 14032, 2425.1), (104, 12392, 2134.9),
        (112, 10904, 1753.1), (120, 9568, 1536), (127, 8696, 1409.1)]),
    ('calendar', 16, 101376, [(0, 473336, 256570.3), (8, 299152, 111949.7), (16, 235192, 68788.6),
        (24, 203592, 48963.4), (32, 183984, 38256), (40, 167264, 30481.1), (48, 155664, 24947.4),
        (56, 143792, 20334.9), (64, 119928, 15733.7), (72, 92184, 12866.3), (80, 78464, 9917.7), (88, 68392, 7516.6),
        (96, 59120, 5857.1), (104, 46832, 4794.3), (112, 38832, 3722.3), (120, 32568, 2813.7), (127, 26368, 2389.7)]),
    ('calendar', 31, 101376, [(0, 436728, 258995.4), (8, 264568, 112361.1), (16, 204936, 68411.4),
        (24, 175136, 48272), (32, 165296, 37726.9), (40, 149048, 30174.9), (48, 140112, 24475.4),
        (56, 129656, 19993.1), (64, 104864, 15283.4), (72, 81968, 12147.4), (80, 69600, 9666.3), (88, 60472, 7409.1),
        (96, 50872, 5701.7), (104, 41408, 4691.4), (112, 33672, 3664), (120, 27960, 2883.4), (127, 22688, 2481.1)]),
    ('calendar', 63, 101376, [(0, 436728, 228539.4), (8, 264568, 91784), (16, 204936, 52421.7), (24, 175136, 35438.9),
        (32, 165296, 27446.9), (40, 149048, 21897.1), (48, 140112, 17961.1), (56, 129656, 14534.9),
        (64, 104864, 11652.6), (72, 81968, 9293.7), (80, 69600, 7561.1), (88, 60472, 5990.9), (96, 50872, 4752),
        (104, 41408, 4004.6), (112, 33672, 3160), (120, 27960, 2614.9), (127, 22688, 2224)]),
    ('horses', 16, 99840, [(0, 359944, 224552), (8, 201016, 94232), (16, 147800, 59044.6), (24, 120480, 43205.7),
        (32, 101928, 33021.7), (40, 88128, 26798.9), (48, 77808, 22182.9), (56, 68344, 18350.9), (64, 56856, 14190.9),
        (72, 48488, 11462.9), (80, 42240, 9672), (88, 35696, 7763.4), (96, 30416, 6355.4), (104, 26016, 5320),
        (112, 22000, 4364.6), (120, 18544, 3700.6), (127, 15664, 3184)]),
    ('horses', 31, 99840, [(0, 335656, 228485.7), (8, 173528, 92897.1), (16, 124424, 57979.4), (24, 99008, 41885.7),
        (32, 82544, 32360), (40, 70264, 26067.4), (48, 61576, 21681.1), (56, 53808, 17973.7), (64, 44056, 13822.9),
        (72, 37552, 11168), (80, 32536, 9360), (88, 27464, 7690.3), (96, 23584, 6262.9), (104, 20200, 5256),
        (112, 17256, 4321.1), (120, 14720, 3616), (127, 12864, 3150.9)]),
    ('horses', 63, 99840, [(0, 335656, 214324.6), (8, 173528, 84233.1), (16, 124424, 52011.4), (24, 99008, 37586.3),
        (32, 82544, 28910.9), (40, 70264, 23180.6), (48, 61576, 19301.7), (56, 53808, 15899.4), (64, 44056, 12226.3),
        (72, 37552, 9897.1), (80, 32536, 8421.7), (88, 27464, 6922.3), (96, 23584, 5589.7), (104, 20200, 4798.9),
        (112, 17256, 4033.1), (120, 14720, 3436.6), (127, 12864, 2941.7)]),
    ('bubbles', 16, 99840, [(0, 396072, 163059.4), (8, 236008, 62961.1), (16, 175144, 38348.6), (24, 141440, 26740.6),
        (32, 118336, 19982.9), (40, 98856, 16050.3), (48, 83840, 12972.6), (56, 70664, 10397.7), (64, 56456, 7437.7),
        (72, 46216, 5848), (80, 38368, 4504), (88, 31488, 3532.6), (96, 25632, 2856), (104, 21032, 2266.3),
        (112, 16784, 1797.7), (120, 13576, 1428.6), (127, 10760, 1194.3)]),
    ('bubbles', 31, 99840, [(0, 377472, 164684.6), (8, 213120, 62803.4), (16, 154944, 37925.7), (24, 123480, 26418.3),
        (32, 102080, 19869.7), (40, 84296, 15571.4), (48, 70432, 12890.3), (56, 58720, 10251.4), (64, 47032, 7416),
        (72, 38624, 5850.3), (80, 31808, 4563.4), (88, 26336, 3602.3), (96, 22000, 2830.9), (104, 17816, 2218.3),
        (112, 14520, 1797.7), (120, 11552, 1414.9), (127, 9480, 1165.7)]),
    ('bubbles', 63, 99840, [(0, 377472, 147341.7), (8, 213120, 53224), (16, 154944, 31363.4), (24, 123480, 22021.7),
        (32, 102080, 16547.4), (40, 84296, 13276.6), (48, 70432, 10921.1), (56, 58720, 8794.3), (64, 47032, 6568),
        (72, 38624, 5192), (80, 31808, 4138.3), (88, 26336, 3331.4), (96, 22000, 2675.4), (104, 17816, 2188.6),
        (112, 14520, 1677.7), (120, 11552, 1378.3), (127, 9480, 1157.7)]),
    ('basket', 16, 99840, [(0, 273208, 79937.1), (8, 155800, 32608), (16, 114184, 20192), (24, 91824, 14454.9),
        (32, 76904, 10997.7), (40, 65800, 8745.1), (48, 57432, 7196.6), (56, 49024, 5780.6), (64, 39192, 4437.7),
        (72, 32688, 3419.4), (80, 27744, 2868.6), (88, 22768, 2266.3), (96, 18568, 1845.7), (104, 15416, 1600),
        (112, 12576, 1340.6), (120, 10344, 1081.1), (127, 8768, 913.1)]),
    ('basket', 31, 99840, [(0, 242432, 81859.4), (8, 127624, 32992), (16, 91352, 20466.3), (24, 72256, 14520),
        (32, 59656, 10933.7), (40, 50016, 8829.7), (48, 43104, 7193.1), (56, 36920, 5812.6), (64, 28936, 4483.4),
        (72, 24272, 3394.3), (80, 20432, 2830.9), (88, 16920, 2331.4), (96, 13984, 1881.1), (104, 11720, 1524.6),
        (112, 9696, 1256), (120, 8184, 1077.7), (127, 6992, 945.1)]),
    ('basket', 63, 99840, [(0, 242432, 74485.7), (8, 127624, 29051.4), (16, 91352, 17674.3), (24, 72256, 12390.9),
        (32, 59656, 9389.7), (40, 50016, 7401.1), (48, 43104, 6072), (56, 36920, 4926.9), (64, 28936, 3793.1),
        (72, 24272, 2916.6), (80, 20432, 2472), (88, 16920, 2025.1), (96, 13984, 1700.6), (104, 11720, 1408),
        (112, 9696, 1147.4), (120, 8184, 993.1), (127, 6992, 913.1)]),
    ('square', 16, 99840, [(0, 346792, 164137.1), (8, 227168, 76971.4), (16, 180288, 48557.7), (24, 153608, 33338.3),
        (32, 134536, 24321.1), (40, 120088, 18219.4), (48, 108928, 13989.7), (56, 97088, 10123.4),
        (64, 82656, 6532.6), (72, 70928, 4665.1), (80, 61600, 3592), (88, 52576, 2697.1), (96, 44584, 2150.9),
        (104, 38000, 1684.6), (112, 31840, 1390.9), (120, 26584, 1188.6), (127, 22720, 1037.7)]),
    ('square', 31, 99840, [(0, 327856, 167329.1), (8, 208232, 76844.6), (16, 163760, 47844.6), (24, 138632, 32779.4),
        (32, 120680, 23772.6), (40, 106800, 17932.6), (48, 95992, 13688), (56, 85616, 9773.7), (64, 71696, 6408),
        (72, 61408, 4585.1), (80, 53296, 3386.3), (88, 45400, 2672), (96, 38160, 2122.3), (104, 32368, 1784),
        (112, 27176, 1384), (120, 22936, 1201.1), (127, 19592, 1072)]),
    ('square', 63, 99840, [(0, 327856, 158057.1), (8, 208232, 72620.6), (16, 163760, 45298.3), (24, 138632, 31018.3),
        (32, 120680, 22147.4), (40, 106800, 16468.6), (48, 95992, 12513.1), (56, 85616, 8662.9), (64, 71696, 5588.6),
        (72, 61408, 3916.6), (80, 53296, 2891.4), (88, 45400, 2334.9), (96, 38160, 1889.1), (104, 32368, 1555.4),
        (112, 27176, 1240), (120, 22936, 1110.9), (127, 19592, 1005.7)]),
    ('testsrc2', 16, 101376, [(0, 107736, 54326.9), (8, 82280, 35642.3), (16, 69704, 27941.7), (24, 61312, 23016),
        (32, 55560, 19802.3), (40, 50168, 17443.4), (48, 46208, 15088), (56, 41568, 12853.7), (64, 36664, 10018.3),
        (72, 31616, 7315.4), (80, 28608, 5728), (88, 25760, 4467.4), (96, 22200, 3329.1), (104, 20056, 2633.1),
        (112, 17176, 1881.1), (120, 15288, 1541.7), (127, 13880, 1325.7)]),
    ('testsrc2', 31, 101376, [(0, 80984, 54489.1), (8, 60352, 36733.7), (16, 49920, 28692.6), (24, 43464, 23780.6),
        (32, 38800, 20324.6), (40, 34656, 17465.1), (48, 31328, 15140.6), (56, 28504, 12923.4), (64, 23264, 9845.7),
        (72, 19800, 6968), (80, 17840, 5800), (88, 15896, 4394.3), (96, 13888, 3338.3), (104, 12032, 2507.4),
        (112, 10256, 1757.7), (120, 8816, 1440), (127, 7968, 1241.1)]),
    ('testsrc2', 63, 101376, [(0, 80984, 49414.9), (8, 60352, 31618.3), (16, 49920, 24388.6), (24, 43464, 20161.1),
        (32, 38800, 17498.3), (40, 34656, 14962.3), (48, 31328, 13265.1), (56, 28504, 11226.3), (64, 23264, 8656),
        (72, 19800, 5984), (80, 17840, 5137.1), (88, 15896, 3952), (96, 13888, 2955.4), (104, 12032, 2273.1),
        (112, 10256, 1594.3), (120, 8816, 1344), (127, 7968, 1173.7)]),
]

# of VP9, by programs/vp9-enc.cyr: decide 64, blocks as large as they can be and DC_PRED; 109, all but the small blocks' parts and chroma's modes; 127,
# everything
VP9_CURVES = [
    ('foreman', 64, 101376, [(1, 460416, 360662.9), (16, 257888, 168826.3), (32, 181344, 107638.9),
        (48, 139448, 76816), (64, 112640, 57956.6), (80, 94184, 45132.6), (96, 80888, 36670.9), (112, 62832, 25452.6),
        (128, 49272, 17868.6), (144, 37432, 11494.9), (160, 28472, 7314.3), (176, 21312, 4605.7),
        (192, 15560, 2964.6), (208, 11296, 1817.1), (224, 8192, 1225.1), (240, 5936, 827.4), (255, 4312, 603.4)]),
    ('foreman', 109, 101376, [(1, 307480, 166484.6), (16, 164088, 63048), (32, 114608, 37283.4), (48, 90080, 26662.9),
        (64, 74456, 20852.6), (80, 63856, 17269.7), (96, 54952, 14652.6), (112, 44216, 11508.6), (128, 35456, 9146.3),
        (144, 27632, 6987.4), (160, 21296, 4962.3), (176, 15512, 3402.3), (192, 11752, 2300.6), (208, 8904, 1516.6),
        (224, 6848, 1048), (240, 4840, 750.9), (255, 3656, 537.1)]),
    ('foreman', 127, 101376, [(1, 298856, 164801.1), (16, 158224, 61452.6), (32, 110024, 36370.3),
        (48, 86224, 25901.7), (64, 71648, 20278.9), (80, 61288, 16820.6), (96, 53240, 14502.9), (112, 43200, 11529.1),
        (128, 34664, 9170.3), (144, 26872, 6955.4), (160, 20616, 4953.1), (176, 15256, 3297.1), (192, 11656, 2225.1),
        (208, 8784, 1515.4), (224, 6704, 1060.6), (240, 4816, 777.1), (255, 3576, 566.9)]),
    ('calendar', 64, 101376, [(1, 833016, 607549.7), (16, 589744, 372094.9), (32, 475592, 273344),
        (48, 404984, 216833.1), (64, 355232, 179061.7), (80, 316648, 152358.9), (96, 284368, 131114.3),
        (112, 237296, 102051.4), (128, 195472, 77988.6), (144, 154624, 55738.3), (160, 118512, 38204.6),
        (176, 85432, 24749.7), (192, 58160, 14669.7), (208, 37536, 7782.9), (224, 23000, 3678.9),
        (240, 13696, 1652.6), (255, 8240, 824)]),
    ('calendar', 109, 101376, [(1, 609416, 352656), (16, 402352, 168834.3), (32, 315432, 105481.1),
        (48, 264528, 73964.6), (64, 233632, 55454.9), (80, 212568, 43435.4), (96, 195296, 34922.3),
        (112, 171152, 25384), (128, 148896, 18708.6), (144, 131768, 13963.4), (160, 103848, 10736),
        (176, 74928, 7859.4), (192, 55624, 5386.3), (208, 38120, 3461.7), (224, 24520, 2126.9), (240, 14352, 1238.9),
        (255, 8208, 770.3)]),
    ('calendar', 127, 101376, [(1, 589136, 351366.9), (16, 387960, 167109.7), (32, 302792, 103792),
        (48, 254048, 72529.1), (64, 224568, 54033.1), (80, 204648, 42281.1), (96, 188144, 34020.6),
        (112, 165784, 24339.4), (128, 143696, 18044.6), (144, 127448, 13346.3), (160, 100160, 10262.9),
        (176, 72704, 7588.6), (192, 53680, 5355.4), (208, 36880, 3369.1), (224, 24296, 2078.9), (240, 14616, 1202.3),
        (255, 8288, 721.1)]),
    ('horses', 64, 99840, [(1, 621672, 511825.1), (16, 368184, 266739.4), (32, 267824, 179651.4),
        (48, 211864, 135546.3), (64, 176008, 108302.9), (80, 150320, 90220.6), (96, 131056, 76646.9),
        (112, 104512, 58667.4), (128, 83856, 44277.7), (144, 65088, 31993.1), (160, 49464, 22898.3),
        (176, 36792, 15565.7), (192, 25664, 10331.4), (208, 17760, 6771.4), (224, 12120, 4326.9), (240, 8008, 2637.7),
        (255, 5328, 1701.7)]),
    ('horses', 109, 99840, [(1, 449848, 317598.9), (16, 237976, 133771.4), (32, 168936, 84113.1), (48, 134064, 61816),
        (64, 113568, 48612.6), (80, 100216, 40052.6), (96, 89424, 33666.3), (112, 75160, 25680),
        (128, 63944, 20051.4), (144, 53048, 14992), (160, 43824, 11204.6), (176, 33656, 8146.3), (192, 24384, 5788.6),
        (208, 17728, 3970.3), (224, 12328, 2705.1), (240, 8464, 1777.1), (255, 5712, 1283.4)]),
    ('horses', 127, 99840, [(1, 448608, 320737.1), (16, 230712, 132490.3), (32, 160800, 82457.1),
        (48, 127648, 60569.1), (64, 107560, 47670.9), (80, 94440, 39250.3), (96, 84088, 33067.4),
        (112, 70872, 25357.7), (128, 60608, 19493.7), (144, 50448, 14707.4), (160, 42008, 10838.9),
        (176, 32832, 8025.1), (192, 23408, 5720), (208, 17112, 3912), (224, 12112, 2753.1), (240, 8336, 1830.9),
        (255, 5768, 1273.1)]),
    ('bubbles', 64, 99840, [(1, 680816, 446160), (16, 423240, 225251.4), (32, 315312, 150389.7),
        (48, 251672, 111365.7), (64, 209776, 87726.9), (80, 179160, 70739.4), (96, 155464, 58788.6),
        (112, 121936, 42715.4), (128, 94432, 29752), (144, 70328, 19542.9), (160, 50640, 12469.7), (176, 34968, 6904),
        (192, 23552, 3862.9), (208, 15576, 2157.7), (224, 9808, 1253.7), (240, 6072, 699.4), (255, 3856, 429.7)]),
    ('bubbles', 109, 99840, [(1, 488576, 215425.1), (16, 280008, 76410.3), (32, 211688, 42488), (48, 176560, 30260.6),
        (64, 153152, 23997.7), (80, 134912, 20347.4), (96, 121408, 17515.4), (112, 104000, 13920),
        (128, 80960, 11536), (144, 59784, 8746.3), (160, 45224, 6203.4), (176, 32048, 4198.9), (192, 22696, 2626.3),
        (208, 15408, 1638.9), (224, 9848, 950.9), (240, 6248, 622.9), (255, 3800, 395.4)]),
    ('bubbles', 127, 99840, [(1, 488288, 211076.6), (16, 273528, 72426.3), (32, 205752, 39899.4), (48, 171552, 27712),
        (64, 149232, 22330.3), (80, 131312, 19032), (96, 118464, 16317.7), (112, 101744, 13322.3),
        (128, 79040, 11035.4), (144, 58760, 8673.1), (160, 43864, 6064), (176, 31864, 4112), (192, 22128, 2646.9),
        (208, 15296, 1673.1), (224, 9880, 961.1), (240, 6176, 624), (255, 3832, 398.9)]),
    ('basket', 64, 99840, [(1, 496768, 243840), (16, 272648, 116184), (32, 197208, 75573.7), (48, 156696, 55846.9),
        (64, 130608, 43810.3), (80, 111528, 36108.6), (96, 97784, 30173.7), (112, 77648, 22344),
        (128, 61016, 16234.3), (144, 46000, 11674.3), (160, 34088, 7980.6), (176, 23400, 5253.7),
        (192, 16016, 3171.4), (208, 10760, 1950.9), (224, 6984, 1122.3), (240, 4576, 713.1), (255, 3160, 450.3)]),
    ('basket', 109, 99840, [(1, 330696, 117765.7), (16, 162880, 48322.3), (32, 119336, 30230.9), (48, 97352, 21912),
        (64, 84312, 17003.4), (80, 75224, 13797.7), (96, 67464, 11560), (112, 56920, 8737.1), (128, 48384, 6571.4),
        (144, 39856, 4960), (160, 29888, 3595.4), (176, 21624, 2484.6), (192, 15536, 1715.4), (208, 11064, 1146.3),
        (224, 7400, 765.7), (240, 4840, 568), (255, 3216, 377.1)]),
    ('basket', 127, 99840, [(1, 324088, 117938.3), (16, 155736, 47862.9), (32, 112472, 29837.7), (48, 91672, 21490.3),
        (64, 79224, 16689.1), (80, 70808, 13577.1), (96, 63800, 11265.1), (112, 53872, 8506.3), (128, 45920, 6546.3),
        (144, 37224, 4802.3), (160, 27944, 3508.6), (176, 20560, 2469.7), (192, 14960, 1729.1), (208, 10664, 1089.1),
        (224, 6984, 786.3), (240, 4744, 600), (255, 3160, 379.4)]),
    ('square', 64, 99840, [(1, 700544, 327145.1), (16, 472504, 165438.9), (32, 381016, 109406.9),
        (48, 326336, 78778.3), (64, 287624, 59984), (80, 257752, 46648), (96, 233168, 36794.3),
        (112, 195944, 24540.6), (128, 162504, 17170.3), (144, 129544, 11060.6), (160, 99848, 7281.1),
        (176, 72920, 4267.4), (192, 50880, 2613.7), (208, 33816, 1424), (224, 21176, 842.3), (240, 13080, 518.9),
        (255, 8368, 333.7)]),
    ('square', 109, 99840, [(1, 416400, 206739.4), (16, 267936, 93566.9), (32, 214272, 58966.9), (48, 184160, 41328),
        (64, 164688, 30794.3), (80, 150624, 24160), (96, 138256, 18945.1), (112, 120392, 12989.7),
        (128, 104248, 8981.7), (144, 88768, 5992), (160, 71928, 4062.9), (176, 55792, 2685.7), (192, 42688, 1730.3),
        (208, 31368, 1186.3), (224, 22072, 760), (240, 14376, 515.4), (255, 9032, 342.9)]),
    ('square', 127, 99840, [(1, 405872, 206626.3), (16, 258216, 93137.1), (32, 206568, 58038.9),
        (48, 178080, 41484.6), (64, 159160, 30160), (80, 145168, 23436.6), (96, 134048, 18563.4),
        (112, 116960, 12357.7), (128, 102208, 8540.6), (144, 87064, 5690.3), (160, 70576, 3864), (176, 54616, 2596.6),
        (192, 41992, 1710.9), (208, 30936, 1172.6), (224, 21920, 742.9), (240, 14688, 512), (255, 9224, 366.9)]),
    ('testsrc2', 64, 101376, [(1, 343920, 278434.3), (16, 239232, 180667.4), (32, 190320, 136564.6),
        (48, 159336, 111261.7), (64, 137344, 92974.9), (80, 121016, 80629.7), (96, 107912, 69917.7),
        (112, 89040, 53109.7), (128, 72064, 39993.1), (144, 56552, 27845.7), (160, 43408, 18115.4),
        (176, 32328, 10680), (192, 23840, 5877.7), (208, 17328, 3585.1), (224, 12632, 2081.1), (240, 9408, 1124.6),
        (255, 6520, 781.7)]),
    ('testsrc2', 109, 101376, [(1, 101488, 53444.6), (16, 78808, 37341.7), (32, 68664, 30266.3), (48, 61344, 25662.9),
        (64, 56080, 22713.1), (80, 51992, 20196.6), (96, 48160, 18450.3), (112, 42768, 15516.6),
        (128, 38160, 12909.7), (144, 33056, 10309.7), (160, 27080, 7378.3), (176, 21432, 4609.1),
        (192, 17400, 3078.9), (208, 13224, 1771.4), (224, 9856, 1107.4), (240, 7288, 749.7), (255, 4984, 552)]),
    ('testsrc2', 127, 101376, [(1, 84944, 52618.3), (16, 65648, 37164.6), (32, 55448, 29670.9), (48, 49488, 25286.9),
        (64, 44456, 22214.9), (80, 40656, 20068.6), (96, 37608, 18001.1), (112, 32864, 15211.4), (128, 28560, 12664),
        (144, 24008, 10114.3), (160, 19216, 7080), (176, 14224, 4325.7), (192, 11320, 3006.9), (208, 8440, 1515.4),
        (224, 6416, 1116.6), (240, 4888, 720), (255, 3304, 520)]),
]


def fit(curves, ac, least):
    """( C, B, S0, KI ) as src/rc.cyr takes them, Q16: log2( bits / pixel ) = B L + C L^2 + an offset for each curve, by least squares
    for key frames and for inter frames, L the log2 of the index's factor over the least; S0 the mean of the key frames' offsets, KI that of
    what an inter frame's is over its key frame's, both over the curves of more than the least decide level."""
    out, offs = [], []
    for col in (1, 2):
        a, y = [], []
        for i, (_, _, npix, rows) in enumerate(curves):
            for row in rows:
                at = math.log2(ac[row[0]] / least)
                a.append([at * at, at] + [float(j == i) for j in range(len(curves))])
                y.append(math.log2(row[col] / npix))
        x = rc.solve(a, y)
        out.append((round(x[0] * 65536), round(x[1] * 65536)))
        offs.append(x[2:])
        wrong = [sum(u * v for u, v in zip(r, x)) - t for r, t in zip(a, y)]
        print('  %s frames: %.3f log2 RMS, %.2f at most, over %d points' % (
            'inter' if col == 2 else 'key', math.sqrt(sum(v * v for v in wrong) / len(wrong)), max(abs(v) for v in wrong), len(wrong)))
    m = [i for i, c in enumerate(curves) if c[1] != min(d[1] for d in curves)]
    s0 = round(sum(offs[0][i] for i in m) / len(m) * 65536)
    ki = round(sum(offs[1][i] - offs[0][i] for i in m) / len(m) * 65536)
    return (out[0][0], out[1][0]), (out[0][1], out[1][1]), s0, ki


# the models: C, B (of a key frame, of an inter frame), S0, KI; and how far an inter frame's step may be from the last frame's
VP8_MODEL = ((-4309, -4402), (-19745, -43007), 81502, -59727, 1 << 16)
VP9_MODEL = ((-4500, -4648), (-15288, -35761), 111107, -61366, 1 << 16)
KEY_FINE = 43691                                    # two thirds of a doubling: how much finer a key frame is, with a target
AHEAD_FINE = 49152                                  # and VP9's frames ahead of their turn: three quarters of one


class Vp8Controller(rc.Controller):
    qtop, qleast = 127, 0
    ac_q, its, least = VP8_AC, VP8_MODEL, VP8_AC[0]

    def __init__(self, w, h, bps, num, den, qmin=0, qmax=None, **kw):
        super().__init__(None, 8, w, h, bps, num, den, max(qmin, self.qleast), self.qtop if qmax is None else qmax, **kw)

    def model(self):
        return self.its

    def lq(self, q):
        return rc.log2_q16(self.ac_q[q]) - rc.log2_q16(self.least)

    def as_encoder(self, keyint):
        """as the encoders have it: key frames are finer, the less the sooner the next one comes"""
        self.keyint = keyint
        self.fine = [KEY_FINE * (min(keyint, 17) - 1) // 16 if keyint else KEY_FINE, 0, AHEAD_FINE]
        return self


class Vp9Controller(Vp8Controller):
    qtop, qleast = 255, 1                           # (index 0 loses nothing: no target leads there)
    ac_q, its, least = VP9_AC, VP9_MODEL, VP9_AC[1]
    spare = 88                                      # (the byte that shows a picture again, and a superframe's index, 10 bytes at most)


CODECS = {'vp8': (Vp8Controller, VP8_CURVES), 'vp9': (Vp9Controller, VP9_CURVES)}


def size(ac, least, kind, k, q, bare):
    """A synthetic picture's bits: number k at the index q, or with nothing in it."""
    if bare:
        return 160 + 8 * (k % 3)
    step = ac[q] * 4 // least + 10
    if kind == 1:                                   # complexity rising
        return (3200000 if k == 0 else 400000 + 20000 * k) // step + 37 * ((k * 7) % 5)
    if kind == 2:                                   # a scene sixteen times harder from picture 8 on
        return (3200000 if k == 0 else 160000 if k < 8 else 2560000) // step
    if kind == 3:                                   # at no index less than 9000
        return 9000 + 200000 // step
    if kind == 4:                                   # a key frame every ten
        return (3000000 if k % 10 == 0 else 300000 + 9000 * (k % 10)) // step
    if kind == 6:                                   # another scene at 8 and at 14, harder and easier: a key frame of it, or an inter frame
        at = (0, 8, 14)[(k >= 8) + (k >= 14)]
        return ((3200000, 9000000, 700000) if k == at else (200000, 700000, 30000))[(k >= 8) + (k >= 14)] // step
    if kind == 8:                                   # the sixth fits nowhere
        return 600000 + 3600000 // step if k == 5 else (3200000 if k == 0 else 300000) // step
    if kind == 9:                                   # six that take more than their due at any index, and then easy ones
        return 650000 + 1000000 // step if k < 6 else 900000 // step
    if kind == 10:                                  # a still picture with a sensor's noise: eight times as steep as a model has it
        return 3200000 // step if k == 0 else 200 + (300000000 // step ** 4) ** 2 // 4000
    if kind == 11:                                  # a picture that stays for four: three of them have a fifteenth
        return (3200000 if k == 0 else 900000 if k % 4 == 1 else 60000) // step
    return 30000 - 100 * q                          # hardly fewer at a coarser index


SCENE = 3                                           # a picture that is opened as an inter frame, and becomes the key frame of another scene
SCENARIOS = [
    # name, w, h, bits a second, pictures a second, the range, the clip's length where it is told, kind, types, the controller's other settings
    ('A rising, 500 kb/s at 30, 24 pictures told', 352, 288, 500000, 30, 1, None, 24, 1, [KEY] + [INTER] * 23, {}),
    ('B a harder scene at 8, 600 kb/s at 30000/1001, not told, a range', 352, 288, 600000, 30000, 1001, (8, 92), 0, 2,
     [KEY] + [INTER] * 23, {}),
    ('C the same through CBR\'s 300 ms from 150', 352, 288, 600000, 30, 1, None, 24, 2, [KEY] + [INTER] * 23,
     dict(mode=CBR, buf_ms=300, init_ms=150)),
    ('D pictures of 9000 bits at least, 100 kb/s through 200 ms, a range: past it, and bare', 352, 288, 100000, 25, 1, (0, 70), 0, 3,
     [KEY] + [INTER] * 15, dict(mode=CBR, buf_ms=200, init_ms=150)),
    ('E key frames alone, the same: kept at the range\'s end', 352, 288, 100000, 25, 1, (0, 70), 0, 3, [KEY] * 8,
     dict(mode=CBR, buf_ms=200, init_ms=150, keyint=1)),
    ('F CQ, never below 50, a key frame every ten', 352, 288, 1000000, 25, 1, None, 30, 4,
     [KEY if k % 10 == 0 else INTER for k in range(30)], dict(mode=CQ, floor=50, keyint=10)),
    ('G a target that comes in the middle of a stream: the trial is an inter frame', 352, 288, 400000, 30, 1, None, 0, 2, [INTER] * 16, {}),
    ('I key frames four fifths of a doubling finer, every ten', 352, 288, 500000, 30, 1, None, 30, 4,
     [KEY if k % 10 == 0 else INTER for k in range(30)], dict(keyint=10, fine={KEY: 52429})),
    ('J one ahead of every five, half a doubling finer, through 400 ms from 300', 352, 288, 600000, 30, 1, (10, 127), 0, 2,
     [KEY] + [INTER if k % 6 else AHEAD for k in range(30)], dict(mode=CBR, buf_ms=400, init_ms=300, fine={AHEAD: 32768}, every=5)),
    ('K two ahead, that hardly any index makes small enough, and then no more', 352, 288, 200000, 30, 1, None, 20, 3,
     [KEY, AHEAD, INTER, INTER, INTER, AHEAD] + [INTER] * 9, dict(mode=CBR, buf_ms=200, init_ms=150, fine={AHEAD: 65536}, every=3)),
    ('L two ahead of their turn at odd places, where the plan has one every seven', 352, 288, 500000, 30, 1, None, 24, 1,
     [KEY, INTER, INTER, AHEAD, INTER, INTER, INTER, INTER, AHEAD] + [INTER] * 15, dict(fine={AHEAD: 32768}, every=7)),
    ('M one, and none is foreseen', 352, 288, 400000, 30, 1, None, 12, 4, [KEY, INTER, AHEAD] + [INTER] * 9, dict(fine={AHEAD: 20000})),
    ('O two more scenes, and a key frame at the first picture of each', 352, 288, 900000, 30, 1, None, 24, 6,
     [KEY] + [INTER if k not in (8, 14) else SCENE for k in range(1, 24)], dict(fine={KEY: 43691})),
    ('P the same through 30 ms, a range: the first one fits at no index, and there is no key frame', 352, 288, 300000, 30, 1, (0, 60), 0, 6,
     [KEY] + [INTER if k != 8 else SCENE for k in range(1, 20)], dict(mode=CBR, buf_ms=30, init_ms=30, keyint=11, fine={KEY: 43691})),
    ('Q a target in the middle of a stream, at the first picture of a scene', 352, 288, 500000, 30, 1, None, 9, 1, [SCENE] + [INTER] * 8, dict(fine={KEY: 43691})),
    ('R another scene between pictures ahead of their turn', 352, 288, 600000, 30, 1, None, 0, 6,
     [KEY, AHEAD, INTER, INTER, AHEAD, INTER, INTER, INTER, SCENE, INTER, AHEAD, INTER, INTER, INTER, SCENE, INTER, INTER], dict(fine={KEY: 43691, AHEAD: 32768}, every=3)),
    ('S one ahead of its turn that fits nowhere, and no picture behind it is held to its index', 352, 288, 600000, 30, 1, None, 17, 8,
     [KEY] + [INTER] * 4 + [AHEAD] + [INTER] * 12, dict(mode=CBR, buf_ms=300, init_ms=200, fine={AHEAD: 32768}, every=9)),
    ('T two pictures a second, then a tenth of the target, and more to come than was told', 352, 288, 1000000, 2, 1, None, 9, 9,
     [KEY] + [INTER] * 19, dict(change=(6, 100000, 14))),
    ('U a still picture with the noise of a sensor: the index comes to rest', 352, 288, 100000, 30, 1, None, 0, 10, [KEY] + [INTER] * 35, {}),
    ('V ten times the target between one ahead of its turn and its turn, and no picture is held to its index', 352, 288, 200000, 30, 1, None, 0, 1,
     [KEY, AHEAD] + [INTER] * 9, dict(fine={AHEAD: 32768}, every=8, change=(4, 2000000, 0))),
    ('W a key frame between one ahead of its turn and its turn, which has nothing of it then', 352, 288, 400000, 30, 1, None, 11, 4,
     [KEY, AHEAD, INTER, INTER, KEY] + [INTER] * 7, dict(fine={AHEAD: 32768}, every=5)),
    ('X a picture that stays for four: the one in four that has bits is heard', 352, 288, 300000, 30, 1, None, 40, 11, [KEY] + [INTER] * 39, {}),
    ('N more bits than there is use for', 352, 288, 90000000, 30, 1, None, 0, 4, [KEY] + [INTER] * 5, {}),
    ('H hardly fewer bits at a coarser index, 200 kb/s through 300 ms', 352, 288, 200000, 30, 1, None, 0, 5, [KEY] + [INTER] * 11,
     dict(mode=CBR, buf_ms=300, init_ms=100)),
]


def scenarios(cls):
    for name, w, h, bps, num, den, of, left, kind, types, more in SCENARIOS:
        least, most = of or (0, cls.qtop)
        more = dict(more)
        fine, every, change = more.pop('fine', {}), more.pop('every', 0), more.pop('change', None)
        ctl = cls(w, h, bps, num, den, least * (cls.qtop + 1) // 128, min(cls.qtop, most * (cls.qtop + 1) // 128), left=left, **more)
        if 'floor' in more:
            ctl.floor = more['floor'] * (cls.qtop + 1) // 128
        for t in fine:
            ctl.fine[t] = fine[t]
        ctl.every = ctl.foreseen = every
        yield name, types, drive(ctl, types, lambda k, q, bare: size(cls.ac_q, cls.least, kind, k, q, bare), change), ctl


def drive(ctl, types, size_of, change=None):
    """Each picture's index, 1000 more for a bare one, and every attempt given up: (picture, index, bits). change: before which picture there is another target, which, and how
    many pictures are told to be still to come."""
    out, gave = [], []
    for k, t in enumerate(types):
        if change and change[0] == k:
            ctl.set_target(change[1], ctl.fpsn, ctl.fpsd)
            ctl.left = change[2]
        if t == SCENE:                              # (as an inter frame it takes a third more)
            first = [True]

            def attempt(at, empty):
                return size_of(k, at, empty) * (4 if first and first.pop() else 3) // 3
            q, bare, lost = ctl.picture(INTER, attempt, lambda at: size_of(k, at, False))
        else:
            q, bare, lost = ctl.picture(t, lambda at, empty: size_of(k, at, empty))
        out.append(q + 1000 * bare)
        gave += [(k, *x) for x in lost]
    return out, gave


def steep(cls):
    """A controller whose model falls by half with every index, for pictures that do not: it asks for one index more each time, until the ninth."""
    ctl = cls(352, 288, 100000, 25, 1, mode=CBR, buf_ms=1000, init_ms=1000)
    ctl.lq = lambda q: q << 16
    ctl.C, ctl.B, ctl.S, ctl.ki, ctl.step_max = (0, 0), (-65536, -65536), [0] * 3, 0, 1 << 26
    return ctl


def replay(ctl, frames, trial):
    """The controller over what a stream and its driver show. frames: of each in the order of coding ( its name, its type as the controller is told it,
    its index, its bits, whether there is nothing in it, the attempts at it that were given up [ ( index, bits ) ], of one ahead of its turn how many pictures
    it is to the next such, and, of an inter frame that turned out the first of another scene and better as a key frame, the index at which it was tried and that
    one's bits, else None ); trial: ( the index of the first frame that is shown, as it was coded to measure the clip, its bits ), or None. Returns what is wrong, None for nothing."""
    for name, t, q, bits, bare, lost, every, scene in frames:
        todo = [(a, b, False) for a, b in lost] + [(q, bits, bare)]
        once = t != AHEAD and trial                 # (the first that is shown)
        if scene:                                   # (tried as an inter frame, of bits that nobody says; where the key frame's index is not another it stays)
            todo = [(scene[0], 1, False)] + todo[todo[0] == scene + (False,):]
            if once and trial != scene:
                return '%s: the trial is %s, and the key frame %s' % (name, trial, scene)
        elif once:
            todo = [trial + (False,)] + todo[todo[0] == trial + (False,):]
        trial, asked = None if once else trial, []
        if t == AHEAD:
            ctl.every = every

        def attempt(at, empty):
            asked.append(at)
            if len(asked) > len(todo):
                raise LookupError('one attempt more, at %d' % at)
            is_q, is_bits, is_bare = todo[len(asked) - 1]
            if (at, bool(empty)) != (is_q, bool(is_bare)):
                raise LookupError('attempt %d at %d%s, not at %d%s' % (len(asked), is_q, ', bare' * is_bare, at, ', bare' * empty))
            return is_bits
        try:
            got = ctl.picture(t, attempt, scene and (lambda at: scene[1]))
        except LookupError as e:
            return '%s: %s' % (name, e)
        if len(asked) != len(todo) or got != (q, bare, lost):
            return '%s: %d attempts of %d, kept %s, given up %s' % (name, len(asked), len(todo), got[:2], got[2])
    return None


def digest(vs):
    dg = 0
    for v in vs:
        dg = (dg * 31 + v) % (1 << 40)
    return dg


def standard(codec):
    """The codec's ac_qlookup out of its standard's text, None where that is not there."""
    if not os.path.isdir(os.path.join(rc.ROOT, 'build', 'vpx-spec')):
        return None
    if codec == 'vp8':
        import vp8_ref
        return vp8_ref.Tables().ac_q
    import vp9_ref
    return vp9_ref.Tables().ac_q[8]


def main(codec):
    """The known answers of the codec's suite."""
    cls, curves = CODECS[codec]
    there = standard(codec)
    assert there is None or there == cls.ac_q, [(i, a, b) for i, (a, b) in enumerate(zip(there, cls.ac_q)) if a != b][:4]
    print('ac_qlookup: %s; its steps, digest %d' % ('NOT CHECKED' if there is None else 'the standard\'s', digest(steps(cls))))
    got = fit(curves, cls.ac_q, cls.least)
    print('the model of %d curves: C %s, B %s, S0 %d, KI %d' % (len(curves), *got))
    assert got == cls.its[:4], cls.its
    ctl = cls(352, 288, 500000, 30, 1)
    ln = rc.log2_q16(352 * 288)
    at = [i * (cls.qtop + 1) // 8 for i in range(8)] + [cls.qtop]
    print('predicted at %s: key frames %s, inter frames %s' % (at, *[[ctl.bits(t, q, ln) for q in at] for t in (KEY, INTER)]))
    for name, _, (qs, gave), ctl in scenarios(cls):
        print('%s\n  %s\n  the trial %s; given up %d, digest %d, the first %s\n  behind it: scales %d %d %d, off target %d' % (
            name, ' '.join(map(str, qs)), ctl.trial, len(gave), digest([v for g in gave for v in g]), gave[:2], *ctl.S, ctl.off))
    ctl = steep(cls)
    qs, gave = drive(ctl, [INTER] * 2, lambda k, q, bare: 200 if bare else 150000 - q)
    print('a steep model: %s, given up %s' % (qs, gave))


def steps(cls):
    return [rc.log2_q16(v) - rc.log2_q16(cls.least) for v in cls.ac_q]


def cyrius(codec):
    """The codec's suite's known answers, as it has them: the digests of the model, and each scenario with what comes of it."""
    def n(v):
        return str(v) if v >= 0 else '0 - %d' % -v

    def told(name, qs, gave, ctl):
        text, lines = ' '.join(map(str, qs)), []
        while len(text) > 96:
            cut = text.rfind(' ', 0, 96) + 1
            lines.append(text[:cut])
            text = text[cut:]
        print('    is(%s,' % ('\n      + '.join('"%s"' % x for x in lines + [text])))
        print('      %s, %s, %s, %s, %s, %s, %d, %d, %d,\n      "%s");' % (
            *map(n, (*(ctl.trial or (-1, 0)), *ctl.S, ctl.off)), ctl.since, len(gave), digest([v for g in gave for v in g]), name.replace("'s", '')))

    cls = CODECS[codec][0]
    ctl, ln = cls(352, 288, 500000, 30, 1), rc.log2_q16(352 * 288)
    at = [i * (cls.qtop + 1) // 8 for i in range(8)] + [cls.qtop]
    print('# steps %d, key frames %d, inter frames %d' % (digest(steps(cls)), *[digest([ctl.bits(t, q, ln) for q in at]) for t in (KEY, INTER)]))
    for (name, w, h, bps, num, den, _, left, kind, types, more), (_, _, (qs, gave), ctl) in zip(SCENARIOS, scenarios(cls)):
        if 'change' in more:
            print('    other(%d, %d, %d);' % more['change'])
        if any(ctl.fine):
            print('    finer(%d, %d, %d);' % (ctl.fine[KEY], ctl.fine[AHEAD], ctl.foreseen))
        print('    scenario(%d, %d, %d, %d, %d, %d, %d, %d, %d, "%s", %d, %d, %d, %d, %d);' % (
            kind, w, h, bps, num, den, ctl.qmin, ctl.qmax, left, ''.join(map(str, types)), ctl.mode, ctl.buf_ms, ctl.init_ms, ctl.floor, ctl.keyint))
        told(name, qs, gave, ctl)
    print('    # steep')
    ctl = steep(cls)
    told('a model that says too much', *drive(ctl, [INTER] * 2, lambda k, q, bare: 200 if bare else 150000 - q), ctl)


if __name__ == '__main__':
    (cyrius if '--cyrius' in sys.argv else main)(sys.argv[1])
