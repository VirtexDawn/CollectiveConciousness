from __future__ import annotations

import os
from typing import Any, Dict, Optional

try:
    import pytmx  # type: ignore
except ImportError:
    pytmx = None


class TmxWorldAdapter:
    """Adapter opsional jika field `Information.TMX` diisi di database map."""

    @staticmethod
    def load_blueprint(tmx_path: str, pixels_per_unit: float = 64.0) -> Optional[Dict[str, Any]]:
        if not tmx_path or not os.path.exists(tmx_path) or pytmx is None:
            return None

        try:
            tmx_data = pytmx.TiledMap(tmx_path)
        except Exception as exc:
            print(f"[TmxWorldAdapter] Gagal membaca TMX '{tmx_path}': {exc}")
            return None

        ppu = max(8.0, float(pixels_per_unit))
        map_w_units = (tmx_data.width * tmx_data.tilewidth) / ppu
        half_span = map_w_units * 0.5
        platforms: Dict[str, Dict[str, Any]] = {}

        for obj_group in getattr(tmx_data, "objectgroups", []):
            layer_name = str(getattr(obj_group, "name", "")).lower()
            for idx, obj in enumerate(obj_group):
                oprops = getattr(obj, "properties", {}) or {}
                otype = str(getattr(obj, "type", "") or oprops.get("kind") or layer_name).lower()
                if "platform" in otype or "ground" in otype or "bridge" in otype:
                    oname = str(getattr(obj, "name", "") or f"TMXSeg_{idx}")
                    ox = ((obj.x + obj.width * 0.5) / ppu) - half_span
                    ow = max(0.25, obj.width / ppu)
                    platforms[oname] = {
                        "X": [ox - ow * 0.5, ox + ow * 0.5],
                        "Y": float(oprops.get("y", oprops.get("elevation", 0.0))),
                        "HalfDepth": float(oprops.get("half_depth", 1.45)),
                        "HasCarpet": bool(oprops.get("has_carpet", True)),
                    }

        return {"Platforms": platforms}