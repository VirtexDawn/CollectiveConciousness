import pygame
from typing import Any, Callable, Optional, List, Tuple, Dict

from .UIFactory import (
    PALETTE,
    RenderCache,
    TweenEngine,
    draw_button,
    draw_diamond_pip,
    draw_corner_brackets,
    get_gl_renderer,
)
from ..Database.Database import write_db, read_db

try:
    from ..MusicManager import get_music_manager
except Exception:
    get_music_manager = None  # type: ignore

SHADER_QUALITY_OPTIONS: Tuple[str, ...] = ("Low", "Med", "High", "Auto")


def _parse_bool_setting(val: Any, default: bool = True) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        cleaned = val.strip().lower()
        if cleaned in ("false", "0", "off", "no", ""):
            return False
        if cleaned in ("true", "1", "on", "yes"):
            return True
    return default


def _read_setting_ci(sub_domain: str, key: str, default: Any = None) -> Any:
    """Membaca setting dari DB dengan fallback case-insensitive untuk nama domain."""
    val = read_db("settings", sub_domain=sub_domain, key=key)
    if val is None:
        val = read_db("Settings", sub_domain=sub_domain, key=key)
    return default if val is None else val


class SettingsFactory:
    def __init__(self, tweens: TweenEngine, sfx_mgr=None):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self.current_sub_tab: str = "Sound"
        self._music_val: float = 40.0
        self._sfx_val: float = 100.0
        self._visualizer_enabled: bool = True
        self._trainer_mode: bool = False
        self._shader_quality: str = "Auto"

        self._dragging_slider: Optional[str] = None
        self._tab_rects: List[Tuple[str, pygame.Rect]] = []
        self._close_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._slider_rects: Dict[str, pygame.Rect] = {}
        self._toggle_rects: Dict[str, pygame.Rect] = {}
        self._option_rects: Dict[str, Dict[str, pygame.Rect]] = {}

        self.refresh_from_db()

    @staticmethod
    def _normalize_shader_quality(raw_val: Any) -> str:
        if isinstance(raw_val, str):
            cleaned = raw_val.strip().lower()
            for opt in SHADER_QUALITY_OPTIONS:
                if opt.lower() == cleaned:
                    return opt
            if cleaned == "medium":
                return "Med"
        return "Auto"

    @property
    def shader_quality(self) -> str:
        return self._shader_quality

    @property
    def visualizer_enabled(self) -> bool:
        return self._visualizer_enabled

    def _sync_gl_shader_quality(self):
        """Memastikan gl_renderer memakai kualitas shader yang tersimpan di DB."""
        gl = get_gl_renderer()
        if gl is not None and hasattr(gl, "set_shader_quality"):
            current_gl = getattr(gl, "shader_override", None)
            if current_gl != self._shader_quality:
                gl.set_shader_quality(self._shader_quality, persist=False)

    def _sync_music_visualizer(self):
        """Memastikan MusicManager langsung mengikuti state Sound.Visualizer dari DB."""
        if get_music_manager is not None:
            try:
                mm = get_music_manager()
                if hasattr(mm, "set_visualizer_enabled"):
                    mm.set_visualizer_enabled(self._visualizer_enabled)
            except Exception:
                pass

    def refresh_from_db(self):
        db_m = _read_setting_ci("Sound", "Music", default=40.0)
        db_s = _read_setting_ci("Sound", "SFX", default=100.0)
        db_v = _read_setting_ci("Sound", "Visualizer", default=True)
        self._music_val = max(0.0, min(100.0, float(db_m)))
        self._sfx_val = max(0.0, min(100.0, float(db_s)))
        self._visualizer_enabled = _parse_bool_setting(db_v, default=True)
        self._trainer_mode = _parse_bool_setting(_read_setting_ci("Game", "TrainerMode", default=False), default=False)
        self._shader_quality = self._normalize_shader_quality(
            _read_setting_ci("Game", "ShaderQuality", default="Auto")
        )
        self._sync_gl_shader_quality()
        self._sync_music_visualizer()

    def _compute_root_rect(self, bounds: Tuple[int, int], y_offset: int = 0) -> pygame.Rect:
        sw, sh = bounds
        total_w = min(860, sw - 56)
        dlg_h = min(490, sh - 144)
        rx = (sw - total_w) // 2
        ry = 96 + max(6, (sh - 134 - dlg_h) // 2) + y_offset
        return pygame.Rect(rx, ry, total_w, dlg_h)

    def draw(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        current_bgm_vol: Optional[float] = None,
        current_sfx_vol: Optional[float] = None,
        is_fullscreen: bool = False,
        y_offset: int = 0,
        current_shader_quality: Optional[str] = None,
    ):
        if current_bgm_vol is not None and self._dragging_slider != "music":
            self._music_val = max(0.0, min(100.0, float(current_bgm_vol) * 100.0))
        if current_sfx_vol is not None and self._dragging_slider != "sfx":
            self._sfx_val = max(0.0, min(100.0, float(current_sfx_vol) * 100.0))

        if current_shader_quality is not None:
            norm_in = self._normalize_shader_quality(current_shader_quality)
            if norm_in != "Auto" or self._shader_quality == "Auto":
                self._shader_quality = norm_in
        self._sync_gl_shader_quality()

        sw, sh = bounds
        mouse = pygame.mouse.get_pos()
        surf.blit(RenderCache.vignette(sw, sh, darkness=190), (0, 0))
        root = self._compute_root_rect(bounds, y_offset=y_offset)
        tab_w = 112
        modal = pygame.Rect(root.x + tab_w + 10, root.y, root.width - tab_w - 10, root.height)
        self._tab_rects.clear()
        for idx, (label, key) in enumerate([("GAMEPLAY", "Gameplay"), ("AUDIO", "Sound"), ("SYSTEM", "Game")]):
            ty = root.y + 62 + idx * 60
            t_rect = pygame.Rect(root.x, ty, tab_w, 50)
            self._tab_rects.append((key, t_rect))
            is_act = self.current_sub_tab == key
            is_hov = t_rect.collidepoint(mouse)
            surf.blit(
                RenderCache.box(
                    tab_w,
                    50,
                    PALETTE["card_active"] if is_act else (PALETTE["card_hover"] if is_hov else PALETTE["glass_panel"]),
                    border=PALETTE["border_gold"] if (is_act or is_hov) else PALETTE["border_subtle"],
                    border_w=2 if is_act else 1,
                    radius=3,
                ),
                t_rect.topleft,
            )
            if is_act:
                draw_corner_brackets(surf, t_rect, PALETTE["accent_gold"], length=7, thickness=2)
            t_s = RenderCache.text(
                label,
                size=11,
                color=PALETTE["accent_gold"] if is_act else PALETTE["text_primary"],
                bold=True,
            )
            surf.blit(t_s, (t_rect.centerx - t_s.get_width() // 2, t_rect.centery - t_s.get_height() // 2))

        surf.blit(
            RenderCache.box(
                modal.width,
                modal.height,
                PALETTE["glass_panel"],
                border=PALETTE["border_subtle"],
                border_w=1,
                radius=4,
                top_highlight=True,
            ),
            modal.topleft,
        )
        hdr = pygame.Rect(modal.x + 1, modal.y + 1, modal.width - 2, 52)
        surf.blit(RenderCache.box(hdr.width, hdr.height, PALETTE["glass_header"], radius=3), hdr.topleft)
        pygame.draw.line(surf, PALETTE["border_subtle"], (hdr.left, hdr.bottom), (hdr.right, hdr.bottom), 1)
        draw_diamond_pip(surf, hdr.x + 18, hdr.centery, radius=6, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])
        surf.blit(
            RenderCache.text(f"SYSTEM OPTIONS  //  {self.current_sub_tab.upper()}", size=16, color=PALETTE["text_primary"], bold=True),
            (hdr.x + 34, hdr.y + 15),
        )
        self._close_rect = pygame.Rect(hdr.right - 96, hdr.y + 11, 84, 30)
        draw_button(surf, self._close_rect, "BACK", mouse, variant="red", font_size=11)

        px = modal.x + 22
        py = hdr.bottom + 20
        pw = modal.width - 44
        self._slider_rects.clear()
        self._toggle_rects.clear()
        self._option_rects.clear()
        if self.current_sub_tab == "Gameplay":
            row = pygame.Rect(px, py, pw, 56)
            surf.blit(RenderCache.box(pw, 56, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), row.topleft)
            surf.blit(
                RenderCache.text("NO GAMEPLAY MODIFIERS CONFIGURED", size=12, color=PALETTE["text_muted"], bold=True),
                (px + 18, py + 19),
            )
        elif self.current_sub_tab == "Sound":
            self._draw_slider_card(surf, px, py, pw, "music", f"MUSIC VOLUME  //  {int(round(self._music_val))}%", self._music_val)
            self._draw_slider_card(surf, px, py + 104, pw, "sfx", f"SFX VOLUME  //  {int(round(self._sfx_val))}%", self._sfx_val)
            self._draw_toggle_card(
                surf,
                px,
                py + 208,
                pw,
                "visualizer",
                "AUDIO VISUALIZER & BEAT SHAKE  (OFF REDUCES CPU/GPU LOAD)",
                self._visualizer_enabled,
                mouse,
            )
        else:
            self._draw_toggle_card(surf, px, py, pw, "fullscreen", "FULLSCREEN DISPLAY MODE  (F11 / ALT+ENTER)", is_fullscreen, mouse)
            self._draw_toggle_card(surf, px, py + 68, pw, "trainer", "TRAINER / SANDBOX MODE", self._trainer_mode, mouse)
            self._draw_segmented_card(
                surf,
                px,
                py + 136,
                pw,
                "shader_quality",
                "GRAPHICS SHADERS OVERRIDE",
                SHADER_QUALITY_OPTIONS,
                self._shader_quality,
                mouse,
            )

    def _draw_slider_card(self, surf: pygame.Surface, x: int, y: int, w: int, key: str, title: str, val: float):
        surf.blit(RenderCache.box(w, 88, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (x, y))
        surf.blit(RenderCache.text(title, size=13, color=PALETTE["text_primary"], bold=True), (x + 18, y + 14))
        track = pygame.Rect(x + 18, y + 50, w - 36, 8)
        self._slider_rects[key] = pygame.Rect(track.x - 8, track.y - 10, track.width + 16, 28)
        surf.blit(
            RenderCache.box(track.width, track.height, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=1),
            track.topleft,
        )
        ratio = max(0.0, min(1.0, val / 100.0))
        fill_w = max(4, int(round(track.width * ratio)))
        surf.blit(RenderCache.box(fill_w, track.height, PALETTE["accent_gold"], radius=1), track.topleft)
        knob_x = track.x + int(round(track.width * ratio))
        knob_y = track.centery
        draw_diamond_pip(surf, knob_x, knob_y, radius=9, fill=PALETTE["accent_gold"], border=PALETTE["text_primary"], active=True)

    def _draw_toggle_card(
        self,
        surf: pygame.Surface,
        x: int,
        y: int,
        w: int,
        key: str,
        title: str,
        is_on: bool,
        mouse: Tuple[int, int],
    ):
        surf.blit(RenderCache.box(w, 54, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (x, y))
        surf.blit(
            RenderCache.text(title, size=13, color=PALETTE["text_primary"], bold=True, max_width=w - 130),
            (x + 18, y + 17),
        )
        btn_r = pygame.Rect(x + w - 106, y + 12, 88, 30)
        self._toggle_rects[key] = btn_r
        draw_button(surf, btn_r, "ON" if is_on else "OFF", mouse, variant="green" if is_on else "default", font_size=11)

    def _draw_segmented_card(
        self,
        surf: pygame.Surface,
        x: int,
        y: int,
        w: int,
        key: str,
        title: str,
        options: Tuple[str, ...],
        selected_val: str,
        mouse: Tuple[int, int],
    ):
        surf.blit(RenderCache.box(w, 54, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (x, y))
        btn_w = 60
        gap = 6
        total_btns_w = len(options) * btn_w + max(0, len(options) - 1) * gap
        surf.blit(
            RenderCache.text(title, size=13, color=PALETTE["text_primary"], bold=True, max_width=w - total_btns_w - 42),
            (x + 18, y + 17),
        )
        option_map: Dict[str, pygame.Rect] = {}
        start_x = x + w - 18 - total_btns_w
        for idx, opt in enumerate(options):
            bx = start_x + idx * (btn_w + gap)
            btn_r = pygame.Rect(bx, y + 12, btn_w, 30)
            option_map[opt] = btn_r
            is_sel = opt.lower() == selected_val.lower()
            if is_sel:
                variant = "blue" if opt == "Auto" else "green"
            else:
                variant = "default"
            draw_button(surf, btn_r, opt.upper(), mouse, variant=variant, font_size=11)
            if is_sel:
                draw_corner_brackets(surf, btn_r, PALETTE["accent_gold"], length=5, thickness=1)
        self._option_rects[key] = option_map

    def _persist_slider(self, key: str):
        if key == "music":
            write_db("settings", sub_domain="Sound", key="Music", value=int(round(self._music_val)))
        elif key == "sfx":
            write_db("settings", sub_domain="Sound", key="SFX", value=int(round(self._sfx_val)))

    def _apply_slider_pos(self, key: str, mouse_x: int, on_bgm, on_sfx, persist: bool = False):
        hit = self._slider_rects.get(key)
        if not hit:
            return
        track_x = hit.x + 8
        track_w = max(1, hit.width - 16)
        pct = max(0.0, min(100.0, ((mouse_x - track_x) / float(track_w)) * 100.0))
        iv = int(round(pct))
        if key == "music":
            self._music_val = float(iv)
            if on_bgm:
                on_bgm(iv / 100.0)
        elif key == "sfx":
            self._sfx_val = float(iv)
            if on_sfx:
                on_sfx(iv / 100.0)
        if persist:
            self._persist_slider(key)

    def handle_event(
        self,
        event: pygame.event.Event,
        bounds: Tuple[int, int],
        current_bgm_vol: Optional[float] = None,
        current_sfx_vol: Optional[float] = None,
        is_fullscreen: bool = False,
        on_toggle_fullscreen: Optional[Callable[[bool], None]] = None,
        on_music_volume_change: Optional[Callable[[float], None]] = None,
        on_sfx_volume_change: Optional[Callable[[float], None]] = None,
        on_close: Optional[Callable[[], None]] = None,
        on_shader_quality_change: Optional[Callable[[str], None]] = None,
        on_visualizer_toggle: Optional[Callable[[bool], None]] = None,
    ) -> bool:
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self._dragging_slider is not None:
                self._persist_slider(self._dragging_slider)
                self._dragging_slider = None
                return True

        if event.type == pygame.MOUSEMOTION and self._dragging_slider is not None:
            self._apply_slider_pos(
                self._dragging_slider,
                event.pos[0],
                on_music_volume_change,
                on_sfx_volume_change,
                persist=False,
            )
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self._close_rect.collidepoint(pos):
                self._dragging_slider = None
                if self.sfx_mgr:
                    self.sfx_mgr.play("UIClick")
                if on_close:
                    on_close()
                return True

            for tab_key, rect in self._tab_rects:
                if rect.collidepoint(pos):
                    self._dragging_slider = None
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    self.current_sub_tab = tab_key
                    return True

            if self.current_sub_tab == "Sound":
                for s_key, rect in self._slider_rects.items():
                    if rect.collidepoint(pos):
                        self._dragging_slider = s_key
                        self._apply_slider_pos(
                            s_key,
                            pos[0],
                            on_music_volume_change,
                            on_sfx_volume_change,
                            persist=True,
                        )
                        return True

                viz_r = self._toggle_rects.get("visualizer")
                if viz_r and viz_r.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    self._visualizer_enabled = not self._visualizer_enabled
                    write_db("settings", sub_domain="Sound", key="Visualizer", value=self._visualizer_enabled)
                    self._sync_music_visualizer()
                    if on_visualizer_toggle:
                        on_visualizer_toggle(self._visualizer_enabled)
                    return True

            elif self.current_sub_tab == "Game":
                fs_r = self._toggle_rects.get("fullscreen")
                if fs_r and fs_r.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    if on_toggle_fullscreen:
                        on_toggle_fullscreen(not is_fullscreen)
                    return True

                tr_r = self._toggle_rects.get("trainer")
                if tr_r and tr_r.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    self._trainer_mode = not self._trainer_mode
                    write_db("settings", sub_domain="Game", key="TrainerMode", value=self._trainer_mode)
                    return True

                shader_opts = self._option_rects.get("shader_quality", {})
                for opt_val, opt_rect in shader_opts.items():
                    if opt_rect.collidepoint(pos):
                        if self.sfx_mgr:
                            self.sfx_mgr.play("UIClick")
                        if self._shader_quality != opt_val:
                            self._shader_quality = opt_val
                            write_db("settings", sub_domain="Game", key="ShaderQuality", value=self._shader_quality)
                            gl = get_gl_renderer()
                            if gl is not None and hasattr(gl, "set_shader_quality"):
                                gl.set_shader_quality(self._shader_quality, persist=False)
                            if on_shader_quality_change:
                                on_shader_quality_change(self._shader_quality)
                        return True

        return False