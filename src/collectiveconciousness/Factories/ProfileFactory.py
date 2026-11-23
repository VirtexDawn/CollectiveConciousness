import pygame
from typing import Callable, Optional, Dict, List, Any
from .UIFactory import (
    UIFactory,
    UIAssetCache,
    UIWidget,
    TDSInteractiveWidget,
    TDSModalPanel,
    TDSScrollContainer,
    UILabel,
    TacticalButton,
    CurrencyCostRowWidget,
    TDS_PALETTE,
    UI_PRESETS,
    draw_tds_box,
    draw_tds_badge,
)
from ..Database.Database import (
    MAX_SAVE_SLOTS,
    list_save_slots,
    get_active_save_slot,
    create_save_slot,
    rename_save_slot,
    select_save_slot,
    delete_save_slot,
    subscribe_data_change,
)


class SaveSlotCardWidget(UIWidget):
    """
    Kartu satu Save Slot pada ProfileFactory:
    - Badge Nomor Slot (01..10) + Indikator ACTIVE.
    - Inline Name Input (klik RENAME atau klik kotak nama untuk ubah nama & langsung simpan ke DB).
    - Ringkasan DateOfCreation, Campaign Stage, Wins, dan Currencies (BP / DM / CASH).
    - Kontrol SELECT, RENAME/SAVE, dan DELETE.
    """

    MAX_NAME_LEN = 28

    def __init__(
        self,
        slot_data: Dict[str, Any],
        can_delete: bool = False,
        width: int = UI_PRESETS["profile"]["slot_card_width"],
        height: int = UI_PRESETS["profile"]["slot_card_height"],
        on_select: Optional[Callable[[int], None]] = None,
        on_rename: Optional[Callable[[int, str], None]] = None,
        on_delete: Optional[Callable[[int], None]] = None,
        on_request_edit: Optional[Callable[[int], None]] = None,
        sfx_mgr=None,
        style_scope: Optional[dict] = None,
    ):
        super().__init__(width=width, height=height)
        self.slot_data = slot_data
        self.slot_index: int = int(slot_data.get("slot_index", 1))
        self.is_active: bool = bool(slot_data.get("is_active", False))
        self.can_delete: bool = can_delete
        self.on_select = on_select
        self.on_rename = on_rename
        self.on_delete = on_delete
        self.on_request_edit = on_request_edit
        self.sfx_mgr = sfx_mgr
        self.style_scope = style_scope or {}

        self.is_editing: bool = False
        self._draft_name: str = str(slot_data.get("Name", f"Save Slot {self.slot_index}"))
        self._cursor_pos: int = len(self._draft_name)
        self._cursor_timer: float = 0.0
        self._cursor_visible: bool = True
        self._hovered_card: bool = False

        # Sub-widgets
        self._badge_lbl = UILabel(
            f"{self.slot_index:02d}",
            font_size=18,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope,
        )
        self.add(self._badge_lbl)

        self._status_lbl = UILabel(
            "ACTIVE" if self.is_active else "STANDBY",
            font_size=10,
            text_color=TDS_PALETTE["off_white"] if self.is_active else TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=self.style_scope,
        )
        self.add(self._status_lbl)

        self._name_lbl = UILabel(
            self._draft_name,
            font_size=17,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope,
        )
        self.add(self._name_lbl)

        self._edit_hint_lbl = UILabel(
            "ENTER TO SAVE  •  ESC CANCEL",
            font_size=10,
            text_color=TDS_PALETTE["tds_cyan"],
            is_bold=True,
            style_scope=self.style_scope,
        )
        self._edit_hint_lbl.visible = False
        self.add(self._edit_hint_lbl)

        self._meta_lbl = UILabel(
            self._build_meta_text(slot_data),
            font_size=12,
            text_color=TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=self.style_scope,
        )
        self.add(self._meta_lbl)

        currencies = slot_data.get("Currencies") if isinstance(slot_data.get("Currencies"), dict) else {}
        self._currency_row = CurrencyCostRowWidget(
            amounts={
                "Blueprint": int(currencies.get("Blueprint", 0)),
                "Diamond": int(currencies.get("Diamond", 0)),
                "Cash": int(currencies.get("Cash", 0)),
            },
            icon_size=15,
            font_size=13,
            text_color=TDS_PALETTE["off_white"],
            item_spacing=14,
            show_zero=True,
            empty_text="",
            style_scope=self.style_scope,
        )
        self.add(self._currency_row)

        # Action Buttons
        self._btn_select = TacticalButton(
            text="ACTIVE" if self.is_active else "SELECT",
            width=102,
            height=34,
            is_green=self.is_active,
            is_blue=not self.is_active,
            on_click=self._handle_select_click,
            style_scope=self.style_scope,
        )
        self.add(self._btn_select)

        self._btn_rename = TacticalButton(
            text="RENAME",
            width=96,
            height=34,
            is_blue=False,
            on_click=self._handle_rename_button_click,
            style_scope=self.style_scope,
        )
        self.add(self._btn_rename)

        self._btn_delete: Optional[TacticalButton] = None
        if self.can_delete:
            self._btn_delete = TacticalButton(
                text="DEL",
                width=58,
                height=34,
                is_red=True,
                on_click=self._handle_delete_click,
                style_scope=self.style_scope,
            )
            self.add(self._btn_delete)

        self.reposition_children()

    def _build_meta_text(self, data: Dict[str, Any]) -> str:
        created = str(data.get("DateOfCreation") or "00/00/0000")
        prog = data.get("Progression") if isinstance(data.get("Progression"), dict) else {}
        stats = data.get("Statistics") if isinstance(data.get("Statistics"), dict) else {}
        camp_list = prog.get("Campaign") if isinstance(prog.get("Campaign"), list) else [0]
        almanac_list = prog.get("Almanac") if isinstance(prog.get("Almanac"), list) else []
        wins = int(stats.get("TotalWin", 0))
        kills = int(stats.get("TotalKill", 0))
        return f"CREATED {created}   •   STAGES {len(camp_list)}   •   UNITS {len(almanac_list)}   •   WINS {wins}   •   KILLS {kills}"

    def _get_name_box_rect(self) -> pygame.Rect:
        right_btns_w = 102 + 8 + 96 + ((8 + 58) if self._btn_delete else 0) + 22
        box_x = self.x + 86
        box_w = max(220, self.width - 86 - right_btns_w - 14)
        return pygame.Rect(box_x, self.y + 12, box_w, 34)

    def sync_from_data(self, new_data: Dict[str, Any], can_delete: Optional[bool] = None):
        self.slot_data = new_data
        self.is_active = bool(new_data.get("is_active", False))
        if can_delete is not None:
            self.can_delete = can_delete

        if not self.is_editing:
            self._draft_name = str(new_data.get("Name", f"Save Slot {self.slot_index}"))
            self._cursor_pos = len(self._draft_name)
            self._name_lbl.set_text(self._draft_name)

        self._status_lbl.set_text("ACTIVE" if self.is_active else "STANDBY")
        self._status_lbl.set_color(TDS_PALETTE["off_white"] if self.is_active else TDS_PALETTE["text_muted"])
        self._meta_lbl.set_text(self._build_meta_text(new_data))

        currencies = new_data.get("Currencies") if isinstance(new_data.get("Currencies"), dict) else {}
        self._currency_row.set_amounts({
            "Blueprint": int(currencies.get("Blueprint", 0)),
            "Diamond": int(currencies.get("Diamond", 0)),
            "Cash": int(currencies.get("Cash", 0)),
        })

        self._btn_select.set_text("ACTIVE" if self.is_active else "SELECT")
        if self.is_active:
            self._btn_select.normal_bg = TDS_PALETTE["tds_green"]
            self._btn_select.hover_bg = TDS_PALETTE["tds_green_hover"]
            self._btn_select.press_bg = TDS_PALETTE["tds_green_press"]
            self._btn_select.normal_border = TDS_PALETTE["tds_green_hover"]
        else:
            self._btn_select.normal_bg = TDS_PALETTE["tds_blue"]
            self._btn_select.hover_bg = TDS_PALETTE["tds_blue_hover"]
            self._btn_select.press_bg = TDS_PALETTE["tds_blue_press"]
            self._btn_select.normal_border = TDS_PALETTE["tds_cyan"]

        self.reposition_children()

    def begin_rename(self):
        if self.is_editing:
            return
        self.is_editing = True
        self._draft_name = str(self.slot_data.get("Name", f"Save Slot {self.slot_index}"))
        self._cursor_pos = len(self._draft_name)
        self._cursor_timer = 0.0
        self._cursor_visible = True
        self._name_lbl.set_text(self._draft_name)
        self._edit_hint_lbl.visible = True
        self._btn_rename.set_text("SAVE")
        self._btn_rename.normal_bg = TDS_PALETTE["tds_green"]
        self._btn_rename.hover_bg = TDS_PALETTE["tds_green_hover"]
        self._btn_rename.press_bg = TDS_PALETTE["tds_green_press"]
        self._btn_rename.normal_border = TDS_PALETTE["tds_green_hover"]
        try:
            pygame.key.start_text_input()
        except Exception:
            pass
        self.reposition_children()

    def commit_rename(self):
        if not self.is_editing:
            return
        self.is_editing = False
        self._edit_hint_lbl.visible = False
        self._btn_rename.set_text("RENAME")
        self._btn_rename.normal_bg = TDS_PALETTE["card_surface"]
        self._btn_rename.hover_bg = TDS_PALETTE["tds_blue"]
        self._btn_rename.press_bg = TDS_PALETTE["tds_blue_press"]
        self._btn_rename.normal_border = TDS_PALETTE["border_rim"]
        try:
            pygame.key.stop_text_input()
        except Exception:
            pass

        final_name = self._draft_name.strip()
        if not final_name:
            final_name = str(self.slot_data.get("Name") or f"Save Slot {self.slot_index}")
        self._draft_name = final_name
        self._name_lbl.set_text(final_name)
        self.reposition_children()

        if self.on_rename:
            self.on_rename(self.slot_index, final_name)

    def cancel_rename(self):
        if not self.is_editing:
            return
        self.is_editing = False
        self._edit_hint_lbl.visible = False
        self._btn_rename.set_text("RENAME")
        self._btn_rename.normal_bg = TDS_PALETTE["card_surface"]
        self._btn_rename.hover_bg = TDS_PALETTE["tds_blue"]
        self._btn_rename.press_bg = TDS_PALETTE["tds_blue_press"]
        self._btn_rename.normal_border = TDS_PALETTE["border_rim"]
        try:
            pygame.key.stop_text_input()
        except Exception:
            pass
        self._draft_name = str(self.slot_data.get("Name") or f"Save Slot {self.slot_index}")
        self._name_lbl.set_text(self._draft_name)
        self.reposition_children()

    def _handle_select_click(self, _event=None):
        if self.is_editing:
            self.commit_rename()
        if self.sfx_mgr:
            self.sfx_mgr.play("UIClick")
        if self.on_select:
            self.on_select(self.slot_index)

    def _handle_rename_button_click(self, _event=None):
        if self.sfx_mgr:
            self.sfx_mgr.play("UIClick")
        if self.is_editing:
            self.commit_rename()
        elif self.on_request_edit:
            self.on_request_edit(self.slot_index)
        else:
            self.begin_rename()

    def _handle_delete_click(self, _event=None):
        if self.is_editing:
            self.cancel_rename()
        if self.sfx_mgr:
            self.sfx_mgr.play("UIClick")
        if self.on_delete:
            self.on_delete(self.slot_index)

    def reposition_children(self):
        # Left Badge Column
        badge_box_x = self.x + 14
        badge_box_w = 58
        self._badge_lbl.set_position(
            badge_box_x + (badge_box_w - self._badge_lbl.width) // 2,
            self.y + 24,
        )
        self._status_lbl.set_position(
            badge_box_x + (badge_box_w - self._status_lbl.width) // 2,
            self.y + self.height - 28,
        )

        # Name Box & Hint
        name_box = self._get_name_box_rect()
        self._name_lbl.set_position(
            name_box.x + 12,
            name_box.y + (name_box.height - self._name_lbl.height) // 2,
        )
        self._edit_hint_lbl.set_position(
            name_box.right - self._edit_hint_lbl.width - 10,
            name_box.y + (name_box.height - self._edit_hint_lbl.height) // 2,
        )

        # Bottom Meta & Currencies Row
        self._meta_lbl.set_position(name_box.x, self.y + 56)
        self._currency_row.set_position(name_box.x, self.y + 84)

        # Right Buttons
        right_cursor = self.x + self.width - 16
        btn_y = self.y + 12
        if self._btn_delete:
            self._btn_delete.set_position(right_cursor - self._btn_delete.width, btn_y)
            right_cursor -= (self._btn_delete.width + 8)

        self._btn_rename.set_position(right_cursor - self._btn_rename.width, btn_y)
        right_cursor -= (self._btn_rename.width + 8)

        self._btn_select.set_position(right_cursor - self._btn_select.width, btn_y)

    def update(self, dt: float):
        super().update(dt)
        if self.is_editing:
            self._cursor_timer += dt
            if self._cursor_timer >= 0.45:
                self._cursor_timer = 0.0
                self._cursor_visible = not self._cursor_visible

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        # Keyboard & Text Input saat mode Rename aktif
        if self.is_editing:
            if event.type == pygame.TEXTINPUT:
                incoming = "".join(ch for ch in event.text if ch.isprintable())
                if incoming and len(self._draft_name) < self.MAX_NAME_LEN:
                    avail = self.MAX_NAME_LEN - len(self._draft_name)
                    chunk = incoming[:avail]
                    self._draft_name = (
                        self._draft_name[:self._cursor_pos]
                        + chunk
                        + self._draft_name[self._cursor_pos:]
                    )
                    self._cursor_pos += len(chunk)
                    self._cursor_visible = True
                    self._cursor_timer = 0.0
                    self._name_lbl.set_text(self._draft_name)
                return True

            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.commit_rename()
                    return True
                if event.key == pygame.K_ESCAPE:
                    self.cancel_rename()
                    return True
                if event.key == pygame.K_BACKSPACE:
                    if self._cursor_pos > 0:
                        self._draft_name = (
                            self._draft_name[:self._cursor_pos - 1]
                            + self._draft_name[self._cursor_pos:]
                        )
                        self._cursor_pos -= 1
                        self._cursor_visible = True
                        self._cursor_timer = 0.0
                        self._name_lbl.set_text(self._draft_name)
                    return True
                if event.key == pygame.K_DELETE:
                    if self._cursor_pos < len(self._draft_name):
                        self._draft_name = (
                            self._draft_name[:self._cursor_pos]
                            + self._draft_name[self._cursor_pos + 1:]
                        )
                        self._cursor_visible = True
                        self._cursor_timer = 0.0
                        self._name_lbl.set_text(self._draft_name)
                    return True
                if event.key == pygame.K_LEFT:
                    self._cursor_pos = max(0, self._cursor_pos - 1)
                    self._cursor_visible = True
                    self._cursor_timer = 0.0
                    return True
                if event.key == pygame.K_RIGHT:
                    self._cursor_pos = min(len(self._draft_name), self._cursor_pos + 1)
                    self._cursor_visible = True
                    self._cursor_timer = 0.0
                    return True
                if event.key == pygame.K_HOME:
                    self._cursor_pos = 0
                    return True
                if event.key == pygame.K_END:
                    self._cursor_pos = len(self._draft_name)
                    return True
                return True

        # Teruskan ke child button terlebih dahulu
        if super().handle_event(event):
            return True

        if event.type == pygame.MOUSEMOTION:
            self._hovered_card = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            name_box = self._get_name_box_rect()
            if name_box.collidepoint(event.pos):
                if not self.is_editing:
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    if self.on_request_edit:
                        self.on_request_edit(self.slot_index)
                    else:
                        self.begin_rename()
                return True
            elif self.is_editing:
                # Klik di area lain pada kartu saat sedang mengetik -> simpan langsung
                self.commit_rename()
                return True

        return False

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        rad = UI_PRESETS["card"]["border_radius"]
        border_col = (
            TDS_PALETTE["tds_cyan"]
            if self.is_editing
            else (TDS_PALETTE["tds_green"] if self.is_active else (TDS_PALETTE["tds_blue"] if self._hovered_card else TDS_PALETTE["border_rim"]))
        )
        draw_tds_box(
            surface,
            self.rect,
            bg_color=TDS_PALETTE["card_surface"],
            border_color=border_col,
            shadow_offset=3,
            border_radius=rad,
        )

        # Left Slot Index Panel
        badge_rect = pygame.Rect(x + 14, y + 12, 58, h - 24)
        badge_fill = TDS_PALETTE["tds_green"] if self.is_active else TDS_PALETTE["asphalt_dark"]
        draw_tds_badge(surface, badge_rect, badge_fill, border_color=TDS_PALETTE["border_rim"], border_radius=8)

        # Inline Name Box
        name_box = self._get_name_box_rect()
        nb_bg = TDS_PALETTE["bg_deep"] if self.is_editing else TDS_PALETTE["asphalt_dark"]
        nb_border = TDS_PALETTE["tds_cyan"] if self.is_editing else TDS_PALETTE["border_rim"]
        pygame.draw.rect(surface, nb_bg, name_box, border_radius=7)
        pygame.draw.rect(surface, nb_border, name_box, width=2 if self.is_editing else 1, border_radius=7)

        # Blinking Text Caret saat Edit Nama
        if self.is_editing and self._cursor_visible:
            font = UIAssetCache.get_font(self._name_lbl.font_name, self._name_lbl.font_size, self._name_lbl.is_bold)
            prefix_w = font.size(self._draft_name[:self._cursor_pos])[0]
            caret_x = min(name_box.right - 10, self._name_lbl.x + prefix_w + 1)
            pygame.draw.line(
                surface,
                TDS_PALETTE["tds_cyan"],
                (caret_x, name_box.y + 7),
                (caret_x, name_box.bottom - 7),
                2,
            )


