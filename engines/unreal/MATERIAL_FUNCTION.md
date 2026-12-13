# Material function `MF_True3D_TileUV` and the card material (Unreal Engine 5)

**Draft, untested.** Written from the sheet layout in `tools/true3d_sheet.py`; never opened in an Unreal editor. Node names are the editor's usual ones.

## The layout it reads

From `true3d_sheet.py`: tile `i` is pasted at column `i % columns`, row `i // columns` (line 50); rows are elevations in the order given, columns are yaw steps of `360 / columns` degrees (lines 10-11, 53). Unreal's UV origin is the top left, the same as the PNG, so no flip is needed.

```
sheet UV = ( (Column + s) / Columns ,  (Row + t) / Rows )        s, t = 0..1 inside the tile, from its left and top
```

## Parameters (set by `True3DCardComponent`)

| Name | Type | Meaning |
|---|---|---|
| `Columns`, `Rows` | scalar | the json's `columns`, `rows` |
| `Column`, `Row` | scalar | the tile to show |
| `Column2` | scalar | the next yaw tile (same as `Column` when not blending) |
| `Blend` | scalar | 0..1, weight of `Column2` |
| `TilePixels` | vector (R, G) | the json's `tile` width and height. A vector parameter is 4 wide: put a `ComponentMask (R, G)` after it before it goes into the function's Vector2 input |
| `Sheet` | texture | `<prefix>_sheet.png` |
| `SheetDepth` | texture | `<prefix>_sheet_depth.png` (optional) |
| `SphereDiameterCm` | scalar | `sphere_diameter_units` x centimetres per unit (optional, depth only) |

## `MF_True3D_TileUV`, node by node

Inputs: `UV` (Vector2, default `TexCoord[0]`), `Column` (scalar), `Row` (scalar), `Columns` (scalar), `Rows` (scalar), `TilePixels` (Vector2). Output: `SheetUV` (Vector2).

1. `Divide`: `HalfTexel = 0.5 / TilePixels` (a `Constant2Vector (0.5, 0.5)` divided by `TilePixels`).
2. `OneMinus` of `HalfTexel`, then `Clamp`: `UVc = clamp(UV, HalfTexel, 1 - HalfTexel)`. This keeps bilinear filtering from reading the neighbour tile at the tile's edge.
3. `AppendVector`: `Index = (Column, Row)`. Put a `Round` on each first, so a parameter of 2.9999 cannot land in tile 2.
4. `Add`: `Index + UVc`.
5. `AppendVector`: `Grid = (Columns, Rows)`.
6. `Divide`: `SheetUV = (Index + UVc) / Grid`. Connect to the output.

## The card material `M_True3D_Card`

Material settings: **Shading Model Unlit**, **Blend Mode Masked**, **Two Sided on**, Opacity Mask Clip Value 0.5 (the depth sheet itself is cut at alpha 128, line 49).

1. `TexCoord[0]` and the parameters go into `MF_True3D_TileUV` -> `UV_A`.
2. A second `MF_True3D_TileUV` with `Column2` in place of `Column` -> `UV_B`.
3. `TextureSampleParameter2D "Sheet"` twice, at `UV_A` and `UV_B` -> `A`, `B` (RGBA each).
4. `Lerp(A, B, Blend)` on RGB and on alpha. Plain mixing of straight-alpha colour is what `preview --blend` does (line 73). Where one tile is empty its colour is black (line 47 writes 0 there), so the mix darkens a little at outlines; to avoid it, mix premultiplied: `RGB = (A.rgb * A.a * (1 - Blend) + B.rgb * B.a * Blend) / max(alpha, 0.001)`.
5. RGB -> **Emissive Color**. Alpha -> **Opacity Mask**.

With `Blend` = 0 the second sample is wasted; make a variant without steps 2 and 4 for the nearest-tile case (a `StaticSwitchParameter` does it).

Why unlit: the pictures are flat colour with no baked light (README, "How it works", step 1), and a card has one normal, so lit shading would light it like a board. A normal sheet does not exist yet. For rough scene light, switch to Default Lit, put RGB in Base Color and set Roughness to 1; expect flat-board shading.

## Optional: the depth sheet

Coding (lines 12, 48, 55): grey 0 = empty; 1..255 runs from the nearest to the farthest point of the bounding sphere along the view, over `sphere_diameter_units`.

1. `TextureSampleParameter2D "SheetDepth"` at `UV_A` (sampler type Linear Grayscale) -> `g` (0..1).
2. `t = saturate((g * 255 - 1) / 254)`: 0 at the near side of the sphere, 1 at the far side.
3. Distance behind the sphere's near plane, in cm: `t * SphereDiameterCm`.
4. Set `bCardAtSphereFront` on the component (the card then sits on the sphere's near plane) and connect step 3 to **Pixel Depth Offset**. Pixel Depth Offset only pushes away from the camera, which is why the card moves to the front.

Limits: the offset runs along the camera ray, the sheet's depth along a parallel (orthographic) view, so it is close but not exact near the screen's edge; moving the card forward makes it larger on screen under perspective by the factor `dist / (dist - radius)` (radius = half of `SphereDiameterCm`): about 1 % at 100 radii, but 25 % at 5 radii, so use the depth option only for far cards or scale the card by `(dist - radius) / dist` (not in this draft). Do not blend depth between two tiles; read it from tile A only.

## Texture import settings

- `Sheet`: sRGB on, compression Default (BC3/DXT5, which `true3d_sheet.py cost` assumes at line 82) or BC7. Address mode Clamp.
- `SheetDepth`: sRGB **off**, compression Grayscale (G8), filter Nearest or Bilinear. Address mode Clamp.
- Mipmaps: each tile has only 4 source pixels of padding (line 40, measured before the resize), so low mips will mix neighbouring tiles. Start with Mip Gen Settings NoMipmaps, or limit the mip count, and see how far cards shimmer before changing it.
- Texture side: `make` caps the sheet at 4096 by default (`--max`, lines 41-42), which Unreal accepts. The sheet is generally not power-of-two (tile sides are multiples of 4, lines 42-43); Unreal needs power-of-two only for mips and streaming, another reason to start with NoMipmaps, or pad the texture to power-of-two on import (Texture > Power Of Two Mode: Pad To Power Of Two) and scale the UVs to match (not included in this draft).

## Variant: choosing the tile inside the material (no per-frame C++)

Needed for instanced cards, split screen and editor viewports, where one camera position set from C++ is wrong. Not written out as a full node list; the maths is the same as `PickTile` in the component:

```
L    = normalize( TransformVector(World -> Local)( CameraPosition - ObjectPosition ) )   // only valid if the mesh itself is NOT turned by C++
yaw  = frac( atan2(-L.y, L.x) / (2 * pi) ) * Columns
Column = floor(yaw + 0.5) mod Columns
Row    = nearest of the elevations to asin(L.z); for evenly spaced elevations: clamp(round((asin(L.z) in degrees - Elev0) / ElevStep), 0, Rows - 1)
```

The quad must then also be turned to the camera in the material (World Position Offset), since no C++ turns it. That part is not drafted here.
