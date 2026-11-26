import re
import copy
import json
from typing import Optional, Dict, Any, Union, List, Tuple
from .Config import (
    _PLACEHOLDER_PATTERN,
    _VALUE_SUFFIX_PATTERN,
    _MISSING,
)
from . import CacheEngine
from .Seeder import init_db, _ensure_seeded_once
from .PortraitScanner import _refresh_portraits_if_dirty, get_portrait_asset
from .SaveSlots import get_active_slot_index, _hydrate_save_slots_cache
from .StorageIO import read_db
from .LoadoutEngine import get_equipped_weapons


# -----------------------------------------------------------------------------
# Trait Loader & Placeholder Parser ([Value], [Key], [1000, 10])
# -----------------------------------------------------------------------------

def _format_stat_num(val: Any) -> str:
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val)


def _clamp_trait_value(val: Any, stats: Dict[str, Any]) -> Any:
    if not isinstance(val, (int, float)) or isinstance(val, bool):
        return val
    min_v = stats.get('Minimum')
    max_v = stats.get('Maximum')
    res = val
    if isinstance(min_v, (int, float)) and isinstance(max_v, (int, float)) and min_v <= max_v:
        res = max(min_v, min(max_v, res))
    elif isinstance(min_v, (int, float)):
        res = max(min_v, res)
    elif isinstance(max_v, (int, float)):
        res = min(max_v, res)
    if isinstance(res, float) and res.is_integer():
        return int(res)
    return res


def _lookup_trait_row(identifier: Union[int, str], use_cache: bool = True) -> Optional[Dict[str, Any]]:
    if not CacheEngine._TRAIT_RAW_BY_ID and not CacheEngine._TRAIT_RAW_BY_NAME:
        rows = read_db('traits', use_cache=use_cache)
        if isinstance(rows, list):
            CacheEngine._index_traits_in_memory(rows)

    if isinstance(identifier, int):
        return CacheEngine._TRAIT_RAW_BY_ID.get(identifier)

    clean = str(identifier).strip()
    if clean.isdigit():
        found = CacheEngine._TRAIT_RAW_BY_ID.get(int(clean))
        if found:
            return found

    return CacheEngine._TRAIT_RAW_BY_NAME.get(clean.lower())


def _render_trait_text(template: str, resolved_stats: Dict[str, Any], params: List[Any]) -> str:
    if not template:
        return ""

    lower_stats = {str(k).lower(): v for k, v in resolved_stats.items()}
    positional_idx = 0

    def _replace_match(match: re.Match) -> str:
        nonlocal positional_idx
        token = match.group(1).strip()
        token_low = token.lower()

        if token_low == 'value':
            if positional_idx < len(params):
                val = params[positional_idx]
                positional_idx += 1
                return _format_stat_num(val)
            if 'value' in lower_stats:
                return _format_stat_num(lower_stats['value'])
            return match.group(0)

        if token_low in lower_stats and token_low not in ('minimum', 'maximum'):
            if positional_idx < len(params):
                val = params[positional_idx]
                positional_idx += 1
                return _format_stat_num(val)
            return _format_stat_num(lower_stats[token_low])

        if token_low in lower_stats:
            return _format_stat_num(lower_stats[token_low])

        if positional_idx < len(params):
            val = params[positional_idx]
            positional_idx += 1
            return _format_stat_num(val)

        return match.group(0)

    return _PLACEHOLDER_PATTERN.sub(_replace_match, template)


