import pygame
from typing import Optional, Dict, List, Tuple, Any
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    TDSModalPanel,
    TDS_PALETTE,
    UI_PRESETS,
)

SHOP_CONFIG = {
    "modal_width": UI_PRESETS["shop"]["modal_width"],
    "modal_height": UI_PRESETS["shop"]["modal_height"],
    "slice_width": 204,
    "slice_height": 468,
}

RANK_THEMES: Dict[str, Dict[str, Tuple[int, int, int]]] = {}
DEFAULT_SHOP_CHARACTERS: List[Dict[str, Any]] = []


class CharacterShopPanelWidget(TDSModalPanel):
    """Panel Shop kosong (plain) untuk persiapan redesign dan revamp besar-besaran."""

    def __init__(
        self,
        width: int = SHOP_CONFIG["modal_width"],
        height: int = SHOP_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        super().__init__(
            width=width,
            height=height,
            title="UNIT SHOP",
            subtitle="STOREFRONT CLEARED  //  UNDER REVAMP",
            badge_text="COMING SOON",
            header_height=62,
            shadow_offset=5,
            style_scope=style_scope
        )

        self._placeholder_lbl = UILabel(
            "SHOP UI  //  BLANK TEMPLATE FOR REDESIGN",
            font_size=16,
            text_color=TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=style_scope
        )
        self.add(self._placeholder_lbl)
        self.reposition_children()

    def refresh_wallet(self):
        pass

    def reposition_children(self):
        super().reposition_children()
        if hasattr(self, "_placeholder_lbl"):
            self._placeholder_lbl.set_position(
                self.x + (self.width - self._placeholder_lbl.width) // 2,
                self.y + self.header_height + (self.height - self.header_height - self._placeholder_lbl.height) // 2
            )


class ShopFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def create_shop_page(self) -> UIWidget:
        return CharacterShopPanelWidget(style_scope=self.factory.style_scope)