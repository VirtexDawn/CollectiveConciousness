import math
import random
import pygame
from typing import Dict, List, Optional, Tuple
from .UIFactory import get_gl_renderer
from ..MathUtils import SafeDelta


class CinematicBackdropFX:
    """
    Overlay efek sinematik atmosferik untuk MainMenu.jpg (Hybrid CPU/ModernGL):
    - Volumetric Crepuscular God Rays (sinar matahari keemasan diagonal)
    - Multi-depth Sunlit Dust Motes & Warm Embers
    - Distant Gliding Bird Silhouettes di zona langit atas
    - Golden Sky Bloom & Subtle Mouse Parallax
    """

    def __init__(self, seed: int = 2026):
        self._rng = random.Random(seed)
        self._time: float = 0.0
        self._smooth_mx: float = 0.0
        self._smooth_my: float = 0.0

        # Cache surface statis berbasis resolusi agar tetap 60+ FPS
        self._cached_size: Tuple[int, int] = (0, 0)
        self._sun_bloom_surf: Optional[pygame.Surface] = None
        self._ray_layers: List[Tuple[pygame.Surface, float, float]] = []

        # Entitas dinamis
        self._motes: List[Dict[str, float]] = self._init_motes(58)
        self._birds: List[Dict[str, float]] = self._init_birds(9)

    def _init_motes(self, count: int) -> List[Dict[str, float]]:
        motes: List[Dict[str, float]] = []
        for i in range(count):
            depth = 2 if i < 10 else (1 if i < 36 else 0)
            if depth == 2:
                radius = self._rng.uniform(3.2, 5.4)
                speed_y = self._rng.uniform(0.016, 0.032)
                speed_x = self._rng.uniform(0.010, 0.022)
                base_alpha = self._rng.uniform(55.0, 95.0)
            elif depth == 1:
                radius = self._rng.uniform(1.8, 3.0)
                speed_y = self._rng.uniform(0.010, 0.022)
                speed_x = self._rng.uniform(0.006, 0.015)
                base_alpha = self._rng.uniform(85.0, 145.0)
            else:
                radius = self._rng.uniform(1.0, 1.8)
                speed_y = self._rng.uniform(0.005, 0.012)
                speed_x = self._rng.uniform(0.003, 0.009)
                base_alpha = self._rng.uniform(60.0, 115.0)

            motes.append({
                "x": self._rng.uniform(0.0, 1.0),
                "y": self._rng.uniform(0.05, 1.05),
                "vx": speed_x,
                "vy": speed_y,
                "radius": radius,
                "depth": float(depth),
                "alpha": base_alpha,
                "phase": self._rng.uniform(0.0, math.tau),
                "twinkle_spd": self._rng.uniform(1.4, 3.2),
                "sway_amp": self._rng.uniform(0.006, 0.018),
                "warm_tint": 1.0 if self._rng.random() < 0.72 else 0.0,
            })
        return motes

    def _init_birds(self, count: int) -> List[Dict[str, float]]:
        birds: List[Dict[str, float]] = []
        for idx in range(count):
            flock_right = idx >= (count // 2)
            base_x = self._rng.uniform(0.62, 0.88) if flock_right else self._rng.uniform(0.10, 0.34)
            base_y = self._rng.uniform(0.13, 0.31)
            birds.append({
                "x": base_x,
                "y": base_y,
                "vx": self._rng.uniform(0.0045, 0.0095) * (-1.0 if flock_right else 1.0),
                "vy": self._rng.uniform(-0.0012, 0.0012),
                "span": self._rng.uniform(5.5, 9.5),
                "flap_spd": self._rng.uniform(3.8, 6.2),
                "phase": self._rng.uniform(0.0, math.tau),
                "alpha": self._rng.uniform(95.0, 155.0),
            })
        return birds

    def _rebuild_static_layers(self, w: int, h: int):
        """Membangun ulang layer cahaya volumetrik saat ukuran layar berubah."""
        if self._cached_size == (w, h) and self._sun_bloom_surf is not None:
            return
        self._cached_size = (w, h)

        # 1. Warm Golden Sky Bloom
        bloom_w = int(w * 0.72)
        bloom_h = int(h * 0.56)
        bloom = pygame.Surface((bloom_w, bloom_h), pygame.SRCALPHA)
        bcx, bcy = bloom_w // 2, int(bloom_h * 0.48)
        max_r = max(bloom_w, bloom_h) // 2
        for step in range(14, 0, -1):
            frac = step / 14.0
            rx = int(max_r * frac)
            ry = int(max_r * 0.72 * frac)
            alpha = int(26 * ((1.0 - frac) ** 1.35))
            if rx > 2 and ry > 2 and alpha > 0:
                pygame.draw.ellipse(
                    bloom,
                    (255, 214, 128, alpha),
                    (bcx - rx, bcy - ry, rx * 2, ry * 2),
                )
        self._sun_bloom_surf = bloom

        # 2. Dua Layer Volumetric God Rays
        self._ray_layers.clear()
        ray_specs_layer_a = [
            (0.18, 0.055, 0.36, 0.16, 26),
            (0.31, 0.085, 0.52, 0.24, 34),
            (0.66, 0.065, 0.54, 0.19, 24),
        ]
        ray_specs_layer_b = [
            (0.24, 0.045, 0.43, 0.13, 22),
            (0.42, 0.070, 0.61, 0.20, 28),
            (0.76, 0.050, 0.63, 0.16, 20),
        ]

        for specs, spd, phase in (
            (ray_specs_layer_a, 0.55, 0.0),
            (ray_specs_layer_b, 0.42, 2.1),
        ):
            layer = pygame.Surface((w, h), pygame.SRCALPHA)
            for tx_r, tw_r, bx_r, bw_r, p_alpha in specs:
                self._paint_soft_beam(
                    layer,
                    top_x=w * tx_r,
                    top_w=w * tw_r,
                    bot_x=w * bx_r,
                    bot_w=w * bw_r,
                    height=h * 0.88,
                    peak_alpha=p_alpha,
                )
            self._ray_layers.append((layer, spd, phase))

    @staticmethod
    def _paint_soft_beam(
        target: pygame.Surface,
        top_x: float,
        top_w: float,
        bot_x: float,
        bot_w: float,
        height: float,
        peak_alpha: int,
    ):
        slices = 26
        for i in range(slices):
            t0 = i / slices
            t1 = (i + 1) / slices
            tm = (t0 + t1) * 0.5

            vertical_fade = math.sin(tm * math.pi) ** 1.15
            seg_alpha = int(round(peak_alpha * vertical_fade))
            if seg_alpha <= 0:
                continue

            y0 = t0 * height
            y1 = t1 * height
            cx0 = top_x + (bot_x - top_x) * t0
            cx1 = top_x + (bot_x - top_x) * t1
            w0 = top_w + (bot_w - top_w) * t0
            w1 = top_w + (bot_w - top_w) * t1

            for width_scale, alpha_scale in ((1.0, 0.45), (0.58, 0.65)):
                a = max(1, int(round(seg_alpha * alpha_scale)))
                hw0 = (w0 * width_scale) * 0.5
                hw1 = (w1 * width_scale) * 0.5
                pts = [
                    (cx0 - hw0, y0),
                    (cx0 + hw0, y0),
                    (cx1 + hw1, y1),
                    (cx1 - hw1, y1),
                ]
                pygame.draw.polygon(target, (255, 224, 148, a), pts)

    def update(self, dt: float, bounds: Tuple[int, int] = (1600, 900)):
        safe_dt = SafeDelta(dt, Minimum=0.001)
        self._time += safe_dt

        sw, sh = max(1, bounds[0]), max(1, bounds[1])
        mx, my = pygame.mouse.get_pos()
        norm_x = ((mx / sw) - 0.5) * 2.0
        norm_y = ((my / sh) - 0.5) * 2.0
        lerp = min(1.0, safe_dt * 4.5)
        self._smooth_mx += (norm_x - self._smooth_mx) * lerp
        self._smooth_my += (norm_y - self._smooth_my) * lerp

        for m in self._motes:
            m["y"] -= m["vy"] * safe_dt
            m["x"] += (m["vx"] + math.sin(self._time * 0.9 + m["phase"]) * m["sway_amp"]) * safe_dt
            if m["y"] < -0.04:
                m["y"] = 1.04
                m["x"] = self._rng.uniform(0.0, 1.0)
            if m["x"] > 1.04:
                m["x"] -= 1.08
            elif m["x"] < -0.04:
                m["x"] += 1.08

        for b in self._birds:
            b["x"] += b["vx"] * safe_dt
            b["y"] += (b["vy"] + math.sin(self._time * 0.8 + b["phase"]) * 0.0015) * safe_dt
            if b["x"] > 1.06:
                b["x"] = -0.06
            elif b["x"] < -0.06:
                b["x"] = 1.06
            b["y"] = max(0.10, min(0.35, b["y"]))

    def draw(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        intensity: float = 1.0,
    ):
        sw, sh = bounds
        if sw <= 0 or sh <= 0 or intensity <= 0.01:
            return

        self._rebuild_static_layers(sw, sh)
        inten = max(0.0, min(1.0, float(intensity)))
        gl = get_gl_renderer()

        # Jalur GPU ModernGL (nol alokasi Surface per frame)
        if gl is not None:
            if self._sun_bloom_surf is not None:
                pulse = 0.82 + 0.18 * math.sin(self._time * 0.85)
                bw, bh = self._sun_bloom_surf.get_size()
                tex = gl.surface_to_texture(self._sun_bloom_surf, cache_key=("fx_sun_bloom", sw, sh))
                bx = (sw - bw) * 0.5 + self._smooth_mx * -5.0
                by = sh * 0.04 + self._smooth_my * -3.0
                gl.draw_texture(tex, bx, by, bw, bh, alpha_mult=pulse * inten)

            for idx, (ray_surf, spd, phase) in enumerate(self._ray_layers):
                wave = 0.65 + 0.35 * math.sin(self._time * spd + phase)
                rw, rh = ray_surf.get_size()
                tex = gl.surface_to_texture(ray_surf, cache_key=("fx_god_rays", idx, sw, sh))
                px = self._smooth_mx * (-7.0 - idx * 3.0)
                gl.draw_texture(tex, px, 0.0, rw, rh, alpha_mult=wave * inten)

            bird_alpha_scale = inten * 0.95
            for b in self._birds:
                bx = b["x"] * sw + self._smooth_mx * -4.0
                by = b["y"] * sh + self._smooth_my * -2.0
                span = b["span"]
                flap = math.sin(self._time * b["flap_spd"] + b["phase"]) * (span * 0.38)
                a = int(round(b["alpha"] * bird_alpha_scale))
                if a <= 6:
                    continue
                col = (34, 38, 48, a)
                p0 = (bx - span, by - flap)
                p1 = (bx - span * 0.35, by - abs(flap) * 0.25)
                p2 = (bx, by + 1.2)
                p3 = (bx + span * 0.35, by - abs(flap) * 0.25)
                p4 = (bx + span, by - flap)
                gl.draw_line(p0, p1, col, 1.2)
                gl.draw_line(p1, p2, col, 1.2)
                gl.draw_line(p2, p3, col, 1.2)
                gl.draw_line(p3, p4, col, 1.2)

            for m in self._motes:
                depth = m["depth"]
                parallax_mul = 4.0 + depth * 6.0
                mx = m["x"] * sw + self._smooth_mx * -parallax_mul
                my = m["y"] * sh + self._smooth_my * -(parallax_mul * 0.6)
                if mx < -16 or mx > sw + 16 or my < -16 or my > sh + 16:
                    continue

                twinkle = 0.55 + 0.45 * math.sin(self._time * m["twinkle_spd"] + m["phase"])
                alpha = int(round(m["alpha"] * twinkle * inten))
                if alpha <= 4:
                    continue

                r = m["radius"]
                if m["warm_tint"] > 0.5:
                    core_col = (255, 232, 168, min(255, alpha))
                    halo_col = (242, 188, 86, max(1, alpha // 3))
                else:
                    core_col = (255, 244, 218, min(255, alpha))
                    halo_col = (212, 175, 95, max(1, alpha // 4))

                if depth >= 1.0:
                    gl.draw_box(mx - r * 2.0, my - r * 2.0, r * 4.0, r * 4.0, halo_col, radius=r * 2.0)
                gl.draw_box(mx - r, my - r, r * 2.0, r * 2.0, core_col, radius=r)
            return

        # Fallback CPU Surface
        if self._sun_bloom_surf is not None:
            pulse = 0.82 + 0.18 * math.sin(self._time * 0.85)
            self._sun_bloom_surf.set_alpha(int(round(255 * pulse * inten)))
            bx = (sw - self._sun_bloom_surf.get_width()) // 2 + int(round(self._smooth_mx * -5.0))
            by = int(sh * 0.04) + int(round(self._smooth_my * -3.0))
            surf.blit(self._sun_bloom_surf, (bx, by))

        for idx, (ray_surf, spd, phase) in enumerate(self._ray_layers):
            wave = 0.65 + 0.35 * math.sin(self._time * spd + phase)
            ray_surf.set_alpha(int(round(255 * wave * inten)))
            px = int(round(self._smooth_mx * (-7.0 - idx * 3.0)))
            surf.blit(ray_surf, (px, 0))

        bird_alpha_scale = inten * 0.95
        for b in self._birds:
            bx = b["x"] * sw + self._smooth_mx * -4.0
            by = b["y"] * sh + self._smooth_my * -2.0
            span = b["span"]
            flap = math.sin(self._time * b["flap_spd"] + b["phase"]) * (span * 0.38)
            a = int(round(b["alpha"] * bird_alpha_scale))
            if a <= 6:
                continue
            col = (34, 38, 48, a)
            pts = [
                (bx - span, by - flap),
                (bx - span * 0.35, by - abs(flap) * 0.25),
                (bx, by + 1.2),
                (bx + span * 0.35, by - abs(flap) * 0.25),
                (bx + span, by - flap),
            ]
            pygame.draw.aalines(surf, col, False, pts)

        fx_layer = pygame.Surface((sw, sh), pygame.SRCALPHA)
        for m in self._motes:
            depth = m["depth"]
            parallax_mul = 4.0 + depth * 6.0
            mx = int(round(m["x"] * sw + self._smooth_mx * -parallax_mul))
            my = int(round(m["y"] * sh + self._smooth_my * -(parallax_mul * 0.6)))
            if mx < -16 or mx > sw + 16 or my < -16 or my > sh + 16:
                continue

            twinkle = 0.55 + 0.45 * math.sin(self._time * m["twinkle_spd"] + m["phase"])
            alpha = int(round(m["alpha"] * twinkle * inten))
            if alpha <= 4:
                continue

            r = m["radius"]
            if m["warm_tint"] > 0.5:
                core_col = (255, 232, 168, min(255, alpha))
                halo_col = (242, 188, 86, max(1, alpha // 3))
            else:
                core_col = (255, 244, 218, min(255, alpha))
                halo_col = (212, 175, 95, max(1, alpha // 4))

            if depth >= 1.0:
                halo_r = max(2, int(round(r * 2.2)))
                pygame.draw.circle(fx_layer, halo_col, (mx, my), halo_r)
            pygame.draw.circle(fx_layer, core_col, (mx, my), max(1, int(round(r))))

        surf.blit(fx_layer, (0, 0))