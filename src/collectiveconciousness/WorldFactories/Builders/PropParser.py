from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple
from ..MapThemes import EnvironmentTheme
from ..WorldConstruct import StageProp, StageZone
from .PropSubdivider import PropSubdivider

BANNER_STYLES: Dict[str, Tuple[Tuple[float, float, float], Tuple[float, float, float]]] = {
    "Blue": ((0.14, 0.28, 0.62), (0.90, 0.76, 0.34)),
    "Crimson": ((0.74, 0.16, 0.18), (0.94, 0.78, 0.32)),
    "Emerald": ((0.14, 0.46, 0.30), (0.90, 0.78, 0.36)),
    "Gold": ((0.76, 0.56, 0.16), (0.98, 0.92, 0.72)),
    "Sovereign": ((0.56, 0.12, 0.22), (0.98, 0.82, 0.34)),
    "Violet": ((0.38, 0.18, 0.58), (0.92, 0.78, 0.38)),
}

GLASS_STYLES: Dict[str, Tuple[Tuple[float, float, float], Tuple[float, float, float]]] = {
    "Gold": ((0.96, 0.76, 0.28), (0.28, 0.56, 0.92)),
    "Crimson": ((0.92, 0.28, 0.26), (0.96, 0.76, 0.32)),
    "Sapphire": ((0.24, 0.58, 0.96), (0.94, 0.82, 0.42)),
    "Celestial": ((0.98, 0.84, 0.38), (0.36, 0.74, 0.98)),
}


