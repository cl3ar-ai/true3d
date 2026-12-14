# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""test_app_jobs.py: checks for the helper functions of tools/true3d_app.py (clean, paths, originals, run, job_build, job_skin).
The command runner is replaced by a recorder, so no Blender, no graphics card and no window is used; every file is written in a
temporary folder and removed afterwards. Needs only pillow.

Run:  python test_app_jobs.py            (no pytest needed; with pytest the test_* functions are collected as usual)
The tools folder is found from this file's place in the repository (../tools), or from the TRUE3D_TOOLS variable.
Functions named test_* must pass. Functions named defect_* show a known weakness: they return a sentence while the weakness is
still there and None once it is fixed; they never fail the run."""
import importlib.util, os, shutil, sys, tempfile, time, traceback, types
from pathlib import Path
from PIL import Image


def _tools_dir():
    if os.environ.get("TRUE3D_TOOLS"): return Path(os.environ["TRUE3D_TOOLS"])
    for p in Path(__file__).resolve().parents:
        if (p / "tools" / "true3d_app.py").is_file(): return p / "tools"
    raise SystemExit("tools/true3d_app.py not found; set TRUE3D_TOOLS")


TOOLS = _tools_dir()
_spec = importlib.util.spec_from_file_location("true3d_app_under_test", TOOLS / "true3d_app.py")
app = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(app)        # importing opens no window and starts no command

STEMS = sorted(app.NEIGH)                       # the 16 angle names


class Box:
    """A temporary app folder with the runner replaced by a recorder. fail_on = a word in a step's label that makes that step stop."""
    def __init__(self, fail_on=None):
        self.root = tempfile.mkdtemp(prefix="true3d_appjobs_"); self.calls = []; self.said = []; self.fail_on = fail_on
        self.keep = (app.APP, app.T, app.run, app.game_open)
        app.APP = self.root; app.T = os.path.join(self.root, "tools"); app.run = self.rec; app.game_open = lambda: False

    def rec(self, say, log, label, cmd):
        self.calls.append((label, list(cmd))); log.write("recorded: %s\n" % label)
        if self.fail_on and self.fail_on in label: raise app.Stop(label + " FAILED (recorder)")
        return ""

    def say(self, s): self.said.append(s)

    def make_originals(self, name, size=(8, 8), stems=None):
        pe = os.path.join(app.paths(name)[0], "pictures_to_edit"); os.makedirs(pe, exist_ok=True); os.makedirs(app.paths(name)[1], exist_ok=True)
        for s in (STEMS if stems is None else stems): Image.new("RGBA", size, (10, 20, 30, 255)).save(os.path.join(pe, s + ".png"))
        return pe

    def folder(self, files):
        """files: {file name: (mode, size)} -> a folder of edited pictures"""
        d = tempfile.mkdtemp(prefix="edited_", dir=self.root)
        for f, (mode, size) in files.items():
            im = Image.new(mode, size, 128 if mode == "L" else (200, 0, 0, 255)[:len(mode)])
            if f.lower().endswith((".jpg", ".jpeg")): im = im.convert("RGB")
            im.save(os.path.join(d, f), "PNG" if f.lower().endswith(".png") else None)
        return d

    def close(self):
        app.APP, app.T, app.run, app.game_open = self.keep; shutil.rmtree(self.root, ignore_errors=True)


def boxed(fn):
    def inner():
        b = Box()
        try: return fn(b)
        finally: b.close()
    inner.__name__ = fn.__name__; inner.__doc__ = fn.__doc__; return inner


def stopped(call):
    try: call()
    except app.Stop as e: return str(e)
    return None


RGBA, SAME = "RGBA", (8, 8)

# ------------------------------------------------------------------ the table of names
def test_neighbour_table_is_closed():
    assert len(STEMS) == 16 and [s[:2] for s in STEMS] == ["%02d" % i for i in range(1, 17)]
    for s, v in app.NEIGH.items():
        for x in v.split(","): assert x in app.NEIGH and x != s, (s, x)
    assert sorted(app.ORDER.split(",")) == [s[:2] for s in STEMS]
    assert app.ORDER.startswith("01")


def test_no_angle_name_is_the_start_of_another():
    for a in STEMS:
        for b in STEMS: assert a == b or not b.startswith(a)


