"""Provisional Acrel register profiles: MUST verify against physical meter/manual.

Based on the previously-tested GPro ADL200/ADL400 family mapping; the
ADL400 Slave 39 register mapping is NOT independently confirmed yet.
"""
from __future__ import annotations
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Field:
    address: int
    count: int
    scale: float
    signed: bool = False


ADL400 = {
    "kwh": Field(0x0000, 2, 0.01),
    "v_a": Field(0x0061, 1, 0.1),
    "v_b": Field(0x0062, 1, 0.1),
    "v_c": Field(0x0063, 1, 0.1),
    "i_a": Field(0x0064, 1, 0.01),
    "i_b": Field(0x0065, 1, 0.01),
    "i_c": Field(0x0066, 1, 0.01),
    "kw": Field(0x006A, 1, 0.001, True),
    "pf": Field(0x0076, 1, 0.001, True),
}
ADL200 = {
    "kwh": Field(0x0000, 2, 0.01),
    "v_a": Field(0x000B, 1, 0.1),
    "i_a": Field(0x000C, 1, 0.01),
    "kw": Field(0x000D, 1, 0.001, True),
    "pf": Field(0x0010, 1, 0.001, True),
}
PROFILES = {"ADL200": ADL200, "ADL400": ADL400, "ADL400-D": ADL400}
METRIC_KEYS = tuple(ADL400.keys())


def read_profile(client, slave: int, model: str, level: str = "energy") -> tuple[dict, dict]:
    if model not in PROFILES:
        raise ValueError(f"Model meter tidak dikenal: {model}")
    if level not in ("energy", "full"):
        raise ValueError("Level harus energy/full")
    chosen = {"kwh": PROFILES[model]["kwh"]} if level == "energy" else PROFILES[model]
    data = dict.fromkeys(METRIC_KEYS)
    evidence = {}
    for key, field in chosen.items():
        regs = client.read_holding(slave, field.address, field.count)
        if len(regs) != field.count:
            raise ValueError(f"Register {key}: respons tidak lengkap")
        raw = regs[0] if field.count == 1 else ((regs[0] << 16) | regs[1])
        if field.signed and raw >= 1 << (field.count * 16 - 1):
            raw -= 1 << (field.count * 16)
        data[key] = round(raw * field.scale, 5)
        evidence[key] = {"address": field.address, "registers": regs}
    validate_reading(data)
    return data, evidence


def validate_reading(data: dict):
    value = data.get("kwh")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("kWh tidak valid")
    if not 0 <= value <= 100_000_000:
        raise ValueError("kWh di luar batas konservatif: cek peta register")
    for key, val in data.items():
        if val is None:
            continue
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
            raise ValueError(f"{key} bukan angka valid")
        if key.startswith("v_") and not 0 <= val <= 1000:
            raise ValueError(f"Tegangan {key} di luar rentang")
        if key.startswith("i_") and not 0 <= val <= 100000:
            raise ValueError(f"Arus {key} di luar rentang")
    if data.get("pf") is not None and not -1 <= data["pf"] <= 1:
        raise ValueError("Power factor di luar rentang")
