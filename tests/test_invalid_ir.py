from __future__ import annotations

from allocspec.api import compile_ir, compile_policy
from allocspec.universe import Universe


def test_self_contradictory_box_is_invalid(universe: Universe) -> None:
    result = compile_ir(
        {
            "schema_version": "1.0.0",
            "universe_id": universe.universe_id,
            "constraints": [
                {"type": "box_bound", "asset_id": "MAPLE", "lower": 0.10, "upper": 0.05},
            ],
        },
        universe,
        spec_id="pub-from-ir",
    )
    assert result.outcome == "invalid"
    assert any(issue.code == "invalid_bad_limit" for issue in result.issues)
    assert result.ir is None
    assert result.solution is None


def test_schema_invalid_ir_is_rejected(universe: Universe) -> None:
    result = compile_ir(
        {
            "schema_version": "1.0.0",
            "universe_id": universe.universe_id,
            "constraints": [{"type": "cash_floor"}],
        },
        universe,
        spec_id="pub-from-ir",
    )
    assert result.outcome == "invalid"
    assert any(issue.code == "invalid_malformed" for issue in result.issues)


def test_unknown_asset_policy_has_null_ir(universe: Universe) -> None:
    result = compile_policy("Exclude ZEPHYR.", universe, spec_id="pub-interactive")
    assert result.outcome == "invalid"
    assert result.ir is None
    assert result.solution is None
    assert any(issue.code == "invalid_unknown_asset" for issue in result.issues)
