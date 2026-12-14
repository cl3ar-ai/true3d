# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""test_rig.py: CPU checks for the rig maths of True 3D. No graphics card, no Blender, no pictures needed.

Run:  python tests/test_rig.py        (plain runner at the bottom; needs numpy, torch, scipy)
  or  python -m pytest tests/test_rig.py -q
The tools folder is found from this file's place in the repository (../tools), or from the TRUE3D_TOOLS variable.

Covers tools/bvh_pose.py (motion file reading, joint transforms, Motion.pose), the same maths inside tools/rig_bvh.py
(taken out of its source text, because that file runs a whole render when imported) and tools/body_skel.py (skeleton
finder and the nine parts, on a small stick figure made of boxes, grid 128).
A check marked @known_defect states what SHOULD hold. While the defect is still there the plain runner reports it
without failing, and pytest shows it as an expected failure."""
import ast, atexit, functools, math, os, sys, tempfile, time, traceback, types, warnings
from pathlib import Path
import numpy as np


def _tools_dir():
    if os.environ.get("TRUE3D_TOOLS"): return Path(os.environ["TRUE3D_TOOLS"])
    for p in Path(__file__).resolve().parents:
        if (p / "tools" / "bvh_pose.py").exists(): return p / "tools"
    raise SystemExit("tools/bvh_pose.py not found; set TRUE3D_TOOLS")


TOOLS = _tools_dir()
sys.path.insert(0, str(TOOLS))
import bvh_pose as B

def known_defect(why):
    def deco(fn):
        @functools.wraps(fn)
        def run():
            try: fn()
            except Exception:
                if "pytest" in sys.modules and hasattr(sys.modules["pytest"], "xfail"): sys.modules["pytest"].xfail(why)
                raise
        run._known = why; return run
    return deco
def close(a, b, tol=1e-9): return np.allclose(np.asarray(a, float), np.asarray(b, float), atol=tol)
def is_turn(R): return close(R @ R.T, np.eye(3), 1e-9) and abs(np.linalg.det(R) - 1) < 1e-9

# ---------------------------------------------------------------- a tiny motion file, written by hand
# Y is up, the figure faces +Z, its left is +X. Hips carry 6 channels, every other joint 3 (Z X Y), as in the common free files.
def _chain(names, offs, ind=1):
    """nested JOINT blocks: names[0] holds names[1] ... the last one gets an End Site"""
    t = "\t" * ind; n, o = names[0], offs[0]
    s = "%sJOINT %s\n%s{\n%s\tOFFSET %g %g %g\n%s\tCHANNELS 3 Zrotation Xrotation Yrotation\n" % (t, n, t, t, o[0], o[1], o[2], t)
    if len(names) > 1: s += _chain(names[1:], offs[1:], ind + 1)
    else: s += "%s\tEnd Site\n%s\t{\n%s\t\tOFFSET 0 1 0\n%s\t}\n" % (t, t, t, t)
    return s + "%s}\n" % t
JOINTS = ["Hips", "Spine", "Neck", "LeftArm", "LeftForeArm", "LeftHand", "RightArm", "RightForeArm", "RightHand",
          "LeftUpLeg", "LeftLeg", "LeftFoot", "RightUpLeg", "RightLeg", "RightFoot"]
def make_bvh(frames, frame_time=0.1):
    h = "HIERARCHY\nROOT Hips\n{\n\tOFFSET 0 10 0\n\tCHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation\n"
    h += _chain(["Spine", "Neck"], [(0, 2, 0), (0, 4, 0)])
    # the arms hang from the Spine in real files; here from the Hips with the shoulder's full offset: same positions at rest
    h += _chain(["LeftArm", "LeftForeArm", "LeftHand"], [(2, 6, 0), (0, -3, 0), (0, -3, 0)])
    h += _chain(["RightArm", "RightForeArm", "RightHand"], [(-2, 6, 0), (0, -3, 0), (0, -3, 0)])
    h += _chain(["LeftUpLeg", "LeftLeg", "LeftFoot"], [(1, 0, 0), (0, -5, 0), (0, -5, 0)])
    h += _chain(["RightUpLeg", "RightLeg", "RightFoot"], [(-1, 0, 0), (0, -5, 0), (0, -5, 0)])
    h += "}\nMOTION\nFrames: %d\nFrame Time: %g\n" % (len(frames), frame_time)
    rows = []
    for f in frames:
        row = list(f.get("pos", (0, 10, 0)))
        for j in JOINTS: row += list(f.get(j, (0, 0, 0)))
        rows.append(" ".join("%g" % v for v in row))
    return h + "\n".join(rows) + "\n"
_tmp = []
@atexit.register
def _clean():
    for p in _tmp:
        try: os.remove(p)
        except OSError: pass
def bvh_file(frames, frame_time=0.1):
    fd, p = tempfile.mkstemp(suffix=".bvh", prefix="true3d_rig_"); os.write(fd, make_bvh(frames, frame_time).encode()); os.close(fd); _tmp.append(p); return p
# our figure at rest, in our axes (x = its left, y = back, z = up); a different size and stance than the file's on purpose
OURS = {k: np.array(v, float) for k, v in dict(pelvis=(0, 0, 0), shL=(.10, 0, .30), elbowL=(.16, 0, .16), wristL=(.22, 0, .02), shR=(-.10, 0, .30), elbowR=(-.16, 0, .16),
        wristR=(-.22, 0, .02), hipL=(.05, 0, -.02), kneeL=(.06, 0, -.22), ankleL=(.07, 0, -.42), hipR=(-.05, 0, -.02), kneeR=(-.06, 0, -.22), ankleR=(-.07, 0, -.42)).items()}
quiet = lambda *a: None

# ---------------------------------------------------------------- 1. reading the file
def test_read_bvh_shape():
    names, parent, offset, chans, data, ft = B.read_bvh(bvh_file([{}, {"LeftArm": (30, 0, 0)}], 0.05))
    assert len(names) == 20 == len(parent) == len(chans) and offset.shape == (20, 3)          # 15 joints + 5 end sites
    assert names[0] == "Hips" and parent[0] == -1 and names[:4] == ["Hips", "Spine", "Neck", "Neck_end"]
    assert parent[names.index("Neck")] == names.index("Spine") and parent[names.index("LeftArm")] == 0 and parent[names.index("LeftHand_end")] == names.index("LeftHand")
    assert chans[0] == ["Xposition", "Yposition", "Zposition", "Zrotation", "Xrotation", "Yrotation"] and chans[names.index("Neck_end")] == []
    assert sum(len(c) for c in chans) == 48 == data.shape[1] and data.shape[0] == 2 and ft == 0.05
    assert close(offset[names.index("LeftForeArm")], [0, -3, 0]) and close(offset[names.index("Neck_end")], [0, 1, 0])
    assert data[1, 6 + 3 * (JOINTS.index("LeftArm") - 1) + 0] == 30.0

def test_read_bvh_one_line_and_crlf():
    """white space does not matter: the same file on one line and with Windows line ends reads the same"""
    t = make_bvh([{}, {"pos": (1, 11, 2)}]); a = B.read_bvh(bvh_file([{}, {"pos": (1, 11, 2)}]))
    for txt in (" ".join(t.split()), t.replace("\n", "\r\n")):
        fd, p = tempfile.mkstemp(suffix=".bvh", prefix="true3d_rig_"); os.write(fd, txt.encode()); os.close(fd); _tmp.append(p); b = B.read_bvh(p)
        assert a[0] == b[0] and a[1] == b[1] and close(a[2], b[2]) and a[3] == b[3] and close(a[4], b[4]) and a[5] == b[5]

# ---------------------------------------------------------------- 2. turns
def test_rot_axes():
    assert close(B.rot("Z", 90) @ [1, 0, 0], [0, 1, 0]) and close(B.rot("X", 90) @ [0, 1, 0], [0, 0, 1]) and close(B.rot("Y", 90) @ [0, 0, 1], [1, 0, 0])   # right-handed
    for a in "XYZ":
        for d in (0, 17, -133, 360): assert is_turn(B.rot(a, d))
        assert close(B.rot(a, 0), np.eye(3)) and close(B.rot(a, 40) @ B.rot(a, -40), np.eye(3)) and close(B.rot(a, 20) @ B.rot(a, 25), B.rot(a, 45))

def test_swing():
    rng = np.random.default_rng(3)
    for _ in range(200):
        a, b = rng.normal(size=3), rng.normal(size=3); R = B.swing(a, b)
        assert is_turn(R) and close(R @ B.nz(a), B.nz(b), 1e-9)
        ang = math.degrees(math.acos(np.clip((np.trace(R) - 1) / 2, -1, 1))); want = math.degrees(math.acos(np.clip(B.nz(a) @ B.nz(b), -1, 1)))
        assert abs(ang - want) < 1e-5                                     # the SHORTEST turn: its angle is the angle between the two directions
        axis = np.cross(a, b); assert close(R @ axis, axis, 1e-9)          # and it turns round the direction square to both
    assert close(B.swing([0, 0, 2.0], [0, 0, 5.0]), np.eye(3))            # same direction, other length: no turn
    assert close(B.swing([1.0, 0, 0], [0, 1.0, 0]), B.rot("Z", 90))

@known_defect("bvh_pose.py line 25 (rig_bvh.py line 126): swing(a, -a) returns no turn at all; opposite directions need a half turn")
def test_swing_opposite():
    R = B.swing(np.array([0, 0, 1.0]), np.array([0, 0, -1.0])); assert close(R @ [0, 0, 1.0], [0, 0, -1.0])

# ---------------------------------------------------------------- 3. joint positions per frame (forward kinematics)
def test_fk_rest():
    m = B.Motion(bvh_file([{}, {}, {}]), OURS, step=1, log=quiet); p = m.POS[0]
    want = dict(Hips=(0, 10, 0), Spine=(0, 12, 0), Neck=(0, 16, 0), Neck_end=(0, 17, 0), LeftArm=(2, 16, 0), LeftForeArm=(2, 13, 0), LeftHand=(2, 10, 0),
                RightHand=(-2, 10, 0), LeftUpLeg=(1, 10, 0), LeftLeg=(1, 5, 0), LeftFoot=(1, 0, 0), RightFoot=(-1, 0, 0), RightFoot_end=(-1, 1, 0))
    for k, v in want.items(): assert close(p[k], v), (k, p[k])
    assert len(p) == 20 and m.n == 3 and abs(m.fps - 10) < 1e-12

def test_fk_turns_and_order():
    fr = [{}, {"Hips": (90, 0, 0)}, {"LeftArm": (90, 0, 0), "LeftForeArm": (0, 90, 0)}, {"LeftUpLeg": (90, 90, 0)}, {"pos": (3, 12, 5), "Hips": (0, 0, 90)}]
    m = B.Motion(bvh_file(fr), OURS, step=1, log=quiet); P = m.POS
    assert close(P[1]["LeftUpLeg"], [0, 11, 0]) and close(P[1]["LeftFoot"], [10, 11, 0]) and close(P[1]["Neck"], [-6, 10, 0])      # the whole figure a quarter turn round Z
    assert close(P[2]["LeftForeArm"], [5, 16, 0])                                                                                # arm raised to the side
    assert close(P[2]["LeftHand"], np.array([5, 16, 0]) + B.rot("Z", 90) @ B.rot("X", 90) @ [0, -3, 0])                           # the child's turn comes after the parent's
    assert close(P[3]["LeftLeg"], np.array([1, 10, 0]) + B.rot("Z", 90) @ B.rot("X", 90) @ [0, -5, 0])                            # channels in the file's order: Z first, then X
    assert not close(P[3]["LeftLeg"], np.array([1, 10, 0]) + B.rot("X", 90) @ B.rot("Z", 90) @ [0, -5, 0])
    assert close(P[4]["Hips"], [3, 12, 5]) and close(P[4]["LeftUpLeg"], [3, 12, 4])                                              # position channels replace the root's offset
    for p in P:                                                                                                                  # bones never change length
        assert abs(np.linalg.norm(p["LeftLeg"] - p["LeftUpLeg"]) - 5) < 1e-9 and abs(np.linalg.norm(p["LeftHand"] - p["LeftForeArm"]) - 3) < 1e-9

def test_step_picks_frames():
    m = B.Motion(bvh_file([{"pos": (0, 10, i)} for i in range(11)]), OURS, step=5, log=quiet)
    assert m.n == 3 and [round(float(p["Hips"][2])) for p in m.POS] == [0, 5, 10] and abs(m.fps - 2) < 1e-12

# ---------------------------------------------------------------- 4. axes, speed, bob
def test_axes_speed_bob():
    m = B.Motion(bvh_file([{"pos": (0, 10, 0)}, {"pos": (0, 11, 2)}, {"pos": (0, 10, 4)}]), OURS, step=1, log=quiet)
    assert close(m.to_ours(np.array([1.0, 0, 0])), [1, 0, 0]) and close(m.to_ours(np.array([0, 1.0, 0])), [0, 0, 1]) and close(m.to_ours(np.array([0, 0, 1.0])), [0, -1, 0])   # left, up, front -> x, z, -y
    oleg = np.linalg.norm(OURS["kneeL"] - OURS["hipL"]) + np.linalg.norm(OURS["ankleL"] - OURS["kneeL"]); k = oleg / 10.0
    assert abs(m.speed - 20 * k) < 1e-9                       # 4 file units in 0.2 s, scaled by leg length
    assert close(m.bob, np.array([0, 1, 0]) * k)
    for p in m.POS: assert close(m.torso(p), np.eye(3))        # upright and facing front: the torso has no turn

def test_axes_follow_the_files_facing():
    """a figure that faces +X in the file (a quarter turn round the up axis) gives the same poses as one that faces +Z"""
    a = B.Motion(bvh_file([{"LeftArm": (-20, 0, 0)}, {}, {"LeftArm": (20, 0, 0)}]), OURS, step=1, log=quiet)
    b = B.Motion(bvh_file([{"Hips": (0, 0, 90), "LeftArm": (-20, 0, 0)}, {"Hips": (0, 0, 90)}, {"Hips": (0, 0, 90), "LeftArm": (20, 0, 0)}]), OURS, step=1, log=quiet)
    assert close(b.to_ours(np.array([0, 0, -1.0])), [1, 0, 0])
    for k in range(3):
        Ta, Tb = a.pose(k), b.pose(k)
        for n in Ta: assert close(Ta[n][0], Tb[n][0], 1e-9) and close(Ta[n][2], Tb[n][2], 1e-9), n

@known_defect("bvh_pose.py line 50: with one frame used (a one-frame file, or step >= the frame count) the speed is 0/0 = nan and numpy only warns")
def test_speed_one_frame():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore"); m = B.Motion(bvh_file([{}, {}]), OURS, step=5, log=quiet)
    assert m.n == 1 and math.isfinite(m.speed)

# ---------------------------------------------------------------- 5. pose: our bones follow the file's bones
def _check_pose(m, T):
    assert set(T) == {"torso"} | {b[0] for b in B.BONES}
    for name, par, j0, j1, b0, b1 in B.BONES:
        R, jr, jp = T[name]; Rp, pr, pp = T[par]
        assert is_turn(R) and close(jr, OURS[j0])
        assert close(jp, Rp @ (OURS[j0] - pr) + pp)                                # the joint sits where the parent carries it: the joint does not open
    for up_, lo in (("uarmL", "farmL"), ("uarmR", "farmR"), ("thighL", "shinL"), ("thighR", "shinR")):
        j0, j1 = [(b[2], b[3]) for b in B.BONES if b[0] == up_][0]
        assert abs(np.linalg.norm(T[lo][2] - T[up_][2]) - np.linalg.norm(OURS[j1] - OURS[j0])) < 1e-9      # our bone keeps its own length

def test_pose_still_clip_is_rest():
    m = B.Motion(bvh_file([{}, {}, {}]), OURS, step=1, log=quiet)
    for k in range(3):
        T = m.pose(k); _check_pose(m, T)
        for n, (R, jr, jp) in T.items(): assert close(R, np.eye(3)) and close(jr, jp), n       # nothing moves: every part stays where it is, in OUR rest pose

def test_pose_arm_swing():
    m = B.Motion(bvh_file([{"LeftArm": (0, -30, 0)}, {}, {"LeftArm": (0, 30, 0)}]), OURS, step=1, log=quiet)       # the left arm swings 30 degrees each way round the left-right axis
    assert close(m.USUAL["uarmL"], [0, 0, -1], 1e-9)                                # its usual direction in the clip: straight down
    for k, deg in ((0, -30), (1, 0), (2, 30)):
        T = m.pose(k); _check_pose(m, T); R = T["uarmL"][0]
        d = OURS["elbowL"] - OURS["shL"]
        assert close(R @ d, B.rot("X", deg) @ d, 1e-9), (k, R)                      # our arm's direction takes the same turn, away from OUR rest direction (which is not straight down)
        assert close(R, B.swing(d, B.rot("X", deg) @ d), 1e-9)                      # by the shortest turn (no twist round the bone)
        assert close(T["farmL"][2], OURS["shL"] + R @ d)
        assert close(T["farmL"][0], R, 1e-9)                                        # the forearm did not bend at the elbow: it rides with the upper arm
        for n in ("torso", "uarmR", "farmR", "thighL", "shinL", "thighR", "shinR"): assert close(T[n][0], np.eye(3)), n

def test_pose_knee_bend_and_bob():
    fr = [{"pos": (0, 10, 0)}, {"pos": (0, 10.5, 0), "RightLeg": (0, 40, 0)}, {"pos": (0, 10, 0), "RightLeg": (0, 80, 0)}]
    m = B.Motion(bvh_file(fr), OURS, step=1, log=quiet); k = float(np.linalg.norm(OURS["kneeL"] - OURS["hipL"]) + np.linalg.norm(OURS["ankleL"] - OURS["kneeL"])) / 10
    T = m.pose(1); _check_pose(m, T)
    assert close(T["torso"][2], [0, 0, 0.5 * k]) and close(T["thighR"][2], OURS["hipR"] + [0, 0, 0.5 * k])        # the whole figure rides up with the hips
    assert close(T["thighR"][0], np.eye(3)) and close(T["shinR"][0], np.eye(3), 1e-9)                             # frame 1 is the shin's usual direction
    d0 = OURS["ankleR"] - OURS["kneeR"]
    for kk, deg in ((0, -40), (2, 40)): assert close(m.pose(kk)["shinR"][0] @ d0, B.rot("X", deg) @ d0, 1e-9)
    d = m.pose(2)["shinR"][0] @ (OURS["ankleR"] - OURS["kneeR"]); assert d[1] > 0                                  # knee bent: the foot goes BACK (our +y)

def test_pose_torso_lean_carries_all():
    m = B.Motion(bvh_file([{"Hips": (0, 0, 0)}, {"Hips": (20, 0, 0)}, {"Hips": (-20, 0, 0)}]), OURS, step=1, log=quiet)
    T = m.pose(1); _check_pose(m, T); Rt = T["torso"][0]
    assert is_turn(Rt) and close(Rt, B.rot("Y", -20), 1e-9)                         # a lean round the file's front axis = a turn round our back axis, other sense
    for n in T: assert close(T[n][0], Rt, 1e-9), n                                  # limbs that do not move in the hips' frame turn with the torso, as one rigid body
    assert close(T["uarmL"][2], Rt @ OURS["shL"])

# ---------------------------------------------------------------- 6. rig_bvh.py holds the same maths (read from its text: importing it starts a render)
def _from_rig():
    tree = ast.parse((TOOLS / "rig_bvh.py").read_text(encoding="utf-8")); ns = dict(np=np, math=math)
    keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in ("read_bvh", "rot", "swing", "cam"))
            or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("nz", "BONES"))]
    exec(compile(ast.Module(body=keep, type_ignores=[]), "rig_bvh_maths", "exec"), ns); return ns

def test_rig_bvh_same_maths():
    R = _from_rig(); assert R["BONES"] == B.BONES
    p = bvh_file([{"LeftArm": (10, 20, 30), "pos": (1, 2, 3)}, {}]); a, b = R["read_bvh"](p), B.read_bvh(p)
    assert a[0] == b[0] and a[1] == b[1] and close(a[2], b[2]) and a[3] == b[3] and close(a[4], b[4]) and a[5] == b[5]
    rng = np.random.default_rng(5)
    for _ in range(50):
        u, v = rng.normal(size=3), rng.normal(size=3); assert close(R["swing"](u, v), B.swing(u, v), 1e-12)
        for ax in "XYZ": d = float(rng.uniform(-360, 360)); assert close(R["rot"](ax, d), B.rot(ax, d), 1e-12)

def test_rig_bvh_camera():
    cam = _from_rig()["cam"]; d, r, u, f = cam(0, 0)
    assert close(d, [0, -1, 0]) and close(f, [0, 1, 0]) and close(r, [1, 0, 0]) and close(u, [0, 0, 1])       # from the front: looking back, the figure's left on the picture's right
    for yaw in (0, 25, 90, 180, 271):
        for elev in (-30, 0, 8, 60):
            d, r, u, f = cam(yaw, elev); M = np.stack([r, u, f])
            assert close(M @ M.T, np.eye(3), 1e-9) and close(f, -d) and abs(d[2] - math.sin(math.radians(elev))) < 1e-12 and abs(r[2]) < 1e-12 and u[2] > 0
    assert close(cam(90, 0)[0], [1, 0, 0])

# ---------------------------------------------------------------- 7. the skeleton finder, on a stick figure of boxes (grid 128, CPU)
def _torch_cpu():
    import torch, true3d_core, body_skel
    true3d_core.DEV = "cpu"; body_skel.DEV = "cpu"                # body_skel copies DEV when it is imported, so it has to be set there too (see the defect list)
    return torch, body_skel
G = 128
BOX = dict(legR=(52, 60, 10, 50), legL=(68, 76, 10, 50), torso=(50, 78, 50, 96), head=(58, 70, 96, 111), armR=(36, 44, 45, 88), armL=(84, 92, 45, 88), yoke=(36, 92, 80, 88))   # x0 x1 z0 z1, y 56..72
def figure(G=G, skip=()):
    torch, _ = _torch_cpu(); s = torch.zeros((G, G, G), dtype=torch.bool)
    for n, (x0, x1, z0, z1) in BOX.items():
        if n not in skip: s[x0:x1, 56:72, z0:z1] = True
    return types.SimpleNamespace(solid=s, G=G)
_K = {}
def skel():
    if not _K: S = figure(); _K["S"] = S; _K["K"] = _torch_cpu()[1].find(S)
    return _K["S"], _K["K"]
u = lambda i: (i + 0.5) / G - 0.5

def test_skeleton_heights():
    S, K = skel()
    assert (K["z0"], K["H"], K["cx"]) == (10, 100, 64) and K["zc"] == 49 and K["za"] == 79, {k: K[k] for k in ("z0", "H", "cx", "zc", "za")}   # crotch = last empty middle row, armpit = top of the arm gap
    assert K["rowL"][60] == 81 and K["rowR"][60] == 47 and K["rowL"][120] == G + 1 and K["rowR"][120] == -1                                 # the cut runs down the middle of each gap

def test_skeleton_joints():
    S, K = skel(); J = K["J"]
    assert set(J) == set(OURS)                                                       # exactly the joints Motion.pose asks for
    ymid = u(63.5 - 0.5)
    for k, v in J.items(): assert v.shape == (3,) and np.isfinite(v).all() and abs(v[1] - ymid) < 1.01 / G, (k, v)
    for a in ("sh", "elbow", "wrist", "hip", "knee", "ankle"):                       # left = +x, and the two sides mirror each other about the middle column
        L, R = J[a + "L"], J[a + "R"]; assert L[0] > u(64) - 0.5 / G > R[0] and abs(L[2] - R[2]) < 1e-6 and abs((L[0] + R[0]) / 2 - u(63.5)) < 1.01 / G, (a, L, R)
    assert close(J["kneeL"], [u(71.5), u(63.5), u(32)], 1e-6) and close(J["kneeR"][0], u(55.5), 1e-6)       # knee: middle of the leg box at 58 % of the leg
    assert abs(J["elbowL"][0] - u(87.5)) < 1e-6 and abs(J["wristL"][0] - u(87.5)) < 1e-6 and abs(J["ankleL"][0] - u(71.5)) < 1e-6
    assert J["shL"][2] > J["elbowL"][2] > J["wristL"][2] and J["pelvis"][2] > J["hipL"][2] > J["kneeL"][2] > J["ankleL"][2] and J["shL"][2] > J["pelvis"][2]
    assert abs(J["shL"][2] - (u(79) + 5.5 / G)) < 1e-9 and abs(J["shL"][0] - (u(81) - 0.010)) < 1e-9 and close(J["pelvis"], [u(64), ymid, u(49) + 4.0 / G], 1e-6)
    assert abs(J["wristL"][2] - u(49)) < 1e-6 and abs(J["ankleL"][2] - u(16.5)) < 1e-6
    assert abs(J["elbowL"][2] - u(66)) < 1e-6 and abs(J["elbowR"][2] - u(66)) < 1e-6      # elbow: 47 % of the way from the shoulder down to the hand

def test_skeleton_masks():
    S, K = skel(); sol = S.solid; aL, aR, lL, lR = K["armL"], K["armR"], K["legL"], K["legR"]
    for m in (aL, aR, lL, lR): assert m.dtype == sol.dtype and m.shape == sol.shape and int(m.sum()) > 0 and not bool((m & ~sol).any())
    assert not bool((aL & aR).any() or (lL & lR).any() or (aL & lL).any() or (aR & lR).any())
    assert bool(aL[84:92, 56:72, 45:80].all()) and bool(aR[36:44, 56:72, 45:80].all())             # the whole hanging arm
    assert not bool(aL[:82].any()) and not bool(aR[47:].any())                                    # and nothing of the body
    assert int(lL.sum()) == 8 * 16 * 40 == int(lR.sum()) and bool(lL[68:76, 56:72, 10:50].all())   # a leg = its box, up to the crotch
    assert int(aL.sum()) == int(aR.sum())

def test_skeleton_needs_arm_gap():
    _, body_skel = _torch_cpu()
    try: body_skel.find(figure(skip=("armL", "armR", "yoke")))
    except AssertionError as e: assert "arms" in str(e)
    else: raise AssertionError("a figure with no arms gave a skeleton")

def test_parts_bits():
    torch, body_skel = _torch_cpu(); S, K = skel(); BIT = body_skel.parts(S, K, log=quiet); part = S.part; sol = S.solid
    assert BIT == dict(torso=1, uarmL=2, uarmR=4, thighL=8, thighR=16, farmL=32, farmR=64, shinL=128, shinR=256) and part.shape == (G, G, G) and part.dtype == torch.int16
    assert bool((part[sol] > 0).all()) and bool((part[sol] < 512).all())                           # every solid cell belongs to a part
    n = {k: int((sol & ((part & b) != 0)).sum()) for k, b in BIT.items()}
    assert all(v > 0 for v in n.values()), n
    assert n["uarmL"] == n["uarmR"] or abs(n["uarmL"] - n["uarmR"]) < 0.05 * n["uarmL"], n          # a mirrored figure: about the same on both sides (the middle column is half a cell off centre)
    assert abs(n["thighL"] - n["thighR"]) <= 0.05 * n["thighL"] and abs(n["shinL"] - n["shinR"]) <= 0.05 * n["shinL"], n
    J = K["J"]; cell = lambda v: tuple(int((c + 0.5) * G) for c in v)
    for jn, bits in (("elbowL", 2 | 32), ("elbowR", 4 | 64), ("kneeL", 8 | 128), ("kneeR", 16 | 256)):   # round a joint a cell belongs to BOTH neighbours
        assert int(part[cell(J[jn])]) & bits == bits, (jn, int(part[cell(J[jn])]))
    assert int(part[72, 64, 12]) == 128 and int(part[55, 64, 45]) == 16 and int(part[88, 64, 47]) == 32 and int(part[64, 64, 70]) == 1 and int(part[64, 64, 105]) == 1   # shin, thigh, forearm, chest, head
    assert int(part[90, 64, 86]) == 2 and int(part[38, 64, 86]) == 4                               # the shoulder's outer cap, above the armpit, goes up with the upper arm

def test_skeleton_drives_motion():
    """the two halves together: the joints found in the solid go straight into Motion and give proper turns"""
    S, K = skel(); m = B.Motion(bvh_file([{"LeftUpLeg": (0, -25, 0), "RightUpLeg": (0, 25, 0)}, {}, {"LeftUpLeg": (0, 25, 0), "RightUpLeg": (0, -25, 0)}]), K["J"], step=1, log=quiet)
    for k in range(3):
        T = m.pose(k)
        for n, (R, jr, jp) in T.items(): assert is_turn(R) and np.isfinite(jp).all(), n
    T = m.pose(0); assert close(T["thighL"][0], B.rot("X", -25), 1e-9) and close(T["thighR"][0], B.rot("X", 25), 1e-9) and close(T["shinL"][0], T["thighL"][0], 1e-9)

# ---------------------------------------------------------------- the runner
if __name__ == "__main__":
    t0 = time.time(); bad = n = known = 0
    for name, fn in [(k, v) for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]:
        n += 1; why = getattr(fn, "_known", None)
        try: fn()
        except Exception:
            if why: known += 1; print("KNOWN DEFECT  %s: %s" % (name, why))
            else: bad += 1; print("FAIL  " + name); traceback.print_exc(limit=3)
        else: print(("FIXED (take the mark off)  " if why else "ok    ") + name)
    print("%d checks, %d failed, %d known defects still there, %.1f s" % (n, bad, known, time.time() - t0)); sys.exit(1 if bad else 0)
