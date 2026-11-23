"""Unit conversion for extracted values (spec §10.5). Deliberately small: linear conversions within one quantity
type, plus degrees Celsius. A unit that is not listed cannot be converted, and the caller must treat the value as
not established rather than guess."""

import re

# unit -> (dimension, factor to the base unit, offset): base = value * factor + offset
_UNITS: dict[str, tuple[str, float, float]] = {
    # length, base m
    "mm": ("length", 1e-3, 0),
    "cm": ("length", 1e-2, 0),
    "dm": ("length", 1e-1, 0),
    "m": ("length", 1, 0),
    "km": ("length", 1e3, 0),
    # temperature, base K
    "degc": ("temperature", 1, 273.15),
    "k": ("temperature", 1, 0),
    # density, base kg/m3
    "kg/m3": ("density", 1, 0),
    "t/m3": ("density", 1e3, 0),
    "g/cm3": ("density", 1e3, 0),
    # mass flow, base kg/s
    "kg/s": ("mass_flow", 1, 0),
    "kg/h": ("mass_flow", 1 / 3600, 0),
    "t/h": ("mass_flow", 1000 / 3600, 0),
    "t/d": ("mass_flow", 1000 / 86400, 0),
    # pressure and distributed load, base Pa
    "pa": ("pressure", 1, 0),
    "kpa": ("pressure", 1e3, 0),
    "mpa": ("pressure", 1e6, 0),
    "mbar": ("pressure", 1e2, 0),
    "bar": ("pressure", 1e5, 0),
    "n/m2": ("pressure", 1, 0),
    "kn/m2": ("pressure", 1e3, 0),
    "mmwg": ("pressure", 9.80665, 0),
    # dimensionless and counts
    "": ("dimensionless", 1, 0),
}
_ALIASES = {
    "°c": "degc",
    "deg c": "degc",
    "degrees c": "degc",
    "degree c": "degc",
    "celsius": "degc",
    "t/hour": "t/h",
    "t/hr": "t/h",
    "tph": "t/h",
    "t/day": "t/d",
    "kg/hour": "kg/h",
    "mm wg": "mmwg",
    "mm wc": "mmwg",
    "mmh2o": "mmwg",
    "mm h2o": "mmwg",
    "m.a.s.l.": "m",
    "masl": "m",
    "m a.s.l.": "m",
    "-": "",
    "pcs": "",
    "no.": "",
}


def normalize_unit(unit: str | None) -> str | None:
    """The canonical spelling of a unit, or None if the unit is unknown."""
    u = " ".join((unit or "").replace("³", "3").replace("²", "2").replace("^", "").split()).casefold()
    u = _ALIASES.get(u, u)
    u = re.sub(r"\s*/\s*", "/", u)
    u = _ALIASES.get(u, u)
    return u if u in _UNITS else None


def convert(value: float, from_unit: str | None, to_unit: str) -> float | None:
    """``value`` in ``to_unit``, or None if either unit is unknown or the quantity types differ."""
    a, b = normalize_unit(from_unit), normalize_unit(to_unit)
    if a is None or b is None:
        return None
    (dim_a, factor_a, offset_a), (dim_b, factor_b, offset_b) = _UNITS[a], _UNITS[b]
    if dim_a != dim_b:
        return None
    return (value * factor_a + offset_a - offset_b) / factor_b


def same_unit(a: str | None, b: str | None) -> bool:
    na, nb = normalize_unit(a), normalize_unit(b)
    return na is not None and na == nb


def occurs_in(unit: str, text: str) -> bool:
    """Whether ``unit``, in any spelling of the same unit, is written in ``text`` as a separate word."""
    canonical = normalize_unit(unit)
    spellings = {unit} | ({canonical} if canonical else set())
    spellings |= {alias for alias, target in _ALIASES.items() if canonical is not None and target == canonical}
    flat = " ".join(text.replace("³", "3").replace("²", "2").split()).casefold()
    for spelling in (s for s in spellings if s):
        s = " ".join(spelling.replace("³", "3").replace("²", "2").split()).casefold()
        if re.search(rf"(?<![a-z0-9]){re.escape(s)}(?![a-z0-9])", flat):
            return True
    return False
