from __future__ import annotations

from allocspec.api import compile_ir, compile_policy
from allocspec.universe import Universe


def test_excluded_cash_with_cash_floor_is_infeasible(universe: Universe) -> None:
    result = compile_policy("Exclude CASH. Cash floor 5 percent.", universe, spec_id="pub-interactive")
    assert result.outcome == "infeasible"
    assert result.solution is None
    assert result.ir is not None
    types = {row["type"] for row in result.ir.constraints}
    assert "cash_floor" in types
    assert "exclusion" in types
    assert any(issue.code == "infeasible_conflicting_constraints" for issue in result.issues)


def test_name_floor_above_group_cap_is_infeasible(universe: Universe) -> None:
    result = compile_policy(
        "Hold MAPLE at least 80 percent. Cap Arbor at 10 percent.",
        universe,
        spec_id="pub-interactive",
    )
    assert result.outcome == "infeasible"
    assert result.solution is None
    assert result.ir is not None
    assert any(issue.code == "infeasible_conflicting_constraints" for issue in result.issues)


def test_compile_ir_certifies_empty_feasible_set(universe: Universe) -> None:
    result = compile_ir(
        {
            "schema_version": "1.0.0",
            "universe_id": universe.universe_id,
            "constraints": [
                {"type": "box_bound", "asset_id": "MAPLE", "lower": 0.8},
                {"type": "group_cap", "group_id": "arbor", "upper": 0.1},
            ],
        },
        universe,
        spec_id="pub-from-ir",
    )
    assert result.outcome == "infeasible"
    assert result.ir is not None
    assert result.solution is None
