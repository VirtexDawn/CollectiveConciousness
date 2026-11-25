from __future__ import annotations

import math
import pygame
from enum import Enum as PyEnum
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence as TypingSequence, Tuple, Union


# ==============================================================================
# ROBLOX-STYLE ENUMS
# ==============================================================================
class EasingStyle(PyEnum):
    Linear = "Linear"
    Sine = "Sine"
    Back = "Back"
    Quad = "Quad"
    Quart = "Quart"
    Quint = "Quint"
    Bounce = "Bounce"
    Elastic = "Elastic"
    Exponential = "Exponential"
    Expo = "Exponential"
    Circular = "Circular"
    Circ = "Circular"
    Cubic = "Cubic"


class EasingDirection(PyEnum):
    In = "In"
    Out = "Out"
    InOut = "InOut"


class PlaybackState(PyEnum):
    Begin = "Begin"
    Delayed = "Delayed"
    Playing = "Playing"
    Paused = "Paused"
    Completed = "Completed"
    Cancelled = "Cancelled"


class Enum:
    """Namespace kompatibel Roblox agar bisa dipanggil via `Enum.EasingStyle.Quad`."""
    EasingStyle = EasingStyle
    EasingDirection = EasingDirection
    PlaybackState = PlaybackState


# ==============================================================================
# ROBLOX-STYLE DATA TYPES (OPSI HELPER UNTUK UI / WARNA / PARTIKEL)
# ==============================================================================
@dataclass(frozen=True)
class Color3:
    """Representasi warna RGB [0.0..1.0] ala Roblox Color3 dengan konversi ke Pygame."""
    r: float = 1.0
    g: float = 1.0
    b: float = 1.0

    @classmethod
    def fromRGB(cls, r: int, g: int, b: int) -> "Color3":
        return cls(
            max(0.0, min(1.0, r / 255.0)),
            max(0.0, min(1.0, g / 255.0)),
            max(0.0, min(1.0, b / 255.0)),
        )

    @classmethod
    def fromHex(cls, hex_str: str) -> "Color3":
        s = hex_str.strip().lstrip("#")
        if len(s) == 3:
            s = "".join(ch * 2 for ch in s)
        r = int(s[0:2], 16)
        g = int(s[2:4], 16)
        b = int(s[4:6], 16)
        return cls.fromRGB(r, g, b)

    @classmethod
    def fromHSV(cls, h: float, s: float, v: float) -> "Color3":
        h = h % 1.0
        s = max(0.0, min(1.0, s))
        v = max(0.0, min(1.0, v))
        i = int(h * 6.0)
        f = (h * 6.0) - i
        p = v * (1.0 - s)
        q = v * (1.0 - f * s)
        t = v * (1.0 - (1.0 - f) * s)
        i %= 6
        if i == 0:
            r, g, b = v, t, p
        elif i == 1:
            r, g, b = q, v, p
        elif i == 2:
            r, g, b = p, v, t
        elif i == 3:
            r, g, b = p, q, v
        elif i == 4:
            r, g, b = t, p, v
        else:
            r, g, b = v, p, q
        return cls(r, g, b)

    def Lerp(self, goal: "Color3", alpha: float) -> "Color3":
        return Color3(
            self.r + (goal.r - self.r) * alpha,
            self.g + (goal.g - self.g) * alpha,
            self.b + (goal.b - self.b) * alpha,
        )

    def to_rgb(self) -> Tuple[int, int, int]:
        return (
            int(round(max(0.0, min(1.0, self.r)) * 255)),
            int(round(max(0.0, min(1.0, self.g)) * 255)),
            int(round(max(0.0, min(1.0, self.b)) * 255)),
        )

    def to_rgba(self, alpha: int = 255) -> Tuple[int, int, int, int]:
        r, g, b = self.to_rgb()
        return (r, g, b, max(0, min(255, int(round(alpha)))))


@dataclass(frozen=True)
class UDim2:
    """Koordinat responsif (Scale + Offset) ala Roblox UDim2 untuk layout UI dinamis."""
    scale_x: float = 0.0
    offset_x: float = 0.0
    scale_y: float = 0.0
    offset_y: float = 0.0

    @classmethod
    def new(cls, scale_x: float = 0.0, offset_x: float = 0.0, scale_y: float = 0.0, offset_y: float = 0.0) -> "UDim2":
        return cls(float(scale_x), float(offset_x), float(scale_y), float(offset_y))

    @classmethod
    def fromScale(cls, scale_x: float, scale_y: float) -> "UDim2":
        return cls(float(scale_x), 0.0, float(scale_y), 0.0)

    @classmethod
    def fromOffset(cls, offset_x: float, offset_y: float) -> "UDim2":
        return cls(0.0, float(offset_x), 0.0, float(offset_y))

    def Lerp(self, goal: "UDim2", alpha: float) -> "UDim2":
        return UDim2(
            self.scale_x + (goal.scale_x - self.scale_x) * alpha,
            self.offset_x + (goal.offset_x - self.offset_x) * alpha,
            self.scale_y + (goal.scale_y - self.scale_y) * alpha,
            self.offset_y + (goal.offset_y - self.offset_y) * alpha,
        )

    def resolve(self, parent_w: float, parent_h: float) -> Tuple[float, float]:
        return (
            self.scale_x * parent_w + self.offset_x,
            self.scale_y * parent_h + self.offset_y,
        )


