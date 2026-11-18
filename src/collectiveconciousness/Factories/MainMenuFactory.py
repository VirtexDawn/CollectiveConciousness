import pygame
from typing import Callable, Optional, List, Dict, Tuple
from .UIFactory import (
    UIFactory,
    UIWidget,
    ZZZInteractiveWidget,
    ZZZModalPanel,
    UILabel,
    ZZZ_PALETTE,
)
from ..Campaign.Reader import CampaignReader
from ..Database.Database import read_db

MAIN_MENU_CONFIG = {
    "page_spacing": 22,
    "texts": {
        "game_title": "COLLECTIVE CONCIOUSNESS",
        "select_campaign_prefix": "HDD COMMISSION  //  {title}",
        "empty_campaign_msg": "NO COMMISSIONS AVAILABLE IN THIS CHANNEL.",
    },
    "top_bar": {
        "top_strip_height": 42,
        "bottom_dock_height": 68,
        "nav_spacing": 10,
        "title_font_size": 14,
        "stats_font_size": 11,
        "nav_buttons": [
            {"label": "LOBBY", "code": "01", "page": "Lobby"},
            {"label": "PROFILE", "code": "02", "page": "Profile"},
            {"label": "LOADOUT", "code": "03", "page": "Loadout"},
            {"label": "ALMANAC", "code": "04", "page": "Research"},
            {"label": "SHOP", "code": "05", "page": "Shop"},
            {"label": "SETTINGS", "code": "06", "page": "Settings"},
        ],
    },
    "side_menu": {
        "vbox_spacing": 10,
        "card_width": 224,
        "card_height": 64,
    },
    "sub_campaign_grid": {
        "grid_vbox_spacing": 10,
        "row_hbox_spacing": 14,
        "columns": 2,
        "card_width": 236,
        "card_height": 104,
    }
}


def _to_roman(num: int) -> str:
    if not isinstance(num, int) or num <= 0:
        return "I"
    val_map = [
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    ]
    res = []
    for val, sym in val_map:
        while num >= val:
            res.append(sym)
            num -= val
    return "".join(res)


def _get_screen_size() -> Tuple[int, int]:
    surf = pygame.display.get_surface()
    return surf.get_size() if surf is not None else (1280, 720)


