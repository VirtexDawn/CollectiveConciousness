from __future__ import annotations

SHADOW_MAP_SIZE = 512

SKYBOX_VERT_SHADER = """
#version 330
in vec2 in_pos;
in vec2 in_uv;
out vec2 v_uv;
void main() {
    gl_Position = vec4(in_pos, 0.9999, 1.0);
    v_uv = in_uv;
}
"""

SKYBOX_FRAG_SHADER = """
#version 330
uniform vec3 u_sky_top;
uniform vec3 u_sky_horizon;
uniform vec3 u_fog_color;
uniform float u_pitch_rad;
uniform float u_tan_half_fov;
uniform float u_aspect;
uniform float u_cam_x;
uniform float u_time;
in vec2 v_uv;
out vec4 f_color;
float hash21(vec2 p) {
    p = fract(p * vec2(127.1, 311.7));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}
void main() {
    vec2 ndc = v_uv * 2.0 - 1.0;
    vec3 ray_view = normalize(vec3(ndc.x * u_tan_half_fov * u_aspect, ndc.y * u_tan_half_fov, -1.0));
    float cp = cos(u_pitch_rad);
    float sp = sin(u_pitch_rad);
    vec3 ray_world = normalize(vec3(
        ray_view.x,
        ray_view.y * cp + ray_view.z * sp,
        -ray_view.y * sp + ray_view.z * cp
    ));
    vec3 col;
    if (ray_world.y >= 0.0) {
        float h = pow(clamp(ray_world.y * 1.45, 0.0, 1.0), 0.68);
        col = mix(u_sky_horizon, u_sky_top, h);
        vec2 sky_uv = vec2(ray_world.x * 18.0 + u_cam_x * 0.18, ray_world.y * 18.0);
        vec2 cell = floor(sky_uv);
        vec2 local = fract(sky_uv) - 0.5;
        float rnd = hash21(cell);
        if (rnd > 0.86 && ray_world.y > 0.06) {
            vec2 jitter = (vec2(hash21(cell + 1.3), hash21(cell + 7.1)) - 0.5) * 0.65;
            float d = length(local - jitter);
            float star_core = smoothstep(0.11, 0.01, d);
            float twinkle = 0.45 + 0.55 * sin(u_time * (2.0 + rnd * 4.5) + rnd * 40.0);
            float sky_mask = smoothstep(0.06, 0.28, ray_world.y);
            col += vec3(0.98, 0.93, 0.80) * (star_core * twinkle * sky_mask * 0.85);
        }
    } else {
        float d = clamp(-ray_world.y * 1.75, 0.0, 1.0);
        vec3 mid_abyss = mix(u_sky_horizon * 0.72, u_fog_color * 0.48, 0.65);
        vec3 deep_abyss = mix(u_sky_top * 0.22, u_fog_color * 0.16, 0.55);
        col = mix(u_sky_horizon, mid_abyss, smoothstep(0.0, 0.28, d));
        col = mix(col, deep_abyss, smoothstep(0.22, 1.0, d));
    }
    f_color = vec4(col, 1.0);
}
"""

SHADOW_VERT_SHADER = """
#version 330
uniform mat4 u_light_vp;
in vec3 in_pos;
in vec2 in_uv;
in vec3 in_normal;
in vec4 in_color;
in float in_mat_type;
out vec2 v_uv;
out float v_mat_type;
out float v_alpha;
void main() {
    vec3 biased_pos = in_pos - in_normal * 0.015;
    gl_Position = u_light_vp * vec4(biased_pos, 1.0);
    v_uv = in_uv;
    v_mat_type = in_mat_type;
    v_alpha = in_color.a;
}
"""

SHADOW_FRAG_SHADER = """
#version 330
uniform sampler2D u_tex;
in vec2 v_uv;
in float v_mat_type;
in float v_alpha;
void main() {
    if (v_mat_type > 1.5) {
        discard;
    }
    if (v_mat_type > 0.5) {
        vec4 texel = texture(u_tex, v_uv);
        float min_rgb = min(texel.r, min(texel.g, texel.b));
        if (texel.a * v_alpha < 0.35 || min_rgb > 0.92) {
            discard;
        }
    } else if (v_alpha < 0.35) {
        discard;
    }
}
"""

