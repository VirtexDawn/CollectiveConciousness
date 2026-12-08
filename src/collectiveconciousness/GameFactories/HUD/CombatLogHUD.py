from __future__ import annotations

from typing import List, Tuple

import pygame

from ...Factories.UIFactory import PALETTE, RenderCache, get_gl_renderer


class CombatLogHUD:
    """Compact, persistent combat event list in the upper-left corner."""

    VISIBLE_ENTRIES = 5

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], entries: List[str]):
        if not entries:
            return

        sw = bounds[0]
        width = max(190, min(320, sw - 24))
        visible = list(reversed(entries[-self.VISIBLE_ENTRIES:]))
        row_height = 18
        height = 30 + len(visible) * row_height
        x, y = 14, 74
        panel = RenderCache.box(
            width,
            height,
            fill=(10, 14, 19, 218),
            border=(86, 102, 110, 220),
            radius=6,
        )
        gl = get_gl_renderer()
        if gl is None:
            surf.blit(panel, (x, y))
        else:
            texture = gl.surface_to_texture(
                panel,
                cache_key=("combat_log_panel", width, height),
            )
            gl.draw_texture(texture, float(x), float(y), float(width), float(height))

        self._draw_text(surf, gl, "COMBAT LOG", x + 10, y + 7, 12, PALETTE["accent_gold"], True, width - 20)
        for index, entry in enumerate(visible):
            self._draw_text(
                surf,
                gl,
                entry,
                x + 10,
                y + 26 + index * row_height,
                11,
                PALETTE["text_primary"] if index == 0 else PALETTE["text_secondary"],
                False,
                width - 20,
            )

    @staticmethod
    def _draw_text(
        surf: pygame.Surface,
        gl,
        text: str,
        x: int,
        y: int,
        size: int,
        color: Tuple[int, ...],
        bold: bool,
        max_width: int,
    ):
        rendered = RenderCache.text(
            text,
            size=size,
            color=tuple(color[:3]),
            bold=bold,
            max_width=max_width,
        )
        if gl is None:
            surf.blit(rendered, (x, y))
            return

        texture = gl.surface_to_texture(
            rendered,
            cache_key=("combat_log_text", text, size, tuple(color[:3]), bold, max_width),
        )
        gl.draw_texture(
            texture,
            float(x),
            float(y),
            float(rendered.get_width()),
            float(rendered.get_height()),
        )
