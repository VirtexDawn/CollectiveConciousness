from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, Optional, Tuple


# ==============================================================================
# ULTRA-FAST 2048-STEP TRIGONOMETRIC LOOKUP TABLE (ZERO ALLOCATION AT RUNTIME)
# ==============================================================================
_LUT_SIZE: int = 2048
_LUT_MASK: int = 2047
_LUT_RAD_TO_IDX: float = _LUT_SIZE / math.tau
_LUT_SIN: Tuple[float, ...] = tuple(math.sin((i / _LUT_SIZE) * math.tau) for i in range(_LUT_SIZE))
_LUT_COS: Tuple[float, ...] = tuple(math.cos((i / _LUT_SIZE) * math.tau) for i in range(_LUT_SIZE))


class FastTrigLUT:
    SIZE: int = _LUT_SIZE
    MASK: int = _LUT_MASK
    _RAD_TO_IDX: float = _LUT_RAD_TO_IDX
    _SIN: Tuple[float, ...] = _LUT_SIN
    _COS: Tuple[float, ...] = _LUT_COS

    @classmethod
    def sin(cls, rad: float) -> float:
        return _LUT_SIN[int(rad * _LUT_RAD_TO_IDX) & _LUT_MASK]

    @classmethod
    def cos(cls, rad: float) -> float:
        return _LUT_COS[int(rad * _LUT_RAD_TO_IDX) & _LUT_MASK]


# ==============================================================================
# PRE-BAKED SUBDIVIDED GEOMETRY PRIMITIVE (SLOTS + IMMUTABLE)
# ==============================================================================
@dataclass(slots=True, frozen=True)
class SubdividedQuad:
    """
    Satu segmen quad hasil subdivisi dalam koordinat lokal prop (relatif terhadap prop.x, prop.y, prop.z).
    x0, x1: rentang horizontal lokal
    y0, y1: rentang vertikal lokal (dari bawah y0 ke atas y1)
    z_off : offset kedalaman lokal
    """
    x0: float
    y0: float
    x1: float
    y1: float
    z_off: float
    color: Tuple[float, float, float]
    alpha: float = 1.0
    sway_top: float = 0.0
    sway_bot: float = 0.0
    phase_top: float = 0.0
    phase_bot: float = 0.0
    z_ripple_amp: float = 0.0
    emissive: bool = False
    part_tag: str = "body"


# ==============================================================================
# STAGE ELEMENTS & TACTICAL CONSTRUCTS
# ==============================================================================
@dataclass(slots=True)
class PlatformSegment:
    segment_id: str
    x_min: float
    x_max: float
    y_top: float
    z_min: float
    z_max: float
    front_height: float = 0.42
    underbelly_depth: float = 1.65
    has_carpet: bool = True
    walkable: bool = True
    top_color: Tuple[float, float, float] = (0.36, 0.38, 0.44)
    front_color: Tuple[float, float, float] = (0.24, 0.26, 0.32)
    underbelly_color: Tuple[float, float, float] = (0.14, 0.16, 0.21)
    carpet_color: Tuple[float, float, float] = (0.64, 0.16, 0.18)
    trim_color: Tuple[float, float, float] = (0.86, 0.72, 0.32)
    style: str = "stone"

    def contains_xz(self, x: float, z: float) -> bool:
        return self.walkable and (self.x_min <= x <= self.x_max) and (self.z_min <= z <= self.z_max)


