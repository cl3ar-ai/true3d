# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""test_skin.py: CPU checks of the picture handling in tools/skin.py apply, tools/skin_prepare.py and
tools/skin_match_grey.py. No Blender, no graphics card: every check builds small synthetic pictures in a temp
folder, copies the tool there (the tools find their folders from their own place on disk) and runs it as a
command. For skin.py apply the later steps (game check, compress, spin video) are replaced by tiny stand-ins,
so only the picture loop, the name matching and the report are the real code.
Run:  python tests/test_skin.py      (plain functions, no pytest needed; pytest can collect them too)
The tools folder is found from this file's place in the repository (../tools), or from the TRUE3D_TOOLS variable.
skin.py apply calls powershell for its game check, so the apply checks need Windows; elsewhere they are skipped.
Checks named test_known_* pin down behaviour that is a defect or a trap today; they are expected to need
changing when the tool is fixed."""
import json, math, os, shutil, subprocess, sys, tempfile, time, traceback
from pathlib import Path
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
def _tools_dir():
    if os.environ.get("TRUE3D_TOOLS"): return Path(os.environ["TRUE3D_TOOLS"])
    for p in Path(__file__).resolve().parents:
        if (p / "tools" / "skin.py").exists(): return p / "tools"
    raise SystemExit("tools/skin.py not found; set TRUE3D_TOOLS")


TOOLS = _tools_dir()
PY = sys.executable
try: from pytest import skip as _pskip; Skip = _pskip.Exception
except Exception:
    class Skip(Exception): pass
_tmp = []


def app(*tools):
    """A throw-away app folder with tools/<the named tools>."""
    root = Path(tempfile.mkdtemp(prefix="true3d_skin_")); _tmp.append(root); (root / "tools").mkdir()
    for t in tools: shutil.copyfile(TOOLS / t, root / "tools" / t)
    return root


def run(root, tool, *args):
    p = subprocess.run([PY, str(root / "tools" / tool)] + [str(a) for a in args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=str(root), timeout=100)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def rgba(path, arr): Path(path).parent.mkdir(parents=True, exist_ok=True); Image.fromarray(np.asarray(arr, np.uint8), "RGBA").save(path)
def rgb(path, arr): Path(path).parent.mkdir(parents=True, exist_ok=True); Image.fromarray(np.asarray(arr, np.uint8), "RGB").save(path)
def read(path): return np.array(Image.open(path).convert("RGBA"))


# ---------------------------------------------------------------- skin.py apply
H, W = 24, 32
def disc():
    y, x = np.mgrid[:H, :W]; return ((x - 16) ** 2 + (y - 12) ** 2) < 81

DIRS = [dict(name="front"), dict(d=[0, -1, 0]), dict(d=[math.cos(math.radians(30)), 0, 0.5]), dict(d=[-math.cos(math.radians(30)), 0, -0.5]),
        dict(d=[math.sin(math.radians(359.6)), -math.cos(math.radians(359.6)), 0]), dict(d=[0, 1, 0]), dict(d=[0, 0, 1.0000001])]
NAMES = ["front.png", "p01_yaw000_elev+00.png", "p02_yaw090_elev+30.png", "p03_yaw270_elev-30.png", "p04_yaw000_elev+00.png", "p05_yaw180_elev+00.png", "p06_yaw180_elev+90.png"]
_apply = {}


def apply_once():
    """One run of skin.py apply over seven views, shared by the apply checks."""
    if _apply: return _apply
    if not shutil.which("powershell"): raise Skip("skin.py apply needs powershell")
    root = app("skin.py"); T = root / "tools"
    (T / "game_check.ps1").write_text("exit 0\n")
    (T / "pack.py").write_text("import os,sys\nos.makedirs(sys.argv[2])\nopen(os.path.join(sys.argv[2],'model.bin'),'wb').write(b'x'*7)\nopen(os.path.join(sys.argv[2],'args.txt'),'w').write(' '.join(sys.argv[3:]))\n")
    (T / "animate.py").write_text("import os,sys\nos.makedirs(sys.argv[2],exist_ok=True)\nopen(os.path.join(sys.argv[2],'spin.mp4'),'wb').write(b'v')\n")
    views = root / "work" / "skin_obj" / "views"; pool = views / "pool"; pool.mkdir(parents=True); (root / "out" / "obj_skins").mkdir(parents=True)
    m = disc()
    for i in range(len(DIRS)):
        np.savez(pool / ("v%04d_d.npz" % i), d=np.where(m, 2.0 + i, 0.0).astype(np.float32))
        px = np.zeros((H, W, 4), np.uint8); px[m] = (100, 100 + i, 100, 255); rgba(pool / ("v%04d.png" % i), px)
    json.dump(dict(pool=DIRS, triangles=12), open(views / "meta.json", "w"))
    ed = root / "edited"; ed.mkdir()
    rgb(ed / NAMES[0], np.full((H, W, 3), (255, 0, 0)))                                  # 0: opaque, no alpha, paint everywhere
    rgb(ed / NAMES[1], np.full((2 * H, 2 * W, 3), (0, 255, 0)))                          # 1: twice the size
    #                                                                                      2: missing
    t = np.zeros((H, W, 4), np.uint8); t[..., :3] = (0, 0, 255); rgba(ed / NAMES[3], t)  # 3: right size, alpha 0 everywhere
    rgb(ed / NAMES[4].replace(".png", ".jpg"), np.full((H, W, 3), (9, 9, 9)))            # 4: saved as .jpg -> not a match
    rgb(ed / NAMES[5], np.full((40, 20, 3), (255, 255, 0)))                              # 5: another shape altogether
    rgb(ed / "unrelated.png", np.full((H, W, 3), (1, 2, 3)))                             # ignored
    rc, txt = run(root, "skin.py", "apply", "obj", ed, "lbl")
    _apply.update(root=root, rc=rc, txt=txt, sd=views / "skin_lbl", views=views, m=m)
    return _apply


def test_apply_runs_and_counts():
    r = apply_once(); assert r["rc"] == 0, r["txt"]
    assert "edited pictures used: 4 of 7 (2 resized back)" in r["txt"], r["txt"]
    rep = json.load(open(r["root"] / "out" / "obj_skins" / "lbl" / "report.json"))
    assert (rep["pictures"], rep["edited_pictures_used"], rep["resized_back"], rep["true3d_bytes"], rep["filter"]) == (7, 4, 2, 7 + len("--n 7 --mode q90 --half-depth --src skin_lbl"), None), rep


def test_apply_names_from_directions():
    r = apply_once(); meta = json.load(open(r["views"] / "meta.json"))
    assert meta["skin_lbl"] == meta["pool"] and len(meta["pool"]) == 7
    # the names skin.py looked for are proved by which edits were taken: 0, 1, 3, 5 matched (colours below), 2, 4, 6 kept
    for i, col in [(0, (255, 0, 0)), (1, (0, 255, 0)), (3, (0, 0, 255)), (5, (255, 255, 0)), (2, (100, 102, 100)), (4, (100, 104, 100)), (6, (100, 106, 100))]:
        assert tuple(read(r["sd"] / ("v%04d.png" % i))[12, 16, :3]) == col, (i, NAMES[i])


def test_apply_outline_is_the_original():
    r = apply_once(); m = r["m"]
    for i in range(7):
        px = read(r["sd"] / ("v%04d.png" % i)); assert px.shape == (H, W, 4)
        assert (px[..., 3] == np.where(m, 255, 0)).all(), i          # alpha = depth outline, whatever the edit's alpha was
        assert (px[~m] == 0).all(), i                                # paint outside the outline is dropped
        d = np.load(r["sd"] / ("v%04d_d.npz" % i))["d"]; assert (d[m] == 2.0 + i).all() and (d[~m] == 0).all()


def test_apply_resized_back_keeps_colour():
    r = apply_once(); m = r["m"]
    assert (read(r["sd"] / "v0001.png")[m][:, :3] == (0, 255, 0)).all()       # 64x48 -> 32x24
    assert (read(r["sd"] / "v0005.png")[m][:, :3] == (255, 255, 0)).all()     # 20x40 stretched to 32x24 without a word


def test_apply_alpha_of_the_edit_is_ignored():
    r = apply_once(); assert (read(r["sd"] / "v0003.png")[r["m"]] == (0, 0, 255, 255)).all()   # fully transparent edit still paints


def test_known_apply_wrong_extension_is_silently_not_used():
    r = apply_once(); assert (read(r["sd"] / "v0004.png")[r["m"]][:, :3] == (100, 104, 100)).all()
    assert "jpg" not in r["txt"] and "unrelated" not in r["txt"]      # no line tells the user two files in the folder were not used


def test_apply_packs_the_skin_set():
    r = apply_once(); a = open(r["root"] / "out" / "obj_skins" / "lbl" / "true3d" / "args.txt").read()
    assert a == "--n 7 --mode q90 --half-depth --src skin_lbl", a
    assert (r["root"] / "out" / "obj_skins" / "lbl" / "obj_lbl_spin.mp4").exists()


def test_known_no_arguments_is_an_index_error():
    root = app("skin.py"); rc, txt = run(root, "skin.py"); assert rc != 0 and "IndexError" in txt


# ---------------------------------------------------------------- skin_prepare.py
def prep(orig_rgb=(200, 200, 200), edited=None, pair="Edited Front.png=01_front"):
    root = app("skin_prepare.py"); o = np.zeros((64, 64, 4), np.uint8); o[8:56, 16:48] = orig_rgb + (255,)
    rgba(root / "out" / "obj_skins" / "pictures_to_edit" / "01_front.png", o)
    if edited is not None: rgb(root / "ed" / pair.rsplit("=", 1)[0], edited)
    rc, txt = run(root, "skin_prepare.py", "obj", root / "ed", root / "aligned", pair)
    return root, o, rc, txt

def edited_rect():
    e = np.full((128, 128, 3), 255, np.uint8); e[20:120, 40:100] = (220, 30, 30); return e

def edited_ellipse():
    y, x = np.mgrid[:128, :128]; e = np.full((128, 128, 3), 255, np.uint8); e[((x - 69.5) / 30) ** 2 + ((y - 69.5) / 50) ** 2 <= 1] = (220, 30, 30); return e


def test_prepare_renamed_resized_moved_opaque():
    root, o, rc, txt = prep(edited=edited_rect()); assert rc == 0, txt
    out = read(root / "aligned" / "01_front.png"); assert out.shape == (64, 64, 4)
    assert (out[..., 3] == o[..., 3]).all()                           # outline untouched
    assert (out[o[..., 3] == 0] == 0).all()                           # nothing outside it
    assert (np.abs(out[12:52, 20:44, :3].astype(int) - (220, 30, 30)) <= 2).all()   # the edit fills the original box
    assert "stretch x 0.533 y 0.480 (ratio 1.111)" in txt and "kept on 0.0 %" in txt, txt
    sheet = Image.open(root / "aligned" / "_check_original_above_aligned_below.jpg"); assert sheet.size == (200, 400)


def test_prepare_rim_keeps_original_paint():
    root, o, rc, txt = prep(edited=edited_ellipse()); assert rc == 0, txt
    out = read(root / "aligned" / "01_front.png")
    assert tuple(out[8, 16]) == (200, 200, 200, 255) and tuple(out[55, 47]) == (200, 200, 200, 255)   # box corners: edit has only background there
    assert (np.abs(out[32, 32, :3].astype(int) - (220, 30, 30)) <= 2).all()
    kept = float(txt.split("kept on")[1].split("%")[0]); assert 15 < kept < 28, txt                  # 1 - pi/4 = 21.5 %


def test_known_prepare_dark_original_takes_background():
    """Docstring: where the edit has only background but the original has paint, the original stays.
    Today a dark original pixel (r+g+b < 150) takes the edit's BACKGROUND colour instead (the 'olum < 150' term)."""
    root, o, rc, txt = prep(orig_rgb=(30, 30, 30), edited=edited_ellipse()); assert rc == 0, txt
    out = read(root / "aligned" / "01_front.png")
    assert tuple(out[8, 16]) == (255, 255, 255, 255), out[8, 16]      # white background painted onto the object's corner
    assert "kept on 0.0 %" in txt


