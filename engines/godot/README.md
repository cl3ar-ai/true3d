# True 3D card for Godot 4 (draft, UNTESTED IN THE ENGINE)

**These files have never been compiled or run in Godot.** Not the shader, not the script. An independent check (2026-12-13) compared them line by line with `tools/true3d_sheet.py`, `tools/true3d_core.py` (render) and the Garry's Mod card in `engines/gmod`; the layout and angle maths agree (see `VERDICT.md` one folder up). A headless parse check with the Godot 4.7 on this PC was tried and gave no answer (that Godot crashes with `--check-only` even on a deliberately broken file), so syntax is checked by reading only. Expect to fix small things on first run, and look once in the engine that the figure is not mirrored and turns the right way.

Changes the checker made to the draft (script only; the shader is unchanged):
- `yaw_offset_degrees` now reaches the shader when changed after `build()` (the draft sent it once).
- the elevation list is padded with zeros by hand instead of `resize()`.
- `str()` instead of `String()` on the json's `colour` value; `return parsed as Dictionary`.
- an error when `elevation_degrees` does not have one entry per row.

---


It shows a True 3D every-side sheet as one flat card (two triangles) that faces the camera and shows the tile taken from the nearest yaw and elevation.

| File | What it is |
|---|---|
| `true3d_card.gdshader` | Spatial shader. In `vertex()` it finds the camera's yaw and elevation in the card's own space, picks the column and row, and stands the quad up facing the camera. In `fragment()` it reads that tile. |
| `true3d_card.gd` | Script for a `MeshInstance3D`. Once, at `_ready()`, it reads `<prefix>_sheet.json`, loads the colour PNG, makes a 1 x 1 `QuadMesh` and fills the shader's uniforms. Nothing runs per frame in script. |
| `check_pick.py` | The shader's maths re-typed in numpy and compared with `cam()` of the sheet tool for all 48 default cameras. Result: 48 checked, 0 wrong. It proves the maths, not the Godot code. |

## Use

1. Make a sheet: `python tools/true3d_sheet.py make <views dir> <out prefix>`.
2. Copy `<prefix>_sheet.png` and `<prefix>_sheet.json` into the Godot project, side by side, with both draft files in one folder.
3. In the PNG's Import tab turn **Mipmaps > Generate off** (mipmaps mix neighbouring tiles) and re-import.
4. Add a `MeshInstance3D`, attach `true3d_card.gd`, set **Sheet Json** to the json's path, run the scene.

The node's origin is the object's centre (the centre of its bounding sphere), not its feet.

## What it reads from the json

Keys as written by `make()` in `tools/true3d_sheet.py`, lines 53-56:

| Key | Used for |
|---|---|
| `format` | must be `"true3d-sheet"` |
| `columns`, `rows` | the grid: columns are yaw steps, rows are elevations |
| `tile` | `[width, height]` of one tile in pixels; with the grid it gives the sheet size, used to keep samples half a pixel inside a tile |
| `elevation_degrees` | one angle per row, row 0 at the top of the sheet (default `-15, 10, 35`); the shader picks the nearest |
| `card_size_units` | `[width, height]` of the card in the model's units |
| `centre_in_tile` | where the object's centre sits in a tile, `[x, y]` from 0 to 1, y from the top; that point of the card is kept on the node's origin |
| `sphere_diameter_units` | the culling box (the shader moves the vertices, so the mesh's own box would be wrong) |
| `colour` | file name of the colour sheet, looked for beside the json |

Not used: `yaw_degrees` and `yaw_step_degrees` (the shader uses `360 / columns`, which is the same thing, line 53), `depth`, `source_pictures`, `source_triangles`.

## The angle rule

The sheet tool places the camera of column `k`, row elevation `e` at direction `(sin yaw cos e, -cos yaw cos e, sin e)` from the object's centre, with `yaw = 360 k / columns`, in a Z-up space (line 27). Column 0 is the front; each next column moves the camera round the object to its left (line 54).

A glTF import turns that space's `(x, y, z)` into Godot's `(x, z, -y)`. So with `d` = the direction from the card to the camera in the card's own space:

- yaw = `atan(d.x, d.z)`, column = `round(yaw / (360 / columns))` wrapped into `0 .. columns - 1`
- elevation = `asin(d.y)`, row = the nearest entry of `elevation_degrees`

This means **the figure's front is the node's +Z**, as for any imported glTF model. Godot's own "forward" is -Z: if you want that, set `yaw_offset_degrees` to 180. Turning the node turns the figure, because the angle is measured in the node's space.

## Known limits and things not verified

- **Nothing here has run in Godot.** Likely trouble spots: the uniform array set from a `PackedFloat32Array`; `varying flat`; reading a `res://` json with `FileAccess` in an exported game.
- **Shadows.** In a shadow pass the shader's camera values may be the light's, so the shadow would show the side the light sees (right) or something wrong. Not checked. Turn `cast_shadow` off if it looks wrong.
- **Nearest tile only.** The figure steps every 22.5 degrees of yaw. Blending the two nearest tiles (the sheet tool's `preview --blend`) is not written.
- **Above 35 and below -15 degrees** (with the default rows) the card keeps showing the last row, so a camera straight overhead sees a steep side view laid flat.
- **Depth sheet not used.** The card is a flat plane in the depth buffer; things cross it as a plane. `<prefix>_sheet_depth.png` (0 = empty, 1 nearest .. 255 farthest over the sphere's diameter) could push `DEPTH` per pixel; not written.
- **Unlit.** The sheet's colour has no baked light and no normals, so the shader is `unshaded`. Remove that render mode for scene light on a flat plane.
- **Hard edge.** Alpha is cut at 0.5 (`alpha_cut`), so cards write depth and need no sorting. Edges are not soft.
- **Perspective.** The tiles were drawn with an orthographic camera; very close to the card the perspective of a real model is missing.
- **Non-uniform scale** on the node skews the angle pick slightly.
- **Rows:** the shader holds at most 8 elevations.
