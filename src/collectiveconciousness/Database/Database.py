import os
import json
import hashlib
from typing import Optional, Dict, Any, Union, List
from peewee import SqliteDatabase, Model, CharField, IntegerField, BooleanField, ForeignKeyField, TextField

# -----------------------------------------------------------------------------
# 1. Path Config & Database Setup
# -----------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'database.db')
SEEDER_DIR = os.path.join(BASE_DIR, 'Seeder')

db = SqliteDatabase(DB_PATH)


class BaseModel(Model):
    class Meta:
        database = db


# -----------------------------------------------------------------------------
# 2. DEDICATED DOMAIN MODELS (Tabel Masing-Masing)
# -----------------------------------------------------------------------------

class Research(BaseModel):
    sub_domain = CharField(index=True)
    name = CharField(unique=True, index=True)
    parent = ForeignKeyField('self', null=True, backref='children', on_delete='SET NULL')
    unlocked = BooleanField(default=False)
    attributes = TextField(default='{}')


class Units(BaseModel):
    sub_domain = CharField(index=True)
    name = CharField(unique=True, index=True)
    unit_id = IntegerField(null=True, index=True)
    attributes = TextField(default='{}')


class Weapons(BaseModel):
    sub_domain = CharField(index=True)
    name = CharField(index=True)
    ability_id = IntegerField(null=True, index=True)
    attributes = TextField(default='{}')


class Traits(BaseModel):
    sub_domain = CharField(index=True)
    name = CharField(unique=True, index=True)
    description = TextField(default='')


class Player(BaseModel):
    sub_domain = CharField(index=True)
    name = CharField(index=True)
    attributes = TextField(default='{}')


class Settings(BaseModel):
    sub_domain = CharField(index=True)
    key = CharField(index=True)
    value = TextField(null=True)


class SeederLog(BaseModel):
    domain_name = CharField(unique=True)
    content_hash = CharField(default='')


MODEL_REGISTRY = {
    'research': Research,
    'units': Units,
    'weapons': Weapons,
    'traits': Traits,
    'player': Player,
    'settings': Settings,
    'seeder_log': SeederLog
}

# -----------------------------------------------------------------------------
# 3. IN-MEMORY CACHE ENGINE (Pencegah Lag 60 FPS)
# -----------------------------------------------------------------------------
_DB_CACHE: Dict[str, Any] = {}
_UNIT_CACHE: Dict[Union[int, str], Any] = {}
_WEAPON_CACHE: Dict[Union[int, str], Any] = {}
_TRAIT_CACHE: Dict[str, Any] = {}
_IS_PRELOADED: bool = False
_AUTO_SEED_CHECKED: bool = False


def clear_cache(domain: Optional[str] = None):
    """API publik untuk mengosongkan / meng-invalidate cache RAM."""
    global _IS_PRELOADED
    if domain:
        dom_key = domain.lower()
        keys_to_del = [k for k in _DB_CACHE if k.startswith(f"{dom_key}:")]
        for k in keys_to_del:
            del _DB_CACHE[k]
        if dom_key == 'units':
            _UNIT_CACHE.clear()
        elif dom_key == 'weapons':
            _WEAPON_CACHE.clear()
        elif dom_key == 'traits':
            _TRAIT_CACHE.clear()
    else:
        _DB_CACHE.clear()
        _UNIT_CACHE.clear()
        _WEAPON_CACHE.clear()
        _TRAIT_CACHE.clear()
        _IS_PRELOADED = False


def preload_database(force: bool = False):
    """Melakukan Preload seluruh record Peewee ke Memory RAM saat game startup."""
    global _IS_PRELOADED
    if _IS_PRELOADED and not force:
        return

    init_db()
    clear_cache()

    for domain in ['research', 'units', 'weapons', 'traits', 'player', 'settings']:
        read_db(domain, use_cache=False)

    try:
        for t in Traits.select():
            if t.name:
                TraitConstruct(t.name, use_cache=False)

        for w in Weapons.select():
            if w.ability_id:
                WeaponConstruct(w.ability_id, use_cache=False)
            if w.name:
                WeaponConstruct(w.name, use_cache=False)

        for u in Units.select():
            if u.unit_id:
                UnitConstruct(u.unit_id, use_cache=False)
            if u.name:
                UnitConstruct(u.name, use_cache=False)
    except Exception as e:
        print(f"[Database Cache Warning] Preload construct error: {e}")

    _IS_PRELOADED = True
    print("[Database Cache] Preload database Peewee ke Memory RAM selesai 100%.")


