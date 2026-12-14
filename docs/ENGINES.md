# True 3D impostor sheets: engine notes (s&box, Garry's Mod, Unreal 5) and untested draft cards (s&box, Garry's Mod, Godot 4, Unity, Unreal 5, browser viewer)

Scope: how to show a True 3D object as an impostor sheet (one RGBA atlas of yaw columns x elevation rows, 16 x 3 by default (`--yaw`, `--elev` of `tools/true3d_sheet.py make`), a depth atlas of the same layout, and a JSON grid layout; a camera-facing quad shows the tile nearest the view angle).
Status of the code in this repository: every engine draft (`engines/sbox`, `engines/gmod`, `engines/godot`, `engines/unity`, `engines/unreal`) and `viewer/viewer.html` is UNTESTED in its engine or browser. Sections 1 to 3 are the research notes written before the drafts; where a draft later settled or contradicted a note, a line starting "Draft:" says so.
Confidence tags: [OFFICIAL] = engine/vendor doc page; [WIKI] = community-run wiki on an official host; [THIRD] = third-party site; [UNVERIFIED] = could not confirm, do not rely on it.
Research date: 2026-12-11. Official s&box doc pages (sbox.game/dev/doc/...) returned 404 when fetched; s&box claims below come from sbox.game/api pages and the Facepunch wiki.

---

## 1. s&box (Facepunch, Source 2, C#)

