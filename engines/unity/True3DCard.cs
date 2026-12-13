// True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
// True 3D  -  MIT licence
// DRAFT, UNTESTED: this script has never been compiled or run in Unity.
// Shows a True 3D sheet (PNG + JSON from tools/true3d_sheet.py make) as one camera-facing card.
// For every camera it picks the tile whose yaw and elevation are nearest to where that camera stands.
//
// Layout it relies on (tools/true3d_sheet.py):
//   - columns = yaw steps, column 0 = seen from the front, each next column moves the camera
//     round the object to the object's left; rows = elevations, row 0 = first entry, at the TOP of the PNG.
//   - card_size_units = width and height of one tile in the model's units.
//   - centre_in_tile  = where the object's centre sits in a tile, x from the left, y from the top, 0..1.
//   - sphere_diameter_units = the length that depth values 1..255 span.
//
// Axes: the sheet's model space is right-handed, Z up, the object's front faces -Y.
// Here the object's front is this transform's +Z (Unity forward) and its up is +Y:
//   model (x, y, z) -> Unity local (-x, z, -y).
using System;
using UnityEngine;
using UnityEngine.Rendering;

[ExecuteAlways]
[DisallowMultipleComponent]
public class True3DCard : MonoBehaviour
{
    [Serializable]
    class Sheet                        // only the fields this script reads; JsonUtility skips the rest
    {
        public string format;
        public int version;
        public int columns;
        public int rows;
        public int[] tile;             // [width, height] of one tile, pixels
        public float[] elevation_degrees;
        public float[] card_size_units;
        public float[] centre_in_tile;
        public float sphere_diameter_units;
    }

    [Header("The sheet (from true3d_sheet.py make)")]
    public TextAsset sheetJson;        // <name>_sheet.json
    public Texture2D colourSheet;      // <name>_sheet.png
    public Texture2D depthSheet;       // <name>_sheet_depth.png, optional
    public Shader shader;              // True3D/Card

    [Header("Options")]
    [Tooltip("Unity units per model unit.")]
    public float unitScale = 1f;
    [Tooltip("Tick if the object's front should be this transform's -Z instead of +Z.")]
    public bool frontIsMinusZ = false;
    [Tooltip("Mix the two nearest yaw tiles instead of snapping to one.")]
    public bool blendYaw = false;
    [Tooltip("Write per-pixel depth from the depth sheet, so cards cut into each other and the scene.")]
    public bool useDepth = false;

    static readonly int BaseMapId = Shader.PropertyToID("_BaseMap");
    static readonly int DepthMapId = Shader.PropertyToID("_DepthMap");
    static readonly int TileRectId = Shader.PropertyToID("_TileRect");
    static readonly int TileRect2Id = Shader.PropertyToID("_TileRect2");
    static readonly int TileBlendId = Shader.PropertyToID("_TileBlend");
    static readonly int DepthSpanId = Shader.PropertyToID("_DepthSpan");

    Sheet sheet;
    GameObject card;
    Mesh mesh;
    Material mat;

    void OnEnable()
    {
        Build();
        RenderPipelineManager.beginCameraRendering += OnBeginCamera;
    }

    void OnDisable()
    {
        RenderPipelineManager.beginCameraRendering -= OnBeginCamera;
        Teardown();
    }

    void Teardown()
    {
        Kill(card); Kill(mesh); Kill(mat);
        card = null; mesh = null; mat = null; sheet = null;
    }

    // Unity does not allow DestroyImmediate or adding components inside OnValidate,
    // so a changed field only marks the card; it is rebuilt in Update (or the editor's next tick).
    bool dirty;

    void OnValidate()
    {
        dirty = true;
#if UNITY_EDITOR
        UnityEditor.EditorApplication.delayCall += RebuildIfDirty;
#endif
    }

    void Update() { RebuildIfDirty(); }

    void RebuildIfDirty()
    {
        if (this == null || !dirty) return;
        dirty = false;
        if (!isActiveAndEnabled) return;
        Teardown(); Build();
    }

    static void Kill(UnityEngine.Object o)
    {
        if (o == null) return;
        if (Application.isPlaying) Destroy(o); else DestroyImmediate(o);
    }

    void Build()
    {
        if (sheetJson == null || colourSheet == null) return;
        if (shader == null) shader = Shader.Find("True3D/Card");
        if (shader == null) { Debug.LogError("True3DCard: shader True3D/Card not found.", this); return; }

        sheet = JsonUtility.FromJson<Sheet>(sheetJson.text);
        if (sheet == null || sheet.format != "true3d-sheet" || sheet.columns < 1 || sheet.rows < 1
            || sheet.tile == null || sheet.tile.Length != 2
            || sheet.card_size_units == null || sheet.card_size_units.Length != 2
            || sheet.centre_in_tile == null || sheet.centre_in_tile.Length != 2
            || sheet.elevation_degrees == null || sheet.elevation_degrees.Length != sheet.rows)
        {
            Debug.LogError("True3DCard: this is not a true3d-sheet JSON, or it is incomplete.", this);
            sheet = null; return;
        }

        // One tile as a quad. The quad's origin is the object's centre (centre_in_tile), not the tile's middle.
        float w = sheet.card_size_units[0] * unitScale, h = sheet.card_size_units[1] * unitScale;
        float cx = sheet.centre_in_tile[0], cy = sheet.centre_in_tile[1];      // cy is measured from the top
        float x0 = -cx * w, x1 = (1f - cx) * w, y0 = -(1f - cy) * h, y1 = cy * h;
        mesh = new Mesh { name = "True3DCard", hideFlags = HideFlags.HideAndDontSave };
        mesh.vertices = new[] { new Vector3(x0, y0, 0), new Vector3(x1, y0, 0), new Vector3(x0, y1, 0), new Vector3(x1, y1, 0) };
        mesh.uv = new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(1, 1) };
        mesh.triangles = new[] { 0, 2, 1, 2, 3, 1 };                           // front face seen from local -Z
        mesh.RecalculateBounds();

