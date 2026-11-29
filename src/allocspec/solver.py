"""Solve a canonical IR using the contract's normative reference solver."""

from __future__ import annotations

from typing import Any

from allocspec.reference import reference_solve
from allocspec.tolerances import load_tolerances
from allocspec.universe import Universe


def solve_canonical_ir(universe: Universe, ir: dict[str, Any]) -> dict[str, Any]:
    return reference_solve().solve_ir(universe.raw, ir, load_tolerances())


def canonicalize_ir(ir: dict[str, Any]) -> dict[str, Any]:
    return reference_solve().canonicalize(ir)
