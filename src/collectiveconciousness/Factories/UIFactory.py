import pygame
from typing import Callable, Optional, Tuple, List


class UIWidget:
    """Kelas dasar OOP untuk seluruh komponen UI Pygame-CE dengan koordinat hierarki relatif & UIRedraw Cache Engine."""

    def __init__(self, width: int = 0, height: int = 0, x: int = 0, y: int = 0, use_cache: bool = True):
        self._rect = pygame.Rect(x, y, width, height)
        self.children: List['UIWidget'] = []
        self.parent: Optional['UIWidget'] = None
        self.visible: bool = True
        self.enabled: bool = True

        # UIRedraw Cache Fields
        self.use_cache: bool = use_cache
        self._dirty: bool = True
        self._cached_surface: Optional[pygame.Surface] = None

    def mark_dirty(self):
        """Tandai widget dan parent di atasnya agar memperbarui cache surface."""
        self._dirty = True
        if self.parent:
            self.parent.mark_dirty()

    @property
    def rect(self) -> pygame.Rect:
        return self._rect

    @property
    def width(self) -> int:
        return self._rect.width

    @width.setter
    def width(self, val: int):
        if self._rect.width != val:
            self._rect.width = val
            self.mark_dirty()

    @property
    def height(self) -> int:
        return self._rect.height

    @height.setter
    def height(self, val: int):
        if self._rect.height != val:
            self._rect.height = val
            self.mark_dirty()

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
            self.mark_dirty()

    def clear(self):
        if self.children:
            self.children.clear()
            self.mark_dirty()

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

    def _rebuild_cache(self):
        """Merender ulang tampilan widget ke dalam surface cache lokal (0, 0)."""
        w, h = max(1, self.width), max(1, self.height)
        if self._cached_surface is None or self._cached_surface.get_size() != (w, h):
            self._cached_surface = pygame.Surface((w, h), pygame.SRCALPHA)
        else:
            self._cached_surface.fill((0, 0, 0, 0))

        curr_x, curr_y = self._rect.x, self._rect.y
        self.set_position(0, 0)

        self.do_render(self._cached_surface)
        for child in self.children:
            child.draw(self._cached_surface)

        self.set_position(curr_x, curr_y)
        self._dirty = False

    def draw(self, surface: pygame.Surface):
        if not self.visible:
            return

        if self.use_cache and self.width > 0 and self.height > 0:
            if self._dirty or self._cached_surface is None:
                self._rebuild_cache()
            surface.blit(self._cached_surface, (self.x, self.y))
        else:
            self.do_render(surface)
            for child in self.children:
                child.draw(surface)

    def do_render(self, surface: pygame.Surface):
        pass


