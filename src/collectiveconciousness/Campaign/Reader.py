import os
import json
from typing import Dict, List, Optional, Any


DIFFICULTY_MAP: Dict[int, str] = {
    0: "Tutorial",
    1: "Easy",
    2: "Medium",
    3: "Hard",
    4: "Insane",
}

DEFAULT_SECTION_COLORS = [
    (80, 220, 120),   # CampaignID 0 (Tutorial)
    (80, 200, 240),   # CampaignID 1 (Combat Tractors)
    (245, 190, 65),   # CampaignID 2
    (235, 95, 95),    # CampaignID 3
    (195, 130, 245),  # CampaignID 4
]


class CampaignReader:
    """Membaca struktur folder Campaign, Sub-Campaign, Thumbnail, dan Schema secara dinamis."""

    def __init__(self, campaign_dir: Optional[str] = None):
        self.campaign_dir = campaign_dir or os.path.dirname(os.path.abspath(__file__))
        self._campaigns_cache: Optional[Dict[str, Dict[str, Any]]] = None

    def _read_json_file(self, filepath: str) -> Optional[Dict[str, Any]]:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else None
        except Exception as e:
            print(f"[CampaignReader] Warning: Gagal membaca JSON '{filepath}': {e}")
            return None

    def _resolve_difficulty(self, raw_diff: Any, campaign_name: str) -> str:
        """Mengonversi integer Difficulty (0-4) menjadi label string."""
        if isinstance(raw_diff, int) and not isinstance(raw_diff, bool):
            return DIFFICULTY_MAP.get(raw_diff, "Medium")

        if isinstance(raw_diff, str):
            cleaned = raw_diff.strip()
            if cleaned.isdigit():
                return DIFFICULTY_MAP.get(int(cleaned), "Medium")
            if cleaned:
                return cleaned

        return "Tutorial" if campaign_name.lower() == "tutorial" else "Medium"

    def _resolve_thumbnail_path(self, folder_path: str, thumbnail_name: str) -> Optional[str]:
        if not thumbnail_name:
            return None

        thumb_path = os.path.join(folder_path, "Thumbnail", thumbnail_name)
        if os.path.exists(thumb_path):
            return thumb_path

        direct_path = os.path.join(folder_path, thumbnail_name)
        if os.path.exists(direct_path):
            return direct_path

        return thumb_path

    def _resolve_schema_path(self, folder_path: str, schema_name: str) -> Optional[str]:
        """Mencari file schema di dalam subfolder Schema/ milik campaign."""
        if not schema_name:
            return None

        schema_dir = os.path.join(folder_path, "Schema")
        candidates = [schema_name]
        if not schema_name.lower().endswith(".json"):
            candidates.append(f"{schema_name}.json")

        for filename in candidates:
            full_path = os.path.join(schema_dir, filename)
            if os.path.exists(full_path):
                return full_path

        return os.path.join(schema_dir, f"{schema_name}.json")

    def load_campaigns(self, force_reload: bool = False) -> Dict[str, Dict[str, Any]]:
        """
        Memindai seluruh folder di dalam direktori Campaign.
        Folder dengan `index.json` dijadikan Section, dan JSON lainnya menjadi SubSection.
        """
        if self._campaigns_cache is not None and not force_reload:
            return self._campaigns_cache

        if not os.path.exists(self.campaign_dir):
            print(f"[CampaignReader] Warning: Direktori '{self.campaign_dir}' tidak ditemukan.")
            self._campaigns_cache = {}
            return self._campaigns_cache

        parsed_campaigns: List[Dict[str, Any]] = []

        for entry_name in os.listdir(self.campaign_dir):
            folder_path = os.path.join(self.campaign_dir, entry_name)
            if not os.path.isdir(folder_path) or entry_name.startswith((".", "__")):
                continue

            index_path = os.path.join(folder_path, "index.json")
            if not os.path.exists(index_path):
                alt_index_path = os.path.join(folder_path, "index.js")
                if os.path.exists(alt_index_path):
                    index_path = alt_index_path
                else:
                    continue

            index_data = self._read_json_file(index_path)
            if not index_data:
                continue

            campaign_name = index_data.get("Name", entry_name)
            campaign_id = index_data.get("CampaignID", 999)
            sub_id_order = index_data.get("SubCampaign", [])

            sub_by_id: Dict[Any, Dict[str, Any]] = {}
            extra_subs: List[Dict[str, Any]] = []

            for file_name in os.listdir(folder_path):
                if not file_name.endswith(".json") or file_name.lower() == "index.json":
                    continue

                sub_file_path = os.path.join(folder_path, file_name)
                sub_data = self._read_json_file(sub_file_path)
                if not sub_data:
                    continue

                sub_id = sub_data.get("ID")
                sub_title = sub_data.get("Name", os.path.splitext(file_name)[0])
                thumb_name = sub_data.get("ThumbnailName", "")
                schema_name = sub_data.get("SchemaName", "")
                raw_difficulty = sub_data.get("Difficulty")

                sub_entry = {
                    "id": sub_id,
                    "title": sub_title,
                    "difficulty_level": raw_difficulty if isinstance(raw_difficulty, int) else None,
                    "difficulty": self._resolve_difficulty(raw_difficulty, campaign_name),
                    "thumbnail_name": thumb_name,
                    "image_path": self._resolve_thumbnail_path(folder_path, thumb_name),
                    "schema_name": schema_name,
                    "schema_path": self._resolve_schema_path(folder_path, schema_name),
                    "json_path": sub_file_path,
                    "raw_data": sub_data,
                }

                if sub_id is not None:
                    sub_by_id[sub_id] = sub_entry
                else:
                    extra_subs.append(sub_entry)

            ordered_subs: List[Dict[str, Any]] = []
            used_ids = set()

            if isinstance(sub_id_order, list):
                for target_id in sub_id_order:
                    if target_id in sub_by_id:
                        ordered_subs.append(sub_by_id[target_id])
                        used_ids.add(target_id)

            for sid in sorted(k for k in sub_by_id.keys() if k not in used_ids):
                ordered_subs.append(sub_by_id[sid])
            ordered_subs.extend(extra_subs)

            default_color = (
                DEFAULT_SECTION_COLORS[campaign_id % len(DEFAULT_SECTION_COLORS)]
                if isinstance(campaign_id, int)
                else (80, 200, 240)
            )
            subtitle = index_data.get("Subtitle") or f"{len(ordered_subs)} Mission{'s' if len(ordered_subs) != 1 else ''}"

            parsed_campaigns.append({
                "campaign_id": campaign_id,
                "folder_name": entry_name,
                "title": campaign_name,
                "subtitle": subtitle,
                "icon": index_data.get("Icon", "[C]"),
                "color": index_data.get("Color", list(default_color)),
                "sub_campaigns": ordered_subs,
            })

        parsed_campaigns.sort(key=lambda item: item["campaign_id"] if isinstance(item["campaign_id"], int) else 999)

        self._campaigns_cache = {
            camp["title"]: camp for camp in parsed_campaigns
        }
        return self._campaigns_cache