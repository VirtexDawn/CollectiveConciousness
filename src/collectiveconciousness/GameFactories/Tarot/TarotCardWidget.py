from __future__ import annotations

import math
import pygame
from typing import Any, List, Optional, Tuple

from ...Factories.UIFactory import PALETTE, get_gl_renderer
from ...MathUtils import SafeDelta
from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct
from ..GameMechanic import CombatState, ConfirmedAction, LoadoutCardData, TurnEconomy
from ..HUD.GLPrimitives import SHARED_GL_PRIMITIVES
from .TarotAnimator import BurstParticle, TarotChoreographer
from .TarotCardBakery import TarotCardBakery


class TarotCardWidget:
    """Widget Visual Kartu Tarot Karakter (40% Off-Combat / 80% In-Combat) + Kipas Kartu Loadout."""

    MAIN_CARD_W: int = 364
    MAIN_CARD_H: int = 520
    MINI_CARD_W: int = 236
    MINI_CARD_H: int = 336

    _BURST_COLORS: Tuple[Tuple[int, int, int], ...] = (
        PALETTE["accent_gold"],
        (255, 236, 178),
        (226, 74, 82),
        (88, 176, 255),
    )

    def __init__(self, mechanic: Optional[TurnEconomy] = None):
        self.mechanic: TurnEconomy = mechanic or TurnEconomy()
        self._prim = SHARED_GL_PRIMITIVES
        self.bakery = TarotCardBakery(self.MINI_CARD_W, self.MINI_CARD_H)
        self.anim = TarotChoreographer()

        self._time: float = 0.0
        self._last_ticks: int = pygame.time.get_ticks()
        self._interaction_enabled: bool = True
        self._cache_epoch: int = 0

        self._displayed_actor: Optional[StageActor] = None
        self._last_actor_id: Optional[str] = None
        self._fan_sig_tuple: Optional[Tuple[Any, ...]] = None

        # Reusable frame buffers (zero per-frame list/dict allocation)
        self._fan_bx: List[float] = []
        self._fan_by: List[float] = []
        self._fan_angles: List[float] = []
        self._check_order: List[int] = []
        self._draw_order: List[int] = []

        self.tarot_card_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.ability_rects: List[Tuple[int, pygame.Rect]] = []
        self.active_loadout: List[LoadoutCardData] = []

        self._bind_mechanic_hooks()

    def _bind_mechanic_hooks(self):
        self.mechanic.on_loadout_invalidated = self._on_loadout_invalidated
        self.mechanic.on_action_confirmed = self._on_action_confirmed
        self.mechanic.on_turn_started = self._on_turn_started
        self.mechanic.on_insufficient_energy = self.anim.trigger_star_shake

    @property
    def state(self) -> CombatState:
        return self.mechanic.state

    @property
    def squad_energy(self) -> int:
        return self.state.squad_energy

    @property
    def squad_energy_gen(self) -> int:
        return self.state.squad_energy_gen

    @property
    def stars_remaining_this_turn(self) -> int:
        return self.state.stars_remaining_this_turn

    @property
    def _star_shake_timer(self) -> float:
        return self.anim.star_shake_timer

    @property
    def _burst_particles(self) -> List[BurstParticle]:
        return self.anim.burst_particles

    def set_interaction_enabled(self, enabled: bool):
        self._interaction_enabled = bool(enabled)

    def on_resize(self, _bounds: Tuple[int, int]):
        self.anim.last_hovered_idx = None
        self.anim.was_main_hovered = False

    def _on_loadout_invalidated(self):
        self._cache_epoch += 1
        self.bakery.invalidate_loadouts()
        self._fan_sig_tuple = None

    def _on_turn_started(self, _turn_number: int):
        self._fan_sig_tuple = None
        self.anim.was_target_selecting = False
        self.set_retracted(False)
        self.anim.pulse_badge(1.18)
        self.anim.spawn_burst(count=18, speed_scale=1.1)

    def _on_action_confirmed(self, _actor: StageActor, confirmed: ConfirmedAction):
        self.anim.was_target_selecting = False
        self.anim.play_confirm(confirmed.ability_idx)

    def set_retracted(self, retracted: bool):
        self.anim.set_retracted(
            retracted=retracted,
            confirmed_idx=self.mechanic.get_confirmed_ability_idx(self._displayed_actor),
            sel_idx=self.mechanic.get_actor_selected_ability_idx(self._displayed_actor),
            is_selecting=bool(self.state.target_selection.is_selecting),
        )

    def trigger_character_select(self, new_actor: Optional[StageActor]):
        self._fan_sig_tuple = None
        self.anim.was_target_selecting = False
        self.anim.animate_main_draw(
            has_previous=self._displayed_actor is not None,
            on_swap_actor=lambda: setattr(self, "_displayed_actor", new_actor),
        )
        if not self.anim.is_retracted:
            self.anim.spawn_burst(count=22, speed_scale=1.25)

    def trigger_ability_select(self, ability_idx: int):
        self.anim.trigger_ability_select(ability_idx, bool(self.state.target_selection.is_selecting))

    def update(self, dt: float):
        safe_dt = SafeDelta(dt)
        self._time += safe_dt
        self._last_ticks = pygame.time.get_ticks()
        self.anim.update(safe_dt)

    def _sync_tick_fallback(self):
        delta = (pygame.time.get_ticks() - self._last_ticks) / 1000.0
        if delta > 0.004:
            self.update(min(0.05, delta))

    # ==========================================================================
    # GPU / CPU ROTATED CARD BLITTING
    # ==========================================================================
    @staticmethod
    def _compute_rotated_bbox(
        center: Tuple[float, float], base_w: float, base_h: float, angle_deg: float, scale: float
    ) -> pygame.Rect:
        w, h = float(base_w) * float(scale), float(base_h) * float(scale)
        rad = abs(math.radians(float(angle_deg)))
        c, s = abs(math.cos(rad)), abs(math.sin(rad))
        bbox_w = max(1, int(round(w * c + h * s)))
        bbox_h = max(1, int(round(w * s + h * c)))
        return pygame.Rect(int(round(center[0] - bbox_w * 0.5)), int(round(center[1] - bbox_h * 0.5)), bbox_w, bbox_h)

    @classmethod
    def _gl_draw_rotated_texture(
        cls,
        gl: Any,
        tex: Any,
        center: Tuple[float, float],
        base_w: float,
        base_h: float,
        angle_deg: float = 0.0,
        scale: float = 1.0,
        alpha_mult: float = 1.0,
    ) -> pygame.Rect:
        w, h = float(base_w) * float(scale), float(base_h) * float(scale)
        x, y = float(center[0]) - w * 0.5, float(center[1]) - h * 0.5
        if w > 0.0 and h > 0.0 and alpha_mult > 0.001:
            rot_rad = -math.radians(float(angle_deg))
            norm_fill = (1.0, 1.0, 1.0, max(0.0, min(1.0, float(alpha_mult))))
            if hasattr(gl, "_push_instance"):
                gl._push_instance(
                    tex=tex, rect=(x, y, w, h), uv=(0.0, 0.0, 1.0, 1.0),
                    fill=norm_fill, border=(0.0, 0.0, 0.0, 0.0),
                    params=(0.0, 0.0, 1.0, 0.0), extra=(0.0, rot_rad, 0.0, 0.0),
                )
            else:
                gl.draw_texture(tex, x, y, w, h, alpha_mult=alpha_mult)
        return cls._compute_rotated_bbox(center, base_w, base_h, angle_deg, scale)

    def _blit_card_with_effects(
        self,
        target_surf: pygame.Surface,
        gl: Any,
        base_surf: pygame.Surface,
        tex_key: Tuple[Any, ...],
        center: Tuple[float, float],
        angle: float,
        scale: float,
        alpha_val: float,
        sheen_pos: float,
        corner_radius: int,
    ) -> pygame.Rect:
        cw, ch = base_surf.get_size()
        alpha_mult = max(0.0, min(1.0, float(alpha_val) / 255.0))
        steps = self.bakery.SHEEN_STEPS

        if gl is not None:
            card_tex = gl.surface_to_texture(base_surf, cache_key=("tarot_card", *tex_key))
            dest_rect = self._gl_draw_rotated_texture(gl, card_tex, center, cw, ch, angle, scale, alpha_mult)
            if -0.45 < sheen_pos < 1.45 and alpha_mult > 0.04:
                step_idx = max(0, min(steps, int(round(((sheen_pos + 0.45) / 1.90) * float(steps)))))
                sheen_base = self.bakery.get_sheen(cw, ch, corner_radius, step_idx)
                sheen_tex = gl.surface_to_texture(sheen_base, cache_key=("tarot_sheen", cw, ch, corner_radius, step_idx))
                self._gl_draw_rotated_texture(gl, sheen_tex, center, cw, ch, angle, scale, alpha_mult)
            return dest_rect

        rot_surf = self.bakery.get_rotozoom(base_surf, angle, scale)
        dest_rect = rot_surf.get_rect(center=(int(center[0]), int(center[1])))
        alpha_int = max(0, min(255, int(alpha_val)))
        needs_alpha = alpha_val < 252.0

        if needs_alpha:
            rot_surf.set_alpha(alpha_int)
            target_surf.blit(rot_surf, dest_rect.topleft)
            rot_surf.set_alpha(255)
        else:
            target_surf.blit(rot_surf, dest_rect.topleft)

        if -0.45 < sheen_pos < 1.45 and alpha_int > 12:
            step_idx = max(0, min(steps, int(round(((sheen_pos + 0.45) / 1.90) * float(steps)))))
            rot_sheen = self.bakery.get_rotozoom(self.bakery.get_sheen(cw, ch, corner_radius, step_idx), angle, scale)
            if needs_alpha:
                rot_sheen.set_alpha(alpha_int)
                target_surf.blit(rot_sheen, dest_rect.topleft)
                rot_sheen.set_alpha(255)
            else:
                target_surf.blit(rot_sheen, dest_rect.topleft)
        return dest_rect

    # ==========================================================================
    # FAN LAYOUT, AP BADGE & STAR COUNTER
    # ==========================================================================
    def _draw_loadout_fan(
        self,
        surf: pygame.Surface,
        gl: Any,
        bounds: Tuple[int, int],
        actor: Optional[StageActor],
        loadout: List[LoadoutCardData],
        selected_ability_idx: int,
        mouse: Tuple[int, int],
        main_card_left_edge: int,
    ):
        self.ability_rects.clear()
        self.anim.last_card_centers.clear()
        n = len(loadout)
        if n == 0:
            return

        _, sh = bounds
        cw, ch = self.MINI_CARD_W, self.MINI_CARD_H
        confirmed_idx = self.mechanic.get_confirmed_ability_idx(actor)
        is_selecting = bool(self.state.target_selection.is_selecting)

        sig = (
            actor.actor_id if actor else None,
            self._cache_epoch,
            n,
            loadout[0].ability_id,
            loadout[-1].ability_id,
            confirmed_idx,
        )
        if sig != self._fan_sig_tuple or len(self.anim.minis) != n:
            self._fan_sig_tuple = sig
            self.anim.deal_minis(loadout, selected_ability_idx, confirmed_idx, is_selecting)

        self.anim.sync_target_selection_sink(is_selecting, selected_ability_idx, confirmed_idx)

        left_bound = 316
        right_bound = max(left_bound + 280, main_card_left_edge - 24)
        fan_cx, fan_cy = (left_bound + right_bound) // 2, sh - 154
        step_x = min(192.0, max(98.0, max(260, right_bound - left_bound - 32) / max(1, n)))

        self._fan_bx.clear()
        self._fan_by.clear()
        self._fan_angles.clear()
        half_span = (n - 1) * 0.5
        for i in range(n):
            rel = i - half_span
            self._fan_bx.append(fan_cx + rel * step_x)
            self._fan_by.append(fan_cy + (abs(rel) ** 1.65) * 14.0)
            self._fan_angles.append(-rel * 4.8)
        self.anim.last_base_angles = self._fan_angles

        hovered_idx: Optional[int] = None
        if not self.anim.is_retracted and self._interaction_enabled:
            self._check_order.clear()
            if confirmed_idx is not None and 0 <= confirmed_idx < n:
                self._check_order.append(confirmed_idx)
            else:
                last_hov = self.anim.last_hovered_idx
                if last_hov is not None and 0 <= last_hov < n:
                    self._check_order.append(last_hov)
                if 0 <= selected_ability_idx < n and selected_ability_idx not in self._check_order:
                    self._check_order.append(selected_ability_idx)
                for i in range(n - 1, -1, -1):
                    if i not in self._check_order:
                        self._check_order.append(i)

            for i in self._check_order:
                bx, by = self._fan_bx[i], self._fan_by[i]
                st = self.anim.minis[i]
                cur_rect = pygame.Rect(
                    int(bx + st.offset_x - cw * st.scale * 0.5),
                    int(by + st.offset_y - ch * st.scale * 0.5),
                    int(cw * st.scale),
                    int(ch * st.scale),
                )
                if confirmed_idx is not None or is_selecting:
                    if cur_rect.collidepoint(mouse):
                        hovered_idx = i
                        break
                else:
                    rest_rect = pygame.Rect(int(bx - cw // 2), int(by - ch // 2), cw, ch)
                    if rest_rect.collidepoint(mouse) or cur_rect.collidepoint(mouse):
                        hovered_idx = i
                        break

        self.anim.update_fan_hover(self._fan_angles, hovered_idx, selected_ability_idx, confirmed_idx, is_selecting)

        self._draw_order.clear()
        if confirmed_idx is not None:
            for i in range(n):
                if i != confirmed_idx:
                    self._draw_order.append(i)
            if 0 <= confirmed_idx < n:
                self._draw_order.append(confirmed_idx)
        else:
            for i in range(n):
                if i != selected_ability_idx and i != hovered_idx:
                    self._draw_order.append(i)
            if 0 <= selected_ability_idx < n and selected_ability_idx != hovered_idx:
                self._draw_order.append(selected_ability_idx)
            if hovered_idx is not None:
                self._draw_order.append(hovered_idx)

        glow_base = self.bakery.get_mini_glow()
        actor_ko = actor is not None and getattr(actor, "hp", 1) <= 0

        for i in self._draw_order:
            bx, by = self._fan_bx[i], self._fan_by[i]
            st = self.anim.minis[i]
            if st.alpha <= 2.0:
                continue

            is_conf_card = confirmed_idx is not None and i == confirmed_idx
            cx, cy = bx + st.offset_x, by + st.offset_y

            if st.glow_alpha > 4.0 and st.alpha > 120.0:
                glow_mult = min(90.0, st.glow_alpha * 0.36) / 90.0
                if gl is not None:
                    glow_tex = gl.surface_to_texture(glow_base, cache_key=("tarot_mini_glow",))
                    gw, gh = glow_base.get_size()
                    self._gl_draw_rotated_texture(gl, glow_tex, (cx, cy), gw, gh, st.angle, st.scale, glow_mult)
                else:
                    rot_glow = self.bakery.get_rotozoom(glow_base, st.angle, st.scale)
                    rot_glow.set_alpha(max(0, min(255, int(glow_mult * 255.0))))
                    surf.blit(rot_glow, rot_glow.get_rect(center=(int(cx), int(cy))).topleft)
                    rot_glow.set_alpha(255)

            card_item = loadout[i]
            if actor_ko:
                affordable, reason = False, "0 HP // KO"
            elif confirmed_idx is not None:
                affordable, reason = is_conf_card, ("" if is_conf_card else "SEALED")
            else:
                affordable = self.mechanic.can_use_ability(card_item.cost)
                reason = "" if affordable else ("TURN LIMIT" if self.squad_energy >= card_item.cost else "LOW ENERGY")

            card_surf, card_tex_key = self.bakery.build_mini_card(
                card_item, slot_idx=i, cw=cw, ch=ch,
                is_selected=(i == selected_ability_idx), is_hovered=(i == hovered_idx),
                is_affordable=affordable, lock_reason=reason, is_confirmed_card=is_conf_card,
            )
            dest_rect = self._blit_card_with_effects(
                surf, gl, card_surf, ("mini", *card_tex_key), (cx, cy), st.angle, st.scale, st.alpha, st.sheen_pos, 16,
            )
            if not self.anim.is_retracted and st.alpha > 20.0:
                self.ability_rects.append((i, dest_rect))
            self.anim.last_card_centers.append((cx, cy))

    def _draw_ap_callout_badge(
        self,
        surf: pygame.Surface,
        gl: Any,
        tip_target: Tuple[float, float],
        ap_value: int,
        badge_scale: float,
        alpha_mult: float = 1.0,
    ):
        safe_ap = max(0, int(ap_value))
        base_badge = self.bakery.get_ap_badge(safe_ap)
        bw, bh = base_badge.get_size()
        scaled_w = bw * badge_scale
        scaled_h = bh * badge_scale
        bx = max(12.0, tip_target[0] - (118.0 * badge_scale) - 16.0)
        by = max(44.0, tip_target[1] - (66.0 * badge_scale) - 8.0)

        if gl is not None:
            gl.draw_line(
                (float(tip_target[0]), float(tip_target[1])),
                (bx + 118.0 * badge_scale + 10.0, by + 66.0 * badge_scale + 5.0),
                (255, 232, 152, 255), thickness=2.5, alpha_mult=alpha_mult,
            )
            badge_tex = gl.surface_to_texture(base_badge, cache_key=("tarot_ap_badge", safe_ap))
            gl.draw_texture(badge_tex, bx, by, scaled_w, scaled_h, alpha_mult=alpha_mult)
        else:
            rot_badge = self.bakery.get_rotozoom(base_badge, 0.0, badge_scale)
            pygame.draw.line(
                surf, (255, 232, 152),
                (int(tip_target[0]), int(tip_target[1])),
                (int(bx + 118 * badge_scale + 10), int(by + 66 * badge_scale + 5)),
                width=2,
            )
            surf.blit(rot_badge, (int(bx), int(by)))

    def _draw_sp_star_counter(
        self,
        surf: pygame.Surface,
        gl: Any,
        anchor_x: int,
        anchor_y: int,
        energy_pool: int,
        energy_gen: int,
        stars_available: int,
        stars_limit: int = 5,
    ):
        pips_total = max(1, int(stars_limit))
        active_pips = max(0, min(pips_total, min(int(stars_available), int(energy_pool))))

        shake_x = int(math.sin(self.anim.star_shake_timer * 58.0) * 6.0) if self.anim.star_shake_timer > 0.0 else 0
        draw_x = anchor_x + shake_x
        pool_col = (255, 132, 138) if self.anim.star_shake_timer > 0.0 else PALETTE["text_primary"]
        lbl_txt = f"{energy_pool} /"
        sub_txt = f"+{energy_gen} EN/TURN  //  {active_pips}/{pips_total} CAP"

        self._prim.draw_text(surf, gl, lbl_txt, draw_x + 2, anchor_y + 2, size=20, color=(12, 14, 20), bold=True)
        lbl_rect = self._prim.draw_text(surf, gl, lbl_txt, draw_x, anchor_y, size=20, color=pool_col, bold=True)

        star_start_x = draw_x + lbl_rect.width + 16
        star_y = float(anchor_y + lbl_rect.height // 2)

        for i in range(pips_total):
            sx = float(star_start_x + i * 22)
            is_lit = i < active_pips
            twinkle = 1.0 + (0.14 * math.sin(self._time * 4.5 + i * 0.9) if is_lit else 0.0)
            if is_lit:
                self._prim.draw_star(surf, gl, sx, star_y, 9.8 * twinkle, fill=(255, 246, 208), border=PALETTE["accent_gold"])
            else:
                self._prim.draw_star(surf, gl, sx, star_y, 8.0, fill=(28, 32, 46), border=(96, 108, 134))

        self._prim.draw_text(surf, gl, sub_txt, draw_x, anchor_y + lbl_rect.height + 2, size=10, color=PALETTE["accent_gold"], bold=True)

    def _resolve_main_card_prompt(
        self,
        world: WorldConstruct,
        disp_actor: Optional[StageActor],
        effective_ability_idx: int,
        is_card_hov: bool,
    ) -> str:
        if world.mode != "combat" or disp_actor is None:
            return ""
        if self.state.phase_label == "EXECUTION PHASE":
            return "EXECUTING TURN..."
        if self.state.phase_label != "PLAYER PHASE":
            return f"{self.state.phase_label}"
        if disp_actor.faction != "player":
            return "CLICK TO SWITCH SQUAD"
        if getattr(disp_actor, "hp", 1) <= 0:
            return "INCAPACITATED // 0 HP"
        if self.mechanic.is_actor_confirmed(disp_actor):
            return "CONFIRMED // CLICK TO SWITCH" if is_card_hov else "ACTION CONFIRMED"

        ts = self.state.target_selection
        if ts.is_selecting and ts.source_actor_id == disp_actor.actor_id:
            tgt_id = ts.selected_target_ids[0] if ts.selected_target_ids else None
            tgt_actor = world.get_actor(tgt_id) if tgt_id else None
            return f"CONFIRM TARGET // {tgt_actor.name.upper()}" if tgt_actor is not None else "SELECT TARGET ON STAGE"

        sel_name = (
            self.active_loadout[effective_ability_idx].name.upper()
            if 0 <= effective_ability_idx < len(self.active_loadout)
            else "ACTION"
        )
        return f"CONFIRM // {sel_name}"

    def draw(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        world: WorldConstruct,
        selected_actor: Optional[StageActor],
        selected_ability_idx: int,
        mouse: Tuple[int, int],
    ):
        self._sync_tick_fallback()
        gl = get_gl_renderer()

        is_combat = world.mode == "combat"
        self.anim.sync_combat_mode_scale(is_combat)

        cur_id = selected_actor.actor_id if selected_actor is not None else None
        if cur_id != self._last_actor_id:
            self._last_actor_id = cur_id
            self.trigger_character_select(selected_actor)
        elif self._displayed_actor is None and selected_actor is not None:
            self._displayed_actor = selected_actor

        effective_ability_idx = (
            self.mechanic.get_actor_selected_ability_idx(selected_actor)
            if selected_actor is not None
            else selected_ability_idx
        )
        self.mechanic.ensure_combat_synced(world)
        self.active_loadout = self.mechanic.get_character_loadout(selected_actor)
        if self.active_loadout and effective_ability_idx >= len(self.active_loadout):
            effective_ability_idx = 0

        sw, sh = bounds
        mst = self.anim.main
        mode_sc = mst.mode_scale  # 0.40 off-combat, 0.80 in-combat (smoothly interpolated)
        cur_card_w = self.MAIN_CARD_W * mode_sc
        cur_card_h = self.MAIN_CARD_H * mode_sc

        right_margin = 28.0 if mode_sc >= 0.60 else 24.0
        bottom_margin = 58.0 if mode_sc >= 0.60 else 28.0
        hub_cx = sw - (cur_card_w * 0.5) - right_margin
        hub_cy = sh - (cur_card_h * 0.5) - bottom_margin

        if is_combat:
            self._draw_loadout_fan(
                surf, gl, bounds, actor=selected_actor, loadout=self.active_loadout,
                selected_ability_idx=effective_ability_idx, mouse=mouse,
                main_card_left_edge=int(hub_cx - (cur_card_w * 0.5)),
            )
        else:
            self.ability_rects.clear()
            self._fan_sig_tuple = None

        retract_ratio = max(0.0, min(1.0, mst.offset_y / max(1.0, self.anim.RETRACT_MAIN_OFFSET_Y)))
        hub_vis_alpha = max(0, min(255, int(255.0 * (1.0 - retract_ratio))))
        hub_alpha_mult = hub_vis_alpha / 255.0

        # Halo & Medali Celestial (mengikuti skala 40% / 80%)
        if hub_vis_alpha > 6:
            halo_base = self.bakery.get_halo()
            med_scale = max(0.58, mode_sc * 1.15)
            if gl is not None:
                halo_tex = gl.surface_to_texture(halo_base, cache_key=("tarot_halo_base",))
                hw, hh = halo_base.get_size()
                self._gl_draw_rotated_texture(
                    gl, halo_tex, (hub_cx, hub_cy + mst.offset_y),
                    hw, hh, (math.degrees(self._time * 0.35)) % 45.0, mode_sc, hub_alpha_mult,
                )
                for side in (-1, 1):
                    orb_x = hub_cx + side * (cur_card_w * 0.54)
                    orb_y = hub_cy + mst.offset_y + (cur_card_h * 0.36) + math.sin(self._time * 2.6 + side) * 3.5
                    if orb_y - 24.0 < sh:
                        med_surf = self.bakery.get_medallion(side)
                        med_tex = gl.surface_to_texture(med_surf, cache_key=("tarot_medallion", side))
                        mw, mh = med_surf.get_size()
                        self._gl_draw_rotated_texture(
                            gl, med_tex, (orb_x, orb_y), float(mw), float(mh), 0.0, med_scale, hub_alpha_mult,
                        )
            else:
                halo_deg = (round(math.degrees(self._time * 0.35) / 1.5) * 1.5) % 45.0
                rot_halo = self.bakery.get_rotozoom(halo_base, halo_deg, mode_sc)
                if hub_vis_alpha < 252:
                    rot_halo.set_alpha(hub_vis_alpha)
                surf.blit(rot_halo, rot_halo.get_rect(center=(int(hub_cx), int(hub_cy + mst.offset_y))).topleft)
                if hub_vis_alpha < 252:
                    rot_halo.set_alpha(255)
                for side in (-1, 1):
                    orb_x = int(hub_cx + side * (cur_card_w * 0.54))
                    orb_y = int(hub_cy + mst.offset_y + (cur_card_h * 0.36) + math.sin(self._time * 2.6 + side) * 3.5)
                    if orb_y - 24 < sh:
                        med_rot = self.bakery.get_rotozoom(self.bakery.get_medallion(side), 0.0, med_scale)
                        surf.blit(med_rot, med_rot.get_rect(center=(orb_x, orb_y)).topleft)

        # Kartu Tarot Utama + Decoupled Action Prompt Pill
        bob_y = math.sin(self._time * 2.2) * (4.0 * mode_sc + 1.0)
        probe_rect = pygame.Rect(
            int(hub_cx - cur_card_w * 0.5),
            int(hub_cy - cur_card_h * 0.5 + bob_y),
            int(cur_card_w),
            int(cur_card_h),
        )
        is_card_hov = (not self.anim.is_retracted) and self._interaction_enabled and probe_rect.collidepoint(mouse)
        self.anim.update_main_hover(is_card_hov)

        disp_actor = self._displayed_actor
        is_disp_confirmed = self.mechanic.is_actor_confirmed(disp_actor)
        action_prompt = self._resolve_main_card_prompt(world, disp_actor, effective_ability_idx, is_card_hov)
        card_center = (hub_cx + mst.offset_x, hub_cy + bob_y + mst.offset_y)
        effective_scale = mode_sc * mst.scale
        main_alpha_mult = max(0.0, min(1.0, mst.alpha / 255.0))
        rad = math.radians(-mst.angle)
        sin_a, cos_a = math.sin(rad), math.cos(rad)

        if mst.alpha > 2.0:
            base_card, main_tex_key = self.bakery.build_main_card(
                disp_actor, self.MAIN_CARD_W, self.MAIN_CARD_H, is_card_hov, is_confirmed=is_disp_confirmed,
            )
            card_draw_rect = self._blit_card_with_effects(
                surf, gl, base_card, ("main", *main_tex_key),
                card_center, mst.angle, effective_scale, mst.alpha, mst.sheen_pos, 24,
            )
            self.tarot_card_rect = card_draw_rect if not self.anim.is_retracted else pygame.Rect(0, 0, 0, 0)

            if action_prompt:
                pill_w, pill_h = (self.MAIN_CARD_W - 56) - 24, 28
                pill_surf, pill_key = self.bakery.get_prompt_pill(
                    pill_w, pill_h, action_prompt, is_card_hov, is_disp_confirmed,
                )
                local_py = (self.MAIN_CARD_H * 0.5 - 128.0) * effective_scale
                pill_cx = card_center[0] - local_py * sin_a
                pill_cy = card_center[1] + local_py * cos_a
                if gl is not None:
                    pill_tex = gl.surface_to_texture(pill_surf, cache_key=("tarot_prompt_pill", *pill_key))
                    self._gl_draw_rotated_texture(
                        gl, pill_tex, (pill_cx, pill_cy), float(pill_w), float(pill_h),
                        mst.angle, effective_scale, main_alpha_mult,
                    )
                else:
                    rot_pill = self.bakery.get_rotozoom(pill_surf, mst.angle, effective_scale)
                    surf.blit(rot_pill, rot_pill.get_rect(center=(int(pill_cx), int(pill_cy))).topleft)
        else:
            self.tarot_card_rect = pygame.Rect(0, 0, 0, 0)

        # Permata Puncak Kartu Tarot
        top_offset_y = -(self.MAIN_CARD_H * effective_scale * 0.5)
        crest_x = card_center[0] - top_offset_y * sin_a
        crest_y = card_center[1] + top_offset_y * cos_a
        if mst.alpha > 16.0:
            star_r = max(10.0, 19.0 * max(0.58, mode_sc * 1.15))
            self._prim.draw_star(surf, gl, crest_x, crest_y, star_r, fill=(255, 246, 206), border=PALETTE["border_gold"], alpha_mult=main_alpha_mult)

        # Partikel Burst
        if self.anim.burst_particles:
            colors = self._BURST_COLORS
            n_cols = len(colors)
            for p in self.anim.burst_particles:
                ox = p.ox if p.has_origin else card_center[0]
                oy = p.oy if p.has_origin else card_center[1]
                self._prim.draw_star(
                    surf, gl, ox + p.x, oy + p.y, p.size * p.life,
                    fill=colors[p.color_idx % n_cols],
                    alpha_mult=max(0.0, min(1.0, p.life)),
                )

        # AP Callout Badge (mengikuti skala kartu)
        if mst.alpha > 20.0:
            ap_val = selected_actor.ap if selected_actor is not None else 0
            if is_combat and 0 <= effective_ability_idx < len(self.active_loadout):
                cost_val = self.active_loadout[effective_ability_idx].cost
                badge_num = cost_val if cost_val > 0 else ap_val
            else:
                badge_num = ap_val
            badge_eff_scale = mst.badge_scale * max(0.56, mode_sc * 1.05)
            self._draw_ap_callout_badge(surf, gl, (crest_x, crest_y), badge_num, badge_eff_scale, alpha_mult=main_alpha_mult)

        # Star Counter hanya tampil saat In-Combat (atau bila kartu cukup besar)
        if is_combat or mode_sc > 0.52:
            counter_alpha = max(0.0, min(1.0, (mode_sc - 0.40) / 0.40)) if not is_combat else 1.0
            if counter_alpha > 0.05:
                counter_y = int(sh - 48 + mst.offset_y * 0.25)
                if counter_y < sh:
                    self._draw_sp_star_counter(
                        surf, gl, int(hub_cx - 114), counter_y,
                        energy_pool=self.squad_energy, energy_gen=self.squad_energy_gen,
                        stars_available=self.stars_remaining_this_turn, stars_limit=self.state.turn_star_limit,
                    )