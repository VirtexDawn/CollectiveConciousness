from __future__ import annotations

from array import array
import math
from typing import Any, Callable, Dict, List, Optional, Tuple
from ..WorldConstruct import FastTrigLUT, StageActor, StageProp, WorldConstruct

BatchDrawFn = Callable[[bytes, Optional[Any], Optional[Any]], None]
TexLookupFn = Callable[[Optional[str]], Optional[Any]]
CachedGeometryDrawFn = Callable[[str, bytes], None]

_DEFAULT_UVS = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
_UNIT_CIRCLE_CACHE: Dict[int, Tuple[Tuple[float, float], ...]] = {}

# Pre-baked GPU vertex caches (zero Python per-frame loop for subdivided banners & static ground shadows)
_CACHED_TRANS_PROPS_KEY: Optional[Tuple[Any, ...]] = None
_CACHED_TRANS_PROPS_BYTES: bytes = b""
_CACHED_STATIC_GROUND_KEY: Optional[Tuple[Any, ...]] = None
_CACHED_STATIC_GROUND_BYTES: bytes = b""


def _get_unit_circle(segs: int) -> Tuple[Tuple[float, float], ...]:
    cached = _UNIT_CIRCLE_CACHE.get(segs)
    if cached is not None:
        return cached
    step = (2.0 * math.pi) / max(3, segs)
    pts = tuple((math.cos(i * step), math.sin(i * step)) for i in range(segs + 1))
    _UNIT_CIRCLE_CACHE[segs] = pts
    return pts


def _pack_floats(verts: List[float]) -> bytes:
    if not verts:
        return b""
    return array("f", verts).tobytes()


def _emit_quad(
    verts: List[float],
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    p2: Tuple[float, float, float],
    p3: Tuple[float, float, float],
    c0: Tuple[float, float, float, float],
    c1: Optional[Tuple[float, float, float, float]] = None,
    c2: Optional[Tuple[float, float, float, float]] = None,
    c3: Optional[Tuple[float, float, float, float]] = None,
    normal: Tuple[float, float, float] = (0.0, 1.0, 0.0),
    mat_type: float = 0.0,
    uvs: Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float], Tuple[float, float]] = _DEFAULT_UVS,
):
    col1 = c1 if c1 is not None else c0
    col2 = c2 if c2 is not None else c0
    col3 = c3 if c3 is not None else c0
    nx, ny, nz = normal
    u0, v0 = uvs[0]
    u1, v1 = uvs[1]
    u2, v2 = uvs[2]
    u3, v3 = uvs[3]
    verts.extend((
        p0[0], p0[1], p0[2], u0, v0, nx, ny, nz, c0[0], c0[1], c0[2], c0[3], mat_type,
        p1[0], p1[1], p1[2], u1, v1, nx, ny, nz, col1[0], col1[1], col1[2], col1[3], mat_type,
        p2[0], p2[1], p2[2], u2, v2, nx, ny, nz, col2[0], col2[1], col2[2], col2[3], mat_type,
        p0[0], p0[1], p0[2], u0, v0, nx, ny, nz, c0[0], c0[1], c0[2], c0[3], mat_type,
        p2[0], p2[1], p2[2], u2, v2, nx, ny, nz, col2[0], col2[1], col2[2], col2[3], mat_type,
        p3[0], p3[1], p3[2], u3, v3, nx, ny, nz, col3[0], col3[1], col3[2], col3[3], mat_type,
    ))


