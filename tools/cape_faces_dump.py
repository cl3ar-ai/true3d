# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""Blender side of cape_faces.py: writes the model's faces (welded corner ids, middles in world space, paint hue and saturation) to an .npz.
  blender -b --python cape_faces_dump.py -- <model.glb> <out.npz>"""
import bpy, sys, numpy as np
A = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=A[0]); bpy.context.view_layer.update()
o = [x for x in bpy.context.scene.objects if x.type == "MESH"]; assert len(o) == 1, "one mesh object expected"; o = o[0]; me = o.data; img = None
for m in me.materials:
    for n in (m.node_tree.nodes if m and m.use_nodes else []):
        if n.type == "BSDF_PRINCIPLED" and n.inputs["Base Color"].is_linked and n.inputs["Base Color"].links[0].from_node.type == "TEX_IMAGE": img = n.inputs["Base Color"].links[0].from_node.image
w_, h_ = img.size; px = np.empty(w_ * h_ * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(h_, w_, 4)
nv = len(me.vertices); co = np.empty(nv * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3); M = np.array(o.matrix_world); co = co @ M[:3, :3].T + M[:3, 3]
nl = len(me.loops); lv = np.empty(nl, np.int32); me.loops.foreach_get("vertex_index", lv); uv = np.empty(nl * 2, np.float32); me.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
npoly = len(me.polygons); lt = np.empty(npoly, np.int32); me.polygons.foreach_get("loop_total", lt); assert (lt == 3).all(), "triangles expected"
_, weld = np.unique(np.round(co * 1e5).astype(np.int64), axis=0, return_inverse=True); tri = weld.reshape(-1)[lv].reshape(-1, 3).astype(np.int32)
cu = uv.reshape(-1, 3, 2).mean(1); xi = np.clip((cu[:, 0] % 1.0 * w_).astype(int), 0, w_ - 1); yi = np.clip((cu[:, 1] % 1.0 * h_).astype(int), 0, h_ - 1); rgb = px[yi, xi, :3]
mx, mn = rgb.max(1), rgb.min(1); d_ = mx - mn; sat = np.where(mx > 0, d_ / np.maximum(mx, 1e-6), 0); r_, g_, b_ = rgb.T; dd = np.maximum(d_, 1e-6)
hue = np.where(mx == r_, ((g_ - b_) / dd) % 6, np.where(mx == g_, (b_ - r_) / dd + 2, (r_ - g_) / dd + 4)) * 60.0
np.savez_compressed(A[1], tri=tri, mid=co[lv].reshape(-1, 3, 3).mean(1).astype(np.float32), hue=hue.astype(np.float32), sat=sat.astype(np.float32), val=mx.astype(np.float32))
print("dumped", npoly, "faces,", int(weld.max()) + 1, "welded points of", nv)
