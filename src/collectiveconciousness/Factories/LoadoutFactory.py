import pygame
import os
from typing import Optional, Dict, List, Callable, Tuple
from .UIFactory import UIFactory, UIWidget, UILabel, TacticalButton
from ..Database.Database import read_db, write_db, UnitConstruct, WeaponConstruct

# Global Image Cache untuk Card Unit (Menghilangkan Disk I/O saat Switch Page)
_UNIT_IMAGE_CACHE: Dict[Tuple[str, int, int], pygame.Surface] = {}

def get_cached_unit_image(img_path: str, width: int, height: int) -> Optional[pygame.Surface]:
    cache_key = (img_path, width, height)
    if cache_key in _UNIT_IMAGE_CACHE:
        return _UNIT_IMAGE_CACHE[cache_key]

    if os.path.exists(img_path):
        try:
            img = pygame.image.load(img_path).convert_alpha()
            scaled = pygame.transform.smoothscale(img, (width, max(10, height)))
            _UNIT_IMAGE_CACHE[cache_key] = scaled
            return scaled
        except Exception as e:
            print(f"[UnitCardSlot] Warning: Gagal memuat thumbnail '{img_path}': {e}")
    return None

DEFAULT_UNIT_IMG = os.path.join(
    "src", "collectiveconciousness", "Decals", "Portrait", "CombatMedic.jpg"
)

LOADOUT_CONFIG = {
    "texts": {
        "title": "Unit Loadout",
        "empty_slot_text": "Empty",
        "cost_unit_format": "{cost} res",
        "presets": ["Loadout 1", "Loadout 2", "Loadout 3", "Loadout 4"],
    },
    "modal_width": 860,
    "modal_height": 280,
    "slot_width": 146,
    "slot_height": 150,
    "slot_start_x": 35,
    "slot_spacing_x": 160,
    "slots_y": 85,
    "preset_btn_width": 130,
    "preset_btn_height": 32,
    "preset_btn_offset_right": 150,
}


