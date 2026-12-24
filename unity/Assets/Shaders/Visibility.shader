Shader "BayLab/Visibility"
{
    Properties
    {
        _Coverage ("Coverage", 2D) = "white" {}
        _Threshold ("Cutoff", Float) = 0
    }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            Cull Off ZTest LEqual ZWrite On
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vertex
            #pragma fragment Pixel
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            float4 _AccessOrigin;
            float3 _BrushU, _BrushV, _BrushL;
            TEXTURE2D(_Coverage);
            SAMPLER(sampler_Coverage);
            CBUFFER_START(UnityPerMaterial)
                float _Threshold;
            CBUFFER_END

            struct Varyings
            {
                float4 clipPos : SV_POSITION;
                float2 uv : TEXCOORD0;
                float height : TEXCOORD1;
            };
            Varyings Vertex(float4 position : POSITION, float2 uv : TEXCOORD0)
            {
                Varyings o;
                float3 p = position.xyz - _AccessOrigin.xyz;
                o.height = dot(_BrushL, p);
                o.uv = uv;
                float2 xy = float2(dot(_BrushU, p), dot(_BrushV, p)) * (_AccessOrigin.w * 2.0);
                #if UNITY_UV_STARTS_AT_TOP
                    xy.y = -xy.y;
                #endif
                float z = 0.5 - o.height / 800.0;
                #if UNITY_REVERSED_Z
                    z = 1.0 - z;
                #endif
                o.clipPos = float4(xy, z, 1.0);
                return o;
            }
            float Pixel(Varyings i) : SV_Target
            {
                if (_Threshold > 0)
                    clip(SAMPLE_TEXTURE2D(_Coverage, sampler_Coverage, i.uv).a - _Threshold);
                return i.height;
            }
            ENDHLSL
        }
    }
}
