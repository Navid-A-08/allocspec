from __future__ import annotations

from pathlib import Path

from allocspec.api import compile_policy
from allocspec.scoring import load_case, score_result
from allocspec.universe import Universe


def test_all_official_examples_match_gold(official_examples: list[Path], universe: Universe) -> None:
    assert official_examples, "contract/examples must contain official gold cases"
    failed = []
    for path in official_examples:
        gold = load_case(path)
        predicted = compile_policy(gold["spec_text"], universe, spec_id=gold["spec_id"])
        row = score_result(predicted, gold, universe)
        if not row["passed"]:
            failed.append(f"{gold['spec_id']}: {'; '.join(row['reasons'])}")
    assert not failed, "official example failures:\n" + "\n".join(failed)
