-- True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
-- true3d_card: client part (the drawing). UNTESTED in the game.
-- One camera-facing quad per card, showing the atlas tile photographed from the nearest angle.

include( "shared.lua" )

-- Client settings, read when a sheet's picture is first loaded (not per frame).
local cvSmooth = CreateClientConVar( "true3d_smooth", "1", true, false, "1 = filtered picture, 0 = point sampled (hard pixels). Applies to sheets loaded afterwards." )
local cvRealSize = CreateClientConVar( "true3d_uv_realsize", "0", true, false, "1 = scale UVs by $realwidth / texture width, in case the engine pads the PNG to a power of two. Applies to sheets loaded afterwards." )

local materials = {}   -- [sheet name] = { mat = IMaterial, uScale = n, vScale = n, texelU = n, texelV = n }, or false

-- The sheet's picture, loaded ONCE per name. Material() is very expensive in render hooks, so it is cached
-- (wiki: Global.Material). Path is relative to materials/; the keywords are from wiki: Material_Parameters:
--   alphatest = $alphatest 1 (alpha is on or off: the cut-out edge), nocull = both faces drawn,
--   smooth = no point sampling. No "mips": smaller mip levels would mix neighbouring tiles.
local function getMaterial( name )
	local entry = materials[ name ]
	if entry ~= nil then return entry or nil end

	local path = True3D.MaterialFolder .. "/" .. name .. "_sheet.png"
	local params = "alphatest nocull" .. ( cvSmooth:GetBool() and " smooth" or "" )
	local mat = Material( path, params )

	-- IMaterial:IsError = the material is the error material (wiki: IMaterial:IsError).
	if not mat or mat:IsError() then
		materials[ name ] = false
		True3D.WarnOnce( "png:" .. name, "sheet '" .. name .. "': materials/" .. path .. " did not load; drawing nothing." )
		return nil
	end

	entry = { mat = mat, uScale = 1, vScale = 1 }
	local texW, texH = mat:Width(), mat:Height()

	-- $realwidth / $realheight = the PNG file's own size (wiki: Material_Parameters, default block).
	if cvRealSize:GetBool() then
		local realW, realH = mat:GetInt( "$realwidth" ), mat:GetInt( "$realheight" )
		if realW and realW > 0 and texW > realW then entry.uScale = realW / texW end
		if realH and realH > 0 and texH > realH then entry.vScale = realH / texH end
	end

	-- Half a texel, to keep the filter from reading the neighbouring tile at the tile's edge.
	entry.texelU = texW > 0 and ( 0.5 / texW ) or 0
	entry.texelV = texH > 0 and ( 0.5 / texH ) or 0

	materials[ name ] = entry
	return entry
end

-- Row whose elevation is nearest (0-based).
local function nearestRow( elevations, elevation )
	local best, bestDiff = 1, math.huge
	for i = 1, #elevations do
		local diff = math.abs( elevations[ i ] - elevation )
		if diff < bestDiff then best, bestDiff = i, diff end
	end
	return best - 1
end

local function vertex( pos, u, v )
	mesh.Position( pos )               -- wiki: mesh.Position
	mesh.TexCoord( 0, u, v )           -- wiki: mesh.TexCoord (set 0)
	mesh.Color( 255, 255, 255, 255 )   -- wiki: mesh.Color; the generated material has $vertexcolor 1
	mesh.AdvanceVertex()               -- wiki: mesh.AdvanceVertex
end

