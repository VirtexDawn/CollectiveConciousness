import pygame
from typing import Callable, Optional, Tuple, List, Dict

# ==============================================================================
# ZENLESS ZONE ZERO (ZZZ) URBAN STREET-TECH PALETTE & VISUAL HELPERS
# ==============================================================================
ZZZ_PALETTE = {
    "asphalt_dark": (14, 15, 19),
    "asphalt_panel": (22, 24, 30),
    "card_surface": (30, 33, 41),
    "card_hover": (40, 44, 54),
    "card_press": (18, 20, 25),
    "border_dark": (10, 11, 14),
    "border_rim": (62, 67, 79),
    "volt_lime": (216, 250, 0),       # Signature ZZZ Neon Lime
    "street_orange": (255, 90, 31),   # Signature ZZZ Hazard Orange
    "electric_cyan": (0, 229, 255),   # Secondary Street Cyan
    "hot_coral": (255, 51, 102),      # Alert / Close Accent
    "off_white": (244, 244, 238),     # High-Contrast Poster White
    "text_muted": (152, 158, 172),
    "ink_black": (12, 13, 16),
}

_STRIPE_CACHE: Dict[Tuple[int, int, Tuple[int, int, int], Tuple[int, int, int], int, int], pygame.Surface] = {}


def draw_diagonal_stripes(
    surface: pygame.Surface,
    rect: pygame.Rect,
    bg_color: Tuple[int, int, int],
    stripe_color: Tuple[int, int, int],
    stripe_w: int = 8,
    gap: int = 10,
    border_radius: int = 0
):
    """Merender motif garis miring khas ZZZ (/// hazard stripes) dengan caching."""
    if rect.width <= 0 or rect.height <= 0:
        return

    key = (rect.width, rect.height, bg_color, stripe_color, stripe_w, gap)
    stripe_surf = _STRIPE_CACHE.get(key)
    if stripe_surf is None:
        stripe_surf = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        stripe_surf.fill((*bg_color, 255))
        step = stripe_w + gap
        h = rect.height
        for sx in range(-h - step, rect.width + step, step):
            pts = [
                (sx, h),
                (sx + stripe_w, h),
                (sx + stripe_w + h, 0),
                (sx + h, 0),
            ]
            pygame.draw.polygon(stripe_surf, (*stripe_color, 255), pts)

        if border_radius > 0:
            mask = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, rect.width, rect.height), border_radius=border_radius)
            stripe_surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)

        _STRIPE_CACHE[key] = stripe_surf

    surface.blit(stripe_surf, rect.topleft)


def draw_zzz_box(
    surface: pygame.Surface,
    rect: pygame.Rect,
    bg_color: Tuple[int, int, int] = ZZZ_PALETTE["asphalt_panel"],
    border_color: Tuple[int, int, int] = ZZZ_PALETTE["border_rim"],
    shadow_offset: int = 4,
    border_radius: int = 10,
    border_width: int = 2
):
    """Merender kontainer chunky bergaya ZZZ dengan solid black drop-shadow."""
    if shadow_offset > 0:
        shadow_rect = pygame.Rect(rect.x + shadow_offset, rect.y + shadow_offset, rect.width, rect.height)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], shadow_rect, border_radius=border_radius)

    pygame.draw.rect(surface, bg_color, rect, border_radius=border_radius)
    if border_width > 0:
        pygame.draw.rect(surface, border_color, rect, width=border_width, border_radius=border_radius)


