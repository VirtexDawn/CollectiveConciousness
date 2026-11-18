import os
import pygame
from typing import Optional, Dict, List, Callable, Tuple
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    TacticalButton,
    ZZZ_PALETTE,
    draw_diagonal_stripes,
    draw_zzz_box,
    draw_skew_tag,
)
from ..Essentials.DecalManager import get_decal_manager
from ..Database.Database import UnitConstruct, read_db

_PORTRAIT_FIT_CACHE: Dict[Tuple[str, int, int], pygame.Surface] = {}


def fit_surface_to_box(source: pygame.Surface, target_w: int, target_h: int) -> pygame.Surface:
    """
    Menskalakan surface menggunakan metode 'fit' (contain) agar muat di dalam
    (target_w, target_h) tanpa merusak rasio aspek (tidak stretch), lalu
    memposisikannya tepat di tengah.
    """
    target_w = max(1, int(target_w))
    target_h = max(1, int(target_h))
    src_w, src_h = source.get_size()

    canvas = pygame.Surface((target_w, target_h), pygame.SRCALPHA)
    if src_w <= 0 or src_h <= 0:
        return canvas

    scale = min(target_w / src_w, target_h / src_h)
    new_w = max(1, int(round(src_w * scale)))
    new_h = max(1, int(round(src_h * scale)))

    scaled = pygame.transform.smoothscale(source, (new_w, new_h))
    offset_x = (target_w - new_w) // 2
    offset_y = (target_h - new_h) // 2
    canvas.blit(scaled, (offset_x, offset_y))
    return canvas


def resolve_portrait_path(unit_data: Dict) -> Optional[str]:
    """
    Mencari portrait unit via DecalManager:
    1. Field 'Portrait' (URL / path di JSON)
    2. Struktur folder `src/collectiveconciousness/Assets/Portrait/<NamaUnit>/Portrait.jpg`
    """
    if not isinstance(unit_data, dict):
        return None
    return get_decal_manager().resolve_portrait_path(unit_data)


def get_cached_unit_image(img_path: Optional[str], width: int, height: int) -> Optional[pygame.Surface]:
    """Memuat dan menskalakan thumbnail portrait unit menggunakan metode fit (anti-stretch)."""
    if not img_path:
        return None

    target_w = max(1, int(width))
    target_h = max(10, int(height))
    cache_key = (str(img_path), target_w, target_h)
    cached = _PORTRAIT_FIT_CACHE.get(cache_key)
    if cached is not None:
        return cached

    raw_surf: Optional[pygame.Surface] = None
    if os.path.exists(img_path):
        try:
            raw_surf = pygame.image.load(img_path).convert_alpha()
        except Exception as e:
            print(f"[LoadoutFactory] Warning: Gagal memuat portrait '{img_path}': {e}")

    if raw_surf is None:
        decal_mgr = get_decal_manager()
        try:
            raw_surf = decal_mgr.get_decal(img_path, size=None, use_alpha=True, smooth=True)
        except Exception:
            try:
                raw_surf = decal_mgr.get_decal(img_path, use_alpha=True, smooth=True)
            except Exception:
                raw_surf = decal_mgr.get_decal(
                    img_path,
                    size=(target_w, target_h),
                    use_alpha=True,
                    smooth=True
                )

    if raw_surf is None:
        return None

    fitted = fit_surface_to_box(raw_surf, target_w, target_h)
    _PORTRAIT_FIT_CACHE[cache_key] = fitted
    return fitted


DEFAULT_LOADOUT_UNITS = [
    "Guard",
    "Raider",
    "Vanguard",
]


def _extract_unit_point_cost(unit_data: Dict) -> int:
    """Mengambil nilai biaya deploy unit dari Stats['Point'] atau Price/Cost."""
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


