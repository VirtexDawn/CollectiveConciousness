from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from . import CacheEngine
from .Config import ASSETS_DIR, SCHEMA_VERSION, db
from .JSONManager import get_json_manager
from .Models import Maps, SeederLog
from .SaveSlots import _get_slot_ref, subscribe_data_change
from .StorageIO import read_db


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


class MapDatabaseSeeder:
    def __init__(self, maps_root: Optional[Union[Path, str]] = None):
        self.maps_root = Path(maps_root) if maps_root else (Path(ASSETS_DIR) / "Maps")
        self.combat_dir = self.maps_root / "Combat"
        self.exploration_dir = self.maps_root / "Exploration"
        self.patches_dir = self.maps_root / "Patches"
        self._has_conditional_patches: Optional[bool] = None

    @staticmethod
    def _read_json_file(path: Path) -> Optional[Dict[str, Any]]:
        jm = get_json_manager()
        data = jm.load_config(str(path), default=None, use_cache=True, copy_data=False)
        return data if isinstance(data, dict) else None

    @staticmethod
    def _get_slot_condition_context() -> Dict[str, Any]:
        slot = _get_slot_ref() or {}
        prog = slot.get("Progression") if isinstance(slot.get("Progression"), dict) else {}
        currencies = slot.get("Currencies") if isinstance(slot.get("Currencies"), dict) else {}
        stats = slot.get("Statistics") if isinstance(slot.get("Statistics"), dict) else {}
        return {
            "Campaign": sorted(prog.get("Campaign", [])) if isinstance(prog.get("Campaign"), list) else [],
            "Almanac": sorted(prog.get("Almanac", [])) if isinstance(prog.get("Almanac"), list) else [],
            "Cash": int(currencies.get("Cash", 0)),
            "TotalWin": int(stats.get("TotalWin", 0)),
        }

    def has_conditional_patches(self) -> bool:
        if self._has_conditional_patches is not None:
            return self._has_conditional_patches
        for _, _, patch_doc in self._collect_patches():
            for change in patch_doc.get("Changes", []):
                if isinstance(change, dict) and change.get("When"):
                    self._has_conditional_patches = True
                    return True
        self._has_conditional_patches = False
        return False

    def compute_maps_hash(self) -> str:
        hasher = hashlib.sha256()
        hasher.update(SCHEMA_VERSION.encode("utf-8"))
        if self.maps_root.exists():
            for fp in sorted(self.maps_root.rglob("*.json")):
                rel = fp.relative_to(self.maps_root).as_posix()
                try:
                    st = fp.stat()
                    hasher.update(f"{rel}|{st.st_mtime_ns}|{st.st_size};".encode("utf-8"))
                except OSError:
                    pass
        if self.has_conditional_patches():
            ctx = self._get_slot_condition_context()
            hasher.update(json.dumps(ctx, sort_keys=True).encode("utf-8"))
        return hasher.hexdigest()

    def _collect_base_seeders(self) -> Dict[str, Dict[str, Any]]:
        seeded: Dict[str, Dict[str, Any]] = {}
        auto_id_counter = {"Combat": 1000, "Exploration": 3000}
        for category, folder in (("Combat", self.combat_dir), ("Exploration", self.exploration_dir)):
            if not folder.exists():
                continue
            for fp in sorted(folder.glob("*.json")):
                doc = self._read_json_file(fp)
                if not isinstance(doc, dict) or "Changes" in doc:
                    continue
                for map_key, body in doc.items():
                    if not isinstance(body, dict):
                        continue
                    target_key = f"{category}/{map_key}"
                    entry = copy.deepcopy(body)
                    info = entry.setdefault("Information", {})
                    if "MapID" not in info:
                        info["MapID"] = auto_id_counter[category]
                        auto_id_counter[category] += 1
                    else:
                        info["MapID"] = int(info["MapID"])
                    info.setdefault("Name", map_key)
                    info.setdefault("Category", category)
                    info.setdefault("MapKey", map_key)
                    info.setdefault("TargetKey", target_key)
                    seeded[target_key] = entry
        return seeded

    def _collect_patches(self) -> List[Tuple[int, Path, Dict[str, Any]]]:
        patches: List[Tuple[int, Path, Dict[str, Any]]] = []
        for folder in (self.combat_dir, self.exploration_dir, self.patches_dir):
            if not folder.exists():
                continue
            for fp in sorted(folder.rglob("*.json")):
                doc = self._read_json_file(fp)
                if isinstance(doc, dict) and isinstance(doc.get("Changes"), list):
                    patches.append((int(doc.get("Priority", 0)), fp, doc))
        patches.sort(key=lambda item: (item[0], str(item[1])))
        return patches

    @classmethod
    def _evaluate_when(cls, when_block: Optional[Dict[str, Any]]) -> bool:
        if not when_block or not isinstance(when_block, dict):
            return True
        ctx = cls._get_slot_condition_context()
        for cond, expected in when_block.items():
            if cond == "CampaignCompleted":
                done = ctx["Campaign"]
                reqs = expected if isinstance(expected, list) else [expected]
                if not all(cid in done for cid in reqs):
                    return False
            elif cond == "HasAlmanac":
                almanac = ctx["Almanac"]
                reqs = expected if isinstance(expected, list) else [expected]
                if not all(uid in almanac for uid in reqs):
                    return False
            elif cond == "MinCash":
                if ctx["Cash"] < int(expected):
                    return False
            elif cond == "MinWins":
                if ctx["TotalWin"] < int(expected):
                    return False
        return True

    @staticmethod
    def _apply_edit(doc: Dict[str, Any], change: Dict[str, Any]) -> Dict[str, Any]:
        if isinstance(change.get("Fields"), dict):
            doc = _deep_merge(doc, change["Fields"])
        stage = doc.setdefault("Stage", {})
        if isinstance(change.get("AddProps"), list):
            stage.setdefault("Props", []).extend(copy.deepcopy(change["AddProps"]))
        if isinstance(change.get("RemovePropTypes"), list):
            rm = {str(x) for x in change["RemovePropTypes"]}
            stage["Props"] = [p for p in stage.get("Props", []) if str(p.get("Type")) not in rm]
        if isinstance(change.get("EditPlatforms"), dict):
            stage.setdefault("Platforms", {}).update(copy.deepcopy(change["EditPlatforms"]))
        if isinstance(change.get("RemovePlatforms"), list):
            plats = stage.get("Platforms", {})
            for pid in change["RemovePlatforms"]:
                plats.pop(pid, None)
        if isinstance(change.get("EditTriggers"), dict):
            doc["Triggers"] = _deep_merge(doc.setdefault("Triggers", {}), change["EditTriggers"])
        if isinstance(change.get("RemoveTriggers"), list):
            trigs = doc.get("Triggers", {})
            for tid in change["RemoveTriggers"]:
                trigs.pop(tid, None)
        if isinstance(change.get("EditNPCs"), dict):
            doc["NPCs"] = _deep_merge(doc.setdefault("NPCs", {}), change["EditNPCs"])
        return doc

    def _hydrate_cache_from_db(self) -> Dict[str, Dict[str, Any]]:
        rows = read_db("maps", use_cache=True)
        if isinstance(rows, list):
            CacheEngine._index_maps_in_memory(rows)
            out: Dict[str, Dict[str, Any]] = {}
            for row in rows:
                t_key = row.get("name")
                if isinstance(t_key, str):
                    out[t_key] = row
                    CacheEngine._MAP_CACHE[(None, t_key.lower())] = row
                m_id = row.get("MapID")
                if isinstance(m_id, int):
                    CacheEngine._MAP_CACHE[(None, m_id)] = row
            return out
        return {}

    def sync_to_database(self, force: bool = True) -> Dict[str, Dict[str, Any]]:
        from .Seeder import init_db
        init_db()
        if force:
            self._has_conditional_patches = None
        current_hash = self.compute_maps_hash()
        log_entry = SeederLog.get_or_none(SeederLog.domain_name == "maps")
        if not force and log_entry is not None and log_entry.content_hash == current_hash:
            if not CacheEngine._MAP_RAW_BY_ID and not CacheEngine._MAP_RAW_BY_NAME:
                return self._hydrate_cache_from_db()
            return dict(CacheEngine._MAP_RAW_BY_NAME)

        maps_table = self._collect_base_seeders()
        patches = self._collect_patches()
        has_cond = False
        for _, patch_path, patch_doc in patches:
            for change in patch_doc.get("Changes", []):
                if not isinstance(change, dict):
                    continue
                if change.get("When"):
                    has_cond = True
                target = str(change.get("Target", "")).strip().replace("\\", "/")
                if not target or not self._evaluate_when(change.get("When")):
                    continue
                action = str(change.get("Action", "EditMap")).strip()
                if action == "Load":
                    from_file = change.get("FromFile")
                    if isinstance(from_file, str):
                        cand = patch_path.parent / from_file
                        if not cand.exists():
                            cand = self.maps_root / from_file
                        loaded = self._read_json_file(cand)
                        if isinstance(loaded, dict):
                            short_key = target.split("/", 1)[-1]
                            body = copy.deepcopy(loaded.get(short_key, loaded))
                            info = body.setdefault("Information", {})
                            if "MapID" in info:
                                info["MapID"] = int(info["MapID"])
                            info.setdefault("Name", short_key)
                            info.setdefault("Category", target.split("/", 1)[0])
                            info.setdefault("MapKey", short_key)
                            info.setdefault("TargetKey", target)
                            maps_table[target] = body
                elif action == "Delete":
                    maps_table.pop(target, None)
                elif action == "EditMap" and target in maps_table:
                    maps_table[target] = self._apply_edit(maps_table[target], change)

        self._has_conditional_patches = has_cond
        hydrated_rows: List[Dict[str, Any]] = []

        with db.atomic():
            existing_map = {r.name: r for r in Maps.select()}
            to_create: List[Maps] = []
            active_names = set()
            for target_key, map_record in maps_table.items():
                info = map_record.get("Information") if isinstance(map_record.get("Information"), dict) else {}
                parts = target_key.split("/", 1)
                sub_domain = str(info.get("Category") or (parts[0] if len(parts) > 1 else "Combat")).strip()
                key_name = str(info.get("MapKey") or (parts[-1] if parts[-1] else target_key)).strip()
                raw_mid = info.get("MapID")
                map_id = int(raw_mid) if isinstance(raw_mid, int) else None
                attr_payload = copy.deepcopy(map_record)
                attr_payload.setdefault("Key", key_name)
                attr_payload.setdefault("Name", info.get("Name", key_name))
                if map_id is not None:
                    attr_payload.setdefault("MapID", map_id)
                attr_str = json.dumps(attr_payload)
                active_names.add(target_key)
                row = existing_map.get(target_key)
                if row is None:
                    to_create.append(Maps(
                        sub_domain=sub_domain,
                        key_name=key_name,
                        name=target_key,
                        map_id=map_id,
                        attributes=attr_str,
                    ))
                elif (
                    row.sub_domain != sub_domain
                    or row.key_name != key_name
                    or row.map_id != map_id
                    or row.attributes != attr_str
                ):
                    row.sub_domain = sub_domain
                    row.key_name = key_name
                    row.map_id = map_id
                    row.attributes = attr_str
                    row.save()

                mem_row = {
                    "sub_domain": sub_domain,
                    "key_name": key_name,
                    "name": target_key,
                    "MapID": map_id,
                    **attr_payload,
                }
                hydrated_rows.append(mem_row)

            if to_create:
                Maps.bulk_create(to_create)
            if active_names:
                Maps.delete().where(~(Maps.name << list(active_names))).execute()
            else:
                Maps.delete().execute()
            if log_entry:
                log_entry.content_hash = current_hash
                log_entry.save()
            else:
                SeederLog.create(domain_name="maps", content_hash=current_hash)

        CacheEngine.clear_cache("maps")
        CacheEngine._index_maps_in_memory(hydrated_rows)
        for mem_row in hydrated_rows:
            t_key = mem_row.get("name")
            if isinstance(t_key, str):
                CacheEngine._MAP_CACHE[(None, t_key.lower())] = mem_row
            m_id = mem_row.get("MapID")
            if isinstance(m_id, int):
                CacheEngine._MAP_CACHE[(None, m_id)] = mem_row

        print(f"[Database] Domain 'Maps' synced into table '{Maps._meta.table_name}'.")
        return maps_table


