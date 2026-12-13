-- True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
-- true3d_card: server part. UNTESTED in the game.
-- Send the client files, run the shared file (wiki: Scripted_Entities).

AddCSLuaFile( "shared.lua" )
AddCSLuaFile( "cl_init.lua" )
include( "shared.lua" )

function ENT:Initialize()
	self:SetModel( self.PlaceholderModel )
	-- Physics set-up as in the wiki's basic anim entity (wiki: Scripted_Entities).
	self:PhysicsInit( SOLID_VPHYSICS )
	self:SetMoveType( MOVETYPE_VPHYSICS )
	self:SetSolid( SOLID_VPHYSICS )
	-- No shadow from the placeholder cube (wiki: Entity:DrawShadow).
	self:DrawShadow( false )

	-- Frozen, so the card stays upright where it was put; the physgun can still move it.
	local phys = self:GetPhysicsObject()
	if IsValid( phys ) then
		phys:EnableMotion( false )
	end
end

-- Spawn menu. `self` is the entity's table here, not an entity (wiki: ENTITY:SpawnFunction).
-- The card comes with no sheet (a small cube); name it with `true3d_set <sheet>` or Edit Properties.
function ENT:SpawnFunction( ply, tr, className )
	if not tr.Hit then return end

	local ent = ents.Create( className )
	if not IsValid( ent ) then return end

	ent:SetPos( tr.HitPos + tr.HitNormal * 36 )
	ent:SetAngles( Angle( 0, ( ply:GetPos() - tr.HitPos ):Angle().y, 0 ) )
	ent:Spawn()
	ent:Activate()
	return ent
end
