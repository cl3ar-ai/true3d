# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""rig_cape.py: a figure built from pictures whose CLOAK is its own object with its own cloth rig, while the body does a motion-capture animation.
  python rig_cape.py <body views dir (photographed without the cloak)> <cloak views dir (the cloak alone, same framing)> <bvh file> <out dir>
        [--step 5] [--loops 1] [--orbit 1] [--yaw0 150] [--elev 8] [--zoom 1.2] [--only 0,20,40] [--name paladin_cape] [--rows 13] [--cols 9]
Body: skeleton found from its solid (body_skel), nine rigid parts, driven by the BVH (bvh_pose), as in rig_bvh.py.
Cloak: a grid of points laid on the cloak's own solid (rows down, columns across). The top rows are fixed to the torso. Every other point is a small mass:
  pulled toward where it hangs at rest on the moving torso (stiff near the shoulders, loose at the hem), dragged by the air the walk moves through (plus a travelling gust),
  kept at its cloth distance from its neighbours, and pushed out of the torso and legs (capsules round the posed bones).
  This is the standard mass-and-spring cloth with position (Verlet) steps: Provot 1995 "Deformation constraints in a mass-spring model", Jakobsen 2001 "Advanced Character Physics".
Drawing the bent cloak: each grid point carries its own small turn (from its neighbours); a point of space is taken back to the rest cloak by the blend of its 4 nearest grid points.
The two objects are drawn by the same camera and joined pixel by pixel by depth. Paint: each spot from one fixed picture (SL_PAINT_ORDER)."""
import json, math, os, subprocess, sys, time
import numpy as np, torch
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("SL_PAINT_ORDER", "01,02,08,03,07,09,13,16,10,12,04,06,14,15,05,11")
from true3d_core import True3D, DEV
import body_skel, bvh_pose
from scipy.ndimage import label as cc
A = sys.argv[1:]; opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d
bdir, cdir, bvh, out = (os.path.abspath(x) for x in A[:4]); os.makedirs(out, exist_ok=True); G = 512
tt = lambda a: torch.tensor(np.asarray(a), device=DEV, dtype=torch.float32)

def load(vdir, what):
    meta = json.load(open(os.path.join(vdir, "meta.json"))); S = True3D(vdir, "pool", list(range(len(meta["pool"]))), G)
    lab, n = cc(S.solid.cpu().numpy(), structure=np.ones((3, 3, 3), bool)); cnt = np.bincount(lab.ravel()); cnt[0] = 0; keep = torch.from_numpy(lab == int(cnt.argmax())).to(DEV)
    print("%s: %d cells in %d pieces; the biggest piece kept (%d cells, %d dropped)" % (what, int(S.solid.sum()), n, int(keep.sum()), int(S.solid.sum()) - int(keep.sum())), flush=True)
    S.set_solid(keep); return S, meta
SB, mb = load(bdir, "body"); SC, mc = load(cdir, "cloak"); assert mb["c"] == mc["c"] and mb["R"] == mc["R"], "body and cloak must be photographed in the same frame"
K = body_skel.find(SB); J = K["J"]; BIT = body_skel.parts(SB, K); H = K["H"]; SC.part = torch.ones((G, G, G), dtype=torch.int16, device=DEV)
MO = bvh_pose.Motion(bvh, J, int(opt("--step", 5))); FPS = MO.fps

# ------------------------------------------------------------------ the cloak's grid, at rest
NR, NC = int(opt("--rows", 13)), int(opt("--cols", 9)); idx = SC.solid.nonzero().float().cpu().numpy(); P = (idx + 0.5) / G - 0.5       # cloak cells, our units
zt, zb = np.percentile(P[:, 2], 99.5), np.percentile(P[:, 2], 0.5); zrow = np.linspace(zt, zb, NR); dz = (zt - zb) / (NR - 1); rest = np.full((NR, NC, 3), np.nan)
for i in range(NR):
    band = P[np.abs(P[:, 2] - zrow[i]) < 0.6 * dz]; xl, xh = np.percentile(band[:, 0], [1.5, 98.5]); xs = np.linspace(xl, xh, NC); dx = (xh - xl) / (NC - 1)
    for j in range(NC):
        c_ = band[np.abs(band[:, 0] - xs[j]) < 0.6 * dx]
        if len(c_) >= 4: rest[i, j] = [xs[j], np.median(c_[:, 1]), zrow[i]]
    bad = np.isnan(rest[i, :, 1]); good = np.where(~bad)[0]
    for j in np.where(bad)[0]: rest[i, j] = [xs[j], rest[i, good[np.abs(good - j).argmin()], 1], zrow[i]]
PIN = 2; print("cloak grid: %d rows x %d columns, from z %.3f to %.3f, widest row %.3f; top %d rows fixed to the torso" % (NR, NC, zt, zb, np.ptp(rest[:, :, 0], 1).max(), PIN), flush=True)
def frames_of(Pg):                                                     # a small frame at every grid point: across, down, out of the cloth
    t1 = np.empty_like(Pg); t1[:, 1:-1] = Pg[:, 2:] - Pg[:, :-2]; t1[:, 0] = Pg[:, 1] - Pg[:, 0]; t1[:, -1] = Pg[:, -1] - Pg[:, -2]
    t2 = np.empty_like(Pg); t2[1:-1] = Pg[2:] - Pg[:-2]; t2[0] = Pg[1] - Pg[0]; t2[-1] = Pg[-1] - Pg[-2]
    e1 = t1 / np.linalg.norm(t1, axis=-1, keepdims=True); e3 = np.cross(e1, t2); e3 /= np.linalg.norm(e3, axis=-1, keepdims=True); return np.stack([e1, np.cross(e3, e1), e3], -1)
Frest = frames_of(rest); SP = float(np.mean([np.linalg.norm(rest[1:] - rest[:-1], axis=-1).mean(), np.linalg.norm(rest[:, 1:] - rest[:, :-1], axis=-1).mean()]))
LINKS = []                                                             # cloth links: down, across, both diagonals, and two-apart (against folding)
for di, dj in ((1, 0), (0, 1), (1, 1), (1, -1), (2, 0), (0, 2)):
    for i in range(NR - di):
        for j in range(max(0, -dj), NC - max(0, dj)):
            LINKS.append((i * NC + j, (i + di) * NC + j + dj, np.linalg.norm(rest[i, j] - rest[i + di, j + dj]), 1.0 if di + abs(dj) < 2 or (di, abs(dj)) == (1, 1) else 0.25))
LA = np.array([l[0] for l in LINKS]); LB = np.array([l[1] for l in LINKS]); LL = np.array([l[2] for l in LINKS]); LW = np.array([l[3] for l in LINKS])
rowf = np.repeat(np.clip((np.arange(NR) - (PIN - 1)) / (NR - PIN), 0, 1), NC)          # 0 at the fixed rows .. 1 at the hem
free = np.repeat(np.arange(NR) >= PIN, NC); OM = 15.0 * (1 - rowf) + 3.2 * rowf; KS = OM ** 2; CD = 0.6 + 2.6 * rowf

# ------------------------------------------------------------------ the body as capsules (for the cloth to slide on)
def leg_r(mask, z): return float(torch.sqrt(mask[:, :, int((z + 0.5) * G)].sum() / math.pi)) / G
solb = SB.solid; zc_, za_ = K["zc"], K["za"]; cx = K["cx"]; col = solb[cx - 4:cx + 5, :, zc_ + int(0.25 * (za_ - zc_)):za_].any(0).any(1).nonzero()[:, 0]
r_t = float(col.max() - col.min()) / 2 / G; y_t = (float(col.max() + col.min()) / 2 + 0.5) / G - 0.5; chest = (J["shL"] + J["shR"]) / 2
CAPS = [("torso", np.array([J["pelvis"][0], y_t, J["pelvis"][2]]), np.array([chest[0], y_t, chest[2]]), r_t)]
for s_ in "LR":
    CAPS.append(("thigh" + s_, J["hip" + s_], J["knee" + s_], leg_r(K["leg" + s_], (J["hip" + s_][2] + J["knee" + s_][2]) / 2)))
    CAPS.append(("shin" + s_, J["knee" + s_], J["ankle" + s_], leg_r(K["leg" + s_], (J["knee" + s_][2] + J["ankle" + s_][2]) / 2)))
def seg_dist(p, a, b):
    ab = b - a; t = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1); c = a + t[:, None] * ab; v = p - c; return np.linalg.norm(v, axis=1), c, v
R0 = rest.reshape(-1, 3); MARGIN = 1.5 / G
CR = [np.minimum(r_ + MARGIN, seg_dist(R0, a, b)[0] - 1e-4) for _, a, b, r_ in CAPS]        # never tighter than the cloak already sits at rest
print("capsules:", {n_: round(r_, 4) for n_, _, _, r_ in CAPS}, " grid spacing %.4f" % SP, flush=True)

# ------------------------------------------------------------------ the cloth steps
def targets(T):
    Rt, pr, pp = T["torso"]; return (R0 - pr) @ Rt.T + pp
def caps_posed(T):
    o = []
    for n_, a, b, r_ in CAPS:
        R, jr, jp = T[n_]; o.append(((a - jr) @ R.T + jp, (b - jr) @ R.T + jp))
    return o
class Cloth:
    def __init__(self, T): self.x = targets(T).copy(); self.xp = self.x.copy(); self.t = 0.0
    def advance(self, T0, T1, dt_frame, sub=10):
        g0, g1 = targets(T0), targets(T1); c0, c1 = caps_posed(T0), caps_posed(T1); h = dt_frame / sub
        for s in range(sub):
            a_ = (s + 1) / sub; tgt = g0 + a_ * (g1 - g0); self.t += h; v = (self.x - self.xp) / h
            gust = 0.55 * MO.speed * np.sin(2 * math.pi * (1.3 * self.t - (R0[:, 2] - zb) / (0.9 * (zt - zb))) + 2.4 * R0[:, 0] / max(1e-6, np.ptp(R0[:, 0])))
            air = np.zeros_like(self.x); air[:, 1] = MO.speed + gust; air[:, 0] = 0.35 * gust
            acc = KS[:, None] * (tgt - self.x) + CD[:, None] * (air - v); xn = self.x + (self.x - self.xp) * (1 - 0.6 * h) + acc * h * h; self.xp = self.x; self.x = xn
            for it in range(8):
                d = self.x[LB] - self.x[LA]; L = np.linalg.norm(d, axis=1); k_ = np.where(L > LL, 0.5, 0.12) * LW * (L - LL) / np.maximum(L, 1e-9)        # cloth resists stretching far more than folding
                wa = free[LA].astype(float); wb = free[LB].astype(float); ws = np.maximum(wa + wb, 1e-9); corr = d * k_[:, None]
                np.add.at(self.x, LA, corr * (wa / ws)[:, None] * 0.5); np.add.at(self.x, LB, -corr * (wb / ws)[:, None] * 0.5)
                for (a0, b0), (a1, b1), cr in zip(c0, c1, CR):
                    dist, c_, v_ = seg_dist(self.x, a0 + a_ * (a1 - a0), b0 + a_ * (b1 - b0)); inn = free & (dist < cr)
                    if inn.any(): self.x[inn] = c_[inn] + v_[inn] / np.maximum(dist[inn, None], 1e-9) * cr[inn, None]
            self.x[~free] = tgt[~free]; self.xp[~free] = self.x[~free] - (g1 - g0)[~free] / sub
        return self.x.reshape(NR, NC, 3)

def cloak_fn(posed):
    Fp = frames_of(posed); Rk = tt(np.einsum("abij,abkj->abik", Fp, Frest).reshape(-1, 3, 3)); Pn = tt(posed.reshape(-1, 3)); Rn = tt(R0); sig2 = (0.55 * SP) ** 2; far2 = (2.6 * SP) ** 2
    def fn(q):
        o = torch.empty_like(q)
        for s in range(0, q.shape[0], 400000):
            p = q[s:s + 400000]; d2 = torch.cdist(p, Pn) ** 2; val, ix = torch.topk(d2, 4, dim=1, largest=False); w = torch.softmax(-(val - val[:, :1]) / sig2, 1)
            est = Rn[ix] + torch.einsum("nmi,nmij->nmj", p[:, None, :] - Pn[ix], Rk[ix]); r = (w[..., None] * est).sum(1); r[val[:, 0] > far2] = 9.0; o[s:s + 400000] = r
        return o
    return fn
def bend(R, jr, jp):
    Rt = tt(R.T); a = tt(jp); b = tt(jr); return lambda q: (q - a) @ Rt.T + b
def cam(yaw, elev):
    y, e = math.radians(yaw), math.radians(elev); d = np.array([math.sin(y) * math.cos(e), -math.cos(y) * math.cos(e), math.sin(e)]); f = -d
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); return d, r, np.cross(r, f), f

# ------------------------------------------------------------------ run: one loop of the clip first so the cloth is already swinging, then draw
LOOPS = int(opt("--loops", 1)); NF = MO.n * LOOPS; ZOOM = float(opt("--zoom", 1.2)); ORBIT = float(opt("--orbit", 1)); YAW0 = float(opt("--yaw0", 150)); ELEV = float(opt("--elev", 8))
only = [int(x) for x in opt("--only").split(",")] if opt("--only") else None; name = opt("--name", "paladin_cape"); poses = [MO.pose(k) for k in range(MO.n)]
cloth = Cloth(poses[0]); grids = []
for i in range(-MO.n, NF):
    g = cloth.advance(poses[(i - 1) % MO.n], poses[i % MO.n], 1 / FPS)
    if i >= 0: grids.append(g.copy())
mv = np.array([np.linalg.norm(g - targets(poses[i % MO.n]).reshape(NR, NC, 3), axis=-1) for i, g in enumerate(grids)])
print("cloth: hem moves up to %.3f from where it would hang stiff (mean %.3f); row means %s" % (mv[:, -1].max(), mv[:, -1].mean(), np.round(mv.mean((0, 2)), 3).tolist()), flush=True)
ts = []; gc = lambda: subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, "game_check.ps1")], stdout=subprocess.DEVNULL).returncode
for i in (only if only is not None else range(NF)):
    if i % 12 == 0 and gc() != 0: print("STOPPED: a game is open (frame %d)" % i); sys.exit(3)
    t0 = time.time(); T = poses[i % MO.n]; d, r, u_, f = cam(YAW0 + 360.0 * ORBIT * i / NF, ELEV)
    ib, mbk, nb = SB.render(d, r, u_, f, parts=[(bend(*T[n_]), b) for n_, b in BIT.items()], zoom=ZOOM, want_depth=True)
    ic, mck, nc = SC.render(d, r, u_, f, parts=[(cloak_fn(grids[i]), 1)], zoom=ZOOM, want_depth=True)
    zb_ = np.where(mbk, nb["zc"], np.inf); zc2 = np.where(mck, nc["zc"], np.inf); front = zc2 < zb_; img = np.where(front[..., None], ic, ib); m = mbk | mck
    Image.fromarray(np.where(m[..., None], img, 24).astype(np.uint8)).save(os.path.join(out, "f%03d.png" % i)); ts.append(time.time() - t0)
    if os.environ.get("RC_DEBUG"): Image.fromarray(np.where(mck[..., None], ic, 24).astype(np.uint8)).save(os.path.join(out, "cloak%03d.png" % i)); Image.fromarray(np.where(mbk[..., None], ib, 24).astype(np.uint8)).save(os.path.join(out, "body%03d.png" % i))
    if only is not None or i % 20 == 0: print("frame %d: %.1f s (body %.1f, cloak %.1f)" % (i, ts[-1], nb["seconds"], nc["seconds"]), flush=True)
print("mean %.2f s per frame" % np.mean(ts))
if only is None:
    mp4 = os.path.join(out, name + ".mp4")
    p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "%.3f" % FPS, "-i", os.path.join(out, "f%03d.png"), "-vf", "fps=30", "-c:v", "libx264", "-profile:v", "main", "-level", "4.0",
                        "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4]); print("video", mp4, p.returncode, os.path.getsize(mp4))
    p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "%.3f" % FPS, "-i", os.path.join(out, "f%03d.png"), "-vf", "fps=12,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse", os.path.join(out, name + ".gif")])
    print("gif", os.path.getsize(os.path.join(out, name + ".gif")))
