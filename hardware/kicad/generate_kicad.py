# -*- coding: utf-8 -*-
"""Generate the KiCad project of the radar board (placement v0).

    python hardware/kicad/generate_kicad.py

Writes, in hardware/kicad/:
    udoppler-radar.kicad_pro   project: design rules + net classes (Multi-CB 4L-H01)
    udoppler-radar.kicad_pcb   board: outline, 4L-H01 stackup, GND planes, keep-outs,
                               every footprint placed as in hardware/floorplan.md
    udoppler-radar.kicad_dru   custom DRC rules (RF line widths)
    fp-lib-table               project library "udoppler" -> udoppler.pretty
    udoppler.pretty/           custom footprints (BGT24LTR11N16, Tx/Rx antenna black boxes)

Standard footprints are read from fp_cache/ (copies of the KiCad library) and embedded in
the board under their standard library names. Coordinates in this script are the
floorplan frame of hardware/floorplan/draw_floorplan.py: mm, origin at the bottom-left
board corner, y up. They are converted to KiCad's frame (y down, board at 100/100).

The antennas are BLACK BOXES here: a 28 x 28 mm courtyard and one port pad at the end of
the 50 ohm input line, at the position the real RingArray4x4 geometry has it.
"""
from pathlib import Path
import math
import json
import re
import uuid

import numpy as np

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
import rf_match  # noqa: E402

HERE = Path(__file__).resolve().parent
NAME = 'udoppler-radar'

# ---------------------------------------------------------------- board geometry (mm)
W, H = 90.4, 67.2                  # board outline: 1 lambda (12.4 mm) of frame around the
                                   # arrays on the free sides (left, right, top)
LF_H = 24.0                        # height of the low-frequency strip (analog + all digital)
ARRAY_PITCH = 40.0                 # Tx centre - Rx centre
Y_RF = 42.0                        # array centre line
RX_C, TX_C = (W / 2 - ARRAY_PITCH / 2, Y_RF), (W / 2 + ARRAY_PITCH / 2, Y_RF)
PORT = (13.804, 0.670)             # array input relative to array centre (RingArray4x4 v2,
                                   # Tx rotated -90 deg, Rx mirrored): Tx at (-13.8,+0.67)
ANT_HALF = 14.0                    # black-box courtyard half size
CHIP_C = (W / 2, Y_RF + PORT[1])   # RX (pin 3) and TX (pin 11) sit on the chip axis
H_SOUTH = 12.5                     # y of the two south mounting holes
DX = (W - 76.0) / 2                # LF-strip parts were placed for a 76 mm board: centre them
X0, Y0 = 100.0, 100.0              # board origin on the KiCad sheet


def k(x, y):
    """Floorplan frame (y up) -> KiCad frame (y down)."""
    return round(X0 + x, 4), round(Y0 + H - y, 4)


def uid():
    return str(uuid.uuid4())


# ---------------------------------------------------------------- BGT24LTR11N16 footprint
# TSNP-16-9, datasheet V1.33 Fig. 3 (outline) and Fig. 5 (recommended footprint):
# body 2.4 x 2.4, pitch 0.5, pads 0.25 x 0.25 on a 2.1 mm grid (centres at +-1.05),
# 5 pads on two opposite sides (1-5, 9-13), 3 pads on the other two (6-8, 14-16),
# centre pad 1.5 x 1.5 (paste 1.3 x 1.2). Drawn here turned so that pins 1-5 (RX side)
# face west and 9-13 (TX side) face east: pin 1 top-left, counter-clockwise (top view).
BGT = dict(body=2.4, pitch=0.5, pad=0.25, row=1.05, ep=1.5, ep_paste=(1.2, 1.3))
BGT_SOURCE = ('Datasheet V1.33 Fig. 3/5. Centre pad assumed GND (not named in the datasheet). '
              'RF launch/matching per UG133248, to be redone for 0.168 mm RO4350B.')


def bgt_pads():
    """Pad number -> (x, y) in KiCad local frame (y down), pin 1 top-left."""
    r, p = BGT['row'], BGT['pitch']
    pads = {}
    for i in range(5):                                # 1..5 west, top -> bottom
        pads[1 + i] = (-r, (i - 2) * p)
    for i in range(3):                                # 6..8 south, left -> right
        pads[6 + i] = ((i - 1) * p, r)
    for i in range(5):                                # 9..13 east, bottom -> top
        pads[9 + i] = (r, (2 - i) * p)
    for i in range(3):                                # 14..16 north, right -> left
        pads[14 + i] = ((1 - i) * p, -r)
    return pads


BGT_PIN = {1: 'VCC', 2: 'VEE', 3: 'RX', 4: 'VEE', 5: 'TX_ON', 6: 'IFQ', 7: 'IFI',
           8: 'DIV_OUT', 9: 'VCC_DIV', 10: 'VEE', 11: 'TX', 12: 'VEE', 13: 'R_TUNE',
           14: 'V_TUNE', 15: 'V_PTAT', 16: 'VCC_PTAT'}


def bgt_footprint():
    h = BGT['body'] / 2
    s = ('(footprint "BGT24LTR11N16_TSNP-16-9"\n\t(version 20260206)\n'
         '\t(generator "udoppler_generate_kicad")\n\t(layer "F.Cu")\n'
         '\t(descr "Infineon BGT24LTR11N16 24 GHz transceiver, TSNP-16-9 2.4x2.4 mm. %s")\n'
         '\t(tags "radar 24GHz TSNP BGT24")\n' % BGT_SOURCE)
    s += fp_text_props('REF**', 'BGT24LTR11N16', (0, -h - 1.0), (0, h + 1.0), 0.5)
    s += rect_lines(-h, -h, h, h, 'F.Fab', 0.05)
    c = h + 0.3
    s += rect_lines(-c, -c, c, c, 'F.CrtYd', 0.05)
    s += ('\t(fp_circle (center %g %g) (end %g %g) (stroke (width 0.1) (type solid)) '
          '(fill yes) (layer "F.SilkS"))\n' % (-h - 0.3, -h - 0.3, -h - 0.22, -h - 0.3))
    s += '\t(attr smd)\n'
    for n, (x, y) in bgt_pads().items():
        s += ('\t(pad "%d" smd rect (at %g %g) (size %g %g) '
              '(layers "F.Cu" "F.Mask") (pinfunction "%s"))\n'
              % (n, x, y, BGT['pad'], BGT['pad'], BGT_PIN[n]))
        s += ('\t(pad "" smd circle (at %g %g) (size %g %g) (layers "F.Paste"))\n'
              % (x, y, BGT['pad'], BGT['pad']))          # Fig. 5: round 0.25 apertures
    s += ('\t(pad "17" smd rect (at 0 0) (size %g %g) (layers "F.Cu" "F.Mask") '
          '(pinfunction "EP_GND"))\n' % (BGT['ep'], BGT['ep']))
    s += ('\t(pad "" smd roundrect (at 0 0) (size %g %g) (layers "F.Paste") '
          '(roundrect_rratio 0.15))\n' % BGT['ep_paste'])
    s += '\t(embedded_fonts no)\n)\n'
    return s


STD_LIB = {
    'QFN-': 'Package_DFN_QFN', 'LQFP-': 'Package_QFP', 'MSOP-': 'Package_SO',
    'SOT-23': 'Package_TO_SOT_SMD', 'Oscillator_': 'Oscillator', 'TestPoint_': 'TestPoint', 'Crystal_': 'Crystal',
    'USB_C_': 'Connector_USB', 'Tag-Connect': 'Connector', 'MountingHole': 'MountingHole',
    'R_0': 'Resistor_SMD', 'C_0': 'Capacitor_SMD', 'L_0': 'Inductor_SMD',
}


def font(size=1.0, th=0.15):
    return '(effects (font (size %g %g) (thickness %g)))' % (size, size, th)


def fp_text_props(ref, value, ref_at, val_at, fab_size=1.0):
    return ('\t(property "Reference" "%s" (at %g %g 0) (layer "F.SilkS") %s)\n'
            '\t(property "Value" "%s" (at %g %g 0) (layer "F.Fab") %s)\n'
            % (ref, *ref_at, font(), value, *val_at, font(fab_size)))


def rect_lines(x0, y0, x1, y1, layer, w):
    out = ''
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)),
                 ((x0, y1), (x0, y0))):
        out += ('\t(fp_line (start %g %g) (end %g %g) (stroke (width %g) (type solid)) '
                '(layer "%s"))\n' % (*a, *b, w, layer))
    return out


def antenna_footprint(which):
    """Black box of one 4x4 array: courtyard + one port pad facing the chip."""
    sgn = -1 if which == 'TX' else +1          # Tx port on its west edge, Rx on east
    px, py = sgn * PORT[0], -PORT[1]           # KiCad local frame (y down)
    hand = 'LHCP' if which == 'TX' else 'RHCP (mirror of Tx)'
    a = ANT_HALF
    s = ('(footprint "ANT_4x4_%s_BLACKBOX"\n\t(version 20260206)\n'
         '\t(generator "udoppler_generate_kicad")\n\t(layer "F.Cu")\n'
         '\t(descr "%s 4x4 CP patch array (ring-fed 2x2 SR sub-arrays, RingArray4x4 v2), '
         'BLACK BOX: courtyard and 50 ohm port only. Geometry export from patchsim later.")\n'
         '\t(tags "antenna array 24GHz")\n' % (which, which))
    s += fp_text_props('REF**', 'ANT %s 4x4 %s' % (which, hand), (0, -a - 1.5), (0, 0), 1.2)
    s += rect_lines(-12.8, -12.8, 12.8, 12.8, 'F.Fab', 0.12)       # patch extent
    s += rect_lines(-a, -a, a, a, 'F.CrtYd', 0.05)
    s += ('\t(fp_text user "patch extent 25.6 mm | port: 50 ohm MSL 0.35 mm" (at 0 2.5 0) '
          '(layer "F.Fab") %s)\n' % font(0.8, 0.1))
    s += ('\t(fp_line (start %g %g) (end %g %g) (stroke (width 0.35) (type solid)) '
          '(layer "F.Fab"))\n' % (px, py, px - sgn * 3.0, py))           # input line stub
    s += '\t(attr smd exclude_from_bom)\n'
    s += ('\t(pad "1" smd rect (at %g %g) (size 0.4 0.35) (layers "F.Cu"))\n'
          % (px - sgn * 0.2, py))
    s += '\t(embedded_fonts no)\n)\n'
    return s


# ---------------------------------------------------------------- footprint embedding
def lib_of(name):
    for pre, lib in STD_LIB.items():
        if name.startswith(pre):
            return lib
    raise KeyError(name)


def load_fp(name):
    if name.startswith(('BGT24', 'ANT_4x4')):
        return (HERE / 'udoppler.pretty' / (name + '.kicad_mod')).read_text(), 'udoppler'
    return (HERE / 'fp_cache' / (name + '.kicad_mod')).read_text(), lib_of(name)


SWAP = re.compile(r'"F\.(Cu|Mask|Paste|SilkS|Fab|CrtYd|Adhes)"')
COORD = re.compile(r'\((at|start|end|center|mid|xy) (-?[\d.]+) (-?[\d.]+)(?: (-?[\d.]+))?\)')


def flip_to_bottom(txt):
    """Library footprint (top side) -> the same footprint on the bottom side, stored the way
    KiCad stores it: local y mirrored (x kept), footprint rotation 180 deg (set in place()),
    pad/text angles -a + 180, F.* layers -> B.*, text mirrored. World result: the part
    mirrored in x about its centre, viewed from the bottom side."""
    def mir(m):
        key, x, y, a = m.group(1), float(m.group(2)), float(m.group(3)), m.group(4)
        out = '(%s %g %g' % (key, x + 0.0, -y + 0.0)
        if key == 'at':
            out += ' %g' % ((180.0 - (float(a) if a is not None else 0.0)) % 360 + 0.0)
        elif a is not None:
            out += ' %g' % float(a)
        return out + ')'
    txt = COORD.sub(mir, txt)
    # unlocked texts store an absolute angle: undo the +180 of the footprint rotation (-a)
    txt = re.sub(r'\(at (-?[\d.]+) (-?[\d.]+) (-?[\d.]+)\)(\s*\(unlocked yes\))',
                 lambda m: '(at %s %s %g)%s' % (m.group(1), m.group(2),
                                                (float(m.group(3)) - 180) % 360 + 0.0,
                                                m.group(4)), txt)
    txt = SWAP.sub(lambda m: '"B.%s"' % m.group(1), txt)
    txt = re.sub(r'(\(effects\s*\(font(?:\s*\([^()]*\))+\s*\))(\s*\))',
                 r'\1 (justify mirror)\2', txt)
    return txt


