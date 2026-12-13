# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""round.py: one round of the improvement loop, as two commands. The judge (bench.py), the model list and the cached truth are never touched by a round.

  python bench/round.py new <n> [--slots 20]
        makes bench/work/round_<n>/ : BRIEF.md (the current scores, where the pictures are) and p01 .. p20, each a private copy of tools/ for one proposer to edit.
  python bench/round.py judge <n> [--quick 6]
        1. every proposal that differs from tools/ and compiles gets a QUICK run on the --quick lowest-scoring models plus the 2 highest (cheap screen);
        2. the proposals whose quick mean beats the baseline's on those models are tried in order of gain, ONE AT A TIME: the proposal's change is laid on the
           CURRENT tools (git apply of its diff), the FULL set is run, and it is kept only if bench.py compare says KEEP (set score not lower, no model down by more than 1);
        3. each kept change is committed by itself and becomes the baseline for the next candidate. Everything is written to round_<n>/REPORT.md.
The current baseline results folder is named in bench/work/baseline.txt."""
import filecmp, json, os, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); APP = os.path.dirname(HERE); TOOLS = os.path.join(APP, "tools"); WORK = os.path.join(HERE, "work"); A = sys.argv[1:]
opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d; PY = sys.executable; BASEF = os.path.join(WORK, "baseline.txt")
sh = lambda cmd, **k: subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=APP, **k)
def bench(tag, tools, only=None):
    p = sh([PY, os.path.join(HERE, "bench.py"), "run", "--tag", tag, "--tools", tools] + (["--only", ",".join(only)] if only else [])); txt = p.stdout.decode("utf-8", "replace")
    if p.returncode == 3: print("STOPPED: a game is open"); sys.exit(3)
    return [l for l in txt.splitlines() if l.startswith("results:")][-1].split(":", 1)[1].strip()
scores = lambda d: json.load(open(os.path.join(d, "scores.json")))

n = int(A[1]); RD = os.path.join(WORK, "round_%d" % n); base = open(BASEF).read().strip(); bs = scores(base)
if A[0] == "new":
    os.makedirs(RD, exist_ok=True); rows = sorted(bs["models"], key=lambda r: r["score"])
    with open(os.path.join(RD, "BRIEF.md"), "w", encoding="utf-8") as f:
        f.write("# Round %d\n\nSET SCORE now: %.3f over %d models. Baseline results (scores.json, one <model>.jpg and <model>.json per model): %s\n\n" % (n, bs["set_score"], len(rows), base))
        f.write("In each <model>.jpg: 6 held-out angles, in pairs: LEFT = the real model (truth), RIGHT = our object from the same camera.\n\n| model | score | shape (outline overlap) | colour | worst view |\n|---|---|---|---|---|\n")
        for r in rows: f.write("| %s | %.2f | %.3f | %.3f | %.2f |\n" % (r["name"], r["score"], r.get("shape", 0), r.get("colour", 0), r.get("worst_view_score", 0)))
    for k in range(1, int(opt("--slots", 20)) + 1):
        d = os.path.join(RD, "p%02d" % k, "tools"); shutil.rmtree(os.path.dirname(d), ignore_errors=True); shutil.copytree(TOOLS, d, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.rmtree(os.path.join(RD, "_base"), ignore_errors=True); shutil.copytree(TOOLS, os.path.join(RD, "_base", "tools"), ignore=shutil.ignore_patterns("__pycache__"))
    print("round", n, "ready:", RD); sys.exit(0)

if A[0] == "judge":
    rep = open(os.path.join(RD, "REPORT.md"), "a", encoding="utf-8"); say = lambda s: (print(s, flush=True), rep.write(s + "\n"), rep.flush())
    rows = sorted(bs["models"], key=lambda r: r["score"]); q = int(opt("--quick", 6)); subset = [r["name"] for r in rows[:q]] + [r["name"] for r in rows[-2:]]
    bmean = sum(r["score"] for r in bs["models"] if r["name"] in subset) / len(subset); say("\n## judge, %s. baseline %s set %.3f; quick subset %s mean %.3f" % (time.strftime("%Y-%m-%d %H:%M"), base, bs["set_score"], subset, bmean))
    def merged(p, dst):
        """current tools + this proposal's change, three-way (base = the tools when the round opened). False if both changed the same lines."""
        bd = os.path.join(RD, "_base", "tools"); pt = os.path.join(RD, p, "tools"); shutil.rmtree(dst, ignore_errors=True); shutil.copytree(TOOLS, dst, ignore=shutil.ignore_patterns("__pycache__"))
        for f in sorted(x for x in os.listdir(pt) if x.endswith(".py")):
            bf = os.path.join(bd, f); sf = os.path.join(dst, f)
            if os.path.exists(bf) and filecmp.cmp(os.path.join(pt, f), bf, shallow=False): continue
            if not os.path.exists(bf) or not os.path.exists(sf): shutil.copyfile(os.path.join(pt, f), sf); continue
            m = subprocess.run(["git", "merge-file", "-p", sf, bf, os.path.join(pt, f)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if m.returncode != 0: return False
            open(sf, "wb").write(m.stdout)
        return sh([PY, "-m", "py_compile"] + [os.path.join(dst, f) for f in os.listdir(dst) if f.endswith(".py")]).returncode == 0
    cands = []; ONLY = dict((x.split("=")[0], float(x.split("=")[1])) for x in A[A.index("--cands") + 1].split(",")) if "--cands" in A else None    # --cands p20=3.6,p19=3.5: skip the quick screen (already run) and go straight to the full test
    for p in sorted(x for x in os.listdir(RD) if x.startswith("p") and os.path.isdir(os.path.join(RD, x, "tools"))):
        pt = os.path.join(RD, p, "tools"); CMP = os.path.join(RD, "_base", "tools") if os.path.isdir(os.path.join(RD, "_base", "tools")) else TOOLS
        changed = [f for f in os.listdir(pt) if f.endswith(".py") and (not os.path.exists(os.path.join(CMP, f)) or not filecmp.cmp(os.path.join(pt, f), os.path.join(CMP, f), shallow=False))]
        if not changed: say("%s: no change" % p); continue
        if sh([PY, "-m", "compileall", "-q", pt]).returncode: say("%s: does not compile, dropped" % p); continue
        rel = os.path.relpath(pt, APP).replace(chr(92), "/"); diff = "".join(sh(["git", "diff", "--no-index", "--", "tools/" + f, rel + "/" + f]).stdout.decode("utf-8", "replace").replace("b/" + rel + "/", "b/tools/") for f in changed)   # only the changed .py files: the first round also swept in __pycache__ and no change could be applied
        open(os.path.join(RD, p, "change.diff"), "w", encoding="utf-8", newline="\n").write(diff)
        if ONLY is not None:
            if p in ONLY: cands.append((ONLY[p], p))
            continue
        qt = os.path.join(RD, p, "_merged")
        if not merged(p, qt): say("%s: does not fit on the current tools (same lines changed by a kept change): dropped" % p); continue
        try: qd = bench("r%d_%s_quick" % (n, p), qt, subset); qs = scores(qd); qm = sum(r["score"] for r in qs["models"]) / len(subset)
        except Exception as e: say("%s: quick run failed: %s" % (p, str(e)[-200:])); continue
        say("%s: changed %s; quick mean %.3f (%+.3f)" % (p, ",".join(changed), qm, qm - bmean))
        if qm > bmean + 0.02: cands.append((qm - bmean, p))
    kept = 0
    for gain, p in sorted(cands, reverse=True):
        st = os.path.join(RD, "_stage"); ap = subprocess.CompletedProcess([], 0 if merged(p, os.path.join(st, "tools")) else 1)
        if ap.returncode: say("%s: its change no longer fits on the current tools (another change was kept first): left for the next round" % p); continue
        fd = bench("r%d_%s_full" % (n, p), os.path.join(st, "tools")); c = sh([PY, os.path.join(HERE, "bench.py"), "compare", base, fd]); verdict = c.stdout.decode("utf-8", "replace").strip().splitlines()[-1]
        say("%s: FULL: %s" % (p, verdict))
        if c.returncode == 0:
            for f in os.listdir(os.path.join(st, "tools")):
                if f.endswith(".py"): shutil.copyfile(os.path.join(st, "tools", f), os.path.join(TOOLS, f))
            note = ""; nf = os.path.join(RD, p, "NOTE.md")
            if os.path.exists(nf): note = open(nf, encoding="utf-8", errors="replace").read().strip().splitlines()[0][:150]
            sh(["git", "add", "tools"]); sh(["git", "commit", "-q", "-m", "Loop round %d (%s): %s [%s]" % (n, p, note or "kept by the judge", verdict.split("  ")[0])])
            base = fd; open(BASEF, "w").write(fd); kept += 1; say("%s: KEPT and committed; new baseline %s" % (p, fd))
    fs = scores(base); say("round %d done: %d kept; SET SCORE %.3f -> %.3f" % (n, kept, bs["set_score"], fs["set_score"]))