class ZZZBottomTabItem(ZZZInteractiveWidget):
    """Satu Item Tab penuh pada Bottom Selection Dock bergaya ZZZ."""

    def __init__(
        self,
        label_text: str,
        code_text: str,
        page_key: str,
        is_active: bool = False,
        on_click: Optional[Callable[[str], None]] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=140, height=48, on_click=on_click)
        self.page_key = page_key
        self.is_active = is_active

        self._code_lbl = UILabel(code_text, font_size=10, text_color=ZZZ_PALETTE["volt_lime"] if is_active else ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
        self._main_lbl = UILabel(label_text.upper(), font_size=13, text_color=ZZZ_PALETTE["ink_black"] if is_active else ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self.add(self._code_lbl)
        self.add(self._main_lbl)
        self.reposition_children()

    def _trigger_click(self, event: pygame.event.Event):
        if self.on_click:
            self.on_click(self.page_key)

    def _on_hover_changed(self, hovered: bool):
        self._sync_colors()

    def set_active(self, active: bool):
        if self.is_active != active:
            self.is_active = active
            self._sync_colors()

    def _sync_colors(self):
        if self.is_active:
            self._code_lbl.set_color(ZZZ_PALETTE["volt_lime"])
            self._main_lbl.set_color(ZZZ_PALETTE["ink_black"])
        elif self.hovered:
            self._code_lbl.set_color(ZZZ_PALETTE["ink_black"])
            self._main_lbl.set_color(ZZZ_PALETTE["volt_lime"])
        else:
            self._code_lbl.set_color(ZZZ_PALETTE["ink_black"])
            self._main_lbl.set_color(ZZZ_PALETTE["off_white"])

    def reposition_children(self):
        badge_w = 28
        total_w = badge_w + 8 + self._main_lbl.width
        start_x = self.x + max(10, (self.width - total_w) // 2)
        self._code_lbl.set_position(start_x + (badge_w - self._code_lbl.width) // 2, self.y + (self.height - self._code_lbl.height) // 2)
        self._main_lbl.set_position(start_x + badge_w + 8, self.y + (self.height - self._main_lbl.height) // 2)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        if self.is_active:
            bg, border, badge_bg = ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], ZZZ_PALETTE["ink_black"]
        elif self.hovered:
            bg, border, badge_bg = ZZZ_PALETTE["card_hover"], ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["volt_lime"]
        else:
            bg, border, badge_bg = ZZZ_PALETTE["card_surface"], ZZZ_PALETTE["border_rim"], ZZZ_PALETTE["text_muted"]

        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 3, w, h), border_radius=12)
        pygame.draw.rect(surface, bg, (x, y, w, h), border_radius=12)
        pygame.draw.rect(surface, border, (x, y, w, h), width=2, border_radius=12)

        if self.is_active:
            bar_w = min(44, w // 3)
            pygame.draw.rect(surface, ZZZ_PALETTE["street_orange"], (x + (w - bar_w) // 2, y - 4, bar_w, 5), border_radius=3)

        badge_w = 28
        total_w = badge_w + 8 + self._main_lbl.width
        start_x = x + max(10, (w - total_w) // 2)
        pygame.draw.rect(surface, badge_bg, (start_x, y + (h - 20) // 2, badge_w, 20), border_radius=6)


class ZZZBottomSelectionDock(UIWidget):
    """Full-Screen Bottom Selection Bar (Tab) + Top Currency Header Strip."""

    def __init__(
        self,
        nav_buttons: List[Dict],
        active_page: str,
        on_nav_click: Callable[[str], None],
        blueprint: int = 0,
        diamond: int = 0,
        cash: int = 0,
        sfx_mgr=None,
        style_scope: Optional[dict] = None
    ):
        sw, sh = _get_screen_size()
        tb_cfg = MAIN_MENU_CONFIG["top_bar"]
        self.top_h = tb_cfg["top_strip_height"]
        self.dock_h = tb_cfg["bottom_dock_height"]

        super().__init__(width=sw, height=self.dock_h, x=0, y=sh - self.dock_h)
        self.on_nav_click = on_nav_click
        self.sfx_mgr = sfx_mgr
        self.active_page = active_page
        self._last_screen_size: Tuple[int, int] = (sw, sh)

        self._game_title = UILabel(
            MAIN_MENU_CONFIG["texts"]["game_title"], font_size=tb_cfg["title_font_size"], text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope
        )
        self._currency_items = []
        for tag, val, col in [
            ("BP", blueprint, ZZZ_PALETTE["electric_cyan"]),
            ("DM", diamond, ZZZ_PALETTE["hot_coral"]),
            ("CASH", cash, ZZZ_PALETTE["volt_lime"]),
        ]:
            lbl = UILabel(f"{tag}  {val:,}", font_size=tb_cfg["stats_font_size"], text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
            self._currency_items.append([tag, col, lbl])

        self.tab_widgets: List[ZZZBottomTabItem] = []
        for btn_info in nav_buttons:
            p_key = btn_info["page"]
            tab = ZZZBottomTabItem(
                label_text=btn_info["label"],
                code_text=btn_info.get("code", "01"),
                page_key=p_key,
                is_active=(p_key.lower() == active_page.lower()),
                on_click=self._on_tab_selected,
                style_scope=style_scope
            )
            self.tab_widgets.append(tab)
            self.add(tab)

        self._relayout_full_screen(sw, sh)

    def refresh_currencies(self, blueprint: int, diamond: int, cash: int):
        vals = {"BP": blueprint, "DM": diamond, "CASH": cash}
        for item in self._currency_items:
            tag, _, lbl = item
            if tag in vals:
                lbl.set_text(f"{tag}  {vals[tag]:,}")
        self._relayout_full_screen(*_get_screen_size())

    def _on_tab_selected(self, page_key: str):
        if self.sfx_mgr:
            self.sfx_mgr.play("UIClick")
        self.set_active_page(page_key)
        if self.on_nav_click:
            self.on_nav_click(page_key)

    def set_active_page(self, page_key: str):
        self.active_page = page_key
        for tab in self.tab_widgets:
            tab.set_active(tab.page_key.lower() == page_key.lower())

    def set_position(self, x: int, y: int):
        self._relayout_full_screen(*_get_screen_size())

    def _relayout_full_screen(self, screen_w: int, screen_h: int):
        self._last_screen_size = (screen_w, screen_h)
        dock_y = screen_h - self.dock_h
        self._rect.update(0, dock_y, screen_w, self.dock_h)

        self._game_title.set_position(22, (self.top_h - self._game_title.height) // 2)
        cursor_x = screen_w - 16
        for _, _, lbl in reversed(self._currency_items):
            pill_w = lbl.width + 26
            cursor_x -= pill_w
            lbl.set_position(cursor_x + 15, (self.top_h - lbl.height) // 2)
            cursor_x -= 10

        if self.tab_widgets:
            gap = MAIN_MENU_CONFIG["top_bar"]["nav_spacing"]
            avail_w = max(200, screen_w - 32)
            count = len(self.tab_widgets)
            tab_w = (avail_w - gap * (count - 1)) // count
            for idx, tab in enumerate(self.tab_widgets):
                tab.width = tab_w
                tab.height = self.dock_h - 18
                tab.set_position(16 + idx * (tab_w + gap), dock_y + 9)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False
        cur_size = _get_screen_size()
        if cur_size != self._last_screen_size:
            self._relayout_full_screen(*cur_size)
        for tab in reversed(self.tab_widgets):
            if tab.handle_event(event):
                return True
        return False

    def draw(self, surface: pygame.Surface):
        if not self.visible:
            return
        sw, sh = surface.get_size()
        if (sw, sh) != self._last_screen_size:
            self._relayout_full_screen(sw, sh)

        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], (0, 0, sw, self.top_h))
        pygame.draw.line(surface, ZZZ_PALETTE["border_rim"], (0, self.top_h - 1), (sw, self.top_h - 1), 2)
        pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"], (12, 10, 4, self.top_h - 20), border_radius=2)
        self._game_title.draw(surface)

        for _, accent_col, lbl in self._currency_items:
            pill_x = lbl.x - 15
            pill_rect = pygame.Rect(pill_x, 7, lbl.width + 26, self.top_h - 14)
            pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], pill_rect, border_radius=14)
            pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], pill_rect, width=1, border_radius=14)
            pygame.draw.circle(surface, accent_col, (pill_x + 9, self.top_h // 2), 4)
            lbl.draw(surface)

        dock_y = sh - self.dock_h
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], (0, dock_y, sw, self.dock_h))
        pygame.draw.line(surface, ZZZ_PALETTE["volt_lime"], (0, dock_y), (sw, dock_y), 2)
        for tab in self.tab_widgets:
            tab.draw(surface)


class ZZZLobbyBoardPanel(ZZZModalPanel):
    """Kontainer Utama Halaman Lobby bergaya ZZZ HDD Commission Board."""

    def __init__(self, width: int, height: int, title_text: str, count_text: str, style_scope: Optional[dict] = None):
        super().__init__(
            width=width,
            height=height,
            title=title_text,
            badge_text=count_text,
            header_height=42,
            style_scope=style_scope
        )


class MainMenuFactory:
    def __init__(self, ui_factory: UIFactory, campaigns_dir: Optional[str] = None):
        self.factory = ui_factory
        self.cfg = MAIN_MENU_CONFIG
        self.active_page: str = "Lobby"
        self.campaign_reader = CampaignReader(campaign_dir=campaigns_dir)
        self.campaigns_data: Dict = self.campaign_reader.load_campaigns()

    def reload_campaigns(self):
        self.campaigns_data = self.campaign_reader.load_campaigns(force_reload=True)

    def _read_profile_currencies(self) -> Tuple[int, int, int]:
        profile_data = read_db("player", sub_domain="Profile")
        if isinstance(profile_data, list) and profile_data:
            profile_data = profile_data[0]
        elif not isinstance(profile_data, dict):
            profile_data = {}
        return (
            profile_data.get("Blueprint", 0),
            profile_data.get("Diamond", 0),
            profile_data.get("Cash", 0),
        )

    def create_top_bar(
        self,
        on_nav_click: Callable[[str], None],
        blueprint_count: Optional[int] = None,
        diamond_count: Optional[int] = None,
        cash_count: Optional[int] = None,
    ) -> UIWidget:
        db_bp, db_dm, db_cs = self._read_profile_currencies()
        bp = blueprint_count if blueprint_count is not None else db_bp
        dm = diamond_count if diamond_count is not None else db_dm
        cs = cash_count if cash_count is not None else db_cs

        def _wrapped_nav(page_key: str):
            self.active_page = page_key
            if on_nav_click:
                on_nav_click(page_key)

        return ZZZBottomSelectionDock(
            nav_buttons=self.cfg["top_bar"]["nav_buttons"],
            active_page=self.active_page,
            on_nav_click=_wrapped_nav,
            blueprint=bp,
            diamond=dm,
            cash=cs,
            sfx_mgr=self.factory.sfx_mgr,
            style_scope=self.factory.style_scope
        )

    def create_bottom_bar(self, on_nav_click: Callable[[str], None], **kwargs) -> UIWidget:
        return self.create_top_bar(on_nav_click=on_nav_click, **kwargs)

    def create_lobby_page(
        self,
        current_sub_page: str,
        on_sub_page_change: Callable[[str], None],
        on_select_sub_campaign: Optional[Callable[[str], None]] = None,
    ) -> UIWidget:
        lobby_hbox = self.factory.create_hbox(spacing=self.cfg["page_spacing"])
        campaign_keys = list(self.campaigns_data.keys())
        active_key = current_sub_page if current_sub_page in self.campaigns_data else (campaign_keys[0] if campaign_keys else current_sub_page)

        side_cfg = self.cfg["side_menu"]
        side_vbox = self.factory.create_vbox(spacing=side_cfg["vbox_spacing"])

        for idx, (page_key, page_info) in enumerate(self.campaigns_data.items(), start=1):
            raw_id = page_info.get("order", page_info.get("id"))
            roman_badge = _to_roman(int(raw_id)) if (isinstance(raw_id, (int, str)) and str(raw_id).isdigit() and int(raw_id) > 0) else _to_roman(idx)

            card = self.factory.create_side_menu_card(
                title=page_info.get("title", page_key),
                subtitle=page_info.get("subtitle", ""),
                icon_str=roman_badge,
                title_color=tuple(page_info.get("color", list(ZZZ_PALETTE["street_orange"]))),
                width=side_cfg["card_width"],
                height=side_cfg["card_height"],
                is_active=(active_key == page_key),
                on_click=lambda e, pk=page_key: on_sub_page_change(pk)
            )
            self.factory.attach(side_vbox, card)

        self.factory.attach(lobby_hbox, side_vbox)

        active_info = self.campaigns_data.get(active_key, {})
        grid = self._build_campaign_grid(
            campaign_title=active_info.get("title", active_key),
            sub_campaigns=active_info.get("sub_campaigns", []),
            on_select_sub_campaign=on_select_sub_campaign
        )
        self.factory.attach(lobby_hbox, grid)
        return lobby_hbox

    def _build_campaign_grid(
        self,
        campaign_title: str,
        sub_campaigns: List[Dict[str, str]],
        on_select_sub_campaign: Optional[Callable[[str], None]] = None,
    ) -> UIWidget:
        grid_cfg = self.cfg["sub_campaign_grid"]
        txt_cfg = self.cfg["texts"]
        cols, card_w, card_h = grid_cfg["columns"], grid_cfg["card_width"], grid_cfg["card_height"]
        gap_x, gap_y = grid_cfg["row_hbox_spacing"], grid_cfg["grid_vbox_spacing"]

        board_w = 36 + cols * card_w + (cols - 1) * gap_x
        rows_count = max(1, (len(sub_campaigns) + cols - 1) // cols)
        board_h = 74 + rows_count * card_h + (rows_count - 1) * gap_y

        board = ZZZLobbyBoardPanel(
            width=board_w,
            height=board_h,
            title_text=txt_cfg["select_campaign_prefix"].format(title=campaign_title),
            count_text=f"{len(sub_campaigns)} NODE{'S' if len(sub_campaigns) != 1 else ''}",
            style_scope=self.factory.style_scope
        )

        if not sub_campaigns:
            empty_lbl = self.factory.create_label(txt_cfg["empty_campaign_msg"], font_size=12, color=ZZZ_PALETTE["text_muted"], is_bold=True)
            empty_lbl.set_position(18, 64)
            board.add(empty_lbl)
            return board

        grid_vbox = self.factory.create_vbox(spacing=gap_y)
        grid_vbox.set_position(18, 56)

        for i in range(0, len(sub_campaigns), cols):
            row_hbox = self.factory.create_hbox(spacing=gap_x)
            for item in sub_campaigns[i:i + cols]:
                card = self.factory.create_sub_campaign_card(
                    title=item["title"],
                    difficulty=item.get("difficulty", "Medium"),
                    image_path=item.get("image_path"),
                    width=card_w,
                    height=card_h,
                    on_click=lambda e, sub=item: self._on_card_click(sub, on_select_sub_campaign)
                )
                self.factory.attach(row_hbox, card)
            self.factory.attach(grid_vbox, row_hbox)

        board.add(grid_vbox)
        return board

    def _on_card_click(self, sub_campaign_item: Dict, callback: Optional[Callable[[str], None]]):
        title = sub_campaign_item.get("title", "Unknown")
        print(f"[CAMPAIGN SELECTED] {title} | Difficulty: {sub_campaign_item.get('difficulty', 'Medium')}")
        if callback:
            callback(title)