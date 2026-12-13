-- True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
-- true3d_card: shared part. UNTESTED in the game.
-- Entity fields (wiki: Structures/ENT). Folder layout init.lua / cl_init.lua / shared.lua (wiki: Scripted_Entities).

AddCSLuaFile()

ENT.Type = "anim"
ENT.Base = "base_anim"
ENT.PrintName = "True 3D Card"
ENT.Author = "True 3D"
ENT.Category = "True 3D"
ENT.Spawnable = true          -- listed in the spawn menu's Entities tab
ENT.AdminOnly = false
ENT.Editable = true           -- right-click > Edit Properties (wiki: Editable_Entities)

-- Opaque pass, so ENTITY:Draw is called (wiki: Enums/RENDERGROUP). The cut-out comes from $alphatest.
ENT.RenderGroup = RENDERGROUP_OPAQUE

-- A small stock cube: something to aim at, grab and see while the card has no sheet.
ENT.PlaceholderModel = "models/hunter/blocks/cube025x025x025.mdl"

-- Entity:NetworkVar( type, slot, name, extended ) inside ENTITY:SetupDataTables (wiki: Entity:NetworkVar).
-- KeyName + Edit make a variable editable in game (wiki: Editable_Entities).
function ENT:SetupDataTables()
	self:NetworkVar( "String", 0, "SheetName", { KeyName = "sheetname", Edit = { type = "Generic", order = 1, title = "Sheet name", waitforenter = true } } )
	self:NetworkVar( "Float", 0, "CardHeight", { KeyName = "cardheight", Edit = { type = "Float", order = 2, title = "Height (units)", min = 1, max = 1024 } } )
	self:NetworkVar( "Float", 1, "VerticalOffset", { KeyName = "verticaloffset", Edit = { type = "Float", order = 3, title = "Vertical offset (units)", min = -512, max = 512 } } )

	if SERVER then
		self:SetCardHeight( 72 )
		self:SetVerticalOffset( 0 )
	end
end
