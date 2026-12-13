# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""Tests for bench/bench.py (compare) and bench/round.py (new, judge, three-way merge).

No GPU, no Blender, no model files. bench.py compare is run as it is on made-up scores.json folders.
round.py is copied into a throw-away app folder (tools/ + bench/) in a temporary folder, next to a
stand-in bench.py whose "run" command reads two numbers out of the tools under test instead of building
anything, and whose "compare" command is the real bench.py. Nothing in the repository is written.

Some tests pin a known defect as it behaves today (marked "defect" in a comment); such a test is meant
to fail the day the defect is fixed, and is then rewritten to the right behaviour.

Run:  python -m pytest tests/test_bench_compare.py -q      (needs numpy and Pillow, which bench.py imports)
 or:  python tests/test_bench_compare.py                   (no pytest needed)
The bench folder is found by walking up from this file, or from the TRUE3D_BENCH environment variable.
"""
import inspect, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
try: import pytest
except ImportError:                                          # small stand-in so the file also runs without pytest
    class _Mark:
        skipif = staticmethod(lambda *a, **k: None)
        @staticmethod
        def parametrize(name, values):
            def deco(f): f._params = (name, values); return f
            return deco
    class pytest: mark = _Mark; fixture = staticmethod(lambda f: f)


def _find_bench():
    if os.environ.get("TRUE3D_BENCH"): return Path(os.environ["TRUE3D_BENCH"])
    for p in Path(__file__).resolve().parents:
        for c in (p, p / "bench"):
            if (c / "bench.py").exists() and (c / "round.py").exists(): return c
    return Path(__file__).resolve().parent


BENCH = _find_bench()
REAL_BENCH = BENCH / "bench.py"; REAL_ROUND = BENCH / "round.py"
pytestmark = pytest.mark.skipif(not (REAL_BENCH.exists() and REAL_ROUND.exists()), reason="bench.py / round.py not found")


# ---------------------------------------------------------------- bench.py compare
def results(folder, scores, set_score=None):
    folder.mkdir(parents=True, exist_ok=True); rows = [dict(name=k, score=float(v)) for k, v in scores.items()]
    s = dict(set_score=float(sum(scores.values()) / max(1, len(scores))) if set_score is None else set_score, models=rows, tools="fake")
    (folder / "scores.json").write_text(json.dumps(s)); return str(folder)


def compare(a, b):
    p = subprocess.run([sys.executable, str(REAL_BENCH), "compare", a, b], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def test_compare_equal_scores_keep(tmp_path):
    rc, out = compare(results(tmp_path / "a", dict(m1=50, m2=70)), results(tmp_path / "b", dict(m1=50, m2=70)))
    assert rc == 0 and out.strip().splitlines()[-1].endswith("KEEP")


def test_compare_better_keep_and_prints_each_model(tmp_path):
    rc, out = compare(results(tmp_path / "a", dict(m1=50, m2=70)), results(tmp_path / "b", dict(m1=52.5, m2=70)))
    assert rc == 0 and "KEEP" in out.splitlines()[-1]
    assert "50.00 ->   52.50   +2.50" in out and "SET 60.000 -> 61.250  +1.250" in out


def test_compare_lower_set_score_revert(tmp_path):
    rc, out = compare(results(tmp_path / "a", dict(m1=50, m2=70)), results(tmp_path / "b", dict(m1=49.5, m2=70)))
    assert rc == 1 and "REVERT" in out.splitlines()[-1]


def test_compare_one_model_down_by_more_than_1_revert_even_if_set_is_up(tmp_path):
    rc, out = compare(results(tmp_path / "a", dict(m1=50, m2=70)), results(tmp_path / "b", dict(m1=48.9, m2=80)))
    assert rc == 1 and "REVERT (dropped by more than 1: m1)" in out.splitlines()[-1]


def test_compare_drop_of_exactly_1_is_kept(tmp_path):
    rc, out = compare(results(tmp_path / "a", dict(m1=50, m2=70)), results(tmp_path / "b", dict(m1=49, m2=75)))
    assert rc == 0 and "KEEP" in out.splitlines()[-1]


@pytest.mark.parametrize("b", [dict(m1=60), dict(m1=60, m2=80, m3=90)])
def test_compare_different_model_sets_revert(tmp_path, b):
    rc, out = compare(results(tmp_path / "a", dict(m1=50, m2=70)), results(tmp_path / "b", b))
    assert rc == 1 and "REVERT (different model sets)" in out.splitlines()[-1]


def test_compare_trusts_the_stored_set_score_not_the_rows(tmp_path):
    # defect B1: every row is better, the stored set_score is lower, verdict REVERT
    rc, out = compare(results(tmp_path / "a", dict(m1=50, m2=70)), results(tmp_path / "b", dict(m1=55, m2=75), set_score=10.0))
    assert rc == 1 and "REVERT" in out.splitlines()[-1]


def test_compare_failed_build_in_both_is_kept(tmp_path):
    rc, out = compare(results(tmp_path / "a", dict(m1=0, m2=70)), results(tmp_path / "b", dict(m1=0, m2=70)))
    assert rc == 0


def test_compare_with_one_folder_only_is_a_traceback(tmp_path):
    # defect B2: exit code 1 is also the code for REVERT
    results(tmp_path / "a", dict(m1=50)); p = subprocess.run([sys.executable, str(REAL_BENCH), "compare", str(tmp_path / "a")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    assert p.returncode == 1 and b"Traceback" in p.stdout


# ---------------------------------------------------------------- round.py in a throw-away app
FILLER = "".join("# line %d\n" % i for i in range(12))
KNOB = "GAIN = 0.0\n" + FILLER + "EXTRA = 0.0\n"          # two knobs far apart, so two proposals can change one each without a conflict
FAKE_BENCH = r'''
import json, os, runpy, sys
A = sys.argv[1:]; HERE = os.path.dirname(os.path.abspath(__file__))
if A[0] != "run": sys.argv[0] = os.environ["REAL_BENCH"]; runpy.run_path(os.environ["REAL_BENCH"], run_name="__main__"); sys.exit(0)
opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d
tools = opt("--tools"); g = {}; exec(open(os.path.join(tools, "knob.py")).read(), g); d = {}; exec(open(os.path.join(tools, "drop.py")).read(), d)
base = json.load(open(os.path.join(HERE, "base_scores.json"))); only = opt("--only")
rows = [dict(name=k, score=v + g["GAIN"] + g["EXTRA"] - d["DROP"].get(k, 0.0)) for k, v in base.items() if not only or k in only.split(",")]
out = os.path.join(HERE, "results", opt("--tag")); os.makedirs(out, exist_ok=True)
json.dump(dict(set_score=sum(r["score"] for r in rows) / len(rows), models=rows, tools=tools), open(os.path.join(out, "scores.json"), "w"))
open(os.path.join(HERE, "runs.log"), "a").write(opt("--tag") + "\n"); print("results:", out)
'''
BASE = dict(m1=40.0, m2=50.0, m3=60.0, m4=70.0, m5=80.0, m6=90.0)


class App:
    def __init__(self, root, base=BASE):
        self.root = root; self.tools = root / "tools"; self.bench = root / "bench"; self.work = self.bench / "work"
        self.tools.mkdir(parents=True); self.work.mkdir(parents=True)
        self.write(self.tools / "knob.py", KNOB); self.write(self.tools / "drop.py", "DROP = {}\n"); (self.tools / "__pycache__").mkdir(); (self.tools / "__pycache__" / "x.pyc").write_bytes(b"x")
        shutil.copyfile(REAL_ROUND, self.bench / "round.py"); self.write(self.bench / "bench.py", FAKE_BENCH); (self.bench / "base_scores.json").write_text(json.dumps(base))
        b0 = results(self.bench / "results" / "base0", base); (self.work / "baseline.txt").write_text(b0); self.b0 = b0

    @staticmethod
    def write(p, s): p.write_bytes(s.encode())

    def round(self, *a):
        env = dict(os.environ, REAL_BENCH=str(REAL_BENCH), GIT_CEILING_DIRECTORIES=str(self.root.parent), PYTHONDONTWRITEBYTECODE="1")   # git never looks above the throw-away folder
        p = subprocess.run([sys.executable, str(self.bench / "round.py")] + [str(x) for x in a], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=str(self.root))
        return p.returncode, p.stdout.decode("utf-8", "replace")

    def prop(self, p, name="knob.py"): return self.work / "round_1" / p / "tools" / name
    def runs(self): f = self.bench / "runs.log"; return f.read_text().split() if f.exists() else []
    def baseline(self): return (self.work / "baseline.txt").read_text().strip()
    def set_score(self): return json.load(open(os.path.join(self.baseline(), "scores.json")))["set_score"]


@pytest.fixture
def app(tmp_path): return App(tmp_path / "app")


def test_new_makes_brief_slots_and_base(app):
    rc, out = app.round("new", 1, "--slots", 3); rd = app.work / "round_1"
    assert rc == 0 and sorted(x.name for x in rd.iterdir()) == ["BRIEF.md", "_base", "p01", "p02", "p03"]
    assert app.prop("p02").read_bytes() == KNOB.encode() and not (rd / "p01" / "tools" / "__pycache__").exists() and (rd / "_base" / "tools" / "drop.py").exists()
    brief = (rd / "BRIEF.md").read_text(encoding="utf-8"); rows = [l for l in brief.splitlines() if l.startswith("| m") and not l.startswith("| model")]
    assert "SET SCORE now: 65.000 over 6 models" in brief and rows[0].startswith("| m1 | 40.00") and rows[-1].startswith("| m6 | 90.00")   # lowest score first


def test_new_again_wipes_the_proposals_without_asking(app):
    # defect R1
    app.round("new", 1, "--slots", 2); app.write(app.prop("p01"), KNOB.replace("GAIN = 0.0", "GAIN = 5.0"))
    rc, out = app.round("new", 1, "--slots", 2)
    assert rc == 0 and app.prop("p01").read_bytes() == KNOB.encode()


def test_judge_no_change_broken_and_kept(app):
    app.round("new", 1, "--slots", 3)
    app.write(app.prop("p02"), "GAIN = (\n")                                       # does not compile
    app.write(app.prop("p03"), KNOB.replace("GAIN = 0.0", "GAIN = 2.0"))
    rc, out = app.round("judge", 1, "--quick", 2)
    assert rc == 0, out
    assert "p01: no change" in out and "p02: does not compile, dropped" in out
    assert "p03: changed knob.py; quick mean 67.000 (+2.000)" in out and "quick subset ['m1', 'm2', 'm5', 'm6'] mean 65.000" in out
    assert "p03: FULL: SET 65.000 -> 67.000  +2.000   KEEP" in out and "round 1 done: 1 kept; SET SCORE 65.000 -> 67.000" in out
    assert (app.tools / "knob.py").read_bytes().startswith(b"GAIN = 2.0") and app.baseline().endswith("r1_p03_full") and app.runs() == ["r1_p03_quick", "r1_p03_full"]
    assert (app.work / "round_1" / "REPORT.md").read_text(encoding="utf-8").count("KEPT and committed") == 1


def test_judge_says_committed_when_git_commit_failed(app):
    # defect R2: the throw-away app is not a git repository, so "git add" and "git commit" both fail, and the report still says committed
    app.round("new", 1, "--slots", 1); app.write(app.prop("p01"), KNOB.replace("GAIN = 0.0", "GAIN = 2.0"))
    rc, out = app.round("judge", 1, "--quick", 2)
    assert not (app.root / ".git").exists() and "p01: KEPT and committed" in out


def test_judge_reverts_when_one_model_drops(app):
    app.round("new", 1, "--slots", 1)
    app.write(app.prop("p01"), KNOB.replace("GAIN = 0.0", "GAIN = 3.0")); app.write(app.prop("p01", "drop.py"), "DROP = {'m3': 5.0}\n")   # m3 is outside the quick subset
    rc, out = app.round("judge", 1, "--quick", 2)
    assert rc == 0, out
    assert "REVERT (dropped by more than 1: m3)" in out and "round 1 done: 0 kept; SET SCORE 65.000 -> 65.000" in out
    assert (app.tools / "knob.py").read_bytes() == KNOB.encode() and (app.tools / "drop.py").read_bytes() == b"DROP = {}\n" and app.baseline() == app.b0


def test_judge_quick_screen_drops_a_small_gain(app):
    app.round("new", 1, "--slots", 1); app.write(app.prop("p01"), KNOB.replace("GAIN = 0.0", "GAIN = 0.01"))
    rc, out = app.round("judge", 1, "--quick", 2)
    assert "quick mean 65.010 (+0.010)" in out and app.runs() == ["r1_p01_quick"] and "0 kept" in out      # defect R6: needs more than +0.02, the text says "beats"


def test_judge_merges_two_changes_to_one_file(app):
    app.round("new", 1, "--slots", 2)
    app.write(app.prop("p01"), KNOB.replace("EXTRA = 0.0", "EXTRA = 1.0")); app.write(app.prop("p02"), KNOB.replace("GAIN = 0.0", "GAIN = 2.0"))
    rc, out = app.round("judge", 1, "--quick", 2)
    assert rc == 0, out
    assert app.runs() == ["r1_p01_quick", "r1_p02_quick", "r1_p02_full", "r1_p01_full"]                   # biggest quick gain first
    assert (app.tools / "knob.py").read_bytes() == KNOB.replace("GAIN = 0.0", "GAIN = 2.0").replace("EXTRA = 0.0", "EXTRA = 1.0").encode()
    assert "round 1 done: 2 kept; SET SCORE 65.000 -> 68.000" in out and app.set_score() == 68.0


def test_judge_leaves_a_conflicting_change_for_the_next_round(app):
    app.round("new", 1, "--slots", 2)
    app.write(app.prop("p01"), KNOB.replace("GAIN = 0.0", "GAIN = 1.0")); app.write(app.prop("p02"), KNOB.replace("GAIN = 0.0", "GAIN = 2.0"))
    rc, out = app.round("judge", 1, "--quick", 2)
    assert rc == 0, out
    assert "p02: KEPT and committed" in out and "p01: its change no longer fits on the current tools" in out
    assert (app.tools / "knob.py").read_bytes().startswith(b"GAIN = 2.0") and "r1_p01_full" not in app.runs() and "1 kept" in out


def test_judge_cands_skips_the_quick_screen(app):
    app.round("new", 1, "--slots", 2)
    app.write(app.prop("p01"), KNOB.replace("EXTRA = 0.0", "EXTRA = 1.0")); app.write(app.prop("p02"), KNOB.replace("GAIN = 0.0", "GAIN = 2.0"))
    rc, out = app.round("judge", 1, "--cands", "p02=3.5")
    assert rc == 0, out
    assert app.runs() == ["r1_p02_full"] and "1 kept" in out and (app.work / "round_1" / "p01" / "change.diff").exists()


def test_judge_a_new_tool_file_is_carried_into_tools(app):
    app.round("new", 1, "--slots", 1)
    app.write(app.prop("p01"), KNOB.replace("GAIN = 0.0", "GAIN = 2.0")); app.write(app.prop("p01", "helper.py"), "X = 1\n")
    rc, out = app.round("judge", 1, "--quick", 2)
    assert rc == 0, out
    assert (app.tools / "helper.py").read_bytes() == b"X = 1\n" and "1 kept" in out
    # defect R4: git's complaint about the file that tools/ does not have yet is written into change.diff
    diff = (app.work / "round_1" / "p01" / "change.diff").read_text(encoding="utf-8")
    assert "diff --git a/tools/knob.py b/tools/knob.py" in diff and "+GAIN = 2.0" in diff
    assert any(l.startswith(("error:", "fatal:")) for l in diff.splitlines())


def test_judge_small_set_quick_mean_is_too_low(tmp_path):
    # defect R3: 3 models and --quick 6 name 5 models in the subset (2 twice); the mean adds 3 scores and divides by 5
    app = App(tmp_path / "app", dict(m1=40.0, m2=50.0, m3=60.0)); app.round("new", 1, "--slots", 1)
    app.write(app.prop("p01"), KNOB.replace("GAIN = 0.0", "GAIN = 1.0"))
    rc, out = app.round("judge", 1)
    assert "quick subset ['m1', 'm2', 'm3', 'm2', 'm3'] mean 30.000" in out            # the true mean is 50
    assert "quick mean 30.600 (+0.600)" in out                                         # the true gain is 1.0


def test_judge_full_run_without_a_results_line_stops_the_round(app):
    # defect R5: a crash of the full run is not caught (the quick run's is)
    app.round("new", 1, "--slots", 1); app.write(app.prop("p01"), KNOB.replace("GAIN = 0.0", "GAIN = 2.0"))
    app.write(app.bench / "bench.py", FAKE_BENCH.replace('print("results:", out)', 'print("results:", out) if not opt("--tag").endswith("_full") else sys.exit(1)'))
    rc, out = app.round("judge", 1, "--quick", 2)
    assert rc == 1 and "IndexError" in out and "round 1 done" not in out


if __name__ == "__main__":                                   # plain runner, used when pytest is not installed
    if not (REAL_BENCH.exists() and REAL_ROUND.exists()): print("bench.py / round.py not found"); sys.exit(2)
    bad = 0; count = 0
    for name, f in sorted((k, v) for k, v in globals().items() if k.startswith("test_") and callable(v)):
        pname, values = getattr(f, "_params", (None, [None]))
        for v in values:
            tmp = Path(tempfile.mkdtemp(prefix="t3d_")); kw = {}; count += 1
            for a in inspect.signature(f).parameters:
                kw[a] = tmp if a == "tmp_path" else App(tmp / "app") if a == "app" else v
            try: f(**kw); print("ok   ", name, "" if pname is None else v)
            except Exception as e: bad += 1; print("FAIL ", name, "" if pname is None else v, "|", type(e).__name__, str(e)[:300])
            shutil.rmtree(tmp, ignore_errors=True)
    print("%d run, %d failed" % (count, bad)); sys.exit(1 if bad else 0)
