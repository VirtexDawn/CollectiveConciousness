import pygame
from typing import Callable, Optional, List, Dict, Tuple, Any
from .UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    TweenEngine,
    TMXTacticalBackdrop,
    SmoothScrollView,
    resolve_portrait_path,
    draw_diamond_pip,
    draw_corner_brackets,
    draw_keycap,
)
from ..Campaign.Reader import CampaignReader
from ..Database.Database import get_all_currencies, get_active_save_slot, UnitConstruct

NAV_TABS: List[Dict[str, str]] = [
    {"code": "01", "label": "DEPLOY", "page": "Lobby"},
    {"code": "02", "label": "INVENTORY", "page": "Loadout"},
    {"code": "03", "label": "ALMANAC", "page": "Research"},
    {"code": "04", "label": "COMMANDER", "page": "Profile"},
    {"code": "05", "label": "SYSTEM", "page": "Settings"},
]

DIFFICULTY_COLORS: Dict[str, Tuple[int, int, int]] = {
    "Tutorial": (56, 146, 212),
    "Easy": (46, 168, 104),
    "Beginner": (46, 168, 104),
    "Medium": (212, 165, 55),
    "Hard": (196, 56, 56),
    "Insane": (168, 36, 68),
}

SQUAD_PREVIEW_KEYS: List[str] = ["Trooper", "Chargeback", "Sparrow", "BattleAngel"]


def _to_roman(num: int) -> str:
    if not isinstance(num, int) or num <= 0:
        return "I"
    val_map = [
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    ]
    res = []
    for val, sym in val_map:
        while num >= val:
            res.append(sym)
            num -= val
    return "".join(res)


