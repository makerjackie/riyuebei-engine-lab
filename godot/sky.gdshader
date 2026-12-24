// SPDX-License-Identifier: MIT
shader_type sky;

uniform sampler2D panorama : filter_linear_mipmap, repeat_enable;
uniform float sky_gain = 1.0;
uniform vec3 air_color;

void sky() {
    vec3 d = normalize(EYEDIR);
    vec2 st = vec2(0.5 + atan(d.z, d.x) / TAU,
                   0.5 - asin(clamp(d.y, -1.0, 1.0)) / PI);
    // Data starts at the north pole on row zero. Never blend antipodal texels.
    vec2 size = vec2(textureSize(panorama, 0));
    st.y = clamp(st.y, 0.5 / size.y, 1.0 - 0.5 / size.y);
    // The longitude seam otherwise triggers the last mip in a 2-pixel stripe.
    vec3 dome = sky_gain * textureLod(panorama, st, 0.0).rgb;
    // The far ocean tends to this same radiance. Fade just the skyline,
    // retaining the original solar disc, clouds and ground irradiance.
    COLOR = mix(air_color, dome, smoothstep(0.0001, 0.028, abs(d.y)));
}