class AddSaveSlotCardWidget(TDSInteractiveWidget):
    """Kartu Tombol [+] Dinamis untuk menambahkan Save Slot baru (hingga maksimal 10 slot)."""

    def __init__(
        self,
        current_count: int,
        max_slots: int = MAX_SAVE_SLOTS,
        width: int = UI_PRESETS["profile"]["slot_card_width"],
        height: int = 84,
        on_create_slot: Optional[Callable] = None,
        style_scope: Optional[dict] = None,
    ):
        super().__init__(width=width, height=height, on_click=on_create_slot)
        self.current_count = current_count
        self.max_slots = max_slots
        remaining = max(0, max_slots - current_count)

        self._plus_lbl = UILabel(
            "+",
            font_size=28,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._title_lbl = UILabel(
            "CREATE NEW SAVE SLOT",
            font_size=16,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._sub_lbl = UILabel(
            f"INITIALIZE FROM SAVETEMPLATE  •  {remaining} SLOT{'S' if remaining != 1 else ''} AVAILABLE",
            font_size=12,
            text_color=TDS_PALETTE["tds_cyan"],
            is_bold=True,
            style_scope=style_scope,
        )
        self.add(self._plus_lbl)
        self.add(self._title_lbl)
        self.add(self._sub_lbl)
        self.reposition_children()

    def reposition_children(self):
        plus_box = pygame.Rect(self.x + 14, self.y + 12, 58, self.height - 24)
        self._plus_lbl.set_position(
            plus_box.x + (plus_box.width - self._plus_lbl.width) // 2,
            plus_box.y + (plus_box.height - self._plus_lbl.height) // 2 - 2,
        )
        self._title_lbl.set_position(self.x + 88, self.y + 18)
        self._sub_lbl.set_position(self.x + 88, self.y + 46)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        rad = UI_PRESETS["card"]["border_radius"]
        bg = TDS_PALETTE["card_hover"] if self.hovered else TDS_PALETTE["asphalt_dark"]
        border = TDS_PALETTE["tds_cyan"] if self.hovered else TDS_PALETTE["tds_blue"]
        draw_tds_box(
            surface,
            self.rect,
            bg_color=bg,
            border_color=border,
            shadow_offset=3,
            border_radius=rad,
        )

        plus_box = pygame.Rect(x + 14, y + 12, 58, h - 24)
        plus_bg = TDS_PALETTE["tds_green"] if self.hovered else TDS_PALETTE["tds_blue"]
        draw_tds_badge(surface, plus_box, plus_bg, border_color=TDS_PALETTE["off_white"], border_radius=8)


class TDSProfilePageWidget(TDSModalPanel):
    """
    Halaman Profile Commander & Dynamic Save Slots (1..10 Slots):
    - Terhubung langsung dengan `RealtimeDataEditor` agar setiap perubahan slot, nama,
      atau currency langsung menyinkronkan SQLite, Cache RAM, dan UI yang tampil.
    """

    def __init__(
        self,
        sfx_mgr=None,
        style_scope: Optional[dict] = None,
        on_slot_changed: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        cfg = UI_PRESETS["profile"]
        modal_w = cfg["modal_width"]
        modal_h = cfg["modal_height"]
        slots = list_save_slots()

        super().__init__(
            width=modal_w,
            height=modal_h,
            title="COMMANDER PROFILE // SAVE SLOTS",
            subtitle="SELECT, CREATE (+), OR RENAME SAVE SLOTS IN REALTIME",
            badge_text=f"{len(slots)} / {MAX_SAVE_SLOTS} SLOTS",
            badge_bg=TDS_PALETTE["tds_blue"],
            header_height=62,
            style_scope=style_scope,
        )
        self.sfx_mgr = sfx_mgr
        self.on_slot_changed = on_slot_changed
        self.slot_cards: Dict[int, SaveSlotCardWidget] = {}

        # Active Save Banner Strip
        active_slot = get_active_save_slot()
        self._active_badge_lbl = UILabel(
            f"ACTIVE // SLOT {active_slot.get('slot_index', 1):02d}",
            font_size=11,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._active_name_lbl = UILabel(
            str(active_slot.get("Name", "Save Slot 1")).upper(),
            font_size=17,
            text_color=TDS_PALETTE["off_white"],
            is_bold=True,
            style_scope=style_scope,
        )
        self._active_date_lbl = UILabel(
            f"CREATED: {active_slot.get('DateOfCreation', '00/00/0000')}",
            font_size=11,
            text_color=TDS_PALETTE["text_muted"],
            is_bold=True,
            style_scope=style_scope,
        )

        currencies = active_slot.get("Currencies") if isinstance(active_slot.get("Currencies"), dict) else {}
        self._active_currency_row = CurrencyCostRowWidget(
            amounts={
                "Blueprint": int(currencies.get("Blueprint", 0)),
                "Diamond": int(currencies.get("Diamond", 0)),
                "Cash": int(currencies.get("Cash", 0)),
            },
            icon_size=18,
            font_size=15,
            text_color=TDS_PALETTE["off_white"],
            item_spacing=18,
            show_zero=True,
            empty_text="",
            style_scope=style_scope,
        )

        self.add(self._active_badge_lbl)
        self.add(self._active_name_lbl)
        self.add(self._active_date_lbl)
        self.add(self._active_currency_row)

        # Scrollable Save Slots Container
        self._scroll_box = TDSScrollContainer(
            width=modal_w - 48,
            height=modal_h - 178,
            axis="vertical",
            scroll_speed=cfg["scroll_speed"],
            show_scrollbar=True,
        )
        self.add(self._scroll_box)

        self._rebuild_slot_list()
        self.reposition_children()

        # Subscribe ke RealtimeDataEditor agar UI Profile selalu sinkron
        subscribe_data_change(self._on_realtime_data_event, observer_id="profile_factory_page")

    def _get_banner_rect(self) -> pygame.Rect:
        return pygame.Rect(self.x + 24, self.y + 74, self.width - 48, 76)

    def _refresh_active_banner(self):
        active_slot = get_active_save_slot()
        idx = int(active_slot.get("slot_index", 1))
        self._active_badge_lbl.set_text(f"ACTIVE // SLOT {idx:02d}")
        self._active_name_lbl.set_text(str(active_slot.get("Name", f"Save Slot {idx}")).upper())
        self._active_date_lbl.set_text(f"CREATED: {active_slot.get('DateOfCreation', '00/00/0000')}")
        currencies = active_slot.get("Currencies") if isinstance(active_slot.get("Currencies"), dict) else {}
        self._active_currency_row.set_amounts({
            "Blueprint": int(currencies.get("Blueprint", 0)),
            "Diamond": int(currencies.get("Diamond", 0)),
            "Cash": int(currencies.get("Cash", 0)),
        })
        self.reposition_children()

    def _rebuild_slot_list(self, auto_edit_slot_index: Optional[int] = None):
        self._scroll_box.clear()
        self.slot_cards.clear()

        cfg = UI_PRESETS["profile"]
        card_w = cfg["slot_card_width"]
        card_h = cfg["slot_card_height"]
        gap = cfg["slot_spacing"]

        slots = list_save_slots()
        can_delete = len(slots) > 1
        self.set_badge_text(f"{len(slots)} / {MAX_SAVE_SLOTS} SLOTS")

        cursor_y = 4
        for slot in slots:
            s_idx = int(slot["slot_index"])
            card = SaveSlotCardWidget(
                slot_data=slot,
                can_delete=can_delete,
                width=card_w,
                height=card_h,
                on_select=self._on_select_slot,
                on_rename=self._on_rename_slot,
                on_delete=self._on_delete_slot,
                on_request_edit=self._on_request_edit_slot,
                sfx_mgr=self.sfx_mgr,
                style_scope=self.style_scope,
            )
            self._scroll_box.add_item(card, rel_x=4, rel_y=cursor_y)
            self.slot_cards[s_idx] = card
            cursor_y += card_h + gap

        if len(slots) < MAX_SAVE_SLOTS:
            add_card = AddSaveSlotCardWidget(
                current_count=len(slots),
                max_slots=MAX_SAVE_SLOTS,
                width=card_w,
                height=84,
                on_create_slot=self._on_create_slot,
                style_scope=self.style_scope,
            )
            self._scroll_box.add_item(add_card, rel_x=4, rel_y=cursor_y)
            cursor_y += 84 + gap

        self._scroll_box.set_content_size(cursor_y + 6)
        self._refresh_active_banner()

        if auto_edit_slot_index is not None and auto_edit_slot_index in self.slot_cards:
            self._scroll_box.scroll_offset = self._scroll_box.max_scroll
            self._scroll_box.reposition_children()
            self.slot_cards[auto_edit_slot_index].begin_rename()

    def _commit_any_open_rename(self, except_slot_index: Optional[int] = None):
        for s_idx, card in list(self.slot_cards.items()):
            if card.is_editing and s_idx != except_slot_index:
                card.commit_rename()

    def _on_request_edit_slot(self, slot_index: int):
        self._commit_any_open_rename(except_slot_index=slot_index)
        card = self.slot_cards.get(slot_index)
        if card:
            card.begin_rename()

    def _on_create_slot(self, _event=None):
        self._commit_any_open_rename()
        if self.sfx_mgr:
            self.sfx_mgr.play("UIClick")
        created = create_save_slot(auto_select=True)
        if created is not None:
            new_idx = int(created["slot_index"])
            self._rebuild_slot_list(auto_edit_slot_index=new_idx)
            if self.on_slot_changed:
                self.on_slot_changed(created)

    def _on_select_slot(self, slot_index: int):
        self._commit_any_open_rename()
        if select_save_slot(slot_index):
            if self.on_slot_changed:
                self.on_slot_changed(get_active_save_slot())

    def _on_rename_slot(self, slot_index: int, new_name: str):
        rename_save_slot(slot_index, new_name)

    def _on_delete_slot(self, slot_index: int):
        self._commit_any_open_rename()
        if delete_save_slot(slot_index):
            self._rebuild_slot_list()
            if self.on_slot_changed:
                self.on_slot_changed(get_active_save_slot())

    def _on_realtime_data_event(self, payload: Dict[str, Any]):
        evt = payload.get("event")
        if evt in ("save_slot_created", "save_slot_deleted"):
            # Jika event dipicu dari luar ProfileFactory, segarkan daftar slot
            expected_count = len(list_save_slots())
            if len(self.slot_cards) != expected_count:
                self._rebuild_slot_list()
            else:
                self._refresh_active_banner()
            return

        slots = list_save_slots()
        can_del = len(slots) > 1
        for slot in slots:
            s_idx = int(slot["slot_index"])
            card = self.slot_cards.get(s_idx)
            if card is not None:
                card.sync_from_data(slot, can_delete=can_del)
        self._refresh_active_banner()

    def reposition_children(self):
        super().reposition_children()
        if not hasattr(self, "_scroll_box"):
            return
        banner = self._get_banner_rect()
        self._active_badge_lbl.set_position(banner.x + 24, banner.y + 14)
        self._active_name_lbl.set_position(banner.x + 168, banner.y + 12)
        self._active_date_lbl.set_position(banner.x + 168, banner.y + 42)
        self._active_currency_row.set_position(
            banner.right - self._active_currency_row.width - 20,
            banner.y + (banner.height - self._active_currency_row.height) // 2,
        )
        self._scroll_box.set_position(self.x + 24, self.y + 162)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        # Jika user klik di luar kartu slot yang sedang di-rename, commit nama secara otomatis
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for card in list(self.slot_cards.values()):
                if card.is_editing and not card.rect.collidepoint(event.pos):
                    card.commit_rename()

        return super().handle_event(event)

    def do_render(self, surface: pygame.Surface):
        super().do_render(surface)
        banner = self._get_banner_rect()
        draw_tds_box(
            surface,
            banner,
            bg_color=TDS_PALETTE["asphalt_dark"],
            border_color=TDS_PALETTE["tds_blue"],
            shadow_offset=2,
            border_radius=10,
        )
        pill_w = self._active_badge_lbl.width + 20
        draw_tds_badge(
            surface,
            pygame.Rect(banner.x + 14, banner.y + 10, pill_w, 24),
            TDS_PALETTE["tds_green"],
            border_color=TDS_PALETTE["off_white"],
            border_radius=6,
        )


class ProfileFactory:
    """Factory Halaman Profile Commander & Dynamic Save Slots (1..10)."""

    def __init__(
        self,
        ui_factory: UIFactory,
        on_slot_changed: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        self.factory = ui_factory
        self.on_slot_changed = on_slot_changed
        self.avatar_path: Optional[str] = None

    def create_profile_page(self) -> UIWidget:
        return TDSProfilePageWidget(
            sfx_mgr=self.factory.sfx_mgr,
            style_scope=self.factory.style_scope,
            on_slot_changed=self.on_slot_changed,
        )