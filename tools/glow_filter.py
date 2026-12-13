# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""glow_filter.py: a filter on the SOURCE PICTURES . The True3D object is then built from the filtered pictures; depths are untouched.
  python glow_filter.py <views dir> [--src pool] [--dst pool_glow]
Reading taken: the soft airbrushed glow of 2004-era PS2 cover renders / early digicam presets. Ism's own "2004" preset could not be opened from here
(App Store page only), so this is matched to that description, not to its pixels. Steps (standard photo techniques):
  1. soft focus (the Orton effect, Michael Orton, 1980s): 30 % of a Gaussian-blurred copy mixed in
  2. bloom: highlights above 0.55 blurred wide and SCREEN-blended back (screen = 1 - (1-a)(1-b))
  3. S-curve contrast and +15 % saturation
Blurs are alpha-weighted (premultiplied) so the empty background never darkens the rim; the glow stays inside the figure's outline.
"""
import json, os, shutil, sys
import numpy as np, torch
import torch.nn.functional as F
from PIL import Image
A = sys.argv[1:]; opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d
vdir = os.path.abspath(A[0]); SRC = opt("--src", "pool"); DST = opt("--dst", "pool_glow"); os.makedirs(os.path.join(vdir, DST), exist_ok=True)
SOFT = float(opt("--soft", 0.30)); BLOOM = float(opt("--bloom", 0.55)); THR = float(opt("--thr", 0.55)); CON = float(opt("--contrast", 0.35)); SAT = float(opt("--sat", 1.15))


def blur(x, sig):                                  # x [1,C,H,W]
    r = int(3 * sig); k = torch.exp(-torch.arange(-r, r + 1, device=x.device, dtype=torch.float32) ** 2 / (2 * sig * sig)); k /= k.sum(); C = x.shape[1]
    x = F.conv2d(F.pad(x, (r, r, 0, 0), mode="replicate"), k.view(1, 1, 1, -1).repeat(C, 1, 1, 1), groups=C)
    return F.conv2d(F.pad(x, (0, 0, r, r), mode="replicate"), k.view(1, 1, -1, 1).repeat(C, 1, 1, 1), groups=C)


def ablur(c, a, sig): return blur(c * a, sig) / blur(a, sig).clamp_min(1e-4)

meta = json.load(open(os.path.join(vdir, "meta.json"))); n = len(meta[SRC])
for i in range(n):
    im = torch.from_numpy(np.array(Image.open(os.path.join(vdir, SRC, "v%04d.png" % i)).convert("RGBA"))).cuda().float() / 255
    c = im[..., :3].permute(2, 0, 1)[None]; a = im[..., 3][None, None]
    s = 1024 / 1024 * im.shape[0] / 1024
    out = c * (1 - SOFT) + ablur(c, a, 6 * s) * SOFT
    lum = (c * torch.tensor([0.299, 0.587, 0.114], device="cuda").view(1, 3, 1, 1)).sum(1, keepdim=True)
    hl = ablur(c * ((lum - THR) / (1 - THR)).clamp(0, 1), a, 14 * s) * BLOOM
    out = 1 - (1 - out) * (1 - hl)
    out = out * (1 - CON) + (out * out * (3 - 2 * out)) * CON
    g = (out * torch.tensor([0.299, 0.587, 0.114], device="cuda").view(1, 3, 1, 1)).sum(1, keepdim=True); out = (g + (out - g) * SAT).clamp(0, 1)
    res = torch.cat([out[0].permute(1, 2, 0), im[..., 3:]], -1); res = (res * 255 + 0.5).byte().cpu().numpy(); res[res[..., 3] == 0] = 0
    Image.fromarray(res, "RGBA").save(os.path.join(vdir, DST, "v%04d.png" % i))
    shutil.copyfile(os.path.join(vdir, SRC, "v%04d_d.npz" % i), os.path.join(vdir, DST, "v%04d_d.npz" % i))
meta[DST] = meta[SRC]; json.dump(meta, open(os.path.join(vdir, "meta.json"), "w")); print("filtered", n, "pictures ->", DST)
