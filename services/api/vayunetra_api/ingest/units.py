"""Unit normalisation to the contract units: ug/m3 for every pollutant except CO in mg/m3.
Gas conversions use 25 °C and 1 atm (molar volume 24.45 L), the convention CPCB and OpenAQ use."""
from __future__ import annotations

MOLAR_VOLUME_L = 24.45
MW = {"no2": 46.0055, "so2": 64.066, "co": 28.010, "o3": 47.997, "nh3": 17.031}
CONTRACT_UNIT = {"pm25": "ug/m3", "pm10": "ug/m3", "no2": "ug/m3", "so2": "ug/m3", "o3": "ug/m3", "nh3": "ug/m3",
                 "co": "mg/m3"}

_ALIASES = {"µg/m³": "ug/m3", "μg/m³": "ug/m3", "ug/m3": "ug/m3", "ug/m³": "ug/m3", "µg/m3": "ug/m3",
            "mg/m³": "mg/m3", "mg/m3": "mg/m3", "ppm": "ppm", "ppb": "ppb"}


def normalise_unit(u: str) -> str:
    key = (u or "").strip()
    if key in _ALIASES:
        return _ALIASES[key]
    raise ValueError(f"unknown unit {u!r}")


def to_contract(pollutant: str, value: float, unit: str) -> tuple[float, str, str | None]:
    """(value, contract unit, conversion note or None)."""
    target = CONTRACT_UNIT[pollutant]
    u = normalise_unit(unit)
    note = None
    if u in ("ppm", "ppb"):
        if pollutant not in MW:
            raise ValueError(f"cannot convert {u} for {pollutant}")
        ppb = value * 1000 if u == "ppm" else value
        ug = ppb * MW[pollutant] / MOLAR_VOLUME_L
        note = f"converted from {u} at 25C/1atm"
    elif u == "mg/m3":
        ug = value * 1000
    else:
        ug = value
    out = ug / 1000 if target == "mg/m3" else ug
    if u != target and note is None:
        note = f"converted from {u}"
    return round(out, 3 if target == "mg/m3" else 2), target, note
