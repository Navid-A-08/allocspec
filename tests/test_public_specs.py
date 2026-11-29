from __future__ import annotations

from pathlib import Path

from allocspec.api import compile_policy
from allocspec.scoring import load_case, score_public, score_result
from allocspec.universe import Universe


def test_public_suite_has_at_least_forty_cases(public_cases: list[Path]) -> None:
    assert len(public_cases) >= 40


def test_every_public_case_matches_gold(public_cases: list[Path], universe: Universe) -> None:
    failed = []
    for path in public_cases:
        gold = load_case(path)
        predicted = compile_policy(gold["spec_text"], universe, spec_id=gold["spec_id"])
        row = score_result(predicted, gold, universe)
        if not row["passed"]:
            failed.append(f"{gold['spec_id']}: {'; '.join(row['reasons'])}")
    assert not failed, "public gold failures:\n" + "\n".join(failed)


def test_score_public_is_clean() -> None:
    report = score_public()
    assert report["n"] >= 40
    assert report["passed"] == report["n"]
    assert report["outcome_accuracy"] == 1.0
    assert report["ir_exact"] == 1.0
    assert report["weight_match"] == 1.0
