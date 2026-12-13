# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
# skin_paint_only.py <originals folder> <aligned edited folder> <out folder> [--thr 45] [--min 40]
# Automatic, no AI: keep only what the artist ADDED. For every edited picture, a pixel is "paint" where the edit is clearly
# brighter or darker than the original (after the edit's overall tone shift on bare surface has been taken out).
# Out picture = the ORIGINAL picture with only the paint pixels taken from the edit. The bare surface is then the same
# original surface in all pictures, so it cannot show joins. Unedited angles are copied as the originals.
import sys, os
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

A = sys.argv[1:]; opt = lambda k, d: float(A[A.index(k) + 1]) if k in A else d
O, E, D = A[0], A[1], A[2]; THR = opt("--thr", 45); MINA = int(opt("--min", 40))
os.makedirs(D, exist_ok=True)
for f in sorted(x for x in os.listdir(O) if x.lower().endswith(".png")):
    o = np.asarray(Image.open(os.path.join(O, f)).convert("RGBA")).copy()
    ep = os.path.join(E, f)
    if not os.path.exists(ep):
        Image.fromarray(o, "RGBA").save(os.path.join(D, f)); print("%-34s not edited: original kept" % f); continue
    e = np.asarray(Image.open(ep).convert("RGBA"))
    m = o[..., 3] > 128; lo = o[..., :3].astype(float).mean(-1); le = e[..., :3].astype(float).mean(-1)
    plain = m & (np.abs(le - lo) < 35)
    a, b = np.polyfit(lo[plain], le[plain], 1)                       # the edit's tone shift on bare surface
    diff = le - (a * lo + b)
    paint = m & (np.abs(diff) > THR)
    paint = ndi.binary_opening(paint, iterations=1)                  # drop one-pixel noise from the slight misfit of edges
    lab, n = ndi.label(paint)
    if n:
        size = ndi.sum(paint, lab, range(1, n + 1)); paint = np.isin(lab, 1 + np.nonzero(size >= MINA)[0])
    out = o.copy(); out[paint, :3] = e[paint, :3]
    Image.fromarray(out, "RGBA").save(os.path.join(D, f))
    print("%-34s paint %5.1f %% of the object (brighter %5.1f %%, darker %4.1f %%), tone line %.3f/%+.1f" % (
        f, 100.0 * paint.sum() / m.sum(), 100.0 * (paint & (diff > 0)).sum() / m.sum(), 100.0 * (paint & (diff < 0)).sum() / m.sum(), a, b))