def parse_stage_props(
    raw_props: List[Dict[str, Any]],
    theme: EnvironmentTheme,
    out_zones: List[StageZone] | None = None,
) -> List[StageProp]:
    out: List[StageProp] = []
    for idx, pr in enumerate(raw_props or []):
        ptype = str(pr.get("Type", "Pillar"))
        style = str(pr.get("Style", ""))
        sub_x = int(pr.get("SubdivX", 0))
        sub_y = int(pr.get("SubdivY", 0))

        if ptype == "MonolithArch":
            for angle_deg, dist, bw, bh in [(132, 6.4, 1.4, 4.9), (108, 6.8, 1.2, 4.3), (72, 6.8, 1.2, 4.3), (48, 6.4, 1.4, 4.9)]:
                rad = math.radians(angle_deg)
                out.append(StageProp("monolith", math.cos(rad) * dist, math.sin(rad) * dist - 0.6, -11.8, bw, bh, (0.30, 0.28, 0.34), (0.18, 0.18, 0.22), style="rune"))
            continue

        xs = pr.get("X", [0.0])
        x_list = xs if isinstance(xs, list) else [xs]
        for j, x_val in enumerate(x_list):
            fx = float(x_val)
            if ptype == "Banner":
                fy = float(pr.get("Y", 1.20))
                fz = float(pr.get("Z", -2.20))
                fw = float(pr.get("Width", 0.74))
                fh = float(pr.get("Height", 2.55))
                c1, c2 = BANNER_STYLES.get(style or "Crimson", BANNER_STYLES["Crimson"])
                prop = StageProp(
                    "banner", fx, fy, fz, fw, fh, c1, c2,
                    sway_amp=float(pr.get("SwayAmp", 0.085)),
                    sway_phase=(idx + j) * 1.15,
                    style=style or "Crimson",
                    wind_sensitivity=float(pr.get("WindSensitivity", 1.15)),
                )
                out.append(PropSubdivider.bake_prop(prop, subdiv_x=sub_x, subdiv_y=sub_y))

            elif ptype == "Brazier":
                fy = float(pr.get("Y", 0.0))
                fz = float(pr.get("Z", -1.68))
                fw = float(pr.get("Width", 0.64))
                fh = float(pr.get("Height", 1.15))
                prop = StageProp(
                    "brazier", fx, fy, fz, fw, fh,
                    theme.stone_front, theme.trim_gold,
                    sway_amp=0.04,
                    sway_phase=(idx + j) * 0.9,
                    style=style or "Fire",
                    glow_color=(1.0, 0.64, 0.20),
                    wind_sensitivity=0.65,
                )
                out.append(PropSubdivider.bake_prop(prop, subdiv_x=sub_x, subdiv_y=sub_y))
                if out_zones is not None:
                    out_zones.append(
                        StageZone(
                            zone_id=f"BrazierAura_{idx}_{j}",
                            zone_type="brazier_warmth",
                            label="BRAZIER WARMTH // +REGEN",
                            x=fx, y=fy, z=fz + 0.55,
                            radius_x=1.25, radius_z=1.10,
                            color=(1.0, 0.64, 0.22),
                            effect_value=4.0,
                        )
                    )

            elif ptype == "Obelisk":
                fy = float(pr.get("Y", 0.25))
                fz = float(pr.get("Z", -1.35))
                fw = float(pr.get("Width", 0.68))
                fh = float(pr.get("Height", 2.65))
                prop = StageProp(
                    "obelisk", fx, fy, fz, fw, fh,
                    theme.pillar_primary, theme.trim_gold,
                    sway_phase=(idx + j) * 1.4,
                    style=style or "Gold",
                    glow_color=(0.98, 0.80, 0.32),
                )
                out.append(PropSubdivider.bake_prop(prop, subdiv_x=sub_x, subdiv_y=sub_y))
                if out_zones is not None:
                    out_zones.append(
                        StageZone(
                            zone_id=f"ObeliskLeyline_{idx}_{j}",
                            zone_type="leyline",
                            label="ASTRAL LEYLINE // +ACC",
                            x=fx, y=0.0, z=fz + 0.70,
                            radius_x=1.35, radius_z=1.20,
                            color=(0.98, 0.82, 0.34),
                            effect_value=8.0,
                        )
                    )

            elif ptype == "StainedGlass":
                fy = float(pr.get("Y", 0.20))
                fz = float(pr.get("Z", -3.65))
                fw = float(pr.get("Width", 1.45))
                fh = float(pr.get("Height", 4.40))
                g1, g2 = GLASS_STYLES.get(style or "Gold", GLASS_STYLES["Gold"])
                prop = StageProp("stained_glass", fx, fy, fz, fw, fh, g1, g2, style=style or "Gold", glow_color=g1)
                out.append(PropSubdivider.bake_prop(prop, subdiv_x=sub_x, subdiv_y=sub_y))

            elif ptype == "Balustrade":
                fy = float(pr.get("Y", 0.0))
                fz = float(pr.get("Z", -1.98))
                fw = float(pr.get("Width", 2.60))
                fh = float(pr.get("Height", 0.78))
                prop = StageProp("balustrade", fx, fy, fz, fw, fh, theme.stone_front, theme.trim_gold, style=style or "Marble")
                out.append(PropSubdivider.bake_prop(prop, subdiv_x=sub_x, subdiv_y=sub_y))

            elif ptype == "Archway":
                fy = float(pr.get("Y", 0.0))
                fz = float(pr.get("Z", -2.35))
                fw = float(pr.get("Width", 2.45))
                fh = float(pr.get("Height", 3.95))
                prop = StageProp("archway", fx, fy, fz, fw, fh, theme.pillar_primary, theme.trim_gold, style=style or "Imperial", glow_color=theme.trim_gold)
                out.append(PropSubdivider.bake_prop(prop, subdiv_x=sub_x, subdiv_y=sub_y))

            elif ptype == "Chain":
                fy = float(pr.get("Y", -2.85))
                fz = float(pr.get("Z", 1.15))
                fw = float(pr.get("Width", 0.28))
                fh = float(pr.get("Height", 1.75))
                out.append(StageProp("chain", fx, fy, fz, fw, fh, (0.32, 0.31, 0.35), (0.18, 0.18, 0.21), sway_amp=0.05, sway_phase=(idx + j) * 0.85))

            elif ptype == "Foliage":
                fy = float(pr.get("Y", 0.0))
                fz = float(pr.get("Z", -1.55))
                fw = float(pr.get("Width", 1.15))
                fh = float(pr.get("Height", 0.95))
                out.append(StageProp("foliage", fx, fy, fz, fw, fh, theme.foliage_primary, theme.foliage_secondary, sway_amp=0.035, sway_phase=(idx + j) * 0.7, wind_sensitivity=1.35))

            else:
                fy = float(pr.get("Y", 0.0))
                fz = float(pr.get("Z", -2.25))
                fw = float(pr.get("Width", 0.74))
                fh = float(pr.get("Height", 3.85))
                prop = StageProp("pillar", fx, fy, fz, fw, fh, theme.pillar_primary, theme.pillar_secondary, style="fluted_gold")
                out.append(PropSubdivider.bake_prop(prop, subdiv_x=sub_x, subdiv_y=sub_y))
    return out