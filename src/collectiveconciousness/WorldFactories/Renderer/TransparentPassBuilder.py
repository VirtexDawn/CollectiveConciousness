from __future__ import annotations

from array import array
import math
from typing import Any, Callable, Dict, List, Optional, Tuple
from ..WorldConstruct import StageActor, StageProp, WorldConstruct

BatchDrawFn = Callable[[bytes, Optional[Any], Optional[Any]], None]
TexLookupFn = Callable[[Optional[str]], Optional[Any]]

_DEFAULT_UVS = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
_UNIT_CIRCLE_CACHE: Dict[int, Tuple[Tuple[float, float], ...]] = {}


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
    buf = array("f", verts)
    return buf.tobytes()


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
    segs: int = 32,
    rot: float = 0.0,
    mat_type: float = 3.0,
):
    unit = _get_unit_circle(segs)
    cr = math.cos(rot)
    sr = math.sin(rot)
    r, g, b, a = color

    c0, s0 = unit[0]
    rc0 = c0 * cr - s0 * sr
    rs0 = s0 * cr + c0 * sr
    prev_in_x = cx + rc0 * rx_in
    prev_in_z = cz + rs0 * rz_in
    prev_out_x = cx + rc0 * rx_out
    prev_out_z = cz + rs0 * rz_out

    for i in range(1, segs + 1):
        ci, si = unit[i]
        rci = ci * cr - si * sr
        rsi = si * cr + ci * sr
        cur_in_x = cx + rci * rx_in
        cur_in_z = cz + rsi * rz_in
        cur_out_x = cx + rci * rx_out
        cur_out_z = cz + rsi * rz_out

        verts.extend((
            prev_in_x, y, prev_in_z, 0.0, 0.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
            prev_out_x, y, prev_out_z, 1.0, 0.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
            cur_out_x, y, cur_out_z, 1.0, 1.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
            prev_in_x, y, prev_in_z, 0.0, 0.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
            cur_out_x, y, cur_out_z, 1.0, 1.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
            cur_in_x, y, cur_in_z, 0.0, 1.0, 0.0, 1.0, 0.0, r, g, b, a, mat_type,
        ))
        prev_in_x, prev_in_z = cur_in_x, cur_in_z
        prev_out_x, prev_out_z = cur_out_x, cur_out_z