class UILabel(UIWidget):
    """Widget Teks Pygame-CE yang membaca Font dan Warna dari Configs.json."""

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

        colors_cfg = self.style_scope.get("colors", {})
        default_color = tuple(colors_cfg.get("text_main", [245, 245, 245]))
        self.text_color = text_color or default_color

        self.font_name = self.style_scope.get("font_name", "Segoe UI")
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
        self.mark_dirty()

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
        super().__init__(width=0, height=0, x=x, y=y, use_cache=False)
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
    """Layout Anchor Presisi untuk Posisi Center & Top-Bar."""

    def __init__(self, width: int, height: int, x: int = 0, y: int = 0):
        super().__init__(width=width, height=height, x=x, y=y, use_cache=False)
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
    """Button Tactical yang membaca styling Normal, Hover, & Press dari Configs.json."""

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

        btn_cfg = self.style_scope.get("button", {})
        colors_cfg = self.style_scope.get("colors", {})

        normal_cfg = btn_cfg.get("normal", {})
        self.normal_bg = tuple(normal_cfg.get("bg", [32, 36, 44]))
        self.normal_border = tuple(normal_cfg.get("border", [55, 62, 75]))

        hover_cfg = btn_cfg.get("hover", {})
        self.hover_bg = tuple(hover_cfg.get("bg", [45, 52, 64]))
        self.accent_color = tuple(hover_cfg.get("border", colors_cfg.get("accent_cyan", [80, 200, 240])))

        press_cfg = btn_cfg.get("press", {})
        self.press_bg = tuple(press_cfg.get("bg", [22, 25, 31]))

        if is_green:
            self.accent_color = tuple(colors_cfg.get("accent_green", [50, 220, 100]))
            self.normal_bg = (25, 65, 35)
            self.normal_border = (60, 180, 80)
            self.hover_bg = (35, 90, 48)
        elif is_red:
            self.accent_color = tuple(colors_cfg.get("accent_red", [240, 80, 80]))
            self.normal_bg = (65, 25, 30)
            self.normal_border = (180, 60, 70)
            self.hover_bg = (90, 35, 40)

        font_color = tuple(normal_cfg.get("font_color", [230, 230, 230]))
        self._label = UILabel(text=text, font_size=11, text_color=font_color, is_bold=True, style_scope=self.style_scope)
        self.add(self._label)
        self.reposition_children()

    def reposition_children(self):
        lx = self.x + (self.width - self._label.width) // 2
        ly = self.y + (self.height - self._label.height) // 2
        self._label.set_position(lx, ly)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            old_hover = self.hovered
            self.hovered = self.rect.collidepoint(event.pos)
            if old_hover != self.hovered:
                self.mark_dirty()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                self.mark_dirty()
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                self.mark_dirty()
                if self.rect.collidepoint(event.pos):
                    if self.on_click:
                        self.on_click(event)
                    return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height
        cut = 4

        current_bg = self.normal_bg
        current_border = self.normal_border

        if self.pressed:
            current_bg = self.press_bg
            current_border = self.accent_color
        elif self.hovered:
            current_bg = self.hover_bg
            current_border = self.accent_color

        points = [
            (x, y + cut),
            (x + cut, y),
            (x + w, y),
            (x + w, y + h - cut),
            (x + w - cut, y + h),
            (x, y + h),
        ]

        pygame.draw.polygon(surface, current_bg, points)
        pygame.draw.polygon(surface, current_border, points, width=1)

        if self.hovered:
            pygame.draw.line(surface, self.accent_color, (x, y + cut), (x, y + h), 3)


