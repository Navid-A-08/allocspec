"""Plain-language presentation of compile results for the local page."""

from __future__ import annotations

from allocspec.api import compile_policy
from allocspec.explain import constraint_in_english, format_percent, present


def test_cash_floor_mentions_concentration_and_english_constraints(universe):
    result = compile_policy("Cash floor 5 percent.", universe)
    view = present(result, universe)
    assert view["outcome"] == "ok"
    assert view["outcome_label"] == "OK"
    assert view["weights"] is not None
    assert any(row["asset_id"] == "OCHRE" for row in view["weights"])
    assert "OCHRE" in view["why"]
    assert "concentrated" in view["why"]
    assert view["constraints"] == ["Cash must be at least 5%"]
    assert all("{" not in line and "[" not in line for line in view["constraints"])


def test_non_ok_outcomes_have_no_weight_vector(universe):
    cases = [
        ("Cap Arbor at 20.", "ambiguous", "Ambiguous"),
        ("Hold at least 20 percent in Arbor.", "invalid", "Invalid"),
        ("Hold MAPLE at least 80 percent. Cap Arbor at 10 percent.", "infeasible", "Infeasible"),
    ]
    for text, outcome, label in cases:
        view = present(compile_policy(text, universe), universe)
        assert view["outcome"] == outcome
        assert view["outcome_label"] == label
        assert view["weights"] is None
        assert view["bindings"] is None
        assert view["headline"]
        assert view["why"]


def test_group_cap_and_turnover_in_english(universe):
    result = compile_policy(
        "Cap Arbor at 30 percent. One-way turnover at most 15 percent.",
        universe,
    )
    view = present(result, universe)
    assert view["outcome"] == "ok"
    assert "Arbor group at most 30%" in view["constraints"]
    assert "One-way turnover at most 15%" in view["constraints"]
    assert view["weights"]
    # A diversified book should not be described as a single-name concentration.
    assert "concentrated in OCHRE" not in view["why"]


def test_infeasible_cash_exclusion_explains_the_conflict(universe):
    view = present(compile_policy("Exclude CASH. Cash floor 5 percent.", universe), universe)
    assert view["outcome"] == "infeasible"
    assert view["weights"] is None
    assert any(line == "CASH is excluded" for line in view["constraints"])
    assert any(line.startswith("Cash must be at least") for line in view["constraints"])
    assert "excluded" in view["why"].lower()
    assert "floor" in view["why"].lower()


def test_format_percent_is_compact():
    assert format_percent(0.05) == "5%"
    assert format_percent(0.15) == "15%"
    assert format_percent(0.125) == "12.5%"


def test_constraint_helper_matches_required_phrasing(universe):
    assert constraint_in_english({"type": "cash_floor", "lower": 0.05}, universe) == (
        "Cash must be at least 5%"
    )
    assert constraint_in_english(
        {"type": "group_cap", "group_id": "arbor", "upper": 0.3}, universe
    ) == "Arbor group at most 30%"
