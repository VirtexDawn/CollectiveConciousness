import pygame
from typing import Optional, Dict, Callable, List, Tuple, Any
from .UIFactory import (
    UIFactory,
    UIAssetCache,
    ZZZInteractiveWidget,
    ZZZModalPanel,
    ZZZScrollContainer,
    CurrencyCostRowWidget,
    UIWidget,
    UILabel,
    TacticalButton,
    ZZZ_PALETTE,
    draw_skew_tag,
    resolve_portrait_path,
    get_cached_unit_image,
)
from ..Database.Database import read_db, write_db, UnitConstruct

SHOP_CONFIG = {
    "texts": {
        "title": "SIGNAL SEARCH  //  LOCKED AGENTS",
        "subtitle": "UNRECRUITED UNIT DATABASE  //  SCROLL HORIZONTALLY TO BROWSE",
        "recruit_btn": "RECRUIT",
        "new_tag": "LOCKED",
        "owned_tag": "UNLOCKED",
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

TIER_THEMES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "I": RANK_THEMES["B"],
    "II": RANK_THEMES["A"],
    "III": RANK_THEMES["S"],
}

DEFAULT_SHOP_CHARACTERS: List[Dict[str, Any]] = []

CURRENCY_SHORT_LABELS: Dict[str, str] = {
    "Blueprint": "BP",
    "Diamond": "DM",
    "Cash": "CASH",
}

CURRENCY_ORDER: Tuple[str, ...] = ("Blueprint", "Diamond", "Cash")


def _int_to_roman(num: int) -> str:
    """Mengonversi kedalaman level Evo Tree (1, 2, 3, ...) menjadi angka Romawi (I, II, III, ...)."""
    num = max(1, int(num))
    val_map = [
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    ]
    res: List[str] = []
    for val, sym in val_map:
        while num >= val:
            res.append(sym)
            num -= val
    return "".join(res)


def _compute_evo_tree_tiers(research_list: List[Dict[str, Any]]) -> Dict[str, Tuple[int, str]]:
    """
    Menghitung kedalaman Evo Tree tiap node research berdasarkan rantai `parent`.
    Root (`parent is None`) = Tier I (depth 1), anak langsung = Tier II (depth 2), dst.
    """
    nodes_by_name: Dict[str, Dict[str, Any]] = {}
    for r in research_list:
        if isinstance(r, dict) and r.get("name"):
            nodes_by_name[str(r["name"]).strip()] = r

    tier_map: Dict[str, Tuple[int, str]] = {}
    for name in nodes_by_name:
        depth = 1
        visited = {name}
        curr_parent = nodes_by_name[name].get("parent")
        while curr_parent and str(curr_parent).strip() in nodes_by_name and str(curr_parent).strip() not in visited:
            p_key = str(curr_parent).strip()
            visited.add(p_key)
            depth += 1
            curr_parent = nodes_by_name[p_key].get("parent")
        tier_map[name] = (depth, _int_to_roman(depth))

    return tier_map


def _get_tier_theme(tier_depth: int, tier_roman: str) -> Dict[str, Tuple[int, int, int]]:
    if tier_roman in TIER_THEMES:
        return TIER_THEMES[tier_roman]
    if tier_depth <= 1:
        return RANK_THEMES["B"]
    if tier_depth == 2:
        return RANK_THEMES["A"]
    return RANK_THEMES["S"]


def _normalize_cost_dict(research_data: Dict[str, Any], unit_data: Dict[str, Any]) -> Dict[str, int]:
    """Mengambil dictionary Cost (`Blueprint`, `Diamond`, `Cash`) dari record research/units DB."""
    raw_cost = research_data.get("Cost")
    if not isinstance(raw_cost, dict) or not raw_cost:
        raw_cost = unit_data.get("Cost")

    normalized: Dict[str, int] = {}
    if isinstance(raw_cost, dict):
        key_aliases = {
            "blueprint": "Blueprint",
            "bp": "Blueprint",
            "diamond": "Diamond",
            "diamonds": "Diamond",
            "dm": "Diamond",
            "cash": "Cash",
        }
        temp_map: Dict[str, int] = {}
        for k, v in raw_cost.items():
            canonical = key_aliases.get(str(k).strip().lower(), str(k).strip())
            try:
                amount = int(v)
                if amount > 0:
                    temp_map[canonical] = amount
            except (ValueError, TypeError):
                continue

        for cur in CURRENCY_ORDER:
            if cur in temp_map:
                normalized[cur] = temp_map.pop(cur)
        for cur, amount in temp_map.items():
            normalized[cur] = amount

    return normalized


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

        self.tier = str(char_data.get("tier", "I")).upper()
        self.tier_depth = int(char_data.get("tier_depth", 1))
        self.theme = _get_tier_theme(self.tier_depth, self.tier)

        self.is_owned = bool(char_data.get("owned", False))
        self.is_new = bool(char_data.get("is_new", True)) and not self.is_owned
        self.cost: Dict[str, int] = dict(char_data.get("cost") or {})

        inner_w = width - 6
        inner_h = max(16, (inner_w * 4) // 3)
        self.port_h = inner_h + 8
        self._portrait_surf = get_cached_unit_image(resolve_portrait_path(char_data), inner_w, inner_h)
        self._bg_surf = UIAssetCache.get_vertical_gradient(
            width, height, self.theme["top"], self.theme["mid"], self.theme["bot"], self.theme["dot"], border_radius=14
        )

        status_txt = SHOP_CONFIG["texts"]["owned_tag"] if self.is_owned else SHOP_CONFIG["texts"]["new_tag"]
        status_col = ZZZ_PALETTE["ink_black"] if self.is_owned else ZZZ_PALETTE["off_white"]

        self._tier_lbl = UILabel(f"TIER {self.tier}", font_size=13, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
        self._tag_lbl = UILabel(status_txt, font_size=12, text_color=status_col, is_bold=True, style_scope=style_scope)
        self._name_lbl = UILabel(str(char_data.get("name", "Agent")).upper(), font_size=15, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self._class_lbl = UILabel(str(char_data.get("sub_domain", "UNIT")).upper(), font_size=12, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)

        self._price_row = CurrencyCostRowWidget(
            amounts=self.cost,
            icon_size=14,
            font_size=12,
            text_color=ZZZ_PALETTE["off_white"],
            item_spacing=8,
            icon_gap=3,
            show_zero=False,
            empty_text="FREE",
            style_scope=style_scope
        )
        self._status_price_lbl = UILabel(
            "UNLOCKED",
            font_size=12,
            text_color=ZZZ_PALETTE["volt_lime"],
            is_bold=True,
            style_scope=style_scope
        )
        self._price_row.visible = not self.is_owned
        self._status_price_lbl.visible = self.is_owned

        for child in (self._tier_lbl, self._tag_lbl, self._name_lbl, self._class_lbl, self._price_row, self._status_price_lbl):
            self.add(child)
        self.reposition_children()

    def _get_lift_offset(self) -> int:
        return -5 if (self.selected or self.hovered) else 0

    def _on_hover_changed(self, hovered: bool):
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
            self._price_row.visible = False
            self._status_price_lbl.visible = True
        self.reposition_children()

    def set_selected(self, selected: bool):
        if self.selected != selected:
            self.selected = selected
            self.reposition_children()

    def reposition_children(self):
        base_y = self.y + self._get_lift_offset()
        badge_w = max(76, self._tier_lbl.width + 20)
        self._tier_lbl.set_position(
            self.x + 8 + (badge_w - self._tier_lbl.width) // 2,
            base_y + 9 + (22 - self._tier_lbl.height) // 2
        )
        self._tag_lbl.set_position(
            self.x + (self.width - self._tag_lbl.width) // 2,
            base_y + self.port_h - 12 + (22 - self._tag_lbl.height) // 2
        )
        self._name_lbl.set_position(self.x + (self.width - self._name_lbl.width) // 2, base_y + self.port_h + 26)
        self._class_lbl.set_position(self.x + (self.width - self._class_lbl.width) // 2, base_y + self.port_h + 50)

        pill_y = base_y + self.height - 36
        self._price_row.set_position(
            self.x + (self.width - self._price_row.width) // 2,
            pill_y + (28 - self._price_row.height) // 2
        )
        self._status_price_lbl.set_position(
            self.x + (self.width - self._status_price_lbl.width) // 2,
            pill_y + (28 - self._status_price_lbl.height) // 2
        )

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        draw_y = y + self._get_lift_offset()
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

        badge_w = max(76, self._tier_lbl.width + 20)
        draw_skew_tag(surface, pygame.Rect(x + 8, draw_y + 9, badge_w, 22), self.theme["badge"], ZZZ_PALETTE["ink_black"], skew=6)

        tag_w = max(72, self._tag_lbl.width + 24)
        tag_bg = ZZZ_PALETTE["volt_lime"] if self.is_owned else ZZZ_PALETTE["street_orange"]
        draw_skew_tag(surface, pygame.Rect(x + (w - tag_w) // 2, lower_top - 12, tag_w, 22), tag_bg, ZZZ_PALETTE["ink_black"], skew=7)

        pill_x, pill_y, pill_w, pill_h = x + 10, draw_y + h - 36, w - 20, 28
        pygame.draw.rect(surface, ZZZ_PALETTE["card_hover"] if self.selected else ZZZ_PALETTE["card_surface"], (pill_x, pill_y, pill_w, pill_h), border_radius=8)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (pill_x, pill_y, pill_w, pill_h), width=1, border_radius=8)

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
            badge_text="",
            header_height=68,
            shadow_offset=6,
            style_scope=style_scope
        )

        # Wallet dengan ikon Blueprint, Diamond, Cash pada header kanan atas
        self._wallet_row = CurrencyCostRowWidget(
            amounts=self._get_wallet_dict(),
            icon_size=16,
            font_size=13,
            text_color=ZZZ_PALETTE["ink_black"],
            item_spacing=14,
            icon_gap=5,
            show_zero=True,
            empty_text="",
            style_scope=style_scope
        )
        self.add(self._wallet_row)

        pad_x = 28
        viewport_w = width - pad_x * 2
        slice_w, gap = self.cfg["slice_width"], self.cfg["slice_spacing"]
        total_w = len(characters_data) * slice_w + max(0, len(characters_data) - 1) * gap
        self._needs_horizontal_scroll = total_w > viewport_w

        self.scroll_cards = ZZZScrollContainer(
            width=viewport_w,
            height=self.cfg["slice_height"] + 28,
            axis="horizontal",
            scroll_speed=self.cfg["scroll_step"],
            show_scrollbar=self._needs_horizontal_scroll
        )

        offset_x = max(4, (viewport_w - total_w) // 2) if not self._needs_horizontal_scroll else 4

        self.slice_cards: List[CharacterSliceCardWidget] = []
        for idx, c_data in enumerate(characters_data):
            card = CharacterSliceCardWidget(
                c_data,
                index=idx,
                width=slice_w,
                height=self.cfg["slice_height"],
                on_select=self._select_character,
                style_scope=style_scope
            )
            self.slice_cards.append(card)
            self.scroll_cards.add_item(card, rel_x=offset_x + idx * (slice_w + gap), rel_y=8)

        self.scroll_cards.set_content_size(total_w + offset_x * 2)
        self.add(self.scroll_cards)

        self._btn_scroll_left: Optional[TacticalButton] = None
        self._btn_scroll_right: Optional[TacticalButton] = None
        if self._needs_horizontal_scroll:
            self._btn_scroll_left = TacticalButton(
                "<",
                width=36,
                height=36,
                on_click=lambda e=None: self._scroll_horizontal(-self.cfg["scroll_step"]),
                style_scope=style_scope
            )
            self._btn_scroll_right = TacticalButton(
                ">",
                width=36,
                height=36,
                on_click=lambda e=None: self._scroll_horizontal(self.cfg["scroll_step"]),
                style_scope=style_scope
            )
            self.add(self._btn_scroll_left)
            self.add(self._btn_scroll_right)

        self._empty_lbl = UILabel(
            "ALL DATABASE UNITS UNLOCKED  //  NO LOCKED AGENTS REMAINING",
            font_size=18,
            text_color=ZZZ_PALETTE["volt_lime"],
            is_bold=True,
            style_scope=style_scope
        )
        if not self.slice_cards:
            self.add(self._empty_lbl)

        self._sel_name_lbl = UILabel("", font_size=17, text_color=ZZZ_PALETTE["volt_lime"], is_bold=True, style_scope=style_scope)
        self._sel_desc_lbl = UILabel("", font_size=13, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
        self._footer_cost_row = CurrencyCostRowWidget(
            amounts={},
            icon_size=15,
            font_size=13,
            text_color=ZZZ_PALETTE["off_white"],
            item_spacing=10,
            icon_gap=4,
            show_zero=False,
            empty_text="FREE",
            style_scope=style_scope
        )
        self._feedback_lbl = UILabel("", font_size=13, text_color=ZZZ_PALETTE["street_orange"], is_bold=True, style_scope=style_scope)
        self._btn_recruit = TacticalButton(
            self.cfg["texts"]["recruit_btn"],
            width=292,
            height=44,
            is_green=True,
            on_click=self._on_recruit_click,
            style_scope=style_scope
        )
        self._btn_cost_row = CurrencyCostRowWidget(
            amounts={},
            icon_size=15,
            font_size=13,
            text_color=ZZZ_PALETTE["ink_black"],
            item_spacing=8,
            icon_gap=3,
            show_zero=False,
            empty_text="FREE",
            style_scope=style_scope
        )

        for w_item in (self._sel_name_lbl, self._sel_desc_lbl, self._footer_cost_row, self._feedback_lbl, self._btn_recruit, self._btn_cost_row):
            self.add(w_item)

        if self.slice_cards:
            self._select_character(0)
        else:
            self._sel_name_lbl.set_text("ROSTER COMPLETE")
            self._sel_desc_lbl.set_text("Every unit in the database has been unlocked.")
            self._footer_cost_row.visible = False
            self._btn_cost_row.visible = False
            self._btn_recruit._label.set_text("ALL UNLOCKED")
            self._btn_recruit.normal_bg = ZZZ_PALETTE["card_surface"]
            self._btn_recruit.normal_text_color = ZZZ_PALETTE["volt_lime"]
            self._btn_recruit._label.set_color(ZZZ_PALETTE["volt_lime"])
            self._btn_recruit.reposition_children()

        self.reposition_children()

    def _scroll_horizontal(self, delta_x: int):
        if hasattr(self.scroll_cards, "scroll_by"):
            self.scroll_cards.scroll_by(delta_x)
        elif hasattr(self.scroll_cards, "scroll_offset"):
            max_scroll = max(0, getattr(self.scroll_cards, "content_size", 0) - self.scroll_cards.width)
            self.scroll_cards.scroll_offset = max(0, min(max_scroll, self.scroll_cards.scroll_offset + delta_x))
            if hasattr(self.scroll_cards, "reposition_children"):
                self.scroll_cards.reposition_children()

    def _ensure_card_visible(self, idx: int):
        if not self._needs_horizontal_scroll or not (0 <= idx < len(self.slice_cards)):
            return
        step = self.cfg["slice_width"] + self.cfg["slice_spacing"]
        card_left = 4 + idx * step
        card_right = card_left + self.cfg["slice_width"]
        cur_scroll = getattr(self.scroll_cards, "scroll_offset", 0)
        view_w = self.scroll_cards.width

        if card_left < cur_scroll:
            self._scroll_horizontal(card_left - cur_scroll - 8)
        elif card_right > cur_scroll + view_w:
            self._scroll_horizontal(card_right - (cur_scroll + view_w) + 8)

    def _get_player_profile(self, use_cache: bool = True) -> Dict[str, Any]:
        prof = read_db("player", sub_domain="Profile", use_cache=use_cache)
        return prof[0] if (isinstance(prof, list) and prof) else (prof if isinstance(prof, dict) else {})

    def _get_wallet_dict(self) -> Dict[str, int]:
        prof = self._get_player_profile()
        return {
            "Blueprint": int(prof.get("Blueprint", 0)),
            "Diamond": int(prof.get("Diamond", 0)),
            "Cash": int(prof.get("Cash", 0)),
        }

    def refresh_wallet(self):
        if hasattr(self, "_wallet_row"):
            self._wallet_row.set_amounts(self._get_wallet_dict())
            self.reposition_children()

    def _select_character(self, idx: int):
        if self.sfx_mgr:
            self.sfx_mgr.play("UIClick")
        if not (0 <= idx < len(self.slice_cards)):
            return
        self.selected_index = idx
        self._feedback_lbl.set_text("")
        for i, card in enumerate(self.slice_cards):
            card.set_selected(i == idx)
        self._ensure_card_visible(idx)

        chosen = self.characters_data[idx]
        is_owned = bool(chosen.get("owned", False))
        tier_str = str(chosen.get("tier", "I")).upper()
        cost_dict: Dict[str, int] = dict(chosen.get("cost") or {})

        self._sel_name_lbl.set_text(
            f"[TIER {tier_str}]  {str(chosen.get('name', 'Agent')).upper()}  //  {str(chosen.get('sub_domain', 'Combat')).upper()}"
        )
        self._sel_desc_lbl.set_text(f"{chosen.get('tagline', 'Combat Specialist')}   |   COST:")
        self._footer_cost_row.set_amounts(cost_dict)
        self._footer_cost_row.visible = True

        if is_owned:
            self._btn_cost_row.visible = False
            self._btn_recruit._label.set_text("UNLOCKED // READY")
            self._btn_recruit.normal_bg = ZZZ_PALETTE["card_surface"]
            self._btn_recruit.normal_text_color = ZZZ_PALETTE["volt_lime"]
            self._btn_recruit._label.set_color(ZZZ_PALETTE["volt_lime"])
            self._btn_recruit.reposition_children()
        else:
            self._btn_recruit._label.set_text("RECRUIT")
            self._btn_recruit.normal_bg = ZZZ_PALETTE["volt_lime"]
            self._btn_recruit.normal_text_color = ZZZ_PALETTE["ink_black"]
            self._btn_recruit._label.set_color(ZZZ_PALETTE["ink_black"])
            self._btn_cost_row.set_amounts(cost_dict)
            self._btn_cost_row.visible = True

        self.reposition_children()

    def _on_recruit_click(self, event):
        if not (0 <= self.selected_index < len(self.characters_data)):
            return
        chosen = self.characters_data[self.selected_index]
        if chosen.get("owned", False):
            self._feedback_lbl.set_color(ZZZ_PALETTE["volt_lime"])
            self._feedback_lbl.set_text("AGENT ALREADY UNLOCKED")
            self.reposition_children()
            return

        cost_dict: Dict[str, int] = dict(chosen.get("cost") or {})
        prof = self._get_player_profile(use_cache=False)

        missing_parts: List[str] = []
        updated_balances: Dict[str, int] = {}
        for cur_key, req_amount in cost_dict.items():
            if req_amount <= 0:
                continue
            cur_bal = int(prof.get(cur_key, 0))
            if cur_bal < req_amount:
                short = CURRENCY_SHORT_LABELS.get(cur_key, cur_key.upper())
                missing_parts.append(f"{short} ({cur_bal}/{req_amount})")
            else:
                updated_balances[cur_key] = cur_bal - req_amount

        if missing_parts:
            self._feedback_lbl.set_color(ZZZ_PALETTE["hot_coral"])
            self._feedback_lbl.set_text(f"INSUFFICIENT: {', '.join(missing_parts)}")
            self.reposition_children()
            return

        if updated_balances:
            prof_name = prof.get("name") or "Profile"
            try:
                write_db("player", name=prof_name, **updated_balances)
            except Exception as e:
                print(f"[ShopFactory] Warning update saldo player: {e}")

        self.slice_cards[self.selected_index].refresh_ownership(True)
        self._select_character(self.selected_index)
        self.refresh_wallet()
        self._feedback_lbl.set_color(ZZZ_PALETTE["volt_lime"])
        self._feedback_lbl.set_text(f"UNLOCKED: {str(chosen.get('name', 'AGENT')).upper()}")
        self.reposition_children()
        if self.on_purchase_success:
            self.on_purchase_success(chosen)

    def reposition_children(self):
        super().reposition_children()
        if hasattr(self, "_wallet_row"):
            right_cursor = self.x + self.width - 18
            if self._btn_close:
                right_cursor -= (self._btn_close.width + 14)
            self._wallet_row.set_position(
                right_cursor - self._wallet_row.width - 14,
                self.y + (self.header_height - self._wallet_row.height) // 2
            )

        if not hasattr(self, "scroll_cards"):
            return
        pad_x = 28
        self.scroll_cards.set_position(self.x + pad_x, self.y + 82)

        if self._btn_scroll_left and self._btn_scroll_right:
            nav_y = self.y + 82 + (self.cfg["slice_height"] - 36) // 2
            self._btn_scroll_left.set_position(self.x + 8, nav_y)
            self._btn_scroll_right.set_position(self.x + self.width - 44, nav_y)

        if not self.slice_cards and hasattr(self, "_empty_lbl"):
            self._empty_lbl.set_position(
                self.x + (self.width - self._empty_lbl.width) // 2,
                self.y + 82 + self.cfg["slice_height"] // 2
            )

        footer_y = self.y + self.height - 78
        self._sel_name_lbl.set_position(self.x + pad_x + 16, footer_y + 10)
        self._sel_desc_lbl.set_position(self.x + pad_x + 16, footer_y + 38)
        if hasattr(self, "_footer_cost_row") and self._footer_cost_row.visible:
            self._footer_cost_row.set_position(
                self._sel_desc_lbl.x + self._sel_desc_lbl.width + 8,
                footer_y + 38 + (self._sel_desc_lbl.height - self._footer_cost_row.height) // 2
            )

        self._btn_recruit.set_position(self.x + self.width - pad_x - self._btn_recruit.width - 12, footer_y + 10)
        if hasattr(self, "_btn_cost_row") and self._btn_cost_row.visible:
            press_off = 2 if self._btn_recruit.pressed else 0
            combined_w = self._btn_recruit._label.width + 10 + self._btn_cost_row.width
            start_bx = self._btn_recruit.x + (self._btn_recruit.width - combined_w) // 2 + press_off
            self._btn_recruit._label.set_position(
                start_bx,
                self._btn_recruit.y + (self._btn_recruit.height - self._btn_recruit._label.height) // 2 + press_off
            )
            self._btn_cost_row.set_position(
                start_bx + self._btn_recruit._label.width + 10,
                self._btn_recruit.y + (self._btn_recruit.height - self._btn_cost_row.height) // 2 + press_off
            )

        self._feedback_lbl.set_position(self._btn_recruit.x - self._feedback_lbl.width - 20, footer_y + (64 - self._feedback_lbl.height) // 2)

    def do_render(self, surface: pygame.Surface):
        super().do_render(surface)
        if hasattr(self, "_wallet_row") and self._wallet_row.width > 0:
            pill_w = self._wallet_row.width + 28
            pill_h = 28
            pill_rect = pygame.Rect(self._wallet_row.x - 14, self.y + (self.header_height - pill_h) // 2, pill_w, pill_h)
            draw_skew_tag(surface, pill_rect, self.badge_bg, ZZZ_PALETTE["ink_black"], skew=7)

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
        """Memuat seluruh unit dari database yang belum di-unlock beserta Cost & Tier Evo Tree."""
        all_units = read_db("units")
        all_research = read_db("research")

        units_list = all_units if isinstance(all_units, list) else []
        research_list = all_research if isinstance(all_research, list) else []

        evo_tier_map = _compute_evo_tree_tiers(research_list)

        units_by_id: Dict[int, Dict[str, Any]] = {}
        units_by_norm_name: Dict[str, Dict[str, Any]] = {}
        for u in units_list:
            if not isinstance(u, dict):
                continue
            uid = u.get("UnitID") if u.get("UnitID") is not None else u.get("unit_id")
            if uid is not None:
                units_by_id[int(uid)] = u
            u_name = str(u.get("Name") or u.get("name") or "").strip()
            if u_name:
                units_by_norm_name[u_name.lower()] = u
                units_by_norm_name[u_name.lower().replace(" ", "")] = u

        locked_items: List[Dict[str, Any]] = []
        seen_unit_ids = set()
        seen_names = set()

        for r in research_list:
            if not isinstance(r, dict):
                continue
            r_name = str(r.get("name") or "").strip()
            uid = r.get("UnitID")
            if uid is not None:
                seen_unit_ids.add(int(uid))
            if r_name:
                seen_names.add(r_name.lower())
                seen_names.add(r_name.lower().replace(" ", ""))

            if bool(r.get("unlocked", False)):
                continue

            u_data: Dict[str, Any] = {}
            if uid is not None and int(uid) in units_by_id:
                u_data = units_by_id[int(uid)]
            elif r_name.lower() in units_by_norm_name:
                u_data = units_by_norm_name[r_name.lower()]
            elif r_name.lower().replace(" ", "") in units_by_norm_name:
                u_data = units_by_norm_name[r_name.lower().replace(" ", "")]
            else:
                constructed = UnitConstruct(uid if uid is not None else r_name)
                if isinstance(constructed, dict):
                    u_data = constructed

            display_name = str(u_data.get("Name") or u_data.get("name") or r_name or "Unit")
            sub_domain = str(u_data.get("sub_domain") or r.get("sub_domain") or "Combat")
            tier_depth, tier_roman = evo_tier_map.get(r_name, (1, "I"))
            cost_dict = _normalize_cost_dict(r, u_data)
            parent_name = r.get("parent")
            branch_info = f"Evolves from {parent_name}" if parent_name else "Root Node"

            tagline = str(
                u_data.get("Description")
                or u_data.get("Tagline")
                or f"Tier {tier_roman} {sub_domain}  //  {branch_info}"
            )

            locked_items.append({
                "id": f"unit_{uid}" if uid is not None else r_name,
                "research_name": r_name,
                "unit_id": uid,
                "name": display_name,
                "Name": display_name,
                "Portrait": u_data.get("Portrait", ""),
                "tier": tier_roman,
                "tier_depth": tier_depth,
                "sub_domain": sub_domain,
                "cost": cost_dict,
                "is_new": True,
                "owned": False,
                "tagline": tagline,
            })

        for u in units_list:
            if not isinstance(u, dict):
                continue
            uid = u.get("UnitID") if u.get("UnitID") is not None else u.get("unit_id")
            u_name = str(u.get("Name") or u.get("name") or "").strip()
            if (uid is not None and int(uid) in seen_unit_ids) or (u_name.lower() in seen_names) or (u_name.lower().replace(" ", "") in seen_names):
                continue

            sub_domain = str(u.get("sub_domain") or "Combat")
            raw_tier = u.get("Tier")
            if isinstance(raw_tier, int):
                tier_depth, tier_roman = max(1, raw_tier), _int_to_roman(raw_tier)
            elif isinstance(raw_tier, str) and raw_tier.strip():
                tier_roman = raw_tier.strip().upper()
                tier_depth = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}.get(tier_roman, 1)
            else:
                tier_depth, tier_roman = 1, "I"

            cost_dict = _normalize_cost_dict({}, u)
            locked_items.append({
                "id": f"unit_{uid}" if uid is not None else u_name,
                "research_name": u_name,
                "unit_id": uid,
                "name": u_name,
                "Name": u_name,
                "Portrait": u.get("Portrait", ""),
                "tier": tier_roman,
                "tier_depth": tier_depth,
                "sub_domain": sub_domain,
                "cost": cost_dict,
                "is_new": True,
                "owned": False,
                "tagline": str(u.get("Description") or f"Tier {tier_roman} {sub_domain} Specialist"),
            })

        return locked_items

    def _persist_unlocked_unit(self, char_item: dict):
        """Menandai unit sebagai unlocked=True di tabel research setelah direkrut."""
        research_name = char_item.get("research_name") or char_item.get("name")
        if research_name:
            write_db("research", name=research_name, unlocked=True)

    def create_shop_page(self) -> UIWidget:
        return CharacterShopPanelWidget(
            characters_data=self._load_characters(),
            on_purchase_success=self._persist_unlocked_unit,
            sfx_mgr=self.factory.sfx_mgr,
            style_scope=self.factory.style_scope
        )