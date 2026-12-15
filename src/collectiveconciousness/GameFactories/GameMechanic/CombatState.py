from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from ...WorldFactories.WorldConstruct import WorldConstruct
from ..ActionPuzzle import PuzzleResultSummary


@dataclass
class LoadoutCardData:
    ability_id: int
    name: str
    category: str
    cost: int
    damage: int
    penetration: int
    iteration: int
    stat_line: str
    description: str
    target_label: str
    raw_targets: List[str] = field(default_factory=list)
    puzzle: str = ""
    traits: List[Tuple[int, int] | str] = field(default_factory=list)
    effect_type: str = "damage"
    status_effect_type: str = ""
    status_effect_damage: int = 0
    status_effect_duration: int = 0


@dataclass
class CombatStatusEffect:
    effect_type: str
    amount: int
    remaining_turns: int
    source_actor_id: str = ""


@dataclass
class TargetSelectionState:
    is_selecting: bool = False
    source_actor_id: Optional[str] = None
    ability_idx: int = 0
    target_scope: str = "ENEMY"
    valid_target_ids: List[str] = field(default_factory=list)
    selected_target_ids: List[str] = field(default_factory=list)

    def reset(self):
        self.is_selecting = False
        self.source_actor_id = None
        self.ability_idx = 0
        self.target_scope = "ENEMY"
        self.valid_target_ids.clear()
        self.selected_target_ids.clear()


@dataclass
class ConfirmedAction:
    actor_id: str
    ability_idx: int
    card: LoadoutCardData
    target_ids: List[str]
    order_index: int


@dataclass
class ActionExecutionStep:
    actor_id: str
    ability_idx: int
    card: LoadoutCardData
    target_ids: List[str]
    total_iterations: int
    current_iteration: int = 0
    stage: str = "windup"  # "windup" | "puzzle" | "impact" | "recovery"
    timer: float = 0.0
    is_melee_approach: bool = False
    origin_pos: Optional[Tuple[float, float, float]] = None
    approach_pos: Optional[Tuple[float, float, float]] = None
    uses_puzzle: bool = False
    puzzle_summary: Optional[PuzzleResultSummary] = None
    dodge_multiplier: float = 1.0


@dataclass
class CombatFeedbackEvent:
    event_type: str  # "damage" | "guard" | "heal" | "status" | "ko"
    source_actor_id: str
    target_actor_id: str
    amount: int
    mitigated: int = 0
    iteration: int = 1
    label: str = ""
    ttl: float = 1.05
    elapsed: float = 0.0
    hit_grade: Optional[str] = None


@dataclass
class CombatState:
    turn_number: int = 1
    phase_label: str = "PLAYER PHASE"
    turn_star_limit: int = 5
    squad_energy: int = 0
    squad_energy_gen: int = 0
    stars_remaining_this_turn: int = 5
    combat_world_id: Optional[int] = None

    selected_ability_by_actor: Dict[str, int] = field(default_factory=dict)
    confirmed_actions: Dict[str, ConfirmedAction] = field(default_factory=dict)
    target_selection: TargetSelectionState = field(default_factory=TargetSelectionState)
    execution_queue: List[ActionExecutionStep] = field(default_factory=list)
    active_step: Optional[ActionExecutionStep] = None
    feedback_events: List[CombatFeedbackEvent] = field(default_factory=list)
    status_effects: Dict[str, List[CombatStatusEffect]] = field(default_factory=dict)
    stunned_actor_ids: set[str] = field(default_factory=set)
    combat_log: List[str] = field(default_factory=list)
    _confirm_counter: int = 0

    def add_log(self, message: str):
        if message:
            self.combat_log.append(message)
            del self.combat_log[:-40]

    def apply_status_effect(
        self,
        actor_id: str,
        effect_type: str,
        amount: int,
        duration_turns: int,
        source_actor_id: str = "",
    ):
        normalized_type = effect_type.strip().lower()
        if normalized_type not in ("dot", "hot", "stun"):
            raise ValueError(f"Unsupported combat status effect: {effect_type}")
        if duration_turns <= 0:
            raise ValueError("Combat status duration must be greater than zero")
        safe_amount = max(0, int(amount))
        safe_duration = max(1, int(duration_turns))
        if normalized_type == "dot":
            for existing in self.status_effects.get(actor_id, []):
                if (
                    existing.effect_type == normalized_type
                    and existing.source_actor_id == source_actor_id
                ):
                    existing.amount = max(existing.amount, safe_amount)
                    existing.remaining_turns = safe_duration
                    return
        self.status_effects.setdefault(actor_id, []).append(
            CombatStatusEffect(
                effect_type=normalized_type,
                amount=safe_amount,
                remaining_turns=safe_duration,
                source_actor_id=source_actor_id,
            )
        )

    def log_feedback(self, event: CombatFeedbackEvent, world: WorldConstruct):
        source = world.get_actor(event.source_actor_id)
        target = world.get_actor(event.target_actor_id)
        source_name = source.name if source is not None else "Combat"
        target_name = target.name if target is not None else event.target_actor_id
        if event.event_type == "damage":
            description = event.label if event.label.startswith("DOT ") else f"-{event.amount} HP"
        elif event.event_type == "heal":
            description = (
                event.label
                if event.label.startswith(("HOT ", "REGEN "))
                else f"+{event.amount} HP"
            )
        elif event.event_type == "guard":
            description = f"+{event.amount} GUARD"
        else:
            description = event.label or event.event_type.upper()
        self.add_log(f"{source_name} -> {target_name}: {description}")

    def next_confirm_order(self) -> int:
        self._confirm_counter += 1
        return self._confirm_counter

    def get_ordered_confirmed_actions(self) -> List[ConfirmedAction]:
        return sorted(self.confirmed_actions.values(), key=lambda c: c.order_index)

    def reset_for_combat(self, world: Optional[WorldConstruct], initial_energy_gen: int):
        self.combat_world_id = id(world) if world is not None else None
        self.turn_number = 1
        self.phase_label = "PLAYER PHASE"
        self.squad_energy_gen = max(0, int(initial_energy_gen))
        self.squad_energy = self.squad_energy_gen
        self.stars_remaining_this_turn = self.turn_star_limit
        self.selected_ability_by_actor.clear()
        self.confirmed_actions.clear()
        self.target_selection.reset()
        self.execution_queue.clear()
        self.active_step = None
        self.feedback_events.clear()
        self.status_effects.clear()
        self.stunned_actor_ids.clear()
        self.combat_log.clear()
        self._confirm_counter = 0
        self.sync_to_world_metadata(world)

    def sync_to_world_metadata(self, world: Optional[WorldConstruct]):
        if world is None:
            return
        world.metadata["turn_number"] = self.turn_number
        world.metadata["phase_label"] = self.phase_label
        world.metadata["squad_energy"] = self.squad_energy
        world.metadata["squad_energy_gen"] = self.squad_energy_gen
        world.metadata["stars_remaining"] = self.stars_remaining_this_turn

    def update_feedback_events(self, dt: float):
        if not self.feedback_events:
            return
        alive: List[CombatFeedbackEvent] = []
        for ev in self.feedback_events:
            ev.elapsed += dt
            if ev.elapsed < ev.ttl:
                alive.append(ev)
        self.feedback_events = alive