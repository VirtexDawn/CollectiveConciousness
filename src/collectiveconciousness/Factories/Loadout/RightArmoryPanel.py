import pygame
from typing import Callable, Dict, List, Tuple, Any

from ..UIFactory import (
    PALETTE,
    RenderCache,
    SmoothScrollView,
    draw_button,
    draw_diamond_pip,
    draw_corner_brackets,
)
from .LoadoutData import MAX_EQUIPPED_WEAPONS_PER_UNIT
from ...Database.Database import MAX_PARTY_SIZE


class RightArmoryPanel:
    def __init__(self):
        self.scroll = SmoothScrollView()
        self.kit_scroll = SmoothScrollView()
        self.party_scroll = SmoothScrollView()
        self.mode_tab_rects: List[Tuple[str, pygame.Rect]] = []
        self.weapon_btn_rects: List[Tuple[int, bool, pygame.Rect]] = []
        self.party_btn_rects: List[Tuple[str, bool, pygame.Rect]] = []

    def reset_scroll(self):
        self.scroll.scroll_y = 0.0
        self.kit_scroll.scroll_y = 0.0
        self.party_scroll.scroll_y = 0.0

    def draw(
        self,
        surf: pygame.Surface,
        panel_rect: pygame.Rect,
        sub_mode: str,
        current_eq: List[int],
        all_weapons: List[Dict[str, Any]],
        status_toast: str,
        status_color: Tuple[int, int, int],
        sel_name: str,
        unit_desc: str,
        unit_traits: List[Dict[str, str]],
        unit_arsenal: List[Dict[str, Any]],
        party_units: List[Dict[str, str]],
        active_party: List[str],
        equipped_map: Dict[str, List[int]],
        selected_unit_key: str,
        mouse: Tuple[int, int],
    ):
        party_units_map = {unit["key"]: unit for unit in party_units}
        sel_name_key = selected_unit_key
        surf.blit(
            RenderCache.box(
                panel_rect.width,
                panel_rect.height,
                PALETTE["glass_panel"],
                border=PALETTE["border_subtle"],
                border_w=1,
                radius=4,
                top_highlight=True,
            ),
            panel_rect.topleft,
        )
        hdr_h = 46
        surf.blit(RenderCache.box(panel_rect.width - 2, hdr_h, PALETTE["glass_header"], radius=3), (panel_rect.x + 1, panel_rect.y + 1))
        pygame.draw.line(surf, PALETTE["border_subtle"], (panel_rect.left, panel_rect.y + hdr_h), (panel_rect.right, panel_rect.y + hdr_h), 1)

        self.mode_tab_rects.clear()
        tab_specs = [("LOADOUT", "ARSENAL BAG"), ("KIT", "TRAITS & KIT"), ("PARTY", "PARTY"), ("SHOP", "SHOP")]
        tab_w = max(48, (panel_rect.width - 36) // len(tab_specs))
        for idx, (m_key, m_label) in enumerate(tab_specs):
            tr = pygame.Rect(panel_rect.x + 10 + idx * (tab_w + 8), panel_rect.y + 9, tab_w, 28)
            self.mode_tab_rects.append((m_key, tr))
            is_act = sub_mode == m_key
            is_hov = tr.collidepoint(mouse)
            surf.blit(
                RenderCache.box(
                    tab_w,
                    28,
                    PALETTE["card_active"] if is_act else (PALETTE["card_hover"] if is_hov else PALETTE["card_bg"]),
                    border=PALETTE["border_gold"] if (is_act or is_hov) else PALETTE["border_subtle"],
                    border_w=1,
                    radius=2,
                ),
                tr.topleft,
            )
            tl = RenderCache.text(m_label, size=10, color=PALETTE["accent_gold"] if is_act else PALETTE["text_primary"], bold=True)
            surf.blit(tl, (tr.centerx - tl.get_width() // 2, tr.centery - tl.get_height() // 2))

        if sub_mode == "SHOP":
            self.weapon_btn_rects.clear()
            self.party_btn_rects.clear()
            self.draw_shop_tab(surf, panel_rect, hdr_h)
            return
        if sub_mode == "KIT":
            self.weapon_btn_rects.clear()
            self.party_btn_rects.clear()
            self.draw_traits_and_kit_tab(surf, panel_rect, hdr_h, sel_name, unit_desc, unit_traits, unit_arsenal)
            return
        if sub_mode == "PARTY":
            self.weapon_btn_rects.clear()
            self.draw_party_tab(surf, panel_rect, hdr_h, party_units, active_party, status_toast, status_color, mouse)
            return

        self.party_btn_rects.clear()
        list_top = panel_rect.y + hdr_h + 8
        eq_strip = f"SLOTS OCCUPIED: {len(current_eq)} / {MAX_EQUIPPED_WEAPONS_PER_UNIT}"
        surf.blit(RenderCache.text(eq_strip, size=10, color=PALETTE["accent_gold"], bold=True), (panel_rect.x + 14, list_top))
        list_top += 20
        if status_toast:
            surf.blit(
                RenderCache.box(panel_rect.width - 24, 24, PALETTE["glass_tray"], border=status_color, border_w=1, radius=2),
                (panel_rect.x + 12, list_top),
            )
            ts = RenderCache.text(status_toast.upper(), size=10, color=status_color, bold=True, max_width=max(40, panel_rect.width - 36))
            surf.blit(ts, (panel_rect.x + 20, list_top + 5))
            list_top += 28

        self.weapon_btn_rects.clear()
        viewport = pygame.Rect(
            panel_rect.x + 10,
            list_top,
            max(60, panel_rect.width - 20),
            max(60, panel_rect.bottom - list_top - 10),
        )

        valid_weapons: List[Tuple[int, Dict[str, Any]]] = []
        for w_data in all_weapons:
            raw_id = w_data.get("AbilityID")
            if raw_id is None or isinstance(raw_id, bool):
                continue
            try:
                valid_weapons.append((int(raw_id), w_data))
            except (TypeError, ValueError):
                continue

        if not valid_weapons:
            self.scroll.set_metrics(viewport, 0)
            emp = RenderCache.text("No equipment available", size=12, color=PALETTE["text_muted"], bold=True)
            surf.blit(emp, (panel_rect.centerx - emp.get_width() // 2, panel_rect.centery))
            return

        card_w = max(120, viewport.width - 12)
        card_h = 98
        gap_y = 9
        self.scroll.set_metrics(viewport, len(valid_weapons) * (card_h + gap_y) + 4)
        can_equip_more = len(current_eq) < MAX_EQUIPPED_WEAPONS_PER_UNIT

        prev_clip = surf.get_clip()
        surf.set_clip(viewport)
        for idx, (ab_id_int, w_data) in enumerate(valid_weapons):
            is_eq = ab_id_int in current_eq
            owner = next(
                (unit_key for unit_key, weapon_ids in equipped_map.items() if ab_id_int in weapon_ids),
                None,
            )
            owner_unit = party_units_map.get(owner) if owner else None
            owner_name = str(owner_unit.get("Name") or owner) if owner_unit else owner
            is_owned_elsewhere = owner is not None and owner != sel_name_key
            cx = viewport.x + 2
            cy = viewport.y + 2 + idx * (card_h + gap_y) - int(round(self.scroll.scroll_y))
            c_rect = pygame.Rect(cx, cy, card_w, card_h)
            if c_rect.bottom < viewport.top or c_rect.top > viewport.bottom:
                continue

            surf.blit(
                RenderCache.box(
                    card_w,
                    card_h,
                    PALETTE["card_equipped"] if is_eq else PALETTE["card_bg"],
                    border=PALETTE["border_gold"] if is_eq else PALETTE["border_subtle"],
                    border_w=1,
                    radius=3,
                    top_highlight=is_eq,
                ),
                (cx, cy),
            )
            if is_eq:
                draw_corner_brackets(surf, c_rect, PALETTE["accent_gold"], length=7, thickness=2)

            surf.blit(
                RenderCache.box(44, card_h - 16, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=2),
                (cx + 8, cy + 8),
            )
            id_s = RenderCache.text(str(ab_id_int), size=11, color=PALETTE["accent_gold"], bold=True)
            surf.blit(id_s, (cx + 8 + (44 - id_s.get_width()) // 2, cy + 20))
            w_cat = str(w_data.get("sub_domain") or "GEAR").upper()[:6]
            cat_s = RenderCache.text(w_cat, size=9, color=PALETTE["text_muted"], bold=True)
            surf.blit(cat_s, (cx + 8 + (44 - cat_s.get_width()) // 2, cy + 48))

            info_x = cx + 60
            info_w = max(80, card_w - 156)
            w_name = str(w_data.get("Name") or w_data.get("name") or "Equipment").upper()
            raw_desc = str(w_data.get("Description") or "Equipment").strip()
            surf.blit(RenderCache.text(w_name, size=13, color=PALETTE["text_primary"], bold=True, max_width=info_w), (info_x, cy + 9))
            surf.blit(RenderCache.text(raw_desc, size=10, color=PALETTE["text_secondary"], bold=False, max_width=info_w), (info_x, cy + 31))

            dmg = w_data.get("Damage", 0)
            itr = w_data.get("Iteration", 1)
            pen = w_data.get("Penetration", 0)
            rng = w_data.get("Range", "—")
            cost = w_data.get("Cost", 1)
            stat_line = f"DMG {dmg}x{itr} • PEN {pen} • RNG {rng} • AP {cost}"
            surf.blit(RenderCache.text(stat_line, size=10, color=PALETTE["accent_gold"], bold=True, max_width=info_w), (info_x, cy + 68))
            if is_owned_elsewhere and owner_name:
                surf.blit(RenderCache.text(f"USED BY {owner_name.upper()}", size=9, color=PALETTE["text_muted"], bold=True, max_width=info_w), (info_x, cy + 84))

            btn_rect = pygame.Rect(cx + card_w - 88, cy + (card_h - 32) // 2, 80, 32)
            enabled = is_eq or (can_equip_more and not is_owned_elsewhere)
            btn_lbl = "UNEQUIP" if is_eq else ("IN USE" if is_owned_elsewhere else ("EQUIP" if can_equip_more else "FULL"))
            btn_var = "red" if is_eq else ("blue" if enabled else "default")
            draw_button(
                surf,
                btn_rect,
                btn_lbl,
                mouse if viewport.collidepoint(mouse) else (-1, -1),
                variant=btn_var,
                disabled=not enabled,
                font_size=10,
            )
            if enabled:
                clipped_btn = btn_rect.clip(viewport)
                if clipped_btn.width > 0 and clipped_btn.height > 0:
                    self.weapon_btn_rects.append((ab_id_int, is_eq, clipped_btn))

        surf.set_clip(prev_clip)
        self.scroll.draw_scrollbar(surf)

    def draw_party_tab(
        self,
        surf: pygame.Surface,
        panel_rect: pygame.Rect,
        hdr_h: int,
        party_units: List[Dict[str, str]],
        active_party: List[str],
        status_toast: str,
        status_color: Tuple[int, int, int],
        mouse: Tuple[int, int],
    ):
        self.party_btn_rects.clear()
        list_top = panel_rect.y + hdr_h + 10
        surf.blit(
            RenderCache.text(f"ACTIVE PARTY: {len(active_party)} / {MAX_PARTY_SIZE}", size=11, color=PALETTE["accent_gold"], bold=True),
            (panel_rect.x + 14, list_top),
        )
        surf.blit(
            RenderCache.text("Choose the Heroes brought into combat", size=10, color=PALETTE["text_muted"]),
            (panel_rect.x + 14, list_top + 18),
        )
        surf.blit(
            RenderCache.text("At least one Hero must remain selected", size=9, color=PALETTE["text_muted"]),
            (panel_rect.x + 14, list_top + 30),
        )
        if status_toast:
            surf.blit(
                RenderCache.text(status_toast.upper(), size=9, color=status_color, bold=True, max_width=panel_rect.width - 28),
                (panel_rect.x + 14, list_top + 42),
            )
        viewport = pygame.Rect(
            panel_rect.x + 10,
            list_top + 58,
            max(60, panel_rect.width - 20),
            max(60, panel_rect.bottom - list_top - 60),
        )
        row_h = 58
        self.party_scroll.set_metrics(viewport, len(party_units) * (row_h + 8) + 4)
        previous_clip = surf.get_clip()
        surf.set_clip(viewport)
        for idx, unit in enumerate(party_units):
            key = unit["key"]
            is_active = key in active_party
            can_toggle = (is_active and len(active_party) > 1) or (not is_active and len(active_party) < MAX_PARTY_SIZE)
            cx = viewport.x + 2
            cy = viewport.y + 2 + idx * (row_h + 8) - int(round(self.party_scroll.scroll_y))
            rect = pygame.Rect(cx, cy, viewport.width - 14, row_h)
            if rect.bottom < viewport.top or rect.top > viewport.bottom:
                continue
            surf.blit(
                RenderCache.box(
                    rect.width,
                    rect.height,
                    PALETTE["card_equipped"] if is_active else PALETTE["card_bg"],
                    border=PALETTE["border_gold"] if is_active else PALETTE["border_subtle"],
                    border_w=1,
                    radius=3,
                ),
                rect.topleft,
            )
            surf.blit(
                RenderCache.text(unit["name"].upper(), size=12, color=PALETTE["text_primary"], bold=True, max_width=max(60, rect.width - 110)),
                (rect.x + 12, rect.y + 20),
            )
            button_rect = pygame.Rect(rect.right - 90, rect.y + 13, 80, 32)
            draw_button(
                surf,
                button_rect,
                "REMOVE" if is_active else "ADD",
                mouse if viewport.collidepoint(mouse) else (-1, -1),
                variant="red" if is_active else "blue",
                disabled=not can_toggle,
                font_size=10,
            )
            if can_toggle:
                self.party_btn_rects.append((key, is_active, button_rect.clip(viewport)))
        surf.set_clip(previous_clip)
        self.party_scroll.draw_scrollbar(surf)

    def draw_traits_and_kit_tab(
        self,
        surf: pygame.Surface,
        panel_rect: pygame.Rect,
        hdr_h: int,
        unit_name: str,
        unit_desc: str,
        traits: List[Dict[str, str]],
        arsenal: List[Dict[str, Any]],
    ):
        viewport = pygame.Rect(
            panel_rect.x + 10,
            panel_rect.y + hdr_h + 10,
            max(60, panel_rect.width - 20),
            max(60, panel_rect.bottom - (panel_rect.y + hdr_h + 20)),
        )
        cw = max(120, viewport.width - 12)
        desc_lines = RenderCache.wrap_lines(unit_desc, size=11, max_width=max(40, cw - 24), bold=False)
        desc_box_h = 34 + max(1, len(desc_lines)) * 16
        total_h = desc_box_h + 14 + 28
        if not traits:
            total_h += 44
        else:
            for tr in traits:
                lines = RenderCache.wrap_lines(tr["desc"], size=11, max_width=max(40, cw - 28), bold=False)
                total_h += 34 + max(1, len(lines)) * 16 + 10
        total_h += 34
        if not arsenal:
            total_h += 44
        else:
            for ar in arsenal:
                lines = RenderCache.wrap_lines(ar["desc"], size=11, max_width=max(40, cw - 24), bold=False)
                total_h += 54 + max(1, len(lines)) * 16 + 10

        self.kit_scroll.set_metrics(viewport, total_h + 8)
        prev_clip = surf.get_clip()
        surf.set_clip(viewport)
        cur_y = viewport.y + 2 - int(round(self.kit_scroll.scroll_y))
        cx = viewport.x + 2

        surf.blit(RenderCache.box(cw, desc_box_h, PALETTE["card_bg"], border=PALETTE["border_gold"], border_w=1, radius=3, top_highlight=True), (cx, cur_y))
        draw_diamond_pip(surf, cx + 14, cur_y + 14, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])
        surf.blit(RenderCache.text("DESCRIPTION", size=11, color=PALETTE["accent_gold"], bold=True), (cx + 26, cur_y + 7))
        ly = cur_y + 26
        for ln in desc_lines:
            surf.blit(RenderCache.text(ln, size=11, color=PALETTE["text_primary"], bold=False), (cx + 12, ly))
            ly += 16
        cur_y += desc_box_h + 14

        surf.blit(RenderCache.text(f"{unit_name} // FORMATTED TRAITS ({len(traits)})", size=11, color=PALETTE["accent_gold"], bold=True), (cx + 4, cur_y + 4))
        cur_y += 26
        if not traits:
            surf.blit(RenderCache.box(cw, 38, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (cx, cur_y))
            surf.blit(RenderCache.text("No traits available", size=11, color=PALETTE["text_muted"], bold=True), (cx + 12, cur_y + 11))
            cur_y += 46
        else:
            for tr in traits:
                lines = RenderCache.wrap_lines(tr["desc"], size=11, max_width=max(40, cw - 28), bold=False)
                box_h = 32 + max(1, len(lines)) * 16
                surf.blit(RenderCache.box(cw, box_h, PALETTE["card_bg"], border=PALETTE["border_gold"], border_w=1, radius=3), (cx, cur_y))
                draw_diamond_pip(surf, cx + 14, cur_y + 15, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["text_primary"])
                surf.blit(RenderCache.text(tr["name"], size=12, color=PALETTE["text_primary"], bold=True, max_width=max(40, cw - 90)), (cx + 26, cur_y + 7))
                if tr["badge"]:
                    bs = RenderCache.text(tr["badge"], size=10, color=PALETTE["ink_black"], bold=True)
                    bw = max(36, bs.get_width() + 12)
                    surf.blit(RenderCache.box(bw, 18, PALETTE["accent_gold"], radius=2), (cx + cw - bw - 8, cur_y + 6))
                    surf.blit(bs, (cx + cw - bw - 8 + (bw - bs.get_width()) // 2, cur_y + 8))
                ly = cur_y + 26
                for ln in lines:
                    surf.blit(RenderCache.text(ln, size=11, color=PALETTE["text_secondary"], bold=False), (cx + 14, ly))
                    ly += 16
                cur_y += box_h + 8

        cur_y += 6
        surf.blit(RenderCache.text(f"{unit_name} // WEAPONS & ABILITIES ({len(arsenal)})", size=11, color=PALETTE["accent_gold"], bold=True), (cx + 4, cur_y + 4))
        cur_y += 26
        if not arsenal:
            surf.blit(RenderCache.box(cw, 38, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (cx, cur_y))
            surf.blit(RenderCache.text("No weapons or abilities available", size=11, color=PALETTE["text_muted"], bold=True), (cx + 12, cur_y + 11))
        else:
            for ar in arsenal:
                lines = RenderCache.wrap_lines(ar["desc"], size=11, max_width=max(40, cw - 24), bold=False)
                box_h = 50 + max(1, len(lines)) * 16
                is_eq = ar["is_equipped"]
                surf.blit(
                    RenderCache.box(
                        cw,
                        box_h,
                        PALETTE["card_equipped"] if is_eq else PALETTE["card_bg"],
                        border=PALETTE["border_gold"] if is_eq else PALETTE["border_subtle"],
                        border_w=1,
                        radius=3,
                    ),
                    (cx, cur_y),
                )
                tag_txt = "EQUIPPED" if is_eq else ar["category"]
                tag_col = PALETTE["accent_green"] if is_eq else PALETTE["accent_blue"]
                ts = RenderCache.text(tag_txt, size=9, color=PALETTE["text_primary"] if is_eq else PALETTE["ink_black"], bold=True)
                tw = max(62, ts.get_width() + 12)
                surf.blit(RenderCache.box(tw, 18, tag_col, radius=2), (cx + cw - tw - 8, cur_y + 7))
                surf.blit(ts, (cx + cw - tw - 8 + (tw - ts.get_width()) // 2, cur_y + 9))
                surf.blit(RenderCache.text(ar["name"], size=12, color=PALETTE["text_primary"], bold=True, max_width=max(40, cw - tw - 24)), (cx + 12, cur_y + 7))
                st_str = f"DMG {ar['damage']}x{ar['iteration']}  •  PEN {ar['penetration']}  •  RNG {ar['range']}  •  AP {ar['cost']}  •  CD {ar['cooldown']}"
                surf.blit(RenderCache.text(st_str, size=10, color=PALETTE["accent_gold"], bold=True, max_width=max(40, cw - 24)), (cx + 12, cur_y + 27))
                ly = cur_y + 44
                for ln in lines:
                    surf.blit(RenderCache.text(ln, size=11, color=PALETTE["text_secondary"], bold=False), (cx + 12, ly))
                    ly += 16
                cur_y += box_h + 8

        surf.set_clip(prev_clip)
        self.kit_scroll.draw_scrollbar(surf)

    def draw_shop_tab(self, surf: pygame.Surface, panel_rect: pygame.Rect, hdr_h: int):
        tray = pygame.Rect(
            panel_rect.x + 12,
            panel_rect.y + hdr_h + 12,
            max(60, panel_rect.width - 24),
            max(60, panel_rect.height - hdr_h - 24),
        )
        surf.blit(RenderCache.box(tray.width, tray.height, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=3), tray.topleft)
        draw_diamond_pip(surf, tray.centerx, tray.centery - 46, radius=10, fill=PALETTE["card_active"], border=PALETTE["accent_gold"], active=True)
        t1 = RenderCache.text("SHOP", size=15, color=PALETTE["accent_gold"], bold=True)
        t2 = RenderCache.text("Browse weapons and equipment", size=11, color=PALETTE["text_muted"], bold=True)
        surf.blit(t1, (tray.centerx - t1.get_width() // 2, tray.centery - 16))
        surf.blit(t2, (tray.centerx - t2.get_width() // 2, tray.centery + 12))

    def handle_scroll_event(self, event: pygame.event.Event, sub_mode: str) -> bool:
        if sub_mode == "LOADOUT" and self.scroll.handle_event(event):
            return True
        if sub_mode == "KIT" and self.kit_scroll.handle_event(event):
            return True
        if sub_mode == "PARTY" and self.party_scroll.handle_event(event):
            return True
        return False

    def handle_mode_tab_click(self, pos: Tuple[int, int], on_set_mode: Callable[[str], None], sfx_mgr=None) -> bool:
        for m_key, rect in self.mode_tab_rects:
            if rect.collidepoint(pos):
                if sfx_mgr:
                    sfx_mgr.play("UIClick")
                on_set_mode(m_key)
                return True
        return False

    def handle_weapon_btn_click(
        self,
        pos: Tuple[int, int],
        sub_mode: str,
        on_toggle_weapon: Callable[[int, bool], None],
        sfx_mgr=None,
    ) -> bool:
        if sub_mode == "LOADOUT" and self.scroll.viewport.collidepoint(pos):
            for ab_id, is_eq, rect in self.weapon_btn_rects:
                if rect.collidepoint(pos):
                    if sfx_mgr:
                        sfx_mgr.play("UIClick")
                    on_toggle_weapon(ab_id, is_eq)
                    return True
        return False

    def handle_party_btn_click(
        self,
        pos: Tuple[int, int],
        on_toggle_party: Callable[[str, bool], None],
        sfx_mgr=None,
    ) -> bool:
        for unit_key, is_active, rect in self.party_btn_rects:
            if rect.collidepoint(pos):
                if sfx_mgr:
                    sfx_mgr.play("UIClick")
                on_toggle_party(unit_key, is_active)
                return True
        return False