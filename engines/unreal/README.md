# True 3D card for Unreal Engine 5 (draft)

> **UNTESTED IN THE ENGINE.** Nothing here has been compiled, opened or run in Unreal (no build, no editor, no game window). An independent check on 2026-12-13 compared only the maths and the json keys with `tools/true3d_sheet.py`, `tools/true3d_core.py` and `docs/ENGINES.md`: tile order, rows, yaw direction, flips and the nearest-tile rule all agree (`check_mapping.py`: 48 views, 0 mismatches). Five small code and wording fixes were made against the first draft (listed at the end). The Unreal API calls are still from memory.

> **Untested draft.** None of this has been compiled or opened in Unreal. The angle and axis maths has been checked against the sheet tool with a small Python script (`check_mapping.py`); the engine calls have not. Expect small compile fixes.

Shows a True 3D sheet (`python true3d_sheet.py make ...`, see [docs/ENGINES.md](../../../../docs/ENGINES.md) section 3) as one two-triangle card that turns to the camera and shows the picture taken from the nearest angle.

## Files

| File | What |
|---|---|
| `True3DCardComponent.h`, `.cpp` | A component that reads `<prefix>_sheet.json`, builds the quad at the right size, turns it to the camera every frame and sets the tile on the material. |
| `MATERIAL_FUNCTION.md` | The material function `MF_True3D_TileUV` and the card material, node by node, with texture import settings and the optional depth sheet. |
| `check_mapping.py` | Pure-maths check of the axis mapping (no engine). |

## Set-up

1. Make the sheet: `python true3d_sheet.py make <views dir> <out prefix>`. You get `<prefix>_sheet.png`, `<prefix>_sheet_depth.png`, `<prefix>_sheet.json`.
2. Import the two PNGs into the project with the settings in `MATERIAL_FUNCTION.md`. Copy the json somewhere under `Content/` and add that folder to *Project Settings > Packaging > Additional Non-Asset Directories To Copy*, so a packaged game still finds it.
3. Add the two source files to your game module. Replace `YOURGAME_API` with your module's macro. In `<Module>.Build.cs` add `"ProceduralMeshComponent"` and `"Json"` to the dependency module names, and enable the Procedural Mesh Component plugin.
4. Build the material from `MATERIAL_FUNCTION.md`.
5. On an actor, add a `True3DCard` component **under** the root (not as the root). Set `SheetJsonPath` (relative to `Content/`), `BaseMaterial`, `ColourTexture`, and `UnitsToCm` (100 if the source model was in metres).

## How the tile is chosen

The sheet's camera is `cam(yaw, elev)` in `tools/true3d_sheet.py` (lines 26-28): the camera sits at `(sin yaw cos elev, -cos yaw cos elev, sin elev)` from the object's centre. So in the model's axes the front is -Y, up is +Z, and a growing yaw walks the camera to the object's left (+X); column 0 is the front (lines 10-11, 54).

Unreal actors face +X with +Z up, and Unreal is left-handed, so the object's left is -Y. The component therefore treats model `(x, y, z)` as Unreal `(-y, -x, z)` in the parent's frame. With `L` the unit direction from the object to the camera in that frame:

```
yaw       = atan2(-L.Y, L.X)            in degrees, 0..360
elevation = asin(L.Z)
column    = floor(yaw / (360 / columns) + 0.5) mod columns
row       = the entry of elevation_degrees nearest to elevation
```

With `bBlendYaw`: `column = floor(pos)`, `next = column + 1 (mod columns)`, `weight = frac(pos)`, where `pos = yaw / step`; the same as `preview --blend` (lines 72-73).

## Card size and place

From the json (line 55): `card_size_units` is the card's width and height in model units; `centre_in_tile` is where the object's centre sits in a tile, as a fraction from the tile's left and top. The quad is built so that point is the component's origin, so the object does not shift when tiles change (every tile is cut to the same box, line 16).

The card is turned with `MakeFromXZ(direction to camera, object's up)`. That gives the same right and up vectors as the sheet's camera (checked for all 48 default views by `check_mapping.py`: 0 mismatches).

## Known limits

- **Untested** in any Unreal version. Names such as `FImageUtils::ImportFileAsTexture2D` and `CreateMeshSection_LinearColor` are written from memory of the UE5 API.
- One camera only: the tile is picked for player 0's camera. Split screen, scene captures and the editor viewport (when not playing) get that same tile. The fix is to pick the tile in the material; see the last section of `MATERIAL_FUNCTION.md`.
- Triangle winding is not checked, so the material is set Two Sided.
- The card faces the camera's *position*, the usual impostor choice. Seen from between two sheet angles the picture is up to half a step off (11.25 degrees of yaw at 16 columns), and above 35 or below -15 degrees of elevation (the defaults, line 33) it shows the nearest row it has.
- Unlit, no shadow, no normal sheet. The depth sheet is optional and approximate (see `MATERIAL_FUNCTION.md`).
- Non-uniform scale on the parent is not handled.
- Nearest tile at an exact half step: the component uses `floor(pos + 0.5)`; `preview` uses Python's `round` (half to even, line 74). They differ only when the camera is exactly between two columns.
- `bCardAtSphereFront` (depth option) makes the card larger on screen by `dist / (dist - radius)`; see `MATERIAL_FUNCTION.md`.
- `centre_in_tile` assumes the object's centre projects to the middle of the source picture (`res / 2` at line 55); that is read from the sheet tool, not from the renderer in `true3d_core`.
- The built-in Impostor Baker is a different thing (square `FramesXY` grid, static meshes): this sheet is a yaw x elevation rectangle and needs this custom material (ENGINES.md, section 3.2).

## Changes made by the checker (2026-12-13, also untested in the engine)

- `True3DCardComponent.cpp`: the direction to the camera is taken from the card's own position (`GetComponentLocation()`), not the parent's; they differ when the card has a relative offset.
- `True3DCardComponent.cpp`: added `#include "GameFramework/Actor.h"` (needed for `GetOwner()->GetActorTransform()`); `CastShadow = false` in the constructor instead of the setter; explicit `FVector2D(...)` and `float` casts where the draft relied on implicit conversions.
- `MATERIAL_FUNCTION.md`: `TilePixels` is a vector parameter, so it needs a `ComponentMask (R, G)` before the function; the size growth of the card with the depth option is given as a formula (the draft said "very slightly").
- `True3DCardComponent.h`, `check_mapping.py`: unchanged.
