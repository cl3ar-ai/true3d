# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""skin.py: the SKIN workflow : one model, photographed from all round into a folder; the pictures are edited (by hand, by an AI, by a
filter); the SAME object is rebuilt with the edited pictures as its new skin. The shape and depth come from the model and never change.
  python tools/skin.py photos <model.glb> <name> [--tex <base colour png>] [--pictures 16]
        -> out/<name>_skins/pictures_to_edit/pNN_yaw###_elev+##.png   (edit these; keep each file's name, size and the object's place in the picture)
  python tools/skin.py apply <name> <folder of edited pictures> <skin label> [--filter glow]
        -> out/<name>_skins/<skin label>/true3d (the model, compressed) + spin.mp4 + report.json
Rules of the edit, enforced here: an edited picture of another size is resized back; the outline is always the ORIGINAL one (taken from the depth), so
paint outside it is dropped and a lost transparent background does not matter. A picture that is missing keeps its original.
16 pictures by default: the default; measured on the Paladin, 16 evenly spread pictures see 99.5 % of the surface.
"""
import json, math, os, shutil, subprocess, sys, time
import numpy as np
from PIL import Image
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(APP, "tools"); PY = sys.executable
A = sys.argv[1:]; opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d; verb = A[0]


def run(log, label, cmd):
    while subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(T, "game_check.ps1")], stdout=subprocess.PIPE).returncode != 0: print("waiting: a game is running"); time.sleep(30)
    t = time.time(); p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=APP, env=dict(os.environ, OPENBLAS_NUM_THREADS="1")); txt = p.stdout.decode("utf-8", "replace")
    log.write("\n## %s %s\n$ %s\n%s\nexit %d, %.1f s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), label, " ".join(cmd), txt, p.returncode, time.time() - t)); log.flush(); print("   %s: exit %d, %.0f s" % (label, p.returncode, time.time() - t), flush=True)
    if p.returncode: print(txt[-3000:]); raise SystemExit("STOPPED at: " + label)


def names(meta):
    out = []
    for i, v in enumerate(meta["pool"]):
        if "name" in v: out.append(v["name"] + ".png"); continue
        d = v["d"]; yaw = math.degrees(math.atan2(d[0], -d[1])) % 360; el = math.degrees(math.asin(max(-1, min(1, d[2])))); out.append("p%02d_yaw%03d_elev%+03d.png" % (i, round(yaw) % 360, round(el)))
    return out


if verb == "photos":
    src, name = os.path.abspath(A[1]), A[2]; N = opt("--pictures", "16"); base = os.path.join(APP, "out", name + "_skins"); wk = os.path.join(APP, "work", "skin_" + name); views = os.path.join(wk, "views")
    os.makedirs(base, exist_ok=True); os.makedirs(wk, exist_ok=True); log = open(os.path.join(base, "LOG.txt"), "a", encoding="utf-8")
    run(log, "photos (Blender, hidden)", [sys.executable, os.path.join(T, "run_blender.py"), os.path.join(T, "render_views.py"), src, views, "--only", "pool", "--pool", N] + ([] if "--spread" in A else ["--artist16"]) + (["--tex", os.path.abspath(opt("--tex"))] if opt("--tex") else []))
    meta = json.load(open(os.path.join(views, "meta.json"))); pe = os.path.join(base, "pictures_to_edit"); os.makedirs(pe, exist_ok=True)
    for old_ in os.listdir(pe): os.replace(os.path.join(pe, old_), os.path.join(wk, "old_" + old_))      # an earlier set is moved aside, not mixed in
    for i, nm in enumerate(names(meta)): shutil.copyfile(os.path.join(views, "pool", "v%04d.png" % i), os.path.join(pe, nm))
    print("pictures to edit:", pe, "(%d files, %d triangles in the model)" % (len(meta["pool"]), meta["triangles"]))
elif verb == "apply":
    name, edited, label = A[1], os.path.abspath(A[2]), A[3]; base = os.path.join(APP, "out", name + "_skins"); wk = os.path.join(APP, "work", "skin_" + name); views = os.path.join(wk, "views")
    meta = json.load(open(os.path.join(views, "meta.json"))); log = open(os.path.join(base, "LOG.txt"), "a", encoding="utf-8"); st = "skin_" + label; sd = os.path.join(views, st); os.makedirs(sd, exist_ok=True); used = 0; resized = 0
    for i, nm in enumerate(names(meta)):
        d = np.load(os.path.join(views, "pool", "v%04d_d.npz" % i))["d"]; a = d > 0; ep = os.path.join(edited, nm)
        if os.path.exists(ep):
            im = Image.open(ep).convert("RGBA"); used += 1
            if im.size != (a.shape[1], a.shape[0]): im = im.resize((a.shape[1], a.shape[0]), Image.LANCZOS); resized += 1
        else: im = Image.open(os.path.join(views, "pool", "v%04d.png" % i)).convert("RGBA")
        px = np.array(im); px[..., 3] = np.where(a, 255, 0); px[~a] = 0; Image.fromarray(px, "RGBA").save(os.path.join(sd, "v%04d.png" % i)); shutil.copyfile(os.path.join(views, "pool", "v%04d_d.npz" % i), os.path.join(sd, "v%04d_d.npz" % i))
    meta[st] = meta["pool"]; json.dump(meta, open(os.path.join(views, "meta.json"), "w")); src_set = st; print("edited pictures used: %d of %d (%d resized back)" % (used, len(meta["pool"]), resized))
    if opt("--filter") == "glow":
        run(log, "glow filter on the pictures", [PY, os.path.join(T, "glow_filter.py"), views, "--src", st, "--dst", st + "_glow"]); src_set = st + "_glow"
    out = os.path.join(base, label); pk = os.path.join(wk, "pack_" + label); n = str(len(meta["pool"]))
    for p_ in (pk, os.path.join(views, "pack_" + label)): shutil.rmtree(p_, ignore_errors=True)
    run(log, "compress", [PY, os.path.join(T, "pack.py"), views, pk, "--n", n, "--mode", "q90", "--half-depth", "--src", src_set])
    run(log, "spin video", [PY, os.path.join(T, "animate.py"), views, os.path.join(wk, "spin_" + label), "--n", n, "--set", "pack_" + label, "--twist", "0", "--amp", "0", "--elev", "12", "--yaw0", "0", "--name", "spin"])
    shutil.rmtree(out, ignore_errors=True); os.makedirs(out); shutil.copytree(pk, os.path.join(out, "true3d")); shutil.copyfile(os.path.join(wk, "spin_" + label, "spin.mp4"), os.path.join(out, name + "_" + label + "_spin.mp4"))
    size = sum(os.path.getsize(os.path.join(out, "true3d", x)) for x in os.listdir(os.path.join(out, "true3d")))
    json.dump(dict(object=name, skin=label, pictures=len(meta["pool"]), edited_pictures_used=used, resized_back=resized, filter=opt("--filter"), true3d_bytes=size), open(os.path.join(out, "report.json"), "w"), indent=1); print("skin model:", out, size, "bytes")
