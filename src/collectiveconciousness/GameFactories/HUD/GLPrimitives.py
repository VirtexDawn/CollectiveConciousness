from __future__ import annotations

from collections import OrderedDict
import pygame
from typing import Any, Literal, Optional, Tuple

from ...Factories.UIFactory import RenderCache, get_gl_renderer
from ..Tarot.TarotTheme import draw_four_point_star

AlignMode = Literal["left", "center", "right"]


class LRUCache(OrderedDict):
    """OrderedDict dengan batas kapasitas otomatis untuk Surface/Mask cache."""

    def __init__(self, max_items: int = 64):
        super().__init__()
        self.max_items = max(1, int(max_items))

    def fetch(self, key: Any) -> Optional[Any]:
        val = self.get(key)
        if val is not None:
            self.move_to_end(key)
        return val

    def store(self, key: Any, val: Any) -> Any:
        self[key] = val
        self.move_to_end(key)
        while len(self) > self.max_items:
            self.popitem(last=False)
        return val


class GLHUDPrimitives:
    """Kumpulan primitive GPU-direct ModernGL + fallback CPU Surface untuk seluruh HUD."""

    def __init__(self):
        self._white_disc: Optional[pygame.Surface] = None
        self._white_ring: Optional[pygame.Surface] = None
        self._white_star: Optional[pygame.Surface] = None

    def get_white_disc(self) -> pygame.Surface:
        if self._white_disc is None:
            sz = 48
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 255), (sz // 2, sz // 2), 22)
            self._white_disc = s
        return self._white_disc

    def get_white_ring(self) -> pygame.Surface:
        if self._white_ring is None:
            sz = 64
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 255), (sz // 2, sz // 2), 28, width=6)
            self._white_ring = s
        return self._white_ring

    def get_white_star(self) -> pygame.Surface:
        if self._white_star is None:
            sz = 64
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            draw_four_point_star(s, sz * 0.5, sz * 0.5, outer_r=30.0, inner_r=9.6, fill=(255, 255, 255, 255))
            self._white_star = s
        return self._white_star

    def draw_disc(
        self,
        surf: pygame.Surface,
        gl: Any,
        cx: float,
        cy: float,
        radius: float,
        color: Tuple[int, ...],
        alpha_mult: float = 1.0,
    ):
        if radius <= 0.1 or alpha_mult <= 0.001:
            return
        if gl is not None:
            tex = gl.surface_to_texture(self.get_white_disc(), cache_key=("hud_white_disc",))
            d = float(radius) * 2.0
            tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
            gl.draw_texture(tex, float(cx) - radius, float(cy) - radius, d, d, tint=tint, alpha_mult=alpha_mult)
        else:
            pygame.draw.circle(surf, color, (int(cx), int(cy)), max(1, int(round(radius))))

    def draw_ring(
        self,
        surf: pygame.Surface,
        gl: Any,
        cx: float,
        cy: float,
        radius: float,
        color: Tuple[int, ...],
        width: int = 2,
        alpha_mult: float = 1.0,
    ):
        if radius <= 0.1 or alpha_mult <= 0.001:
            return
        if gl is not None:
            tex = gl.surface_to_texture(self.get_white_ring(), cache_key=("hud_white_ring",))
            d = float(radius) * 2.0
            tint = (color[0], color[1], color[2], color[3] if len(color) >= 4 else 255)
            gl.draw_texture(tex, float(cx) - radius, float(cy) - radius, d, d, tint=tint, alpha_mult=alpha_mult)
        else:
            pygame.draw.circle(surf, color, (int(cx), int(cy)), max(1, int(round(radius))), width=width)

    def draw_star(
        self,
        surf: pygame.Surface,
        gl: Any,
        cx: float,
        cy: float,
        outer_r: float,
        fill: Tuple[int, ...],
        border: Optional[Tuple[int, ...]] = None,
        alpha_mult: float = 1.0,
    ):
        if outer_r <= 0.2 or alpha_mult <= 0.001:
            return
        if gl is not None:
            tex = gl.surface_to_texture(self.get_white_star(), cache_key=("hud_white_star",))
            if border is not None:
                bd_d = (outer_r + 1.3) * 2.0
                bd_tint = (border[0], border[1], border[2], border[3] if len(border) >= 4 else 255)
                gl.draw_texture(
                    tex,
                    float(cx) - bd_d * 0.5,
                    float(cy) - bd_d * 0.5,
                    bd_d,
                    bd_d,
                    tint=bd_tint,
                    alpha_mult=alpha_mult,
                )
            d = outer_r * 2.0
            fill_tint = (fill[0], fill[1], fill[2], fill[3] if len(fill) >= 4 else 255)
            gl.draw_texture(
                tex,
                float(cx) - outer_r,
                float(cy) - outer_r,
                d,
                d,
                tint=fill_tint,
                alpha_mult=alpha_mult,
            )
        else:
            draw_four_point_star(surf, cx, cy, outer_r=outer_r, inner_r=outer_r * 0.32, fill=fill, border=border)

    @staticmethod
    def draw_surface(
        surf: pygame.Surface,
        gl: Any,
        box_surf: pygame.Surface,
        cache_key: Tuple[Any, ...],
        x: int,
        y: int,
        tint: Tuple[int, ...] = (255, 255, 255, 255),
        alpha_mult: float = 1.0,
    ):
        if gl is not None:
            tex = gl.surface_to_texture(box_surf, cache_key=cache_key)
            gl.draw_texture(
                tex,
                float(x),
                float(y),
                float(box_surf.get_width()),
                float(box_surf.get_height()),
                tint=tint,
                alpha_mult=alpha_mult,
            )
        else:
            surf.blit(box_surf, (x, y))

    @staticmethod
    def draw_text(
        surf: pygame.Surface,
        gl: Any,
        text: str,
        x: int,
        y: int,
        size: int,
        color: Tuple[int, ...],
        bold: bool = False,
        max_width: Optional[int] = None,
        align: AlignMode = "left",
        v_center: bool = False,
    ) -> pygame.Rect:
        """Render & align teks dalam satu lookup RenderCache (tanpa double-measure)."""
        txt_s = RenderCache.text(text, size=size, color=color, bold=bold, max_width=max_width)
        tw, th = txt_s.get_size()

        draw_x = x - (tw // 2 if align == "center" else (tw if align == "right" else 0))
        draw_y = y - (th // 2 if v_center else 0)

        if gl is not None:
            tex = gl.surface_to_texture(
                txt_s,
                cache_key=("hud_txt", text, size, tuple(color[:3]), bold, max_width),
            )
            gl.draw_texture(tex, float(draw_x), float(draw_y), float(tw), float(th))
        else:
            surf.blit(txt_s, (draw_x, draw_y))

        return pygame.Rect(draw_x, draw_y, tw, th)


SHARED_GL_PRIMITIVES = GLHUDPrimitives()


def resolve_gl() -> Any:
    return get_gl_renderer()