def TraitConstruct(
    raw_trait: Union[List[Any], Tuple[Any, ...], Dict[str, Any], int, str],
    use_cache: bool = True
) -> Optional[Dict[str, Any]]:
    if raw_trait is None or raw_trait == "" or raw_trait == []:
        return None

    init_db()
    _ensure_seeded_once()

    identifier: Any = None
    params: List[Any] = []
    explicit_overrides: Dict[str, Any] = {}

    if isinstance(raw_trait, str):
        s_trim = raw_trait.strip()
        if s_trim.startswith("[") or s_trim.startswith("{"):
            try:
                raw_trait = json.loads(s_trim)
            except Exception:
                pass

    if isinstance(raw_trait, (list, tuple)):
        if len(raw_trait) == 0:
            return None
        identifier = raw_trait[0]
        params = list(raw_trait[1:])
    elif isinstance(raw_trait, dict):
        identifier = (
            raw_trait.get('TraitID')
            if raw_trait.get('TraitID') is not None
            else (raw_trait.get('id') if raw_trait.get('id') is not None else raw_trait.get('Name') or raw_trait.get('name'))
        )
        if 'Value' in raw_trait:
            params = [raw_trait['Value']]
        elif 'Values' in raw_trait and isinstance(raw_trait['Values'], list):
            params = list(raw_trait['Values'])
        explicit_overrides = {
            k: v for k, v in raw_trait.items()
            if k not in ('TraitID', 'id', 'Name', 'name', 'Value', 'Values')
        }
    elif isinstance(raw_trait, int):
        identifier = raw_trait
    elif isinstance(raw_trait, str):
        clean_str = raw_trait.strip()
        if not clean_str:
            return None
        if '-' in clean_str and _lookup_trait_row(clean_str, use_cache=use_cache) is None:
            parts = [p.strip() for p in clean_str.split('-') if p.strip()]
            identifier = parts[0]
            for p in parts[1:]:
                try:
                    params.append(int(p) if p.isdigit() else float(p))
                except ValueError:
                    params.append(p)
        else:
            identifier = clean_str
    else:
        return None

    cache_key = (
        str(identifier).lower() if isinstance(identifier, str) else identifier,
        tuple(params),
        tuple(sorted(explicit_overrides.items())),
    )
    if use_cache and cache_key in CacheEngine._TRAIT_CONSTRUCT_CACHE:
        return CacheEngine._TRAIT_CONSTRUCT_CACHE[cache_key]

    trait_row = _lookup_trait_row(identifier, use_cache=use_cache)

    if not isinstance(trait_row, dict):
        fallback_name = str(identifier)
        val_str = _format_stat_num(params[0]) if params else ""
        res = {
            "raw": raw_trait,
            "trait_id": identifier if isinstance(identifier, int) else None,
            "key": fallback_name,
            "name": fallback_name,
            "display_name": f"{fallback_name} {val_str}".strip(),
            "sub_domain": "General",
            "value": params[0] if params else None,
            "params": params,
            "stats": explicit_overrides,
            "template": "",
            "description": "",
        }
    else:
        info = trait_row.get('Information') if isinstance(trait_row.get('Information'), dict) else {}
        base_stats = dict(trait_row.get('Stats')) if isinstance(trait_row.get('Stats'), dict) else {}
        base_stats.update(explicit_overrides)

        clamped_params = [_clamp_trait_value(p, base_stats) for p in params]
        primary_val = clamped_params[0] if clamped_params else base_stats.get('Value')
        if primary_val is not None:
            base_stats['Value'] = primary_val

        template = str(info.get('Description') or trait_row.get('description') or '')
        rendered_desc = _render_trait_text(template, base_stats, clamped_params)

        trait_name = str(info.get('Name') or trait_row.get('name') or identifier)
        trait_id = info.get('TraitID') if info.get('TraitID') is not None else trait_row.get('TraitID')

        display_name = trait_name
        if primary_val is not None and (clamped_params or '[value]' in template.lower()):
            suffix_match = _VALUE_SUFFIX_PATTERN.search(template)
            unit_suffix = (suffix_match.group(1) or '') if suffix_match else ''
            display_name = f"{trait_name} {_format_stat_num(primary_val)}{unit_suffix}".strip()

        res = {
            "raw": raw_trait,
            "trait_id": trait_id,
            "key": trait_row.get('key_name', trait_name),
            "name": trait_name,
            "display_name": display_name,
            "sub_domain": trait_row.get('sub_domain', 'General'),
            "value": primary_val,
            "params": clamped_params,
            "stats": base_stats,
            "template": template,
            "description": rendered_desc,
        }

    if use_cache:
        CacheEngine._TRAIT_CONSTRUCT_CACHE[cache_key] = res
    return res


def parse_traits(traits_list: Optional[List[Any]], use_cache: bool = True) -> List[Dict[str, Any]]:
    if not isinstance(traits_list, list):
        return []
    parsed = []
    for item in traits_list:
        res = TraitConstruct(item, use_cache=use_cache)
        if res is not None:
            parsed.append(res)
    return parsed