def _append_transparent_prop_verts(
    verts: List[float],
    obj: StageProp,
    elapsed: float,
    wind_strength: float,
    wind_dir: float,
    gust_freq: float,
):
    pw2 = obj.width * 0.5
    gust_pulse = 0.68 + 0.32 * math.sin(elapsed * (1.45 * gust_freq) + obj.sway_phase * 0.55)
    wind_scale = max(0.85, min(3.2, wind_strength * 0.85))
    eff_amp = obj.sway_amp * wind_scale

    if obj.prop_type == "banner":
        steady_lean = wind_dir * eff_amp * 1.45 * gust_pulse
        wave_primary = math.sin(elapsed * (2.4 + wind_strength * 2.25) + obj.sway_phase) * eff_amp
        wave_flutter = math.sin(elapsed * (6.8 + wind_strength * 3.1) + obj.sway_phase * 1.9) * (eff_amp * 0.34)
        sway = steady_lean + wave_primary + wave_flutter

        top_y = obj.y + obj.height
        tip_y = obj.y - obj.height * 0.16
        c_fabric = (*obj.color_primary, 0.97)
        c_dark = (obj.color_primary[0] * 0.68, obj.color_primary[1] * 0.68, obj.color_primary[2] * 0.68, 0.97)
        c_gold = (*obj.color_secondary, 1.0)

        _emit_quad(verts, (obj.x - pw2 * 1.24, top_y - 0.04, obj.z + 0.02), (obj.x + pw2 * 1.24, top_y - 0.04, obj.z + 0.02), (obj.x + pw2 * 1.24, top_y + 0.05, obj.z + 0.02), (obj.x - pw2 * 1.24, top_y + 0.05, obj.z + 0.02), c0=c_gold, normal=(0.0, 0.0, 1.0), mat_type=0.0)
        _emit_quad(verts, (obj.x - pw2 + sway, obj.y + 0.25, obj.z), (obj.x + pw2 + sway, obj.y + 0.25, obj.z), (obj.x + pw2, top_y - 0.04, obj.z), (obj.x - pw2, top_y - 0.04, obj.z), c0=c_dark, c1=c_dark, c2=c_fabric, c3=c_fabric, normal=(0.0, 0.0, 1.0), mat_type=0.0)
        tail_whip = sway * (1.2 + min(0.55, max(0.0, wind_strength - 1.0) * 0.22))
        _emit_quad(verts, (obj.x + tail_whip, tip_y, obj.z), (obj.x + pw2 + sway, obj.y + 0.25, obj.z), (obj.x - pw2 + sway, obj.y + 0.25, obj.z), (obj.x + tail_whip, tip_y, obj.z), c0=c_dark, normal=(0.0, 0.0, 1.0), mat_type=0.0)
        for side in (-1.0, 1.0):
            tx = obj.x + side * (pw2 - 0.05)
            _emit_quad(verts, (tx - 0.025 + sway, obj.y + 0.26, obj.z + 0.01), (tx + 0.025 + sway, obj.y + 0.26, obj.z + 0.01), (tx + 0.025, top_y - 0.05, obj.z + 0.01), (tx - 0.025, top_y - 0.05, obj.z + 0.01), c0=c_gold, normal=(0.0, 0.0, 1.0), mat_type=0.0)
        cy_crest = obj.y + obj.height * 0.56
        cx_crest = obj.x + sway * 0.45
        _emit_quad(verts, (cx_crest - 0.14, cy_crest, obj.z + 0.015), (cx_crest, cy_crest - 0.20, obj.z + 0.015), (cx_crest + 0.14, cy_crest, obj.z + 0.015), (cx_crest, cy_crest + 0.20, obj.z + 0.015), c0=c_gold, normal=(0.0, 0.0, 1.0), mat_type=3.0)

    elif obj.prop_type == "brazier":
        base_y = obj.y + obj.height * 0.92
        flame_lean = wind_dir * max(0.0, wind_strength - 0.8) * 0.11 * gust_pulse
        flick1 = math.sin(elapsed * (11.0 + wind_strength * 2.5) + obj.sway_phase) * (0.05 + wind_strength * 0.015)
        flick2 = math.cos(elapsed * (14.5 + wind_strength * 3.0) + obj.sway_phase) * 0.05
        fh = 0.62 + 0.10 * math.sin(elapsed * 8.5 + obj.sway_phase)
        _emit_quad(verts, (obj.x - pw2 * 0.85, base_y, obj.z + 0.04), (obj.x + pw2 * 0.85, base_y, obj.z + 0.04), (obj.x + 0.08 + flick1 + flame_lean, base_y + fh, obj.z + 0.04), (obj.x - 0.08 + flick1 + flame_lean, base_y + fh, obj.z + 0.04), c0=(0.98, 0.42, 0.12, 0.94), c1=(0.98, 0.42, 0.12, 0.94), c2=(1.0, 0.78, 0.24, 0.88), c3=(1.0, 0.78, 0.24, 0.88), normal=(0.0, 0.0, 1.0), mat_type=3.0)
        _emit_quad(verts, (obj.x - pw2 * 0.45, base_y + 0.02, obj.z + 0.05), (obj.x + pw2 * 0.45, base_y + 0.02, obj.z + 0.05), (obj.x + 0.04 + flick2 + flame_lean * 0.75, base_y + fh * 0.64, obj.z + 0.05), (obj.x - 0.04 + flick2 + flame_lean * 0.75, base_y + fh * 0.64, obj.z + 0.05), c0=(1.0, 0.94, 0.68, 0.98), normal=(0.0, 0.0, 1.0), mat_type=3.0)

    elif obj.prop_type == "chandelier":
        steady_lean = wind_dir * eff_amp * 1.15 * gust_pulse
        sway = steady_lean + math.sin(elapsed * (1.9 + wind_strength * 0.85) + obj.sway_phase) * eff_amp
        top_y = obj.y + obj.height
        _emit_quad(verts, (obj.x - 0.025, obj.y + 0.22, obj.z), (obj.x + 0.025, obj.y + 0.22, obj.z), (obj.x + 0.025, top_y, obj.z), (obj.x - 0.025, top_y, obj.z), c0=(0.30, 0.28, 0.34, 0.95), normal=(0.0, 0.0, 1.0), mat_type=0.0)
        _emit_quad(verts, (obj.x - pw2 + sway, obj.y + 0.14, obj.z + 0.02), (obj.x + pw2 + sway, obj.y + 0.14, obj.z + 0.02), (obj.x + pw2 * 0.85 + sway, obj.y + 0.24, obj.z + 0.02), (obj.x - pw2 * 0.85 + sway, obj.y + 0.24, obj.z + 0.02), c0=(*obj.color_primary, 1.0), normal=(0.0, 0.0, 1.0), mat_type=0.0)
        _emit_quad(verts, (obj.x - 0.12 + sway, obj.y + 0.04, obj.z + 0.03), (obj.x + 0.12 + sway, obj.y + 0.04, obj.z + 0.03), (obj.x + 0.10 + sway, obj.y + 0.22, obj.z + 0.03), (obj.x - 0.10 + sway, obj.y + 0.22, obj.z + 0.03), c0=(1.0, 0.86, 0.44, 0.98), normal=(0.0, 0.0, 1.0), mat_type=3.0)

    else:
        steady_lean = wind_dir * eff_amp * 1.15 * gust_pulse
        sway = steady_lean + math.sin(elapsed * (2.4 + wind_strength * 1.2) + obj.sway_phase) * eff_amp
        c1 = (*obj.color_primary, 0.96)
        c2 = (*obj.color_secondary, 0.96)
        _emit_quad(verts, (obj.x - pw2 + sway, obj.y, obj.z), (obj.x + pw2 + sway, obj.y, obj.z), (obj.x + pw2, obj.y + obj.height, obj.z), (obj.x - pw2, obj.y + obj.height, obj.z), c0=c2, c1=c2, c2=c1, c3=c1, normal=(0.0, 0.0, 1.0), mat_type=0.0)


