from typing import Optional, Dict, Any, List, Tuple, Union
from .Config import MAX_EQUIPPED_WEAPONS, MAX_PARTY_SIZE
from . import CacheEngine
from .Seeder import init_db, _ensure_seeded_once
from .SaveSlots import (
    get_active_slot_index,
    _hydrate_save_slots_cache,
    edit_save_data,
)
from .StorageIO import read_db


def get_loadout_unit_keys() -> List[str]:
    """Return unit keys from the database's playable Hero category."""
    rows = read_db("units", sub_domain="Hero")
    if not isinstance(rows, list):
        return []

    keys: List[str] = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = str(row.get("key_name") or row.get("Key") or "").strip()
        if key and key.casefold() not in seen:
            keys.append(key)
            seen.add(key.casefold())
    return keys


def _get_all_unit_keys() -> List[str]:
    rows = read_db("units")
    if not isinstance(rows, list):
        return []
    keys: List[str] = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = str(row.get("key_name") or row.get("Key") or "").strip()
        if key and key.casefold() not in seen:
            keys.append(key)
            seen.add(key.casefold())
    return keys


def get_active_party(slot_index: Optional[int] = None) -> List[str]:
    target_idx = slot_index if slot_index is not None else get_active_slot_index()
    heroes = get_loadout_unit_keys()
    slots = _hydrate_save_slots_cache()
    slot_data = slots.get(target_idx)
    if not isinstance(slot_data, dict):
        return []
    progression = slot_data.get("Progression")
    progression = progression if isinstance(progression, dict) else {}
    raw_party = progression.get("Party")
    party: List[str] = []
    hero_lookup = {hero.casefold(): hero for hero in heroes}
    if isinstance(raw_party, list):
        for raw_key in raw_party:
            key = _resolve_canonical_unit_key(raw_key) if isinstance(raw_key, (str, int)) else None
            if key and key.casefold() in hero_lookup:
                canonical = hero_lookup[key.casefold()]
                if canonical not in party:
                    party.append(canonical)
            if len(party) >= MAX_PARTY_SIZE:
                break
    if not party:
        party = heroes[:min(4, MAX_PARTY_SIZE)]
    if party and raw_party != party:
        if not edit_save_data("Progression.Party", party, slot_index=target_idx, mode="set"):
            raise RuntimeError("Failed to initialize the active party in the save.")
    return party


def set_active_party(
    unit_keys: List[Union[int, str]],
    slot_index: Optional[int] = None,
) -> Tuple[bool, str]:
    heroes = get_loadout_unit_keys()
    hero_lookup = {hero.casefold(): hero for hero in heroes}
    selected: List[str] = []
    for raw_key in unit_keys:
        key = _resolve_canonical_unit_key(raw_key)
        if key and key.casefold() in hero_lookup:
            canonical = hero_lookup[key.casefold()]
            if canonical not in selected:
                selected.append(canonical)
    if not selected:
        return False, "Party harus memiliki minimal satu Hero."
    if len(selected) > MAX_PARTY_SIZE:
        return False, f"Party maksimal {MAX_PARTY_SIZE} Hero."
    target_idx = slot_index if slot_index is not None else get_active_slot_index()
    if not edit_save_data("Progression.Party", selected, slot_index=target_idx, mode="set"):
        return False, "Gagal menyimpan pilihan party."
    return True, f"Party tersimpan ({len(selected)}/{MAX_PARTY_SIZE})."


def _raw_equipped_weapon_map(slot_index: int) -> Dict[str, List[int]]:
    slots = _hydrate_save_slots_cache()
    slot_data = slots.get(slot_index)
    if not isinstance(slot_data, dict):
        return {}
    progression = slot_data.get("Progression")
    progression = progression if isinstance(progression, dict) else {}
    weapons = progression.get("Weapons")
    if not isinstance(weapons, dict):
        return {}
    result: Dict[str, List[int]] = {}
    for key, raw_list in weapons.items():
        if not isinstance(raw_list, list):
            continue
        values: List[int] = []
        for raw_id in raw_list:
            if isinstance(raw_id, int) and not isinstance(raw_id, bool):
                value = raw_id
            elif isinstance(raw_id, str) and raw_id.isdigit():
                value = int(raw_id)
            else:
                continue
            if value not in values:
                values.append(value)
        result[str(key)] = values[:MAX_EQUIPPED_WEAPONS]
    return result


def _normalize_weapon_ownership(slot_index: int) -> Dict[str, List[int]]:
    weapon_map = _raw_equipped_weapon_map(slot_index)
    seen: set[int] = set()
    changed = False
    for unit_key in _get_all_unit_keys():
        kept = []
        for weapon_id in weapon_map.get(unit_key, []):
            if weapon_id in seen:
                changed = True
                continue
            seen.add(weapon_id)
            kept.append(weapon_id)
        if kept != weapon_map.get(unit_key, []):
            weapon_map[unit_key] = kept
            changed = True
    if changed:
        if not edit_save_data("Progression.Weapons", weapon_map, slot_index=slot_index, mode="set"):
            raise RuntimeError("Failed to enforce unique weapon ownership in the active save.")
        _invalidate_unit_slot_cache(slot_index)
    return weapon_map


