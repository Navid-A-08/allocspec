"""Public and sealed-hidden scoring against official case files."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Optional

from allocspec.api import compile_policy
from allocspec.models import CompileResult
from allocspec.paths import CONTRACT_EXAMPLES_DIR, HIDDEN_SEAL_DIR, HIDDEN_SPECS_DIR, PUBLIC_SPECS_DIR
from allocspec.reference import reference_solve
from allocspec.schema import validate_case_document
from allocspec.tolerances import load_tolerances
from allocspec.universe import Universe, load_universe

FAMILY = {
    "ok": set(),
    "ambiguous": {
        "ambiguous_bare_number",
        "ambiguous_missing_limit",
        "ambiguous_turnover_measure",
        "ambiguous_scope",
        "ambiguous_conflicting_reading",
        "ambiguous_other",
    },
    "invalid": {
        "invalid_unsupported_construct",
        "invalid_unknown_asset",
        "invalid_unknown_group",
        "invalid_malformed",
        "invalid_out_of_subset",
        "invalid_bad_limit",
    },
    "infeasible": {"infeasible_conflicting_constraints"},
}


def load_case(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_case_document(data)
    if errors:
        raise ValueError(f"{path}: " + "; ".join(errors))
    return data


def iter_case_paths(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.glob("*.json") if p.is_file())


def official_public_cases() -> list[Path]:
    examples = iter_case_paths(CONTRACT_EXAMPLES_DIR)
    extra = iter_case_paths(PUBLIC_SPECS_DIR)
    # Prefer official examples when a spec_id is duplicated.
    seen = set()
    out: list[Path] = []
    for path in examples + extra:
        try:
            spec_id = json.loads(path.read_text(encoding="utf-8")).get("spec_id")
        except json.JSONDecodeError:
            continue
        if path.parent == CONTRACT_EXAMPLES_DIR and path.name.startswith("universe"):
            continue
        if not str(path.name).startswith("case.") and path.parent == CONTRACT_EXAMPLES_DIR:
            if "universe" in path.name:
                continue
        if spec_id in seen:
            continue
        if path.parent == CONTRACT_EXAMPLES_DIR and not path.name.startswith("case."):
            continue
        seen.add(spec_id)
        out.append(path)
    return out


def gold_block(case: dict[str, Any]) -> dict[str, Any]:
    return case["gold"]


def score_result(predicted: CompileResult, gold: dict[str, Any], universe: Universe) -> dict[str, Any]:
    pred = predicted.to_json_dict()
    ref = reference_solve()
    tol = load_tolerances()
    expected = gold_block(gold)
    reasons: list[str] = []
    outcome_ok = pred.get("outcome") == expected["outcome"]
    if not outcome_ok:
        reasons.append(f"outcome {pred.get('outcome')} != {expected['outcome']}")

    required = set(expected.get("required_issue_codes") or [])
    pred_codes = {item["code"] for item in pred.get("issues") or []}
    if not required.issubset(pred_codes):
        reasons.append(f"missing issue codes {sorted(required - pred_codes)}")
    extras = pred_codes - required
    allowed = FAMILY.get(expected["outcome"], set())
    if extras - allowed:
        reasons.append(f"extra issue codes {sorted(extras - allowed)}")

    ir_ok = True
    gold_ir = expected.get("ir")
    pred_ir = pred.get("ir")
    if expected["outcome"] in {"ambiguous", "invalid"}:
        if pred_ir is not None:
            ir_ok = False
            reasons.append("IR must be null for ambiguous or invalid outcomes")
        if pred.get("solution") is not None:
            reasons.append("solution must be null for a non-ok outcome")
    else:
        if gold_ir is None or pred_ir is None:
            ir_ok = False
            reasons.append("IR is required for ok and infeasible outcomes")
        else:
            if ref.canonicalize(pred_ir) != ref.canonicalize(gold_ir):
                ir_ok = False
                reasons.append("canonical IR does not match gold")

    weights_ok = True
    if expected["outcome"] == "ok":
        gold_sol = expected.get("solution") or {}
        pred_sol = pred.get("solution")
        if pred_sol is None or not gold_sol:
            weights_ok = False
            reasons.append("missing gold or predicted solution")
        else:
            if not ref.weights_close(pred_sol["weights"], gold_sol["weights"], tol):
                weights_ok = False
                reasons.append("weights are outside tolerance")
            obj = gold_sol.get("objective_value")
            if obj is not None and abs(float(pred_sol["objective_value"]) - float(obj)) > tol["objective_atol"]:
                weights_ok = False
                reasons.append("objective_value is outside tolerance")
    elif pred.get("solution") is not None:
        weights_ok = False
        reasons.append("solution must be null unless the outcome is ok")

    passed = not reasons
    return {
        "spec_id": gold.get("spec_id"),
        "passed": passed,
        "outcome_ok": outcome_ok,
        "ir_ok": ir_ok,
        "weights_ok": weights_ok,
        "reasons": reasons,
    }


def score_cases(paths: list[Path], universe: Optional[Universe] = None) -> dict[str, Any]:
    universe = universe or load_universe()
    rows = []
    for path in paths:
        gold = load_case(path)
        predicted = compile_policy(gold["spec_text"], universe, spec_id=gold["spec_id"])
        row = score_result(predicted, gold, universe)
        row["path"] = str(path)
        rows.append(row)
    n = len(rows) or 1
    return {
        "n": len(rows),
        "passed": sum(1 for r in rows if r["passed"]),
        "outcome_accuracy": sum(1 for r in rows if r["outcome_ok"]) / n,
        "ir_exact": sum(1 for r in rows if r["ir_ok"]) / n,
        "weight_match": sum(1 for r in rows if r["weights_ok"]) / n,
        "rows": rows,
    }


def score_public(universe: Optional[Universe] = None) -> dict[str, Any]:
    return score_cases(official_public_cases(), universe)


def hidden_is_sealed() -> bool:
    manifest = HIDDEN_SEAL_DIR / "manifest.json"
    if not manifest.is_file():
        return False
    data = json.loads(manifest.read_text(encoding="utf-8"))
    files = data.get("files") or data.get("entries") or []
    return bool(files)


def score_hidden_if_unsealed_for_official(universe: Optional[Universe] = None) -> Optional[dict[str, Any]]:
    """Score hidden cases only when a sealed manifest lists them.

    Default development tests must not load hidden gold.
    """

    if not hidden_is_sealed() or not HIDDEN_SPECS_DIR.is_dir():
        return None
    return score_cases(iter_case_paths(HIDDEN_SPECS_DIR), universe)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
