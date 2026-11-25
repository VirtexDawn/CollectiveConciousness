from __future__ import annotations

from typing import Any, Dict, Tuple

MAX_COMBAT_SLOTS = 6

DEFAULT_PLAYER_SLOTS_6 = [
    [-2.25, 0.52],
    [-3.50, -0.52],
    [-4.75, 0.46],
    [-5.95, -0.46],
    [-7.00, 0.38],
    [-7.15, -0.38],
]

DEFAULT_ENEMY_SLOTS_6 = [
    [1.85, 0.52],
    [3.10, -0.52],
    [4.35, 0.46],
    [5.55, -0.46],
    [6.60, 0.38],
    [6.75, -0.38],
]

TRIGGER_COLORS: Dict[str, Tuple[float, float, float]] = {
    "CombatEncounter": (0.92, 0.24, 0.28),
    "ZoneTransition": (0.30, 0.72, 0.98),
    "StageFinish": (0.96, 0.80, 0.26),
    "Chest": (0.94, 0.78, 0.24),
    "NPC": (0.35, 0.85, 0.72),
}


def default_grand_arena_record(map_id: int | str, title: str) -> Dict[str, Any]:
    return {
        "Information": {"MapID": int(map_id) if str(map_id).isdigit() else 1000, "Name": title, "Theme": "celestial_ruins"},
        "Atmosphere": {
            "Starfield": True,
            "DistantVista": "cathedral_spires",
            "AstrolabeBackdrop": {"Enabled": True, "Rings": 3, "Sunbeams": True},
            "Particles": {"Type": "Embers", "Count": 52, "Color": [1.0, 0.78, 0.34]},
        },
        "Stage": {
            "HalfWidth": 8.2,
            "HalfDepth": 2.05,
            "UnderbellyDepth": 1.85,
            "HasCarpet": True,
            "Architecture": {
                "SteppedPlinth": True,
                "CenterDais": True,
                "Colonnade": {"Enabled": True, "Count": 6, "SpanX": 7.4, "Z": -2.45, "Height": 4.25, "UpperBeam": True, "Chandeliers": True},
                "TacticalRunes": {"Enabled": True, "CenterAstrolabe": True, "SlotCircles": True},
            },
            "Props": [
                {"Type": "Brazier", "X": [-7.35, -3.65, 3.65, 7.35], "Z": -1.68, "Height": 1.15},
                {"Type": "Banner", "X": [-5.92, -2.96, 2.96, 5.92], "Z": -2.22, "Height": 2.55, "Style": "Crimson"},
                {"Type": "Banner", "X": [-4.44, 4.44], "Z": -2.22, "Height": 2.75, "Style": "Blue"},
            ],
        },
        "Encounters": {},
    }


def default_exploration_record(map_ref: int | str) -> Dict[str, Any]:
    mid = int(map_ref) if str(map_ref).isdigit() else 3000
    return {
        "Information": {
            "MapID": mid,
            "Name": f"Sector {mid}",
            "Theme": "verdant_outpost",
            "TargetKey": f"Exploration/{map_ref}",
        },
        "Spawn": {
            "UnitID": 1000,
            "WestEntry": [-14.0, 0.0, 0.0],
            "EastEntry": [14.2, 0.0, 0.0],
        },
        "Doors": {
            "WestDoor": {"Position": [-15.8, 0.0, 0.0], "Radius": [1.0, 1.3]},
            "EastDoor": {"Position": [16.5, 0.0, 0.0], "Radius": [1.1, 1.4]},
        },
        "Stage": {
            "Platforms": {
                "WestPlaza": {"X": [-16.5, -5.5], "Y": 0.0, "HalfDepth": 1.85, "HasCarpet": True, "UnderbellyDepth": 1.85},
                "WestBridge": {"X": [-5.5, -2.5], "Y": 0.0, "HalfDepth": 1.05, "Kind": "Bridge"},
                "CentralSanctuary": {"X": [-2.5, 6.5], "Y": 0.0, "HalfDepth": 1.95, "HasCarpet": True, "UnderbellyDepth": 2.05},
                "EastBridge": {"X": [6.5, 9.5], "Y": 0.0, "HalfDepth": 1.05, "Kind": "Bridge"},
                "EastWatchtower": {"X": [9.5, 17.5], "Y": 0.0, "HalfDepth": 1.80, "HasCarpet": True, "UnderbellyDepth": 1.85},
            },
            "Props": [
                {"Type": "PillarRow", "StartX": -15.0, "EndX": 16.0, "Spacing": 4.2, "Z": -2.30},
                {"Type": "Banner", "X": -11.0, "Z": -2.15, "Style": "Blue"},
                {"Type": "Banner", "X": 2.0, "Z": -2.15, "Style": "Emerald"},
                {"Type": "Banner", "X": 13.5, "Z": -2.15, "Style": "Crimson"},
            ],
        },
        "NPCs": {},
        "Triggers": {},
    }