from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Dict, List, Optional, Tuple

from ..ActionPuzzle.PuzzleModels import (
    PuzzleParticle,
    PuzzleShockwave,
    PuzzleSlashEffect,
)
from ...MathUtils import Clamp
from ...SFXManager import get_sfx_manager
from ...WorldFactories.WorldConstruct import StageActor


@dataclass(frozen=True)
class _DodgeHitVFXProfile:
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
class _DodgeOutcomeProfile:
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


class DodgePromptController:
    """Multi-mode Defense Engine matching ActionPuzzleController's 4 unique puzzle mechanics."""

    ASPECT_RATIO: float = 1.7778
    INV_ASPECT_RATIO: float = 1.0 / 1.7778

    # LinePrecision timing constants
    DURATION = 0.56
    PERFECT_WINDOW = (0.70, 0.80)
    GOOD_WINDOW = (0.53, 0.91)
    GRAZE_WINDOW = (0.34, 0.98)

    # DirectPrecision shrinking-ring constants
    RING_START_SCALE: float = 3.40
    RING_END_SCALE: float = 0.20
    RING_TARGET_SCALE: float = 1.00
    RING_PERFECT_TOLERANCE: float = 0.16
    RING_GOOD_TOLERANCE: float = 0.36
    RING_GRAZE_TOLERANCE: float = 0.56

    # CutPrecision osu!-slider constants
    CUT_HEAD_PERFECT_TIME: float = 0.16
    CUT_HEAD_GOOD_TIME: float = 0.34
    CUT_FOLLOW_RADIUS_NORM: float = 0.082

    # StabilizePrecision 2D mouse-catcher arena constants
    STABILIZE_ARENA_CENTER_X: float = 0.50
    STABILIZE_ARENA_CENTER_Y: float = 0.51
    STABILIZE_NODE_RADIUS_NORM: float = 0.026
    STABILIZE_PERFECT_RATIO: float = 0.35
    STABILIZE_GOOD_RATIO: float = 0.12

    DAMAGE_MULTIPLIERS = {
        "PERFECT": 0.25,
        "GOOD": 0.55,
        "GRAZE": 0.80,
        "MISS": 1.0,
    }
    GRADE_COLORS = {
        "PERFECT": (255, 224, 118),
        "GOOD": (108, 226, 255),
        "GRAZE": (255, 170, 98),
        "MISS": (255, 76, 94),
    }

    MAX_SAFE_SHAKE_PX: float = 6.5
    MAX_ACTIVE_PARTICLES: int = 56
    ENTRANCE_DURATION: float = 0.26

    _KEYWORD_ROUTES: Tuple[Tuple[Tuple[str, ...], str], ...] = (
        (("stabilize", "fish", "stardew", "shock", "heavy", "psychic", "ak47"), "StabilizePrecision"),
        (("cut", "slider", "osu", "pen", "trace", "slash", "blade", "claw", "katana"), "CutPrecision"),
        (("direct", "ring", "ranged", "smg", "pistol", "rifle", "gun", "shot", "bow"), "DirectPrecision"),
        (("line", "bar", "melee", "machete", "strike", "bat"), "LinePrecision"),
    )

    DODGE_SFX_FILES: Dict[str, str] = {
        "SwordSlash": "Sword_Slash.ogg",
        "SwordClash": "Sword_Clash.ogg",
        "NodeHit": "Node_Hit.ogg",
        "NodeHitA": "Node_Hit_A.ogg",
    }

    _HIT_PROFILES: Dict[str, _DodgeHitVFXProfile] = {
        "PERFECT": _DodgeHitVFXProfile(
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
        "GOOD": _DodgeHitVFXProfile(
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
        "GRAZE": _DodgeHitVFXProfile(
            flash_color=(255, 190, 122),
            flash_duration=0.12,
            shake_timer=0.14,
            shake_intensity=3.2,
            wave_start_r=12.0,
            wave_end_r=110.0,
            wave_life=0.26,
            wave_width=3,
            slash_len=145.0,
            slash_life=0.16,
            slash_color=(255, 186, 114),
            particle_count=9,
            particle_speed=(0.10, 0.30),
            particle_size=(3.2, 6.0),
            particle_life=(0.22, 0.40),
            particle_gravity=0.50,
            sfx_key="NodeHit",
            sfx_volume=0.72,
        ),
        "MISS": _DodgeHitVFXProfile(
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

    _OUTCOME_PROFILES: Dict[str, _DodgeOutcomeProfile] = {
        "SUCCESS": _DodgeOutcomeProfile(
            outcome="SUCCESS",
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
        "PARTIAL": _DodgeOutcomeProfile(
            outcome="PARTIAL",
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
        "FAILED": _DodgeOutcomeProfile(
            outcome="FAILED",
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

    def __init__(self):
        self.active = False
        self.sequence_active = False
        self.elapsed = 0.0
        self.active_duration = self.DURATION
        self.sequence_elapsed = 0.0
        self.target_name = ""
        self.attacker_name = ""
        self.ability_name = ""
        self.puzzle_type = "LinePrecision"
        self.current_hit = 0
        self.total_hits = 0
        self.grades: List[str] = []
        self.perfect_streak = 0
        self.last_grade: Optional[str] = None
        self.last_grade_timer = 0.0
        self.pending_grade: Optional[str] = None

        # Live pointer & hold state (for CutPrecision & StabilizePrecision)
        self._explicit_hold: Optional[bool] = None
        self._explicit_pointer: Optional[Tuple[float, float]] = None
        self._prev_hold_state: bool = False
        self.is_holding_input: bool = False
        self.pointer_nx: float = 0.50
        self.pointer_ny: float = 0.50
        self.pointer_trail: List[Tuple[float, float, float]] = []

        # CutPrecision state (Catmull-Rom osu! slider)
        self.slider_points: List[Tuple[float, float]] = []
        self.slider_node_t: List[float] = []
        self.slider_progress: float = 0.0
        self.slider_duration: float = 1.50
        self.slider_head_started: bool = False
        self.slider_head_approach: float = 0.0
        self.slider_head_duration: float = 0.72
        self.slider_follow_radius: float = self.CUT_FOLLOW_RADIUS_NORM
        self.slider_tracking_active: bool = False
        self.slider_spark_timer: float = 0.0

        # StabilizePrecision state (2D Mouse Catcher Arena)
        self.arena_w: float = 0.34
        self.arena_h: float = 0.34
        self.stabilize_block_nx: float = 0.50
        self.stabilize_block_ny: float = 0.51
        self.stabilize_block_size: float = 0.056
        self.stabilize_node_nx: float = 0.50
        self.stabilize_node_ny: float = 0.51
        self.stabilize_node_fade_timer: float = 0.0
        self.stabilize_node_fade_max: float = 1.0
        self.stabilize_nodes: List[Dict[str, float]] = []
        self.stabilize_spawn_interval: float = 0.25
        self.stabilize_spawn_timer: float = 0.0
        self.stabilize_next_spawn_idx: int = 1
        self.stabilize_catch_flash: float = 0.0

        # PuzzleEngine-grade VFX & animation state
        self._rng = random.Random()
        self.entrance_timer = 0.0
        self.input_flash_timer = 0.0
        self.hit_pulse_timer = 0.0
        self.screen_flash_timer = 0.0
        self.screen_flash_max = 0.20
        self.screen_flash_color: Tuple[int, int, int] = (255, 238, 172)
        self.shake_timer = 0.0
        self.shake_intensity = 0.0
        self.last_callout_text = ""
        self.last_callout_timer = 0.0
        self.last_callout_max = 0.64
        self.is_complete = False
        self.outcome: Optional[str] = None

        self.particles: List[PuzzleParticle] = []
        self.shockwaves: List[PuzzleShockwave] = []
        self.slashes: List[PuzzleSlashEffect] = []

    @property
    def progress(self) -> float:
        """The warning marker moves from the impact side back toward the evade zone."""
        return max(0.0, min(1.0, 1.0 - self.elapsed / max(0.05, self.active_duration)))

    @property
    def timing_progress(self) -> float:
        return max(0.0, min(1.0, self.elapsed / max(0.05, self.active_duration)))

    def get_current_ring_scale(self) -> float:
        """DirectPrecision shrinking ring scale (3.40 -> 0.20, hitting 1.00 at 0.75)."""
        tp = self.timing_progress
        return self.RING_START_SCALE + (self.RING_END_SCALE - self.RING_START_SCALE) * tp

    def set_hold_input(self, is_holding: bool):
        self._explicit_hold = bool(is_holding)

    def set_pointer_pos(self, nx: float, ny: float):
        self._explicit_pointer = (Clamp(float(nx), 0.0, 1.0), Clamp(float(ny), 0.0, 1.0))

    @classmethod
    def _aspect_dist(cls, p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
        return math.hypot((p1[0] - p2[0]) * cls.ASPECT_RATIO, p1[1] - p2[1])

    @staticmethod
    def _chaos_factor(iterations: int) -> float:
        return min(1.0, max(0.0, (float(iterations) - 1.0) / 9.0))

    def get_shake_offset(self) -> Tuple[int, int]:
        """Damped low-frequency screen shake matching ActionPuzzleController."""
        if self.shake_timer <= 0.0 or self.shake_intensity <= 0.1:
            return (0, 0)
        decay = min(1.0, self.shake_timer / 0.18)
        amp = min(self.MAX_SAFE_SHAKE_PX, self.shake_intensity) * (decay * decay)
        dx = int(round(math.sin(self.sequence_elapsed * 26.0) * amp))
        dy = int(round(math.cos(self.sequence_elapsed * 30.0) * amp * 0.72))
        return (dx, dy)

    @classmethod
    def normalize_dodge_type(
        cls,
        raw_puzzle: str = "",
        category: str = "",
        ability_name: str = "",
    ) -> str:
        """Route weapon/ability puzzle_type or category to one of the 4 PuzzleEngine styles."""
        for candidate in (raw_puzzle, category, ability_name):
            clean = (candidate or "").strip()
            if not clean:
                continue
            low = clean.lower().replace("_", "").replace("-", "").replace(" ", "")
            for keywords, canonical in cls._KEYWORD_ROUTES:
                if any(kw in low for kw in keywords):
                    return canonical
        return "LinePrecision"

    def start(
        self,
        attacker: StageActor,
        target: StageActor,
        total_hits: int = 1,
        ability_name: str = "INCOMING ATTACK",
        puzzle_type: str = "",
        category: str = "",
    ) -> bool:
        if self.sequence_active:
            return False
        self.sequence_active = True
        self.sequence_elapsed = 0.0
        self.target_name = target.name
        self.attacker_name = attacker.name
        self.ability_name = ability_name
        self.puzzle_type = self.normalize_dodge_type(puzzle_type, category, ability_name)
        self.total_hits = max(1, int(total_hits))
        self.current_hit = 0
        self.grades.clear()
        self.perfect_streak = 0
        self.last_grade = None
        self.last_grade_timer = 0.0
        self.is_complete = False
        self.outcome = None
        self.last_callout_text = ""
        self.last_callout_timer = 0.0
        self.particles.clear()
        self.shockwaves.clear()
        self.slashes.clear()
        self.pointer_trail.clear()
        self._prev_hold_state = False
        self.is_holding_input = False

        self.entrance_timer = self.ENTRANCE_DURATION
        self.input_flash_timer = 0.0
        self.hit_pulse_timer = 0.0
        self.screen_flash_timer = 0.18
        self.screen_flash_max = 0.18
        self.screen_flash_color = (255, 226, 138)
        self.shake_timer = 0.12
        self.shake_intensity = 4.2

        chaos_t = self._chaos_factor(self.total_hits)
        high_chaos = max(0.0, min(1.0, (float(self.total_hits) - 3.0) / 7.0))
        self.active_duration = self.DURATION * (1.0 - 0.34 * (high_chaos ** 0.75))
        if self.puzzle_type == "CutPrecision":
            self._init_cut_sequence(chaos_t)
        elif self.puzzle_type == "StabilizePrecision":
            self._init_stabilize_sequence(chaos_t)
        else:
            self._spawn_shockwave(0.50, 0.50, 24.0, 200.0, (255, 224, 112), life=0.36, width=4)

        self._begin_hit(1)
        return True

    # ==========================================================================
    # CUT PRECISION (OSU! SLIDER PATH & SAMPLER)
    # ==========================================================================
    def _init_cut_sequence(self, chaos_t: float):
        slider_pts, node_ts = self._generate_cut_slider_path(self.total_hits)
        self.slider_points = slider_pts
        self.slider_node_t = node_ts
        self.slider_progress = 0.0
        path_len = sum(
            self._aspect_dist(slider_pts[idx], slider_pts[idx - 1])
            for idx in range(1, len(slider_pts))
        )
        target_speed = 0.62 + 0.58 * (chaos_t ** 0.70)
        self.slider_duration = max(0.45, path_len / max(0.30, target_speed))
        self.slider_head_started = False
        self.slider_head_approach = 0.0
        self.slider_head_duration = 0.62 - 0.26 * (chaos_t ** 0.75)
        self.slider_follow_radius = self.CUT_FOLLOW_RADIUS_NORM - 0.022 * chaos_t
        self.slider_tracking_active = False
        self.slider_spark_timer = 0.0
        head_px, head_py = slider_pts[0] if slider_pts else (0.50, 0.50)
        self.pointer_nx, self.pointer_ny = head_px, head_py
        self.screen_flash_color = (245, 216, 132)
        self.screen_flash_timer = 0.12
        self.screen_flash_max = 0.12
        self._spawn_shockwave(head_px, head_py, 24.0, 185.0, (118, 226, 255), life=0.36, width=4)

    def _generate_cut_slider_path(self, count: int) -> Tuple[List[Tuple[float, float]], List[float]]:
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
                raw_pts.append((max(0.12, min(0.88, x)), max(0.26, min(0.74, y))))
        raw_pts.append(ctrl[-1])

        cum_dist = [0.0]
        for i in range(1, len(raw_pts)):
            cum_dist.append(cum_dist[-1] + self._aspect_dist(raw_pts[i], raw_pts[i - 1]))
        total_len = max(0.001, cum_dist[-1])

        uniform_pts: List[Tuple[float, float]] = []
        target_samples = 96
        r_idx = 0
        for j in range(target_samples):
            target_d = (j / float(target_samples - 1)) * total_len
            while r_idx < len(cum_dist) - 2 and cum_dist[r_idx + 1] < target_d:
                r_idx += 1
            d0, d1 = cum_dist[r_idx], cum_dist[r_idx + 1]
            frac = (target_d - d0) / max(0.0001, d1 - d0)
            p0, p1 = raw_pts[r_idx], raw_pts[r_idx + 1]
            uniform_pts.append((p0[0] + (p1[0] - p0[0]) * frac, p0[1] + (p1[1] - p0[1]) * frac))

        node_ts = [i / float(count - 1) for i in range(count)]
        return uniform_pts, node_ts

    def sample_slider_point(self, t: float) -> Tuple[float, float]:
        pts = self.slider_points
        if not pts:
            return (0.50, 0.50)
        if len(pts) == 1:
            return pts[0]
        clamped = max(0.0, min(1.0, t))
        f_idx = clamped * float(len(pts) - 1)
        i0 = int(f_idx)
        i1 = min(len(pts) - 1, i0 + 1)
        frac = f_idx - float(i0)
        p0, p1 = pts[i0], pts[i1]
        return (p0[0] + (p1[0] - p0[0]) * frac, p0[1] + (p1[1] - p0[1]) * frac)

    # ==========================================================================
    # STABILIZE PRECISION (2D MOUSE CATCHER ARENA)
    # ==========================================================================
    def _init_stabilize_sequence(self, chaos_t: float):
        self.arena_w = 0.28 + 0.38 * (chaos_t ** 0.45)
        self.arena_h = 0.30 + 0.24 * (chaos_t ** 0.45)
        self.stabilize_block_size = 0.056 - 0.014 * chaos_t
        self.stabilize_block_nx = self.STABILIZE_ARENA_CENTER_X
        self.stabilize_block_ny = self.STABILIZE_ARENA_CENTER_Y
        self.stabilize_node_fade_max = 0.42 + 0.50 / (1.0 + 0.32 * (self.total_hits - 1))
        self.stabilize_spawn_interval = 0.08 + 0.30 / (1.0 + 0.38 * (self.total_hits - 1))
        self.stabilize_spawn_timer = self.stabilize_spawn_interval
        self.stabilize_next_spawn_idx = 2
        self.stabilize_nodes.clear()
        self.stabilize_catch_flash = 0.0
        self.screen_flash_color = (138, 236, 255)
        self._spawn_shockwave(
            self.STABILIZE_ARENA_CENTER_X,
            self.STABILIZE_ARENA_CENTER_Y,
            24.0,
            195.0,
            (118, 232, 255),
            life=0.36,
            width=4,
        )

    def _summon_stabilize_node(self, hit_index: int = 1):
        half_ny = self.STABILIZE_NODE_RADIUS_NORM + 0.016
        half_nx = half_ny * self.INV_ASPECT_RATIO
        min_x = self.STABILIZE_ARENA_CENTER_X - self.arena_w * 0.5 + half_nx
        max_x = self.STABILIZE_ARENA_CENTER_X + self.arena_w * 0.5 - half_nx
        min_y = self.STABILIZE_ARENA_CENTER_Y - self.arena_h * 0.5 + half_ny
        max_y = self.STABILIZE_ARENA_CENTER_Y + self.arena_h * 0.5 - half_ny
        if max_x <= min_x:
            min_x = max_x = self.STABILIZE_ARENA_CENTER_X
        if max_y <= min_y:
            min_y = max_y = self.STABILIZE_ARENA_CENTER_Y

        min_sep = min(self.arena_h * 0.42, 0.13)
        best_x = self._rng.uniform(min_x, max_x)
        best_y = self._rng.uniform(min_y, max_y)
        for _ in range(12):
            cx = self._rng.uniform(min_x, max_x)
            cy = self._rng.uniform(min_y, max_y)
            d_block = self._aspect_dist((cx, cy), (self.stabilize_block_nx, self.stabilize_block_ny))
            if d_block >= min_sep:
                best_x, best_y = cx, cy
                break

        self.stabilize_node_nx = best_x
        self.stabilize_node_ny = best_y
        self.stabilize_node_fade_timer = self.stabilize_node_fade_max
        self.stabilize_nodes.append({
            "index": float(hit_index),
            "nx": best_x,
            "ny": best_y,
            "fade_timer": self.stabilize_node_fade_max,
            "fade_max": self.stabilize_node_fade_max,
        })
        self._spawn_shockwave(best_x, best_y, 8.0, 48.0, (138, 236, 255), life=0.26, width=3)
        self._play_sfx("NodeHit", nx=best_x, volume_scale=0.32, cooldown_ms=45, pitch_semitones=4.0, pitch_jitter=0.6)

    # ==========================================================================
    # HIT LIFECYCLE & LIVE INPUT POLLING
    # ==========================================================================
    def start_hit(self, hit_number: int) -> bool:
        if not self.sequence_active or self.active:
            return False
        self._begin_hit(hit_number)
        return True

    def _begin_hit(self, hit_number: int):
        self.current_hit = max(1, min(int(hit_number), self.total_hits))
        self.elapsed = 0.0
        self.pending_grade = None
        self.active = True
        if self.puzzle_type == "StabilizePrecision":
            if hit_number == 1 and not self.stabilize_nodes:
                self._summon_stabilize_node(1)
            elif not self.stabilize_nodes and self.stabilize_next_spawn_idx <= self.total_hits:
                self._summon_stabilize_node(self.stabilize_next_spawn_idx)
                self.stabilize_next_spawn_idx += 1

    def _poll_live_inputs(self, safe_dt: float) -> Tuple[bool, bool]:
        holding = False
        if self._explicit_hold is not None:
            holding = self._explicit_hold
        else:
            try:
                import pygame

                mouse_btns = pygame.mouse.get_pressed(3)
                keys = pygame.key.get_pressed()
                holding = bool(mouse_btns[0] or keys[pygame.K_SPACE])
            except Exception:
                holding = False

        if self._explicit_pointer is not None:
            self.pointer_nx, self.pointer_ny = self._explicit_pointer
        else:
            try:
                import pygame

                disp = pygame.display.get_surface()
                if disp is not None:
                    sw, sh = disp.get_size()
                    if sw > 0 and sh > 0:
                        mx, my = pygame.mouse.get_pos()
                        self.pointer_nx = Clamp(mx / float(sw), 0.0, 1.0)
                        self.pointer_ny = Clamp(my / float(sh), 0.0, 1.0)
            except Exception:
                pass

        just_pressed = holding and not self._prev_hold_state
        self._prev_hold_state = holding
        self.is_holding_input = holding

        if self.puzzle_type in ("CutPrecision", "StabilizePrecision"):
            if self.pointer_trail:
                write_idx = 0
                for tx, ty, life in self.pointer_trail:
                    nl = life - safe_dt
                    if nl > 0.0:
                        self.pointer_trail[write_idx] = (tx, ty, nl)
                        write_idx += 1
                del self.pointer_trail[write_idx:]
            tx, ty = (
                (self.stabilize_block_nx, self.stabilize_block_ny)
                if self.puzzle_type == "StabilizePrecision"
                else (self.pointer_nx, self.pointer_ny)
            )
            self.pointer_trail.append((tx, ty, 0.18))
            if len(self.pointer_trail) > 20:
                del self.pointer_trail[:-20]

        return holding, just_pressed

    def update(self, dt: float) -> Optional[str]:
        safe_dt = max(0.0, float(dt))
        self.sequence_elapsed += safe_dt
        self.last_grade_timer = max(0.0, self.last_grade_timer - safe_dt)
        self._update_vfx(safe_dt)
        holding, just_pressed = self._poll_live_inputs(safe_dt)

        if self.pending_grade is not None:
            grade = self.pending_grade
            self.pending_grade = None
            return grade
        if not self.active:
            return None

        if self.puzzle_type == "CutPrecision":
            return self._update_cut(safe_dt, holding, just_pressed)
        if self.puzzle_type == "StabilizePrecision":
            return self._update_stabilize(safe_dt)

        self.elapsed += safe_dt
        if self.elapsed >= self.active_duration:
            self.active = False
            self._record_grade("MISS")
            return "MISS"
        return None

    def _update_cut(self, safe_dt: float, holding: bool, just_pressed: bool) -> Optional[str]:
        if not self.slider_head_started:
            self.slider_head_approach += safe_dt / max(0.25, self.slider_head_duration)
            if just_pressed:
                grade = self._trigger_cut_head()
                self.pending_grade = None
                return grade
            if self.slider_head_approach >= 1.32:
                self.slider_head_started = True
                self.active = False
                self._record_grade("MISS")
                return "MISS"
            return None

        self.slider_progress = min(1.0, self.slider_progress + safe_dt / max(0.30, self.slider_duration))
        ball_pt = self.sample_slider_point(self.slider_progress)
        dist = self._aspect_dist((self.pointer_nx, self.pointer_ny), ball_pt)
        self.slider_tracking_active = holding and (dist <= self.slider_follow_radius * 1.15)

        if self.slider_tracking_active:
            self.slider_spark_timer -= safe_dt
            if self.slider_spark_timer <= 0.0 and len(self.particles) < self.MAX_ACTIVE_PARTICLES:
                self.slider_spark_timer = 0.045
                ang = self._rng.uniform(0.0, math.tau)
                spd = self._rng.uniform(0.08, 0.24)
                self.particles.append(
                    PuzzleParticle(
                        nx=ball_pt[0],
                        ny=ball_pt[1],
                        vx=math.cos(ang) * spd,
                        vy=math.sin(ang) * spd,
                        size=self._rng.uniform(3.0, 5.5),
                        color=(255, 224, 118),
                        life=0.22,
                        max_life=0.22,
                        gravity=0.25,
                        shape="spark",
                    )
                )

        target_idx = self.current_hit - 1
        target_t = self.slider_node_t[target_idx] if target_idx < len(self.slider_node_t) else 1.0
        if self.slider_progress >= target_t:
            tick_pt = self.sample_slider_point(target_t)
            tick_dist = self._aspect_dist((self.pointer_nx, self.pointer_ny), tick_pt)
            if holding and tick_dist <= self.slider_follow_radius * 0.75:
                grade = "PERFECT"
            elif holding and tick_dist <= self.slider_follow_radius * 1.28:
                grade = "GOOD"
            elif tick_dist <= self.slider_follow_radius * 1.55:
                grade = "GRAZE"
            else:
                grade = "MISS"
            self.active = False
            self._record_grade(grade)
            return grade
        return None

    def _trigger_cut_head(self) -> str:
        self.slider_head_started = True
        head_pt = self.slider_points[0] if self.slider_points else (0.50, 0.50)
        dist = self._aspect_dist((self.pointer_nx, self.pointer_ny), head_pt)
        time_err = abs(self.slider_head_approach - 1.0) * self.slider_head_duration
        if dist <= self.slider_follow_radius * 1.15 and time_err <= self.CUT_HEAD_PERFECT_TIME:
            grade = "PERFECT"
        elif dist <= self.slider_follow_radius * 1.45 and time_err <= self.CUT_HEAD_GOOD_TIME:
            grade = "GOOD"
        else:
            grade = "GRAZE" if dist <= self.slider_follow_radius * 1.80 else "MISS"

        self.active = False
        self.pending_grade = grade
        self._record_grade(grade)
        return grade

    def _update_stabilize(self, safe_dt: float) -> Optional[str]:
        block_half_ny = self.stabilize_block_size * 0.5
        block_half_nx = block_half_ny * self.INV_ASPECT_RATIO
        min_bx = self.STABILIZE_ARENA_CENTER_X - self.arena_w * 0.5 + block_half_nx
        max_bx = self.STABILIZE_ARENA_CENTER_X + self.arena_w * 0.5 - block_half_nx
        min_by = self.STABILIZE_ARENA_CENTER_Y - self.arena_h * 0.5 + block_half_ny
        max_by = self.STABILIZE_ARENA_CENTER_Y + self.arena_h * 0.5 - block_half_ny

        self.stabilize_block_nx = max(min_bx, min(max_bx, self.pointer_nx))
        self.stabilize_block_ny = max(min_by, min(max_by, self.pointer_ny))

        if self.stabilize_next_spawn_idx <= self.total_hits:
            self.stabilize_spawn_timer -= safe_dt
            if self.stabilize_spawn_timer <= 0.0:
                self._summon_stabilize_node(self.stabilize_next_spawn_idx)
                self.stabilize_next_spawn_idx += 1
                self.stabilize_spawn_timer += self.stabilize_spawn_interval

        node_half_ny = self.STABILIZE_NODE_RADIUS_NORM
        catch_dx = block_half_nx + node_half_ny * self.INV_ASPECT_RATIO
        catch_dy = block_half_ny + node_half_ny

        for i, node in enumerate(self.stabilize_nodes):
            node["fade_timer"] -= safe_dt
            if (
                abs(self.stabilize_block_nx - node["nx"]) <= catch_dx
                and abs(self.stabilize_block_ny - node["ny"]) <= catch_dy
            ):
                life_u = node["fade_timer"] / max(0.001, node["fade_max"])
                if life_u >= self.STABILIZE_PERFECT_RATIO:
                    grade = "PERFECT"
                elif life_u >= self.STABILIZE_GOOD_RATIO:
                    grade = "GOOD"
                else:
                    grade = "GRAZE"
                self.stabilize_node_nx = node["nx"]
                self.stabilize_node_ny = node["ny"]
                self.stabilize_nodes.pop(i)
                self.stabilize_catch_flash = 0.11
                self.active = False
                self._record_grade(grade)
                return grade

        if self.stabilize_nodes and self.stabilize_nodes[0]["fade_timer"] <= 0.0:
            expired = self.stabilize_nodes.pop(0)
            self.stabilize_node_nx = expired["nx"]
            self.stabilize_node_ny = expired["ny"]
            self.active = False
            self._record_grade("MISS")
            return "MISS"

        if self.stabilize_nodes:
            self.stabilize_node_nx = self.stabilize_nodes[0]["nx"]
            self.stabilize_node_ny = self.stabilize_nodes[0]["ny"]
            self.stabilize_node_fade_timer = self.stabilize_nodes[0]["fade_timer"]
        return None

    def submit(self) -> Optional[str]:
        if not self.active:
            return None

        if self.puzzle_type == "StabilizePrecision":
            return None

        if self.puzzle_type == "CutPrecision":
            self.input_flash_timer = 0.16
            return self._trigger_cut_head() if not self.slider_head_started else None

        if self.puzzle_type == "DirectPrecision":
            err = abs(self.get_current_ring_scale() - self.RING_TARGET_SCALE)
            if err <= self.RING_PERFECT_TOLERANCE:
                grade = "PERFECT"
            elif err <= self.RING_GOOD_TOLERANCE:
                grade = "GOOD"
            elif err <= self.RING_GRAZE_TOLERANCE:
                grade = "GRAZE"
            else:
                grade = "MISS"
        else:
            progress = self.timing_progress
            if self.PERFECT_WINDOW[0] <= progress <= self.PERFECT_WINDOW[1]:
                grade = "PERFECT"
            elif self.GOOD_WINDOW[0] <= progress <= self.GOOD_WINDOW[1]:
                grade = "GOOD"
            elif self.GRAZE_WINDOW[0] <= progress <= self.GRAZE_WINDOW[1]:
                grade = "GRAZE"
            else:
                grade = "MISS"

        self.active = False
        self.pending_grade = grade
        self._record_grade(grade)
        return grade

    def _record_grade(self, grade: str):
        self.last_grade = grade
        self.last_grade_timer = 0.72
        self.grades.append(grade)
        self.perfect_streak = self.perfect_streak + 1 if grade == "PERFECT" else 0
        self._trigger_hit_juice(grade)

        if len(self.grades) >= self.total_hits and not self.is_complete:
            self._finalize_sequence()

    def _get_vfx_origin(self, grade: str) -> Tuple[float, float]:
        if self.puzzle_type == "DirectPrecision":
            return (0.50, 0.47)
        if self.puzzle_type == "CutPrecision":
            idx = max(0, min(self.current_hit - 1, len(self.slider_node_t) - 1))
            t = self.slider_node_t[idx] if self.slider_node_t else 0.0
            return self.sample_slider_point(t)
        if self.puzzle_type == "StabilizePrecision":
            return (self.stabilize_node_nx, self.stabilize_node_ny)
        return (0.16 + (0.25 if grade != "MISS" else 0.78) * 0.68, 0.50)

    def _trigger_hit_juice(self, grade: str):
        nx, ny = self._get_vfx_origin(grade)
        col = self.grade_color(grade)
        prof = self._HIT_PROFILES.get(grade, self._HIT_PROFILES["MISS"])

        streak_bonus = min(1.5, self.perfect_streak * 0.40) if grade == "PERFECT" else 0.0
        if self.puzzle_type == "CutPrecision":
            flash_scale = 0.65 if self.current_hit == 1 else 0.38
        elif self.puzzle_type == "StabilizePrecision":
            flash_scale = 0.60
        else:
            flash_scale = 1.0

        self.input_flash_timer = 0.16
        self.hit_pulse_timer = 0.35
        self.screen_flash_color = prof.flash_color
        self.screen_flash_max = prof.flash_duration
        self.screen_flash_timer = prof.flash_duration * flash_scale
        self.shake_timer = prof.shake_timer
        self.shake_intensity = min(self.MAX_SAFE_SHAKE_PX, prof.shake_intensity + streak_bonus)

        self._spawn_shockwave(
            nx,
            ny,
            prof.wave_start_r,
            prof.wave_end_r,
            (255, 232, 128) if grade == "PERFECT" else col,
            life=prof.wave_life,
            width=prof.wave_width,
        )

        if prof.slash_len > 0.0:
            base_ang = -32.0 if grade == "PERFECT" else -24.0
            jitter = self._rng.uniform(-10.0, 10.0) if grade == "PERFECT" else 0.0
            slash_ang = base_ang + (self.current_hit % 2) * abs(base_ang * 2.0) + jitter
            if len(self.slashes) >= 4:
                self.slashes.pop(0)
            self.slashes.append(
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

        available_slots = max(0, self.MAX_ACTIVE_PARTICLES - len(self.particles))
        spawn_count = min(prof.particle_count, available_slots)
        is_perfect = grade == "PERFECT"
        is_miss = grade == "MISS"

        for i in range(spawn_count):
            ang = self._rng.uniform(0.0, math.tau)
            spd = self._rng.uniform(*prof.particle_speed)
            life = self._rng.uniform(*prof.particle_life)
            p_col = (255, 248, 220) if (is_perfect and i % 3 == 0) else col
            shape = "diamond" if (is_miss or (is_perfect and i % 2 == 0)) else "spark"
            vy_bias = -0.10 if is_perfect else (-0.06 if not is_miss else 0.0)
            self.particles.append(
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

        if grade == "PERFECT":
            streak_pitch = min(7.0, float(max(0, self.perfect_streak - 1)))
            self._play_sfx(prof.sfx_key, nx=nx, volume_scale=prof.sfx_volume, pitch_semitones=streak_pitch)
            if self.puzzle_type in ("LinePrecision", "CutPrecision", "DirectPrecision"):
                self._play_sfx("SwordSlash", nx=nx, volume_scale=0.80, pitch_semitones=1.5, pitch_jitter=0.6)
            self.last_callout_text = (
                f"PERFECT x{self.perfect_streak}!" if self.perfect_streak >= 2 else "PERFECT DODGE!"
            )
        elif grade == "GOOD":
            self._play_sfx(prof.sfx_key, nx=nx, volume_scale=prof.sfx_volume, pitch_jitter=0.5)
            if self.puzzle_type in ("LinePrecision", "CutPrecision"):
                self._play_sfx("SwordSlash", nx=nx, volume_scale=0.55, pitch_semitones=-1.0, pitch_jitter=0.7)
            self.last_callout_text = "GOOD DODGE!"
        elif grade == "GRAZE":
            self._play_sfx(prof.sfx_key, nx=nx, volume_scale=prof.sfx_volume, pitch_semitones=-1.5, pitch_jitter=0.5)
            self.last_callout_text = "GRAZE!"
        else:
            self._play_sfx(
                prof.sfx_key,
                nx=nx,
                volume_scale=prof.sfx_volume,
                cooldown_ms=60,
                pitch_semitones=-2.5,
                pitch_jitter=0.6,
            )
            self.last_callout_text = "MISS!"

        self.last_callout_max = 0.64
        self.last_callout_timer = 0.64

    def _finalize_sequence(self):
        self.is_complete = True
        total = len(self.grades)
        evaded = sum(1 for g in self.grades if g in ("PERFECT", "GOOD", "GRAZE"))
        if evaded == total and total > 0:
            outcome_key = "SUCCESS"
        elif evaded > 0:
            outcome_key = "PARTIAL"
        else:
            outcome_key = "FAILED"

        prof = self._OUTCOME_PROFILES[outcome_key]
        self.outcome = prof.outcome
        self.shake_timer = max(self.shake_timer, prof.shake_timer)
        self.shake_intensity = min(self.MAX_SAFE_SHAKE_PX, max(self.shake_intensity, prof.shake_intensity))

        if prof.flash_color is not None and prof.flash_duration > 0.0:
            if self.puzzle_type == "CutPrecision":
                flash_scale = 0.65
            elif self.puzzle_type == "StabilizePrecision":
                flash_scale = 0.60
            else:
                flash_scale = 1.0
            self.screen_flash_color = prof.flash_color
            self.screen_flash_max = prof.flash_duration
            self.screen_flash_timer = prof.flash_duration * flash_scale

        self._spawn_shockwave(
            0.50,
            0.48,
            28.0,
            prof.wave_end_r,
            prof.wave_color,
            life=prof.wave_life,
            width=prof.wave_width,
        )
        self._play_sfx(prof.sfx_key, nx=0.50, volume_scale=prof.sfx_volume, pitch_semitones=prof.sfx_pitch)

    def _spawn_shockwave(
        self,
        nx: float,
        ny: float,
        start_r: float,
        end_r: float,
        color: Tuple[int, int, int],
        life: float = 0.34,
        width: int = 4,
    ):
        if len(self.shockwaves) >= 6:
            self.shockwaves.pop(0)
        self.shockwaves.append(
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

    def _update_vfx(self, safe_dt: float):
        if self.entrance_timer > 0.0:
            self.entrance_timer = max(0.0, self.entrance_timer - safe_dt)
        if self.input_flash_timer > 0.0:
            self.input_flash_timer = max(0.0, self.input_flash_timer - safe_dt)
        if self.hit_pulse_timer > 0.0:
            self.hit_pulse_timer = max(0.0, self.hit_pulse_timer - safe_dt)
        if self.stabilize_catch_flash > 0.0:
            self.stabilize_catch_flash = max(0.0, self.stabilize_catch_flash - safe_dt)
        if self.screen_flash_timer > 0.0:
            self.screen_flash_timer = max(0.0, self.screen_flash_timer - safe_dt)
        if self.shake_timer > 0.0:
            self.shake_timer = max(0.0, self.shake_timer - safe_dt)
        if self.last_callout_timer > 0.0:
            self.last_callout_timer = max(0.0, self.last_callout_timer - safe_dt)

        alive_particles: List[PuzzleParticle] = []
        for p in self.particles:
            p.life -= safe_dt
            if p.life > 0.0:
                p.vy += p.gravity * safe_dt
                p.nx += p.vx * safe_dt
                p.ny += p.vy * safe_dt
                alive_particles.append(p)
        self.particles = alive_particles

        alive_waves: List[PuzzleShockwave] = []
        for sw in self.shockwaves:
            sw.life -= safe_dt
            if sw.life > 0.0:
                alive_waves.append(sw)
        self.shockwaves = alive_waves

        alive_slashes: List[PuzzleSlashEffect] = []
        for sl in self.slashes:
            sl.life -= safe_dt
            if sl.life > 0.0:
                alive_slashes.append(sl)
        self.slashes = alive_slashes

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
                fallback_url = self.DODGE_SFX_FILES.get(key)
                if fallback_url:
                    sfx.register_sfx(key, fallback_url)

            stereo_pan = Clamp((float(nx) - 0.50) * 1.4, -0.70, 0.70)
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

    @classmethod
    def damage_multiplier(cls, grade: str) -> float:
        return cls.DAMAGE_MULTIPLIERS[grade]

    @classmethod
    def grade_color(cls, grade: Optional[str]) -> Tuple[int, int, int]:
        return cls.GRADE_COLORS.get(grade or "", (196, 190, 178))

    def finish(self):
        self.active = False
        self.sequence_active = False
        self.pending_grade = None
        self._explicit_hold = None
        self._explicit_pointer = None

    def clear(self):
        self.finish()
        self.elapsed = 0.0
        self.sequence_elapsed = 0.0
        self.target_name = ""
        self.attacker_name = ""
        self.ability_name = ""
        self.puzzle_type = "LinePrecision"
        self.current_hit = 0
        self.total_hits = 0
        self.grades.clear()
        self.perfect_streak = 0
        self.last_grade = None
        self.last_grade_timer = 0.0
        self.entrance_timer = 0.0
        self.input_flash_timer = 0.0
        self.hit_pulse_timer = 0.0
        self.stabilize_catch_flash = 0.0
        self.screen_flash_timer = 0.0
        self.shake_timer = 0.0
        self.shake_intensity = 0.0
        self.last_callout_text = ""
        self.last_callout_timer = 0.0
        self.is_complete = False
        self.outcome = None
        self.particles.clear()
        self.shockwaves.clear()
        self.slashes.clear()
        self.pointer_trail.clear()
        self.slider_points.clear()
        self.slider_node_t.clear()
        self.slider_head_started = False
