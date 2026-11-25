import os
import pygame
from typing import Optional, Tuple, Dict, List, Any
from .MusicManager import MusicManager
from .SFXManager import SFXManager
from .Factories.UIFactory import (
    AssetCache,
    RenderCache,
    TweenEngine,
    TMXTacticalBackdrop,
    resolve_portrait_path,
)
from .Factories.MainMenuFactory import MainMenuFactory
from .Factories.SettingsFactory import SettingsFactory
from .Factories.ResearchFactory import AlmanacFactory
from .Factories.LoadoutFactory import LoadoutFactory
from .Factories.ProfileFactory import ProfileFactory
from .Factories.Loading import LoadingFactory, LoadingTask
from .Database.PortraitMapper import DecalManager
from .Database.Database import JSONManager, write_db, read_db, subscribe_data_change
from .Factories.CinematicEffects import CinematicBackdropFX


def _parse_bool(val: Any, default: bool = False) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes", "on")
    return default


class UICore:
    def __init__(self, config_file: str = "src/collectiveconciousness/Configs.json"):
        pygame.init()
        pygame.font.init()

        db_bgm = read_db("settings", sub_domain="Sound", key="Music")
        db_sfx = read_db("settings", sub_domain="Sound", key="SFX")
        db_fullscreen = read_db("settings", sub_domain="Game", key="Fullscreen")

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

        self._raw_bg_image: Optional[pygame.Surface] = None
        self.bg_image: Optional[pygame.Surface] = None
        self._bg_cached_size: Tuple[int, int] = (0, 0)

        self._apply_display_mode(initial=True, preload_backdrop=False)
        pygame.display.set_caption(self.title)

        self.music_mgr = MusicManager(default_volume=bgm_vol)
        self.sfx_mgr = SFXManager(default_volume=sfx_vol)
        self.tweens = TweenEngine()
        self.backdrop_fx = CinematicBackdropFX()

        self.loading_page = LoadingFactory(tweens=self.tweens, sfx_mgr=self.sfx_mgr, intro_duration=5.2)
        self.main_menu = MainMenuFactory(tweens=self.tweens, sfx_mgr=self.sfx_mgr)
        self.settings_page = SettingsFactory(tweens=self.tweens, sfx_mgr=self.sfx_mgr)
        self.almanac_page = AlmanacFactory(tweens=self.tweens, sfx_mgr=self.sfx_mgr)
        self.loadout_page = LoadoutFactory(tweens=self.tweens, sfx_mgr=self.sfx_mgr)
        self.profile_page = ProfileFactory(tweens=self.tweens, sfx_mgr=self.sfx_mgr)

        self.current_main_page: str = "Lobby"
        self.current_sub_page: str = self._resolve_default_sub_page()
        self.fps_counter: int = 0
        self._page_enter_offset: float = 0.0
        self._lobby_bgm_started: bool = False

        # Jalankan Preload bertahap -> Intro Ace of Diamonds -> Main Menu
        self.loading_page.start_boot_sequence(
            tasks=self._build_preload_tasks(),
            on_complete=self._on_boot_intro_finished,
        )
        subscribe_data_change(self._on_realtime_save_event, observer_id="uicore_state_sync")

    def _resolve_default_sub_page(self) -> str:
        keys = list(self.main_menu.campaigns_data.keys())
        if "Host Game" in keys:
            return "Host Game"
        return keys[0] if keys else "Host Game"

    def _on_realtime_save_event(self, payload: Dict[str, Any]):
        if payload.get("event") in ("active_slot_changed", "save_slot_created"):
            self.main_menu.refresh_currencies()
            self.loadout_page.invalidate_cache()
            self.profile_page.invalidate_cache()

    def _clamp_windowed_size(self, target_w: int, target_h: int) -> Tuple[int, int]:
        info = pygame.display.Info()
        desk_w = info.current_w if info.current_w > 0 else 1920
        desk_h = info.current_h if info.current_h > 0 else 1080
        max_w, max_h = max(1280, int(desk_w * 0.90)), max(720, int(desk_h * 0.88))
        if target_w >= desk_w or target_h >= desk_h:
            return (min(1600, max_w), min(900, max_h))
        return (min(target_w, max_w), min(target_h, max_h))

    def _resolve_backdrop(self) -> Optional[pygame.Surface]:
        if self._bg_cached_size == (self.width, self.height) and self.bg_image is not None:
            return self.bg_image

        tmx_candidate = os.path.join("src", "collectiveconciousness", "Assets", "Maps", "MainMenu.tmx")
        tmx_surf = TMXTacticalBackdrop.render_tmx_surface(tmx_candidate, self.width, self.height)
        if tmx_surf is not None:
            self.bg_image = tmx_surf
            self._bg_cached_size = (self.width, self.height)
            return self.bg_image

        if self._raw_bg_image is None:
            self._raw_bg_image = self.decal_mgr.get_background("MainMenu.jpg", size=None)

        if self._raw_bg_image is not None:
            sw, sh = self._raw_bg_image.get_size()
            if sw > 0 and sh > 0:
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

    def _collect_warmup_paths(self) -> Tuple[List[str], List[str], List[str]]:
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

        thumb_paths, tmx_paths = [], []
        for camp_info in self.main_menu.campaigns_data.values():
            for sub in camp_info.get("sub_campaigns", []):
                if sub.get("image_path"):
                    thumb_paths.append(sub["image_path"])
                if sub.get("tmx_path"):
                    tmx_paths.append(sub["tmx_path"])

        return portrait_paths, thumb_paths, tmx_paths

    def _build_preload_tasks(self) -> List[LoadingTask]:
        portrait_paths, thumb_paths, tmx_paths = self._collect_warmup_paths()
        return [
            LoadingTask(
                label="COMPILING TACTICAL BACKDROP",
                fn=self._resolve_backdrop,
                weight=1.5,
            ),
            LoadingTask(
                label="CACHING OPERATIVE PORTRAITS",
                fn=lambda: AssetCache.warmup(portrait_paths=portrait_paths, thumbnail_paths=[], tmx_paths=[]),
                weight=1.5,
            ),
            LoadingTask(
                label="INDEXING CAMPAIGN SECTORS",
                fn=lambda: AssetCache.warmup(portrait_paths=[], thumbnail_paths=thumb_paths, tmx_paths=[]),
                weight=1.0,
            ),
            LoadingTask(
                label="LOADING TACTICAL TMX MAPS",
                fn=lambda: AssetCache.warmup(portrait_paths=[], thumbnail_paths=[], tmx_paths=tmx_paths),
                weight=1.5,
            ),
        ]

    def _warmup_assets(self):
        portrait_paths, thumb_paths, tmx_paths = self._collect_warmup_paths()
        AssetCache.warmup(portrait_paths=portrait_paths, thumbnail_paths=thumb_paths, tmx_paths=tmx_paths)

    def _on_boot_intro_finished(self):
        """Dipanggil otomatis tepat setelah Intro Ace of Diamonds selesai."""
        if not self._lobby_bgm_started:
            self.music_mgr.play("Novo")
            self._lobby_bgm_started = True
        self._page_enter_offset = 12.0
        self.tweens.tween_value(
            "page_slide",
            12.0,
            0.0,
            lambda v: setattr(self, "_page_enter_offset", v),
            duration=0.22,
            ease="easeOutCubic",
        )

    def _apply_display_mode(self, initial: bool = False, preload_backdrop: bool = True):
        if self.fullscreen:
            try:
                self.screen = pygame.display.set_mode((1920, 1080), pygame.FULLSCREEN)
            except pygame.error:
                self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            safe_w, safe_h = self._clamp_windowed_size(*self.windowed_size)
            self.windowed_size = (safe_w, safe_h)
            self.screen = pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)

        self.width, self.height = self.screen.get_size()
        if preload_backdrop:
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

    def switch_main_page(self, page_name: str):
        if page_name == "Shop":
            self.loadout_page.set_sub_mode("SHOP")
            page_name = "Loadout"

        if self.current_main_page == page_name:
            return

        self.current_main_page = page_name
        if page_name == "Lobby" and self.current_sub_page not in self.main_menu.campaigns_data:
            self.current_sub_page = self._resolve_default_sub_page()
        elif page_name == "Loadout":
            self.loadout_page.invalidate_cache()

        self.main_menu.set_active_page(page_name)
        self._page_enter_offset = 14.0
        self.tweens.tween_value(
            "page_slide",
            14.0,
            0.0,
            lambda v: setattr(self, "_page_enter_offset", v),
            duration=0.18,
            ease="easeOutCubic",
        )

    def switch_sub_page(self, sub_page_name: str):
        if self.current_sub_page != sub_page_name:
            self.current_sub_page = sub_page_name
            self.main_menu.trigger_channel_transition()

    def _on_select_sub_campaign(self, campaign_item: Dict[str, Any]):
        title = campaign_item.get("title", "Unknown")
        print(f"[ACTION] Memilih Sub-Campaign: {title}")

    def _handle_active_page_event(self, event: pygame.event.Event) -> bool:
        bounds = (self.width, self.height)
        if self.current_main_page == "Lobby":
            return self.main_menu.handle_lobby_event(
                event,
                bounds,
                current_sub_page=self.current_sub_page,
                on_sub_page_change=self.switch_sub_page,
                on_select_sub_campaign=self._on_select_sub_campaign,
                on_open_loadout=lambda u_key=None: (
                    self.loadout_page.select_operative(u_key) if u_key else None,
                    self.switch_main_page("Loadout"),
                ),
            )
        if self.current_main_page == "Loadout":
            return self.loadout_page.handle_event(event, bounds)
        if self.current_main_page == "Research":
            return self.almanac_page.handle_event(event, bounds)
        if self.current_main_page == "Profile":
            return self.profile_page.handle_event(event, bounds)
        if self.current_main_page == "Settings":
            return self.settings_page.handle_event(
                event,
                bounds,
                current_bgm_vol=self.music_mgr.volume,
                current_sfx_vol=self.sfx_mgr.volume,
                is_fullscreen=self.fullscreen,
                on_toggle_fullscreen=self.set_fullscreen,
                on_music_volume_change=self.music_mgr.set_volume,
                on_sfx_volume_change=self.sfx_mgr.set_volume,
                on_close=lambda: self.switch_main_page("Lobby"),
            )
        return False

    def setup(self):
        # BGM utama diputar setelah Preload & Intro Ace of Diamonds selesai
        if not self.loading_page.is_active and not self._lobby_bgm_started:
            self.music_mgr.play("Novo")
            self._lobby_bgm_started = True

    def _draw_main_shell(self):
        if self.bg_image is not None:
            self.screen.blit(self.bg_image, (0, 0))
        else:
            self.screen.fill(self.bg_color)

        bounds = (self.width, self.height)
        fx_intensity = 1.0 if self.current_main_page == "Lobby" else 0.35
        self.backdrop_fx.draw(self.screen, bounds, intensity=fx_intensity)

        y_off = int(round(self._page_enter_offset))

        if self.current_main_page == "Lobby":
            self.main_menu.draw_lobby(
                self.screen,
                bounds,
                current_sub_page=self.current_sub_page,
                y_offset=y_off,
            )
        elif self.current_main_page == "Loadout":
            self.loadout_page.draw(self.screen, bounds, y_offset=y_off)
        elif self.current_main_page == "Research":
            self.almanac_page.draw(self.screen, bounds, y_offset=y_off)
        elif self.current_main_page == "Profile":
            self.profile_page.draw(self.screen, bounds, y_offset=y_off)
        elif self.current_main_page == "Settings":
            self.settings_page.draw(
                self.screen,
                bounds,
                current_bgm_vol=self.music_mgr.volume,
                current_sfx_vol=self.sfx_mgr.volume,
                is_fullscreen=self.fullscreen,
                y_offset=y_off,
            )

        self.main_menu.draw_chrome(self.screen, bounds, fps=self.fps_counter)

    def on_draw(self):
        bounds = (self.width, self.height)

        if self.loading_page.is_active:
            # Saat fase fade-out di akhir intro, render Main Menu di belakangnya agar transisi mulus
            if self.loading_page.is_intro_fading_out:
                self._draw_main_shell()
            self.loading_page.draw(self.screen, bounds)
            return

        self._draw_main_shell()

    def run(self):
        self.setup()
        clock = pygame.time.Clock()
        running = True

        while running:
            dt = min(0.05, clock.tick(60) / 1000.0)
            self.fps_counter = int(clock.get_fps())

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_F11 or (event.key == pygame.K_RETURN and (event.mod & pygame.KMOD_ALT)):
                        self.set_fullscreen(not self.fullscreen)
                        continue
                elif event.type == pygame.VIDEORESIZE and not self.fullscreen:
                    self.width, self.height = max(1024, event.w), max(640, event.h)
                    self.windowed_size = (self.width, self.height)
                    self.screen = pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)
                    self._resolve_backdrop()
                    continue

                if self.loading_page.is_active:
                    self.loading_page.handle_event(event, (self.width, self.height))
                    continue

                if event.type == pygame.KEYDOWN:
                    if self.profile_page._editing_slot is None:
                        if event.key == pygame.K_q:
                            if self.sfx_mgr:
                                self.sfx_mgr.play("UIClick")
                            self.switch_main_page(self.main_menu.cycle_page(-1))
                            continue
                        if event.key == pygame.K_e:
                            if self.sfx_mgr:
                                self.sfx_mgr.play("UIClick")
                            self.switch_main_page(self.main_menu.cycle_page(1))
                            continue
                    if event.key == pygame.K_ESCAPE and self.current_main_page != "Lobby":
                        if not self._handle_active_page_event(event):
                            self.switch_main_page("Lobby")
                        continue

                if self.main_menu.handle_chrome_event(event, (self.width, self.height), on_nav_click=self.switch_main_page):
                    continue

                self._handle_active_page_event(event)

            self.loading_page.update(dt)
            self.backdrop_fx.update(dt, (self.width, self.height))
            self.loading_page.update(dt)
            self.tweens.update(dt)
            self.tweens.update(dt)
            self.on_draw()
            pygame.display.flip()

        RenderCache.trim_if_needed()
        pygame.quit()


UIC = UICore