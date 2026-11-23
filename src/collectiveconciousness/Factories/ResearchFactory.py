import os
import pygame
from typing import Optional, Dict, List, Tuple, Callable, Any
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    TDSInteractiveWidget,
    TDSModalPanel,
    TDSScrollContainer,
    TDS_PALETTE,
    UI_PRESETS,
    draw_tds_badge,
    resolve_portrait_path,
)
from ..Database.PortraitMapper import get_portrait_mapper
from ..Database.Database import read_db, UnitConstruct

_PORTRAIT_FILL_CACHE: Dict[Tuple[str, int, int, int], pygame.Surface] = {}


def calc_3x4_portrait_size(target_width: int, padding_x: int = 12) -> Tuple[int, int]:
    """Menghitung dimensi portrait dengan rasio presisi 3:4 (lebar : tinggi = 3 : 4)."""
    avail_w = max(3, int(target_width) - padding_x)
    unit = max(1, avail_w // 3)
    return unit * 3, unit * 4


def calc_3x4_card_height(card_width: int) -> int:
    """Menghitung tinggi kartu Almanac agar memuat header (30px) + portrait 3:4 + footer (44px)."""
    _, port_h = calc_3x4_portrait_size(card_width)
    return 30 + port_h + 44


def get_filled_portrait_surface(
    img_path: Optional[str],
    target_w: int,
    target_h: int,
    border_radius: int = 6,
) -> Optional[pygame.Surface]:
    """
    Memuat gambar portrait dengan metode FILL (Aspect Fill / Center-Crop):
    - Bukan Stretch: rasio asli gambar dipertahankan (skala seragam).
    - Bukan Fit: seluruh area target_w x target_h terisi penuh tanpa ruang kosong.
    """
    if not img_path or not isinstance(img_path, str) or not os.path.isfile(img_path):
        return None

    cache_key = (img_path, target_w, target_h, border_radius)
    cached = _PORTRAIT_FILL_CACHE.get(cache_key)
    if cached is not None:
        return cached

    try:
        raw_surf = pygame.image.load(img_path).convert_alpha()
    except Exception:
        return None

    src_w, src_h = raw_surf.get_size()
    if src_w <= 0 or src_h <= 0:
        return None

    scale = max(target_w / src_w, target_h / src_h)
    scaled_w = max(target_w, int(round(src_w * scale)))
    scaled_h = max(target_h, int(round(src_h * scale)))

    if (scaled_w, scaled_h) != (src_w, src_h):
        scaled_surf = pygame.transform.smoothscale(raw_surf, (scaled_w, scaled_h))
    else:
        scaled_surf = raw_surf

    crop_x = max(0, (scaled_w - target_w) // 2)
    crop_y = max(0, (scaled_h - target_h) // 2)
    crop_rect = pygame.Rect(crop_x, crop_y, target_w, target_h)

    filled_surf = pygame.Surface((target_w, target_h), pygame.SRCALPHA)
    filled_surf.blit(scaled_surf, (0, 0), area=crop_rect)

    if border_radius > 0:
        mask = pygame.Surface((target_w, target_h), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, target_w, target_h), border_radius=border_radius)
        filled_surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)

    _PORTRAIT_FILL_CACHE[cache_key] = filled_surf
    return filled_surf


ALMANAC_CONFIG = {
    "texts": {
        "title": "UNIT ALMANAC",
        "subtitle": "COMPLETE UNIT INDEX  //  CLICK ANY UNIT CARD TO OPEN RESEARCH SHOW",
    },
    "modal_width": UI_PRESETS["almanac"]["modal_width"],
    "modal_height": UI_PRESETS["almanac"]["modal_height"],
    "columns": UI_PRESETS["almanac"]["columns"],
    "card_width": UI_PRESETS["almanac"]["card_width"],
    "card_height": calc_3x4_card_height(UI_PRESETS["almanac"]["card_width"]),
    "portrait_aspect": (3, 4),
    "portrait_mode": "fill",
    "gap_x": UI_PRESETS["almanac"]["gap_x"],
    "gap_y": UI_PRESETS["almanac"]["gap_y"],
    "scroll_speed": UI_PRESETS["almanac"]["scroll_speed"],
}


class AlmanacGridCardWidget(TDSInteractiveWidget):
    """Kartu Unit Almanac bergaya Plants vs. Zombies 1 dengan Portrait 3:4 (Aspect Fill)."""

    def __init__(
        self,
        unit_data: Dict[str, Any],
        entry_index: int = 1,
        width: int = ALMANAC_CONFIG["card_width"],
        height: Optional[int] = None,
        on_click: Optional[Callable[[Dict], None]] = None,
        style_scope: Optional[dict] = None
    ):
        self.port_w, self.img_h = calc_3x4_portrait_size(width)
        min_card_h = 30 + self.img_h + 44
        resolved_height = height if (height is not None and height >= min_card_h) else min_card_h
        super().__init__(width=width, height=resolved_height, on_click=on_click)

        self.unit_data = unit_data
        self.entry_index = entry_index
        self.is_unlocked = bool(unit_data.get("Unlocked", unit_data.get("unlocked", True)))

        img_path = resolve_portrait_path(unit_data)
        self._thumb_surf = get_filled_portrait_surface(img_path, self.port_w, self.img_h, border_radius=6)

        u_name = str(unit_data.get("Name") or unit_data.get("name") or f"Unit #{entry_index}").upper()
        u_div = str(unit_data.get("sub_domain") or "UNIT").upper()

        self._num_lbl = UILabel(
            f"#{entry_index:02d}",
            font_size=11,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope
        )
        self._div_lbl = UILabel(
            u_div,
            font_size=10,
            text_color=TDS_PALETTE["tds_cyan"] if self.is_unlocked else TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=style_scope
        )
        self._name_lbl = UILabel(
            u_name,
            font_size=13,
            text_color=TDS_PALETTE["off_white"] if self.is_unlocked else TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=style_scope
        )
        self._status_lbl = UILabel(
            "INSPECT" if self.is_unlocked else "LOCKED",
            font_size=10,
            text_color=TDS_PALETTE["tds_green"] if self.is_unlocked else TDS_PALETTE["tds_red"],
            is_bold=True,
            style_scope=style_scope
        )

        for item in (self._num_lbl, self._div_lbl, self._name_lbl, self._status_lbl):
            self.add(item)
        self.reposition_children()

    def _trigger_click(self, event: pygame.event.Event):
        if self.on_click:
            self.on_click(self.unit_data)

    def _on_hover_changed(self, hovered: bool):
        self.reposition_children()

    def reposition_children(self):
        lift = -3 if self.hovered else 0
        base_y = self.y + lift
        self._num_lbl.set_position(self.x + 12, base_y + 8)
        self._div_lbl.set_position(self.x + self.width - self._div_lbl.width - 10, base_y + 8)
        self._name_lbl.set_position(
            self.x + (self.width - self._name_lbl.width) // 2,
            base_y + self.height - 40
        )
        self._status_lbl.set_position(
            self.x + (self.width - self._status_lbl.width) // 2,
            base_y + self.height - 20
        )

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        lift = -3 if self.hovered else 0
        dy = y + lift
        rad = UI_PRESETS["card"]["border_radius"]

        pygame.draw.rect(surface, TDS_PALETTE["ink_black"], (x + 2, dy + 4, w, h), border_radius=rad)
        bg = TDS_PALETTE["card_hover"] if self.hovered else TDS_PALETTE["card_surface"]
        pygame.draw.rect(surface, bg, (x, dy, w, h), border_radius=rad)

        pygame.draw.rect(
            surface,
            TDS_PALETTE["header_bg"],
            (x + 1, dy + 1, w - 2, 26),
            border_top_left_radius=rad - 1,
            border_top_right_radius=rad - 1
        )
        draw_tds_badge(surface, pygame.Rect(x + 6, dy + 4, 34, 20), TDS_PALETTE["tds_blue"], border_radius=5)

        port_x = x + (w - self.port_w) // 2
        port_y = dy + 30 + max(0, ((h - 74) - self.img_h) // 2)
        port_rect = pygame.Rect(port_x, port_y, self.port_w, self.img_h)
        pygame.draw.rect(surface, TDS_PALETTE["asphalt_dark"], port_rect, border_radius=6)

        if self._thumb_surf:
            surface.blit(self._thumb_surf, port_rect.topleft)

        if not self.is_unlocked:
            dim = pygame.Surface((port_rect.width, port_rect.height), pygame.SRCALPHA)
            pygame.draw.rect(dim, (10, 14, 20, 140), dim.get_rect(), border_radius=6)
            surface.blit(dim, port_rect.topleft)

        pygame.draw.rect(
            surface,
            TDS_PALETTE["header_bg"],
            (x + 1, dy + h - 44, w - 2, 43),
            border_bottom_left_radius=rad - 1,
            border_bottom_right_radius=rad - 1
        )
        pygame.draw.line(surface, TDS_PALETTE["border_rim"], (x + 1, dy + h - 44), (x + w - 1, dy + h - 44), 1)

        border_col = TDS_PALETTE["tds_cyan"] if self.hovered else TDS_PALETTE["border_rim"]
        pygame.draw.rect(surface, border_col, (x, dy, w, h), width=2, border_radius=rad)


class AlmanacPanelWidget(TDSModalPanel):
    """Panel Almanac bergaya Plants vs. Zombies 1 (jejer kiri ke kanan tanpa Evolution Tree)."""

    def __init__(
        self,
        units_list: List[Dict[str, Any]],
        on_unit_select: Optional[Callable[[Dict], None]] = None,
        width: int = ALMANAC_CONFIG["modal_width"],
        height: int = ALMANAC_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        self.cfg = ALMANAC_CONFIG
        self.style_scope = style_scope or {}
        self.on_unit_select = on_unit_select
        self.units_list = units_list

        unlocked_count = sum(1 for u in units_list if bool(u.get("Unlocked", u.get("unlocked", True))))
        super().__init__(
            width=width,
            height=height,
            title=self.cfg["texts"]["title"],
            subtitle=self.cfg["texts"]["subtitle"],
            badge_text=f"DISCOVERED  {unlocked_count} / {len(units_list)}",
            header_height=64,
            style_scope=style_scope
        )

        self.scroll_view = TDSScrollContainer(
            width=width - 32,
            height=height - 84,
            axis="vertical",
            scroll_speed=self.cfg["scroll_speed"],
            show_scrollbar=True
        )
        self._build_pvz_grid()
        self.add(self.scroll_view)
        self.reposition_children()

    def _build_pvz_grid(self):
        cols = self.cfg["columns"]
        card_w = self.cfg["card_width"]
        card_h = calc_3x4_card_height(card_w)
        gap_x = self.cfg["gap_x"]
        gap_y = self.cfg["gap_y"]

        grid_total_w = cols * card_w + (cols - 1) * gap_x
        start_x = max(14, (self.scroll_view.width - grid_total_w) // 2)
        start_y = 14

        if not self.units_list:
            empty_lbl = UILabel(
                "NO UNITS AVAILABLE IN ALMANAC DATABASE",
                font_size=16,
                text_color=TDS_PALETTE["text_muted"],
                is_bold=True,
                style_scope=self.style_scope
            )
            self.scroll_view.add_item(empty_lbl, rel_x=(self.scroll_view.width - empty_lbl.width) // 2, rel_y=120)
            self.scroll_view.set_content_size(240)
            return

        for idx, unit_dict in enumerate(self.units_list):
            row = idx // cols
            col = idx % cols
            card = AlmanacGridCardWidget(
                unit_data=unit_dict,
                entry_index=idx + 1,
                width=card_w,
                height=card_h,
                on_click=self.on_unit_select,
                style_scope=self.style_scope
            )
            self.scroll_view.add_item(
                card,
                rel_x=start_x + col * (card_w + gap_x),
                rel_y=start_y + row * (card_h + gap_y)
            )

        total_rows = (len(self.units_list) + cols - 1) // cols
        total_h = start_y + total_rows * card_h + max(0, total_rows - 1) * gap_y + 20
        self.scroll_view.set_content_size(total_h)

    def reposition_children(self):
        super().reposition_children()
        if hasattr(self, "scroll_view"):
            self.scroll_view.set_position(self.x + 16, self.y + 72)

    def do_render(self, surface: pygame.Surface):
        super().do_render(surface)
        tray = pygame.Rect(self.x + 14, self.y + 70, self.width - 28, self.height - 80)
        pygame.draw.rect(surface, TDS_PALETTE["asphalt_dark"], tray, border_radius=10)
        pygame.draw.rect(surface, TDS_PALETTE["border_rim"], tray, width=1, border_radius=10)


class AlmanacFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def _normalize_db_items(self, raw: Any) -> List[Dict]:
        if isinstance(raw, list):
            return [r for r in raw if isinstance(r, dict)]
        if isinstance(raw, dict):
            if "sub_domain" in raw:
                return [raw]
            out = []
            for v in raw.values():
                if isinstance(v, list):
                    out.extend(x for x in v if isinstance(x, dict))
                elif isinstance(v, dict):
                    out.append(v)
            return out
        return []

    def get_almanac_units_list(self) -> List[Dict[str, Any]]:
        """Memuat daftar unit datar berurutan dari kiri ke kanan (ala Plants vs. Zombies 1 Almanac)."""
        decal_mgr = get_portrait_mapper()
        raw_entries: List[Dict[str, Any]] = []

        try:
            raw_entries = self._normalize_db_items(read_db("research"))
        except Exception:
            raw_entries = []

        if not raw_entries:
            try:
                for u in self._normalize_db_items(read_db("units")):
                    raw_entries.append({
                        "id": u.get("id"),
                        "name": u.get("Name") or u.get("name"),
                        "sub_domain": u.get("sub_domain") or "Unit",
                        "unlocked": True,
                        "UnitID": u.get("UnitID"),
                        "Portrait": u.get("Portrait", ""),
                    })
            except Exception:
                pass

        almanac_units: List[Dict[str, Any]] = []
        seen_keys = set()

        for r in raw_entries:
            raw_name = r.get("name") or r.get("Name") or "Unit"
            unit_id = r.get("UnitID", 0)
            dedup_key = f"id_{unit_id}" if unit_id else str(raw_name).strip().lower()
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            c_data = {}
            try:
                c_data = (UnitConstruct(unit_id) if unit_id else None) or UnitConstruct(raw_name) or {}
                if not isinstance(c_data, dict):
                    c_data = {}
            except Exception:
                c_data = {}

            display_name = c_data.get("Name") or raw_name
            portrait_url = r.get("Portrait") or c_data.get("Portrait") or ""
            cat = str(r.get("sub_domain") or c_data.get("sub_domain") or "Combat").strip()

            entry_dict: Dict[str, Any] = {
                "id": r.get("id"),
                "raw_key": raw_name,
                "name": display_name,
                "Name": display_name,
                "sub_domain": cat,
                "Unlocked": bool(r.get("unlocked", r.get("Unlocked", True))),
                "UnitID": c_data.get("UnitID", unit_id),
                "Portrait": portrait_url,
                "image_path": decal_mgr.resolve_portrait_path({
                    "Name": display_name,
                    "raw_key": raw_name,
                    "Portrait": portrait_url
                }),
            }
            for k, v in c_data.items():
                if k not in entry_dict:
                    entry_dict[k] = v

            almanac_units.append(entry_dict)

        almanac_units.sort(key=lambda u: int(u.get("UnitID") or 9999))
        return almanac_units

    def create_almanac_page(self, on_unit_select: Optional[Callable[[Dict], None]] = None) -> UIWidget:
        return AlmanacPanelWidget(
            units_list=self.get_almanac_units_list(),
            on_unit_select=on_unit_select,
            style_scope=self.factory.style_scope
        )