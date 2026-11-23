import os
import pygame
from typing import Callable, Optional, Tuple, List, Dict, Iterable, Any
from ..Database.PortraitMapper import get_portrait_mapper

# ==============================================================================
# MODERN ROBLOX TOWER DEFENSE SIMULATOR (TDS) PALETTE & CENTRALIZED PRESETS
# ==============================================================================
TDS_PALETTE: Dict[str, Tuple[int, int, int]] = {
    # Base Surfaces (Modern Tactical Slate)
    "bg_deep": (14, 18, 25),
    "asphalt_dark": (16, 21, 30),
    "asphalt_panel": (22, 28, 39),
    "header_bg": (27, 35, 49),
    "card_surface": (31, 40, 56),
    "card_hover": (41, 53, 74),
    "card_press": (19, 25, 35),

    # Borders & Shadows
    "border_dark": (9, 12, 18),
    "ink_black": (10, 14, 20),
    "border_rim": (56, 70, 96),
    "border_highlight": (92, 118, 162),

    # Modern Roblox TDS Signature Accents
    "tds_blue": (43, 140, 255),        # Primary Tactical Blue
    "tds_blue_hover": (72, 160, 255),
    "tds_blue_press": (28, 108, 210),
    "tds_cyan": (56, 189, 248),        # Secondary Sky Cyan
    "tds_green": (34, 197, 94),        # Cash / Triumph / Equip Emerald
    "tds_green_hover": (56, 216, 114),
    "tds_green_press": (22, 158, 72),
    "tds_gold": (245, 166, 35),        # Coins / Level / Prestige Gold
    "tds_red": (239, 68, 68),          # Danger / Close Crimson
    "tds_red_hover": (248, 96, 96),
    "tds_red_press": (196, 44, 44),

    # Typography
    "off_white": (248, 250, 252),
    "text_muted": (154, 168, 190),
}

# ==============================================================================
# CENTRALIZED UI PRESETS (LAYOUT, SIZING, RADII, TYPOGRAPHY)
# ==============================================================================
UI_PRESETS: Dict[str, Any] = {
    "font": {
        "primary": "Segoe UI",
        "display": "Arial Black",
        "title_lg": 20,
        "title_md": 18,
        "title_sm": 15,
        "body": 14,
        "caption": 12,
        "micro": 11,
    },
    "modal": {
        "header_height": 62,
        "border_radius": 12,
        "border_width": 2,
        "shadow_offset": 5,
        "padding_x": 24,
    },
    "card": {
        "border_radius": 10,
        "border_width": 2,
        "shadow_offset": 3,
    },
    "button": {
        "width": 172,
        "height": 42,
        "border_radius": 8,
        "font_size": 14,
    },
    "badge": {
        "border_radius": 6,
        "height": 24,
        "pad_x": 12,
    },
    "stat_card": {
        "width": 240,
        "height": 78,
        "border_radius": 10,
    },
    "kv_card": {
        "width": 320,
        "height": 48,
        "border_radius": 8,
    },
    "toggle": {
        "width": 96,
        "height": 32,
    },
    "slider": {
        "width": 320,
        "height": 34,
    },
    "tab_button": {
        "width": 82,
        "height": 58,
        "border_radius": 10,
    },
    "profile": {
        "modal_width": 900,
        "modal_height": 600,
        "slot_count": 5,
        "slot_card_width": 824,
        "slot_card_height": 124,
        "slot_spacing": 14,
        "scroll_speed": 42.0,
    },
    "loadout": {
        "modal_width": 1140,
        "modal_height": 740,
        "slot_width": 252,
        "slot_height": 228,
        "slot_spacing_x": 22,
        "slots_y": 78,
        "subcard_y": 322,
        "subcard_height": 396,
    },
    "almanac": {
        "modal_width": 1340,
        "modal_height": 720,
        "columns": 6,
        "card_width": 194,
        "card_height": 236,
        "gap_x": 18,
        "gap_y": 18,
        "scroll_speed": 40.0,
    },
    "research_show": {
        "modal_width": 960,
        "modal_height": 560,
    },
    "shop": {
        "modal_width": 1120,
        "modal_height": 620,
    },
    "settings": {
        "dialog_width": 760,
        "dialog_height": 500,
        "tab_width": 82,
    },
}


# ==============================================================================
# CENTRALIZED PYGAME-CE ASSET & SURFACE CACHE (STARTUP WARMUP READY)
# ==============================================================================
class UIAssetCache:
    """Global RAM Cache untuk Font, Gambar Fit/Fill, Ikon, dan Gradient Pygame-CE."""

    _fonts: Dict[Tuple[str, int, bool], pygame.font.Font] = {}
    _raw_images: Dict[str, pygame.Surface] = {}
    _fitted_images: Dict[Tuple[str, int, int], pygame.Surface] = {}
    _filled_images: Dict[Tuple[str, int, int], pygame.Surface] = {}
    _icons: Dict[Tuple[str, int, int], pygame.Surface] = {}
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
                decal_mgr = get_portrait_mapper()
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

        decal_mgr = get_portrait_mapper()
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
    def get_vertical_gradient(
        cls,
        width: int,
        height: int,
        c_top: Tuple[int, int, int],
        c_mid: Tuple[int, int, int],
        c_bot: Tuple[int, int, int],
        dot_color: Tuple[int, int, int],
        border_radius: int = 10
    ) -> pygame.Surface:
        key = (width, height, c_top, c_mid, c_bot, dot_color, border_radius)
        cached = cls._gradients.get(key)
        if cached is not None:
            return cached

        surf = pygame.Surface((width, height), pygame.SRCALPHA)
        split_y = int(height * 0.55)
        for y in range(height):
            if y <= split_y:
                t = y / max(1, split_y)
                col = tuple(int(c_top[i] + (c_mid[i] - c_top[i]) * t) for i in range(3))
            else:
                t = (y - split_y) / max(1, height - split_y)
                col = tuple(int(c_mid[i] + (c_bot[i] - c_mid[i]) * t) for i in range(3))
            pygame.draw.line(surf, (*col, 255), (0, y), (width, y))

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
    return get_portrait_mapper().resolve_portrait_path(unit_data)


