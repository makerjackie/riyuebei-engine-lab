// SPDX-License-Identifier: MIT
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform int effect;
uniform int survey_id;
uniform bool fitted = false;
uniform vec3 albedo_tint = vec3(1.0);
uniform vec3 glow_color = vec3(0.0);
uniform float rough = 0.6;
uniform float metal = 0.0;
uniform float opacity = 1.0;
uniform float cutoff = 0.0;
uniform float warmth = 0.0;
uniform bool mapped = false;
uniform sampler2D base_map : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D panorama : filter_linear_mipmap, repeat_enable;
uniform float sky_gain = 1.0;

varying vec3 location_m;
varying vec3 dye;

void vertex() {
    location_m = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    dye = COLOR.rgb * COLOR.rgb;
}

float grain(vec2 v) {
    vec3 a = fract(v.xyx * vec3(0.1031, 0.1057, 0.0973));
    a += dot(a, a.zyx + 31.53);
    return fract(a.x * (a.y + a.z));
}

float fleck(vec2 coord) {
    vec2 k = floor(coord);
    vec2 f = fract(coord);
    vec2 w = f * f * (3.0 - 2.0 * f);
    float a = mix(grain(k), grain(k + vec2(1.0, 0.0)), w.x);
    float b = mix(grain(k + vec2(0.0, 1.0)), grain(k + vec2(1.0)), w.x);
    return mix(a, b, w.y);
}

// Width is the full joint width relative to one repeat. Conserve its
// projected area when it gets narrower than a pixel.
float strip(float phase, float width, float span) {
    float footprint = max(span, 0.00001);
    float d = 0.5 - abs(fract(phase) - 0.5);
    float core = clamp((width * 0.5 + footprint * 0.5 - d) / footprint, 0.0, 1.0);
    return mix(min(core, width / footprint), width, smoothstep(0.31, 1.0, footprint));
}

float grout(float phase, float width) {
    return strip(phase, width, fwidth(phase));
}

// Translate the view ray through a shallow cavity in the local tangent
// frame. Evaluate the screen footprint *before* this differential offset.
vec2 cavity(vec2 st, vec3 position, vec3 eye, vec3 normal, float depth) {
    vec3 a = dFdx(position);
    vec3 b = dFdy(position);
    vec3 pa = cross(b, normal);
    vec3 pb = cross(normal, a);
    float denom = dot(pa, a);
    vec2 through = -vec2(dot(pa, eye), dot(pb, eye));
    through *= sign(denom) * depth / (max(0.0000001, abs(denom)) * max(0.23, dot(normal, eye)));
    return clamp(dFdx(st) * through.x + dFdy(st) * through.y, vec2(-0.55), vec2(0.55));
}

float trellis(vec2 crosses, float width, vec2 footprint) {
    return max(strip(crosses.x, width, footprint.x), strip(crosses.y, width, footprint.y));
}

// Diffuse spill around each curved screen. Use its apparent area and
// the receiving surface orientation. A small sky term carries some
// light round the back of the fascia, independent of the observer.
float shell_spill(vec3 to_light, float radius, vec3 normal) {
    float d2 = dot(to_light, to_light) + 0.0001;
    float r2 = radius * radius;
    float cosine = clamp(dot(normal, to_light) * inversesqrt(d2), 0.0, 1.0);
    return (0.31 + 0.69 * cosine) * r2 / (r2 + d2);
}

// Differential bump mapping for the surveyed meshes: there are no baked
// tangents. Recover the local height gradient in the actual surface plane.
vec3 relief_normal(vec3 world, vec3 surface, float height) {
    vec3 left = dFdx(world);
    vec3 up = dFdy(world);
    vec3 a = cross(up, surface);
    vec3 b = cross(surface, left);
    float cell = dot(left, a);
    vec3 gradient = sign(cell) * (dFdx(height) * a + dFdy(height) * b);
    gradient /= max(0.00000001, abs(cell));
    return normalize(surface - gradient / max(1.0, 8.0 * length(gradient)));
}

vec3 sky_color(vec3 d, float lod) {
    vec2 st = vec2(0.5 + atan(d.z, d.x) / TAU, 0.5 - asin(clamp(d.y, -1.0, 1.0)) / PI);
    return textureLod(panorama, st, lod).rgb * sky_gain;
}

