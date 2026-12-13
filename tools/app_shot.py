# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""Check picture of the True 3D window without putting it on the screen.
  app_shot.py <out.png> [<name>_skins folder]
The window is created far off-screen, 'Open' is pressed with the folder answered for it, and the window is read with PrintWindow (no focus, no keys)."""
import sys, os, ctypes, tkinter as tk
from tkinter import filedialog
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import true3d_app as A
out = os.path.abspath(sys.argv[1]); pick = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else None
class OffTk(tk.Tk):
    def __init__(self, *a, **k):
        super().__init__(*a, **k); self.after(600, self.press); self.after(3000, self.shot)
    def geometry(self, g=None):
        return super().geometry(g + "+9000+100" if g and "+" not in g and not os.environ.get("TRUE3D_SHOT_ONSCREEN") else g)     # TRUE3D_SHOT_ONSCREEN=1: on the screen, for a true picture (the desktop does not compose off-screen windows)
    def walk(self, w=None):
        w = w or self
        for c in w.winfo_children(): yield c; yield from self.walk(c)
    def press(self):
        names = [c.cget("text") + ("" if str(c.cget("state")) == "normal" else " (off)") for c in self.walk() if isinstance(c, tk.Button)]; print("BUTTONS", names)
        if pick: [c.invoke() for c in self.walk() if isinstance(c, tk.Button) and c.cget("text") == "Open"]
    def shot(self):
        from PIL import Image
        import ctypes.wintypes as W
        u, g = ctypes.windll.user32, ctypes.windll.gdi32; self.update(); h = u.GetParent(self.winfo_id()) or self.winfo_id(); r_ = W.RECT(); u.GetWindowRect(h, ctypes.byref(r_)); w, hh = r_.right - r_.left, r_.bottom - r_.top     # the whole window with its frame, as the desktop composes it
        dc = u.GetDC(h); mdc = g.CreateCompatibleDC(dc); bmp = g.CreateCompatibleBitmap(dc, w, hh); g.SelectObject(mdc, bmp)
        best = None
        for flag in (2, 3, 0, 1):                                   # 2 = PW_RENDERFULLCONTENT: what the screen compositor has, canvases included
            u.PrintWindow(h, mdc, flag); buf = ctypes.create_string_buffer(w * hh * 4)
            class BI(ctypes.Structure): _fields_ = [("s", W.DWORD), ("w", W.LONG), ("h", W.LONG), ("p", W.WORD), ("b", W.WORD), ("c", W.DWORD), ("z", W.DWORD), ("x", W.LONG), ("y", W.LONG), ("u", W.DWORD), ("i", W.DWORD)]
            bi = BI(ctypes.sizeof(BI), w, -hh, 1, 32, 0, 0, 0, 0, 0, 0); g.GetDIBits(mdc, bmp, 0, hh, buf, ctypes.byref(bi), 0)
            im = Image.frombuffer("RGBA", (w, hh), buf, "raw", "BGRA", 0, 1).convert("RGB"); e = im.convert("L").getextrema(); print("flag", flag, e)
            if e[0] != e[1]: best = im; break
        im = best or im; im.save(out)
        print("BUTTONS_AFTER", [c.cget("text") + ("" if str(c.cget("state")) == "normal" else " (off)") for c in self.walk() if isinstance(c, tk.Button)])
        print("SHOT", out, im.size, "extrema", im.convert("L").getextrema()); self.destroy()
tk.Tk = OffTk; filedialog.askdirectory = lambda **k: pick
A.window()
