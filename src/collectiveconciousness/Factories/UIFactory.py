import os
import pygame
from typing import Callable, Optional, Tuple, List, Dict, Iterable
from ..Essentials.DecalManager import get_decal_manager

# ==============================================================================
# ZENLESS ZONE ZERO (ZZZ) URBAN STREET-TECH PALETTE (HIGH READABILITY)
# ==============================================================================
ZZZ_PALETTE = {
    "asphalt_dark": (14, 15, 19),
    "asphalt_panel": (22, 24, 30),
    "card_surface": (30, 33, 41),
    "card_hover": (40, 44, 54),
    "card_press": (18, 20, 25),
    "border_dark": (10, 11, 14),
    "border_rim": (68, 74, 88),
    "volt_lime": (216, 250, 0),       # Signature ZZZ Neon Lime
    "street_orange": (255, 90, 31),   # Signature ZZZ Hazard Orange
    "electric_cyan": (0, 229, 255),   # Secondary Street Cyan
    "hot_coral": (255, 51, 102),      # Alert / Close Accent
    "off_white": (246, 246, 240),     # High-Contrast Poster White
    "text_muted": (176, 182, 196),    # Brightened Muted Gray for 1080p Legibility
    "ink_black": (12, 13, 16),
}


# ==============================================================================
# CENTRALIZED PYGAME-CE ASSET & SURFACE CACHE (STARTUP WARMUP READY)
# ==============================================================================
class UIAssetCache:
    """Global RAM Cache untuk Font, Gambar Fit/Fill, Ikon, Stripe, dan Gradient Pygame-CE."""

    _fonts: Dict[Tuple[str, int, bool], pygame.font.Font] = {}
    _raw_images: Dict[str, pygame.Surface] = {}
    _fitted_images: Dict[Tuple[str, int, int], pygame.Surface] = {}
    _filled_images: Dict[Tuple[str, int, int], pygame.Surface] = {}
    _icons: Dict[Tuple[str, int, int], pygame.Surface] = {}
    _stripes: Dict[Tuple[int, int, Tuple[int, int, int], Tuple[int, int, int], int, int, int], pygame.Surface] = {}
    _gradients: Dict[Tuple[int, int, Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int], int], pygame.Surface] = {}

    @classmethod
    def get_font(cls, font_name: str, font_size: int, is_bold: bool = False) -> pygame.font.Font:
        key = (font_name, int(font_size), bool(is_bold))
        font = cls._fonts.get(key)
        if font is None:
            try:
                font = pygame.font.SysFont(font_name, int(font_size), bold=is_bold)
            except Exception:
                font = pygame.font.Font(None, int(font_size) + 4)
            cls._fonts[key] = font
        return font

    @classmethod
    def _load_raw_surface(cls, img_path: str) -> Optional[pygame.Surface]:
        if not img_path:
            return None
        norm_path = str(img_path)
        if norm_path in cls._raw_images:
            return cls._raw_images[norm_path]

        raw_surf: Optional[pygame.Surface] = None
        if os.path.exists(norm_path):
            try:
                loaded = pygame.image.load(norm_path)
                raw_surf = loaded.convert_alpha() if pygame.display.get_surface() else loaded
            except Exception as e:
                print(f"[UIAssetCache] Warning gagal memuat '{norm_path}': {e}")

        if raw_surf is None:
            try:
                decal_mgr = get_decal_manager()
                raw_surf = decal_mgr.get_decal(norm_path, size=None, use_alpha=True, smooth=True)
            except Exception:
                raw_surf = None

        if raw_surf is not None:
            cls._raw_images[norm_path] = raw_surf
        return raw_surf

    @classmethod
    def get_icon(cls, icon_name: str, width: int, height: int) -> Optional[pygame.Surface]:
        if not icon_name:
            return None
        tw, th = max(1, int(width)), max(1, int(height))
        key = (str(icon_name).strip(), tw, th)
        cached = cls._icons.get(key)
        if cached is not None:
            return cached

        decal_mgr = get_decal_manager()
        surf = decal_mgr.get_icon(icon_name, size=(tw, th), smooth=True)
        if surf is not None:
            cls._icons[key] = surf
        return surf

    @classmethod
    def get_fitted_image(cls, img_path: Optional[str], width: int, height: int) -> Optional[pygame.Surface]:
        if not img_path:
            return None
        tw, th = max(1, int(width)), max(1, int(height))
        key = (str(img_path), tw, th)
        cached = cls._fitted_images.get(key)
        if cached is not None:
            return cached

        raw = cls._load_raw_surface(img_path)
        if raw is None:
            return None

        fitted = fit_surface_to_box(raw, tw, th)
        cls._fitted_images[key] = fitted
        return fitted

    @classmethod
    def get_filled_image(cls, img_path: Optional[str], width: int, height: int) -> Optional[pygame.Surface]:
        if not img_path:
            return None
        tw, th = max(1, int(width)), max(1, int(height))
        key = (str(img_path), tw, th)
        cached = cls._filled_images.get(key)
        if cached is not None:
            return cached

        raw = cls._load_raw_surface(img_path)
        if raw is None:
            return None

        scaled = pygame.transform.smoothscale(raw, (tw, th))
        cls._filled_images[key] = scaled
        return scaled

    @classmethod
    def get_stripe_surface(
        cls,
        width: int,
        height: int,
        bg_color: Tuple[int, int, int],
        stripe_color: Tuple[int, int, int],
        stripe_w: int = 10,
        gap: int = 12,
        border_radius: int = 0
    ) -> pygame.Surface:
        key = (width, height, bg_color, stripe_color, stripe_w, gap, border_radius)
        surf = cls._stripes.get(key)
        if surf is not None:
            return surf

        surf = pygame.Surface((width, height), pygame.SRCALPHA)
        surf.fill((*bg_color, 255))
        step = stripe_w + gap
        for sx in range(-height - step, width + step, step):
            pts = [(sx, height), (sx + stripe_w, height), (sx + stripe_w + height, 0), (sx + height, 0)]
            pygame.draw.polygon(surf, (*stripe_color, 255), pts)

        if border_radius > 0:
            mask = pygame.Surface((width, height), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, width, height), border_radius=border_radius)
            surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)

        cls._stripes[key] = surf
        return surf

    @classmethod
    def get_vertical_gradient(
        cls,
        width: int,
        height: int,
        c_top: Tuple[int, int, int],
        c_mid: Tuple[int, int, int],
        c_bot: Tuple[int, int, int],
        dot_color: Tuple[int, int, int],
        border_radius: int = 14
    ) -> pygame.Surface:
        key = (width, height, c_top, c_mid, c_bot, dot_color, border_radius)
        cached = cls._gradients.get(key)
        if cached is not None:
            return cached

        surf = pygame.Surface((width, height), pygame.SRCALPHA)
        split_y = int(height * 0.58)
        for y in range(height):
            if y <= split_y:
                t = y / max(1, split_y)
                col = tuple(int(c_top[i] + (c_mid[i] - c_top[i]) * t) for i in range(3))
            else:
                t = (y - split_y) / max(1, height - split_y)
                col = tuple(int(c_mid[i] + (c_bot[i] - c_mid[i]) * t) for i in range(3))
            pygame.draw.line(surf, (*col, 255), (0, y), (width, y))

        dot_rgba = (*dot_color, 26)
        for dy in range(7, int(height * 0.68), 7):
            for dx in range(7, width - 5, 7):
                surf.set_at((dx, dy), dot_rgba)

        if border_radius > 0:
            mask = pygame.Surface((width, height), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, width, height), border_radius=border_radius)
            surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)

        cls._gradients[key] = surf
        return surf