PADS = {}       # ref -> {pad name: (x, y, w, h)} in floorplan coordinates (y up)
PAD_RE = re.compile(r'\(pad "([^"]*)" (\w+) (\w+)\s*\(at (-?[\d.]+) (-?[\d.]+)(?: (-?[\d.]+))?\)'
                    r'\s*\(size ([\d.]+) ([\d.]+)\)')


PADLIST = []    # every copper pad / hole: dict(ref, name, x, y, w, h, shape, layers, net, kind)


def register_pads(ref, txt, x, y, rot, nets=None):
    """Pad centres/sizes of a placed footprint, in the floorplan frame (y up)."""
    import math
    c, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    d = {}
    starts = [m.start() for m in re.finditer(r'\(pad "', txt)]
    for i, st in enumerate(starts):
        blk = txt[st:starts[i + 1] if i + 1 < len(starts) else len(txt)]
        name, kind, shape = re.match(r'\(pad "([^"]*)" (\w+) (\w+)', blk).groups()
        at = re.search(r'\(at (-?[\d.]+) (-?[\d.]+)(?: (-?[\d.]+))?\)', blk)
        sz = re.search(r'\(size ([\d.]+) ([\d.]+)\)', blk)
        lay = re.search(r'\(layers ([^)]*)\)', blk).group(1)
        lx, ly, a = float(at.group(1)), float(at.group(2)), float(at.group(3) or 0)
        w, h = float(sz.group(1)), float(sz.group(2))
        if round(a) % 180 == 90:
            w, h = h, w
        sx, sy = lx * c + ly * s_, -lx * s_ + ly * c    # KiCad: positive angle = ccw on screen
        wx, wy = round(x + sx, 4), round(y - sy, 4)
        if kind in ('thru_hole', 'np_thru_hole') or '*.Cu' in lay:
            layers = {'F', 'B'}
        else:
            layers = {L for L in 'FB' if '"%s.Cu"' % L in lay}
        if not layers:
            continue                                    # paste / mask only
        PADLIST.append(dict(ref=ref, name=name, x=wx, y=wy, w=w, h=h, shape=shape,
                            layers=layers, kind=kind,
                            net=(nets or {}).get(name) if kind != 'np_thru_hole' else None))
        if name and name not in d:
            d[name] = (wx, wy, w, h)
    PADS[ref] = d


def pad(ref, name):
    return PADS[ref][name][:2]


def place(name, ref, value, x, y, nets=None, side='F', rot=0):
    """Embed a library footprint at floorplan position (x, y) on the top (F) or bottom (B)
    side; rot (F only, degrees ccw) is applied to the footprint and to the pad angles."""
    txt, lib = load_fp(name)
    if side == 'B':
        txt = flip_to_bottom(txt)
    elif rot:
        txt = re.sub(r'(\(pad "[^"]*" \w+ \w+\s*\(at -?[\d.]+ -?[\d.]+)(?: (-?[\d.]+))?\)',
                     lambda m: '%s %g)' % (m.group(1), (float(m.group(2) or 0) + rot) % 360),
                     txt)
    if re.match(r'(C|R|TP)\d', ref):          # small parts: reference designator on Fab only
        txt = re.sub(r'(\(property "Reference" "[^"]*".*?\(layer ")([FB])\.SilkS"',
                     r'\1\2.Fab"', txt, count=1, flags=re.S)
    X, Y = k(x, y)
    txt = re.sub(r'^\(footprint "([^"]+)"', '(footprint "%s:\\1"' % lib, txt, count=1)
    txt = re.sub(r'\n\s*\(version \d+\)', '', txt, count=1)
    txt = re.sub(r'\n\s*\(generator "[^"]*"\)', '', txt, count=1)
    txt = re.sub(r'\n\s*\(generator_version "[^"]*"\)', '', txt, count=1)
    lay = 'B.Cu' if side == 'B' else 'F.Cu'
    fp_rot = 180 if side == 'B' else rot
    rot = ' %g' % fp_rot if fp_rot else ''
    register_pads(ref, txt, x, y, fp_rot, nets)
    txt = txt.replace('(layer "%s")' % lay, '(layer "%s")\n\t(uuid "%s")\n\t(at %g %g%s)'
                      % (lay, uid(), X, Y, rot), 1)
    txt = re.sub(r'\(property "Reference" "[^"]*"', '(property "Reference" "%s"' % ref, txt,
                 count=1)
    txt = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" "%s"' % value, txt, count=1)
    if nets:   # assign nets to pads by pad number: {'1': 'GND'}
        def add_net(m, net):
            line = m.group(1)
            ins = ' (net %d "%s")' % (NETS[net], net)
            if line.count('(') == line.count(')'):          # one-line pad: stay inside it
                return line[:-1] + ins + ')'
            return line + ins
        for pad, net in nets.items():
            txt = re.sub(r'(\(pad "%s" [^\n]*)' % re.escape(pad),
                         lambda m, net=net: add_net(m, net), txt)
    return '\n'.join('\t' + l for l in txt.rstrip().split('\n')) + '\n'


NETS = {n: i + 1 for i, n in enumerate([
    'GND', 'VBUS', 'RF_RX', 'RF_TX', 'VBUS_F', '3V3_RF', '3V3_D', 'DIV_OUT', 'DIV_AC', 'RFINB',
    'V_TUNE', 'CP', 'LF_Z', 'TX_ON', 'R_TUNE', 'VCC_PTAT', 'IFI', 'IFQ', 'RSET', 'REF', 'REF_AC',
    'PLL_CE', 'PLL_CLK', 'PLL_DATA', 'PLL_LE', 'PLL_MUXOUT', 'PLL_TXDATA',
    '3V3_A', 'VREF', 'VREF_DIV', 'MODE_SEL', 'ADC_I', 'ADC_Q',
    'I_CWN', 'I_FMA', 'I_FMB', 'I_SIN', 'I_S1N', 'I_S1O', 'I_X', 'I_S2N', 'I_OUT',
    'Q_CWN', 'Q_FMA', 'Q_FMB', 'Q_SIN', 'Q_S1N', 'Q_S1O', 'Q_X', 'Q_S2N', 'Q_OUT',
    'USB_DP', 'USB_DN', 'CC1', 'CC2', 'SWDIO', 'SWCLK', 'SWO', 'NRST', 'BOOT0',
    'HSE_IN', 'HSE_OUT', 'VCAP1', 'VCAP2', 'V12PHY', 'REXT', 'VBUS_D'])}
USB_NETS = {'A1': 'GND', 'B12': 'GND', 'A12': 'GND', 'B1': 'GND', 'SH': 'GND',
            'A4': 'VBUS', 'B9': 'VBUS', 'B4': 'VBUS', 'A9': 'VBUS',
            'A6': 'USB_DP', 'B6': 'USB_DP', 'A7': 'USB_DN', 'B7': 'USB_DN',
            'A5': 'CC1', 'B5': 'CC2'}

C04, R04, C06 = 'C_0402_1005Metric', 'R_0402_1005Metric', 'C_0603_1608Metric'

# ---- I/Q baseband (top side), values from hardware/baseband/baseband_design.py
BB_X = {'I': 48.7, 'Q': 22.4}    # I east of the U1 corridor, Q above the MCU
BB_MIRROR = {'I': -1, 'Q': +1}  # I is mirrored so both mode switches sit on the outer side
BB_VAL = dict(C_CW='470nF', R_CW='16k', C_A='1.5nF', R_A='4k7', C_B='150pF', R_B='47k',
              R_G='1k', R_F='10k', C_F='6.8pF', R1='1k', R2='6k8', R3='2k2', C1='220pF',
              C2='10pF', R_ADC='47R', C_ADC='470pF', C_DEC='100nF')
# name: (footprint, dx, y, rot, pad1 net, pad2 net)   nets with '*' get the channel letter
BB_CH = {
    'C_CW': (C04, +1.4, 24.6, 0, 'IF*', '*_CWN'),
    'C_A': (C04, -1.4, 24.6, 0, 'IF*', '*_FMA'),
    'R_CW': (R04, +1.4, 23.0, 0, '*_CWN', 'VREF'),
    'R_A': (R04, -1.4, 23.0, 0, '*_FMA', 'VREF'),
    'C_B': (C04, +1.4, 21.4, 0, '*_FMA', '*_FMB'),
    'R_B': (R04, -1.4, 21.4, 0, '*_FMB', 'VREF'),
    'R_F': (R04, -2.8, 19.8, 0, '*_S1N', '*_S1O'),
    'C_F': (C04, 0.0, 19.8, 0, '*_S1N', '*_S1O'),
    'R_G': (R04, +2.8, 19.8, 0, '*_S1N', 'VREF'),
    'C_DEC': (C04, -2.8, 16.4, 90, '3V3_A', 'GND'),
    'R1': (R04, +2.8, 15.6, 90, '*_S1O', '*_X'),
    'R2': (R04, -2.8, 11.8, 0, '*_X', '*_OUT'),
    'C2': (C04, 0.0, 11.8, 0, '*_S2N', '*_OUT'),
    'R3': (R04, +2.8, 11.8, 0, '*_X', '*_S2N'),
    'C1': (C04, -2.8, 10.2, 0, '*_X', 'GND'),
    'R_ADC': (R04, 0.0, 10.2, 0, '*_OUT', 'ADC_*'),
    'C_ADC': (C04, +2.8, 10.2, 0, 'ADC_*', 'GND'),
}
BB_PARTS, BB_NETS = [], {}
for _ch, _base, _u in (('I', 100, 'U3'), ('Q', 200, 'U4')):
    _x0 = BB_X[_ch]
    _cnt = {'C': 0, 'R': 0}
    for _nm, (_fp, _dx, _y, _rot, _n1, _n2) in BB_CH.items():
        _k = 'C' if _fp == C04 else 'R'
        _cnt[_k] += 1
        _ref = '%s%d' % (_k, _base + _cnt[_k])
        BB_PARTS.append((_ref, _fp, BB_VAL[_nm], _x0 + 1.35 * BB_MIRROR[_ch] * _dx, _y, 'F', _rot))
        BB_NETS[_ref] = {'1': _n1.replace('*', _ch), '2': _n2.replace('*', _ch)}
    # ADA4807-2 turned 90 deg: half B (pins 5-7, top) = stage 1, half A (pins 1-3) = MFB
    BB_PARTS.append((_u, 'MSOP-8_3x3mm_P0.65mm', 'ADA4807-2 (%s)' % _ch, _x0, 15.6, 'F', 90))
    BB_NETS[_u] = {'1': _ch + '_OUT', '2': _ch + '_S2N', '3': 'VREF', '4': 'GND',
                   '5': _ch + '_SIN', '6': _ch + '_S1N', '7': _ch + '_S1O', '8': '3V3_A'}
