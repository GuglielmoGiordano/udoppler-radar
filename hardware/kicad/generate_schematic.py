#!/usr/bin/env python3
"""
Schematic for the uDoppler radar board, generated from the board itself.

The PCB (udoppler-radar.kicad_pcb, written by generate_kicad.py) is the source of truth:
every footprint, its value and the net on each pad are read from it, so the schematic and the
board describe the same circuit by construction. Output:

    udoppler-radar.kicad_sch            root sheet: block diagram of the five sub-sheets
    sch_rf.kicad_sch                    BGT24LTR11 transceiver, antennas, IF test points
    sch_pll.kicad_sch                   ADF4159 PLL, 50 MHz TCXO, loop filter
    sch_baseband.kicad_sch              I/Q baseband (CW/FMCW filters, gain, ADC drivers), VREF
    sch_mcu.kicad_sch                   STM32F723, HSE crystal, SWD, decoupling
    sch_power.kicad_sch                 USB-C, regulators, ferrites, mounting holes
    udoppler.kicad_sym + sym-lib-table  project symbol library (the generated IC symbols)

Style: every pin ends in a short wire with a global label (signals) or a power symbol
(GND, 3V3_RF, 3V3_A, 3V3_D, VBUS, VBUS_F); unused pins get a no-connect flag. Global labels
keep the board's net names unchanged (no /sheet/ prefix), so "Update PCB from Schematic"
(Tools menu, with "Re-link footprints to schematic symbols based on their reference
designators") syncs without renaming nets or breaking the netclass patterns.

Run:  python generate_schematic.py   (after generate_kicad.py)
"""
import re
import uuid
from pathlib import Path

from sexpr import Q, dump, find, first, parse

HERE = Path(__file__).resolve().parent
NAME = 'udoppler-radar'
KICAD_SYM = Path('/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols')
G = 2.54                      # schematic grid
VERSION = '20250114'          # KiCad 9 file format (opens in 9 and later)

POWER_NETS = {'GND': 'GND', '3V3_RF': '+3V3', '3V3_A': '+3V3', '3V3_D': '+3V3',
              'VBUS': '+5V', 'VBUS_F': '+5V', 'VBUS_D': '+5V'}

SHEETS = [   # file stem, title, references (regex), description on the root sheet
    ('sch_rf', 'RF: BGT24LTR11 transceiver',
     r'^(U1|ANT\d|C1|C2|R1|R3|TP\d)$',
     'BGT24LTR11N16 24 GHz transceiver (U1), Rx/Tx 4x4 arrays (black boxes), IF test points'),
    ('sch_pll', 'PLL: ADF4159 + 50 MHz TCXO',
     r'^(U2|Y1|C6|C7|C8|C9|C10|C12|R24|C2[1-3]|R2[1-2])$',
     'ADF4159 fractional-N PLL closing the loop on the BGT24 divider output (DIV_OUT), '
     '50 MHz TCXO reference, loop filter (values TBD)'),
    ('sch_baseband', 'Baseband: I-Q IF chain',
     r'^(U3|U4|U5|U6|U10|FB2|[RC][1-3]\d\d)$',
     'I and Q IF chains: CW/FMCW mode switch, high-pass filters, ADA4807 gain and '
     'anti-alias stages, ADC drivers, VREF buffer, 3V3_A ferrite filter'),
    ('sch_mcu', 'MCU: STM32F723',
     r'^(U7|Y2|J2|C4\d\d|R40[12])$',
     'STM32F723VE: SPI to the PLL, ADC on I/Q, USB HS (internal PHY), SWD (Tag-Connect), '
     '25 MHz HSE'),
    ('sch_power', 'Power and USB-C',
     r'^(J1|U8|U9|U11|FB1|FB3|C20|C3[0-3]|R40[34]|H\d)$',
     'USB-C (sink, 5k1 on CC), USBLC6 ESD, entry ferrites FB1 (RF) and FB3 (digital), two TLV75733P LDOs: 3V3_RF (RF, PLL, analog) and 3V3_D '
     '(digital), VBUS ferrite, mounting holes'),
]

