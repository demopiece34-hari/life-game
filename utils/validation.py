from __future__ import annotations
import math


def clean_text(value: object, max_length: int = 500) -> str:
    text = str(value or "").strip()
    if len(text) > max_length:
        raise ValueError(f"Text must be {max_length} characters or fewer.")
    return text


def positive_number(value: object, field: str = "Value", allow_zero: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be a number.")
    if not math.isfinite(number) or (number < 0 if allow_zero else number <= 0):
        raise ValueError(f"{field} must be {'zero or greater' if allow_zero else 'greater than zero'}.")
    return number


def clamp(value: float, low: float = 0, high: float = 100) -> float:
    return max(low, min(float(value), high))
