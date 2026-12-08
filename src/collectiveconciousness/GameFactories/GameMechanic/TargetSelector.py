from __future__ import annotations

import math
from typing import List, Optional, Tuple
from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct
from .CombatState import LoadoutCardData, TargetSelectionState


class TargetSelector:
    """Menyaring target valid di panggung, termasuk aturan melee hanya bisa menarget baris terdepan."""

    FRONTLINE_RANK_TOLERANCE: float = 0.55

    @staticmethod
    def resolve_scope(card: LoadoutCardData) -> str:
        raw_upper = [str(t).strip().upper() for t in (card.raw_targets or [])]
        cat_low = card.category.strip().lower()

        if any(t in ("ALL_ENEMIES", "ALLENEMIES", "ALL_ENEMY") for t in raw_upper):
            return "ALL_ENEMIES"
        if any(t in ("ALL_ALLIES", "ALLALLIES", "ALL_ALLY", "PARTY") for t in raw_upper):
            return "ALL_ALLIES"
        has_ally = any(t in ("ALLY", "SINGLE_ALLY", "FRIENDLY") for t in raw_upper)
        if has_ally and "SELF" in raw_upper:
            return "ALLY"
        if any(t == "SELF" for t in raw_upper):
            return "SELF"
        if has_ally:
            return "ALLY"
        if "support" in cat_low:
            return "ALLY"
        return "ENEMY"

    @staticmethod
    def requires_manual_pick(scope: str) -> bool:
        return scope in ("ENEMY", "ALLY")

    @staticmethod
    def compute_battle_axis(
        world: WorldConstruct,
        source_actor: StageActor,
        opposing_actors: List[StageActor],
    ) -> Tuple[Tuple[float, float], Tuple[float, float]]:
        """Menghitung titik pusat tim penyerang dan vektor arah menuju tim lawan di bidang XZ."""
        allies = [
            a for a in world.actors
            if a.faction == source_actor.faction and getattr(a, "hp", 0) > 0
        ]
        if not allies:
            allies = [source_actor]

        src_cx = sum(float(a.x) for a in allies) / len(allies)
        src_cz = sum(float(a.z) for a in allies) / len(allies)

        if opposing_actors:
            tgt_cx = sum(float(a.x) for a in opposing_actors) / len(opposing_actors)
            tgt_cz = sum(float(a.z) for a in opposing_actors) / len(opposing_actors)
        else:
            tgt_cx = src_cx + (1.0 if source_actor.faction == "player" else -1.0)
            tgt_cz = src_cz

        dx = tgt_cx - src_cx
        dz = tgt_cz - src_cz
        norm = math.hypot(dx, dz)
        if norm > 1e-4:
            ux, uz = dx / norm, dz / norm
        else:
            ux = 1.0 if source_actor.faction == "player" else -1.0
            uz = 0.0
        return (src_cx, src_cz), (ux, uz)

    @classmethod
    def sort_by_frontline_depth(
        cls,
        world: WorldConstruct,
        source_actor: StageActor,
        candidates: List[StageActor],
    ) -> List[Tuple[float, StageActor]]:
        """Mengurutkan kandidat target dari yang paling depan (terdekat dengan garis depan) ke belakang."""
        if not candidates:
            return []
        (src_cx, src_cz), (ux, uz) = cls.compute_battle_axis(world, source_actor, candidates)
        scored: List[Tuple[float, StageActor]] = []
        for actor in candidates:
            depth = (float(actor.x) - src_cx) * ux + (float(actor.z) - src_cz) * uz
            scored.append((depth, actor))
        scored.sort(key=lambda item: (item[0], float(item[1].z), item[1].actor_id))
        return scored

    @classmethod
    def filter_frontline_targets(
        cls,
        world: WorldConstruct,
        source_actor: StageActor,
        candidates: List[StageActor],
    ) -> List[StageActor]:
        """Menyaring hanya karakter hidup yang berada pada barisan paling depan."""
        alive = [a for a in candidates if getattr(a, "hp", 0) > 0]
        if len(alive) <= 1:
            return alive

        scored = cls.sort_by_frontline_depth(world, source_actor, alive)
        min_depth = scored[0][0]
        cutoff = min_depth + cls.FRONTLINE_RANK_TOLERANCE
        front_row = [actor for depth, actor in scored if depth <= cutoff]
        return front_row if front_row else [scored[0][1]]

    @classmethod
    def get_valid_targets(
        cls,
        world: WorldConstruct,
        source_actor: StageActor,
        card: LoadoutCardData,
    ) -> List[StageActor]:
        scope = cls.resolve_scope(card)
        cat_low = card.category.strip().lower()
        is_melee = "melee" in cat_low

        if scope == "SELF":
            return [source_actor] if getattr(source_actor, "hp", 0) > 0 else []

        if scope in ("ALLY", "ALL_ALLIES"):
            return [
                a for a in world.actors
                if a.faction == source_actor.faction and getattr(a, "hp", 0) > 0
            ]

        opposing_faction = "enemy" if source_actor.faction == "player" else "player"
        alive_enemies = [
            a for a in world.actors
            if a.faction == opposing_faction and getattr(a, "hp", 0) > 0
        ]

        has_frontline_trait = any(
            trait[0] == 3000 for trait in getattr(source_actor, "traits", [])
        ) or any(
            isinstance(trait, tuple) and trait[0] == 3000 for trait in card.traits
        )
        can_target_any = any(
            isinstance(trait, str) and trait.strip().casefold() == "target-any"
            for trait in card.traits
        )
        if (is_melee or has_frontline_trait) and not can_target_any:
            return cls.filter_frontline_targets(world, source_actor, alive_enemies)

        return alive_enemies

    @classmethod
    def begin_selection(
        cls,
        ts: TargetSelectionState,
        world: WorldConstruct,
        source_actor: StageActor,
        ability_idx: int,
        card: LoadoutCardData,
    ) -> bool:
        scope = cls.resolve_scope(card)
        valid = cls.get_valid_targets(world, source_actor, card)
        if not valid:
            ts.reset()
            return False

        valid_ids = [a.actor_id for a in valid]
        prev_selected = ts.selected_target_ids[0] if ts.selected_target_ids else None

        ts.is_selecting = True
        ts.source_actor_id = source_actor.actor_id
        ts.ability_idx = ability_idx
        ts.target_scope = scope
        ts.valid_target_ids = valid_ids

        if scope in ("ALL_ENEMIES", "ALL_ALLIES"):
            ts.selected_target_ids = list(valid_ids)
        elif prev_selected in valid_ids:
            ts.selected_target_ids = [prev_selected]
        else:
            ts.selected_target_ids = [valid_ids[0]]
        return True

    @staticmethod
    def select_target(ts: TargetSelectionState, target_actor_id: str) -> bool:
        if not ts.is_selecting or target_actor_id not in ts.valid_target_ids:
            return False
        if ts.target_scope in ("ALL_ENEMIES", "ALL_ALLIES"):
            ts.selected_target_ids = list(ts.valid_target_ids)
        else:
            ts.selected_target_ids = [target_actor_id]
        return True

    @staticmethod
    def cycle_target(ts: TargetSelectionState, step: int = 1) -> Optional[str]:
        if not ts.is_selecting or not ts.valid_target_ids:
            return None
        if ts.target_scope in ("ALL_ENEMIES", "ALL_ALLIES"):
            return ts.selected_target_ids[0] if ts.selected_target_ids else None

        cur = ts.selected_target_ids[0] if ts.selected_target_ids else ts.valid_target_ids[0]
        idx = ts.valid_target_ids.index(cur) if cur in ts.valid_target_ids else 0
        nxt_id = ts.valid_target_ids[(idx + step) % len(ts.valid_target_ids)]
        ts.selected_target_ids = [nxt_id]
        return nxt_id