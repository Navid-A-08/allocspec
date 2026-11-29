#!/usr/bin/env python3
"""Validate AllocSpec contract schemas, examples, and gold numeric results."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012
from jsonschema import Draft202012Validator

CONTRACT_DIR = Path(__file__).resolve().parent
EXAMPLES_DIR = CONTRACT_DIR / "examples"

SCHEMA_FILES = [
    "defs.schema.json",
    "universe.schema.json",
    "ir.schema.json",
    "result.schema.json",
    "case.schema.json",
]


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def build_registry() -> Registry:
    registry = Registry()
    for name in SCHEMA_FILES:
        schema = load_json(CONTRACT_DIR / name)
        registry = registry.with_resource(name, Resource.from_contents(schema, default_specification=DRAFT202012))
    return registry


def validator_for(registry: Registry, name: str) -> Draft202012Validator:
    schema = load_json(CONTRACT_DIR / name)
    return Draft202012Validator(schema, registry=registry)


def check_universe(universe: dict, tolerances: dict) -> list[str]:
    errors: list[str] = []
    ids = [a["asset_id"] for a in universe["assets"]]
    if len(ids) != len(set(ids)):
        errors.append("duplicate asset_id")
    if ids.count("CASH") != 1:
        errors.append("universe must contain exactly one CASH asset")
    cash = next(a for a in universe["assets"] if a["asset_id"] == "CASH")
    if cash["group_id"] != "cash":
        errors.append("CASH must have group_id cash")
    group_ids = {g["group_id"] for g in universe["groups"]}
    if "cash" not in group_ids:
        errors.append("groups must include cash")
    for a in universe["assets"]:
        if a["group_id"] not in group_ids:
            errors.append(f"asset {a['asset_id']} has unknown group_id {a['group_id']}")
    weights = [a["current_weight"] for a in universe["assets"]]
    if abs(sum(weights) - 1.0) > float(tolerances["budget_atol"]):
        errors.append(f"current_weight sums to {sum(weights)}, not 1")
    rets = [a["expected_return"] for a in universe["assets"]]
    if len(set(rets)) != len(rets):
        errors.append("expected_return values must be unique")
    if not (21 <= len(universe["assets"]) <= 31):
        errors.append(f"v1 fixture should have ~20–30 assets plus CASH; got {len(universe['assets'])}")
    return errors


def check_case_invariants(case: dict, universe: dict, tolerances: dict) -> list[str]:
    from reference_solve import solve_ir, canonicalize, weights_close, _feasible, vectors

    errors: list[str] = []
    gold = case["gold"]
    outcome = gold["outcome"]
    ir = gold["ir"]
    solution = gold["solution"]
    codes = gold["required_issue_codes"]

    if case["universe_id"] != universe["universe_id"]:
        errors.append(f"{case['spec_id']}: universe_id mismatch")
    if case["hand_written_gold"] is not True:
        errors.append(f"{case['spec_id']}: hand_written_gold must be true")
    if case["split"] != "public":
        errors.append(f"{case['spec_id']}: contract examples must be public (hidden cases belong under the seal)")

    if outcome == "ok":
        if codes:
            errors.append(f"{case['spec_id']}: ok gold must have empty required_issue_codes")
        if ir is None or solution is None:
            errors.append(f"{case['spec_id']}: ok gold requires ir and solution")
            return errors
        canonical = canonicalize(ir)
        if canonical != ir:
            errors.append(f"{case['spec_id']}: ir is not in canonical form")
        solved = solve_ir(universe, ir, tolerances)
        if solved["status"] != "ok":
            errors.append(f"{case['spec_id']}: reference_solve did not return ok ({solved})")
            return errors
        if not weights_close(solution["weights"], solved["weights"], tolerances):
            errors.append(f"{case['spec_id']}: gold weights diverge from reference_solve")
        if abs(solution["objective_value"] - solved["objective_value"]) > float(tolerances["objective_atol"]):
            errors.append(f"{case['spec_id']}: gold objective_value diverges from reference_solve")
        ids, _, _ = vectors(universe)
        missing = [i for i in ids if i not in solution["weights"]]
        extra = [i for i in solution["weights"] if i not in ids]
        if missing or extra:
            errors.append(f"{case['spec_id']}: weight keys mismatch universe (missing={missing}, extra={extra})")
        w = np.array([solution["weights"][i] for i in ids], dtype=float)
        if abs(float(w.sum()) - 1.0) > float(tolerances["budget_atol"]):
            errors.append(f"{case['spec_id']}: gold weights sum to {w.sum()}")
        if not _feasible(universe, ir, w, tolerances):
            errors.append(f"{case['spec_id']}: gold weights violate constraints")
    elif outcome == "infeasible":
        if "infeasible_conflicting_constraints" not in codes:
            errors.append(f"{case['spec_id']}: infeasible gold must require infeasible_conflicting_constraints")
        if ir is None or solution is not None:
            errors.append(f"{case['spec_id']}: infeasible gold requires ir and a null solution")
            return errors
        if canonicalize(ir) != ir:
            errors.append(f"{case['spec_id']}: ir is not in canonical form")
        solved = solve_ir(universe, ir, tolerances)
        if solved["status"] != "infeasible":
            errors.append(f"{case['spec_id']}: reference_solve did not certify infeasible ({solved})")
    elif outcome in {"ambiguous", "invalid"}:
        prefix = "ambiguous_" if outcome == "ambiguous" else "invalid_"
        if not codes or any(not c.startswith(prefix) for c in codes):
            errors.append(f"{case['spec_id']}: {outcome} gold must list only {prefix}* required codes")
        if ir is not None or solution is not None:
            errors.append(f"{case['spec_id']}: {outcome} gold must have null ir and null solution")
    else:
        errors.append(f"{case['spec_id']}: unknown outcome {outcome}")
    return errors


def main() -> int:
    sys.path.insert(0, str(CONTRACT_DIR))
    registry = build_registry()
    universe_validator = validator_for(registry, "universe.schema.json")
    case_validator = validator_for(registry, "case.schema.json")
    tolerances = load_json(CONTRACT_DIR / "tolerances.json")
    version = load_json(CONTRACT_DIR / "version.json")

    errors: list[str] = []
    if version.get("schema_version") != "1.0.0" or version.get("status") != "frozen-v1":
        errors.append("version.json is not frozen v1.0.0")
    if version.get("v1_llm_path") is not False:
        errors.append("v1_llm_path must be false")

    universe_path = EXAMPLES_DIR / "universe.v1.json"
    universe = load_json(universe_path)
    for err in sorted(universe_validator.iter_errors(universe), key=lambda e: list(e.path)):
        errors.append(f"{universe_path.name}: {err.message} at {list(err.path)}")
    errors.extend(check_universe(universe, tolerances))

    cases = sorted(EXAMPLES_DIR.glob("case.*.json"))
    if len(cases) < 8:
        errors.append(f"expected a few gold examples covering all outcomes; found {len(cases)}")
    outcomes: Counter[str] = Counter()
    for path in cases:
        case = load_json(path)
        for err in sorted(case_validator.iter_errors(case), key=lambda e: list(e.path)):
            errors.append(f"{path.name}: {err.message} at {list(err.path)}")
        errors.extend(check_case_invariants(case, universe, tolerances))
        outcomes[case["gold"]["outcome"]] += 1

    for needed in ("ok", "ambiguous", "invalid", "infeasible"):
        if outcomes[needed] < 1:
            errors.append(f"examples are missing outcome {needed}")

    if errors:
        print("AllocSpec contract validation FAILED")
        for e in errors:
            print(" -", e)
        return 1

    print("AllocSpec contract validation passed")
    print(f" universe: {universe['universe_id']} ({len(universe['assets'])} assets)")
    print(" examples: " + ", ".join(f"{k}={v}" for k, v in sorted(outcomes.items())))
    print(f" version: {version['contract_version']} {version['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
