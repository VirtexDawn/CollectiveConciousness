import pygame
import json
from typing import Optional, Dict, Callable, List
from .UIFactory import UIFactory, UIWidget, UILabel, TacticalButton
from ..Database.Database import UnitConstruct, WeaponConstruct

# ==============================================================================
# CONFIGURATIONS & LAYOUT METRICS (RESEARCH SHOW / UNIT DETAILS)
# ==============================================================================
RESEARCH_SHOW_CONFIG = {
    "texts": {
        "title_prefix": "Unit Details - {unit_name}",
        "close_btn": "Close",
        "raw_json_header": "Raw Unit Data (Database JSON):",
        "unknown_unit": "Unknown Unit"
    },

    "modal_width": 680,
    "modal_height": 460,

    "padding_x": 20,
    "padding_y": 15,
    "header_height": 45,

    "close_btn_width": 90,
    "close_btn_height": 28,

    "json_box_margin_top": 15,
    "json_line_height": 20,
    "json_font_size": 11,
    "scroll_speed": 22.0
}


def resolve_full_unit_data(unit_data: Dict) -> Dict:
    """Integrasi Database: Menggabungkan unit_data dengan UnitConstruct dan WeaponConstruct."""
    if not isinstance(unit_data, dict):
        return {}

    full_data = dict(unit_data)
    unit_id = full_data.get("UnitID") or full_data.get("unit_id")

    # 1. Resolusi statistik lengkap dari UnitConstruct
    if unit_id:
        try:
            u_construct = UnitConstruct(unit_id)
            if isinstance(u_construct, dict):
                for k, v in u_construct.items():
                    if k not in full_data or full_data[k] is None:
                        full_data[k] = v
        except Exception as e:
            print(f"[ResearchShow] Warning UnitConstruct({unit_id}): {e}")

    # 2. Resolusi detail senjata dari WeaponConstruct
    weapon_id = (
        full_data.get("WeaponID")
        or full_data.get("weapon_id")
        or full_data.get("Weapon_ID")
        or full_data.get("PrimaryWeaponID")
    )
    
    if weapon_id:
        try:
            w_construct = WeaponConstruct(weapon_id)
            if isinstance(w_construct, dict):
                full_data["WeaponDetails"] = w_construct
        except Exception as e:
            print(f"[ResearchShow] Warning WeaponConstruct({weapon_id}): {e}")
    elif "weapons" in full_data and isinstance(full_data["weapons"], list):
        weapon_list = []
        for w_item in full_data["weapons"]:
            if isinstance(w_item, (int, str)):
                try:
                    w_c = WeaponConstruct(w_item)
                    weapon_list.append(w_c if isinstance(w_c, dict) else {"WeaponID": w_item})
                except Exception:
                    weapon_list.append({"WeaponID": w_item})
            elif isinstance(w_item, dict):
                w_id = w_item.get("WeaponID") or w_item.get("id")
                if w_id:
                    try:
                        w_c = WeaponConstruct(w_id)
                        if isinstance(w_c, dict):
                            merged_w = dict(w_c)
                            merged_w.update(w_item)
                            weapon_list.append(merged_w)
                        else:
                            weapon_list.append(w_item)
                    except Exception:
                        weapon_list.append(w_item)
                else:
                    weapon_list.append(w_item)
        if weapon_list:
            full_data["WeaponDetails"] = weapon_list

    return full_data


