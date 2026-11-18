import pygame
from typing import Optional, Dict, Callable, List, Tuple, Any
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    TacticalButton,
    ZZZ_PALETTE,
    draw_diagonal_stripes,
    draw_zzz_box,
    draw_skew_tag,
)
from .LoadoutFactory import resolve_portrait_path, get_cached_unit_image
from ..Essentials.JSONManager import JSONManager
from ..Database.Database import read_db, write_db, UnitConstruct

# ==============================================================================
# CONFIGURATIONS & LAYOUT METRICS (CHARACTER SHOP - ZZZ VERTICAL SLICE STYLE)
# ==============================================================================
# Area gambar dalam slice: (144 - 6) x 184 = 138 x 184 (Rasio 3:4)
SHOP_CONFIG = {
    "texts": {
        "title": "SIGNAL SEARCH  //  CHARACTERS",
        "subtitle": "AGENT ROSTER & RECRUITMENT  //  SELECT BANNER SLICE",
        "recruit_btn": "RECRUIT",
        "owned_btn": "OWNED",
        "new_tag": "NEW",
        "owned_tag": "OWNED",
    },
    "modal_width": 980,
    "modal_height": 512,
    "slice_width": 144,
    "slice_height": 348,
    "slice_spacing": 10,
    "scroll_step": 154,
}

# Palet Gradasi Vertikal per Rank (Adaptasi Referensi ke ZZZ Palette)
RANK_THEMES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "S": {
        "top": (255, 110, 32),      # Street Hazard Orange
        "mid": (216, 250, 0),       # Signature Volt Lime
        "bot": (28, 30, 36),
        "badge": ZZZ_PALETTE["volt_lime"],
        "dot": (255, 255, 255),
    },
    "A": {
        "top": (0, 195, 235),       # Electric Cyan
        "mid": (82, 95, 215),       # Urban Indigo
        "bot": (24, 26, 33),
        "badge": ZZZ_PALETTE["electric_cyan"],
        "dot": (200, 245, 255),
    },
    "B": {
        "top": (78, 86, 104),       # Tactical Steel
        "mid": (44, 48, 58),
        "bot": (20, 22, 28),
        "badge": ZZZ_PALETTE["off_white"],
        "dot": (160, 168, 184),
    },
}

_BANNER_BG_CACHE: Dict[Tuple[int, int, str], pygame.Surface] = {}


def _get_vertical_banner_bg(width: int, height: int, rank: str) -> pygame.Surface:
    """Membuat background gradasi vertikal + pola dot-matrix halus bergaya ZZZ."""
    key = (width, height, rank)
    cached = _BANNER_BG_CACHE.get(key)
    if cached is not None:
        return cached

    theme = RANK_THEMES.get(rank, RANK_THEMES["A"])
    surf = pygame.Surface((width, height), pygame.SRCALPHA)

    c_top = theme["top"]
    c_mid = theme["mid"]
    c_bot = theme["bot"]
    split_y = int(height * 0.58)

    for y in range(height):
        if y <= split_y:
            t = y / max(1, split_y)
            r = int(c_top[0] + (c_mid[0] - c_top[0]) * t)
            g = int(c_top[1] + (c_mid[1] - c_top[1]) * t)
            b = int(c_top[2] + (c_mid[2] - c_top[2]) * t)
        else:
            t = (y - split_y) / max(1, height - split_y)
            r = int(c_mid[0] + (c_bot[0] - c_mid[0]) * t)
            g = int(c_mid[1] + (c_bot[1] - c_mid[1]) * t)
            b = int(c_mid[2] + (c_bot[2] - c_mid[2]) * t)
        pygame.draw.line(surf, (r, g, b, 255), (0, y), (width, y))

    # Subtle LED Matrix Dots (Referensi tekstur panel vertikal)
    dot_col = (*theme["dot"], 26)
    for dy in range(6, int(height * 0.68), 6):
        for dx in range(6, width - 4, 6):
            surf.set_at((dx, dy), dot_col)

    # Rounded Mask
    mask = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, width, height), border_radius=12)
    surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)

    _BANNER_BG_CACHE[key] = surf
    return surf


