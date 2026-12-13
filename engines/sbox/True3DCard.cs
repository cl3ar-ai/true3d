// True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
// True3DCard.cs : a "True 3D sheet" (true3d_sheet.py) shown as an upright camera-facing card in s&box.
// UNTESTED DRAFT (2026-12-11): written from the engine's public C# source, never compiled or run in s&box.
// Source read: github.com/Facepunch/sbox-public (master). File names below are relative to engine/Sandbox.Engine/.
//
// Mechanism: the built-in SpriteRenderer (Scene/Components/Render/SpriteRenderer.cs) with Billboard = YOnly.
// SpriteRenderer has NO texture-rect / UV offset: one frame = one whole Texture (Resources/Sprite/Sprite.Animation.cs,
// class Frame). So the sheet is cut ONCE at start into columns*rows small textures (Texture.GetBitmap -> Bitmap.Crop ->
// Bitmap.ToTexture), they become the frames of one runtime Sprite (Sprite.FromTextures), playback is stopped, and each
// frame we only set SpriteRenderer.CurrentFrameIndex. The engine does the facing, cut-out alpha, sorting, optional
// lighting and shadows.
using System;
using System.Collections.Generic;
using System.Text.Json.Serialization;
using Sandbox;

public sealed class True3DCard : Component
{
	/// <summary>The colour sheet (name_sheet.png dropped on this slot; the editor compiles it, see README).</summary>
	[Property] public Texture Sheet { get; set; }

	/// <summary>Optional: path of name_sheet.json inside Assets (e.g. "true3d/knight_sheet.json"). Empty = use the numbers below.</summary>
	[Property] public string LayoutJson { get; set; }

	// The same numbers as the JSON, for when no JSON file is given.
	[Property, Group( "Layout" )] public int Columns { get; set; } = 16;
	[Property, Group( "Layout" )] public int Rows { get; set; } = 3;
	[Property, Group( "Layout" )] public float YawStepDegrees { get; set; } = 22.5f;
	[Property, Group( "Layout" )] public List<float> ElevationDegrees { get; set; } = new() { -15f, 10f, 35f };
	/// <summary>Where the object's pivot sits in a tile: x from the left, y from the TOP (centre_in_tile).</summary>
	[Property, Group( "Layout" )] public Vector2 CentreInTile { get; set; } = new( 0.5f, 0.5f );

	/// <summary>Height of one tile (the card) in world units (s&box units are inches).</summary>
	[Property] public float Height { get; set; } = 72f;
	/// <summary>Moves the card up (+) or down (-) in world units.</summary>
	[Property] public float VerticalOffset { get; set; } = 0f;
	/// <summary>Scene lighting on the card; off = fullbright (SpriteRenderer.Lighting).</summary>
	[Property] public bool Lit { get; set; } = false;

	// RequireComponentAttribute (engine/Sandbox.System/Attributes/InspectorAttributes.cs): finds or creates it on this GameObject.
	[RequireComponent] public SpriteRenderer Renderer { get; set; }

	sealed class Layout // the fields of name_sheet.json that are used here
	{
		[JsonPropertyName( "columns" )] public int Columns { get; set; }
		[JsonPropertyName( "rows" )] public int Rows { get; set; }
		[JsonPropertyName( "yaw_step_degrees" )] public float YawStep { get; set; }
		[JsonPropertyName( "elevation_degrees" )] public List<float> Elevations { get; set; }
		[JsonPropertyName( "centre_in_tile" )] public List<float> Centre { get; set; }
	}

	readonly List<Texture> _tiles = new();
	bool _built;

	protected override void OnStart() => Build();          // Scene/Components/Component.Update.cs
	protected override void OnDestroy() => FreeTiles();    // Scene/Components/Component.cs

	void FreeTiles()
	{
		foreach ( var t in _tiles ) t?.Dispose();          // Texture : Resource, IDisposable (Resources/Textures/Texture.cs)
		_tiles.Clear();
		_built = false;
	}

