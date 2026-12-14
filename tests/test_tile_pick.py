# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""test_tile_pick.py: do the three engine cards pick the SAME tile of a sheet for the same camera?

A made-up sheet json (the keys true3d_sheet.py writes) is written, read back, and for 500 random camera directions the
column and row are worked out three times, each in that engine's own axes with that engine's own formula:
  godot   engines/godot/check_pick.py      G = (x, z, -y)    yaw = atan2(d.x, d.z)    elev = asin(d.y)   column = floor(pos + 0.5) mod n
  unity   engines/unity/check_math.py      M = (-x, z, -y)   yaw = atan2(-d.x, d.z)   elev = asin(d.y)   column = round(pos) mod n  (True3DCard.cs)
  unreal  engines/unreal/check_mapping.py  M = (-y, -x, z)   yaw = atan2(-L.y, L.x)   elev = asin(L.z)   column = floor(pos + 0.5) mod n
The axis map of each engine is not re-typed here: it is read out of that engine's check file, and the test fails if the
yaw and elevation lines it relies on are no longer in the file. A fourth answer, straight from the model's own axes, is the reference.
Pure maths in double precision: no engine, no pictures, no graphics card.

The camera is the real cam() of tools/true3d_sheet.py; the pick formulas are copies, and one test fails if the shader, C# or C++ lines they copy change.
Not covered: the engines' 32-bit floats, the blended (two-tile) mode, the Godot yaw offset, and the engines themselves running.

  python test_tile_pick.py            (plain runner at the bottom; the test_ functions also work under pytest)"""
import json, math, os, re, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                                 # this file lives in tests/, the tools in ../tools, the engine cards in ../engines
TOOLS = os.environ.get("TRUE3D_TOOLS") or os.path.join(ROOT, "tools")
ENGINES = os.environ.get("TRUE3D_ENGINES") or os.path.join(ROOT, "engines")
assert os.path.isfile(os.path.join(TOOLS, "true3d_sheet.py")), "tools/true3d_sheet.py not found; set TRUE3D_TOOLS"
sys.path.insert(0, TOOLS)
_argv, sys.argv = sys.argv, sys.argv[:1]                     # true3d_sheet reads its options from sys.argv when imported
import true3d_sheet as sheet                                 # noqa: E402   (numpy and pillow only; the solid is not loaded)
sys.argv = _argv
FILES = dict(godot=("godot", "check_pick.py", "G"), unity=("unity", "check_math.py", "M"), unreal=("unreal", "check_mapping.py", "M"))
# the lines of each check file this test stands on (spaces ignored)
NEEDS = dict(godot=["math.atan2(d[0], d[2])", "math.asin(d[1])", "math.floor(yaw / (360.0 / NY) + 0.5) % NY"],
             unity=["math.atan2(-dl[0], dl[2])", "math.asin(dl[1])"],
             unreal=["math.atan2(-L[1], L[0])", "math.asin(L[2])", "math.floor(yaw / (360 / NY) + 0.5)"])
N_DIRS = 500


# the lines of each engine's own source the three pick_ functions below copy (spaces ignored)
SOURCES = {"godot/true3d_card.gdshader": ["atan(d.x, d.z)", "mod(floor(yaw / (360.0 / float(columns)) + 0.5), float(columns))", "asin(clamp(d.y, -1.0, 1.0))", "if (e < best) { best = e; row = i; }"],
           "unity/True3DCard.cs": ["Mathf.Atan2(-dl.x, dl.z)", "if (yaw < 0f) yaw += 360f;", "Mathf.Asin(Mathf.Clamp(dl.y, -1f, 1f))", "Mathf.RoundToInt(pos) % n", "if (e < best) { best = e; row = i; }"],
           "unreal/True3DCardComponent.cpp": ["FMath::Atan2(-L.Y, L.X)) + 360.f, 360.f)", "FMath::Asin(FMath::Clamp(L.Z, -1.0, 1.0))", "FMath::FloorToInt(Pos + 0.5f) % Sheet.Columns", "if (D < Best) { Best = D; OutRow = i; }"]}


def cam_dir(yaw, elev):  # the direction from the object's centre to the camera: the real cam() of tools/true3d_sheet.py
    return np.asarray(sheet.cam(yaw, elev)[0], float)


def axis_maps():
    """each engine's model -> engine axis map, taken from its own check file (the one-line lambda named G or M)."""
    assert os.path.isdir(ENGINES), "engines folder not found; set TRUE3D_ENGINES"
    out = {}
    for eng, (sub, name, var) in FILES.items():
        src = open(os.path.join(ENGINES, sub, name), encoding="utf-8").read(); flat = src.replace(" ", "")
        for need in NEEDS[eng]: assert need.replace(" ", "") in flat, "%s/%s no longer contains: %s" % (sub, name, need)
        m = re.search(r"^%s = (lambda v: np\.array\(\[.+?\]\]\))" % var, src, re.M); assert m, "%s/%s: axis map '%s = lambda v: ...' not found" % (sub, name, var)
        out[eng] = eval(m.group(1), {"np": np})
    return out


