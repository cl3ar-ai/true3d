# True 3D impostor sheets: engine notes (s&box, Garry's Mod, Unreal 5)

Scope: how to show a True 3D object as an impostor sheet (one RGBA atlas of N yaw x 3 elevation tiles, optional depth atlas, JSON grid layout; camera-facing quad picks the tile matching the view angle).
Confidence tags: [OFFICIAL] = engine/vendor doc page; [WIKI] = community-run wiki on an official host; [THIRD] = third-party site; [UNVERIFIED] = could not confirm, do not rely on it.
Research date: 2026-12-11. Official s&box doc pages (sbox.game/dev/doc/...) returned 404 to our fetcher; s&box claims below come from sbox.game/api pages and the Facepunch wiki.

---

## 1. s&box (Facepunch, Source 2, C#)

### 1.1 Texture formats
- Imported textures compile to Source 2 VTEX: the source `.vtex` describes the compile, the compiled file is `.vtex_c`; tools compile automatically for most uses. [WIKI-ish Valve, https://developer.valvesoftware.com/wiki/VTEX_C]
- Import formats listed for s&box: PNG, JPG, TGA, PSD, TIF, PFM, MKS, EXR. [THIRD, https://bobico-shader-docs.vercel.app/docs/general-info/textures-n-formats]. Same site says power-of-two sizes are recommended; it does not cite an official source. [THIRD, unverified against official]
- Sprite sheets for the particle editor: PNG/TGA/PSD/MKS; older wiki revision says sprite sheets over 2 MB may fail to compile, newer revision says single-image VTEX has no such limit; status unclear. [WIKI, https://wiki.facepunch.com/sbox/using_custom_sprites~edit]
- Runtime PNG loading from code: the API has `Texture.Load(filesystem, path)`, `LoadFromFileSystem`, `LoadAsync`, `LoadFromFileSystemAsync`, and creation calls `Create`, `CreateCustom`, `CreateRenderTarget` [OFFICIAL API index, https://sbox.game/api/Sandbox.Texture]. The `Load` example in the API docs uses a `.vtex` path [OFFICIAL, https://sbox.game/api/graphics/Sandbox.Texture/Load]. **UNVERIFIED: whether `Load` accepts a raw `.png` path at runtime without a compiled `.vtex`.** Also UNVERIFIED: whether `Texture.CreateCustom`/`Create` can take raw RGBA bytes (test it).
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
- Not found: a built-in billboard component or sprite component for 3D impostors. UNVERIFIED that none exists.

Recommended approach (our design, not an engine feature): a `Component` with a `SceneCustomObject` (or a ModelRenderer on a generated quad mesh) that each frame computes the yaw/elevation index from camera to object transform, sets `u0,v0,u1,v1` through RenderAttributes, and draws a 2-triangle quad that is rotated to face the camera. Verify the draw call in a test scene first.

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
- Performance: the wiki says the Material function is "very expensive when used in rendering hooks". Cache the material in a variable once. [same]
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
- Cost: `Material()` is expensive per frame; cache it. [OFFICIAL wiki, Global.Material]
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
- For True 3D: our atlas PNG is the BaseColor (with alpha), a normal atlas can be added later, depth is optional (parallax mode). Octahedral vs lat-long vs 16x3 grid: our layout is a 16 yaw x 3 elevation rectangle, so it maps to a custom material with a UV pick, not the built-in square FramesXY grid. UNVERIFIED that the built-in plugin accepts an external atlas.

---

## 4. Summary table

| Engine | Texture format to ship | How the quad is drawn | Effort | Open questions |
|---|---|---|---|---|
| s&box | PNG atlas, imported to VTEX (BC7); runtime PNG load UNVERIFIED | Component + SceneCustomObject; Graphics.Draw(Material, RenderAttributes); UV set per frame | medium | Does Texture.Load take raw PNG? Draw overload for quads; unlit shading option; alpha/sort; addon size limit |
| Garry's Mod | PNG (or JPG) via Material("data/...png", "noclamp smooth"); power-of-two status conflicting | render.SetMaterial + mesh library (custom UVs) in PostDrawTranslucentRenderables; cache material | small-medium | Power-of-two rule (conflicting wiki); depth write and alpha sort in hook; VRAM budget; addon size cap |
| Unreal 5 | Impostor Baker: BaseColor + Normal (2048), or custom atlas + material | Impostor material (built-in) or custom material with UV pick; Impostor Baker is for static meshes only | small (built-in) / medium (custom atlas) | Does Impostor Baker accept external atlas; octahedral vs 16x3 layout; exact plugin source |

Notes on effort: small = supported path, documented; medium = some API guessing; large = engine-level work.

## 5. Next steps
1. s&box: write a 20-line test component that draws one quad with a PNG atlas (try Texture.Load with a .png path first; fall back to importing a VTEX).
2. GMod: a Lua test addon with one ENT that loads `Material("data/true3d/test_atlas.png", "noclamp smooth")` once and draws a mesh quad with UVs from a 16x3 grid. Check alpha and depth in game.
3. UE5: test the Impostor Baker on one static mesh as a control; then a custom material with a UV pick from the same atlas.

## 6. UNVERIFIED list
- s&box: runtime PNG via Texture.Load; raw-bytes texture creation; Graphics.Draw quad overload usage; RenderAttributes texture binding in scene; unlit shading; sprite sheet size limit status; addon size cap; s&box shadow behaviour.
- GMod: power-of-two rule (wiki conflict); mips flag; $translucent and $alphatestreference; depth write and sort in PostDrawTranslucentRenderables; shadows; VRAM budget; addon size cap; whether PNG in `data/` is allowed for all content types.
- UE5: octahedral layout and blend details (shaderbits article not retrieved); whether the plugin accepts an external atlas; plugin source/license (Ryan Brucks repo is described as UE4-only).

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
