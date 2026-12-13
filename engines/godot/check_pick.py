# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""Checks the shader's maths (re-typed in numpy) against cam() of tools/true3d_sheet.py for all 48 sheet cameras. No Godot involved."""
import math, numpy as np
def cam(yaw, elev):  # copied from true3d_sheet.py lines 26-28
    y, e = math.radians(yaw), math.radians(elev); d = np.array([math.sin(y) * math.cos(e), -math.cos(y) * math.cos(e), math.sin(e)]); f = -d
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); return d, r, np.cross(r, f), f
G = lambda v: np.array([v[0], v[2], -v[1]])  # glTF import: Z-up (x, y, z) -> Godot (x, z, -y)
NY, EL = 16, [-15.0, 10.0, 35.0]; bad = 0
for ri, e in enumerate(EL):
    for k in range(NY):
        d, r, u, f = cam(360.0 * k / NY, e); d, r, u = G(d), G(r), G(u)
        yaw = math.degrees(math.atan2(d[0], d[2])); col = math.floor(yaw / (360.0 / NY) + 0.5) % NY
        el = math.degrees(math.asin(d[1])); row = int(np.argmin([abs(x - el) for x in EL]))
        r2 = np.cross(-d, [0, 1.0, 0]); r2 /= np.linalg.norm(r2); u2 = np.cross(r2, -d)
        ok = col == k and row == ri and np.allclose(r, r2, atol=1e-9) and np.allclose(u, u2, atol=1e-9); bad += not ok
print("48 cameras checked, wrong:", bad)
