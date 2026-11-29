"""Project paths. The frozen contract under ``contract/`` is the source of truth."""

from __future__ import annotations

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parents[1]
CONTRACT_DIR = PROJECT_ROOT / "contract"
CONTRACT_EXAMPLES_DIR = CONTRACT_DIR / "examples"
UNIVERSE_PATH = CONTRACT_EXAMPLES_DIR / "universe.v1.json"
PUBLIC_SPECS_DIR = PROJECT_ROOT / "specs" / "public"
HIDDEN_SPECS_DIR = PROJECT_ROOT / "specs" / "hidden"
HIDDEN_SEAL_DIR = CONTRACT_DIR / "sealed"
