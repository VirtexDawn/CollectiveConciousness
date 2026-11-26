from __future__ import annotations
import pygame
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    TweenEngine,
    TMXTacticalBackdrop,
    SmoothScrollView,
    draw_diamond_pip,
    draw_corner_brackets,
)
from .MenuConfig import DIFFICULTY_COLORS


class MissionBoardPanel:
    def __init__(self, tweens: TweenEngine, sfx_mgr=None):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self._channel_slide_x: float = 0.0
        self._selected_stage_idx: int = 0
        self._mission_scroll = SmoothScrollView()
        self._stage_rects: List[Tuple[Dict[str, Any], pygame.Rect]] = []

    def trigger_transition(self):
        self._selected_stage_idx = 0
        self._mission_scroll.scroll_y = 0.0
        self._channel_slide_x = 16.0
        self.tweens.tween_value(
            "lobby_chan_slide",
            16.0,
            0.0,
            lambda v: setattr(self, "_channel_slide_x", v),
            duration=0.20,
            ease="easeOutCubic",
        )

    def draw(
        self,
        surf: pygame.Surface,
        board_x: int,
        top_y: int,
        board_w: int,
        avail_h: int,
        active_key: str,
        active_info: Dict[str, Any],
        mouse: Tuple[int, int],
    ):
        sub_campaigns: List[Dict[str, Any]] = active_info.get("sub_campaigns", [])
        slide_dx = int(round(self._channel_slide_x))
        bx = board_x + slide_dx
        cols = 2
        card_gap = 12
        card_w = max(120, (board_w - 32 - card_gap) // cols)
        card_h = 156
        rows_count = max(1, (len(sub_campaigns) + cols - 1) // cols)
        desired_h = 64 + rows_count * card_h + (rows_count - 1) * card_gap + 16
        board_h = min(avail_h, max(230, desired_h))

        surf.blit(
            RenderCache.box(
                board_w,
                board_h,
                PALETTE["glass_panel"],
                border=PALETTE["border_subtle"],
                border_w=1,
                radius=4,
                top_highlight=True,
            ),
            (bx, top_y),
        )
        hdr_rect = pygame.Rect(bx + 1, top_y + 1, board_w - 2, 44)
        surf.blit(RenderCache.box(hdr_rect.width, hdr_rect.height, PALETTE["glass_header"], radius=3), hdr_rect.topleft)
        pygame.draw.line(surf, PALETTE["border_subtle"], (hdr_rect.left, hdr_rect.bottom), (hdr_rect.right, hdr_rect.bottom), 1)
        draw_diamond_pip(surf, hdr_rect.x + 18, hdr_rect.centery, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])

        chan_title = f"SECTOR // {str(active_info.get('title', active_key)).upper()}"
        surf.blit(
            RenderCache.text(chan_title, size=14, color=PALETTE["text_primary"], bold=True, max_width=board_w - 140),
            (hdr_rect.x + 32, hdr_rect.y + 13),
        )
        cnt_txt = f"{len(sub_campaigns)} STAGE{'S' if len(sub_campaigns) != 1 else ''}"
        c_surf = RenderCache.text(cnt_txt, size=10, color=PALETTE["accent_gold"], bold=True)
        cw = max(84, c_surf.get_width() + 18)
        surf.blit(
            RenderCache.box(cw, 24, PALETTE["card_bg"], border=PALETTE["border_gold"], border_w=1, radius=2),
            (hdr_rect.right - cw - 12, hdr_rect.y + 10),
        )
        surf.blit(c_surf, (hdr_rect.right - cw - 12 + (cw - c_surf.get_width()) // 2, hdr_rect.y + 15))

        self._stage_rects.clear()
        viewport = pygame.Rect(bx + 12, top_y + 54, max(40, board_w - 24), max(40, board_h - 64))
        if not sub_campaigns:
            self._mission_scroll.set_metrics(viewport, 0)
            empty_t = RenderCache.text("NO OPERATIONS AVAILABLE IN THIS SECTOR.", size=13, color=PALETTE["text_muted"], bold=True)
            surf.blit(empty_t, (bx + (board_w - empty_t.get_width()) // 2, top_y + 110))
            return

        total_content_h = rows_count * card_h + (rows_count - 1) * card_gap + 8
        self._mission_scroll.set_metrics(viewport, total_content_h)
        prev_clip = surf.get_clip()
        surf.set_clip(viewport)
        for idx, item in enumerate(sub_campaigns):
            row, col = idx // cols, idx % cols
            cx = viewport.x + 4 + col * (card_w + card_gap)
            cy = viewport.y + 4 + row * (card_h + card_gap) - int(round(self._mission_scroll.scroll_y))
            c_rect = pygame.Rect(cx, cy, card_w, card_h)
            if c_rect.bottom < viewport.top or c_rect.top > viewport.bottom:
                continue
            self._stage_rects.append((item, c_rect))
            is_hov = viewport.collidepoint(mouse) and c_rect.collidepoint(mouse)
            lift = -2 if is_hov else 0
            surf.blit(
                RenderCache.box(
                    card_w,
                    card_h,
                    PALETTE["card_hover"] if is_hov else PALETTE["card_bg"],
                    border=PALETTE["border_gold"] if is_hov else PALETTE["border_subtle"],
                    border_w=1,
                    radius=3,
                    top_highlight=is_hov,
                ),
                (cx, cy + lift),
            )
            if is_hov:
                draw_corner_brackets(surf, pygame.Rect(cx, cy + lift, card_w, card_h), PALETTE["accent_gold"], length=7, thickness=2)

            img_w = card_w - 6
            img_h = card_h - 44
            thumb = TMXTacticalBackdrop.render_tmx_surface(item.get("tmx_path"), img_w, img_h)
            if thumb is None:
                thumb = AssetCache.get_aspect_fill(item.get("image_path"), img_w, img_h, border_radius=2)
            if thumb is not None:
                surf.blit(thumb, (cx + 3, cy + 3 + lift))
            else:
                surf.blit(RenderCache.box(img_w, img_h, PALETTE["glass_tray"], radius=2), (cx + 3, cy + 3 + lift))

            diff = str(item.get("difficulty", "Medium"))
            diff_col = DIFFICULTY_COLORS.get(diff, (176, 138, 52))
            d_surf = RenderCache.text(diff.upper(), size=9, color=PALETTE["text_primary"], bold=True)
            dw = max(64, d_surf.get_width() + 14)
            dx = cx + card_w - dw - 8
            dy = cy + 8 + lift
            surf.blit(RenderCache.box(dw, 18, diff_col, border=PALETTE["ink_black"], border_w=1, radius=2), (dx, dy))
            surf.blit(d_surf, (dx + (dw - d_surf.get_width()) // 2, dy + (18 - d_surf.get_height()) // 2))

            st_code = f"OP-{idx + 1:02d}"
            sc_surf = RenderCache.text(st_code, size=9, color=PALETTE["accent_gold"], bold=True)
            surf.blit(RenderCache.box(44, 18, (12, 16, 22, 225), border=PALETTE["border_subtle"], border_w=1, radius=2), (cx + 8, dy))
            surf.blit(sc_surf, (cx + 8 + (44 - sc_surf.get_width()) // 2, dy + (18 - sc_surf.get_height()) // 2))

            fy = cy + card_h - 36 + lift
            surf.blit(RenderCache.box(card_w - 2, 35, PALETTE["glass_header"], radius=2), (cx + 1, fy))
            m_title = str(item.get("title", "Unknown")).upper()
            surf.blit(
                RenderCache.text(m_title, size=12, color=PALETTE["text_primary"], bold=True, max_width=card_w - 72),
                (cx + 9, fy + 9),
            )
            deploy_col = PALETTE["accent_green"] if is_hov else PALETTE["accent_blue"]
            dep_txt = RenderCache.text(
                "DEPLOY" if is_hov else "READY",
                size=9,
                color=PALETTE["text_primary"] if is_hov else PALETTE["ink_black"],
                bold=True,
            )
            surf.blit(RenderCache.box(50, 19, deploy_col, radius=2), (cx + card_w - 58, fy + 8))
            surf.blit(dep_txt, (cx + card_w - 58 + (50 - dep_txt.get_width()) // 2, fy + 8 + (19 - dep_txt.get_height()) // 2))
        surf.set_clip(prev_clip)
        self._mission_scroll.draw_scrollbar(surf)

    def handle_event(
        self,
        event: pygame.event.Event,
        on_select_sub_campaign: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> bool:
        if self._mission_scroll.handle_event(event):
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self._mission_scroll.viewport.collidepoint(pos):
                for idx, (item, rect) in enumerate(self._stage_rects):
                    if rect.collidepoint(pos):
                        self._selected_stage_idx = idx
                        if self.sfx_mgr:
                            self.sfx_mgr.play("UIClick")
                        if on_select_sub_campaign:
                            on_select_sub_campaign(item)
                        return True
        return False