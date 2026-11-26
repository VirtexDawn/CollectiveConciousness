import os
import re
from typing import Any, Dict, Tuple
from peewee import SqliteDatabase

# -----------------------------------------------------------------------------
# Path Config, Schema Version & SQLite Performance Pragmas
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
MAX_EQUIPPED_WEAPONS: int = 3
EQUIPPABLE_UNIT_KEYS: Tuple[str, ...] = ("Trooper", "Chargeback", "Sparrow", "BattleAngel")

SUPPORTED_IMAGE_EXTS: Tuple[str, ...] = ('.png', '.webp', '.jpg', '.jpeg', '.bmp')
PORTRAIT_PRIMARY_NAMES: Tuple[str, ...] = ('portrait',)

# -----------------------------------------------------------------------------
# Graphics Quality Presets (Auto-scaled for dGPU vs iGPU / Intel UHD)
# -----------------------------------------------------------------------------
GRAPHICS_QUALITY_LEVELS: Tuple[str, ...] = ("Auto", "Low", "Medium", "High")
DEFAULT_GRAPHICS_QUALITY: str = "Auto"

GRAPHICS_PRESETS: Dict[str, Dict[str, Any]] = {
    "Low": {
        "enable_shadows": False,
        "shadow_hz": 0,
        "post_scale": 0.5,
        "bloom_taps": 4,
        "enable_stone_noise": False,
        "max_particles": 24,
    },
    "Medium": {
        "enable_shadows": True,
        "shadow_hz": 10,
        "post_scale": 0.75,
        "bloom_taps": 4,
        "enable_stone_noise": True,
        "max_particles": 48,
    },
    "High": {
        "enable_shadows": True,
        "shadow_hz": 15,
        "post_scale": 1.0,
        "bloom_taps": 8,
        "enable_stone_noise": True,
        "max_particles": 72,
    },
}


def normalize_graphics_quality(value: Any) -> str:
    if isinstance(value, str):
        clean = value.strip().capitalize()
        if clean in GRAPHICS_QUALITY_LEVELS:
            return clean
    return DEFAULT_GRAPHICS_QUALITY


def resolve_graphics_quality(
    requested: Any,
    is_igpu: bool = False,
    is_software: bool = False,
) -> str:
    norm = normalize_graphics_quality(requested)
    if norm == "Auto":
        return "Low" if (is_igpu or is_software) else "High"
    return norm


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