# Pin names for parts whose library symbol is generated here (pad number -> name).
PIN_NAMES = {
    'BGT24': {'1': 'VCC', '2': 'VEE', '3': 'RX', '4': 'VEE', '5': 'TX_ON', '6': 'IFQ',
              '7': 'IFI', '8': 'DIV_OUT', '9': 'VCC_DIV', '10': 'VEE', '11': 'TX',
              '12': 'VEE', '13': 'R_TUNE', '14': 'V_TUNE', '15': 'V_PTAT', '16': 'VCC_PTAT',
              '17': 'EP_VEE'},
    'ADF4159': {'1': 'CPGND', '2': 'AGND', '3': 'AGND', '4': 'RFINB', '5': 'RFINA',
                '6': 'AVDD', '7': 'AVDD', '8': 'AVDD', '9': 'REFIN', '10': 'DGND',
                '11': 'SDGND', '12': 'TXDATA', '13': 'CE', '14': 'CLK', '15': 'DATA',
                '16': 'LE', '17': 'MUXOUT', '18': 'SDVDD', '19': 'DVDD', '20': 'SW1',
                '21': 'SW2', '22': 'VP', '23': 'RSET', '24': 'CP', '25': 'EP'},
    'ADA4807-2': {'1': 'OUTA', '2': '-INA', '3': '+INA', '4': 'V-', '5': '+INB',
                  '6': '-INB', '7': 'OUTB', '8': 'V+'},
    'ADA4807-1': {'1': 'OUT', '2': 'V-', '3': '+IN', '4': '-IN', '5': '~{DISABLE}',
                  '6': 'V+'},
    'TS5A3157': {'1': 'NO', '2': 'GND', '3': 'NC', '4': 'COM', '5': 'V+', '6': 'IN'},
    'TLV75733P': {'1': 'IN', '2': 'GND', '3': 'EN', '4': 'NC', '5': 'OUT'},
    'TCXO': {'1': 'E/~{D}', '2': 'GND', '3': 'OUT', '4': 'VDD'},
    'SWD': {'1': 'VCC', '2': 'SWDIO', '3': '~{RESET}', '4': 'SWCLK', '5': 'GND',
            '6': 'SWO'},
    'ANT': {'1': 'RF'},
    'USBLC6': {'1': 'I/O1', '2': 'GND', '3': 'I/O2', '4': 'I/O2', '5': 'VBUS', '6': 'I/O1'},
}
# Library symbol for passives and simple parts: (lib, name)
LIB_PART = {
    'R': ('Device', 'R'), 'C': ('Device', 'C'), 'FB': ('Device', 'FerriteBead'),
    'Y2': ('Device', 'Crystal_GND24'), 'TP': ('Connector', 'TestPoint'),
    'H': ('Mechanical', 'MountingHole_Pad'),
}


def uid():
    return Q(str(uuid.uuid4()))


def natkey(s):
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', s)]


# ------------------------------------------------------------------ read the board
def read_board():
    pcb = parse((HERE / (NAME + '.kicad_pcb')).read_text())
    parts = {}
    for fp in find(pcb, 'footprint'):
        props = {p[1]: p[2] for p in find(fp, 'property')}
        ref = props['Reference']
        pads = {}
        for pad in find(fp, 'pad'):
            num = pad[1]
            if not num:
                continue
            net = first(pad, 'net')
            name = net[-1] if net else ''
            pads.setdefault(num, set()).add(str(name))
        pads = {k: (sorted(v - {''}) or [''])[0] for k, v in pads.items()}
        side = first(fp, 'layer')[1]
        parts[ref] = dict(ref=ref, fp=str(fp[1]), value=props.get('Value', ''), pads=pads,
                          side='B' if side.startswith('B') else 'F')
    return parts


