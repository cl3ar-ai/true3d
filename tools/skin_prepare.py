# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""skin_prepare.py: bring edited pictures that came back DIFFERENT (renamed, another size, an opaque background, the object slightly moved or rescaled by the
AI that repainted them) back onto the original pictures' frame, so skin.py apply can use them.
  python skin_prepare.py <name> <folder of edited pictures> <out folder> <edited file=original stem> [...]      e.g.  "01_skullbarbute_frontview.png=01_front"
For each pair: the object in the edited picture (everything brighter than the flat background) is boxed, and that box is stretched onto the original
object's box (its outline from the depth). Inside the original outline the edited pixel is taken; where the edited picture has only background but the
original has paint (the outlines disagree at the rim), the original pixel stays. Writes <out>/<original stem>.png and a side-by-side check sheet.
"""
import os, sys
import numpy as np
from PIL import Image
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); name, src, dst = sys.argv[1], sys.argv[2], sys.argv[3]; pairs = [a.split("=") for a in sys.argv[4:]]
orig_dir = os.path.join(APP, "out", name + "_skins", "pictures_to_edit"); os.makedirs(dst, exist_ok=True); rows = []
for ef, stem in pairs:
    o = np.array(Image.open(os.path.join(orig_dir, stem + ".png")).convert("RGBA")); a = o[..., 3] > 127; ys, xs = np.where(a); oy0, oy1, ox0, ox1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    e = Image.open(os.path.join(src, ef)).convert("RGB"); en = np.array(e).astype(np.int32); bg = np.median(np.concatenate([en[:8].reshape(-1, 3), en[-8:].reshape(-1, 3)]), 0)
    m = np.abs(en - bg).sum(-1) > 45; cols = np.where(m.sum(0) > 3)[0]; rws = np.where(m.sum(1) > 3)[0]; ex0, ex1, ey0, ey1 = cols.min(), cols.max() + 1, rws.min(), rws.max() + 1
    crop = e.crop((ex0, ey0, ex1, ey1)).resize((ox1 - ox0, oy1 - oy0), Image.LANCZOS); mc = Image.fromarray((m[ey0:ey1, ex0:ex1] * 255).astype(np.uint8)).resize((ox1 - ox0, oy1 - oy0), Image.NEAREST)
    out = o.copy(); sub = out[oy0:oy1, ox0:ox1]; c = np.array(crop); mk = np.array(mc) > 127; olum = sub[..., :3].astype(np.int32).sum(-1)
    take = a[oy0:oy1, ox0:ox1] & (mk | (olum < 150)); sub[..., :3][take] = c[take]; out[oy0:oy1, ox0:ox1] = sub
    Image.fromarray(out, "RGBA").save(os.path.join(dst, stem + ".png"))
    sx, sy = (ox1 - ox0) / (ex1 - ex0), (oy1 - oy0) / (ey1 - ey0); kept = float((a[oy0:oy1, ox0:ox1] & ~take).sum() / a.sum())
    print("%-52s -> %-28s stretch x %.3f y %.3f (ratio %.3f), original paint kept on %.1f %% of the object" % (ef, stem, sx, sy, sx / sy, 100 * kept)); rows.append((o, out))
W = Image.new("RGB", (len(rows) * 200, 400), (60, 60, 60))
for i, (o, r) in enumerate(rows):
    for j, im in enumerate((o, r)):
        t = Image.alpha_composite(Image.new("RGBA", (im.shape[1], im.shape[0]), (60, 60, 60, 255)), Image.fromarray(im, "RGBA")).convert("RGB").resize((196, 196)); W.paste(t, (200 * i, 200 * j))
W.save(os.path.join(dst, "_check_original_above_aligned_below.jpg"), quality=88)