# ==============================================================================
# ROBLOX-STYLE SIGNAL / RBXScriptSignal
# ==============================================================================
class SignalConnection:
    """Representasi koneksi event ala RBXScriptConnection."""

    def __init__(self, signal: "TweenSignal", callback: Callable[..., Any], once: bool = False):
        self._signal = signal
        self._callback = callback
        self._once = once
        self.Connected: bool = True

    def Disconnect(self):
        if self.Connected:
            self.Connected = False
            self._signal._remove(self)

    disconnect = Disconnect


class TweenSignal:
    """Event dispatcher ala RBXScriptSignal (`Connect`, `Once`, `Fire`, `Clear`)."""

    def __init__(self):
        self._connections: List[SignalConnection] = []

    def Connect(self, callback: Callable[..., Any]) -> SignalConnection:
        conn = SignalConnection(self, callback, once=False)
        self._connections.append(conn)
        return conn

    def Once(self, callback: Callable[..., Any]) -> SignalConnection:
        conn = SignalConnection(self, callback, once=True)
        self._connections.append(conn)
        return conn

    def Fire(self, *args: Any, **kwargs: Any):
        if not self._connections:
            return
        snapshot = list(self._connections)
        for conn in snapshot:
            if not conn.Connected:
                continue
            if conn._once:
                conn.Disconnect()
            conn._callback(*args, **kwargs)

    def Clear(self):
        for conn in list(self._connections):
            conn.Connected = False
        self._connections.clear()

    def _remove(self, conn: SignalConnection):
        if conn in self._connections:
            self._connections.remove(conn)

    connect = Connect
    once = Once
    fire = Fire
    clear = Clear


# ==============================================================================
# TWEENINFO
# ==============================================================================
def _coerce_easing_style(style: Union[EasingStyle, str]) -> EasingStyle:
    if isinstance(style, EasingStyle):
        return style
    if isinstance(style, str):
        s = style.strip()
        # Dukungan string langsung atau format legacy seperti "easeOutCubic"
        lower = s.lower()
        for member in EasingStyle:
            if member.name.lower() == lower or member.value.lower() == lower:
                return member
        for style_name in ("linear", "sine", "back", "quad", "quart", "quint", "bounce", "elastic", "exponential", "expo", "circular", "circ", "cubic"):
            if style_name in lower:
                for member in EasingStyle:
                    if member.name.lower() == style_name:
                        return member
    return EasingStyle.Quad


def _coerce_easing_direction(direction: Union[EasingDirection, str]) -> EasingDirection:
    if isinstance(direction, EasingDirection):
        return direction
    if isinstance(direction, str):
        lower = direction.strip().lower()
        if "inout" in lower:
            return EasingDirection.InOut
        if lower == "in" or "easein" in lower:
            return EasingDirection.In
        if lower == "out" or "easeout" in lower:
            return EasingDirection.Out
    return EasingDirection.Out


class TweenInfo:
    """
    Konfigurasi parameter animasi identik dengan Roblox `TweenInfo.new(...)`:
        TweenInfo.new(time, easingStyle, easingDirection, repeatCount, reverses, delayTime)
    """

    __slots__ = ("Time", "EasingStyle", "EasingDirection", "RepeatCount", "Reverses", "DelayTime")

    def __init__(
        self,
        time: float = 1.0,
        easing_style: Union[EasingStyle, str] = EasingStyle.Quad,
        easing_direction: Union[EasingDirection, str] = EasingDirection.Out,
        repeat_count: int = 0,
        reverses: bool = False,
        delay_time: float = 0.0,
        **kwargs: Any,
    ):
        # Dukungan camelCase kwargs ala Roblox
        if "easingStyle" in kwargs:
            easing_style = kwargs["easingStyle"]
        if "easingDirection" in kwargs:
            easing_direction = kwargs["easingDirection"]
        if "repeatCount" in kwargs:
            repeat_count = kwargs["repeatCount"]
        if "delayTime" in kwargs:
            delay_time = kwargs["delayTime"]

        self.Time: float = max(0.0, float(time))
        self.EasingStyle: EasingStyle = _coerce_easing_style(easing_style)
        self.EasingDirection: EasingDirection = _coerce_easing_direction(easing_direction)
        self.RepeatCount: int = int(repeat_count)
        self.Reverses: bool = bool(reverses)
        self.DelayTime: float = max(0.0, float(delay_time))

    @classmethod
    def new(
        cls,
        time: float = 1.0,
        easing_style: Union[EasingStyle, str] = EasingStyle.Quad,
        easing_direction: Union[EasingDirection, str] = EasingDirection.Out,
        repeat_count: int = 0,
        reverses: bool = False,
        delay_time: float = 0.0,
        **kwargs: Any,
    ) -> "TweenInfo":
        return cls(
            time=time,
            easing_style=easing_style,
            easing_direction=easing_direction,
            repeat_count=repeat_count,
            reverses=reverses,
            delay_time=delay_time,
            **kwargs,
        )

    # Alias snake_case
    @property
    def time(self) -> float:
        return self.Time

    @property
    def easing_style(self) -> EasingStyle:
        return self.EasingStyle

    @property
    def easing_direction(self) -> EasingDirection:
        return self.EasingDirection

    @property
    def repeat_count(self) -> int:
        return self.RepeatCount

    @property
    def reverses(self) -> bool:
        return self.Reverses

    @property
    def delay_time(self) -> float:
        return self.DelayTime

    def __repr__(self) -> str:
        return (
            f"TweenInfo(Time={self.Time}, EasingStyle={self.EasingStyle.name}, "
            f"EasingDirection={self.EasingDirection.name}, RepeatCount={self.RepeatCount}, "
            f"Reverses={self.Reverses}, DelayTime={self.DelayTime})"
        )


