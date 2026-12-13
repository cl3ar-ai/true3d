# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""render_views.py (paladin-views, 2026-12-07): the 3D model -> many pictures with depth. Background Blender only (start through tools/run_blender.py).
  blender -b --factory-startup --python render_views.py -- <model.glb> <ABSOLUTE out folder> [--res 1024] [--pool 256] [--spin 72] [--only pool|spin]
Each view is ORTHOGRAPHIC, unlit (the model's own base-colour texture as emission, exact texel, 1 sample, box filter 0.01 px: no blur, no AA).
  <out>/pool/v0000.png (RGBA) + v0000_d.npz (uint16 depth along the view, 0 = empty, 1..65535 over the bounding sphere's diameter)
  <out>/spin/...   the HELD-OUT turn (elevation 0, yaw 2.5 + 5 k): never given to the True3D build, only to compare against.
  <out>/meta.json  centre c, radius R, per view: viewer direction d, right r, up u, forward f.   pixel x = (dot(P-c,r)/(2R)+0.5)*res ; y(top-down) = (0.5-dot(P-c,u)/(2R))*res ; depth = dot(P-c,f)+R
Pool directions: Fibonacci sphere (Gonzalez 2010), so subsets can be drawn later for the how-many-angles question. A game check runs before EVERY render (waits, closes nothing).
"""
import json, math, os, subprocess, sys, time
import bpy, numpy as np
from mathutils import Vector, Matrix

A = sys.argv[sys.argv.index("--") + 1:]; glb, out = os.path.abspath(A[0]), os.path.abspath(A[1])
opt = lambda k, d=None: A[A.index(k) + 1] if k in A else d
RES = int(opt("--res", 1024)); NPOOL = int(opt("--pool", 256)); NSPIN = int(opt("--spin", 72)); ONLY = opt("--only", ""); TEX = opt("--tex")
GAMES = ("cs2", "mordhau", "aimbeast", "valorant", "unrealeditor")

def game_wait():
    w = 0
    while True:
        names = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], stdout=subprocess.PIPE).stdout.decode("utf-8", "replace").lower()
        up = sorted({g for g in GAMES for ln in names.splitlines() if ln.split(",")[0].strip('"').startswith(g)})
        if not up: return
        if w % 300 == 0: print("waiting: game running (%s) (%d s)" % (", ".join(up), w), flush=True)
        time.sleep(30); w += 30

t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
sc = bpy.context.scene; bpy.context.view_layer.update()
shapes = {pb.custom_shape for a_ in sc.objects if a_.type == "ARMATURE" for pb in a_.pose.bones if pb.custom_shape}      # 2026-12-08: the importer's bone-shape ball is not the model
meshes = [o for o in sc.objects if o.type == "MESH" and o not in shapes and not o.hide_render]
nf = sum(len(o.data.polygons) for o in meshes); nt = sum(len(o.data.loop_triangles) or 0 for o in meshes)
for o in meshes: o.data.calc_loop_triangles()
nt = sum(len(o.data.loop_triangles) for o in meshes)
HAND = opt("--hand")                                             # 2026-12-10: keep ONE hand only (its own close pictures, so the fingers get enough cells to be rigged)
if HAND:                                                         # --hand L|R --wrist-z <world z> --side-x <world x>: cut flat at the wrist (hole closed), keep the pieces beyond side-x
    import bmesh
    WZ, SX = float(opt("--wrist-z")), float(opt("--side-x")); kept = 0
    for o in meshes:
        o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4); bm = bmesh.new(); bm.from_mesh(o.data)
        cut = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, WZ), plane_no=(0, 0, 1), clear_outer=True, clear_inner=False)
        edges = [e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if edges: bmesh.ops.holes_fill(bm, edges=edges, sides=0)
        seen = set(); drop = []
        for v0 in bm.verts:                                      # loose pieces: keep those whose middle lies beyond side-x (L: x greater, R: x smaller)
            if v0 in seen: continue
            comp = [v0]; seen.add(v0); i_ = 0
            while i_ < len(comp):
                for e in comp[i_].link_edges:
                    w_ = e.other_vert(comp[i_])
                    if w_ not in seen: seen.add(w_); comp.append(w_)
                i_ += 1
            mx = sum(v.co.x for v in comp) / len(comp)
            if (mx > SX) if HAND == "L" else (mx < SX): kept += len(comp)
            else: drop += comp
        bmesh.ops.delete(bm, geom=drop, context="VERTS"); bm.to_mesh(o.data); bm.free(); o.data.update()
    bpy.context.view_layer.update(); print("hand %s: cut at z %.4f, side x %.4f, %d vertices kept" % (HAND, WZ, SX, kept), flush=True)
W = []; dg = bpy.context.evaluated_depsgraph_get()               # 2026-12-08: bounds from the mesh AS DRAWN (a rigged model's raw points sit elsewhere)
for o in meshes:
    ev = o.evaluated_get(dg); me = ev.data; n = len(me.vertices); co = np.zeros(n * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    M = np.array(ev.matrix_world); W.append(co @ M[:3, :3].T + M[:3, 3])
W = np.concatenate(W); lo, hi = W.min(0), W.max(0); c = (lo + hi) / 2; R = float(np.sqrt(((W - c) ** 2).sum(1).max())) * 1.01
print("import %.1f s: %d mesh objects, %d faces, %d triangles, %d vertices; bbox %s .. %s; centre %s R %.5f" % (time.time() - t0, len(meshes), nf, nt, len(W), lo, hi, c, R), flush=True)

PART = opt("--part")                                             # 2026-12-10: --part cape | nocape: the cloak alone, or the figure without it (same framing as the whole model, so both solids share one space)
if PART:                                                         # a face is CLOAK when its paint is purple: hue between --hue-lo and --hue-hi degrees, saturation above --sat-min
    import colorsys
    HLO, HHI, SMIN = float(opt("--hue-lo", 255)), float(opt("--hue-hi", 345)), float(opt("--sat-min", 0.10)); tot = [0, 0]
    for o in meshes:
        me = o.data; img = None
        for m in me.materials:
            for n in (m.node_tree.nodes if m and m.use_nodes else []):
                if n.type == "BSDF_PRINCIPLED" and n.inputs["Base Color"].is_linked and n.inputs["Base Color"].links[0].from_node.type == "TEX_IMAGE": img = n.inputs["Base Color"].links[0].from_node.image
        assert img is not None, "--part needs a painted model (base colour picture)"
        w_, h_ = img.size; px = np.empty(w_ * h_ * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(h_, w_, 4)
        nl = len(me.loops); uv = np.empty(nl * 2, np.float32); me.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
        npoly = len(me.polygons); ls = np.empty(npoly, np.int32); lt = np.empty(npoly, np.int32); me.polygons.foreach_get("loop_start", ls); me.polygons.foreach_get("loop_total", lt)
        cu = np.add.reduceat(uv, ls, axis=0) / lt[:, None]; xi = np.clip((cu[:, 0] % 1.0 * w_).astype(int), 0, w_ - 1); yi = np.clip((cu[:, 1] % 1.0 * h_).astype(int), 0, h_ - 1); rgb = px[yi, xi, :3]
        mx, mn = rgb.max(1), rgb.min(1); d_ = mx - mn; sat = np.where(mx > 0, d_ / np.maximum(mx, 1e-6), 0); r_, g_, b_ = rgb.T; dd = np.maximum(d_, 1e-6)
        hue = np.where(mx == r_, ((g_ - b_) / dd) % 6, np.where(mx == g_, (b_ - r_) / dd + 2, (r_ - g_) / dd + 4)) * 60.0
        cloak = (hue >= HLO) & (hue <= HHI) & (sat >= SMIN)
        if opt("--part-mask"): cloak = np.load(opt("--part-mask")); assert len(cloak) == npoly, "the face list is for another model"     # from cape_faces.py: cloth plus its pale edges
        print("hue histogram of faces with saturation >= %.2f (30 degree bins): %s" % (SMIN, np.histogram(hue[sat >= SMIN], bins=12, range=(0, 360))[0].tolist()), flush=True)
        import bmesh
        bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); kill = np.where(~cloak if PART == "cape" else cloak)[0]
        bmesh.ops.delete(bm, geom=[bm.faces[int(i)] for i in kill], context="FACES"); bm.to_mesh(me); bm.free(); me.update(); tot[0] += int(cloak.sum()); tot[1] += npoly
    for o in meshes: o.data.calc_loop_triangles()
    bpy.context.view_layer.update(); print("part %s: %d of %d faces are cloak (hue %.0f..%.0f, sat >= %.2f)" % (PART, tot[0], tot[1], HLO, HHI, SMIN), flush=True)

# ---- materials: A = base colour as emission; B = world position as emission
matsA, texinfo = {}, []
def base_image(m):
    if not m or not m.use_nodes: return None
    for n in m.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            l = n.inputs["Base Color"].links
            if l and l[0].from_node.type == "TEX_IMAGE": return l[0].from_node
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE": return n
    return None
def emis(name, img_node=None):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt_ = m.node_tree; nt_.nodes.clear()
    o_ = nt_.nodes.new("ShaderNodeOutputMaterial"); e = nt_.nodes.new("ShaderNodeEmission"); nt_.links.new(e.outputs[0], o_.inputs[0])
    if name.startswith("POS"):
        g = nt_.nodes.new("ShaderNodeNewGeometry"); nt_.links.new(g.outputs["Position"], e.inputs["Color"])
    elif img_node is not None:
        t = nt_.nodes.new("ShaderNodeTexImage"); t.image = img_node.image; t.interpolation = "Closest"; nt_.links.new(t.outputs["Color"], e.inputs["Color"])
    return m
POS = emis("POS")
slots = []
for o in meshes:
    for s in o.material_slots:
        orig = s.material; key = orig.name if orig else "none"
        if key not in matsA:
            tn = base_image(orig)
            if TEX:                                              # --tex: this picture is the base colour (for models whose file carries no texture)
                class _T: pass
                tn = _T(); tn.image = bpy.data.images.load(TEX)
            matsA[key] = emis("COL_" + key, tn)
            texinfo.append({"material": key, "image": tn.image.name if tn else None, "size": list(tn.image.size) if tn else None})
        slots.append((s, matsA[key]))
print("materials:", json.dumps(texinfo), flush=True)

# ---- render settings
sc.render.engine = "CYCLES"; cy = sc.cycles
prefs = bpy.context.preferences.addons["cycles"].preferences
for dev in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = dev; prefs.get_devices()
        for d in prefs.devices: d.use = d.type != "CPU"
        if any(d.use for d in prefs.devices): break
    except Exception as ex: print("device", dev, "failed", ex)
cy.device = "GPU"; print("cycles device:", prefs.compute_device_type, [(d.name, d.use) for d in prefs.devices], flush=True)
cy.samples = 1; cy.use_adaptive_sampling = False; cy.use_denoising = False; cy.max_bounces = 0; cy.pixel_filter_type = "BOX"; cy.filter_width = 0.01
sc.render.resolution_x = sc.render.resolution_y = RES; sc.render.resolution_percentage = 100; sc.render.film_transparent = True; sc.render.use_persistent_data = True
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"; sc.render.dither_intensity = 0
sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = False; sc.world.color = (0, 0, 0)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = 2 * R; cam.data.clip_start = 0.001 * R; cam.data.clip_end = 6 * R
cv = Vector(c.tolist())

def basis(d):
    d = np.array(d, float); d /= np.linalg.norm(d); f = -d; z = np.array([0, 0, 1.0])
    r = np.cross(f, z)
    if np.linalg.norm(r) < 1e-6: r = np.array([1.0, 0, 0])
    r /= np.linalg.norm(r); u = np.cross(r, f); return d, r, u, f

def fib(n):
    g = (1 + 5 ** 0.5) / 2; k = np.arange(n); z = 1 - (2 * k + 1) / n; ph = 2 * math.pi * k / g; s = np.sqrt(1 - z * z)
    return np.stack([s * np.cos(ph), s * np.sin(ph), z], 1)

sets = {}
ART = None
if "--artist16" in A:                                              # 2026-12-08 ("i dont see a front view"): 16 views an artist expects, named, instead of the evenly spread ones
    side = ["front", "front_left", "left_side", "back_left", "back", "back_right", "right_side", "front_right"]; ART = []
    for k, nm in enumerate(side): ART.append((45.0 * k, 0.0, "%02d_%s" % (k + 1, nm)))
    for k, nm in enumerate(["front", "left_side", "back", "right_side"]): ART.append((90.0 * k, 45.0, "%02d_from_above_%s" % (k + 9, nm)))
    for k, nm in enumerate(["front_left", "back_left", "back_right", "front_right"]): ART.append((45.0 + 90.0 * k, -45.0, "%02d_from_below_%s" % (k + 13, nm)))
    rad = math.radians; sets["pool"] = [basis((math.sin(rad(y)) * math.cos(rad(e)), -math.cos(rad(y)) * math.cos(rad(e)), math.sin(rad(e)))) for y, e, _ in ART]
elif ONLY in ("", "pool"): sets["pool"] = [basis(d) for d in fib(NPOOL)]
if ONLY in ("", "spin"):
    sets["spin"] = [basis((math.sin(math.radians(y)), -math.cos(math.radians(y)), 0)) for y in [2.5 + 360.0 * k / NSPIN for k in range(NSPIN)]]
mp = os.path.join(out, "meta.json"); meta = json.load(open(mp)) if os.path.exists(mp) else {}
meta.update({"c": c.tolist(), "R": R, "res": RES, "faces": nf, "triangles": nt, "vertices": int(len(W)), "materials": texinfo})

def shot(path, fmt):
    game_wait()
    s = sc.render.image_settings
    if fmt == "PNG": s.file_format = "PNG"; s.color_mode = "RGBA"; s.color_depth = "8"; s.compression = 60
    else: s.file_format = "OPEN_EXR"; s.color_mode = "RGBA"; s.color_depth = "32"
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)

for name, views in sets.items():
    od = os.path.join(out, name); os.makedirs(od, exist_ok=True); meta[name] = []; ts = []
    for i, (d, r, u, f) in enumerate(views):
        t1 = time.time()
        cam.matrix_world = Matrix(((r[0], u[0], d[0], c[0] + d[0] * 3 * R), (r[1], u[1], d[1], c[1] + d[1] * 3 * R), (r[2], u[2], d[2], c[2] + d[2] * 3 * R), (0, 0, 0, 1)))
        for s, m in slots: s.material = m
        shot(os.path.join(od, "v%04d.png" % i), "PNG"); ta = time.time() - t1
        for s, m in slots: s.material = POS
        ex = os.path.join(od, "_pos.exr"); shot(ex, "EXR")
        im = bpy.data.images.load(ex); px = np.empty(RES * RES * 4, np.float32); im.pixels.foreach_get(px); bpy.data.images.remove(im)
        px = px.reshape(RES, RES, 4)[::-1]; dep = (px[..., :3] - c.astype(np.float32)) @ f.astype(np.float32) + R
        q = np.where(px[..., 3] > 0.5, np.clip(np.rint(dep / (2 * R) * 65534) + 1, 1, 65535), 0).astype(np.uint16)
        np.savez_compressed(os.path.join(od, "v%04d_d.npz" % i), d=q)
        meta[name].append(dict({"d": d.tolist(), "r": r.tolist(), "u": u.tolist(), "f": f.tolist()}, **({"name": ART[i][2], "yaw": ART[i][0], "elev": ART[i][1]} if ART and name == "pool" else {}))); ts.append(time.time() - t1)
        if i < 3 or i % 16 == 0: print("%s %d/%d: colour %.2f s, both %.2f s, covered %.3f" % (name, i, len(views), ta, ts[-1], float((q > 0).mean())), flush=True)
    meta[name + "_seconds_per_view"] = float(np.mean(ts)); meta[name + "_first_view_seconds"] = ts[0]
    print("%s done: %d views, mean %.2f s per view (first %.2f s)" % (name, len(views), np.mean(ts), ts[0]), flush=True)
    json.dump(meta, open(mp, "w"))
try: os.remove(os.path.join(out, "spin", "_pos.exr")); os.remove(os.path.join(out, "pool", "_pos.exr"))
except OSError: pass
print("total %.1f s" % (time.time() - t0))
