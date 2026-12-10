# -*- coding: utf-8 -*-
"""Mitred (chamfered) microstrip bends for the feed layouts.

A square 90° microstrip bend has excess capacitance at the outer corner. The
standard fix is to cut that corner. The optimum fraction is the Douville &
James (1978) fit, valid for W/h >= 0.25 and eps_r <= 25:

    M = 0.52 + 0.65 · exp(−1.35 · W/h)      (M = x/d, d = W·√2 = corner diagonal)

x is the distance from the outer corner to the chamfer along the diagonal. Each
leg of the cut triangle is therefore c = x·√2 = 2·M·W.

Two cases are handled:
  * bends inside one polyline section: the outer corner is replaced by a
    chamfer;
  * a section ending where another starts at 90° (for example a 50 Ω line
    turning into the 94 Ω patch transformer): the outer corner of the incoming
    section's end is cut. Its legs are limited by both widths, so the
    connection to the narrower line keeps its full width.
T-junctions (three or more section ends at one point) are left square.
"""
import numpy as np


def douville_m(w, h):
    return 0.52 + 0.65 * np.exp(-1.35 * w / h)


def _unit(v):
    return v / np.linalg.norm(v)


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def joint_chamfers(sections, h, tol=1e-6):
    """{section name: {'start'|'end': (side, c)}} for two-section 90° bends.
    side = +1 → cut the left edge corner (looking along the section), −1 → right."""
    ends = []
    for s in sections:
        p = np.asarray(s.pts, float)
        if len(p) < 2 or s.length < 1e-9:
            continue
        ends.append((s, 'start', p[0], _unit(p[1] - p[0])))        # direction INTO the section
        ends.append((s, 'end', p[-1], _unit(p[-1] - p[-2])))       # direction OUT of the section
    out = {}
    for i, (sa, ea, pa, ua) in enumerate(ends):
        if ea != 'end':
            continue
        same = [e for e in ends if e[0] is not sa and np.linalg.norm(e[2] - pa) < tol]
        if len(same) != 1:
            continue                                                 # T-node or free end
        sb, eb, _, ub = same[0]
        u_out = ub if eb == 'start' else -ub                        # direction B leaves the joint
        if abs(np.dot(ua, u_out)) > 1e-3:
            continue                                                 # straight continuation
        if sa.width < sb.width - 1e-9:
            continue                                                 # cut only the wider one
        turn = _cross(ua, u_out)                                     # >0: left turn
        side = -1 if turn > 0 else +1                                # outer side
        c = min(2 * douville_m(sa.width, h) * sa.width, 0.5 * (sa.width + sb.width) - 1e-3,
                0.9 * sa.length)
        out.setdefault(sa.name, {})['end'] = (side, c)
    return out


