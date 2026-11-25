import json
from typing import Dict, List, Any
from ...Database.PortraitMapper import get_portrait_mapper
from ...Database.Database import read_db, UnitConstruct

NO_DESCRIPTION_PLACEHOLDER: str = "no description available"


def _extract_non_empty_desc(source: Any) -> str:
    """Mencari string deskripsi tidak kosong dari dict unit, nested Information, atau JSON attributes."""
    if isinstance(source, str):
        stripped = source.strip()
        if stripped.startswith("{"):
            try:
                source = json.loads(stripped)
            except Exception:
                return ""
        else:
            return ""

    if not isinstance(source, dict):
        return ""

    desc_keys = ("Description", "description", "Lore", "lore", "Bio", "bio", "Summary", "summary")

    # 1. Cek langsung pada root dictionary
    for key in desc_keys:
        val = source.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()

    # 2. Cek pada nested dict 'Information' (struktur standar SQLite units.attributes)
    info = source.get("Information")
    if isinstance(info, dict):
        for key in desc_keys:
            val = info.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()

    # 3. Cek jika masih berupa kolom mentah 'attributes' (dict atau JSON string)
    raw_attrs = source.get("attributes")
    if raw_attrs:
        parsed_attrs = raw_attrs
        if isinstance(raw_attrs, str):
            try:
                parsed_attrs = json.loads(raw_attrs)
            except Exception:
                parsed_attrs = None
        if isinstance(parsed_attrs, dict):
            return _extract_non_empty_desc(parsed_attrs)

    return ""


def resolve_unit_description(*sources: Any, placeholder: str = NO_DESCRIPTION_PLACEHOLDER) -> str:
    """Mengembalikan deskripsi unit dari database jika ada, atau placeholder jika kosong."""
    for src in sources:
        found = _extract_non_empty_desc(src)
        if found:
            return found
    return placeholder


def normalize_db_items(raw: Any) -> List[Dict]:
    if isinstance(raw, list):
        return [r for r in raw if isinstance(r, dict)]
    if isinstance(raw, dict):
        if "sub_domain" in raw:
            return [raw]
        out = []
        for v in raw.values():
            if isinstance(v, list):
                out.extend(x for x in v if isinstance(x, dict))
            elif isinstance(v, dict):
                out.append(v)
        return out
    return []


def load_almanac_units() -> List[Dict[str, Any]]:
    decal_mgr = get_portrait_mapper()
    raw_entries: List[Dict[str, Any]] = []
    try:
        raw_entries = normalize_db_items(read_db("research"))
    except Exception:
        raw_entries = []

    if not raw_entries:
        try:
            for u in normalize_db_items(read_db("units")):
                raw_entries.append({
                    "id": u.get("id"),
                    "name": u.get("Name") or u.get("name"),
                    "sub_domain": u.get("sub_domain") or "Unit",
                    "unlocked": True,
                    "UnitID": u.get("UnitID") or u.get("unit_id"),
                    "Portrait": u.get("Portrait", ""),
                    "attributes": u.get("attributes", {}),
                    "Description": resolve_unit_description(u, placeholder=""),
                })
        except Exception:
            pass

    almanac_units: List[Dict[str, Any]] = []
    seen_keys = set()
    for r in raw_entries:
        raw_name = r.get("name") or r.get("Name") or "Unit"
        unit_id = r.get("UnitID") or r.get("unit_id") or 0
        dedup_key = f"id_{unit_id}" if unit_id else str(raw_name).strip().lower()
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        c_data = (UnitConstruct(unit_id) if unit_id else None) or UnitConstruct(raw_name) or {}
        if not isinstance(c_data, dict):
            c_data = {}

        display_name = c_data.get("Name") or raw_name
        portrait_url = r.get("Portrait") or c_data.get("Portrait") or ""
        cat = str(r.get("sub_domain") or c_data.get("sub_domain") or "Combat").strip()
        desc_val = resolve_unit_description(r, c_data, placeholder=NO_DESCRIPTION_PLACEHOLDER)

        entry_dict: Dict[str, Any] = {
            "id": r.get("id"),
            "raw_key": raw_name,
            "name": display_name,
            "Name": display_name,
            "sub_domain": cat,
            "Description": desc_val,
            "Unlocked": bool(r.get("unlocked", r.get("Unlocked", True))),
            "UnitID": c_data.get("UnitID", unit_id),
            "Portrait": portrait_url,
            "image_path": decal_mgr.resolve_portrait_path({
                "Name": display_name,
                "raw_key": raw_name,
                "Portrait": portrait_url,
                "sub_domain": cat,
            }),
        }
        for k, v in c_data.items():
            if k in ("Description", "description"):
                continue
            if k not in entry_dict:
                entry_dict[k] = v

        # Sinkronkan nested Information["Description"] agar konsisten saat dibaca ulang
        if isinstance(entry_dict.get("Information"), dict):
            entry_dict["Information"] = dict(entry_dict["Information"])
            entry_dict["Information"]["Description"] = desc_val

        almanac_units.append(entry_dict)

    almanac_units.sort(key=lambda u: int(u.get("UnitID") or 9999))
    return almanac_units