# ==============================================================================
# EASING EQUATIONS (33 KURVA LENGKAP ROBLOX)
# ==============================================================================
def _bounce_out(x: float) -> float:
    n1 = 7.5625
    d1 = 2.75
    if x < 1.0 / d1:
        return n1 * x * x
    if x < 2.0 / d1:
        x -= 1.5 / d1
        return n1 * x * x + 0.75
    if x < 2.5 / d1:
        x -= 2.25 / d1
        return n1 * x * x + 0.9375
    x -= 2.625 / d1
    return n1 * x * x + 0.984375


def evaluate_easing(alpha: float, style: EasingStyle, direction: EasingDirection) -> float:
    """Menghitung nilai kurva easing untuk t in [0.0, 1.0] sesuai spesifikasi Roblox."""
    t = max(0.0, min(1.0, float(alpha)))

    if style == EasingStyle.Linear:
        return t

    if style == EasingStyle.Sine:
        if direction == EasingDirection.In:
            return 1.0 - math.cos((t * math.pi) * 0.5)
        if direction == EasingDirection.Out:
            return math.sin((t * math.pi) * 0.5)
        return -(math.cos(math.pi * t) - 1.0) * 0.5

    if style == EasingStyle.Quad:
        if direction == EasingDirection.In:
            return t * t
        if direction == EasingDirection.Out:
            return 1.0 - (1.0 - t) * (1.0 - t)
        return 2.0 * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 2) * 0.5

    if style == EasingStyle.Cubic:
        if direction == EasingDirection.In:
            return t * t * t
        if direction == EasingDirection.Out:
            return 1.0 - ((1.0 - t) ** 3)
        return 4.0 * (t ** 3) if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) * 0.5

    if style == EasingStyle.Quart:
        if direction == EasingDirection.In:
            return t ** 4
        if direction == EasingDirection.Out:
            return 1.0 - ((1.0 - t) ** 4)
        return 8.0 * (t ** 4) if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 4) * 0.5

    if style == EasingStyle.Quint:
        if direction == EasingDirection.In:
            return t ** 5
        if direction == EasingDirection.Out:
            return 1.0 - ((1.0 - t) ** 5)
        return 16.0 * (t ** 5) if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 5) * 0.5

    if style == EasingStyle.Exponential:
        if direction == EasingDirection.In:
            return 0.0 if t <= 0.0 else (2.0 ** (10.0 * t - 10.0))
        if direction == EasingDirection.Out:
            return 1.0 if t >= 1.0 else (1.0 - (2.0 ** (-10.0 * t)))
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        if t < 0.5:
            return (2.0 ** (20.0 * t - 10.0)) * 0.5
        return (2.0 - (2.0 ** (-20.0 * t + 10.0))) * 0.5

    if style == EasingStyle.Circular:
        if direction == EasingDirection.In:
            return 1.0 - math.sqrt(max(0.0, 1.0 - t * t))
        if direction == EasingDirection.Out:
            return math.sqrt(max(0.0, 1.0 - ((t - 1.0) ** 2)))
        if t < 0.5:
            return (1.0 - math.sqrt(max(0.0, 1.0 - ((2.0 * t) ** 2)))) * 0.5
        return (math.sqrt(max(0.0, 1.0 - ((-2.0 * t + 2.0) ** 2))) + 1.0) * 0.5

    if style == EasingStyle.Back:
        c1 = 1.70158
        c2 = c1 * 1.525
        c3 = c1 + 1.0
        if direction == EasingDirection.In:
            return c3 * (t ** 3) - c1 * (t ** 2)
        if direction == EasingDirection.Out:
            return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)
        if t < 0.5:
            return (((2.0 * t) ** 2) * ((c2 + 1.0) * 2.0 * t - c2)) * 0.5
        return (((2.0 * t - 2.0) ** 2) * ((c2 + 1.0) * (2.0 * t - 2.0) + c2) + 2.0) * 0.5

    if style == EasingStyle.Elastic:
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        c4 = (2.0 * math.pi) / 3.0
        c5 = (2.0 * math.pi) / 4.5
        if direction == EasingDirection.In:
            return -(2.0 ** (10.0 * t - 10.0)) * math.sin((t * 10.0 - 10.75) * c4)
        if direction == EasingDirection.Out:
            return (2.0 ** (-10.0 * t)) * math.sin((t * 10.0 - 0.75) * c4) + 1.0
        if t < 0.5:
            return -((2.0 ** (20.0 * t - 10.0)) * math.sin((20.0 * t - 11.125) * c5)) * 0.5
        return ((2.0 ** (-20.0 * t + 10.0)) * math.sin((20.0 * t - 11.125) * c5)) * 0.5 + 1.0

    if style == EasingStyle.Bounce:
        if direction == EasingDirection.In:
            return 1.0 - _bounce_out(1.0 - t)
        if direction == EasingDirection.Out:
            return _bounce_out(t)
        if t < 0.5:
            return (1.0 - _bounce_out(1.0 - 2.0 * t)) * 0.5
        return (1.0 + _bounce_out(2.0 * t - 1.0)) * 0.5

    return t


