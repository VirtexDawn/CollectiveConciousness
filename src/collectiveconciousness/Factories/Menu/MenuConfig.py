from __future__ import annotations

from typing import Dict, List, Tuple

NAV_TABS: List[Dict[str, str]] = [
    {"code": "01", "label": "DEPLOY", "page": "Lobby"},
    {"code": "02", "label": "INVENTORY", "page": "Loadout"},
    {"code": "03", "label": "ALMANAC", "page": "Research"},
    {"code": "04", "label": "COMMANDER", "page": "Profile"},
    {"code": "05", "label": "SYSTEM", "page": "Settings"},
]

DIFFICULTY_COLORS: Dict[str, Tuple[int, int, int]] = {
    "Tutorial": (56, 146, 212),
    "Easy": (46, 168, 104),
    "Beginner": (46, 168, 104),
    "Medium": (212, 165, 55),
    "Hard": (196, 56, 56),
    "Insane": (168, 36, 68),
}

SQUAD_PREVIEW_KEYS: List[str] = ["Trooper", "Chargeback", "Sparrow", "BattleAngel"]


def to_roman(num: int) -> str:
    """Mengonversi bilangan bulat positif menjadi angka Romawi untuk lencana Theater."""
    if not isinstance(num, int) or num <= 0:
        return "I"
    val_map = [
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    ]
    res: List[str] = []
    for val, sym in val_map:
        while num >= val:
            res.append(sym)
            num -= val
    return "".join(res)