# -----------------------------------------------------------------------------
# 4. DEDICATED SEEDER ENGINE PER DOMAIN (AUTO-SYNC ON JSON CHANGE)
# -----------------------------------------------------------------------------

def _ensure_seeder_log_schema():
    """Migrasi ringan agar kolom content_hash tersedia pada database.db lama."""
    try:
        cols = [col.name for col in db.get_columns('seederlog')]
        if 'content_hash' not in cols:
            db.execute_sql("ALTER TABLE seederlog ADD COLUMN content_hash VARCHAR(255) DEFAULT ''")
    except Exception:
        pass


def init_db():
    if db.is_closed():
        db.connect()
    db.create_tables(list(MODEL_REGISTRY.values()), safe=True)
    _ensure_seeder_log_schema()


def _ensure_seeded_once():
    """Memastikan seeder otomatis tersinkronisasi jika JSON berubah atau DB masih kosong."""
    global _AUTO_SEED_CHECKED
    if _AUTO_SEED_CHECKED:
        return
    _AUTO_SEED_CHECKED = True
    if os.path.exists(SEEDER_DIR):
        for folder_name in os.listdir(SEEDER_DIR):
            folder_path = os.path.join(SEEDER_DIR, folder_name)
            if os.path.isdir(folder_path):
                seed_domain(folder_name)


def _compute_folder_hash(target_dir: str) -> str:
    """Menghitung hash gabungan seluruh file JSON di dalam folder Seeder domain."""
    hasher = hashlib.sha256()
    if not os.path.exists(target_dir):
        return ""

    for file_name in sorted(os.listdir(target_dir)):
        if file_name.endswith('.json'):
            file_path = os.path.join(target_dir, file_name)
            hasher.update(file_name.encode('utf-8'))
            try:
                with open(file_path, 'rb') as f:
                    hasher.update(f.read())
            except Exception:
                pass
    return hasher.hexdigest()


def seed_domain(domain_name: str, force: bool = False):
    init_db()
    dom_key = domain_name.lower()

    target_dir = os.path.join(SEEDER_DIR, domain_name)
    if not os.path.exists(target_dir):
        return

    model_cls = MODEL_REGISTRY.get(dom_key)
    if not model_cls:
        return

    current_hash = _compute_folder_hash(target_dir)
    log_entry = SeederLog.get_or_none(SeederLog.domain_name == dom_key)

    if not force and log_entry is not None:
        if dom_key == 'player':
            return
        if log_entry.content_hash == current_hash:
            return

    with db.atomic():
        if dom_key == 'research':
            _seed_research(target_dir)
        elif dom_key == 'units':
            _seed_units(target_dir)
        elif dom_key == 'weapons':
            _seed_weapons(target_dir)
        elif dom_key == 'traits':
            _seed_traits(target_dir)
        elif dom_key == 'player':
            _seed_player(target_dir)
        elif dom_key == 'settings':
            _seed_settings(target_dir)

        if log_entry:
            log_entry.content_hash = current_hash
            log_entry.save()
        else:
            SeederLog.create(domain_name=dom_key, content_hash=current_hash)

    clear_cache(dom_key)
    if dom_key in ('weapons', 'traits'):
        clear_cache('units')
    print(f"[Database] Domain '{domain_name}' synced into table '{model_cls._meta.table_name}'.")


def _seed_research(target_dir):
    nodes_cache = {}
    all_files = {}
    active_names = set()

    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                all_files[sub_domain] = json.load(f)

    for sub_domain, items in all_files.items():
        if not isinstance(items, dict):
            continue
        for name, details in items.items():
            active_names.add(name)
            details_copy = dict(details) if isinstance(details, dict) else {}
            parent_name = details_copy.pop('Parent', None)
            unlocked = bool(details_copy.pop('Unlocked', False))

            node, _ = Research.get_or_create(
                name=name,
                defaults={
                    'sub_domain': sub_domain,
                    'unlocked': unlocked,
                    'attributes': json.dumps(details_copy)
                }
            )
            node.sub_domain = sub_domain
            node.unlocked = unlocked
            node.attributes = json.dumps(details_copy)
            node.save()
            nodes_cache[name] = (node, parent_name)

    for name, (node, parent_name) in nodes_cache.items():
        if parent_name and parent_name in nodes_cache:
            node.parent = nodes_cache[parent_name][0]
        else:
            node.parent = None
        node.save()

    if active_names:
        Research.delete().where(~(Research.name << list(active_names))).execute()