# ------------------------------------------------------------------ clean
def test_clean():
    assert app.clean("Winged Knight v2") == "Winged_Knight_v2"
    assert app.clean("a..b//c") == "a_b_c"
    assert app.clean("  -name-  ") == "name"
    assert app.clean("keep_under_score9") == "keep_under_score9"
    assert app.clean("") == "object" and app.clean("___") == "object" and app.clean("!!!") == "object"
    assert app.clean("..\\..\\evil") == "evil"                      # nothing that can leave the out folder
    for s in ("x y", "a/b\\c:d", "ünï", "tab\there"):
        c = app.clean(s); assert c and all(ch.isalnum() or ch == "_" for ch in c) and c.isascii(), c
        assert app.clean(c) == c                                     # cleaning twice changes nothing


# ------------------------------------------------------------------ paths, originals
@boxed
def test_paths(b):
    base, wk = app.paths("cup")
    assert base == os.path.join(b.root, "out", "cup_skins") and wk == os.path.join(b.root, "work", "skin_cup")
    assert not os.path.exists(base) and not os.path.exists(wk)       # paths() makes nothing


@boxed
def test_originals(b):
    assert app.originals("nothing_here") == []
    pe = b.make_originals("cup")
    for extra in ("notes.txt", "_helper.png", "front.png", "1_front.png", "01_front.jpg"): open(os.path.join(pe, extra), "wb").close()
    got = app.originals("cup")
    assert got == [s + ".png" for s in STEMS], got


# ------------------------------------------------------------------ run (the real one, with subprocess replaced)
class _FakeSub:
    PIPE = -1; STDOUT = -2
    def __init__(self, code, out): self.code, self.out, self.seen = code, out, []
    def run(self, cmd, **kw): self.seen.append((cmd, kw)); return types.SimpleNamespace(returncode=self.code, stdout=self.out)


class _Log:
    def __init__(self): self.t = ""
    def write(self, s): self.t += s
    def flush(self): pass


def _real_run(code, out, game=False):
    keep = (app.subprocess, app.game_open); fake = _FakeSub(code, out); app.subprocess = fake; app.game_open = lambda: game
    log = _Log(); said = []
    try:
        try: res = app.run(said.append, log, "step one", ["prog", "a", "b"])
        except app.Stop as e: res = e
    finally: app.subprocess, app.game_open = keep
    return res, fake, log, said


def test_run_ok_writes_log_and_env():
    res, fake, log, said = _real_run(0, b"hello\n")
    assert res == "hello\n" and len(fake.seen) == 1
    cmd, kw = fake.seen[0]
    assert cmd == ["prog", "a", "b"] and kw["cwd"] == app.APP
    assert kw["env"]["SL_PAINT_ORDER"] == app.ORDER and kw["env"]["OPENBLAS_NUM_THREADS"] == "1"
    assert "$ prog a b" in log.t and "hello" in log.t and "exit 0" in log.t and "step one" in log.t
    assert said[0] == "step one ..." and "done" in said[-1]


def test_run_failure_stops_with_the_tail():
    res, fake, log, said = _real_run(3, b"x" * 5000 + b"THE END")
    assert isinstance(res, app.Stop) and "step one FAILED" in str(res) and str(res).endswith("THE END") and len(str(res)) < 1400
    assert "exit 3" in log.t


def test_run_game_open_starts_nothing():
    res, fake, log, said = _real_run(0, b"", game=True)
    assert isinstance(res, app.Stop) and fake.seen == [] and log.t == "" and said == []


def test_run_bad_bytes_do_not_crash():
    res, fake, log, said = _real_run(0, b"\xff\xfe ok")
    assert isinstance(res, str) and res.endswith(" ok")


# ------------------------------------------------------------------ job_build
def _model(b, name="My Cup.glb", data=b"model-1"):
    p = os.path.join(b.root, name); open(p, "wb").write(data); return p


@boxed
def test_build_first_time_takes_pictures_then_builds(b):
    m = _model(b); name, label = app.job_build(m, b.say)
    assert (name, label) == ("My_Cup", "original") and len(b.calls) == 2
    c1, c2 = b.calls[0][1], b.calls[1][1]
    assert c1[0] == app.PY and c1[1:] == [os.path.join(app.T, "skin.py"), "photos", m, "My_Cup"]
    assert c2[1:] == [os.path.join(app.T, "skin.py"), "apply", "My_Cup", os.path.join(app.paths("My_Cup")[0], "pictures_to_edit"), "original"]
    assert len(open(os.path.join(app.paths("My_Cup")[1], "model.sha256")).read()) == 64
    assert os.path.isfile(os.path.join(app.paths("My_Cup")[0], "APP_LOG.txt")) and b.said[-1].startswith("READY: ")