def fit_surface_to_box(source: pygame.Surface, target_w: int, target_h: int) -> pygame.Surface:
    target_w, target_h = max(1, int(target_w)), max(1, int(target_h))
    src_w, src_h = source.get_size()
    canvas = pygame.Surface((target_w, target_h), pygame.SRCALPHA)
    if src_w <= 0 or src_h <= 0:
        return canvas
    scale = min(target_w / src_w, target_h / src_h)
    new_w, new_h = max(1, int(round(src_w * scale))), max(1, int(round(src_h * scale)))
    scaled = pygame.transform.smoothscale(source, (new_w, new_h))
    canvas.blit(scaled, ((target_w - new_w) // 2, (target_h - new_h) // 2))
    return canvas


def resolve_portrait_path(unit_data: Dict) -> Optional[str]:
    if not isinstance(unit_data, dict):
        return None
    return get_decal_manager().resolve_portrait_path(unit_data)


def get_cached_unit_image(img_path: Optional[str], width: int, height: int) -> Optional[pygame.Surface]:
    return UIAssetCache.get_fitted_image(img_path, width, height)


def get_cached_icon(icon_name: str, size: int = 16) -> Optional[pygame.Surface]:
    return UIAssetCache.get_icon(icon_name, size, size)


def draw_diagonal_stripes(
    surface: pygame.Surface,
    rect: pygame.Rect,
    bg_color: Tuple[int, int, int],
    stripe_color: Tuple[int, int, int],
    stripe_w: int = 10,
    gap: int = 12,
    border_radius: int = 0
):
    if rect.width <= 0 or rect.height <= 0:
        return
    stripe_surf = UIAssetCache.get_stripe_surface(
        rect.width, rect.height, bg_color, stripe_color, stripe_w, gap, border_radius
    )
    surface.blit(stripe_surf, rect.topleft)


def draw_zzz_box(
    surface: pygame.Surface,
    rect: pygame.Rect,
    bg_color: Tuple[int, int, int] = ZZZ_PALETTE["asphalt_panel"],
    border_color: Tuple[int, int, int] = ZZZ_PALETTE["border_rim"],
    shadow_offset: int = 5,
    border_radius: int = 12,
    border_width: int = 2
):
    if shadow_offset > 0:
        pygame.draw.rect(
            surface,
            ZZZ_PALETTE["ink_black"],
            (rect.x + shadow_offset, rect.y + shadow_offset, rect.width, rect.height),
            border_radius=border_radius
        )
    pygame.draw.rect(surface, bg_color, rect, border_radius=border_radius)
    if border_width > 0:
        pygame.draw.rect(surface, border_color, rect, width=border_width, border_radius=border_radius)


def draw_skew_tag(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fill_color: Tuple[int, int, int],
    border_color: Optional[Tuple[int, int, int]] = None,
    skew: int = 7
):
    x, y, w, h = rect.x, rect.y, rect.width, rect.height
    s = min(skew, w // 3)
    pts = [(x + s, y), (x + w, y), (x + w - s, y + h), (x, y + h)]
    pygame.draw.polygon(surface, fill_color, pts)
    if border_color:
        pygame.draw.polygon(surface, border_color, pts, width=1)


# ==============================================================================
# BASE WIDGETS & INTERACTIVE MIXIN
# ==============================================================================
class UIWidget:
    """Kelas dasar OOP untuk seluruh komponen UI Pygame-CE."""

    def __init__(self, width: int = 0, height: int = 0, x: int = 0, y: int = 0):
        self._rect = pygame.Rect(x, y, width, height)
        self.children: List['UIWidget'] = []
        self.parent: Optional['UIWidget'] = None
        self.visible: bool = True
        self.enabled: bool = True

    @property
    def rect(self) -> pygame.Rect:
        return self._rect

    @property
    def width(self) -> int:
        return self._rect.width

    @width.setter
    def width(self, val: int):
        self._rect.width = val

    @property
    def height(self) -> int:
        return self._rect.height

    @height.setter
    def height(self, val: int):
        self._rect.height = val

    @property
    def x(self) -> int:
        return self._rect.x

    @x.setter
    def x(self, val: int):
        self.set_position(val, self._rect.y)

    @property
    def y(self) -> int:
        return self._rect.y

    @y.setter
    def y(self, val: int):
        self.set_position(self._rect.x, val)

    def set_position(self, x: int, y: int):
        dx, dy = x - self._rect.x, y - self._rect.y
        self._rect.x, self._rect.y = x, y
        if dx != 0 or dy != 0:
            for child in self.children:
                child.set_position(child.x + dx, child.y + dy)
        self.reposition_children()

    def reposition_children(self):
        pass

    def add(self, child: 'UIWidget'):
        if child not in self.children:
            self.children.append(child)
            child.parent = self
            if self.x != 0 or self.y != 0:
                child.set_position(self.x + child.x, self.y + child.y)

    def clear(self):
        self.children.clear()

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False
        for child in reversed(self.children):
            if child.handle_event(event):
                return True
        return False

    def update(self, dt: float):
        for child in self.children:
            child.update(dt)

    def draw(self, surface: pygame.Surface):
        if not self.visible:
            return
        self.do_render(surface)
        for child in self.children:
            child.draw(surface)

    def do_render(self, surface: pygame.Surface):
        pass


class ZZZInteractiveWidget(UIWidget):
    """Base widget interaktif dengan state hover & press terpusat."""

    def __init__(self, width: int = 0, height: int = 0, on_click: Optional[Callable] = None):
        super().__init__(width=width, height=height)
        self.on_click = on_click
        self.hovered = False
        self.pressed = False

    def _on_hover_changed(self, hovered: bool):
        pass

    def _on_press_changed(self, pressed: bool):
        pass

    def _trigger_click(self, event: pygame.event.Event):
        if self.on_click:
            self.on_click(event)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            new_hov = self.rect.collidepoint(event.pos)
            if new_hov != self.hovered:
                self.hovered = new_hov
                self._on_hover_changed(new_hov)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                self._on_press_changed(True)
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                self._on_press_changed(False)
                if self.rect.collidepoint(event.pos):
                    self._trigger_click(event)
                    return True
        return False


class UILabel(UIWidget):
    """Widget Teks Pygame-CE dengan Global Font Cache & Readability Tinggi."""

    def __init__(
        self,
        text: str = "",
        font_size: int = 15,
        text_color: Optional[Tuple[int, int, int]] = None,
        is_bold: bool = False,
        style_scope: Optional[dict] = None
    ):
        super().__init__()
        self.text = text
        self.font_size = font_size
        self.is_bold = is_bold
        self.style_scope = style_scope or {}
        self.text_color = text_color or ZZZ_PALETTE["off_white"]
        self.font_name = self.style_scope.get(
            "font_name", "Arial Black" if is_bold and font_size >= 18 else "Segoe UI"
        )
        self._rendered_surfaces: List[pygame.Surface] = []
        self._update_surface()

    def _update_surface(self):
        font = UIAssetCache.get_font(self.font_name, self.font_size, self.is_bold)
        lines = self.text.split("\n")
        self._rendered_surfaces = [font.render(line, True, self.text_color) for line in lines]
        if self._rendered_surfaces:
            self.width = max(s.get_width() for s in self._rendered_surfaces)
            self.height = sum(s.get_height() for s in self._rendered_surfaces) + (len(lines) - 1) * 4
        else:
            self.width, self.height = 0, 0

    def set_text(self, text: str):
        if self.text != text:
            self.text = text
            self._update_surface()

    def set_color(self, color: Tuple[int, int, int]):
        if self.text_color != color:
            self.text_color = color
            self._update_surface()

    def do_render(self, surface: pygame.Surface):
        curr_y = self.y
        for surf in self._rendered_surfaces:
            surface.blit(surf, (self.x, curr_y))
            curr_y += surf.get_height() + 4


class CurrencyCostRowWidget(UIWidget):
    """Widget baris ikon mata uang (Blueprint, Diamond, Cash) + nilai angka."""

    SHORT_FALLBACKS: Dict[str, str] = {
        "Blueprint": "BP",
        "Diamond": "DM",
        "Cash": "CASH",
    }

    def __init__(
        self,
        amounts: Optional[Dict[str, int]] = None,
        icon_size: int = 16,
        font_size: int = 13,
        text_color: Tuple[int, int, int] = ZZZ_PALETTE["off_white"],
        item_spacing: int = 12,
        icon_gap: int = 4,
        show_zero: bool = False,
        empty_text: str = "FREE",
        style_scope: Optional[dict] = None
    ):
        super().__init__()
        self.icon_size = icon_size
        self.font_size = font_size
        self.text_color = text_color
        self.item_spacing = item_spacing
        self.icon_gap = icon_gap
        self.show_zero = show_zero
        self.empty_text = empty_text
        self.style_scope = style_scope or {}
        self._entries: List[Tuple[Optional[pygame.Surface], UILabel]] = []
        self._empty_lbl: Optional[UILabel] = None
        self.set_amounts(amounts or {})

    def set_amounts(self, amounts: Dict[str, int]):
        self.clear()
        self._entries.clear()
        self._empty_lbl = None

        for cur_name, raw_val in (amounts or {}).items():
            val = int(raw_val)
            if not self.show_zero and val <= 0:
                continue
            icon_surf = get_cached_icon(cur_name, self.icon_size)
            txt = f"{val:,}" if icon_surf is not None else f"{self.SHORT_FALLBACKS.get(cur_name, cur_name.upper())} {val:,}"
            lbl = UILabel(txt, font_size=self.font_size, text_color=self.text_color, is_bold=True, style_scope=self.style_scope)
            self.add(lbl)
            self._entries.append((icon_surf, lbl))

        if not self._entries and self.empty_text:
            self._empty_lbl = UILabel(self.empty_text, font_size=self.font_size, text_color=self.text_color, is_bold=True, style_scope=self.style_scope)
            self.add(self._empty_lbl)

        self.reposition_children()

    def set_text_color(self, color: Tuple[int, int, int]):
        self.text_color = color
        for _, lbl in self._entries:
            lbl.set_color(color)
        if self._empty_lbl:
            self._empty_lbl.set_color(color)

    def reposition_children(self):
        if self._empty_lbl:
            self._empty_lbl.set_position(self.x, self.y)
            self.width = self._empty_lbl.width
            self.height = self._empty_lbl.height
            return

        if not self._entries:
            self.width, self.height = 0, 0
            return

        max_h = max(
            max(self.icon_size if icon is not None else 0, lbl.height)
            for icon, lbl in self._entries
        )
        cursor_x = self.x
        for idx, (icon, lbl) in enumerate(self._entries):
            if idx > 0:
                cursor_x += self.item_spacing
            if icon is not None:
                cursor_x += self.icon_size + self.icon_gap
            lbl.set_position(cursor_x, self.y + (max_h - lbl.height) // 2)
            cursor_x += lbl.width

        self.width = max(0, cursor_x - self.x)
        self.height = max_h

    def do_render(self, surface: pygame.Surface):
        if not self._entries:
            return
        max_h = self.height
        cursor_x = self.x
        for idx, (icon, lbl) in enumerate(self._entries):
            if idx > 0:
                cursor_x += self.item_spacing
            if icon is not None:
                surface.blit(icon, (cursor_x, self.y + (max_h - self.icon_size) // 2))
                cursor_x += self.icon_size + self.icon_gap
            cursor_x += lbl.width


# ==============================================================================
# LAYOUT CONTAINERS & SCROLL VIEWPORT
# ==============================================================================
class UIBoxLayout(UIWidget):
    def __init__(self, space_between: int = 12, vertical: bool = True, x: int = 0, y: int = 0):
        super().__init__(width=0, height=0, x=x, y=y)
        self.space_between = space_between
        self.vertical = vertical

    def add(self, child: UIWidget):
        if child not in self.children:
            self.children.append(child)
            child.parent = self
        self.reposition()

    def reposition_children(self):
        self.reposition()

    def reposition(self):
        if not self.children:
            return
        if self.vertical:
            total_h, max_w = 0, 0
            for child in self.children:
                child.set_position(self.x, self.y + total_h)
                total_h += child.height + self.space_between
                max_w = max(max_w, child.width)
            self._rect.width = max_w
            self._rect.height = max(0, total_h - self.space_between)
        else:
            total_w, max_h = 0, 0
            for child in self.children:
                child.set_position(self.x + total_w, self.y)
                total_w += child.width + self.space_between
                max_h = max(max_h, child.height)
            self._rect.width = max(0, total_w - self.space_between)
            self._rect.height = max_h


class UIAnchorLayout(UIWidget):
    def __init__(self, width: int, height: int, x: int = 0, y: int = 0):
        super().__init__(width=width, height=height, x=x, y=y)
        self.anchored_children = []

    def add(self, child: UIWidget, anchor_x: str = "center", anchor_y: str = "center", align_x: int = 0, align_y: int = 0):
        super().add(child)
        self.anchored_children.append((child, anchor_x, anchor_y, align_x, align_y))
        self._position_anchored_child(child, anchor_x, anchor_y, align_x, align_y)

    def _position_anchored_child(self, child: UIWidget, anchor_x: str, anchor_y: str, align_x: int, align_y: int):
        cx = self.x + align_x if anchor_x == "left" else (
            self.x + self.width - child.width + align_x if anchor_x == "right" else self.x + (self.width - child.width) // 2 + align_x
        )
        cy = self.y + align_y if anchor_y == "top" else (
            self.y + self.height - child.height + align_y if anchor_y == "bottom" else self.y + (self.height - child.height) // 2 + align_y
        )
        child.set_position(cx, cy)

    def reposition_children(self):
        for child, ax, ay, alx, aly in self.anchored_children:
            self._position_anchored_child(child, ax, ay, alx, aly)


class ZZZScrollContainer(UIWidget):
    """Viewport dengan clipping otomatis & mousewheel scroll (vertical / horizontal)."""

    def __init__(
        self,
        width: int,
        height: int,
        axis: str = "vertical",
        scroll_speed: float = 36.0,
        show_scrollbar: bool = True
    ):
        super().__init__(width=width, height=height)
        self.axis = axis
        self.scroll_speed = scroll_speed
        self.show_scrollbar = show_scrollbar
        self.scroll_offset: float = 0.0
        self.max_scroll: float = 0.0
        self.total_content_size: float = 0.0

    def add_item(self, child: UIWidget, rel_x: int = 0, rel_y: int = 0):
        child._rel_x = rel_x
        child._rel_y = rel_y
        self.add(child)

    def set_content_size(self, total_size: float):
        self.total_content_size = float(total_size)
        viewport_size = float(self.height if self.axis == "vertical" else self.width)
        self.max_scroll = max(0.0, self.total_content_size - viewport_size)
        self.scroll_offset = max(0.0, min(self.max_scroll, self.scroll_offset))
        self.reposition_children()

    def scroll_by(self, delta: float):
        if self.max_scroll <= 0:
            return
        self.scroll_offset = max(0.0, min(self.max_scroll, self.scroll_offset + float(delta)))
        self.reposition_children()

    def reposition_children(self):
        ox = -int(self.scroll_offset) if self.axis == "horizontal" else 0
        oy = -int(self.scroll_offset) if self.axis == "vertical" else 0
        for child in self.children:
            rx = getattr(child, "_rel_x", 0)
            ry = getattr(child, "_rel_y", 0)
            child.set_position(self.x + rx + ox, self.y + ry + oy)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEWHEEL and self.max_scroll > 0:
            if self.rect.collidepoint(pygame.mouse.get_pos()):
                delta = event.x if (self.axis == "horizontal" and getattr(event, "x", 0) != 0) else event.y
                self.scroll_by(-delta * self.scroll_speed)
                return True

        if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            if not self.rect.collidepoint(event.pos):
                return False

        return super().handle_event(event)

    def draw(self, surface: pygame.Surface):
        if not self.visible:
            return
        old_clip = surface.get_clip()
        surface.set_clip(self.rect)
        super().draw(surface)
        surface.set_clip(old_clip)

        if self.show_scrollbar and self.max_scroll > 0:
            if self.axis == "vertical" and self.total_content_size > self.height:
                track_x = self.x + self.width - 7
                track_y = self.y + 8
                track_h = self.height - 16
                thumb_h = max(32, int(track_h * (self.height / self.total_content_size)))
                ratio = self.scroll_offset / max(1.0, self.max_scroll)
                thumb_y = track_y + int((track_h - thumb_h) * ratio)
                pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"], (track_x, thumb_y, 4, thumb_h), border_radius=2)
            elif self.axis == "horizontal" and self.total_content_size > self.width:
                track_x = self.x + 12
                track_y = self.y + self.height - 7
                track_w = self.width - 24
                thumb_w = max(44, int(track_w * (self.width / self.total_content_size)))
                ratio = self.scroll_offset / max(1.0, self.max_scroll)
                thumb_x = track_x + int((track_w - thumb_w) * ratio)
                pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (track_x, track_y, track_w, 4), border_radius=2)
                pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"], (thumb_x, track_y, thumb_w, 4), border_radius=2)


# ==============================================================================
# SHARED ZZZ MODAL, CARDS, & CONTROLS (1080P SCALED)
# ==============================================================================
class ZZZModalPanel(UIWidget):
    """Kontainer Modal standar ZZZ dengan Diagonal Hazard Header & Top-Right Skew Badge."""

    def __init__(
        self,
        width: int,
        height: int,
        title: str,
        subtitle: str = "",
        badge_text: str = "",
        badge_bg: Tuple[int, int, int] = ZZZ_PALETTE["volt_lime"],
        badge_fg: Tuple[int, int, int] = ZZZ_PALETTE["ink_black"],
        header_height: int = 68,
        shadow_offset: int = 6,
        on_close: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}
        self.header_height = header_height
        self.shadow_offset = shadow_offset
        self.badge_bg = badge_bg

        self._title_lbl = UILabel(
            text=title.upper(),
            font_size=20 if subtitle else 18,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self.add(self._title_lbl)

        self._subtitle_lbl: Optional[UILabel] = None
        if subtitle:
            self._subtitle_lbl = UILabel(
                text=subtitle,
                font_size=13,
                text_color=ZZZ_PALETTE["volt_lime"],
                is_bold=True,
                style_scope=self.style_scope
            )
            self.add(self._subtitle_lbl)

        self._badge_lbl: Optional[UILabel] = None
        if badge_text:
            self._badge_lbl = UILabel(
                text=badge_text,
                font_size=13,
                text_color=badge_fg,
                is_bold=True,
                style_scope=self.style_scope
            )
            self.add(self._badge_lbl)

        self._btn_close: Optional[TacticalButton] = None
        if on_close is not None:
            self._btn_close = TacticalButton(
                text="X" if header_height <= 56 else "BACK",
                width=40 if header_height <= 56 else 104,
                height=34,
                is_red=True,
                on_click=on_close,
                style_scope=self.style_scope
            )
            self.add(self._btn_close)

        self.reposition_children()

    def set_title(self, text: str):
        self._title_lbl.set_text(text.upper())

    def set_subtitle(self, text: str):
        if self._subtitle_lbl:
            self._subtitle_lbl.set_text(text)

    def set_badge_text(self, text: str):
        if self._badge_lbl:
            self._badge_lbl.set_text(text)
            self.reposition_children()

    def reposition_children(self):
        title_y = self.y + 13 if self._subtitle_lbl else self.y + (self.header_height - self._title_lbl.height) // 2
        self._title_lbl.set_position(self.x + 24, title_y)
        if self._subtitle_lbl:
            self._subtitle_lbl.set_position(self.x + 24, self.y + 43)

        right_cursor = self.x + self.width - 18
        if self._btn_close:
            self._btn_close.set_position(
                right_cursor - self._btn_close.width,
                self.y + (self.header_height - self._btn_close.height) // 2
            )
            right_cursor -= (self._btn_close.width + 14)

        if self._badge_lbl:
            self._badge_lbl.set_position(
                right_cursor - self._badge_lbl.width - 14,
                self.y + (self.header_height - self._badge_lbl.height) // 2
            )

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        draw_zzz_box(surface, self.rect, shadow_offset=self.shadow_offset, border_radius=16)

        header_rect = pygame.Rect(x + 2, y + 2, w - 4, self.header_height - 2)
        draw_diagonal_stripes(surface, header_rect, ZZZ_PALETTE["card_surface"], (25, 27, 34), stripe_w=10, gap=10, border_radius=14)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + self.header_height), (x + w - 2, y + self.header_height), 2)

        if self._badge_lbl and self._badge_lbl.text:
            pill_w = self._badge_lbl.width + 28
            pill_h = 26
            pill_rect = pygame.Rect(self._badge_lbl.x - 14, y + (self.header_height - pill_h) // 2, pill_w, pill_h)
            draw_skew_tag(surface, pill_rect, self.badge_bg, ZZZ_PALETTE["ink_black"], skew=7)


class ZZZStatCard(UIWidget):
    """Kartu Statistik umum (mendukung left accent stripe atau segmented progress bar)."""

    def __init__(
        self,
        title: str,
        value_str: str,
        accent_color: Tuple[int, int, int],
        unit_suffix: str = "",
        progress_ratio: Optional[float] = None,
        width: int = 230,
        height: int = 82,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.accent_color = accent_color
        self.progress_ratio = progress_ratio

        self._lbl_title = UILabel(title.upper(), font_size=12, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
        self._lbl_val = UILabel(value_str, font_size=24, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self._lbl_unit = UILabel(unit_suffix.upper(), font_size=12, text_color=accent_color, is_bold=True, style_scope=style_scope) if unit_suffix else None

        self.add(self._lbl_title)
        self.add(self._lbl_val)
        if self._lbl_unit:
            self.add(self._lbl_unit)
        self.reposition_children()

    def reposition_children(self):
        self._lbl_title.set_position(self.x + 15, self.y + 10)
        self._lbl_val.set_position(self.x + 15, self.y + 31)
        if self._lbl_unit:
            self._lbl_unit.set_position(self.x + self.width - self._lbl_unit.width - 14, self.y + 41)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 3, w, h), border_radius=12)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], self.rect, border_radius=12)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], self.rect, width=1, border_radius=12)

        if self.progress_ratio is None:
            pygame.draw.rect(surface, self.accent_color, (x + 1, y + 12, 6, h - 24), border_radius=3)
        else:
            bar_x, bar_y, bar_w = x + 14, y + h - 15, w - 28
            segments, seg_gap = 8, 4
            seg_w = (bar_w - seg_gap * (segments - 1)) // segments
            active = max(1, int(round(max(0.0, min(1.0, self.progress_ratio)) * segments))) if self.progress_ratio > 0 else 0
            for i in range(segments):
                col = self.accent_color if i < active else ZZZ_PALETTE["asphalt_dark"]
                pygame.draw.rect(surface, col, (bar_x + i * (seg_w + seg_gap), bar_y, seg_w, 6), border_radius=2)


class ZZZKeyValueCard(UIWidget):
    """Kartu Baris Key-Value standar ZZZ."""

    def __init__(self, key_text: str, val_text: str = "", width: int = 320, height: int = 44, style_scope: Optional[dict] = None):
        super().__init__(width=width, height=height)
        self._lbl_key = UILabel(key_text.upper(), font_size=14, text_color=ZZZ_PALETTE["off_white"] if not val_text else ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
        self._lbl_val = UILabel(val_text, font_size=15, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope) if val_text else None
        self.add(self._lbl_key)
        if self._lbl_val:
            self.add(self._lbl_val)
        self.reposition_children()

    def reposition_children(self):
        self._lbl_key.set_position(self.x + 16, self.y + (self.height - self._lbl_key.height) // 2)
        if self._lbl_val:
            self._lbl_val.set_position(self.x + self.width - self._lbl_val.width - 16, self.y + (self.height - self._lbl_val.height) // 2)

    def do_render(self, surface: pygame.Surface):
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], self.rect, border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], self.rect, width=1, border_radius=10)


class UnitCardSlotWidget(ZZZInteractiveWidget):
    """Kartu Agent / Unit bergaya ZZZ (Dipakai bersama oleh Loadout & Almanac)."""

    def __init__(
        self,
        unit_data: Optional[Dict] = None,
        slot_index: Optional[int] = None,
        width: int = 216,
        height: int = 336,
        on_click: Optional[Callable[[Dict], None]] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height, on_click=on_click)
        self.slot_index = slot_index
        self.unit_data = unit_data
        self.selected = False
        self._thumb_surf: Optional[pygame.Surface] = None

        self._slot_title = UILabel(
            f"SLOT 0{slot_index + 1}", font_size=13, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope
        ) if isinstance(slot_index, int) else None
        if self._slot_title:
            self.add(self._slot_title)

        if unit_data:
            img_path = resolve_portrait_path(unit_data)
            thumb_h = (height - 68) if self._slot_title else (height - 38)
            self._thumb_surf = get_cached_unit_image(img_path, width - 4, thumb_h)

            stats = unit_data.get("Stats") if isinstance(unit_data.get("Stats"), dict) else {}
            cost_val = stats.get("Point") or unit_data.get("Point") or unit_data.get("Price") or unit_data.get("Cost") or 0
            try:
                self.cost_val = int(cost_val)
            except (ValueError, TypeError):
                self.cost_val = 0

            self._tier_label = UILabel(str(unit_data.get("Tier", "I")), font_size=13, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
            self._cost_label = UILabel(f"{self.cost_val} PTS", font_size=12, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
            self._name_label = UILabel(str(unit_data.get("Name") or unit_data.get("name") or "Unit").upper(), font_size=14, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
            self.add(self._tier_label)
            self.add(self._cost_label)
            self.add(self._name_label)
        else:
            self.cost_val = 0
            self._empty_label = UILabel("EMPTY", font_size=16, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
            self.add(self._empty_label)

        self.reposition_children()

    def _trigger_click(self, event: pygame.event.Event):
        if self.on_click and self.unit_data:
            self.on_click(self.unit_data)

    def set_selected(self, selected: bool):
        self.selected = selected
        if self._slot_title:
            self._slot_title.set_color(ZZZ_PALETTE["ink_black"] if selected else ZZZ_PALETTE["text_muted"])

    def reposition_children(self):
        offset_y = 0
        if self._slot_title:
            self._slot_title.set_position(self.x + (self.width - self._slot_title.width) // 2, self.y + 6)
            offset_y = 28

        if self.unit_data:
            self._tier_label.set_position(self.x + 15, self.y + 8 + offset_y)
            self._cost_label.set_position(self.x + self.width - self._cost_label.width - 14, self.y + 9 + offset_y)
            self._name_label.set_position(self.x + (self.width - self._name_label.width) // 2, self.y + self.height - 29)
        else:
            self._empty_label.set_position(
                self.x + (self.width - self._empty_label.width) // 2,
                self.y + (self.height - self._empty_label.height) // 2 + (offset_y // 2)
            )

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 3, y + 4, w, h), border_radius=12)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (x, y, w, h), border_radius=12)

        if self._slot_title:
            header_bg = ZZZ_PALETTE["volt_lime"] if self.selected else ZZZ_PALETTE["asphalt_dark"]
            pygame.draw.rect(surface, header_bg, (x + 1, y + 1, w - 2, 28), border_top_left_radius=11, border_top_right_radius=11)
            pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 1, y + 29), (x + w - 1, y + 29), 2)

        if self.unit_data:
            img_y = y + 30 if self._slot_title else y + 3
            img_h = (h - 68) if self._slot_title else (h - 38)
            pygame.draw.rect(surface, (26, 29, 36), (x + 2, img_y, w - 4, img_h))
            if self._thumb_surf:
                surface.blit(self._thumb_surf, (x + 2, img_y))

            badge_y = img_y + 6
            draw_skew_tag(surface, pygame.Rect(x + 7, badge_y, 34, 22), ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=5)

            if self.cost_val > 0:
                cost_w = self._cost_label.width + 16
                pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + w - cost_w - 7, badge_y, cost_w, 22), border_radius=6)
                pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (x + w - cost_w - 7, badge_y, cost_w, 22), width=1, border_radius=6)

            pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], (x + 1, y + h - 36, w - 2, 35), border_bottom_left_radius=11, border_bottom_right_radius=11)
            pygame.draw.line(surface, ZZZ_PALETTE["border_rim"], (x + 1, y + h - 36), (x + w - 1, y + h - 36), 1)
            bar_col = ZZZ_PALETTE["volt_lime"] if (self.hovered or self.selected) else ZZZ_PALETTE["street_orange"]
            pygame.draw.rect(surface, bar_col, (x + 14, y + h - 4, w - 28, 4), border_radius=2)

        border_color = ZZZ_PALETTE["volt_lime"] if (self.hovered or self.selected) else ZZZ_PALETTE["border_rim"]
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=2, border_radius=12)


