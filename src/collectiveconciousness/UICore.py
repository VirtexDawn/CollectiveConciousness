import pygame
from typing import Optional, Tuple, Dict, List, Any
from .MusicManager import MusicManager
from .SFXManager import SFXManager
from .Factories.UIFactory import (
    UIFactory,
    UIAssetCache,
    UIAnchorLayout,
    UIWidget,
    ZZZ_PALETTE,
    resolve_portrait_path,
)
from .Factories.MainMenuFactory import MainMenuFactory
from .Factories.SettingsFactory import SettingsFactory
from .Factories.ShopFactory import ShopFactory, SHOP_CONFIG, RANK_THEMES, DEFAULT_SHOP_CHARACTERS
from .Factories.ResearchFactory import ResearchFactory
from .Factories.LoadoutFactory import LoadoutFactory, DEFAULT_LOADOUT_UNITS
from .Factories.ProfileFactory import ProfileFactory
from .Factories.ResearchShow import ResearchShowFactory
from .Essentials.JSONManager import JSONManager
from .Essentials.DecalManager import DecalManager
from .Database.Database import write_db, read_db, UnitConstruct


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

        self._page_cache: Dict[str, UIWidget] = {}
        self._lobby_subpage_cache: Dict[str, UIWidget] = {}
        self.json_mgr = JSONManager(default_filepath=config_file)
        self.decal_mgr = DecalManager()
        self.ui_config = self.json_mgr.load_config()

        win_cfg = self.ui_config.get("window", {
            "width": 1600,
            "height": 900,
            "title": "Collective Consciousness",
            "bg_color": [18, 22, 28],
            "fullscreen": False,
        })

        # Pastikan ukuran windowed tidak menyamai/melebihi resolusi desktop agar tidak auto-maximize
        req_w = int(win_cfg.get("width", 1600))
        req_h = int(win_cfg.get("height", 900))
        self.windowed_size: Tuple[int, int] = self._clamp_windowed_size(req_w, req_h)
        self.width, self.height = self.windowed_size
        self.title = win_cfg.get("title", "Collective Consciousness")
        self.bg_color = tuple(win_cfg.get("bg_color", [18, 22, 28]))

        # Default strictly Windowed (False) kecuali eksplisit True di DB/Config
        if db_fullscreen is not None:
            self.fullscreen = _parse_bool(db_fullscreen, default=False)
        else:
            self.fullscreen = _parse_bool(win_cfg.get("fullscreen", False), default=False)

        self.bg_image: Optional[pygame.Surface] = None

        self._apply_display_mode(rebuild=False)
        pygame.display.set_caption(self.title)

        self.music_mgr = MusicManager(default_volume=bgm_vol)
        self.sfx_mgr = SFXManager(default_volume=sfx_vol)

        style_scope = self.ui_config.get("style_scope")
        self.factory = UIFactory(sfx_mgr=self.sfx_mgr, style_scope=style_scope)

        # Page Factories
        self.main_menu_factory = MainMenuFactory(ui_factory=self.factory)
        self.settings_factory = SettingsFactory(ui_factory=self.factory)
        self.shop_factory = ShopFactory(ui_factory=self.factory)
        self.research_factory = ResearchFactory(ui_factory=self.factory)
        self.loadout_factory = LoadoutFactory(ui_factory=self.factory)
        self.profile_factory = ProfileFactory(ui_factory=self.factory)
        self.research_show_factory = ResearchShowFactory(ui_factory=self.factory)

        # Overlay Font & Static Surface Cache
        self._overlay_font = UIAssetCache.get_font("Segoe UI", 14, True)
        self.version_text = "Collective Conciousness Alpha"
        self._version_surf = self._overlay_font.render(self.version_text, True, (176, 182, 196))
        self._last_fps_drawn = -1
        self._fps_surf = self._overlay_font.render("FPS 0", True, (240, 240, 235))

        # State Routing
        self.active_research_show_modal: Optional[UIWidget] = None
        self.root_anchor: Optional[UIAnchorLayout] = None
        self.current_main_page: str = "Lobby"
        self.current_sub_page: str = "Host Game"
        self.fps_counter: int = 0

        # Persistent Top/Bottom HUD Dock
        self._nav_dock = self.main_menu_factory.create_top_bar(on_nav_click=self.switch_main_page)

        self._warmup_startup()
        self._rebuild_ui()

    def _clamp_windowed_size(self, target_w: int, target_h: int) -> Tuple[int, int]:
        """Membatasi ukuran window agar muat di dalam desktop (menyisakan ruang titlebar & taskbar)."""
        info = pygame.display.Info()
        desk_w = info.current_w if info.current_w > 0 else 1920
        desk_h = info.current_h if info.current_h > 0 else 1080
        max_w = max(1280, int(desk_w * 0.90))
        max_h = max(720, int(desk_h * 0.88))
        if target_w >= desk_w or target_h >= desk_h:
            return (min(1600, max_w), min(900, max_h))
        return (min(target_w, max_w), min(target_h, max_h))

    def _collect_startup_asset_paths(self) -> Tuple[List[str], List[str]]:
        portrait_paths: List[str] = [self.profile_factory.avatar_path]

        for unit_name in DEFAULT_LOADOUT_UNITS:
            u_dict = UnitConstruct(unit_name) if unit_name else None
            p = resolve_portrait_path(u_dict if isinstance(u_dict, dict) else {"Name": unit_name})
            if p:
                portrait_paths.append(p)

        for char_item in DEFAULT_SHOP_CHARACTERS:
            p = resolve_portrait_path(char_item)
            if p:
                portrait_paths.append(p)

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
        for camp_info in self.main_menu_factory.campaigns_data.values():
            for sub in camp_info.get("sub_campaigns", []):
                if sub.get("image_path"):
                    thumb_paths.append(sub["image_path"])

        return portrait_paths, thumb_paths

    def _warmup_startup(self):
        portrait_paths, thumb_paths = self._collect_startup_asset_paths()

        grad_specs = [
            (SHOP_CONFIG["slice_width"], SHOP_CONFIG["slice_height"], t["top"], t["mid"], t["bot"], t["dot"])
            for t in RANK_THEMES.values()
        ]
        stripe_specs = [
            (1236, 68, ZZZ_PALETTE["card_surface"], (25, 27, 34), 10, 10, 14),
            (1356, 68, ZZZ_PALETTE["card_surface"], (25, 27, 34), 10, 10, 14),
            (1376, 66, ZZZ_PALETTE["card_surface"], (25, 27, 34), 10, 10, 14),
            (1216, 66, ZZZ_PALETTE["card_surface"], (25, 27, 34), 10, 10, 14),
            (836, 52, ZZZ_PALETTE["card_surface"], (25, 27, 34), 10, 10, 14),
            (756, 58, ZZZ_PALETTE["card_surface"], (25, 27, 34), 10, 10, 14),
        ]

        self.factory.warmup_cache(
            portrait_paths=portrait_paths,
            thumbnail_paths=thumb_paths,
            gradient_specs=grad_specs,
            stripe_specs=stripe_specs,
        )

        for sub_key in self.main_menu_factory.campaigns_data.keys():
            self._lobby_subpage_cache[sub_key] = self.main_menu_factory.create_lobby_page(
                current_sub_page=sub_key,
                on_sub_page_change=self.switch_sub_page,
                on_select_sub_campaign=self._on_select_sub_campaign,
            )

        for page_name in ("Profile", "Loadout", "Research", "Shop", "Settings"):
            self._get_or_create_page(page_name)

    def _apply_display_mode(self, rebuild: bool = True):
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
        if rebuild:
            self._rebuild_ui()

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
        self._page_cache.pop("Settings", None)
        self._apply_display_mode(rebuild=True)

    def _get_or_create_page(self, page_name: str) -> UIWidget:
        if page_name == "Lobby":
            if self.current_sub_page not in self._lobby_subpage_cache:
                self._lobby_subpage_cache[self.current_sub_page] = self.main_menu_factory.create_lobby_page(
                    current_sub_page=self.current_sub_page,
                    on_sub_page_change=self.switch_sub_page,
                    on_select_sub_campaign=self._on_select_sub_campaign,
                )
            return self._lobby_subpage_cache[self.current_sub_page]

        if page_name in self._page_cache:
            cached = self._page_cache[page_name]
            if page_name == "Shop" and hasattr(cached, "refresh_wallet"):
                cached.refresh_wallet()
            return cached

        if page_name == "Profile":
            widget = self.profile_factory.create_profile_page()
        elif page_name == "Loadout":
            widget = self.loadout_factory.create_loadout_page()
        elif page_name == "Research":
            widget = self.research_factory.create_research_page(on_unit_select=self._on_unit_selected_from_tree)
        elif page_name == "Shop":
            widget = self.shop_factory.create_shop_page()
        elif page_name == "Settings":
            widget = self.settings_factory.create_settings_page(
                current_bgm_vol=self.music_mgr.volume,
                current_sfx_vol=self.sfx_mgr.volume,
                is_fullscreen=self.fullscreen,
                on_toggle_fullscreen=self.set_fullscreen,
                on_music_volume_change=self._on_change_music_volume,
                on_sfx_volume_change=self._on_change_sfx_volume,
                on_close=lambda e=None: self.switch_main_page("Lobby"),
                on_refresh=self._refresh_settings_page,
            )
        else:
            widget = self.factory.create_label("PAGE NOT FOUND", font_size=22)

        self._page_cache[page_name] = widget
        return widget

    def _refresh_settings_page(self):
        self._page_cache.pop("Settings", None)
        self._rebuild_ui()

    def _rebuild_ui(self):
        self.root_anchor = UIAnchorLayout(width=self.width, height=self.height)
        self.bg_image = self.decal_mgr.get_background("MainMenu.jpg", size=(self.width, self.height))

        bp, dm, cs = self.main_menu_factory._read_profile_currencies()
        self._nav_dock.refresh_currencies(bp, dm, cs)
        self._nav_dock.set_active_page(self.current_main_page)
        self.root_anchor.add(anchor_x="center", anchor_y="bottom", align_x=0, align_y=0, child=self._nav_dock)

        content_widget = self._get_or_create_page(self.current_main_page)
        if self.current_main_page == "Lobby":
            self.root_anchor.add(anchor_x="center", anchor_y="top", align_x=0, align_y=76, child=content_widget)
        else:
            self.root_anchor.add(anchor_x="center", anchor_y="center", align_x=0, align_y=-14, child=content_widget)

        if self.current_main_page == "Research" and self.active_research_show_modal:
            self.root_anchor.add(anchor_x="center", anchor_y="center", align_x=0, align_y=-14, child=self.active_research_show_modal)

    def switch_main_page(self, page_name: str):
        if self.current_main_page != page_name:
            self.current_main_page = page_name
            self.active_research_show_modal = None
            if page_name == "Lobby" and self.current_sub_page not in self.main_menu_factory.campaigns_data:
                self.current_sub_page = "Host Game"
            self._rebuild_ui()

    def switch_sub_page(self, sub_page_name: str):
        if self.current_sub_page != sub_page_name:
            self.current_sub_page = sub_page_name
            self._rebuild_ui()

    def _on_toggle_fullscreen(self, event=None):
        self.set_fullscreen(not self.fullscreen)

    def _on_change_music_volume(self, vol: float):
        self.music_mgr.set_volume(vol)

    def _on_change_sfx_volume(self, vol: float):
        self.sfx_mgr.set_volume(vol)

    def _on_select_sub_campaign(self, campaign_name: str):
        print(f"[ACTION] Memilih Sub-Campaign: {campaign_name}")

    def _on_unit_selected_from_tree(self, unit_data: dict):
        self.active_research_show_modal = self.research_show_factory.create_research_show_page(
            unit_data=unit_data,
            on_close=self._close_research_show_modal,
        )
        self._rebuild_ui()

    def _close_research_show_modal(self):
        self.active_research_show_modal = None
        self._rebuild_ui()

    def setup(self):
        self.music_mgr.play("Menu")

    def _draw_overlays(self):
        if self.fps_counter != self._last_fps_drawn:
            self._last_fps_drawn = self.fps_counter
            self._fps_surf = self._overlay_font.render(f"FPS {self.fps_counter}", True, (240, 240, 235))

        self.screen.blit(self._fps_surf, (self.width - self._fps_surf.get_width() - 20, 62))
        self.screen.blit(self._version_surf, (self.width - self._version_surf.get_width() - 22, self.height - 110))

    def on_draw(self):
        if getattr(self, "bg_image", None):
            self.screen.blit(self.bg_image, (0, 0))
        else:
            self.screen.fill(self.bg_color)

        if self.root_anchor:
            self.root_anchor.draw(self.screen)
        self._draw_overlays()

    def run(self):
        self.setup()
        clock = pygame.time.Clock()
        running = True

        while running:
            dt = clock.tick(60) / 1000.0
            self.fps_counter = int(clock.get_fps())

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_F11 or (event.key == pygame.K_RETURN and (event.mod & pygame.KMOD_ALT)):
                        self._on_toggle_fullscreen()
                        continue
                elif event.type == pygame.VIDEORESIZE and not self.fullscreen:
                    self.width, self.height = event.w, event.h
                    self.windowed_size = (self.width, self.height)
                    self._rebuild_ui()

                if self.root_anchor:
                    self.root_anchor.handle_event(event)

            if self.root_anchor:
                self.root_anchor.update(dt)

            self.on_draw()
            pygame.display.flip()

        pygame.quit()


UIC = UICore