import pygame
from typing import Callable, Dict, List, Tuple, Any

from ..UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    SmoothScrollView,
    resolve_portrait_path,
    draw_diamond_pip,
    draw_corner_brackets,
)


class UnitGridView:
    def __init__(self):
        self.scroll = SmoothScrollView()
        self.card_rects: List[Tuple[int, pygame.Rect]] = []

    def draw(
        self,
        surf: pygame.Surface,
        tray: pygame.Rect,
        units_list: List[Dict[str, Any]],
        selected_index: int,
        mouse: Tuple[int, int],
    ) -> bool:
        surf.blit(
            RenderCache.box(
                tray.width,
                tray.height,
                PALETTE["glass_tray"],
                border=PALETTE["border_subtle"],
                border_w=1,
                radius=3,
            ),
            tray.topleft,
        )
        self.card_rects.clear()
        viewport = pygame.Rect(
            tray.x + 10,
            tray.y + 10,
            max(40, tray.width - 20),
            max(40, tray.height - 20),
        )
        if not units_list:
            self.scroll.set_metrics(viewport, 0)
            emp = RenderCache.text(
                "NO UNITS AVAILABLE IN ALMANAC DATABASE",
                size=13,
                color=PALETTE["text_muted"],
                bold=True,
            )
            surf.blit(emp, (tray.centerx - emp.get_width() // 2, tray.centery - 10))
            return False

        cols = 4
        gap_x, gap_y = 10, 10
        card_w = max(64, (viewport.width - 12 - gap_x * (cols - 1)) // cols)
        port_w = max(32, card_w - 12)
        port_h = max(40, int(round(port_w * (4.0 / 3.0))))
        card_h = 26 + port_h + 36
        total_rows = (len(units_list) + cols - 1) // cols
        self.scroll.set_metrics(viewport, total_rows * (card_h + gap_y) + 6)

        prev_clip = surf.get_clip()
        surf.set_clip(viewport)
        for idx, u_data in enumerate(units_list):
            row, col = idx // cols, idx % cols
            cx = viewport.x + 2 + col * (card_w + gap_x)
            cy = viewport.y + 2 + row * (card_h + gap_y) - int(round(self.scroll.scroll_y))
            c_rect = pygame.Rect(cx, cy, card_w, card_h)
            if c_rect.bottom < viewport.top or c_rect.top > viewport.bottom:
                continue
            self.card_rects.append((idx, c_rect.clip(viewport)))

            is_sel = idx == selected_index
            is_hov = viewport.collidepoint(mouse) and c_rect.collidepoint(mouse)
            lift = -2 if is_hov else 0
            is_unlocked = bool(u_data.get("Unlocked", True))
            surf.blit(
                RenderCache.box(
                    card_w,
                    card_h,
                    PALETTE["card_active"] if is_sel else (PALETTE["card_hover"] if is_hov else PALETTE["card_bg"]),
                    border=PALETTE["border_gold"] if is_sel else (PALETTE["border_bright"] if is_hov else PALETTE["border_subtle"]),
                    border_w=2 if is_sel else 1,
                    radius=3,
                    top_highlight=is_sel,
                ),
                (cx, cy + lift),
            )
            if is_sel:
                draw_corner_brackets(
                    surf,
                    pygame.Rect(cx, cy + lift, card_w, card_h),
                    PALETTE["accent_gold"],
                    length=7,
                    thickness=2,
                )
            surf.blit(
                RenderCache.text(
                    f"#{idx + 1:02d}",
                    size=10,
                    color=PALETTE["accent_gold"] if is_sel else PALETTE["text_secondary"],
                    bold=True,
                ),
                (cx + 8, cy + 6 + lift),
            )
            draw_diamond_pip(
                surf,
                cx + card_w - 13,
                cy + 12 + lift,
                radius=5,
                fill=PALETTE["accent_green"] if is_unlocked else PALETTE["accent_red"],
                border=PALETTE["text_primary"] if is_sel else PALETTE["border_subtle"],
            )
            px = cx + (card_w - port_w) // 2
            py = cy + 24 + lift
            surf.blit(RenderCache.box(port_w, port_h, PALETTE["glass_tray"], radius=2), (px, py))
            p_surf = AssetCache.get_aspect_fill(resolve_portrait_path(u_data), port_w, port_h, border_radius=2)
            if p_surf:
                surf.blit(p_surf, (px, py))
            u_name = str(u_data.get("Name") or u_data.get("name") or f"Unit #{idx + 1}").upper()
            n_surf = RenderCache.text(
                u_name,
                size=11,
                color=PALETTE["text_primary"] if is_unlocked else PALETTE["text_muted"],
                bold=True,
                max_width=card_w - 10,
            )
            surf.blit(n_surf, (cx + (card_w - n_surf.get_width()) // 2, cy + card_h - 31 + lift))
            u_div = str(u_data.get("sub_domain") or "UNIT").upper()
            st_surf = RenderCache.text(
                u_div,
                size=9,
                color=PALETTE["accent_gold"] if is_unlocked else PALETTE["text_muted"],
                bold=True,
                max_width=card_w - 10,
            )
            surf.blit(st_surf, (cx + (card_w - st_surf.get_width()) // 2, cy + card_h - 16 + lift))

        surf.set_clip(prev_clip)
        self.scroll.draw_scrollbar(surf)
        return True

    def handle_event(
        self,
        event: pygame.event.Event,
        on_select: Callable[[int], None],
        sfx_mgr=None,
    ) -> bool:
        if self.scroll.handle_event(event):
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self.scroll.viewport.collidepoint(pos):
                for idx, rect in self.card_rects:
                    if rect.collidepoint(pos):
                        if sfx_mgr:
                            sfx_mgr.play("UIClick")
                        on_select(idx)
                        return True
        return False