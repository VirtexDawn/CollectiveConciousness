import json
from typing import Optional, Dict, List, Tuple, Any
from ..UIFactory import PALETTE
from ...Database.Database import (
    MAX_EQUIPPED_WEAPONS,
    EQUIPPABLE_UNIT_KEYS,
    UnitConstruct,
    WeaponConstruct,
    read_db,
)

FIXED_SQUAD_KEYS: List[str] = [
    "Trooper" if k == "Warlord" else k for k in EQUIPPABLE_UNIT_KEYS
] or ["Trooper", "Chargeback", "Sparrow", "BattleAngel"]
if "Trooper" not in FIXED_SQUAD_KEYS:
    FIXED_SQUAD_KEYS[0] = "Trooper"

DEFAULT_UNIT_KEY: str = "Trooper" if "Trooper" in FIXED_SQUAD_KEYS else FIXED_SQUAD_KEYS[0]
MAX_EQUIPPED_WEAPONS_PER_UNIT: int = MAX_EQUIPPED_WEAPONS
NO_DESCRIPTION_PLACEHOLDER: str = "no description available"


def _extract_non_empty_desc(source: Any) -> str:
    """Mencari string deskripsi tidak kosong dari dict unit, nested Information, atau JSON attributes."""
    if isinstance(source, str):
        stripped = source.strip()
        if stripped.startswith("{"):
            try:
                source = json.loads(stripped)
            except Exception:
                return ""
        else:
            return ""

    if not isinstance(source, dict):
        return ""

    desc_keys = ("Description", "description", "Lore", "lore", "Bio", "bio", "Summary", "summary")

    for key in desc_keys:
        val = source.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()

    info = source.get("Information")
    if isinstance(info, dict):
        for key in desc_keys:
            val = info.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()

    raw_attrs = source.get("attributes")
    if raw_attrs:
        parsed_attrs = raw_attrs
        if isinstance(raw_attrs, str):
            try:
                parsed_attrs = json.loads(raw_attrs)
            except Exception:
                parsed_attrs = None
        if isinstance(parsed_attrs, dict):
            return _extract_non_empty_desc(parsed_attrs)

    return ""


def resolve_loadout_unit_description(*sources: Any, placeholder: str = NO_DESCRIPTION_PLACEHOLDER) -> str:
    """Mengembalikan deskripsi unit dari database jika ada, atau placeholder jika kosong."""
    for src in sources:
        found = _extract_non_empty_desc(src)
        if found:
            return found
    return placeholder


def load_squad_units() -> Dict[str, Dict[str, Any]]:
    units_map: Dict[str, Dict[str, Any]] = {}
    for u_key in FIXED_SQUAD_KEYS:
        u_info = UnitConstruct(u_key)
        units_map[u_key] = u_info if isinstance(u_info, dict) else {"Name": u_key, "key_name": u_key}
    return units_map


def load_available_weapons() -> List[Dict[str, Any]]:
    raw = read_db("weapons")
    items = raw if isinstance(raw, list) else []
    out: List[Dict[str, Any]] = []
    for row in items:
        if not isinstance(row, dict):
            continue
        ident = row.get("AbilityID") if row.get("AbilityID") is not None else row.get("name")
        w_full = WeaponConstruct(ident) if ident is not None else None
        out.append(w_full if isinstance(w_full, dict) else row)
    out.sort(key=lambda w: int(w.get("AbilityID") or 9999))
    return out


def build_headline_and_matrix_stats(
    all_stats: List[Dict[str, Any]],
    u_data: Dict[str, Any],
    slot_objs: List[Optional[Dict[str, Any]]],
) -> Tuple[List[Tuple[str, str, str, Tuple[int, int, int]]], List[Dict[str, Any]]]:
    by_key = {s["key"].lower(): s for s in all_stats}

    hp_st = by_key.get("health") or by_key.get("hp") or by_key.get("maxhealth")
    arm_st = by_key.get("armor") or by_key.get("armour")
    ap_st = by_key.get("point") or by_key.get("ap") or by_key.get("actionpoints")

    base_pwr = 0
    eq_ids = {w.get("AbilityID") for w in slot_objs if isinstance(w, dict)}
    for ab in u_data.get("Abilities", []):
        if isinstance(ab, dict) and ab.get("AbilityID") not in eq_ids:
            base_pwr += int(ab.get("Damage", 0) or 0) * max(1, int(ab.get("Iteration", 1) or 1))
    eq_pwr = 0
    for w in slot_objs:
        if isinstance(w, dict):
            eq_pwr += int(w.get("Damage", 0) or 0) * max(1, int(w.get("Iteration", 1) or 1))

    def _pillar_vals(st: Optional[Dict[str, Any]], fallback: str) -> Tuple[str, str]:
        if not st:
            return fallback, ""
        if abs(st["delta"]) > 1e-6:
            return st["base_str"], st["total_str"]
        return st["total_str"], ""

    hp_b, hp_t = _pillar_vals(hp_st, "100")
    ap_b, ap_t = _pillar_vals(ap_st, "4")
    arm_b, arm_t = _pillar_vals(arm_st, "0")

    pillars: List[Tuple[str, str, str, Tuple[int, int, int]]] = [
        ("HEALTH", hp_b, hp_t, PALETTE["accent_green"]),
        ("FIREPOWER", f"{base_pwr}", f"{base_pwr + eq_pwr}" if eq_pwr > 0 else "", PALETTE["accent_gold"]),
        ("AP POOL", ap_b, ap_t, PALETTE["accent_gold"]),
        ("ARMOR", arm_b, arm_t, PALETTE["text_primary"]),
    ]

    headline_keys = {"health", "hp", "maxhealth", "armor", "armour", "point", "ap", "actionpoints"}
    extra_stats = [s for s in all_stats if s["key"].lower() not in headline_keys]
    return pillars, extra_stats