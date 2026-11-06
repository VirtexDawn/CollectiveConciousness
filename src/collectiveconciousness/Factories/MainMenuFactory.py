import pygame
from typing import Callable, Optional, List, Dict
from .UIFactory import UIFactory, UIWidget
from ..Essentials.JSONManager import JSONManager
from ..Database.Database import read_db

# ==============================================================================
# CONFIGURATIONS, LAYOUT METRICS, & TEXT STRINGS (MAIN MENU)
# ==============================================================================
MAIN_MENU_CONFIG = {
    "default_campaigns_json": "src/collectiveconciousness/Factories/Custom/Campaigns.json",
    "page_spacing": 25,

    # ALL TEXTS & LABELS
    "texts": {
        "game_title": "Collective Conciousness",
        "stats_format": "Blueprint: {blueprint}  |  Diamond: {diamond}  |  Cash: {cash}",
        "select_campaign_prefix": "Select campaign - {title}",
        "default_campaign_key": "Host Game",
    },

    # TOP BAR CONFIG
    "top_bar": {
        "padding_x": 12,
        "padding_y": 6,
        "main_spacing": 15,
        "nav_spacing": 4,
        "title_font_size": 16,
        "stats_font_size": 11,
        "nav_buttons": [
            {"label": "Lobby", "page": "Lobby", "width": 50, "height": 28},
            {"label": "Profile", "page": "Profile", "width": 50, "height": 28},
            {"label": "Loadout", "page": "Loadout", "width": 55, "height": 28},
            {"label": "Research", "page": "Research", "width": 62, "height": 28},
            {"label": "Shop", "page": "Shop", "width": 48, "height": 28},
            {"label": "Settings", "page": "Settings", "width": 58, "height": 28},
        ],
    },

    # SIDE MENU CONFIG
    "side_menu": {
        "vbox_spacing": 8,
        "card_width": 210,
        "card_height": 60,
    },

    # SUB CAMPAIGN GRID CONFIG
    "sub_campaign_grid": {
        "main_vbox_spacing": 10,
        "grid_vbox_spacing": 8,
        "row_hbox_spacing": 12,
        "columns": 2,
        "card_width": 225,
        "card_height": 92,
        "header_font_size": 15,
    }
}


class UITopBarPanel(UIWidget):
    """Panel khusus sebagai background solid color untuk Top Bar."""

    def __init__(self, width: int = 0, height: int = 0, style_scope: Optional[dict] = None):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        colors_cfg = self.style_scope.get("colors", {})
        bg_color = tuple(colors_cfg.get("panel_bg", [20, 24, 30]))
        accent_cyan = tuple(colors_cfg.get("accent_cyan", [80, 200, 240]))
        border_color = (50, 62, 78)

        pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=4)
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=1, border_radius=4)
        pygame.draw.line(surface, accent_cyan, (x + 3, y), (x + w - 3, y), 2)


