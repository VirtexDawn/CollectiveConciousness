from __future__ import annotations

import math
import pygame
from typing import Any, Dict, Optional, Tuple

from ...Factories.UIFactory import AssetCache, PALETTE, RenderCache, draw_diamond_pip
from ...WorldFactories.WorldConstruct import StageActor
from ..GameMechanic import LoadoutCardData
from ..HUD.GLPrimitives import LRUCache
from .TarotTheme import CATEGORY_STYLES, draw_four_point_star, resolve_arcana, wrap_card_lines


class TarotCardBakery:
    """Factory & LRU Surface Cache untuk visual kartu Tarot, mini loadout, badge AP, halo, dan sheen."""

    SHEEN_STEPS: int = 13

    def __init__(self, mini_w: int, mini_h: int):
        self.mini_w = mini_w
        self.mini_h = mini_h

        self._card_cache = LRUCache(max_items=32)
        self._prompt_pill_cache = LRUCache(max_items=64)
        self._mini_cache = LRUCache(max_items=96)
        self._rotozoom_cache = LRUCache(max_items=256)
        self._sheen_cache = LRUCache(max_items=48)
        self._ap_badge_cache = LRUCache(max_items=24)

        self._halo_base: Optional[pygame.Surface] = None
        self._mini_glow_base: Optional[pygame.Surface] = None
        self._medallion_cache: Dict[int, pygame.Surface] = {}

    def invalidate_loadouts(self):
        self._mini_cache.clear()
        self._rotozoom_cache.clear()

    def get_medallion(self, side: int) -> pygame.Surface:
        key = -1 if side < 0 else 1
        cached = self._medallion_cache.get(key)
        if cached is not None:
            return cached
        sz = 64
        cx, cy = sz // 2, sz // 2
        surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
        pygame.draw.circle(surf, (22, 26, 38), (cx, cy), 30)
        pygame.draw.circle(surf, (186, 62, 66) if key < 0 else (58, 118, 206), (cx, cy), 23)
        pygame.draw.circle(surf, PALETTE["border_gold"], (cx, cy), 30, width=2)
        draw_diamond_pip(surf, cx, cy, radius=9, fill=(255, 236, 174), border=PALETTE["border_gold"], active=True)
        self._medallion_cache[key] = surf
        return surf

    def get_halo(self) -> pygame.Surface:
        if self._halo_base is not None:
            return self._halo_base
        size = 540
        h_cx, h_cy = size // 2, size // 2
        halo = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.circle(halo, (255, 204, 108, 34), (h_cx, h_cy), 235)
        pygame.draw.circle(halo, (226, 84, 78, 24), (h_cx, h_cy), 165)
        for ray_i in range(8):
            ang = ray_i * (math.pi / 4.0)
            pygame.draw.line(
                halo,
                (255, 226, 152, 46),
                (h_cx, h_cy),
                (int(h_cx + math.cos(ang) * 255), int(h_cy + math.sin(ang) * 255)),
                width=3,
            )
        self._halo_base = halo
        return halo

    def get_mini_glow(self) -> pygame.Surface:
        if self._mini_glow_base is not None:
            return self._mini_glow_base
        gw, gh = self.mini_w + 26, self.mini_h + 26
        glow_surf = pygame.Surface((gw, gh), pygame.SRCALPHA)
        pygame.draw.rect(glow_surf, (255, 214, 118, 90), (0, 0, gw, gh), border_radius=22)
        self._mini_glow_base = glow_surf
        return glow_surf

    def get_sheen(self, cw: int, ch: int, radius: int, step_idx: int) -> pygame.Surface:
        s_key = (cw, ch, radius, step_idx)
        cached = self._sheen_cache.fetch(s_key)
        if cached is not None:
            return cached

        sheen_pos = -0.45 + (step_idx / float(self.SHEEN_STEPS)) * 1.90
        sx_line = int(sheen_pos * cw)
        sheen_layer = pygame.Surface((cw, ch), pygame.SRCALPHA)
        pygame.draw.polygon(
            sheen_layer,
            (255, 246, 206, 68),
            [(sx_line - 36, 0), (sx_line + 18, 0), (sx_line - 44, ch), (sx_line - 98, ch)],
        )
        mask = pygame.Surface((cw, ch), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, cw, ch), border_radius=radius)
        sheen_layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        return self._sheen_cache.store(s_key, sheen_layer)

    def get_rotozoom(self, base_surf: pygame.Surface, angle: float, scale: float) -> pygame.Surface:
        q_angle = round(angle * 2.0) * 0.5
        q_scale = round(scale * 50.0) * 0.02
        rz_key = (id(base_surf), q_angle, q_scale)
        cached = self._rotozoom_cache.fetch(rz_key)
        if cached is not None:
            return cached
        rot_surf = pygame.transform.rotozoom(base_surf, q_angle, q_scale)
        return self._rotozoom_cache.store(rz_key, rot_surf)

    def get_ap_badge(self, ap_value: int) -> pygame.Surface:
        """Di-bake 1x per nilai AP (scaling animasi dilakukan langsung di GPU)."""
        cached = self._ap_badge_cache.fetch(ap_value)
        if cached is not None:
            return cached

        bw, bh = 118, 66
        badge_surf = pygame.Surface((bw + 28, bh + 28), pygame.SRCALPHA)
        poly = [
            (12, 4), (bw - 8, 4), (bw + 12, bh // 2), (bw - 8, bh),
            (bw // 2 + 14, bh), (bw + 18, bh + 18), (bw // 2 - 4, bh), (12, bh), (2, bh // 2),
        ]
        pygame.draw.polygon(badge_surf, (182, 42, 48, 248), poly)

        clip_mask = pygame.Surface((bw + 28, bh + 28), pygame.SRCALPHA)
        pygame.draw.polygon(clip_mask, (255, 255, 255, 255), poly)

        pattern_layer = pygame.Surface((bw + 28, bh + 28), pygame.SRCALPHA)
        for gx in range(0, bw + 28, 18):
            for gy in range(0, bh + 20, 18):
                pygame.draw.polygon(pattern_layer, (220, 72, 66, 145), [(gx, gy - 8), (gx + 8, gy), (gx, gy + 8), (gx - 8, gy)])
        pattern_layer.blit(clip_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        badge_surf.blit(pattern_layer, (0, 0))
        pygame.draw.polygon(badge_surf, (255, 228, 138), poly, width=2)

        rot_badge = pygame.transform.rotozoom(badge_surf, 7.0, 1.0)
        num_s = RenderCache.text(str(ap_value), size=32, color=(255, 248, 218), bold=True)
        shadow_s = RenderCache.text(str(ap_value), size=32, color=(92, 18, 20), bold=True)
        cx_n = rot_badge.get_width() // 2 - 4
        cy_n = rot_badge.get_height() // 2 - 5
        rot_badge.blit(shadow_s, (cx_n - num_s.get_width() // 2 + 2, cy_n - num_s.get_height() // 2 + 2))
        rot_badge.blit(num_s, (cx_n - num_s.get_width() // 2, cy_n - num_s.get_height() // 2))

        return self._ap_badge_cache.store(ap_value, rot_badge)

    def get_prompt_pill(
        self,
        pill_w: int,
        pill_h: int,
        action_prompt: str,
        is_hovered: bool,
        is_confirmed: bool,
    ) -> Tuple[pygame.Surface, Tuple[Any, ...]]:
        """Overlay pill terpisah agar perubahan target tidak me-rebuild kartu portrait 364x520."""
        p_key = (pill_w, pill_h, action_prompt, is_hovered, is_confirmed)
        cached = self._prompt_pill_cache.fetch(p_key)
        if cached is not None:
            return cached, p_key

        is_targeting = action_prompt.startswith(("SELECT TARGET", "CONFIRM TARGET"))
        if is_confirmed:
            pill_bg, pill_bd, pill_fg = (22, 62, 48, 242), (112, 232, 172), (210, 255, 232)
        elif is_targeting:
            pill_bg, pill_bd, pill_fg = (58, 36, 16, 246), (255, 214, 96), (255, 242, 186)
        elif is_hovered:
            pill_bg, pill_bd, pill_fg = (168, 44, 52, 248), (255, 234, 146), (255, 250, 224)
        else:
            pill_bg, pill_bd, pill_fg = (26, 20, 32, 238), PALETTE["accent_gold"], PALETTE["accent_gold"]

        pill_surf = pygame.Surface((pill_w, pill_h), pygame.SRCALPHA)
        pygame.draw.rect(pill_surf, pill_bg, (0, 0, pill_w, pill_h), border_radius=7)
        pygame.draw.rect(pill_surf, pill_bd, (0, 0, pill_w, pill_h), width=2, border_radius=7)
        pr_s = RenderCache.text(action_prompt, size=11, color=pill_fg, bold=True, max_width=pill_w - 16)
        pill_surf.blit(pr_s, ((pill_w - pr_s.get_width()) // 2, (pill_h - pr_s.get_height()) // 2))

        return self._prompt_pill_cache.store(p_key, pill_surf), p_key

    def build_main_card(
        self,
        actor: Optional[StageActor],
        card_w: int,
        card_h: int,
        is_hovered: bool,
        is_confirmed: bool = False,
    ) -> Tuple[pygame.Surface, Tuple[Any, ...]]:
        actor_key = actor.actor_id if actor else "none"
        unit_key = actor.unit_key if actor else "none"
        faction = actor.faction if actor else "player"
        portrait_key = str(actor.portrait_path or "") if actor else ""
        cache_key = (actor_key, unit_key, faction, portrait_key, is_hovered, is_confirmed, card_w, card_h)
        cached = self._card_cache.fetch(cache_key)
        if cached is not None:
            return cached, cache_key

        card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
        roman, arcana_name = resolve_arcana(actor)

        ac = tuple(max(45, min(255, int(c * 255))) for c in actor.accent_color) if actor else PALETTE["accent_gold"]
        suit_col = (
            (226, 70, 78) if (actor and actor.faction == "enemy")
            else ((64, 184, 142) if (actor and actor.faction == "npc") else ac)
        )

        pygame.draw.rect(card, (13, 15, 23, 252), (0, 0, card_w, card_h), border_radius=24)
        grad_top = pygame.Surface((card_w - 16, 132), pygame.SRCALPHA)
        grad_top.fill((*suit_col, 48))
        card.blit(grad_top, (8, 8))

        if is_confirmed:
            outer_border = (118, 236, 178) if not is_hovered else (255, 238, 156)
        else:
            outer_border = (255, 232, 142) if is_hovered else PALETTE["border_gold"]

        pygame.draw.rect(card, outer_border, (2, 2, card_w - 4, card_h - 4), width=4, border_radius=24)
        pygame.draw.rect(card, (182, 146, 70, 225), (16, 16, card_w - 32, card_h - 32), width=2, border_radius=18)

        draw_diamond_pip(card, 40, 44, radius=14, fill=suit_col, border=outer_border, active=True)
        draw_diamond_pip(card, card_w - 40, card_h - 44, radius=14, fill=suit_col, border=outer_border, active=True)

        roman_s = RenderCache.text(roman, size=28, color=PALETTE["accent_gold"], bold=True)
        card.blit(roman_s, ((card_w - roman_s.get_width()) // 2, 26))
        pygame.draw.line(card, (196, 158, 78), (64, 44), ((card_w - roman_s.get_width()) // 2 - 18, 44), 2)
        pygame.draw.line(card, (196, 158, 78), ((card_w + roman_s.get_width()) // 2 + 18, 44), (card_w - 64, 44), 2)

        art_x, art_y, art_w, art_h = 28, 74, card_w - 56, card_h - 178
        art_rect = pygame.Rect(art_x, art_y, art_w, art_h)
        pygame.draw.rect(card, (20, 24, 36), art_rect, border_radius=14)

        portrait_surf = AssetCache.get_fitted(portrait_key, art_w, art_h) if portrait_key else None
        if portrait_surf is not None:
            card.blit(portrait_surf, art_rect.topleft)
            fade = pygame.Surface((art_w, 64), pygame.SRCALPHA)
            fade.fill((10, 12, 18, 178))
            card.blit(fade, (art_x, art_rect.bottom - 64))
        else:
            cx_a, cy_a = art_rect.centerx, art_rect.centery
            pygame.draw.circle(card, (*suit_col, 95), (cx_a, cy_a), min(art_w, art_h) // 3, width=3)
            draw_four_point_star(card, cx_a, cy_a, 62, 18, fill=suit_col, border=outer_border)

        pygame.draw.rect(card, outer_border, art_rect, width=3, border_radius=14)

        banner_h = 68
        banner_y = card_h - banner_h - 24
        pygame.draw.rect(card, (20, 24, 36, 248), (24, banner_y, card_w - 48, banner_h), border_radius=10)
        pygame.draw.rect(card, (196, 158, 78), (24, banner_y, card_w - 48, banner_h), width=2, border_radius=10)

        arc_s = RenderCache.text(arcana_name, size=16, color=PALETTE["accent_gold"], bold=True, max_width=card_w - 64)
        card.blit(arc_s, ((card_w - arc_s.get_width()) // 2, banner_y + 8))

        char_label = actor.name if actor is not None else "NO OPERATIVE"
        name_s = RenderCache.text(char_label, size=22, color=PALETTE["text_primary"], bold=True, max_width=card_w - 58)
        card.blit(name_s, ((card_w - name_s.get_width()) // 2, banner_y + 32))

        return self._card_cache.store(cache_key, card), cache_key

    def build_mini_card(
        self,
        item: LoadoutCardData,
        slot_idx: int,
        cw: int,
        ch: int,
        is_selected: bool,
        is_hovered: bool,
        is_affordable: bool = True,
        lock_reason: str = "",
        is_confirmed_card: bool = False,
    ) -> Tuple[pygame.Surface, Tuple[Any, ...]]:
        state_tag = "CONFIRMED" if is_confirmed_card else ("" if is_affordable else lock_reason)
        c_key = (item.ability_id, item.name, item.cost, slot_idx, is_selected, is_hovered, state_tag)
        cached = self._mini_cache.fetch(c_key)
        if cached is not None:
            return cached, c_key

        style = CATEGORY_STYLES.get(item.category.lower(), CATEGORY_STYLES["default"])
        s_col, a_col = style["color"], style["accent"]

        surf = pygame.Surface((cw, ch), pygame.SRCALPHA)
        bg_col = (20, 24, 38, 254) if (is_selected or is_hovered or is_confirmed_card) else (13, 16, 25, 250)
        pygame.draw.rect(surf, bg_col, (0, 0, cw, ch), border_radius=16)

        top_tint = pygame.Surface((cw - 12, 86), pygame.SRCALPHA)
        top_tint.fill((*s_col, 64 if is_confirmed_card else (56 if (is_selected or is_hovered) else 38)))
        surf.blit(top_tint, (6, 6))

        if is_confirmed_card:
            border_col = (122, 242, 182)
        elif not is_affordable:
            border_col = (146, 68, 74)
        else:
            border_col = (255, 236, 148) if (is_selected or is_hovered) else PALETTE["border_gold"]

        pygame.draw.rect(surf, border_col, (1, 1, cw - 2, ch - 2), width=3, border_radius=16)
        pygame.draw.rect(surf, (*s_col, 175), (10, 10, cw - 20, ch - 20), width=1, border_radius=11)

        draw_diamond_pip(surf, 22, ch - 22, radius=6, fill=s_col, border=border_col, active=True)
        draw_diamond_pip(surf, cw - 22, ch - 22, radius=6, fill=s_col, border=border_col, active=True)

        pip_fill = s_col if (is_affordable or is_confirmed_card) else (138, 36, 44)
        pip_border = (255, 240, 178) if (is_affordable or is_confirmed_card) else (235, 118, 124)
        draw_diamond_pip(surf, 32, 32, radius=18, fill=pip_fill, border=pip_border, active=True)
        cost_col = (255, 252, 236) if (is_affordable or is_confirmed_card) else (255, 148, 154)
        cost_s = RenderCache.text(str(item.cost), size=18, color=cost_col, bold=True)
        surf.blit(cost_s, (32 - cost_s.get_width() // 2, 32 - cost_s.get_height() // 2))

        cat_s = RenderCache.text(item.category.upper(), size=12, color=a_col, bold=True)
        surf.blit(cat_s, ((cw - cat_s.get_width()) // 2, 24))
        pygame.draw.line(surf, (196, 158, 78, 170), (58, 32), ((cw - cat_s.get_width()) // 2 - 8, 32), 1)
        pygame.draw.line(surf, (196, 158, 78, 170), ((cw + cat_s.get_width()) // 2 + 8, 32), (cw - 56, 32), 1)

        key_s = RenderCache.text(f"[{slot_idx + 1}]", size=13, color=PALETTE["accent_gold"], bold=True)
        surf.blit(key_s, (cw - key_s.get_width() - 18, 22))

        emblem_cy = 104
        pygame.draw.circle(surf, (*s_col, 48), (cw // 2, emblem_cy), 42)
        pygame.draw.circle(surf, (*a_col, 150), (cw // 2, emblem_cy), 42, width=2)
        pygame.draw.circle(surf, (196, 158, 78, 140), (cw // 2, emblem_cy), 31, width=1)
        draw_four_point_star(surf, cw // 2, emblem_cy, 26, 8.5, fill=s_col, border=(255, 242, 192))

        name_box_y = 160
        pygame.draw.rect(surf, (22, 26, 40, 246), (16, name_box_y, cw - 32, 38), border_radius=7)
        pygame.draw.rect(surf, border_col, (16, name_box_y, cw - 32, 38), width=1, border_radius=7)
        name_s = RenderCache.text(item.name, size=15, color=PALETTE["text_primary"], bold=True, max_width=cw - 42)
        surf.blit(name_s, ((cw - name_s.get_width()) // 2, name_box_y + (38 - name_s.get_height()) // 2))

        stat_label = f"{item.stat_line}  •  PEN {item.penetration}" if item.penetration > 0 else item.stat_line
        stat_s = RenderCache.text(stat_label, size=14, color=PALETTE["accent_gold"], bold=True, max_width=cw - 28)
        surf.blit(stat_s, ((cw - stat_s.get_width()) // 2, 208))

        desc_rect = pygame.Rect(16, 234, cw - 32, 60)
        pygame.draw.rect(surf, (17, 20, 32, 220), desc_rect, border_radius=6)
        pygame.draw.rect(surf, (132, 112, 66, 130), desc_rect, width=1, border_radius=6)
        lines = wrap_card_lines(item.description, size=12, max_width=cw - 46, max_lines=2)
        line_h = 18
        start_ly = desc_rect.centery - (len(lines) * line_h) // 2
        for li, line_txt in enumerate(lines):
            ls = RenderCache.text(line_txt, size=12, color=PALETTE["text_secondary"], bold=False, max_width=cw - 44)
            surf.blit(ls, ((cw - ls.get_width()) // 2, start_ly + li * line_h))

        tgt_s = RenderCache.text(f"TARGET // {item.target_label}", size=10, color=PALETTE["text_muted"], bold=True)
        surf.blit(tgt_s, ((cw - tgt_s.get_width()) // 2, ch - 28))

        if is_confirmed_card:
            stamp_s = RenderCache.text("CONFIRMED", size=12, color=(212, 255, 232), bold=True)
            badge_rect = pygame.Rect((cw - stamp_s.get_width() - 24) // 2, 124, stamp_s.get_width() + 24, 24)
            pygame.draw.rect(surf, (20, 66, 50, 245), badge_rect, border_radius=6)
            pygame.draw.rect(surf, (118, 242, 182), badge_rect, width=2, border_radius=6)
            surf.blit(stamp_s, (badge_rect.x + 12, badge_rect.y + 4))
        elif not is_affordable:
            dim = pygame.Surface((cw, ch), pygame.SRCALPHA)
            pygame.draw.rect(dim, (10, 12, 18, 136), (0, 0, cw, ch), border_radius=16)
            surf.blit(dim, (0, 0))
            lock_s = RenderCache.text(lock_reason or "LOCKED", size=11, color=(255, 138, 144), bold=True)
            badge_rect = pygame.Rect((cw - lock_s.get_width() - 18) // 2, 124, lock_s.get_width() + 18, 22)
            pygame.draw.rect(surf, (46, 16, 22, 240), badge_rect, border_radius=5)
            pygame.draw.rect(surf, (226, 78, 86), badge_rect, width=1, border_radius=5)
            surf.blit(lock_s, (badge_rect.x + 9, badge_rect.y + 4))

        return self._mini_cache.store(c_key, surf), c_key