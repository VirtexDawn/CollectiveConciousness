import os
import json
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

# Mapping nama domain/tabel ke Peewee Class
MODEL_REGISTRY = {
    'research': Research,
    'units': Units,
    'weapons': Weapons,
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
_IS_PRELOADED: bool = False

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
    else:
        _DB_CACHE.clear()
        _UNIT_CACHE.clear()
        _WEAPON_CACHE.clear()
        _IS_PRELOADED = False

def preload_database(force: bool = False):
    """
    Melakukan Preload seluruh record Peewee ke Memory RAM saat game startup.
    """
    global _IS_PRELOADED
    if _IS_PRELOADED and not force:
        return

    init_db()
    clear_cache()

    # Preload query domain utama ke RAM
    for domain in ['research', 'units', 'weapons', 'player', 'settings']:
        read_db(domain, use_cache=False)

    # Preload Unit & Weapon Constructs
    try:
        for u in Units.select():
            if u.unit_id:
                UnitConstruct(u.unit_id, use_cache=False)
            if u.name:
                UnitConstruct(u.name, use_cache=False)

        for w in Weapons.select():
            if w.ability_id:
                WeaponConstruct(w.ability_id, use_cache=False)
            if w.name:
                WeaponConstruct(w.name, use_cache=False)
    except Exception as e:
        print(f"[Database Cache Warning] Preloadconstruct error: {e}")

    _IS_PRELOADED = True
    print("[Database Cache] Preload database Peewee ke Memory RAM selesai 100%.")

# -----------------------------------------------------------------------------
# 4. DEDICATED SEEDER ENGINE PER DOMAIN
# -----------------------------------------------------------------------------

def init_db():
    if db.is_closed():
        db.connect()
    db.create_tables(list(MODEL_REGISTRY.values()), safe=True)

def seed_domain(domain_name: str, force: bool = False):
    init_db()
    dom_key = domain_name.lower()

    if not force and SeederLog.select().where(SeederLog.domain_name == dom_key).exists():
        return

    target_dir = os.path.join(SEEDER_DIR, domain_name)
    if not os.path.exists(target_dir):
        return

    model_cls = MODEL_REGISTRY.get(dom_key)
    if not model_cls:
        return

    with db.atomic():
        if dom_key == 'research':
            _seed_research(target_dir)
        elif dom_key == 'units':
            _seed_units(target_dir)
        elif dom_key == 'weapons':
            _seed_weapons(target_dir)
        elif dom_key == 'player':
            _seed_player(target_dir)
        elif dom_key == 'settings':
            _seed_settings(target_dir)

        SeederLog.get_or_create(domain_name=dom_key)

    clear_cache(dom_key)
    print(f"[Database] Domain '{domain_name}' seeded successfully into table '{model_cls._meta.table_name}'.")

def _seed_research(target_dir):
    nodes_cache = {}
    all_files = {}

    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                all_files[sub_domain] = json.load(f)

    # Pass 1: Node
    for sub_domain, items in all_files.items():
        for name, details in items.items():
            parent_name = details.pop('Parent', None) if isinstance(details, dict) else None
            unlocked = details.pop('Unlocked', False) if isinstance(details, dict) else False

            node, _ = Research.get_or_create(
                name=name,
                defaults={
                    'sub_domain': sub_domain,
                    'unlocked': unlocked,
                    'attributes': json.dumps(details)
                }
            )
            node.sub_domain = sub_domain
            node.unlocked = unlocked
            node.attributes = json.dumps(details)
            node.save()
            nodes_cache[name] = (node, parent_name)

    # Pass 2: Parent FK
    for name, (node, parent_name) in nodes_cache.items():
        if parent_name and parent_name in nodes_cache:
            node.parent = nodes_cache[parent_name][0]
        else:
            node.parent = None
        node.save()

def _seed_units(target_dir):
    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                content = json.load(f)
            
            for name, details in content.items():
                u_id = details.get('UnitID')
                Units.create(
                    sub_domain=sub_domain,
                    name=name,
                    unit_id=u_id,
                    attributes=json.dumps(details)
                )

def _seed_weapons(target_dir):
    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                content = json.load(f)

            for name, details in content.items():
                ab_id = details.get('AbilityID')
                Weapons.create(
                    sub_domain=sub_domain,
                    name=name,
                    ability_id=ab_id,
                    attributes=json.dumps(details)
                )

def _seed_player(target_dir):
    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                content = json.load(f)

            if isinstance(content, list):
                for idx, item in enumerate(content):
                    Player.create(
                        sub_domain=sub_domain,
                        name=f"{sub_domain}_{idx}",
                        attributes=json.dumps(item)
                    )
            elif isinstance(content, dict):
                Player.create(
                    sub_domain=sub_domain,
                    name=sub_domain,
                    attributes=json.dumps(content)
                )

def _seed_settings(target_dir):
    for file_name in os.listdir(target_dir):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            with open(os.path.join(target_dir, file_name), 'r', encoding='utf-8') as f:
                content = json.load(f)

            for k, v in content.items():
                Settings.create(
                    sub_domain=sub_domain,
                    key=k,
                    value=json.dumps(v)
                )

def setup_database():
    init_db()
    if os.path.exists(SEEDER_DIR):
        for folder_name in os.listdir(SEEDER_DIR):
            folder_path = os.path.join(SEEDER_DIR, folder_name)
            if os.path.isdir(folder_path):
                seed_domain(folder_name)

    # Otomatis Preload seluruh tabel & model ke Memory RAM setelah setup
    preload_database()

# -----------------------------------------------------------------------------
# 5. UNIFIED READ & WRITE API (Multi-Table Aware with Fast RAM Caching)
# -----------------------------------------------------------------------------

def read_db(domain: str, *args, **kwargs):
    use_cache = kwargs.pop('use_cache', True)
    
    # Generate Cache Key dari parameter query
    kwargs_key = tuple(sorted(kwargs.items()))
    cache_key = f"{domain.lower()}:{args}:{kwargs_key}"

    if use_cache and cache_key in _DB_CACHE:
        return _DB_CACHE[cache_key]

    init_db()
    model = MODEL_REGISTRY.get(domain.lower())
    if not model:
        raise ValueError(f"Domain '{domain}' tidak terdaftar di database.")

    # --- Skenario Settings ---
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

    # --- Skenario Research, Units, Weapons, Player ---
    query = model.select()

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
            if hasattr(row, 'unlocked'):
                data['unlocked'] = row.unlocked
            if hasattr(row, 'parent'):
                data['parent'] = row.parent.name if row.parent else None
            results.append(data)

    if len(results) == 1 and ('name' in kwargs or 'unit_id' in kwargs or 'ability_id' in kwargs):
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
# 6. DEDICATED CONSTRUCTORS (Unit & Weapon with RAM Caching)
# -----------------------------------------------------------------------------

def WeaponConstruct(weapon_name_or_id, use_cache: bool = True):
    if use_cache and weapon_name_or_id in _WEAPON_CACHE:
        return _WEAPON_CACHE[weapon_name_or_id]

    init_db()
    if isinstance(weapon_name_or_id, int):
        weapon_data = read_db('weapons', ability_id=weapon_name_or_id, use_cache=use_cache)
    else:
        weapon_data = read_db('weapons', name=weapon_name_or_id, use_cache=use_cache)

    if not weapon_data:
        res = None
    else:
        res = weapon_data[0] if isinstance(weapon_data, list) and weapon_data else weapon_data

    if use_cache and res:
        _WEAPON_CACHE[weapon_name_or_id] = res

    return res


def UnitConstruct(unit_name_or_id, use_cache: bool = True):
    if use_cache and unit_name_or_id in _UNIT_CACHE:
        return _UNIT_CACHE[unit_name_or_id]

    init_db()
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
    stats = constructor.get('Stats', {})
    ability_ids = stats.get('AbilityIDs', [])

    abilities_data = []
    for ab_id in ability_ids:
        w = WeaponConstruct(ab_id, use_cache=use_cache)
        if w:
            abilities_data.append(w)

    constructor['Abilities'] = abilities_data

    if use_cache:
        _UNIT_CACHE[unit_name_or_id] = constructor

    return constructor


def get_unit_constructor(unit_id: int):
    """Alias backward compatibility."""
    return UnitConstruct(unit_id)