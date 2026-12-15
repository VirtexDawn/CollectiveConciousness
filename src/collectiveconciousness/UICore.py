import os
import sys
import pygame
from typing import Optional, Tuple, Dict, List, Any
from .MusicManager import MusicManager, get_music_manager, shutdown_soloud_engine
from .SFXManager import SFXManager, get_sfx_manager
from .Factories.UIFactory import (
    PALETTE,
    AssetCache,
    RenderCache,
    TweenEngine,
    draw_corner_brackets,
    draw_diamond_pip,
    resolve_portrait_path,
    bind_gl_renderer,
)
from .Factories.Loading import LoadingFactory, LoadingTask
from .Factories.TweenService import TweenService, TweenInfo, EasingStyle, EasingDirection
from .Factories.PageManager import (
    AppContext,
    PageManager,
    MainMenuRenderer,
    GameplayPageGroup,
)
from .WorldFactories import WorldRenderer
from .GameFactories import IngameRenderer
from .Database.PortraitMapper import DecalManager
from .Database.Database import JSONManager, write_db, read_db, subscribe_data_change
from .WorldFactories.Renderer import apply_dgpu_driver_hints
from .GLRenderer import GLRenderer


def _enable_windows_dpi_awareness():
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


_enable_windows_dpi_awareness()
apply_dgpu_driver_hints()


def _parse_bool(val: Any, default: bool = False) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes", "on")
    return default


