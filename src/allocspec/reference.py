"""Import the normative ``reference_solve.py`` without packing it."""

from __future__ import annotations

import importlib.util
from functools import lru_cache
from types import ModuleType

from allocspec.paths import CONTRACT_DIR


@lru_cache(maxsize=1)
def reference_solve() -> ModuleType:
    path = CONTRACT_DIR / "reference_solve.py"
    spec = importlib.util.spec_from_file_location("allocspec_contract_reference_solve", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load reference solver from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
