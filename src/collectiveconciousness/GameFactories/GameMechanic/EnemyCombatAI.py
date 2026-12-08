from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct
from .CombatState import LoadoutCardData
from .TargetSelector import TargetSelector


class EnemyCombatAI:
    """Data-driven enemy decisions; JSON profiles reference the unit's real loadout."""

    PROFILE_PATH = Path(__file__).with_name("EnemyAIProfiles.json")

    def __init__(self, profiles: Optional[Dict[str, dict]] = None):
        self.profiles = profiles if profiles is not None else self._load_profiles()
        self._rotation_indices: Dict[str, int] = {}

    @classmethod
    def _load_profiles(cls) -> Dict[str, dict]:
        try:
            with cls.PROFILE_PATH.open("r", encoding="utf-8") as profile_file:
                profiles = json.load(profile_file)
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Unable to load enemy AI profiles at {cls.PROFILE_PATH}") from exc
        if not isinstance(profiles, dict):
            raise ValueError(f"Enemy AI profile root must be an object: {cls.PROFILE_PATH}")
        return profiles

    def reset(self):
        self._rotation_indices.clear()

    def choose_action(
        self,
        enemy: StageActor,
        world: WorldConstruct,
        loadout: List[LoadoutCardData],
    ) -> Optional[Tuple[LoadoutCardData, StageActor]]:
        if not loadout:
            return None

        profile = self.profiles.get(enemy.unit_key, {})
        if not isinstance(profile, dict):
            profile = {}
        abilities = {card.ability_id: card for card in loadout}

        rules = profile.get("rules", [])
        if isinstance(rules, list):
            for rule in rules:
                if not isinstance(rule, dict) or not self._matches_rule(rule, enemy):
                    continue
                ability_id = rule.get("use_ability")
                if isinstance(ability_id, int) and ability_id in abilities:
                    choice = self._choose_target(enemy, world, abilities[ability_id])
                    if choice is not None:
                        return abilities[ability_id], choice

        configured_rotation = profile.get("rotation", [])
        rotation = []
        if isinstance(configured_rotation, list):
            rotation.extend(
                ability_id
                for ability_id in configured_rotation
                if isinstance(ability_id, int) and ability_id in abilities
            )

        fallback_abilities = [
            card.ability_id for card in loadout
            if card.effect_type not in ("heal", "guard")
        ] + [
            card.ability_id for card in loadout
            if card.effect_type in ("heal", "guard")
        ]
        rotation.extend(
            ability_id for ability_id in fallback_abilities if ability_id not in rotation
        )

        if rotation:
            start_idx = self._rotation_indices.get(enemy.actor_id, 0) % len(rotation)
            for offset in range(len(rotation)):
                idx = (start_idx + offset) % len(rotation)
                card = abilities[rotation[idx]]
                target = self._choose_target(enemy, world, card)
                if target is not None:
                    self._rotation_indices[enemy.actor_id] = (idx + 1) % len(rotation)
                    return card, target
        return None

    @staticmethod
    def _matches_rule(rule: dict, enemy: StageActor) -> bool:
        condition = rule.get("when")
        if not isinstance(condition, dict):
            return False
        threshold = condition.get("self_hp_below_percent")
        if not isinstance(threshold, (int, float)):
            return False
        hp_percent = 100.0 * max(0, enemy.hp) / max(1, enemy.max_hp)
        return hp_percent < max(0.0, min(100.0, float(threshold)))

    @staticmethod
    def _choose_target(
        enemy: StageActor,
        world: WorldConstruct,
        card: LoadoutCardData,
    ) -> Optional[StageActor]:
        targets = TargetSelector.get_valid_targets(world, enemy, card)
        if not targets:
            return None

        if card.effect_type == "heal":
            wounded = [target for target in targets if target.hp < target.max_hp]
            if not wounded:
                return None
            return min(
                wounded,
                key=lambda target: (
                    target.hp / max(1, target.max_hp),
                    target.actor_id,
                ),
            )
        if card.effect_type == "guard":
            return enemy if enemy in targets else targets[0]
        if TargetSelector.resolve_scope(card) == "ENEMY":
            return min(targets, key=lambda target: (target.hp, target.actor_id))
        return targets[0]
