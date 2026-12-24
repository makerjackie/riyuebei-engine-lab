Shader "BayLab/Sky"
{
    SubShader
    {
        Tags { "Queue" = "Background" "RenderType" = "Background" "PreviewType" = "Skybox" "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            Cull Off ZWrite Off
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vertex
            #pragma fragment Pixel
            #include "Atmosphere.hlsl"
            struct VertexOut { float4 clipPos : SV_POSITION; float3 direction : TEXCOORD0; };
            VertexOut Vertex(float4 p : POSITION)
            {
                VertexOut o;
                o.clipPos = TransformObjectToHClip(p.xyz);
                o.direction = p.xyz;
                return o;
            }
            float4 Pixel(VertexOut i) : SV_Target
            {
                float3 ray = normalize(i.direction);
                float lod = max(0, log2(max(.00001, length(fwidth(ray)))) + _SkyMip - 2.4);
                return float4(Air(ray, lod), 1);
            }
            ENDHLSL
        }
    }
}
