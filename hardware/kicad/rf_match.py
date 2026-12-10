# -*- coding: utf-8 -*-
"""RF launch of U1 (BGT24LTR11) on the 0.168 mm RO4350B layer: matching sections, GCPW and
via fence, as simulated in antenna/openems/patchsim/chip_launch.py (board_tx / board_rx).

Shared by generate_kicad.py and by patch_rf_match.py, which edits a hand-routed board in
place. All functions work in KiCad coordinates (mm, y down) and return s-expression text.

Per side, from the chip pad edge outwards (sim frame: pad centre at 0, pad edge at 0.125):

    taper + section 1 + section 2   one custom-shape pad (footprint MN1 = TX, MN2 = RX),
                                    exact outline incl. the taper and square steps
    50 ohm GCPW 0.315 mm            track, to the array port pad (5.02 mm from the pad edge)
    GND pour gap                    0.35 mm beside the matching pad (custom DRC rule on MN*),
                                    0.185 mm along the GCPW (RF50 net class)
    via fence                       pairs at +-0.9 mm, pitch 0.8 mm, from 2.7 mm off the chip
                                    centre to ~0.25 mm before the end of the pour
"""
import uuid

# antenna/openems/patchsim/chip_launch.py BOARD_SECTIONS: (w_start, w_end, length), pad side first
SECTIONS = {
    'TX': [(0.25, 0.222, 0.182), (0.222, 0.222, 1.601), (0.462, 0.462, 1.860)],
    'RX': [(0.25, 0.198, 0.289), (0.198, 0.198, 1.090), (0.483, 0.483, 2.343)],
}
PAD = 0.25                 # chip RF pad (0.25 x 0.25), centre 1.05 mm from the chip centre
ROW = 1.05
PAD_TO_PORT = 5.02         # chip pad edge -> array port pad edge (board)
W_GCPW = 0.315
GAP_MATCH, GAP_GCPW = 0.35, 0.185
FENCE_DY, FENCE_PITCH, FENCE_START = 0.9, 0.8, 2.7
POUR_OVERLAP = 0.5         # sim: the GND pour runs this far past the end of the GCPW
OVERLAP = 0.06             # matching copper starts this far inside the chip pad (connection)


def _uid():
    return str(uuid.uuid4())


def match_length(port):
    return sum(L for _, _, L in SECTIONS[port])


def outline(port):
    """Polygon of the matching copper in the local frame: x from the chip pad edge
    outwards, y across. Starts OVERLAP inside the chip pad with the pad width."""
    top = [(-OVERLAP, PAD / 2)]
    x = 0.0
    for w0, w1, L in SECTIONS[port]:
        top += [(x, w0 / 2), (x + L, w1 / 2)]
        x += L
    out = []
    for p in top:                          # drop repeated points (same x and y)
        if not out or abs(out[-1][0] - p[0]) > 1e-9 or abs(out[-1][1] - p[1]) > 1e-9:
            out.append(p)
    return out + [(px, -py) for px, py in reversed(out)]


def footprint(port, chip_c, net_id, net_name, library=False):
    """Board-only footprint with one custom pad holding the matching copper; origin at the
    chip pad outer edge. TX runs to +x (east) from pin 11, RX to -x (west) from pin 3.
    library=True: the .kicad_mod text for udoppler.pretty (no position, uuid or net)."""
    sgn = 1 if port == 'TX' else -1
    cx, cy = chip_c
    x_edge = cx + sgn * (ROW + PAD / 2)              # chip pad outer edge
    ref = 'MN1' if port == 'TX' else 'MN2'
    pts = ' '.join('(xy %.4f %.4f)' % (sgn * px, py) for px, py in outline(port))
    L = match_length(port)
    t = '\t' if library else '\t\t'
    head = ('(footprint "RF_MATCH_%s"\n' % port if library else
            '\t(footprint "udoppler:RF_MATCH_%s"\n\t\t(layer "F.Cu")\n\t\t(uuid "%s")\n'
            '\t\t(at %.4f %.4f)\n' % (port, _uid(), x_edge, cy))
    if library:
        head += '\t(layer "F.Cu")\n'
    net = '' if library else ' (net %d "%s")' % (net_id, net_name)
    pad_uid = '' if library else ' (uuid "%s")' % _uid()
    return (
        head +
        t + '(descr "BGT24LTR11 %s launch on 0.168 mm RO4350B: taper + two sections, %.3f mm, '
        'openEMS board_%s (antenna/openems/chip_launch_24ghz.py). Keep 0.35 mm to GND.")\n'
        % (port, L, port.lower()) +
        t + '(property "Reference" "%s" (at %.3f -0.6 0) (layer "F.Fab") '
        '(effects (font (size 0.4 0.4) (thickness 0.06))))\n' % (ref, sgn * L / 2) +
        t + '(property "Value" "RF match %s" (at %.3f 0.6 0) (layer "F.Fab") '
        '(effects (font (size 0.4 0.4) (thickness 0.06))))\n' % (port, sgn * L / 2) +
        t + '(attr smd board_only exclude_from_pos_files exclude_from_bom)\n' +
        t + '(pad "1" smd custom (at 0 0) (size 0.2 0.2) (layers "F.Cu")%s '
        '(options (clearance outline) (anchor rect)) '
        '(primitives (gr_poly (pts %s) (width 0) (fill yes)))%s)\n' % (net, pts, pad_uid) +
        t + '(embedded_fonts no)\n' + ('' if library else '\t') + ')\n')


def library_footprint(port):
    return footprint(port, (0.0, 0.0), 0, '', library=True)


def gcpw_segment(port, chip_c, net_id):
    """0.315 mm GCPW from the end of the matching to the array port pad edge."""
    sgn = 1 if port == 'TX' else -1
    cx, cy = chip_c
    x0 = cx + sgn * (ROW + PAD / 2 + match_length(port))
    x1 = cx + sgn * (ROW + PAD / 2 + PAD_TO_PORT)
    return ('\t(segment (start %.4f %.4f) (end %.4f %.4f) (width %g) (layer "F.Cu") (net %d) '
            '(uuid "%s"))\n' % (x0, cy, x1, cy, W_GCPW, net_id, _uid())), (x0, x1)


def fence_points(port, chip_c):
    """Candidate via-fence positions on one side (both rows)."""
    sgn = 1 if port == 'TX' else -1
    cx, cy = chip_c
    stop = ROW + PAD / 2 + PAD_TO_PORT + POUR_OVERLAP - 0.25    # from the chip centre
    pts, d = [], FENCE_START
    while d <= stop + 1e-9:
        pts += [(cx + sgn * d, cy - FENCE_DY), (cx + sgn * d, cy + FENCE_DY)]
        d += FENCE_PITCH
    return pts


DRC_RULE = '''
# RF launch matching (footprints MN1/MN2, openEMS board_tx/board_rx): 0.35 mm to the GND
# pour and vias, as simulated. The U1 GND pins and their short fan-out keep the RF50 gap.
(rule "RF match gap to GND"
    (layer "F.Cu")
    (condition "A.memberOfFootprint('MN*') && B.NetName == 'GND' && (B.Type == 'Zone' || B.Type == 'Via')")
    (constraint clearance (min 0.35mm)))
'''

