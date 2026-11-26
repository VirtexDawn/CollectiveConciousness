from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from ..MapThemes import EnvironmentTheme, get_theme
from .StageActor import StageActor
from .StageElements import (
    FormationSlot,
    InteractableTrigger,
    ParallaxLayer,
    PlatformSegment,
    StageProp,
    StageZone,
    WindProfile,
)


@dataclass
class WorldConstruct:
    map_id: str = "Combat/CelestialSanctum"
    sector_title: str = "TACTICAL ARENA"
    mode: str = "combat"
    theme: EnvironmentTheme = field(default_factory=lambda: get_theme("celestial_ruins"))
    platforms: List[PlatformSegment] = field(default_factory=list)
    props: List[StageProp] = field(default_factory=list)
    formations: List[FormationSlot] = field(default_factory=list)
    triggers: List[InteractableTrigger] = field(default_factory=list)
    zones: List[StageZone] = field(default_factory=list)
    parallax_layers: List[ParallaxLayer] = field(default_factory=list)
    wind_profile: WindProfile = field(default_factory=WindProfile)
    actors: List[StageActor] = field(default_factory=list)
    camera_bounds_x: Tuple[float, float] = (-5.5, 5.5)
    default_camera_pos: Tuple[float, float, float] = (0.0, 3.25, 9.8)
    atmosphere: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    selected_actor_id: Optional[str] = None
    hovered_actor_id: Optional[str] = None
    active_trigger_id: Optional[str] = None
    active_zone_ids: List[str] = field(default_factory=list)

    def get_actor(self, actor_id: Optional[str]) -> Optional[StageActor]:
        if not actor_id:
            return None
        for act in self.actors:
            if act.actor_id == actor_id:
                return act
        return None

    def get_player_leader(self) -> Optional[StageActor]:
        for act in self.actors:
            if act.is_player_controlled:
                return act
        for act in self.actors:
            if act.faction == "player":
                return act
        return None

    def get_ground_height(self, x: float, z: float) -> Optional[float]:
        for seg in self.platforms:
            if seg.contains_xz(x, z):
                return seg.y_top
        return None

    def find_overlapping_trigger(self, x: float, z: float) -> Optional[InteractableTrigger]:
        for trig in self.triggers:
            if trig.triggered and not trig.repeatable:
                continue
            if abs(x - trig.x) <= trig.radius_x and abs(z - trig.z) <= trig.radius_z:
                return trig
        return None

    def get_active_trigger(self) -> Optional[InteractableTrigger]:
        return next((t for t in self.triggers if t.trigger_id == self.active_trigger_id), None)

    def get_zones_at(self, x: float, z: float) -> List[StageZone]:
        return [zn for zn in self.zones if zn.contains_xz(x, z)]

    def get_tactical_modifiers_at(self, x: float, z: float) -> Dict[str, float]:
        """Menghitung akumulasi bonus taktis (cover, accuracy, heal_regen, speed) di posisi (x, z)."""
        mods = {"cover": 0.0, "accuracy": 0.0, "regen": 0.0, "speed": 0.0}
        for zn in self.zones:
            if not zn.contains_xz(x, z):
                continue
            if zn.zone_type == "cover":
                mods["cover"] += zn.effect_value
            elif zn.zone_type == "leyline":
                mods["accuracy"] += zn.effect_value
            elif zn.zone_type == "brazier_warmth":
                mods["regen"] += zn.effect_value
            elif zn.zone_type == "wind_current":
                mods["speed"] += zn.effect_value
            elif zn.zone_type == "sanctum_aura":
                mods["cover"] += zn.effect_value * 0.5
                mods["accuracy"] += zn.effect_value
        return mods