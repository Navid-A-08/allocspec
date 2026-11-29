from __future__ import annotations

from pathlib import Path

from allocspec.api import compile_policy
from allocspec.reference import reference_solve
from allocspec.scoring import load_case
from allocspec.tolerances import load_tolerances, weight_atol
from allocspec.universe import Universe


def test_official_ok_weights_match_within_tolerance(
    official_examples: list[Path], universe: Universe
) -> None:
    ref = reference_solve()
    tol = load_tolerances()
    ok_cases = []
    for path in official_examples:
        gold = load_case(path)
        if gold["gold"]["outcome"] != "ok":
            continue
        ok_cases.append(gold)
        predicted = compile_policy(gold["spec_text"], universe, spec_id=gold["spec_id"])
        assert predicted.outcome == "ok"
        assert predicted.solution is not None
        assert ref.weights_close(
            predicted.solution.weights, gold["gold"]["solution"]["weights"], tol
        )
        assert (
            abs(predicted.solution.objective_value - gold["gold"]["solution"]["objective_value"])
            <= tol["objective_atol"]
        )
    assert ok_cases, "expected official ok cases"
    assert weight_atol() == tol["weight_atol"]


def test_weights_sum_to_one(universe: Universe) -> None:
    result = compile_policy("Cash floor 5 percent.", universe, spec_id="pub-interactive")
    assert result.solution is not None
    total = sum(result.solution.weights.values())
    assert abs(total - 1.0) <= 1e-8
    assert set(result.solution.weights) == set(universe.asset_ids())
    assert all(weight >= -1e-12 for weight in result.solution.weights.values())
