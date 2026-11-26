from __future__ import annotations

from array import array
import math
from typing import List
from ..WorldConstruct import WorldConstruct
from .GeometryBatcher import push_quad, push_ring_2d


def _pack_verts(verts: List[float]) -> bytes:
    if not verts:
        return b""
    return array("f", verts).tobytes()


def build_static_opaque_vertices(world: WorldConstruct) -> bytes:
    """Membangun mesh opaque statis ruang dunia (platform, pilar, arsitektur) sekali per map."""
    verts: List[float] = []
    theme = world.theme
    atmo = world.atmosphere if isinstance(world.atmosphere, dict) else {}
    arch = atmo.get("Architecture") if isinstance(atmo.get("Architecture"), dict) else {}
    gold_col = (*theme.trim_gold, 1.0)

    # 1. Platforms + Multi-Tiered Stepped Plinth + Carved Apron + Central Dais
    for seg in world.platforms:
        y0 = seg.y_top
        fy_bot = y0 - seg.front_height
        push_quad(
            verts, (seg.x_min, y0, seg.z_max), (seg.x_max, y0, seg.z_max), (seg.x_max, y0, seg.z_min), (seg.x_min, y0, seg.z_min),
            c0=(min(1.0, seg.top_color[0] * 1.10), min(1.0, seg.top_color[1] * 1.10), min(1.0, seg.top_color[2] * 1.12), 1.0),
            c1=(min(1.0, seg.top_color[0] * 1.10), min(1.0, seg.top_color[1] * 1.10), min(1.0, seg.top_color[2] * 1.12), 1.0),
            c2=(seg.top_color[0] * 0.76, seg.top_color[1] * 0.76, seg.top_color[2] * 0.82, 1.0),
            c3=(seg.top_color[0] * 0.76, seg.top_color[1] * 0.76, seg.top_color[2] * 0.82, 1.0),
            normal=(0.0, 1.0, 0.0), mat_type=0.0,
        )

        seam_col = (seg.top_color[0] * 0.44, seg.top_color[1] * 0.44, seg.top_color[2] * 0.50, 1.0)
        gx = seg.x_min + 1.45
        while gx < seg.x_max - 0.2:
            push_quad(verts, (gx - 0.022, y0 + 0.004, seg.z_max), (gx + 0.022, y0 + 0.004, seg.z_max), (gx + 0.022, y0 + 0.004, seg.z_min), (gx - 0.022, y0 + 0.004, seg.z_min), c0=seam_col, normal=(0.0, 1.0, 0.0), mat_type=0.0)
            gx += 1.45

        gz = seg.z_min + 0.85
        while gz < seg.z_max - 0.2:
            push_quad(verts, (seg.x_min, y0 + 0.004, gz + 0.02), (seg.x_max, y0 + 0.004, gz + 0.02), (seg.x_max, y0 + 0.004, gz - 0.02), (seg.x_min, y0 + 0.004, gz - 0.02), c0=seam_col, normal=(0.0, 1.0, 0.0), mat_type=0.0)
            gz += 0.85

        if seg.has_carpet:
            pad_x = min(0.95, (seg.x_max - seg.x_min) * 0.08)
            pad_z = min(0.44, (seg.z_max - seg.z_min) * 0.20)
            push_quad(verts, (seg.x_min + pad_x - 0.16, y0 + 0.008, seg.z_max - pad_z + 0.09), (seg.x_max - pad_x + 0.16, y0 + 0.008, seg.z_max - pad_z + 0.09), (seg.x_max - pad_x + 0.16, y0 + 0.008, seg.z_min + pad_z - 0.09), (seg.x_min + pad_x - 0.16, y0 + 0.008, seg.z_min + pad_z - 0.09), c0=gold_col, normal=(0.0, 1.0, 0.0), mat_type=0.0)
            push_quad(verts, (seg.x_min + pad_x, y0 + 0.013, seg.z_max - pad_z), (seg.x_max - pad_x, y0 + 0.013, seg.z_max - pad_z), (seg.x_max - pad_x, y0 + 0.013, seg.z_min + pad_z), (seg.x_min + pad_x, y0 + 0.013, seg.z_min + pad_z), c0=(*seg.carpet_color, 1.0), normal=(0.0, 1.0, 0.0), mat_type=0.0)
            push_quad(verts, (seg.x_min + pad_x + 0.22, y0 + 0.016, seg.z_max - pad_z - 0.14), (seg.x_max - pad_x - 0.22, y0 + 0.016, seg.z_max - pad_z - 0.14), (seg.x_max - pad_x - 0.22, y0 + 0.016, seg.z_max - pad_z - 0.19), (seg.x_min + pad_x + 0.22, y0 + 0.016, seg.z_max - pad_z - 0.19), c0=gold_col, normal=(0.0, 1.0, 0.0), mat_type=0.0)
            push_quad(verts, (seg.x_min + pad_x + 0.22, y0 + 0.016, seg.z_min + pad_z + 0.19), (seg.x_max - pad_x - 0.22, y0 + 0.016, seg.z_min + pad_z + 0.19), (seg.x_max - pad_x - 0.22, y0 + 0.016, seg.z_min + pad_z + 0.14), (seg.x_min + pad_x + 0.22, y0 + 0.016, seg.z_min + pad_z + 0.14), c0=gold_col, normal=(0.0, 1.0, 0.0), mat_type=0.0)

        if world.mode == "combat" and arch.get("CenterDais", True):
            d_w = 1.45
            d_z = min(1.35, (seg.z_max - seg.z_min) * 0.34)
            push_quad(verts, (-d_w - 0.10, y0 + 0.018, d_z + 0.08), (d_w + 0.10, y0 + 0.018, d_z + 0.08), (d_w + 0.10, y0 + 0.018, -d_z - 0.08), (-d_w - 0.10, y0 + 0.018, -d_z - 0.08), c0=gold_col, normal=(0.0, 1.0, 0.0), mat_type=0.0)
            push_quad(verts, (-d_w, y0 + 0.022, d_z), (d_w, y0 + 0.022, d_z), (d_w, y0 + 0.022, -d_z), (-d_w, y0 + 0.022, -d_z), c0=(seg.top_color[0] * 1.16, seg.top_color[1] * 1.16, seg.top_color[2] * 1.22, 1.0), normal=(0.0, 1.0, 0.0), mat_type=0.0)

        push_quad(verts, (seg.x_min - 0.14, y0 - 0.055, seg.z_max + 0.06), (seg.x_max + 0.14, y0 - 0.055, seg.z_max + 0.06), (seg.x_max + 0.14, y0 + 0.018, seg.z_max + 0.06), (seg.x_min - 0.14, y0 + 0.018, seg.z_max + 0.06), c0=gold_col, normal=(0.0, 0.35, 0.94), mat_type=0.0)
        push_quad(
            verts, (seg.x_min - 0.12, fy_bot, seg.z_max + 0.04), (seg.x_max + 0.12, fy_bot, seg.z_max + 0.04), (seg.x_max + 0.12, y0 - 0.055, seg.z_max + 0.04), (seg.x_min - 0.12, y0 - 0.055, seg.z_max + 0.04),
            c0=(seg.front_color[0] * 0.78, seg.front_color[1] * 0.78, seg.front_color[2] * 0.84, 1.0),
            c1=(seg.front_color[0] * 0.78, seg.front_color[1] * 0.78, seg.front_color[2] * 0.84, 1.0),
            c2=(*seg.front_color, 1.0), c3=(*seg.front_color, 1.0), normal=(0.0, 0.0, 1.0), mat_type=0.0,
        )

        if arch.get("SteppedPlinth", True):
            bx = seg.x_min + 0.85
            while bx <= seg.x_max - 0.85:
                push_quad(verts, (bx - 0.16, fy_bot - 0.06, seg.z_max + 0.085), (bx + 0.16, fy_bot - 0.06, seg.z_max + 0.085), (bx + 0.14, y0 - 0.04, seg.z_max + 0.085), (bx - 0.14, y0 - 0.04, seg.z_max + 0.085), c0=(seg.top_color[0] * 0.92, seg.top_color[1] * 0.92, seg.top_color[2] * 0.96, 1.0), normal=(0.0, 0.0, 1.0), mat_type=0.0)
                push_quad(verts, (bx - 0.06, fy_bot + 0.08, seg.z_max + 0.095), (bx + 0.06, fy_bot + 0.08, seg.z_max + 0.095), (bx + 0.06, y0 - 0.12, seg.z_max + 0.095), (bx - 0.06, y0 - 0.12, seg.z_max + 0.095), c0=gold_col, normal=(0.0, 0.0, 1.0), mat_type=0.0)
                bx += 2.2

        side_col = (seg.front_color[0] * 0.72, seg.front_color[1] * 0.72, seg.front_color[2] * 0.78, 1.0)
        push_quad(verts, (seg.x_min, fy_bot, seg.z_min), (seg.x_min, fy_bot, seg.z_max), (seg.x_min, y0, seg.z_max), (seg.x_min, y0, seg.z_min), c0=side_col, normal=(-1.0, 0.0, 0.0), mat_type=0.0)
        push_quad(verts, (seg.x_max, fy_bot, seg.z_max), (seg.x_max, fy_bot, seg.z_min), (seg.x_max, y0, seg.z_min), (seg.x_max, y0, seg.z_max), c0=side_col, normal=(1.0, 0.0, 0.0), mat_type=0.0)

        if seg.underbelly_depth > 0.05:
            inset = min(2.1, (seg.x_max - seg.x_min) * 0.16)
            ub_y = fy_bot - seg.underbelly_depth
            push_quad(
                verts, (seg.x_min + inset, ub_y, seg.z_max - 0.14), (seg.x_max - inset, ub_y, seg.z_max - 0.14), (seg.x_max - 0.22, fy_bot, seg.z_max - 0.01), (seg.x_min + 0.22, fy_bot, seg.z_max - 0.01),
                c0=(seg.underbelly_color[0] * 0.62, seg.underbelly_color[1] * 0.62, seg.underbelly_color[2] * 0.70, 1.0),
                c1=(seg.underbelly_color[0] * 0.62, seg.underbelly_color[1] * 0.62, seg.underbelly_color[2] * 0.70, 1.0),
                c2=(*seg.underbelly_color, 1.0), c3=(*seg.underbelly_color, 1.0), normal=(0.0, -0.45, 0.89), mat_type=0.0,
            )

    # 2. Static Architectural Props
    for prop in world.props:
        if prop.prop_type == "obelisk":
            continue
        pw2 = prop.width * 0.5
        c_main = (*prop.color_primary, 1.0)
        c_dark = (*prop.color_secondary, 1.0)

        if prop.prop_type in ("pillar", "monolith"):
            push_quad(verts, (prop.x - pw2, prop.y, prop.z), (prop.x + pw2, prop.y, prop.z), (prop.x + pw2, prop.y + prop.height, prop.z), (prop.x - pw2, prop.y + prop.height, prop.z), c0=c_dark, c1=c_main, c2=c_main, c3=c_dark, normal=(0.0, 0.0, 1.0), mat_type=0.0)
            if prop.prop_type == "pillar":
                side_d = prop.width * 0.62
                push_quad(verts, (prop.x + pw2, prop.y, prop.z), (prop.x + pw2, prop.y, prop.z - side_d), (prop.x + pw2, prop.y + prop.height, prop.z - side_d), (prop.x + pw2, prop.y + prop.height, prop.z), c0=c_dark, normal=(1.0, 0.0, 0.0), mat_type=0.0)
                for by0, by1 in ((prop.y, prop.y + 0.28), (prop.y + prop.height - 0.30, prop.y + prop.height + 0.06)):
                    push_quad(verts, (prop.x - pw2 * 1.30, by0, prop.z + 0.07), (prop.x + pw2 * 1.30, by0, prop.z + 0.07), (prop.x + pw2 * 1.30, by1, prop.z + 0.07), (prop.x - pw2 * 1.30, by1, prop.z + 0.07), c0=c_main, normal=(0.0, 0.25, 0.96), mat_type=0.0)
                for gy_ring in (prop.y + 0.30, prop.y + prop.height - 0.32):
                    push_quad(verts, (prop.x - pw2 * 1.15, gy_ring, prop.z + 0.08), (prop.x + pw2 * 1.15, gy_ring, prop.z + 0.08), (prop.x + pw2 * 1.15, gy_ring + 0.06, prop.z + 0.08), (prop.x - pw2 * 1.15, gy_ring + 0.06, prop.z + 0.08), c0=gold_col, normal=(0.0, 0.0, 1.0), mat_type=0.0)
        elif prop.prop_type == "entablature":
            push_quad(verts, (prop.x - pw2, prop.y, prop.z), (prop.x + pw2, prop.y, prop.z), (prop.x + pw2, prop.y + prop.height, prop.z), (prop.x - pw2, prop.y + prop.height, prop.z), c0=c_main, normal=(0.0, 0.0, 1.0), mat_type=0.0)
            for my in (prop.y, prop.y + prop.height - 0.08):
                push_quad(verts, (prop.x - pw2 - 0.12, my, prop.z + 0.04), (prop.x + pw2 + 0.12, my, prop.z + 0.04), (prop.x + pw2 + 0.12, my + 0.08, prop.z + 0.04), (prop.x - pw2 - 0.12, my + 0.08, prop.z + 0.04), c0=c_dark, normal=(0.0, 0.0, 1.0), mat_type=0.0)
        elif prop.prop_type == "stained_glass":
            push_quad(verts, (prop.x - pw2 - 0.10, prop.y, prop.z - 0.02), (prop.x + pw2 + 0.10, prop.y, prop.z - 0.02), (prop.x + pw2 + 0.10, prop.y + prop.height, prop.z - 0.02), (prop.x - pw2 - 0.10, prop.y + prop.height, prop.z - 0.02), c0=(0.16, 0.17, 0.22, 1.0), normal=(0.0, 0.0, 1.0), mat_type=0.0)
            push_quad(verts, (prop.x - pw2, prop.y + 0.12, prop.z), (prop.x + pw2, prop.y + 0.12, prop.z), (prop.x + pw2, prop.y + prop.height - 0.12, prop.z), (prop.x - pw2, prop.y + prop.height - 0.12, prop.z), c0=(*prop.color_secondary, 0.92), c1=(*prop.color_secondary, 0.92), c2=(*prop.color_primary, 0.96), c3=(*prop.color_primary, 0.96), normal=(0.0, 0.0, 1.0), mat_type=3.0)
            push_quad(verts, (prop.x - 0.04, prop.y, prop.z + 0.01), (prop.x + 0.04, prop.y, prop.z + 0.01), (prop.x + 0.04, prop.y + prop.height, prop.z + 0.01), (prop.x - 0.04, prop.y + prop.height, prop.z + 0.01), c0=gold_col, normal=(0.0, 0.0, 1.0), mat_type=0.0)
        elif prop.prop_type == "brazier":
            push_quad(verts, (prop.x - pw2 * 0.85, prop.y, prop.z), (prop.x + pw2 * 0.85, prop.y, prop.z), (prop.x + pw2 * 0.55, prop.y + prop.height * 0.68, prop.z), (prop.x - pw2 * 0.55, prop.y + prop.height * 0.68, prop.z), c0=c_main, normal=(0.0, 0.0, 1.0), mat_type=0.0)
            push_quad(verts, (prop.x - pw2 * 1.15, prop.y + prop.height * 0.68, prop.z + 0.03), (prop.x + pw2 * 1.15, prop.y + prop.height * 0.68, prop.z + 0.03), (prop.x + pw2 * 1.30, prop.y + prop.height, prop.z + 0.03), (prop.x - pw2 * 1.30, prop.y + prop.height, prop.z + 0.03), c0=c_dark, normal=(0.0, 0.2, 0.98), mat_type=0.0)

    return _pack_verts(verts)


