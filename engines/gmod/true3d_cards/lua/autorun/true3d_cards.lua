-- True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
-- True 3D cards: shared setup. UNTESTED in the game.
-- Holds the one global table `True3D`: the sheet layouts (both realms) and the spawn commands (server).
-- lua/autorun files run on client and server and are sent to clients by themselves
-- (wiki: Lua_Folder_Structure, Global.AddCSLuaFile).

True3D = True3D or {}
True3D.Sheets = True3D.Sheets or {}       -- [name] = layout table, or false when it could not be loaded
True3D.SheetFolder = "true3d_sheets"      -- lua/true3d_sheets/<name>.lua (made by json_to_lua.py)
True3D.MaterialFolder = "true3d"          -- materials/true3d/<name>_sheet.png
True3D.JsonFolder = "data_static/true3d"  -- data_static/true3d/<name>_sheet.json (fallback)

local warned = {}

-- One console line per message, never per frame.
function True3D.WarnOnce( key, text )
	if warned[ key ] then return end
	warned[ key ] = true
	print( "[True3D] " .. text )
end

-- Sheet names become file paths, so only letters, digits, _ and - are accepted.
function True3D.IsValidName( name )
	return isstring( name ) and name ~= "" and #name <= 64 and string.find( name, "^[%w_%-]+$" ) ~= nil
end

-- Checks a decoded layout and fills in what the drawing code needs. Returns nil when it is unusable.
local function normaliseLayout( raw )
	if not istable( raw ) then return nil end

	local columns, rows = tonumber( raw.columns ), tonumber( raw.rows )
	if not columns or not rows or columns < 1 or rows < 1 then return nil end

	local layout = { columns = math.floor( columns ), rows = math.floor( rows ) }
	layout.yawStep = tonumber( raw.yaw_step_degrees ) or ( 360 / layout.columns )
	if layout.yawStep <= 0 then return nil end

	layout.elevations = {}
	if istable( raw.elevation_degrees ) then
		for i = 1, layout.rows do
			layout.elevations[ i ] = tonumber( raw.elevation_degrees[ i ] )
		end
	end
	if #layout.elevations ~= layout.rows then return nil end

	-- Width over height of one tile: the card's size in model units, else the tile's pixels.
	local size = istable( raw.card_size_units ) and raw.card_size_units or raw.tile
	local w, h = istable( size ) and tonumber( size[ 1 ] ), istable( size ) and tonumber( size[ 2 ] )
	if not w or not h or w <= 0 or h <= 0 then return nil end
	layout.aspect = w / h

	local centre = istable( raw.centre_in_tile ) and raw.centre_in_tile or {}
	layout.centreX = tonumber( centre[ 1 ] ) or 0.5   -- fraction from the tile's left
	layout.centreY = tonumber( centre[ 2 ] ) or 0.5   -- fraction from the tile's TOP

	return layout
end

-- Called by the generated files in lua/true3d_sheets/.
function True3D.RegisterSheet( name, raw )
	local layout = normaliseLayout( raw )
	if not layout then
		True3D.WarnOnce( "bad:" .. tostring( name ), "sheet '" .. tostring( name ) .. "': the layout is not usable (columns, rows, elevation_degrees, card_size_units)." )
		True3D.Sheets[ name ] = false
		return
	end
	True3D.Sheets[ name ] = layout
end

-- The layout of a sheet, or nil. Looked up once per name, then cached (also when missing).
function True3D.GetSheet( name )
	local cached = True3D.Sheets[ name ]
	if cached ~= nil then return cached or nil end

	if not True3D.IsValidName( name ) then
		True3D.Sheets[ name ] = false
		True3D.WarnOnce( "name:" .. tostring( name ), "sheet name '" .. tostring( name ) .. "' is not valid (letters, digits, _ and - only)." )
		return nil
	end

	-- 1. The generated Lua table file. file.Exists with the "LUA" path (wiki: file.Exists, File_Search_Paths),
	--    then include, path relative to lua/ (wiki: Global.include). include errors on a missing file, hence the check.
	local luaPath = True3D.SheetFolder .. "/" .. name .. ".lua"
	if file.Exists( luaPath, "LUA" ) then
		include( luaPath )
		if True3D.Sheets[ name ] ~= nil then return True3D.Sheets[ name ] or nil end
	end

	-- 2. Fallback: the exporter's own JSON in data_static. The "DATA" path does not cover data_static,
	--    "GAME" does (wiki: File_Search_Paths). file.Read returns nil when not found (wiki: file.Read).
	local text = file.Read( True3D.JsonFolder .. "/" .. name .. "_sheet.json", "GAME" )
	if text then
		-- util.JSONToTable returns nil on failure (wiki: util.JSONToTable).
		True3D.RegisterSheet( name, util.JSONToTable( text ) )
		return True3D.Sheets[ name ] or nil
	end

	True3D.Sheets[ name ] = false
	True3D.WarnOnce( "missing:" .. name, "sheet '" .. name .. "': no lua/" .. luaPath .. " and no " .. True3D.JsonFolder .. "/" .. name .. "_sheet.json; drawing nothing." )
	return nil
