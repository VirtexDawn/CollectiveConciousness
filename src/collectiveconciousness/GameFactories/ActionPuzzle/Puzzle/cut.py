from __future__ import annotations

import math
from typing import Any, List, Optional, Tuple

import pygame

from typing import TYPE_CHECKING

from ..PuzzleModels import (
    ActionPuzzleSession,
    GRADE_COLORS,
    PuzzleHitGrade,
    PuzzleNodeState,
    PuzzleParticle,
)
from ....Factories.UIFactory import (
    PALETTE,
    RenderCache,
)

if TYPE_CHECKING:
    from ..PuzzleEngine import ActionPuzzleController


class CutPrecisionLogic:
    CUT_HEAD_PERFECT_TIME: float = 0.16

    CUT_HEAD_GOOD_TIME: float = 0.34

    CUT_FOLLOW_RADIUS_NORM: float = 0.076

    def _build_cut_session(
        self,
        ability_name: str,
        source_actor_id: str,
        target_actor_ids: List[str],
        count: int,
        chaos_t: float,
    ) -> ActionPuzzleSession:
        slider_pts, node_ts = self._generate_cut_slider_path(count)
        last_idx = max(0, len(slider_pts) - 1)
        nodes = [
            PuzzleNodeState(
                index=i,
                target_pos=nt,
                nx=slider_pts[int(nt * last_idx)][0] if slider_pts else 0.50,
                ny=slider_pts[int(nt * last_idx)][1] if slider_pts else 0.50,
            )
            for i, nt in enumerate(node_ts)
        ]

        path_len = sum(
            self._aspect_dist(slider_pts[idx], slider_pts[idx - 1])
            for idx in range(1, len(slider_pts))
        )

        head_px, head_py = slider_pts[0] if slider_pts else (0.50, 0.50)
        target_speed = 0.42 + 0.34 * (chaos_t ** 0.75)
        slide_dur = max(0.65, path_len / max(0.20, target_speed))
        head_dur = 0.85 - 0.30 * (chaos_t ** 0.75)
        follow_r = self.CUT_FOLLOW_RADIUS_NORM - 0.018 * chaos_t

        # Flash awal CutPrecision dikurangi sedikit (0.12s) agar tidak terlalu menyilaukan
        session = ActionPuzzleSession(
            puzzle_type="CutPrecision",
            ability_name=ability_name,
            source_actor_id=source_actor_id,
            target_actor_ids=target_actor_ids,
            total_iterations=count,
            nodes=nodes,
            entrance_timer=0.28,
            slider_points=slider_pts,
            slider_node_t=node_ts,
            slider_progress=0.0,
            slider_duration=slide_dur,
            slider_head_started=False,
            slider_head_approach=0.0,
            slider_head_duration=head_dur,
            slider_follow_radius=follow_r,
            pointer_nx=head_px,
            pointer_ny=head_py,
            screen_flash_timer=0.12,
            screen_flash_max=0.12,
            screen_flash_color=(245, 216, 132),
            shake_timer=0.12,
            shake_intensity=3.2 + 1.5 * chaos_t,
        )
        self._spawn_shockwave(session, head_px, head_py, 24.0, 185.0, (118, 226, 255), life=0.36, width=4)
        return session

    def _generate_cut_slider_path(self, count: int) -> Tuple[List[Tuple[float, float]], List[float]]:
        """Menghasilkan lintasan slider Catmull-Rom dengan panjang busur seragam."""
        if count == 1:
            return [(0.50, 0.50)] * 32, [0.0]

        chaos_t = self._chaos_factor(count)
        bends = min(11, max(2, count + int(chaos_t * 3)))

        min_x, max_x = 0.28 - 0.16 * chaos_t, 0.72 + 0.16 * chaos_t
        min_y, max_y = 0.40 - 0.18 * chaos_t, 0.60 + 0.18 * chaos_t

        heading = (
            self._rng.choice([0.0, math.pi]) + self._rng.uniform(-0.45, 0.45)
            if chaos_t < 0.25
            else self._rng.uniform(0.0, math.tau)
        )

        ctrl: List[Tuple[float, float]] = [
            (self._rng.uniform(min_x + 0.06, max_x - 0.06), self._rng.uniform(min_y + 0.04, max_y - 0.04))
        ]

        min_turn = math.radians(28.0 + 12.0 * chaos_t)
        max_turn = math.radians(65.0 + 25.0 * chaos_t)
        turn_sign = self._rng.choice([-1.0, 1.0])
        base_step = 0.22 + 0.10 * chaos_t

        for _ in range(bends):
            if self._rng.random() < (0.35 + 0.15 * chaos_t):
                turn_sign *= -1.0

            heading += turn_sign * self._rng.uniform(min_turn, max_turn)
            step_len = base_step * self._rng.uniform(0.75, 1.15)
            cur_x, cur_y = ctrl[-1]

            for _ in range(7):
                nx = cur_x + (math.cos(heading) * step_len) * self.INV_ASPECT_RATIO
                ny = cur_y + math.sin(heading) * step_len
                if nx < min_x or nx > max_x:
                    heading = math.pi - heading
                if ny < min_y or ny > max_y:
                    heading = -heading
                nx = max(min_x, min(max_x, cur_x + (math.cos(heading) * step_len) * self.INV_ASPECT_RATIO))
                ny = max(min_y, min(max_y, cur_y + math.sin(heading) * step_len))
                if all(self._aspect_dist((nx, ny), prev) >= 0.09 for prev in ctrl[-2:]):
                    break
                heading += turn_sign * math.radians(35.0)

            ctrl.append((nx, ny))

        # Catmull-Rom Spline Interpolation
        raw_pts: List[Tuple[float, float]] = []
        padded = [ctrl[0], *ctrl, ctrl[-1]]
        samples_per_seg = 44
        inv_samples = 1.0 / float(samples_per_seg)

        for s in range(len(ctrl) - 1):
            p0, p1, p2, p3 = padded[s], padded[s + 1], padded[s + 2], padded[s + 3]
            for k in range(samples_per_seg):
                t = k * inv_samples
                t2 = t * t
                t3 = t2 * t
                x = 0.5 * (
                    (2.0 * p1[0])
                    + (-p0[0] + p2[0]) * t
                    + (2.0 * p0[0] - 5.0 * p1[0] + 4.0 * p2[0] - p3[0]) * t2
                    + (-p0[0] + 3.0 * p1[0] - 3.0 * p2[0] + p3[0]) * t3
                )
                y = 0.5 * (
                    (2.0 * p1[1])
                    + (-p0[1] + p2[1]) * t
                    + (2.0 * p0[1] - 5.0 * p1[1] + 4.0 * p2[1] - p3[1]) * t2
                    + (-p0[1] + 3.0 * p1[1] - 3.0 * p2[1] + p3[1]) * t3
                )
                raw_pts.append((max(min_x, min(max_x, x)), max(min_y, min(max_y, y))))
        raw_pts.append(ctrl[-1])

        # Arc-length resampling untuk kecepatan bola slider yang konstan
        cum_dist = [0.0]
        for i in range(1, len(raw_pts)):
            cum_dist.append(cum_dist[-1] + self._aspect_dist(raw_pts[i], raw_pts[i - 1]))

        total_len = max(1e-5, cum_dist[-1])
        target_samples = 180
        uniform_pts: List[Tuple[float, float]] = []
        j = 0
        for i in range(target_samples + 1):
            d = (i / float(target_samples)) * total_len
            while j < len(cum_dist) - 2 and cum_dist[j + 1] < d:
                j += 1
            seg_len = max(1e-6, cum_dist[j + 1] - cum_dist[j])
            alpha = max(0.0, min(1.0, (d - cum_dist[j]) / seg_len))
            ux = raw_pts[j][0] + (raw_pts[j + 1][0] - raw_pts[j][0]) * alpha
            uy = raw_pts[j][1] + (raw_pts[j + 1][1] - raw_pts[j][1]) * alpha
            uniform_pts.append((ux, uy))

        node_t = [i / float(count - 1) for i in range(count)]
        return uniform_pts, node_t

    @staticmethod
    def sample_slider_point(session: ActionPuzzleSession, t: float) -> Tuple[float, float]:
        pts = session.slider_points
        if not pts:
            return (0.50, 0.50)
        clamped = max(0.0, min(1.0, float(t)))
        idx_f = clamped * (len(pts) - 1)
        i0 = int(idx_f)
        i1 = min(len(pts) - 1, i0 + 1)
        frac = idx_f - i0
        return (
            pts[i0][0] + (pts[i1][0] - pts[i0][0]) * frac,
            pts[i0][1] + (pts[i1][1] - pts[i0][1]) * frac,
        )

    def _trigger_cut_head(self, session: ActionPuzzleSession) -> Optional[str]:
        if session.slider_head_started or session.active_node_idx >= len(session.nodes):
            return None

        node = session.nodes[0]
        head_pt = self.sample_slider_point(session, 0.0)
        time_err = abs(session.slider_head_approach - 1.0)
        dist_err = self._aspect_dist((session.pointer_nx, session.pointer_ny), head_pt)

        match True:
            case _ if dist_err > session.slider_follow_radius * 1.45:
                grade = PuzzleHitGrade.MISS
            case _ if time_err <= self.CUT_HEAD_PERFECT_TIME and dist_err <= session.slider_follow_radius * 0.95:
                grade = PuzzleHitGrade.PERFECT
            case _ if time_err <= self.CUT_HEAD_GOOD_TIME:
                grade = PuzzleHitGrade.GOOD
            case _:
                grade = PuzzleHitGrade.MISS

        session.slider_head_started = True
        session.slider_progress = 0.0
        self._resolve_node(session, node, grade, accuracy_error=max(time_err, dist_err))
        return grade

    def _update_cut_precision(self, session: ActionPuzzleSession, safe_dt: float, holding: bool, just_pressed: bool):
        if session.active_node_idx >= len(session.nodes):
            return

        if not session.slider_head_started:
            session.slider_head_approach += safe_dt / max(0.45, session.slider_head_duration)
            if just_pressed:
                session.input_flash_timer = 0.16
                self._trigger_cut_head(session)
            elif session.slider_head_approach >= 1.35:
                session.slider_head_started = True
                session.slider_progress = 0.0
                self._resolve_node(session, session.nodes[0], PuzzleHitGrade.MISS, accuracy_error=1.0)
            return

        session.slider_progress += safe_dt / max(0.55, session.slider_duration)
        ball_pt = self.sample_slider_point(session, session.slider_progress)
        dist = self._aspect_dist((session.pointer_nx, session.pointer_ny), ball_pt)
        is_tracking = holding and (dist <= session.slider_follow_radius * 1.25)
        session.slider_tracking_active = is_tracking

        if is_tracking:
            session.slider_spark_timer -= safe_dt
            if session.slider_spark_timer <= 0.0 and len(session.particles) < self.MAX_ACTIVE_PARTICLES:
                session.slider_spark_timer = 0.048
                ang = self._rng.uniform(0.0, math.tau)
                spd = self._rng.uniform(0.05, 0.16)
                session.particles.append(
                    PuzzleParticle(
                        nx=ball_pt[0],
                        ny=ball_pt[1],
                        vx=math.cos(ang) * spd,
                        vy=math.sin(ang) * spd,
                        size=self._rng.uniform(3.5, 6.2),
                        color=(255, 232, 128) if dist <= session.slider_follow_radius * 0.72 else (118, 232, 255),
                        life=0.26,
                        max_life=0.26,
                        gravity=0.18,
                        shape="spark",
                    )
                )

        while session.active_node_idx < len(session.nodes):
            idx = session.active_node_idx
            target_t = session.slider_node_t[idx] if idx < len(session.slider_node_t) else 1.0
            if session.slider_progress < target_t:
                break

            node = session.nodes[idx]
            tick_pt = self.sample_slider_point(session, target_t)
            node.nx, node.ny = tick_pt
            tick_dist = self._aspect_dist((session.pointer_nx, session.pointer_ny), tick_pt)

            match True:
                case _ if holding and tick_dist <= session.slider_follow_radius * 0.75:
                    grade = PuzzleHitGrade.PERFECT
                case _ if holding and tick_dist <= session.slider_follow_radius * 1.28:
                    grade = PuzzleHitGrade.GOOD
                case _:
                    grade = PuzzleHitGrade.MISS

            self._resolve_node(session, node, grade, accuracy_error=tick_dist)