def build_parallax_vista_vertices(world: WorldConstruct, cam_x: float) -> bytes:
    """Membangun latar jauh parallax (cathedral spires & matahari) yang hanya bergeser saat cam_x berubah."""
    atmo = world.atmosphere if isinstance(world.atmosphere, dict) else {}
    vista_type = str(atmo.get("DistantVista", "cathedral_spires"))
    if vista_type == "none":
        return b""

    verts: List[float] = []
    theme = world.theme
    st = theme.sky_top_color

    far_col = (
        st[0] * 0.55 + theme.fog_color[0] * 0.45,
        st[1] * 0.55 + theme.fog_color[1] * 0.45,
        st[2] * 0.62 + theme.fog_color[2] * 0.45,
        1.0,
    )
    mid_col = (
        st[0] * 0.35 + theme.fog_color[0] * 0.65,
        st[1] * 0.35 + theme.fog_color[1] * 0.65,
        st[2] * 0.42 + theme.fog_color[2] * 0.65,
        1.0,
    )

    if vista_type == "grand_sanctum_sky":
        sun_cx = cam_x * 0.65
        sun_cy = theme.ring_center_y + 0.65
        push_ring_2d(verts, sun_cx, sun_cy, -13.6, 0.0, 2.40, (1.0, 0.95, 0.70, 0.98), (1.0, 0.58, 0.18, 0.88), segs=56)
        push_ring_2d(
            verts, sun_cx, sun_cy, -13.9, 2.40, 5.40,
            (1.0, 0.52, 0.18, 0.44),
            (theme.sky_horizon_color[0], theme.sky_horizon_color[1], theme.sky_horizon_color[2], 0.0),
            segs=56,
        )

    px_far = cam_x * 0.45
    base_far_y = -1.6 if vista_type == "grand_sanctum_sky" else -3.5
    island_col = (far_col[0] * 0.76, far_col[1] * 0.74, far_col[2] * 0.80, 1.0)
    is_grand = vista_type == "grand_sanctum_sky"
    for k in range(-14, 15):
        bx = px_far + k * 2.55
        bh = 3.2 + (abs(k * 7) % 5) * 1.15
        bw = 0.95 + (abs(k * 3) % 3) * 0.35
        push_quad(verts, (bx - bw, base_far_y, -19.5), (bx + bw, base_far_y, -19.5), (bx + bw * 0.72, bh, -19.5), (bx - bw * 0.72, bh, -19.5), c0=far_col, normal=(0.0, 0.0, 1.0), mat_type=3.0)
        push_quad(verts, (bx - bw * 0.78, bh, -19.5), (bx + bw * 0.78, bh, -19.5), (bx + 0.04, bh + 1.85, -19.5), (bx - 0.04, bh + 1.85, -19.5), c0=far_col, normal=(0.0, 0.0, 1.0), mat_type=3.0)
        if is_grand and (k % 2 == 0):
            push_quad(
                verts,
                (bx - 0.18, base_far_y - 2.35, -19.5), (bx + 0.18, base_far_y - 2.35, -19.5),
                (bx + bw * 0.96, base_far_y, -19.5), (bx - bw * 0.96, base_far_y, -19.5),
                c0=island_col, normal=(0.0, 0.0, 1.0), mat_type=3.0,
            )

    px_mid = cam_x * 0.25
    base_mid_y = -1.8 if is_grand else -3.5
    for k in range(-11, 12):
        bx = px_mid + k * 3.1
        bh = 1.9 + (abs(k * 5) % 4) * 0.85
        bw = 1.25
        push_quad(verts, (bx - bw, base_mid_y, -15.5), (bx + bw, base_mid_y, -15.5), (bx + bw * 0.85, bh, -15.5), (bx - bw * 0.85, bh, -15.5), c0=mid_col, normal=(0.0, 0.0, 1.0), mat_type=3.0)

    return _pack_verts(verts)


