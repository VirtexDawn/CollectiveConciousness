from __future__ import annotations

import math
import pygame
from typing import Any, Dict, Optional, Tuple

from ...Factories.UIFactory import (
    PALETTE,
    RenderCache,
    draw_corner_brackets,
    draw_diamond_pip,
    get_gl_renderer,
)
from .PuzzleEngine import ActionPuzzleController
from .PuzzleModels import (
    ActionPuzzleSession,
    GRADE_COLORS,
    PuzzleHitGrade,
    PuzzleOutcome,
)


class PuzzleRenderer:
    """Renderer UI Action Puzzle Center-Stage bergaya sinematik dengan shockwave, slash, & partikel."""

    def __init__(self):
        self._backdrop_cache: Dict[Tuple[int, int], pygame.Surface] = {}
        self._white_px_surf: Optional[pygame.Surface] = None
        self._white_disc_surf: Optional[pygame.Surface] = None
        self._white_ring_surf: Optional[pygame.Surface] = None
        self._white_thick_ring_surf: Optional[pygame.Surface] = None
        self._white_diamond_surf: Optional[pygame.Surface] = None
        self._slash_diamond_surf: Optional[pygame.Surface] = None
        self._tactical_arcs_surf: Optional[pygame.Surface] = None

    # ==========================================================================
    # MODERNGL GPU-DIRECT HELPERS & SHAPE CACHES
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
        tex = gl.surface_to_texture(self._get_white_px(), cache_key=("puzzle_white_px",))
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
        tex = gl.surface_to_texture(self._get_white_disc(), cache_key=("puzzle_white_disc",))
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
            tex = gl.surface_to_texture(self._get_white_thick_ring(), cache_key=("puzzle_white_thick_ring",))
        else:
            tex = gl.surface_to_texture(self._get_white_ring(), cache_key=("puzzle_white_ring",))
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
        tex = gl.surface_to_texture(self._get_white_diamond(), cache_key=("puzzle_white_diamond",))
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
                cache_key=("puzzle_txt", text, size, tuple(color[:3]), bold, max_width),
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
    # BACKDROP & MAIN DRAW PIPELINE
    # ==========================================================================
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

    def draw(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        controller: ActionPuzzleController,
    ):
        session = controller.active_session
        if session is None:
            return

        sw, sh = bounds
        gl = get_gl_renderer()
        sx_off, sy_off = controller.get_shake_offset()

        # 1. Backdrop fokus sinematik di tengah layar
        if session.entrance_timer > 0.0:
            ent_u = max(0.0, min(1.0, 1.0 - (session.entrance_timer / 0.26)))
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

        if session.puzzle_type == "StabilizePrecision":
            self._draw_stabilize_precision(surf, gl, sw, sh, controller, session, sx_off, sy_off)
        elif session.puzzle_type == "CutPrecision":
            self._draw_cut_precision(surf, gl, sw, sh, controller, session, sx_off, sy_off)
        elif session.puzzle_type == "DirectPrecision":
            self._draw_direct_precision(surf, gl, sw, sh, controller, session, sx_off, sy_off)
        else:
            self._draw_line_precision(surf, gl, sw, sh, controller, session, sx_off, sy_off)

        # 3. Efek Kinetik: Shockwaves, Slash Streaks, & Partikel Percikan
        self._draw_vfx_layers(surf, gl, sw, sh, session, sx_off, sy_off)

        # 4. Callout Grade Besar & Verdict Akhir
        self._draw_callout_and_verdict(surf, gl, sw, sh, session, sx_off, sy_off)

        # 5. Screen Flash Overlay saat ketukan SPACE / Start / Finisher
        if session.screen_flash_timer > 0.0 and session.screen_flash_max > 0.0:
            ratio = max(0.0, min(1.0, session.screen_flash_timer / session.screen_flash_max))
            flash_alpha = int(115 * (ratio ** 1.4))
            if flash_alpha > 4:
                if gl is not None:
                    self._gl_draw_solid_rect(gl, 0, 0, sw, sh, (*session.screen_flash_color, flash_alpha))
                else:
                    flash_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
                    flash_surf.fill((*session.screen_flash_color, flash_alpha))
                    surf.blit(flash_surf, (0, 0))

    @staticmethod
    def _get_entrance_scale(session: ActionPuzzleSession) -> float:
        if session.entrance_timer <= 0.0:
            return 1.0
        u = max(0.0, min(1.0, 1.0 - (session.entrance_timer / 0.26)))
        if u < 0.72:
            t = u / 0.72
            return 1.24 - 0.27 * (1.0 - (1.0 - t) ** 3)
        t = (u - 0.72) / 0.28
        return 0.97 + 0.03 * t

    # ==========================================================================
    # LINE PRECISION
    # ==========================================================================
    def _draw_line_precision(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        controller: ActionPuzzleController,
        session: ActionPuzzleSession,
        sx_off: int,
        sy_off: int,
    ):
        ent_scale = self._get_entrance_scale(session)
        base_panel_w = max(20, min(940, int(sw * 0.78)))
        base_panel_h = 172
        panel_w = max(20, int(base_panel_w * ent_scale))
        panel_h = max(20, int(base_panel_h * ent_scale))
        px = (sw - panel_w) // 2 + sx_off
        py = int(sh * 0.50) - panel_h // 2 + sy_off
        panel_rect = pygame.Rect(px, py, panel_w, panel_h)

        is_flashing = session.input_flash_timer > 0.0
        border_col = (255, 244, 176) if is_flashing else PALETTE["border_gold"]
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
            ("puzzle_line_panel", base_panel_w, base_panel_h, is_flashing),
            px,
            py,
            draw_w=panel_w,
            draw_h=panel_h,
        )
        draw_corner_brackets(surf, panel_rect.inflate(10, 10), PALETTE["accent_gold"], length=18, thickness=3)

        title_txt = f"ACTION COMMAND  //  {session.ability_name.upper()}"
        self._draw_text(
            surf,
            gl,
            title_txt,
            px + 24,
            py + 14,
            size=15,
            color=PALETTE["accent_gold"],
            bold=True,
        )

        cur_step = min(session.active_node_idx + 1, session.total_iterations)
        prompt_txt = f"[ SPACE ]  STRIKE   •   {cur_step} / {session.total_iterations}"
        prompt_col = (255, 250, 226) if int(session.elapsed * 8) % 2 == 0 else PALETTE["accent_gold"]
        prompt_s = RenderCache.text(prompt_txt, size=15, color=prompt_col, bold=True)
        self._draw_text(
            surf,
            gl,
            prompt_txt,
            panel_rect.right - prompt_s.get_width() - 24,
            py + 14,
            size=15,
            color=prompt_col,
            bold=True,
        )

        track_x = px + 42
        base_track_w = max(40, base_panel_w - 84)
        track_w = max(40, panel_w - 84)
        track_y = py + int(panel_h * 0.43)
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
                ("puzzle_line_track", base_track_w, track_h, is_flashing),
                track_x,
                track_y,
                draw_w=track_w,
                draw_h=track_h,
            )
        else:
            pygame.draw.rect(surf, (18, 22, 34), track_rect, border_radius=8)
            pygame.draw.rect(surf, (44, 52, 74), track_rect.inflate(-4, -4), width=1, border_radius=6)
            pygame.draw.rect(surf, border_col, track_rect, width=2, border_radius=8)

        cur_norm = max(0.0, min(1.0, session.cursor))
        fill_w = int(cur_norm * track_w)
        if fill_w > 4:
            if gl is not None:
                self._gl_draw_solid_rect(gl, track_x + 2, track_y + 2, fill_w - 2, track_h - 4, (255, 206, 92, 38))
            else:
                fill_surf = pygame.Surface((fill_w, track_h - 4), pygame.SRCALPHA)
                fill_surf.fill((255, 206, 92, 38))
                surf.blit(fill_surf, (track_x, track_y + 2))

        good_half_px = max(14, int(controller.LINE_GOOD_WINDOW * track_w))
        perf_half_px = max(7, int(controller.LINE_PERFECT_WINDOW * track_w))

        for node in session.nodes:
            nx = track_x + int(node.target_pos * track_w)
            is_current = node.status == "pending" and node.index == session.active_node_idx

            if node.status == "resolved":
                col = GRADE_COLORS.get(node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                pop_expand = int((node.pulse_timer / 0.35) * 10) if node.pulse_timer > 0.0 else 0
                zone_rect = pygame.Rect(
                    nx - perf_half_px - pop_expand // 2,
                    track_y - pop_expand // 2,
                    perf_half_px * 2 + pop_expand,
                    track_h + pop_expand,
                )
                if gl is not None:
                    self._gl_draw_solid_rect(gl, zone_rect.x, zone_rect.y, zone_rect.width, zone_rect.height, col)
                else:
                    pygame.draw.rect(surf, col, zone_rect, border_radius=6)
                draw_diamond_pip(
                    surf,
                    nx,
                    track_y + track_h + 24,
                    radius=10,
                    fill=col,
                    border=(255, 252, 236),
                    active=True,
                )
            else:
                good_rect = pygame.Rect(nx - good_half_px, track_y + 3, good_half_px * 2, track_h - 6)
                perf_rect = pygame.Rect(nx - perf_half_px, track_y + 1, perf_half_px * 2, track_h - 2)
                good_col = (46, 134, 178, 210) if is_current else (30, 74, 104, 155)
                perf_col = (255, 228, 118) if is_current else (196, 162, 78)
                if gl is not None:
                    self._gl_draw_solid_rect(gl, good_rect.x, good_rect.y, good_rect.width, good_rect.height, good_col)
                    self._gl_draw_solid_rect(gl, perf_rect.x, perf_rect.y, perf_rect.width, perf_rect.height, perf_col)
                    gl.draw_line(
                        (float(nx), float(track_y - 7)),
                        (float(nx), float(track_y + track_h + 7)),
                        (255, 255, 242, 255),
                        thickness=3.0,
                    )
                else:
                    pygame.draw.rect(surf, good_col, good_rect, border_radius=5)
                    pygame.draw.rect(surf, perf_col, perf_rect, border_radius=4)
                    pygame.draw.line(surf, (255, 255, 242), (nx, track_y - 7), (nx, track_y + track_h + 7), width=3)

                if is_current and not session.is_complete:
                    dist_to_node = node.target_pos - session.cursor
                    if 0.0 < dist_to_node < 0.32:
                        beat_ratio = dist_to_node / 0.32
                        ring_r = max(12, int(12 + beat_ratio * 56))
                        ring_alpha = int(235 * (1.0 - beat_ratio * 0.55))
                        if gl is not None:
                            self._gl_draw_ring(
                                gl,
                                float(nx),
                                float(track_y + track_h // 2),
                                float(ring_r),
                                (255, 234, 132, ring_alpha),
                            )
                        else:
                            ring_layer = pygame.Surface((ring_r * 2 + 8, ring_r * 2 + 8), pygame.SRCALPHA)
                            pygame.draw.circle(
                                ring_layer,
                                (255, 234, 132, ring_alpha),
                                (ring_r + 4, ring_r + 4),
                                ring_r,
                                width=3,
                            )
                            surf.blit(ring_layer, (nx - ring_r - 4, track_y + track_h // 2 - ring_r - 4))

                draw_diamond_pip(
                    surf,
                    nx,
                    track_y + track_h + 24,
                    radius=10 if is_current else 7,
                    fill=(255, 228, 118) if is_current else (44, 52, 70),
                    border=PALETTE["accent_gold"],
                    active=is_current,
                )

        cx = track_x + int(cur_norm * track_w)
        trail_w = 78
        trail_x = max(track_x, cx - trail_w)
        if cx > trail_x:
            tw = cx - trail_x
            if gl is not None:
                for step in range(4):
                    frac = (step + 1) / 4.0
                    seg_x = trail_x + int(tw * (step / 4.0))
                    seg_w = max(1, int(tw / 4.0) + 1)
                    self._gl_draw_solid_rect(
                        gl,
                        seg_x,
                        track_y + 2,
                        seg_w,
                        track_h - 4,
                        (255, 238, 164, int(110 * frac)),
                    )
            else:
                trail_surf = pygame.Surface((tw, track_h - 4), pygame.SRCALPHA)
                for step in range(4):
                    frac = (step + 1) / 4.0
                    seg_x = int(tw * (step / 4.0))
                    seg_w = max(1, int(tw / 4.0) + 1)
                    pygame.draw.rect(trail_surf, (255, 238, 164, int(110 * frac)), (seg_x, 0, seg_w, track_h - 4))
                surf.blit(trail_surf, (trail_x, track_y + 2))

        if gl is not None:
            gl.draw_line(
                (float(cx), float(track_y - 14)),
                (float(cx), float(track_y + track_h + 14)),
                (255, 220, 110, 255),
                thickness=8.0,
            )
            gl.draw_line(
                (float(cx), float(track_y - 12)),
                (float(cx), float(track_y + track_h + 12)),
                (255, 255, 250, 255),
                thickness=4.0,
            )
        else:
            pygame.draw.line(surf, (255, 220, 110), (cx, track_y - 14), (cx, track_y + track_h + 14), width=8)
            pygame.draw.line(surf, (255, 255, 250), (cx, track_y - 12), (cx, track_y + track_h + 12), width=4)

        draw_diamond_pip(surf, cx, track_y - 16, radius=9, fill=(255, 250, 214), border=PALETTE["accent_gold"], active=True)
        draw_diamond_pip(
            surf,
            cx,
            track_y + track_h + 16,
            radius=7,
            fill=(255, 250, 214),
            border=PALETTE["accent_gold"],
            active=True,
        )

    # ==========================================================================
    # DIRECT PRECISION
    # ==========================================================================
    def _draw_direct_precision(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        controller: ActionPuzzleController,
        session: ActionPuzzleSession,
        sx_off: int,
        sy_off: int,
    ):
        ent_scale = self._get_entrance_scale(session)
        cx = sw // 2 + sx_off
        cy = int(sh * 0.47) + sy_off

        base_r = max(32, int(96 * ent_scale))
        good_outer_r = int(base_r * (1.0 + controller.RING_GOOD_TOLERANCE))
        good_inner_r = int(base_r * (1.0 - controller.RING_GOOD_TOLERANCE))
        spin_deg = (session.elapsed * 95.0) % 360.0
        arc_r = good_outer_r + 18

        if gl is not None:
            fcx, fcy = float(cx), float(cy)
            self._gl_draw_disc(gl, fcx, fcy, float(good_outer_r + 12), (12, 16, 26, 175))
            self._gl_draw_ring(gl, fcx, fcy, float(good_outer_r), (68, 186, 236, 78), thick=True)
            self._gl_draw_ring(gl, fcx, fcy, float(base_r), (255, 224, 112, 245), thick=False)
            self._gl_draw_ring(gl, fcx, fcy, float(good_inner_r), (255, 246, 196, 140), thick=False)

            arcs_tex = gl.surface_to_texture(self._get_tactical_arcs(), cache_key=("puzzle_tactical_arcs",))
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

            if not session.is_complete and session.active_node_idx < len(session.nodes):
                cur_scale = controller.get_current_ring_scale(session)
                shrink_r = max(14, int(base_r * cur_scale))
                err = abs(cur_scale - controller.RING_TARGET_SCALE)
                if err <= controller.RING_PERFECT_TOLERANCE:
                    ring_col = (255, 248, 168, 255)
                    glow_col = (255, 220, 96, 120)
                elif err <= controller.RING_GOOD_TOLERANCE:
                    ring_col = (118, 236, 255, 248)
                    glow_col = (72, 196, 248, 105)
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
            pygame.draw.circle(reticle_layer, (255, 224, 112, 245), (rc, rc), base_r, width=5)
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

            if not session.is_complete and session.active_node_idx < len(session.nodes):
                cur_scale = controller.get_current_ring_scale(session)
                shrink_r = max(14, int(base_r * cur_scale))
                err = abs(cur_scale - controller.RING_TARGET_SCALE)
                if err <= controller.RING_PERFECT_TOLERANCE:
                    ring_col = (255, 248, 168, 255)
                    glow_col = (255, 220, 96, 120)
                    ring_w = 8
                elif err <= controller.RING_GOOD_TOLERANCE:
                    ring_col = (118, 236, 255, 248)
                    glow_col = (72, 196, 248, 105)
                    ring_w = 6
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
        hdr_box = RenderCache.box(hdr_w, hdr_h, (12, 16, 28, 238), border=PALETTE["border_gold"], border_w=2, radius=6)
        self._draw_box_surface(surf, gl, hdr_box, ("puzzle_direct_hdr", hdr_w, hdr_h), hx, hy)

        hdr_txt = f"DIRECT PRECISION  //  {session.ability_name.upper()}"
        hdr_s = RenderCache.text(hdr_txt, size=14, color=PALETTE["accent_gold"], bold=True)
        self._draw_text(
            surf,
            gl,
            hdr_txt,
            cx - hdr_s.get_width() // 2,
            hy + (hdr_h - hdr_s.get_height()) // 2,
            size=14,
            color=PALETTE["accent_gold"],
            bold=True,
        )

        panel_w = 460
        panel_h = 66
        px = cx - panel_w // 2
        py = cy + good_outer_r + 24
        box = RenderCache.box(
            panel_w,
            panel_h,
            (12, 16, 28, 240),
            border=PALETTE["border_gold"],
            border_w=2,
            radius=8,
            top_highlight=True,
        )
        self._draw_box_surface(surf, gl, box, ("puzzle_direct_panel", panel_w, panel_h), px, py)

        prompt_txt = "[ SPACE ]  LOCK & FIRE"
        prompt_s = RenderCache.text(prompt_txt, size=14, color=(255, 250, 226), bold=True)
        self._draw_text(
            surf,
            gl,
            prompt_txt,
            cx - prompt_s.get_width() // 2,
            py + 8,
            size=14,
            color=(255, 250, 226),
            bold=True,
        )

        n = len(session.nodes)
        spacing = 34
        start_px = cx - ((n - 1) * spacing) // 2
        pip_y = py + 44
        for i, node in enumerate(session.nodes):
            nx = start_px + i * spacing
            if node.status == "resolved":
                col = GRADE_COLORS.get(node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                draw_diamond_pip(surf, nx, pip_y, radius=10, fill=col, border=(255, 252, 236), active=True)
            else:
                is_cur = i == session.active_node_idx
                draw_diamond_pip(
                    surf,
                    nx,
                    pip_y,
                    radius=10 if is_cur else 7,
                    fill=(255, 228, 118) if is_cur else (34, 40, 58),
                    border=PALETTE["accent_gold"],
                    active=is_cur,
                )

    # ==========================================================================
    # STABILIZE PRECISION (MOUSE BLOCK + SUMMONED FADING TARGET NODES)
    # ==========================================================================
    def _draw_stabilize_precision(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        controller: ActionPuzzleController,
        session: ActionPuzzleSession,
        sx_off: int,
        sy_off: int,
    ):
        ent_scale = self._get_entrance_scale(session)
        arena_cx = int(controller.STABILIZE_ARENA_CENTER_X * sw) + sx_off
        arena_cy = int(controller.STABILIZE_ARENA_CENTER_Y * sh) + sy_off

        base_w = max(140, int(session.arena_w * sw))
        base_h = max(120, int(session.arena_h * sh))
        arena_w = max(80, int(base_w * ent_scale))
        arena_h = max(80, int(base_h * ent_scale))
        ax = arena_cx - arena_w // 2
        ay = arena_cy - arena_h // 2
        arena_rect = pygame.Rect(ax, ay, arena_w, arena_h)

        is_flashing = session.stabilize_catch_flash > 0.0
        border_col = (255, 242, 152) if is_flashing else (118, 228, 255)
        bg_col = (16, 24, 38, 232) if is_flashing else (10, 15, 26, 225)

        arena_box = RenderCache.box(
            base_w,
            base_h,
            bg_col,
            border=border_col,
            border_w=3 if is_flashing else 2,
            radius=8,
            top_highlight=True,
        )
        self._draw_box_surface(
            surf,
            gl,
            arena_box,
            ("puzzle_stabilize_arena", base_w, base_h, is_flashing),
            ax,
            ay,
            draw_w=arena_w,
            draw_h=arena_h,
        )
        draw_corner_brackets(surf, arena_rect.inflate(10, 10), PALETTE["accent_gold"], length=16, thickness=3)

        # Grid taktis halus di dalam arena terbuka
        grid_cols = max(3, int(round(session.arena_w * 12)))
        grid_rows = max(3, int(round(session.arena_h * 9)))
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

        # Header Banner di atas kotak arena
        hdr_w = max(440, min(sw - 40, max(460, arena_w)))
        hdr_h = 38
        hx = arena_cx - hdr_w // 2
        hy = ay - hdr_h - 14
        hdr_box = RenderCache.box(hdr_w, hdr_h, (12, 16, 28, 240), border=PALETTE["border_gold"], border_w=2, radius=6)
        self._draw_box_surface(surf, gl, hdr_box, ("puzzle_stab_hdr", hdr_w, hdr_h), hx, hy)

        left_txt = f"STABILIZE  //  {session.ability_name.upper()}"
        self._draw_text(
            surf,
            gl,
            left_txt,
            hx + 16,
            hy + (hdr_h - 16) // 2,
            size=14,
            color=PALETTE["accent_gold"],
            bold=True,
        )

        resolved_cnt = sum(1 for n in session.nodes if n.status == "resolved")
        right_txt = f"[ MOUSE ]  CATCH NODES   •   {resolved_cnt} / {session.total_iterations}"
        right_s = RenderCache.text(right_txt, size=14, color=(158, 242, 255), bold=True)
        self._draw_text(
            surf,
            gl,
            right_txt,
            hx + hdr_w - right_s.get_width() - 16,
            hy + (hdr_h - right_s.get_height()) // 2,
            size=14,
            color=(158, 242, 255),
            bold=True,
        )

        # Posisi layar Player Block
        bx = int(session.stabilize_block_nx * sw) + sx_off
        by = int(session.stabilize_block_ny * sh) + sy_off
        block_px = max(28, int(session.stabilize_block_size * sh))
        half_b = block_px // 2

        # Garis pemandu dari Block menuju Target Node aktif tertua (yang paling cepat memudar)
        oldest_pending = None
        for n in session.nodes:
            if n.is_summoned and n.status == "pending":
                oldest_pending = n
                break

        if oldest_pending is not None and not session.is_complete:
            tx = int(oldest_pending.nx * sw) + sx_off
            ty = int(oldest_pending.ny * sh) + sy_off
            if gl is not None:
                gl.draw_line((float(bx), float(by)), (float(tx), float(ty)), (255, 224, 112, 72), thickness=2.0)
            else:
                pygame.draw.line(surf, (120, 108, 64), (bx, by), (tx, ty), width=1)

        # Gambar semua Target Node yang sudah di-summon dan belum selesai
        node_r = max(12, int(controller.STABILIZE_NODE_RADIUS_NORM * sh))
        for node in session.nodes:
            if not node.is_summoned or node.status != "pending":
                continue

            nx = int(node.nx * sw) + sx_off
            ny = int(node.ny * sh) + sy_off
            life_u = max(0.0, min(1.0, node.fade_timer / max(0.001, node.fade_max)))
            is_perf_window = life_u >= controller.STABILIZE_PERFECT_RATIO

            # Warna & opasitas memudar seiring habisnya fade_timer
            fade_alpha = max(35, min(255, int(255 * (life_u ** 0.65))))
            ring_col = (255, 228, 118) if is_perf_window else (255, 112, 124)
            core_col = (118, 236, 255) if is_perf_window else (255, 142, 96)
            timer_r = max(node_r, int(node_r * (1.0 + 1.45 * life_u)))

            if gl is not None:
                self._gl_draw_ring(gl, float(nx), float(ny), float(timer_r), (*ring_col, fade_alpha), thick=is_perf_window)
                self._gl_draw_disc(gl, float(nx), float(ny), float(node_r + 3), (*ring_col, int(fade_alpha * 0.35)))
                self._gl_draw_diamond(gl, float(nx), float(ny), float(node_r), (*core_col, fade_alpha))
                self._gl_draw_diamond(gl, float(nx), float(ny), float(node_r * 0.45), (255, 252, 238, fade_alpha))
            else:
                t_box = (timer_r + 6) * 2
                t_layer = pygame.Surface((t_box, t_box), pygame.SRCALPHA)
                tc = t_box // 2
                pygame.draw.circle(t_layer, (*ring_col, fade_alpha), (tc, tc), timer_r, width=3 if is_perf_window else 2)
                pygame.draw.circle(t_layer, (*core_col, fade_alpha), (tc, tc), node_r)
                pygame.draw.circle(t_layer, (255, 252, 238, fade_alpha), (tc, tc), max(4, node_r // 2))
                surf.blit(t_layer, (nx - tc, ny - tc))

            idx_str = str(node.index + 1)
            idx_s = RenderCache.text(idx_str, size=13, color=(12, 16, 26), bold=True)
            self._draw_text(
                surf,
                gl,
                idx_str,
                nx - idx_s.get_width() // 2,
                ny - idx_s.get_height() // 2,
                size=13,
                color=(12, 16, 26),
                bold=True,
                alpha_mult=fade_alpha / 255.0,
            )

        # Jejak gerak Player Block
        if len(session.pointer_trail) >= 2:
            for idx in range(len(session.pointer_trail) - 1):
                t0 = session.pointer_trail[idx]
                t1 = session.pointer_trail[idx + 1]
                alpha = int(130 * (t1[2] / 0.18))
                if alpha <= 4:
                    continue
                p0 = (int(t0[0] * sw) + sx_off, int(t0[1] * sh) + sy_off)
                p1 = (int(t1[0] * sw) + sx_off, int(t1[1] * sh) + sy_off)
                if gl is not None:
                    gl.draw_line((float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])), (138, 242, 255, alpha), thickness=6.0)
                else:
                    pygame.draw.line(surf, (138, 242, 255), p0, p1, width=4)

        # Player Stabilizer Block (Kotak yang digerakkan dengan mouse)
        block_rect = pygame.Rect(bx - half_b, by - half_b, block_px, block_px)
        blk_fill = (255, 242, 164, 210) if is_flashing else (108, 228, 255, 185)
        blk_rim = (255, 252, 232) if is_flashing else (255, 224, 112)

        if gl is not None:
            self._gl_draw_solid_rect(gl, block_rect.x - 4, block_rect.y - 4, block_px + 8, block_px + 8, (118, 232, 255, 55))
            self._gl_draw_solid_rect(gl, block_rect.x, block_rect.y, block_px, block_px, blk_fill)
            x0, y0, x1, y1 = float(block_rect.x), float(block_rect.y), float(block_rect.right), float(block_rect.bottom)
            gl.draw_line((x0, y0), (x1, y0), (*blk_rim, 255), thickness=3.0)
            gl.draw_line((x0, y1), (x1, y1), (*blk_rim, 255), thickness=3.0)
            gl.draw_line((x0, y0), (x0, y1), (*blk_rim, 255), thickness=3.0)
            gl.draw_line((x1, y0), (x1, y1), (*blk_rim, 255), thickness=3.0)
            self._gl_draw_diamond(gl, float(bx), float(by), float(block_px * 0.24), (255, 255, 248, 245))
        else:
            blk_surf = pygame.Surface((block_px, block_px), pygame.SRCALPHA)
            pygame.draw.rect(blk_surf, blk_fill, (0, 0, block_px, block_px), border_radius=6)
            pygame.draw.rect(blk_surf, blk_rim, (0, 0, block_px, block_px), width=3, border_radius=6)
            surf.blit(blk_surf, block_rect.topleft)
            draw_diamond_pip(surf, bx, by, radius=max(5, block_px // 5), fill=(255, 255, 248), border=blk_rim, active=True)

        # Pip Iterations di bawah kotak arena
        n = len(session.nodes)
        spacing = 30
        start_px = arena_cx - ((n - 1) * spacing) // 2
        pip_y = ay + arena_h + 24
        for i, node in enumerate(session.nodes):
            px_i = start_px + i * spacing
            if node.status == "resolved":
                col = GRADE_COLORS.get(node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                draw_diamond_pip(surf, px_i, pip_y, radius=9, fill=col, border=(255, 252, 236), active=True)
            else:
                is_active_node = node.is_summoned
                draw_diamond_pip(
                    surf,
                    px_i,
                    pip_y,
                    radius=9 if is_active_node else 6,
                    fill=(255, 228, 118) if is_active_node else (34, 40, 58),
                    border=PALETTE["accent_gold"],
                    active=is_active_node,
                )

    # ==========================================================================
    # CUT PRECISION (OSU! SLIDER DENGAN PEN / KURSOR)
    # ==========================================================================
    def _draw_cut_precision(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        controller: ActionPuzzleController,
        session: ActionPuzzleSession,
        sx_off: int,
        sy_off: int,
    ):
        pts = session.slider_points
        if not pts:
            return

        screen_pts = [(int(p[0] * sw) + sx_off, int(p[1] * sh) + sy_off) for p in pts]
        head_x, head_y = screen_pts[0]
        tail_x, tail_y = screen_pts[-1]
        circle_r = max(24, int(sh * 0.046))
        track_outer_r = circle_r + 5
        track_inner_r = max(16, circle_r - 3)

        hdr_w = 500
        hdr_h = 40
        hx = sw // 2 - hdr_w // 2 + sx_off
        hy = int(sh * 0.24) + sy_off
        hdr_box = RenderCache.box(hdr_w, hdr_h, (12, 16, 28, 238), border=PALETTE["border_gold"], border_w=2, radius=6)
        self._draw_box_surface(surf, gl, hdr_box, ("puzzle_cut_hdr", hdr_w, hdr_h), hx, hy)

        hdr_txt = f"CUT PRECISION  //  {session.ability_name.upper()}  [ HOLD PEN / LMB ]"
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
                for i in range(len(screen_pts)):
                    px_i, py_i = screen_pts[i]
                    self._gl_draw_disc(gl, float(px_i), float(py_i), float(track_outer_r), (56, 178, 255, 225))
                for i in range(len(screen_pts)):
                    px_i, py_i = screen_pts[i]
                    self._gl_draw_disc(gl, float(px_i), float(py_i), float(track_inner_r), (146, 28, 42, 240))
                for i in range(len(screen_pts) - 1):
                    p0 = screen_pts[i]
                    p1 = screen_pts[i + 1]
                    gl.draw_line((float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])), (255, 214, 138, 120), thickness=2.0)
            else:
                for px_i, py_i in screen_pts:
                    pygame.draw.circle(surf, (56, 178, 255), (px_i, py_i), track_outer_r)
                for px_i, py_i in screen_pts:
                    pygame.draw.circle(surf, (146, 28, 42), (px_i, py_i), track_inner_r)
                if len(screen_pts) >= 2:
                    pygame.draw.lines(surf, (255, 214, 138), False, screen_pts, width=2)

        if len(session.nodes) >= 2:
            end_node = session.nodes[-1]
            end_col = (
                GRADE_COLORS.get(end_node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                if end_node.status == "resolved"
                else (216, 36, 48)
            )
            if gl is not None:
                self._gl_draw_disc(gl, float(tail_x), float(tail_y), float(circle_r + 3), (245, 248, 255, 250))
                self._gl_draw_disc(gl, float(tail_x), float(tail_y), float(circle_r - 4), (*end_col, 255))
            else:
                pygame.draw.circle(surf, (245, 248, 255), (tail_x, tail_y), circle_r + 3)
                pygame.draw.circle(surf, end_col, (tail_x, tail_y), circle_r - 4)

        for i in range(1, max(1, len(session.nodes) - 1)):
            node = session.nodes[i]
            tx = int(node.nx * sw) + sx_off
            ty = int(node.ny * sh) + sy_off
            if node.status == "resolved":
                t_col = GRADE_COLORS.get(node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                if gl is not None:
                    self._gl_draw_disc(gl, float(tx), float(ty), 9.0, (*t_col, 255))
                else:
                    pygame.draw.circle(surf, t_col, (tx, ty), 9)
            else:
                if gl is not None:
                    self._gl_draw_ring(gl, float(tx), float(ty), 8.0, (255, 255, 255, 235), thick=False)
                else:
                    pygame.draw.circle(surf, (255, 255, 255), (tx, ty), 8, width=3)

        head_node = session.nodes[0]
        head_col = (
            GRADE_COLORS.get(head_node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
            if head_node.status == "resolved"
            else (224, 34, 46)
        )
        if gl is not None:
            self._gl_draw_disc(gl, float(head_x), float(head_y), float(circle_r + 4), (250, 252, 255, 255))
            self._gl_draw_disc(gl, float(head_x), float(head_y), float(circle_r - 4), (*head_col, 255))
        else:
            pygame.draw.circle(surf, (250, 252, 255), (head_x, head_y), circle_r + 4)
            pygame.draw.circle(surf, head_col, (head_x, head_y), circle_r - 4)

        num_s = RenderCache.text("1", size=24, color=(255, 255, 255), bold=True)
        self._draw_text(
            surf,
            gl,
            "1",
            head_x - num_s.get_width() // 2,
            head_y - num_s.get_height() // 2,
            size=24,
            color=(255, 255, 255),
            bold=True,
        )

        if not session.slider_head_started and not session.is_complete:
            app_u = max(0.0, min(1.3, session.slider_head_approach))
            scale = max(0.85, 2.55 - 1.55 * app_u)
            app_r = circle_r * scale
            app_col = (255, 234, 128, 245) if abs(app_u - 1.0) <= 0.16 else (255, 68, 78, 235)
            if gl is not None:
                self._gl_draw_ring(gl, float(head_x), float(head_y), float(app_r), app_col, thick=False)
            else:
                pygame.draw.circle(surf, app_col[:3], (head_x, head_y), int(app_r), width=4)

        if session.slider_head_started and not session.is_complete:
            bx_n, by_n = controller.sample_slider_point(session, session.slider_progress)
            bx = int(bx_n * sw) + sx_off
            by = int(by_n * sh) + sy_off
            follow_px = max(circle_r + 12, int(session.slider_follow_radius * sh))
            locked = session.slider_tracking_active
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

        if len(session.pointer_trail) >= 2:
            for idx in range(len(session.pointer_trail) - 1):
                t0 = session.pointer_trail[idx]
                t1 = session.pointer_trail[idx + 1]
                alpha = int(190 * (t1[2] / 0.22))
                if alpha <= 5:
                    continue
                p0 = (int(t0[0] * sw) + sx_off, int(t0[1] * sh) + sy_off)
                p1 = (int(t1[0] * sw) + sx_off, int(t1[1] * sh) + sy_off)
                trail_col = (255, 236, 142, alpha) if session.is_holding_input else (128, 224, 255, alpha // 2)
                if gl is not None:
                    gl.draw_line((float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])), trail_col, thickness=5.0 if session.is_holding_input else 2.5)
                else:
                    pygame.draw.line(surf, trail_col[:3], p0, p1, width=4 if session.is_holding_input else 2)

        cur_x = int(session.pointer_nx * sw) + sx_off
        cur_y = int(session.pointer_ny * sh) + sy_off
        nib_col = (255, 236, 132) if session.is_holding_input else (240, 246, 255)
        if gl is not None:
            self._gl_draw_ring(gl, float(cur_x), float(cur_y), 14.0 if session.is_holding_input else 11.0, (*nib_col, 240), thick=False)
            self._gl_draw_diamond(gl, float(cur_x), float(cur_y), 6.0, (*nib_col, 255))
        else:
            pygame.draw.circle(surf, nib_col, (cur_x, cur_y), 13 if session.is_holding_input else 10, width=2)
            draw_diamond_pip(surf, cur_x, cur_y, radius=6, fill=nib_col, border=(20, 24, 36), active=True)

        n = len(session.nodes)
        spacing = 32
        start_px = (sw // 2 + sx_off) - ((n - 1) * spacing) // 2
        pip_y = int(sh * 0.72) + sy_off
        for i, node in enumerate(session.nodes):
            nx = start_px + i * spacing
            if node.status == "resolved":
                col = GRADE_COLORS.get(node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                draw_diamond_pip(surf, nx, pip_y, radius=10, fill=col, border=(255, 252, 236), active=True)
            else:
                is_cur = i == session.active_node_idx
                draw_diamond_pip(
                    surf,
                    nx,
                    pip_y,
                    radius=10 if is_cur else 7,
                    fill=(255, 228, 118) if is_cur else (34, 40, 58),
                    border=PALETTE["accent_gold"],
                    active=is_cur,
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
        session: ActionPuzzleSession,
        sx_off: int,
        sy_off: int,
    ):
        for swave in session.shockwaves:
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
        if gl is not None and session.slashes:
            slash_tex = gl.surface_to_texture(self._get_slash_diamond(), cache_key=("puzzle_slash_diamond",))

        for sl in session.slashes:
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

        for p in session.particles:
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
                p_surf = pygame.Surface((p_box, p_box), pygame.SRCALPHA)
                pc = p_box // 2
                if p.shape == "diamond":
                    pts = [(pc, pc - sz), (pc + sz, pc), (pc, pc + sz), (pc - sz, pc)]
                    pygame.draw.polygon(p_surf, (*p.color, alpha), pts)
                else:
                    pygame.draw.circle(p_surf, (*p.color, alpha), (pc, pc), sz)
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
        session: ActionPuzzleSession,
        sx_off: int,
        sy_off: int,
    ):
        cx = sw // 2 + sx_off
        cy = int(sh * 0.30) + sy_off

        if session.last_callout_timer > 0.0 and session.last_callout_text:
            u = max(0.0, min(1.0, 1.0 - (session.last_callout_timer / max(0.01, session.last_callout_max))))
            col = GRADE_COLORS.get(session.last_callout_grade, PALETTE["accent_gold"])
            pop_y = int(u * 34.0)
            alpha_mult = max(0.0, min(1.0, 1.0 - max(0.0, (u - 0.55) / 0.45)))
            font_sz = 38 if session.last_callout_grade == PuzzleHitGrade.PERFECT else 32

            txt_s = RenderCache.text(session.last_callout_text, size=font_sz, color=col, bold=True)
            tx = cx - txt_s.get_width() // 2
            ty = cy - pop_y
            self._draw_text(
                surf,
                gl,
                session.last_callout_text,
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
                session.last_callout_text,
                tx,
                ty,
                size=font_sz,
                color=col,
                bold=True,
                alpha_mult=alpha_mult,
            )

        if session.is_complete and session.outcome:
            all_perfect = session.perfect_count == session.total_nodes and session.total_nodes > 0
            if all_perfect:
                verdict_key = "ALL_PERFECT"
                verdict_txt = f"ALL PERFECT!  ({session.perfect_count}/{session.total_nodes})"
                v_col = (255, 236, 132)
                bg_col = (34, 52, 26, 246)
            elif session.outcome == PuzzleOutcome.SUCCESS:
                verdict_key = "SUCCESS"
                verdict_txt = f"ACTION SUCCESS!  ({session.perfect_count + session.good_count}/{session.total_nodes})"
                v_col = (255, 224, 118)
                bg_col = (24, 48, 36, 246)
            elif session.outcome == PuzzleOutcome.PARTIAL:
                verdict_key = "PARTIAL"
                verdict_txt = f"PARTIAL SUCCESS  ({session.perfect_count + session.good_count}/{session.total_nodes})"
                v_col = (118, 226, 255)
                bg_col = (20, 36, 54, 246)
            else:
                verdict_key = "FAILED"
                verdict_txt = "ACTION FAILED!"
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
                ("puzzle_verdict_badge", verdict_key, bw, bh),
                bx,
                by,
            )
            draw_corner_brackets(surf, badge_rect.inflate(8, 8), v_col, length=12, thickness=2)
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