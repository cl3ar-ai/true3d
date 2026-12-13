# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""rig_fingers.py: a five-finger rig for a picture-built figure . The hand is too small in the body's own grid (a finger is 4 cells),
so each hand becomes ITS OWN object: cut from the model at the wrist, photographed alone from the 16 named angles, carved at full grid (a finger ~45 cells).
  python rig_fingers.py locate <body views dir>                       -> where to cut (world numbers for render_views.py --hand)
"""
import json, os, sys
import numpy as np, torch
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("SL_PAINT_ORDER", "01,02,08,03,07,09,13,16,10,12,04,06,14,15,05,11")
from true3d_core import True3D, DEV
import body_skel
A = sys.argv[1:]; opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d; verb = A[0]

def body(vdir):
    meta = json.load(open(os.path.join(vdir, "meta.json"))); S = True3D(vdir, "pool", list(range(len(meta["pool"]))), 512); return S, meta, body_skel.find(S)

def hand_cut(S, meta, K, side):
    """the flat cut above the wrist and the side plane, in grid cells and in world units"""
    G = S.G; arm = K["arm" + side]; az = arm.any(0).any(0).nonzero()[:, 0]; zh = int(az.min()); zcut = zh + int(round(0.125 * K["H"]))     # hand = 10.8 % of body height; cut a little into the forearm
    row = K["row" + side]; gap = int(row[zcut]); xs = arm[:, :, zh:zcut].any(1).any(1).nonzero()[:, 0]
    body_edge = int((S.solid & ~arm)[:, :, zh:zcut].any(1).any(1).nonzero()[:, 0].max()) if side == "L" else int((S.solid & ~arm)[:, :, zh:zcut].any(1).any(1).nonzero()[:, 0].min())
    c = np.array(meta["c"]); D = 2 * meta["R"]; w = lambda i: (i + 0.5) / G - 0.5
    return dict(side=side, zh=zh, zcut=zcut, gap_col_at_cut=gap, hand_x=(int(xs.min()), int(xs.max())), body_edge_col=body_edge,
                wrist_z_world=float(c[2] + w(zcut - 0.5) * D), side_x_world=float(c[0] + w(gap - 0.5) * D))

if verb == "locate":
    S, meta, K = body(os.path.abspath(A[1]))
    for side in ("L", "R"): print(json.dumps(hand_cut(S, meta, K, side)))


# ------------------------------------------------------------------ the hand: five fingers and their joints, from the hand's own solid
def hand(vdir):
    meta = json.load(open(os.path.join(vdir, "meta.json"))); S = True3D(vdir, "pool", list(range(len(meta["pool"]))), 512); return S, meta

def find_fingers(S, log=print):
    """Fingers hang down. Going up slice by slice, each fingertip is BORN as a new island; where two islands meet is the WEB between them.
    A finger = its island below its first web. Returns dict: fingers (list from thumb to little: tip, web centre, centreline, cells mask), palm normal, part grid."""
    from scipy.ndimage import label as cc
    G = S.G; sol = S.solid.cpu().numpy(); zs = np.where(sol.any((0, 1)))[0]; z0, z1 = int(zs.min()), int(zs.max())
    parent = {}; info = {}                                              # union-find over islands; info[root] = dict(birth z, cells so far, slices [(z, label mask id)])
    def root(a):
        while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
        return a
    prev = None; nid = 0; own = np.zeros(sol.shape, np.int32); events = []     # own[x,y,z] = island id of that cell (before any merge)
    for z in range(z0, z1 + 1):
        lab, n = cc(sol[:, :, z]); cur = np.zeros_like(lab)
        for k in range(1, n + 1):
            m = lab == k; size = int(m.sum())
            below = np.unique(prev[m]) if prev is not None else np.array([0]); below = sorted({root(b) for b in below if b > 0})
            if not below: nid += 1; parent[nid] = nid; info[nid] = dict(birth=z, cells=0, web=None); rid = nid
            else:
                rid = below[0]
                if len(below) > 1:
                    big = [b for b in below if info[b]["cells"] >= 400]                         # a web = two real islands meeting (specks do not count)
                    for b in below:
                        if len(big) > 1 and b in big and info[b]["web"] is None: info[b]["web"] = z; events.append((z, b))
                    for b in below[1:]: parent[b] = rid; info[rid]["cells"] += info[b]["cells"]
            info[rid]["cells"] += size; cur[m] = rid
            own[:, :, z][m] = rid if info[rid]["web"] is None else -1                             # after its web an island is palm
        prev = cur
    tips = sorted([(i, v) for i, v in info.items() if v["web"] is not None and (v["web"] - v["birth"]) >= 12], key=lambda t: t[1]["birth"])
    log("islands with a web: %s" % [(i, v["birth"], v["web"]) for i, v in tips])
    u = lambda c: (np.asarray(c, float) + 0.5) / G - 0.5; F = []
    for i, v in tips:
        m = own == i; idx = np.argwhere(m); zmin, zmax = idx[:, 2].min(), idx[:, 2].max()
        line = np.array([u(idx[idx[:, 2] == z].mean(0)) for z in range(zmin, zmax + 1)])           # centreline, tip first
        F.append(dict(id=i, tip=line[0], web=line[-1], line=line, mask=m, length=float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum()), cells=int(m.sum())))
    F = sorted(F, key=lambda f: -f["cells"])[:5]; assert len(F) == 5, "found %d fingers, need 5" % len(F)
    palm = sol & ~np.any([f["mask"] for f in F], 0); pc = u(np.argwhere(palm).mean(0))
    # the thumb: the finger whose web lies furthest from the line through the other webs (it leaves the hand at the side, higher up)
    webs = np.array([f["web"] for f in F]); best = None
    for t in range(5):
        o = np.delete(webs, t, 0); c = o.mean(0); _, _, vt = np.linalg.svd(o - c); d = webs[t] - c; off = np.linalg.norm(d - vt[0] * (d @ vt[0]))
        if best is None or off > best[0]: best = (off, t, vt[0], c)
    _, ti, axis, c4 = best; thumb = F[ti]; four = [f for k, f in enumerate(F) if k != ti]
    s = np.sign((thumb["web"] - c4) @ axis) or 1.0; four = sorted(four, key=lambda f: -s * ((f["web"] - c4) @ axis))             # index = nearest the thumb's side
    F = [thumb] + four; names = ["thumb", "index", "middle", "ring", "little"]
    for f, n_ in zip(F, names): f["name"] = n_
    # palm normal: the thin direction of the palm, pointing to the side the relaxed fingers lean toward
    P = u(np.argwhere(palm)[::7]); _, _, vt = np.linalg.svd(P - P.mean(0), full_matrices=False); n = vt[2]
    lean = sum((f["tip"] - f["web"]) @ n for f in four) + (thumb["tip"] - pc) @ n
    if lean < 0: n = -n
    for f in F: log("%-7s tip %s web %s length %.3f cells %d" % (f["name"], np.round(f["tip"], 3), np.round(f["web"], 3), f["length"], f["cells"]))
    log("palm centre %s, palm normal (toward the palm) %s" % (np.round(pc, 3), np.round(n, 3)))
    return dict(F=F, n=n, palm_centre=pc, sol=sol)

def finger_parts(S, H, log=print):
    """Joints on each finger's centreline and the part grid (bits). Four fingers: 3 bones (shares of the length from the tip 0.25 / 0.30 / rest); thumb: 2 bones."""
    G = S.G; part = np.ones((G, G, G), np.int32); bit = 2; bones = []; u = lambda c: (np.asarray(c, float) + 0.5) / G - 0.5
    P3z = None
    for f in H["F"]:
        line = f["line"]; seg = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]); L = seg[-1]
        cuts = [0.42] if f["name"] == "thumb" else [0.27, 0.58]                                  # joints at these shares of the length, from the tip
        at = lambda sh: line[int(np.argmin(np.abs(seg - sh * L)))]
        d = (line[0] - line[-1]); d /= np.linalg.norm(d)
        root = line[-1] - d * (0.10 * L)                                                          # the knuckle sits a little inside the palm, above the web
        joints = [root] + [at(sh) for sh in cuts[::-1]]                                           # from the palm outward
        idx = np.argwhere(f["mask"]); q = u(idx); along = np.array([np.argmin(np.abs(line[:, 2] - z)) for z in np.unique(q[:, 2])]); zmap = dict(zip(np.unique(q[:, 2]), seg[along] / L))
        share = np.array([zmap[z] for z in q[:, 2]])                                              # each cell's share of the length (by its slice), 0 at the tip
        edges = [1.01] + cuts[::-1] + [-0.01]; chain = []
        for k in range(len(joints)):
            sel = (share <= edges[k]) & (share > edges[k + 1]); c = idx[sel]; part[c[:, 0], c[:, 1], c[:, 2]] = bit
            chain.append(dict(bit=bit, joint=joints[k])); bit <<= 1
        if f["name"] == "thumb": ax = np.cross(d, (np.mean([g["web"] for g in H["F"][1:]], 0) - f["web"]))     # the thumb closes across the palm, toward the fingers' roots
        else: ax = np.cross(d, H["n"])                                                             # a finger curls toward the palm
        bones.append(dict(name=f["name"], chain=chain, axis=ax / np.linalg.norm(ax), dir=d, length=L))
    pt = torch.from_numpy(part).to(DEV); ax_ = torch.arange(G, device=DEV)
    P3 = torch.stack(torch.meshgrid(*(3 * [(ax_.float() + 0.5) / G - 0.5]), indexing="ij"), -1)
    for b in bones:                                                                               # joint balls belong to both neighbours
        prev = 1
        for k, c in enumerate(b["chain"]):
            rad = (0.085 if k == 0 else 0.06) * b["length"] / (0.30 if b["name"] != "thumb" else 0.45) * 0.30
            ball = ((P3 - torch.tensor(c["joint"], device=DEV, dtype=torch.float32)) ** 2).sum(-1) < rad ** 2
            pt[ball] |= torch.tensor(prev | c["bit"], dtype=torch.int32, device=DEV); prev = c["bit"]
    del P3; S.part = pt
    log("parts: %s" % {b["name"]: [c["bit"] for c in b["chain"]] for b in bones}); return bones

