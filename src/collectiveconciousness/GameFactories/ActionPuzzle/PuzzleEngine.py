from __future__ import annotations

import math
import random
import pygame
from typing import Callable, List, Optional, Tuple
from .PuzzleModels import (
    ActionPuzzleSession,
    GRADE_COLORS,
    PuzzleHitGrade,
    PuzzleNodeState,
    PuzzleOutcome,
    PuzzleParticle,
    PuzzleResultSummary,
    PuzzleShockwave,
    PuzzleSlashEffect,
)
from ...SFXManager import get_sfx_manager


class ActionPuzzleController:
    """Engine Action Command dengan dukungan LinePrecision, DirectPrecision, StabilizePrecision, & CutPrecision."""

    # Toleransi LinePrecision (berbasis posisi ter-normalisasi 0.0..1.0 pada track)
    LINE_PERFECT_WINDOW: float = 0.020
    LINE_GOOD_WINDOW: float = 0.090
    LINE_EARLY_PENALTY_WINDOW: float = 0.22

    # Toleransi DirectPrecision (berbasis skala cincin menyusut menuju target_scale = 1.00)
    RING_START_SCALE: float = 3.40
    RING_END_SCALE: float = 0.52
    RING_TARGET_SCALE: float = 1.00
    RING_PERFECT_TOLERANCE: float = 0.15
    RING_GOOD_TOLERANCE: float = 0.36

    # Konstanta StabilizePrecision (Mouse Block + Summoned Target Nodes)
    STABILIZE_ARENA_CENTER_X: float = 0.50
    STABILIZE_ARENA_CENTER_Y: float = 0.51
    STABILIZE_NODE_RADIUS_NORM: float = 0.024  # Radius Target Node terhadap tinggi layar (sh)
    STABILIZE_PERFECT_RATIO: float = 0.35      # Sisa waktu >= 35% -> PERFECT, < 35% -> GOOD

    # Konstanta CutPrecision (osu! Slider dengan Pen)
    CUT_HEAD_PERFECT_TIME: float = 0.16
    CUT_HEAD_GOOD_TIME: float = 0.34
    CUT_FOLLOW_RADIUS_NORM: float = 0.076  # Radius follow circle terhadap tinggi layar (sh)

    COMPLETION_HOLD_DURATION: float = 1.02

    def __init__(
        self,
        on_node_resolved: Optional[Callable[[ActionPuzzleSession, PuzzleNodeState], None]] = None,
        on_puzzle_completed: Optional[Callable[[ActionPuzzleSession, PuzzleResultSummary], None]] = None,
    ):
        self.active_session: Optional[ActionPuzzleSession] = None
        self.on_node_resolved = on_node_resolved
        self.on_puzzle_completed = on_puzzle_completed
        self._rng = random.Random()
        self._explicit_hold: Optional[bool] = None
        self._explicit_pointer: Optional[Tuple[float, float]] = None
        self._prev_hold_state: bool = False

    @property
    def is_active(self) -> bool:
        return self.active_session is not None

    def clear(self):
        self.active_session = None
        self._explicit_hold = None
        self._explicit_pointer = None
        self._prev_hold_state = False

    def set_hold_input(self, is_holding: bool):
        """Hook opsional bila input loop game ingin mengirim status tahan tombol/pen secara eksplisit."""
        self._explicit_hold = bool(is_holding)

    def set_pointer_pos(self, nx: float, ny: float):
        """Hook opsional untuk koordinat pen/mouse ter-normalisasi (0.0..1.0)."""
        self._explicit_pointer = (max(0.0, min(1.0, float(nx))), max(0.0, min(1.0, float(ny))))

    def get_shake_offset(self) -> Tuple[int, int]:
        session = self.active_session
        if session is None or session.shake_timer <= 0.0 or session.shake_intensity <= 0.1:
            return (0, 0)
        amp = session.shake_intensity * min(1.0, session.shake_timer / 0.14)
        dx = int(math.sin(session.elapsed * 95.0) * amp)
        dy = int(math.cos(session.elapsed * 112.0) * amp * 0.75)
        return (dx, dy)

    @staticmethod
    def _chaos_factor(iterations: int) -> float:
        """Kurva kesulitan ternormalisasi (0.0 pada 1 iter, ~0.22 pada 3 iter, 1.0 pada 10+ iter)."""
        return min(1.0, max(0.0, (float(iterations) - 1.0) / 9.0))

    @staticmethod
    def normalize_puzzle_type(raw_puzzle: str) -> str:
        clean = (raw_puzzle or "").strip()
        if not clean:
            return ""
        low = clean.lower().replace("_", "").replace("-", "").replace(" ", "")
        if "stabilize" in low or "fish" in low or "stardew" in low:
            return "StabilizePrecision"
        if "cut" in low or "slider" in low or "osu" in low or "pen" in low or "trace" in low:
            return "CutPrecision"
        if "direct" in low or "ring" in low or "ranged" in low:
            return "DirectPrecision"
        if "line" in low or "bar" in low or "melee" in low:
            return "LinePrecision"
        return clean

    def _summon_stabilize_node(self, session: ActionPuzzleSession, node: PuzzleNodeState):
        """Memunculkan Target Node pada posisi acak yang adil di dalam area kotak terbuka."""
        half_ny = self.STABILIZE_NODE_RADIUS_NORM + 0.016
        half_nx = half_ny / 1.7778

        min_x = self.STABILIZE_ARENA_CENTER_X - session.arena_w * 0.5 + half_nx
        max_x = self.STABILIZE_ARENA_CENTER_X + session.arena_w * 0.5 - half_nx
        min_y = self.STABILIZE_ARENA_CENTER_Y - session.arena_h * 0.5 + half_ny
        max_y = self.STABILIZE_ARENA_CENTER_Y + session.arena_h * 0.5 - half_ny

        if max_x <= min_x:
            min_x = max_x = self.STABILIZE_ARENA_CENTER_X
        if max_y <= min_y:
            min_y = max_y = self.STABILIZE_ARENA_CENTER_Y

        prev_pt = (session.stabilize_block_nx, session.stabilize_block_ny)
        if node.index > 0:
            prev_node = session.nodes[node.index - 1]
            prev_pt = (prev_node.nx, prev_node.ny)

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

    def _generate_cut_slider_path(self, count: int) -> Tuple[List[Tuple[float, float]], List[float]]:
        """Menghasilkan lintasan slider yang makin acak, berbalik arah (switchback), dan melingkar seiring iterations."""
        if count == 1:
            pts = [(0.50, 0.50)] * 32
            return pts, [0.0]

        chaos_t = self._chaos_factor(count)
        # Jumlah titik belok bertambah seiring iterasi (2 tikungan di awal -> hingga 11 tikungan liar)
        bends = min(11, max(2, count + int(chaos_t * 3)))

        # Area bermain melebar seiring chaos_t (tetap aman di antara header 0.28 dan pips 0.72)
        min_x = 0.28 - 0.10 * chaos_t
        max_x = 0.72 + 0.10 * chaos_t
        min_y = 0.40 - 0.08 * chaos_t
        max_y = 0.60 + 0.08 * chaos_t

        # Sudut awal acak (tidak selalu dari kiri ke kanan saat chaos tinggi)
        if chaos_t < 0.25:
            heading = self._rng.choice([0.0, math.pi]) + self._rng.uniform(-0.45, 0.45)
        else:
            heading = self._rng.uniform(0.0, math.tau)

        # Titik awal acak di dalam zona aman
        start_x = self._rng.uniform(min_x + 0.06, max_x - 0.06)
        start_y = self._rng.uniform(min_y + 0.04, max_y - 0.04)
        ctrl: List[Tuple[float, float]] = [(start_x, start_y)]

        # Parameter belokan: makin tinggi chaos_t, sudut belok makin tajam & panjang segmen makin variatif
        min_turn = math.radians(28.0 + 42.0 * chaos_t)
        max_turn = math.radians(65.0 + 95.0 * chaos_t)  # Hingga ~160 derajat (hairpin / berbalik arah!)
        turn_sign = self._rng.choice([-1.0, 1.0])

        for i in range(bends):
            # Peluang membalik arah putaran agar jalur tidak sekadar spiral searah, melainkan zig-zag liar
            if self._rng.random() < (0.45 + 0.40 * chaos_t):
                turn_sign *= -1.0

            delta_ang = turn_sign * self._rng.uniform(min_turn, max_turn)
            heading += delta_ang

            # Panjang langkah segmen dalam ruang ternormalisasi terkoreksi rasio 16:9
            base_step = 0.22 + 0.16 * chaos_t
            step_len = base_step * self._rng.uniform(0.65, 1.25)

            cur_x, cur_y = ctrl[-1]
            # Prediksi posisi baru (dx dibagi 1.7778 agar kecepatan visual horizontal & vertikal seimbang)
            nx = cur_x + (math.cos(heading) * step_len) / 1.7778
            ny = cur_y + math.sin(heading) * step_len

            # Jika menabrak batas arena, pantulkan heading ke arah pusat layar secara acak
            if nx < min_x or nx > max_x or ny < min_y or ny > max_y:
                to_center = math.atan2(0.50 - cur_y, (0.50 - cur_x) * 1.7778)
                heading = to_center + self._rng.uniform(-0.65, 0.65)
                nx = max(min_x, min(max_x, cur_x + (math.cos(heading) * step_len) / 1.7778))
                ny = max(min_y, min(max_y, cur_y + math.sin(heading) * step_len))

            # Pastikan titik kontrol baru tidak terlalu menumpuk dengan 2 titik terakhir
            for _ in range(6):
                too_close = any(self._aspect_dist((nx, ny), prev) < 0.09 for prev in ctrl[-2:])
                if not too_close:
                    break
                heading += turn_sign * math.radians(55.0)
                nx = max(min_x, min(max_x, cur_x + (math.cos(heading) * step_len) / 1.7778))
                ny = max(min_y, min(max_y, cur_y + math.sin(heading) * step_len))

            ctrl.append((nx, ny))

        # Interpolasi Catmull-Rom Spline untuk menghasilkan kurva mulus dari titik-titik acak
        raw_pts: List[Tuple[float, float]] = []
        padded = [ctrl[0]] + ctrl + [ctrl[-1]]
        segs = len(ctrl) - 1
        samples_per_seg = 44
        for s in range(segs):
            p0, p1, p2, p3 = padded[s], padded[s + 1], padded[s + 2], padded[s + 3]
            for k in range(samples_per_seg):
                t = k / float(samples_per_seg)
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

        # Resampling jarak tempuh seragam (arc-length parameterization) agar kecepatan bola slider konsisten
        cum_dist = [0.0]
        for i in range(1, len(raw_pts)):
            dx = (raw_pts[i][0] - raw_pts[i - 1][0]) * 1.7778
            dy = raw_pts[i][1] - raw_pts[i - 1][1]
            cum_dist.append(cum_dist[-1] + math.hypot(dx, dy))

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
        x = pts[i0][0] + (pts[i1][0] - pts[i0][0]) * frac
        y = pts[i0][1] + (pts[i1][1] - pts[i0][1]) * frac
        return (x, y)

    def start_session(
        self,
        puzzle_type: str,
        ability_name: str,
        source_actor_id: str,
        target_actor_ids: List[str],
        iterations: int,
    ) -> Optional[ActionPuzzleSession]:
        norm_type = self.normalize_puzzle_type(puzzle_type)
        if not norm_type:
            self.active_session = None
            return None

        self._prev_hold_state = False
        count = max(1, int(iterations))
        chaos_t = self._chaos_factor(count)
        nodes: List[PuzzleNodeState] = []

        if norm_type == "StabilizePrecision":
            for i in range(count):
                nodes.append(
                    PuzzleNodeState(
                        index=i,
                        target_pos=0.50,
                        nx=self.STABILIZE_ARENA_CENTER_X,
                        ny=self.STABILIZE_ARENA_CENTER_Y,
                        is_summoned=False,
                    )
                )

            # Luas area kotak terbuka membesar seiring jumlah iterations:
            # 1 iter -> 0.28 x 0.30 | 3 iter -> 0.46 x 0.41 | 10 iter -> 0.64 x 0.52
            arena_w = 0.28 + 0.36 * (chaos_t ** 0.45)
            arena_h = 0.30 + 0.22 * (chaos_t ** 0.45)
            block_size = 0.058 - 0.010 * chaos_t

            # 1. Spam spawn interval: turun drastis agar multi-hit tidak memakan waktu lama
            # 1 iter -> 0.42s | 3 iter -> 0.27s | 5 iter -> 0.21s | 10 iter -> 0.16s | 20 iter -> 0.12s
            spawn_interval = 0.08 + 0.34 / (1.0 + 0.38 * (count - 1))

            # 2. Semakin banyak iterations semakin cepat despawn (dengan batas bawah aman 0.58s)
            # 1 iter -> 1.20s | 3 iter -> 0.99s | 5 iter -> 0.89s | 10 iter -> 0.77s | 20 iter -> 0.69s
            node_lifetime = 0.58 + 0.62 / (1.0 + 0.25 * (count - 1))

            session = ActionPuzzleSession(
                puzzle_type="StabilizePrecision",
                ability_name=ability_name,
                source_actor_id=source_actor_id,
                target_actor_ids=list(target_actor_ids),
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
                shake_timer=0.14,
                shake_intensity=8.5 + 4.5 * chaos_t,
            )
            # Langsung summon Target Node pertama agar aksi langsung dimulai tanpa jeda kosong
            self._summon_stabilize_node(session, nodes[0])
            self._spawn_shockwave(
                session,
                self.STABILIZE_ARENA_CENTER_X,
                self.STABILIZE_ARENA_CENTER_Y,
                24.0,
                210.0,
                (118, 232, 255),
                life=0.36,
                width=4,
            )

        elif norm_type == "CutPrecision":
            slider_pts, node_ts = self._generate_cut_slider_path(count)
            for i, nt in enumerate(node_ts):
                px, py = (
                    slider_pts[int(nt * (len(slider_pts) - 1))]
                    if slider_pts
                    else (0.50, 0.50)
                )
                nodes.append(PuzzleNodeState(index=i, target_pos=nt, nx=px, ny=py))

            # Hitung panjang total kurva untuk menjaga kecepatan geser kursor tetap realistis
            path_len = 0.0
            for idx in range(1, len(slider_pts)):
                dx = (slider_pts[idx][0] - slider_pts[idx - 1][0]) * 1.7778
                dy = slider_pts[idx][1] - slider_pts[idx - 1][1]
                path_len += math.hypot(dx, dy)

            head_px, head_py = slider_pts[0] if slider_pts else (0.50, 0.50)
            target_speed = 0.42 + 0.34 * (chaos_t ** 0.75)
            slide_dur = max(0.65, path_len / max(0.20, target_speed))
            head_dur = 0.85 - 0.30 * (chaos_t ** 0.75)
            follow_r = self.CUT_FOLLOW_RADIUS_NORM - 0.018 * chaos_t

            session = ActionPuzzleSession(
                puzzle_type="CutPrecision",
                ability_name=ability_name,
                source_actor_id=source_actor_id,
                target_actor_ids=list(target_actor_ids),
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
                screen_flash_timer=0.18,
                screen_flash_max=0.18,
                screen_flash_color=(255, 226, 138),
                shake_timer=0.14,
                shake_intensity=9.5 + 5.5 * chaos_t,
            )
            self._spawn_shockwave(session, head_px, head_py, 24.0, 200.0, (118, 226, 255), life=0.36, width=4)

        elif norm_type == "DirectPrecision":
            for i in range(count):
                nodes.append(PuzzleNodeState(index=i, target_pos=1.0, nx=0.50, ny=0.47))
            session = ActionPuzzleSession(
                puzzle_type="DirectPrecision",
                ability_name=ability_name,
                source_actor_id=source_actor_id,
                target_actor_ids=list(target_actor_ids),
                total_iterations=count,
                nodes=nodes,
                entrance_timer=0.3,
                ring_progress=0.0,
                ring_cycle_duration=3 / iterations,
                screen_flash_timer=0.18,
                screen_flash_max=0.18,
                screen_flash_color=(255, 226, 138),
                shake_timer=0.14,
                shake_intensity=9.5,
            )
            self._spawn_shockwave(session, 0.50, 0.47, 26.0, 210.0, (255, 224, 112), life=0.36, width=4)

        else:
            if count == 1:
                positions = [0.58]
            else:
                start_p = 0.25
                end_p = 0.88
                step = (end_p - start_p) / float(count - 1)
                positions = [start_p + i * step for i in range(count)]

            for i, pos in enumerate(positions):
                nodes.append(PuzzleNodeState(index=i, target_pos=pos, nx=0.16 + pos * 0.68, ny=0.50))

            sweep_dur = (0.88 + count * 0.88) / iterations * 1.1
            session = ActionPuzzleSession(
                puzzle_type="LinePrecision",
                ability_name=ability_name,
                source_actor_id=source_actor_id,
                target_actor_ids=list(target_actor_ids),
                total_iterations=count,
                nodes=nodes,
                entrance_timer=0.26,
                cursor=0.0,
                sweep_duration=sweep_dur,
                screen_flash_timer=0.18,
                screen_flash_max=0.18,
                screen_flash_color=(255, 226, 138),
                shake_timer=0.14,
                shake_intensity=16.5,
            )
            self._spawn_shockwave(session, 0.50, 0.50, 24.0, 220.0, (255, 224, 112), life=0.36, width=4)

        self.active_session = session
        return session

    def get_current_ring_scale(self, session: ActionPuzzleSession) -> float:
        prog = max(0.0, min(1.0, session.ring_progress))
        return self.RING_START_SCALE + (self.RING_END_SCALE - self.RING_START_SCALE) * prog

    def _poll_live_inputs(self, session: ActionPuzzleSession, safe_dt: float) -> Tuple[bool, bool]:
        """Mengambil status hold (SPACE / LMB) dan koordinat pointer/pen terbaru."""
        holding = False
        if self._explicit_hold is not None:
            holding = self._explicit_hold
        else:
            try:
                keys = pygame.key.get_pressed()
                if keys[pygame.K_SPACE]:
                    holding = True
            except Exception:
                pass
            try:
                mouse_btns = pygame.mouse.get_pressed(num_buttons=3)
                if mouse_btns[0]:
                    holding = True
            except Exception:
                pass

        if self._explicit_pointer is not None:
            session.pointer_nx, session.pointer_ny = self._explicit_pointer
        else:
            try:
                disp = pygame.display.get_surface()
                if disp is not None:
                    sw, sh = disp.get_size()
                    if sw > 0 and sh > 0:
                        mx, my = pygame.mouse.get_pos()
                        session.pointer_nx = max(0.0, min(1.0, mx / float(sw)))
                        session.pointer_ny = max(0.0, min(1.0, my / float(sh)))
            except Exception:
                pass

        just_pressed = holding and not self._prev_hold_state
        self._prev_hold_state = holding
        session.is_holding_input = holding

        # Perbarui jejak pointer untuk CutPrecision & StabilizePrecision
        if session.puzzle_type in ("CutPrecision", "StabilizePrecision"):
            if session.pointer_trail:
                alive_trail: List[Tuple[float, float, float]] = []
                for tx, ty, tlife in session.pointer_trail:
                    nl = tlife - safe_dt
                    if nl > 0.0:
                        alive_trail.append((tx, ty, nl))
                session.pointer_trail = alive_trail
            trail_pt = (
                (session.stabilize_block_nx, session.stabilize_block_ny)
                if session.puzzle_type == "StabilizePrecision"
                else (session.pointer_nx, session.pointer_ny)
            )
            session.pointer_trail.append((trail_pt[0], trail_pt[1], 0.18))
            if len(session.pointer_trail) > 20:
                session.pointer_trail.pop(0)

        return holding, just_pressed

    @staticmethod
    def _aspect_dist(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
        """Jarak Euclidean terkoreksi rasio 16:9 sehingga lingkaran hitbox presisi secara visual."""
        dx = (p1[0] - p2[0]) * 1.7778
        dy = p1[1] - p2[1]
        return math.hypot(dx, dy)

    def _trigger_cut_head(self, session: ActionPuzzleSession) -> Optional[str]:
        if session.slider_head_started or session.active_node_idx >= len(session.nodes):
            return None

        node = session.nodes[0]
        head_pt = self.sample_slider_point(session, 0.0)
        time_err = abs(session.slider_head_approach - 1.0)
        dist_err = self._aspect_dist((session.pointer_nx, session.pointer_ny), head_pt)

        if dist_err > session.slider_follow_radius * 1.45:
            grade = PuzzleHitGrade.MISS
        elif time_err <= self.CUT_HEAD_PERFECT_TIME and dist_err <= session.slider_follow_radius * 0.95:
            grade = PuzzleHitGrade.PERFECT
        elif time_err <= self.CUT_HEAD_GOOD_TIME:
            grade = PuzzleHitGrade.GOOD
        else:
            grade = PuzzleHitGrade.MISS

        session.slider_head_started = True
        session.slider_progress = 0.0
        self._resolve_node(session, node, grade, accuracy_error=max(time_err, dist_err))
        return grade

    def submit_input(self) -> Optional[str]:
        """Dipanggil saat pemain menekan SPACE selama Action Puzzle aktif."""
        session = self.active_session
        if session is None or session.is_complete:
            return None

        if session.active_node_idx >= len(session.nodes):
            return None

        if session.puzzle_type == "StabilizePrecision":
            # StabilizePrecision digerakkan murni dengan mouse ke Target Node
            return None

        session.input_flash_timer = 0.22
        node = session.nodes[session.active_node_idx]

        if session.puzzle_type == "CutPrecision":
            if not session.slider_head_started:
                return self._trigger_cut_head(session)
            return None

        self._play_sfx("SwordSlash", nx=0.50, volume_scale=0.55, cooldown_ms=50, pitch_jitter=0.9)

        if session.puzzle_type == "DirectPrecision":
            cur_scale = self.get_current_ring_scale(session)
            err = abs(cur_scale - self.RING_TARGET_SCALE)
            if err <= self.RING_PERFECT_TOLERANCE:
                grade = PuzzleHitGrade.PERFECT
            elif err <= self.RING_GOOD_TOLERANCE:
                grade = PuzzleHitGrade.GOOD
            else:
                grade = PuzzleHitGrade.MISS
            self._resolve_node(session, node, grade, accuracy_error=err)
            return grade

        # LinePrecision
        err = abs(session.cursor - node.target_pos)
        if err <= self.LINE_PERFECT_WINDOW:
            grade = PuzzleHitGrade.PERFECT
        elif err <= self.LINE_GOOD_WINDOW:
            grade = PuzzleHitGrade.GOOD
        elif err <= self.LINE_EARLY_PENALTY_WINDOW:
            grade = PuzzleHitGrade.MISS
        else:
            grade = PuzzleHitGrade.MISS

        self._resolve_node(session, node, grade, accuracy_error=err)
        return grade

    def _update_vfx(self, session: ActionPuzzleSession, safe_dt: float):
        if session.entrance_timer > 0.0:
            session.entrance_timer = max(0.0, session.entrance_timer - safe_dt)
        if session.last_callout_timer > 0.0:
            session.last_callout_timer = max(0.0, session.last_callout_timer - safe_dt)
        if session.input_flash_timer > 0.0:
            session.input_flash_timer = max(0.0, session.input_flash_timer - safe_dt)
        if session.screen_flash_timer > 0.0:
            session.screen_flash_timer = max(0.0, session.screen_flash_timer - safe_dt)
        if session.shake_timer > 0.0:
            session.shake_timer = max(0.0, session.shake_timer - safe_dt)
        if session.verdict_timer > 0.0:
            session.verdict_timer = max(0.0, session.verdict_timer - safe_dt)
        if session.stabilize_catch_flash > 0.0:
            session.stabilize_catch_flash = max(0.0, session.stabilize_catch_flash - safe_dt)

        for n in session.nodes:
            if n.feedback_timer > 0.0:
                n.feedback_timer = max(0.0, n.feedback_timer - safe_dt)
            if n.pulse_timer > 0.0:
                n.pulse_timer = max(0.0, n.pulse_timer - safe_dt)

        if session.particles:
            alive_p: List[PuzzleParticle] = []
            for p in session.particles:
                p.life -= safe_dt
                if p.life > 0.0:
                    p.vy += p.gravity * safe_dt
                    p.nx += p.vx * safe_dt
                    p.ny += p.vy * safe_dt
                    p.vx *= max(0.0, 1.0 - 1.8 * safe_dt)
                    alive_p.append(p)
            session.particles = alive_p

        if session.shockwaves:
            alive_sw: List[PuzzleShockwave] = []
            for sw in session.shockwaves:
                sw.life -= safe_dt
                if sw.life > 0.0:
                    alive_sw.append(sw)
            session.shockwaves = alive_sw

        if session.slashes:
            alive_sl: List[PuzzleSlashEffect] = []
            for sl in session.slashes:
                sl.life -= safe_dt
                if sl.life > 0.0:
                    alive_sl.append(sl)
            session.slashes = alive_sl

    def _update_stabilize_precision(self, session: ActionPuzzleSession, safe_dt: float):
        if session.active_node_idx >= len(session.nodes):
            return

        # 1. Pindahkan Stabilizer Block mengikuti posisi mouse, terjaga di dalam batas arena kotak
        block_half_ny = session.stabilize_block_size * 0.5
        block_half_nx = block_half_ny / 1.7778

        min_bx = self.STABILIZE_ARENA_CENTER_X - session.arena_w * 0.5 + block_half_nx
        max_bx = self.STABILIZE_ARENA_CENTER_X + session.arena_w * 0.5 - block_half_nx
        min_by = self.STABILIZE_ARENA_CENTER_Y - session.arena_h * 0.5 + block_half_ny
        max_by = self.STABILIZE_ARENA_CENTER_Y + session.arena_h * 0.5 - block_half_ny

        session.stabilize_block_nx = max(min_bx, min(max_bx, session.pointer_nx))
        session.stabilize_block_ny = max(min_by, min(max_by, session.pointer_ny))

        # 2. Summon Target Node secara berkala (mulai setiap 1.0s & makin cepat saat iterations bertambah)
        if session.stabilize_next_spawn_idx < len(session.nodes):
            session.stabilize_spawn_timer -= safe_dt
            if session.stabilize_spawn_timer <= 0.0:
                next_node = session.nodes[session.stabilize_next_spawn_idx]
                self._summon_stabilize_node(session, next_node)
                session.stabilize_next_spawn_idx += 1
                session.stabilize_spawn_timer += session.stabilize_spawn_interval

        # 3. Perbarui semua Target Node aktif: cek sentuhan Block vs batas waktu memudar
        node_half_ny = self.STABILIZE_NODE_RADIUS_NORM
        node_half_nx = node_half_ny / 1.7778
        catch_dx = block_half_nx + node_half_nx
        catch_dy = block_half_ny + node_half_ny

        for node in session.nodes:
            if session.is_complete:
                break
            if not node.is_summoned or node.status != "pending":
                continue

            node.fade_timer -= safe_dt

            hit_x = abs(session.stabilize_block_nx - node.nx) <= catch_dx
            hit_y = abs(session.stabilize_block_ny - node.ny) <= catch_dy

            if hit_x and hit_y and node.fade_timer > 0.0:
                life_ratio = max(0.0, min(1.0, node.fade_timer / max(0.001, node.fade_max)))
                grade = (
                    PuzzleHitGrade.PERFECT
                    if life_ratio >= self.STABILIZE_PERFECT_RATIO
                    else PuzzleHitGrade.GOOD
                )
                session.stabilize_catch_flash = 0.16
                self._resolve_node(session, node, grade, accuracy_error=1.0 - life_ratio)
            elif node.fade_timer <= 0.0:
                self._resolve_node(session, node, PuzzleHitGrade.MISS, accuracy_error=1.0)

    def _update_cut_precision(self, session: ActionPuzzleSession, safe_dt: float, holding: bool, just_pressed: bool):
        if session.active_node_idx >= len(session.nodes):
            return

        # Fase 1: Approach Ring mengecil menuju lingkaran awal (Node 0)
        if not session.slider_head_started:
            session.slider_head_approach += safe_dt / max(0.45, session.slider_head_duration)
            if just_pressed:
                session.input_flash_timer = 0.20
                self._trigger_cut_head(session)
                return

            if session.slider_head_approach >= 1.35:
                node0 = session.nodes[0]
                session.slider_head_started = True
                session.slider_progress = 0.0
                self._resolve_node(session, node0, PuzzleHitGrade.MISS, accuracy_error=1.0)
            return

        # Fase 2: Slider Ball meluncur di sepanjang kurva melewati Ticks (O) hingga End Circle
        session.slider_progress += safe_dt / max(0.55, session.slider_duration)
        ball_pt = self.sample_slider_point(session, session.slider_progress)
        dist = self._aspect_dist((session.pointer_nx, session.pointer_ny), ball_pt)
        is_tracking = holding and (dist <= session.slider_follow_radius * 1.25)
        session.slider_tracking_active = is_tracking

        if is_tracking:
            session.slider_spark_timer -= safe_dt
            if session.slider_spark_timer <= 0.0:
                session.slider_spark_timer = 0.045
                ang = self._rng.uniform(0.0, math.tau)
                spd = self._rng.uniform(0.05, 0.16)
                session.particles.append(
                    PuzzleParticle(
                        nx=ball_pt[0],
                        ny=ball_pt[1],
                        vx=math.cos(ang) * spd,
                        vy=math.sin(ang) * spd,
                        size=self._rng.uniform(3.5, 6.5),
                        color=(255, 232, 128) if dist <= session.slider_follow_radius * 0.72 else (118, 232, 255),
                        life=0.26,
                        max_life=0.26,
                        gravity=0.18,
                        shape="spark",
                    )
                )

        # Selesaikan setiap node (Ticks & End Circle) saat bola slider melewatinya
        while session.active_node_idx < len(session.nodes):
            idx = session.active_node_idx
            target_t = session.slider_node_t[idx] if idx < len(session.slider_node_t) else 1.0
            if session.slider_progress >= target_t:
                node = session.nodes[idx]
                tick_pt = self.sample_slider_point(session, target_t)
                node.nx, node.ny = tick_pt
                tick_dist = self._aspect_dist((session.pointer_nx, session.pointer_ny), tick_pt)
                if holding and tick_dist <= session.slider_follow_radius * 0.75:
                    grade = PuzzleHitGrade.PERFECT
                elif holding and tick_dist <= session.slider_follow_radius * 1.28:
                    grade = PuzzleHitGrade.GOOD
                else:
                    grade = PuzzleHitGrade.MISS
                self._resolve_node(session, node, grade, accuracy_error=tick_dist)
            else:
                break

    def update(self, dt: float) -> bool:
        """Mengembalikan True selama sesi puzzle masih berjalan."""
        session = self.active_session
        if session is None:
            return False

        safe_dt = max(0.0, min(0.05, float(dt)))
        session.elapsed += safe_dt
        self._update_vfx(session, safe_dt)
        holding, just_pressed = self._poll_live_inputs(session, safe_dt)

        if session.is_complete:
            session.completion_hold_timer -= safe_dt
            if session.completion_hold_timer <= 0.0:
                self.active_session = None
                return False
            return True

        # Hit-stop membekukan kursor/cincin sejenak saat pukulan berat masuk
        if session.hitstop_timer > 0.0:
            session.hitstop_timer = max(0.0, session.hitstop_timer - safe_dt)
            return True

        if session.puzzle_type == "StabilizePrecision":
            self._update_stabilize_precision(session, safe_dt)
        elif session.puzzle_type == "CutPrecision":
            self._update_cut_precision(session, safe_dt, holding, just_pressed)
        elif session.puzzle_type == "DirectPrecision":
            session.ring_progress += safe_dt / max(0.15, session.ring_cycle_duration)
            if session.ring_progress >= 1.0 and session.active_node_idx < len(session.nodes):
                node = session.nodes[session.active_node_idx]
                self._resolve_node(session, node, PuzzleHitGrade.MISS, accuracy_error=1.0)
        else:
            session.cursor += safe_dt / max(0.25, session.sweep_duration)
            while session.active_node_idx < len(session.nodes):
                node = session.nodes[session.active_node_idx]
                if session.cursor > node.target_pos + self.LINE_GOOD_WINDOW:
                    self._resolve_node(session, node, PuzzleHitGrade.MISS, accuracy_error=1.0)
                else:
                    break

            if session.cursor >= 1.0 and not session.is_complete:
                while session.active_node_idx < len(session.nodes):
                    node = session.nodes[session.active_node_idx]
                    self._resolve_node(session, node, PuzzleHitGrade.MISS, accuracy_error=1.0)

        return self.active_session is not None

    def force_complete_remaining(self, default_grade: str = PuzzleHitGrade.MISS):
        session = self.active_session
        if session is None or session.is_complete:
            return
        for node in session.nodes:
            if session.is_complete:
                break
            if node.status != "resolved":
                self._resolve_node(session, node, default_grade, accuracy_error=0.5)

    def _get_node_screen_norm_pos(self, session: ActionPuzzleSession, node: PuzzleNodeState) -> Tuple[float, float]:
        if session.puzzle_type in ("CutPrecision", "StabilizePrecision"):
            return (node.nx, node.ny)
        if session.puzzle_type == "DirectPrecision":
            return (0.50, 0.47)
        nx = 0.16 + node.target_pos * 0.68
        ny = 0.50
        return (nx, ny)

    @staticmethod
    def _spawn_shockwave(
        session: ActionPuzzleSession,
        nx: float,
        ny: float,
        start_r: float,
        end_r: float,
        color: Tuple[int, int, int],
        life: float = 0.34,
        width: int = 4,
    ):
        session.shockwaves.append(
            PuzzleShockwave(
                nx=nx,
                ny=ny,
                start_radius=start_r,
                end_radius=end_r,
                color=color,
                life=life,
                max_life=life,
                width=width,
            )
        )

    def _trigger_hit_juice(self, session: ActionPuzzleSession, node: PuzzleNodeState, grade: str):
        nx, ny = self._get_node_screen_norm_pos(session, node)
        col = GRADE_COLORS.get(grade, (255, 224, 112))

        if grade == PuzzleHitGrade.PERFECT:
            session.perfect_streak += 1
            session.hitstop_timer = 0.048
            session.screen_flash_color = (255, 244, 186)
            session.screen_flash_max = 0.22
            session.screen_flash_timer = 0.22
            session.shake_timer = 0.24
            session.shake_intensity = 13.0 + min(6.0, session.perfect_streak * 2.0)

            self._spawn_shockwave(session, nx, ny, 16.0, 195.0, (255, 232, 128), life=0.38, width=6)
            self._spawn_shockwave(session, nx, ny, 8.0, 125.0, (255, 255, 245), life=0.28, width=3)

            slash_ang = -32.0 + (node.index % 2) * 64.0 + self._rng.uniform(-10.0, 10.0)
            session.slashes.append(
                PuzzleSlashEffect(
                    nx=nx,
                    ny=ny,
                    angle_deg=slash_ang,
                    length=290.0,
                    color=(255, 244, 178),
                    life=0.26,
                    max_life=0.26,
                )
            )

            for i in range(28):
                ang = self._rng.uniform(0.0, math.tau)
                spd = self._rng.uniform(0.16, 0.58)
                p_col = (255, 248, 220) if i % 3 == 0 else col
                life = self._rng.uniform(0.32, 0.62)
                session.particles.append(
                    PuzzleParticle(
                        nx=nx,
                        ny=ny,
                        vx=math.cos(ang) * spd,
                        vy=math.sin(ang) * spd - 0.10,
                        size=self._rng.uniform(4.5, 9.5),
                        color=p_col,
                        life=life,
                        max_life=life,
                        gravity=0.48,
                        shape="diamond" if i % 2 == 0 else "spark",
                    )
                )

        elif grade == PuzzleHitGrade.GOOD:
            session.perfect_streak = 0
            session.hitstop_timer = 0.022
            session.screen_flash_color = (148, 232, 255)
            session.screen_flash_max = 0.14
            session.screen_flash_timer = 0.14
            session.shake_timer = 0.15
            session.shake_intensity = 6.5

            self._spawn_shockwave(session, nx, ny, 14.0, 138.0, col, life=0.30, width=4)
            slash_ang = -24.0 + (node.index % 2) * 48.0
            session.slashes.append(
                PuzzleSlashEffect(
                    nx=nx,
                    ny=ny,
                    angle_deg=slash_ang,
                    length=200.0,
                    color=(172, 240, 255),
                    life=0.20,
                    max_life=0.20,
                )
            )

            for i in range(15):
                ang = self._rng.uniform(0.0, math.tau)
                spd = self._rng.uniform(0.12, 0.38)
                life = self._rng.uniform(0.24, 0.45)
                session.particles.append(
                    PuzzleParticle(
                        nx=nx,
                        ny=ny,
                        vx=math.cos(ang) * spd,
                        vy=math.sin(ang) * spd - 0.06,
                        size=self._rng.uniform(3.5, 7.0),
                        color=col,
                        life=life,
                        max_life=life,
                        gravity=0.42,
                        shape="spark",
                    )
                )

        else:
            session.perfect_streak = 0
            session.screen_flash_color = (255, 76, 94)
            session.screen_flash_max = 0.16
            session.screen_flash_timer = 0.16
            session.shake_timer = 0.22
            session.shake_intensity = 10.5

            self._spawn_shockwave(session, nx, ny, 12.0, 105.0, col, life=0.25, width=3)
            for _ in range(10):
                ang = self._rng.uniform(0.0, math.tau)
                spd = self._rng.uniform(0.08, 0.26)
                life = self._rng.uniform(0.22, 0.40)
                session.particles.append(
                    PuzzleParticle(
                        nx=nx,
                        ny=ny,
                        vx=math.cos(ang) * spd,
                        vy=math.sin(ang) * spd,
                        size=self._rng.uniform(3.5, 6.0),
                        color=col,
                        life=life,
                        max_life=life,
                        gravity=0.65,
                        shape="diamond",
                    )
                )

    def _resolve_node(
        self,
        session: ActionPuzzleSession,
        node: PuzzleNodeState,
        grade: str,
        accuracy_error: float,
    ):
        node.status = "resolved"
        node.grade = grade
        node.accuracy_error = accuracy_error
        node.feedback_timer = 0.65
        node.pulse_timer = 0.35

        self._trigger_hit_juice(session, node, grade)
        nx, _ = self._get_node_screen_norm_pos(session, node)

        if grade == PuzzleHitGrade.PERFECT:
            streak_pitch = min(7.0, float(max(0, session.perfect_streak - 1)) * 1.0)
            self._play_sfx("NodeHitA", nx=nx, volume_scale=0.95, pitch_semitones=streak_pitch)
            if session.puzzle_type in ("LinePrecision", "CutPrecision", "DirectPrecision"):
                self._play_sfx("SwordSlash", nx=nx, volume_scale=0.80, pitch_semitones=1.5, pitch_jitter=0.6)
        elif grade == PuzzleHitGrade.GOOD:
            self._play_sfx("NodeHit", nx=nx, volume_scale=0.82, pitch_jitter=0.5)
            if session.puzzle_type in ("LinePrecision", "CutPrecision"):
                self._play_sfx("SwordSlash", nx=nx, volume_scale=0.55, pitch_semitones=-1.0, pitch_jitter=0.7)
        else:
            self._play_sfx("SwordClash", nx=nx, volume_scale=0.78, cooldown_ms=60, pitch_semitones=-2.5, pitch_jitter=0.6)

        if grade == PuzzleHitGrade.PERFECT:
            if session.perfect_streak >= 2:
                session.last_callout_text = f"PERFECT x{session.perfect_streak}!"
            else:
                session.last_callout_text = "PERFECT!"
        elif grade == PuzzleHitGrade.GOOD:
            session.last_callout_text = "GOOD!"
        else:
            session.last_callout_text = "MISS!"
        session.last_callout_grade = grade
        session.last_callout_max = 0.64
        session.last_callout_timer = 0.64

        session.active_node_idx += 1
        if session.puzzle_type == "DirectPrecision":
            session.ring_progress = 0.0

        if self.on_node_resolved:
            self.on_node_resolved(session, node)

        if session.active_node_idx >= len(session.nodes):
            self._finalize_session(session)

    def _finalize_session(self, session: ActionPuzzleSession):
        if session.is_complete:
            return
        session.is_complete = True
        session.completion_hold_timer = self.COMPLETION_HOLD_DURATION
        session.verdict_timer = self.COMPLETION_HOLD_DURATION

        total = len(session.nodes)
        hits = session.perfect_count + session.good_count
        if hits == total and total > 0:
            session.outcome = PuzzleOutcome.SUCCESS
            session.screen_flash_color = (255, 236, 152)
            session.screen_flash_max = 0.26
            session.screen_flash_timer = 0.26
            session.shake_timer = 0.26
            session.shake_intensity = 12.0
            self._spawn_shockwave(session, 0.50, 0.48, 30.0, 340.0, (255, 226, 118), life=0.48, width=6)
            self._play_sfx("NodeHitA", nx=0.50, volume_scale=1.0, pitch_semitones=5.0)
        elif hits > 0:
            session.outcome = PuzzleOutcome.PARTIAL
            self._spawn_shockwave(session, 0.50, 0.48, 24.0, 240.0, (118, 226, 255), life=0.40, width=4)
            self._play_sfx("NodeHit", nx=0.50, volume_scale=0.85, pitch_semitones=2.0)
        else:
            session.outcome = PuzzleOutcome.FAILED
            session.shake_timer = 0.28
            session.shake_intensity = 14.0
            self._play_sfx("SwordClash", nx=0.50, volume_scale=0.95, pitch_semitones=-4.0)

        if self.on_puzzle_completed:
            self.on_puzzle_completed(session, session.build_summary())

    PUZZLE_SFX_FILES = {
        "SwordSlash": "Sword_Slash.ogg",
        "SwordClash": "Sword_Clash.ogg",
        "NodeHit": "Node_Hit.ogg",
        "NodeHitA": "Node_Hit_A.ogg",
    }

    def _play_sfx(
        self,
        key: str,
        nx: float = 0.50,
        volume_scale: float = 1.0,
        cooldown_ms: int = 0,
        pitch_semitones: float = 0.0,
        pitch_jitter: float = 0.0,
    ):
        try:
            sfx = get_sfx_manager()
            if sfx.get_sfx_info(key) is None:
                fallback_url = self.PUZZLE_SFX_FILES.get(key)
                if fallback_url:
                    sfx.register_sfx(key, fallback_url)

            # Panning stereo halus mengikuti posisi horizontal node (-0.70 kiri .. +0.70 kanan)
            stereo_pan = max(-0.70, min(0.70, (float(nx) - 0.50) * 1.4))
            sfx.play(
                key,
                volume_scale=volume_scale,
                cooldown_ms=cooldown_ms,
                pitch_semitones=pitch_semitones,
                pitch_jitter=pitch_jitter,
                pan=stereo_pan,
            )
        except Exception:
            pass