# Area gambar dalam slot: (154 - 4) x (254 - 54) = 150 x 200 (Rasio 3:4)
LOADOUT_CONFIG = {
    "texts": {
        "title": "SQUAD LOADOUT",
        "subtitle": "ACTIVE STRIKE TEAM  //  {active} / 5 AGENTS DEPLOYED",
        "empty_slot_text": "EMPTY",
        "cost_unit_format": "{cost} PTS",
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


class UnitCardSlotWidget(UIWidget):
    """Kartu Agent / Unit bergaya Zenless Zone Zero (Dipakai di Loadout & Almanac Tree)."""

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
        self.pressed = False
        self.selected = False
        self.on_click = on_click

        txt_cfg = LOADOUT_CONFIG["texts"]
        self._thumb_surf: Optional[pygame.Surface] = None

        self._slot_title: Optional[UILabel] = None
        if isinstance(slot_index, int):
            self._slot_title = UILabel(
                text=f"SLOT 0{slot_index + 1}",
                font_size=10,
                text_color=ZZZ_PALETTE["text_muted"],
                is_bold=True,
                style_scope=self.style_scope
            )
            self.add(self._slot_title)

        if unit_data:
            img_path = resolve_portrait_path(unit_data)
            thumb_w = width - 4
            thumb_h = (height - 54) if self._slot_title else (height - 28)
            self._thumb_surf = get_cached_unit_image(img_path, thumb_w, thumb_h)

            tier_str = str(unit_data.get("Tier", unit_data.get("tier", "I")))
            cost_val = _extract_unit_point_cost(unit_data)
            name_str = str(unit_data.get("Name") or unit_data.get("name") or "Unit").upper()

            cost_str = txt_cfg["cost_unit_format"].format(cost=cost_val)

            self._tier_label = UILabel(
                text=tier_str,
                font_size=10,
                text_color=ZZZ_PALETTE["ink_black"],
                is_bold=True,
                style_scope=self.style_scope
            )
            self._cost_label = UILabel(
                text=cost_str,
                font_size=9,
                text_color=ZZZ_PALETTE["off_white"],
                is_bold=True,
                style_scope=self.style_scope
            )
            self._name_label = UILabel(
                text=name_str,
                font_size=11,
                text_color=ZZZ_PALETTE["off_white"],
                is_bold=True,
                style_scope=self.style_scope
            )

            self.add(self._tier_label)
            self.add(self._cost_label)
            self.add(self._name_label)
        else:
            self._empty_label = UILabel(
                text=txt_cfg["empty_slot_text"],
                font_size=13,
                text_color=ZZZ_PALETTE["text_muted"],
                is_bold=True,
                style_scope=self.style_scope
            )
            self.add(self._empty_label)

        self.reposition_children()

    def set_selected(self, selected: bool):
        self.selected = selected
        if self._slot_title:
            self._slot_title.set_color(ZZZ_PALETTE["ink_black"] if selected else ZZZ_PALETTE["text_muted"])

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def reposition_children(self):
        offset_y = 0
        if self._slot_title:
            self._slot_title.set_position(
                self.x + (self.width - self._slot_title.width) // 2,
                self.y + 5
            )
            offset_y = 22

        if self.unit_data:
            self._tier_label.set_position(self.x + 12, self.y + 6 + offset_y)
            self._cost_label.set_position(self.x + self.width - self._cost_label.width - 11, self.y + 7 + offset_y)
            self._name_label.set_position(
                self.x + (self.width - self._name_label.width) // 2,
                self.y + self.height - 23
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
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                if self.rect.collidepoint(event.pos):
                    if self.on_click and self.unit_data:
                        self.on_click(self.unit_data)
                    return True
        return False

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height
        radius = 10

        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 3, w, h), border_radius=radius)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (x, y, w, h), border_radius=radius)

        if self._slot_title:
            header_bg = ZZZ_PALETTE["volt_lime"] if self.selected else ZZZ_PALETTE["asphalt_dark"]
            pygame.draw.rect(surface, header_bg, (x + 1, y + 1, w - 2, 22), border_top_left_radius=9, border_top_right_radius=9)
            pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 1, y + 23), (x + w - 1, y + 23), 2)

        if self.unit_data:
            img_y = y + 24 if self._slot_title else y + 3
            img_h = (h - 54) if self._slot_title else (h - 28)

            # Latar belakang matte di balik portrait fit agar letterbox/pillarbox menyatu rapi
            pygame.draw.rect(surface, (26, 29, 36), (x + 2, img_y, w - 4, img_h))
            if self._thumb_surf:
                surface.blit(self._thumb_surf, (x + 2, img_y))

            badge_y = img_y + 4
            tier_rect = pygame.Rect(x + 5, badge_y, 26, 17)
            draw_skew_tag(surface, tier_rect, ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=4)

            cost_val = _extract_unit_point_cost(self.unit_data)
            if cost_val > 0:
                cost_w = self._cost_label.width + 12
                pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + w - cost_w - 5, badge_y, cost_w, 17), border_radius=5)
                pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (x + w - cost_w - 5, badge_y, cost_w, 17), width=1, border_radius=5)

            pygame.draw.rect(
                surface,
                ZZZ_PALETTE["asphalt_dark"],
                (x + 1, y + h - 29, w - 2, 28),
                border_bottom_left_radius=9,
                border_bottom_right_radius=9
            )
            pygame.draw.line(surface, ZZZ_PALETTE["border_rim"], (x + 1, y + h - 29), (x + w - 1, y + h - 29), 1)

            bar_col = ZZZ_PALETTE["volt_lime"] if (self.hovered or self.selected) else ZZZ_PALETTE["street_orange"]
            pygame.draw.rect(surface, bar_col, (x + 10, y + h - 3, w - 20, 3), border_radius=2)

            border_color = ZZZ_PALETTE["volt_lime"] if (self.hovered or self.selected) else ZZZ_PALETTE["border_rim"]
            pygame.draw.rect(surface, border_color, (x, y, w, h), width=2, border_radius=radius)
        else:
            border_color = ZZZ_PALETTE["volt_lime"] if self.hovered else ZZZ_PALETTE["border_rim"]
            pygame.draw.rect(surface, border_color, (x, y, w, h), width=2, border_radius=radius)