def rodrigues(axis, ang):
    k = np.asarray(axis, float); k = k / np.linalg.norm(k); K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]]); return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K

def finger_pose(bones, curl):
    """curl: dict finger name -> 0 (as built) .. 1 (closed). Returns [(R, joint at rest, joint posed, bit)] for every finger bone, in the hand's own units; the palm stays."""
    out = []
    for b in bones:
        a = float(curl.get(b["name"], 0.0)); angs = [0.95, 1.25] if b["name"] == "thumb" else [1.35, 1.55, 1.0]     # radians at full curl: knuckle, middle, last joint
        R = np.eye(3); jr_prev = None; jp_prev = None
        for k, c in enumerate(b["chain"]):
            Rk = rodrigues(b["axis"], a * angs[k]); jr = c["joint"]; jp = jr if k == 0 else R @ (jr - jr_prev) + jp_prev
            R = Rk @ R if k == 0 else (R @ rodrigues(b["axis"], a * angs[k]))                     # the bend axis turns with the finger
            out.append((R, jr, jp, c["bit"])); jr_prev, jp_prev = jr, jp
    return out

def bend(R, jr, jp):
    Rt = torch.tensor(R.T, device=DEV, dtype=torch.float32); a = torch.tensor(jp, device=DEV, dtype=torch.float32); b = torch.tensor(jr, device=DEV, dtype=torch.float32)
    return lambda q: (q - a) @ Rt.T + b

