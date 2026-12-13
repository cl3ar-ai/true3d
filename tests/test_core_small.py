# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""Small CPU-only test of tools/true3d_core.py (True 3D).

Builds two synthetic objects (a sphere and a cube) as 16 orthographic RGBA pictures with depth and a
meta.json, in exactly the layout the True3D class reads, on a small grid (pictures 128 px, grid 64),
then checks basic truths: an input view drawn again matches its own outline and colour, the solid's depth
matches the picture's depth, a view that was not given still has the right outline, and the solid has
about the right volume.

Run:  python -m pytest test_core_small.py -q        (needs numpy, torch, pillow, scipy; no GPU)
The tools folder is found from this file's place in the repository, or from the TRUE3D_TOOLS variable.
"""
import json, math, os, sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
from PIL import Image


def _tools_dir():
    if os.environ.get("TRUE3D_TOOLS"): return Path(os.environ["TRUE3D_TOOLS"])
    for p in Path(__file__).resolve().parents:
        if (p / "tools" / "true3d_core.py").exists(): return p / "tools"
    pytest.skip("tools/true3d_core.py not found; set TRUE3D_TOOLS", allow_module_level=True)   # called while the file is imported


sys.path.insert(0, str(_tools_dir()))
import true3d_core as core          # noqa: E402

core.DEV = "cpu"                    # the module says DEV = "cuda"; every use reads the module name at call time, so this is enough

RES, G = 128, 64
SPHERE_R = 0.30                     # in units of the bounding sphere's diameter (the object lives in [-0.5, 0.5]^3)
CUBE_H = 0.20                       # half side; the corner is 0.346 from the centre, inside the bounding sphere


# ---------------------------------------------------------------- cameras
def camera(yaw_deg, elev_deg):
    """viewer direction d (from the centre towards the camera), right r, up u, forward f = -d. World z is up."""
    y, e = math.radians(yaw_deg), math.radians(elev_deg)
    d = np.array([math.cos(e) * math.cos(y), math.cos(e) * math.sin(y), math.sin(e)])
    f = -d
    up = np.array([0.0, 0.0, 1.0]) if abs(d[2]) < 0.99 else np.array([0.0, 1.0, 0.0])
    r = np.cross(f, up); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return d, r, u, f


# 16 pictures: 8 round the middle, straight above, straight below, 3 from above, 3 from below
ANGLES = [(a, 0) for a in range(0, 360, 45)] + [(0, 90), (0, -90)] + [(a, 40) for a in (20, 140, 260)] + [(a, -40) for a in (80, 200, 320)]
HELD_OUT = [(22.5, 20), (200, -25), (100, 60)]      # angles that are NOT among the 16


# ---------------------------------------------------------------- the two objects, drawn exactly (one ray per pixel)
def paint(P):
    """flat colour as a smooth function of the surface point, different on every axis so a mirrored picture would show."""
    return np.clip(np.rint((P / 0.4 * 0.5 + 0.5) * 200 + 40), 0, 255).astype(np.uint8)


def draw(shape, r, u, f, res=RES):
    """-> RGBA uint8 [res,res,4], depth uint16 [res,res] (0 = empty, else 1 + 65534 * (distance along f from the near side of the sphere))."""
    px = (np.arange(res) + 0.5) / res - 0.5
    Y, X = np.meshgrid(px, px, indexing="ij")
    o = X[..., None] * r + (-Y)[..., None] * u                      # the same ray origins core.render uses
    if shape == "sphere":
        s = SPHERE_R ** 2 - (o * o).sum(-1); hit = s > 0; t = -np.sqrt(np.where(hit, s, 0))
    else:                                                            # slab test against the axis-aligned cube
        with np.errstate(divide="ignore", invalid="ignore"):
            fz = np.where(np.abs(f) < 1e-9, 1e-9, f)
            t1 = (-CUBE_H - o) / fz; t2 = (CUBE_H - o) / fz
        tn = np.minimum(t1, t2).max(-1); tf = np.maximum(t1, t2).min(-1); hit = tn < tf; t = tn
    P = o + t[..., None] * f
    rgba = np.zeros((res, res, 4), np.uint8); rgba[..., :3] = paint(P); rgba[..., 3] = 255; rgba[~hit] = 0
    dep = np.where(hit, np.clip(np.rint((t + 0.5) * 65534) + 1, 1, 65535), 0).astype(np.uint16)
    return rgba, dep


def write_views(root, shape):
    """the layout true3d_core.True3D reads: <root>/meta.json, <root>/pool/v0000.png, <root>/pool/v0000_d.npz (array "d")."""
    pool = root / "pool"; pool.mkdir(parents=True)
    views = []
    for i, (yaw, elev) in enumerate(ANGLES):
        d, r, u, f = camera(yaw, elev)
        rgba, dep = draw(shape, r, u, f)
        Image.fromarray(rgba).save(pool / ("v%04d.png" % i))
        np.savez_compressed(pool / ("v%04d_d.npz" % i), d=dep)
        views.append({"d": d.tolist(), "r": r.tolist(), "u": u.tolist(), "f": f.tolist(), "name": "%02d_y%g_e%g" % (i + 1, yaw, elev), "yaw": yaw, "elev": elev})
    json.dump({"c": [0, 0, 0], "R": 0.5, "res": RES, "pool": views}, open(root / "meta.json", "w"))
    return root


@pytest.fixture(scope="module", params=["sphere", "cube"])
def obj(request, tmp_path_factory):
    os.environ.pop("SL_PAINT_ORDER", None)                          # read in True3D.__init__; the plain "nearest picture owns" rule is tested here
    root = write_views(tmp_path_factory.mktemp(request.param), request.param)
    torch.manual_seed(0)
    return request.param, core.True3D(str(root), "pool", range(len(ANGLES)), G=G, log=lambda *a: None)


# ---------------------------------------------------------------- the tests
def test_loader_reads_what_was_written(obj):
    shape, S = obj
    assert S.res == RES and len(S.idx) == 16 and tuple(S.r.shape) == (16, 3)
    col, d, dmin, spread = S.view(0)
    assert tuple(col.shape) == (RES, RES, 4) and tuple(d.shape) == (RES, RES)
    assert int(d.max()) <= 65535 and int(d[0, 0]) == 0 and int(d[RES // 2, RES // 2]) > 0
    want = (0.5 - (SPHERE_R if shape == "sphere" else CUBE_H)) * 65534 + 1      # view 0 looks along -x at the centre pixel
    assert abs(int(d[RES // 2, RES // 2]) - want) < 0.02 * 65534


def test_solid_volume(obj):
    shape, S = obj
    true = 4 / 3 * math.pi * SPHERE_R ** 3 if shape == "sphere" else (2 * CUBE_H) ** 3
    got = S.cells / G ** 3
    assert 0.9 * true < got < 1.45 * true, (got, true)             # the carved grid is a little fat (3x3 nearest depth + half a cell), never thin


@pytest.mark.parametrize("k", [0, 1, 8, 9, 10, 13])
def test_input_view_drawn_again(obj, k):
    shape, S = obj
    d, r, u, f = camera(*ANGLES[k])
    gt, gdep = draw(shape, r, u, f)
    img, m, info = S.render(d, r, u, f, want_depth=True)
    c = core.compare(img, m, gt)
    assert c["outline_iou"] > 0.9, c
    assert c["colour_err"] < 6, c                                   # mean absolute difference per channel, 0..255
    assert info["unseen_share"] < 0.02, info
    assert info["nearest_picture_angle"] < 0.1 and info["nearest_picture_share"] > 0.9, info
    both = m & (gdep > 0)
    derr = np.abs(info["depth"][both].astype(np.int64) - gdep[both].astype(np.int64)).mean() / S.vox
    assert derr < 1.5, derr                                         # mean depth error in grid cells


@pytest.mark.parametrize("angle", HELD_OUT)
def test_held_out_view(obj, angle):
    shape, S = obj
    d, r, u, f = camera(*angle)
    gt, _ = draw(shape, r, u, f)
    img, m, info = S.render(d, r, u, f)
    c = core.compare(img, m, gt)
    assert c["outline_iou"] > 0.9, c
    assert c["colour_err"] < 12, c
    assert info["unseen_share"] < 0.05, info


def test_empty_ray_stays_empty(obj):
    shape, S = obj
    d, r, u, f = camera(0, 0)
    img, m, _ = S.render(d, r, u, f)
    assert not m[0, 0] and not m[-1, -1] and m[RES // 2, RES // 2]
    assert (img[~m] == 0).all()