class TacticalSideCard(UIWidget):
    """Card Menu Samping yang membaca style 'card_button' dari Configs.json."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        icon_str: str = "[G]",
        title_color: Optional[Tuple[int, int, int]] = None,
        width: int = 210,
        height: int = 60,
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

        card_cfg = self.style_scope.get("card_button", {})
        colors_cfg = self.style_scope.get("colors", {})

        normal_cfg = card_cfg.get("normal", {})
        self.normal_bg = tuple(normal_cfg.get("bg", [28, 32, 40]))
        self.normal_border = tuple(normal_cfg.get("border", [50, 56, 68]))

        hover_cfg = card_cfg.get("hover", {})
        self.hover_bg = tuple(hover_cfg.get("bg", [38, 44, 56]))

        active_cfg = card_cfg.get("active", {})
        self.active_bg = tuple(active_cfg.get("bg", [35, 42, 52]))

        self.accent_cyan = tuple(colors_cfg.get("accent_cyan", [80, 200, 240]))
        sub_text_color = tuple(colors_cfg.get("text_sub", [140, 145, 155]))

        final_title_color = title_color or tuple(colors_cfg.get("text_main", [240, 240, 240]))
        self._title_label = UILabel(text=title, font_size=13, text_color=final_title_color, is_bold=True, style_scope=self.style_scope)
        self._sub_label = UILabel(text=subtitle, font_size=9, text_color=sub_text_color, style_scope=self.style_scope)
        self._icon_label = UILabel(text=icon_str, font_size=12, text_color=self.accent_cyan, is_bold=True, style_scope=self.style_scope)

        self.add(self._title_label)
        self.add(self._sub_label)
        self.add(self._icon_label)
        self.reposition_children()

    def set_active(self, active: bool):
        if self.is_active != active:
            self.is_active = active
            self.mark_dirty()

    def reposition_children(self):
        self._title_label.set_position(self.x + 10, self.y + 6)
        self._sub_label.set_position(self.x + 10, self.y + 24)
        self._icon_label.set_position(self.x + self.width - 32, self.y + (self.height - self._icon_label.height) // 2)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            old_hover = self.hovered
            self.hovered = self.rect.collidepoint(event.pos)
            if old_hover != self.hovered:
                self.mark_dirty()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                self.mark_dirty()
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                self.mark_dirty()
                if self.rect.collidepoint(event.pos):
                    if self.on_click:
                        self.on_click(event)
                    return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        bg_color = self.active_bg if self.is_active else (self.hover_bg if self.hovered else self.normal_bg)
        border_color = self.accent_cyan if self.is_active else (self.accent_cyan if self.hovered else self.normal_border)

        pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=4)
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=1, border_radius=4)

        if self.is_active:
            pygame.draw.line(surface, self.accent_cyan, (x, y + 2), (x, y + h - 2), 4)

            arrow_pts = [
                (x + w + 1, y + h // 2 - 8),
                (x + w + 9, y + h // 2),
                (x + w + 1, y + h // 2 + 8)
            ]
            pygame.draw.polygon(surface, (240, 240, 240), arrow_pts)


class TacticalRoomCardWidget(UIWidget):
    """Panel Room Card presisi membaca warna panel dari Configs.json."""

    def __init__(
        self,
        room_title: str,
        host_name: str,
        difficulty: str = "Normal",
        width: int = 480,
        height: int = 70,
        on_join_click: Optional[Callable] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}

        colors_cfg = self.style_scope.get("colors", {})
        self.panel_bg = tuple(colors_cfg.get("panel_bg", [24, 30, 38]))
        self.accent_cyan = tuple(colors_cfg.get("accent_cyan", [80, 200, 240]))
        text_sub = tuple(colors_cfg.get("text_sub", [150, 160, 170]))

        self._title_label = UILabel(text=room_title, font_size=12, text_color=(230, 235, 240), is_bold=True, style_scope=self.style_scope)
        self._host_label = UILabel(text=host_name, font_size=10, text_color=text_sub, style_scope=self.style_scope)
        self._diff_label = UILabel(text=difficulty, font_size=13, text_color=self.accent_cyan, is_bold=True, style_scope=self.style_scope)
        self._avatar_label = UILabel(text="[:)]", font_size=11, text_color=(200, 200, 200), is_bold=True, style_scope=self.style_scope)
        self._btn_join = TacticalButton(text="Join", width=55, height=22, is_green=True, on_click=on_join_click, style_scope=self.style_scope)

        self.add(self._title_label)
        self.add(self._host_label)
        self.add(self._diff_label)
        self.add(self._avatar_label)
        self.add(self._btn_join)
        self.reposition_children()

    def reposition_children(self):
        self._title_label.set_position(self.x + 12, self.y + 8)
        self._host_label.set_position(self.x + 12, self.y + 28)
        self._btn_join.set_position(self.x + 12, self.y + 44)
        self._avatar_label.set_position(self.x + 72, self.y + 44)
        self._diff_label.set_position(self.x + self.width - 70, self.y + 24)

    def handle_event(self, event: pygame.event.Event) -> bool:
        return self._btn_join.handle_event(event)

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        pygame.draw.rect(surface, self.panel_bg, (x, y, w, h), border_radius=4)
        pygame.draw.rect(surface, (55, 68, 85), (x, y, w, h), width=1, border_radius=4)
        pygame.draw.line(surface, self.accent_cyan, (x + 2, y), (x + w - 2, y), 2)


class UIToggleButton(UIWidget):
    """Toggle Button Interaktif (Yes / No) dengan Warna Dinamis."""

    def __init__(
        self,
        is_on: bool = False,
        width: int = 75,
        height: int = 26,
        on_toggle: Optional[Callable[[bool], None]] = None,
        style_cfg: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.is_on = is_on
        self.on_toggle = on_toggle
        self.cfg = style_cfg or {}
        self.hovered = False

        self._label = UILabel(text="Yes" if is_on else "No", font_size=11, is_bold=True)
        self.add(self._label)
        self._update_appearance()

    def set_state(self, is_on: bool):
        if self.is_on != is_on:
            self.is_on = is_on
            self._update_appearance()

    def _update_appearance(self):
        toggles_cfg = self.cfg.get("toggles", {})
        if self.is_on:
            self.bg_color = tuple(toggles_cfg.get("yes_bg", [20, 58, 32]))
            self.border_color = tuple(toggles_cfg.get("yes_border", [50, 200, 90]))
            text_color = tuple(toggles_cfg.get("yes_text_color", [60, 230, 110]))
            self._label.set_text("Yes")
        else:
            self.bg_color = tuple(toggles_cfg.get("no_bg", [60, 24, 28]))
            self.border_color = tuple(toggles_cfg.get("no_border", [210, 60, 70]))
            text_color = tuple(toggles_cfg.get("no_text_color", [245, 80, 90]))
            self._label.set_text("No")

        self._label.set_color(text_color)
        self.reposition_children()
        self.mark_dirty()

    def reposition_children(self):
        lx = self.x + (self.width - self._label.width) // 2
        ly = self.y + (self.height - self._label.height) // 2
        self._label.set_position(lx, ly)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            old_hover = self.hovered
            self.hovered = self.rect.collidepoint(event.pos)
            if old_hover != self.hovered:
                self.mark_dirty()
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

        pygame.draw.rect(surface, self.bg_color, (x, y, w, h), border_radius=3)
        pygame.draw.rect(surface, self.border_color, (x, y, w, h), width=1, border_radius=3)

        if self.hovered:
            pygame.draw.rect(surface, (255, 255, 255), (x, y, w, h), width=1, border_radius=3)


class UISettingTabButton(UIWidget):
    """Tombol Tab Samping Kiri yang Menempel pada Dialog Settings."""

    def __init__(
        self,
        icon_str: str,
        is_active: bool = False,
        width: int = 46,
        height: int = 46,
        on_click: Optional[Callable] = None,
        style_cfg: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.icon_str = icon_str
        self.is_active = is_active
        self.on_click = on_click
        self.cfg = style_cfg or {}
        self.hovered = False

        self._label = UILabel(text=icon_str, font_size=13, is_bold=True)
        self.add(self._label)
        self._update_colors()

    def set_active(self, active: bool):
        if self.is_active != active:
            self.is_active = active
            self._update_colors()

    def _update_colors(self):
        tabs_cfg = self.cfg.get("left_tabs", {})
        if self.is_active:
            self.bg_color = tuple(tabs_cfg.get("active_bg", [38, 48, 62]))
            self.border_color = tuple(tabs_cfg.get("active_border", [80, 200, 240]))
            icon_color = tuple(tabs_cfg.get("active_icon_color", [80, 200, 240]))
        else:
            self.bg_color = tuple(tabs_cfg.get("inactive_bg", [22, 27, 34]))
            self.border_color = tuple(tabs_cfg.get("inactive_border", [45, 55, 68]))
            icon_color = tuple(tabs_cfg.get("inactive_icon_color", [140, 150, 165]))

        self._label.set_color(icon_color)
        self.reposition_children()
        self.mark_dirty()

    def reposition_children(self):
        lx = self.x + (self.width - self._label.width) // 2
        ly = self.y + (self.height - self._label.height) // 2
        self._label.set_position(lx, ly)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            old_hover = self.hovered
            self.hovered = self.rect.collidepoint(event.pos)
            if old_hover != self.hovered:
                self.mark_dirty()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                if self.on_click:
                    self.on_click(event)
                return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        pygame.draw.rect(surface, self.bg_color, (x, y, w, h), border_top_left_radius=6, border_bottom_left_radius=6)
        pygame.draw.rect(surface, self.border_color, (x, y, w, h), width=1, border_top_left_radius=6, border_bottom_left_radius=6)

        if self.is_active:
            pygame.draw.line(surface, (80, 200, 240), (x, y + 2), (x, y + h - 2), 3)


class UISlider(UIWidget):
    """Widget Slider Interaktif dengan UIRedraw Cache & Event Decorator."""

    def __init__(self, value: float = 50.0, min_value: float = 0.0, max_value: float = 100.0, width: int = 240, height: int = 26, on_change: Optional[Callable] = None):
        super().__init__(width=width, height=height)
        self.min_value = min_value
        self.max_value = max_value
        self.value = value
        self.on_change = on_change
        self.dragging = False

        self.track_color = (45, 54, 68)
        self.fill_color = (80, 200, 240)
        self.handle_color = (235, 240, 245)

    def event(self, event_name: str):
        """Decorator helper untuk mendaftarkan callback listener (misal: @slider.event("on_change"))."""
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
        if self.value != old_val:
            self.mark_dirty()
            if self.on_change:
                class SliderChangeEvent:
                    def __init__(self, val):
                        self.new_value = val
                self.on_change(SliderChangeEvent(self.value))

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height
        cy = y + h // 2

        pygame.draw.line(surface, self.track_color, (x, cy), (x + w, cy), 6)
        ratio = (self.value - self.min_value) / max(0.001, (self.max_value - self.min_value))
        fill_w = int(w * ratio)
        if fill_w > 0:
            pygame.draw.line(surface, self.fill_color, (x, cy), (x + fill_w, cy), 6)

        hx = x + fill_w
        pygame.draw.circle(surface, self.handle_color, (hx, cy), 7)


class SubCampaignCardWidget(UIWidget):
    """Widget Card Sub-Campaign dengan Thumbnail Gambar, Badge Difficulty, dan Dual Accent Line."""

    DIFFICULTY_COLORS = {
        "Tutorial": (50, 200, 90),
        "Beginner": (50, 220, 100),
        "Medium": (230, 180, 40),
        "Hard": (235, 60, 60),
    }

    def __init__(
        self,
        title: str,
        difficulty: str = "Medium",
        image_path: Optional[str] = None,
        width: int = 225,
        height: int = 95,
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
                self._thumbnail_surface = pygame.transform.smoothscale(raw_img, (width, height - 24))
            except Exception as e:
                print(f"[UI ERROR] Gagal memuat thumbnail '{image_path}': {e}")
                self._thumbnail_surface = None

        diff_color = self.DIFFICULTY_COLORS.get(difficulty, (200, 200, 200))
        self._diff_badge = UILabel(text=difficulty, font_size=10, text_color=diff_color, is_bold=True, style_scope=self.style_scope)
        self._title_label = UILabel(text=title, font_size=11, text_color=(245, 245, 245), is_bold=True, style_scope=self.style_scope)

        self.add(self._diff_badge)
        self.add(self._title_label)
        self.reposition_children()

    def reposition_children(self):
        self._diff_badge.set_position(self.x + self.width - self._diff_badge.width - 8, self.y + 6)
        self._title_label.set_position(
            self.x + (self.width - self._title_label.width) // 2,
            self.y + self.height - 21
        )

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEMOTION:
            old_hover = self.hovered
            self.hovered = self.rect.collidepoint(event.pos)
            if old_hover != self.hovered:
                self.mark_dirty()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                self.mark_dirty()
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                self.mark_dirty()
                if self.rect.collidepoint(event.pos):
                    if self.on_click:
                        self.on_click(event)
                    return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        colors_cfg = self.style_scope.get("colors", {})
        accent_cyan = tuple(colors_cfg.get("accent_cyan", [80, 200, 240]))

        if self._thumbnail_surface:
            surface.blit(self._thumbnail_surface, (x, y))
            if self.hovered:
                overlay = pygame.Surface((w, h - 24), pygame.SRCALPHA)
                overlay.fill((255, 255, 255, 20))
                surface.blit(overlay, (x, y))
        else:
            bg_color = (25, 32, 42) if not self.hovered else (40, 50, 65)
            pygame.draw.rect(surface, bg_color, (x, y, w, h - 24))

        title_bg_h = 24
        pygame.draw.rect(surface, (15, 18, 24), (x, y + h - title_bg_h, w, title_bg_h))

        line_y = y + h - 2
        pygame.draw.line(surface, (210, 50, 60), (x + 4, line_y), (x + w // 2, line_y), 3)
        pygame.draw.line(surface, (60, 160, 230), (x + w // 2, line_y), (x + w - 4, line_y), 3)

        border_color = accent_cyan if self.hovered or self.pressed else (55, 68, 85)
        border_w = 2 if self.hovered else 1
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=border_w, border_radius=4)


class UIFactory:
    """Factory UI Utama yang meneruskan style_scope secara global ke seluruh widget."""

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
        width: int = 210,
        height: int = 60,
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
        width: int = 75,
        height: int = 26,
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
        width: int = 46,
        height: int = 46,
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
        width: int = 225,
        height: int = 95,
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