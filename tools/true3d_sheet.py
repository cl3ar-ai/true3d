# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""true3d_sheet.py: a True 3D object as ONE SHEET OF PICTURES from many angles, for game engines (the standard "impostor" way:
a flat card that always faces the camera and shows the picture taken from the nearest angle). Plain PNG + a small JSON, no custom file type.

  python true3d_sheet.py make    <views dir> <out prefix> [--set pool] [--yaw 16] [--elev -15,10,35] [--tile 512] [--max 4096]
  python true3d_sheet.py preview <out prefix> <out.gif> [--elev 10] [--steps 96] [--blend]
  python true3d_sheet.py cost    <out prefix> [--model file.glb]

make writes:
  <prefix>_sheet.png        colour + alpha. Rows = elevations (first row = first --elev), columns = yaw steps (column 0 = seen from the front,
                            then the camera walks round the object to its left: 0, 360/N, 2*360/N ... degrees).
  <prefix>_sheet_depth.png  8-bit grey, same layout: 0 = empty, 1 = nearest .. 255 = farthest (along the view, over the object's bounding sphere).
                            For depth-tested or parallax-corrected cards; an engine that only wants flat sprites can ignore it.
  <prefix>_sheet.json       the layout: columns, rows, tile size in pixels, the angles, the card's size in the model's own units, and where the
                            object's centre sits inside a tile, so the card can be placed and scaled without guessing.
Every tile is cut to the same box (the union of the object's outline over all angles), so the object does not jump between tiles.
Colour is resized with premultiplied alpha (no dark or light fringe at the outline)."""
import json, math, os, sys, time
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("SL_PAINT_ORDER", "01,02,08,03,07,09,13,16,10,12,04,06,14,15,05,11")
A = sys.argv[1:]; opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d


def cam(yaw, elev):
    y, e = math.radians(yaw), math.radians(elev); d = np.array([math.sin(y) * math.cos(e), -math.cos(y) * math.cos(e), math.sin(e)]); f = -d
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); return d, r, np.cross(r, f), f


def make(vdir, prefix, log=print):
    from true3d_core import True3D
    SET = opt("--set", "pool"); NY = int(opt("--yaw", 16)); EL = [float(x) for x in opt("--elev", "-15,10,35").split(",")]; TH = int(opt("--tile", 512))
    meta = json.load(open(os.path.join(vdir, "meta.json"))); S = True3D(vdir, SET, list(range(len(meta[SET]))), 512, log=lambda *a: None); res = S.res; t0 = time.time()
    shots = []; box = [res, res, 0, 0]
    for e in EL:
        for k in range(NY):
            d, r, u, f = cam(360.0 * k / NY, e); img, m, info = S.render(d, r, u, f, want_depth=True); ys, xs = np.where(m)
            box = [min(box[0], xs.min()), min(box[1], ys.min()), max(box[2], xs.max() + 1), max(box[3], ys.max() + 1)]; shots.append((img, m, info["zc"]))
    pad = 4; x0, y0, x1, y1 = max(0, box[0] - pad), max(0, box[1] - pad), min(res, box[2] + pad), min(res, box[3] + pad); bw, bh = x1 - x0, y1 - y0
    MAXW = int(opt("--max", 4096))                                        # engines cap a texture side (s&box compiles images to at most 4096): the sheet never gets wider or taller
    TH = min(TH, int(MAXW * bh / bw / NY) // 4 * 4, MAXW // len(EL) // 4 * 4)
    TW = int(math.floor(TH * bw / bh / 4.0) * 4); sheet = Image.new("RGBA", (TW * NY, TH * len(EL))); dsheet = Image.new("L", (TW * NY, TH * len(EL)))
    for i, (img, m, zc) in enumerate(shots):
        a = m[y0:y1, x0:x1].astype(np.float32); rgb = img[y0:y1, x0:x1].astype(np.float32) * a[..., None]                       # premultiplied
        pm = Image.fromarray(np.dstack([rgb, a * 255]).astype(np.uint8), "RGBA").resize((TW, TH), Image.LANCZOS); p = np.array(pm).astype(np.float32); al = p[..., 3:4]
        p[..., :3] = np.where(al > 0, p[..., :3] * 255.0 / np.maximum(al, 1), 0); tile = Image.fromarray(np.clip(p, 0, 255).astype(np.uint8), "RGBA")
        z = np.where(m, np.clip(1 + (np.nan_to_num(zc) + 0.5) * 254.0, 1, 255), 0)[y0:y1, x0:x1].astype(np.uint8)
        dz = np.array(Image.fromarray(z, "L").resize((TW, TH), Image.NEAREST)); dz[np.array(tile)[..., 3] < 128] = 0
        c, r_ = i % NY, i // NY; sheet.paste(tile, (c * TW, r_ * TH)); dsheet.paste(Image.fromarray(dz, "L"), (c * TW, r_ * TH))
    os.makedirs(os.path.dirname(os.path.abspath(prefix)), exist_ok=True); sheet.save(prefix + "_sheet.png", optimize=True); dsheet.save(prefix + "_sheet_depth.png", optimize=True)
    D = 2.0 * meta["R"]                                                  # the bounding sphere's diameter, model units; one source pixel = D / res
    info = dict(format="true3d-sheet", version=1, columns=NY, rows=len(EL), tile=[TW, TH], yaw_step_degrees=360.0 / NY, yaw_degrees=[360.0 * k / NY for k in range(NY)], elevation_degrees=EL,
                yaw_note="column 0 is the object seen from the front; each next column moves the camera round the object to its left",
                card_size_units=[bw * D / res, bh * D / res], centre_in_tile=[(res / 2 - x0) / bw, (res / 2 - y0) / bh], sphere_diameter_units=D, depth_note="depth 1..255 spans the sphere diameter, 0 = empty",
                colour=os.path.basename(prefix) + "_sheet.png", depth=os.path.basename(prefix) + "_sheet_depth.png", source_pictures=len(meta[SET]), source_triangles=meta.get("triangles"))
    json.dump(info, open(prefix + "_sheet.json", "w"), indent=1)
    log("sheet: %d x %d tiles of %d x %d px = %d x %d; %.1f s for %d views (%.2f s each)" % (NY, len(EL), TW, TH, TW * NY, TH * len(EL), time.time() - t0, len(shots), (time.time() - t0) / len(shots)))
    return info


def load(prefix):
    info = json.load(open(prefix + "_sheet.json")); sheet = np.array(Image.open(prefix + "_sheet.png").convert("RGBA")); TW, TH = info["tile"]
    tile = lambda c, r: sheet[r * TH:(r + 1) * TH, c * TW:(c + 1) * TW].astype(np.float32); return info, tile


def preview(prefix, out):
    """what a game shows: the camera goes round, the card shows the nearest tile (or, with --blend, a mix of the two nearest: the usual impostor trick)."""
    info, tile = load(prefix); EL = info["elevation_degrees"]; NY = info["columns"]; e = float(opt("--elev", 10)); r = int(np.argmin([abs(x - e) for x in EL])); N = int(opt("--steps", 96)); TW, TH = info["tile"]
    frames = []; bg = np.array([24, 24, 24], np.float32)
    for i in range(N):
        pos = (i / N) * NY; c0 = int(math.floor(pos)) % NY; w = pos - math.floor(pos)
        if "--blend" in A: t = tile(c0, r) * (1 - w) + tile((c0 + 1) % NY, r) * w
        else: t = tile(int(round(pos)) % NY, r)
        a = t[..., 3:4] / 255.0; frames.append(Image.fromarray((t[..., :3] * a + bg * (1 - a)).astype(np.uint8)))
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=50, loop=0); print("preview", out, len(frames), "frames,", "blended" if "--blend" in A else "nearest tile")


def cost(prefix):
    info = json.load(open(prefix + "_sheet.json")); W, H = info["tile"][0] * info["columns"], info["tile"][1] * info["rows"]; f = os.path.getsize(prefix + "_sheet.png"); fd = os.path.getsize(prefix + "_sheet_depth.png")
    print("sheet %d x %d px: colour %.2f MB + depth %.2f MB on disk" % (W, H, f / 1e6, fd / 1e6))
    print("video memory, colour: %.1f MB uncompressed (4 bytes a pixel), %.1f MB block-compressed (BC3/DXT5, 1 byte a pixel); depth: %.1f MB (1 byte a pixel)" % (W * H * 4 / 1e6, W * H / 1e6, W * H / 1e6))
    print("drawn as: 2 triangles, 1 or 2 texture reads a pixel (the model it came from: %s triangles)" % info.get("source_triangles"))
    if opt("--model"): print("the model file: %.2f MB" % (os.path.getsize(opt("--model")) / 1e6))


if __name__ == "__main__":
    if len(A) >= 3 and A[0] == "make": make(os.path.abspath(A[1]), os.path.abspath(A[2]))
    elif len(A) >= 3 and A[0] == "preview": preview(os.path.abspath(A[1]), os.path.abspath(A[2]))
    elif len(A) >= 2 and A[0] == "cost": cost(os.path.abspath(A[1]))
    else: print(__doc__)