class LoadoutPanelWidget(UIWidget):
    """Panel Modal Loadout Utama bergaya ZZZ Strike Squad Deck."""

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
        self.selected_slot_index = 0
        self._slot_widgets: List[UnitCardSlotWidget] = []

        active_count = sum(1 for u in self.slots_data if isinstance(u, dict))
        total_cost = sum(
            _extract_unit_point_cost(u)
            for u in self.slots_data
            if isinstance(u, dict)
        )

        self._title = UILabel(
            text=txt_cfg["title"],
            font_size=17,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        sub_prefix = txt_cfg["subtitle"].format(active=active_count)
        self._subtitle = UILabel(
            text=f"{sub_prefix}  //  TOTAL: {total_cost} PTS",
            font_size=10,
            text_color=ZZZ_PALETTE["volt_lime"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._btn_preset = TacticalButton(
            text=txt_cfg["presets"][self.current_preset_index],
            width=self.cfg["preset_btn_width"],
            height=self.cfg["preset_btn_height"],
            on_click=self._on_cycle_preset,
            style_scope=self.style_scope
        )

        self._footer_info = UILabel(
            text="",
            font_size=11,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self.add(self._title)
        self.add(self._subtitle)
        self.add(self._btn_preset)
        self.add(self._footer_info)

        self._build_slots()
        self._select_slot(0)
        self.reposition_children()

    def _on_cycle_preset(self, event):
        presets = self.cfg["texts"]["presets"]
        self.current_preset_index = (self.current_preset_index + 1) % len(presets)
        new_preset_name = presets[self.current_preset_index]
        self._btn_preset._label.set_text(new_preset_name)
        self._btn_preset.reposition_children()

    def _select_slot(self, idx: int):
        self.selected_slot_index = idx
        for i, w in enumerate(self._slot_widgets):
            w.set_selected(i == idx)

        unit = self.slots_data[idx] if idx < len(self.slots_data) else None
        if isinstance(unit, dict):
            u_name = unit.get("Name") or unit.get("name") or "Unknown"
            u_class = unit.get("sub_domain", "Combat Unit")
            u_tier = unit.get("Tier", "I")
            u_pts = _extract_unit_point_cost(unit)
            self._footer_info.set_text(
                f"ACTIVE 0{idx + 1}  //  {str(u_name).upper()}   |   CLASS: {str(u_class).upper()}   |   TIER {u_tier}   |   {u_pts} PTS"
            )
        else:
            self._footer_info.set_text(f"ACTIVE 0{idx + 1}  //  EMPTY SLOT")

    def _build_slots(self):
        self._slot_widgets.clear()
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
                on_click=lambda u, i=idx: self._select_slot(i),
                style_scope=self.style_scope
            )
            slot_card.set_position(start_x + idx * spacing_x, start_y)
            self._slot_widgets.append(slot_card)
            self.add(slot_card)

    def reposition_children(self):
        self._title.set_position(self.x + 24, self.y + 12)
        self._subtitle.set_position(self.x + 24, self.y + 38)
        self._btn_preset.set_position(self.x + self.width - self.cfg["preset_btn_offset_right"], self.y + 15)
        self._footer_info.set_position(self.x + 30, self.y + self.height - 32)

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        draw_zzz_box(surface, self.rect, bg_color=ZZZ_PALETTE["asphalt_panel"], border_color=ZZZ_PALETTE["border_rim"], shadow_offset=5, border_radius=14)

        header_rect = pygame.Rect(x + 2, y + 2, w - 4, 58)
        draw_diagonal_stripes(surface, header_rect, ZZZ_PALETTE["card_surface"], (25, 27, 34), stripe_w=8, gap=8, border_radius=12)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 60), (x + w - 2, y + 60), 2)

        tray_rect = pygame.Rect(x + 18, y + 72, w - 36, h - 136)
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], tray_rect, border_radius=12)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], tray_rect, width=1, border_radius=12)

        footer_rect = pygame.Rect(x + 18, y + h - 40, w - 36, 28)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], footer_rect, border_radius=8)
        pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"], (x + 18, y + h - 40, 6, 28), border_top_left_radius=8, border_bottom_left_radius=8)