        mat = new Material(shader) { name = "True3DCard", hideFlags = HideFlags.HideAndDontSave };
        mat.SetTexture(BaseMapId, colourSheet);
        bool depthOn = useDepth && depthSheet != null;
        if (depthOn) { mat.SetTexture(DepthMapId, depthSheet); mat.EnableKeyword("_T3D_DEPTH"); }
        if (blendYaw) mat.EnableKeyword("_T3D_BLEND");

        card = new GameObject("True3DCard quad") { hideFlags = HideFlags.HideAndDontSave, layer = gameObject.layer };
        card.transform.SetParent(transform, false);
        card.AddComponent<MeshFilter>().sharedMesh = mesh;
        var mr = card.AddComponent<MeshRenderer>();
        mr.sharedMaterial = mat;
        mr.shadowCastingMode = ShadowCastingMode.Off;                          // the shader has no shadow pass
        mr.receiveShadows = false;
    }

    void OnBeginCamera(ScriptableRenderContext context, Camera cam)
    {
        if (sheet == null || card == null || cam == null) return;
        if (cam.cameraType == CameraType.Preview || cam.cameraType == CameraType.Reflection) return;

        // Direction from the object's centre to the camera (for an orthographic camera: against its view).
        Vector3 centre = transform.position;
        Vector3 toCam = cam.orthographic ? -cam.transform.forward : cam.transform.position - centre;
        if (toCam.sqrMagnitude < 1e-10f) return;
        toCam.Normalize();

        // The same direction in the object's own axes, then as the sheet's yaw and elevation.
        Vector3 dl = transform.InverseTransformDirection(toCam);
        if (frontIsMinusZ) dl = new Vector3(-dl.x, dl.y, -dl.z);
        float yaw = Mathf.Atan2(-dl.x, dl.z) * Mathf.Rad2Deg;                  // 0 = from the front, 90 = from the object's left
        if (yaw < 0f) yaw += 360f;
        float elev = Mathf.Asin(Mathf.Clamp(dl.y, -1f, 1f)) * Mathf.Rad2Deg;   // + = camera above

        int n = sheet.columns;
        float pos = yaw / (360f / n);
        int row = 0; float best = float.MaxValue;
        for (int i = 0; i < sheet.rows; i++)
        {
            float e = Mathf.Abs(sheet.elevation_degrees[i] - elev);
            if (e < best) { best = e; row = i; }
        }
        if (blendYaw)
        {
            int c0 = Mathf.FloorToInt(pos) % n;
            float wgt = pos - Mathf.Floor(pos);
            // The depth sheet is read from the first rect only, so give that one to the nearer tile.
            if (wgt <= 0.5f) { mat.SetVector(TileRectId, TileRect(c0, row)); mat.SetVector(TileRect2Id, TileRect((c0 + 1) % n, row)); mat.SetFloat(TileBlendId, wgt); }
            else { mat.SetVector(TileRectId, TileRect((c0 + 1) % n, row)); mat.SetVector(TileRect2Id, TileRect(c0, row)); mat.SetFloat(TileBlendId, 1f - wgt); }
        }
        else
        {
            mat.SetVector(TileRectId, TileRect(Mathf.RoundToInt(pos) % n, row));
            mat.SetFloat(TileBlendId, 0f);
        }
        mat.SetFloat(DepthSpanId, sheet.sphere_diameter_units * unitScale * transform.lossyScale.x);

        // Turn the quad to the camera, keeping the object's own up. Local +Z of the quad points away from the camera.
        Vector3 fwd = -toCam;
        Vector3 right = Vector3.Cross(transform.up, fwd);
        if (right.sqrMagnitude < 1e-6f) right = cam.transform.right;            // camera straight above or below
        right.Normalize();
        Vector3 up = Vector3.Cross(fwd, right);
        card.transform.SetPositionAndRotation(centre, Quaternion.LookRotation(fwd, up));
    }

    // xy = lower-left corner of the tile in sheet UV, zw = size; pulled in half a pixel so neighbours do not bleed in.
    Vector4 TileRect(int column, int row)
    {
        float sw = sheet.tile[0] * sheet.columns, sh = sheet.tile[1] * sheet.rows;
        float u0 = (float)column / sheet.columns, v0 = 1f - (row + 1f) / sheet.rows;   // row 0 is the top of the PNG, v = 0 is the bottom
        return new Vector4(u0 + 0.5f / sw, v0 + 0.5f / sh, 1f / sheet.columns - 1f / sw, 1f / sheet.rows - 1f / sh);
    }
}
