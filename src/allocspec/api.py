"""Public compile API. Returns a contract result object."""

from __future__ import annotations

from typing import Optional, Union

from allocspec.models import (
    SCHEMA_VERSION,
    BindingConstraint,
    CompileResult,
    ConstraintIR,
    Issue,
    Solution,
)
from allocspec.parser import parse_policy
from allocspec.schema import validate_ir_document, validate_result_document
from allocspec.solver import solve_canonical_ir
from allocspec.universe import Universe, load_universe

DEFAULT_SPEC_ID = "pub-interactive"


def compile_policy(
    text: str,
    universe: Optional[Universe] = None,
    *,
    spec_id: str = DEFAULT_SPEC_ID,
) -> CompileResult:
    universe = universe or load_universe()
    parsed = parse_policy(text, universe)
    issues = list(parsed.issues)
    ir_model: Optional[ConstraintIR] = None
    solution: Optional[Solution] = None
    outcome = parsed.outcome

    if parsed.ir is not None and outcome in {"ok", "infeasible"}:
        schema_errors = validate_ir_document(parsed.ir)
        if schema_errors:
            return CompileResult(
                schema_version=SCHEMA_VERSION,
                spec_id=spec_id,
                universe_id=universe.universe_id,
                outcome="invalid",
                issues=[
                    Issue(
                        code="invalid_malformed",
                        message="The compiled IR failed the frozen schema: " + "; ".join(schema_errors),
                    )
                ],
            )
        ir_model = ConstraintIR.model_validate(parsed.ir)
        solved = solve_canonical_ir(universe, parsed.ir)
        status = solved["status"]
        if status == "invalid_bad_limit":
            return CompileResult(
                schema_version=SCHEMA_VERSION,
                spec_id=spec_id,
                universe_id=universe.universe_id,
                outcome="invalid",
                issues=[
                    Issue(
                        code="invalid_bad_limit",
                        message="A merged box bound has a lower limit above its upper limit.",
                    )
                ],
            )
        if status == "infeasible":
            outcome = "infeasible"
            issues = [
                Issue(
                    code="infeasible_conflicting_constraints",
                    message="The compiled constraints have an empty feasible set.",
                )
            ]
        elif status == "ok":
            outcome = "ok"
            issues = []
            bindings = [
                BindingConstraint(
                    type=row["type"],
                    slack=float(row["slack"]),
                    asset_id=row.get("asset_id"),
                    group_id=row.get("group_id"),
                )
                for row in solved.get("binding_constraints") or []
            ]
            solution = Solution(
                weights={k: float(v) for k, v in solved["weights"].items()},
                objective_value=float(solved["objective_value"]),
                binding_constraints=bindings or None,
            )
        else:
            return CompileResult(
                schema_version=SCHEMA_VERSION,
                spec_id=spec_id,
                universe_id=universe.universe_id,
                outcome="invalid",
                issues=[Issue(code="invalid_malformed", message=f"Unexpected solver status {status}.")],
            )

    result = CompileResult(
        schema_version=SCHEMA_VERSION,
        spec_id=spec_id,
        universe_id=universe.universe_id,
        outcome=outcome,
        issues=issues,
        ir=ir_model if outcome in {"ok", "infeasible"} else None,
        solution=solution if outcome == "ok" else None,
    )
    errors = validate_result_document(result.to_json_dict())
    if errors:
        # Keep a usable result, but surface schema failure as invalid.
        return CompileResult(
            schema_version=SCHEMA_VERSION,
            spec_id=spec_id,
            universe_id=universe.universe_id,
            outcome="invalid",
            issues=[
                Issue(
                    code="invalid_malformed",
                    message="The result failed the frozen schema: " + "; ".join(errors),
                )
            ],
        )
    return result


def compile_ir(
    ir: Union[ConstraintIR, dict],
    universe: Optional[Universe] = None,
    *,
    spec_id: str = "pub-from-ir",
) -> CompileResult:
    universe = universe or load_universe()
    payload = ir.to_json_dict() if isinstance(ir, ConstraintIR) else ir
    errors = validate_ir_document(payload)
    if errors:
        return CompileResult(
            schema_version=SCHEMA_VERSION,
            spec_id=spec_id,
            universe_id=universe.universe_id,
            outcome="invalid",
            issues=[Issue(code="invalid_malformed", message="; ".join(errors))],
        )
    from allocspec.solver import canonicalize_ir

    canonical = canonicalize_ir(payload)
    for item in canonical["constraints"]:
        if item["type"] == "box_bound" and "lower" in item and "upper" in item:
            if item["lower"] > item["upper"]:
                return CompileResult(
                    schema_version=SCHEMA_VERSION,
                    spec_id=spec_id,
                    universe_id=universe.universe_id,
                    outcome="invalid",
                    issues=[Issue(code="invalid_bad_limit", message="A box lower bound exceeds its upper bound.")],
                )
    solved = solve_canonical_ir(universe, canonical)
    if solved["status"] == "infeasible":
        return CompileResult(
            schema_version=SCHEMA_VERSION,
            spec_id=spec_id,
            universe_id=universe.universe_id,
            outcome="infeasible",
            issues=[
                Issue(
                    code="infeasible_conflicting_constraints",
                    message="The compiled constraints have an empty feasible set.",
                )
            ],
            ir=ConstraintIR.model_validate(canonical),
        )
    if solved["status"] != "ok":
        return CompileResult(
            schema_version=SCHEMA_VERSION,
            spec_id=spec_id,
            universe_id=universe.universe_id,
            outcome="invalid",
            issues=[Issue(code="invalid_malformed", message=f"Unexpected solver status {solved['status']}.")],
        )
    bindings = [
        BindingConstraint(
            type=row["type"],
            slack=float(row["slack"]),
            asset_id=row.get("asset_id"),
            group_id=row.get("group_id"),
        )
        for row in solved.get("binding_constraints") or []
    ]
    return CompileResult(
        schema_version=SCHEMA_VERSION,
        spec_id=spec_id,
        universe_id=universe.universe_id,
        outcome="ok",
        issues=[],
        ir=ConstraintIR.model_validate(canonical),
        solution=Solution(
            weights={k: float(v) for k, v in solved["weights"].items()},
            objective_value=float(solved["objective_value"]),
            binding_constraints=bindings or None,
        ),
    )
