import os
import re
import sys
import time
import copy
import json
import hashlib
from datetime import datetime
from typing import Optional, Dict, Any, Union, List, Tuple, Callable
from peewee import (
    SqliteDatabase,
    Model,
    CharField,
    IntegerField,
    TextField,
)

# -----------------------------------------------------------------------------
# 1. Path Config, Schema Version & SQLite Performance Pragmas
# -----------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PACKAGE_DIR = os.path.dirname(BASE_DIR)                 # .../src/collectiveconciousness
PROJECT_ROOT = os.path.dirname(os.path.dirname(PACKAGE_DIR))
FACTORIES_DIR = os.path.join(PACKAGE_DIR, 'Factories')
ASSETS_DIR = os.path.join(PACKAGE_DIR, 'Assets')

DB_PATH = os.path.join(BASE_DIR, 'database.db')
SEEDER_DIR = os.path.join(BASE_DIR, 'Seeder')
MUSIC_INDEX_PATH = os.path.join(ASSETS_DIR, 'Music', 'index.json')
SFX_INDEX_PATH = os.path.join(ASSETS_DIR, 'SFX', 'index.json')
PORTRAIT_ASSETS_DIR = os.path.join(ASSETS_DIR, 'Portrait')
SAVE_TEMPLATE_PATH = os.path.join(SEEDER_DIR, 'Player', 'SaveTemplate.json')
SCHEMA_VERSION = "2.4.0"
MAX_SAVE_SLOTS = 10

SUPPORTED_IMAGE_EXTS: Tuple[str, ...] = ('.png', '.webp', '.jpg', '.jpeg', '.bmp')
PORTRAIT_PRIMARY_NAMES: Tuple[str, ...] = ('portrait',)

db = SqliteDatabase(
    DB_PATH,
    pragmas={
        'journal_mode': 'wal',
        'cache_size': -16000,  # 16 MB page cache
        'foreign_keys': 1,
        'ignore_check_constraints': 0,
        'synchronous': 'NORMAL',
        'temp_store': 'MEMORY',
    }
)

_PLACEHOLDER_PATTERN = re.compile(r'\[([^\[\]]+)\]')
_VALUE_SUFFIX_PATTERN = re.compile(r'\[Value\]\s*([%xXsS+])?', re.IGNORECASE)
_MISSING = object()


# -----------------------------------------------------------------------------
# 2. OPTIMIZED JSON MANAGER (RAM mtime Cache + Atomic Write + Smart Pathing)
# -----------------------------------------------------------------------------

