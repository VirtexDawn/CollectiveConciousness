import pygame
from typing import Optional, Tuple
from .MusicManager import MusicManager
from .SFXManager import SFXManager
from .Factories.UIFactory import UIFactory, UIAnchorLayout, UIWidget
from .Factories.MainMenuFactory import MainMenuFactory
from .Factories.SettingsFactory import SettingsFactory
from .Factories.ShopFactory import ShopFactory
from .Factories.ResearchFactory import ResearchFactory
from .Factories.LoadoutFactory import LoadoutFactory
from .Factories.ProfileFactory import ProfileFactory
from .Factories.ResearchShow import ResearchShowFactory
from .Essentials.JSONManager import JSONManager
from .Essentials.DecalManager import DecalManager
from .Database.Database import write_db, read_db


class UICore:

    def __init__(self, config_file: str = "src/collectiveconciousness/Configs.json"):
        pygame.init()
        pygame.font.init()

        db_bgm = read_db('settings', sub_domain='Sound', key='Music')
        db_sfx = read_db('settings', sub_domain='Sound', key='SFX')
        db_fullscreen = read_db('settings', sub_domain='Game', key='Fullscreen')

        bgm_vol = (float(db_bgm) / 100.0) if db_bgm is not None else 0.4
        sfx_vol = (float(db_sfx) / 100.0) if db_sfx is not None else 1.0

        self._page_cache = {}
        self.json_mgr = JSONManager(default_filepath=config_file)
        self.decal_mgr = DecalManager()

        self.ui_config = self.json_mgr.load_config()

        win_cfg = self.ui_config.get("window", {
            "width": 1024,
            "height": 600,
            "title": "Collective Consciousness",
            "bg_color": [18, 22, 28]
        })

        self.windowed_size: Tuple[int, int] = (win_cfg["width"], win_cfg["height"])
        self.width, self.height = self.windowed_size
        self.title = win_cfg["title"]
        self.bg_color = tuple(win_cfg["bg_color"])

        if db_fullscreen is not None:
            self.fullscreen = bool(db_fullscreen)
        else:
            self.fullscreen = bool(win_cfg.get("fullscreen", False))

        self.bg_image: Optional[pygame.Surface] = None

        self._apply_display_mode(rebuild=False)
        pygame.display.set_caption(self.title)

        self.music_mgr = MusicManager(default_volume=bgm_vol)
        self.sfx_mgr = SFXManager(default_volume=sfx_vol)

        style_scope = self.ui_config.get("style_scope")
        self.factory = UIFactory(sfx_mgr=self.sfx_mgr, style_scope=style_scope)

        # Inisialisasi Page Factories (Modular OOP)
        self.main_menu_factory = MainMenuFactory(ui_factory=self.factory)
        self.settings_factory = SettingsFactory(ui_factory=self.factory)
        self.shop_factory = ShopFactory(ui_factory=self.factory)
        self.research_factory = ResearchFactory(ui_factory=self.factory)
        self.loadout_factory = LoadoutFactory(ui_factory=self.factory)
        self.profile_factory = ProfileFactory(ui_factory=self.factory)
        self.research_show_factory = ResearchShowFactory(ui_factory=self.factory)

        # State menyimpan modal overlay yang aktif
        self.active_research_show_modal: Optional[UIWidget] = None

        self.root_anchor: Optional[UIAnchorLayout] = None

        # State Routing
        self.current_main_page: str = "Lobby"
        self.current_sub_page: str = "Host Game"
        self.fps_counter: int = 0
        self.version_text = "Collective Conciousness Alpha"

        self._rebuild_ui()

    def _apply_display_mode(self, rebuild: bool = True):
        """Menerapkan mode Windowed (RESIZABLE) atau Fullscreen (Native Desktop)."""
        if self.fullscreen:
            try:
                self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            except pygame.error:
                # Fallback jika driver memerlukan resolusi eksplisit
                info = pygame.display.Info()
                self.screen = pygame.display.set_mode((info.current_w, info.current_h), pygame.FULLSCREEN)
        else:
            w, h = self.windowed_size
            self.screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)

        self.width, self.height = self.screen.get_size()
        if rebuild:
            self._rebuild_ui()

    def set_fullscreen(self, enabled: bool):
        """Mengatur mode layar secara eksplisit (True = Fullscreen, False = Windowed)."""
        enabled = bool(enabled)
        if self.fullscreen == enabled:
            return

        if enabled:
            # Simpan ukuran windowed terakhir sebelum masuk fullscreen
            self.windowed_size = (self.width, self.height)

        self.fullscreen = enabled
        try:
            write_db('settings', sub_domain='Game', key='Fullscreen', value=self.fullscreen)
        except Exception:
            pass

        self._apply_display_mode(rebuild=True)

    def _rebuild_ui(self):
        """Pembersihan total & Regenerasi UI."""
        self.root_anchor = UIAnchorLayout(width=self.width, height=self.height)

        self.bg_image = self.decal_mgr.get_background(
            "MainMenu.jpg",
            size=(self.width, self.height)
        )

        # 1. Navigation Dock (Bottom Full-Screen Bar + Top Currency Strip)
        top_bar = self.main_menu_factory.create_top_bar(on_nav_click=self.switch_main_page)
        self.root_anchor.add(anchor_x="center", anchor_y="bottom", align_x=0, align_y=0, child=top_bar)

        # 2. Main Content View per Page
        if self.current_main_page == "Lobby":
            content_widget = self.main_menu_factory.create_lobby_page(
                current_sub_page=self.current_sub_page,
                on_sub_page_change=self.switch_sub_page,
                on_select_sub_campaign=self._on_select_sub_campaign,
            )
            self.root_anchor.add(anchor_x="center", anchor_y="top", align_x=0, align_y=55, child=content_widget)

        elif self.current_main_page == "Profile":
            content_widget = self.profile_factory.create_profile_page()
            self.root_anchor.add(anchor_x="center", anchor_y="center", align_x=0, align_y=-10, child=content_widget)

        elif self.current_main_page == "Loadout":
            content_widget = self.loadout_factory.create_loadout_page()
            self.root_anchor.add(anchor_x="center", anchor_y="center", align_x=0, align_y=-10, child=content_widget)

        elif self.current_main_page == "Research":
            content_widget = self.research_factory.create_research_page(on_unit_select=self._on_unit_selected_from_tree)
            self.root_anchor.add(anchor_x="center", anchor_y="center", align_x=0, align_y=-10, child=content_widget)
            if self.active_research_show_modal:
                self.root_anchor.add(
                    anchor_x="center",
                    anchor_y="center",
                    align_x=0,
                    align_y=-10,
                    child=self.active_research_show_modal
                )

        elif self.current_main_page == "Shop":
            content_widget = self.shop_factory.create_shop_page()
            self.root_anchor.add(anchor_x="center", anchor_y="center", align_x=0, align_y=-10, child=content_widget)

        elif self.current_main_page == "Settings":
            content_widget = self.settings_factory.create_settings_page(
                current_bgm_vol=self.music_mgr.volume,
                current_sfx_vol=self.sfx_mgr.volume,
                is_fullscreen=self.fullscreen,
                on_toggle_fullscreen=self.set_fullscreen,
                on_music_volume_change=self._on_change_music_volume,
                on_sfx_volume_change=self._on_change_sfx_volume,
                on_close=lambda e=None: self.switch_main_page("Lobby"),
                on_refresh=self._rebuild_ui
            )
            self.root_anchor.add(anchor_x="center", anchor_y="center", align_x=0, align_y=-10, child=content_widget)

        else:
            content_widget = self.factory.create_label("PAGE NOT FOUND", font_size=18)
            self.root_anchor.add(anchor_x="center", anchor_y="top", align_x=0, align_y=55, child=content_widget)

    def _get_or_create_page(self, page_name: str) -> UIWidget:
        """Mengambil halaman dari cache jika sudah pernah dibuat sebelumnya."""
        if page_name in self._page_cache:
            return self._page_cache[page_name]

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
                on_refresh=self._rebuild_ui
            )
        else:
            widget = self.main_menu_factory.create_lobby_page(
                current_sub_page=self.current_sub_page,
                on_sub_page_change=self.switch_sub_page,
                on_select_sub_campaign=self._on_select_sub_campaign,
            )

        self._page_cache[page_name] = widget
        return widget

    def switch_main_page(self, page_name: str):
        if self.current_main_page != page_name:
            self.current_main_page = page_name
            self.active_research_show_modal = None  # Reset modal aktif saat berpindah menu
            if page_name == "Lobby":
                self.current_sub_page = "Host Game"
            self._rebuild_ui()

    def switch_sub_page(self, sub_page_name: str):
        if self.current_sub_page != sub_page_name:
            self.current_sub_page = sub_page_name
            self._rebuild_ui()

    def _on_join_room(self, event):
        print("[ACTION] Bergabung ke Room!")

    def _on_create_room(self, event):
        print("[ACTION] Membuat Room Baru!")

    def _on_action_click(self, event):
        print("[ACTION] Tombol diklik!")

    def _on_toggle_fullscreen(self, event=None):
        """Toggle antara mode Windowed dan Fullscreen."""
        self.set_fullscreen(not self.fullscreen)

    def _on_change_music_volume(self, vol: float):
        self.music_mgr.set_volume(vol)

    def _on_change_sfx_volume(self, vol: float):
        self.sfx_mgr.set_volume(vol)

    def _on_select_sub_campaign(self, campaign_name: str):
        print(f"[ACTION] Memilih Sub-Campaign: {campaign_name}")

    def _on_unit_selected_from_tree(self, unit_data: dict):
        """Callback dipanggil saat node di Tech Tree diklik."""
        print(f"[RESEARCH] Unit diklik: {unit_data.get('name')}")
        self.active_research_show_modal = self.research_show_factory.create_research_show_page(
            unit_data=unit_data,
            on_close=self._close_research_show_modal
        )
        self._rebuild_ui()

    def _close_research_show_modal(self):
        """Callback menutup modal ResearchShow."""
        self.active_research_show_modal = None
        self._rebuild_ui()

    def setup(self):
        self.music_mgr.play("Menu")

    def _draw_overlays(self):
        font = pygame.font.SysFont("Segoe UI", 11, bold=True)

        # FPS Upper Right
        fps_surf = font.render(f"FPS {self.fps_counter}", True, (220, 220, 220))
        self.screen.blit(fps_surf, (self.width - fps_surf.get_width() - 12, 46))

        # Version Bottom Right (di atas Bottom Navigation Dock)
        ver_surf = font.render(self.version_text, True, (140, 150, 168))
        self.screen.blit(ver_surf, (self.width - ver_surf.get_width() - 14, self.height - 88))

    def on_draw(self):
        if getattr(self, 'bg_image', None):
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
                    # F11 atau Alt+Enter untuk toggle Fullscreen / Windowed
                    if event.key == pygame.K_F11 or (
                        event.key == pygame.K_RETURN and (event.mod & pygame.KMOD_ALT)
                    ):
                        self._on_toggle_fullscreen()
                        continue
                elif event.type == pygame.VIDEORESIZE:
                    if not self.fullscreen:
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