"""Plain-language presentation of a compile result for the local demo."""

from __future__ import annotations

from typing import Any, Optional

from allocspec.models import CompileResult
from allocspec.universe import Universe

OUTCOME_LABELS = {
    "ok": "OK",
    "ambiguous": "Ambiguous",
    "invalid": "Invalid",
    "infeasible": "Infeasible",
}

WEIGHT_DISPLAY_FLOOR = 1e-9
CONCENTRATION_SHARE = 0.80
BOUND_ATOL = 1e-6


def format_percent(value: float) -> str:
    pct = float(value) * 100.0
    rounded = round(pct)
    if abs(pct - rounded) < 1e-8:
        return f"{int(rounded)}%"
    text = f"{pct:.4f}".rstrip("0").rstrip(".")
    return f"{text}%"


def _group_name(universe: Universe, group_id: str) -> str:
    for group in universe.groups:
        if group.group_id == group_id:
            return group.display_name
    return group_id


def _asset_name(universe: Universe, asset_id: str) -> str:
    try:
        return universe.get(asset_id).display_name
    except KeyError:
        return asset_id


def constraint_in_english(item: dict[str, Any], universe: Universe) -> str:
    kind = item["type"]
    if kind == "cash_floor":
        return f"Cash must be at least {format_percent(item['lower'])}"
    if kind == "group_cap":
        name = _group_name(universe, item["group_id"])
        return f"{name} group at most {format_percent(item['upper'])}"
    if kind == "box_bound":
        name = item["asset_id"]
        lower = item.get("lower")
        upper = item.get("upper")
        if lower is not None and upper is not None:
            return (
                f"{name} must be between {format_percent(lower)} "
                f"and {format_percent(upper)}"
            )
        if lower is not None:
            return f"{name} must be at least {format_percent(lower)}"
        if upper is not None:
            return f"{name} must be at most {format_percent(upper)}"
        return f"{name} has a box bound"
    if kind == "single_name_cap":
        except_ids = item.get("except_asset_ids") or []
        if except_ids:
            return (
                f"No single name may exceed {format_percent(item['upper'])}, "
                f"except {', '.join(except_ids)}"
            )
        return f"No single name may exceed {format_percent(item['upper'])}"
    if kind == "exclusion":
        return f"{item['asset_id']} is excluded"
    if kind == "exclusion_group":
        name = _group_name(universe, item["group_id"])
        return f"The {name} group is excluded"
    if kind == "one_way_turnover":
        return f"One-way turnover at most {format_percent(item['upper'])}"
    return f"Constraint of type {kind}"


def _highest_expected_return_name(universe: Universe) -> Optional[str]:
    risky = [asset for asset in universe.assets if asset.asset_id != "CASH"]
    if not risky:
        return None
    return max(risky, key=lambda asset: asset.expected_return).asset_id


def _nonzero_weights(weights: dict[str, float]) -> list[tuple[str, float]]:
    rows = [(key, value) for key, value in weights.items() if value > WEIGHT_DISPLAY_FLOOR]
    rows.sort(key=lambda item: (-item[1], item[0]))
    return rows


def _concentrated_name(weights: dict[str, float]) -> Optional[str]:
    residual = [
        (key, value)
        for key, value in weights.items()
        if key != "CASH" and value > WEIGHT_DISPLAY_FLOOR
    ]
    if not residual:
        return None
    residual.sort(key=lambda item: -item[1])
    total = sum(value for _, value in residual)
    if total <= WEIGHT_DISPLAY_FLOOR:
        return None
    top_name, top_weight = residual[0]
    if len(residual) == 1 or top_weight / total >= CONCENTRATION_SHARE:
        return top_name
    return None


def _cash_floor_only(constraints: list[dict[str, Any]]) -> bool:
    return bool(constraints) and all(item.get("type") == "cash_floor" for item in constraints)


def _join_names(names: list[str]) -> str:
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f", and {names[-1]}"