class LoadoutFactory:
    """Factory khusus untuk mengelola Halaman Loadout (5 Slot Total)."""

    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def _resolve_unit_by_name(self, unit_name: str) -> Optional[Dict]:
        try:
            res = UnitConstruct(unit_name)
            if isinstance(res, dict):
                return dict(res)
        except Exception as e:
            print(f"[LoadoutFactory] Warning: Gagal me-resolve UnitConstruct('{unit_name}'): {e}")
        return None

    def get_player_loadout_from_db(self) -> List[Optional[Dict]]:
        final_slots: List[Optional[Dict]] = []

        # 1. Cek jika player memiliki daftar Loadout tersimpan di DB
        try:
            loadout_rows = read_db("player", sub_domain="Loadout")
            if isinstance(loadout_rows, list) and loadout_rows:
                first_row = loadout_rows[0]
                saved_units = first_row.get("Units") or first_row.get("units") or first_row.get("Slots")
                if isinstance(saved_units, list):
                    for u_ref in saved_units[:5]:
                        if u_ref is None:
                            final_slots.append(None)
                        else:
                            resolved = UnitConstruct(u_ref)
                            final_slots.append(dict(resolved) if isinstance(resolved, dict) else None)
                    while len(final_slots) < 5:
                        final_slots.append(None)
                    return final_slots
        except Exception:
            pass

        # 2. Ambil dari unit yang tersedia di tabel Units database (Warrior, Marksman, Support, dst.)
        try:
            all_units = read_db("units")
            if isinstance(all_units, list) and all_units:
                for u_row in all_units[:5]:
                    u_name = u_row.get("Name") or u_row.get("name")
                    constructed = UnitConstruct(u_name) if u_name else u_row
                    final_slots.append(dict(constructed) if isinstance(constructed, dict) else None)
                while len(final_slots) < 5:
                    final_slots.append(None)
                return final_slots
        except Exception:
            pass

        # 3. Fallback default jika tabel Units masih kosong
        for unit_name in DEFAULT_LOADOUT_UNITS[:5]:
            final_slots.append(self._resolve_unit_by_name(unit_name))
        while len(final_slots) < 5:
            final_slots.append(None)
        return final_slots

    def create_loadout_page(self) -> UIWidget:
        slots_data = self.get_player_loadout_from_db()
        return LoadoutPanelWidget(
            slots_data=slots_data,
            width=LOADOUT_CONFIG["modal_width"],
            height=LOADOUT_CONFIG["modal_height"],
            style_scope=self.factory.style_scope
        )