# True 3D  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
# true3d_card.gd: shows a True 3D every-side sheet (tools/true3d_sheet.py make) as one camera-facing card. Godot 4.x.
# DRAFT, UNTESTED: written from the sheet tool's code and never run in Godot.
#
# Put this script on a MeshInstance3D, set sheet_json to "<prefix>_sheet.json" (the colour PNG must lie beside it), run.
# The script works once, at _ready(): it reads the json, builds a 1 x 1 quad and fills the shader's uniforms.
# The tile is chosen every frame by true3d_card.gdshader from the camera's yaw and elevation, not by this script.
class_name True3DCard
extends MeshInstance3D

## Path of <prefix>_sheet.json, for example "res://sheets/knight_sheet.json".
@export_file("*.json") var sheet_json: String = ""
## Added to the view yaw. 0 = the figure's front is the node's +Z (what a glTF import gives). 180 = front is -Z.
@export var yaw_offset_degrees: float = 0.0:
	set(v):
		yaw_offset_degrees = v
		if mesh != null and mesh.surface_get_material(0) is ShaderMaterial:   # checker's fix: the draft only sent this once, at build()
			(mesh.surface_get_material(0) as ShaderMaterial).set_shader_parameter("yaw_offset_degrees", v)
## Model units to Godot metres (the json sizes are in the model's own units).
@export var units_to_metres: float = 1.0

const MAX_ROWS := 8   # the size of elevation_degrees[] in the shader

func _ready() -> void:
	if sheet_json != "":
		build()

func build() -> void:
	var info := _read_json(sheet_json)
	if info.is_empty():
		return
	if info.get("format", "") != "true3d-sheet":
		push_error("True3DCard: %s is not a true3d-sheet json" % sheet_json)
		return
	var columns := int(info["columns"])
	var rows := int(info["rows"])
	if (info["elevation_degrees"] as Array).size() != rows:
		push_error("True3DCard: elevation_degrees does not have one entry per row")
		return
	if rows > MAX_ROWS:
		push_error("True3DCard: %d rows, the shader holds %d" % [rows, MAX_ROWS])
		return
	var tile: Array = info["tile"]                      # [width, height] of one tile, pixels
	var card: Array = info["card_size_units"]           # [width, height] of the card, model units
	var centre: Array = info["centre_in_tile"]          # [x, y] 0..1, y from the top
	var elev := PackedFloat32Array()
	for e in info["elevation_degrees"]:
		elev.append(float(e))
	while elev.size() < MAX_ROWS:                       # padded with 0 by hand (checker's fix: not relying on what resize() puts in new entries)
		elev.append(0.0)

	var tex := _load_texture(sheet_json.get_base_dir().path_join(str(info["colour"])))
	if tex == null:
		return

	var mat := ShaderMaterial.new()
	mat.shader = load((get_script() as Script).resource_path.get_base_dir().path_join("true3d_card.gdshader"))
	mat.set_shader_parameter("sheet", tex)
	mat.set_shader_parameter("columns", columns)
	mat.set_shader_parameter("rows", rows)
	mat.set_shader_parameter("elevation_degrees", elev)
	mat.set_shader_parameter("card_size", Vector2(float(card[0]), float(card[1])) * units_to_metres)
	mat.set_shader_parameter("centre_in_tile", Vector2(float(centre[0]), float(centre[1])))
	mat.set_shader_parameter("sheet_size_px", Vector2(columns * float(tile[0]), rows * float(tile[1])))
	mat.set_shader_parameter("yaw_offset_degrees", yaw_offset_degrees)

	var quad := QuadMesh.new()
	quad.size = Vector2.ONE                              # the shader gives it its real size
	# the shader moves the vertices, so the culling box must be told: the object's whole bounding sphere
	var d := float(info["sphere_diameter_units"]) * units_to_metres
	quad.custom_aabb = AABB(Vector3.ONE * (-0.5 * d), Vector3.ONE * d)
	quad.material = mat
	mesh = quad

func _read_json(path: String) -> Dictionary:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		push_error("True3DCard: cannot open %s" % path)
		return {}
	var parsed: Variant = JSON.parse_string(f.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		push_error("True3DCard: %s is not a json object" % path)
		return {}
	return parsed as Dictionary

func _load_texture(path: String) -> Texture2D:
	if ResourceLoader.exists(path):                     # a PNG imported by the editor (res://)
		return load(path) as Texture2D
	var img := Image.load_from_file(path)               # a loose PNG (user:// or a disk path)
	if img == null:
		push_error("True3DCard: cannot load %s" % path)
		return null
	return ImageTexture.create_from_image(img)
