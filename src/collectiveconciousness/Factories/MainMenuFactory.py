import pygame
from typing import Callable, Optional, List, Dict, Tuple
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    ZZZ_PALETTE,
    draw_diagonal_stripes,
    draw_zzz_box,
    draw_skew_tag,
)
from ..Campaign.Reader import CampaignReader
from ..Database.Database import read_db

# ==============================================================================
# CONFIGURATIONS, LAYOUT METRICS, & TEXT STRINGS (MAIN MENU - ZZZ EDITION)
# ==============================================================================
MAIN_MENU_CONFIG = {
    "page_spacing": 22,

    "texts": {
        "game_title": "COLLECTIVE CONCIOUSNESS",
        "select_campaign_prefix": "HDD COMMISSION  //  {title}",
        "empty_campaign_msg": "NO COMMISSIONS AVAILABLE IN THIS CHANNEL.",
    },

    # BOTTOM FULL-WIDTH SELECTION DOCK & TOP CURRENCY HEADER CONFIG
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

    # SIDE MENU CONFIG (CHANNEL / SECTION)
    "side_menu": {
        "vbox_spacing": 10,
        "card_width": 224,
        "card_height": 64,
    },

    # SUB CAMPAIGN GRID CONFIG (SUB-SECTION)
    "sub_campaign_grid": {
        "main_vbox_spacing": 12,
        "grid_vbox_spacing": 10,
        "row_hbox_spacing": 14,
        "columns": 2,
        "card_width": 236,
        "card_height": 104,
        "header_font_size": 14,
    }
}


def _to_roman(num: int) -> str:
    """Konversi bilangan bulat positif (urutan/ID) menjadi Angka Romawi."""
    if not isinstance(num, int) or num <= 0:
        return "I"
    val_map = [
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    ]
    result = []
    for val, sym in val_map:
        while num >= val:
            result.append(sym)
            num -= val
    return "".join(result)


def _get_screen_size() -> Tuple[int, int]:
    surf = pygame.display.get_surface()
    if surf is not None:
        return surf.get_size()
    return (1280, 720)