# ==============================================================================
# PROPERTY ACCESSOR & MULTI-TYPE INTERPOLATOR
# ==============================================================================
def _get_property_value(instance: Any, prop_path: str) -> Any:
    """Membaca properti dari object, dict, pygame.Rect, atau path bertingkat ('offset.x')."""
    parts = prop_path.split(".")
    cur = instance
    for part in parts:
        if isinstance(cur, dict):
            cur = cur[part]
        else:
            cur = getattr(cur, part)
    return cur


def _set_property_value(instance: Any, prop_path: str, value: Any):
    """Menulis properti ke object, dict, pygame.Rect, atau path bertingkat ('offset.x')."""
    parts = prop_path.split(".")
    cur = instance
    for part in parts[:-1]:
        if isinstance(cur, dict):
            cur = cur[part]
        else:
            cur = getattr(cur, part)

    leaf = parts[-1]
    if isinstance(cur, dict):
        cur[leaf] = value
    elif isinstance(cur, pygame.Rect):
        if leaf in ("x", "y", "w", "h", "width", "height", "top", "left", "bottom", "right", "centerx", "centery"):
            setattr(cur, leaf, int(round(value)))
        elif isinstance(value, (tuple, list)):
            setattr(cur, leaf, tuple(int(round(v)) for v in value))
        else:
            setattr(cur, leaf, value)
    else:
        setattr(cur, leaf, value)


def _interpolate_value(start: Any, goal: Any, alpha: float, prop_name: str = "") -> Any:
    """Menginterpolasi segala tipe nilai: int, float, tuple/list, Color3, UDim2, Rect, Color, Vector2/3."""
    if alpha <= 0.0:
        return start
    if alpha >= 1.0:
        return goal

    # 1. Numeric scalar
    if isinstance(start, (int, float)) and isinstance(goal, (int, float)):
        val = float(start) + (float(goal) - float(start)) * alpha
        if isinstance(start, int) and isinstance(goal, int):
            return int(round(val))
        return val

    # 2. Color3
    if isinstance(start, Color3) and isinstance(goal, Color3):
        return start.Lerp(goal, alpha)

    # 3. UDim2
    if isinstance(start, UDim2) and isinstance(goal, UDim2):
        return start.Lerp(goal, alpha)

    # 4. pygame.Color
    if isinstance(start, pygame.Color) and isinstance(goal, pygame.Color):
        return pygame.Color(
            max(0, min(255, int(round(start.r + (goal.r - start.r) * alpha)))),
            max(0, min(255, int(round(start.g + (goal.g - start.g) * alpha)))),
            max(0, min(255, int(round(start.b + (goal.b - start.b) * alpha)))),
            max(0, min(255, int(round(start.a + (goal.a - start.a) * alpha)))),
        )

    # 5. pygame.Rect
    if isinstance(start, pygame.Rect) and isinstance(goal, pygame.Rect):
        return pygame.Rect(
            int(round(start.x + (goal.x - start.x) * alpha)),
            int(round(start.y + (goal.y - start.y) * alpha)),
            int(round(start.w + (goal.w - start.w) * alpha)),
            int(round(start.h + (goal.h - start.h) * alpha)),
        )

    # 6. pygame.math.Vector2 / Vector3
    if isinstance(start, pygame.math.Vector2) and isinstance(goal, pygame.math.Vector2):
        return start.lerp(goal, alpha)
    if isinstance(start, pygame.math.Vector3) and isinstance(goal, pygame.math.Vector3):
        return start.lerp(goal, alpha)

    # 7. Tuple / List (posisi 2D/3D, warna RGB/RGBA, atau rect tuple)
    if isinstance(start, (tuple, list)) and isinstance(goal, (tuple, list)) and len(start) == len(goal):
        is_color_prop = any(k in prop_name.lower() for k in ("color", "col", "tint", "border", "fill", "bg"))
        out: List[Any] = []
        for s_item, g_item in zip(start, goal):
            interp = _interpolate_value(s_item, g_item, alpha, prop_name=prop_name)
            if is_color_prop and isinstance(interp, (int, float)):
                interp = max(0, min(255, int(round(interp))))
            out.append(interp)
        return tuple(out) if isinstance(start, tuple) else out

    # 8. Objek kustom dengan method `.Lerp(goal, alpha)` atau `.lerp(goal, alpha)`
    if hasattr(start, "Lerp") and callable(start.Lerp):
        return start.Lerp(goal, alpha)
    if hasattr(start, "lerp") and callable(start.lerp):
        return start.lerp(goal, alpha)

    return goal if alpha >= 0.5 else start