@boxed
def test_build_keeps_pictures_of_the_same_file(b):
    m = _model(b); app.job_build(m, b.say); b.make_originals("My_Cup"); b.calls.clear()
    app.job_build(m, b.say)
    assert [c[1][2] for c in b.calls] == ["apply"] and any("kept" in s for s in b.said)


@boxed
def test_build_keeps_pictures_when_no_mark_exists(b):
    b.make_originals("My_Cup"); app.job_build(_model(b), b.say)
    assert [c[1][2] for c in b.calls] == ["apply"]


@boxed
def test_build_retakes_pictures_when_the_file_changed(b):
    m = _model(b); app.job_build(m, b.say); b.make_originals("My_Cup"); b.calls.clear()
    open(m, "wb").write(b"model-2"); app.job_build(m, b.say)
    assert [c[1][2] for c in b.calls] == ["photos", "apply"]


@boxed
def test_build_retakes_when_pictures_are_missing(b):
    m = _model(b); app.job_build(m, b.say); b.make_originals("My_Cup", stems=STEMS[:15]); b.calls.clear()
    app.job_build(m, b.say)
    assert [c[1][2] for c in b.calls] == ["photos", "apply"]


# ------------------------------------------------------------------ job_skin: which picture is which angle
def _skin(b, files, label="red", name="cup"):
    d = b.folder(files); out = app.job_skin(name, d, label, b.say); return d, out


def _prepare_pairs(b):
    for lab, cmd in b.calls:
        if os.path.basename(cmd[1]) == "skin_prepare.py": return cmd[5:]
    return None


def _aligned(label, name="cup"): return os.path.join(app.paths(name)[1], "edited_" + label + "_aligned")


@boxed
def test_skin_needs_16_originals(b):
    b.make_originals("cup", stems=STEMS[:15])
    msg = stopped(lambda: _skin(b, {"01_front.png": (RGBA, SAME)}))
    assert msg and "no pictures yet" in msg and b.calls == []


@boxed
def test_skin_exact_name_same_size_is_copied_not_lined_up(b):
    b.make_originals("cup"); d, (name, label) = _skin(b, {"01_front.png": (RGBA, SAME)})
    assert (name, label) == ("cup", "red") and _prepare_pairs(b) is None
    assert os.listdir(_aligned("red")) == ["01_front.png"]
    assert Image.open(os.path.join(_aligned("red"), "01_front.png")).getpixel((0, 0)) == (200, 0, 0, 255)


@boxed
def test_skin_other_size_mode_or_type_goes_to_lining_up(b):
    b.make_originals("cup")
    _skin(b, {"01_front.png": (RGBA, (16, 16)), "02_front_left.png": ("RGB", SAME), "03_left_side.jpg": ("RGB", SAME), "04_back_left.png": (RGBA, SAME)})
    assert _prepare_pairs(b) == ["01_front.png=01_front", "02_front_left.png=02_front_left", "03_left_side.jpg=03_left_side"]
    cmd = [c for _, c in b.calls if os.path.basename(c[1]) == "skin_prepare.py"][0]
    assert cmd[2] == "cup" and cmd[4] == _aligned("red") and os.path.isdir(cmd[3])
    assert os.listdir(_aligned("red")) == ["04_back_left.png"]


