from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional
from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct
from .CombatState import LoadoutCardData

try:
    from ...Database.Database import (
        Units,
        Weapons,
        db,
        get_equipped_weapons,
        preload_database,
        setup_database,
        subscribe_data_change,
    )
except ImportError:
    from collectiveconciousness.Database.Database import (  # type: ignore
        Units,
        Weapons,
        db,
        get_equipped_weapons,
        preload_database,
        setup_database,
        subscribe_data_change,
    )


class LoadoutService:
    """Mengambil loadout kemampuan, senjata terpasang, & nilai Puzzle via Peewee ORM (Database/Database.py)."""

    def __init__(self, on_cache_invalidated: Optional[Callable[[], None]] = None):
        self._on_cache_invalidated = on_cache_invalidated
        self._ability_cache: Dict[int, LoadoutCardData] = {}
        self._unit_cache: Dict[str, Dict[str, Any]] = {}
        self._cache_loaded: bool = False
        self._subscribed: bool = False

        try:
            subscribe_data_change(self._on_realtime_db_change)
            self._subscribed = True
        except Exception:
            self._subscribed = False

    def _on_realtime_db_change(self, *_args, **_kwargs):
        self.invalidate_cache()

    def invalidate_cache(self):
        self._cache_loaded = False
        self._ability_cache.clear()
        self._unit_cache.clear()
        if self._on_cache_invalidated:
            self._on_cache_invalidated()

    @staticmethod
    def _parse_attrs(raw: Any) -> Dict[str, Any]:
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, str) and raw.strip():
            try:
                parsed = json.loads(raw)
                return parsed if isinstance(parsed, dict) else {}
            except Exception:
                return {}
        return {}

    @staticmethod
    def _parse_traits(raw: Any) -> List[tuple[int, int] | str]:
        traits: List[tuple[int, int] | str] = []
        if not isinstance(raw, list):
            return traits
        for item in raw:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                try:
                    traits.append((int(item[0]), int(item[1])))
                except (TypeError, ValueError):
                    continue
            elif isinstance(item, str) and item.strip():
                traits.append(item.strip())
        return traits

    def _ensure_db_loaded(self):
        if self._cache_loaded:
            return
        self._cache_loaded = True

        try:
            if db.is_closed():
                setup_database()
            preload_database()
        except Exception:
            try:
                db.connect(reuse_if_open=True)
            except Exception:
                return

        try:
            for row in Weapons.select():
                data = self._parse_attrs(row.attributes)
                info = data.get("Information", {}) if isinstance(data.get("Information"), dict) else {}
                stats = data.get("Stats", data) if isinstance(data.get("Stats"), dict) else data

                aid = int(row.ability_id or info.get("AbilityID") or data.get("AbilityID") or 0)
                if aid <= 0:
                    continue

                ab_name = str(info.get("Name") or data.get("Name") or row.name or row.key_name)
                cat = str(row.sub_domain or "Melee")
                cost = int(stats.get("Cost", data.get("Cost", 1)))
                dmg = int(stats.get("Damage", data.get("Damage", 0)))
                pen = int(
                    stats.get(
                        "Penetration",
                        stats.get("ArmorPenetration", data.get("ArmorPenetration", 0)),
                    )
                )
                itr = max(1, int(stats.get("Iteration", data.get("Iteration", 1))))
                desc = str(info.get("Description") or data.get("Description") or "")
                puzzle = str(info.get("Puzzle") or stats.get("Puzzle") or data.get("Puzzle") or "")
                raw_targets = list(stats.get("Target") or data.get("Target") or ["Enemy"])
                traits = self._parse_traits(stats.get("Trait", data.get("Trait", [])))
                raw_status_effect = stats.get("StatusEffect", data.get("StatusEffect", {}))
                status_effect = (
                    raw_status_effect if isinstance(raw_status_effect, dict) else {}
                )
                default_effect = "damage"
                if "support" in cat.lower():
                    default_effect = "guard" if aid == 3003 else "heal"
                effect_type = str(
                    stats.get("Effect", data.get("Effect", default_effect))
                ).strip().lower()

                if "support" in cat.lower():
                    stat_line = f"+{dmg} GUARD" if effect_type == "guard" else f"+{dmg} HEAL"
                else:
                    stat_line = f"{dmg} DMG x{itr}" if itr > 1 else f"{dmg} DMG"

                tgt_label = " / ".join(str(t).upper() for t in raw_targets)
                self._ability_cache[aid] = LoadoutCardData(
                    ability_id=aid,
                    name=ab_name,
                    category=cat,
                    cost=cost,
                    damage=dmg,
                    penetration=pen,
                    iteration=itr,
                    stat_line=stat_line,
                    description=desc,
                    target_label=tgt_label,
                    raw_targets=raw_targets,
                    puzzle=puzzle,
                    traits=traits,
                    effect_type=effect_type,
                    status_effect_type=str(status_effect.get("Type", "")).strip().lower(),
                    status_effect_damage=max(0, int(status_effect.get("Damage", 0))),
                    status_effect_duration=max(0, int(status_effect.get("Duration", 0))),
                )

            for row in Units.select():
                data = self._parse_attrs(row.attributes)
                stats = data.get("Stats", {}) if isinstance(data.get("Stats"), dict) else {}
                default_stats = stats.get("Default", {}) if isinstance(stats.get("Default"), dict) else {}
                assigned_stats = stats.get("Assigned", {}) if isinstance(stats.get("Assigned"), dict) else {}

                ab_ids = list(assigned_stats.get("Abilities") or default_stats.get("Abilities") or [])
                traits = self._parse_traits(default_stats.get("Passive", []))
                traits.extend(self._parse_traits(assigned_stats.get("Passives", [])))
                pt = int(default_stats.get("Point", 1)) + int(assigned_stats.get("Point", 0))
                entry: Dict[str, Any] = {
                    "unit_key": str(row.key_name or ""),
                    "abilities": ab_ids,
                    "point": max(0, pt),
                    "traits": traits,
                }

                if row.key_name:
                    self._unit_cache[str(row.key_name)] = entry
                if row.name:
                    self._unit_cache[str(row.name)] = entry
                if row.unit_id is not None:
                    self._unit_cache[str(row.unit_id)] = entry
        except Exception:
            pass

    def get_unit_energy_generation(self, actor: Optional[StageActor]) -> int:
        if actor is None:
            return 0
        self._ensure_db_loaded()
        entry = self._unit_cache.get(actor.unit_key) or self._unit_cache.get(actor.name)
        if entry is not None:
            return max(0, int(entry.get("point", 1)))
        return 1

    def compute_squad_energy_generation(self, world: Optional[WorldConstruct]) -> int:
        if world is None:
            return 0
        allies = [a for a in world.actors if a.faction == "player" and getattr(a, "hp", 1) > 0]
        return sum(self.get_unit_energy_generation(a) for a in allies)

    def _resolve_actor_ability_ids(self, actor: StageActor, entry: Optional[Dict[str, Any]]) -> List[int]:
        unit_key = actor.unit_key or (entry.get("unit_key", "") if entry else "")
        if actor.faction == "player" and unit_key:
            try:
                equipped = get_equipped_weapons(unit_key)
                if equipped:
                    resolved: List[int] = []
                    for item in equipped:
                        if isinstance(item, int):
                            resolved.append(item)
                        elif hasattr(item, "ability_id"):
                            resolved.append(int(item.ability_id))
                    if resolved:
                        return resolved
            except Exception:
                pass

        if entry and entry.get("abilities"):
            return [int(aid) for aid in entry["abilities"]]
        return [1000, 3003]

    def get_character_loadout(self, actor: Optional[StageActor]) -> List[LoadoutCardData]:
        if actor is None:
            return []
        self._ensure_db_loaded()
        entry = self._unit_cache.get(actor.unit_key) or self._unit_cache.get(actor.name)
        ab_ids = self._resolve_actor_ability_ids(actor, entry)
        if entry is not None:
            actor.traits = [
                trait for trait in entry.get("traits", [])
                if isinstance(trait, tuple) and len(trait) == 2
            ]

        cards: List[LoadoutCardData] = []
        for aid in ab_ids:
            card = self._ability_cache.get(int(aid))
            if card is not None:
                cards.append(card)
        return cards