def manhattan_polygon(section, h, ext_start=0.0, ext_end=0.0, end_cuts=None):
    """Outline (x, y) of an axis-aligned polyline section, with every internal 90°
    bend mitred and optional end-corner cuts ``end_cuts = {'start'|'end': (side, c)}``."""
    p = np.asarray(section.pts, float).copy()
    w = section.width
    m = douville_m(w, h)
    keep = [0] + [i for i in range(1, len(p)) if np.linalg.norm(p[i] - p[i - 1]) > 1e-9]
    p = p[keep]
    u = [_unit(p[i + 1] - p[i]) for i in range(len(p) - 1)]
    nrm = [np.array([-v[1], v[0]]) for v in u]
    seg_len = [np.linalg.norm(p[i + 1] - p[i]) for i in range(len(p) - 1)]
    p[0] = p[0] - u[0] * ext_start
    p[-1] = p[-1] + u[-1] * ext_end
    left, right = [p[0] + nrm[0] * w / 2], [p[0] - nrm[0] * w / 2]
    for k in range(1, len(p) - 1):
        a, b = u[k - 1], u[k]
        corner_l = p[k] + (nrm[k - 1] + nrm[k]) * w / 2
        corner_r = p[k] - (nrm[k - 1] + nrm[k]) * w / 2
        if abs(np.dot(a, b)) > 1e-3:            # not a 90° bend: plain join
            left.append(corner_l)
            right.append(corner_r)
            continue
        c = min(2 * m * w, 0.9 * seg_len[k - 1], 0.9 * seg_len[k])
        if _cross(a, b) > 0:                    # left turn → outer corner on the right
            left.append(corner_l)
            right += [corner_r - a * c, corner_r + b * c]
        else:
            right.append(corner_r)
            left += [corner_l - a * c, corner_l + b * c]
    left.append(p[-1] + nrm[-1] * w / 2)
    right.append(p[-1] - nrm[-1] * w / 2)
    cuts = end_cuts or {}
    if 'end' in cuts:
        side, c = cuts['end']
        lst = left if side > 0 else right
        q = lst.pop()                           # outer end corner
        lst += [q - u[-1] * c, q - (nrm[-1] if side > 0 else -nrm[-1]) * c]
    if 'start' in cuts:
        side, c = cuts['start']
        lst = left if side > 0 else right
        q = lst.pop(0)
        lst[0:0] = [q - (nrm[0] if side > 0 else -nrm[0]) * c, q + u[0] * c]
    outline = np.vstack([left, right[::-1]])
    return outline[:, 0], outline[:, 1]


def needs_polygon(section, end_cuts=None):
    """True if the section has an internal bend or an end cut (else a box is enough)."""
    return len(section.pts) > 2 or bool(end_cuts)


def fillet_path(pts, r, n_arc=12):
    """Replace every corner of a polyline by a circular arc of radius r (tangent
    to both legs; r may be a list with one radius per corner). Returns a list of
    ('line'|'arc', points) pieces in order.
    Curved bends of constant width have a much smaller discontinuity than square
    corners; r ≳ 1.5 W is already close to a smooth line."""
    p = [np.asarray(q, float) for q in pts]
    radii = list(np.broadcast_to(np.asarray(r, float), (max(len(p) - 2, 0),)))
    pieces, cur = [], p[0]
    for k in range(1, len(p) - 1):
        r = radii[k - 1]
        a, b = _unit(p[k] - p[k - 1]), _unit(p[k + 1] - p[k])
        cos_t = np.clip(np.dot(a, b), -1, 1)
        theta = np.arccos(cos_t)                     # turning angle
        if theta < 1e-6:
            continue
        t = r * np.tan(theta / 2)                    # tangent length from the corner
        t = min(t, 0.95 * np.linalg.norm(p[k] - cur), 0.95 * np.linalg.norm(p[k + 1] - p[k]))
        rr = t / np.tan(theta / 2)
        s0, s1 = p[k] - a * t, p[k] + b * t
        if np.linalg.norm(s0 - cur) > 1e-9:
            pieces.append(('line', np.array([cur, s0])))
        sgn = np.sign(_cross(a, b))
        nrm = np.array([-a[1], a[0]]) * sgn          # towards the arc centre
        c = s0 + nrm * rr
        a0 = np.arctan2(*(s0 - c)[::-1])
        a1 = np.arctan2(*(s1 - c)[::-1])
        d = (a1 - a0 + np.pi) % (2 * np.pi) - np.pi
        ang = a0 + np.linspace(0, d, n_arc + 1)
        pieces.append(('arc', np.c_[c[0] + rr * np.cos(ang), c[1] + rr * np.sin(ang)]))
        cur = s1
    if np.linalg.norm(p[-1] - cur) > 1e-9:
        pieces.append(('line', np.array([cur, p[-1]])))
    return pieces


def fillet_polyline(pts, r, n_arc=12):
    """fillet_path joined into one centre-line polyline (arcs as short chords)."""
    out = []
    for _, q in fillet_path(pts, r, n_arc):
        out += list(q if not out else q[1:])
    return np.array(out)