@boxed
def test_skin_name_matching_table(b):
    """the rule: the file name (no ending, lower case) is an angle name, or starts with one followed by something that is not a letter"""
    b.make_originals("cup")
    good = {"05_back (2).png": "05_back", "05_BACK.PNG": None, "01_Front-edit.png": "01_front", "02_front_left_v2.png": "02_front_left",
            "03_left_side2.png": "03_left_side", "09_from_above_front.final.webp": "09_from_above_front", "16_from_below_front_right copy.jpeg": "16_from_below_front_right"}
    bad = ["05_backright.png", "front.png", "5_back.png", "01.png", "01_fron.png", "x01_front.png", "17_extra.png", "01_frontal.png"]
    skipped = ["_01_front.png", "01_front.txt", "01_front.gif"]
    files = {f: (RGBA, (16, 16)) for f in list(good) + bad if f != "05_BACK.PNG"}
    d = b.folder(files)
    for f in skipped: open(os.path.join(d, f), "wb").close()
    app.job_skin("cup", d, "red", b.say)
    got = dict(p.rsplit("=", 1) for p in _prepare_pairs(b))
    assert got == {f: s for f, s in good.items() if s}, got
    note = [s for s in b.said if s.startswith("NOT USED")]
    assert len(note) == 1 and all(f in note[0] for f in bad) and not any(f in note[0] for f in skipped + list(good))


@boxed
def test_skin_upper_case_file_is_matched(b):
    b.make_originals("cup"); _skin(b, {"05_BACK.PNG": (RGBA, SAME)})
    assert os.listdir(_aligned("red")) == ["05_back.png"] and _prepare_pairs(b) is None


@boxed
def test_skin_nothing_usable_stops_before_any_command(b):
    b.make_originals("cup")
    msg = stopped(lambda: _skin(b, {"holiday.png": (RGBA, SAME)}))
    assert msg and "nothing to build" in msg and b.calls == [] and any("holiday.png" in s for s in b.said)
    assert not os.path.exists(_aligned("red"))


# ------------------------------------------------------------------ job_skin: toning the unedited angles, the last step
@boxed
def test_skin_toning_spec_uses_only_edited_neighbours(b):
    pe = b.make_originals("cup"); _skin(b, {"01_front.png": (RGBA, SAME), "05_back.png": (RGBA, SAME)})
    labels = [l for l, _ in b.calls]; assert len(b.calls) == 2 and labels[0].startswith("2 of 3") and labels[1].startswith("3 of 3")
    cmd = b.calls[0][1]; final = os.path.join(app.paths("cup")[1], "edited_red")
    assert cmd[1:5] == [os.path.join(app.T, "skin_match_grey.py"), pe, _aligned("red"), final]
    spec = dict(s.split("=") for s in cmd[5:])
    assert spec == {"02_front_left": "01_front", "08_front_right": "01_front", "04_back_left": "05_back", "06_back_right": "05_back"}, spec
    assert "Toning 4 unedited" in labels[0]
    assert b.calls[1][1][1:] == [os.path.join(app.T, "skin.py"), "apply", "cup", final, "red"]
    assert any(s.startswith("Edited angles: 2 of 16") for s in b.said)


@boxed
def test_skin_spec_keeps_the_order_of_the_table(b):
    b.make_originals("cup"); _skin(b, {s + ".png": (RGBA, SAME) for s in STEMS if s != "11_from_above_back"})
    assert b.calls[0][1][5:] == ["11_from_above_back=" + app.NEIGH["11_from_above_back"]]


@boxed
def test_skin_all_16_edited_skips_toning_and_copies(b):
    b.make_originals("cup"); _skin(b, {s + ".png": (RGBA, SAME) for s in STEMS})
    assert len(b.calls) == 1 and b.calls[0][0].startswith("3 of 3")
    final = os.path.join(app.paths("cup")[1], "edited_red")
    assert sorted(os.listdir(final)) == [s + ".png" for s in STEMS]
    assert any("Edited angles: 16 of 16. Unedited: none" in s for s in b.said)


# ------------------------------------------------------------------ job_skin: nothing is overwritten
@boxed
def test_skin_label_never_original_and_never_reused(b):
    b.make_originals("cup"); base = app.paths("cup")[0]; one = {"01_front.png": (RGBA, SAME)}
    assert _skin(b, one, "original")[1][1] == "original_2"
    os.makedirs(os.path.join(base, "red")); assert _skin(b, one, "red")[1][1] == "red_2"
    os.makedirs(os.path.join(base, "red_2")); assert _skin(b, one, "red")[1][1] == "red_3"
    assert _skin(b, one, "")[1][1] == "skin" and _skin(b, one, None)[1][1] == "skin"
    assert _skin(b, one, "my red skin!")[1][1] == "my_red_skin"


