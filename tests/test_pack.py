# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""CPU-only tests of tools/pack.py (True 3D).

Writes a small synthetic picture set (a painted sphere: 16 orthographic RGBA pictures of 64 px with 16-bit depth and a
meta.json, the layout the True3D class reads), runs pack.py on it as a command, then reads the unpacked set back with the
core loader and compares pictures and depth with the source:
  lossless            colour and depth come back exactly
  q90 / q75           depth and outline exactly, colour within a tolerance
  --half-depth        outline exactly, depth within the slope of a 2x2 block
  the packed folder   N colour files, N depth files, cams.json; the order of the kept pictures
  the built solid     the object built from the unpacked set is the same as (lossless) or close to (lossy) the source's

The test_defect_* checks at the end describe faults pack.py has today; each passes while the fault exists, so a fix shows
up as a failing check that should then be rewritten.

Run:  python test_pack.py [part of a test name ...]      (plain functions and a tiny runner; pytest collects them too)
Needs numpy, torch, pillow (with WebP), scipy; no GPU; about two minutes for everything. The tools folder is found from
this file's place in the repository (tests/ beside tools/), or from the TRUE3D_TOOLS variable.
"""
import atexit, json, math, os, shutil, subprocess, sys, tempfile, time, traceback
from pathlib import Path

import numpy as np
import torch
from PIL import Image


def _tools_dir():
    """the repository's tools folder: ../tools seen from this tests folder, or the TRUE3D_TOOLS variable."""
    if os.environ.get("TRUE3D_TOOLS"): return Path(os.environ["TRUE3D_TOOLS"])
    for p in Path(__file__).resolve().parents:
        if (p / "tools" / "pack.py").exists() and (p / "tools" / "true3d_core.py").exists(): return p / "tools"
    raise SystemExit("tools/pack.py not found; set TRUE3D_TOOLS")


TOOLS = _tools_dir()
sys.path.insert(0, str(TOOLS))
import true3d_core as core          # noqa: E402

core.DEV = "cpu"

RES, G, SPHERE_R = 64, 64, 0.30                     # the core needs a grid of at least 64 (six halvings)
ANGLES = [(a, 0) for a in range(0, 360, 45)] + [(0, 90), (0, -90)] + [(a, 40) for a in (20, 140, 260)] + [(a, -40) for a in (80, 200, 320)]


# ---------------------------------------------------------------- the synthetic set
def camera(yaw_deg, elev_deg):
    y, e = math.radians(yaw_deg), math.radians(elev_deg)
    d = np.array([math.cos(e) * math.cos(y), math.cos(e) * math.sin(y), math.sin(e)]); f = -d
    up = np.array([0.0, 0.0, 1.0]) if abs(d[2]) < 0.99 else np.array([0.0, 1.0, 0.0])
    r = np.cross(f, up); r /= np.linalg.norm(r); u = np.cross(r, f)
    return d, r, u, f


def draw(r, u, f, res=RES):
    """-> RGBA uint8 [res,res,4], depth uint16 [res,res] (0 = empty)."""
    px = (np.arange(res) + 0.5) / res - 0.5; Y, X = np.meshgrid(px, px, indexing="ij")
    o = X[..., None] * r + (-Y)[..., None] * u
    s = SPHERE_R ** 2 - (o * o).sum(-1); hit = s > 0; t = -np.sqrt(np.where(hit, s, 0)); P = o + t[..., None] * f
    rgba = np.zeros((res, res, 4), np.uint8); rgba[..., :3] = np.clip(np.rint((P / 0.4 * 0.5 + 0.5) * 200 + 40), 0, 255); rgba[..., 3] = 255; rgba[~hit] = 0
    dep = np.where(hit, np.clip(np.rint((t + 0.5) * 65534) + 1, 1, 65535), 0).astype(np.uint16)
    return rgba, dep


