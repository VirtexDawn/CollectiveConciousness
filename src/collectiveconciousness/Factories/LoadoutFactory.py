import pygame
from typing import Optional, Dict, List
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    TacticalButton,
    ZZZModalPanel,
    UnitCardSlotWidget,
    ZZZ_PALETTE,
    resolve_portrait_path,
    get_cached_unit_image,
    fit_surface_to_box,
)
from ..Database.Database import UnitConstruct, read_db

DEFAULT_LOADOUT_UNITS = ["Guard", "Raider", "Vanguard"]

LOADOUT_CONFIG = {
    "texts": {
        "title": "SQUAD LOADOUT",
        "subtitle": "ACTIVE STRIKE TEAM  //  {active} / 5 AGENTS DEPLOYED",
        "presets": ["PRESET 01", "PRESET 02", "PRESET 03", "PRESET 04"],
    },
    "modal_width": 910,
    "modal_height": 410,
    "slot_width": 154,
    "slot_height": 254,
    "slot_start_x": 30,
    "slot_spacing_x": 174,
    "slots_y": 82,
    "preset_btn_width": 134,
    "preset_btn_height": 32,
    "preset_btn_offset_right": 156,
}


def _extract_unit_point_cost(unit_data: Dict) -> int:
    if not isinstance(unit_data, dict):
        return 0
    stats = unit_data.get("Stats")
    if isinstance(stats, dict) and stats.get("Point") is not None:
        try:
            return int(stats["Point"])
        except (ValueError, TypeError):
            pass
    for key in ("Point", "point", "Price", "price", "Cost", "cost"):
        if unit_data.get(key) is not None:
            try:
                return int(unit_data[key])
            except (ValueError, TypeError):
                pass
    return 0


class LoadoutPanelWidget(ZZZModalPanel):
    """Panel Modal Loadout Utama bergaya ZZZ Strike Squad Deck."""

    def __init__(
        self,
        slots_data: List[Optional[Dict]],
        width: int = LOADOUT_CONFIG["modal_width"],
        height: int = LOADOUT_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        self.cfg = LOADOUT_CONFIG
        self.slots_data = slots_data
        self.current_preset_index = 0
        self.selected_slot_index = 0
        self._slot_widgets: List[UnitCardSlotWidget] = []

        active_count = sum(1 for u in slots_data if isinstance(u, dict))
        total_cost = sum(_extract_unit_point_cost(u) for u in slots_data if isinstance(u, dict))
        subtitle = f"{self.cfg['texts']['subtitle'].format(active=active_count)}  //  TOTAL: {total_cost} PTS"

        super().__init__(
            width=width,
            height=height,
            title=self.cfg["texts"]["title"],
            subtitle=subtitle,
            header_height=60,
            style_scope=style_scope
        )

        self._btn_preset = TacticalButton(
            text=self.cfg["texts"]["presets"][0],
            width=self.cfg["preset_btn_width"],
            height=self.cfg["preset_btn_height"],
            on_click=self._on_cycle_preset,
            style_scope=style_scope
        )
        self._footer_info = UILabel("", font_size=11, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self.add(self._btn_preset)
        self.add(self._footer_info)

        for idx in range(5):
            unit_data = slots_data[idx] if idx < len(slots_data) else None
            card = UnitCardSlotWidget(
                unit_data=unit_data,
                slot_index=idx,
                width=self.cfg["slot_width"],
                height=self.cfg["slot_height"],
                on_click=lambda u, i=idx: self._select_slot(i),
                style_scope=style_scope
            )
            card.set_position(self.cfg["slot_start_x"] + idx * self.cfg["slot_spacing_x"], self.cfg["slots_y"])
            self._slot_widgets.append(card)
            self.add(card)

        self._select_slot(0)
        self.reposition_children()

    def _on_cycle_preset(self, event):
        presets = self.cfg["texts"]["presets"]
        self.current_preset_index = (self.current_preset_index + 1) % len(presets)
        self._btn_preset._label.set_text(presets[self.current_preset_index])
        self._btn_preset.reposition_children()

    def _select_slot(self, idx: int):
        self.selected_slot_index = idx
        for i, w in enumerate(self._slot_widgets):
            w.set_selected(i == idx)

        unit = self.slots_data[idx] if idx < len(self.slots_data) else None
        if isinstance(unit, dict):
            u_name = str(unit.get("Name") or unit.get("name") or "Unknown").upper()
            u_class = str(unit.get("sub_domain", "Combat Unit")).upper()
            u_tier = unit.get("Tier", "I")
            u_pts = _extract_unit_point_cost(unit)
            self._footer_info.set_text(f"ACTIVE 0{idx + 1}  //  {u_name}   |   CLASS: {u_class}   |   TIER {u_tier}   |   {u_pts} PTS")
        else:
            self._footer_info.set_text(f"ACTIVE 0{idx + 1}  //  EMPTY SLOT")

    def reposition_children(self):
        super().reposition_children()
        if hasattr(self, "_btn_preset"):
            self._btn_preset.set_position(self.x + self.width - self.cfg["preset_btn_offset_right"], self.y + 15)
        if hasattr(self, "_footer_info"):
            self._footer_info.set_position(self.x + 30, self.y + self.height - 32)

    def do_render(self, surface: pygame.Surface):
        super().do_render(surface)
        x, y, w, h = self.x, self.y, self.width, self.height

        tray_rect = pygame.Rect(x + 18, y + 72, w - 36, h - 136)
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], tray_rect, border_radius=12)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], tray_rect, width=1, border_radius=12)

        footer_rect = pygame.Rect(x + 18, y + h - 40, w - 36, 28)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], footer_rect, border_radius=8)
        pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"], (x + 18, y + h - 40, 6, 28), border_top_left_radius=8, border_bottom_left_radius=8)


class LoadoutFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def _resolve_unit_by_name(self, unit_name: str) -> Optional[Dict]:
        try:
            res = UnitConstruct(unit_name)
            return dict(res) if isinstance(res, dict) else None
        except Exception:
            return None

    def get_player_loadout_from_db(self) -> List[Optional[Dict]]:
        slots: List[Optional[Dict]] = []
        try:
            loadout_rows = read_db("player", sub_domain="Loadout")
            if isinstance(loadout_rows, list) and loadout_rows:
                saved = loadout_rows[0].get("Units") or loadout_rows[0].get("units") or loadout_rows[0].get("Slots")
                if isinstance(saved, list):
                    for u_ref in saved[:5]:
                        res = UnitConstruct(u_ref) if u_ref is not None else None
                        slots.append(dict(res) if isinstance(res, dict) else None)
                    return (slots + [None] * 5)[:5]
        except Exception:
            pass

        try:
            all_units = read_db("units")
            if isinstance(all_units, list) and all_units:
                for u_row in all_units[:5]:
                    u_name = u_row.get("Name") or u_row.get("name")
                    res = UnitConstruct(u_name) if u_name else u_row
                    slots.append(dict(res) if isinstance(res, dict) else None)
                return (slots + [None] * 5)[:5]
        except Exception:
            pass

        for name in DEFAULT_LOADOUT_UNITS[:5]:
            slots.append(self._resolve_unit_by_name(name))
        return (slots + [None] * 5)[:5]

    def create_loadout_page(self) -> UIWidget:
        return LoadoutPanelWidget(
            slots_data=self.get_player_loadout_from_db(),
            style_scope=self.factory.style_scope
        )