def test_known_prepare_object_filling_the_frame_is_dropped():
    """The background colour is the median of the top and bottom 8 rows; an edit cropped tight to the object
    makes the OBJECT the background: its paint is thrown away, the margins are taken as the object, exit 0."""
    e = np.full((128, 128, 3), 255, np.uint8); e[:, 20:108] = (220, 30, 30)
    root, o, rc, txt = prep(edited=e); assert rc == 0, txt
    out = read(root / "aligned" / "01_front.png")
    assert tuple(out[32, 32, :3]) == (200, 200, 200) and tuple(out[32, 17, :3]) == (255, 255, 255), (out[32, 32], out[32, 17])
    assert "kept on 68.8 %" in txt, txt                                 # no red anywhere: none of the edit's paint arrived
    assert not ((out[..., 0] > 150) & (out[..., 1] < 100)).any()


def test_known_prepare_blank_edit_is_a_traceback():
    root, o, rc, txt = prep(edited=np.full((128, 128, 3), 255, np.uint8)); assert rc != 0 and "ValueError" in txt, txt


def test_known_prepare_equals_sign_in_file_name():
    root, o, rc, txt = prep(edited=edited_rect(), pair="a=b.png=01_front"); assert rc != 0 and "ValueError" in txt, txt


# ---------------------------------------------------------------- skin_match_grey.py
def grad(seed, lo=50, hi=200):
    """A 40x40 picture: object = the inner 30x30, a colour ramp so a line can be fitted; outside transparent black."""
    r = np.random.RandomState(seed); o = np.zeros((40, 40, 4), np.uint8); o[5:35, 5:35, :3] = r.randint(lo, hi + 1, (30, 30, 3)); o[5:35, 5:35, 3] = 255; return o

