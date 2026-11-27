from __future__ import annotations

import math
from typing import Any, List

import pygame

from typing import TYPE_CHECKING

from ..PuzzleModels import (
    ActionPuzzleSession,
    GRADE_COLORS,
    PuzzleHitGrade,
    PuzzleNodeState,
)
from ....Factories.UIFactory import (
    PALETTE,
    RenderCache,
)

if TYPE_CHECKING:
    from ..PuzzleEngine import ActionPuzzleController


class DirectPrecisionLogic:
    RING_START_SCALE: float = 3.40

    RING_END_SCALE: float = 0.52

    RING_TARGET_SCALE: float = 1.00

    RING_PERFECT_TOLERANCE: float = 0.15

    RING_GOOD_TOLERANCE: float = 0.36

    def get_current_ring_scale(self, session: ActionPuzzleSession) -> float:
        progress = max(0.0, min(1.0, session.ring_progress))
        return self.RING_START_SCALE + (self.RING_END_SCALE - self.RING_START_SCALE) * progress

    def _build_direct_session(
        self,
        ability_name: str,
        source_actor_id: str,
        target_actor_ids: List[str],
        count: int,
    ) -> ActionPuzzleSession:
        nodes = [PuzzleNodeState(index=i, target_pos=1.0, nx=0.50, ny=0.47) for i in range(count)]
        session = ActionPuzzleSession(
            puzzle_type="DirectPrecision",
            ability_name=ability_name,
            source_actor_id=source_actor_id,
            target_actor_ids=target_actor_ids,
            total_iterations=count,
            nodes=nodes,
            entrance_timer=0.30,
            ring_progress=0.0,
            ring_cycle_duration=3.0 / count,
            screen_flash_timer=0.18,
            screen_flash_max=0.18,
            screen_flash_color=(255, 226, 138),
            shake_timer=0.12,
            shake_intensity=3.2,
        )
        self._spawn_shockwave(session, 0.50, 0.47, 26.0, 195.0, (255, 224, 112), life=0.36, width=4)
        return session

    def _update_direct_precision(self, session: ActionPuzzleSession, safe_dt: float):
        session.ring_progress += safe_dt / max(0.15, session.ring_cycle_duration)
        if session.ring_progress >= 1.0 and session.active_node_idx < len(session.nodes):
            self._resolve_node(session, session.nodes[session.active_node_idx], PuzzleHitGrade.MISS, accuracy_error=1.0)