class ValueTarget:
    """
    Wrapper ringan untuk menganimasikan callback/setter langsung via TweenService.
    Memudahkan migrasi dari pola `tween_value(start, end, setter_fn)`.
    """

    def __init__(self, initial_value: Any, setter: Optional[Callable[[Any], None]] = None):
        self._value = initial_value
        self._setter = setter

    @property
    def Value(self) -> Any:
        return self._value

    @Value.setter
    def Value(self, new_val: Any):
        self._value = new_val
        if self._setter is not None:
            self._setter(new_val)


# ==============================================================================
# TWEEN INSTANCE (IDENTIK DENGAN ROBLOX TWEEN OBJECT)
# ==============================================================================
class Tween:
    """
    Objek Tween yang dibuat melalui `TweenService.Create(instance, tweenInfo, propertyTable)`.
    Mendukung `Play()`, `Pause()`, `Cancel()`, `Destroy()`, `PlaybackState`, dan `Completed`.
    """

    def __init__(
        self,
        service: "TweenServiceClass",
        instance: Any,
        tween_info: TweenInfo,
        property_table: Dict[str, Any],
        ignore_time_scale: bool = False,
    ):
        if instance is None:
            raise ValueError("TweenService.Create: 'instance' tidak boleh None.")
        if not isinstance(property_table, dict) or not property_table:
            raise ValueError("TweenService.Create: 'property_table' harus berupa dict yang tidak kosong.")

        self._service = service
        self.Instance: Any = instance
        self.TweenInfo: TweenInfo = tween_info
        self._goal_properties: Dict[str, Any] = dict(property_table)
        self._active_properties: Dict[str, Any] = dict(property_table)
        self._start_properties: Dict[str, Any] = {}
        self.IgnoreTimeScale: bool = bool(ignore_time_scale)

        self._playback_state: PlaybackState = PlaybackState.Begin
        self._elapsed: float = 0.0
        self._delay_remaining: float = 0.0
        self._cycles_completed: int = 0
        self._is_reversing_leg: bool = False
        self._progress: float = 0.0

        # Events ala Roblox
        self.Completed: TweenSignal = TweenSignal()
        self.PlaybackStateChanged: TweenSignal = TweenSignal()
        self.Updated: TweenSignal = TweenSignal()

    @property
    def PlaybackState(self) -> PlaybackState:
        return self._playback_state

    @property
    def Progress(self) -> float:
        return self._progress

    @property
    def IsPlaying(self) -> bool:
        return self._playback_state in (PlaybackState.Playing, PlaybackState.Delayed)

    def _set_state(self, new_state: PlaybackState):
        if self._playback_state != new_state:
            old_state = self._playback_state
            self._playback_state = new_state
            self.PlaybackStateChanged.Fire(new_state, old_state)

    def _capture_start_values(self):
        self._active_properties = dict(self._goal_properties)
        self._start_properties.clear()
        for prop_name, goal_val in self._active_properties.items():
            try:
                cur_val = _get_property_value(self.Instance, prop_name)
                # Salin nilai mutable agar start snapshot tidak ikut berubah
                if isinstance(cur_val, pygame.Rect):
                    cur_val = cur_val.copy()
                elif isinstance(cur_val, pygame.Color):
                    cur_val = pygame.Color(cur_val.r, cur_val.g, cur_val.b, cur_val.a)
                elif isinstance(cur_val, list):
                    cur_val = list(cur_val)
                self._start_properties[prop_name] = cur_val
            except Exception:
                # Fallback jika properti awal belum ada pada dict
                self._start_properties[prop_name] = goal_val

    def _apply_progress(self, raw_leg_t: float):
        leg_t = max(0.0, min(1.0, raw_leg_t))
        self._progress = leg_t
        if self._is_reversing_leg:
            eased_alpha = evaluate_easing(1.0 - leg_t, self.TweenInfo.EasingStyle, self.TweenInfo.EasingDirection)
        else:
            eased_alpha = evaluate_easing(leg_t, self.TweenInfo.EasingStyle, self.TweenInfo.EasingDirection)

        for prop_name in list(self._active_properties.keys()):
            start_val = self._start_properties.get(prop_name)
            goal_val = self._active_properties[prop_name]
            new_val = _interpolate_value(start_val, goal_val, eased_alpha, prop_name=prop_name)
            _set_property_value(self.Instance, prop_name, new_val)

        self.Updated.Fire(eased_alpha, self._elapsed)

    def _override_properties(self, overridden_keys: Iterable[str]):
        """Dipanggil otomatis saat Tween baru mengambil alih properti yang sama (perilaku khas Roblox)."""
        for k in overridden_keys:
            self._active_properties.pop(k, None)
            self._start_properties.pop(k, None)

        if not self._active_properties and self._playback_state in (
            PlaybackState.Playing,
            PlaybackState.Delayed,
            PlaybackState.Paused,
        ):
            self._service._unregister(self)
            self._set_state(PlaybackState.Cancelled)
            self.Completed.Fire(PlaybackState.Cancelled)

    def Play(self):
        """Memulai atau melanjutkan Tween (otomatis menimpa Tween lain di Instance & properti yang sama)."""
        if self._playback_state in (PlaybackState.Playing, PlaybackState.Delayed):
            return

        # Resolve konflik dengan Tween aktif lainnya pada Instance & properti yang bertabrakan
        self._service._resolve_conflicts(self)

        if self._playback_state == PlaybackState.Paused:
            if self._delay_remaining > 0.0:
                self._set_state(PlaybackState.Delayed)
            else:
                self._set_state(PlaybackState.Playing)
            self._service._register(self)
            return

        # Mulai baru dari Begin / Completed / Cancelled
        self._capture_start_values()
        self._elapsed = 0.0
        self._cycles_completed = 0
        self._is_reversing_leg = False
        self._progress = 0.0

        if self.TweenInfo.DelayTime > 0.0:
            self._delay_remaining = self.TweenInfo.DelayTime
            self._set_state(PlaybackState.Delayed)
            self._service._register(self)
        else:
            self._delay_remaining = 0.0
            self._set_state(PlaybackState.Playing)
            if self.TweenInfo.Time <= 0.0:
                self._finish_immediately()
            else:
                self._service._register(self)

    def _finish_immediately(self):
        final_t = 0.0 if self.TweenInfo.Reverses else 1.0
        self._is_reversing_leg = False
        self._apply_progress(final_t)
        self._service._unregister(self)
        self._set_state(PlaybackState.Completed)
        self.Completed.Fire(PlaybackState.Completed)

    def Pause(self):
        """Menjeda Tween pada posisi saat ini (`PlaybackState.Paused`)."""
        if self._playback_state in (PlaybackState.Playing, PlaybackState.Delayed):
            self._service._unregister(self)
            self._set_state(PlaybackState.Paused)

    def Cancel(self):
        """Menghentikan Tween di posisi saat ini dan memicu `Completed(PlaybackState.Cancelled)`."""
        if self._playback_state in (PlaybackState.Playing, PlaybackState.Delayed, PlaybackState.Paused):
            self._service._unregister(self)
            self._set_state(PlaybackState.Cancelled)
            self.Completed.Fire(PlaybackState.Cancelled)

    def Reset(self):
        """Mengembalikan properti ke titik awal dan mengubah state ke `Begin`."""
        self._service._unregister(self)
        if self._start_properties:
            for prop_name, start_val in self._start_properties.items():
                _set_property_value(self.Instance, prop_name, start_val)
        self._elapsed = 0.0
        self._delay_remaining = 0.0
        self._cycles_completed = 0
        self._is_reversing_leg = False
        self._progress = 0.0
        self._set_state(PlaybackState.Begin)

    def Destroy(self):
        """Membatalkan Tween dan membersihkan seluruh listener sinyal."""
        if self._playback_state in (PlaybackState.Playing, PlaybackState.Delayed, PlaybackState.Paused):
            self._service._unregister(self)
            self._set_state(PlaybackState.Cancelled)
        self.Completed.Clear()
        self.PlaybackStateChanged.Clear()
        self.Updated.Clear()
        self._start_properties.clear()
        self._active_properties.clear()

    def _step(self, dt: float) -> bool:
        """Memajukan simulasi Tween sebesar `dt` detik. Mengembalikan True jika masih aktif."""
        if self._playback_state == PlaybackState.Delayed:
            self._delay_remaining -= dt
            if self._delay_remaining > 0.0:
                return True
            overshoot = -self._delay_remaining
            self._delay_remaining = 0.0
            self._set_state(PlaybackState.Playing)
            if self.TweenInfo.Time <= 0.0:
                self._finish_immediately()
                return False
            dt = overshoot

        if self._playback_state != PlaybackState.Playing:
            return False

        duration = self.TweenInfo.Time
        if duration <= 0.0:
            self._finish_immediately()
            return False

        self._elapsed += dt
        while self._elapsed >= duration and self._playback_state == PlaybackState.Playing:
            self._elapsed -= duration

            if self.TweenInfo.Reverses and not self._is_reversing_leg:
                # Selesai fase maju (0 -> 1), masuk ke fase balik (1 -> 0)
                self._apply_progress(1.0)
                self._is_reversing_leg = True
                continue

            # Selesai 1 siklus penuh
            self._apply_progress(1.0)
            self._is_reversing_leg = False
            self._cycles_completed += 1

            total_cycles = -1 if self.TweenInfo.RepeatCount < 0 else (1 + self.TweenInfo.RepeatCount)
            if total_cycles > 0 and self._cycles_completed >= total_cycles:
                self._set_state(PlaybackState.Completed)
                self.Completed.Fire(PlaybackState.Completed)
                return False

            # Jika ada DelayTime antar repeat cycle
            if self.TweenInfo.DelayTime > 0.0:
                self._delay_remaining = max(0.0, self.TweenInfo.DelayTime - self._elapsed)
                self._elapsed = 0.0
                if self._delay_remaining > 0.0:
                    self._set_state(PlaybackState.Delayed)
                    return True

        if self._playback_state == PlaybackState.Playing:
            self._apply_progress(self._elapsed / duration)
            return True

        return False

    # Alias snake_case
    play = Play
    pause = Pause
    cancel = Cancel
    reset = Reset
    destroy = Destroy