### 1.1 Texture formats
- Imported textures compile to Source 2 VTEX: the source `.vtex` describes the compile, the compiled file is `.vtex_c`; tools compile automatically for most uses. [WIKI-ish Valve, https://developer.valvesoftware.com/wiki/VTEX_C]
- Import formats listed for s&box: PNG, JPG, TGA, PSD, TIF, PFM, MKS, EXR. [THIRD, https://bobico-shader-docs.vercel.app/docs/general-info/textures-n-formats]. Same site says power-of-two sizes are recommended; it does not cite an official source. [THIRD, unverified against official]
- Sprite sheets for the particle editor: PNG/TGA/PSD/MKS; older wiki revision says sprite sheets over 2 MB may fail to compile, newer revision says single-image VTEX has no such limit; status unclear. [WIKI, https://wiki.facepunch.com/sbox/using_custom_sprites~edit]
- Runtime PNG loading from code: the API has `Texture.Load(filesystem, path)`, `LoadFromFileSystem`, `LoadAsync`, `LoadFromFileSystemAsync`, and creation calls `Create`, `CreateCustom`, `CreateRenderTarget` [OFFICIAL API index, https://sbox.game/api/Sandbox.Texture]. The `Load` example in the API docs uses a `.vtex` path [OFFICIAL, https://sbox.game/api/graphics/Sandbox.Texture/Load]. **UNVERIFIED in the engine: whether `Load` accepts a raw `.png` path at runtime without a compiled `.vtex`.** Draft: `engines/sbox/README.md` reports, from reading the engine's public C# source, that a raw image path does load at run time; that reading has not been run either. Also UNVERIFIED: whether `Texture.CreateCustom`/`Create` can take raw RGBA bytes (test it).
- Compression: wiki recommends BC7 for colour textures. [WIKI, https://wiki.facepunch.com/sbox/Shaders/TextureFormats~diff:551259]
- Materials compile to text VMAT. [THIRD, bobico link above]

Practical: ship the atlas as PNG in the addon, import it through the Asset Browser (gets a VTEX), and reference it by path. Runtime PNG-from-disk is the fallback to test.

### 1.2 Model formats (brief)
- Models compile to `.vmdl` from FBX/OBJ-type sources through the asset pipeline. [UNVERIFIED in this run; s&box wiki "Importing and creating assets" page exists: https://wiki.facepunch.com/sbox/Importing_and_creating_assets~edit, content not read]. Not needed for impostors (the quad is generated).

### 1.3 Drawing a camera-facing quad that shows a UV tile
- API: `Sandbox.Graphics.Draw` has five overloads; the signatures take `Material material` and optional `RenderAttributes attributes` (default null), plus a `Span<Vertex>` overload [OFFICIAL API, https://sbox.game/api/Sandbox.Graphics/Draw.md]. The page gives no prose descriptions, so the exact rect/quad overload is UNVERIFIED.
- Custom scene drawing: a class derived from `Sandbox.SceneCustomObject` overrides `RenderSceneObject` (seen on an editor class `TextureRect`; the example is in the editor namespace, so treat the pattern as partially verified) [search snippet, https://sbox.game/dev/api/Editor.TextureEditor.TextureRect].
- Texture binding: most likely through `RenderAttributes.Set("Texture", ...)` passed to `Graphics.Draw`, inferred from a UI wiki example, UNVERIFIED for scene drawing [https://wiki.facepunch.com/sbox/UI].
- Shaders: s&box ships one shading model, `ShadingModelStandard` [WIKI, https://wiki.facepunch.com/sbox/ShadingModel~edit]. Custom shader files (HLSL) are the route for the UV-tile pick; not verified on official docs.
- The research found no built-in billboard or sprite component. Draft: this was wrong. `engines/sbox/True3DCard.cs` uses the built-in `SpriteRenderer` (`Billboard = YOnly`, `Opaque = true`, `AlphaCutoff = 0.5`), found by reading the engine's public source; it has no UV rectangle, so the draft cuts the sheet into one texture per tile at start. Never compiled or run in s&box.

First plan (our design, not an engine feature; the draft in `engines/sbox` took the `SpriteRenderer` route above instead): a `Component` with a `SceneCustomObject` (or a ModelRenderer on a generated quad mesh) that each frame computes the yaw/elevation index from camera to object transform, sets `u0,v0,u1,v1` through RenderAttributes, and draws a 2-triangle quad that is rotated to face the camera. Verify the draw call in a test scene first.

### 1.4 Packaging and sharing
- Publish a single asset: select it in the Asset Browser, inspector "Publish as package", upload wizard, then it appears on sbox.game. [WIKI, https://wiki.facepunch.com/sbox/UploadingAssets~edit]
- Game publish: Project Settings > "Upload to Asset Party"; needs an organisation and ident. [WIKI, same page]
- Addon projects: cannot contain code yet; you publish assets individually. [WIKI, https://wiki.facepunch.com/sbox/Addons/GettingStarted~diff:551434 and the search snippet on https://wiki.facepunch.com/sbox/UploadingAssets~edit]. Addon project doc page: https://sbox.game/dev/doc/getting-started/project-types/addon-project.md (not read in full).
- Code libraries: published like packages and downloaded alongside the game. [WIKI, same UploadingAssets page]
- Size limit for the atlas package: UNVERIFIED.

### 1.5 Pitfalls (s&box)
- Lighting: a quad with a lit standard shader will shade against the scene; for impostors use an unlit or emissive-style path (UNVERIFIED how to pick unlit in s&box; check the shading options in the Material editor).
- Sorting and alpha: translucency sorting for many billboards is UNVERIFIED. Alpha-to-coverage / alpha-test vs blend: UNVERIFIED.
- Shadows: impostor quads do not get the true object's shadow unless the quad casts a shadow; UNVERIFIED for s&box (general practice).
- VRAM: no official budget found. Keep atlases square, power-of-two, BC7 compressed.
- Compile errors: wiki says "Force Compile to Disk" when materials look wrong. [WIKI, https://wiki.facepunch.com/sbox/guide_to_materials~edit]

---

## 2. Garry's Mod (Source 1, Lua)

### 2.1 Texture formats
- Runtime loading from Lua is supported: `Material("path.png", "params")` loads PNG and JPG directly, without a VTF. Paths outside `materials/` work, e.g. `data/MyImage.jpg`. [OFFICIAL wiki, https://wiki.facepunch.com/gmod/Global.Material]
- The file extension must be `.png` or `.jpg`, even if the real format is GIF or TGA. [same]
- Example: `Material( "vgui/wave.png", "noclamp smooth" )`. [same]
- Size: wiki says images are no longer scaled to power-of-two since February 2019, but power-of-two is still good practice. [same]. **Conflict:** the Material_Parameters page says the created texture "will have its size set to the closest power of two size" and `mips` "adjusts the material's dimensions to a power of 2" [https://wiki.facepunch.com/gmod/Material_Parameters]. Treat as UNVERIFIED; test an atlas of 2048 x 2048 and a non-power-of-two size in game.
- Performance: the wiki warns that the Material function is very slow when called in rendering hooks. Cache the material in a variable once. [same]
- Server side: the call can return `__error` on the server; do not load on the server. [same]
- Parameters (keyword string): the wiki says `noclamp`, `smooth`, `nocull`, `alphatest`, `vertexlitgeneric`, `mips` are valid; `alphatest` sets `$alphatest 1` instead of `$vertexalpha`, `nocull` sets `$nocull 1`, default shader is UnlitGeneric, `vertexlitgeneric` switches to VertexLitGeneric, default block has `$vertexcolor 1`. [OFFICIAL wiki, https://wiki.facepunch.com/gmod/Material_Parameters]. `$translucent`, `$alphatestreference` and sprite-shader details are not on the page (UNVERIFIED).
- VTF (compiled Source texture) rules, for reference: dimensions normally power of two, 4096 max listed for power-of-two sizes, 32 MB file size cap for compile. [VALVE wiki, https://developer.valvesoftware.com/wiki/Material_Creation; https://developer.valvesoftware.com/wiki/VTF_(Valve_Texture_Format)]. These are generic Source numbers; GMod-specific limits UNVERIFIED.

### 2.2 Model formats (brief)
- Models are `.mdl` compiled from SMD/DMX with studiomdl. Not needed for impostors. [UNVERIFIED in this run; not fetched].

### 2.3 Camera-facing quad showing a UV tile
- `render.SetMaterial(mat)` sets the material for the next render op. Not for surface.SetMaterial. [OFFICIAL wiki, https://wiki.facepunch.com/gmod/render.SetMaterial]
- `render.DrawQuadEasy(pos, normal, width, height, color, rotation)` draws a quad facing `normal`. It needs a 3D rendering context ("will only work in 3d Rendering Hooks"), and the example uses `PostDrawTranslucentRenderables`. Alpha and depth behaviour are not documented on the page. [OFFICIAL wiki, https://wiki.facepunch.com/gmod/render.DrawQuadEasy]
- The quad itself is a fixed square with no UV control, so it cannot show a sub-rectangle of an atlas. For UV tiles use the mesh library.
- Mesh library: `mesh.Begin(MATERIAL_TRIANGLES, n)`, then per vertex `mesh.Position(v)`, `mesh.TexCoord(0, u, v)`, `mesh.AdvanceVertex()`, then `mesh.End()`. Example in `PostDrawOpaqueRenderables`. Dynamic mesh vertex limit 32768 in the dynamic overload. [OFFICIAL wiki, https://wiki.facepunch.com/gmod/mesh.Begin ; per-vertex calls from the same page]. The Mesh page says dynamic meshes suit frequently changed geometry, and a static `IMesh` is better for performance. Quads: MATERIAL_QUADS exists per the Enums/MATERIAL page (search snippet, https://wiki.facepunch.com/gmod/Enums/MATERIAL); not fully read.
- Recommended for us: an `ENT` (or a hook) that builds one 2-triangle quad with the tile UVs chosen from the eye-to-object angle, drawn with `render.SetMaterial(cachedMat)`. Keep the material cached. Start with a hook: `hook.Add("PostDrawTranslucentRenderables", ...)`. Verify depth and alpha in game (UNVERIFIED).
- ENT:Draw: standard place for entity draw code; not separately verified in this run.
- Draft: `engines/gmod/true3d_cards` is an entity `true3d_card` that draws in `ENT:Draw` with `render.SetMaterial` and a dynamic mesh (`mesh.Begin( MATERIAL_TRIANGLES, 2 )`), material made once with `Material( path, "alphatest nocull" )` (plus `smooth` by a client setting). The sheet goes in `materials/true3d/<name>_sheet.png`, not in `data/`; `python json_to_lua.py <name>_sheet.json [addon folder]` in `engines/gmod` turns the JSON into a Lua table. Never launched in the game.

### 2.4 Packaging and sharing
- Addon folder: `addon.json` at the root plus any of: `backgrounds`, `data_static`, `gamemodes`, `lua`, `maps`, `materials`, `models`, `particles`, `resource/fonts/`, `resource/localization/`, `scenes`, `scripts/vehicles/`, `sound`. [OFFICIAL wiki, https://wiki.facepunch.com/gmod/Workshop_Addon_Creation]
- `addon.json` fields: `title`, `type` (ServerContent, gamemode, map, weapon, vehicle, npc, tool, effects, model, entity), `tags` (up to two), `ignore` (wildcard list). Must be valid UTF-8. [same]
- Restricted: .dll, .exe, .htm, .html, .css, .js; .txt restricted except vehicle scripts. Icon must be a JPG (progressive JPEG and PNG rejected). [same]
- Build the .gma: `gmad.exe create -folder "<addon folder>" -out "<out>.gma"`. Upload needs the .gma and the .jpg with the same name. [same]
- Compression: "Compression Failed" when the addon is too big; no numeric cap found. Wiki suggests 512 or 1024 textures and DXT5 for texture-heavy addons. [same]. Size limit: UNVERIFIED.
- Lua folder layout: https://wiki.facepunch.com/gmod/Lua_Folder_Structure (not read in full).

### 2.5 Pitfalls (GMod)
- Lighting: UnlitGeneric ignores scene lighting (default for `Material(...)`), so the impostor will look flat. VertexLitGeneric needs a model-style setup; choose on purpose. [OFFICIAL wiki, Material_Parameters]
- Sorting: translucent quads sort by draw order inside the translucent pass; with many impostors expect popping. UNVERIFIED how well GMod sorts them.
- Alpha: `alphatest` gives hard edges (on/off), good for cutouts, no soft edges; soft alpha needs blended translucency. [OFFICIAL wiki, Material_Parameters, alpha section]
- Shadows: a quad does not cast a shadow; the real object's shadow must be faked. Standard Source behaviour; UNVERIFIED for this run.
- Speed: `Material()` is slow when called per frame; cache it. [OFFICIAL wiki, Global.Material]
- Server: never call Material() on the server. [OFFICIAL wiki, Global.Material]
- Max texture memory: no official GMod budget found; keep atlases power-of-two and compressed where possible. UNVERIFIED.

---

## 3. Unreal Engine 5 (comparison)

### 3.1 The standard impostor approach
- The built-in Impostor Baker (Epic docs for UE 5.9) bakes far-distance LOD impostors for **static meshes**. Types: Full Sphere Impostor, Upper Hemisphere Impostor, Traditional Billboards. [OFFICIAL, https://dev.epicgames.com/documentation/en-us/unreal-engine/impostor-baker-plugin-in-unreal-engine]
- Grid: `FramesXY` sets subframes per axis (16 = 256 subframes). Traditional Billboards capture a 3x3 grid (nine views). The page describes a square XY frame grid, not an explicit octahedral grid. [same]
- Maps baked (Color Maps to Render): BaseColor, Normal, Emissive, Subsurface, Tangent, CustomLighting, Lit. Channel-packed masks: Specular, Roughness, Metallic, Opacity, Opacity Mask, Depth/Anisotropy, Clear Coat, Clear Coat Roughness. Most impostors need only BaseColor and Normal. [same]
- Blend: the sprite blends the three frames nearest the camera; 8 triangles / 9 vertices per card. [same]
- Settings: Resolution (Epic uses 2048), Capture Using GBuffer, Orthographic, Camera Distance, Scene Capture Resolution (default 512, at least 2x the subframe resolution for supersampling), Parallax Mode (No / Single Sample / Iterative), Use Sprite Vertex Shader. [same]
- Origin: a UE forum post says the original Impostor Baker from Ryan Brucks was moved into UE. [FORUM, https://forums.unrealengine.com/t/imposter-bakers-questions/113289.md ; not checked against the GitHub repo]. The GitHub repo ictusbrucks/ImpostorBaker is described only as "UE4 Plugin for generating Impostors for static meshes" [https://github.com/ictusbrucks/ImpostorBaker].
- Octahedral impostors (Brucks' method, shaderbits.com): the blog article was not retrievable (page returned navigation only). The octahedral layout and per-pixel frame blend are UNVERIFIED in this run. Known community issues: impostors invisible when camera aligns to -Z (forum), foliage materials wrong in UE5 (forum). [FORUM]

### 3.2 Which textures it uses (for our atlas)
- Impostor material reads BaseColor and Normal atlases, plus optional packed masks, from generated Texture2D assets; the Impostor material is saved as a Material Instance Constant. [OFFICIAL, same page]
- For True 3D: our atlas PNG is the BaseColor (with alpha), a normal atlas can be added later, depth is optional (parallax mode). Octahedral vs lat-long vs 16x3 grid: our layout is a yaw x elevation rectangle (16 x 3 by default), so it maps to a custom material with a UV pick, not the built-in square FramesXY grid. UNVERIFIED that the built-in plugin accepts an external atlas.

---

## 4. Summary table

| Engine | Texture format to ship | How the quad is drawn | Effort | Open questions |
|---|---|---|---|---|
| s&box | PNG atlas, imported to VTEX (BC7); runtime PNG load UNVERIFIED | Research plan: Component + SceneCustomObject; Graphics.Draw(Material, RenderAttributes). Draft in `engines/sbox`: built-in SpriteRenderer, one texture per tile | medium | Does Texture.Load take raw PNG? Draw overload for quads; unlit shading option; alpha/sort; addon size limit |
| Garry's Mod | PNG (or JPG) via Material(...); the draft uses `materials/true3d/<name>_sheet.png` with "alphatest nocull"; power-of-two status conflicting | render.SetMaterial + mesh library (custom UVs); the draft draws in ENT:Draw; cache material | small-medium | Power-of-two rule (conflicting wiki); depth write and alpha sort in hook; VRAM budget; addon size cap |
| Unreal 5 | Impostor Baker: BaseColor + Normal (2048), or custom atlas + material | Impostor material (built-in) or custom material with UV pick; Impostor Baker is for static meshes only | small (built-in) / medium (custom atlas) | Does Impostor Baker accept external atlas; octahedral vs 16x3 layout; exact plugin source |

Notes on effort: small = supported path, documented; medium = some API guessing; large = engine-level work.

## 5. Next steps
Drafts now exist for all five engines; none has run. The next step for each is a first run in the engine.
1. s&box: compile `engines/sbox/True3DCard.cs` in a project and work through the UNVERIFIED list of `engines/sbox/README.md` (pivot signs, mirroring, reading the JSON, `Texture.GetBitmap` on a compiled sheet).
2. GMod: copy `engines/gmod/true3d_cards` into `garrysmod/addons/`, convert one sheet with `json_to_lua.py`, spawn it and check alpha, depth and the power-of-two question in game.
3. UE5: test the Impostor Baker on one static mesh as a control; then build the material of `engines/unreal/MATERIAL_FUNCTION.md` and the component.
4. Godot 4, Unity: first import and run of the drafts in section 7.

## 6. UNVERIFIED list
- s&box: runtime PNG via Texture.Load; raw-bytes texture creation; Graphics.Draw quad overload usage; RenderAttributes texture binding in scene; unlit shading; sprite sheet size limit status; addon size cap; s&box shadow behaviour.
- GMod: power-of-two rule (wiki conflict); mips flag; $translucent and $alphatestreference; depth write and sort in PostDrawTranslucentRenderables; shadows; VRAM budget; addon size cap; whether PNG in `data/` is allowed for all content types.
- UE5: octahedral layout and blend details (shaderbits article not retrieved); whether the plugin accepts an external atlas; plugin source/license (Ryan Brucks repo is described as UE4-only).
- Godot 4, Unity (URP), Unreal 5 card drafts and the browser viewer (section 7): none has been compiled or run; only the angle and axis maths is checked.
- s&box and Garry's Mod drafts (`engines/sbox`, `engines/gmod`): never run in the engine or the game; neither folder has a maths check script.
- Every statement in sections 1 to 3 that cites a web page rests on that page as read on the research date; the pages were not read again when this file was last revised.

## 7. Draft cards for Godot 4, Unity (URP) and Unreal 5, and a browser viewer (added 2026-12-13)

Status of everything in this section: **written, not run in its engine.** No file below has been compiled, imported or opened in Godot, Unity, Unreal or a browser. What was checked is the maths only: each of the three engine folders has a small Python script that re-types the draft's angle and axis formulas and compares them with its own copy of `cam()` from `tools/true3d_sheet.py` (lines 26-28). Those scripts need numpy and no engine; run each from its own folder. The viewer has no such script. A pass means the draft picks the right tile and builds the right card axes on paper; it says nothing about whether the engine code compiles, whether the picture comes out mirrored, or how alpha, depth, shadows and sorting behave. All of that is [UNVERIFIED].

All three cards work the same way: one flat card (two triangles) that turns to the camera and shows the tile from the nearest yaw column and the nearest elevation row (the Unity and Unreal drafts can also mix the two nearest yaw columns). They read the `<prefix>_sheet.json` written by `python tools/true3d_sheet.py make <views dir> <out prefix>`. The card's origin is the object's centre (`centre_in_tile`), not its feet. All are unlit. `make` imports `tools/true3d_core.py`, so it needs the tool's own Python environment, not only numpy.

### 7.1 Godot 4 (`engines/godot`)
- Files: `true3d_card.gdshader` (spatial shader; the vertex stage finds the camera's yaw and elevation in the card's own space, picks column and row and stands the quad up; the fragment stage reads the tile), `true3d_card.gd` (script for a `MeshInstance3D`; reads the json once at `_ready()`, loads the colour PNG, makes a 1 x 1 `QuadMesh`, fills the uniforms; nothing runs per frame in script), `check_pick.py`, `README.md`.
- Try it: copy `<prefix>_sheet.png` and `<prefix>_sheet.json` into the project side by side with the two draft files; in the PNG's Import tab turn Mipmaps > Generate off; add a `MeshInstance3D`, attach `true3d_card.gd`, set Sheet Json, run the scene. The figure's front is the node's +Z (as for an imported glTF); `yaw_offset_degrees = 180` gives Godot's own -Z forward.
- Untested in the engine: neither the shader nor the script has been parsed or run by Godot; syntax was checked by reading only. Named trouble spots: the uniform array set from a `PackedFloat32Array`, `varying flat`, reading a `res://` json with `FileAccess` in an exported game, and what the shader's camera values are in a shadow pass. [UNVERIFIED]
- What the check proves: `python check_pick.py` runs the shader's maths (glTF axis change, yaw to column, elevation to row, card right and up vectors) for the 48 default sheet cameras (16 yaw x 3 elevation). Result: `48 cameras checked, wrong: 0`. It proves the maths, not the Godot code.
- Not written: yaw blend, depth sheet (the card is a flat plane in the depth buffer). Alpha is a hard cut at 0.5. At most 8 elevation rows.

### 7.2 Unity, Universal Render Pipeline (`engines/unity`)
- Files: `True3DCard.shader` (URP unlit shader `True3D/Card`; cut-out alpha, one tile of the sheet, optional per-pixel depth from the depth sheet, optional mix of the two nearest yaw tiles), `True3DCard.cs` (MonoBehaviour; reads the json, builds the quad, and before every camera renders picks the tile and turns the quad), `check_math.py`, `README.md`.
- Try it: copy the two PNGs, the json, the shader and the script into `Assets/`. Colour sheet import: sRGB on, Alpha Is Transparency on, Non-Power of 2 = None, Max Size = 4096, Wrap = Clamp. Depth sheet import: sRGB off, single channel, Non-Power of 2 = None, Max Size = 4096, Filter = Point, mip maps off, no compression. Add `True3DCard` to an empty GameObject, drag in the json, the sheets and the shader, press Play. The front is the transform's +Z (`frontIsMinusZ` for -Z).
- Untested in the engine: never compiled, never imported; the Unity and URP versions it works on are not known. Least certain parts: the per-pixel depth path (`SV_Depth`, above all on OpenGL-style platforms), and whether a transform change made in `RenderPipelineManager.beginCameraRendering` always reaches that same camera's culling. No shadow pass, no fog, no `DepthNormals` pass; one material per card, so cards do not batch. [UNVERIFIED]
- What the check proves: `python check_math.py` runs 80 views (16 yaw x 5 elevations, two of them outside the sheet's rows) through the script's formulas: the axis map model `(x, y, z)` to Unity local `(-x, z, -y)`, yaw, elevation, and the card's right and up vectors, compared with the sheet tool's camera. Result: worst error 2.8e-14 (degrees / unit vectors), `PASS`. It also asserts that the axis map is a handedness flip (determinant -1), which is what keeps the picture from being mirrored on paper. It does not touch the shader, the tile UVs or the depth path.

### 7.3 Unreal Engine 5 (`engines/unreal`)
- Files: `True3DCardComponent.h` and `.cpp` (a component that reads the json, builds the quad at the right size, turns it to the camera every frame and sets the tile on the material), `MATERIAL_FUNCTION.md` (the material function `MF_True3D_TileUV` and the card material, node by node, with texture import settings and the optional depth sheet; there is no material asset, it has to be built by hand from this page), `check_mapping.py`, `README.md`.
- Try it: import the two PNGs with the settings in `MATERIAL_FUNCTION.md`; copy the json under `Content/` and add that folder to Project Settings > Packaging > Additional Non-Asset Directories To Copy; add the two source files to the game module (replace `YOURGAME_API`, add `"ProceduralMeshComponent"` and `"Json"` to `<Module>.Build.cs`, enable the Procedural Mesh Component plugin); build the material; add a `True3DCard` component under an actor's root and set `SheetJsonPath`, `BaseMaterial`, `ColourTexture`, `UnitsToCm`.
- Untested in the engine: no build, no editor, no game window, in any Unreal version. Engine names such as `FImageUtils::ImportFileAsTexture2D` and `CreateMeshSection_LinearColor` are written from memory of the UE5 API. Triangle winding is not checked (the material is set Two Sided). The tile is picked for player 0's camera only. [UNVERIFIED]
- What the check proves: `python check_mapping.py` runs the axis map model `(x, y, z)` to Unreal `(-y, -x, z)`, the yaw and elevation formulas, the column and row pick, and the right and up vectors of `MakeFromXZ(direction to camera, up)` for the 48 default views. Result: `checked 48 views; mismatches: 0`. It proves the mapping, not the C++ or the material.
- This is the "custom atlas + material" route of section 3.2, not the built-in Impostor Baker.

### 7.4 Browser viewer (`viewer`)
- Files: `viewer.html` (one file, plain 2D canvas, no dependencies, nothing is uploaded), `README.md`.
- Try it: open `viewer.html` in a browser (no server needed), pick or drop `<prefix>_sheet.png` and `<prefix>_sheet.json`. Drag left / right to turn, up / down for elevation, arrow keys for one column or row, wheel to zoom; switches for nearest or linear sampling, the two-tile yaw blend and a cross at `centre_in_tile`.
- Untested: nobody has opened it in a browser with a real sheet. There is no check script in this folder. The only machine check is syntax: the page's one script block passes `node --check`. The layout rules (tile at `(c * tile[0], r * tile[1])`, no flips, column = `round(yaw / step) mod columns`, nearest row) were compared with `tools/true3d_sheet.py` by reading. [UNVERIFIED in a browser]
- Limits: colour sheet only (a depth sheet dropped with it is skipped); the blend mixes alpha-weighted colour, so outline pixels can differ slightly from `preview --blend`.

### 7.5 Checks at a glance

| Draft | Check | Views | Result | Run in the engine |
|---|---|---|---|---|
| Godot 4 | `engines/godot/check_pick.py` | 48 | 0 wrong | no |
| Unity (URP) | `engines/unity/check_math.py` | 80 | worst error 2.8e-14, PASS | no |
| Unreal 5 | `engines/unreal/check_mapping.py` | 48 | 0 mismatches | no |
| Browser viewer | `node --check` on the script block (syntax only) | - | no syntax error | no (not opened in a browser) |

The three Python checks each carry their own copy of `cam()` from `tools/true3d_sheet.py`; they do not import the tool, so if `cam()` changes there the copies must be updated by hand. On 2026-12-13 the three copies were the same, character for character, as lines 26-28 of the tool.

First thing to look at on a first run in any of the three engines: that the figure is not mirrored, and that walking round it to its left moves to the next column.

## Sources
- https://sbox.game/api/Sandbox.Texture
- https://sbox.game/api/graphics/Sandbox.Texture/Load
- https://sbox.game/api/Sandbox.Graphics/Draw.md
- https://sbox.game/dev/api/Editor.TextureEditor.TextureRect
- https://wiki.facepunch.com/sbox/UploadingAssets~edit
- https://wiki.facepunch.com/sbox/using_custom_sprites~edit
- https://wiki.facepunch.com/sbox/Shaders/TextureFormats~diff:551259
- https://wiki.facepunch.com/sbox/ShadingModel~edit
- https://wiki.facepunch.com/sbox/guide_to_materials~edit
- https://bobico-shader-docs.vercel.app/docs/general-info/textures-n-formats (THIRD PARTY)
- https://developer.valvesoftware.com/wiki/VTEX_C
- https://wiki.facepunch.com/gmod/Global.Material
- https://wiki.facepunch.com/gmod/Material_Parameters
- https://wiki.facepunch.com/gmod/render.SetMaterial
- https://wiki.facepunch.com/gmod/render.DrawQuadEasy
- https://wiki.facepunch.com/gmod/mesh.Begin
- https://wiki.facepunch.com/gmod/Enums/MATERIAL
- https://wiki.facepunch.com/gmod/Workshop_Addon_Creation
- https://developer.valvesoftware.com/wiki/Material_Creation
- https://developer.valvesoftware.com/wiki/VTF_(Valve_Texture_Format)
- https://dev.epicgames.com/documentation/en-us/unreal-engine/impostor-baker-plugin-in-unreal-engine
- https://github.com/ictusbrucks/ImpostorBaker
- https://forums.unrealengine.com/t/imposter-bakers-questions/113289.md (FORUM)
- https://www.shaderbits.com/blog/octahedral-impostors (not retrieved)