def write_views(root, res=RES):
    pool = Path(root) / "pool"; pool.mkdir(parents=True); views = []
    for i, (yaw, elev) in enumerate(ANGLES):
        d, r, u, f = camera(yaw, elev); rgba, dep = draw(r, u, f, res)
        Image.fromarray(rgba).save(pool / ("v%04d.png" % i)); np.savez_compressed(pool / ("v%04d_d.npz" % i), d=dep)
        views.append({"d": d.tolist(), "r": r.tolist(), "u": u.tolist(), "f": f.tolist(), "name": "%02d_y%g_e%g" % (i + 1, yaw, elev)})
    json.dump({"c": [0, 0, 0], "R": 0.5, "res": res, "pool": views}, open(Path(root) / "meta.json", "w"))
    return Path(root)


_made = []
atexit.register(lambda: [shutil.rmtree(p, ignore_errors=True) for p in _made])          # the pictures written for the tests


def new_set(res=RES):
    _made.append(Path(tempfile.mkdtemp(prefix="true3d_pack_"))); return write_views(_made[-1] / "views", res)


def pack(vdir, name, *args, ok=True):
    """runs pack.py the way a user does; -> (the pack folder, what it printed)."""
    pk = vdir.parent / name
    p = subprocess.run([sys.executable, str(TOOLS / "pack.py"), str(vdir), str(pk)] + [str(a) for a in args], capture_output=True, text=True, timeout=110)
    if ok: assert p.returncode == 0, p.stderr[-800:]
    return pk, p


def expected_order():
    """the order pack.py keeps pictures in: the one looking most along +y first, then always the one farthest from those kept."""
    D = np.array([camera(*a)[0] for a in ANGLES]); o = [int(np.argmax(D @ np.array([0, -1.0, 0])))]; best = D @ D[o[0]]
    while len(o) < len(D):
        k = int(np.argmin(best)); o.append(k); best = np.maximum(best, D @ D[k])
    return o


def src(vdir, i):
    return np.array(Image.open(vdir / "pool" / ("v%04d.png" % i)).convert("RGBA")), np.load(vdir / "pool" / ("v%04d_d.npz" % i))["d"]


_cache = {}; _loaded = {}


def load(vdir, name, idx):
    """the core loader on one set; built once per set, since building is the slow part."""
    key = (str(vdir), name, tuple(idx))
    if key not in _loaded:
        os.environ.pop("SL_PAINT_ORDER", None); torch.manual_seed(0)
        _loaded[key] = core.True3D(str(vdir), name, idx, G=G, log=lambda *a: None)
    return _loaded[key]


def packed(mode, *extra):
    """the one shared source set, packed once per mode with all 16 pictures."""
    key = (mode,) + extra
    if key not in _cache:
        if "views" not in _cache: _cache["views"] = new_set()
        v = _cache["views"]; name = "pk_" + "_".join(k.strip("-").replace("-", "") for k in key); pk, p = pack(v, name, "--n", 16, "--mode", mode, *extra)
        _cache[key] = (v, name, pk, p.stdout)
    return _cache[key]


# ---------------------------------------------------------------- the tests
def test_lossless_round_trip_is_exact():
    v, name, pk, out = packed("lossless"); S = load(v, name, range(16)); P = load(v, "pool", range(16))
    for k in range(16):
        c0, d0 = src(v, k); col, d, dmin, spread = S.view(k)
        assert np.array_equal(col.numpy(), c0), "colour of picture %d changed" % k
        assert np.array_equal(d.numpy(), d0.astype(np.int32)), "depth of picture %d changed" % k
        assert torch.equal(dmin, P.view(k)[2]) and torch.equal(spread, P.view(k)[3])
    assert S.cells == P.cells and torch.equal(S.solid, P.solid)                       # the same pictures build the same solid