def _seed_units(target_dir):
    """Upsert unit dari JSON Seeder beserta field Portrait, Stats, UnitID."""
    active_names = set()

    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                content = json.load(f)

            if not isinstance(content, dict):
                continue

            for key_name, details in content.items():
                if not isinstance(details, dict):
                    continue
                unit_name = details.get('Name') or key_name
                active_names.add(unit_name)
                u_id = details.get('UnitID')

                # Pastikan Portrait tersimpan konsisten di attributes
                attr_payload = dict(details)
                attr_payload.setdefault('Name', unit_name)
                attr_payload.setdefault('Portrait', '')

                row, created = Units.get_or_create(
                    name=unit_name,
                    defaults={
                        'sub_domain': sub_domain,
                        'unit_id': u_id,
                        'attributes': json.dumps(attr_payload)
                    }
                )
                if not created:
                    row.sub_domain = sub_domain
                    row.unit_id = u_id
                    row.attributes = json.dumps(attr_payload)
                    row.save()

    if active_names:
        Units.delete().where(~(Units.name << list(active_names))).execute()


def _seed_weapons(target_dir):
    """Upsert weapon/ability dari JSON Seeder agar aman saat file dimodifikasi."""
    active_pairs = set()

    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                content = json.load(f)

            if not isinstance(content, dict):
                continue

            for name, details in content.items():
                if not isinstance(details, dict):
                    continue
                active_pairs.add((sub_domain, name))
                ab_id = details.get('AbilityID')
                row, created = Weapons.get_or_create(
                    sub_domain=sub_domain,
                    name=name,
                    defaults={
                        'ability_id': ab_id,
                        'attributes': json.dumps(details)
                    }
                )
                if not created:
                    row.ability_id = ab_id
                    row.attributes = json.dumps(details)
                    row.save()

    if active_pairs:
        for row in Weapons.select():
            if (row.sub_domain, row.name) not in active_pairs:
                row.delete_instance()


def _seed_traits(target_dir):
    """Upsert definisi Trait & Passive dari Seeder/Traits/*.json."""
    active_names = set()

    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                content = json.load(f)

            if not isinstance(content, dict):
                continue

            for trait_name, desc in content.items():
                active_names.add(trait_name)
                desc_str = str(desc) if desc is not None else ""
                row, created = Traits.get_or_create(
                    name=trait_name,
                    defaults={
                        'sub_domain': sub_domain,
                        'description': desc_str
                    }
                )
                if not created:
                    row.sub_domain = sub_domain
                    row.description = desc_str
                    row.save()

    if active_names:
        Traits.delete().where(~(Traits.name << list(active_names))).execute()


def _seed_player(target_dir):
    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                content = json.load(f)

            if isinstance(content, list):
                for idx, item in enumerate(content):
                    p_name = f"{sub_domain}_{idx}"
                    row, created = Player.get_or_create(
                        sub_domain=sub_domain,
                        name=p_name,
                        defaults={'attributes': json.dumps(item)}
                    )
                    if not created:
                        row.attributes = json.dumps(item)
                        row.save()
            elif isinstance(content, dict):
                row, created = Player.get_or_create(
                    sub_domain=sub_domain,
                    name=sub_domain,
                    defaults={'attributes': json.dumps(content)}
                )
                if not created:
                    row.attributes = json.dumps(content)
                    row.save()


def _seed_settings(target_dir):
    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                content = json.load(f)

            for k, v in content.items():
                row, created = Settings.get_or_create(
                    sub_domain=sub_domain,
                    key=k,
                    defaults={'value': json.dumps(v)}
                )
                if not created:
                    row.value = json.dumps(v)
                    row.save()


def setup_database():
    init_db()
    _ensure_seeded_once()
    preload_database()


# -----------------------------------------------------------------------------
# 5. UNIFIED READ & WRITE API (Multi-Table Aware with Fast RAM Caching)
# -----------------------------------------------------------------------------