BB_PARTS += [
    # one SPDT mode switch per channel (TS5A3157, SOT-23-6), next to the CW node
    ('U5', 'SOT-23-6', 'TS5A3157 (I mode switch)', BB_X['I'] - 6.5, 21.9, 'F', 0),
    ('C301', C04, '100nF', BB_X['I'] - 6.0, 18.9, 'F', 0),
    ('U10', 'SOT-23-6', 'TS5A3157 (Q mode switch)', BB_X['Q'] + 6.5, 21.9, 'F', 0),
    ('C305', C04, '100nF', BB_X['Q'] + 6.0, 18.9, 'F', 0),
    ('U6', 'SOT-23-6', 'ADA4807-1 (VREF buffer)', 39.6, 15.6, 'F', 0),
    ('R301', R04, '10k', 38.9, 19.0, 'F', 90),
    ('R302', R04, '10k', 40.3, 19.0, 'F', 90),
    ('C302', C04, '1uF', 39.6, 12.9, 'F', 0),
    ('C303', C04, '100nF', 39.6, 11.5, 'F', 0),
    ('FB2', 'L_0603_1608Metric', 'Ferrite 3V3_A', 39.6, 9.9, 'F', 0),
    ('C304', C06, '10uF', 39.6, 8.3, 'F', 0),
]
BB_NETS.update({
    # TS5A23157: 1 IN1, 2 NO1, 3 GND, 4 NO2, 5 IN2, 6 COM2, 7 NC2, 8 V+, 9 NC1, 10 COM1
    # IN high (FMCW) = COM-NO: NO = 33 kHz path, NC = 20 Hz path. Switch 1 = I, 2 = Q.
    # TS5A3157 (DBV): 1 NO, 2 GND, 3 NC, 4 COM, 5 V+, 6 IN; IN high (FMCW) = COM-NO
    'U5': {'1': 'I_FMB', '2': 'GND', '3': 'I_CWN', '4': 'I_SIN', '5': '3V3_A', '6': 'MODE_SEL'},
    'U10': {'1': 'Q_FMB', '2': 'GND', '3': 'Q_CWN', '4': 'Q_SIN', '5': '3V3_A', '6': 'MODE_SEL'},
    'C301': {'1': '3V3_A', '2': 'GND'}, 'C305': {'1': '3V3_A', '2': 'GND'},
    # ADA4807-1 (SOT-23-6): 1 OUT, 2 V-, 3 +IN, 4 -IN, 5 DISABLE (high = on), 6 V+
    'U6': {'1': 'VREF', '2': 'GND', '3': 'VREF_DIV', '4': 'VREF', '5': '3V3_A', '6': '3V3_A'},
    'R301': {'1': '3V3_A', '2': 'VREF_DIV'}, 'R302': {'1': 'VREF_DIV', '2': 'GND'},
    'C302': {'1': 'VREF_DIV', '2': 'GND'}, 'C303': {'1': '3V3_A', '2': 'GND'},
    'FB2': {'1': '3V3_RF', '2': '3V3_A'}, 'C304': {'1': '3V3_A', '2': 'GND'},
})

# ---- digital (bottom side): STM32F723VET6 (LQFP-100 with the USB-HS PHY) and its parts
J1X = 7.5                         # USB-C at the south-west corner, west of the USB-HS pins
# (PB14/PB15); 2 mm further west (2026-12-08) so REXT / V12PHY / pin-54 parts fit in the
# corner between J1 and the MCU, south of the USB pair
DIG_PARTS = [
    ('C401', C04, '100nF', 34.9, 14.7, 'B'), ('C413', C04, '100nF', 34.9, 9.95, 'B'),
    ('C410', C04, '100nF', 34.9, 8.75, 'B'), ('C409', C04, '1uF', 37.0, 7.6, 'B'),
    ('C414', C04, '12pF', 40.7, 13.05, 'B'), ('C415', C04, '12pF', 40.7, 11.45, 'B'),
    ('C402', C04, '100nF', 32.6, 2.2, 'B'), ('C407', C04, '2.2uF', 20.6, 2.0, 'B'),
    ('C403', C04, '100nF', 17.6, 2.0, 'B'),
    # pins 55 V12PHY / 54 VDD / 53 REXT (y 8.0 / 7.5 / 7.0): parts within ~2 mm of their pins,
    # south of the USB pair (pins 56/57), so neither has to cross the other
    ('C411', C04, '2.2uF', 15.4, 7.3, 'B'), ('C412', C04, '100nF', 15.4, 6.1, 'B'),
    ('R401', R04, '3k0 1%', 15.4, 4.9, 'B'), ('C408', C04, '2.2uF', 14.6, 16.2, 'B'),
    ('C404', C04, '100nF', 14.6, 17.4, 'B'),
    ('R402', R04, '10k', 28.2, 22.2, 'B'), ('C405', C04, '100nF', 31.2, 22.2, 'B'),
    ('C406', C06, '4.7uF', 23.0, 22.2, 'B'),
    # USB-C entry corner (EMC): ESD array on D+/D-, the VBUS ferrite and the CC pull-downs
    # sit between J1 and the MCU, so nothing unfiltered or unprotected leaves the corner
    # CC pull-downs off the D+/D- path between J1 and U11 (CC2 west, CC1 east of U11)
    ('R403', R04, '5k1', 13.6, 12.9, 'B'), ('R404', R04, '5k1', 5.9, 9.4, 'B'),
    ('U11', 'SOT-23-6', 'USBLC6-2SC6 (USB ESD)', 11.3, 10.3, 'B'),
]
_D = '3V3_D'
DIG_NETS = {
    'U7': {'6': _D, '11': _D, '27': _D, '50': _D, '75': _D, '100': _D, '54': _D,
           '10': 'GND', '26': 'GND', '49': 'GND', '74': 'GND', '99': 'GND', '19': 'GND',
           '20': '3V3_A', '21': '3V3_A', '12': 'HSE_IN', '13': 'HSE_OUT', '14': 'NRST',
           '22': 'ADC_I', '33': 'ADC_Q', '25': 'PLL_MUXOUT', '28': 'PLL_LE', '29': 'PLL_CLK',
           '31': 'PLL_DATA', '32': 'PLL_CE', '34': 'PLL_TXDATA', '35': 'TX_ON', '36': 'MODE_SEL', '48': 'VCAP1', '73': 'VCAP2', '53': 'REXT', '55': 'V12PHY',
           '56': 'USB_DN', '57': 'USB_DP', '72': 'SWDIO', '76': 'SWCLK', '89': 'SWO',
           '94': 'BOOT0'},
    'Y2': {'1': 'HSE_IN', '3': 'HSE_OUT', '2': 'GND', '4': 'GND'},
    'J2': {'1': _D, '2': 'SWDIO', '3': 'NRST', '4': 'SWCLK', '5': 'GND', '6': 'SWO'},
    'C401': {'1': _D, '2': 'GND'}, 'C413': {'2': 'NRST', '1': 'GND'},
    'C410': {'1': '3V3_A', '2': 'GND'}, 'C409': {'1': '3V3_A', '2': 'GND'},
    'C414': {'1': 'HSE_IN', '2': 'GND'}, 'C415': {'1': 'HSE_OUT', '2': 'GND'},
    'C402': {'1': _D, '2': 'GND'}, 'C407': {'1': 'VCAP1', '2': 'GND'},
    'C403': {'1': _D, '2': 'GND'}, 'C411': {'1': 'V12PHY', '2': 'GND'},
    'C412': {'1': _D, '2': 'GND'}, 'R401': {'1': 'REXT', '2': 'GND'},
    'C408': {'1': 'VCAP2', '2': 'GND'}, 'C404': {'1': _D, '2': 'GND'},
    'R402': {'1': 'BOOT0', '2': 'GND'}, 'C405': {'1': _D, '2': 'GND'},
    'C406': {'1': _D, '2': 'GND'},
    'R403': {'1': 'CC1', '2': 'GND'}, 'R404': {'2': 'CC2', '1': 'GND'},
    # USBLC6-2SC6 (SOT-23-6): 1/6 I/O1, 3/4 I/O2 (pass-through pairs), 2 GND, 5 VBUS
    'U11': {'1': 'USB_DP', '6': 'USB_DP', '3': 'USB_DN', '4': 'USB_DN', '2': 'GND',
            '5': 'VBUS'},
}
NEW_REFS = {r[0] for r in BB_PARTS + DIG_PARTS} | {'U7', 'Y2', 'J2', 'U9', 'C32', 'C33', 'Y1', 'C8', 'C9'}


# ---- extra parts: ref, footprint, value, x, y, side, rot (floorplan frame)
CX, CY = CHIP_C


def c(dx, dy):
    """Point relative to the centre of U1 (floorplan frame, y up)."""
    return (round(CX + dx, 4), round(CY + dy, 4))


EXTRA_PARTS = [
    ('C1', C04, '1uF', *c(-1.45, 2.9), 'F', 90),
    ('R3', R04, '0R (VCC_PTAT = 0 V: DIV/16)', *c(-0.5, 2.9), 'F', 90),
    ('R1', R04, '16k (R_TUNE, verify)', *c(1.05, 2.9), 'F', 90),
    ('C2', C04, '1uF', *c(1.9, -2.9), 'F', 90),
    ('TP1', 'TestPoint_Pad_D1.0mm', 'IFI', *c(-1.0, -18.0), 'F', 0),
    ('TP3', 'TestPoint_Pad_D1.0mm', 'TX_ON', *c(-1.6, -6.2), 'F', 0),
    ('TP2', 'TestPoint_Pad_D1.0mm', 'IFQ', *c(-2.8, -16.17), 'F', 0),
    # PLL (U2 at 59.2, 16.5)
    ('C6', C04, '100pF', 54.9, 15.75, 'F', 0),
    ('C7', C04, '100pF', 55.2, 17.6, 'F', 0),
    ('C10', C04, '100nF', 55.0, 13.3, 'F', 0),
    ('C8', C04, '100pF', 60.2, 12.6, 'F', 0),
    ('C12', C04, '100nF', 63.0, 19.2, 'F', 0),
    ('C9', C04, '100nF', 67.4, 15.6, 'F', 0),
    ('R24', R04, '5k1 (RSET)', 58.45, 20.4, 'F', 90),
    ('C21', C04, 'TBD (loop filter)', 57.2, 24.1, 'F', 90),
    ('R21', R04, 'TBD (loop filter)', 59.5, 22.5, 'F', 0),
    ('C22', C04, 'TBD (loop filter)', 61.6, 22.5, 'F', 0),
    ('R22', R04, 'TBD (loop filter)', 55.2, 22.5, 'F', 0),
    ('C23', C04, 'TBD (loop filter)', 54.72, 24.1, 'F', 90),
    # power, bottom side (L4)
    ('C20', C06, '10uF', 59.0, 7.6, 'B', 0),
    ('C30', C04, '1uF', 69.4, 7.6, 'B', 0),
    ('C31', C04, '1uF', 59.6, 10.6, 'B', 0),
    ('C32', C04, '1uF', 14.0, 23.9, 'B', 0),        # U9 input (VBUS_D), at VIN/EN
    ('C33', C04, '1uF', 8.0, 24.0, 'B', 0),         # U9 output (3V3_D), at VOUT
]

PART_NETS = {
    'U1': {'1': '3V3_RF', '2': 'GND', '3': 'RF_RX', '4': 'GND', '5': 'TX_ON', '6': 'IFQ',
           '7': 'IFI', '8': 'DIV_OUT', '9': '3V3_RF', '10': 'GND', '11': 'RF_TX', '12': 'GND',
           '13': 'R_TUNE', '14': 'V_TUNE', '16': 'VCC_PTAT', '17': 'GND'},
    # ADF4159 (LFCSP-24): 1 CPGND, 2-3 AGND, 4 RFINB, 5 RFINA, 6-8 AVDD, 9 REFIN, 10 DGND,
    # 11 SDGND, 12 TXDATA, 13 CE, 14 CLK, 15 DATA, 16 LE, 17 MUXOUT, 18 SDVDD, 19 DVDD,
    # 20-21 SW1/SW2 (fast lock, unused), 22 VP, 23 RSET, 24 CP, EP = AGND
    'U2': {'1': 'GND', '2': 'GND', '3': 'GND', '4': 'RFINB', '5': 'DIV_AC', '6': '3V3_RF',
           '7': '3V3_RF', '8': '3V3_RF', '9': 'REF_AC', '10': 'GND', '11': 'GND',
           '12': 'PLL_TXDATA', '13': 'PLL_CE', '14': 'PLL_CLK', '15': 'PLL_DATA',
           '16': 'PLL_LE', '17': 'PLL_MUXOUT', '18': '3V3_RF', '19': '3V3_RF',
           '22': '3V3_RF', '23': 'RSET', '24': 'CP', '25': 'GND'},
    'Y1': {'2': 'GND', '3': 'REF', '4': '3V3_RF'},      # 1 = E/D, not connected
    'FB1': {'2': 'VBUS', '1': 'VBUS_F'},
    'FB3': {'2': 'VBUS', '1': 'VBUS_D'},
    'U8': {'1': 'VBUS_F', '2': 'GND', '3': 'VBUS_F', '5': '3V3_RF'},
    'U9': {'1': 'VBUS_D', '2': 'GND', '3': 'VBUS_D', '5': '3V3_D'},   # own ferrite FB3
    'C1': {'1': '3V3_RF', '2': 'GND'}, 'R3': {'1': 'VCC_PTAT', '2': 'GND'},
    'R1': {'1': 'R_TUNE', '2': 'GND'}, 'C2': {'2': '3V3_RF', '1': 'GND'},
    'C6': {'1': 'DIV_OUT', '2': 'DIV_AC'}, 'C7': {'1': 'GND', '2': 'RFINB'},
    'C8': {'2': 'REF', '1': 'REF_AC'}, 'C9': {'2': '3V3_RF', '1': 'GND'},
    'C10': {'2': '3V3_RF', '1': 'GND'}, 'C12': {'1': '3V3_RF', '2': 'GND'},
    'R24': {'1': 'RSET', '2': 'GND'},
    'C21': {'1': 'CP', '2': 'GND'}, 'R21': {'1': 'CP', '2': 'LF_Z'}, 'C22': {'1': 'LF_Z', '2': 'GND'},
    'R22': {'2': 'CP', '1': 'V_TUNE'}, 'C23': {'1': 'V_TUNE', '2': 'GND'},
    'TP1': {'1': 'IFI'}, 'TP3': {'1': 'TX_ON'}, 'TP2': {'1': 'IFQ'}, 'C20': {'2': 'VBUS_F', '1': 'GND'}, 'C30': {'2': 'VBUS_F', '1': 'GND'},
    'C31': {'1': '3V3_RF', '2': 'GND'}, 'C32': {'2': 'VBUS_D', '1': 'GND'},
    'C33': {'1': '3V3_D', '2': 'GND'},
    **BB_NETS, **DIG_NETS,
    'ANT1': {'1': 'RF_RX'},
    'ANT2': {'1': 'RF_TX'},
}
NET_BY_ID = {v: k_ for k_, v in NETS.items()}
U1_NETS = set(PART_NETS['U1'].values())