end

-- Load every generated sheet file now. On the server each one is also marked for sending to clients.
-- file.Find( wildcard, "LUA" ) (wiki: file.Find); AddCSLuaFile does nothing on the client (wiki: Global.AddCSLuaFile).
local found = file.Find( True3D.SheetFolder .. "/*.lua", "LUA" ) or {}
for _, fileName in ipairs( found ) do
	local path = True3D.SheetFolder .. "/" .. fileName
	AddCSLuaFile( path )
	include( path )
end

if not SERVER then return end

-- ---------------------------------------------------------------------------------------------
-- Server: console commands.  true3d_spawn <sheet> [height]   true3d_set <sheet> [height] [offset]
-- ---------------------------------------------------------------------------------------------

local CLASS = "true3d_card"
local DEFAULT_HEIGHT = 72

-- Admins always; other players only when the gamemode's sandbox rule says yes.
-- Clients can run server commands, so the check is in the callback (wiki: concommand.Add).
local function mayUse( ply )
	if not IsValid( ply ) then return false end          -- dedicated server console: nobody is aiming
	if ply:IsAdmin() then return true end
	-- Sandbox hook: true allows the spawn, false blocks it (wiki: SANDBOX:PlayerSpawnSENT).
	return hook.Run( "PlayerSpawnSENT", ply, CLASS ) == true
end

local function readHeight( text )
	local height = tonumber( text ) or DEFAULT_HEIGHT
	return math.Clamp( height, 1, 4096 )
end

-- Creates a card whose picture stands with its bottom edge on `groundPos`, front toward the player.
function True3D.SpawnCard( ply, groundPos, sheetName, height )
	local ent = ents.Create( CLASS )
	if not IsValid( ent ) then return nil end

	-- The entity sits at the object's centre; the tile's bottom edge is (1 - centreY) of the height below it.
	local layout = True3D.IsValidName( sheetName ) and True3D.GetSheet( sheetName ) or nil
	local centreY = layout and layout.centreY or 0.5

	local yaw = ( ply:GetPos() - groundPos ):Angle().y
	ent:SetPos( groundPos + Vector( 0, 0, ( 1 - centreY ) * height ) )
	ent:SetAngles( Angle( 0, yaw, 0 ) )
	ent:Spawn()
	ent:Activate()
	ent:SetSheetName( sheetName )
	ent:SetCardHeight( height )
	return ent
end

-- concommand.Add( name, callback( ply, cmd, args, argStr ), autoComplete, helpText ) (wiki: concommand.Add)
concommand.Add( "true3d_spawn", function( ply, _, args )
	if not mayUse( ply ) then return end

	local sheetName = args[ 1 ] or ""
	if not True3D.IsValidName( sheetName ) then
		ply:PrintMessage( HUD_PRINTCONSOLE, "[True3D] usage: true3d_spawn <sheet name> [height in units]" )
		return
	end

	-- Player:GetEyeTrace returns a TraceResult (wiki: Player:GetEyeTrace).
	local tr = ply:GetEyeTrace()
	if not tr.Hit then return end

	local ent = True3D.SpawnCard( ply, tr.HitPos, sheetName, readHeight( args[ 2 ] ) )
	if not IsValid( ent ) then return end

	-- Sandbox undo (Z key). Guarded: the undo library belongs to sandbox-based gamemodes.
	if undo then
		undo.Create( "True 3D card" )
		undo.AddEntity( ent )
		undo.SetPlayer( ply )
		undo.Finish()
	end
end, nil, "true3d_spawn <sheet name> [height]: put a True 3D card where you aim." )

concommand.Add( "true3d_set", function( ply, _, args )
	if not mayUse( ply ) then return end

	local ent = ply:GetEyeTrace().Entity
	if not IsValid( ent ) or ent:GetClass() ~= CLASS then
		ply:PrintMessage( HUD_PRINTCONSOLE, "[True3D] aim at a True 3D card first (its small cube, if it has no sheet yet)." )
		return
	end

	local sheetName = args[ 1 ] or ""
	if not True3D.IsValidName( sheetName ) then
		ply:PrintMessage( HUD_PRINTCONSOLE, "[True3D] usage: true3d_set <sheet name> [height] [vertical offset]" )
		return
	end

	ent:SetSheetName( sheetName )
	if args[ 2 ] then ent:SetCardHeight( readHeight( args[ 2 ] ) ) end
	if args[ 3 ] then ent:SetVerticalOffset( math.Clamp( tonumber( args[ 3 ] ) or 0, -4096, 4096 ) ) end
end, nil, "true3d_set <sheet name> [height] [vertical offset]: change the True 3D card you aim at." )
