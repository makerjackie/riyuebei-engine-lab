// SPDX-License-Identifier: MIT
shader_type spatial;
render_mode unshaded, cull_disabled, fog_disabled;

// Both the vertex displacement and the optical normals are driven by the
// absolute seconds in shots.json. A partial job starts on the same wave.
uniform float seconds;
uniform float mean_level = -2.35;
uniform float mesh_scale = 90.0;
uniform float sky_gain;
uniform float extinction;
uniform float night;
uniform vec3 air_color;
uniform vec3 sun_direction;
uniform vec3 sun_lambert;
uniform sampler2D panorama : filter_linear_mipmap, repeat_enable;
uniform sampler2D mirror_image : filter_linear, repeat_disable;
uniform sampler2D scene_depth : hint_depth_texture, filter_nearest, repeat_disable;
uniform bool mirror_enabled;
uniform vec3 mirror_right;
uniform vec3 mirror_up;
uniform vec3 mirror_forward;
uniform vec2 mirror_focal;
uniform float mirror_recover;
varying vec3 location_m;

vec3 wave(vec2 p, vec2 dir, float period_m, float amplitude, float angle) {
    float k = TAU / period_m;
    float phase = k * dot(p, dir) - seconds * sqrt(9.806 * k) + angle;
    return vec3(amplitude * sin(phase), amplitude * k * dir * cos(phase));
}

vec3 swell(vec2 p) {
    // A loose directional band, spread by refraction around the headland.
    // Bending the phase fronts avoids an infinite train of parallel stripes.
    float cross_sea = sin(dot(p, vec2(0.044, 0.079)) - 0.186 * seconds);
    float return_flow = cos(dot(p, vec2(-0.101, 0.022)) - 0.117 * seconds);
    vec2 q = p + vec2(1.54 * cross_sea, 1.75 * return_flow);
    vec3 s = wave(q, normalize(vec2(-0.82, 0.57)), 16.8, 0.041, 0.45);
    s += wave(q, normalize(vec2(-0.56, 0.83)), 12.6, 0.027, 1.19);
    s += wave(q, normalize(vec2(-0.98, 0.19)), 9.7, 0.0168, 2.07);
    s += wave(q, normalize(vec2(-0.89, -0.44)), 7.32, 0.0097, 3.79);
    s += wave(q, normalize(vec2(0.33, 0.94)), 5.27, 0.0069, 5.13);
    s += wave(q, normalize(vec2(-0.351, 0.937)), 4.02, 0.0062, 0.72);
    s += wave(q, normalize(vec2(-0.972, -0.235)), 3.62, 0.0054, 5.5);
    s += wave(q, normalize(vec2(-0.673, 0.739)), 2.79, 0.0041, 2.63);
    return s;
}

void vertex() {
    // The unit grid expands continuously: a dense foreground and one simple
    // horizon without skirts, tile boundaries, interpolated height maps or LOD pops.
    vec2 t = VERTEX.xz;
    vec2 local = mesh_scale * t / max(vec2(0.002), 1.0 - t * t);
    vec2 point = local + MODEL_MATRIX[3].xz;
    float height = swell(point).x;
    VERTEX = vec3(local.x, height, local.y);
    location_m = vec3(point.x, mean_level + height, point.y);
}

float wind(vec2 p, vec2 dir, float wavelength, float step_m, float phase) {
    // Damp high frequencies with both a spatial footprint and a 30 fps
    // shutter. Frequencies that cannot be resolved broaden the solar lobe.
    float k = TAU / wavelength;
    float resolved = 1.0 - smoothstep(0.20, 0.75, step_m / wavelength);
    float omega = sqrt(9.806 * k + 0.000073 * k * k * k);
    return resolved * cos(dot(p, dir) * k - seconds * omega + phase);
}

vec2 chop(vec2 point, float step_m) {
    vec2 a = vec2(-0.8026, 0.5965);
    vec2 b = vec2(-0.9993, 0.037);
    vec2 c = vec2(-0.369, 0.9294);
    vec2 d = vec2(0.218, 0.976);
    vec2 e = vec2(-0.961, -0.276);
    float gust = sin(dot(point, vec2(0.22, 0.17)) - 0.71 * seconds);
    float eddy = cos(dot(point, vec2(-0.46, 0.23)) - 0.15 * seconds);
    vec2 p = point + vec2(gust, eddy) * 0.69;
    vec2 h = a * (0.018 * wind(p, a, 2.17, step_m, 0.3));
    h += b * (0.015 * wind(p, b, 1.41, step_m, 5.6));
    h += c * (0.017 * wind(p, c, 0.921, step_m, 3.1));
    h += d * (0.014 * wind(p, d, 0.677, step_m, 0.8));
    h += e * (0.019 * wind(p, e, 0.457, step_m, 2.9));
    h += a * (0.021 * wind(p, a, 0.351, step_m, 5.8));
    h += b * (0.016 * wind(p, b, 0.263, step_m, 1.8));
    h += c * (0.016 * wind(p, c, 0.189, step_m, 4.8));
    h += e * (0.017 * wind(p, e, 0.119, step_m, 0.6));
    h += d * (0.015 * wind(p, d, 0.083, step_m, 1.1));
    return h * (0.86 + 0.16 * gust + 0.14 * eddy);
}

