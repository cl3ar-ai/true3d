// True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
// True 3D  -  MIT licence
// DRAFT, UNTESTED: this shader has never been compiled or run in Unity.
// URP unlit card for a True 3D sheet (the PNG + JSON written by tools/true3d_sheet.py make).
// True3DCard.cs sets _TileRect (and _TileRect2 / _TileBlend / _DepthSpan) once per camera.
Shader "True3D/Card"
{
    Properties
    {
        [MainTexture] _BaseMap ("Sheet: colour + alpha", 2D) = "white" {}
        _DepthMap ("Sheet: depth (optional)", 2D) = "black" {}
        _Cutoff ("Alpha cutoff", Range(0, 1)) = 0.5
        [Toggle(_T3D_DEPTH)] _UseDepth ("Write per-pixel depth from the depth sheet", Float) = 0
        [Toggle(_T3D_BLEND)] _UseBlend ("Mix the two nearest yaw tiles", Float) = 0
        // Set from script. xy = lower-left corner of the tile in sheet UV, zw = its size in sheet UV.
        [HideInInspector] _TileRect ("Tile rect", Vector) = (0, 0, 1, 1)
        [HideInInspector] _TileRect2 ("Second tile rect", Vector) = (0, 0, 1, 1)
        [HideInInspector] _TileBlend ("Weight of the second tile", Range(0, 1)) = 0
        // World length covered by depth values 1..255 (sphere_diameter_units x scale).
        [HideInInspector] _DepthSpan ("Depth span, world units", Float) = 1
    }

    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "TransparentCutout" "Queue" = "AlphaTest" "IgnoreProjector" = "True" }
        Cull Off
        ZWrite On
        ZTest LEqual

        HLSLINCLUDE
        // multi_compile, not shader_feature: the script switches these on a material made at run time,
        // and a player build strips shader_feature variants that no saved material uses.
        #pragma multi_compile_local _ _T3D_DEPTH
        #pragma multi_compile_local _ _T3D_BLEND
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

        TEXTURE2D(_BaseMap);  SAMPLER(sampler_BaseMap);
        // Own inline sampler name: newer URP versions already declare sampler_PointClamp (GlobalSamplers.hlsl), a second declaration would not compile.
        TEXTURE2D(_DepthMap); SAMPLER(t3d_point_clamp_sampler);

        CBUFFER_START(UnityPerMaterial)
            float4 _BaseMap_ST;
            float4 _TileRect;
            float4 _TileRect2;
            float  _TileBlend;
            float  _Cutoff;
            float  _DepthSpan;
        CBUFFER_END

        struct Attributes
        {
            float4 positionOS : POSITION;
            float2 uv         : TEXCOORD0;   // 0..1 across ONE tile, (0,0) = lower left
        };

        struct Varyings
        {
            float4 positionCS  : SV_POSITION;
            float2 uv          : TEXCOORD0;
            float3 positionWS  : TEXCOORD1;
            float3 cardForward : TEXCOORD2;  // world direction away from the camera, square to the card
        };

        Varyings Vert(Attributes v)
        {
            Varyings o;
            o.positionWS  = TransformObjectToWorld(v.positionOS.xyz);
            o.positionCS  = TransformWorldToHClip(o.positionWS);
            o.uv          = v.uv;
            // The script turns the card so that its local +Z points away from the camera.
            o.cardForward = normalize(TransformObjectToWorldDir(float3(0, 0, 1), false));
            return o;
        }

        half4 SampleCard(float2 uv)
        {
            half4 c = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, _TileRect.xy + uv * _TileRect.zw);
        #if defined(_T3D_BLEND)
            half4 c2 = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, _TileRect2.xy + uv * _TileRect2.zw);
            // The sheet holds straight (not premultiplied) colour, so mix colour weighted by alpha.
            half a = lerp(c.a, c2.a, _TileBlend);
            half3 rgb = (c.rgb * c.a * (1 - _TileBlend) + c2.rgb * c2.a * _TileBlend) / max(a, 1e-4);
            c = half4(rgb, a);
        #endif
            clip(c.a - _Cutoff);
            return c;
        }

        #if defined(_T3D_DEPTH)
        // Depth sheet: 0 = empty, 1 = nearest .. 255 = farthest, over the bounding sphere's diameter.
        // The card stands on the sphere's centre plane, so value 128 lies on the card itself.
        float CardDepth(Varyings i)
        {
            float2 uv = _TileRect.xy + i.uv * _TileRect.zw;      // depth always comes from the first (nearer) tile
            float g = SAMPLE_TEXTURE2D(_DepthMap, t3d_point_clamp_sampler, uv).r * 255.0;
            float off = g < 0.5 ? 0.0 : ((g - 1.0) / 254.0 - 0.5) * _DepthSpan;
            float4 cs = TransformWorldToHClip(i.positionWS + i.cardForward * off);
            float d = cs.z / cs.w;
        #if !UNITY_REVERSED_Z
            d = d * 0.5 + 0.5;                                    // OpenGL-style clip space
        #endif
            return d;
        }
        #endif
        ENDHLSL

        Pass
        {
            Name "Unlit"
            // No LightMode tag: URP draws it as SRPDefaultUnlit.
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag

            half4 Frag(Varyings i
            #if defined(_T3D_DEPTH)
                , out float outDepth : SV_Depth
            #endif
            ) : SV_Target
            {
                half4 c = SampleCard(i.uv);
            #if defined(_T3D_DEPTH)
                outDepth = CardDepth(i);
            #endif
                return half4(c.rgb, 1);
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ColorMask R
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment FragDepth

            half4 FragDepth(Varyings i
            #if defined(_T3D_DEPTH)
                , out float outDepth : SV_Depth
            #endif
            ) : SV_Target
            {
                SampleCard(i.uv);
            #if defined(_T3D_DEPTH)
                outDepth = CardDepth(i);
            #endif
                return 0;
            }
            ENDHLSL
        }
    }
    FallBack Off
}
