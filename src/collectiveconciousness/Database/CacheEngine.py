import sys
import threading
from collections import OrderedDict
from typing import Optional, Dict, Any, Union, List, Tuple, Callable

# -----------------------------------------------------------------------------
# In-Memory O(1) Cache & Index Store (Pencegah Lag 60 FPS)
# -----------------------------------------------------------------------------
_DB_CACHE: Dict[str, Any] = {}

_TRAIT_RAW_BY_ID: Dict[int, Dict[str, Any]] = {}
_TRAIT_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_TRAIT_CONSTRUCT_CACHE: Dict[Tuple[Any, ...], Any] = {}

_UNIT_RAW_BY_ID: Dict[int, Dict[str, Any]] = {}
_UNIT_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_UNIT_CACHE: Dict[Union[int, str, Tuple[Any, ...]], Any] = {}

_WEAPON_RAW_BY_ID: Dict[int, Dict[str, Any]] = {}
_WEAPON_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_WEAPON_CACHE: Dict[Union[int, str], Any] = {}

_MUSIC_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_SFX_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}

# Lightweight Audio Caches (Hanya menyimpan instance C++ Pedalboard & SFX kecil)
_AUDIO_CACHE_LOCK = threading.RLock()
_PEDALBOARD_BOARD_CACHE: Dict[Tuple[str, str, str], Any] = {}
_SFX_RAW_AUDIO_CACHE: "OrderedDict[str, Tuple[Any, int]]" = OrderedDict()
_SFX_SOUND_CACHE: "OrderedDict[Tuple[str, str, float], Any]" = OrderedDict()

_PORTRAIT_RAW_BY_KEY: Dict[str, Dict[str, Any]] = {}
_PORTRAIT_RAW_BY_UNIT_ID: Dict[int, Dict[str, Any]] = {}
_PORTRAIT_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_PORTRAIT_ACTIVE_HASH: str = ""
_PORTRAIT_LAST_CHECK_TS: float = 0.0
_PORTRAIT_CHECK_INTERVAL_SEC: float = 0.25

_MAP_RAW_BY_ID: Dict[int, Dict[str, Any]] = {}
_MAP_RAW_BY_NAME: Dict[str, Dict[str, Any]] = {}
_MAP_CACHE: Dict[Union[int, str, Tuple[Any, ...]], Any] = {}

_SAVE_SLOTS_CACHE: Dict[int, Dict[str, Any]] = {}
_ACTIVE_SAVE_SLOT_INDEX: Optional[int] = None

_DB_INITIALIZED: bool = False
_IS_PRELOADED: bool = False
_IS_PRELOADING: bool = False
_AUTO_SEED_CHECKED: bool = False

_INIT_DB_HOOK: Optional[Callable[[], None]] = None
_ENSURE_SEEDED_HOOK: Optional[Callable[[], None]] = None
_READ_DB_HOOK: Optional[Callable[..., Any]] = None


def register_lifecycle_hooks(
    init_fn: Optional[Callable[[], None]] = None,
    seed_fn: Optional[Callable[[], None]] = None,
    read_fn: Optional[Callable[..., Any]] = None,
):
    global _INIT_DB_HOOK, _ENSURE_SEEDED_HOOK, _READ_DB_HOOK
    if init_fn is not None:
        _INIT_DB_HOOK = init_fn
    if seed_fn is not None:
        _ENSURE_SEEDED_HOOK = seed_fn
    if read_fn is not None:
        _READ_DB_HOOK = read_fn


def ensure_db_ready():
    """Memastikan database telah diinisialisasi dan di-seed tanpa circular import."""
    if _INIT_DB_HOOK is not None:
        _INIT_DB_HOOK()
    else:
        from .Seeder import init_db
        init_db()

    if _ENSURE_SEEDED_HOOK is not None:
        _ENSURE_SEEDED_HOOK()
    else:
        from .Seeder import _ensure_seeded_once
        _ensure_seeded_once()


def read_domain_cached(domain: str, *args, **kwargs):
    if _READ_DB_HOOK is not None:
        return _READ_DB_HOOK(domain, *args, **kwargs)
    from .StorageIO import read_db
    return read_db(domain, *args, **kwargs)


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


def clear_audio_dsp_cache(target: Optional[str] = None):
    """Membersihkan cache Pedalboard DSP di RAM."""
    with _AUDIO_CACHE_LOCK:
        if target in (None, 'sfx'):
            _SFX_RAW_AUDIO_CACHE.clear()
            _SFX_SOUND_CACHE.clear()
        if target is None:
            _PEDALBOARD_BOARD_CACHE.clear()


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
            clear_audio_dsp_cache('music')
        elif dom_key == 'sfx':
            _SFX_RAW_BY_NAME.clear()
            clear_audio_dsp_cache('sfx')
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
        elif dom_key == 'maps':
            _MAP_RAW_BY_ID.clear()
            _MAP_RAW_BY_NAME.clear()
            _MAP_CACHE.clear()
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
        clear_audio_dsp_cache(None)
        _PORTRAIT_RAW_BY_KEY.clear()
        _PORTRAIT_RAW_BY_UNIT_ID.clear()
        _PORTRAIT_RAW_BY_NAME.clear()
        _PORTRAIT_ACTIVE_HASH = ""
        _PORTRAIT_LAST_CHECK_TS = 0.0
        _SAVE_SLOTS_CACHE.clear()
        _ACTIVE_SAVE_SLOT_INDEX = None
        _notify_portrait_mapper_cache_clear()
        _MAP_RAW_BY_ID.clear()
        _MAP_RAW_BY_NAME.clear()
        _MAP_CACHE.clear()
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


def _index_maps_in_memory(rows: List[Dict[str, Any]]):
    _MAP_RAW_BY_ID.clear()
    _MAP_RAW_BY_NAME.clear()
    for item in rows:
        info = item.get('Information') if isinstance(item.get('Information'), dict) else {}
        m_id = item.get('MapID') if item.get('MapID') is not None else info.get('MapID')
        if isinstance(m_id, int):
            _MAP_RAW_BY_ID[m_id] = item

        target_key = item.get('name') or info.get('TargetKey')
        map_key = item.get('key_name') or info.get('MapKey')
        display_name = info.get('Name')

        if target_key and isinstance(target_key, str):
            _MAP_RAW_BY_NAME[target_key.strip().lower()] = item
        for alias in (map_key, display_name):
            if alias and isinstance(alias, str):
                _MAP_RAW_BY_NAME.setdefault(alias.strip().lower(), item)