_MAP_SEEDER: Optional[MapDatabaseSeeder] = None


def sync_maps_domain(force: bool = False) -> Dict[str, Dict[str, Any]]:
    global _MAP_SEEDER
    if _MAP_SEEDER is None:
        _MAP_SEEDER = MapDatabaseSeeder()
        try:
            subscribe_data_change(
                lambda payload: _MAP_SEEDER.sync_to_database(force=False)
                if _MAP_SEEDER.has_conditional_patches()
                and payload.get("event") in ("active_slot_changed", "save_slot_created", "campaign_updated")
                else None,
                observer_id="db_map_patch_sync",
            )
        except Exception:
            pass
    return _MAP_SEEDER.sync_to_database(force=force)


def init_map_database_seeder() -> MapDatabaseSeeder:
    sync_maps_domain(force=False)
    assert _MAP_SEEDER is not None
    return _MAP_SEEDER


def reseed_maps() -> Dict[str, Dict[str, Any]]:
    return sync_maps_domain(force=True)


def MapConstruct(
    map_ref: Union[int, str, None],
    category: Optional[str] = None,
    use_cache: bool = True,
) -> Optional[Dict[str, Any]]:
    if map_ref is None or map_ref == "" or (isinstance(map_ref, int) and map_ref <= 0):
        return None
    CacheEngine.ensure_db_ready()
    if not CacheEngine._MAP_RAW_BY_ID and not CacheEngine._MAP_RAW_BY_NAME:
        sync_maps_domain(force=False)
    cat_norm = category.strip().lower() if isinstance(category, str) and category.strip() else None
    ref_norm = (
        int(map_ref)
        if isinstance(map_ref, int) or (isinstance(map_ref, str) and map_ref.strip().isdigit())
        else str(map_ref).strip().replace("\\", "/").lower()
    )
    cache_key = (cat_norm, ref_norm)
    if use_cache and cache_key in CacheEngine._MAP_CACHE:
        cached = CacheEngine._MAP_CACHE[cache_key]
        return copy.deepcopy(cached) if isinstance(cached, dict) else None

    found: Optional[Dict[str, Any]] = None
    if isinstance(ref_norm, int):
        rec = CacheEngine._MAP_RAW_BY_ID.get(ref_norm)
        if isinstance(rec, dict):
            rec_cat = str(rec.get("sub_domain") or rec.get("Information", {}).get("Category", "")).lower()
            if cat_norm is None or rec_cat == cat_norm:
                found = rec

    if found is None and isinstance(ref_norm, str):
        candidates: List[str] = []
        if "/" in ref_norm:
            candidates.append(ref_norm)
        elif cat_norm:
            candidates.append(f"{cat_norm}/{ref_norm}")
        else:
            candidates.extend([f"combat/{ref_norm}", f"exploration/{ref_norm}", ref_norm])
        for cand in candidates:
            rec = CacheEngine._MAP_RAW_BY_NAME.get(cand)
            if isinstance(rec, dict):
                rec_cat = str(rec.get("sub_domain") or rec.get("Information", {}).get("Category", "")).lower()
                if cat_norm is None or rec_cat == cat_norm:
                    found = rec
                    break

    if found is None:
        if isinstance(ref_norm, int):
            db_res = read_db("maps", map_id=ref_norm, use_cache=use_cache)
            if isinstance(db_res, dict):
                found = db_res
        else:
            clean = str(map_ref).strip().replace("\\", "/")
            query_keys = [clean] if "/" in clean else (
                [f"{category.strip().capitalize()}/{clean}"] if category else [f"Combat/{clean}", f"Exploration/{clean}"]
            )
            for qk in query_keys:
                db_res = read_db("maps", name=qk, use_cache=use_cache)
                if isinstance(db_res, dict):
                    found = db_res
                    break

    if isinstance(found, dict):
        if use_cache:
            CacheEngine._MAP_CACHE[cache_key] = found
        return copy.deepcopy(found)
    return None