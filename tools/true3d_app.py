"""true3d_app.py: THE APP WINDOW .
One fixed recipe for everything, the one she called perfect on 2026-12-08 (tag true3d-skin-painted-once-v1):
  16 named pictures of the object (01_front ... 16_from_below_front_right)  ->  a solid carved from their depths  ->  each spot painted ONCE, from one picture.
Two jobs, each a chain of tools that already exist (nothing new is invented here):
  build  <model.glb>                      pictures (skin.py photos) + the object from them (skin.py apply ... original)
  skin   <name> <edited folder> <label>   edited pictures lined up on the originals (skin_prepare.py), unedited angles toned to match
                                          (skin_match_grey.py), then the object (skin.py apply)
  python true3d_app.py                    opens the window            (True3D.bat)
  python true3d_app.py build <model>      the same job without a window (used to test the app)
  python true3d_app.py skin <name> <folder> <label>
Rules kept by the app itself: a game check before every job (a game open = nothing starts); nothing is overwritten (a used skin name gets _2, _3 ...);
pictures that already exist for a model are kept (your edits live beside them); every command and its full output goes to out/<name>_skins/APP_LOG.txt.
"""
import hashlib, os, queue, re, shutil, subprocess, sys, threading, time
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(APP, "tools"); PY = sys.executable
ORDER = "01,02,08,03,07,09,13,16,10,12,04,06,14,15,05,11"          # paint once: the front picture first
NEIGH = {"01_front": "02_front_left,08_front_right", "02_front_left": "01_front,03_left_side", "03_left_side": "02_front_left,04_back_left", "04_back_left": "03_left_side,05_back",
         "05_back": "04_back_left,06_back_right", "06_back_right": "05_back,07_right_side", "07_right_side": "06_back_right,08_front_right", "08_front_right": "07_right_side,01_front",
         # the four from above: the two from-above pictures beside it, then the two level pictures under it (11 is exactly the frozen recipe of 2026-12-08)
         "09_from_above_front": "10_from_above_left_side,12_from_above_right_side,02_front_left,08_front_right", "10_from_above_left_side": "09_from_above_front,11_from_above_back,02_front_left,04_back_left",
         "11_from_above_back": "10_from_above_left_side,12_from_above_right_side,04_back_left,06_back_right", "12_from_above_right_side": "09_from_above_front,11_from_above_back,06_back_right,08_front_right",
         "13_from_below_front_left": "16_from_below_front_right,14_from_below_back_left,02_front_left", "14_from_below_back_left": "13_from_below_front_left,15_from_below_back_right,04_back_left",
         "15_from_below_back_right": "14_from_below_back_left,16_from_below_front_right,06_back_right", "16_from_below_front_right": "13_from_below_front_left,15_from_below_back_right,08_front_right"}
clean = lambda s: re.sub(r"[^A-Za-z0-9_]+", "_", s).strip("_") or "object"
paths = lambda name: (os.path.join(APP, "out", name + "_skins"), os.path.join(APP, "work", "skin_" + name))


class Stop(Exception): pass


def game_open():
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(T, "game_check.ps1")], stdout=subprocess.PIPE,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode != 0


def run(say, log, label, cmd):
    if game_open(): raise Stop("A game is open, so nothing was started. Close the game and press the button again.")
    t = time.time(); log.write("\n## %s  %s\n$ %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), label, " ".join(cmd))); say(label + " ...")
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=APP, env=dict(os.environ, OPENBLAS_NUM_THREADS="1", SL_PAINT_ORDER=ORDER),
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)); txt = p.stdout.decode("utf-8", "replace")
    log.write(txt + "\nexit %d, %.1f s\n" % (p.returncode, time.time() - t)); log.flush()
    if p.returncode: raise Stop("%s FAILED (see APP_LOG.txt):\n%s" % (label, txt[-1200:]))
    say("   done in %.0f s" % (time.time() - t)); return txt


def originals(name):
    pe = os.path.join(paths(name)[0], "pictures_to_edit")
    return sorted(f for f in os.listdir(pe) if re.match(r"\d\d_.*\.png$", f)) if os.path.isdir(pe) else []


def job_build(model, say):
    """model file -> the 16 pictures (kept if they are already there for this very file) -> the object, each spot painted once. Returns (name, label)."""
    model = os.path.abspath(model); name = clean(os.path.splitext(os.path.basename(model))[0]); base, wk = paths(name); os.makedirs(base, exist_ok=True); os.makedirs(wk, exist_ok=True)
    log = open(os.path.join(base, "APP_LOG.txt"), "a", encoding="utf-8"); sha = hashlib.sha256(open(model, "rb").read()).hexdigest(); mark = os.path.join(wk, "model.sha256")
    old = open(mark).read().strip() if os.path.exists(mark) else None; have = originals(name)
    if len(have) == 16 and old in (None, sha): say("The 16 pictures of this model are already there: kept.")
    else:
        run(say, log, "1 of 2  Taking the 16 pictures (Blender, hidden)", [PY, os.path.join(T, "skin.py"), "photos", model, name])
    open(mark, "w").write(sha)
    run(say, log, "2 of 2  Building the object from the pictures, each spot painted once", [PY, os.path.join(T, "skin.py"), "apply", name, os.path.join(base, "pictures_to_edit"), "original"])
    say("READY: %s" % os.path.join(base, "original")); log.close(); return name, "original"


