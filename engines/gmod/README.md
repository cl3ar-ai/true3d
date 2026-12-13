# True 3D cards for Garry's Mod

**UNTESTED in the game.** Nobody has launched Garry's Mod with this. Only checked: the Lua parses, the converter runs.

## What it does
The entity `true3d_card` draws a True 3D sheet as one upright flat card that turns about its own up axis to face you.
Each frame it works out where the camera is in the card's own frame (Forward = the object's front, Left = its left),
picks column = round(yaw / yaw_step) mod columns and the row with the nearest elevation, and draws that tile.
The point `centre_in_tile` sits on the entity's position (plus an optional vertical offset). The depth sheet is not used.

## Where the files go
Copy `true3d_cards` into `garrysmod/addons/`. For a sheet called `knight` (names: lower case, letters, digits, `_`, `-`):
- `true3d_cards/materials/true3d/knight_sheet.png`: the colour sheet.
- `true3d_cards/lua/true3d_sheets/knight.lua`: the layout, made by `python json_to_lua.py <path>/knight_sheet.json`
  (it also copies the PNG lying beside the JSON). Lua files are sent to players by the server, so this works online too.
- Fallback without the converter: `true3d_cards/data_static/true3d/knight_sheet.json` (the exporter's file as it is).

## How to spawn one
- Console: `true3d_spawn knight 72` puts a 72-unit-tall card where you aim, feet on the ground, front toward you.
- Spawn menu, Entities tab, "True 3D": a small cube with no sheet. Aim at it and type `true3d_set knight [height] [offset]`,
  or right-click it, Edit Properties.
- Commands run on the server (admins, or anyone sandbox lets spawn entities). Client: `true3d_smooth 0` = hard pixels; `true3d_uv_realsize 1` if tiles look shifted.

## Alpha
`Material( path, "alphatest nocull smooth" )`: the wiki's `alphatest` keyword sets `$alphatest 1`, so alpha is on or off.
The card is drawn in the opaque pass (`ENT.RenderGroup = RENDERGROUP_OPAQUE`, `ENTITY:Draw`), so edges are hard cut-outs.

## Confirmed on the official wiki (https://wiki.facepunch.com/gmod/ + page name)
- PNG loaded at run time, path relative to `materials/`, cache it, error material possible: `Global.Material`
- Keywords `alphatest`, `nocull`, `smooth`, `mips`; UnlitGeneric default; `$vertexcolor`, `$realwidth`: `Material_Parameters`
- Dynamic mesh, 2 triangles: `mesh.Begin`, `Enums/MATERIAL`, `mesh.Position`, `mesh.TexCoord`, `mesh.Color`, `mesh.AdvanceVertex`
- Entity set-up: `Structures/ENT`, `Scripted_Entities`, `Entity:NetworkVar`, `Editable_Entities`, `ENTITY:SpawnFunction`
- Drawing: `ENTITY:Draw`, `Enums/RENDERGROUP`, `Entity:SetRenderBounds`, `Global.EyePos`, `Entity:DrawShadow`
- Files: `File_Search_Paths` (data_static is read through "GAME"), `file.Read`, `file.Find`, `util.JSONToTable`,
  `Global.include`, `Global.AddCSLuaFile`, `Lua_Folder_Structure`, `Workshop_Addon_Creation` (folders an addon may hold)
- Commands: `concommand.Add`, `Player:GetEyeTrace`, `SANDBOX:PlayerSpawnSENT`

## NOT verified
1. Sheet size. A 16 x 3 sheet (for example 4032 x 1392; `true3d_sheet.py` keeps it within 4096 px a side) is not a power of two. The wiki
   contradicts itself on padding to a power of two, and gives no size limit. If tiles look wrong, try `true3d_uv_realsize 1`
   or export smaller tiles (`--tile 256`).
2. That `$alphatest` writes depth and sorts correctly in the opaque pass (standard Source behaviour, not on the wiki).
3. That `ENTITY:Draw` is called for an entity whose model is never drawn; that the cube model
   `models/hunter/blocks/cube025x025x025.mdl` exists in every install.
4. `IMaterial:IsError`: the wiki's wording is contradictory; the code takes true to mean "failed to load".
5. Vertex colour range 0-255 in `mesh.Color` (the page gives no range); pages `mesh.End`, `render.SetMaterial`,
   `file.Exists`, `Entity:GetForward/GetRight/GetUp`, `IMaterial:Width/GetInt`, `undo`, `Player:IsAdmin`,
   `CreateClientConVar`, `PhysObj:EnableMotion` were not opened this time (used from memory).
6. A String network variable with Edit type "Generic" (the wiki shows only Float and Vector examples).
7. `file.Find` / `file.Exists` with "LUA" on a client seeing files the server sent; the data_static fallback online
   (the wiki does not say the server sends those files; players would need the addon themselves).
8. Whether `.json` in `data_static` and `.png` in `materials` pass the workshop packer: the wiki points to gmad's
   white list (github.com/Facepunch/gmad, AddonWhiteList.h), read only in summary. The addon.json tag "build" is from memory.
9. Left/right: that the picture is not mirrored, and that yaw turns the right way, needs one look in game.

## Known limits
- No lighting from the map: the card is unlit (UnlitGeneric), same brightness in the dark as in the sun.
- No shadow, no real depth (things cut through it as through a flat board). Hard edges only: soft edges would need the translucent pass, which sorts badly with other see-through things.
- One picture per angle: the view steps every 22.5 degrees and between the three elevations; nothing is blended. Seen from straight above, the upright card goes thin.
