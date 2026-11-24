import math
import pygame
from typing import Optional, Dict, List, Tuple, Any
from .UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    TweenEngine,
    SmoothScrollView,
    draw_button,
    resolve_portrait_path,
    draw_diamond_pip,
    draw_corner_brackets,
    draw_stat_pillar,
    extract_all_unit_stats,
    extract_unit_traits,
    extract_unit_arsenal,
    extract_unit_description,
)
from ..Database.Database import (
    MAX_EQUIPPED_WEAPONS,
    EQUIPPABLE_UNIT_KEYS,
    UnitConstruct,
    WeaponConstruct,
    read_db,
    get_active_save_slot,
    get_all_equipped_weapons,
    get_unit_weapon_loadout,
    equip_weapon,
    unequip_weapon,
    subscribe_data_change,
)

FIXED_SQUAD_KEYS: List[str] = list(EQUIPPABLE_UNIT_KEYS)
MAX_EQUIPPED_WEAPONS_PER_UNIT: int = MAX_EQUIPPED_WEAPONS

_TAROT_ROMAN_NUMERALS: Tuple[str, ...] = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII")


class LoadoutFactory:
    def __init__(self, tweens: TweenEngine, sfx_mgr=None):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self.sub_mode: str = "LOADOUT"
        self.selected_unit_key: str = FIXED_SQUAD_KEYS[0]

        # Inisialisasi state & cache Tarot sebelum _reload_units_map() dipanggil
        self._flip_from_unit_key: str = self.selected_unit_key
        self._tarot_flip_t: float = 1.0
        self._tarot_card_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._tarot_front_cache: Dict[Tuple[str, str, int, int], pygame.Surface] = {}
        self._tarot_back_cache: Dict[Tuple[int, int], pygame.Surface] = {}

        self._units_map: Dict[str, Dict[str, Any]] = {}
        self._reload_units_map()

        self._all_weapons: List[Dict[str, Any]] = self._load_available_weapons()
        self._cached_equipped: Optional[Dict[str, List[int]]] = None
        self._status_toast: str = ""
        self._status_color: Tuple[int, int, int] = PALETTE["accent_gold"]

        self._scroll = SmoothScrollView()
        self._kit_scroll = SmoothScrollView()
        self._mode_tab_rects: List[Tuple[str, pygame.Rect]] = []
        self._op_tab_rects: List[Tuple[str, pygame.Rect]] = []
        self._equipped_slot_rects: List[Tuple[int, pygame.Rect]] = []
        self._weapon_btn_rects: List[Tuple[int, bool, pygame.Rect]] = []

        subscribe_data_change(self._on_save_slot_event, observer_id="loadout_factory_sync")

    def _reload_units_map(self):
        for u_key in FIXED_SQUAD_KEYS:
            u_info = UnitConstruct(u_key)
            self._units_map[u_key] = u_info if isinstance(u_info, dict) else {"Name": u_key, "key_name": u_key}
        self._tarot_front_cache.clear()

    def _on_save_slot_event(self, payload: Dict[str, Any]):
        if payload.get("event") in ("active_slot_changed", "save_slot_created", "save_slot_deleted", "save_data_updated"):
            self.invalidate_cache()

    def invalidate_cache(self):
        self._cached_equipped = None
        self._reload_units_map()

    def set_sub_mode(self, mode: str):
        if mode in ("LOADOUT", "KIT", "SHOP"):
            self.sub_mode = mode
            self._scroll.scroll_y = 0.0
            self._kit_scroll.scroll_y = 0.0

    def trigger_tarot_flip(self, from_key: Optional[str] = None):
        """Memicu animasi 3D Tarot Card Flip (Front -> Tarot Back -> New Front)."""
        if from_key is not None:
            self._flip_from_unit_key = from_key
        elif self._tarot_flip_t >= 0.5:
            self._flip_from_unit_key = self.selected_unit_key

        self._tarot_flip_t = 0.0
        self.tweens.tween_value(
            "inv_tarot_flip",
            0.0,
            1.0,
            lambda v: setattr(self, "_tarot_flip_t", v),
            duration=0.46,
            ease="easeInOutCubic",
        )

    def select_operative(self, unit_key: str):
        if unit_key in FIXED_SQUAD_KEYS and self.selected_unit_key != unit_key:
            prev_key = self._flip_from_unit_key if self._tarot_flip_t < 0.5 else self.selected_unit_key
            self.selected_unit_key = unit_key
            self._scroll.scroll_y = 0.0
            self._kit_scroll.scroll_y = 0.0
            self._status_toast = ""
            self.trigger_tarot_flip(from_key=prev_key)

    def _load_available_weapons(self) -> List[Dict[str, Any]]:
        raw = read_db("weapons")
        items = raw if isinstance(raw, list) else []
        out: List[Dict[str, Any]] = []
        for row in items:
            if not isinstance(row, dict):
                continue
            ident = row.get("AbilityID") if row.get("AbilityID") is not None else row.get("name")
            w_full = WeaponConstruct(ident) if ident is not None else None
            out.append(w_full if isinstance(w_full, dict) else row)
        out.sort(key=lambda w: int(w.get("AbilityID") or 9999))
        return out

    def _get_equipped_map(self) -> Dict[str, List[int]]:
        if self._cached_equipped is None:
            self._cached_equipped = get_all_equipped_weapons()
        return self._cached_equipped

    def _build_headline_and_matrix_stats(
        self,
        all_stats: List[Dict[str, Any]],
        u_data: Dict[str, Any],
        slot_objs: List[Optional[Dict[str, Any]]],
    ) -> Tuple[List[Tuple[str, str, str, Tuple[int, int, int]]], List[Dict[str, Any]]]:
        by_key = {s["key"].lower(): s for s in all_stats}

        hp_st = by_key.get("health") or by_key.get("hp") or by_key.get("maxhealth")
        arm_st = by_key.get("armor") or by_key.get("armour")
        ap_st = by_key.get("point") or by_key.get("ap") or by_key.get("actionpoints")

        base_pwr = 0
        eq_ids = {w.get("AbilityID") for w in slot_objs if isinstance(w, dict)}
        for ab in u_data.get("Abilities", []):
            if isinstance(ab, dict) and ab.get("AbilityID") not in eq_ids:
                base_pwr += int(ab.get("Damage", 0) or 0) * max(1, int(ab.get("Iteration", 1) or 1))
        eq_pwr = 0
        for w in slot_objs:
            if isinstance(w, dict):
                eq_pwr += int(w.get("Damage", 0) or 0) * max(1, int(w.get("Iteration", 1) or 1))

        def _pillar_vals(st: Optional[Dict[str, Any]], fallback: str) -> Tuple[str, str]:
            if not st:
                return fallback, ""
            if abs(st["delta"]) > 1e-6:
                return st["base_str"], st["total_str"]
            return st["total_str"], ""

        hp_b, hp_t = _pillar_vals(hp_st, "100")
        ap_b, ap_t = _pillar_vals(ap_st, "4")
        arm_b, arm_t = _pillar_vals(arm_st, "0")

        pillars: List[Tuple[str, str, str, Tuple[int, int, int]]] = [
            ("HEALTH", hp_b, hp_t, PALETTE["accent_green"]),
            ("FIREPOWER", f"{base_pwr}", f"{base_pwr + eq_pwr}" if eq_pwr > 0 else "", PALETTE["accent_gold"]),
            ("AP POOL", ap_b, ap_t, PALETTE["accent_gold"]),
            ("ARMOR", arm_b, arm_t, PALETTE["text_primary"]),
        ]

        headline_keys = {"health", "hp", "maxhealth", "armor", "armour", "point", "ap", "actionpoints"}
        extra_stats = [s for s in all_stats if s["key"].lower() not in headline_keys]
        return pillars, extra_stats

    # ==========================================================================
    # TAROT CARD BUILDERS & 3D FLIP RENDERER
    # ==========================================================================
    def _get_tarot_back_surface(self, w: int, h: int) -> pygame.Surface:
        """Membangun sisi belakang (Reverse) kartu Tarot dengan geometri emas & astrolabe."""
        w, h = max(60, int(w)), max(90, int(h))
        key = (w, h)
        cached = self._tarot_back_cache.get(key)
        if cached is not None:
            return cached

        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        radius = 8

        # Base obsidian & bingkai luar emas
        pygame.draw.rect(surf, (11, 14, 20, 250), (0, 0, w, h), border_radius=radius)
        pygame.draw.rect(surf, PALETTE["border_gold"], (0, 0, w, h), width=2, border_radius=radius)

        # Bingkai filigree bagian dalam
        inset = 6
        inner_rect = pygame.Rect(inset, inset, w - inset * 2, h - inset * 2)
        pygame.draw.rect(surf, PALETTE["border_bright"], inner_rect, width=1, border_radius=max(4, radius - 2))

        inner2 = pygame.Rect(inset + 5, inset + 5, max(10, w - (inset + 5) * 2), max(10, h - (inset + 5) * 2))
        pygame.draw.rect(surf, (18, 23, 31, 235), inner2, border_radius=4)
        pygame.draw.rect(surf, (212, 175, 55, 110), inner2, width=1, border_radius=4)

        # Pola kisi berlian (diamond lattice) di dalam kartu belakang
        grid_surf = pygame.Surface(inner2.size, pygame.SRCALPHA)
        step = max(20, min(w, h) // 7)
        line_col = (212, 175, 55, 28)
        gw, gh = inner2.size
        for offset in range(-gh, gw + gh, step):
            pygame.draw.line(grid_surf, line_col, (offset, 0), (offset + gh, gh), 1)
            pygame.draw.line(grid_surf, line_col, (offset, gh), (offset + gh, 0), 1)
        surf.blit(grid_surf, inner2.topleft)

        # Garis sumbu vertikal & horizontal emas
        cx, cy = w // 2, h // 2
        pygame.draw.line(surf, (212, 175, 55, 85), (cx, inner2.top + 8), (cx, inner2.bottom - 8), 1)
        pygame.draw.line(surf, (212, 175, 55, 85), (inner2.left + 8, cy), (inner2.right - 8, cy), 1)

        # Astrolabe & Segel Berlian di tengah kartu
        ring_r1 = max(24, min(w, h) // 4)
        ring_r2 = max(16, int(ring_r1 * 0.72))
        pygame.draw.circle(surf, (14, 18, 25, 240), (cx, cy), ring_r1)
        pygame.draw.circle(surf, PALETTE["border_gold"], (cx, cy), ring_r1, 2)
        pygame.draw.circle(surf, PALETTE["border_bright"], (cx, cy), ring_r2, 1)

        # Bintang 8-sudut / Berlian ganda di pusat astrolabe
        d_outer = max(14, int(ring_r2 * 0.85))
        diag = int(d_outer * 0.70)
        sq_pts = [(cx - diag, cy - diag), (cx + diag, cy - diag), (cx + diag, cy + diag), (cx - diag, cy + diag)]
        pygame.draw.polygon(surf, (212, 175, 55, 130), sq_pts, 1)
        draw_diamond_pip(surf, cx, cy, radius=d_outer, fill=PALETTE["card_active"], border=PALETTE["accent_gold"], active=True)

        # Pip berlian atas, bawah, dan sudut
        draw_diamond_pip(surf, cx, inner2.top + 18, radius=5, fill=PALETTE["ink_black"], border=PALETTE["accent_gold"], active=True)
        draw_diamond_pip(surf, cx, inner2.bottom - 18, radius=5, fill=PALETTE["ink_black"], border=PALETTE["accent_gold"], active=True)
        draw_corner_brackets(surf, inner2.inflate(-6, -6), PALETTE["accent_gold"], length=10, thickness=2)

        arc_lbl = RenderCache.text("ARCANA", size=9, color=PALETTE["accent_gold"], bold=True)
        surf.blit(arc_lbl, (cx - arc_lbl.get_width() // 2, inner2.top + 28))
        sub_lbl = RenderCache.text("COLLECTIVE", size=8, color=PALETTE["text_secondary"], bold=True)
        surf.blit(sub_lbl, (cx - sub_lbl.get_width() // 2, inner2.bottom - 38))

        self._tarot_back_cache[key] = surf
        return surf

    def _get_tarot_front_surface(self, unit_key: str, w: int, h: int) -> pygame.Surface:
        """Membangun sisi depan (Obverse) kartu Tarot dengan ilustrasi Aspect Fill penuh."""
        w, h = max(60, int(w)), max(90, int(h))
        u_data = self._units_map.get(unit_key) or {"Name": unit_key, "key_name": unit_key}
        portrait_path = resolve_portrait_path(u_data) or ""
        cache_key = (unit_key, portrait_path, w, h)
        cached = self._tarot_front_cache.get(cache_key)
        if cached is not None:
            return cached

        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        radius = 8

        # 1. Badan kartu obsidian & bingkai emas ganda
        pygame.draw.rect(surf, (12, 16, 22, 248), (0, 0, w, h), border_radius=radius)
        pygame.draw.rect(surf, PALETTE["border_gold"], (0, 0, w, h), width=2, border_radius=radius)
        pygame.draw.rect(surf, PALETTE["border_bright"], (5, 5, w - 10, h - 10), width=1, border_radius=max(4, radius - 2))

        # 2. Tajuk Angka Romawi Arcana di bagian atas kartu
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

        hdr_surf = RenderCache.text(header_txt, size=10, color=PALETTE["accent_gold"], bold=True, max_width=w - 38)
        surf.blit(hdr_surf, (w // 2 - hdr_surf.get_width() // 2, hdr_rect.centery - hdr_surf.get_height() // 2))
        draw_diamond_pip(surf, hdr_rect.left + 10, hdr_rect.centery, radius=4, fill=PALETTE["ink_black"], border=PALETTE["accent_gold"], active=True)
        draw_diamond_pip(surf, hdr_rect.right - 10, hdr_rect.centery, radius=4, fill=PALETTE["ink_black"], border=PALETTE["accent_gold"], active=True)

        # 3. Plakat Nama Bawah (Tarot Cartouche)
        bot_bar_h = 42
        bot_rect = pygame.Rect(8, h - bot_bar_h - 7, w - 16, bot_bar_h)

        # 4. Jendela Ilustrasi Karakter Utama (100% Aspect Fill)
        art_x = 9
        art_y = hdr_rect.bottom + 4
        art_w = max(20, w - 18)
        art_h = max(30, bot_rect.top - art_y - 4)
        art_rect = pygame.Rect(art_x, art_y, art_w, art_h)

        pygame.draw.rect(surf, (16, 21, 28, 255), art_rect, border_radius=4)
        p_surf = AssetCache.get_aspect_fill(portrait_path, art_w, art_h, border_radius=4, anchor_y=0.22)
        if p_surf is not None:
            surf.blit(p_surf, art_rect.topleft)

        # Gradasi gelap halus di bagian bawah ilustrasi agar menyatu dengan plakat nama
        fade_h = min(44, art_h // 3)
        if fade_h > 4:
            fade_surf = pygame.Surface((art_w, fade_h), pygame.SRCALPHA)
            for fy in range(fade_h):
                alpha = int(175 * ((fy / float(fade_h)) ** 1.5))
                pygame.draw.line(fade_surf, (10, 13, 18, alpha), (0, fy), (art_w, fy))
            surf.blit(fade_surf, (art_x, art_rect.bottom - fade_h))

        # Bingkai emas & siku ornamen di sekeliling ilustrasi
        pygame.draw.rect(surf, (212, 175, 55, 175), art_rect, width=1, border_radius=4)
        draw_corner_brackets(surf, art_rect.inflate(-4, -4), PALETTE["accent_gold"], length=9, thickness=2)

        # 5. Isi Plakat Nama Tarot Bawah
        pygame.draw.rect(surf, (13, 17, 24, 246), bot_rect, border_radius=4)
        pygame.draw.rect(surf, PALETTE["border_gold"], bot_rect, width=1, border_radius=4)

        u_name = str(u_data.get("Name") or unit_key).upper()
        u_nick = str(u_data.get("Nickname") or f"OPERATIVE #{u_data.get('UnitID', squad_idx + 1000)}").upper()
        if u_nick == u_name:
            u_nick = f"UNIT // #{u_data.get('UnitID', squad_idx + 1000)}"

        name_s = RenderCache.text(u_name, size=13, color=PALETTE["text_primary"], bold=True, max_width=bot_rect.width - 28)
        surf.blit(name_s, (bot_rect.centerx - name_s.get_width() // 2, bot_rect.y + 5))

        nick_s = RenderCache.text(u_nick, size=9, color=PALETTE["accent_gold"], bold=True, max_width=bot_rect.width - 36)
        nick_y = bot_rect.y + 23
        surf.blit(nick_s, (bot_rect.centerx - nick_s.get_width() // 2, nick_y))

        pip_cy = nick_y + nick_s.get_height() // 2
        left_pip_x = bot_rect.centerx - nick_s.get_width() // 2 - 9
        right_pip_x = bot_rect.centerx + nick_s.get_width() // 2 + 9
        if left_pip_x > bot_rect.left + 8:
            draw_diamond_pip(surf, left_pip_x, pip_cy, radius=3, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])
            draw_diamond_pip(surf, right_pip_x, pip_cy, radius=3, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])

        self._tarot_front_cache[cache_key] = surf
        return surf

    def _draw_tarot_showcase(self, surf: pygame.Surface, stage_rect: pygame.Rect, mouse: Tuple[int, int]):
        """Merender kartu Tarot di tengah layar lengkap dengan animasi 3D horizontal flip."""
        avail_w = max(120, stage_rect.width)
        avail_h = max(170, stage_rect.height)

        # Proporsi klasik kartu Tarot (~ 1 : 1.58)
        card_h = avail_h
        card_w = int(round(card_h * 0.63))
        if card_w > avail_w:
            card_w = avail_w
            card_h = min(avail_h, int(round(card_w / 0.58)))

        base_cx = stage_rect.centerx
        base_cy = stage_rect.centery
        self._tarot_card_rect = pygame.Rect(base_cx - card_w // 2, base_cy - card_h // 2, card_w, card_h)

        t = max(0.0, min(1.0, float(self._tarot_flip_t)))
        is_flipping = t < 0.999

        if not is_flipping:
            active_face = self._get_tarot_front_surface(self.selected_unit_key, card_w, card_h)
            scale_x = 1.0
            lift_y = 0
            sheen_progress = -1.0
        else:
            lift_y = -int(round(14.0 * math.sin(t * math.pi)))
            sheen_progress = -1.0
            if t < 0.25:
                u = t / 0.25
                scale_x = math.cos(u * (math.pi * 0.5))
                active_face = self._get_tarot_front_surface(self._flip_from_unit_key, card_w, card_h)
            elif t < 0.50:
                u = (t - 0.25) / 0.25
                scale_x = math.sin(u * (math.pi * 0.5))
                active_face = self._get_tarot_back_surface(card_w, card_h)
            elif t < 0.75:
                u = (t - 0.50) / 0.25
                scale_x = math.cos(u * (math.pi * 0.5))
                active_face = self._get_tarot_back_surface(card_w, card_h)
            else:
                u = (t - 0.75) / 0.25
                scale_x = math.sin(u * (math.pi * 0.5))
                active_face = self._get_tarot_front_surface(self.selected_unit_key, card_w, card_h)
                sheen_progress = u

        cur_w = max(3, int(round(card_w * max(0.015, scale_x))))
        persp_h = card_h + (int(round(6.0 * (1.0 - scale_x))) if is_flipping else 0)
        draw_x = base_cx - cur_w // 2
        draw_y = base_cy - persp_h // 2 + lift_y

        # Drop shadow di bawah kartu Tarot
        shadow_offset_y = 6 - lift_y // 2
        shadow_w = cur_w + 10
        shadow_h = persp_h + 6
        shadow_surf = RenderCache.box(shadow_w, shadow_h, (4, 6, 10, 155), radius=10)
        surf.blit(shadow_surf, (base_cx - shadow_w // 2 + 3, draw_y + shadow_offset_y))

        # Sisi ketebalan kartu emas (card edge) saat berputar miring
        if is_flipping and scale_x < 0.92:
            edge_w = min(cur_w + 4, cur_w + int(round(4.0 * (1.0 - scale_x))) + 2)
            edge_rect = pygame.Rect(base_cx - edge_w // 2, draw_y, edge_w, persp_h)
            pygame.draw.rect(surf, PALETTE["accent_gold"], edge_rect, border_radius=6)

        if cur_w == card_w and persp_h == card_h:
            card_to_blit = active_face
        else:
            card_to_blit = pygame.transform.smoothscale(active_face, (cur_w, persp_h))

        surf.blit(card_to_blit, (draw_x, draw_y))

        # Kilau cahaya emas saat kartu baru selesai terbuka
        if 0.0 <= sheen_progress < 1.0 and cur_w > 12:
            sheen_alpha = int(85 * math.sin(sheen_progress * math.pi))
            if sheen_alpha > 4:
                sheen_w = max(8, cur_w // 4)
                sheen_x = draw_x + int((cur_w - sheen_w) * sheen_progress)
                sheen_s = pygame.Surface((sheen_w, persp_h - 8), pygame.SRCALPHA)
                sheen_s.fill((248, 224, 140, sheen_alpha))
                surf.blit(sheen_s, (sheen_x, draw_y + 4))

        # Hover highlight halus saat kartu diam & kursor berada di atas kartu
        if not is_flipping and self._tarot_card_rect.collidepoint(mouse):
            pygame.draw.rect(surf, (238, 200, 88, 95), self._tarot_card_rect.inflate(4, 4), width=1, border_radius=10)

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], y_offset: int = 0):
        sw, sh = bounds
        mouse = pygame.mouse.get_pos()

        surf.blit(RenderCache.vignette(sw, sh, darkness=212), (0, 0))

        top_y = 96 + y_offset
        bottom_limit = sh - 38
        avail_h = max(480, bottom_limit - top_y)

        active_slot = get_active_save_slot()
        s_idx = int(active_slot.get("slot_index", 1))
        s_name = str(active_slot.get("Name", f"Save Slot {s_idx}")).upper()
        equipped_map = self._get_equipped_map()

        # ======================================================================
        # 1. FAR-LEFT RAIL: 4 OPERATIVE SQUARE SELECTORS (ASPECT FILL)
        # ======================================================================
        rail_x = 22
        rail_w = 84
        op_gap = 10
        op_h = min(102, (avail_h - 44 - op_gap * 3) // 4)

        surf.blit(RenderCache.text("SQUAD", size=11, color=PALETTE["accent_gold"], bold=True), (rail_x + 20, top_y + 4))
        self._op_tab_rects.clear()
        for idx, u_key in enumerate(FIXED_SQUAD_KEYS):
            u_data = self._units_map[u_key]
            is_sel = u_key == self.selected_unit_key
            eq_cnt = len(equipped_map.get(u_key, []))
            oy = top_y + 24 + idx * (op_h + op_gap)
            o_rect = pygame.Rect(rail_x, oy, rail_w, op_h)
            self._op_tab_rects.append((u_key, o_rect))
            is_hov = o_rect.collidepoint(mouse)

            surf.blit(
                RenderCache.box(
                    rail_w,
                    op_h,
                    PALETTE["card_active"] if is_sel else (PALETTE["card_hover"] if is_hov else PALETTE["card_bg"]),
                    border=PALETTE["border_gold"] if is_sel else (PALETTE["border_bright"] if is_hov else PALETTE["border_subtle"]),
                    border_w=2 if is_sel else 1,
                    radius=3,
                    top_highlight=is_sel,
                ),
                o_rect.topleft,
            )
            if is_sel:
                draw_corner_brackets(surf, o_rect, PALETTE["accent_gold"], length=8, thickness=2)

            p_surf = AssetCache.get_aspect_fill(resolve_portrait_path(u_data), rail_w - 10, op_h - 28, border_radius=2, anchor_y=0.22)
            if p_surf:
                surf.blit(p_surf, (rail_x + 5, oy + 4))

            u_short = str(u_data.get("Name") or u_key).upper()
            n_lbl = RenderCache.text(u_short, size=9, color=PALETTE["text_primary"] if is_sel else PALETTE["text_secondary"], bold=True, max_width=rail_w - 8)
            surf.blit(n_lbl, (rail_x + (rail_w - n_lbl.get_width()) // 2, oy + op_h - 23))

            for p_i in range(MAX_EQUIPPED_WEAPONS_PER_UNIT):
                dot_x = rail_x + (rail_w // 2) - 14 + p_i * 14
                dot_y = oy + op_h - 7
                filled = p_i < eq_cnt
                draw_diamond_pip(
                    surf,
                    dot_x,
                    dot_y,
                    radius=4,
                    fill=PALETTE["accent_gold"] if filled else PALETTE["ink_black"],
                    border=PALETTE["accent_gold"] if filled else PALETTE["border_subtle"],
                )

        # ======================================================================
        # 2. CENTER SHOWCASE: SLOTS + TAROT CARD PORTRAIT + TRAITS + FULL STAT DECK
        # ======================================================================
        right_panel_w = min(480, max(385, int(sw * 0.31)))
        right_panel_x = sw - right_panel_w - 22
        stage_left = rail_x + rail_w + 18
        stage_right = right_panel_x - 18
        stage_w = max(460, stage_right - stage_left)
        stage_cx = stage_left + stage_w // 2

        loadout_info = get_unit_weapon_loadout(self.selected_unit_key, slot_index=s_idx)
        current_eq: List[int] = loadout_info["equipped_ids"]
        slot_objs: List[Optional[Dict[str, Any]]] = loadout_info["slots"]
        sel_unit = self._units_map[self.selected_unit_key]
        sel_name = str(sel_unit.get("Name") or self.selected_unit_key).upper()
        sel_div = str(sel_unit.get("sub_domain") or "OPERATIVE").upper()

        all_stats = extract_all_unit_stats(sel_unit)
        unit_traits = extract_unit_traits(sel_unit)
        unit_arsenal = extract_unit_arsenal(sel_unit, equipped_ids=current_eq)
        unit_desc = extract_unit_description(sel_unit)

        div_surf = RenderCache.text(f"CLASS // {sel_div}  •  SLOT {s_idx:02d} ({s_name})", size=11, color=PALETTE["accent_gold"], bold=True)
        surf.blit(div_surf, (stage_cx - div_surf.get_width() // 2, top_y))
        name_surf = RenderCache.text(sel_name, size=23, color=PALETTE["text_primary"], bold=True)
        surf.blit(name_surf, (stage_cx - name_surf.get_width() // 2, top_y + 16))

        pillars, extra_stats = self._build_headline_and_matrix_stats(all_stats, sel_unit, slot_objs)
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
        self._equipped_slot_rects.clear()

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
                self._equipped_slot_rects.append((pos_idx, s_rect))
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

        # Right Column inside Center Stage: Active Operative Traits Strip (SQLite resolved)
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

        # Center Tarot Card Showcase (dengan animasi flipping saat ganti karakter)
        char_x = slots_col_x + sq_size + 12
        char_w = max(130, trait_col_x - char_x - 12)
        char_h = max(180, deck_y - mid_top_y - 12)
        tarot_stage_rect = pygame.Rect(char_x, mid_top_y, char_w, char_h)
        self._draw_tarot_showcase(surf, tarot_stage_rect, mouse)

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

        # ======================================================================
        # 3. RIGHT PANEL: ARSENAL BAG / TRAITS & KIT / ARMORY SHOP
        # ======================================================================
        panel_rect = pygame.Rect(right_panel_x, top_y, right_panel_w, avail_h)
        surf.blit(RenderCache.box(panel_rect.width, panel_rect.height, PALETTE["glass_panel"], border=PALETTE["border_subtle"], border_w=1, radius=4, top_highlight=True), panel_rect.topleft)

        hdr_h = 46
        surf.blit(RenderCache.box(panel_rect.width - 2, hdr_h, PALETTE["glass_header"], radius=3), (panel_rect.x + 1, panel_rect.y + 1))
        pygame.draw.line(surf, PALETTE["border_subtle"], (panel_rect.left, panel_rect.y + hdr_h), (panel_rect.right, panel_rect.y + hdr_h), 1)

        self._mode_tab_rects.clear()
        tab_specs = [("LOADOUT", "ARSENAL BAG"), ("KIT", "TRAITS & KIT"), ("SHOP", "SHOP")]
        tab_w = (panel_rect.width - 36) // len(tab_specs)
        for idx, (m_key, m_label) in enumerate(tab_specs):
            tr = pygame.Rect(panel_rect.x + 10 + idx * (tab_w + 8), panel_rect.y + 9, tab_w, 28)
            self._mode_tab_rects.append((m_key, tr))
            is_act = self.sub_mode == m_key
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

        if self.sub_mode == "SHOP":
            self._draw_shop_tab(surf, panel_rect, hdr_h)
            return

        if self.sub_mode == "KIT":
            self._draw_traits_and_kit_tab(surf, panel_rect, hdr_h, sel_name, unit_desc, unit_traits, unit_arsenal)
            return

        # --- SUB-MODE: ARSENAL BAG ---
        list_top = panel_rect.y + hdr_h + 8
        eq_strip = f"SLOTS OCCUPIED: {len(current_eq)} / {MAX_EQUIPPED_WEAPONS_PER_UNIT}"
        surf.blit(RenderCache.text(eq_strip, size=10, color=PALETTE["accent_gold"], bold=True), (panel_rect.x + 14, list_top))
        list_top += 20

        if self._status_toast:
            surf.blit(RenderCache.box(panel_rect.width - 24, 24, PALETTE["glass_tray"], border=self._status_color, border_w=1, radius=2), (panel_rect.x + 12, list_top))
            ts = RenderCache.text(self._status_toast.upper(), size=10, color=self._status_color, bold=True, max_width=panel_rect.width - 36)
            surf.blit(ts, (panel_rect.x + 20, list_top + 5))
            list_top += 28

        self._weapon_btn_rects.clear()
        if not self._all_weapons:
            emp = RenderCache.text("NO EQUIPMENT AVAILABLE IN ARMORY DATABASE", size=12, color=PALETTE["text_muted"], bold=True)
            surf.blit(emp, (panel_rect.centerx - emp.get_width() // 2, panel_rect.centery))
            return

        viewport = pygame.Rect(panel_rect.x + 10, list_top, panel_rect.width - 20, panel_rect.bottom - list_top - 10)
        card_w = viewport.width - 12
        card_h = 98
        gap_y = 9
        self._scroll.set_metrics(viewport, len(self._all_weapons) * (card_h + gap_y) + 4)

        can_equip_more = len(current_eq) < MAX_EQUIPPED_WEAPONS_PER_UNIT
        prev_clip = surf.get_clip()
        surf.set_clip(viewport)

        for idx, w_data in enumerate(self._all_weapons):
            ab_id = w_data.get("AbilityID")
            if ab_id is None:
                continue
            ab_id_int = int(ab_id)
            is_eq = ab_id_int in current_eq
            cx = viewport.x + 2
            cy = viewport.y + 2 + idx * (card_h + gap_y) - int(round(self._scroll.scroll_y))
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

            surf.blit(RenderCache.box(44, card_h - 16, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=2), (cx + 8, cy + 8))
            id_s = RenderCache.text(str(ab_id_int), size=11, color=PALETTE["accent_gold"], bold=True)
            surf.blit(id_s, (cx + 8 + (44 - id_s.get_width()) // 2, cy + 20))
            w_cat = str(w_data.get("sub_domain") or "GEAR").upper()[:6]
            cat_s = RenderCache.text(w_cat, size=9, color=PALETTE["text_muted"], bold=True)
            surf.blit(cat_s, (cx + 8 + (44 - cat_s.get_width()) // 2, cy + 48))

            info_x = cx + 60
            info_w = card_w - 156
            w_name = str(w_data.get("Name") or w_data.get("name") or "Equipment").upper()
            raw_desc = str(w_data.get("Description") or "TACTICAL EQUIPMENT MODULE").strip()
            surf.blit(RenderCache.text(w_name, size=13, color=PALETTE["text_primary"], bold=True, max_width=info_w), (info_x, cy + 9))
            surf.blit(RenderCache.text(raw_desc, size=10, color=PALETTE["text_secondary"], bold=False, max_width=info_w), (info_x, cy + 31))

            dmg = w_data.get("Damage", 0)
            itr = w_data.get("Iteration", 1)
            pen = w_data.get("Penetration", 0)
            rng = w_data.get("Range", "—")
            cost = w_data.get("Cost", 1)
            stat_line = f"DMG {dmg}x{itr} • PEN {pen} • RNG {rng} • AP {cost}"
            surf.blit(RenderCache.text(stat_line, size=10, color=PALETTE["accent_gold"], bold=True, max_width=info_w), (info_x, cy + 68))

            btn_rect = pygame.Rect(cx + card_w - 88, cy + (card_h - 32) // 2, 80, 32)
            enabled = is_eq or can_equip_more
            btn_lbl = "UNEQUIP" if is_eq else ("EQUIP" if can_equip_more else "FULL")
            btn_var = "red" if is_eq else ("blue" if can_equip_more else "default")
            draw_button(surf, btn_rect, btn_lbl, mouse if viewport.collidepoint(mouse) else (-1, -1), variant=btn_var, disabled=not enabled, font_size=10)
            if enabled:
                self._weapon_btn_rects.append((ab_id_int, is_eq, btn_rect))

        surf.set_clip(prev_clip)
        self._scroll.draw_scrollbar(surf)

    def _draw_traits_and_kit_tab(
        self,
        surf: pygame.Surface,
        panel_rect: pygame.Rect,
        hdr_h: int,
        unit_name: str,
        unit_desc: str,
        traits: List[Dict[str, str]],
        arsenal: List[Dict[str, Any]],
    ):
        """Menampilkan bilah DESCRIPTION tersendiri, diikuti bilah TRAITS dan WEAPONS & ABILITIES."""
        viewport = pygame.Rect(panel_rect.x + 10, panel_rect.y + hdr_h + 10, panel_rect.width - 20, panel_rect.bottom - (panel_rect.y + hdr_h + 20))
        cw = viewport.width - 12

        desc_lines = RenderCache.wrap_lines(unit_desc, size=11, max_width=cw - 24, bold=False)
        desc_box_h = 34 + max(1, len(desc_lines)) * 16

        total_h = desc_box_h + 14 + 28
        if not traits:
            total_h += 44
        else:
            for tr in traits:
                lines = RenderCache.wrap_lines(tr["desc"], size=11, max_width=cw - 28, bold=False)
                total_h += 34 + max(1, len(lines)) * 16 + 10

        total_h += 34
        if not arsenal:
            total_h += 44
        else:
            for ar in arsenal:
                lines = RenderCache.wrap_lines(ar["desc"], size=11, max_width=cw - 24, bold=False)
                total_h += 54 + max(1, len(lines)) * 16 + 10

        self._kit_scroll.set_metrics(viewport, total_h + 8)
        prev_clip = surf.get_clip()
        surf.set_clip(viewport)

        cur_y = viewport.y + 2 - int(round(self._kit_scroll.scroll_y))
        cx = viewport.x + 2

        # Dedicated Bilah 1: DESCRIPTION (Terpisah dari Abilities)
        surf.blit(RenderCache.box(cw, desc_box_h, PALETTE["card_bg"], border=PALETTE["border_gold"], border_w=1, radius=3, top_highlight=True), (cx, cur_y))
        draw_diamond_pip(surf, cx + 14, cur_y + 14, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])
        surf.blit(RenderCache.text("DESCRIPTION", size=11, color=PALETTE["accent_gold"], bold=True), (cx + 26, cur_y + 7))
        ly = cur_y + 26
        for ln in desc_lines:
            surf.blit(RenderCache.text(ln, size=11, color=PALETTE["text_primary"], bold=False), (cx + 12, ly))
            ly += 16
        cur_y += desc_box_h + 14

        # Dedicated Bilah 2: FORMATTED TRAITS
        surf.blit(RenderCache.text(f"{unit_name} // FORMATTED TRAITS ({len(traits)})", size=11, color=PALETTE["accent_gold"], bold=True), (cx + 4, cur_y + 4))
        cur_y += 26

        if not traits:
            surf.blit(RenderCache.box(cw, 38, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (cx, cur_y))
            surf.blit(RenderCache.text("NO PASSIVE TRAITS REGISTERED", size=11, color=PALETTE["text_muted"], bold=True), (cx + 12, cur_y + 11))
            cur_y += 46
        else:
            for tr in traits:
                lines = RenderCache.wrap_lines(tr["desc"], size=11, max_width=cw - 28, bold=False)
                box_h = 32 + max(1, len(lines)) * 16
                surf.blit(RenderCache.box(cw, box_h, PALETTE["card_bg"], border=PALETTE["border_gold"], border_w=1, radius=3), (cx, cur_y))
                draw_diamond_pip(surf, cx + 14, cur_y + 15, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["text_primary"])
                surf.blit(RenderCache.text(tr["name"], size=12, color=PALETTE["text_primary"], bold=True, max_width=cw - 90), (cx + 26, cur_y + 7))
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
        # Dedicated Bilah 3: WEAPONS & ABILITIES
        surf.blit(RenderCache.text(f"{unit_name} // WEAPONS & ABILITIES ({len(arsenal)})", size=11, color=PALETTE["accent_gold"], bold=True), (cx + 4, cur_y + 4))
        cur_y += 26

        if not arsenal:
            surf.blit(RenderCache.box(cw, 38, PALETTE["card_bg"], border=PALETTE["border_subtle"], border_w=1, radius=3), (cx, cur_y))
            surf.blit(RenderCache.text("NO WEAPONS OR ABILITIES REGISTERED", size=11, color=PALETTE["text_muted"], bold=True), (cx + 12, cur_y + 11))
        else:
            for ar in arsenal:
                lines = RenderCache.wrap_lines(ar["desc"], size=11, max_width=cw - 24, bold=False)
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

                surf.blit(RenderCache.text(ar["name"], size=12, color=PALETTE["text_primary"], bold=True, max_width=cw - tw - 24), (cx + 12, cur_y + 7))
                st_str = f"DMG {ar['damage']}x{ar['iteration']}  •  PEN {ar['penetration']}  •  RNG {ar['range']}  •  AP {ar['cost']}  •  CD {ar['cooldown']}"
                surf.blit(RenderCache.text(st_str, size=10, color=PALETTE["accent_gold"], bold=True, max_width=cw - 24), (cx + 12, cur_y + 27))

                ly = cur_y + 44
                for ln in lines:
                    surf.blit(RenderCache.text(ln, size=11, color=PALETTE["text_secondary"], bold=False), (cx + 12, ly))
                    ly += 16
                cur_y += box_h + 8

        surf.set_clip(prev_clip)
        self._kit_scroll.draw_scrollbar(surf)

    def _draw_shop_tab(self, surf: pygame.Surface, panel_rect: pygame.Rect, hdr_h: int):
        tray = pygame.Rect(panel_rect.x + 12, panel_rect.y + hdr_h + 12, panel_rect.width - 24, panel_rect.height - hdr_h - 24)
        surf.blit(RenderCache.box(tray.width, tray.height, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=3), tray.topleft)
        draw_diamond_pip(surf, tray.centerx, tray.centery - 46, radius=10, fill=PALETTE["card_active"], border=PALETTE["accent_gold"], active=True)
        t1 = RenderCache.text("ARMORY REQUISITION  //  STOREFRONT", size=15, color=PALETTE["accent_gold"], bold=True)
        t2 = RenderCache.text("WEAPON & GEAR REQUISITION MODULE READY", size=11, color=PALETTE["text_muted"], bold=True)
        surf.blit(t1, (tray.centerx - t1.get_width() // 2, tray.centery - 16))
        surf.blit(t2, (tray.centerx - t2.get_width() // 2, tray.centery + 12))

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if self.sub_mode == "LOADOUT" and self._scroll.handle_event(event):
            return True
        if self.sub_mode == "KIT" and self._kit_scroll.handle_event(event):
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            for m_key, rect in self._mode_tab_rects:
                if rect.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    self.set_sub_mode(m_key)
                    return True

            for u_key, rect in self._op_tab_rects:
                if rect.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    self.select_operative(u_key)
                    return True

            if self._tarot_card_rect.collidepoint(pos) and self._tarot_flip_t >= 0.999:
                if self.sfx_mgr:
                    self.sfx_mgr.play("UIClick")
                self.trigger_tarot_flip(from_key=self.selected_unit_key)
                return True

            for slot_pos, rect in self._equipped_slot_rects:
                if rect.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    ok, msg = unequip_weapon(self.selected_unit_key, weapon_slot_pos=slot_pos)
                    self._status_toast = msg
                    self._status_color = PALETTE["accent_green"] if ok else PALETTE["accent_red"]
                    self.invalidate_cache()
                    return True

            if self.sub_mode == "LOADOUT" and self._scroll.viewport.collidepoint(pos):
                for ab_id, is_eq, rect in self._weapon_btn_rects:
                    if rect.collidepoint(pos):
                        if self.sfx_mgr:
                            self.sfx_mgr.play("UIClick")
                        if is_eq:
                            ok, msg = unequip_weapon(self.selected_unit_key, weapon_id=ab_id)
                        else:
                            ok, msg = equip_weapon(self.selected_unit_key, weapon_id=ab_id)
                        self._status_toast = msg
                        self._status_color = PALETTE["accent_green"] if ok else PALETTE["accent_red"]
                        self.invalidate_cache()
                        return True
        return False