def format_traits(source: Any, use_cache: bool = True) -> List[Dict[str, Any]]:
    """
    Memformat daftar trait [[ID, Value, ...], ...] atau dict unit penuh
    menggunakan TraitConstruct & tabel SQLite Traits.
    """
    if isinstance(source, str) and source.strip().startswith("["):
        try:
            source = json.loads(source)
        except Exception:
            return []

    if isinstance(source, list):
        if source and not isinstance(source[0], (list, tuple, dict)):
            return parse_traits([source], use_cache=use_cache)
        return parse_traits(source, use_cache=use_cache)

    if isinstance(source, dict):
        if isinstance(source.get("PassivesDetails"), list) and source["PassivesDetails"]:
            return source["PassivesDetails"]
        raw: List[Any] = []
        stats = source.get("Stats") if isinstance(source.get("Stats"), dict) else {}
        for branch in (source, stats, stats.get("Default"), stats.get("Assigned"), stats.get("Total")):
            if isinstance(branch, dict):
                for key in ("Passive", "Passives", "Traits"):
                    val = branch.get(key)
                    if isinstance(val, str) and val.strip().startswith("["):
                        try:
                            val = json.loads(val)
                        except Exception:
                            val = None
                    if isinstance(val, list):
                        if val and not isinstance(val[0], (list, tuple, dict)):
                            raw.append(val)
                        else:
                            raw.extend(val)
        return parse_traits(raw, use_cache=use_cache)

    return []


# -----------------------------------------------------------------------------
# Weapon & Unit Constructors (O(1) Indexed + Nested Schema Aware)
# -----------------------------------------------------------------------------

def _lookup_weapon_row(weapon_name_or_id: Union[int, str], use_cache: bool = True) -> Optional[Dict[str, Any]]:
    if not CacheEngine._WEAPON_RAW_BY_ID and not CacheEngine._WEAPON_RAW_BY_NAME:
        rows = read_db('weapons', use_cache=use_cache)
        if isinstance(rows, list):
            CacheEngine._index_weapons_in_memory(rows)

    if isinstance(weapon_name_or_id, int):
        return CacheEngine._WEAPON_RAW_BY_ID.get(weapon_name_or_id)
    clean = str(weapon_name_or_id).strip()
    if clean.isdigit():
        found = CacheEngine._WEAPON_RAW_BY_ID.get(int(clean))
        if found:
            return found
    return CacheEngine._WEAPON_RAW_BY_NAME.get(clean.lower())


def WeaponConstruct(weapon_name_or_id: Union[int, str, None], use_cache: bool = True) -> Optional[Dict[str, Any]]:
    if (
        weapon_name_or_id is None
        or weapon_name_or_id == ""
        or (isinstance(weapon_name_or_id, int) and weapon_name_or_id <= 0)
    ):
        return None

    cache_key = weapon_name_or_id.strip().lower() if isinstance(weapon_name_or_id, str) else weapon_name_or_id
    if use_cache and cache_key in CacheEngine._WEAPON_CACHE:
        cached = CacheEngine._WEAPON_CACHE[cache_key]
        return None if cached is _MISSING else cached

    init_db()
    _ensure_seeded_once()

    base = _lookup_weapon_row(weapon_name_or_id, use_cache=use_cache)
    if not isinstance(base, dict):
        if use_cache:
            CacheEngine._WEAPON_CACHE[cache_key] = _MISSING
        return None

    res = dict(base)
    info = res.get('Information') if isinstance(res.get('Information'), dict) else {}
    stats = res.get('Stats') if isinstance(res.get('Stats'), dict) else {}

    res.setdefault('AbilityID', info.get('AbilityID'))
    res.setdefault('Name', info.get('Name') or res.get('name', 'Weapon'))
    res.setdefault('Icon', info.get('Icon', res.get('key_name', '')))
    res.setdefault('Puzzle', info.get('Puzzle', ''))

    # Normalisasi stat dari nested 'Stats' (Melee/Ranged) maupun root flat (Support)
    damage = stats.get('Damage') if stats.get('Damage') is not None else res.get('Damage', 0)
    iteration = stats.get('Iteration') if stats.get('Iteration') is not None else res.get('Iteration', 1)
    penetration = (
        stats.get('Penetration')
        if stats.get('Penetration') is not None
        else (
            stats.get('ArmorPenetration')
            if stats.get('ArmorPenetration') is not None
            else res.get('Penetration', res.get('ArmorPenetration', 0))
        )
    )
    cost = stats.get('Cost') if stats.get('Cost') is not None else res.get('Cost', 1)
    target = stats.get('Target') if isinstance(stats.get('Target'), list) else res.get('Target', [])

    res['Damage'] = damage
    res['Iteration'] = iteration
    res['Penetration'] = penetration
    res['ArmorPenetration'] = penetration
    res['Cost'] = cost
    res['Target'] = list(target) if isinstance(target, list) else []
    if 'Range' in stats and 'Range' not in res:
        res['Range'] = stats['Range']
    if 'Cooldown' in stats and 'Cooldown' not in res:
        res['Cooldown'] = stats['Cooldown']

    raw_traits = stats.get('Trait') if isinstance(stats.get('Trait'), list) else res.get('Trait', [])
    trait_details = parse_traits(raw_traits, use_cache=use_cache)
    res['TraitDetails'] = trait_details

    # Fallback Description otomatis jika tabel Support tidak memiliki field Description
    explicit_desc = info.get('Description') or res.get('Description') or ''
    if not explicit_desc:
        target_str = "/".join(res['Target']) if res['Target'] else "Target"
        trait_names = ", ".join(t.get('display_name', '') for t in trait_details if t.get('display_name'))
        explicit_desc = f"Power {damage} ({iteration}x)  •  Target: {target_str}"
        if trait_names:
            explicit_desc += f"  •  {trait_names}"
    res['Description'] = explicit_desc

    if use_cache:
        CacheEngine._WEAPON_CACHE[cache_key] = res
        if isinstance(res.get('AbilityID'), int):
            CacheEngine._WEAPON_CACHE[res['AbilityID']] = res
        if res.get('Name'):
            CacheEngine._WEAPON_CACHE[str(res['Name']).strip().lower()] = res
        if res.get('key_name'):
            CacheEngine._WEAPON_CACHE[str(res['key_name']).strip().lower()] = res

    return res