class ResearchShowWidget(UIWidget):
    """Panel Modal khusus untuk menampilkan informasi detail & Raw JSON terintegrasi Database."""

    def __init__(
        self,
        unit_data: Dict,
        on_close: Optional[Callable[[], None]] = None,
        width: int = RESEARCH_SHOW_CONFIG["modal_width"],
        height: int = RESEARCH_SHOW_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}
        
        # Integrasi Database UnitConstruct & WeaponConstruct
        self.unit_data = resolve_full_unit_data(unit_data or {})
        self.on_close = on_close
        self.cfg = RESEARCH_SHOW_CONFIG
        txt_cfg = self.cfg["texts"]

        self.scroll_y: float = 0.0
        self.max_scroll_y: float = 0.0

        unit_name = self.unit_data.get("name") or self.unit_data.get("Name") or txt_cfg["unknown_unit"]
        title_text = txt_cfg["title_prefix"].format(unit_name=unit_name)

        # 1. Header Title Label
        self._title_label = UILabel(
            text=title_text,
            font_size=16,
            text_color=(230, 235, 240),
            is_bold=True,
            style_scope=self.style_scope
        )
        self.add(self._title_label)

        # 2. Close Button Header
        self._btn_close = TacticalButton(
            text=txt_cfg["close_btn"],
            width=self.cfg["close_btn_width"],
            height=self.cfg["close_btn_height"],
            on_click=self._handle_close_click,
            style_scope=self.style_scope
        )
        self.add(self._btn_close)

        # 3. Sub-header Raw JSON Title
        self._json_header = UILabel(
            text=txt_cfg["raw_json_header"],
            font_size=13,
            text_color=(80, 200, 240),
            is_bold=True,
            style_scope=self.style_scope
        )
        self.add(self._json_header)

        # 4. Container Scrollable Teks Raw JSON
        self.json_container = UIWidget(width=width - 40, height=height - 110)
        self._build_raw_json_labels()
        self.add(self.json_container)

        self.reposition_children()

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def _handle_close_click(self, event):
        if self.on_close:
            self.on_close()

    def _build_raw_json_labels(self):
        """Mengubah dictionary unit_data yang sudah terintegrasi menjadi string JSON terformat."""
        try:
            clean_dict = self._sanitize_dict(self.unit_data)
            json_str = json.dumps(clean_dict, indent=4, ensure_ascii=False)
        except Exception as e:
            json_str = f"{{\n  \"error\": \"Gagal memformat JSON: {e}\"\n}}"

        lines = json_str.split('\n')
        line_h = self.cfg["json_line_height"]
        font_sz = self.cfg["json_font_size"]

        curr_y = 5
        for line in lines:
            lbl = UILabel(
                text=line,
                font_size=font_sz,
                text_color=(200, 215, 230),
                is_bold=False,
                style_scope=self.style_scope
            )
            lbl._rel_x = 10
            lbl._rel_y = curr_y
            self.json_container.add(lbl)
            curr_y += line_h

        visible_h = self.height - 110
        self.max_scroll_y = max(0.0, float(curr_y - visible_h + 10))

    def _sanitize_dict(self, d: Dict) -> Dict:
        """Membersihkan elemen kompleks agar tidak circular reference."""
        sanitized = {}
        for k, v in d.items():
            if k == "children" and isinstance(v, list):
                sanitized[k] = [c.get("name", "ChildUnit") if isinstance(c, dict) else str(c) for c in v]
            elif isinstance(v, (dict, list, str, int, float, bool)) or v is None:
                sanitized[k] = v
            else:
                sanitized[k] = str(v)
        return sanitized

    def reposition_children(self):
        pad_x = self.cfg["padding_x"]
        pad_y = self.cfg["padding_y"]

        self._title_label.set_position(self.x + pad_x, self.y + pad_y)
        self._btn_close.set_position(self.x + self.width - pad_x - self.cfg["close_btn_width"], self.y + 10)
        
        self._json_header.set_position(self.x + pad_x, self.y + 48)

        base_container_x = self.x + pad_x
        base_container_y = self.y + 75 + int(self.scroll_y)
        self.json_container.set_position(base_container_x, base_container_y)

        for child in self.json_container.children:
            rel_x = getattr(child, '_rel_x', 0)
            rel_y = getattr(child, '_rel_y', 0)
            child.set_position(base_container_x + rel_x, base_container_y + rel_y)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEWHEEL:
            if self.rect.collidepoint(pygame.mouse.get_pos()):
                self.scroll_y += event.y * self.cfg["scroll_speed"]
                self.scroll_y = max(-self.max_scroll_y, min(0.0, self.scroll_y))
                self.reposition_children()
                return True

        return super().handle_event(event)

    def draw(self, surface: pygame.Surface):
        if not self.visible:
            return

        self.do_render(surface)
        self._title_label.draw(surface)
        self._btn_close.draw(surface)
        self._json_header.draw(surface)

        clip_rect = pygame.Rect(self.x + 12, self.y + 72, self.width - 24, self.height - 84)
        old_clip = surface.get_clip()
        surface.set_clip(clip_rect)

        self.json_container.draw(surface)
        surface.set_clip(old_clip)

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        colors_cfg = self.style_scope.get("colors", {})
        bg_color = tuple(colors_cfg.get("panel_bg", [18, 22, 28]))
        accent_cyan = tuple(colors_cfg.get("accent_cyan", [80, 200, 240]))

        pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=6)
        pygame.draw.rect(surface, (55, 68, 85), (x, y, w, h), width=1, border_radius=6)
        
        pygame.draw.line(surface, accent_cyan, (x + 4, y), (x + w - 4, y), 2)
        pygame.draw.line(surface, (45, 55, 68), (x + 2, y + 44), (x + w - 2, y + 44), 1)

        json_box_y = y + 70
        json_box_h = h - 82
        pygame.draw.rect(surface, (12, 15, 20), (x + 14, json_box_y, w - 28, json_box_h), border_radius=4)
        pygame.draw.rect(surface, (35, 44, 56), (x + 14, json_box_y, w - 28, json_box_h), width=1, border_radius=4)


class ResearchShowFactory:
    """Factory khusus untuk membuat dan mengelola Modal ResearchShow."""

    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def create_research_show_page(
        self,
        unit_data: Dict,
        on_close: Optional[Callable[[], None]] = None
    ) -> UIWidget:
        """Membangun Halaman View Detail Selected Unit terintegrasi Database."""
        return ResearchShowWidget(
            unit_data=unit_data,
            on_close=on_close,
            width=RESEARCH_SHOW_CONFIG["modal_width"],
            height=RESEARCH_SHOW_CONFIG["modal_height"],
            style_scope=self.factory.style_scope
        )