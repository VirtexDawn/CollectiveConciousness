import pygame
from typing import Callable, Optional, Dict, List, Tuple, Any

from .UIFactory import (
    PALETTE,
    RenderCache,
    AssetCache,
    TweenEngine,
    SmoothScrollView,
    draw_modal_frame,
    draw_button,
    draw_diamond_pip,
    draw_corner_brackets,
)
from ..Database.Database import (
    MAX_SAVE_SLOTS,
    list_save_slots,
    get_active_save_slot,
    create_save_slot,
    rename_save_slot,
    select_save_slot,
    delete_save_slot,
)


class ProfileFactory:
    def __init__(
        self,
        tweens: TweenEngine,
        sfx_mgr=None,
        on_slot_changed: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self.on_slot_changed = on_slot_changed
        self._slots_cache: Optional[List[Dict[str, Any]]] = None
        self._active_cache: Optional[Dict[str, Any]] = None
        self._editing_slot: Optional[int] = None
        self._edit_buffer: str = ""
        self._editing_card_rect: Optional[pygame.Rect] = None
        self._scroll = SmoothScrollView()
        self._action_rects: List[Tuple[str, int, pygame.Rect]] = []
        self._create_rect: Optional[pygame.Rect] = None

    @property
    def is_editing(self) -> bool:
        return self._editing_slot is not None

    def invalidate_cache(self):
        self._slots_cache = None
        self._active_cache = None

    def _cancel_editing(self):
        self._editing_slot = None
        self._edit_buffer = ""
        self._editing_card_rect = None

    def _commit_editing(self, slot_idx: int):
        clean = self._edit_buffer.strip()
        self._cancel_editing()
        if clean:
            rename_save_slot(slot_idx, clean)
            self.invalidate_cache()
            active = self._get_active()
            if self.on_slot_changed and int(active.get("slot_index", -1)) == slot_idx:
                self.on_slot_changed(active)

    def _get_slots(self) -> List[Dict[str, Any]]:
        if self._slots_cache is None:
            self._slots_cache = list_save_slots()
        return self._slots_cache

    def _get_active(self) -> Dict[str, Any]:
        if self._active_cache is None:
            self._active_cache = get_active_save_slot()
        return self._active_cache

    def _build_meta_text(self, data: Dict[str, Any]) -> str:
        created = str(data.get("DateOfCreation") or "00/00/0000")
        prog = data.get("Progression") if isinstance(data.get("Progression"), dict) else {}
        stats = data.get("Statistics") if isinstance(data.get("Statistics"), dict) else {}
        camp = prog.get("Campaign") if isinstance(prog.get("Campaign"), list) else [0]
        alm = prog.get("Almanac") if isinstance(prog.get("Almanac"), list) else []
        return (
            f"CREATED {created}  •  STAGES {len(camp)}  •  UNITS {len(alm)}  •  "
            f"WINS {int(stats.get('TotalWin', 0))}  •  KILLS {int(stats.get('TotalKill', 0))}"
        )

    def _compute_modal_rect(self, bounds: Tuple[int, int], y_offset: int = 0) -> pygame.Rect:
        sw, sh = bounds
        mw = min(1000, sw - 56)
        mh = min(680, sh - 134)
        mx = (sw - mw) // 2
        my = 94 + max(2, (sh - 130 - mh) // 2) + y_offset
        return pygame.Rect(mx, my, mw, mh)

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], y_offset: int = 0):
        sw, sh = bounds
        mouse = pygame.mouse.get_pos()
        surf.blit(RenderCache.vignette(sw, sh, darkness=190), (0, 0))
        modal = self._compute_modal_rect(bounds, y_offset=y_offset)
        slots = self._get_slots()
        active = self._get_active()
        draw_modal_frame(
            surf,
            modal,
            title="COMMANDER PROFILE  //  SAVE REGISTRY",
            subtitle="SELECT, CREATE (+), OR RENAME SAVE SLOTS IN REALTIME",
            badge_text=f"{len(slots)} / {MAX_SAVE_SLOTS} SLOTS",
            badge_color=PALETTE["accent_gold"],
        )
        banner = pygame.Rect(modal.x + 18, modal.y + 66, modal.width - 36, 66)
        surf.blit(
            RenderCache.box(banner.width, banner.height, PALETTE["glass_tray"], border=PALETTE["border_gold"], border_w=1, radius=3),
            banner.topleft,
        )
        a_idx = int(active.get("slot_index", 1))
        surf.blit(RenderCache.box(134, 24, PALETTE["accent_green"], radius=2), (banner.x + 14, banner.y + 10))
        b_lbl = RenderCache.text(f"ACTIVE // SLOT {a_idx:02d}", size=11, color=PALETTE["text_primary"], bold=True)
        surf.blit(b_lbl, (banner.x + 14 + (134 - b_lbl.get_width()) // 2, banner.y + 14))
        a_name = str(active.get("Name", f"Save Slot {a_idx}")).upper()
        surf.blit(
            RenderCache.text(a_name, size=16, color=PALETTE["text_primary"], bold=True, max_width=320),
            (banner.x + 160, banner.y + 8),
        )
        surf.blit(
            RenderCache.text(f"CREATED: {active.get('DateOfCreation', '00/00/0000')}", size=11, color=PALETTE["text_muted"], bold=True),
            (banner.x + 160, banner.y + 36),
        )
        cur = active.get("Currencies") if isinstance(active.get("Currencies"), dict) else {}
        cx = banner.right - 16
        for c_key, _tag in reversed([("Blueprint", "BP"), ("Diamond", "DM"), ("Cash", "GOLD")]):
            val_s = RenderCache.text(f"{int(cur.get(c_key, 0)):,}", size=14, color=PALETTE["text_primary"], bold=True)
            cx -= max(92, val_s.get_width() + 34)
            ic = AssetCache.get_icon(c_key, 18)
            if ic:
                surf.blit(ic, (cx, banner.y + 24))
            else:
                draw_diamond_pip(surf, cx + 8, banner.y + 32, radius=6, fill=PALETTE["accent_gold"], border=PALETTE["text_primary"])
            surf.blit(val_s, (cx + 24, banner.y + 23))
            cx -= 14

        viewport = pygame.Rect(modal.x + 18, banner.bottom + 12, modal.width - 36, modal.bottom - banner.bottom - 24)
        card_w = viewport.width - 12
        card_h = 108
        gap = 10
        can_delete = len(slots) > 1
        has_add = len(slots) < MAX_SAVE_SLOTS
        total_h = len(slots) * (card_h + gap) + (84 if has_add else 6)
        self._scroll.set_metrics(viewport, total_h)
        self._action_rects.clear()
        self._create_rect = None
        self._editing_card_rect = None

        prev_clip = surf.get_clip()
        surf.set_clip(viewport)
        cursor_y = viewport.y + 2 - int(round(self._scroll.scroll_y))
        for slot in slots:
            s_idx = int(slot["slot_index"])
            is_act = bool(slot.get("is_active", False))
            is_edit = self._editing_slot == s_idx
            c_rect = pygame.Rect(viewport.x + 2, cursor_y, card_w, card_h)
            if is_edit:
                self._editing_card_rect = c_rect
            if c_rect.bottom >= viewport.top and c_rect.top <= viewport.bottom:
                surf.blit(
                    RenderCache.box(
                        card_w,
                        card_h,
                        PALETTE["card_active"] if is_act else PALETTE["card_bg"],
                        border=PALETTE["border_gold"] if is_act else PALETTE["border_subtle"],
                        border_w=2 if is_act else 1,
                        radius=3,
                    ),
                    c_rect.topleft,
                )
                if is_act:
                    draw_corner_brackets(surf, c_rect, PALETTE["accent_gold"], length=8, thickness=2)
                bx, by, bw, bh = c_rect.x + 12, c_rect.y + 12, 58, card_h - 24
                surf.blit(
                    RenderCache.box(
                        bw,
                        bh,
                        PALETTE["accent_blue"] if is_act else PALETTE["glass_tray"],
                        border=PALETTE["border_gold"] if is_act else PALETTE["border_subtle"],
                        border_w=1,
                        radius=2,
                    ),
                    (bx, by),
                )
                num_s = RenderCache.text(
                    f"{s_idx:02d}",
                    size=18,
                    color=PALETTE["ink_black"] if is_act else PALETTE["text_primary"],
                    bold=True,
                )
                st_s = RenderCache.text(
                    "ACTIVE" if is_act else "STANDBY",
                    size=9,
                    color=PALETTE["ink_black"] if is_act else PALETTE["text_muted"],
                    bold=True,
                )
                surf.blit(num_s, (bx + (bw - num_s.get_width()) // 2, by + 16))
                surf.blit(st_s, (bx + (bw - st_s.get_width()) // 2, by + bh - 20))

                rx = c_rect.right - 14
                hover_mouse = mouse if viewport.collidepoint(mouse) else (-1, -1)
                if can_delete:
                    del_r = pygame.Rect(rx - 56, c_rect.y + 12, 56, 30)
                    draw_button(surf, del_r, "DEL", hover_mouse, variant="red", font_size=11)
                    self._action_rects.append(("delete", s_idx, del_r))
                    rx -= 64

                ren_r = pygame.Rect(rx - 88, c_rect.y + 12, 88, 30)
                if is_edit:
                    draw_button(surf, ren_r, "SAVE", hover_mouse, variant="green", font_size=11)
                    self._action_rects.append(("commit_rename", s_idx, ren_r))
                else:
                    draw_button(surf, ren_r, "RENAME", hover_mouse, variant="default", font_size=11)
                    self._action_rects.append(("begin_rename", s_idx, ren_r))
                rx -= 96

                sel_r = pygame.Rect(rx - 94, c_rect.y + 12, 94, 30)
                draw_button(surf, sel_r, "ACTIVE" if is_act else "SELECT", hover_mouse, variant="green" if is_act else "blue", font_size=11)
                self._action_rects.append(("select", s_idx, sel_r))
                rx -= 104

                name_x = c_rect.x + 84
                name_w = max(140, rx - name_x)
                name_rect = pygame.Rect(name_x, c_rect.y + 12, name_w, 30)
                if is_edit:
                    surf.blit(
                        RenderCache.box(name_w, 30, PALETTE["bg_deep"], border=PALETTE["border_gold"], border_w=2, radius=2),
                        name_rect.topleft,
                    )
                    caret = "|" if (pygame.time.get_ticks() // 450) % 2 == 0 else ""
                    surf.blit(
                        RenderCache.text(self._edit_buffer + caret, size=14, color=PALETTE["text_primary"], bold=True, max_width=name_w - 18),
                        (name_x + 10, c_rect.y + 17),
                    )
                else:
                    surf.blit(
                        RenderCache.box(name_w, 30, PALETTE["glass_tray"], border=PALETTE["border_subtle"], border_w=1, radius=2),
                        name_rect.topleft,
                    )
                    slot_name = str(slot.get("Name", f"Save Slot {s_idx}"))
                    surf.blit(
                        RenderCache.text(slot_name, size=14, color=PALETTE["text_primary"], bold=True, max_width=name_w - 20),
                        (name_x + 12, c_rect.y + 17),
                    )

                surf.blit(
                    RenderCache.text(self._build_meta_text(slot), size=11, color=PALETTE["text_muted"], bold=True, max_width=card_w - 104),
                    (name_x, c_rect.y + 50),
                )
                s_cur = slot.get("Currencies") if isinstance(slot.get("Currencies"), dict) else {}
                scx = name_x
                for ck, _tg in [("Blueprint", "BP"), ("Diamond", "DM"), ("Cash", "GOLD")]:
                    ic = AssetCache.get_icon(ck, 15)
                    if ic:
                        surf.blit(ic, (scx, c_rect.y + 76))
                    else:
                        draw_diamond_pip(surf, scx + 7, c_rect.y + 83, radius=5, fill=PALETTE["accent_gold"], border=PALETTE["border_bright"])
                    surf.blit(
                        RenderCache.text(f"{int(s_cur.get(ck, 0)):,}", size=12, color=PALETTE["text_secondary"], bold=True),
                        (scx + 20, c_rect.y + 74),
                    )
                    scx += 116
            cursor_y += card_h + gap

        if has_add:
            add_rect = pygame.Rect(viewport.x + 2, cursor_y, card_w, 74)
            if add_rect.bottom >= viewport.top and add_rect.top <= viewport.bottom:
                self._create_rect = add_rect
                hov = viewport.collidepoint(mouse) and add_rect.collidepoint(mouse)
                surf.blit(
                    RenderCache.box(
                        card_w,
                        74,
                        PALETTE["card_hover"] if hov else PALETTE["glass_tray"],
                        border=PALETTE["border_gold"] if hov else PALETTE["border_subtle"],
                        border_w=1,
                        radius=3,
                    ),
                    add_rect.topleft,
                )
                surf.blit(RenderCache.box(58, 50, PALETTE["accent_blue"], radius=2), (add_rect.x + 12, add_rect.y + 12))
                plus_s = RenderCache.text("+", size=22, color=PALETTE["ink_black"], bold=True)
                surf.blit(plus_s, (add_rect.x + 12 + (58 - plus_s.get_width()) // 2, add_rect.y + 12 + (50 - plus_s.get_height()) // 2))
                rem = MAX_SAVE_SLOTS - len(slots)
                surf.blit(RenderCache.text("CREATE NEW SAVE SLOT", size=14, color=PALETTE["text_primary"], bold=True), (add_rect.x + 84, add_rect.y + 14))
                surf.blit(
                    RenderCache.text(
                        f"INITIALIZE FROM SAVETEMPLATE  •  {rem} SLOT{'S' if rem != 1 else ''} AVAILABLE",
                        size=11,
                        color=PALETTE["accent_gold"],
                        bold=True,
                    ),
                    (add_rect.x + 84, add_rect.y + 40),
                )
        surf.set_clip(prev_clip)
        self._scroll.draw_scrollbar(surf)

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if self._editing_slot is not None and event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._commit_editing(self._editing_slot)
                return True
            if event.key == pygame.K_ESCAPE:
                self._cancel_editing()
                return True
            if event.key == pygame.K_BACKSPACE:
                self._edit_buffer = self._edit_buffer[:-1]
                return True
            if event.unicode and event.unicode.isprintable() and len(self._edit_buffer) < 28:
                self._edit_buffer += event.unicode
                return True

        if self._scroll.handle_event(event):
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self._editing_slot is not None:
                if self._editing_card_rect is None or not self._editing_card_rect.collidepoint(pos):
                    self._commit_editing(self._editing_slot)

            if self._scroll.viewport.collidepoint(pos):
                for action, s_idx, rect in self._action_rects:
                    if rect.collidepoint(pos):
                        if self.sfx_mgr:
                            self.sfx_mgr.play("UIClick")
                        if action == "select":
                            self._cancel_editing()
                            if select_save_slot(s_idx):
                                self.invalidate_cache()
                                if self.on_slot_changed:
                                    self.on_slot_changed(self._get_active())
                        elif action == "begin_rename":
                            self._editing_slot = s_idx
                            for sl in self._get_slots():
                                if int(sl["slot_index"]) == s_idx:
                                    self._edit_buffer = str(sl.get("Name", f"Save Slot {s_idx}"))
                                    break
                        elif action == "commit_rename":
                            self._commit_editing(s_idx)
                        elif action == "delete":
                            self._cancel_editing()
                            if delete_save_slot(s_idx):
                                self.invalidate_cache()
                                if self.on_slot_changed:
                                    self.on_slot_changed(self._get_active())
                        return True

                if self._create_rect is not None and self._create_rect.collidepoint(pos):
                    if self.sfx_mgr:
                        self.sfx_mgr.play("UIClick")
                    created = create_save_slot(auto_select=True)
                    if created is not None:
                        self.invalidate_cache()
                        self._editing_slot = int(created["slot_index"])
                        self._edit_buffer = str(created.get("Name", f"Save Slot {self._editing_slot}"))
                        if self.on_slot_changed:
                            self.on_slot_changed(created)
                    return True
        return False