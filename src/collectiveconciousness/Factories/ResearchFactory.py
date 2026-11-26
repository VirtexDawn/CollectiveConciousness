import pygame
from typing import Dict, List, Tuple, Any

from .UIFactory import (
    PALETTE,
    RenderCache,
    TweenEngine,
    draw_modal_frame,
)
from ..Database.Database import subscribe_data_change
from .Inspection import (
    normalize_db_items,
    load_almanac_units,
    UnitGridView,
    UnitDossierView,
)


class AlmanacFactory:
    def __init__(self, tweens: TweenEngine, sfx_mgr=None):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self._units_list: List[Dict[str, Any]] = load_almanac_units()
        self.selected_index: int = 0
        self._grid_view = UnitGridView()
        self._dossier_view = UnitDossierView()
        self._scroll = self._grid_view.scroll
        self._inspector_scroll = self._dossier_view.scroll
        self._card_rects = self._grid_view.card_rects
        self._inspect_slide_x: float = 0.0
        subscribe_data_change(self._on_save_data_event, observer_id="almanac_factory_sync")

    def _on_save_data_event(self, payload: Dict[str, Any]):
        if payload.get("event") in (
            "active_slot_changed",
            "save_slot_created",
            "save_slot_deleted",
            "save_data_updated",
        ):
            self.invalidate_cache()

    def invalidate_cache(self):
        self._units_list = self._load_almanac_units()
        if self._units_list:
            self.selected_index = max(0, min(self.selected_index, len(self._units_list) - 1))
        else:
            self.selected_index = 0

    def _normalize_db_items(self, raw: Any) -> List[Dict]:
        return normalize_db_items(raw)

    def _load_almanac_units(self) -> List[Dict[str, Any]]:
        return load_almanac_units()

    def select_unit(self, idx: int):
        if 0 <= idx < len(self._units_list) and idx != self.selected_index:
            self.selected_index = idx
            self._dossier_view.scroll.scroll_y = 0.0
            self._inspect_slide_x = 12.0
            self.tweens.tween_value(
                "research_inspect_slide",
                12.0,
                0.0,
                lambda v: setattr(self, "_inspect_slide_x", v),
                duration=0.18,
                ease="easeOutCubic",
            )

    def _compute_modal_rect(self, bounds: Tuple[int, int], y_offset: int = 0) -> pygame.Rect:
        sw, sh = bounds
        mw = min(1380, sw - 44)
        mh = min(720, sh - 130)
        mx = (sw - mw) // 2
        my = 92 + max(2, (sh - 126 - mh) // 2) + y_offset
        return pygame.Rect(mx, my, mw, mh)

    def _draw_research_inspector(self, surf: pygame.Surface, pane: pygame.Rect):
        if not self._units_list:
            return
        idx = max(0, min(self.selected_index, len(self._units_list) - 1))
        self._dossier_view.draw(
            surf,
            pane,
            unit=self._units_list[idx],
            unit_index=idx,
            inspect_slide_x=self._inspect_slide_x,
        )

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], y_offset: int = 0):
        sw, sh = bounds
        mouse = pygame.mouse.get_pos()
        surf.blit(RenderCache.vignette(sw, sh, darkness=190), (0, 0))
        modal = self._compute_modal_rect(bounds, y_offset=y_offset)
        unlocked_cnt = sum(1 for u in self._units_list if bool(u.get("Unlocked", True)))
        draw_modal_frame(
            surf,
            modal,
            title="UNIT ALMANAC  //  RESEARCH ARCHIVE",
            subtitle="COMPLETE ATTRIBUTE TELEMETRY, TRAITS & ARMAMENT SPECIFICATIONS",
            badge_text=f"DISCOVERED  {unlocked_cnt} / {len(self._units_list)}",
            badge_color=PALETTE["accent_gold"],
        )
        top_y = modal.y + 64
        body_h = modal.height - 76
        left_x = modal.x + 14
        left_w = int((modal.width - 42) * 0.52)
        right_x = left_x + left_w + 14
        right_w = modal.right - right_x - 14
        has_units = self._grid_view.draw(
            surf,
            tray=pygame.Rect(left_x, top_y, left_w, body_h),
            units_list=self._units_list,
            selected_index=self.selected_index,
            mouse=mouse,
        )
        if not has_units:
            return
        self._draw_research_inspector(surf, pygame.Rect(right_x, top_y, right_w, body_h))

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if self._grid_view.handle_event(event, on_select=self.select_unit, sfx_mgr=self.sfx_mgr):
            return True
        if self._dossier_view.handle_event(event):
            return True
        return False


ResearchFactory = AlmanacFactory

__all__ = ["AlmanacFactory", "ResearchFactory"]