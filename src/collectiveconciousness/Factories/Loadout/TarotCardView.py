from collections import OrderedDict
import math
import pygame
from typing import Optional, Dict, Tuple, Any

from ..UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    TweenEngine,
    resolve_portrait_path,
    draw_diamond_pip,
    draw_corner_brackets,
)
from .LoadoutData import FIXED_SQUAD_KEYS

_TAROT_ROMAN_NUMERALS: Tuple[str, ...] = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII")
_MAX_FRONT_CACHE = 16
_MAX_BACK_CACHE = 6


class TarotCardView:
    def __init__(self, initial_unit_key: str):
        self.flip_from_unit_key: str = initial_unit_key
        self.tarot_flip_t: float = 1.0
        self.tarot_card_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.tarot_front_cache: OrderedDict[Tuple[str, str, int, int], pygame.Surface] = OrderedDict()
        self.tarot_back_cache: OrderedDict[Tuple[int, int], pygame.Surface] = OrderedDict()
        self._sheen_buf: Optional[pygame.Surface] = None
        self._sheen_buf_size: Tuple[int, int] = (0, 0)

    def clear_front_cache(self):
        self.tarot_front_cache.clear()

    def trigger_flip(self, tweens: Optional[TweenEngine], current_unit_key: str, from_key: Optional[str] = None):
        if from_key is not None:
            self.flip_from_unit_key = from_key
        elif self.tarot_flip_t >= 0.5:
            self.flip_from_unit_key = current_unit_key
        if tweens is None:
            self.tarot_flip_t = 1.0
            return
        self.tarot_flip_t = 0.0
        tweens.tween_value(
            "inv_tarot_flip",
            0.0,
            1.0,
            lambda v: setattr(self, "tarot_flip_t", v),
            duration=0.46,
            ease="easeInOutCubic",
        )

    def get_back_surface(self, w: int, h: int) -> pygame.Surface:
        w, h = max(60, int(w)), max(90, int(h))
        key = (w, h)
        cached = self.tarot_back_cache.get(key)
        if cached is not None:
            self.tarot_back_cache.move_to_end(key)
            return cached

        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        radius = 8
        pygame.draw.rect(surf, (11, 14, 20, 250), (0, 0, w, h), border_radius=radius)
        pygame.draw.rect(surf, PALETTE["border_gold"], (0, 0, w, h), width=2, border_radius=radius)
        inset = 6
        inner_rect = pygame.Rect(inset, inset, w - inset * 2, h - inset * 2)
        pygame.draw.rect(surf, PALETTE["border_bright"], inner_rect, width=1, border_radius=max(4, radius - 2))
        inner2 = pygame.Rect(inset + 5, inset + 5, max(10, w - (inset + 5) * 2), max(10, h - (inset + 5) * 2))
        pygame.draw.rect(surf, (18, 23, 31, 235), inner2, border_radius=4)
        pygame.draw.rect(surf, (212, 175, 55, 110), inner2, width=1, border_radius=4)

        grid_surf = pygame.Surface(inner2.size, pygame.SRCALPHA)
        step = max(20, min(w, h) // 7)
        line_col = (212, 175, 55, 28)
        gw, gh = inner2.size
        for offset in range(-gh, gw + gh, step):
            pygame.draw.line(grid_surf, line_col, (offset, 0), (offset + gh, gh), 1)
            pygame.draw.line(grid_surf, line_col, (offset, gh), (offset + gh, 0), 1)
        surf.blit(grid_surf, inner2.topleft)

        cx, cy = w // 2, h // 2
        pygame.draw.line(surf, (212, 175, 55, 85), (cx, inner2.top + 8), (cx, inner2.bottom - 8), 1)
        pygame.draw.line(surf, (212, 175, 55, 85), (inner2.left + 8, cy), (inner2.right - 8, cy), 1)
        ring_r1 = max(24, min(w, h) // 4)
        ring_r2 = max(16, int(ring_r1 * 0.72))
        pygame.draw.circle(surf, (14, 18, 25, 240), (cx, cy), ring_r1)
        pygame.draw.circle(surf, PALETTE["border_gold"], (cx, cy), ring_r1, 2)
        pygame.draw.circle(surf, PALETTE["border_bright"], (cx, cy), ring_r2, 1)

        d_outer = max(14, int(ring_r2 * 0.85))
        diag = int(d_outer * 0.70)
        sq_pts = [(cx - diag, cy - diag), (cx + diag, cy - diag), (cx + diag, cy + diag), (cx - diag, cy + diag)]
        pygame.draw.polygon(surf, (212, 175, 55, 130), sq_pts, 1)
        draw_diamond_pip(surf, cx, cy, radius=d_outer, fill=PALETTE["card_active"], border=PALETTE["accent_gold"], active=True)
        draw_diamond_pip(surf, cx, inner2.top + 18, radius=5, fill=PALETTE["ink_black"], border=PALETTE["accent_gold"], active=True)
        draw_diamond_pip(surf, cx, inner2.bottom - 18, radius=5, fill=PALETTE["ink_black"], border=PALETTE["accent_gold"], active=True)
        draw_corner_brackets(surf, inner2.inflate(-6, -6), PALETTE["accent_gold"], length=10, thickness=2)

        arc_lbl = RenderCache.text("ARCANA", size=9, color=PALETTE["accent_gold"], bold=True)
        surf.blit(arc_lbl, (cx - arc_lbl.get_width() // 2, inner2.top + 28))
        sub_lbl = RenderCache.text("COLLECTIVE", size=8, color=PALETTE["text_secondary"], bold=True)
        surf.blit(sub_lbl, (cx - sub_lbl.get_width() // 2, inner2.bottom - 38))

        self.tarot_back_cache[key] = surf
        while len(self.tarot_back_cache) > _MAX_BACK_CACHE:
            self.tarot_back_cache.popitem(last=False)
        return surf

    def get_front_surface(
        self,
        unit_key: str,
        units_map: Dict[str, Dict[str, Any]],
        w: int,
        h: int,
    ) -> pygame.Surface:
        w, h = max(60, int(w)), max(90, int(h))
        u_data = units_map.get(unit_key) or {"Name": unit_key, "key_name": unit_key}
        portrait_path = resolve_portrait_path(u_data) or ""
        cache_key = (unit_key, portrait_path, w, h)
        cached = self.tarot_front_cache.get(cache_key)
        if cached is not None:
            self.tarot_front_cache.move_to_end(cache_key)
            return cached

        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        radius = 8
        pygame.draw.rect(surf, (12, 16, 22, 248), (0, 0, w, h), border_radius=radius)
        pygame.draw.rect(surf, PALETTE["border_gold"], (0, 0, w, h), width=2, border_radius=radius)
        pygame.draw.rect(surf, PALETTE["border_bright"], (5, 5, w - 10, h - 10), width=1, border_radius=max(4, radius - 2))

        try:
            squad_idx = FIXED_SQUAD_KEYS.index(unit_key)
        except ValueError:
            squad_idx = 0
        roman = _TAROT_ROMAN_NUMERALS[squad_idx % len(_TAROT_ROMAN_NUMERALS)]
        sub_dom = str(u_data.get("sub_domain") or "ARCANA").upper()
        header_txt = f"{roman}  •  {sub_dom}"
        top_bar_h = 26
        hdr_rect = pygame.Rect(8, 7, w - 16, top_bar_h)
        pygame.draw.rect(surf, (18, 23, 31, 240), hdr_rect, border_radius=4)
        pygame.draw.line(surf, (212, 175, 55, 130), (hdr_rect.left + 4, hdr_rect.bottom), (hdr_rect.right - 4, hdr_rect.bottom), 1)
        hdr_surf = RenderCache.text(header_txt, size=10, color=PALETTE["accent_gold"], bold=True, max_width=max(24, w - 38))
        surf.blit(hdr_surf, (w // 2 - hdr_surf.get_width() // 2, hdr_rect.centery - hdr_surf.get_height() // 2))
        draw_diamond_pip(surf, hdr_rect.left + 10, hdr_rect.centery, radius=4, fill=PALETTE["ink_black"], border=PALETTE["accent_gold"], active=True)
        draw_diamond_pip(surf, hdr_rect.right - 10, hdr_rect.centery, radius=4, fill=PALETTE["ink_black"], border=PALETTE["accent_gold"], active=True)

        bot_bar_h = 42
        bot_rect = pygame.Rect(8, h - bot_bar_h - 7, w - 16, bot_bar_h)
        art_x = 9
        art_y = hdr_rect.bottom + 4
        art_w = max(20, w - 18)
        art_h = max(30, bot_rect.top - art_y - 4)
        art_rect = pygame.Rect(art_x, art_y, art_w, art_h)
        pygame.draw.rect(surf, (16, 21, 28, 255), art_rect, border_radius=4)
        p_surf = AssetCache.get_aspect_fill(portrait_path, art_w, art_h, border_radius=4, anchor_y=0.22)
        if p_surf is not None:
            surf.blit(p_surf, art_rect.topleft)

        fade_h = min(44, art_h // 3)
        if fade_h > 4:
            fade_surf = pygame.Surface((art_w, fade_h), pygame.SRCALPHA)
            for fy in range(fade_h):
                alpha = int(175 * ((fy / float(fade_h)) ** 1.5))
                pygame.draw.line(fade_surf, (10, 13, 18, alpha), (0, fy), (art_w, fy))
            surf.blit(fade_surf, (art_x, art_rect.bottom - fade_h))

        pygame.draw.rect(surf, (212, 175, 55, 175), art_rect, width=1, border_radius=4)
        draw_corner_brackets(surf, art_rect.inflate(-4, -4), PALETTE["accent_gold"], length=9, thickness=2)
        pygame.draw.rect(surf, (13, 17, 24, 246), bot_rect, border_radius=4)
        pygame.draw.rect(surf, PALETTE["border_gold"], bot_rect, width=1, border_radius=4)

        raw_uid = u_data.get("UnitID")
        uid_val = raw_uid if (raw_uid is not None and raw_uid != "") else (squad_idx + 1000)
        u_name = str(u_data.get("Name") or unit_key).upper()
        u_nick = str(u_data.get("Nickname") or f"OPERATIVE #{uid_val}").upper()
        if u_nick == u_name:
            u_nick = f"UNIT // #{uid_val}"

        name_s = RenderCache.text(u_name, size=13, color=PALETTE["text_primary"], bold=True, max_width=max(24, bot_rect.width - 28))
        surf.blit(name_s, (bot_rect.centerx - name_s.get_width() // 2, bot_rect.y + 5))
        nick_s = RenderCache.text(u_nick, size=9, color=PALETTE["accent_gold"], bold=True, max_width=max(24, bot_rect.width - 36))
        nick_y = bot_rect.y + 23
        surf.blit(nick_s, (bot_rect.centerx - nick_s.get_width() // 2, nick_y))

        pip_cy = nick_y + nick_s.get_height() // 2
        left_pip_x = bot_rect.centerx - nick_s.get_width() // 2 - 9
        right_pip_x = bot_rect.centerx + nick_s.get_width() // 2 + 9
        if left_pip_x > bot_rect.left + 8:
            draw_diamond_pip(surf, left_pip_x, pip_cy, radius=3, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])
            draw_diamond_pip(surf, right_pip_x, pip_cy, radius=3, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])

        self.tarot_front_cache[cache_key] = surf
        while len(self.tarot_front_cache) > _MAX_FRONT_CACHE:
            self.tarot_front_cache.popitem(last=False)
        return surf

    def draw(
        self,
        surf: pygame.Surface,
        stage_rect: pygame.Rect,
        selected_unit_key: str,
        units_map: Dict[str, Dict[str, Any]],
        mouse: Tuple[int, int],
    ):
        avail_w = max(120, stage_rect.width)
        avail_h = max(170, stage_rect.height)
        card_h = avail_h
        card_w = int(round(card_h * 0.63))
        if card_w > avail_w:
            card_w = avail_w
            card_h = min(avail_h, int(round(card_w / 0.58)))

        base_cx = stage_rect.centerx
        base_cy = stage_rect.centery
        self.tarot_card_rect = pygame.Rect(base_cx - card_w // 2, base_cy - card_h // 2, card_w, card_h)
        t = max(0.0, min(1.0, float(self.tarot_flip_t)))
        is_flipping = t < 0.999

        if not is_flipping:
            active_face = self.get_front_surface(selected_unit_key, units_map, card_w, card_h)
            scale_x = 1.0
            lift_y = 0
            sheen_progress = -1.0
        else:
            lift_y = -int(round(14.0 * math.sin(t * math.pi)))
            sheen_progress = -1.0
            if t < 0.25:
                u = t / 0.25
                scale_x = math.cos(u * (math.pi * 0.5))
                active_face = self.get_front_surface(self.flip_from_unit_key, units_map, card_w, card_h)
            elif t < 0.50:
                u = (t - 0.25) / 0.25
                scale_x = math.sin(u * (math.pi * 0.5))
                active_face = self.get_back_surface(card_w, card_h)
            elif t < 0.75:
                u = (t - 0.50) / 0.25
                scale_x = math.cos(u * (math.pi * 0.5))
                active_face = self.get_back_surface(card_w, card_h)
            else:
                u = (t - 0.75) / 0.25
                scale_x = math.sin(u * (math.pi * 0.5))
                active_face = self.get_front_surface(selected_unit_key, units_map, card_w, card_h)
                sheen_progress = u

        cur_w = max(3, int(round(card_w * max(0.015, scale_x))))
        persp_h = card_h + (int(round(6.0 * (1.0 - scale_x))) if is_flipping else 0)
        draw_x = base_cx - cur_w // 2
        draw_y = base_cy - persp_h // 2 + lift_y

        shadow_offset_y = 6 - lift_y // 2
        shadow_w = cur_w + 10
        shadow_h = persp_h + 6
        base_shadow = RenderCache.box(card_w + 10, card_h + 6, (4, 6, 10, 155), radius=10)
        shadow_surf = (
            base_shadow
            if (shadow_w == card_w + 10 and shadow_h == card_h + 6)
            else pygame.transform.scale(base_shadow, (shadow_w, shadow_h))
        )
        surf.blit(shadow_surf, (base_cx - shadow_w // 2 + 3, draw_y + shadow_offset_y))

        if is_flipping and scale_x < 0.92:
            edge_w = min(cur_w + 4, cur_w + int(round(4.0 * (1.0 - scale_x))) + 2)
            edge_rect = pygame.Rect(base_cx - edge_w // 2, draw_y, edge_w, persp_h)
            pygame.draw.rect(surf, PALETTE["accent_gold"], edge_rect, border_radius=6)

        if cur_w == card_w and persp_h == card_h:
            card_to_blit = active_face
        else:
            card_to_blit = pygame.transform.scale(active_face, (cur_w, persp_h))
        surf.blit(card_to_blit, (draw_x, draw_y))

        if 0.0 <= sheen_progress < 1.0 and cur_w > 12:
            sheen_alpha = int(85 * math.sin(sheen_progress * math.pi))
            if sheen_alpha > 4:
                sheen_w = max(8, cur_w // 4)
                sheen_h = max(4, persp_h - 8)
                sheen_x = draw_x + int((cur_w - sheen_w) * sheen_progress)
                if self._sheen_buf is None or self._sheen_buf_size != (sheen_w, sheen_h):
                    self._sheen_buf = pygame.Surface((sheen_w, sheen_h), pygame.SRCALPHA)
                    self._sheen_buf_size = (sheen_w, sheen_h)
                self._sheen_buf.fill((248, 224, 140, sheen_alpha))
                surf.blit(self._sheen_buf, (sheen_x, draw_y + 4))

        if not is_flipping and self.tarot_card_rect.collidepoint(mouse):
            pygame.draw.rect(surf, (238, 200, 88, 95), self.tarot_card_rect.inflate(4, 4), width=1, border_radius=10)

    def handle_click(self, pos: Tuple[int, int]) -> bool:
        return self.tarot_card_rect.collidepoint(pos) and self.tarot_flip_t >= 0.999