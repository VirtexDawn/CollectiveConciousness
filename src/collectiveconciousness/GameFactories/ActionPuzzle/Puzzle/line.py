from __future__ import annotations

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


class LinePrecisionLogic:
    LINE_PERFECT_WINDOW: float = 0.020

    LINE_GOOD_WINDOW: float = 0.090

    LINE_EARLY_PENALTY_WINDOW: float = 0.220

    def _build_line_session(
        self,
        ability_name: str,
        source_actor_id: str,
        target_actor_ids: List[str],
        count: int,
    ) -> ActionPuzzleSession:
        if count == 1:
            positions = [0.58]
        else:
            step = (0.88 - 0.25) / float(count - 1)
            positions = [0.25 + i * step for i in range(count)]

        nodes = [
            PuzzleNodeState(index=i, target_pos=pos, nx=0.16 + pos * 0.68, ny=0.50)
            for i, pos in enumerate(positions)
        ]
        sweep_dur = (0.88 + count * 0.88) / count * 1.1

        session = ActionPuzzleSession(
            puzzle_type="LinePrecision",
            ability_name=ability_name,
            source_actor_id=source_actor_id,
            target_actor_ids=target_actor_ids,
            total_iterations=count,
            nodes=nodes,
            entrance_timer=0.26,
            cursor=0.0,
            sweep_duration=sweep_dur,
            screen_flash_timer=0.18,
            screen_flash_max=0.18,
            screen_flash_color=(255, 226, 138),
            shake_timer=0.12,
            shake_intensity=4.2,
        )
        self._spawn_shockwave(session, 0.50, 0.50, 24.0, 200.0, (255, 224, 112), life=0.36, width=4)
        return session

    def _update_line_precision(self, session: ActionPuzzleSession, safe_dt: float):
        session.cursor += safe_dt / max(0.25, session.sweep_duration)
        while session.active_node_idx < len(session.nodes):
            node = session.nodes[session.active_node_idx]
            if session.cursor <= node.target_pos + self.LINE_GOOD_WINDOW:
                break
            self._resolve_node(session, node, PuzzleHitGrade.MISS, accuracy_error=1.0)

        if session.cursor >= 1.0 and not session.is_complete:
            while session.active_node_idx < len(session.nodes):
                self._resolve_node(session, session.nodes[session.active_node_idx], PuzzleHitGrade.MISS, accuracy_error=1.0)

