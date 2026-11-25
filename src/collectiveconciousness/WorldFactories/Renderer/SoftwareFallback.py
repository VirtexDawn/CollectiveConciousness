from __future__ import annotations

import pygame
from typing import List, Tuple
from ...Factories.UIFactory import AssetCache, PALETTE
from ..Camera25D import Camera25D
from ..WorldConstruct import WorldConstruct


def draw_software_fallback(
    surf: pygame.Surface,
    bounds: Tuple[int, int],
    world: WorldConstruct,
    camera: Camera25D,
    actor_screen_rects: List[Tuple[str, pygame.Rect]],
):
    surf.fill((48, 56, 72))
    for seg in world.platforms:
        floor_pts = [
            camera.project_to_screen(seg.x_min, seg.y_top, seg.z_max, bounds)[:2],
            camera.project_to_screen(seg.x_max, seg.y_top, seg.z_max, bounds)[:2],
            camera.project_to_screen(seg.x_max, seg.y_top, seg.z_min, bounds)[:2],
            camera.project_to_screen(seg.x_min, seg.y_top, seg.z_min, bounds)[:2],
        ]
        pygame.draw.polygon(surf, tuple(int(c * 255) for c in seg.top_color), floor_pts)

    rect_map = dict(actor_screen_rects)
    for actor in sorted(world.actors, key=lambda a: a.z):
        r = rect_map.get(actor.actor_id)
        if not r:
            continue
        p_surf = AssetCache.get_fitted(actor.portrait_path, r.width, r.height)
        if p_surf:
            if actor.facing < 0:
                p_surf = pygame.transform.flip(p_surf, True, False)
            surf.blit(p_surf, r.topleft)
        else:
            pygame.draw.rect(surf, tuple(int(c * 255) for c in actor.accent_color), r, border_radius=4)
        if actor.actor_id == world.selected_actor_id:
            pygame.draw.rect(surf, PALETTE["accent_gold"], r, width=2, border_radius=4)