# ------------------------------------------------------------------ library symbols
_LIBCACHE = {}


def lib_symbol(lib, name):
    """A library symbol, flattened if it extends another, renamed to lib:name."""
    if lib not in _LIBCACHE:
        L = parse((KICAD_SYM / (lib + '.kicad_sym')).read_text())
        _LIBCACHE[lib] = {s[1]: s for s in find(L, 'symbol')}
    syms = _LIBCACHE[lib]
    s = syms[name]
    ext = first(s, 'extends')
    if ext:
        base = syms[ext[1]]
        own = {p[1]: p for p in find(s, 'property')}
        out = [x for x in base if not (isinstance(x, list) and x and x[0] == 'property')]
        props = [own.get(p[1], p) for p in find(base, 'property')]
        out = out[:2] + props + out[2:]
        s = out
        # rename unit sub-symbols base_U_V -> name_U_V
        for x in s:
            if isinstance(x, list) and x and x[0] == 'symbol':
                x[1] = Q(re.sub(r'^.*(_\d+_\d+)$', name + r'\1', x[1]))
    s = [x for x in s if not (isinstance(x, list) and x and x[0] in ('extends', 'embedded_fonts'))]
    s = list(s)
    s[1] = Q('%s:%s' % (lib, name))
    return s


def symbol_pins(sym):
    """[(number, name, x, y, angle, length)] of a symbol (all units)."""
    out = []

    def walk(e):
        for x in e:
            if isinstance(x, list) and x:
                if x[0] == 'pin':
                    at = first(x, 'at')
                    out.append((str(first(x, 'number')[1]), str(first(x, 'name')[1]),
                                float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0,
                                float(first(x, 'length')[1])))
                else:
                    walk(x)
    walk(sym)
    return out


