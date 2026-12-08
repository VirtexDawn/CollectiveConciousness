from __future__ import annotations

import math
import pygame
from typing import Any, Callable, Dict, Optional, Tuple

from ...Factories.UIFactory import (
    PALETTE,
    RenderCache,
    TweenEngine,
    draw_button,
    draw_corner_brackets,
    draw_diamond_pip,
    draw_keycap,
    get_gl_renderer,
)
from ...Factories.SettingsFactory import SettingsFactory
from ...WorldFactories.WorldConstruct import WorldConstruct
from ..GameMechanic import TurnEconomy

try:
    from ...MusicManager import get_music_manager
except Exception:
    get_music_manager = None  # type: ignore

try:
    from ...SFXManager import get_sfx_manager
except Exception:
    get_sfx_manager = None  # type: ignore


class CombatChromeHUD:
    """Elemen bingkai utama HUD: Top Bar, Transparent Wide Audio Visualizer, tombol Arcane End Turn/Execute & Pause Modal."""

    def __init__(self, mechanic: TurnEconomy):
        self.mechanic = mechanic
        self.end_turn_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.pause_btn_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.resume_btn_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.settings_btn_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.abort_btn_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        self._settings_open: bool = False
        self._settings_factory: Optional[SettingsFactory] = None

        self._end_turn_cache: Dict[Tuple[int, int, bool, int, str, str], pygame.Surface] = {}
        self._white_px_surf: Optional[pygame.Surface] = None

    @property
    def is_settings_open(self) -> bool:
        return self._settings_open

    def close_pause_settings(self):
        self._settings_open = False

    def _get_settings_factory(self) -> SettingsFactory:
        if self._settings_factory is None:
            sfx = get_sfx_manager() if get_sfx_manager is not None else None
            self._settings_factory = SettingsFactory(tweens=TweenEngine(), sfx_mgr=sfx)
        return self._settings_factory

    @staticmethod
    def _is_display_fullscreen() -> bool:
        disp = pygame.display.get_surface()
        if disp is None:
            return False
        return bool(disp.get_flags() & pygame.FULLSCREEN)

    @staticmethod
    def _toggle_display_fullscreen(_target_fs: bool):
        try:
            pygame.display.toggle_fullscreen()
        except Exception:
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11))

    @staticmethod
    def _on_shader_quality_changed(new_quality: str):
        gl = get_gl_renderer()
        if gl is not None and hasattr(gl, "set_shader_quality"):
            gl.set_shader_quality(new_quality, persist=False)

    def _get_white_px(self) -> pygame.Surface:
        if self._white_px_surf is None:
            s = pygame.Surface((2, 2), pygame.SRCALPHA)
            s.fill((255, 255, 255, 255))
            self._white_px_surf = s
        return self._white_px_surf

    def _gl_draw_solid_rect(
        self,
        surf: pygame.Surface,
        gl: Any,
        x: float,
        y: float,
        w: float,
        h: float,
        color: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        if w <= 0.0 or h <= 0.0:
            return
        a = int((color[3] if len(color) >= 4 else 255) * max(0.0, min(1.0, alpha_mult)))
        if a <= 1:
            return
        if gl is not None:
            tex = gl.surface_to_texture(self._get_white_px(), cache_key=("chrome_white_px",))
            gl.draw_texture(tex, float(x), float(y), float(w), float(h), tint=(color[0], color[1], color[2], a))
        else:
            pygame.draw.rect(surf, (color[0], color[1], color[2]), (int(x), int(y), max(1, int(w)), max(1, int(h))))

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

    def _draw_combat_audio_visualizer(self, surf: pygame.Surface, gl: Any, sw: int, top_y: int):
        """Wide Transparent Symmetrical Audio Visualizer di bawah Top Bar + Beat Spring Shake."""
        if get_music_manager is None:
            return
        try:
            mm = get_music_manager()
        except Exception:
            return

        # Skip seluruh GL draw calls (97+ quad per frame) saat Visualizer OFF di DB/Settings
        if not getattr(mm, "visualizer_enabled", True):
            return

        shk_x, shk_y = mm.get_audio_shake_offset()
        beat_pulse = mm.get_beat_pulse() if hasattr(mm, "get_beat_pulse") else 0.0

        half_bars = 24
        total_bars = half_bars * 2
        bar_w = 5.0
        bar_gap = 4.0 + beat_pulse * 1.4
        total_span = total_bars * bar_w + (total_bars - 1) * bar_gap
        max_h = 22.0 + beat_pulse * 8.0
        top_anchor = float(top_y) + 2.0 + max(0.0, shk_y)
        cx = sw * 0.5 + shk_x

        line_alpha = int(95 + beat_pulse * 145)
        line_col = (255, 224, 128, min(255, line_alpha)) if beat_pulse > 0.35 else (235, 196, 78, min(255, line_alpha))
        self._gl_draw_solid_rect(surf, gl, cx - total_span * 0.5, top_anchor, total_span, 1.0 + beat_pulse * 1.2, line_col)

        bands = mm.get_spectrum_bands(half_bars)
        is_active = mm.is_playing()

        for idx in range(half_bars):
            mag = bands[idx] if is_active else 0.06
            edge_taper = 1.0 - (idx / float(half_bars)) * 0.22
            sub_boost = (1.0 - min(1.0, idx / 7.0)) * beat_pulse * 0.28 if is_active else 0.0
            eff_mag = min(1.0, mag + sub_boost)
            bh = max(2.0, eff_mag * max_h * edge_taper)

            col = (
                (244, 76, 86, 245) if eff_mag > 0.68
                else ((255, 232, 138, 235) if eff_mag > 0.38 else (212, 168, 72, 195))
            )
            tip_col = (255, 250, 228, 235)
            offset = idx * (bar_w + bar_gap) + bar_gap * 0.5

            rx = cx + offset
            lx = cx - offset - bar_w

            self._gl_draw_solid_rect(surf, gl, rx, top_anchor + 1.0, bar_w, bh, col)
            self._gl_draw_solid_rect(surf, gl, lx, top_anchor + 1.0, bar_w, bh, col)

            self._gl_draw_solid_rect(surf, gl, rx, top_anchor + 1.0 + bh + 1.0, bar_w, 1.5, tip_col)
            self._gl_draw_solid_rect(surf, gl, lx, top_anchor + 1.0 + bh + 1.0, bar_w, 1.5, tip_col)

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
            main_lbl = "SKIP"
            sub_lbl = "ACTIONS IN PROGRESS"
        elif phase == "PLAYER PHASE" and queued > 0:
            main_lbl = "EXECUTE"
            sub_lbl = f"{queued} ACTION{'S' if queued > 1 else ''} READY"
        else:
            main_lbl = "END TURN"
            sub_lbl = "END YOUR TURN"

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

        shk_x, shk_y = (0.0, 0.0)
        beat_pulse = 0.0
        viz_enabled = False
        if world.mode == "combat" and get_music_manager is not None:
            try:
                mm = get_music_manager()
                viz_enabled = getattr(mm, "visualizer_enabled", True)
                if viz_enabled:
                    shk_x, shk_y = mm.get_audio_shake_offset()
                    beat_pulse = mm.get_beat_pulse() if hasattr(mm, "get_beat_pulse") else 0.0
            except Exception:
                shk_x, shk_y = (0.0, 0.0)
                beat_pulse = 0.0
                viz_enabled = False

        bar_box = RenderCache.box(sw, bar_h, PALETTE["glass_dark"], radius=0)
        self._draw_box_surface(surf, gl, bar_box, ("chrome_topbar_bg", sw, bar_h), 0, 0)

        bd_col = PALETTE["border_gold"] if beat_pulse > 0.45 else PALETTE["border_subtle"]
        if gl is not None:
            gl.draw_line(
                (0.0, float(bar_h)),
                (float(sw), float(bar_h)),
                (bd_col[0], bd_col[1], bd_col[2], 255),
                thickness=1.0 + beat_pulse * 1.2,
            )
        else:
            pygame.draw.line(surf, bd_col[:3], (0, bar_h), (sw, bar_h), 1)

        draw_diamond_pip(
            surf,
            int(24 + shk_x * 0.25),
            int(bar_h // 2 + shk_y * 0.25),
            radius=int(round(6 + beat_pulse * 2.0)),
            fill=(255, 232, 138) if beat_pulse > 0.4 else PALETTE["accent_gold"],
            border=PALETTE["text_primary"],
            active=True,
        )
        engine_tag = "2.5D GL" if gl_active else "2.5D SW"
        mode_tag = world.mode.upper()
        self._draw_text(
            surf,
            gl,
            f"{world.sector_title}  •  {mode_tag} ({engine_tag})",
            x=int(40 + shk_x * 0.25),
            y=int(14 + shk_y * 0.25),
            size=12,
            color=PALETTE["text_primary"],
            bold=True,
        )

        pill_w = 264
        pill_rect = pygame.Rect(int((sw - pill_w) // 2 + shk_x), int(7 + shk_y * 0.85), pill_w, 32)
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

        phase_names = {
            "PLAYER PHASE": "YOUR TURN",
            "ENEMY PHASE": "ENEMY TURN",
            "EXECUTION PHASE": "ACTIONS IN PROGRESS",
        }
        display_phase = phase_names.get(phase_label, phase_label)
        center_txt = f"TURN {turn_number:02d}  •  {display_phase}" if world.mode == "combat" else "EXPLORATION"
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

        if world.mode == "combat" and viz_enabled:
            self._draw_combat_audio_visualizer(surf, gl, sw, bar_h)

        self.pause_btn_rect = pygame.Rect(sw - 196, 8, 96, 30)
        draw_button(surf, self.pause_btn_rect, "MENU", mouse, variant="default", font_size=10)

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

        shk_x, shk_y = (0.0, 0.0)
        if get_music_manager is not None:
            try:
                mm = get_music_manager()
                if getattr(mm, "visualizer_enabled", True):
                    shk_x, shk_y = mm.get_audio_shake_offset()
            except Exception:
                shk_x, shk_y = (0.0, 0.0)

        self.end_turn_rect = pygame.Rect(int(24 + shk_x * 0.65), int(58 + shk_y * 0.65), 212, 48)
        self.draw_arcane_end_turn_button(surf, self.end_turn_rect, mouse)

        if self.mechanic.is_puzzle_active():
            draw_keycap(surf, 24, keycap_y, "SPACE", "START PUZZLE")
        elif self.mechanic.state.target_selection.is_selecting:
            draw_keycap(surf, 24, keycap_y, "CLICK UNIT / TAB", "CYCLE TARGET  •  RMB CANCEL")
        else:
            draw_keycap(surf, 24, keycap_y, "TAROT / 1-6", "TARGET & CONFIRM")

    def handle_pause_event(
        self,
        event: pygame.event.Event,
        bounds: Tuple[int, int],
        on_resume: Optional[Callable[[], None]] = None,
        on_abort: Optional[Callable[[], None]] = None,
    ) -> bool:
        """Menangani event saat Pause Modal aktif (termasuk halaman System Options)."""
        if self._settings_open:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                sfx = get_sfx_manager() if get_sfx_manager is not None else None
                if sfx:
                    sfx.play("UIClick")
                self._settings_open = False
                return True

            mm = get_music_manager() if get_music_manager is not None else None
            sfx = get_sfx_manager() if get_sfx_manager is not None else None
            sf = self._get_settings_factory()
            sf.handle_event(
                event,
                bounds,
                current_bgm_vol=mm.volume if mm else None,
                current_sfx_vol=sfx.volume if sfx else None,
                is_fullscreen=self._is_display_fullscreen(),
                on_toggle_fullscreen=self._toggle_display_fullscreen,
                on_music_volume_change=mm.set_volume if mm else None,
                on_sfx_volume_change=sfx.set_volume if sfx else None,
                on_close=lambda: setattr(self, "_settings_open", False),
                on_shader_quality_change=self._on_shader_quality_changed,
                on_visualizer_toggle=mm.set_visualizer_enabled if mm else None,
            )
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            sfx = get_sfx_manager() if get_sfx_manager is not None else None
            if self.resume_btn_rect.collidepoint(pos):
                if sfx:
                    sfx.play("UIClick")
                if on_resume:
                    on_resume()
                return True
            if self.settings_btn_rect.collidepoint(pos):
                if sfx:
                    sfx.play("UIClick")
                sf = self._get_settings_factory()
                sf.refresh_from_db()
                self._settings_open = True
                return True
            if self.abort_btn_rect.collidepoint(pos):
                if sfx:
                    sfx.play("UIClick")
                if on_abort:
                    on_abort()
                return True

        return False

    def draw_pause_modal(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        sw, sh = bounds
        if self._settings_open:
            self.resume_btn_rect = pygame.Rect(0, 0, 0, 0)
            self.settings_btn_rect = pygame.Rect(0, 0, 0, 0)
            self.abort_btn_rect = pygame.Rect(0, 0, 0, 0)

            mm = get_music_manager() if get_music_manager is not None else None
            sfx = get_sfx_manager() if get_sfx_manager is not None else None
            gl = get_gl_renderer()
            sf = self._get_settings_factory()
            cur_sq = getattr(gl, "shader_override", sf.shader_quality) if gl is not None else sf.shader_quality

            sf.draw(
                surf,
                bounds,
                current_bgm_vol=mm.volume if mm else None,
                current_sfx_vol=sfx.volume if sfx else None,
                is_fullscreen=self._is_display_fullscreen(),
                y_offset=-24,
                current_shader_quality=cur_sq,
            )
            return

        mouse = pygame.mouse.get_pos()
        gl = get_gl_renderer()

        vig = RenderCache.vignette(sw, sh, darkness=220)
        self._draw_box_surface(surf, gl, vig, ("chrome_pause_vignette", sw, sh, 220), 0, 0)

        mw, mh = 420, 286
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

        title_txt = "PAUSED"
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

        self.resume_btn_rect = pygame.Rect(modal.x + 48, modal.y + 82, mw - 96, 42)
        self.settings_btn_rect = pygame.Rect(modal.x + 48, modal.y + 138, mw - 96, 42)
        self.abort_btn_rect = pygame.Rect(modal.x + 48, modal.y + 194, mw - 96, 42)

        draw_button(surf, self.resume_btn_rect, "RESUME", mouse, variant="blue", font_size=12)
        draw_button(surf, self.settings_btn_rect, "SETTINGS", mouse, variant="default", font_size=12)
        draw_button(surf, self.abort_btn_rect, "RETURN TO MAIN MENU", mouse, variant="red", font_size=12)