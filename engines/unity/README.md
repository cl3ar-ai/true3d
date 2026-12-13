# True 3D card for Unity (URP): draft, untested

**Status: UNTESTED DRAFT.** Nothing here has been compiled or run in Unity. The shader and the script were written from the sheet format and from Unity's documented API. Only the angle and axis maths were checked, outside Unity (`check_math.py`). Expect to fix compile errors on first import.

It shows a True 3D sheet as one flat card (two triangles) that turns to the camera and shows the picture taken from the nearest angle. This is the standard impostor way.

## Files

| File | What it is |
|---|---|
| `True3DCard.shader` | URP unlit shader `True3D/Card`. Cut-out alpha, picks one tile of the sheet, can write per-pixel depth from the depth sheet, can mix the two nearest yaw tiles. |
| `True3DCard.cs` | MonoBehaviour. Reads `<name>_sheet.json`, builds the quad, and before every camera renders picks the tile and turns the quad. |
| `check_math.py` | Checks the yaw, elevation and card axes against `cam()` in `tools/true3d_sheet.py`. Needs numpy only. |

## What you need

- A sheet made with `python tools/true3d_sheet.py make <views dir> <out prefix>`: `<name>_sheet.png`, `<name>_sheet_depth.png`, `<name>_sheet.json`.
- A Unity project on the Universal Render Pipeline. The Unity and URP versions it works on are not known yet.

## Use

1. Copy the two PNGs, the JSON, `True3DCard.shader` and `True3DCard.cs` into `Assets/`.
2. Import settings, colour sheet: sRGB on, "Alpha Is Transparency" on, Non-Power of 2 = None (a sheet is not a power of two, for example 4032 x 1392), Max Size = 4096 (the default 2048 would shrink the sheet), Wrap = Clamp, no compression or a high-quality one.
3. Import settings, depth sheet: sRGB off, single channel (R 8), Non-Power of 2 = None, Max Size = 4096, Filter = Point, Generate Mip Maps off, no compression.
4. Make an empty GameObject where the object should stand. Add `True3DCard`. Drag in the JSON, the colour sheet, the depth sheet (optional) and the shader.
5. Press Play, or look in the Scene view (the script runs in edit mode).

Options on the component:

- `unitScale`: Unity units per model unit.
- `frontIsMinusZ`: the object's front is the transform's +Z by default; tick this for -Z.
- `blendYaw`: mix the two nearest yaw tiles instead of snapping.
- `useDepth`: write per-pixel depth from the depth sheet, so cards cut into each other and into the scene instead of being flat planes.

## How it reads the sheet

From `tools/true3d_sheet.py`:

- Columns are yaw steps. Column 0 is the object seen from the front; each next column moves the camera round the object to its left (JSON `yaw_note`). Rows are elevations in the order of `elevation_degrees`; row 0 is the top of the PNG. Unity's v = 0 is the bottom of a texture, so the script uses `v0 = 1 - (row + 1) / rows`.
- The sheet's cameras live in a right-handed space with Z up and the object's front toward -Y (`cam()`). The script maps model `(x, y, z)` to Unity local `(-x, z, -y)`. With `d` = direction from the object to the camera in the transform's own axes: `yaw = atan2(-d.x, d.z)`, `elevation = asin(d.y)`.
- Yaw: nearest column, wrapping round. Elevation: the row whose angle is nearest. A camera above the highest row or below the lowest keeps showing that row.
- The quad is `card_size_units` wide and high. Its origin is the object's centre, placed with `centre_in_tile` (x from the left, y from the top), so the object does not jump between tiles.
- Depth: value 0 is empty, 1..255 run from nearest to farthest over `sphere_diameter_units`. The card stands on the centre plane, so the shader moves each pixel by `((g - 1) / 254 - 0.5) * diameter` along the card's own facing.
- Tile UVs are pulled in by half a pixel so the next tile does not bleed in.

## Known limits and open points

- Never compiled, never run. Every point below is unconfirmed in the engine.
- The quad is turned in `RenderPipelineManager.beginCameraRendering`. Whether a transform change made there always reaches that same camera's culling has not been checked.
- Each card has its own material, so cards do not batch. For crowds, move the tile choice into the vertex shader and use GPU instancing.
- No shadow pass: the card casts no shadow. No fog. No `DepthNormals` pass, so effects that need scene normals (for example SSAO set to Depth Normals) will not see the card.
- Unlit: the sheet's colour is flat, with no baked light, and the card takes no scene light.
- The per-pixel depth path (`SV_Depth`) is the least certain part, above all the depth convention on OpenGL-style platforms. It also switches off early depth testing for the card.
- Mip maps: tiles sit edge to edge in the sheet, so low mip levels mix neighbours at tile borders. Turn mip maps off or limit them if seams show at a distance.
- Non-uniform scale on the GameObject or its parents will skew the card. `_DepthSpan` uses the transform's x scale.
- The transform's position is the centre of the object's bounding sphere as the sheet defines it, not its feet. Where that centre sits relative to the source model's own origin was not looked up for this draft.
- The yaw blend mixes colour only; depth comes from the nearer tile.
- With few elevation rows (three by default), the picture is wrong from steep angles above or below. That is a limit of the sheet, not of this code.

## Changed by the independent check (2026-12-13)

The sheet maths (tile order, rows, yaw direction, axes, JSON keys, nearest tile) was compared with `tools/true3d_sheet.py` and a real sheet and left as it was. Three engine-side faults found by reading were fixed; none of the fixes has been compiled or run in Unity either.

- Shader: the two switches are now `multi_compile_local`. With `shader_feature_local` a player build strips them, because the material is made by the script at run time, and depth and blending would do nothing outside the editor.
- Shader: the depth sampler is now `t3d_point_clamp_sampler`. Newer URP versions already declare `sampler_PointClamp`, so the old line would likely fail to compile there.
- Script: `OnValidate` no longer destroys and rebuilds the card (Unity forbids `DestroyImmediate` there); it marks the card and the rebuild runs in `Update` or the editor's next tick.
- This file: Max Size = 4096 added to the import settings.

## Check the maths

```
python check_math.py
```

It runs 80 views through the same formulas as the script and compares them with the sheet tool's own camera. Expected last line: `PASS`.

## Licence

MIT, as the rest of True 3D.