@boxed
def test_skin_log_is_written(b):
    b.make_originals("cup"); _skin(b, {"01_front.png": (RGBA, SAME)})
    t = open(os.path.join(app.paths("cup")[0], "APP_LOG.txt"), encoding="utf-8").read()
    assert "recorded: 2 of 3" in t and "recorded: 3 of 3" in t


# ------------------------------------------------------------------ known weaknesses (reported, never failing)
@boxed
def defect_two_files_for_one_angle(b):
    b.make_originals("cup"); _skin(b, {"05_back.png": (RGBA, (16, 16)), "05_back (2).png": (RGBA, (16, 16))})
    p = _prepare_pairs(b)
    if p and len(p) == 2 and not any("05_back" in s and ("twice" in s or "two" in s.lower()) for s in b.said):
        return "job_skin: two files for one angle are both sent on (%s) without a word; the later one silently wins" % ", ".join(p)


@boxed
def defect_extra_png_beside_the_originals(b):
    pe = b.make_originals("cup"); Image.new("RGBA", SAME).save(os.path.join(pe, "05_back (2).png"))
    if len(app.originals("cup")) != 16:
        msg = stopped(lambda: _skin(b, {"01_front.png": (RGBA, SAME)}))
        return "originals: one extra '05_back (2).png' saved in pictures_to_edit makes 17 originals; job_skin then says %r and job_build would retake the pictures" % msg


@boxed
def defect_upper_case_original_not_counted(b):
    pe = b.make_originals("cup"); os.rename(os.path.join(pe, "01_front.png"), os.path.join(pe, "01_front.PNG"))
    if len(app.originals("cup")) != 16: return "originals: an original re-saved as 01_front.PNG is not counted (15 of 16), so the object is treated as having no pictures"


@boxed
def defect_label_number_is_replaced(b):
    b.make_originals("cup"); os.makedirs(os.path.join(app.paths("cup")[0], "year_2024"))
    got = _skin(b, {"01_front.png": (RGBA, SAME)}, "year_2024")[1][1]
    if got != "year_2024_2": return "job_skin: a used label ending in a number loses that number: 'year_2024' became %r" % got


def defect_failed_skin_leaves_stale_aligned_pictures():
    b = Box(fail_on="3 of 3")
    try:
        b.make_originals("cup"); stopped(lambda: _skin(b, {"01_front.png": (RGBA, SAME)}))
        b.fail_on = None; b.calls.clear(); _, (_, label) = _skin(b, {"05_back.png": (RGBA, SAME)})
        left = sorted(os.listdir(_aligned(label)))
        if "01_front.png" in left:
            return "job_skin: after a failed run the same label is used again and its aligned folder still holds the old run's picture (%s); the toning step is given that folder" % ", ".join(left)
    finally: b.close()


def defect_different_names_share_one_folder():
    if app.clean("cup v1") == app.clean("cup-v1") or app.clean("日本") == app.clean("中文"):
        return "clean: different model names give one folder name ('cup v1' and 'cup-v1' -> %r; any name without Latin letters or digits -> %r), so a second model takes over the first one's folder" % (app.clean("cup v1"), app.clean("日本"))


@boxed
def defect_angle_with_no_edited_neighbour_is_left_out(b):
    b.make_originals("cup"); _skin(b, {"01_front.png": (RGBA, SAME)})
    named = {s.split("=")[0] for s in b.calls[0][1][5:]} | {"01_front"}
    if len(named) < 16: return "job_skin: with one edited picture only %d of 16 angles are named to the toning step; what it does with the other %d was not checked here (it depends on skin_match_grey.py)" % (len(named), 16 - len(named))


if __name__ == "__main__":
    t0 = time.time(); bad = 0; G = dict(globals())
    tests = [k for k in G if k.startswith("test_")]; defects = [k for k in G if k.startswith("defect_")]
    for k in tests:
        try: G[k]()
        except Exception: bad += 1; print("FAIL", k); traceback.print_exc(limit=3)
    shown = 0
    for k in defects:
        try: d = G[k]()
        except Exception: d = "(the probe itself broke) " + traceback.format_exc(limit=2)
        if d: shown += 1; print("DEFECT", k, "\n   ", d)
    print("tested: %s" % (TOOLS / "true3d_app.py").name)
    print("%d tests, %d failed, %d of %d known weaknesses still present, %.1f s" % (len(tests), bad, shown, len(defects), time.time() - t0)); sys.exit(1 if bad else 0)