# ==============================================================================
# TWEEN COMPOSITES: SEQUENCE & PARALLEL (UNTUK KOREOGRAFI UI & INTRO)
# ==============================================================================
class TweenSequence:
    """Menjalankan daftar Tween secara berurutan (satu selesai -> berikutnya jalan)."""

    def __init__(self, *tweens: Tween):
        self._tweens: List[Tween] = list(tweens)
        self._index: int = -1
        self._conn: Optional[SignalConnection] = None
        self.PlaybackState: PlaybackState = PlaybackState.Begin
        self.Completed: TweenSignal = TweenSignal()

    def Play(self):
        if not self._tweens:
            self.PlaybackState = PlaybackState.Completed
            self.Completed.Fire(PlaybackState.Completed)
            return
        self._index = 0
        self.PlaybackState = PlaybackState.Playing
        self._play_current()

    def _play_current(self):
        if self._conn is not None:
            self._conn.Disconnect()
            self._conn = None

        if self._index < 0 or self._index >= len(self._tweens):
            self.PlaybackState = PlaybackState.Completed
            self.Completed.Fire(PlaybackState.Completed)
            return

        cur = self._tweens[self._index]
        self._conn = cur.Completed.Once(self._on_step_finished)
        cur.Play()

    def _on_step_finished(self, state: PlaybackState):
        if state == PlaybackState.Cancelled:
            self.PlaybackState = PlaybackState.Cancelled
            self.Completed.Fire(PlaybackState.Cancelled)
            return
        self._index += 1
        self._play_current()

    def Cancel(self):
        if self._conn is not None:
            self._conn.Disconnect()
            self._conn = None
        if 0 <= self._index < len(self._tweens):
            self._tweens[self._index].Cancel()
        self.PlaybackState = PlaybackState.Cancelled
        self.Completed.Fire(PlaybackState.Cancelled)

    play = Play
    cancel = Cancel