class MainMenuFactory:
    """Factory khusus untuk Main Menu yang membaca konfigurasi Layout & Teks terpusat."""

    def __init__(
        self,
        ui_factory: UIFactory,
        campaigns_config_path: Optional[str] = None
    ):
        self.factory = ui_factory
        self.cfg = MAIN_MENU_CONFIG
        
        json_path = campaigns_config_path or self.cfg["default_campaigns_json"]
        self.json_mgr = JSONManager(default_filepath=json_path)
        self.campaigns_data: Dict = self.json_mgr.load_config()

    def create_top_bar(
        self,
        on_nav_click: Callable[[str], None],
        blueprint_count: Optional[int] = None,
        diamond_count: Optional[int] = None,
        cash_count: Optional[int] = None,
    ) -> UIWidget:
        tb_cfg = self.cfg["top_bar"]
        txt_cfg = self.cfg["texts"]
        
        # ---------------------------------------------------------------------
        # Integrasi Database Currency (Profile.json)
        # ---------------------------------------------------------------------
        profile_data = read_db('player', sub_domain='Profile')
        if isinstance(profile_data, list) and profile_data:
            profile_data = profile_data[0]
        elif not isinstance(profile_data, dict):
            profile_data = {}

        bp = blueprint_count if blueprint_count is not None else profile_data.get("Blueprint", 0)
        dm = diamond_count if diamond_count is not None else profile_data.get("Diamond", 0)
        cs = cash_count if cash_count is not None else profile_data.get("Cash", 0)

        top_bar_hbox = self.factory.create_hbox(spacing=tb_cfg["main_spacing"])

        # Title Game dari CONFIG
        game_title = self.factory.create_label(
            text=txt_cfg["game_title"],
            font_size=tb_cfg["title_font_size"],
            color=(175, 215, 235),
            is_bold=True
        )
        self.factory.attach(top_bar_hbox, game_title)

        # Navigasi Buttons
        nav_buttons_hbox = self.factory.create_hbox(spacing=tb_cfg["nav_spacing"])
        for btn_info in tb_cfg["nav_buttons"]:
            btn_page = btn_info["page"]
            btn_widget = self.factory.create_button(
                text=btn_info["label"],
                width=btn_info["width"],
                height=btn_info["height"],
                on_click=lambda e, p=btn_page: on_nav_click(p)
            )
            self.factory.attach(nav_buttons_hbox, btn_widget)

        self.factory.attach(top_bar_hbox, nav_buttons_hbox)

        # Format Teks Currency dari Database (Blueprint, Diamond, Cash)
        stats_str = txt_cfg["stats_format"].format(blueprint=bp, diamond=dm, cash=cs)
        stats_info = self.factory.create_label(
            text=stats_str,
            font_size=tb_cfg["stats_font_size"],
            color=(245, 215, 90),
            is_bold=True
        )
        self.factory.attach(top_bar_hbox, stats_info)

        # Wrapper Panel Background
        pad_x = tb_cfg["padding_x"]
        pad_y = tb_cfg["padding_y"]
        panel_w = top_bar_hbox.width + (pad_x * 2)
        panel_h = top_bar_hbox.height + (pad_y * 2)

        top_panel = UITopBarPanel(width=panel_w, height=panel_h, style_scope=self.factory.style_scope)
        top_bar_hbox.set_position(pad_x, pad_y)
        top_panel.add(top_bar_hbox)

        return top_panel

    def create_lobby_page(
        self,
        current_sub_page: str,
        on_sub_page_change: Callable[[str], None],
        on_select_sub_campaign: Optional[Callable[[str], None]] = None,
    ) -> UIWidget:
        lobby_hbox = self.factory.create_hbox(spacing=self.cfg["page_spacing"])

        # Side Menu Cards
        side_cfg = self.cfg["side_menu"]
        side_vbox = self.factory.create_vbox(spacing=side_cfg["vbox_spacing"])

        for page_key, page_info in self.campaigns_data.items():
            card = self.factory.create_side_menu_card(
                title=page_info.get("title", page_key),
                subtitle=page_info.get("subtitle", ""),
                icon_str=page_info.get("icon", "[C]"),
                title_color=tuple(page_info.get("color", [240, 240, 240])),
                width=side_cfg["card_width"],
                height=side_cfg["card_height"],
                is_active=(current_sub_page == page_key),
                on_click=lambda e, pk=page_key: on_sub_page_change(pk)
            )
            self.factory.attach(side_vbox, card)

        self.factory.attach(lobby_hbox, side_vbox)

        # Grid Sub-Campaigns Area
        default_key = self.cfg["texts"]["default_campaign_key"]
        active_campaign_info = self.campaigns_data.get(current_sub_page, self.campaigns_data.get(default_key, {}))
        
        sub_campaign_area = self._build_campaign_grid(
            campaign_title=active_campaign_info.get("title", current_sub_page),
            sub_campaigns=active_campaign_info.get("sub_campaigns", []),
            on_select_sub_campaign=on_select_sub_campaign
        )
        self.factory.attach(lobby_hbox, sub_campaign_area)

        return lobby_hbox

    def _build_campaign_grid(
        self,
        campaign_title: str,
        sub_campaigns: List[Dict[str, str]],
        on_select_sub_campaign: Optional[Callable[[str], None]] = None,
    ) -> UIWidget:
        grid_cfg = self.cfg["sub_campaign_grid"]
        txt_cfg = self.cfg["texts"]
        
        main_vbox = self.factory.create_vbox(spacing=grid_cfg["main_vbox_spacing"])

        # Format Prefix Header dari CONFIG
        header_text = txt_cfg["select_campaign_prefix"].format(title=campaign_title)
        header_lbl = self.factory.create_label(
            text=header_text,
            font_size=grid_cfg["header_font_size"],
            color=(220, 225, 230),
            is_bold=True
        )
        self.factory.attach(main_vbox, header_lbl)

        grid_vbox = self.factory.create_vbox(spacing=grid_cfg["grid_vbox_spacing"])
        cols = grid_cfg["columns"]

        for i in range(0, len(sub_campaigns), cols):
            row_hbox = self.factory.create_hbox(spacing=grid_cfg["row_hbox_spacing"])

            for c in range(cols):
                if i + c < len(sub_campaigns):
                    item = sub_campaigns[i + c]
                    card = self.factory.create_sub_campaign_card(
                        title=item["title"],
                        difficulty=item.get("difficulty", "Medium"),
                        image_path=item.get("image_path"),
                        width=grid_cfg["card_width"],
                        height=grid_cfg["card_height"],
                        on_click=lambda e, t=item["title"]: self._on_card_click(t, on_select_sub_campaign)
                    )
                    self.factory.attach(row_hbox, card)

            self.factory.attach(grid_vbox, row_hbox)

        self.factory.attach(main_vbox, grid_vbox)
        return main_vbox

    def _on_card_click(self, campaign_title: str, callback: Optional[Callable[[str], None]]):
        print(f"[CAMPAIGN SELECTED] {campaign_title}")
        if callback:
            callback(campaign_title)