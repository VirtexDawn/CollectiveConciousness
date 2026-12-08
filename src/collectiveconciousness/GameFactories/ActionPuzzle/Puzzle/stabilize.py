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


class StabilizePrecisionLogic:
    STABILIZE_ARENA_CENTER_X: float = 0.50

    STABILIZE_ARENA_CENTER_Y: float = 0.51

    STABILIZE_NODE_RADIUS_NORM: float = 0.024

    STABILIZE_PERFECT_RATIO: float = 0.35

    def _build_stabilize_session(
        self,
        ability_name: str,
        source_actor_id: str,
        target_actor_ids: List[str],
        count: int,
        chaos_t: float,
    ) -> ActionPuzzleSession:
        nodes = [
            PuzzleNodeState(
                index=i,
                target_pos=0.50,
                nx=self.STABILIZE_ARENA_CENTER_X,
                ny=self.STABILIZE_ARENA_CENTER_Y,
                is_summoned=False,
            )
            for i in range(count)
        ]

        arena_w = 0.28 + 0.36 * (chaos_t ** 0.45)
        arena_h = 0.30 + 0.22 * (chaos_t ** 0.45)
        block_size = 0.058 - 0.010 * chaos_t
        spawn_interval = 0.08 + 0.34 / (1.0 + 0.38 * (count - 1))
        node_lifetime = 0.58 + 0.62 / (1.0 + 0.25 * (count - 1))

        session = ActionPuzzleSession(
            puzzle_type="StabilizePrecision",
            ability_name=ability_name,
            source_actor_id=source_actor_id,
            target_actor_ids=target_actor_ids,
            total_iterations=count,
            nodes=nodes,
            entrance_timer=0.26,
            arena_w=arena_w,
            arena_h=arena_h,
            stabilize_block_nx=self.STABILIZE_ARENA_CENTER_X,
            stabilize_block_ny=self.STABILIZE_ARENA_CENTER_Y,
            stabilize_block_size=block_size,
            stabilize_spawn_interval=spawn_interval,
            stabilize_spawn_timer=spawn_interval,
            stabilize_node_lifetime=node_lifetime,
            stabilize_next_spawn_idx=1,
            screen_flash_timer=0.18,
            screen_flash_max=0.18,
            screen_flash_color=(138, 236, 255),
            shake_timer=0.12,
            shake_intensity=3.0 + 1.5 * chaos_t,
        )
        self._summon_stabilize_node(session, nodes[0])
        self._spawn_shockwave(
            session,
            self.STABILIZE_ARENA_CENTER_X,
            self.STABILIZE_ARENA_CENTER_Y,
            24.0,
            195.0,
            (118, 232, 255),
            life=0.36,
            width=4,
        )
        return session

    def _summon_stabilize_node(self, session: ActionPuzzleSession, node: PuzzleNodeState):
        """Memunculkan Target Node pada posisi acak yang adil di dalam area kotak terbuka."""
        half_ny = self.STABILIZE_NODE_RADIUS_NORM + 0.016
        half_nx = half_ny * self.INV_ASPECT_RATIO

        min_x = self.STABILIZE_ARENA_CENTER_X - session.arena_w * 0.5 + half_nx
        max_x = self.STABILIZE_ARENA_CENTER_X + session.arena_w * 0.5 - half_nx
        min_y = self.STABILIZE_ARENA_CENTER_Y - session.arena_h * 0.5 + half_ny
        max_y = self.STABILIZE_ARENA_CENTER_Y + session.arena_h * 0.5 - half_ny

        if max_x <= min_x:
            min_x = max_x = self.STABILIZE_ARENA_CENTER_X
        if max_y <= min_y:
            min_y = max_y = self.STABILIZE_ARENA_CENTER_Y

        prev_pt = (
            (session.nodes[node.index - 1].nx, session.nodes[node.index - 1].ny)
            if node.index > 0
            else (session.stabilize_block_nx, session.stabilize_block_ny)
        )

        min_sep = min(session.arena_h * 0.42, 0.13)
        best_x = self._rng.uniform(min_x, max_x)
        best_y = self._rng.uniform(min_y, max_y)

        for _ in range(12):
            cx = self._rng.uniform(min_x, max_x)
            cy = self._rng.uniform(min_y, max_y)
            d_block = self._aspect_dist((cx, cy), (session.stabilize_block_nx, session.stabilize_block_ny))
            d_prev = self._aspect_dist((cx, cy), prev_pt)
            if d_block >= min_sep and d_prev >= min_sep * 0.85:
                best_x, best_y = cx, cy
                break

        node.nx = best_x
        node.ny = best_y
        node.is_summoned = True
        node.fade_max = session.stabilize_node_lifetime
        node.fade_timer = session.stabilize_node_lifetime

        self._spawn_shockwave(session, best_x, best_y, 8.0, 48.0, (138, 236, 255), life=0.26, width=3)
        self._play_sfx("NodeHit", nx=best_x, volume_scale=0.32, cooldown_ms=45, pitch_semitones=4.0, pitch_jitter=0.6)

    def _update_stabilize_precision(self, session: ActionPuzzleSession, safe_dt: float):
        if session.active_node_idx >= len(session.nodes):
            return

        block_half_ny = session.stabilize_block_size * 0.5
        block_half_nx = block_half_ny * self.INV_ASPECT_RATIO

        min_bx = self.STABILIZE_ARENA_CENTER_X - session.arena_w * 0.5 + block_half_nx
        max_bx = self.STABILIZE_ARENA_CENTER_X + session.arena_w * 0.5 - block_half_nx
        min_by = self.STABILIZE_ARENA_CENTER_Y - session.arena_h * 0.5 + block_half_ny
        max_by = self.STABILIZE_ARENA_CENTER_Y + session.arena_h * 0.5 - block_half_ny

        session.stabilize_block_nx = max(min_bx, min(max_bx, session.pointer_nx))
        session.stabilize_block_ny = max(min_by, min(max_by, session.pointer_ny))

        if session.stabilize_next_spawn_idx < len(session.nodes):
            session.stabilize_spawn_timer -= safe_dt
            if session.stabilize_spawn_timer <= 0.0:
                self._summon_stabilize_node(session, session.nodes[session.stabilize_next_spawn_idx])
                session.stabilize_next_spawn_idx += 1
                session.stabilize_spawn_timer += session.stabilize_spawn_interval

        node_half_ny = self.STABILIZE_NODE_RADIUS_NORM
        catch_dx = block_half_nx + node_half_ny * self.INV_ASPECT_RATIO
        catch_dy = block_half_ny + node_half_ny

        for node in session.nodes:
            if session.is_complete:
                break
            if not node.is_summoned or node.status != "pending":
                continue

            node.fade_timer -= safe_dt
            caught = (
                abs(session.stabilize_block_nx - node.nx) <= catch_dx
                and abs(session.stabilize_block_ny - node.ny) <= catch_dy
            )

            if caught and node.fade_timer > 0.0:
                life_ratio = max(0.0, min(1.0, node.fade_timer / max(0.001, node.fade_max)))
                grade = (
                    PuzzleHitGrade.PERFECT
                    if life_ratio >= self.STABILIZE_PERFECT_RATIO
                    else PuzzleHitGrade.GOOD
                )
                session.stabilize_catch_flash = 0.12
                self._resolve_node(session, node, grade, accuracy_error=1.0 - life_ratio)
            elif node.fade_timer <= 0.0:
                self._resolve_node(session, node, PuzzleHitGrade.MISS, accuracy_error=1.0)

