"""Numeric tolerances from the frozen contract."""

from __future__ import annotations

import json
from functools import lru_cache

from allocspec.paths import CONTRACT_DIR


@lru_cache(maxsize=1)
def load_tolerances() -> dict[str, float]:
    data = json.loads((CONTRACT_DIR / "tolerances.json").read_text(encoding="utf-8"))
    out: dict[str, float] = {}
    for key, value in data.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out[key] = float(value)
    return out


def weight_atol() -> float:
    return load_tolerances()["weight_atol"]


def weight_l1_atol() -> float:
    return load_tolerances()["weight_l1_atol"]


def budget_atol() -> float:
    return load_tolerances()["budget_atol"]


def constraint_atol() -> float:
    return load_tolerances()["constraint_atol"]


def objective_atol() -> float:
    return load_tolerances()["objective_atol"]


def ratio_atol() -> float:
    return load_tolerances()["ratio_atol"]