def _emit_ground_ring(
    verts: List[float],
    cx: float,
    y: float,
    cz: float,
    rx_in: float,
    rx_out: float,
    rz_in: float,
    rz_out: float,
    color: Tuple[float, float, float, float],
    segs: int = 28,
    rot: float = 0.0,
    mat_type: float = 3.0,
):
    unit = _get_unit_circle(segs)
    cr = FastTrigLUT.cos(rot)
    sr = FastTrigLUT.sin(rot)
    r, g, b, a = color
    c0, s0 = unit[0]
    rc0 = c0 * cr - s0 * sr
    rs0 = s0 * cr + c0 * sr
    prev_in_x = cx + rc0 * rx_in
    prev_in_z = cz + rs0 * rz_in
    prev_out_x = cx + rc0 * rx_out
    prev_out_z = cz + rs0 * rz_out
    extend = verts.extend
    for i in range(1, segs + 1):
        ci, si = unit[i]
        rci = ci * cr - si * sr
        rsi = si * cr + ci * sr
        cur_in_x = cx + rci * rx_in
        cur_in_z = cz + rsi * rz_in
        cur_out_x = cx + rci * rx_out
        cur_out_z = cz + rsi * rz_out
        extend((
            prev_in_x, y, prev_in_z, 0.0, 0.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
            prev_out_x, y, prev_out_z, 1.0, 0.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
            cur_out_x, y, cur_out_z, 1.0, 1.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
            prev_in_x, y, prev_in_z, 0.0, 0.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
            cur_out_x, y, cur_out_z, 1.0, 1.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
            cur_in_x, y, cur_in_z, 0.0, 1.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
        ))
        prev_in_x, prev_in_z = cur_in_x, cur_in_z
        prev_out_x, prev_out_z = cur_out_x, cur_out_z


def _bake_gpu_transparent_props(world: WorldConstruct) -> bytes:
    """
    Mem-bake seluruh properti transparan tersubdivisi (banner, chandelier, chain, foliage, api brazier)
    sekali per world ke buffer GPU. Wave S-curve & fold shading dieksekusi di SCENE_VERT_SHADER (mat_type 4.0/4.2).
    """
    verts: List[float] = []
    wind_scale = max(0.85, min(2.8, abs(world.wind_profile.strength) * 0.90))
    trans_props = [
        p for p in world.props
        if p.prop_type in ("banner", "chandelier", "chain", "foliage", "brazier")
    ]
    trans_props.sort(key=lambda p: p.z)

    for obj in trans_props:
        px, py, pz = obj.x, obj.y, obj.z
        w = max(0.001, obj.width)
        h = max(0.001, obj.height)
        hw = w * 0.5
        base_amp = obj.sway_amp * wind_scale * obj.wind_sensitivity

        if obj.is_subdivided:
            only_anim = (obj.prop_type == "brazier")
            for q in obj.sub_quads:
                is_moving = (q.sway_top != 0.0 or q.sway_bot != 0.0 or q.z_ripple_amp != 0.0)
                if only_anim and not is_moving:
                    continue

                u0 = max(0.0, min(1.0, (q.x0 + hw) / w))
                u1 = max(0.0, min(1.0, (q.x1 + hw) / w))
                v0 = max(0.0, min(1.0, q.y0 / h))
                v1 = max(0.0, min(1.0, q.y1 / h))
                uvs = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
                col = (q.color[0], q.color[1], q.color[2], q.alpha)

                if not is_moving:
                    mat = 3.0 if q.emissive else 0.0
                    _emit_quad(
                        verts,
                        (px + q.x0, py + q.y0, pz + q.z_off),
                        (px + q.x1, py + q.y0, pz + q.z_off),
                        (px + q.x1, py + q.y1, pz + q.z_off),
                        (px + q.x0, py + q.y1, pz + q.z_off),
                        c0=col,
                        normal=(0.0, 0.0, 1.0),
                        mat_type=mat,
                        uvs=uvs,
                    )
                else:
                    mat = 4.2 if (q.emissive or obj.prop_type != "banner") else 4.0
                    n_bot = (q.sway_bot * base_amp, obj.sway_phase + q.phase_bot, q.z_ripple_amp)
                    n_top = (q.sway_top * base_amp, obj.sway_phase + q.phase_top, q.z_ripple_amp)
                    nx_b, ny_b, nz_b = n_bot
                    nx_t, ny_t, nz_t = n_top
                    r, g, b, a = col
                    x0w, x1w = px + q.x0, px + q.x1
                    y0w, y1w = py + q.y0, py + q.y1
                    zw = pz + q.z_off
                    verts.extend((
                        x0w, y0w, zw, u0, v0, nx_b, ny_b, nz_b, r, g, b, a, mat,
                        x1w, y0w, zw, u1, v0, nx_b, ny_b, nz_b, r, g, b, a, mat,
                        x1w, y1w, zw, u1, v1, nx_t, ny_t, nz_t, r, g, b, a, mat,
                        x0w, y0w, zw, u0, v0, nx_b, ny_b, nz_b, r, g, b, a, mat,
                        x1w, y1w, zw, u1, v1, nx_t, ny_t, nz_t, r, g, b, a, mat,
                        x0w, y1w, zw, u0, v1, nx_t, ny_t, nz_t, r, g, b, a, mat,
                    ))
        else:
            c1 = (*obj.color_primary, 0.96)
            c2 = (*obj.color_secondary, 0.96)
            _emit_quad(
                verts,
                (px - hw, py, pz),
                (px + hw, py, pz),
                (px + hw, py + h, pz),
                (px - hw, py + h, pz),
                c0=c2, c1=c2, c2=c1, c3=c1,
                normal=(base_amp, obj.sway_phase, 0.0),
                mat_type=4.0,
            )

    return _pack_floats(verts)


