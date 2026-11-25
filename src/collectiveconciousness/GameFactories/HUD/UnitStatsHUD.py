from __future__ import annotations

import math
import random
import pygame
from typing import Dict, Optional, Tuple

from ...Factories.UIFactory import (
    AssetCache,
    PALETTE,
    RenderCache,
    draw_corner_brackets,
    draw_diamond_pip,
)
from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct
from ..GameMechanic import TurnEconomy
from ..TarotCardWidget import _draw_four_point_star, _resolve_arcana


class UnitStatsHUD:
    """Panel Operative Tactical Dossier & Vitality HUD di pojok kiri bawah."""

    def __init__(self, mechanic: TurnEconomy):
        self.mechanic = mechanic
        self.unit_panel_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        self._unit_chassis_cache: Dict[Tuple[int, int, Tuple[int, int, int], bool], pygame.Surface] = {}
        self._unit_portrait_cache: Dict[Tuple[str, str, int], pygame.Surface] = {}
        self._hud_actor_id: Optional[str] = None
        self._hud_disp_hp: float = 0.0
        self._hud_trail_hp: float = 0.0
        self._hud_disp_guard: float = 0.0
        self._hud_sheen_prog: float = 1.2
        self._hud_last_tick: int = pygame.time.get_ticks()

        self._hud_hit_actor_id: Optional[str] = None
        self._hud_hit_timer: float = 0.0
        self._hud_hit_duration: float = 0.34
        self._hud_hit_intensity: float = 0.0
        self._hud_hit_phase: float = 0.0

    def trigger_sheen(self):
        """Memicu sapuan kilau cahaya diagonal pada panel unit."""
        self._hud_sheen_prog = -0.35

    def trigger_shake(self, actor_id: str, intensity: float):
        """Memicu getaran dan kilatan dampak pada panel stats kiri bawah saat unit terserang."""
        duration = 0.24 + min(0.36, intensity * 0.14)
        if self._hud_hit_actor_id == actor_id and self._hud_hit_timer > 0.0:
            self._hud_hit_intensity = min(3.10, max(intensity, self._hud_hit_intensity * 0.65 + intensity * 0.55))
            self._hud_hit_duration = max(self._hud_hit_duration, duration)
        else:
            self._hud_hit_actor_id = actor_id
            self._hud_hit_intensity = intensity
            self._hud_hit_duration = duration
        self._hud_hit_timer = self._hud_hit_duration
        self._hud_hit_phase = random.uniform(0.0, math.tau)

    def update(self, safe_dt: float):
        self._hud_last_tick = pygame.time.get_ticks()
        if self._hud_sheen_prog < 1.2:
            self._hud_sheen_prog = min(1.2, self._hud_sheen_prog + safe_dt * 1.85)
        if self._hud_hit_timer > 0.0:
            self._hud_hit_timer = max(0.0, self._hud_hit_timer - safe_dt)
            if self._hud_hit_timer == 0.0:
                self._hud_hit_intensity = 0.0

    def _get_cached_unit_chassis(
        self,
        w: int,
        h: int,
        accent_rgb: Tuple[int, int, int],
        is_confirmed: bool,
    ) -> pygame.Surface:
        key = (w, h, accent_rgb, is_confirmed)
        cached = self._unit_chassis_cache.get(key)
        if cached is not None:
            return cached

        if len(self._unit_chassis_cache) > 32:
            self._unit_chassis_cache.clear()

        pad = 10
        surf = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        c_tl, c_tr, c_br, c_bl = 14, 10, 16, 10
        pts = [
            (pad + c_tl, pad),
            (pad + w - c_tr, pad),
            (pad + w, pad + c_tr),
            (pad + w, pad + h - c_br),
            (pad + w - c_br, pad + h),
            (pad + c_bl, pad + h),
            (pad, pad + h - c_bl),
            (pad, pad + c_tl),
        ]

        shadow_pts = [(px + 2, py + 4) for px, py in pts]
        pygame.draw.polygon(surf, (4, 6, 12, 165), shadow_pts)
        pygame.draw.polygon(surf, (*accent_rgb, 34), pts)

        body_col = (12, 22, 24, 246) if is_confirmed else (12, 15, 24, 246)
        pygame.draw.polygon(surf, body_col, pts)

        interior = pygame.Surface((w, h), pygame.SRCALPHA)
        local_pts = [(px - pad, py - pad) for px, py in pts]

        top_glow = pygame.Surface((w, 46), pygame.SRCALPHA)
        for row in range(46):
            a = int((1.0 - row / 46.0) * 44)
            pygame.draw.line(top_glow, (*accent_rgb, a), (0, row), (w, row))
        interior.blit(top_glow, (0, 0))

        for sx in range(-h, w + h, 10):
            pygame.draw.line(interior, (255, 255, 255, 7), (sx, h), (sx + h, 0), width=1)

        pygame.draw.polygon(
            interior,
            (*accent_rgb, 210),
            [(0, c_tl), (4, c_tl - 2), (4, h - c_bl + 2), (0, h - c_bl)],
        )

        pygame.draw.line(interior, (196, 158, 78, 75), (86, 68), (w - 14, 68), width=1)

        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255, 255), local_pts)
        interior.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        surf.blit(interior, (pad, pad))

        outer_col = (122, 242, 182) if is_confirmed else PALETTE["border_gold"]
        pygame.draw.polygon(surf, outer_col, pts, width=2)

        in_off = 4
        inner_pts = [
            (pad + c_tl + 1, pad + in_off),
            (pad + w - c_tr - 1, pad + in_off),
            (pad + w - in_off, pad + c_tr + 1),
            (pad + w - in_off, pad + h - c_br - 1),
            (pad + w - c_br - 1, pad + h - in_off),
            (pad + c_bl + 1, pad + h - in_off),
            (pad + in_off, pad + h - c_bl - 1),
            (pad + in_off, pad + c_tl + 1),
        ]
        pygame.draw.polygon(surf, (*accent_rgb, 115), inner_pts, width=1)

        draw_diamond_pip(
            surf,
            pad + w - 12,
            pad + 12,
            radius=4,
            fill=accent_rgb,
            border=outer_col,
            active=True,
        )

        self._unit_chassis_cache[key] = surf
        return surf

    def _get_cached_unit_medallion(
        self,
        actor: StageActor,
        size: int,
        accent_rgb: Tuple[int, int, int],
    ) -> pygame.Surface:
        p_path = str(actor.portrait_path or "")
        key = (actor.actor_id, p_path, size)
        cached = self._unit_portrait_cache.get(key)
        if cached is not None:
            return cached

        if len(self._unit_portrait_cache) > 48:
            self._unit_portrait_cache.clear()

        med = pygame.Surface((size, size), pygame.SRCALPHA)
        cut = 11
        pts = [
            (cut, 0),
            (size - cut, 0),
            (size, cut),
            (size, size - cut),
            (size - cut, size),
            (cut, size),
            (0, size - cut),
            (0, cut),
        ]

        pygame.draw.polygon(med, (18, 22, 34, 250), pts)

        content = pygame.Surface((size, size), pygame.SRCALPHA)
        portrait = AssetCache.get_fitted(p_path, size, size) if p_path else None
        if portrait is not None:
            content.blit(portrait, (0, 0))
            vignette = pygame.Surface((size, 22), pygame.SRCALPHA)
            vignette.fill((10, 12, 20, 150))
            content.blit(vignette, (0, size - 22))
        else:
            cx, cy = size // 2, size // 2
            pygame.draw.circle(content, (*accent_rgb, 68), (cx, cy), size // 3)
            _draw_four_point_star(
                content,
                cx,
                cy - 3,
                outer_r=17.0,
                inner_r=5.5,
                fill=accent_rgb,
                border=(255, 244, 198),
            )
            initials = "".join(part[0] for part in actor.name.split()[:2]).upper() or "OP"
            init_s = RenderCache.text(initials, size=11, color=(255, 248, 224), bold=True)
            content.blit(init_s, (cx - init_s.get_width() // 2, cy - init_s.get_height() // 2 - 2))

        mask = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255, 255), pts)
        content.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        med.blit(content, (0, 0))

        pygame.draw.polygon(med, PALETTE["border_gold"], pts, width=2)
        self._unit_portrait_cache[key] = med
        return med

    @staticmethod
    def _draw_skewed_bar(
        surf: pygame.Surface,
        rect: pygame.Rect,
        ratio: float,
        fill_col: Tuple[int, int, int],
        skew: int = 6,
        highlight: bool = True,
    ):
        r = max(0.0, min(1.0, float(ratio)))
        if r <= 0.002 or rect.width <= skew + 2:
            return
        fill_w = max(skew + 2, int(rect.width * r))
        x0 = rect.x
        y0 = rect.y
        h = rect.height
        pts = [
            (x0 + skew, y0),
            (x0 + fill_w, y0),
            (max(x0, x0 + fill_w - skew), y0 + h),
            (x0, y0 + h),
        ]
        pygame.draw.polygon(surf, fill_col, pts)
        if highlight and h >= 5:
            hi_col = (
                min(255, fill_col[0] + 64),
                min(255, fill_col[1] + 64),
                min(255, fill_col[2] + 64),
            )
            pygame.draw.line(surf, hi_col, (x0 + skew + 1, y0 + 1), (x0 + fill_w - 1, y0 + 1), width=1)

    def draw(
        self,
        surf: pygame.Surface,
        unit_rect: pygame.Rect,
        world: WorldConstruct,
        selected_actor: Optional[StageActor],
        mouse: Tuple[int, int],
    ):
        self.unit_panel_rect = unit_rect

        now_ticks = pygame.time.get_ticks()
        dt_fallback = max(0.0, min(0.05, (now_ticks - self._hud_last_tick) / 1000.0))
        if dt_fallback > 0.004:
            self._hud_last_tick = now_ticks
            if self._hud_sheen_prog < 1.2:
                self._hud_sheen_prog = min(1.2, self._hud_sheen_prog + dt_fallback * 1.85)
            if self._hud_hit_timer > 0.0:
                self._hud_hit_timer = max(0.0, self._hud_hit_timer - dt_fallback)
                if self._hud_hit_timer == 0.0:
                    self._hud_hit_intensity = 0.0

        t_now = now_ticks / 1000.0
        w, h = unit_rect.width, unit_rect.height

        if selected_actor is None:
            chassis = self._get_cached_unit_chassis(w, h, (148, 134, 96), is_confirmed=False)
            surf.blit(chassis, (unit_rect.x - 10, unit_rect.y - 10))
            draw_corner_brackets(surf, unit_rect, PALETTE["border_gold"], length=10, thickness=2)
            idle_s = RenderCache.text("NO OPERATIVE SELECTED", size=12, color=PALETTE["text_muted"], bold=True)
            sub_s = RenderCache.text("CLICK ANY UNIT ON STAGE TO INSPECT", size=9, color=(156, 146, 118), bold=True)
            surf.blit(idle_s, (unit_rect.centerx - idle_s.get_width() // 2, unit_rect.y + 46))
            surf.blit(sub_s, (unit_rect.centerx - sub_s.get_width() // 2, unit_rect.y + 68))
            return

        panel_shake_x = 0
        panel_shake_y = 0
        hit_flash_ratio = 0.0
        if (
            self._hud_hit_timer > 0.0
            and self._hud_hit_actor_id == selected_actor.actor_id
            and self._hud_hit_duration > 0.001
        ):
            u_hit = 1.0 - (self._hud_hit_timer / self._hud_hit_duration)
            env_hit = (1.0 - u_hit) ** 1.65
            freq_p = 44.0 + self._hud_hit_intensity * 26.0
            amp_p = (3.5 + (self._hud_hit_intensity ** 1.18) * 8.5) * env_hit
            t_hit = self._hud_hit_duration - self._hud_hit_timer
            panel_shake_x = int(
                (math.cos(t_hit * freq_p) * 0.75 + math.sin(t_hit * freq_p * 2.3 + self._hud_hit_phase) * 0.35)
                * amp_p
            )
            panel_shake_y = int(
                math.sin(t_hit * freq_p * 1.9 + self._hud_hit_phase) * (amp_p * 0.45)
            )
            hit_flash_ratio = max(0.0, min(1.0, (1.0 - u_hit * 2.2) * min(1.5, self._hud_hit_intensity)))

        draw_rect = unit_rect.move(panel_shake_x, panel_shake_y)

        cur_hp = max(0, int(selected_actor.hp))
        max_hp = max(1, int(selected_actor.max_hp))
        cur_guard = max(0, int(getattr(selected_actor, "guard", 0)))
        cur_armor = max(0, int(getattr(selected_actor, "armor", getattr(selected_actor, "defense", 0))))
        is_conf = self.mechanic.is_actor_confirmed(selected_actor)
        confirmed_act = self.mechanic.state.confirmed_actions.get(selected_actor.actor_id)

        if selected_actor.actor_id != self._hud_actor_id:
            self._hud_actor_id = selected_actor.actor_id
            self._hud_disp_hp = float(cur_hp)
            self._hud_trail_hp = float(cur_hp)
            self._hud_disp_guard = float(cur_guard)
            self._hud_sheen_prog = -0.35
        else:
            step_rate = max(0.016, dt_fallback) if dt_fallback > 0.001 else 0.016
            self._hud_disp_hp += (cur_hp - self._hud_disp_hp) * min(1.0, step_rate * 14.0)
            if self._hud_trail_hp < self._hud_disp_hp:
                self._hud_trail_hp = self._hud_disp_hp
            else:
                self._hud_trail_hp += (self._hud_disp_hp - self._hud_trail_hp) * min(1.0, step_rate * 4.5)
            self._hud_disp_guard += (cur_guard - self._hud_disp_guard) * min(1.0, step_rate * 12.0)

        if is_conf:
            accent_rgb = (118, 242, 182)
            bar_col = (72, 224, 158)
            faction_tag = "LOCKED"
        elif selected_actor.faction == "enemy":
            accent_rgb = (232, 72, 82)
            bar_col = (228, 66, 76)
            faction_tag = "HOSTILE"
        elif selected_actor.faction == "npc":
            accent_rgb = (78, 206, 156)
            bar_col = (68, 198, 146)
            faction_tag = "SUPPORT"
        else:
            accent_rgb = (78, 168, 248)
            bar_col = (64, 196, 142)
            faction_tag = "VANGUARD"

        hp_ratio = max(0.0, min(1.0, self._hud_disp_hp / max_hp))
        trail_ratio = max(0.0, min(1.0, self._hud_trail_hp / max_hp))
        is_critical = (cur_hp > 0) and ((cur_hp / max_hp) <= 0.28)
        if is_critical and not is_conf:
            pulse_c = 0.5 + 0.5 * math.sin(t_now * 9.5)
            bar_col = (244, int(58 + 46 * pulse_c), int(64 + 34 * pulse_c))

        # 1. Render Chassis Oktagonal Cached
        chassis = self._get_cached_unit_chassis(w, h, accent_rgb, is_confirmed=is_conf)
        surf.blit(chassis, (draw_rect.x - 10, draw_rect.y - 10))

        if hit_flash_ratio > 0.02:
            hit_tint = pygame.Surface((w, h), pygame.SRCALPHA)
            hit_tint.fill((255, 68, 78, int(92 * hit_flash_ratio)))
            surf.blit(hit_tint, draw_rect.topleft)

        if -0.35 < self._hud_sheen_prog < 1.15:
            sheen_layer = pygame.Surface((w, h), pygame.SRCALPHA)
            sx = int(self._hud_sheen_prog * w)
            pygame.draw.polygon(
                sheen_layer,
                (255, 246, 202, 42),
                [(sx - 24, 0), (sx + 16, 0), (sx - 18, h), (sx - 58, h)],
            )
            surf.blit(sheen_layer, draw_rect.topleft)

        is_hov = unit_rect.collidepoint(mouse)
        bracket_col = (255, 236, 154) if is_hov else ((122, 242, 182) if is_conf else PALETTE["accent_gold"])
        draw_corner_brackets(surf, draw_rect, bracket_col, length=11, thickness=2)

        # 2. Medali Potret & Segel Arcana di Sisi Kiri
        med_size = 64
        med_x = draw_rect.x + 14
        med_y = draw_rect.y + 13
        med_cx = med_x + med_size // 2
        med_cy = med_y + med_size // 2

        halo_r = 35
        ring_ang = t_now * 0.85
        for k in range(4):
            ang = ring_ang + k * (math.pi * 0.5)
            px = int(med_cx + math.cos(ang) * halo_r)
            py = int(med_cy + math.sin(ang) * halo_r)
            pygame.draw.circle(surf, (*accent_rgb, 180), (px, py), 2)

        med_surf = self._get_cached_unit_medallion(selected_actor, med_size, accent_rgb)
        surf.blit(med_surf, (med_x, med_y))

        roman, arcana_name = _resolve_arcana(selected_actor)
        rom_s = RenderCache.text(roman, size=9, color=PALETTE["accent_gold"], bold=True)
        rom_w = max(26, rom_s.get_width() + 12)
        rom_rect = pygame.Rect(med_cx - rom_w // 2, med_y + med_size - 10, rom_w, 15)
        pygame.draw.rect(surf, (16, 18, 28, 248), rom_rect, border_radius=4)
        pygame.draw.rect(surf, PALETTE["border_gold"], rom_rect, width=1, border_radius=4)
        surf.blit(rom_s, (rom_rect.centerx - rom_s.get_width() // 2, rom_rect.y + 2))

        if is_conf:
            badge_pt = (med_x + med_size - 4, med_y + 6)
            pygame.draw.circle(surf, (18, 54, 42), badge_pt, 9)
            pygame.draw.circle(surf, (122, 242, 182), badge_pt, 9, width=2)
            chk_s = RenderCache.text("✓", size=10, color=(216, 255, 236), bold=True)
            surf.blit(chk_s, (badge_pt[0] - chk_s.get_width() // 2, badge_pt[1] - chk_s.get_height() // 2))

        # 3. Header Identitas, Arcana Subtitle & Squad Readiness Pips
        info_x = med_x + med_size + 10
        info_w = w - (info_x - draw_rect.x) - 14

        eyebrow_txt = f"ARCANA {roman} // {faction_tag}"
        eyebrow_s = RenderCache.text(eyebrow_txt, size=8, color=accent_rgb, bold=True, max_width=info_w - 44)
        surf.blit(eyebrow_s, (info_x, draw_rect.y + 11))

        if world.mode == "combat" and selected_actor.faction == "player":
            allies = [a for a in world.actors if a.faction == "player" and getattr(a, "hp", 1) > 0]
            if allies:
                pip_spacing = 11
                start_px = draw_rect.right - 22 - (len(allies) - 1) * pip_spacing
                pip_py = draw_rect.y + 15
                for idx_a, ally in enumerate(allies):
                    px_i = start_px + idx_a * pip_spacing
                    ally_conf = self.mechanic.is_actor_confirmed(ally)
                    ally_sel = ally.actor_id == selected_actor.actor_id
                    if ally_conf:
                        p_fill = (118, 242, 182)
                        p_bd = (224, 255, 240)
                    elif ally_sel:
                        p_fill = PALETTE["accent_gold"]
                        p_bd = (255, 250, 224)
                    else:
                        p_fill = (32, 38, 52)
                        p_bd = (118, 128, 152)
                    draw_diamond_pip(
                        surf,
                        px_i,
                        pip_py,
                        radius=4 if ally_sel else 3,
                        fill=p_fill,
                        border=p_bd,
                        active=ally_conf or ally_sel,
                    )

        name_s = RenderCache.text(selected_actor.name, size=15, color=PALETTE["text_primary"], bold=True, max_width=info_w)
        name_sh = RenderCache.text(selected_actor.name, size=15, color=(8, 10, 16), bold=True, max_width=info_w)
        surf.blit(name_sh, (info_x + 1, draw_rect.y + 24))
        surf.blit(name_s, (info_x, draw_rect.y + 23))

        ts = self.mechanic.state.target_selection
        pill_rect = pygame.Rect(info_x, draw_rect.y + 44, info_w, 18)
        if cur_hp <= 0:
            pill_bg = (42, 18, 24, 242)
            pill_bd = (212, 76, 86)
            pill_fg = (255, 148, 156)
            pill_lbl = "✖ INCAPACITATED (0 HP)"
        elif is_conf and confirmed_act is not None:
            pill_bg = (20, 62, 48, 242)
            pill_bd = (118, 242, 182)
            pill_fg = (208, 255, 232)
            pill_lbl = f"▶ QUEUED: {confirmed_act.card.name.upper()}"
        elif ts.is_selecting and ts.source_actor_id == selected_actor.actor_id:
            pill_bg = (58, 38, 16, 242)
            pill_bd = (255, 214, 96)
            pill_fg = (255, 240, 182)
            pill_lbl = "◎ TARGETING ON STAGE..."
        else:
            pill_bg = (20, 24, 36, 232)
            pill_bd = (146, 120, 66)
            pill_fg = PALETTE["accent_gold"]
            pill_lbl = f"✦ {arcana_name}"

        pygame.draw.rect(surf, pill_bg, pill_rect, border_radius=4)
        pygame.draw.rect(surf, pill_bd, pill_rect, width=1, border_radius=4)
        pill_txt_s = RenderCache.text(pill_lbl, size=9, color=pill_fg, bold=True, max_width=info_w - 10)
        surf.blit(
            pill_txt_s,
            (pill_rect.x + 6, pill_rect.centery - pill_txt_s.get_height() // 2),
        )

        # 4. Slashed Segmented Vitality & Arcane Shield Gauge
        bar_x = draw_rect.x + 14
        bar_w = w - 28
        vit_y = draw_rect.y + 73

        vit_lbl = RenderCache.text("VITALITY", size=8, color=(196, 178, 132), bold=True)
        surf.blit(vit_lbl, (bar_x + 2, vit_y))

        hp_col = (255, 118, 124) if is_critical else PALETTE["text_primary"]
        hp_num_s = RenderCache.text(f"{cur_hp} / {max_hp}", size=10, color=hp_col, bold=True)
        right_cursor = bar_x + bar_w - hp_num_s.get_width()
        surf.blit(hp_num_s, (right_cursor, vit_y - 2))

        if cur_guard > 0:
            shd_badge_s = RenderCache.text(f"+{cur_guard} SHD", size=9, color=(122, 228, 255), bold=True)
            right_cursor -= shd_badge_s.get_width() + 8
            surf.blit(shd_badge_s, (right_cursor, vit_y - 1))

        gauge_rect = pygame.Rect(bar_x, draw_rect.y + 87, bar_w, 11)
        skew = 6
        track_pts = [
            (gauge_rect.x + skew, gauge_rect.y),
            (gauge_rect.right, gauge_rect.y),
            (gauge_rect.right - skew, gauge_rect.bottom),
            (gauge_rect.x, gauge_rect.bottom),
        ]
        pygame.draw.polygon(surf, (18, 22, 32), track_pts)

        if trail_ratio > hp_ratio + 0.004:
            self._draw_skewed_bar(surf, gauge_rect, trail_ratio, (255, 214, 138), skew=skew, highlight=False)

        self._draw_skewed_bar(surf, gauge_rect, hp_ratio, bar_col, skew=skew, highlight=True)

        if self._hud_disp_guard > 0.1:
            guard_ratio = min(1.0, self._hud_disp_guard / max_hp)
            shd_rect = pygame.Rect(gauge_rect.x, gauge_rect.bottom - 4, gauge_rect.width, 4)
            self._draw_skewed_bar(surf, shd_rect, guard_ratio, (96, 218, 255), skew=3, highlight=True)

        for seg in range(1, 4):
            tx_top = int(gauge_rect.x + skew + (bar_w - skew) * (seg / 4.0))
            tx_bot = tx_top - skew
            pygame.draw.line(surf, (10, 12, 18), (tx_top, gauge_rect.y + 1), (tx_bot, gauge_rect.bottom - 1), width=1)

        gauge_border = (122, 228, 255) if cur_guard > 0 else (186, 152, 78)
        pygame.draw.polygon(surf, gauge_border, track_pts, width=1)

        # 5. Tiga Modul Stat Taktis (EN GEN • SHIELD • ARMOR)
        unit_gen = self.mechanic.get_unit_energy_generation(selected_actor)
        chip_y = draw_rect.y + 104
        chip_h = 22
        gap = 6
        chip_w = (bar_w - gap * 2) // 3

        stat_chips = [
            (
                "EN",
                f"+{unit_gen}",
                PALETTE["accent_gold"],
                (28, 24, 18),
                (196, 158, 78),
                "star",
            ),
            (
                "SHD",
                str(cur_guard),
                (122, 228, 255) if cur_guard > 0 else PALETTE["text_muted"],
                (16, 30, 42) if cur_guard > 0 else (18, 22, 32),
                (96, 206, 248) if cur_guard > 0 else (76, 86, 108),
                "diamond",
            ),
            (
                "DEF",
                str(cur_armor),
                (218, 226, 242) if cur_armor > 0 else PALETTE["text_muted"],
                (22, 26, 36),
                (128, 138, 162) if cur_armor > 0 else (76, 86, 108),
                "diamond",
            ),
        ]

        for idx_c, (tag_lbl, val_lbl, fg_col, bg_col, bd_col, icon_kind) in enumerate(stat_chips):
            cx_chip = bar_x + idx_c * (chip_w + gap)
            c_rect = pygame.Rect(cx_chip, chip_y, chip_w, chip_h)
            pygame.draw.rect(surf, bg_col, c_rect, border_radius=4)
            pygame.draw.rect(surf, bd_col, c_rect, width=1, border_radius=4)

            icon_x = c_rect.x + 11
            icon_y = c_rect.centery
            if icon_kind == "star":
                _draw_four_point_star(
                    surf,
                    icon_x,
                    icon_y,
                    outer_r=5.5,
                    inner_r=1.8,
                    fill=(255, 244, 198),
                    border=PALETTE["accent_gold"],
                )
            else:
                draw_diamond_pip(
                    surf,
                    icon_x,
                    icon_y,
                    radius=4,
                    fill=fg_col,
                    border=bd_col,
                    active=True,
                )

            t_s = RenderCache.text(tag_lbl, size=8, color=(168, 176, 194), bold=True)
            v_s = RenderCache.text(val_lbl, size=10, color=fg_col, bold=True)
            surf.blit(t_s, (c_rect.x + 20, c_rect.centery - t_s.get_height() // 2))
            surf.blit(v_s, (c_rect.right - v_s.get_width() - 7, c_rect.centery - v_s.get_height() // 2))