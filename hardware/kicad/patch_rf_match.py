# -*- coding: utf-8 -*-
"""Put the U1 RF launch matching (rf_match.py) into an existing, hand-routed board file
without regenerating it: only the RF_TX / RF_RX copper between U1 and the array ports, the
via fence beside it, the MN1/MN2 footprints and the DRC rule are touched.

    python hardware/kicad/patch_rf_match.py [board.kicad_pcb]     # default: the project board

Steps: remove the old F.Cu RF_TX / RF_RX segments on the chip axis between U1 and the
array port pads; add footprints MN1 (TX) / MN2 (RX) and the 0.315 mm GCPW to the ports;
add the missing fence vias (pairs at +-0.9 mm, pitch 0.8 mm), each only if it keeps 0.2 mm
to copper of other nets on every layer and stays out of the antenna keep-outs; append the
"RF match gap to GND" rule to the .kicad_dru. Running it twice changes nothing.
Zones are not refilled here: refill in KiCad (B) or with kicad-cli drc --refill-zones.
"""
import math
import re
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rf_match  # noqa: E402
import sexpr  # noqa: E402


CLEAR = 0.2                      # via to other-net copper
VIA = (0.5, 0.25)


def seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def block_end(s, i):
    """Index just past the s-expression that opens at s[i] == '('."""
    depth, q = 0, False
    while True:
        c = s[i]
        if q:
            if c == '\\':
                i += 1
            elif c == '"':
                q = False
        elif c == '"':
            q = True
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1


def netname(e, table):
    """Net of an item: (net "NAME") in KiCad >= 10, (net N "NAME") / (net N) before."""
    n = sexpr.first(e, 'net')
    if not n or len(n) < 2:
        return ''
    if len(n) > 2:
        return str(n[2])
    return str(n[1]) if isinstance(n[1], sexpr.Q) else table.get(str(n[1]), str(n[1]))


def xy(e, key):
    a = sexpr.first(e, key)
    return float(a[1]), float(a[2])


def fp_pos(fp):
    at = sexpr.first(fp, 'at')
    if at:
        return float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0
    tr = sexpr.first(fp, 'transform')
    t, r = sexpr.first(tr, 'translate'), sexpr.first(tr, 'rotate')
    return float(t[1]), float(t[2]), float(r[1]) if r else 0.0


