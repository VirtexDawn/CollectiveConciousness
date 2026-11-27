from __future__ import annotations

import pygame
from typing import Dict, List, Optional, Tuple

from ...Factories.UIFactory import RenderCache
from ...WorldFactories.WorldConstruct import StageActor

ARCANA_TITLES: List[Tuple[str, str]] = [
    ("0", "THE FOOL"),
    ("I", "THE MAGICIAN"),
    ("II", "HIGH PRIESTESS"),
    ("III", "THE EMPRESS"),
    ("IV", "THE EMPEROR"),
    ("V", "THE HIEROPHANT"),
    ("VI", "THE LOVERS"),
    ("VII", "THE CHARIOT"),
    ("VIII", "STRENGTH"),
    ("IX", "THE HERMIT"),
    ("X", "WHEEL OF FORTUNE"),
    ("XI", "JUSTICE"),
    ("XII", "THE HANGED ONE"),
    ("XIII", "DEATH"),
    ("XIV", "TEMPERANCE"),
    ("XV", "THE DEVIL"),
    ("XVI", "THE TOWER"),
    ("XVII", "THE STAR"),
    ("XVIII", "THE MOON"),
    ("XIX", "THE SUN"),
    ("XX", "JUDGEMENT"),
    ("XXI", "THE WORLD"),
]

CATEGORY_STYLES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "melee": {"color": (222, 68, 76), "accent": (255, 206, 138)},
    "ranged": {"color": (58, 138, 228), "accent": (156, 224, 255)},
    "support": {"color": (48, 184, 136), "accent": (178, 250, 216)},
    "default": {"color": (218, 170, 64), "accent": (255, 238, 176)},
}


def resolve_arcana(actor: Optional[StageActor]) -> Tuple[str, str]:
    if actor is None:
        return ("0", "THE FOOL")
    seed_str = f"{actor.unit_key}:{actor.name}"
    idx = sum(ord(ch) * (i + 1) for i, ch in enumerate(seed_str)) % len(ARCANA_TITLES)
    return ARCANA_TITLES[idx]


def draw_four_point_star(
    surf: pygame.Surface,
    cx: float,
    cy: float,
    outer_r: float,
    inner_r: float,
    fill: Tuple[int, ...],
    border: Optional[Tuple[int, ...]] = None,
):
    pts = [
        (cx, cy - outer_r),
        (cx + inner_r, cy - inner_r),
        (cx + outer_r, cy),
        (cx + inner_r, cy + inner_r),
        (cx, cy + outer_r),
        (cx - inner_r, cy + inner_r),
        (cx - outer_r, cy),
        (cx - inner_r, cy - inner_r),
    ]
    pygame.draw.polygon(surf, fill, pts)
    if border is not None:
        pygame.draw.polygon(surf, border, pts, width=1)


def wrap_card_lines(text: str, size: int, max_width: int, max_lines: int = 2) -> List[str]:
    words = text.split()
    if not words:
        return []
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        if RenderCache.text(cand, size=size, bold=False).get_width() <= max_width:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    if len(lines) < max_lines:
        lines.append(cur)
    return lines[:max_lines]