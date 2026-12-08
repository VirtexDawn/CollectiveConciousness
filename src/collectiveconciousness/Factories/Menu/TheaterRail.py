from __future__ import annotations
import pygame
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    resolve_portrait_path,
    draw_diamond_pip,
    draw_corner_brackets,
)
from ...Database.Database import UnitConstruct, get_loadout_unit_keys
from .MenuConfig import to_roman


class TheaterRailPanel:
    def __init__(self, sfx_mgr=None):
        self.sfx_mgr = sfx_mgr
        self._squad_units: List[Tuple[str, Dict[str, Any]]] = []
        self.reload_squad_preview()
        self._channel_rects: List[Tuple[str, pygame.Rect]] = []
        self._squad_rects: List[Tuple[str, pygame.Rect]] = []
        self._squad_header_rect: Optional[pygame.Rect] = None

    def reload_squad_preview(self):
        self._squad_units.clear()
        for uk in get_loadout_unit_keys():
            info = UnitConstruct(uk)
            self._squad_units.append((
                uk,
                info if isinstance(info, dict) else {
                    "Name": uk,
                    "key_name": uk,
                    "sub_domain": "Hero",
                },
            ))

    def draw(
        self,
        surf: pygame.Surface,
        left_x: int,
        top_y: int,
        left_w: int,
        avail_h: int,
        campaigns_data: Dict[str, Any],
        active_key: str,
        mouse: Tuple[int, int],
    ):
        surf.blit(
            RenderCache.box(left_w, 34, PALETTE["glass_header"], border=PALETTE["border_subtle"], border_w=1, radius=3),
            (left_x, top_y),
        )
        draw_diamond_pip(surf, left_x + 16, top_y + 17, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])
        surf.blit(RenderCache.text("CAMPAIGNS", size=12, color=PALETTE["text_primary"], bold=True), (left_x + 28, top_y + 8))

        self._channel_rects.clear()
        self._squad_rects.clear()
        self._squad_header_rect = None

        cy = top_y + 42
        card_h = 72
        for idx, (page_key, page_info) in enumerate(campaigns_data.items()):
            raw_id = page_info.get("order", page_info.get("id"))
            roman = (
                to_roman(int(raw_id))
                if (isinstance(raw_id, (int, str)) and str(raw_id).isdigit() and int(raw_id) > 0)
                else to_roman(idx + 1)
            )
            is_act = active_key == page_key
            c_rect = pygame.Rect(left_x, cy, left_w, card_h)
            self._channel_rects.append((page_key, c_rect))
            is_hov = c_rect.collidepoint(mouse)
            draw_x = left_x + (5 if (is_act or is_hov) else 0)
            fill = PALETTE["card_active"] if is_act else (PALETTE["card_hover"] if is_hov else PALETTE["glass_panel"])
            border = PALETTE["border_gold"] if is_act else (PALETTE["border_bright"] if is_hov else PALETTE["border_subtle"])
            surf.blit(RenderCache.box(left_w, card_h, fill, border=border, border_w=1, radius=3, top_highlight=is_act), (draw_x, cy))
            if is_act:
                draw_corner_brackets(surf, pygame.Rect(draw_x, cy, left_w, card_h), PALETTE["accent_gold"], length=8, thickness=2)

            title_str = str(page_info.get("title", page_key)).upper()
            sub_str = str(page_info.get("subtitle", ""))
            surf.blit(
                RenderCache.text(title_str, size=14, color=PALETTE["text_primary"], bold=True, max_width=left_w - 78),
                (draw_x + 16, cy + 13),
            )
            surf.blit(
                RenderCache.text(
                    sub_str,
                    size=11,
                    color=PALETTE["accent_gold"] if is_act else PALETTE["text_muted"],
                    bold=True,
                    max_width=left_w - 78,
                ),
                (draw_x + 16, cy + 38),
            )
            surf.blit(
                RenderCache.box(38, 34, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=2),
                (draw_x + left_w - 50, cy + 19),
            )
            r_surf = RenderCache.text(roman, size=13, color=PALETTE["accent_gold"] if is_act else PALETTE["text_secondary"], bold=True)
            surf.blit(
                r_surf,
                (draw_x + left_w - 50 + (38 - r_surf.get_width()) // 2, cy + 19 + (34 - r_surf.get_height()) // 2),
            )
            cy += card_h + 10

        squad_h = 114
        squad_y = top_y + avail_h - squad_h
        if squad_y > cy + 12:
            surf.blit(
                RenderCache.box(left_w, squad_h, PALETTE["glass_panel"], border=PALETTE["border_subtle"], border_w=1, radius=3),
                (left_x, squad_y),
            )
            surf.blit(RenderCache.text("ACTIVE SQUAD", size=11, color=PALETTE["accent_gold"], bold=True), (left_x + 14, squad_y + 9))
            inv_rect = pygame.Rect(left_x + left_w - 92, squad_y + 6, 82, 20)
            self._squad_header_rect = inv_rect
            inv_hov = inv_rect.collidepoint(mouse)
            surf.blit(
                RenderCache.text(
                    "INVENTORY >",
                    size=10,
                    color=PALETTE["accent_gold"] if inv_hov else PALETTE["text_secondary"],
                    bold=True,
                ),
                (left_x + left_w - 82, squad_y + 10),
            )

            slot_gap = 8
            slot_w = max(36, (left_w - 28 - slot_gap * 3) // 4)
            slot_h = 72
            for idx, (u_key, u_data) in enumerate(self._squad_units[:4]):
                sx = left_x + 14 + idx * (slot_w + slot_gap)
                sy = squad_y + 30
                s_rect = pygame.Rect(sx, sy, slot_w, slot_h)
                self._squad_rects.append((u_key, s_rect))
                s_hov = s_rect.collidepoint(mouse)
                surf.blit(
                    RenderCache.box(
                        slot_w,
                        slot_h,
                        PALETTE["card_hover"] if s_hov else PALETTE["glass_tray"],
                        border=PALETTE["border_gold"] if s_hov else PALETTE["border_subtle"],
                        border_w=1,
                        radius=2,
                    ),
                    (sx, sy),
                )
                p_surf = AssetCache.get_fitted(resolve_portrait_path(u_data), slot_w - 6, slot_h - 20)
                if p_surf:
                    surf.blit(p_surf, (sx + 3, sy + 2))
                u_short = str(u_data.get("Name") or u_key).upper()
                u_lbl = RenderCache.text(u_short, size=10, color=PALETTE["text_primary"], bold=True, max_width=slot_w - 4)
                surf.blit(u_lbl, (sx + (slot_w - u_lbl.get_width()) // 2, sy + slot_h - 16))

    def handle_event(
        self,
        event: pygame.event.Event,
        on_sub_page_change: Callable[[str], None],
        on_open_loadout: Optional[Callable[[Optional[str]], None]] = None,
    ) -> bool:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            for page_key, rect in self._channel_rects:
                if rect.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    on_sub_page_change(page_key)
                    return True
            if self._squad_header_rect is not None and self._squad_header_rect.collidepoint(pos):
                if self.sfx_mgr:
                    self.sfx_mgr.play("UIClick")
                if on_open_loadout:
                    on_open_loadout(None)
                return True
            for u_key, rect in self._squad_rects:
                if rect.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    if on_open_loadout:
                        on_open_loadout(u_key)
                    return True
        return False