@dataclass(slots=True)
class StageProp:
    prop_type: str
    x: float
    y: float
    z: float
    width: float
    height: float
    color_primary: Tuple[float, float, float]
    color_secondary: Tuple[float, float, float]
    sway_amp: float = 0.0
    sway_phase: float = 0.0
    style: str = ""
    glow_color: Optional[Tuple[float, float, float]] = None
    subdiv_x: int = 1
    subdiv_y: int = 1
    wind_sensitivity: float = 1.0
    sub_quads: Tuple[SubdividedQuad, ...] = ()
    casts_shadow: bool = True

    @property
    def is_subdivided(self) -> bool:
        return len(self.sub_quads) > 0

    def iter_animated_quads(
        self,
        time_sec: float,
        wind_x: float = 0.0,
        gust_factor: float = 1.0,
    ) -> Iterator[Tuple[float, float, float, float, float, float, float, Tuple[float, float, float], float, bool]]:
        """
        Menghasilkan quad dunia yang sudah teranimasi gelombang kain / ayunan secara lazy (zero-allocation).
        Yields:
            (wx0_bot, wy0, wx1_bot, wx0_top, wy1, wx1_top, wz, color, alpha, emissive)
        """
        px = self.x
        py = self.y
        pz = self.z
        amp = self.sway_amp * max(0.25, gust_factor)
        wind_push = wind_x * self.wind_sensitivity * 0.045
        base_phase = self.sway_phase + time_sec * (2.6 + abs(wind_x) * 0.55)
        sin_fn = FastTrigLUT.sin
        cos_fn = FastTrigLUT.cos

        if not self.sub_quads:
            hw = self.width * 0.5
            top_dx = (sin_fn(base_phase) * amp + wind_push) if amp > 0.0 else 0.0
            yield (
                px - hw, py, px + hw,
                px - hw + top_dx, py + self.height, px + hw + top_dx,
                pz, self.color_primary, 1.0, self.glow_color is not None,
            )
            return

        for q in self.sub_quads:
            if q.sway_top == 0.0 and q.sway_bot == 0.0 and q.z_ripple_amp == 0.0:
                yield (
                    px + q.x0, py + q.y0, px + q.x1,
                    px + q.x0, py + q.y1, px + q.x1,
                    pz + q.z_off, q.color, q.alpha, q.emissive,
                )
            else:
                s_top = sin_fn(base_phase + q.phase_top)
                s_bot = sin_fn(base_phase + q.phase_bot)
                dx_top = (s_top * amp + wind_push) * q.sway_top
                dx_bot = (s_bot * amp + wind_push) * q.sway_bot
                dz = cos_fn(base_phase + q.phase_bot) * q.z_ripple_amp * max(0.3, gust_factor)
                yield (
                    px + q.x0 + dx_bot, py + q.y0, px + q.x1 + dx_bot,
                    px + q.x0 + dx_top, py + q.y1, px + q.x1 + dx_top,
                    pz + q.z_off + dz, q.color, q.alpha, q.emissive,
                )


@dataclass(slots=True)
class FormationSlot:
    slot_id: str
    faction: str
    index: int
    x: float
    y: float
    z: float
    facing: int = 1


@dataclass(slots=True)
class InteractableTrigger:
    trigger_id: str
    trigger_type: str
    label: str
    x: float
    y: float
    z: float
    radius_x: float
    radius_z: float
    auto_trigger: bool = False
    repeatable: bool = True
    triggered: bool = False
    color: Tuple[float, float, float] = (0.92, 0.74, 0.24)
    payload: Dict[str, Any] = field(default_factory=dict)


# ==============================================================================
# TACTICAL STAGE ZONES (COVER, LEYLINES, BRAZIER AURA, WIND CURRENTS)
# ==============================================================================
@dataclass(slots=True)
class StageZone:
    zone_id: str
    zone_type: str
    label: str
    x: float
    y: float
    z: float
    radius_x: float
    radius_z: float
    color: Tuple[float, float, float] = (0.95, 0.76, 0.30)
    effect_value: float = 0.0
    pulse_speed: float = 2.0
    active: bool = True
    payload: Dict[str, Any] = field(default_factory=dict)

    def contains_xz(self, x: float, z: float) -> bool:
        return self.active and (abs(x - self.x) <= self.radius_x) and (abs(z - self.z) <= self.radius_z)


# ==============================================================================
# MULTI-DEPTH 2.5D PARALLAX BACKDROP DESCRIPTOR
# ==============================================================================
@dataclass(slots=True, frozen=True)
class ParallaxLayer:
    layer_id: str
    kind: str
    z_depth: float
    parallax_x: float
    parallax_y: float
    base_y: float
    height: float
    color_primary: Tuple[float, float, float]
    color_secondary: Tuple[float, float, float]
    alpha: float = 0.85
    scroll_speed: float = 0.0


# ==============================================================================
# DETERMINISTIC WIND & GUST FIELD (O(1) EVALUATION)
# ==============================================================================
@dataclass(slots=True)
class WindProfile:
    strength: float = 1.15
    direction: float = 1.0
    gust_frequency: float = 1.25
    wind_streaks: bool = False
    _current_wind_x: float = 1.15
    _current_gust: float = 1.0

    def update(self, time_sec: float):
        w1 = FastTrigLUT.sin(time_sec * self.gust_frequency)
        w2 = FastTrigLUT.cos(time_sec * (self.gust_frequency * 0.43) + 1.1)
        gust = 0.78 + 0.34 * ((w1 * 0.65 + w2 * 0.35 + 1.0) * 0.5)
        self._current_gust = gust
        self._current_wind_x = self.strength * self.direction * gust

    @property
    def current_wind_x(self) -> float:
        return self._current_wind_x

    @property
    def current_gust(self) -> float:
        return self._current_gust

    def sample_at(self, wx: float, time_sec: float) -> float:
        spatial = FastTrigLUT.sin(time_sec * self.gust_frequency - wx * 0.32)
        return self._current_wind_x * (0.85 + 0.25 * spatial)