def _elev(s): return math.degrees(math.asin(max(-1.0, min(1.0, s))))


def nearest_row(elev, EL):  # the first of equal distances wins, as in all three engines (strict <) and np.argmin
    return int(np.argmin([abs(x - elev) for x in EL]))


def pick_model(d, n, EL):   # the reference, in the model's own axes: front = -Y, up = +Z, yaw walks to the object's left (+X)
    yaw = math.degrees(math.atan2(d[0], -d[1])); return math.floor(yaw / (360.0 / n) + 0.5) % n, nearest_row(_elev(d[2]), EL)


def pick_godot(g, n, EL):   # true3d_card.gdshader: mod(floor(yaw / step + 0.5), columns); Python's % is never negative here either
    yaw = math.degrees(math.atan2(g[0], g[2])); return math.floor(yaw / (360.0 / n) + 0.5) % n, nearest_row(_elev(g[1]), EL)


def pick_unity(u, n, EL):   # True3DCard.cs: yaw to 0..360, Mathf.RoundToInt(pos) % n  (RoundToInt and Python's round both send .5 to the even number)
    yaw = math.degrees(math.atan2(-u[0], u[2])); yaw = yaw + 360.0 if yaw < 0 else yaw
    return round(yaw / (360.0 / n)) % n, nearest_row(_elev(u[1]), EL)


def pick_unreal(L, n, EL):  # True3DCardComponent.cpp: Fmod(yaw + 360, 360), FloorToInt(pos + 0.5) % Columns
    yaw = math.fmod(math.degrees(math.atan2(-L[1], L[0])) + 360.0, 360.0)
    return math.floor(yaw / (360.0 / n) + 0.5) % n, nearest_row(_elev(L[2]), EL)


PICK = dict(godot=pick_godot, unity=pick_unity, unreal=pick_unreal)


def made_up_sheet(columns, elevs, name="madeup"):
    """a sheet json with the keys make() of true3d_sheet.py writes, saved and read back from disk; the numbers are invented."""
    info = dict(format="true3d-sheet", version=1, columns=columns, rows=len(elevs), tile=[200, 328], yaw_step_degrees=360.0 / columns,
                yaw_degrees=[360.0 * k / columns for k in range(columns)], elevation_degrees=[float(e) for e in elevs],
                yaw_note="column 0 is the object seen from the front; each next column moves the camera round the object to its left",
                card_size_units=[1.1, 1.8], centre_in_tile=[0.5, 0.47], sphere_diameter_units=2.6, depth_note="depth 1..255 spans the sphere diameter, 0 = empty",
                colour=name + "_sheet.png", depth=name + "_sheet_depth.png", source_pictures=16, source_triangles=12345)
    with tempfile.TemporaryDirectory(prefix="true3d_pick_") as d:
        p = os.path.join(d, name + "_sheet.json")
        with open(p, "w") as f: json.dump(info, f, indent=1)
        with open(p) as f: back = json.load(f)
    assert back["rows"] == len(back["elevation_degrees"]) and abs(back["yaw_step_degrees"] - 360.0 / back["columns"]) < 1e-12
    return back


def all_picks(d, info, maps):
    n, EL = info["columns"], info["elevation_degrees"]; out = {"model": pick_model(d, n, EL)}
    for eng in PICK: out[eng] = PICK[eng](maps[eng](d), n, EL)
    return out


def disagreements(info, dirs, maps):
    bad = []
    for i, d in enumerate(dirs):
        p = all_picks(d, info, maps)
        if len(set(p.values())) != 1:
            bad.append("direction %d  model xyz = (%.6f, %.6f, %.6f)  yaw %.4f  elev %.4f  ->  %s" % (i, d[0], d[1], d[2], math.degrees(math.atan2(d[0], -d[1])) % 360, _elev(d[2]),
                       "  ".join("%s (col %d, row %d)" % (k, v[0], v[1]) for k, v in p.items())))
    return bad