def bindings_in_english(
    bindings: list[dict[str, Any]],
    constraints: list[dict[str, Any]],
    weights: dict[str, float],
    universe: Universe,
) -> list[str]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in bindings:
        grouped.setdefault(item["type"], []).append(item)

    lines: list[str] = []
    if "cash_floor" in grouped:
        floor = next((item["lower"] for item in constraints if item["type"] == "cash_floor"), None)
        if floor is not None:
            lines.append(
                f"The cash floor is binding; cash is at its {format_percent(floor)} minimum."
            )
        else:
            lines.append("The cash floor is binding.")

    if "single_name_cap" in grouped:
        cap = next((item for item in constraints if item["type"] == "single_name_cap"), None)
        assets = sorted(
            {
                item.get("asset_id")
                for item in grouped["single_name_cap"]
                if item.get("asset_id")
            }
        )
        label = format_percent(cap["upper"]) if cap else "the"
        if assets:
            lines.append(
                f"The {label} single-name cap is binding for {_join_names(assets)}."
            )
        else:
            lines.append(f"The {label} single-name cap is binding.")

    if "box_bound" in grouped:
        for item in grouped["box_bound"]:
            asset_id = item.get("asset_id")
            box = next(
                (
                    row
                    for row in constraints
                    if row["type"] == "box_bound" and row.get("asset_id") == asset_id
                ),
                None,
            )
            weight = weights.get(asset_id or "", 0.0)
            if box and box.get("lower") is not None and abs(weight - box["lower"]) <= BOUND_ATOL:
                lines.append(
                    f"{asset_id} is at its lower bound of {format_percent(box['lower'])}."
                )
            elif box and box.get("upper") is not None and abs(weight - box["upper"]) <= BOUND_ATOL:
                lines.append(
                    f"{asset_id} is at its upper bound of {format_percent(box['upper'])}."
                )
            else:
                lines.append(f"The box bound on {asset_id} is binding.")

    if "group_cap" in grouped:
        for item in grouped["group_cap"]:
            group_id = item.get("group_id")
            cap = next(
                (
                    row
                    for row in constraints
                    if row["type"] == "group_cap" and row.get("group_id") == group_id
                ),
                None,
            )
            name = _group_name(universe, group_id) if group_id else "the group"
            if cap:
                lines.append(
                    f"The {name} group cap of {format_percent(cap['upper'])} is binding."
                )
            else:
                lines.append(f"The {name} group cap is binding.")

    if "exclusion" in grouped:
        assets = [item.get("asset_id") for item in grouped["exclusion"] if item.get("asset_id")]
        if assets:
            verb = "is" if len(assets) == 1 else "are"
            lines.append(f"{_join_names(assets)} {verb} held at zero, as required.")

    if "exclusion_group" in grouped:
        names = [
            _group_name(universe, item["group_id"])
            for item in grouped["exclusion_group"]
            if item.get("group_id")
        ]
        if names:
            verb = "is" if len(names) == 1 else "are"
            lines.append(f"The {_join_names(names)} group {verb} held at zero, as required.")

    if "one_way_turnover" in grouped:
        cap = next((item for item in constraints if item["type"] == "one_way_turnover"), None)
        if cap:
            lines.append(
                f"The one-way turnover limit of {format_percent(cap['upper'])} is binding."
            )
        else:
            lines.append("The one-way turnover limit is binding.")

    known = {
        "cash_floor",
        "single_name_cap",
        "box_bound",
        "group_cap",
        "exclusion",
        "exclusion_group",
        "one_way_turnover",
    }
    for kind in grouped:
        if kind not in known:
            lines.append(f"The {kind.replace('_', ' ')} constraint is binding.")
    return lines


