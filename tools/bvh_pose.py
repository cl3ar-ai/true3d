# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""bvh_pose.py: the motion-file half of rig_bvh.py as a module (same maths, cut out so other rigs can use it).
Motion(bvh, J, step).pose(k) -> {part: (turn, joint at rest, joint posed)} for the nine body parts; .speed = mean walking speed in our units per second."""
import math, os
import numpy as np
nz = lambda v: v / np.linalg.norm(v)
def read_bvh(path):
    names, parent, offset, chans, stack, tok = [], [], [], [], [], open(path).read().split(); i = 0
    while tok[i] != "MOTION":
        t = tok[i]
        if t in ("ROOT", "JOINT"): names.append(tok[i + 1]); parent.append(stack[-1] if stack else -1); i += 2
        elif t == "End": names.append(names[stack[-1]] + "_end"); parent.append(stack[-1]); chans.append([]); i += 2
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
def swing(a, b):                                                       # the shortest turn that takes direction a to direction b
    a, b = nz(a), nz(b); v = np.cross(a, b); s = np.linalg.norm(v); c = a @ b
    if s < 1e-8: return np.eye(3)
    k = v / s; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]]); return np.eye(3) + s * K + (1 - c) * K @ K
BONES = [("uarmL", "torso", "shL", "elbowL", "LeftArm", "LeftForeArm"), ("farmL", "uarmL", "elbowL", "wristL", "LeftForeArm", "LeftHand"),
         ("uarmR", "torso", "shR", "elbowR", "RightArm", "RightForeArm"), ("farmR", "uarmR", "elbowR", "wristR", "RightForeArm", "RightHand"),
         ("thighL", "torso", "hipL", "kneeL", "LeftUpLeg", "LeftLeg"), ("shinL", "thighL", "kneeL", "ankleL", "LeftLeg", "LeftFoot"),
         ("thighR", "torso", "hipR", "kneeR", "RightUpLeg", "RightLeg"), ("shinR", "thighR", "kneeR", "ankleR", "RightLeg", "RightFoot")]
class Motion:
    def __init__(self, bvh, J, step=5, log=print):
        names, parent, offset, chans, data, ft = read_bvh(bvh); self.J = J; self.ft = ft; self.step = step; frames = list(range(0, data.shape[0], step)); self.n = len(frames); self.fps = 1 / (ft * step)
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
        self.POS = POS = [fk(data[f]) for f in frames]; up = np.array([0, 1.0, 0])
        left0 = np.mean([p["LeftUpLeg"] - p["RightUpLeg"] for p in POS], 0); left0 -= up * (left0 @ up); left0 /= np.linalg.norm(left0); fwd0 = np.cross(left0, up)
        self.to_ours = to_ours = lambda v: np.array([v @ left0, -(v @ fwd0), v @ up])        # motion file axes -> ours: x = the figure's left, y = back, z = up
        bleg = np.mean([np.linalg.norm(p["LeftLeg"] - p["LeftUpLeg"]) + np.linalg.norm(p["LeftFoot"] - p["LeftLeg"]) for p in POS])
        oleg = np.linalg.norm(J["kneeL"] - J["hipL"]) + np.linalg.norm(J["ankleL"] - J["kneeL"]); hy = np.array([p["Hips"][1] for p in POS]); self.bob = (hy - np.median(hy)) * oleg / bleg
        hz = np.array([[p["Hips"][0], p["Hips"][2]] for p in POS]); self.speed = float(np.linalg.norm(hz[-1] - hz[0]) / ((self.n - 1) / self.fps) * oleg / bleg)
        self.LOCAL = [{b[0]: self.torso(p).T @ to_ours(p[b[5]] - p[b[4]]) for b in BONES} for p in POS]
        self.USUAL = {b[0]: nz(np.mean([nz(l[b[0]]) for l in self.LOCAL], 0)) for b in BONES}
        log("motion: %s, %d frames used (every %d of %d), %.1f fps; walking speed %.3f of our units a second" % (os.path.basename(bvh), self.n, step, data.shape[0], self.fps, self.speed))
    def torso(self, p):
        t = self.to_ours; z = nz(t(p["Neck"] - p["Hips"])); x = t((p["LeftUpLeg"] - p["RightUpLeg"]) + (p["LeftArm"] - p["RightArm"])); x = nz(x - z * (x @ z)); return np.stack([x, np.cross(z, x), z], 1)
    def pose(self, k):
        p = self.POS[k]; J = self.J; Rt = self.torso(p); T = {"torso": (Rt, J["pelvis"], J["pelvis"] + np.array([0, 0, self.bob[k]]))}
        for name, par, j0, j1, b0, b1 in BONES:                       # each bone keeps OUR rest direction and takes only the file bone's turn away from its usual direction
            Rp, pr, pp = T[par]; d_rest = J[j1] - J[j0]; R = swing(Rp @ d_rest, Rt @ swing(self.USUAL[name], self.LOCAL[k][name]) @ d_rest) @ Rp
            T[name] = (R, J[j0], Rp @ (J[j0] - pr) + pp)
        return T
