from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple


@dataclass
class PlatformSegment:
    segment_id: str
    x_min: float
    x_max: float
    y_top: float
    z_min: float
    z_max: float
    front_height: float = 0.42
    underbelly_depth: float = 1.65
    has_carpet: bool = True
    walkable: bool = True
    top_color: Tuple[float, float, float] = (0.36, 0.38, 0.44)
    front_color: Tuple[float, float, float] = (0.24, 0.26, 0.32)
    underbelly_color: Tuple[float, float, float] = (0.14, 0.16, 0.21)
    carpet_color: Tuple[float, float, float] = (0.64, 0.16, 0.18)
    trim_color: Tuple[float, float, float] = (0.86, 0.72, 0.32)
    style: str = "stone"

    def contains_xz(self, x: float, z: float) -> bool:
        return self.walkable and (self.x_min <= x <= self.x_max) and (self.z_min <= z <= self.z_max)


@dataclass
class StageProp:
    prop_type: str
    x: float
    y: float
    z: float
    width: float
    height: float
    color_primary: Tuple[float, float, float]
    color_secondary: Tuple[float, float, float]
    sway_amp: float = 0.0
    sway_phase: float = 0.0
    style: str = ""
    glow_color: Optional[Tuple[float, float, float]] = None


@dataclass
class FormationSlot:
    slot_id: str
    faction: str
    index: int
    x: float
    y: float
    z: float
    facing: int = 1


@dataclass
class InteractableTrigger:
    trigger_id: str
    trigger_type: str
    label: str
    x: float
    y: float
    z: float
    radius_x: float
    radius_z: float
    auto_trigger: bool = False
    repeatable: bool = True
    triggered: bool = False
    color: Tuple[float, float, float] = (0.92, 0.74, 0.24)
    payload: Dict[str, Any] = field(default_factory=dict)