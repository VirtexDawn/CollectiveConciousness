from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from ..MapThemes import EnvironmentTheme, get_theme
from .StageActor import StageActor
from .StageElements import FormationSlot, InteractableTrigger, PlatformSegment, StageProp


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
    actors: List[StageActor] = field(default_factory=list)
    camera_bounds_x: Tuple[float, float] = (-5.5, 5.5)
    default_camera_pos: Tuple[float, float, float] = (0.0, 3.25, 9.8)
    atmosphere: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    selected_actor_id: Optional[str] = None
    hovered_actor_id: Optional[str] = None
    active_trigger_id: Optional[str] = None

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