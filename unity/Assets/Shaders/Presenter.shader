Shader "BayLab/Presenter"
{
    Properties { _Resolved ("Capture preview", 2D) = "black" {} }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            Cull Off ZTest Always ZWrite Off
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vertex
            #pragma fragment Pixel
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            TEXTURE2D(_Resolved);
            SAMPLER(sampler_Resolved);
            struct Raster { float4 clipPos : SV_POSITION; float2 uv : TEXCOORD0; };
            Raster Vertex(float3 p : POSITION, float2 uv : TEXCOORD0)
            {
                Raster o;
                float stretch = (_ScreenParams.x / _ScreenParams.y) * (9.0 / 16.0);
                float2 fit = float2(min(1, 1 / stretch), min(1, stretch));
                o.clipPos = float4(p.x * fit.x, p.y * fit.y * _ProjectionParams.x, .5, 1);
                o.uv = uv;
                return o;
            }
            float4 Pixel(Raster i) : SV_Target
            {
                float3 s = SAMPLE_TEXTURE2D(_Resolved, sampler_Resolved, i.uv).rgb;
                return float4(lerp(s / 12.92, pow((s + .055) / 1.055, 2.4), step(.04045, s)), 1);
            }
            ENDHLSL
        }
    }
}
