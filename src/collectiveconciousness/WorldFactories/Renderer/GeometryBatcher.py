from __future__ import annotations

import math
from typing import List, Optional, Tuple
from .Shaders import SHADOW_MAP_SIZE

Vec3 = Tuple[float, float, float]
Vec4 = Tuple[float, float, float, float]
QuadUV = Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float], Tuple[float, float]]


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
    uvs: QuadUV = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
):
    c1 = c1 or c0
    c2 = c2 or c0
    c3 = c3 or c0
    nx, ny, nz = normal
    pts = (p0, p1, p2, p0, p2, p3)
    cols = (c0, c1, c2, c0, c2, c3)
    uv_seq = (uvs[0], uvs[1], uvs[2], uvs[0], uvs[2], uvs[3])
    for (px, py, pz), (r, g, b, a), (u, v) in zip(pts, cols, uv_seq):
        buf.extend((px, py, pz, u, v, nx, ny, nz, r, g, b, a, mat_type))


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
    for i in range(segs):
        a0 = (i / segs) * math.tau + rot
        a1 = ((i + 1) / segs) * math.tau + rot
        w0 = 1.0 + (tooth_amp * math.sin(a0 * tooth_freq) if tooth_amp > 0.0 else 0.0)
        w1 = 1.0 + (tooth_amp * math.sin(a1 * tooth_freq) if tooth_amp > 0.0 else 0.0)
        push_quad(
            buf,
            (cx + math.cos(a0) * r_in, cy + math.sin(a0) * r_in, z),
            (cx + math.cos(a0) * r_out * w0, cy + math.sin(a0) * r_out * w0, z),
            (cx + math.cos(a1) * r_out * w1, cy + math.sin(a1) * r_out * w1, z),
            (cx + math.cos(a1) * r_in, cy + math.sin(a1) * r_in, z),
            c0=c_in, c1=c_out, c2=c_out, c3=c_in,
            normal=(0.0, 0.0, 1.0),
            mat_type=mat_type,
        )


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
    for i in range(segs):
        a0 = (i / segs) * math.tau + rot
        a1 = ((i + 1) / segs) * math.tau + rot
        push_quad(
            buf,
            (cx + math.cos(a0) * rx_in, y, cz + math.sin(a0) * rz_in),
            (cx + math.cos(a0) * rx_out, y, cz + math.sin(a0) * rz_out),
            (cx + math.cos(a1) * rx_out, y, cz + math.sin(a1) * rz_out),
            (cx + math.cos(a1) * rx_in, y, cz + math.sin(a1) * rz_in),
            c0=col,
            normal=(0.0, 1.0, 0.0),
            mat_type=3.0,
        )