def test_lossy_keeps_depth_and_outline_and_colour_within_tolerance():
    for mode, mean_tol, max_tol in (("q90", 3.0, 40), ("q75", 5.0, 60)):
        v, name, pk, out = packed(mode); S = load(v, name, range(16)); worst_mean = worst = 0
        for k in range(16):
            c0, d0 = src(v, k); col, d, _, _ = S.view(k); col = col.numpy(); fg = d0 > 0
            assert np.array_equal(d.numpy(), d0.astype(np.int32)), (mode, k)          # depth is never lossy
            assert np.array_equal(col[..., 3], c0[..., 3]), (mode, k)                 # nor the outline
            assert not col[~fg].any(), (mode, k)                                      # the background is cleared
            e = np.abs(col[fg][:, :3].astype(int) - c0[fg][:, :3].astype(int)); worst_mean = max(worst_mean, e.mean()); worst = max(worst, e.max())
        print("    %s colour error on the object, worst picture: mean %.2f, largest %d (of 255)" % (mode, worst_mean, worst))
        assert worst_mean < mean_tol and worst <= max_tol, (mode, worst_mean, worst)


def test_lossy_is_smaller_than_lossless():
    size = lambda pk: sum(f.stat().st_size for f in pk.glob("*.webp"))
    a, b, c = (size(packed(m)[2]) for m in ("lossless", "q90", "q75"))
    print("    colour bytes: lossless %d, q90 %d, q75 %d" % (a, b, c)); assert c < b < a