def build_dynamic_opaque_vertices(world: WorldConstruct, cam_x: float, elapsed: float) -> bytes:
    """Membangun elemen opaque teranimasi (astrolabe, awan, obelisk melayang) tiap frame."""
    verts: List[float] = []
    theme = world.theme
    atmo = world.atmosphere if isinstance(world.atmosphere, dict) else {}
    vista_type = str(atmo.get("DistantVista", "cathedral_spires"))

    if vista_type != "none" and (atmo.get("CloudSea", False) or vista_type == "grand_sanctum_sky"):
        wind_cfg = atmo.get("Wind") if isinstance(atmo.get("Wind"), dict) else {}
        w_speed = float(wind_cfg.get("Strength", 1.0)) * float(wind_cfg.get("Direction", 1.0))
        cloud_warm = (min(1.0, theme.sky_horizon_color[0] * 0.96), min(1.0, theme.sky_horizon_color[1] * 0.88), min(1.0, theme.sky_horizon_color[2] * 0.92), 0.82)
        cloud_deep = (theme.fog_color[0] * 0.72, theme.fog_color[1] * 0.68, theme.fog_color[2] * 0.78, 0.92)
        for layer_idx, (cz, cy_base, scale_x) in enumerate(((-16.8, -1.75, 1.28), (-12.6, -2.45, 1.0))):
            drift = (elapsed * (0.28 + layer_idx * 0.14) * w_speed) % 6.0
            base_cam = cam_x * (0.35 - layer_idx * 0.1) + drift
            step_x = 4.2 * scale_x
            cw = 2.75 * scale_x
            for c_idx in range(-9, 10):
                cx_c = base_cam + c_idx * step_x
                ch = 0.72 + (abs(c_idx * 3 + layer_idx) % 3) * 0.24
                push_quad(verts, (cx_c - cw, cy_base - ch * 0.6, cz), (cx_c + cw, cy_base - ch * 0.6, cz), (cx_c + cw * 0.78, cy_base + ch, cz), (cx_c - cw * 0.78, cy_base + ch, cz), c0=cloud_deep, c1=cloud_deep, c2=cloud_warm, c3=cloud_warm, normal=(0.0, 0.0, 1.0), mat_type=3.0)

    astro_cfg = atmo.get("AstrolabeBackdrop") if isinstance(atmo.get("AstrolabeBackdrop"), dict) else {}
    if theme.ring_style != "none" and astro_cfg.get("Enabled", True):
        ring_cx = cam_x * 0.65
        ring_cy = theme.ring_center_y + 0.65
        pulse = 1.0 + 0.025 * math.sin(elapsed * 2.2)
        r_in = theme.ring_inner_radius * pulse
        r_out = theme.ring_outer_radius * pulse
        c_in = (min(1.0, theme.ring_color_inner[0] * 1.18), min(1.0, theme.ring_color_inner[1] * 1.18), min(1.0, theme.ring_color_inner[2] * 1.18), 0.96)
        c_out = (*theme.ring_color_outer, 0.90)
        gold_ring = (*theme.trim_gold, 0.95)

        if int(astro_cfg.get("Rings", 3)) >= 4:
            push_ring_2d(verts, ring_cx, ring_cy, -11.5, r_out * 1.38, r_out * 1.48, c_out, gold_ring, segs=72, rot=-elapsed * 0.08, tooth_amp=0.055, tooth_freq=24.0)
            spoke_col = (*theme.trim_gold, 0.55)
            r_min_sp = r_in * 0.62
            r_max_sp = r_out * 1.42
            for sp in range(8):
                ang = elapsed * 0.10 + sp * (math.pi / 4.0)
                dx, dy = math.cos(ang), math.sin(ang)
                nx, ny = -dy * 0.032, dx * 0.032
                push_quad(verts, (ring_cx + dx * r_min_sp - nx, ring_cy + dy * r_min_sp - ny, -11.35), (ring_cx + dx * r_max_sp - nx, ring_cy + dy * r_max_sp - ny, -11.35), (ring_cx + dx * r_max_sp + nx, ring_cy + dy * r_max_sp + ny, -11.35), (ring_cx + dx * r_min_sp + nx, ring_cy + dy * r_min_sp + ny, -11.35), c0=spoke_col, normal=(0.0, 0.0, 1.0), mat_type=3.0)

        push_ring_2d(verts, ring_cx, ring_cy, -11.2, r_out * 1.16, r_out * 1.25, gold_ring, c_out, segs=64, rot=elapsed * 0.12, tooth_amp=0.045, tooth_freq=18.0)
        push_ring_2d(verts, ring_cx, ring_cy, -10.8, r_in, r_out, c_in, c_out, segs=56, rot=-elapsed * 0.18, tooth_amp=0.03, tooth_freq=10.0)
        push_ring_2d(verts, ring_cx, ring_cy, -10.4, r_in * 0.56, r_in * 0.64, c_in, gold_ring, segs=48, rot=elapsed * 0.28, tooth_amp=0.02, tooth_freq=8.0)

    for prop in world.props:
        if prop.prop_type != "obelisk":
            continue
        pw2 = prop.width * 0.5
        c_main = (*prop.color_primary, 1.0)
        c_dark = (*prop.color_secondary, 1.0)
        hover_y = prop.y + math.sin(elapsed * 2.1 + prop.sway_phase) * 0.09
        shaft_top = hover_y + prop.height * 0.80
        push_quad(verts, (prop.x - pw2, hover_y, prop.z), (prop.x + pw2, hover_y, prop.z), (prop.x + pw2 * 0.68, shaft_top, prop.z), (prop.x - pw2 * 0.68, shaft_top, prop.z), c0=c_main, normal=(0.0, 0.0, 1.0), mat_type=0.0)
        push_quad(verts, (prop.x - pw2 * 0.72, shaft_top, prop.z + 0.01), (prop.x + pw2 * 0.72, shaft_top, prop.z + 0.01), (prop.x + 0.03, hover_y + prop.height, prop.z + 0.01), (prop.x - 0.03, hover_y + prop.height, prop.z + 0.01), c0=c_dark, normal=(0.0, 0.2, 0.98), mat_type=0.0)
        pulse_g = 0.82 + 0.18 * math.sin(elapsed * 3.4 + prop.sway_phase)
        gc = prop.glow_color or theme.trim_gold
        push_quad(verts, (prop.x - 0.05, hover_y + 0.22, prop.z + 0.02), (prop.x + 0.05, hover_y + 0.22, prop.z + 0.02), (prop.x + 0.04, shaft_top - 0.15, prop.z + 0.02), (prop.x - 0.04, shaft_top - 0.15, prop.z + 0.02), c0=(gc[0] * pulse_g, gc[1] * pulse_g, gc[2] * pulse_g, 0.96), normal=(0.0, 0.0, 1.0), mat_type=3.0)

    return _pack_verts(verts)


def build_opaque_world_vertices(world: WorldConstruct, cam_x: float, elapsed: float) -> bytes:
    return (
        build_static_opaque_vertices(world)
        + build_parallax_vista_vertices(world, cam_x)
        + build_dynamic_opaque_vertices(world, cam_x, elapsed)
    )