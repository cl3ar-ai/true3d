# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""true3d_core.py (paladin-views, 2026-12-07): a True3D object built ONLY from pictures with depth (no mesh), and its ray-walk renderer.
The winged knight's i02 rule (push-2026-12-04/work/merge/i02/render.py), generalised from four axis drawings to N pictures from any direction:
  SHAPE   a cell of the grid is solid iff NO picture sees through it: in every picture the cell is at or behind that picture's depth
          (space carving, Kutulakos & Seitz 2000, with depth; each picture's depth is taken as the nearest of its 3x3 pixels, so a thin thing is not carved away).
          The grid is rebuilt from the pictures every time; it is NOT part of the stored object.
  DRAW    one orthographic ray per screen pixel walks the grid to the first solid cell (the hit).
  PAINT   depth-tested projective painting (Williams 1978; Segal et al. 1992): a picture SEES the hit iff it has a pixel there and the hit lies within
          T of its depth (T = 1.5 cells + the depth spread of its 3x3 pixels, capped). Owner = of the pictures that see the hit, the one whose view
          direction is nearest the camera's (largest cosine; cosine <= 0.02 never owns). Colour = that picture's exact pixel: nearest, never blended.
  FILL    a hit no picture sees takes the nearest painted screen pixel (counted and reported; this is the invented share).
Library use: S = True3D(views_dir, "pool", idx, G); img, mask, info = S.render(d, r, u, f)
"""
import json, os, time
import numpy as np, torch
from PIL import Image

DEV = "cuda"; GUARD = 0.02
WARPSAFE = 14                                       # under a bend of space the jump is capped at the 8-cell block's (the bend moves points a little)
SKIP = int(os.environ.get("SL_SKIP", 1))            # 1: empty-space skipping in the ray walk (speed change 1, same pixels)
DTOL = float(os.environ.get("SL_DTOL", 0.35))      # trim: a kept hit may stand at most this share of a cell in front of any picture's depth (1e9 = the old outline-only trim)
TRIM = int(os.environ.get("SL_TRIM", 1))            # 1: a hit must also lie inside every picture's outline at PIXEL precision (the grid alone is about a pixel too fat)


class True3D:
    def __init__(self, vdir, name, idx, G=512, cache=int(os.environ.get("SL_CACHE", 64)), log=print):   # speed change 2: keep up to 64 pictures on the GPU (was 40)
        self.meta = json.load(open(os.path.join(vdir, "meta.json"))); self.dir = os.path.join(vdir, name); self.idx = list(idx); self.G = G
        self.res = self.meta["res"]; V = [self.meta[name][i] for i in self.idx]
        self.r = torch.tensor([v["r"] for v in V], device=DEV, dtype=torch.float32); self.u = torch.tensor([v["u"] for v in V], device=DEV, dtype=torch.float32)
        self.f = torch.tensor([v["f"] for v in V], device=DEV, dtype=torch.float32); self.cache_n = cache; self._c = {}; self.log = log
        self.vox = 65534.0 / G                                  # one cell in depth units
        # paint-once mode : SL_PAINT_ORDER = picture names in priority order, e.g. "01,02,08".
        # Each surface point then takes its colour from a FIXED picture (the first in the order that sees it squarely), whatever the camera is.
        self.paint_order = None; po = os.environ.get("SL_PAINT_ORDER", "")
        if po:
            nm = [str(v.get("name", "")) for v in V]; first = [k for pre in po.split(",") for k in range(len(nm)) if pre and nm[k].startswith(pre)]
            self.paint_order = first + [k for k in range(len(nm)) if k not in first]
            self.paint_tans = [float(x) for x in os.environ.get("SL_PAINT_TANS", "1.2,2.75,1e9").split(",")]
            log("paint once, order: " + " ".join(nm[k][:2] for k in self.paint_order) + "  slope passes " + str(self.paint_tans))
        self._fg = None
        t = time.time(); self.carve(); self.t_build = time.time() - t

    # ---- one picture: colour [res,res,4] uint8, depth int32 (0 = empty), dmin / dspread over 3x3 foreground
    def view(self, k):
        if k in self._c: return self._c[k]
        i = self.idx[k]; col = torch.from_numpy(np.array(Image.open(os.path.join(self.dir, "v%04d.png" % i)).convert("RGBA"))).to(DEV)
        d = torch.from_numpy(np.load(os.path.join(self.dir, "v%04d_d.npz" % i))["d"].astype(np.int32)).to(DEV)
        big = torch.where(d > 0, d, torch.full_like(d, 1 << 30)).float()[None, None]
        dmin = -torch.nn.functional.max_pool2d(-big, 3, 1, 1)[0, 0]                                   # nearest depth of the 3x3 (1<<30 where all empty)
        dmax = torch.nn.functional.max_pool2d(d.float()[None, None], 3, 1, 1)[0, 0]
        spread = torch.where(d > 0, dmax - torch.minimum(dmin, d.float()), torch.zeros_like(dmax))
        out = (col, d, dmin, spread)
        if len(self._c) >= self.cache_n: self._c.pop(next(iter(self._c)))
        self._c[k] = out; return out

    def proj(self, q, k):
        """q [n,3] in units of the sphere diameter, centre 0 -> pixel x, y (long) and depth (float, same units as the stored depth)."""
        x = ((q @ self.r[k] + 0.5) * self.res).floor().long().clamp_(0, self.res - 1); y = ((0.5 - q @ self.u[k]) * self.res).floor().long().clamp_(0, self.res - 1)
        return x, y, (q @ self.f[k] + 0.5) * 65534.0 + 1.0

    def colour(self, k, q, x, y, z, T):
        """colour of picture k at the points q (bench round 1, p10): bilinear over the 4 pixels round the exact projected position instead of the one
        nearest pixel, but ONLY over pixels of the same surface (they have depth within T of the point) and weighted by their alpha, so background and
        half-transparent outline fringe never bleed in and a depth edge is never blended across. No valid neighbour -> the nearest pixel, as before."""
        c4, dep, _, _ = self.view(k); R = self.res
        fx = (q @ self.r[k] + 0.5) * R - 0.5; fy = (0.5 - q @ self.u[k]) * R - 0.5
        x0 = fx.floor(); y0 = fy.floor(); ax = (fx - x0).clamp(0, 1); ay = (fy - y0).clamp(0, 1); x0 = x0.long(); y0 = y0.long()
        acc = torch.zeros((q.shape[0], 3), device=DEV); wsum = torch.zeros(q.shape[0], device=DEV)
        for dx, dy, w in ((0, 0, (1 - ax) * (1 - ay)), (1, 0, ax * (1 - ay)), (0, 1, (1 - ax) * ay), (1, 1, ax * ay)):
            xi = (x0 + dx).clamp(0, R - 1); yi = (y0 + dy).clamp(0, R - 1); c = c4[yi, xi].float(); dn = dep[yi, xi]
            w = w * (c[:, 3] / 255.0) * ((dn > 0) & ((z - dn).abs() <= T)).float()
            acc += w[:, None] * c[:, :3]; wsum += w
        near = c4[y, x, :3]; ok = wsum > 1e-3
        out = (acc / wsum.clamp(min=1e-3)[:, None]).round().clamp(0, 255).to(torch.uint8)
        return torch.where(ok[:, None], out, near)

    def carve(self):
        G = self.G; ax = (torch.arange(G, device=DEV, dtype=torch.float32) + 0.5) / G - 0.5; S = 16
        solid = torch.ones((G, G, G), dtype=torch.bool, device=DEV)                                    # [x, y, z] world axes
        yy, zz = torch.meshgrid(ax, ax, indexing="ij")
        for k in range(len(self.idx)):
            _, _, dmin, _ = self.view(k)
            for a in range(0, G, S):
                sub = solid[a:a + S]; n = sub.shape[0]
                q = torch.stack([ax[a:a + n, None, None].expand(n, G, G), yy[None].expand(n, G, G), zz[None].expand(n, G, G)], -1).reshape(-1, 3)
                x, y, z = self.proj(q, k); sub &= (z >= dmin[y, x] - 0.5 * self.vox).reshape(n, G, G)
        self.set_solid(solid)

    def set_solid(self, solid):
        self.solid = solid; self.cells = int(solid.sum())
        self.levels = []; c = solid[None, None].float()
        for sh in range(1, 7):
            c = torch.nn.functional.max_pool3d(c, 2); self.levels.append((sh, torch.nn.functional.max_pool3d(c, 3, 1, 1)[0, 0] > 0))

    def _trim(self, o, f, hit_t, res):
        """Pixel-exact outline (image-based visual hull, Matusik et al. 2000): the carved grid is fat by about one picture pixel (3x3 nearest depth) plus
        half a cell. A hit is kept only if the POINT itself projects onto a foreground pixel of every picture; otherwise the ray walks on in quarter-cell
        steps to the first solid sample that does, or leaves. A thing so thin that all of it would vanish keeps its old hit (nothing kept within 2 pixels)."""
        G = self.G; N = len(self.idx)
        if self._fg is None: self._fg = torch.stack([self.view(k)[1] > 0 for k in range(N)])
        fg = self._fg; R = self.res

        def exact(q):
            ok = torch.ones(q.shape[0], dtype=torch.bool, device=DEV)
            for k in range(N):
                x, y, z = self.proj(q, k); ok &= fg[k][y, x]
                # bench round 2, p14: the point must also not be IN FRONT of what picture k saw there (nearest depth of the 4 pixels round the exact
                # position, DTOL of a cell allowed). The grid tests cell centres against the 3x3 nearest depth, so its skin stood about a pixel proud.
                dep = self.view(k)[1]; fx = (q @ self.r[k] + 0.5) * R - 0.5; fy = (0.5 - q @ self.u[k]) * R - 0.5
                x0 = fx.floor().long(); y0 = fy.floor().long(); xa = x0.clamp(0, R - 1); xb = (x0 + 1).clamp(0, R - 1); ya = y0.clamp(0, R - 1); yb = (y0 + 1).clamp(0, R - 1)
                dn = torch.stack([dep[ya, xa], dep[ya, xb], dep[yb, xa], dep[yb, xb]]); near = torch.where(dn > 0, dn, torch.full_like(dn, 1 << 30)).min(0)[0]
                ok &= z >= near.float() - DTOL * self.vox
            return ok
        orig = hit_t.clone(); pend = (hit_t > -1).nonzero()[:, 0]
        if pend.numel() == 0: return hit_t
        pend = pend[~exact(o[pend] + hit_t[pend, None] * f)]; t0 = orig[pend]; hit_t[pend] = -1.0
        h = 0.25 / G; K = 32; ar = torch.arange(1, K + 1, device=DEV, dtype=torch.float32) * h; base = 0
        while pend.numel():
            tt = t0[:, None] + base * h + ar; q = (o[pend][:, None, :] + tt[..., None] * f).reshape(-1, 3)
            ijk = ((q + 0.5) * G).floor().long(); s = ((ijk >= 0) & (ijk < G)).all(1); ijk.clamp_(0, G - 1); s &= self.solid[ijk[:, 0], ijk[:, 1], ijk[:, 2]]
            w = s.nonzero()[:, 0]
            if w.numel(): s[w] = exact(q[w])
            hh = s.reshape(-1, K) & (tt < 0.5); got = hh.any(1); first = hh.float().argmax(1)
            if got.any(): hit_t[pend[got]] = tt[got, first[got]]
            base += K; keep = ~got & (t0 + base * h < 0.5); pend = pend[keep]; t0 = t0[keep]
        now = (hit_t > -1).reshape(1, 1, res, res).float(); near = (torch.nn.functional.max_pool2d(now, 5, 1, 2) > 0).reshape(-1)
        back = (orig > -1) & (hit_t <= -1) & ~near; hit_t[back] = orig[back]
        return hit_t

    def label_thin_sheet(self, zmax=0.28, ymin=-0.085, erode=2, grow=4):
        """PARTS without a mesh: part 2 = the largest THIN sheet of the solid (the cape) below zmax and behind ymin; part 1 = everything else.
        Thin = not within `grow` cells of the solid's core (the solid eroded by `erode` cells). Morphological opening, Serra 1982; largest connected component."""
        F_ = torch.nn.functional; G = self.G; x = self.solid[None, None].float()
        core = 1 - F_.max_pool3d(1 - x, 2 * erode + 1, 1, erode); thick = F_.max_pool3d(core, 2 * grow + 1, 1, grow) > 0
        ax = (torch.arange(G, device=DEV, dtype=torch.float32) + 0.5) / G - 0.5
        thin = self.solid & ~thick[0, 0] & (ax[None, :, None] > ymin) & (ax[None, None, :] < zmax)
        from scipy.ndimage import label as cc
        lab, nlab = cc(thin.cpu().numpy(), structure=np.ones((3, 3, 3), bool)); cnt = np.bincount(lab.ravel()); cnt[0] = 0; big = int(cnt.argmax())
        self.part = torch.ones((G, G, G), dtype=torch.uint8, device=DEV); self.part[torch.from_numpy(lab == big).to(DEV)] = 2
        return dict(thin_cells=int(thin.sum()), components=int(nlab), sheet_cells=int(cnt[big]), solid_cells=self.cells)

    def _walk_parts(self, o, f, alive, parts, steps, dt):
        """the walk for a figure of PARTS, each with its own bend of space: a sample is solid if, for some part, its rest point is a solid cell of that part.
        Returns hit flag and the REST point of the first hit per ray. Empty-space jumps use the blocks of 2, 4, 8 only (the bends move points a little)."""
        G = self.G; n = o.shape[0]; hit = torch.zeros(n, dtype=torch.bool, device=DEV); hitP = torch.zeros((n, 3), device=DEV); hitT = torch.zeros(n, device=DEV)   # hitT (2026-12-10): where along the ray, for depth
        si = torch.zeros(alive.numel(), dtype=torch.long, device=DEV); K = 64; ar = torch.arange(K, device=DEV)
        while alive.numel():
            tail = alive.numel() < 80000
            if tail: sk = si[:, None] + ar; t = -0.5 + (sk.float() + 0.5) * dt; p = (o[alive][:, None, :] + t[..., None] * f).reshape(-1, 3)
            else: t = -0.5 + (si.float() + 0.5) * dt; p = o[alive] + t[:, None] * f
            best = torch.full((alive.numel(),), K if tail else 1, dtype=torch.long, device=DEV); bq = torch.zeros((alive.numel(), 3), device=DEV); bt = torch.zeros(alive.numel(), device=DEV); step = torch.full_like(si, 14)
            for fn, pid in parts:
                q = fn(p); ijk = ((q + 0.5) * G).floor().long(); ok = ((ijk >= 0) & (ijk < G)).all(1); ijk.clamp_(0, G - 1)
                h = ok & self.solid[ijk[:, 0], ijk[:, 1], ijk[:, 2]] & ((self.part[ijk[:, 0], ijk[:, 1], ijk[:, 2]] & pid) != 0)      # part ids are BITS: a cell near a joint may belong to two parts
                if tail:
                    hh = h.reshape(-1, K) & (sk < steps); first = torch.where(hh.any(1), hh.float().argmax(1), K); better = first < best
                    if better.any(): best[better] = first[better]; bq[better] = q.reshape(-1, K, 3)[better, first[better]]; bt[better] = t[better, first[better]]
                else:
                    better = h & (best > 0)
                    if better.any(): best[better] = 0; bq[better] = q[better]; bt[better] = t[better]
                    st = torch.ones_like(si)
                    for sh, grid in self.levels[:3]:
                        cj = ijk >> sh; st = torch.where(~grid[cj[:, 0], cj[:, 1], cj[:, 2]], (2 << sh) - 2, st)
                    step = torch.minimum(step, st)
            got = best < (K if tail else 1)
            if got.any(): hit[alive[got]] = True; hitP[alive[got]] = bq[got]; hitT[alive[got]] = bt[got]
            si = si + (K if tail else step); keep = ~got & (si < steps); alive = alive[keep]; si = si[keep]
        return hit, hitP, hitT

    def render(self, d, r, u, f, res=None, want_owner=False, warp=None, parts=None, want_depth=False, zoom=1.0):
        # zoom > 1: the picture covers zoom times the bounding sphere (a moving figure reaches outside it)
        # parts: [(bend, part id), ...] -> each part of the figure moves by its own bend (needs label_thin_sheet first)
        # warp: posed point -> rest point (a bend of SPACE; the ray walks the bent space, the pictures stay as they are)
        res = res or self.res; G = self.G; t0 = time.time()
        d, r, u, f = (torch.tensor(v, device=DEV, dtype=torch.float32) for v in (d, r, u, f))
        px = (torch.arange(res, device=DEV, dtype=torch.float32) + 0.5) / res - 0.5
        Y, X = torch.meshgrid(px, px, indexing="ij"); o = (X.reshape(-1, 1) * r + (-Y).reshape(-1, 1) * u) * zoom                    # ray origins on the centre plane
        n = res * res; hit_t = torch.full((n,), -1.0, device=DEV); alive = torch.arange(n, device=DEV); steps = int(G * 2 * zoom); dt = 1.0 / (G * 2)
        if zoom != 1.0: o = o - 0.5 * (zoom - 1.0) * f                                              # start the walk further back, same step
        # rays that miss the sphere never hit
        alive = alive[(o * o).sum(1) < 0.25] if zoom == 1.0 else alive
        if parts is not None:
            ph_, hitP, hitT = self._walk_parts(o, f, alive, parts, steps, dt); hit_t[ph_] = hitT[ph_]
        elif SKIP:                                                                                       # speed change 1: empty-space skipping
            # blocks of 2, 4 ... 64 cells, each widened by one block: a sample in an EMPTY block of size L has no solid within L cells, so the ray may
            # jump L - 1 cells (2L - 2 samples) at once. Samples stay on the same t lattice as the plain walk, so the first hit is the same one.
            si = torch.zeros(alive.numel(), dtype=torch.long, device=DEV)
            K = 64; ar = torch.arange(K, device=DEV)
            while alive.numel():
                if alive.numel() < 80000:                                                          # the tail (rays grazing the surface): 64 samples per ray at once
                    sk = si[:, None] + ar; t = -0.5 + (sk.float() + 0.5) * dt; q = (o[alive][:, None, :] + t[..., None] * f).reshape(-1, 3)
                    if warp is not None: q = warp(q)
                    ijk = ((q + 0.5) * G).floor().long(); ok = ((ijk >= 0) & (ijk < G)).all(1); ijk.clamp_(0, G - 1)
                    hh = (ok & self.solid[ijk[:, 0], ijk[:, 1], ijk[:, 2]]).reshape(-1, K) & (sk < steps); h = hh.any(1); first = hh.float().argmax(1)
                    if h.any(): hit_t[alive[h]] = t[h, first[h]]
                    si = si + K; keep = ~h & (si < steps); alive = alive[keep]; si = si[keep]; continue
                t = -0.5 + (si.float() + 0.5) * dt; q = o[alive] + t[:, None] * f
                if warp is not None: q = warp(q)
                ijk = ((q + 0.5) * G).floor().long(); ok = ((ijk >= 0) & (ijk < G)).all(1); ijk.clamp_(0, G - 1)
                step = torch.ones_like(si); near = None
                for sh, grid in self.levels:
                    cj = ijk >> sh; emp = ~grid[cj[:, 0], cj[:, 1], cj[:, 2]]
                    if near is None: near = ~emp
                    step = torch.where(emp, WARPSAFE if warp is not None and sh > 3 else (2 << sh) - 2, step) if (warp is None or sh <= 3) else step
                h = ok & near & self.solid[ijk[:, 0], ijk[:, 1], ijk[:, 2]]
                if h.any(): hit_t[alive[h]] = t[h]
                si = si + step; keep = ~h & (si < steps); alive = alive[keep]; si = si[keep]
        else:
            for s in range(steps):
                if alive.numel() == 0: break
                t = -0.5 + (s + 0.5) * dt; q = o[alive] + t * f
                if warp is not None: q = warp(q)
                ijk = ((q + 0.5) * G).floor().long(); ok = ((ijk >= 0) & (ijk < G)).all(1); ijk.clamp_(0, G - 1)
                h = ok & self.solid[ijk[:, 0], ijk[:, 1], ijk[:, 2]]
                if h.any(): hit_t[alive[h]] = t; alive = alive[~h]
        if TRIM and warp is None and parts is None and zoom == 1.0 and len(self.idx) <= self.cache_n: hit_t = self._trim(o, f, hit_t, res)
        mask = hit_t > -1; hi = mask.nonzero()[:, 0]; P = o[hi] + hit_t[hi, None] * f; P = warp(P) if warp is not None else P; P = hitP[hi] if parts is not None else P; t_walk = time.time() - t0
        col = torch.zeros((hi.numel(), 3), dtype=torch.uint8, device=DEV); own = torch.full((hi.numel(),), -1, dtype=torch.long, device=DEV)
        cos = self.f @ f; order = torch.argsort(cos, descending=True); todo = torch.arange(hi.numel(), device=DEV); used = 0
        if self.paint_order is not None:                                                               # paint once: the owner does not depend on the camera
            px = 65534.0 / self.res                                                                    # one picture pixel in depth units
            for tmax in self.paint_tans:                                                               # squarely seen first, grazing last
                for k in self.paint_order:
                    if todo.numel() == 0: break
                    c4, dep, _, spread = self.view(k); x, y, z = self.proj(P[todo], k); dd = dep[y, x]
                    T = 1.5 * self.vox + torch.clamp(spread[y, x], max=4 * self.vox)
                    see = (dd > 0) & ((z - dd).abs() <= T) & (spread[y, x] <= tmax * 2 * px)          # 3x3 depth spread over 2 pixels = the slope of the surface in that picture
                    if see.any():
                        w = todo[see]; col[w] = self.colour(k, P[w], x[see], y[see], z[see], T[see]); own[w] = k; todo = todo[~see]; used += 1
            # bench round 2, p20: view-dependent blend (Debevec, Taylor & Malik 1996). The owner (and so the info / owner map) stays as chosen above, but the
            # COLOUR of a painted hit becomes the mean of every picture that faces the camera (cosine > 0.3), sees the hit (same depth test) and does not see
            # it at a grazing slope, weighted by cosine^6: shine and lighting follow the camera, and per-picture texture noise averages out.
            done = (own >= 0).nonzero()[:, 0]
            if done.numel():
                Pd = P[done]; acc = torch.zeros((done.numel(), 3), device=DEV); ws = torch.zeros(done.numel(), device=DEV)
                tslope = self.paint_tans[min(1, len(self.paint_tans) - 1)] * 2 * px
                for k in range(len(self.idx)):
                    ck = float(cos[k])
                    if ck <= 0.3: continue
                    c4, dep, _, spread = self.view(k); x, y, z = self.proj(Pd, k); dd = dep[y, x]; sp = spread[y, x]
                    T = 1.5 * self.vox + torch.clamp(sp, max=4 * self.vox)
                    w = ((dd > 0) & ((z - dd).abs() <= T) & (sp <= tslope)).nonzero()[:, 0]
                    if w.numel():
                        wk = ck ** 6; acc[w] += wk * self.colour(k, Pd[w], x[w], y[w], z[w], T[w]).float(); ws[w] += wk
                okb = ws > 0
                if okb.any(): col[done[okb]] = (acc[okb] / ws[okb, None]).round().clamp(0, 255).to(torch.uint8)
            order = order[:0]
        for k in order.tolist():
            if todo.numel() == 0 or cos[k] <= GUARD: break
            c4, dep, _, spread = self.view(k); x, y, z = self.proj(P[todo], k); dd = dep[y, x]
            T = 1.5 * self.vox + torch.clamp(spread[y, x], max=4 * self.vox)
            see = (dd > 0) & ((z - dd).abs() <= T)
            if see.any():
                w = todo[see]; col[w] = self.colour(k, P[w], x[see], y[see], z[see], T[see]); own[w] = k; todo = todo[~see]; used += 1
        img = torch.zeros((n, 3), dtype=torch.uint8, device=DEV); img[hi] = col; unseen = int(todo.numel())
        img = img.reshape(res, res, 3).cpu().numpy(); m = mask.reshape(res, res).cpu().numpy()
        if unseen:                                                                                     # fill: nearest painted screen pixel
            from scipy.ndimage import distance_transform_edt
            painted = np.zeros(n, bool); hic = hi.cpu().numpy(); painted[hic[(own >= 0).cpu().numpy()]] = True; painted = painted.reshape(res, res)
            if painted.any():
                ii = distance_transform_edt(~painted, return_distances=False, return_indices=True); hole = m & ~painted; img[hole] = img[ii[0][hole], ii[1][hole]]
        first = int(torch.argmax(cos)); info = dict(hits=int(hi.numel()), unseen=unseen, unseen_share=unseen / max(1, hi.numel()), pictures_used=used,
                                             nearest_picture_share=float((own == first).float().mean()) if hi.numel() else 0.0,
                                             nearest_picture_angle=float(torch.rad2deg(torch.arccos(cos[first].clamp(-1, 1)))), seconds=time.time() - t0, seconds_walk=t_walk)
        if want_depth: info["zc"] = torch.where(mask, hit_t - 0.5 * (zoom - 1.0), torch.full_like(hit_t, float("nan"))).reshape(res, res).cpu().numpy()   # hit position along the view, from the centre, in sphere diameters (exact also when zoom > 1)
        if want_depth:                                                                                 # the solid's own depth seen from this camera (same units as a picture's depth)
            dm = torch.where(mask, (hit_t + 0.5) * 65534.0 + 1.0, torch.zeros_like(hit_t)).clamp(0, 65535); info["depth"] = dm.reshape(res, res).cpu().numpy().astype(np.uint16)
        if want_owner:
            ow = np.full(n, -2, np.int32); ow[hi.cpu().numpy()] = own.cpu().numpy(); info["owner"] = ow.reshape(res, res)
        return img, m, info


def compare(img, m, gt_rgba):
    """True3D picture vs the original model's picture at the same (held-out) angle."""
    g = gt_rgba[..., :3].astype(np.int32); gm = gt_rgba[..., 3] > 127; both = m & gm; union = m | gm
    diff = np.abs(img.astype(np.int32) - g); a = np.where(m[..., None], img, 0).astype(np.float64); b = np.where(gm[..., None], g, 0).astype(np.float64)
    mse = ((a - b) ** 2)[union].mean() if union.any() else 0.0
    return dict(outline_iou=float(both.sum() / max(1, union.sum())), colour_err=float(diff[both].mean()) if both.any() else 0.0,
                same_pixel_share=float((diff[both].max(-1) <= 8).mean()) if both.any() else 0.0, psnr=float(10 * np.log10(255 ** 2 / max(mse, 1e-9))))