local function drawCard( ent, layout, entry )
	local height = ent:GetCardHeight()
	if height <= 0 then return end
	local width = height * layout.aspect

	local up = ent:GetUp()
	local centre = ent:GetPos() + up * ent:GetVerticalOffset()

	-- Camera position in the object's own frame: x toward its front, y toward its LEFT, z up.
	-- EyePos is reliable inside rendering hooks (wiki: Global.EyePos).
	local toEye = EyePos() - centre
	local x = toEye:Dot( ent:GetForward() )
	local y = -toEye:Dot( ent:GetRight() )
	local z = toEye:Dot( up )

	local flat = math.sqrt( x * x + y * y )
	if flat < 0.001 then return end   -- camera exactly above or below: an upright card has no direction to turn to

	local yaw = math.deg( math.atan2( y, x ) )         -- 0 = seen from the front, + = round to the object's left
	local elevation = math.deg( math.atan2( z, flat ) ) -- + = camera above the object's horizon

	local column = math.floor( yaw / layout.yawStep + 0.5 ) % layout.columns
	local row = nearestRow( layout.elevations, elevation )

	-- The tile's UV rectangle (v = 0 at the top of the picture).
	local u0 = ( column / layout.columns ) * entry.uScale + entry.texelU
	local u1 = ( ( column + 1 ) / layout.columns ) * entry.uScale - entry.texelU
	local v0 = ( row / layout.rows ) * entry.vScale + entry.texelV
	local v1 = ( ( row + 1 ) / layout.rows ) * entry.vScale - entry.texelV

	-- Upright card turned about the object's up axis: `right` is the camera's right, kept level.
	local toEyeFlat = toEye - up * z
	toEyeFlat:Normalize()
	local right = ( -toEyeFlat ):Cross( up )

	-- centre_in_tile lands on `centre`.
	local left = right * ( -layout.centreX * width )
	local rightEdge = right * ( ( 1 - layout.centreX ) * width )
	local top = up * ( layout.centreY * height )
	local bottom = up * ( -( 1 - layout.centreY ) * height )

	local topLeft, topRight = centre + left + top, centre + rightEdge + top
	local bottomLeft, bottomRight = centre + left + bottom, centre + rightEdge + bottom

	render.SetMaterial( entry.mat )        -- wiki: render.SetMaterial
	mesh.Begin( MATERIAL_TRIANGLES, 2 )    -- dynamic mesh, 2 triangles = 6 vertices (wiki: mesh.Begin, Enums/MATERIAL)
	vertex( topLeft, u0, v0 )
	vertex( topRight, u1, v0 )
	vertex( bottomRight, u1, v1 )
	vertex( topLeft, u0, v0 )
	vertex( bottomRight, u1, v1 )
	vertex( bottomLeft, u0, v1 )
	mesh.End()                             -- wiki: mesh.End
end

function ENT:Initialize()
	self:DrawShadow( false )   -- wiki: Entity:DrawShadow
end

-- Draw is skipped when the render bounds are out of view, so the bounds must cover the whole card
-- (wiki: ENTITY:Draw). Entity:SetRenderBounds takes corners relative to the entity (wiki: Entity:SetRenderBounds).
-- Checked in Think and only changed when a value changed.
function ENT:Think()
	local name, height, offset = self:GetSheetName(), self:GetCardHeight(), self:GetVerticalOffset()
	if name == self.T3DName and height == self.T3DHeight and offset == self.T3DOffset then return end
	self.T3DName, self.T3DHeight, self.T3DOffset = name, height, offset

	local layout = name ~= "" and True3D.GetSheet( name ) or nil
	local reach = math.max( height, height * ( layout and layout.aspect or 1 ), 16 ) + math.abs( offset )
	self:SetRenderBounds( Vector( -reach, -reach, -reach ), Vector( reach, reach, reach ) )
end

-- Opaque pass (ENT.RenderGroup = RENDERGROUP_OPAQUE): wiki: ENTITY:Draw, Enums/RENDERGROUP.
function ENT:Draw( flags )
	local name = self:GetSheetName()
	if name == "" then
		self:DrawModel( flags )   -- no sheet yet: show the small cube so the card can be found
		return
	end

	local layout = True3D.GetSheet( name )   -- cached; prints one line once when missing
	if not layout then return end
	local entry = getMaterial( name )        -- cached; prints one line once when missing
	if not entry then return end

	drawCard( self, layout, entry )
end
