from typing import Optional, Dict, Any, List, Tuple, Union
from .Config import MAX_EQUIPPED_WEAPONS, EQUIPPABLE_UNIT_KEYS
from . import CacheEngine
from .Seeder import init_db, _ensure_seeded_once
from .SaveSlots import (
    get_active_slot_index,
    _hydrate_save_slots_cache,
    edit_save_data,
)
from .StorageIO import read_db


def _resolve_canonical_unit_key(unit_identifier: Union[int, str]) -> Optional[str]:
    """Mengonversi input ('Warlord', 'Regulus Smith', atau 1000) menjadi key_name kanonik ('Warlord')."""
    if unit_identifier is None or unit_identifier == "":
        return None
    if isinstance(unit_identifier, str):
        clean = unit_identifier.strip()
        for k in EQUIPPABLE_UNIT_KEYS:
            if k.lower() == clean.lower():
                return k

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
    return {
        u_key: get_equipped_weapons(u_key, slot_index=target_idx)
        for u_key in EQUIPPABLE_UNIT_KEYS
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