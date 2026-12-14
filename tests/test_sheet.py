# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""Small CPU-only test of tools/true3d_sheet.py (True 3D): the sheet of pictures for game engines.

Uses the synthetic sphere and cube from test_core_small.py (16 pictures of 128 px), builds sheets on a small grid (64) and checks:
the tile layout and picture sizes, the keys and values of the json, that every tile really shows the yaw and elevation the json
gives it (each tile is compared with an exact drawing of every angle; its own must fit best), the depth sheet, the size limit
(--max), and that preview and cost run.

Run:  python -m pytest test_sheet.py -q      or, without pytest:  python test_sheet.py
Needs numpy, torch, pillow, scipy; no GPU. This file sits in tests/ beside test_core_small.py, which it imports for the synthetic
objects; the tools are found as ../tools from here (the TRUE3D_TOOLS variable overrides that).
"""
import importlib, json, math, os, shutil, sys, tempfile, time, traceback, types
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent                                # the tests folder; the tools are ../tools beside it
TOOLS = Path(os.environ["TRUE3D_TOOLS"]) if os.environ.get("TRUE3D_TOOLS") else HERE.parent / "tools"
for p in (str(TOOLS), str(HERE)):
    if p not in sys.path: sys.path.insert(0, p)
try: import pytest                                                    # noqa: F401
except ImportError:                                                   # the same tiny stand-in run_without_pytest.py uses
    fake = types.ModuleType("pytest"); fake.importorskip = importlib.import_module
    fake.fixture = lambda **kw: (lambda fn: fn); fake.mark = types.SimpleNamespace(parametrize=lambda *a, **k: (lambda fn: fn))
    def _skip(msg, **kw): raise SystemExit("skip: " + msg)
    fake.skip = _skip; sys.modules["pytest"] = fake
import test_core_small as T                                           # the synthetic set maker (sphere and cube)
import true3d_core as core

core.DEV = "cpu"
core.torch.set_num_threads(2)                                         # small tensors: many threads only get in each other's way on a busy machine
_saved_argv = sys.argv; sys.argv = [sys.argv[0]]                      # true3d_sheet reads its options from sys.argv when imported
import true3d_sheet as sheet
sys.argv = _saved_argv

G = 64                                                                # true3d_sheet.make asks for a 512 grid; far too slow without a GPU
KEYS = {"format", "version", "columns", "rows", "tile", "yaw_step_degrees", "yaw_degrees", "elevation_degrees", "yaw_note", "card_size_units",
        "centre_in_tile", "sphere_diameter_units", "depth_note", "colour", "depth", "source_pictures", "source_triangles"}
_tmp = Path(tempfile.mkdtemp(prefix="true3d_sheet_")); _views = {}; _made = {}


class _Small(core.True3D):
    def __init__(self, vdir, name, idx, G_asked=512, **kw): super().__init__(vdir, name, idx, G, **kw)


def run(shape, *args):
    """make a sheet once per (shape, options); -> (prefix, the dict make returned)."""
    key = (shape,) + args
    if key not in _made:
        if shape not in _views: _views[shape] = T.write_views(_tmp / shape, shape)
        prefix = str(_tmp / ("out%d" % len(_made)) / shape)
        old = core.True3D; core.True3D = _Small; sheet.A[:] = list(args)
        try: info = sheet.make(str(_views[shape]), prefix, log=lambda *a: None)
        finally: core.True3D = old; sheet.A[:] = []
        _made[key] = (prefix, info)
    return _made[key]


def direction(yaw, elev):
    """what the tool's text promises, written out again here: yaw 0 = camera in front of the object (at -y), then it walks to the object's left (+x)."""
    y, e = math.radians(yaw), math.radians(elev)
    d = np.array([math.sin(y) * math.cos(e), -math.cos(y) * math.cos(e), math.sin(e)]); f = -d
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r)
    return d, r, np.cross(r, f), f


def source_box(info, res=T.RES):
    """the box of the source picture every tile was cut from, worked out from the json alone."""
    D = info["sphere_diameter_units"]; bw, bh = [v * res / D for v in info["card_size_units"]]; cx, cy = info["centre_in_tile"]
    x0, y0 = res / 2 - cx * bw, res / 2 - cy * bh
    box = [int(round(v)) for v in (x0, y0, x0 + bw, y0 + bh)]
    assert max(abs(a - b) for a, b in zip(box, (x0, y0, x0 + bw, y0 + bh))) < 1e-6, "the box in the json is not on whole pixels"
    return box


def tiles(prefix, info, name="colour"):
    img = np.array(Image.open(os.path.join(os.path.dirname(prefix), info[name]))); TW, TH = info["tile"]
    return {(r, c): img[r * TH:(r + 1) * TH, c * TW:(c + 1) * TW] for r in range(info["rows"]) for c in range(info["columns"])}


# ---------------------------------------------------------------- the tests
def test_files_and_layout():
    for shape in ("sphere", "cube"):
        prefix, info = run(shape, "--yaw", "8", "--elev", "-15,10,35", "--tile", "128")
        TW, TH = info["tile"]
        col = Image.open(prefix + "_sheet.png"); dep = Image.open(prefix + "_sheet_depth.png")
        assert col.mode == "RGBA" and dep.mode == "L", (col.mode, dep.mode)
        assert col.size == dep.size == (TW * 8, TH * 3), (col.size, dep.size, info["tile"])
        assert TW % 4 == 0 and TH % 4 == 0 and 0 < TH <= 128 and TW > 0, info["tile"]
        x0, y0, x1, y1 = source_box(info)
        assert abs(TW / TH - (x1 - x0) / (y1 - y0)) < 4.0 / TH + 1e-9, (info["tile"], x1 - x0, y1 - y0)    # a tile keeps the box's shape, to the 4 px rounding
        for (r, c), t in tiles(prefix, info).items(): assert (t[..., 3] > 127).mean() > 0.2, ("empty tile", r, c)


def test_json_keys_and_values():
    prefix, info = run("sphere", "--yaw", "8", "--elev", "-15,10,35", "--tile", "128")
    disk = json.load(open(prefix + "_sheet.json"))
    assert disk == json.loads(json.dumps(info)), "the file and the returned dict differ"
    assert set(disk) == KEYS, set(disk) ^ KEYS
    assert disk["format"] == "true3d-sheet" and disk["version"] == 1
    assert disk["columns"] == 8 and disk["rows"] == 3 and len(disk["tile"]) == 2
    assert disk["yaw_step_degrees"] == 45.0 and disk["yaw_degrees"] == [45.0 * k for k in range(8)]
    assert disk["elevation_degrees"] == [-15.0, 10.0, 35.0]
    assert disk["colour"] == "sphere_sheet.png" and disk["depth"] == "sphere_sheet_depth.png"            # names only, no folders
    assert disk["source_pictures"] == 16 and disk["source_triangles"] is None                             # the synthetic meta.json has no triangle count
    assert disk["sphere_diameter_units"] == 1.0                                                           # meta R = 0.5
    x0, y0, x1, y1 = source_box(disk)
    assert 0 <= x0 < x1 <= T.RES and 0 <= y0 < y1 <= T.RES
    # a sphere of radius 0.30 diameters is 0.60 wide from every side; the box adds 4 px of margin a side and the solid is up to a cell or two fat
    for v in disk["card_size_units"]: assert 0.60 <= v <= 0.60 + 2 * (4 + 3) / T.RES, disk["card_size_units"]
    for v in disk["centre_in_tile"]: assert abs(v - 0.5) < 0.03, disk["centre_in_tile"]                   # the sphere sits in the middle of the tile


def _fit(tile, gt):
    """(outline overlap, mean colour difference where both are solid) of a tile against an exact drawing cut to the same box."""
    a, b = tile[..., 3] > 127, gt[..., 3] > 127; both = a & b
    iou = both.sum() / max(1, (a | b).sum())
    err = np.abs(tile[..., :3][both].astype(np.float32) - gt[..., :3][both].astype(np.float32)).mean() if both.any() else 255.0
    return iou, err


def test_every_tile_shows_its_own_angle():
    for shape in ("sphere", "cube"):
        prefix, info = run(shape, "--yaw", "8", "--elev", "-15,10,35", "--tile", "128")
        x0, y0, x1, y1 = source_box(info); TW, TH = info["tile"]; exact = {}
        for r, e in enumerate(info["elevation_degrees"]):
            for c, yaw in enumerate(info["yaw_degrees"]):
                d, rt, u, f = direction(yaw, e); rgba, _ = T.draw(shape, rt, u, f)
                exact[(r, c)] = np.array(Image.fromarray(rgba[y0:y1, x0:x1]).resize((TW, TH), Image.NEAREST))
        for key, t in tiles(prefix, info).items():
            iou, err = _fit(t, exact[key])
            assert iou > 0.88, (shape, key, "outline", iou)
            assert err < 10, (shape, key, "colour", err)
            best = min(exact, key=lambda k: _fit(t, exact[k])[1] + 255 * (1 - _fit(t, exact[k])[0]))
            assert best == key, (shape, "tile", key, "looks like the angle of tile", best)


def test_first_column_is_the_front_and_the_camera_walks_left():
    """paint() makes colour a function of the place on the surface: red grows with x, green with y, blue with z."""
    prefix, info = run("sphere", "--yaw", "8", "--elev", "-15,10,35", "--tile", "128")
    ts = tiles(prefix, info); TW, TH = info["tile"]; mid = lambda r, c: ts[(r, c)][TH // 2 - 3:TH // 2 + 3, TW // 2 - 3:TW // 2 + 3, :3].astype(np.float32).mean((0, 1))
    row = 1                                                             # elevation 10
    assert mid(row, 0)[1] < 90, mid(row, 0)                             # column 0: the camera stands at -y, so the middle of the tile is the -y side (low green)
    assert mid(row, 4)[1] > 190, mid(row, 4)                            # column 4 (180 degrees): the +y side
    assert mid(row, 2)[0] > 190 and mid(row, 6)[0] < 90, (mid(row, 2), mid(row, 6))   # column 2 (90 degrees): the camera is at +x, the object's left
    assert mid(0, 0)[2] < mid(1, 0)[2] < mid(2, 0)[2], "rows are not in the order of --elev (blue grows with height)"
    t = ts[(row, 0)].astype(np.float32); a = t[..., 3] > 127           # inside one tile: +x on the right, +z at the top
    assert t[:, TW * 5 // 8:, 0][a[:, TW * 5 // 8:]].mean() > t[:, :TW * 3 // 8, 0][a[:, :TW * 3 // 8]].mean() + 40
    assert t[:TH * 3 // 8, :, 2][a[:TH * 3 // 8]].mean() > t[TH * 5 // 8:, :, 2][a[TH * 5 // 8:]].mean() + 40


def test_depth_sheet():
    for shape, near in (("sphere", T.SPHERE_R), ("cube", T.CUBE_H)):
        prefix, info = run(shape, "--yaw", "8", "--elev", "-15,10,35", "--tile", "128")
        col, dep = tiles(prefix, info), tiles(prefix, info, "depth"); TW, TH = info["tile"]
        for key in col:
            a = col[key][..., 3]; z = dep[key]
            assert (z[a < 128] == 0).all(), (shape, key, "depth outside the outline")
            hole = int(((a >= 128) & (z == 0)).sum())                   # colour is resized smoothly and depth by nearest pixel, so a few outline pixels are solid with depth 0 (a known flaw)
            assert hole <= 0.005 * (a >= 128).sum(), (shape, key, "solid pixels without depth", hole)
        want = 1 + (0.5 - near) * 254                                   # the front of the object, straight on, in the 1..255 scale over the sphere's diameter
        got = float(dep[(1, 0)][TH // 2 - 2:TH // 2 + 2, TW // 2 - 2:TW // 2 + 2].mean()) if shape == "sphere" else float(np.median(dep[(1, 0)][dep[(1, 0)] > 0]))
        if shape == "sphere": assert abs(got - want) < 0.03 * 254, (shape, got, want)      # elevation 10: the middle of the tile is the nearest point
        else: assert want - 0.03 * 254 < got < 127, (shape, got, want)                     # a face seen 10 degrees from above: between its near edge and the centre
        far = 128 if shape == "sphere" else 1 + (0.5 + T.CUBE_H) * 254  # a sphere shows nothing behind its middle; the cube's top face runs back to its far edge
        assert int(dep[(1, 0)].max()) < far + 8, (shape, "depth farther than the shape allows", int(dep[(1, 0)].max()), far)


def test_size_limit():
    for args, cols, rows in ((("--yaw", "16", "--elev", "-15,10,35", "--tile", "512", "--max", "256"), 16, 3),      # the width decides
                             (("--yaw", "4", "--elev", "-30,-10,10,30,50", "--tile", "512", "--max", "200"), 4, 5)): # the height decides
        prefix, info = run("sphere", *args); TW, TH = info["tile"]; mx = int(args[-1])
        W, H = Image.open(prefix + "_sheet.png").size
        assert (W, H) == (TW * cols, TH * rows) == Image.open(prefix + "_sheet_depth.png").size
        assert W <= mx and H <= mx, (W, H, mx)
        assert TW % 4 == 0 and TH % 4 == 0 and TW > 0 and TH > 0, info["tile"]
        assert W > mx - 8 * cols or H > mx - 4 * rows, ("the limit wastes more than the rounding to 4 px", W, H, mx)
        assert info["columns"] == cols and info["rows"] == rows
    prefix, info = run("sphere", "--yaw", "8", "--elev", "-15,10,35", "--tile", "128")
    assert info["tile"][1] == 128, "with room to spare the tile height is the one asked for"


def test_preview_and_cost_run():
    prefix, info = run("sphere", "--yaw", "8", "--elev", "-15,10,35", "--tile", "128")
    for extra in ([], ["--blend"]):
        out = prefix + ("_b" if extra else "") + ".gif"; sheet.A[:] = ["--steps", "12", "--elev", "12"] + extra
        try: sheet.preview(prefix, out)
        finally: sheet.A[:] = []
        g = Image.open(out); want = 12 if extra else 8                 # nearest tile: 12 steps over 8 columns repeat pictures, and the GIF writer joins equal neighbours
        assert g.n_frames == want and g.size == tuple(info["tile"]), (g.n_frames, g.size)
    sheet.cost(prefix)
    _, tile = sheet.load(prefix); assert tile(7, 2).shape == (info["tile"][1], info["tile"][0], 4)


def teardown_module(module=None): shutil.rmtree(_tmp, ignore_errors=True)


if __name__ == "__main__":
    t0 = time.time(); bad = 0; names = [k for k in dict(globals()) if k.startswith("test_")]
    for name in names:
        t1 = time.time()
        try: globals()[name](); print("ok   %-55s %.1f s" % (name, time.time() - t1))
        except Exception:
            bad += 1; print("FAIL", name); traceback.print_exc(limit=3)
    teardown_module()
    print("%d tests, %d failed, %.1f s" % (len(names), bad, time.time() - t0)); sys.exit(1 if bad else 0)
