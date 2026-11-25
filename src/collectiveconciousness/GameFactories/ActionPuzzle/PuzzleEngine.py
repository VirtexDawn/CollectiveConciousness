from __future__ import annotations

import math
import random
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


class ActionPuzzleController:
    """Engine Action Command bergaya Paper Mario / Block Tales / Persona dengan hit-stop, shockwave, & partikel."""

    # Toleransi LinePrecision (berbasis posisi ter-normalisasi 0.0..1.0 pada track)
    LINE_PERFECT_WINDOW: float = 0.050
    LINE_GOOD_WINDOW: float = 0.110
    LINE_EARLY_PENALTY_WINDOW: float = 0.22

    # Toleransi DirectPrecision (berbasis skala cincin menyusut menuju target_scale = 1.00)
    RING_START_SCALE: float = 2.40
    RING_END_SCALE: float = 0.52
    RING_TARGET_SCALE: float = 1.00
    RING_PERFECT_TOLERANCE: float = 0.15
    RING_GOOD_TOLERANCE: float = 0.36

    COMPLETION_HOLD_DURATION: float = 0.72

    def __init__(
        self,
        on_node_resolved: Optional[Callable[[ActionPuzzleSession, PuzzleNodeState], None]] = None,
        on_puzzle_completed: Optional[Callable[[ActionPuzzleSession, PuzzleResultSummary], None]] = None,
    ):
        self.active_session: Optional[ActionPuzzleSession] = None
        self.on_node_resolved = on_node_resolved
        self.on_puzzle_completed = on_puzzle_completed
        self._rng = random.Random()

    @property
    def is_active(self) -> bool:
        return self.active_session is not None

    def clear(self):
        self.active_session = None

    def get_shake_offset(self) -> Tuple[int, int]:
        session = self.active_session
        if session is None or session.shake_timer <= 0.0 or session.shake_intensity <= 0.1:
            return (0, 0)
        amp = session.shake_intensity * min(1.0, session.shake_timer / 0.14)
        dx = int(math.sin(session.elapsed * 95.0) * amp)
        dy = int(math.cos(session.elapsed * 112.0) * amp * 0.75)
        return (dx, dy)

    @staticmethod
    def normalize_puzzle_type(raw_puzzle: str) -> str:
        clean = (raw_puzzle or "").strip()
        if not clean:
            return ""
        low = clean.lower().replace("_", "").replace("-", "").replace(" ", "")
        if "direct" in low or "ring" in low or "ranged" in low:
            return "DirectPrecision"
        if "line" in low or "bar" in low or "melee" in low:
            return "LinePrecision"
        return clean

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

        count = max(1, int(iterations))
        nodes: List[PuzzleNodeState] = []

        if norm_type == "DirectPrecision":
            for i in range(count):
                nodes.append(PuzzleNodeState(index=i, target_pos=1.0))
            session = ActionPuzzleSession(
                puzzle_type="DirectPrecision",
                ability_name=ability_name,
                source_actor_id=source_actor_id,
                target_actor_ids=list(target_actor_ids),
                total_iterations=count,
                nodes=nodes,
                entrance_timer=0.26,
                ring_progress=0.0,
                ring_cycle_duration=0.80,
                screen_flash_timer=0.18,
                screen_flash_max=0.18,
                screen_flash_color=(255, 226, 138),
                shake_timer=0.14,
                shake_intensity=6.5,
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
                nodes.append(PuzzleNodeState(index=i, target_pos=pos))

            sweep_dur = 0.48 + count * 0.48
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
                shake_intensity=6.5,
            )
            self._spawn_shockwave(session, 0.50, 0.50, 24.0, 220.0, (255, 224, 112), life=0.36, width=4)

        self.active_session = session
        return session

    def get_current_ring_scale(self, session: ActionPuzzleSession) -> float:
        prog = max(0.0, min(1.0, session.ring_progress))
        return self.RING_START_SCALE + (self.RING_END_SCALE - self.RING_START_SCALE) * prog

    def submit_input(self) -> Optional[str]:
        """Dipanggil saat pemain menekan SPACE selama Action Puzzle aktif."""
        session = self.active_session
        if session is None or session.is_complete:
            return None

        if session.active_node_idx >= len(session.nodes):
            return None

        session.input_flash_timer = 0.22
        node = session.nodes[session.active_node_idx]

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

    def update(self, dt: float) -> bool:
        """Mengembalikan True selama sesi puzzle masih berjalan."""
        session = self.active_session
        if session is None:
            return False

        safe_dt = max(0.0, min(0.05, float(dt)))
        session.elapsed += safe_dt
        self._update_vfx(session, safe_dt)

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

        if session.puzzle_type == "DirectPrecision":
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
        while session.active_node_idx < len(session.nodes):
            node = session.nodes[session.active_node_idx]
            self._resolve_node(session, node, default_grade, accuracy_error=0.5)

    def _get_node_screen_norm_pos(self, session: ActionPuzzleSession, node: PuzzleNodeState) -> Tuple[float, float]:
        if session.puzzle_type == "DirectPrecision":
            return (0.50, 0.47)
        # Posisi X ter-normalisasi sesuai track center-stage (lebar ~74% layar, margin 13% kiri-kanan)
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

            # 2 Gelombang kejut konsentris + tebasan kilat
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

            # 28 Partikel berlian & percikan api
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
        elif hits > 0:
            session.outcome = PuzzleOutcome.PARTIAL
            self._spawn_shockwave(session, 0.50, 0.48, 24.0, 240.0, (118, 226, 255), life=0.40, width=4)
        else:
            session.outcome = PuzzleOutcome.FAILED
            session.shake_timer = 0.28
            session.shake_intensity = 14.0

        if self.on_puzzle_completed:
            self.on_puzzle_completed(session, session.build_summary())