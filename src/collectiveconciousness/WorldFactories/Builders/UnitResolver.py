from __future__ import annotations

from typing import Any, Dict, Optional, Tuple
from ...Factories.UIFactory import resolve_portrait_path
from ..WorldConstruct import StageActor

try:
    from ...Database.Database import UnitConstruct, read_db
except ImportError:
    from ...Database.Database import UnitConstruct, read_db  # type: ignore


def resolve_unit_from_db(unit_ref: int | str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Mencari record unit dari Database berdasarkan numeric UnitID (mis. 1000) atau string key."""
    try:
        direct = UnitConstruct(unit_ref)  # type: ignore[arg-type]
        if isinstance(direct, dict):
            key = str(direct.get("key_name") or direct.get("Name") or unit_ref)
            return key, direct
    except Exception:
        pass

    if isinstance(unit_ref, int) or (isinstance(unit_ref, str) and unit_ref.strip().isdigit()):
        target_id = int(unit_ref)
        try:
            rows = read_db("units")
            if isinstance(rows, list):
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    info = row.get("Information") if isinstance(row.get("Information"), dict) else {}
                    uid = row.get("ID", row.get("UnitID", info.get("ID", info.get("UnitID"))))
                    if uid is not None and str(uid).isdigit() and int(uid) == target_id:
                        key = str(row.get("key_name") or info.get("Name") or row.get("Name") or f"Unit_{target_id}")
                        return key, row
                idx = target_id - 1000 if target_id >= 1000 else target_id
                if 0 <= idx < len(rows) and isinstance(rows[idx], dict):
                    row = rows[idx]
                    info = row.get("Information") if isinstance(row.get("Information"), dict) else {}
                    key = str(row.get("key_name") or info.get("Name") or row.get("Name") or f"Unit_{target_id}")
                    return key, row
        except Exception:
            pass
        return f"Unit_{target_id}", None

    return str(unit_ref), None


def spawn_actor_from_db(
    actor_id: str,
    unit_ref: int | str,
    faction: str,
    x: float,
    y: float,
    z: float,
    facing: int,
    slot_order: int = 0,
) -> StageActor:
    unit_key, uinfo = resolve_unit_from_db(unit_ref)
    is_dict = isinstance(uinfo, dict)
    info_blk = (uinfo.get("Information") or {}) if is_dict else {}
    stats_root = (uinfo.get("Stats") or {}) if is_dict else {}
    stats_blk = (stats_root.get("Default") or {}) if isinstance(stats_root, dict) else {}

    hp = int(stats_blk.get("Health", uinfo.get("HP", 80))) if is_dict else 80
    armor = int(stats_blk.get("Armor", 0)) if is_dict else 0
    attack = int(stats_blk.get("Attack", 10)) if is_dict else 10
    traits = []
    if is_dict:
        assigned_stats = stats_root.get("Assigned", {}) if isinstance(stats_root, dict) else {}
        raw_traits = list(stats_blk.get("Passive") or []) + list(
            assigned_stats.get("Passives") or []
        )
        for trait in raw_traits:
            if isinstance(trait, (list, tuple)) and len(trait) >= 2:
                try:
                    traits.append((int(trait[0]), int(trait[1])))
                except (TypeError, ValueError):
                    continue
    base_name = str(info_blk.get("Nickname") or info_blk.get("Name") or unit_key).upper() if is_dict else unit_key.upper()
    name = f"{base_name} #{slot_order + 1}" if faction == "enemy" else base_name
    try:
        portrait = resolve_portrait_path(uinfo) if is_dict else None
    except Exception:
        portrait = None
    accent = (0.35, 0.72, 0.92) if faction == "player" else (0.86, 0.30, 0.32)

    return StageActor(
        actor_id=actor_id,
        unit_key=unit_key,
        name=name,
        faction=faction,
        x=x,
        y=y,
        z=z,
        hp=hp,
        max_hp=hp,
        armor=armor,
        attack=attack,
        traits=traits,
        facing=facing,
        portrait_path=portrait,
        accent_color=accent,
    )