class TweenGroup:
    """Menjalankan beberapa Tween secara bersamaan dan memicu `Completed` saat semua selesai."""

    def __init__(self, *tweens: Tween):
        self._tweens: List[Tween] = list(tweens)
        self._remaining: int = 0
        self._conns: List[SignalConnection] = []
        self.PlaybackState: PlaybackState = PlaybackState.Begin
        self.Completed: TweenSignal = TweenSignal()

    def Play(self):
        self._clear_conns()
        if not self._tweens:
            self.PlaybackState = PlaybackState.Completed
            self.Completed.Fire(PlaybackState.Completed)
            return

        self._remaining = len(self._tweens)
        self.PlaybackState = PlaybackState.Playing
        for tw in self._tweens:
            self._conns.append(tw.Completed.Once(self._on_member_done))
            tw.Play()

    def _on_member_done(self, _state: PlaybackState):
        self._remaining -= 1
        if self._remaining <= 0:
            self._clear_conns()
            self.PlaybackState = PlaybackState.Completed
            self.Completed.Fire(PlaybackState.Completed)

    def Cancel(self):
        self._clear_conns()
        for tw in self._tweens:
            tw.Cancel()
        self.PlaybackState = PlaybackState.Cancelled
        self.Completed.Fire(PlaybackState.Cancelled)

    def _clear_conns(self):
        for c in self._conns:
            c.Disconnect()
        self._conns.clear()

    play = Play
    cancel = Cancel


