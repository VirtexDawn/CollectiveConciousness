import pygame
from typing import Optional, Dict, Callable, List, Tuple, Any
from .UIFactory import (
    UIFactory,
    UIAssetCache,
    ZZZInteractiveWidget,
    ZZZModalPanel,
    ZZZScrollContainer,
    UIWidget,
    UILabel,
    TacticalButton,
    ZZZ_PALETTE,
    draw_skew_tag,
    resolve_portrait_path,
    get_cached_unit_image,
)
from ..Database.Database import read_db, write_db

SHOP_CONFIG = {
    "texts": {
        "title": "SIGNAL SEARCH  //  CHARACTERS",
        "subtitle": "AGENT ROSTER & RECRUITMENT  //  SELECT BANNER SLICE",
        "recruit_btn": "RECRUIT",
        "new_tag": "NEW",
        "owned_tag": "OWNED",
    },
    "modal_width": 1380,
    "modal_height": 680,
    "slice_width": 204,
    "slice_height": 468,
    "slice_spacing": 14,
    "scroll_step": 218,
}

RANK_THEMES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "S": {"top": (255, 110, 32), "mid": (216, 250, 0), "bot": (28, 30, 36), "badge": ZZZ_PALETTE["volt_lime"], "dot": (255, 255, 255)},
    "A": {"top": (0, 195, 235), "mid": (82, 95, 215), "bot": (24, 26, 33), "badge": ZZZ_PALETTE["electric_cyan"], "dot": (200, 245, 255)},
    "B": {"top": (78, 86, 104), "mid": (44, 48, 58), "bot": (20, 22, 28), "badge": ZZZ_PALETTE["off_white"], "dot": (160, 168, 184)},
}

DEFAULT_SHOP_CHARACTERS: List[Dict[str, Any]] = [
    {"id": "char_battle_angel", "name": "Battle Angel", "rank": "S", "sub_domain": "Auxiliary", "currency": "Diamond", "price": 1500, "is_new": True, "owned": False, "tagline": "Aerial Valkyrie // Heavy Suppression"},
    {"id": "char_battle_tank", "name": "Battle Tank", "rank": "S", "sub_domain": "Armored", "currency": "Diamond", "price": 1500, "is_new": True, "owned": False, "tagline": "Main Battle Armor // Siege Cannon"},
    {"id": "char_shocktropper", "name": "Shocktropper", "rank": "A", "sub_domain": "Infantry", "currency": "Cash", "price": 500, "is_new": False, "owned": False, "tagline": "Frontline Breacher // Rapid Assault"},
    {"id": "char_combat_medic", "name": "Combat Medic", "rank": "A", "sub_domain": "Support", "currency": "Cash", "price": 450, "is_new": False, "owned": True, "tagline": "Field Bio-Support // Nano Repair"},
    {"id": "char_combat_car", "name": "Combat Car", "rank": "A", "sub_domain": "Armored", "currency": "Cash", "price": 500, "is_new": False, "owned": False, "tagline": "Fast Recon Vehicle // Mobile Turret"},
    {"id": "char_commando", "name": "Commando", "rank": "B", "sub_domain": "Infantry", "currency": "Cash", "price": 250, "is_new": False, "owned": True, "tagline": "Tactical Operative // Standard Rifle"},
]