def read_db(domain: str, *args, **kwargs):
    use_cache = kwargs.pop('use_cache', True)
    kwargs_key = tuple(sorted(kwargs.items()))
    cache_key = f"{domain.lower()}:{args}:{kwargs_key}"

    if use_cache and cache_key in _DB_CACHE:
        return _DB_CACHE[cache_key]

    init_db()
    _ensure_seeded_once()

    model = MODEL_REGISTRY.get(domain.lower())
    if not model:
        raise ValueError(f"Domain '{domain}' tidak terdaftar di database.")

    if model == Settings:
        query = Settings.select().where(Settings.sub_domain == kwargs.get('sub_domain')) if 'sub_domain' in kwargs else Settings.select()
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
                _DB_CACHE[cache_key] = res
            return res

        if use_cache:
            _DB_CACHE[cache_key] = results
        return results

    if model == Traits:
        query = Traits.select()
        had_name = 'name' in kwargs
        if 'sub_domain' in kwargs:
            query = query.where(Traits.sub_domain == kwargs.pop('sub_domain'))
        if 'name' in kwargs:
            query = query.where(Traits.name == kwargs.pop('name'))

        results = [
            {
                "id": row.id,
                "sub_domain": row.sub_domain,
                "name": row.name,
                "description": row.description,
            }
            for row in query
        ]
        final_res = results[0] if (len(results) == 1 and had_name) else results
        if use_cache:
            _DB_CACHE[cache_key] = final_res
        return final_res

    query = model.select()
    had_unique_lookup = any(k in kwargs for k in ('name', 'unit_id', 'ability_id'))

    if 'sub_domain' in kwargs:
        query = query.where(model.sub_domain == kwargs.pop('sub_domain'))
    if 'name' in kwargs:
        query = query.where(model.name == kwargs.pop('name'))
    if 'unit_id' in kwargs and hasattr(model, 'unit_id'):
        query = query.where(model.unit_id == kwargs.pop('unit_id'))
    if 'ability_id' in kwargs and hasattr(model, 'ability_id'):
        query = query.where(model.ability_id == kwargs.pop('ability_id'))
    if 'unlocked' in kwargs and hasattr(model, 'unlocked'):
        query = query.where(model.unlocked == kwargs.pop('unlocked'))

    results = []
    for row in query:
        attr = json.loads(row.attributes) if hasattr(row, 'attributes') and row.attributes else {}
        match = all(attr.get(k) == v for k, v in kwargs.items())
        if match:
            data = {
                "id": row.id,
                "sub_domain": row.sub_domain,
                "name": getattr(row, 'name', None),
                **attr
            }
            if hasattr(row, 'unit_id'):
                data.setdefault('UnitID', row.unit_id)
            if hasattr(row, 'ability_id'):
                data.setdefault('AbilityID', row.ability_id)
            if hasattr(row, 'unlocked'):
                data['unlocked'] = row.unlocked
            if hasattr(row, 'parent'):
                data['parent'] = row.parent.name if row.parent else None
            results.append(data)

    if len(results) == 1 and had_unique_lookup:
        final_res = results[0]
    else:
        final_res = results

    if use_cache:
        _DB_CACHE[cache_key] = final_res

    return final_res


def write_db(domain: str, *args, **kwargs):
    init_db()
    dom_key = domain.lower()
    model = MODEL_REGISTRY.get(dom_key)
    if not model:
        return False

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
    else:
        name = kwargs.pop('name', None)
        if not name:
            return False

        row = model.get_or_none(model.name == name)
        if not row:
            return False

        if hasattr(row, 'unlocked') and 'unlocked' in kwargs:
            row.unlocked = kwargs.pop('unlocked')

        if hasattr(row, 'parent') and 'parent' in kwargs:
            p_name = kwargs.pop('parent')
            if p_name is None:
                row.parent = None
            else:
                p_node = model.get_or_none(model.name == p_name)
                if p_node:
                    row.parent = p_node

        if hasattr(row, 'attributes'):
            current_attr = json.loads(row.attributes) if row.attributes else {}
            current_attr.update(kwargs)
            row.attributes = json.dumps(current_attr)

        row.save()
        success = True

    if success:
        clear_cache(dom_key)

    return success


# -----------------------------------------------------------------------------
# 6. DEDICATED CONSTRUCTORS (Trait, Weapon, & Unit with RAM Caching)
# -----------------------------------------------------------------------------

