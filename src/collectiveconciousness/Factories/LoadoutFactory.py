import pygame
from typing import Optional, Dict, List, Callable, Any
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    TacticalButton,
    TDSInteractiveWidget,
    TDSModalPanel,
    TDSScrollContainer,
    TDS_PALETTE,
    UI_PRESETS,
    draw_tds_box,
    draw_tds_badge,
    resolve_portrait_path,
    get_cached_unit_image,
)
from ..Database.Database import (
    UnitConstruct,
    WeaponConstruct,
    read_db,
    get_active_save_slot,
    edit_save_data,
    subscribe_data_change,
)

FIXED_SQUAD_KEYS: List[str] = ["Warlord", "Chargeback", "Sparrow", "BattleAngel"]
MAX_EQUIPPED_WEAPONS_PER_UNIT: int = 3

_PRESET_LD = UI_PRESETS.get("loadout", {}) if isinstance(UI_PRESETS.get("loadout"), dict) else {}

LOADOUT_CONFIG = {
    "modal_width": int(_PRESET_LD.get("modal_width", 1220)),
    "modal_height": int(_PRESET_LD.get("modal_height", 680)),
    "scroll_speed": int(_PRESET_LD.get("scroll_speed", 36)),
}


class SquadCharacterTabWidget(TDSInteractiveWidget):
    """Kartu pemilih salah satu dari 4 karakter tetap untuk mengatur equipment-nya."""

    def __init__(
        self,
        unit_key: str,
        unit_data: Dict[str, Any],
        equipped_count: int = 0,
        is_selected: bool = False,
        width: int = 270,
        height: int = 112,
        on_select: Optional[Callable[[str], None]] = None,
        style_scope: Optional[dict] = None,
    ):
        super().__init__(width=width, height=height, on_click=self._handle_click)
        self.unit_key = unit_key
        self.unit_data = unit_data
        self.equipped_count = equipped_count
        self.is_selected = is_selected
        self.on_select = on_select

        img_path = resolve_portrait_path(unit_data)
        self._portrait_surf = get_cached_unit_image(img_path, 68, 86)

        u_name = str(unit_data.get("Name") or unit_key).upper()
        u_div = str(unit_data.get("sub_domain") or "OPERATIVE").upper()

        self._name_lbl = UILabel(
            u_name,
            font_size=15,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._div_lbl = UILabel(
            u_div,
            font_size=10,
            text_color=TDS_PALETTE["tds_cyan"] if is_selected else TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._slot_lbl = UILabel(
            f"EQUIPPED: {equipped_count} / {MAX_EQUIPPED_WEAPONS_PER_UNIT}",
            font_size=11,
            text_color=TDS_PALETTE["tds_green"] if equipped_count > 0 else TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=style_scope,
        )

        self.add(self._name_lbl)
        self.add(self._div_lbl)
        self.add(self._slot_lbl)
        self.reposition_children()

    def _handle_click(self, _event=None):
        if self.on_select:
            self.on_select(self.unit_key)

    def set_selected(self, selected: bool):
        self.is_selected = selected
        self._div_lbl.set_color(TDS_PALETTE["tds_cyan"] if selected else TDS_PALETTE["text_muted"])

    def set_equipped_count(self, count: int):
        self.equipped_count = count
        self._slot_lbl.set_text(f"EQUIPPED: {count} / {MAX_EQUIPPED_WEAPONS_PER_UNIT}")
        self._slot_lbl.set_color(TDS_PALETTE["tds_green"] if count > 0 else TDS_PALETTE["text_muted"])

    def reposition_children(self):
        text_x = self.x + 92
        self._div_lbl.set_position(text_x, self.y + 16)
        self._name_lbl.set_position(text_x, self.y + 38)
        self._slot_lbl.set_position(text_x, self.y + 72)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        rad = UI_PRESETS["card"]["border_radius"]
        bg = TDS_PALETTE["card_hover"] if (self.is_selected or self.hovered) else TDS_PALETTE["card_surface"]
        border = (
            TDS_PALETTE["tds_cyan"]
            if self.is_selected
            else (TDS_PALETTE["tds_blue"] if self.hovered else TDS_PALETTE["border_rim"])
        )
        draw_tds_box(surface, self.rect, bg_color=bg, border_color=border, shadow_offset=3, border_radius=rad)

        port_rect = pygame.Rect(x + 12, y + 13, 68, 86)
        pygame.draw.rect(surface, TDS_PALETTE["asphalt_dark"], port_rect, border_radius=6)
        if self._portrait_surf:
            surface.blit(self._portrait_surf, port_rect.topleft)
        pygame.draw.rect(surface, border, port_rect, width=1, border_radius=6)


class EquipmentItemCardWidget(UIWidget):
    """Kartu satu item Weapon / Equipment yang dapat di-equip atau dilepas ke karakter terpilih."""

    def __init__(
        self,
        weapon_data: Dict[str, Any],
        is_equipped: bool = False,
        can_equip: bool = True,
        width: int = 415,
        height: int = 114,
        on_toggle_equip: Optional[Callable[[Any], None]] = None,
        style_scope: Optional[dict] = None,
    ):
        super().__init__(width=width, height=height)
        self.weapon_data = weapon_data
        self.weapon_id = weapon_data.get("AbilityID") if weapon_data.get("AbilityID") is not None else weapon_data.get("name")
        self.is_equipped = is_equipped
        self.can_equip = can_equip
        self.on_toggle_equip = on_toggle_equip

        w_name = str(weapon_data.get("Name") or weapon_data.get("name") or "Equipment").upper()
        w_cat = str(weapon_data.get("sub_domain") or "WEAPON").upper()
        raw_desc = str(weapon_data.get("Description") or "").strip()
        short_desc = (raw_desc[:62] + "...") if len(raw_desc) > 65 else (raw_desc or "TACTICAL EQUIPMENT MODULE")

        self._cat_lbl = UILabel(
            w_cat,
            font_size=10,
            text_color=TDS_PALETTE["tds_cyan"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._name_lbl = UILabel(
            w_name,
            font_size=15,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._desc_lbl = UILabel(
            short_desc,
            font_size=11,
            text_color=TDS_PALETTE["text_muted"],
            is_bold=False,
            style_scope=style_scope,
        )

        btn_text = "UNEQUIP" if is_equipped else ("EQUIP" if can_equip else "FULL")
        self._action_btn = TacticalButton(
            text=btn_text,
            width=98,
            height=34,
            is_green=(not is_equipped and can_equip),
            is_red=is_equipped,
            on_click=self._handle_action,
            style_scope=style_scope,
        )
        self._action_btn.enabled = is_equipped or can_equip

        self.add(self._cat_lbl)
        self.add(self._name_lbl)
        self.add(self._desc_lbl)
        self.add(self._action_btn)
        self.reposition_children()

    def _handle_action(self, _event=None):
        if self.on_toggle_equip:
            self.on_toggle_equip(self.weapon_id)

    def reposition_children(self):
        self._cat_lbl.set_position(self.x + 14, self.y + 12)
        self._name_lbl.set_position(self.x + 14, self.y + 30)
        self._desc_lbl.set_position(self.x + 14, self.y + 62)
        self._action_btn.set_position(
            self.x + self.width - self._action_btn.width - 14,
            self.y + 16,
        )

    def do_render(self, surface: pygame.Surface):
        rad = UI_PRESETS["card"]["border_radius"]
        border = TDS_PALETTE["tds_green"] if self.is_equipped else TDS_PALETTE["border_rim"]
        draw_tds_box(
            surface,
            self.rect,
            bg_color=TDS_PALETTE["card_surface"],
            border_color=border,
            shadow_offset=2,
            border_radius=rad,
        )


class TDSLoadoutPageWidget(TDSModalPanel):
    """
    Halaman Equipment Loadout untuk 4 Karakter Tetap:
    - Panel Kiri: 4 Karakter Tetap (Warlord, Chargeback, Sparrow, BattleAngel).
    - Panel Kanan: Daftar Equipment/Weapon dari database yang langsung tersimpan
      ke `Progression.Weapons.<UnitKey>` milik Save Slot aktif.
    """

    def __init__(
        self,
        sfx_mgr=None,
        style_scope: Optional[dict] = None,
    ):
        modal_w = LOADOUT_CONFIG["modal_width"]
        modal_h = LOADOUT_CONFIG["modal_height"]
        super().__init__(
            width=modal_w,
            height=modal_h,
            title="TACTICAL ARMORY // EQUIPMENT LOADOUT",
            subtitle="FIXED 4-OPERATIVE SQUAD  //  ASSIGN WEAPONS & GEAR PER OPERATIVE",
            badge_text="4 OPERATIVES",
            badge_bg=TDS_PALETTE["tds_blue"],
            header_height=62,
            style_scope=style_scope,
        )
        self.sfx_mgr = sfx_mgr
        self.style_scope = style_scope or {}
        self.selected_unit_key: str = FIXED_SQUAD_KEYS[0]
        self.unit_tabs: Dict[str, SquadCharacterTabWidget] = {}

        self._units_map: Dict[str, Dict[str, Any]] = {}
        for u_key in FIXED_SQUAD_KEYS:
            u_info = UnitConstruct(u_key)
            self._units_map[u_key] = u_info if isinstance(u_info, dict) else {"Name": u_key, "key_name": u_key}

        self._all_weapons: List[Dict[str, Any]] = self._load_available_weapons()

        self._header_unit_lbl = UILabel(
            "",
            font_size=15,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope,
        )
        self.add(self._header_unit_lbl)

        self._equip_scroll = TDSScrollContainer(
            width=modal_w - 332,
            height=modal_h - 134,
            axis="vertical",
            scroll_speed=LOADOUT_CONFIG["scroll_speed"],
            show_scrollbar=True,
        )
        self.add(self._equip_scroll)

        self._build_squad_tabs()
        self._rebuild_equipment_grid()
        self.reposition_children()

        subscribe_data_change(self._on_save_slot_updated, observer_id="loadout_factory_page")

    def _load_available_weapons(self) -> List[Dict[str, Any]]:
        raw = read_db("weapons")
        items = raw if isinstance(raw, list) else []
        constructed: List[Dict[str, Any]] = []
        for row in items:
            if not isinstance(row, dict):
                continue
            ident = row.get("AbilityID") if row.get("AbilityID") is not None else row.get("name")
            w_full = WeaponConstruct(ident) if ident is not None else None
            constructed.append(w_full if isinstance(w_full, dict) else row)
        constructed.sort(key=lambda w: int(w.get("AbilityID") or 9999))
        return constructed

    def _get_equipped_map(self) -> Dict[str, List[Any]]:
        slot = get_active_save_slot()
        prog = slot.get("Progression") if isinstance(slot.get("Progression"), dict) else {}
        weapons_prog = prog.get("Weapons") if isinstance(prog.get("Weapons"), dict) else {}
        result: Dict[str, List[Any]] = {}
        for u_key in FIXED_SQUAD_KEYS:
            eq = weapons_prog.get(u_key)
            result[u_key] = list(eq) if isinstance(eq, list) else []
        return result

    def _build_squad_tabs(self):
        equipped_map = self._get_equipped_map()
        for u_key in FIXED_SQUAD_KEYS:
            tab = SquadCharacterTabWidget(
                unit_key=u_key,
                unit_data=self._units_map[u_key],
                equipped_count=len(equipped_map.get(u_key, [])),
                is_selected=(u_key == self.selected_unit_key),
                width=270,
                height=112,
                on_select=self._on_select_operative,
                style_scope=self.style_scope,
            )
            self.unit_tabs[u_key] = tab
            self.add(tab)

    def _rebuild_equipment_grid(self):
        self._equip_scroll.clear()
        equipped_map = self._get_equipped_map()
        current_eq = equipped_map.get(self.selected_unit_key, [])

        u_name = str(self._units_map[self.selected_unit_key].get("Name") or self.selected_unit_key).upper()
        self._header_unit_lbl.set_text(
            f"{u_name}  //  EQUIPPED SLOTS: {len(current_eq)} / {MAX_EQUIPPED_WEAPONS_PER_UNIT}"
        )

        for u_key, tab in self.unit_tabs.items():
            tab.set_selected(u_key == self.selected_unit_key)
            tab.set_equipped_count(len(equipped_map.get(u_key, [])))

        if not self._all_weapons:
            empty_lbl = UILabel(
                "NO EQUIPMENT AVAILABLE IN ARMORY DATABASE",
                font_size=15,
                text_color=TDS_PALETTE["text_muted"],
                is_bold=True,
                style_scope=self.style_scope,
            )
            self._equip_scroll.add_item(empty_lbl, rel_x=24, rel_y=40)
            self._equip_scroll.set_content_size(140)
            return

        cols = 2
        card_w = 415
        card_h = 114
        gap_x = 16
        gap_y = 14
        can_equip_more = len(current_eq) < MAX_EQUIPPED_WEAPONS_PER_UNIT

        for idx, w_data in enumerate(self._all_weapons):
            w_id = w_data.get("AbilityID") if w_data.get("AbilityID") is not None else w_data.get("name")
            is_eq = w_id in current_eq
            row = idx // cols
            col = idx % cols

            card = EquipmentItemCardWidget(
                weapon_data=w_data,
                is_equipped=is_eq,
                can_equip=can_equip_more,
                width=card_w,
                height=card_h,
                on_toggle_equip=self._on_toggle_equipment,
                style_scope=self.style_scope,
            )
            self._equip_scroll.add_item(
                card,
                rel_x=10 + col * (card_w + gap_x),
                rel_y=10 + row * (card_h + gap_y),
            )

        total_rows = (len(self._all_weapons) + cols - 1) // cols
        self._equip_scroll.set_content_size(10 + total_rows * (card_h + gap_y) + 12)

    def _on_select_operative(self, unit_key: str):
        if self.sfx_mgr:
            self.sfx_mgr.play("UIClick")
        if self.selected_unit_key != unit_key:
            self.selected_unit_key = unit_key
            self._rebuild_equipment_grid()

    def _on_toggle_equipment(self, weapon_id: Any):
        if weapon_id is None:
            return
        if self.sfx_mgr:
            self.sfx_mgr.play("UIClick")

        equipped_map = self._get_equipped_map()
        current_eq = list(equipped_map.get(self.selected_unit_key, []))

        if weapon_id in current_eq:
            current_eq.remove(weapon_id)
        else:
            if len(current_eq) >= MAX_EQUIPPED_WEAPONS_PER_UNIT:
                return
            current_eq.append(weapon_id)

        edit_save_data(f"Progression.Weapons.{self.selected_unit_key}", current_eq, mode="set")
        self._rebuild_equipment_grid()

    def _on_save_slot_updated(self, _payload: Dict[str, Any]):
        self._rebuild_equipment_grid()

    def reposition_children(self):
        super().reposition_children()
        if not hasattr(self, "_equip_scroll"):
            return

        left_x = self.x + 22
        cursor_y = self.y + 78
        for u_key in FIXED_SQUAD_KEYS:
            tab = self.unit_tabs.get(u_key)
            if tab:
                tab.set_position(left_x, cursor_y)
                cursor_y += tab.height + 14

        right_x = self.x + 310
        self._header_unit_lbl.set_position(right_x + 8, self.y + 82)
        self._equip_scroll.set_position(right_x, self.y + 112)

    def do_render(self, surface: pygame.Surface):
        super().do_render(surface)
        right_tray = pygame.Rect(self.x + 308, self.y + 108, self.width - 330, self.height - 126)
        draw_tds_box(
            surface,
            right_tray,
            bg_color=TDS_PALETTE["asphalt_dark"],
            border_color=TDS_PALETTE["border_rim"],
            shadow_offset=0,
            border_radius=10,
        )


class LoadoutFactory:
    """Factory Halaman Equipment Loadout untuk 4 Karakter Tetap."""

    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def create_loadout_page(self) -> UIWidget:
        return TDSLoadoutPageWidget(
            sfx_mgr=self.factory.sfx_mgr,
            style_scope=self.factory.style_scope,
        )