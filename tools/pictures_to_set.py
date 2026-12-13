# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""pictures_to_set.py: 16 named RGBA pictures WITHOUT depth -> a complete set (pictures, depth files, meta.json) that true3d_core.py loads unchanged.
No 3D model, no depth pictures, no Blender.

  python pictures_to_set.py <folder with 01_front.png ... 16_from_below_front_right.png> <out folder> [--grid 512] [--cpu]

How: pass 1 gives every opaque pixel the depth 1 ("as near as can be"), so the core's carve keeps a cell iff it lies inside every outline
(visual hull, Laurentini 1994). Pass 2 walks one ray per opaque pixel through that solid from each picture's own camera and stores the
first hit's depth as that picture's depth, cut to the picture's own outline; an opaque pixel with no solid behind it takes the nearest hit's depth.
Writes <out>/meta.json, <out>/pool/v0000.png ..., <out>/pool/v0000_d.npz ...  Then: True3D(<out>, "pool", range(16), G).
Pictures: square RGBA PNG, transparent background, all drawn orthographically at one scale, the object's centre in the middle of each.
"""
import json, math, os, sys
import numpy as np
from PIL import Image


def cameras():
    """the 16 cameras, same directions, names and order as render_views.py --artist16 (yaw 0 = front, the object faces -Y, Z is up)."""
    side = ["front", "front_left", "left_side", "back_left", "back", "back_right", "right_side", "front_right"]
    art = [(45.0 * k, 0.0, "%02d_%s" % (k + 1, n)) for k, n in enumerate(side)]
    art += [(90.0 * k, 45.0, "%02d_from_above_%s" % (k + 9, n)) for k, n in enumerate(["front", "left_side", "back", "right_side"])]
    art += [(45.0 + 90.0 * k, -45.0, "%02d_from_below_%s" % (k + 13, n)) for k, n in enumerate(["front_left", "back_left", "back_right", "front_right"])]
    out = []
    for y, e, nm in art:
        yr, er = math.radians(y), math.radians(e); d = np.array([math.sin(yr) * math.cos(er), -math.cos(yr) * math.cos(er), math.sin(er)]); f = -d
        r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); u = np.cross(r, f)
        out.append(dict(d=d.tolist(), r=r.tolist(), u=u.tolist(), f=f.tolist(), name=nm, yaw=y, elev=e))
    return out


def solid_depth(S, core, k, alpha):
    """depth of the carved solid seen from picture k's own camera: one ray per opaque pixel, quarter-cell steps, first sample that is a solid cell AND
    projects onto an opaque pixel of every picture (the pixel-exact outline rule of the core's trim). -> depth uint16 [res,res] (picture units), hit mask."""
    import torch
    dev = core.DEV; res, G = S.res, S.G; r, u, f = S.r[k], S.u[k], S.f[k]
    fg = [S.view(j)[1] > 0 for j in range(len(S.idx))]
    yy, xx = torch.from_numpy(alpha).to(dev).nonzero(as_tuple=True)
    o = ((xx.float() + 0.5) / res - 0.5)[:, None] * r - ((yy.float() + 0.5) / res - 0.5)[:, None] * u     # the core's ray origins
    h = 0.25 / G; K = 32; ar = (torch.arange(K, device=dev, dtype=torch.float32) + 0.5) * h
    hit_t = torch.full((o.shape[0],), -1.0, device=dev); pend = torch.arange(o.shape[0], device=dev); base = 0; steps = 4 * G
    while pend.numel() and base < steps:
        t = -0.5 + base * h + ar; q = (o[pend][:, None, :] + t[None, :, None] * f).reshape(-1, 3)
        ijk = ((q + 0.5) * G).floor().long(); s = ((ijk >= 0) & (ijk < G)).all(1); ijk.clamp_(0, G - 1); s &= S.solid[ijk[:, 0], ijk[:, 1], ijk[:, 2]]
        w = s.nonzero()[:, 0]
        if w.numel():
            ok = torch.ones(w.numel(), dtype=torch.bool, device=dev)
            for j in range(len(fg)):
                x, y, _ = S.proj(q[w], j); ok &= fg[j][y, x]
            s[w] = ok
        hh = s.reshape(-1, K); g = hh.any(1); first = hh.float().argmax(1)
        if g.any(): hit_t[pend[g]] = t[first[g]]
        pend = pend[~g]; base += K
    got = hit_t > -1; d = torch.zeros((res, res), dtype=torch.int32, device=dev); m = torch.zeros((res, res), dtype=torch.bool, device=dev)
    d[yy[got], xx[got]] = ((hit_t[got] + 0.5) * 65534.0 + 1.0).clamp(1, 65535).round().int(); m[yy[got], xx[got]] = True
    return d.cpu().numpy().astype(np.uint16), m.cpu().numpy()


def make_set(src, out, G=512, core=None, log=print):
    """src: folder with the 16 named PNGs. out: folder to write the set into. core: the true3d_core module (imported if None). -> report dict."""
    if core is None: import true3d_core as core
    from scipy.ndimage import distance_transform_edt
    cams = cameras(); have = {os.path.splitext(f)[0].lower(): f for f in os.listdir(src) if f.lower().endswith(".png")}
    miss = [c["name"] for c in cams if c["name"] not in have]
    if miss: raise SystemExit("Missing pictures (keep these exact names): " + ", ".join(m + ".png" for m in miss))
    pool = os.path.join(out, "pool"); os.makedirs(pool, exist_ok=True); alpha = []; res = None
    for i, c in enumerate(cams):
        im = Image.open(os.path.join(src, have[c["name"]])).convert("RGBA")
        if im.size[0] != im.size[1]: raise SystemExit("%s is not square (%d x %d)." % (c["name"], im.size[0], im.size[1]))
        res = res or im.size[0]
        if im.size[0] != res: raise SystemExit("%s is %d px, the first picture is %d px: all 16 must be one size." % (c["name"], im.size[0], res))
        px = np.array(im); a = px[..., 3] > 127
        if a.all() or not a.any(): raise SystemExit("%s has no transparent background, so it has no outline to carve with." % c["name"])
        px[..., 3] = np.where(a, 255, 0); px[~a] = 0; alpha.append(a)
        Image.fromarray(px, "RGBA").save(os.path.join(pool, "v%04d.png" % i))
        np.savez_compressed(os.path.join(pool, "v%04d_d.npz" % i), d=a.astype(np.uint16))          # pass 1: depth 1 on every opaque pixel = outline only
    json.dump(dict(c=[0.0, 0.0, 0.0], R=0.5, res=res, source="pictures", pool=cams), open(os.path.join(out, "meta.json"), "w"))
    keep = os.environ.pop("SL_PAINT_ORDER", None)                                                   # pass 1 is not painted; only its shape is used
    try: S = core.True3D(out, "pool", range(16), G, log=lambda *a: None)
    finally:
        if keep is not None: os.environ["SL_PAINT_ORDER"] = keep
    got = [solid_depth(S, core, k, alpha[k]) for k in range(16)]                                    # all 16 before any depth file is replaced
    lost_share = []
    for i, (c, (d, m)) in enumerate(zip(cams, got)):
        lost = alpha[i] & ~m                                                    # opaque pixels with no solid behind: the other pictures disagree
        if m.any(): ii = distance_transform_edt(~m, return_distances=False, return_indices=True); d = d[ii[0], ii[1]]
        np.savez_compressed(os.path.join(pool, "v%04d_d.npz" % i), d=np.where(alpha[i], np.maximum(d, 1), 0).astype(np.uint16))
        lost_share.append(float(lost.sum()) / max(1, int(alpha[i].sum())))
        log("%s: %.1f %% of its pixels have no solid behind them" % (c["name"], 100 * lost_share[-1]))
    log("outline-only solid: %d of %d^3 cells ; set written to %s" % (S.cells, G, out))
    return dict(cells=S.cells, lost_share=lost_share, res=res)


if __name__ == "__main__":
    A = sys.argv[1:]
    if len(A) < 2: raise SystemExit(__doc__)
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (here, os.path.join(os.path.dirname(here), "tools")): sys.path.insert(0, p)
    import true3d_core
    if "--cpu" in A: true3d_core.DEV = "cpu"
    make_set(os.path.abspath(A[0]), os.path.abspath(A[1]), int(A[A.index("--grid") + 1]) if "--grid" in A else 512, true3d_core)