def TraitConstruct(raw_trait: str, use_cache: bool = True) -> Optional[Dict[str, Any]]:
    """
    Menguraikan kode trait seperti 'Resistance-15' atau 'Target-Frontline'
    dan mengisi placeholder [X] / [Y] dari tabel Traits.
    """
    if not raw_trait or not isinstance(raw_trait, str):
        return None

    clean_raw = raw_trait.strip()
    if use_cache and clean_raw in _TRAIT_CACHE:
        return _TRAIT_CACHE[clean_raw]

    init_db()
    _ensure_seeded_once()

    # Cek kecocokan persis terlebih dahulu (misal 'Target-Frontline' jika ada di Targetting.json)
    exact_row = read_db('traits', name=clean_raw, use_cache=use_cache)
    if isinstance(exact_row, dict) and exact_row.get('description'):
        res = {
            "raw": clean_raw,
            "name": exact_row["name"],
            "sub_domain": exact_row.get("sub_domain", "General"),
            "params": [],
            "description": exact_row["description"],
        }
        if use_cache:
            _TRAIT_CACHE[clean_raw] = res
        return res

    parts = clean_raw.split("-")
    base_name = parts[0].strip()
    params = [p.strip() for p in parts[1:] if p.strip()]

    trait_row = read_db('traits', name=base_name, use_cache=use_cache)
    if isinstance(trait_row, list):
        trait_row = trait_row[0] if trait_row else None

    if not isinstance(trait_row, dict):
        res = {
            "raw": clean_raw,
            "name": base_name,
            "sub_domain": "General",
            "params": params,
            "description": "",
        }
    else:
        desc = str(trait_row.get("description", ""))
        if len(params) >= 1:
            desc = desc.replace("[X]", params[0])
        if len(params) >= 2:
            desc = desc.replace("[Y]", params[1])
        if len(params) >= 3:
            desc = desc.replace("[Z]", params[2])

        res = {
            "raw": clean_raw,
            "name": trait_row.get("name", base_name),
            "sub_domain": trait_row.get("sub_domain", "General"),
            "params": params,
            "description": desc,
        }

    if use_cache:
        _TRAIT_CACHE[clean_raw] = res
    return res


def WeaponConstruct(weapon_name_or_id, use_cache: bool = True):
    if use_cache and weapon_name_or_id in _WEAPON_CACHE:
        return _WEAPON_CACHE[weapon_name_or_id]

    init_db()
    _ensure_seeded_once()

    if isinstance(weapon_name_or_id, int):
        weapon_data = read_db('weapons', ability_id=weapon_name_or_id, use_cache=use_cache)
    else:
        weapon_data = read_db('weapons', name=weapon_name_or_id, use_cache=use_cache)

    if not weapon_data:
        res = None
    else:
        base = weapon_data[0] if isinstance(weapon_data, list) and weapon_data else weapon_data
        res = dict(base)
        raw_traits = res.get("Trait")
        if isinstance(raw_traits, list):
            res["TraitDetails"] = [
                td for td in (TraitConstruct(t, use_cache=use_cache) for t in raw_traits) if td
            ]

    if use_cache and res:
        _WEAPON_CACHE[weapon_name_or_id] = res

    return res


def UnitConstruct(unit_name_or_id, use_cache: bool = True):
    if use_cache and unit_name_or_id in _UNIT_CACHE:
        return _UNIT_CACHE[unit_name_or_id]

    init_db()
    _ensure_seeded_once()

    if isinstance(unit_name_or_id, int):
        unit_data = read_db('units', unit_id=unit_name_or_id, use_cache=use_cache)
    else:
        unit_data = read_db('units', name=unit_name_or_id, use_cache=use_cache)

    if not unit_data:
        return None

    if isinstance(unit_data, list):
        if not unit_data:
            return None
        unit_data = unit_data[0]

    constructor = dict(unit_data)
    constructor.setdefault("Name", constructor.get("name", "Unit"))
    constructor.setdefault("Portrait", "")

    stats = constructor.get('Stats', {}) if isinstance(constructor.get('Stats'), dict) else {}
    ability_ids = stats.get('AbilityIDs', [])

    abilities_data = []
    for ab_id in ability_ids:
        w = WeaponConstruct(ab_id, use_cache=use_cache)
        if w:
            abilities_data.append(w)
    constructor['Abilities'] = abilities_data

    passives_list = stats.get('Passives', [])
    if isinstance(passives_list, list):
        constructor['PassivesDetails'] = [
            td for td in (TraitConstruct(p, use_cache=use_cache) for p in passives_list) if td
        ]

    if use_cache:
        _UNIT_CACHE[unit_name_or_id] = constructor

    return constructor


def get_unit_constructor(unit_id: int):
    """Alias backward compatibility."""
    return UnitConstruct(unit_id)