def _parse_int(val: Any, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


class _EpilepsyWarningScreen:
    """Layar peringatan fotosensitivitas 6 detik sebelum urutan boot intro dimulai."""

    WARNING_BODY: str = (
        "A very small percentage of individuals may experience epileptic seizures or "
        "blackouts when exposed to certain light patterns, flashing lights, or high-contrast "
        "visual effects.\n\n"
        "If you or anyone in your family has an epileptic condition or has had seizures of "
        "any kind, consult your physician before playing. Immediately discontinue use and "
        "consult a doctor if you experience dizziness, altered vision, eye or muscle twitches, "
        "disorientation, or any involuntary movement."
    )

    def __init__(self, duration: float = 6.0, on_complete: Optional[Any] = None):
        self.duration: float = max(1.0, float(duration))
        self.elapsed: float = 0.0
        self.alpha: float = 0.0
        self.is_active: bool = True
        self._on_complete = on_complete
        self._fade_out_started: bool = False
        self._fade_tween: Optional[Any] = None

        # Animasi fade-in lembut via TweenService (bebas kedipan mendadak)
        self._fade_tween = TweenService.TweenValue(
            0.0,
            1.0,
            setter=self._set_alpha,
            tween_info=TweenInfo.new(0.65, EasingStyle.Quad, EasingDirection.Out),
            name="epilepsy_warning_fade",
        )

    def _set_alpha(self, val: float):
        self.alpha = max(0.0, min(1.0, float(val)))

    def update(self, dt: float):
        if not self.is_active:
            return

        self.elapsed += max(0.0, float(dt))
        fade_out_dur = 0.80
        if not self._fade_out_started and self.elapsed >= (self.duration - fade_out_dur):
            self._fade_out_started = True
            self._fade_tween = TweenService.TweenValue(
                self.alpha,
                0.0,
                setter=self._set_alpha,
                tween_info=TweenInfo.new(fade_out_dur, EasingStyle.Quad, EasingDirection.In),
                name="epilepsy_warning_fade",
            )

        if self.elapsed >= self.duration:
            self.skip()

    def skip(self):
        if not self.is_active:
            return

        self.is_active = False
        self.alpha = 0.0
        if self._fade_tween is not None and self._fade_tween.IsPlaying:
            self._fade_tween.Cancel()
        if callable(self._on_complete):
            self._on_complete()

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        if not self.is_active or self.alpha <= 0.005:
            return

        w, h = bounds
        panel_w = min(820, max(540, int(w * 0.56)))
        panel_h = min(430, max(320, int(h * 0.48)))

        canvas = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        panel_rect = pygame.Rect(0, 0, panel_w, panel_h)

        # Panel latar obsidian tenang dengan bingkai emas antik
        canvas.blit(
            RenderCache.box(
                panel_w,
                panel_h,
                PALETTE["glass_panel"],
                border=PALETTE["border_subtle"],
                border_w=1,
                radius=4,
                top_highlight=True,
            ),
            (0, 0),
        )
        draw_corner_brackets(canvas, panel_rect.inflate(-10, -10), color=PALETTE["accent_gold"], length=12, thickness=2)

        cx = panel_w // 2
        draw_diamond_pip(canvas, cx, 36, radius=7, fill=PALETTE["card_bg"], border=PALETTE["accent_gold"], active=True)

        kicker = RenderCache.text(
            "HEALTH & SAFETY ADVISORY",
            size=11,
            color=PALETTE["accent_gold"],
            bold=True,
        )
        canvas.blit(kicker, (cx - kicker.get_width() // 2, 54))

        title = RenderCache.text(
            "PHOTOSENSITIVITY & EPILEPSY WARNING",
            size=22,
            color=PALETTE["text_primary"],
            bold=True,
            max_width=panel_w - 64,
        )
        canvas.blit(title, (cx - title.get_width() // 2, 76))

        div_y = 114
        pygame.draw.line(canvas, PALETTE["border_subtle"], (56, div_y), (panel_w - 56, div_y), 1)
        draw_diamond_pip(canvas, cx, div_y, radius=4, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])

        # Paragraf peringatan dengan kontras lembut agar nyaman dibaca
        wrap_w = panel_w - 112
        lines = RenderCache.wrap_lines(self.WARNING_BODY, size=14, max_width=wrap_w, bold=False)
        cur_y = 136
        for line in lines:
            if not line.strip():
                cur_y += 10
                continue
            line_surf = RenderCache.text(line, size=14, color=PALETTE["text_secondary"], bold=False)
            canvas.blit(line_surf, (cx - line_surf.get_width() // 2, cur_y))
            cur_y += 22

        # Bilah progres 6 detik di bagian bawah panel
        bar_w = panel_w - 140
        bar_h = 4
        bar_x = (panel_w - bar_w) // 2
        bar_y = panel_h - 34
        progress = max(0.0, min(1.0, self.elapsed / self.duration))

        canvas.blit(RenderCache.box(bar_w, bar_h, (24, 30, 38, 220), radius=2), (bar_x, bar_y))
        fill_w = int(round(bar_w * progress))
        if fill_w > 0:
            canvas.blit(RenderCache.box(fill_w, bar_h, PALETTE["accent_gold"], radius=2), (bar_x, bar_y))

        skip_hint = RenderCache.text(
            "CLICK ANYWHERE TO CONTINUE",
            size=10,
            color=PALETTE["text_secondary"],
            bold=True,
        )
        canvas.blit(skip_hint, (cx - skip_hint.get_width() // 2, bar_y - 22))

        canvas.set_alpha(int(round(255 * self.alpha)))
        surf.blit(canvas, ((w - panel_w) // 2, (h - panel_h) // 2))


class UICore:
    def __init__(
        self,
        config_file: str = "src/collectiveconciousness/Configs.json",
        max_fps: Optional[int] = None,
        vsync: Optional[bool] = None,
    ):
        _enable_windows_dpi_awareness()
        pygame.init()
        pygame.font.init()

        db_bgm = read_db("settings", sub_domain="Sound", key="Music")
        db_sfx = read_db("settings", sub_domain="Sound", key="SFX")
        db_fullscreen = read_db("settings", sub_domain="Game", key="Fullscreen")
        db_max_fps = read_db("settings", sub_domain="Game", key="MaxFPS")
        db_vsync = read_db("settings", sub_domain="Game", key="VSync")

        bgm_vol = (float(db_bgm) / 100.0) if db_bgm is not None else 0.4
        sfx_vol = (float(db_sfx) / 100.0) if db_sfx is not None else 1.0

        self.json_mgr = JSONManager(default_filepath=config_file)
        self.decal_mgr = DecalManager()
        self.ui_config = self.json_mgr.load_config()

        win_cfg = self.ui_config.get("window", {
            "width": 1600,
            "height": 900,
            "title": "Collective Consciousness",
            "bg_color": [10, 14, 18],
            "fullscreen": False,
            "max_fps": 0,
            "vsync": False,
        })
        req_w = int(win_cfg.get("width", 1600))
        req_h = int(win_cfg.get("height", 900))
        self.windowed_size: Tuple[int, int] = self._clamp_windowed_size(req_w, req_h)
        self.width, self.height = self.windowed_size
        self.title = win_cfg.get("title", "Collective Consciousness")
        self.bg_color = tuple(win_cfg.get("bg_color", [10, 14, 18]))
        self.fullscreen = (
            _parse_bool(db_fullscreen, default=False)
            if db_fullscreen is not None
            else _parse_bool(win_cfg.get("fullscreen", False), default=False)
        )

        if max_fps is not None:
            self.max_fps = max(0, int(max_fps))
        elif db_max_fps is not None:
            self.max_fps = max(0, _parse_int(db_max_fps, default=0))
        else:
            self.max_fps = max(0, _parse_int(win_cfg.get("max_fps", 0), default=0))

        if vsync is not None:
            self.vsync = bool(vsync)
        elif db_vsync is not None:
            self.vsync = _parse_bool(db_vsync, default=False)
        else:
            self.vsync = _parse_bool(win_cfg.get("vsync", False), default=False)

        self._raw_bg_image: Optional[pygame.Surface] = None
        self.bg_image: Optional[pygame.Surface] = None
        self._bg_cached_size: Tuple[int, int] = (0, 0)
        self._bg_gl_key: Optional[str] = None
        self._bg_gl_size: Tuple[int, int] = (0, 0)

        self._ui_dirty: bool = True
        self._ui_dirty_rect: Optional[pygame.Rect] = None
        self._ui_refresh_accum: float = 0.0
        self._last_group_id: Optional[str] = None

        self._apply_display_mode(initial=True, preload_backdrop=False)
        pygame.display.set_caption(self.title)

        self.gl = GLRenderer(self.width, self.height)
        bind_gl_renderer(self.gl)
        self._ui_layer = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        self._hud_render_scratch = pygame.Surface((1, 1), pygame.SRCALPHA)

        try:
            self.music_mgr = get_music_manager()
            self.music_mgr.set_volume(bgm_vol)
        except Exception:
            self.music_mgr = MusicManager(default_volume=bgm_vol)

        try:
            self.sfx_mgr = get_sfx_manager()
            self.sfx_mgr.set_volume(sfx_vol)
        except Exception:
            self.sfx_mgr = SFXManager(default_volume=sfx_vol)

        self.tweens = TweenEngine()
        self.loading_page = LoadingFactory(tweens=self.tweens, sfx_mgr=self.sfx_mgr, intro_duration=5.2)

        self.app_ctx = AppContext(
            tweens=self.tweens,
            sfx_mgr=self.sfx_mgr,
            music_mgr=self.music_mgr,
            decal_mgr=self.decal_mgr,
            loading_page=self.loading_page,
            get_backdrop=lambda: self.bg_image,
            get_bg_color=lambda: self.bg_color,
            is_fullscreen=lambda: self.fullscreen,
            set_fullscreen=self.set_fullscreen,
        )
        setattr(self.app_ctx, "gl", self.gl)
        setattr(self.app_ctx, "mark_ui_dirty", self.mark_ui_dirty)

        self.page_manager = PageManager(self.app_ctx)
        self.menu_renderer = MainMenuRenderer(
            self.app_ctx,
            on_deploy_campaign=self.launch_campaign_session,
        )
        self.world_renderer = WorldRenderer(
            self.app_ctx,
            on_stage_completed=lambda _camp: self.return_to_main_menu(),
        )
        self.ingame_renderer = IngameRenderer(
            self.app_ctx,
            world_renderer=self.world_renderer,
            on_return_main_menu=self.return_to_main_menu,
        )
        self.world_renderer.on_stage_completed = (
            lambda _camp: self.ingame_renderer.show_victory_screen()
        )
        self.gameplay_group = GameplayPageGroup(
            self.app_ctx,
            world_renderer=self.world_renderer,
            ingame_renderer=self.ingame_renderer,
        )
        self.page_manager.register("main_menu", self.menu_renderer)
        self.page_manager.register("gameplay", self.gameplay_group)
        self.page_manager.switch_to("main_menu", use_fade=False)

        self.fps_counter: int = 0
        self._lobby_bgm_started: bool = False

        # Tampilkan Epilepsy Warning selama 6 detik sebelum boot intro dimulai
        self._epilepsy_warning = _EpilepsyWarningScreen(
            duration=6.0,
            on_complete=self._start_boot_intro,
        )
        subscribe_data_change(self._on_realtime_save_event, observer_id="uicore_state_sync")

    def _start_boot_intro(self):
        self.loading_page.start_boot_sequence(
            tasks=self._build_preload_tasks(),
            on_complete=self._on_boot_intro_finished,
        )
        self.mark_ui_dirty()

    def mark_ui_dirty(self, rect: Optional[pygame.Rect] = None):
        if rect is None:
            self._ui_dirty = True
            self._ui_dirty_rect = None
        else:
            if not self._ui_dirty:
                self._ui_dirty = True
                self._ui_dirty_rect = rect.copy()
            elif self._ui_dirty_rect is not None:
                self._ui_dirty_rect.union_ip(rect)

    def _on_realtime_save_event(self, payload: Dict[str, Any]):
        if payload.get("event") in ("active_slot_changed", "save_slot_created"):
            self.menu_renderer.on_save_data_changed()
            self.mark_ui_dirty()

    def _get_desktop_size(self) -> Tuple[int, int]:
        try:
            if hasattr(pygame.display, "get_desktop_sizes"):
                sizes = pygame.display.get_desktop_sizes()
                if sizes and sizes[0][0] > 0 and sizes[0][1] > 0:
                    return (int(sizes[0][0]), int(sizes[0][1]))
        except Exception:
            pass
        info = pygame.display.Info()
        return (
            int(info.current_w) if info.current_w > 0 else 1920,
            int(info.current_h) if info.current_h > 0 else 1080,
        )

    def _get_true_client_size(self) -> Tuple[int, int]:
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                wm_info = pygame.display.get_wm_info()
                hwnd = wm_info.get("window")
                if hwnd:
                    rect = wintypes.RECT()
                    if ctypes.windll.user32.GetClientRect(hwnd, ctypes.byref(rect)):
                        cw = int(rect.right - rect.left)
                        ch = int(rect.bottom - rect.top)
                        if cw > 0 and ch > 0:
                            return (cw, ch)
            except Exception:
                pass
        return self.screen.get_size()

    def _clamp_windowed_size(self, target_w: int, target_h: int) -> Tuple[int, int]:
        desk_w, desk_h = self._get_desktop_size()
        max_w, max_h = max(1280, int(desk_w * 0.90)), max(720, int(desk_h * 0.88))
        if target_w >= desk_w or target_h >= desk_h:
            return (min(1600, max_w), min(900, max_h))
        return (min(target_w, max_w), min(target_h, max_h))

    def _resolve_backdrop(self) -> Optional[pygame.Surface]:
        if (
            self._bg_cached_size == (self.width, self.height)
            and self.bg_image is not None
            and self._bg_gl_key is not None
        ):
            return self.bg_image
        if self._raw_bg_image is None:
            self._raw_bg_image = self.decal_mgr.get_background("MainMenu.jpg", size=None)
        if self._raw_bg_image is not None:
            sw, sh = self._raw_bg_image.get_size()
            if sw > 0 and sh > 0:
                if hasattr(self, "gl"):
                    self.gl.surface_to_texture(self._raw_bg_image, cache_key="backdrop_raw_mainmenu")
                    self._bg_gl_key = "backdrop_raw_mainmenu"
                    self._bg_gl_size = (sw, sh)
                scale = max(self.width / sw, self.height / sh)
                nw = max(self.width, int(round(sw * scale)))
                nh = max(self.height, int(round(sh * scale)))
                scaled = pygame.transform.smoothscale(self._raw_bg_image, (nw, nh))
                out = pygame.Surface((self.width, self.height))
                out.blit(
                    scaled,
                    (0, 0),
                    area=pygame.Rect((nw - self.width) // 2, (nh - self.height) // 2, self.width, self.height),
                )
                self.bg_image = out
                self._bg_cached_size = (self.width, self.height)
        return self.bg_image

    def _collect_warmup_paths(self) -> Tuple[List[str], List[str]]:
        portrait_paths: List[str] = []
        for table in ("units", "research"):
            try:
                rows = read_db(table)
                if isinstance(rows, list):
                    for row in rows:
                        if isinstance(row, dict):
                            p = resolve_portrait_path(row)
                            if p:
                                portrait_paths.append(p)
            except Exception:
                pass
        thumb_paths: List[str] = []
        for camp_info in self.menu_renderer.main_menu.campaigns_data.values():
            for sub in camp_info.get("sub_campaigns", []):
                if sub.get("image_path"):
                    thumb_paths.append(sub["image_path"])
        return portrait_paths, thumb_paths

    def _build_preload_tasks(self) -> List[LoadingTask]:
        portrait_paths, thumb_paths = self._collect_warmup_paths()
        return [
            LoadingTask(label="Loading audio and game data", fn=lambda: self.music_mgr.sync_and_reload(force=False), weight=1.0),
            LoadingTask(label="Loading the main menu", fn=self._resolve_backdrop, weight=1.5),
            LoadingTask(
                label="Loading character portraits",
                fn=lambda: AssetCache.warmup(portrait_paths=portrait_paths, thumbnail_paths=[], tmx_paths=[]),
                weight=1.5,
            ),
            LoadingTask(
                label="Loading campaign images",
                fn=lambda: AssetCache.warmup(portrait_paths=[], thumbnail_paths=thumb_paths, tmx_paths=[]),
                weight=1.0,
            ),
        ]

    def _on_boot_intro_finished(self):
        if not self._lobby_bgm_started:
            self.music_mgr.play_category("Lobby", shuffle=False)
            self._lobby_bgm_started = True
        self.menu_renderer.on_enter()
        self.mark_ui_dirty()

    def launch_campaign_session(self, campaign_item: Dict[str, Any]):
        title = str(campaign_item.get("title") or "CAMPAIGN")
        self.mark_ui_dirty()

        def _deploy_and_play_music():
            self.page_manager.switch_to("gameplay", payload={"campaign": campaign_item}, use_fade=False)
            self.music_mgr.play_for_campaign(campaign_item)
            self.mark_ui_dirty()

        tasks = [
            LoadingTask(
                label=f"Loading {title}",
                fn=_deploy_and_play_music,
                weight=2.0,
            ),
        ]
        self.loading_page.start_loading(
            tasks=tasks,
            header_title=f"Loading {title}",
        )

    def return_to_main_menu(self):
        self.music_mgr.play_category("Lobby", shuffle=False, keep_if_already_in_category=True)
        self.page_manager.switch_to("main_menu", payload={"sub_page": "Lobby"}, use_fade=True)
        self.mark_ui_dirty()

    def _set_window_surface(self, size: Tuple[int, int], flags: int) -> pygame.Surface:
        gl_flags = flags | pygame.OPENGL | pygame.DOUBLEBUF
        swap_val = 1 if self.vsync else 0
        try:
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
            pygame.display.gl_set_attribute(pygame.GL_SWAP_CONTROL, swap_val)
            return pygame.display.set_mode(size, gl_flags, vsync=swap_val)
        except TypeError:
            return pygame.display.set_mode(size, gl_flags)
        except pygame.error:
            pygame.display.gl_reset_attributes()
            try:
                return pygame.display.set_mode(size, gl_flags, vsync=swap_val)
            except TypeError:
                return pygame.display.set_mode(size, gl_flags)

    def _sync_viewport_size(self, new_w: int, new_h: int, recreate_gl: bool = False):
        w, h = max(1024, int(new_w)), max(640, int(new_h))
        self.width, self.height = w, h
        if not self.fullscreen:
            self.windowed_size = (w, h)
        self._bg_cached_size = (0, 0)
        self._bg_gl_key = None
        self.mark_ui_dirty()
        if hasattr(self, "gl"):
            if recreate_gl:
                self.gl.recreate_context(w, h)
                bind_gl_renderer(self.gl)
            else:
                self.gl.resize(w, h)
                self.gl.release_dynamic_texture("uicore_compositor_layer")
            self._ui_layer = pygame.Surface((w, h), pygame.SRCALPHA)
        self._resolve_backdrop()
        if hasattr(self, "page_manager"):
            self.page_manager.on_resize((w, h))

    def _apply_display_mode(self, initial: bool = False, preload_backdrop: bool = True):
        if self.fullscreen:
            desk_w, desk_h = self._get_desktop_size()
            os.environ["SDL_VIDEO_WINDOW_POS"] = "0,0"
            self.screen = self._set_window_surface((desk_w, desk_h), pygame.FULLSCREEN)
            os.environ.pop("SDL_VIDEO_WINDOW_POS", None)
            pygame.event.pump()
            actual_w, actual_h = self._get_true_client_size()
            self.width = actual_w if actual_w > 0 else desk_w
            self.height = actual_h if actual_h > 0 else desk_h
        else:
            safe_w, safe_h = self._clamp_windowed_size(*self.windowed_size)
            self.windowed_size = (safe_w, safe_h)
            os.environ["SDL_VIDEO_CENTERED"] = "1"
            self.screen = self._set_window_surface((safe_w, safe_h), pygame.RESIZABLE)
            os.environ.pop("SDL_VIDEO_CENTERED", None)
            pygame.event.pump()
            actual_w, actual_h = self._get_true_client_size()
            self.width = actual_w if actual_w > 0 else safe_w
            self.height = actual_h if actual_h > 0 else safe_h
        self.width, self.height = max(1024, self.width), max(640, self.height)
        self.mark_ui_dirty()
        if not initial:
            self._sync_viewport_size(self.width, self.height, recreate_gl=True)
        elif preload_backdrop:
            self._resolve_backdrop()

    def set_fullscreen(self, enabled: bool):
        enabled = bool(enabled)
        if self.fullscreen == enabled:
            return
        if enabled:
            self.windowed_size = self._clamp_windowed_size(self.width, self.height)
        self.fullscreen = enabled
        try:
            write_db("settings", sub_domain="Game", key="Fullscreen", value=self.fullscreen)
        except Exception:
            pass
        self._apply_display_mode(initial=False, preload_backdrop=True)

    def setup(self):
        if (
            not self._epilepsy_warning.is_active
            and not self.loading_page.is_active
            and not self._lobby_bgm_started
        ):
            self.music_mgr.play_category("Lobby", shuffle=False)
            self._lobby_bgm_started = True

    def _has_active_ui_tweens(self) -> bool:
        if getattr(self.tweens, "tweens", None) or getattr(self.tweens, "_tasks", None):
            return True
        if getattr(TweenService, "_active_tweens", None):
            return True
        return False

    def _check_gameplay_hud_dirty(self) -> bool:
        consume_fn = getattr(self.ingame_renderer, "consume_dirty", None)
        if callable(consume_fn):
            return bool(consume_fn())
        return bool(getattr(self.ingame_renderer, "is_dirty", False))

    def _draw_ingame_hud_only(
        self, bounds: Tuple[int, int], target: Optional[pygame.Surface] = None
    ):
        target = self._ui_layer if target is None else target
        try:
            self.ingame_renderer.draw(target, bounds, fps=self.fps_counter)
        except TypeError:
            self.ingame_renderer.draw(target, bounds)

    def on_draw(self):
        bounds = (self.width, self.height)
        self.gl.begin_frame(self.bg_color)

        # Fase Pra-Intro: Epilepsy Warning selama 6 detik
        if self._epilepsy_warning.is_active:
            self._ui_layer.fill((0, 0, 0, 0))
            self._epilepsy_warning.draw(self._ui_layer, bounds)
            layer_tex = self.gl.surface_to_texture(
                self._ui_layer,
                cache_key="uicore_compositor_layer",
                dynamic=True,
            )
            if layer_tex is not None:
                self.gl.draw_texture(layer_tex, 0, 0, self.width, self.height)
            self.gl.end_frame()
            pygame.display.flip()
            return

        active_group = self.page_manager.active_group_id
        if active_group != self._last_group_id:
            self._last_group_id = active_group
            self.mark_ui_dirty()

        loading_active = self.loading_page.is_active
        intro_fading = self.loading_page.is_intro_fading_out
        is_loading = loading_active or intro_fading

        if active_group == "main_menu":
            if self._bg_gl_key is None:
                self._resolve_backdrop()
            if self._bg_gl_key and self._bg_gl_size[0] > 0:
                bg_tex = self.gl.get_cached_texture(self._bg_gl_key)
                if bg_tex is not None:
                    uv = AssetCache.compute_aspect_fill_uv(
                        self._bg_gl_size[0],
                        self._bg_gl_size[1],
                        self.width,
                        self.height,
                        anchor_y=0.5,
                    )
                    self.gl.draw_texture(bg_tex, 0, 0, self.width, self.height, uv=uv)
            if not loading_active or intro_fading:
                self.menu_renderer.draw_backdrop_fx(self._ui_layer, bounds)

        if loading_active and not intro_fading:
            self.page_manager.draw_fade(self._ui_layer, bounds)
            self.loading_page.draw(self._ui_layer, bounds)
            self.gl.end_frame()
            pygame.display.flip()
            return

        cached_layer_tex = self.gl.has_valid_dynamic_texture("uicore_compositor_layer", bounds)

        if active_group == "gameplay" and not is_loading:
            # 1. Dunia 2.5D/3D dirender penuh di GPU setiap frame
            self.world_renderer.draw(self._ui_layer, bounds)

            # 2. Overlay HUD 2D hanya di-raster & di-upload ke GPU saat dirty / animasi aktif / heartbeat 15 Hz
            gpu_puzzle_active = self.ingame_renderer.is_gl_puzzle_active()
            gameplay_hud_dirty = self._check_gameplay_hud_dirty()
            hud_dirty = (
                cached_layer_tex is None
                or (
                    not gpu_puzzle_active
                    and (
                        self._ui_dirty
                        or self._has_active_ui_tweens()
                        or gameplay_hud_dirty
                    )
                )
                or self._ui_refresh_accum >= (1.0 / 15.0)
            )
            if hud_dirty:
                self._ui_layer.fill((0, 0, 0, 0))
                self._draw_ingame_hud_only(bounds)
                self.music_mgr.draw_now_playing(self._ui_layer, bounds, placement="gameplay")
                self.page_manager.draw_fade(self._ui_layer, bounds)
                layer_tex = self.gl.surface_to_texture(
                    self._ui_layer,
                    cache_key="uicore_compositor_layer",
                    dynamic=True,
                    dirty_rect=self._ui_dirty_rect,
                )
                self._ui_dirty = False
                self._ui_dirty_rect = None
                self._ui_refresh_accum = 0.0
            else:
                # Preserve per-frame GL HUD primitives without re-rasterizing and
                # uploading the full-size Pygame overlay every gameplay frame.
                self._hud_render_scratch.fill((0, 0, 0, 0))
                self._draw_ingame_hud_only(bounds, target=self._hud_render_scratch)
                layer_tex = cached_layer_tex
        else:
            need_full_redraw = (
                is_loading
                or cached_layer_tex is None
                or self._ui_dirty
                or self._has_active_ui_tweens()
                or self._ui_refresh_accum >= (1.0 / 30.0)
            )
            if need_full_redraw:
                self._ui_layer.fill((0, 0, 0, 0))
                self.page_manager.draw(self._ui_layer, bounds, fps=self.fps_counter, include_fade=False)
                if not loading_active:
                    placement = "gameplay" if active_group == "gameplay" else "menu"
                    self.music_mgr.draw_now_playing(self._ui_layer, bounds, placement=placement)
                self.page_manager.draw_fade(self._ui_layer, bounds)
                if loading_active:
                    self.loading_page.draw(self._ui_layer, bounds)
                layer_tex = self.gl.surface_to_texture(
                    self._ui_layer,
                    cache_key="uicore_compositor_layer",
                    dynamic=True,
                    dirty_rect=self._ui_dirty_rect,
                )
                self._ui_dirty = False
                self._ui_dirty_rect = None
                self._ui_refresh_accum = 0.0
            else:
                layer_tex = cached_layer_tex

        if layer_tex is not None:
            self.gl.draw_texture(layer_tex, 0, 0, self.width, self.height)
        self.gl.end_frame()
        pygame.display.flip()

    def run(self):
        self.setup()
        clock = pygame.time.Clock()
        running = True
        win_size_changed_evt = getattr(pygame, "WINDOWSIZECHANGED", -1)
        while running:
            dt = min(0.05, clock.tick(self.max_fps) / 1000.0)
            self._ui_refresh_accum += dt
            self.fps_counter = int(clock.get_fps())
            bounds = (self.width, self.height)
            for event in pygame.event.get():
                is_gameplay = self.page_manager.active_group_id == "gameplay"
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if not is_gameplay:
                        self.mark_ui_dirty()
                    if event.key == pygame.K_F11 or (event.key == pygame.K_RETURN and (event.mod & pygame.KMOD_ALT)):
                        self.set_fullscreen(not self.fullscreen)
                        continue
                elif event.type in (pygame.VIDEORESIZE, win_size_changed_evt):
                    target_w, target_h = self._get_true_client_size()
                    if target_w > 0 and target_h > 0 and (target_w != self.width or target_h != self.height):
                        self._sync_viewport_size(target_w, target_h, recreate_gl=False)
                    continue
                elif event.type in (
                    pygame.MOUSEBUTTONDOWN,
                    pygame.MOUSEBUTTONUP,
                    pygame.MOUSEWHEEL,
                ):
                    if not is_gameplay:
                        self.mark_ui_dirty()
                elif event.type == pygame.MOUSEMOTION:
                    if not is_gameplay and (
                        event.buttons != (0, 0, 0)
                        or self._ui_refresh_accum >= (1.0 / 30.0)
                    ):
                        self.mark_ui_dirty()

                if self._epilepsy_warning.is_active:
                    if event.type == pygame.MOUSEBUTTONDOWN:
                        self._epilepsy_warning.skip()
                        self.mark_ui_dirty()
                    continue
                if self.loading_page.is_active:
                    self.loading_page.handle_event(event, bounds)
                    continue
                if self.music_mgr.handle_overlay_event(event):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    self.mark_ui_dirty()
                    continue
                self.page_manager.handle_event(event, bounds)

            if self._epilepsy_warning.is_active:
                self._epilepsy_warning.update(dt)
            else:
                self.loading_page.update(dt)
                self.page_manager.update(dt, bounds)

            self.music_mgr.update(dt)
            TweenService.update(dt)
            self.tweens.update(dt)
            self.on_draw()

        self.music_mgr.stop(fade_ms=0)
        self.sfx_mgr.clear_cache()
        shutdown_soloud_engine()
        if hasattr(RenderCache, "clear_all"):
            RenderCache.clear_all()
        else:
            RenderCache.trim_if_needed()
        self.gl.release()
        bind_gl_renderer(None)
        pygame.quit()


UIC = UICore