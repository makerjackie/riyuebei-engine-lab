Shader "BayLab/Finish"
{
    Properties
    {
        _MainTex ("Source", 2D) = "black" {}
        _Bright ("Bloom I", 2D) = "black" {}
        _Medium ("Bloom II", 2D) = "black" {}
        _Broad ("Bloom III", 2D) = "black" {}
        _Gain ("Linear exposure", Float) = 1
        _Scale ("Spatial sample grid", Float) = 2
    }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" }
        Cull Off ZTest Always ZWrite Off
        HLSLINCLUDE
        #include "UnityCG.cginc"
        sampler2D _MainTex, _Bright, _Medium, _Broad;
        float4 _MainTex_TexelSize;
        float _Gain, _Scale;

        float3 SampleAt(float2 uv)
        {
            return tex2Dlod(_MainTex, float4(uv, 0, 0)).rgb;
        }

        float3 Neighbours(float2 uv, float2 d)
        {
            return .25 * (SampleAt(uv + d) + SampleAt(uv - d)
                        + SampleAt(uv + float2(d.x, -d.y))
                        + SampleAt(uv - float2(d.x, -d.y)));
        }

        float4 Extract(v2f_img i) : SV_Target
        {
            float3 rgb = _Gain * Neighbours(i.uv, .5 * _Scale * _MainTex_TexelSize.xy);
            float peak = max(rgb.x, max(rgb.y, rgb.z));
            float w = smoothstep(.53, 1.62, peak);
            return float4(min(10, rgb) * w, 1);
        }

        float4 Reduce(v2f_img i) : SV_Target
        {
            float2 d = _MainTex_TexelSize.xy;
            float3 sum = SampleAt(i.uv) * .26
                       + Neighbours(i.uv, d * .89) * .48
                       + Neighbours(i.uv, d * 1.93) * .26;
            return float4(sum, 1);
        }

        float3 Film(float3 light)
        {
            float3 c = max(0.0, light);
            float darkest = min(c.r, min(c.g, c.b));
            c -= .0068 * darkest / (.013 + darkest);
            float peak = max(c.r, max(c.g, c.b));
            float contrast = .842 + .158 * smoothstep(.02, .365, peak);
            c *= contrast;
            peak *= contrast;
            const float knee = .542;
            float excess = max(peak - knee, 0.0);
            float shoulder = knee + (1 - knee) * excess / (1 - knee + excess);
            float compressed = min(peak, shoulder);
            c *= compressed / max(.000001, peak);
            return lerp(c, compressed.xxx, 1.0 - rcp(1.0 + .379 * (peak - compressed)));
        }

        float3 Encode(float3 c)
        {
            float3 curved = 1.055 * pow(max(0.0, c), 1.0 / 2.4) - .055;
            return lerp(12.92 * c, curved, step(.0031308, c));
        }

        float4 Resolve(v2f_img i) : SV_Target
        {
            float2 uv = i.uv;
            float2 stepUV = _MainTex_TexelSize.xy;
            float3 linearRGB;
            if (_Scale < 1.5) linearRGB = SampleAt(uv);
            else if (_Scale < 2.5) linearRGB = Neighbours(uv, stepUV * .5);
            else
            {
                linearRGB = 0;
                [unroll] for (int j = -1; j <= 1; j++)
                [unroll] for (int k = -1; k <= 1; k++)
                    linearRGB += SampleAt(uv + float2(j,k) * stepUV) / 9.0;
            }
            float3 bloom = tex2Dlod(_Bright, float4(uv, 0, 0)).rgb * .016
                         + tex2Dlod(_Medium, float4(uv, 0, 0)).rgb * .023
                         + tex2Dlod(_Broad, float4(uv, 0, 0)).rgb * .034;
            // Edge-aware reconstruction before the shoulder. Limit detail
            // gain to avoid halos across the waterline and the sun.
            float3 neighbourhood = Neighbours(uv, stepUV * (1.12 * _Scale));
            float3 limit = min(.055, .088 * linearRGB);
            float3 edge = clamp(.22 * (linearRGB - neighbourhood), -limit, limit);
            float3 result = Encode(Film((linearRGB + edge) * _Gain + bloom * .85));
            // Only the quantization step receives a fixed, sub-code dither.
            float grain = frac(52.982 * frac(dot(i.pos.xy, float2(.06711056, .00583715))));
            return float4(saturate(result + (grain - .5) * (.8 / 255.0)), 1);
        }
        ENDHLSL

        Pass
        {
            Name "Extract"
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex vert_img
            #pragma fragment Extract
            ENDHLSL
        }
        Pass
        {
            Name "Reduce"
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex vert_img
            #pragma fragment Reduce
            ENDHLSL
        }
        Pass
        {
            Name "Display transform"
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex vert_img
            #pragma fragment Resolve
            ENDHLSL
        }
    }
}
