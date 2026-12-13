// True 3D  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
// true3d_card.gdshader: a True 3D every-side sheet drawn as one flat card that faces the camera (Godot 4.x, spatial shader).
// DRAFT, UNTESTED: written from tools/true3d_sheet.py and never compiled or run in Godot.
//
// Use it on a 1 x 1 QuadMesh (true3d_card.gd makes one and fills every uniform from <prefix>_sheet.json).
// The whole pick happens here in vertex(), so one material serves any number of cards (MultiMesh included) with no script each frame.
//
// Axes. The sheet is made in a Z-up space where the camera of column 0 stands at -Y (true3d_sheet.py, cam(), line 27:
//   d = (sin yaw * cos elev, -cos yaw * cos elev, sin elev), the direction from the object's centre to the camera).
// A glTF import turns (x, y, z) of that space into Godot's (x, z, -y), so in the card's own space:
//   front = +Z, up = +Y, and   yaw = atan(d.x, d.z),   elevation = asin(d.y).
// If your figure's front is Godot's "forward" (-Z) instead, set yaw_offset_degrees to 180.
shader_type spatial;
render_mode unshaded, cull_disabled;      // the sheet's colour is flat (no baked light); drop "unshaded" for a lit card (it has no normal map, so it lights as a flat plane)

uniform sampler2D sheet : source_color, filter_linear, repeat_disable;   // <prefix>_sheet.png, import WITHOUT mipmaps (mips mix neighbouring tiles)
uniform int columns = 16;                       // json "columns"
uniform int rows = 3;                           // json "rows" (at most 8 here)
uniform float elevation_degrees[8];             // json "elevation_degrees", row 0 first; unused entries ignored
uniform vec2 card_size = vec2(1.0, 2.0);        // json "card_size_units" (width, height, model units)
uniform vec2 centre_in_tile = vec2(0.5, 0.5);   // json "centre_in_tile" (x from the left, y from the TOP of a tile, 0..1)
uniform vec2 sheet_size_px = vec2(4096.0, 1536.0); // columns * tile[0], rows * tile[1]; used to keep samples half a pixel inside the tile
uniform float yaw_offset_degrees = 0.0;
uniform float alpha_cut : hint_range(0.0, 1.0) = 0.5;

varying flat vec2 tile_cr;                      // chosen column, row
varying vec2 tile_uv;                           // 0..1 inside the tile, v = 0 at the top

void vertex() {
	// direction from the object's centre to the camera, in the card's own space
	mat4 inv_model = inverse(MODEL_MATRIX);
	vec3 d;
	if (PROJECTION_MATRIX[3][3] != 0.0) {
		d = -(inv_model * vec4(CAMERA_DIRECTION_WORLD, 0.0)).xyz;      // orthogonal camera: every card sees the same side
	} else {
		d = (inv_model * vec4(CAMERA_POSITION_WORLD, 1.0)).xyz;
	}
	d = normalize(d);

	// column: nearest yaw step (the same rule as preview() in true3d_sheet.py line 74: round, then wrap)
	float yaw = degrees(atan(d.x, d.z)) + yaw_offset_degrees;
	float col = mod(floor(yaw / (360.0 / float(columns)) + 0.5), float(columns));   // GLSL mod of floats is never negative for a positive divisor

	// row: nearest elevation in the list (the list need not be evenly spaced: the default is -15, 10, 35)
	float elev = degrees(asin(clamp(d.y, -1.0, 1.0)));
	int row = 0;
	float best = 1.0e9;
	for (int i = 0; i < rows && i < 8; i++) {
		float e = abs(elevation_degrees[i] - elev);
		if (e < best) { best = e; row = i; }
	}
	tile_cr = vec2(col, float(row));

	// the card: a 1 x 1 quad (VERTEX.xy in -0.5..0.5) stood up facing the camera. Same camera frame as cam() line 28:
	// right = cross(forward, up axis), up = cross(right, forward), with forward = -d.
	vec2 q = vec2(VERTEX.x + 0.5, 0.5 - VERTEX.y);                 // 0..1, y from the top, like the tile
	tile_uv = q;
	vec3 f = -d;
	vec3 r = cross(f, vec3(0.0, 1.0, 0.0));
	r = length(r) < 1.0e-4 ? vec3(1.0, 0.0, 0.0) : normalize(r);  // camera straight above or below: any right vector will do
	vec3 u = cross(r, f);
	// the object's centre sits at centre_in_tile inside the tile (json), so that point of the card stays on the node's origin
	VERTEX = r * ((q.x - centre_in_tile.x) * card_size.x) + u * ((centre_in_tile.y - q.y) * card_size.y);
	NORMAL = d;
}

void fragment() {
	vec2 cells = vec2(float(columns), float(rows));
	vec2 half_px = 0.5 / sheet_size_px;
	vec2 lo = tile_cr / cells + half_px;
	vec2 hi = (tile_cr + vec2(1.0)) / cells - half_px;
	vec4 c = texture(sheet, clamp((tile_cr + tile_uv) / cells, lo, hi));
	ALBEDO = c.rgb;
	ALPHA = c.a;
	ALPHA_SCISSOR_THRESHOLD = alpha_cut;       // hard cut-out: writes depth, needs no sorting. Remove this line for soft, blended edges.
}
