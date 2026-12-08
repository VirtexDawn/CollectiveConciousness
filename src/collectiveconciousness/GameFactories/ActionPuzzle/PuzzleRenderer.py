from __future__ import annotations

import math
import pygame
from typing import Any, Dict, Optional, Tuple

from ...Factories.UIFactory import (
    PALETTE,
    RenderCache,
    draw_corner_brackets,
    draw_diamond_pip,
    gl_draw_corner_brackets,
    get_gl_renderer,
)
from .PuzzleEngine import ActionPuzzleController
from .Puzzle import (
    CutPrecisionRenderer,
    DirectPrecisionRenderer,
    LinePrecisionRenderer,
    StabilizePrecisionRenderer,
)
from ...MathUtils import Saturate

from .PuzzleModels import (
    ActionPuzzleSession,
    GRADE_COLORS,
    PuzzleHitGrade,
    PuzzleOutcome,
)


class PuzzleRenderer(
    StabilizePrecisionRenderer,
    CutPrecisionRenderer,
    DirectPrecisionRenderer,
    LinePrecisionRenderer,
):
    """Renderer UI Action Puzzle Center-Stage bergaya sinematik dengan shockwave, slash, & partikel."""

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

    @staticmethod
    def _draw_puzzle_corner_brackets(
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
    def _draw_puzzle_diamond_pip(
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
            ent_u = Saturate(1.0 - (session.entrance_timer / 0.26))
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
            ratio = Saturate(session.screen_flash_timer / session.screen_flash_max)
            flash_scale = 0.60 if session.puzzle_type == "StabilizePrecision" else 1.0
            flash_alpha = int(115 * flash_scale * (ratio ** 1.4))
            if flash_alpha > 4:
                if gl is not None:
                    self._gl_draw_solid_rect(gl, 0, 0, sw, sh, (*session.screen_flash_color, flash_alpha))
                else:
                    flash_key = (sw, sh)
                    flash_surf = self._flash_cache.get(flash_key)
                    if flash_surf is None:
                        flash_surf = pygame.Surface(flash_key, pygame.SRCALPHA)
                        if len(self._flash_cache) >= 6:
                            self._flash_cache.clear()
                        self._flash_cache[flash_key] = flash_surf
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

    # ==========================================================================
    # DIRECT PRECISION
    # ==========================================================================

    # ==========================================================================
    # STABILIZE PRECISION (MOUSE BLOCK + SUMMONED FADING TARGET NODES)
    # ==========================================================================

    # ==========================================================================
    # CUT PRECISION (OSU! SLIDER DENGAN PEN / KURSOR)
    # ==========================================================================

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
            self._draw_puzzle_corner_brackets(
                surf, gl, badge_rect.inflate(8, 8), v_col, length=12, thickness=2
            )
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