# ref, footprint, value, x, y   (floorplan frame, mm) -- see hardware/floorplan.md
PARTS = [   # ref, footprint, value, x, y, side
    ('ANT1', 'ANT_4x4_RX_BLACKBOX', 'ANT Rx 4x4', *RX_C, 'F'),
    ('ANT2', 'ANT_4x4_TX_BLACKBOX', 'ANT Tx 4x4', *TX_C, 'F'),
    ('U1', 'BGT24LTR11N16_TSNP-16-9', 'BGT24LTR11N16', *CHIP_C, 'F'),
    # --- top face (L1), analog / RF strip: PLL, TCXO, baseband
    ('U2', 'QFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm', 'ADF4159 (LFCSP-24, verify EP)', 52.0 + DX, 16.5, 'F'),
    ('Y1', 'Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm', 'TCXO 50MHz', 67.4, 13.2, 'F'),
    *BB_PARTS,
    # --- bottom face (L4), everything digital: MCU, USB, power (nothing under the arrays)
    ('U7', 'LQFP-100_14x14mm_P0.5mm', 'STM32F723VET6', 18.0 + DX, 12.0, 'B'),
    ('Y2', 'Crystal_SMD_3225-4Pin_3.2x2.5mm', '25MHz (HSE)', 37.4, 12.25, 'B'),  # over GND
    ('J2', 'Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical', 'SWD', 8.0, 19.5, 'B'),
    ('J1', 'USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal', 'USB-C', J1X, 3.675, 'B'),
    *DIG_PARTS,
    ('FB1', 'L_0603_1608Metric', 'BLM18PG221SN1D (VBUS_F, RF)', 10.4, 14.2, 'B'),   # USB-C entry
    ('FB3', 'L_0603_1608Metric', 'BLM18PG221SN1D (VBUS_D, digital)', 10.4, 16.2, 'B'),
    ('U8', 'SOT-23-5', 'TLV75733P 3V3_RF', 65.6, 9.0, 'B'),
    ('U9', 'SOT-23-5', 'TLV75733P 3V3_D', 11.0, 23.6, 'B'),   # next to FB3: short VBUS_D, 3V3_D at the MCU's NW corner
    # --- electrical parts around U1 / PLL / power (positions: see electrical())
    *EXTRA_PARTS,
    # --- mounting (through hole)
    # south holes raised to y 12.5: USB-C J1 sits at the south-west corner
    ('H1', 'MountingHole_3.2mm_M3_Pad_Via', 'M3', 3.5, H_SOUTH, 'F'),
    ('H2', 'MountingHole_3.2mm_M3_Pad_Via', 'M3', W - 3.5, H_SOUTH, 'F'),
    ('H3', 'MountingHole_3.2mm_M3_Pad_Via', 'M3', 3.5, H - 3.5, 'F'),
    ('H4', 'MountingHole_3.2mm_M3_Pad_Via', 'M3', W - 3.5, H - 3.5, 'F'),
]


# ---------------------------------------------------------------- board-level items
def stackup():
    def cu(name, t):
        return '\t\t\t(layer "%s" (type "copper") (thickness %g))\n' % (name, t)

    def ro(n):
        return ('\t\t\t(layer "dielectric %d" (type "core") (thickness 0.168) '
                '(material "RO4350B") (epsilon_r 3.66) (loss_tangent 0.0037))\n' % n)
    fr4 = '(material "FR4") (epsilon_r 4.3) (loss_tangent 0.02)'
    return (
        '\t\t(stackup\n'
        '\t\t\t(layer "F.SilkS" (type "Top Silk Screen") (color "White"))\n'
        '\t\t\t(layer "F.Paste" (type "Top Solder Paste"))\n'
        '\t\t\t(layer "F.Mask" (type "Top Solder Mask") (color "Green") (thickness 0.015))\n'
        + cu('F.Cu', 0.035) + ro(1) + cu('In1.Cu', 0.018)
        + '\t\t\t(layer "dielectric 2" (type "prepreg") (thickness 0.2) %s\n'
          '\t\t\t\taddsublayer (thickness 0.71) %s\n'
          '\t\t\t\taddsublayer (thickness 0.2) %s)\n' % (fr4, fr4, fr4)
        + cu('In2.Cu', 0.018) + ro(3) + cu('B.Cu', 0.035) +
        '\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (color "Green") (thickness 0.015))\n'
        '\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))\n'
        '\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen") (color "White"))\n'
        '\t\t\t(copper_finish "ENIG")\n\t\t\t(dielectric_constraints yes)\n\t\t)\n')


LAYERS = '''\t(layers
\t\t(0 "F.Cu" signal "L1.RF")
\t\t(4 "In1.Cu" power "IN2.GND")
\t\t(6 "In2.Cu" power "IN3.GND")
\t\t(2 "B.Cu" signal "L4")
\t\t(9 "F.Adhes" user "F.Adhesive")
\t\t(11 "B.Adhes" user "B.Adhesive")
\t\t(13 "F.Paste" user)
\t\t(15 "B.Paste" user)
\t\t(5 "F.SilkS" user "F.Silkscreen")
\t\t(7 "B.SilkS" user "B.Silkscreen")
\t\t(1 "F.Mask" user)
\t\t(3 "B.Mask" user)
\t\t(17 "Dwgs.User" user "User.Drawings")
\t\t(19 "Cmts.User" user "User.Comments")
\t\t(21 "Eco1.User" user "User.Eco1")
\t\t(23 "Eco2.User" user "User.Eco2")
\t\t(25 "Edge.Cuts" user)
\t\t(27 "Margin" user)
\t\t(31 "F.CrtYd" user "F.Courtyard")
\t\t(29 "B.CrtYd" user "B.Courtyard")
\t\t(35 "F.Fab" user)
\t\t(33 "B.Fab" user)
\t)
'''


def gr_rect(x0, y0, x1, y1, layer, w=0.1):
    (a, b), (c, d) = k(x0, y1), k(x1, y0)
    return ('\t(gr_rect (start %g %g) (end %g %g) (stroke (width %g) (type solid)) (fill no) '
            '(layer "%s") (uuid "%s"))\n' % (a, b, c, d, w, layer, uid()))


def gr_line(x0, y0, x1, y1, layer, w=0.15, dash=False):
    return ('\t(gr_line (start %g %g) (end %g %g) (stroke (width %g) (type %s)) '
            '(layer "%s") (uuid "%s"))\n' % (*k(x0, y0), *k(x1, y1), w,
                                             'dash' if dash else 'solid', layer, uid()))


def gr_text(txt, x, y, layer, size=1.0, just=''):
    return ('\t(gr_text "%s" (at %g %g 0) (layer "%s") (uuid "%s") '
            '(effects (font (size %g %g) (thickness %g))%s))\n'
            % (txt, *k(x, y), layer, uid(), size, size, size * 0.15,
               ' (justify %s)' % just if just else ''))


def poly(pts):
    return ' '.join('(xy %g %g)' % k(x, y) for x, y in pts)


# L3 (In2.Cu) under the MCU / USB corner is a 3V3_D power island instead of GND: the MCU
# supply pins drop straight into it with one via each (L2 stays a solid GND reference)
# 3V3_D island on In2.Cu (the reference plane of every L4 track), only under the MCU and its
# decoupling (2026-12-08, EMC). In2.Cu stays GND under the USB-HS pair (notch over pins 55-62
# and U11), under the HSE crystal and its traces (indent x 34.0, y 10.4-14.6), under the USB-C
# corner and everywhere else, so no fast signal crosses a plane split.
ZONE_3V3D = [(13.6, 1.2), (35.6, 1.2), (35.6, 10.4), (34.0, 10.4), (34.0, 14.6), (35.6, 14.6),
             (35.6, 23.0), (13.6, 23.0), (13.6, 12.2), (18.4, 12.2), (18.4, 7.9), (13.6, 7.9)]


def power_island():
    return ('\t(zone (net %d) (net_name "3V3_D") (layer "In2.Cu") (uuid "%s") (name "IN3_3V3_D") '
            '(hatch edge 0.5) (priority 1) (connect_pads (clearance 0.2)) (min_thickness 0.2) '
            '(filled_areas_thickness no) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3)) '
            '(polygon (pts %s)))\n' % (NETS['3V3_D'], uid(), poly(ZONE_3V3D)))


def gnd_plane(layer, name):
    m = 0.3
    pts = [(m, m), (W - m, m), (W - m, H - m), (m, H - m)]
    return ('\t(zone (net 1) (net_name "GND") (layer "%s") (uuid "%s") (name "%s") '
            '(hatch edge 0.5) (priority 0) (connect_pads (clearance 0.2)) (min_thickness 0.2) '
            '(filled_areas_thickness no) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3)) '
            '(polygon (pts %s)))\n' % (layer, uid(), name, poly(pts)))


def keepout(name, cx, cy, half, layers, port_side=0):
    """Antenna rule area; on the port side (-1 west / +1 east) it stops at 13.3 mm so the
    port pad and the feed track to it stay outside."""
    x0 = cx - (13.3 if port_side < 0 else half)
    x1 = cx + (13.3 if port_side > 0 else half)
    pts = [(x0, cy - half), (x1, cy - half), (x1, cy + half), (x0, cy + half)]
    lay = ' '.join('"%s"' % l for l in layers)
    return ('\t(zone (net 0) (net_name "") (layers %s) (uuid "%s") (name "%s") '
            '(hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.25) '
            '(filled_areas_thickness no) (keepout (tracks not_allowed) (vias not_allowed) '
            '(pads allowed) (copperpour not_allowed) (footprints allowed)) '
            '(fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon (pts %s)))\n'
            % (lay, uid(), name, poly(pts)))


# ---------------------------------------------------------------- RF routing (GCPW)
W_GCPW, GAP_GCPW = 0.315, 0.185       # Multi-CB 4L-H01 table, 50 ohm over IN2
W_LAUNCH = 0.25                       # pad width of the chip RX / TX pins
FENCE_DY, FENCE_PITCH = 0.9, 0.8      # via fence beside the line (pitch < lambda_g/8 = 0.9 mm)
VIA = (0.5, 0.25)                     # size, drill of GND stitching vias


TRACKS, VIAS = [], []        # (p0, p1, width, layer) / (x, y): obstacles for stitching


