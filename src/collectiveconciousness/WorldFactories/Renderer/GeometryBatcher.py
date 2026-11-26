from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple
from .Shaders import SHADOW_MAP_SIZE

Vec3 = Tuple[float, float, float]
Vec4 = Tuple[float, float, float, float]
QuadUV = Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float], Tuple[float, float]]

_DEFAULT_UVS: QuadUV = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
_UNIT_CIRCLE_CACHE: Dict[int, Tuple[Tuple[float, float, float], ...]] = {}


def _get_unit_circle(segs: int) -> Tuple[Tuple[float, float, float], ...]:
    safe_segs = max(3, int(segs))
    cached = _UNIT_CIRCLE_CACHE.get(safe_segs)
    if cached is not None:
        return cached
    step = math.tau / safe_segs
    pts = tuple((math.cos(i * step), math.sin(i * step), i * step) for i in range(safe_segs + 1))
    _UNIT_CIRCLE_CACHE[safe_segs] = pts
    return pts


def build_light_vp_matrix(center_x: float, sun_dir: Vec3) -> List[float]:
    """Membuat matriks Light View-Projection ortografis dengan texel snapping."""
    half_w = 14.5
    half_h = 10.5
    near = 1.0
    far = 42.0

    texel_world = (half_w * 2.0) / float(SHADOW_MAP_SIZE)
    snapped_x = round(center_x / texel_world) * texel_world

    sx_d, sy_d, sz_d = sun_dir
    sl = math.sqrt(sx_d * sx_d + sy_d * sy_d + sz_d * sz_d) or 1.0
    lx, ly, lz = sx_d / sl, sy_d / sl, sz_d / sl

    tx, ty, tz = snapped_x, 1.2, 0.0
    ex, ey, ez = tx + lx * 18.0, ty + ly * 18.0, tz + lz * 18.0

    fx, fy, fz = -lx, -ly, -lz
    side_x, side_y, side_z = -fz, 0.0, fx
    s_len = math.hypot(side_x, side_z) or 1.0
    side_x /= s_len
    side_z /= s_len

    up_x = side_y * fz - side_z * fy
    up_y = side_z * fx - side_x * fz
    up_z = side_x * fy - side_y * fx

    v_tx = -(side_x * ex + side_y * ey + side_z * ez)
    v_ty = -(up_x * ex + up_y * ey + up_z * ez)
    v_tz = (fx * ex + fy * ey + fz * ez)

    v = [
        side_x, up_x, -fx, 0.0,
        side_y, up_y, -fy, 0.0,
        side_z, up_z, -fz, 0.0,
        v_tx,   v_ty, v_tz, 1.0,
    ]

    p00 = 1.0 / half_w
    p11 = 1.0 / half_h
    p22 = -2.0 / (far - near)
    p32 = -(far + near) / (far - near)

    return [
        p00 * v[0],  p11 * v[1],  p22 * v[2],  0.0,
        p00 * v[4],  p11 * v[5],  p22 * v[6],  0.0,
        p00 * v[8],  p11 * v[9],  p22 * v[10], 0.0,
        p00 * v[12], p11 * v[13], p22 * v[14] + p32, 1.0,
    ]


def push_quad(
    buf: List[float],
    p0: Vec3,
    p1: Vec3,
    p2: Vec3,
    p3: Vec3,
    c0: Vec4,
    c1: Optional[Vec4] = None,
    c2: Optional[Vec4] = None,
    c3: Optional[Vec4] = None,
    normal: Vec3 = (0.0, 1.0, 0.0),
    mat_type: float = 0.0,
    uvs: QuadUV = _DEFAULT_UVS,
):
    col1 = c1 if c1 is not None else c0
    col2 = c2 if c2 is not None else c0
    col3 = c3 if c3 is not None else c0
    nx, ny, nz = normal
    u0, v0 = uvs[0]
    u1, v1 = uvs[1]
    u2, v2 = uvs[2]
    u3, v3 = uvs[3]

    buf.extend((
        p0[0], p0[1], p0[2], u0, v0, nx, ny, nz, c0[0], c0[1], c0[2], c0[3], mat_type,
        p1[0], p1[1], p1[2], u1, v1, nx, ny, nz, col1[0], col1[1], col1[2], col1[3], mat_type,
        p2[0], p2[1], p2[2], u2, v2, nx, ny, nz, col2[0], col2[1], col2[2], col2[3], mat_type,
        p0[0], p0[1], p0[2], u0, v0, nx, ny, nz, c0[0], c0[1], c0[2], c0[3], mat_type,
        p2[0], p2[1], p2[2], u2, v2, nx, ny, nz, col2[0], col2[1], col2[2], col2[3], mat_type,
        p3[0], p3[1], p3[2], u3, v3, nx, ny, nz, col3[0], col3[1], col3[2], col3[3], mat_type,
    ))


