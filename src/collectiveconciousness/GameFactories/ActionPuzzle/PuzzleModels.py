from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


class PuzzleHitGrade:
    PERFECT = "PERFECT"
    GOOD = "GOOD"
    MISS = "MISS"


class PuzzleOutcome:
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


GRADE_DAMAGE_MULTIPLIERS: Dict[str, float] = {
    PuzzleHitGrade.PERFECT: 1.25,
    PuzzleHitGrade.GOOD: 0.85,
    PuzzleHitGrade.MISS: 0.40,
}

GRADE_PENETRATION_MULTIPLIERS: Dict[str, float] = {
    PuzzleHitGrade.PERFECT: 1.00,
    PuzzleHitGrade.GOOD: 0.50,
    PuzzleHitGrade.MISS: 0.00,
}

GRADE_COLORS: Dict[str, Tuple[int, int, int]] = {
    PuzzleHitGrade.PERFECT: (255, 224, 112),
    PuzzleHitGrade.GOOD: (108, 228, 255),
    PuzzleHitGrade.MISS: (255, 86, 104),
}


def get_grade_damage_multiplier(grade: Optional[str]) -> float:
    if not grade:
        return 1.0
    return GRADE_DAMAGE_MULTIPLIERS.get(grade.upper(), 1.0)


def get_grade_penetration_multiplier(grade: Optional[str]) -> float:
    if not grade:
        return 1.0
    return GRADE_PENETRATION_MULTIPLIERS.get(grade.upper(), 1.0)


@dataclass
class PuzzleParticle:
    nx: float
    ny: float
    vx: float
    vy: float
    size: float
    color: Tuple[int, int, int]
    life: float
    max_life: float
    gravity: float = 0.55
    shape: str = "diamond"  # "diamond" | "spark"


@dataclass
class PuzzleShockwave:
    nx: float
    ny: float
    start_radius: float
    end_radius: float
    color: Tuple[int, int, int]
    life: float
    max_life: float
    width: int = 4


@dataclass
class PuzzleSlashEffect:
    nx: float
    ny: float
    angle_deg: float
    length: float
    color: Tuple[int, int, int]
    life: float
    max_life: float


@dataclass
class PuzzleNodeState:
    index: int
    target_pos: float
    status: str = "pending"  # "pending" | "resolved"
    grade: Optional[str] = None
    accuracy_error: float = 1.0
    feedback_timer: float = 0.0
    pulse_timer: float = 0.0
    nx: float = 0.50
    ny: float = 0.50
    is_summoned: bool = True
    fade_timer: float = 0.0
    fade_max: float = 1.0


@dataclass
class PuzzleResultSummary:
    puzzle_type: str
    outcome: str
    total_nodes: int
    perfect_count: int
    good_count: int
    miss_count: int
    grades: List[str] = field(default_factory=list)


@dataclass
class ActionPuzzleSession:
    puzzle_type: str
    ability_name: str
    source_actor_id: str
    target_actor_ids: List[str]
    total_iterations: int
    nodes: List[PuzzleNodeState] = field(default_factory=list)

    # State dinamis umum
    elapsed: float = 0.0
    entrance_timer: float = 0.24
    cursor: float = 0.0
    sweep_duration: float = 1.75
    ring_progress: float = 0.0
    ring_cycle_duration: float = 0.78
    active_node_idx: int = 0

    is_complete: bool = False
    outcome: Optional[str] = None
    completion_hold_timer: float = 0.0
    verdict_timer: float = 0.0

    # State input kontinu & pointer (untuk StabilizePrecision & CutPrecision)
    is_holding_input: bool = False
    pointer_nx: float = 0.50
    pointer_ny: float = 0.50
    pointer_trail: List[Tuple[float, float, float]] = field(default_factory=list)

    # State khusus StabilizePrecision (Mouse Block + Summoned Fading Target Nodes)
    arena_w: float = 0.34
    arena_h: float = 0.34
    stabilize_block_nx: float = 0.50
    stabilize_block_ny: float = 0.51
    stabilize_block_size: float = 0.056  # Ukuran sisi block ter-normalisasi terhadap tinggi layar (sh)
    stabilize_spawn_interval: float = 1.00
    stabilize_spawn_timer: float = 0.0
    stabilize_node_lifetime: float = 1.32
    stabilize_next_spawn_idx: int = 0
    stabilize_catch_flash: float = 0.0

    # State khusus CutPrecision (osu! Slider dengan Pen)
    slider_points: List[Tuple[float, float]] = field(default_factory=list)
    slider_node_t: List[float] = field(default_factory=list)
    slider_progress: float = 0.0
    slider_duration: float = 1.50
    slider_head_started: bool = False
    slider_head_approach: float = 0.0
    slider_head_duration: float = 0.92
    slider_follow_radius: float = 0.072
    slider_tracking_active: bool = False
    slider_spark_timer: float = 0.0

    # Efek "Juice" tiap ketukan & keberadaan puzzle
    last_callout_text: str = ""
    last_callout_grade: str = ""
    last_callout_timer: float = 0.0
    last_callout_max: float = 0.62
    perfect_streak: int = 0

    input_flash_timer: float = 0.0
    screen_flash_timer: float = 0.0
    screen_flash_max: float = 0.20
    screen_flash_color: Tuple[int, int, int] = (255, 238, 172)

    shake_timer: float = 0.0
    shake_intensity: float = 0.0
    hitstop_timer: float = 0.0

    particles: List[PuzzleParticle] = field(default_factory=list)
    shockwaves: List[PuzzleShockwave] = field(default_factory=list)
    slashes: List[PuzzleSlashEffect] = field(default_factory=list)

    @property
    def total_nodes(self) -> int:
        return len(self.nodes)

    @property
    def perfect_count(self) -> int:
        return sum(1 for n in self.nodes if n.grade == PuzzleHitGrade.PERFECT)

    @property
    def good_count(self) -> int:
        return sum(1 for n in self.nodes if n.grade == PuzzleHitGrade.GOOD)

    @property
    def miss_count(self) -> int:
        return sum(1 for n in self.nodes if n.grade == PuzzleHitGrade.MISS)

    def build_summary(self) -> PuzzleResultSummary:
        grades = [n.grade or PuzzleHitGrade.MISS for n in self.nodes]
        outcome = self.outcome or PuzzleOutcome.FAILED
        return PuzzleResultSummary(
            puzzle_type=self.puzzle_type,
            outcome=outcome,
            total_nodes=self.total_nodes,
            perfect_count=self.perfect_count,
            good_count=self.good_count,
            miss_count=self.miss_count,
            grades=grades,
        )