def _get_cached_transparent_props_bytes(world: WorldConstruct) -> bytes:
    global _CACHED_TRANS_PROPS_KEY, _CACHED_TRANS_PROPS_BYTES
    sub_count = sum(len(p.sub_quads) for p in world.props)
    key = (id(world), world.mode, len(world.props), sub_count)
    if key != _CACHED_TRANS_PROPS_KEY:
        _CACHED_TRANS_PROPS_KEY = key
        _CACHED_TRANS_PROPS_BYTES = _bake_gpu_transparent_props(world)
    return _CACHED_TRANS_PROPS_BYTES


def _get_cached_static_ground_bytes(world: WorldConstruct) -> bytes:
    global _CACHED_STATIC_GROUND_KEY, _CACHED_STATIC_GROUND_BYTES
    key = (id(world), world.mode, len(world.props))
    if key != _CACHED_STATIC_GROUND_KEY:
        _CACHED_STATIC_GROUND_KEY = key
        g_verts: List[float] = []
        for prop in world.props:
            if prop.prop_type == "pillar":
                gy = world.get_ground_height(prop.x, prop.z)
                if gy is not None:
                    _emit_quad(
                        g_verts,
                        (prop.x - prop.width * 0.68, gy + 0.018, prop.z + 0.22),
                        (prop.x + prop.width * 0.68, gy + 0.018, prop.z + 0.22),
                        (prop.x + prop.width * 0.68, gy + 0.018, prop.z - 0.62),
                        (prop.x - prop.width * 0.68, gy + 0.018, prop.z - 0.62),
                        c0=(0.03, 0.04, 0.07, 0.28),
                        mat_type=2.0,
                    )
        _CACHED_STATIC_GROUND_BYTES = _pack_floats(g_verts)
    return _CACHED_STATIC_GROUND_BYTES


def draw_transparent_prop(
    world: WorldConstruct,
    obj: StageProp,
    elapsed: float,
    draw_batch: BatchDrawFn,
    prog: Optional[Any] = None,
):
    raw = _get_cached_transparent_props_bytes(world)
    if raw:
        draw_batch(raw, None, prog)