class ZZZBottomTabItem(UIWidget):
    """Satu Item Tab penuh pada Bottom Selection Dock bergaya Zenless Zone Zero."""

    def __init__(
        self,
        label_text: str,
        code_text: str,
        page_key: str,
        is_active: bool = False,
        on_click: Optional[Callable[[str], None]] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=140, height=48)
        self.label_text = label_text.upper()
        self.code_text = code_text
        self.page_key = page_key
        self.is_active = is_active
        self.on_click = on_click
        self.style_scope = style_scope or {}
        self.hovered = False
        self.pressed = False

        self._code_lbl = UILabel(
            text=code_text,
            font_size=10,
            text_color=ZZZ_PALETTE["volt_lime"] if is_active else ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._main_lbl = UILabel(
            text=self.label_text,
            font_size=13,
            text_color=ZZZ_PALETTE["ink_black"] if is_active else ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self.add(self._code_lbl)
        self.add(self._main_lbl)
        self.reposition_children()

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
        total_content_w = badge_w + 8 + self._main_lbl.width
        start_x = self.x + max(10, (self.width - total_content_w) // 2)
        cy = self.y + (self.height - self._main_lbl.height) // 2

        self._code_lbl.set_position(start_x + (badge_w - self._code_lbl.width) // 2, self.y + (self.height - self._code_lbl.height) // 2)
        self._main_lbl.set_position(start_x + badge_w + 8, cy)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            was_hov = self.hovered
            self.hovered = self.rect.collidepoint(event.pos)
            if was_hov != self.hovered:
                self._sync_colors()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                if self.rect.collidepoint(event.pos):
                    if self.on_click:
                        self.on_click(self.page_key)
                    return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        radius = 12

        if self.is_active:
            bg = ZZZ_PALETTE["volt_lime"]
            border = ZZZ_PALETTE["ink_black"]
            badge_bg = ZZZ_PALETTE["ink_black"]
        elif self.hovered:
            bg = ZZZ_PALETTE["card_hover"]
            border = ZZZ_PALETTE["volt_lime"]
            badge_bg = ZZZ_PALETTE["volt_lime"]
        else:
            bg = ZZZ_PALETTE["card_surface"]
            border = ZZZ_PALETTE["border_rim"]
            badge_bg = ZZZ_PALETTE["text_muted"]

        # Offset Shadow
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 3, w, h), border_radius=radius)
        pygame.draw.rect(surface, bg, (x, y, w, h), border_radius=radius)
        pygame.draw.rect(surface, border, (x, y, w, h), width=2, border_radius=radius)

        # Active Top Orange Accent Pill
        if self.is_active:
            bar_w = min(44, w // 3)
            pygame.draw.rect(
                surface,
                ZZZ_PALETTE["street_orange"],
                (x + (w - bar_w) // 2, y - 4, bar_w, 5),
                border_radius=3
            )

        # Number Code Pill (01, 02, ...)
        badge_w = 28
        total_content_w = badge_w + 8 + self._main_lbl.width
        start_x = x + max(10, (w - total_content_w) // 2)
        badge_rect = pygame.Rect(start_x, y + (h - 20) // 2, badge_w, 20)
        pygame.draw.rect(surface, badge_bg, badge_rect, border_radius=6)


class ZZZBottomSelectionDock(UIWidget):
    """
    Full-Screen Bottom Selection Bar (Tab) + Top Currency Header Strip ala Zenless Zone Zero.
    Otomatis memenuhi lebar layar penuh (width = screen_w) dan menempel di bawah layar.
    """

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
        screen_w, screen_h = _get_screen_size()
        tb_cfg = MAIN_MENU_CONFIG["top_bar"]
        self.top_h = tb_cfg["top_strip_height"]
        self.dock_h = tb_cfg["bottom_dock_height"]

        super().__init__(width=screen_w, height=self.dock_h, x=0, y=screen_h - self.dock_h)
        self.style_scope = style_scope or {}
        self.on_nav_click = on_nav_click
        self.sfx_mgr = sfx_mgr
        self.active_page = active_page
        self._last_screen_size: Tuple[int, int] = (screen_w, screen_h)

        # Top Header Title + Right Currency Pills
        self._game_title = UILabel(
            text=MAIN_MENU_CONFIG["texts"]["game_title"],
            font_size=tb_cfg["title_font_size"],
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self._currency_items: List[Tuple[str, str, Tuple[int, int, int], UILabel]] = []
        currencies = [
            ("BP", f"{blueprint:,}", ZZZ_PALETTE["electric_cyan"]),
            ("DM", f"{diamond:,}", ZZZ_PALETTE["hot_coral"]),
            ("CASH", f"{cash:,}", ZZZ_PALETTE["volt_lime"]),
        ]
        for tag, val_str, col in currencies:
            lbl = UILabel(
                text=f"{tag}  {val_str}",
                font_size=tb_cfg["stats_font_size"],
                text_color=ZZZ_PALETTE["off_white"],
                is_bold=True,
                style_scope=self.style_scope
            )
            self._currency_items.append((tag, val_str, col, lbl))

        # Bottom Full-Width Selection Tabs
        self.tab_widgets: List[ZZZBottomTabItem] = []
        for btn_info in nav_buttons:
            p_key = btn_info["page"]
            tab = ZZZBottomTabItem(
                label_text=btn_info["label"],
                code_text=btn_info.get("code", "01"),
                page_key=p_key,
                is_active=(p_key.lower() == active_page.lower()),
                on_click=self._on_tab_selected,
                style_scope=self.style_scope
            )
            self.tab_widgets.append(tab)
            self.add(tab)

        self._relayout_full_screen(screen_w, screen_h)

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
        sw, sh = _get_screen_size()
        self._relayout_full_screen(sw, sh)

    def _relayout_full_screen(self, screen_w: int, screen_h: int):
        self._last_screen_size = (screen_w, screen_h)
        dock_y = screen_h - self.dock_h

        self._rect.x = 0
        self._rect.y = dock_y
        self._rect.width = screen_w
        self._rect.height = self.dock_h

        # Top Strip Layout (y = 0 .. top_h)
        self._game_title.set_position(22, (self.top_h - self._game_title.height) // 2)

        cursor_x = screen_w - 16
        for _, _, _, lbl in reversed(self._currency_items):
            pill_w = lbl.width + 26
            cursor_x -= pill_w
            lbl.set_position(cursor_x + 15, (self.top_h - lbl.height) // 2)
            cursor_x -= 10

        # Bottom Dock Layout (Fill Screen Width dari kiri ke kanan)
        if self.tab_widgets:
            gap = MAIN_MENU_CONFIG["top_bar"]["nav_spacing"]
            avail_x = 16
            avail_w = max(200, screen_w - 32)
            count = len(self.tab_widgets)
            tab_w = (avail_w - gap * (count - 1)) // count
            tab_h = self.dock_h - 18
            tab_y = dock_y + 9

            for idx, tab in enumerate(self.tab_widgets):
                tx = avail_x + idx * (tab_w + gap)
                tab.width = tab_w
                tab.height = tab_h
                tab.set_position(tx, tab_y)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        sw, sh = _get_screen_size()
        if (sw, sh) != self._last_screen_size:
            self._relayout_full_screen(sw, sh)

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

        # 1. TOP HUD BAR (Full Screen Width)
        top_rect = pygame.Rect(0, 0, sw, self.top_h)
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], top_rect)
        pygame.draw.line(surface, ZZZ_PALETTE["border_rim"], (0, self.top_h - 1), (sw, self.top_h - 1), 2)

        pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"], (12, 10, 4, self.top_h - 20), border_radius=2)
        self._game_title.draw(surface)

        for _, _, accent_col, lbl in self._currency_items:
            pill_w = lbl.width + 26
            pill_x = lbl.x - 15
            pill_rect = pygame.Rect(pill_x, 7, pill_w, self.top_h - 14)
            pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], pill_rect, border_radius=14)
            pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], pill_rect, width=1, border_radius=14)
            pygame.draw.circle(surface, accent_col, (pill_x + 9, self.top_h // 2), 4)
            lbl.draw(surface)

        # 2. BOTTOM SELECTION TAB DOCK (Full Screen Width, Anchored at Bottom)
        dock_y = sh - self.dock_h
        dock_rect = pygame.Rect(0, dock_y, sw, self.dock_h)

        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], dock_rect)
        pygame.draw.line(surface, ZZZ_PALETTE["volt_lime"], (0, dock_y), (sw, dock_y), 2)

        for tab in self.tab_widgets:
            tab.draw(surface)


class ZZZLobbyBoardPanel(UIWidget):
    """Kontainer Utama Halaman Lobby bergaya ZZZ HDD Commission Board."""

    def __init__(self, width: int, height: int, title_text: str, count_text: str, style_scope: Optional[dict] = None):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}
        self._header_lbl = UILabel(
            text=title_text.upper(),
            font_size=14,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._count_lbl = UILabel(
            text=count_text,
            font_size=10,
            text_color=ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self.add(self._header_lbl)
        self.add(self._count_lbl)
        self.reposition_children()

    def reposition_children(self):
        self._header_lbl.set_position(self.x + 18, self.y + 13)
        self._count_lbl.set_position(self.x + self.width - self._count_lbl.width - 22, self.y + 15)

    def do_render(self, surface: pygame.Surface):
        draw_zzz_box(surface, self.rect, bg_color=ZZZ_PALETTE["asphalt_panel"], border_color=ZZZ_PALETTE["border_rim"], shadow_offset=5, border_radius=14)

        header_rect = pygame.Rect(self.x + 2, self.y + 2, self.width - 4, 40)
        draw_diagonal_stripes(surface, header_rect, ZZZ_PALETTE["card_surface"], (25, 27, 34), stripe_w=8, gap=8, border_radius=12)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (self.x + 2, self.y + 42), (self.x + self.width - 2, self.y + 42), 2)

        pill_w = self._count_lbl.width + 22
        pill_rect = pygame.Rect(self.x + self.width - pill_w - 12, self.y + 11, pill_w, 20)
        draw_skew_tag(surface, pill_rect, ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=6)


class MainMenuFactory:
    """Factory Main Menu bergaya Zenless Zone Zero dengan Bottom Full-Screen Selection Dock."""

    def __init__(
        self,
        ui_factory: UIFactory,
        campaigns_dir: Optional[str] = None
    ):
        self.factory = ui_factory
        self.cfg = MAIN_MENU_CONFIG
        self.active_page: str = "Lobby"

        self.campaign_reader = CampaignReader(campaign_dir=campaigns_dir)
        self.campaigns_data: Dict = self.campaign_reader.load_campaigns()

    def reload_campaigns(self):
        """Memuat ulang folder Campaign jika ada penambahan JSON baru."""
        self.campaigns_data = self.campaign_reader.load_campaigns(force_reload=True)

    def create_top_bar(
        self,
        on_nav_click: Callable[[str], None],
        blueprint_count: Optional[int] = None,
        diamond_count: Optional[int] = None,
        cash_count: Optional[int] = None,
    ) -> UIWidget:
        """Membuat Full-Screen Bottom Selection Dock + Top Currency HUD Strip."""
        tb_cfg = self.cfg["top_bar"]

        profile_data = read_db('player', sub_domain='Profile')
        if isinstance(profile_data, list) and profile_data:
            profile_data = profile_data[0]
        elif not isinstance(profile_data, dict):
            profile_data = {}

        bp = blueprint_count if blueprint_count is not None else profile_data.get("Blueprint", 0)
        dm = diamond_count if diamond_count is not None else profile_data.get("Diamond", 0)
        cs = cash_count if cash_count is not None else profile_data.get("Cash", 0)

        def _wrapped_nav(page_key: str):
            self.active_page = page_key
            if on_nav_click:
                on_nav_click(page_key)

        return ZZZBottomSelectionDock(
            nav_buttons=tb_cfg["nav_buttons"],
            active_page=self.active_page,
            on_nav_click=_wrapped_nav,
            blueprint=bp,
            diamond=dm,
            cash=cs,
            sfx_mgr=self.factory.sfx_mgr,
            style_scope=self.factory.style_scope
        )

    def create_bottom_bar(
        self,
        on_nav_click: Callable[[str], None],
        blueprint_count: Optional[int] = None,
        diamond_count: Optional[int] = None,
        cash_count: Optional[int] = None,
    ) -> UIWidget:
        """Alias eksplisit untuk Bottom Selection Dock."""
        return self.create_top_bar(
            on_nav_click=on_nav_click,
            blueprint_count=blueprint_count,
            diamond_count=diamond_count,
            cash_count=cash_count
        )

    def create_lobby_page(
        self,
        current_sub_page: str,
        on_sub_page_change: Callable[[str], None],
        on_select_sub_campaign: Optional[Callable[[str], None]] = None,
    ) -> UIWidget:
        lobby_hbox = self.factory.create_hbox(spacing=self.cfg["page_spacing"])

        campaign_keys = list(self.campaigns_data.keys())
        if current_sub_page in self.campaigns_data:
            active_key = current_sub_page
        elif campaign_keys:
            active_key = campaign_keys[0]
        else:
            active_key = current_sub_page

        side_cfg = self.cfg["side_menu"]
        side_vbox = self.factory.create_vbox(spacing=side_cfg["vbox_spacing"])

        for idx, (page_key, page_info) in enumerate(self.campaigns_data.items(), start=1):
            raw_id = page_info.get("order", page_info.get("id"))
            if isinstance(raw_id, int) and raw_id > 0:
                roman_badge = _to_roman(raw_id)
            elif isinstance(raw_id, str) and raw_id.isdigit() and int(raw_id) > 0:
                roman_badge = _to_roman(int(raw_id))
            else:
                roman_badge = _to_roman(idx)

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

        active_campaign_info = self.campaigns_data.get(active_key, {})

        sub_campaign_area = self._build_campaign_grid(
            campaign_title=active_campaign_info.get("title", active_key),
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

        cols = grid_cfg["columns"]
        card_w = grid_cfg["card_width"]
        card_h = grid_cfg["card_height"]
        gap_x = grid_cfg["row_hbox_spacing"]
        gap_y = grid_cfg["grid_vbox_spacing"]

        board_w = 18 * 2 + cols * card_w + (cols - 1) * gap_x
        rows_count = max(1, (len(sub_campaigns) + cols - 1) // cols)
        board_h = 56 + rows_count * card_h + (rows_count - 1) * gap_y + 18

        header_text = txt_cfg["select_campaign_prefix"].format(title=campaign_title)
        count_text = f"{len(sub_campaigns)} NODE{'S' if len(sub_campaigns) != 1 else ''}"

        board = ZZZLobbyBoardPanel(
            width=board_w,
            height=board_h,
            title_text=header_text,
            count_text=count_text,
            style_scope=self.factory.style_scope
        )

        if not sub_campaigns:
            empty_lbl = self.factory.create_label(
                text=txt_cfg["empty_campaign_msg"],
                font_size=12,
                color=ZZZ_PALETTE["text_muted"],
                is_bold=True
            )
            empty_lbl.set_position(18, 64)
            board.add(empty_lbl)
            return board

        grid_vbox = self.factory.create_vbox(spacing=gap_y)
        grid_vbox.set_position(18, 56)

        for i in range(0, len(sub_campaigns), cols):
            row_hbox = self.factory.create_hbox(spacing=gap_x)

            for c in range(cols):
                if i + c < len(sub_campaigns):
                    item = sub_campaigns[i + c]
                    card = self.factory.create_sub_campaign_card(
                        title=item["title"],
                        difficulty=item.get("difficulty", "Medium"),
                        image_path=item.get("image_path"),
                        width=card_w,
                        height=card_h,
                        on_click=lambda e, sub_item=item: self._on_card_click(sub_item, on_select_sub_campaign)
                    )
                    self.factory.attach(row_hbox, card)

            self.factory.attach(grid_vbox, row_hbox)

        board.add(grid_vbox)
        return board

    def _on_card_click(self, sub_campaign_item: Dict, callback: Optional[Callable[[str], None]]):
        campaign_title = sub_campaign_item.get("title", "Unknown")
        difficulty = sub_campaign_item.get("difficulty", "Medium")
        schema_name = sub_campaign_item.get("schema_name") or "-"
        print(f"[CAMPAIGN SELECTED] {campaign_title} | Difficulty: {difficulty} | Schema: {schema_name}")
        if callback:
            callback(campaign_title)