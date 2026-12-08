from __future__ import annotations


from typing import TypeVar


Number = TypeVar("Number", int, float)


def Clamp(Value: Number, Minimum: Number, Maximum: Number) -> Number:
    """Clamp a numeric value to an inclusive range."""
    if Minimum > Maximum:
        Minimum, Maximum = Maximum, Minimum
    return max(Minimum, min(Maximum, Value))


def Saturate(Value: float) -> float:
    """Clamp a normalized float to 0.0 through 1.0."""
    return Clamp(float(Value), 0.0, 1.0)


def Lerp(Start: float, End: float, Alpha: float) -> float:
    """Linearly interpolate between two values."""
    return Start + (End - Start) * Saturate(float(Alpha))


def SafeDelta(Delta: float, Minimum: float = 0.0, Maximum: float = 0.05) -> float:
    """Normalize a frame delta for stable simulation updates."""
    try:
        return Clamp(float(Delta), Minimum, Maximum)
    except (TypeError, ValueError):
        return Minimum
