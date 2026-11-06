import pygame
from typing import Optional, Dict, List, Callable
from .UIFactory import UIFactory, UIWidget, UILabel
from ..Essentials.JSONManager import JSONManager

SHOP_CONFIG = {
    "texts": {
        "title": "Store",
        "market_title": "Exchange market",
        "tab_market_label": "Market",
        "exchange_arrow": "-->",
    },
    "modal_width": 620,
    "modal_height": 380,
    "card_width": 210,
    "card_height": 100,
    "card_start_x": 155,
    "card_start_y": 95,
    "card_spacing_x": 222,
    "card_spacing_y": 112,
}


class ExchangeCardWidget(UIWidget):
    """Widget Card Penukaran Resource di Exchange Market."""

    def __init__(
        self,
        from_text: str,
        to_text: str,
        ratio_text: str,
        width: int = SHOP_CONFIG["card_width"],
        height: int = SHOP_CONFIG["card_height"],
        on_click: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}
        self.on_click = on_click
        self.hovered = False
        txt_cfg = SHOP_CONFIG["texts"]

        self._lbl_from = UILabel(text=from_text, font_size=11, text_color=(100, 200, 250), is_bold=True, style_scope=self.style_scope)
        self._lbl_arrow = UILabel(text=txt_cfg["exchange_arrow"], font_size=14, text_color=(230, 230, 230), is_bold=True, style_scope=self.style_scope)
        self._lbl_to = UILabel(text=to_text, font_size=11, text_color=(255, 215, 80), is_bold=True, style_scope=self.style_scope)
        self._lbl_ratio = UILabel(text=ratio_text, font_size=10, text_color=(200, 205, 215), is_bold=True, style_scope=self.style_scope)

        self.add(self._lbl_from)
        self.add(self._lbl_arrow)
        self.add(self._lbl_to)
        self.add(self._lbl_ratio)
        self.reposition_children()

    def reposition_children(self):
        self._lbl_from.set_position(self.x + 14, self.y + 22)
        self._lbl_arrow.set_position(self.x + (self.width - self._lbl_arrow.width) // 2, self.y + 22)
        self._lbl_to.set_position(self.x + self.width - self._lbl_to.width - 14, self.y + 22)
        self._lbl_ratio.set_position(self.x + (self.width - self._lbl_ratio.width) // 2, self.y + self.height - 20)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False
        if event.type == pygame.MOUSEMOTION:
            old_hover = self.hovered
            self.hovered = self.rect.collidepoint(event.pos)
            if old_hover != self.hovered:
                self.mark_dirty()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                if self.on_click:
                    self.on_click(event)
                return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        bg_color = (32, 38, 48) if not self.hovered else (45, 54, 68)
        pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=4)
        pygame.draw.rect(surface, (18, 22, 28), (x, y + h - 26, w, 26), border_bottom_left_radius=4, border_bottom_right_radius=4)

        border_color = (80, 200, 240) if self.hovered else (55, 68, 85)
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=1, border_radius=4)


class ShopPanelWidget(UIWidget):
    """Panel Modal Store / Shop membaca teks dari SHOP_CONFIG."""

    def __init__(
        self,
        shop_data: Dict,
        width: int = SHOP_CONFIG["modal_width"],
        height: int = SHOP_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}
        self.shop_data = shop_data
        self.cfg = SHOP_CONFIG
        txt_cfg = self.cfg["texts"]

        self._title = UILabel(text=txt_cfg["title"], font_size=16, text_color=(230, 235, 240), is_bold=True, style_scope=self.style_scope)
        self._market_title = UILabel(text=txt_cfg["market_title"], font_size=14, text_color=(240, 240, 240), is_bold=True, style_scope=self.style_scope)
        self._tab_market_lbl = UILabel(text=txt_cfg["tab_market_label"], font_size=12, text_color=(255, 200, 50), is_bold=True, style_scope=self.style_scope)

        self.add(self._title)
        self.add(self._market_title)
        self.add(self._tab_market_lbl)

        self._build_exchange_cards()
        self.reposition_children()

    def _build_exchange_cards(self):
        items = self.shop_data.get("exchange_items", [])
        sx = self.cfg["card_start_x"]
        sy = self.cfg["card_start_y"]
        sp_x = self.cfg["card_spacing_x"]
        sp_y = self.cfg["card_spacing_y"]

        for idx, item in enumerate(items):
            row = idx // 2
            col = idx % 2
            card = ExchangeCardWidget(
                from_text=item.get("from_res", ""),
                to_text=item.get("to_res", ""),
                ratio_text=item.get("ratio_text", ""),
                width=self.cfg["card_width"],
                height=self.cfg["card_height"],
                style_scope=self.style_scope
            )
            card.set_position(sx + col * sp_x, sy + row * sp_y)
            self.add(card)

    def reposition_children(self):
        self._title.set_position(self.x + 16, self.y + 12)
        self._tab_market_lbl.set_position(self.x + 46, self.y + 58)
        self._market_title.set_position(self.x + 155, self.y + 54)

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        colors_cfg = self.style_scope.get("colors", {})
        bg_color = tuple(colors_cfg.get("panel_bg", [22, 27, 34]))
        accent_cyan = tuple(colors_cfg.get("accent_cyan", [80, 200, 240]))

        pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=6)
        pygame.draw.rect(surface, (55, 68, 85), (x, y, w, h), width=1, border_radius=6)
        pygame.draw.line(surface, accent_cyan, (x + 4, y), (x + w - 4, y), 2)

        pygame.draw.line(surface, (45, 55, 68), (x + 2, y + 42), (x + w - 2, y + 42), 1)

        pygame.draw.rect(surface, (18, 22, 28), (x + 14, y + 50, 125, 315), border_radius=4)
        pygame.draw.rect(surface, (45, 55, 68), (x + 14, y + 50, 125, 315), width=1, border_radius=4)

        pygame.draw.rect(surface, (35, 42, 52), (x + 18, y + 54, 117, 32), border_radius=3)
        pygame.draw.rect(surface, accent_cyan, (x + 18, y + 54, 117, 32), width=1, border_radius=3)

        pygame.draw.line(surface, (55, 68, 85), (x + 155, y + 80), (x + w - 16, y + 80), 1)


class ShopFactory:
    """Factory khusus untuk mengelola Halaman Store / Shop."""

    def __init__(
        self,
        ui_factory: UIFactory,
        config_path: str = "src/collectiveconciousness/Factories/Custom/ShopData.json"
    ):
        self.factory = ui_factory
        self.json_mgr = JSONManager(default_filepath=config_path)
        self.shop_data: Dict = self.json_mgr.load_config()

    def create_shop_page(self) -> UIWidget:
        return ShopPanelWidget(
            shop_data=self.shop_data,
            width=SHOP_CONFIG["modal_width"],
            height=SHOP_CONFIG["modal_height"],
            style_scope=self.factory.style_scope
        )