SCENE_VERT_SHADER = """
#version 330
uniform mat4 u_mvp;
uniform mat4 u_light_vp;
uniform float u_fog_density;
uniform float u_time;
uniform vec4 u_wind_params;
in vec3 in_pos;
in vec2 in_uv;
in vec3 in_normal;
in vec4 in_color;
in float in_mat_type;
out vec3 v_world_pos;
out vec2 v_uv;
out vec3 v_normal;
out vec4 v_color;
out float v_mat_type;
out float v_fog_factor;
out vec4 v_shadow_coord;
void main() {
    vec3 pos = in_pos;
    vec3 norm = in_normal;
    vec4 col = in_color;

    if (in_mat_type > 3.5 && in_mat_type < 4.5) {
        // GPU Cloth Wave & Silk Fold Shading (mat_type 4.0 = fabric, 4.2 = gold trim/emissive)
        float w_lean = u_wind_params.x;
        float w_str = u_wind_params.y;
        float gust = u_wind_params.z;
        float amp = in_normal.x * gust;
        float phase = in_normal.y + u_time * (2.6 + w_str * 1.85);
        float flutter = in_normal.y * 1.6 + u_time * (6.4 + w_str * 2.6);
        float wave = sin(phase) * amp + sin(flutter) * (amp * 0.26) + w_lean * (in_normal.x * 1.15);
        pos.x += wave;
        pos.z += cos(phase) * in_normal.z * gust;
        if (in_mat_type < 4.1) {
            float crest = clamp(1.0 + 0.18 * cos(phase) + 0.07 * sin(flutter), 0.72, 1.28);
            col.rgb *= crest;
        }
        norm = vec3(0.0, 0.0, 1.0);
    } else if (in_mat_type > 4.5) {
        // GPU Hovering Obelisk & Rune Pulse (mat_type 5.0 = stone, 5.2 = pulsing rune)
        float hover = sin(u_time * 2.1 + in_normal.x) * in_normal.y;
        pos.y += hover;
        if (in_mat_type > 5.1) {
            float pulse = 0.84 + 0.16 * sin(u_time * 3.4 + in_normal.x);
            col.rgb = clamp(col.rgb * pulse, 0.0, 1.0);
        }
        norm = vec3(0.0, 0.0, 1.0);
    }

    gl_Position = u_mvp * vec4(pos, 1.0);
    v_world_pos = pos;
    v_uv = in_uv;
    v_normal = norm;
    v_color = col;
    v_mat_type = in_mat_type;
    v_shadow_coord = u_light_vp * vec4(pos, 1.0);
    float depth_dist = max(0.0, -pos.z);
    v_fog_factor = clamp(1.0 - exp(-depth_dist * u_fog_density), 0.0, 0.78);
}
"""