def job_skin(name, folder, label, say):
    """edited pictures -> lined up on the originals -> unedited angles toned to match -> the object. Returns (name, label actually used)."""
    from PIL import Image
    base, wk = paths(name); orig = originals(name); folder = os.path.abspath(folder)
    if len(orig) != 16: raise Stop("This object has no pictures yet. Press 'Build from a 3D model' first.")
    label = clean(label or "skin"); n = 1
    while label == "original" or os.path.exists(os.path.join(base, label)): n += 1; label = re.sub(r"_\d+$", "", label) + "_%d" % n      # nothing is overwritten
    log = open(os.path.join(base, "APP_LOG.txt"), "a", encoding="utf-8"); stems = [o[:-4] for o in orig]; same, pairs, unknown = [], [], []
    for f in sorted(os.listdir(folder)):
        if not f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) or f.startswith("_"): continue
        low = os.path.splitext(f)[0].lower(); hit = [s for s in stems if low == s or (low.startswith(s) and not low[len(s)].isalpha())]     # "05_back (2)" is 05_back; "05_backright" is NOT (first check matched it to the wrong angle)
        if len(hit) != 1: unknown.append(f); continue
        im = Image.open(os.path.join(folder, f)); o = Image.open(os.path.join(base, "pictures_to_edit", hit[0] + ".png"))
        (same if (im.size == o.size and im.mode == "RGBA" and f.lower().endswith(".png")) else pairs).append((f, hit[0]))
    if unknown: say("NOT USED, the name does not tell which angle it is (keep the original names, e.g. 01_front.png): " + ", ".join(unknown))
    if not same and not pairs: raise Stop("No picture in that folder carries one of the 16 angle names, so there is nothing to build.")
    al = os.path.join(wk, "edited_" + label + "_aligned"); os.makedirs(al, exist_ok=True)
    for f, s in same: shutil.copyfile(os.path.join(folder, f), os.path.join(al, s + ".png"))
    if pairs: run(say, log, "1 of 3  Lining %d edited pictures up on the originals" % len(pairs), [PY, os.path.join(T, "skin_prepare.py"), name, folder, al] + ["%s=%s" % p for p in pairs])
    done = {s for _, s in same + pairs}; say("Edited angles: %d of 16. Unedited: %s" % (len(done), ", ".join(s for s in stems if s not in done) or "none"))
    spec = []
    for s in stems:
        nb = [x for x in NEIGH.get(s, "").split(",") if x in done]
        if s not in done and nb: spec.append("%s=%s" % (s, ",".join(nb)))
    final = os.path.join(wk, "edited_" + label)
    if spec: run(say, log, "2 of 3  Toning %d unedited angles to match the edited ones" % len(spec), [PY, os.path.join(T, "skin_match_grey.py"), os.path.join(base, "pictures_to_edit"), al, final] + spec)
    else: shutil.copytree(al, final, dirs_exist_ok=True)
    run(say, log, "3 of 3  Building the object, each spot painted once", [PY, os.path.join(T, "skin.py"), "apply", name, final, label])
    say("READY: %s" % os.path.join(base, label)); log.close(); return name, label


