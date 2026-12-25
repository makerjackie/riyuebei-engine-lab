#ifndef BAY_ATMOSPHERE
#define BAY_ATMOSPHERE
#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

TEXTURE2D(_Atmosphere);
SAMPLER(sampler_Atmosphere);
float _SkyGain, _SkyMip;
float3 _SunDirection, _SunRadiance, _Haze;
float _Evening, _Extinction, _WaterLevel, _ClockSeconds;
float4x4 _MirrorView;
float4 _Irradiance[9];

float Twilight()
{
    return smoothstep(.13, .757, _Evening);
}

// At low sun the illuminated cloud ceiling remains visible much longer
// than the lower hemisphere. Recover cooler, deeper indirect shadows.
float Afterglow()
{
    return Twilight() * (1 - smoothstep(.79, .992, _Evening));
}

float3 Air(float3 ray, float lod)
{
    float u = 0.5 + atan2(-ray.z, ray.x + 1e-8) * (0.5 / PI);
    // Scanline zero was put into the top row of a lower-left texture.
    float v = 0.5 + asin(clamp(ray.y, -1.0, 1.0)) / PI;
    float3 sky = SAMPLE_TEXTURE2D_LOD(_Atmosphere, sampler_Atmosphere, float2(u, v), lod).rgb * _SkyGain;
    float solar = pow(saturate(dot(ray, _SunDirection)), 19.0);
    float3 transmission = lerp(float3(.585, .594, .705), float3(.84, .79, .556), solar);
    float exposure = 1 - .11 * saturate(_SunRadiance.r - _SunRadiance.b);
    return sky * exposure * lerp(1, transmission, Afterglow());
}

float3 Hemisphere(float3 n)
{
    float3 c = _Irradiance[0].xyz
             + _Irradiance[1].xyz * n.x
             + _Irradiance[2].xyz * n.y
             + _Irradiance[3].xyz * n.z
             + _Irradiance[4].xyz * (n.x * n.y)
             + _Irradiance[5].xyz * (n.y * n.z)
             + _Irradiance[6].xyz * (n.z * n.x)
             + _Irradiance[7].xyz * (3.0 * n.y * n.y - 1.0)
             + _Irradiance[8].xyz * (n.x * n.x - n.z * n.z);
    float3 ambient = lerp(float3(.724, .79, .877), float3(.672, .787, .968), Twilight());
    ambient *= lerp(1, float3(.392, .484, .623), Afterglow());
    return max(c, _Irradiance[0].xyz * .095) * ambient;
}

float3 Aerial(float3 colour, float3 ray, float metres)
{
    // A clear layer over the bay; keep the original asymptotic
    // extinction beyond the skyline. Converge smoothly at the horizon.
    float depth = max(0.0, metres - 3.0);
    float optical = depth - 510.0 * (1.0 - exp(-depth / 1280.0));
    float transmit = exp(-optical * _Extinction);
    float toward = saturate(dot(ray, _SunDirection));
    float3 local = lerp(float3(.534, .598, .691), float3(.537, .623, .769), Twilight());
    local *= lerp(1, float3(.218, .316, .414), Afterglow());
    float3 scatter = _Haze * local + _SunRadiance * (.022 * toward * toward + .082 * pow(toward, 20))
        * (1 - Twilight() * .716);
    // At optical infinity the air must converge on the sky in the same
    // direction, or distant buildings become white cut-outs on dark skies.
    float distant = smoothstep(650.0, 5300.0, metres);
    if (distant > .001)
    {
        float3 horizon = Air(normalize(float3(ray.x, max(.004, ray.y), ray.z)), 1.75);
        float blend = lerp(.51, 1.0, smoothstep(2650.0, 8000.0, metres));
        scatter = lerp(scatter, horizon * blend, distant);
    }
    return lerp(scatter, colour, transmit);
}

float FresnelPower(float cosine)
{
    float a = 1.0 - saturate(cosine);
    return (a * a) * (a * a) * a;
}

float Hash21(float2 p)
{
    float3 q = frac(float3(p.x, p.y, p.x) * float3(.1031, .1030, .0973));
    q += dot(q, q.yzx + 33.33);
    return frac((q.x + q.y) * q.z);
}

float ValueNoise(float2 p)
{
    float2 k = floor(p);
    float2 t = frac(p);
    t *= t * (3.0 - 2.0 * t);
    return lerp(lerp(Hash21(k), Hash21(k + float2(1, 0)), t.x),
                lerp(Hash21(k + float2(0, 1)), Hash21(k + 1.0), t.x), t.y);
}
#endif
