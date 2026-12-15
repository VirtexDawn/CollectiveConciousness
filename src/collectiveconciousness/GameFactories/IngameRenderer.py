from __future__ import annotations

import math
import pygame

from ..MathUtils import SafeDelta
from typing import Any, Callable, Dict, Optional, Tuple

from ..Factories.PageManager import AppContext, BaseRendererGroup
from ..Factories.UIFactory import get_gl_renderer
from ..WorldFactories.WorldConstruct import StageActor, WorldConstruct
from ..WorldFactories.WorldRenderer import WorldRenderer
from .CombatFeel import CombatFeelController
from .GameMechanic import ActionExecutionStep, CombatFeedbackEvent, CombatResolver, TurnEconomy
from .IngameHUD import IngameHUD


class IngameRenderer(BaseRendererGroup):
    """Renderer Khusus UI In-Game di atas Panggung 2.5D dengan delegasi aturan ke TurnEconomy."""

    group_id = "ingame_ui"
    CAUTION_DURATION: float = 2.45
    PHASE_ANNOUNCE_DURATION: float = 1.55
    CONFIRM_SWITCH_DELAY: float = 0.62
    RESULT_SCREEN_DURATION: float = 6.0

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
        self.feel = CombatFeelController()
        self.hud = IngameHUD(mechanic=self.mechanic)

        self.mechanic.on_target_changed = self._on_target_changed
        self.mechanic.on_phase_changed = self._on_phase_changed
        self.mechanic.on_execution_step_started = self._on_execution_step_started
        self.mechanic.on_execution_finished = self._on_execution_finished
        self.mechanic.on_feedback_emitted = self._on_feedback_emitted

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
        self._hud_dirty: bool = True
        self._last_hud_snapshot: Optional[Tuple[Any, ...]] = None
        self._last_hud_hover_signature: Tuple[Any, ...] = ()
        self._result_screen_active: bool = False
        self._result_screen_elapsed: float = 0.0
        self._result_screen_title: str = "VICTORY"
        self._result_screen_detail: str = "ALL HOSTILES ELIMINATED"
        self._result_screen_color: Tuple[int, int, int] = (255, 232, 173)

    @property
    def chrome_hud(self) -> Optional[Any]:
        """Mencari instance CombatChromeHUD di dalam self.hud secara dinamis."""
        if hasattr(self.hud, "handle_pause_event"):
            return self.hud
        for val in vars(self.hud).values():
            if hasattr(val, "handle_pause_event"):
                return val
        return None

    @property
    def turn_number(self) -> int:
        return self.mechanic.state.turn_number

    @property
    def phase_label(self) -> str:
        return self.mechanic.state.phase_label

    # ==========================================================================
    # HUD DIRTY SNAPSHOT TRACKING
    # ==========================================================================
    def mark_hud_dirty(self, anim_duration: float = 0.0):
        self._hud_dirty = True
        self.hud.mark_dirty(anim_duration=anim_duration)

    def is_gl_puzzle_active(self) -> bool:
        return self.mechanic.is_puzzle_active() and bool(
            self.world_renderer.is_moderngl_active or get_gl_renderer() is not None
        )

    def _build_hud_snapshot(self) -> Tuple[Any, ...]:
        world = self.world_renderer.world
        ts = self.mechanic.state.target_selection
        actor_states = tuple(
            (
                a.actor_id, getattr(a, "hp", 0), getattr(a, "max_hp", 0),
                getattr(a, "shield", 0), getattr(a, "guard", 0),
                getattr(a, "ap", 0), getattr(a, "energy", 0),
                round(float(a.x), 3), round(float(a.y), 3), self.mechanic.is_actor_confirmed(a),
            )
            for a in world.actors
        )
        return (
            world.mode, world.selected_actor_id,
            self.turn_number, self.phase_label, self.is_paused,
            self.hud.selected_ability_idx, ts.is_selecting, ts.source_actor_id,
            tuple(ts.selected_target_ids), self.mechanic.state.active_step is not None,
            tuple(self.mechanic.state.combat_log),
            (
                self.mechanic.is_dodge_sequence_active(),
                self.mechanic.is_dodge_prompt_active(),
                self.mechanic.dodge_prompt.current_hit,
                round(self.mechanic.dodge_prompt.progress, 3),
                self.mechanic.dodge_prompt.last_grade,
            ),
            actor_states,
        )

    def consume_dirty(self) -> bool:
        hud_sub_dirty = self.hud.consume_dirty()
        gl_hud_active = bool(
            self.world_renderer.is_moderngl_active or get_gl_renderer() is not None
        )
        puzzle_active = self.mechanic.is_puzzle_active()
        if (
            self.world_renderer.is_combat_entering
            or self._caution_active
            or self._phase_announce_active
            or self.mechanic.is_dodge_sequence_active()
            or (puzzle_active and not gl_hud_active)
            or (self.feel.has_active_shakes and not (puzzle_active and gl_hud_active))
            or (bool(self.mechanic.state.feedback_events) and not gl_hud_active)
        ):
            self._hud_dirty = False
            self._last_hud_snapshot = None
            return True

        if puzzle_active and gl_hud_active:
            self._hud_dirty = False
            self._last_hud_snapshot = None
            return False

        snap = self._build_hud_snapshot()
        state_changed = snap != self._last_hud_snapshot
        if state_changed:
            self._last_hud_snapshot = snap
        is_dirty = self._hud_dirty or hud_sub_dirty or state_changed
        self._hud_dirty = False
        return is_dirty

    # ==========================================================================
    # MECHANIC EVENT HOOKS
    # ==========================================================================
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

        intensity = self.feel.compute_hit_intensity(ev, target)
        duration = self.feel.trigger_shake(target, intensity=intensity, knock_dir=knock_dir)
        self.mark_hud_dirty(anim_duration=duration)
        self.hud.trigger_unit_panel_shake(target.actor_id, intensity=intensity)

        if intensity >= 1.15:
            self.world_renderer.camera.add_shake(min(0.68, (intensity - 0.85) * 0.28))

    def _trigger_phase_announcement(self, phase_label: str):
        self._phase_announce_label = phase_label or self.phase_label
        self._phase_announce_elapsed = 0.0
        self._phase_announce_active = True
        self.mark_hud_dirty(anim_duration=self.PHASE_ANNOUNCE_DURATION)

    def _on_phase_changed(self, new_phase: str):
        if new_phase == "ENEMY PHASE":
            self.hud.set_tarot_cards_retracted(True)
        self._trigger_phase_announcement(new_phase)

    def _on_execution_step_started(self, step: ActionExecutionStep):
        world = self.world_renderer.world
        cam = self.world_renderer.camera
        cat_low = step.card.category.strip().lower()
        targets = CombatResolver.resolve_step_targets(world, step)

        self.hud.set_tarot_cards_retracted(True)
        self.mark_hud_dirty(anim_duration=0.40)

        if "ranged" in cat_low:
            self.feel.zoom_out_stage(cam)
        else:
            self.feel.focus_on_targets(cam, targets, self._get_selected_actor(), zoom_z=9.2)

    def _on_execution_finished(self):
        self.hud.set_tarot_cards_retracted(False)
        self.mark_hud_dirty(anim_duration=0.40)

    def _on_target_changed(self, target_actor_id: Optional[str]):
        self.mark_hud_dirty(anim_duration=0.25)
        cam = self.world_renderer.camera
        if target_actor_id:
            target_actor = self.world_renderer.world.get_actor(target_actor_id)
            if target_actor is not None:
                self.feel.focus_on_actor(cam, target_actor)
                return
        self.feel.focus_on_actor(cam, self._get_selected_actor())

    # ==========================================================================
    # PAUSE ACTIONS & LIFECYCLE
    # ==========================================================================
    def _bind_pause_context_hooks(self):
        """Menghubungkan fullscreen & audio dari AppContext ke CombatChromeHUD."""
        chrome = self.chrome_hud
        if chrome is None:
            return
        if callable(getattr(self.ctx, "is_fullscreen", None)):
            chrome._is_display_fullscreen = self.ctx.is_fullscreen
        if callable(getattr(self.ctx, "set_fullscreen", None)):
            chrome._toggle_display_fullscreen = self.ctx.set_fullscreen

    def _resume_game(self):
        chrome = self.chrome_hud
        if chrome is not None:
            chrome.close_pause_settings()
        self.is_paused = False
        self.mark_hud_dirty(anim_duration=0.20)

    def _return_to_menu(self):
        chrome = self.chrome_hud
        if chrome is not None:
            chrome.close_pause_settings()
        self.is_paused = False
        self.feel.clear(self.world_renderer.world)
        if self.on_return_main_menu:
            self.on_return_main_menu()

    def _show_result_screen(
        self,
        title: str,
        detail: str,
        color: Tuple[int, int, int],
    ):
        if self._result_screen_active:
            return
        self._result_screen_active = True
        self._result_screen_elapsed = 0.0
        self._result_screen_title = title
        self._result_screen_detail = detail
        self._result_screen_color = color
        self.is_paused = False
        self.mechanic.cancel_target_selection()
        self.mark_hud_dirty()

    def show_victory_screen(self):
        self._show_result_screen(
            "VICTORY",
            "ALL HOSTILES ELIMINATED",
            (255, 232, 173),
        )

    def show_defeat_screen(self):
        self._show_result_screen(
            "DEFEAT",
            "YOUR SQUAD HAS BEEN ELIMINATED",
            (255, 142, 148),
        )

    def _check_combat_defeat(self, world: WorldConstruct) -> bool:
        if world.mode != "combat" or self.world_renderer.is_combat_entering:
            return False
        players = [actor for actor in world.actors if actor.faction == "player"]
        if not players or any(getattr(actor, "hp", 0) > 0 for actor in players):
            return False
        self.show_defeat_screen()
        return True

    def _check_combat_victory(self, world: WorldConstruct):
        if world.mode != "combat" or self.world_renderer.is_combat_entering:
            return
        enemies = [actor for actor in world.actors if actor.faction == "enemy"]
        if not enemies or any(getattr(actor, "hp", 0) > 0 for actor in enemies):
            return
        continued = self.world_renderer.complete_active_combat(victory=True)
        if not continued:
            self.show_victory_screen()

    def on_enter(self, payload: Optional[Dict[str, Any]] = None):
        super().on_enter(payload)
        self.feel.clear(self.world_renderer.world)
        self.is_paused = False
        self._result_screen_active = False
        self._result_screen_elapsed = 0.0
        self._bind_pause_context_hooks()
        chrome = self.chrome_hud
        if chrome is not None:
            chrome.close_pause_settings()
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
            self.feel.zoom_out_stage(self.world_renderer.camera, instant=True)
            if self._was_combat_entering:
                self.world_renderer.camera.add_shake(0.85)

    def on_exit(self):
        self.feel.clear(self.world_renderer.world)
        self.is_paused = False
        self.hud.tarot_widget.set_interaction_enabled(True)
        chrome = self.chrome_hud
        if chrome is not None:
            chrome.close_pause_settings()
        super().on_exit()

    def on_resize(self, bounds: Tuple[int, int]):
        self.hud.tarot_widget.on_resize(bounds)
        self._last_hud_snapshot = None
        self.mark_hud_dirty()

    def _get_selected_actor(self) -> Optional[StageActor]:
        world = self.world_renderer.world
        return world.get_actor(world.selected_actor_id)

    def _finish_caution_and_draw_tarot(self):
        self._caution_active = False
        self._caution_elapsed = 0.0
        self.feel.zoom_out_stage(self.world_renderer.camera)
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
        self.feel.focus_on_actor(self.world_renderer.camera, actor)

    def _cycle_next_actor(self, prefer_unconfirmed: bool = False):
        self._pending_switch_timer = 0.0
        self.mechanic.cancel_target_selection()
        world = self.world_renderer.world
        allies = [a for a in world.actors if a.faction == "player" and getattr(a, "hp", 1) > 0]
        if not allies:
            allies = [a for a in world.actors if a.faction == "player"]
        pool = allies or world.actors
        if not pool:
            return

        ids = [a.actor_id for a in pool]
        cur_id = world.selected_actor_id
        start_idx = (ids.index(cur_id) + 1) % len(pool) if cur_id in ids else 0
        ordered = [pool[(start_idx + offset) % len(pool)] for offset in range(len(pool))]

        next_actor = ordered[0]
        if prefer_unconfirmed:
            unconfirmed = [
                a for a in ordered
                if not self.mechanic.is_actor_confirmed(a)
                and not self.mechanic.is_actor_stunned(a)
            ]
            if unconfirmed:
                next_actor = unconfirmed[0]
        self._select_actor(next_actor)

    def _on_action_confirmed_schedule_switch(self):
        if self.mechanic.has_unconfirmed_player(self.world_renderer.world):
            self._pending_switch_timer = self.CONFIRM_SWITCH_DELAY
        else:
            self.feel.focus_on_actor(self.world_renderer.camera, self._get_selected_actor())

    def _handle_main_tarot_click(self):
        outcome = self.hud.confirm_current_actor(self.world_renderer.world, self.phase_label)
        if outcome == "target_started":
            self._play_action_sfx(True)
        elif outcome == "confirmed":
            self._play_action_sfx(True)
            self._on_action_confirmed_schedule_switch()
        elif outcome == "denied":
            self._play_action_sfx(False)
        else:
            self._play_action_sfx(True)
            self._cycle_next_actor(prefer_unconfirmed=True)

    def _advance_turn(self):
        self._pending_switch_timer = 0.0
        self.mechanic.advance_phase(self.world_renderer.world)
        self.mark_hud_dirty(anim_duration=0.45)

    def _play_action_sfx(self, success: bool):
        if not self.ctx.sfx_mgr:
            return
        for name in (("UIClick",) if success else ("UIError", "Deny", "UIClick")):
            try:
                self.ctx.sfx_mgr.play(name)
                break
            except Exception:
                continue

    # ==========================================================================
    # UPDATE, INPUT & DRAW
    # ==========================================================================
    def update(self, dt: float, bounds: Tuple[int, int]):
        safe_dt = SafeDelta(dt)
        if self._result_screen_active:
            raw_dt = float(dt)
            if math.isfinite(raw_dt):
                self._result_screen_elapsed += max(0.0, raw_dt)
            if self._result_screen_elapsed >= self.RESULT_SCREEN_DURATION:
                self._result_screen_active = False
                self._return_to_menu()
            return

        world = self.world_renderer.world
        cam = self.world_renderer.camera

        self.feel.restore_positions(world)
        is_entering = self.world_renderer.is_combat_entering

        if is_entering:
            self.feel.zoom_out_stage(cam)
            dur = max(0.01, float(getattr(self.world_renderer, "CUTIN_DURATION", 1.15)))
            u = float(getattr(self.world_renderer, "combat_enter_elapsed", 0.0)) / dur
            if u >= 0.56 and not self._cutin_detonated:
                self._cutin_detonated = True
                cam.add_shake(0.95)

        if self._was_combat_entering and not is_entering:
            self._caution_active = True
            self._caution_elapsed = 0.0
            self.mark_hud_dirty(anim_duration=self.CAUTION_DURATION)
            self.feel.zoom_out_stage(cam)
            cam.add_shake(0.75)
            if self.ctx.sfx_mgr:
                for sfx_name in ("Caution", "Warning", "Alert", "UIClick"):
                    try:
                        self.ctx.sfx_mgr.play(sfx_name)
                        break
                    except Exception:
                        continue

        self._was_combat_entering = is_entering

        if self._caution_active:
            self.feel.zoom_out_stage(cam)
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
            self.mechanic.ensure_combat_synced(world)
            self.mechanic.update(safe_dt, world)
            if self.feel.apply_shakes(safe_dt, world):
                self._hud_dirty = True
            if not self._check_combat_defeat(world):
                self._check_combat_victory(world)

        self.hud.update(safe_dt)

    def _handle_keydown(self, event: pygame.event.Event) -> bool:
        world = self.world_renderer.world
        ts = self.mechanic.state.target_selection
        if not self.mechanic.is_puzzle_active():
            self.mark_hud_dirty(anim_duration=0.20)

        if event.key == pygame.K_ESCAPE:
            if not self.is_paused and self.mechanic.cancel_target_selection():
                self._play_action_sfx(True)
                return True
            if self.is_paused:
                self._resume_game()
            else:
                self.is_paused = True
            self._play_action_sfx(True)
            return True

        if self.is_paused:
            return False

        if world.mode == "combat" and event.key == pygame.K_SPACE:
            if self.mechanic.is_dodge_prompt_active():
                grade = self.mechanic.submit_dodge_input()
                self.mark_hud_dirty(anim_duration=0.25)
                self._play_action_sfx(grade in ("PERFECT", "GOOD", "GRAZE"))
                return True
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
                    targets = [a for tid in target_ids if (a := world.get_actor(tid)) is not None]
                    if len(targets) == 1:
                        self.feel.focus_on_actor(self.world_renderer.camera, targets[0], zoom_z=8.4)
                    elif len(targets) > 1:
                        cam = self.world_renderer.camera
                        self.feel.focus_on_actor(cam, targets[0], zoom_z=9.2)
                        cam.target_x = sum(float(t.x) for t in targets) / len(targets)
                        cam.target_z = sum(float(t.z) for t in targets) / len(targets)
                elif grade is not None:
                    self._play_action_sfx(grade != "MISS")
                return True
            if self.phase_label == "PLAYER PHASE":
                self._handle_main_tarot_click()
                return True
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
                self._play_action_sfx(self.hud.select_ability(num_keys.index(event.key), world, self.phase_label))
                return True

        return False

    def _handle_left_click(self, pos: Tuple[int, int]) -> bool:
        world = self.world_renderer.world
        ts = self.mechanic.state.target_selection
        if not self.mechanic.is_puzzle_active():
            self.mark_hud_dirty(anim_duration=0.25)

        if self.is_paused:
            chrome = self.chrome_hud
            if self.hud.resume_btn_rect.collidepoint(pos):
                self._play_action_sfx(True)
                self._resume_game()
            elif chrome is not None and chrome.settings_btn_rect.collidepoint(pos):
                self._play_action_sfx(True)
                sf = chrome._get_settings_factory()
                sf.refresh_from_db()
                chrome._settings_open = True
            elif self.hud.abort_btn_rect.collidepoint(pos):
                self._play_action_sfx(True)
                self._return_to_menu()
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
                    self._play_action_sfx(self.hud.select_ability(idx, world, self.phase_label))
                    return True

        for actor_id, plate_rect in self.hud.unit_plate_rects:
            if not plate_rect.collidepoint(pos):
                continue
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
                    self._play_action_sfx(self.mechanic.preview_target_on_stage(world, cur_actor, clicked_actor))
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
                self._play_action_sfx(self.mechanic.preview_target_on_stage(world, cur_actor, clicked_actor))
                return True

            self._play_action_sfx(True)
            self._select_actor(clicked_actor)
            return True

        self._pending_switch_timer = 0.0
        return self.is_paused

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if self._result_screen_active:
            return True

        if self.world_renderer.is_combat_entering:
            return True

        if self.is_paused:
            self.mark_hud_dirty(anim_duration=0.20)
            chrome = self.chrome_hud
            if chrome is not None and chrome.handle_pause_event(
                event,
                bounds,
                on_resume=self._resume_game,
                on_abort=self._return_to_menu,
            ):
                return True

        if event.type == pygame.MOUSEMOTION:
            if not self.mechanic.is_puzzle_active():
                hover_signature = self.hud.get_hover_signature(event.pos, is_paused=self.is_paused)
                if hover_signature != self._last_hud_hover_signature:
                    self._last_hud_hover_signature = hover_signature
                    self.mark_hud_dirty()

        if self._caution_active:
            if self._caution_elapsed >= 0.55 and (
                (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
                or (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_q, pygame.K_r))
            ):
                self._finish_caution_and_draw_tarot()
            return True

        if event.type == pygame.KEYDOWN and self._handle_keydown(event):
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            if not self.mechanic.is_puzzle_active():
                self.mark_hud_dirty(anim_duration=0.20)
            if not self.is_paused and self.mechanic.cancel_target_selection():
                self._play_action_sfx(True)
                return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self._handle_left_click(event.pos)

        return self.is_paused

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], fps: int = 60):
        if self._result_screen_active:
            self._draw_result_screen(surf, bounds)
            return

        world = self.world_renderer.world
        selected_actor = self._get_selected_actor()
        gl_active = bool(self.world_renderer.is_moderngl_active or get_gl_renderer() is not None)

        self.hud.tarot_widget.set_interaction_enabled(not self.is_paused)

        if self.world_renderer.is_combat_entering:
            self.hud.draw_stage_unit_plates(surf, bounds, world=world, camera=self.world_renderer.camera)
            self.hud.draw_combat_enter_cutin(
                surf, bounds, world=world,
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
                surf, bounds, world=world, elapsed=self._caution_elapsed, duration=self.CAUTION_DURATION,
            )
            return

        self.hud.draw_stage_unit_plates(surf, bounds, world=world, camera=self.world_renderer.camera)
        self.hud.draw_top_bar(
            surf, bounds, world=world, turn_number=self.turn_number,
            phase_label=self.phase_label, gl_active=gl_active, fps=fps,
        )
        self.hud.draw_combat_log(surf, bounds)
        self.hud.draw_bottom_deck(surf, bounds, world=world, selected_actor=selected_actor)

        if world.mode == "combat" and self._phase_announce_active:
            self.hud.draw_phase_announcement_overlay(
                surf, bounds, phase_label=self._phase_announce_label, turn_number=self.turn_number,
                elapsed=self._phase_announce_elapsed, duration=self.PHASE_ANNOUNCE_DURATION,
            )

        self.hud.draw_action_puzzle_overlay(surf, bounds, world=world)
        self.hud.draw_dodge_prompt(surf, bounds)

        if self.is_paused:
            self.hud.draw_pause_modal(surf, bounds)
            target_dsp = "muffled"
        else:
            target_dsp = "combat"

        if target_dsp != self._last_dsp_preset:
            self._last_dsp_preset = target_dsp
            self.ctx.music_mgr.set_dsp_preset(target_dsp)

    def _draw_result_screen(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        width, height = bounds
        overlay = pygame.Surface(bounds, pygame.SRCALPHA)
        overlay.fill((5, 9, 18, 220))
        surf.blit(overlay, (0, 0))

        panel = pygame.Rect(0, 0, max(1, min(720, width - 48)), min(300, max(1, height - 48)))
        panel.center = (width // 2, height // 2)
        pygame.draw.rect(surf, (14, 23, 36), panel, border_radius=14)
        pygame.draw.rect(surf, (218, 183, 104), panel, width=2, border_radius=14)

        title_font = pygame.font.Font(None, 76)
        detail_font = pygame.font.Font(None, 32)
        timer_font = pygame.font.Font(None, 27)
        title = title_font.render(self._result_screen_title, True, self._result_screen_color)
        detail = detail_font.render(self._result_screen_detail, True, (221, 231, 240))
        remaining = max(0, math.ceil(self.RESULT_SCREEN_DURATION - self._result_screen_elapsed))
        timer = timer_font.render(f"RETURNING TO MAIN MENU IN {remaining}", True, (158, 177, 197))
        surf.blit(title, title.get_rect(center=(panel.centerx, panel.y + 82)))
        surf.blit(detail, detail.get_rect(center=(panel.centerx, panel.y + 154)))
        surf.blit(timer, timer.get_rect(center=(panel.centerx, panel.y + 220)))

        bar = pygame.Rect(panel.x + 52, panel.bottom - 42, panel.width - 104, 8)
        pygame.draw.rect(surf, (42, 55, 70), bar, border_radius=4)
        progress = min(1.0, self._result_screen_elapsed / self.RESULT_SCREEN_DURATION)
        fill = bar.copy()
        fill.width = int(bar.width * progress)
        if fill.width > 0:
            pygame.draw.rect(surf, self._result_screen_color, fill, border_radius=4)