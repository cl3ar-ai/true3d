# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""pack.py: compress the picture set ("compress those images down so that our result is ... a compression of that 3d model").
  python pack.py <views dir> <pack dir> --n 48 --mode lossless|q90|q75 [--half-depth]
Writes the PACKED object (what would ship): colour as WebP (lossless, or lossy at the given quality with lossless alpha), depth as 16-bit PNG,
plus cams.json. Then unpacks it into <views dir>/<set name> so the same builder and bench can read it (set name = pack dir's name).
"""
import json, os, sys, time
import numpy as np
from PIL import Image
A = sys.argv[1:]; opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d
vdir, pk = os.path.abspath(A[0]), os.path.abspath(A[1]); N = int(opt("--n", 48)); MODE = opt("--mode", "lossless"); name = os.path.basename(pk); HALF = "--half-depth" in A; SRC = opt("--src", "pool"); os.makedirs(pk, exist_ok=True)
meta = json.load(open(os.path.join(vdir, "meta.json"))); D = np.array([v["d"] for v in meta["pool"]])
o = [int(np.argmax(D @ np.array([0, -1.0, 0])))]; best = D @ D[o[0]]
while len(o) < len(D):
    k = int(np.argmin(best)); o.append(k); best = np.maximum(best, D @ D[k])
idx = o[:N]; os.makedirs(os.path.join(vdir, name), exist_ok=True); cb = db = 0
for i in idx:
    im = Image.open(os.path.join(vdir, SRC, "v%04d.png" % i)).convert("RGBA"); d = np.load(os.path.join(vdir, SRC, "v%04d_d.npz" % i))["d"]
    cp = os.path.join(pk, "v%04d.webp" % i); dp = os.path.join(pk, "v%04d_d.png" % i)
    if MODE == "lossless": im.save(cp, lossless=True, quality=100, method=6, exact=False)
    else: im.save(cp, quality=int(MODE[1:]), method=6, alpha_quality=100)
    if HALF:                                                        # depth at half size: nearest (smallest non-empty) depth of each 2x2 block
        b = d.reshape(d.shape[0] // 2, 2, d.shape[1] // 2, 2).transpose(0, 2, 1, 3).reshape(d.shape[0] // 2, d.shape[1] // 2, 4).astype(np.int32)
        dsave = np.where(b > 0, b, 1 << 20).min(-1); dsave = np.where(dsave == 1 << 20, 0, dsave).astype(np.uint16)
    else: dsave = d
    Image.fromarray(dsave).save(dp, optimize=True); cb += os.path.getsize(cp); db += os.path.getsize(dp)
    for _try in range(5):                                          # a just-written file was once unreadable for a moment (2026-12-07 22:11); wait and read again
        try: back = np.array(Image.open(cp).convert("RGBA")); d2 = np.array(Image.open(dp)).astype(np.uint16); break
        except Exception:
            if _try == 4: raise
            time.sleep(1)
    if HALF: d2 = np.where(back[..., 3] > 127, np.repeat(np.repeat(d2, 2, 0), 2, 1), 0).astype(np.uint16)      # the outline comes from the colour picture's (lossless) alpha
    back[..., 3] = np.where(d2 > 0, 255, 0); back[d2 == 0] = 0
    Image.fromarray(back, "RGBA").save(os.path.join(vdir, name, "v%04d.png" % i)); np.savez_compressed(os.path.join(vdir, name, "v%04d_d.npz" % i), d=d2)
cams = {"c": meta["c"], "R": meta["R"], "res": meta["res"], "views": {str(i): meta["pool"][i] for i in idx}}; json.dump(cams, open(os.path.join(pk, "cams.json"), "w")); jb = os.path.getsize(os.path.join(pk, "cams.json"))
meta[name] = meta["pool"]; json.dump(meta, open(os.path.join(vdir, "meta.json"), "w"))
g = 102676872; print("%s, %d pictures: colour %.2f MB + depth %.2f MB + cameras %.3f MB = %.2f MB ; the model file is %.2f MB (%.1fx)" % (MODE, N, cb / 1e6, db / 1e6, jb / 1e6, (cb + db + jb) / 1e6, g / 1e6, g / (cb + db + jb)))
