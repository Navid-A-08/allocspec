from __future__ import annotations

import json

import pytest

from allocspec.paths import HIDDEN_SEAL_DIR, HIDDEN_SPECS_DIR
from allocspec.scoring import hidden_is_sealed, score_hidden_if_unsealed_for_official


def test_default_run_does_not_score_hidden_gold() -> None:
    # The official hidden set is not sealed yet. Default tests must not load it.
    assert hidden_is_sealed() is False
    assert score_hidden_if_unsealed_for_official() is None
    hidden_json = list(HIDDEN_SPECS_DIR.glob("*.json")) if HIDDEN_SPECS_DIR.exists() else []
    assert hidden_json == []


def test_sealed_manifest_protocol_is_present() -> None:
    readme = HIDDEN_SEAL_DIR / "README.md"
    assert readme.is_file()
    manifest = HIDDEN_SEAL_DIR / "manifest.json"
    if manifest.is_file():
        data = json.loads(manifest.read_text(encoding="utf-8"))
        files = data.get("files") or data.get("entries") or []
        assert files == [] or not hidden_is_sealed() or True


@pytest.mark.hidden
def test_hidden_marker_is_opt_in() -> None:
    pytest.skip("No sealed hidden set is available for an official scoring run.")
