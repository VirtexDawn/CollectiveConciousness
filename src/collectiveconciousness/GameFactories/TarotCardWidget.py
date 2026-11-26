from __future__ import annotations

from collections import OrderedDict
import math
import random
import pygame
from typing import Any, Dict, List, Optional, Tuple
from ..Factories.UIFactory import (
    PALETTE,
    AssetCache,
    RenderCache,
    draw_diamond_pip,
    get_gl_renderer,
)
from ..WorldFactories.WorldConstruct import StageActor, WorldConstruct
from .GameMechanic import (
    CombatState,
    ConfirmedAction,
    LoadoutCardData,
    TurnEconomy,
)

try:
    from ..Factories.TweenService import (
        TweenServiceClass,
        TweenInfo,
        EasingStyle,
        EasingDirection,
    )
except ImportError:
    try:
        from ..Factories.TweenService import (
            TweenServiceClass,
            TweenInfo,
            EasingStyle,
            EasingDirection,
        )
    except ImportError:
        from ..TweenService import (
            TweenServiceClass,
            TweenInfo,
            EasingStyle,
            EasingDirection,
        )


ARCANA_TITLES: List[Tuple[str, str]] = [
    ("0", "THE FOOL"),
    ("I", "THE MAGICIAN"),
    ("II", "HIGH PRIESTESS"),
    ("III", "THE EMPRESS"),
    ("IV", "THE EMPEROR"),
    ("V", "THE HIEROPHANT"),
    ("VI", "THE LOVERS"),
    ("VII", "THE CHARIOT"),
    ("VIII", "STRENGTH"),
    ("IX", "THE HERMIT"),
    ("X", "WHEEL OF FORTUNE"),
    ("XI", "JUSTICE"),
    ("XII", "THE HANGED ONE"),
    ("XIII", "DEATH"),
    ("XIV", "TEMPERANCE"),
    ("XV", "THE DEVIL"),
    ("XVI", "THE TOWER"),
    ("XVII", "THE STAR"),
    ("XVIII", "THE MOON"),
    ("XIX", "THE SUN"),
    ("XX", "JUDGEMENT"),
    ("XXI", "THE WORLD"),
]

CATEGORY_STYLES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "melee": {"color": (222, 68, 76), "accent": (255, 206, 138)},
    "ranged": {"color": (58, 138, 228), "accent": (156, 224, 255)},
    "support": {"color": (48, 184, 136), "accent": (178, 250, 216)},
    "default": {"color": (218, 170, 64), "accent": (255, 238, 176)},
}


class _MainCardAnimState:
    """State animasi kartu Tarot utama 2x yang dikendalikan penuh oleh TweenService."""

    def __init__(self):
        self.offset_x: float = 0.0
        self.offset_y: float = 0.0
        self.angle: float = -4.0
        self.scale: float = 1.0
        self.alpha: float = 255.0
        self.sheen_pos: float = -0.8
        self.badge_scale: float = 1.0
        self.target_angle: float = -4.0
        self.target_scale: float = 1.0


class _MiniCardAnimState:
    """State properti per-kartu loadout mini yang diinterpolasi halus oleh TweenService."""

    def __init__(self):
        self.offset_x: float = 0.0
        self.offset_y: float = 220.0
        self.angle: float = 0.0
        self.scale: float = 0.72
        self.alpha: float = 0.0
        self.glow_alpha: float = 0.0
        self.sheen_pos: float = -0.8
        self.target_ox: float = 0.0
        self.target_oy: float = 0.0
        self.target_angle: float = 0.0
        self.target_scale: float = 1.0


def _resolve_arcana(actor: Optional[StageActor]) -> Tuple[str, str]:
    if actor is None:
        return ("0", "THE FOOL")
    seed_str = f"{actor.unit_key}:{actor.name}"
    idx = sum(ord(ch) * (i + 1) for i, ch in enumerate(seed_str)) % len(ARCANA_TITLES)
    return ARCANA_TITLES[idx]


def _draw_four_point_star(
    surf: pygame.Surface,
    cx: float,
    cy: float,
    outer_r: float,
    inner_r: float,
    fill: Tuple[int, ...],
    border: Optional[Tuple[int, ...]] = None,
):
    pts = [
        (cx, cy - outer_r),
        (cx + inner_r, cy - inner_r),
        (cx + outer_r, cy),
        (cx + inner_r, cy + inner_r),
        (cx, cy + outer_r),
        (cx - inner_r, cy + inner_r),
        (cx - outer_r, cy),
        (cx - inner_r, cy - inner_r),
    ]
    pygame.draw.polygon(surf, fill, pts)
    if border is not None:
        pygame.draw.polygon(surf, border, pts, width=1)


def _wrap_card_lines(text: str, size: int, max_width: int, max_lines: int = 2) -> List[str]:
    words = text.split()
    if not words:
        return []
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        if RenderCache.text(cand, size=size, bold=False).get_width() <= max_width:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    if len(lines) < max_lines:
        lines.append(cur)
    return lines[:max_lines]