	void Build()
	{
		FreeTiles();
		if ( Sheet is null || !Sheet.IsLoaded || !Renderer.IsValid() ) return;   // Texture.IsLoaded (Texture.cs); tried again in OnPreRender

		if ( !string.IsNullOrWhiteSpace( LayoutJson ) )
		{
			// FileSystem.Mounted + BaseFileSystem.FileExists/ReadAllText (Systems/Filesystem/FileSystem.cs, engine/Sandbox.Filesystem/BaseFileSystem.cs)
			// Json.Deserialize<T>( string ) (Utility/Json/Json.cs).
			// UNVERIFIED: that a loose .json under Assets is in FileSystem.Mounted in the editor and in a published package.
			if ( FileSystem.Mounted.FileExists( LayoutJson ) )
			{
				var l = Json.Deserialize<Layout>( FileSystem.Mounted.ReadAllText( LayoutJson ) );
				if ( l is null ) { Log.Warning( $"True3DCard: layout file could not be read: {LayoutJson}" ); return; }
				Columns = l.Columns; Rows = l.Rows; YawStepDegrees = l.YawStep;
				if ( l.Elevations is { Count: > 0 } ) ElevationDegrees = l.Elevations;
				if ( l.Centre is { Count: 2 } ) CentreInTile = new Vector2( l.Centre[0], l.Centre[1] );
			}
			else Log.Warning( $"True3DCard: layout file not found: {LayoutJson}; using the Layout properties" );
		}
		if ( Columns < 1 || Rows < 1 ) return;

		// Tile size from the texture itself, not from the JSON: the importer may have scaled the sheet (ImageFileGenerator.MaxSize).
		int tw = Sheet.Width / Columns, th = Sheet.Height / Rows;                // Texture.Width/Height (Texture.cs)
		// UNVERIFIED: Texture.GetBitmap (Resources/Textures/Texture.Read.cs, blocks on a GPU read-back) on a block-compressed compiled texture.
		using var sheet = Sheet.GetBitmap();
		for ( int r = 0; r < Rows; r++ )
			for ( int c = 0; c < Columns; c++ )
			{
				// Bitmap.Crop( Rect ) (Resources/Textures/Bitmap/Bitmap.Transforms.cs); pixel (0,0) is the top-left, so row 0 is the top row.
				using var tile = sheet.Crop( new Rect( c * tw, r * th, tw, th ) );
				_tiles.Add( tile.ToTexture() );                                  // Bitmap.ToTexture( bool mips = true ) (Bitmap.Texture.cs)
			}

		// Sprite.FromTextures( IEnumerable<Texture>, float frameRate ) (Resources/Sprite/Sprite.cs): one animation, frame = r * Columns + c.
		var sprite = Sprite.FromTextures( _tiles, 1f );
		// Sprite.Animation.Origin (Sprite.Animation.cs) = the anchor inside the frame. Read from sprite_ps.shader (GetSpriteOffset,
		// billboardMode == 1): x is from the left and y from the top, and a larger y lifts the picture.
		// UNVERIFIED: those two signs; if the card sits mirrored about its pivot or moves the wrong way, use (1 - value) or flip the sign.
		float h = MathF.Max( Height, 0.001f );
		sprite.Animations[0].Origin = new Vector2( CentreInTile.x, CentreInTile.y + VerticalOffset / h );

		Renderer.Sprite = sprite;                                     // all below: public properties in SpriteRenderer.cs
		Renderer.PlaybackSpeed = 0f;                                  // "0 is paused": we choose the frame ourselves
		Renderer.Billboard = SpriteRenderer.BillboardMode.YOnly;      // upright, turns about world up (sprite_ps.shader: yLocked, worldUp = 0,0,1)
		Renderer.Opaque = true;                                       // cut-out: depth written, no blending
		Renderer.AlphaCutoff = 0.5f;                                  // pixels under this alpha are discarded (only used when Opaque)
		Renderer.Lighting = Lit;
		// The engine fits the texture's aspect inside Size (SpriteBatchSceneObject.cs, WriteComponentSprite: a tall texture has its
		// width multiplied by the aspect, a wide one its height divided by it), so a square Size of the longer side gives height = Height.
		float aspect = tw / (float)th;
		float side = MathF.Max( h, h * aspect );
		Renderer.Size = new Vector2( side, side );
		_built = true;
	}

	// Component.OnPreRender (Component.cs): after the frame's movement, just before drawing.
	protected override void OnPreRender()
	{
		if ( !_built ) { Build(); if ( !_built ) return; }

		var cam = Scene.Camera;                                       // Scene.Camera : CameraComponent (Scene/Scene/Scene.Camera.cs)
		if ( !cam.IsValid() ) return;

		// The camera's place seen from the object, in the object's own axes. s&box: +x forward, +y left, +z up
		// (Vector3.Forward/Left/Up in engine/Sandbox.System/Math/Vector3.cs). The object's FRONT is its +x.
		// Component.WorldPosition/WorldRotation (Component.WorldTransform.cs); Rotation.Inverse and Rotation * Vector3 (Math/Rotation.cs).
		Vector3 d = WorldRotation.Inverse * (cam.WorldPosition - WorldPosition);
		float flat = MathF.Sqrt( d.x * d.x + d.y * d.y );
		if ( flat < 0.0001f && MathF.Abs( d.z ) < 0.0001f ) return;

		// Yaw from the front toward the object's left, 0..360; column = round( yaw / step ) mod columns.
		float yaw = MathF.Atan2( d.y, d.x ) * 180f / MathF.PI;
		if ( yaw < 0f ) yaw += 360f;
		float step = YawStepDegrees > 0f ? YawStepDegrees : 360f / Columns;   // a layout file without yaw_step_degrees leaves 0
		int col = (int)MathF.Round( yaw / step ) % Columns;

		// Row = the nearest elevation in the list (row 0 = first entry).
		float elev = MathF.Atan2( d.z, flat ) * 180f / MathF.PI;
		int row = 0; float best = float.MaxValue;
		for ( int i = 0; i < ElevationDegrees.Count && i < Rows; i++ )
		{
			float diff = MathF.Abs( ElevationDegrees[i] - elev );
			if ( diff < best ) { best = diff; row = i; }
		}

		int frame = row * Columns + col;
		if ( Renderer.CurrentFrameIndex != frame ) Renderer.CurrentFrameIndex = frame;   // SpriteRenderer.CurrentFrameIndex { get; set; }
	}
}
