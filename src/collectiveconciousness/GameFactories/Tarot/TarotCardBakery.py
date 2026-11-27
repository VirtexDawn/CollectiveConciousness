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
    """Factory & LRU Surface Cache untuk visual kartu Tarot Utama & Mini (Ornate Celestial Edition)."""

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

    @staticmethod
    def _draw_astrolabe_mandala(
        surf: pygame.Surface,
        cx: float,
        cy: float,
        outer_r: float,
        primary_col: Tuple[int, int, int],
        accent_col: Tuple[int, int, int],
    ):
        """Menggambar diagram astrolabe & oktagram celestial ke dalam surface yang di-cache."""
        pygame.draw.circle(surf, (*primary_col, 34), (int(cx), int(cy)), int(outer_r))
        pygame.draw.circle(surf, (*accent_col, 130), (int(cx), int(cy)), int(outer_r), width=2)
        pygame.draw.circle(surf, (214, 176, 92, 125), (int(cx), int(cy)), int(outer_r * 0.78), width=1)

        # 16 tick kompas
        for deg in range(0, 360, 22):
            rad = math.radians(deg)
            is_major = (deg % 45 == 0)
            r1 = outer_r - (7.0 if is_major else 4.0)
            r2 = outer_r - 1.5
            p1 = (cx + math.cos(rad) * r1, cy + math.sin(rad) * r1)
            p2 = (cx + math.cos(rad) * r2, cy + math.sin(rad) * r2)
            pygame.draw.line(surf, (*accent_col, 170 if is_major else 95), p1, p2, width=1)

        # Dual rotated squares (octagram star)
        sq_r = outer_r * 0.76
        for rot_off in (0.0, 45.0):
            pts = [
                (
                    cx + math.cos(math.radians(rot_off + k * 90.0)) * sq_r,
                    cy + math.sin(math.radians(rot_off + k * 90.0)) * sq_r,
                )
                for k in range(4)
            ]
            pygame.draw.polygon(surf, (*primary_col, 110), pts, width=1)

    @staticmethod
    def _draw_filigree_corners(
        surf: pygame.Surface,
        w: int,
        h: int,
        inset: int,
        arm: int,
        col: Tuple[int, int, int],
    ):
        """Aksen siku filigree emas di keempat sudut bingkai kartu."""
        x0, y0, x1, y1 = inset, inset, w - inset, h - inset
        corners = [
            [(x0, y0 + arm), (x0, y0), (x0 + arm, y0)],
            [(x1 - arm, y0), (x1, y0), (x1, y0 + arm)],
            [(x1, y1 - arm), (x1, y1), (x1 - arm, y1)],
            [(x0 + arm, y1), (x0, y1), (x0, y1 - arm)],
        ]
        for poly in corners:
            pygame.draw.lines(surf, col, False, poly, width=2)

    def get_medallion(self, side: int) -> pygame.Surface:
        key = -1 if side < 0 else 1
        cached = self._medallion_cache.get(key)
        if cached is not None:
            return cached
        sz = 64
        cx, cy = sz // 2, sz // 2
        surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
        pygame.draw.circle(surf, (14, 17, 28, 245), (cx, cy), 30)
        pygame.draw.circle(surf, (192, 58, 66) if key < 0 else (56, 122, 214), (cx, cy), 23)
        pygame.draw.circle(surf, PALETTE["border_gold"], (cx, cy), 30, width=2)
        pygame.draw.circle(surf, (255, 232, 162, 140), (cx, cy), 25, width=1)
        draw_four_point_star(surf, cx, cy, 13.0, 4.2, fill=(255, 244, 198), border=PALETTE["border_gold"])
        self._medallion_cache[key] = surf
        return surf

    def get_halo(self) -> pygame.Surface:
        if self._halo_base is not None:
            return self._halo_base
        size = 540
        h_cx, h_cy = size // 2, size // 2
        halo = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.circle(halo, (255, 204, 108, 36), (h_cx, h_cy), 235)
        pygame.draw.circle(halo, (226, 84, 78, 24), (h_cx, h_cy), 165)
        pygame.draw.circle(halo, (255, 224, 144, 78), (h_cx, h_cy), 218, width=2)
        pygame.draw.circle(halo, (255, 224, 144, 48), (h_cx, h_cy), 196, width=1)
        for ray_i in range(16):
            ang = ray_i * (math.pi / 8.0)
            is_maj = ray_i % 2 == 0
            r_start = 140 if is_maj else 175
            r_end = 256 if is_maj else 232
            pygame.draw.line(
                halo,
                (255, 226, 152, 54 if is_maj else 28),
                (int(h_cx + math.cos(ang) * r_start), int(h_cy + math.sin(ang) * r_start)),
                (int(h_cx + math.cos(ang) * r_end), int(h_cy + math.sin(ang) * r_end)),
                width=2 if is_maj else 1,
            )
        self._halo_base = halo
        return halo

    def get_mini_glow(self) -> pygame.Surface:
        if self._mini_glow_base is not None:
            return self._mini_glow_base
        gw, gh = self.mini_w + 26, self.mini_h + 26
        glow_surf = pygame.Surface((gw, gh), pygame.SRCALPHA)
        pygame.draw.rect(glow_surf, (255, 214, 118, 96), (0, 0, gw, gh), border_radius=22)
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
            (255, 246, 206, 74),
            [(sx_line - 36, 0), (sx_line + 18, 0), (sx_line - 44, ch), (sx_line - 98, ch)],
        )
        pygame.draw.polygon(
            sheen_layer,
            (255, 255, 255, 34),
            [(sx_line + 24, 0), (sx_line + 36, 0), (sx_line - 26, ch), (sx_line - 38, ch)],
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
            pill_bg, pill_bd, pill_fg = (22, 62, 48, 244), (112, 232, 172), (210, 255, 232)
        elif is_targeting:
            pill_bg, pill_bd, pill_fg = (58, 36, 16, 248), (255, 214, 96), (255, 242, 186)
        elif is_hovered:
            pill_bg, pill_bd, pill_fg = (168, 44, 52, 250), (255, 234, 146), (255, 250, 224)
        else:
            pill_bg, pill_bd, pill_fg = (24, 19, 34, 242), PALETTE["accent_gold"], PALETTE["accent_gold"]

        pill_surf = pygame.Surface((pill_w, pill_h), pygame.SRCALPHA)
        pygame.draw.rect(pill_surf, pill_bg, (0, 0, pill_w, pill_h), border_radius=7)
        pygame.draw.rect(pill_surf, pill_bd, (0, 0, pill_w, pill_h), width=2, border_radius=7)
        draw_diamond_pip(pill_surf, 12, pill_h // 2, radius=4, fill=pill_fg, border=pill_bd, active=True)
        draw_diamond_pip(pill_surf, pill_w - 12, pill_h // 2, radius=4, fill=pill_fg, border=pill_bd, active=True)
        pr_s = RenderCache.text(action_prompt, size=11, color=pill_fg, bold=True, max_width=pill_w - 32)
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

        # Base Card Body + Vertical Celestial Gradient & Micro-Scanlines
        pygame.draw.rect(card, (11, 13, 21, 254), (0, 0, card_w, card_h), border_radius=24)
        interior = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
        for row in range(0, 176, 2):
            a = int(((1.0 - row / 176.0) ** 1.35) * 64)
            pygame.draw.rect(interior, (*suit_col, a), (8, 8 + row, card_w - 16, 2))
        for sy in range(12, card_h - 12, 8):
            pygame.draw.line(interior, (255, 255, 255, 6), (10, sy), (card_w - 10, sy), width=1)
        body_mask = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
        pygame.draw.rect(body_mask, (255, 255, 255, 255), (0, 0, card_w, card_h), border_radius=24)
        interior.blit(body_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        card.blit(interior, (0, 0))

        if is_confirmed:
            outer_border = (118, 236, 178) if not is_hovered else (255, 238, 156)
        else:
            outer_border = (255, 234, 146) if is_hovered else PALETTE["border_gold"]

        # Triple-Layer Ornate Border & Corner Filigree
        pygame.draw.rect(card, outer_border, (2, 2, card_w - 4, card_h - 4), width=4, border_radius=24)
        pygame.draw.rect(card, (*suit_col, 145), (9, 9, card_w - 18, card_h - 18), width=1, border_radius=20)
        pygame.draw.rect(card, (196, 158, 78, 225), (15, 15, card_w - 30, card_h - 30), width=2, border_radius=17)
        self._draw_filigree_corners(card, card_w, card_h, inset=21, arm=22, col=(255, 232, 152))

        # 4 Corner Celestial Pips (2 Top Stars + 2 Bottom Diamonds)
        draw_four_point_star(card, 38, 42, 12.0, 3.8, fill=suit_col, border=outer_border)
        draw_four_point_star(card, card_w - 38, 42, 12.0, 3.8, fill=suit_col, border=outer_border)
        draw_diamond_pip(card, 38, card_h - 42, radius=11, fill=suit_col, border=outer_border, active=True)
        draw_diamond_pip(card, card_w - 38, card_h - 42, radius=11, fill=suit_col, border=outer_border, active=True)

        # Roman Numeral Header dengan Flanking Filigree Wings
        roman_s = RenderCache.text(roman, size=28, color=PALETTE["accent_gold"], bold=True)
        rx = (card_w - roman_s.get_width()) // 2
        card.blit(roman_s, (rx, 24))
        wing_l = rx - 14
        wing_r = rx + roman_s.get_width() + 14
        pygame.draw.line(card, (212, 174, 88), (62, 42), (wing_l, 42), 2)
        pygame.draw.line(card, (212, 174, 88), (wing_r, 42), (card_w - 62, 42), 2)
        draw_diamond_pip(card, wing_l, 42, radius=4, fill=(255, 242, 192), border=outer_border, active=True)
        draw_diamond_pip(card, wing_r, 42, radius=4, fill=(255, 242, 192), border=outer_border, active=True)

        # Portrait Chamber dengan Astrolabe Backdrop & Vignette
        art_x, art_y, art_w, art_h = 28, 72, card_w - 56, card_h - 178
        art_rect = pygame.Rect(art_x, art_y, art_w, art_h)
        pygame.draw.rect(card, (16, 20, 32), art_rect, border_radius=14)
        self._draw_astrolabe_mandala(
            card, art_rect.centerx, art_rect.centery - 10,
            outer_r=min(art_w, art_h) * 0.42, primary_col=suit_col, accent_col=(255, 224, 142),
        )

        portrait_surf = AssetCache.get_fitted(portrait_key, art_w, art_h) if portrait_key else None
        if portrait_surf is not None:
            p_layer = pygame.Surface((art_w, art_h), pygame.SRCALPHA)
            p_layer.blit(portrait_surf, (0, 0))
            for fy_off in range(74):
                fa = int((fy_off / 74.0) * 195)
                pygame.draw.line(p_layer, (10, 12, 18, fa), (0, art_h - 74 + fy_off), (art_w, art_h - 74 + fy_off))
            art_mask = pygame.Surface((art_w, art_h), pygame.SRCALPHA)
            pygame.draw.rect(art_mask, (255, 255, 255, 255), (0, 0, art_w, art_h), border_radius=14)
            p_layer.blit(art_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            card.blit(p_layer, art_rect.topleft)
        else:
            cx_a, cy_a = art_rect.centerx, art_rect.centery
            draw_four_point_star(card, cx_a, cy_a, 66, 19, fill=suit_col, border=outer_border)

        pygame.draw.rect(card, outer_border, art_rect, width=3, border_radius=14)
        pygame.draw.rect(card, (*suit_col, 135), art_rect.inflate(-6, -6), width=1, border_radius=11)

        # Ornate Nameplate Banner
        banner_h = 70
        banner_y = card_h - banner_h - 22
        banner_rect = pygame.Rect(24, banner_y, card_w - 48, banner_h)
        pygame.draw.rect(card, (17, 21, 33, 250), banner_rect, border_radius=10)
        pygame.draw.rect(card, outer_border, banner_rect, width=2, border_radius=10)
        pygame.draw.rect(card, (*suit_col, 110), banner_rect.inflate(-6, -6), width=1, border_radius=7)

        arc_s = RenderCache.text(arcana_name, size=15, color=PALETTE["accent_gold"], bold=True, max_width=card_w - 92)
        ax = (card_w - arc_s.get_width()) // 2
        card.blit(arc_s, (ax, banner_y + 8))
        draw_diamond_pip(card, ax - 12, banner_y + 16, radius=4, fill=suit_col, border=outer_border, active=True)
        draw_diamond_pip(card, ax + arc_s.get_width() + 12, banner_y + 16, radius=4, fill=suit_col, border=outer_border, active=True)

        char_label = actor.name if actor is not None else "NO OPERATIVE"
        name_s = RenderCache.text(char_label, size=22, color=PALETTE["text_primary"], bold=True, max_width=card_w - 60)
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
        bg_col = (18, 22, 36, 254) if (is_selected or is_hovered or is_confirmed_card) else (12, 15, 24, 252)
        pygame.draw.rect(surf, bg_col, (0, 0, cw, ch), border_radius=16)

        # Top Elemental Gradient Wash + Micro-Scanlines
        interior = pygame.Surface((cw, ch), pygame.SRCALPHA)
        peak_a = 84 if is_confirmed_card else (74 if (is_selected or is_hovered) else 48)
        for row in range(0, 128, 2):
            a = int(((1.0 - row / 128.0) ** 1.3) * peak_a)
            pygame.draw.rect(interior, (*s_col, a), (6, 6 + row, cw - 12, 2))
        for sy in range(10, ch - 10, 7):
            pygame.draw.line(interior, (255, 255, 255, 6), (8, sy), (cw - 8, sy), width=1)
        card_mask = pygame.Surface((cw, ch), pygame.SRCALPHA)
        pygame.draw.rect(card_mask, (255, 255, 255, 255), (0, 0, cw, ch), border_radius=16)
        interior.blit(card_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        surf.blit(interior, (0, 0))

        if is_confirmed_card:
            border_col = (122, 242, 182)
        elif not is_affordable:
            border_col = (146, 68, 74)
        else:
            border_col = (255, 236, 148) if (is_selected or is_hovered) else PALETTE["border_gold"]

        # Triple-Layer Frame + Corner Filigree
        pygame.draw.rect(surf, border_col, (1, 1, cw - 2, ch - 2), width=3, border_radius=16)
        pygame.draw.rect(surf, (*s_col, 190), (8, 8, cw - 16, ch - 16), width=1, border_radius=12)
        self._draw_filigree_corners(surf, cw, ch, inset=13, arm=14, col=a_col)

        draw_diamond_pip(surf, 20, ch - 20, radius=6, fill=s_col, border=border_col, active=True)
        draw_diamond_pip(surf, cw - 20, ch - 20, radius=6, fill=s_col, border=border_col, active=True)

        # Energy Cost Crystal Badge (Top-Left)
        pip_fill = s_col if (is_affordable or is_confirmed_card) else (138, 36, 44)
        pip_border = (255, 242, 182) if (is_affordable or is_confirmed_card) else (235, 118, 124)
        draw_diamond_pip(surf, 32, 32, radius=19, fill=pip_fill, border=pip_border, active=True)
        draw_diamond_pip(surf, 32, 32, radius=14, fill=pip_fill, border=(255, 250, 224), active=True)
        cost_col = (255, 252, 236) if (is_affordable or is_confirmed_card) else (255, 148, 154)
        cost_s = RenderCache.text(str(item.cost), size=18, color=cost_col, bold=True)
        surf.blit(cost_s, (32 - cost_s.get_width() // 2, 32 - cost_s.get_height() // 2))

        # Category Header dengan Flanking Wing Pips
        cat_s = RenderCache.text(item.category.upper(), size=11, color=a_col, bold=True)
        cx_cat = (cw - cat_s.get_width()) // 2
        surf.blit(cat_s, (cx_cat, 24))
        pygame.draw.line(surf, (196, 158, 78, 185), (56, 31), (cx_cat - 7, 31), 1)
        pygame.draw.line(surf, (196, 158, 78, 185), (cx_cat + cat_s.get_width() + 7, 31), (cw - 54, 31), 1)

        key_s = RenderCache.text(f"[{slot_idx + 1}]", size=12, color=PALETTE["accent_gold"], bold=True)
        surf.blit(key_s, (cw - key_s.get_width() - 16, 23))

        # Celestial Astrolabe Mandala + 4-Point Elemental Star Emblem
        emblem_cy = 102
        self._draw_astrolabe_mandala(surf, cw * 0.5, float(emblem_cy), outer_r=45.0, primary_col=s_col, accent_col=a_col)
        draw_four_point_star(surf, cw // 2, emblem_cy, 27, 8.8, fill=s_col, border=(255, 246, 206))
        draw_four_point_star(surf, cw // 2, emblem_cy, 11, 3.6, fill=(255, 250, 226), border=s_col)

        # Ability Nameplate dengan Double Border & Side Pips
        name_box_y = 158
        name_rect = pygame.Rect(14, name_box_y, cw - 28, 38)
        pygame.draw.rect(surf, (20, 24, 38, 250), name_rect, border_radius=8)
        pygame.draw.rect(surf, border_col, name_rect, width=2, border_radius=8)
        pygame.draw.rect(surf, (*s_col, 110), name_rect.inflate(-4, -4), width=1, border_radius=6)
        name_s = RenderCache.text(item.name, size=15, color=PALETTE["text_primary"], bold=True, max_width=cw - 40)
        surf.blit(name_s, ((cw - name_s.get_width()) // 2, name_box_y + (38 - name_s.get_height()) // 2))

        # Stat Line & PEN
        stat_label = f"{item.stat_line}  //  PEN {item.penetration}" if item.penetration > 0 else item.stat_line
        stat_s = RenderCache.text(stat_label, size=13, color=PALETTE["accent_gold"], bold=True, max_width=cw - 26)
        surf.blit(stat_s, ((cw - stat_s.get_width()) // 2, 206))

        # Description Plate
        desc_rect = pygame.Rect(14, 232, cw - 28, 62)
        pygame.draw.rect(surf, (15, 18, 30, 232), desc_rect, border_radius=7)
        pygame.draw.rect(surf, (148, 124, 72, 150), desc_rect, width=1, border_radius=7)
        lines = wrap_card_lines(item.description, size=12, max_width=cw - 42, max_lines=2)
        line_h = 18
        start_ly = desc_rect.centery - (len(lines) * line_h) // 2
        for li, line_txt in enumerate(lines):
            ls = RenderCache.text(line_txt, size=12, color=PALETTE["text_secondary"], bold=False, max_width=cw - 40)
            surf.blit(ls, ((cw - ls.get_width()) // 2, start_ly + li * line_h))

        # Target Footer
        tgt_s = RenderCache.text(f"TARGET // {item.target_label}", size=10, color=a_col, bold=True)
        surf.blit(tgt_s, ((cw - tgt_s.get_width()) // 2, ch - 27))

        if is_confirmed_card:
            stamp_s = RenderCache.text("CONFIRMED", size=12, color=(212, 255, 232), bold=True)
            badge_rect = pygame.Rect((cw - stamp_s.get_width() - 24) // 2, 122, stamp_s.get_width() + 24, 24)
            pygame.draw.rect(surf, (18, 64, 48, 248), badge_rect, border_radius=6)
            pygame.draw.rect(surf, (118, 242, 182), badge_rect, width=2, border_radius=6)
            surf.blit(stamp_s, (badge_rect.x + 12, badge_rect.y + 4))
        elif not is_affordable:
            dim = pygame.Surface((cw, ch), pygame.SRCALPHA)
            pygame.draw.rect(dim, (10, 12, 18, 144), (0, 0, cw, ch), border_radius=16)
            surf.blit(dim, (0, 0))
            lock_s = RenderCache.text(lock_reason or "LOCKED", size=11, color=(255, 138, 144), bold=True)
            badge_rect = pygame.Rect((cw - lock_s.get_width() - 18) // 2, 122, lock_s.get_width() + 18, 22)
            pygame.draw.rect(surf, (46, 16, 22, 244), badge_rect, border_radius=5)
            pygame.draw.rect(surf, (226, 78, 86), badge_rect, width=1, border_radius=5)
            surf.blit(lock_s, (badge_rect.x + 9, badge_rect.y + 4))

        return self._mini_cache.store(c_key, surf), c_key