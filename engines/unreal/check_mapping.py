# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""Checks the draft's axis mapping against cam() in tools/true3d_sheet.py (lines 26-28). Pure maths, no engine.
model (right-handed, Z up, front = -Y)  ->  Unreal object frame (left-handed, Z up, front = +X):  U = (-my, -mx, mz)"""
import math, numpy as np
def cam(yaw, elev):  # copied from true3d_sheet.py lines 26-28
    y, e = math.radians(yaw), math.radians(elev); d = np.array([math.sin(y) * math.cos(e), -math.cos(y) * math.cos(e), math.sin(e)]); f = -d
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); return d, r, np.cross(r, f), f
M = lambda v: np.array([-v[1], -v[0], v[2]])
NY, EL = 16, [-15, 10, 35]; bad = 0
for ri, e in enumerate(EL):
    for k in range(NY):
        d, r, u, f = cam(360.0 * k / NY, e); L = M(d)
        yaw = math.degrees(math.atan2(-L[1], L[0])) % 360; elev = math.degrees(math.asin(L[2]))
        col = int(math.floor(yaw / (360 / NY) + 0.5)) % NY; row = int(np.argmin([abs(x - elev) for x in EL]))
        # FRotationMatrix::MakeFromXZ(L, (0,0,1)): X = L, Y = Z ^ X, Z = X ^ Y  (same cross formula as numpy)
        X = L; Y = np.cross([0, 0, 1.0], X); Y /= np.linalg.norm(Y); Z = np.cross(X, Y)
        ok = col == k and row == ri and np.allclose(-Y, M(r), atol=1e-9) and np.allclose(Z, M(u), atol=1e-9)
        bad += not ok
print("checked", NY * len(EL), "views; mismatches:", bad)
