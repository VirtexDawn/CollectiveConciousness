import os
import pygame
from typing import Optional, Tuple, Dict, List, Any
from .MusicManager import MusicManager, get_music_manager, shutdown_soloud_engine
from .SFXManager import SFXManager, get_sfx_manager
from .Factories.UIFactory import (
    AssetCache,
    RenderCache,
    TweenEngine,
    TMXTacticalBackdrop,
    resolve_portrait_path,
)
from .Factories.Loading import LoadingFactory, LoadingTask
from .Factories.TweenService import TweenService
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

apply_dgpu_driver_hints()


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

        # Shared Context untuk seluruh Renderer Group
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

        # Inisialisasi Paging System & 3 Renderer Group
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

        # Jalankan Preload bertahap -> Intro Ace of Diamonds -> Main Menu
        self.loading_page.start_boot_sequence(
            tasks=self._build_preload_tasks(),
            on_complete=self._on_boot_intro_finished,
        )
        subscribe_data_change(self._on_realtime_save_event, observer_id="uicore_state_sync")

    def _on_realtime_save_event(self, payload: Dict[str, Any]):
        if payload.get("event") in ("active_slot_changed", "save_slot_created"):
            self.menu_renderer.on_save_data_changed()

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
        for camp_info in self.menu_renderer.main_menu.campaigns_data.values():
            for sub in camp_info.get("sub_campaigns", []):
                if sub.get("image_path"):
                    thumb_paths.append(sub["image_path"])
                if sub.get("tmx_path"):
                    tmx_paths.append(sub["tmx_path"])

        return portrait_paths, thumb_paths, tmx_paths

    def _build_preload_tasks(self) -> List[LoadingTask]:
        portrait_paths, thumb_paths, tmx_paths = self._collect_warmup_paths()
        return [
            LoadingTask(label="SYNCING AUDIO & DATABASE INDEX", fn=lambda: self.music_mgr.sync_and_reload(force=False), weight=1.0),
            LoadingTask(label="COMPILING TACTICAL BACKDROP", fn=self._resolve_backdrop, weight=1.5),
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

    def _on_boot_intro_finished(self):
        if not self._lobby_bgm_started:
            self.music_mgr.play_category("Lobby", shuffle=False)
            self._lobby_bgm_started = True
        self.menu_renderer.on_enter()

    def launch_campaign_session(self, campaign_item: Dict[str, Any]):
        """Berpindah dari MainMenuRenderer -> Loading Screen -> GameplayPageGroup (World + Ingame UI)."""
        title = str(campaign_item.get("title") or "SECTOR").upper()

        def _deploy_and_play_music():
            self.page_manager.switch_to("gameplay", payload={"campaign": campaign_item}, use_fade=False)
            self.music_mgr.play_for_campaign(campaign_item)

        tasks = [
            LoadingTask(
                label=f"CONSTRUCTING 2.5D WORLD // {title}",
                fn=_deploy_and_play_music,
                weight=2.0,
            ),
        ]
        self.loading_page.start_loading(
            tasks=tasks,
            header_title=f"DEPLOYING // {title}",
        )

    def return_to_main_menu(self):
        """Kembali dari Gameplay (World + Ingame UI) ke MainMenuRenderer dengan transisi halus."""
        self.music_mgr.play_category("Lobby", shuffle=False, keep_if_already_in_category=True)
        self.page_manager.switch_to("main_menu", payload={"sub_page": "Lobby"}, use_fade=True)

    def _set_window_surface(self, size: Tuple[int, int], flags: int) -> pygame.Surface:
        try:
            return pygame.display.set_mode(size, flags | pygame.DOUBLEBUF)
        except pygame.error:
            return pygame.display.set_mode(size, flags)

    def _apply_display_mode(self, initial: bool = False, preload_backdrop: bool = True):
        if self.fullscreen:
            try:
                self.screen = self._set_window_surface((1920, 1080), pygame.FULLSCREEN)
            except pygame.error:
                self.screen = self._set_window_surface((0, 0), pygame.FULLSCREEN)
        else:
            safe_w, safe_h = self._clamp_windowed_size(*self.windowed_size)
            self.windowed_size = (safe_w, safe_h)
            self.screen = self._set_window_surface(self.windowed_size, pygame.RESIZABLE)

        self.width, self.height = self.screen.get_size()
        if preload_backdrop:
            self._resolve_backdrop()
        if hasattr(self, "page_manager"):
            self.page_manager.on_resize((self.width, self.height))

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
        if not self.loading_page.is_active and not self._lobby_bgm_started:
            self.music_mgr.play_category("Lobby", shuffle=False)
            self._lobby_bgm_started = True

    def on_draw(self):
        bounds = (self.width, self.height)

        if self.loading_page.is_active:
            if self.loading_page.is_intro_fading_out:
                self.page_manager.draw(self.screen, bounds, fps=self.fps_counter)
            self.loading_page.draw(self.screen, bounds)
            return

        self.page_manager.draw(self.screen, bounds, fps=self.fps_counter)
        placement = "gameplay" if self.page_manager.active_group_id == "gameplay" else "menu"
        self.music_mgr.draw_now_playing(self.screen, bounds, placement=placement)

    def run(self):
        self.setup()
        clock = pygame.time.Clock()
        running = True

        while running:
            dt = min(0.05, clock.tick(60) / 1000.0)
            self.fps_counter = int(clock.get_fps())
            bounds = (self.width, self.height)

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
                    self.screen = self._set_window_surface(self.windowed_size, pygame.RESIZABLE)
                    self._resolve_backdrop()
                    self.page_manager.on_resize((self.width, self.height))
                    continue

                if self.loading_page.is_active:
                    self.loading_page.handle_event(event, bounds)
                    continue

                if self.music_mgr.handle_overlay_event(event):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    continue

                self.page_manager.handle_event(event, bounds)

            self.loading_page.update(dt)
            self.page_manager.update(dt, bounds)
            self.music_mgr.update(dt)
            TweenService.update(dt)
            self.tweens.update(dt)
            self.on_draw()
            pygame.display.flip()

        RenderCache.trim_if_needed()
        self.music_mgr.stop(fade_ms=0)
        self.sfx_mgr.clear_cache()
        shutdown_soloud_engine()
        RenderCache.trim_if_needed()
        pygame.quit()


UIC = UICore