def draw_transparent_prop(
    world: WorldConstruct,
    obj: StageProp,
    elapsed: float,
    draw_batch: BatchDrawFn,
    prog: Optional[Any] = None,
):
    verts: List[float] = []
    atmo = world.atmosphere if isinstance(world.atmosphere, dict) else {}
    wind_cfg = atmo.get("Wind") if isinstance(atmo.get("Wind"), dict) else {}
    _append_transparent_prop_verts(
        verts,
        obj,
        elapsed,
        float(wind_cfg.get("Strength", 1.0)),
        float(wind_cfg.get("Direction", 0.0)),
        float(wind_cfg.get("GustFrequency", 1.0)),
    )
    if verts:
        draw_batch(_pack_floats(verts), None, prog)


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
    bob = math.sin(elapsed * 3.2 + actor.x) * 0.032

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


def render_atmosphere_particles(atmo: Dict[str, Any], elapsed: float, draw_batch: BatchDrawFn):
    verts: List[float] = []
    astro_cfg = atmo.get("AstrolabeBackdrop") if isinstance(atmo.get("AstrolabeBackdrop"), dict) else {}
    wind_cfg = atmo.get("Wind") if isinstance(atmo.get("Wind"), dict) else {}
    wind_strength = float(wind_cfg.get("Strength", 1.0))
    wind_dir = float(wind_cfg.get("Direction", 0.0))

    sb_col_raw = atmo.get("SunbeamColor", [1.0, 0.88, 0.62])
    sb_r, sb_g, sb_b = float(sb_col_raw[0]), float(sb_col_raw[1]), float(sb_col_raw[2])

    if astro_cfg.get("Sunbeams", True):
        sb_g2 = min(1.0, sb_g + 0.04)
        sb_b2 = min(1.0, sb_b + 0.10)
        for idx, bx in enumerate((-6.8, -2.4, 2.0, 6.4)):
            pulse = 0.045 + 0.020 * math.sin(elapsed * 1.4 + idx * 1.7)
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

    if wind_cfg.get("WindStreaks", False) and wind_strength > 1.2:
        eff_dir = 1.0 if wind_dir >= 0.0 else -1.0
        w_mult = wind_strength * 0.55
        for s_idx in range(14):
            s_speed = (0.34 + (s_idx % 5) * 0.08) * w_mult
            s_phase = (elapsed * s_speed + s_idx * 0.29) % 1.0
            sx = eff_dir * (-12.5 + s_phase * 25.0)
            sy = 0.45 + ((s_idx * 1.37) % 4.3) + math.sin(elapsed * 3.5 + s_idx) * 0.18
            sz = -2.2 + ((s_idx * 3) % 9) * 0.45
            streak_len = 1.15 + (s_idx % 3) * 0.55
            alpha = math.sin(s_phase * math.pi) * 0.24
            _emit_quad(
                verts,
                (sx - streak_len, sy - 0.014, sz),
                (sx + streak_len, sy + 0.022, sz),
                (sx + streak_len, sy + 0.036, sz),
                (sx - streak_len, sy - 0.002, sz),
                c0=(1.0, 0.92, 0.76, 0.0),
                c1=(1.0, 0.92, 0.76, alpha),
                c2=(1.0, 0.92, 0.76, alpha),
                c3=(1.0, 0.92, 0.76, 0.0),
                normal=(0.0, 0.0, 1.0),
                mat_type=3.0,
            )

    part_cfg = atmo.get("Particles") if isinstance(atmo.get("Particles"), dict) else {}
    p_count = min(96, max(0, int(part_cfg.get("Count", 48))))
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
            py = 0.25 + ((i * 0.73) % 4.4) + math.sin(elapsed * 2.8 + i * 1.3) * 0.32
            pz = -2.1 + ((i * 7) % 11) * 0.34
            alpha = math.sin(phase * math.pi) * 0.85
            rad = 0.045 + (i % 3) * 0.018
            _emit_quad(verts, (px - rad, py - rad, pz), (px + rad, py - rad, pz), (px + rad, py + rad, pz), (px - rad, py + rad, pz), c0=(pr, pg, pb, alpha), mat_type=2.0)
    else:
        for i in range(p_count):
            speed = 0.28 + (i % 7) * 0.06
            phase = (elapsed * speed + i * 0.37) % 1.0
            px = math.sin(i * 12.9898) * 8.2 + math.sin(elapsed * 1.2 + i) * 0.35
            py = 0.15 + phase * 4.6
            pz = -1.8 + ((i * 7) % 10) * 0.32
            alpha = math.sin(phase * math.pi) * 0.78
            rad = 0.045 + (i % 3) * 0.018
            _emit_quad(verts, (px - rad, py - rad, pz), (px + rad, py - rad, pz), (px + rad, py + rad, pz), (px - rad, py + rad, pz), c0=(pr, pg, pb, alpha), mat_type=2.0)

    if verts:
        draw_batch(_pack_floats(verts), None, None)


