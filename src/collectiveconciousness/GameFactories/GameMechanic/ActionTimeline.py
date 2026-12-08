from __future__ import annotations

import math
from typing import Callable, Optional, Tuple
from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct
from ..ActionPuzzle import (
    ActionPuzzleController,
    ActionPuzzleSession,
    PuzzleNodeState,
    PuzzleResultSummary,
)
from .CombatState import ActionExecutionStep, CombatFeedbackEvent, CombatState
from .CombatResolver import CombatResolver
from .DodgePromptController import DodgePromptController


class ActionTimeline:
    """Antrean eksekusi sekuensial: windup (melee approach) -> Action Puzzle -> multi-hit impact -> recovery."""

    WINDUP_DURATION: float = 0.28
    MELEE_APPROACH_DURATION: float = 0.34
    HIT_INTERVAL: float = 0.22
    RECOVERY_DURATION: float = 0.30
    MELEE_STANDOFF_DIST: float = 1.15

    def __init__(
        self,
        puzzle_controller: Optional[ActionPuzzleController] = None,
        on_feedback: Optional[Callable[[CombatFeedbackEvent], None]] = None,
        on_step_started: Optional[Callable[[ActionExecutionStep], None]] = None,
        on_timeline_finished: Optional[Callable[[], None]] = None,
        dodge_prompt: Optional[DodgePromptController] = None,
    ):
        self.puzzle_controller: ActionPuzzleController = puzzle_controller or ActionPuzzleController()
        self.on_feedback = on_feedback
        self.on_step_started = on_step_started
        self.on_timeline_finished = on_timeline_finished
        self.dodge_prompt = dodge_prompt

        self._bound_state: Optional[CombatState] = None
        self._bound_world: Optional[WorldConstruct] = None
        self.puzzle_controller.on_node_resolved = self._handle_puzzle_node_resolved
        self.puzzle_controller.on_puzzle_completed = self._handle_puzzle_completed

    def start(self, state: CombatState, world: WorldConstruct) -> bool:
        self._bound_state = state
        self._bound_world = world
        self.puzzle_controller.clear()
        if self.dodge_prompt is not None:
            self.dodge_prompt.clear()

        ordered = state.get_ordered_confirmed_actions()
        state.execution_queue = [
            ActionExecutionStep(
                actor_id=act.actor_id,
                ability_idx=act.ability_idx,
                card=act.card,
                target_ids=list(act.target_ids),
                total_iterations=max(1, int(act.card.iteration)),
                current_iteration=0,
                stage="windup",
                timer=self.WINDUP_DURATION,
            )
            for act in ordered
        ]
        state.active_step = None
        return self._pop_next_step(state, world)

    @classmethod
    def _compute_melee_approach_pos(
        cls,
        actor: StageActor,
        origin_pos: Tuple[float, float, float],
        world: WorldConstruct,
        step: ActionExecutionStep,
    ) -> Optional[Tuple[float, float, float]]:
        targets = CombatResolver.resolve_step_targets(world, step)
        if not targets:
            return None

        tx = sum(float(t.x) for t in targets) / len(targets)
        tz = sum(float(t.z) for t in targets) / len(targets)
        ox, oy, oz = origin_pos

        dx = tx - ox
        dz = tz - oz
        dist = math.hypot(dx, dz)
        if dist <= cls.MELEE_STANDOFF_DIST:
            return (ox, oy, oz)

        ux = dx / dist
        uz = dz / dist
        return (
            tx - ux * cls.MELEE_STANDOFF_DIST,
            oy,
            tz - uz * cls.MELEE_STANDOFF_DIST,
        )

    @staticmethod
    def _restore_step_origin(step: Optional[ActionExecutionStep], world: WorldConstruct):
        if step is None or not step.is_melee_approach or step.origin_pos is None:
            return
        actor = world.get_actor(step.actor_id)
        if actor is not None:
            actor.x, actor.y, actor.z = step.origin_pos

    def _pop_next_step(self, state: CombatState, world: WorldConstruct) -> bool:
        self.puzzle_controller.clear()
        if state.active_step is not None:
            if self.dodge_prompt is not None:
                self.dodge_prompt.finish()
            self._restore_step_origin(state.active_step, world)

        while state.execution_queue:
            nxt = state.execution_queue.pop(0)
            actor = world.get_actor(nxt.actor_id)
            if actor is not None and getattr(actor, "hp", 0) > 0:
                cat_low = nxt.card.category.strip().lower()
                has_puzzle = bool((nxt.card.puzzle or "").strip()) and ("support" not in cat_low)
                nxt.uses_puzzle = has_puzzle and (actor.faction == "player")

                if "melee" in cat_low:
                    origin = (float(actor.x), float(actor.y), float(actor.z))
                    approach = self._compute_melee_approach_pos(actor, origin, world, nxt)
                    if approach is not None:
                        nxt.is_melee_approach = True
                        nxt.origin_pos = origin
                        nxt.approach_pos = approach
                        nxt.timer = self.MELEE_APPROACH_DURATION

                state.active_step = nxt
                if actor.faction == "player":
                    world.selected_actor_id = actor.actor_id
                if self.on_step_started:
                    self.on_step_started(nxt)
                return True

        state.active_step = None
        if self.on_timeline_finished:
            self.on_timeline_finished()
        return False

    def _update_melee_motion(self, step: ActionExecutionStep, world: WorldConstruct):
        if not step.is_melee_approach or step.origin_pos is None or step.approach_pos is None:
            return
        actor = world.get_actor(step.actor_id)
        if actor is None:
            return

        ox, oy, oz = step.origin_pos
        px, _py, pz = step.approach_pos

        if step.stage == "windup":
            total = max(0.001, self.MELEE_APPROACH_DURATION)
            prog = max(0.0, min(1.0, 1.0 - (step.timer / total)))
            ease = 1.0 - ((1.0 - prog) ** 3)
            hop = math.sin(prog * math.pi) * 0.22
            actor.x = ox + (px - ox) * ease
            actor.y = oy + hop
            actor.z = oz + (pz - oz) * ease
        elif step.stage in ("puzzle", "impact"):
            actor.x = px
            actor.y = oy
            actor.z = pz
        elif step.stage == "recovery":
            total = max(0.001, self.RECOVERY_DURATION)
            prog = max(0.0, min(1.0, 1.0 - (step.timer / total)))
            ease = 1.0 - ((1.0 - prog) ** 2.4)
            hop = math.sin(prog * math.pi) * 0.14
            actor.x = px + (ox - px) * ease
            actor.y = oy + hop
            actor.z = pz + (oz - pz) * ease

    def _handle_puzzle_node_resolved(self, session: ActionPuzzleSession, node: PuzzleNodeState):
        state = self._bound_state
        world = self._bound_world
        if state is None or world is None or state.active_step is None:
            return

        step = state.active_step
        total = len(session.nodes)
        is_last_node = (node.index + 1) >= total
        all_perfect = is_last_node and (session.perfect_count == total)
        self._trigger_next_iteration(
            step,
            state,
            world,
            hit_grade=node.grade,
            all_perfect_finisher=all_perfect,
        )

    def _handle_puzzle_completed(self, _session: ActionPuzzleSession, summary: PuzzleResultSummary):
        state = self._bound_state
        if state is not None and state.active_step is not None:
            state.active_step.puzzle_summary = summary

    def update(self, dt: float, state: CombatState, world: WorldConstruct) -> bool:
        """Mengembalikan True selama masih ada aksi yang dieksekusi, False saat antrean selesai."""
        self._bound_state = state
        self._bound_world = world

        if state.active_step is None:
            if not self._pop_next_step(state, world):
                return False

        step = state.active_step
        assert step is not None
        dodge_grade = self.dodge_prompt.update(dt) if self.dodge_prompt is not None else None

        if step.stage == "dodge":
            if dodge_grade is None:
                return True
            step.dodge_multiplier = DodgePromptController.damage_multiplier(dodge_grade)
            targets = CombatResolver.resolve_step_targets(world, step)
            target_names = ", ".join(target.name for target in targets) or "target"
            state.add_log(
                f"{target_names}: dodge {dodge_grade.lower()} "
                f"(hit {step.current_iteration + 1}/{step.total_iterations}, {step.card.name})"
            )
            step.stage = "impact"
            self._trigger_next_iteration(step, state, world)
            if (
                self.dodge_prompt is not None
                and self.dodge_prompt.puzzle_type in ("StabilizePrecision", "CutPrecision")
                and step.current_iteration < step.total_iterations
            ):
                step.timer = 0.0
            return True

        if step.stage == "puzzle":
            self._update_melee_motion(step, world)
            still_in_puzzle = self.puzzle_controller.update(dt)
            if not still_in_puzzle:
                step.stage = "recovery"
                step.timer = self.RECOVERY_DURATION
            return True

        step.timer -= dt
        self._update_melee_motion(step, world)

        if step.timer > 0.0:
            return True

        if step.stage == "windup":
            if step.is_melee_approach and step.approach_pos is not None:
                actor = world.get_actor(step.actor_id)
                if actor is not None:
                    actor.x, actor.y, actor.z = step.approach_pos

            if step.uses_puzzle:
                session = self.puzzle_controller.start_session(
                    puzzle_type=step.card.puzzle,
                    ability_name=step.card.name,
                    source_actor_id=step.actor_id,
                    target_actor_ids=step.target_ids,
                    iterations=step.total_iterations,
                )
                if session is not None:
                    step.stage = "puzzle"
                    return True

            source = world.get_actor(step.actor_id)
            dodge_targets = CombatResolver.resolve_step_targets(world, step)
            player_targets = [
                target for target in dodge_targets
                if target.faction == "player" and getattr(target, "hp", 0) > 0
            ]
            if (
                source is not None
                and source.faction == "enemy"
                and step.card.effect_type == "damage"
                and player_targets
                and self.dodge_prompt is not None
                and self.dodge_prompt.start(
                    source,
                    player_targets[0],
                    total_hits=step.total_iterations,
                    ability_name=step.card.name,
                    puzzle_type=step.card.puzzle,
                    category=step.card.category,
                )
            ):
                step.stage = "dodge"
                return True

            step.stage = "impact"
            self._trigger_next_iteration(step, state, world)
            if (
                self.dodge_prompt is not None
                and self.dodge_prompt.puzzle_type in ("StabilizePrecision", "CutPrecision")
                and step.current_iteration < step.total_iterations
            ):
                step.timer = 0.0
            return True

        if step.stage == "impact":
            if step.current_iteration < step.total_iterations:
                source = world.get_actor(step.actor_id)
                if (
                    source is not None
                    and source.faction == "enemy"
                    and self.dodge_prompt is not None
                    and self.dodge_prompt.sequence_active
                    and self.dodge_prompt.start_hit(step.current_iteration + 1)
                ):
                    step.stage = "dodge"
                    return True
                self._trigger_next_iteration(step, state, world)
            else:
                step.stage = "recovery"
                step.timer = self.RECOVERY_DURATION
            return True

        self._restore_step_origin(step, world)
        return self._pop_next_step(state, world)

    def _trigger_next_iteration(
        self,
        step: ActionExecutionStep,
        state: CombatState,
        world: WorldConstruct,
        hit_grade: Optional[str] = None,
        all_perfect_finisher: bool = False,
    ):
        if step.is_melee_approach and step.origin_pos is not None and step.current_iteration > 0:
            actor = world.get_actor(step.actor_id)
            if actor is not None:
                new_approach = self._compute_melee_approach_pos(actor, step.origin_pos, world, step)
                if new_approach is not None:
                    step.approach_pos = new_approach
                    actor.x, actor.y, actor.z = new_approach

        step.current_iteration += 1
        events = CombatResolver.resolve_iteration(
            world,
            step,
            step.current_iteration,
            hit_grade=hit_grade,
            all_perfect_finisher=all_perfect_finisher,
            state=state,
            incoming_damage_multiplier=step.dodge_multiplier,
        )
        for ev in events:
            state.feedback_events.append(ev)
            state.log_feedback(ev, world)
            if self.on_feedback:
                self.on_feedback(ev)

        if not step.uses_puzzle:
            if step.current_iteration < step.total_iterations:
                step.timer = self.HIT_INTERVAL
            else:
                step.stage = "recovery"
                step.timer = self.RECOVERY_DURATION