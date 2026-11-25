from __future__ import annotations

import pygame
from typing import Any, Callable, Dict, Optional, Tuple
from .UIFactory import TweenEngine
from ..Campaign.Reader import CampaignReader
from .Menu import (
    NAV_TABS,
    DIFFICULTY_COLORS,
    SQUAD_PREVIEW_KEYS,
    to_roman as _to_roman,
    MenuChromeBar,
    TheaterRailPanel,
    MissionBoardPanel,
)


class MainMenuFactory:
    """
    Facade & Helper terpusat untuk Tactical Command HUD Main Menu.
    Mengorkestrasi sub-modul di `Factories/Menu/`:
    - `MenuChromeBar`: Dual-tier navigation header, resource telemetry & keybind bar.
    - `TheaterRailPanel`: Theater channels & Active Strike Squad quick-access.
    - `MissionBoardPanel`: Scrollable mission deployment cards.
    """

    TOP_NAV_H = MenuChromeBar.TOP_NAV_H
    TELEMETRY_H = MenuChromeBar.TELEMETRY_H
    TOP_H = MenuChromeBar.TOP_H
    DOCK_H = MenuChromeBar.DOCK_H

    def __init__(self, tweens: TweenEngine, sfx_mgr=None, campaigns_dir: Optional[str] = None):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self.campaign_reader = CampaignReader(campaign_dir=campaigns_dir)
        self.campaigns_data: Dict[str, Any] = self.campaign_reader.load_campaigns()

        self.chrome = MenuChromeBar(tweens=tweens, sfx_mgr=sfx_mgr)
        self.theater_rail = TheaterRailPanel(sfx_mgr=sfx_mgr)
        self.mission_board = MissionBoardPanel(tweens=tweens, sfx_mgr=sfx_mgr)

    # ==========================================================================
    # STATE & DATA HELPERS
    # ==========================================================================
    @property
    def active_page(self) -> str:
        return self.chrome.active_page

    @active_page.setter
    def active_page(self, value: str):
        self.chrome.active_page = value

    def reload_campaigns(self):
        self.campaigns_data = self.campaign_reader.load_campaigns()

    def refresh_currencies(self):
        self.chrome.refresh_currencies()

    def refresh_squad_preview(self):
        self.theater_rail.reload_squad_preview()

    def set_active_page(self, page_key: str):
        self.chrome.set_active_page(page_key)

    def cycle_page(self, delta: int) -> str:
        return self.chrome.cycle_page(delta)

    def trigger_channel_transition(self):
        self.mission_board.trigger_transition()

    def resolve_active_channel(self, current_sub_page: str) -> Tuple[str, Dict[str, Any]]:
        campaign_keys = list(self.campaigns_data.keys())
        active_key = (
            current_sub_page
            if current_sub_page in self.campaigns_data
            else (campaign_keys[0] if campaign_keys else current_sub_page)
        )
        return active_key, self.campaigns_data.get(active_key, {})

    def compute_lobby_layout(self, bounds: Tuple[int, int], y_offset: int = 0) -> Dict[str, int]:
        sw, sh = bounds
        top_y = self.TOP_H + 18 + y_offset
        avail_h = sh - self.TOP_H - self.DOCK_H - 28
        left_w = min(336, max(270, int(sw * 0.22)))
        left_x = 24
        board_w = min(560, max(440, int(sw * 0.36)))
        board_x = sw - board_w - 24
        return {
            "top_y": top_y,
            "avail_h": avail_h,
            "left_w": left_w,
            "left_x": left_x,
            "board_w": board_w,
            "board_x": board_x,
        }

    # ==========================================================================
    # CHROME DELEGATION
    # ==========================================================================
    def draw_chrome(self, surf: pygame.Surface, bounds: Tuple[int, int], fps: int = 60):
        self.chrome.draw(surf, bounds, fps=fps)

    def handle_chrome_event(
        self,
        event: pygame.event.Event,
        bounds: Tuple[int, int],
        on_nav_click: Callable[[str], None],
    ) -> bool:
        return self.chrome.handle_event(event, bounds, on_nav_click=on_nav_click)

    # ==========================================================================
    # LOBBY DELEGATION
    # ==========================================================================
    def draw_lobby(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        current_sub_page: str,
        y_offset: int = 0,
    ):
        mouse = pygame.mouse.get_pos()
        layout = self.compute_lobby_layout(bounds, y_offset=y_offset)
        active_key, active_info = self.resolve_active_channel(current_sub_page)

        self.theater_rail.draw(
            surf,
            left_x=layout["left_x"],
            top_y=layout["top_y"],
            left_w=layout["left_w"],
            avail_h=layout["avail_h"],
            campaigns_data=self.campaigns_data,
            active_key=active_key,
            mouse=mouse,
        )

        self.mission_board.draw(
            surf,
            board_x=layout["board_x"],
            top_y=layout["top_y"],
            board_w=layout["board_w"],
            avail_h=layout["avail_h"],
            active_key=active_key,
            active_info=active_info,
            mouse=mouse,
        )

    def handle_lobby_event(
        self,
        event: pygame.event.Event,
        bounds: Tuple[int, int],
        current_sub_page: str,
        on_sub_page_change: Callable[[str], None],
        on_select_sub_campaign: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_open_loadout: Optional[Callable[[Optional[str]], None]] = None,
    ) -> bool:
        if self.mission_board.handle_event(event, on_select_sub_campaign=on_select_sub_campaign):
            return True

        return self.theater_rail.handle_event(
            event,
            on_sub_page_change=on_sub_page_change,
            on_open_loadout=on_open_loadout,
        )


__all__ = [
    "NAV_TABS",
    "DIFFICULTY_COLORS",
    "SQUAD_PREVIEW_KEYS",
    "_to_roman",
    "MenuChromeBar",
    "TheaterRailPanel",
    "MissionBoardPanel",
    "MainMenuFactory",
]