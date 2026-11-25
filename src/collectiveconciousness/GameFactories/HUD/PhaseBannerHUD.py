from __future__ import annotations

import pygame
from typing import Tuple

from ...Factories.UIFactory import RenderCache, draw_corner_brackets, draw_diamond_pip


class PhaseBannerHUD:
    """Overlay pengumuman pergantian fase (PLAYER / EXECUTION / ENEMY PHASE) yang non-blocking."""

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
            eyebrow_txt = f"TURN {turn_number:02d}  //  ENEMY TURN"
            main_txt = "ENEMY PHASE"
            sub_txt = "HOSTILE FORCES TAKING ACTION"
            bg_tint = (38, 12, 18)
            ribbon_tint = (22, 8, 13)
            primary_col = (255, 92, 106)
            secondary_col = (242, 178, 168)
            glow_col = (210, 42, 56)
        elif "EXECUTION" in phase_up:
            eyebrow_txt = f"TURN {turn_number:02d}  //  COMBAT RESOLUTION"
            main_txt = "EXECUTION PHASE"
            sub_txt = "RESOLVING QUEUED ORDERS"
            bg_tint = (34, 22, 14)
            ribbon_tint = (20, 14, 10)
            primary_col = (255, 202, 92)
            secondary_col = (246, 224, 172)
            glow_col = (224, 142, 44)
        else:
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

        eyebrow_s = RenderCache.text(
            eyebrow_txt,
            size=12,
            color=secondary_col,
            bold=True,
            max_width=frame_w - 84,
        )
        eyebrow_s.set_alpha(txt_alpha)
        ex = sw // 2 - eyebrow_s.get_width() // 2
        ey = fy + 13
        surf.blit(eyebrow_s, (ex, ey))

        pip_y = ey + eyebrow_s.get_height() // 2
        pip_layer = pygame.Surface((frame_w, 24), pygame.SRCALPHA)
        left_pip_x = max(24, (frame_w - eyebrow_s.get_width()) // 2 - 22)
        right_pip_x = min(frame_w - 24, (frame_w + eyebrow_s.get_width()) // 2 + 22)
        draw_diamond_pip(
            pip_layer,
            left_pip_x,
            12,
            radius=6,
            fill=(*primary_col, txt_alpha),
            border=(255, 250, 232, txt_alpha),
            active=True,
        )
        draw_diamond_pip(
            pip_layer,
            right_pip_x,
            12,
            radius=6,
            fill=(*primary_col, txt_alpha),
            border=(255, 250, 232, txt_alpha),
            active=True,
        )
        surf.blit(pip_layer, (fx, pip_y - 12))

        main_s = RenderCache.text(
            main_txt,
            size=34,
            color=primary_col,
            bold=True,
            max_width=frame_w - 40,
        )
        glow_s = RenderCache.text(
            main_txt,
            size=34,
            color=glow_col,
            bold=True,
            max_width=frame_w - 40,
        )
        shadow_s = RenderCache.text(
            main_txt,
            size=34,
            color=(10, 10, 16),
            bold=True,
            max_width=frame_w - 40,
        )
        main_s.set_alpha(txt_alpha)
        glow_s.set_alpha(int(txt_alpha * 0.45))
        shadow_s.set_alpha(txt_alpha)

        mx = sw // 2 - main_s.get_width() // 2
        my = fy + 34
        surf.blit(shadow_s, (mx + 2, my + 2))
        surf.blit(glow_s, (mx - 1, my - 1))
        surf.blit(main_s, (mx, my))

        sub_s = RenderCache.text(
            sub_txt,
            size=11,
            color=(236, 234, 228),
            bold=True,
            max_width=frame_w - 44,
        )
        sub_s.set_alpha(txt_alpha)
        surf.blit(sub_s, (sw // 2 - sub_s.get_width() // 2, fy + 83))