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
import json
import re
import uuid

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
    'SOT-23': 'Package_TO_SOT_SMD', 'Oscillator_': 'Oscillator', 'Crystal_': 'Crystal',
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


def place(name, ref, value, x, y, nets=None, side='F'):
    """Embed a library footprint at floorplan position (x, y), rotation 0, on the top (F)
    or bottom (B) side."""
    txt, lib = load_fp(name)
    if side == 'B':
        txt = flip_to_bottom(txt)
    X, Y = k(x, y)
    txt = re.sub(r'^\(footprint "([^"]+)"', '(footprint "%s:\\1"' % lib, txt, count=1)
    txt = re.sub(r'\n\s*\(version \d+\)', '', txt, count=1)
    txt = re.sub(r'\n\s*\(generator "[^"]*"\)', '', txt, count=1)
    txt = re.sub(r'\n\s*\(generator_version "[^"]*"\)', '', txt, count=1)
    lay = 'B.Cu' if side == 'B' else 'F.Cu'
    rot = ' 180' if side == 'B' else ''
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


NETS = {'GND': 1, 'VBUS': 2, 'RF_RX': 3, 'RF_TX': 4}
USB_NETS = {'A1': 'GND', 'B12': 'GND', 'A12': 'GND', 'B1': 'GND', 'SH': 'GND',
            'A4': 'VBUS', 'B9': 'VBUS', 'B4': 'VBUS', 'A9': 'VBUS'}

PART_NETS = {
    'U1': {'3': 'RF_RX', '11': 'RF_TX', '2': 'GND', '4': 'GND', '10': 'GND', '12': 'GND',
           '17': 'GND'},
    'ANT1': {'1': 'RF_RX'},
    'ANT2': {'1': 'RF_TX'},
}

