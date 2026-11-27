from __future__ import annotations

import pygame
from typing import Any, Callable, Dict, List, Tuple
from ..UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    TweenEngine,
    draw_diamond_pip,
    draw_keycap,
)
from ...Database.Database import get_all_currencies, get_active_save_slot
from .MenuConfig import NAV_TABS


class MenuChromeBar:
    """Mengelola Top Dual-Tier Navigation & Telemetry Header serta Bottom Keybind Bar."""

    TOP_NAV_H = 48
    TELEMETRY_H = 38
    TOP_H = TOP_NAV_H + TELEMETRY_H
    DOCK_H = 34

    def __init__(self, tweens: TweenEngine, sfx_mgr=None):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self.active_page: str = "Lobby"

        self._currencies: Dict[str, int] = {"Blueprint": 0, "Diamond": 0, "Cash": 0}
        self._cached_slot: Dict[str, Any] = {}
        self.refresh_currencies()

        self._indicator_norm_x: float = 0.0
        self._tab_rects: List[Tuple[str, pygame.Rect]] = []
        self._q_pill_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._e_pill_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._profile_pill_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

    def refresh_currencies(self):
        cur = get_all_currencies()
        self._currencies = {
            "Blueprint": int(cur.get("Blueprint", 0)),
            "Diamond": int(cur.get("Diamond", 0)),
            "Cash": int(cur.get("Cash", 0)),
        }
        slot = get_active_save_slot()
        self._cached_slot = slot if isinstance(slot, dict) else {}

    def set_active_page(self, page_key: str):
        self.active_page = page_key
        for idx, t in enumerate(NAV_TABS):
            if t["page"].lower() == page_key.lower():
                self.tweens.tween_value(
                    "dock_tab_ind",
                    self._indicator_norm_x,
                    float(idx),
                    lambda v: setattr(self, "_indicator_norm_x", v),
                    duration=0.20,
                    ease="easeOutExpo",
                )
                break

    def cycle_page(self, delta: int) -> str:
        cur_idx = 0
        for idx, t in enumerate(NAV_TABS):
            if t["page"].lower() == self.active_page.lower():
                cur_idx = idx
                break
        nxt_idx = (cur_idx + delta) % len(NAV_TABS)
        return NAV_TABS[nxt_idx]["page"]

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], fps: int = 60):
        sw, sh = bounds
        mouse = pygame.mouse.get_pos()

        # Latar header obsidian penuh
        surf.blit(RenderCache.box(sw, self.TOP_H, PALETTE["glass_dark"], radius=0), (0, 0))
        pygame.draw.line(surf, PALETTE["border_subtle"], (0, self.TOP_NAV_H), (sw, self.TOP_NAV_H), 1)
        pygame.draw.line(surf, PALETTE["border_subtle"], (0, self.TOP_H), (sw, self.TOP_H), 1)

        # --- TIER 1: TAB NAVIGASI TENGAH + [Q] & [E] ---
        tab_spacing = min(168, max(124, (sw - 220) // len(NAV_TABS)))
        total_nav_w = tab_spacing * len(NAV_TABS)
        nav_start_x = (sw - total_nav_w) // 2

        self._q_pill_rect = pygame.Rect(nav_start_x - 42, 14, 28, 20)
        q_hov = self._q_pill_rect.collidepoint(mouse)
        surf.blit(
            RenderCache.box(28, 20, PALETTE["text_primary"] if q_hov else PALETTE["text_secondary"], border=PALETTE["border_gold"], border_w=1, radius=4),
            self._q_pill_rect.topleft,
        )
        q_lbl = RenderCache.text("Q", size=11, color=PALETTE["ink_black"], bold=True)
        surf.blit(q_lbl, (self._q_pill_rect.centerx - q_lbl.get_width() // 2, self._q_pill_rect.centery - q_lbl.get_height() // 2))

        self._e_pill_rect = pygame.Rect(nav_start_x + total_nav_w + 14, 14, 28, 20)
        e_hov = self._e_pill_rect.collidepoint(mouse)
        surf.blit(
            RenderCache.box(28, 20, PALETTE["text_primary"] if e_hov else PALETTE["text_secondary"], border=PALETTE["border_gold"], border_w=1, radius=4),
            self._e_pill_rect.topleft,
        )
        e_lbl = RenderCache.text("E", size=11, color=PALETTE["ink_black"], bold=True)
        surf.blit(e_lbl, (self._e_pill_rect.centerx - e_lbl.get_width() // 2, self._e_pill_rect.centery - e_lbl.get_height() // 2))

        self._tab_rects.clear()
        for idx, tab in enumerate(NAV_TABS):
            p_key = tab["page"]
            tx = nav_start_x + idx * tab_spacing
            t_rect = pygame.Rect(tx, 2, tab_spacing, self.TOP_NAV_H - 3)
            self._tab_rects.append((p_key, t_rect))

            is_act = p_key.lower() == self.active_page.lower()
            is_hov = t_rect.collidepoint(mouse)

            draw_diamond_pip(
                surf,
                t_rect.centerx,
                11,
                radius=6,
                fill=PALETTE["card_active"] if is_act else PALETTE["glass_header"],
                border=PALETTE["accent_gold"] if (is_act or is_hov) else PALETTE["border_bright"],
                active=is_act,
            )

            lbl_col = PALETTE["text_primary"] if (is_act or is_hov) else PALETTE["text_muted"]
            lbl_surf = RenderCache.text(tab["label"], size=13, color=lbl_col, bold=True)
            surf.blit(lbl_surf, (t_rect.centerx - lbl_surf.get_width() // 2, 22))

        ind_w = int(tab_spacing * 0.64)
        ind_cx = nav_start_x + (self._indicator_norm_x + 0.5) * tab_spacing
        surf.blit(RenderCache.box(ind_w, 2, PALETTE["accent_gold"], radius=1), (int(ind_cx - ind_w // 2), self.TOP_NAV_H - 2))

        # --- TIER 2: RESOURCE STRIP & COMMANDER TELEMETRY ---
        ty = self.TOP_NAV_H + 1
        th = self.TELEMETRY_H - 1

        surf.blit(RenderCache.text("COLLECTIVE CONSCIOUSNESS", size=12, color=PALETTE["accent_gold"], bold=True), (24, ty + 10))
        cur_x = 248
        for cur_key in ("Cash", "Diamond", "Blueprint"):
            val_str = f"{self._currencies.get(cur_key, 0):,}"
            icon = AssetCache.get_icon(cur_key, 17)
            if icon:
                surf.blit(icon, (cur_x, ty + 10))
            else:
                draw_diamond_pip(surf, cur_x + 8, ty + 18, radius=6, fill=PALETTE["accent_gold"], border=PALETTE["text_primary"])
            v_surf = RenderCache.text(val_str, size=14, color=PALETTE["text_primary"], bold=True)
            surf.blit(v_surf, (cur_x + 24, ty + 8))
            cur_x += max(108, v_surf.get_width() + 56)

        slot = self._cached_slot
        slot_idx = int(slot.get("slot_index", 1))
        slot_name = str(slot.get("Name", f"Save Slot {slot_idx}")).upper()
        prog = slot.get("Progression") if isinstance(slot.get("Progression"), dict) else {}
        camp_len = len(prog.get("Campaign", [])) if isinstance(prog.get("Campaign"), list) else 1
        xp_ratio = max(0.15, min(1.0, camp_len / 10.0))

        box_w, box_h = 30, 24
        box_x = sw - 24 - box_w
        box_y = ty + (th - box_h) // 2
        surf.blit(RenderCache.box(box_w, box_h, PALETTE["card_bg"], border=PALETTE["border_bright"], border_w=1, radius=2), (box_x, box_y))
        idx_s = RenderCache.text(f"{slot_idx:02d}", size=12, color=PALETTE["text_primary"], bold=True)
        surf.blit(idx_s, (box_x + (box_w - idx_s.get_width()) // 2, box_y + (box_h - idx_s.get_height()) // 2))

        bar_w, bar_h = 150, 8
        bar_x = box_x - bar_w - 14
        bar_y = ty + (th - bar_h) // 2
        surf.blit(RenderCache.box(bar_w, bar_h, (18, 22, 28, 240), border=PALETTE["border_subtle"], border_w=1, radius=1), (bar_x, bar_y))
        surf.blit(RenderCache.box(max(6, int(bar_w * xp_ratio)), bar_h, PALETTE["accent_gold"], radius=1), (bar_x, bar_y))

        p_lbl = RenderCache.text(f"CMD // {slot_name}", size=11, color=PALETTE["text_secondary"], bold=True, max_width=220)
        pw = p_lbl.get_width() + 20
        self._profile_pill_rect = pygame.Rect(bar_x - pw - 14, ty + 6, pw, 24)
        p_hov = self._profile_pill_rect.collidepoint(mouse)
        surf.blit(
            RenderCache.box(
                pw,
                24,
                PALETTE["card_hover"] if p_hov else PALETTE["card_bg"],
                border=PALETTE["border_gold"] if p_hov else PALETTE["border_subtle"],
                border_w=1,
                radius=2,
            ),
            self._profile_pill_rect.topleft,
        )
        surf.blit(p_lbl, (self._profile_pill_rect.x + 10, self._profile_pill_rect.y + 4))

        # --- BOTTOM KEYBIND HINTS & FPS ---
        by = sh - 28
        kx = 24
        kx += draw_keycap(surf, kx, by, "Q / E", "SWITCH TAB") + 20
        draw_keycap(surf, kx, by, "ESC", "RETURN LOBBY")

        fps_surf = RenderCache.text(f"VER 0.4 // {fps} FPS", size=11, color=PALETTE["text_muted"], bold=True)
        surf.blit(fps_surf, (sw - fps_surf.get_width() - 24, by + 2))

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int], on_nav_click: Callable[[str], None]) -> bool:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self._q_pill_rect.collidepoint(pos):
                if self.sfx_mgr:
                    self.sfx_mgr.play("UIClick")
                on_nav_click(self.cycle_page(-1))
                return True
            if self._e_pill_rect.collidepoint(pos):
                if self.sfx_mgr:
                    self.sfx_mgr.play("UIClick")
                on_nav_click(self.cycle_page(1))
                return True
            if self._profile_pill_rect.collidepoint(pos):
                if self.sfx_mgr:
                    self.sfx_mgr.play("UIClick")
                on_nav_click("Profile")
                return True
            for p_key, t_rect in self._tab_rects:
                if t_rect.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    on_nav_click(p_key)
                    return True
        return False