def ic_symbol(name, pins, nets, ref_prefix='U', descr='', sort_names=False):
    """Box symbol. pins: {number: pin name}; nets: {number: net}. Power nets on top,
    GND at the bottom, the rest split left / right."""
    top = [n for n in pins if nets.get(n, '') in POWER_NETS and nets[n] != 'GND']
    bot = [n for n in pins if nets.get(n, '') == 'GND']
    side = [n for n in pins if n not in top and n not in bot]
    key = (lambda n: natkey(pins[n])) if sort_names else natkey
    side.sort(key=key)
    top.sort(key=natkey)
    bot.sort(key=natkey)
    # all pins on the two sides: supply pins head the left side, GND closes the right side
    n_all = len(top) + len(side) + len(bot)
    n_left = max(0, (n_all + 1) // 2 - len(top))
    if len(side) <= 3 and not sort_names:
        n_left = len(side)
    left, right = top + side[:n_left], side[n_left:] + bot
    cw = 1.0                                      # name text width per char (1.27 font)
    lw = max([len(pins[n]) for n in left] + [2]) * cw
    rw = max([len(pins[n]) for n in right] + [2]) * cw
    width = max(lw + rw + 3 * G, 6 * G)
    width = G * round(width / G / 2 + 0.49) * 2
    rows = max(len(left), len(right), 2)
    height = G * (rows + 1)
    height = G * round(height / G / 2 + 0.49) * 2
    x0, x1 = -width / 2, width / 2
    y0, y1 = height / 2, -height / 2              # symbol frame: y up
    body = [['rectangle', ['start', x0, y0], ['end', x1, y1],
             ['stroke', ['width', 0.254], ['type', 'default']], ['fill', ['type', 'background']]]]
    pl = []

    def pin(n, x, y, ang):
        pl.append(['pin', 'passive', 'line', ['at', round(x, 3), round(y, 3), ang],
                   ['length', G],
                   ['name', Q(pins[n]), ['effects', ['font', ['size', 1.27, 1.27]]]],
                   ['number', Q(n), ['effects', ['font', ['size', 1.27, 1.27]]]]])
    ytop = y0 - G
    for i, n in enumerate(left):
        pin(n, x0 - G, ytop - i * G, 0)
    for i, n in enumerate(right):
        pin(n, x1 + G, ytop - i * G, 180)
    sym = ['symbol', Q('udoppler:' + name), ['pin_names', ['offset', 0.508]],
           ['exclude_from_sim', 'no'], ['in_bom', 'yes'], ['on_board', 'yes'],
           ['property', Q('Reference'), Q(ref_prefix), ['at', x0, y0 + 1.27, 0],
            ['effects', ['font', ['size', 1.27, 1.27]], ['justify', 'left', 'bottom']]],
           ['property', Q('Value'), Q(name), ['at', x1, y0 + 1.27, 0],
            ['effects', ['font', ['size', 1.27, 1.27]], ['justify', 'right', 'bottom']]],
           ['property', Q('Footprint'), Q(''), ['at', 0, 0, 0],
            ['effects', ['font', ['size', 1.27, 1.27]], ['hide', 'yes']]],
           ['property', Q('Datasheet'), Q(''), ['at', 0, 0, 0],
            ['effects', ['font', ['size', 1.27, 1.27]], ['hide', 'yes']]],
           ['property', Q('Description'), Q(descr), ['at', 0, 0, 0],
            ['effects', ['font', ['size', 1.27, 1.27]], ['hide', 'yes']]],
           ['symbol', Q(name + '_0_1')] + body,
           ['symbol', Q(name + '_1_1')] + pl]
    return sym


# ------------------------------------------------------------------ symbol choice
def choose(part, mcu_names):
    """-> (symbol expression for the lib cache, lib_id, rotation)"""
    ref, val, pads = part['ref'], part['value'], part['pads']
    m = re.match(r'[A-Z]+', ref).group(0)
    if m in ('R', 'C') and ref not in LIB_PART:
        lib, nm = LIB_PART[m]
        return lib_symbol(lib, nm), '%s:%s' % (lib, nm), 90
    if m == 'FB':
        return lib_symbol('Device', 'FerriteBead'), 'Device:FerriteBead', 90
    if ref == 'Y2':
        return lib_symbol('Device', 'Crystal_GND24'), 'Device:Crystal_GND24', 0
    if m == 'TP':
        return lib_symbol('Connector', 'TestPoint'), 'Connector:TestPoint', 0
    if m == 'H':
        return lib_symbol('Mechanical', 'MountingHole_Pad'), 'Mechanical:MountingHole_Pad', 0
    if ref == 'U1':
        key, sname, d = 'BGT24', 'BGT24LTR11N16', 'Infineon 24 GHz radar transceiver, TSNP-16-9'
    elif ref == 'U2':
        key, sname, d = 'ADF4159', 'ADF4159', 'ADI 13 GHz fractional-N FMCW PLL, LFCSP-24'
    elif ref in ('U3', 'U4'):
        key, sname, d = 'ADA4807-2', 'ADA4807-2', 'ADI dual rail-to-rail op amp, MSOP-8'
    elif ref == 'U6':
        key, sname, d = 'ADA4807-1', 'ADA4807-1', 'ADI rail-to-rail op amp, SOT-23-6'
    elif ref in ('U5', 'U10'):
        key, sname, d = 'TS5A3157', 'TS5A3157', 'TI SPDT analog switch, SOT-23-6'
    elif ref in ('U8', 'U9'):
        key, sname, d = 'TLV75733P', 'TLV75733P', 'TI 1 A LDO 3.3 V, SOT-23-5'
    elif ref == 'U11':
        key, sname, d = 'USBLC6', 'USBLC6-2SC6', 'ST USB ESD protection, SOT-23-6'
    elif ref == 'Y1':
        key, sname, d = 'TCXO', 'TCXO_50MHz', '50 MHz TCXO, 3.2x2.5 mm 4-pad'
    elif ref == 'J2':
        key, sname, d = 'SWD', 'TC2030-NL_SWD', 'Tag-Connect TC2030-NL, ARM SWD'
    elif ref.startswith('ANT'):
        key, sname, d = 'ANT', 'ANT_4x4_' + ('RX' if ref == 'ANT1' else 'TX'), \
            '4x4 CP patch array, 50 ohm port (black box)'
    elif ref == 'U7':
        names = {n: mcu_names.get(n, n) for n in pads}
        return ic_symbol('STM32F723VETx', names, pads, 'U',
                         'ST STM32F723VE, LQFP-100', sort_names=True), \
            'udoppler:STM32F723VETx', 0
    elif ref == 'J1':
        usb = {'A1': 'GND', 'A12': 'GND', 'B1': 'GND', 'B12': 'GND', 'A4': 'VBUS',
               'A9': 'VBUS', 'B4': 'VBUS', 'B9': 'VBUS', 'A5': 'CC1', 'B5': 'CC2',
               'A6': 'D+', 'B6': 'D+', 'A7': 'D-', 'B7': 'D-', 'A8': 'SBU1', 'B8': 'SBU2',
               'SH': 'SHIELD'}
        return ic_symbol('USB_C_USB2.0_16P', {n: usb.get(n, n) for n in pads}, pads, 'J',
                         'USB-C receptacle, USB 2.0, GCT USB4105'), \
            'udoppler:USB_C_USB2.0_16P', 0
    else:
        raise KeyError(ref)
    names = {n: PIN_NAMES[key].get(n, n) for n in pads}
    pre = re.match(r'[A-Z]+', ref).group(0)
    return ic_symbol(sname, names, pads, pre, d), 'udoppler:' + sname, 0


def mcu_pin_names():
    s = lib_symbol('MCU_ST_STM32F7', 'STM32F723VETx')
    return {n: nm for n, nm, *_ in symbol_pins(s)}


# ------------------------------------------------------------------ geometry
def xform(x, y, rot):
    """Symbol coords (y up) -> offset on the sheet (y down) for rotation rot (CCW)."""
    sx, sy = x, -y
    for _ in range(int(rot // 90) % 4):
        sx, sy = sy, -sx
    return sx, sy


def snap(v):
    return round(round(v / 1.27) * 1.27, 3)


class Sheet:
    def __init__(self, stem, title, root_uuid):
        self.stem, self.title = stem, title
        self.uuid = uid()
        self.root = root_uuid
        self.items = []
        self.libs = {}

    def path(self):
        return '/%s/%s' % (self.root, self.uuid)

    def wire(self, a, b):
        self.items.append(['wire', ['pts', ['xy', *a], ['xy', *b]],
                           ['stroke', ['width', 0], ['type', 'default']], ['uuid', uid()]])

    def label(self, net, p, d):
        ang = {(-1, 0): 180, (1, 0): 0, (0, -1): 90, (0, 1): 270}[d]
        just = 'left' if ang in (0, 90) else 'right'
        self.items.append(['global_label', Q(net), ['shape', 'passive'],
                           ['at', *p, ang], ['fields_autoplaced', 'yes'],
                           ['effects', ['font', ['size', 1.27, 1.27]], ['justify', just]],
                           ['uuid', uid()],
                           ['property', Q('Intersheetrefs'), Q('${INTERSHEET_REFS}'),
                            ['at', *p, 0],
                            ['effects', ['font', ['size', 1.27, 1.27]], ['hide', 'yes']]]])

    def noconnect(self, p):
        self.items.append(['no_connect', ['at', *p], ['uuid', uid()]])

    def text(self, s, p, size=1.27):
        self.items.append(['text', Q(s), ['exclude_from_sim', 'no'], ['at', *p, 0],
                           ['effects', ['font', ['size', size, size]],
                            ['justify', 'left', 'bottom']], ['uuid', uid()]])

    def place(self, sym, lib_id, ref, value, fp, at, rot, pads, power=False, out_dir=None):
        self.libs[lib_id] = sym
        x, y = at
        props = [('Reference', ref), ('Value', value), ('Footprint', fp),
                 ('Datasheet', ''), ('Description', '')]
        out = ['symbol', ['lib_id', Q(lib_id)], ['at', x, y, rot], ['unit', 1],
               ['exclude_from_sim', 'no'], ['in_bom', 'no' if power else 'yes'],
               ['on_board', 'no' if power else 'yes'], ['dnp', 'no'],
               ['fields_autoplaced', 'yes'], ['uuid', uid()]]
        pins = symbol_pins(sym)
        ys = [py for *_, py, _a, _l in [(p[2], p[3], p[4], p[5]) for p in pins]] or [0]
        top = max([p[3] for p in pins] + [0])
        top = max([abs(xform(p[2], p[3], rot)[1]) for p in pins] + [0])
        for i, (k_, v) in enumerate(props):
            eff = ['effects', ['font', ['size', 1.27, 1.27]]]
            ang = 90 if rot in (90, 270) else 0      # field angles turn with the symbol
            if power:
                pos = (x, y)
                if k_ == 'Value' and out_dir:
                    off = 4.0 + (len(v) * 0.55 if out_dir[0] else 0.5)
                    pos = (x + out_dir[0] * off, y + out_dir[1] * off)
                elif k_ != 'Value' or not out_dir:
                    eff.append(['hide', 'yes'])
            elif k_ == 'Reference':
                pos = (x, y - top - 1.27 - (2.54 if rot in (90, 270) else 0))
            elif k_ == 'Value':
                pos = (x, y - top - 1.27 - (0 if rot in (90, 270) else 2.54))
                if rot in (90, 270):
                    pos = (x, y + top + 2.54)
            else:
                pos = (x, y)
                eff.append(['hide', 'yes'])
            if rot in (90, 270) and not power:
                ang = 90
            out.append(['property', Q(k_), Q(v), ['at', snap(pos[0]), snap(pos[1]), ang], eff])
        for p in pins:
            out.append(['pin', Q(p[0]), ['uuid', uid()]])
        out.append(['instances', ['project', Q(NAME),
                                  ['path', Q(self.path()), ['reference', Q(ref)], ['unit', 1]]]])
        self.items.append(out)
        # pin endpoints, outward direction
        ends = []
        for num, nm, px, py, ang, ln in pins:
            ox, oy = xform(px, py, rot)
            # pin body direction in symbol frame
            dx, dy = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[int(ang) % 360]
            bx, by = xform(dx, dy, rot)
            ends.append((num, (round(x + ox, 3), round(y + oy, 3)), (-round(bx), -round(by))))
        return ends

    def connect(self, ends, pads, pwr):
        for num, p, d in ends:
            net = pads.get(num, '')
            if not net:
                self.noconnect(p)
                continue
            q = (round(p[0] + d[0] * G, 3), round(p[1] + d[1] * G, 3))
            self.wire(p, q)
            if net in POWER_NETS:
                pwr.append((self, net, q, d))
            else:
                self.label(net, q, d)

    def write(self, page, paper='A3'):
        libs = [self.libs[k] for k in sorted(self.libs)]
        doc = ['kicad_sch', ['version', VERSION], ['generator', Q('udoppler_generate_schematic')],
               ['generator_version', Q('1.0')], ['uuid', self.uuid], ['paper', Q(paper)],
               ['title_block', ['title', Q(self.title)], ['date', Q('2026-12-08')],
                ['rev', Q('v0')], ['company', Q('uDoppler radar')],
                ['comment', 1, Q('Generated by generate_schematic.py from udoppler-radar.kicad_pcb')]],
               ['lib_symbols'] + libs] + self.items + [['embedded_fonts', 'no']]
        (HERE / (self.stem + '.kicad_sch')).write_text(dump(doc) + '\n')


POWER_LIB = {}
POWER_TEXT_UP = {'power:GND': False}


def power_symbol(sh, net, p, d, counter):
    """Power symbol (or GND) at p, pointing outward along d."""
    lib = POWER_NETS[net]
    sym = POWER_LIB.setdefault(lib, lib_symbol('power', lib))
    if lib == 'GND':
        rot = {(0, 1): 0, (1, 0): 90, (0, -1): 180, (-1, 0): 270}[d]
    else:
        rot = {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[d]
    counter[0] += 1
    sh.place(sym, 'power:' + lib, '#PWR%03d' % counter[0], net, '', p, rot, {}, power=True,
             out_dir=d)


def main():
    parts = read_board()
    mcu = mcu_pin_names()
    root_uuid = uid()
    sheets = [Sheet(stem, title, root_uuid) for stem, title, _, _ in SHEETS]
    owner = {}
    for ref in parts:
        for i, (_, _, rx, _) in enumerate(SHEETS):
            if re.match(rx, ref):
                owner[ref] = i
                break
        else:
            raise SystemExit('no sheet for ' + ref)
    custom = {}
    pwr = []
    for i, sh in enumerate(sheets):
        refs = sorted([r for r in parts if owner[r] == i], key=natkey)
        ics = [r for r in refs if not re.match(r'^(R|C|FB|TP|H)\d', r)]
        pas = [r for r in refs if r not in ics]
        x, y = 40.64, 50.8
        row_h = 0
        for r in ics:                                     # ICs on the top band
            part = parts[r]
            sym, lib_id, rot = choose(part, mcu)
            if lib_id.startswith('udoppler:'):
                custom[lib_id] = sym
            pins = symbol_pins(sym)
            w = max([abs(p[2]) for p in pins] + [5]) * 2
            h = max([abs(p[3]) for p in pins] + [5]) * 2
            if x + w / 2 + 30 > 400:
                x, y = 40.64, y + row_h + 30
                row_h = 0
            cx = snap(x + w / 2 + 25)
            cy = snap(y + h / 2 + 5)
            fp = part['fp']
            ends = sh.place(sym, lib_id, r, part['value'], fp, (cx, cy), rot, part['pads'])
            sh.connect(ends, part['pads'], pwr)
            x = cx + w / 2 + 35
            row_h = max(row_h, h)
        # passives in a grid below
        y = snap(y + row_h + 30)
        x = 30.48
        for j, r in enumerate(pas):
            part = parts[r]
            sym, lib_id, rot = choose(part, mcu)
            if x > 370:
                x, y = 30.48, y + 17.78
            cx, cy = snap(x + 20), snap(y)
            ends = sh.place(sym, lib_id, r, part['value'], part['fp'], (cx, cy), rot,
                            part['pads'])
            sh.connect(ends, part['pads'], pwr)
            x += 55.88
    counter = [0]
    for sh, net, p, d in pwr:
        power_symbol(sh, net, p, d, counter)
    # one PWR_FLAG per power net (the nets are driven by the regulators / USB, but the
    # symbols are passive): put them on the power sheet
    psheet = sheets[-1]
    flag = lib_symbol('power', 'PWR_FLAG')
    for k_, net in enumerate(sorted(POWER_NETS)):
        p = (snap(30.48 + k_ * 25.4), 30.48)
        counter[0] += 1
        e = psheet.place(flag, 'power:PWR_FLAG', '#FLG%02d' % (k_ + 1), 'PWR_FLAG', '', p, 0,
                         {}, power=True)
        q = (p[0], snap(p[1] + G))
        psheet.wire(p, q)
        power_symbol(psheet, net, q, (0, 1), counter)
    psheet.text('PWR_FLAG: the power nets are driven by U8/U9/J1, whose symbol pins are '
                'passive.', (30.48, 22.86))
    for i, sh in enumerate(sheets):
        sh.text(SHEETS[i][3], (30.48, 17.78), 1.5)
        sh.write(i + 2)
    write_root(root_uuid, sheets)
    write_lib(custom)
    print('wrote %d sheets, %d symbols, %d custom symbols' % (
        len(sheets), len(parts), len(custom)))


def write_root(root_uuid, sheets):
    items = []
    w, h = 76.2, 25.4
    for i, sh in enumerate(sheets):
        x = 30.48 + (i % 3) * (w + 30.48)
        y = 60.96 + (i // 3) * (h + 40.64)
        items.append(['sheet', ['at', x, y], ['size', w, h], ['exclude_from_sim', 'no'],
                      ['in_bom', 'yes'], ['on_board', 'yes'], ['dnp', 'no'],
                      ['fields_autoplaced', 'yes'],
                      ['stroke', ['width', 0.1524], ['type', 'solid']],
                      ['fill', ['color', 0, 0, 0, 0.0]], ['uuid', sh.uuid],
                      ['property', Q('Sheetname'), Q(sh.title), ['at', x, snap(y - 0.7), 0],
                       ['effects', ['font', ['size', 1.27, 1.27]], ['justify', 'left', 'bottom']]],
                      ['property', Q('Sheetfile'), Q(sh.stem + '.kicad_sch'),
                       ['at', x, snap(y + h + 0.6), 0],
                       ['effects', ['font', ['size', 1.27, 1.27]], ['justify', 'left', 'top']]],
                      ['instances', ['project', Q(NAME),
                                     ['path', Q('/' + root_uuid), ['page', Q(str(i + 2))]]]]])
        items.append(['text', Q(SHEETS[i][3]), ['exclude_from_sim', 'no'],
                      ['at', x, snap(y + h + 5.08), 0],
                      ['effects', ['font', ['size', 1.27, 1.27]], ['justify', 'left', 'top']],
                      ['uuid', uid()]])
    items.append(['text', Q('uDoppler 24 GHz FMCW radar: BGT24LTR11 transceiver, ADF4159 PLL, '
                            'I/Q baseband, STM32F723 + USB-C.\nGenerated from the board '
                            '(generate_schematic.py): all nets are global labels with the '
                            'board net names.'),
                  ['exclude_from_sim', 'no'], ['at', 30.48, 30.48, 0],
                  ['effects', ['font', ['size', 2.0, 2.0]], ['justify', 'left', 'bottom']],
                  ['uuid', uid()]])
    doc = ['kicad_sch', ['version', VERSION], ['generator', Q('udoppler_generate_schematic')],
           ['generator_version', Q('1.0')], ['uuid', root_uuid], ['paper', Q('A3')],
           ['title_block', ['title', Q('uDoppler radar - 24 GHz FMCW board')],
            ['date', Q('2026-12-08')], ['rev', Q('v0')], ['company', Q('uDoppler radar')],
            ['comment', 1, Q('Stackup Multi-CB 4L-H01: RO4350B 168um / FR4 / RO4350B 168um')]],
           ['lib_symbols']] + items + [
           ['sheet_instances', ['path', Q('/'), ['page', Q('1')]]],
           ['embedded_fonts', 'no']]
    (HERE / (NAME + '.kicad_sch')).write_text(dump(doc) + '\n')


def write_lib(custom):
    syms = []
    for lib_id in sorted(custom):
        s = list(custom[lib_id])
        s[1] = Q(lib_id.split(':', 1)[1])
        syms.append(s)
    doc = ['kicad_symbol_lib', ['version', VERSION], ['generator', Q('udoppler_generate_schematic')],
           ['generator_version', Q('1.0')]] + syms
    (HERE / 'udoppler.kicad_sym').write_text(dump(doc) + '\n')
    (HERE / 'sym-lib-table').write_text(
        '(sym_lib_table\n  (version 7)\n  (lib (name "udoppler")(type "KiCad")'
        '(uri "${KIPRJMOD}/udoppler.kicad_sym")(options "")'
        '(descr "uDoppler radar generated symbols"))\n)\n')


if __name__ == '__main__':
    main()
