from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class StageActor:
    actor_id: str
    unit_key: str
    name: str
    faction: str
    x: float
    y: float
    z: float
    hp: int = 100
    max_hp: int = 100
    armor: int = 0
    guard: int = 0
    attack: int = 10
    traits: List[Tuple[int, int]] = field(default_factory=list)
    sp: int = 3
    max_sp: int = 5
    ap: int = 4
    max_ap: int = 4
    facing: int = 1
    width: float = 1.25
    height: float = 1.75
    move_speed: float = 4.6
    portrait_path: Optional[str] = None
    accent_color: Tuple[float, float, float] = (0.35, 0.72, 0.92)
    is_player_controlled: bool = False
    home_x: float = 0.0
    home_y: float = 0.0
    home_z: float = 0.0
    base_height: float = 1.75
    is_entering: bool = False
