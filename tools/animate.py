# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""animate.py: the True3D Paladin moving, with NO mesh and NO bones: the motion is a smooth bend of space that the ray walks through.
  python animate.py <views dir> <out dir> [--n 48] [--G 512] [--frames 72] [--set pool] [--elev 8] [--cycles 3]
Motion (a simple idle of my choice, 2026-12-07): the upper body turns a few degrees left and right and breathes; the cape (everything behind the
back plane, below the shoulders) sways as a travelling wave that grows toward the hem, late behind the body. Camera: one full orbit.
Units: the bounding sphere's diameter = 1; x = his left/right, y = front (-) to back (+), z = up.
"""
import json, math, os, subprocess, sys, time
import numpy as np, torch
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from true3d_core import True3D
A = sys.argv[1:]; opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d
vdir, out = os.path.abspath(A[0]), os.path.abspath(A[1]); os.makedirs(out, exist_ok=True)
N = int(opt("--n", 48)); G = int(opt("--G", 512)); NF = int(opt("--frames", 72)); SET = opt("--set", "pool"); ELEV = float(opt("--elev", 8)); CYC = float(opt("--cycles", 3))
meta = json.load(open(os.path.join(vdir, "meta.json"))); D = np.array([v["d"] for v in meta[SET]])
o = [int(np.argmax(D @ np.array([0, -1.0, 0])))]; best = D @ D[o[0]]
while len(o) < len(D):
    k = int(np.argmin(best)); o.append(k); best = np.maximum(best, D @ D[k])
S = True3D(vdir, SET, o[:N], G); print("built from %d pictures in %.1f s" % (N, S.t_build), flush=True)
ss = lambda a, b, x: ((x - a) / (b - a)).clamp(0, 1) ** 2 * (3 - 2 * ((x - a) / (b - a)).clamp(0, 1))
PARTS = "--parts" in A
if PARTS: print("cape label:", S.label_thin_sheet(), flush=True)
TWIST = math.radians(float(opt("--twist", 5))); AMP = float(opt("--amp", 0.028)); Z_SH = 0.27; Z_HEM = -0.40


def make_warp(ph):
    def disp(q):                                                   # displacement of the rest point q (cape wave + breath)
        x, y, z = q[:, 0], q[:, 1], q[:, 2]
        h = ((Z_SH - z) / (Z_SH - Z_HEM)).clamp(0, 1.15); w = ss(0.012, 0.07, y) * h * h * AMP
        dx = w * torch.sin(ph - 0.9 - 5.0 * h + 5.0 * x); dy = w * 1.3 * torch.sin(ph - 1.4 - 6.5 * h - 7.0 * x) + w * 0.5
        br = 0.004 * math.sin(ph) * ss(0.02, 0.2, z) * (1 - ss(0.22, 0.34, z))        # chest breath (front-back), nothing at the head or legs
        if PARTS: w = ss(-0.2, 0.07, y) * h * h * AMP; dx = w * torch.sin(ph - 0.9 - 5.0 * h + 5.0 * x); dy = w * 1.3 * torch.sin(ph - 1.4 - 6.5 * h - 7.0 * x) + w * 0.5      # the wave now belongs to the cape part, not to a place
        return torch.stack([dx, dy - br * torch.sign(-y) * 0 + br * (-1.0) * (y < 0.012), torch.zeros_like(z)], 1)

    def turn(p):                                                   # posed -> rest: undo the turn (and the breath)
        a = -TWIST * math.sin(ph) * ss(-0.12, 0.25, p[:, 2]); c, s_ = torch.cos(a), torch.sin(a)
        return torch.stack([c * p[:, 0] - s_ * p[:, 1], s_ * p[:, 0] + c * p[:, 1], p[:, 2]], 1)

    def warp(p):                                                   # ... then undo the wave (two fixed-point steps)
        q0 = turn(p); q = q0 - disp(q0); q = q0 - disp(q); return q0 - disp(q)
    if PARTS: return [(turn, 1), (warp, 2)]                        # fix 2026-12-07: body = part 1 (turn only), cape = part 2 (turn + wave)
    return warp


def cam(yaw, elev):
    y, e = math.radians(yaw), math.radians(elev); d = np.array([math.sin(y) * math.cos(e), -math.cos(y) * math.cos(e), math.sin(e)]); f = -d
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); return d, r, np.cross(r, f), f


ts = []
for k in range(NF):
    ph = 2 * math.pi * CYC * k / NF; d, r, u, f = cam(float(opt("--yaw0", 20)) + 360.0 * k / NF * float(opt("--orbit", 1)), ELEV)
    W_ = make_warp(ph); img, m, info = S.render(d, r, u, f, parts=W_) if PARTS else S.render(d, r, u, f, warp=W_); ts.append(info["seconds"])
    Image.fromarray(np.where(m[..., None], img, 24).astype(np.uint8)).save(os.path.join(out, "f%03d.png" % k))
    if "--rgba" in A: os.makedirs(os.path.join(out, "rgba"), exist_ok=True); Image.fromarray(np.dstack([img, m.astype(np.uint8) * 255]), "RGBA").save(os.path.join(out, "rgba", "f%03d.png" % k))
    if k % 12 == 0: print("frame %d: %.2f s, unseen %.4f, pictures used %d" % (k, info["seconds"], info["unseen_share"], info["pictures_used"]), flush=True)
print("mean %.2f s per frame" % np.mean(ts)); mp4 = os.path.join(out, opt("--name", "paladin_animated") + ".mp4")
p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "12", "-i", os.path.join(out, "f%03d.png"), "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", mp4]); print("video", mp4, p.returncode, os.path.getsize(mp4))