class TacticalButton(ZZZInteractiveWidget):
    def __init__(
        self,
        text: str = "",
        width: int = 172,
        height: int = 44,
        is_green: bool = False,
        is_red: bool = False,
        on_click: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height, on_click=on_click)
        if is_green:
            self.normal_bg, self.hover_bg, self.press_bg = ZZZ_PALETTE["volt_lime"], (236, 255, 70), (180, 210, 0)
            self.normal_border, self.normal_text_color, self.hover_text_color = ZZZ_PALETTE["ink_black"], ZZZ_PALETTE["ink_black"], ZZZ_PALETTE["ink_black"]
        elif is_red:
            self.normal_bg, self.hover_bg, self.press_bg = ZZZ_PALETTE["hot_coral"], (255, 85, 128), (205, 35, 78)
            self.normal_border, self.normal_text_color, self.hover_text_color = ZZZ_PALETTE["ink_black"], ZZZ_PALETTE["off_white"], ZZZ_PALETTE["off_white"]
        else:
            self.normal_bg, self.hover_bg, self.press_bg = ZZZ_PALETTE["card_surface"], ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["street_orange"]
            self.normal_border, self.normal_text_color, self.hover_text_color = ZZZ_PALETTE["border_rim"], ZZZ_PALETTE["off_white"], ZZZ_PALETTE["ink_black"]

        self._label = UILabel(text.upper(), font_size=14, text_color=self.normal_text_color, is_bold=True, style_scope=style_scope)
        self.add(self._label)
        self.reposition_children()

    def _on_hover_changed(self, hovered: bool):
        self._label.set_color(self.hover_text_color if hovered else self.normal_text_color)

    def _on_press_changed(self, pressed: bool):
        self.reposition_children()

    def reposition_children(self):
        offset = 2 if self.pressed else 0
        self._label.set_position(
            self.x + (self.width - self._label.width) // 2 + offset,
            self.y + (self.height - self._label.height) // 2 + offset
        )

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        radius = min(12, h // 2)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 3, w, h), border_radius=radius)
        offset = 2 if self.pressed else 0
        bg = self.press_bg if self.pressed else (self.hover_bg if self.hovered else self.normal_bg)
        border = ZZZ_PALETTE["ink_black"] if (self.pressed or self.hovered) else self.normal_border
        pygame.draw.rect(surface, bg, (x + offset, y + offset, w, h), border_radius=radius)
        pygame.draw.rect(surface, border, (x + offset, y + offset, w, h), width=2, border_radius=radius)


class TacticalSideCard(ZZZInteractiveWidget):
    def __init__(
        self,
        title: str,
        subtitle: str,
        icon_str: str = "[G]",
        title_color: Optional[Tuple[int, int, int]] = None,
        width: int = 310,
        height: int = 82,
        is_active: bool = False,
        on_click: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height, on_click=on_click)
        self.is_active = is_active
        self.tag_color = title_color or ZZZ_PALETTE["street_orange"]

        self._title_label = UILabel(title.upper(), font_size=16, text_color=ZZZ_PALETTE["ink_black"] if is_active else ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self._sub_label = UILabel(subtitle, font_size=13, text_color=(45, 48, 54) if is_active else ZZZ_PALETTE["text_muted"], is_bold=is_active, style_scope=style_scope)
        self._icon_label = UILabel(icon_str, font_size=14, text_color=ZZZ_PALETTE["volt_lime"] if is_active else ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self.add(self._title_label)
        self.add(self._sub_label)
        self.add(self._icon_label)
        self.reposition_children()

    def set_active(self, active: bool):
        self.is_active = active
        self._title_label.set_color(ZZZ_PALETTE["ink_black"] if active else ZZZ_PALETTE["off_white"])
        self._sub_label.set_color((45, 48, 54) if active else ZZZ_PALETTE["text_muted"])
        self._icon_label.set_color(ZZZ_PALETTE["volt_lime"] if active else ZZZ_PALETTE["off_white"])

    def reposition_children(self):
        self._title_label.set_position(self.x + 22, self.y + 14)
        self._sub_label.set_position(self.x + 22, self.y + 44)
        badge_w = max(42, self._icon_label.width + 18)
        badge_x = self.x + self.width - badge_w - 10
        self._icon_label.set_position(badge_x + (badge_w - self._icon_label.width) // 2, self.y + (self.height - self._icon_label.height) // 2)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 3, y + 4, w, h), border_radius=14)
        bg = ZZZ_PALETTE["volt_lime"] if self.is_active else (ZZZ_PALETTE["card_hover"] if self.hovered else ZZZ_PALETTE["card_surface"])
        border = ZZZ_PALETTE["ink_black"] if self.is_active else (ZZZ_PALETTE["volt_lime"] if self.hovered else ZZZ_PALETTE["border_rim"])
        pygame.draw.rect(surface, bg, (x, y, w, h), border_radius=14)
        pygame.draw.rect(surface, border, (x, y, w, h), width=2, border_radius=14)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"] if self.is_active else self.tag_color, (x + 8, y + 12, 6, h - 24), border_radius=3)

        badge_w = max(42, self._icon_label.width + 18)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"] if self.is_active else ZZZ_PALETTE["asphalt_dark"], (x + w - badge_w - 10, y + (h - 32) // 2, badge_w, 32), border_radius=8)
        if self.is_active:
            pts = [(x + w + 2, y + h // 2 - 11), (x + w + 14, y + h // 2), (x + w + 2, y + h // 2 + 11)]
            pygame.draw.polygon(surface, ZZZ_PALETTE["street_orange"], pts)
            pygame.draw.polygon(surface, ZZZ_PALETTE["ink_black"], pts, width=2)


class UIToggleButton(ZZZInteractiveWidget):
    def __init__(self, is_on: bool = False, width: int = 104, height: int = 34, on_toggle: Optional[Callable[[bool], None]] = None, style_cfg: Optional[dict] = None):
        super().__init__(width=width, height=height)
        self.is_on = is_on
        self.on_toggle = on_toggle
        self._label = UILabel("ON" if is_on else "OFF", font_size=13, is_bold=True)
        self.add(self._label)
        self._update_appearance()

    def set_state(self, is_on: bool):
        if self.is_on != is_on:
            self.is_on = is_on
            self._update_appearance()

    def _trigger_click(self, event: pygame.event.Event):
        self.is_on = not self.is_on
        self._update_appearance()
        if self.on_toggle:
            self.on_toggle(self.is_on)

    def _update_appearance(self):
        self.bg_color = ZZZ_PALETTE["volt_lime"] if self.is_on else ZZZ_PALETTE["asphalt_dark"]
        self.border_color = ZZZ_PALETTE["ink_black"] if self.is_on else ZZZ_PALETTE["border_rim"]
        self._label.set_text("ON" if self.is_on else "OFF")
        self._label.set_color(ZZZ_PALETTE["ink_black"] if self.is_on else ZZZ_PALETTE["text_muted"])
        self.reposition_children()

    def reposition_children(self):
        lx = (self.x + 18) if self.is_on else (self.x + self.width - self._label.width - 18)
        self._label.set_position(lx, self.y + (self.height - self._label.height) // 2)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        radius = h // 2
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 3, w, h), border_radius=radius)
        pygame.draw.rect(surface, self.bg_color, (x, y, w, h), border_radius=radius)
        pygame.draw.rect(surface, ZZZ_PALETTE["off_white"] if self.hovered else self.border_color, (x, y, w, h), width=2, border_radius=radius)
        thumb_r = (h - 10) // 2
        thumb_cx = (x + w - thumb_r - 6) if self.is_on else (x + thumb_r + 6)
        pygame.draw.circle(surface, ZZZ_PALETTE["ink_black"] if self.is_on else ZZZ_PALETTE["off_white"], (thumb_cx, y + h // 2), thumb_r)


class UISettingTabButton(ZZZInteractiveWidget):
    def __init__(self, icon_str: str, is_active: bool = False, width: int = 76, height: int = 62, on_click: Optional[Callable] = None, style_cfg: Optional[dict] = None):
        super().__init__(width=width, height=height, on_click=on_click)
        self.is_active = is_active
        self._label = UILabel(icon_str, font_size=14, is_bold=True)
        self.add(self._label)
        self._update_colors()

    def set_active(self, active: bool):
        if self.is_active != active:
            self.is_active = active
            self._update_colors()

    def _update_colors(self):
        self.bg_color = ZZZ_PALETTE["volt_lime"] if self.is_active else ZZZ_PALETTE["card_surface"]
        self.border_color = ZZZ_PALETTE["ink_black"] if self.is_active else ZZZ_PALETTE["border_rim"]
        self._label.set_color(ZZZ_PALETTE["ink_black"] if self.is_active else ZZZ_PALETTE["text_muted"])
        self.reposition_children()

    def reposition_children(self):
        self._label.set_position(self.x + (self.width - self._label.width) // 2, self.y + (self.height - self._label.height) // 2)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        bg = ZZZ_PALETTE["card_hover"] if (self.hovered and not self.is_active) else self.bg_color
        pygame.draw.rect(surface, bg, (x, y, w, h), border_top_left_radius=14, border_bottom_left_radius=14)
        pygame.draw.rect(surface, self.border_color, (x, y, w, h), width=2, border_top_left_radius=14, border_bottom_left_radius=14)
        if self.is_active:
            pygame.draw.rect(surface, ZZZ_PALETTE["street_orange"], (x + 5, y + 12, 5, h - 24), border_radius=2)


class UISlider(UIWidget):
    def __init__(self, value: float = 50.0, min_value: float = 0.0, max_value: float = 100.0, width: int = 320, height: int = 34, on_change: Optional[Callable] = None):
        super().__init__(width=width, height=height)
        self.min_value, self.max_value, self.value = min_value, max_value, value
        self.on_change = on_change
        self.dragging = False

    def event(self, event_name: str):
        def decorator(func):
            if event_name == "on_change":
                self.on_change = func
            return func
        return decorator

    def _val_from_pos(self, mouse_x: int) -> float:
        ratio = max(0, min(self.width, mouse_x - self.x)) / max(1, self.width)
        return self.min_value + ratio * (self.max_value - self.min_value)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            self.dragging = True
            self._update_val(self._val_from_pos(event.pos[0]))
            return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.dragging:
            self.dragging = False
            return True
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            self._update_val(self._val_from_pos(event.pos[0]))
            return True
        return False

    def _update_val(self, new_val: float):
        old_val = self.value
        self.value = max(self.min_value, min(self.max_value, new_val))
        if self.value != old_val and self.on_change:
            class SliderChangeEvent:
                def __init__(self, val):
                    self.new_value = val
            self.on_change(SliderChangeEvent(self.value))

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        cy = y + h // 2
        track_rect = pygame.Rect(x, cy - 7, w, 14)
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], track_rect, border_radius=7)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], track_rect, width=1, border_radius=7)

        ratio = (self.value - self.min_value) / max(0.001, (self.max_value - self.min_value))
        fill_w = int(w * ratio)
        if fill_w > 2:
            pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"], (x + 1, cy - 6, fill_w - 1, 12), border_radius=6)

        knob_rect = pygame.Rect(x + fill_w - 8, cy - 12, 16, 24)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (knob_rect.x + 2, knob_rect.y + 3, 16, 24), border_radius=5)
        pygame.draw.rect(surface, ZZZ_PALETTE["off_white"], knob_rect, border_radius=5)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], knob_rect, width=2, border_radius=5)


class SubCampaignCardWidget(ZZZInteractiveWidget):
    DIFFICULTY_COLORS = {
        "Tutorial": ZZZ_PALETTE["electric_cyan"],
        "Easy": ZZZ_PALETTE["volt_lime"],
        "Beginner": ZZZ_PALETTE["volt_lime"],
        "Medium": ZZZ_PALETTE["street_orange"],
        "Hard": ZZZ_PALETTE["hot_coral"],
        "Insane": (195, 95, 255),
    }

    def __init__(
        self,
        title: str,
        difficulty: str = "Medium",
        image_path: Optional[str] = None,
        width: int = 360,
        height: int = 152,
        on_click: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height, on_click=on_click)
        self._thumbnail_surface = UIAssetCache.get_filled_image(image_path, width - 4, height - 38)
        self.diff_bg = self.DIFFICULTY_COLORS.get(difficulty, ZZZ_PALETTE["volt_lime"])
        self._diff_badge = UILabel(difficulty.upper(), font_size=12, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
        self._title_label = UILabel(title.upper(), font_size=15, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self.add(self._diff_badge)
        self.add(self._title_label)
        self.reposition_children()

    def reposition_children(self):
        self._diff_badge.set_position(self.x + self.width - self._diff_badge.width - 18, self.y + 11)
        self._title_label.set_position(self.x + 14, self.y + self.height - 29)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 4, y + 5, w, h), border_radius=14)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (x, y, w, h), border_radius=14)

        if self._thumbnail_surface:
            surface.blit(self._thumbnail_surface, (x + 2, y + 2))
            if self.hovered:
                overlay = pygame.Surface((w - 4, h - 38), pygame.SRCALPHA)
                overlay.fill((216, 250, 0, 28))
                surface.blit(overlay, (x + 2, y + 2))
        else:
            bg_color = (36, 40, 50) if self.hovered else (26, 29, 36)
            pygame.draw.rect(surface, bg_color, (x + 2, y + 2, w - 4, h - 38), border_top_left_radius=12, border_top_right_radius=12)

        pill_w = self._diff_badge.width + 24
        draw_skew_tag(surface, pygame.Rect(x + w - pill_w - 8, y + 8, pill_w, 24), self.diff_bg, ZZZ_PALETTE["ink_black"], skew=6)

        title_bg_h = 36
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], (x + 1, y + h - title_bg_h, w - 2, title_bg_h - 1), border_bottom_left_radius=13, border_bottom_right_radius=13)
        accent_stripe = ZZZ_PALETTE["volt_lime"] if self.hovered else ZZZ_PALETTE["street_orange"]
        draw_diagonal_stripes(surface, pygame.Rect(x + w - 54, y + h - title_bg_h + 6, 42, title_bg_h - 12), ZZZ_PALETTE["asphalt_dark"], accent_stripe, stripe_w=5, gap=6, border_radius=5)

        border_color = ZZZ_PALETTE["volt_lime"] if (self.hovered or self.pressed) else ZZZ_PALETTE["border_rim"]
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=2, border_radius=14)


