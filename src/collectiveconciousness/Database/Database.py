"""
Facade / Entrypoint Helper untuk paket Database.
Menyediakan seluruh API publik & internal dari sub-modul terpecah agar
kode legacy yang mengimpor dari `Database.py` tetap berfungsi 100%.
"""

from .MapSeeder import MapConstruct, init_map_database_seeder, reseed_maps
from . import CacheEngine
from .Config import (
    BASE_DIR,
    PACKAGE_DIR,
    PROJECT_ROOT,
    FACTORIES_DIR,
    ASSETS_DIR,
    DB_PATH,
    SEEDER_DIR,
    MUSIC_INDEX_PATH,
    SFX_INDEX_PATH,
    PORTRAIT_ASSETS_DIR,
    SAVE_TEMPLATE_PATH,
    SCHEMA_VERSION,
    MAX_SAVE_SLOTS,
    MAX_EQUIPPED_WEAPONS,
    EQUIPPABLE_UNIT_KEYS,
    SUPPORTED_IMAGE_EXTS,
    PORTRAIT_PRIMARY_NAMES,
    db,
    _PLACEHOLDER_PATTERN,
    _VALUE_SUFFIX_PATTERN,
    _MISSING,
)
from .JSONManager import (
    JSONManager,
    _SHARED_JSON_MANAGER,
    get_json_manager,
)
from .Models import (
    BaseModel,
    Units,
    Weapons,
    Traits,
    Player,
    Settings,
    Music,
    SFX,
    Portraits,
    SeederLog,
    MODEL_REGISTRY,
)
from .CacheEngine import (
    _DB_CACHE,
    _TRAIT_RAW_BY_ID,
    _TRAIT_RAW_BY_NAME,
    _TRAIT_CONSTRUCT_CACHE,
    _UNIT_RAW_BY_ID,
    _UNIT_RAW_BY_NAME,
    _UNIT_CACHE,
    _WEAPON_RAW_BY_ID,
    _WEAPON_RAW_BY_NAME,
    _WEAPON_CACHE,
    _MUSIC_RAW_BY_NAME,
    _SFX_RAW_BY_NAME,
    _PORTRAIT_RAW_BY_KEY,
    _PORTRAIT_RAW_BY_UNIT_ID,
    _PORTRAIT_RAW_BY_NAME,
    _PORTRAIT_CHECK_INTERVAL_SEC,
    _SAVE_SLOTS_CACHE,
    _notify_portrait_mapper_cache_clear,
    clear_cache,
    _index_traits_in_memory,
    _index_weapons_in_memory,
    _index_units_in_memory,
    _index_music_in_memory,
    _index_sfx_in_memory,
    _index_portraits_in_memory,
)
from .PortraitScanner import (
    _scan_matched_portrait_folders,
    _refresh_portraits_if_dirty,
    _seed_portraits_from_scan,
    get_portrait_asset,
    get_all_portrait_assets,
)
from .SaveSlots import (
    _DEFAULT_SAVE_TEMPLATE_FALLBACK,
    _slot_key_from_index,
    _parse_slot_index,
    get_save_template,
    _build_new_slot_payload,
    _hydrate_save_slots_cache,
    _ensure_default_save_slot,
    RealtimeDataEditor,
    _REALTIME_DATA_EDITOR,
    get_data_editor,
    subscribe_data_change,
    unsubscribe_data_change,
    get_active_slot_index,
    list_save_slots,
    get_save_slot,
    get_active_save_slot,
    create_save_slot,
    rename_save_slot,
    select_save_slot,
    delete_save_slot,
    edit_save_data,
    set_currency,
    add_currency,
    get_currency,
    get_all_currencies,
)
from .Seeder import (
    _migrate_schema,
    init_db,
    _ensure_seeded_once,
    _compute_folder_hash,
    _compute_file_hash,
    sync_portrait_assets,
    sync_audio_indexes,
    seed_domain,
    _iter_json_files,
    _seed_music,
    _seed_sfx,
    _seed_traits,
    _seed_units,
    _seed_weapons,
    _seed_player,
    _seed_settings,
)
from .StorageIO import (
    read_db,
    write_db,
)
from .LoadoutEngine import (
    _resolve_canonical_unit_key,
    _resolve_weapon_ability_id,
    _invalidate_unit_slot_cache,
    get_equipped_weapons,
    get_all_equipped_weapons,
    get_unit_weapon_loadout,
    set_unit_weapons,
    equip_weapon,
    unequip_weapon,
)
from .Constructors import (
    _format_stat_num,
    _clamp_trait_value,
    _lookup_trait_row,
    _render_trait_text,
    TraitConstruct,
    parse_traits,
    format_traits,
    _lookup_weapon_row,
    WeaponConstruct,
    _lookup_unit_row,
    UnitConstruct,
    get_unit_constructor,
    preload_database,
    setup_database,
)

