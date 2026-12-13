# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""cape_faces.py: which faces of a painted model are its CLOAK. No hand marking.
  python cape_faces.py <faces.npz from cape_faces_dump.py> <out mask.npy> [--hue 255,345] [--sat 0.10] [--edge-hue 212] [--edge-sat 0.07]
1. cloth = faces whose paint is purple (hue range, saturation floor); only the big joined pieces of it are kept (a purple gem on the armour is not cloak).
2. the cloak's pale edges and lining = faces joined to the cloth through other such faces whose paint is violet-blue (hue >= edge-hue) or near white (sat < edge-sat).
   The armour is steel blue (hue about 200), so the spread stops where the armour begins."""
import sys, numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
A = sys.argv[1:]; opt = lambda k, d: A[A.index(k) + 1] if k in A else d
d = np.load(A[0]); tri, mid, hue, sat = d["tri"], d["mid"], d["hue"], d["sat"]; n = len(tri); nv = int(tri.max()) + 1
h0, h1 = [float(x) for x in opt("--hue", "255,345").split(",")]; smin = float(opt("--sat", 0.10)); eh, es = float(opt("--edge-hue", 212)), float(opt("--edge-sat", 0.07))
def comps(sel):
    f = np.where(sel)[0]; g = coo_matrix((np.ones(len(f) * 3, np.int8), (np.repeat(f, 3), tri[f].reshape(-1) + n)), shape=(n + nv, n + nv)); lab = connected_components(g, directed=False)[1][:n].copy(); lab[~sel] = -1; return lab
purple = (hue >= h0) & (hue <= h1) & (sat >= smin); lab = comps(purple); ids, cnt = np.unique(lab[lab >= 0], return_counts=True); big = ids[cnt >= 0.01 * purple.sum()]
cloth = np.isin(lab, big); print("purple faces %d, in %d pieces; kept the %d big ones = %d faces (dropped %d)" % (purple.sum(), len(ids), len(big), cloth.sum(), purple.sum() - cloth.sum()))
pale = ~purple & ((hue >= eh) | (sat < es)); lab = comps(cloth | pale); edge = np.isin(lab, np.unique(lab[cloth])) & ~cloth
cloak = cloth | edge; np.save(A[1], cloak)
print("pale edge and lining faces joined to the cloth: %d (of %d pale faces on the model)" % (edge.sum(), pale.sum()))
print("CLOAK %d of %d faces; box %s .. %s" % (cloak.sum(), n, mid[cloak].min(0).round(3), mid[cloak].max(0).round(3)))