def main(path):
    pcb = Path(path)
    s = pcb.read_text()
    if 'RF_MATCH_TX' in s:
        print('already patched:', pcb)
        return
    B = sexpr.parse(s)
    table = {str(n[1]): str(n[2]) for n in sexpr.find(B, 'net') if len(n) > 2}
    named = not table                               # KiCad >= 10: nets by name only
    transform = '(transform' in s
    fps = sexpr.find(B, 'footprint')
    u1 = [f for f in fps if str(f[1]).endswith('BGT24LTR11N16_TSNP-16-9')][0]
    cx, cy, _ = fp_pos(u1)
    chip = (cx, cy)
    if named:
        ids = {1: 'GND', 3: 'RF_RX', 4: 'RF_TX'}    # placeholders, replaced by the names
    else:
        ids = {int(k): v for k, v in table.items() if v in ('GND', 'RF_RX', 'RF_TX')}
    nid = {v: k for k, v in ids.items()}

    def fix(txt):
        """rf_match text -> this file's syntax (named nets, footprint transform)."""
        if named:
            for i, n in ids.items():
                txt = txt.replace('(net %d "%s")' % (i, n), '(net "%s")' % n)
                txt = txt.replace('(net %d)' % i, '(net "%s")' % n)
        if transform:
            txt = re.sub(r'^\t\t\(at ([\d.\-]+) ([\d.\-]+)\)\n',
                         r'\t\t(transform (translate \1 \2) (rotate 0) (scale 1 1))\n', txt,
                         flags=re.M)
        return txt

    # copper already on the board
    segs, vias, pads, keepouts, drop = [], [], [], [], []
    for e in sexpr.find(B, 'segment'):
        a, b = xy(e, 'start'), xy(e, 'end')
        n, lay = netname(e, table), str(sexpr.first(e, 'layer')[1])
        uid = str(sexpr.first(e, 'uuid')[1])
        if lay == 'F.Cu' and n in ('RF_TX', 'RF_RX') and abs(a[1] - cy) < 1e-3 \
                and abs(b[1] - cy) < 1e-3:
            drop.append(uid)
            continue
        segs.append((a, b, float(sexpr.first(e, 'width')[1]), n))
    for e in sexpr.find(B, 'via'):
        vias.append((xy(e, 'at'), float(sexpr.first(e, 'size')[1]), netname(e, table)))
    for f in fps:
        fx, fy, rot = fp_pos(f)
        c, sn = math.cos(math.radians(-rot)), math.sin(math.radians(-rot))
        for p in sexpr.find(f, 'pad'):
            px, py = xy(p, 'at')
            w, h = map(float, sexpr.first(p, 'size')[1:3])
            X, Y = fx + px * c - py * sn, fy + px * sn + py * c
            if rot % 90:
                hw = hh = math.hypot(w, h) / 2
            else:
                hw, hh = (h / 2, w / 2) if rot % 180 else (w / 2, h / 2)
            pads.append((X - hw, Y - hh, X + hw, Y + hh, netname(p, table)))
    for z in sexpr.find(B, 'zone'):
        nm = sexpr.first(z, 'name')
        if nm and str(nm[1]).startswith('KEEPOUT_ANT'):
            pts = [(float(q[1]), float(q[2])) for q in
                   sexpr.find(sexpr.first(sexpr.first(z, 'polygon'), 'pts'), 'xy')]
            keepouts.append((min(p[0] for p in pts), min(p[1] for p in pts),
                             max(p[0] for p in pts), max(p[1] for p in pts)))

    # new RF copper
    add = fix(rf_match.footprint('RX', chip, nid['RF_RX'], 'RF_RX') +
              rf_match.footprint('TX', chip, nid['RF_TX'], 'RF_TX'))
    seg_txt = ''
    for port, net in (('RX', 'RF_RX'), ('TX', 'RF_TX')):
        t, (x0, x1) = rf_match.gcpw_segment(port, chip, nid[net])
        seg_txt += fix(t)
        segs.append(((x0, cy), (x1, cy), rf_match.W_GCPW, net))
        sgn = 1 if port == 'TX' else -1
        x_e = cx + sgn * (rf_match.ROW + rf_match.PAD / 2)
        L = rf_match.match_length(port)
        hw = max(max(w0, w1) for w0, w1, _ in rf_match.SECTIONS[port]) / 2
        pads.append((min(x_e, x_e + sgn * L), cy - hw, max(x_e, x_e + sgn * L), cy + hw, net))

    r_via = VIA[0] / 2
    added, skipped = [], []
    for port in ('RX', 'TX'):
        for p in rf_match.fence_points(port, chip):
            if any(math.hypot(p[0] - v[0][0], p[1] - v[0][1]) < 0.05 and v[2] == 'GND'
                   for v in vias):
                continue                                         # already there
            why = None
            for a, b, w, n in segs:
                if n != 'GND' and seg_dist(p, a, b) < r_via + w / 2 + CLEAR:
                    why = 'track %s' % n
            for (x, y), d, n in vias:
                if n != 'GND' and math.hypot(p[0] - x, p[1] - y) < r_via + d / 2 + CLEAR:
                    why = 'via %s' % n
            for x0, y0, x1, y1, n in pads:
                if n != 'GND':
                    dx, dy = max(x0 - p[0], 0, p[0] - x1), max(y0 - p[1], 0, p[1] - y1)
                    if math.hypot(dx, dy) < r_via + CLEAR:
                        why = 'pad %s' % (n or 'no net')
            for x0, y0, x1, y1 in keepouts:
                if x0 - r_via < p[0] < x1 + r_via and y0 - r_via < p[1] < y1 + r_via:
                    why = 'antenna keep-out'
            if why:
                skipped.append((p, why))
                continue
            added.append(p)
            vias.append((p, VIA[0], 'GND'))
    via_txt = fix(''.join('\t(via (at %.4f %.4f) (size %g) (drill %g) (layers "F.Cu" "B.Cu") '
                          '(net %d) (uuid "%s"))\n' % (x, y, VIA[0], VIA[1], nid['GND'],
                                                       uuid.uuid4()) for x, y in added))

    # text surgery: drop the old segments, footprints after U1, copper before the zones
    for uid in drop:
        k_ = s.index(uid)
        a = s.rindex('\n\t(segment', 0, k_) + 1
        b = block_end(s, a + 1)
        if s[b:b + 1] == '\n':
            b += 1
        s = s[:a] + s[b:]
    i = s.index('(footprint "udoppler:BGT24LTR11N16_TSNP-16-9"')
    j = s.index('\n', block_end(s, i)) + 1
    s = s[:j] + add + s[j:]
    z = re.search(r'^\t\(zone\s', s, re.M).start()
    s = s[:z] + seg_txt + via_txt + s[z:]
    sexpr.parse(s)                                   # still one valid s-expression
    pcb.write_text(s)

    dru = pcb.with_suffix('.kicad_dru')
    if dru.exists() and 'RF match gap to GND' not in dru.read_text():
        dru.write_text(dru.read_text() + rf_match.DRC_RULE)
    lib = pcb.parent / 'udoppler.pretty'
    if lib.is_dir():
        for port in ('TX', 'RX'):
            (lib / ('RF_MATCH_%s.kicad_mod' % port)).write_text(rf_match.library_footprint(port))
    print('patched %s: removed %d RF segments, added MN1/MN2 + 2 GCPW segments, %d fence vias'
          % (pcb.name, len(drop), len(added)))
    for p, why in skipped:
        print('  fence via skipped at (%.2f, %.2f): %s' % (p[0], p[1], why))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else HERE / 'udoppler-radar.kicad_pcb')
