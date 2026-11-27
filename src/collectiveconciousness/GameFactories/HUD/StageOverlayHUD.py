from __future__ import annotations

import math
import pygame
from typing import Any, Dict, List, Optional, Tuple

from ...Factories.UIFactory import (
    PALETTE,
    RenderCache,
    draw_corner_brackets,
    gl_draw_corner_brackets,
    get_gl_renderer,
)
from ...WorldFactories.Camera25D import Camera25D
from ...WorldFactories.WorldConstruct import WorldConstruct
from ..GameMechanic import TurnEconomy


class StageOverlayHUD:
    """HUD panggung 2.5D: nameplate HP/Guard unit, reticle target Bezier, floating combat text, dan trigger eksplorasi."""

    def __init__(self, mechanic: TurnEconomy):
        self.mechanic = mechanic
        self.unit_plate_rects: List[Tuple[str, pygame.Rect]] = []

        self._white_px_surf: Optional[pygame.Surface] = None
        self._white_disc_surf: Optional[pygame.Surface] = None
        self._white_ring_surf: Optional[pygame.Surface] = None
        self._chevron_surf: Optional[pygame.Surface] = None
        self._arrowhead_surf: Optional[pygame.Surface] = None

    # ==========================================================================
    # MODERNGL GPU-DIRECT PRIMITIVE HELPERS
    # ==========================================================================
    def _get_white_px(self) -> pygame.Surface:
        if self._white_px_surf is None:
            s = pygame.Surface((2, 2), pygame.SRCALPHA)
            s.fill((255, 255, 255, 255))
            self._white_px_surf = s
        return self._white_px_surf

    def _get_white_disc(self) -> pygame.Surface:
        if self._white_disc_surf is None:
            sz = 64
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 255), (sz // 2, sz // 2), 30)
            self._white_disc_surf = s
        return self._white_disc_surf

    def _get_white_ring(self) -> pygame.Surface:
        if self._white_ring_surf is None:
            sz = 128
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 255), (sz // 2, sz // 2), 58, width=8)
            self._white_ring_surf = s
        return self._white_ring_surf

    def _get_chevron_shape(self) -> pygame.Surface:
        if self._chevron_surf is None:
            sz = 48
            c = sz * 0.5
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pts = [
                (c + 12.0, c),
                (c - 12.0, c - 14.0),
                (c - 5.0, c),
                (c - 12.0, c + 14.0),
            ]
            pygame.draw.polygon(s, (255, 255, 255, 255), pts)
            self._chevron_surf = s
        return self._chevron_surf

    def _get_arrowhead_shape(self) -> pygame.Surface:
        if self._arrowhead_surf is None:
            sz = 64
            c = sz * 0.5
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pts = [
                (c + 24.0, c),
                (c - 14.0, c - 16.0),
                (c - 7.0, c),
                (c - 14.0, c + 16.0),
            ]
            pygame.draw.polygon(s, (255, 255, 255, 255), pts)
            self._arrowhead_surf = s
        return self._arrowhead_surf

    def _gl_draw_solid_rect(
        self,
        gl: Any,
        x: float,
        y: float,
        w: float,
        h: float,
        color: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        if w <= 0.0 or h <= 0.0:
            return
        tex = gl.surface_to_texture(self._get_white_px(), cache_key=("stage_white_px",))
        tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
        gl.draw_texture(tex, float(x), float(y), float(w), float(h), tint=tint, alpha_mult=alpha_mult)

    def _gl_draw_disc(
        self,
        gl: Any,
        cx: float,
        cy: float,
        radius: float,
        color: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        if radius <= 0.1:
            return
        tex = gl.surface_to_texture(self._get_white_disc(), cache_key=("stage_white_disc",))
        d = float(radius) * 2.0
        tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
        gl.draw_texture(tex, float(cx) - radius, float(cy) - radius, d, d, tint=tint, alpha_mult=alpha_mult)

    def _gl_draw_ring(
        self,
        gl: Any,
        cx: float,
        cy: float,
        radius: float,
        color: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        if radius <= 0.1:
            return
        tex = gl.surface_to_texture(self._get_white_ring(), cache_key=("stage_white_ring",))
        d = float(radius) * 2.0
        tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
        gl.draw_texture(tex, float(cx) - radius, float(cy) - radius, d, d, tint=tint, alpha_mult=alpha_mult)

    @staticmethod
    def _gl_draw_rotated_shape(
        gl: Any,
        tex: Any,
        cx: float,
        cy: float,
        w: float,
        h: float,
        rot_rad: float,
        color: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        a = (color[3] / 255.0) if len(color) >= 4 else 1.0
        norm_fill = (
            color[0] / 255.0,
            color[1] / 255.0,
            color[2] / 255.0,
            max(0.0, min(1.0, a * float(alpha_mult))),
        )
        x = float(cx) - w * 0.5
        y = float(cy) - h * 0.5
        if hasattr(gl, "_push_instance"):
            gl._push_instance(
                tex=tex,
                rect=(x, y, float(w), float(h)),
                uv=(0.0, 0.0, 1.0, 1.0),
                fill=norm_fill,
                border=(0.0, 0.0, 0.0, 0.0),
                params=(0.0, 0.0, 1.0, 0.0),
                extra=(0.0, float(rot_rad), 0.0, 0.0),
            )
        else:
            tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
            gl.draw_texture(tex, x, y, float(w), float(h), tint=tint, alpha_mult=alpha_mult)

    @staticmethod
    def _draw_box_surface(
        surf: pygame.Surface,
        gl: Any,
        box_surf: pygame.Surface,
        cache_key: Tuple[Any, ...],
        x: int,
        y: int,
        alpha_mult: float = 1.0,
    ):
        if gl is not None:
            tex = gl.surface_to_texture(box_surf, cache_key=cache_key)
            gl.draw_texture(
                tex,
                float(x),
                float(y),
                float(box_surf.get_width()),
                float(box_surf.get_height()),
                alpha_mult=alpha_mult,
            )
        else:
            surf.blit(box_surf, (x, y))

    @staticmethod
    def _draw_text(
        surf: pygame.Surface,
        gl: Any,
        text: str,
        x: int,
        y: int,
        size: int,
        color: Tuple[int, ...],
        bold: bool = False,
        max_width: Optional[int] = None,
        alpha_mult: float = 1.0,
    ) -> pygame.Surface:
        txt_s = RenderCache.text(text, size=size, color=color, bold=bold, max_width=max_width)
        if gl is not None:
            tex = gl.surface_to_texture(
                txt_s,
                cache_key=("stage_txt", text, size, tuple(color[:3]), bold, max_width),
            )
            gl.draw_texture(
                tex,
                float(x),
                float(y),
                float(txt_s.get_width()),
                float(txt_s.get_height()),
                alpha_mult=alpha_mult,
            )
        else:
            if alpha_mult < 0.99:
                txt_s.set_alpha(max(0, min(255, int(alpha_mult * 255.0))))
                surf.blit(txt_s, (x, y))
                txt_s.set_alpha(255)
            else:
                surf.blit(txt_s, (x, y))
        return txt_s

    # ==========================================================================
    # TARGETING BEZIER & RETICLE
    # ==========================================================================
    def _draw_target_selection_line(
        self,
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
        curve_pts_f: List[Tuple[float, float]] = []
        curve_pts: List[Tuple[int, int]] = []
        for s in range(segments + 1):
            u = s / segments
            inv = 1.0 - u
            px = inv * inv * x0 + 2.0 * inv * u * cx + u * u * x2
            py = inv * inv * y0 + 2.0 * inv * u * cy + u * u * y2
            curve_pts_f.append((px, py))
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
        gl = get_gl_renderer()

        if gl is not None:
            casing_rgba = (*casing_col, 255)
            glow_rgba = (*glow_col, 255)
            core_rgba = (*core_col, 255)
            ring_rgba = (*ring_col, 255)

            for idx_s in range(segments):
                p_a = curve_pts_f[idx_s]
                p_b = curve_pts_f[idx_s + 1]
                gl.draw_line(p_a, p_b, casing_rgba, thickness=14.0)
            for pt_f in curve_pts_f[1:-1]:
                self._gl_draw_disc(gl, pt_f[0], pt_f[1], 6.5, casing_rgba)

            for idx_s in range(segments):
                p_a = curve_pts_f[idx_s]
                p_b = curve_pts_f[idx_s + 1]
                gl.draw_line(p_a, p_b, glow_rgba, thickness=9.0)
            for pt_f in curve_pts_f[1:-1]:
                self._gl_draw_disc(gl, pt_f[0], pt_f[1], 4.2, glow_rgba)

            for idx_s in range(segments):
                p_a = curve_pts_f[idx_s]
                p_b = curve_pts_f[idx_s + 1]
                gl.draw_line(p_a, p_b, core_rgba, thickness=4.0)

            chev_tex = gl.surface_to_texture(self._get_chevron_shape(), cache_key=("stage_chevron",))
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

                self._gl_draw_rotated_shape(gl, chev_tex, px, py, 34.0, 34.0, ang, casing_rgba)
                self._gl_draw_rotated_shape(gl, chev_tex, px, py, 24.0, 24.0, ang, core_rgba)

            self._gl_draw_disc(gl, x0, y0, 13.0, casing_rgba)
            self._gl_draw_disc(gl, x0, y0, 10.0, glow_rgba)
            self._gl_draw_disc(gl, x0, y0, 5.0, core_rgba)

            end_ang = math.atan2(y2 - cy, x2 - cx)
            head_cx = x2 - math.cos(end_ang) * 11.0
            head_cy = y2 - math.sin(end_ang) * 11.0
            head_tex = gl.surface_to_texture(self._get_arrowhead_shape(), cache_key=("stage_arrowhead",))
            self._gl_draw_rotated_shape(gl, head_tex, head_cx, head_cy, 44.0, 44.0, end_ang, casing_rgba)
            self._gl_draw_rotated_shape(gl, head_tex, head_cx, head_cy, 34.0, 34.0, end_ang, glow_rgba)
            self._gl_draw_rotated_shape(gl, head_tex, head_cx, head_cy, 24.0, 24.0, end_ang, core_rgba)

            pulse_r = 22.0 + math.sin(t_now * 7.5) * 4.0
            self._gl_draw_ring(gl, x2, y2, pulse_r + 3.0, casing_rgba)
            self._gl_draw_ring(gl, x2, y2, pulse_r, ring_rgba)
            self._gl_draw_disc(gl, x2, y2, 6.0, core_rgba)

            cross_in = max(8.0, pulse_r - 6.0)
            cross_out = pulse_r + 8.0
            for c_ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
                p_start = (x2 + math.cos(c_ang) * cross_in, y2 + math.sin(c_ang) * cross_in)
                p_end = (x2 + math.cos(c_ang) * cross_out, y2 + math.sin(c_ang) * cross_out)
                gl.draw_line(p_start, p_end, casing_rgba, thickness=5.0)
                gl.draw_line(p_start, p_end, core_rgba, thickness=2.0)
            return

        # Fallback CPU Surface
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
        gl = get_gl_renderer()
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

            bw_px = 2 if is_chosen_target else 1
            plate_box = RenderCache.box(
                pw,
                ph,
                (14, 18, 26, 225),
                border=border_col,
                border_w=bw_px,
                radius=2,
            )
            self._draw_box_surface(
                surf,
                gl,
                plate_box,
                ("stage_plate_box", pw, ph, tuple(border_col[:3]), bw_px),
                rx,
                ry,
            )

            if is_valid_target:
                pulse_pad = int(6 + math.sin(t_now * 7.5) * 3.0) if is_chosen_target else 4
                ret_rect = plate_rect.inflate(pulse_pad * 2, pulse_pad * 2)
                ret_col = (255, 228, 96) if is_chosen_target else (236, 98, 86)
                bracket_length = 11 if is_chosen_target else 8
                bracket_thickness = 3 if is_chosen_target else 2
                if gl is not None:
                    gl_draw_corner_brackets(
                        ret_rect,
                        ret_col,
                        length=bracket_length,
                        thickness=bracket_thickness,
                    )
                else:
                    draw_corner_brackets(
                        surf,
                        ret_rect,
                        ret_col,
                        length=bracket_length,
                        thickness=bracket_thickness,
                    )
                if is_chosen_target:
                    tag_s = RenderCache.text("TARGET", size=11, color=(255, 236, 128), bold=True)
                    tx_lbl = ret_rect.centerx - tag_s.get_width() // 2
                    ty_lbl = ret_rect.y - tag_s.get_height() - 3
                    self._draw_text(surf, gl, "TARGET", tx_lbl + 1, ty_lbl + 1, size=11, color=(12, 10, 18), bold=True)
                    self._draw_text(surf, gl, "TARGET", tx_lbl, ty_lbl, size=11, color=(255, 236, 128), bold=True)

            if actor.faction == "npc":
                n_s = RenderCache.text(actor.name, size=9, color=PALETTE["accent_green"], bold=True, max_width=pw - 6)
                self._draw_text(
                    surf,
                    gl,
                    actor.name,
                    rx + (pw - n_s.get_width()) // 2,
                    ry + 4,
                    size=9,
                    color=PALETTE["accent_green"],
                    bold=True,
                    max_width=pw - 6,
                )
                continue

            if actor.hp <= 0:
                ko_col = (146, 152, 168) if actor.faction == "player" else (232, 82, 92)
                ko_lbl = "KO • 0 HP" if actor.faction == "player" else "DEFEATED"
                ko_s = RenderCache.text(ko_lbl, size=9, color=ko_col, bold=True)
                self._draw_text(
                    surf,
                    gl,
                    ko_lbl,
                    rx + (pw - ko_s.get_width()) // 2,
                    ry + 4,
                    size=9,
                    color=ko_col,
                    bold=True,
                )
                continue

            hp_ratio = max(0.0, min(1.0, actor.hp / max(1, actor.max_hp)))
            bar_col = PALETTE["accent_green"] if actor.faction == "player" else PALETTE["accent_red"]
            fill_w = max(2, int((pw - 4) * hp_ratio))
            if gl is not None:
                self._gl_draw_solid_rect(gl, rx + 2, ry + ph - 5, fill_w, 3, bar_col)
            else:
                pygame.draw.rect(surf, bar_col, (rx + 2, ry + ph - 5, fill_w, 3))

            guard_val = max(0, int(getattr(actor, "guard", 0)))
            if guard_val > 0:
                label_txt = f"{actor.hp}+{guard_val} ✓" if is_conf else f"{actor.hp} (+{guard_val})"
            else:
                label_txt = f"{actor.hp} HP ✓" if is_conf else f"{actor.hp} HP"
            txt_col = (164, 248, 206) if is_conf else PALETTE["text_primary"]
            hp_s = RenderCache.text(label_txt, size=9, color=txt_col, bold=True)
            self._draw_text(
                surf,
                gl,
                label_txt,
                rx + (pw - hp_s.get_width()) // 2,
                ry + 2,
                size=9,
                color=txt_col,
                bold=True,
            )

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
            alpha_mult = 1.0 - (prog ** 1.8)
            if alpha_mult <= 0.03:
                continue

            if ev.event_type == "heal":
                col = (112, 246, 178)
            elif ev.event_type == "guard":
                col = (128, 204, 255)
            elif ev.event_type == "ko":
                col = (255, 218, 96)
            else:
                col = (255, 108, 114)

            f_size = 16 if ev.event_type != "ko" else 18
            txt_s = RenderCache.text(ev.label, size=f_size, color=col, bold=True)
            tx = anchor[0] - txt_s.get_width() // 2
            self._draw_text(surf, gl, ev.label, tx + 1, float_y + 1, size=f_size, color=(12, 14, 20), bold=True, alpha_mult=alpha_mult)
            self._draw_text(surf, gl, ev.label, tx, float_y, size=f_size, color=col, bold=True, alpha_mult=alpha_mult)

        active_trig = world.get_active_trigger()
        if world.mode == "exploration" and active_trig is not None:
            tx, ty, _ = camera.project_to_screen(active_trig.x, active_trig.y + 2.2, active_trig.z, bounds)
            trig_txt = f"[F]  {active_trig.label}"
            lbl = RenderCache.text(trig_txt, size=11, color=PALETTE["accent_gold"], bold=True)
            bw = lbl.get_width() + 24
            bh = 28
            bx, by = int(tx - bw // 2), int(ty - bh)
            trig_box = RenderCache.box(bw, bh, PALETTE["glass_dark"], border=PALETTE["border_gold"], border_w=1, radius=3)
            self._draw_box_surface(surf, gl, trig_box, ("stage_trig_box", bw, bh), bx, by)
            self._draw_text(surf, gl, trig_txt, bx + 12, by + 6, size=11, color=PALETTE["accent_gold"], bold=True)