class LinePrecisionRenderer:
    def _draw_line_precision(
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
        base_panel_w = max(20, min(940, int(sw * 0.78)))
        base_panel_h = 172
        panel_w = max(20, int(base_panel_w * ent_scale))
        panel_h = max(20, int(base_panel_h * ent_scale))
        px = (sw - panel_w) // 2 + sx_off
        py = int(sh * 0.50) - panel_h // 2 + sy_off
        panel_rect = pygame.Rect(px, py, panel_w, panel_h)

        is_flashing = session.input_flash_timer > 0.0
        border_col = (255, 244, 176) if is_flashing else PALETTE["border_gold"]
        bg_col = (22, 26, 42, 244) if is_flashing else (12, 15, 26, 240)
        bw_px = 3 if is_flashing else 2

        base_box = RenderCache.box(
            base_panel_w,
            base_panel_h,
            bg_col,
            border=border_col,
            border_w=bw_px,
            radius=10,
            top_highlight=True,
        )
        self._draw_box_surface(
            surf,
            gl,
            base_box,
            ("puzzle_line_panel", base_panel_w, base_panel_h, is_flashing),
            px,
            py,
            draw_w=panel_w,
            draw_h=panel_h,
        )
        self._draw_puzzle_corner_brackets(
            surf, gl, panel_rect.inflate(10, 10), PALETTE["accent_gold"], length=18, thickness=3
        )

        title_txt = f"ACTION COMMAND  //  {session.ability_name.upper()}"
        self._draw_text(
            surf,
            gl,
            title_txt,
            px + 24,
            py + 14,
            size=15,
            color=PALETTE["accent_gold"],
            bold=True,
        )

        cur_step = min(session.active_node_idx + 1, session.total_iterations)
        prompt_txt = f"[ SPACE ]  STRIKE   •   {cur_step} / {session.total_iterations}"
        prompt_col = (255, 250, 226) if int(session.elapsed * 8) % 2 == 0 else PALETTE["accent_gold"]
        prompt_s = RenderCache.text(prompt_txt, size=15, color=prompt_col, bold=True)
        self._draw_text(
            surf,
            gl,
            prompt_txt,
            panel_rect.right - prompt_s.get_width() - 24,
            py + 14,
            size=15,
            color=prompt_col,
            bold=True,
        )

        track_x = px + 42
        base_track_w = max(40, base_panel_w - 84)
        track_w = max(40, panel_w - 84)
        track_y = py + int(panel_h * 0.43)
        track_h = 44
        track_rect = pygame.Rect(track_x, track_y, track_w, track_h)

        if gl is not None:
            track_box = RenderCache.box(
                base_track_w,
                track_h,
                (18, 22, 34),
                border=border_col,
                border_w=2,
                radius=8,
            )
            self._draw_box_surface(
                surf,
                gl,
                track_box,
                ("puzzle_line_track", base_track_w, track_h, is_flashing),
                track_x,
                track_y,
                draw_w=track_w,
                draw_h=track_h,
            )
        else:
            pygame.draw.rect(surf, (18, 22, 34), track_rect, border_radius=8)
            pygame.draw.rect(surf, (44, 52, 74), track_rect.inflate(-4, -4), width=1, border_radius=6)
            pygame.draw.rect(surf, border_col, track_rect, width=2, border_radius=8)

        cur_norm = max(0.0, min(1.0, session.cursor))
        fill_w = int(cur_norm * track_w)
        if fill_w > 4:
            if gl is not None:
                self._gl_draw_solid_rect(gl, track_x + 2, track_y + 2, fill_w - 2, track_h - 4, (255, 206, 92, 38))
            else:
                fill_surf = pygame.Surface((fill_w, track_h - 4), pygame.SRCALPHA)
                fill_surf.fill((255, 206, 92, 38))
                surf.blit(fill_surf, (track_x, track_y + 2))

        good_half_px = max(14, int(controller.LINE_GOOD_WINDOW * track_w))
        perf_half_px = max(7, int(controller.LINE_PERFECT_WINDOW * track_w))

        for node in session.nodes:
            nx = track_x + int(node.target_pos * track_w)
            is_current = node.status == "pending" and node.index == session.active_node_idx

            if node.status == "resolved":
                col = GRADE_COLORS.get(node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                pop_expand = int((node.pulse_timer / 0.35) * 10) if node.pulse_timer > 0.0 else 0
                zone_rect = pygame.Rect(
                    nx - perf_half_px - pop_expand // 2,
                    track_y - pop_expand // 2,
                    perf_half_px * 2 + pop_expand,
                    track_h + pop_expand,
                )
                if gl is not None:
                    self._gl_draw_solid_rect(gl, zone_rect.x, zone_rect.y, zone_rect.width, zone_rect.height, col)
                else:
                    pygame.draw.rect(surf, col, zone_rect, border_radius=6)
                self._draw_puzzle_diamond_pip(
                    surf,
                    gl,
                    nx,
                    track_y + track_h + 24,
                    radius=10,
                    fill=col,
                    border=(255, 252, 236),
                    active=True,
                )
            else:
                good_rect = pygame.Rect(nx - good_half_px, track_y + 3, good_half_px * 2, track_h - 6)
                perf_rect = pygame.Rect(nx - perf_half_px, track_y + 1, perf_half_px * 2, track_h - 2)
                good_col = (46, 134, 178, 210) if is_current else (30, 74, 104, 155)
                perf_col = (255, 228, 118) if is_current else (196, 162, 78)
                if gl is not None:
                    self._gl_draw_solid_rect(gl, good_rect.x, good_rect.y, good_rect.width, good_rect.height, good_col)
                    self._gl_draw_solid_rect(gl, perf_rect.x, perf_rect.y, perf_rect.width, perf_rect.height, perf_col)
                    gl.draw_line(
                        (float(nx), float(track_y - 7)),
                        (float(nx), float(track_y + track_h + 7)),
                        (255, 255, 242, 255),
                        thickness=3.0,
                    )
                else:
                    pygame.draw.rect(surf, good_col, good_rect, border_radius=5)
                    pygame.draw.rect(surf, perf_col, perf_rect, border_radius=4)
                    pygame.draw.line(surf, (255, 255, 242), (nx, track_y - 7), (nx, track_y + track_h + 7), width=3)

                if is_current and not session.is_complete:
                    dist_to_node = node.target_pos - session.cursor
                    if 0.0 < dist_to_node < 0.32:
                        beat_ratio = dist_to_node / 0.32
                        ring_r = max(12, int(12 + beat_ratio * 56))
                        ring_alpha = int(235 * (1.0 - beat_ratio * 0.55))
                        if gl is not None:
                            self._gl_draw_ring(
                                gl,
                                float(nx),
                                float(track_y + track_h // 2),
                                float(ring_r),
                                (255, 234, 132, ring_alpha),
                            )
                        else:
                            ring_layer = pygame.Surface((ring_r * 2 + 8, ring_r * 2 + 8), pygame.SRCALPHA)
                            pygame.draw.circle(
                                ring_layer,
                                (255, 234, 132, ring_alpha),
                                (ring_r + 4, ring_r + 4),
                                ring_r,
                                width=3,
                            )
                            surf.blit(ring_layer, (nx - ring_r - 4, track_y + track_h // 2 - ring_r - 4))

                self._draw_puzzle_diamond_pip(
                    surf,
                    gl,
                    nx,
                    track_y + track_h + 24,
                    radius=10 if is_current else 7,
                    fill=(255, 228, 118) if is_current else (44, 52, 70),
                    border=PALETTE["accent_gold"],
                    active=is_current,
                )

        cx = track_x + int(cur_norm * track_w)
        trail_w = 78
        trail_x = max(track_x, cx - trail_w)
        if cx > trail_x:
            tw = cx - trail_x
            if gl is not None:
                for step in range(4):
                    frac = (step + 1) / 4.0
                    seg_x = trail_x + int(tw * (step / 4.0))
                    seg_w = max(1, int(tw / 4.0) + 1)
                    self._gl_draw_solid_rect(
                        gl,
                        seg_x,
                        track_y + 2,
                        seg_w,
                        track_h - 4,
                        (255, 238, 164, int(110 * frac)),
                    )
            else:
                trail_surf = pygame.Surface((tw, track_h - 4), pygame.SRCALPHA)
                for step in range(4):
                    frac = (step + 1) / 4.0
                    seg_x = int(tw * (step / 4.0))
                    seg_w = max(1, int(tw / 4.0) + 1)
                    pygame.draw.rect(trail_surf, (255, 238, 164, int(110 * frac)), (seg_x, 0, seg_w, track_h - 4))
                surf.blit(trail_surf, (trail_x, track_y + 2))

        if gl is not None:
            gl.draw_line(
                (float(cx), float(track_y - 14)),
                (float(cx), float(track_y + track_h + 14)),
                (255, 220, 110, 255),
                thickness=8.0,
            )
            gl.draw_line(
                (float(cx), float(track_y - 12)),
                (float(cx), float(track_y + track_h + 12)),
                (255, 255, 250, 255),
                thickness=4.0,
            )
        else:
            pygame.draw.line(surf, (255, 220, 110), (cx, track_y - 14), (cx, track_y + track_h + 14), width=8)
            pygame.draw.line(surf, (255, 255, 250), (cx, track_y - 12), (cx, track_y + track_h + 12), width=4)

        self._draw_puzzle_diamond_pip(surf, gl, cx, track_y - 16, radius=9, fill=(255, 250, 214), border=PALETTE["accent_gold"], active=True)
        self._draw_puzzle_diamond_pip(
            surf,
            gl,
            cx,
            track_y + track_h + 16,
            radius=7,
            fill=(255, 250, 214),
            border=PALETTE["accent_gold"],
            active=True,
        )
