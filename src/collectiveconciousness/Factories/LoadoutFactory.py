import pygame
from typing import Optional, Dict, List
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    ZZZModalPanel,
    UnitCardSlotWidget,
    ZZZ_PALETTE,
)
from ..Database.Database import UnitConstruct, read_db

MAX_LOADOUT_SLOTS = 4
DEFAULT_LOADOUT_UNITS: List[str] = []

LOADOUT_CONFIG = {
    "texts": {
        "title": "SQUAD LOADOUT",
        "subtitle": f"ACTIVE STRIKE TEAM  //  {{active}} / {MAX_LOADOUT_SLOTS} AGENTS DEPLOYED",
    },
    "modal_width": 1044,
    "modal_height": 520,
    "slot_width": 220,
    "slot_height": 336,
    "slot_start_x": 40,
    "slot_spacing_x": 248,
    "slots_y": 96,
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
    """Panel Modal Loadout Utama (Maksimal 4 Slot, Tanpa Tombol Preset)."""

    def __init__(
        self,
        slots_data: List[Optional[Dict]],
        width: int = LOADOUT_CONFIG["modal_width"],
        height: int = LOADOUT_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        self.cfg = LOADOUT_CONFIG
        self.slots_data = (list(slots_data) + [None] * MAX_LOADOUT_SLOTS)[:MAX_LOADOUT_SLOTS]
        self.selected_slot_index = 0
        self._slot_widgets: List[UnitCardSlotWidget] = []

        active_count = sum(1 for u in self.slots_data if isinstance(u, dict))
        total_cost = sum(_extract_unit_point_cost(u) for u in self.slots_data if isinstance(u, dict))
        subtitle = f"{self.cfg['texts']['subtitle'].format(active=active_count)}  //  TOTAL: {total_cost} PTS"

        super().__init__(
            width=width,
            height=height,
            title=self.cfg["texts"]["title"],
            subtitle=subtitle,
            header_height=70,
            style_scope=style_scope
        )

        self._footer_info = UILabel(
            "",
            font_size=14,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope
        )
        self.add(self._footer_info)

        for idx in range(MAX_LOADOUT_SLOTS):
            unit_data = self.slots_data[idx] if idx < len(self.slots_data) else None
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
            self._footer_info.set_text(
                f"ACTIVE 0{idx + 1}  //  {u_name}   |   CLASS: {u_class}   |   TIER {u_tier}   |   {u_pts} PTS"
            )
        else:
            self._footer_info.set_text(f"ACTIVE 0{idx + 1}  //  EMPTY SLOT")

    def reposition_children(self):
        super().reposition_children()
        if hasattr(self, "_footer_info"):
            self._footer_info.set_position(self.x + 38, self.y + self.height - 40)

    def do_render(self, surface: pygame.Surface):
        super().do_render(surface)
        x, y, w, h = self.x, self.y, self.width, self.height

        tray_rect = pygame.Rect(x + 22, y + 84, w - 44, h - 146)
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], tray_rect, border_radius=14)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], tray_rect, width=1, border_radius=14)

        footer_rect = pygame.Rect(x + 22, y + h - 48, w - 44, 36)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], footer_rect, border_radius=10)
        pygame.draw.rect(
            surface,
            ZZZ_PALETTE["volt_lime"],
            (x + 22, y + h - 48, 7, 36),
            border_top_left_radius=10,
            border_bottom_left_radius=10
        )


class LoadoutFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def get_player_loadout_from_db(self) -> List[Optional[Dict]]:
        slots: List[Optional[Dict]] = []

        # 1. Cek jika player sudah memiliki loadout tersimpan di tabel player
        try:
            loadout_rows = read_db("player", sub_domain="Loadout")
            if isinstance(loadout_rows, list) and loadout_rows:
                saved = loadout_rows[0].get("Units") or loadout_rows[0].get("units") or loadout_rows[0].get("Slots")
                if isinstance(saved, list):
                    for u_ref in saved[:MAX_LOADOUT_SLOTS]:
                        res = UnitConstruct(u_ref) if u_ref is not None else None
                        slots.append(dict(res) if isinstance(res, dict) else None)
                    return (slots + [None] * MAX_LOADOUT_SLOTS)[:MAX_LOADOUT_SLOTS]
        except Exception:
            pass

        # 2. Jika belum ada loadout tersimpan, isi hanya dari unit yang sudah unlocked di tabel research
        try:
            unlocked_research = read_db("research", unlocked=True)
            if isinstance(unlocked_research, list):
                for r_row in unlocked_research[:MAX_LOADOUT_SLOTS]:
                    u_ref = r_row.get("UnitID") if r_row.get("UnitID") is not None else r_row.get("name")
                    res = UnitConstruct(u_ref) if u_ref is not None else None
                    if not isinstance(res, dict) and r_row.get("name"):
                        res = UnitConstruct(r_row["name"])
                    slots.append(dict(res) if isinstance(res, dict) else None)
        except Exception:
            pass

        # Sisanya dibiarkan kosong (None) hingga genap 4 slot
        return (slots + [None] * MAX_LOADOUT_SLOTS)[:MAX_LOADOUT_SLOTS]

    def create_loadout_page(self) -> UIWidget:
        return LoadoutPanelWidget(
            slots_data=self.get_player_loadout_from_db(),
            style_scope=self.factory.style_scope
        )