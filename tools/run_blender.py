# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""run_blender.py: game check, then background Blender with a script. Waits while a game runs (never closes anything).
  python run_blender.py <script.py> <script args...>
"""
import glob, os, shutil, subprocess, sys, time


def find_blender():                                       # TRUE3D_BLENDER, else the newest Blender under Program Files, else blender on PATH
    if os.environ.get("TRUE3D_BLENDER"): return os.environ["TRUE3D_BLENDER"]
    found = sorted(glob.glob(os.path.join(os.environ.get("ProgramFiles", "C:/Program Files"), "Blender Foundation", "*", "blender.exe")))
    return found[-1] if found else (shutil.which("blender") or sys.exit("Blender was not found. Install it from https://www.blender.org/download/ or set TRUE3D_BLENDER to blender.exe."))


BLENDER = find_blender()
GAMES = ("cs2", "mordhau", "aimbeast", "valorant", "unrealeditor")
waited = 0
while True:
    names = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], stdout=subprocess.PIPE).stdout.decode("utf-8", "replace").lower()
    up = sorted({g for g in GAMES for ln in names.splitlines() if ln.split(",")[0].strip('"').startswith(g)})
    if not up: break
    if waited % 300 == 0: print("waiting: game running (%s), Blender not started (%d s)" % (", ".join(up), waited), flush=True)
    time.sleep(30); waited += 30
print("game check: none running", flush=True)


def short_path(a):
    """Blender cannot open a file whose full path is longer than Windows' old 260-character limit ("Please select a file").
    Such a model is copied to a short temp folder first: a .glb alone, a .gltf with the files beside it (its .bin and pictures)."""
    if not (os.path.isfile(a) and len(os.path.abspath(a)) > 240 and a.lower().endswith((".glb", ".gltf", ".fbx", ".obj"))): return a
    import hashlib, tempfile
    d = os.path.join(tempfile.gettempdir(), "true3d_src", hashlib.sha1(os.path.abspath(a).encode("utf-8")).hexdigest()[:12]); os.makedirs(d, exist_ok=True)
    for f in ([os.path.basename(a)] if a.lower().endswith(".glb") else [x for x in os.listdir(os.path.dirname(os.path.abspath(a))) if os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(a)), x))]):
        shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(a)), f), os.path.join(d, f))
    print("long path: the model was copied to", d, flush=True); return os.path.join(d, os.path.basename(a))


p = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", sys.argv[1], "--"] + [short_path(a) for a in sys.argv[2:]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
txt = p.stdout.decode("utf-8", "replace")
keep = [ln for ln in txt.splitlines() if not ln.startswith(("Fra:", "Saved:", " Time:")) and "Rendering" not in ln and "Synchroniz" not in ln]
print("\n".join(keep[-60:])); sys.exit(p.returncode)