vec3 reflected_scene(vec3 ray, vec3 still_ray, float lod) {
    vec3 d = normalize(mix(still_ray, ray, 0.31));
    d.y = max(d.y, 0.0006);
    d = normalize(d);
    vec2 coord = vec2(dot(mirror_right, d), -dot(mirror_up, d));
    vec2 uv = 0.5 + mirror_focal * coord / max(dot(mirror_forward, d), 0.001);
    float margin = 0.5 - max(abs(uv.x - 0.5), abs(uv.y - 0.5));
    // A downward micro-normal cannot reflect the cloudy sky below the sea.
    vec2 st = vec2(0.5 + atan(d.z, d.x) / TAU, 0.5 - asin(d.y) / PI);
    vec3 cloud = textureLod(panorama, st, lod).rgb * sky_gain;
    if (!mirror_enabled || margin <= 0.0) { return cloud; }
    vec2 texel = vec2(0.76, 1.21) * lod / vec2(textureSize(mirror_image, 0));
    vec3 reflected = textureLod(mirror_image, uv, 0.0).rgb * 0.46;
    reflected += textureLod(mirror_image, uv + texel, 0.0).rgb * 0.135;
    reflected += textureLod(mirror_image, uv - texel, 0.0).rgb * 0.135;
    texel.x *= -1.0;
    reflected += textureLod(mirror_image, uv + texel, 0.0).rgb * 0.135;
    reflected += textureLod(mirror_image, uv - texel, 0.0).rgb * 0.135;
    reflected *= mirror_recover;
    return mix(cloud, reflected, smoothstep(0.0, 0.031, margin));
}

void fragment() {
    vec3 view_ray = normalize(CAMERA_POSITION_WORLD - location_m);
    float range_m = length(CAMERA_POSITION_WORLD - location_m);
    vec2 plan = location_m.xz;
    vec2 footprint = fwidth(plan);
    // Match the filter to the projected area of a water pixel. Only
    // using the long axis erased the ripples at grazing incidence.
    vec2 dx = dFdx(plan);
    vec2 dy = dFdy(plan);
    float area = sqrt(abs(dx.x * dy.y - dx.y * dy.x));
    float mpp = max(0.0008, min(0.35 * length(footprint), 0.75 * area));
    vec3 swell_sample = swell(plan);
    vec2 low = swell_sample.yz * (1.0 - smoothstep(0.71, 4.1, mpp));
    vec2 slope = low + chop(plan, mpp);
    vec3 n = normalize(vec3(-slope.x, 1.0, -slope.y));
    float facing = clamp(dot(n, view_ray), 0.02, 1.0);
    vec3 reflected = reflect(-view_ray, n);
    vec3 still_ray = reflect(-view_ray, vec3(0.0, 1.0, 0.0));
    float resolved = 1.0 - smoothstep(0.055, 0.72, mpp);
    float transmission = exp(-range_m * extinction);
    float f = 0.021 + 0.979 * pow(1.0 - facing, 5.0);
    vec3 light = reflected_scene(reflected, still_ray, 0.9 + 1.36 * (1.0 - resolved));
    // Sub-pixel ripples disperse the image of the solar disc. Direct glints
    // below restore its narrow specular path rather than counting it twice.
    light /= 1.0 + 0.237 * dot(light, vec3(0.213, 0.715, 0.072));

    // The raw depth contains only opaque geometry at this stage. Forward+
    // uses reversed Vulkan depth (zero is far), and the surface and object
    // must both be measured along the viewing ray at grazing angles.
    float raw = textureLod(scene_depth, SCREEN_UV, 0.0).r;
    vec4 hit = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, raw, 1.0);
    float thickness = max(0.0, length(hit.xyz) / max(0.000001, hit.w) - range_m);
    float shallow = exp(-thickness * 0.53);
    float sun_up = max(0.0, dot(n, sun_direction));
    vec3 bed = mix(vec3(0.009, 0.042, 0.058), vec3(0.049, 0.153, 0.160), shallow);
    bed *= (1.0 - 0.858 * night) * (0.743 + 0.33 * sun_up + 0.91 * swell_sample.x);
    bed *= 0.8 + 0.22 * min(sky_gain, 1.0);
    // Variation over the broad face of the bay, tied to surface position.
    float flow = sin(dot(plan, vec2(0.053, 0.021)) + cos(plan.y * 0.047));
    bed *= vec3(1.0) + vec3(0.13, 0.075, -0.023) * flow;
    vec3 body = mix(bed, light, f);
    // Direct irradiance is specified as linear Lambert reflectance on white.
    // This GGX highlight is in addition to broad, blurred sky reflections.
    vec3 half_ray = normalize(sun_direction + view_ray);
    float nh = max(dot(n, half_ray), 0.0);
    float vh = max(dot(view_ray, half_ray), 0.0);
    float a2 = mix(0.00085, 0.00024, resolved);
    float den = nh * nh * (a2 - 1.0) + 1.0;
    float fresnel = 0.021 + 0.979 * pow(1.0 - vh, 5.0);
    float glint = a2 * fresnel / (den * den * 4.0 * max(facing, 0.14));
    glint *= smoothstep(0.0, 0.064, sun_up) * smoothstep(-0.012, 0.026, sun_direction.y);
    body += sun_lambert * (glint / (1.0 + 0.175 * glint)) * 0.413;

    // A narrow tide boundary at real intersections, never whitecaps in open water.
    float broken = smoothstep(-0.041, 0.083, slope.x + swell_sample.x + slope.y);
    float foam = (1.0 - smoothstep(0.041, 0.38 + broken * 0.24, thickness)) * broken;
    foam *= (1.0 - smoothstep(90.0, 490.0, range_m));
    body = mix(body, vec3(0.57, 0.673, 0.69) * (1.0 - night * 0.85), foam * 0.55);
    ALBEDO = mix(air_color, body, transmission);
}