def draw_skew_tag(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fill_color: Tuple[int, int, int],
    border_color: Optional[Tuple[int, int, int]] = None,
    skew: int = 6
):
    """Merender badge/stiker jajar genjang miring khas ZZZ."""
    x, y, w, h = rect.x, rect.y, rect.width, rect.height
    s = min(skew, w // 3)
    pts = [
        (x + s, y),
        (x + w, y),
        (x + w - s, y + h),
        (x, y + h),
    ]
    pygame.draw.polygon(surface, fill_color, pts)
    if border_color:
        pygame.draw.polygon(surface, border_color, pts, width=1)


class UIWidget:
    """Kelas dasar OOP untuk seluruh komponen UI Pygame-CE dengan koordinat hierarki relatif."""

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
        dx = val - self._rect.x
        self._rect.x = val
        if dx != 0:
            for child in self.children:
                child.x += dx
        self.reposition_children()

    @property
    def y(self) -> int:
        return self._rect.y

    @y.setter
    def y(self, val: int):
        dy = val - self._rect.y
        self._rect.y = val
        if dy != 0:
            for child in self.children:
                child.y += dy
        self.reposition_children()

    def set_position(self, x: int, y: int):
        dx = x - self._rect.x
        dy = y - self._rect.y
        self._rect.x = x
        self._rect.y = y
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


class UILabel(UIWidget):
    """Widget Teks Pygame-CE dengan Font Caching terintegrasi."""

    def __init__(
        self,
        text: str = "",
        font_size: int = 12,
        text_color: Optional[Tuple[int, int, int]] = None,
        is_bold: bool = False,
        style_scope: Optional[dict] = None
    ):
        super().__init__()
        self.text = text
        self.font_size = font_size
        self.is_bold = is_bold
        self.style_scope = style_scope or {}

        default_color = ZZZ_PALETTE["off_white"]
        self.text_color = text_color or default_color

        self.font_name = self.style_scope.get("font_name", "Arial Black" if is_bold and font_size >= 15 else "Segoe UI")
        self._font = None
        self._rendered_surfaces: List[pygame.Surface] = []
        self._update_surface()

    def _get_font(self):
        if self._font is None:
            try:
                self._font = pygame.font.SysFont(self.font_name, self.font_size, bold=self.is_bold)
            except Exception:
                self._font = pygame.font.Font(None, self.font_size + 4)
        return self._font

    def _update_surface(self):
        font = self._get_font()
        lines = self.text.split("\n")
        self._rendered_surfaces = [font.render(line, True, self.text_color) for line in lines]
        if self._rendered_surfaces:
            w = max(surf.get_width() for surf in self._rendered_surfaces)
            h = sum(surf.get_height() for surf in self._rendered_surfaces) + (len(lines) - 1) * 3
        else:
            w, h = 0, 0
        self.width = w
        self.height = h

    def set_text(self, text: str):
        if self.text != text:
            self.text = text
            self._update_surface()

    def set_color(self, color: Tuple[int, int, int]):
        if self.text_color != color:
            self.text_color = color
            self._update_surface()

    def do_render(self, surface: pygame.Surface):
        if not self._rendered_surfaces:
            return
        curr_y = self.y
        for surf in self._rendered_surfaces:
            surface.blit(surf, (self.x, curr_y))
            curr_y += surf.get_height() + 3


class UIBoxLayout(UIWidget):
    """Layout otomatis VBox (Vertical) & HBox (Horizontal)."""

    def __init__(self, space_between: int = 8, vertical: bool = True, x: int = 0, y: int = 0):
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

        curr_x = self.x
        curr_y = self.y
        max_w = 0
        max_h = 0

        if self.vertical:
            total_h = 0
            for child in self.children:
                child.set_position(curr_x, curr_y + total_h)
                total_h += child.height + self.space_between
                max_w = max(max_w, child.width)
            if self.children:
                total_h -= self.space_between
            self._rect.width = max_w
            self._rect.height = total_h
        else:
            total_w = 0
            for child in self.children:
                child.set_position(curr_x + total_w, curr_y)
                total_w += child.width + self.space_between
                max_h = max(max_h, child.height)
            if self.children:
                total_w -= self.space_between
            self._rect.width = total_w
            self._rect.height = max_h


class UIAnchorLayout(UIWidget):
    """Layout Anchor Presisi untuk Posisi Center, Top, & Bottom."""

    def __init__(self, width: int, height: int, x: int = 0, y: int = 0):
        super().__init__(width=width, height=height, x=x, y=y)
        self.anchored_children = []

    def add(self, child: UIWidget, anchor_x: str = "center", anchor_y: str = "center", align_x: int = 0, align_y: int = 0):
        super().add(child)
        self.anchored_children.append((child, anchor_x, anchor_y, align_x, align_y))
        self._position_anchored_child(child, anchor_x, anchor_y, align_x, align_y)

    def _position_anchored_child(self, child: UIWidget, anchor_x: str, anchor_y: str, align_x: int, align_y: int):
        if anchor_x == "left":
            cx = self.x + align_x
        elif anchor_x == "right":
            cx = self.x + self.width - child.width + align_x
        else:
            cx = self.x + (self.width - child.width) // 2 + align_x

        if anchor_y == "top":
            cy = self.y + align_y
        elif anchor_y == "bottom":
            cy = self.y + self.height - child.height + align_y
        else:
            cy = self.y + (self.height - child.height) // 2 + align_y

        child.set_position(cx, cy)

    def reposition_children(self):
        for child, anchor_x, anchor_y, align_x, align_y in self.anchored_children:
            self._position_anchored_child(child, anchor_x, anchor_y, align_x, align_y)


class TacticalButton(UIWidget):
    """Button Chunky bergaya Zenless Zone Zero dengan Shadow Offset & Volt Lime Hover."""

    def __init__(
        self,
        text: str = "",
        width: int = 140,
        height: int = 35,
        is_green: bool = False,
        is_red: bool = False,
        on_click: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.text = text
        self.is_green = is_green
        self.is_red = is_red
        self.on_click = on_click
        self.style_scope = style_scope or {}
        self.hovered = False
        self.pressed = False

        if is_green:
            self.normal_bg = ZZZ_PALETTE["volt_lime"]
            self.hover_bg = (236, 255, 70)
            self.press_bg = (180, 210, 0)
            self.normal_border = ZZZ_PALETTE["ink_black"]
            self.normal_text_color = ZZZ_PALETTE["ink_black"]
            self.hover_text_color = ZZZ_PALETTE["ink_black"]
        elif is_red:
            self.normal_bg = ZZZ_PALETTE["hot_coral"]
            self.hover_bg = (255, 85, 128)
            self.press_bg = (205, 35, 78)
            self.normal_border = ZZZ_PALETTE["ink_black"]
            self.normal_text_color = ZZZ_PALETTE["off_white"]
            self.hover_text_color = ZZZ_PALETTE["off_white"]
        else:
            self.normal_bg = ZZZ_PALETTE["card_surface"]
            self.hover_bg = ZZZ_PALETTE["volt_lime"]
            self.press_bg = ZZZ_PALETTE["street_orange"]
            self.normal_border = ZZZ_PALETTE["border_rim"]
            self.normal_text_color = ZZZ_PALETTE["off_white"]
            self.hover_text_color = ZZZ_PALETTE["ink_black"]

        self._label = UILabel(
            text=text.upper(),
            font_size=11,
            text_color=self.normal_text_color,
            is_bold=True,
            style_scope=self.style_scope
        )
        self.add(self._label)
        self.reposition_children()

    def reposition_children(self):
        offset = 2 if self.pressed else 0
        lx = self.x + (self.width - self._label.width) // 2 + offset
        ly = self.y + (self.height - self._label.height) // 2 + offset
        self._label.set_position(lx, ly)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            was_hovered = self.hovered
            self.hovered = self.rect.collidepoint(event.pos)
            if was_hovered != self.hovered:
                self._label.set_color(self.hover_text_color if self.hovered else self.normal_text_color)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                self.reposition_children()
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                self.reposition_children()
                if self.rect.collidepoint(event.pos):
                    if self.on_click:
                        self.on_click(event)
                    return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height
        radius = min(10, h // 2)

        # Solid Black Offset Shadow
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 3, w, h), border_radius=radius)

        offset = 2 if self.pressed else 0
        btn_rect = pygame.Rect(x + offset, y + offset, w, h)

        if self.pressed:
            bg = self.press_bg
            border = ZZZ_PALETTE["ink_black"]
        elif self.hovered:
            bg = self.hover_bg
            border = ZZZ_PALETTE["ink_black"]
        else:
            bg = self.normal_bg
            border = self.normal_border

        pygame.draw.rect(surface, bg, btn_rect, border_radius=radius)
        pygame.draw.rect(surface, border, btn_rect, width=2, border_radius=radius)


class TacticalSideCard(UIWidget):
    """Kartu Channel / Commission Category bergaya ZZZ HDD Selection."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        icon_str: str = "[G]",
        title_color: Optional[Tuple[int, int, int]] = None,
        width: int = 220,
        height: int = 64,
        is_active: bool = False,
        on_click: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.title = title
        self.subtitle = subtitle
        self.is_active = is_active
        self.on_click = on_click
        self.style_scope = style_scope or {}
        self.hovered = False
        self.pressed = False

        self.tag_color = title_color or ZZZ_PALETTE["street_orange"]

        self._title_label = UILabel(
            text=title.upper(),
            font_size=13,
            text_color=ZZZ_PALETTE["ink_black"] if is_active else ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._sub_label = UILabel(
            text=subtitle,
            font_size=10,
            text_color=(45, 48, 54) if is_active else ZZZ_PALETTE["text_muted"],
            is_bold=is_active,
            style_scope=self.style_scope
        )
        self._icon_label = UILabel(
            text=icon_str,
            font_size=11,
            text_color=ZZZ_PALETTE["volt_lime"] if is_active else ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )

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
        self._title_label.set_position(self.x + 18, self.y + 11)
        self._sub_label.set_position(self.x + 18, self.y + 33)
        badge_w = max(34, self._icon_label.width + 14)
        badge_x = self.x + self.width - badge_w - 8
        self._icon_label.set_position(
            badge_x + (badge_w - self._icon_label.width) // 2,
            self.y + (self.height - self._icon_label.height) // 2
        )

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                if self.rect.collidepoint(event.pos):
                    if self.on_click:
                        self.on_click(event)
                    return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        # Solid Black Offset Shadow
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 3, y + 3, w, h), border_radius=12)

        if self.is_active:
            bg_color = ZZZ_PALETTE["volt_lime"]
            border_color = ZZZ_PALETTE["ink_black"]
        elif self.hovered:
            bg_color = ZZZ_PALETTE["card_hover"]
            border_color = ZZZ_PALETTE["volt_lime"]
        else:
            bg_color = ZZZ_PALETTE["card_surface"]
            border_color = ZZZ_PALETTE["border_rim"]

        pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=12)
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=2, border_radius=12)

        # Left Category Stripe Pill
        stripe_col = ZZZ_PALETTE["ink_black"] if self.is_active else self.tag_color
        pygame.draw.rect(surface, stripe_col, (x + 7, y + 10, 5, h - 20), border_radius=3)

        # Right Icon Badge Pill
        badge_w = max(34, self._icon_label.width + 14)
        badge_rect = pygame.Rect(x + w - badge_w - 8, y + (h - 26) // 2, badge_w, 26)
        badge_bg = ZZZ_PALETTE["ink_black"] if self.is_active else ZZZ_PALETTE["asphalt_dark"]
        pygame.draw.rect(surface, badge_bg, badge_rect, border_radius=7)

        # Active Indicator Triangle Tab on Right Edge
        if self.is_active:
            arrow_pts = [
                (x + w + 2, y + h // 2 - 9),
                (x + w + 12, y + h // 2),
                (x + w + 2, y + h // 2 + 9)
            ]
            pygame.draw.polygon(surface, ZZZ_PALETTE["street_orange"], arrow_pts)
            pygame.draw.polygon(surface, ZZZ_PALETTE["ink_black"], arrow_pts, width=2)


class TacticalRoomCardWidget(UIWidget):
    """Panel Room Card bergaya ZZZ Urban Street-Tech."""

    def __init__(
        self,
        room_title: str,
        host_name: str,
        difficulty: str = "Normal",
        width: int = 480,
        height: int = 74,
        on_join_click: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}

        self._title_label = UILabel(text=room_title.upper(), font_size=12, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=self.style_scope)
        self._host_label = UILabel(text=host_name, font_size=10, text_color=ZZZ_PALETTE["text_muted"], style_scope=self.style_scope)
        self._diff_label = UILabel(text=difficulty.upper(), font_size=11, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=self.style_scope)
        self._avatar_label = UILabel(text="PROXY", font_size=10, text_color=ZZZ_PALETTE["volt_lime"], is_bold=True, style_scope=self.style_scope)
        self._btn_join = TacticalButton(text="ENTER", width=66, height=24, is_green=True, on_click=on_join_click, style_scope=self.style_scope)

        self.add(self._title_label)
        self.add(self._host_label)
        self.add(self._diff_label)
        self.add(self._avatar_label)
        self.add(self._btn_join)
        self.reposition_children()

    def reposition_children(self):
        self._title_label.set_position(self.x + 14, self.y + 8)
        self._host_label.set_position(self.x + 14, self.y + 27)
        self._btn_join.set_position(self.x + 14, self.y + 44)
        self._avatar_label.set_position(self.x + 90, self.y + 49)
        self._diff_label.set_position(self.x + self.width - self._diff_label.width - 18, self.y + 26)

    def handle_event(self, event: pygame.event.Event) -> bool:
        return self._btn_join.handle_event(event)

    def do_render(self, surface: pygame.Surface):
        draw_zzz_box(surface, self.rect, bg_color=ZZZ_PALETTE["card_surface"], border_color=ZZZ_PALETTE["border_rim"], shadow_offset=3, border_radius=10)
        tag_w = self._diff_label.width + 20
        tag_rect = pygame.Rect(self.x + self.width - tag_w - 8, self.y + 22, tag_w, 22)
        draw_skew_tag(surface, tag_rect, ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"])


class UIToggleButton(UIWidget):
    """Toggle Switch Pill bergaya ZZZ (ON / OFF)."""

    def __init__(
        self,
        is_on: bool = False,
        width: int = 84,
        height: int = 28,
        on_toggle: Optional[Callable[[bool], None]] = None,
        style_cfg: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.is_on = is_on
        self.on_toggle = on_toggle
        self.cfg = style_cfg or {}
        self.hovered = False

        self._label = UILabel(text="ON" if is_on else "OFF", font_size=11, is_bold=True)
        self.add(self._label)
        self._update_appearance()

    def set_state(self, is_on: bool):
        if self.is_on != is_on:
            self.is_on = is_on
            self._update_appearance()

    def _update_appearance(self):
        if self.is_on:
            self.bg_color = ZZZ_PALETTE["volt_lime"]
            self.border_color = ZZZ_PALETTE["ink_black"]
            text_color = ZZZ_PALETTE["ink_black"]
            self._label.set_text("ON")
        else:
            self.bg_color = ZZZ_PALETTE["asphalt_dark"]
            self.border_color = ZZZ_PALETTE["border_rim"]
            text_color = ZZZ_PALETTE["text_muted"]
            self._label.set_text("OFF")

        self._label.set_color(text_color)
        self.reposition_children()

    def reposition_children(self):
        if self.is_on:
            lx = self.x + 14
        else:
            lx = self.x + self.width - self._label.width - 14
        ly = self.y + (self.height - self._label.height) // 2
        self._label.set_position(lx, ly)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.is_on = not self.is_on
                self._update_appearance()
                if self.on_toggle:
                    self.on_toggle(self.is_on)
                return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height
        radius = h // 2

        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 2, w, h), border_radius=radius)
        pygame.draw.rect(surface, self.bg_color, (x, y, w, h), border_radius=radius)
        border = ZZZ_PALETTE["off_white"] if self.hovered else self.border_color
        pygame.draw.rect(surface, border, (x, y, w, h), width=2, border_radius=radius)

        # Sliding Thumb Circle
        thumb_r = (h - 8) // 2
        thumb_cx = (x + w - thumb_r - 5) if self.is_on else (x + thumb_r + 5)
        thumb_cy = y + h // 2
        thumb_col = ZZZ_PALETTE["ink_black"] if self.is_on else ZZZ_PALETTE["off_white"]
        pygame.draw.circle(surface, thumb_col, (thumb_cx, thumb_cy), thumb_r)


class UISettingTabButton(UIWidget):
    """Tombol Tab Samping Kiri bergaya ZZZ Cartridge Tab."""

    def __init__(
        self,
        icon_str: str,
        is_active: bool = False,
        width: int = 54,
        height: int = 50,
        on_click: Optional[Callable] = None,
        style_cfg: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.icon_str = icon_str
        self.is_active = is_active
        self.on_click = on_click
        self.cfg = style_cfg or {}
        self.hovered = False

        self._label = UILabel(text=icon_str, font_size=12, is_bold=True)
        self.add(self._label)
        self._update_colors()

    def set_active(self, active: bool):
        if self.is_active != active:
            self.is_active = active
            self._update_colors()

    def _update_colors(self):
        if self.is_active:
            self.bg_color = ZZZ_PALETTE["volt_lime"]
            self.border_color = ZZZ_PALETTE["ink_black"]
            icon_color = ZZZ_PALETTE["ink_black"]
        else:
            self.bg_color = ZZZ_PALETTE["card_surface"]
            self.border_color = ZZZ_PALETTE["border_rim"]
            icon_color = ZZZ_PALETTE["text_muted"]

        self._label.set_color(icon_color)
        self.reposition_children()

    def reposition_children(self):
        lx = self.x + (self.width - self._label.width) // 2
        ly = self.y + (self.height - self._label.height) // 2
        self._label.set_position(lx, ly)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                if self.on_click:
                    self.on_click(event)
                return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        bg = ZZZ_PALETTE["card_hover"] if (self.hovered and not self.is_active) else self.bg_color
        pygame.draw.rect(surface, bg, (x, y, w, h), border_top_left_radius=12, border_bottom_left_radius=12)
        pygame.draw.rect(surface, self.border_color, (x, y, w, h), width=2, border_top_left_radius=12, border_bottom_left_radius=12)

        if self.is_active:
            pygame.draw.rect(surface, ZZZ_PALETTE["street_orange"], (x + 4, y + 10, 4, h - 20), border_radius=2)


class UISlider(UIWidget):
    """Widget Slider Chunky bergaya ZZZ dengan Fill Volt Lime & Grip Block."""

    def __init__(self, value: float = 50.0, min_value: float = 0.0, max_value: float = 100.0, width: int = 240, height: int = 28, on_change: Optional[Callable] = None):
        super().__init__(width=width, height=height)
        self.min_value = min_value
        self.max_value = max_value
        self.value = value
        self.on_change = on_change
        self.dragging = False

        self.track_color = ZZZ_PALETTE["asphalt_dark"]
        self.fill_color = ZZZ_PALETTE["volt_lime"]
        self.handle_color = ZZZ_PALETTE["off_white"]

    def event(self, event_name: str):
        def decorator(func):
            if event_name == "on_change":
                self.on_change = func
            return func
        return decorator

    def _val_from_pos(self, mouse_x: int):
        rel_x = max(0, min(self.width, mouse_x - self.x))
        ratio = rel_x / max(1, self.width)
        return self.min_value + ratio * (self.max_value - self.min_value)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.dragging = True
                self._update_val(self._val_from_pos(event.pos[0]))
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.dragging:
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
        x, y = self.x, self.y
        w, h = self.width, self.height
        cy = y + h // 2

        track_rect = pygame.Rect(x, cy - 6, w, 12)
        pygame.draw.rect(surface, self.track_color, track_rect, border_radius=6)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], track_rect, width=1, border_radius=6)

        ratio = (self.value - self.min_value) / max(0.001, (self.max_value - self.min_value))
        fill_w = int(w * ratio)
        if fill_w > 2:
            pygame.draw.rect(surface, self.fill_color, (x + 1, cy - 5, fill_w - 1, 10), border_radius=5)

        hx = x + fill_w
        knob_rect = pygame.Rect(hx - 7, cy - 10, 14, 20)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (knob_rect.x + 2, knob_rect.y + 2, knob_rect.width, knob_rect.height), border_radius=4)
        pygame.draw.rect(surface, self.handle_color, knob_rect, border_radius=4)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], knob_rect, width=2, border_radius=4)


class SubCampaignCardWidget(UIWidget):
    """Kartu Commission / VHS Tape bergaya Zenless Zone Zero."""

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
        width: int = 232,
        height: int = 102,
        on_click: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.title = title
        self.difficulty = difficulty
        self.image_path = image_path
        self.on_click = on_click
        self.style_scope = style_scope or {}
        self.hovered = False
        self.pressed = False

        self._thumbnail_surface: Optional[pygame.Surface] = None
        if image_path:
            try:
                raw_img = pygame.image.load(image_path).convert()
                self._thumbnail_surface = pygame.transform.smoothscale(raw_img, (width - 4, height - 30))
            except Exception as e:
                print(f"[UI ERROR] Gagal memuat thumbnail '{image_path}': {e}")
                self._thumbnail_surface = None

        self.diff_bg = self.DIFFICULTY_COLORS.get(difficulty, ZZZ_PALETTE["volt_lime"])
        self._diff_badge = UILabel(
            text=difficulty.upper(),
            font_size=9,
            text_color=ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._title_label = UILabel(
            text=title.upper(),
            font_size=11,
            text_color=ZZZ_PALETTE["ink_black"] if False else ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self.add(self._diff_badge)
        self.add(self._title_label)
        self.reposition_children()

    def reposition_children(self):
        self._diff_badge.set_position(self.x + self.width - self._diff_badge.width - 14, self.y + 8)
        self._title_label.set_position(
            self.x + 12,
            self.y + self.height - 23
        )

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                if self.rect.collidepoint(event.pos):
                    if self.on_click:
                        self.on_click(event)
                    return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        # Offset Shadow
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 3, y + 4, w, h), border_radius=12)

        # Card Base
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (x, y, w, h), border_radius=12)

        # Thumbnail Window
        if self._thumbnail_surface:
            surface.blit(self._thumbnail_surface, (x + 2, y + 2))
            if self.hovered:
                overlay = pygame.Surface((w - 4, h - 30), pygame.SRCALPHA)
                overlay.fill((216, 250, 0, 28))
                surface.blit(overlay, (x + 2, y + 2))
        else:
            bg_color = (26, 29, 36) if not self.hovered else (36, 40, 50)
            pygame.draw.rect(surface, bg_color, (x + 2, y + 2, w - 4, h - 30), border_top_left_radius=10, border_top_right_radius=10)

        # Slanted Difficulty Sticker (Top Right)
        pill_w = self._diff_badge.width + 18
        pill_rect = pygame.Rect(x + w - pill_w - 6, y + 6, pill_w, 18)
        draw_skew_tag(surface, pill_rect, self.diff_bg, ZZZ_PALETTE["ink_black"], skew=5)

        # Bottom Title Banner
        title_bg_h = 28
        bottom_rect = pygame.Rect(x + 1, y + h - title_bg_h, w - 2, title_bg_h - 1)
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], bottom_rect, border_bottom_left_radius=11, border_bottom_right_radius=11)

        # Right Diagonal Caution Accent on Title Bar
        stripe_rect = pygame.Rect(x + w - 42, y + h - title_bg_h + 4, 32, title_bg_h - 8)
        accent_stripe = ZZZ_PALETTE["volt_lime"] if self.hovered else ZZZ_PALETTE["street_orange"]
        draw_diagonal_stripes(surface, stripe_rect, ZZZ_PALETTE["asphalt_dark"], accent_stripe, stripe_w=4, gap=5, border_radius=4)

        # Thick Border
        border_color = ZZZ_PALETTE["volt_lime"] if (self.hovered or self.pressed) else ZZZ_PALETTE["border_rim"]
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=2, border_radius=12)


class UIFactory:
    """Factory UI Utama bergaya Zenless Zone Zero."""

    def __init__(self, sfx_mgr=None, style_scope: Optional[dict] = None):
        self.sfx_mgr = sfx_mgr
        self.style_scope = style_scope or {}

    def create_label(
        self,
        text: str,
        font_size: int = 12,
        color: Optional[Tuple[int, int, int]] = None,
        is_bold: bool = False,
    ) -> UILabel:
        return UILabel(text=text, font_size=font_size, text_color=color, is_bold=is_bold, style_scope=self.style_scope)

    def create_button(
        self,
        text: str,
        width: int = 140,
        height: int = 35,
        is_green: bool = False,
        is_red: bool = False,
        on_click: Optional[Callable] = None,
    ) -> TacticalButton:
        def _click_wrapper(event):
            if self.sfx_mgr:
                self.sfx_mgr.play("UIClick")
            if on_click:
                on_click(event)

        return TacticalButton(
            text=text,
            width=width,
            height=height,
            is_green=is_green,
            is_red=is_red,
            on_click=_click_wrapper,
            style_scope=self.style_scope
        )

    def create_side_menu_card(
        self,
        title: str,
        subtitle: str,
        icon_str: str = "[G]",
        title_color: Optional[Tuple[int, int, int]] = None,
        width: int = 220,
        height: int = 64,
        is_active: bool = False,
        on_click: Optional[Callable] = None,
    ) -> TacticalSideCard:
        def _click_wrapper(event):
            if self.sfx_mgr:
                self.sfx_mgr.play("UIClick")
            if on_click:
                on_click(event)

        return TacticalSideCard(
            title=title,
            subtitle=subtitle,
            icon_str=icon_str,
            title_color=title_color,
            width=width,
            height=height,
            is_active=is_active,
            on_click=_click_wrapper,
            style_scope=self.style_scope
        )

    def create_room_card_panel(
        self,
        room_title: str,
        host_name: str,
        difficulty: str = "Normal",
        width: int = 480,
        on_join_click: Optional[Callable] = None,
    ) -> TacticalRoomCardWidget:
        def _join_wrapper(event):
            if self.sfx_mgr:
                self.sfx_mgr.play("UIClick")
            if on_join_click:
                on_join_click(event)

        return TacticalRoomCardWidget(
            room_title=room_title,
            host_name=host_name,
            difficulty=difficulty,
            width=width,
            on_join_click=_join_wrapper,
            style_scope=self.style_scope
        )

    def create_toggle(
        self,
        is_on: bool = False,
        width: int = 84,
        height: int = 28,
        on_toggle: Optional[Callable[[bool], None]] = None,
        style_cfg: Optional[dict] = None
    ) -> UIToggleButton:
        def _toggle_wrapper(val):
            if self.sfx_mgr:
                self.sfx_mgr.play("UIClick")
            if on_toggle:
                on_toggle(val)

        return UIToggleButton(is_on=is_on, width=width, height=height, on_toggle=_toggle_wrapper, style_cfg=style_cfg)

    def create_tab_button(
        self,
        icon_str: str,
        is_active: bool = False,
        width: int = 54,
        height: int = 50,
        on_click: Optional[Callable] = None,
        style_cfg: Optional[dict] = None
    ) -> UISettingTabButton:
        def _click_wrapper(event):
            if self.sfx_mgr:
                self.sfx_mgr.play("UIClick")
            if on_click:
                on_click(event)

        return UISettingTabButton(icon_str=icon_str, is_active=is_active, width=width, height=height, on_click=_click_wrapper, style_cfg=style_cfg)

    def create_vbox(self, spacing: int = 8) -> UIBoxLayout:
        return UIBoxLayout(space_between=spacing, vertical=True)

    def create_hbox(self, spacing: int = 8) -> UIBoxLayout:
        return UIBoxLayout(space_between=spacing, vertical=False)

    def attach(self, parent: UIWidget, child: UIWidget) -> UIWidget:
        parent.add(child)
        return parent

    def create_sub_campaign_card(
        self,
        title: str,
        difficulty: str = "Medium",
        image_path: Optional[str] = None,
        width: int = 232,
        height: int = 102,
        on_click: Optional[Callable] = None,
    ) -> SubCampaignCardWidget:
        def _click_wrapper(event):
            if self.sfx_mgr:
                self.sfx_mgr.play("UIClick")
            if on_click:
                on_click(event)

        return SubCampaignCardWidget(
            title=title,
            difficulty=difficulty,
            image_path=image_path,
            width=width,
            height=height,
            on_click=_click_wrapper,
            style_scope=self.style_scope
        )