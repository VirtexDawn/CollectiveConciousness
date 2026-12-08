from __future__ import annotations

import math
import random
from typing import List, Optional, Tuple

from ..MathUtils import SafeDelta


class Camera25D:
    """Kamera Perspektif 2.5D dengan sudut diorama HD-2D (~30% ground di bawah layar)."""

    MIN_ZOOM_Z: float = 6.8
    MAX_ZOOM_Z: float = 16.8

    def __init__(
        self,
        x: float = 0.0,
        y: float = 3.25,
        z: float = 9.8,
        pitch_deg: float = 9.5,
        fov_deg: float = 38.0,
        bounds_x: Tuple[float, float] = (-6.0, 6.0),
    ):
        self.x: float = float(x)
        self.y: float = float(y)
        self.z: float = float(z)
        self.target_x: float = float(x)
        self.target_y: float = float(y)
        self.target_z: float = float(z)

        self.bounds_x: Tuple[float, float] = (min(bounds_x), max(bounds_x))
        self.pitch_deg: float = float(pitch_deg)
        self.fov_deg: float = float(fov_deg)
        self.near: float = 0.5
        self.far: float = 95.0

        self._shake_trauma: float = 0.0
        self._shake_offset: Tuple[float, float] = (0.0, 0.0)
        self._rng = random.Random(1337)

        self._cached_vp_key: Optional[Tuple[float, ...]] = None
        self._cached_vp_tuple: Tuple[float, ...] = ()

    def set_bounds(self, min_x: float, max_x: float):
        self.bounds_x = (min(min_x, max_x), max(min_x, max_x))
        self.target_x = max(self.bounds_x[0], min(self.bounds_x[1], self.target_x))

    def pan_horizontal(self, dx_pixels: float, viewport_w: int):
        scale = (self.z * 0.85) / max(1, viewport_w)
        lo, hi = self.bounds_x
        self.target_x = max(lo, min(hi, self.target_x - dx_pixels * scale))

    def adjust_zoom(self, delta: float):
        self.target_z = max(self.MIN_ZOOM_Z, min(self.MAX_ZOOM_Z, self.target_z - delta * 1.1))

    def focus_on(self, wx: float, wy: float = 3.25, wz: float | None = None):
        lo, hi = self.bounds_x
        self.target_x = max(lo, min(hi, wx))
        self.target_y = max(1.8, min(6.5, wy))
        if wz is not None:
            self.target_z = max(self.MIN_ZOOM_Z, min(self.MAX_ZOOM_Z, wz))

    def reset_view(self):
        lo, hi = self.bounds_x
        self.target_x = max(lo, min(hi, 0.0))
        self.target_y = 3.65
        self.target_z = self.MAX_ZOOM_Z

    def add_shake(self, amount: float = 0.45):
        self._shake_trauma = min(1.0, self._shake_trauma + max(0.0, amount))

    def update(self, dt: float):
        safe_dt = SafeDelta(dt, Minimum=0.001)
        lerp = min(1.0, safe_dt * 7.5)
        self.x += (self.target_x - self.x) * lerp
        self.y += (self.target_y - self.y) * lerp
        self.z += (self.target_z - self.z) * lerp

        if self._shake_trauma > 0.001:
            mag = (self._shake_trauma ** 2) * 0.24
            self._shake_offset = (
                self._rng.uniform(-mag, mag),
                self._rng.uniform(-mag, mag),
            )
            self._shake_trauma = max(0.0, self._shake_trauma - safe_dt * 2.4)
        else:
            self._shake_trauma = 0.0
            self._shake_offset = (0.0, 0.0)

    def _get_view_proj_tuple(self, aspect: float) -> Tuple[float, ...]:
        safe_aspect = max(0.1, float(aspect))
        sx_off, sy_off = self._shake_offset
        key = (
            safe_aspect,
            self.x,
            self.y,
            self.z,
            sx_off,
            sy_off,
            self.pitch_deg,
            self.fov_deg,
            self.near,
            self.far,
        )
        if key == self._cached_vp_key:
            return self._cached_vp_tuple

        fov_rad = math.radians(self.fov_deg)
        f = 1.0 / math.tan(fov_rad * 0.5)
        nf = 1.0 / (self.near - self.far)

        p00 = f / safe_aspect
        p11 = f
        p22 = (self.far + self.near) * nf
        p23 = -1.0
        p32 = (2.0 * self.far * self.near) * nf

        cx = self.x + sx_off
        cy = self.y + sy_off
        cz = self.z

        pitch = math.radians(self.pitch_deg)
        cp = math.cos(pitch)
        sp = math.sin(pitch)

        tx = -cx
        ty = -cy * cp + cz * sp
        tz = -cy * sp - cz * cp

        mat = (
            p00, 0.0, 0.0, 0.0,
            0.0, p11 * cp, p22 * sp, p23 * sp,
            0.0, -p11 * sp, p22 * cp, p23 * cp,
            p00 * tx, p11 * ty, p22 * tz + p32, p23 * tz,
        )
        self._cached_vp_key = key
        self._cached_vp_tuple = mat
        return mat

    def build_view_proj_matrix(self, aspect: float) -> List[float]:
        return list(self._get_view_proj_tuple(aspect))

    def project_to_screen(
        self,
        wx: float,
        wy: float,
        wz: float,
        viewport: Tuple[int, int],
    ) -> Tuple[float, float, float]:
        sw, sh = max(1, viewport[0]), max(1, viewport[1])
        m = self._get_view_proj_tuple(sw / sh)

        clip_x = m[0] * wx + m[4] * wy + m[8] * wz + m[12]
        clip_y = m[1] * wx + m[5] * wy + m[9] * wz + m[13]
        clip_w = m[3] * wx + m[7] * wy + m[11] * wz + m[15]

        if clip_w <= 0.001:
            return (-9999.0, -9999.0, 0.0)

        inv_w = 1.0 / clip_w
        sx = ((clip_x * inv_w) + 1.0) * 0.5 * sw
        sy = (1.0 - (clip_y * inv_w)) * 0.5 * sh
        depth_scale = max(0.15, min(3.0, 9.8 * inv_w))
        return sx, sy, depth_scale