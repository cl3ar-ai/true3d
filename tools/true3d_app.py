# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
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
    if len(orig) != 16: raise Stop("This object has no pictures yet. Use 'New from model' first.")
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
    from PIL import Image, ImageDraw, ImageTk

    try:                                    # crisp text on Windows; has to happen before the window exists
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

    # ---------------------------------------------------------------- the look, defined once
    VERSION = "0.1"
    EMPTY = "Start with New from model, or Open an object you built before."
    C = dict(bg="#15161a", panel="#1d1f25", raised="#282b34", hover="#333743", press="#3f4452", line="#30333d",
             text="#eef0f4", muted="#a0a7b3", faint="#6c7380",
             accent="#4aa8ff", accent_hover="#6cbaff", accent_press="#2f8fe8", on_accent="#08131f", focus="#b9dcff",
             ok="#6fd08c", warn="#e6b450", err="#ff6b6b", off_bg="#1b1d22", off_fg="#565c68",
             log="#0f1013", check_a="#1a1c21", check_b="#20232a", shade="#0b0c0f")
    F = dict(title=("Bahnschrift", 22), body=("Segoe UI", 10), small=("Segoe UI", 9), head=("Segoe UI", 8, "bold"),
             name=("Segoe UI", 13, "bold"), button=("Segoe UI", 10), primary=("Segoe UI", 10, "bold"), mono=("Consolas", 9))

    root = tk.Tk()
    root.title("True 3D")
    root.configure(bg=C["bg"])
    try:
        scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
    except Exception:
        scale = 1.0

    def px(n):
        return int(round(n * scale))

    G = px(8)                                # the spacing grid
    SIDE_W = px(376)                         # width of the left column
    MAX_SIDE = min(px(720), 800)             # the preview is never drawn larger than this (memory: 72 pictures are kept)
    SCRUB_H = px(20)
    win_w = min(px(1136), root.winfo_screenwidth() - px(80))
    win_h = min(px(784), root.winfo_screenheight() - px(120))
    root.geometry("%dx%d" % (win_w, win_h))
    root.minsize(min(px(960), win_w), min(px(600), win_h))

    q = queue.Queue()
    st = dict(name=None, label=None, files=[], cache=[], k=0, playing=True, busy=False, t0=0.0, last="", span=None, phase=0.0,
              side=None, bg_im=None, bg_ph=None, x0=0, x1=0, lay=None, details=True)

    # ---------------------------------------------------------------- small building blocks
    tip = dict(job=None, win=None)

    def tip_hide(_e=None):
        if tip["job"] is not None:
            root.after_cancel(tip["job"])
            tip["job"] = None
        if tip["win"] is not None:
            try:
                tip["win"].destroy()
            except tk.TclError:
                pass
            tip["win"] = None

    def tip_show(widget, text_fn):
        tip["job"] = None
        if not widget.winfo_exists():
            return
        text = text_fn()
        if not text:
            return
        win = tk.Toplevel(root)
        win.withdraw()
        win.wm_overrideredirect(True)
        try:
            win.attributes("-topmost", True)
        except tk.TclError:
            pass
        win.configure(bg=C["line"])
        tk.Label(win, text=text, justify="left", bg=C["panel"], fg=C["text"], font=F["small"], padx=G, pady=px(6)).pack(padx=1, pady=1)
        win.wm_geometry("+%d+%d" % (widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height() + px(6)))
        win.deiconify()
        tip["win"] = win

    def tooltip(widget, text_fn):
        def enter(_e):
            tip_hide()
            tip["job"] = root.after(600, lambda: tip_show(widget, text_fn))
        widget.bind("<Enter>", enter, add="+")
        widget.bind("<Leave>", tip_hide, add="+")
        widget.bind("<ButtonPress>", tip_hide, add="+")

    looks = {}                               # button -> its colours

    def paint_button(b, hover=False):
        look = looks[b]
        if str(b.cget("state")) == "normal":
            b.config(bg=look["hover"] if hover else look["bg"], cursor="hand2")
        else:
            b.config(bg=C["off_bg"], cursor="arrow")

    def make_button(parent, text, cmd, tip_text, needs_object=False, primary=False):
        if primary:
            look = dict(bg=C["accent"], hover=C["accent_hover"], press=C["accent_press"], fg=C["on_accent"])
        else:
            look = dict(bg=C["raised"], hover=C["hover"], press=C["press"], fg=C["text"])
        b = tk.Button(parent, text=text, command=cmd, relief="flat", bd=0, overrelief="flat", font=F["primary" if primary else "button"],
                      bg=look["bg"], fg=look["fg"], activebackground=look["press"], activeforeground=look["fg"],
                      disabledforeground=C["off_fg"], padx=px(12), pady=px(8), takefocus=1,
                      highlightthickness=2, highlightbackground=C["bg"], highlightcolor=C["focus"])
        looks[b] = look
        b.bind("<Enter>", lambda _e: paint_button(b, True), add="+")
        b.bind("<Leave>", lambda _e: paint_button(b, False), add="+")

        def text_fn():
            if str(b.cget("state")) == "normal":
                return tip_text
            if st["busy"]:
                return tip_text + "\nWait for the current job to finish."
            return tip_text + ("\nOpen an object first." if needs_object else "")
        tooltip(b, text_fn)
        return b

    def make_link(parent, text, cmd, tip_text):
        """A small clickable word (a Label, so the five real buttons stay the only tk.Button widgets)."""
        bg = parent.cget("bg")
        lab = tk.Label(parent, text=text, bg=bg, fg=C["accent"], font=F["small"], cursor="hand2", takefocus=1, padx=px(6), pady=px(2),
                       highlightthickness=1, highlightbackground=bg, highlightcolor=C["focus"])

        def go(_e=None):
            cmd()
            return "break"
        lab.bind("<Button-1>", go)
        lab.bind("<Return>", go)
        lab.bind("<space>", go)
        tooltip(lab, lambda: tip_text)
        return lab

    def head(parent, text, top=2):
        lab = tk.Label(parent, text=text, fg=C["faint"], bg=parent.cget("bg"), font=F["head"])
        lab.pack(anchor="w", pady=(top * G, px(4)))
        return lab

    def clock(sec):
        sec = int(sec)
        return "%d s" % sec if sec < 60 else "%d min %02d s" % (sec // 60, sec % 60)

    def first_line(val):
        lines = val.strip().splitlines()
        s = lines[0].strip() if lines else ""
        if s.endswith(" ..."):
            s = s[:-4]
        return s.rstrip(":")

    def is_error(val):
        return val.startswith("ERROR") or "FAILED" in val

    # ---------------------------------------------------------------- status line and log
    def set_status(text, kind="idle"):
        colour = dict(idle=C["muted"], busy=C["text"], ok=C["ok"], warn=C["warn"], err=C["err"])[kind]
        dot_colour = dict(idle=C["faint"], busy=C["accent"], ok=C["ok"], warn=C["warn"], err=C["err"])[kind]
        if len(text) > 140:
            text = text[:137] + "..."
        status.config(text=text, fg=colour)
        dot.itemconfigure(dot_item, fill=dot_colour)

    def log_add(val):
        tag = "err" if is_error(val) else ("ok" if val.startswith("READY") else "")
        logbox.config(state="normal")
        a = logbox.index("end-1c")
        logbox.insert("end", val + "\n", (tag,) if tag else ())
        st["span"] = (a, logbox.index("end-1c"), tag)
        logbox.see("end")
        logbox.config(state="disabled")

    def toggle_details():
        st["details"] = not st["details"]
        if st["details"]:
            logwrap.pack(fill="both", expand=True)
        else:
            logwrap.pack_forget()
        det_link.config(text="Hide" if st["details"] else "Show")

    # ---------------------------------------------------------------- the five actions (same work as before)
    def update_header():
        if st["name"]:
            name_var.set(st["name"])
            skin_var.set("Skin: %s" % st["label"])
        else:
            name_var.set("No object open")
            skin_var.set("New from model builds one. Open brings one back.")

    def refresh_buttons():
        for b in (b_new, b_open):
            b.config(state="disabled" if st["busy"] else "normal")
        for b in need:
            b.config(state="normal" if (st["name"] and not st["busy"]) else "disabled")
        for b in looks:
            paint_button(b)

    say = lambda s: q.put(("say", s))

    def start(fn, *a):
        if st["busy"]:
            return
        st.update(busy=True, t0=time.time(), last="", phase=0.0)
        set_status("Starting", "busy")
        elapsed.config(text="0 s")
        refresh_buttons()

        def work():
            try:
                q.put(("done", fn(*a, say)))
            except Stop as e:
                q.put(("say", str(e)))
                q.put(("idle", None))
            except Exception as e:
                q.put(("say", "ERROR: %r" % (e,)))
                q.put(("idle", None))
        threading.Thread(target=work, daemon=True).start()

    def do_build():
        f = filedialog.askopenfilename(title="Choose a 3D model", initialdir=os.path.join(APP, "in"), filetypes=[("3D model", "*.glb *.gltf")])
        if f:
            name_var.set(clean(os.path.splitext(os.path.basename(f))[0]))
            skin_var.set("Building ...")
            start(job_build, f)

    def do_skin():
        if not st["name"]:
            return
        d = filedialog.askdirectory(title="Choose the folder with your edited pictures", initialdir=os.path.join(paths(st["name"])[0], "pictures_to_edit"))
        if not d:
            return
        lab = simpledialog.askstring("True 3D", "A name for this skin:", initialvalue=clean(os.path.basename(d)), parent=root)
        if lab:
            start(job_skin, st["name"], d, lab)

    def do_open():
        f = filedialog.askdirectory(title="Choose an object you built before (a folder ending in _skins)", initialdir=os.path.join(APP, "out"))
        if not f:
            return
        if not os.path.basename(f).endswith("_skins"):
            set_status("That is not an object folder. Pick a folder whose name ends in _skins.", "warn")
            return
        name = os.path.basename(f)[:-6]
        labs = sorted(x for x in os.listdir(f) if os.path.isdir(os.path.join(f, x, "true3d")))
        if not labs:
            set_status("Nothing is built in that folder yet.", "warn")
            return
        show(name, "original" if "original" in labs else labs[-1])
        set_status("Opened %s / %s" % (st["name"], st["label"]), "idle")

    def folder(which):
        if not st["name"]:
            return
        p = os.path.join(paths(st["name"])[0], "pictures_to_edit" if which == "pics" else (st["label"] or ""))
        try:
            os.startfile(p)
        except OSError:
            set_status("Could not open the folder: %s" % p, "err")

    # ---------------------------------------------------------------- the preview
    def make_bg(side):
        im = Image.new("RGB", (side, side), C["check_a"])
        d = ImageDraw.Draw(im)
        cell = max(8, px(16))
        for iy, y in enumerate(range(0, side, cell)):
            for ix, x in enumerate(range(0, side, cell)):
                if (ix + iy) % 2:
                    d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=C["check_b"])
        try:                                 # a soft darkening toward the corners
            mask = Image.radial_gradient("L").resize((side, side), Image.BILINEAR).point(lambda v: int(v * 0.6))
            im = Image.composite(Image.new("RGB", (side, side), C["shade"]), im, mask)
        except Exception:
            pass
        return im

    def load_frame(k):
        side = st["side"]
        try:
            im = Image.open(st["files"][k])
            if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
                im = im.convert("RGBA").resize((side, side), Image.BILINEAR)
                out = st["bg_im"].copy()
                out.paste(im, (0, 0), im)
            else:
                out = im.convert("RGB").resize((side, side), Image.BILINEAR)
            return ImageTk.PhotoImage(out)
        except Exception:
            return False                     # a picture that cannot be read: the stage background is shown instead

    def draw_scrub():
        x0, x1 = st["x0"], st["x1"]
        y, t, r = SCRUB_H // 2, max(1, px(1)), px(5)
        scrub.coords(track, x0, y - t, x1, y + t)
        n = len(st["files"])
        if n and x1 > x0:
            frac = st["k"] / (n - 1.0) if n > 1 else 0.0
            xk = x0 + frac * (x1 - x0)
            scrub.coords(fill, x0, y - t, xk, y + t)
            scrub.coords(knob, xk - r, y - r, xk + r, y + r)
            scrub.itemconfigure(fill, state="normal")
            scrub.itemconfigure(knob, state="normal")
            scrub.config(cursor="hand2")
        else:
            scrub.itemconfigure(fill, state="hidden")
            scrub.itemconfigure(knob, state="hidden")
            scrub.config(cursor="arrow")

    def paint_frame():
        n = len(st["files"])
        if not n or not st["side"]:
            return
        k = st["k"] % n
        ph = st["cache"][k]
        if ph is None:
            ph = st["cache"][k] = load_frame(k)          # the reference kept in st["cache"] keeps the picture alive
        stage.itemconfigure(img_item, image=ph if ph else st["bg_ph"])
        angle.config(text="%d°" % int(round(360.0 * k / n)))
        draw_scrub()

    def update_play():
        has = bool(st["files"])
        play.config(text="Pause" if (st["playing"] or not has) else "Play", fg=C["accent"] if has else C["off_fg"], cursor="hand2" if has else "arrow")

    def refresh_stage():
        if not st["side"]:
            return
        if st["files"]:
            stage.itemconfigure(msg, state="hidden")
            paint_frame()
        else:
            stage.itemconfigure(img_item, image=st["bg_ph"])
            text = EMPTY if not st["name"] else "No preview found for %s / %s." % (st["name"], st["label"])
            stage.itemconfigure(msg, text=text, state="normal")
            angle.config(text="")
            draw_scrub()
        update_play()

    def place_items():
        side = st["side"]
        if not side:
            return
        w, h = stage.winfo_width(), stage.winfo_height()
        x0, y0 = (w - side) // 2, (h - side) // 2
        stage.coords(img_item, x0, y0)
        stage.coords(border, x0 - 1, y0 - 1, x0 + side, y0 + side)
        stage.coords(msg, w // 2, h // 2)
        stage.itemconfigure(msg, width=max(px(120), side - px(96)))
        st["x0"], st["x1"] = x0, x0 + side
        bar.grid_configure(padx=(max(0, x0), max(0, w - x0 - side)))
        draw_scrub()

    def rescale():
        """Fit the square preview to the space. Runs a moment after the window stops changing size, not on every tick."""
        st["lay"] = None
        w, h = stage.winfo_width(), stage.winfo_height()
        if w <= 1 or h <= 1:
            return
        side = max(px(120), min(min(w, h) - 2 * G, MAX_SIDE))
        if side != st["side"]:
            st["side"] = side
            st["bg_im"] = make_bg(side)
            st["bg_ph"] = ImageTk.PhotoImage(st["bg_im"])
            st["cache"] = [None] * len(st["files"])
        place_items()
        refresh_stage()

    def on_stage_size(_e):
        place_items()                        # cheap: keeps the picture centred while the window is dragged
        if st["lay"] is not None:
            root.after_cancel(st["lay"])
        st["lay"] = root.after(150, rescale)

    def show(name, label):
        d = os.path.join(paths(name)[1], "spin_" + label)
        fs = sorted(x for x in os.listdir(d) if re.match(r"f\d+\.png$", x))[:72] if os.path.isdir(d) else []
        st.update(name=name, label=label, k=0, playing=True, files=[os.path.join(d, x) for x in fs], cache=[None] * len(fs))
        update_header()
        caption.config(text="%s  /  %s" % (name, label))
        refresh_buttons()
        refresh_stage()

    def toggle_play():
        if not st["files"]:
            return
        st["playing"] = not st["playing"]
        update_play()

    def step(d):
        n = len(st["files"])
        if not n:
            return
        st["playing"] = False
        st["k"] = (st["k"] + d) % n
        update_play()
        paint_frame()

    def seek(e):
        n = len(st["files"])
        if not n or st["x1"] <= st["x0"]:
            return
        frac = min(1.0, max(0.0, (e.x - st["x0"]) / float(st["x1"] - st["x0"])))
        st["k"] = min(n - 1, int(round(frac * (n - 1))))
        paint_frame()

    def on_space(e):
        if isinstance(e.widget, tk.Button):  # Space on a focused button presses that button, nothing else
            return
        toggle_play()

    def on_arrow(e, d):
        if isinstance(e.widget, tk.Text):    # arrows inside Details move the text cursor
            return
        step(d)

    def on_stage_click(_e):
        stage.focus_set()
        toggle_play()

    # ---------------------------------------------------------------- layout
    root.rowconfigure(0, weight=1)
    root.columnconfigure(1, weight=1)

    left = tk.Frame(root, bg=C["bg"], width=SIDE_W)
    left.grid(row=0, column=0, sticky="ns", padx=(2 * G, G), pady=2 * G)
    left.pack_propagate(False)
    right = tk.Frame(root, bg=C["bg"])
    right.grid(row=0, column=1, sticky="nsew", padx=(G, 2 * G), pady=2 * G)

    tk.Label(left, text="True 3D", fg=C["text"], bg=C["bg"], font=F["title"]).pack(anchor="w")
    tk.Label(left, text="Build a 3D-looking object from 16 pictures of a model.", fg=C["muted"], bg=C["bg"], font=F["body"],
             wraplength=SIDE_W - G, justify="left").pack(anchor="w", pady=(0, 2 * G))

    card = tk.Frame(left, bg=C["panel"], highlightthickness=1, highlightbackground=C["line"])
    card.pack(fill="x")
    name_var, skin_var = tk.StringVar(), tk.StringVar()
    tk.Label(card, text="OPEN OBJECT", fg=C["faint"], bg=C["panel"], font=F["head"]).pack(anchor="w", padx=px(12), pady=(px(12), 0))
    tk.Label(card, textvariable=name_var, fg=C["text"], bg=C["panel"], font=F["name"], wraplength=SIDE_W - px(32), justify="left").pack(anchor="w", padx=px(12))
    tk.Label(card, textvariable=skin_var, fg=C["muted"], bg=C["panel"], font=F["small"], wraplength=SIDE_W - px(32), justify="left").pack(anchor="w", padx=px(12), pady=(0, px(12)))

    def button_row():
        f = tk.Frame(left, bg=C["bg"])
        f.pack(fill="x")
        f.columnconfigure(0, weight=1, uniform="col")
        f.columnconfigure(1, weight=1, uniform="col")
        return f

    head(left, "OBJECT")
    f_obj = button_row()
    b_new = make_button(f_obj, "New from model", do_build, "Pick a .glb model. Takes 16 pictures of it and builds the object.", primary=True)
    b_open = make_button(f_obj, "Open", do_open, "Open an object you built before (a folder ending in _skins).")
    head(left, "SKIN")
    f_skin = button_row()
    b_skin = make_button(f_skin, "New skin", do_skin, "Pick a folder with your edited pictures. Builds the object again with that look.", needs_object=True)
    head(left, "FOLDERS")
    f_fold = button_row()
    b_pics = make_button(f_fold, "Pictures", lambda: folder("pics"), "Open the folder with the 16 pictures, ready to edit.", needs_object=True)
    b_out = make_button(f_fold, "Output", lambda: folder("out"), "Open the folder with the finished object for this skin.", needs_object=True)
    b_new.grid(row=0, column=0, sticky="ew", padx=(0, G // 2))
    b_open.grid(row=0, column=1, sticky="ew", padx=(G // 2, 0))
    b_skin.grid(row=0, column=0, sticky="ew", padx=(0, G // 2))
    b_pics.grid(row=0, column=0, sticky="ew", padx=(0, G // 2))
    b_out.grid(row=0, column=1, sticky="ew", padx=(G // 2, 0))
    need = [b_skin, b_pics, b_out]

    det_head = tk.Frame(left, bg=C["bg"])
    det_head.pack(fill="x", pady=(2 * G, px(4)))
    tk.Label(det_head, text="DETAILS", fg=C["faint"], bg=C["bg"], font=F["head"]).pack(side="left")
    det_link = make_link(det_head, "Hide", toggle_details, "Show or hide the full record of what the app did.")
    det_link.pack(side="right")
    logwrap = tk.Frame(left, bg=C["log"], highlightthickness=1, highlightbackground=C["line"])
    logwrap.pack(fill="both", expand=True)
    logbox = tk.Text(logwrap, width=1, height=1, bg=C["log"], fg=C["muted"], relief="flat", bd=0, font=F["mono"], wrap="word", padx=G, pady=G,
                     insertbackground=C["log"], selectbackground=C["press"], selectforeground=C["text"], highlightthickness=0,
                     spacing1=px(1), spacing3=px(1), state="disabled", takefocus=0)
    logbox.pack(fill="both", expand=True)
    logbox.tag_configure("err", foreground=C["err"])
    logbox.tag_configure("warn", foreground=C["warn"])
    logbox.tag_configure("ok", foreground=C["ok"])

    right.rowconfigure(0, weight=1)
    right.columnconfigure(0, weight=1)
    stage = tk.Canvas(right, bg=C["bg"], bd=0, highlightthickness=1, highlightbackground=C["bg"], highlightcolor=C["focus"], takefocus=1, cursor="hand2")
    stage.grid(row=0, column=0, sticky="nsew")
    img_item = stage.create_image(0, 0, anchor="nw")
    border = stage.create_rectangle(0, 0, 0, 0, outline=C["line"])
    msg = stage.create_text(0, 0, text=EMPTY, fill=C["muted"], font=F["body"], justify="center")
    scrub = tk.Canvas(right, bg=C["bg"], bd=0, highlightthickness=0, height=SCRUB_H)
    scrub.grid(row=1, column=0, sticky="ew")
    track = scrub.create_rectangle(0, 0, 0, 0, fill=C["line"], outline="")
    fill = scrub.create_rectangle(0, 0, 0, 0, fill=C["accent"], outline="", state="hidden")
    knob = scrub.create_oval(0, 0, 0, 0, fill=C["text"], outline="", state="hidden")
    bar = tk.Frame(right, bg=C["bg"])
    bar.grid(row=2, column=0, sticky="ew")
    play = make_link(bar, "Pause", toggle_play, "Play or pause the turning preview (Space).\nLeft and Right step one picture at a time.")
    play.config(width=5, anchor="w", padx=0)
    play.pack(side="left")
    angle = tk.Label(bar, text="", fg=C["muted"], bg=C["bg"], font=F["small"], width=5, anchor="e")
    angle.pack(side="right")
    caption = tk.Label(bar, text="", fg=C["muted"], bg=C["bg"], font=F["body"])
    caption.pack(side="left", fill="x", expand=True)

    prog = tk.Canvas(root, bg=C["panel"], bd=0, highlightthickness=0, height=px(3))
    prog.grid(row=1, column=0, columnspan=2, sticky="ew")
    prog_bar = prog.create_rectangle(0, 0, 0, 0, fill=C["accent"], outline="", state="hidden")
    foot = tk.Frame(root, bg=C["panel"])
    foot.grid(row=2, column=0, columnspan=2, sticky="ew")
    dot = tk.Canvas(foot, bg=C["panel"], bd=0, highlightthickness=0, width=px(8), height=px(8))
    dot.pack(side="left", padx=(2 * G, G))
    dot_item = dot.create_oval(0, 0, px(8) - 1, px(8) - 1, fill=C["faint"], outline="")
    tk.Label(foot, text="True 3D  %s" % VERSION, fg=C["faint"], bg=C["panel"], font=F["small"]).pack(side="right", padx=(G, 2 * G), pady=px(6))
    elapsed = tk.Label(foot, text="", fg=C["muted"], bg=C["panel"], font=F["small"])
    elapsed.pack(side="right", padx=G)
    status = tk.Label(foot, text="", fg=C["muted"], bg=C["panel"], font=F["small"], anchor="w")
    status.pack(side="left", fill="x", expand=True)

    stage.bind("<Configure>", on_stage_size)
    stage.bind("<Button-1>", on_stage_click)
    scrub.bind("<Button-1>", seek)
    scrub.bind("<B1-Motion>", seek)
    root.bind("<space>", on_space)
    root.bind("<Left>", lambda e: on_arrow(e, -1))
    root.bind("<Right>", lambda e: on_arrow(e, 1))

    # ---------------------------------------------------------------- the one timer: worker messages, progress, the turning preview
    def finish(kind, val):
        st["busy"] = False
        elapsed.config(text="took " + clock(time.time() - st["t0"]))
        if kind == "done":
            try:
                show(*val)
                set_status("Done. %s / %s is ready." % (st["name"], st["label"]), "ok")
            except Exception as e:
                log_add("ERROR: %r" % (e,))
                set_status("ERROR: could not show the result. See Details.", "err")
        else:
            last = st["last"]
            if is_error(last):
                set_status(first_line(last) + ". See Details.", "err")
            else:
                set_status(first_line(last) or "Stopped.", "warn")
                if st["span"] and not st["span"][2]:
                    logbox.tag_add("warn", st["span"][0], st["span"][1])
            update_header()
        refresh_buttons()

    def pump():
        while True:
            try:
                kind, val = q.get_nowait()
            except queue.Empty:
                return
            if kind == "say":
                log_add(val)
                st["last"] = val
                if st["busy"]:
                    if is_error(val):
                        set_status(first_line(val), "err")
                    elif not val.startswith("   done in") and not val.startswith("READY"):
                        set_status(first_line(val), "busy")
            else:
                finish(kind, val)

    def tick():
        try:
            pump()
            if st["busy"]:
                elapsed.config(text=clock(time.time() - st["t0"]))
                w = prog.winfo_width()
                bw = max(px(80), w // 5)
                st["phase"] = (st["phase"] + 0.018) % 1.0
                x = st["phase"] * (w + bw) - bw
                prog.coords(prog_bar, x, 0, x + bw, px(3))
                prog.itemconfigure(prog_bar, state="normal")
            else:
                prog.itemconfigure(prog_bar, state="hidden")
            if st["playing"] and st["files"] and st["side"]:
                st["k"] = (st["k"] + 1) % len(st["files"])
                paint_frame()
        finally:
            try:
                root.after(83, tick)
            except tk.TclError:
                pass

    update_header()
    refresh_buttons()
    update_play()
    set_status("Ready", "idle")
    say("Ready. New from model: pick a .glb. New skin: pick the folder with your edited pictures.")
    tick()
    root.mainloop()


if __name__ == "__main__":
    A = sys.argv[1:]
    try:
        if not A: window()
        elif A[0] == "build": print("RESULT", job_build(A[1], print))
        elif A[0] == "skin": print("RESULT", job_skin(A[1], A[2], A[3], print))
        else: print(__doc__)
    except Stop as e: print("STOPPED:", e); sys.exit(2)
