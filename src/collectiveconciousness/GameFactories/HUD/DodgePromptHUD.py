from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

import pygame

from ...Factories.UIFactory import (
    PALETTE,
    RenderCache,
    draw_corner_brackets,
    draw_diamond_pip,
    get_gl_renderer,
    gl_draw_corner_brackets,
)
from ...MathUtils import Saturate
from ..GameMechanic.DodgePromptController import DodgePromptController


class DodgePromptHUD:
    """Cinematic, multi-hit defense command styled to match the Action Puzzle Engine."""

    def __init__(self):
        self._backdrop_cache: Dict[Tuple[int, int], pygame.Surface] = {}
        self._flash_cache: Dict[Tuple[int, int], pygame.Surface] = {}
        self._particle_cache: Dict[Tuple[int, str, Tuple[int, int, int]], pygame.Surface] = {}
        self._white_px_surf: Optional[pygame.Surface] = None
        self._white_disc_surf: Optional[pygame.Surface] = None
        self._white_ring_surf: Optional[pygame.Surface] = None
        self._white_thick_ring_surf: Optional[pygame.Surface] = None
        self._white_diamond_surf: Optional[pygame.Surface] = None
        self._slash_diamond_surf: Optional[pygame.Surface] = None
        self._tactical_arcs_surf: Optional[pygame.Surface] = None

    # ==========================================================================
    # CACHED WHITE PRIMITIVES & GPU-DIRECT HELPERS
    # ==========================================================================
    def _get_white_px(self) -> pygame.Surface:
        if self._white_px_surf is None:
            s = pygame.Surface((2, 2), pygame.SRCALPHA)
            s.fill((255, 255, 255, 255))
            self._white_px_surf = s
        return self._white_px_surf

    def _get_white_disc(self) -> pygame.Surface:
        if self._white_disc_surf is None:
            sz = 128
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 255), (sz // 2, sz // 2), 60)
            self._white_disc_surf = s
        return self._white_disc_surf

    def _get_white_ring(self) -> pygame.Surface:
        if self._white_ring_surf is None:
            sz = 256
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 255), (sz // 2, sz // 2), 120, width=8)
            self._white_ring_surf = s
        return self._white_ring_surf

    def _get_white_thick_ring(self) -> pygame.Surface:
        if self._white_thick_ring_surf is None:
            sz = 256
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 255), (sz // 2, sz // 2), 116, width=20)
            self._white_thick_ring_surf = s
        return self._white_thick_ring_surf

    def _get_white_diamond(self) -> pygame.Surface:
        if self._white_diamond_surf is None:
            sz = 48
            c = sz * 0.5
            r = 21.0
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

    def _get_tactical_arcs(self) -> pygame.Surface:
        if self._tactical_arcs_surf is None:
            sz = 256
            rc = sz // 2
            arc_r = 120
            arc_rect = pygame.Rect(rc - arc_r, rc - arc_r, arc_r * 2, arc_r * 2)
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            for seg in range(4):
                a0 = math.radians(seg * 90.0 + 14.0)
                a1 = math.radians(seg * 90.0 + 76.0)
                pygame.draw.arc(s, (255, 255, 255, 255), arc_rect, a0, a1, width=5)
            self._tactical_arcs_surf = s
        return self._tactical_arcs_surf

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
        tex = gl.surface_to_texture(self._get_white_px(), cache_key=("dodge_white_px",))
        tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
        gl.draw_texture(tex, float(x), float(y), float(w), float(h), tint=tint, alpha_mult=alpha_mult)

    def _gl_draw_disc(
        self,
        gl: Any,
        cx: float,
        cy: float,
        radius: float,
        color: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        if radius <= 0.5 or alpha_mult <= 0.002:
            return
        tex = gl.surface_to_texture(self._get_white_disc(), cache_key=("dodge_white_disc",))
        d = float(radius) * 2.0
        tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
        gl.draw_texture(tex, float(cx) - radius, float(cy) - radius, d, d, tint=tint, alpha_mult=alpha_mult)

    def _gl_draw_ring(
        self,
        gl: Any,
        cx: float,
        cy: float,
        radius: float,
        color: Tuple[int, ...],
        thick: bool = False,
        alpha_mult: float = 1.0,
    ):
        if radius <= 1.0 or alpha_mult <= 0.002:
            return
        if thick:
            tex = gl.surface_to_texture(self._get_white_thick_ring(), cache_key=("dodge_white_thick_ring",))
        else:
            tex = gl.surface_to_texture(self._get_white_ring(), cache_key=("dodge_white_ring",))
        d = float(radius) * 2.0
        tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
        gl.draw_texture(tex, float(cx) - radius, float(cy) - radius, d, d, tint=tint, alpha_mult=alpha_mult)

    def _gl_draw_diamond(
        self,
        gl: Any,
        cx: float,
        cy: float,
        radius: float,
        color: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        if radius <= 0.5 or alpha_mult <= 0.002:
            return
        tex = gl.surface_to_texture(self._get_white_diamond(), cache_key=("dodge_white_diamond",))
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

    @staticmethod
    def _draw_box_surface(
        surf: pygame.Surface,
        gl: Any,
        box_surf: pygame.Surface,
        cache_key: Tuple[Any, ...],
        x: int,
        y: int,
        draw_w: Optional[int] = None,
        draw_h: Optional[int] = None,
        alpha_mult: float = 1.0,
    ):
        tw = box_surf.get_width() if draw_w is None else draw_w
        th = box_surf.get_height() if draw_h is None else draw_h
        if gl is not None:
            tex = gl.surface_to_texture(box_surf, cache_key=cache_key)
            gl.draw_texture(
                tex,
                float(x),
                float(y),
                float(tw),
                float(th),
                alpha_mult=alpha_mult,
            )
        else:
            if tw != box_surf.get_width() or th != box_surf.get_height():
                scaled = pygame.transform.smoothscale(box_surf, (max(1, tw), max(1, th)))
                surf.blit(scaled, (x, y))
            else:
                surf.blit(box_surf, (x, y))

    @staticmethod
    def _draw_brackets(
        surf: pygame.Surface,
        gl: Any,
        rect: pygame.Rect,
        color: Tuple[int, ...],
        length: int,
        thickness: int,
    ):
        if gl is None:
            draw_corner_brackets(surf, rect, color, length=length, thickness=thickness)
        else:
            gl_draw_corner_brackets(rect, color, length=length, thickness=thickness)

    @staticmethod
    def _draw_diamond_pip(
        surf: pygame.Surface,
        gl: Any,
        cx: int,
        cy: int,
        radius: int = 7,
        fill: Tuple[int, ...] = (24, 30, 38, 245),
        border: Tuple[int, ...] = (212, 175, 55, 255),
        active: bool = False,
    ):
        if gl is None:
            draw_diamond_pip(surf, cx, cy, radius, fill, border, active)
            return
        gl.draw_diamond(cx, cy, radius, fill=fill, border=border, border_w=1.0)
        if active and radius >= 5:
            gl.draw_diamond(cx, cy, max(2, radius - 4), fill=border, border=None, border_w=0.0)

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
        rendered = RenderCache.text(
            text,
            size=size,
            color=tuple(color[:3]),
            bold=bold,
            max_width=max_width,
        )
        if gl is not None:
            tex = gl.surface_to_texture(
                rendered,
                cache_key=("dodge_prompt_text", text, size, tuple(color[:3]), bold, max_width),
            )
            gl.draw_texture(
                tex,
                float(x),
                float(y),
                float(rendered.get_width()),
                float(rendered.get_height()),
                alpha_mult=alpha_mult,
            )
        else:
            if alpha_mult < 0.99:
                rendered.set_alpha(max(0, min(255, int(alpha_mult * 255.0))))
                surf.blit(rendered, (x, y))
                rendered.set_alpha(255)
            else:
                surf.blit(rendered, (x, y))
        return rendered

    @staticmethod
    def _get_entrance_scale(prompt: DodgePromptController) -> float:
        if prompt.entrance_timer <= 0.0:
            return 1.0
        u = max(0.0, min(1.0, 1.0 - (prompt.entrance_timer / DodgePromptController.ENTRANCE_DURATION)))
        if u < 0.72:
            t = u / 0.72
            return 1.24 - 0.27 * (1.0 - (1.0 - t) ** 3)
        t = (u - 0.72) / 0.28
        return 0.97 + 0.03 * t

    def _get_backdrop(self, sw: int, sh: int) -> pygame.Surface:
        key = (sw, sh)
        cached = self._backdrop_cache.get(key)
        if cached is not None:
            return cached
        if len(self._backdrop_cache) > 6:
            self._backdrop_cache.clear()

        bg = pygame.Surface((sw, sh), pygame.SRCALPHA)
        bg.fill((8, 10, 18, 118))
        band_h = int(sh * 0.34)
        band_y = (sh - band_h) // 2
        pygame.draw.rect(bg, (10, 14, 24, 155), (0, band_y, sw, band_h))
        pygame.draw.line(bg, (255, 214, 108, 145), (0, band_y), (sw, band_y), width=2)
        pygame.draw.line(bg, (255, 214, 108, 145), (0, band_y + band_h), (sw, band_y + band_h), width=2)
        self._backdrop_cache[key] = bg
        return bg

    # ==========================================================================
    # MAIN DRAW PIPELINE
    # ==========================================================================
    def draw(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        prompt: DodgePromptController,
    ):
        if not prompt.sequence_active:
            return

        sw, sh = bounds
        gl = get_gl_renderer()
        sx_off, sy_off = prompt.get_shake_offset()

        # 1. Cinematic Backdrop with smooth entrance fade
        if prompt.entrance_timer > 0.0:
            ent_u = Saturate(1.0 - (prompt.entrance_timer / DodgePromptController.ENTRANCE_DURATION))
        else:
            ent_u = 1.0

        if gl is not None:
            band_h = int(sh * 0.34)
            band_y = (sh - band_h) // 2
            self._gl_draw_solid_rect(gl, 0, 0, sw, sh, (8, 10, 18, int(118 * ent_u)))
            self._gl_draw_solid_rect(gl, 0, band_y, sw, band_h, (10, 14, 24, int(155 * ent_u)))
            line_col = (255, 214, 108, int(145 * ent_u))
            gl.draw_line((0.0, float(band_y)), (float(sw), float(band_y)), line_col, thickness=2.0)
            gl.draw_line((0.0, float(band_y + band_h)), (float(sw), float(band_y + band_h)), line_col, thickness=2.0)
        else:
            backdrop = self._get_backdrop(sw, sh)
            backdrop.set_alpha(int(255 * ent_u))
            surf.blit(backdrop, (0, 0))
            backdrop.set_alpha(255)

        # 2. Center-Stage Dodge Command dispatched by weapon/ability puzzle_type
        if prompt.puzzle_type == "DirectPrecision":
            self._draw_dodge_direct(surf, gl, sw, sh, prompt, sx_off, sy_off)
        elif prompt.puzzle_type == "CutPrecision":
            self._draw_dodge_cut(surf, gl, sw, sh, prompt, sx_off, sy_off)
        elif prompt.puzzle_type == "StabilizePrecision":
            self._draw_dodge_stabilize(surf, gl, sw, sh, prompt, sx_off, sy_off)
        else:
            self._draw_dodge_panel(surf, gl, sw, sh, prompt, sx_off, sy_off)

        # 3. Kinetic VFX Layers: Shockwaves, Slash Streaks, & Particles
        self._draw_vfx_layers(surf, gl, sw, sh, prompt, sx_off, sy_off)

        # 4. Callout Grade & Final Verdict Badge
        self._draw_callout_and_verdict(surf, gl, sw, sh, prompt, sx_off, sy_off)

        # 5. Full-Screen Flash Overlay
        if prompt.screen_flash_timer > 0.0 and prompt.screen_flash_max > 0.0:
            ratio = Saturate(prompt.screen_flash_timer / prompt.screen_flash_max)
            flash_scale = 0.60 if prompt.puzzle_type == "StabilizePrecision" else 1.0
            flash_alpha = int(115 * flash_scale * (ratio ** 1.4))
            if flash_alpha > 4:
                if gl is not None:
                    self._gl_draw_solid_rect(gl, 0, 0, sw, sh, (*prompt.screen_flash_color, flash_alpha))
                else:
                    flash_key = (sw, sh)
                    flash_surf = self._flash_cache.get(flash_key)
                    if flash_surf is None:
                        flash_surf = pygame.Surface(flash_key, pygame.SRCALPHA)
                        if len(self._flash_cache) >= 6:
                            self._flash_cache.clear()
                        self._flash_cache[flash_key] = flash_surf
                    flash_surf.fill((*prompt.screen_flash_color, flash_alpha))
                    surf.blit(flash_surf, (0, 0))

    def _draw_dodge_panel(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        prompt: DodgePromptController,
        sx_off: int,
        sy_off: int,
    ):
        ent_scale = self._get_entrance_scale(prompt)
        base_panel_w = max(20, min(940, int(sw * 0.78)))
        base_panel_h = 184
        panel_w = max(20, int(base_panel_w * ent_scale))
        panel_h = max(20, int(base_panel_h * ent_scale))
        px = (sw - panel_w) // 2 + sx_off
        py = int(sh * 0.50) - panel_h // 2 + sy_off
        panel_rect = pygame.Rect(px, py, panel_w, panel_h)

        is_flashing = prompt.input_flash_timer > 0.0
        grade_color = DodgePromptController.grade_color(prompt.last_grade)
        border_col = grade_color if is_flashing else PALETTE["border_gold"]
        bg_col = (22, 26, 42, 244) if is_flashing else (12, 15, 26, 240)
        bw_px = 3 if is_flashing else 2

        base_box = RenderCache.box(
            base_panel_w,
            base_panel_h,
            bg_col,
            border=border_col,
            border_w=bw_px,
            radius=10,
            top_highlight=True,
        )
        self._draw_box_surface(
            surf,
            gl,
            base_box,
            ("dodge_panel", base_panel_w, base_panel_h, is_flashing, border_col),
            px,
            py,
            draw_w=panel_w,
            draw_h=panel_h,
        )
        self._draw_brackets(
            surf, gl, panel_rect.inflate(10, 10), border_col if is_flashing else PALETTE["accent_gold"], length=18, thickness=3
        )

        # Header text
        title = f"DEFENSE COMMAND  //  {prompt.ability_name.upper()}"
        self._draw_text(surf, gl, title, px + 24, py + 13, 15, PALETTE["accent_gold"], True, max(40, panel_w - 48))

        instruction = f"[ SPACE ]  EVADE   •   HIT {prompt.current_hit} / {prompt.total_hits}"
        pulse_color = (255, 250, 226) if int(prompt.sequence_elapsed * 8) % 2 == 0 else PALETTE["accent_gold"]
        inst_max_w = max(40, panel_w - 48)
        inst_surf = RenderCache.text(instruction, size=14, color=pulse_color, bold=True, max_width=inst_max_w)
        self._draw_text(
            surf,
            gl,
            instruction,
            panel_rect.right - inst_surf.get_width() - 24,
            py + 14,
            14,
            pulse_color,
            True,
            inst_max_w,
        )

        names = f"{prompt.attacker_name}  >  {prompt.target_name}"
        self._draw_text(surf, gl, names, px + 24, py + 36, 12, PALETTE["text_secondary"], False, max(80, panel_w - 48))

        # Timing Track
        track_x = px + 42
        base_track_w = max(40, base_panel_w - 84)
        track_w = max(40, panel_w - 84)
        track_y = py + int(panel_h * 0.38)
        track_h = 44
        track_rect = pygame.Rect(track_x, track_y, track_w, track_h)

        if gl is not None:
            track_box = RenderCache.box(
                base_track_w,
                track_h,
                (18, 22, 34),
                border=border_col,
                border_w=2,
                radius=8,
            )
            self._draw_box_surface(
                surf,
                gl,
                track_box,
                ("dodge_track", base_track_w, track_h, is_flashing, border_col),
                track_x,
                track_y,
                draw_w=track_w,
                draw_h=track_h,
            )
        else:
            pygame.draw.rect(surf, (18, 22, 34), track_rect, border_radius=8)
            pygame.draw.rect(surf, (44, 52, 74), track_rect.inflate(-4, -4), width=1, border_radius=6)
            pygame.draw.rect(surf, border_col, track_rect, width=2, border_radius=8)

        # Swept danger fill from IMPACT (right) to marker
        marker_norm = prompt.progress
        marker_x = track_x + int(marker_norm * track_w)
        swept_w = (track_x + track_w) - marker_x
        if swept_w > 4 and prompt.active:
            if gl is not None:
                self._gl_draw_solid_rect(gl, marker_x, track_y + 2, swept_w - 2, track_h - 4, (255, 132, 96, 36))
            else:
                fill_surf = pygame.Surface((swept_w, track_h - 4), pygame.SRCALPHA)
                fill_surf.fill((255, 132, 96, 36))
                surf.blit(fill_surf, (marker_x, track_y + 2))

        # Timing Windows (GRAZE -> GOOD -> PERFECT)
        safe_x = track_x + int(track_w * (1.0 - DodgePromptController.PERFECT_WINDOW[1]))
        safe_right = track_x + int(track_w * (1.0 - DodgePromptController.PERFECT_WINDOW[0]))
        good_x = track_x + int(track_w * (1.0 - DodgePromptController.GOOD_WINDOW[1]))
        good_right = track_x + int(track_w * (1.0 - DodgePromptController.GOOD_WINDOW[0]))
        graze_x = track_x + int(track_w * (1.0 - DodgePromptController.GRAZE_WINDOW[1]))
        graze_right = track_x + int(track_w * (1.0 - DodgePromptController.GRAZE_WINDOW[0]))

        graze_rect = pygame.Rect(graze_x, track_y + 4, max(1, graze_right - graze_x), track_h - 8)
        good_rect = pygame.Rect(good_x, track_y + 3, max(1, good_right - good_x), track_h - 6)
        pop_expand = int((prompt.hit_pulse_timer / 0.35) * 10) if prompt.hit_pulse_timer > 0.0 else 0
        perf_rect = pygame.Rect(
            safe_x - pop_expand // 2,
            track_y + 1 - pop_expand // 2,
            max(1, safe_right - safe_x) + pop_expand,
            track_h - 2 + pop_expand,
        )
        perf_col = grade_color if (prompt.hit_pulse_timer > 0.0 and prompt.last_grade) else (255, 228, 118)

        if gl is not None:
            self._gl_draw_solid_rect(gl, graze_rect.x, graze_rect.y, graze_rect.width, graze_rect.height, (192, 93, 65, 115))
            self._gl_draw_solid_rect(gl, good_rect.x, good_rect.y, good_rect.width, good_rect.height, (46, 134, 178, 195))
            self._gl_draw_solid_rect(gl, perf_rect.x, perf_rect.y, perf_rect.width, perf_rect.height, perf_col)
        else:
            pygame.draw.rect(surf, (192, 93, 65, 115), graze_rect, border_radius=5)
            pygame.draw.rect(surf, (46, 134, 178, 195), good_rect, border_radius=5)
            pygame.draw.rect(surf, perf_col, perf_rect, border_radius=4)

        safe_center_x = track_x + int(track_w * 0.25)
        self._draw_line(surf, gl, (safe_center_x, track_y - 7), (safe_center_x, track_y + track_h + 7), (255, 255, 242, 255), 3)

        # Approaching Telegraph Ring (converging onto EVADE center, like LinePrecision)
        if prompt.active and not prompt.is_complete:
            dist_to_perfect = DodgePromptController.PERFECT_WINDOW[0] - prompt.timing_progress
            if 0.0 < dist_to_perfect < 0.45:
                beat_ratio = dist_to_perfect / 0.45
                ring_r = max(12, int(12 + beat_ratio * 56))
                ring_alpha = int(235 * (1.0 - beat_ratio * 0.55))
                cy_track = track_y + track_h // 2
                if gl is not None:
                    self._gl_draw_ring(gl, float(safe_center_x), float(cy_track), float(ring_r), (255, 234, 132, ring_alpha))
                else:
                    ring_layer = pygame.Surface((ring_r * 2 + 8, ring_r * 2 + 8), pygame.SRCALPHA)
                    pygame.draw.circle(ring_layer, (255, 234, 132, ring_alpha), (ring_r + 4, ring_r + 4), ring_r, width=3)
                    surf.blit(ring_layer, (safe_center_x - ring_r - 4, cy_track - ring_r - 4))

        # Motion Trail behind incoming marker (moving right-to-left)
        trail_w = 78
        trail_end = min(track_x + track_w, marker_x + trail_w)
        if trail_end > marker_x and prompt.active:
            tw = trail_end - marker_x
            if gl is not None:
                for step in range(4):
                    frac = (4 - step) / 4.0
                    seg_x = marker_x + int(tw * (step / 4.0))
                    seg_w = max(1, int(tw / 4.0) + 1)
                    self._gl_draw_solid_rect(gl, seg_x, track_y + 2, seg_w, track_h - 4, (255, 238, 164, int(110 * frac)))
            else:
                trail_surf = pygame.Surface((tw, track_h - 4), pygame.SRCALPHA)
                for step in range(4):
                    frac = (4 - step) / 4.0
                    seg_x = int(tw * (step / 4.0))
                    seg_w = max(1, int(tw / 4.0) + 1)
                    pygame.draw.rect(trail_surf, (255, 238, 164, int(110 * frac)), (seg_x, 0, seg_w, track_h - 4))
                surf.blit(trail_surf, (marker_x, track_y + 2))

        # Glowing Marker Line + Diamond Pip
        marker_color = grade_color if is_flashing else (255, 220, 110, 255)
        self._draw_line(surf, gl, (marker_x, track_y - 14), (marker_x, track_y + track_h + 14), marker_color, 8)
        self._draw_line(surf, gl, (marker_x, track_y - 12), (marker_x, track_y + track_h + 12), (255, 255, 250, 255), 3)
        self._draw_diamond_pip(
            surf,
            gl,
            marker_x,
            track_y - 15,
            radius=8,
            fill=marker_color if len(marker_color) == 3 else marker_color[:3],
            border=(255, 250, 232),
            active=True,
        )

        # Track Labels & Diamond Combo Pips
        self._draw_text(surf, gl, "IMPACT", track_x + track_w - 54, track_y + track_h + 8, 9, (255, 134, 116), True, 54)
        self._draw_text(surf, gl, "EVADE", safe_x - 8, track_y + track_h + 8, 9, (255, 228, 118), True, 64)
        self._draw_combo_pips(surf, gl, prompt, track_x, track_y + track_h + 26, track_w)

    # ==========================================================================
    # DIRECT PRECISION DODGE (RANGED / RETICLE)
    # ==========================================================================
    def _draw_dodge_direct(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        prompt: DodgePromptController,
        sx_off: int,
        sy_off: int,
    ):
        ent_scale = self._get_entrance_scale(prompt)
        cx = sw // 2 + sx_off
        cy = int(sh * 0.47) + sy_off

        base_r = max(32, int(92 * ent_scale))
        good_outer_r = int(base_r * 1.36)
        good_inner_r = int(base_r * 0.64)
        spin_deg = (prompt.sequence_elapsed * 95.0) % 360.0
        arc_r = good_outer_r + 18

        is_flashing = prompt.input_flash_timer > 0.0
        grade_color = DodgePromptController.grade_color(prompt.last_grade)
        ring_accent = grade_color if is_flashing else (255, 224, 112)

        if gl is not None:
            fcx, fcy = float(cx), float(cy)
            self._gl_draw_disc(gl, fcx, fcy, float(good_outer_r + 12), (12, 16, 26, 175))
            self._gl_draw_ring(gl, fcx, fcy, float(good_outer_r), (68, 186, 236, 78), thick=True)
            self._gl_draw_ring(gl, fcx, fcy, float(base_r), (*ring_accent, 245), thick=False)
            self._gl_draw_ring(gl, fcx, fcy, float(good_inner_r), (255, 246, 196, 140), thick=False)

            arcs_tex = gl.surface_to_texture(self._get_tactical_arcs(), cache_key=("dodge_tactical_arcs",))
            arc_d = float(arc_r) * 2.0
            self._gl_draw_rotated_texture(
                gl=gl,
                tex=arcs_tex,
                center=(fcx, fcy),
                base_w=arc_d,
                base_h=arc_d,
                angle_deg=spin_deg,
                tint=(255, 214, 108, 195),
            )

            for ang_deg in (0, 90, 180, 270):
                rad = math.radians(ang_deg)
                x1 = fcx + math.cos(rad) * (base_r - 24)
                y1 = fcy + math.sin(rad) * (base_r - 24)
                x2 = fcx + math.cos(rad) * (good_outer_r + 22)
                y2 = fcy + math.sin(rad) * (good_outer_r + 22)
                gl.draw_line((x1, y1), (x2, y2), (255, 238, 174, 225), thickness=3.0)

            if prompt.active and not prompt.is_complete:
                cur_scale = prompt.get_current_ring_scale()
                shrink_r = max(14, int(base_r * cur_scale))
                err = abs(cur_scale - DodgePromptController.RING_TARGET_SCALE)
                if err <= DodgePromptController.RING_PERFECT_TOLERANCE:
                    ring_col = (255, 248, 168, 255)
                    glow_col = (255, 220, 96, 120)
                elif err <= DodgePromptController.RING_GOOD_TOLERANCE:
                    ring_col = (118, 236, 255, 248)
                    glow_col = (72, 196, 248, 105)
                elif err <= DodgePromptController.RING_GRAZE_TOLERANCE:
                    ring_col = (255, 178, 108, 235)
                    glow_col = (255, 150, 82, 95)
                else:
                    ring_col = (238, 244, 255, 225)
                    glow_col = (180, 200, 235, 70)
                self._gl_draw_ring(gl, fcx, fcy, float(shrink_r), glow_col, thick=True)
                self._gl_draw_ring(gl, fcx, fcy, float(shrink_r), ring_col, thick=False)
        else:
            canvas_sz = int(base_r * 5.4)
            rc = canvas_sz // 2
            reticle_layer = pygame.Surface((canvas_sz, canvas_sz), pygame.SRCALPHA)
            pygame.draw.circle(reticle_layer, (12, 16, 26, 175), (rc, rc), good_outer_r + 12)
            pygame.draw.circle(reticle_layer, (68, 186, 236, 78), (rc, rc), good_outer_r, width=12)
            pygame.draw.circle(reticle_layer, (*ring_accent, 245), (rc, rc), base_r, width=5)
            pygame.draw.circle(reticle_layer, (255, 246, 196, 140), (rc, rc), good_inner_r, width=2)

            arc_rect = pygame.Rect(rc - arc_r, rc - arc_r, arc_r * 2, arc_r * 2)
            for seg in range(4):
                a0 = math.radians(spin_deg + seg * 90.0 + 14.0)
                a1 = math.radians(spin_deg + seg * 90.0 + 76.0)
                pygame.draw.arc(reticle_layer, (255, 214, 108, 195), arc_rect, a0, a1, width=3)

            for ang_deg in (0, 90, 180, 270):
                rad = math.radians(ang_deg)
                x1 = rc + int(math.cos(rad) * (base_r - 24))
                y1 = rc + int(math.sin(rad) * (base_r - 24))
                x2 = rc + int(math.cos(rad) * (good_outer_r + 22))
                y2 = rc + int(math.sin(rad) * (good_outer_r + 22))
                pygame.draw.line(reticle_layer, (255, 238, 174, 225), (x1, y1), (x2, y2), width=3)

            if prompt.active and not prompt.is_complete:
                cur_scale = prompt.get_current_ring_scale()
                shrink_r = max(14, int(base_r * cur_scale))
                err = abs(cur_scale - DodgePromptController.RING_TARGET_SCALE)
                if err <= DodgePromptController.RING_PERFECT_TOLERANCE:
                    ring_col = (255, 248, 168, 255)
                    glow_col = (255, 220, 96, 120)
                    ring_w = 8
                elif err <= DodgePromptController.RING_GOOD_TOLERANCE:
                    ring_col = (118, 236, 255, 248)
                    glow_col = (72, 196, 248, 105)
                    ring_w = 6
                elif err <= DodgePromptController.RING_GRAZE_TOLERANCE:
                    ring_col = (255, 178, 108, 235)
                    glow_col = (255, 150, 82, 95)
                    ring_w = 5
                else:
                    ring_col = (238, 244, 255, 225)
                    glow_col = (180, 200, 235, 70)
                    ring_w = 5
                pygame.draw.circle(reticle_layer, glow_col, (rc, rc), shrink_r, width=ring_w + 6)
                pygame.draw.circle(reticle_layer, ring_col, (rc, rc), shrink_r, width=ring_w)

            surf.blit(reticle_layer, (cx - rc, cy - rc))

        hdr_w = 480
        hdr_h = 40
        hx = cx - hdr_w // 2
        hy = cy - good_outer_r - 68
        hdr_box = RenderCache.box(hdr_w, hdr_h, (12, 16, 28, 238), border=ring_accent, border_w=2, radius=6)
        self._draw_box_surface(surf, gl, hdr_box, ("dodge_direct_hdr", hdr_w, hdr_h, is_flashing, ring_accent), hx, hy)

        hdr_txt = f"DIRECT EVADE  //  {prompt.ability_name.upper()}"
        hdr_s = RenderCache.text(hdr_txt, size=14, color=PALETTE["accent_gold"], bold=True, max_width=hdr_w - 24)
        self._draw_text(
            surf,
            gl,
            hdr_txt,
            cx - hdr_s.get_width() // 2,
            hy + (hdr_h - hdr_s.get_height()) // 2,
            size=14,
            color=PALETTE["accent_gold"],
            bold=True,
            max_width=hdr_w - 24,
        )

        panel_w = 460
        panel_h = 68
        px = cx - panel_w // 2
        py = cy + good_outer_r + 24
        box = RenderCache.box(
            panel_w,
            panel_h,
            (12, 16, 28, 240),
            border=ring_accent,
            border_w=2,
            radius=8,
            top_highlight=True,
        )
        self._draw_box_surface(surf, gl, box, ("dodge_direct_panel", panel_w, panel_h, is_flashing, ring_accent), px, py)
        self._draw_brackets(surf, gl, pygame.Rect(px, py, panel_w, panel_h).inflate(8, 8), ring_accent, length=14, thickness=2)

        pulse_color = (255, 250, 226) if int(prompt.sequence_elapsed * 8) % 2 == 0 else PALETTE["accent_gold"]
        prompt_txt = f"[ SPACE ]  DEFLECT   •   HIT {prompt.current_hit} / {prompt.total_hits}"
        prompt_s = RenderCache.text(prompt_txt, size=14, color=pulse_color, bold=True)
        self._draw_text(surf, gl, prompt_txt, cx - prompt_s.get_width() // 2, py + 8, 14, pulse_color, True)
        self._draw_combo_pips(surf, gl, prompt, px, py + 46, panel_w)

    # ==========================================================================
    # CUT PRECISION DODGE (OSU! SLIDER WITH PEN / CURSOR TRACE)
    # ==========================================================================
    def _draw_dodge_cut(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        prompt: DodgePromptController,
        sx_off: int,
        sy_off: int,
    ):
        pts = prompt.slider_points
        if not pts:
            return

        screen_pts = [(int(p[0] * sw) + sx_off, int(p[1] * sh) + sy_off) for p in pts]
        head_x, head_y = screen_pts[0]
        tail_x, tail_y = screen_pts[-1]
        circle_r = max(24, int(sh * 0.046))
        track_outer_r = circle_r + 5
        track_inner_r = max(16, circle_r - 3)

        hdr_w = 520
        hdr_h = 40
        hx = sw // 2 - hdr_w // 2 + sx_off
        hy = int(sh * 0.24) + sy_off
        hdr_box = RenderCache.box(hdr_w, hdr_h, (12, 16, 28, 238), border=PALETTE["border_gold"], border_w=2, radius=6)
        self._draw_box_surface(surf, gl, hdr_box, ("dodge_cut_hdr", hdr_w, hdr_h), hx, hy)

        hdr_txt = f"CUT EVADE  //  {prompt.ability_name.upper()}  [ HOLD LMB / SPACE ]"
        hdr_s = RenderCache.text(hdr_txt, size=14, color=PALETTE["accent_gold"], bold=True, max_width=hdr_w - 24)
        self._draw_text(
            surf,
            gl,
            hdr_txt,
            hx + (hdr_w - hdr_s.get_width()) // 2,
            hy + (hdr_h - hdr_s.get_height()) // 2,
            size=14,
            color=PALETTE["accent_gold"],
            bold=True,
            max_width=hdr_w - 24,
        )

        if len(screen_pts) >= 2:
            if gl is not None:
                for px_i, py_i in screen_pts:
                    self._gl_draw_disc(gl, float(px_i), float(py_i), float(track_outer_r), (56, 178, 255, 225))
                for px_i, py_i in screen_pts:
                    self._gl_draw_disc(gl, float(px_i), float(py_i), float(track_inner_r), (146, 28, 42, 240))
                for i in range(len(screen_pts) - 1):
                    p0, p1 = screen_pts[i], screen_pts[i + 1]
                    gl.draw_line((float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])), (255, 214, 138, 120), thickness=2.0)
            else:
                for px_i, py_i in screen_pts:
                    pygame.draw.circle(surf, (56, 178, 255), (px_i, py_i), track_outer_r)
                for px_i, py_i in screen_pts:
                    pygame.draw.circle(surf, (146, 28, 42), (px_i, py_i), track_inner_r)
                pygame.draw.lines(surf, (255, 214, 138), False, screen_pts, width=2)

        if len(prompt.slider_node_t) >= 2:
            end_grade = prompt.grades[-1] if len(prompt.grades) >= len(prompt.slider_node_t) else None
            end_col = DodgePromptController.grade_color(end_grade) if end_grade else (216, 36, 48)
            if gl is not None:
                self._gl_draw_disc(gl, float(tail_x), float(tail_y), float(circle_r + 3), (245, 248, 255, 250))
                self._gl_draw_disc(gl, float(tail_x), float(tail_y), float(circle_r - 4), (*end_col, 255))
            else:
                pygame.draw.circle(surf, (245, 248, 255), (tail_x, tail_y), circle_r + 3)
                pygame.draw.circle(surf, end_col, (tail_x, tail_y), circle_r - 4)

        for i in range(1, max(1, len(prompt.slider_node_t) - 1)):
            pt = prompt.sample_slider_point(prompt.slider_node_t[i])
            tx = int(pt[0] * sw) + sx_off
            ty = int(pt[1] * sh) + sy_off
            if i < len(prompt.grades):
                t_col = DodgePromptController.grade_color(prompt.grades[i])
                if gl is not None:
                    self._gl_draw_disc(gl, float(tx), float(ty), 9.0, (*t_col, 255))
                else:
                    pygame.draw.circle(surf, t_col, (tx, ty), 9)
            else:
                if gl is not None:
                    self._gl_draw_ring(gl, float(tx), float(ty), 8.0, (255, 255, 255, 235), thick=False)
                else:
                    pygame.draw.circle(surf, (255, 255, 255), (tx, ty), 8, width=3)

        head_grade = prompt.grades[0] if prompt.grades else None
        head_col = DodgePromptController.grade_color(head_grade) if head_grade else (224, 34, 46)
        if gl is not None:
            self._gl_draw_disc(gl, float(head_x), float(head_y), float(circle_r + 4), (250, 252, 255, 255))
            self._gl_draw_disc(gl, float(head_x), float(head_y), float(circle_r - 4), (*head_col, 255))
        else:
            pygame.draw.circle(surf, (250, 252, 255), (head_x, head_y), circle_r + 4)
            pygame.draw.circle(surf, head_col, (head_x, head_y), circle_r - 4)

        num_s = RenderCache.text("1", size=24, color=(255, 255, 255), bold=True)
        self._draw_text(
            surf, gl, "1", head_x - num_s.get_width() // 2, head_y - num_s.get_height() // 2,
            size=24, color=(255, 255, 255), bold=True,
        )

        if not prompt.slider_head_started and not prompt.is_complete:
            app_u = max(0.0, min(1.3, prompt.slider_head_approach))
            scale = max(0.85, 2.55 - 1.55 * app_u)
            app_r = circle_r * scale
            app_col = (255, 234, 128, 245) if abs(app_u - 1.0) <= 0.16 else (255, 68, 78, 235)
            if gl is not None:
                self._gl_draw_ring(gl, float(head_x), float(head_y), float(app_r), app_col, thick=False)
            else:
                pygame.draw.circle(surf, app_col[:3], (head_x, head_y), int(app_r), width=4)

        if prompt.slider_head_started and not prompt.is_complete:
            bx_n, by_n = prompt.sample_slider_point(prompt.slider_progress)
            bx = int(bx_n * sw) + sx_off
            by = int(by_n * sh) + sy_off
            follow_px = max(circle_r + 12, int(prompt.slider_follow_radius * sh))
            locked = prompt.slider_tracking_active
            f_col = (255, 232, 122) if locked else (108, 224, 255)
            if gl is not None:
                if locked:
                    self._gl_draw_disc(gl, float(bx), float(by), float(follow_px), (255, 228, 118, 52))
                self._gl_draw_ring(gl, float(bx), float(by), float(follow_px), (*f_col, 235), thick=locked)
                self._gl_draw_disc(gl, float(bx), float(by), float(circle_r - 5), (255, 248, 226, 245))
                self._gl_draw_disc(gl, float(bx), float(by), float(circle_r - 11), (*f_col, 255))
            else:
                if locked:
                    glow = pygame.Surface((follow_px * 2 + 4, follow_px * 2 + 4), pygame.SRCALPHA)
                    pygame.draw.circle(glow, (255, 228, 118, 55), (follow_px + 2, follow_px + 2), follow_px)
                    surf.blit(glow, (bx - follow_px - 2, by - follow_px - 2))
                pygame.draw.circle(surf, f_col, (bx, by), follow_px, width=4 if locked else 2)
                pygame.draw.circle(surf, (255, 248, 226), (bx, by), circle_r - 5)
                pygame.draw.circle(surf, f_col, (bx, by), circle_r - 11)

        if len(prompt.pointer_trail) >= 2:
            for idx in range(len(prompt.pointer_trail) - 1):
                t0, t1 = prompt.pointer_trail[idx], prompt.pointer_trail[idx + 1]
                alpha = int(190 * (t1[2] / 0.22))
                if alpha <= 5:
                    continue
                p0 = (int(t0[0] * sw) + sx_off, int(t0[1] * sh) + sy_off)
                p1 = (int(t1[0] * sw) + sx_off, int(t1[1] * sh) + sy_off)
                trail_col = (255, 236, 142, alpha) if prompt.is_holding_input else (128, 224, 255, alpha // 2)
                if gl is not None:
                    gl.draw_line((float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])), trail_col, thickness=5.0 if prompt.is_holding_input else 2.5)
                else:
                    pygame.draw.line(surf, trail_col[:3], p0, p1, width=4 if prompt.is_holding_input else 2)

        cur_x = int(prompt.pointer_nx * sw) + sx_off
        cur_y = int(prompt.pointer_ny * sh) + sy_off
        nib_col = (255, 236, 132) if prompt.is_holding_input else (240, 246, 255)
        if gl is not None:
            self._gl_draw_ring(gl, float(cur_x), float(cur_y), 14.0 if prompt.is_holding_input else 11.0, (*nib_col, 240), thick=False)
            self._gl_draw_diamond(gl, float(cur_x), float(cur_y), 6.0, (*nib_col, 255))
        else:
            pygame.draw.circle(surf, nib_col, (cur_x, cur_y), 13 if prompt.is_holding_input else 10, width=2)
            self._draw_diamond_pip(surf, gl, cur_x, cur_y, radius=6, fill=nib_col, border=(20, 24, 36), active=True)

        self._draw_combo_pips(surf, gl, prompt, sw // 2 - 220 + sx_off, int(sh * 0.76) + sy_off, 440)

    # ==========================================================================
    # STABILIZE PRECISION DODGE (2D MOUSE CATCHER ARENA)
    # ==========================================================================
    def _draw_dodge_stabilize(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        prompt: DodgePromptController,
        sx_off: int,
        sy_off: int,
    ):
        ent_scale = self._get_entrance_scale(prompt)
        arena_cx = int(DodgePromptController.STABILIZE_ARENA_CENTER_X * sw) + sx_off
        arena_cy = int(DodgePromptController.STABILIZE_ARENA_CENTER_Y * sh) + sy_off

        base_w = max(140, int(prompt.arena_w * sw))
        base_h = max(120, int(prompt.arena_h * sh))
        arena_w = max(80, int(base_w * ent_scale))
        arena_h = max(80, int(base_h * ent_scale))
        ax = arena_cx - arena_w // 2
        ay = arena_cy - arena_h // 2
        arena_rect = pygame.Rect(ax, ay, arena_w, arena_h)

        is_flashing = prompt.stabilize_catch_flash > 0.0
        border_col = (218, 198, 126) if is_flashing else (118, 228, 255)
        bg_col = (12, 18, 29, 226) if is_flashing else (10, 15, 26, 225)

        arena_box = RenderCache.box(base_w, base_h, bg_col, border=border_col, border_w=3 if is_flashing else 2, radius=8, top_highlight=True)
        self._draw_box_surface(
            surf, gl, arena_box, ("dodge_stab_arena", base_w, base_h, is_flashing), ax, ay, draw_w=arena_w, draw_h=arena_h
        )
        self._draw_brackets(surf, gl, arena_rect.inflate(10, 10), PALETTE["accent_gold"], length=16, thickness=3)

        grid_cols = max(3, int(round(prompt.arena_w * 12)))
        grid_rows = max(3, int(round(prompt.arena_h * 9)))
        for c in range(1, grid_cols):
            gx = ax + int((c / float(grid_cols)) * arena_w)
            if gl is not None:
                gl.draw_line((float(gx), float(ay + 4)), (float(gx), float(ay + arena_h - 4)), (54, 76, 112, 65), 1.0)
            else:
                pygame.draw.line(surf, (32, 46, 68), (gx, ay + 4), (gx, ay + arena_h - 4), width=1)
        for r in range(1, grid_rows):
            gy = ay + int((r / float(grid_rows)) * arena_h)
            if gl is not None:
                gl.draw_line((float(ax + 4), float(gy)), (float(ax + arena_w - 4), float(gy)), (54, 76, 112, 65), 1.0)
            else:
                pygame.draw.line(surf, (32, 46, 68), (ax + 4, gy), (ax + arena_w - 4, gy), width=1)

        hdr_w = max(440, min(sw - 40, max(460, arena_w)))
        hdr_h = 38
        hx = arena_cx - hdr_w // 2
        hy = ay - hdr_h - 14
        hdr_box = RenderCache.box(hdr_w, hdr_h, (12, 16, 28, 240), border=PALETTE["border_gold"], border_w=2, radius=6)
        self._draw_box_surface(surf, gl, hdr_box, ("dodge_stab_hdr", hdr_w, hdr_h), hx, hy)

        left_txt = f"STABILIZE EVADE  //  {prompt.ability_name.upper()}"
        self._draw_text(surf, gl, left_txt, hx + 16, hy + (hdr_h - 16) // 2, size=14, color=PALETTE["accent_gold"], bold=True)

        right_txt = f"[ MOUSE ]  INTERCEPT   •   {prompt.current_hit} / {prompt.total_hits}"
        right_s = RenderCache.text(right_txt, size=14, color=(158, 242, 255), bold=True)
        self._draw_text(surf, gl, right_txt, hx + hdr_w - right_s.get_width() - 16, hy + (hdr_h - right_s.get_height()) // 2, size=14, color=(158, 242, 255), bold=True)

        bx = int(prompt.stabilize_block_nx * sw) + sx_off
        by = int(prompt.stabilize_block_ny * sh) + sy_off
        block_px = max(28, int(prompt.stabilize_block_size * sh))
        half_b = block_px // 2

        nodes_to_draw = prompt.stabilize_nodes if prompt.stabilize_nodes else (
            [{
                "index": float(prompt.current_hit),
                "nx": prompt.stabilize_node_nx,
                "ny": prompt.stabilize_node_ny,
                "fade_timer": prompt.stabilize_node_fade_timer,
                "fade_max": prompt.stabilize_node_fade_max,
            }]
            if prompt.active
            else []
        )

        if nodes_to_draw and not prompt.is_complete:
            oldest = nodes_to_draw[0]
            otx = int(oldest["nx"] * sw) + sx_off
            oty = int(oldest["ny"] * sh) + sy_off
            if gl is not None:
                gl.draw_line((float(bx), float(by)), (float(otx), float(oty)), (255, 224, 112, 72), thickness=2.0)
            else:
                pygame.draw.line(surf, (120, 108, 64), (bx, by), (otx, oty), width=1)

            node_r = max(12, int(DodgePromptController.STABILIZE_NODE_RADIUS_NORM * sh))
            for node in nodes_to_draw:
                tx = int(node["nx"] * sw) + sx_off
                ty = int(node["ny"] * sh) + sy_off
                life_u = max(0.0, min(1.0, node["fade_timer"] / max(0.001, node["fade_max"])))
                is_perf = life_u >= DodgePromptController.STABILIZE_PERFECT_RATIO
                fade_alpha = max(35, min(255, int(255 * (life_u ** 0.65))))
                ring_col = (255, 228, 118) if is_perf else (255, 112, 124)
                core_col = (118, 236, 255) if is_perf else (255, 142, 96)
                timer_r = max(node_r, int(node_r * (1.0 + 1.45 * life_u)))

                if gl is not None:
                    self._gl_draw_ring(gl, float(tx), float(ty), float(timer_r), (*ring_col, fade_alpha), thick=is_perf)
                    self._gl_draw_disc(gl, float(tx), float(ty), float(node_r + 3), (*ring_col, int(fade_alpha * 0.35)))
                    self._gl_draw_diamond(gl, float(tx), float(ty), float(node_r), (*core_col, fade_alpha))
                    self._gl_draw_diamond(gl, float(tx), float(ty), float(node_r * 0.45), (255, 252, 238, fade_alpha))
                else:
                    t_box = (timer_r + 6) * 2
                    t_layer = pygame.Surface((t_box, t_box), pygame.SRCALPHA)
                    tc = t_box // 2
                    pygame.draw.circle(t_layer, (*ring_col, fade_alpha), (tc, tc), timer_r, width=3 if is_perf else 2)
                    pygame.draw.circle(t_layer, (*core_col, fade_alpha), (tc, tc), node_r)
                    pygame.draw.circle(t_layer, (255, 252, 238, fade_alpha), (tc, tc), max(4, node_r // 2))
                    surf.blit(t_layer, (tx - tc, ty - tc))

                idx_str = str(int(node["index"]))
                idx_s = RenderCache.text(idx_str, size=13, color=(255, 255, 255), bold=True)
                self._draw_text(surf, gl, idx_str, tx - idx_s.get_width() // 2, ty - idx_s.get_height() // 2, size=13, color=(255, 255, 255), bold=True, alpha_mult=fade_alpha / 255.0)

        if len(prompt.pointer_trail) >= 2:
            for idx in range(len(prompt.pointer_trail) - 1):
                t0, t1 = prompt.pointer_trail[idx], prompt.pointer_trail[idx + 1]
                alpha = int(155 * (t1[2] / 0.18))
                if alpha <= 6:
                    continue
                p0 = (int(t0[0] * sw) + sx_off, int(t0[1] * sh) + sy_off)
                p1 = (int(t1[0] * sw) + sx_off, int(t1[1] * sh) + sy_off)
                if gl is not None:
                    gl.draw_line((float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])), (128, 228, 255, alpha), thickness=4.0)
                else:
                    pygame.draw.line(surf, (128, 228, 255), p0, p1, width=3)

        block_rect = pygame.Rect(bx - half_b, by - half_b, block_px, block_px)
        block_border = (232, 220, 174) if is_flashing else (255, 220, 110)
        block_fill = (204, 194, 146, 205) if is_flashing else (108, 224, 255, 210)
        block_box = RenderCache.box(block_px, block_px, block_fill, border=block_border, border_w=3, radius=6, top_highlight=True)
        self._draw_box_surface(surf, gl, block_box, ("dodge_stab_block", block_px, is_flashing), block_rect.x, block_rect.y)
        self._draw_diamond_pip(surf, gl, bx, by, radius=max(5, half_b // 2), fill=(255, 250, 232), border=block_border, active=True)

        self._draw_combo_pips(surf, gl, prompt, ax, ay + arena_h + 22, arena_w)

    def _draw_combo_pips(
        self,
        surf: pygame.Surface,
        gl: Any,
        prompt: DodgePromptController,
        x: int,
        y: int,
        width: int,
    ):
        count = prompt.total_hits
        if count <= 0:
            return
        gap = min(28, max(18, width // max(1, count * 2)))
        total_w = (count - 1) * gap
        start_x = x + (width - total_w) // 2
        for index in range(count):
            grade = prompt.grades[index] if index < len(prompt.grades) else None
            active = prompt.active and index == prompt.current_hit - 1
            cx = start_x + index * gap
            if grade is not None:
                col = DodgePromptController.grade_color(grade)
                self._draw_diamond_pip(
                    surf,
                    gl,
                    cx,
                    y,
                    radius=9,
                    fill=col,
                    border=(255, 252, 236),
                    active=True,
                )
            else:
                self._draw_diamond_pip(
                    surf,
                    gl,
                    cx,
                    y,
                    radius=10 if active else 7,
                    fill=(255, 228, 118) if active else (44, 52, 70),
                    border=PALETTE["accent_gold"],
                    active=active,
                )

    # ==========================================================================
    # KINETIC VFX LAYERS (SHOCKWAVES, SLASHES, PARTICLES)
    # ==========================================================================
    def _draw_vfx_layers(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        prompt: DodgePromptController,
        sx_off: int,
        sy_off: int,
    ):
        for swave in prompt.shockwaves:
            u = max(0.0, min(1.0, 1.0 - (swave.life / max(0.001, swave.max_life))))
            ease = 1.0 - ((1.0 - u) ** 2.4)
            rad = max(2, int(swave.start_radius + (swave.end_radius - swave.start_radius) * ease))
            alpha = max(0, min(255, int(245 * ((1.0 - u) ** 1.3))))
            if alpha <= 4:
                continue
            if gl is not None:
                self._gl_draw_ring(
                    gl,
                    swave.nx * sw + sx_off,
                    swave.ny * sh + sy_off,
                    float(rad),
                    (*swave.color, alpha),
                    thick=swave.width >= 5,
                )
            else:
                box_sz = (rad + swave.width + 6) * 2
                layer = pygame.Surface((box_sz, box_sz), pygame.SRCALPHA)
                c = box_sz // 2
                pygame.draw.circle(layer, (*swave.color, alpha), (c, c), rad, width=swave.width)
                px = int(swave.nx * sw) + sx_off - c
                py = int(swave.ny * sh) + sy_off - c
                surf.blit(layer, (px, py))

        slash_tex = None
        if gl is not None and prompt.slashes:
            slash_tex = gl.surface_to_texture(self._get_slash_diamond(), cache_key=("dodge_slash_diamond",))

        for sl in prompt.slashes:
            u = max(0.0, min(1.0, 1.0 - (sl.life / max(0.001, sl.max_life))))
            alpha = max(0, min(255, int(250 * (1.0 - u))))
            if alpha <= 4:
                continue
            cx = sw * sl.nx + sx_off
            cy = sh * sl.ny + sy_off
            half_len = sl.length * (0.45 + 0.65 * (1.0 - (1.0 - u) ** 2)) * 0.5
            thick = max(2.0, 14.0 * (1.0 - u))

            if gl is not None and slash_tex is not None:
                self._gl_draw_rotated_texture(
                    gl=gl,
                    tex=slash_tex,
                    center=(cx, cy),
                    base_w=256.0,
                    base_h=32.0,
                    angle_deg=-sl.angle_deg,
                    scale_x=(half_len * 2.0) / 256.0,
                    scale_y=(thick * 2.0) / 32.0,
                    tint=(*sl.color, alpha),
                )
            else:
                rad_ang = math.radians(sl.angle_deg)
                dx = math.cos(rad_ang) * half_len
                dy = math.sin(rad_ang) * half_len
                perp_x = -math.sin(rad_ang) * thick
                perp_y = math.cos(rad_ang) * thick
                poly = [
                    (cx - dx, cy - dy),
                    (cx + perp_x, cy + perp_y),
                    (cx + dx, cy + dy),
                    (cx - perp_x, cy - perp_y),
                ]
                min_x = int(min(p[0] for p in poly)) - 4
                max_x = int(max(p[0] for p in poly)) + 4
                min_y = int(min(p[1] for p in poly)) - 4
                max_y = int(max(p[1] for p in poly)) + 4
                bw = max(4, max_x - min_x)
                bh = max(4, max_y - min_y)
                local_poly = [(p[0] - min_x, p[1] - min_y) for p in poly]
                sl_surf = pygame.Surface((bw, bh), pygame.SRCALPHA)
                pygame.draw.polygon(sl_surf, (*sl.color, alpha), local_poly)
                surf.blit(sl_surf, (min_x, min_y))

        for p in prompt.particles:
            u = max(0.0, min(1.0, p.life / max(0.001, p.max_life)))
            alpha = max(0, min(255, int(255 * u)))
            if alpha <= 6:
                continue
            px = int(p.nx * sw) + sx_off
            py = int(p.ny * sh) + sy_off
            sz = max(2, int(p.size * (0.45 + 0.55 * u)))

            if gl is not None:
                if p.shape == "diamond":
                    self._gl_draw_diamond(gl, float(px), float(py), float(sz), (*p.color, alpha))
                else:
                    self._gl_draw_disc(gl, float(px), float(py), float(sz), (*p.color, alpha))
            else:
                p_box = sz * 3 + 4
                particle_key = (p_box, p.shape, p.color)
                p_surf = self._particle_cache.get(particle_key)
                if p_surf is None:
                    p_surf = pygame.Surface((p_box, p_box), pygame.SRCALPHA)
                    pc = p_box // 2
                    if p.shape == "diamond":
                        pts = [(pc, pc - sz), (pc + sz, pc), (pc, pc + sz), (pc - sz, pc)]
                        pygame.draw.polygon(p_surf, (*p.color, 255), pts)
                    else:
                        pygame.draw.circle(p_surf, (*p.color, 255), (pc, pc), sz)
                    if len(self._particle_cache) >= 128:
                        self._particle_cache.clear()
                    self._particle_cache[particle_key] = p_surf
                p_surf.set_alpha(alpha)
                pc = p_box // 2
                surf.blit(p_surf, (px - pc, py - pc))

    # ==========================================================================
    # CALLOUT & FINAL VERDICT
    # ==========================================================================
    def _draw_callout_and_verdict(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        prompt: DodgePromptController,
        sx_off: int,
        sy_off: int,
    ):
        cx = sw // 2 + sx_off
        cy = int(sh * 0.30) + sy_off

        if prompt.last_callout_timer > 0.0 and prompt.last_callout_text:
            u = max(0.0, min(1.0, 1.0 - (prompt.last_callout_timer / max(0.01, prompt.last_callout_max))))
            col = DodgePromptController.grade_color(prompt.last_grade)
            pop_y = int(u * 34.0)
            alpha_mult = max(0.0, min(1.0, 1.0 - max(0.0, (u - 0.55) / 0.45)))
            font_sz = 38 if prompt.last_grade == "PERFECT" else 32

            txt_s = RenderCache.text(prompt.last_callout_text, size=font_sz, color=col, bold=True)
            tx = cx - txt_s.get_width() // 2
            ty = cy - pop_y
            self._draw_text(
                surf,
                gl,
                prompt.last_callout_text,
                tx + 3,
                ty + 3,
                size=font_sz,
                color=(10, 12, 20),
                bold=True,
                alpha_mult=alpha_mult,
            )
            self._draw_text(
                surf,
                gl,
                prompt.last_callout_text,
                tx,
                ty,
                size=font_sz,
                color=col,
                bold=True,
                alpha_mult=alpha_mult,
            )

        if prompt.is_complete and prompt.outcome:
            total = len(prompt.grades)
            perfects = sum(1 for g in prompt.grades if g == "PERFECT")
            evaded = sum(1 for g in prompt.grades if g in ("PERFECT", "GOOD", "GRAZE"))
            if perfects == total and total > 0:
                verdict_key = "ALL_PERFECT"
                verdict_txt = f"ALL PERFECT EVADE!  ({perfects}/{total})"
                v_col = (255, 236, 132)
                bg_col = (34, 52, 26, 246)
            elif prompt.outcome == "SUCCESS":
                verdict_key = "SUCCESS"
                verdict_txt = f"ATTACK EVADED!  ({evaded}/{total})"
                v_col = (255, 224, 118)
                bg_col = (24, 48, 36, 246)
            elif prompt.outcome == "PARTIAL":
                verdict_key = "PARTIAL"
                verdict_txt = f"PARTIAL EVADE  ({evaded}/{total})"
                v_col = (118, 226, 255)
                bg_col = (20, 36, 54, 246)
            else:
                verdict_key = "FAILED"
                verdict_txt = "DEFENSE BREACHED!"
                v_col = (255, 92, 108)
                bg_col = (54, 18, 24, 246)

            v_s = RenderCache.text(verdict_txt, size=24, color=v_col, bold=True)
            bw = v_s.get_width() + 56
            bh = 50
            bx = cx - bw // 2
            by = int(sh * 0.22) + sy_off
            badge_rect = pygame.Rect(bx, by, bw, bh)
            badge = RenderCache.box(bw, bh, bg_col, border=v_col, border_w=3, radius=8, top_highlight=True)
            self._draw_box_surface(
                surf,
                gl,
                badge,
                ("dodge_verdict_badge", verdict_key, bw, bh),
                bx,
                by,
            )
            self._draw_brackets(surf, gl, badge_rect.inflate(8, 8), v_col, length=12, thickness=2)
            self._draw_text(
                surf,
                gl,
                verdict_txt,
                bx + 28,
                by + (bh - v_s.get_height()) // 2,
                size=24,
                color=v_col,
                bold=True,
            )

    @staticmethod
    def _draw_line(
        surf: pygame.Surface,
        gl: Any,
        start: Tuple[int, int],
        end: Tuple[int, int],
        color: Tuple[int, ...],
        width: int,
    ):
        if gl is None:
            pygame.draw.line(surf, color, start, end, width=width)
        else:
            gl.draw_line(
                (float(start[0]), float(start[1])),
                (float(end[0]), float(end[1])),
                color,
                thickness=float(width),
            )
