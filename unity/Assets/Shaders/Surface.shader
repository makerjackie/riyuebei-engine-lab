Shader "BayLab/Surface"
{
    Properties
    {
        _BaseMap ("Map", 2D) = "white" {}
        _BaseTint ("Tint", Vector) = (1,1,1,1)
        _Factors ("Metal rough opacity cutoff", Vector) = (0,0.4,1,0)
        _Flags ("Material type", Vector) = (0,0,0,0)
        _Emission ("Night", Vector) = (0,0,0,0)
        _CullMode ("Cull", Int) = 2
        _Source ("Source", Int) = 1
        _Destination ("Destination", Int) = 0
        _WriteDepth ("Depth", Int) = 1
    }

    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" "RenderType" = "Opaque" }
        HLSLINCLUDE
        #include "Lighting.hlsl"
        TEXTURE2D(_BaseMap);
        SAMPLER(sampler_BaseMap);
        CBUFFER_START(UnityPerMaterial)
            float4 _BaseTint;
            float4 _Factors;
            float4 _Flags;
            float4 _Emission;
        CBUFFER_END

        struct InputDataBay
        {
            float3 position : POSITION;
            float3 normal : NORMAL;
            float4 colour : COLOR;
            float2 uv : TEXCOORD0;
        };
        ENDHLSL

        Pass
        {
            Name "Coating"
            Tags { "LightMode" = "UniversalForward" }
            Blend [_Source] [_Destination]
            ZWrite [_WriteDepth]
            Cull [_CullMode]
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vertex
            #pragma fragment Pixel
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #include "Surfaces.hlsl"

            struct Varyings
            {
                float4 clipPos : SV_POSITION;
                float3 world : TEXCOORD0;
                float3 normal : TEXCOORD1;
                float2 uv : TEXCOORD2;
                float3 colour : TEXCOORD3;
            };

            Varyings Vertex(InputDataBay v)
            {
                Varyings o;
                o.world = TransformObjectToWorld(v.position);
                o.clipPos = TransformWorldToHClip(o.world);
                o.normal = TransformObjectToWorldNormal(v.normal);
                o.uv = v.uv;
                o.colour = v.colour.rgb * v.colour.rgb;
                return o;
            }

            float4 Pixel(Varyings i, FRONT_FACE_TYPE face : FRONT_FACE_SEMANTIC) : SV_Target
            {
                if (_WorldSpaceCameraPos.y < _WaterLevel - .05) clip(i.world.y - _WaterLevel + .027);
                float4 paint = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.uv);
                if (_Factors.w > 0) clip(paint.a - _Factors.w);
                float3 fromPoint = GetCameraPositionWS() - i.world;
                float distanceToEye = max(.001, length(fromPoint));
                float3 v = fromPoint / distanceToEye;
                float3 n = SafeNormalize(i.normal);
                if (_Flags.y > .5)
                {
                    n *= IS_FRONT_VFACE(face, 1.0, -1.0);
                    // Some two-sided cards carry inward or bent normals.
                    if (dot(n, v) < 0) n = -n;
                }

                Finish f;
                f.albedo = max(0, i.colour * _BaseTint.rgb * paint.rgb);
                f.light = _Emission.rgb * _Evening;
                f.normal = n;
                f.rough = clamp(_Factors.y, .045, 1.0);
                f.metal = saturate(_Factors.x);
                f.alpha = saturate(_Factors.z);
                f.glass = f.leaf = 0;
                f.enclosure = 1;
                Detail(f, i.world, i.uv, (int)(_Flags.x + .5), _Flags.z > .5);

                float visibility = Visibility(i.world, n) * f.enclosure;
                float sun = DirectShadow(i.world);
                float3 l = _SunDirection;
                float nl = saturate(dot(f.normal, l));
                float3 diffuse = f.albedo * (1 - f.metal);
                float3 f0 = lerp(.038, f.albedo, f.metal);
                float3 direct = diffuse * (.962 * nl) + SunSpecular(f.normal, v, l, f.rough, f0);
                direct += diffuse * f.leaf * float3(.41, .505, .235) * saturate(-dot(f.normal, l));
                float3 indirect = diffuse * Hemisphere(f.normal) * visibility;
                indirect += SpecularSky(f.normal, v, f0, f.rough) * lerp(.24, 1, visibility);
                indirect += LampBounce(i.world, f.normal) * (diffuse + .091);
                float3 colour = direct * _SunRadiance * sun + indirect + f.light;
                if (f.glass > 0)
                {
                    float fresnel = FresnelPower(dot(f.normal, v));
                    f.alpha = lerp(f.alpha, 1, fresnel);
                    colour += Air(reflect(-v, f.normal), 1.6) * (.081 + fresnel * .106) * visibility * f.glass;
                }
                return float4(Aerial(max(0, colour), -v, distanceToEye), f.alpha);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            Cull [_CullMode] ZWrite On ZTest LEqual ColorMask 0
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex VertexShadow
            #pragma fragment PixelShadow
            float3 _LightDirection;
            struct DepthItem { float4 clipPos : SV_POSITION; float2 uv : TEXCOORD0; };
            DepthItem VertexShadow(InputDataBay v)
            {
                DepthItem o;
                float3 p = TransformObjectToWorld(v.position);
                float3 n = TransformObjectToWorldNormal(v.normal);
                if (_Flags.y > .5 && dot(n, _LightDirection) < 0) n = -n;
                float4 clipPos = TransformWorldToHClip(ApplyShadowBias(p, n, _LightDirection));
                #if UNITY_REVERSED_Z
                    clipPos.z = min(clipPos.z, clipPos.w * UNITY_NEAR_CLIP_VALUE);
                #else
                    clipPos.z = max(clipPos.z, clipPos.w * UNITY_NEAR_CLIP_VALUE);
                #endif
                o.clipPos = clipPos;
                o.uv = v.uv;
                return o;
            }
            float4 PixelShadow(DepthItem i) : SV_Target
            {
                if (_Factors.w > 0) clip(SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.uv).a - _Factors.w);
                return 0;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            Cull [_CullMode] ZWrite On ColorMask 0
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex VertexDepth
            #pragma fragment PixelDepth
            struct DepthItem { float4 clipPos : SV_POSITION; float2 uv : TEXCOORD0; };
            DepthItem VertexDepth(InputDataBay v)
            {
                DepthItem o;
                o.clipPos = TransformObjectToHClip(v.position);
                o.uv = v.uv;
                return o;
            }
            float4 PixelDepth(DepthItem i) : SV_Target
            {
                if (_Factors.w > 0) clip(SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.uv).a - _Factors.w);
                return 0;
            }
            ENDHLSL
        }
    }
}