def segment(p0, p1, w, net, layer='F.Cu'):
    if not _keep(net, [p0, p1]):
        return ''
    TRACKS.append((p0, p1, w, layer, net))
    return ('\t(segment (start %g %g) (end %g %g) (width %g) (layer "%s") (net %d) '
            '(uuid "%s"))\n' % (*k(*p0), *k(*p1), w, layer, net, uid()))


# What copper the board file gets: 'u1' = only the connections of U1 (RF lines to the
# arrays, its pins to their parts, GND/fence copper in the corridor), every footprint and
# net kept so the rest is routed by hand in KiCad; 'all' = also the hand-laid PLL bus,
# power chain, stitching and the autorouter (UDR_ROUTING=all python generate_kicad.py).
ROUTING = __import__('os').environ.get('UDR_ROUTING', 'u1')



FORCE_KEEP = [False]          # set while emitting hand-laid copper that is always kept


def _keep(net, pts):
    if ROUTING == 'all' or FORCE_KEEP[0]:
        return True
    name = NET_BY_ID.get(net, net)
    if name not in U1_NETS:
        return False
    if name in ('GND', '3V3_RF'):         # shared nets: only the copper around U1
        return all(p[1] >= LF_H + 3.0 for p in pts)
    return True


def via(p, net=1):
    if not _keep(net, [p]):
        return ''
    VIAS.append((p[0], p[1], net))
    return ('\t(via (at %g %g) (size %g) (drill %g) (layers "F.Cu" "B.Cu") (net %d) '
            '(uuid "%s"))\n' % (*k(*p), VIA[0], VIA[1], net, uid()))


def rf_routing():
    """GCPW from U1 pin 3 (RX, west) and pin 11 (TX, east) to the array port pads, the GND
    pour on L1 around them, a via fence on both sides and vias under the chip centre pad."""
    cx, cy = CHIP_C
    out = ''
    r_pad, t_pad = 1.05 + 0.125, 1.05 + 0.125          # chip pad outer edge from centre
    rx_port = RX_C[0] + PORT[0] - 0.2 - 0.2            # port pad centre = RX_C + 13.604
    rx_port_edge = RX_C[0] + (PORT[0] - 0.2) + 0.2     # pad edge facing the chip
    tx_port_edge = TX_C[0] - (PORT[0] - 0.2) - 0.2
    # matching sections (custom pad of footprints MN1/MN2, rf_match.py), then 0.315 GCPW
    # to the port pad: openEMS board_tx / board_rx (antenna/openems/chip_launch_24ghz.py)
    kc = k(cx, cy)
    for port, net in (('RX', 'RF_RX'), ('TX', 'RF_TX')):
        _, (x0, x1) = rf_match.gcpw_segment(port, kc, NETS[net])
        out += segment((x0 - X0, cy), (x1 - X0, cy), W_GCPW, NETS[net])
        L = rf_match.match_length(port)
        sgn = 1 if port == 'TX' else -1
        PADLIST.append(dict(ref='MN1' if port == 'TX' else 'MN2', name='1',
                            x=kc[0] + sgn * (r_pad + L / 2), y=kc[1], w=L + 0.7, h=0.483 + 0.7,
                            shape='rect', layers=['F.Cu'], net=net, kind='smd'))
    # via fence: pairs at +-0.9 mm, pitch 0.8, to the end of the pour; skipped only where an
    # L4 signal crosses under the line (dx of the crossings: power, V_TUNE)
    lanes = (-3.7, +4.2)
    for port in ('RX', 'TX'):
        for xk, yk in rf_match.fence_points(port, kc):
            dx = xk - kc[0]
            if any(abs(dx - l) < 0.55 for l in lanes):
                continue
            out += via((xk - X0, cy + (kc[1] - yk)))
    # centre-pad vias (GND) under U1
    for dx in (-0.4, 0.4):
        for dy in (-0.4, 0.4):
            out += via((cx + dx, cy + dy))
    return out


# ---------------------------------------------------------------- electrical routing
def trk(net, layer, pts, w=0.2):
    """Polyline of track segments on one layer."""
    out = ''
    for a, b in zip(pts, pts[1:]):
        out += segment(a, b, w, NETS[net], layer)
    return out


def vi(p, net):
    return via(p, NETS[net])


def _diag_clear(a, b, w, lay, net, segs, cl=0.15, cl_hole=0.25):
    """True if segment a-b (width w) clears the copper of other nets on its layer."""
    def pt_seg(p, s0, s1):
        dx, dy = s1[0] - s0[0], s1[1] - s0[1]; L2 = dx * dx + dy * dy
        t = 0 if L2 == 0 else max(0, min(1, ((p[0] - s0[0]) * dx + (p[1] - s0[1]) * dy) / L2))
        return math.hypot(p[0] - s0[0] - t * dx, p[1] - s0[1] - t * dy)
    samples = [(a[0] + (b[0] - a[0]) * t / 20, a[1] + (b[1] - a[1]) * t / 20) for t in range(21)]
    name = NET_BY_ID.get(net, net)
    for q in PADLIST:
        hole = q['kind'] == 'np_thru_hole'
        if q['net'] == name or (lay[0] not in q['layers'] and not hole):
            continue
        r = cl_hole if hole else cl
        for p in samples:
            d = math.hypot(max(abs(p[0] - q['x']) - q['w'] / 2, 0),
                           max(abs(p[1] - q['y']) - q['h'] / 2, 0))
            if d - w / 2 < r:
                return False
    for vx, vy, vn in VIAS:
        if vn != net and pt_seg((vx, vy), a, b) - w / 2 - VIA[0] / 2 < cl:
            return False
    for s0, s1, w2, lay2, n2 in segs:
        if n2 != net and lay2 == lay:
            d = min(pt_seg(s0, a, b), pt_seg(s1, a, b), pt_seg(a, s0, s1), pt_seg(b, s0, s1))
            if d - w / 2 - w2 / 2 < cl:
                return False
    return True


CHAMFER = 0.5          # 45-degree cut on every right-angle bend of the generated tracks


def chamfer_tracks():
    """Cut every ~90-degree bend of the copper in TRACKS into two 45-degree bends (no
    right angles on the board). A bend is cut only where exactly two segments of the
    same net, layer and width meet and no via, pad or other track end sits on it or on
    the part of the legs that the cut removes. Rewrites TRACKS in place and returns the
    segment s-expressions of the whole list."""
    key = lambda p: (round(p[0], 4), round(p[1], 4))
    ends = {}
    for i, (a, b, w, lay, net) in enumerate(TRACKS):
        ends.setdefault((lay, net, key(a)), []).append((i, 0))
        ends.setdefault((lay, net, key(b)), []).append((i, 1))
    blocked = {key(v[:2]) for v in VIAS}
    def on_pad(p):
        return any(abs(p[0] - q['x']) <= q['w'] / 2 and abs(p[1] - q['y']) <= q['h'] / 2
                   for q in PADLIST)
    def touches(p, lay, net, skip):     # other copper of the net ending on point p
        return [e for e in ends.get((lay, net, key(p)), []) if e[0] not in skip]
    segs = [list(t) for t in TRACKS]
    extra = []
    for (lay, net, pk), es in ends.items():
        if len(es) != 2 or pk in blocked or on_pad(pk):
            continue
        (i, ei), (j, ej) = es
        if i == j or segs[i][2] != segs[j][2]:
            continue
        v = segs[i][ei]
        pi, pj = segs[i][1 - ei], segs[j][1 - ej]
        ui = (pi[0] - v[0], pi[1] - v[1]); uj = (pj[0] - v[0], pj[1] - v[1])
        li, lj = math.hypot(*ui), math.hypot(*uj)
        if li < 1e-6 or lj < 1e-6:
            continue
        cosang = (ui[0] * uj[0] + ui[1] * uj[1]) / (li * lj)
        if abs(cosang) > 0.5:           # straight-ish or already 45/135: leave it
            continue
        c = min(CHAMFER, 0.45 * li, 0.45 * lj)
        # keep clear of T-joints / vias of the same net along the two legs
        for u, l in ((ui, li), (uj, lj)):
            for (lay2, net2, q), _ in ends.items():
                if lay2 != lay or net2 != net or q == pk:
                    continue
                t = ((q[0] - v[0]) * u[0] + (q[1] - v[1]) * u[1]) / l
                d = abs((q[0] - v[0]) * u[1] - (q[1] - v[1]) * u[0]) / l
                if d < 1e-3 and 0 < t <= c + 0.05:
                    c = min(c, 0.8 * t)
            for q in blocked:
                t = ((q[0] - v[0]) * u[0] + (q[1] - v[1]) * u[1]) / l
                d = abs((q[0] - v[0]) * u[1] - (q[1] - v[1]) * u[0]) / l
                if d < 1e-3 and 0 < t <= c + 0.05:
                    c = min(c, 0.8 * t)
        # the cut moves copper towards the inside of the bend: shrink it until the
        # diagonal keeps its clearance to pads, holes, vias and tracks of other nets
        w = segs[i][2]
        while c >= 0.1:
            ci = (round(v[0] + ui[0] / li * c, 4), round(v[1] + ui[1] / li * c, 4))
            cj = (round(v[0] + uj[0] / lj * c, 4), round(v[1] + uj[1] / lj * c, 4))
            if _diag_clear(ci, cj, w, lay, net, segs):
                break
            c -= 0.05
        if c < 0.1:
            continue
        segs[i][ei], segs[j][ej] = ci, cj
        extra.append([ci, cj, segs[i][2], lay, net])
    TRACKS[:] = [tuple(t) for t in segs + extra]
    return ''.join('\t(segment (start %g %g) (end %g %g) (width %g) (layer "%s") (net %d) '
                   '(uuid "%s"))\n' % (*k(*a), *k(*b), w, lay, net, uid())
                   for a, b, w, lay, net in TRACKS)


