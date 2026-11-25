from __future__ import annotations

import math
import random
import pygame
from typing import Any, Dict, List, Optional, Tuple

from ...Factories.UIFactory import AssetCache, RenderCache, draw_corner_brackets
from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct


class CombatCutinHUD:
    """Efek sinematik transisi combat: pecahan kaca OnCombatEnter dan banner peringatan Ace Ambush."""

    def __init__(self):
        self._cutin_cache_key: Optional[Tuple[Any, ...]] = None
        self._cutin_shards: List[Dict[str, Any]] = []
        self._cutin_splinters: List[Dict[str, Any]] = []
        self._cutin_cracks_surf: Optional[pygame.Surface] = None
        self._cutin_bg_surf: Optional[pygame.Surface] = None
        self._cutin_flash_surf: Optional[pygame.Surface] = None
        self._cutin_epicenter: Tuple[float, float] = (0.0, 0.0)
        self._ace_emblem_cache: Dict[int, pygame.Surface] = {}

    @staticmethod
    def _draw_card_suit(
        surf: pygame.Surface,
        suit: str,
        cx: float,
        cy: float,
        radius: float,
        color: Tuple[int, int, int],
    ):
        r = float(radius)
        if suit == "diamond":
            pts = [
                (cx, cy - r),
                (cx + r * 0.72, cy),
                (cx, cy + r),
                (cx - r * 0.72, cy),
            ]
            pygame.draw.polygon(surf, color, pts)
        elif suit == "heart":
            lobe_r = max(2, int(r * 0.42))
            pygame.draw.circle(surf, color, (int(cx - r * 0.36), int(cy - r * 0.22)), lobe_r)
            pygame.draw.circle(surf, color, (int(cx + r * 0.36), int(cy - r * 0.22)), lobe_r)
            pts = [
                (cx - r * 0.76, cy - r * 0.08),
                (cx + r * 0.76, cy - r * 0.08),
                (cx, cy + r * 0.84),
            ]
            pygame.draw.polygon(surf, color, pts)
        elif suit == "spade":
            lobe_r = max(2, int(r * 0.38))
            pygame.draw.circle(surf, color, (int(cx - r * 0.34), int(cy + r * 0.14)), lobe_r)
            pygame.draw.circle(surf, color, (int(cx + r * 0.34), int(cy + r * 0.14)), lobe_r)
            top_pts = [
                (cx, cy - r * 0.86),
                (cx + r * 0.72, cy + r * 0.06),
                (cx - r * 0.72, cy + r * 0.06),
            ]
            pygame.draw.polygon(surf, color, top_pts)
            stem_pts = [
                (cx, cy + r * 0.18),
                (cx + r * 0.28, cy + r * 0.86),
                (cx - r * 0.28, cy + r * 0.86),
            ]
            pygame.draw.polygon(surf, color, stem_pts)
        elif suit == "club":
            lobe_r = max(2, int(r * 0.34))
            pygame.draw.circle(surf, color, (int(cx), int(cy - r * 0.36)), lobe_r)
            pygame.draw.circle(surf, color, (int(cx - r * 0.38), int(cy + r * 0.12)), lobe_r)
            pygame.draw.circle(surf, color, (int(cx + r * 0.38), int(cy + r * 0.12)), lobe_r)
            pygame.draw.circle(surf, color, (int(cx), int(cy + r * 0.02)), max(2, int(r * 0.22)))
            stem_pts = [
                (cx, cy + r * 0.14),
                (cx + r * 0.28, cy + r * 0.86),
                (cx - r * 0.28, cy + r * 0.86),
            ]
            pygame.draw.polygon(surf, color, stem_pts)

    def _build_ace_crest_card(
        self,
        w: int,
        h: int,
        suit: str,
        bg_col: Tuple[int, int, int, int],
        border_col: Tuple[int, int, int],
        pip_col: Tuple[int, int, int],
        is_target: bool = False,
    ) -> pygame.Surface:
        card = pygame.Surface((w, h), pygame.SRCALPHA)
        rect = pygame.Rect(2, 2, w - 4, h - 4)
        pygame.draw.rect(card, bg_col, rect, border_radius=6)
        pygame.draw.rect(card, border_col, rect, width=2, border_radius=6)
        inner = rect.inflate(-6, -6)
        pygame.draw.rect(card, (*border_col, 115), inner, width=1, border_radius=4)

        a_top = RenderCache.text("A", size=max(11, int(w * 0.22)), color=pip_col, bold=True)
        card.blit(a_top, (7, 5))
        a_bot = pygame.transform.rotate(a_top, 180)
        card.blit(a_bot, (w - a_bot.get_width() - 7, h - a_bot.get_height() - 5))

        self._draw_card_suit(card, suit, w * 0.5, h * 0.5, radius=min(w, h) * 0.24, color=pip_col)

        if is_target:
            pygame.draw.circle(card, (255, 224, 128, 135), (w // 2, h // 2), int(min(w, h) * 0.36), width=1)
        return card

    def _get_cached_ace_ambush_emblem(self, size: int) -> pygame.Surface:
        cached = self._ace_emblem_cache.get(size)
        if cached is not None:
            return cached

        emblem = pygame.Surface((size, size), pygame.SRCALPHA)
        cx = cy = size * 0.5
        outer_r = size * 0.43
        inner_r = size * 0.35

        pygame.draw.circle(emblem, (18, 12, 16, 185), (int(cx), int(cy)), int(outer_r))
        pygame.draw.circle(emblem, (196, 36, 46, 235), (int(cx), int(cy)), int(outer_r), width=max(4, int(size * 0.028)))
        pygame.draw.circle(emblem, (245, 198, 108, 175), (int(cx), int(cy)), int(inner_r), width=2)

        for deg in range(0, 360, 15):
            rad = math.radians(deg)
            r1 = outer_r - (size * 0.036 if deg % 45 == 0 else size * 0.020)
            r2 = outer_r - 3
            p1 = (cx + math.cos(rad) * r1, cy + math.sin(rad) * r1)
            p2 = (cx + math.cos(rad) * r2, cy + math.sin(rad) * r2)
            col = (255, 214, 126, 210) if deg % 45 == 0 else (225, 76, 82, 145)
            pygame.draw.line(emblem, col, p1, p2, width=2 if deg % 45 == 0 else 1)

        ambushers = [
            (270.0, "spade", (215, 234, 255), (132, 184, 245)),
            (150.0, "heart", (255, 92, 108), (242, 116, 126)),
            (30.0, "club", (236, 222, 186), (226, 192, 118)),
        ]
        orbit_r = size * 0.255
        amb_w = max(44, int(size * 0.175))
        amb_h = max(62, int(size * 0.245))

        for deg, suit, pip_col, b_col in ambushers:
            rad = math.radians(deg)
            ax = cx + math.cos(rad) * orbit_r
            ay = cy + math.sin(rad) * orbit_r

            tx = cx + math.cos(rad) * (size * 0.11)
            ty = cy + math.sin(rad) * (size * 0.11)
            pygame.draw.line(emblem, (245, 68, 78, 210), (ax, ay), (tx, ty), width=2)

            arrow_ang = rad + math.pi
            a_len = size * 0.034
            p_left = (
                tx - math.cos(arrow_ang - 0.45) * a_len,
                ty - math.sin(arrow_ang - 0.45) * a_len,
            )
            p_right = (
                tx - math.cos(arrow_ang + 0.45) * a_len,
                ty - math.sin(arrow_ang + 0.45) * a_len,
            )
            pygame.draw.polygon(emblem, (255, 206, 118, 245), [(tx, ty), p_left, p_right])

            raw_card = self._build_ace_crest_card(
                amb_w,
                amb_h,
                suit=suit,
                bg_col=(18, 20, 30, 244),
                border_col=b_col,
                pip_col=pip_col,
                is_target=False,
            )
            rot_angle = -(deg + 90.0)
            rot_card = pygame.transform.rotozoom(raw_card, rot_angle, 1.0)
            emblem.blit(rot_card, rot_card.get_rect(center=(int(ax), int(ay))).topleft)

        center_w = max(52, int(size * 0.205))
        center_h = max(72, int(size * 0.285))
        diamond_card = self._build_ace_crest_card(
            center_w,
            center_h,
            suit="diamond",
            bg_col=(34, 16, 22, 250),
            border_col=(255, 222, 120),
            pip_col=(255, 92, 92),
            is_target=True,
        )
        emblem.blit(diamond_card, diamond_card.get_rect(center=(int(cx), int(cy))).topleft)

        self._ace_emblem_cache[size] = emblem
        return emblem

    @staticmethod
    def _draw_hazard_chevron_strip(
        surf: pygame.Surface,
        rect: pygame.Rect,
        scroll_px: float,
        color: Tuple[int, int, int, int],
        stripe_w: int = 16,
    ):
        if rect.width <= 4 or rect.height <= 2:
            return
        strip = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        period = stripe_w * 2
        offset = int(scroll_px) % period
        h = rect.height
        for x in range(-period - h, rect.width + period, period):
            sx = x + offset
            pts = [
                (sx, h),
                (sx + h, 0),
                (sx + h + stripe_w, 0),
                (sx + stripe_w, h),
            ]
            pygame.draw.polygon(strip, color, pts)
        surf.blit(strip, rect.topleft)

    def draw_encounter_caution_banner(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
        elapsed: float,
        duration: float = 2.45,
    ):
        if elapsed >= duration:
            return

        sw, sh = bounds
        u = max(0.0, min(1.0, elapsed / max(0.01, duration)))

        if u < 0.14:
            in_t = u / 0.14
            ease = 1.0 - ((1.0 - in_t) ** 3)
            alpha_mult = ease
            slam_scale = 1.28 - 0.28 * ease
            bar_expand = ease
            impact_flash = 1.0 - in_t
        elif u < 0.82:
            alpha_mult = 1.0
            slam_scale = 1.0
            bar_expand = 1.0
            impact_flash = 0.0
        else:
            out_t = (u - 0.82) / 0.18
            ease_out = 1.0 - (out_t ** 1.8)
            alpha_mult = ease_out
            slam_scale = 1.0 + 0.08 * out_t
            bar_expand = ease_out
            impact_flash = 0.0

        lb_h = int(sh * 0.135 * bar_expand)
        if lb_h > 2:
            lb_alpha = int(224 * alpha_mult)
            top_lb = RenderCache.box(sw, lb_h, (8, 9, 14, lb_alpha), radius=0)
            bot_lb = RenderCache.box(sw, lb_h, (8, 9, 14, lb_alpha), radius=0)
            surf.blit(top_lb, (0, 0))
            surf.blit(bot_lb, (0, sh - lb_h))
            line_col = (232, 184, 92, int(195 * alpha_mult))
            pygame.draw.line(surf, line_col, (0, lb_h), (sw, lb_h), 2)
            pygame.draw.line(surf, line_col, (0, sh - lb_h), (sw, sh - lb_h), 2)

        emblem_sz = max(220, int(min(sw, sh) * 0.46))
        emblem_surf = self._get_cached_ace_ambush_emblem(emblem_sz)
        rot_deg = math.sin(elapsed * 2.2) * 5.5
        pulse_s = slam_scale * (1.0 + 0.025 * math.sin(elapsed * 8.5))
        draw_emblem = pygame.transform.rotozoom(emblem_surf, rot_deg, pulse_s)
        draw_emblem.set_alpha(int(240 * alpha_mult))
        surf.blit(draw_emblem, draw_emblem.get_rect(center=(sw // 2, sh // 2)).topleft)

        if u < 0.34:
            ring_u = u / 0.34
            ring_r = int(48 + (1.0 - (1.0 - ring_u) ** 2.2) * min(sw, sh) * 0.38)
            ring_a = int(210 * (1.0 - ring_u))
            if ring_a > 6:
                ring_layer = pygame.Surface((ring_r * 2 + 8, ring_r * 2 + 8), pygame.SRCALPHA)
                pygame.draw.circle(
                    ring_layer,
                    (255, 206, 92, ring_a),
                    (ring_r + 4, ring_r + 4),
                    ring_r,
                    width=4,
                )
                surf.blit(ring_layer, (sw // 2 - ring_r - 4, sh // 2 - ring_r - 4))

        frame_w = max(80, int(sw * 0.82 * max(0.20, bar_expand)))
        frame_h = 138
        fx = (sw - frame_w) // 2
        fy = (sh - frame_h) // 2
        frame_rect = pygame.Rect(fx, fy, frame_w, frame_h)

        ribbon_layer = pygame.Surface((sw, frame_h + 18), pygame.SRCALPHA)
        ribbon_layer.fill((18, 10, 14, int(148 * alpha_mult)))
        pygame.draw.line(ribbon_layer, (235, 66, 78, int(185 * alpha_mult)), (0, 2), (sw, 2), width=2)
        pygame.draw.line(ribbon_layer, (235, 66, 78, int(185 * alpha_mult)), (0, frame_h + 15), (sw, frame_h + 15), width=2)
        surf.blit(ribbon_layer, (0, fy - 9))

        glass_a = int(196 * alpha_mult)
        surf.blit(RenderCache.box(frame_w, frame_h, (12, 14, 22, glass_a), radius=0), frame_rect.topleft)

        chev_col = (244, 196, 68, int(165 * alpha_mult))
        self._draw_hazard_chevron_strip(
            surf,
            pygame.Rect(fx + 2, fy + 2, frame_w - 4, 8),
            scroll_px=elapsed * 85.0,
            color=chev_col,
            stripe_w=14,
        )
        self._draw_hazard_chevron_strip(
            surf,
            pygame.Rect(fx + 2, fy + frame_h - 10, frame_w - 4, 8),
            scroll_px=-elapsed * 85.0,
            color=chev_col,
            stripe_w=14,
        )

        sweep_u = (elapsed * 1.15) % 1.4
        if sweep_u <= 1.0 and frame_w > 40:
            sweep_layer = pygame.Surface((frame_w, frame_h), pygame.SRCALPHA)
            sx = int(-80 + sweep_u * (frame_w + 160))
            pygame.draw.polygon(
                sweep_layer,
                (255, 244, 198, int(46 * alpha_mult)),
                [(sx, 0), (sx + 48, 0), (sx + 12, frame_h), (sx - 36, frame_h)],
            )
            surf.blit(sweep_layer, frame_rect.topleft)

        outer_col = (255, 214, 118, int(240 * alpha_mult))
        inner_col = (235, 72, 82, int(175 * alpha_mult))
        border_layer = pygame.Surface((frame_w, frame_h), pygame.SRCALPHA)
        pygame.draw.rect(border_layer, outer_col, (0, 0, frame_w, frame_h), width=2)
        if frame_w > 18 and frame_h > 18:
            pygame.draw.rect(border_layer, inner_col, (5, 5, frame_w - 10, frame_h - 10), width=1)
        surf.blit(border_layer, frame_rect.topleft)
        draw_corner_brackets(surf, frame_rect.inflate(10, 10), (255, 214, 118), length=16, thickness=3)

        if bar_expand < 0.50:
            return

        txt_alpha = int(255 * min(1.0, (bar_expand - 0.50) / 0.50) * alpha_mult)
        if txt_alpha <= 8:
            return

        arena_sel = str(world.metadata.get("arena_selection") or "COMBAT ENGAGEMENT").upper()
        top_tag = RenderCache.text(
            f"TACTICAL INTERCEPT  //  {arena_sel}",
            size=12,
            color=(242, 234, 216),
            bold=True,
            max_width=frame_w - 24,
        )
        top_tag.set_alpha(txt_alpha)
        surf.blit(top_tag, (sw // 2 - top_tag.get_width() // 2, fy - top_tag.get_height() - 12))

        blink = 0.65 + 0.35 * math.sin(elapsed * 16.0)
        caut_col = (255, int(218 * blink + 32 * (1.0 - blink)), 74)
        caution_s = RenderCache.text("▲   CAUTION  //  ENGAGEMENT   ▲", size=22, color=caut_col, bold=True)
        caution_glow = RenderCache.text("▲   CAUTION  //  ENGAGEMENT   ▲", size=22, color=(255, 74, 82), bold=True)
        caution_glow.set_alpha(int(txt_alpha * 0.55))
        caution_s.set_alpha(txt_alpha)
        cx_caut = sw // 2 - caution_s.get_width() // 2
        cy_caut = fy + 16
        surf.blit(caution_glow, (cx_caut - 2, cy_caut + 1))
        surf.blit(caution_glow, (cx_caut + 2, cy_caut - 1))
        surf.blit(caution_s, (cx_caut, cy_caut))

        enemies = [a for a in world.actors if a.faction == "enemy"]
        enemy_count = len(enemies)
        lead_enemy = enemies[0].name.upper() if enemies else "HOSTILE VANGUARD"
        main_headline = f'{world.sector_title}  -  "{lead_enemy}"'
        headline_s = RenderCache.text(
            main_headline,
            size=25,
            color=(248, 246, 240),
            bold=True,
            max_width=frame_w - 40,
        )
        headline_sh = RenderCache.text(
            main_headline,
            size=25,
            color=(10, 10, 16),
            bold=True,
            max_width=frame_w - 40,
        )
        headline_s.set_alpha(txt_alpha)
        headline_sh.set_alpha(txt_alpha)
        hx = sw // 2 - headline_s.get_width() // 2
        hy = fy + 51
        surf.blit(headline_sh, (hx + 2, hy + 2))
        surf.blit(headline_s, (hx, hy))

        if enemies:
            counts: Dict[str, int] = {}
            ordered_names: List[str] = []
            for e in enemies:
                if e.name not in counts:
                    counts[e.name] = 0
                    ordered_names.append(e.name)
                counts[e.name] += 1

            roster_parts = [
                f"{nm} x{counts[nm]}" if counts[nm] > 1 else nm
                for nm in ordered_names
            ]
            roster_line = f"HOSTILES ({enemy_count}):  " + "  •  ".join(roster_parts)
        else:
            roster_line = "NO HOSTILE SIGNATURES DETECTED"

        roster_s = RenderCache.text(
            roster_line,
            size=13,
            color=(232, 224, 208),
            bold=True,
            max_width=frame_w - 48,
        )
        roster_s.set_alpha(txt_alpha)
        surf.blit(roster_s, (sw // 2 - roster_s.get_width() // 2, fy + 93))

        if impact_flash > 0.04:
            flash_s = pygame.Surface((sw, sh), pygame.SRCALPHA)
            flash_s.fill((255, 226, 152, int(85 * impact_flash)))
            surf.blit(flash_s, (0, 0))

    @staticmethod
    def _ray_to_screen_border(
        cx: float,
        cy: float,
        angle: float,
        sw: float,
        sh: float,
    ) -> Tuple[float, float]:
        dx = math.cos(angle)
        dy = math.sin(angle)
        t_candidates: List[float] = []
        if abs(dx) > 1e-5:
            t_candidates.append(((sw if dx > 0 else 0.0) - cx) / dx)
        if abs(dy) > 1e-5:
            t_candidates.append(((sh if dy > 0 else 0.0) - cy) / dy)
        t_min = min((t for t in t_candidates if t > 0.0), default=max(sw, sh))
        return (cx + dx * t_min, cy + dy * t_min)

    def _ensure_cutin_shards(self, bounds: Tuple[int, int], world: WorldConstruct):
        sw, sh = bounds
        allies = [a for a in world.actors if a.faction != "enemy"][:6]
        enemies = [a for a in world.actors if a.faction == "enemy"][:6]

        sig = (
            id(world),
            sw,
            sh,
            tuple((a.actor_id, a.faction, a.portrait_path, a.name) for a in allies),
            tuple((e.actor_id, e.faction, e.portrait_path, e.name) for e in enemies),
        )
        if sig == self._cutin_cache_key and self._cutin_shards:
            return
        self._cutin_cache_key = sig
        self._cutin_shards.clear()
        self._cutin_splinters.clear()

        self._cutin_bg_surf = pygame.Surface((sw, sh))
        self._cutin_bg_surf.fill((4, 7, 16))
        self._cutin_flash_surf = pygame.Surface((sw, sh))
        self._cutin_flash_surf.fill((236, 250, 255))

        rng = random.Random()

        cx = sw * rng.uniform(0.43, 0.57)
        cy = sh * rng.uniform(0.43, 0.57)
        self._cutin_epicenter = (cx, cy)

        n_rays = 12
        raw_weights = [rng.uniform(0.42, 1.80) for _ in range(n_rays)]
        total_w = sum(raw_weights)
        start_ang = rng.uniform(0.0, math.tau)
        ray_angles: List[float] = []
        acc_ang = start_ang
        for w in raw_weights:
            ray_angles.append(acc_ang)
            acc_ang += (w / total_w) * math.tau

        ray_paths: List[List[Tuple[float, float]]] = []
        for idx in range(n_rays):
            ang = ray_angles[idx]
            edge_pt = self._ray_to_screen_border(cx, cy, ang, float(sw), float(sh))
            mid_frac = rng.uniform(0.32, 0.66)
            perp_x = -math.sin(ang)
            perp_y = math.cos(ang)
            jag = rng.uniform(-36.0, 36.0)
            mid_pt = (
                cx + (edge_pt[0] - cx) * mid_frac + perp_x * jag,
                cy + (edge_pt[1] - cy) * mid_frac + perp_y * jag,
            )
            ray_paths.append([(cx, cy), mid_pt, edge_pt])

        screen_corners = [
            (0.0, 0.0),
            (float(sw), 0.0),
            (float(sw), float(sh)),
            (0.0, float(sh)),
        ]

        main_polygons: List[List[Tuple[float, float]]] = []
        for i in range(n_rays):
            j = (i + 1) % n_rays
            p_curr = ray_paths[i]
            p_next = ray_paths[j]

            corners_between: List[Tuple[float, Tuple[float, float]]] = []
            a1 = ray_angles[i] % math.tau
            a2 = ray_angles[j] % math.tau
            for corner in screen_corners:
                ca = math.atan2(corner[1] - cy, corner[0] - cx) % math.tau
                in_wedge = (a1 < ca < a2) if a1 < a2 else (ca > a1 or ca < a2)
                if in_wedge:
                    corners_between.append((ca, corner))
            corners_between.sort(key=lambda item: (item[0] - a1) % math.tau)

            main_polygons.append(
                [
                    p_curr[0],
                    p_curr[1],
                    p_curr[2],
                    *[c_pt for _, c_pt in corners_between],
                    p_next[2],
                    p_next[1],
                ]
            )

        combatants: List[Optional[StageActor]] = list(allies) + list(enemies)
        while len(combatants) < n_rays:
            combatants.append(None)
        rng.shuffle(combatants)

        diag_len = math.hypot(sw, sh)

        for i in range(n_rays):
            pts = main_polygons[i]
            actor = combatants[i]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            min_x, max_x = int(min(xs)) - 8, int(max(xs)) + 8
            min_y, max_y = int(min(ys)) - 8, int(max(ys)) + 8
            bw = max(18, max_x - min_x)
            bh = max(18, max_y - min_y)

            local_pts = [(px - min_x, py - min_y) for px, py in pts]
            poly_cx = sum(p[0] for p in local_pts) / len(local_pts)
            poly_cy = sum(p[1] for p in local_pts) / len(local_pts)

            is_enemy = (actor is not None and actor.faction == "enemy") or (
                actor is None and rng.random() < 0.45
            )

            shard_surf = pygame.Surface((bw, bh), pygame.SRCALPHA)
            base_bg = (24, 11, 22, 245) if is_enemy else (9, 18, 36, 245)
            pygame.draw.polygon(shard_surf, base_bg, local_pts)

            if actor is not None:
                content = pygame.Surface((bw, bh), pygame.SRCALPHA)
                portrait = None
                if actor.portrait_path:
                    p_size = max(bw, bh) + 84
                    portrait = AssetCache.get_fitted(actor.portrait_path, p_size, p_size)

                if portrait is not None:
                    px_off = int(poly_cx - portrait.get_width() * 0.5 + rng.uniform(-16, 16))
                    py_off = int(poly_cy - portrait.get_height() * 0.42 + rng.uniform(-12, 12))
                    content.blit(portrait, (px_off, py_off))
                    tint = pygame.Surface((bw, bh), pygame.SRCALPHA)
                    tint.fill((225, 48, 72, 46) if is_enemy else (42, 138, 242, 42))
                    content.blit(tint, (0, 0))
                else:
                    ac = tuple(max(60, min(255, int(c * 255))) for c in actor.accent_color)
                    pygame.draw.circle(content, (*ac, 105), (int(poly_cx), int(poly_cy)), min(bw, bh) // 3)

                mask = pygame.Surface((bw, bh), pygame.SRCALPHA)
                pygame.draw.polygon(mask, (255, 255, 255, 255), local_pts)
                content.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
                shard_surf.blit(content, (0, 0))
            else:
                glass_fill = (84, 24, 42, 175) if is_enemy else (26, 74, 148, 175)
                pygame.draw.polygon(shard_surf, glass_fill, local_pts)

            glint_layer = pygame.Surface((bw, bh), pygame.SRCALPHA)
            gx = int(poly_cx + rng.uniform(-bw * 0.25, bw * 0.25))
            pygame.draw.polygon(
                glint_layer,
                (255, 255, 255, 44),
                [(gx - 22, 0), (gx + 14, 0), (gx - 28, bh), (gx - 64, bh)],
            )
            glint_mask = pygame.Surface((bw, bh), pygame.SRCALPHA)
            pygame.draw.polygon(glint_mask, (255, 255, 255, 255), local_pts)
            glint_layer.blit(glint_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            shard_surf.blit(glint_layer, (0, 0))

            outer_glow = (252, 68, 92, 180) if is_enemy else (48, 168, 255, 180)
            inner_rim = (255, 224, 192, 250) if is_enemy else (196, 246, 255, 250)
            pygame.draw.polygon(shard_surf, outer_glow, local_pts, width=6)
            pygame.draw.polygon(shard_surf, inner_rim, local_pts, width=2)

            scx = sum(xs) / len(xs)
            scy = sum(ys) / len(ys)
            base_ang = math.atan2(scy - cy, scx - cx) + rng.uniform(-0.22, 0.22)
            travel_dist = diag_len * rng.uniform(1.02, 1.46)
            rot_dir = 1.0 if (i % 2 == 0) else -1.0
            max_rot = rot_dir * rng.uniform(22.0, 44.0)

            rot_frames = [
                pygame.transform.rotozoom(
                    shard_surf,
                    (step / 6.0) * max_rot,
                    1.0 + (step / 6.0) * 0.16,
                )
                for step in range(7)
            ]

            self._cutin_shards.append(
                {
                    "surf": shard_surf,
                    "rot_frames": rot_frames,
                    "cx": min_x + bw * 0.5,
                    "cy": min_y + bh * 0.5,
                    "dir_x": math.cos(base_ang),
                    "dir_y": math.sin(base_ang),
                    "travel_dist": travel_dist,
                    "jitter_phase": rng.uniform(0.0, math.tau),
                    "hold_shift_x": math.cos(base_ang) * rng.uniform(6.0, 14.0),
                    "hold_shift_y": math.sin(base_ang) * rng.uniform(6.0, 14.0),
                }
            )

        for _ in range(28):
            s_ang = rng.uniform(0.0, math.tau)
            s_dist = rng.uniform(24.0, min(sw, sh) * 0.44)
            sx = cx + math.cos(s_ang) * s_dist
            sy = cy + math.sin(s_ang) * s_dist
            r_long = rng.uniform(28.0, 74.0)
            r_short = rng.uniform(12.0, 30.0)
            skew = rng.uniform(0.45, 1.25)

            raw_tri = [
                (math.cos(s_ang) * r_long, math.sin(s_ang) * r_long),
                (math.cos(s_ang + skew) * r_short, math.sin(s_ang + skew) * r_short),
                (math.cos(s_ang - skew * 1.15) * r_short, math.sin(s_ang - skew * 1.15) * r_short),
            ]
            pad = int(r_long) + 10
            box_sz = pad * 2
            local_tri = [(px + pad, py + pad) for px, py in raw_tri]

            is_enemy_sp = rng.random() < 0.48
            base_sp = pygame.Surface((box_sz, box_sz), pygame.SRCALPHA)
            pygame.draw.polygon(
                base_sp,
                (112, 28, 48, 220) if is_enemy_sp else (32, 96, 178, 220),
                local_tri,
            )
            pygame.draw.polygon(
                base_sp,
                (255, 224, 196, 250) if is_enemy_sp else (204, 248, 255, 250),
                local_tri,
                width=2,
            )

            rot_dir = 1.0 if rng.random() < 0.5 else -1.0
            rot_frames = [
                pygame.transform.rotozoom(base_sp, rot_dir * step * 24.0, 1.0 + step * 0.04)
                for step in range(8)
            ]

            self._cutin_splinters.append(
                {
                    "frames": rot_frames,
                    "cx": sx,
                    "cy": sy,
                    "dir_x": math.cos(s_ang + rng.uniform(-0.22, 0.22)),
                    "dir_y": math.sin(s_ang + rng.uniform(-0.22, 0.22)),
                    "travel_dist": diag_len * rng.uniform(1.15, 1.72),
                    "jitter_phase": rng.uniform(0.0, math.tau),
                }
            )

        cracks_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
        for idx, path in enumerate(ray_paths):
            pygame.draw.lines(cracks_surf, (82, 196, 255, 135), False, path, width=8)
            pygame.draw.lines(cracks_surf, (255, 252, 244, 248), False, path, width=2)

            mid_pt = path[1]
            branch_ang = ray_angles[idx] + (0.42 if idx % 2 == 0 else -0.42)
            b_len = rng.uniform(75.0, 165.0)
            b_end = (mid_pt[0] + math.cos(branch_ang) * b_len, mid_pt[1] + math.sin(branch_ang) * b_len)
            pygame.draw.line(cracks_surf, (132, 222, 255, 165), mid_pt, b_end, width=2)

        max_r = diag_len * 0.62
        for s_idx in range(44):
            ang = (s_idx / 44.0) * math.tau + rng.uniform(-0.03, 0.03)
            r_in = max_r * rng.uniform(0.56, 0.72)
            p_in = (cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in)
            p_out = (cx + math.cos(ang) * max_r, cy + math.sin(ang) * max_r)
            col = (255, 214, 128, 95) if s_idx % 3 == 0 else (142, 224, 255, 95)
            pygame.draw.line(cracks_surf, col, p_in, p_out, width=2)

        fcx, fcy = int(cx), int(cy)
        for rad, alpha, col in (
            (165, 56, (58, 162, 255)),
            (92, 120, (145, 228, 255)),
            (38, 235, (255, 252, 240)),
        ):
            pygame.draw.circle(cracks_surf, (*col, alpha), (fcx, fcy), rad)
        self._cutin_cracks_surf = cracks_surf

    def draw_combat_enter_cutin(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
        elapsed: float,
        duration: float = 1.15,
    ):
        if elapsed >= duration:
            return

        self._ensure_cutin_shards(bounds, world)
        sw, sh = bounds
        u = max(0.0, min(1.0, elapsed / max(0.01, duration)))
        ecx, ecy = self._cutin_epicenter if self._cutin_epicenter != (0.0, 0.0) else (sw * 0.5, sh * 0.5)

        if u < 0.14:
            snap_t = u / 0.14
            snap_offset = (1.0 - snap_t) * -46.0
            hold_t = 0.0
            burst_t = 0.0
            bg_alpha = 248
        elif u < 0.56:
            snap_offset = 0.0
            hold_t = (u - 0.14) / 0.42
            burst_t = 0.0
            bg_alpha = 242
        else:
            snap_offset = 0.0
            hold_t = 1.0
            burst_t = (u - 0.56) / 0.44
            bg_alpha = max(0, int(((1.0 - burst_t) ** 1.7) * 238))

        if bg_alpha > 4 and self._cutin_bg_surf is not None:
            self._cutin_bg_surf.set_alpha(bg_alpha)
            surf.blit(self._cutin_bg_surf, (0, 0))

        ease_burst = burst_t ** 1.50
        gravity_drop = (burst_t ** 2) * 185.0
        is_holding = burst_t == 0.0
        shard_frame_idx = min(6, int(burst_t * 6.99))

        for shard in self._cutin_shards:
            s_surf: pygame.Surface = shard["rot_frames"][shard_frame_idx]
            if is_holding:
                freq = 64.0 + hold_t * 36.0
                amp = 1.8 + hold_t * 2.8
                vib_x = math.sin(elapsed * freq + shard["jitter_phase"]) * amp
                vib_y = math.cos(elapsed * (freq * 1.1) + shard["jitter_phase"]) * amp
            else:
                vib_x = 0.0
                vib_y = 0.0

            disp = snap_offset + ease_burst * shard["travel_dist"]
            cx_s = shard["cx"] + shard["dir_x"] * disp + shard["hold_shift_x"] * (hold_t ** 1.4) + vib_x
            cy_s = shard["cy"] + shard["dir_y"] * disp + shard["hold_shift_y"] * (hold_t ** 1.4) + gravity_drop + vib_y
            ox = int(cx_s - s_surf.get_width() * 0.5)
            oy = int(cy_s - s_surf.get_height() * 0.5)

            if ox >= sw or oy >= sh or ox + s_surf.get_width() <= 0 or oy + s_surf.get_height() <= 0:
                continue

            surf.blit(s_surf, (ox, oy))

        frame_idx = min(7, int(burst_t * 7.99))
        for sp in self._cutin_splinters:
            sp_surf: pygame.Surface = sp["frames"][frame_idx]
            disp = snap_offset + ease_burst * sp["travel_dist"]
            cx_sp = int(sp["cx"] + sp["dir_x"] * disp)
            cy_sp = int(sp["cy"] + sp["dir_y"] * disp + gravity_drop * 1.25)
            ox = cx_sp - sp_surf.get_width() // 2
            oy = cy_sp - sp_surf.get_height() // 2
            if ox >= sw or oy >= sh or ox + sp_surf.get_width() <= 0 or oy + sp_surf.get_height() <= 0:
                continue
            surf.blit(sp_surf, (ox, oy))

        if self._cutin_cracks_surf is not None and burst_t < 0.34:
            crack_a = int(252 * (1.0 - burst_t / 0.34))
            if crack_a > 6:
                self._cutin_cracks_surf.set_alpha(crack_a)
                surf.blit(self._cutin_cracks_surf, (0, 0))
                self._cutin_cracks_surf.set_alpha(255)

        for trigger_u, span_u, max_r, ring_col in (
            (0.00, 0.30, max(sw, sh) * 0.55, (164, 232, 255)),
            (0.56, 0.38, max(sw, sh) * 0.72, (255, 226, 138)),
        ):
            if trigger_u <= u < trigger_u + span_u:
                su = (u - trigger_u) / span_u
                rad = max(12, int(24 + (1.0 - (1.0 - su) ** 2.2) * max_r))
                alpha = int(230 * (1.0 - su))
                if alpha > 6:
                    sw_layer = pygame.Surface((rad * 2 + 12, rad * 2 + 12), pygame.SRCALPHA)
                    pygame.draw.circle(
                        sw_layer,
                        (*ring_col, alpha),
                        (rad + 6, rad + 6),
                        rad,
                        width=max(2, int(6 * (1.0 - su))),
                    )
                    surf.blit(sw_layer, (int(ecx) - rad - 6, int(ecy) - rad - 6))

        if u < 0.22:
            sl_u = u / 0.22
            sl_alpha = int(245 * (1.0 - sl_u))
            sl_len = max(sw, sh) * (0.45 + 0.75 * (1.0 - (1.0 - sl_u) ** 2))
            ang = math.radians(-26.0)
            dx = math.cos(ang) * sl_len * 0.5
            dy = math.sin(ang) * sl_len * 0.5
            px = -math.sin(ang) * max(3.0, 22.0 * (1.0 - sl_u))
            py = math.cos(ang) * max(3.0, 22.0 * (1.0 - sl_u))
            sl_layer = pygame.Surface((sw, sh), pygame.SRCALPHA)
            pygame.draw.polygon(
                sl_layer,
                (255, 250, 228, sl_alpha),
                [
                    (ecx - dx, ecy - dy),
                    (ecx + px, ecy + py),
                    (ecx + dx, ecy + dy),
                    (ecx - px, ecy - py),
                ],
            )
            surf.blit(sl_layer, (0, 0))

        if self._cutin_flash_surf is not None:
            flash_a = 0
            if u < 0.12:
                flash_a = int((1.0 - u / 0.12) * 225)
            elif 0.56 <= u < 0.68:
                flash_a = int((1.0 - (u - 0.56) / 0.12) * 185)
            if flash_a > 4:
                self._cutin_flash_surf.set_alpha(flash_a)
                surf.blit(self._cutin_flash_surf, (0, 0))