void fragment() {
    // The auxiliary camera is reflected below the mean water level.
    // Do not let submerged foundations cover the reflected skyline.
    if (CAMERA_POSITION_WORLD.y < -2.36 && location_m.y < -2.36) {
        discard;
    }
    vec4 texel = vec4(1.0);
    if (mapped) {
        texel = texture(base_map, vec2(UV.x, 1.0 - UV.y));
        if (texel.a < cutoff) { discard; }
    }
    vec3 paint = dye * albedo_tint * texel.rgb;
    vec3 radiance = glow_color * warmth;
    float matte = rough;
    float conductor = metal;
    float alpha_value = opacity * texel.a;
    float occlusion = 1.0;
    vec3 n = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
    vec3 view_ray = normalize(CAMERA_POSITION_WORLD - location_m);
    float incidence = clamp(dot(n, view_ray), 0.0, 1.0);
    float fresnel = pow(1.0 - incidence, 5.0);
    vec2 plan = location_m.xz;
    float height_m = location_m.y;
    float distance_m = length(CAMERA_POSITION_WORLD - location_m);

    if (effect == 1 || effect == 2) {
        // The survey unwraps each curved side in metres from its own pole.
        vec2 p = vec2(UV.x, abs(UV.y));
        float radius = (effect == 1) ? 49.5 : 32.4;
        float rise = (effect == 1) ? 81.68 : 51.68;
        float level = clamp((height_m - 8.32) / rise, 0.0, 1.0);
        vec2 fan = vec2(atan(p.x, p.y) * 43.2, length(p) / 1.16);
        float joint_u = grout(fan.x, 0.022);
        float joint_v = grout(fan.y, 0.026);
        float groove = max(joint_u, joint_v);
        float tie = max(grout(fan.x * 0.5, 0.024), grout(fan.y / 3.0, 0.021));
        float hem = max(grout(fan.x + 0.014, 0.005), grout(fan.y + 0.017, 0.008));
        float cover = (UV.y < 0.0) ? 0.947 : 1.0;
        float panel = grain(floor(fan) + radius * 0.053);
        float sheen = grain(floor(fan) + vec2(14.0, 3.0));
        float streak = fleck(p * vec2(2.4, 0.33)) - 0.5;
        float dx = smoothstep(0.34, 1.3, max(fwidth(fan.x), fwidth(fan.y)));
        panel = mix(panel, 0.5, dx);
        sheen = mix(sheen, 0.5, dx);
        vec2 pattern = p / 0.054;
        float density = max(fwidth(pattern.x), fwidth(pattern.y));
        float filter_size = clamp(density * 0.49, 0.007, 0.44);
        float hole_distance = length(fract(pattern) - 0.5);
        float drilled = 1.0 - smoothstep(0.225 - filter_size, 0.225 + filter_size, hole_distance);
        float openings = mix(drilled, 0.16, smoothstep(0.21, 0.86, density));
        vec2 truss = vec2(fan.x * 0.47 + fan.y * 0.342, fan.x * 0.47 - fan.y * 0.342);
        vec2 footprint = fwidth(truss);
        vec2 frame_shift = cavity(truss, location_m, view_ray, n, 0.22);
        vec2 braces = truss + frame_shift;
        float tubes = trellis(braces, 0.055, footprint);
        float struts = trellis(braces + frame_shift * 0.49, 0.046, footprint);
        float halo = trellis(braces, 0.115, footprint);
        float lattice = 0.67 * tubes + 0.16 * halo + 0.17 * struts;
        float veil = 1.0 - openings * 0.956;
        float shell = (0.943 + 0.112 * panel + 0.044 * streak) * cover;
        paint *= shell * veil * (1.0 - 0.49 * groove + 0.059 * hem - 0.228 * tie);
        paint *= mix(vec3(0.988, 0.997, 1.019), vec3(0.662, 0.667, 0.813), warmth * level);
        paint *= 1.0 - (0.212 + 0.27 * warmth) * lattice;
        matte = clamp(rough + 0.089 * (sheen - 0.5) + 0.074 * openings, 0.31, 0.63);
        occlusion = 1.0 - 0.19 * groove - 0.23 * lattice;

        // Illuminated screen and inner frame are distinct. The ribs occlude
        // the lantern; the more opaque low panels carry the amber uplight.
        float strut = cos(fan.x * 2.15 + 0.46 * sin(fan.y * 0.47));
        float base_light = exp(-4.76 * level) / (1.0 + 0.31 * exp(-9.0 * level));
        float wash = 0.026 + 3.10 * base_light * (0.928 + 0.072 * strut);
        float evening = (1.0 - 0.535 * lattice) * (1.0 - 0.505 * groove - 0.265 * tie);
        vec3 light_hue = mix(vec3(1.0, 0.812, 0.721), vec3(0.467, 0.626, 1.0), level);
        float room = openings * (0.061 + 0.083 * level + 0.049 * sheen);
        radiance += warmth * light_hue * evening * (wash + room) * shell;
    } else if (effect == 3) {
        paint *= 0.85;
        float foot = exp(-max(0.0, height_m - 8.32) * 0.054);
        radiance += vec3(1.0, 0.55, 0.246) * warmth * (0.055 + foot * 0.14);
    } else if (effect == 4 || effect == 15 || effect == 22 || effect == 33) {
        // Native filtered sky specular plus sharper grazing reflections.
        // These are world directions, not a texture attached to the camera.
        vec3 reflected = reflect(-view_ray, n);
        vec3 sky = sky_color(reflected, clamp(1.1 + rough * 4.1, 1.4, 4.6));
        float horizon = smoothstep(-0.08, 0.21, reflected.y);
        vec3 veil = sky * (0.057 + 0.19 * fresnel) * (0.18 + horizon * 0.82);
        matte = clamp(rough, 0.094, 0.24);
        conductor = max(metal, 0.18);
        alpha_value = mix(alpha_value, texel.a, 0.06 + fresnel * 0.55);
        float uprights = grout(UV.x, 0.047);
        float sill = grout(UV.y, 0.056);
        float mullion = 1.0 - 0.76 * max(uprights, sill);
        vec3 amber = vec3(1.0, 0.617, 0.319);
        if (effect == 4) {
            // The perforated veil and its recessed luminous backing are
            // different meshes. The inner lighting follows the actual tiers.
            vec2 inner = UV + cavity(UV, location_m, view_ray, n, 0.39);
            float room = grain(floor(vec2(inner.x * 0.5, inner.y * 0.25)));
            float floor_plate = strip(inner.y * 0.25 - 0.253, 0.204, fwidth(UV.y) * 0.25);
            float slot = strip(inner.y * 0.25 - 0.416, 0.047, fwidth(UV.y) * 0.25);
            float fins = strip(inner.x * 6.0, 0.236, fwidth(UV.x) * 6.0);
            float plate = fitted ? 0.31 : 0.83;
            float inside = (0.52 + 1.02 * room) * (1.0 - plate * floor_plate + 0.46 * slot);
            float luminous = inside * mullion * (1.0 - fins * 0.51);
            float layer = (opacity < 0.99) ? 0.34 : 0.57;
            paint *= mix(vec3(0.098, 0.189, 0.255), vec3(0.387, 0.49, 0.533), inside * 0.58);
            paint *= mullion;
            radiance = (radiance + amber * layer * warmth) * luminous;
        } else if (effect == 15) {
            // Across the 21 m glazed link there are two perimeter channels,
            // narrow ribs and a lowered strip of glazing over the gallery.
            float edge = min(abs(UV.x), abs(21.0 - UV.x));
            float channel = grout((edge - 0.36) / 28.0, 0.0071);
            float pool = exp(-edge * 1.29);
            float internal = abs(UV.x - 10.5);
            float clear = 1.0 - smoothstep(2.24, 2.55, internal);
            float spine = grout((internal - 2.4) / 19.0, 0.0052);
            float rib = max(grout(UV.x * 0.5, 0.065), grout(UV.y * 0.334, 0.011));
            float frit = grout(UV.y * 5.15, 0.351);
            float pane = (0.74 + 0.22 * grain(floor(UV * 0.5))) * (1.0 - clear * 0.32);
            paint *= vec3(0.68, 0.687, 0.75) * pane * (1.0 - 0.36 * rib + frit * 0.25);
            radiance *= 0.66 * pane * (1.0 - rib * 0.41);
            float stripe = fitted ? 0.0 : channel * 2.6;
            radiance += vec3(1.0, 0.805, 0.604) * warmth * (pool * 0.34 + stripe + spine * 0.54);
        } else {
            // Keep the transparent shop fronts clear enough to see their
            // modeled counters; light the opaque back wall through a grid.
            float storefront = (height_m < 4.2) ? 1.0 : 0.58;
            float show = grain(floor(vec2(UV.x / 6.3, height_m * 0.24)));
            float swing = 0.499 + 1.56 * show;
            float cove = exp(-abs(height_m - 3.02) * 5.4);
            float foot = exp(-abs(height_m) * 1.44);
            float curtain = 1.0 - 0.64 * max(grout(UV.x / 1.44, 0.031), grout(height_m / 3.35, 0.043));
            paint *= vec3(0.57, 0.596, 0.607) * curtain;
            radiance *= swing * storefront * (0.75 + 0.64 * cove - 0.24 * foot) * curtain;
            radiance += vec3(1.0, 0.454, 0.153) * (0.033 + 0.079 * cove) * warmth * curtain;
        }
        radiance = radiance * (1.0 - fresnel * 0.48) + veil;
    } else if (effect == 5 || effect == 16) {
        float cloud = fleck(plan * 0.081) - 0.5;
        float local = fleck(plan * 0.89) - 0.5;
        float swale = fleck(plan * vec2(0.197, 0.28)) - 0.5;
        vec3 grass = mix(vec3(0.85, 1.13, 0.99), vec3(1.01, 1.029, 0.79), swale + 0.5);
        paint *= (1.0 + 0.27 * cloud + 0.135 * local + 0.115 * swale) * grass;
        matte = max(rough, 0.76);
    } else if (effect == 6 || effect == 9) {
        vec2 st = plan;
        if (abs(n.y) < 0.69) {
            st = vec2(abs(n.x) > abs(n.z) ? plan.y : plan.x, height_m);
        }
        bool timber = (effect == 9);
        vec2 slabs = timber ? st / vec2(0.152, 2.44) : st / vec2(0.91, 0.61);
        slabs.y += floor(slabs.x) * (timber ? 0.35 : 0.5);
        float seams = max(grout(slabs.x, timber ? 0.021 : 0.006), grout(slabs.y, 0.007));
        float patches = grain(floor(slabs));
        float grain_fade = 1.0 - smoothstep(46.0, 178.0, distance_m);
        float relief = fleck(st * (timber ? vec2(91.0, 1.74) : vec2(19.0))) - 0.5;
        float tone = (0.944 + patches * 0.098 + relief * grain_fade * 0.08);
        float luminance = dot(texel.rgb, vec3(0.213, 0.715, 0.072));
        float variation = fleck(st * vec2(0.282, 0.421)) - 0.5;
        float patches_aa = mix(patches, 0.5, smoothstep(0.18, 1.16, length(fwidth(st))));
        float depth = 0.0061 * luminance - 0.0013 * seams + 0.00073 * relief;
        depth += 0.0009 * patches_aa;
        vec3 rest = relief_normal(location_m, n, depth * grain_fade);
        NORMAL = normalize(mat3(VIEW_MATRIX) * rest);
        paint *= mix(1.0, tone, mapped ? 0.67 : 1.0) * (1.0 - seams * 0.52);
        paint *= 1.0 + variation * 0.097;
        matte = clamp(rough + (patches_aa - 0.5) * 0.135 + 0.12 * seams + 0.08 * variation, 0.32, 0.94);
        if (!timber && abs(n.y) > 0.8) {
            // Subtle grazing reflections on the polished public plazas.
            float damp = (0.44 + 0.36 * warmth) * (0.9 + variation * 0.27);
            matte = mix(matte, 0.34 + 0.18 * patches_aa, damp);
        }
    } else if (effect == 7 || effect == 10) {
        float scale = 1.0 - smoothstep(0.4, 2.3, length(fwidth(plan * 21.8)));
        float aggregate = (fleck(plan * 21.8) - 0.5) * scale;
        float variation = fleck(plan * 0.21) - 0.5;
        paint *= (1.0 + 0.23 * aggregate + 0.095 * variation);
        matte = clamp(rough + 0.10 * aggregate + 0.034 * variation, 0.47, 0.96);
    } else if (effect == 8) {
        float salt = fleck(plan * 1.3 + height_m * 0.97);
        float damp = 1.0 - smoothstep(-2.30, -1.31, height_m + 0.31 * salt);
        paint *= (0.89 + 0.21 * salt) * mix(vec3(1.0), vec3(0.33, 0.418, 0.34), damp);
        matte = mix(rough, 0.33, damp);
    } else if (effect == 12 || effect == 24) {
        float halo = 0.012 + 0.029 * (1.0 - incidence);
        radiance += paint * halo * (1.0 - 0.83 * warmth);
        matte = max(rough, 0.68);
    } else if (effect == 13) {
        float folded = grout(UV.x / 0.54, 0.012);
        paint *= 1.0 - 0.25 * folded;
        matte = clamp(rough + folded * 0.15, 0.24, 0.92);
    } else if (effect == 18 && abs(n.y) < 0.63) {
        // Six real window bays per repeat. Pixel coverage converges on the
        // expected energy of occupied rooms instead of sparkling on pan.
        vec2 cells = UV * 6.0;
        vec2 grid = floor(cells);
        vec2 pixel = max(fwidth(cells), vec2(0.001));
        float footprint = max(pixel.x, pixel.y);
        float distant = smoothstep(0.25, 1.02, footprint);
        vec2 jamb = abs(fract(cells) - 0.5);
        vec2 aperture = vec2(0.334, 0.311);
        vec2 pane = 1.0 - smoothstep(aperture - pixel * 0.5, aperture + pixel * 0.5, jamb);
        // Vary the office lights by facade, then group adjacent panes.
        // Otherwise repetitions in the same atlas light up in lockstep.
        float facade = floor(dot(n.xz, plan) * 0.16 + 0.37);
        vec2 office = floor(grid / vec2(2.0, 1.0)) + vec2(facade, 13.4);
        float occupied = step(0.73, grain(office));
        float lamp = 0.065 + 0.421 * grain(grid + vec2(0.23, 0.63));
        vec3 ochre = vec3(1.0, 0.662, 0.337);
        vec3 white = vec3(0.712, 0.802, 1.0);
        vec3 hue = mix(ochre, white, step(0.61, grain(grid.yx + 43.1)));
        vec3 room = hue * lamp * occupied * pane.x * pane.y;
        vec3 mean = mix(ochre, white, 0.39) * 0.2755 * 0.27 * 4.0 * aperture.x * aperture.y;
        paint *= mix(1.0, 0.55, warmth);
        radiance += warmth * mix(room, mean, distant);
    } else if (effect == 20) {
        float canopy = fleck(plan / 32.1) * 0.12 + fleck(plan / 117.0) * 0.18;
        paint *= vec3(0.936, 0.997, 0.974) * (0.81 + canopy + 0.07 * smoothstep(0.0, 220.0, height_m));
        matte = max(matte, 0.82);
    }
    if (warmth > 0.0) {
        // Use the physical trims and lens banks of the stage. No projected
        // outlines: the parapet, trusses, columns and fascia occlude each other.
        vec3 ivory = vec3(1.0, 0.861, 0.683);
        float dimmer = smoothstep(0.04, 0.89, warmth);
        if (!fitted && survey_id == 21) {
            float coping = smoothstep(4.3, 7.1, height_m);
            float lens = 0.21 + 0.79 * smoothstep(-0.23, 0.26, n.y);
            radiance += ivory * (1.38 * dimmer * lens * coping);
        } else if (!fitted && survey_id == 29) {
            float lens = 1.0 - 0.31 * max(grout(4.0 * UV.x, 0.094), grout(3.0 * UV.y, 0.107));
            radiance += vec3(0.878, 0.903, 1.0) * dimmer * lens * 3.6;
        } else if (!fitted && survey_id == 26) {
            radiance += ivory * 0.23 * dimmer * smoothstep(0.12, 0.9, UV.y);
        } else if (!fitted && survey_id == 110) {
            float reveal = max(grout(UV.x / 16.0, 0.011), grout(UV.y / 5.0, 0.012));
            radiance += ivory * dimmer * (0.064 + reveal * 0.55);
        } else if (survey_id == 68) {
            radiance += ivory * 1.31 * dimmer;
        } else if (survey_id == 190) {
            radiance += paint * 0.49 * dimmer;
        } else if (survey_id == 209 || (effect == 11 && survey_id < 4200)) {
            radiance *= 1.49;
        }
        if (survey_id < 4300 && survey_id >= 4200 && effect == 0) {
            radiance += vec3(0.018, 0.013, 0.009) * dimmer * paint;
        }
        // Close, low receivers only. The lens meshes still provide the
        // sharp lights. This approximates broad indirect illumination and
        // leaves the unlit headlands and sea at their environmental values.
        if (warmth > 0.76 && survey_id < 235 && height_m < 22.0) {
            float sun = shell_spill(vec3(15.9, 30.2, -51.3) - location_m, 45.8, n);
            float moon = shell_spill(vec3(-61.5, 21.7, 5.3) - location_m, 29.8, n);
            float spread = (0.736 + 1.17 * (sun + moon)) * smoothstep(0.76, 0.99, warmth);
            float receiver = (0.212 + 0.788 * smoothstep(0.1, 2.55, height_m));
            receiver *= 1.0 - smoothstep(14.0, 22.0, height_m);
            vec3 response = 0.583 + 0.89 * sqrt(max(paint, vec3(0.0)));
            vec3 chroma = mix(vec3(0.0099, 0.014, 0.0231), vec3(0.0091, 0.0108, 0.0156), max(0.0, n.y));
            radiance += chroma * response * spread * receiver * occlusion;
        }
    }
    ALBEDO = max(paint, vec3(0.0));
    METALLIC = clamp(conductor, 0.0, 1.0);
    ROUGHNESS = clamp(matte, 0.045, 1.0);
    AO = occlusion;
    EMISSION = max(radiance, vec3(0.0));
    /* GLASS_ALPHA */
}
