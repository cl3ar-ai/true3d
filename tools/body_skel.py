# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""body_skel.py: the skeleton of a standing figure, read from its own solid (A-pose, facing front). The same block as in rig_bvh.py (2026-12-09), as a function.
find(S) -> dict: J (joints, units of the sphere diameter), masks armL armR legL legR (grid, bool), z0 zc za H cx (cells), rowL rowR (gap column per height)."""
import numpy as np, torch
from true3d_core import DEV


def find(S):
    sol = S.solid; G = S.G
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
    return dict(J=J, armL=armL, armR=armR, legL=legL, legR=legR, z0=int(z0), zc=int(zc), za=int(za), H=int(H), cx=int(cx), rowL=rowL, rowR=rowR)


def parts(S, K, log=print):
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
        part[cap] = b_; log("upper arm %s: %d cells of the shoulder cap given to the arm" % (s_, int(cap.sum()))); log("upper arm %s: radius %.4f, %d cells given back to the torso" % (s_, r_arm, int(flap.sum())))
    for jn, bits, rad in (("shL", 1 | 2, 0.035), ("shR", 1 | 4, 0.035), ("hipL", 1 | 8, 0.045), ("hipR", 1 | 16, 0.045), ("elbowL", 2 | 32, 0.028), ("elbowR", 4 | 64, 0.028), ("kneeL", 8 | 128, 0.034), ("kneeR", 16 | 256, 0.034)):
        ball = ((P3 - torch.tensor(J[jn], device=DEV, dtype=torch.float32)) ** 2).sum(-1) < (rad * (H / G) / 0.9) ** 2
        part[ball] |= torch.tensor(bits, dtype=torch.int16, device=DEV)
    del P3; S.part = part; return BIT
