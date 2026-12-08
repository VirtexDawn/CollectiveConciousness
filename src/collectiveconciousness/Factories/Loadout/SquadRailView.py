import pygame
from typing import Callable, Dict, List, Tuple, Any

from ..UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    resolve_portrait_path,
    draw_diamond_pip,
    draw_corner_brackets,
    SmoothScrollView,
)
from .LoadoutData import MAX_EQUIPPED_WEAPONS_PER_UNIT


class SquadRailView:
    def __init__(self):
        self.op_tab_rects: List[Tuple[str, pygame.Rect]] = []
        self.scroll = SmoothScrollView()

    def draw(
        self,
        surf: pygame.Surface,
        rail_x: int,
        rail_w: int,
        top_y: int,
        avail_h: int,
        units_map: Dict[str, Dict[str, Any]],
        selected_unit_key: str,
        equipped_map: Dict[str, List[int]],
        mouse: Tuple[int, int],
    ):
        hdr_lbl = RenderCache.text("SQUAD", size=11, color=PALETTE["accent_gold"], bold=True)
        surf.blit(hdr_lbl, (rail_x + (rail_w - hdr_lbl.get_width()) // 2, top_y + 4))

        self.op_tab_rects.clear()
        unit_keys = list(units_map)
        viewport = pygame.Rect(rail_x, top_y + 24, rail_w, max(1, avail_h - 30))
        if not unit_keys:
            empty = RenderCache.text("NO HEROES", size=8, color=PALETTE["text_muted"], bold=True)
            surf.blit(empty, (rail_x + (rail_w - empty.get_width()) // 2, viewport.y + 8))
            self.scroll.set_metrics(viewport, viewport.height)
            return

        op_gap = 8
        visible_count = min(5, len(unit_keys))
        op_h = max(58, min(102, (viewport.height - op_gap * (visible_count - 1)) // visible_count))
        content_height = len(unit_keys) * (op_h + op_gap) - op_gap
        self.scroll.set_metrics(viewport, content_height)
        previous_clip = surf.get_clip()
        surf.set_clip(viewport)
        pip_span = max(0, (MAX_EQUIPPED_WEAPONS_PER_UNIT - 1) * 14)

        for idx, u_key in enumerate(unit_keys):
            u_data = units_map.get(u_key) or {"Name": u_key, "key_name": u_key}
            is_sel = u_key == selected_unit_key
            eq_cnt = len(equipped_map.get(u_key, []))
            oy = viewport.y + idx * (op_h + op_gap) - int(round(self.scroll.scroll_y))
            o_rect = pygame.Rect(rail_x, oy, rail_w, op_h)
            if o_rect.bottom <= viewport.top or o_rect.top >= viewport.bottom:
                continue
            self.op_tab_rects.append((u_key, o_rect))
            is_hov = o_rect.collidepoint(mouse)

            surf.blit(
                RenderCache.box(
                    rail_w,
                    op_h,
                    PALETTE["card_active"] if is_sel else (PALETTE["card_hover"] if is_hov else PALETTE["card_bg"]),
                    border=PALETTE["border_gold"] if is_sel else (PALETTE["border_bright"] if is_hov else PALETTE["border_subtle"]),
                    border_w=2 if is_sel else 1,
                    radius=3,
                    top_highlight=is_sel,
                ),
                o_rect.topleft,
            )
            if is_sel:
                draw_corner_brackets(surf, o_rect, PALETTE["accent_gold"], length=8, thickness=2)

            p_w = max(20, rail_w - 10)
            p_h = max(24, op_h - 28)
            p_surf = AssetCache.get_aspect_fill(resolve_portrait_path(u_data), p_w, p_h, border_radius=2, anchor_y=0.22)
            if p_surf:
                surf.blit(p_surf, (rail_x + 5, oy + 4))

            u_short = str(u_data.get("Name") or u_key).upper()
            n_lbl = RenderCache.text(
                u_short,
                size=9,
                color=PALETTE["text_primary"] if is_sel else PALETTE["text_secondary"],
                bold=True,
                max_width=rail_w - 8,
            )
            surf.blit(n_lbl, (rail_x + (rail_w - n_lbl.get_width()) // 2, oy + op_h - 23))

            for p_i in range(MAX_EQUIPPED_WEAPONS_PER_UNIT):
                dot_x = rail_x + (rail_w - pip_span) // 2 + p_i * 14
                dot_y = oy + op_h - 7
                filled = p_i < eq_cnt
                draw_diamond_pip(
                    surf,
                    dot_x,
                    dot_y,
                    radius=4,
                    fill=PALETTE["accent_gold"] if filled else PALETTE["ink_black"],
                    border=PALETTE["accent_gold"] if filled else PALETTE["border_subtle"],
                )
        surf.set_clip(previous_clip)
        self.scroll.draw_scrollbar(surf)

    def handle_click(self, pos: Tuple[int, int], on_select: Callable[[str], None], sfx_mgr=None) -> bool:
        for u_key, rect in self.op_tab_rects:
            if rect.collidepoint(pos):
                if sfx_mgr:
                    sfx_mgr.play("UIClick")
                on_select(u_key)
                return True
        return False

    def handle_scroll_event(self, event: pygame.event.Event) -> bool:
        return self.scroll.handle_event(event)