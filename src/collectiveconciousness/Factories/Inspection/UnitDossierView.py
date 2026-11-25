import pygame
from typing import Dict, Any
from ..UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    SmoothScrollView,
    resolve_portrait_path,
    draw_diamond_pip,
    draw_corner_brackets,
    extract_all_unit_stats,
    extract_unit_traits,
    extract_unit_arsenal,
)
from .AlmanacData import resolve_unit_description


class UnitDossierView:
    """Panel kanan Almanac: Scrollable Full Dossier 5 bilah spesifikasi unit."""

    def __init__(self):
        self.scroll = SmoothScrollView()

    def draw(
        self,
        surf: pygame.Surface,
        pane: pygame.Rect,
        unit: Dict[str, Any],
        unit_index: int,
        inspect_slide_x: float = 0.0,
    ):
        is_unlocked = bool(unit.get("Unlocked", True))

        surf.blit(
            RenderCache.box(
                pane.width,
                pane.height,
                PALETTE["glass_tray"],
                border=PALETTE["border_subtle"],
                border_w=1,
                radius=3,
                top_highlight=True,
            ),
            pane.topleft,
        )

        hdr = pygame.Rect(pane.x + 1, pane.y + 1, pane.width - 2, 36)
        surf.blit(RenderCache.box(hdr.width, hdr.height, PALETTE["glass_header"], radius=2), hdr.topleft)
        pygame.draw.line(surf, PALETTE["border_subtle"], (hdr.left, hdr.bottom), (hdr.right, hdr.bottom), 1)
        surf.blit(
            RenderCache.text("DOSSIER // COMPLETE COMBAT SPECIFICATION", size=11, color=PALETTE["accent_gold"], bold=True),
            (hdr.x + 14, hdr.y + 10),
        )

        badge_col = PALETTE["accent_green"] if is_unlocked else PALETTE["accent_red"]
        b_txt = RenderCache.text("UNLOCKED" if is_unlocked else "CLASSIFIED", size=10, color=PALETTE["text_primary"], bold=True)
        bw = b_txt.get_width() + 18
        surf.blit(RenderCache.box(bw, 20, badge_col, radius=2), (hdr.right - bw - 10, hdr.y + 8))
        surf.blit(b_txt, (hdr.right - bw - 10 + (bw - b_txt.get_width()) // 2, hdr.y + 10))

        all_stats = extract_all_unit_stats(unit)
        traits = extract_unit_traits(unit)
        arsenal = extract_unit_arsenal(unit)
        unit_desc = resolve_unit_description(unit)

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
        self.scroll.set_metrics(viewport, total_content_h)

        prev_clip = surf.get_clip()
        surf.set_clip(viewport)

        dx = int(round(inspect_slide_x))
        ix = viewport.x + 4 + dx
        cur_y = viewport.y + 4 - int(round(self.scroll.scroll_y))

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
        u_id = unit.get("UnitID") or unit.get("id") or (unit_index + 1)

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

        # --- BILAH 2: DEDICATED DESCRIPTION PANE ---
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

        # --- BILAH 3: COMBAT ATTRIBUTES ---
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

        # --- BILAH 4: UNIT TRAITS & PASSIVES ---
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
        # --- BILAH 5: WEAPONS & COMBAT ABILITIES ---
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
        self.scroll.draw_scrollbar(surf)

    def handle_event(self, event: pygame.event.Event) -> bool:
        return self.scroll.handle_event(event)