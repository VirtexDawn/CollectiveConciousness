from __future__ import annotations

import math
from typing import Callable, List, Optional
from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct
from ..ActionPuzzle import ActionPuzzleController
from .CombatState import (
    ActionExecutionStep,
    CombatFeedbackEvent,
    CombatState,
    ConfirmedAction,
    LoadoutCardData,
)
from .LoadoutService import LoadoutService
from .TargetSelector import TargetSelector
from .ActionTimeline import ActionTimeline
from .CombatFormation import CombatFormationManager
from .DodgePromptController import DodgePromptController
from .EnemyCombatAI import EnemyCombatAI


class TurnEconomy:
    """Koordinator utama gameplay: Ekonomi Energi, Target Selection, Confirm Lock, dan Execution Phase + Action Puzzle."""

    def __init__(
        self,
        state: Optional[CombatState] = None,
        loadout_service: Optional[LoadoutService] = None,
        puzzle_controller: Optional[ActionPuzzleController] = None,
        enemy_ai: Optional[EnemyCombatAI] = None,
    ):
        self.state: CombatState = state or CombatState()
        self.puzzle_controller: ActionPuzzleController = puzzle_controller or ActionPuzzleController()
        self.dodge_prompt: DodgePromptController = DodgePromptController()
        self.enemy_ai: EnemyCombatAI = enemy_ai or EnemyCombatAI()
        self.on_loadout_invalidated: Optional[Callable[[], None]] = None
        self.on_action_confirmed: Optional[Callable[[StageActor, ConfirmedAction], None]] = None
        self.on_turn_started: Optional[Callable[[int], None]] = None
        self.on_phase_changed: Optional[Callable[[str], None]] = None
        self.on_feedback_emitted: Optional[Callable[[CombatFeedbackEvent], None]] = None
        self.on_insufficient_energy: Optional[Callable[[], None]] = None
        self.on_target_changed: Optional[Callable[[Optional[str]], None]] = None
        self.on_execution_step_started: Optional[Callable[[ActionExecutionStep], None]] = None
        self.on_execution_finished: Optional[Callable[[], None]] = None
        self.formation = CombatFormationManager()

        self.loadout_service: LoadoutService = loadout_service or LoadoutService(
            on_cache_invalidated=self._handle_loadout_invalidated
        )
        self.timeline: ActionTimeline = ActionTimeline(
            puzzle_controller=self.puzzle_controller,
            on_feedback=self._handle_feedback,
            on_step_started=self._handle_step_started,
            on_timeline_finished=self._handle_timeline_finished,
            dodge_prompt=self.dodge_prompt,
        )

    def _handle_loadout_invalidated(self):
        if self.on_loadout_invalidated:
            self.on_loadout_invalidated()

    def _handle_feedback(self, ev: CombatFeedbackEvent):
        if self.on_feedback_emitted:
            self.on_feedback_emitted(ev)

    def _handle_step_started(self, step: ActionExecutionStep):
        if self.on_execution_step_started:
            self.on_execution_step_started(step)

    def _handle_timeline_finished(self):
        if self.on_execution_finished:
            self.on_execution_finished()

    def _notify_target_changed(self):
        if not self.on_target_changed:
            return
        ts = self.state.target_selection
        target_id = ts.selected_target_ids[0] if (ts.is_selecting and ts.selected_target_ids) else None
        self.on_target_changed(target_id)

    # --- Action Puzzle Helpers ---
    def is_puzzle_active(self) -> bool:
        return self.puzzle_controller.is_active

    def submit_puzzle_input(self) -> Optional[str]:
        return self.puzzle_controller.submit_input()

    def is_dodge_prompt_active(self) -> bool:
        return self.dodge_prompt.active

    def is_dodge_sequence_active(self) -> bool:
        return self.dodge_prompt.sequence_active

    def submit_dodge_input(self) -> Optional[str]:
        return self.dodge_prompt.submit()

    # --- Query Helper ---
    def get_unit_energy_generation(self, actor: Optional[StageActor]) -> int:
        return self.loadout_service.get_unit_energy_generation(actor)

    def compute_squad_energy_generation(self, world: Optional[WorldConstruct]) -> int:
        gen = self.loadout_service.compute_squad_energy_generation(world)
        self.state.squad_energy_gen = gen
        return gen

    def get_character_loadout(self, actor: Optional[StageActor]) -> List[LoadoutCardData]:
        return self.loadout_service.get_character_loadout(actor)

    def is_actor_confirmed(self, actor: Optional[StageActor]) -> bool:
        if actor is None:
            return False
        return actor.actor_id in self.state.confirmed_actions

    def get_confirmed_ability_idx(self, actor: Optional[StageActor]) -> Optional[int]:
        if actor is None:
            return None
        conf = self.state.confirmed_actions.get(actor.actor_id)
        return conf.ability_idx if conf is not None else None

    def get_actor_selected_ability_idx(self, actor: Optional[StageActor]) -> int:
        if actor is None:
            return 0
        conf = self.state.confirmed_actions.get(actor.actor_id)
        if conf is not None:
            return conf.ability_idx
        return self.state.selected_ability_by_actor.get(actor.actor_id, 0)

    def can_use_ability(self, cost: int) -> bool:
        safe_cost = max(0, int(cost))
        if safe_cost == 0:
            return True
        return (
            self.state.squad_energy >= safe_cost
            and self.state.stars_remaining_this_turn >= safe_cost
        )

    def has_unconfirmed_player(self, world: Optional[WorldConstruct]) -> bool:
        if world is None:
            return False
        allies = [
            a for a in world.actors
            if a.faction == "player"
            and getattr(a, "hp", 1) > 0
            and a.actor_id not in self.state.stunned_actor_ids
        ]
        return any(not self.is_actor_confirmed(a) for a in allies)

    def is_actor_stunned(self, actor: Optional[StageActor]) -> bool:
        return actor is not None and actor.actor_id in self.state.stunned_actor_ids

    def _emit_turn_feedback(self, event: CombatFeedbackEvent, world: WorldConstruct):
        self.state.feedback_events.append(event)
        self.state.log_feedback(event, world)
        if self.on_feedback_emitted:
            self.on_feedback_emitted(event)

    def _process_faction_turn_start(self, world: WorldConstruct, faction: str):
        self.state.stunned_actor_ids.clear()
        for actor in world.actors:
            if actor.faction != faction:
                continue
            if getattr(actor, "hp", 0) <= 0:
                self.state.status_effects.pop(actor.actor_id, None)
                continue

            remaining_effects = []
            for effect in self.state.status_effects.get(actor.actor_id, []):
                if getattr(actor, "hp", 0) <= 0:
                    break
                if effect.effect_type == "stun":
                    self.state.stunned_actor_ids.add(actor.actor_id)
                    source_id = effect.source_actor_id or actor.actor_id
                    self._emit_turn_feedback(
                        CombatFeedbackEvent(
                            event_type="status",
                            source_actor_id=source_id,
                            target_actor_id=actor.actor_id,
                            amount=0,
                            label="STUNNED",
                        ),
                        world,
                    )
                elif effect.effect_type == "dot":
                    before_hp = int(actor.hp)
                    actor.hp = max(0, before_hp - effect.amount)
                    self._emit_turn_feedback(
                        CombatFeedbackEvent(
                            event_type="damage",
                            source_actor_id=effect.source_actor_id or actor.actor_id,
                            target_actor_id=actor.actor_id,
                            amount=before_hp - int(actor.hp),
                            label=f"DOT -{before_hp - int(actor.hp)}",
                        ),
                        world,
                    )
                elif effect.effect_type == "hot":
                    before_hp = int(actor.hp)
                    actor.hp = min(int(actor.max_hp), before_hp + effect.amount)
                    self._emit_turn_feedback(
                        CombatFeedbackEvent(
                            event_type="heal",
                            source_actor_id=effect.source_actor_id or actor.actor_id,
                            target_actor_id=actor.actor_id,
                            amount=int(actor.hp) - before_hp,
                            label=f"HOT +{int(actor.hp) - before_hp}",
                        ),
                        world,
                    )

                effect.remaining_turns -= 1
                if effect.remaining_turns > 0:
                    remaining_effects.append(effect)
            if getattr(actor, "hp", 0) <= 0:
                self.state.status_effects.pop(actor.actor_id, None)
                self.state.stunned_actor_ids.discard(actor.actor_id)
                continue
            if remaining_effects:
                self.state.status_effects[actor.actor_id] = remaining_effects
            else:
                self.state.status_effects.pop(actor.actor_id, None)

            loadout = self.get_character_loadout(actor)
            regen_percent = sum(value for trait_id, value in actor.traits if trait_id == 1000)
            for card in loadout:
                regen_percent += sum(
                    trait[1]
                    for trait in card.traits
                    if isinstance(trait, tuple) and trait[0] == 1000
                )
            if regen_percent > 0:
                regen = max(1, math.ceil(actor.max_hp * regen_percent / 100))
                before_hp = int(actor.hp)
                actor.hp = min(int(actor.max_hp), before_hp + regen)
                healed = int(actor.hp) - before_hp
                if healed:
                    self._emit_turn_feedback(
                        CombatFeedbackEvent(
                            event_type="heal",
                            source_actor_id=actor.actor_id,
                            target_actor_id=actor.actor_id,
                            amount=healed,
                            label=f"REGEN +{healed}",
                        ),
                        world,
                    )

    def apply_status_effect(
        self,
        actor_id: str,
        effect_type: str,
        amount: int,
        duration_turns: int,
        source_actor_id: str = "",
    ):
        self.state.apply_status_effect(
            actor_id, effect_type, amount, duration_turns, source_actor_id
        )
        self.state.add_log(
            f"{effect_type.upper()} applied to {actor_id} ({duration_turns} turns)"
        )

    # --- Inisialisasi & Siklus Turn ---
    def init_combat(self, world: Optional[WorldConstruct]):
        self.puzzle_controller.clear()
        self.dodge_prompt.clear()
        self.enemy_ai.reset()
        gen = self.loadout_service.compute_squad_energy_generation(world)
        self.state.reset_for_combat(world, initial_energy_gen=gen)
        if world is not None and world.mode == "combat":
            self.formation.capture_formation(world)
            self.state.add_log("Combat started")
            self._process_faction_turn_start(world, "player")

    def ensure_combat_synced(self, world: Optional[WorldConstruct]):
        if world is None:
            return
        if world.mode == "combat":
            if self.state.combat_world_id != id(world) or (
                self.state.squad_energy_gen == 0 and any(a.faction == "player" for a in world.actors)
            ):
                self.init_combat(world)
        elif self.state.squad_energy_gen == 0 and any(a.faction == "player" for a in world.actors):
            self.compute_squad_energy_generation(world)
            self.state.squad_energy = self.state.squad_energy_gen

    def start_player_turn(self, world: Optional[WorldConstruct]):
        self.puzzle_controller.clear()
        gen = self.compute_squad_energy_generation(world)
        self.state.phase_label = "PLAYER PHASE"
        self.state.active_step = None
        self.state.execution_queue.clear()
        self.state.squad_energy += gen
        self.state.stars_remaining_this_turn = self.state.turn_star_limit
        self.state.confirmed_actions.clear()
        self.state.target_selection.reset()
        self.state.add_log(f"Turn {self.state.turn_number}: player phase")
        if world is not None:
            self._process_faction_turn_start(world, "player")
            alive_allies = [
                a for a in world.actors
                if a.faction == "player" and getattr(a, "hp", 0) > 0
            ]
            if alive_allies and world.get_actor(world.selected_actor_id) not in alive_allies:
                world.selected_actor_id = alive_allies[0].actor_id
        self.state.sync_to_world_metadata(world)

        if self.on_turn_started:
            self.on_turn_started(self.state.turn_number)
        if self.on_phase_changed:
            self.on_phase_changed(self.state.phase_label)

    # --- Pemilihan Kartu & Target Selection ---
    def select_ability(
        self,
        world: Optional[WorldConstruct],
        actor: Optional[StageActor],
        ability_idx: int,
    ) -> bool:
        if self.state.phase_label != "PLAYER PHASE":
            return False
        if actor is None or actor.faction != "player" or getattr(actor, "hp", 1) <= 0:
            return False
        if self.is_actor_stunned(actor):
            return False

        if self.is_actor_confirmed(actor):
            if self.on_insufficient_energy:
                self.on_insufficient_energy()
            return False

        loadout = self.get_character_loadout(actor)
        if not (0 <= ability_idx < len(loadout)):
            return False

        card = loadout[ability_idx]
        if not self.can_use_ability(card.cost):
            if self.on_insufficient_energy:
                self.on_insufficient_energy()
            return False

        self.state.selected_ability_by_actor[actor.actor_id] = ability_idx

        ts = self.state.target_selection
        if ts.is_selecting and ts.source_actor_id == actor.actor_id and world is not None:
            scope = TargetSelector.resolve_scope(card)
            if TargetSelector.requires_manual_pick(scope):
                TargetSelector.begin_selection(ts, world, actor, ability_idx, card)
            else:
                ts.reset()
            self._notify_target_changed()

        return True

    def cancel_target_selection(self) -> bool:
        if self.state.target_selection.is_selecting:
            self.state.target_selection.reset()
            self._notify_target_changed()
            return True
        return False

    def cycle_target(self, step: int = 1) -> Optional[str]:
        next_id = TargetSelector.cycle_target(self.state.target_selection, step=step)
        if next_id is not None:
            self._notify_target_changed()
        return next_id

    def preview_target_on_stage(
        self,
        world: WorldConstruct,
        source_actor: Optional[StageActor],
        target_actor: StageActor,
    ) -> bool:
        if self.state.phase_label != "PLAYER PHASE":
            return False
        if (
            source_actor is None
            or source_actor.faction != "player"
            or getattr(source_actor, "hp", 1) <= 0
            or self.is_actor_stunned(source_actor)
            or self.is_actor_confirmed(source_actor)
        ):
            return False

        loadout = self.get_character_loadout(source_actor)
        if not loadout:
            return False
        ability_idx = self.get_actor_selected_ability_idx(source_actor)
        if not (0 <= ability_idx < len(loadout)):
            ability_idx = 0
        card = loadout[ability_idx]

        ts = self.state.target_selection
        if not (ts.is_selecting and ts.source_actor_id == source_actor.actor_id and ts.ability_idx == ability_idx):
            if not TargetSelector.begin_selection(ts, world, source_actor, ability_idx, card):
                return False

        ok = TargetSelector.select_target(ts, target_actor.actor_id)
        if ok:
            self._notify_target_changed()
        return ok

    def handle_primary_tarot_action(
        self,
        world: WorldConstruct,
        actor: Optional[StageActor],
    ) -> str:
        if world.mode != "combat" or self.state.phase_label != "PLAYER PHASE":
            return "switch"
        if actor is None or actor.faction != "player" or getattr(actor, "hp", 1) <= 0:
            return "switch"
        if self.is_actor_stunned(actor):
            return "switch"
        if self.is_actor_confirmed(actor):
            return "switch"

        loadout = self.get_character_loadout(actor)
        if not loadout:
            return "switch"

        ability_idx = self.get_actor_selected_ability_idx(actor)
        if not (0 <= ability_idx < len(loadout)):
            ability_idx = 0
        card = loadout[ability_idx]

        if not self.can_use_ability(card.cost):
            if self.on_insufficient_energy:
                self.on_insufficient_energy()
            return "denied"

        scope = TargetSelector.resolve_scope(card)
        ts = self.state.target_selection

        if TargetSelector.requires_manual_pick(scope):
            already_targeting_same = (
                ts.is_selecting
                and ts.source_actor_id == actor.actor_id
                and ts.ability_idx == ability_idx
                and bool(ts.selected_target_ids)
            )
            if not already_targeting_same:
                ok = TargetSelector.begin_selection(ts, world, actor, ability_idx, card)
                if ok:
                    self._notify_target_changed()
                return "target_started" if ok else "denied"
            chosen_targets = list(ts.selected_target_ids)
        else:
            valid = TargetSelector.get_valid_targets(world, actor, card)
            chosen_targets = [a.actor_id for a in valid]

        ok = self._commit_confirmed_action(world, actor, ability_idx, card, chosen_targets)
        return "confirmed" if ok else "denied"

    def confirm_with_target(
        self,
        world: WorldConstruct,
        actor: Optional[StageActor],
        target_actor_id: str,
    ) -> bool:
        if world.mode != "combat" or self.state.phase_label != "PLAYER PHASE":
            return False
        if (
            actor is None
            or actor.faction != "player"
            or getattr(actor, "hp", 1) <= 0
            or self.is_actor_stunned(actor)
            or self.is_actor_confirmed(actor)
        ):
            return False

        loadout = self.get_character_loadout(actor)
        if not loadout:
            return False

        ability_idx = self.get_actor_selected_ability_idx(actor)
        if not (0 <= ability_idx < len(loadout)):
            ability_idx = 0
        card = loadout[ability_idx]

        valid_ids = [a.actor_id for a in TargetSelector.get_valid_targets(world, actor, card)]
        if target_actor_id not in valid_ids:
            return False

        scope = TargetSelector.resolve_scope(card)
        targets = valid_ids if scope in ("ALL_ENEMIES", "ALL_ALLIES") else [target_actor_id]
        return self._commit_confirmed_action(world, actor, ability_idx, card, targets)

    def _commit_confirmed_action(
        self,
        world: WorldConstruct,
        actor: StageActor,
        ability_idx: int,
        card: LoadoutCardData,
        target_ids: List[str],
    ) -> bool:
        cost = max(0, int(card.cost))
        if not self.can_use_ability(cost):
            if self.on_insufficient_energy:
                self.on_insufficient_energy()
            return False

        if cost > 0:
            self.state.squad_energy = max(0, self.state.squad_energy - cost)
            self.state.stars_remaining_this_turn = max(0, self.state.stars_remaining_this_turn - cost)

        confirmed = ConfirmedAction(
            actor_id=actor.actor_id,
            ability_idx=ability_idx,
            card=card,
            target_ids=list(target_ids),
            order_index=self.state.next_confirm_order(),
        )
        self.state.selected_ability_by_actor[actor.actor_id] = ability_idx
        self.state.confirmed_actions[actor.actor_id] = confirmed
        self.state.target_selection.reset()
        target_names = [
            target.name
            for target_id in target_ids
            if (target := world.get_actor(target_id)) is not None
        ]
        targets_label = ", ".join(target_names) if target_names else "no valid target"
        self.state.add_log(f"{actor.name}: {card.name} -> {targets_label}")
        self.state.sync_to_world_metadata(world)

        if self.on_action_confirmed:
            self.on_action_confirmed(actor, confirmed)
        return True

    # --- Transisi Fase & Update Tick ---
    def advance_phase(self, world: Optional[WorldConstruct]) -> str:
        self.state.target_selection.reset()

        if self.state.phase_label == "PLAYER PHASE":
            if world is not None and self.state.confirmed_actions:
                self.state.phase_label = "EXECUTION PHASE"
                self.timeline.start(self.state, world)
                self.state.add_log(f"Turn {self.state.turn_number}: actions resolve")
            else:
                self._enter_enemy_phase(world)
        elif self.state.phase_label == "EXECUTION PHASE":
            if world is not None:
                self.puzzle_controller.force_complete_remaining()
                self.puzzle_controller.clear()
                while self.timeline.update(10.0, self.state, world):
                    pass
                self.formation.sync_casualties(world, mechanic=self)
            self._enter_enemy_phase(world)
        elif self.state.phase_label == "ENEMY PHASE":
            if self.state.active_step is not None or self.state.execution_queue:
                return self.state.phase_label
            self.state.turn_number += 1
            self.start_player_turn(world)
            return self.state.phase_label
        else:
            self.state.turn_number += 1
            self.start_player_turn(world)
            return self.state.phase_label

        self.state.sync_to_world_metadata(world)
        if self.on_phase_changed:
            self.on_phase_changed(self.state.phase_label)
        return self.state.phase_label

    def _enter_enemy_phase(self, world: Optional[WorldConstruct]):
        self.puzzle_controller.clear()
        self.state.phase_label = "ENEMY PHASE"
        self.state.active_step = None
        self.state.execution_queue.clear()
        self.state.confirmed_actions.clear()
        self.state.add_log(f"Turn {self.state.turn_number}: enemy phase")
        if world is not None:
            self._process_faction_turn_start(world, "enemy")
            self.formation.sync_casualties(world, mechanic=self)
            enemy_attack = LoadoutCardData(
                ability_id=-1,
                name="Basic Attack",
                category="Melee",
                cost=0,
                damage=1,
                penetration=0,
                iteration=1,
                stat_line="DMG",
                description="",
                target_label="ENEMY",
                raw_targets=["Enemy"],
            )
            for enemy in world.actors:
                if (
                    enemy.faction != "enemy"
                    or getattr(enemy, "hp", 0) <= 0
                    or self.is_actor_stunned(enemy)
                ):
                    continue
                loadout = self.get_character_loadout(enemy)
                decision = self.enemy_ai.choose_action(enemy, world, loadout)
                if decision is not None:
                    attack, target = decision
                    ability_idx = next(
                        (idx for idx, card in enumerate(loadout) if card.ability_id == attack.ability_id),
                        -1,
                    )
                else:
                    targets = TargetSelector.get_valid_targets(world, enemy, enemy_attack)
                    if not targets:
                        continue
                    target = min(targets, key=lambda actor: (actor.hp, actor.actor_id))
                    ability_idx = -1
                    attack = LoadoutCardData(
                        ability_id=enemy_attack.ability_id,
                        name=enemy_attack.name,
                        category=enemy_attack.category,
                        cost=enemy_attack.cost,
                        damage=max(1, int(getattr(enemy, "attack", 10))),
                        penetration=enemy_attack.penetration,
                        iteration=enemy_attack.iteration,
                        stat_line=enemy_attack.stat_line,
                        description=enemy_attack.description,
                        target_label=enemy_attack.target_label,
                        raw_targets=list(enemy_attack.raw_targets),
                    )
                self.state.confirmed_actions[enemy.actor_id] = ConfirmedAction(
                    actor_id=enemy.actor_id,
                    ability_idx=ability_idx,
                    card=attack,
                    target_ids=[target.actor_id],
                    order_index=self.state.next_confirm_order(),
                )
                self.state.add_log(f"{enemy.name}: Basic Attack -> {target.name}")
            if self.state.confirmed_actions:
                self.timeline.start(self.state, world)
        if self.on_execution_finished:
            self.on_execution_finished()

    def update(self, dt: float, world: Optional[WorldConstruct]):
        self.state.update_feedback_events(dt)

        if world is None or world.mode != "combat":
            return

        if self.state.phase_label == "EXECUTION PHASE":
            still_running = self.timeline.update(dt, self.state, world)
            if not still_running:
                self.formation.sync_casualties(world, mechanic=self)
                self._enter_enemy_phase(world)
                self.state.sync_to_world_metadata(world)
                if self.on_phase_changed:
                    self.on_phase_changed(self.state.phase_label)
        elif self.state.phase_label == "ENEMY PHASE":
            if self.state.active_step is not None or self.state.execution_queue:
                still_running = self.timeline.update(dt, self.state, world)
                if not still_running:
                    self.formation.sync_casualties(world, mechanic=self)
                    self.state.turn_number += 1
                    self.start_player_turn(world)
            else:
                self.formation.sync_casualties(world, mechanic=self)
                self.state.turn_number += 1
                self.start_player_turn(world)

        self.formation.update(dt, world, mechanic=self)