class JSONManager:
    """
    Manager I/O JSON berkecepatan tinggi dengan:
    - O(1) In-Memory Cache tervalidasi otomatis via `(st_mtime_ns, st_size)`.
    - Atomic Crash-Safe Write (`tmp` -> `fsync` -> `os.replace`) agar JSON tidak pernah corrupt.
    - Resolusi path otomatis terhadap `Factories/`, `Assets/`, package root, maupun path absolut/relatif.
    - Helper dot-notation (`get_value`, `set_value`, `update_config`).
    """

    def __init__(self, default_filepath: str = "Configs.json", verbose: bool = False):
        self.default_filepath = default_filepath
        self.verbose = verbose
        self._cache: Dict[str, Tuple[int, int, Any]] = {}
        self._resolved_paths: Dict[str, str] = {}

    def resolve_filepath(self, filepath: Optional[str] = None) -> str:
        """Menemukan lokasi file JSON tanpa bergantung pada working directory saat runtime."""
        raw = (filepath or self.default_filepath or "Configs.json").strip()
        if raw in self._resolved_paths:
            cached_target = self._resolved_paths[raw]
            if os.path.exists(cached_target):
                return cached_target

        norm = os.path.normpath(raw)
        if os.path.isabs(norm):
            self._resolved_paths[raw] = norm
            return norm

        candidates = [
            os.path.abspath(norm),
            os.path.join(FACTORIES_DIR, norm),
            os.path.join(PACKAGE_DIR, norm),
            os.path.join(ASSETS_DIR, norm),
            os.path.join(BASE_DIR, norm),
            os.path.join(PROJECT_ROOT, norm),
        ]

        for cand in candidates:
            if os.path.isfile(cand):
                abs_cand = os.path.abspath(cand)
                self._resolved_paths[raw] = abs_cand
                return abs_cand

        if os.path.basename(norm) == norm and norm.lower() == "configs.json":
            default_target = os.path.join(FACTORIES_DIR, norm)
        else:
            default_target = candidates[0]

        self._resolved_paths[raw] = default_target
        return default_target

    def load_config(
        self,
        filepath: Optional[str] = None,
        default: Optional[Any] = None,
        use_cache: bool = True,
        copy_data: bool = True,
    ) -> Any:
        """Membaca file JSON dengan RAM caching berbasis mtime dan mengembalikan data aman."""
        target_path = self.resolve_filepath(filepath)
        fallback = {} if default is None else default

        try:
            st = os.stat(target_path)
        except OSError:
            if self.verbose:
                print(f"[JSONManager] Warning: File '{target_path}' tidak ditemukan.")
            return copy.deepcopy(fallback) if copy_data else fallback

        sig = (st.st_mtime_ns, st.st_size)
        if use_cache and target_path in self._cache:
            cached_mtime, cached_size, cached_data = self._cache[target_path]
            if (cached_mtime, cached_size) == sig:
                return copy.deepcopy(cached_data) if copy_data else cached_data

        try:
            with open(target_path, "r", encoding="utf-8") as file:
                data = json.load(file)
            self._cache[target_path] = (sig[0], sig[1], data)
            if self.verbose:
                print(f"[JSONManager] Memuat JSON dari '{target_path}'")
            return copy.deepcopy(data) if copy_data else data
        except json.JSONDecodeError as e:
            print(f"[JSONManager] Error parsing JSON '{target_path}': {e}")
            return copy.deepcopy(fallback) if copy_data else fallback
        except Exception as e:
            print(f"[JSONManager] Error membaca file '{target_path}': {e}")
            return copy.deepcopy(fallback) if copy_data else fallback

    def save_config(
        self,
        data: Any,
        filepath: Optional[str] = None,
        indent: int = 4,
        skip_if_unchanged: bool = True,
    ) -> bool:
        """Menyimpan data ke file JSON secara atomic (anti-corrupt) & memperbarui cache RAM."""
        target_path = self.resolve_filepath(filepath)

        if skip_if_unchanged and target_path in self._cache:
            _, _, cached_data = self._cache[target_path]
            if cached_data == data and os.path.isfile(target_path):
                return True

        parent_dir = os.path.dirname(target_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        tmp_path = f"{target_path}.tmp.{os.getpid()}"
        try:
            serialized = json.dumps(data, indent=indent, ensure_ascii=False)
            with open(tmp_path, "w", encoding="utf-8") as file:
                file.write(serialized)
                file.flush()
                os.fsync(file.fileno())

            os.replace(tmp_path, target_path)

            st = os.stat(target_path)
            self._cache[target_path] = (st.st_mtime_ns, st.st_size, copy.deepcopy(data))
            if self.verbose:
                print(f"[JSONManager] Berhasil menyimpan JSON ke '{target_path}'")
            return True
        except Exception as e:
            print(f"[JSONManager] Gagal menyimpan file '{target_path}': {e}")
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            return False

    def get_value(self, key_path: str, default: Any = None, filepath: Optional[str] = None) -> Any:
        data = self.load_config(filepath=filepath, default={}, copy_data=False)
        if not isinstance(data, dict):
            return default

        curr: Any = data
        for part in key_path.split("."):
            if isinstance(curr, dict) and part in curr:
                curr = curr[part]
            else:
                return default
        return copy.deepcopy(curr)

    def set_value(
        self,
        key_path: str,
        value: Any,
        filepath: Optional[str] = None,
        auto_save: bool = True,
    ) -> bool:
        data = self.load_config(filepath=filepath, default={}, copy_data=True)
        if not isinstance(data, dict):
            data = {}

        parts = key_path.split(".")
        curr = data
        for part in parts[:-1]:
            if not isinstance(curr.get(part), dict):
                curr[part] = {}
            curr = curr[part]
        curr[parts[-1]] = value

        return self.save_config(data, filepath=filepath) if auto_save else True

    def update_config(self, updates: Dict[str, Any], filepath: Optional[str] = None) -> bool:
        data = self.load_config(filepath=filepath, default={}, copy_data=True)
        if not isinstance(data, dict):
            data = {}
        data.update(updates)
        return self.save_config(data, filepath=filepath)

    def invalidate(self, filepath: Optional[str] = None):
        if filepath is None:
            self._cache.clear()
            self._resolved_paths.clear()
        else:
            target = self.resolve_filepath(filepath)
            self._cache.pop(target, None)

    load_json = load_config
    save_json = save_config


_SHARED_JSON_MANAGER: Optional[JSONManager] = None


def get_json_manager(default_filepath: str = "Configs.json") -> JSONManager:
    global _SHARED_JSON_MANAGER
    if _SHARED_JSON_MANAGER is None:
        _SHARED_JSON_MANAGER = JSONManager(default_filepath=default_filepath)
    return _SHARED_JSON_MANAGER


class BaseModel(Model):
    class Meta:
        database = db


# -----------------------------------------------------------------------------
# 3. DEDICATED DOMAIN MODELS
# -----------------------------------------------------------------------------

class Units(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(unique=True, index=True)
    unit_id = IntegerField(null=True, index=True)
    attributes = TextField(default='{}')


class Weapons(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(index=True)
    ability_id = IntegerField(null=True, index=True)
    attributes = TextField(default='{}')


class Traits(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(unique=True, index=True)
    trait_id = IntegerField(null=True, index=True)
    description = TextField(default='')
    attributes = TextField(default='{}')


class Player(BaseModel):
    sub_domain = CharField(index=True)
    name = CharField(index=True)
    attributes = TextField(default='{}')


class Settings(BaseModel):
    sub_domain = CharField(index=True)
    key = CharField(index=True)
    value = TextField(null=True)


class Music(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(unique=True, index=True)
    title = CharField(default='', index=True)
    source = CharField(default='')
    url = CharField(default='')
    attributes = TextField(default='{}')


class SFX(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(unique=True, index=True)
    url = CharField(default='')
    attributes = TextField(default='{}')


class Portraits(BaseModel):
    sub_domain = CharField(default='Portrait', index=True)
    key_name = CharField(unique=True, index=True)       # Cocok 1:1 dengan Units.key_name & nama folder
    name = CharField(unique=True, index=True)           # Canonical key_name
    unit_name = CharField(default='', index=True)       # Nama display Unit
    unit_id = IntegerField(null=True, index=True)       # UnitID dari tabel Units
    folder_path = CharField(default='')                 # Path direktori Assets/Portrait/<KeyName>
    primary_file = CharField(default='')                # Path file gambar utama (Portrait.jpg / dll)
    files = TextField(default='[]')                     # JSON list seluruh path gambar di folder tsb
    dir_signature = CharField(default='')               # SHA-256 signature (mtime_ns + size) isi folder
    attributes = TextField(default='{}')                # Metadata tambahan (file_map, file_count, dll)


class SeederLog(BaseModel):
    domain_name = CharField(unique=True)
    content_hash = CharField(default='')


MODEL_REGISTRY = {
    'units': Units,
    'weapons': Weapons,
    'traits': Traits,
    'player': Player,
    'settings': Settings,
    'music': Music,
    'sfx': SFX,
    'portraits': Portraits,
    'seeder_log': SeederLog,
}

# -----------------------------------------------------------------------------
# 4. IN-MEMORY O(1) CACHE & INDEX ENGINE (Pencegah Lag 60 FPS)
# -----------------------------------------------------------------------------
_DB_CACHE: Dict[str, Any] = {}

_TRAIT_RAW_BY_ID: Dict[int, Dict[str, Any]] = {}
_TRAIT_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_TRAIT_CONSTRUCT_CACHE: Dict[Tuple[Any, ...], Any] = {}

_UNIT_RAW_BY_ID: Dict[int, Dict[str, Any]] = {}
_UNIT_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_UNIT_CACHE: Dict[Union[int, str], Any] = {}

_WEAPON_RAW_BY_ID: Dict[int, Dict[str, Any]] = {}
_WEAPON_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_WEAPON_CACHE: Dict[Union[int, str], Any] = {}

_MUSIC_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_SFX_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}

_PORTRAIT_RAW_BY_KEY: Dict[str, Dict[str, Any]] = {}
_PORTRAIT_RAW_BY_UNIT_ID: Dict[int, Dict[str, Any]] = {}
_PORTRAIT_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_PORTRAIT_ACTIVE_HASH: str = ""
_PORTRAIT_LAST_CHECK_TS: float = 0.0
_PORTRAIT_CHECK_INTERVAL_SEC: float = 0.25

_SAVE_SLOTS_CACHE: Dict[int, Dict[str, Any]] = {}
_ACTIVE_SAVE_SLOT_INDEX: Optional[int] = None

_DB_INITIALIZED: bool = False
_IS_PRELOADED: bool = False
_AUTO_SEED_CHECKED: bool = False


def _notify_portrait_mapper_cache_clear():
    """Membersihkan cache PortraitMapper di RAM jika modul tersebut sudah dimuat saat aset berubah."""
    pm_mod = sys.modules.get('collectiveconciousness.Database.PortraitMapper')
    if pm_mod is not None:
        getter = getattr(pm_mod, 'get_portrait_mapper', None)
        if callable(getter):
            try:
                getter().clear_cache()
            except Exception:
                pass


def clear_cache(domain: Optional[str] = None):
    """API publik untuk mengosongkan / meng-invalidate cache RAM."""
    global _IS_PRELOADED, _PORTRAIT_ACTIVE_HASH, _PORTRAIT_LAST_CHECK_TS, _ACTIVE_SAVE_SLOT_INDEX
    if domain:
        dom_key = domain.lower()
        keys_to_del = [k for k in _DB_CACHE if k.startswith(f"{dom_key}:")]
        for k in keys_to_del:
            del _DB_CACHE[k]

        if dom_key == 'units':
            _UNIT_RAW_BY_ID.clear()
            _UNIT_RAW_BY_NAME.clear()
            _UNIT_CACHE.clear()
        elif dom_key == 'weapons':
            _WEAPON_RAW_BY_ID.clear()
            _WEAPON_RAW_BY_NAME.clear()
            _WEAPON_CACHE.clear()
            _UNIT_CACHE.clear()
        elif dom_key == 'traits':
            _TRAIT_RAW_BY_ID.clear()
            _TRAIT_RAW_BY_NAME.clear()
            _TRAIT_CONSTRUCT_CACHE.clear()
            _WEAPON_CACHE.clear()
            _UNIT_CACHE.clear()
        elif dom_key == 'music':
            _MUSIC_RAW_BY_NAME.clear()
        elif dom_key == 'sfx':
            _SFX_RAW_BY_NAME.clear()
        elif dom_key == 'portraits':
            _PORTRAIT_RAW_BY_KEY.clear()
            _PORTRAIT_RAW_BY_UNIT_ID.clear()
            _PORTRAIT_RAW_BY_NAME.clear()
            _PORTRAIT_ACTIVE_HASH = ""
            _PORTRAIT_LAST_CHECK_TS = 0.0
            _UNIT_CACHE.clear()
            _notify_portrait_mapper_cache_clear()
        elif dom_key == 'player':
            _SAVE_SLOTS_CACHE.clear()
            _ACTIVE_SAVE_SLOT_INDEX = None
    else:
        _DB_CACHE.clear()
        _TRAIT_RAW_BY_ID.clear()
        _TRAIT_RAW_BY_NAME.clear()
        _TRAIT_CONSTRUCT_CACHE.clear()
        _UNIT_RAW_BY_ID.clear()
        _UNIT_RAW_BY_NAME.clear()
        _UNIT_CACHE.clear()
        _WEAPON_RAW_BY_ID.clear()
        _WEAPON_RAW_BY_NAME.clear()
        _WEAPON_CACHE.clear()
        _MUSIC_RAW_BY_NAME.clear()
        _SFX_RAW_BY_NAME.clear()
        _PORTRAIT_RAW_BY_KEY.clear()
        _PORTRAIT_RAW_BY_UNIT_ID.clear()
        _PORTRAIT_RAW_BY_NAME.clear()
        _PORTRAIT_ACTIVE_HASH = ""
        _PORTRAIT_LAST_CHECK_TS = 0.0
        _SAVE_SLOTS_CACHE.clear()
        _ACTIVE_SAVE_SLOT_INDEX = None
        _notify_portrait_mapper_cache_clear()
        _IS_PRELOADED = False


def _index_traits_in_memory(rows: List[Dict[str, Any]]):
    _TRAIT_RAW_BY_ID.clear()
    _TRAIT_RAW_BY_NAME.clear()
    for item in rows:
        t_id = item.get('TraitID')
        if isinstance(t_id, int):
            _TRAIT_RAW_BY_ID[t_id] = item
        for alias in (item.get('name'), item.get('key_name')):
            if alias and isinstance(alias, str):
                _TRAIT_RAW_BY_NAME[alias.strip().lower()] = item


def _index_weapons_in_memory(rows: List[Dict[str, Any]]):
    _WEAPON_RAW_BY_ID.clear()
    _WEAPON_RAW_BY_NAME.clear()
    for item in rows:
        ab_id = item.get('AbilityID')
        if isinstance(ab_id, int):
            _WEAPON_RAW_BY_ID[ab_id] = item
        for alias in (item.get('name'), item.get('key_name')):
            if alias and isinstance(alias, str):
                _WEAPON_RAW_BY_NAME[alias.strip().lower()] = item


def _index_units_in_memory(rows: List[Dict[str, Any]]):
    _UNIT_RAW_BY_ID.clear()
    _UNIT_RAW_BY_NAME.clear()
    for item in rows:
        u_id = item.get('UnitID')
        if isinstance(u_id, int):
            _UNIT_RAW_BY_ID[u_id] = item
        info = item.get('Information') if isinstance(item.get('Information'), dict) else {}
        for alias in (item.get('name'), item.get('key_name'), info.get('Name'), info.get('Nickname')):
            if alias and isinstance(alias, str):
                _UNIT_RAW_BY_NAME[alias.strip().lower()] = item


def _index_music_in_memory(rows: List[Dict[str, Any]]):
    _MUSIC_RAW_BY_NAME.clear()
    for item in rows:
        canon = item.get('name')
        sub = item.get('sub_domain')
        k_name = item.get('key_name')
        title = item.get('title') or item.get('Name')
        aliases = [
            canon,
            f"{sub}/{k_name}" if sub and k_name else None,
            f"{sub}{k_name}" if sub and k_name else None,
            k_name,
            title,
        ]
        for alias in aliases:
            if alias and isinstance(alias, str):
                _MUSIC_RAW_BY_NAME.setdefault(alias.strip().lower(), item)


def _index_sfx_in_memory(rows: List[Dict[str, Any]]):
    _SFX_RAW_BY_NAME.clear()
    for item in rows:
        canon = item.get('name')
        sub = item.get('sub_domain')
        k_name = item.get('key_name')
        aliases = [
            canon,
            f"{sub}/{k_name}" if sub and k_name else None,
            f"{sub}{k_name}" if sub and k_name else None,
            k_name,
        ]
        for alias in aliases:
            if alias and isinstance(alias, str):
                _SFX_RAW_BY_NAME.setdefault(alias.strip().lower(), item)


def _index_portraits_in_memory(rows: List[Dict[str, Any]]):
    _PORTRAIT_RAW_BY_KEY.clear()
    _PORTRAIT_RAW_BY_UNIT_ID.clear()
    _PORTRAIT_RAW_BY_NAME.clear()
    for item in rows:
        k_name = item.get('key_name')
        u_id = item.get('unit_id')
        u_name = item.get('unit_name')
        folder_name = item.get('folder_name')
        if k_name and isinstance(k_name, str):
            _PORTRAIT_RAW_BY_KEY[k_name.strip().lower()] = item
            _PORTRAIT_RAW_BY_NAME[k_name.strip().lower()] = item
        if isinstance(u_id, int):
            _PORTRAIT_RAW_BY_UNIT_ID[u_id] = item
        for alias in (u_name, folder_name):
            if alias and isinstance(alias, str):
                _PORTRAIT_RAW_BY_NAME.setdefault(alias.strip().lower(), item)


def preload_database(force: bool = False):
    """Melakukan Preload seluruh record Peewee ke Memory RAM dalam satu pass tanpa N+1 queries."""
    global _IS_PRELOADED
    if _IS_PRELOADED and not force:
        return

    init_db()
    _ensure_seeded_once()
    clear_cache()

    traits_rows = read_db('traits', use_cache=True)
    if isinstance(traits_rows, list):
        _index_traits_in_memory(traits_rows)

    weapons_rows = read_db('weapons', use_cache=True)
    if isinstance(weapons_rows, list):
        _index_weapons_in_memory(weapons_rows)
        for w in weapons_rows:
            if w.get('AbilityID'):
                WeaponConstruct(w['AbilityID'], use_cache=True)
            if w.get('name'):
                WeaponConstruct(w['name'], use_cache=True)

    portraits_rows = read_db('portraits', use_cache=True, check_fs=False)
    if isinstance(portraits_rows, list):
        _index_portraits_in_memory(portraits_rows)

    units_rows = read_db('units', use_cache=True)
    if isinstance(units_rows, list):
        _index_units_in_memory(units_rows)
        for u in units_rows:
            if u.get('UnitID'):
                UnitConstruct(u['UnitID'], use_cache=True)
            if u.get('name'):
                UnitConstruct(u['name'], use_cache=True)

    music_rows = read_db('music', use_cache=True)
    if isinstance(music_rows, list):
        _index_music_in_memory(music_rows)

    sfx_rows = read_db('sfx', use_cache=True)
    if isinstance(sfx_rows, list):
        _index_sfx_in_memory(sfx_rows)

    _hydrate_save_slots_cache(force_db=True)
    get_active_slot_index()

    for domain in ('player', 'settings'):
        read_db(domain, use_cache=True)

    _IS_PRELOADED = True
    print("[Database Cache] Preload database Peewee ke Memory RAM selesai 100%.")


# -----------------------------------------------------------------------------
# 5. SCHEMA MIGRATION & DEDICATED SEEDER ENGINE PER DOMAIN
# -----------------------------------------------------------------------------

def _migrate_schema():
    """Migrasi ringan agar kolom baru tersedia & tabel usang dibersihkan dari database.db lama."""
    migrations = [
        ("seederlog", "content_hash", "VARCHAR(255) DEFAULT ''"),
        ("units", "key_name", "VARCHAR(255) DEFAULT ''"),
        ("weapons", "key_name", "VARCHAR(255) DEFAULT ''"),
        ("traits", "key_name", "VARCHAR(255) DEFAULT ''"),
        ("traits", "trait_id", "INTEGER"),
        ("traits", "attributes", "TEXT DEFAULT '{}'"),
        ("music", "title", "VARCHAR(255) DEFAULT ''"),
        ("music", "source", "VARCHAR(255) DEFAULT ''"),
        ("music", "url", "VARCHAR(255) DEFAULT ''"),
        ("music", "attributes", "TEXT DEFAULT '{}'"),
        ("sfx", "url", "VARCHAR(255) DEFAULT ''"),
        ("sfx", "attributes", "TEXT DEFAULT '{}'"),
        ("portraits", "name", "VARCHAR(255) DEFAULT ''"),
        ("portraits", "unit_name", "VARCHAR(255) DEFAULT ''"),
        ("portraits", "unit_id", "INTEGER"),
        ("portraits", "folder_path", "VARCHAR(512) DEFAULT ''"),
        ("portraits", "primary_file", "VARCHAR(512) DEFAULT ''"),
        ("portraits", "files", "TEXT DEFAULT '[]'"),
        ("portraits", "dir_signature", "VARCHAR(255) DEFAULT ''"),
        ("portraits", "attributes", "TEXT DEFAULT '{}'"),
    ]
    for table_name, col_name, col_def in migrations:
        try:
            cols = [col.name for col in db.get_columns(table_name)]
            if col_name not in cols:
                db.execute_sql(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
        except Exception:
            pass

    try:
        db.execute_sql("DROP TABLE IF EXISTS research")
        SeederLog.delete().where(SeederLog.domain_name == 'research').execute()
    except Exception:
        pass


def init_db():
    global _DB_INITIALIZED
    if _DB_INITIALIZED and not db.is_closed():
        return
    if db.is_closed():
        db.connect(reuse_if_open=True)
    db.create_tables(list(MODEL_REGISTRY.values()), safe=True)
    _migrate_schema()
    _DB_INITIALIZED = True


def _ensure_seeded_once():
    """Memastikan seluruh Seeder, Audio index.json, & Portrait direktori tersinkronisasi saat Launch."""
    global _AUTO_SEED_CHECKED
    if _AUTO_SEED_CHECKED:
        return
    _AUTO_SEED_CHECKED = True

    if os.path.exists(SEEDER_DIR):
        preferred_order = ['Traits', 'Weapons', 'Units', 'Player', 'Settings']
        existing_dirs = {
            d for d in os.listdir(SEEDER_DIR)
            if os.path.isdir(os.path.join(SEEDER_DIR, d))
        }
        ordered_dirs = [d for d in preferred_order if d in existing_dirs] + [
            d for d in sorted(existing_dirs) if d not in preferred_order
        ]
        for folder_name in ordered_dirs:
            seed_domain(folder_name)

    sync_audio_indexes(force=False)
    sync_portrait_assets(force=False)
    _ensure_default_save_slot()


def _compute_folder_hash(target_dir: str) -> str:
    """Menghitung hash gabungan SCHEMA_VERSION + seluruh file JSON di dalam folder Seeder domain."""
    hasher = hashlib.sha256()
    hasher.update(SCHEMA_VERSION.encode('utf-8'))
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


def _compute_file_hash(file_path: str) -> str:
    """Menghitung hash SHA-256 SCHEMA_VERSION + isi file index.json tunggal."""
    hasher = hashlib.sha256()
    hasher.update(SCHEMA_VERSION.encode('utf-8'))
    if not os.path.isfile(file_path):
        return ""
    hasher.update(os.path.basename(file_path).encode('utf-8'))
    try:
        with open(file_path, 'rb') as f:
            hasher.update(f.read())
    except Exception:
        pass
    return hasher.hexdigest()


# -----------------------------------------------------------------------------
# 5B. PORTRAIT DIRECTORY SCANNER & SIGNATURE ENGINE
#     (Hanya men-cache folder di Assets/Portrait yang cocok dengan Units.key_name)
# -----------------------------------------------------------------------------

def _scan_matched_portrait_folders() -> Tuple[str, Dict[str, Dict[str, Any]]]:
    """
    Memindai `src/collectiveconciousness/Assets/Portrait/` dan hanya memproses subfolder
    yang namanya sama dengan `key_name` pada tabel `Units`.
    Mengembalikan `(combined_sha256_hash, {unit_key_name: metadata_dict})`.
    """
    global _PORTRAIT_ACTIVE_HASH, _PORTRAIT_LAST_CHECK_TS

    unit_by_key_lower: Dict[str, Units] = {}
    for u in Units.select(Units.id, Units.key_name, Units.name, Units.unit_id):
        k_raw = (u.key_name or '').strip()
        if k_raw:
            unit_by_key_lower[k_raw.lower()] = u

    combined_hasher = hashlib.sha256()
    combined_hasher.update(SCHEMA_VERSION.encode('utf-8'))
    combined_hasher.update(str(len(unit_by_key_lower)).encode('utf-8'))

    matched_entries: Dict[str, Dict[str, Any]] = {}

    if os.path.isdir(PORTRAIT_ASSETS_DIR) and unit_by_key_lower:
        try:
            dir_items = sorted(os.scandir(PORTRAIT_ASSETS_DIR), key=lambda e: e.name.lower())
        except OSError:
            dir_items = []

        for entry in dir_items:
            try:
                if not entry.is_dir():
                    continue
            except OSError:
                continue

            folder_name = entry.name
            matched_unit = unit_by_key_lower.get(folder_name.strip().lower())
            if matched_unit is None:
                continue

            canonical_key = matched_unit.key_name.strip()
            folder_abs = os.path.abspath(entry.path)

            image_records: List[Tuple[str, str, int, int]] = []
            for root, dirs, files in os.walk(folder_abs):
                dirs.sort(key=str.lower)
                for fname in sorted(files, key=str.lower):
                    ext = os.path.splitext(fname)[1].lower()
                    if ext not in SUPPORTED_IMAGE_EXTS:
                        continue
                    abs_file = os.path.join(root, fname)
                    try:
                        st = os.stat(abs_file)
                    except OSError:
                        continue
                    rel_file = os.path.relpath(abs_file, folder_abs).replace('\\', '/')
                    image_records.append((rel_file, abs_file, st.st_mtime_ns, st.st_size))

            primary_file = ""
            ext_rank = {ext: idx for idx, ext in enumerate(SUPPORTED_IMAGE_EXTS)}

            portrait_named = [
                rec for rec in image_records
                if os.path.splitext(os.path.basename(rec[0]))[0].lower() in PORTRAIT_PRIMARY_NAMES
            ]
            if portrait_named:
                portrait_named.sort(key=lambda r: ext_rank.get(os.path.splitext(r[0])[1].lower(), 99))
                primary_file = portrait_named[0][1]
            else:
                key_named = [
                    rec for rec in image_records
                    if os.path.splitext(os.path.basename(rec[0]))[0].lower() in (
                        canonical_key.lower(),
                        folder_name.lower(),
                    )
                ]
                if key_named:
                    key_named.sort(key=lambda r: ext_rank.get(os.path.splitext(r[0])[1].lower(), 99))
                    primary_file = key_named[0][1]
                elif image_records:
                    primary_file = image_records[0][1]

            files_list = [rec[1] for rec in image_records]
            file_map: Dict[str, str] = {}
            for rel_f, abs_f, _, _ in image_records:
                stem_key = os.path.splitext(rel_f)[0]
                file_map[stem_key] = abs_f
                base_stem = os.path.splitext(os.path.basename(rel_f))[0]
                file_map.setdefault(base_stem, abs_f)

            dir_hasher = hashlib.sha256()
            dir_hasher.update(SCHEMA_VERSION.encode('utf-8'))
            dir_hasher.update(canonical_key.encode('utf-8'))
            dir_hasher.update(str(matched_unit.unit_id).encode('utf-8'))
            dir_hasher.update(matched_unit.name.encode('utf-8'))
            dir_hasher.update(folder_name.encode('utf-8'))
            for rel_f, _, mtime_ns, fsize in image_records:
                dir_hasher.update(f"{rel_f}|{mtime_ns}|{fsize};".encode('utf-8'))

            dir_sig = dir_hasher.hexdigest()
            combined_hasher.update(f"{canonical_key}:{dir_sig};".encode('utf-8'))

            matched_entries[canonical_key] = {
                'key_name': canonical_key,
                'folder_name': folder_name,
                'unit_name': matched_unit.name,
                'unit_id': matched_unit.unit_id,
                'folder_path': folder_abs,
                'primary_file': primary_file,
                'files': files_list,
                'file_map': file_map,
                'file_count': len(files_list),
                'dir_signature': dir_sig,
            }

    final_hash = combined_hasher.hexdigest()
    _PORTRAIT_ACTIVE_HASH = final_hash
    _PORTRAIT_LAST_CHECK_TS = time.monotonic()
    return final_hash, matched_entries


def _refresh_portraits_if_dirty() -> bool:
    """
    Memeriksa perubahan file di dalam folder `Assets/Portrait/<KeyName>` secara ringan.
    Jika ada aset yang diganti/ditambah/dihapus, langsung menyinkronkan DB & cache RAM.
    """
    global _PORTRAIT_ACTIVE_HASH, _PORTRAIT_LAST_CHECK_TS
    now = time.monotonic()
    if _PORTRAIT_ACTIVE_HASH and (now - _PORTRAIT_LAST_CHECK_TS) < _PORTRAIT_CHECK_INTERVAL_SEC:
        return False

    prev_hash = _PORTRAIT_ACTIVE_HASH
    current_hash, matched_entries = _scan_matched_portrait_folders()
    if prev_hash and current_hash == prev_hash:
        return False

    log_entry = SeederLog.get_or_none(SeederLog.domain_name == 'portraits')
    if log_entry is not None and log_entry.content_hash == current_hash:
        if not _PORTRAIT_RAW_BY_KEY and matched_entries:
            rows = read_db('portraits', use_cache=True, check_fs=False)
            if isinstance(rows, list):
                _index_portraits_in_memory(rows)
        return False

    with db.atomic():
        _seed_portraits_from_scan(matched_entries)
        if log_entry:
            log_entry.content_hash = current_hash
            log_entry.save()
        else:
            SeederLog.create(domain_name='portraits', content_hash=current_hash)

    clear_cache('portraits')
    _PORTRAIT_ACTIVE_HASH = current_hash
    _PORTRAIT_LAST_CHECK_TS = time.monotonic()
    rows = read_db('portraits', use_cache=True, check_fs=False)
    if isinstance(rows, list):
        _index_portraits_in_memory(rows)
    return True


def sync_portrait_assets(force: bool = False) -> bool:
    """Menyinkronkan direktori `Assets/Portrait` (yang cocok dengan `Units.key_name`) ke DB & RAM."""
    seed_domain('Portraits', force=force)
    return True


def sync_audio_indexes(force: bool = False):
    """Memeriksa perubahan pada Assets/Music/index.json & Assets/SFX/index.json dan mengaplikasikannya ke DB."""
    seed_domain('Music', force=force)
    seed_domain('SFX', force=force)


def seed_domain(domain_name: str, force: bool = False):
    init_db()
    dom_key = domain_name.lower()

    model_cls = MODEL_REGISTRY.get(dom_key)
    if not model_cls:
        return

    matched_portraits: Optional[Dict[str, Dict[str, Any]]] = None

    if dom_key == 'music':
        if not os.path.isfile(MUSIC_INDEX_PATH):
            return
        current_hash = _compute_file_hash(MUSIC_INDEX_PATH)
    elif dom_key == 'sfx':
        if not os.path.isfile(SFX_INDEX_PATH):
            return
        current_hash = _compute_file_hash(SFX_INDEX_PATH)
    elif dom_key == 'portraits':
        current_hash, matched_portraits = _scan_matched_portrait_folders()
    else:
        target_dir = os.path.join(SEEDER_DIR, domain_name)
        if not os.path.exists(target_dir):
            return
        current_hash = _compute_folder_hash(target_dir)

    log_entry = SeederLog.get_or_none(SeederLog.domain_name == dom_key)

    if not force and log_entry is not None:
        if dom_key == 'player':
            _ensure_default_save_slot()
            return
        if log_entry.content_hash == current_hash:
            return

    with db.atomic():
        if dom_key == 'units':
            _seed_units(os.path.join(SEEDER_DIR, domain_name))
        elif dom_key == 'weapons':
            _seed_weapons(os.path.join(SEEDER_DIR, domain_name))
        elif dom_key == 'traits':
            _seed_traits(os.path.join(SEEDER_DIR, domain_name))
        elif dom_key == 'player':
            _seed_player(os.path.join(SEEDER_DIR, domain_name))
        elif dom_key == 'settings':
            _seed_settings(os.path.join(SEEDER_DIR, domain_name))
        elif dom_key == 'music':
            _seed_music(MUSIC_INDEX_PATH)
        elif dom_key == 'sfx':
            _seed_sfx(SFX_INDEX_PATH)
        elif dom_key == 'portraits':
            if matched_portraits is None:
                current_hash, matched_portraits = _scan_matched_portrait_folders()
            _seed_portraits_from_scan(matched_portraits)

        if log_entry:
            log_entry.content_hash = current_hash
            log_entry.save()
        else:
            SeederLog.create(domain_name=dom_key, content_hash=current_hash)

    clear_cache(dom_key)
    if dom_key == 'portraits':
        global _PORTRAIT_ACTIVE_HASH, _PORTRAIT_LAST_CHECK_TS
        _PORTRAIT_ACTIVE_HASH = current_hash
        _PORTRAIT_LAST_CHECK_TS = time.monotonic()
    elif dom_key == 'units' and _AUTO_SEED_CHECKED:
        seed_domain('Portraits', force=False)

    print(f"[Database] Domain '{domain_name}' synced into table '{model_cls._meta.table_name}'.")


def _seed_portraits_from_scan(matched_entries: Dict[str, Dict[str, Any]]):
    """Upsert hasil pemindaian `Assets/Portrait/<KeyName>` ke tabel `Portraits`."""
    existing_map = {r.key_name: r for r in Portraits.select()}
    to_create: List[Portraits] = []
    active_keys = set()

    for key_name, meta in matched_entries.items():
        active_keys.add(key_name)
        files_json = json.dumps(meta['files'])
        attr_json = json.dumps({
            'folder_name': meta['folder_name'],
            'file_map': meta['file_map'],
            'file_count': meta['file_count'],
        })
        row = existing_map.get(key_name)

        if row is None:
            to_create.append(Portraits(
                sub_domain='Portrait',
                key_name=key_name,
                name=key_name,
                unit_name=meta['unit_name'],
                unit_id=meta['unit_id'],
                folder_path=meta['folder_path'],
                primary_file=meta['primary_file'],
                files=files_json,
                dir_signature=meta['dir_signature'],
                attributes=attr_json,
            ))
        elif (
            row.dir_signature != meta['dir_signature']
            or row.unit_name != meta['unit_name']
            or row.unit_id != meta['unit_id']
            or row.folder_path != meta['folder_path']
            or row.primary_file != meta['primary_file']
            or row.files != files_json
            or row.attributes != attr_json
        ):
            row.name = key_name
            row.unit_name = meta['unit_name']
            row.unit_id = meta['unit_id']
            row.folder_path = meta['folder_path']
            row.primary_file = meta['primary_file']
            row.files = files_json
            row.dir_signature = meta['dir_signature']
            row.attributes = attr_json
            row.save()

    if to_create:
        Portraits.bulk_create(to_create)

    if active_keys:
        Portraits.delete().where(~(Portraits.key_name << list(active_keys))).execute()
    else:
        Portraits.delete().execute()


def _iter_json_files(target_dir: str):
    jm = get_json_manager()
    for file_name in sorted(os.listdir(target_dir)):
        if file_name.endswith('.json'):
            sub_domain = os.path.splitext(file_name)[0]
            file_path = os.path.join(target_dir, file_name)
            yield sub_domain, jm.load_config(file_path, default={}, use_cache=False, copy_data=False)


def _seed_music(index_path: str):
    jm = get_json_manager()
    content = jm.load_config(index_path, default={}, use_cache=False, copy_data=False)
    if not isinstance(content, dict):
        return

    existing_map = {r.name: r for r in Music.select()}
    to_create: List[Music] = []
    active_names = set()

    for sub_domain, tracks in content.items():
        if not isinstance(tracks, dict):
            continue

        for key_name, meta in tracks.items():
            if isinstance(meta, dict):
                title = str(meta.get('Name') or meta.get('Title') or key_name).strip()
                source = str(meta.get('Source') or '').strip()
                url = str(meta.get('Url') or meta.get('Path') or '').strip().replace('\\', '/')
                extra = {k: v for k, v in meta.items() if k not in ('Name', 'Title', 'Source', 'Url', 'Path')}
            elif isinstance(meta, str):
                title = str(key_name).strip()
                source = ''
                url = meta.strip().replace('\\', '/')
                extra = {}
            else:
                continue

            if not url:
                continue

            canonical_name = f"{sub_domain}.{key_name}"
            active_names.add(canonical_name)
            attr_str = json.dumps(extra)
            row = existing_map.get(canonical_name)

            if row is None:
                to_create.append(Music(
                    sub_domain=str(sub_domain),
                    key_name=str(key_name),
                    name=canonical_name,
                    title=title,
                    source=source,
                    url=url,
                    attributes=attr_str,
                ))
            elif (
                row.sub_domain != str(sub_domain)
                or row.key_name != str(key_name)
                or row.title != title
                or row.source != source
                or row.url != url
                or row.attributes != attr_str
            ):
                row.sub_domain = str(sub_domain)
                row.key_name = str(key_name)
                row.title = title
                row.source = source
                row.url = url
                row.attributes = attr_str
                row.save()

    if to_create:
        Music.bulk_create(to_create)

    if active_names:
        Music.delete().where(~(Music.name << list(active_names))).execute()
    else:
        Music.delete().execute()


def _seed_sfx(index_path: str):
    jm = get_json_manager()
    content = jm.load_config(index_path, default={}, use_cache=False, copy_data=False)
    if not isinstance(content, dict):
        return

    existing_map = {r.name: r for r in SFX.select()}
    to_create: List[SFX] = []
    active_names = set()

    for sub_domain, entries in content.items():
        if not isinstance(entries, dict):
            continue

        for key_name, payload in entries.items():
            if isinstance(payload, str):
                url = payload.strip().replace('\\', '/')
                extra: Dict[str, Any] = {}
            elif isinstance(payload, dict):
                url = str(payload.get('Url') or payload.get('Path') or '').strip().replace('\\', '/')
                extra = {k: v for k, v in payload.items() if k not in ('Url', 'Path')}
            else:
                continue

            if not url:
                continue

            canonical_name = f"{sub_domain}.{key_name}"
            active_names.add(canonical_name)
            attr_str = json.dumps(extra)
            row = existing_map.get(canonical_name)

            if row is None:
                to_create.append(SFX(
                    sub_domain=str(sub_domain),
                    key_name=str(key_name),
                    name=canonical_name,
                    url=url,
                    attributes=attr_str,
                ))
            elif (
                row.sub_domain != str(sub_domain)
                or row.key_name != str(key_name)
                or row.url != url
                or row.attributes != attr_str
            ):
                row.sub_domain = str(sub_domain)
                row.key_name = str(key_name)
                row.url = url
                row.attributes = attr_str
                row.save()

    if to_create:
        SFX.bulk_create(to_create)

    if active_names:
        SFX.delete().where(~(SFX.name << list(active_names))).execute()
    else:
        SFX.delete().execute()


def _seed_traits(target_dir: str):
    existing_map = {r.name: r for r in Traits.select()}
    to_create: List[Traits] = []
    active_names = set()

    for sub_domain, content in _iter_json_files(target_dir):
        if not isinstance(content, dict):
            continue

        for key_name, payload in content.items():
            if isinstance(payload, dict):
                info = payload.get('Information') if isinstance(payload.get('Information'), dict) else {}
                stats = payload.get('Stats') if isinstance(payload.get('Stats'), dict) else {}

                trait_name = str(info.get('Name') or payload.get('Name') or key_name).strip()
                trait_id = info.get('TraitID') if info.get('TraitID') is not None else payload.get('TraitID')
                desc_str = str(info.get('Description') or payload.get('Description') or '')

                attr_payload = dict(payload)
                attr_payload.setdefault('Key', key_name)
                attr_payload.setdefault('Information', {
                    'TraitID': trait_id,
                    'Name': trait_name,
                    'Description': desc_str,
                })
                attr_payload.setdefault('Stats', stats)
            else:
                trait_name = str(key_name).strip()
                trait_id = None
                desc_str = str(payload) if payload is not None else ""
                attr_payload = {
                    'Key': key_name,
                    'Information': {'TraitID': None, 'Name': trait_name, 'Description': desc_str},
                    'Stats': {},
                }

            active_names.add(trait_name)
            attr_str = json.dumps(attr_payload)
            row = existing_map.get(trait_name)

            if row is None:
                to_create.append(Traits(
                    sub_domain=sub_domain,
                    key_name=key_name,
                    name=trait_name,
                    trait_id=trait_id,
                    description=desc_str,
                    attributes=attr_str,
                ))
            elif (
                row.sub_domain != sub_domain
                or row.key_name != key_name
                or row.trait_id != trait_id
                or row.description != desc_str
                or row.attributes != attr_str
            ):
                row.sub_domain = sub_domain
                row.key_name = key_name
                row.trait_id = trait_id
                row.description = desc_str
                row.attributes = attr_str
                row.save()

    if to_create:
        Traits.bulk_create(to_create)

    if active_names:
        Traits.delete().where(~(Traits.name << list(active_names))).execute()


def _seed_units(target_dir: str):
    existing_map = {r.name: r for r in Units.select()}
    to_create: List[Units] = []
    active_names = set()

    for sub_domain, content in _iter_json_files(target_dir):
        if not isinstance(content, dict):
            continue

        for key_name, details in content.items():
            if not isinstance(details, dict):
                continue

            info = details.get('Information') if isinstance(details.get('Information'), dict) else {}
            unit_name = str(info.get('Name') or details.get('Name') or key_name).strip()
            u_id = info.get('UnitID') if info.get('UnitID') is not None else details.get('UnitID')

            active_names.add(unit_name)
            attr_payload = dict(details)
            attr_payload.setdefault('Key', key_name)
            attr_payload.setdefault('Name', unit_name)
            if u_id is not None:
                attr_payload.setdefault('UnitID', u_id)
            attr_payload.setdefault('Portrait', info.get('Portrait', details.get('Portrait', '')))

            attr_str = json.dumps(attr_payload)
            row = existing_map.get(unit_name)

            if row is None:
                to_create.append(Units(
                    sub_domain=sub_domain,
                    key_name=key_name,
                    name=unit_name,
                    unit_id=u_id,
                    attributes=attr_str,
                ))
            elif (
                row.sub_domain != sub_domain
                or row.key_name != key_name
                or row.unit_id != u_id
                or row.attributes != attr_str
            ):
                row.sub_domain = sub_domain
                row.key_name = key_name
                row.unit_id = u_id
                row.attributes = attr_str
                row.save()

    if to_create:
        Units.bulk_create(to_create)

    if active_names:
        Units.delete().where(~(Units.name << list(active_names))).execute()


def _seed_weapons(target_dir: str):
    existing_map = {(r.sub_domain, r.name): r for r in Weapons.select()}
    to_create: List[Weapons] = []
    active_pairs = set()

    for sub_domain, content in _iter_json_files(target_dir):
        if not isinstance(content, dict):
            continue

        for key_name, details in content.items():
            if not isinstance(details, dict):
                continue

            info = details.get('Information') if isinstance(details.get('Information'), dict) else {}
            weapon_name = str(info.get('Name') or details.get('Name') or key_name).strip()
            ab_id = info.get('AbilityID') if info.get('AbilityID') is not None else details.get('AbilityID')

            pair = (sub_domain, weapon_name)
            active_pairs.add(pair)

            attr_payload = dict(details)
            attr_payload.setdefault('Key', key_name)
            attr_payload.setdefault('Name', weapon_name)
            if ab_id is not None:
                attr_payload.setdefault('AbilityID', ab_id)

            attr_str = json.dumps(attr_payload)
            row = existing_map.get(pair)

            if row is None:
                to_create.append(Weapons(
                    sub_domain=sub_domain,
                    key_name=key_name,
                    name=weapon_name,
                    ability_id=ab_id,
                    attributes=attr_str,
                ))
            elif (
                row.key_name != key_name
                or row.ability_id != ab_id
                or row.attributes != attr_str
            ):
                row.key_name = key_name
                row.ability_id = ab_id
                row.attributes = attr_str
                row.save()

    if to_create:
        Weapons.bulk_create(to_create)

    if active_pairs:
        stale_ids = [r.id for pair, r in existing_map.items() if pair not in active_pairs]
        if stale_ids:
            Weapons.delete().where(Weapons.id << stale_ids).execute()


def _seed_player(target_dir: str):
    existing_map = {(r.sub_domain, r.name): r for r in Player.select()}

    for sub_domain, content in _iter_json_files(target_dir):
        # SaveTemplate.json digunakan sebagai blueprint dinamis untuk SaveSlot_1..10
        if sub_domain.lower() == 'savetemplate':
            continue

        if isinstance(content, list):
            items_to_seed = content[:4] if sub_domain == 'Loadout' else content
            valid_names = set()
            for idx, item in enumerate(items_to_seed):
                p_name = f"{sub_domain}_{idx}"
                valid_names.add(p_name)
                attr_str = json.dumps(item)
                row = existing_map.get((sub_domain, p_name))
                if row is None:
                    Player.create(sub_domain=sub_domain, name=p_name, attributes=attr_str)
                elif row.attributes != attr_str:
                    row.attributes = attr_str
                    row.save()

            if valid_names:
                Player.delete().where(
                    (Player.sub_domain == sub_domain) & ~(Player.name << list(valid_names))
                ).execute()
        elif isinstance(content, dict):
            attr_str = json.dumps(content)
            row = existing_map.get((sub_domain, sub_domain))
            if row is None:
                Player.create(sub_domain=sub_domain, name=sub_domain, attributes=attr_str)
            elif row.attributes != attr_str:
                row.attributes = attr_str
                row.save()

    _ensure_default_save_slot()


def _seed_settings(target_dir: str):
    existing_map = {(r.sub_domain, r.key): r for r in Settings.select()}
    to_create: List[Settings] = []

    for sub_domain, content in _iter_json_files(target_dir):
        if not isinstance(content, dict):
            continue
        for k, v in content.items():
            val_str = json.dumps(v)
            row = existing_map.get((sub_domain, k))
            if row is None:
                to_create.append(Settings(sub_domain=sub_domain, key=k, value=val_str))
            elif row.value != val_str:
                row.value = val_str
                row.save()

    if to_create:
        Settings.bulk_create(to_create)


def setup_database():
    init_db()
    _ensure_seeded_once()
    preload_database()


# -----------------------------------------------------------------------------
# 6. UNIFIED READ & WRITE API (Multi-Table Aware with Fast RAM Caching)
# -----------------------------------------------------------------------------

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

    if use_cache and cache_key in _DB_CACHE:
        return _DB_CACHE[cache_key]

    model = MODEL_REGISTRY.get(dom_lower)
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
            _DB_CACHE[cache_key] = final_res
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
            _DB_CACHE[cache_key] = final_res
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
            _DB_CACHE[cache_key] = final_res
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
            _DB_CACHE[cache_key] = final_res
        return final_res

    query = model.select()
    had_unique_lookup = any(k in kwargs for k in ('name', 'unit_id', 'ability_id', 'key_name'))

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
            results.append(data)

    final_res = results[0] if (len(results) == 1 and had_unique_lookup) else results

    if use_cache:
        _DB_CACHE[cache_key] = final_res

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
        clear_cache(dom_key)

    return success


# -----------------------------------------------------------------------------
# 7. PORTRAIT ASSETS O(1) PUBLIC LOOKUP API
# -----------------------------------------------------------------------------

def get_portrait_asset(
    identifier: Union[int, str],
    use_cache: bool = True,
    check_fs: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    Mengambil data cache direktori `Assets/Portrait/<KeyName>` secara O(1) berdasarkan
    `key_name` (misal 'BattleAngel'), `UnitID`, atau `unit_name`.
    Otomatis memperbarui cache jika file di dalam folder tersebut diganti.
    """
    if identifier is None or identifier == "":
        return None

    init_db()
    _ensure_seeded_once()

    if check_fs:
        _refresh_portraits_if_dirty()

    if not _PORTRAIT_RAW_BY_KEY and not _PORTRAIT_RAW_BY_UNIT_ID:
        rows = read_db('portraits', use_cache=use_cache, check_fs=False)
        if isinstance(rows, list):
            _index_portraits_in_memory(rows)

    if isinstance(identifier, int):
        return _PORTRAIT_RAW_BY_UNIT_ID.get(identifier)

    clean = str(identifier).strip()
    if clean.isdigit():
        found = _PORTRAIT_RAW_BY_UNIT_ID.get(int(clean))
        if found:
            return found

    low = clean.lower()
    return _PORTRAIT_RAW_BY_KEY.get(low) or _PORTRAIT_RAW_BY_NAME.get(low)


def get_all_portrait_assets(use_cache: bool = True, check_fs: bool = True) -> List[Dict[str, Any]]:
    """Mengembalikan seluruh daftar cache folder Portrait yang cocok dengan `Units.key_name`."""
    rows = read_db('portraits', use_cache=use_cache, check_fs=check_fs)
    return rows if isinstance(rows, list) else []


# -----------------------------------------------------------------------------
# 8. TRAIT LOADER & PLACEHOLDER PARSER ([Value], [Key], [1000, 10])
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
    if not _TRAIT_RAW_BY_ID and not _TRAIT_RAW_BY_NAME:
        rows = read_db('traits', use_cache=use_cache)
        if isinstance(rows, list):
            _index_traits_in_memory(rows)

    if isinstance(identifier, int):
        return _TRAIT_RAW_BY_ID.get(identifier)

    clean = str(identifier).strip()
    if clean.isdigit():
        found = _TRAIT_RAW_BY_ID.get(int(clean))
        if found:
            return found

    return _TRAIT_RAW_BY_NAME.get(clean.lower())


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
    if use_cache and cache_key in _TRAIT_CONSTRUCT_CACHE:
        return _TRAIT_CONSTRUCT_CACHE[cache_key]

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
        _TRAIT_CONSTRUCT_CACHE[cache_key] = res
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


# -----------------------------------------------------------------------------
# 9. WEAPON & UNIT CONSTRUCTORS (O(1) Indexed + Nested Schema Aware)
# -----------------------------------------------------------------------------

def _lookup_weapon_row(weapon_name_or_id: Union[int, str], use_cache: bool = True) -> Optional[Dict[str, Any]]:
    if not _WEAPON_RAW_BY_ID and not _WEAPON_RAW_BY_NAME:
        rows = read_db('weapons', use_cache=use_cache)
        if isinstance(rows, list):
            _index_weapons_in_memory(rows)

    if isinstance(weapon_name_or_id, int):
        return _WEAPON_RAW_BY_ID.get(weapon_name_or_id)
    return _WEAPON_RAW_BY_NAME.get(str(weapon_name_or_id).strip().lower())


def WeaponConstruct(weapon_name_or_id: Union[int, str, None], use_cache: bool = True) -> Optional[Dict[str, Any]]:
    if weapon_name_or_id is None or weapon_name_or_id == "" or (isinstance(weapon_name_or_id, int) and weapon_name_or_id <= 0):
        return None

    cache_key = weapon_name_or_id.strip().lower() if isinstance(weapon_name_or_id, str) else weapon_name_or_id
    if use_cache and cache_key in _WEAPON_CACHE:
        cached = _WEAPON_CACHE[cache_key]
        return None if cached is _MISSING else cached

    init_db()
    _ensure_seeded_once()

    base = _lookup_weapon_row(weapon_name_or_id, use_cache=use_cache)
    if not isinstance(base, dict):
        if use_cache:
            _WEAPON_CACHE[cache_key] = _MISSING
        return None

    res = dict(base)
    info = res.get('Information') if isinstance(res.get('Information'), dict) else {}
    stats = res.get('Stats') if isinstance(res.get('Stats'), dict) else {}

    res.setdefault('AbilityID', info.get('AbilityID'))
    res.setdefault('Name', info.get('Name') or res.get('name', 'Weapon'))
    res.setdefault('Description', info.get('Description', ''))
    res.setdefault('Icon', info.get('Icon', ''))
    res.setdefault('Puzzle', info.get('Puzzle', ''))

    raw_traits = stats.get('Trait') if isinstance(stats.get('Trait'), list) else res.get('Trait', [])
    res['TraitDetails'] = parse_traits(raw_traits, use_cache=use_cache)

    if use_cache:
        _WEAPON_CACHE[cache_key] = res
        if isinstance(res.get('AbilityID'), int):
            _WEAPON_CACHE[res['AbilityID']] = res
        if res.get('Name'):
            _WEAPON_CACHE[str(res['Name']).strip().lower()] = res

    return res


def _lookup_unit_row(unit_name_or_id: Union[int, str], use_cache: bool = True) -> Optional[Dict[str, Any]]:
    if not _UNIT_RAW_BY_ID and not _UNIT_RAW_BY_NAME:
        rows = read_db('units', use_cache=use_cache)
        if isinstance(rows, list):
            _index_units_in_memory(rows)

    if isinstance(unit_name_or_id, int):
        return _UNIT_RAW_BY_ID.get(unit_name_or_id)
    return _UNIT_RAW_BY_NAME.get(str(unit_name_or_id).strip().lower())


def UnitConstruct(unit_name_or_id: Union[int, str, None], use_cache: bool = True) -> Optional[Dict[str, Any]]:
    if unit_name_or_id is None or unit_name_or_id == "" or (isinstance(unit_name_or_id, int) and unit_name_or_id <= 0):
        return None

    init_db()
    _ensure_seeded_once()

    _refresh_portraits_if_dirty()

    cache_key = unit_name_or_id.strip().lower() if isinstance(unit_name_or_id, str) else unit_name_or_id
    if use_cache and cache_key in _UNIT_CACHE:
        cached = _UNIT_CACHE[cache_key]
        return None if cached is _MISSING else cached

    unit_data = _lookup_unit_row(unit_name_or_id, use_cache=use_cache)
    if not isinstance(unit_data, dict):
        if use_cache:
            _UNIT_CACHE[cache_key] = _MISSING
        return None

    constructor = dict(unit_data)
    info = constructor.get('Information') if isinstance(constructor.get('Information'), dict) else {}
    raw_stats = constructor.get('Stats') if isinstance(constructor.get('Stats'), dict) else {}

    constructor['UnitID'] = info.get('UnitID') if info.get('UnitID') is not None else constructor.get('UnitID')
    constructor['Name'] = info.get('Name') or constructor.get('Name') or constructor.get('name', 'Unit')
    constructor['Nickname'] = info.get('Nickname', constructor['Name'])
    constructor['Class'] = info.get('Class', [])
    constructor['Gender'] = info.get('Gender', 0)

    portrait_lookup_key = constructor.get('key_name') or constructor.get('UnitID') or constructor['Name']
    portrait_asset = get_portrait_asset(portrait_lookup_key, use_cache=use_cache, check_fs=False)
    explicit_portrait = info.get('Portrait') or constructor.get('Portrait') or ''
    if explicit_portrait:
        constructor['Portrait'] = explicit_portrait
    elif portrait_asset and portrait_asset.get('primary_file'):
        constructor['Portrait'] = portrait_asset['primary_file']
    else:
        constructor.setdefault('Portrait', '')
    constructor['PortraitAssets'] = portrait_asset

    if 'Default' in raw_stats or 'Assigned' in raw_stats:
        default_stats = raw_stats.get('Default') if isinstance(raw_stats.get('Default'), dict) else {}
        assigned_stats = raw_stats.get('Assigned') if isinstance(raw_stats.get('Assigned'), dict) else {}

        total_stats = {
            'Health': default_stats.get('Health', 0) + assigned_stats.get('Health', 0),
            'Armor': default_stats.get('Armor', 0) + assigned_stats.get('Armor', 0),
            'Point': default_stats.get('Point', 0) + assigned_stats.get('Point', 0),
        }
        stats_copy = dict(raw_stats)
        stats_copy['Total'] = total_stats
        constructor['Stats'] = stats_copy

        ability_ids = list(default_stats.get('Abilities', [])) + list(assigned_stats.get('Abilities', []))
        raw_passives = (
            list(default_stats.get('Passive', []))
            + list(default_stats.get('Passives', []))
            + list(assigned_stats.get('Passive', []))
            + list(assigned_stats.get('Passives', []))
        )
    else:
        ability_ids = list(raw_stats.get('AbilityIDs', raw_stats.get('Abilities', [])))
        raw_passives = list(raw_stats.get('Passives', raw_stats.get('Passive', [])))

    abilities_data = []
    for ab_id in ability_ids:
        w = WeaponConstruct(ab_id, use_cache=use_cache)
        if w:
            abilities_data.append(w)
    constructor['Abilities'] = abilities_data
    constructor['AbilityIDs'] = ability_ids

    constructor['PassivesDetails'] = parse_traits(raw_passives, use_cache=use_cache)

    if use_cache:
        _UNIT_CACHE[cache_key] = constructor
        if isinstance(constructor.get('UnitID'), int):
            _UNIT_CACHE[constructor['UnitID']] = constructor
        if constructor.get('Name'):
            _UNIT_CACHE[str(constructor['Name']).strip().lower()] = constructor
        if constructor.get('key_name'):
            _UNIT_CACHE[str(constructor['key_name']).strip().lower()] = constructor

    return constructor


def get_unit_constructor(unit_id: int):
    """Alias backward compatibility."""
    return UnitConstruct(unit_id)


# -----------------------------------------------------------------------------
# 10. DYNAMIC SAVE SLOTS (1..10) & REALTIME DATA EDITOR (CACHE OVERWRITE + UI SYNC)
# -----------------------------------------------------------------------------

_DEFAULT_SAVE_TEMPLATE_FALLBACK: Dict[str, Any] = {
    "Name": "Save Slot [X]",
    "DateOfCreation": "00/00/0000",
    "Progression": {
        "Weapons": {
            "Warlord": [],
            "Chargeback": [],
            "Sparrow": [],
            "BattleAngel": [],
        },
        "Armor": [],
        "Almanac": [1000, 1001, 1002, 1003],
        "Campaign": [0],
    },
    "Currencies": {
        "Cash": 0,
        "Diamond": 0,
        "Blueprint": 0,
    },
    "Statistics": {
        "TotalKill": 0,
        "TotalDeath": 0,
        "TotalDefeat": 0,
        "TotalWin": 0,
    },
}


def _slot_key_from_index(slot_index: int) -> str:
    return f"SaveSlot_{slot_index}"


def _parse_slot_index(slot_name: str) -> Optional[int]:
    if isinstance(slot_name, str) and slot_name.startswith("SaveSlot_"):
        suffix = slot_name.split("_", 1)[1]
        if suffix.isdigit():
            idx = int(suffix)
            if 1 <= idx <= MAX_SAVE_SLOTS:
                return idx
    return None


def get_save_template() -> Dict[str, Any]:
    """Membaca blueprint SaveTemplate.json secara aman."""
    jm = get_json_manager()
    loaded = jm.load_config(
        SAVE_TEMPLATE_PATH,
        default=_DEFAULT_SAVE_TEMPLATE_FALLBACK,
        use_cache=True,
        copy_data=True,
    )
    if not isinstance(loaded, dict):
        return copy.deepcopy(_DEFAULT_SAVE_TEMPLATE_FALLBACK)
    return loaded


def _build_new_slot_payload(slot_index: int, custom_name: Optional[str] = None) -> Dict[str, Any]:
    """Mengkloning SaveTemplate.json dan mengisi placeholder [X] serta DateOfCreation."""
    payload = get_save_template()
    raw_name = (custom_name or "").strip()
    if raw_name:
        payload["Name"] = raw_name
    else:
        tpl_name = str(payload.get("Name") or "Save Slot [X]")
        payload["Name"] = tpl_name.replace("[X]", str(slot_index))

    if not payload.get("DateOfCreation") or payload.get("DateOfCreation") == "00/00/0000":
        payload["DateOfCreation"] = datetime.now().strftime("%d/%m/%Y")

    payload.setdefault("Progression", copy.deepcopy(_DEFAULT_SAVE_TEMPLATE_FALLBACK["Progression"]))
    payload.setdefault("Currencies", copy.deepcopy(_DEFAULT_SAVE_TEMPLATE_FALLBACK["Currencies"]))
    payload.setdefault("Statistics", copy.deepcopy(_DEFAULT_SAVE_TEMPLATE_FALLBACK["Statistics"]))
    return payload


def _hydrate_save_slots_cache(force_db: bool = False) -> Dict[int, Dict[str, Any]]:
    """Memuat seluruh SaveSlot yang ada di SQLite ke _SAVE_SLOTS_CACHE."""
    if _SAVE_SLOTS_CACHE and not force_db:
        return _SAVE_SLOTS_CACHE

    _SAVE_SLOTS_CACHE.clear()
    rows = Player.select().where(Player.sub_domain == 'SaveSlot')
    for row in rows:
        idx = _parse_slot_index(row.name)
        if idx is None:
            continue
        try:
            data = json.loads(row.attributes) if row.attributes else {}
        except (json.JSONDecodeError, TypeError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data["_slot_index"] = idx
        data["_slot_key"] = row.name
        _SAVE_SLOTS_CACHE[idx] = data

    return _SAVE_SLOTS_CACHE


def _ensure_default_save_slot():
    """Memastikan hanya Slot 1 default yang dibuat saat pertama kali database diinisialisasi."""
    try:
        existing = list(Player.select().where(Player.sub_domain == 'SaveSlot'))
        if not existing:
            slot1_data = _build_new_slot_payload(1)
            Player.create(
                sub_domain='SaveSlot',
                name=_slot_key_from_index(1),
                attributes=json.dumps(slot1_data),
            )
            slot1_data["_slot_index"] = 1
            slot1_data["_slot_key"] = _slot_key_from_index(1)
            _SAVE_SLOTS_CACHE[1] = slot1_data

        row = Settings.get_or_none((Settings.sub_domain == 'System') & (Settings.key == 'active_save_slot'))
        if row is None:
            Settings.create(sub_domain='System', key='active_save_slot', value=json.dumps(1))
    except Exception:
        pass


class RealtimeDataEditor:
    """
    Engine sinkronisasi data realtime:
    1. Menulis perubahan ke SQLite secara atomik.
    2. Menimpa (overwrite) cache RAM secara langsung tanpa stale read.
    3. Memancarkan notifikasi ke seluruh komponen UI yang terdaftar.
    """

    def __init__(self):
        self._observers: Dict[str, Callable[[Dict[str, Any]], None]] = {}
        self._auto_id_counter: int = 0

    def subscribe(
        self,
        callback: Callable[[Dict[str, Any]], None],
        observer_id: Optional[str] = None,
    ) -> str:
        """
        Mendaftarkan listener perubahan data.
        Gunakan `observer_id` tetap (misal 'main_menu_top_bar') agar re-init widget
        otomatis menimpa listener lama tanpa duplikasi.
        """
        if not observer_id:
            self._auto_id_counter += 1
            observer_id = f"obs_{self._auto_id_counter}"
        self._observers[observer_id] = callback
        return observer_id

    def unsubscribe(self, observer_id: str):
        self._observers.pop(observer_id, None)

    def notify(self, payload: Dict[str, Any]):
        for obs_id, cb in list(self._observers.items()):
            try:
                cb(payload)
            except Exception as exc:
                print(f"[RealtimeDataEditor] Observer '{obs_id}' error: {exc}")

    def overwrite_slot_cache(self, slot_index: int, slot_data: Dict[str, Any]):
        """Menimpa langsung cache RAM untuk slot tertentu dan menyegarkan _DB_CACHE."""
        cached_copy = copy.deepcopy(slot_data)
        cached_copy["_slot_index"] = slot_index
        cached_copy["_slot_key"] = _slot_key_from_index(slot_index)
        _SAVE_SLOTS_CACHE[slot_index] = cached_copy

        for key in list(_DB_CACHE.keys()):
            if key.startswith("player:"):
                del _DB_CACHE[key]

    def remove_slot_from_cache(self, slot_index: int):
        _SAVE_SLOTS_CACHE.pop(slot_index, None)
        for key in list(_DB_CACHE.keys()):
            if key.startswith("player:"):
                del _DB_CACHE[key]

    def edit_data(
        self,
        path: str,
        value: Any,
        slot_index: Optional[int] = None,
        mode: str = "set",
    ) -> bool:
        """
        Mengedit nilai pada Save Slot secara realtime via dot-path.
        Contoh:
            edit_data("Currencies.Cash", 2500)
            edit_data("Currencies.Diamond", 50, mode="add")
            edit_data("Name", "Commander Zero", slot_index=2)
            edit_data("Progression.Almanac", 1004, mode="append")
        """
        init_db()
        _ensure_seeded_once()

        target_idx = slot_index if slot_index is not None else get_active_slot_index()
        slots = _hydrate_save_slots_cache()
        if target_idx not in slots:
            return False

        updated = copy.deepcopy(slots[target_idx])
        parts = [p for p in path.split(".") if p]
        if not parts:
            return False

        curr: Any = updated
        for part in parts[:-1]:
            if not isinstance(curr.get(part), dict):
                curr[part] = {}
            curr = curr[part]

        leaf = parts[-1]
        old_val = copy.deepcopy(curr.get(leaf))

        if mode == "add":
            base_num = old_val if isinstance(old_val, (int, float)) else 0
            new_val = base_num + value
            if isinstance(new_val, (int, float)) and parts[0] == "Currencies":
                new_val = max(0, int(new_val))
        elif mode == "append":
            target_list = list(old_val) if isinstance(old_val, list) else []
            if value not in target_list:
                target_list.append(value)
            new_val = target_list
        elif mode == "remove":
            target_list = list(old_val) if isinstance(old_val, list) else []
            if value in target_list:
                target_list.remove(value)
            new_val = target_list
        else:
            new_val = value
            if isinstance(new_val, (int, float)) and parts[0] == "Currencies":
                new_val = max(0, int(new_val))

        curr[leaf] = new_val

        # 1. Simpan ke SQLite
        db_payload = {k: v for k, v in updated.items() if not k.startswith("_")}
        slot_key = _slot_key_from_index(target_idx)
        row = Player.get_or_none((Player.sub_domain == 'SaveSlot') & (Player.name == slot_key))
        if row is None:
            return False
        row.attributes = json.dumps(db_payload)
        row.save()

        # 2. Overwrite cache RAM secara langsung
        self.overwrite_slot_cache(target_idx, db_payload)

        # 3. Pancarkan perubahan ke seluruh UI yang sedang aktif
        active_idx = get_active_slot_index()
        self.notify({
            "event": "save_data_updated",
            "slot_index": target_idx,
            "is_active_slot": (target_idx == active_idx),
            "path": path,
            "top_key": parts[0],
            "old_value": old_val,
            "new_value": new_val,
            "slot_data": copy.deepcopy(_SAVE_SLOTS_CACHE[target_idx]),
        })
        return True


_REALTIME_DATA_EDITOR: Optional[RealtimeDataEditor] = None


def get_data_editor() -> RealtimeDataEditor:
    global _REALTIME_DATA_EDITOR
    if _REALTIME_DATA_EDITOR is None:
        _REALTIME_DATA_EDITOR = RealtimeDataEditor()
    return _REALTIME_DATA_EDITOR


def subscribe_data_change(
    callback: Callable[[Dict[str, Any]], None],
    observer_id: Optional[str] = None,
) -> str:
    return get_data_editor().subscribe(callback, observer_id=observer_id)


def unsubscribe_data_change(observer_id: str):
    get_data_editor().unsubscribe(observer_id)


def get_active_slot_index() -> int:
    """Mengembalikan indeks slot aktif (1..10)."""
    global _ACTIVE_SAVE_SLOT_INDEX
    init_db()
    _ensure_seeded_once()
    slots = _hydrate_save_slots_cache()

    if _ACTIVE_SAVE_SLOT_INDEX is not None and _ACTIVE_SAVE_SLOT_INDEX in slots:
        return _ACTIVE_SAVE_SLOT_INDEX

    row = Settings.get_or_none((Settings.sub_domain == 'System') & (Settings.key == 'active_save_slot'))
    saved_idx: Optional[int] = None
    if row and row.value is not None:
        try:
            parsed = json.loads(row.value)
            if isinstance(parsed, int):
                saved_idx = parsed
        except (json.JSONDecodeError, TypeError):
            pass

    if saved_idx in slots:
        _ACTIVE_SAVE_SLOT_INDEX = saved_idx
        return saved_idx

    fallback_idx = min(slots.keys()) if slots else 1
    _ACTIVE_SAVE_SLOT_INDEX = fallback_idx
    return fallback_idx


def list_save_slots() -> List[Dict[str, Any]]:
    """Mengembalikan seluruh save slot yang sudah dibuat (terurut 1..10)."""
    init_db()
    _ensure_seeded_once()
    slots = _hydrate_save_slots_cache()
    active_idx = get_active_slot_index()

    result: List[Dict[str, Any]] = []
    for idx in sorted(slots.keys()):
        item = copy.deepcopy(slots[idx])
        item["slot_index"] = idx
        item["slot_key"] = _slot_key_from_index(idx)
        item["is_active"] = (idx == active_idx)
        result.append(item)
    return result


def get_save_slot(slot_index: int) -> Optional[Dict[str, Any]]:
    init_db()
    _ensure_seeded_once()
    slots = _hydrate_save_slots_cache()
    data = slots.get(slot_index)
    if data is None:
        return None
    res = copy.deepcopy(data)
    res["slot_index"] = slot_index
    res["slot_key"] = _slot_key_from_index(slot_index)
    res["is_active"] = (slot_index == get_active_slot_index())
    return res


def get_active_save_slot() -> Dict[str, Any]:
    """Mengembalikan data lengkap Save Slot yang sedang aktif."""
    active_idx = get_active_slot_index()
    slot = get_save_slot(active_idx)
    if slot is not None:
        return slot
    _ensure_default_save_slot()
    _hydrate_save_slots_cache(force_db=True)
    return get_save_slot(1) or _build_new_slot_payload(1)


def create_save_slot(
    custom_name: Optional[str] = None,
    auto_select: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    Membuat Save Slot baru saat tombol [+] ditekan di ProfileFactory.
    Mengalokasikan nomor slot kosong terkecil antara 1..10.
    Mengembalikan None jika sudah mencapai batas 10 slot.
    """
    global _ACTIVE_SAVE_SLOT_INDEX
    init_db()
    _ensure_seeded_once()
    slots = _hydrate_save_slots_cache()

    if len(slots) >= MAX_SAVE_SLOTS:
        return None

    next_idx = next((i for i in range(1, MAX_SAVE_SLOTS + 1) if i not in slots), None)
    if next_idx is None:
        return None

    new_data = _build_new_slot_payload(next_idx, custom_name=custom_name)
    slot_key = _slot_key_from_index(next_idx)

    Player.create(
        sub_domain='SaveSlot',
        name=slot_key,
        attributes=json.dumps(new_data),
    )

    editor = get_data_editor()
    editor.overwrite_slot_cache(next_idx, new_data)

    if auto_select:
        _ACTIVE_SAVE_SLOT_INDEX = next_idx
        row, _ = Settings.get_or_create(sub_domain='System', key='active_save_slot')
        row.value = json.dumps(next_idx)
        row.save()
        clear_cache('settings')

    created_view = get_save_slot(next_idx)
    editor.notify({
        "event": "save_slot_created",
        "slot_index": next_idx,
        "is_active_slot": (next_idx == get_active_slot_index()),
        "path": "All",
        "top_key": "All",
        "slot_data": copy.deepcopy(created_view),
    })
    return created_view


def rename_save_slot(slot_index: int, new_name: str) -> bool:
    """Mengubah nama Save Slot dan langsung menyinkronkan DB, cache RAM, dan UI."""
    clean_name = (new_name or "").strip()
    if not clean_name:
        return False
    return get_data_editor().edit_data("Name", clean_name, slot_index=slot_index, mode="set")


def select_save_slot(slot_index: int) -> bool:
    """Mengganti Save Slot aktif dan langsung menyegarkan seluruh UI (termasuk Currency Main Menu)."""
    global _ACTIVE_SAVE_SLOT_INDEX
    init_db()
    _ensure_seeded_once()
    slots = _hydrate_save_slots_cache()
    if slot_index not in slots:
        return False

    _ACTIVE_SAVE_SLOT_INDEX = slot_index
    row, _ = Settings.get_or_create(sub_domain='System', key='active_save_slot')
    row.value = json.dumps(slot_index)
    row.save()
    clear_cache('settings')

    selected_view = get_save_slot(slot_index)
    get_data_editor().notify({
        "event": "active_slot_changed",
        "slot_index": slot_index,
        "is_active_slot": True,
        "path": "All",
        "top_key": "All",
        "slot_data": copy.deepcopy(selected_view),
    })
    return True


def delete_save_slot(slot_index: int) -> bool:
    """Menghapus Save Slot (minimal menyisakan 1 slot aktif)."""
    init_db()
    _ensure_seeded_once()
    slots = _hydrate_save_slots_cache()
    if slot_index not in slots or len(slots) <= 1:
        return False

    slot_key = _slot_key_from_index(slot_index)
    Player.delete().where((Player.sub_domain == 'SaveSlot') & (Player.name == slot_key)).execute()

    editor = get_data_editor()
    editor.remove_slot_from_cache(slot_index)

    if get_active_slot_index() == slot_index:
        remaining_idx = min(_SAVE_SLOTS_CACHE.keys())
        select_save_slot(remaining_idx)
    else:
        editor.notify({
            "event": "save_slot_deleted",
            "slot_index": slot_index,
            "is_active_slot": False,
            "path": "All",
            "top_key": "All",
            "slot_data": copy.deepcopy(get_active_save_slot()),
        })
    return True


def edit_save_data(
    path: str,
    value: Any,
    slot_index: Optional[int] = None,
    mode: str = "set",
) -> bool:
    """Shortcut publik RealtimeDataEditor.edit_data()."""
    return get_data_editor().edit_data(path=path, value=value, slot_index=slot_index, mode=mode)


def set_currency(currency_type: str, amount: int, slot_index: Optional[int] = None) -> bool:
    """Menimpa nilai Cash / Diamond / Blueprint secara realtime dan meng-update UI Main Menu."""
    canon = currency_type.strip().capitalize()
    if canon not in ("Cash", "Diamond", "Blueprint"):
        return False
    return edit_save_data(f"Currencies.{canon}", int(amount), slot_index=slot_index, mode="set")


def add_currency(currency_type: str, delta: int, slot_index: Optional[int] = None) -> bool:
    """Menambah/mengurangi Cash / Diamond / Blueprint secara realtime dan meng-update UI Main Menu."""
    canon = currency_type.strip().capitalize()
    if canon not in ("Cash", "Diamond", "Blueprint"):
        return False
    return edit_save_data(f"Currencies.{canon}", int(delta), slot_index=slot_index, mode="add")


def get_currency(currency_type: str, slot_index: Optional[int] = None) -> int:
    """Membaca jumlah Cash / Diamond / Blueprint dari cache Save Slot secara O(1)."""
    canon = currency_type.strip().capitalize()
    slot = get_save_slot(slot_index) if slot_index is not None else get_active_save_slot()
    if not slot:
        return 0
    currencies = slot.get("Currencies") if isinstance(slot.get("Currencies"), dict) else {}
    return int(currencies.get(canon, 0))


def get_all_currencies(slot_index: Optional[int] = None) -> Dict[str, int]:
    """Mengembalikan dictionary {'Blueprint': int, 'Diamond': int, 'Cash': int} dari Save Slot."""
    slot = get_save_slot(slot_index) if slot_index is not None else get_active_save_slot()
    currencies = (slot.get("Currencies") if isinstance(slot, dict) and isinstance(slot.get("Currencies"), dict) else {})
    return {
        "Blueprint": int(currencies.get("Blueprint", 0)),
        "Diamond": int(currencies.get("Diamond", 0)),
        "Cash": int(currencies.get("Cash", 0)),
    }