def _resolve_canonical_unit_key(unit_identifier: Union[int, str]) -> Optional[str]:
    """Resolve a unit ID, database name, or key to its canonical database key."""
    if unit_identifier is None or unit_identifier == "":
        return None

    if not CacheEngine._UNIT_RAW_BY_ID and not CacheEngine._UNIT_RAW_BY_NAME:
        rows = read_db('units', use_cache=True)
        if isinstance(rows, list):
            CacheEngine._index_units_in_memory(rows)

    if isinstance(unit_identifier, int):
        row = CacheEngine._UNIT_RAW_BY_ID.get(unit_identifier)
    else:
        row = CacheEngine._UNIT_RAW_BY_NAME.get(str(unit_identifier).strip().lower())

    if isinstance(row, dict):
        k_name = str(row.get('key_name') or row.get('Key') or '').strip()
        if k_name:
            return k_name
    return str(unit_identifier).strip() if isinstance(unit_identifier, str) else None


def _resolve_weapon_ability_id(weapon_identifier: Union[int, str]) -> Optional[int]:
    """Memvalidasi senjata di tabel `weapons` dan mengembalikan AbilityID integer-nya."""
    from .Constructors import WeaponConstruct
    w = WeaponConstruct(weapon_identifier, use_cache=True)
    if isinstance(w, dict) and isinstance(w.get('AbilityID'), int):
        return int(w['AbilityID'])
    return None


def _invalidate_unit_slot_cache(slot_index: int):
    """Membersihkan cache UnitConstruct untuk Save Slot tertentu setelah senjata berubah."""
    stale_keys = [k for k in CacheEngine._UNIT_CACHE if isinstance(k, tuple) and k[0] == slot_index]
    for k in stale_keys:
        del CacheEngine._UNIT_CACHE[k]


def get_equipped_weapons(
    unit_key: Union[int, str],
    slot_index: Optional[int] = None,
) -> List[int]:
    """
    Mengambil daftar AbilityID senjata yang sedang di-equip pada unit tertentu
    di dalam Save Slot spesifik (default: Save Slot aktif).
    """
    init_db()
    _ensure_seeded_once()

    canon_unit = _resolve_canonical_unit_key(unit_key)
    if not canon_unit:
        return []

    target_idx = slot_index if slot_index is not None else get_active_slot_index()
    slots = _hydrate_save_slots_cache()
    slot_data = slots.get(target_idx)
    if not isinstance(slot_data, dict):
        return []

    prog = slot_data.get("Progression") if isinstance(slot_data.get("Progression"), dict) else {}
    weapons_map = prog.get("Weapons") if isinstance(prog.get("Weapons"), dict) else {}
    raw_list = weapons_map.get(canon_unit)
    if not isinstance(raw_list, list):
        return []

    result: List[int] = []
    for item in raw_list:
        if isinstance(item, int) and item not in result:
            result.append(item)
        elif isinstance(item, str) and item.isdigit():
            val = int(item)
            if val not in result:
                result.append(val)
    return result[:MAX_EQUIPPED_WEAPONS]


def get_all_equipped_weapons(slot_index: Optional[int] = None) -> Dict[str, List[int]]:
    """Mengembalikan peta {unit_key: [ability_id, ...]} untuk seluruh unit pada Save Slot."""
    target_idx = slot_index if slot_index is not None else get_active_slot_index()
    weapon_map = _normalize_weapon_ownership(target_idx)
    return {
        u_key: weapon_map.get(u_key, [])
        for u_key in _get_all_unit_keys()
    }


def get_unit_weapon_loadout(
    unit_key: Union[int, str],
    slot_index: Optional[int] = None,
    max_slots: int = MAX_EQUIPPED_WEAPONS,
) -> Dict[str, Any]:
    """
    Mengembalikan informasi lengkap loadout senjata unit pada Save Slot:
    - slot_index, unit_key, equipped_ids, max_slots, remaining_slots
    - slots: list sepanjang `max_slots` berisi dict WeaponConstruct atau None jika slot kosong.
    """
    from .Constructors import WeaponConstruct

    target_idx = slot_index if slot_index is not None else get_active_slot_index()
    canon_unit = _resolve_canonical_unit_key(unit_key) or str(unit_key)
    eq_ids = get_equipped_weapons(canon_unit, slot_index=target_idx)[:max_slots]

    slot_items: List[Optional[Dict[str, Any]]] = []
    for i in range(max_slots):
        if i < len(eq_ids):
            slot_items.append(WeaponConstruct(eq_ids[i], use_cache=True))
        else:
            slot_items.append(None)

    return {
        "slot_index": target_idx,
        "unit_key": canon_unit,
        "equipped_ids": eq_ids,
        "slots": slot_items,
        "count": len(eq_ids),
        "max_slots": max_slots,
        "is_full": len(eq_ids) >= max_slots,
    }