def _infeasible_why(constraints: list[dict[str, Any]], universe: Universe) -> str:
    excluded = {item["asset_id"] for item in constraints if item["type"] == "exclusion"}
    has_cash_floor = any(item["type"] == "cash_floor" for item in constraints)
    if "CASH" in excluded and has_cash_floor:
        return "Cash is excluded and also required to meet a floor, which cannot both be true."
    for box in constraints:
        if box["type"] != "box_bound" or box.get("lower") is None:
            continue
        asset_id = box["asset_id"]
        if not universe.is_asset(asset_id):
            continue
        asset = universe.get(asset_id)
        for cap in constraints:
            if cap["type"] != "group_cap" or cap.get("group_id") != asset.group_id:
                continue
            if box["lower"] > cap["upper"] + 1e-12:
                name = _group_name(universe, cap["group_id"])
                return (
                    f"{asset_id} must be at least {format_percent(box['lower'])}, but the "
                    f"{name} group may be at most {format_percent(cap['upper'])}."
                )
    return "The compiled constraints cannot be satisfied together."


def _issue_why(issues: list[Any]) -> Optional[str]:
    for issue in issues:
        message = getattr(issue, "message", None)
        if message:
            text = str(message).strip()
            if text and not text.endswith("."):
                text += "."
            if text:
                return text
    return None


def _sentences(
    result: CompileResult,
    universe: Universe,
    constraints: list[dict[str, Any]],
    weights: dict[str, float],
) -> tuple[str, str]:
    outcome = result.outcome
    if outcome == "ok":
        first = "The policy compiled to a feasible constraint set."
        concentrated = _concentrated_name(weights)
        highest = _highest_expected_return_name(universe)
        if concentrated and highest and concentrated == highest:
            second = (
                f"The official objective maximizes expected return on this fictional book, "
                f"so after the stated constraints are met the remaining weight is concentrated "
                f"in {concentrated}, the name with the highest expected return — that "
                f"concentration is intended, not an error."
            )
        else:
            second = (
                "Weights are the official expected-return optimum on this fictional universe, "
                "with a quadratic tie-break when that optimum is not unique."
            )
        return first, second
    if outcome == "ambiguous":
        first = "The policy is ambiguous, so no constraint program was built."
        second = _issue_why(result.issues) or (
            "The compiler will not invent a missing or unspecified limit."
        )
        return first, second
    if outcome == "invalid":
        first = "The policy is invalid and was not compiled into a program."
        second = _issue_why(result.issues) or "The request falls outside the v1 language."
        return first, second
    first = "The policy compiled, but the constraints have no feasible portfolio."
    second = _infeasible_why(constraints, universe)
    return first, second


def present(result: CompileResult, universe: Universe) -> dict[str, Any]:
    constraints: list[dict[str, Any]] = []
    if result.ir is not None:
        constraints = list(result.ir.to_json_dict().get("constraints") or [])
    weights = dict(result.solution.weights) if result.solution is not None else {}
    headline, why = _sentences(result, universe, constraints, weights)

    weight_rows: Optional[list[dict[str, Any]]] = None
    binding_lines: Optional[list[str]] = None
    if result.outcome == "ok" and result.solution is not None:
        weight_rows = [
            {
                "asset_id": asset_id,
                "display_name": _asset_name(universe, asset_id),
                "weight": weight,
                "percent_label": format_percent(weight),
            }
            for asset_id, weight in _nonzero_weights(weights)
        ]
        raw_bindings = [
            item.model_dump(exclude_none=True)
            for item in (result.solution.binding_constraints or [])
        ]
        if raw_bindings:
            binding_lines = bindings_in_english(raw_bindings, constraints, weights, universe)

    return {
        "outcome": result.outcome,
        "outcome_label": OUTCOME_LABELS[result.outcome],
        "headline": headline,
        "why": why,
        "constraints": [constraint_in_english(item, universe) for item in constraints],
        "weights": weight_rows,
        "bindings": binding_lines,
        "issues": [issue.model_dump(exclude_none=True) for issue in result.issues],
    }