def _lookup_unit_row(unit_name_or_id: Union[int, str], use_cache: bool = True) -> Optional[Dict[str, Any]]:
    if not CacheEngine._UNIT_RAW_BY_ID and not CacheEngine._UNIT_RAW_BY_NAME:
        rows = read_db('units', use_cache=use_cache)
        if isinstance(rows, list):
            CacheEngine._index_units_in_memory(rows)

    if isinstance(unit_name_or_id, int):
        return CacheEngine._UNIT_RAW_BY_ID.get(unit_name_or_id)
    return CacheEngine._UNIT_RAW_BY_NAME.get(str(unit_name_or_id).strip().lower())


def UnitConstruct(
    unit_name_or_id: Union[int, str, None],
    use_cache: bool = True,
    slot_index: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    if (
        unit_name_or_id is None
        or unit_name_or_id == ""
        or (isinstance(unit_name_or_id, int) and unit_name_or_id <= 0)
    ):
        return None

    init_db()
    _ensure_seeded_once()
    _refresh_portraits_if_dirty()

    target_slot_idx = slot_index if slot_index is not None else get_active_slot_index()
    norm_id = unit_name_or_id.strip().lower() if isinstance(unit_name_or_id, str) else unit_name_or_id
    cache_key = (target_slot_idx, norm_id)

    if use_cache and cache_key in CacheEngine._UNIT_CACHE:
        cached = CacheEngine._UNIT_CACHE[cache_key]
        return None if cached is _MISSING else cached

    unit_data = _lookup_unit_row(unit_name_or_id, use_cache=use_cache)
    if not isinstance(unit_data, dict):
        if use_cache:
            CacheEngine._UNIT_CACHE[cache_key] = _MISSING
        return None

    constructor = dict(unit_data)
    info = constructor.get('Information') if isinstance(constructor.get('Information'), dict) else {}
    raw_stats = constructor.get('Stats') if isinstance(constructor.get('Stats'), dict) else {}

    constructor['UnitID'] = info.get('UnitID') if info.get('UnitID') is not None else constructor.get('UnitID')
    constructor['Name'] = info.get('Name') or constructor.get('Name') or constructor.get('name', 'Unit')
    constructor['Nickname'] = info.get('Nickname', constructor['Name'])
    constructor['Class'] = info.get('Class', [])
    constructor['Gender'] = info.get('Gender', 0)
    constructor['Description'] = (
        info.get('Description')
        or constructor.get('Description')
        or info.get('Lore')
        or constructor.get('Lore')
        or ''
    )

    canonical_unit_key = str(constructor.get('key_name') or constructor.get('Key') or '').strip()
    portrait_lookup_key = canonical_unit_key or constructor.get('UnitID') or constructor['Name']
    portrait_asset = get_portrait_asset(portrait_lookup_key, use_cache=use_cache, check_fs=False)
    explicit_portrait = info.get('Portrait') or constructor.get('Portrait') or ''
    if explicit_portrait:
        constructor['Portrait'] = explicit_portrait
    elif portrait_asset and portrait_asset.get('primary_file'):
        constructor['Portrait'] = portrait_asset['primary_file']
    else:
        constructor.setdefault('Portrait', '')
    constructor['PortraitAssets'] = portrait_asset

    # Ambil senjata yang ter-equip pada Save Slot target untuk unit ini
    equipped_ids = get_equipped_weapons(canonical_unit_key, slot_index=target_slot_idx) if canonical_unit_key else []

    if 'Default' in raw_stats or 'Assigned' in raw_stats:
        default_stats = raw_stats.get('Default') if isinstance(raw_stats.get('Default'), dict) else {}
        assigned_stats = copy.deepcopy(raw_stats.get('Assigned')) if isinstance(raw_stats.get('Assigned'), dict) else {}

        # Gabungkan Assigned bawaan unit + senjata yang di-equip di Save Slot aktif
        base_assigned = list(assigned_stats.get('Abilities', []))
        merged_assigned = list(dict.fromkeys(base_assigned + equipped_ids))
        assigned_stats['Abilities'] = merged_assigned

        # Hitung seluruh stat numerik (tidak hanya Health/Armor/Point)
        total_stats: Dict[str, Any] = {
            'Health': default_stats.get('Health', 0) + assigned_stats.get('Health', 0),
            'Armor': default_stats.get('Armor', 0) + assigned_stats.get('Armor', 0),
            'Point': default_stats.get('Point', 0) + assigned_stats.get('Point', 0),
        }
        skip_stat_keys = {'Health', 'Armor', 'Point', 'Abilities', 'AbilityIDs', 'Passive', 'Passives', 'Traits'}
        for k, v in default_stats.items():
            if k in skip_stat_keys:
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                bonus = assigned_stats.get(k, 0)
                total_stats[k] = v + bonus if isinstance(bonus, (int, float)) and not isinstance(bonus, bool) else v
            elif not isinstance(v, (list, dict, tuple, set)):
                total_stats[k] = v
        for k, v in assigned_stats.items():
            if k in skip_stat_keys or k in total_stats:
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                total_stats[k] = v

        stats_copy = dict(raw_stats)
        stats_copy['Assigned'] = assigned_stats
        stats_copy['Total'] = total_stats
        constructor['Stats'] = stats_copy

        ability_ids = list(default_stats.get('Abilities', [])) + merged_assigned
        raw_passives = (
            list(default_stats.get('Passive', []))
            + list(default_stats.get('Passives', []))
            + list(assigned_stats.get('Passive', []))
            + list(assigned_stats.get('Passives', []))
            + list(constructor.get('Passive', []))
            + list(constructor.get('Passives', []))
        )
    else:
        base_abilities = list(raw_stats.get('AbilityIDs', raw_stats.get('Abilities', [])))
        ability_ids = list(dict.fromkeys(base_abilities + equipped_ids))
        raw_passives = (
            list(raw_stats.get('Passives', raw_stats.get('Passive', [])))
            + list(constructor.get('Passive', []))
            + list(constructor.get('Passives', []))
        )

    abilities_data = []
    for ab_id in ability_ids:
        w = WeaponConstruct(ab_id, use_cache=use_cache)
        if w:
            abilities_data.append(w)

    equipped_weapons_data = []
    for eq_id in equipped_ids:
        w = WeaponConstruct(eq_id, use_cache=use_cache)
        if w:
            equipped_weapons_data.append(w)

    passives_details = parse_traits(raw_passives, use_cache=use_cache)
    constructor['Abilities'] = abilities_data
    constructor['AbilityIDs'] = ability_ids
    constructor['EquippedWeaponIDs'] = equipped_ids
    constructor['EquippedWeapons'] = equipped_weapons_data
    constructor['SaveSlotIndex'] = target_slot_idx
    constructor['PassivesDetails'] = passives_details
    constructor['Traits'] = passives_details

    if use_cache:
        CacheEngine._UNIT_CACHE[cache_key] = constructor
        if isinstance(constructor.get('UnitID'), int):
            CacheEngine._UNIT_CACHE[(target_slot_idx, constructor['UnitID'])] = constructor
        if constructor.get('Name'):
            CacheEngine._UNIT_CACHE[(target_slot_idx, str(constructor['Name']).strip().lower())] = constructor
        if canonical_unit_key:
            CacheEngine._UNIT_CACHE[(target_slot_idx, canonical_unit_key.lower())] = constructor

    return constructor


def get_unit_constructor(unit_id: Union[int, str], slot_index: Optional[int] = None):
    """Alias backward compatibility."""
    return UnitConstruct(unit_id, slot_index=slot_index)


# -----------------------------------------------------------------------------
# Database Preloader & Setup Entrypoint
# -----------------------------------------------------------------------------

def warm_audio_pedalboard_cache(async_mode: bool = True):
    """
    Mengkompilasi objek filter C++ Pedalboard ke cache RAM (< 3 ms, < 1 MB)
    tanpa memuat seluruh file lagu ke memori saat startup.
    """
    _ = async_mode  # Dipertahankan untuk kompatibilitas signature pemanggil
    try:
        from ..MusicManager import get_music_manager
        get_music_manager().warm_pedalboard_presets()
    except Exception:
        pass

    try:
        from ..SFXManager import get_sfx_manager
        get_sfx_manager().warm_pedalboard_presets()
    except Exception:
        pass

# -----------------------------------------------------------------------------
# Database Preloader & Setup Entrypoint
# -----------------------------------------------------------------------------

def preload_database(force: bool = False):
    """Melakukan Preload seluruh record Peewee ke Memory RAM dalam satu pass tanpa rekursi."""
    if CacheEngine._IS_PRELOADING:
        return
    if CacheEngine._IS_PRELOADED and not force:
        return

    CacheEngine._IS_PRELOADING = True
    try:
        init_db()
        _ensure_seeded_once()
        CacheEngine.clear_cache()

        traits_rows = read_db('traits', use_cache=True)
        if isinstance(traits_rows, list):
            CacheEngine._index_traits_in_memory(traits_rows)

        weapons_rows = read_db('weapons', use_cache=True)
        if isinstance(weapons_rows, list):
            CacheEngine._index_weapons_in_memory(weapons_rows)
            for w in weapons_rows:
                if w.get('AbilityID'):
                    WeaponConstruct(w['AbilityID'], use_cache=True)
                if w.get('name'):
                    WeaponConstruct(w['name'], use_cache=True)

        portraits_rows = read_db('portraits', use_cache=True, check_fs=False)
        if isinstance(portraits_rows, list):
            CacheEngine._index_portraits_in_memory(portraits_rows)

        units_rows = read_db('units', use_cache=True)
        if isinstance(units_rows, list):
            CacheEngine._index_units_in_memory(units_rows)
            for u in units_rows:
                if u.get('UnitID'):
                    UnitConstruct(u['UnitID'], use_cache=True)
                if u.get('name'):
                    UnitConstruct(u['name'], use_cache=True)

        music_rows = read_db('music', use_cache=True)
        if isinstance(music_rows, list):
            CacheEngine._index_music_in_memory(music_rows)

        sfx_rows = read_db('sfx', use_cache=True)
        if isinstance(sfx_rows, list):
            CacheEngine._index_sfx_in_memory(sfx_rows)

        _hydrate_save_slots_cache(force_db=True)
        get_active_slot_index()

        for domain in ('player', 'settings'):
            read_db(domain, use_cache=True)

        maps_rows = read_db('maps', use_cache=True)
        if isinstance(maps_rows, list):
            from .MapSeeder import MapConstruct
            CacheEngine._index_maps_in_memory(maps_rows)
            for m in maps_rows:
                if m.get('MapID'):
                    MapConstruct(m['MapID'], use_cache=True)
                if m.get('name'):
                    MapConstruct(m['name'], use_cache=True)

        CacheEngine._IS_PRELOADED = True
        print("[Database Cache] Preload database Peewee ke Memory RAM selesai 100%.")
    finally:
        CacheEngine._IS_PRELOADING = False


def setup_database():
    init_db()
    _ensure_seeded_once()
    preload_database()