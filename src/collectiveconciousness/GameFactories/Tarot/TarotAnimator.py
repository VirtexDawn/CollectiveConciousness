from __future__ import annotations

import math
import random
from typing import List, Optional, Tuple

from ..GameMechanic import LoadoutCardData

try:
    from ...Factories.TweenService import (
        TweenServiceClass,
        TweenInfo,
        EasingStyle,
        EasingDirection,
    )
except ImportError:
    from ...TweenService import (
        TweenServiceClass,
        TweenInfo,
        EasingStyle,
        EasingDirection,
    )


class MainCardAnimState:
    __slots__ = (
        "offset_x", "offset_y", "angle", "scale", "mode_scale",
        "alpha", "sheen_pos", "badge_scale",
        "target_angle", "target_scale", "target_mode_scale",
    )

    def __init__(self):
        self.offset_x: float = 0.0
        self.offset_y: float = 0.0
        self.angle: float = -4.0
        self.scale: float = 1.0
        self.mode_scale: float = 0.40
        self.alpha: float = 255.0
        self.sheen_pos: float = -0.8
        self.badge_scale: float = 1.0
        self.target_angle: float = -4.0
        self.target_scale: float = 1.0
        self.target_mode_scale: float = 0.40


class MiniCardAnimState:
    __slots__ = (
        "offset_x", "offset_y", "angle", "scale", "alpha",
        "glow_alpha", "sheen_pos", "target_ox", "target_oy",
        "target_angle", "target_scale",
    )

    def __init__(self):
        self.offset_x: float = 0.0
        self.offset_y: float = 220.0
        self.angle: float = 0.0
        self.scale: float = 0.72
        self.alpha: float = 0.0
        self.glow_alpha: float = 0.0
        self.sheen_pos: float = -0.8
        self.target_ox: float = 0.0
        self.target_oy: float = 0.0
        self.target_angle: float = 0.0
        self.target_scale: float = 1.0


class BurstParticle:
    __slots__ = ("x", "y", "ox", "oy", "has_origin", "vx", "vy", "size", "life", "decay", "color_idx")

    def __init__(
        self,
        ox: float,
        oy: float,
        has_origin: bool,
        vx: float,
        vy: float,
        size: float,
        decay: float,
        color_idx: int,
    ):
        self.x: float = 0.0
        self.y: float = 0.0
        self.ox: float = ox
        self.oy: float = oy
        self.has_origin: bool = has_origin
        self.vx: float = vx
        self.vy: float = vy
        self.size: float = size
        self.life: float = 1.0
        self.decay: float = decay
        self.color_idx: int = color_idx


