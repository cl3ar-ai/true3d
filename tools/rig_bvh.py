# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""rig_bvh.py: a figure built from pictures (no mesh, no triangles), given a SKELETON and driven by a free motion-capture file (BVH).
  python rig_bvh.py <views dir> <bvh file> <out dir> [--set pool] [--step 5] [--loops 1] [--orbit 1] [--yaw0 25] [--elev 8] [--zoom 1.35] [--name rig]
The skeleton is found from the figure's own solid (A-pose, facing front): pelvis, 2 shoulders, 2 elbows, 2 hips, 2 knees -> NINE rigid parts
(torso+head, upper arms, forearms, thighs, shins). Cells in a small ball round a joint belong to both neighbours, so the joint does not open.
The motion file gives joint POSITIONS per frame (forward kinematics of its own skeleton). Each of our bones is turned so that it points the way
the matching bone of the motion file points (parent's turn first, then the shortest extra turn), so the two skeletons need not share a rest pose.
The hips' sideways and forward travel is dropped (the figure moves on the spot); the up-and-down bob is kept, scaled by leg length.
Each part then walks its own turn of space in the ray walk (true3d_core._walk_parts). Paint: each spot from one fixed picture (SL_PAINT_ORDER).
"""
import json, math, os, subprocess, sys
import numpy as np, torch
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("SL_PAINT_ORDER", "01,02,08,03,07,09,13,16,10,12,04,06,14,15,05,11")
from true3d_core import True3D, DEV
A = sys.argv[1:]; opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d
vdir, bvh, out = os.path.abspath(A[0]), os.path.abspath(A[1]), os.path.abspath(A[2]); os.makedirs(out, exist_ok=True); SET = opt("--set", "pool"); G = 512
meta = json.load(open(os.path.join(vdir, "meta.json"))); S = True3D(vdir, SET, list(range(len(meta[SET]))), G); sol = S.solid

# ------------------------------------------------------------------ 1. the skeleton, from the solid
M = sol.any(1).cpu().numpy(); xs = np.where(M.any(1))[0]; zs = np.where(M.any(0))[0]; z0, z1 = zs.min(), zs.max(); cx = int(round((xs.min() + xs.max()) / 2)); H = z1 - z0
def runs(col, minw=7, ming=4):
    r = [[a, b] for a, b in zip(*[np.where(np.diff(np.concatenate([[0], col.astype(np.int8), [0]])) == s_)[0] for s_ in (1, -1)])]; m = []
    for a, b in r:
        if m and a - m[-1][1] < ming: m[-1][1] = b
        else: m.append([a, b])
    return [(a, b) for a, b in m if b - a >= minw]
zc = z0
for z in range(z0 + 2, z0 + int(0.75 * H)):                             # from the floor up (was from 15 % of the height: a short-legged figure has its whole leg gap below that)                 # crotch: the last height where the middle column is still empty
    if not M[cx - 2:cx + 3, z].any(): zc = z
za = None; rowL = np.full(G, G + 1); rowR = np.full(G, -1); hist = []
for z in range(zc - int(0.12 * H), z0 + int(0.9 * H)):                 # armpit: the top of an unbroken stretch of arm-body gap
    r = runs(M[:, z]); mid = [i for i, (a_, b_) in enumerate(r) if a_ <= cx < b_]
    if z <= zc: mid = [i for i, (a_, b_) in enumerate(r) if abs((a_ + b_) / 2 - cx) < 0.12 * H]
    if not mid: continue
    if mid[0] > 0: rowR[z] = (r[mid[0] - 1][1] + r[mid[0]][0]) // 2
    if mid[-1] < len(r) - 1: rowL[z] = (r[mid[-1]][1] + r[mid[-1] + 1][0]) // 2
    both = mid[0] > 0 and mid[-1] < len(r) - 1; hist.append(both)
    if z > zc + int(0.05 * H) and both and np.mean(hist[-int(0.04 * H):]) > 0.8: za = z; cutR, cutL = rowR[z], rowL[z]
    elif za is not None and np.mean(hist[-int(0.04 * H):]) < 0.3: break     # the arm gap has closed: stop, so gaps higher up (horns, ears, a big collar) are not taken for arms
assert za is not None, "no gap between the arms and the body was found: the figure must stand with its arms apart"
for z in range(za + 1, G): rowL[z] = G + 1; rowR[z] = -1
rowL[za:za + int(0.10 * H)] = cutL; rowR[za:za + int(0.10 * H)] = cutR
for row, none in ((rowL, G + 1), (rowR, -1)):
    ok = np.where(row != none)[0]; lo = max(z0, ok.min() - int(0.07 * H))
    for z in range(lo, ok.max()):
        if row[z] == none: row[z] = row[ok[np.argmin(np.abs(ok - z))]]
ax = torch.arange(G, device=DEV); X = ax[:, None, None].expand(G, G, G); Z = ax[None, None, :].expand(G, G, G)
u = lambda i: (i + 0.5) / G - 0.5
P3 = torch.stack(torch.meshgrid(*(3 * [(ax.float() + 0.5) / G - 0.5]), indexing="ij"), -1)
tl = torch.from_numpy(rowL).to(DEV); tr = torch.from_numpy(rowR).to(DEV)
ymid = float((torch.arange(G, device=DEV)[None, :, None] * sol[:, :, za - 5:za + 5]).sum() / sol[:, :, za - 5:za + 5].sum()); ym = u(ymid - 0.5)
J = dict(shL=np.array([u(cutL) - 0.010, ym, u(za) + 0.055 * H / G]), shR=np.array([u(cutR) + 0.010, ym, u(za) + 0.055 * H / G]))
from scipy.ndimage import label as cc
arms = []
for arm, jn in ((X > tl[None, None, :], "shL"), (X < tr[None, None, :], "shR")):         # an arm = ONE connected piece that holds the upper arm
    near = ((P3 - torch.tensor(J[jn], device=DEV, dtype=torch.float32)) ** 2).sum(-1) < (0.085 * H / G / 0.9) ** 2
    cand = arm & sol & ((Z <= za) | near); lab, nl = cc(cand.cpu().numpy(), structure=np.ones((3, 3, 3), bool))
    seed = lab[:, :, za - int(0.06 * H):za - int(0.02 * H)]; ids = np.bincount(seed[seed > 0].ravel()); arms.append(torch.from_numpy(lab == int(ids.argmax())).to(DEV) if ids.size else cand)
armL, armR = arms; legL = sol & (Z <= zc) & (X >= cx) & ~armL; legR = sol & (Z <= zc) & (X < cx) & ~armR
def centroid(mask, zlo, zhi):                                          # middle of a limb inside a slab of heights
    m = mask[:, :, int(zlo):int(zhi) + 1]; idx = m.nonzero().float(); assert idx.shape[0] > 0, "empty slab %s..%s" % (zlo, zhi)
    c = idx.mean(0).cpu().numpy(); return np.array([u(c[0]), u(c[1]), u(c[2] + int(zlo))])
J["pelvis"] = np.array([u(cx), ym, u(zc) + 0.04 * H / G])
for side, leg, arm in (("L", legL, armL), ("R", legR, armR)):
    zk = z0 + 0.58 * (zc - z0); J["knee" + side] = centroid(leg, zk - 2, zk + 2); J["ankle" + side] = centroid(leg, z0 + 0.05 * H, z0 + 0.08 * H)
    hip = centroid(leg, zc - 6, zc - 2); J["hip" + side] = np.array([hip[0], hip[1], u(zc) + 0.03 * H / G])
    az = arm.any(0).any(0).nonzero()[:, 0]; zh = int(az.min()); zs_ = (J["sh" + side][2] + 0.5) * G                       # the hand's lowest cell, the shoulder's height
    ze = zs_ - 0.47 * (zs_ - zh); J["elbow" + side] = centroid(arm, ze - 2, ze + 2); J["wrist" + side] = centroid(arm, zh + 0.03 * H, zh + 0.05 * H)
print("height %d cells, crotch z %d, armpit z %d" % (H, zc, za)); print("joints:", {k: [round(float(c), 3) for c in v] for k, v in J.items()}, flush=True)
# parts as bits (a cell near a joint may carry two)
BIT = dict(torso=1, uarmL=2, uarmR=4, thighL=8, thighR=16, farmL=32, farmR=64, shinL=128, shinR=256)
part = torch.ones((G, G, G), dtype=torch.int16, device=DEV)
zeL, zeR = (J["elbowL"][2] + 0.5) * G, (J["elbowR"][2] + 0.5) * G; zkL, zkR = (J["kneeL"][2] + 0.5) * G, (J["kneeR"][2] + 0.5) * G
part[armL & (Z >= zeL)] = 2; part[armL & (Z < zeL)] = 32; part[armR & (Z >= zeR)] = 4; part[armR & (Z < zeR)] = 64
part[legL & (Z >= zkL)] = 8; part[legL & (Z < zkL)] = 128; part[legR & (Z >= zkR)] = 16; part[legR & (Z < zkR)] = 256
for jn, bits, rad in (("shL", 1 | 2, 0.035), ("shR", 1 | 4, 0.035), ("hipL", 1 | 8, 0.045), ("hipR", 1 | 16, 0.045),
                      ("elbowL", 2 | 32, 0.028), ("elbowR", 4 | 64, 0.028), ("kneeL", 8 | 128, 0.034), ("kneeR", 16 | 256, 0.034)):
    ball = ((P3 - torch.tensor(J[jn], device=DEV, dtype=torch.float32)) ** 2).sum(-1) < (rad * (H / G) / 0.9) ** 2
    part[ball] |= torch.tensor(bits, dtype=torch.int16, device=DEV)
S.part = part; del P3
print("cells per part:", {n_: int((sol & ((part & b) != 0)).sum()) for n_, b in BIT.items()}, flush=True)

# ------------------------------------------------------------------ 2. the motion file: joint positions per frame
def read_bvh(path):
    names, parent, offset, chans, stack, tok = [], [], [], [], [], open(path).read().split(); i = 0; end = False
    while tok[i] != "MOTION":
        t = tok[i]
        if t in ("ROOT", "JOINT"): names.append(tok[i + 1]); parent.append(stack[-1] if stack else -1); i += 2
        elif t == "End": names.append(names[stack[-1]] + "_end"); parent.append(stack[-1]); chans.append([]); i += 2; end = True
        elif t == "{": stack.append(len(names) - 1); i += 1
        elif t == "}": stack.pop(); i += 1
        elif t == "OFFSET": offset.append([float(x) for x in tok[i + 1:i + 4]]); i += 4
        elif t == "CHANNELS": n = int(tok[i + 1]); chans.append(tok[i + 2:i + 2 + n]); i += 2 + n
        else: i += 1
    nf = int(tok[tok.index("Frames:") + 1]); ft = float(tok[tok.index("Time:") + 1]); data = np.array(tok[tok.index("Time:") + 2:], float).reshape(nf, -1)
    return names, parent, np.array(offset), chans, data, ft
def rot(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array({"X": [[1, 0, 0], [0, c, -s], [0, s, c]], "Y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "Z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis])
names, parent, offset, chans, data, ft = read_bvh(bvh); STEP = int(opt("--step", 5)); frames = list(range(0, data.shape[0], STEP))
def fk(row):
    pos = {}; R = {}; c = 0
    for j, n in enumerate(names):
        t = offset[j].copy(); r = np.eye(3)
        for ch in chans[j]:
            v = row[c]; c += 1
            if ch.endswith("position"): t["XYZ".index(ch[0])] = v
            else: r = r @ rot(ch[0], v)
        if parent[j] < 0: pos[n] = t; R[n] = r
        else: pos[n] = pos[names[parent[j]]] + R[names[parent[j]]] @ t; R[n] = R[names[parent[j]]] @ r
    return pos
POS = [fk(data[f]) for f in frames]; up = np.array([0, 1.0, 0])
left0 = np.mean([p["LeftUpLeg"] - p["RightUpLeg"] for p in POS], 0); left0 -= up * (left0 @ up); left0 /= np.linalg.norm(left0); fwd0 = np.cross(left0, up)
to_ours = lambda v: np.array([v @ left0, -(v @ fwd0), v @ up])        # motion file axes -> ours: x = the figure's left, y = back, z = up
bleg = np.mean([np.linalg.norm(p["LeftLeg"] - p["LeftUpLeg"]) + np.linalg.norm(p["LeftFoot"] - p["LeftLeg"]) for p in POS])
oleg = np.linalg.norm(J["kneeL"] - J["hipL"]) + np.linalg.norm(J["ankleL"] - J["kneeL"]); hy = np.array([p["Hips"][1] for p in POS]); bob = (hy - np.median(hy)) * oleg / bleg
print("motion: %s, %d frames of %d used (every %d), %.1f fps shown; legs %.1f units in the file, %.3f ours; bob %.4f..%.4f" % (
    os.path.basename(bvh), len(frames), data.shape[0], STEP, 1 / (ft * STEP), bleg, oleg, bob.min(), bob.max()), flush=True)

# ------------------------------------------------------------------ 3. our bones follow the file's bones
nz = lambda v: v / np.linalg.norm(v)
def swing(a, b):                                                       # the shortest turn that takes direction a to direction b
    a, b = nz(a), nz(b); v = np.cross(a, b); s = np.linalg.norm(v); c = a @ b
    if s < 1e-8: return np.eye(3)
    k = v / s; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]]); return np.eye(3) + s * K + (1 - c) * K @ K
BONES = [("uarmL", "torso", "shL", "elbowL", "LeftArm", "LeftForeArm"), ("farmL", "uarmL", "elbowL", "wristL", "LeftForeArm", "LeftHand"),
         ("uarmR", "torso", "shR", "elbowR", "RightArm", "RightForeArm"), ("farmR", "uarmR", "elbowR", "wristR", "RightForeArm", "RightHand"),
         ("thighL", "torso", "hipL", "kneeL", "LeftUpLeg", "LeftLeg"), ("shinL", "thighL", "kneeL", "ankleL", "LeftLeg", "LeftFoot"),
         ("thighR", "torso", "hipR", "kneeR", "RightUpLeg", "RightLeg"), ("shinR", "thighR", "kneeR", "ankleR", "RightLeg", "RightFoot")]
def torso(p):
    z = nz(to_ours(p["Neck"] - p["Hips"])); x = to_ours((p["LeftUpLeg"] - p["RightUpLeg"]) + (p["LeftArm"] - p["RightArm"])); x = nz(x - z * (x @ z)); y = np.cross(z, x)
    return np.stack([x, y, z], 1)                                      # torso: our rest axes (left, back, up) -> the file's torso axes
# (first test: bones pointed exactly as the file's bones -> the arms hung straight down INSIDE this broad figure and the legs crossed.)
# So each bone keeps OUR rest direction and takes only the file bone's turn away from that bone's own usual direction in the clip (seen from the torso).
LOCAL = [{b[0]: torso(p).T @ to_ours(p[b[5]] - p[b[4]]) for b in BONES} for p in POS]
USUAL = {b[0]: nz(np.mean([nz(l[b[0]]) for l in LOCAL], 0)) for b in BONES}
def pose(k):
    p = POS[k]; Rt = torso(p)
    T = {"torso": (Rt, J["pelvis"], J["pelvis"] + np.array([0, 0, bob[k]]))}        # part -> (turn, joint at rest, joint posed)
    for name, par, j0, j1, b0, b1 in BONES:
        Rp, pr, pp = T[par]; d_rest = J[j1] - J[j0]; R = swing(Rp @ d_rest, Rt @ swing(USUAL[name], LOCAL[k][name]) @ d_rest) @ Rp
        T[name] = (R, J[j0], Rp @ (J[j0] - pr) + pp)
    return T
def bend(R, jr, jp):
    Rt = torch.tensor(R.T, device=DEV, dtype=torch.float32); a = torch.tensor(jp, device=DEV, dtype=torch.float32); b = torch.tensor(jr, device=DEV, dtype=torch.float32)
    return lambda q: (q - a) @ Rt.T + b                               # posed -> rest
def cam(yaw, elev):
    y, e = math.radians(yaw), math.radians(elev); d = np.array([math.sin(y) * math.cos(e), -math.cos(y) * math.cos(e), math.sin(e)]); f = -d
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); return d, r, np.cross(r, f), f

LOOPS = int(opt("--loops", 1)); ORBIT = float(opt("--orbit", 1)); ZOOM = float(opt("--zoom", 1.35)); NF = len(frames) * LOOPS; ts = []; un = []
if "--skeleton" in A:                                                  # a check picture of the joints over the front outline
    im = Image.fromarray(np.where(M.T[::-1, :, None], 90, 24).astype(np.uint8).repeat(3, 2))
    for n_, v in J.items():
        x_, z_ = int((v[0] + 0.5) * G), int(G - 1 - (v[2] + 0.5) * G); im.paste((255, 80, 80), (x_ - 3, z_ - 3, x_ + 4, z_ + 4))
    im.save(os.path.join(out, "_skeleton_front.png"))
for i in range(NF):
    T = pose(i % len(frames)); parts = [(bend(*T[n_]), b) for n_, b in BIT.items()]
    d, r, u_, f = cam(float(opt("--yaw0", 25)) + 360.0 * ORBIT * i / NF, float(opt("--elev", 8))); img, m, info = S.render(d, r, u_, f, parts=parts, zoom=ZOOM)
    ts.append(info["seconds"]); un.append(info["unseen_share"]); Image.fromarray(np.where(m[..., None], img, 24).astype(np.uint8)).save(os.path.join(out, "f%03d.png" % i))
    if i % 20 == 0: print("frame %d: %.2f s, unseen %.3f" % (i, info["seconds"], info["unseen_share"]), flush=True)
print("mean %.2f s per frame; surface no picture sees: mean %.2f %%, worst %.2f %%" % (np.mean(ts), 100 * np.mean(un), 100 * max(un)))
fps = "%.3f" % (1 / (ft * STEP)); mp4 = os.path.join(out, opt("--name", "rig") + ".mp4")
p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", fps, "-i", os.path.join(out, "f%03d.png"), "-vf", "fps=30", "-c:v", "libx264", "-profile:v", "main", "-level", "4.0",
                    "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4]); print("video", mp4, p.returncode, os.path.getsize(mp4))
