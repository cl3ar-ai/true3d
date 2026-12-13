# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""Checks the angle and axis maths used by True3DCard.cs against cam() in tools/true3d_sheet.py (lines 26-28). No engine needed."""
import math
import numpy as np

def cam(yaw, elev):                      # copied from tools/true3d_sheet.py lines 26-28
    y, e = math.radians(yaw), math.radians(elev); d = np.array([math.sin(y) * math.cos(e), -math.cos(y) * math.cos(e), math.sin(e)]); f = -d
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); return d, r, np.cross(r, f), f

M = lambda v: np.array([-v[0], v[2], -v[1]])   # model (right-handed, Z up, front = -Y) -> Unity local (left-handed, Y up, front = +Z)
worst = 0.0
for elev in (-15, 10, 35, -60, 80):
    for k in range(16):
        yaw = 22.5 * k; d, r, u, f = cam(yaw, elev); dl = M(d)
        yaw2 = math.degrees(math.atan2(-dl[0], dl[2])) % 360.0; elev2 = math.degrees(math.asin(dl[1]))
        up = np.array([0, 1.0, 0]); right = np.cross(up, -dl); right /= np.linalg.norm(right); upv = np.cross(-dl, right)
        worst = max(worst, abs((yaw2 - yaw + 180) % 360 - 180), abs(elev2 - elev), np.abs(right - M(r)).max(), np.abs(upv - M(u)).max())
print("worst error over 80 views (degrees / unit vectors):", worst); assert worst < 1e-9
assert abs(np.linalg.det(np.array([[-1, 0, 0], [0, 0, 1], [0, -1, 0]])) + 1) < 1e-12   # a handedness flip, so the picture is not mirrored
print("PASS")
