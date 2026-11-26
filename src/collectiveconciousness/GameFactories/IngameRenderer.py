from __future__ import annotations

from dataclasses import dataclass
import math
import random
import pygame
from typing import Any, Callable, Dict, List, Optional, Tuple
from ..Factories.PageManager import AppContext, BaseRendererGroup
from ..Factories.UIFactory import get_gl_renderer
from ..WorldFactories.WorldRenderer import WorldRenderer
from ..WorldFactories.WorldConstruct import StageActor, WorldConstruct
from .IngameHUD import IngameHUD
from .GameMechanic import ActionExecutionStep, CombatFeedbackEvent, CombatResolver, TurnEconomy


@dataclass
class _ActorHitShakeState:
    elapsed: float = 0.0
    duration: float = 0.34
    intensity: float = 1.0
    knock_dir: float = 1.0
    phase_a: float = 0.0
    phase_b: float = 1.7
    applied_dx: float = 0.0
    applied_dy: float = 0.0


class IngameRenderer(BaseRendererGroup):
    """Renderer Khusus UI In-Game di atas Panggung 2.5D dengan delegasi aturan ke TurnEconomy."""

    group_id = "ingame_ui"
    CAUTION_DURATION: float = 2.45
    PHASE_ANNOUNCE_DURATION: float = 1.55
    CONFIRM_SWITCH_DELAY: float = 0.62

    def __init__(
        self,
        ctx: AppContext,
        world_renderer: WorldRenderer,
        on_return_main_menu: Optional[Callable[[], None]] = None,
        mechanic: Optional[TurnEconomy] = None,
    ):
        super().__init__(ctx)
        self.world_renderer = world_renderer
        self.on_return_main_menu = on_return_main_menu
        self.mechanic: TurnEconomy = mechanic or TurnEconomy()
        self.mechanic.on_target_changed = self._on_target_changed
        self.mechanic.on_phase_changed = self._on_phase_changed
        self.mechanic.on_execution_step_started = self._on_execution_step_started
        self.mechanic.on_execution_finished = self._on_execution_finished
        self.mechanic.on_feedback_emitted = self._on_feedback_emitted
        self.hud = IngameHUD(mechanic=self.mechanic)

        self.is_paused: bool = False
        self._last_dsp_preset: Optional[str] = None
        self._was_combat_entering: bool = False
        self._cutin_detonated: bool = False

        self._caution_active: bool = False
        self._caution_elapsed: float = 0.0

        self._phase_announce_active: bool = False
        self._phase_announce_label: str = "PLAYER PHASE"
        self._phase_announce_elapsed: float = 0.0

        self._pending_switch_timer: float = 0.0
        self._actor_hit_shakes: Dict[str, _ActorHitShakeState] = {}

        self._hud_dirty: bool = True
        self._last_hud_snapshot: Optional[Tuple[Any, ...]] = None
        self._was_hovering_hud: bool = False

    @property
    def turn_number(self) -> int:
        return self.mechanic.state.turn_number

    @property
    def phase_label(self) -> str:
        return self.mechanic.state.phase_label

    # ==========================================================================
    # HUD DIRTY SNAPSHOT TRACKING (AVOID REDUNDANT FULLSCREEN HUD UPLOADS)
    # ==========================================================================
    def mark_hud_dirty(self, anim_duration: float = 0.0):
        self._hud_dirty = True
        self.hud.mark_dirty(anim_duration=anim_duration)

    def _build_hud_snapshot(self) -> Tuple[Any, ...]:
        world = self.world_renderer.world
        cam = self.world_renderer.camera
        ts = self.mechanic.state.target_selection
        actor_states = tuple(
            (
                a.actor_id,
                getattr(a, "hp", 0),
                getattr(a, "max_hp", 0),
                getattr(a, "shield", 0),
                getattr(a, "ap", 0),
                getattr(a, "energy", 0),
                round(float(a.x), 3),
                round(float(a.y), 3),
                self.mechanic.is_actor_confirmed(a),
            )
            for a in world.actors
        )
        return (
            world.mode,
            world.selected_actor_id,
            world.hovered_actor_id,
            self.turn_number,
            self.phase_label,
            self.is_paused,
            self.hud.selected_ability_idx,
            ts.is_selecting,
            ts.source_actor_id,
            tuple(ts.selected_target_ids),
            self.mechanic.state.active_step is not None,
            round(float(cam.x), 3),
            round(float(cam.y), 3),
            round(float(cam.z), 3),
            round(float(getattr(cam, "shake_x", 0.0)), 3),
            round(float(getattr(cam, "shake_y", 0.0)), 3),
            actor_states,
        )

    def consume_dirty(self) -> bool:
        hud_sub_dirty = self.hud.consume_dirty()
        if (
            self.world_renderer.is_moderngl_active
            or get_gl_renderer() is not None
            or self.world_renderer.is_combat_entering
            or self._caution_active
            or self._phase_announce_active
            or self.mechanic.is_puzzle_active()
            or bool(self._actor_hit_shakes)
            or bool(self.mechanic.state.feedback_events)
        ):
            self._hud_dirty = False
            self._last_hud_snapshot = None
            return True

        snap = self._build_hud_snapshot()
        state_changed = snap != self._last_hud_snapshot
        if state_changed:
            self._last_hud_snapshot = snap
        is_dirty = self._hud_dirty or hud_sub_dirty or state_changed
        self._hud_dirty = False
        return is_dirty

    # ==========================================================================
    # HIT-SHAKE SYSTEM (PROPORTIONAL TO ATTACK IMPACT)
    # ==========================================================================
    @staticmethod
    def _compute_hit_shake_intensity(ev: CombatFeedbackEvent, target: StageActor) -> float:
        raw_impact = max(1.0, float(ev.amount) + float(ev.mitigated) * 0.45)
        max_hp = max(10.0, float(getattr(target, "max_hp", 50)))
        hp_ratio = raw_impact / max_hp

        dmg_factor = (raw_impact / 18.0) ** 0.78
        ratio_factor = (hp_ratio / 0.25) ** 0.72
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

    def _trigger_actor_hit_shake(
        self,
        target: StageActor,
        intensity: float,
        knock_dir: float = 1.0,
    ):
        duration = 0.24 + min(0.36, intensity * 0.14)
        existing = self._actor_hit_shakes.get(target.actor_id)
        if existing is not None:
            boosted = min(3.10, max(intensity, existing.intensity * 0.68 + intensity * 0.58))
            existing.elapsed = 0.0
            existing.duration = max(existing.duration, duration)
            existing.intensity = boosted
            existing.knock_dir = knock_dir
            existing.phase_a = random.uniform(0.0, math.tau)
            existing.phase_b = random.uniform(0.0, math.tau)
        else:
            self._actor_hit_shakes[target.actor_id] = _ActorHitShakeState(
                elapsed=0.0,
                duration=duration,
                intensity=intensity,
                knock_dir=knock_dir,
                phase_a=random.uniform(0.0, math.tau),
                phase_b=random.uniform(0.0, math.tau),
            )
        self.mark_hud_dirty(anim_duration=duration)

    def _restore_actor_hit_shakes(self, world: Optional[WorldConstruct]):
        """Mengembalikan posisi aktor ke koordinat logis sebelum logika mekanik dieksekusi."""
        if not self._actor_hit_shakes or world is None:
            return
        for actor_id, st in list(self._actor_hit_shakes.items()):
            actor = world.get_actor(actor_id)
            if actor is None:
                self._actor_hit_shakes.pop(actor_id, None)
                continue
            if st.applied_dx != 0.0 or st.applied_dy != 0.0:
                actor.x -= st.applied_dx
                actor.y -= st.applied_dy
                st.applied_dx = 0.0
                st.applied_dy = 0.0

    def _apply_actor_hit_shakes(self, dt: float, world: Optional[WorldConstruct]):
        """Menginterpolasi getaran kasar pada aktor yang terserang dan menerapkannya ke posisi render."""
        if not self._actor_hit_shakes or world is None:
            return

        finished_ids: List[str] = []
        for actor_id, st in self._actor_hit_shakes.items():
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
            jitter_x = (
                math.sin(t * freq * 2.31 + st.phase_a) * 0.65
                + math.cos(t * freq * 3.73 + st.phase_b) * 0.35
            ) * roughness
            jitter_y = (
                math.sin(t * freq * 1.87 + st.phase_b) * 0.70
                + math.cos(t * freq * 3.19 + st.phase_a) * 0.30
            )

            dx = (primary + jitter_x) * max_amp_x * env
            dy = abs(jitter_y) * max_amp_y * env

            actor.x += dx
            actor.y += dy
            st.applied_dx = dx
            st.applied_dy = dy

            setattr(actor, "hit_shake_x", dx)
            setattr(actor, "hit_shake_y", dy)
            setattr(actor, "hit_flash_alpha", int(220 * max(0.0, 1.0 - u * 2.4)))

        for fid in finished_ids:
            self._actor_hit_shakes.pop(fid, None)
        self._hud_dirty = True

    def _clear_actor_hit_shakes(self, world: Optional[WorldConstruct]):
        self._restore_actor_hit_shakes(world)
        if world is not None:
            for actor_id in list(self._actor_hit_shakes.keys()):
                actor = world.get_actor(actor_id)
                if actor is not None:
                    setattr(actor, "hit_shake_x", 0.0)
                    setattr(actor, "hit_shake_y", 0.0)
                    setattr(actor, "hit_flash_alpha", 0)
        self._actor_hit_shakes.clear()
        self._hud_dirty = True

    def _on_feedback_emitted(self, ev: CombatFeedbackEvent):
        self.mark_hud_dirty(anim_duration=0.45)
        if ev.event_type not in ("damage", "ko"):
            return
        world = self.world_renderer.world
        target = world.get_actor(ev.target_actor_id)
        if target is None:
            return

        source = world.get_actor(ev.source_actor_id)
        if source is not None and abs(float(target.x) - float(source.x)) > 1e-3:
            knock_dir = 1.0 if float(target.x) >= float(source.x) else -1.0
        else:
            knock_dir = 1.0 if target.faction == "enemy" else -1.0

        intensity = self._compute_hit_shake_intensity(ev, target)
        self._trigger_actor_hit_shake(target, intensity=intensity, knock_dir=knock_dir)
        self.hud.trigger_unit_panel_shake(target.actor_id, intensity=intensity)

        if intensity >= 1.15:
            cam_shake = min(0.68, (intensity - 0.85) * 0.28)
            self.world_renderer.camera.add_shake(cam_shake)

    def _trigger_phase_announcement(self, phase_label: str):
        self._phase_announce_label = phase_label or self.phase_label
        self._phase_announce_elapsed = 0.0
        self._phase_announce_active = True
        self.mark_hud_dirty(anim_duration=self.PHASE_ANNOUNCE_DURATION)

    def _on_phase_changed(self, new_phase: str):
        self._trigger_phase_announcement(new_phase)

    def on_enter(self, payload: Optional[Dict[str, Any]] = None):
        super().on_enter(payload)
        self._clear_actor_hit_shakes(self.world_renderer.world)
        self.is_paused = False
        self._last_dsp_preset = None
        self._was_combat_entering = self.world_renderer.is_combat_entering
        self._cutin_detonated = False
        self._caution_active = False
        self._caution_elapsed = 0.0
        self._phase_announce_active = False
        self._phase_announce_elapsed = 0.0
        self._pending_switch_timer = 0.0
        self._last_hud_snapshot = None
        self.hud.tarot_widget.set_interaction_enabled(True)
        self.hud.set_tarot_cards_retracted(False)
        self.mechanic.init_combat(self.world_renderer.world)
        self.mark_hud_dirty(anim_duration=0.45)

        if self.world_renderer.world.mode == "combat":
            self._zoom_out_stage(instant=True)
            if self._was_combat_entering:
                self.world_renderer.camera.add_shake(0.85)

    def on_exit(self):
        self._clear_actor_hit_shakes(self.world_renderer.world)
        self.is_paused = False
        self.hud.tarot_widget.set_interaction_enabled(True)
        super().on_exit()

    def on_resize(self, bounds: Tuple[int, int]):
        self.hud.tarot_widget.on_resize(bounds)
        self._last_hud_snapshot = None
        self.mark_hud_dirty()

    def _get_selected_actor(self) -> Optional[StageActor]:
        world = self.world_renderer.world
        return world.get_actor(world.selected_actor_id)

    def _focus_on_actor(self, actor: Optional[StageActor], zoom_z: float = 9.2):
        if actor is None:
            return
        self.world_renderer.camera.focus_on(actor.x * 0.55, actor.y + 3.15, zoom_z)

    def _focus_on_targets(self, targets: List[StageActor], zoom_z: float = 9.2):
        if not targets:
            self._focus_on_actor(self._get_selected_actor(), zoom_z=zoom_z)
            return
        if len(targets) == 1:
            self._focus_on_actor(targets[0], zoom_z=zoom_z)
            return
        avg_x = sum(t.x for t in targets) / len(targets)
        avg_y = sum(t.y for t in targets) / len(targets)
        self.world_renderer.camera.focus_on(avg_x * 0.55, avg_y + 3.15, zoom_z + 0.6)

    def _zoom_out_stage(self, instant: bool = False):
        cam = self.world_renderer.camera
        max_z = getattr(cam, "MAX_ZOOM_Z", 16.8)
        cam.focus_on(0.0, 3.65, max_z)
        if instant:
            cam.x = cam.target_x
            cam.y = cam.target_y
            cam.z = cam.target_z

    def _on_execution_step_started(self, step: ActionExecutionStep):
        world = self.world_renderer.world
        cat_low = step.card.category.strip().lower()
        targets = CombatResolver.resolve_step_targets(world, step)

        self.hud.set_tarot_cards_retracted(True)
        self.mark_hud_dirty(anim_duration=0.40)

        if "ranged" in cat_low:
            self._zoom_out_stage()
        elif "support" in cat_low:
            self._focus_on_targets(targets, zoom_z=9.2)
        else:
            self._focus_on_targets(targets, zoom_z=9.2)

    def _on_execution_finished(self):
        self.hud.set_tarot_cards_retracted(False)
        self.mark_hud_dirty(anim_duration=0.40)

    def _on_target_changed(self, target_actor_id: Optional[str]):
        self.mark_hud_dirty(anim_duration=0.25)
        if target_actor_id:
            target_actor = self.world_renderer.world.get_actor(target_actor_id)
            if target_actor is not None:
                self._focus_on_actor(target_actor)
                return
        self._focus_on_actor(self._get_selected_actor())

    def _finish_caution_and_draw_tarot(self):
        self._caution_active = False
        self._caution_elapsed = 0.0
        self._zoom_out_stage()
        self.hud.tarot_widget.trigger_character_select(self._get_selected_actor())
        self.mark_hud_dirty(anim_duration=0.45)
        self._trigger_phase_announcement(self.phase_label)

    def _select_actor(self, actor: StageActor):
        self._pending_switch_timer = 0.0
        self.mechanic.cancel_target_selection()
        world = self.world_renderer.world
        if actor.actor_id == world.selected_actor_id:
            self.hud.tarot_widget.trigger_character_select(actor)
        else:
            world.selected_actor_id = actor.actor_id
        self.mark_hud_dirty(anim_duration=0.42)
        self._focus_on_actor(actor)

    def _cycle_next_actor(self, prefer_unconfirmed: bool = False):
        self._pending_switch_timer = 0.0
        self.mechanic.cancel_target_selection()
        world = self.world_renderer.world
        allies = [a for a in world.actors if a.faction == "player" and getattr(a, "hp", 1) > 0]
        if not allies:
            allies = [a for a in world.actors if a.faction == "player"]
        pool = allies if allies else world.actors
        if not pool:
            return

        cur_id = world.selected_actor_id
        ids = [a.actor_id for a in pool]
        start_idx = (ids.index(cur_id) + 1) % len(pool) if cur_id in ids else 0
        ordered = [pool[(start_idx + offset) % len(pool)] for offset in range(len(pool))]

        next_actor = ordered[0]
        if prefer_unconfirmed:
            unconfirmed = [a for a in ordered if not self.mechanic.is_actor_confirmed(a)]
            if unconfirmed:
                next_actor = unconfirmed[0]

        self._select_actor(next_actor)

    def _on_action_confirmed_schedule_switch(self):
        world = self.world_renderer.world
        if self.mechanic.has_unconfirmed_player(world):
            self._pending_switch_timer = self.CONFIRM_SWITCH_DELAY
        else:
            self._focus_on_actor(self._get_selected_actor())

    def _handle_main_tarot_click(self):
        world = self.world_renderer.world
        outcome = self.hud.confirm_current_actor(world, self.phase_label)

        if outcome == "target_started":
            self._play_action_sfx(True)
            return
        if outcome == "confirmed":
            self._play_action_sfx(True)
            self._on_action_confirmed_schedule_switch()
            return
        if outcome == "denied":
            self._play_action_sfx(False)
            return

        self._play_action_sfx(True)
        self._cycle_next_actor(prefer_unconfirmed=True)

    def _advance_turn(self):
        self._pending_switch_timer = 0.0
        self.mechanic.advance_phase(self.world_renderer.world)
        self.mark_hud_dirty(anim_duration=0.45)

    def _play_action_sfx(self, success: bool):
        if not self.ctx.sfx_mgr:
            return
        candidates = ("UIClick",) if success else ("UIError", "Deny", "UIClick")
        for name in candidates:
            try:
                self.ctx.sfx_mgr.play(name)
                break
            except Exception:
                continue

    def update(self, dt: float, bounds: Tuple[int, int]):
        safe_dt = max(0.0, min(0.05, float(dt)))
        world = self.world_renderer.world

        # Pulihkan posisi aktor sebelum mekanik/timeline berjalan agar tidak ada drift
        self._restore_actor_hit_shakes(world)

        is_entering = self.world_renderer.is_combat_entering

        if is_entering:
            self._zoom_out_stage()
            dur = max(0.01, float(getattr(self.world_renderer, "CUTIN_DURATION", 1.15)))
            u = float(getattr(self.world_renderer, "combat_enter_elapsed", 0.0)) / dur
            if u >= 0.56 and not self._cutin_detonated:
                self._cutin_detonated = True
                self.world_renderer.camera.add_shake(0.95)

        if self._was_combat_entering and not is_entering:
            self._caution_active = True
            self._caution_elapsed = 0.0
            self.mark_hud_dirty(anim_duration=self.CAUTION_DURATION)
            self._zoom_out_stage()
            self.world_renderer.camera.add_shake(0.75)
            if self.ctx.sfx_mgr:
                for sfx_name in ("Caution", "Warning", "Alert", "UIClick"):
                    try:
                        self.ctx.sfx_mgr.play(sfx_name)
                        break
                    except Exception:
                        continue

        self._was_combat_entering = is_entering

        if self._caution_active:
            self._zoom_out_stage()
            self._caution_elapsed += safe_dt
            if self._caution_elapsed >= self.CAUTION_DURATION:
                self._finish_caution_and_draw_tarot()

        if self._phase_announce_active and not self.is_paused:
            self._phase_announce_elapsed += safe_dt
            if self._phase_announce_elapsed >= self.PHASE_ANNOUNCE_DURATION:
                self._phase_announce_active = False
                self._hud_dirty = True

        ts = self.mechanic.state.target_selection
        if ts.is_selecting and ts.source_actor_id != world.selected_actor_id:
            self.mechanic.cancel_target_selection()

        if self._pending_switch_timer > 0.0:
            self._pending_switch_timer = max(0.0, self._pending_switch_timer - safe_dt)
            if self._pending_switch_timer == 0.0 and not self.is_paused and self.phase_label == "PLAYER PHASE":
                self._cycle_next_actor(prefer_unconfirmed=True)

        if not self.is_paused:
            self.mechanic.update(safe_dt, world)
            self._apply_actor_hit_shakes(safe_dt, world)

        self.hud.update(safe_dt)

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if self.world_renderer.is_combat_entering:
            return True

        if event.type == pygame.MOUSEMOTION:
            hovering_now = self.hud.is_point_over_hud(event.pos, is_paused=self.is_paused)
            if hovering_now or self._was_hovering_hud:
                self.mark_hud_dirty(anim_duration=0.18)
            self._was_hovering_hud = hovering_now

        if self._caution_active:
            if self._caution_elapsed >= 0.55:
                if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1) or (
                    event.type == pygame.KEYDOWN
                    and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_q, pygame.K_r)
                ):
                    self._finish_caution_and_draw_tarot()
            return True

        world = self.world_renderer.world
        ts = self.mechanic.state.target_selection

        if event.type == pygame.KEYDOWN:
            self.mark_hud_dirty(anim_duration=0.20)
            if event.key == pygame.K_ESCAPE:
                if not self.is_paused and self.mechanic.cancel_target_selection():
                    self._play_action_sfx(True)
                    return True
                self.is_paused = not self.is_paused
                self._play_action_sfx(True)
                return True

            if not self.is_paused:
                if world.mode == "combat" and event.key == pygame.K_SPACE:
                    if self.mechanic.is_puzzle_active():
                        session = self.mechanic.puzzle_controller.active_session
                        active_step = self.mechanic.state.active_step
                        target_ids = (
                            list(session.target_actor_ids)
                            if session is not None and session.target_actor_ids
                            else (list(active_step.target_ids) if active_step is not None else [])
                        )

                        grade = self.mechanic.submit_puzzle_input()
                        if grade == "PERFECT":
                            self._play_action_sfx(True)
                            targets = [
                                a for tid in target_ids
                                if (a := world.get_actor(tid)) is not None
                            ]
                            if len(targets) == 1:
                                self._focus_on_actor(targets[0], zoom_z=8.4)
                            elif len(targets) > 1:
                                avg_x = sum(float(t.x) for t in targets) / len(targets)
                                avg_z = sum(float(t.z) for t in targets) / len(targets)
                                self._focus_on_actor(targets[0], zoom_z=9.2)
                                cam = self.world_renderer.camera
                                cam.target_x = avg_x
                                cam.target_z = avg_z
                        elif grade is not None:
                            self._play_action_sfx(grade != "MISS")
                    return True

                if event.key == pygame.K_BACKSPACE and self.mechanic.cancel_target_selection():
                    self._play_action_sfx(True)
                    return True

                if event.key in (pygame.K_TAB, pygame.K_e):
                    self._play_action_sfx(True)
                    if ts.is_selecting:
                        self.mechanic.cycle_target(1)
                    else:
                        self._cycle_next_actor(prefer_unconfirmed=False)
                    return True

                if world.mode == "combat":
                    if ts.is_selecting and event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                        self._play_action_sfx(True)
                        self.mechanic.cycle_target(-1 if event.key == pygame.K_LEFT else 1)
                        return True
                    if event.key == pygame.K_r:
                        self._play_action_sfx(True)
                        self._advance_turn()
                        return True
                    if event.key in (pygame.K_q, pygame.K_RETURN, pygame.K_KP_ENTER):
                        self._handle_main_tarot_click()
                        return True
                    num_keys = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6)
                    if event.key in num_keys:
                        idx = num_keys.index(event.key)
                        selected = self.hud.select_ability(idx, world, self.phase_label)
                        self._play_action_sfx(selected)
                        return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            self.mark_hud_dirty(anim_duration=0.20)
            if not self.is_paused and self.mechanic.cancel_target_selection():
                self._play_action_sfx(True)
                return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.mark_hud_dirty(anim_duration=0.25)
            pos = event.pos
            if self.is_paused:
                if self.hud.resume_btn_rect.collidepoint(pos):
                    self._play_action_sfx(True)
                    self.is_paused = False
                    return True
                if self.hud.abort_btn_rect.collidepoint(pos):
                    self._play_action_sfx(True)
                    self.is_paused = False
                    self._clear_actor_hit_shakes(world)
                    if self.on_return_main_menu:
                        self.on_return_main_menu()
                    return True
                return True

            if self.hud.pause_btn_rect.collidepoint(pos):
                self._play_action_sfx(True)
                self.is_paused = True
                return True

            if self.hud.tarot_card_rect.collidepoint(pos):
                self._handle_main_tarot_click()
                return True

            if world.mode == "combat":
                if self.hud.end_turn_rect.collidepoint(pos):
                    self._play_action_sfx(True)
                    self._advance_turn()
                    return True

                cur_actor = self._get_selected_actor()
                is_cur_confirmed = self.mechanic.is_actor_confirmed(cur_actor)
                conf_idx = self.mechanic.get_confirmed_ability_idx(cur_actor)
                for idx, rect in self.hud.ability_rects:
                    if is_cur_confirmed and idx != conf_idx:
                        continue
                    if rect.collidepoint(pos):
                        selected = self.hud.select_ability(idx, world, self.phase_label)
                        self._play_action_sfx(selected)
                        return True

            for actor_id, plate_rect in self.hud.unit_plate_rects:
                if plate_rect.collidepoint(pos):
                    clicked_actor = world.get_actor(actor_id)
                    if clicked_actor is None:
                        continue

                    cur_actor = self._get_selected_actor()
                    if (
                        world.mode == "combat"
                        and self.phase_label == "PLAYER PHASE"
                        and ts.is_selecting
                        and clicked_actor.actor_id in ts.valid_target_ids
                    ):
                        if clicked_actor.actor_id not in ts.selected_target_ids:
                            switched = self.mechanic.preview_target_on_stage(world, cur_actor, clicked_actor)
                            self._play_action_sfx(switched)
                            return True

                        ok = self.mechanic.confirm_with_target(world, cur_actor, clicked_actor.actor_id)
                        self._play_action_sfx(ok)
                        if ok:
                            self._on_action_confirmed_schedule_switch()
                        return True

                    if (
                        world.mode == "combat"
                        and self.phase_label == "PLAYER PHASE"
                        and clicked_actor.faction == "enemy"
                        and cur_actor is not None
                        and cur_actor.faction == "player"
                        and not self.mechanic.is_actor_confirmed(cur_actor)
                    ):
                        locked = self.mechanic.preview_target_on_stage(world, cur_actor, clicked_actor)
                        self._play_action_sfx(locked)
                        return True

                    self._play_action_sfx(True)
                    self._select_actor(clicked_actor)
                    return True

            self._pending_switch_timer = 0.0

        return self.is_paused

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], fps: int = 60):
        world = self.world_renderer.world
        selected_actor = self._get_selected_actor()
        gl_active = bool(self.world_renderer.is_moderngl_active or get_gl_renderer() is not None)

        self.hud.tarot_widget.set_interaction_enabled(not self.is_paused)

        if self.world_renderer.is_combat_entering:
            self.hud.draw_stage_unit_plates(surf, bounds, world=world, camera=self.world_renderer.camera)
            self.hud.draw_combat_enter_cutin(
                surf,
                bounds,
                world=world,
                elapsed=self.world_renderer.combat_enter_elapsed,
                duration=self.world_renderer.CUTIN_DURATION,
            )
            if self._last_dsp_preset != "combat":
                self._last_dsp_preset = "combat"
                self.ctx.music_mgr.set_dsp_preset("combat")
            return

        if self._caution_active:
            self.hud.draw_stage_unit_plates(surf, bounds, world=world, camera=self.world_renderer.camera)
            self.hud.draw_encounter_caution_banner(
                surf,
                bounds,
                world=world,
                elapsed=self._caution_elapsed,
                duration=self.CAUTION_DURATION,
            )
            return

        self.hud.draw_stage_unit_plates(surf, bounds, world=world, camera=self.world_renderer.camera)
        self.hud.draw_top_bar(
            surf,
            bounds,
            world=world,
            turn_number=self.turn_number,
            phase_label=self.phase_label,
            gl_active=gl_active,
            fps=fps,
        )
        self.hud.draw_bottom_deck(surf, bounds, world=world, selected_actor=selected_actor)

        if world.mode == "combat" and self._phase_announce_active:
            self.hud.draw_phase_announcement_overlay(
                surf,
                bounds,
                phase_label=self._phase_announce_label,
                turn_number=self.turn_number,
                elapsed=self._phase_announce_elapsed,
                duration=self.PHASE_ANNOUNCE_DURATION,
            )

        self.hud.draw_action_puzzle_overlay(surf, bounds, world=world)

        if self.is_paused:
            self.hud.draw_pause_modal(surf, bounds)
            target_dsp = "muffled"
        else:
            target_dsp = "combat"

        if target_dsp != self._last_dsp_preset:
            self._last_dsp_preset = target_dsp
            self.ctx.music_mgr.set_dsp_preset(target_dsp)