DEFAULT_SHOP_CHARACTERS: List[Dict[str, Any]] = [
    {
        "id": "char_battle_angel",
        "name": "Battle Angel",
        "rank": "S",
        "sub_domain": "Auxiliary",
        "currency": "Diamond",
        "price": 1500,
        "is_new": True,
        "owned": False,
        "tagline": "Aerial Valkyrie // Heavy Suppression",
    },
    {
        "id": "char_battle_tank",
        "name": "Battle Tank",
        "rank": "S",
        "sub_domain": "Armored",
        "currency": "Diamond",
        "price": 1500,
        "is_new": True,
        "owned": False,
        "tagline": "Main Battle Armor // Siege Cannon",
    },
    {
        "id": "char_shocktropper",
        "name": "Shocktropper",
        "rank": "A",
        "sub_domain": "Infantry",
        "currency": "Cash",
        "price": 500,
        "is_new": False,
        "owned": False,
        "tagline": "Frontline Breacher // Rapid Assault",
    },
    {
        "id": "char_combat_medic",
        "name": "Combat Medic",
        "rank": "A",
        "sub_domain": "Support",
        "currency": "Cash",
        "price": 450,
        "is_new": False,
        "owned": True,
        "tagline": "Field Bio-Support // Nano Repair",
    },
    {
        "id": "char_combat_car",
        "name": "Combat Car",
        "rank": "A",
        "sub_domain": "Armored",
        "currency": "Cash",
        "price": 500,
        "is_new": False,
        "owned": False,
        "tagline": "Fast Recon Vehicle // Mobile Turret",
    },
    {
        "id": "char_commando",
        "name": "Commando",
        "rank": "B",
        "sub_domain": "Infantry",
        "currency": "Cash",
        "price": 250,
        "is_new": False,
        "owned": True,
        "tagline": "Tactical Operative // Standard Rifle",
    },
]


