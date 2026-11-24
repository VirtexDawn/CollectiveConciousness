import os
import json
import time
import hashlib
from typing import Optional, Dict, Any, List, Tuple, Union
from .Config import (
    db,
    SCHEMA_VERSION,
    PORTRAIT_ASSETS_DIR,
    SUPPORTED_IMAGE_EXTS,
    PORTRAIT_PRIMARY_NAMES,
)
from .Models import Units, Portraits, SeederLog
from . import CacheEngine


def _scan_matched_portrait_folders() -> Tuple[str, Dict[str, Dict[str, Any]]]:
    """
    Memindai `src/collectiveconciousness/Assets/Portrait/` dan hanya memproses subfolder
    yang namanya sama dengan `key_name` pada tabel `Units`.
    Mengembalikan `(combined_sha256_hash, {unit_key_name: metadata_dict})`.
    """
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
    CacheEngine._PORTRAIT_ACTIVE_HASH = final_hash
    CacheEngine._PORTRAIT_LAST_CHECK_TS = time.monotonic()
    return final_hash, matched_entries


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


def _refresh_portraits_if_dirty() -> bool:
    """
    Memeriksa perubahan file di dalam folder `Assets/Portrait/<KeyName>` secara ringan.
    Jika ada aset yang diganti/ditambah/dihapus, langsung menyinkronkan DB & cache RAM.
    """
    now = time.monotonic()
    if (
        CacheEngine._PORTRAIT_ACTIVE_HASH
        and (now - CacheEngine._PORTRAIT_LAST_CHECK_TS) < CacheEngine._PORTRAIT_CHECK_INTERVAL_SEC
    ):
        return False

    prev_hash = CacheEngine._PORTRAIT_ACTIVE_HASH
    current_hash, matched_entries = _scan_matched_portrait_folders()
    if prev_hash and current_hash == prev_hash:
        return False

    log_entry = SeederLog.get_or_none(SeederLog.domain_name == 'portraits')
    if log_entry is not None and log_entry.content_hash == current_hash:
        if not CacheEngine._PORTRAIT_RAW_BY_KEY and matched_entries:
            rows = CacheEngine.read_domain_cached('portraits', use_cache=True, check_fs=False)
            if isinstance(rows, list):
                CacheEngine._index_portraits_in_memory(rows)
        return False

    with db.atomic():
        _seed_portraits_from_scan(matched_entries)
        if log_entry:
            log_entry.content_hash = current_hash
            log_entry.save()
        else:
            SeederLog.create(domain_name='portraits', content_hash=current_hash)

    CacheEngine.clear_cache('portraits')
    CacheEngine._PORTRAIT_ACTIVE_HASH = current_hash
    CacheEngine._PORTRAIT_LAST_CHECK_TS = time.monotonic()
    rows = CacheEngine.read_domain_cached('portraits', use_cache=True, check_fs=False)
    if isinstance(rows, list):
        CacheEngine._index_portraits_in_memory(rows)
    return True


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

    CacheEngine.ensure_db_ready()

    if check_fs:
        _refresh_portraits_if_dirty()

    if not CacheEngine._PORTRAIT_RAW_BY_KEY and not CacheEngine._PORTRAIT_RAW_BY_UNIT_ID:
        rows = CacheEngine.read_domain_cached('portraits', use_cache=use_cache, check_fs=False)
        if isinstance(rows, list):
            CacheEngine._index_portraits_in_memory(rows)

    if isinstance(identifier, int):
        return CacheEngine._PORTRAIT_RAW_BY_UNIT_ID.get(identifier)

    clean = str(identifier).strip()
    if clean.isdigit():
        found = CacheEngine._PORTRAIT_RAW_BY_UNIT_ID.get(int(clean))
        if found:
            return found

    low = clean.lower()
    return CacheEngine._PORTRAIT_RAW_BY_KEY.get(low) or CacheEngine._PORTRAIT_RAW_BY_NAME.get(low)


def get_all_portrait_assets(use_cache: bool = True, check_fs: bool = True) -> List[Dict[str, Any]]:
    """Mengembalikan seluruh daftar cache folder Portrait yang cocok dengan `Units.key_name`."""
    rows = CacheEngine.read_domain_cached('portraits', use_cache=use_cache, check_fs=check_fs)
    return rows if isinstance(rows, list) else []