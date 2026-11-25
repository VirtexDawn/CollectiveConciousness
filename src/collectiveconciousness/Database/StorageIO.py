import copy
import json
from .Models import (
    Traits,
    Settings,
    Music,
    SFX,
    Portraits,
    Maps,
    MODEL_REGISTRY,
)
from . import CacheEngine
from .Seeder import init_db, _ensure_seeded_once
from .PortraitScanner import _refresh_portraits_if_dirty
from .SaveSlots import get_active_save_slot, get_data_editor


def read_db(domain: str, *args, **kwargs):
    use_cache = kwargs.pop('use_cache', True)
    check_fs = kwargs.pop('check_fs', True)
    dom_lower = domain.lower()

    init_db()
    _ensure_seeded_once()

    if dom_lower == 'portraits' and check_fs:
        _refresh_portraits_if_dirty()

    # Bridge backward-compatible read_db("player", sub_domain="Profile") ke Active Save Slot
    if dom_lower == 'player' and kwargs.get('sub_domain') == 'Profile' and len(kwargs) == 1 and not args:
        active_slot = get_active_save_slot()
        currencies = active_slot.get('Currencies', {})
        stats = active_slot.get('Statistics', {})
        return {
            "sub_domain": "Profile",
            "name": active_slot.get("Name", "Save Slot 1"),
            "Name": active_slot.get("Name", "Save Slot 1"),
            "DateOfCreation": active_slot.get("DateOfCreation", "00/00/0000"),
            "Blueprint": currencies.get("Blueprint", 0),
            "Diamond": currencies.get("Diamond", 0),
            "Cash": currencies.get("Cash", 0),
            "Currencies": dict(currencies),
            "Progression": copy.deepcopy(active_slot.get("Progression", {})),
            "Statistics": dict(stats),
            "ActiveSlotIndex": active_slot.get("slot_index", 1),
        }

    kwargs_key = tuple(sorted(kwargs.items()))
    cache_key = f"{dom_lower}:{args}:{kwargs_key}"

    if use_cache and cache_key in CacheEngine._DB_CACHE:
        return CacheEngine._DB_CACHE[cache_key]

    model = MODEL_REGISTRY.get(dom_lower)
    if not model:
        raise ValueError(f"Domain '{domain}' tidak terdaftar di database.")

    if model == Settings:
        query = (
            Settings.select().where(Settings.sub_domain == kwargs.get('sub_domain'))
            if 'sub_domain' in kwargs
            else Settings.select()
        )
        if 'key' in kwargs:
            query = query.where(Settings.key == kwargs['key'])

        results = {}
        for row in query:
            try:
                results[row.key] = json.loads(row.value)
            except (json.JSONDecodeError, TypeError):
                results[row.key] = row.value

        if 'key' in kwargs and len(results) == 1:
            res = results.get(kwargs['key'])
            if use_cache:
                CacheEngine._DB_CACHE[cache_key] = res
            return res

        if use_cache:
            CacheEngine._DB_CACHE[cache_key] = results
        return results

    if model == Traits:
        query = Traits.select()
        had_unique = any(k in kwargs for k in ('name', 'trait_id', 'key_name'))
        if 'sub_domain' in kwargs:
            query = query.where(Traits.sub_domain == kwargs.pop('sub_domain'))
        if 'name' in kwargs:
            query = query.where(Traits.name == kwargs.pop('name'))
        if 'trait_id' in kwargs:
            query = query.where(Traits.trait_id == kwargs.pop('trait_id'))
        if 'key_name' in kwargs:
            query = query.where(Traits.key_name == kwargs.pop('key_name'))

        results = []
        for row in query:
            attr = json.loads(row.attributes) if row.attributes else {}
            data = {
                "id": row.id,
                "sub_domain": row.sub_domain,
                "key_name": row.key_name,
                "name": row.name,
                "TraitID": row.trait_id,
                "description": row.description,
                **attr,
            }
            results.append(data)

        final_res = results[0] if (len(results) == 1 and had_unique) else results
        if use_cache:
            CacheEngine._DB_CACHE[cache_key] = final_res
        return final_res

    if model == Music:
        query = Music.select()
        had_unique = any(k in kwargs for k in ('name', 'title'))
        if 'sub_domain' in kwargs:
            query = query.where(Music.sub_domain == kwargs.pop('sub_domain'))
        if 'key_name' in kwargs:
            query = query.where(Music.key_name == kwargs.pop('key_name'))
        if 'name' in kwargs:
            query = query.where(Music.name == kwargs.pop('name'))
        if 'title' in kwargs:
            query = query.where(Music.title == kwargs.pop('title'))

        results = []
        for row in query:
            attr = json.loads(row.attributes) if row.attributes else {}
            data = {
                "id": row.id,
                "sub_domain": row.sub_domain,
                "key_name": row.key_name,
                "name": row.name,
                "Name": row.title,
                "title": row.title,
                "Source": row.source,
                "source": row.source,
                "Url": row.url,
                "url": row.url,
                **attr,
            }
            results.append(data)

        final_res = results[0] if (len(results) == 1 and had_unique) else results
        if use_cache:
            CacheEngine._DB_CACHE[cache_key] = final_res
        return final_res

    if model == SFX:
        query = SFX.select()
        had_unique = 'name' in kwargs
        if 'sub_domain' in kwargs:
            query = query.where(SFX.sub_domain == kwargs.pop('sub_domain'))
        if 'key_name' in kwargs:
            query = query.where(SFX.key_name == kwargs.pop('key_name'))
        if 'name' in kwargs:
            query = query.where(SFX.name == kwargs.pop('name'))

        results = []
        for row in query:
            attr = json.loads(row.attributes) if row.attributes else {}
            data = {
                "id": row.id,
                "sub_domain": row.sub_domain,
                "key_name": row.key_name,
                "name": row.name,
                "Url": row.url,
                "url": row.url,
                **attr,
            }
            results.append(data)

        final_res = results[0] if (len(results) == 1 and had_unique) else results
        if use_cache:
            CacheEngine._DB_CACHE[cache_key] = final_res
        return final_res

    if model == Portraits:
        query = Portraits.select()
        had_unique = any(k in kwargs for k in ('key_name', 'name', 'unit_id', 'unit_name'))
        if 'sub_domain' in kwargs:
            query = query.where(Portraits.sub_domain == kwargs.pop('sub_domain'))
        if 'key_name' in kwargs:
            query = query.where(Portraits.key_name == kwargs.pop('key_name'))
        if 'name' in kwargs:
            query = query.where(Portraits.name == kwargs.pop('name'))
        if 'unit_id' in kwargs:
            query = query.where(Portraits.unit_id == kwargs.pop('unit_id'))
        if 'unit_name' in kwargs:
            query = query.where(Portraits.unit_name == kwargs.pop('unit_name'))

        results = []
        for row in query:
            attr = json.loads(row.attributes) if row.attributes else {}
            files_list = json.loads(row.files) if row.files else []
            data = {
                "id": row.id,
                "sub_domain": row.sub_domain,
                "key_name": row.key_name,
                "name": row.name or row.key_name,
                "unit_name": row.unit_name,
                "unit_id": row.unit_id,
                "UnitID": row.unit_id,
                "folder_path": row.folder_path,
                "primary_file": row.primary_file,
                "Portrait": row.primary_file,
                "files": files_list,
                "dir_signature": row.dir_signature,
                **attr,
            }
            results.append(data)

        final_res = results[0] if (len(results) == 1 and had_unique) else results
        if use_cache:
            CacheEngine._DB_CACHE[cache_key] = final_res
        return final_res

    query = model.select()
    if model == Maps and 'key' in kwargs and 'name' not in kwargs:
        kwargs['name'] = kwargs.pop('key')

    had_unique_lookup = any(k in kwargs for k in ('name', 'unit_id', 'ability_id', 'map_id', 'key_name'))

    if 'sub_domain' in kwargs:
        query = query.where(model.sub_domain == kwargs.pop('sub_domain'))
    if 'name' in kwargs:
        query = query.where(model.name == kwargs.pop('name'))
    if 'key_name' in kwargs and hasattr(model, 'key_name'):
        query = query.where(model.key_name == kwargs.pop('key_name'))
    if 'unit_id' in kwargs and hasattr(model, 'unit_id'):
        query = query.where(model.unit_id == kwargs.pop('unit_id'))
    if 'ability_id' in kwargs and hasattr(model, 'ability_id'):
        query = query.where(model.ability_id == kwargs.pop('ability_id'))
    if 'map_id' in kwargs and hasattr(model, 'map_id'):
        query = query.where(model.map_id == kwargs.pop('map_id'))

    results = []
    for row in query:
        attr = json.loads(row.attributes) if hasattr(row, 'attributes') and row.attributes else {}
        match = all(attr.get(k) == v for k, v in kwargs.items())
        if match:
            data = {
                "id": row.id,
                "sub_domain": row.sub_domain,
                "name": getattr(row, 'name', None),
                **attr,
            }
            if hasattr(row, 'key_name'):
                data.setdefault('key_name', row.key_name)
            if hasattr(row, 'unit_id'):
                data.setdefault('UnitID', row.unit_id)
            if hasattr(row, 'ability_id'):
                data.setdefault('AbilityID', row.ability_id)
            if hasattr(row, 'map_id'):
                data.setdefault('MapID', row.map_id)
            results.append(data)

    final_res = results[0] if (len(results) == 1 and had_unique_lookup) else results

    if use_cache:
        CacheEngine._DB_CACHE[cache_key] = final_res

    return final_res


