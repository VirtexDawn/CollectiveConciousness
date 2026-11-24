import pygame
from typing import Optional, Dict, List, Tuple, Any
from .UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    TweenEngine,
    SmoothScrollView,
    draw_modal_frame,
    resolve_portrait_path,
    draw_diamond_pip,
    draw_corner_brackets,
    extract_all_unit_stats,
    extract_unit_traits,
    extract_unit_arsenal,
    extract_unit_description,
)
from ..Database.PortraitMapper import get_portrait_mapper
from ..Database.Database import read_db, UnitConstruct


class AlmanacFactory:
    """
    Halaman Unit Almanac & Dossier Inspeksi Lengkap:
    - Kiri: Grid 3:4 seluruh unit terdaftar.
    - Kanan: Scrollable Full Dossier dengan bilah terpisah:
      1. Portrait & Identity Header
      2. Bilah DESCRIPTION tersendiri (tidak digabung dengan Abilities)
      3. COMBAT ATTRIBUTES (seluruh numeric stats tanpa array Passive)
      4. UNIT TRAITS & PASSIVES (terformat dari [ID, Value, Value...] tabel SQLite traits)
      5. WEAPONS & COMBAT ABILITIES
    """

    def __init__(self, tweens: TweenEngine, sfx_mgr=None):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self._units_list: List[Dict[str, Any]] = self._load_almanac_units()
        self.selected_index: int = 0

        self._scroll = SmoothScrollView()
        self._inspector_scroll = SmoothScrollView()
        self._card_rects: List[Tuple[int, pygame.Rect]] = []
        self._inspect_slide_x: float = 0.0

    def _normalize_db_items(self, raw: Any) -> List[Dict]:
        if isinstance(raw, list):
            return [r for r in raw if isinstance(r, dict)]
        if isinstance(raw, dict):
            if "sub_domain" in raw:
                return [raw]
            out = []
            for v in raw.values():
                if isinstance(v, list):
                    out.extend(x for x in v if isinstance(x, dict))
                elif isinstance(v, dict):
                    out.append(v)
            return out
        return []

    def _load_almanac_units(self) -> List[Dict[str, Any]]:
        decal_mgr = get_portrait_mapper()
        raw_entries: List[Dict[str, Any]] = []
        try:
            raw_entries = self._normalize_db_items(read_db("research"))
        except Exception:
            raw_entries = []

        if not raw_entries:
            try:
                for u in self._normalize_db_items(read_db("units")):
                    raw_entries.append({
                        "id": u.get("id"),
                        "name": u.get("Name") or u.get("name"),
                        "sub_domain": u.get("sub_domain") or "Unit",
                        "unlocked": True,
                        "UnitID": u.get("UnitID"),
                        "Portrait": u.get("Portrait", ""),
                        "Description": u.get("Description") or u.get("description") or "",
                    })
            except Exception:
                pass

        almanac_units: List[Dict[str, Any]] = []
        seen_keys = set()
        for r in raw_entries:
            raw_name = r.get("name") or r.get("Name") or "Unit"
            unit_id = r.get("UnitID", 0)
            dedup_key = f"id_{unit_id}" if unit_id else str(raw_name).strip().lower()
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            c_data = (UnitConstruct(unit_id) if unit_id else None) or UnitConstruct(raw_name) or {}
            if not isinstance(c_data, dict):
                c_data = {}

            display_name = c_data.get("Name") or raw_name
            portrait_url = r.get("Portrait") or c_data.get("Portrait") or ""
            cat = str(r.get("sub_domain") or c_data.get("sub_domain") or "Combat").strip()
            desc_val = (
                r.get("Description")
                or r.get("description")
                or c_data.get("Description")
                or c_data.get("description")
                or ""
            )

            entry_dict: Dict[str, Any] = {
                "id": r.get("id"),
                "raw_key": raw_name,
                "name": display_name,
                "Name": display_name,
                "sub_domain": cat,
                "Description": desc_val,
                "Unlocked": bool(r.get("unlocked", r.get("Unlocked", True))),
                "UnitID": c_data.get("UnitID", unit_id),
                "Portrait": portrait_url,
                "image_path": decal_mgr.resolve_portrait_path({
                    "Name": display_name,
                    "raw_key": raw_name,
                    "Portrait": portrait_url,
                    "sub_domain": cat,
                }),
            }
            for k, v in c_data.items():
                if k not in entry_dict or (k == "Description" and not entry_dict[k]):
                    entry_dict[k] = v
            almanac_units.append(entry_dict)

        almanac_units.sort(key=lambda u: int(u.get("UnitID") or 9999))
        return almanac_units

    def select_unit(self, idx: int):
        if 0 <= idx < len(self._units_list) and idx != self.selected_index:
            self.selected_index = idx
            self._inspector_scroll.scroll_y = 0.0
            self._inspect_slide_x = 12.0
            self.tweens.tween_value(
                "research_inspect_slide",
                12.0,
                0.0,
                lambda v: setattr(self, "_inspect_slide_x", v),
                duration=0.18,
                ease="easeOutCubic",
            )

    def _compute_modal_rect(self, bounds: Tuple[int, int], y_offset: int = 0) -> pygame.Rect:
        sw, sh = bounds
        mw = min(1380, sw - 44)
        mh = min(720, sh - 130)
        mx = (sw - mw) // 2
        my = 92 + max(2, (sh - 126 - mh) // 2) + y_offset
        return pygame.Rect(mx, my, mw, mh)

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], y_offset: int = 0):
        sw, sh = bounds
        mouse = pygame.mouse.get_pos()
        surf.blit(RenderCache.vignette(sw, sh, darkness=190), (0, 0))

        modal = self._compute_modal_rect(bounds, y_offset=y_offset)
        unlocked_cnt = sum(1 for u in self._units_list if bool(u.get("Unlocked", True)))

        draw_modal_frame(
            surf,
            modal,
            title="UNIT ALMANAC  //  RESEARCH ARCHIVE",
            subtitle="COMPLETE ATTRIBUTE TELEMETRY, TRAITS & ARMAMENT SPECIFICATIONS",
            badge_text=f"DISCOVERED  {unlocked_cnt} / {len(self._units_list)}",
            badge_color=PALETTE["accent_gold"],
        )

        top_y = modal.y + 64
        body_h = modal.height - 76
        left_x = modal.x + 14
        left_w = int((modal.width - 42) * 0.52)
        right_x = left_x + left_w + 14
        right_w = modal.right - right_x - 14

        # --- LEFT PANE: SCROLLABLE 3:4 UNIT GRID ---
        tray = pygame.Rect(left_x, top_y, left_w, body_h)
        surf.blit(RenderCache.box(tray.width, tray.height, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=3), tray.topleft)

        self._card_rects.clear()
        if not self._units_list:
            emp = RenderCache.text("NO UNITS AVAILABLE IN ALMANAC DATABASE", size=13, color=PALETTE["text_muted"], bold=True)
            surf.blit(emp, (tray.centerx - emp.get_width() // 2, tray.centery - 10))
            return

        viewport = pygame.Rect(tray.x + 10, tray.y + 10, tray.width - 20, tray.height - 20)
        cols = 4
        gap_x, gap_y = 10, 10
        card_w = (viewport.width - 12 - gap_x * (cols - 1)) // cols
        port_w = card_w - 12
        port_h = int(round(port_w * (4.0 / 3.0)))
        card_h = 26 + port_h + 36

        total_rows = (len(self._units_list) + cols - 1) // cols
        self._scroll.set_metrics(viewport, total_rows * (card_h + gap_y) + 6)

        prev_clip = surf.get_clip()
        surf.set_clip(viewport)

        for idx, u_data in enumerate(self._units_list):
            row, col = idx // cols, idx % cols
            cx = viewport.x + 2 + col * (card_w + gap_x)
            cy = viewport.y + 2 + row * (card_h + gap_y) - int(round(self._scroll.scroll_y))
            c_rect = pygame.Rect(cx, cy, card_w, card_h)

            if c_rect.bottom < viewport.top or c_rect.top > viewport.bottom:
                continue

            self._card_rects.append((idx, c_rect))
            is_sel = idx == self.selected_index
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
                draw_corner_brackets(surf, pygame.Rect(cx, cy + lift, card_w, card_h), PALETTE["accent_gold"], length=7, thickness=2)

            surf.blit(RenderCache.text(f"#{idx + 1:02d}", size=10, color=PALETTE["accent_gold"] if is_sel else PALETTE["text_secondary"], bold=True), (cx + 8, cy + 6 + lift))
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
            n_surf = RenderCache.text(u_name, size=11, color=PALETTE["text_primary"] if is_unlocked else PALETTE["text_muted"], bold=True, max_width=card_w - 10)
            surf.blit(n_surf, (cx + (card_w - n_surf.get_width()) // 2, cy + card_h - 31 + lift))

            u_div = str(u_data.get("sub_domain") or "UNIT").upper()
            st_surf = RenderCache.text(u_div, size=9, color=PALETTE["accent_gold"] if is_unlocked else PALETTE["text_muted"], bold=True, max_width=card_w - 10)
            surf.blit(st_surf, (cx + (card_w - st_surf.get_width()) // 2, cy + card_h - 16 + lift))

        surf.set_clip(prev_clip)
        self._scroll.draw_scrollbar(surf)

        # --- RIGHT PANE: SCROLLABLE COMPLETE UNIT DOSSIER ---
        self._draw_research_inspector(surf, pygame.Rect(right_x, top_y, right_w, body_h))

    def _draw_research_inspector(self, surf: pygame.Surface, pane: pygame.Rect):
        idx = max(0, min(self.selected_index, len(self._units_list) - 1))
        unit = self._units_list[idx]
        is_unlocked = bool(unit.get("Unlocked", True))

        surf.blit(
            RenderCache.box(pane.width, pane.height, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=3, top_highlight=True),
            pane.topleft,
        )

        hdr = pygame.Rect(pane.x + 1, pane.y + 1, pane.width - 2, 36)
        surf.blit(RenderCache.box(hdr.width, hdr.height, PALETTE["glass_header"], radius=2), hdr.topleft)
        pygame.draw.line(surf, PALETTE["border_subtle"], (hdr.left, hdr.bottom), (hdr.right, hdr.bottom), 1)
        surf.blit(RenderCache.text("DOSSIER // COMPLETE COMBAT SPECIFICATION", size=11, color=PALETTE["accent_gold"], bold=True), (hdr.x + 14, hdr.y + 10))

        badge_col = PALETTE["accent_green"] if is_unlocked else PALETTE["accent_red"]
        b_txt = RenderCache.text("UNLOCKED" if is_unlocked else "CLASSIFIED", size=10, color=PALETTE["text_primary"], bold=True)
        bw = b_txt.get_width() + 18
        surf.blit(RenderCache.box(bw, 20, badge_col, radius=2), (hdr.right - bw - 10, hdr.y + 8))
        surf.blit(b_txt, (hdr.right - bw - 10 + (bw - b_txt.get_width()) // 2, hdr.y + 10))

        all_stats = extract_all_unit_stats(unit)
        traits = extract_unit_traits(unit)
        arsenal = extract_unit_arsenal(unit)
        unit_desc = extract_unit_description(unit)

        viewport = pygame.Rect(pane.x + 8, hdr.bottom + 6, pane.width - 16, pane.bottom - hdr.bottom - 12)
        cw = viewport.width - 14

        # Kalkulasi tinggi dinamis setiap bilah
        port_h = 152
        desc_lines = RenderCache.wrap_lines(unit_desc, size=12, max_width=cw - 24, bold=False)
        desc_bilah_h = 36 + max(1, len(desc_lines)) * 18

        stat_cols = 3
        stat_rows = max(1, (len(all_stats) + stat_cols - 1) // stat_cols) if all_stats else 1
        stats_sec_h = 26 + stat_rows * 44

        traits_sec_h = 28
        if not traits:
            traits_sec_h += 38
        else:
            for tr in traits:
                t_lines = RenderCache.wrap_lines(tr["desc"], size=11, max_width=cw - 28, bold=False)
                traits_sec_h += 30 + max(1, len(t_lines)) * 16 + 8

        arsenal_sec_h = 28
        if not arsenal:
            arsenal_sec_h += 38
        else:
            for ar in arsenal:
                a_lines = RenderCache.wrap_lines(ar["desc"], size=11, max_width=cw - 24, bold=False)
                arsenal_sec_h += 48 + max(1, len(a_lines)) * 16 + 8

        total_content_h = port_h + 12 + desc_bilah_h + 14 + stats_sec_h + 12 + traits_sec_h + 12 + arsenal_sec_h + 12
        self._inspector_scroll.set_metrics(viewport, total_content_h)

        prev_clip = surf.get_clip()
        surf.set_clip(viewport)

        dx = int(round(self._inspect_slide_x))
        ix = viewport.x + 4 + dx
        cur_y = viewport.y + 4 - int(round(self._inspector_scroll.scroll_y))

        # --- BILAH 1: PORTRAIT & IDENTITY HEADER ---
        port_w = 114
        p_box = pygame.Rect(ix, cur_y, port_w, port_h)
        surf.blit(RenderCache.box(port_w, port_h, PALETTE["card_bg"], border=PALETTE["border_gold"], border_w=1, radius=3), p_box.topleft)
        draw_corner_brackets(surf, p_box, PALETTE["accent_gold"], length=8, thickness=2)
        p_surf = AssetCache.get_aspect_fill(resolve_portrait_path(unit), port_w - 4, port_h - 4, border_radius=2)
        if p_surf:
            surf.blit(p_surf, (ix + 2, cur_y + 2))
        else:
            no_img = RenderCache.text("NO PORTRAIT", size=9, color=PALETTE["text_muted"], bold=True)
            surf.blit(no_img, (p_box.centerx - no_img.get_width() // 2, p_box.centery - no_img.get_height() // 2))

        info_x = ix + port_w + 14
        info_w = cw - port_w - 14
        u_div = str(unit.get("sub_domain") or "COMBAT UNIT").upper()
        u_name = str(unit.get("Name") or unit.get("name") or "UNKNOWN UNIT").upper()
        u_id = unit.get("UnitID") or unit.get("id") or (idx + 1)

        surf.blit(RenderCache.text(f"CLASS // {u_div}", size=11, color=PALETTE["accent_gold"], bold=True, max_width=info_w), (info_x, cur_y + 4))
        surf.blit(RenderCache.text(u_name, size=20, color=PALETTE["text_primary"], bold=True, max_width=info_w), (info_x, cur_y + 22))
        id_str = f"REGISTRY ID: UNIT-{int(u_id):03d}" if str(u_id).isdigit() else f"REGISTRY ID: {u_id}"
        surf.blit(RenderCache.text(id_str, size=11, color=PALETTE["text_muted"], bold=True), (info_x, cur_y + 50))

        summary_badges = [
            (f"{len(all_stats)} STATS", PALETTE["accent_gold"]),
            (f"{len(traits)} TRAITS", PALETTE["accent_green"]),
            (f"{len(arsenal)} ABILITIES", PALETTE["text_primary"]),
        ]
        bx_cur = info_x
        by_cur = cur_y + 78
        for b_lbl, b_col in summary_badges:
            bs = RenderCache.text(b_lbl, size=10, color=b_col, bold=True)
            bw_b = bs.get_width() + 14
            if bx_cur + bw_b > info_x + info_w:
                bx_cur = info_x
                by_cur += 26
            surf.blit(RenderCache.box(bw_b, 22, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=2), (bx_cur, by_cur))
            surf.blit(bs, (bx_cur + 7, by_cur + 4))
            bx_cur += bw_b + 8

        cur_y += port_h + 12

        # --- BILAH 2: DEDICATED DESCRIPTION PANE (TERPISAH DARI ABILITIES) ---
        surf.blit(
            RenderCache.box(cw, desc_bilah_h, PALETTE["card_bg"], border=PALETTE["border_gold"], border_w=1, radius=3, top_highlight=True),
            (ix, cur_y),
        )
        draw_diamond_pip(surf, ix + 14, cur_y + 15, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])
        surf.blit(RenderCache.text("DESCRIPTION", size=11, color=PALETTE["accent_gold"], bold=True), (ix + 26, cur_y + 8))
        ly = cur_y + 28
        for ln in desc_lines:
            surf.blit(RenderCache.text(ln, size=12, color=PALETTE["text_primary"], bold=False), (ix + 14, ly))
            ly += 18

        cur_y += desc_bilah_h + 14

        # --- BILAH 3: COMBAT ATTRIBUTES (CLEAN NUMERIC STATS) ---
        surf.blit(RenderCache.text(f"COMBAT ATTRIBUTES  ({len(all_stats)} REGISTERED STATS)", size=11, color=PALETTE["accent_gold"], bold=True), (ix + 2, cur_y))
        cur_y += 22
        if not all_stats:
            surf.blit(RenderCache.box(cw, 36, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (ix, cur_y))
            surf.blit(RenderCache.text("NO NUMERIC STATS RECORDED", size=11, color=PALETTE["text_muted"], bold=True), (ix + 12, cur_y + 10))
            cur_y += 42
        else:
            s_gap = 6
            cell_w = (cw - s_gap * (stat_cols - 1)) // stat_cols
            cell_h = 38
            for s_i, st in enumerate(all_stats):
                sr, sc = s_i // stat_cols, s_i % stat_cols
                sx = ix + sc * (cell_w + s_gap)
                sy = cur_y + sr * (cell_h + s_gap)
                surf.blit(RenderCache.box(cell_w, cell_h, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=2), (sx, sy))
                surf.blit(RenderCache.text(st["label"], size=9, color=PALETTE["text_muted"], bold=True, max_width=cell_w - 12), (sx + 8, sy + 4))
                val_disp = st["total_str"] + (f" ({st['delta_str']})" if st["delta_str"] else "")
                v_col = PALETTE["accent_gold"] if st["delta_str"] else PALETTE["text_primary"]
                surf.blit(RenderCache.text(val_disp, size=13, color=v_col, bold=True, max_width=cell_w - 12), (sx + 8, sy + 17))
            cur_y += stat_rows * (cell_h + s_gap) + 6

        # --- BILAH 4: UNIT TRAITS & PASSIVES (SQLITE [ID, VALUE...] RESOLVED) ---
        surf.blit(RenderCache.text(f"UNIT TRAITS & PASSIVES  ({len(traits)})", size=11, color=PALETTE["accent_gold"], bold=True), (ix + 2, cur_y))
        cur_y += 22
        if not traits:
            surf.blit(RenderCache.box(cw, 36, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (ix, cur_y))
            surf.blit(RenderCache.text("NO PASSIVE TRAITS FOR THIS UNIT", size=11, color=PALETTE["text_muted"], bold=True), (ix + 12, cur_y + 10))
            cur_y += 44
        else:
            for tr in traits:
                t_lines = RenderCache.wrap_lines(tr["desc"], size=11, max_width=cw - 28, bold=False)
                box_h = 30 + max(1, len(t_lines)) * 16
                surf.blit(RenderCache.box(cw, box_h, PALETTE["card_bg"], border=PALETTE["border_gold"], border_w=1, radius=3), (ix, cur_y))
                draw_diamond_pip(surf, ix + 14, cur_y + 14, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["text_primary"])
                surf.blit(RenderCache.text(tr["name"], size=12, color=PALETTE["text_primary"], bold=True, max_width=cw - 90), (ix + 26, cur_y + 6))
                if tr["badge"]:
                    bs = RenderCache.text(tr["badge"], size=10, color=PALETTE["ink_black"], bold=True)
                    bw_t = max(34, bs.get_width() + 12)
                    surf.blit(RenderCache.box(bw_t, 18, PALETTE["accent_gold"], radius=2), (ix + cw - bw_t - 8, cur_y + 5))
                    surf.blit(bs, (ix + cw - bw_t - 8 + (bw_t - bs.get_width()) // 2, cur_y + 7))
                ly = cur_y + 24
                for ln in t_lines:
                    surf.blit(RenderCache.text(ln, size=11, color=PALETTE["text_secondary"], bold=False), (ix + 14, ly))
                    ly += 16
                cur_y += box_h + 8

        cur_y += 4
        # --- BILAH 5: WEAPONS & COMBAT ABILITIES (TERPISAH DARI DESCRIPTION) ---
        surf.blit(RenderCache.text(f"WEAPONS & COMBAT ABILITIES  ({len(arsenal)})", size=11, color=PALETTE["accent_gold"], bold=True), (ix + 2, cur_y))
        cur_y += 22
        if not arsenal:
            surf.blit(RenderCache.box(cw, 36, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (ix, cur_y))
            surf.blit(RenderCache.text("NO WEAPONS OR ABILITIES RECORDED", size=11, color=PALETTE["text_muted"], bold=True), (ix + 12, cur_y + 10))
        else:
            for ar in arsenal:
                a_lines = RenderCache.wrap_lines(ar["desc"], size=11, max_width=cw - 24, bold=False)
                box_h = 48 + max(1, len(a_lines)) * 16
                surf.blit(RenderCache.box(cw, box_h, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (ix, cur_y))

                cat_s = RenderCache.text(ar["category"], size=9, color=PALETTE["ink_black"], bold=True)
                cw_tag = max(58, cat_s.get_width() + 12)
                surf.blit(RenderCache.box(cw_tag, 18, PALETTE["accent_blue"], radius=2), (ix + cw - cw_tag - 8, cur_y + 6))
                surf.blit(cat_s, (ix + cw - cw_tag - 8 + (cw_tag - cat_s.get_width()) // 2, cur_y + 8))

                surf.blit(RenderCache.text(ar["name"], size=12, color=PALETTE["text_primary"], bold=True, max_width=cw - cw_tag - 24), (ix + 12, cur_y + 6))
                st_line = f"DMG {ar['damage']}x{ar['iteration']}  •  PEN {ar['penetration']}  •  RNG {ar['range']}  •  AP {ar['cost']}  •  CD {ar['cooldown']}"
                surf.blit(RenderCache.text(st_line, size=10, color=PALETTE["accent_gold"], bold=True, max_width=cw - 24), (ix + 12, cur_y + 25))

                ly = cur_y + 42
                for ln in a_lines:
                    surf.blit(RenderCache.text(ln, size=11, color=PALETTE["text_secondary"], bold=False), (ix + 12, ly))
                    ly += 16
                cur_y += box_h + 8

        surf.set_clip(prev_clip)
        self._inspector_scroll.draw_scrollbar(surf)

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if self._scroll.handle_event(event):
            return True
        if self._inspector_scroll.handle_event(event):
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self._scroll.viewport.collidepoint(pos):
                for idx, rect in self._card_rects:
                    if rect.collidepoint(pos):
                        if self.sfx_mgr:
                            self.sfx_mgr.play("UIClick")
                        self.select_unit(idx)
                        return True
        return False