def cam(yaw, elev):
    import math
    y, e = math.radians(yaw), math.radians(elev); d = np.array([math.sin(y) * math.cos(e), -math.cos(y) * math.cos(e), math.sin(e)]); f = -d
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); return d, r, np.cross(r, f), f

if verb == "hand-check":                                                # python rig_fingers.py hand-check <hand views dir> <out dir>
    from PIL import Image
    S, meta = hand(os.path.abspath(A[1])); out = os.path.abspath(A[2]); os.makedirs(out, exist_ok=True); H = find_fingers(S); bones = finger_parts(S, H)
    PAL = np.array([[150, 150, 150]] + [[230, 80, 80], [240, 150, 60], [240, 210, 70], [150, 210, 80], [70, 200, 120], [60, 200, 200], [70, 150, 240], [120, 110, 240], [180, 100, 230],
                    [230, 100, 200], [240, 120, 140], [160, 220, 160], [120, 190, 230], [200, 180, 120]], np.uint8)
    tiles = []
    for yaw, elev in ((0, 0), (90, 0), (180, 0), (270, 0)):                                       # the parts, coloured, at rest
        d, r, u_, f = cam(yaw, elev); img, m, info = S.render(d, r, u_, f, res=512, want_depth=True); zc = np.nan_to_num(info["zc"])
        px = (np.arange(512) + 0.5) / 512 - 0.5; Y, X = np.meshgrid(px, px, indexing="ij"); q = X[..., None] * r + (-Y)[..., None] * u_ + zc[..., None] * f
        ijk = np.clip(((q + 0.5) * S.G).astype(int), 0, S.G - 1); p = S.part.cpu().numpy()[ijk[..., 0], ijk[..., 1], ijk[..., 2]]
        low = np.zeros(p.shape, int)
        for b_ in range(1, 15): low[(p & (1 << b_)) != 0] = b_
        tiles.append(np.where(m[..., None], (PAL[low] * 0.55 + img * 0.45).astype(np.uint8), 24))
    for curl in (0.0, 0.5, 1.0):                                                                  # all five fingers closing
        parts = [(lambda q: q, 1)] + [(bend(R, jr, jp), b_) for R, jr, jp, b_ in finger_pose(bones, {n_: curl for n_ in ("thumb", "index", "middle", "ring", "little")})]
        for yaw in (0, 250):
            d, r, u_, f = cam(yaw, 10); img, m, info = S.render(d, r, u_, f, res=512, parts=parts, zoom=1.15); tiles.append(np.where(m[..., None], img, 24).astype(np.uint8))
    sheet = Image.new("RGB", (5 * 512, 2 * 512))
    for i, t in enumerate(tiles): sheet.paste(Image.fromarray(t), ((i % 5) * 512, (i // 5) * 512))
    sheet.save(os.path.join(out, "hand_check.jpg"), quality=90); print("wrote", os.path.join(out, "hand_check.jpg"))


# ------------------------------------------------------------------ the whole figure with the rigged hand: body (nine parts) + the hand as its own object on the forearm
def body_parts(S, K):
    """the nine body parts as bits, as in rig_bvh.py"""
    G = S.G; J = K["J"]; ax = torch.arange(G, device=DEV); Z = ax[None, None, :].expand(G, G, G); H = K["H"]
    BIT = dict(torso=1, uarmL=2, uarmR=4, thighL=8, thighR=16, farmL=32, farmR=64, shinL=128, shinR=256); part = torch.ones((G, G, G), dtype=torch.int16, device=DEV)
    ze = {s: (J["elbow" + s][2] + 0.5) * G for s in "LR"}; zk = {s: (J["knee" + s][2] + 0.5) * G for s in "LR"}
    part[K["armL"] & (Z >= ze["L"])] = 2; part[K["armL"] & (Z < ze["L"])] = 32; part[K["armR"] & (Z >= ze["R"])] = 4; part[K["armR"] & (Z < ze["R"])] = 64
    part[K["legL"] & (Z >= zk["L"])] = 8; part[K["legL"] & (Z < zk["L"])] = 128; part[K["legR"] & (Z >= zk["R"])] = 16; part[K["legR"] & (Z < zk["R"])] = 256
    P3 = torch.stack(torch.meshgrid(*(3 * [(ax.float() + 0.5) / G - 0.5]), indexing="ij"), -1)
    for s_, b_ in (("L", 2), ("R", 4)):                                # (first test: a flap of the chest's side went up with the arm) the upper arm is only what lies round its bone
        a_ = torch.tensor(J["sh" + s_], device=DEV, dtype=torch.float32); e_ = torch.tensor(J["elbow" + s_], device=DEV, dtype=torch.float32); ab = e_ - a_
        zm = int((J["sh" + s_][2] * 0.45 + J["elbow" + s_][2] * 0.55 + 0.5) * G); r_arm = float(torch.sqrt(K["arm" + s_][:, :, zm].sum() / 3.14159)) / G
        tt = (((P3 - a_) * ab).sum(-1) / (ab * ab).sum()).clamp(-0.25, 1.0)[..., None]; dist = torch.linalg.norm(P3 - (a_ + tt * ab), dim=-1)
        inner = (P3[..., 0] < (a_ + tt * ab)[..., 0] - 0.6 * r_arm) if s_ == "L" else (P3[..., 0] > (a_ + tt * ab)[..., 0] + 0.6 * r_arm)     # only on the body's side of the bone (the outer muscle is arm)
        flap = (part == b_) & (dist > 1.25 * r_arm) & inner; part[flap] = 1
        cap = (part == 1) & (P3[..., 2] > float(e_[2])) & ((P3[..., 0] > float(a_[0]) + 0.3 * r_arm) if s_ == "L" else (P3[..., 0] < float(a_[0]) - 0.3 * r_arm))     # the shoulder's outer cap, above the armpit and outside the joint ball, was left on the torso and hung in the air when the arm went up
        part[cap] = b_; print("upper arm %s: %d cells of the shoulder cap given to the arm" % (s_, int(cap.sum())), flush=True); print("upper arm %s: radius %.4f, %d cells given back to the torso" % (s_, r_arm, int(flap.sum())), flush=True)
    for jn, bits, rad in (("shL", 1 | 2, 0.035), ("shR", 1 | 4, 0.035), ("hipL", 1 | 8, 0.045), ("hipR", 1 | 16, 0.045), ("elbowL", 2 | 32, 0.028), ("elbowR", 4 | 64, 0.028), ("kneeL", 8 | 128, 0.034), ("kneeR", 16 | 256, 0.034)):
        ball = ((P3 - torch.tensor(J[jn], device=DEV, dtype=torch.float32)) ** 2).sum(-1) < (rad * (H / G) / 0.9) ** 2
        part[ball] |= torch.tensor(bits, dtype=torch.int16, device=DEV)
    del P3; S.part = part; return BIT

if verb == "anim":                 # python rig_fingers.py anim <body views dir> <left hand views dir> <out dir> [--frames 132] [--fps 24] [--yaw 20] [--elev 6] [--zoom 1.25] [--only k]
    import math, subprocess
    from PIL import Image, ImageDraw, ImageFont
    bdir, hdir, out = (os.path.abspath(x) for x in A[1:4]); os.makedirs(out, exist_ok=True)
    NF = int(opt("--frames", 132)); FPS = opt("--fps", "24"); ZB = float(opt("--zoom", 1.25)); YAW = float(opt("--yaw", 20)); ELEV = float(opt("--elev", 6))
    SB, mb, K = body(bdir); cut = hand_cut(SB, mb, K, "L"); G = SB.G; J = K["J"]
    axz = torch.arange(G, device=DEV)[None, None, :].expand(G, G, G); sol = SB.solid.clone(); gone = K["armL"] & (axz < cut["zcut"]); sol[gone] = False; SB.set_solid(sol)     # the body's own coarse left hand is removed
    SH, mh = hand(hdir); cb, Db = np.array(mb["c"]), 2 * mb["R"]; ch, Dh = np.array(mh["c"]), 2 * mh["R"]
    k_ = int(math.ceil(Db / Dh)) | 1; fat = torch.nn.functional.max_pool3d(SH.solid[None, None].float(), 2 * k_ + 1, 1, k_)[0, 0] > 0     # the fine hand, grown by one body cell
    ax_ = torch.arange(G, device=DEV); xb = (ax_.float() + 0.5) / G - 0.5; lo = int(cut["gap_col_at_cut"]) - 20
    Pb = torch.stack(torch.meshgrid(xb[lo:], xb, xb[:cut["zcut"]], indexing="ij"), -1) * Db + torch.tensor(cb, device=DEV, dtype=torch.float32)
    ih = (((Pb - torch.tensor(ch, device=DEV, dtype=torch.float32)) / Dh + 0.5) * G).floor().long(); okh = ((ih >= 0) & (ih < G)).all(-1); ih.clamp_(0, G - 1)
    inh = okh & fat[ih[..., 0], ih[..., 1], ih[..., 2]]; more = sol[lo:, :, :cut["zcut"]] & inh; sol[lo:, :, :cut["zcut"]][more] = False; SB.set_solid(sol); del Pb, ih, fat
    print("body: %d cells of the coarse left hand removed below z %d, %d more where the fine hand lies" % (int(gone.sum()), cut["zcut"], int(more.sum())), flush=True); BIT = body_parts(SB, K)
    Hh = find_fingers(SH); bones = finger_parts(SH, Hh); RES = SB.res; sb = Db * ZB / RES            # one body pixel, world units
    res_h = int(math.ceil(Dh * 1.45 / sb / 2) * 2); zh = res_h * sb / Dh; print("hand in the body picture: %d px canvas, zoom %.3f (same pixel size as the body)" % (res_h, zh), flush=True)
    sm = lambda x: max(0.0, min(1.0, x)) ** 2 * (3 - 2 * max(0.0, min(1.0, x)))
    Ry = lambda deg: rodrigues((0, 1, 0), math.radians(deg)); Rz = lambda deg: rodrigues((0, 0, 1), math.radians(deg))
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22); ts = []
    ORDER5 = ["little", "ring", "middle", "index", "thumb"]
    def curls(t):                                                       # t in seconds: fingers close one after another, hold a fist, open one after another, then all together twice
        c = {}
        for i, n_ in enumerate(ORDER5):
            close = sm((t - 1.2 - 0.22 * i) / 0.35); opening = sm((t - 2.7 - 0.22 * (4 - i)) / 0.35); fast = 0.5 - 0.5 * math.cos(2 * math.pi * sm((t - 4.0) / 1.0) * 2)
            c[n_] = max(0.0, close - opening) if t < 4.0 else fast
        return c
    frames = [int(opt("--only"))] if opt("--only") else range(NF)
    for i in frames:
        t = i / float(FPS); up = sm(t / 1.0) * (1 - sm((t - 5.0) / 0.5))                                                # the arm goes up in the first second, down in the last half
        Ru = Ry(-95 * up); Rf = Rz(-108 * up) @ Ry(-175 * up)                                                             # upper arm out to the side; forearm up, palm turned to the front
        T = {n_: (np.eye(3), J["pelvis"], J["pelvis"]) for n_ in BIT}
        T["uarmL"] = (Ru, J["shL"], J["shL"]); elbow_p = Ru @ (J["elbowL"] - J["shL"]) + J["shL"]; T["farmL"] = (Rf, J["elbowL"], elbow_p)
        d, r, u_, f = cam(YAW, ELEV); parts = [(bend(*T[n_]), b) for n_, b in BIT.items()]
        img, m, info = SB.render(d, r, u_, f, parts=parts, zoom=ZB, want_depth=True); ts.append(info["seconds"]); zb = np.where(m, info["zc"] * Db, np.inf)
        # the hand rides the forearm: draw it from the camera turned back by the forearm's turn, then put it where the forearm carries it
        r2, u2, f2, d2 = Rf.T @ r, Rf.T @ u_, Rf.T @ f, Rf.T @ d; hp = [(lambda q: q, 1)] + [(bend(R, jr, jp), b_) for R, jr, jp, b_ in finger_pose(bones, curls(t))]
        Jr = cb + J["elbowL"] * Db; Jp = cb + elbow_p * Db                                                                # the elbow, world, at rest and posed
        hi, hm, hinfo = SH.render(d2, r2, u2, f2, res=res_h, parts=hp, zoom=zh, want_depth=True)
        off = lambda a2, a: (ch - Jr) @ a2 + (Jp - cb) @ a; ox, oy, oz = off(r2, r), off(u2, u_), off(f2, f)
        x0 = int(round(RES / 2 + ox / sb - res_h / 2)); y0 = int(round(RES / 2 - oy / sb - res_h / 2)); zh_w = np.where(hm, hinfo["zc"] * Dh + oz, np.inf)
        frame = np.where(m[..., None], img, 24).astype(np.uint8)
        if os.environ.get("RF_DEBUG"):
            Image.fromarray(np.where(hm[..., None], hi, 24).astype(np.uint8)).resize((688, 688), Image.NEAREST).save(os.path.join(out, "dbg_hand_%03d.png" % i))
            Image.fromarray(frame[max(0, y0):y0 + res_h, max(0, x0):x0 + res_h]).resize((688, 688), Image.NEAREST).save(os.path.join(out, "dbg_body_%03d.png" % i)); print("dbg offsets px", x0, y0, "oz", oz, flush=True)
        ys, xs = max(0, y0), max(0, x0); ye, xe = min(RES, y0 + res_h), min(RES, x0 + res_h)
        if ye > ys and xe > xs:
            sub = (slice(ys - y0, ye - y0), slice(xs - x0, xe - x0)); near = zh_w[sub] < zb[ys:ye, xs:xe]
            frame[ys:ye, xs:xe][near] = hi[sub][near]
        ci, cm, _ = SH.render(d2, r2, u2, f2, res=384, parts=hp, zoom=1.3)                                                  # the same hand, close, in the corner
        im = Image.fromarray(frame); inset = Image.fromarray(np.where(cm[..., None], ci, 24).astype(np.uint8)); im.paste(inset, (RES - 384 - 16, RES - 384 - 16))
        dr = ImageDraw.Draw(im); dr.rectangle((RES - 384 - 16, RES - 384 - 16, RES - 17, RES - 17), outline=(90, 96, 110), width=2); dr.text((RES - 384 - 6, RES - 384 - 12), "left hand, close", font=font, fill=(170, 176, 190))
        im.save(os.path.join(out, "f%03d.png" % i))
        if i % 12 == 0: print("frame %d: body %.2f s" % (i, info["seconds"]), flush=True)
    if not opt("--only"):
        mp4 = os.path.join(out, opt("--name", "finger_rig") + ".mp4")
        p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", FPS, "-i", os.path.join(out, "f%03d.png"), "-vf", "fps=30", "-c:v", "libx264", "-profile:v", "main", "-level", "4.0",
                            "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4]); print("mean body %.2f s per frame; video %s %d %d" % (np.mean(ts), mp4, p.returncode, os.path.getsize(mp4)))
