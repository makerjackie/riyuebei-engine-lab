#ifndef BAY_LIGHT
#define BAY_LIGHT
#include "Atmosphere.hlsl"
#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

float4 _AccessOrigin;
float4 _AccessU[6], _AccessV[6], _AccessL[6];
float _AccessStep;
TEXTURE2D_ARRAY(_AccessHeight);
SAMPLER(sampler_AccessHeight);
TEXTURE2D(_FixtureSpill);
SAMPLER(sampler_FixtureSpill);
float2 _SpillUV;

float Visibility(float3 position, float3 normal)
{
    float3 p = position - _AccessOrigin.xyz;
    float bounds = saturate((233.0 - max(abs(p.x), abs(p.z))) * .029);
    if (bounds <= 0) return 1;
    p += normal * .19;
    float total = .19;
    float hidden = 0;
    [unroll] for (uint j = 0; j < 6; j++)
    {
        float facing = saturate(dot(_AccessL[j].xyz, normal));
        float2 uv = .5 + float2(dot(p, _AccessU[j].xyz), dot(p, _AccessV[j].xyz)) * _AccessOrigin.w;
        float expected = dot(p, _AccessL[j].xyz);
        float2 valid = step(abs(uv - .5), .497);
        float w = facing * valid.x * valid.y;
        total += w;
        if (w > .005)
        {
            float block = 0;
            [unroll] for (uint k = 0; k < 4; k++)
            {
                float2 offset = float2((k & 1) ? 1 : -1, (k & 2) ? 1 : -1);
                float h = SAMPLE_TEXTURE2D_ARRAY_LOD(_AccessHeight, sampler_AccessHeight,
                    uv + offset * (_AccessStep * .73), j, 0).r;
                float excess = max(0, h - expected - .13);
                block += smoothstep(0, .52, excess) * (.42 + .58 * exp(-.074 * excess));
            }
            hidden += w * .25 * block;
        }
    }
    return saturate(1.0 - bounds * .86 * hidden / total);
}

float3 LampBounce(float3 position, float3 normal)
{
    float2 uv = position.xz * _SpillUV.x + _SpillUV.y;
    if (max(abs(uv.x - .5), abs(uv.y - .5)) > .495 || _Evening < .001) return 0;
    float4 cell = SAMPLE_TEXTURE2D_LOD(_FixtureSpill, sampler_FixtureSpill, uv, .6);
    float dz = cell.a - position.y;
    float vertical = exp(-max(abs(dz - 1.65) - 1.6, 0.0) * .41);
    return cell.rgb * (_Evening * vertical * (.75 + .45 * saturate(normal.y)));
}

// Smith-correlated visibility and GGX. The stage's sun energy already
// includes the inverse pi of a Lambert diffuser.
float3 SunSpecular(float3 n, float3 v, float3 l, float rough, float3 f0)
{
    float3 h = SafeNormalize(v + l);
    float nh = saturate(dot(n, h)), nv = max(.012, saturate(dot(n, v)));
    float nl = saturate(dot(n, l)), vh = saturate(dot(v, h));
    float a = max(.013, rough * rough);
    float a2 = a * a;
    float d = nh * nh * (a2 - 1.0) + 1.0;
    float ggx = a2 / max(1e-8, d * d);
    float smith = .5 / max(.001, nl * sqrt(nv * nv * (1.0 - a2) + a2)
                                       + nv * sqrt(nl * nl * (1.0 - a2) + a2));
    return (f0 + (1.0 - f0) * FresnelPower(vh)) * (ggx * smith * nl);
}

float DirectShadow(float3 position)
{
    float4 coord = TransformWorldToShadowCoord(position);
    float direct = MainLightRealtimeShadow(coord);
    return lerp(direct, 1, GetMainLightShadowFade(position));
}

float3 SpecularSky(float3 n, float3 v, float3 f0, float rough)
{
    float3 r = reflect(-v, n);
    float nv = saturate(dot(n, v));
    float3 fresnel = f0 + (max(1.0 - rough, f0) - f0) * FresnelPower(nv);
    float lod = min(_SkyMip, max(0, _SkyMip - 2.8 + 2.0 * log2(max(.0625, rough))));
    // Integrate the horizon across the angular width of the specular
    // lobe. A hard environment split would draw a dark line on the shell.
    float width = .056 + 1.81 * rough * rough;
    float3 upper = normalize(float3(r.x, max(r.y, width * .29), r.z));
    float3 sky = Air(upper, lod);
    float3 ground = Hemisphere(float3(0, -1, 0)) * .81;
    float3 glossy = lerp(ground, sky, smoothstep(-width, 1.13 * width, r.y));
    glossy *= lerp(1, float3(.54, .655, .816), Afterglow());
    return fresnel * lerp(min(glossy, 12.0), Hemisphere(n), rough * rough);
}
#endif
