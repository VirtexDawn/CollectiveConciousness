from __future__ import annotations

import math
import pygame
from typing import Any, Dict, Optional, Tuple

from ...Factories.UIFactory import (
    PALETTE,
    RenderCache,
    draw_button,
    draw_corner_brackets,
    draw_diamond_pip,
    draw_keycap,
    get_gl_renderer,
)
from ...WorldFactories.WorldConstruct import WorldConstruct
from ..GameMechanic import TurnEconomy


class CombatChromeHUD:
    """Elemen bingkai utama HUD: Top Bar, tombol Arcane End Turn/Execute, kontrol keycap bawah & Pause Modal."""

    def __init__(self, mechanic: TurnEconomy):
        self.mechanic = mechanic
        self.end_turn_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.pause_btn_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.resume_btn_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.abort_btn_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._end_turn_cache: Dict[Tuple[int, int, bool, int, str, str], pygame.Surface] = {}

    @staticmethod
    def _draw_box_surface(
        surf: pygame.Surface,
        gl: Any,
        box_surf: pygame.Surface,
        cache_key: Tuple[Any, ...],
        x: int,
        y: int,
        alpha_mult: float = 1.0,
    ):
        if gl is not None:
            tex = gl.surface_to_texture(box_surf, cache_key=cache_key)
            gl.draw_texture(
                tex,
                float(x),
                float(y),
                float(box_surf.get_width()),
                float(box_surf.get_height()),
                alpha_mult=alpha_mult,
            )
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
                cache_key=("chrome_txt", text, size, tuple(color[:3]), bold, max_width),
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
            surf.blit(txt_s, (x, y))
        return txt_s

    def _get_cached_end_turn_surface(
        self,
        w: int,
        h: int,
        is_hov: bool,
        pulse_step: int,
        main_label: str,
        sub_label: str,
    ) -> pygame.Surface:
        key = (w, h, is_hov, pulse_step, main_label, sub_label)
        cached = self._end_turn_cache.get(key)
        if cached is not None:
            return cached

        if len(self._end_turn_cache) > 48:
            self._end_turn_cache.clear()

        pad = 9
        composed = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        cut = 12
        pts = [
            (cut, 0),
            (w - cut, 0),
            (w, cut),
            (w, h - cut),
            (w - cut, h),
            (cut, h),
            (0, h - cut),
            (0, cut),
        ]

        if is_hov:
            g_pts = [(px + pad, py + pad) for px, py in pts]
            pygame.draw.polygon(composed, (255, 206, 102, 58), g_pts)

        btn_surf = pygame.Surface((w, h), pygame.SRCALPHA)
        is_exec_ready = main_label.startswith("EXECUTE")
        if is_exec_ready:
            bg_fill = (38, 128, 92, 245) if is_hov else (26, 96, 70, 238)
        else:
            bg_fill = (164, 42, 48, 245) if is_hov else (126, 32, 38, 238)
        pygame.draw.polygon(btn_surf, bg_fill, pts)

        split_x = w - 68
        right_pts = [
            (split_x, 2),
            (w - cut, 2),
            (w - 2, cut),
            (w - 2, h - cut),
            (w - cut, h - 2),
            (split_x, h - 2),
        ]
        pygame.draw.polygon(btn_surf, (20, 22, 34, 245), right_pts)

        border_col = (255, 232, 146) if is_hov else PALETTE["border_gold"]
        pygame.draw.polygon(btn_surf, border_col, pts, width=2)

        inner_pts = [
            (cut + 3, 4),
            (w - cut - 3, 4),
            (w - 4, cut + 3),
            (w - 4, h - cut - 3),
            (w - cut - 3, h - 4),
            (cut + 3, h - 4),
            (4, h - cut - 3),
            (4, cut + 3),
        ]
        pygame.draw.polygon(btn_surf, (192, 152, 72, 140), inner_pts, width=1)
        pygame.draw.line(btn_surf, border_col, (split_x, 4), (split_x, h - 4), width=1)

        pulse = pulse_step / 8.0
        pip_r = int(8 + pulse * 1.5)
        draw_diamond_pip(
            btn_surf,
            24,
            h // 2,
            radius=pip_r,
            fill=(255, 224, 128) if is_hov else PALETTE["accent_gold"],
            border=(255, 248, 220),
            active=True,
        )

        title_s = RenderCache.text(main_label, size=13, color=(255, 246, 222), bold=True)
        sub_s = RenderCache.text(sub_label, size=8, color=(255, 208, 138), bold=True)
        btn_surf.blit(title_s, (42, 10))
        btn_surf.blit(sub_s, (43, 27))

        key_s = RenderCache.text("R", size=12, color=PALETTE["accent_gold"], bold=True)
        btn_surf.blit(key_s, (split_x + (68 - key_s.get_width()) // 2, (h - key_s.get_height()) // 2))

        composed.blit(btn_surf, (pad, pad))
        self._end_turn_cache[key] = composed
        return composed

    def draw_arcane_end_turn_button(
        self,
        surf: pygame.Surface,
        rect: pygame.Rect,
        mouse: Tuple[int, int],
    ):
        is_hov = rect.collidepoint(mouse)
        t = pygame.time.get_ticks() / 1000.0
        pulse = 0.5 + 0.5 * math.sin(t * 3.4)
        pulse_step = int(round(pulse * 8.0))

        phase = self.mechanic.state.phase_label
        queued = len(self.mechanic.state.confirmed_actions)
        if phase == "EXECUTION PHASE":
            main_lbl = "SKIP EXEC"
            sub_lbl = "RUNNING QUEUE"
        elif phase == "PLAYER PHASE" and queued > 0:
            main_lbl = "EXECUTE"
            sub_lbl = f"{queued} ACTION{'S' if queued > 1 else ''} READY"
        else:
            main_lbl = "END TURN"
            sub_lbl = "PASS PHASE"

        cached = self._get_cached_end_turn_surface(rect.width, rect.height, is_hov, pulse_step, main_lbl, sub_lbl)
        gl = get_gl_renderer()
        self._draw_box_surface(
            surf,
            gl,
            cached,
            cache_key=("arcane_end_turn", rect.width, rect.height, is_hov, pulse_step, main_lbl, sub_lbl),
            x=rect.x - 9,
            y=rect.y - 9,
        )

    def draw_top_bar(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
        turn_number: int,
        phase_label: str,
        gl_active: bool,
        fps: int,
    ):
        sw, _ = bounds
        mouse = pygame.mouse.get_pos()
        gl = get_gl_renderer()
        bar_h = 46

        bar_box = RenderCache.box(sw, bar_h, PALETTE["glass_dark"], radius=0)
        self._draw_box_surface(surf, gl, bar_box, ("chrome_topbar_bg", sw, bar_h), 0, 0)

        if gl is not None:
            bd_col = PALETTE["border_subtle"]
            gl.draw_line(
                (0.0, float(bar_h)),
                (float(sw), float(bar_h)),
                (bd_col[0], bd_col[1], bd_col[2], 255),
                thickness=1.0,
            )
        else:
            pygame.draw.line(surf, PALETTE["border_subtle"], (0, bar_h), (sw, bar_h), 1)

        draw_diamond_pip(
            surf,
            24,
            bar_h // 2,
            radius=6,
            fill=PALETTE["accent_gold"],
            border=PALETTE["text_primary"],
            active=True,
        )
        engine_tag = "2.5D GL" if gl_active else "2.5D SW"
        mode_tag = world.mode.upper()
        self._draw_text(
            surf,
            gl,
            f"{world.sector_title}  •  {mode_tag} ({engine_tag})",
            x=40,
            y=14,
            size=12,
            color=PALETTE["text_primary"],
            bold=True,
        )

        pill_w = 264
        pill_rect = pygame.Rect((sw - pill_w) // 2, 7, pill_w, 32)
        pill_box = RenderCache.box(
            pill_w,
            32,
            PALETTE["card_active"],
            border=PALETTE["border_gold"],
            border_w=1,
            radius=3,
        )
        self._draw_box_surface(
            surf,
            gl,
            pill_box,
            ("chrome_phase_pill", pill_w, 32),
            pill_rect.x,
            pill_rect.y,
        )

        center_txt = f"TURN {turn_number:02d}  •  {phase_label}" if world.mode == "combat" else "SECTOR EXPLORATION"
        phase_s = RenderCache.text(center_txt, size=11, color=PALETTE["accent_gold"], bold=True)
        self._draw_text(
            surf,
            gl,
            center_txt,
            x=pill_rect.centerx - phase_s.get_width() // 2,
            y=pill_rect.centery - phase_s.get_height() // 2,
            size=11,
            color=PALETTE["accent_gold"],
            bold=True,
        )

        self.pause_btn_rect = pygame.Rect(sw - 196, 8, 96, 30)
        draw_button(surf, self.pause_btn_rect, "ESC // MENU", mouse, variant="default", font_size=10)

        fps_txt = f"{fps} FPS"
        fps_s = RenderCache.text(fps_txt, size=10, color=PALETTE["text_muted"], bold=True)
        self._draw_text(
            surf,
            gl,
            fps_txt,
            x=self.pause_btn_rect.x - fps_s.get_width() - 14,
            y=15,
            size=10,
            color=PALETTE["text_muted"],
            bold=True,
        )

    def draw_bottom_controls(
        self,
        surf: pygame.Surface,
        unit_rect: pygame.Rect,
        world: WorldConstruct,
        mouse: Tuple[int, int],
    ):
        keycap_y = unit_rect.y - 34
        if world.mode == "exploration":
            self.end_turn_rect = pygame.Rect(0, 0, 0, 0)
            draw_keycap(surf, 24, keycap_y, "WASD / ARROWS", "MOVE")
            draw_keycap(surf, 174, keycap_y, "F / ENTER", "INTERACT")
            return

        self.end_turn_rect = pygame.Rect(24, 58, 212, 48)
        self.draw_arcane_end_turn_button(surf, self.end_turn_rect, mouse)

        if self.mechanic.is_puzzle_active():
            draw_keycap(surf, 24, keycap_y, "SPACE", "EXECUTE ACTION PUZZLE")
        elif self.mechanic.state.target_selection.is_selecting:
            draw_keycap(surf, 24, keycap_y, "CLICK UNIT / TAB", "CYCLE & LOCK TARGET  •  RMB CANCEL")
        else:
            draw_keycap(surf, 24, keycap_y, "TAROT / 1-6", "TARGET & CONFIRM")

    def draw_pause_modal(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        sw, sh = bounds
        mouse = pygame.mouse.get_pos()
        gl = get_gl_renderer()

        vig = RenderCache.vignette(sw, sh, darkness=220)
        self._draw_box_surface(surf, gl, vig, ("chrome_pause_vignette", sw, sh, 220), 0, 0)

        mw, mh = 420, 230
        modal = pygame.Rect((sw - mw) // 2, (sh - mh) // 2, mw, mh)
        modal_box = RenderCache.box(
            mw,
            mh,
            PALETTE["glass_panel"],
            border=PALETTE["border_gold"],
            border_w=2,
            radius=4,
            top_highlight=True,
        )
        self._draw_box_surface(surf, gl, modal_box, ("chrome_pause_modal", mw, mh), modal.x, modal.y)
        draw_corner_brackets(surf, modal, PALETTE["accent_gold"], length=10, thickness=2)

        title_txt = "TACTICAL PAUSE // OPERATION"
        t1 = RenderCache.text(title_txt, size=15, color=PALETTE["accent_gold"], bold=True)
        self._draw_text(
            surf,
            gl,
            title_txt,
            x=modal.centerx - t1.get_width() // 2,
            y=modal.y + 28,
            size=15,
            color=PALETTE["accent_gold"],
            bold=True,
        )

        self.resume_btn_rect = pygame.Rect(modal.x + 48, modal.y + 84, mw - 96, 42)
        self.abort_btn_rect = pygame.Rect(modal.x + 48, modal.y + 140, mw - 96, 42)
        draw_button(surf, self.resume_btn_rect, "RESUME OPERATION", mouse, variant="blue", font_size=12)
        draw_button(surf, self.abort_btn_rect, "RETURN TO MAIN MENU", mouse, variant="red", font_size=12)