class CutPrecisionRenderer:
    def _draw_cut_precision(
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
        pts = session.slider_points
        if not pts:
            return

        screen_pts = [(int(p[0] * sw) + sx_off, int(p[1] * sh) + sy_off) for p in pts]
        head_x, head_y = screen_pts[0]
        tail_x, tail_y = screen_pts[-1]
        circle_r = max(24, int(sh * 0.046))
        track_outer_r = circle_r + 5
        track_inner_r = max(16, circle_r - 3)

        hdr_w = 500
        hdr_h = 40
        hx = sw // 2 - hdr_w // 2 + sx_off
        hy = int(sh * 0.24) + sy_off
        hdr_box = RenderCache.box(hdr_w, hdr_h, (12, 16, 28, 238), border=PALETTE["border_gold"], border_w=2, radius=6)
        self._draw_box_surface(surf, gl, hdr_box, ("puzzle_cut_hdr", hdr_w, hdr_h), hx, hy)

        hdr_txt = f"CUT PRECISION  //  {session.ability_name.upper()}  [ HOLD PEN / LMB ]"
        hdr_s = RenderCache.text(hdr_txt, size=14, color=PALETTE["accent_gold"], bold=True, max_width=hdr_w - 24)
        self._draw_text(
            surf,
            gl,
            hdr_txt,
            hx + (hdr_w - hdr_s.get_width()) // 2,
            hy + (hdr_h - hdr_s.get_height()) // 2,
            size=14,
            color=PALETTE["accent_gold"],
            bold=True,
            max_width=hdr_w - 24,
        )

        if len(screen_pts) >= 2:
            if gl is not None:
                for i in range(len(screen_pts)):
                    px_i, py_i = screen_pts[i]
                    self._gl_draw_disc(gl, float(px_i), float(py_i), float(track_outer_r), (56, 178, 255, 225))
                for i in range(len(screen_pts)):
                    px_i, py_i = screen_pts[i]
                    self._gl_draw_disc(gl, float(px_i), float(py_i), float(track_inner_r), (146, 28, 42, 240))
                for i in range(len(screen_pts) - 1):
                    p0 = screen_pts[i]
                    p1 = screen_pts[i + 1]
                    gl.draw_line((float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])), (255, 214, 138, 120), thickness=2.0)
            else:
                for px_i, py_i in screen_pts:
                    pygame.draw.circle(surf, (56, 178, 255), (px_i, py_i), track_outer_r)
                for px_i, py_i in screen_pts:
                    pygame.draw.circle(surf, (146, 28, 42), (px_i, py_i), track_inner_r)
                if len(screen_pts) >= 2:
                    pygame.draw.lines(surf, (255, 214, 138), False, screen_pts, width=2)

        if len(session.nodes) >= 2:
            end_node = session.nodes[-1]
            end_col = (
                GRADE_COLORS.get(end_node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                if end_node.status == "resolved"
                else (216, 36, 48)
            )
            if gl is not None:
                self._gl_draw_disc(gl, float(tail_x), float(tail_y), float(circle_r + 3), (245, 248, 255, 250))
                self._gl_draw_disc(gl, float(tail_x), float(tail_y), float(circle_r - 4), (*end_col, 255))
            else:
                pygame.draw.circle(surf, (245, 248, 255), (tail_x, tail_y), circle_r + 3)
                pygame.draw.circle(surf, end_col, (tail_x, tail_y), circle_r - 4)

        for i in range(1, max(1, len(session.nodes) - 1)):
            node = session.nodes[i]
            tx = int(node.nx * sw) + sx_off
            ty = int(node.ny * sh) + sy_off
            if node.status == "resolved":
                t_col = GRADE_COLORS.get(node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
                if gl is not None:
                    self._gl_draw_disc(gl, float(tx), float(ty), 9.0, (*t_col, 255))
                else:
                    pygame.draw.circle(surf, t_col, (tx, ty), 9)
            else:
                if gl is not None:
                    self._gl_draw_ring(gl, float(tx), float(ty), 8.0, (255, 255, 255, 235), thick=False)
                else:
                    pygame.draw.circle(surf, (255, 255, 255), (tx, ty), 8, width=3)

        head_node = session.nodes[0]
        head_col = (
            GRADE_COLORS.get(head_node.grade or PuzzleHitGrade.MISS, (255, 86, 104))
            if head_node.status == "resolved"
            else (224, 34, 46)
        )
        if gl is not None:
            self._gl_draw_disc(gl, float(head_x), float(head_y), float(circle_r + 4), (250, 252, 255, 255))
            self._gl_draw_disc(gl, float(head_x), float(head_y), float(circle_r - 4), (*head_col, 255))
        else:
            pygame.draw.circle(surf, (250, 252, 255), (head_x, head_y), circle_r + 4)
            pygame.draw.circle(surf, head_col, (head_x, head_y), circle_r - 4)

        num_s = RenderCache.text("1", size=24, color=(255, 255, 255), bold=True)
        self._draw_text(
            surf,
            gl,
            "1",
            head_x - num_s.get_width() // 2,
            head_y - num_s.get_height() // 2,
            size=24,
            color=(255, 255, 255),
            bold=True,
        )

        if not session.slider_head_started and not session.is_complete:
            app_u = max(0.0, min(1.3, session.slider_head_approach))
            scale = max(0.85, 2.55 - 1.55 * app_u)
            app_r = circle_r * scale
            app_col = (255, 234, 128, 245) if abs(app_u - 1.0) <= 0.16 else (255, 68, 78, 235)
            if gl is not None:
                self._gl_draw_ring(gl, float(head_x), float(head_y), float(app_r), app_col, thick=False)
            else:
                pygame.draw.circle(surf, app_col[:3], (head_x, head_y), int(app_r), width=4)

        if session.slider_head_started and not session.is_complete:
            bx_n, by_n = controller.sample_slider_point(session, session.slider_progress)
            bx = int(bx_n * sw) + sx_off
            by = int(by_n * sh) + sy_off
            follow_px = max(circle_r + 12, int(session.slider_follow_radius * sh))
            locked = session.slider_tracking_active
            f_col = (255, 232, 122) if locked else (108, 224, 255)

            if gl is not None:
                if locked:
                    self._gl_draw_disc(gl, float(bx), float(by), float(follow_px), (255, 228, 118, 52))
                self._gl_draw_ring(gl, float(bx), float(by), float(follow_px), (*f_col, 235), thick=locked)
                self._gl_draw_disc(gl, float(bx), float(by), float(circle_r - 5), (255, 248, 226, 245))
                self._gl_draw_disc(gl, float(bx), float(by), float(circle_r - 11), (*f_col, 255))
            else:
                if locked:
                    glow = pygame.Surface((follow_px * 2 + 4, follow_px * 2 + 4), pygame.SRCALPHA)
                    pygame.draw.circle(glow, (255, 228, 118, 55), (follow_px + 2, follow_px + 2), follow_px)
                    surf.blit(glow, (bx - follow_px - 2, by - follow_px - 2))
                pygame.draw.circle(surf, f_col, (bx, by), follow_px, width=4 if locked else 2)
                pygame.draw.circle(surf, (255, 248, 226), (bx, by), circle_r - 5)
                pygame.draw.circle(surf, f_col, (bx, by), circle_r - 11)

        if len(session.pointer_trail) >= 2:
            for idx in range(len(session.pointer_trail) - 1):
                t0 = session.pointer_trail[idx]
                t1 = session.pointer_trail[idx + 1]
                alpha = int(190 * (t1[2] / 0.22))
                if alpha <= 5:
                    continue
                p0 = (int(t0[0] * sw) + sx_off, int(t0[1] * sh) + sy_off)
                p1 = (int(t1[0] * sw) + sx_off, int(t1[1] * sh) + sy_off)
                trail_col = (255, 236, 142, alpha) if session.is_holding_input else (128, 224, 255, alpha // 2)
                if gl is not None:
                    gl.draw_line((float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])), trail_col, thickness=5.0 if session.is_holding_input else 2.5)
                else:
                    pygame.draw.line(surf, trail_col[:3], p0, p1, width=4 if session.is_holding_input else 2)

        cur_x = int(session.pointer_nx * sw) + sx_off
        cur_y = int(session.pointer_ny * sh) + sy_off
        nib_col = (255, 236, 132) if session.is_holding_input else (240, 246, 255)
        if gl is not None:
            self._gl_draw_ring(gl, float(cur_x), float(cur_y), 14.0 if session.is_holding_input else 11.0, (*nib_col, 240), thick=False)
            self._gl_draw_diamond(gl, float(cur_x), float(cur_y), 6.0, (*nib_col, 255))
        else:
            pygame.draw.circle(surf, nib_col, (cur_x, cur_y), 13 if session.is_holding_input else 10, width=2)
            self._draw_puzzle_diamond_pip(
                surf, gl, cur_x, cur_y, radius=6, fill=nib_col, border=(20, 24, 36), active=True
            )

        n = len(session.nodes)
        spacing = 32
        start_px = (sw // 2 + sx_off) - ((n - 1) * spacing) // 2
        pip_y = int(sh * 0.72) + sy_off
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