def set_unit_weapons(
    unit_key: Union[int, str],
    weapon_ids: List[Union[int, str]],
    slot_index: Optional[int] = None,
    max_slots: int = MAX_EQUIPPED_WEAPONS,
) -> bool:
    """Menimpa daftar senjata terpasang pada unit di Save Slot tertentu secara atomik."""
    canon_unit = _resolve_canonical_unit_key(unit_key)
    if not canon_unit:
        return False

    target_idx = slot_index if slot_index is not None else get_active_slot_index()
    validated: List[int] = []
    for raw_w in weapon_ids:
        ab_id = _resolve_weapon_ability_id(raw_w)
        if ab_id is not None and ab_id not in validated:
            validated.append(ab_id)
        if len(validated) >= max_slots:
            break

    ownership = _raw_equipped_weapon_map(target_idx)
    for other_unit, equipped_ids in ownership.items():
        if other_unit != canon_unit and any(weapon_id in equipped_ids for weapon_id in validated):
            return False

    ok = edit_save_data(
        f"Progression.Weapons.{canon_unit}",
        validated,
        slot_index=target_idx,
        mode="set",
    )
    if ok:
        _invalidate_unit_slot_cache(target_idx)
    return ok


def equip_weapon(
    unit_key: Union[int, str],
    weapon_id: Union[int, str],
    slot_index: Optional[int] = None,
    weapon_slot_pos: Optional[int] = None,
    max_slots: int = MAX_EQUIPPED_WEAPONS,
) -> Tuple[bool, str]:
    """
    Memasang senjata (`AbilityID` atau nama senjata) ke unit pada Save Slot tertentu.
    - Jika `weapon_slot_pos` (0..max_slots-1) diisi, akan mengganti senjata pada posisi slot tersebut.
    - Jika `weapon_slot_pos` None, akan menambahkan ke slot kosong berikutnya hingga `max_slots`.
    """
    canon_unit = _resolve_canonical_unit_key(unit_key)
    if not canon_unit:
        return False, "Unit tidak ditemukan."

    ab_id = _resolve_weapon_ability_id(weapon_id)
    if ab_id is None:
        return False, "Senjata tidak valid di database."

    target_idx = slot_index if slot_index is not None else get_active_slot_index()
    current = get_equipped_weapons(canon_unit, slot_index=target_idx)

    if ab_id in current:
        return False, "Senjata sudah terpasang pada unit ini."
    for other_unit, equipped_ids in _raw_equipped_weapon_map(target_idx).items():
        if other_unit != canon_unit and ab_id in equipped_ids:
            return False, f"Senjata sudah terpasang pada {other_unit}."

    if weapon_slot_pos is not None and 0 <= weapon_slot_pos < max_slots:
        if weapon_slot_pos < len(current):
            current[weapon_slot_pos] = ab_id
        else:
            current.append(ab_id)
    else:
        if len(current) >= max_slots:
            return False, f"Slot senjata penuh (maksimal {max_slots} senjata)."
        current.append(ab_id)

    ok = set_unit_weapons(canon_unit, current, slot_index=target_idx, max_slots=max_slots)
    if not ok:
        return False, "Gagal menyimpan loadout ke Save Slot."
    return True, "Senjata berhasil dipasang."


def unequip_weapon(
    unit_key: Union[int, str],
    weapon_id: Optional[Union[int, str]] = None,
    weapon_slot_pos: Optional[int] = None,
    slot_index: Optional[int] = None,
    max_slots: int = MAX_EQUIPPED_WEAPONS,
) -> Tuple[bool, str]:
    """
    Melepas senjata berdasarkan `weapon_id` (AbilityID/nama) atau indeks slot `weapon_slot_pos` (0..2)
    pada Save Slot tertentu.
    """
    canon_unit = _resolve_canonical_unit_key(unit_key)
    if not canon_unit:
        return False, "Unit tidak ditemukan."

    target_idx = slot_index if slot_index is not None else get_active_slot_index()
    current = get_equipped_weapons(canon_unit, slot_index=target_idx)

    if weapon_slot_pos is not None:
        if 0 <= weapon_slot_pos < len(current):
            current.pop(weapon_slot_pos)
        else:
            return False, "Slot senjata sudah kosong."
    elif weapon_id is not None:
        ab_id = _resolve_weapon_ability_id(weapon_id)
        if ab_id is None or ab_id not in current:
            return False, "Senjata tidak terpasang pada unit ini."
        current.remove(ab_id)
    else:
        return False, "Parameter weapon_id atau weapon_slot_pos harus diisi."

    ok = set_unit_weapons(canon_unit, current, slot_index=target_idx, max_slots=max_slots)
    if not ok:
        return False, "Gagal memperbarui loadout Save Slot."
    return True, "Senjata berhasil dilepas."