def electrical():
    """Everything that connects U1: bypass, R_TUNE, VCC_PTAT strap, GND stubs beside the RF
    pins (compensation stubs, UG133248 sec. 3.4), IF / DIV_OUT / TX_ON, V_TUNE through the
    loop filter to the ADF4159, REF clock, and the supply chain USB -> LDO -> 3V3_RF.
    Signals cross the RF lines on L4 (B.Cu), between the lines and the IN2 ground plane."""
    F, B = 'F.Cu', 'B.Cu'
    P = lambda ref, n: pad(ref, str(n))
    o = ''
    # --- U1 bypass, straps, GND stubs ------------------------------------------------
    o += trk('3V3_RF', F, [P('U1', 1), c(-1.45, 1.4), c(-1.45, 2.42), c(-3.7, 2.42)], 0.25)
    o += vi(c(-3.7, 2.42), '3V3_RF')                                     # west lane, L4
    o += trk('VCC_PTAT', F, [P('U1', 16), P('R3', 1)])
    o += trk('GND', F, [P('C1', 2), P('R3', 2)])
    o += trk('GND', F, [c(-0.975, 3.38), c(-0.975, 4.1)]) + vi(c(-0.975, 4.1), 'GND')
    o += trk('R_TUNE', F, [P('U1', 13), P('R1', 1)])
    o += trk('GND', F, [P('R1', 2), c(1.05, 4.1)]) + vi(c(1.05, 4.1), 'GND')
    for pin, v in ((2, (-1.95, 0.75)), (4, (-1.95, -0.75)), (10, (1.95, -0.75)),
                   (12, (1.95, 0.75))):                  # grounded stubs beside RX / TX
        o += trk('GND', F, [P('U1', pin), c(*v)], 0.25) + vi(c(*v), 'GND')
    # VCC_DIV -> C2 -> L4 branch of the supply
    o += trk('3V3_RF', F, [P('U1', 9), c(1.9, -1.85), P('C2', 2), c(2.8, -2.42)], 0.25)
    o += vi(c(2.8, -2.42), '3V3_RF')
    o += trk('GND', F, [P('C2', 1), c(1.9, -4.1)]) + vi(c(1.9, -4.1), 'GND')
    o += trk('3V3_RF', B, [c(2.8, -2.42), c(-3.7, -2.42)], 0.4)
    # --- V_TUNE: U1 pin 14 -> via -> L4 east lane -> loop filter ----------------------
    o += trk('V_TUNE', F, [P('U1', 14), c(0.5, 1.75)]) + vi(c(0.5, 1.75), 'V_TUNE')
    o += trk('V_TUNE', B, [c(0.5, 1.75), c(4.2, 1.75), (CX + 4.2, 21.4), (54.72, 21.4)])
    o += vi((54.72, 21.4), 'V_TUNE')
    # --- TX_ON stub (to the MCU in the next step), IF lines to test points ---------------
    o += trk('TX_ON', F, [P('U1', 5), c(-1.6, -1.55), P('TP3', 1)])
    o += trk('GND', B, [(J1X - 4.32, 6.78), P('J1', 'A12')], 0.3)    # J1 shield pegs -> GND
    o += trk('GND', B, [(J1X + 4.32, 6.78), P('J1', 'A1')], 0.3)
    o += trk('IFQ', F, [P('U1', 6), c(-0.5, -10.0), c(-2.8, -12.3), P('TP2', 1)])
    o += trk('IFI', F, [P('U1', 7), c(0.0, -11.0), c(-1.0, -12.0), P('TP1', 1)])
    # --- DIV_OUT: 50 ohm microstrip to the ADF4159 RFIN --------------------------------
    o += trk('DIV_OUT', F, [P('U1', 8), c(0.5, -1.7)], 0.25)
    o += trk('DIV_OUT', F, [c(0.5, -1.7), (CX + 0.5, 25.8), (53.8, 25.8), (53.8, 15.75),
                            P('C6', 1)], 0.35)
    o += trk('DIV_AC', F, [P('C6', 2), P('U2', 5)], 0.25)
    o += trk('RFINB', F, [P('U2', 4), (56.5, 16.25), (56.5, 17.6), P('C7', 2)])
    o += trk('GND', F, [P('C7', 1), (54.72, 18.7)]) + vi((54.72, 18.7), 'GND')
    # --- ADF4159: loop filter on the CP pin ---------------------------------------------
    o += trk('CP', F, [P('U2', 24), (57.95, 19.0), (57.2, 19.75), (57.2, 22.5)])
    o += trk('CP', F, [(55.68, 22.5), (59.02, 22.5)])                    # R22.2 ... R21.1
    o += trk('CP', F, [(57.2, 22.5), P('C21', 1)])
    o += trk('GND', F, [P('C21', 2), (57.2, 25.3)]) + vi((57.2, 25.3), 'GND')
    o += trk('LF_Z', F, [P('R21', 2), P('C22', 1)])
    o += trk('GND', F, [P('C22', 2), (62.08, 23.5)]) + vi((62.08, 23.5), 'GND')
    o += trk('V_TUNE', F, [P('R22', 1), (54.72, 21.4)])
    o += trk('V_TUNE', F, [P('R22', 1), P('C23', 1)])
    o += trk('GND', F, [P('C23', 2), (54.72, 25.3)]) + vi((54.72, 25.3), 'GND')
    o += trk('RSET', F, [P('U2', 23), P('R24', 1)])
    o += trk('GND', F, [P('R24', 2), (58.45, 21.6)]) + vi((58.45, 21.6), 'GND')
    # --- ADF4159 supplies (3V3_RF) ---------------------------------------------------------
    o += trk('3V3_RF', F, [P('U2', 6), (56.6, 14.65), (56.6, 13.3), (58.45, 13.3)], 0.25)
    o += trk('3V3_RF', F, [P('U2', 7), (57.95, 13.3)], 0.25)
    o += trk('3V3_RF', F, [P('U2', 8), (58.45, 13.3)], 0.25)
    o += trk('3V3_RF', F, [(56.6, 13.3), P('C10', 2)], 0.25)
    o += trk('3V3_RF', F, [(57.3, 13.3), (57.3, 11.5)], 0.25) + vi((57.3, 11.5), '3V3_RF')
    o += trk('GND', F, [P('C10', 1), (53.7, 13.3)]) + vi((53.7, 13.3), 'GND')
    o += trk('3V3_RF', F, [P('U2', 22), (58.95, 19.2), (61.8, 19.2)], 0.25)
    o += trk('3V3_RF', F, [P('U2', 19), (60.45, 19.2)], 0.25)
    o += trk('3V3_RF', F, [P('U2', 18), (61.8, 17.75), (61.8, 19.2), (61.8, 20.3)], 0.25)
    o += trk('3V3_RF', F, [(61.8, 19.2), P('C12', 1)], 0.25)
    o += trk('GND', F, [P('C12', 2), (64.2, 19.2)]) + vi((64.2, 19.2), 'GND')
    # north supply pins fed over the top on L1 and down the U1 3V3 lane: a feed on L4 east
    # of U2 would close the SPI pins (13-17) in a pocket
    o += trk('3V3_RF', F, [(61.8, 20.3), (63.4, 20.3), (63.4, 26.6), (47.5, 26.6)], 0.3)
    o += vi((47.5, 26.6), '3V3_RF')
    o += trk('3V3_RF', B, [(47.5, 26.6), (c(-3.7, 0)[0], 26.6)], 0.3)
    # --- PLL control bus U2 -> MCU, hand-laid on L1 ----------------------------------------
    # U2 side: TXDATA (pin 12) and pins 13-17 leave as nested L's; CLK and DATA swap with one
    # L4 hop so that the bus order matches the MCU pins (hardware SPI1: PA5 SCK, PA7 MOSI).
    # The bus runs west along the bottom of the strip (y 3.1-5.35) and drops onto the MCU
    # dog-bone vias of pins 28/29/31/32/34; MUXOUT ends on PA3 (pin 25, east side).
    o += trk('PLL_TXDATA', F, [P('U2', 12), (60.45, 13.9), (61.85, 12.5), (61.85, 5.35),
                               (27.2, 5.35), (27.2, 2.1)])
    o += trk('PLL_CE', F, [P('U2', 13), (62.3, 15.25), (62.3, 4.9), (28.2, 4.9), (28.2, 2.9)])
    o += trk('PLL_CLK', F, [P('U2', 14), (62.9, 15.75), (62.9, 14.2), (63.5, 13.6), (63.5, 4.0),
                            (29.7, 4.0), (29.7, 2.1)])
    o += trk('PLL_DATA', F, [P('U2', 15), (63.5, 16.25), (63.5, 15.0)]) + vi((63.5, 15.0), 'PLL_DATA')
    o += trk('PLL_DATA', B, [(63.5, 15.0), (62.9, 13.2)]) + vi((62.9, 13.2), 'PLL_DATA')
    o += trk('PLL_DATA', F, [(62.9, 13.2), (62.9, 4.45), (28.7, 4.45), (28.7, 2.1)])
    o += trk('PLL_LE', F, [P('U2', 16), (64.1, 16.75), (64.1, 3.55), (30.2, 3.55), (30.2, 2.9)])
    o += trk('PLL_MUXOUT', F, [P('U2', 17), (64.7, 17.25), (64.7, 2.65), (34.4, 2.65)])
    o += vi((34.4, 2.65), 'PLL_MUXOUT')
    o += trk('PLL_MUXOUT', B, [(34.4, 2.65), (34.4, 6.0), P('U7', 25)])
    # --- TCXO and reference clock ---------------------------------------------------------
    # TCXO Y1 sits south-east of U2 on L1: REF, REF_AC and its supply are autorouted
    # --- power chain on L4: USB-C VBUS -> ferrite -> 2 LDOs -> 3V3_RF trunk ----------------
    # VBUS: both pad pairs up to vias, joined on L1 (so CC and D+/D- can leave on L4),
    # then along the bottom edge on L1 to the ferrite next to the LDOs
    xl, xr = P('J1', 'B4')[0], P('J1', 'A4')[0]
    # (vias well north of the pads, so D+/D- and CC have room to hop between layers)
    o += trk('VBUS', B, [P('J1', 'B4'), (xl, 13.8)], 0.4) + vi((xl, 13.8), 'VBUS')
    o += trk('VBUS', B, [P('J1', 'A4'), (xr, 13.8)], 0.4) + vi((xr, 13.8), 'VBUS')
    o += trk('VBUS', F, [(xl, 13.8), (16.2, 13.8), (16.2, 1.0), (54.0, 1.0)], 0.4)
    # USB-C D+/D- pad pairs (A6/B6, A7/B7): D+ joined on L1 through two vias, D- over it on L4
    o += trk('USB_DP', B, [P('J1', 'B6'), (8.65, 8.6)]) + vi((8.65, 8.6), 'USB_DP')
    o += trk('USB_DP', B, [P('J1', 'A6'), (9.8, 8.6)]) + vi((9.8, 8.6), 'USB_DP')
    o += trk('USB_DP', F, [(8.65, 8.6), (9.8, 8.6)])
    o += trk('USB_DN', B, [P('J1', 'A7'), (9.25, 9.3), (10.33, 9.3), (10.33, 7.9), P('J1', 'B7')])
    o += trk('USB_DN', B, [(10.33, 9.3), (10.33, 9.6)]) + vi((10.33, 9.6), 'USB_DN')
    # MCU south row (PLL SPI, TX_ON, MODE_SEL): dog-bone vias in two staggered rows, so a
    # route can never box a pin in; the SPI leaves eastwards on L1 towards the ADF4159
    for pn, row in ((28, 0), (29, 1), (31, 1), (32, 0), (34, 1)):
        net = PART_NETS['U7'][str(pn)]
        x_ = P('U7', pn)[0]
        yv = 2.9 if row == 0 else 2.1
        o += trk(net, B, [P('U7', pn), (x_, yv)]) + vi((x_, yv), net)
    # ADC_Q on PC5 (pin 33): via under the MCU body, straight up to the Q channel
    o += trk('ADC_Q', B, [P('U7', 33), (P('U7', 33)[0], 6.1)]) + vi((P('U7', 33)[0], 6.1), 'ADC_Q')
    # CC1 / CC2 to their 5k1 pull-downs inside the VBUS fork
    o += trk('CC1', B, [P('J1', 'A5'), (10.75, 8.15), (11.1, 8.5), (11.1, 12.4), P('R403', 1)])
    o += trk('CC2', B, [P('J1', 'B5'), (7.75, 11.2), P('R404', 2)])
    o += vi((54.0, 1.0), 'VBUS')
    o += trk('VBUS', B, [(54.0, 1.0), (54.0, 6.0), P('FB1', 2)], 0.4)
    o += trk('VBUS_F', B, [P('FB1', 1), (P('U8', 1)[0] + 1.2625, 6.0)], 0.4)
    o += trk('VBUS_F', B, [P('C20', 2), (P('C20', 2)[0], 6.0)], 0.3)
    o += trk('GND', B, [P('C20', 1), (P('C20', 1)[0] + 0.9, P('C20', 1)[1])], 0.3)
    o += vi((P('C20', 1)[0] + 0.9, P('C20', 1)[1]), 'GND')
    for u, dxu, cin, cout, outnet in (('U8', 0.0, 'C30', 'C31', '3V3_RF'),
                                      ):
        x_in = P(u, 1)[0]
        tie = x_in + 1.2625
        o += trk('VBUS_F', B, [P(u, 1), (tie, P(u, 1)[1]), (tie, P(u, 3)[1]), P(u, 3)], 0.3)
        o += trk('VBUS_F', B, [(tie, 6.0), (tie, P(u, 3)[1])], 0.3)
        o += trk('GND', B, [P(u, 2), (x_in - 1.1375, P(u, 2)[1])], 0.3)
        o += vi((x_in - 1.1375, P(u, 2)[1]), 'GND')
        o += trk('VBUS_F', B, [P(cin, 2), (tie, P(cin, 2)[1])], 0.3)
        gx = P(cin, 1)[0] + 0.7
        o += trk('GND', B, [P(cin, 1), (gx, P(cin, 1)[1])], 0.3) + vi((gx, P(cin, 1)[1]), 'GND')
        ox, oy = P(u, 5)
        o += trk(outnet, B, [P(cout, 1), (ox, P(cout, 1)[1]), (ox, oy)], 0.3)
        gx = P(cout, 2)[0] - 0.8
        o += trk('GND', B, [P(cout, 2), (gx, P(cout, 2)[1])], 0.3) + vi((gx, P(cout, 2)[1]), 'GND')
    o += trk('3V3_RF', B, [P('U8', 5), (P('U8', 5)[0], 11.5), (c(-3.7, 0)[0], 11.5),
                           c(-3.7, 2.42)], 0.4)               # trunk: U8 -> west lane -> U1
    return o