def test_half_depth_keeps_outline_and_depth_within_a_block():
    v, name, pk, out = packed("lossless", "--half-depth"); S = load(v, name, range(16)); worst = 0
    assert S.cells >= load(v, "pool", range(16)).cells                                # nearer depth carves less: the solid can only grow
    assert Image.open(pk / "v0000_d.png").size == (RES // 2, RES // 2)
    for k in range(16):
        c0, d0 = src(v, k); col, d, _, _ = S.view(k); d = d.numpy(); fg = d0 > 0
        assert np.array_equal(col.numpy(), c0), k                                     # colour is not touched
        assert np.array_equal(d > 0, fg), k                                           # the outline is the colour picture's
        b = d0.astype(np.int64).reshape(RES // 2, 2, RES // 2, 2).transpose(0, 2, 1, 3).reshape(RES // 2, RES // 2, 4)
        near = np.where(b > 0, b, 1 << 20).min(-1); near = np.repeat(np.repeat(np.where(near == 1 << 20, 0, near), 2, 0), 2, 1)
        assert np.array_equal(d[fg], near[fg]), k                                     # every pixel carries the nearest depth of its 2x2 block
        assert (d[fg] <= d0[fg]).all(), k                                             # so depth only ever moves towards the camera
        worst = max(worst, int((d0[fg].astype(int) - d[fg]).max()))
    print("    half depth: largest depth change %d units = %.2f grid cells at G=%d (the sphere's rim is steep)" % (worst, worst / S.vox, G))
    assert sum(f.stat().st_size for f in pk.glob("*_d.png")) < sum(f.stat().st_size for f in packed("lossless")[2].glob("*_d.png"))


def test_packed_folder_and_kept_pictures():
    v = new_set(); pk, p = pack(v, "pk8", "--n", 8, "--mode", "q90"); want = expected_order()[:8]
    assert want[0] == 6                                                               # yaw 270: the picture taken from -y, looking along +y
    assert sorted(f.name for f in pk.glob("*.webp")) == sorted("v%04d.webp" % i for i in want)
    assert sorted(f.name for f in pk.glob("*_d.png")) == sorted("v%04d_d.png" % i for i in want)
    assert len(list(pk.iterdir())) == 17
    cams = json.load(open(pk / "cams.json")); meta = json.load(open(v / "meta.json"))
    assert cams["res"] == RES and cams["R"] == 0.5 and set(cams["views"]) == {str(i) for i in want}
    assert all(cams["views"][str(i)] == meta["pool"][i] for i in want)
    for i in want:                                                                    # the packed depth is a 16-bit picture, equal to the source
        im = Image.open(pk / ("v%04d_d.png" % i)); assert im.mode in ("I;16", "I"), im.mode
        assert np.array_equal(np.array(im).astype(np.uint16), src(v, i)[1])
    assert meta["pk8"] == meta["pool"] and "8 pictures" in p.stdout
    for i in want:                                                                    # the unpacked 8, as the builder reads them
        assert np.array_equal(np.load(v / "pk8" / ("v%04d_d.npz" % i))["d"], src(v, i)[1]) and Image.open(v / "pk8" / ("v%04d.png" % i)).mode == "RGBA"


def test_object_built_from_lossy_pack_draws_like_the_source():
    v, name, pk, out = packed("q75"); S = load(v, name, range(16)); P = load(v, "pool", range(16))
    assert torch.equal(S.solid, P.solid)
    for ang in ((0, 0), (100, 60)):                                                  # a picture that was given and one that was not
        d, r, u, f = camera(*ang); a, ma, _ = P.render(d, r, u, f); b, mb, _ = S.render(d, r, u, f)
        assert np.array_equal(ma, mb), ang                                            # same outline
        e = np.abs(a[ma][:, :3].astype(int) - b[mb][:, :3].astype(int)).mean(); assert e < 5.0, (ang, e)


def test_report_line():
    out = packed("lossless")[3]; pk = packed("lossless")[2]
    assert out.startswith("lossless, 16 pictures: colour "), out
    total = sum(f.stat().st_size for f in pk.iterdir()); assert ("= %.2f MB" % (total / 1e6)) in out, (total, out)


# ---------------------------------------------------------------- defects in pack.py, held as tests so a fix shows up as a change here
def test_defect_half_depth_needs_an_even_picture_size():
    v = new_set(res=63); pk, p = pack(v, "odd", "--n", 2, "--half-depth", ok=False)
    assert p.returncode != 0 and "reshape" in p.stderr, p.stderr[-300:]


def test_defect_n_above_the_pool_is_reported_as_asked():
    v = new_set(); pk, p = pack(v, "many", "--n", 48)
    assert len(list(pk.glob("*.webp"))) == 16 and "48 pictures" in p.stdout           # 16 were packed, the line says 48


def test_defect_set_lists_every_pool_picture_but_holds_only_n():
    v = new_set(); pk, p = pack(v, "few", "--n", 4); meta = json.load(open(v / "meta.json"))
    assert len(meta["few"]) == 16 and len(list((v / "few").glob("*.png"))) == 4
    try: load(v, "few", range(16)); raise AssertionError("expected a missing picture")
    except FileNotFoundError: pass


def test_defect_pack_folder_named_like_the_source_overwrites_the_source():
    v = new_set(); i = expected_order()[0]; before = src(v, i)[0]; pk, p = pack(v, "pool", "--n", 1, "--mode", "q75")
    assert not np.array_equal(src(v, i)[0], before)                                   # the source picture is now the lossy one


def test_defect_soft_outline_is_made_hard():
    v = new_set(); c0, d0 = src(v, 0); c0[d0 > 0, 3] = 128; Image.fromarray(c0).save(v / "pool" / "v0000.png")
    pack(v, "soft", "--n", 16); back = np.array(Image.open(v / "soft" / "v0000.png"))      # all 16, so picture 0 is among them
    assert (back[d0 > 0, 3] == 255).all()                                             # alpha 128 came back as 255


if __name__ == "__main__":
    t0 = time.time(); bad = 0; want = sys.argv[1:]
    names = [k for k in sorted(globals()) if k.startswith("test_") and (not want or any(w in k for w in want))]
    for name in names:
        t = time.time()
        try: globals()[name](); print("ok   %-70s %.1f s" % (name, time.time() - t), flush=True)
        except Exception:
            bad += 1; print("FAIL", name, flush=True); traceback.print_exc(limit=3)
    print("%d checks, %d failed, %.1f s" % (len(names), bad, time.time() - t0)); sys.exit(1 if bad else 0)