class DirectPrecisionRenderer:
    def _draw_direct_precision(
        self,
        surf: pygame.Surface,
        gl: Any,
        sw: int,
        sh: int,
        controller: ActionPuzzleController,
        session: ActionPuzzleSession,
        sx_off: int,
        sy_off: int,
    ):
        ent_scale = self._get_entrance_scale(session)
        cx = sw // 2 + sx_off
        cy = int(sh * 0.47) + sy_off

        base_r = max(32, int(96 * ent_scale))
        good_outer_r = int(base_r * (1.0 + controller.RING_GOOD_TOLERANCE))
        good_inner_r = int(base_r * (1.0 - controller.RING_GOOD_TOLERANCE))
        spin_deg = (session.elapsed * 95.0) % 360.0
        arc_r = good_outer_r + 18

        if gl is not None:
            fcx, fcy = float(cx), float(cy)
            self._gl_draw_disc(gl, fcx, fcy, float(good_outer_r + 12), (12, 16, 26, 175))
            self._gl_draw_ring(gl, fcx, fcy, float(good_outer_r), (68, 186, 236, 78), thick=True)
            self._gl_draw_ring(gl, fcx, fcy, float(base_r), (255, 224, 112, 245), thick=False)
            self._gl_draw_ring(gl, fcx, fcy, float(good_inner_r), (255, 246, 196, 140), thick=False)

            arcs_tex = gl.surface_to_texture(self._get_tactical_arcs(), cache_key=("puzzle_tactical_arcs",))
            arc_d = float(arc_r) * 2.0
            self._gl_draw_rotated_texture(
                gl=gl,
                tex=arcs_tex,
                center=(fcx, fcy),
                base_w=arc_d,
                base_h=arc_d,
                angle_deg=spin_deg,
                tint=(255, 214, 108, 195),
            )

            for ang_deg in (0, 90, 180, 270):
                rad = math.radians(ang_deg)
                x1 = fcx + math.cos(rad) * (base_r - 24)
                y1 = fcy + math.sin(rad) * (base_r - 24)
                x2 = fcx + math.cos(rad) * (good_outer_r + 22)
                y2 = fcy + math.sin(rad) * (good_outer_r + 22)
                gl.draw_line((x1, y1), (x2, y2), (255, 238, 174, 225), thickness=3.0)

            if not session.is_complete and session.active_node_idx < len(session.nodes):
                cur_scale = controller.get_current_ring_scale(session)
                shrink_r = max(14, int(base_r * cur_scale))
                err = abs(cur_scale - controller.RING_TARGET_SCALE)
                if err <= controller.RING_PERFECT_TOLERANCE:
                    ring_col = (255, 248, 168, 255)
                    glow_col = (255, 220, 96, 120)
                elif err <= controller.RING_GOOD_TOLERANCE:
                    ring_col = (118, 236, 255, 248)
                    glow_col = (72, 196, 248, 105)
                else:
                    ring_col = (238, 244, 255, 225)
                    glow_col = (180, 200, 235, 70)
                self._gl_draw_ring(gl, fcx, fcy, float(shrink_r), glow_col, thick=True)
                self._gl_draw_ring(gl, fcx, fcy, float(shrink_r), ring_col, thick=False)
        else:
            canvas_sz = int(base_r * 5.4)
            rc = canvas_sz // 2
            reticle_layer = pygame.Surface((canvas_sz, canvas_sz), pygame.SRCALPHA)

            pygame.draw.circle(reticle_layer, (12, 16, 26, 175), (rc, rc), good_outer_r + 12)
            pygame.draw.circle(reticle_layer, (68, 186, 236, 78), (rc, rc), good_outer_r, width=12)
            pygame.draw.circle(reticle_layer, (255, 224, 112, 245), (rc, rc), base_r, width=5)
            pygame.draw.circle(reticle_layer, (255, 246, 196, 140), (rc, rc), good_inner_r, width=2)

            arc_rect = pygame.Rect(rc - arc_r, rc - arc_r, arc_r * 2, arc_r * 2)
            for seg in range(4):
                a0 = math.radians(spin_deg + seg * 90.0 + 14.0)
                a1 = math.radians(spin_deg + seg * 90.0 + 76.0)
                pygame.draw.arc(reticle_layer, (255, 214, 108, 195), arc_rect, a0, a1, width=3)

            for ang_deg in (0, 90, 180, 270):
                rad = math.radians(ang_deg)
                x1 = rc + int(math.cos(rad) * (base_r - 24))
                y1 = rc + int(math.sin(rad) * (base_r - 24))
                x2 = rc + int(math.cos(rad) * (good_outer_r + 22))
                y2 = rc + int(math.sin(rad) * (good_outer_r + 22))
                pygame.draw.line(reticle_layer, (255, 238, 174, 225), (x1, y1), (x2, y2), width=3)

            if not session.is_complete and session.active_node_idx < len(session.nodes):
                cur_scale = controller.get_current_ring_scale(session)
                shrink_r = max(14, int(base_r * cur_scale))
                err = abs(cur_scale - controller.RING_TARGET_SCALE)
                if err <= controller.RING_PERFECT_TOLERANCE:
                    ring_col = (255, 248, 168, 255)
                    glow_col = (255, 220, 96, 120)
                    ring_w = 8
                elif err <= controller.RING_GOOD_TOLERANCE:
                    ring_col = (118, 236, 255, 248)
                    glow_col = (72, 196, 248, 105)
                    ring_w = 6
                else:
                    ring_col = (238, 244, 255, 225)
                    glow_col = (180, 200, 235, 70)
                    ring_w = 5
                pygame.draw.circle(reticle_layer, glow_col, (rc, rc), shrink_r, width=ring_w + 6)
                pygame.draw.circle(reticle_layer, ring_col, (rc, rc), shrink_r, width=ring_w)

            surf.blit(reticle_layer, (cx - rc, cy - rc))

        hdr_w = 480
        hdr_h = 40
        hx = cx - hdr_w // 2
        hy = cy - good_outer_r - 68
        hdr_box = RenderCache.box(hdr_w, hdr_h, (12, 16, 28, 238), border=PALETTE["border_gold"], border_w=2, radius=6)
        self._draw_box_surface(surf, gl, hdr_box, ("puzzle_direct_hdr", hdr_w, hdr_h), hx, hy)

        hdr_txt = f"DIRECT PRECISION  //  {session.ability_name.upper()}"
        hdr_s = RenderCache.text(hdr_txt, size=14, color=PALETTE["accent_gold"], bold=True)
        self._draw_text(
            surf,
            gl,
            hdr_txt,
            cx - hdr_s.get_width() // 2,
            hy + (hdr_h - hdr_s.get_height()) // 2,
            size=14,
            color=PALETTE["accent_gold"],
            bold=True,
        )

        panel_w = 460
        panel_h = 66
        px = cx - panel_w // 2
        py = cy + good_outer_r + 24
        box = RenderCache.box(
            panel_w,
            panel_h,
            (12, 16, 28, 240),
            border=PALETTE["border_gold"],
            border_w=2,
            radius=8,
            top_highlight=True,
        )
        self._draw_box_surface(surf, gl, box, ("puzzle_direct_panel", panel_w, panel_h), px, py)

        prompt_txt = "[ SPACE ]  LOCK & FIRE"
        prompt_s = RenderCache.text(prompt_txt, size=14, color=(255, 250, 226), bold=True)
        self._draw_text(
            surf,
            gl,
            prompt_txt,
            cx - prompt_s.get_width() // 2,
            py + 8,
            size=14,
            color=(255, 250, 226),
            bold=True,
        )

        n = len(session.nodes)
        spacing = 34
        start_px = cx - ((n - 1) * spacing) // 2
        pip_y = py + 44
        for i, node in enumerate(session.nodes):
            nx = start_px + i * spacing
            if node.status == "resolved":
                col = GRADE_COLORS.get(node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                self._draw_puzzle_diamond_pip(
                    surf, gl, nx, pip_y, radius=10, fill=col, border=(255, 252, 236), active=True
                )
            else:
                is_cur = i == session.active_node_idx
                self._draw_puzzle_diamond_pip(
                    surf,
                    gl,
                    nx,
                    pip_y,
                    radius=10 if is_cur else 7,
                    fill=(255, 228, 118) if is_cur else (34, 40, 58),
                    border=PALETTE["accent_gold"],
                    active=is_cur,
                )