_SCENE_FRAG_SHADER_TEMPLATE = """
#version 330
uniform sampler2D u_tex;
uniform sampler2D u_shadow_map;
uniform vec3 u_fog_color;
uniform vec3 u_sun_dir;
uniform vec3 u_light_pos;
uniform vec3 u_light_color;
uniform float u_time;
uniform float u_enable_shadows;
uniform float u_enable_stone_noise;
in vec3 v_world_pos;
in vec2 v_uv;
in vec3 v_normal;
in vec4 v_color;
in float v_mat_type;
in float v_fog_factor;
in vec4 v_shadow_coord;
out vec4 f_color;
const float INV_SHADOW_MAP_SIZE = __INV_SHADOW_MAP_SIZE__;
float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    vec4 corners = vec4(i.x, i.x + 1.0, i.x, i.x + 1.0) * 123.34
                 + vec4(i.y, i.y, i.y + 1.0, i.y + 1.0) * 456.21;
    vec4 h = fract(corners * 0.1031);
    h += dot(h, h.wzxy + 33.33);
    vec4 rnd = fract((h.xxyz + h.yzzw) * h.zywx);
    vec2 mx = mix(rnd.xz, rnd.yw, f.x);
    return mix(mx.x, mx.y, f.y);
}
float calc_shadow(vec4 shadow_coord, float cos_theta) {
    if (u_enable_shadows < 0.5) {
        return 0.0;
    }
    vec3 proj = shadow_coord.xyz / max(0.0001, shadow_coord.w);
    proj = proj * 0.5 + 0.5;
    if (proj.z > 1.0 || proj.x < 0.0 || proj.x > 1.0 || proj.y < 0.0 || proj.y > 1.0) {
        return 0.0;
    }
    float bias = max(0.0018, 0.0055 * (1.0 - cos_theta));
    float depth_ref = proj.z - bias;
    vec2 t = vec2(INV_SHADOW_MAP_SIZE * 1.15);
    float shadow = 0.0;
    shadow += (depth_ref > texture(u_shadow_map, proj.xy + vec2(-0.375 * t.x,  0.125 * t.y)).r) ? 1.0 : 0.0;
    shadow += (depth_ref > texture(u_shadow_map, proj.xy + vec2( 0.125 * t.x,  0.375 * t.y)).r) ? 1.0 : 0.0;
    shadow += (depth_ref > texture(u_shadow_map, proj.xy + vec2( 0.375 * t.x, -0.125 * t.y)).r) ? 1.0 : 0.0;
    shadow += (depth_ref > texture(u_shadow_map, proj.xy + vec2(-0.125 * t.x, -0.375 * t.y)).r) ? 1.0 : 0.0;
    shadow = smoothstep(0.15, 0.85, shadow * 0.25);
    vec2 edge_fade = smoothstep(vec2(0.0), vec2(0.04), proj.xy) * smoothstep(vec2(0.0), vec2(0.04), vec2(1.0) - proj.xy);
    return shadow * edge_fade.x * edge_fade.y;
}
void main() {
    if (v_mat_type > 5.1) {
        f_color = vec4(v_color.rgb, v_color.a);
        return;
    }
    if (v_mat_type > 3.5 && v_mat_type < 4.5) {
        vec3 cloth_col = mix(v_color.rgb, u_fog_color, v_fog_factor * 0.45);
        f_color = vec4(cloth_col, v_color.a);
        return;
    }
    if (v_mat_type > 1.5 && v_mat_type < 2.5) {
        vec2 centered = (v_uv - vec2(0.5)) * 2.0;
        float dist = length(centered);
        float falloff = pow(clamp(1.0 - dist, 0.0, 1.0), 1.85);
        float alpha = falloff * v_color.a;
        if (alpha < 0.01) {
            discard;
        }
        f_color = vec4(v_color.rgb, alpha);
        return;
    }
    if (v_mat_type > 2.5 && v_mat_type < 3.5) {
        float shimmer = 0.94 + 0.06 * sin(u_time * 2.8 + v_world_pos.x * 1.1 + v_world_pos.y * 0.7);
        vec3 em = v_color.rgb * shimmer;
        f_color = vec4(em, v_color.a);
        return;
    }
    if (v_mat_type > 0.5 && v_mat_type < 1.5) {
        vec4 texel = texture(u_tex, v_uv);
        if (texel.a < 0.05) {
            discard;
        }
        float min_rgb = min(texel.r, min(texel.g, texel.b));
        float is_white_bg = smoothstep(0.86, 0.97, min_rgb);
        vec2 edge_dist = min(v_uv, 1.0 - v_uv);
        float border_zone = 1.0 - smoothstep(0.02, 0.24, min(edge_dist.x, edge_dist.y * 0.85));
        float bg_blend = is_white_bg * mix(0.45, 0.92, border_zone);
        vec3 card_backdrop = mix(vec3(0.11, 0.13, 0.18), u_light_color * 0.42, 0.35);
        vec3 base_rgb = mix(texel.rgb, card_backdrop, bg_blend);
        float rim_edge = smoothstep(0.30, 0.50, abs(v_uv.x - 0.5));
        float top_light = smoothstep(0.05, 1.0, v_uv.y);
        float foot_ao = mix(0.74, 1.06, smoothstep(0.0, 0.24, v_uv.y));
        vec3 rim = u_light_color * (rim_edge * 0.28 * top_light);
        float sp_cos = clamp(dot(normalize(v_normal), normalize(u_sun_dir)), 0.0, 1.0);
        float env_shadow = calc_shadow(v_shadow_coord, sp_cos);
        float env_shade = mix(1.0, 0.76, env_shadow);
        vec3 lit_sprite = (base_rgb * v_color.rgb * foot_ao * env_shade) + rim * (1.0 - env_shadow * 0.5);
        vec3 final_sp = mix(lit_sprite, u_fog_color, v_fog_factor * 0.55);
        f_color = vec4(final_sp, texel.a * v_color.a);
        return;
    }
    vec3 N = normalize(v_normal);
    vec3 L_sun = normalize(u_sun_dir);
    float ndotl = max(dot(N, L_sun), 0.0);
    float shadow_factor = (ndotl > 0.001) ? calc_shadow(v_shadow_coord, ndotl) : 1.0;
    float surface_tex = 1.0;
    if (u_enable_stone_noise > 0.5) {
        vec2 grain_coord = (abs(N.y) > 0.5) ? v_world_pos.xz * 2.4 : vec2(v_world_pos.x * 2.0, v_world_pos.y * 2.4);
        float n1 = value_noise(grain_coord);
        float n2 = value_noise(grain_coord * 2.9 + vec2(1.7, 3.1));
        float vein = smoothstep(0.44, 0.56, abs(sin((grain_coord.x + n1 * 1.4) * 2.6)));
        surface_tex = mix(0.84, 1.15, n1 * 0.6 + n2 * 0.4) * mix(0.92, 1.06, vein);
    }
    vec2 edge_uv = min(v_uv, 1.0 - v_uv);
    float edge_ao = smoothstep(0.0, 0.055, min(edge_uv.x, edge_uv.y));
    float ao = mix(0.70, 1.0, edge_ao) * mix(1.0, 0.68, shadow_factor);
    vec3 to_light = u_light_pos - v_world_pos;
    float d_light = length(to_light);
    vec3 L_pt = to_light / max(0.001, d_light);
    float atten = 1.0 / (1.0 + 0.048 * d_light * d_light);
    float p_ndotl = max(dot(N, L_pt), 0.0);
    vec3 point_glow = u_light_color * atten * (0.32 + 0.68 * p_ndotl) * 0.65;
    float flank_glow = exp(-abs(abs(v_world_pos.x) - 5.5) * 0.42) * exp(-abs(v_world_pos.z + 1.6) * 0.55);
    vec3 fire_bounce = vec3(1.0, 0.62, 0.22) * (flank_glow * (0.16 + 0.04 * sin(u_time * 7.5 + v_world_pos.x)));
    vec3 hemi_ambient = mix(vec3(0.24, 0.25, 0.32), vec3(0.58, 0.55, 0.53), N.y * 0.5 + 0.5);
    vec3 direct_sun = vec3(1.06, 0.97, 0.84) * (ndotl * 0.78 * (1.0 - shadow_factor * 0.84));
    vec3 shaded = v_color.rgb * surface_tex * ao * (hemi_ambient + direct_sun) + (point_glow + fire_bounce) * v_color.rgb;
    vec3 final_col = mix(shaded, u_fog_color, v_fog_factor);
    f_color = vec4(final_col, v_color.a);
}
"""