class CharacterSliceCardWidget(ZZZInteractiveWidget):
    def __init__(
        self,
        char_data: Dict[str, Any],
        index: int = 0,
        width: int = SHOP_CONFIG["slice_width"],
        height: int = SHOP_CONFIG["slice_height"],
        on_select: Optional[Callable[[int], None]] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height, on_click=on_select)
        self.char_data = char_data
        self.index = index
        self.selected = False

        self.rank = str(char_data.get("rank", "A")).upper()
        if self.rank not in RANK_THEMES:
            self.rank = "A"
        self.theme = RANK_THEMES[self.rank]

        self.is_owned = bool(char_data.get("owned", False))
        self.is_new = bool(char_data.get("is_new", False)) and not self.is_owned
        self.currency = str(char_data.get("currency", "Cash"))
        self.price = int(char_data.get("price", 500))

        inner_w = width - 6
        inner_h = max(16, (inner_w * 4) // 3)
        self.port_h = inner_h + 8
        self._portrait_surf = get_cached_unit_image(resolve_portrait_path(char_data), inner_w, inner_h)
        self._bg_surf = UIAssetCache.get_vertical_gradient(
            width, height, self.theme["top"], self.theme["mid"], self.theme["bot"], self.theme["dot"], border_radius=14
        )

        status_txt = SHOP_CONFIG["texts"]["owned_tag"] if self.is_owned else (SHOP_CONFIG["texts"]["new_tag"] if self.is_new else str(char_data.get("sub_domain", "AGENT")).upper())
        status_col = ZZZ_PALETTE["ink_black"] if (self.is_owned or self.is_new) else ZZZ_PALETTE["off_white"]
        price_str = "OWNED" if self.is_owned else f"{'DM' if self.currency.lower() == 'diamond' else 'CASH'} {self.price}"

        self._rank_lbl = UILabel(f"{self.rank}-RANK", font_size=13, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
        self._tag_lbl = UILabel(status_txt, font_size=12, text_color=status_col, is_bold=True, style_scope=style_scope)
        self._name_lbl = UILabel(str(char_data.get("name", "Agent")).upper(), font_size=15, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self._class_lbl = UILabel(str(char_data.get("sub_domain", "UNIT")).upper(), font_size=12, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
        self._price_lbl = UILabel(price_str, font_size=13, text_color=ZZZ_PALETTE["volt_lime"] if self.is_owned else ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)

        for lbl in (self._rank_lbl, self._tag_lbl, self._name_lbl, self._class_lbl, self._price_lbl):
            self.add(lbl)
        self.reposition_children()

    def _trigger_click(self, event: pygame.event.Event):
        if self.on_click:
            self.on_click(self.index)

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

    def reposition_children(self):
        self._rank_lbl.set_position(self.x + 18, self.y + 11)
        self._tag_lbl.set_position(self.x + (self.width - self._tag_lbl.width) // 2, self.y + self.port_h - 10)
        self._name_lbl.set_position(self.x + (self.width - self._name_lbl.width) // 2, self.y + self.port_h + 26)
        self._class_lbl.set_position(self.x + (self.width - self._class_lbl.width) // 2, self.y + self.port_h + 50)
        pill_y = self.y + self.height - 36
        self._price_lbl.set_position(
            self.x + (self.width - self._price_lbl.width) // 2 + (7 if not self.is_owned else 0),
            pill_y + (28 - self._price_lbl.height) // 2
        )

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        draw_y = y + (-5 if (self.selected or self.hovered) else 0)
        radius = 14

        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 4, draw_y + 5, w, h), border_radius=radius)
        surface.blit(self._bg_surf, (x, draw_y))
        pygame.draw.rect(surface, (28, 31, 38), (x + 3, draw_y + 3, w - 6, self.port_h - 8), border_top_left_radius=12, border_top_right_radius=12)
        if self._portrait_surf:
            surface.blit(self._portrait_surf, (x + 3, draw_y + 3))

        lower_top = draw_y + self.port_h
        lower_poly = [(x + 1, lower_top + 14), (x + w - 1, lower_top - 5), (x + w - 1, draw_y + h - radius), (x + 1, draw_y + h - radius)]
        pygame.draw.polygon(surface, ZZZ_PALETTE["asphalt_dark"], lower_poly)
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], (x + 1, draw_y + h - radius * 2, w - 2, radius * 2 - 1), border_bottom_left_radius=radius - 1, border_bottom_right_radius=radius - 1)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 1, lower_top + 14), (x + w - 1, lower_top - 5), 3)

        draw_skew_tag(surface, pygame.Rect(x + 8, draw_y + 9, 76, 22), self.theme["badge"], ZZZ_PALETTE["ink_black"], skew=6)

        tag_w = max(72, self._tag_lbl.width + 24)
        tag_bg = ZZZ_PALETTE["volt_lime"] if self.is_owned else (ZZZ_PALETTE["street_orange"] if self.is_new else ZZZ_PALETTE["card_surface"])
        draw_skew_tag(surface, pygame.Rect(x + (w - tag_w) // 2, lower_top - 12, tag_w, 22), tag_bg, ZZZ_PALETTE["ink_black"], skew=7)

        pill_x, pill_y, pill_w, pill_h = x + 10, draw_y + h - 36, w - 20, 28
        pygame.draw.rect(surface, ZZZ_PALETTE["card_hover"] if self.selected else ZZZ_PALETTE["card_surface"], (pill_x, pill_y, pill_w, pill_h), border_radius=8)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (pill_x, pill_y, pill_w, pill_h), width=1, border_radius=8)
        if not self.is_owned:
            pygame.draw.circle(surface, ZZZ_PALETTE["hot_coral"] if self.currency.lower() == "diamond" else ZZZ_PALETTE["volt_lime"], (pill_x + 14, pill_y + pill_h // 2), 5)

        if self.selected:
            pygame.draw.rect(surface, ZZZ_PALETTE["street_orange"], (x + (w - 54) // 2, draw_y - 5, 54, 6), border_radius=3)
        border_col = ZZZ_PALETTE["volt_lime"] if (self.selected or self.hovered) else ZZZ_PALETTE["border_rim"]
        pygame.draw.rect(surface, border_col, (x, draw_y, w, h), width=3 if self.selected else 2, border_radius=radius)


class CharacterShopPanelWidget(ZZZModalPanel):
    def __init__(
        self,
        characters_data: List[Dict[str, Any]],
        on_purchase_success: Optional[Callable[[Dict[str, Any]], None]] = None,
        sfx_mgr=None,
        width: int = SHOP_CONFIG["modal_width"],
        height: int = SHOP_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        self.cfg = SHOP_CONFIG
        self.characters_data = characters_data
        self.on_purchase_success = on_purchase_success
        self.sfx_mgr = sfx_mgr
        self.selected_index = 0

        super().__init__(
            width=width,
            height=height,
            title=self.cfg["texts"]["title"],
            subtitle=self.cfg["texts"]["subtitle"],
            badge_text=self._format_wallet_text(),
            header_height=68,
            shadow_offset=6,
            style_scope=style_scope
        )

        pad_x = 28
        viewport_w = width - pad_x * 2
        self.scroll_cards = ZZZScrollContainer(width=viewport_w, height=self.cfg["slice_height"] + 24, axis="horizontal", scroll_speed=self.cfg["scroll_step"], show_scrollbar=False)

        slice_w, gap = self.cfg["slice_width"], self.cfg["slice_spacing"]
        total_w = len(characters_data) * slice_w + max(0, len(characters_data) - 1) * gap
        offset_x = max(0, (viewport_w - total_w) // 2)

        self.slice_cards: List[CharacterSliceCardWidget] = []
        for idx, c_data in enumerate(characters_data):
            card = CharacterSliceCardWidget(c_data, index=idx, width=slice_w, height=self.cfg["slice_height"], on_select=self._select_character, style_scope=style_scope)
            self.slice_cards.append(card)
            self.scroll_cards.add_item(card, rel_x=offset_x + idx * (slice_w + gap), rel_y=8)
        self.scroll_cards.set_content_size(total_w)
        self.add(self.scroll_cards)

        self._sel_name_lbl = UILabel("", font_size=17, text_color=ZZZ_PALETTE["volt_lime"], is_bold=True, style_scope=style_scope)
        self._sel_desc_lbl = UILabel("", font_size=13, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
        self._feedback_lbl = UILabel("", font_size=13, text_color=ZZZ_PALETTE["street_orange"], is_bold=True, style_scope=style_scope)
        self._btn_recruit = TacticalButton(self.cfg["texts"]["recruit_btn"], width=216, height=44, is_green=True, on_click=self._on_recruit_click, style_scope=style_scope)

        for w_item in (self._sel_name_lbl, self._sel_desc_lbl, self._feedback_lbl, self._btn_recruit):
            self.add(w_item)

        if self.slice_cards:
            self._select_character(0)
        self.reposition_children()

    def _get_player_profile(self) -> Dict[str, Any]:
        prof = read_db("player", sub_domain="Profile")
        return prof[0] if (isinstance(prof, list) and prof) else (prof if isinstance(prof, dict) else {})

    def _format_wallet_text(self) -> str:
        prof = self._get_player_profile()
        return f"DM {prof.get('Diamond', 0):,}  |  CASH {prof.get('Cash', 0):,}"

    def refresh_wallet(self):
        self.set_badge_text(self._format_wallet_text())

    def _select_character(self, idx: int):
        if self.sfx_mgr:
            self.sfx_mgr.play("UIClick")
        if not (0 <= idx < len(self.slice_cards)):
            return
        self.selected_index = idx
        self._feedback_lbl.set_text("")
        for i, card in enumerate(self.slice_cards):
            card.set_selected(i == idx)

        chosen = self.characters_data[idx]
        is_owned = bool(chosen.get("owned", False))
        cur = str(chosen.get("currency", "Cash")).upper()
        self._sel_name_lbl.set_text(f"[{str(chosen.get('rank', 'A')).upper()}-RANK]  {str(chosen.get('name', 'Agent')).upper()}  //  {str(chosen.get('sub_domain', 'Combat')).upper()}")
        self._sel_desc_lbl.set_text(str(chosen.get("tagline", "Combat Specialist")))

        if is_owned:
            self._btn_recruit._label.set_text("OWNED // READY")
            self._btn_recruit.normal_bg = ZZZ_PALETTE["card_surface"]
            self._btn_recruit.normal_text_color = ZZZ_PALETTE["volt_lime"]
            self._btn_recruit._label.set_color(ZZZ_PALETTE["volt_lime"])
        else:
            short_cur = "DM" if cur == "DIAMOND" else "CASH"
            self._btn_recruit._label.set_text(f"RECRUIT ({short_cur} {int(chosen.get('price', 0))})")
            self._btn_recruit.normal_bg = ZZZ_PALETTE["volt_lime"]
            self._btn_recruit.normal_text_color = ZZZ_PALETTE["ink_black"]
            self._btn_recruit._label.set_color(ZZZ_PALETTE["ink_black"])
        self._btn_recruit.reposition_children()

    def _on_recruit_click(self, event):
        if not (0 <= self.selected_index < len(self.characters_data)):
            return
        chosen = self.characters_data[self.selected_index]
        if chosen.get("owned", False):
            self._feedback_lbl.set_color(ZZZ_PALETTE["volt_lime"])
            self._feedback_lbl.set_text("AGENT ALREADY IN ROSTER")
            self.reposition_children()
            return

        currency_key = "Diamond" if str(chosen.get("currency", "Cash")).lower() == "diamond" else "Cash"
        price = int(chosen.get("price", 0))
        balance = int(self._get_player_profile().get(currency_key, 0))

        if balance < price:
            self._feedback_lbl.set_color(ZZZ_PALETTE["hot_coral"])
            self._feedback_lbl.set_text(f"INSUFFICIENT {currency_key.upper()} ({balance}/{price})")
            self.reposition_children()
            return

        try:
            write_db("player", sub_domain="Profile", key=currency_key, value=balance - price)
        except Exception as e:
            print(f"[ShopFactory] Warning update saldo '{currency_key}': {e}")

        self.slice_cards[self.selected_index].refresh_ownership(True)
        self._select_character(self.selected_index)
        self.refresh_wallet()
        self._feedback_lbl.set_color(ZZZ_PALETTE["volt_lime"])
        self._feedback_lbl.set_text(f"RECRUITED: {str(chosen.get('name', 'AGENT')).upper()}")
        self.reposition_children()
        if self.on_purchase_success:
            self.on_purchase_success(chosen)

    def reposition_children(self):
        super().reposition_children()
        if not hasattr(self, "scroll_cards"):
            return
        pad_x = 28
        self.scroll_cards.set_position(self.x + pad_x, self.y + 82)
        footer_y = self.y + self.height - 78
        self._sel_name_lbl.set_position(self.x + pad_x + 16, footer_y + 10)
        self._sel_desc_lbl.set_position(self.x + pad_x + 16, footer_y + 38)
        self._btn_recruit.set_position(self.x + self.width - pad_x - self._btn_recruit.width - 12, footer_y + 10)
        self._feedback_lbl.set_position(self._btn_recruit.x - self._feedback_lbl.width - 20, footer_y + (64 - self._feedback_lbl.height) // 2)

    def do_render(self, surface: pygame.Surface):
        super().do_render(surface)
        pad_x = 28
        footer_y = self.y + self.height - 78
        footer_rect = pygame.Rect(self.x + pad_x, footer_y, self.width - pad_x * 2, 64)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], footer_rect, border_radius=12)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], footer_rect, width=1, border_radius=12)
        pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"], (self.x + pad_x, footer_y, 7, 64), border_top_left_radius=12, border_bottom_left_radius=12)


class ShopFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def _load_characters(self) -> List[Dict[str, Any]]:
        prof = read_db("player", sub_domain="Profile")
        if isinstance(prof, list) and prof:
            prof = prof[0]
        owned_ids = set(prof.get("OwnedCharacters", [])) if isinstance(prof, dict) else set()
        return [{**item, "owned": item["owned"] or (item["id"] in owned_ids)} for item in DEFAULT_SHOP_CHARACTERS]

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
        return CharacterShopPanelWidget(
            characters_data=self._load_characters(),
            on_purchase_success=self._persist_owned_character,
            sfx_mgr=self.factory.sfx_mgr,
            style_scope=self.factory.style_scope
        )