class StabilizePrecisionRenderer:
    def _draw_stabilize_precision(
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
        arena_cx = int(controller.STABILIZE_ARENA_CENTER_X * sw) + sx_off
        arena_cy = int(controller.STABILIZE_ARENA_CENTER_Y * sh) + sy_off

        base_w = max(140, int(session.arena_w * sw))
        base_h = max(120, int(session.arena_h * sh))
        arena_w = max(80, int(base_w * ent_scale))
        arena_h = max(80, int(base_h * ent_scale))
        ax = arena_cx - arena_w // 2
        ay = arena_cy - arena_h // 2
        arena_rect = pygame.Rect(ax, ay, arena_w, arena_h)

        is_flashing = session.stabilize_catch_flash > 0.0
        border_col = (218, 198, 126) if is_flashing else (118, 228, 255)
        bg_col = (12, 18, 29, 226) if is_flashing else (10, 15, 26, 225)

        arena_box = RenderCache.box(
            base_w,
            base_h,
            bg_col,
            border=border_col,
            border_w=3 if is_flashing else 2,
            radius=8,
            top_highlight=True,
        )
        self._draw_box_surface(
            surf,
            gl,
            arena_box,
            ("puzzle_stabilize_arena", base_w, base_h, is_flashing),
            ax,
            ay,
            draw_w=arena_w,
            draw_h=arena_h,
        )
        self._draw_puzzle_corner_brackets(
            surf, gl, arena_rect.inflate(10, 10), PALETTE["accent_gold"], length=16, thickness=3
        )

        # Grid taktis halus di dalam arena terbuka
        grid_cols = max(3, int(round(session.arena_w * 12)))
        grid_rows = max(3, int(round(session.arena_h * 9)))
        for c in range(1, grid_cols):
            gx = ax + int((c / float(grid_cols)) * arena_w)
            if gl is not None:
                gl.draw_line((float(gx), float(ay + 4)), (float(gx), float(ay + arena_h - 4)), (54, 76, 112, 65), 1.0)
            else:
                pygame.draw.line(surf, (32, 46, 68), (gx, ay + 4), (gx, ay + arena_h - 4), width=1)
        for r in range(1, grid_rows):
            gy = ay + int((r / float(grid_rows)) * arena_h)
            if gl is not None:
                gl.draw_line((float(ax + 4), float(gy)), (float(ax + arena_w - 4), float(gy)), (54, 76, 112, 65), 1.0)
            else:
                pygame.draw.line(surf, (32, 46, 68), (ax + 4, gy), (ax + arena_w - 4, gy), width=1)

        # Header Banner di atas kotak arena
        hdr_w = max(440, min(sw - 40, max(460, arena_w)))
        hdr_h = 38
        hx = arena_cx - hdr_w // 2
        hy = ay - hdr_h - 14
        hdr_box = RenderCache.box(hdr_w, hdr_h, (12, 16, 28, 240), border=PALETTE["border_gold"], border_w=2, radius=6)
        self._draw_box_surface(surf, gl, hdr_box, ("puzzle_stab_hdr", hdr_w, hdr_h), hx, hy)

        left_txt = f"STABILIZE  //  {session.ability_name.upper()}"
        self._draw_text(
            surf,
            gl,
            left_txt,
            hx + 16,
            hy + (hdr_h - 16) // 2,
            size=14,
            color=PALETTE["accent_gold"],
            bold=True,
        )

        resolved_cnt = sum(1 for n in session.nodes if n.status == "resolved")
        right_txt = f"[ MOUSE ]  CATCH NODES   •   {resolved_cnt} / {session.total_iterations}"
        right_s = RenderCache.text(right_txt, size=14, color=(158, 242, 255), bold=True)
        self._draw_text(
            surf,
            gl,
            right_txt,
            hx + hdr_w - right_s.get_width() - 16,
            hy + (hdr_h - right_s.get_height()) // 2,
            size=14,
            color=(158, 242, 255),
            bold=True,
        )

        # Posisi layar Player Block
        bx = int(session.stabilize_block_nx * sw) + sx_off
        by = int(session.stabilize_block_ny * sh) + sy_off
        block_px = max(28, int(session.stabilize_block_size * sh))
        half_b = block_px // 2

        # Garis pemandu dari Block menuju Target Node aktif tertua (yang paling cepat memudar)
        oldest_pending = None
        for n in session.nodes:
            if n.is_summoned and n.status == "pending":
                oldest_pending = n
                break

        if oldest_pending is not None and not session.is_complete:
            tx = int(oldest_pending.nx * sw) + sx_off
            ty = int(oldest_pending.ny * sh) + sy_off
            if gl is not None:
                gl.draw_line((float(bx), float(by)), (float(tx), float(ty)), (255, 224, 112, 72), thickness=2.0)
            else:
                pygame.draw.line(surf, (120, 108, 64), (bx, by), (tx, ty), width=1)

        # Gambar semua Target Node yang sudah di-summon dan belum selesai
        node_r = max(12, int(controller.STABILIZE_NODE_RADIUS_NORM * sh))
        for node in session.nodes:
            if not node.is_summoned or node.status != "pending":
                continue

            nx = int(node.nx * sw) + sx_off
            ny = int(node.ny * sh) + sy_off
            life_u = max(0.0, min(1.0, node.fade_timer / max(0.001, node.fade_max)))
            is_perf_window = life_u >= controller.STABILIZE_PERFECT_RATIO

            # Warna & opasitas memudar seiring habisnya fade_timer
            fade_alpha = max(35, min(255, int(255 * (life_u ** 0.65))))
            ring_col = (255, 228, 118) if is_perf_window else (255, 112, 124)
            core_col = (118, 236, 255) if is_perf_window else (255, 142, 96)
            timer_r = max(node_r, int(node_r * (1.0 + 1.45 * life_u)))

            if gl is not None:
                self._gl_draw_ring(gl, float(nx), float(ny), float(timer_r), (*ring_col, fade_alpha), thick=is_perf_window)
                self._gl_draw_disc(gl, float(nx), float(ny), float(node_r + 3), (*ring_col, int(fade_alpha * 0.35)))
                self._gl_draw_diamond(gl, float(nx), float(ny), float(node_r), (*core_col, fade_alpha))
                self._gl_draw_diamond(gl, float(nx), float(ny), float(node_r * 0.45), (255, 252, 238, fade_alpha))
            else:
                t_box = (timer_r + 6) * 2
                t_layer = pygame.Surface((t_box, t_box), pygame.SRCALPHA)
                tc = t_box // 2
                pygame.draw.circle(t_layer, (*ring_col, fade_alpha), (tc, tc), timer_r, width=3 if is_perf_window else 2)
                pygame.draw.circle(t_layer, (*core_col, fade_alpha), (tc, tc), node_r)
                pygame.draw.circle(t_layer, (255, 252, 238, fade_alpha), (tc, tc), max(4, node_r // 2))
                surf.blit(t_layer, (nx - tc, ny - tc))

            idx_str = str(node.index + 1)
            idx_s = RenderCache.text(idx_str, size=13, color=(12, 16, 26), bold=True)
            self._draw_text(
                surf,
                gl,
                idx_str,
                nx - idx_s.get_width() // 2,
                ny - idx_s.get_height() // 2,
                size=13,
                color=(12, 16, 26),
                bold=True,
                alpha_mult=fade_alpha / 255.0,
            )

        # Jejak gerak Player Block
        if len(session.pointer_trail) >= 2:
            for idx in range(len(session.pointer_trail) - 1):
                t0 = session.pointer_trail[idx]
                t1 = session.pointer_trail[idx + 1]
                alpha = int(130 * (t1[2] / 0.18))
                if alpha <= 4:
                    continue
                p0 = (int(t0[0] * sw) + sx_off, int(t0[1] * sh) + sy_off)
                p1 = (int(t1[0] * sw) + sx_off, int(t1[1] * sh) + sy_off)
                if gl is not None:
                    gl.draw_line((float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])), (138, 242, 255, alpha), thickness=6.0)
                else:
                    pygame.draw.line(surf, (138, 242, 255), p0, p1, width=4)

        # Player Stabilizer Block (Kotak yang digerakkan dengan mouse)
        block_rect = pygame.Rect(bx - half_b, by - half_b, block_px, block_px)
        blk_fill = (204, 194, 146, 205) if is_flashing else (108, 228, 255, 185)
        blk_rim = (232, 220, 174) if is_flashing else (255, 224, 112)

        if gl is not None:
            self._gl_draw_solid_rect(gl, block_rect.x - 4, block_rect.y - 4, block_px + 8, block_px + 8, (118, 232, 255, 55))
            self._gl_draw_solid_rect(gl, block_rect.x, block_rect.y, block_px, block_px, blk_fill)
            x0, y0, x1, y1 = float(block_rect.x), float(block_rect.y), float(block_rect.right), float(block_rect.bottom)
            gl.draw_line((x0, y0), (x1, y0), (*blk_rim, 255), thickness=3.0)
            gl.draw_line((x0, y1), (x1, y1), (*blk_rim, 255), thickness=3.0)
            gl.draw_line((x0, y0), (x0, y1), (*blk_rim, 255), thickness=3.0)
            gl.draw_line((x1, y0), (x1, y1), (*blk_rim, 255), thickness=3.0)
            self._gl_draw_diamond(gl, float(bx), float(by), float(block_px * 0.24), (255, 255, 248, 245))
        else:
            blk_surf = pygame.Surface((block_px, block_px), pygame.SRCALPHA)
            pygame.draw.rect(blk_surf, blk_fill, (0, 0, block_px, block_px), border_radius=6)
            pygame.draw.rect(blk_surf, blk_rim, (0, 0, block_px, block_px), width=3, border_radius=6)
            surf.blit(blk_surf, block_rect.topleft)
            self._draw_puzzle_diamond_pip(
                surf, gl, bx, by, radius=max(5, block_px // 5), fill=(255, 255, 248), border=blk_rim, active=True
            )

        # Pip Iterations di bawah kotak arena
        n = len(session.nodes)
        spacing = 30
        start_px = arena_cx - ((n - 1) * spacing) // 2
        pip_y = ay + arena_h + 24
        for i, node in enumerate(session.nodes):
            px_i = start_px + i * spacing
            if node.status == "resolved":
                col = GRADE_COLORS.get(node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                self._draw_puzzle_diamond_pip(
                    surf, gl, px_i, pip_y, radius=9, fill=col, border=(255, 252, 236), active=True
                )
            else:
                is_active_node = node.is_summoned
                self._draw_puzzle_diamond_pip(
                    surf,
                    gl,
                    px_i,
                    pip_y,
                    radius=9 if is_active_node else 6,
                    fill=(255, 228, 118) if is_active_node else (34, 40, 58),
                    border=PALETTE["accent_gold"],
                    active=is_active_node,
                )
