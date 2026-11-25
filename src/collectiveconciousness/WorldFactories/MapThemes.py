from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Dict, Tuple


@dataclass(frozen=True)
class EnvironmentTheme:
    """Konfigurasi atmosfer, pencahayaan, kabut kedalaman, dan parameter shader 2.5D."""
    theme_id: str = "celestial_ruins"
    sky_top_color: Tuple[float, float, float] = (0.28, 0.33, 0.42)
    sky_horizon_color: Tuple[float, float, float] = (0.88, 0.78, 0.56)
    fog_color: Tuple[float, float, float] = (0.64, 0.62, 0.58)
    fog_density: float = 0.042

    ring_style: str = "portal"  # "portal" | "solar" | "eclipse" | "none"
    ring_center_y: float = 2.65
    ring_outer_radius: float = 3.35
    ring_inner_radius: float = 2.45
    ring_color_outer: Tuple[float, float, float] = (0.92, 0.24, 0.14)
    ring_color_inner: Tuple[float, float, float] = (0.98, 0.82, 0.24)

    stone_top: Tuple[float, float, float] = (0.52, 0.50, 0.54)
    stone_front: Tuple[float, float, float] = (0.46, 0.45, 0.49)
    underbelly_color: Tuple[float, float, float] = (0.24, 0.24, 0.28)
    carpet_color: Tuple[float, float, float] = (0.58, 0.14, 0.16)
    trim_gold: Tuple[float, float, float] = (0.86, 0.68, 0.24)
    pillar_primary: Tuple[float, float, float] = (0.45, 0.44, 0.48)
    pillar_secondary: Tuple[float, float, float] = (0.31, 0.30, 0.35)
    foliage_primary: Tuple[float, float, float] = (0.24, 0.36, 0.18)
    foliage_secondary: Tuple[float, float, float] = (0.14, 0.22, 0.10)

    bloom_threshold: float = 0.62
    bloom_intensity: float = 0.45
    sunbeam_intensity: float = 0.032

    @classmethod
    def from_dict(cls, data: Dict[str, Any], base: "EnvironmentTheme | None" = None) -> "EnvironmentTheme":
        ref = base or cls()
        kwargs: Dict[str, Any] = {}
        for field_name in ref.__dataclass_fields__:
            if field_name in data and data[field_name] is not None:
                val = data[field_name]
                if isinstance(val, list) and len(val) == 3:
                    val = (float(val[0]), float(val[1]), float(val[2]))
                kwargs[field_name] = val
        return replace(ref, **kwargs)


BUILTIN_THEMES: Dict[str, EnvironmentTheme] = {
    "celestial_ruins": EnvironmentTheme(theme_id="celestial_ruins"),
    "obsidian_citadel": EnvironmentTheme(
        theme_id="obsidian_citadel",
        sky_top_color=(0.10, 0.09, 0.14),
        sky_horizon_color=(0.52, 0.16, 0.18),
        fog_color=(0.24, 0.12, 0.15),
        fog_density=0.052,
        ring_style="eclipse",
        ring_color_outer=(0.86, 0.14, 0.22),
        ring_color_inner=(0.96, 0.56, 0.20),
        stone_top=(0.24, 0.24, 0.30),
        stone_front=(0.18, 0.18, 0.24),
        underbelly_color=(0.11, 0.11, 0.15),
        carpet_color=(0.48, 0.09, 0.14),
        pillar_primary=(0.26, 0.25, 0.32),
        pillar_secondary=(0.15, 0.15, 0.20),
        foliage_primary=(0.28, 0.14, 0.18),
        foliage_secondary=(0.16, 0.08, 0.11),
        bloom_threshold=0.55,
        bloom_intensity=0.58,
        sunbeam_intensity=0.018,
    ),
    "verdant_outpost": EnvironmentTheme(
        theme_id="verdant_outpost",
        sky_top_color=(0.22, 0.42, 0.58),
        sky_horizon_color=(0.82, 0.88, 0.78),
        fog_color=(0.66, 0.75, 0.70),
        fog_density=0.034,
        ring_style="solar",
        ring_center_y=3.4,
        ring_outer_radius=2.1,
        ring_inner_radius=1.55,
        ring_color_outer=(0.98, 0.86, 0.48),
        ring_color_inner=(1.00, 0.96, 0.82),
        stone_top=(0.48, 0.52, 0.48),
        stone_front=(0.38, 0.42, 0.38),
        underbelly_color=(0.24, 0.27, 0.22),
        carpet_color=(0.18, 0.42, 0.34),
        pillar_primary=(0.46, 0.49, 0.45),
        pillar_secondary=(0.30, 0.33, 0.29),
        foliage_primary=(0.22, 0.46, 0.22),
        foliage_secondary=(0.12, 0.28, 0.13),
        bloom_threshold=0.68,
        bloom_intensity=0.35,
        sunbeam_intensity=0.045,
    ),
    "astral_sanctum": EnvironmentTheme(
        theme_id="astral_sanctum",
        sky_top_color=(0.08, 0.12, 0.24),
        sky_horizon_color=(0.32, 0.48, 0.74),
        fog_color=(0.22, 0.32, 0.50),
        fog_density=0.045,
        ring_style="portal",
        ring_color_outer=(0.24, 0.62, 0.96),
        ring_color_inner=(0.76, 0.92, 1.00),
        stone_top=(0.38, 0.42, 0.52),
        stone_front=(0.28, 0.32, 0.42),
        underbelly_color=(0.15, 0.18, 0.26),
        carpet_color=(0.16, 0.26, 0.54),
        pillar_primary=(0.40, 0.45, 0.56),
        pillar_secondary=(0.24, 0.28, 0.38),
        bloom_threshold=0.58,
        bloom_intensity=0.52,
        sunbeam_intensity=0.028,
    ),
    "celestial_dusk": EnvironmentTheme(
        theme_id="celestial_dusk",
        sky_top_color=(0.22, 0.14, 0.34),
        sky_horizon_color=(0.98, 0.48, 0.20),
        fog_color=(0.82, 0.46, 0.32),
        fog_density=0.036,
        ring_style="portal",
        ring_center_y=2.95,
        ring_outer_radius=4.15,
        ring_inner_radius=2.95,
        ring_color_outer=(0.98, 0.28, 0.12),
        ring_color_inner=(1.00, 0.86, 0.34),
        stone_top=(0.58, 0.50, 0.50),
        stone_front=(0.48, 0.40, 0.42),
        underbelly_color=(0.23, 0.18, 0.24),
        carpet_color=(0.64, 0.12, 0.18),
        trim_gold=(0.96, 0.76, 0.28),
        pillar_primary=(0.52, 0.44, 0.46),
        pillar_secondary=(0.33, 0.26, 0.31),
        foliage_primary=(0.36, 0.28, 0.16),
        foliage_secondary=(0.22, 0.16, 0.10),
        bloom_threshold=0.56,
        bloom_intensity=0.62,
        sunbeam_intensity=0.056,
    ),
}


def get_theme(theme_id: str) -> EnvironmentTheme:
    return BUILTIN_THEMES.get(theme_id.strip().lower(), BUILTIN_THEMES["celestial_ruins"])


def register_theme(theme: EnvironmentTheme):
    BUILTIN_THEMES[theme.theme_id.strip().lower()] = theme