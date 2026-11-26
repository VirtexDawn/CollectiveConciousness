from __future__ import annotations

import pygame
from typing import Any, Optional, Tuple

from ...Factories.UIFactory import (
    RenderCache,
    draw_corner_brackets,
    draw_diamond_pip,
    get_gl_renderer,
)


class PhaseBannerHUD:
    """Overlay pengumuman pergantian fase (PLAYER / EXECUTION / ENEMY PHASE) yang non-blocking."""

    def __init__(self):
        self._white_px_surf: Optional[pygame.Surface] = None
        self._white_diamond_surf: Optional[pygame.Surface] = None

    # ==========================================================================
    # MODERNGL GPU-DIRECT HELPERS
    # ==========================================================================
    def _get_white_px(self) -> pygame.Surface:
        if self._white_px_surf is None:
            s = pygame.Surface((2, 2), pygame.SRCALPHA)
            s.fill((255, 255, 255, 255))
            self._white_px_surf = s
        return self._white_px_surf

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

    @staticmethod
    def _gl_draw_corner_brackets(
        gl: Any,
        rect: pygame.Rect,
        color: Tuple[int, ...],
        length: int = 14,
        thickness: float = 2.0,
    ):
        x0, y0 = float(rect.x), float(rect.y)
        x1, y1 = float(rect.right), float(rect.bottom)
        ln = float(min(length, rect.width // 2, rect.height // 2))
        rgba = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)

        # Top-Left
        gl.draw_line((x0, y0 + ln), (x0, y0), rgba, thickness=thickness)
        gl.draw_line((x0, y0), (x0 + ln, y0), rgba, thickness=thickness)
        # Top-Right
        gl.draw_line((x1 - ln, y0), (x1, y0), rgba, thickness=thickness)
        gl.draw_line((x1, y0), (x1, y0 + ln), rgba, thickness=thickness)
        # Bottom-Left
        gl.draw_line((x0, y1 - ln), (x0, y1), rgba, thickness=thickness)
        gl.draw_line((x0, y1), (x0 + ln, y1), rgba, thickness=thickness)
        # Bottom-Right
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
    # RENDER OVERLAY
    # ==========================================================================
    def draw_phase_announcement_overlay(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        phase_label: str,
        turn_number: int,
        elapsed: float,
        duration: float = 1.55,
    ):
        if elapsed >= duration:
            return

        sw, sh = bounds
        gl = get_gl_renderer()
        u = max(0.0, min(1.0, elapsed / max(0.01, duration)))

        if u < 0.16:
            in_t = u / 0.16
            ease = 1.0 - ((1.0 - in_t) ** 3)
            alpha_mult = ease
            expand_x = 0.25 + 0.75 * ease
            slide_y = int((1.0 - ease) * -18.0)
        elif u < 0.76:
            alpha_mult = 1.0
            expand_x = 1.0
            slide_y = 0
        else:
            out_t = (u - 0.76) / 0.24
            ease_out = 1.0 - (out_t ** 1.8)
            alpha_mult = ease_out
            expand_x = 1.0 + 0.06 * out_t
            slide_y = int(out_t * -12.0)

        if alpha_mult <= 0.02:
            return

        phase_up = (phase_label or "PLAYER PHASE").strip().upper()
        if "ENEMY" in phase_up:
            theme_key = "ENEMY"
            eyebrow_txt = f"TURN {turn_number:02d}  //  ENEMY TURN"
            main_txt = "ENEMY PHASE"
            sub_txt = "HOSTILE FORCES TAKING ACTION"
            bg_tint = (38, 12, 18)
            ribbon_tint = (22, 8, 13)
            primary_col = (255, 92, 106)
            secondary_col = (242, 178, 168)
            glow_col = (210, 42, 56)
        elif "EXECUTION" in phase_up:
            theme_key = "EXECUTION"
            eyebrow_txt = f"TURN {turn_number:02d}  //  COMBAT RESOLUTION"
            main_txt = "EXECUTION PHASE"
            sub_txt = "RESOLVING QUEUED ORDERS"
            bg_tint = (34, 22, 14)
            ribbon_tint = (20, 14, 10)
            primary_col = (255, 202, 92)
            secondary_col = (246, 224, 172)
            glow_col = (224, 142, 44)
        else:
            theme_key = "PLAYER"
            eyebrow_txt = f"TURN {turn_number:02d}  //  YOUR TURN"
            main_txt = "PLAYER PHASE"
            sub_txt = "COMMAND YOUR SQUAD  •  SELECT CARDS & TARGETS"
            bg_tint = (16, 26, 46)
            ribbon_tint = (10, 16, 30)
            primary_col = (255, 226, 122)
            secondary_col = (168, 218, 255)
            glow_col = (64, 148, 242)

        cy = int(sh * 0.34) + slide_y
        banner_h = 112
        fy = cy - banner_h // 2

        ribbon_h = max(4, int(banner_h * min(1.0, alpha_mult * 1.15)))
        ribbon_y = cy - ribbon_h // 2

        if gl is not None:
            self._gl_draw_solid_rect(gl, 0, ribbon_y, sw, ribbon_h, (*ribbon_tint, int(172 * alpha_mult)))
            p_line = (*primary_col, int(190 * alpha_mult))
            g_line = (*glow_col, int(115 * alpha_mult))
            gl.draw_line((0.0, float(ribbon_y + 1)), (float(sw), float(ribbon_y + 1)), p_line, thickness=2.0)
            gl.draw_line((0.0, float(ribbon_y + 4)), (float(sw), float(ribbon_y + 4)), g_line, thickness=1.0)
            bot_y = ribbon_y + ribbon_h - 5
            gl.draw_line((0.0, float(bot_y + 1)), (float(sw), float(bot_y + 1)), p_line, thickness=2.0)
            gl.draw_line((0.0, float(bot_y + 4)), (float(sw), float(bot_y + 4)), g_line, thickness=1.0)
        else:
            ribbon_surf = RenderCache.box(sw, ribbon_h, (*ribbon_tint, int(172 * alpha_mult)), radius=0)
            surf.blit(ribbon_surf, (0, ribbon_y))

            line_layer = pygame.Surface((sw, 6), pygame.SRCALPHA)
            pygame.draw.line(line_layer, (*primary_col, int(190 * alpha_mult)), (0, 1), (sw, 1), width=2)
            pygame.draw.line(line_layer, (*glow_col, int(115 * alpha_mult)), (0, 4), (sw, 4), width=1)
            surf.blit(line_layer, (0, ribbon_y))
            surf.blit(line_layer, (0, ribbon_y + ribbon_h - 5))

        base_frame_w = min(680, int(sw * 0.64))
        frame_w = max(120, int(base_frame_w * expand_x))
        fx = (sw - frame_w) // 2
        frame_rect = pygame.Rect(fx, fy, frame_w, banner_h)

        if gl is not None:
            base_panel_box = RenderCache.box(
                base_frame_w,
                banner_h,
                (*bg_tint, 226),
                border=(*primary_col, 235),
                border_w=2,
                radius=4,
                top_highlight=True,
            )
            panel_tex = gl.surface_to_texture(
                base_panel_box,
                cache_key=("phase_banner_panel", theme_key, base_frame_w, banner_h),
            )
            gl.draw_texture(
                panel_tex,
                float(fx),
                float(fy),
                float(frame_w),
                float(banner_h),
                alpha_mult=alpha_mult,
            )
            self._gl_draw_corner_brackets(
                gl,
                frame_rect,
                (*primary_col, int(245 * alpha_mult)),
                length=14,
                thickness=2.0,
            )
        else:
            panel_box = RenderCache.box(
                frame_w,
                banner_h,
                (*bg_tint, int(226 * alpha_mult)),
                border=(*primary_col, int(235 * alpha_mult)),
                border_w=2,
                radius=4,
                top_highlight=True,
            )
            surf.blit(panel_box, frame_rect.topleft)

            bracket_layer = pygame.Surface((frame_w + 16, banner_h + 16), pygame.SRCALPHA)
            draw_corner_brackets(
                bracket_layer,
                pygame.Rect(8, 8, frame_w, banner_h),
                (*primary_col, int(245 * alpha_mult)),
                length=14,
                thickness=2,
            )
            surf.blit(bracket_layer, (fx - 8, fy - 8))

        if expand_x < 0.55:
            return

        txt_alpha = int(255 * min(1.0, (expand_x - 0.55) / 0.45) * alpha_mult)
        if txt_alpha <= 8:
            return
        txt_alpha_mult = txt_alpha / 255.0

        eyebrow_max_w = max(80, base_frame_w - 84)
        eyebrow_s = RenderCache.text(
            eyebrow_txt,
            size=12,
            color=secondary_col,
            bold=True,
            max_width=eyebrow_max_w,
        )
        ex = sw // 2 - eyebrow_s.get_width() // 2
        ey = fy + 13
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
                gl,
                float(left_pip_x),
                float(pip_y),
                radius=6.0,
                fill=primary_col,
                border=(255, 250, 232),
                alpha_mult=txt_alpha_mult,
            )
            self._gl_draw_diamond_pip(
                gl,
                float(right_pip_x),
                float(pip_y),
                radius=6.0,
                fill=primary_col,
                border=(255, 250, 232),
                alpha_mult=txt_alpha_mult,
            )
        else:
            pip_layer = pygame.Surface((frame_w, 24), pygame.SRCALPHA)
            draw_diamond_pip(
                pip_layer,
                left_pip_x - fx,
                12,
                radius=6,
                fill=(*primary_col, txt_alpha),
                border=(255, 250, 232, txt_alpha),
                active=True,
            )
            draw_diamond_pip(
                pip_layer,
                right_pip_x - fx,
                12,
                radius=6,
                fill=(*primary_col, txt_alpha),
                border=(255, 250, 232, txt_alpha),
                active=True,
            )
            surf.blit(pip_layer, (fx, pip_y - 12))

        main_max_w = max(100, base_frame_w - 40)
        main_s = RenderCache.text(
            main_txt,
            size=34,
            color=primary_col,
            bold=True,
            max_width=main_max_w,
        )
        mx = sw // 2 - main_s.get_width() // 2
        my = fy + 34
        self._draw_text(
            surf,
            gl,
            main_txt,
            mx + 2,
            my + 2,
            size=34,
            color=(10, 10, 16),
            bold=True,
            max_width=main_max_w,
            alpha_mult=txt_alpha_mult,
        )
        self._draw_text(
            surf,
            gl,
            main_txt,
            mx - 1,
            my - 1,
            size=34,
            color=glow_col,
            bold=True,
            max_width=main_max_w,
            alpha_mult=txt_alpha_mult * 0.45,
        )
        self._draw_text(
            surf,
            gl,
            main_txt,
            mx,
            my,
            size=34,
            color=primary_col,
            bold=True,
            max_width=main_max_w,
            alpha_mult=txt_alpha_mult,
        )

        sub_max_w = max(100, base_frame_w - 44)
        sub_s = RenderCache.text(
            sub_txt,
            size=11,
            color=(236, 234, 228),
            bold=True,
            max_width=sub_max_w,
        )
        self._draw_text(
            surf,
            gl,
            sub_txt,
            sw // 2 - sub_s.get_width() // 2,
            fy + 83,
            size=11,
            color=(236, 234, 228),
            bold=True,
            max_width=sub_max_w,
            alpha_mult=txt_alpha_mult,
        )