def tone(o, gain, off, stripe=(255, 255, 255)):
    e = o.copy(); e[..., :3] = np.clip(o[..., :3] * gain + off, 0, 255).round()
    if stripe: e[18:22, 5:35, :3] = stripe                                           # a painted band
    e[o[..., 3] == 0, :3] = 0; return e

def grey(files_o, files_a, *specs):
    root = app("skin_match_grey.py")
    for k, v in files_o.items(): rgba(root / "O" / k, v)
    for k, v in files_a.items(): rgba(root / "A" / k, v)
    rc, txt = run(root, "skin_match_grey.py", root / "O", root / "A", root / "D", *specs); return root, rc, txt


def test_grey_learns_the_line_and_applies_it():
    a, b, c = grad(1), grad(2), grad(3)
    root, rc, txt = grey({"a.png": a, "b.png": b, "c.png": c}, {"a.png": tone(a, 0.8, 10), "b.png": tone(b, 0.8, 10)}, "c=a,b"); assert rc == 0, txt
    out = read(root / "D" / "c.png"); m = c[..., 3] > 0
    want = np.clip(c[..., :3] * 0.8 + 10, 0, 255)
    assert np.abs(out[m][:, :3] - want[m]).max() <= 2, np.abs(out[m][:, :3] - want[m]).max()
    assert (out[..., 3] == c[..., 3]).all()                                           # outline kept
    assert (read(root / "D" / "a.png") == tone(a, 0.8, 10)).all()                     # edited pictures copied as they are
    assert "wrote 3 pictures" in txt, txt