class TarotCardWidget:
    """
    Widget Visual Kartu Tarot Karakter 2x + Kipas Kartu Loadout 2x.
    Mendukung ModernGL GPU-Direct Instanced Rendering dengan fallback otomatis ke CPU Surface.
    """

    MAIN_CARD_W: int = 364
    MAIN_CARD_H: int = 520
    MINI_CARD_W: int = 236
    MINI_CARD_H: int = 336

    _MAX_CARD_CACHE: int = 48
    _MAX_MINI_CACHE: int = 96
    _MAX_ROTOZOOM_CACHE: int = 512
    _MAX_SHEEN_CACHE: int = 96
    _MAX_BADGE_CACHE: int = 32

    HALF_SINK_OFFSET_Y: float = 156.0
    SINK_OFFSET_Y: float = 258.0
    RETRACT_MAIN_OFFSET_Y: float = 610.0
    RETRACT_MINI_OFFSET_Y: float = 440.0

    def __init__(self, mechanic: Optional[TurnEconomy] = None):
        self.mechanic: TurnEconomy = mechanic or TurnEconomy()
        self._bind_mechanic_hooks()

        self._time: float = 0.0
        self._last_ticks: int = pygame.time.get_ticks()
        self._tween_service = TweenServiceClass()
        self._is_retracted: bool = False
        self._was_target_selecting: bool = False
        self._interaction_enabled: bool = True
        self._cache_epoch: int = 0

        self._displayed_actor: Optional[StageActor] = None
        self._pending_actor: Optional[StageActor] = None
        self._last_actor_id: Optional[str] = None
        self._main_state = _MainCardAnimState()
        self._was_main_hovered: bool = False

        self._last_ability_idx: int = 0
        self._mini_states: List[_MiniCardAnimState] = []
        self._fan_signature: str = ""
        self._last_hovered_idx: Optional[int] = None
        self._last_focus_idx: Optional[int] = None
        self._last_base_angles: List[float] = []
        self._last_card_centers: List[Tuple[float, float]] = []
        self._star_shake_timer: float = 0.0

        self._burst_particles: List[Dict[str, float]] = []
        self._card_surface_cache: "OrderedDict[Tuple[str, str, str, bool, bool, str, int, int], pygame.Surface]" = OrderedDict()
        self._mini_surface_cache: "OrderedDict[Tuple[int, int, bool, bool, str], pygame.Surface]" = OrderedDict()
        self._rotozoom_cache: "OrderedDict[Tuple[int, float, float], pygame.Surface]" = OrderedDict()
        self._sheen_surface_cache: "OrderedDict[Tuple[int, int, int, int], pygame.Surface]" = OrderedDict()
        self._ap_badge_cache: "OrderedDict[Tuple[int, float], pygame.Surface]" = OrderedDict()
        self._halo_base_cache: Optional[pygame.Surface] = None
        self._mini_glow_base_cache: Optional[pygame.Surface] = None
        self._medallion_cache: Dict[int, pygame.Surface] = {}
        self._star_white_cache: Optional[pygame.Surface] = None

        self.tarot_card_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.ability_rects: List[Tuple[int, pygame.Rect]] = []
        self.active_loadout: List[LoadoutCardData] = []

    def _bind_mechanic_hooks(self):
        self.mechanic.on_loadout_invalidated = self._on_loadout_invalidated
        self.mechanic.on_action_confirmed = self._on_action_confirmed
        self.mechanic.on_turn_started = self._on_turn_started
        self.mechanic.on_insufficient_energy = self._trigger_star_shake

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

    @staticmethod
    def _lru_get(cache: "OrderedDict[Any, Any]", key: Any) -> Optional[Any]:
        val = cache.get(key)
        if val is not None:
            cache.move_to_end(key)
        return val

    @staticmethod
    def _lru_put(cache: "OrderedDict[Any, Any]", key: Any, val: Any, max_items: int):
        cache[key] = val
        cache.move_to_end(key)
        while len(cache) > max_items:
            cache.popitem(last=False)

    def set_interaction_enabled(self, enabled: bool):
        self._interaction_enabled = bool(enabled)

    def on_resize(self, _bounds: Tuple[int, int]):
        self._last_hovered_idx = None
        self._was_main_hovered = False

    def _on_loadout_invalidated(self):
        self._cache_epoch += 1
        self._mini_surface_cache.clear()
        self._rotozoom_cache.clear()
        self._fan_signature = ""

    def _trigger_star_shake(self):
        self._star_shake_timer = 0.34

    def _on_turn_started(self, _turn_number: int):
        self._fan_signature = ""
        self._was_target_selecting = False
        self.set_retracted(False)
        self._tween_service.Sequence(
            self._tween_service.Create(
                self._main_state,
                TweenInfo(0.14, EasingStyle.Quad, EasingDirection.Out),
                {"badge_scale": 1.18},
            ),
            self._tween_service.Create(
                self._main_state,
                TweenInfo(0.28, EasingStyle.Quart, EasingDirection.Out),
                {"badge_scale": 1.0},
            ),
        ).Play()
        self._spawn_burst(count=18, speed_scale=1.1)

    def _on_action_confirmed(self, _actor: StageActor, confirmed: ConfirmedAction):
        self._was_target_selecting = False
        self._play_confirm_animation(confirmed.ability_idx)

    # ==========================================================================
    # TARGET SELECTION HALF SINK-IN (MINI CARDS ONLY; MAIN TAROT CARD STAYS UP)
    # ==========================================================================
    def _sync_target_selection_sink_state(self, selected_ability_idx: int):
        is_selecting = bool(self.state.target_selection.is_selecting) and not self._is_retracted
        if is_selecting == self._was_target_selecting:
            return
        self._was_target_selecting = is_selecting

        if self._is_retracted or not self._mini_states:
            return

        confirmed_idx = self.mechanic.get_confirmed_ability_idx(self._displayed_actor)
        if confirmed_idx is not None:
            return

        for i, st in enumerate(self._mini_states):
            self._tween_service.CancelTweensOnInstance(st)
            fan_ang = self._last_base_angles[i] if i < len(self._last_base_angles) else 0.0
            is_sel = i == selected_ability_idx

            if is_selecting:
                goal_oy = self.HALF_SINK_OFFSET_Y
                goal_sc = 0.90
                goal_ang = fan_ang * 0.35
                goal_alpha = 235.0 if is_sel else 190.0
                goal_glow = 110.0 if is_sel else 0.0
                info = TweenInfo(0.26, EasingStyle.Quint, EasingDirection.Out)
            else:
                goal_oy = -36.0 if is_sel else 0.0
                goal_sc = 1.05 if is_sel else 1.0
                goal_ang = fan_ang * 0.22 if is_sel else fan_ang
                goal_alpha = 255.0
                goal_glow = 140.0 if is_sel else 0.0
                info = TweenInfo(0.28, EasingStyle.Quint, EasingDirection.Out)

            st.target_ox = 0.0
            st.target_oy = goal_oy
            st.target_angle = goal_ang
            st.target_scale = goal_sc
            self._tween_service.Create(
                st,
                info,
                {
                    "offset_x": 0.0,
                    "offset_y": goal_oy,
                    "angle": goal_ang,
                    "scale": goal_sc,
                    "alpha": goal_alpha,
                    "glow_alpha": goal_glow,
                },
            ).Play()

    # ==========================================================================
    # FULL RETRACT / RESTORE ALL TAROT CARDS (EXECUTION PHASE)
    # ==========================================================================
    def set_retracted(self, retracted: bool):
        """Menarik ke bawah seluruh kartu Tarot (utama + loadout mini) saat menjalankan aksi, atau menaikkannya kembali."""
        target_state = bool(retracted)
        if self._is_retracted == target_state:
            return
        self._is_retracted = target_state

        mst = self._main_state
        self._tween_service.CancelTweensOnInstance(mst)

        if target_state:
            self._was_main_hovered = False
            mst.target_angle = 0.0
            mst.target_scale = 0.92
            self._tween_service.Create(
                mst,
                TweenInfo(0.26, EasingStyle.Cubic, EasingDirection.In),
                {
                    "offset_x": 0.0,
                    "offset_y": self.RETRACT_MAIN_OFFSET_Y,
                    "angle": 0.0,
                    "scale": 0.92,
                    "alpha": 0.0,
                },
            ).Play()

            for i, st in enumerate(self._mini_states):
                self._tween_service.CancelTweensOnInstance(st)
                st.target_ox = 0.0
                st.target_oy = self.RETRACT_MINI_OFFSET_Y
                st.target_angle = 0.0
                st.target_scale = 0.82
                self._tween_service.Create(
                    st,
                    TweenInfo(0.24, EasingStyle.Cubic, EasingDirection.In, delay_time=i * 0.018),
                    {
                        "offset_x": 0.0,
                        "offset_y": self.RETRACT_MINI_OFFSET_Y,
                        "angle": 0.0,
                        "scale": 0.82,
                        "alpha": 0.0,
                        "glow_alpha": 0.0,
                    },
                ).Play()
        else:
            mst.target_angle = -4.0
            mst.target_scale = 1.0
            self._tween_service.Create(
                mst,
                TweenInfo(0.34, EasingStyle.Quint, EasingDirection.Out),
                {
                    "offset_x": 0.0,
                    "offset_y": 0.0,
                    "angle": -4.0,
                    "scale": 1.0,
                    "alpha": 255.0,
                },
            ).Play()

            confirmed_idx = self.mechanic.get_confirmed_ability_idx(self._displayed_actor)
            sel_idx = self.mechanic.get_actor_selected_ability_idx(self._displayed_actor)
            is_selecting = bool(self.state.target_selection.is_selecting)
            self._was_target_selecting = is_selecting

            for i, st in enumerate(self._mini_states):
                self._tween_service.CancelTweensOnInstance(st)
                fan_ang = self._last_base_angles[i] if i < len(self._last_base_angles) else 0.0
                if confirmed_idx is not None:
                    is_conf = i == confirmed_idx
                    goal_oy = -48.0 if is_conf else self.SINK_OFFSET_Y
                    goal_sc = 1.09 if is_conf else 0.85
                    goal_alpha = 255.0 if is_conf else 125.0
                    goal_glow = 195.0 if is_conf else 0.0
                    goal_ang = 0.0
                elif is_selecting:
                    is_sel = i == sel_idx
                    goal_oy = self.HALF_SINK_OFFSET_Y
                    goal_sc = 0.90
                    goal_alpha = 235.0 if is_sel else 190.0
                    goal_glow = 110.0 if is_sel else 0.0
                    goal_ang = fan_ang * 0.35
                else:
                    is_sel = i == sel_idx
                    goal_oy = -36.0 if is_sel else 0.0
                    goal_sc = 1.05 if is_sel else 1.0
                    goal_alpha = 255.0
                    goal_glow = 140.0 if is_sel else 0.0
                    goal_ang = fan_ang * 0.22 if is_sel else fan_ang

                st.target_ox = 0.0
                st.target_oy = goal_oy
                st.target_angle = goal_ang
                st.target_scale = goal_sc
                self._tween_service.Create(
                    st,
                    TweenInfo(0.34, EasingStyle.Quint, EasingDirection.Out, delay_time=i * 0.025),
                    {
                        "offset_x": 0.0,
                        "offset_y": goal_oy,
                        "angle": goal_ang,
                        "scale": goal_sc,
                        "alpha": goal_alpha,
                        "glow_alpha": goal_glow,
                    },
                ).Play()

    # ==========================================================================
    # TWEENSERVICE CHOREOGRAPHY: MAIN TAROT (2X) & MINI LOADOUT TAROTS (2X)
    # ==========================================================================
    def _play_confirm_animation(self, confirmed_idx: int):
        """Animasi Confirm: kartu terpilih melonjak & bersinar, kartu sisanya mendelep ke bawah."""
        mst = self._main_state
        self._tween_service.CancelTweensOnInstance(mst)
        mst.sheen_pos = -0.6
        self._tween_service.Sequence(
            self._tween_service.Create(
                mst,
                TweenInfo(0.13, EasingStyle.Quad, EasingDirection.Out),
                {"scale": 1.07, "angle": 0.0, "badge_scale": 1.24},
            ),
            self._tween_service.Create(
                mst,
                TweenInfo(0.30, EasingStyle.Quint, EasingDirection.Out),
                {"scale": 1.0, "angle": -4.0, "badge_scale": 1.0},
            ),
        ).Play()
        self._tween_service.Create(
            mst,
            TweenInfo(0.52, EasingStyle.Cubic, EasingDirection.Out),
            {"sheen_pos": 1.75},
        ).Play()

        n = len(self._mini_states)
        for i, st in enumerate(self._mini_states):
            self._tween_service.CancelTweensOnInstance(st)
            if i == confirmed_idx:
                st.target_ox = 0.0
                st.target_oy = -48.0
                st.target_angle = 0.0
                st.target_scale = 1.09
                st.sheen_pos = -0.6

                surge_tw = self._tween_service.Create(
                    st,
                    TweenInfo(0.18, EasingStyle.Quad, EasingDirection.Out),
                    {
                        "offset_x": 0.0,
                        "offset_y": -92.0,
                        "angle": 0.0,
                        "scale": 1.18,
                        "alpha": 255.0,
                        "glow_alpha": 255.0,
                    },
                )
                settle_tw = self._tween_service.Create(
                    st,
                    TweenInfo(0.34, EasingStyle.Quint, EasingDirection.Out),
                    {
                        "offset_x": 0.0,
                        "offset_y": -48.0,
                        "angle": 0.0,
                        "scale": 1.09,
                        "alpha": 255.0,
                        "glow_alpha": 195.0,
                    },
                )
                self._tween_service.Sequence(surge_tw, settle_tw).Play()
                self._tween_service.Create(
                    st,
                    TweenInfo(0.55, EasingStyle.Cubic, EasingDirection.Out),
                    {"sheen_pos": 1.75},
                ).Play()

                if i < len(self._last_card_centers):
                    cx, cy = self._last_card_centers[i]
                    self._spawn_burst(count=24, speed_scale=1.25, origin=(cx, cy))
            else:
                st.target_ox = 0.0
                st.target_oy = self.SINK_OFFSET_Y
                st.target_angle = 0.0
                st.target_scale = 0.85
                delay = abs(i - confirmed_idx) * 0.04
                self._tween_service.Create(
                    st,
                    TweenInfo(0.42, EasingStyle.Back, EasingDirection.In, delay_time=delay),
                    {
                        "offset_x": 0.0,
                        "offset_y": self.SINK_OFFSET_Y,
                        "angle": 0.0,
                        "scale": 0.85,
                        "alpha": 125.0,
                        "glow_alpha": 0.0,
                    },
                ).Play()

        if n == 0:
            self._spawn_burst(count=20, speed_scale=1.15)

    def _animate_main_card_draw(self, new_actor: Optional[StageActor]):
        st = self._main_state
        self._tween_service.CancelTweensOnInstance(st)

        if self._is_retracted:
            self._displayed_actor = new_actor
            st.offset_x = 0.0
            st.offset_y = self.RETRACT_MAIN_OFFSET_Y
            st.angle = 0.0
            st.scale = 0.92
            st.alpha = 0.0
            return

        def _play_draw_in():
            self._displayed_actor = new_actor
            if self._is_retracted:
                st.offset_x = 0.0
                st.offset_y = self.RETRACT_MAIN_OFFSET_Y
                st.angle = 0.0
                st.scale = 0.92
                st.alpha = 0.0
                return

            st.offset_x = 42.0
            st.offset_y = 115.0
            st.angle = -13.5
            st.scale = 0.84
            st.alpha = 20.0
            st.sheen_pos = -0.7
            st.target_angle = -4.0
            st.target_scale = 1.0

            draw_in_tw = self._tween_service.Create(
                st,
                TweenInfo(0.48, EasingStyle.Quint, EasingDirection.Out),
                {
                    "offset_x": 0.0,
                    "offset_y": 0.0,
                    "angle": -4.0,
                    "scale": 1.0,
                    "alpha": 255.0,
                },
            )
            sheen_tw = self._tween_service.Create(
                st,
                TweenInfo(0.55, EasingStyle.Cubic, EasingDirection.Out, delay_time=0.08),
                {"sheen_pos": 1.75},
            )
            draw_in_tw.Play()
            sheen_tw.Play()

        if self._displayed_actor is None:
            _play_draw_in()
            return

        tuck_out_tw = self._tween_service.Create(
            st,
            TweenInfo(0.15, EasingStyle.Quad, EasingDirection.In),
            {
                "offset_x": 28.0,
                "offset_y": 64.0,
                "angle": -11.0,
                "scale": 0.88,
                "alpha": 35.0,
            },
        )
        tuck_out_tw.Completed.Once(lambda _state: _play_draw_in())
        tuck_out_tw.Play()

    def _deal_mini_cards_with_tween(
        self,
        loadout: List[LoadoutCardData],
        selected_ability_idx: int,
        confirmed_idx: Optional[int] = None,
    ):
        n = len(loadout)
        self._mini_states = [_MiniCardAnimState() for _ in range(n)]
        self._last_hovered_idx = None
        self._last_focus_idx = None

        if self._is_retracted:
            for st in self._mini_states:
                st.offset_x = 0.0
                st.offset_y = self.RETRACT_MINI_OFFSET_Y
                st.angle = 0.0
                st.scale = 0.82
                st.alpha = 0.0
                st.glow_alpha = 0.0
                st.target_ox = 0.0
                st.target_oy = self.RETRACT_MINI_OFFSET_Y
                st.target_angle = 0.0
                st.target_scale = 0.82
            return

        is_selecting = bool(self.state.target_selection.is_selecting)
        self._was_target_selecting = is_selecting

        for i, st in enumerate(self._mini_states):
            rel = i - (n - 1) / 2.0
            fan_angle = -rel * 4.8

            if confirmed_idx is not None:
                is_conf = i == confirmed_idx
                st.offset_x = 0.0
                st.offset_y = 260.0
                st.angle = 0.0
                st.scale = 0.85
                st.alpha = 0.0 if is_conf else 125.0
                st.glow_alpha = 0.0
                st.sheen_pos = -0.8

                if is_conf:
                    st.target_ox = 0.0
                    st.target_oy = -48.0
                    st.target_angle = 0.0
                    st.target_scale = 1.09
                    self._tween_service.Create(
                        st,
                        TweenInfo(0.42, EasingStyle.Quint, EasingDirection.Out),
                        {
                            "offset_x": 0.0,
                            "offset_y": -48.0,
                            "angle": 0.0,
                            "scale": 1.09,
                            "alpha": 255.0,
                            "glow_alpha": 195.0,
                        },
                    ).Play()
                    self._tween_service.Create(
                        st,
                        TweenInfo(0.48, EasingStyle.Cubic, EasingDirection.Out, delay_time=0.14),
                        {"sheen_pos": 1.65},
                    ).Play()
                else:
                    st.target_ox = 0.0
                    st.target_oy = self.SINK_OFFSET_Y
                    st.target_angle = 0.0
                    st.target_scale = 0.85
                    st.offset_y = self.SINK_OFFSET_Y
                    st.alpha = 125.0
                continue

            is_sel = i == selected_ability_idx
            st.offset_x = 180.0 - rel * 24.0
            st.offset_y = 240.0
            st.angle = -16.0
            st.scale = 0.68
            st.alpha = 0.0
            st.glow_alpha = 0.0
            st.sheen_pos = -0.8

            if is_selecting:
                goal_oy = self.HALF_SINK_OFFSET_Y
                goal_ang = fan_angle * 0.35
                goal_sc = 0.90
                goal_alpha = 235.0 if is_sel else 190.0
                goal_glow = 110.0 if is_sel else 0.0
            else:
                goal_oy = -36.0 if is_sel else 0.0
                goal_ang = fan_angle * 0.22 if is_sel else fan_angle
                goal_sc = 1.05 if is_sel else 1.0
                goal_alpha = 255.0
                goal_glow = 140.0 if is_sel else 0.0

            st.target_ox = 0.0
            st.target_oy = goal_oy
            st.target_angle = goal_ang
            st.target_scale = goal_sc

            deal_info = TweenInfo(
                time=0.52,
                easing_style=EasingStyle.Quint,
                easing_direction=EasingDirection.Out,
                delay_time=i * 0.065,
            )
            self._tween_service.Create(
                st,
                deal_info,
                {
                    "offset_x": 0.0,
                    "offset_y": goal_oy,
                    "angle": goal_ang,
                    "scale": goal_sc,
                    "alpha": goal_alpha,
                    "glow_alpha": goal_glow,
                },
            ).Play()

            if is_sel and not is_selecting:
                self._tween_service.Create(
                    st,
                    TweenInfo(0.48, EasingStyle.Cubic, EasingDirection.Out, delay_time=i * 0.065 + 0.16),
                    {"sheen_pos": 1.65},
                ).Play()

    def _update_fan_hover_tweens(
        self,
        base_angles: List[float],
        hovered_idx: Optional[int],
        selected_ability_idx: int,
        confirmed_idx: Optional[int] = None,
    ):
        if self._is_retracted:
            return

        n = len(self._mini_states)
        if n == 0:
            return

        if confirmed_idx is not None:
            for i, st in enumerate(self._mini_states):
                if i == confirmed_idx:
                    is_hov = hovered_idx == i
                    goal_oy = -58.0 if is_hov else -48.0
                    goal_sc = 1.12 if is_hov else 1.09
                    if abs(st.target_oy - goal_oy) > 0.1 or abs(st.target_scale - goal_sc) > 0.004:
                        st.target_ox = 0.0
                        st.target_oy = goal_oy
                        st.target_angle = 0.0
                        st.target_scale = goal_sc
                        self._tween_service.Create(
                            st,
                            TweenInfo(0.22, EasingStyle.Quart, EasingDirection.Out),
                            {
                                "offset_x": 0.0,
                                "offset_y": goal_oy,
                                "angle": 0.0,
                                "scale": goal_sc,
                                "glow_alpha": 225.0 if is_hov else 195.0,
                            },
                        ).Play()
                else:
                    if abs(st.target_oy - self.SINK_OFFSET_Y) > 0.1:
                        st.target_ox = 0.0
                        st.target_oy = self.SINK_OFFSET_Y
                        st.target_angle = 0.0
                        st.target_scale = 0.85
                        self._tween_service.Create(
                            st,
                            TweenInfo(0.32, EasingStyle.Cubic, EasingDirection.Out),
                            {
                                "offset_x": 0.0,
                                "offset_y": self.SINK_OFFSET_Y,
                                "angle": 0.0,
                                "scale": 0.85,
                                "alpha": 125.0,
                                "glow_alpha": 0.0,
                            },
                        ).Play()
            self._last_hovered_idx = hovered_idx
            return

        if self.state.target_selection.is_selecting:
            for i, st in enumerate(self._mini_states):
                is_hov = i == hovered_idx
                is_sel = i == selected_ability_idx
                fan_ang = base_angles[i] if i < len(base_angles) else 0.0
                goal_oy = (self.HALF_SINK_OFFSET_Y - 18.0) if is_hov else self.HALF_SINK_OFFSET_Y
                goal_sc = 0.93 if is_hov else 0.90
                goal_ang = (fan_ang * 0.2) if is_hov else (fan_ang * 0.35)
                goal_alpha = 248.0 if (is_hov or is_sel) else 190.0
                goal_glow = 150.0 if (is_hov or is_sel) else 0.0

                if (
                    abs(st.target_oy - goal_oy) > 0.1
                    or abs(st.target_scale - goal_sc) > 0.004
                    or abs(st.target_angle - goal_ang) > 0.1
                ):
                    st.target_ox = 0.0
                    st.target_oy = goal_oy
                    st.target_angle = goal_ang
                    st.target_scale = goal_sc
                    self._tween_service.Create(
                        st,
                        TweenInfo(0.20, EasingStyle.Quart, EasingDirection.Out),
                        {
                            "offset_x": 0.0,
                            "offset_y": goal_oy,
                            "angle": goal_ang,
                            "scale": goal_sc,
                            "alpha": goal_alpha,
                            "glow_alpha": goal_glow,
                        },
                    ).Play()
            self._last_hovered_idx = hovered_idx
            return

        focus_idx = hovered_idx if hovered_idx is not None else (
            selected_ability_idx if 0 <= selected_ability_idx < n else None
        )

        for i, st in enumerate(self._mini_states):
            is_hov = i == hovered_idx
            is_sel = i == selected_ability_idx
            fan_ang = base_angles[i] if i < len(base_angles) else 0.0

            part_ox = 0.0
            if focus_idx is not None and i != focus_idx:
                part_ox = -28.0 if i < focus_idx else 28.0

            if is_hov:
                goal_oy = -72.0
                goal_ang = 0.0
                goal_sc = 1.11
                goal_glow = 220.0
                info = TweenInfo(0.24, EasingStyle.Quart, EasingDirection.Out)
            elif is_sel:
                goal_oy = -36.0
                goal_ang = fan_ang * 0.22
                goal_sc = 1.05
                goal_glow = 140.0
                info = TweenInfo(0.26, EasingStyle.Quart, EasingDirection.Out)
            else:
                goal_oy = 0.0
                goal_ang = fan_ang
                goal_sc = 1.0
                goal_glow = 0.0
                info = TweenInfo(0.26, EasingStyle.Quart, EasingDirection.Out)

            if (
                abs(st.target_ox - part_ox) > 0.1
                or abs(st.target_oy - goal_oy) > 0.1
                or abs(st.target_angle - goal_ang) > 0.1
                or abs(st.target_scale - goal_sc) > 0.004
            ):
                st.target_ox = part_ox
                st.target_oy = goal_oy
                st.target_angle = goal_ang
                st.target_scale = goal_sc
                self._tween_service.Create(
                    st,
                    info,
                    {
                        "offset_x": part_ox,
                        "offset_y": goal_oy,
                        "angle": goal_ang,
                        "scale": goal_sc,
                        "glow_alpha": goal_glow,
                    },
                ).Play()

            if is_hov and self._last_hovered_idx != i:
                st.sheen_pos = -0.6
                self._tween_service.Create(
                    st,
                    TweenInfo(0.45, EasingStyle.Cubic, EasingDirection.Out),
                    {"sheen_pos": 1.65},
                ).Play()

        self._last_hovered_idx = hovered_idx
        self._last_focus_idx = focus_idx

    def trigger_character_select(self, new_actor: Optional[StageActor]):
        self._pending_actor = new_actor
        self._fan_signature = ""
        self._was_target_selecting = False
        self._animate_main_card_draw(new_actor)
        if not self._is_retracted:
            self._spawn_burst(count=22, speed_scale=1.25)

    def trigger_ability_select(self, ability_idx: int):
        self._last_ability_idx = ability_idx

        self._tween_service.Sequence(
            self._tween_service.Create(
                self._main_state,
                TweenInfo(0.11, EasingStyle.Quad, EasingDirection.Out),
                {"badge_scale": 1.16},
            ),
            self._tween_service.Create(
                self._main_state,
                TweenInfo(0.24, EasingStyle.Quart, EasingDirection.Out),
                {"badge_scale": 1.0},
            ),
        ).Play()

        if 0 <= ability_idx < len(self._mini_states):
            st = self._mini_states[ability_idx]
            if self.state.target_selection.is_selecting:
                st.target_scale = 0.90
                st.target_oy = self.HALF_SINK_OFFSET_Y
                self._tween_service.Create(
                    st,
                    TweenInfo(0.22, EasingStyle.Quart, EasingDirection.Out),
                    {
                        "scale": 0.90,
                        "offset_y": self.HALF_SINK_OFFSET_Y,
                        "glow_alpha": 120.0,
                    },
                ).Play()
                return

            st.target_scale = 1.06
            st.target_oy = -40.0
            st.target_angle = 0.0

            lift_tw = self._tween_service.Create(
                st,
                TweenInfo(0.14, EasingStyle.Quad, EasingDirection.Out),
                {
                    "scale": 1.15,
                    "offset_y": -84.0,
                    "angle": 0.0,
                    "glow_alpha": 245.0,
                },
            )
            settle_tw = self._tween_service.Create(
                st,
                TweenInfo(0.32, EasingStyle.Quint, EasingDirection.Out),
                {
                    "scale": 1.06,
                    "offset_y": -40.0,
                    "glow_alpha": 150.0,
                },
            )
            self._tween_service.Sequence(lift_tw, settle_tw).Play()

            st.sheen_pos = -0.6
            self._tween_service.Create(
                st,
                TweenInfo(0.48, EasingStyle.Cubic, EasingDirection.Out),
                {"sheen_pos": 1.7},
            ).Play()

            if ability_idx < len(self._last_card_centers):
                cx, cy = self._last_card_centers[ability_idx]
                self._spawn_burst(count=14, speed_scale=1.05, origin=(cx, cy))
                return

        self._spawn_burst(count=12, speed_scale=0.95)

    def _spawn_burst(
        self,
        count: int = 16,
        speed_scale: float = 1.0,
        origin: Optional[Tuple[float, float]] = None,
    ):
        for _ in range(count):
            ang = random.uniform(0.0, math.tau)
            spd = random.uniform(70.0, 195.0) * speed_scale
            self._burst_particles.append(
                {
                    "x": 0.0,
                    "y": 0.0,
                    "ox": origin[0] if origin is not None else -1.0,
                    "oy": origin[1] if origin is not None else -1.0,
                    "has_origin": 1.0 if origin is not None else 0.0,
                    "vx": math.cos(ang) * spd,
                    "vy": math.sin(ang) * spd - 26.0,
                    "size": random.uniform(5.0, 10.0),
                    "life": 1.0,
                    "decay": random.uniform(1.5, 2.4),
                    "color_idx": float(random.randrange(4)),
                }
            )

    def update(self, dt: float):
        safe_dt = max(0.0, min(0.05, float(dt)))
        self._time += safe_dt
        self._last_ticks = pygame.time.get_ticks()
        self._tween_service.update(safe_dt)
        if self._star_shake_timer > 0.0:
            self._star_shake_timer = max(0.0, self._star_shake_timer - safe_dt)

        if self._burst_particles:
            alive: List[Dict[str, float]] = []
            for p in self._burst_particles:
                p["life"] -= p["decay"] * safe_dt
                if p["life"] > 0.0:
                    p["x"] += p["vx"] * safe_dt
                    p["y"] += p["vy"] * safe_dt
                    p["vy"] += 135.0 * safe_dt
                    alive.append(p)
            self._burst_particles = alive

    def _sync_tick_fallback(self):
        now = pygame.time.get_ticks()
        delta = (now - self._last_ticks) / 1000.0
        if delta > 0.004:
            self.update(min(0.05, delta))

    # ==========================================================================
    # MODERNGL GPU-DIRECT HELPERS & SURFACE CACHES
    # ==========================================================================
    @staticmethod
    def _compute_rotated_bbox(
        center: Tuple[float, float],
        base_w: float,
        base_h: float,
        angle_deg: float,
        scale: float,
    ) -> pygame.Rect:
        w = float(base_w) * float(scale)
        h = float(base_h) * float(scale)
        rad = abs(math.radians(float(angle_deg)))
        c = abs(math.cos(rad))
        s = abs(math.sin(rad))
        bbox_w = max(1, int(round(w * c + h * s)))
        bbox_h = max(1, int(round(w * s + h * c)))
        return pygame.Rect(
            int(round(float(center[0]) - bbox_w * 0.5)),
            int(round(float(center[1]) - bbox_h * 0.5)),
            bbox_w,
            bbox_h,
        )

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
        tint: Tuple[int, ...] = (255, 255, 255, 255),
        radius: float = 0.0,
    ) -> pygame.Rect:
        w = float(base_w) * float(scale)
        h = float(base_h) * float(scale)
        cx, cy = float(center[0]), float(center[1])
        x = cx - w * 0.5
        y = cy - h * 0.5

        if w > 0.0 and h > 0.0 and alpha_mult > 0.001:
            rot_rad = -math.radians(float(angle_deg))
            a = (tint[3] / 255.0) if len(tint) >= 4 else 1.0
            norm_fill = (
                tint[0] / 255.0,
                tint[1] / 255.0,
                tint[2] / 255.0,
                max(0.0, min(1.0, a * float(alpha_mult))),
            )
            if hasattr(gl, "_push_instance"):
                gl._push_instance(
                    tex=tex,
                    rect=(x, y, w, h),
                    uv=(0.0, 0.0, 1.0, 1.0),
                    fill=norm_fill,
                    border=(0.0, 0.0, 0.0, 0.0),
                    params=(float(radius), 0.0, 1.0, 0.0),
                    extra=(0.0, rot_rad, 0.0, 0.0),
                )
            else:
                gl.draw_texture(tex, x, y, w, h, tint=tint, radius=radius, alpha_mult=alpha_mult)

        return cls._compute_rotated_bbox(center, base_w, base_h, angle_deg, scale)

    def _get_cached_white_star(self) -> pygame.Surface:
        if self._star_white_cache is not None:
            return self._star_white_cache
        sz = 64
        cx, cy = sz * 0.5, sz * 0.5
        surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
        _draw_four_point_star(surf, cx, cy, outer_r=30.0, inner_r=9.6, fill=(255, 255, 255, 255))
        self._star_white_cache = surf
        return surf

    def _gl_draw_four_point_star(
        self,
        gl: Any,
        cx: float,
        cy: float,
        outer_r: float,
        fill: Tuple[int, ...],
        border: Optional[Tuple[int, ...]] = None,
        alpha_mult: float = 1.0,
    ):
        if outer_r <= 0.2 or alpha_mult <= 0.001:
            return
        star_surf = self._get_cached_white_star()
        star_tex = gl.surface_to_texture(star_surf, cache_key=("tarot_star_white",))
        if border is not None:
            bd_d = (outer_r + 1.4) * 2.0
            gl.draw_texture(
                star_tex,
                cx - bd_d * 0.5,
                cy - bd_d * 0.5,
                bd_d,
                bd_d,
                tint=border,
                alpha_mult=alpha_mult,
            )
            inner_d = max(1.0, (outer_r - 0.8) * 2.0)
            gl.draw_texture(
                star_tex,
                cx - inner_d * 0.5,
                cy - inner_d * 0.5,
                inner_d,
                inner_d,
                tint=fill,
                alpha_mult=alpha_mult,
            )
        else:
            d = outer_r * 2.0
            gl.draw_texture(
                star_tex,
                cx - d * 0.5,
                cy - d * 0.5,
                d,
                d,
                tint=fill,
                alpha_mult=alpha_mult,
            )

    def _get_cached_medallion(self, side: int) -> pygame.Surface:
        key = -1 if side < 0 else 1
        cached = self._medallion_cache.get(key)
        if cached is not None:
            return cached
        sz = 64
        cx, cy = sz // 2, sz // 2
        surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
        pygame.draw.circle(surf, (22, 26, 38), (cx, cy), 30)
        pygame.draw.circle(surf, (186, 62, 66) if key < 0 else (58, 118, 206), (cx, cy), 23)
        pygame.draw.circle(surf, PALETTE["border_gold"], (cx, cy), 30, width=2)
        draw_diamond_pip(surf, cx, cy, radius=9, fill=(255, 236, 174), border=PALETTE["border_gold"], active=True)
        self._medallion_cache[key] = surf
        return surf

    def _get_cached_halo(self) -> pygame.Surface:
        if self._halo_base_cache is not None:
            return self._halo_base_cache
        size = 540
        h_cx, h_cy = size // 2, size // 2
        halo = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.circle(halo, (255, 204, 108, 34), (h_cx, h_cy), 235)
        pygame.draw.circle(halo, (226, 84, 78, 24), (h_cx, h_cy), 165)
        for ray_i in range(8):
            ang = ray_i * (math.pi / 4.0)
            rx = h_cx + math.cos(ang) * 255
            ry = h_cy + math.sin(ang) * 255
            pygame.draw.line(halo, (255, 226, 152, 46), (h_cx, h_cy), (int(rx), int(ry)), width=3)
        self._halo_base_cache = halo
        return halo

    def _get_cached_mini_glow(self) -> pygame.Surface:
        if self._mini_glow_base_cache is not None:
            return self._mini_glow_base_cache
        gw = self.MINI_CARD_W + 26
        gh = self.MINI_CARD_H + 26
        glow_surf = pygame.Surface((gw, gh), pygame.SRCALPHA)
        pygame.draw.rect(glow_surf, (255, 214, 118, 90), (0, 0, gw, gh), border_radius=22)
        self._mini_glow_base_cache = glow_surf
        return glow_surf

    def _get_cached_sheen_surface(self, cw: int, ch: int, radius: int, step_idx: int) -> pygame.Surface:
        s_key = (cw, ch, radius, step_idx)
        cached = self._lru_get(self._sheen_surface_cache, s_key)
        if cached is not None:
            return cached

        sheen_pos = -0.45 + (step_idx / 27.0) * 1.90
        sx_line = int(sheen_pos * cw)
        sheen_layer = pygame.Surface((cw, ch), pygame.SRCALPHA)
        poly_sheen = [
            (sx_line - 36, 0),
            (sx_line + 18, 0),
            (sx_line - 44, ch),
            (sx_line - 98, ch),
        ]
        pygame.draw.polygon(sheen_layer, (255, 246, 206, 68), poly_sheen)

        mask = pygame.Surface((cw, ch), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, cw, ch), border_radius=radius)
        sheen_layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)

        self._lru_put(self._sheen_surface_cache, s_key, sheen_layer, self._MAX_SHEEN_CACHE)
        return sheen_layer

    def _build_tarot_card_surface(
        self,
        actor: Optional[StageActor],
        card_w: int,
        card_h: int,
        is_hovered: bool,
        is_confirmed: bool = False,
        action_prompt: str = "",
    ) -> Tuple[pygame.Surface, Tuple[Any, ...]]:
        actor_key = actor.actor_id if actor else "none"
        unit_key = actor.unit_key if actor else "none"
        faction = actor.faction if actor else "player"
        cache_key = (actor_key, unit_key, faction, is_hovered, is_confirmed, action_prompt, card_w, card_h)
        cached = self._lru_get(self._card_surface_cache, cache_key)
        if cached is not None:
            return cached, cache_key

        card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
        roman, arcana_name = _resolve_arcana(actor)

        if actor is not None:
            ac = tuple(max(45, min(255, int(c * 255))) for c in actor.accent_color)
        else:
            ac = PALETTE["accent_gold"]

        suit_col = (
            (226, 70, 78)
            if (actor and actor.faction == "enemy")
            else ((64, 184, 142) if (actor and actor.faction == "npc") else ac)
        )

        pygame.draw.rect(card, (13, 15, 23, 252), (0, 0, card_w, card_h), border_radius=24)

        grad_top = pygame.Surface((card_w - 16, 132), pygame.SRCALPHA)
        grad_top.fill((*suit_col, 48))
        card.blit(grad_top, (8, 8))

        if is_confirmed:
            outer_border = (118, 236, 178) if not is_hovered else (255, 238, 156)
        else:
            outer_border = (255, 232, 142) if is_hovered else PALETTE["border_gold"]

        pygame.draw.rect(card, outer_border, (2, 2, card_w - 4, card_h - 4), width=4, border_radius=24)
        pygame.draw.rect(card, (182, 146, 70, 225), (16, 16, card_w - 32, card_h - 32), width=2, border_radius=18)

        draw_diamond_pip(card, 40, 44, radius=14, fill=suit_col, border=outer_border, active=True)
        draw_diamond_pip(card, card_w - 40, card_h - 44, radius=14, fill=suit_col, border=outer_border, active=True)

        roman_s = RenderCache.text(roman, size=28, color=PALETTE["accent_gold"], bold=True)
        card.blit(roman_s, ((card_w - roman_s.get_width()) // 2, 26))

        pygame.draw.line(card, (196, 158, 78), (64, 44), ((card_w - roman_s.get_width()) // 2 - 18, 44), 2)
        pygame.draw.line(card, (196, 158, 78), ((card_w + roman_s.get_width()) // 2 + 18, 44), (card_w - 64, 44), 2)

        art_x, art_y = 28, 74
        art_w, art_h = card_w - 56, card_h - 178
        art_rect = pygame.Rect(art_x, art_y, art_w, art_h)
        pygame.draw.rect(card, (20, 24, 36), art_rect, border_radius=14)

        portrait_surf = None
        if actor is not None and actor.portrait_path:
            portrait_surf = AssetCache.get_fitted(actor.portrait_path, art_w, art_h)

        if portrait_surf is not None:
            card.blit(portrait_surf, art_rect.topleft)
            fade = pygame.Surface((art_w, 64), pygame.SRCALPHA)
            fade.fill((10, 12, 18, 178))
            card.blit(fade, (art_x, art_rect.bottom - 64))
        else:
            cx_a, cy_a = art_rect.centerx, art_rect.centery
            pygame.draw.circle(card, (*suit_col, 95), (cx_a, cy_a), min(art_w, art_h) // 3, width=3)
            _draw_four_point_star(card, cx_a, cy_a, 62, 18, fill=suit_col, border=outer_border)

        pygame.draw.rect(card, outer_border, art_rect, width=3, border_radius=14)

        if action_prompt:
            pill_w = art_w - 24
            pill_h = 28
            pill_x = art_x + 12
            pill_y = art_rect.bottom - pill_h - 10
            is_targeting_prompt = action_prompt.startswith("SELECT TARGET") or action_prompt.startswith("CONFIRM TARGET")
            if is_confirmed:
                pill_bg = (22, 62, 48, 242)
                pill_bd = (112, 232, 172)
                pill_fg = (210, 255, 232)
            elif is_targeting_prompt:
                pill_bg = (58, 36, 16, 246)
                pill_bd = (255, 214, 96)
                pill_fg = (255, 242, 186)
            elif is_hovered:
                pill_bg = (168, 44, 52, 248)
                pill_bd = (255, 234, 146)
                pill_fg = (255, 250, 224)
            else:
                pill_bg = (26, 20, 32, 238)
                pill_bd = PALETTE["accent_gold"]
                pill_fg = PALETTE["accent_gold"]

            pygame.draw.rect(card, pill_bg, (pill_x, pill_y, pill_w, pill_h), border_radius=7)
            pygame.draw.rect(card, pill_bd, (pill_x, pill_y, pill_w, pill_h), width=2, border_radius=7)
            pr_s = RenderCache.text(action_prompt, size=11, color=pill_fg, bold=True, max_width=pill_w - 16)
            card.blit(pr_s, (pill_x + (pill_w - pr_s.get_width()) // 2, pill_y + (pill_h - pr_s.get_height()) // 2))

        banner_h = 68
        banner_y = card_h - banner_h - 24
        pygame.draw.rect(card, (20, 24, 36, 248), (24, banner_y, card_w - 48, banner_h), border_radius=10)
        pygame.draw.rect(card, (196, 158, 78), (24, banner_y, card_w - 48, banner_h), width=2, border_radius=10)

        arc_s = RenderCache.text(arcana_name, size=16, color=PALETTE["accent_gold"], bold=True, max_width=card_w - 64)
        card.blit(arc_s, ((card_w - arc_s.get_width()) // 2, banner_y + 8))

        char_label = actor.name if actor is not None else "NO OPERATIVE"
        name_s = RenderCache.text(char_label, size=22, color=PALETTE["text_primary"], bold=True, max_width=card_w - 58)
        card.blit(name_s, ((card_w - name_s.get_width()) // 2, banner_y + 32))

        self._lru_put(self._card_surface_cache, cache_key, card, self._MAX_CARD_CACHE)
        return card, cache_key

    def _build_mini_loadout_tarot_surface(
        self,
        item: LoadoutCardData,
        slot_idx: int,
        cw: int,
        ch: int,
        is_selected: bool,
        is_hovered: bool,
        is_affordable: bool = True,
        lock_reason: str = "",
        is_confirmed_card: bool = False,
    ) -> Tuple[pygame.Surface, Tuple[Any, ...]]:
        state_tag = "CONFIRMED" if is_confirmed_card else ("" if is_affordable else lock_reason)
        c_key = (item.ability_id, slot_idx, is_selected, is_hovered, state_tag)
        cached = self._lru_get(self._mini_surface_cache, c_key)
        if cached is not None:
            return cached, c_key

        style = CATEGORY_STYLES.get(item.category.lower(), CATEGORY_STYLES["default"])
        s_col = style["color"]
        a_col = style["accent"]

        surf = pygame.Surface((cw, ch), pygame.SRCALPHA)

        bg_col = (20, 24, 38, 254) if (is_selected or is_hovered or is_confirmed_card) else (13, 16, 25, 250)
        pygame.draw.rect(surf, bg_col, (0, 0, cw, ch), border_radius=16)

        top_tint = pygame.Surface((cw - 12, 86), pygame.SRCALPHA)
        top_tint.fill((*s_col, 64 if is_confirmed_card else (56 if (is_selected or is_hovered) else 38)))
        surf.blit(top_tint, (6, 6))

        if is_confirmed_card:
            border_col = (122, 242, 182)
        elif not is_affordable:
            border_col = (146, 68, 74)
        else:
            border_col = (255, 236, 148) if (is_selected or is_hovered) else PALETTE["border_gold"]

        pygame.draw.rect(surf, border_col, (1, 1, cw - 2, ch - 2), width=3, border_radius=16)
        pygame.draw.rect(surf, (*s_col, 175), (10, 10, cw - 20, ch - 20), width=1, border_radius=11)

        draw_diamond_pip(surf, 22, ch - 22, radius=6, fill=s_col, border=border_col, active=True)
        draw_diamond_pip(surf, cw - 22, ch - 22, radius=6, fill=s_col, border=border_col, active=True)

        pip_fill = s_col if (is_affordable or is_confirmed_card) else (138, 36, 44)
        pip_border = (255, 240, 178) if (is_affordable or is_confirmed_card) else (235, 118, 124)
        draw_diamond_pip(surf, 32, 32, radius=18, fill=pip_fill, border=pip_border, active=True)
        cost_col = (255, 252, 236) if (is_affordable or is_confirmed_card) else (255, 148, 154)
        cost_s = RenderCache.text(str(item.cost), size=18, color=cost_col, bold=True)
        surf.blit(cost_s, (32 - cost_s.get_width() // 2, 32 - cost_s.get_height() // 2))

        cat_s = RenderCache.text(item.category.upper(), size=12, color=a_col, bold=True)
        surf.blit(cat_s, ((cw - cat_s.get_width()) // 2, 24))
        pygame.draw.line(surf, (196, 158, 78, 170), (58, 32), ((cw - cat_s.get_width()) // 2 - 8, 32), 1)
        pygame.draw.line(surf, (196, 158, 78, 170), ((cw + cat_s.get_width()) // 2 + 8, 32), (cw - 56, 32), 1)

        key_s = RenderCache.text(f"[{slot_idx + 1}]", size=13, color=PALETTE["accent_gold"], bold=True)
        surf.blit(key_s, (cw - key_s.get_width() - 18, 22))

        emblem_cy = 104
        pygame.draw.circle(surf, (*s_col, 48), (cw // 2, emblem_cy), 42)
        pygame.draw.circle(surf, (*a_col, 150), (cw // 2, emblem_cy), 42, width=2)
        pygame.draw.circle(surf, (196, 158, 78, 140), (cw // 2, emblem_cy), 31, width=1)
        _draw_four_point_star(surf, cw // 2, emblem_cy, 26, 8.5, fill=s_col, border=(255, 242, 192))

        name_box_y = 160
        pygame.draw.rect(surf, (22, 26, 40, 246), (16, name_box_y, cw - 32, 38), border_radius=7)
        pygame.draw.rect(surf, border_col, (16, name_box_y, cw - 32, 38), width=1, border_radius=7)
        name_s = RenderCache.text(item.name, size=15, color=PALETTE["text_primary"], bold=True, max_width=cw - 42)
        surf.blit(name_s, ((cw - name_s.get_width()) // 2, name_box_y + (38 - name_s.get_height()) // 2))

        stat_label = f"{item.stat_line}  •  PEN {item.penetration}" if item.penetration > 0 else item.stat_line
        stat_s = RenderCache.text(stat_label, size=14, color=PALETTE["accent_gold"], bold=True, max_width=cw - 28)
        surf.blit(stat_s, ((cw - stat_s.get_width()) // 2, 208))

        desc_rect = pygame.Rect(16, 234, cw - 32, 60)
        pygame.draw.rect(surf, (17, 20, 32, 220), desc_rect, border_radius=6)
        pygame.draw.rect(surf, (132, 112, 66, 130), desc_rect, width=1, border_radius=6)
        lines = _wrap_card_lines(item.description, size=12, max_width=cw - 46, max_lines=2)
        line_h = 18
        start_ly = desc_rect.centery - (len(lines) * line_h) // 2
        for li, line_txt in enumerate(lines):
            ls = RenderCache.text(line_txt, size=12, color=PALETTE["text_secondary"], bold=False, max_width=cw - 44)
            surf.blit(ls, ((cw - ls.get_width()) // 2, start_ly + li * line_h))

        tgt_s = RenderCache.text(f"TARGET // {item.target_label}", size=10, color=PALETTE["text_muted"], bold=True)
        surf.blit(tgt_s, ((cw - tgt_s.get_width()) // 2, ch - 28))

        if is_confirmed_card:
            stamp_s = RenderCache.text("CONFIRMED", size=12, color=(212, 255, 232), bold=True)
            badge_rect = pygame.Rect((cw - stamp_s.get_width() - 24) // 2, 124, stamp_s.get_width() + 24, 24)
            pygame.draw.rect(surf, (20, 66, 50, 245), badge_rect, border_radius=6)
            pygame.draw.rect(surf, (118, 242, 182), badge_rect, width=2, border_radius=6)
            surf.blit(stamp_s, (badge_rect.x + 12, badge_rect.y + 4))
        elif not is_affordable:
            dim = pygame.Surface((cw, ch), pygame.SRCALPHA)
            pygame.draw.rect(dim, (10, 12, 18, 136), (0, 0, cw, ch), border_radius=16)
            surf.blit(dim, (0, 0))
            badge_label = lock_reason or "LOCKED"
            lock_s = RenderCache.text(badge_label, size=11, color=(255, 138, 144), bold=True)
            badge_rect = pygame.Rect((cw - lock_s.get_width() - 18) // 2, 124, lock_s.get_width() + 18, 22)
            pygame.draw.rect(surf, (46, 16, 22, 240), badge_rect, border_radius=5)
            pygame.draw.rect(surf, (226, 78, 86), badge_rect, width=1, border_radius=5)
            surf.blit(lock_s, (badge_rect.x + 9, badge_rect.y + 4))

        self._lru_put(self._mini_surface_cache, c_key, surf, self._MAX_MINI_CACHE)
        return surf, c_key

    def _get_cached_rotozoom(self, base_surf: pygame.Surface, angle: float, scale: float) -> pygame.Surface:
        q_angle = round(angle * 2.0) * 0.5
        q_scale = round(scale * 50.0) * 0.02
        rz_key = (id(base_surf), q_angle, q_scale)
        cached = self._lru_get(self._rotozoom_cache, rz_key)
        if cached is not None:
            return cached
        rot_surf = pygame.transform.rotozoom(base_surf, q_angle, q_scale)
        self._lru_put(self._rotozoom_cache, rz_key, rot_surf, self._MAX_ROTOZOOM_CACHE)
        return rot_surf

    def _blit_card_with_effects(
        self,
        target_surf: pygame.Surface,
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
        gl = get_gl_renderer()

        if gl is not None:
            card_tex = gl.surface_to_texture(base_surf, cache_key=("tarot_card", *tex_key, self._cache_epoch))
            dest_rect = self._gl_draw_rotated_texture(
                gl=gl,
                tex=card_tex,
                center=center,
                base_w=cw,
                base_h=ch,
                angle_deg=angle,
                scale=scale,
                alpha_mult=alpha_mult,
            )

            if -0.45 < sheen_pos < 1.45 and alpha_mult > 0.04:
                step_idx = max(0, min(27, int(round(((sheen_pos + 0.45) / 1.90) * 27.0))))
                sheen_base = self._get_cached_sheen_surface(cw, ch, corner_radius, step_idx)
                sheen_tex = gl.surface_to_texture(
                    sheen_base,
                    cache_key=("tarot_sheen", cw, ch, corner_radius, step_idx),
                )
                self._gl_draw_rotated_texture(
                    gl=gl,
                    tex=sheen_tex,
                    center=center,
                    base_w=cw,
                    base_h=ch,
                    angle_deg=angle,
                    scale=scale,
                    alpha_mult=alpha_mult,
                )
            return dest_rect

        # Fallback CPU Surface
        int_center = (int(center[0]), int(center[1]))
        rot_surf = self._get_cached_rotozoom(base_surf, angle, scale)
        dest_rect = rot_surf.get_rect(center=int_center)

        needs_alpha = alpha_val < 252.0
        alpha_int = max(0, min(255, int(alpha_val)))

        if needs_alpha:
            rot_surf.set_alpha(alpha_int)
            target_surf.blit(rot_surf, dest_rect.topleft)
            rot_surf.set_alpha(255)
        else:
            target_surf.blit(rot_surf, dest_rect.topleft)

        if -0.45 < sheen_pos < 1.45 and alpha_int > 12:
            step_idx = max(0, min(27, int(round(((sheen_pos + 0.45) / 1.90) * 27.0))))
            sheen_base = self._get_cached_sheen_surface(cw, ch, corner_radius, step_idx)
            rot_sheen = self._get_cached_rotozoom(sheen_base, angle, scale)
            if needs_alpha:
                rot_sheen.set_alpha(alpha_int)
                target_surf.blit(rot_sheen, dest_rect.topleft)
                rot_sheen.set_alpha(255)
            else:
                target_surf.blit(rot_sheen, dest_rect.topleft)

        return dest_rect

    def _draw_slay_the_spire_loadout_fan(
        self,
        surf: pygame.Surface,
        bounds: Tuple[int, int],
        actor: Optional[StageActor],
        loadout: List[LoadoutCardData],
        selected_ability_idx: int,
        mouse: Tuple[int, int],
        main_card_left_edge: int,
    ):
        self.ability_rects.clear()
        self._last_card_centers.clear()
        if not loadout:
            return

        _, sh = bounds
        n = len(loadout)
        cw, ch = self.MINI_CARD_W, self.MINI_CARD_H
        confirmed_idx = self.mechanic.get_confirmed_ability_idx(actor)

        sig = (
            f"{actor.actor_id if actor else 'none'}:"
            f"{','.join(str(c.ability_id) for c in loadout)}:"
            f"conf={confirmed_idx}"
        )
        if sig != self._fan_signature or len(self._mini_states) != n:
            self._fan_signature = sig
            self._deal_mini_cards_with_tween(loadout, selected_ability_idx, confirmed_idx=confirmed_idx)

        self._sync_target_selection_sink_state(selected_ability_idx)

        left_bound = 312
        right_bound = max(left_bound + 280, main_card_left_edge - 24)
        fan_cx = (left_bound + right_bound) // 2
        fan_cy = sh - 154

        avail_w = max(260, right_bound - left_bound - 36)
        step_x = min(188.0, max(96.0, avail_w / max(1, n)))

        base_positions: List[Tuple[float, float, float]] = []
        base_angles: List[float] = []
        for i in range(n):
            rel = i - (n - 1) / 2.0
            bx = fan_cx + rel * step_x
            arc_drop_y = (abs(rel) ** 1.65) * 14.0
            by = fan_cy + arc_drop_y
            fang = -rel * 4.8
            base_positions.append((bx, by, fang))
            base_angles.append(fang)
        self._last_base_angles = base_angles

        hovered_idx: Optional[int] = None
        if not self._is_retracted and self._interaction_enabled:
            check_order: List[int] = []
            if confirmed_idx is not None and 0 <= confirmed_idx < n:
                check_order.append(confirmed_idx)
            else:
                if self._last_hovered_idx is not None and 0 <= self._last_hovered_idx < n:
                    check_order.append(self._last_hovered_idx)
                if 0 <= selected_ability_idx < n and selected_ability_idx not in check_order:
                    check_order.append(selected_ability_idx)
                for i in range(n - 1, -1, -1):
                    if i not in check_order:
                        check_order.append(i)

            is_selecting = bool(self.state.target_selection.is_selecting)
            for i in check_order:
                bx, by, _ = base_positions[i]
                st = self._mini_states[i]
                cur_rect = pygame.Rect(
                    int(bx + st.offset_x - (cw * st.scale) * 0.5),
                    int(by + st.offset_y - (ch * st.scale) * 0.5),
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

        self._update_fan_hover_tweens(base_angles, hovered_idx, selected_ability_idx, confirmed_idx=confirmed_idx)

        if confirmed_idx is not None:
            draw_order = [i for i in range(n) if i != confirmed_idx]
            if 0 <= confirmed_idx < n:
                draw_order.append(confirmed_idx)
        else:
            draw_order = [i for i in range(n) if i != selected_ability_idx and i != hovered_idx]
            if 0 <= selected_ability_idx < n and selected_ability_idx != hovered_idx:
                draw_order.append(selected_ability_idx)
            if hovered_idx is not None:
                draw_order.append(hovered_idx)

        computed_rects: Dict[int, pygame.Rect] = {}
        centers_map: Dict[int, Tuple[float, float]] = {}
        glow_base = self._get_cached_mini_glow()
        gl = get_gl_renderer()

        for i in draw_order:
            bx, by, _ = base_positions[i]
            st = self._mini_states[i]
            if st.alpha <= 2.0:
                continue

            is_conf_card = confirmed_idx is not None and i == confirmed_idx
            is_sel = i == selected_ability_idx
            is_hov = i == hovered_idx
            cx = bx + st.offset_x
            cy = by + st.offset_y

            if st.glow_alpha > 4.0 and st.alpha > 120.0:
                glow_alpha_mult = min(90.0, st.glow_alpha * 0.36) / 90.0
                if gl is not None:
                    glow_tex = gl.surface_to_texture(glow_base, cache_key=("tarot_mini_glow",))
                    gw, gh = glow_base.get_size()
                    self._gl_draw_rotated_texture(
                        gl=gl,
                        tex=glow_tex,
                        center=(cx, cy),
                        base_w=gw,
                        base_h=gh,
                        angle_deg=st.angle,
                        scale=st.scale,
                        alpha_mult=glow_alpha_mult,
                    )
                else:
                    rot_glow = self._get_cached_rotozoom(glow_base, st.angle, st.scale)
                    glow_rect = rot_glow.get_rect(center=(int(cx), int(cy)))
                    glow_mod = max(0, min(255, int(glow_alpha_mult * 255.0)))
                    rot_glow.set_alpha(glow_mod)
                    surf.blit(rot_glow, glow_rect.topleft)
                    rot_glow.set_alpha(255)

            card_item = loadout[i]
            if actor is not None and getattr(actor, "hp", 1) <= 0:
                affordable = False
                reason = "0 HP // KO"
            elif confirmed_idx is not None:
                affordable = is_conf_card
                reason = "" if is_conf_card else "SEALED"
            else:
                affordable = self.mechanic.can_use_ability(card_item.cost)
                reason = ""
                if not affordable:
                    reason = "TURN LIMIT" if self.squad_energy >= card_item.cost else "LOW ENERGY"

            card_surf, card_tex_key = self._build_mini_loadout_tarot_surface(
                card_item,
                slot_idx=i,
                cw=cw,
                ch=ch,
                is_selected=is_sel,
                is_hovered=is_hov,
                is_affordable=affordable,
                lock_reason=reason,
                is_confirmed_card=is_conf_card,
            )

            dest_rect = self._blit_card_with_effects(
                target_surf=surf,
                base_surf=card_surf,
                tex_key=("mini", *card_tex_key),
                center=(cx, cy),
                angle=st.angle,
                scale=st.scale,
                alpha_val=st.alpha,
                sheen_pos=st.sheen_pos,
                corner_radius=16,
            )
            if not self._is_retracted and st.alpha > 20.0:
                computed_rects[i] = dest_rect
            centers_map[i] = (cx, cy)

        for i in range(n):
            if i in computed_rects:
                self.ability_rects.append((i, computed_rects[i]))
            if i in centers_map:
                self._last_card_centers.append(centers_map[i])

    def _get_cached_ap_badge(self, ap_value: int, q_pulse: float) -> pygame.Surface:
        b_key = (ap_value, q_pulse)
        cached = self._lru_get(self._ap_badge_cache, b_key)
        if cached is not None:
            return cached

        bw, bh = int(118 * q_pulse), int(66 * q_pulse)
        badge_surf = pygame.Surface((bw + 28, bh + 28), pygame.SRCALPHA)
        poly = [
            (12, 4),
            (bw - 8, 4),
            (bw + 12, bh // 2),
            (bw - 8, bh),
            (bw // 2 + 14, bh),
            (bw + 18, bh + 18),
            (bw // 2 - 4, bh),
            (12, bh),
            (2, bh // 2),
        ]

        pygame.draw.polygon(badge_surf, (182, 42, 48, 248), poly)
        clip_mask = pygame.Surface((bw + 28, bh + 28), pygame.SRCALPHA)
        pygame.draw.polygon(clip_mask, (255, 255, 255, 255), poly)

        pattern_layer = pygame.Surface((bw + 28, bh + 28), pygame.SRCALPHA)
        step = 18
        for gx in range(0, bw + 28, step):
            for gy in range(0, bh + 20, step):
                pts_d = [(gx, gy - 8), (gx + 8, gy), (gx, gy + 8), (gx - 8, gy)]
                pygame.draw.polygon(pattern_layer, (220, 72, 66, 145), pts_d)
        pattern_layer.blit(clip_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        badge_surf.blit(pattern_layer, (0, 0))
        pygame.draw.polygon(badge_surf, (255, 228, 138), poly, width=2)

        rot_badge = pygame.transform.rotozoom(badge_surf, 7.0, 1.0)
        num_s = RenderCache.text(str(ap_value), size=32, color=(255, 248, 218), bold=True)
        shadow_s = RenderCache.text(str(ap_value), size=32, color=(92, 18, 20), bold=True)
        cx_n = rot_badge.get_width() // 2 - 4
        cy_n = rot_badge.get_height() // 2 - 5
        rot_badge.blit(shadow_s, (cx_n - num_s.get_width() // 2 + 2, cy_n - num_s.get_height() // 2 + 2))
        rot_badge.blit(num_s, (cx_n - num_s.get_width() // 2, cy_n - num_s.get_height() // 2))

        self._lru_put(self._ap_badge_cache, b_key, rot_badge, self._MAX_BADGE_CACHE)
        return rot_badge

    def _draw_ap_callout_badge(
        self,
        surf: pygame.Surface,
        tip_target: Tuple[float, float],
        ap_value: int,
        pulse_scale: float,
        alpha_mult: float = 1.0,
    ):
        safe_ap = max(0, int(ap_value))
        q_pulse = round(pulse_scale, 2)
        bw, bh = int(118 * q_pulse), int(66 * q_pulse)
        bx = max(16, int(tip_target[0] - bw - 20))
        by = max(52, int(tip_target[1] - bh - 10))
        rot_badge = self._get_cached_ap_badge(safe_ap, q_pulse)

        gl = get_gl_renderer()
        if gl is not None:
            gl.draw_line(
                (float(tip_target[0]), float(tip_target[1])),
                (float(bx + bw + 12), float(by + bh + 6)),
                (255, 232, 152, 255),
                thickness=3.0,
                alpha_mult=alpha_mult,
            )
            badge_tex = gl.surface_to_texture(
                rot_badge,
                cache_key=("tarot_ap_badge", safe_ap, q_pulse, self._cache_epoch),
            )
            gl.draw_texture(
                badge_tex,
                float(bx),
                float(by),
                float(rot_badge.get_width()),
                float(rot_badge.get_height()),
                alpha_mult=alpha_mult,
            )
            return

        pygame.draw.line(
            surf,
            (255, 232, 152),
            (int(tip_target[0]), int(tip_target[1])),
            (bx + bw + 12, by + bh + 6),
            width=3,
        )
        surf.blit(rot_badge, (bx, by))

    def _draw_sp_star_counter(
        self,
        surf: pygame.Surface,
        anchor_x: int,
        anchor_y: int,
        energy_pool: int,
        energy_gen: int,
        stars_available: int,
        stars_limit: int = 5,
    ):
        pips_total = max(1, int(stars_limit))
        active_pips = max(0, min(pips_total, min(int(stars_available), int(energy_pool))))

        shake_x = 0
        if self._star_shake_timer > 0.0:
            shake_x = int(math.sin(self._star_shake_timer * 58.0) * 6.0)

        draw_x = anchor_x + shake_x
        pool_col = (255, 132, 138) if self._star_shake_timer > 0.0 else PALETTE["text_primary"]
        lbl_txt = f"{energy_pool} /"
        sub_txt = f"+{energy_gen} EN/TURN  •  {active_pips}/{pips_total} CAP"

        lbl_s = RenderCache.text(lbl_txt, size=22, color=pool_col, bold=True)
        star_start_x = draw_x + lbl_s.get_width() + 18
        star_y = anchor_y + lbl_s.get_height() // 2

        gl = get_gl_renderer()
        if gl is not None:
            RenderCache.gl_text(lbl_txt, draw_x + 2, anchor_y + 2, size=22, color=(12, 14, 20), bold=True)
            RenderCache.gl_text(lbl_txt, draw_x, anchor_y, size=22, color=pool_col, bold=True)

            for i in range(pips_total):
                sx = float(star_start_x + i * 24)
                is_lit = i < active_pips
                twinkle = 1.0 + (0.14 * math.sin(self._time * 4.5 + i * 0.9) if is_lit else 0.0)
                outer = 10.5 * twinkle
                if is_lit:
                    self._gl_draw_four_point_star(
                        gl,
                        sx,
                        float(star_y),
                        outer,
                        fill=(255, 246, 208),
                        border=PALETTE["accent_gold"],
                    )
                else:
                    self._gl_draw_four_point_star(
                        gl,
                        sx,
                        float(star_y),
                        8.5,
                        fill=(28, 32, 46),
                        border=(96, 108, 134),
                    )

            RenderCache.gl_text(sub_txt, draw_x, anchor_y + lbl_s.get_height() + 2, size=10, color=PALETTE["accent_gold"], bold=True)
            return

        lbl_sh = RenderCache.text(lbl_txt, size=22, color=(12, 14, 20), bold=True)
        surf.blit(lbl_sh, (draw_x + 2, anchor_y + 2))
        surf.blit(lbl_s, (draw_x, anchor_y))

        for i in range(pips_total):
            sx = star_start_x + i * 24
            is_lit = i < active_pips
            twinkle = 1.0 + (0.14 * math.sin(self._time * 4.5 + i * 0.9) if is_lit else 0.0)
            outer = 10.5 * twinkle
            inner = 3.3 * twinkle
            if is_lit:
                _draw_four_point_star(
                    surf,
                    sx,
                    star_y,
                    outer,
                    inner,
                    fill=(255, 246, 208),
                    border=PALETTE["accent_gold"],
                )
            else:
                _draw_four_point_star(
                    surf,
                    sx,
                    star_y,
                    8.5,
                    2.6,
                    fill=(28, 32, 46),
                    border=(96, 108, 134),
                )

        sub_s = RenderCache.text(sub_txt, size=10, color=PALETTE["accent_gold"], bold=True)
        surf.blit(sub_s, (draw_x, anchor_y + lbl_s.get_height() + 2))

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
            if tgt_actor is not None:
                return f"CONFIRM TARGET // {tgt_actor.name.upper()}"
            return "SELECT TARGET ON STAGE"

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
        if effective_ability_idx != self._last_ability_idx:
            self._last_ability_idx = effective_ability_idx

        self.mechanic.ensure_combat_synced(world)
        self.active_loadout = self.mechanic.get_character_loadout(selected_actor)
        if self.active_loadout and effective_ability_idx >= len(self.active_loadout):
            effective_ability_idx = 0

        sw, sh = bounds
        card_w = self.MAIN_CARD_W
        card_h = self.MAIN_CARD_H
        hub_cx = sw - (card_w // 2) - 34
        hub_cy = sh - (card_h // 2) - 64
        main_left_edge = hub_cx - (card_w // 2)

        # 1. Kipas Kartu Tarot Loadout 2x di Bawah-Tengah
        if world.mode == "combat":
            self._draw_slay_the_spire_loadout_fan(
                surf,
                bounds,
                actor=selected_actor,
                loadout=self.active_loadout,
                selected_ability_idx=effective_ability_idx,
                mouse=mouse,
                main_card_left_edge=main_left_edge,
            )
        else:
            self.ability_rects.clear()
            self._fan_signature = ""

        mst = self._main_state
        retract_ratio = max(0.0, min(1.0, mst.offset_y / max(1.0, self.RETRACT_MAIN_OFFSET_Y)))
        hub_vis_alpha = max(0, min(255, int(255.0 * (1.0 - retract_ratio))))
        hub_alpha_mult = hub_vis_alpha / 255.0

        # 2. Halo Celestial 8-fold simetris & Medali Celestial
        if hub_vis_alpha > 6:
            halo_base = self._get_cached_halo()
            if gl is not None:
                halo_tex = gl.surface_to_texture(halo_base, cache_key=("tarot_halo_base",))
                halo_deg = (math.degrees(self._time * 0.35)) % 45.0
                hw, hh = halo_base.get_size()
                self._gl_draw_rotated_texture(
                    gl=gl,
                    tex=halo_tex,
                    center=(float(hub_cx), float(hub_cy + mst.offset_y)),
                    base_w=hw,
                    base_h=hh,
                    angle_deg=halo_deg,
                    scale=1.0,
                    alpha_mult=hub_alpha_mult,
                )

                for side in (-1, 1):
                    orb_x = float(hub_cx + side * (card_w * 0.54))
                    orb_y = float(hub_cy + mst.offset_y + (card_h * 0.36) + math.sin(self._time * 2.6 + side) * 4.0)
                    if orb_y - 34.0 < sh:
                        med_surf = self._get_cached_medallion(side)
                        med_tex = gl.surface_to_texture(med_surf, cache_key=("tarot_medallion", side))
                        mw, mh = med_surf.get_size()
                        gl.draw_texture(
                            med_tex,
                            orb_x - mw * 0.5,
                            orb_y - mh * 0.5,
                            float(mw),
                            float(mh),
                            alpha_mult=hub_alpha_mult,
                        )
            else:
                halo_deg = (round(math.degrees(self._time * 0.35) / 1.5) * 1.5) % 45.0
                rot_halo = self._get_cached_rotozoom(halo_base, halo_deg, 1.0)
                if hub_vis_alpha < 252:
                    rot_halo.set_alpha(hub_vis_alpha)
                surf.blit(rot_halo, rot_halo.get_rect(center=(hub_cx, int(hub_cy + mst.offset_y))).topleft)
                if hub_vis_alpha < 252:
                    rot_halo.set_alpha(255)

                for side in (-1, 1):
                    orb_x = int(hub_cx + side * (card_w * 0.54))
                    orb_y = int(hub_cy + mst.offset_y + (card_h * 0.36) + math.sin(self._time * 2.6 + side) * 4.0)
                    if orb_y - 34 < sh:
                        pygame.draw.circle(surf, (22, 26, 38), (orb_x, orb_y), 30)
                        pygame.draw.circle(surf, (186, 62, 66) if side < 0 else (58, 118, 206), (orb_x, orb_y), 23)
                        pygame.draw.circle(surf, PALETTE["border_gold"], (orb_x, orb_y), 30, width=2)
                        draw_diamond_pip(surf, orb_x, orb_y, radius=9, fill=(255, 236, 174), border=PALETTE["border_gold"], active=True)

        # 3. Kartu Tarot Karakter Utama 2x
        bob_y = math.sin(self._time * 2.2) * 4.5
        probe_rect = pygame.Rect(hub_cx - card_w // 2, int(hub_cy - card_h // 2 + bob_y), card_w, card_h)
        is_card_hov = (not self._is_retracted) and self._interaction_enabled and probe_rect.collidepoint(mouse)

        if not self._is_retracted and is_card_hov != self._was_main_hovered:
            self._was_main_hovered = is_card_hov
            goal_ang = -1.2 if is_card_hov else -4.0
            goal_sc = 1.035 if is_card_hov else 1.0
            mst.target_angle = goal_ang
            mst.target_scale = goal_sc
            self._tween_service.Create(
                mst,
                TweenInfo(0.24, EasingStyle.Quart, EasingDirection.Out),
                {"angle": goal_ang, "scale": goal_sc},
            ).Play()
            if is_card_hov:
                mst.sheen_pos = -0.6
                self._tween_service.Create(
                    mst,
                    TweenInfo(0.50, EasingStyle.Cubic, EasingDirection.Out),
                    {"sheen_pos": 1.7},
                ).Play()

        disp_actor = self._displayed_actor
        is_disp_confirmed = self.mechanic.is_actor_confirmed(disp_actor)
        action_prompt = self._resolve_main_card_prompt(
            world,
            disp_actor,
            effective_ability_idx,
            is_card_hov,
        )

        card_center = (float(hub_cx + mst.offset_x), float(hub_cy + bob_y + mst.offset_y))
        if mst.alpha > 2.0:
            base_card, main_tex_key = self._build_tarot_card_surface(
                disp_actor,
                card_w,
                card_h,
                is_card_hov,
                is_confirmed=is_disp_confirmed,
                action_prompt=action_prompt,
            )
            card_draw_rect = self._blit_card_with_effects(
                target_surf=surf,
                base_surf=base_card,
                tex_key=("main", *main_tex_key),
                center=card_center,
                angle=mst.angle,
                scale=mst.scale,
                alpha_val=mst.alpha,
                sheen_pos=mst.sheen_pos,
                corner_radius=24,
            )
            self.tarot_card_rect = card_draw_rect if not self._is_retracted else pygame.Rect(0, 0, 0, 0)
        else:
            self.tarot_card_rect = pygame.Rect(0, 0, 0, 0)

        # Permata Puncak Kartu Tarot 2x
        rad = math.radians(-mst.angle)
        top_offset_y = -(card_h * mst.scale * 0.5)
        crest_x = card_center[0] - top_offset_y * math.sin(rad)
        crest_y = card_center[1] + top_offset_y * math.cos(rad)
        main_alpha_mult = max(0.0, min(1.0, mst.alpha / 255.0))
        if mst.alpha > 16.0:
            if gl is not None:
                self._gl_draw_four_point_star(
                    gl,
                    crest_x,
                    crest_y,
                    19.0,
                    fill=(255, 246, 206),
                    border=PALETTE["border_gold"],
                    alpha_mult=main_alpha_mult,
                )
            else:
                _draw_four_point_star(
                    surf,
                    crest_x,
                    crest_y,
                    19.0,
                    6.0,
                    fill=(255, 246, 206),
                    border=PALETTE["border_gold"],
                )

        # 4. Partikel Berlian Burst
        if self._burst_particles:
            burst_colors = (
                PALETTE["accent_gold"],
                (255, 236, 178),
                (226, 74, 82),
                (88, 176, 255),
            )
            for p in self._burst_particles:
                origin_x = p["ox"] if p.get("has_origin", 0.0) > 0.5 else card_center[0]
                origin_y = p["oy"] if p.get("has_origin", 0.0) > 0.5 else card_center[1]
                px = origin_x + p["x"]
                py = origin_y + p["y"]
                sz = p["size"] * p["life"]
                col = burst_colors[int(p["color_idx"]) % len(burst_colors)]
                if gl is not None:
                    self._gl_draw_four_point_star(
                        gl,
                        px,
                        py,
                        sz,
                        fill=col,
                        alpha_mult=max(0.0, min(1.0, p["life"])),
                    )
                else:
                    _draw_four_point_star(surf, px, py, sz, sz * 0.32, fill=col)

        # 5. Badge AP Speech-Tag di Puncak Kartu Tarot Utama
        if mst.alpha > 20.0:
            ap_val = selected_actor.ap if selected_actor is not None else 0
            if world.mode == "combat" and 0 <= effective_ability_idx < len(self.active_loadout):
                cost_val = self.active_loadout[effective_ability_idx].cost
                badge_num = cost_val if cost_val > 0 else ap_val
            else:
                badge_num = ap_val

            self._draw_ap_callout_badge(
                surf,
                (crest_x, crest_y),
                badge_num,
                mst.badge_scale,
                alpha_mult=main_alpha_mult,
            )

        # 6. Indikator Squad Energy & Limit 5 Bintang di Bawah Kartu Tarot Utama 2x
        counter_y = int(sh - 52 + mst.offset_y * 0.25)
        if counter_y < sh:
            self._draw_sp_star_counter(
                surf,
                hub_cx - 126,
                counter_y,
                energy_pool=self.squad_energy,
                energy_gen=self.squad_energy_gen,
                stars_available=self.stars_remaining_this_turn,
                stars_limit=self.state.turn_star_limit,
            )