def power_entry():
    """USB-C power entry and the 3V3_D regulator, hand-laid (2026-12-08), kept in every
    routing mode. VBUS: both J1 VBUS pad pairs -> vias -> one 0.4 mm trunk on L1 (keeps the
    D+/D- and CC area of L4 free) -> vias next to U11 pin 5, FB1 and FB3. VBUS_D: FB3 -> U9
    IN and EN along one L4 trunk that also takes C32. 3V3_D: U9 OUT -> C33 -> J2 pin 1 and
    -> the In2.Cu island at its north-west corner. Every GND pad gets its own via."""
    F, B = 'F.Cu', 'B.Cu'
    P = lambda ref, n: pad(ref, str(n))
    W = 0.4
    FORCE_KEEP[0] = True
    o = ''
    # VBUS: J1 pads -> vias -> L1 trunk -> U11 / FB1 / FB3
    o += trk('VBUS', B, [P('J1', 'A4'), (9.9, 8.5)], W) + vi((9.9, 8.5), 'VBUS')
    o += trk('VBUS', B, [P('J1', 'A9'), (5.1, 8.5)], W) + vi((5.1, 8.5), 'VBUS')
    o += trk('VBUS', F, [(5.1, 8.5), (7.9, 8.5), (8.75, 9.35), (8.75, 16.2)], W)
    o += trk('VBUS', F, [(9.9, 8.5), (8.75, 9.65)], W)
    for y_, ref, pn in ((10.3, 'U11', 5), (14.2, 'FB1', 2), (16.2, 'FB3', 2)):
        o += vi((8.75, y_), 'VBUS') + trk('VBUS', B, [(8.75, y_), P(ref, pn)], W)
    # VBUS_D: FB3 -> trunk x 13.3 -> U9 EN (pin 3), C32, U9 IN (pin 1)
    o += trk('VBUS_D', B, [P('FB3', 1), (13.3, 16.2), (13.3, 24.55), P('U9', 1)], W)
    o += trk('VBUS_D', B, [(13.3, 22.65), P('U9', 3)], W)
    o += trk('VBUS_D', B, [(13.3, 23.9), P('C32', 2)], W)
    # 3V3_D: U9 OUT -> C33; -> island (via at its NW corner); -> J2 pin 1 (0.3 mm, past the
    # Tag-Connect alignment hole)
    o += trk('3V3_D', B, [P('U9', 5), (8.48, 24.55), P('C33', 1)], W)
    o += trk('3V3_D', B, [P('U9', 5), (9.86, 25.5), (15.6, 25.5), (15.6, 22.4)], W)
    o += vi((15.6, 22.4), '3V3_D')
    o += trk('3V3_D', B, [P('C33', 1), (8.48, 21.8), (11.5, 21.8), (11.5, 18.6), (9.27, 18.6),
                          P('J2', 1)], 0.3)
    # GND vias at U9, C32, C33
    o += trk('GND', B, [P('U9', 2), (11.0, 23.6)], 0.3) + vi((11.0, 23.6), 'GND')
    o += trk('GND', B, [P('C32', 1), (14.48, 24.7)], 0.3) + vi((14.48, 24.7), 'GND')
    o += trk('GND', B, [P('C33', 2), (6.8, 24.0)], 0.3) + vi((6.8, 24.0), 'GND')
    FORCE_KEEP[0] = False
    return o


def rf_match_footprints():
    kc = k(*CHIP_C)
    return (rf_match.footprint('RX', kc, NETS['RF_RX'], 'RF_RX') +
            rf_match.footprint('TX', kc, NETS['RF_TX'], 'RF_TX'))


def rf_pour():
    """GND pour on L1 between the two antenna keep-outs, with the GCPW gap as clearance."""
    x0, x1 = RX_C[0] + 13.3, TX_C[0] - 13.3
    pts = [(x0, LF_H + 3.0), (x1, LF_H + 3.0), (x1, Y_RF + 14.0), (x0, Y_RF + 14.0)]
    return ('\t(zone (net 1) (net_name "GND") (layer "F.Cu") (uuid "%s") (name "L1_GND_CORRIDOR") '
            '(hatch edge 0.5) (priority 1) (connect_pads yes (clearance %g)) (min_thickness 0.15) '
            '(filled_areas_thickness no) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3)) '
            '(polygon (pts %s)))\n' % (uid(), GAP_GCPW, poly(pts)))


def autoroute(max_pass=int(__import__('os').environ.get('ROUTE_PASSES', 5))):
    """Route every net that the hand-placed copper leaves open (router.py), after giving
    each GND pad of the new parts its own via to the IN2/IN3 planes. Nets that fail are
    moved to the front of the order and the whole job is routed again (rip-up by restart).
    The result is cached in .route_cache.pkl, keyed by the inputs and router.py."""
    import hashlib
    import pickle
    import time
    t0 = time.time()
    key = hashlib.sha1(repr(([sorted((k_, sorted(v) if isinstance(v, set) else v) for k_, v in p.items()) for p in PADLIST], TRACKS, VIAS, sorted(NEW_REFS),
                             (HERE / 'router.py').read_text(),
                             __import__('inspect').getsource(_route_pass))).encode()).hexdigest()
    cache = HERE / '.route_cache.pkl'
    if cache.exists():
        ck, res = pickle.loads(cache.read_bytes())
        if ck == key:
            print('autoroute: cached result')
            return _emit(*res)
    first = []
    for k_ in range(max_pass):
        tracks, vias, failed, n_esc = _route_pass(first)
        print('autoroute pass %d: %d tracks, %d vias, %.0f s, failed: %s'
              % (k_ + 1, len(tracks), len(vias), time.time() - t0, failed or 'none'))
        if not failed:
            break
        first = failed + [n for n in first if n not in failed]
    res = (tracks, vias, failed, n_esc)
    cache.write_bytes(pickle.dumps((key, res)))
    return _emit(*res)


def _emit(tracks, vias, failed, n_esc):
    o = ''
    for a, b, w, L, net in tracks:
        o += segment(a, b, w, net, 'F.Cu' if L == 0 else 'B.Cu')
    for x, y, net in vias:
        o += via((x, y), net)
    print('autoroute: %d GND escapes, %d tracks, %d vias, failed: %s'
          % (n_esc, len(tracks), len(vias), failed or 'none'))
    return o


def _route_pass(first):
    import router as rt
    cx0, cx1 = RX_C[0] + 13.3, TX_C[0] - 13.3
    R = rt.Router(W, H, allowed=[(0.3, 0.3, W - 0.3, LF_H + 3.6, (0, 1)),
                                 (cx0 + 0.3, LF_H + 3.6, cx1 - 0.3, CY - 2.4, (0, 1))], clearance=0.13)
    R.thru = np.zeros((R.ny, R.nx), bool)
    R.add_edge(0.3)
    lay = {'F': 0, 'B': 1}
    for pd in PADLIST:
        net = NETS[pd['net']] if pd['net'] else -1
        Ls = [lay[L] for L in sorted(pd['layers'])]
        if pd['kind'] == 'np_thru_hole':
            R.add_circle(pd['x'], pd['y'], pd['w'] + 0.2, (0, 1), -1, pad=True)   # hole clearance 0.2
            continue
        if pd['shape'] == 'circle':
            R.add_circle(pd['x'], pd['y'], pd['w'], Ls, net, pad=True)
        else:
            R.add_rect(pd['x'], pd['y'], pd['w'], pd['h'], Ls, net, pad=True)
        if len(Ls) == 2 and net > 0:
            R.thru[R._iy(pd['y']), R._ix(pd['x'])] = True
    for a, b, w, layer, net in TRACKS:
        R.add_track(a, b, w, lay[layer[0]], net)
    for x, y, net in VIAS:
        R.fixed_vias.append((x, y, net))
        R.add_circle(x, y, VIA[0], (0, 1), net)
        R.thru[R._iy(y), R._ix(x)] = True
    # J1 body sits on L4: no tracks under it
    R.allow[1, :R._iy(6.6), R._ix(J1X - 5.0):R._ix(J1X + 5.0)] = False
    # 1) GND pads of the new parts: short stub + via each
    gnd = NETS['GND']
    n_esc = 0
    for pd in PADLIST:
        if pd['ref'] in NEW_REFS and pd['net'] == 'GND' and len(pd['layers']) == 1:
            L = lay[next(iter(pd['layers']))]
            n_esc += R.escape_to_via(gnd, pd['x'], pd['y'], L)
    # 3V3_D: every supply pad gets its own via down to the L3 power island
    for pd in PADLIST:
        if pd['net'] == '3V3_D' and len(pd['layers']) == 1:
            L = lay[next(iter(pd['layers']))]
            n_esc += R.escape_to_via(NETS['3V3_D'], pd['x'], pd['y'], L)
    R.freeze()
    # 2) signal and supply nets, short ones first (USB first: most constrained)
    def width(n):
        return 0.25 if n.startswith(('3V3', 'VBUS', 'USB')) else 0.15
    NET_NAME = {v: k_ for k_, v in NETS.items()}
    todo = {}
    for pd in PADLIST:
        if pd['net'] and pd['net'] not in ('GND', '3V3_D'):
            todo.setdefault(pd['net'], []).append((pd['x'], pd['y']))
    for a, b, w, layer, net in TRACKS:
        name = NET_NAME[net]
        if name in todo:
            todo[name] += [a, b]
    order = sorted(todo, key=lambda n: (n not in first, first.index(n) if n in first else 0,
                                        not n.startswith('USB'),
                                        n not in ('3V3_A', 'VREF', 'VREF_DIV'),
                                        (max(p[0] for p in todo[n]) - min(p[0] for p in todo[n]))
                                        + (max(p[1] for p in todo[n]) - min(p[1] for p in todo[n]))))
    failed = []
    for n in order:
        pts = todo[n]
        bb = (min(p[0] for p in pts) - 6, min(p[1] for p in pts) - 6,
              max(p[0] for p in pts) + 6, max(p[1] for p in pts) + 6)
        if not R.route_net(NETS[n], width(n), bb):
            failed.append(n)
    # rip-up and reroute: free the nets routed around the stuck island, route the failed
    # net first, then the ripped ones again (whole board, cheaper vias)
    NAME = {v: k_ for k_, v in NETS.items()}
    rounds = {}
    queue = list(failed)
    failed = []
    while queue:
        n = queue.pop(0)
        pts = todo[n]
        bb = (min(p[0] for p in pts) - 10, min(p[1] for p in pts) - 10,
              max(p[0] for p in pts) + 10, max(p[1] for p in pts) + 10)
        if R.route_net(NETS[n], width(n), bb, via_cost=0.6):
            continue
        k_ = rounds[n] = rounds.get(n, 0) + 1
        if k_ > 4:
            failed.append(n)
            continue
        near = set()
        for x_, y_ in R.fail_islands[NETS[n]]:
            near |= R.nets_near(x_, y_, 1.0 + 0.8 * k_)
        victims = [NAME[v] for v in near if v != NETS[n] and NAME[v] not in ('GND',)]
        print('   rip-up for %s (round %d): %s' % (n, k_, victims), flush=True)
        R.rip([NETS[v] for v in victims])
        queue = [n] + [v for v in queue if v not in victims and v != n] + victims
    failed = sorted(set(failed))
    for n in failed:
        print('   stuck island of %s at (x, y, layer) = %s' % (n, R.fail_info.get(NETS[n], 'max_iter')))
    return R.out_tracks, R.out_vias, failed, n_esc


def lf_pour():
    """GND pour on L1 over the whole low-frequency strip (parts keep their clearance)."""
    m = 0.3
    pts = [(m, m), (W - m, m), (W - m, LF_H + 3.9), (m, LF_H + 3.9)]
    return ''.join('\t(zone (net 1) (net_name "GND") (layer "%s") (uuid "%s") (name "%s_GND_LF") '
                   '(hatch edge 0.5) (priority 0) (connect_pads yes (clearance 0.2)) '
                   '(min_thickness 0.2) (filled_areas_thickness no) '
                   '(fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3)) (polygon (pts %s)))\n'
                   % (layer, uid(), nm, poly(pts)) for layer, nm in (('F.Cu', 'L1'), ('B.Cu', 'L4')))


