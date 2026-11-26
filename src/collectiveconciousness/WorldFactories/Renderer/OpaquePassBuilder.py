from __future__ import annotations

from array import array
import math
from typing import Any, List, Optional, Tuple
from ..WorldConstruct import FastTrigLUT, StageProp, WorldConstruct
from .GeometryBatcher import push_quad, push_ring_2d

_LAST_DYN_OPAQUE_KEY: Optional[Tuple[Any, ...]] = None
_LAST_DYN_OPAQUE_BYTES: bytes = b""


def _pack_verts(verts: List[float]) -> bytes:
    if not verts:
        return b""
    return array("f", verts).tobytes()


def _prop_sub_uvs(
    prop: StageProp,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
) -> Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float], Tuple[float, float]]:
    w = max(0.001, prop.width)
    h = max(0.001, prop.height)
    hw = w * 0.5
    u0 = max(0.0, min(1.0, (x0 + hw) / w))
    u1 = max(0.0, min(1.0, (x1 + hw) / w))
    v0 = max(0.0, min(1.0, y0 / h))
    v1 = max(0.0, min(1.0, y1 / h))
    return ((u0, v0), (u1, v0), (u1, v1), (u0, v1))


def _emit_static_subdivided_prop(verts: List[float], prop: StageProp, skip_animated: bool = False):
    px, py, pz = prop.x, prop.y, prop.z
    for q in prop.sub_quads:
        if skip_animated and (q.sway_top != 0.0 or q.sway_bot != 0.0 or q.z_ripple_amp != 0.0):
            continue
        uvs = _prop_sub_uvs(prop, q.x0, q.y0, q.x1, q.y1)
        mat = 3.0 if q.emissive else 0.0
        col = (q.color[0], q.color[1], q.color[2], q.alpha)
        push_quad(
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


def _emit_gpu_hovering_obelisk(verts: List[float], prop: StageProp, fallback_gold: Tuple[float, float, float]):
    """
    Mengunggah obelisk ke GPU Static VBO dengan mat_type 5.0 (batu) & 5.2 (rune emissive).
    Gerakan melayang Y dan denyut cahaya dikerjakan 100% oleh Vertex Shader (0 beban CPU/frame).
    """
    px, py, pz = prop.x, prop.y, prop.z
    normal_params = (prop.sway_phase, 0.09, 1.0)
    if prop.is_subdivided:
        for q in prop.sub_quads:
            uvs = _prop_sub_uvs(prop, q.x0, q.y0, q.x1, q.y1)
            mat = 5.2 if q.emissive else 5.0
            col = (q.color[0], q.color[1], q.color[2], q.alpha)
            push_quad(
                verts,
                (px + q.x0, py + q.y0, pz + q.z_off),
                (px + q.x1, py + q.y0, pz + q.z_off),
                (px + q.x1, py + q.y1, pz + q.z_off),
                (px + q.x0, py + q.y1, pz + q.z_off),
                c0=col,
                normal=normal_params,
                mat_type=mat,
                uvs=uvs,
            )
    else:
        pw2 = prop.width * 0.5
        c_main = (*prop.color_primary, 1.0)
        c_dark = (*prop.color_secondary, 1.0)
        shaft_top = py + prop.height * 0.80
        push_quad(verts, (px - pw2, py, pz), (px + pw2, py, pz), (px + pw2 * 0.68, shaft_top, pz), (px - pw2 * 0.68, shaft_top, pz), c0=c_main, normal=normal_params, mat_type=5.0)
        push_quad(verts, (px - pw2 * 0.72, shaft_top, pz + 0.01), (px + pw2 * 0.72, shaft_top, pz + 0.01), (px + 0.03, py + prop.height, pz + 0.01), (px - 0.03, py + prop.height, pz + 0.01), c0=c_dark, normal=normal_params, mat_type=5.0)
        gc = prop.glow_color or fallback_gold
        push_quad(verts, (px - 0.05, py + 0.22, pz + 0.02), (px + 0.05, py + 0.22, pz + 0.02), (px + 0.04, shaft_top - 0.15, pz + 0.02), (px - 0.04, shaft_top - 0.15, pz + 0.02), c0=(gc[0], gc[1], gc[2], 0.96), normal=normal_params, mat_type=5.2)


def build_static_opaque_vertices(world: WorldConstruct) -> bytes:
    verts: List[float] = []
    theme = world.theme
    atmo = world.atmosphere if isinstance(world.atmosphere, dict) else {}
    arch = atmo.get("Architecture") if isinstance(atmo.get("Architecture"), dict) else {}
    gold_col = (*theme.trim_gold, 1.0)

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

    for prop in world.props:
        if prop.prop_type in ("banner", "chandelier", "chain", "foliage"):
            continue
        pw2 = prop.width * 0.5
        c_main = (*prop.color_primary, 1.0)
        c_dark = (*prop.color_secondary, 1.0)

        if prop.prop_type == "obelisk":
            _emit_gpu_hovering_obelisk(verts, prop, theme.trim_gold)

        elif prop.prop_type == "pillar":
            side_d = prop.width * 0.62
            push_quad(verts, (prop.x + pw2 * 0.92, prop.y, prop.z), (prop.x + pw2 * 0.92, prop.y, prop.z - side_d), (prop.x + pw2 * 0.92, prop.y + prop.height, prop.z - side_d), (prop.x + pw2 * 0.92, prop.y + prop.height, prop.z), c0=c_dark, normal=(1.0, 0.0, 0.0), mat_type=0.0)
            push_quad(verts, (prop.x - pw2 * 0.92, prop.y, prop.z - side_d), (prop.x - pw2 * 0.92, prop.y, prop.z), (prop.x - pw2 * 0.92, prop.y + prop.height, prop.z), (prop.x - pw2 * 0.92, prop.y + prop.height, prop.z - side_d), c0=c_dark, normal=(-1.0, 0.0, 0.0), mat_type=0.0)
            if prop.is_subdivided:
                _emit_static_subdivided_prop(verts, prop)
            else:
                push_quad(verts, (prop.x - pw2, prop.y, prop.z), (prop.x + pw2, prop.y, prop.z), (prop.x + pw2, prop.y + prop.height, prop.z), (prop.x - pw2, prop.y + prop.height, prop.z), c0=c_dark, c1=c_main, c2=c_main, c3=c_dark, normal=(0.0, 0.0, 1.0), mat_type=0.0)

        elif prop.prop_type == "monolith":
            push_quad(verts, (prop.x - pw2, prop.y, prop.z), (prop.x + pw2, prop.y, prop.z), (prop.x + pw2, prop.y + prop.height, prop.z), (prop.x - pw2, prop.y + prop.height, prop.z), c0=c_dark, c1=c_main, c2=c_main, c3=c_dark, normal=(0.0, 0.0, 1.0), mat_type=0.0)

        elif prop.prop_type == "entablature":
            push_quad(verts, (prop.x - pw2, prop.y, prop.z), (prop.x + pw2, prop.y, prop.z), (prop.x + pw2, prop.y + prop.height, prop.z), (prop.x - pw2, prop.y + prop.height, prop.z), c0=c_main, normal=(0.0, 0.0, 1.0), mat_type=0.0)
            for my in (prop.y, prop.y + prop.height - 0.08):
                push_quad(verts, (prop.x - pw2 - 0.12, my, prop.z + 0.04), (prop.x + pw2 + 0.12, my, prop.z + 0.04), (prop.x + pw2 + 0.12, my + 0.08, prop.z + 0.04), (prop.x - pw2 - 0.12, my + 0.08, prop.z + 0.04), c0=c_dark, normal=(0.0, 0.0, 1.0), mat_type=0.0)

        elif prop.prop_type in ("stained_glass", "balustrade", "archway"):
            if prop.is_subdivided:
                _emit_static_subdivided_prop(verts, prop)
            elif prop.prop_type == "stained_glass":
                push_quad(verts, (prop.x - pw2 - 0.10, prop.y, prop.z - 0.02), (prop.x + pw2 + 0.10, prop.y, prop.z - 0.02), (prop.x + pw2 + 0.10, prop.y + prop.height, prop.z - 0.02), (prop.x - pw2 - 0.10, prop.y + prop.height, prop.z - 0.02), c0=(0.16, 0.17, 0.22, 1.0), normal=(0.0, 0.0, 1.0), mat_type=0.0)
                push_quad(verts, (prop.x - pw2, prop.y + 0.12, prop.z), (prop.x + pw2, prop.y + 0.12, prop.z), (prop.x + pw2, prop.y + prop.height - 0.12, prop.z), (prop.x - pw2, prop.y + prop.height - 0.12, prop.z), c0=(*prop.color_secondary, 0.92), c1=(*prop.color_secondary, 0.92), c2=(*prop.color_primary, 0.96), c3=(*prop.color_primary, 0.96), normal=(0.0, 0.0, 1.0), mat_type=3.0)

        elif prop.prop_type == "brazier":
            if prop.is_subdivided:
                _emit_static_subdivided_prop(verts, prop, skip_animated=True)
            else:
                push_quad(verts, (prop.x - pw2 * 0.85, prop.y, prop.z), (prop.x + pw2 * 0.85, prop.y, prop.z), (prop.x + pw2 * 0.55, prop.y + prop.height * 0.68, prop.z), (prop.x - pw2 * 0.55, prop.y + prop.height * 0.68, prop.z), c0=c_main, normal=(0.0, 0.0, 1.0), mat_type=0.0)
                push_quad(verts, (prop.x - pw2 * 1.15, prop.y + prop.height * 0.68, prop.z + 0.03), (prop.x + pw2 * 1.15, prop.y + prop.height * 0.68, prop.z + 0.03), (prop.x + pw2 * 1.30, prop.y + prop.height, prop.z + 0.03), (prop.x - pw2 * 1.30, prop.y + prop.height, prop.z + 0.03), c0=c_dark, normal=(0.0, 0.2, 0.98), mat_type=0.0)

    return _pack_verts(verts)


def build_parallax_vista_vertices(world: WorldConstruct, cam_x: float) -> bytes:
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
        push_ring_2d(verts, sun_cx, sun_cy, -13.6, 0.0, 2.40, (1.0, 0.95, 0.70, 0.98), (1.0, 0.58, 0.18, 0.88), segs=48)
        push_ring_2d(
            verts, sun_cx, sun_cy, -13.9, 2.40, 5.40,
            (1.0, 0.52, 0.18, 0.44),
            (theme.sky_horizon_color[0], theme.sky_horizon_color[1], theme.sky_horizon_color[2], 0.0),
            segs=48,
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

    for layer in world.parallax_layers:
        if layer.scroll_speed != 0.0 or layer.layer_id == "far_spires":
            continue
        lx_base = cam_x * (1.0 - layer.parallax_x)
        c1 = (*layer.color_primary, layer.alpha)
        c2 = (*layer.color_secondary, layer.alpha)
        for k in range(-9, 10):
            bx = lx_base + k * 3.6
            bh = layer.base_y + layer.height * (0.55 + (abs(k * 3) % 4) * 0.14)
            bw = 1.35 + (abs(k) % 2) * 0.45
            push_quad(
                verts,
                (bx - bw, layer.base_y, layer.z_depth),
                (bx + bw, layer.base_y, layer.z_depth),
                (bx + bw * 0.68, bh, layer.z_depth),
                (bx - bw * 0.68, bh, layer.z_depth),
                c0=c1, c1=c1, c2=c2, c3=c2,
                normal=(0.0, 0.0, 1.0), mat_type=3.0,
            )
    return _pack_verts(verts)


def build_dynamic_opaque_vertices(world: WorldConstruct, cam_x: float, elapsed: float) -> bytes:
    global _LAST_DYN_OPAQUE_KEY, _LAST_DYN_OPAQUE_BYTES
    theme = world.theme
    atmo = world.atmosphere if isinstance(world.atmosphere, dict) else {}
    vista_type = str(atmo.get("DistantVista", "cathedral_spires"))
    astro_cfg = atmo.get("AstrolabeBackdrop") if isinstance(atmo.get("AstrolabeBackdrop"), dict) else {}
    has_clouds = vista_type != "none" and (atmo.get("CloudSea", False) or vista_type == "grand_sanctum_sky")
    has_rings = theme.ring_style != "none" and astro_cfg.get("Enabled", True)
    if not has_clouds and not has_rings:
        return b""

    cache_key = (id(world), world.mode, round(cam_x, 3), int(elapsed * 60.0))
    if cache_key == _LAST_DYN_OPAQUE_KEY:
        return _LAST_DYN_OPAQUE_BYTES

    verts: List[float] = []
    sin_fn = FastTrigLUT.sin
    cos_fn = FastTrigLUT.cos

    if has_clouds:
        w_speed = world.wind_profile.strength * world.wind_profile.direction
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

    if has_rings:
        ring_cx = cam_x * 0.65
        ring_cy = theme.ring_center_y + 0.65
        pulse = 1.0 + 0.025 * sin_fn(elapsed * 2.2)
        r_in = theme.ring_inner_radius * pulse
        r_out = theme.ring_outer_radius * pulse
        c_in = (min(1.0, theme.ring_color_inner[0] * 1.18), min(1.0, theme.ring_color_inner[1] * 1.18), min(1.0, theme.ring_color_inner[2] * 1.18), 0.96)
        c_out = (*theme.ring_color_outer, 0.90)
        gold_ring = (*theme.trim_gold, 0.95)
        if int(astro_cfg.get("Rings", 3)) >= 4:
            push_ring_2d(verts, ring_cx, ring_cy, -11.5, r_out * 1.38, r_out * 1.48, c_out, gold_ring, segs=48, rot=-elapsed * 0.08, tooth_amp=0.055, tooth_freq=24.0)
            spoke_col = (*theme.trim_gold, 0.55)
            r_min_sp = r_in * 0.62
            r_max_sp = r_out * 1.42
            for sp in range(8):
                ang = elapsed * 0.10 + sp * (math.pi / 4.0)
                dx, dy = cos_fn(ang), sin_fn(ang)
                nx, ny = -dy * 0.032, dx * 0.032
                push_quad(verts, (ring_cx + dx * r_min_sp - nx, ring_cy + dy * r_min_sp - ny, -11.35), (ring_cx + dx * r_max_sp - nx, ring_cy + dy * r_max_sp - ny, -11.35), (ring_cx + dx * r_max_sp + nx, ring_cy + dy * r_max_sp + ny, -11.35), (ring_cx + dx * r_min_sp + nx, ring_cy + dy * r_min_sp + ny, -11.35), c0=spoke_col, normal=(0.0, 0.0, 1.0), mat_type=3.0)
        push_ring_2d(verts, ring_cx, ring_cy, -11.2, r_out * 1.16, r_out * 1.25, gold_ring, c_out, segs=40, rot=elapsed * 0.12, tooth_amp=0.045, tooth_freq=18.0)
        push_ring_2d(verts, ring_cx, ring_cy, -10.8, r_in, r_out, c_in, c_out, segs=36, rot=-elapsed * 0.18, tooth_amp=0.03, tooth_freq=10.0)
        push_ring_2d(verts, ring_cx, ring_cy, -10.4, r_in * 0.56, r_in * 0.64, c_in, gold_ring, segs=32, rot=elapsed * 0.28, tooth_amp=0.02, tooth_freq=8.0)

    packed = _pack_verts(verts)
    _LAST_DYN_OPAQUE_KEY = cache_key
    _LAST_DYN_OPAQUE_BYTES = packed
    return packed


def build_opaque_world_vertices(world: WorldConstruct, cam_x: float, elapsed: float) -> bytes:
    return (
        build_static_opaque_vertices(world)
        + build_parallax_vista_vertices(world, cam_x)
        + build_dynamic_opaque_vertices(world, cam_x, elapsed)
    )