def random_dirs(n, seed):  # even over the whole sphere
    v = np.random.default_rng(seed).normal(size=(n, 3)); return v / np.linalg.norm(v, axis=1, keepdims=True)


def _report(bad, what):
    for line in bad[:40]: print("  DISAGREE", line)
    assert not bad, "%d of the %s get different tiles (the first are listed above)" % (len(bad), what)


def test_sheet_cameras_pick_their_own_tile():
    """every camera the sheet was shot from must get its own column and row in all three engines (default sheet: 16 x 3)."""
    info = made_up_sheet(16, [-15, 10, 35]); maps = axis_maps(); bad = []
    for r, e in enumerate(info["elevation_degrees"]):
        for c, y in enumerate(info["yaw_degrees"]):
            p = all_picks(cam_dir(y, e), info, maps)
            if set(p.values()) != {(c, r)}: bad.append("camera yaw %.1f elev %.1f should be (col %d, row %d), got %s" % (y, e, c, r, p))
    _report(bad, "%d sheet cameras" % (info["columns"] * info["rows"]))


def test_engine_sources_still_hold_the_copied_formulas():
    """the pick_ functions above are copies; this fails when the shader, the C# or the C++ they were copied from changes."""
    missing = []
    for rel, needs in SOURCES.items():
        flat = open(os.path.join(ENGINES, *rel.split("/")), encoding="utf-8").read().replace(" ", "").replace("\t", "")
        missing += ["%s no longer contains: %s" % (rel, n) for n in needs if n.replace(" ", "") not in flat]
    assert not missing, "; ".join(missing)


def test_made_up_sheet_has_the_keys_the_tool_writes():
    """every key of the made-up json is a key make() of tools/true3d_sheet.py writes, and the camera is the tool's own."""
    src = open(os.path.join(TOOLS, "true3d_sheet.py"), encoding="utf-8").read(); info = made_up_sheet(16, [-15, 10, 35])
    gone = [k for k in info if not re.search(r"\b%s=" % k, src)]; assert not gone, "true3d_sheet.py no longer writes: %s" % gone
    d, r, u, f = sheet.cam(0.0, 0.0); assert np.allclose(d, [0, -1, 0]) and np.allclose(u, [0, 0, 1]) and np.allclose(f, [0, 1, 0])   # yaw 0 = seen from the front (-Y), Z up
    assert sheet.cam(90.0, 0.0)[0][0] > 0.999                # the next columns walk the camera to the object's left (+X)


def test_engines_agree_default_sheet():
    """500 random camera directions on the default layout (16 columns, elevations -15, 10, 35)."""
    _report(disagreements(made_up_sheet(16, [-15, 10, 35]), random_dirs(N_DIRS, 20261213), axis_maps()), "%d random directions (16 x 3 sheet)" % N_DIRS)


def test_engines_agree_odd_sheet():
    """500 more on a layout nobody tuned for: 12 columns, four elevations that are not evenly spaced."""
    _report(disagreements(made_up_sheet(12, [-40, -5, 20, 65]), random_dirs(N_DIRS, 7), axis_maps()), "%d random directions (12 x 4 sheet)" % N_DIRS)


def boundary_note(columns=16):
    """not a pass/fail check: a camera EXACTLY half-way between two columns (pos = k + 0.5). floor(pos + 0.5) takes the higher
    column; Unity's RoundToInt goes to the even one. Returns how many of the exact half-way positions Unity answers differently."""
    return sum((math.floor(k + 0.5 + 0.5) % columns) != (round(k + 0.5) % columns) for k in range(columns))


if __name__ == "__main__":
    import time, traceback
    t0 = time.time(); bad = 0; tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for name, fn in tests:
        try: fn(); print("PASS", name)
        except Exception: bad += 1; print("FAIL", name); traceback.print_exc(limit=1)
    print("note: of the 16 exact half-way yaws of a 16-column sheet (pos = k + 0.5), Unity's round-to-even differs from floor(pos + 0.5) at %d; zero-width cases, no random direction lands on one" % boundary_note(16))
    print("%d tests, %d failed, %.2f s" % (len(tests), bad, time.time() - t0)); sys.exit(1 if bad else 0)