def write_db(domain: str, *args, **kwargs):
    init_db()
    dom_key = domain.lower()
    model = MODEL_REGISTRY.get(dom_key)
    if not model:
        return False

    # Bridge backward-compatible write_db("player", name="Profile", Cash=..., Diamond=..., Blueprint=...)
    if dom_key == 'player' and kwargs.get('name') == 'Profile':
        kwargs.pop('name', None)
        editor = get_data_editor()
        any_ok = False
        for k, v in kwargs.items():
            if k in ('Cash', 'Diamond', 'Blueprint'):
                any_ok = editor.edit_data(f"Currencies.{k}", v) or any_ok
            elif k == 'Name':
                any_ok = editor.edit_data("Name", v) or any_ok
            else:
                any_ok = editor.edit_data(k, v) or any_ok
        return any_ok

    success = False
    if model == Settings:
        sub_domain = kwargs.pop('sub_domain', 'Game')
        key = kwargs.pop('key', None)
        if not key and kwargs:
            key, val = list(kwargs.items())[0]
        else:
            val = kwargs.pop('value', None)

        row, _ = Settings.get_or_create(sub_domain=sub_domain, key=key)
        row.value = json.dumps(val)
        row.save()
        success = True

    elif model == Maps:
        target_key = str(kwargs.pop('key', None) or kwargs.pop('name', '')).strip().replace('\\', '/')
        payload = kwargs.pop('value', None)
        if not target_key or not isinstance(payload, dict):
            return False

        info = payload.get('Information') if isinstance(payload.get('Information'), dict) else {}
        parts = target_key.split('/', 1)
        sub_domain = str(info.get('Category') or (parts[0] if len(parts) > 1 else 'Combat')).strip()
        key_name = str(info.get('MapKey') or (parts[-1] if parts[-1] else target_key)).strip()
        raw_mid = info.get('MapID') if info.get('MapID') is not None else payload.get('MapID')
        map_id = int(raw_mid) if isinstance(raw_mid, (int, str)) and str(raw_mid).isdigit() else None
        attr_str = json.dumps(payload)

        row, created = Maps.get_or_create(
            name=target_key,
            defaults={
                'sub_domain': sub_domain,
                'key_name': key_name,
                'map_id': map_id,
                'attributes': attr_str,
            }
        )
        if not created:
            row.sub_domain = sub_domain
            row.key_name = key_name
            row.map_id = map_id
            row.attributes = attr_str
            row.save()
        success = True
        
    else:
        name = kwargs.pop('name', None)
        if not name:
            return False

        row = model.get_or_none(model.name == name)
        if not row:
            return False

        if hasattr(row, 'attributes'):
            current_attr = json.loads(row.attributes) if row.attributes else {}
            current_attr.update(kwargs)
            row.attributes = json.dumps(current_attr)

        row.save()
        success = True

    if success:
        CacheEngine.clear_cache(dom_key)

    return success


CacheEngine.register_lifecycle_hooks(read_fn=read_db)