def test_grey_averages_two_neighbours():
    a, b, c = grad(1), grad(2), grad(3)
    root, rc, txt = grey({"a.png": a, "b.png": b, "c.png": c}, {"a.png": tone(a, 0.9, 0, None), "b.png": tone(b, 0.7, 20, None)}, "c=a,b"); assert rc == 0, txt
    out = read(root / "D" / "c.png"); m = c[..., 3] > 0; want = c[..., :3] * 0.8 + 10
    assert np.abs(out[m][:, :3] - want[m]).max() <= 2


def test_grey_painted_band_does_not_bend_the_line():
    a, c = grad(1), grad(3)
    root, rc, txt = grey({"a.png": a, "c.png": c}, {"a.png": tone(a, 1.0, 0)}, "c=a"); assert rc == 0, txt
    assert (read(root / "D" / "c.png") == c).all(), "an edit that left the bare surface alone must leave the unedited picture alone"


def test_known_grey_painted_band_of_like_brightness_bends_the_line():
    """'Bare surface' is judged on mean brightness alone (within 35), so paint of another hue but a like brightness
    is fitted as if it were bare surface. Here the bare surface was not changed at all, yet the unedited picture is."""
    a, c = grad(1), grad(3)
    root, rc, txt = grey({"a.png": a, "c.png": c}, {"a.png": tone(a, 1.0, 0, (255, 0, 255))}, "c=a"); assert rc == 0, txt
    d = np.abs(read(root / "D" / "c.png").astype(int) - c)[c[..., 3] > 0]; assert d.max() >= 3, d.max()
    test_known_grey_painted_band_of_like_brightness_bends_the_line.note = txt