def draw_actor_gl(
    world: WorldConstruct,
    actor: StageActor,
    elapsed: float,
    draw_batch: BatchDrawFn,
    get_sprite_tex: TexLookupFn,
    target_prog: Any,
    shadow_pass: bool = False,
):
    is_sel = actor.actor_id == world.selected_actor_id
    is_hov = actor.actor_id == world.hovered_actor_id
    bob = FastTrigLUT.sin(elapsed * 3.2 + actor.x) * 0.032
    hw = actor.width * 0.5
    y0 = actor.y + 0.035
    y1 = y0 + actor.height + bob
    u_left = 0.0 if actor.facing >= 0 else 1.0
    u_right = 1.0 if actor.facing >= 0 else 0.0
    uvs = ((u_left, 0.0), (u_right, 0.0), (u_right, 1.0), (u_left, 1.0))
    if not shadow_pass:
        frame_verts: List[float] = []
        border_pad = 0.036 if (is_sel or is_hov) else 0.024
        frame_col = (0.98, 0.82, 0.32, 0.96) if is_sel else (
            (0.82, 0.88, 0.98, 0.85) if is_hov else (*actor.accent_color, 0.72)
        )
        _emit_quad(frame_verts, (actor.x - hw - border_pad, y0 - border_pad, actor.z - 0.006), (actor.x + hw + border_pad, y0 - border_pad, actor.z - 0.006), (actor.x + hw + border_pad, y1 + border_pad, actor.z - 0.006), (actor.x - hw - border_pad, y1 + border_pad, actor.z - 0.006), c0=frame_col, normal=(0.0, 0.0, 1.0), mat_type=3.0 if is_sel else 0.0)
        draw_batch(_pack_floats(frame_verts), None, target_prog)
    tex = get_sprite_tex(actor.portrait_path)
    sp_verts: List[float] = []
    if tex is not None:
        tint = (1.08, 1.05, 0.98, 1.0) if (is_sel or is_hov) else (1.0, 1.0, 1.0, 1.0)
        _emit_quad(sp_verts, (actor.x - hw, y0, actor.z), (actor.x + hw, y0, actor.z), (actor.x + hw, y1, actor.z), (actor.x - hw, y1, actor.z), c0=tint, normal=(0.0, 0.0, 1.0), mat_type=1.0, uvs=uvs)
        draw_batch(_pack_floats(sp_verts), tex, target_prog)
    else:
        ac = actor.accent_color
        _emit_quad(sp_verts, (actor.x - hw * 0.72, y0, actor.z), (actor.x + hw * 0.72, y0, actor.z), (actor.x + hw * 0.72, y1, actor.z), (actor.x - hw * 0.72, y1, actor.z), c0=(ac[0] * 0.65, ac[1] * 0.65, ac[2] * 0.65, 0.96), c1=(ac[0] * 0.65, ac[1] * 0.65, ac[2] * 0.65, 0.96), c2=(ac[0], ac[1], ac[2], 0.98), c3=(ac[0], ac[1], ac[2], 0.98), normal=(0.0, 0.0, 1.0), mat_type=0.0)
        draw_batch(_pack_floats(sp_verts), None, target_prog)


