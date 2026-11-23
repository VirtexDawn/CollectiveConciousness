import pygame
from typing import Optional, Dict, Tuple, Callable
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    TDSModalPanel,
    TDS_PALETTE,
    UI_PRESETS,
    draw_tds_box,
    draw_tds_badge,
    resolve_portrait_path,
)
from .ResearchFactory import get_filled_portrait_surface

RESEARCH_SHOW_CONFIG = {
    "modal_width": UI_PRESETS["research_show"]["modal_width"],
    "modal_height": UI_PRESETS["research_show"]["modal_height"],
    "portrait_aspect": (3, 4),
    "portrait_mode": "fill",
    "portrait_width": 270,   # Rasio presisi 3:4 (90 * 3)
    "portrait_height": 360,  # Rasio presisi 3:4 (90 * 4)
}


def _resolve_3x4_showcase_size(modal_height: int, header_height: int) -> Tuple[int, int]:
    """Menjaga rasio portrait tetap presisi 3:4 dan muat di dalam tinggi modal."""
    req_w = int(RESEARCH_SHOW_CONFIG["portrait_width"])
    max_port_h = max(120, modal_height - header_height - 116)
    unit = max(1, min(req_w // 3, max_port_h // 4))
    return unit * 3, unit * 4


class ResearchShowWidget(TDSModalPanel):
    """Panel ResearchShow dengan bingkai Portrait 3:4 (Aspect Fill) dan area revamp bersih."""

    def __init__(
        self,
        unit_data: Optional[Dict] = None,
        on_close: Optional[Callable[[], None]] = None,
        width: int = RESEARCH_SHOW_CONFIG["modal_width"],
        height: int = RESEARCH_SHOW_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        self.unit_data = unit_data if isinstance(unit_data, dict) else {}
        u_name = str(self.unit_data.get("Name") or self.unit_data.get("name") or "").upper()
        u_div = str(self.unit_data.get("sub_domain") or "OPERATIVE").upper()

        title_txt = f"RESEARCH SHOW  //  {u_name}" if u_name else "RESEARCH SHOW"

        super().__init__(
            width=width,
            height=height,
            title=title_txt,
            subtitle="PLAIN TEMPLATE  //  UNDER REVAMP",
            badge_text=u_div,
            header_height=62,
            shadow_offset=5,
            on_close=(lambda e=None: on_close()) if on_close else None,
            style_scope=style_scope
        )

        self.port_w, self.port_h = _resolve_3x4_showcase_size(height, self.header_height)
        img_path = resolve_portrait_path(self.unit_data)
        self._portrait_surf = get_filled_portrait_surface(
            img_path,
            self.port_w,
            self.port_h,
            border_radius=8,
        )

        self._port_tag_lbl = UILabel(
            "3:4 PORTRAIT",
            font_size=10,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._unit_name_lbl = UILabel(
            u_name or "UNKNOWN UNIT",
            font_size=15,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._no_port_lbl = UILabel(
            "NO PORTRAIT",
            font_size=13,
            text_color=TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._no_port_lbl.visible = self._portrait_surf is None

        self._placeholder_lbl = UILabel(
            "RESEARCH SHOW UI  //  BLANK TEMPLATE",
            font_size=15,
            text_color=TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=style_scope
        )

        for item in (self._port_tag_lbl, self._unit_name_lbl, self._no_port_lbl, self._placeholder_lbl):
            self.add(item)
        self.reposition_children()

    def _get_portrait_card_rect(self) -> pygame.Rect:
        card_w = self.port_w + 20
        card_h = 34 + self.port_h + 44
        return pygame.Rect(self.x + 24, self.y + self.header_height + 20, card_w, card_h)

    def _get_workspace_rect(self) -> pygame.Rect:
        p_card = self._get_portrait_card_rect()
        ws_x = p_card.right + 20
        ws_w = max(200, (self.x + self.width - 24) - ws_x)
        ws_h = self.height - self.header_height - 40
        return pygame.Rect(ws_x, self.y + self.header_height + 20, ws_w, ws_h)

    def reposition_children(self):
        super().reposition_children()
        if not hasattr(self, "_placeholder_lbl"):
            return

        p_card = self._get_portrait_card_rect()
        port_x = p_card.x + (p_card.width - self.port_w) // 2
        port_y = p_card.y + 34

        self._port_tag_lbl.set_position(p_card.x + 18, p_card.y + 10)
        self._unit_name_lbl.set_position(
            p_card.x + (p_card.width - self._unit_name_lbl.width) // 2,
            port_y + self.port_h + (44 - self._unit_name_lbl.height) // 2,
        )
        self._no_port_lbl.set_position(
            port_x + (self.port_w - self._no_port_lbl.width) // 2,
            port_y + (self.port_h - self._no_port_lbl.height) // 2,
        )

        ws = self._get_workspace_rect()
        self._placeholder_lbl.set_position(
            ws.x + (ws.width - self._placeholder_lbl.width) // 2,
            ws.y + (ws.height - self._placeholder_lbl.height) // 2,
        )

    def do_render(self, surface: pygame.Surface):
        super().do_render(surface)
        rad = UI_PRESETS["card"]["border_radius"]

        # Left 3:4 Portrait Showcase Frame
        p_card = self._get_portrait_card_rect()
        draw_tds_box(
            surface,
            p_card,
            bg_color=TDS_PALETTE["card_surface"],
            border_color=TDS_PALETTE["tds_blue"],
            shadow_offset=3,
            border_radius=rad,
        )
        draw_tds_badge(
            surface,
            pygame.Rect(p_card.x + 10, p_card.y + 7, self._port_tag_lbl.width + 16, 20),
            TDS_PALETTE["tds_blue"],
            border_radius=5,
        )

        port_x = p_card.x + (p_card.width - self.port_w) // 2
        port_y = p_card.y + 34
        port_rect = pygame.Rect(port_x, port_y, self.port_w, self.port_h)
        pygame.draw.rect(surface, TDS_PALETTE["asphalt_dark"], port_rect, border_radius=8)

        if self._portrait_surf:
            surface.blit(self._portrait_surf, port_rect.topleft)

        pygame.draw.rect(surface, TDS_PALETTE["border_rim"], port_rect, width=1, border_radius=8)

        # Right Revamp Workspace Tray
        ws = self._get_workspace_rect()
        draw_tds_box(
            surface,
            ws,
            bg_color=TDS_PALETTE["asphalt_dark"],
            border_color=TDS_PALETTE["border_rim"],
            shadow_offset=0,
            border_radius=10,
        )


class ResearchShowFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def create_research_show_page(self, unit_data: Dict, on_close: Optional[Callable[[], None]] = None) -> UIWidget:
        return ResearchShowWidget(unit_data=unit_data, on_close=on_close, style_scope=self.factory.style_scope)