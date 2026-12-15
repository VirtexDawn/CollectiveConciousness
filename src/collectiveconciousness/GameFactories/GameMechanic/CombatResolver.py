from __future__ import annotations

import random
from typing import List, Optional, Set
from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct
from ..ActionPuzzle import (
    PuzzleHitGrade,
    get_grade_damage_multiplier,
    get_grade_penetration_multiplier,
)
from .CombatState import ActionExecutionStep, CombatFeedbackEvent, CombatState
from .TargetSelector import TargetSelector


class CombatResolver:
    """Mesin kalkulasi gameplay: Damage, Grade Multiplier Puzzle, Over-Damage (Ranged only), Melee Frontline, Guard, dan Heal."""

    @staticmethod
    def _pick_alive_target(
        world: WorldConstruct,
        source: Optional[StageActor],
        preferred_ids: List[str],
        expect_enemy: bool,
        enforce_melee_frontline: bool = False,
    ) -> Optional[StageActor]:
        target_faction = (
            ("enemy" if source.faction == "player" else "player")
            if expect_enemy and source is not None
            else (source.faction if source is not None else "player")
        )
        alive_pool = [
            a for a in world.actors
            if a.faction == target_faction and getattr(a, "hp", 0) > 0
        ]
        if not alive_pool:
            return None

        if enforce_melee_frontline and expect_enemy and source is not None:
            alive_pool = TargetSelector.filter_frontline_targets(world, source, alive_pool)

        allowed_ids = {a.actor_id for a in alive_pool}
        for tid in preferred_ids:
            if tid in allowed_ids:
                actor = world.get_actor(tid)
                if actor is not None and getattr(actor, "hp", 0) > 0:
                    return actor

        return alive_pool[0] if alive_pool else None

    @classmethod
    def resolve_step_targets(
        cls,
        world: WorldConstruct,
        step: ActionExecutionStep,
    ) -> List[StageActor]:
        """Menentukan daftar target hidup yang valid pada step eksekusi saat ini."""
        source = world.get_actor(step.actor_id)
        card = step.card
        cat_low = card.category.strip().lower()
        is_melee = "melee" in cat_low
        has_frontline_trait = any(
            trait[0] == 3000 for trait in getattr(source, "traits", [])
        ) or any(
            isinstance(trait, tuple) and trait[0] == 3000 for trait in card.traits
        )
        is_hostile_target = TargetSelector.resolve_scope(card) == "ENEMY"
        can_target_any = any(
            isinstance(trait, str) and trait.strip().casefold() == "target-any"
            for trait in card.traits
        )
        enforce_frontline = (
            is_hostile_target and (is_melee or has_frontline_trait) and not can_target_any
        )
        is_aoe = any(
            t.upper() in ("ALL_ENEMIES", "ALLENEMIES", "ALL_ALLIES", "ALLALLIES")
            for t in (card.raw_targets or [])
        )

        targets: List[StageActor] = []
        scope = TargetSelector.resolve_scope(card)
        if scope == "SELF":
            return [source] if source is not None and getattr(source, "hp", 0) > 0 else []
        if is_aoe:
            for tid in step.target_ids:
                t_actor = world.get_actor(tid)
                if t_actor is not None and getattr(t_actor, "hp", 0) > 0:
                    targets.append(t_actor)
            if enforce_frontline and source is not None and targets:
                targets = TargetSelector.filter_frontline_targets(world, source, targets)
        else:
            expect_enemy = scope == "ENEMY"
            single = cls._pick_alive_target(
                world,
                source=source,
                preferred_ids=step.target_ids,
                expect_enemy=expect_enemy,
                enforce_melee_frontline=enforce_frontline,
            )
            if single is not None:
                targets.append(single)
        return targets

    @staticmethod
    def _pick_overkill_target(
        world: WorldConstruct,
        source: StageActor,
        exclude_ids: Set[str],
    ) -> Optional[StageActor]:
        opposing_faction = "enemy" if source.faction == "player" else "player"
        alive_enemies = [
            a for a in world.actors
            if a.faction == opposing_faction and getattr(a, "hp", 0) > 0
        ]
        if not alive_enemies:
            return None

        unhit = [a for a in alive_enemies if a.actor_id not in exclude_ids]
        pool = unhit if unhit else alive_enemies
        scored = TargetSelector.sort_by_frontline_depth(world, source, pool)
        return scored[0][1] if scored else pool[0]

    @classmethod
    def resolve_iteration(
        cls,
        world: WorldConstruct,
        step: ActionExecutionStep,
        iteration_num: int,
        hit_grade: Optional[str] = None,
        all_perfect_finisher: bool = False,
        state: Optional[CombatState] = None,
        incoming_damage_multiplier: float = 1.0,
    ) -> List[CombatFeedbackEvent]:
        events: List[CombatFeedbackEvent] = []
        source = world.get_actor(step.actor_id)
        if source is None or getattr(source, "hp", 0) <= 0:
            return events

        card = step.card
        cat_low = card.category.strip().lower()
        is_ranged = "ranged" in cat_low
        is_melee = "melee" in cat_low
        targets = cls.resolve_step_targets(world, step)

        dmg_mult = get_grade_damage_multiplier(hit_grade)
        if all_perfect_finisher and hit_grade == PuzzleHitGrade.PERFECT:
            dmg_mult *= 1.15
        pen_mult = get_grade_penetration_multiplier(hit_grade)

        for target in targets:
            if "support" in cat_low:
                is_guard = card.effect_type == "guard" or "GUARD" in card.stat_line.upper()
                if is_guard:
                    gain = max(0, int(card.damage))
                    cur_guard = max(0, int(getattr(target, "guard", 0)))
                    setattr(target, "guard", cur_guard + gain)
                    events.append(
                        CombatFeedbackEvent(
                            event_type="guard",
                            source_actor_id=source.actor_id,
                            target_actor_id=target.actor_id,
                            amount=gain,
                            iteration=iteration_num,
                            label=f"+{gain} GUARD",
                            hit_grade=hit_grade,
                        )
                    )

                else:
                    heal_amt = max(0, int(card.damage))
                    before_hp = int(target.hp)
                    target.hp = min(int(target.max_hp), before_hp + heal_amt)
                    actual_heal = max(0, int(target.hp) - before_hp)
                    events.append(
                        CombatFeedbackEvent(
                            event_type="heal",
                            source_actor_id=source.actor_id,
                            target_actor_id=target.actor_id,
                            amount=actual_heal,
                            iteration=iteration_num,
                            label=f"+{actual_heal} HP",
                            hit_grade=hit_grade,
                        )
                    )
            else:
                base_raw = max(0, int(card.damage))
                scaled_raw = int(round(base_raw * dmg_mult * incoming_damage_multiplier))
                raw_dmg = max(
                    1 if base_raw > 0 and incoming_damage_multiplier >= 1.0 else 0,
                    scaled_raw,
                )
                pen = max(0, int(round(int(card.penetration) * pen_mult)))

                cur_guard = max(0, int(getattr(target, "guard", 0)))
                base_armor = max(0, int(getattr(target, "armor", getattr(target, "defense", 0))))

                effective_guard = max(0, cur_guard - pen)
                rem_pen = max(0, pen - cur_guard)
                effective_armor = max(0, base_armor - rem_pen)

                absorbed_by_guard = min(raw_dmg, effective_guard)
                if absorbed_by_guard > 0:
                    setattr(target, "guard", max(0, cur_guard - absorbed_by_guard))

                after_guard = max(0, raw_dmg - absorbed_by_guard)
                final_dmg = max(1 if raw_dmg > 0 else 0, after_guard - effective_armor)
                mitigated = max(0, raw_dmg - final_dmg)

                hp_before = int(target.hp)
                target.hp = max(0, hp_before - final_dmg)

                if hit_grade == PuzzleHitGrade.PERFECT:
                    dmg_label = f"-{final_dmg}!"
                elif hit_grade == PuzzleHitGrade.MISS:
                    dmg_label = f"-{final_dmg} GRAZE"
                else:
                    dmg_label = f"-{final_dmg}"

                events.append(
                    CombatFeedbackEvent(
                        event_type="damage",
                        source_actor_id=source.actor_id,
                        target_actor_id=target.actor_id,
                        amount=final_dmg,
                        mitigated=mitigated,
                        iteration=iteration_num,
                        label=dmg_label,
                        hit_grade=hit_grade,
                    )
                )

                if (
                    state is not None
                    and iteration_num == 1
                    and target.hp > 0
                    and card.status_effect_type == "dot"
                    and card.status_effect_damage > 0
                    and card.status_effect_duration > 0
                ):
                    state.apply_status_effect(
                        target.actor_id,
                        card.status_effect_type,
                        amount=card.status_effect_damage,
                        duration_turns=card.status_effect_duration,
                        source_actor_id=source.actor_id,
                    )
                    events.append(
                        CombatFeedbackEvent(
                            event_type="status",
                            source_actor_id=source.actor_id,
                            target_actor_id=target.actor_id,
                            amount=card.status_effect_damage,
                            iteration=iteration_num,
                            label=(
                                f"DOT {card.status_effect_damage} "
                                f"x{card.status_effect_duration}"
                            ),
                            hit_grade=hit_grade,
                        )
                    )

                suppression_chance = sum(
                    trait[1]
                    for trait in (
                        list(card.traits)
                        + [
                            value for value in getattr(source, "traits", [])
                            if isinstance(value, tuple)
                        ]
                    )
                    if isinstance(trait, tuple) and trait[0] == 2000
                )
                already_stunned = state is not None and any(
                    effect.effect_type == "stun"
                    for effect in state.status_effects.get(target.actor_id, [])
                )
                if (
                    state is not None
                    and target.hp > 0
                    and suppression_chance > 0
                    and not already_stunned
                    and random.random() < min(100, suppression_chance) / 100.0
                ):
                    state.apply_status_effect(
                        target.actor_id,
                        "stun",
                        amount=0,
                        duration_turns=1,
                        source_actor_id=source.actor_id,
                    )
                    events.append(
                        CombatFeedbackEvent(
                            event_type="status",
                            source_actor_id=source.actor_id,
                            target_actor_id=target.actor_id,
                            amount=0,
                            iteration=iteration_num,
                            label="STUNNED",
                            hit_grade=hit_grade,
                        )
                    )

                if target.hp == 0 and hp_before > 0:
                    events.append(
                        CombatFeedbackEvent(
                            event_type="ko",
                            source_actor_id=source.actor_id,
                            target_actor_id=target.actor_id,
                            amount=0,
                            iteration=iteration_num,
                            label="KO!",
                            ttl=1.35,
                            hit_grade=hit_grade,
                        )
                    )

                    # Hanya serangan Ranged yang tidak MISS yang dapat mentransfer over-damage
                    over_dmg = max(0, final_dmg - hp_before)
                    if is_ranged and not is_melee and over_dmg > 0 and hit_grade != PuzzleHitGrade.MISS:
                        rem_over = over_dmg
                        hit_ids: Set[str] = {t.actor_id for t in targets}
                        while rem_over > 0:
                            spill_target = cls._pick_overkill_target(world, source, exclude_ids=hit_ids)
                            if spill_target is None:
                                break
                            hit_ids.add(spill_target.actor_id)

                            s_guard = max(0, int(getattr(spill_target, "guard", 0)))
                            absorbed = min(rem_over, s_guard)
                            if absorbed > 0:
                                setattr(spill_target, "guard", max(0, s_guard - absorbed))

                            net_spill = max(0, rem_over - absorbed)
                            s_hp_before = int(spill_target.hp)
                            spill_target.hp = max(0, s_hp_before - net_spill)
                            shown_dmg = absorbed + net_spill

                            events.append(
                                CombatFeedbackEvent(
                                    event_type="damage",
                                    source_actor_id=source.actor_id,
                                    target_actor_id=spill_target.actor_id,
                                    amount=net_spill,
                                    mitigated=absorbed,
                                    iteration=iteration_num,
                                    label=f"-{shown_dmg} OVER",
                                    hit_grade=hit_grade,
                                )
                            )

                            if spill_target.hp == 0 and s_hp_before > 0:
                                events.append(
                                    CombatFeedbackEvent(
                                        event_type="ko",
                                        source_actor_id=source.actor_id,
                                        target_actor_id=spill_target.actor_id,
                                        amount=0,
                                        iteration=iteration_num,
                                        label="KO!",
                                        ttl=1.35,
                                        hit_grade=hit_grade,
                                    )
                                )
                                rem_over = max(0, net_spill - s_hp_before)
                            else:
                                rem_over = 0

        return events