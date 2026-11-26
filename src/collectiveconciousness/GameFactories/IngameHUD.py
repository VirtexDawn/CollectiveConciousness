from __future__ import annotations

import pygame
from typing import List, Optional, Tuple

from ..WorldFactories.Camera25D import Camera25D
from ..WorldFactories.WorldConstruct import StageActor, WorldConstruct
from .ActionPuzzle import PuzzleRenderer
from .GameMechanic import TurnEconomy
from .HUD import (
    CombatChromeHUD,
    CombatCutinHUD,
    PhaseBannerHUD,
    StageOverlayHUD,
    UnitStatsHUD,
)
from .TarotCardWidget import TarotCardWidget


class IngameHUD:
    """Helper / Facade UI In-Game adaptif yang mengoordinasikan seluruh sub-modul HUD."""

    def __init__(self, mechanic: Optional[TurnEconomy] = None):
        self.mechanic: TurnEconomy = mechanic or TurnEconomy()
        self.selected_ability_idx: int = 0
        self._dirty: bool = True
        self._anim_timer: float = 0.0

        # Sub-modul HUD & widget inti
        self.tarot_widget = TarotCardWidget(mechanic=self.mechanic)
        self.puzzle_renderer = PuzzleRenderer()
        self.unit_stats_hud = UnitStatsHUD(mechanic=self.mechanic)
        self.stage_overlay_hud = StageOverlayHUD(mechanic=self.mechanic)
        self.combat_cutin_hud = CombatCutinHUD()
        self.combat_chrome_hud = CombatChromeHUD(mechanic=self.mechanic)
        self.phase_banner_hud = PhaseBannerHUD()

    # ------------------------------------------------------------------
    # Dirty-Flag & Animation Tracking
    # ------------------------------------------------------------------
    def mark_dirty(self, anim_duration: float = 0.0):
        self._dirty = True
        if anim_duration > self._anim_timer:
            self._anim_timer = anim_duration

    def consume_dirty(self) -> bool:
        was_dirty = self._dirty or (self._anim_timer > 0.0)
        self._dirty = False
        return was_dirty

    def is_point_over_hud(self, pos: Tuple[int, int], is_paused: bool = False) -> bool:
        if is_paused:
            return (
                self.resume_btn_rect.collidepoint(pos)
                or self.abort_btn_rect.collidepoint(pos)
            )
        if (
            self.pause_btn_rect.collidepoint(pos)
            or self.end_turn_rect.collidepoint(pos)
            or self.tarot_card_rect.collidepoint(pos)
            or self.unit_panel_rect.collidepoint(pos)
        ):
            return True
        for _, rect in self.ability_rects:
            if rect.collidepoint(pos):
                return True
        for _, rect in self.unit_plate_rects:
            if rect.collidepoint(pos):
                return True
        return False

    # ------------------------------------------------------------------
    # Proxy Rect & Widget Properties (100% backward-compatible)
    # ------------------------------------------------------------------
    @property
    def end_turn_rect(self) -> pygame.Rect:
        return self.combat_chrome_hud.end_turn_rect

    @end_turn_rect.setter
    def end_turn_rect(self, value: pygame.Rect):
        self.combat_chrome_hud.end_turn_rect = value

    @property
    def pause_btn_rect(self) -> pygame.Rect:
        return self.combat_chrome_hud.pause_btn_rect

    @pause_btn_rect.setter
    def pause_btn_rect(self, value: pygame.Rect):
        self.combat_chrome_hud.pause_btn_rect = value

    @property
    def resume_btn_rect(self) -> pygame.Rect:
        return self.combat_chrome_hud.resume_btn_rect

    @resume_btn_rect.setter
    def resume_btn_rect(self, value: pygame.Rect):
        self.combat_chrome_hud.resume_btn_rect = value

    @property
    def abort_btn_rect(self) -> pygame.Rect:
        return self.combat_chrome_hud.abort_btn_rect

    @abort_btn_rect.setter
    def abort_btn_rect(self, value: pygame.Rect):
        self.combat_chrome_hud.abort_btn_rect = value

    @property
    def unit_panel_rect(self) -> pygame.Rect:
        return self.unit_stats_hud.unit_panel_rect

    @unit_panel_rect.setter
    def unit_panel_rect(self, value: pygame.Rect):
        self.unit_stats_hud.unit_panel_rect = value

    @property
    def unit_plate_rects(self) -> List[Tuple[str, pygame.Rect]]:
        return self.stage_overlay_hud.unit_plate_rects

    @property
    def tarot_card_rect(self) -> pygame.Rect:
        return self.tarot_widget.tarot_card_rect

    @property
    def ability_rects(self) -> List[Tuple[int, pygame.Rect]]:
        return self.tarot_widget.ability_rects

    # ------------------------------------------------------------------
    # State & Action Helpers
    # ------------------------------------------------------------------
    def trigger_unit_panel_shake(self, actor_id: str, intensity: float):
        """Memicu getaran dan kilatan dampak pada panel stats kiri bawah saat unit terkait terserang."""
        self.unit_stats_hud.trigger_shake(actor_id, intensity)
        self.mark_dirty(anim_duration=0.45)

    def update(self, dt: float):
        safe_dt = max(0.0, min(0.05, float(dt)))
        self.unit_stats_hud.update(safe_dt)
        self.tarot_widget.update(safe_dt)
        if self._anim_timer > 0.0:
            self._anim_timer = max(0.0, self._anim_timer - safe_dt)
            self._dirty = True
        elif (
            getattr(self.unit_stats_hud, "_hud_hit_timer", 0.0) > 0.0
            or getattr(self.unit_stats_hud, "_hud_sheen_prog", 1.2) < 1.2
            or getattr(self.tarot_widget, "_star_shake_timer", 0.0) > 0.0
            or bool(getattr(self.tarot_widget, "_burst_particles", None))
        ):
            self._dirty = True

    def set_tarot_cards_retracted(self, retracted: bool):
        """Menarik ke bawah semua kartu Tarot saat Execution atau menaikkannya kembali."""
        self.tarot_widget.set_retracted(retracted)
        self.mark_dirty(anim_duration=0.38)

    def select_ability(
        self,
        ability_idx: int,
        world: WorldConstruct,
        phase_label: str = "PLAYER PHASE",
    ) -> bool:
        """Memilih kartu ability untuk karakter aktif melalui TurnEconomy."""
        if world.mode != "combat" or phase_label != "PLAYER PHASE":
            return False
        actor = world.get_actor(world.selected_actor_id)
        if not self.mechanic.select_ability(world, actor, ability_idx):
            return False
        self.selected_ability_idx = ability_idx
        self.tarot_widget.trigger_ability_select(ability_idx)
        self.mark_dirty(anim_duration=0.35)
        return True

    def confirm_current_actor(
        self,
        world: WorldConstruct,
        phase_label: str = "PLAYER PHASE",
    ) -> str:
        """Menjalankan aksi utama kartu Tarot ('target_started' | 'confirmed' | 'denied' | 'switch')."""
        if world.mode != "combat" or phase_label != "PLAYER PHASE":
            return "switch"
        actor = world.get_actor(world.selected_actor_id)
        outcome = self.mechanic.handle_primary_tarot_action(world, actor)
        if outcome == "confirmed" and actor is not None:
            self.selected_ability_idx = self.mechanic.get_actor_selected_ability_idx(actor)
            self.unit_stats_hud.trigger_sheen()
        self.mark_dirty(anim_duration=0.40)
        return outcome

    # ------------------------------------------------------------------
    # Delegated Render Methods
    # ------------------------------------------------------------------
    def draw_encounter_caution_banner(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
        elapsed: float,
        duration: float = 2.45,
    ):
        self.combat_cutin_hud.draw_encounter_caution_banner(surf, bounds, world, elapsed, duration)

    def draw_combat_enter_cutin(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
        elapsed: float,
        duration: float = 1.15,
    ):
        self.combat_cutin_hud.draw_combat_enter_cutin(surf, bounds, world, elapsed, duration)

    def draw_stage_unit_plates(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
        camera: Camera25D,
    ):
        self.stage_overlay_hud.draw_stage_unit_plates(surf, bounds, world, camera)

    def draw_top_bar(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
        turn_number: int,
        phase_label: str,
        gl_active: bool,
        fps: int,
    ):
        self.combat_chrome_hud.draw_top_bar(surf, bounds, world, turn_number, phase_label, gl_active, fps)

    def draw_bottom_deck(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
        selected_actor: Optional[StageActor],
    ):
        _, sh = bounds
        mouse = pygame.mouse.get_pos()

        unit_w, unit_h = 284, 136
        unit_rect = pygame.Rect(24, sh - unit_h - 22, unit_w, unit_h)
        self.unit_stats_hud.draw(
            surf,
            unit_rect=unit_rect,
            world=world,
            selected_actor=selected_actor,
            mouse=mouse,
        )

        if selected_actor is not None:
            self.selected_ability_idx = self.mechanic.get_actor_selected_ability_idx(selected_actor)
        elif self.tarot_widget.active_loadout and self.selected_ability_idx >= len(self.tarot_widget.active_loadout):
            self.selected_ability_idx = 0

        self.tarot_widget.draw(
            surf,
            bounds,
            world=world,
            selected_actor=selected_actor,
            selected_ability_idx=self.selected_ability_idx,
            mouse=mouse,
        )

        self.combat_chrome_hud.draw_bottom_controls(
            surf,
            unit_rect=unit_rect,
            world=world,
            mouse=mouse,
        )

    def draw_pause_modal(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        self.combat_chrome_hud.draw_pause_modal(surf, bounds)

    def draw_phase_announcement_overlay(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        phase_label: str,
        turn_number: int,
        elapsed: float,
        duration: float = 1.55,
    ):
        self.phase_banner_hud.draw_phase_announcement_overlay(
            surf,
            bounds,
            phase_label,
            turn_number,
            elapsed,
            duration,
        )

    def draw_action_puzzle_overlay(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
    ):
        """Merender Action Puzzle di tengah panggung dengan prioritas visual penuh."""
        if world.mode == "combat" and self.mechanic.is_puzzle_active():
            self.puzzle_renderer.draw(surf, bounds, self.mechanic.puzzle_controller)