# ==============================================================================
# UI FACTORY & STARTUP CACHE WARMUP
# ==============================================================================
class UIFactory:
    """Factory UI Utama & Orchestrator Pre-Cache Startup (1080p Ready)."""

    def __init__(self, sfx_mgr=None, style_scope: Optional[dict] = None):
        self.sfx_mgr = sfx_mgr
        self.style_scope = style_scope or {}

    def _wrap_click(self, callback: Optional[Callable]) -> Optional[Callable]:
        if callback is None and self.sfx_mgr is None:
            return None

        def _wrapped(arg=None):
            if self.sfx_mgr:
                self.sfx_mgr.play("UIClick")
            if callback:
                callback(arg)
        return _wrapped

    def warmup_cache(
        self,
        portrait_paths: Iterable[str] = (),
        portrait_sizes: Iterable[Tuple[int, int]] = ((212, 268), (172, 218), (260, 340), (198, 264), (180, 236)),
        thumbnail_paths: Iterable[str] = (),
        thumbnail_sizes: Iterable[Tuple[int, int]] = ((356, 114),),
        gradient_specs: Iterable[Tuple[int, int, Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]] = (),
        stripe_specs: Iterable[Tuple[int, int, Tuple[int, int, int], Tuple[int, int, int], int, int, int]] = (),
    ):
        """Memuat & menskalakan seluruh aset UI ke RAM saat Startup Pygame-CE."""
        default_font = self.style_scope.get("font_name", "Segoe UI")
        for f_name in {default_font, "Segoe UI", "Arial Black"}:
            for sz in (11, 12, 13, 14, 15, 16, 17, 18, 20, 22, 24, 26):
                for bold in (False, True):
                    UIAssetCache.get_font(f_name, sz, bold)

        for icon_name in ("Blueprint", "Diamond", "Cash"):
            for sz in (14, 16, 18, 20):
                UIAssetCache.get_icon(icon_name, sz, sz)

        p_sizes = list(portrait_sizes)
        for p_path in set(filter(None, portrait_paths)):
            for w, h in p_sizes:
                UIAssetCache.get_fitted_image(p_path, w, h)

        t_sizes = list(thumbnail_sizes)
        for t_path in set(filter(None, thumbnail_paths)):
            for w, h in t_sizes:
                UIAssetCache.get_filled_image(t_path, w, h)

        for w, h, c_top, c_mid, c_bot, dot in gradient_specs:
            UIAssetCache.get_vertical_gradient(w, h, c_top, c_mid, c_bot, dot, border_radius=14)

        for w, h, bg, st, sw, gap, rad in stripe_specs:
            UIAssetCache.get_stripe_surface(w, h, bg, st, sw, gap, rad)

    def create_label(self, text: str, font_size: int = 15, color: Optional[Tuple[int, int, int]] = None, is_bold: bool = False) -> UILabel:
        return UILabel(text=text, font_size=font_size, text_color=color, is_bold=is_bold, style_scope=self.style_scope)

    def create_button(self, text: str, width: int = 172, height: int = 44, is_green: bool = False, is_red: bool = False, on_click: Optional[Callable] = None) -> TacticalButton:
        return TacticalButton(text=text, width=width, height=height, is_green=is_green, is_red=is_red, on_click=self._wrap_click(on_click), style_scope=self.style_scope)

    def create_side_menu_card(self, title: str, subtitle: str, icon_str: str = "[G]", title_color: Optional[Tuple[int, int, int]] = None, width: int = 310, height: int = 82, is_active: bool = False, on_click: Optional[Callable] = None) -> TacticalSideCard:
        return TacticalSideCard(title=title, subtitle=subtitle, icon_str=icon_str, title_color=title_color, width=width, height=height, is_active=is_active, on_click=self._wrap_click(on_click), style_scope=self.style_scope)

    def create_toggle(self, is_on: bool = False, width: int = 104, height: int = 34, on_toggle: Optional[Callable[[bool], None]] = None, style_cfg: Optional[dict] = None) -> UIToggleButton:
        return UIToggleButton(is_on=is_on, width=width, height=height, on_toggle=self._wrap_click(on_toggle), style_cfg=style_cfg)

    def create_tab_button(self, icon_str: str, is_active: bool = False, width: int = 76, height: int = 62, on_click: Optional[Callable] = None, style_cfg: Optional[dict] = None) -> UISettingTabButton:
        return UISettingTabButton(icon_str=icon_str, is_active=is_active, width=width, height=height, on_click=self._wrap_click(on_click), style_cfg=style_cfg)

    def create_sub_campaign_card(self, title: str, difficulty: str = "Medium", image_path: Optional[str] = None, width: int = 360, height: int = 152, on_click: Optional[Callable] = None) -> SubCampaignCardWidget:
        return SubCampaignCardWidget(title=title, difficulty=difficulty, image_path=image_path, width=width, height=height, on_click=self._wrap_click(on_click), style_scope=self.style_scope)

    def create_vbox(self, spacing: int = 12) -> UIBoxLayout:
        return UIBoxLayout(space_between=spacing, vertical=True)

    def create_hbox(self, spacing: int = 12) -> UIBoxLayout:
        return UIBoxLayout(space_between=spacing, vertical=False)

    def attach(self, parent: UIWidget, child: UIWidget) -> UIWidget:
        parent.add(child)
        return parent