def get_cached_unit_image(img_path: Optional[str], width: int, height: int) -> Optional[pygame.Surface]:
    return UIAssetCache.get_fitted_image(img_path, width, height)


def get_cached_icon(icon_name: str, size: int = 16) -> Optional[pygame.Surface]:
    return UIAssetCache.get_icon(icon_name, size, size)


# ==============================================================================
# MODERN ROBLOX TDS DRAWING HELPERS
# ==============================================================================
def draw_tds_box(
    surface: pygame.Surface,
    rect: pygame.Rect,
    bg_color: Tuple[int, int, int] = TDS_PALETTE["asphalt_panel"],
    border_color: Tuple[int, int, int] = TDS_PALETTE["border_rim"],
    shadow_offset: int = 4,
    border_radius: int = 10,
    border_width: int = 2,
    top_bevel: bool = True
):
    """Menggambar kontainer modern ala Roblox Tower Defense Simulator dengan soft drop shadow & top highlight."""
    if shadow_offset > 0:
        pygame.draw.rect(
            surface,
            TDS_PALETTE["ink_black"],
            (rect.x + 2, rect.y + shadow_offset, rect.width, rect.height),
            border_radius=border_radius
        )
    pygame.draw.rect(surface, bg_color, rect, border_radius=border_radius)
    if top_bevel and rect.width > 16 and rect.height > 12:
        bevel_col = (
            min(255, bg_color[0] + 18),
            min(255, bg_color[1] + 22),
            min(255, bg_color[2] + 30),
        )
        pygame.draw.line(
            surface,
            bevel_col,
            (rect.x + border_radius, rect.y + 2),
            (rect.x + rect.width - border_radius, rect.y + 2),
            1
        )
    if border_width > 0:
        pygame.draw.rect(surface, border_color, rect, width=border_width, border_radius=border_radius)


def draw_tds_badge(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fill_color: Tuple[int, int, int],
    border_color: Optional[Tuple[int, int, int]] = None,
    border_radius: int = 6
):
    """Menggambar badge pill/tag modern bergaya Roblox TDS."""
    pygame.draw.rect(surface, fill_color, rect, border_radius=border_radius)
    if border_color:
        pygame.draw.rect(surface, border_color, rect, width=1, border_radius=border_radius)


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


