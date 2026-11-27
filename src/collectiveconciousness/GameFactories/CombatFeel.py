from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Dict, List, Optional

from ..WorldFactories.Camera25D import Camera25D
from ..WorldFactories.WorldConstruct import StageActor, WorldConstruct
from .GameMechanic import CombatFeedbackEvent


@dataclass
class ActorHitShakeState:
    elapsed: float = 0.0
    duration: float = 0.34
    intensity: float = 1.0
    knock_dir: float = 1.0
    phase_a: float = 0.0
    phase_b: float = 1.7
    applied_dx: float = 0.0
    applied_dy: float = 0.0


class CombatFeelController:
    """Mengelola hit-shake proporsional damage pada aktor panggung & framing kamera."""

    def __init__(self):
        self._shakes: Dict[str, ActorHitShakeState] = {}

    @property
    def has_active_shakes(self) -> bool:
        return bool(self._shakes)

    @staticmethod
    def compute_hit_intensity(ev: CombatFeedbackEvent, target: StageActor) -> float:
        raw_impact = max(1.0, float(ev.amount) + float(ev.mitigated) * 0.45)
        max_hp = max(10.0, float(getattr(target, "max_hp", 50)))
        dmg_factor = (raw_impact / 18.0) ** 0.78
        ratio_factor = ((raw_impact / max_hp) / 0.25) ** 0.72
        intensity = 0.55 * dmg_factor + 0.45 * ratio_factor

        grade_up = str(ev.hit_grade or "").strip().upper()
        lbl_up = str(ev.label or "").strip().upper()

        if grade_up == "MISS" or "GRAZE" in lbl_up:
            intensity *= 0.65
        elif grade_up == "PERFECT" or lbl_up.endswith("!"):
            intensity *= 1.32

        if "OVER" in lbl_up:
            intensity *= 1.12

        if ev.event_type == "ko" or getattr(target, "hp", 1) <= 0:
            intensity = max(intensity * 1.35, 1.65)

        return max(0.28, min(2.85, intensity))

    def trigger_shake(self, target: StageActor, intensity: float, knock_dir: float = 1.0) -> float:
        duration = 0.24 + min(0.36, intensity * 0.14)
        existing = self._shakes.get(target.actor_id)
        if existing is not None:
            existing.elapsed = 0.0
            existing.duration = max(existing.duration, duration)
            existing.intensity = min(3.10, max(intensity, existing.intensity * 0.68 + intensity * 0.58))
            existing.knock_dir = knock_dir
            existing.phase_a = random.uniform(0.0, math.tau)
            existing.phase_b = random.uniform(0.0, math.tau)
        else:
            self._shakes[target.actor_id] = ActorHitShakeState(
                elapsed=0.0,
                duration=duration,
                intensity=intensity,
                knock_dir=knock_dir,
                phase_a=random.uniform(0.0, math.tau),
                phase_b=random.uniform(0.0, math.tau),
            )
        return duration

    def restore_positions(self, world: Optional[WorldConstruct]):
        """Mengembalikan posisi aktor ke koordinat logis sebelum logika mekanik berjalan."""
        if not self._shakes or world is None:
            return
        for actor_id, st in list(self._shakes.items()):
            actor = world.get_actor(actor_id)
            if actor is None:
                self._shakes.pop(actor_id, None)
                continue
            if st.applied_dx != 0.0 or st.applied_dy != 0.0:
                actor.x -= st.applied_dx
                actor.y -= st.applied_dy
                st.applied_dx = 0.0
                st.applied_dy = 0.0

    def apply_shakes(self, dt: float, world: Optional[WorldConstruct]) -> bool:
        if not self._shakes or world is None:
            return False

        finished_ids: List[str] = []
        for actor_id, st in self._shakes.items():
            actor = world.get_actor(actor_id)
            if actor is None:
                finished_ids.append(actor_id)
                continue

            st.elapsed += dt
            if st.elapsed >= st.duration:
                setattr(actor, "hit_shake_x", 0.0)
                setattr(actor, "hit_shake_y", 0.0)
                setattr(actor, "hit_flash_alpha", 0)
                finished_ids.append(actor_id)
                continue

            u = max(0.0, min(1.0, st.elapsed / max(0.001, st.duration)))
            env = (1.0 - u) ** 1.65
            max_amp_x = 0.07 + (st.intensity ** 1.18) * 0.19
            max_amp_y = 0.015 + (st.intensity ** 1.25) * 0.045
            freq = 42.0 + st.intensity * 28.0
            roughness = min(0.65, 0.14 + (st.intensity ** 1.15) * 0.20)

            t = st.elapsed
            primary = math.cos(t * freq) * 0.82 + st.knock_dir * math.exp(-t * 14.0) * 0.55
            jitter_x = (math.sin(t * freq * 2.31 + st.phase_a) * 0.65 + math.cos(t * freq * 3.73 + st.phase_b) * 0.35) * roughness
            jitter_y = math.sin(t * freq * 1.87 + st.phase_b) * 0.70 + math.cos(t * freq * 3.19 + st.phase_a) * 0.30

            dx = (primary + jitter_x) * max_amp_x * env
            dy = abs(jitter_y) * max_amp_y * env

            actor.x += dx
            actor.y += dy
            st.applied_dx, st.applied_dy = dx, dy
            setattr(actor, "hit_shake_x", dx)
            setattr(actor, "hit_shake_y", dy)
            setattr(actor, "hit_flash_alpha", int(220 * max(0.0, 1.0 - u * 2.4)))

        for fid in finished_ids:
            self._shakes.pop(fid, None)
        return True

    def clear(self, world: Optional[WorldConstruct]):
        self.restore_positions(world)
        if world is not None:
            for actor_id in list(self._shakes.keys()):
                actor = world.get_actor(actor_id)
                if actor is not None:
                    setattr(actor, "hit_shake_x", 0.0)
                    setattr(actor, "hit_shake_y", 0.0)
                    setattr(actor, "hit_flash_alpha", 0)
        self._shakes.clear()

    @staticmethod
    def focus_on_actor(camera: Camera25D, actor: Optional[StageActor], zoom_z: float = 9.2):
        if actor is not None:
            camera.focus_on(actor.x * 0.55, actor.y + 3.15, zoom_z)

    @classmethod
    def focus_on_targets(
        cls,
        camera: Camera25D,
        targets: List[StageActor],
        fallback_actor: Optional[StageActor],
        zoom_z: float = 9.2,
    ):
        if not targets:
            cls.focus_on_actor(camera, fallback_actor, zoom_z=zoom_z)
            return
        if len(targets) == 1:
            cls.focus_on_actor(camera, targets[0], zoom_z=zoom_z)
            return
        avg_x = sum(t.x for t in targets) / len(targets)
        avg_y = sum(t.y for t in targets) / len(targets)
        camera.focus_on(avg_x * 0.55, avg_y + 3.15, zoom_z + 0.6)

    @staticmethod
    def zoom_out_stage(camera: Camera25D, instant: bool = False):
        max_z = getattr(camera, "MAX_ZOOM_Z", 16.8)
        camera.focus_on(0.0, 3.65, max_z)
        if instant:
            camera.x, camera.y, camera.z = camera.target_x, camera.target_y, camera.target_z