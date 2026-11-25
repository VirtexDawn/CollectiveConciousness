from __future__ import annotations

import math
import pygame
from typing import Dict, List, Tuple

from ...Factories.UIFactory import PALETTE, RenderCache, draw_corner_brackets
from ...WorldFactories.Camera25D import Camera25D
from ...WorldFactories.WorldConstruct import WorldConstruct
from ..GameMechanic import TurnEconomy


class StageOverlayHUD:
    """HUD panggung 2.5D: nameplate HP/Guard unit, reticle target Bezier, floating combat text, dan trigger eksplorasi."""

    def __init__(self, mechanic: TurnEconomy):
        self.mechanic = mechanic
        self.unit_plate_rects: List[Tuple[str, pygame.Rect]] = []

    @staticmethod
    def _draw_target_selection_line(
        surf: pygame.Surface,
        src_pt: Tuple[int, int],
        dst_pt: Tuple[int, int],
        is_ally_target: bool,
        t_now: float,
    ):
        """Garis bidik taktis berketebalan tinggi dengan lengkungan Bezier, chevron bergerak, dan reticle target."""
        x0, y0 = float(src_pt[0]), float(src_pt[1])
        x2, y2 = float(dst_pt[0]), float(dst_pt[1])
        dx = x2 - x0
        dy = y2 - y0
        dist = math.hypot(dx, dy)
        if dist < 6.0:
            return

        arc_lift = max(38.0, min(115.0, dist * 0.24))
        cx = (x0 + x2) * 0.5
        cy = min(y0, y2) - arc_lift

        segments = 24
        curve_pts: List[Tuple[int, int]] = []
        for s in range(segments + 1):
            u = s / segments
            inv = 1.0 - u
            px = inv * inv * x0 + 2.0 * inv * u * cx + u * u * x2
            py = inv * inv * y0 + 2.0 * inv * u * cy + u * u * y2
            curve_pts.append((int(px), int(py)))

        if is_ally_target:
            glow_col = (44, 198, 148)
            core_col = (206, 255, 232)
            ring_col = (112, 248, 196)
        else:
            glow_col = (232, 62, 56)
            core_col = (255, 238, 136)
            ring_col = (255, 198, 86)

        casing_col = (12, 10, 18)

        pygame.draw.lines(surf, casing_col, False, curve_pts, width=14)
        for pt in curve_pts[1:-1]:
            pygame.draw.circle(surf, casing_col, pt, 6)

        pygame.draw.lines(surf, glow_col, False, curve_pts, width=9)
        for pt in curve_pts[1:-1]:
            pygame.draw.circle(surf, glow_col, pt, 4)

        pygame.draw.lines(surf, core_col, False, curve_pts, width=4)

        for k in range(4):
            u = ((t_now * 1.15) + k * 0.25) % 1.0
            if u < 0.08 or u > 0.90:
                continue
            inv = 1.0 - u
            px = inv * inv * x0 + 2.0 * inv * u * cx + u * u * x2
            py = inv * inv * y0 + 2.0 * inv * u * cy + u * u * y2

            tx = 2.0 * inv * (cx - x0) + 2.0 * u * (x2 - cx)
            ty = 2.0 * inv * (cy - y0) + 2.0 * u * (y2 - cy)
            ang = math.atan2(ty, tx)

            chev_len = 13.0
            spread = 0.56
            tip = (px + math.cos(ang) * 6.0, py + math.sin(ang) * 6.0)
            left_w = (
                tip[0] - math.cos(ang - spread) * chev_len,
                tip[1] - math.sin(ang - spread) * chev_len,
            )
            right_w = (
                tip[0] - math.cos(ang + spread) * chev_len,
                tip[1] - math.sin(ang + spread) * chev_len,
            )
            pygame.draw.polygon(surf, casing_col, [tip, left_w, right_w], width=4)
            pygame.draw.polygon(surf, core_col, [tip, left_w, right_w])

        ix0, iy0 = int(x0), int(y0)
        pygame.draw.circle(surf, casing_col, (ix0, iy0), 13)
        pygame.draw.circle(surf, glow_col, (ix0, iy0), 10)
        pygame.draw.circle(surf, core_col, (ix0, iy0), 5)

        end_ang = math.atan2(y2 - cy, x2 - cx)
        head_len = 22.0
        head_spread = 0.48
        tip_pt = (x2, y2)
        wing_l = (
            x2 - math.cos(end_ang - head_spread) * head_len,
            y2 - math.sin(end_ang - head_spread) * head_len,
        )
        wing_r = (
            x2 - math.cos(end_ang + head_spread) * head_len,
            y2 - math.sin(end_ang + head_spread) * head_len,
        )
        pygame.draw.polygon(surf, casing_col, [tip_pt, wing_l, wing_r], width=5)
        pygame.draw.polygon(surf, glow_col, [tip_pt, wing_l, wing_r])
        pygame.draw.polygon(surf, core_col, [tip_pt, wing_l, wing_r], width=2)

        ix2, iy2 = int(x2), int(y2)
        pulse_r = int(22 + math.sin(t_now * 7.5) * 4.0)
        pygame.draw.circle(surf, casing_col, (ix2, iy2), pulse_r + 3, width=5)
        pygame.draw.circle(surf, ring_col, (ix2, iy2), pulse_r, width=3)
        pygame.draw.circle(surf, core_col, (ix2, iy2), 6)

        cross_in = max(8, pulse_r - 6)
        cross_out = pulse_r + 8
        for c_ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
            p_start = (int(ix2 + math.cos(c_ang) * cross_in), int(iy2 + math.sin(c_ang) * cross_in))
            p_end = (int(ix2 + math.cos(c_ang) * cross_out), int(iy2 + math.sin(c_ang) * cross_out))
            pygame.draw.line(surf, casing_col, p_start, p_end, width=5)
            pygame.draw.line(surf, core_col, p_start, p_end, width=2)

    def draw_stage_unit_plates(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
        camera: Camera25D,
    ):
        self.unit_plate_rects.clear()
        selected_id = world.selected_actor_id
        ts = self.mechanic.state.target_selection
        t_now = pygame.time.get_ticks() / 1000.0
        actor_screen_centers: Dict[str, Tuple[int, int]] = {}
        actor_body_centers: Dict[str, Tuple[int, int]] = {}

        for actor in world.actors:
            if getattr(actor, "is_entering", False):
                continue
            sx, sy, scale = camera.project_to_screen(actor.x, actor.y - 0.08, actor.z, bounds)
            if scale <= 0.1:
                continue
            actor_screen_centers[actor.actor_id] = (int(sx), int(sy - 26))

            bx, by, bscale = camera.project_to_screen(actor.x, actor.y + 0.92, actor.z, bounds)
            if bscale > 0.1:
                actor_body_centers[actor.actor_id] = (int(bx), int(by))
            else:
                actor_body_centers[actor.actor_id] = (int(sx), int(sy - max(28, 52 * scale)))

            is_sel = actor.actor_id == selected_id
            is_conf = self.mechanic.is_actor_confirmed(actor)
            is_valid_target = ts.is_selecting and actor.actor_id in ts.valid_target_ids
            is_chosen_target = ts.is_selecting and actor.actor_id in ts.selected_target_ids

            pw = max(68, int(80 * scale))
            ph = 20
            rx = int(sx - pw // 2)
            ry = int(sy + 4)

            plate_rect = pygame.Rect(rx, ry, pw, ph)
            self.unit_plate_rects.append((actor.actor_id, plate_rect))

            if is_chosen_target:
                border_col = (255, 224, 96)
            elif is_valid_target:
                border_col = (242, 118, 92)
            elif is_sel:
                border_col = PALETTE["border_gold"]
            elif is_conf:
                border_col = (112, 232, 172)
            else:
                border_col = PALETTE["border_subtle"]

            surf.blit(
                RenderCache.box(
                    pw,
                    ph,
                    (14, 18, 26, 225),
                    border=border_col,
                    border_w=2 if is_chosen_target else 1,
                    radius=2,
                ),
                (rx, ry),
            )

            if is_valid_target:
                pulse_pad = int(6 + math.sin(t_now * 7.5) * 3.0) if is_chosen_target else 4
                ret_rect = plate_rect.inflate(pulse_pad * 2, pulse_pad * 2)
                ret_col = (255, 228, 96) if is_chosen_target else (236, 98, 86)
                draw_corner_brackets(
                    surf,
                    ret_rect,
                    ret_col,
                    length=11 if is_chosen_target else 8,
                    thickness=3 if is_chosen_target else 2,
                )
                if is_chosen_target:
                    tag_s = RenderCache.text("TARGET", size=11, color=(255, 236, 128), bold=True)
                    tag_sh = RenderCache.text("TARGET", size=11, color=(12, 10, 18), bold=True)
                    tx_lbl = ret_rect.centerx - tag_s.get_width() // 2
                    ty_lbl = ret_rect.y - tag_s.get_height() - 3
                    surf.blit(tag_sh, (tx_lbl + 1, ty_lbl + 1))
                    surf.blit(tag_s, (tx_lbl, ty_lbl))

            # Di dalam loop `for actor in world.actors:` pada draw_stage_unit_plates():
            if actor.faction == "npc":
                n_s = RenderCache.text(actor.name, size=9, color=PALETTE["accent_green"], bold=True, max_width=pw - 6)
                surf.blit(n_s, (rx + (pw - n_s.get_width()) // 2, ry + 4))
                continue

            if actor.hp <= 0:
                ko_col = (146, 152, 168) if actor.faction == "player" else (232, 82, 92)
                ko_lbl = "KO • 0 HP" if actor.faction == "player" else "DEFEATED"
                ko_s = RenderCache.text(ko_lbl, size=9, color=ko_col, bold=True)
                surf.blit(ko_s, (rx + (pw - ko_s.get_width()) // 2, ry + 4))
                continue

            hp_ratio = max(0.0, min(1.0, actor.hp / max(1, actor.max_hp)))
            bar_col = PALETTE["accent_green"] if actor.faction == "player" else PALETTE["accent_red"]
            fill_w = max(2, int((pw - 4) * hp_ratio))
            pygame.draw.rect(surf, bar_col, (rx + 2, ry + ph - 5, fill_w, 3))

            guard_val = max(0, int(getattr(actor, "guard", 0)))
            if guard_val > 0:
                label_txt = f"{actor.hp}+{guard_val} ✓" if is_conf else f"{actor.hp} (+{guard_val})"
            else:
                label_txt = f"{actor.hp} HP ✓" if is_conf else f"{actor.hp} HP"
            txt_col = (164, 248, 206) if is_conf else PALETTE["text_primary"]
            hp_s = RenderCache.text(label_txt, size=9, color=txt_col, bold=True)
            surf.blit(hp_s, (rx + (pw - hp_s.get_width()) // 2, ry + 2))

        if ts.is_selecting and ts.source_actor_id in actor_body_centers:
            src_pt = actor_body_centers[ts.source_actor_id]
            is_ally_scope = ts.target_scope in ("ALLY", "ALL_ALLIES")
            for tid in ts.selected_target_ids:
                dst_pt = actor_body_centers.get(tid)
                if dst_pt is not None:
                    self._draw_target_selection_line(
                        surf,
                        src_pt=src_pt,
                        dst_pt=dst_pt,
                        is_ally_target=is_ally_scope,
                        t_now=t_now,
                    )

        for ev in self.mechanic.state.feedback_events:
            anchor = actor_screen_centers.get(ev.target_actor_id)
            if anchor is None:
                continue
            prog = min(1.0, ev.elapsed / max(0.01, ev.ttl))
            float_y = int(anchor[1] - 18 - prog * 46)
            alpha = int(255 * (1.0 - (prog ** 1.8)))
            if alpha <= 8:
                continue

            if ev.event_type == "heal":
                col = (112, 246, 178)
            elif ev.event_type == "guard":
                col = (128, 204, 255)
            elif ev.event_type == "ko":
                col = (255, 218, 96)
            else:
                col = (255, 108, 114)

            txt_s = RenderCache.text(ev.label, size=16 if ev.event_type != "ko" else 18, color=col, bold=True)
            sh_s = RenderCache.text(ev.label, size=16 if ev.event_type != "ko" else 18, color=(12, 14, 20), bold=True)
            txt_s.set_alpha(alpha)
            sh_s.set_alpha(alpha)
            tx = anchor[0] - txt_s.get_width() // 2
            surf.blit(sh_s, (tx + 1, float_y + 1))
            surf.blit(txt_s, (tx, float_y))

        active_trig = world.get_active_trigger()
        if world.mode == "exploration" and active_trig is not None:
            tx, ty, _ = camera.project_to_screen(active_trig.x, active_trig.y + 2.2, active_trig.z, bounds)
            lbl = RenderCache.text(f"[F]  {active_trig.label}", size=11, color=PALETTE["accent_gold"], bold=True)
            bw = lbl.get_width() + 24
            bh = 28
            bx, by = int(tx - bw // 2), int(ty - bh)
            surf.blit(
                RenderCache.box(bw, bh, PALETTE["glass_dark"], border=PALETTE["border_gold"], border_w=1, radius=3),
                (bx, by),
            )
            surf.blit(lbl, (bx + 12, by + 6))