class MainMenuFactory:
    """
    Tactical Command HUD baru terinspirasi referensi:
    - Top Dual-Tier Header:
      * Baris 1: [Q]  DEPLOY  ◆  INVENTORY  ◆  ALMANAC  ◆  COMMANDER  ◆  SYSTEM  [E] dengan garis bawah emas
      * Baris 2: Resource & Currency Strip (Cash, Diamond, Blueprint) + Commander Progress Bar & Framed Slot Badge
    - Lobby Asimetris berbingkai emas antik yang membiarkan ilustrasi tengah tetap terbuka.
    """

    TOP_NAV_H = 48
    TELEMETRY_H = 38
    TOP_H = TOP_NAV_H + TELEMETRY_H
    DOCK_H = 34

    def __init__(self, tweens: TweenEngine, sfx_mgr=None, campaigns_dir: Optional[str] = None):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self.active_page: str = "Lobby"
        self.campaign_reader = CampaignReader(campaign_dir=campaigns_dir)
        self.campaigns_data: Dict[str, Any] = self.campaign_reader.load_campaigns()

        self._currencies: Dict[str, int] = {"Blueprint": 0, "Diamond": 0, "Cash": 0}
        self.refresh_currencies()

        self._squad_units: List[Dict[str, Any]] = []
        for uk in SQUAD_PREVIEW_KEYS:
            info = UnitConstruct(uk)
            self._squad_units.append(info if isinstance(info, dict) else {"Name": uk, "key_name": uk})

        self._indicator_norm_x: float = 0.0
        self._channel_slide_x: float = 0.0
        self._selected_stage_idx: int = 0
        self._mission_scroll = SmoothScrollView()

        self._tab_rects: List[Tuple[str, pygame.Rect]] = []
        self._q_pill_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._e_pill_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._profile_pill_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._channel_rects: List[Tuple[str, pygame.Rect]] = []
        self._stage_rects: List[Tuple[Dict[str, Any], pygame.Rect]] = []
        self._squad_rects: List[Tuple[str, pygame.Rect]] = []

    def refresh_currencies(self):
        cur = get_all_currencies()
        self._currencies = {
            "Blueprint": int(cur.get("Blueprint", 0)),
            "Diamond": int(cur.get("Diamond", 0)),
            "Cash": int(cur.get("Cash", 0)),
        }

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

    def trigger_channel_transition(self):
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

    # ==========================================================================
    # PERSISTENT DUAL-STRIP TOP HEADER & MINIMALIST BOTTOM KEYBIND BAR
    # ==========================================================================
    def draw_chrome(self, surf: pygame.Surface, bounds: Tuple[int, int], fps: int = 60):
        sw, sh = bounds
        mouse = pygame.mouse.get_pos()

        # Full-width dark obsidian top header background
        surf.blit(RenderCache.box(sw, self.TOP_H, PALETTE["glass_dark"], radius=0), (0, 0))
        pygame.draw.line(surf, PALETTE["border_subtle"], (0, self.TOP_NAV_H), (sw, self.TOP_NAV_H), 1)
        pygame.draw.line(surf, PALETTE["border_subtle"], (0, self.TOP_H), (sw, self.TOP_H), 1)

        # --- TIER 1: CENTERED NAVIGATION TABS WITH [Q] & [E] + DIAMOND PIPS ---
        tab_spacing = min(168, max(124, (sw - 220) // len(NAV_TABS)))
        total_nav_w = tab_spacing * len(NAV_TABS)
        nav_start_x = (sw - total_nav_w) // 2

        # [Q] Left Cycle Pill
        self._q_pill_rect = pygame.Rect(nav_start_x - 42, 14, 28, 20)
        q_hov = self._q_pill_rect.collidepoint(mouse)
        surf.blit(
            RenderCache.box(28, 20, PALETTE["text_primary"] if q_hov else PALETTE["text_secondary"], border=PALETTE["border_gold"], border_w=1, radius=4),
            self._q_pill_rect.topleft,
        )
        q_lbl = RenderCache.text("Q", size=11, color=PALETTE["ink_black"], bold=True)
        surf.blit(q_lbl, (self._q_pill_rect.centerx - q_lbl.get_width() // 2, self._q_pill_rect.centery - q_lbl.get_height() // 2))

        # [E] Right Cycle Pill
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

            # Diamond emblem centered above each tab label (matching reference image)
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

        # Smooth sliding gold underline beneath active tab
        ind_w = int(tab_spacing * 0.64)
        ind_cx = nav_start_x + (self._indicator_norm_x + 0.5) * tab_spacing
        surf.blit(RenderCache.box(ind_w, 2, PALETTE["accent_gold"], radius=1), (int(ind_cx - ind_w // 2), self.TOP_NAV_H - 2))

        # --- TIER 2: HORIZONTAL RESOURCE & COMMANDER TELEMETRY STRIP ---
        ty = self.TOP_NAV_H + 1
        th = self.TELEMETRY_H - 1

        # Left Title Mark + Currencies
        surf.blit(RenderCache.text("COLLECTIVE CONSCIOUSNESS", size=12, color=PALETTE["accent_gold"], bold=True), (24, ty + 10))
        cur_x = 248
        for cur_key, tag in [("Cash", "GOLD"), ("Diamond", "GEM"), ("Blueprint", "BP")]:
            val_str = f"{self._currencies.get(cur_key, 0):,}"
            icon = AssetCache.get_icon(cur_key, 17)
            if icon:
                surf.blit(icon, (cur_x, ty + 10))
            else:
                draw_diamond_pip(surf, cur_x + 8, ty + 18, radius=6, fill=PALETTE["accent_gold"], border=PALETTE["text_primary"])
            v_surf = RenderCache.text(val_str, size=14, color=PALETTE["text_primary"], bold=True)
            surf.blit(v_surf, (cur_x + 24, ty + 8))
            cur_x += max(108, v_surf.get_width() + 56)

        # Right: Active Save Slot Progress Bar + Framed Numeric Slot Box
        slot = get_active_save_slot()
        slot_idx = int(slot.get("slot_index", 1))
        slot_name = str(slot.get("Name", f"Save Slot {slot_idx}")).upper()
        prog = slot.get("Progression") if isinstance(slot.get("Progression"), dict) else {}
        camp_len = len(prog.get("Campaign", [])) if isinstance(prog.get("Campaign"), list) else 1
        xp_ratio = max(0.15, min(1.0, camp_len / 10.0))

        # Framed slot number box [ 01 ] on far right
        box_w, box_h = 30, 24
        box_x = sw - 24 - box_w
        box_y = ty + (th - box_h) // 2
        surf.blit(RenderCache.box(box_w, box_h, PALETTE["card_bg"], border=PALETTE["border_bright"], border_w=1, radius=2), (box_x, box_y))
        idx_s = RenderCache.text(f"{slot_idx:02d}", size=12, color=PALETTE["text_primary"], bold=True)
        surf.blit(idx_s, (box_x + (box_w - idx_s.get_width()) // 2, box_y + (box_h - idx_s.get_height()) // 2))

        # Sleek gold progress bar next to framed slot badge
        bar_w, bar_h = 150, 8
        bar_x = box_x - bar_w - 14
        bar_y = ty + (th - bar_h) // 2
        surf.blit(RenderCache.box(bar_w, bar_h, (18, 22, 28, 240), border=PALETTE["border_subtle"], border_w=1, radius=1), (bar_x, bar_y))
        surf.blit(RenderCache.box(max(6, int(bar_w * xp_ratio)), bar_h, PALETTE["accent_gold"], radius=1), (bar_x, bar_y))

        # Clickable Active Profile Name Pill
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

        # Bottom minimalist keybind hints & FPS watermark
        by = sh - 28
        kx = 24
        kx += draw_keycap(surf, kx, by, "Q / E", "SWITCH TAB") + 20
        draw_keycap(surf, kx, by, "ESC", "RETURN LOBBY")

        fps_surf = RenderCache.text(f"VER 0.4 // {fps} FPS", size=11, color=PALETTE["text_muted"], bold=True)
        surf.blit(fps_surf, (sw - fps_surf.get_width() - 24, by + 2))

    def handle_chrome_event(self, event: pygame.event.Event, bounds: Tuple[int, int], on_nav_click: Callable[[str], None]) -> bool:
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

    # ==========================================================================
    # ASYMMETRIC TACTICAL LOBBY (FRAMES CENTER CHARACTER ARTWORK)
    # ==========================================================================
    def draw_lobby(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        current_sub_page: str,
        y_offset: int = 0,
    ):
        sw, sh = bounds
        mouse = pygame.mouse.get_pos()
        top_y = self.TOP_H + 18 + y_offset
        avail_h = sh - self.TOP_H - self.DOCK_H - 28

        campaign_keys = list(self.campaigns_data.keys())
        active_key = current_sub_page if current_sub_page in self.campaigns_data else (campaign_keys[0] if campaign_keys else current_sub_page)
        active_info = self.campaigns_data.get(active_key, {})
        sub_campaigns: List[Dict[str, Any]] = active_info.get("sub_campaigns", [])

        # --- LEFT RAIL: THEATER CHANNELS + SQUAD READINESS ---
        left_w = min(336, max(270, int(sw * 0.22)))
        left_x = 24

        surf.blit(RenderCache.box(left_w, 34, PALETTE["glass_header"], border=PALETTE["border_subtle"], border_w=1, radius=3), (left_x, top_y))
        draw_diamond_pip(surf, left_x + 16, top_y + 17, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])
        surf.blit(RenderCache.text("THEATER OF OPERATIONS", size=12, color=PALETTE["text_primary"], bold=True), (left_x + 28, top_y + 8))

        self._channel_rects.clear()
        cy = top_y + 42
        card_h = 72
        for idx, (page_key, page_info) in enumerate(self.campaigns_data.items()):
            raw_id = page_info.get("order", page_info.get("id"))
            roman = _to_roman(int(raw_id)) if (isinstance(raw_id, (int, str)) and str(raw_id).isdigit() and int(raw_id) > 0) else _to_roman(idx + 1)
            is_act = active_key == page_key
            c_rect = pygame.Rect(left_x, cy, left_w, card_h)
            self._channel_rects.append((page_key, c_rect))
            is_hov = c_rect.collidepoint(mouse)

            draw_x = left_x + (5 if (is_act or is_hov) else 0)
            fill = PALETTE["card_active"] if is_act else (PALETTE["card_hover"] if is_hov else PALETTE["glass_panel"])
            border = PALETTE["border_gold"] if is_act else (PALETTE["border_bright"] if is_hov else PALETTE["border_subtle"])
            surf.blit(RenderCache.box(left_w, card_h, fill, border=border, border_w=1, radius=3, top_highlight=is_act), (draw_x, cy))
            if is_act:
                draw_corner_brackets(surf, pygame.Rect(draw_x, cy, left_w, card_h), PALETTE["accent_gold"], length=8, thickness=2)

            title_str = str(page_info.get("title", page_key)).upper()
            sub_str = str(page_info.get("subtitle", ""))
            surf.blit(RenderCache.text(title_str, size=14, color=PALETTE["text_primary"], bold=True, max_width=left_w - 78), (draw_x + 16, cy + 13))
            surf.blit(
                RenderCache.text(sub_str, size=11, color=PALETTE["accent_gold"] if is_act else PALETTE["text_muted"], bold=True, max_width=left_w - 78),
                (draw_x + 16, cy + 38),
            )

            # Roman numeral square badge
            surf.blit(RenderCache.box(38, 34, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=2), (draw_x + left_w - 50, cy + 19))
            r_surf = RenderCache.text(roman, size=13, color=PALETTE["accent_gold"] if is_act else PALETTE["text_secondary"], bold=True)
            surf.blit(r_surf, (draw_x + left_w - 50 + (38 - r_surf.get_width()) // 2, cy + 19 + (34 - r_surf.get_height()) // 2))

            cy += card_h + 10

        # Bottom-Left: Active Strike Squad (klik unit -> langsung buka Inventory Showcase unit tsb)
        squad_h = 114
        squad_y = top_y + avail_h - squad_h
        if squad_y > cy + 12:
            surf.blit(RenderCache.box(left_w, squad_h, PALETTE["glass_panel"], border=PALETTE["border_subtle"], border_w=1, radius=3), (left_x, squad_y))
            surf.blit(RenderCache.text("ACTIVE STRIKE SQUAD", size=11, color=PALETTE["accent_gold"], bold=True), (left_x + 14, squad_y + 9))
            surf.blit(RenderCache.text("INVENTORY >", size=10, color=PALETTE["text_secondary"], bold=True), (left_x + left_w - 82, squad_y + 10))

            self._squad_rects.clear()
            slot_gap = 8
            slot_w = (left_w - 28 - slot_gap * 3) // 4
            slot_h = 72
            for idx, u_data in enumerate(self._squad_units):
                sx = left_x + 14 + idx * (slot_w + slot_gap)
                sy = squad_y + 30
                s_rect = pygame.Rect(sx, sy, slot_w, slot_h)
                u_key = SQUAD_PREVIEW_KEYS[idx]
                self._squad_rects.append((u_key, s_rect))
                s_hov = s_rect.collidepoint(mouse)

                surf.blit(
                    RenderCache.box(
                        slot_w,
                        slot_h,
                        PALETTE["card_hover"] if s_hov else PALETTE["glass_tray"],
                        border=PALETTE["border_gold"] if s_hov else PALETTE["border_subtle"],
                        border_w=1,
                        radius=2,
                    ),
                    (sx, sy),
                )
                p_surf = AssetCache.get_fitted(resolve_portrait_path(u_data), slot_w - 6, slot_h - 20)
                if p_surf:
                    surf.blit(p_surf, (sx + 3, sy + 2))
                u_short = str(u_data.get("Name") or u_key).upper()
                u_lbl = RenderCache.text(u_short, size=10, color=PALETTE["text_primary"], bold=True, max_width=slot_w - 4)
                surf.blit(u_lbl, (sx + (slot_w - u_lbl.get_width()) // 2, sy + slot_h - 16))

        # --- RIGHT BOARD: TACTICAL MISSION DEPLOYMENT PANEL ---
        board_w = min(560, max(440, int(sw * 0.36)))
        board_x = sw - board_w - 24
        slide_dx = int(round(self._channel_slide_x))
        bx = board_x + slide_dx

        cols = 2
        card_gap = 12
        card_w = (board_w - 32 - card_gap) // cols
        card_h = 156
        rows_count = max(1, (len(sub_campaigns) + cols - 1) // cols)
        desired_h = 64 + rows_count * card_h + (rows_count - 1) * card_gap + 16
        board_h = min(avail_h, max(230, desired_h))

        surf.blit(
            RenderCache.box(board_w, board_h, PALETTE["glass_panel"], border=PALETTE["border_subtle"], border_w=1, radius=4, top_highlight=True),
            (bx, top_y),
        )

        # Board Header
        hdr_rect = pygame.Rect(bx + 1, top_y + 1, board_w - 2, 44)
        surf.blit(RenderCache.box(hdr_rect.width, hdr_rect.height, PALETTE["glass_header"], radius=3), hdr_rect.topleft)
        pygame.draw.line(surf, PALETTE["border_subtle"], (hdr_rect.left, hdr_rect.bottom), (hdr_rect.right, hdr_rect.bottom), 1)
        draw_diamond_pip(surf, hdr_rect.x + 18, hdr_rect.centery, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["accent_gold"])

        chan_title = f"SECTOR // {str(active_info.get('title', active_key)).upper()}"
        surf.blit(RenderCache.text(chan_title, size=14, color=PALETTE["text_primary"], bold=True, max_width=board_w - 140), (hdr_rect.x + 32, hdr_rect.y + 13))

        cnt_txt = f"{len(sub_campaigns)} STAGE{'S' if len(sub_campaigns) != 1 else ''}"
        c_surf = RenderCache.text(cnt_txt, size=10, color=PALETTE["accent_gold"], bold=True)
        cw = max(84, c_surf.get_width() + 18)
        surf.blit(RenderCache.box(cw, 24, PALETTE["card_bg"], border=PALETTE["border_gold"], border_w=1, radius=2), (hdr_rect.right - cw - 12, hdr_rect.y + 10))
        surf.blit(c_surf, (hdr_rect.right - cw - 12 + (cw - c_surf.get_width()) // 2, hdr_rect.y + 15))

        self._stage_rects.clear()
        if not sub_campaigns:
            empty_t = RenderCache.text("NO OPERATIONS AVAILABLE IN THIS SECTOR.", size=13, color=PALETTE["text_muted"], bold=True)
            surf.blit(empty_t, (bx + (board_w - empty_t.get_width()) // 2, top_y + 110))
            return

        viewport = pygame.Rect(bx + 12, top_y + 54, board_w - 24, board_h - 64)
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

            # Difficulty Tag
            diff = str(item.get("difficulty", "Medium"))
            diff_col = DIFFICULTY_COLORS.get(diff, (176, 138, 52))
            d_surf = RenderCache.text(diff.upper(), size=9, color=PALETTE["text_primary"], bold=True)
            dw = max(64, d_surf.get_width() + 14)
            dx = cx + card_w - dw - 8
            dy = cy + 8 + lift
            surf.blit(RenderCache.box(dw, 18, diff_col, border=PALETTE["ink_black"], border_w=1, radius=2), (dx, dy))
            surf.blit(d_surf, (dx + (dw - d_surf.get_width()) // 2, dy + (18 - d_surf.get_height()) // 2))

            # Stage Index Tag
            st_code = f"OP-{idx + 1:02d}"
            sc_surf = RenderCache.text(st_code, size=9, color=PALETTE["accent_gold"], bold=True)
            surf.blit(RenderCache.box(44, 18, (12, 16, 22, 225), border=PALETTE["border_subtle"], border_w=1, radius=2), (cx + 8, dy))
            surf.blit(sc_surf, (cx + 8 + (44 - sc_surf.get_width()) // 2, dy + (18 - sc_surf.get_height()) // 2))

            # Footer Strip
            fy = cy + card_h - 36 + lift
            surf.blit(RenderCache.box(card_w - 2, 35, PALETTE["glass_header"], radius=2), (cx + 1, fy))
            m_title = str(item.get("title", "Unknown")).upper()
            surf.blit(RenderCache.text(m_title, size=12, color=PALETTE["text_primary"], bold=True, max_width=card_w - 72), (cx + 9, fy + 9))

            deploy_col = PALETTE["accent_green"] if is_hov else PALETTE["accent_blue"]
            dep_txt = RenderCache.text("DEPLOY" if is_hov else "READY", size=9, color=PALETTE["text_primary"] if is_hov else PALETTE["ink_black"], bold=True)
            surf.blit(RenderCache.box(50, 19, deploy_col, radius=2), (cx + card_w - 58, fy + 8))
            surf.blit(dep_txt, (cx + card_w - 58 + (50 - dep_txt.get_width()) // 2, fy + 8 + (19 - dep_txt.get_height()) // 2))

        surf.set_clip(prev_clip)
        self._mission_scroll.draw_scrollbar(surf)

    def handle_lobby_event(
        self,
        event: pygame.event.Event,
        bounds: Tuple[int, int],
        current_sub_page: str,
        on_sub_page_change: Callable[[str], None],
        on_select_sub_campaign: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_open_loadout: Optional[Callable[[Optional[str]], None]] = None,
    ) -> bool:
        if self._mission_scroll.handle_event(event):
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            for page_key, rect in self._channel_rects:
                if rect.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    on_sub_page_change(page_key)
                    return True

            if self._mission_scroll.viewport.collidepoint(pos):
                for item, rect in self._stage_rects:
                    if rect.collidepoint(pos):
                        if self.sfx_mgr:
                            self.sfx_mgr.play("UIClick")
                        if on_select_sub_campaign:
                            on_select_sub_campaign(item)
                        return True

            for u_key, rect in self._squad_rects:
                if rect.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    if on_open_loadout:
                        on_open_loadout(u_key)
                    return True

        return False