import os
import json
import time
import hashlib
from typing import Optional, Dict, Any, List
from .Config import (
    db,
    SEEDER_DIR,
    MUSIC_INDEX_PATH,
    SFX_INDEX_PATH,
    SCHEMA_VERSION,
)
from .Models import (
    Units,
    Weapons,
    Traits,
    Player,
    Settings,
    Music,
    SFX,
    SeederLog,
    MODEL_REGISTRY,
)
from .JSONManager import get_json_manager
from . import CacheEngine
from .PortraitScanner import _scan_matched_portrait_folders, _seed_portraits_from_scan
from .SaveSlots import _ensure_default_save_slot

_SCHEMA_SIG = f"{SCHEMA_VERSION}:composite_idx_v1"


def _migrate_schema():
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
        ("maps", "key_name", "VARCHAR(255) DEFAULT ''"),
        ("maps", "map_id", "INTEGER"),
    ]
    for table_name, col_name, col_def in migrations:
        try:
            cols = [col.name for col in db.get_columns(table_name)]
            if col_name not in cols:
                db.execute_sql(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
        except Exception:
            pass

    composite_indexes = [
        ("settings", "settings_sub_domain_key_uniq", '("sub_domain", "key")'),
        ("player", "player_sub_domain_name_uniq", '("sub_domain", "name")'),
        ("weapons", "weapons_sub_domain_name_uniq", '("sub_domain", "name")'),
    ]
    for tbl, idx_name, cols_sql in composite_indexes:
        try:
            db.execute_sql(
                f"DELETE FROM {tbl} WHERE id NOT IN ("
                f"SELECT MAX(id) FROM {tbl} GROUP BY {cols_sql[1:-1]})"
            )
            db.execute_sql(f'CREATE UNIQUE INDEX IF NOT EXISTS "{idx_name}" ON "{tbl}" {cols_sql}')
        except Exception:
            pass

    try:
        db.execute_sql("DROP TABLE IF EXISTS research")
        SeederLog.delete().where(SeederLog.domain_name == 'research').execute()
    except Exception:
        pass


def init_db():
    if CacheEngine._DB_INITIALIZED and not db.is_closed():
        return
    if db.is_closed():
        db.connect(reuse_if_open=True)

    need_schema_sync = True
    try:
        row = SeederLog.get_or_none(SeederLog.domain_name == '__schema__')
        if row is not None and row.content_hash == _SCHEMA_SIG:
            need_schema_sync = False
    except Exception:
        need_schema_sync = True

    if need_schema_sync:
        db.create_tables(list(MODEL_REGISTRY.values()), safe=True)
        _migrate_schema()
        SeederLog.insert(domain_name='__schema__', content_hash=_SCHEMA_SIG).on_conflict(
            conflict_target=[SeederLog.domain_name],
            update={SeederLog.content_hash: _SCHEMA_SIG},
        ).execute()

    CacheEngine._DB_INITIALIZED = True


def _ensure_seeded_once():
    if CacheEngine._AUTO_SEED_CHECKED:
        return
    CacheEngine._AUTO_SEED_CHECKED = True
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
    seed_domain('Maps', force=False)
    _ensure_default_save_slot()


def _compute_folder_hash(target_dir: str) -> str:
    hasher = hashlib.sha256()
    hasher.update(SCHEMA_VERSION.encode('utf-8'))
    if not os.path.isdir(target_dir):
        return ""
    try:
        entries = sorted(os.scandir(target_dir), key=lambda e: e.name)
    except OSError:
        return ""
    for entry in entries:
        if entry.name.endswith('.json') and entry.is_file():
            try:
                st = entry.stat()
                hasher.update(f"{entry.name}|{st.st_mtime_ns}|{st.st_size};".encode('utf-8'))
            except OSError:
                pass
    return hasher.hexdigest()


def _compute_file_hash(file_path: str) -> str:
    try:
        st = os.stat(file_path)
    except OSError:
        return ""
    hasher = hashlib.sha256()
    hasher.update(SCHEMA_VERSION.encode('utf-8'))
    hasher.update(f"{os.path.basename(file_path)}|{st.st_mtime_ns}|{st.st_size}".encode('utf-8'))
    return hasher.hexdigest()


def sync_portrait_assets(force: bool = False) -> bool:
    seed_domain('Portraits', force=force)
    return True


def sync_audio_indexes(force: bool = False):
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
    elif dom_key == 'maps':
        from .MapSeeder import sync_maps_domain
        sync_maps_domain(force=force)
        return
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

    CacheEngine.clear_cache(dom_key)
    if dom_key == 'portraits':
        CacheEngine._PORTRAIT_ACTIVE_HASH = current_hash
        CacheEngine._PORTRAIT_LAST_CHECK_TS = time.monotonic()
    elif dom_key == 'units' and CacheEngine._AUTO_SEED_CHECKED:
        seed_domain('Portraits', force=False)
    print(f"[Database] Domain '{domain_name}' synced into table '{model_cls._meta.table_name}'.")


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


CacheEngine.register_lifecycle_hooks(init_fn=init_db, seed_fn=_ensure_seeded_once)