SCENE_FRAG_SHADER = _SCENE_FRAG_SHADER_TEMPLATE.replace(
    "__INV_SHADOW_MAP_SIZE__", f"{1.0 / float(SHADOW_MAP_SIZE):.8f}"
)

POST_VERT_SHADER = """
#version 330
in vec2 in_pos;
in vec2 in_uv;
out vec2 v_uv;
void main() {
    gl_Position = vec4(in_pos, 0.0, 1.0);
    v_uv = vec2(in_uv.x, 1.0 - in_uv.y);
}
"""

POST_FRAG_SHADER = """
#version 330
uniform sampler2D u_scene;
uniform float u_time;
uniform vec2 u_resolution;
uniform float u_bloom_threshold;
uniform float u_bloom_intensity;
uniform float u_sunbeam_intensity;
uniform vec3 u_sunbeam_color;
uniform int u_bloom_taps;
in vec2 v_uv;
out vec4 f_color;
void main() {
    vec3 col = texture(u_scene, v_uv).rgb;
    vec2 texel = 1.0 / max(vec2(1.0), u_resolution);
    vec2 d_in = texel * 2.35;
    vec3 glow = texture(u_scene, v_uv + vec2( d_in.x,  d_in.y)).rgb;
    glow += texture(u_scene, v_uv + vec2(-d_in.x,  d_in.y)).rgb;
    glow += texture(u_scene, v_uv + vec2( d_in.x, -d_in.y)).rgb;
    glow += texture(u_scene, v_uv + vec2(-d_in.x, -d_in.y)).rgb;
    if (u_bloom_taps <= 4) {
        glow *= 0.25;
    } else {
        vec2 d_out = texel * 7.80;
        glow += texture(u_scene, v_uv + vec2( d_out.x, 0.0)).rgb;
        glow += texture(u_scene, v_uv + vec2(-d_out.x, 0.0)).rgb;
        glow += texture(u_scene, v_uv + vec2(0.0,  d_out.y)).rgb;
        glow += texture(u_scene, v_uv + vec2(0.0, -d_out.y)).rgb;
        glow *= 0.125;
    }
    float lum = dot(glow, vec3(0.299, 0.587, 0.114));
    vec3 bloom = max(vec3(0.0), glow - vec3(u_bloom_threshold)) * (u_bloom_intensity * 1.55 + 0.08 * sin(u_time * 2.2));
    col += bloom * smoothstep(u_bloom_threshold - 0.10, 0.92, lum);
    float ray1 = sin((v_uv.x * 6.5 + v_uv.y * 2.8) + u_time * 0.35) * 0.5 + 0.5;
    float ray2 = sin((v_uv.x * 11.0 + v_uv.y * 4.2) - u_time * 0.22) * 0.5 + 0.5;
    float sky_mask = smoothstep(0.18, 0.95, v_uv.y);
    col += u_sunbeam_color * ((ray1 * 0.65 + ray2 * 0.35) * sky_mask * (u_sunbeam_intensity * 1.95));
    vec2 d = v_uv - vec2(0.5);
    float vig = 1.0 - dot(d, d) * 0.42;
    col *= clamp(vig, 0.68, 1.0);
    f_color = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""