# ==============================================================================
# TWEENSERVICE MANAGER
# ==============================================================================
class TweenServiceClass:
    """
    Service terpusat ala Roblox `game:GetService("TweenService")`.
    - `TweenService.Create(instance, tweenInfo, propertyTable) -> Tween`
    - `TweenService.GetValue(alpha, easingStyle, easingDirection) -> float`
    - `TweenService.update(dt)` dipanggil sekali per frame di main loop.
    """

    def __init__(self):
        self._active_tweens: List[Tween] = []
        self._named_tweens: Dict[str, Tween] = {}
        self.TimeScale: float = 1.0
        self.Paused: bool = False

    def Create(
        self,
        instance: Any,
        tween_info: Optional[TweenInfo] = None,
        property_table: Optional[Dict[str, Any]] = None,
        *,
        name: Optional[str] = None,
        ignore_time_scale: bool = False,
    ) -> Tween:
        """Membuat instance `Tween` baru (belum berjalan sampai `.Play()` dipanggil)."""
        info = tween_info if tween_info is not None else TweenInfo()
        if property_table is None:
            raise ValueError("TweenService.Create membutuhkan 'property_table'.")

        if name:
            prev = self._named_tweens.get(name)
            if prev is not None and prev.IsPlaying:
                prev.Cancel()

        tween = Tween(
            service=self,
            instance=instance,
            tween_info=info,
            property_table=property_table,
            ignore_time_scale=ignore_time_scale,
        )
        if name:
            self._named_tweens[name] = tween
        return tween

    def GetValue(
        self,
        alpha: float,
        easing_style: Union[EasingStyle, str] = EasingStyle.Quad,
        easing_direction: Union[EasingDirection, str] = EasingDirection.Out,
    ) -> float:
        """Identik dengan `TweenService:GetValue(alpha, easingStyle, easingDirection)`."""
        style = _coerce_easing_style(easing_style)
        direction = _coerce_easing_direction(easing_direction)
        return evaluate_easing(alpha, style, direction)

    def TweenValue(
        self,
        start_val: Any,
        end_val: Any,
        setter: Callable[[Any], None],
        tween_info: Optional[TweenInfo] = None,
        *,
        name: Optional[str] = None,
        auto_play: bool = True,
        ignore_time_scale: bool = False,
    ) -> Tween:
        """Helper praktis untuk menganimasikan nilai skalar/vektor/warna langsung ke fungsi setter."""
        target = ValueTarget(start_val, setter=setter)
        tw = self.Create(
            target,
            tween_info or TweenInfo(0.25, EasingStyle.Quad, EasingDirection.Out),
            {"Value": end_val},
            name=name,
            ignore_time_scale=ignore_time_scale,
        )
        if auto_play:
            tw.Play()
        return tw

    def Sequence(self, *tweens: Tween) -> TweenSequence:
        return TweenSequence(*tweens)

    def Parallel(self, *tweens: Tween) -> TweenGroup:
        return TweenGroup(*tweens)

    def _register(self, tween: Tween):
        if tween not in self._active_tweens:
            self._active_tweens.append(tween)

    def _unregister(self, tween: Tween):
        if tween in self._active_tweens:
            self._active_tweens.remove(tween)

    def _resolve_conflicts(self, incoming: Tween):
        """Membatalkan properti yang bertabrakan pada Tween aktif lain untuk Instance yang sama."""
        incoming_keys = set(incoming._goal_properties.keys())
        if not incoming_keys:
            return

        for existing in list(self._active_tweens):
            if existing is incoming:
                continue
            if existing.Instance is incoming.Instance:
                overlap = incoming_keys.intersection(existing._active_properties.keys())
                if overlap:
                    existing._override_properties(overlap)

    def CancelTweensOnInstance(self, instance: Any, properties: Optional[TypingSequence[str]] = None):
        """Membatalkan semua Tween aktif (atau properti tertentu) pada suatu Instance."""
        prop_set = set(properties) if properties is not None else None
        for tw in list(self._active_tweens):
            if tw.Instance is instance:
                if prop_set is None:
                    tw.Cancel()
                else:
                    overlap = prop_set.intersection(tw._active_properties.keys())
                    if overlap:
                        tw._override_properties(overlap)

    def GetActiveTweens(self, instance: Optional[Any] = None) -> List[Tween]:
        if instance is None:
            return list(self._active_tweens)
        return [tw for tw in self._active_tweens if tw.Instance is instance]

    def PauseAll(self):
        self.Paused = True

    def ResumeAll(self):
        self.Paused = False

    def CancelAll(self):
        for tw in list(self._active_tweens):
            tw.Cancel()
        self._active_tweens.clear()
        self._named_tweens.clear()

    def update(self, dt: float):
        """Memperbarui semua Tween aktif; panggil sekali per frame di game loop."""
        if self.Paused or not self._active_tweens:
            return

        raw_dt = max(0.0, float(dt))
        scaled_dt = raw_dt * max(0.0, float(self.TimeScale))

        for tw in list(self._active_tweens):
            step_dt = raw_dt if tw.IgnoreTimeScale else scaled_dt
            if step_dt <= 0.0:
                continue
            still_running = tw._step(step_dt)
            if not still_running:
                self._unregister(tw)

    # Alias snake_case
    create = Create
    get_value = GetValue
    tween_value = TweenValue
    sequence = Sequence
    parallel = Parallel
    cancel_tweens_on_instance = CancelTweensOnInstance
    get_active_tweens = GetActiveTweens
    pause_all = PauseAll
    resume_all = ResumeAll
    cancel_all = CancelAll


# Singleton global siap pakai layaknya `game:GetService("TweenService")`
TweenService = TweenServiceClass()


__all__ = [
    "Enum",
    "EasingStyle",
    "EasingDirection",
    "PlaybackState",
    "Color3",
    "UDim2",
    "SignalConnection",
    "TweenSignal",
    "TweenInfo",
    "Tween",
    "TweenSequence",
    "TweenGroup",
    "ValueTarget",
    "TweenServiceClass",
    "TweenService",
    "evaluate_easing",
]