class UnitCardSlotWidget(UIWidget):
    """Widget Card Unit Serbaguna (Dipakai oleh Loadout & Research Tree)."""

    def __init__(
        self,
        unit_data: Optional[Dict] = None,
        slot_index: Optional[int] = None,
        width: int = LOADOUT_CONFIG["slot_width"],
        height: int = LOADOUT_CONFIG["slot_height"],
        on_click: Optional[Callable[[Dict], None]] = None,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.slot_index = slot_index
        self.unit_data = unit_data
        self.style_scope = style_scope or {}
        self.hovered = False
        self.on_click = on_click
        self.pressed = False

        txt_cfg = LOADOUT_CONFIG["texts"]
        self._thumb_surf: Optional[pygame.Surface] = None

        self._slot_title: Optional[UILabel] = None
        if isinstance(slot_index, int):
            self._slot_title = UILabel(
                text=f"SLOT {slot_index + 1}",
                font_size=10,
                text_color=(130, 145, 160),
                is_bold=True,
                style_scope=self.style_scope
            )
            self.add(self._slot_title)

        if unit_data:
            img_path = unit_data.get("image_path", DEFAULT_UNIT_IMG)
            if not img_path or not os.path.exists(img_path):
                img_path = DEFAULT_UNIT_IMG

            thumb_h = 95 if self._slot_title else (height - 28)
            self._thumb_surf = get_cached_unit_image(img_path, width, thumb_h)

            tier_str = str(unit_data.get("Tier", unit_data.get("tier", "I")))
            cost_val = unit_data.get("Price", unit_data.get("cost", 0))
            name_str = unit_data.get("name", "Unit")

            cost_str = txt_cfg["cost_unit_format"].format(cost=cost_val)

            self._tier_label = UILabel(text=tier_str, font_size=11, text_color=(255, 220, 50), is_bold=True, style_scope=self.style_scope)
            self._cost_label = UILabel(text=cost_str, font_size=11, text_color=(230, 230, 230), is_bold=True, style_scope=self.style_scope)
            self._name_label = UILabel(text=name_str, font_size=12, text_color=(240, 240, 240), is_bold=True, style_scope=self.style_scope)

            self.add(self._tier_label)
            self.add(self._cost_label)
            self.add(self._name_label)
        else:
            self._empty_label = UILabel(
                text=txt_cfg["empty_slot_text"],
                font_size=15,
                text_color=(100, 115, 130),
                is_bold=True,
                style_scope=self.style_scope
            )
            self.add(self._empty_label)

        self.reposition_children()

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def reposition_children(self):
        offset_y = 0
        if self._slot_title:
            self._slot_title.set_position(
                self.x + (self.width - self._slot_title.width) // 2,
                self.y + 6
            )
            offset_y = 18

        if self.unit_data:
            self._tier_label.set_position(self.x + 8, self.y + 6 + offset_y)
            self._cost_label.set_position(self.x + self.width - self._cost_label.width - 8, self.y + 6 + offset_y)
            self._name_label.set_position(
                self.x + (self.width - self._name_label.width) // 2,
                self.y + self.height - 24
            )
        else:
            self._empty_label.set_position(
                self.x + (self.width - self._empty_label.width) // 2,
                self.y + (self.height - self._empty_label.height) // 2 + (offset_y // 2)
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
                    if self.on_click and self.unit_data:
                        self.on_click(self.unit_data)
                    return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        pygame.draw.rect(surface, (18, 22, 28), (x, y, w, h), border_radius=4)

        if self.unit_data:
            img_y = y + 22 if self._slot_title else y + 4
            if self._thumb_surf:
                surface.blit(self._thumb_surf, (x, img_y))
            else:
                pygame.draw.rect(surface, (30, 38, 48), (x, img_y, w, 95))

            badge_y = y + 22 if self._slot_title else y + 4
            pygame.draw.rect(surface, (20, 24, 30), (x + 4, badge_y, 22, 18), border_radius=3)
            pygame.draw.rect(surface, (255, 200, 50), (x + 4, badge_y, 22, 18), width=1, border_radius=3)

            pygame.draw.rect(surface, (12, 15, 20), (x, y + h - 28, w, 28), border_bottom_left_radius=4, border_bottom_right_radius=4)
            pygame.draw.rect(surface, (55, 68, 85), (x, y, w, h), width=1, border_radius=4)
        else:
            pygame.draw.rect(surface, (32, 40, 50), (x, y, w, h), width=1, border_radius=4)

        if self.hovered:
            pygame.draw.rect(surface, (80, 200, 240), (x, y, w, h), width=2, border_radius=4)


class LoadoutPanelWidget(UIWidget):
    """Panel Modal Loadout Utama (5 Slot Total)."""

    def __init__(
        self,
        slots_data: List[Optional[Dict]],
        width: int = LOADOUT_CONFIG["modal_width"],
        height: int = LOADOUT_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}
        self.slots_data = slots_data
        self.cfg = LOADOUT_CONFIG
        txt_cfg = self.cfg["texts"]
        
        self.current_preset_index = 0

        self._title = UILabel(text=txt_cfg["title"], font_size=18, text_color=(230, 235, 240), is_bold=True, style_scope=self.style_scope)
        self._btn_preset = TacticalButton(
            text=txt_cfg["presets"][self.current_preset_index],
            width=self.cfg["preset_btn_width"],
            height=self.cfg["preset_btn_height"],
            on_click=self._on_cycle_preset,
            style_scope=self.style_scope
        )

        self.add(self._title)
        self.add(self._btn_preset)

        self._build_slots()
        self.reposition_children()

    def _on_cycle_preset(self, event):
        presets = self.cfg["texts"]["presets"]
        self.current_preset_index = (self.current_preset_index + 1) % len(presets)
        new_preset_name = presets[self.current_preset_index]
        self._btn_preset._label.set_text(new_preset_name)
        self.mark_dirty()

    def _build_slots(self):
        slot_w = self.cfg["slot_width"]
        slot_h = self.cfg["slot_height"]
        start_x = self.cfg["slot_start_x"]
        spacing_x = self.cfg["slot_spacing_x"]
        start_y = self.cfg["slots_y"]

        for idx in range(5):
            unit_data = self.slots_data[idx] if idx < len(self.slots_data) else None
            slot_card = UnitCardSlotWidget(
                unit_data=unit_data,
                slot_index=idx,
                width=slot_w,
                height=slot_h,
                style_scope=self.style_scope
            )
            slot_card.set_position(start_x + idx * spacing_x, start_y)
            self.add(slot_card)

    def reposition_children(self):
        self._title.set_position(self.x + 20, self.y + 14)
        self._btn_preset.set_position(self.x + self.width - self.cfg["preset_btn_offset_right"], self.y + 10)

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        colors_cfg = self.style_scope.get("colors", {})
        bg_color = tuple(colors_cfg.get("panel_bg", [22, 27, 34]))
        accent_cyan = tuple(colors_cfg.get("accent_cyan", [80, 200, 240]))

        pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=6)
        pygame.draw.rect(surface, (55, 68, 85), (x, y, w, h), width=1, border_radius=6)
        pygame.draw.line(surface, accent_cyan, (x + 4, y), (x + w - 4, y), 2)
        pygame.draw.line(surface, (45, 55, 68), (x + 2, y + 48), (x + w - 2, y + 48), 1)


class LoadoutFactory:
    """Factory khusus untuk mengelola Halaman Loadout (5 Slot Total)."""

    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def get_player_loadout_from_db(self) -> List[Optional[Dict]]:
        """Membaca 5 record Loadout_0 .. Loadout_4 dari SQLite dan me-resolve UnitID-nya."""
        db_loadouts = read_db('player', sub_domain='Loadout')
        
        if not isinstance(db_loadouts, list):
            db_loadouts = [db_loadouts] if db_loadouts else []

        loadout_map = {}
        for item in db_loadouts:
            if isinstance(item, dict):
                name = item.get('name', '')
                loadout_map[name] = item

        final_slots = []
        for i in range(5):
            slot_name = f"Loadout_{i}"
            slot_item = loadout_map.get(slot_name)
            
            unit_data = None
            if slot_item:
                unit_id = slot_item.get("UnitID", 0)
                if unit_id and unit_id > 0:
                    try:
                        res = UnitConstruct(unit_id)
                        if isinstance(res, dict):
                            unit_data = res
                    except Exception as e:
                        print(f"[LoadoutFactory] Warning: Gagal me-resolve UnitConstruct({unit_id}): {e}")
            
            final_slots.append(unit_data)

        return final_slots

    def create_loadout_page(self) -> UIWidget:
        """Membangun Halaman View Loadout Presisi 5 Slot."""
        slots_data = self.get_player_loadout_from_db()
        return LoadoutPanelWidget(
            slots_data=slots_data,
            width=LOADOUT_CONFIG["modal_width"],
            height=LOADOUT_CONFIG["modal_height"],
            style_scope=self.factory.style_scope
        )