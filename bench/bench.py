# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""bench.py: THE JUDGE. "Any model in, a correct object out", as a number.

  python bench/bench.py run   [--tag name] [--only a,b] [--tools <tools folder>] [--fresh]
  python bench/bench.py table <results folder>
  python bench/bench.py compare <results A> <results B>      B is KEPT only if its set score is not lower and no model drops by more than 1.0

For every model in bench/models.local.json (your own list of model files; never committed):
  1. Blender takes the 16 named pictures AND 24 held-out pictures (level, yaw 2.5 + 15 k degrees) that the build never sees.
     Cached per model file in bench/work/<name>/views (the truth does not change between rounds; --fresh retakes it).
  2. The object is built from the 16 pictures with the tools under test (--tools, default this repo's tools/).
  3. The object is drawn from the 24 held-out cameras and compared with the truth, picture by picture:
        shape  = outline overlap, intersection over union (1 = the same outline)
        colour = 1 - mean absolute colour difference / 128 over the pixels both have (clipped at 0)
        view score = 100 * shape * (0.5 + 0.5 * colour)
     model score = the mean of its 24 view scores. A model that fails to build scores 0. SET SCORE = the mean over all models.
Results: bench/results/<stamp>_<tag>/scores.json, a table, and one side-by-side picture per model (truth left, object right, 6 angles).
This file is the judge: a round that changes the app must not change this file, the model list, or the cached truth."""
import hashlib, json, os, subprocess, sys, time
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); APP = os.path.dirname(HERE); A = sys.argv[1:]; opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d
WORK = os.path.join(HERE, "work"); RES = os.path.join(HERE, "results"); ORDER = "01,02,08,03,07,09,13,16,10,12,04,06,14,15,05,11"; NHELD = 24


def game_open(tools):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(tools, "game_check.ps1")], stdout=subprocess.PIPE).returncode != 0


def photos(m, fresh):
    """the 16 pictures and the held-out truth, taken once per model file with the JUDGE's own copy of the photo script (bench/judge_tools), so a round cannot change the truth"""
    vdir = os.path.join(WORK, m["name"], "views"); mark = os.path.join(WORK, m["name"], "model.sha256"); sha = hashlib.sha256(open(m["path"], "rb").read()).hexdigest()
    if not fresh and os.path.exists(mark) and open(mark).read().strip() == sha and os.path.exists(os.path.join(vdir, "meta.json")): return vdir, 0.0
    jt = os.path.join(HERE, "judge_tools"); t = time.time(); os.makedirs(vdir, exist_ok=True)
    p = subprocess.run([sys.executable, os.path.join(jt, "run_blender.py"), os.path.join(jt, "render_views.py"), m["path"], vdir, "--pool", "16", "--artist16", "--spin", str(NHELD)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode: raise RuntimeError("photos failed: " + p.stdout.decode("utf-8", "replace")[-600:])
    open(mark, "w").write(sha); return vdir, time.time() - t


def score_one(m, tools, outdir):
    """runs in its own process (bench.py _one ...) so the tools under test are imported fresh and a crash costs one model"""
    sys.path.insert(0, tools); os.environ["SL_PAINT_ORDER"] = ORDER
    from true3d_core import True3D
    vdir = os.path.join(WORK, m["name"], "views"); meta = json.load(open(os.path.join(vdir, "meta.json"))); t = time.time()
    S = True3D(vdir, "pool", list(range(len(meta["pool"]))), 512, log=lambda *a: None); tb = time.time() - t; views = []; tiles = []
    for k, c in enumerate(meta["spin"]):
        img, mask, info = S.render(np.array(c["d"]), np.array(c["r"]), np.array(c["u"]), np.array(c["f"]))
        tr = np.array(Image.open(os.path.join(vdir, "spin", "v%04d.png" % k)).convert("RGBA")); tm = tr[..., 3] > 127; mask = np.asarray(mask, bool)
        inter = tm & mask; union = tm | mask; iou = float(inter.sum()) / max(1, int(union.sum()))
        mad = float(np.abs(img[inter].astype(np.float32) - tr[..., :3][inter].astype(np.float32)).mean()) if inter.any() else 128.0
        col = max(0.0, 1.0 - mad / 128.0); views.append(dict(shape=iou, colour=col, score=100.0 * iou * (0.5 + 0.5 * col)))
        if k % 4 == 0: tiles.append(np.concatenate([np.where(tm[..., None], tr[..., :3], 24), np.where(mask[..., None], img, 24)], 1).astype(np.uint8)[::3, ::3])
    sheet = np.concatenate([np.concatenate(tiles[:3], 1), np.concatenate(tiles[3:6], 1)], 0); Image.fromarray(sheet).save(os.path.join(outdir, m["name"] + ".jpg"), quality=85)
    r = dict(name=m["name"], score=float(np.mean([v["score"] for v in views])), shape=float(np.mean([v["shape"] for v in views])), colour=float(np.mean([v["colour"] for v in views])),
             worst_view=int(np.argmin([v["score"] for v in views])), worst_view_score=float(min(v["score"] for v in views)), build_seconds=tb, views=views)
    json.dump(r, open(os.path.join(outdir, m["name"] + ".json"), "w"))


def table(d):
    s = json.load(open(os.path.join(d, "scores.json"))); print("%-22s %7s %7s %7s %7s" % ("model", "score", "shape", "colour", "worst"))
    for r in sorted(s["models"], key=lambda r: r["score"]): print("%-22s %7.2f %7.3f %7.3f %7.2f  %s" % (r["name"], r["score"], r.get("shape", 0), r.get("colour", 0), r.get("worst_view_score", 0), r.get("error", "")[:60]))
    print("SET SCORE %.3f  (%d models, tools: %s)" % (s["set_score"], len(s["models"]), s["tools"])); return s


if __name__ == "__main__":
    if A and A[0] == "_one": score_one(json.loads(A[1]), A[2], A[3]); sys.exit(0)
    if A and A[0] == "table": table(os.path.abspath(A[1])); sys.exit(0)
    if A and A[0] == "compare":
        a, b = (json.load(open(os.path.join(os.path.abspath(x), "scores.json"))) for x in A[1:3]); ma = {r["name"]: r["score"] for r in a["models"]}; drops = []
        for r in b["models"]:
            if r["name"] in ma:
                dlt = r["score"] - ma[r["name"]]; print("%-22s %7.2f -> %7.2f  %+6.2f" % (r["name"], ma[r["name"]], r["score"], dlt))
                if dlt < -1.0: drops.append(r["name"])
        same = set(ma) == {r["name"] for r in b["models"]}; keep = same and b["set_score"] >= a["set_score"] and not drops
        print("SET %.3f -> %.3f  %+.3f   %s%s" % (a["set_score"], b["set_score"], b["set_score"] - a["set_score"], "KEEP" if keep else "REVERT", (" (dropped by more than 1: " + ", ".join(drops) + ")") if drops else ("" if same else " (different model sets)")))
        sys.exit(0 if keep else 1)
    if not A or A[0] != "run": print(__doc__); sys.exit(0)
    tools = os.path.abspath(opt("--tools", os.path.join(APP, "tools"))); models = json.load(open(os.path.join(HERE, "models.local.json"))); only = opt("--only")
    if only: models = [m for m in models if m["name"] in only.split(",")]
    out = os.path.join(RES, time.strftime("%Y%m%d_%H%M%S") + "_" + opt("--tag", "run")); os.makedirs(out, exist_ok=True); rows = []; t0 = time.time()
    for m in models:
        if game_open(os.path.join(HERE, "judge_tools")): print("STOPPED: a game is open"); sys.exit(3)
        try:
            vdir, tp = photos(m, "--fresh" in A)
            p = subprocess.run([sys.executable, os.path.abspath(__file__), "_one", json.dumps(m), tools, out], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1200)
            if p.returncode: raise RuntimeError(p.stdout.decode("utf-8", "replace")[-500:])
            r = json.load(open(os.path.join(out, m["name"] + ".json"))); r.pop("views"); r["photo_seconds"] = tp
        except Exception as e:
            r = dict(name=m["name"], score=0.0, error=str(e).replace("\n", " | ")[-400:])
        rows.append(r); print("%-22s %7.2f %s" % (r["name"], r["score"], r.get("error", "")[:100]), flush=True)
    s = dict(set_score=float(np.mean([r["score"] for r in rows])), models=rows, tools=tools, seconds=time.time() - t0, judge_sha=hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest()[:12])
    json.dump(s, open(os.path.join(out, "scores.json"), "w"), indent=1); print(); table(out); print("results:", out)