class CharacterSliceCardWidget(UIWidget):
    """
    Kartu Karakter Vertical Slice (terinspirasi multi-banner tall slice pada referensi)
    dengan gaya Zenless Zone Zero (skewed stickers, matte asphalt base, volt lime border).
    """

    def __init__(
        self,
        char_data: Dict[str, Any],
        index: int = 0,
        width: int = SHOP_CONFIG["slice_width"],
        height: int = SHOP_CONFIG["slice_height"],
        on_select: Optional[Callable[[int], None]] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.char_data = char_data
        self.index = index
        self.on_select = on_select
        self.style_scope = style_scope or {}

        self.hovered = False
        self.pressed = False
        self.selected = False

        self.rank = str(char_data.get("rank", "A")).upper()
        if self.rank not in RANK_THEMES:
            self.rank = "A"
        self.theme = RANK_THEMES[self.rank]

        self.is_owned = bool(char_data.get("owned", False))
        self.is_new = bool(char_data.get("is_new", False)) and not self.is_owned
        self.currency = str(char_data.get("currency", "Cash"))
        self.price = int(char_data.get("price", 500))

        # Portrait Window dengan rasio 3:4 (138 x 184)
        inner_w = width - 6
        inner_h = max(12, (inner_w * 4) // 3)
        self.port_h = inner_h + 6
        img_path = resolve_portrait_path(char_data)
        self._portrait_surf = get_cached_unit_image(img_path, inner_w, inner_h)

        # Labels
        self._rank_lbl = UILabel(
            text=f"{self.rank}-RANK",
            font_size=10,
            text_color=ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )

        status_txt = SHOP_CONFIG["texts"]["owned_tag"] if self.is_owned else (
            SHOP_CONFIG["texts"]["new_tag"] if self.is_new else str(char_data.get("sub_domain", "AGENT")).upper()
        )
        status_col = ZZZ_PALETTE["ink_black"] if (self.is_owned or self.is_new) else ZZZ_PALETTE["off_white"]
        self._tag_lbl = UILabel(
            text=status_txt,
            font_size=9,
            text_color=status_col,
            is_bold=True,
            style_scope=self.style_scope
        )

        raw_name = str(char_data.get("name", "Agent")).upper()
        self._name_lbl = UILabel(
            text=raw_name,
            font_size=11,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._class_lbl = UILabel(
            text=str(char_data.get("sub_domain", "UNIT")).upper(),
            font_size=9,
            text_color=ZZZ_PALETTE["text_muted"],
            is_bold=True,
            style_scope=self.style_scope
        )

        price_str = "OWNED" if self.is_owned else f"{'DM' if self.currency.lower() == 'diamond' else 'CASH'} {self.price}"
        price_col = ZZZ_PALETTE["volt_lime"] if self.is_owned else ZZZ_PALETTE["off_white"]
        self._price_lbl = UILabel(
            text=price_str,
            font_size=10,
            text_color=price_col,
            is_bold=True,
            style_scope=self.style_scope
        )

        self.add(self._rank_lbl)
        self.add(self._tag_lbl)
        self.add(self._name_lbl)
        self.add(self._class_lbl)
        self.add(self._price_lbl)
        self.reposition_children()

    def refresh_ownership(self, owned: bool):
        self.is_owned = owned
        self.char_data["owned"] = owned
        if owned:
            self.is_new = False
            self._tag_lbl.set_text(SHOP_CONFIG["texts"]["owned_tag"])
            self._tag_lbl.set_color(ZZZ_PALETTE["ink_black"])
            self._price_lbl.set_text("OWNED")
            self._price_lbl.set_color(ZZZ_PALETTE["volt_lime"])
        self.reposition_children()

    def set_selected(self, selected: bool):
        self.selected = selected

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def reposition_children(self):
        self._rank_lbl.set_position(self.x + 14, self.y + 9)

        # Tag sticker di batas bawah portrait
        tag_y = self.y + self.port_h - 8
        self._tag_lbl.set_position(self.x + (self.width - self._tag_lbl.width) // 2, tag_y)

        # Nama & Sub-domain di area tengah-bawah
        self._name_lbl.set_position(self.x + (self.width - self._name_lbl.width) // 2, self.y + self.port_h + 22)
        self._class_lbl.set_position(self.x + (self.width - self._class_lbl.width) // 2, self.y + self.port_h + 41)

        # Price pill di bagian paling bawah irisan
        pill_y = self.y + self.height - 28
        offset_dot = 5 if not self.is_owned else 0
        self._price_lbl.set_position(
            self.x + (self.width - self._price_lbl.width) // 2 + offset_dot,
            pill_y + (22 - self._price_lbl.height) // 2
        )

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                if self.rect.collidepoint(event.pos):
                    if self.on_select:
                        self.on_select(self.index)
                    return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        lift = -4 if (self.selected or self.hovered) else 0
        draw_y = y + lift
        radius = 12

        # 1. Offset Black Drop Shadow
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 3, draw_y + 4, w, h), border_radius=radius)

        # 2. Vertical Gradient Slice Backdrop
        bg_surf = _get_vertical_banner_bg(w, h, self.rank)
        surface.blit(bg_surf, (x, draw_y))

        # 3. Upper Portrait Frame 3:4
        pygame.draw.rect(
            surface,
            (28, 31, 38),
            (x + 3, draw_y + 3, w - 6, self.port_h - 6),
            border_top_left_radius=10,
            border_top_right_radius=10
        )
        if self._portrait_surf:
            surface.blit(self._portrait_surf, (x + 3, draw_y + 3))

        # 4. Lower Matte Asphalt Dossier Zone dengan Slanted Divider
        lower_top = draw_y + self.port_h
        slant = 12
        lower_poly = [
            (x + 1, lower_top + slant),
            (x + w - 1, lower_top - 4),
            (x + w - 1, draw_y + h - radius),
            (x + 1, draw_y + h - radius),
        ]
        pygame.draw.polygon(surface, ZZZ_PALETTE["asphalt_dark"], lower_poly)
        pygame.draw.rect(
            surface,
            ZZZ_PALETTE["asphalt_dark"],
            (x + 1, draw_y + h - radius * 2, w - 2, radius * 2 - 1),
            border_bottom_left_radius=radius - 1,
            border_bottom_right_radius=radius - 1
        )
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 1, lower_top + slant), (x + w - 1, lower_top - 4), 3)

        # 5. Top-Left Skewed Rank Badge
        rank_rect = pygame.Rect(x + 6, draw_y + 7, 62, 18)
        draw_skew_tag(surface, rank_rect, self.theme["badge"], ZZZ_PALETTE["ink_black"], skew=5)

        # 6. Center Status Sticker (NEW / OWNED / SUB-DOMAIN)
        tag_w = max(58, self._tag_lbl.width + 20)
        tag_rect = pygame.Rect(x + (w - tag_w) // 2, lower_top - 10, tag_w, 18)
        if self.is_owned:
            tag_bg = ZZZ_PALETTE["volt_lime"]
        elif self.is_new:
            tag_bg = ZZZ_PALETTE["street_orange"]
        else:
            tag_bg = ZZZ_PALETTE["card_surface"]
        draw_skew_tag(surface, tag_rect, tag_bg, ZZZ_PALETTE["ink_black"], skew=6)

        # 7. Bottom Price Pill
        pill_w = w - 16
        pill_h = 22
        pill_x = x + 8
        pill_y = draw_y + h - 28
        pill_bg = ZZZ_PALETTE["card_hover"] if self.selected else ZZZ_PALETTE["card_surface"]
        pygame.draw.rect(surface, pill_bg, (pill_x, pill_y, pill_w, pill_h), border_radius=7)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (pill_x, pill_y, pill_w, pill_h), width=1, border_radius=7)

        if not self.is_owned:
            dot_col = ZZZ_PALETTE["hot_coral"] if self.currency.lower() == "diamond" else ZZZ_PALETTE["volt_lime"]
            pygame.draw.circle(surface, dot_col, (pill_x + 11, pill_y + pill_h // 2), 4)

        # 8. Active Selection Top Indicator & Outer Frame
        if self.selected:
            pygame.draw.rect(surface, ZZZ_PALETTE["street_orange"], (x + (w - 42) // 2, draw_y - 4, 42, 5), border_radius=3)
            border_col = ZZZ_PALETTE["volt_lime"]
            border_w = 3
        elif self.hovered:
            border_col = ZZZ_PALETTE["volt_lime"]
            border_w = 2
        else:
            border_col = ZZZ_PALETTE["border_rim"]
            border_w = 2

        pygame.draw.rect(surface, border_col, (x, draw_y, w, h), width=border_w, border_radius=radius)


class CharacterShopPanelWidget(UIWidget):
    """Panel Modal Character Shop bergaya Zenless Zone Zero."""

    def __init__(
        self,
        characters_data: List[Dict[str, Any]],
        on_purchase_success: Optional[Callable[[Dict[str, Any]], None]] = None,
        sfx_mgr=None,
        width: int = SHOP_CONFIG["modal_width"],
        height: int = SHOP_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.characters_data = characters_data
        self.on_purchase_success = on_purchase_success
        self.sfx_mgr = sfx_mgr
        self.style_scope = style_scope or {}
        self.cfg = SHOP_CONFIG
        txt_cfg = self.cfg["texts"]

        self.selected_index: int = 0
        self.scroll_x: int = 0
        self.max_scroll_x: int = 0
        self.feedback_msg: str = ""

        # Header Labels
        self._title_lbl = UILabel(
            text=txt_cfg["title"],
            font_size=16,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._subtitle_lbl = UILabel(
            text=txt_cfg["subtitle"],
            font_size=10,
            text_color=ZZZ_PALETTE["volt_lime"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._wallet_lbl = UILabel(
            text=self._format_wallet_text(),
            font_size=10,
            text_color=ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self.add(self._title_lbl)
        self.add(self._subtitle_lbl)
        self.add(self._wallet_lbl)

        # Build Vertical Character Slice Cards
        self.slice_cards: List[CharacterSliceCardWidget] = []
        for idx, c_data in enumerate(self.characters_data):
            card = CharacterSliceCardWidget(
                char_data=c_data,
                index=idx,
                width=self.cfg["slice_width"],
                height=self.cfg["slice_height"],
                on_select=self._select_character,
                style_scope=self.style_scope
            )
            self.slice_cards.append(card)
            self.add(card)

        # Bottom Recruitment Detail & Action Bar
        self._sel_name_lbl = UILabel(text="", font_size=14, text_color=ZZZ_PALETTE["volt_lime"], is_bold=True, style_scope=self.style_scope)
        self._sel_desc_lbl = UILabel(text="", font_size=10, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=self.style_scope)
        self._feedback_lbl = UILabel(text="", font_size=10, text_color=ZZZ_PALETTE["street_orange"], is_bold=True, style_scope=self.style_scope)

        self._btn_recruit = TacticalButton(
            text=txt_cfg["recruit_btn"],
            width=168,
            height=36,
            is_green=True,
            on_click=self._on_recruit_click,
            style_scope=self.style_scope
        )

        self.add(self._sel_name_lbl)
        self.add(self._sel_desc_lbl)
        self.add(self._feedback_lbl)
        self.add(self._btn_recruit)

        if self.slice_cards:
            self._select_character(0)
        self.reposition_children()

    def _get_player_profile(self) -> Dict[str, Any]:
        prof = read_db("player", sub_domain="Profile")
        if isinstance(prof, list) and prof:
            return prof[0]
        if isinstance(prof, dict):
            return prof
        return {}

    def _format_wallet_text(self) -> str:
        prof = self._get_player_profile()
        dm = prof.get("Diamond", 0)
        cs = prof.get("Cash", 0)
        return f"DM {dm:,}  |  CASH {cs:,}"

    def _select_character(self, idx: int):
        if self.sfx_mgr:
            self.sfx_mgr.play("UIClick")
        if not (0 <= idx < len(self.slice_cards)):
            return

        self.selected_index = idx
        self.feedback_msg = ""
        self._feedback_lbl.set_text("")

        for i, card in enumerate(self.slice_cards):
            card.set_selected(i == idx)

        chosen = self.characters_data[idx]
        c_name = str(chosen.get("name", "Agent")).upper()
        c_rank = str(chosen.get("rank", "A")).upper()
        c_div = str(chosen.get("sub_domain", "Combat")).upper()
        c_tag = str(chosen.get("tagline", "Combat Specialist"))
        is_owned = bool(chosen.get("owned", False))
        currency = str(chosen.get("currency", "Cash")).upper()
        price = int(chosen.get("price", 0))

        self._sel_name_lbl.set_text(f"[{c_rank}-RANK]  {c_name}  //  {c_div}")
        self._sel_desc_lbl.set_text(c_tag)

        if is_owned:
            self._btn_recruit._label.set_text("OWNED // READY")
            self._btn_recruit.normal_bg = ZZZ_PALETTE["card_surface"]
            self._btn_recruit.normal_text_color = ZZZ_PALETTE["volt_lime"]
            self._btn_recruit._label.set_color(ZZZ_PALETTE["volt_lime"])
        else:
            short_cur = "DM" if currency == "DIAMOND" else "CASH"
            self._btn_recruit._label.set_text(f"RECRUIT ({short_cur} {price})")
            self._btn_recruit.normal_bg = ZZZ_PALETTE["volt_lime"]
            self._btn_recruit.normal_text_color = ZZZ_PALETTE["ink_black"]
            self._btn_recruit._label.set_color(ZZZ_PALETTE["ink_black"])

        self._btn_recruit.reposition_children()

    def _on_recruit_click(self, event):
        if not (0 <= self.selected_index < len(self.characters_data)):
            return

        chosen = self.characters_data[self.selected_index]
        if chosen.get("owned", False):
            self.feedback_msg = "AGENT ALREADY IN ROSTER"
            self._feedback_lbl.set_color(ZZZ_PALETTE["volt_lime"])
            self._feedback_lbl.set_text(self.feedback_msg)
            self.reposition_children()
            return

        currency_key = "Diamond" if str(chosen.get("currency", "Cash")).lower() == "diamond" else "Cash"
        price = int(chosen.get("price", 0))

        prof = self._get_player_profile()
        balance = int(prof.get(currency_key, 0))

        if balance < price:
            self.feedback_msg = f"INSUFFICIENT {currency_key.upper()} ({balance}/{price})"
            self._feedback_lbl.set_color(ZZZ_PALETTE["hot_coral"])
            self._feedback_lbl.set_text(self.feedback_msg)
            self.reposition_children()
            return

        # Potong saldo & simpan kepemilikan karakter
        new_balance = balance - price
        try:
            write_db("player", sub_domain="Profile", key=currency_key, value=new_balance)
        except Exception as e:
            print(f"[ShopFactory] Warning update saldo '{currency_key}': {e}")

        self.slice_cards[self.selected_index].refresh_ownership(True)
        self._select_character(self.selected_index)

        self._wallet_lbl.set_text(self._format_wallet_text())
        self.feedback_msg = f"RECRUITED: {str(chosen.get('name', 'AGENT')).upper()}"
        self._feedback_lbl.set_color(ZZZ_PALETTE["volt_lime"])
        self._feedback_lbl.set_text(self.feedback_msg)
        self.reposition_children()

        if self.on_purchase_success:
            self.on_purchase_success(chosen)

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def reposition_children(self):
        pad_x = 22
        self._title_lbl.set_position(self.x + pad_x, self.y + 12)
        self._subtitle_lbl.set_position(self.x + pad_x, self.y + 36)
        self._wallet_lbl.set_position(self.x + self.width - self._wallet_lbl.width - 26, self.y + 18)

        # Horizontal Slice Row Layout
        slice_w = self.cfg["slice_width"]
        gap = self.cfg["slice_spacing"]
        total_cards_w = len(self.slice_cards) * slice_w + max(0, len(self.slice_cards) - 1) * gap
        viewport_w = self.width - pad_x * 2
        self.max_scroll_x = max(0, total_cards_w - viewport_w)
        self.scroll_x = max(0, min(self.max_scroll_x, self.scroll_x))

        start_x = self.x + pad_x - self.scroll_x
        if total_cards_w < viewport_w:
            start_x = self.x + (self.width - total_cards_w) // 2

        cards_y = self.y + 72
        for idx, card in enumerate(self.slice_cards):
            card.set_position(start_x + idx * (slice_w + gap), cards_y)

        # Bottom Action Dock Layout
        footer_y = self.y + self.height - 62
        self._sel_name_lbl.set_position(self.x + pad_x + 12, footer_y + 8)
        self._sel_desc_lbl.set_position(self.x + pad_x + 12, footer_y + 30)
        self._btn_recruit.set_position(self.x + self.width - pad_x - self._btn_recruit.width - 8, footer_y + 7)
        self._feedback_lbl.set_position(
            self._btn_recruit.x - self._feedback_lbl.width - 16,
            footer_y + (50 - self._feedback_lbl.height) // 2
        )

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEWHEEL and self.max_scroll_x > 0:
            if self.rect.collidepoint(pygame.mouse.get_pos()):
                self.scroll_x -= event.y * self.cfg["scroll_step"]
                self.reposition_children()
                return True

        if self._btn_recruit.handle_event(event):
            return True

        pad_x = 22
        clip_rect = pygame.Rect(self.x + pad_x - 4, self.y + 62, self.width - pad_x * 2 + 8, self.cfg["slice_height"] + 16)
        if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            if not clip_rect.collidepoint(event.pos):
                return False

        for card in reversed(self.slice_cards):
            if card.handle_event(event):
                return True

        return False

    def draw(self, surface: pygame.Surface):
        if not self.visible:
            return

        self.do_render(surface)
        self._title_lbl.draw(surface)
        self._subtitle_lbl.draw(surface)
        self._wallet_lbl.draw(surface)

        # Clip area untuk deretan vertical character slice cards
        pad_x = 22
        clip_rect = pygame.Rect(self.x + pad_x - 4, self.y + 62, self.width - pad_x * 2 + 8, self.cfg["slice_height"] + 18)
        old_clip = surface.get_clip()
        surface.set_clip(clip_rect)
        for card in self.slice_cards:
            card.draw(surface)
        surface.set_clip(old_clip)

        self._sel_name_lbl.draw(surface)
        self._sel_desc_lbl.draw(surface)
        self._feedback_lbl.draw(surface)
        self._btn_recruit.draw(surface)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height

        # Main Modal Container
        draw_zzz_box(surface, self.rect, bg_color=ZZZ_PALETTE["asphalt_panel"], border_color=ZZZ_PALETTE["border_rim"], shadow_offset=6, border_radius=14)

        # Top Diagonal Hazard Header
        header_rect = pygame.Rect(x + 2, y + 2, w - 4, 56)
        draw_diagonal_stripes(surface, header_rect, ZZZ_PALETTE["card_surface"], (25, 27, 34), stripe_w=8, gap=8, border_radius=12)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 58), (x + w - 2, y + 58), 2)

        # Top-Right Wallet Skewed Pill
        pill_w = self._wallet_lbl.width + 26
        pill_rect = pygame.Rect(x + w - pill_w - 14, y + 14, pill_w, 22)
        draw_skew_tag(surface, pill_rect, ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=6)

        # Bottom Recruitment Action Tray
        pad_x = 22
        footer_y = y + h - 62
        footer_rect = pygame.Rect(x + pad_x, footer_y, w - pad_x * 2, 50)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], footer_rect, border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], footer_rect, width=1, border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"], (x + pad_x, footer_y, 6, 50), border_top_left_radius=10, border_bottom_left_radius=10)


class ShopFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory
        self.characters = self._load_characters()

    def _load_characters(self):
        prof = read_db("player", sub_domain="Profile")
        if isinstance(prof, list) and prof:
            prof = prof[0]
        owned_ids = set(prof.get("OwnedCharacters", [])) if isinstance(prof, dict) else set()

        resolved_list = []
        for item in DEFAULT_SHOP_CHARACTERS:
            entry = dict(item)
            if entry["id"] in owned_ids:
                entry["owned"] = True
            resolved_list.append(entry)
        return resolved_list

    def _persist_owned_character(self, char_item: dict):
        prof = read_db("player", sub_domain="Profile")
        if isinstance(prof, list) and prof:
            prof = prof[0]
        owned_ids = list(prof.get("OwnedCharacters", [])) if isinstance(prof, dict) else []

        c_id = char_item.get("id")
        if c_id and c_id not in owned_ids:
            owned_ids.append(c_id)
            write_db("player", sub_domain="Profile", key="OwnedCharacters", value=owned_ids)

    def create_shop_page(self) -> UIWidget:
        self.characters = self._load_characters()
        return CharacterShopPanelWidget(
            characters_data=self.characters,
            on_purchase_success=self._persist_owned_character,
            sfx_mgr=self.factory.sfx_mgr,
            width=SHOP_CONFIG["modal_width"],
            height=SHOP_CONFIG["modal_height"],
            style_scope=self.factory.style_scope
        )