class TDSInteractiveWidget(UIWidget):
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
        self.text_color = text_color or TDS_PALETTE["off_white"]
        self.font_name = self.style_scope.get(
            "font_name",
            UI_PRESETS["font"]["display"] if (is_bold and font_size >= 19) else UI_PRESETS["font"]["primary"]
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


class BlankPortraitBoxWidget(UIWidget):
    """Preset Frame Potret Kosong (Blank) bergaya Roblox TDS."""

    def __init__(
        self,
        width: int = 180,
        height: int = 200,
        placeholder_text: str = "BLANK",
        sub_text: str = "",
        accent_color: Optional[Tuple[int, int, int]] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.accent_color = accent_color or TDS_PALETTE["border_rim"]
        self._main_lbl = UILabel(
            placeholder_text.upper(),
            font_size=13,
            text_color=TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=style_scope
        )
        self._sub_lbl = UILabel(
            sub_text.upper(),
            font_size=11,
            text_color=TDS_PALETTE["border_highlight"],
            is_bold=True,
            style_scope=style_scope
        ) if sub_text else None

        self.add(self._main_lbl)
        if self._sub_lbl:
            self.add(self._sub_lbl)
        self.reposition_children()

    def set_accent_color(self, color: Tuple[int, int, int]):
        self.accent_color = color

    def set_placeholder_text(self, text: str, sub_text: str = ""):
        self._main_lbl.set_text(text.upper())
        if self._sub_lbl:
            self._sub_lbl.set_text(sub_text.upper())
        self.reposition_children()

    def reposition_children(self):
        if self._sub_lbl and self._sub_lbl.text:
            total_h = self._main_lbl.height + 4 + self._sub_lbl.height
            top_y = self.y + (self.height - total_h) // 2
            self._main_lbl.set_position(self.x + (self.width - self._main_lbl.width) // 2, top_y)
            self._sub_lbl.set_position(self.x + (self.width - self._sub_lbl.width) // 2, top_y + self._main_lbl.height + 4)
        else:
            self._main_lbl.set_position(
                self.x + (self.width - self._main_lbl.width) // 2,
                self.y + (self.height - self._main_lbl.height) // 2
            )

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        pygame.draw.rect(surface, TDS_PALETTE["asphalt_dark"], (x, y, w, h), border_radius=8)
        inner = pygame.Rect(x + 8, y + 8, max(4, w - 16), max(4, h - 16))
        pygame.draw.rect(surface, (20, 26, 36), inner, border_radius=6)
        pygame.draw.rect(surface, self.accent_color, (x, y, w, h), width=1, border_radius=8)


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
        text_color: Tuple[int, int, int] = TDS_PALETTE["off_white"],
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


class TDSScrollContainer(UIWidget):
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
                track_x = self.x + self.width - 8
                track_y = self.y + 8
                track_h = self.height - 16
                thumb_h = max(32, int(track_h * (self.height / self.total_content_size)))
                ratio = self.scroll_offset / max(1.0, self.max_scroll)
                thumb_y = track_y + int((track_h - thumb_h) * ratio)
                pygame.draw.rect(surface, TDS_PALETTE["asphalt_dark"], (track_x, track_y, 5, track_h), border_radius=3)
                pygame.draw.rect(surface, TDS_PALETTE["tds_blue"], (track_x, thumb_y, 5, thumb_h), border_radius=3)
            elif self.axis == "horizontal" and self.total_content_size > self.width:
                track_x = self.x + 12
                track_y = self.y + self.height - 8
                track_w = self.width - 24
                thumb_w = max(44, int(track_w * (self.width / self.total_content_size)))
                ratio = self.scroll_offset / max(1.0, self.max_scroll)
                thumb_x = track_x + int((track_w - thumb_w) * ratio)
                pygame.draw.rect(surface, TDS_PALETTE["asphalt_dark"], (track_x, track_y, track_w, 5), border_radius=3)
                pygame.draw.rect(surface, TDS_PALETTE["tds_blue"], (thumb_x, track_y, thumb_w, 5), border_radius=3)


# ==============================================================================
# SHARED MODERN ROBLOX TDS MODAL, CARDS, & CONTROLS
# ==============================================================================
class TDSModalPanel(UIWidget):
    """Kontainer Modal standar Modern Roblox TDS dengan Header Bar & Accent Strip."""

    def __init__(
        self,
        width: int,
        height: int,
        title: str,
        subtitle: str = "",
        badge_text: str = "",
        badge_bg: Tuple[int, int, int] = TDS_PALETTE["tds_blue"],
        badge_fg: Tuple[int, int, int] = TDS_PALETTE["off_white"],
        header_height: int = UI_PRESETS["modal"]["header_height"],
        shadow_offset: int = UI_PRESETS["modal"]["shadow_offset"],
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
            font_size=UI_PRESETS["font"]["title_lg"] if subtitle else UI_PRESETS["font"]["title_md"],
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self.add(self._title_lbl)

        self._subtitle_lbl: Optional[UILabel] = None
        if subtitle:
            self._subtitle_lbl = UILabel(
                text=subtitle,
                font_size=UI_PRESETS["font"]["caption"],
                text_color=TDS_PALETTE["tds_cyan"],
                is_bold=True,
                style_scope=self.style_scope
            )
            self.add(self._subtitle_lbl)

        self._badge_lbl: Optional[UILabel] = None
        if badge_text:
            self._badge_lbl = UILabel(
                text=badge_text,
                font_size=UI_PRESETS["font"]["caption"],
                text_color=badge_fg,
                is_bold=True,
                style_scope=self.style_scope
            )
            self.add(self._badge_lbl)

        self._btn_close: Optional[TacticalButton] = None
        if on_close is not None:
            self._btn_close = TacticalButton(
                text="X" if header_height <= 56 else "BACK",
                width=40 if header_height <= 56 else 96,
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
        title_y = self.y + 11 if self._subtitle_lbl else self.y + (self.header_height - self._title_lbl.height) // 2
        self._title_lbl.set_position(self.x + 24, title_y)
        if self._subtitle_lbl:
            self._subtitle_lbl.set_position(self.x + 24, self.y + 39)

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
        rad = UI_PRESETS["modal"]["border_radius"]
        draw_tds_box(
            surface,
            self.rect,
            bg_color=TDS_PALETTE["asphalt_panel"],
            border_color=TDS_PALETTE["border_rim"],
            shadow_offset=self.shadow_offset,
            border_radius=rad
        )

        pygame.draw.rect(
            surface,
            TDS_PALETTE["header_bg"],
            (x + 2, y + 2, w - 4, self.header_height - 2),
            border_top_left_radius=rad - 2,
            border_top_right_radius=rad - 2
        )
        pygame.draw.rect(surface, TDS_PALETTE["tds_blue"], (x + 10, y + 12, 4, self.header_height - 24), border_radius=2)
        pygame.draw.line(surface, TDS_PALETTE["border_rim"], (x + 2, y + self.header_height), (x + w - 2, y + self.header_height), 2)

        if self._badge_lbl and self._badge_lbl.text:
            pill_w = self._badge_lbl.width + 24
            pill_h = 26
            pill_rect = pygame.Rect(self._badge_lbl.x - 12, y + (self.header_height - pill_h) // 2, pill_w, pill_h)
            draw_tds_badge(surface, pill_rect, self.badge_bg, border_color=TDS_PALETTE["border_highlight"], border_radius=6)


class TDSStatCard(UIWidget):
    """Kartu Statistik modern bergaya Roblox TDS."""

    def __init__(
        self,
        title: str,
        value_str: str,
        accent_color: Tuple[int, int, int] = TDS_PALETTE["tds_blue"],
        unit_suffix: str = "",
        progress_ratio: Optional[float] = None,
        width: int = UI_PRESETS["stat_card"]["width"],
        height: int = UI_PRESETS["stat_card"]["height"],
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.accent_color = accent_color
        self.progress_ratio = progress_ratio

        self._lbl_title = UILabel(title.upper(), font_size=11, text_color=TDS_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
        self._lbl_val = UILabel(value_str, font_size=22, text_color=TDS_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self._lbl_unit = UILabel(unit_suffix.upper(), font_size=11, text_color=accent_color, is_bold=True, style_scope=style_scope) if unit_suffix else None

        self.add(self._lbl_title)
        self.add(self._lbl_val)
        if self._lbl_unit:
            self.add(self._lbl_unit)
        self.reposition_children()

    def set_value(self, value_str: str):
        self._lbl_val.set_text(value_str)
        self.reposition_children()

    def reposition_children(self):
        self._lbl_title.set_position(self.x + 15, self.y + 9)
        self._lbl_val.set_position(self.x + 15, self.y + 29)
        if self._lbl_unit:
            self._lbl_unit.set_position(self.x + self.width - self._lbl_unit.width - 14, self.y + 38)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        rad = UI_PRESETS["stat_card"]["border_radius"]
        pygame.draw.rect(surface, TDS_PALETTE["ink_black"], (x + 1, y + 3, w, h), border_radius=rad)
        pygame.draw.rect(surface, TDS_PALETTE["card_surface"], self.rect, border_radius=rad)
        pygame.draw.rect(surface, TDS_PALETTE["border_rim"], self.rect, width=1, border_radius=rad)

        if self.progress_ratio is None:
            pygame.draw.rect(surface, self.accent_color, (x + 2, y + 12, 5, h - 24), border_radius=3)
        else:
            bar_x, bar_y, bar_w = x + 14, y + h - 13, w - 28
            pygame.draw.rect(surface, TDS_PALETTE["asphalt_dark"], (bar_x, bar_y, bar_w, 6), border_radius=3)
            fill_w = int(bar_w * max(0.0, min(1.0, self.progress_ratio)))
            if fill_w > 0:
                pygame.draw.rect(surface, self.accent_color, (bar_x, bar_y, fill_w, 6), border_radius=3)


class TDSKeyValueCard(UIWidget):
    """Kartu Baris Key-Value modern bergaya Roblox TDS."""

    def __init__(self, key_text: str, val_text: str = "", width: int = UI_PRESETS["kv_card"]["width"], height: int = UI_PRESETS["kv_card"]["height"], style_scope: Optional[dict] = None):
        super().__init__(width=width, height=height)
        self._lbl_key = UILabel(
            key_text.upper(),
            font_size=14,
            text_color=TDS_PALETTE["off_white"] if not val_text else TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=style_scope
        )
        self._lbl_val = UILabel(val_text, font_size=14, text_color=TDS_PALETTE["off_white"], is_bold=True, style_scope=style_scope) if val_text else None
        self.add(self._lbl_key)
        if self._lbl_val:
            self.add(self._lbl_val)
        self.reposition_children()

    def set_texts(self, key_text: str, val_text: str = ""):
        self._lbl_key.set_text(key_text.upper())
        if self._lbl_val is not None:
            self._lbl_val.set_text(val_text)
        self.reposition_children()

    def reposition_children(self):
        self._lbl_key.set_position(self.x + 16, self.y + (self.height - self._lbl_key.height) // 2)
        if self._lbl_val:
            self._lbl_val.set_position(self.x + self.width - self._lbl_val.width - 16, self.y + (self.height - self._lbl_val.height) // 2)

    def do_render(self, surface: pygame.Surface):
        rad = UI_PRESETS["kv_card"]["border_radius"]
        pygame.draw.rect(surface, TDS_PALETTE["card_surface"], self.rect, border_radius=rad)
        pygame.draw.rect(surface, TDS_PALETTE["border_rim"], self.rect, width=1, border_radius=rad)


class UnitCardSlotWidget(TDSInteractiveWidget):
    """Kartu Unit / Tower modern bergaya Roblox TDS."""

    def __init__(
        self,
        unit_data: Optional[Dict] = None,
        slot_index: Optional[int] = None,
        width: int = 216,
        height: int = 260,
        on_click: Optional[Callable[[Dict], None]] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height, on_click=on_click)
        self.slot_index = slot_index
        self.unit_data = unit_data
        self.selected = False
        self._thumb_surf: Optional[pygame.Surface] = None

        self._slot_title = UILabel(
            f"SLOT 0{slot_index + 1}", font_size=12, text_color=TDS_PALETTE["text_muted"], is_bold=True, style_scope=style_scope
        ) if isinstance(slot_index, int) else None
        if self._slot_title:
            self.add(self._slot_title)

        if unit_data:
            img_path = resolve_portrait_path(unit_data)
            thumb_h = (height - 68) if self._slot_title else (height - 38)
            self._thumb_surf = get_cached_unit_image(img_path, width - 8, thumb_h)

            stats = unit_data.get("Stats") if isinstance(unit_data.get("Stats"), dict) else {}
            cost_val = stats.get("Point") or unit_data.get("Point") or unit_data.get("Price") or unit_data.get("Cost") or 0
            try:
                self.cost_val = int(cost_val)
            except (ValueError, TypeError):
                self.cost_val = 0

            self._tier_label = UILabel(str(unit_data.get("Tier", "I")), font_size=12, text_color=TDS_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
            self._cost_label = UILabel(f"{self.cost_val} PTS", font_size=11, text_color=TDS_PALETTE["tds_gold"], is_bold=True, style_scope=style_scope)
            self._name_label = UILabel(str(unit_data.get("Name") or unit_data.get("name") or "Unit").upper(), font_size=14, text_color=TDS_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
            self.add(self._tier_label)
            self.add(self._cost_label)
            self.add(self._name_label)
        else:
            self.cost_val = 0
            self._empty_label = UILabel("EMPTY", font_size=15, text_color=TDS_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
            self.add(self._empty_label)

        self.reposition_children()

    def _trigger_click(self, event: pygame.event.Event):
        if self.on_click and self.unit_data:
            self.on_click(self.unit_data)

    def set_selected(self, selected: bool):
        self.selected = selected
        if self._slot_title:
            self._slot_title.set_color(TDS_PALETTE["off_white"] if selected else TDS_PALETTE["text_muted"])

    def reposition_children(self):
        offset_y = 0
        if self._slot_title:
            self._slot_title.set_position(self.x + (self.width - self._slot_title.width) // 2, self.y + 6)
            offset_y = 28

        if self.unit_data:
            self._tier_label.set_position(self.x + 15, self.y + 8 + offset_y)
            self._cost_label.set_position(self.x + self.width - self._cost_label.width - 14, self.y + 9 + offset_y)
            self._name_label.set_position(self.x + (self.width - self._name_label.width) // 2, self.y + self.height - 28)
        else:
            self._empty_label.set_position(
                self.x + (self.width - self._empty_label.width) // 2,
                self.y + (self.height - self._empty_label.height) // 2 + (offset_y // 2)
            )

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        rad = UI_PRESETS["card"]["border_radius"]
        pygame.draw.rect(surface, TDS_PALETTE["ink_black"], (x + 2, y + 4, w, h), border_radius=rad)
        pygame.draw.rect(surface, TDS_PALETTE["card_surface"], (x, y, w, h), border_radius=rad)

        if self._slot_title:
            header_bg = TDS_PALETTE["tds_blue"] if self.selected else TDS_PALETTE["header_bg"]
            pygame.draw.rect(surface, header_bg, (x + 1, y + 1, w - 2, 27), border_top_left_radius=rad - 1, border_top_right_radius=rad - 1)
            pygame.draw.line(surface, TDS_PALETTE["border_rim"], (x + 1, y + 28), (x + w - 1, y + 28), 1)

        if self.unit_data:
            img_y = y + 30 if self._slot_title else y + 4
            img_h = (h - 68) if self._slot_title else (h - 40)
            pygame.draw.rect(surface, TDS_PALETTE["asphalt_dark"], (x + 4, img_y, w - 8, img_h), border_radius=6)
            if self._thumb_surf:
                surface.blit(self._thumb_surf, (x + 4, img_y))

            badge_y = img_y + 6
            draw_tds_badge(surface, pygame.Rect(x + 8, badge_y, 32, 21), TDS_PALETTE["tds_blue"], border_radius=5)

            if self.cost_val > 0:
                cost_w = self._cost_label.width + 14
                pygame.draw.rect(surface, TDS_PALETTE["ink_black"], (x + w - cost_w - 8, badge_y, cost_w, 21), border_radius=5)
                pygame.draw.rect(surface, TDS_PALETTE["border_rim"], (x + w - cost_w - 8, badge_y, cost_w, 21), width=1, border_radius=5)

            pygame.draw.rect(surface, TDS_PALETTE["header_bg"], (x + 1, y + h - 35, w - 2, 34), border_bottom_left_radius=rad - 1, border_bottom_right_radius=rad - 1)
            pygame.draw.line(surface, TDS_PALETTE["border_rim"], (x + 1, y + h - 35), (x + w - 1, y + h - 35), 1)
            bar_col = TDS_PALETTE["tds_cyan"] if (self.hovered or self.selected) else TDS_PALETTE["tds_blue"]
            pygame.draw.rect(surface, bar_col, (x + 16, y + h - 4, w - 32, 3), border_radius=2)

        border_color = TDS_PALETTE["tds_cyan"] if (self.hovered or self.selected) else TDS_PALETTE["border_rim"]
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=2, border_radius=rad)


class TacticalButton(TDSInteractiveWidget):
    """Tombol Modern Roblox TDS dengan Top Highlight Bevel & Varian Warna."""

    def __init__(
        self,
        text: str = "",
        width: int = UI_PRESETS["button"]["width"],
        height: int = UI_PRESETS["button"]["height"],
        is_green: bool = False,
        is_red: bool = False,
        is_blue: bool = False,
        on_click: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height, on_click=on_click)
        if is_green:
            self.normal_bg, self.hover_bg, self.press_bg = TDS_PALETTE["tds_green"], TDS_PALETTE["tds_green_hover"], TDS_PALETTE["tds_green_press"]
            self.normal_border, self.normal_text_color, self.hover_text_color = TDS_PALETTE["tds_green_hover"], TDS_PALETTE["off_white"], TDS_PALETTE["off_white"]
        elif is_red:
            self.normal_bg, self.hover_bg, self.press_bg = TDS_PALETTE["tds_red"], TDS_PALETTE["tds_red_hover"], TDS_PALETTE["tds_red_press"]
            self.normal_border, self.normal_text_color, self.hover_text_color = TDS_PALETTE["tds_red_hover"], TDS_PALETTE["off_white"], TDS_PALETTE["off_white"]
        elif is_blue:
            self.normal_bg, self.hover_bg, self.press_bg = TDS_PALETTE["tds_blue"], TDS_PALETTE["tds_blue_hover"], TDS_PALETTE["tds_blue_press"]
            self.normal_border, self.normal_text_color, self.hover_text_color = TDS_PALETTE["tds_cyan"], TDS_PALETTE["off_white"], TDS_PALETTE["off_white"]
        else:
            self.normal_bg, self.hover_bg, self.press_bg = TDS_PALETTE["card_surface"], TDS_PALETTE["tds_blue"], TDS_PALETTE["tds_blue_press"]
            self.normal_border, self.normal_text_color, self.hover_text_color = TDS_PALETTE["border_rim"], TDS_PALETTE["off_white"], TDS_PALETTE["off_white"]

        self._label = UILabel(
            text.upper(),
            font_size=UI_PRESETS["button"]["font_size"],
            text_color=self.normal_text_color,
            is_bold=True,
            style_scope=style_scope
        )
        self.add(self._label)
        self.reposition_children()

    def set_text(self, text: str):
        self._label.set_text(text.upper())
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
        radius = min(UI_PRESETS["button"]["border_radius"], h // 2)
        pygame.draw.rect(surface, TDS_PALETTE["ink_black"], (x + 1, y + 3, w, h), border_radius=radius)
        offset = 2 if self.pressed else 0
        bg = self.press_bg if self.pressed else (self.hover_bg if self.hovered else self.normal_bg)
        border = TDS_PALETTE["off_white"] if self.hovered else self.normal_border
        pygame.draw.rect(surface, bg, (x + offset, y + offset, w, h), border_radius=radius)

        if not self.pressed and w > 12:
            bevel = (min(255, bg[0] + 28), min(255, bg[1] + 28), min(255, bg[2] + 28))
            pygame.draw.line(surface, bevel, (x + radius, y + 2), (x + w - radius, y + 2), 1)

        pygame.draw.rect(surface, border, (x + offset, y + offset, w, h), width=1, border_radius=radius)


class TacticalSideCard(TDSInteractiveWidget):
    """Kartu Menu Samping (Campaign Channel) bergaya Roblox TDS."""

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
        self.tag_color = title_color or TDS_PALETTE["tds_blue"]

        self._title_label = UILabel(
            title.upper(),
            font_size=16,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope
        )
        self._sub_label = UILabel(
            subtitle,
            font_size=13,
            text_color=TDS_PALETTE["off_white"] if is_active else TDS_PALETTE["text_muted"],
            is_bold=is_active,
            style_scope=style_scope
        )
        self._icon_label = UILabel(
            icon_str,
            font_size=14,
            text_color=TDS_PALETTE["tds_cyan"] if is_active else TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope
        )
        self.add(self._title_label)
        self.add(self._sub_label)
        self.add(self._icon_label)
        self.reposition_children()

    def set_active(self, active: bool):
        self.is_active = active
        self._title_label.set_color(TDS_PALETTE["off_white"])
        self._sub_label.set_color(TDS_PALETTE["off_white"] if active else TDS_PALETTE["text_muted"])
        self._icon_label.set_color(TDS_PALETTE["tds_cyan"] if active else TDS_PALETTE["off_white"])

    def reposition_children(self):
        self._title_label.set_position(self.x + 22, self.y + 14)
        self._sub_label.set_position(self.x + 22, self.y + 44)
        badge_w = max(42, self._icon_label.width + 18)
        badge_x = self.x + self.width - badge_w - 12
        self._icon_label.set_position(badge_x + (badge_w - self._icon_label.width) // 2, self.y + (self.height - self._icon_label.height) // 2)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        rad = UI_PRESETS["card"]["border_radius"]
        pygame.draw.rect(surface, TDS_PALETTE["ink_black"], (x + 2, y + 4, w, h), border_radius=rad)
        bg = TDS_PALETTE["tds_blue"] if self.is_active else (TDS_PALETTE["card_hover"] if self.hovered else TDS_PALETTE["card_surface"])
        border = TDS_PALETTE["tds_cyan"] if (self.is_active or self.hovered) else TDS_PALETTE["border_rim"]
        pygame.draw.rect(surface, bg, (x, y, w, h), border_radius=rad)
        pygame.draw.rect(surface, border, (x, y, w, h), width=2, border_radius=rad)
        pygame.draw.rect(surface, TDS_PALETTE["off_white"] if self.is_active else self.tag_color, (x + 8, y + 14, 5, h - 28), border_radius=3)

        badge_w = max(42, self._icon_label.width + 18)
        pygame.draw.rect(surface, TDS_PALETTE["ink_black"] if self.is_active else TDS_PALETTE["asphalt_dark"], (x + w - badge_w - 12, y + (h - 32) // 2, badge_w, 32), border_radius=7)


class UIToggleButton(TDSInteractiveWidget):
    """Toggle Switch Modern Roblox TDS."""

    def __init__(
        self,
        is_on: bool = False,
        width: int = UI_PRESETS["toggle"]["width"],
        height: int = UI_PRESETS["toggle"]["height"],
        on_toggle: Optional[Callable[[bool], None]] = None,
        style_cfg: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.is_on = is_on
        self.on_toggle = on_toggle
        self._label = UILabel("ON" if is_on else "OFF", font_size=12, is_bold=True)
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
        self.bg_color = TDS_PALETTE["tds_green"] if self.is_on else TDS_PALETTE["asphalt_dark"]
        self.border_color = TDS_PALETTE["tds_green_hover"] if self.is_on else TDS_PALETTE["border_rim"]
        self._label.set_text("ON" if self.is_on else "OFF")
        self._label.set_color(TDS_PALETTE["off_white"] if self.is_on else TDS_PALETTE["text_muted"])
        self.reposition_children()

    def reposition_children(self):
        lx = (self.x + 16) if self.is_on else (self.x + self.width - self._label.width - 16)
        self._label.set_position(lx, self.y + (self.height - self._label.height) // 2)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        radius = h // 2
        pygame.draw.rect(surface, TDS_PALETTE["ink_black"], (x + 1, y + 2, w, h), border_radius=radius)
        pygame.draw.rect(surface, self.bg_color, (x, y, w, h), border_radius=radius)
        pygame.draw.rect(surface, TDS_PALETTE["off_white"] if self.hovered else self.border_color, (x, y, w, h), width=1, border_radius=radius)
        thumb_r = (h - 10) // 2
        thumb_cx = (x + w - thumb_r - 5) if self.is_on else (x + thumb_r + 5)
        pygame.draw.circle(surface, TDS_PALETTE["off_white"], (thumb_cx, y + h // 2), thumb_r)


class UISettingTabButton(TDSInteractiveWidget):
    """Tab Samping Settings Modern Roblox TDS."""

    def __init__(
        self,
        icon_str: str,
        is_active: bool = False,
        width: int = UI_PRESETS["tab_button"]["width"],
        height: int = UI_PRESETS["tab_button"]["height"],
        on_click: Optional[Callable] = None,
        style_cfg: Optional[dict] = None
    ):
        super().__init__(width=width, height=height, on_click=on_click)
        self.is_active = is_active
        self._label = UILabel(icon_str, font_size=13, is_bold=True)
        self.add(self._label)
        self._update_colors()

    def set_active(self, active: bool):
        if self.is_active != active:
            self.is_active = active
            self._update_colors()

    def _update_colors(self):
        self.bg_color = TDS_PALETTE["tds_blue"] if self.is_active else TDS_PALETTE["card_surface"]
        self.border_color = TDS_PALETTE["tds_cyan"] if self.is_active else TDS_PALETTE["border_rim"]
        self._label.set_color(TDS_PALETTE["off_white"] if self.is_active else TDS_PALETTE["text_muted"])
        self.reposition_children()

    def reposition_children(self):
        self._label.set_position(self.x + (self.width - self._label.width) // 2, self.y + (self.height - self._label.height) // 2)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        rad = UI_PRESETS["tab_button"]["border_radius"]
        bg = TDS_PALETTE["card_hover"] if (self.hovered and not self.is_active) else self.bg_color
        pygame.draw.rect(surface, bg, (x, y, w, h), border_top_left_radius=rad, border_bottom_left_radius=rad)
        pygame.draw.rect(surface, self.border_color, (x, y, w, h), width=2, border_top_left_radius=rad, border_bottom_left_radius=rad)
        if self.is_active:
            pygame.draw.rect(surface, TDS_PALETTE["tds_cyan"], (x + 5, y + 12, 4, h - 24), border_radius=2)


class UISlider(UIWidget):
    """Slider Modern Roblox TDS."""

    def __init__(
        self,
        value: float = 50.0,
        min_value: float = 0.0,
        max_value: float = 100.0,
        width: int = UI_PRESETS["slider"]["width"],
        height: int = UI_PRESETS["slider"]["height"],
        on_change: Optional[Callable] = None
    ):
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
        track_rect = pygame.Rect(x, cy - 6, w, 12)
        pygame.draw.rect(surface, TDS_PALETTE["asphalt_dark"], track_rect, border_radius=6)
        pygame.draw.rect(surface, TDS_PALETTE["border_rim"], track_rect, width=1, border_radius=6)

        ratio = (self.value - self.min_value) / max(0.001, (self.max_value - self.min_value))
        fill_w = int(w * ratio)
        if fill_w > 2:
            pygame.draw.rect(surface, TDS_PALETTE["tds_blue"], (x + 1, cy - 5, fill_w - 1, 10), border_radius=5)

        knob_rect = pygame.Rect(x + fill_w - 8, cy - 11, 16, 22)
        pygame.draw.rect(surface, TDS_PALETTE["ink_black"], (knob_rect.x + 1, knob_rect.y + 2, 16, 22), border_radius=5)
        pygame.draw.rect(surface, TDS_PALETTE["off_white"], knob_rect, border_radius=5)
        pygame.draw.rect(surface, TDS_PALETTE["tds_blue"], knob_rect, width=2, border_radius=5)


class SubCampaignCardWidget(TDSInteractiveWidget):
    """Kartu Sub-Campaign / Map bergaya Roblox Tower Defense Simulator."""

    DIFFICULTY_COLORS = {
        "Tutorial": TDS_PALETTE["tds_cyan"],
        "Easy": TDS_PALETTE["tds_green"],
        "Beginner": TDS_PALETTE["tds_green"],
        "Medium": TDS_PALETTE["tds_gold"],
        "Hard": TDS_PALETTE["tds_red"],
        "Insane": (168, 85, 247),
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
        self.diff_bg = self.DIFFICULTY_COLORS.get(difficulty, TDS_PALETTE["tds_blue"])
        diff_fg = TDS_PALETTE["ink_black"] if difficulty in ("Easy", "Beginner", "Medium", "Tutorial") else TDS_PALETTE["off_white"]
        self._diff_badge = UILabel(difficulty.upper(), font_size=11, text_color=diff_fg, is_bold=True, style_scope=style_scope)
        self._title_label = UILabel(title.upper(), font_size=15, text_color=TDS_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self.add(self._diff_badge)
        self.add(self._title_label)
        self.reposition_children()

    def reposition_children(self):
        self._diff_badge.set_position(self.x + self.width - self._diff_badge.width - 18, self.y + 11)
        self._title_label.set_position(self.x + 14, self.y + self.height - 29)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        rad = UI_PRESETS["card"]["border_radius"]
        pygame.draw.rect(surface, TDS_PALETTE["ink_black"], (x + 2, y + 4, w, h), border_radius=rad)
        pygame.draw.rect(surface, TDS_PALETTE["card_surface"], (x, y, w, h), border_radius=rad)

        if self._thumbnail_surface:
            surface.blit(self._thumbnail_surface, (x + 2, y + 2))
            if self.hovered:
                overlay = pygame.Surface((w - 4, h - 38), pygame.SRCALPHA)
                overlay.fill((43, 140, 255, 32))
                surface.blit(overlay, (x + 2, y + 2))
        else:
            bg_color = TDS_PALETTE["card_hover"] if self.hovered else TDS_PALETTE["asphalt_dark"]
            pygame.draw.rect(surface, bg_color, (x + 2, y + 2, w - 4, h - 38), border_top_left_radius=rad - 2, border_top_right_radius=rad - 2)

        pill_w = self._diff_badge.width + 20
        draw_tds_badge(surface, pygame.Rect(x + w - pill_w - 8, y + 8, pill_w, 22), self.diff_bg, border_color=TDS_PALETTE["ink_black"], border_radius=6)

        title_bg_h = 36
        pygame.draw.rect(surface, TDS_PALETTE["header_bg"], (x + 1, y + h - title_bg_h, w - 2, title_bg_h - 1), border_bottom_left_radius=rad - 1, border_bottom_right_radius=rad - 1)
        pygame.draw.line(surface, TDS_PALETTE["border_rim"], (x + 1, y + h - title_bg_h), (x + w - 1, y + h - title_bg_h), 1)
        accent_bar = TDS_PALETTE["tds_cyan"] if self.hovered else TDS_PALETTE["tds_blue"]
        pygame.draw.rect(surface, accent_bar, (x + w - 46, y + h - title_bg_h + 14, 34, 8), border_radius=4)

        border_color = TDS_PALETTE["tds_cyan"] if (self.hovered or self.pressed) else TDS_PALETTE["border_rim"]
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=2, border_radius=rad)


# ==============================================================================
# UI FACTORY & STARTUP CACHE WARMUP
# ==============================================================================
class UIFactory:
    """Factory UI Utama & Orchestrator Pre-Cache Startup (Modern Roblox TDS Style)."""

    def __init__(self, sfx_mgr=None, style_scope: Optional[dict] = None):
        self.sfx_mgr = sfx_mgr
        self.style_scope = style_scope or {}
        self.presets = UI_PRESETS
        self.palette = TDS_PALETTE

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
        portrait_sizes: Iterable[Tuple[int, int]] = ((176, 152), (186, 156), (212, 268)),
        thumbnail_paths: Iterable[str] = (),
        thumbnail_sizes: Iterable[Tuple[int, int]] = ((356, 114),),
        gradient_specs: Iterable[Tuple[int, int, Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]] = (),
    ):
        """Memuat & menskalakan seluruh aset UI ke RAM saat Startup Pygame-CE."""
        default_font = self.style_scope.get("font_name", UI_PRESETS["font"]["primary"])
        for f_name in {default_font, UI_PRESETS["font"]["primary"], UI_PRESETS["font"]["display"]}:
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
            UIAssetCache.get_vertical_gradient(w, h, c_top, c_mid, c_bot, dot, border_radius=10)

    def create_label(self, text: str, font_size: int = 15, color: Optional[Tuple[int, int, int]] = None, is_bold: bool = False) -> UILabel:
        return UILabel(text=text, font_size=font_size, text_color=color, is_bold=is_bold, style_scope=self.style_scope)

    def create_button(
        self,
        text: str,
        width: int = UI_PRESETS["button"]["width"],
        height: int = UI_PRESETS["button"]["height"],
        is_green: bool = False,
        is_red: bool = False,
        is_blue: bool = False,
        on_click: Optional[Callable] = None
    ) -> TacticalButton:
        return TacticalButton(
            text=text,
            width=width,
            height=height,
            is_green=is_green,
            is_red=is_red,
            is_blue=is_blue,
            on_click=self._wrap_click(on_click),
            style_scope=self.style_scope
        )

    def create_modal(
        self,
        width: int,
        height: int,
        title: str,
        subtitle: str = "",
        badge_text: str = "",
        badge_bg: Tuple[int, int, int] = TDS_PALETTE["tds_blue"],
        badge_fg: Tuple[int, int, int] = TDS_PALETTE["off_white"],
        header_height: int = UI_PRESETS["modal"]["header_height"],
        on_close: Optional[Callable] = None
    ) -> TDSModalPanel:
        return TDSModalPanel(
            width=width,
            height=height,
            title=title,
            subtitle=subtitle,
            badge_text=badge_text,
            badge_bg=badge_bg,
            badge_fg=badge_fg,
            header_height=header_height,
            on_close=self._wrap_click(on_close) if on_close else None,
            style_scope=self.style_scope
        )

    def create_stat_card(
        self,
        title: str,
        value_str: str,
        accent_color: Tuple[int, int, int] = TDS_PALETTE["tds_blue"],
        unit_suffix: str = "",
        progress_ratio: Optional[float] = None,
        width: int = UI_PRESETS["stat_card"]["width"],
        height: int = UI_PRESETS["stat_card"]["height"],
    ) -> TDSStatCard:
        return TDSStatCard(
            title=title,
            value_str=value_str,
            accent_color=accent_color,
            unit_suffix=unit_suffix,
            progress_ratio=progress_ratio,
            width=width,
            height=height,
            style_scope=self.style_scope
        )

    def create_kv_card(
        self,
        key_text: str,
        val_text: str = "",
        width: int = UI_PRESETS["kv_card"]["width"],
        height: int = UI_PRESETS["kv_card"]["height"],
    ) -> TDSKeyValueCard:
        return TDSKeyValueCard(
            key_text=key_text,
            val_text=val_text,
            width=width,
            height=height,
            style_scope=self.style_scope
        )

    def create_scroll_container(
        self,
        width: int,
        height: int,
        axis: str = "vertical",
        scroll_speed: float = 36.0,
        show_scrollbar: bool = True
    ) -> TDSScrollContainer:
        return TDSScrollContainer(
            width=width,
            height=height,
            axis=axis,
            scroll_speed=scroll_speed,
            show_scrollbar=show_scrollbar
        )

    def create_blank_portrait(
        self,
        width: int = 180,
        height: int = 200,
        placeholder_text: str = "BLANK",
        sub_text: str = "",
        accent_color: Optional[Tuple[int, int, int]] = None
    ) -> BlankPortraitBoxWidget:
        return BlankPortraitBoxWidget(
            width=width,
            height=height,
            placeholder_text=placeholder_text,
            sub_text=sub_text,
            accent_color=accent_color,
            style_scope=self.style_scope
        )

    def create_side_menu_card(self, title: str, subtitle: str, icon_str: str = "[G]", title_color: Optional[Tuple[int, int, int]] = None, width: int = 310, height: int = 82, is_active: bool = False, on_click: Optional[Callable] = None) -> TacticalSideCard:
        return TacticalSideCard(title=title, subtitle=subtitle, icon_str=icon_str, title_color=title_color, width=width, height=height, is_active=is_active, on_click=self._wrap_click(on_click), style_scope=self.style_scope)

    def create_toggle(self, is_on: bool = False, width: int = UI_PRESETS["toggle"]["width"], height: int = UI_PRESETS["toggle"]["height"], on_toggle: Optional[Callable[[bool], None]] = None, style_cfg: Optional[dict] = None) -> UIToggleButton:
        return UIToggleButton(is_on=is_on, width=width, height=height, on_toggle=self._wrap_click(on_toggle), style_cfg=style_cfg)

    def create_tab_button(self, icon_str: str, is_active: bool = False, width: int = UI_PRESETS["tab_button"]["width"], height: int = UI_PRESETS["tab_button"]["height"], on_click: Optional[Callable] = None, style_cfg: Optional[dict] = None) -> UISettingTabButton:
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