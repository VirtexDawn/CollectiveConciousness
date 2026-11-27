from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Callable, Dict, List, Optional, Tuple
import pygame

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


@dataclass(frozen=True)
class _HitVFXProfile:
    hitstop: float
    flash_color: Tuple[int, int, int]
    flash_duration: float
    shake_timer: float
    shake_intensity: float
    wave_start_r: float
    wave_end_r: float
    wave_life: float
    wave_width: int
    slash_len: float
    slash_life: float
    slash_color: Tuple[int, int, int]
    particle_count: int
    particle_speed: Tuple[float, float]
    particle_size: Tuple[float, float]
    particle_life: Tuple[float, float]
    particle_gravity: float
    sfx_key: str
    sfx_volume: float


@dataclass(frozen=True)
class _OutcomeProfile:
    outcome: str
    wave_end_r: float
    wave_color: Tuple[int, int, int]
    wave_life: float
    wave_width: int
    shake_timer: float
    shake_intensity: float
    flash_color: Optional[Tuple[int, int, int]]
    flash_duration: float
    sfx_key: str
    sfx_volume: float
    sfx_pitch: float


class ActionPuzzleController:
    """Engine Action Command: LinePrecision, DirectPrecision, StabilizePrecision, & CutPrecision."""

    # Rasio aspek standar 16:9 untuk normalisasi jarak visual
    ASPECT_RATIO: float = 1.7778
    INV_ASPECT_RATIO: float = 1.0 / 1.7778

    # Toleransi LinePrecision (posisi ternormalisasi 0.0..1.0 pada track)
    LINE_PERFECT_WINDOW: float = 0.020
    LINE_GOOD_WINDOW: float = 0.090
    LINE_EARLY_PENALTY_WINDOW: float = 0.220

    # Toleransi DirectPrecision (skala cincin menyusut menuju target_scale = 1.00)
    RING_START_SCALE: float = 3.40
    RING_END_SCALE: float = 0.52
    RING_TARGET_SCALE: float = 1.00
    RING_PERFECT_TOLERANCE: float = 0.15
    RING_GOOD_TOLERANCE: float = 0.36

    # Konstanta StabilizePrecision (Mouse Block + Summoned Target Nodes)
    STABILIZE_ARENA_CENTER_X: float = 0.50
    STABILIZE_ARENA_CENTER_Y: float = 0.51
    STABILIZE_NODE_RADIUS_NORM: float = 0.024
    STABILIZE_PERFECT_RATIO: float = 0.35

    # Konstanta CutPrecision (Slider dengan Pen/Kursor)
    CUT_HEAD_PERFECT_TIME: float = 0.16
    CUT_HEAD_GOOD_TIME: float = 0.34
    CUT_FOLLOW_RADIUS_NORM: float = 0.076

    # Batas keamanan visual
    COMPLETION_HOLD_DURATION: float = 1.02
    MAX_SAFE_SHAKE_PX: float = 6.5
    MAX_ACTIVE_PARTICLES: int = 56

    PUZZLE_SFX_FILES: Dict[str, str] = {
        "SwordSlash": "Sword_Slash.ogg",
        "SwordClash": "Sword_Clash.ogg",
        "NodeHit": "Node_Hit.ogg",
        "NodeHitA": "Node_Hit_A.ogg",
    }

    _KEYWORD_ROUTES: Tuple[Tuple[Tuple[str, ...], str], ...] = (
        (("stabilize", "fish", "stardew"), "StabilizePrecision"),
        (("cut", "slider", "osu", "pen", "trace"), "CutPrecision"),
        (("direct", "ring", "ranged"), "DirectPrecision"),
        (("line", "bar", "melee"), "LinePrecision"),
    )

    _HIT_PROFILES: Dict[str, _HitVFXProfile] = {
        PuzzleHitGrade.PERFECT: _HitVFXProfile(
            hitstop=0.045,
            flash_color=(255, 244, 186),
            flash_duration=0.22,
            shake_timer=0.20,
            shake_intensity=4.8,
            wave_start_r=16.0,
            wave_end_r=180.0,
            wave_life=0.38,
            wave_width=5,
            slash_len=270.0,
            slash_life=0.25,
            slash_color=(255, 244, 178),
            particle_count=20,
            particle_speed=(0.15, 0.50),
            particle_size=(4.2, 8.5),
            particle_life=(0.30, 0.55),
            particle_gravity=0.48,
            sfx_key="NodeHitA",
            sfx_volume=0.95,
        ),
        PuzzleHitGrade.GOOD: _HitVFXProfile(
            hitstop=0.022,
            flash_color=(148, 232, 255),
            flash_duration=0.14,
            shake_timer=0.14,
            shake_intensity=2.8,
            wave_start_r=14.0,
            wave_end_r=132.0,
            wave_life=0.30,
            wave_width=4,
            slash_len=195.0,
            slash_life=0.20,
            slash_color=(172, 240, 255),
            particle_count=12,
            particle_speed=(0.12, 0.36),
            particle_size=(3.5, 6.8),
            particle_life=(0.24, 0.44),
            particle_gravity=0.42,
            sfx_key="NodeHit",
            sfx_volume=0.82,
        ),
        PuzzleHitGrade.MISS: _HitVFXProfile(
            hitstop=0.0,
            flash_color=(255, 76, 94),
            flash_duration=0.16,
            shake_timer=0.18,
            shake_intensity=4.2,
            wave_start_r=12.0,
            wave_end_r=102.0,
            wave_life=0.25,
            wave_width=3,
            slash_len=0.0,
            slash_life=0.0,
            slash_color=(255, 76, 94),
            particle_count=8,
            particle_speed=(0.08, 0.25),
            particle_size=(3.2, 5.8),
            particle_life=(0.22, 0.38),
            particle_gravity=0.65,
            sfx_key="SwordClash",
            sfx_volume=0.78,
        ),
    }

    _OUTCOME_PROFILES: Dict[str, _OutcomeProfile] = {
        PuzzleOutcome.SUCCESS: _OutcomeProfile(
            outcome=PuzzleOutcome.SUCCESS,
            wave_end_r=310.0,
            wave_color=(255, 226, 118),
            wave_life=0.48,
            wave_width=5,
            shake_timer=0.22,
            shake_intensity=5.2,
            flash_color=(255, 236, 152),
            flash_duration=0.26,
            sfx_key="NodeHitA",
            sfx_volume=1.0,
            sfx_pitch=5.0,
        ),
        PuzzleOutcome.PARTIAL: _OutcomeProfile(
            outcome=PuzzleOutcome.PARTIAL,
            wave_end_r=230.0,
            wave_color=(118, 226, 255),
            wave_life=0.40,
            wave_width=4,
            shake_timer=0.14,
            shake_intensity=2.6,
            flash_color=None,
            flash_duration=0.0,
            sfx_key="NodeHit",
            sfx_volume=0.85,
            sfx_pitch=2.0,
        ),
        PuzzleOutcome.FAILED: _OutcomeProfile(
            outcome=PuzzleOutcome.FAILED,
            wave_end_r=160.0,
            wave_color=(255, 76, 94),
            wave_life=0.32,
            wave_width=3,
            shake_timer=0.24,
            shake_intensity=5.8,
            flash_color=None,
            flash_duration=0.0,
            sfx_key="SwordClash",
            sfx_volume=0.95,
            sfx_pitch=-4.0,
        ),
    }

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
        """Hook opsional untuk status tahan tombol/pen secara eksplisit."""
        self._explicit_hold = bool(is_holding)

    def set_pointer_pos(self, nx: float, ny: float):
        """Hook opsional untuk koordinat pen/mouse ternormalisasi (0.0..1.0)."""
        self._explicit_pointer = (max(0.0, min(1.0, float(nx))), max(0.0, min(1.0, float(ny))))

    def get_shake_offset(self) -> Tuple[int, int]:
        """Getaran teredam frekuensi rendah agar nyaman di mata."""
        session = self.active_session
        if session is None or session.shake_timer <= 0.0 or session.shake_intensity <= 0.1:
            return (0, 0)

        decay = min(1.0, session.shake_timer / 0.18)
        amp = min(self.MAX_SAFE_SHAKE_PX, session.shake_intensity) * (decay * decay)
        dx = int(round(math.sin(session.elapsed * 26.0) * amp))
        dy = int(round(math.cos(session.elapsed * 30.0) * amp * 0.72))
        return (dx, dy)

    @staticmethod
    def _chaos_factor(iterations: int) -> float:
        """Kurva kesulitan ternormalisasi (0.0 pada 1 iter, ~0.22 pada 3 iter, 1.0 pada 10+ iter)."""
        return min(1.0, max(0.0, (float(iterations) - 1.0) / 9.0))

    @classmethod
    def normalize_puzzle_type(cls, raw_puzzle: str) -> str:
        clean = (raw_puzzle or "").strip()
        if not clean:
            return ""
        low = clean.lower().replace("_", "").replace("-", "").replace(" ", "")
        for keywords, canonical in cls._KEYWORD_ROUTES:
            if any(kw in low for kw in keywords):
                return canonical
        return clean

    @classmethod
    def _aspect_dist(cls, p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
        """Jarak Euclidean terkoreksi rasio 16:9 sehingga lingkaran hitbox presisi secara visual."""
        return math.hypot((p1[0] - p2[0]) * cls.ASPECT_RATIO, p1[1] - p2[1])

    # ==========================================================================
    # SESSION BUILDERS (DISPATCHED VIA MATCH / CASE)
    # ==========================================================================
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
        targets = list(target_actor_ids)

        match norm_type:
            case "StabilizePrecision":
                session = self._build_stabilize_session(ability_name, source_actor_id, targets, count, chaos_t)
            case "CutPrecision":
                session = self._build_cut_session(ability_name, source_actor_id, targets, count, chaos_t)
            case "DirectPrecision":
                session = self._build_direct_session(ability_name, source_actor_id, targets, count)
            case _:
                session = self._build_line_session(ability_name, source_actor_id, targets, count)

        self.active_session = session
        return session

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

    # ==========================================================================
    # PATH & NODE GENERATORS
    # ==========================================================================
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

    def _generate_cut_slider_path(self, count: int) -> Tuple[List[Tuple[float, float]], List[float]]:
        """Menghasilkan lintasan slider Catmull-Rom dengan panjang busur seragam."""
        if count == 1:
            return [(0.50, 0.50)] * 32, [0.0]

        chaos_t = self._chaos_factor(count)
        bends = min(11, max(2, count + int(chaos_t * 3)))

        min_x, max_x = 0.28 - 0.10 * chaos_t, 0.72 + 0.10 * chaos_t
        min_y, max_y = 0.40 - 0.08 * chaos_t, 0.60 + 0.08 * chaos_t

        heading = (
            self._rng.choice([0.0, math.pi]) + self._rng.uniform(-0.45, 0.45)
            if chaos_t < 0.25
            else self._rng.uniform(0.0, math.tau)
        )

        ctrl: List[Tuple[float, float]] = [
            (self._rng.uniform(min_x + 0.06, max_x - 0.06), self._rng.uniform(min_y + 0.04, max_y - 0.04))
        ]

        min_turn = math.radians(28.0 + 42.0 * chaos_t)
        max_turn = math.radians(65.0 + 95.0 * chaos_t)
        turn_sign = self._rng.choice([-1.0, 1.0])
        base_step = 0.22 + 0.16 * chaos_t

        for _ in range(bends):
            if self._rng.random() < (0.45 + 0.40 * chaos_t):
                turn_sign *= -1.0

            heading += turn_sign * self._rng.uniform(min_turn, max_turn)
            step_len = base_step * self._rng.uniform(0.65, 1.25)
            cur_x, cur_y = ctrl[-1]

            nx = cur_x + (math.cos(heading) * step_len) * self.INV_ASPECT_RATIO
            ny = cur_y + math.sin(heading) * step_len

            if not (min_x <= nx <= max_x and min_y <= ny <= max_y):
                to_center = math.atan2(0.50 - cur_y, (0.50 - cur_x) * self.ASPECT_RATIO)
                heading = to_center + self._rng.uniform(-0.65, 0.65)
                nx = max(min_x, min(max_x, cur_x + (math.cos(heading) * step_len) * self.INV_ASPECT_RATIO))
                ny = max(min_y, min(max_y, cur_y + math.sin(heading) * step_len))

            for _ in range(6):
                if all(self._aspect_dist((nx, ny), prev) >= 0.09 for prev in ctrl[-2:]):
                    break
                heading += turn_sign * math.radians(55.0)
                nx = max(min_x, min(max_x, cur_x + (math.cos(heading) * step_len) * self.INV_ASPECT_RATIO))
                ny = max(min_y, min(max_y, cur_y + math.sin(heading) * step_len))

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

    def get_current_ring_scale(self, session: ActionPuzzleSession) -> float:
        prog = max(0.0, min(1.0, session.ring_progress))
        return self.RING_START_SCALE + (self.RING_END_SCALE - self.RING_START_SCALE) * prog

    # ==========================================================================
    # INPUT POLLING & SUBMISSION
    # ==========================================================================
    def _poll_live_inputs(self, session: ActionPuzzleSession, safe_dt: float) -> Tuple[bool, bool]:
        """Mengambil status hold (SPACE / LMB) dan koordinat pointer/pen terbaru."""
        holding = False
        if self._explicit_hold is not None:
            holding = self._explicit_hold
        else:
            try:
                holding = bool(pygame.key.get_pressed()[pygame.K_SPACE]) or bool(
                    pygame.mouse.get_pressed(num_buttons=3)[0]
                )
            except Exception:
                holding = False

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

        match session.puzzle_type:
            case "CutPrecision" | "StabilizePrecision":
                if session.pointer_trail:
                    session.pointer_trail[:] = [
                        (tx, ty, tlife - safe_dt)
                        for tx, ty, tlife in session.pointer_trail
                        if tlife - safe_dt > 0.0
                    ]
                trail_x, trail_y = (
                    (session.stabilize_block_nx, session.stabilize_block_ny)
                    if session.puzzle_type == "StabilizePrecision"
                    else (session.pointer_nx, session.pointer_ny)
                )
                session.pointer_trail.append((trail_x, trail_y, 0.18))
                if len(session.pointer_trail) > 20:
                    del session.pointer_trail[:-20]
            case _:
                pass

        return holding, just_pressed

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

    def submit_input(self) -> Optional[str]:
        """Dipanggil saat pemain menekan SPACE / LMB selama Action Puzzle aktif."""
        session = self.active_session
        if session is None or session.is_complete or session.active_node_idx >= len(session.nodes):
            return None

        match session.puzzle_type:
            case "StabilizePrecision":
                return None

            case "CutPrecision":
                session.input_flash_timer = 0.16
                return self._trigger_cut_head(session) if not session.slider_head_started else None

            case "DirectPrecision":
                session.input_flash_timer = 0.22
                self._play_sfx("SwordSlash", nx=0.50, volume_scale=0.55, cooldown_ms=50, pitch_jitter=0.9)
                node = session.nodes[session.active_node_idx]
                err = abs(self.get_current_ring_scale(session) - self.RING_TARGET_SCALE)
                match True:
                    case _ if err <= self.RING_PERFECT_TOLERANCE:
                        grade = PuzzleHitGrade.PERFECT
                    case _ if err <= self.RING_GOOD_TOLERANCE:
                        grade = PuzzleHitGrade.GOOD
                    case _:
                        grade = PuzzleHitGrade.MISS
                self._resolve_node(session, node, grade, accuracy_error=err)
                return grade

            case _:
                session.input_flash_timer = 0.22
                self._play_sfx("SwordSlash", nx=0.50, volume_scale=0.55, cooldown_ms=50, pitch_jitter=0.9)
                node = session.nodes[session.active_node_idx]
                err = abs(session.cursor - node.target_pos)
                match True:
                    case _ if err <= self.LINE_PERFECT_WINDOW:
                        grade = PuzzleHitGrade.PERFECT
                    case _ if err <= self.LINE_GOOD_WINDOW:
                        grade = PuzzleHitGrade.GOOD
                    case _:
                        grade = PuzzleHitGrade.MISS
                self._resolve_node(session, node, grade, accuracy_error=err)
                return grade

    # ==========================================================================
    # FRAME UPDATES (VFX & MODE-SPECIFIC MECHANICS)
    # ==========================================================================
    def _update_vfx(self, session: ActionPuzzleSession, safe_dt: float):
        session.entrance_timer = max(0.0, session.entrance_timer - safe_dt)
        session.last_callout_timer = max(0.0, session.last_callout_timer - safe_dt)
        session.input_flash_timer = max(0.0, session.input_flash_timer - safe_dt)
        session.screen_flash_timer = max(0.0, session.screen_flash_timer - safe_dt)
        session.shake_timer = max(0.0, session.shake_timer - safe_dt)
        session.verdict_timer = max(0.0, session.verdict_timer - safe_dt)
        session.stabilize_catch_flash = max(0.0, session.stabilize_catch_flash - safe_dt)

        for n in session.nodes:
            if n.feedback_timer > 0.0:
                n.feedback_timer = max(0.0, n.feedback_timer - safe_dt)
            if n.pulse_timer > 0.0:
                n.pulse_timer = max(0.0, n.pulse_timer - safe_dt)

        if session.particles:
            drag = max(0.0, 1.0 - 1.8 * safe_dt)
            alive_p: List[PuzzleParticle] = []
            for p in session.particles:
                p.life -= safe_dt
                if p.life > 0.0:
                    p.vy += p.gravity * safe_dt
                    p.nx += p.vx * safe_dt
                    p.ny += p.vy * safe_dt
                    p.vx *= drag
                    alive_p.append(p)
            session.particles[:] = alive_p

        if session.shockwaves:
            for sw in session.shockwaves:
                sw.life -= safe_dt
            session.shockwaves[:] = [sw for sw in session.shockwaves if sw.life > 0.0]

        if session.slashes:
            for sl in session.slashes:
                sl.life -= safe_dt
            session.slashes[:] = [sl for sl in session.slashes if sl.life > 0.0]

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
                session.stabilize_catch_flash = 0.16
                self._resolve_node(session, node, grade, accuracy_error=1.0 - life_ratio)
            elif node.fade_timer <= 0.0:
                self._resolve_node(session, node, PuzzleHitGrade.MISS, accuracy_error=1.0)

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

    def _update_direct_precision(self, session: ActionPuzzleSession, safe_dt: float):
        session.ring_progress += safe_dt / max(0.15, session.ring_cycle_duration)
        if session.ring_progress >= 1.0 and session.active_node_idx < len(session.nodes):
            self._resolve_node(session, session.nodes[session.active_node_idx], PuzzleHitGrade.MISS, accuracy_error=1.0)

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

        if session.hitstop_timer > 0.0:
            session.hitstop_timer = max(0.0, session.hitstop_timer - safe_dt)
            return True

        match session.puzzle_type:
            case "StabilizePrecision":
                self._update_stabilize_precision(session, safe_dt)
            case "CutPrecision":
                self._update_cut_precision(session, safe_dt, holding, just_pressed)
            case "DirectPrecision":
                self._update_direct_precision(session, safe_dt)
            case _:
                self._update_line_precision(session, safe_dt)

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

    # ==========================================================================
    # NODE RESOLUTION, VFX & AUDIO
    # ==========================================================================
    @staticmethod
    def _get_node_screen_norm_pos(session: ActionPuzzleSession, node: PuzzleNodeState) -> Tuple[float, float]:
        match session.puzzle_type:
            case "CutPrecision" | "StabilizePrecision":
                return (node.nx, node.ny)
            case "DirectPrecision":
                return (0.50, 0.47)
            case _:
                return (0.16 + node.target_pos * 0.68, 0.50)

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
        if len(session.shockwaves) >= 6:
            session.shockwaves.pop(0)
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
        prof = self._HIT_PROFILES.get(grade, self._HIT_PROFILES[PuzzleHitGrade.MISS])

        if grade == PuzzleHitGrade.PERFECT:
            session.perfect_streak += 1
            streak_bonus = min(1.5, session.perfect_streak * 0.40)
        else:
            session.perfect_streak = 0
            streak_bonus = 0.0

        # Reduksi khusus flash pada CutPrecision (head = 0.65x, slider ticks = 0.38x)
        # agar tidak terlalu menyilaukan saat melewati banyak tick beruntun
        if session.puzzle_type == "CutPrecision":
            flash_scale = 0.65 if node.index == 0 else 0.38
        else:
            flash_scale = 1.0

        flash_dur = prof.flash_duration * flash_scale
        session.screen_flash_color = prof.flash_color
        session.screen_flash_max = prof.flash_duration  # Menjaga max tetap penuh membuat alpha puncak ikut turun!
        session.screen_flash_timer = flash_dur

        session.hitstop_timer = prof.hitstop
        session.shake_timer = prof.shake_timer
        session.shake_intensity = min(self.MAX_SAFE_SHAKE_PX, prof.shake_intensity + streak_bonus)

        self._spawn_shockwave(
            session,
            nx,
            ny,
            prof.wave_start_r,
            prof.wave_end_r,
            (255, 232, 128) if grade == PuzzleHitGrade.PERFECT else col,
            life=prof.wave_life,
            width=prof.wave_width,
        )

        if prof.slash_len > 0.0:
            base_ang = -32.0 if grade == PuzzleHitGrade.PERFECT else -24.0
            jitter = self._rng.uniform(-10.0, 10.0) if grade == PuzzleHitGrade.PERFECT else 0.0
            slash_ang = base_ang + (node.index % 2) * abs(base_ang * 2.0) + jitter
            if len(session.slashes) >= 4:
                session.slashes.pop(0)
            session.slashes.append(
                PuzzleSlashEffect(
                    nx=nx,
                    ny=ny,
                    angle_deg=slash_ang,
                    length=prof.slash_len,
                    color=prof.slash_color,
                    life=prof.slash_life,
                    max_life=prof.slash_life,
                )
            )

        available_slots = max(0, self.MAX_ACTIVE_PARTICLES - len(session.particles))
        spawn_count = min(prof.particle_count, available_slots)
        is_perfect = grade == PuzzleHitGrade.PERFECT
        is_miss = grade == PuzzleHitGrade.MISS

        for i in range(spawn_count):
            ang = self._rng.uniform(0.0, math.tau)
            spd = self._rng.uniform(*prof.particle_speed)
            life = self._rng.uniform(*prof.particle_life)
            p_col = (255, 248, 220) if (is_perfect and i % 3 == 0) else col
            shape = "diamond" if (is_miss or (is_perfect and i % 2 == 0)) else "spark"
            vy_bias = -0.10 if is_perfect else (-0.06 if not is_miss else 0.0)

            session.particles.append(
                PuzzleParticle(
                    nx=nx,
                    ny=ny,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd + vy_bias,
                    size=self._rng.uniform(*prof.particle_size),
                    color=p_col,
                    life=life,
                    max_life=life,
                    gravity=prof.particle_gravity,
                    shape=shape,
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
        prof = self._HIT_PROFILES.get(grade, self._HIT_PROFILES[PuzzleHitGrade.MISS])

        match grade:
            case PuzzleHitGrade.PERFECT:
                streak_pitch = min(7.0, float(max(0, session.perfect_streak - 1)))
                self._play_sfx(prof.sfx_key, nx=nx, volume_scale=prof.sfx_volume, pitch_semitones=streak_pitch)
                if session.puzzle_type in ("LinePrecision", "CutPrecision", "DirectPrecision"):
                    self._play_sfx("SwordSlash", nx=nx, volume_scale=0.80, pitch_semitones=1.5, pitch_jitter=0.6)
                session.last_callout_text = (
                    f"PERFECT x{session.perfect_streak}!" if session.perfect_streak >= 2 else "PERFECT!"
                )

            case PuzzleHitGrade.GOOD:
                self._play_sfx(prof.sfx_key, nx=nx, volume_scale=prof.sfx_volume, pitch_jitter=0.5)
                if session.puzzle_type in ("LinePrecision", "CutPrecision"):
                    self._play_sfx("SwordSlash", nx=nx, volume_scale=0.55, pitch_semitones=-1.0, pitch_jitter=0.7)
                session.last_callout_text = "GOOD!"

            case _:
                self._play_sfx(
                    prof.sfx_key,
                    nx=nx,
                    volume_scale=prof.sfx_volume,
                    cooldown_ms=60,
                    pitch_semitones=-2.5,
                    pitch_jitter=0.6,
                )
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

        match True:
            case _ if hits == total and total > 0:
                outcome_key = PuzzleOutcome.SUCCESS
            case _ if hits > 0:
                outcome_key = PuzzleOutcome.PARTIAL
            case _:
                outcome_key = PuzzleOutcome.FAILED

        prof = self._OUTCOME_PROFILES[outcome_key]
        session.outcome = prof.outcome
        session.shake_timer = prof.shake_timer
        session.shake_intensity = min(self.MAX_SAFE_SHAKE_PX, prof.shake_intensity)

        if prof.flash_color is not None and prof.flash_duration > 0.0:
            flash_scale = 0.65 if session.puzzle_type == "CutPrecision" else 1.0
            session.screen_flash_color = prof.flash_color
            session.screen_flash_max = prof.flash_duration
            session.screen_flash_timer = prof.flash_duration * flash_scale

        self._spawn_shockwave(
            session,
            0.50,
            0.48,
            28.0,
            prof.wave_end_r,
            prof.wave_color,
            life=prof.wave_life,
            width=prof.wave_width,
        )
        self._play_sfx(prof.sfx_key, nx=0.50, volume_scale=prof.sfx_volume, pitch_semitones=prof.sfx_pitch)

        if self.on_puzzle_completed:
            self.on_puzzle_completed(session, session.build_summary())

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