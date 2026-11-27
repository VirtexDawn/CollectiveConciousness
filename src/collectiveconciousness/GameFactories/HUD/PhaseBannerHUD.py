from __future__ import annotations

import math
import pygame
from typing import Any, Dict, Optional, Tuple

from ...Factories.UIFactory import (
    RenderCache,
    draw_corner_brackets,
    draw_diamond_pip,
    get_gl_renderer,
)


class PhaseBannerHUD:
    """Overlay pengumuman pergantian fase sinematik (Hyper-Optimized Arcane Edition)."""

    def __init__(self):
        self._white_px_surf: Optional[pygame.Surface] = None
        self._white_ring_surf: Optional[pygame.Surface] = None
        self._white_diamond_surf: Optional[pygame.Surface] = None
        self._slash_diamond_surf: Optional[pygame.Surface] = None
        self._chevron_strip_cache: Dict[Tuple[int, int, int], pygame.Surface] = {}
        self._sheen_quad_cache: Dict[int, pygame.Surface] = {}
        self._crest_cache: Dict[Tuple[str, int], pygame.Surface] = {}

    # ==========================================================================
    # MODERNGL GPU-DIRECT HELPERS & PROCEDURAL TEXTURE CACHES
    # ==========================================================================
    def _get_white_px(self) -> pygame.Surface:
        if self._white_px_surf is None:
            s = pygame.Surface((2, 2), pygame.SRCALPHA)
            s.fill((255, 255, 255, 255))
            self._white_px_surf = s
        return self._white_px_surf

    def _get_white_ring(self) -> pygame.Surface:
        if self._white_ring_surf is None:
            sz = 256
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 255), (sz // 2, sz // 2), 120, width=6)
            self._white_ring_surf = s
        return self._white_ring_surf

    def _get_white_diamond(self) -> pygame.Surface:
        if self._white_diamond_surf is None:
            sz = 32
            c = sz * 0.5
            r = 14.0
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.polygon(
                s,
                (255, 255, 255, 255),
                [(c, c - r), (c + r, c), (c, c + r), (c - r, c)],
            )
            self._white_diamond_surf = s
        return self._white_diamond_surf

    def _get_slash_diamond(self) -> pygame.Surface:
        if self._slash_diamond_surf is None:
            w, h = 256, 32
            s = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.polygon(
                s,
                (255, 255, 255, 255),
                [(0, h * 0.5), (w * 0.5, 0), (w, h * 0.5), (w * 0.5, h)],
            )
            self._slash_diamond_surf = s
        return self._slash_diamond_surf

    def _get_cached_chevron_strip(self, total_w: int, h: int, stripe_w: int) -> pygame.Surface:
        key = (total_w, h, stripe_w)
        cached = self._chevron_strip_cache.get(key)
        if cached is not None:
            return cached
        if len(self._chevron_strip_cache) > 12:
            self._chevron_strip_cache.clear()
        strip = pygame.Surface((total_w, h), pygame.SRCALPHA)
        period = stripe_w * 2
        for sx in range(-period - h, total_w + period, period):
            pts = [
                (sx, h),
                (sx + h, 0),
                (sx + h + stripe_w, 0),
                (sx + stripe_w, h),
            ]
            pygame.draw.polygon(strip, (255, 255, 255, 255), pts)
        self._chevron_strip_cache[key] = strip
        return strip

    def _get_cached_sheen_quad(self, h: int) -> pygame.Surface:
        cached = self._sheen_quad_cache.get(h)
        if cached is not None:
            return cached
        w = 110
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.polygon(
            s,
            (255, 255, 255, 255),
            [(42, 0), (96, 0), (54, h), (0, h)],
        )
        self._sheen_quad_cache[h] = s
        return s

    def _get_cached_phase_crest(
        self,
        theme_key: str,
        size: int,
        primary_col: Tuple[int, int, int],
        glow_col: Tuple[int, int, int],
    ) -> pygame.Surface:
        """Emblem Astrolabe Tarot beresolusi tinggi yang di-cache permanen per tema fase."""
        key = (theme_key, size)
        cached = self._crest_cache.get(key)
        if cached is not None:
            return cached

        crest = pygame.Surface((size, size), pygame.SRCALPHA)
        cx = cy = size * 0.5
        r_outer = size * 0.44
        r_mid = size * 0.35
        r_inner = size * 0.24

        # Cincin luar & dalam
        pygame.draw.circle(crest, (*glow_col, 42), (int(cx), int(cy)), int(r_outer))
        pygame.draw.circle(crest, (*primary_col, 215), (int(cx), int(cy)), int(r_outer), width=3)
        pygame.draw.circle(crest, (*primary_col, 130), (int(cx), int(cy)), int(r_mid), width=1)
        pygame.draw.circle(crest, (*glow_col, 175), (int(cx), int(cy)), int(r_inner), width=2)

        # Jarum skala astrolabe 24-tick
        for deg in range(0, 360, 15):
            rad = math.radians(deg)
            is_major = (deg % 45 == 0)
            r1 = r_outer - (size * 0.042 if is_major else size * 0.022)
            r2 = r_outer - 3
            p1 = (cx + math.cos(rad) * r1, cy + math.sin(rad) * r1)
            p2 = (cx + math.cos(rad) * r2, cy + math.sin(rad) * r2)
            col = (*primary_col, 225) if is_major else (*glow_col, 135)
            pygame.draw.line(crest, col, p1, p2, width=2 if is_major else 1)

        # Dua oktagram / bujur sangkar berpotongan (45 deg offset)
        for rot_off in (0.0, 45.0):
            sq_pts = []
            for k in range(4):
                ang = math.radians(rot_off + k * 90.0)
                sq_pts.append((cx + math.cos(ang) * r_mid, cy + math.sin(ang) * r_mid))
            pygame.draw.polygon(crest, (*primary_col, 150), sq_pts, width=2)

        # Bintang kompas 4-ujung di pusat
        star_pts = []
        for k in range(8):
            ang = math.radians(k * 45.0 - 90.0)
            rad_s = (r_inner * 0.92) if (k % 2 == 0) else (r_inner * 0.28)
            star_pts.append((cx + math.cos(ang) * rad_s, cy + math.sin(ang) * rad_s))
        pygame.draw.polygon(crest, (*glow_col, 190), star_pts)
        pygame.draw.polygon(crest, (255, 250, 232, 240), star_pts, width=2)

        self._crest_cache[key] = crest
        return crest

    def _gl_draw_solid_rect(
        self,
        gl: Any,
        x: float,
        y: float,
        w: float,
        h: float,
        color: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        if w <= 0.0 or h <= 0.0 or alpha_mult <= 0.002:
            return
        tex = gl.surface_to_texture(self._get_white_px(), cache_key=("phase_banner_white_px",))
        tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
        gl.draw_texture(tex, float(x), float(y), float(w), float(h), tint=tint, alpha_mult=alpha_mult)

    def _gl_draw_ring(
        self,
        gl: Any,
        cx: float,
        cy: float,
        radius: float,
        color: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        if radius <= 1.0 or alpha_mult <= 0.002:
            return
        tex = gl.surface_to_texture(self._get_white_ring(), cache_key=("phase_banner_white_ring",))
        d = float(radius) * 2.0
        tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
        gl.draw_texture(tex, float(cx) - radius, float(cy) - radius, d, d, tint=tint, alpha_mult=alpha_mult)

    @staticmethod
    def _gl_draw_rotated_texture(
        gl: Any,
        tex: Any,
        center: Tuple[float, float],
        base_w: float,
        base_h: float,
        angle_deg: float = 0.0,
        scale_x: float = 1.0,
        scale_y: Optional[float] = None,
        alpha_mult: float = 1.0,
        tint: Tuple[int, ...] = (255, 255, 255, 255),
    ):
        sy = scale_x if scale_y is None else scale_y
        w = float(base_w) * float(scale_x)
        h = float(base_h) * float(sy)
        if w <= 0.0 or h <= 0.0 or alpha_mult <= 0.002:
            return
        cx, cy = float(center[0]), float(center[1])
        x = cx - w * 0.5
        y = cy - h * 0.5
        rot_rad = -math.radians(float(angle_deg))
        a = (tint[3] / 255.0) if len(tint) >= 4 else 1.0
        norm_fill = (
            tint[0] / 255.0,
            tint[1] / 255.0,
            tint[2] / 255.0,
            max(0.0, min(1.0, a * float(alpha_mult))),
        )
        if hasattr(gl, "_push_instance"):
            gl._push_instance(
                tex=tex,
                rect=(x, y, w, h),
                uv=(0.0, 0.0, 1.0, 1.0),
                fill=norm_fill,
                border=(0.0, 0.0, 0.0, 0.0),
                params=(0.0, 0.0, 1.0, 0.0),
                extra=(0.0, rot_rad, 0.0, 0.0),
            )
        else:
            gl.draw_texture(tex, x, y, w, h, tint=tint, alpha_mult=alpha_mult)

    def _draw_hazard_chevron_strip(
        self,
        surf: pygame.Surface,
        rect: pygame.Rect,
        scroll_px: float,
        color: Tuple[int, int, int, int],
        stripe_w: int = 14,
        max_span_w: int = 1920,
    ):
        if rect.width <= 4 or rect.height <= 2:
            return
        gl = get_gl_renderer()
        period = stripe_w * 2
        offset = float(scroll_px) % period

        if gl is not None:
            tex_w = max(max_span_w + period * 2, rect.width + period * 2)
            strip_surf = self._get_cached_chevron_strip(tex_w, rect.height, stripe_w)
            tex = gl.surface_to_texture(strip_surf, cache_key=("phase_chev_strip", tex_w, rect.height, stripe_w))
            u0 = (period - offset) / float(tex_w)
            u1 = (period - offset + rect.width) / float(tex_w)
            norm_fill = (
                color[0] / 255.0,
                color[1] / 255.0,
                color[2] / 255.0,
                (color[3] / 255.0) if len(color) >= 4 else 1.0,
            )
            if hasattr(gl, "_push_instance"):
                gl._push_instance(
                    tex=tex,
                    rect=(float(rect.x), float(rect.y), float(rect.width), float(rect.height)),
                    uv=(u0, 0.0, u1, 1.0),
                    fill=norm_fill,
                    border=(0.0, 0.0, 0.0, 0.0),
                    params=(0.0, 0.0, 1.0, 0.0),
                    extra=(0.0, 0.0, 0.0, 0.0),
                )
            else:
                gl.draw_texture(
                    tex,
                    float(rect.x),
                    float(rect.y),
                    float(rect.width),
                    float(rect.height),
                    tint=color,
                )
            return

        strip = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        int_off = int(offset)
        h = rect.height
        for x in range(-period - h, rect.width + period, period):
            sx = x + int_off
            pts = [
                (sx, h),
                (sx + h, 0),
                (sx + h + stripe_w, 0),
                (sx + stripe_w, h),
            ]
            pygame.draw.polygon(strip, color, pts)
        surf.blit(strip, rect.topleft)

    @staticmethod
    def _gl_draw_corner_brackets(
        gl: Any,
        rect: pygame.Rect,
        color: Tuple[int, ...],
        length: int = 16,
        thickness: float = 2.5,
    ):
        x0, y0 = float(rect.x), float(rect.y)
        x1, y1 = float(rect.right), float(rect.bottom)
        ln = float(min(length, rect.width // 2, rect.height // 2))
        rgba = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)

        gl.draw_line((x0, y0 + ln), (x0, y0), rgba, thickness=thickness)
        gl.draw_line((x0, y0), (x0 + ln, y0), rgba, thickness=thickness)
        gl.draw_line((x1 - ln, y0), (x1, y0), rgba, thickness=thickness)
        gl.draw_line((x1, y0), (x1, y0 + ln), rgba, thickness=thickness)
        gl.draw_line((x0, y1 - ln), (x0, y1), rgba, thickness=thickness)
        gl.draw_line((x0, y1), (x0 + ln, y1), rgba, thickness=thickness)
        gl.draw_line((x1 - ln, y1), (x1, y1), rgba, thickness=thickness)
        gl.draw_line((x1, y1), (x1, y1 - ln), rgba, thickness=thickness)

    def _gl_draw_diamond_pip(
        self,
        gl: Any,
        cx: float,
        cy: float,
        radius: float,
        fill: Tuple[int, ...],
        border: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        if radius <= 0.5 or alpha_mult <= 0.002:
            return
        tex = gl.surface_to_texture(self._get_white_diamond(), cache_key=("phase_banner_diamond",))
        bd_r = radius + 1.5
        bd_d = bd_r * 2.0
        bd_tint = (border[0], border[1], border[2], border[3] if len(border) >= 4 else 255)
        gl.draw_texture(tex, float(cx) - bd_r, float(cy) - bd_r, bd_d, bd_d, tint=bd_tint, alpha_mult=alpha_mult)

        in_r = max(1.0, radius - 0.5)
        in_d = in_r * 2.0
        in_tint = (fill[0], fill[1], fill[2], fill[3] if len(fill) >= 4 else 255)
        gl.draw_texture(tex, float(cx) - in_r, float(cy) - in_r, in_d, in_d, tint=in_tint, alpha_mult=alpha_mult)

    @staticmethod
    def _draw_text(
        surf: pygame.Surface,
        gl: Any,
        text: str,
        x: int,
        y: int,
        size: int,
        color: Tuple[int, ...],
        bold: bool = False,
        max_width: Optional[int] = None,
        alpha_mult: float = 1.0,
    ) -> pygame.Surface:
        txt_s = RenderCache.text(text, size=size, color=color, bold=bold, max_width=max_width)
        if gl is not None:
            tex = gl.surface_to_texture(
                txt_s,
                cache_key=("phase_banner_txt", text, size, tuple(color[:3]), bold, max_width),
            )
            gl.draw_texture(
                tex,
                float(x),
                float(y),
                float(txt_s.get_width()),
                float(txt_s.get_height()),
                alpha_mult=alpha_mult,
            )
        else:
            if alpha_mult < 0.99:
                txt_s.set_alpha(max(0, min(255, int(alpha_mult * 255.0))))
                surf.blit(txt_s, (x, y))
                txt_s.set_alpha(255)
            else:
                surf.blit(txt_s, (x, y))
        return txt_s

    # ==========================================================================
    # RENDER CINEMATIC PHASE OVERLAY
    # ==========================================================================
    def draw_phase_announcement_overlay(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        phase_label: str,
        turn_number: int,
        elapsed: float,
        duration: float = 1.65,
    ):
        if elapsed >= duration:
            return

        sw, sh = bounds
        gl = get_gl_renderer()
        u = max(0.0, min(1.0, elapsed / max(0.01, duration)))

        # 3-Stage Animation Envelope: Slam-In -> Kinetic Hold -> Burst Fade-Out
        if u < 0.15:
            in_t = u / 0.15
            ease = 1.0 - ((1.0 - in_t) ** 3)
            alpha_mult = ease
            expand_x = 0.18 + 0.82 * ease
            slam_scale = 1.32 - 0.32 * ease
            impact_flash = 1.0 - in_t
            text_slam_offset = int((1.0 - ease) * 28.0)
        elif u < 0.78:
            alpha_mult = 1.0
            expand_x = 1.0
            slam_scale = 1.0
            impact_flash = 0.0
            text_slam_offset = 0
        else:
            out_t = (u - 0.78) / 0.22
            ease_out = 1.0 - (out_t ** 1.75)
            alpha_mult = ease_out
            expand_x = 1.0 + 0.08 * out_t
            slam_scale = 1.0 + 0.10 * out_t
            impact_flash = 0.0
            text_slam_offset = int(out_t * -14.0)

        if alpha_mult <= 0.015:
            return

        phase_up = (phase_label or "PLAYER PHASE").strip().upper()
        if "ENEMY" in phase_up:
            theme_key = "ENEMY"
            eyebrow_txt = f"TURN {turn_number:02d}  //  HOSTILE INITIATIVE"
            main_txt = "ENEMY PHASE"
            sub_left = "HOSTILE FORCES ADVANCING"
            sub_right = "BRACE FOR IMPACT"
            bg_tint = (34, 10, 16)
            ribbon_tint = (18, 6, 11)
            primary_col = (255, 84, 98)
            secondary_col = (248, 184, 174)
            glow_col = (218, 38, 54)
        elif "EXECUTION" in phase_up:
            theme_key = "EXECUTION"
            eyebrow_txt = f"TURN {turn_number:02d}  //  FATE RESOLUTION"
            main_txt = "EXECUTION PHASE"
            sub_left = "RESOLVING QUEUED ORDERS"
            sub_right = "TIMELINE LOCKED"
            bg_tint = (32, 20, 12)
            ribbon_tint = (18, 12, 8)
            primary_col = (255, 204, 88)
            secondary_col = (248, 226, 174)
            glow_col = (228, 146, 42)
        else:
            theme_key = "PLAYER"
            eyebrow_txt = f"TURN {turn_number:02d}  //  TACTICAL COMMAND"
            main_txt = "PLAYER PHASE"
            sub_left = "COMMAND YOUR SQUAD"
            sub_right = "SELECT CARDS & TARGETS"
            bg_tint = (12, 22, 42)
            ribbon_tint = (8, 14, 28)
            primary_col = (255, 224, 118)
            secondary_col = (164, 218, 255)
            glow_col = (58, 152, 248)

        cx = sw * 0.5
        cy = sh * 0.35

        # 1. Rotating Arcane Astrolabe Crest di belakang banner
        crest_sz = max(210, int(min(sw, sh) * 0.36))
        crest_surf = self._get_cached_phase_crest(theme_key, crest_sz, primary_col, glow_col)
        rot_deg = elapsed * (32.0 if theme_key == "EXECUTION" else 18.0)
        pulse_s = slam_scale * (1.0 + 0.02 * math.sin(elapsed * 9.0))
        if gl is not None:
            crest_tex = gl.surface_to_texture(crest_surf, cache_key=("phase_crest_emblem", theme_key, crest_sz))
            self._gl_draw_rotated_texture(
                gl=gl,
                tex=crest_tex,
                center=(cx, cy),
                base_w=crest_sz,
                base_h=crest_sz,
                angle_deg=rot_deg,
                scale_x=pulse_s,
                alpha_mult=0.72 * alpha_mult,
            )
        else:
            rot_crest = pygame.transform.rotozoom(crest_surf, rot_deg, pulse_s)
            rot_crest.set_alpha(int(184 * alpha_mult))
            surf.blit(rot_crest, rot_crest.get_rect(center=(int(cx), int(cy))).topleft)

        # 2. Dual Expanding Shockwave Rings saat banner menghantam layar
        for trig_u, span_u, r_mult, ring_rgb in (
            (0.00, 0.34, 0.36, primary_col),
            (0.05, 0.40, 0.46, glow_col),
        ):
            if trig_u <= u < trig_u + span_u:
                ru = (u - trig_u) / span_u
                ring_r = 44.0 + (1.0 - (1.0 - ru) ** 2.3) * min(sw, sh) * r_mult
                ring_a = int(215 * (1.0 - ru) * alpha_mult)
                if ring_a > 6:
                    if gl is not None:
                        self._gl_draw_ring(gl, cx, cy, ring_r, (*ring_rgb, ring_a))
                    else:
                        rl = pygame.Surface((int(ring_r * 2 + 10), int(ring_r * 2 + 10)), pygame.SRCALPHA)
                        pygame.draw.circle(rl, (*ring_rgb, ring_a), (int(ring_r + 5), int(ring_r + 5)), int(ring_r), width=3)
                        surf.blit(rl, (int(cx - ring_r - 5), int(cy - ring_r - 5)))

        # 3. Full-Width Cinematic Ribbon & Energy Rails
        banner_h = 124
        fy = int(cy) - banner_h // 2
        ribbon_h = max(6, int((banner_h + 22) * min(1.0, alpha_mult * 1.2)))
        ribbon_y = int(cy) - ribbon_h // 2

        if gl is not None:
            self._gl_draw_solid_rect(gl, 0, ribbon_y, sw, ribbon_h, (*ribbon_tint, int(186 * alpha_mult)))
            rail_main = (*primary_col, int(210 * alpha_mult))
            rail_glow = (*glow_col, int(130 * alpha_mult))
            gl.draw_line((0.0, float(ribbon_y + 1)), (float(sw), float(ribbon_y + 1)), rail_main, thickness=2.0)
            gl.draw_line((0.0, float(ribbon_y + 5)), (float(sw), float(ribbon_y + 5)), rail_glow, thickness=1.0)
            by_bot = ribbon_y + ribbon_h - 6
            gl.draw_line((0.0, float(by_bot + 1)), (float(sw), float(by_bot + 1)), rail_glow, thickness=1.0)
            gl.draw_line((0.0, float(by_bot + 4)), (float(sw), float(by_bot + 4)), rail_main, thickness=2.0)
        else:
            ribbon_surf = RenderCache.box(sw, ribbon_h, (*ribbon_tint, int(186 * alpha_mult)), radius=0)
            surf.blit(ribbon_surf, (0, ribbon_y))

        # 4. Main Tactical Dossier Frame + UV-Scrolling Hazard Chevrons + Sheen Sweep
        base_frame_w = min(740, int(sw * 0.68))
        frame_w = max(140, int(base_frame_w * expand_x))
        fx = (sw - frame_w) // 2
        frame_rect = pygame.Rect(fx, fy, frame_w, banner_h)

        if gl is not None:
            self._gl_draw_solid_rect(gl, fx, fy, frame_w, banner_h, (*bg_tint, int(236 * alpha_mult)))
        else:
            surf.blit(RenderCache.box(frame_w, banner_h, (*bg_tint, int(236 * alpha_mult)), radius=0), frame_rect.topleft)

        chev_col = (*primary_col, int(155 * alpha_mult))
        self._draw_hazard_chevron_strip(
            surf,
            pygame.Rect(fx + 2, fy + 2, frame_w - 4, 7),
            scroll_px=elapsed * 78.0,
            color=chev_col,
            stripe_w=14,
            max_span_w=sw,
        )
        self._draw_hazard_chevron_strip(
            surf,
            pygame.Rect(fx + 2, fy + banner_h - 9, frame_w - 4, 7),
            scroll_px=-elapsed * 78.0,
            color=chev_col,
            stripe_w=14,
            max_span_w=sw,
        )

        # Diagonal Light Sheen Sweep melintasi panel
        sweep_u = (elapsed * 1.15) % 1.35
        if sweep_u <= 1.0 and frame_w > 60:
            sx = int(-110 + sweep_u * (frame_w + 220))
            if gl is not None:
                clamped_x = max(fx, min(fx + frame_w - 110, fx + sx))
                sheen_s = self._get_cached_sheen_quad(banner_h)
                sheen_tex = gl.surface_to_texture(sheen_s, cache_key=("phase_banner_sheen", banner_h))
                gl.draw_texture(
                    sheen_tex,
                    float(clamped_x),
                    float(fy),
                    110.0,
                    float(banner_h),
                    tint=(255, 248, 214, int(52 * alpha_mult)),
                )

        # Double Filigree Border & Corner Brackets
        outer_col = (*primary_col, int(245 * alpha_mult))
        inner_col = (*glow_col, int(185 * alpha_mult))
        if gl is not None:
            x0, y0, x1, y1 = float(fx), float(fy), float(fx + frame_w), float(fy + banner_h)
            gl.draw_line((x0, y0), (x1, y0), outer_col, thickness=2.0)
            gl.draw_line((x1, y0), (x1, y1), outer_col, thickness=2.0)
            gl.draw_line((x1, y1), (x0, y1), outer_col, thickness=2.0)
            gl.draw_line((x0, y1), (x0, y0), outer_col, thickness=2.0)
            if frame_w > 24 and banner_h > 24:
                ix0, iy0, ix1, iy1 = x0 + 5.0, y0 + 5.0, x1 - 5.0, y1 - 5.0
                gl.draw_line((ix0, iy0), (ix1, iy0), inner_col, thickness=1.0)
                gl.draw_line((ix1, iy0), (ix1, iy1), inner_col, thickness=1.0)
                gl.draw_line((ix1, iy1), (ix0, iy1), inner_col, thickness=1.0)
                gl.draw_line((ix0, iy1), (ix0, iy0), inner_col, thickness=1.0)
            self._gl_draw_corner_brackets(gl, frame_rect.inflate(10, 10), outer_col, length=18, thickness=3.0)
        else:
            pygame.draw.rect(surf, primary_col, frame_rect, width=2)
            draw_corner_brackets(surf, frame_rect.inflate(10, 10), primary_col, length=18, thickness=3)

        # 5. Diagonal Energy Slash saat awal masuk (u < 0.24)
        if u < 0.24:
            sl_u = u / 0.24
            sl_alpha = int(235 * (1.0 - sl_u) * alpha_mult)
            sl_len = sw * (0.45 + 0.65 * (1.0 - (1.0 - sl_u) ** 2))
            thick = max(2.0, 16.0 * (1.0 - sl_u))
            if gl is not None:
                slash_tex = gl.surface_to_texture(self._get_slash_diamond(), cache_key=("phase_slash_diamond",))
                self._gl_draw_rotated_texture(
                    gl=gl,
                    tex=slash_tex,
                    center=(cx, cy),
                    base_w=256.0,
                    base_h=32.0,
                    angle_deg=18.0,
                    scale_x=sl_len / 256.0,
                    scale_y=(thick * 2.0) / 32.0,
                    tint=(255, 248, 220, sl_alpha),
                )

        if expand_x < 0.52:
            return

        txt_alpha = int(255 * min(1.0, (expand_x - 0.52) / 0.48) * alpha_mult)
        if txt_alpha <= 8:
            return
        txt_alpha_mult = txt_alpha / 255.0

        # 6. Eyebrow Header + Twin Vector Diamond Pips
        eyebrow_max_w = max(100, base_frame_w - 96)
        eyebrow_s = RenderCache.text(
            eyebrow_txt,
            size=12,
            color=secondary_col,
            bold=True,
            max_width=eyebrow_max_w,
        )
        ex = sw // 2 - eyebrow_s.get_width() // 2
        ey = fy + 16
        self._draw_text(
            surf,
            gl,
            eyebrow_txt,
            ex,
            ey,
            size=12,
            color=secondary_col,
            bold=True,
            max_width=eyebrow_max_w,
            alpha_mult=txt_alpha_mult,
        )

        pip_y = ey + eyebrow_s.get_height() // 2
        left_pip_x = fx + max(24, (frame_w - eyebrow_s.get_width()) // 2 - 22)
        right_pip_x = fx + min(frame_w - 24, (frame_w + eyebrow_s.get_width()) // 2 + 22)

        if gl is not None:
            self._gl_draw_diamond_pip(
                gl, float(left_pip_x), float(pip_y), radius=6.0,
                fill=primary_col, border=(255, 250, 232), alpha_mult=txt_alpha_mult,
            )
            self._gl_draw_diamond_pip(
                gl, float(right_pip_x), float(pip_y), radius=6.0,
                fill=primary_col, border=(255, 250, 232), alpha_mult=txt_alpha_mult,
            )
        else:
            draw_diamond_pip(surf, left_pip_x, pip_y, radius=6, fill=primary_col, border=(255, 250, 232), active=True)
            draw_diamond_pip(surf, right_pip_x, pip_y, radius=6, fill=primary_col, border=(255, 250, 232), active=True)

        # 7. Headline Utama dengan Kinetic Slam & Chromatic Aberration Split
        main_max_w = max(120, base_frame_w - 48)
        main_s = RenderCache.text(
            main_txt,
            size=38,
            color=primary_col,
            bold=True,
            max_width=main_max_w,
        )
        mx = sw // 2 - main_s.get_width() // 2
        my = fy + 38

        # Drop shadow
        self._draw_text(
            surf, gl, main_txt, mx + 3, my + 3, size=38,
            color=(8, 10, 16), bold=True, max_width=main_max_w, alpha_mult=txt_alpha_mult,
        )
        # Chromatic aberration split saat slam-in
        chroma_shift = max(2, int(text_slam_offset * 0.45))
        self._draw_text(
            surf, gl, main_txt, mx - chroma_shift, my + 1, size=38,
            color=glow_col, bold=True, max_width=main_max_w, alpha_mult=txt_alpha_mult * 0.55,
        )
        self._draw_text(
            surf, gl, main_txt, mx + chroma_shift, my - 1, size=38,
            color=secondary_col, bold=True, max_width=main_max_w, alpha_mult=txt_alpha_mult * 0.45,
        )
        # Core title
        self._draw_text(
            surf, gl, main_txt, mx, my, size=38,
            color=primary_col, bold=True, max_width=main_max_w, alpha_mult=txt_alpha_mult,
        )

        # 8. Sub-caption Bawah dengan Center Vector Diamond Divider (Anti-Tofu)
        sub_l_s = RenderCache.text(sub_left, size=11, color=(238, 236, 228), bold=True)
        sub_r_s = RenderCache.text(sub_right, size=11, color=(238, 236, 228), bold=True)
        gap_mid = 26
        total_sub_w = sub_l_s.get_width() + gap_mid + sub_r_s.get_width()
        sub_x0 = sw // 2 - total_sub_w // 2
        sub_y = fy + 90

        self._draw_text(
            surf, gl, sub_left, sub_x0, sub_y, size=11,
            color=(238, 236, 228), bold=True, alpha_mult=txt_alpha_mult,
        )
        div_cx = sub_x0 + sub_l_s.get_width() + gap_mid // 2
        div_cy = sub_y + sub_l_s.get_height() // 2
        if gl is not None:
            self._gl_draw_diamond_pip(
                gl, float(div_cx), float(div_cy), radius=4.0,
                fill=primary_col, border=(255, 250, 232), alpha_mult=txt_alpha_mult,
            )
        else:
            draw_diamond_pip(surf, div_cx, div_cy, radius=4, fill=primary_col, border=(255, 250, 232), active=True)

        self._draw_text(
            surf, gl, sub_right, sub_x0 + sub_l_s.get_width() + gap_mid, sub_y, size=11,
            color=(238, 236, 228), bold=True, alpha_mult=txt_alpha_mult,
        )

        # 9. Impact Flash singkat saat transisi fase masuk
        if impact_flash > 0.04:
            if gl is not None:
                self._gl_draw_solid_rect(gl, 0, 0, sw, sh, (*primary_col, int(52 * impact_flash)))
            else:
                flash_s = pygame.Surface((sw, sh), pygame.SRCALPHA)
                flash_s.fill((*primary_col, int(52 * impact_flash)))
                surf.blit(flash_s, (0, 0))