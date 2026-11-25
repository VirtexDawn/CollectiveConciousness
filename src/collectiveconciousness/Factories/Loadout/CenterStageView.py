import pygame
from typing import Callable, Optional, Dict, List, Tuple, Any
from ..UIFactory import (
    PALETTE,
    RenderCache,
    draw_diamond_pip,
    draw_corner_brackets,
    draw_stat_pillar,
)
from .LoadoutData import MAX_EQUIPPED_WEAPONS_PER_UNIT, build_headline_and_matrix_stats
from .TarotCardView import TarotCardView


class CenterStageView:
    """Panggung tengah Loadout: 3 slot senjata terpasang, kartu Tarot, traits, dan stat deck."""

    def __init__(self, tarot_view: TarotCardView):
        self.tarot_view = tarot_view
        self.equipped_slot_rects: List[Tuple[int, pygame.Rect]] = []

    def draw(
        self,
        surf: pygame.Surface,
        stage_left: int,
        stage_right: int,
        top_y: int,
        avail_h: int,
        selected_unit_key: str,
        units_map: Dict[str, Dict[str, Any]],
        slot_index: int,
        slot_name: str,
        slot_objs: List[Optional[Dict[str, Any]]],
        all_stats: List[Dict[str, Any]],
        unit_traits: List[Dict[str, str]],
        mouse: Tuple[int, int],
    ):
        stage_w = max(460, stage_right - stage_left)
        stage_cx = stage_left + stage_w // 2

        sel_unit = units_map[selected_unit_key]
        sel_name = str(sel_unit.get("Name") or selected_unit_key).upper()
        sel_div = str(sel_unit.get("sub_domain") or "OPERATIVE").upper()

        div_surf = RenderCache.text(f"CLASS // {sel_div}  •  SLOT {slot_index:02d} ({slot_name})", size=11, color=PALETTE["accent_gold"], bold=True)
        surf.blit(div_surf, (stage_cx - div_surf.get_width() // 2, top_y))
        name_surf = RenderCache.text(sel_name, size=23, color=PALETTE["text_primary"], bold=True)
        surf.blit(name_surf, (stage_cx - name_surf.get_width() // 2, top_y + 16))

        pillars, extra_stats = build_headline_and_matrix_stats(all_stats, sel_unit, slot_objs)
        matrix_cols = 4
        matrix_rows = max(1, (len(extra_stats) + matrix_cols - 1) // matrix_cols) if extra_stats else 0
        matrix_h = (matrix_rows * 26 + 10) if matrix_rows > 0 else 0
        pillar_h = 68
        deck_h = pillar_h + matrix_h + 6
        deck_y = top_y + avail_h - deck_h

        # Left Column: 3 Equipped Weapon Slots
        mid_top_y = top_y + 48
        mid_avail_h = max(240, deck_y - mid_top_y - 10)
        sq_size = min(106, max(84, (mid_avail_h - 24) // 3))
        sq_gap = 10
        slots_col_x = stage_left + 4
        self.equipped_slot_rects.clear()

        for pos_idx in range(MAX_EQUIPPED_WEAPONS_PER_UNIT):
            sy = mid_top_y + pos_idx * (sq_size + sq_gap)
            s_rect = pygame.Rect(slots_col_x, sy, sq_size, sq_size)
            w_obj = slot_objs[pos_idx]
            is_filled = w_obj is not None
            is_hov = is_filled and s_rect.collidepoint(mouse)

            surf.blit(
                RenderCache.box(
                    sq_size,
                    sq_size,
                    PALETTE["card_hover"] if is_hov else (PALETTE["card_active"] if is_filled else (16, 20, 26, 175)),
                    border=PALETTE["border_red"] if is_hov else (PALETTE["border_gold"] if is_filled else PALETTE["border_subtle"]),
                    border_w=2 if (is_filled or is_hov) else 1,
                    radius=3,
                    top_highlight=is_filled,
                ),
                s_rect.topleft,
            )

            id_txt = str(w_obj.get("AbilityID")) if is_filled else f"0{pos_idx + 1}"
            id_surf = RenderCache.text(id_txt, size=10, color=PALETTE["text_primary"] if is_filled else PALETTE["text_muted"], bold=True)
            bw = max(22, id_surf.get_width() + 8)
            surf.blit(RenderCache.box(bw, 17, PALETTE["glass_dark"], border=PALETTE["border_subtle"], border_w=1, radius=2), (slots_col_x + 5, sy + 5))
            surf.blit(id_surf, (slots_col_x + 5 + (bw - id_surf.get_width()) // 2, sy + 6))

            draw_diamond_pip(
                surf,
                s_rect.right - 13,
                sy + 14,
                radius=6,
                fill=PALETTE["glass_header"],
                border=PALETTE["accent_red"] if is_hov else (PALETTE["accent_gold"] if is_filled else PALETTE["border_subtle"]),
                active=is_filled,
            )

            if is_filled:
                self.equipped_slot_rects.append((pos_idx, s_rect))
                draw_corner_brackets(surf, s_rect, PALETTE["accent_red"] if is_hov else PALETTE["accent_gold"], length=7, thickness=2)

                w_cat = str(w_obj.get("sub_domain") or "GEAR").upper()
                cat_s = RenderCache.text(w_cat, size=9, color=PALETTE["accent_gold"], bold=True)
                surf.blit(cat_s, (s_rect.centerx - cat_s.get_width() // 2, sy + 27))

                eq_name = str(w_obj.get("Name") or w_obj.get("name") or "Weapon").upper()
                lines = RenderCache.wrap_lines(eq_name, size=11, max_width=sq_size - 12, bold=True)
                ly = sy + 42
                for ln in lines[:2]:
                    ls = RenderCache.text(ln, size=11, color=PALETTE["text_primary"], bold=True)
                    surf.blit(ls, (s_rect.centerx - ls.get_width() // 2, ly))
                    ly += 14

                hint = "UNEQUIP" if is_hov else f"DMG {w_obj.get('Damage', 0)}x{w_obj.get('Iteration', 1)} | PEN {w_obj.get('Penetration', 0)}"
                h_col = PALETTE["accent_red"] if is_hov else PALETTE["text_secondary"]
                hs = RenderCache.text(hint, size=8, color=h_col, bold=True, max_width=sq_size - 8)
                surf.blit(hs, (s_rect.centerx - hs.get_width() // 2, s_rect.bottom - 15))
            else:
                emp_s = RenderCache.text("EMPTY", size=10, color=PALETTE["text_muted"], bold=True)
                surf.blit(emp_s, (s_rect.centerx - emp_s.get_width() // 2, s_rect.centery - emp_s.get_height() // 2 + 4))

        # Right Column inside Center Stage: Active Operative Traits Strip
        trait_col_w = min(220, max(168, int(stage_w * 0.29)))
        trait_col_x = stage_right - trait_col_w - 4
        trait_col_h = sq_size * 3 + sq_gap * 2
        surf.blit(RenderCache.box(trait_col_w, trait_col_h, PALETTE["glass_panel"], border=PALETTE["border_subtle"], border_w=1, radius=3), (trait_col_x, mid_top_y))
        surf.blit(RenderCache.box(trait_col_w - 2, 26, PALETTE["glass_header"], radius=2), (trait_col_x + 1, mid_top_y + 1))
        surf.blit(RenderCache.text(f"OPERATIVE TRAITS ({len(unit_traits)})", size=10, color=PALETTE["accent_gold"], bold=True), (trait_col_x + 10, mid_top_y + 7))

        ty_cur = mid_top_y + 32
        if not unit_traits:
            surf.blit(RenderCache.text("NO PASSIVE TRAITS", size=10, color=PALETTE["text_muted"], bold=True), (trait_col_x + 10, ty_cur + 6))
        else:
            for tr in unit_traits:
                if ty_cur + 46 > mid_top_y + trait_col_h - 4:
                    break
                draw_diamond_pip(surf, trait_col_x + 12, ty_cur + 8, radius=4, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])
                t_hdr = f"{tr['name']}" + (f" [{tr['badge']}]" if tr["badge"] else "")
                surf.blit(RenderCache.text(t_hdr, size=10, color=PALETTE["text_primary"], bold=True, max_width=trait_col_w - 26), (trait_col_x + 22, ty_cur + 1))
                d_lines = RenderCache.wrap_lines(tr["desc"], size=9, max_width=trait_col_w - 26, bold=False)
                dy_l = ty_cur + 16
                for dl in d_lines[:3]:
                    surf.blit(RenderCache.text(dl, size=9, color=PALETTE["text_secondary"], bold=False), (trait_col_x + 22, dy_l))
                    dy_l += 12
                ty_cur = dy_l + 6
                pygame.draw.line(surf, PALETTE["border_subtle"], (trait_col_x + 8, ty_cur - 3), (trait_col_x + trait_col_w - 8, ty_cur - 3), 1)

        # Center Tarot Card Showcase
        char_x = slots_col_x + sq_size + 12
        char_w = max(130, trait_col_x - char_x - 12)
        char_h = max(180, deck_y - mid_top_y - 12)
        tarot_stage_rect = pygame.Rect(char_x, mid_top_y, char_w, char_h)
        self.tarot_view.draw(surf, tarot_stage_rect, selected_unit_key, units_map, mouse)

        # Bottom Stat Deck: 4 Headline Pillars + Full Attribute Matrix
        pygame.draw.line(surf, PALETTE["border_subtle"], (stage_left + 4, deck_y - 4), (stage_right - 4, deck_y - 4), 1)
        col_w = (stage_w - 8) // len(pillars)
        for c_i, (st_title, st_val, st_sec, st_col) in enumerate(pillars):
            sc_rect = pygame.Rect(stage_left + 4 + c_i * col_w, deck_y, col_w, pillar_h)
            draw_stat_pillar(surf, sc_rect, st_title, st_val, secondary_str=st_sec, accent=st_col)
            if c_i > 0:
                pygame.draw.line(surf, PALETTE["border_subtle"], (sc_rect.left, sc_rect.y + 12), (sc_rect.left, sc_rect.bottom - 8), 1)

        if extra_stats:
            mat_y = deck_y + pillar_h + 2
            surf.blit(RenderCache.box(stage_w - 8, matrix_h, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=3), (stage_left + 4, mat_y))
            cell_w = (stage_w - 20) // matrix_cols
            for s_idx_i, st_item in enumerate(extra_stats):
                mr, mc = s_idx_i // matrix_cols, s_idx_i % matrix_cols
                cx = stage_left + 10 + mc * cell_w
                cy = mat_y + 5 + mr * 26
                lbl_s = RenderCache.text(st_item["label"], size=9, color=PALETTE["text_muted"], bold=True, max_width=cell_w - 58)
                surf.blit(lbl_s, (cx + 4, cy + 5))

                val_txt = st_item["total_str"]
                val_col = PALETTE["accent_gold"] if abs(st_item["delta"]) > 1e-6 else PALETTE["text_primary"]
                if st_item["delta_str"]:
                    val_txt = f"{st_item['total_str']} ({st_item['delta_str']})"
                val_s = RenderCache.text(val_txt, size=10, color=val_col, bold=True, max_width=64)
                surf.blit(val_s, (cx + cell_w - val_s.get_width() - 6, cy + 4))

    def handle_slot_click(self, pos: Tuple[int, int], on_unequip_slot: Callable[[int], None], sfx_mgr=None) -> bool:
        for slot_pos, rect in self.equipped_slot_rects:
            if rect.collidepoint(pos):
                if sfx_mgr:
                    sfx_mgr.play("UIClick")
                on_unequip_slot(slot_pos)
                return True
        return False