def render_atmosphere_particles(
    world: WorldConstruct,
    atmo: Dict[str, Any],
    elapsed: float,
    draw_batch: BatchDrawFn,
    max_particles: int = 72,
):
    verts: List[float] = []
    extend = verts.extend
    astro_cfg = atmo.get("AstrolabeBackdrop") if isinstance(atmo.get("AstrolabeBackdrop"), dict) else {}
    wind = world.wind_profile
    wind_strength = wind.strength
    wind_dir = wind.direction
    sin_fn = FastTrigLUT.sin
    cap = max(0, int(max_particles))

    sb_col_raw = atmo.get("SunbeamColor", [1.0, 0.88, 0.62])
    sb_r, sb_g, sb_b = float(sb_col_raw[0]), float(sb_col_raw[1]), float(sb_col_raw[2])
    if astro_cfg.get("Sunbeams", True):
        sb_g2 = min(1.0, sb_g + 0.04)
        sb_b2 = min(1.0, sb_b + 0.10)
        for idx, bx in enumerate((-6.8, -2.4, 2.0, 6.4)):
            pulse = 0.045 + 0.020 * sin_fn(elapsed * 1.4 + idx * 1.7)
            _emit_quad(
                verts,
                (bx - 1.35, 0.05, -1.95),
                (bx - 0.15, 0.05, -1.95),
                (bx + 1.45, 5.40, -2.25),
                (bx + 0.25, 5.40, -2.25),
                c0=(sb_r, sb_g, sb_b, pulse),
                c1=(sb_r, sb_g, sb_b, pulse),
                c2=(sb_r, sb_g2, sb_b2, pulse * 0.25),
                c3=(sb_r, sb_g2, sb_b2, pulse * 0.25),
                normal=(0.0, 0.0, 1.0),
                mat_type=3.0,
            )

    if wind.wind_streaks and wind_strength > 1.1:
        eff_dir = 1.0 if wind_dir >= 0.0 else -1.0
        w_mult = wind_strength * 0.55
        streak_count = 6 if cap <= 24 else 12
        for s_idx in range(streak_count):
            s_speed = (0.34 + (s_idx % 5) * 0.08) * w_mult
            s_phase = (elapsed * s_speed + s_idx * 0.29) % 1.0
            sx = eff_dir * (-12.5 + s_phase * 25.0)
            sy = 0.45 + ((s_idx * 1.37) % 4.3) + sin_fn(elapsed * 3.5 + s_idx) * 0.18
            sz = -2.2 + ((s_idx * 3) % 9) * 0.45
            streak_len = 1.15 + (s_idx % 3) * 0.55
            alpha = sin_fn(s_phase * math.pi) * 0.24
            extend((
                sx - streak_len, sy - 0.014, sz, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.92, 0.76, 0.0, 3.0,
                sx + streak_len, sy + 0.022, sz, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.92, 0.76, alpha, 3.0,
                sx + streak_len, sy + 0.036, sz, 1.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.92, 0.76, alpha, 3.0,
                sx - streak_len, sy - 0.014, sz, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.92, 0.76, 0.0, 3.0,
                sx + streak_len, sy + 0.036, sz, 1.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.92, 0.76, alpha, 3.0,
                sx - streak_len, sy - 0.002, sz, 0.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.92, 0.76, 0.0, 3.0,
            ))

    part_cfg = atmo.get("Particles") if isinstance(atmo.get("Particles"), dict) else {}
    p_count = min(cap, max(0, int(part_cfg.get("Count", 48))))
    p_col_raw = part_cfg.get("Color", [1.0, 0.78, 0.34])
    pr, pg, pb = float(p_col_raw[0]), float(p_col_raw[1]), float(p_col_raw[2])
    is_windy = wind_strength > 1.35 or abs(wind_dir) > 0.1
    if is_windy:
        eff_dir = 1.0 if wind_dir >= 0.0 else -1.0
        wind_factor = max(1.0, wind_strength * 0.55)
        for i in range(p_count):
            speed = (0.16 + (i % 7) * 0.04) * wind_factor
            phase = (elapsed * speed + i * 0.31) % 1.0
            px = eff_dir * (-10.8 + phase * 21.6)
            py = 0.25 + ((i * 0.73) % 4.4) + sin_fn(elapsed * 2.8 + i * 1.3) * 0.32
            pz = -2.1 + ((i * 7) % 11) * 0.34
            alpha = sin_fn(phase * math.pi) * 0.85
            rad = 0.045 + (i % 3) * 0.018
            x0, x1 = px - rad, px + rad
            y0, y1 = py - rad, py + rad
            extend((
                x0, y0, pz, 0.0, 0.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
                x1, y0, pz, 1.0, 0.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
                x1, y1, pz, 1.0, 1.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
                x0, y0, pz, 0.0, 0.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
                x1, y1, pz, 1.0, 1.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
                x0, y1, pz, 0.0, 1.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
            ))
    else:
        for i in range(p_count):
            speed = 0.28 + (i % 7) * 0.06
            phase = (elapsed * speed + i * 0.37) % 1.0
            px = sin_fn(i * 12.9898) * 8.2 + sin_fn(elapsed * 1.2 + i) * 0.35
            py = 0.15 + phase * 4.6
            pz = -1.8 + ((i * 7) % 10) * 0.32
            alpha = sin_fn(phase * math.pi) * 0.78
            rad = 0.045 + (i % 3) * 0.018
            x0, x1 = px - rad, px + rad
            y0, y1 = py - rad, py + rad
            extend((
                x0, y0, pz, 0.0, 0.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
                x1, y0, pz, 1.0, 0.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
                x1, y1, pz, 1.0, 1.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
                x0, y0, pz, 0.0, 0.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
                x1, y1, pz, 1.0, 1.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
                x0, y1, pz, 0.0, 1.0, 0.0, 1.0, 0.0, pr, pg, pb, alpha, 2.0,
            ))
    if verts:
        draw_batch(_pack_floats(verts), None, None)