def stitching(pitch=4.0, margin=0.65):
    """GND vias on a grid in the L1 pours (strip + corridor), wherever there is room: they tie
    the L1 pour to the IN2 plane. A via is skipped if any pad, track or via is closer than
    `margin` to its edge (clearance + a little air)."""
    import math

    def d_rect(px, py, r):
        x, y, w, h = r
        dx, dy = max(abs(px - x) - w / 2, 0), max(abs(py - y) - h / 2, 0)
        return math.hypot(dx, dy)

    def d_seg(px, py, a, b):
        ax, ay, bx, by = a[0], a[1], b[0], b[1]
        L2 = (bx - ax) ** 2 + (by - ay) ** 2
        t = 0 if L2 == 0 else max(0, min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / L2))
        return math.hypot(px - ax - t * (bx - ax), py - ay - t * (by - ay))
    pads = [(p['x'], p['y'], p['w'] + (0.6 if p['kind'] == 'np_thru_hole' else 0), p['h'] + (0.6 if p['kind'] == 'np_thru_hole' else 0)) for p in PADLIST]
    out, n = '', 0
    cx0, cx1 = RX_C[0] + 13.3, TX_C[0] - 13.3
    yy = 2.0
    while yy < LF_H + 3.5:
        xx = 2.0 + (pitch / 2 if int(yy / pitch) % 2 else 0)
        while xx < W - 2.0:
            ok = True
            if yy > LF_H + 0.5 and not (cx0 + 0.5 < xx < cx1 - 0.5):
                ok = False                                  # under an antenna keep-out
            if any(math.hypot(xx - hx, yy - hy) < 4.0 for hx, hy in ((3.5, H_SOUTH), (W - 3.5, H_SOUTH))):
                ok = False
            if ok:
                r = VIA[0] / 2 + margin
                for pd in pads:
                    if d_rect(xx, yy, pd) < r:
                        ok = False
                        break
            if ok:
                for a, b, w, *_ in TRACKS:
                    if d_seg(xx, yy, a, b) < r + w / 2:
                        ok = False
                        break
            if ok:
                for v in VIAS:
                    if math.hypot(xx - v[0], yy - v[1]) < 2 * r:
                        ok = False
                        break
            if ok:
                out += via((xx, yy))
                n += 1
            xx += pitch
        yy += pitch
    print('stitching vias:', n)
    return out


def board():
    s = ('(kicad_pcb\n\t(version 20260206)\n\t(generator "udoppler_generate_kicad")\n'
         '\t(generator_version "10.0")\n'
         '\t(general (thickness 1.55) (legacy_teardrops no))\n\t(paper "A4")\n'
         '\t(title_block (title "uDoppler radar - 24 GHz FMCW board") (date "2026-12-06") '
         '(rev "v0 placement") (comment 1 "Stackup Multi-CB 4L-H01: RO4350B 168um / FR4 / '
         'RO4350B 168um, 1.55 mm") (comment 2 "Antennas are black boxes (courtyard + 50 ohm '
         'port); BGT24 footprint from datasheet Fig. 3/5"))\n')
    s += LAYERS
    s += '\t(setup\n' + stackup() + (
        '\t\t(pad_to_mask_clearance 0.05)\n\t\t(allow_soldermask_bridges_in_footprints no)\n'
        '\t\t(tenting (front yes) (back yes))\n\t\t(aux_axis_origin %g %g)\n\t)\n'
        % k(0, 0))
    s += '\t(net 0 "")\n' + ''.join('\t(net %d "%s")\n' % (n, k_) for k_, n in NETS.items())
    for ref, fp, val, x, y, side, *rot in PARTS:
        nets = PART_NETS.get(ref) or ({'1': 'GND'} if ref.startswith('H') else None)
        if ref == 'J1':
            nets = USB_NETS
        s += place(fp, ref, val, x, y, nets, side, rot[0] if rot else 0)
    # outline, zones, keep-outs
    s += rf_match_footprints()
    s += gr_rect(0, 0, W, H, 'Edge.Cuts', 0.1)
    r = rf_routing() + electrical() + power_entry()
    r += autoroute() if ROUTING == 'all' else ''
    s += ''.join(l for l in r.splitlines(True) if not l.startswith('\t(segment '))
    s += chamfer_tracks()
    s += rf_pour()
    s += lf_pour()
    s += stitching()
    s += gnd_plane('In1.Cu', 'IN2_GND')
    s += gnd_plane('In2.Cu', 'IN3_GND')
    s += power_island()
    for nm, c, side in (('KEEPOUT_ANT_RX', RX_C, +1), ('KEEPOUT_ANT_TX', TX_C, -1)):
        s += keepout(nm, c[0], c[1], ANT_HALF, ['F.Cu', 'B.Cu'], side)
    # zone documentation (Dwgs.User / Cmts.User)
    s += gr_line(0, LF_H, W, LF_H, 'Dwgs.User', 0.2, dash=True)
    cx0, cx1 = RX_C[0] + ANT_HALF, TX_C[0] - ANT_HALF
    s += gr_rect(cx0 + 0.6, LF_H + 0.5, cx1 - 0.6, H - 1.0, 'Dwgs.User', 0.1)
    s += gr_text('SERVICE CORRIDOR', W / 2, H - 3.0, 'Dwgs.User', 0.8)
    s += gr_text('RF / ANTENNA ZONE', 12, LF_H + 1.5, 'Dwgs.User', 1.0)
    s += gr_text('LOW-FREQUENCY STRIP: top = analog, bottom (L4) = all digital', 12, LF_H - 1.5, 'Dwgs.User', 1.0)
    notes = ['FAB NOTES (v0)',
             'Multi-CB 4L-H01 hybrid, 1.55 mm, symmetric:',
             'L1 Cu 18+plating 35um | RO4350B 168um | IN2 GND 18um | PP 1080+2116 200um',
             'FR4 core 710um | PP 200um | IN3 GND 18um | RO4350B 168um | L4 35um',
             'Impedance control +-10 pct on L1: 50R MSL 0.35, GCPW 0.315/0.185, 90R diff 0.315/0.265',
             'No solder mask over the antenna zone. Finish ENIG or immersion silver.']
    for i, t in enumerate(notes):
        s += gr_text(t, 0, -6 - 2.0 * i, 'Cmts.User', 1.0, 'left')
    s += '\t(embedded_fonts no)\n)\n'
    return s


# ---------------------------------------------------------------- project + rules
def project():
    rules = dict(min_clearance=0.1, min_track_width=0.1, min_via_annular_width=0.1,
                 min_via_diameter=0.5, min_through_hole_diameter=0.25, min_hole_to_hole=0.25,
                 min_hole_clearance=0.2, min_copper_edge_clearance=0.3, min_silk_clearance=0.0,
                 min_connection=0.1, solder_mask_to_copper_clearance=0.0)
    classes = [
        dict(name='Default', clearance=0.13, track_width=0.15, via_diameter=0.6, via_drill=0.3,
             diff_pair_width=0.315, diff_pair_gap=0.265, priority=2147483647),
        dict(name='RF50', clearance=0.185, track_width=0.315, via_diameter=0.6, via_drill=0.3,
             priority=0),
        dict(name='USB_HS', clearance=0.13, track_width=0.315, via_diameter=0.6, via_drill=0.3,
             diff_pair_width=0.315, diff_pair_gap=0.265, priority=1),
        dict(name='Power', clearance=0.13, track_width=0.4, via_diameter=0.8, via_drill=0.4,
             priority=2),
        dict(name='MSL50', clearance=0.15, track_width=0.35, via_diameter=0.6, via_drill=0.3,
             priority=3),
    ]
    for c in classes:
        c.setdefault('wire_width', 6)
        c.setdefault('bus_width', 12)
        c.setdefault('schematic_color', 'rgba(0, 0, 0, 0.000)')
        c.setdefault('pcb_color', 'rgba(0, 0, 0, 0.000)')
        c.setdefault('line_style', 0)
        c.setdefault('microvia_diameter', 0.3)
        c.setdefault('microvia_drill', 0.1)
        c.setdefault('diff_pair_via_gap', 0.25)
    pro = {
        'board': {'design_settings': {'rules': rules,
                                      'track_widths': [0.0, 0.107, 0.2, 0.35, 0.4, 0.6],
                                      'via_dimensions': [{'diameter': 0.0, 'drill': 0.0},
                                                         {'diameter': 0.6, 'drill': 0.3}],
                                      'diff_pair_dimensions': [{'gap': 0.0, 'via_gap': 0.0,
                                                                'width': 0.0}]}},
        'meta': {'filename': NAME + '.kicad_pro', 'version': 3},
        'net_settings': {'classes': classes, 'meta': {'version': 4},
                         'net_colors': None, 'netclass_assignments': None,
                         'netclass_patterns': [
                             {'netclass': 'RF50', 'pattern': 'RF_*'},
                             {'netclass': 'USB_HS', 'pattern': 'USB_D*'},
                             {'netclass': 'MSL50', 'pattern': 'DIV_*'},
                             {'netclass': 'Power', 'pattern': '3V3_*'},
                             {'netclass': 'Power', 'pattern': 'VBUS*'}]},
        'text_variables': {'STACKUP': 'Multi-CB 4L-H01'},
    }
    return json.dumps(pro, indent=2) + '\n'


DRU = '''(version 1)
# Custom DRC rules for the radar board (KiCad custom rules syntax).

# 24 GHz GCPW on L1: 0.315 mm, gap 0.185 mm (Multi-CB 4L-H01 table, 35 um Cu).
(rule "RF50 width"
    (layer "F.Cu")
    (condition "A.NetClass == 'RF50'")
    (constraint track_width (min 0.30mm) (opt 0.315mm) (max 0.33mm)))

# Launch: the first 0.45 mm after the chip pad are as wide as the pad (0.25 mm).
(rule "RF50 launch"
    (layer "F.Cu")
    (condition "A.NetClass == 'RF50' && A.Width < 0.3mm && A.intersectsCourtyard('U1')")
    (constraint track_width (min 0.24mm)))

# GCPW: coplanar gap to the ground pour along the 24 GHz lines.
(rule "RF50 gap to GND"
    (layer "F.Cu")
    (condition "A.NetClass == 'RF50' && B.NetName == 'GND'")
    (constraint clearance (min 0.17mm) (opt 0.185mm)))

# GCT USB4105 standard footprint: signal pads sit 0.194 mm from the peg holes.
(rule "USB-C pegs"
    (condition "A.memberOfFootprint('J1')")
    (constraint hole_clearance (min 0.19mm)))

# Nothing but the antennas inside the antenna areas (rule areas KEEPOUT_ANT_*).
(rule "no parts in antenna areas"
    (condition "A.Type == 'Footprint' && !(A.Reference == 'ANT*') && A.intersectsArea('KEEPOUT_ANT_*')")
    (constraint disallow footprint))
'''

FP_LIB_TABLE = '''(fp_lib_table
  (version 7)
  (lib (name "udoppler")(type "KiCad")(uri "${KIPRJMOD}/udoppler.pretty")(options "")(descr "uDoppler radar custom footprints"))
)
'''


def main():
    (HERE / 'udoppler.pretty').mkdir(exist_ok=True)
    (HERE / 'udoppler.pretty' / 'BGT24LTR11N16_TSNP-16-9.kicad_mod').write_text(bgt_footprint())
    for w in ('TX', 'RX'):
        (HERE / 'udoppler.pretty' / ('ANT_4x4_%s_BLACKBOX.kicad_mod' % w)).write_text(
            antenna_footprint(w))
    for port in ('TX', 'RX'):
        (HERE / 'udoppler.pretty' / ('RF_MATCH_%s.kicad_mod' % port)).write_text(
            rf_match.library_footprint(port))
    (HERE / (NAME + '.kicad_pcb')).write_text(board())
    (HERE / (NAME + '.kicad_pro')).write_text(project())
    (HERE / (NAME + '.kicad_dru')).write_text(DRU + rf_match.DRC_RULE)
    (HERE / 'fp-lib-table').write_text(FP_LIB_TABLE)
    print('wrote', NAME, 'board %.0f x %.0f mm, %d footprints' % (W, H, len(PARTS)))


if __name__ == '__main__':
    main()
