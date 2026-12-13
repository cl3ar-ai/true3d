# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""run_blender.py: game check, then background Blender with a script. Waits while a game runs (never closes anything).
  python run_blender.py <script.py> <script args...>
"""
import subprocess, sys, time

BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
GAMES = ("cs2", "mordhau", "aimbeast", "valorant", "unrealeditor")
waited = 0
while True:
    names = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], stdout=subprocess.PIPE).stdout.decode("utf-8", "replace").lower()
    up = sorted({g for g in GAMES for ln in names.splitlines() if ln.split(",")[0].strip('"').startswith(g)})
    if not up: break
    if waited % 300 == 0: print("waiting: game running (%s), Blender not started (%d s)" % (", ".join(up), waited), flush=True)
    time.sleep(30); waited += 30
print("game check: none running", flush=True)
p = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", sys.argv[1], "--"] + sys.argv[2:], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
txt = p.stdout.decode("utf-8", "replace")
keep = [ln for ln in txt.splitlines() if not ln.startswith(("Fra:", "Saved:", " Time:")) and "Rendering" not in ln and "Synchroniz" not in ln]
print("\n".join(keep[-60:])); sys.exit(p.returncode)