def render_transparent_billboards(
    world: WorldConstruct,
    elapsed: float,
    draw_batch: BatchDrawFn,
    get_sprite_tex: TexLookupFn,
    scene_prog: Any,
):
    atmo = world.atmosphere if isinstance(world.atmosphere, dict) else {}
    arch = atmo.get("Architecture") if isinstance(atmo.get("Architecture"), dict) else {}
    runes_cfg = arch.get("TacticalRunes") if isinstance(arch.get("TacticalRunes"), dict) else {}
    wind_cfg = atmo.get("Wind") if isinstance(atmo.get("Wind"), dict) else {}
    wind_strength = float(wind_cfg.get("Strength", 1.0))
    wind_dir = float(wind_cfg.get("Direction", 0.0))
    gust_freq = float(wind_cfg.get("GustFrequency", 1.0))

    ground_verts: List[float] = []

    for prop in world.props:
        if prop.prop_type == "pillar":
            gy = world.get_ground_height(prop.x, prop.z)
            if gy is not None:
                _emit_quad(ground_verts, (prop.x - prop.width * 0.68, gy + 0.018, prop.z + 0.22), (prop.x + prop.width * 0.68, gy + 0.018, prop.z + 0.22), (prop.x + prop.width * 0.68, gy + 0.018, prop.z - 0.62), (prop.x - prop.width * 0.68, gy + 0.018, prop.z - 0.62), c0=(0.03, 0.04, 0.07, 0.28), mat_type=2.0)
        elif prop.prop_type == "brazier":
            flick = 0.92 + 0.08 * math.sin(elapsed * 9.0 + prop.sway_phase)
            _emit_quad(ground_verts, (prop.x - 1.55 * flick, prop.y + 0.024, prop.z + 1.15 * flick), (prop.x + 1.55 * flick, prop.y + 0.024, prop.z + 1.15 * flick), (prop.x + 1.55 * flick, prop.y + 0.024, prop.z - 1.15 * flick), (prop.x - 1.55 * flick, prop.y + 0.024, prop.z - 1.15 * flick), c0=(1.0, 0.62, 0.20, 0.34), mat_type=2.0)

    if world.mode == "combat" and runes_cfg.get("Enabled", True) and runes_cfg.get("CenterAstrolabe", True):
        _emit_ground_ring(ground_verts, 0.0, 0.025, 0.0, 1.18, 1.28, 0.72, 0.78, (0.94, 0.78, 0.34, 0.68), segs=36, rot=elapsed * 0.25)
        _emit_ground_ring(ground_verts, 0.0, 0.025, 0.0, 0.76, 0.82, 0.46, 0.50, (0.94, 0.78, 0.34, 0.48), segs=28, rot=-elapsed * 0.35)

    if world.mode == "combat" and runes_cfg.get("Enabled", True) and runes_cfg.get("SlotCircles", True):
        for slot in world.formations:
            is_p = slot.faction == "player"
            scol = (0.30, 0.70, 0.98, 0.58) if is_p else (0.94, 0.28, 0.30, 0.58)
            _emit_ground_ring(ground_verts, slot.x, slot.y + 0.024, slot.z, 0.46, 0.53, 0.25, 0.29, scol, segs=24, rot=elapsed * (0.4 if is_p else -0.4))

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
            _emit_ground_ring(ground_verts, actor.x, actor.y + 0.026, actor.z, 0.62, 0.71, 0.34, 0.39, (1.0, 0.84, 0.34, 0.95), segs=28, rot=elapsed * 1.1)

    if ground_verts:
        draw_batch(_pack_floats(ground_verts), None, None)

    # Gabungkan semua item terurut kedalaman Z; batch seluruh geometri non-tekstur secara berurutan
    render_items: List[Tuple[float, int, Any]] = []
    for prop in world.props:
        if prop.prop_type in ("banner", "chandelier", "chain", "foliage", "brazier"):
            render_items.append((prop.z, 0, prop))
    for trig in world.triggers:
        if not (trig.triggered and not trig.repeatable):
            render_items.append((trig.z, 1, trig))
    for actor in world.actors:
        render_items.append((actor.z, 2, actor))
    render_items.sort(key=lambda item: item[0])

    untextured_verts: List[float] = []
    trig_pulse = 0.88 + 0.14 * math.sin(elapsed * 4.0)

    for _, kind, obj in render_items:
        if kind == 0:
            _append_transparent_prop_verts(untextured_verts, obj, elapsed, wind_strength, wind_dir, gust_freq)
        elif kind == 1:
            gy = world.get_ground_height(obj.x, obj.z) or obj.y
            rx = obj.radius_x * 0.72 * trig_pulse
            rz = obj.radius_z * 0.62 * trig_pulse
            _emit_quad(untextured_verts, (obj.x - rx, gy + 0.026, obj.z + rz), (obj.x + rx, gy + 0.026, obj.z + rz), (obj.x + rx, gy + 0.026, obj.z - rz), (obj.x - rx, gy + 0.026, obj.z - rz), c0=(*obj.color, 0.85), mat_type=2.0)
            if obj.trigger_type in ("ZoneTransition", "StageFinish"):
                _emit_quad(untextured_verts, (obj.x - 0.55, gy, obj.z - 0.55), (obj.x + 0.55, gy, obj.z - 0.55), (obj.x + 0.55, gy + 2.35, obj.z - 0.55), (obj.x - 0.55, gy + 2.35, obj.z - 0.55), c0=(*obj.color, 0.85), normal=(0.0, 0.0, 1.0), mat_type=3.0)
        elif kind == 2:
            is_sel = obj.actor_id == selected_id
            is_hov = obj.actor_id == hovered_id
            bob = math.sin(elapsed * 3.2 + obj.x) * 0.032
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

    render_atmosphere_particles(atmo, elapsed, draw_batch)