def window():
    import tkinter as tk
    from tkinter import filedialog, simpledialog
    from PIL import Image, ImageTk
    root = tk.Tk(); root.title("True 3D"); root.configure(bg="#181818"); root.geometry("1120x700")
    q = queue.Queue(); st = dict(name=None, label=None, frames=[], k=0, busy=False)
    left = tk.Frame(root, bg="#181818"); left.pack(side="left", fill="y", padx=14, pady=14); right = tk.Frame(root, bg="#181818"); right.pack(side="right", fill="both", expand=True, padx=14, pady=14)
    tk.Label(left, text="TRUE 3D", fg="#f0f2f6", bg="#181818", font=("Bahnschrift", 30)).pack(anchor="w")
    tk.Label(left, text="a solid object painted from 16 pictures", fg="#a5acb8", bg="#181818", font=("Segoe UI", 11)).pack(anchor="w", pady=(0, 14))
    obj = tk.StringVar(value="No object open"); tk.Label(left, textvariable=obj, fg="#78c8ff", bg="#181818", font=("Segoe UI", 12, "bold"), wraplength=380, justify="left").pack(anchor="w", pady=(0, 10))
    def head(text):
        tk.Label(left, text=text, fg="#6f7683", bg="#181818", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(12, 3))
    def row(*items):
        f = tk.Frame(left, bg="#181818"); f.pack(anchor="w"); out = []
        for text, cmd in items:
            b = tk.Button(f, text=text, command=cmd, width=19, height=2, bg="#2a2d36", fg="#f0f2f6", activebackground="#3a3e4a", activeforeground="#ffffff", disabledforeground="#5a5f6a", relief="flat", font=("Segoe UI", 11))
            b.pack(side="left", padx=(0, 6), pady=2); out.append(b)
        return out
    say = lambda s: q.put(("say", s))
    def start(fn, *a):
        if st["busy"]: return
        st["busy"] = True
        def work():
            try: q.put(("done", fn(*a, say)))
            except Stop as e: q.put(("say", str(e))); q.put(("idle", None))
            except Exception as e: q.put(("say", "ERROR: %r" % (e,))); q.put(("idle", None))
        threading.Thread(target=work, daemon=True).start()
    def do_build():
        f = filedialog.askopenfilename(title="Choose a 3D model", initialdir=os.path.join(APP, "in"), filetypes=[("3D model", "*.glb *.gltf")])
        if f: obj.set(clean(os.path.splitext(os.path.basename(f))[0])); start(job_build, f)
    def do_skin():
        if not st["name"]: return
        d = filedialog.askdirectory(title="Choose the folder with your edited pictures", initialdir=os.path.join(paths(st["name"])[0], "pictures_to_edit"))
        if not d: return
        lab = simpledialog.askstring("True 3D", "A name for this skin:", initialvalue=clean(os.path.basename(d)), parent=root)
        if lab: start(job_skin, st["name"], d, lab)
    def do_open():
        f = filedialog.askdirectory(title="Choose an object you built before (a folder ending in _skins)", initialdir=os.path.join(APP, "out"))
        if f and os.path.basename(f).endswith("_skins"):
            name = os.path.basename(f)[:-6]; labs = sorted(x for x in os.listdir(f) if os.path.isdir(os.path.join(f, x, "true3d")))
            if labs: show(name, "original" if "original" in labs else labs[-1])
    def folder(which):
        if not st["name"]: return
        p = os.path.join(paths(st["name"])[0], "pictures_to_edit" if which == "pics" else (st["label"] or "")); os.startfile(p)
    head("OBJECT"); row(("New from model", do_build), ("Open", do_open))
    head("SKIN"); need = row(("New skin", do_skin))
    head("FOLDERS"); need += row(("Pictures", lambda: folder("pics")), ("Output", lambda: folder("out")))
    for b_ in need: b_.config(state="disabled")
    head("LOG"); logbox = tk.Text(left, width=52, height=14, bg="#101114", fg="#c9ced8", relief="flat", font=("Consolas", 9), wrap="word"); logbox.pack(anchor="w")
    view = tk.Label(right, bg="#181818"); view.pack(expand=True); cap = tk.Label(right, text="", fg="#a5acb8", bg="#181818", font=("Segoe UI", 11)); cap.pack()
    def show(name, label):
        d = os.path.join(paths(name)[1], "spin_" + label); fs = sorted(x for x in os.listdir(d) if re.match(r"f\d+\.png$", x)) if os.path.isdir(d) else []
        st.update(name=name, label=label, k=0, frames=[ImageTk.PhotoImage(Image.open(os.path.join(d, x)).convert("RGB").resize((640, 640), Image.BILINEAR)) for x in fs[:72]])
        for b_ in need: b_.config(state="normal")
        obj.set("%s  /  %s" % (name, label)); cap.config(text="" if fs else "no spin found for %s / %s" % (name, label))
    def tick():
        try:
            while True:
                kind, val = q.get_nowait()
                if kind == "say": logbox.insert("end", val + "\n"); logbox.see("end")
                else:
                    st["busy"] = False
                    if kind == "done": show(*val)
        except queue.Empty: pass
        if st["frames"]: st["k"] = (st["k"] + 1) % len(st["frames"]); view.config(image=st["frames"][st["k"]])
        root.after(83, tick)
    say("Ready. New from model: pick a .glb. New skin: pick the folder with your edited pictures."); tick(); root.mainloop()


if __name__ == "__main__":
    A = sys.argv[1:]
    try:
        if not A: window()
        elif A[0] == "build": print("RESULT", job_build(A[1], print))
        elif A[0] == "skin": print("RESULT", job_skin(A[1], A[2], A[3], print))
        else: print(__doc__)
    except Stop as e: print("STOPPED:", e); sys.exit(2)