# ref, footprint, value, x, y   (floorplan frame, mm) -- see hardware/floorplan.md
PARTS = [   # ref, footprint, value, x, y, side
    ('ANT1', 'ANT_4x4_RX_BLACKBOX', 'ANT Rx 4x4', *RX_C, 'F'),
    ('ANT2', 'ANT_4x4_TX_BLACKBOX', 'ANT Tx 4x4', *TX_C, 'F'),
    ('U1', 'BGT24LTR11N16_TSNP-16-9', 'BGT24LTR11N16', *CHIP_C, 'F'),
    # --- top face (L1), analog / RF strip: PLL, TCXO, baseband
    ('U2', 'QFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm', 'ADF4159 (LFCSP-24, verify EP)', 52.0 + DX, 16.5, 'F'),
    ('Y1', 'Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm', 'TCXO 50MHz', 63.0 + DX, 18.5, 'F'),
    ('U3', 'MSOP-8_3x3mm_P0.65mm', 'ADA4807-2 (I)', 34.0 + DX, 16.5, 'F'),
    ('U4', 'MSOP-8_3x3mm_P0.65mm', 'ADA4807-2 (Q)', 42.0 + DX, 16.5, 'F'),
    ('U5', 'MSOP-10_3x3mm_P0.5mm', 'TS5A23157 (I)', 34.0 + DX, 10.5, 'F'),
    ('U6', 'MSOP-10_3x3mm_P0.5mm', 'TS5A23157 (Q)', 42.0 + DX, 10.5, 'F'),
    # --- bottom face (L4), everything digital: MCU, USB, power (nothing under the arrays)
    ('U7', 'LQFP-100_14x14mm_P0.5mm', 'STM32F723VET6', 18.0 + DX, 12.0, 'B'),
    ('Y2', 'Crystal_SMD_3225-4Pin_3.2x2.5mm', 'HSE crystal', 29.0 + DX, 8.0, 'B'),
    ('J2', 'Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical', 'SWD', 70.0 + DX, 16.0, 'B'),
    ('J1', 'USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal', 'USB-C', W / 2 + 2.0, 3.675, 'B'),
    ('FB1', 'L_0603_1608Metric', 'Ferrite VBUS', 49.0 + DX, 6.0, 'B'),
    ('U8', 'SOT-23-5', 'TLV75733P 3V3_RF', 56.0 + DX, 9.0, 'B'),
    ('U9', 'SOT-23-5', 'TLV75733P 3V3_D', 63.0 + DX, 9.0, 'B'),
    # --- mounting (through hole)
    ('H1', 'MountingHole_3.2mm_M3_Pad_Via', 'M3', 3.5, 3.5, 'F'),
    ('H2', 'MountingHole_3.2mm_M3_Pad_Via', 'M3', W - 3.5, 3.5, 'F'),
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


def segment(p0, p1, w, net, layer='F.Cu'):
    return ('\t(segment (start %g %g) (end %g %g) (width %g) (layer "%s") (net %d) '
            '(uuid "%s"))\n' % (*k(*p0), *k(*p1), w, layer, net, uid()))


def via(p, net=1):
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
    # launch segment 0.25 wide (pad width), then 0.315 GCPW to the port pad
    lau = 0.45
    out += segment((cx - r_pad, cy), (cx - r_pad - lau, cy), W_LAUNCH, NETS['RF_RX'])
    out += segment((cx - r_pad - lau, cy), (rx_port_edge, cy), W_GCPW, NETS['RF_RX'])
    out += segment((cx + t_pad, cy), (cx + t_pad + lau, cy), W_LAUNCH, NETS['RF_TX'])
    out += segment((cx + t_pad + lau, cy), (tx_port_edge, cy), W_GCPW, NETS['RF_TX'])
    # via fence: two rows along each line
    for sgn, x_end in ((-1, rx_port_edge + 0.9), (+1, tx_port_edge - 0.9)):
        x = cx + sgn * 1.9                          # leave room next to the corner pads
        while (x - x_end) * sgn * -1 > 0 and abs(x - cx) < abs(x_end - cx) + 1e-6:
            for dy in (-FENCE_DY, FENCE_DY):
                out += via((x, cy + dy))
            x += sgn * FENCE_PITCH
    # centre-pad vias (GND) under U1
    for dx in (-0.4, 0.4):
        for dy in (-0.4, 0.4):
            out += via((cx + dx, cy + dy))
    return out


def rf_pour():
    """GND pour on L1 between the two antenna keep-outs, with the GCPW gap as clearance."""
    x0, x1 = RX_C[0] + 13.3, TX_C[0] - 13.3
    pts = [(x0, LF_H + 3.0), (x1, LF_H + 3.0), (x1, Y_RF + 14.0), (x0, Y_RF + 14.0)]
    return ('\t(zone (net 1) (net_name "GND") (layer "F.Cu") (uuid "%s") (name "L1_GND_CORRIDOR") '
            '(hatch edge 0.5) (priority 1) (connect_pads yes (clearance %g)) (min_thickness 0.15) '
            '(filled_areas_thickness no) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3)) '
            '(polygon (pts %s)))\n' % (uid(), GAP_GCPW, poly(pts)))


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
    for ref, fp, val, x, y, side in PARTS:
        nets = PART_NETS.get(ref) or ({'1': 'GND'} if ref.startswith('H') else
                                      (USB_NETS if ref == 'J1' else None))
        s += place(fp, ref, val, x, y, nets, side)
    # outline, zones, keep-outs
    s += gr_rect(0, 0, W, H, 'Edge.Cuts', 0.1)
    s += rf_routing()
    s += rf_pour()
    s += gnd_plane('In1.Cu', 'IN2_GND')
    s += gnd_plane('In2.Cu', 'IN3_GND')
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
        dict(name='Default', clearance=0.15, track_width=0.2, via_diameter=0.6, via_drill=0.3,
             diff_pair_width=0.315, diff_pair_gap=0.265, priority=2147483647),
        dict(name='RF50', clearance=0.185, track_width=0.315, via_diameter=0.6, via_drill=0.3,
             priority=0),
        dict(name='USB_HS', clearance=0.2, track_width=0.315, via_diameter=0.6, via_drill=0.3,
             diff_pair_width=0.315, diff_pair_gap=0.265, priority=1),
        dict(name='Power', clearance=0.2, track_width=0.4, via_diameter=0.8, via_drill=0.4,
             priority=2),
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
                             {'netclass': 'Power', 'pattern': '+*V*'}]},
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
    (HERE / (NAME + '.kicad_pcb')).write_text(board())
    (HERE / (NAME + '.kicad_pro')).write_text(project())
    (HERE / (NAME + '.kicad_dru')).write_text(DRU)
    (HERE / 'fp-lib-table').write_text(FP_LIB_TABLE)
    print('wrote', NAME, 'board %.0f x %.0f mm, %d footprints' % (W, H, len(PARTS)))


if __name__ == '__main__':
    main()
