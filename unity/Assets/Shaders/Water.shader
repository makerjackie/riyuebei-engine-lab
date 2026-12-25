Shader "BayLab/Water"
{
    Properties { _Mirror ("Planar reflection", 2D) = "black" {} }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent-150" "RenderType" = "Transparent" }
        Pass
        {
            Tags { "LightMode" = "UniversalForward" }
            Cull Back ZWrite On
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vertex
            #pragma fragment Pixel
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #include "Lighting.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareOpaqueTexture.hlsl"

            TEXTURE2D(_Mirror);
            SAMPLER(sampler_Mirror);

            struct SurfacePoint
            {
                float4 clipPos : SV_POSITION;
                float3 position : TEXCOORD0;
                float2 original : TEXCOORD1;
            };

            // Height and analytic slopes for a deep-water gravity wave.
            // X is east; the shared south-positive Z has been reflected.
            float3 Swell(float2 p, float2 direction, float wavelength, float amplitude, float phase)
            {
                float k = 2 * PI / wavelength;
                float2 d = normalize(direction);
                float a = dot(d, p) * k - _ClockSeconds * sqrt(9.81 * k) + phase;
                float sine, cosine;
                sincos(a, sine, cosine);
                return amplitude * float3(sine, d * (k * cosine));
            }

            float3 LongWaves(float2 p)
            {
                // Small differences in depth and current bend the wave fronts.
                float2 cell = p * .024 + _ClockSeconds * float2(.012, -.007);
                float2 drift = float2(ValueNoise(cell), ValueNoise(cell + 48.17)) - .5;
                float2 q = p + drift * 11.4;
                return Swell(q, float2(-.82, -.57), 19.87, .050, 0)
                     + Swell(q, float2(-.49, -.83), 11.31, .022, 2.63)
                     + Swell(q, float2(-.97, -.07), 6.198, .009, 4.17);
            }

            SurfacePoint Vertex(float3 pointOS : POSITION)
            {
                float3 p = TransformObjectToWorld(pointOS);
                SurfacePoint o;
                o.original = p.xz;
                float fade = 1 - smoothstep(143.0, 732.0, length(pointOS.xz));
                p.y += LongWaves(p.xz).x * fade;
                o.position = p;
                o.clipPos = TransformWorldToHClip(p);
                return o;
            }

            // Analytic slope of a continuous random height field, in a
            // rotating directional basis with gravity-wave phase velocity.
            // Independent phases break up long parallel specular streaks.
            float2 Chop(float2 p, float footprint, float2 axis, float size, float amplitude, float phase)
            {
                float cutoff = 1 - smoothstep(.30, 1.33, footprint / size);
                float2 d = normalize(axis);
                float2 t = float2(-d.y, d.x);
                float2 uv = (float2(dot(p, d), .68 * dot(p, t)) -
                    float2(_ClockSeconds * sqrt(1.5613 * size), 0)) / size + phase;
                float2 cell = floor(uv);
                float2 f = frac(uv);
                float2 blend = f * f * (3 - 2 * f);
                float2 slope = f * (6 - 6 * f);
                float a = Hash21(cell);
                float b = Hash21(cell + float2(1, 0));
                float c = Hash21(cell + float2(0, 1));
                float e = Hash21(cell + 1.0);
                float2 g = slope * float2(lerp(b - a, e - c, blend.y), lerp(c - a, e - b, blend.x));
                return (d * g.x + t * (.68 * g.y)) * (amplitude * cutoff);
            }

            float2 Project(float4 homogeneous)
            {
                float4 clipPos = mul(_MirrorView, homogeneous);
                float2 uv = .5 + .5 * clipPos.xy / max(.001, clipPos.w);
                #if UNITY_UV_STARTS_AT_TOP
                    uv.y = 1 - uv.y;
                #endif
                return uv;
            }

            float3 Reflection(float3 p, float3 v, float3 n, float footprint)
            {
                float3 ray = reflect(-v, n);
                float3 flatRay = float3(-v.x, v.y, -v.z);
                float2 uv = Project(float4(p, 1));
                float2 change = Project(float4(ray, 0)) - Project(float4(flatRay, 0));
                // Choppy facets scatter near-field reflections over a shorter
                // distance than the reflected sky. Use a smooth offset limit
                // so the skyline never smears across the edge of the texture.
                float2 bend = change * rsqrt(1 + 68.0 * dot(change, change));
                uv += bend * float2(.251, .392);
                float edge = max(abs(uv.x - .5), abs(uv.y - .5));
                float mip = .24 + 1.42 * smoothstep(.12, 2.2, footprint);
                float3 planar = SAMPLE_TEXTURE2D_LOD(_Mirror, sampler_Mirror, saturate(uv), mip).rgb;
                float3 openSky = Air(normalize(float3(ray.x, max(.003, ray.y), ray.z)), mip + 1.3);
                float3 reflection = lerp(planar, openSky, smoothstep(.462, .5, edge));
                return reflection * float3(.903, .951, .974) /
                    (1 + .041 * max(reflection.r, max(reflection.g, reflection.b)));
            }

            float4 Pixel(SurfacePoint i) : SV_Target
            {
                float3 p = i.position;
                float3 toEye = GetCameraPositionWS() - p;
                float metres = max(.0001, length(toEye));
                float3 v = toEye / metres;
                float2 q = i.original;
                // A grazing pixel is elongated along the view ray. Use
                // projected area rather than its long axis to preserve
                // crosswind detail beyond a few hundred metres.
                float2 dx = ddx(q), dy = ddy(q);
                float footprint = sqrt(max(.000001, abs(dx.x * dy.y - dx.y * dy.x)));
                float2 advected = q + _ClockSeconds * float2(.32, .178);
                float waterWind = .63 + .57 * ValueNoise(advected * .042);
                float3 large = LongWaves(q);
                float2 slope = large.yz * (1 - smoothstep(2.7, 9.2, footprint));
                float2 eddy = float2(ValueNoise(advected * .18), ValueNoise(advected * .09 - 33.7)) - .5;
                float2 s = q + eddy * 1.24 + large.xx * float2(.81, -.46);
                float2 wind = Chop(s, footprint, float2(-.68, -.75), 6.31, .023, 41.36)
                            + Chop(s, footprint, float2(-.97, -.12), 3.19, .034, 86.22)
                            + Chop(s, footprint, float2(-.86, .53), 1.54, .027, 18.73)
                            + Chop(s, footprint, float2(-.25, -.97), .78, .033, 6.91)
                            + Chop(s, footprint, float2(-.66, -.82), .39, .028, 79.61)
                            + Chop(s, footprint, float2(-.99, .17), .19, .026, 47.11)
                            + Chop(s, footprint, float2(-.91, -.39), .083, .021, 91.34);
                slope += wind * waterWind;
                float3 n = normalize(float3(-slope.x, 1, -slope.y));
                float nv = saturate(dot(v, n));
                float fresnel = .0204 + .893 * FresnelPower(nv);
                float3 mirror = Reflection(p, v, n, footprint);

                float2 uv = GetNormalizedScreenSpaceUV(i.clipPos.xy);
                float viewDepth = -TransformWorldToView(p).z;
                float behind = LinearEyeDepth(SampleSceneDepth(uv), _ZBufferParams);
                float depth = max(0.0, behind - viewDepth);
                float2 bend = float2(dot(n, UNITY_MATRIX_V[0].xyz), dot(n, UNITY_MATRIX_V[1].xyz));
                float2 through = saturate(uv + bend * (.017 * saturate(depth * .33)));
                float bentDepth = LinearEyeDepth(SampleSceneDepth(through), _ZBufferParams);
                if (bentDepth < viewDepth) through = uv;
                float3 bottom = SampleSceneColor(through);
                float3 transmission = exp(-min(45.0, depth) * float3(.784, .428, .395));

                float shade = DirectShadow(p);
                float3 light = Hemisphere(float3(0, 1, 0)) +
                    _SunRadiance * (shade * saturate(_SunDirection.y) * .77);
                float3 body = float3(.013, .088, .117) * light;
                // Suspended sediment varies over tens of metres. Use world
                // coordinates so the bands remain stable through a dolly.
                float shoalTint = ValueNoise(q * .018 + eddy * .08);
                body *= lerp(float3(.73,.84,.94), float3(1.27,1.12,1.02), shoalTint);
                body *= .92 + .42 * large.x + .11 * waterWind;
                float3 colour = lerp(body, bottom, transmission);
                colour = Aerial(colour, -v, metres);
                float rough = .11 + .066 * smoothstep(.055, 1.4, footprint);
                float3 glitter = SunSpecular(n, v, _SunDirection, rough, .0204);
                colour = lerp(colour, mirror, fresnel);
                colour += min(26, glitter) * _SunRadiance * (.72 * shade * exp(-metres * _Extinction));

                float shoal = 1 - smoothstep(.055, .87, depth * max(.22, v.y));
                float froth = smoothstep(.36, .78, ValueNoise(s * 6.3 + large.x * 1.72));
                colour = lerp(colour, light * .597, shoal * froth * .43);
                return float4(max(0, colour), 1);
            }
            ENDHLSL
        }
    }
}
