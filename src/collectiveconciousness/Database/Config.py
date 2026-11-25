import os
import re
from typing import Tuple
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