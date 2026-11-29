from __future__ import annotations

import pytest

from allocspec.api import compile_policy
from allocspec.universe import Universe


@pytest.mark.parametrize(
    "text, outcome, code",
    [
        ("Cash floor 5 percent.", "ok", None),
        ("Exclude EMBER. Cash floor 5 percent.", "ok", None),
        ("Cap Arbor at 30 percent. One-way turnover at most 15 percent.", "ok", None),
        (
            "Set a cash floor of 10 percent. Exclude NETTLE and VETCH. "
            "No more than 8 percent in any single name except CASH. "
            "Cap Loom at 25 percent. Hold MAPLE between 5 and 12 percent.",
            "ok",
            None,
        ),
        ("Hold MAPLE between 5 and 12 percent", "ok", None),
        ("MAPLE at most 8 percent", "ok", None),
        ("MAPLE at least 5 percent", "ok", None),
        ("Cap Arbor at 30 percent", "ok", None),
        ("Exclude NETTLE", "ok", None),
        ("Exclude Dune", "ok", None),
        ("Set a cash floor of 10 percent", "ok", None),
        ("One-way turnover at most 15 percent", "ok", None),
        ("No more than 8 percent in any single name except CASH", "ok", None),
        ("Cap Arbor at 20.", "ambiguous", "ambiguous_bare_number"),
        ("Limit exposure to Loom.", "ambiguous", "ambiguous_missing_limit"),
        (
            "Put more weight in the growth names, at most 20 percent each.",
            "ambiguous",
            "ambiguous_scope",
        ),
        ("Hold at least 20 percent in Arbor.", "invalid", "invalid_unsupported_construct"),
        ("Two-way turnover at most 10 percent.", "invalid", "invalid_unsupported_construct"),
        ("Exclude ZEPHYR.", "invalid", "invalid_unknown_asset"),
    ],
)
def test_official_phrasing(universe: Universe, text: str, outcome: str, code: str | None) -> None:
    result = compile_policy(text, universe, spec_id="pub-interactive")
    assert result.outcome == outcome
    codes = [issue.code for issue in result.issues]
    if code is None:
        assert codes == []
        assert result.ir is not None
    else:
        assert code in codes


def test_does_not_invent_a_percent_cap_from_a_bare_number(universe: Universe) -> None:
    result = compile_policy("Cap Arbor at 20.", universe, spec_id="pub-interactive")
    assert result.outcome == "ambiguous"
    assert result.ir is None
    assert result.solution is None
    assert any(issue.code == "ambiguous_bare_number" for issue in result.issues)
