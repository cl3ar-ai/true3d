# True 3D sheet in s&box: True3DCard

**UNTESTED DRAFT (2026-12-11).** Written by reading the engine's public C# source (github.com/Facepunch/sbox-public, master). Nobody has compiled or run it in s&box yet.

## What it does
`True3DCard.cs` is a `Component`. It shows one tile of a True 3D sheet on an upright card that turns about the up axis to face the camera. Each frame it works out where the camera is in the object's own axes, picks column = round(yaw / yaw_step) mod columns (yaw from the object's front, +x, toward its left, +y) and the row with the nearest elevation, and shows that tile with cut-out alpha.

## Mechanism chosen, and why
The built-in `SpriteRenderer` with `Billboard = YOnly`, `Opaque = true`, `AlphaCutoff = 0.5`.
- `SpriteRenderer` has no texture rect or UV offset: a frame is one whole `Texture` (`Sprite.Frame`, Resources/Sprite/Sprite.Animation.cs). So the sheet is cut once at start into columns x rows textures (`Texture.GetBitmap` -> `Bitmap.Crop` -> `Bitmap.ToTexture`), made into one runtime sprite (`Sprite.FromTextures`), and per frame only `CurrentFrameIndex` changes.
- Why not the others: `Graphics.Draw( Span<Vertex>, ... )` in a `SceneCustomObject` and a `Mesh` + `Model.Builder` quad both exist (Systems/Render/Graphics.Draw.cs, Resources/Mesh/Mesh.cs), but each needs a material with an unlit alpha-tested shader and a texture attribute name we could not confirm. `game/core/shaders/sprite.shader` (attribute `BaseTexture`) blends and has no alpha test. The sprite route uses only named public properties and gets facing, cut-out, lighting, shadows and sorting from the engine.
- Sources (engine/Sandbox.Engine/ unless said): Scene/Components/Render/SpriteRenderer.cs; Resources/Sprite/Sprite.cs; Systems/SceneSystem/SpriteBatchSceneObject.cs (size, aspect, pivot); game/core/shaders/sprite/sprite_ps.shader (YOnly = locked to world up, alpha discard); Resources/Textures/Texture.Read.cs, Bitmap/Bitmap.Transforms.cs, Bitmap/Bitmap.Texture.cs; Scene/Components/Component.cs (`OnPreRender`); Scene/Scene/Scene.Camera.cs.

## How the PNG becomes a texture
- Put `name_sheet.png` anywhere under the project's `Assets` folder and drop it on the component's `Sheet` slot. A texture slot fed from an image file goes through the "Image File" texture generator, which compiles it (`ImageFileGenerator`, Resources/Textures/Generators/ImageFileTextureGenerator.cs). Its `MaxSize` is 4096 by default: a wider sheet is scaled down, so the component takes the tile size from the texture, not the JSON. Turn on its `Lossless` option for pixel art.
- A raw image path also loads at run time with no compile: `Texture.Load( "path.png" )` ends in the image loader for .png .jpg .jpeg .gif .webp .tga .exr .pfm .ies (Resources/Textures/Texture.Load.cs `TryToLoad`; Loader/ImageLoader.cs). This settles the open point in docs/ENGINES.md from source; it is still untested.
- Official docs page on image import was not found (sbox.game/dev/doc pages for textures returned 404).

## How to add it
1. Copy `True3DCard.cs` into the project's `Code` folder.
2. Make a GameObject, add the component `True3DCard`. It adds a `SpriteRenderer` by itself (`[RequireComponent]`).
3. Set `Sheet`. Either set `LayoutJson` to the JSON's path under Assets, or type columns, rows, yaw step, elevations and centre from the JSON.
4. Set `Height` (world units, inches) and `VerticalOffset`. The object's front is the GameObject's +x.
The depth sheet is not used.

## Sharing True 3D objects
- One asset: publish it from the editor as a package; others reference it from the Cloud Browser or by ident in code, and it downloads by itself (https://sbox.game/dev/doc/assets/resources/cloud-assets ; steps: https://wiki.facepunch.com/sbox/UploadingAssets, community wiki). The doc shows `Cloud.Model`; a call for a texture or sprite was not seen there.
- Component plus sheets together: a Library, which has its own `Assets` and `Code` folders and is published from the Library Manager with "Publish Project" (https://sbox.game/dev/doc/code/libraries).

## UNVERIFIED
1. Everything, in the sense that it never ran. In particular:
2. `Texture.GetBitmap` on a block-compressed compiled sheet (GPU read-back) returning correct straight-alpha pixels.
3. Pivot signs: `Origin` x from the left, y from the top, larger y lifts the card (read from the shader, not seen on screen). Same for `VerticalOffset`.
4. Left/right: that tiles are not mirrored and that yaw runs the right way round. If wrong, set `FlipHorizontal` on the SpriteRenderer or negate `d.y`.
5. A loose `.json` under Assets being readable through `FileSystem.Mounted`, in the editor and in a published package.
6. `System.Text.Json.Serialization.JsonPropertyName` passing the s&box code whitelist.
7. `Texture.IsLoaded` being true by `OnStart` for a compiled sheet (the component retries each frame until it is).
8. Publishing a texture or sprite as a single cloud package, and any package size limit.
9. `Scene.Camera` in the editor's scene view (the component has no `ExecuteInEditor`; it runs in play mode only).

## Known limits
- Steps between views: the tile changes every 22.5 degrees with no blending; three elevations only.
- Unlit (fullbright) unless `Lit` is on; lit sprites have no normal map, so light does not follow the form.
- Cut-out edges are hard. With `Opaque` off the card blends and then needs `IsSorted`, with the usual sorting faults between translucent things.
- No shadow by default (`SpriteRenderer.Shadows` exists; the shadow would be the flat card's).
- The card faces the camera's view plane and stays upright, so from high above it looks thin.
- Memory: the tiles are uncompressed RGBA with mips (about 0.7 MB per 260 x 512 tile, 34 MB for 48) on top of the sheet. Selection uses `Scene.Camera` only (one view; no split screen or VR eye handling).
