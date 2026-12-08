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
from .Puzzle import (
    CutPrecisionLogic,
    DirectPrecisionLogic,
    LinePrecisionLogic,
    StabilizePrecisionLogic,
)
from ...SFXManager import get_sfx_manager
from ...MathUtils import Clamp, SafeDelta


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


class ActionPuzzleController(
    StabilizePrecisionLogic,
    CutPrecisionLogic,
    DirectPrecisionLogic,
    LinePrecisionLogic,
):
    """Engine Action Command: LinePrecision, DirectPrecision, StabilizePrecision, & CutPrecision."""

    # Rasio aspek standar 16:9 untuk normalisasi jarak visual
    ASPECT_RATIO: float = 1.7778
    INV_ASPECT_RATIO: float = 1.0 / 1.7778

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
        self._explicit_pointer = (Clamp(float(nx), 0.0, 1.0), Clamp(float(ny), 0.0, 1.0))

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





    # ==========================================================================
    # PATH & NODE GENERATORS
    # ==========================================================================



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
                        session.pointer_nx = Clamp(mx / float(sw), 0.0, 1.0)
                        session.pointer_ny = Clamp(my / float(sh), 0.0, 1.0)
            except Exception:
                pass

        just_pressed = holding and not self._prev_hold_state
        self._prev_hold_state = holding
        session.is_holding_input = holding

        match session.puzzle_type:
            case "CutPrecision" | "StabilizePrecision":
                if session.pointer_trail:
                    write_index = 0
                    for tx, ty, trail_life in session.pointer_trail:
                        next_life = trail_life - safe_dt
                        if next_life > 0.0:
                            session.pointer_trail[write_index] = (tx, ty, next_life)
                            write_index += 1
                    del session.pointer_trail[write_index:]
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
            write_index = 0
            for particle in session.particles:
                particle.life -= safe_dt
                if particle.life > 0.0:
                    particle.vy += particle.gravity * safe_dt
                    particle.nx += particle.vx * safe_dt
                    particle.ny += particle.vy * safe_dt
                    particle.vx *= drag
                    session.particles[write_index] = particle
                    write_index += 1
            del session.particles[write_index:]

        if session.shockwaves:
            write_index = 0
            for shockwave in session.shockwaves:
                shockwave.life -= safe_dt
                if shockwave.life > 0.0:
                    session.shockwaves[write_index] = shockwave
                    write_index += 1
            del session.shockwaves[write_index:]

        if session.slashes:
            write_index = 0
            for slash in session.slashes:
                slash.life -= safe_dt
                if slash.life > 0.0:
                    session.slashes[write_index] = slash
                    write_index += 1
            del session.slashes[write_index:]





    def update(self, dt: float) -> bool:
        """Mengembalikan True selama sesi puzzle masih berjalan."""
        session = self.active_session
        if session is None:
            return False

        safe_dt = SafeDelta(dt)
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