def push_ring_2d(
    buf: List[float],
    cx: float,
    cy: float,
    z: float,
    r_in: float,
    r_out: float,
    c_in: Vec4,
    c_out: Vec4,
    segs: int = 48,
    rot: float = 0.0,
    tooth_amp: float = 0.0,
    tooth_freq: float = 12.0,
    mat_type: float = 3.0,
):
    safe_segs = max(3, int(segs))
    unit = _get_unit_circle(safe_segs)
    cr = math.cos(rot)
    sr = math.sin(rot)
    has_teeth = tooth_amp > 0.0
    rot_tf = rot * tooth_freq

    ri_r, ri_g, ri_b, ri_a = c_in
    ro_r, ro_g, ro_b, ro_a = c_out
    extend = buf.extend

    c0, s0, a0 = unit[0]
    rc0 = c0 * cr - s0 * sr
    rs0 = s0 * cr + c0 * sr
    w0 = 1.0 + (tooth_amp * math.sin(a0 * tooth_freq + rot_tf) if has_teeth else 0.0)
    prev_in_x = cx + rc0 * r_in
    prev_in_y = cy + rs0 * r_in
    prev_out_x = cx + rc0 * r_out * w0
    prev_out_y = cy + rs0 * r_out * w0

    for i in range(1, safe_segs + 1):
        ci, si, ai = unit[i]
        rci = ci * cr - si * sr
        rsi = si * cr + ci * sr
        wi = 1.0 + (tooth_amp * math.sin(ai * tooth_freq + rot_tf) if has_teeth else 0.0)
        cur_in_x = cx + rci * r_in
        cur_in_y = cy + rsi * r_in
        cur_out_x = cx + rci * r_out * wi
        cur_out_y = cy + rsi * r_out * wi

        extend((
            prev_in_x,  prev_in_y,  z, 0.0, 0.0, 0.0, 0.0, 1.0, ri_r, ri_g, ri_b, ri_a, mat_type,
            prev_out_x, prev_out_y, z, 1.0, 0.0, 0.0, 0.0, 1.0, ro_r, ro_g, ro_b, ro_a, mat_type,
            cur_out_x,  cur_out_y,  z, 1.0, 1.0, 0.0, 0.0, 1.0, ro_r, ro_g, ro_b, ro_a, mat_type,
            prev_in_x,  prev_in_y,  z, 0.0, 0.0, 0.0, 0.0, 1.0, ri_r, ri_g, ri_b, ri_a, mat_type,
            cur_out_x,  cur_out_y,  z, 1.0, 1.0, 0.0, 0.0, 1.0, ro_r, ro_g, ro_b, ro_a, mat_type,
            cur_in_x,   cur_in_y,   z, 0.0, 1.0, 0.0, 0.0, 1.0, ri_r, ri_g, ri_b, ri_a, mat_type,
        ))
        prev_in_x, prev_in_y = cur_in_x, cur_in_y
        prev_out_x, prev_out_y = cur_out_x, cur_out_y


def push_ground_ring(
    buf: List[float],
    cx: float,
    y: float,
    cz: float,
    rx_in: float,
    rx_out: float,
    rz_in: float,
    rz_out: float,
    col: Vec4,
    segs: int = 32,
    rot: float = 0.0,
):
    safe_segs = max(3, int(segs))
    unit = _get_unit_circle(safe_segs)
    cr = math.cos(rot)
    sr = math.sin(rot)
    r, g, b, a = col
    extend = buf.extend

    c0, s0, _ = unit[0]
    rc0 = c0 * cr - s0 * sr
    rs0 = s0 * cr + c0 * sr
    prev_in_x = cx + rc0 * rx_in
    prev_in_z = cz + rs0 * rz_in
    prev_out_x = cx + rc0 * rx_out
    prev_out_z = cz + rs0 * rz_out

    for i in range(1, safe_segs + 1):
        ci, si, _ = unit[i]
        rci = ci * cr - si * sr
        rsi = si * cr + ci * sr
        cur_in_x = cx + rci * rx_in
        cur_in_z = cz + rsi * rz_in
        cur_out_x = cx + rci * rx_out
        cur_out_z = cz + rsi * rz_out

        extend((
            prev_in_x,  y, prev_in_z,  0.0, 0.0, 0.0, 1.0, 0.0, r, g, b, a, 3.0,
            prev_out_x, y, prev_out_z, 1.0, 0.0, 0.0, 1.0, 0.0, r, g, b, a, 3.0,
            cur_out_x,  y, cur_out_z,  1.0, 1.0, 0.0, 1.0, 0.0, r, g, b, a, 3.0,
            prev_in_x,  y, prev_in_z,  0.0, 0.0, 0.0, 1.0, 0.0, r, g, b, a, 3.0,
            cur_out_x,  y, cur_out_z,  1.0, 1.0, 0.0, 1.0, 0.0, r, g, b, a, 3.0,
            cur_in_x,   y, cur_in_z,   0.0, 1.0, 0.0, 1.0, 0.0, r, g, b, a, 3.0,
        ))
        prev_in_x, prev_in_z = cur_in_x, cur_in_z
        prev_out_x, prev_out_z = cur_out_x, cur_out_z