def test_known_grey_transparent_pixels_get_the_offset():
    a, c = grad(1), grad(3)
    root, rc, txt = grey({"a.png": a, "c.png": c}, {"a.png": tone(a, 0.8, 10)}, "c=a"); assert rc == 0, txt
    out = read(root / "D" / "c.png"); assert out[0, 0, 3] == 0 and 8 <= out[0, 0, 0] <= 12, out[0, 0]   # colour under alpha 0 is no longer 0


def test_known_grey_flat_neighbour_gives_a_made_up_line():
    """A neighbour whose object is one flat colour cannot give a line (one point): polyfit answers anyway."""
    a = grad(1); a[5:35, 5:35, :3] = 120; e = a.copy(); e[5:35, 5:35, :3] = 100; c = grad(3)
    root, rc, txt = grey({"a.png": a, "c.png": c}, {"a.png": e}, "c=a")
    assert rc == 0, txt
    out = read(root / "D" / "c.png"); m = c[..., 3] > 0
    assert np.abs(out[m][:, :3].astype(float) - (c[m][:, :3] - 20.0)).max() > 5       # not the plain 'minus 20' a person would expect
    test_known_grey_flat_neighbour_gives_a_made_up_line.note = txt


def test_known_grey_no_plain_pixels_is_a_traceback():
    a, c = grad(1), grad(3); e = a.copy(); e[..., :3] = a[..., :3] // 4                 # every pixel far from the original
    root, rc, txt = grey({"a.png": a, "c.png": c}, {"a.png": e}, "c=a"); assert rc != 0 and "Traceback" in txt, txt


def test_known_grey_size_mismatch_is_a_traceback():
    a, c = grad(1), grad(3); e = np.array(Image.fromarray(tone(a, 0.8, 10), "RGBA").resize((80, 80)))
    root, rc, txt = grey({"a.png": a, "c.png": c}, {"a.png": e}, "c=a"); assert rc != 0 and "ValueError" in txt, txt


def test_known_grey_upper_case_extension_not_counted():
    a, c = grad(1), grad(3)
    root, rc, txt = grey({"a.png": a, "c.png": c}, {"a.png": tone(a, 0.8, 10), "x.PNG": a}, "c=a"); assert rc == 0, txt
    assert (root / "D" / "x.PNG").exists() and "wrote 2 pictures" in txt, txt           # three were written


if __name__ == "__main__":
    t0 = time.time(); bad = 0; skipped = 0; fns = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for k, fn in fns:
        try:
            fn(); print("ok  ", k)
            if "-v" in sys.argv and hasattr(fn, "note"): print(fn.note)
        except Skip as e: skipped += 1; print("skip", k, e)
        except Exception: bad += 1; print("FAIL", k); traceback.print_exc(limit=3)
    for p in _tmp: shutil.rmtree(p, ignore_errors=True)
    print("%d checks, %d failed, %d skipped, %.1f s" % (len(fns), bad, skipped, time.time() - t0)); sys.exit(1 if bad else 0)
