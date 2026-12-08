import pygame
from typing import Optional, Dict, List, Tuple, Any

from .UIFactory import (
    PALETTE,
    RenderCache,
    TweenEngine,
    extract_all_unit_stats,
    extract_unit_traits,
    extract_unit_arsenal,
)
from ..Database.Database import (
    get_active_save_slot,
    get_active_party,
    get_all_equipped_weapons,
    get_unit_weapon_loadout,
    equip_weapon,
    unequip_weapon,
    set_active_party,
    subscribe_data_change,
)
from .Loadout import (
    resolve_loadout_unit_description,
    load_squad_units,
    load_available_weapons,
    build_headline_and_matrix_stats,
    TarotCardView,
    SquadRailView,
    CenterStageView,
    RightArmoryPanel,
)


class LoadoutFactory:
    def __init__(self, tweens: TweenEngine, sfx_mgr=None):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self.sub_mode: str = "LOADOUT"
        self.selected_unit_key: str = ""
        self._tarot_view = TarotCardView(self.selected_unit_key)
        self._squad_rail = SquadRailView()
        self._center_stage = CenterStageView(self._tarot_view)
        self._right_panel = RightArmoryPanel()
        self._tarot_front_cache = self._tarot_view.tarot_front_cache
        self._tarot_back_cache = self._tarot_view.tarot_back_cache
        self._units_map: Dict[str, Dict[str, Any]] = {}
        self._reload_units_map()
        self._all_weapons: List[Dict[str, Any]] = self._load_available_weapons()
        self._cached_equipped: Optional[Dict[str, List[int]]] = None
        self._cached_party: Optional[List[str]] = None
        self._status_toast: str = ""
        self._status_color: Tuple[int, int, int] = PALETTE["accent_gold"]
        self._scroll = self._right_panel.scroll
        self._kit_scroll = self._right_panel.kit_scroll
        self._mode_tab_rects = self._right_panel.mode_tab_rects
        self._op_tab_rects = self._squad_rail.op_tab_rects
        self._equipped_slot_rects = self._center_stage.equipped_slot_rects
        self._weapon_btn_rects = self._right_panel.weapon_btn_rects
        subscribe_data_change(self._on_save_slot_event, observer_id="loadout_factory_sync")

    @property
    def _flip_from_unit_key(self) -> str:
        return self._tarot_view.flip_from_unit_key

    @_flip_from_unit_key.setter
    def _flip_from_unit_key(self, val: str):
        self._tarot_view.flip_from_unit_key = val

    @property
    def _tarot_flip_t(self) -> float:
        return self._tarot_view.tarot_flip_t

    @_tarot_flip_t.setter
    def _tarot_flip_t(self, val: float):
        self._tarot_view.tarot_flip_t = val

    @property
    def _tarot_card_rect(self) -> pygame.Rect:
        return self._tarot_view.tarot_card_rect

    @_tarot_card_rect.setter
    def _tarot_card_rect(self, val: pygame.Rect):
        self._tarot_view.tarot_card_rect = val

    def _reload_units_map(self):
        self._units_map.clear()
        self._units_map.update(load_squad_units())
        if self.selected_unit_key not in self._units_map:
            self.selected_unit_key = next(iter(self._units_map), "")
        self._tarot_view.clear_front_cache()

    def _on_save_slot_event(self, payload: Dict[str, Any]):
        if payload.get("event") in ("active_slot_changed", "save_slot_created", "save_slot_deleted", "save_data_updated"):
            self.invalidate_cache()

    def invalidate_cache(self):
        self._cached_equipped = None
        self._cached_party = None
        self._reload_units_map()
        self._all_weapons = self._load_available_weapons()

    def set_sub_mode(self, mode: str):
        normalized = str(mode).upper()
        if normalized in ("LOADOUT", "KIT", "PARTY", "SHOP"):
            self.sub_mode = normalized
            self._status_toast = ""
            self._right_panel.reset_scroll()

    def trigger_tarot_flip(self, from_key: Optional[str] = None):
        self._tarot_view.trigger_flip(self.tweens, self.selected_unit_key, from_key=from_key)

    def select_operative(self, unit_key: str):
        if unit_key in self._units_map and self.selected_unit_key != unit_key:
            prev_key = (
                self._tarot_view.flip_from_unit_key
                if self._tarot_view.tarot_flip_t < 0.5
                else self.selected_unit_key
            )
            self.selected_unit_key = unit_key
            self._right_panel.reset_scroll()
            self._status_toast = ""
            self.trigger_tarot_flip(from_key=prev_key)

    def _load_available_weapons(self) -> List[Dict[str, Any]]:
        return load_available_weapons()

    def _get_equipped_map(self) -> Dict[str, List[int]]:
        if self._cached_equipped is None:
            self._cached_equipped = get_all_equipped_weapons()
        return self._cached_equipped

    def _get_active_party(self) -> List[str]:
        if self._cached_party is None:
            self._cached_party = get_active_party()
        return self._cached_party

    def _toggle_party_member(self, unit_key: str, is_active: bool):
        party = self._get_active_party()
        if is_active:
            updated = [key for key in party if key != unit_key]
        else:
            updated = [*party, unit_key]
        ok, message = set_active_party(updated)
        self._status_toast = message
        self._status_color = PALETTE["accent_green"] if ok else PALETTE["accent_red"]
        if ok:
            self._cached_party = updated

    def _build_headline_and_matrix_stats(
        self,
        all_stats: List[Dict[str, Any]],
        u_data: Dict[str, Any],
        slot_objs: List[Optional[Dict[str, Any]]],
    ) -> Tuple[List[Tuple[str, str, str, Tuple[int, int, int]]], List[Dict[str, Any]]]:
        return build_headline_and_matrix_stats(all_stats, u_data, slot_objs)

    def _get_tarot_back_surface(self, w: int, h: int) -> pygame.Surface:
        return self._tarot_view.get_back_surface(w, h)

    def _get_tarot_front_surface(self, unit_key: str, w: int, h: int) -> pygame.Surface:
        return self._tarot_view.get_front_surface(unit_key, self._units_map, w, h)

    def _draw_tarot_showcase(self, surf: pygame.Surface, stage_rect: pygame.Rect, mouse: Tuple[int, int]):
        self._tarot_view.draw(surf, stage_rect, self.selected_unit_key, self._units_map, mouse)

    def _draw_traits_and_kit_tab(
        self,
        surf: pygame.Surface,
        panel_rect: pygame.Rect,
        hdr_h: int,
        unit_name: str,
        unit_desc: str,
        traits: List[Dict[str, str]],
        arsenal: List[Dict[str, Any]],
    ):
        self._right_panel.draw_traits_and_kit_tab(surf, panel_rect, hdr_h, unit_name, unit_desc, traits, arsenal)

    def _draw_shop_tab(self, surf: pygame.Surface, panel_rect: pygame.Rect, hdr_h: int):
        self._right_panel.draw_shop_tab(surf, panel_rect, hdr_h)

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], y_offset: int = 0):
        sw, sh = bounds
        mouse = pygame.mouse.get_pos()
        surf.blit(RenderCache.vignette(sw, sh, darkness=212), (0, 0))
        if not self._units_map:
            empty = RenderCache.text("NO HEROES AVAILABLE", size=14, color=PALETTE["text_muted"], bold=True)
            surf.blit(empty, (sw // 2 - empty.get_width() // 2, sh // 2 - empty.get_height() // 2))
            return
        top_y = 96 + y_offset
        bottom_limit = sh - 38
        avail_h = max(480, bottom_limit - top_y)
        active_slot = get_active_save_slot()
        s_idx = int(active_slot.get("slot_index", 1))
        s_name = str(active_slot.get("Name", f"Save Slot {s_idx}")).upper()
        equipped_map = self._get_equipped_map()
        active_party = self._get_active_party()
        party_units = [
            {"key": key, "name": str(unit.get("Name") or key)}
            for key, unit in self._units_map.items()
        ]

        rail_x = 22
        rail_w = 84
        self._squad_rail.draw(
            surf,
            rail_x=rail_x,
            rail_w=rail_w,
            top_y=top_y,
            avail_h=avail_h,
            units_map=self._units_map,
            selected_unit_key=self.selected_unit_key,
            equipped_map=equipped_map,
            mouse=mouse,
        )

        right_panel_w = min(480, max(385, int(sw * 0.31)))
        right_panel_x = sw - right_panel_w - 22
        stage_left = rail_x + rail_w + 18
        stage_right = right_panel_x - 18

        loadout_info = get_unit_weapon_loadout(self.selected_unit_key, slot_index=s_idx)
        current_eq: List[int] = loadout_info["equipped_ids"]
        slot_objs: List[Optional[Dict[str, Any]]] = loadout_info["slots"]
        sel_unit = self._units_map.get(self.selected_unit_key) or {}
        sel_name = str(sel_unit.get("Name") or self.selected_unit_key).upper()
        all_stats = extract_all_unit_stats(sel_unit)
        unit_traits = extract_unit_traits(sel_unit)
        unit_arsenal = extract_unit_arsenal(sel_unit, equipped_ids=current_eq)
        unit_desc = resolve_loadout_unit_description(sel_unit)

        self._center_stage.draw(
            surf,
            stage_left=stage_left,
            stage_right=stage_right,
            top_y=top_y,
            avail_h=avail_h,
            selected_unit_key=self.selected_unit_key,
            units_map=self._units_map,
            slot_index=s_idx,
            slot_name=s_name,
            slot_objs=slot_objs,
            all_stats=all_stats,
            unit_traits=unit_traits,
            mouse=mouse,
        )

        panel_rect = pygame.Rect(right_panel_x, top_y, right_panel_w, avail_h)
        self._right_panel.draw(
            surf,
            panel_rect=panel_rect,
            sub_mode=self.sub_mode,
            current_eq=current_eq,
            all_weapons=self._all_weapons,
            status_toast=self._status_toast,
            status_color=self._status_color,
            sel_name=sel_name,
            unit_desc=unit_desc,
            unit_traits=unit_traits,
            unit_arsenal=unit_arsenal,
            party_units=party_units,
            active_party=active_party,
            equipped_map=equipped_map,
            selected_unit_key=self.selected_unit_key,
            mouse=mouse,
        )

    def _on_unequip_slot(self, slot_pos: int):
        ok, msg = unequip_weapon(self.selected_unit_key, weapon_slot_pos=slot_pos)
        self._status_toast = msg
        self._status_color = PALETTE["accent_green"] if ok else PALETTE["accent_red"]
        self.invalidate_cache()

    def _on_toggle_weapon(self, ab_id: int, is_eq: bool):
        if is_eq:
            ok, msg = unequip_weapon(self.selected_unit_key, weapon_id=ab_id)
        else:
            ok, msg = equip_weapon(self.selected_unit_key, weapon_id=ab_id)
        self._status_toast = msg
        self._status_color = PALETTE["accent_green"] if ok else PALETTE["accent_red"]
        self.invalidate_cache()

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if not self._units_map:
            return False
        if self._right_panel.handle_scroll_event(event, self.sub_mode):
            return True
        if self._squad_rail.handle_scroll_event(event):
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self._right_panel.handle_mode_tab_click(pos, self.set_sub_mode, sfx_mgr=self.sfx_mgr):
                return True
            if self._squad_rail.handle_click(pos, self.select_operative, sfx_mgr=self.sfx_mgr):
                return True
            if self._tarot_view.handle_click(pos):
                if self.sfx_mgr:
                    self.sfx_mgr.play("UIClick")
                self.trigger_tarot_flip(from_key=self.selected_unit_key)
                return True
            if self._center_stage.handle_slot_click(pos, self._on_unequip_slot, sfx_mgr=self.sfx_mgr):
                return True
            if self._right_panel.handle_weapon_btn_click(
                pos,
                self.sub_mode,
                self._on_toggle_weapon,
                sfx_mgr=self.sfx_mgr,
            ):
                return True
            if self._right_panel.handle_party_btn_click(
                pos,
                self._toggle_party_member,
                sfx_mgr=self.sfx_mgr,
            ):
                return True
        return False