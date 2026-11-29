from __future__ import annotations

import json
from pathlib import Path

import pytest

from allocspec.paths import CONTRACT_EXAMPLES_DIR
from allocspec.scoring import official_public_cases
from allocspec.universe import Universe, load_universe


@pytest.fixture(scope="session")
def universe() -> Universe:
    return load_universe()


@pytest.fixture(scope="session")
def official_examples() -> list[Path]:
    return sorted(CONTRACT_EXAMPLES_DIR.glob("case.*.json"))


@pytest.fixture(scope="session")
def public_cases() -> list[Path]:
    return official_public_cases()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