class TarotChoreographer:
    """Mengelola seluruh animasi TweenService untuk kartu Tarot utama (40%/80%), kipas mini, dan partikel."""

    OFF_COMBAT_MAIN_SCALE: float = 0.40
    IN_COMBAT_MAIN_SCALE: float = 0.80

    HALF_SINK_OFFSET_Y: float = 156.0
    SINK_OFFSET_Y: float = 258.0
    RETRACT_MAIN_OFFSET_Y: float = 520.0
    RETRACT_MINI_OFFSET_Y: float = 440.0

    def __init__(self):
        self.tweens = TweenServiceClass()
        self.main = MainCardAnimState()
        self.minis: List[MiniCardAnimState] = []
        self.is_retracted: bool = False
        self.was_target_selecting: bool = False
        self.was_main_hovered: bool = False
        self.last_hovered_idx: Optional[int] = None
        self.last_base_angles: List[float] = []
        self.last_card_centers: List[Tuple[float, float]] = []
        self.star_shake_timer: float = 0.0
        self.burst_particles: List[BurstParticle] = []

    def sync_combat_mode_scale(self, is_combat: bool):
        """Transisi halus skala kartu utama: 40% saat off-combat, 80% saat in-combat."""
        goal = self.IN_COMBAT_MAIN_SCALE if is_combat else self.OFF_COMBAT_MAIN_SCALE
        mst = self.main
        if abs(mst.target_mode_scale - goal) <= 0.001:
            return
        mst.target_mode_scale = goal
        self.tweens.Create(
            mst,
            TweenInfo(0.36, EasingStyle.Quint, EasingDirection.Out),
            {"mode_scale": goal},
        ).Play()
        if not self.is_retracted:
            mst.sheen_pos = -0.6
            self.tweens.Create(
                mst,
                TweenInfo(0.52, EasingStyle.Cubic, EasingDirection.Out),
                {"sheen_pos": 1.75},
            ).Play()

    def update(self, safe_dt: float):
        self.tweens.update(safe_dt)
        if self.star_shake_timer > 0.0:
            self.star_shake_timer = max(0.0, self.star_shake_timer - safe_dt)
        if self.burst_particles:
            write_idx = 0
            particles = self.burst_particles
            for i in range(len(particles)):
                p = particles[i]
                p.life -= p.decay * safe_dt
                if p.life > 0.0:
                    p.x += p.vx * safe_dt
                    p.y += p.vy * safe_dt
                    p.vy += 135.0 * safe_dt
                    particles[write_idx] = p
                    write_idx += 1
            del particles[write_idx:]

    def trigger_star_shake(self):
        self.star_shake_timer = 0.34

    def spawn_burst(self, count: int = 16, speed_scale: float = 1.0, origin: Optional[Tuple[float, float]] = None):
        has_orig = origin is not None
        ox = origin[0] if has_orig else -1.0
        oy = origin[1] if has_orig else -1.0
        for _ in range(count):
            ang = random.uniform(0.0, math.tau)
            spd = random.uniform(70.0, 195.0) * speed_scale
            self.burst_particles.append(
                BurstParticle(
                    ox=ox,
                    oy=oy,
                    has_origin=has_orig,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd - 26.0,
                    size=random.uniform(5.0, 10.0),
                    decay=random.uniform(1.5, 2.4),
                    color_idx=random.randrange(4),
                )
            )

    def pulse_badge(self, peak: float = 1.18):
        self.tweens.Sequence(
            self.tweens.Create(self.main, TweenInfo(0.12, EasingStyle.Quad, EasingDirection.Out), {"badge_scale": peak}),
            self.tweens.Create(self.main, TweenInfo(0.26, EasingStyle.Quart, EasingDirection.Out), {"badge_scale": 1.0}),
        ).Play()

    def set_retracted(
        self,
        retracted: bool,
        confirmed_idx: Optional[int],
        sel_idx: int,
        is_selecting: bool,
    ):
        target_state = bool(retracted)
        if self.is_retracted == target_state:
            return
        self.is_retracted = target_state
        mst = self.main
        self.tweens.CancelTweensOnInstance(mst)

        if target_state:
            self.was_main_hovered = False
            mst.target_angle, mst.target_scale = 0.0, 0.92
            self.tweens.Create(
                mst,
                TweenInfo(0.26, EasingStyle.Cubic, EasingDirection.In),
                {
                    "offset_x": 0.0,
                    "offset_y": self.RETRACT_MAIN_OFFSET_Y,
                    "angle": 0.0,
                    "scale": 0.92,
                    "mode_scale": mst.target_mode_scale,
                    "alpha": 0.0,
                },
            ).Play()

            for i, st in enumerate(self.minis):
                self.tweens.CancelTweensOnInstance(st)
                st.target_ox, st.target_oy = 0.0, self.RETRACT_MINI_OFFSET_Y
                st.target_angle, st.target_scale = 0.0, 0.82
                self.tweens.Create(
                    st,
                    TweenInfo(0.24, EasingStyle.Cubic, EasingDirection.In, delay_time=i * 0.018),
                    {"offset_x": 0.0, "offset_y": self.RETRACT_MINI_OFFSET_Y, "angle": 0.0, "scale": 0.82, "alpha": 0.0, "glow_alpha": 0.0},
                ).Play()
        else:
            mst.target_angle, mst.target_scale = -4.0, 1.0
            self.tweens.Create(
                mst,
                TweenInfo(0.34, EasingStyle.Quint, EasingDirection.Out),
                {
                    "offset_x": 0.0,
                    "offset_y": 0.0,
                    "angle": -4.0,
                    "scale": 1.0,
                    "mode_scale": mst.target_mode_scale,
                    "alpha": 255.0,
                },
            ).Play()

            self.was_target_selecting = is_selecting
            for i, st in enumerate(self.minis):
                self.tweens.CancelTweensOnInstance(st)
                fan_ang = self.last_base_angles[i] if i < len(self.last_base_angles) else 0.0
                if confirmed_idx is not None:
                    is_conf = i == confirmed_idx
                    goal_oy = -48.0 if is_conf else self.SINK_OFFSET_Y
                    goal_sc = 1.09 if is_conf else 0.85
                    goal_alpha = 255.0 if is_conf else 125.0
                    goal_glow = 195.0 if is_conf else 0.0
                    goal_ang = 0.0
                elif is_selecting:
                    is_sel = i == sel_idx
                    goal_oy, goal_sc = self.HALF_SINK_OFFSET_Y, 0.90
                    goal_alpha = 235.0 if is_sel else 190.0
                    goal_glow = 110.0 if is_sel else 0.0
                    goal_ang = fan_ang * 0.35
                else:
                    is_sel = i == sel_idx
                    goal_oy = -36.0 if is_sel else 0.0
                    goal_sc = 1.05 if is_sel else 1.0
                    goal_alpha = 255.0
                    goal_glow = 140.0 if is_sel else 0.0
                    goal_ang = fan_ang * 0.22 if is_sel else fan_ang

                st.target_ox, st.target_oy, st.target_angle, st.target_scale = 0.0, goal_oy, goal_ang, goal_sc
                self.tweens.Create(
                    st,
                    TweenInfo(0.34, EasingStyle.Quint, EasingDirection.Out, delay_time=i * 0.025),
                    {"offset_x": 0.0, "offset_y": goal_oy, "angle": goal_ang, "scale": goal_sc, "alpha": goal_alpha, "glow_alpha": goal_glow},
                ).Play()

    def sync_target_selection_sink(self, is_selecting: bool, selected_ability_idx: int, confirmed_idx: Optional[int]):
        active_selecting = bool(is_selecting) and not self.is_retracted
        if active_selecting == self.was_target_selecting:
            return
        self.was_target_selecting = active_selecting

        if self.is_retracted or not self.minis or confirmed_idx is not None:
            return

        for i, st in enumerate(self.minis):
            self.tweens.CancelTweensOnInstance(st)
            fan_ang = self.last_base_angles[i] if i < len(self.last_base_angles) else 0.0
            is_sel = i == selected_ability_idx

            if active_selecting:
                goal_oy, goal_sc, goal_ang = self.HALF_SINK_OFFSET_Y, 0.90, fan_ang * 0.35
                goal_alpha = 235.0 if is_sel else 190.0
                goal_glow = 110.0 if is_sel else 0.0
                info = TweenInfo(0.26, EasingStyle.Quint, EasingDirection.Out)
            else:
                goal_oy = -36.0 if is_sel else 0.0
                goal_sc = 1.05 if is_sel else 1.0
                goal_ang = fan_ang * 0.22 if is_sel else fan_ang
                goal_alpha = 255.0
                goal_glow = 140.0 if is_sel else 0.0
                info = TweenInfo(0.28, EasingStyle.Quint, EasingDirection.Out)

            st.target_ox, st.target_oy, st.target_angle, st.target_scale = 0.0, goal_oy, goal_ang, goal_sc
            self.tweens.Create(
                st,
                info,
                {"offset_x": 0.0, "offset_y": goal_oy, "angle": goal_ang, "scale": goal_sc, "alpha": goal_alpha, "glow_alpha": goal_glow},
            ).Play()

    def play_confirm(self, confirmed_idx: int):
        mst = self.main
        self.tweens.CancelTweensOnInstance(mst)
        mst.sheen_pos = -0.6
        self.tweens.Sequence(
            self.tweens.Create(mst, TweenInfo(0.13, EasingStyle.Quad, EasingDirection.Out), {"scale": 1.07, "angle": 0.0, "badge_scale": 1.24}),
            self.tweens.Create(mst, TweenInfo(0.30, EasingStyle.Quint, EasingDirection.Out), {"scale": 1.0, "angle": -4.0, "badge_scale": 1.0}),
        ).Play()
        self.tweens.Create(mst, TweenInfo(0.52, EasingStyle.Cubic, EasingDirection.Out), {"sheen_pos": 1.75}).Play()

        for i, st in enumerate(self.minis):
            self.tweens.CancelTweensOnInstance(st)
            if i == confirmed_idx:
                st.target_ox, st.target_oy, st.target_angle, st.target_scale = 0.0, -48.0, 0.0, 1.09
                st.sheen_pos = -0.6
                self.tweens.Sequence(
                    self.tweens.Create(st, TweenInfo(0.18, EasingStyle.Quad, EasingDirection.Out), {"offset_x": 0.0, "offset_y": -92.0, "angle": 0.0, "scale": 1.18, "alpha": 255.0, "glow_alpha": 255.0}),
                    self.tweens.Create(st, TweenInfo(0.34, EasingStyle.Quint, EasingDirection.Out), {"offset_x": 0.0, "offset_y": -48.0, "angle": 0.0, "scale": 1.09, "alpha": 255.0, "glow_alpha": 195.0}),
                ).Play()
                self.tweens.Create(st, TweenInfo(0.55, EasingStyle.Cubic, EasingDirection.Out), {"sheen_pos": 1.75}).Play()
                if i < len(self.last_card_centers):
                    self.spawn_burst(count=24, speed_scale=1.25, origin=self.last_card_centers[i])
            else:
                st.target_ox, st.target_oy, st.target_angle, st.target_scale = 0.0, self.SINK_OFFSET_Y, 0.0, 0.85
                self.tweens.Create(
                    st,
                    TweenInfo(0.42, EasingStyle.Back, EasingDirection.In, delay_time=abs(i - confirmed_idx) * 0.04),
                    {"offset_x": 0.0, "offset_y": self.SINK_OFFSET_Y, "angle": 0.0, "scale": 0.85, "alpha": 125.0, "glow_alpha": 0.0},
                ).Play()

        if not self.minis:
            self.spawn_burst(count=20, speed_scale=1.15)

    def animate_main_draw(
        self,
        has_previous: bool,
        on_swap_actor: callable,
    ):
        st = self.main
        self.tweens.CancelTweensOnInstance(st)

        if self.is_retracted:
            on_swap_actor()
            st.offset_x, st.offset_y, st.angle, st.scale, st.alpha = 0.0, self.RETRACT_MAIN_OFFSET_Y, 0.0, 0.92, 0.0
            return

        def _draw_in():
            on_swap_actor()
            if self.is_retracted:
                st.offset_x, st.offset_y, st.angle, st.scale, st.alpha = 0.0, self.RETRACT_MAIN_OFFSET_Y, 0.0, 0.92, 0.0
                return
            st.offset_x, st.offset_y, st.angle, st.scale, st.alpha, st.sheen_pos = 34.0, 92.0, -13.5, 0.84, 20.0, -0.7
            st.target_angle, st.target_scale = -4.0, 1.0
            self.tweens.Create(
                st,
                TweenInfo(0.48, EasingStyle.Quint, EasingDirection.Out),
                {
                    "offset_x": 0.0,
                    "offset_y": 0.0,
                    "angle": -4.0,
                    "scale": 1.0,
                    "mode_scale": st.target_mode_scale,
                    "alpha": 255.0,
                },
            ).Play()
            self.tweens.Create(
                st,
                TweenInfo(0.55, EasingStyle.Cubic, EasingDirection.Out, delay_time=0.08),
                {"sheen_pos": 1.75},
            ).Play()

        if not has_previous:
            _draw_in()
            return

        tuck_tw = self.tweens.Create(
            st,
            TweenInfo(0.15, EasingStyle.Quad, EasingDirection.In),
            {"offset_x": 24.0, "offset_y": 54.0, "angle": -11.0, "scale": 0.88, "alpha": 35.0},
        )
        tuck_tw.Completed.Once(lambda _s: _draw_in())
        tuck_tw.Play()

    def deal_minis(
        self,
        loadout: List[LoadoutCardData],
        selected_ability_idx: int,
        confirmed_idx: Optional[int],
        is_selecting: bool,
    ):
        n = len(loadout)
        self.minis = [MiniCardAnimState() for _ in range(n)]
        self.last_hovered_idx = None

        if self.is_retracted:
            for st in self.minis:
                st.offset_x, st.offset_y, st.angle, st.scale, st.alpha = 0.0, self.RETRACT_MINI_OFFSET_Y, 0.0, 0.82, 0.0
                st.target_ox, st.target_oy, st.target_angle, st.target_scale = 0.0, self.RETRACT_MINI_OFFSET_Y, 0.0, 0.82
            return

        self.was_target_selecting = is_selecting
        for i, st in enumerate(self.minis):
            rel = i - (n - 1) / 2.0
            fan_angle = -rel * 4.8

            if confirmed_idx is not None:
                is_conf = i == confirmed_idx
                st.offset_x, st.offset_y, st.angle, st.scale = 0.0, 260.0 if is_conf else self.SINK_OFFSET_Y, 0.0, 0.85
                st.alpha = 0.0 if is_conf else 125.0
                st.target_ox, st.target_oy, st.target_angle, st.target_scale = 0.0, (-48.0 if is_conf else self.SINK_OFFSET_Y), 0.0, (1.09 if is_conf else 0.85)
                if is_conf:
                    self.tweens.Create(st, TweenInfo(0.42, EasingStyle.Quint, EasingDirection.Out), {"offset_x": 0.0, "offset_y": -48.0, "angle": 0.0, "scale": 1.09, "alpha": 255.0, "glow_alpha": 195.0}).Play()
                    self.tweens.Create(st, TweenInfo(0.48, EasingStyle.Cubic, EasingDirection.Out, delay_time=0.14), {"sheen_pos": 1.65}).Play()
                continue

            is_sel = i == selected_ability_idx
            st.offset_x, st.offset_y, st.angle, st.scale, st.alpha = 180.0 - rel * 24.0, 240.0, -16.0, 0.68, 0.0

            if is_selecting:
                goal_oy, goal_ang, goal_sc = self.HALF_SINK_OFFSET_Y, fan_angle * 0.35, 0.90
                goal_alpha = 235.0 if is_sel else 190.0
                goal_glow = 110.0 if is_sel else 0.0
            else:
                goal_oy = -36.0 if is_sel else 0.0
                goal_ang = fan_angle * 0.22 if is_sel else fan_angle
                goal_sc = 1.05 if is_sel else 1.0
                goal_alpha = 255.0
                goal_glow = 140.0 if is_sel else 0.0

            st.target_ox, st.target_oy, st.target_angle, st.target_scale = 0.0, goal_oy, goal_ang, goal_sc
            self.tweens.Create(
                st,
                TweenInfo(0.52, EasingStyle.Quint, EasingDirection.Out, delay_time=i * 0.065),
                {"offset_x": 0.0, "offset_y": goal_oy, "angle": goal_ang, "scale": goal_sc, "alpha": goal_alpha, "glow_alpha": goal_glow},
            ).Play()
            if is_sel and not is_selecting:
                self.tweens.Create(st, TweenInfo(0.48, EasingStyle.Cubic, EasingDirection.Out, delay_time=i * 0.065 + 0.16), {"sheen_pos": 1.65}).Play()

    def update_main_hover(self, is_hov: bool):
        if self.is_retracted or is_hov == self.was_main_hovered:
            return
        self.was_main_hovered = is_hov
        mst = self.main
        goal_ang = -1.2 if is_hov else -4.0
        goal_sc = 1.045 if is_hov else 1.0
        mst.target_angle, mst.target_scale = goal_ang, goal_sc
        self.tweens.Create(mst, TweenInfo(0.24, EasingStyle.Quart, EasingDirection.Out), {"angle": goal_ang, "scale": goal_sc}).Play()
        if is_hov:
            mst.sheen_pos = -0.6
            self.tweens.Create(mst, TweenInfo(0.50, EasingStyle.Cubic, EasingDirection.Out), {"sheen_pos": 1.7}).Play()

    def update_fan_hover(
        self,
        base_angles: List[float],
        hovered_idx: Optional[int],
        selected_ability_idx: int,
        confirmed_idx: Optional[int],
        is_selecting: bool,
    ):
        if self.is_retracted or not self.minis:
            return
        n = len(self.minis)

        if confirmed_idx is not None:
            for i, st in enumerate(self.minis):
                if i == confirmed_idx:
                    is_hov = hovered_idx == i
                    goal_oy, goal_sc = (-58.0 if is_hov else -48.0), (1.12 if is_hov else 1.09)
                    if abs(st.target_oy - goal_oy) > 0.1 or abs(st.target_scale - goal_sc) > 0.004:
                        st.target_ox, st.target_oy, st.target_angle, st.target_scale = 0.0, goal_oy, 0.0, goal_sc
                        self.tweens.Create(
                            st, TweenInfo(0.22, EasingStyle.Quart, EasingDirection.Out),
                            {"offset_x": 0.0, "offset_y": goal_oy, "angle": 0.0, "scale": goal_sc, "glow_alpha": 225.0 if is_hov else 195.0},
                        ).Play()
                elif abs(st.target_oy - self.SINK_OFFSET_Y) > 0.1:
                    st.target_ox, st.target_oy, st.target_angle, st.target_scale = 0.0, self.SINK_OFFSET_Y, 0.0, 0.85
                    self.tweens.Create(
                        st, TweenInfo(0.32, EasingStyle.Cubic, EasingDirection.Out),
                        {"offset_x": 0.0, "offset_y": self.SINK_OFFSET_Y, "angle": 0.0, "scale": 0.85, "alpha": 125.0, "glow_alpha": 0.0},
                    ).Play()
            self.last_hovered_idx = hovered_idx
            return

        if is_selecting:
            for i, st in enumerate(self.minis):
                is_hov = i == hovered_idx
                is_sel = i == selected_ability_idx
                fan_ang = base_angles[i] if i < len(base_angles) else 0.0
                goal_oy = (self.HALF_SINK_OFFSET_Y - 18.0) if is_hov else self.HALF_SINK_OFFSET_Y
                goal_sc = 0.93 if is_hov else 0.90
                goal_ang = (fan_ang * 0.2) if is_hov else (fan_ang * 0.35)
                if abs(st.target_oy - goal_oy) > 0.1 or abs(st.target_scale - goal_sc) > 0.004 or abs(st.target_angle - goal_ang) > 0.1:
                    st.target_ox, st.target_oy, st.target_angle, st.target_scale = 0.0, goal_oy, goal_ang, goal_sc
                    self.tweens.Create(
                        st, TweenInfo(0.20, EasingStyle.Quart, EasingDirection.Out),
                        {"offset_x": 0.0, "offset_y": goal_oy, "angle": goal_ang, "scale": goal_sc, "alpha": 248.0 if (is_hov or is_sel) else 190.0, "glow_alpha": 150.0 if (is_hov or is_sel) else 0.0},
                    ).Play()
            self.last_hovered_idx = hovered_idx
            return

        focus_idx = hovered_idx if hovered_idx is not None else (selected_ability_idx if 0 <= selected_ability_idx < n else None)
        for i, st in enumerate(self.minis):
            is_hov = i == hovered_idx
            is_sel = i == selected_ability_idx
            fan_ang = base_angles[i] if i < len(base_angles) else 0.0
            part_ox = (-28.0 if i < focus_idx else 28.0) if (focus_idx is not None and i != focus_idx) else 0.0

            if is_hov:
                goal_oy, goal_ang, goal_sc, goal_glow, dur = -72.0, 0.0, 1.11, 220.0, 0.24
            elif is_sel:
                goal_oy, goal_ang, goal_sc, goal_glow, dur = -36.0, fan_ang * 0.22, 1.05, 140.0, 0.26
            else:
                goal_oy, goal_ang, goal_sc, goal_glow, dur = 0.0, fan_ang, 1.0, 0.0, 0.26

            if abs(st.target_ox - part_ox) > 0.1 or abs(st.target_oy - goal_oy) > 0.1 or abs(st.target_angle - goal_ang) > 0.1 or abs(st.target_scale - goal_sc) > 0.004:
                st.target_ox, st.target_oy, st.target_angle, st.target_scale = part_ox, goal_oy, goal_ang, goal_sc
                self.tweens.Create(
                    st, TweenInfo(dur, EasingStyle.Quart, EasingDirection.Out),
                    {"offset_x": part_ox, "offset_y": goal_oy, "angle": goal_ang, "scale": goal_sc, "glow_alpha": goal_glow},
                ).Play()

            if is_hov and self.last_hovered_idx != i:
                st.sheen_pos = -0.6
                self.tweens.Create(st, TweenInfo(0.45, EasingStyle.Cubic, EasingDirection.Out), {"sheen_pos": 1.65}).Play()

        self.last_hovered_idx = hovered_idx

    def trigger_ability_select(self, ability_idx: int, is_selecting: bool):
        self.pulse_badge(1.16)
        if 0 <= ability_idx < len(self.minis):
            st = self.minis[ability_idx]
            if is_selecting:
                st.target_scale, st.target_oy = 0.90, self.HALF_SINK_OFFSET_Y
                self.tweens.Create(st, TweenInfo(0.22, EasingStyle.Quart, EasingDirection.Out), {"scale": 0.90, "offset_y": self.HALF_SINK_OFFSET_Y, "glow_alpha": 120.0}).Play()
                return

            st.target_scale, st.target_oy, st.target_angle = 1.06, -40.0, 0.0
            self.tweens.Sequence(
                self.tweens.Create(st, TweenInfo(0.14, EasingStyle.Quad, EasingDirection.Out), {"scale": 1.15, "offset_y": -84.0, "angle": 0.0, "glow_alpha": 245.0}),
                self.tweens.Create(st, TweenInfo(0.32, EasingStyle.Quint, EasingDirection.Out), {"scale": 1.06, "offset_y": -40.0, "glow_alpha": 150.0}),
            ).Play()
            st.sheen_pos = -0.6
            self.tweens.Create(st, TweenInfo(0.48, EasingStyle.Cubic, EasingDirection.Out), {"sheen_pos": 1.7}).Play()
            if ability_idx < len(self.last_card_centers):
                self.spawn_burst(count=14, speed_scale=1.05, origin=self.last_card_centers[ability_idx])
                return

        self.spawn_burst(count=12, speed_scale=0.95)