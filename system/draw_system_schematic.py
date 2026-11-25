"""Draws docs/system_schematic.svg (system-level schematic). Usage: python system/draw_system_schematic.py docs/system_schematic.svg"""
import sys
W, H = 1400, 880
RF, BB, DG, PW, INK, MUTE = "#d4581f", "#00977a", "#257de0", "#1f1f1f", "#1f1f1f", "#6b6b6b"
o = []
def a(s): o.append(s)
def t(x, y, s, size=12, anchor="start", fill=INK, weight="normal", style="normal"):
    a(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" font-weight="{weight}" font-style="{style}">{s}</text>')
def line(pts, col=INK, w=1.6, dash=None, arrow=False):
    d = " ".join(f"{x},{y}" for x, y in pts)
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    m = f' marker-end="url(#a_{col[1:]})"' if arrow else ""
    a(f'<polyline points="{d}" fill="none" stroke="{col}" stroke-width="{w}"{extra}{m}/>')
def dot(x, y, col=INK): a(f'<circle cx="{x}" cy="{y}" r="3" fill="{col}"/>')
def ic(x, y, w, h, ref, name, sub=None, sub_y=None):
    a(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fffdf3" stroke="{INK}" stroke-width="2"/>')
    t(x, y - 22, ref, 13, weight="bold")
    t(x, y - 8, name, 12)
    if sub:
        for i, sl in enumerate(sub.split("|")):
            t(x + w/2, (sub_y or y + h + 15) + 13 * i, sl, 10, "middle", MUTE)
def pin(x, y, side, name, col=INK, L=18):
    # side: 'l','r','t','b' = which edge of the IC; draws stub outward and name inside
    if side == "l":
        line([(x - L, y), (x, y)], col); t(x + 5, y + 4, name, 10.5)
        return (x - L, y)
    if side == "r":
        line([(x, y), (x + L, y)], col); t(x - 5, y + 4, name, 10.5, "end")
        return (x + L, y)
    if side == "t":
        line([(x, y - L), (x, y)], col); a(f'<text x="{x+3}" y="{y+6}" font-size="10" transform="rotate(90 {x+3} {y+6})" fill="{INK}">{name}</text>')
        return (x, y - L)
    if side == "b":
        line([(x, y), (x, y + L)], col); a(f'<text x="{x-3}" y="{y-6}" font-size="10" text-anchor="start" transform="rotate(-90 {x-3} {y-6})" fill="{INK}">{name}</text>')
        return (x, y + L)
def netlabel(x, y, name, col, direction="r"):
    # flag shape pointing in direction
    w = 7.2 * len(name) + 14
    if direction == "r":
        pts = f"{x},{y} {x+8},{y-9} {x+w},{y-9} {x+w},{y+9} {x+8},{y+9}"
        tx = x + 10
    else:
        pts = f"{x},{y} {x-8},{y-9} {x-w},{y-9} {x-w},{y+9} {x-8},{y+9}"
        tx = x - w + 4
    a(f'<polygon points="{pts}" fill="#ffffff" stroke="{col}" stroke-width="1.3"/>')
    t(tx, y + 4, name, 10, fill=col, weight="bold")
def pwr(x, y, name, up=True):
    if up:
        line([(x, y), (x, y - 12)], PW); line([(x - 8, y - 12), (x + 8, y - 12)], PW, 2)
        t(x, y - 17, name, 9.5, "middle", PW, "bold")
    else:
        line([(x, y), (x, y + 10)], PW)
        for i, ww in enumerate((9, 6, 3)):
            line([(x - ww, y + 10 + 3*i), (x + ww, y + 10 + 3*i)], PW, 1.3)
def note(x, y, s, col=MUTE, anchor="start"): t(x, y, s, 10, anchor, col, style="italic")
def box(x, y, w, h, title, lines=(), col=INK, fill="#ffffff"):
    a(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{fill}" stroke="{col}" stroke-width="1.4"/>')
    t(x + w/2, y + 15, title, 11, "middle", weight="bold")
    for i, s in enumerate(lines): t(x + w/2, y + 29 + 12*i, s, 9.5, "middle", MUTE)
def opamp(x, y, ref, note_s):
    # triangle pointing right, input at x, output at x+44, centre y
    a(f'<path d="M{x},{y-22} L{x+44},{y} L{x},{y+22} Z" fill="#ffffff" stroke="{BB}" stroke-width="1.6"/>')
    t(x + 4, y - 7, "+", 11, fill=BB); t(x + 4, y + 13, "−", 11, fill=BB)
    t(x + 20, y - 26, ref, 10, "middle", weight="bold")
    t(x + 20, y + 35, note_s, 9.5, "middle", MUTE)
def cap(x, y, col=BB):  # series cap horizontally centred at x
    line([(x - 3, y - 9), (x - 3, y + 9)], col, 2); line([(x + 3, y - 9), (x + 3, y + 9)], col, 2)
def res_v(x, y1, y2, col=INK):  # zig-zag vertical resistor
    n = 6; h = (y2 - y1) / n; pts = [(x, y1)]
    for i in range(n): pts.append((x + (6 if i % 2 == 0 else -6), y1 + h * (i + 0.5)))
    pts.append((x, y2)); line(pts, col, 1.4)
def patch_array(x, y, n, s, col="#c8a24a"):
    for i in range(n):
        for j in range(n):
            a(f'<rect x="{x + i*s}" y="{y + j*s}" width="{s*0.62:.1f}" height="{s*0.62:.1f}" fill="{col}"/>')

a(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Helvetica, Arial, sans-serif">')
a('<title>µDoppler radar: system schematic</title>')
a('<defs>' + "".join(
    f'<marker id="a_{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
    for c in (RF, BB, DG, PW)) + '</defs>')
a(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
# drawing frame with zone markers
a(f'<rect x="12" y="12" width="{W-24}" height="{H-24}" fill="none" stroke="{INK}" stroke-width="2"/>')
a(f'<rect x="24" y="24" width="{W-48}" height="{H-48}" fill="none" stroke="{INK}" stroke-width="0.8"/>')
for i in range(7):
    cx = 24 + (W - 48) * (i + 0.5) / 7
    t(cx, 22, str(i + 1), 9, "middle", MUTE); t(cx, H - 14, str(i + 1), 9, "middle", MUTE)
for j, L in enumerate("ABCD"):
    cy = 24 + (H - 48) * (j + 0.5) / 4
    t(18, cy, L, 9, "middle", MUTE); t(W - 18, cy, L, 9, "middle", MUTE)

# zone shading
a(f'<rect x="40" y="40" width="530" height="430" rx="8" fill="#fdf1ea" stroke="{RF}" stroke-dasharray="6 4"/>')
t(52, 58, "RF ZONE · Rogers RO4350B 0.168 mm", 11, fill=RF, weight="bold")
a(f'<rect x="590" y="40" width="430" height="430" rx="8" fill="#eaf7f3" stroke="{BB}" stroke-dasharray="6 4"/>')
t(602, 58, "BASEBAND · ×2 identical channels (I, Q)", 11, fill=BB, weight="bold")
a(f'<rect x="1040" y="40" width="330" height="430" rx="8" fill="#edf4fd" stroke="{DG}" stroke-dasharray="6 4"/>')
t(1052, 58, "DIGITAL · ADC + USB", 11, fill=DG, weight="bold")
a(f'<rect x="40" y="490" width="530" height="215" rx="8" fill="#f6f6f6" stroke="#9a9a9a" stroke-dasharray="6 4"/>')
t(52, 508, "FREQUENCY GENERATION · FMCW ramp / CW", 11, fill=MUTE, weight="bold")
a(f'<rect x="590" y="490" width="780" height="215" rx="8" fill="#f6f6f6" stroke="#9a9a9a" stroke-dasharray="6 4"/>')
t(602, 508, "POWER · USB bus-powered, ≈ 260 mA @ 3.3 V", 11, fill=MUTE, weight="bold")

# ---------------- RF zone -----------------
# ANT1 Tx
patch_array(70, 92, 4, 15); t(100, 168, "ANT1", 12, "middle", weight="bold")
t(100, 182, "Tx 4×4 patch array", 10, "middle"); t(100, 195, "17.1 dBi · RHCP", 10, "middle", MUTE)
# ANT2 Rx
patch_array(70, 262, 4, 15); t(100, 338, "ANT2", 12, "middle", weight="bold")
t(100, 352, "Rx 4×4 patch array", 10, "middle"); t(100, 365, "17.1 dBi · LHCP", 10, "middle", MUTE)
# AT1
box(170, 104, 70, 34, "AT1", ["−3.5 dB pad"], RF)
# U1
ic(330, 90, 170, 280, "U1", "BGT24LTR11N16", "SiGe transceiver, TSNP-16|exposed pad = GND", 290)
p_tx = pin(330, 121, "l", "TX", RF)
p_rx = pin(330, 300, "l", "RX", RF)
p_ifi = pin(500, 150, "r", "IFI", BB)
p_ifq = pin(500, 300, "r", "IFQ", BB)
p_div = pin(500, 215, "r", "DIV_OUT", RF)
p_txon = pin(500, 250, "r", "TX_ON", DG)
p_vt = pin(370, 370, "b", "VTUNE", INK)
p_rt = pin(420, 370, "b", "R_TUNE", INK)
p_ptat = pin(465, 370, "b", "V_PTAT", INK)
for x, n in ((440, "VCC"), (465, "VCC_PTAT"), (490, "VCC_DIV")):
    pin(x, 90, "t", n)
line([(440, 72), (490, 72)], PW); line([(465, 72), (465, 62)], PW); pwr(465, 62, "+3V3_RF")
# internal sketch of U1
a(f'<circle cx="415" cy="200" r="16" fill="none" stroke="{MUTE}"/>'); a(f'<path d="M405,200 q5,-9 10,0 t10,0" fill="none" stroke="{MUTE}"/>')
t(415, 230, "VCO · PA · LNA", 9.5, "middle", MUTE); t(415, 242, "I/Q mixer · ÷16", 9.5, "middle", MUTE)
# RF wires
line([p_tx, (240, 121)], RF, 2, arrow=True)
line([(170, 121), (132, 121)], RF, 2, arrow=True)
line([(132, 300), p_rx], RF, 2, arrow=True)
note(150, 293, "50 Ω GCPW")
note(250, 112, "50 Ω GCPW")
note(140, 230, "24.05–24.25 GHz · EIRP 19.6 dBm", RF)
note(140, 243, "Tx–Rx isolation ≥ 40 dB", RF)
# R_TUNE resistor to GND
res_v(p_rt[0], p_rt[1], p_rt[1] + 26); pwr(p_rt[0], p_rt[1] + 26, "", up=False)
t(p_rt[0] + 9, p_rt[1] + 18, "R1 16k", 9.5, fill=MUTE)
note(p_ptat[0] + 6, p_ptat[1] + 12, "NC (PLL mode)")

netlabel(p_div[0], p_div[1], "DIV_OUT", RF)
note(p_div[0] + 2, p_div[1] - 13, "1.51 GHz", RF)
netlabel(p_txon[0], p_txon[1], "TX_ON", DG)
a('<g transform="translate(0,60)">')
# ---------------- PLL zone -----------------
ic(300, 480, 170, 130, "U2", "ADF4159 ramp PLL")
u2_rfin = pin(470, 505, "r", "RFINA", RF)
u2_mux = pin(470, 527, "r", "MUXOUT", DG)
u2_clk = pin(470, 549, "r", "CLK", DG)
u2_dat = pin(470, 571, "r", "DATA", DG)
u2_le = pin(470, 593, "r", "LE", DG)
u2_cp = pin(300, 510, "l", "CPOUT", INK)
u2_ref = pin(300, 590, "l", "REFIN", INK)
px, py = pin(455, 480, "t", "AVDD"); pwr(px, py, "+3V3_RF")
# DIV_OUT -> RFINA
netlabel(u2_rfin[0], u2_rfin[1], "DIV_OUT", RF)
# loop filter LF1 and VTUNE
box(185, 495, 75, 32, "LF1", ["loop filter"])
line([u2_cp, (260, 510)], INK)
line([(185, 510), (160, 510), (160, 360), (p_vt[0], 360), (p_vt[0], p_vt[1] - 60)], INK, 1.6, arrow=True)
note(166, 352, "VTUNE 0.7–2.5 V")
# TCXO
box(60, 570, 100, 40, "Y1 TCXO", ["50 MHz"])
line([(160, 590), u2_ref], INK, 1.6, arrow=True)
px, py = (110, 570); pwr(px, py, "+3V3_RF")
note(52, 632, "FMCW: 200 MHz ramp in 400 µs + 100 µs reset · CW: carrier parked at 24.15 GHz")
for p, n in ((u2_mux, "PLL_MUXOUT"), (u2_clk, "PLL_CLK"), (u2_dat, "PLL_DATA"), (u2_le, "PLL_LE")):
    netlabel(p[0], p[1], n, DG)


a("</g>")
# ---------------- Baseband -----------------
def channel(y, inp, ch, out_name):
    # AC cap
    line([inp, (608, y)], BB, 1.6)
    # split to two filters
    line([(608, y), (620, y)], BB, 1.6); dot(620, y, BB)
    line([(620, y), (620, y - 26), (636, y - 26)], BB, 1.4)
    line([(620, y), (620, y + 26), (636, y + 26)], BB, 1.4)
    box(636, y - 46, 92, 38, f"HPF_{ch}1", ["33 kHz · 2nd ord."], BB)
    box(636, y + 8, 92, 38, f"HPF_{ch}2", ["20 Hz · 1st ord."], BB)
    # switch U7
    sx = 760
    line([(728, y - 26), (sx, y - 26)], BB, 1.4); line([(728, y + 26), (sx, y + 26)], BB, 1.4)
    dot(sx, y - 26, BB); dot(sx, y + 26, BB); dot(sx + 30, y, BB)
    line([(sx + 30, y), (sx + 2, y - 24)], BB, 1.8)
    t(sx + 15, y - 36, f"U7{'A' if ch == 'I' else 'B'}", 10, "middle", weight="bold")
    t(sx + 22, y + 48, "TS5A23157", 9, "start", MUTE)
    line([(sx + 15, y + 30), (sx + 15, y + 52)], DG, 1.2, dash="3 3")
    # op-amps
    line([(sx + 30, y), (820, y)], BB, 1.6)
    opamp(820, y, f"U4{'A' if ch == 'I' else 'B'}", "+17 dB")
    line([(864, y), (900, y)], BB, 1.6)
    opamp(900, y, f"U5{'A' if ch == 'I' else 'B'}", "+17 dB · LPF 900 kHz")
    line([(944, y), (1058, y)], BB, 1.8, arrow=True)
    t(1000, y - 6, out_name, 10, "middle", BB, "bold")
    return sx + 15, y + 52
note(602, 80, "beat 33–800 kHz (FMCW) · Doppler ±25 kHz (CW)", BB)
swI = channel(160, p_ifi, "I", "ADC_I")
swQ = channel(300, p_ifq, "Q", "ADC_Q")
line([swI, (swI[0], 230)], DG, 1.2, dash="3 3")
line([swQ, (swQ[0], swQ[1] + 18)], DG, 1.2, dash="3 3")
netlabel(swQ[0], swQ[1] + 22, "MODE_SEL", DG)
t(940, 455, "U4, U5: ADA4807-2 · 34 dB total", 10, "middle", MUTE)

# ---------------- MCU -----------------
ic(1075, 100, 170, 290, "U3", "STM32F723", "Cortex-M7 216 MHz|on-chip USB-HS PHY", 258)
m_i = pin(1075, 160, "l", "PA0 · ADC1_IN0", BB)
m_q = pin(1075, 300, "l", "PA1 · ADC2_IN1", BB)
m_dp = pin(1245, 200, "r", "USB_HS_DP", DG)
m_dm = pin(1245, 225, "r", "USB_HS_DM", DG)
m_hse = pin(1245, 330, "r", "OSC_IN", INK)
labels = [("PA5 · SPI1_SCK", "PLL_CLK"), ("PA7 · SPI1_MOSI", "PLL_DATA"), ("PA4 · GPIO", "PLL_LE"),
          ("PB2 · GPIO", "PLL_MUXOUT"), ("PB0 · GPIO", "TX_ON"), ("PB1 · GPIO", "MODE_SEL")]
for i, (pn, nn) in enumerate(labels):
    y = 345 - 0 * i
for i, (pn, nn) in enumerate(labels):
    x = 1088 + i * 27
    p = pin(x, 390, "b", pn.split(" · ")[1], DG)
for i, (pn, nn) in enumerate(labels):
    x = 1088 + i * 27
    a(f'<text x="{x+4}" y="{422}" font-size="9" fill="{DG}" font-weight="bold" transform="rotate(90 {x+4} 422)">{nn}</text>')
    line([(x, 408), (x, 418)], DG, 1.2)
for x, n, r in ((1190, "VDD", "+3V3_D"), (1230, "VDDA", "+3V3_A")):
    px, py = pin(x, 100, "t", n); pwr(px, py, r)
# J1 USB-C
box(1290, 180, 66, 70, "J1", ["USB-C", "2.0 HS"], DG)
line([m_dp, (1290, 200)], DG, 1.6); line([m_dm, (1290, 225)], DG, 1.6)
note(1263, 270, "90 Ω diff.", DG)
t(1323, 285, "→ host PC", 10.5, "middle", DG, "bold")
t(1323, 299, "Python DSP", 9.5, "middle", MUTE)
note(1263, 165, "51 Mbit/s peak", DG)
box(1285, 312, 70, 36, "Y2", ["25 MHz HSE"])
line([m_hse, (1285, 330)], INK, 1.4)
note(1080, 182, "2 MS/s · 12 bit", BB)
note(1080, 195, "simultaneous I/Q", BB)

a('<g transform="translate(0,60)">')
# ---------------- Power -----------------
box(615, 500, 80, 44, "J1 VBUS", ["+5 V USB"], PW)
box(720, 507, 46, 30, "FB1", [])
box(800, 495, 110, 54, "U6", ["TLV75733P", "LDO 3.3 V · 1 A"], PW)
line([(695, 522), (720, 522)], PW); line([(766, 522), (800, 522)], PW); line([(910, 522), (945, 522)], PW, 2)
dot(945, 522); t(950, 512, "+3V3", 10, weight="bold")
for i, (fb, rail, load) in enumerate((("FB2", "+3V3_RF", "U1, U2, Y1 · ≈ 100 mA"),
                                      ("FB3", "+3V3_A", "U4, U5, U7, VDDA · ≈ 15 mA"),
                                      ("FB4", "+3V3_D", "U3, Y2 · ≈ 150 mA"))):
    y = 490 + 48 * i
    line([(945, 522), (945, y + 15), (1000, y + 15)], PW)
    box(1000, y, 46, 30, fb, [])
    line([(1046, y + 15), (1090, y + 15)], PW)
    netlabel(1090, y + 15, rail, PW)
    note(1180, y + 19, load)
note(615, 630, "≈ 1.3 W from USB (&lt; 2.5 W budget) · decoupling and LC filters per rail omitted for clarity")
pwr(655, 544, "", up=False)

a("</g>")
# ---------------- legend -----------------
a('<g transform="translate(0,42)">')
a(f'<rect x="40" y="680" width="560" height="125" rx="6" fill="#ffffff" stroke="#c2c2c2"/>')
t(52, 700, "Legend", 11, weight="bold")
for i, (c, s) in enumerate(((RF, "RF / LO (24 GHz, 1.5 GHz)"), (BB, "analog baseband (IF)"), (DG, "digital control / USB"), (PW, "power / bias"))):
    line([(56, 718 + 18 * i), (96, 718 + 18 * i)], c, 2.2); t(104, 722 + 18 * i, s, 10.5)
netlabel(320, 718, "NET", DG); t(372, 722, "net label: same name = same net", 10.5)
pwr(330, 760, "+3V3_RF"); t(372, 760, "power rail", 10.5)
t(320, 778, "Pin names from the manufacturers' datasheets;", 10, fill=MUTE)
t(320, 791, "pin numbers and passives assigned in KiCad (Phase 1).", 10, fill=MUTE)
t(52, 795, "Values trace to docs/requirements_flowdown.md (D-x).", 10, fill=MUTE)

a("</g>")
# ---------------- title block -----------------
tx, ty = 1000, 722
a(f'<rect x="{tx}" y="{ty}" width="370" height="125" fill="#ffffff" stroke="{INK}" stroke-width="1.5"/>')
for yy in (ty + 46, ty + 76, ty + 100):
    line([(tx, yy), (tx + 370, yy)], INK, 0.8)
line([(tx + 185, ty + 76), (tx + 185, ty + 125)], INK, 0.8)
t(tx + 12, ty + 22, "µDoppler-Radar", 17, weight="bold")
t(tx + 12, ty + 40, "24 GHz FMCW / CW drone radar", 11, fill=MUTE)
t(tx + 12, ty + 67, "System-level schematic", 13, weight="bold")
t(tx + 12, ty + 93, "Sheet 1 / 1 · Rev A", 10.5)
t(tx + 197, ty + 93, "2026-11-25", 10.5)
t(tx + 12, ty + 117, "G. Giordano", 10.5)
t(tx + 197, ty + 117, "not to scale · block level", 10.5, fill=MUTE)
a('</svg>')
open(sys.argv[1], "w").write("\n".join(o))
