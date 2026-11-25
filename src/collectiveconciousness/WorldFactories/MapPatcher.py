from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from ..Database.Database import get_active_save_slot


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Menggabungkan dictionary secara rekursif seperti perilaku EditData/EditMap Content Patcher."""
    result = copy.deepcopy(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], val)
        else:
            result[key] = copy.deepcopy(val)
    return result


class MapPatchRegistry:
    """
    Content Patcher style registry untuk peta Combat & Exploration:
    - Membaca base JSON dari:
        * `Assets/Maps/Combat/*.json`      -> target key: `"Combat/<MapKey>"`
        * `Assets/Maps/Exploration/*.json` -> target key: `"Exploration/<MapKey>"`
    - Membaca patch JSON dari:
        * `Assets/Maps/Patches/*.json`
        * `Mods/**/content.json` atau `Mods/**/*.json` (opsional untuk mod eksternal)
    """

    def __init__(
        self,
        maps_root: Optional[str] = None,
        mods_root: Optional[str] = None,
    ):
        pkg_root = Path(__file__).resolve().parent.parent
        self.maps_root = Path(maps_root) if maps_root else (pkg_root / "Assets" / "Maps")
        self.combat_dir = self.maps_root / "Combat"
        self.exploration_dir = self.maps_root / "Exploration"
        self.patches_dir = self.maps_root / "Patches"
        self.mods_root = Path(mods_root) if mods_root else (pkg_root.parent.parent / "Mods")

        self._base_maps: Dict[str, Dict[str, Any]] = {}
        self._patches: List[Tuple[int, str, Dict[str, Any]]] = []
        self._custom_conditions: Dict[str, Callable[[Any], bool]] = {}
        self.reload()

    def register_condition(self, name: str, evaluator: Callable[[Any], bool]):
        """Mendaftarkan kondisi kustom untuk blok `"When"` di JSON patch."""
        self._custom_conditions[name] = evaluator

    def reload(self):
        """Memuat ulang seluruh JSON peta dan patch dari disk (mendukung hot-reload)."""
        self._base_maps.clear()
        self._patches.clear()

        self._scan_base_folder(self.combat_dir, prefix="Combat")
        self._scan_base_folder(self.exploration_dir, prefix="Exploration")
        self._scan_patch_folder(self.patches_dir)
        if self.mods_root.exists():
            self._scan_patch_folder(self.mods_root)

        self._patches.sort(key=lambda item: (item[0], item[1]))

    def _scan_base_folder(self, folder: Path, prefix: str):
        if not folder.exists():
            return
        for json_file in sorted(folder.glob("*.json")):
            data = self._read_json(json_file)
            if not isinstance(data, dict):
                continue

            # Jika file mengandung "Changes", perlakukan sebagai patch file
            if "Changes" in data and isinstance(data["Changes"], list):
                prio = int(data.get("Priority", 0))
                self._patches.append((prio, str(json_file), data))
                continue

            for map_key, map_body in data.items():
                if isinstance(map_body, dict):
                    full_target = f"{prefix}/{map_key}"
                    entry = copy.deepcopy(map_body)
                    entry.setdefault("_SourceFile", str(json_file))
                    entry.setdefault("_TargetKey", full_target)
                    self._base_maps[full_target] = entry

    def _scan_patch_folder(self, folder: Path):
        if not folder.exists():
            return
        for json_file in sorted(folder.rglob("*.json")):
            data = self._read_json(json_file)
            if isinstance(data, dict) and isinstance(data.get("Changes"), list):
                prio = int(data.get("Priority", 0))
                self._patches.append((prio, str(json_file), data))

    @staticmethod
    def _read_json(path: Path) -> Optional[Dict[str, Any]]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as exc:
            print(f"[MapPatcher] Gagal membaca JSON '{path}': {exc}")
            return None

    # ==========================================================================
    # EVALUASI KONDISI `"When"` (TERINTEGRASI DENGAN SAVE SLOT)
    # ==========================================================================
    def _evaluate_when(self, when_block: Optional[Dict[str, Any]]) -> bool:
        if not when_block or not isinstance(when_block, dict):
            return True

        slot = get_active_save_slot() or {}
        prog = slot.get("Progression") if isinstance(slot.get("Progression"), dict) else {}
        currencies = slot.get("Currencies") if isinstance(slot.get("Currencies"), dict) else {}
        stats = slot.get("Statistics") if isinstance(slot.get("Statistics"), dict) else {}

        for cond_key, expected in when_block.items():
            if cond_key in self._custom_conditions:
                if not self._custom_conditions[cond_key](expected):
                    return False
                continue

            if cond_key == "CampaignCompleted":
                completed = prog.get("Campaign", [])
                req_list = expected if isinstance(expected, list) else [expected]
                if not all(cid in completed for cid in req_list):
                    return False

            elif cond_key == "HasAlmanac":
                almanac = prog.get("Almanac", [])
                req_list = expected if isinstance(expected, list) else [expected]
                if not all(uid in almanac for uid in req_list):
                    return False

            elif cond_key == "MinCash":
                if int(currencies.get("Cash", 0)) < int(expected):
                    return False

            elif cond_key == "MinWins":
                if int(stats.get("TotalWin", 0)) < int(expected):
                    return False

            elif cond_key == "SaveName":
                if str(slot.get("Name", "")) != str(expected):
                    return False

        return True

    # ==========================================================================
    # RESOLUSI TARGET MAP + PENERAPAN SELURUH PATCH
    # ==========================================================================
    def list_maps(self, category: Optional[str] = None) -> List[str]:
        if not category:
            return sorted(self._base_maps.keys())
        prefix = f"{category.strip().capitalize()}/"
        return sorted(k for k in self._base_maps if k.startswith(prefix))

    def resolve_map(self, target: str) -> Optional[Dict[str, Any]]:
        """
        Mengembalikan dictionary JSON peta yang sudah digabung dengan seluruh patch aktif.
        Contoh target: `"Combat/CelestialSanctum"` atau `"Exploration/OuterCitadel"`.
        """
        normalized = self._normalize_target(target)
        resolved = copy.deepcopy(self._base_maps.get(normalized))

        for _, patch_file, patch_doc in self._patches:
            for change in patch_doc.get("Changes", []):
                if not isinstance(change, dict):
                    continue
                c_target = self._normalize_target(str(change.get("Target", "")))
                if c_target != normalized:
                    continue
                if not self._evaluate_when(change.get("When")):
                    continue

                action = str(change.get("Action", "EditMap")).strip()

                if action == "Load":
                    from_file = change.get("FromFile")
                    if isinstance(from_file, str):
                        candidate = Path(patch_file).parent / from_file
                        if not candidate.exists():
                            candidate = self.maps_root / from_file
                        loaded = self._read_json(candidate)
                        if isinstance(loaded, dict):
                            map_key = normalized.split("/", 1)[-1]
                            resolved = copy.deepcopy(loaded.get(map_key, loaded))
                            resolved["_TargetKey"] = normalized

                elif action == "Delete":
                    resolved = None

                elif action == "EditMap" and isinstance(resolved, dict):
                    resolved = self._apply_edit_map(resolved, change)

        return resolved

    @staticmethod
    def _apply_edit_map(target_doc: Dict[str, Any], change: Dict[str, Any]) -> Dict[str, Any]:
        # 1. Deep merge blok "Fields" (Information, Stage, Formations, Encounters, dll.)
        if isinstance(change.get("Fields"), dict):
            target_doc = _deep_merge(target_doc, change["Fields"])

        stage = target_doc.setdefault("Stage", {})

        # 2. Tambah / hapus Props
        if isinstance(change.get("AddProps"), list):
            props = stage.setdefault("Props", [])
            props.extend(copy.deepcopy(change["AddProps"]))

        if isinstance(change.get("RemovePropTypes"), list):
            rm_types = {str(t) for t in change["RemovePropTypes"]}
            stage["Props"] = [p for p in stage.get("Props", []) if str(p.get("Type")) not in rm_types]

        # 3. Tambah / edit Platforms (dictionary keyed by PlatformID)
        if isinstance(change.get("EditPlatforms"), dict):
            plats = stage.setdefault("Platforms", {})
            plats.update(copy.deepcopy(change["EditPlatforms"]))

        if isinstance(change.get("RemovePlatforms"), list):
            plats = stage.get("Platforms", {})
            for pid in change["RemovePlatforms"]:
                plats.pop(pid, None)

        # 4. Tambah / edit / hapus Triggers (dictionary keyed by TriggerID)
        if isinstance(change.get("EditTriggers"), dict):
            trigs = target_doc.setdefault("Triggers", {})
            target_doc["Triggers"] = _deep_merge(trigs, change["EditTriggers"])

        if isinstance(change.get("RemoveTriggers"), list):
            trigs = target_doc.get("Triggers", {})
            for tid in change["RemoveTriggers"]:
                trigs.pop(tid, None)

        # 5. Tambah / edit NPCs
        if isinstance(change.get("EditNPCs"), dict):
            npcs = target_doc.setdefault("NPCs", {})
            target_doc["NPCs"] = _deep_merge(npcs, change["EditNPCs"])

        return target_doc

    def _normalize_target(self, target: str) -> str:
        t = target.strip().replace("\\", "/")
        if "/" in t:
            cat, name = t.split("/", 1)
            return f"{cat.capitalize()}/{name}"
        if f"Combat/{t}" in self._base_maps:
            return f"Combat/{t}"
        if f"Exploration/{t}" in self._base_maps:
            return f"Exploration/{t}"
        return f"Combat/{t}"


# Singleton global agar bisa dipakai langsung oleh Builder, Menu, maupun Hot-Reload
_GLOBAL_PATCH_REGISTRY: Optional[MapPatchRegistry] = None


def get_map_registry() -> MapPatchRegistry:
    global _GLOBAL_PATCH_REGISTRY
    if _GLOBAL_PATCH_REGISTRY is None:
        _GLOBAL_PATCH_REGISTRY = MapPatchRegistry()
    return _GLOBAL_PATCH_REGISTRY