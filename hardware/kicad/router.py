# -*- coding: utf-8 -*-
"""Small two-layer grid router for the radar board generator.

It routes, on F.Cu and B.Cu with through vias, the nets that the hand-placed copper of
generate_kicad.py leaves open. It is DRC-aware by construction: a track centre may only
use cells whose distance to copper of another net is at least clearance + width / 2
(plus a discretisation margin), a via only cells that keep clearance + via radius on both
layers. Copper is rasterised on a 0.05 mm grid; distances come from a Euclidean distance
transform, so every check is exact to about one cell.

Algorithm per net: label the connected copper of the net (tracks, pads, vias), then
repeatedly join the smallest island to the rest with a multi-source Dijkstra over
(layer, y, x), 8-connected, with a via cost. Paths are reduced to straight and 45 degree
segments.
"""
import heapq
import math

import numpy as np
from scipy import ndimage

RES = 0.05            # grid pitch (mm)
MARGIN = 0.03         # extra air for the discretisation
SQ2 = math.sqrt(2.0)


class Router:
    def __init__(self, W, H, allowed, clearance=0.15, via=(0.5, 0.25)):
        """allowed: list of (x0, y0, x1, y1, layers) rectangles where routing may happen."""
        self.W, self.H, self.clr = W, H, clearance
        self.fail_info = {}
        self.fail_islands = {}
        self.via_d, self.via_drill = via
        self.nx, self.ny = int(round(W / RES)) + 1, int(round(H / RES)) + 1
        self.cu = np.zeros((2, self.ny, self.nx), np.int32)   # 0 free, >0 net, -1 obstacle
        self.pads = np.zeros((2, self.ny, self.nx), bool)     # any SMD/TH pad copper
        self.allow = np.zeros((2, self.ny, self.nx), bool)
        for x0, y0, x1, y1, layers in allowed:
            for L in layers:
                self.allow[L, self._iy(y0):self._iy(y1) + 1, self._ix(x0):self._ix(x1) + 1] = True
        self.yy, self.xx = np.mgrid[0:self.ny, 0:self.nx]
        self.out_tracks, self.out_vias = [], []
        self.padinfo = []
        self.trackgeo = []
        self.fixed_vias = []

    # ---------------------------------------------------------------- raster helpers
    def _ix(self, x):
        return int(round(x / RES))

    def _iy(self, y):
        return int(round(y / RES))

    def _win(self, x0, y0, x1, y1):
        i0, i1 = max(self._iy(y0) - 1, 0), min(self._iy(y1) + 2, self.ny)
        j0, j1 = max(self._ix(x0) - 1, 0), min(self._ix(x1) + 2, self.nx)
        return i0, i1, j0, j1

    def _stamp(self, L, mask_fn, bbox, value, pad=False):
        i0, i1, j0, j1 = self._win(*bbox)
        if i0 >= i1 or j0 >= j1:
            return
        X = self.xx[i0:i1, j0:j1] * RES
        Y = self.yy[i0:i1, j0:j1] * RES
        m = mask_fn(X, Y)
        sub = self.cu[L, i0:i1, j0:j1]
        # never overwrite a net with "obstacle"; a later net simply claims free cells
        sub[m & ((sub == 0) | (value != -1))] = value
        if pad:
            self.pads[L, i0:i1, j0:j1] |= m

    def add_rect(self, x, y, w, h, layers, net, pad=False):
        if pad and net > 0:
            self.padinfo.append((x, y, w, h, tuple(layers), net))
        for L in layers:
            self._stamp(L, lambda X, Y: (abs(X - x) <= w / 2 + 1e-9) & (abs(Y - y) <= h / 2 + 1e-9),
                        (x - w / 2, y - h / 2, x + w / 2, y + h / 2), net, pad)

    def add_circle(self, x, y, d, layers, net, pad=False):
        r = d / 2
        if pad and net > 0:
            self.padinfo.append((x, y, d, d, tuple(layers), net))
        for L in layers:
            self._stamp(L, lambda X, Y: (X - x) ** 2 + (Y - y) ** 2 <= r * r + 1e-9,
                        (x - r, y - r, x + r, y + r), net, pad)

    def add_track(self, p0, p1, w, L, net):
        if net > 0:
            self.trackgeo.append((p0, p1, w, L, net))
        (ax, ay), (bx, by) = p0, p1
        r = w / 2
        L2 = (bx - ax) ** 2 + (by - ay) ** 2

        def m(X, Y):
            if L2 == 0:
                return (X - ax) ** 2 + (Y - ay) ** 2 <= r * r
            t = np.clip(((X - ax) * (bx - ax) + (Y - ay) * (by - ay)) / L2, 0, 1)
            return (X - ax - t * (bx - ax)) ** 2 + (Y - ay - t * (by - ay)) ** 2 <= r * r + 1e-9
        self._stamp(L, m, (min(ax, bx) - r, min(ay, by) - r, max(ax, bx) + r, max(ay, by) + r), net)

    def add_edge(self, keep=0.3):
        k = int(math.ceil(keep / RES))
        for L in (0, 1):
            self.cu[L, :k, :] = -1
            self.cu[L, -k:, :] = -1
            self.cu[L, :, :k] = -1
            self.cu[L, :, -k:] = -1

    # ---------------------------------------------------------------- rip-up and reroute
    def freeze(self):
        """Everything placed so far (pads, hand-made copper, escapes) becomes fixed."""
        self.cu_fixed = self.cu.copy()
        self.thru_fixed = self.thru.copy()
        self.n_fixed = (len(self.out_tracks), len(self.out_vias))
        self.n_fixed_geo = len(self.trackgeo)

    def nets_near(self, x, y, r):
        """Nets with routed (not fixed) copper within r of (x, y)."""
        i0, i1, j0, j1 = self._win(x - r, y - r, x + r, y + r)
        cu = self.cu[:, i0:i1, j0:j1]
        routed = (cu != self.cu_fixed[:, i0:i1, j0:j1]) & (cu > 0)
        return set(np.unique(cu[routed]).tolist())

    def rip(self, nets):
        """Remove the routed copper of `nets`; fixed copper stays."""
        nets = set(nets)
        nt, nv = self.n_fixed
        self.out_tracks = self.out_tracks[:nt] + [t for t in self.out_tracks[nt:]
                                                  if t[4] not in nets]
        self.out_vias = self.out_vias[:nv] + [v for v in self.out_vias[nv:] if v[2] not in nets]
        nfix = self.n_fixed_geo
        self.trackgeo = self.trackgeo[:nfix] + [t for t in self.trackgeo[nfix:] if t[4] not in nets]
        m = np.isin(self.cu, list(nets)) & (self.cu != self.cu_fixed)
        self.cu[m] = self.cu_fixed[m]
        self.thru = self.thru_fixed.copy()
        for x, y, net in self.out_vias[nv:]:
            self.thru[self._iy(y), self._ix(x)] = True

    # ---------------------------------------------------------------- routing
    def _free_maps(self, net, w, box):
        """Track-centre free map (2 layers) and via map inside window box."""
        i0, i1, j0, j1 = box
        cu = self.cu[:, i0:i1, j0:j1]
        foreign = (cu != 0) & (cu != net)
        need_t = (self.clr + w / 2 + MARGIN) / RES
        need_v = (self.clr + self.via_d / 2 + MARGIN) / RES
        free = np.zeros(cu.shape, bool)
        vfree = np.ones(cu.shape[1:], bool)
        for L in (0, 1):
            d = ndimage.distance_transform_edt(~foreign[L])
            free[L] = (d >= need_t) & self.allow[L, i0:i1, j0:j1]
            # a via keeps clearance to foreign copper and does not sit on any pad
            dv = ndimage.distance_transform_edt(~(foreign[L] | self.pads[L, i0:i1, j0:j1]))
            vfree &= (dv >= need_v) & self.allow[L, i0:i1, j0:j1]
        # drill-to-drill: hole_to_hole 0.25 mm between 0.25 mm drills, any net
        dh = ndimage.distance_transform_edt(~self.thru[i0:i1, j0:j1])
        vfree &= dh >= (self.via_drill + 0.25 + MARGIN) / RES
        own = cu == net
        free |= own                     # own copper is always walkable
        return free, vfree, own

    def _components(self, net, box):
        """Labels of the connected copper of `net` in the window (layers joined at vias and
        through-hole pads, i.e. cells that are own copper on both layers and in self.thru)."""
        i0, i1, j0, j1 = box
        own = self.cu[:, i0:i1, j0:j1] == net
        lab = np.zeros(own.shape, np.int32)
        n = 0
        for L in (0, 1):
            l, k = ndimage.label(own[L], structure=np.ones((3, 3)))
            lab[L] = np.where(l > 0, l + n, 0)
            n += k
        parent = list(range(n + 1))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        both = self.thru[i0:i1, j0:j1] & own[0] & own[1]
        for a, b in zip(lab[0][both], lab[1][both]):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb
        roots = np.array([find(i) for i in range(n + 1)])
        return roots[lab] * (lab > 0)

    def route_net(self, net, w, bbox, via_cost=1.2, max_iter=40):
        """Connect all copper of `net` inside bbox (x0, y0, x1, y1). Returns True if done."""
        box = self._win(*bbox)
        i0, i1, j0, j1 = box
        for _ in range(max_iter):
            comp = self._components(net, box)
            ids, counts = np.unique(comp[comp > 0], return_counts=True)
            if len(ids) <= 1:
                return True
            src_id = ids[np.argmin(counts)]
            free, vfree, own = self._free_maps(net, w, box)
            path = self._dijkstra(free, vfree, comp == src_id, (comp > 0) & (comp != src_id),
                                  via_cost / RES)
            if path is None:
                isl = []
                for cid in ids:
                    _, yy_, xx_ = np.nonzero(comp == cid)
                    isl.append((j0 * RES + xx_.mean() * RES, i0 * RES + yy_.mean() * RES))
                self.fail_islands[net] = isl
                L, yy, xx = np.nonzero(comp == src_id)
                self.fail_info[net] = (round(j0 * RES + xx.mean() * RES, 1),
                                       round(i0 * RES + yy.mean() * RES, 1), int(L[0]))
                return False
            self._commit(path, net, w, box, free)
        return False

    def _dijkstra(self, free, vfree, src, tgt, vcost):
        nL, ny, nx = free.shape
        N = ny * nx
        dist = np.full(nL * N, np.inf, np.float32)
        prev = np.full(nL * N, -1, np.int64)
        tflat = tgt.ravel()
        fflat = free.ravel()
        vflat = vfree.ravel()
        # target centroid for an A* heuristic
        tl, ty, tx = np.nonzero(tgt)
        heap = []
        for s in np.flatnonzero(src.ravel()):
            dist[s] = 0.0
            heap.append((0.0, 0.0, int(s)))
        heapq.heapify(heap)
        pts = np.stack([ty, tx], 1)
        # heuristic: distance to the nearest of a sample of target cells (admissible)
        samp = pts[::max(1, len(pts) // 64)]

        def h(i):
            y, x = divmod(i % N, nx)
            return float(np.min(np.hypot(samp[:, 0] - y, samp[:, 1] - x))) * 0.999
        steps = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
                 (-1, -1, SQ2), (-1, 1, SQ2), (1, -1, SQ2), (1, 1, SQ2)]
        hcache = {}
        while heap:
            f, g, i = heapq.heappop(heap)
            if g > dist[i]:
                continue
            if tflat[i]:
                path = [i]
                while prev[i] >= 0:
                    i = int(prev[i])
                    path.append(i)
                return [(p // N, (p % N) // nx, p % nx) for p in path[::-1]]
            L, r = divmod(i, N)
            y, x = divmod(r, nx)
            for dy, dx, c in steps:
                yy, xx = y + dy, x + dx
                if 0 <= yy < ny and 0 <= xx < nx:
                    j = L * N + yy * nx + xx
                    if not fflat[j]:
                        continue
                    if dy and dx:   # no corner cutting
                        if not (fflat[L * N + yy * nx + x] and fflat[L * N + y * nx + xx]):
                            continue
                    ng = g + c
                    if ng < dist[j]:
                        dist[j] = ng
                        prev[j] = i
                        hj = hcache.get(r + dy * nx + dx)
                        if hj is None:
                            hj = hcache[r + dy * nx + dx] = h(j)
                        heapq.heappush(heap, (ng + hj, ng, j))
            if vflat[r]:
                j = (1 - L) * N + r
                if fflat[j]:
                    ng = g + vcost
                    if ng < dist[j]:
                        dist[j] = ng
                        prev[j] = i
                        heapq.heappush(heap, (ng + hcache.get(r, 0.0), ng, j))
        return None

    def _commit(self, path, net, w, box, free):
        i0, i1, j0, j1 = box
        self._v0 = len(self.out_vias)       # vias made by this commit do not count as anchors
        # split by layer; a via at every layer change
        runs, cur = [], [path[0]]
        for p in path[1:]:
            if p[0] != cur[-1][0]:
                runs.append(cur)
                vx, vy = (p[2] + j0) * RES, (p[1] + i0) * RES
                self.out_vias.append((round(vx, 3), round(vy, 3), net))
                self.add_circle(vx, vy, self.via_d, (0, 1), net)
                self.thru[self._iy(vy), self._ix(vx)] = True
                cur = [p]
            else:
                cur.append(p)
        runs.append(cur)
        for run in runs:
            L = run[0][0]
            fl = free[L]

            def clear(a, b):
                (ya, xa), (yb, xb) = a[1:], b[1:]
                n = int(max(abs(yb - ya), abs(xb - xa)) * 2) + 1
                ys = np.rint(np.linspace(ya, yb, n + 1)).astype(int)
                xs = np.rint(np.linspace(xa, xb, n + 1)).astype(int)
                return bool(fl[ys, xs].all())
            # string pulling: from each kept point jump to the farthest visible one
            simp, k = [run[0]], 0
            while k < len(run) - 1:
                j = len(run) - 1
                while j > k + 1 and not clear(run[k], run[j]):
                    j -= 1
                simp.append(run[j])
                k = j
            pts = [(round((p[2] + j0) * RES, 3), round((p[1] + i0) * RES, 3)) for p in simp]
            # a track that ends on a pad continues to the pad centre: KiCad pads have
            # rounded corners, and an end on the pad edge leaves a thin neck
            for end in (0, -1):
                c = self._pad_at(pts[end], L, net) or self._track_anchor(pts[end], L, net)
                if c is not None and c != pts[end]:
                    if end == 0:
                        pts.insert(0, c)
                    else:
                        pts.append(c)
            for p0, p1 in zip(pts, pts[1:]):
                if p0 != p1:
                    self.out_tracks.append((p0, p1, w, L, net))
                    self.add_track(p0, p1, w, L, net)

    def _track_anchor(self, p, L, net):
        """If p lies on copper of an own track (not on its centre line), the nearest point of
        that centre line: KiCad joins a track end only if it lies inside the other shape."""
        x, y = p
        for vx, vy, n in self.out_vias[:getattr(self, '_v0', len(self.out_vias))] + self.fixed_vias:
            if n == net and math.hypot(x - vx, y - vy) <= self.via_d / 2 + RES:
                d = math.hypot(x - vx, y - vy)
                return None if d < 0.02 else (round(vx, 3), round(vy, 3))
        best = None
        for (ax, ay), (bx, by), w, Lt, n in self.trackgeo:
            if n != net or Lt != L:
                continue
            L2 = (bx - ax) ** 2 + (by - ay) ** 2
            t = 0 if L2 == 0 else max(0, min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / L2))
            qx, qy = ax + t * (bx - ax), ay + t * (by - ay)
            d = math.hypot(x - qx, y - qy)
            if d <= w / 2 + RES and (best is None or d < best[0]):
                best = (d, (round(qx, 3), round(qy, 3)))
        if best is None or best[0] < 0.02:
            return None
        return best[1]

    def _pad_at(self, p, L, net):
        x, y = p
        for px, py, w, h, Ls, n in self.padinfo:
            if n == net and L in Ls and abs(x - px) <= w / 2 + RES and abs(y - py) <= h / 2 + RES:
                return (round(px, 3), round(py, 3))
        return None

    def escape_to_via(self, net, x, y, L, w=0.25, reach=3.0):
        """Short track from a pad centre (x, y) on layer L to the nearest legal via spot."""
        bbox = (x - reach, y - reach, x + reach, y + reach)
        box = self._win(*bbox)
        i0, i1, j0, j1 = box
        free, vfree, own = self._free_maps(net, w, box)
        src = np.zeros(free.shape, bool)
        src[L, self._iy(y) - i0, self._ix(x) - j0] = True
        tgt = np.zeros(free.shape, bool)
        # via spot: via-legal on both layers and at least 0.45 mm from the pad centre
        d = np.hypot((self.yy[i0:i1, j0:j1] * RES - y), (self.xx[i0:i1, j0:j1] * RES - x))
        tgt[L] = vfree & (d >= 0.45)
        if not tgt.any():
            return False
        path = self._dijkstra(free, np.zeros_like(vfree), src, tgt, 1e9)
        if path is None:
            return False
        Lp, py, px = path[-1]
        vx, vy = (px + j0) * RES, (py + i0) * RES
        self._commit(path, net, w, box, free)
        self.out_vias.append((round(vx, 3), round(vy, 3), net))
        self.add_circle(vx, vy, self.via_d, (0, 1), net)
        self.thru[self._iy(vy), self._ix(vx)] = True
        return True
