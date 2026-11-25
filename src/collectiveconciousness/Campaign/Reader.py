from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from ..Database.Database import write_db, read_db
except Exception:
    write_db = None  # type: ignore
    read_db = None  # type: ignore

DIFFICULTY_NAMES: Dict[int, str] = {
    0: "Tutorial",
    1: "Easy",
    2: "Medium",
    3: "Hard",
    4: "Insane",
}

_CAMPAIGN_CACHE_BY_ID: Dict[int, Dict[str, Any]] = {}
_SUBCAMPAIGN_CACHE: Dict[tuple[int, int], Dict[str, Any]] = {}


class CampaignReader:
    """Membaca & men-seed Campaign berbasis ID (`index.json`, SubCampaign `ID`, dan `Schema/<SchemaName>.json`)."""

    def __init__(self, campaign_dir: Optional[str] = None):
        if campaign_dir and os.path.isdir(campaign_dir):
            self.campaign_dir = Path(campaign_dir)
        else:
            base = Path(__file__).resolve().parent
            self.campaign_dir = base

    @staticmethod
    def _read_json(path: Path) -> Optional[Dict[str, Any]]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else None
        except Exception as exc:
            print(f"[CampaignReader] Gagal membaca '{path}': {exc}")
            return None

    @staticmethod
    def _normalize_difficulty(raw: Any) -> str:
        if isinstance(raw, int):
            return DIFFICULTY_NAMES.get(raw, "Medium")
        if isinstance(raw, str):
            if raw.isdigit():
                return DIFFICULTY_NAMES.get(int(raw), "Medium")
            return raw
        return "Medium"

    def load_campaigns(self) -> Dict[str, Any]:
        global _CAMPAIGN_CACHE_BY_ID, _SUBCAMPAIGN_CACHE
        _CAMPAIGN_CACHE_BY_ID.clear()
        _SUBCAMPAIGN_CACHE.clear()

        campaigns_out: Dict[str, Any] = {}
        if not self.campaign_dir.exists():
            return campaigns_out

        # Urutkan folder berdasarkan CampaignID di index.json
        entries: List[tuple[int, Path, Dict[str, Any]]] = []
        for folder in sorted(self.campaign_dir.iterdir()):
            if not folder.is_dir() or folder.name.startswith("__"):
                continue
            idx_file = folder / "index.json"
            if not idx_file.exists():
                continue
            idx_doc = self._read_json(idx_file)
            if not idx_doc:
                continue
            cid = int(idx_doc.get("CampaignID", len(entries)))
            entries.append((cid, folder, idx_doc))

        entries.sort(key=lambda item: item[0])

        for cid, folder, idx_doc in entries:
            camp_name = str(idx_doc.get("Name") or folder.name)
            sub_order: List[int] = [int(x) for x in idx_doc.get("SubCampaign", []) if str(x).isdigit()]

            # Kumpulkan seluruh SubCampaign JSON di folder ini berdasarkan ID
            sub_by_id: Dict[int, Dict[str, Any]] = {}
            for fp in sorted(folder.glob("*.json")):
                if fp.name.lower() == "index.json":
                    continue
                sub_doc = self._read_json(fp)
                if not sub_doc:
                    continue

                sid = int(sub_doc.get("ID", len(sub_by_id)))
                schema_name = str(sub_doc.get("SchemaName") or fp.stem)
                schema_path = folder / "Schema" / f"{schema_name}.json"
                schema_doc = self._read_json(schema_path) if schema_path.exists() else {}
                if not isinstance(schema_doc, dict):
                    schema_doc = {}

                thumb_name = sub_doc.get("ThumbnailName")
                thumb_path = str(folder / "Thumbnail" / str(thumb_name)) if thumb_name else None
                tmx_candidate = folder / "Maps" / f"{schema_name}.tmx"

                item: Dict[str, Any] = {
                    "id": sid,
                    "ID": sid,
                    "campaign_id": cid,
                    "CampaignID": cid,
                    "campaign_name": camp_name,
                    "title": str(sub_doc.get("Name") or fp.stem),
                    "difficulty": self._normalize_difficulty(sub_doc.get("Difficulty", 0)),
                    "difficulty_id": int(sub_doc.get("Difficulty", 0)) if str(sub_doc.get("Difficulty", 0)).isdigit() else 0,
                    "schema_name": schema_name,
                    "SchemaName": schema_name,
                    "schema": schema_doc,
                    "image_path": thumb_path if (thumb_path and os.path.exists(thumb_path)) else None,
                    "tmx_path": str(tmx_candidate) if tmx_candidate.exists() else None,
                }
                sub_by_id[sid] = item
                _SUBCAMPAIGN_CACHE[(cid, sid)] = copy.deepcopy(item)

            # Susun sesuai array urutan ID di index.json -> "SubCampaign": [0, 1]
            ordered_subs: List[Dict[str, Any]] = []
            seen_ids = set()
            for sid in sub_order:
                if sid in sub_by_id:
                    ordered_subs.append(sub_by_id[sid])
                    seen_ids.add(sid)
            for sid in sorted(sub_by_id.keys()):
                if sid not in seen_ids:
                    ordered_subs.append(sub_by_id[sid])

            camp_record = {
                "id": cid,
                "CampaignID": cid,
                "order": cid + 1,
                "title": camp_name,
                "subtitle": f"CAMPAIGN {cid:02d} // {len(ordered_subs)} OPERATIONS",
                "sub_campaigns": ordered_subs,
            }
            campaigns_out[camp_name] = camp_record
            _CAMPAIGN_CACHE_BY_ID[cid] = copy.deepcopy(camp_record)

            if write_db is not None:
                try:
                    write_db("campaigns", key=str(cid), value=camp_record)
                except Exception:
                    pass

        return campaigns_out


def get_campaign_by_id(campaign_id: int) -> Optional[Dict[str, Any]]:
    if not _CAMPAIGN_CACHE_BY_ID:
        CampaignReader().load_campaigns()
    rec = _CAMPAIGN_CACHE_BY_ID.get(int(campaign_id))
    return copy.deepcopy(rec) if rec else None


def get_subcampaign_by_id(campaign_id: int, sub_campaign_id: int) -> Optional[Dict[str, Any]]:
    if not _SUBCAMPAIGN_CACHE:
        CampaignReader().load_campaigns()
    rec = _SUBCAMPAIGN_CACHE.get((int(campaign_id), int(sub_campaign_id)))
    return copy.deepcopy(rec) if rec else None