def render_transparent_billboards(
    world: WorldConstruct,
    elapsed: float,
    draw_batch: BatchDrawFn,
    get_sprite_tex: TexLookupFn,
    scene_prog: Any,
    max_particles: int = 72,
    draw_cached_geometry: Optional[CachedGeometryDrawFn] = None,
):
    atmo = world.atmosphere if isinstance(world.atmosphere, dict) else {}
    arch = atmo.get("Architecture") if isinstance(atmo.get("Architecture"), dict) else {}
    runes_cfg = arch.get("TacticalRunes") if isinstance(arch.get("TacticalRunes"), dict) else {}
    sin_fn = FastTrigLUT.sin

    static_ground = _get_cached_static_ground_bytes(world)
    if static_ground:
        if draw_cached_geometry is None:
            draw_batch(static_ground, None, None)
        else:
            draw_cached_geometry("ground", static_ground)

    ground_verts: List[float] = []
    for prop in world.props:
        if prop.prop_type == "brazier":
            flick = 0.92 + 0.08 * sin_fn(elapsed * 9.0 + prop.sway_phase)
            _emit_quad(ground_verts, (prop.x - 1.55 * flick, prop.y + 0.024, prop.z + 1.15 * flick), (prop.x + 1.55 * flick, prop.y + 0.024, prop.z + 1.15 * flick), (prop.x + 1.55 * flick, prop.y + 0.024, prop.z - 1.15 * flick), (prop.x - 1.55 * flick, prop.y + 0.024, prop.z - 1.15 * flick), c0=(1.0, 0.62, 0.20, 0.34), mat_type=2.0)

    active_zone_set = set(world.active_zone_ids)
    for zn in world.zones:
        if not zn.active:
            continue
        is_occupied = zn.zone_id in active_zone_set
        pulse = 0.88 + 0.12 * sin_fn(elapsed * zn.pulse_speed)
        alpha_base = 0.58 if is_occupied else 0.30
        zcol = (zn.color[0], zn.color[1], zn.color[2], alpha_base)
        if zn.zone_type == "wind_current":
            rx = zn.radius_x * 0.92
            rz = zn.radius_z * 0.72
            flow = ((elapsed * 1.4) % 1.0) * 0.35
            _emit_quad(
                ground_verts,
                (zn.x - rx, zn.y + 0.022, zn.z + rz),
                (zn.x + rx, zn.y + 0.022, zn.z + rz),
                (zn.x + rx, zn.y + 0.022, zn.z - rz),
                (zn.x - rx, zn.y + 0.022, zn.z - rz),
                c0=(zn.color[0], zn.color[1], zn.color[2], alpha_base * (0.65 + flow)),
                mat_type=2.0,
            )
        else:
            rx_out = zn.radius_x * pulse
            rz_out = zn.radius_z * 0.78 * pulse
            _emit_ground_ring(
                ground_verts,
                zn.x, zn.y + 0.023, zn.z,
                rx_out * 0.84, rx_out,
                rz_out * 0.84, rz_out,
                zcol,
                segs=24,
                rot=elapsed * (0.45 if is_occupied else 0.18),
            )

    if world.mode == "combat" and runes_cfg.get("Enabled", True) and runes_cfg.get("CenterAstrolabe", True):
        _emit_ground_ring(ground_verts, 0.0, 0.025, 0.0, 1.18, 1.28, 0.72, 0.78, (0.94, 0.78, 0.34, 0.68), segs=32, rot=elapsed * 0.25)
        _emit_ground_ring(ground_verts, 0.0, 0.025, 0.0, 0.76, 0.82, 0.46, 0.50, (0.94, 0.78, 0.34, 0.48), segs=24, rot=-elapsed * 0.35)
    if world.mode == "combat" and runes_cfg.get("Enabled", True) and runes_cfg.get("SlotCircles", True):
        for slot in world.formations:
            is_p = slot.faction == "player"
            scol = (0.30, 0.70, 0.98, 0.58) if is_p else (0.94, 0.28, 0.30, 0.58)
            _emit_ground_ring(ground_verts, slot.x, slot.y + 0.024, slot.z, 0.46, 0.53, 0.25, 0.29, scol, segs=20, rot=elapsed * (0.4 if is_p else -0.4))

    selected_id = world.selected_actor_id
    hovered_id = world.hovered_actor_id
    for actor in world.actors:
        is_sel = actor.actor_id == selected_id
        is_hov = actor.actor_id == hovered_id
        _emit_quad(ground_verts, (actor.x - actor.width * 0.42, actor.y + 0.021, actor.z + 0.16), (actor.x + actor.width * 0.42, actor.y + 0.021, actor.z + 0.16), (actor.x + actor.width * 0.42, actor.y + 0.021, actor.z - 0.18), (actor.x - actor.width * 0.42, actor.y + 0.021, actor.z - 0.18), c0=(0.02, 0.03, 0.06, 0.32), mat_type=2.0)
        srx = actor.width * (0.56 if is_sel else 0.42)
        srz = 0.32 if is_sel else 0.22
        ring_col = (0.98, 0.82, 0.30, 0.92) if is_sel else ((0.75, 0.85, 0.98, 0.68) if is_hov else (*actor.accent_color, 0.45))
        _emit_quad(ground_verts, (actor.x - srx, actor.y + 0.023, actor.z + srz), (actor.x + srx, actor.y + 0.023, actor.z + srz), (actor.x + srx, actor.y + 0.023, actor.z - srz), (actor.x - srx, actor.y + 0.023, actor.z - srz), c0=ring_col, mat_type=2.0)
        if is_sel:
            _emit_ground_ring(ground_verts, actor.x, actor.y + 0.026, actor.z, 0.62, 0.71, 0.34, 0.39, (1.0, 0.84, 0.34, 0.95), segs=24, rot=elapsed * 1.1)
    if ground_verts:
        draw_batch(_pack_floats(ground_verts), None, None)

    # Pre-baked GPU transparent props (banners, chandeliers, foliage, brazier flames) in 1 single upload
    cached_props_raw = _get_cached_transparent_props_bytes(world)
    if cached_props_raw:
        if draw_cached_geometry is None:
            draw_batch(cached_props_raw, None, None)
        else:
            draw_cached_geometry("transparent_props", cached_props_raw)

    render_items: List[Tuple[float, int, Any]] = []
    for trig in world.triggers:
        if not (trig.triggered and not trig.repeatable):
            render_items.append((trig.z, 1, trig))
    for actor in world.actors:
        render_items.append((actor.z, 2, actor))
    render_items.sort(key=lambda item: item[0])

    untextured_verts: List[float] = []
    trig_pulse = 0.88 + 0.14 * sin_fn(elapsed * 4.0)
    for _, kind, obj in render_items:
        if kind == 1:
            gy = world.get_ground_height(obj.x, obj.z) or obj.y
            rx = obj.radius_x * 0.72 * trig_pulse
            rz = obj.radius_z * 0.62 * trig_pulse
            _emit_quad(untextured_verts, (obj.x - rx, gy + 0.026, obj.z + rz), (obj.x + rx, gy + 0.026, obj.z + rz), (obj.x + rx, gy + 0.026, obj.z - rz), (obj.x - rx, gy + 0.026, obj.z - rz), c0=(*obj.color, 0.85), mat_type=2.0)
            if obj.trigger_type in ("ZoneTransition", "StageFinish"):
                _emit_quad(untextured_verts, (obj.x - 0.55, gy, obj.z - 0.55), (obj.x + 0.55, gy, obj.z - 0.55), (obj.x + 0.55, gy + 2.35, obj.z - 0.55), (obj.x - 0.55, gy + 2.35, obj.z - 0.55), c0=(*obj.color, 0.85), normal=(0.0, 0.0, 1.0), mat_type=3.0)
        elif kind == 2:
            is_sel = obj.actor_id == selected_id
            is_hov = obj.actor_id == hovered_id
            bob = sin_fn(elapsed * 3.2 + obj.x) * 0.032
            hw = obj.width * 0.5
            y0 = obj.y + 0.035
            y1 = y0 + obj.height + bob
            border_pad = 0.036 if (is_sel or is_hov) else 0.024
            frame_col = (0.98, 0.82, 0.32, 0.96) if is_sel else (
                (0.82, 0.88, 0.98, 0.85) if is_hov else (*obj.accent_color, 0.72)
            )
            _emit_quad(untextured_verts, (obj.x - hw - border_pad, y0 - border_pad, obj.z - 0.006), (obj.x + hw + border_pad, y0 - border_pad, obj.z - 0.006), (obj.x + hw + border_pad, y1 + border_pad, obj.z - 0.006), (obj.x - hw - border_pad, y1 + border_pad, obj.z - 0.006), c0=frame_col, normal=(0.0, 0.0, 1.0), mat_type=3.0 if is_sel else 0.0)
            tex = get_sprite_tex(obj.portrait_path)
            if tex is not None:
                if untextured_verts:
                    draw_batch(_pack_floats(untextured_verts), None, None)
                    untextured_verts.clear()
                u_left = 0.0 if obj.facing >= 0 else 1.0
                u_right = 1.0 if obj.facing >= 0 else 0.0
                uvs = ((u_left, 0.0), (u_right, 0.0), (u_right, 1.0), (u_left, 1.0))
                tint = (1.08, 1.05, 0.98, 1.0) if (is_sel or is_hov) else (1.0, 1.0, 1.0, 1.0)
                sp_verts: List[float] = []
                _emit_quad(sp_verts, (obj.x - hw, y0, obj.z), (obj.x + hw, y0, obj.z), (obj.x + hw, y1, obj.z), (obj.x - hw, y1, obj.z), c0=tint, normal=(0.0, 0.0, 1.0), mat_type=1.0, uvs=uvs)
                draw_batch(_pack_floats(sp_verts), tex, scene_prog)
            else:
                ac = obj.accent_color
                _emit_quad(untextured_verts, (obj.x - hw * 0.72, y0, obj.z), (obj.x + hw * 0.72, y0, obj.z), (obj.x + hw * 0.72, y1, obj.z), (obj.x - hw * 0.72, y1, obj.z), c0=(ac[0] * 0.65, ac[1] * 0.65, ac[2] * 0.65, 0.96), c1=(ac[0] * 0.65, ac[1] * 0.65, ac[2] * 0.65, 0.96), c2=(ac[0], ac[1], ac[2], 0.98), c3=(ac[0], ac[1], ac[2], 0.98), normal=(0.0, 0.0, 1.0), mat_type=0.0)
    if untextured_verts:
        draw_batch(_pack_floats(untextured_verts), None, None)
    render_atmosphere_particles(world, atmo, elapsed, draw_batch, max_particles=max_particles)