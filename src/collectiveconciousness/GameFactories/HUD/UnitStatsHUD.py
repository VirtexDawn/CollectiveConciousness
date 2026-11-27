from __future__ import annotations

import math
import random
import pygame
from typing import Any, List, Optional, Tuple

from ...Factories.UIFactory import (
    AssetCache,
    PALETTE,
    RenderCache,
    draw_diamond_pip,
    get_gl_renderer,
)
from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct
from ..GameMechanic import TurnEconomy
from ..Tarot.TarotTheme import draw_four_point_star, resolve_arcana
from .GLPrimitives import LRUCache, SHARED_GL_PRIMITIVES


class UnitStatsHUD:
    """Panel Operative Tactical Dossier & Vitality HUD (Hyper-Optimized Arcane Edition)."""

    PANEL_W: int = 352
    PANEL_H: int = 172

    def __init__(self, mechanic: TurnEconomy):
        self.mechanic = mechanic
        self.unit_panel_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._prim = SHARED_GL_PRIMITIVES

        self._unit_chassis_cache = LRUCache(max_items=32)
        self._unit_portrait_cache = LRUCache(max_items=48)
        self._chassis_mask_cache = LRUCache(max_items=16)
        self._chassis_sheen_cache = LRUCache(max_items=48)
        self._skew_cap_cache = LRUCache(max_items=16)
        self._white_px_surf: Optional[pygame.Surface] = None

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

    # ==========================================================================
    # CACHED CHASSIS, PORTRAIT & 3-SLICE SKEWED GAUGE SURFACES
    # ==========================================================================
    @staticmethod
    def _chassis_polygon_points(w: int, h: int, pad: int = 0) -> List[Tuple[int, int]]:
        c_tl, c_tr, c_br, c_bl = 18, 12, 22, 12
        return [
            (pad + c_tl, pad),
            (pad + w - c_tr, pad),
            (pad + w, pad + c_tr),
            (pad + w, pad + h - c_br),
            (pad + w - c_br, pad + h),
            (pad + c_bl, pad + h),
            (pad, pad + h - c_bl),
            (pad, pad + c_tl),
        ]

    def _get_cached_chassis_mask(self, w: int, h: int) -> pygame.Surface:
        key = (w, h)
        cached = self._chassis_mask_cache.fetch(key)
        if cached is not None:
            return cached
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255, 255), self._chassis_polygon_points(w, h, pad=0))
        return self._chassis_mask_cache.store(key, mask)

    def _get_cached_chassis_sheen(self, w: int, h: int, step_idx: int) -> pygame.Surface:
        key = (w, h, step_idx)
        cached = self._chassis_sheen_cache.fetch(key)
        if cached is not None:
            return cached
        prog = -0.35 + (step_idx / 24.0) * 1.50
        sx = int(prog * w)
        layer = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.polygon(
            layer,
            (255, 246, 202, 50),
            [(sx - 28, 0), (sx + 22, 0), (sx - 24, h), (sx - 74, h)],
        )
        pygame.draw.polygon(
            layer,
            (255, 255, 255, 26),
            [(sx + 26, 0), (sx + 36, 0), (sx - 10, h), (sx - 20, h)],
        )
        layer.blit(self._get_cached_chassis_mask(w, h), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        return self._chassis_sheen_cache.store(key, layer)

    def _get_cached_unit_chassis(
        self,
        w: int,
        h: int,
        accent_rgb: Tuple[int, int, int],
        is_confirmed: bool,
    ) -> pygame.Surface:
        key = (w, h, accent_rgb, is_confirmed)
        cached = self._unit_chassis_cache.fetch(key)
        if cached is not None:
            return cached

        pad = 12
        c_tl, c_tr, c_br, c_bl = 18, 12, 22, 12
        surf = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        pts = self._chassis_polygon_points(w, h, pad=pad)

        # Drop shadow & outer aura rim
        pygame.draw.polygon(surf, (3, 5, 10, 195), [(px + 3, py + 6) for px, py in pts])
        pygame.draw.polygon(surf, (*accent_rgb, 38), [(px - 1, py - 1) for px, py in pts])
        pygame.draw.polygon(surf, (11, 22, 24, 250) if is_confirmed else (11, 14, 23, 250), pts)

        interior = pygame.Surface((w, h), pygame.SRCALPHA)
        local_pts = [(px - pad, py - pad) for px, py in pts]

        # Top accent wash
        top_glow = pygame.Surface((w, 64), pygame.SRCALPHA)
        for row in range(64):
            a = int(((1.0 - row / 64.0) ** 1.35) * 52)
            pygame.draw.line(top_glow, (*accent_rgb, a), (0, row), (w, row))
        interior.blit(top_glow, (0, 0))

        # Subtle diagonal micro-scanlines
        for sx in range(-h, w + h, 10):
            pygame.draw.line(interior, (255, 255, 255, 7), (sx, h), (sx + h, 0), width=1)

        # Left chamfered power spine
        pygame.draw.polygon(
            interior,
            (*accent_rgb, 235),
            [(0, c_tl), (5, c_tl - 3), (5, h - c_bl + 3), (0, h - c_bl)],
        )

        # Subtle arcane astrolabe rings behind portrait
        pygame.draw.circle(interior, (*accent_rgb, 26), (55, 52), 54, width=1)
        pygame.draw.circle(interior, (196, 158, 78, 32), (55, 52), 44, width=1)

        # Horizontal filigree divider separating dossier header & vitality deck
        div_y = 85
        pygame.draw.line(interior, (196, 158, 78, 95), (108, div_y), (w - 16, div_y), width=1)
        pygame.draw.line(interior, (*accent_rgb, 60), (108, div_y + 1), (w - 38, div_y + 1), width=1)

        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255, 255), local_pts)
        interior.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        surf.blit(interior, (pad, pad))

        # Outer & inner filigree frames
        outer_col = (122, 242, 182) if is_confirmed else PALETTE["border_gold"]
        pygame.draw.polygon(surf, outer_col, pts, width=2)

        in_off = 5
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
        pygame.draw.polygon(surf, (*accent_rgb, 125), inner_pts, width=1)

        # Top-right & bottom-right micro ornament pips
        draw_diamond_pip(surf, pad + w - 13, pad + 13, radius=4, fill=accent_rgb, border=outer_col, active=True)
        pygame.draw.line(
            surf,
            (*outer_col[:3], 185),
            (pad + w - 36, pad + h - 4),
            (pad + w - c_br - 2, pad + h - 4),
            width=2,
        )

        return self._unit_chassis_cache.store(key, surf)

    def _get_cached_unit_medallion(
        self,
        actor: StageActor,
        size: int,
        accent_rgb: Tuple[int, int, int],
    ) -> pygame.Surface:
        p_path = str(actor.portrait_path or "")
        key = (actor.actor_id, p_path, size)
        cached = self._unit_portrait_cache.fetch(key)
        if cached is not None:
            return cached

        med = pygame.Surface((size, size), pygame.SRCALPHA)
        cut = 13
        pts = [
            (cut, 0), (size - cut, 0), (size, cut), (size, size - cut),
            (size - cut, size), (cut, size), (0, size - cut), (0, cut),
        ]
        pygame.draw.polygon(med, (16, 20, 32, 252), pts)

        content = pygame.Surface((size, size), pygame.SRCALPHA)
        portrait = AssetCache.get_fitted(p_path, size, size) if p_path else None
        if portrait is not None:
            content.blit(portrait, (0, 0))
            vignette = pygame.Surface((size, 24), pygame.SRCALPHA)
            vignette.fill((10, 12, 20, 160))
            content.blit(vignette, (0, size - 24))
        else:
            cx, cy = size // 2, size // 2
            pygame.draw.circle(content, (*accent_rgb, 76), (cx, cy), size // 3)
            draw_four_point_star(
                content, cx, cy - 3, outer_r=21.0, inner_r=6.8,
                fill=accent_rgb, border=(255, 244, 198),
            )
            initials = "".join(part[0] for part in actor.name.split()[:2]).upper() or "OP"
            init_s = RenderCache.text(initials, size=13, color=(255, 248, 224), bold=True)
            content.blit(init_s, (cx - init_s.get_width() // 2, cy - init_s.get_height() // 2 - 2))

        mask = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255, 255), pts)
        content.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        med.blit(content, (0, 0))

        pygame.draw.polygon(med, PALETTE["border_gold"], pts, width=2)
        inner_pts = [
            (cut + 1, 3), (size - cut - 1, 3), (size - 3, cut + 1), (size - 3, size - cut - 1),
            (size - cut - 1, size - 3), (cut + 1, size - 3), (3, size - cut - 1), (3, cut + 1),
        ]
        pygame.draw.polygon(med, (*accent_rgb, 120), inner_pts, width=1)
        return self._unit_portrait_cache.store(key, med)

    def _get_white_px(self) -> pygame.Surface:
        if self._white_px_surf is None:
            s = pygame.Surface((2, 2), pygame.SRCALPHA)
            s.fill((255, 255, 255, 255))
            self._white_px_surf = s
        return self._white_px_surf

    def _get_skew_caps(self, h: int, skew: int) -> Tuple[pygame.Surface, pygame.Surface]:
        """Dua tekstur segitiga ujung miring (kiri & kanan) untuk 3-slice bar anti-distorsi."""
        key = (h, skew)
        cached = self._skew_cap_cache.fetch(key)
        if cached is not None:
            return cached
        left_cap = pygame.Surface((skew, h), pygame.SRCALPHA)
        pygame.draw.polygon(left_cap, (255, 255, 255, 255), [(skew, 0), (skew, h), (0, h)])

        right_cap = pygame.Surface((skew, h), pygame.SRCALPHA)
        pygame.draw.polygon(right_cap, (255, 255, 255, 255), [(0, 0), (skew, 0), (0, h)])
        return self._skew_cap_cache.store(key, (left_cap, right_cap))

    def _draw_skewed_bar(
        self,
        surf: pygame.Surface,
        gl: Any,
        x0: int,
        y0: int,
        bar_w: int,
        h: int,
        ratio: float,
        fill_col: Tuple[int, int, int],
        skew: int = 7,
        highlight: bool = True,
    ):
        """Render jajar genjang miring presisi (tanpa distorsi sudut saat di-stretch di GPU)."""
        r = max(0.0, min(1.0, float(ratio)))
        if r <= 0.002 or bar_w <= skew + 2:
            return
        fill_w = max(skew + 2, int(bar_w * r))

        if gl is not None:
            tint = (fill_col[0], fill_col[1], fill_col[2], 255)
            left_s, right_s = self._get_skew_caps(h, skew)
            left_tex = gl.surface_to_texture(left_s, cache_key=("unit_skew_cap_l", h, skew))
            right_tex = gl.surface_to_texture(right_s, cache_key=("unit_skew_cap_r", h, skew))
            px_tex = gl.surface_to_texture(self._get_white_px(), cache_key=("unit_white_px",))

            if fill_w >= skew * 2:
                mid_w = fill_w - skew * 2
                gl.draw_texture(left_tex, float(x0), float(y0), float(skew), float(h), tint=tint)
                if mid_w > 0:
                    gl.draw_texture(px_tex, float(x0 + skew), float(y0), float(mid_w), float(h), tint=tint)
                gl.draw_texture(right_tex, float(x0 + fill_w - skew), float(y0), float(skew), float(h), tint=tint)
            else:
                gl.draw_texture(left_tex, float(x0), float(y0), float(skew), float(h), tint=tint)
                gl.draw_texture(right_tex, float(x0 + fill_w - skew), float(y0), float(skew), float(h), tint=tint)

            if highlight and h >= 5 and fill_w > skew + 2:
                hi_col = (
                    min(255, fill_col[0] + 72),
                    min(255, fill_col[1] + 72),
                    min(255, fill_col[2] + 72),
                    255,
                )
                gl.draw_line(
                    (float(x0 + skew), float(y0 + 1)),
                    (float(x0 + fill_w - 1), float(y0 + 1)),
                    hi_col,
                    thickness=1.0,
                )
            return

        pts = [
            (x0 + skew, y0),
            (x0 + fill_w, y0),
            (max(x0, x0 + fill_w - skew), y0 + h),
            (x0, y0 + h),
        ]
        pygame.draw.polygon(surf, fill_col, pts)
        if highlight and h >= 5:
            hi_col = (
                min(255, fill_col[0] + 72),
                min(255, fill_col[1] + 72),
                min(255, fill_col[2] + 72),
            )
            pygame.draw.line(surf, hi_col, (x0 + skew, y0 + 1), (x0 + fill_w - 1, y0 + 1), width=1)

    @staticmethod
    def _draw_chamfered_corners(
        surf: pygame.Surface,
        gl: Any,
        rect: pygame.Rect,
        color: Tuple[int, int, int],
        arm: int = 12,
    ):
        """Aksen sudut chamfered yang mengikuti geometri oktagonal chassis (100% GPU line batch)."""
        c_tl, c_tr, c_br, c_bl = 18, 12, 22, 12
        x0, y0, x1, y1 = rect.x - 3, rect.y - 3, rect.right + 3, rect.bottom + 3
        corners = [
            # Top-Left
            [(x0, y0 + c_tl + arm), (x0, y0 + c_tl), (x0 + c_tl, y0), (x0 + c_tl + arm, y0)],
            # Top-Right
            [(x1 - c_tr - arm, y0), (x1 - c_tr, y0), (x1, y0 + c_tr), (x1, y0 + c_tr + arm)],
            # Bottom-Right
            [(x1, y1 - c_br - arm), (x1, y1 - c_br), (x1 - c_br, y1), (x1 - c_br - arm, y1)],
            # Bottom-Left
            [(x0 + c_bl + arm, y1), (x0 + c_bl, y1), (x0, y1 - c_bl), (x0, y1 - c_bl - arm)],
        ]
        if gl is not None:
            rgba = (color[0], color[1], color[2], 245)
            for poly in corners:
                for i in range(len(poly) - 1):
                    gl.draw_line(
                        (float(poly[i][0]), float(poly[i][1])),
                        (float(poly[i + 1][0]), float(poly[i + 1][1])),
                        rgba,
                        thickness=2.0,
                    )
        else:
            for poly in corners:
                pygame.draw.lines(surf, color, False, poly, width=2)

    @staticmethod
    def _draw_gpu_diamond(
        surf: pygame.Surface,
        gl: Any,
        cx: int,
        cy: int,
        radius: int,
        fill: Tuple[int, int, int],
        border: Tuple[int, int, int],
    ):
        """Render diamond pip tanpa menyentuh CPU surface saat GL aktif."""
        if gl is not None:
            r = float(radius)
            pts = [
                (float(cx), float(cy) - r),
                (float(cx) + r, float(cy)),
                (float(cx), float(cy) + r),
                (float(cx) - r, float(cy)),
            ]
            bd_rgba = (border[0], border[1], border[2], 255)
            for i in range(4):
                gl.draw_line(pts[i], pts[(i + 1) % 4], bd_rgba, thickness=1.5)
            if r >= 3.0:
                ir = r - 1.8
                in_pts = [
                    (float(cx), float(cy) - ir),
                    (float(cx) + ir, float(cy)),
                    (float(cx), float(cy) + ir),
                    (float(cx) - ir, float(cy)),
                ]
                fl_rgba = (fill[0], fill[1], fill[2], 240)
                for i in range(4):
                    gl.draw_line(in_pts[i], in_pts[(i + 1) % 4], fl_rgba, thickness=2.0)
        else:
            draw_diamond_pip(surf, cx, cy, radius=radius, fill=fill, border=border, active=True)

    # ==========================================================================
    # MAIN DRAW PIPELINE
    # ==========================================================================
    def draw(
        self,
        surf: pygame.Surface,
        unit_rect: pygame.Rect,
        world: WorldConstruct,
        selected_actor: Optional[StageActor],
        mouse: Tuple[int, int],
    ):
        self.unit_panel_rect = unit_rect
        gl = get_gl_renderer()
        prim = self._prim

        now_ticks = pygame.time.get_ticks()
        dt_fallback = max(0.0, min(0.05, (now_ticks - self._hud_last_tick) / 1000.0))
        if dt_fallback > 0.004:
            self.update(dt_fallback)

        t_now = now_ticks / 1000.0
        w, h = unit_rect.width, unit_rect.height
        pad = 12

        if selected_actor is None:
            chassis = self._get_cached_unit_chassis(w, h, (148, 134, 96), is_confirmed=False)
            prim.draw_surface(
                surf, gl, chassis, ("unit_chassis", w, h, (148, 134, 96), False),
                unit_rect.x - pad, unit_rect.y - pad,
            )
            self._draw_chamfered_corners(surf, gl, unit_rect, PALETTE["border_gold"], arm=12)
            prim.draw_star(surf, gl, float(unit_rect.centerx), float(unit_rect.y + 44), 11.0, fill=(64, 58, 44), border=PALETTE["border_gold"])
            prim.draw_text(
                surf, gl, "NO OPERATIVE SELECTED", unit_rect.centerx, unit_rect.y + 68,
                size=14, color=PALETTE["text_muted"], bold=True, align="center",
            )
            prim.draw_text(
                surf, gl, "CLICK ANY UNIT ON STAGE TO INSPECT", unit_rect.centerx, unit_rect.y + 94,
                size=10, color=(156, 146, 118), bold=True, align="center",
            )
            return

        # Hit-Shake & Flash Calculation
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
            amp_p = (4.0 + (self._hud_hit_intensity ** 1.18) * 9.5) * env_hit
            t_hit = self._hud_hit_duration - self._hud_hit_timer
            panel_shake_x = int(
                (math.cos(t_hit * freq_p) * 0.75 + math.sin(t_hit * freq_p * 2.3 + self._hud_hit_phase) * 0.35)
                * amp_p
            )
            panel_shake_y = int(math.sin(t_hit * freq_p * 1.9 + self._hud_hit_phase) * (amp_p * 0.45))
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
            accent_rgb, bar_col, faction_tag = (118, 242, 182), (72, 224, 158), "LOCKED"
        elif selected_actor.faction == "enemy":
            accent_rgb, bar_col, faction_tag = (236, 74, 86), (232, 68, 78), "HOSTILE"
        elif selected_actor.faction == "npc":
            accent_rgb, bar_col, faction_tag = (78, 206, 156), (68, 198, 146), "SUPPORT"
        else:
            accent_rgb, bar_col, faction_tag = (82, 174, 252), (64, 204, 148), "VANGUARD"

        hp_ratio = max(0.0, min(1.0, self._hud_disp_hp / max_hp))
        trail_ratio = max(0.0, min(1.0, self._hud_trail_hp / max_hp))
        is_critical = (cur_hp > 0) and ((cur_hp / max_hp) <= 0.28)
        if is_critical and not is_conf:
            pulse_c = 0.5 + 0.5 * math.sin(t_now * 9.5)
            bar_col = (248, int(58 + 50 * pulse_c), int(64 + 36 * pulse_c))

        # 1. Chassis Oktagonal
        chassis = self._get_cached_unit_chassis(w, h, accent_rgb, is_confirmed=is_conf)
        prim.draw_surface(
            surf, gl, chassis, ("unit_chassis", w, h, accent_rgb, is_conf),
            draw_rect.x - pad, draw_rect.y - pad,
        )

        if hit_flash_ratio > 0.02:
            mask_s = self._get_cached_chassis_mask(w, h)
            if gl is not None:
                prim.draw_surface(
                    surf, gl, mask_s, ("unit_chassis_mask", w, h),
                    draw_rect.x, draw_rect.y, tint=(255, 68, 78, int(104 * hit_flash_ratio)),
                )
            else:
                hit_tint = mask_s.copy()
                hit_tint.fill((255, 68, 78, int(104 * hit_flash_ratio)), special_flags=pygame.BLEND_RGBA_MULT)
                surf.blit(hit_tint, draw_rect.topleft)

        if -0.35 < self._hud_sheen_prog < 1.15:
            step_idx = max(0, min(24, int(round(((self._hud_sheen_prog + 0.35) / 1.50) * 24.0))))
            sheen_layer = self._get_cached_chassis_sheen(w, h, step_idx)
            prim.draw_surface(surf, gl, sheen_layer, ("unit_chassis_sheen", w, h, step_idx), draw_rect.x, draw_rect.y)

        is_hov = unit_rect.collidepoint(mouse)
        bracket_col = (255, 236, 154) if is_hov else ((122, 242, 182) if is_conf else PALETTE["accent_gold"])
        self._draw_chamfered_corners(surf, gl, draw_rect, bracket_col, arm=12)

        # 2. Medali Potret & Cincin Astrolabe Berputar (76x76)
        med_size = 76
        med_x, med_y = draw_rect.x + 16, draw_rect.y + 13
        med_cx, med_cy = med_x + med_size // 2, med_y + med_size // 2

        prim.draw_ring(surf, gl, float(med_cx), float(med_cy), 42.0, (*accent_rgb, 64), width=1)
        ring_ang = t_now * 0.90
        for k in range(4):
            ang = ring_ang + k * (math.pi * 0.5)
            px = med_cx + math.cos(ang) * 42.0
            py = med_cy + math.sin(ang) * 42.0
            if k % 2 == 0:
                prim.draw_star(surf, gl, px, py, 4.0, fill=(255, 244, 198), border=accent_rgb)
            else:
                prim.draw_disc(surf, gl, px, py, 2.2, (*accent_rgb, 210))

        med_surf = self._get_cached_unit_medallion(selected_actor, med_size, accent_rgb)
        prim.draw_surface(
            surf, gl, med_surf,
            ("unit_medallion", selected_actor.actor_id, str(selected_actor.portrait_path or ""), med_size),
            med_x, med_y,
        )

        # Lencana Angka Romawi Arcana di bawah medali
        roman, arcana_name = resolve_arcana(selected_actor)
        rom_s = RenderCache.text(roman, size=10, color=PALETTE["accent_gold"], bold=True)
        rom_w = max(32, rom_s.get_width() + 14)
        rom_rect = pygame.Rect(med_cx - rom_w // 2, med_y + med_size - 11, rom_w, 16)
        rom_box = RenderCache.box(rom_w, 16, (14, 17, 28, 250), border=PALETTE["border_gold"], border_w=1, radius=4)
        prim.draw_surface(surf, gl, rom_box, ("unit_rom_box", rom_w, 16), rom_rect.x, rom_rect.y)
        prim.draw_text(
            surf, gl, roman, rom_rect.centerx, rom_rect.centery,
            size=10, color=PALETTE["accent_gold"], bold=True, align="center", v_center=True,
        )

        if is_conf:
            bx, by = float(med_x + med_size - 4), float(med_y + 6)
            prim.draw_disc(surf, gl, bx, by, 10.5, (18, 56, 44, 255))
            prim.draw_ring(surf, gl, bx, by, 10.5, (122, 242, 182, 255), width=2)
            prim.draw_text(surf, gl, "OK", int(bx), int(by), size=8, color=(216, 255, 236), bold=True, align="center", v_center=True)

        # 3. Header Identitas, Squad Readiness Pips & Status Pill (dengan Ikon Vektor Asli)
        info_x = med_x + med_size + 14
        info_w = w - (info_x - draw_rect.x) - 16

        prim.draw_text(
            surf, gl, f"ARCANA {roman} // {faction_tag}", info_x, draw_rect.y + 13,
            size=9, color=accent_rgb, bold=True, max_width=info_w - 68,
        )

        if world.mode == "combat" and selected_actor.faction == "player":
            ally_count = 0
            for a in world.actors:
                if a.faction == "player" and getattr(a, "hp", 1) > 0:
                    ally_count += 1
            if ally_count > 0:
                pip_spacing = 12
                start_px = draw_rect.right - 36 - (ally_count - 1) * pip_spacing
                pip_py = draw_rect.y + 18
                idx_a = 0
                for ally in world.actors:
                    if ally.faction != "player" or getattr(ally, "hp", 1) <= 0:
                        continue
                    ally_conf = self.mechanic.is_actor_confirmed(ally)
                    ally_sel = ally.actor_id == selected_actor.actor_id
                    if ally_conf:
                        p_fill, p_bd = (118, 242, 182), (224, 255, 240)
                    elif ally_sel:
                        p_fill, p_bd = PALETTE["accent_gold"], (255, 250, 224)
                    else:
                        p_fill, p_bd = (32, 38, 52), (118, 128, 152)
                    self._draw_gpu_diamond(
                        surf, gl, start_px + idx_a * pip_spacing, pip_py,
                        radius=5 if ally_sel else 3, fill=p_fill, border=p_bd,
                    )
                    idx_a += 1

        prim.draw_text(surf, gl, selected_actor.name, info_x + 1, draw_rect.y + 28, size=18, color=(6, 8, 14), bold=True, max_width=info_w)
        prim.draw_text(surf, gl, selected_actor.name, info_x, draw_rect.y + 27, size=18, color=PALETTE["text_primary"], bold=True, max_width=info_w)

        ts = self.mechanic.state.target_selection
        pill_rect = pygame.Rect(info_x, draw_rect.y + 53, info_w, 22)
        if cur_hp <= 0:
            pill_bg, pill_bd, pill_fg, pill_lbl, badge_mode = (42, 18, 24, 244), (212, 76, 86), (255, 148, 156), "INCAPACITATED (0 HP)", "crit"
        elif is_conf and confirmed_act is not None:
            pill_bg, pill_bd, pill_fg, pill_lbl, badge_mode = (20, 64, 50, 244), (118, 242, 182), (208, 255, 232), f"QUEUED: {confirmed_act.card.name.upper()}", "lock"
        elif ts.is_selecting and ts.source_actor_id == selected_actor.actor_id:
            pill_bg, pill_bd, pill_fg, pill_lbl, badge_mode = (62, 40, 16, 244), (255, 214, 96), (255, 240, 182), "TARGETING ON STAGE...", "target"
        else:
            pill_bg, pill_bd, pill_fg, pill_lbl, badge_mode = (18, 22, 34, 238), (156, 128, 70), PALETTE["accent_gold"], arcana_name, "arcana"

        pill_box = RenderCache.box(info_w, 22, pill_bg, border=pill_bd, border_w=1, radius=5)
        prim.draw_surface(surf, gl, pill_box, ("unit_status_pill", info_w, 22, pill_bg, tuple(pill_bd[:3])), pill_rect.x, pill_rect.y)

        # Vektor ikon di sisi kiri status pill (pengganti Unicode agar anti-tofu)
        b_cx, b_cy = float(pill_rect.x + 12), float(pill_rect.centery)
        if badge_mode == "target":
            prim.draw_ring(surf, gl, b_cx, b_cy, 4.5, pill_fg, width=1)
            prim.draw_disc(surf, gl, b_cx, b_cy, 1.8, pill_fg)
        elif badge_mode == "crit":
            prim.draw_disc(surf, gl, b_cx, b_cy, 3.6, pill_fg)
        else:
            prim.draw_star(surf, gl, b_cx, b_cy, outer_r=4.6, fill=pill_fg, border=pill_bd)

        prim.draw_text(
            surf, gl, pill_lbl, pill_rect.x + 22, pill_rect.centery,
            size=10, color=pill_fg, bold=True, max_width=info_w - 28, v_center=True,
        )

        # 4. Vitality & Arcane Shield Gauge (3-Slice Anti-Distorsi + 10-Segment Divider)
        bar_x = draw_rect.x + 16
        bar_w = w - 32
        vit_y = draw_rect.y + 96

        prim.draw_text(surf, gl, "VITALITY", bar_x + 2, vit_y + 1, size=9, color=(204, 184, 136), bold=True)

        hp_col = (255, 118, 124) if is_critical else PALETTE["text_primary"]
        hp_bounds = prim.draw_text(
            surf, gl, f"{cur_hp} / {max_hp}", bar_x + bar_w, vit_y - 2,
            size=12, color=hp_col, bold=True, align="right",
        )
        if cur_guard > 0:
            prim.draw_text(
                surf, gl, f"+{cur_guard} SHD", hp_bounds.left - 10, vit_y,
                size=10, color=(122, 228, 255), bold=True, align="right",
            )

        gx, gy, gh, skew = bar_x, draw_rect.y + 113, 14, 7
        track_pts = [(gx + skew, gy), (gx + bar_w, gy), (gx + bar_w - skew, gy + gh), (gx, gy + gh)]

        # Track background pakai 3-slice agar sudut kiri/kanan presisi sejajar dengan border
        self._draw_skewed_bar(surf, gl, gx, gy, bar_w, gh, 1.0, (16, 20, 30), skew=skew, highlight=False)

        if trail_ratio > hp_ratio + 0.004:
            self._draw_skewed_bar(surf, gl, gx, gy, bar_w, gh, trail_ratio, (255, 214, 138), skew=skew, highlight=False)

        self._draw_skewed_bar(surf, gl, gx, gy, bar_w, gh, hp_ratio, bar_col, skew=skew, highlight=True)

        if self._hud_disp_guard > 0.1:
            guard_ratio = min(1.0, self._hud_disp_guard / max_hp)
            self._draw_skewed_bar(surf, gl, gx, gy + gh - 5, bar_w, 5, guard_ratio, (96, 218, 255), skew=3, highlight=True)

        gauge_border = (122, 228, 255) if cur_guard > 0 else (192, 156, 80)
        if gl is not None:
            for seg in range(1, 10):
                tx_top = float(gx + skew + (bar_w - skew) * (seg / 10.0))
                line_a = 235 if seg == 5 else 140
                gl.draw_line((tx_top, float(gy + 1)), (tx_top - skew, float(gy + gh - 1)), (10, 12, 18, line_a), thickness=1.0)
            bd_rgba = (gauge_border[0], gauge_border[1], gauge_border[2], 255)
            for p_idx in range(4):
                pa, pb = track_pts[p_idx], track_pts[(p_idx + 1) % 4]
                gl.draw_line((float(pa[0]), float(pa[1])), (float(pb[0]), float(pb[1])), bd_rgba, thickness=1.0)
        else:
            for seg in range(1, 10):
                tx_top = int(gx + skew + (bar_w - skew) * (seg / 10.0))
                pygame.draw.line(surf, (10, 12, 18), (tx_top, gy + 1), (tx_top - skew, gy + gh - 1), width=1)
            pygame.draw.polygon(surf, gauge_border, track_pts, width=1)

        # 5. Tiga Modul Stat Taktis (EN GEN • SHIELD • ARMOR)
        unit_gen = self.mechanic.get_unit_energy_generation(selected_actor)
        chip_y, chip_h, gap = draw_rect.y + 134, 26, 8
        chip_w = (bar_w - gap * 2) // 3

        stat_chips = (
            ("EN", f"+{unit_gen}", PALETTE["accent_gold"], (28, 24, 18), (196, 158, 78), "star"),
            (
                "SHD", str(cur_guard),
                (122, 228, 255) if cur_guard > 0 else PALETTE["text_muted"],
                (16, 30, 42) if cur_guard > 0 else (18, 22, 32),
                (96, 206, 248) if cur_guard > 0 else (76, 86, 108),
                "diamond",
            ),
            (
                "DEF", str(cur_armor),
                (218, 226, 242) if cur_armor > 0 else PALETTE["text_muted"],
                (22, 26, 36),
                (128, 138, 162) if cur_armor > 0 else (76, 86, 108),
                "diamond",
            ),
        )

        for idx_c, (tag_lbl, val_lbl, fg_col, bg_col, bd_col, icon_kind) in enumerate(stat_chips):
            cx_chip = bar_x + idx_c * (chip_w + gap)
            cy_mid = chip_y + chip_h // 2
            chip_box = RenderCache.box(chip_w, chip_h, bg_col, border=bd_col, border_w=1, radius=5)
            prim.draw_surface(surf, gl, chip_box, ("unit_stat_chip", chip_w, chip_h, bg_col, tuple(bd_col[:3])), cx_chip, chip_y)

            icon_x = cx_chip + 13
            if icon_kind == "star":
                prim.draw_star(surf, gl, float(icon_x), float(cy_mid), outer_r=6.2, fill=(255, 244, 198), border=PALETTE["accent_gold"])
            else:
                self._draw_gpu_diamond(surf, gl, icon_x, cy_mid, radius=5, fill=fg_col, border=bd_col)

            prim.draw_text(surf, gl, tag_lbl, cx_chip + 24, cy_mid, size=9, color=(176, 184, 204), bold=True, v_center=True)
            prim.draw_text(surf, gl, val_lbl, cx_chip + chip_w - 9, cy_mid, size=12, color=fg_col, bold=True, align="right", v_center=True)