# PEP 562 dynamic attribute lookup agar pembacaan flag primitif di `Database.*`
# selalu merefleksikan nilai live terbaru di `CacheEngine`.
_DYNAMIC_CACHE_ATTRS = {
    '_DB_INITIALIZED',
    '_IS_PRELOADED',
    '_AUTO_SEED_CHECKED',
    '_PORTRAIT_ACTIVE_HASH',
    '_PORTRAIT_LAST_CHECK_TS',
    '_ACTIVE_SAVE_SLOT_INDEX',
}


def __getattr__(name: str):
    if name in _DYNAMIC_CACHE_ATTRS:
        return getattr(CacheEngine, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    # Config & Connection
    'BASE_DIR',
    'PACKAGE_DIR',
    'PROJECT_ROOT',
    'FACTORIES_DIR',
    'ASSETS_DIR',
    'DB_PATH',
    'SEEDER_DIR',
    'MUSIC_INDEX_PATH',
    'SFX_INDEX_PATH',
    'PORTRAIT_ASSETS_DIR',
    'SAVE_TEMPLATE_PATH',
    'SCHEMA_VERSION',
    'MAX_SAVE_SLOTS',
    'MAX_EQUIPPED_WEAPONS',
    'EQUIPPABLE_UNIT_KEYS',
    'SUPPORTED_IMAGE_EXTS',
    'PORTRAIT_PRIMARY_NAMES',
    'db',
    # JSON Manager
    'JSONManager',
    'get_json_manager',
    # Models
    'BaseModel',
    'Units',
    'Weapons',
    'Traits',
    'Player',
    'Settings',
    'Music',
    'SFX',
    'Portraits',
    'SeederLog',
    'MODEL_REGISTRY',
    # Cache & Setup
    'clear_cache',
    'preload_database',
    'init_db',
    'setup_database',
    'seed_domain',
    'sync_audio_indexes',
    'sync_portrait_assets',
    # Read / Write API
    'read_db',
    'write_db',
    # Portrait Lookup
    'get_portrait_asset',
    'get_all_portrait_assets',
    # Constructors & Parsers
    'TraitConstruct',
    'parse_traits',
    'format_traits',
    'WeaponConstruct',
    'UnitConstruct',
    'get_unit_constructor',
    # Save Slots & Realtime Editor
    'get_save_template',
    'RealtimeDataEditor',
    'get_data_editor',
    'subscribe_data_change',
    'unsubscribe_data_change',
    'get_active_slot_index',
    'list_save_slots',
    'get_save_slot',
    'get_active_save_slot',
    'create_save_slot',
    'rename_save_slot',
    'select_save_slot',
    'delete_save_slot',
    'edit_save_data',
    'set_currency',
    'add_currency',
    'get_currency',
    'get_all_currencies',
    # Loadout Engine
    'get_equipped_weapons',
    'get_all_equipped_weapons',
    'get_unit_weapon_loadout',
    'set_unit_weapons',
    'equip_weapon',
    'unequip_weapon',
    'MapConstruct',
    'init_map_database_seeder',
    'reseed_maps',
]