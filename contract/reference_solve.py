"""Normative numeric solver for a canonical AllocSpec IR on a fixture universe.

This is not an English parser. Given a universe and a compiled IR, it either
returns an optimal weight vector (max expected return, then min ||w||^2) or
reports that the feasible set is empty. Any implementation solver that
matches these results within contract/tolerances.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import linprog, minimize

CONTRACT_DIR = Path(__file__).resolve().parent
TYPE_ORDER = {
    "cash_floor": 0,
    "single_name_cap": 1,
    "box_bound": 2,
    "group_cap": 3,
    "exclusion": 4,
    "exclusion_group": 5,
    "one_way_turnover": 6,
}


def load_tolerances(path: Path | None = None) -> dict[str, Any]:
    path = path or CONTRACT_DIR / "tolerances.json"
    return json.loads(path.read_text(encoding="utf-8"))


def asset_index(universe: dict[str, Any]) -> dict[str, int]:
    return {a["asset_id"]: i for i, a in enumerate(universe["assets"])}


def vectors(universe: dict[str, Any]) -> tuple[list[str], np.ndarray, np.ndarray]:
    ids = [a["asset_id"] for a in universe["assets"]]
    r = np.array([a["expected_return"] for a in universe["assets"]], dtype=float)
    w0 = np.array([a["current_weight"] for a in universe["assets"]], dtype=float)
    return ids, r, w0


def _empty_bounds(n: int) -> tuple[np.ndarray, np.ndarray]:
    return np.zeros(n, dtype=float), np.ones(n, dtype=float)


def applied_bounds(
    universe: dict[str, Any], ir: dict[str, Any], tol: dict[str, Any]
) -> tuple[np.ndarray, np.ndarray, list[tuple[np.ndarray, float]], list[tuple[str, int, int]]]:
    """Return lower, upper, inequality rows (a, b) for a'w <= b, and a list of
    (kind, extra) descriptors. Raises ValueError on a self-contradictory single box.
    """
    ids, _, _ = vectors(universe)
    idx = asset_index(universe)
    n = len(ids)
    lower, upper = _empty_bounds(n)
    ineq: list[tuple[np.ndarray, float]] = []
    ratio = float(tol["ratio_atol"])
    constraint_notes: list[tuple[str, int, int]] = []

    def cash_index() -> int:
        if "CASH" not in idx:
            raise ValueError("universe must include CASH")
        return idx["CASH"]

    for c in ir.get("constraints") or []:
        typ = c["type"]
        if typ == "cash_floor":
            i = cash_index()
            lower[i] = max(lower[i], float(c["lower"]))
        elif typ == "single_name_cap":
            except_ids = set(c["except_asset_ids"])
            cap = float(c["upper"])
            for aid, i in idx.items():
                if aid not in except_ids:
                    upper[i] = min(upper[i], cap)
        elif typ == "box_bound":
            i = idx[c["asset_id"]]
            if "lower" in c:
                lower[i] = max(lower[i], float(c["lower"]))
            if "upper" in c:
                upper[i] = min(upper[i], float(c["upper"]))
            if lower[i] > upper[i] + ratio:
                # A lone merged box that contradicts itself is a bad limit, not a
                # solver infeasibility. The caller decides how to surface it.
                raise ValueError("invalid_bad_limit")
        elif typ == "group_cap":
            a = np.zeros(n)
            for asset in universe["assets"]:
                if asset["group_id"] == c["group_id"]:
                    a[idx[asset["asset_id"]]] = 1.0
            ineq.append((a, float(c["upper"])))
        elif typ == "exclusion":
            i = idx[c["asset_id"]]
            # Do not wipe a prior lower bound (e.g. cash_floor). A positive
            # lower plus a zero upper is an empty feasible set.
            lower[i] = max(lower[i], 0.0)
            upper[i] = min(upper[i], 0.0)
        elif typ == "exclusion_group":
            for asset in universe["assets"]:
                if asset["group_id"] == c["group_id"]:
                    i = idx[asset["asset_id"]]
                    lower[i] = max(lower[i], 0.0)
                    upper[i] = min(upper[i], 0.0)
        elif typ == "one_way_turnover":
            # Handled as slacks in the solver, not as a simple bound.
            constraint_notes.append(("one_way_turnover", -1, -1))
        else:
            raise ValueError(f"unknown constraint type: {typ}")

        if typ != "one_way_turnover" and lower.min() < -ratio:
            raise ValueError("invalid_bad_limit")

    return lower, upper, ineq, constraint_notes


def turnover_tau(ir: dict[str, Any]) -> float | None:
    taus = [float(c["upper"]) for c in ir.get("constraints") or [] if c["type"] == "one_way_turnover"]
    if not taus:
        return None
    return min(taus)


def solve_ir(
    universe: dict[str, Any], ir: dict[str, Any], tolerances: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Return {status: 'ok'|'infeasible'|'invalid_bad_limit', ...}."""
    tol = tolerances or load_tolerances()
    ids, r, w0 = vectors(universe)
    idx = asset_index(universe)
    n = len(ids)
    try:
        lower, upper, ineq, _ = applied_bounds(universe, ir, tol)
    except ValueError as exc:
        if str(exc) == "invalid_bad_limit":
            return {"status": "invalid_bad_limit"}
        raise

    ratio = float(tol["ratio_atol"])
    if np.any(lower > upper + ratio):
        # After merging exclusions with floors, this is an empty feasible set
        # unless it was already raised as a self-contradictory single box.
        return {"status": "infeasible"}

    tau = turnover_tau(ir)
    use_t = tau is not None
    n_var = n + n if use_t else n

    c = np.zeros(n_var)
    c[:n] = -r  # maximize r'w

    bounds = [(float(lower[i]), float(upper[i])) for i in range(n)]
    if use_t:
        bounds.extend([(0.0, None)] * n)

    A_eq = np.zeros((1, n_var))
    A_eq[0, :n] = 1.0
    b_eq = np.array([1.0])

    A_ub_rows: list[np.ndarray] = []
    b_ub: list[float] = []
    for a, b in ineq:
        row = np.zeros(n_var)
        row[:n] = a
        A_ub_rows.append(row)
        b_ub.append(b)

    if use_t:
        # t_i >= w_i - w0_i  =>  w_i - t_i <= w0_i
        # t_i >= w0_i - w_i  =>  -w_i - t_i <= -w0_i
        # sum t_i <= 2 * tau
        for i in range(n):
            row_pos = np.zeros(n_var)
            row_pos[i] = 1.0
            row_pos[n + i] = -1.0
            A_ub_rows.append(row_pos)
            b_ub.append(float(w0[i]))
            row_neg = np.zeros(n_var)
            row_neg[i] = -1.0
            row_neg[n + i] = -1.0
            A_ub_rows.append(row_neg)
            b_ub.append(float(-w0[i]))
        row_tau = np.zeros(n_var)
        row_tau[n:] = 1.0
        A_ub_rows.append(row_tau)
        b_ub.append(float(2.0 * tau))

    A_ub = np.vstack(A_ub_rows) if A_ub_rows else None
    b_ub_arr = np.array(b_ub, dtype=float) if b_ub else None

    res = linprog(
        c,
        A_ub=A_ub,
        b_ub=b_ub_arr,
        A_eq=A_eq,
        b_eq=b_eq,
        bounds=bounds,
        method="highs",
        options={"time_limit": 10.0},
    )
    if not res.success:
        # highs status: 2 is infeasible, 3 is unbounded (should not happen)
        return {"status": "infeasible"}

    w_lp = np.array(res.x[:n], dtype=float)
    z_star = float(r @ w_lp)
    obj_atol = float(tol["objective_atol"])

    def objective_qp(x: np.ndarray) -> float:
        w = x[:n]
        return float(w @ w)

    cons = [{"type": "eq", "fun": lambda x: np.sum(x[:n]) - 1.0}]
    cons.append({"type": "ineq", "fun": lambda x, rr=r, z=z_star, a=obj_atol: rr @ x[:n] - (z - a)})
    for a, b in ineq:
        cons.append({"type": "ineq", "fun": lambda x, aa=a, bb=b: bb - aa @ x[:n]})
    if use_t:
        for i in range(n):
            cons.append({"type": "ineq", "fun": lambda x, i=i: x[n + i] - (x[i] - w0[i])})
            cons.append({"type": "ineq", "fun": lambda x, i=i: x[n + i] - (w0[i] - x[i])})
        cons.append({"type": "ineq", "fun": lambda x, t=tau: (2.0 * t) - np.sum(x[n:])})

    x0 = np.zeros(n_var)
    x0[:n] = w_lp
    if use_t:
        x0[n:] = np.abs(w_lp - w0)

    qp_bounds = bounds
    qp = minimize(
        objective_qp,
        x0,
        method="SLSQP",
        bounds=qp_bounds,
        constraints=cons,
        options={"ftol": 1e-14, "maxiter": 2000},
    )
    if qp.success:
        w = np.array(qp.x[:n], dtype=float)
        # Keep the first-stage objective; snap tiny negatives.
        w = np.clip(w, 0.0, 1.0)
        if abs(w.sum() - 1.0) > 0:
            w = w / w.sum()
    else:
        w = w_lp

    # Prefer the LP point if the QP drifted off the optimum or feasibility.
    if (r @ w) < z_star - obj_atol or not _feasible(universe, ir, w, tol):
        w = w_lp

    w = _clip_budget(w, lower, upper, float(tol["budget_atol"]))
    if not _feasible(universe, ir, w, tol):
        # Numerical fallback: return the LP point if it is feasible, else infeasible.
        if _feasible(universe, ir, w_lp, tol):
            w = w_lp
        else:
            return {"status": "infeasible"}

    weights = {ids[i]: float(w[i]) for i in range(n)}
    binding = _binding(universe, ir, w, tol)
    return {
        "status": "ok",
        "weights": weights,
        "objective_value": float(r @ w),
        "binding_constraints": binding,
    }


def _clip_budget(w: np.ndarray, lower: np.ndarray, upper: np.ndarray, budget_atol: float) -> np.ndarray:
    w = np.minimum(np.maximum(w, lower), upper)
    s = w.sum()
    if abs(s - 1.0) <= max(budget_atol, 1e-15):
        return w
    # Distribute residual on slack in the direction we need, without violating boxes.
    residual = 1.0 - s
    if residual > 0:
        room = upper - w
        if room.sum() <= 0:
            return w
        w = w + residual * (room / room.sum())
    else:
        room = w - lower
        if room.sum() <= 0:
            return w
        w = w + residual * (room / room.sum())
    return w


def _feasible(universe: dict[str, Any], ir: dict[str, Any], w: np.ndarray, tol: dict[str, Any]) -> bool:
    ids, _, w0 = vectors(universe)
    idx = asset_index(universe)
    catol = float(tol["constraint_atol"])
    batol = float(tol["budget_atol"])
    if abs(float(w.sum()) - 1.0) > batol:
        return False
    if np.any(w < -catol) or np.any(w > 1.0 + catol):
        return False
    try:
        lower, upper, ineq, _ = applied_bounds(universe, ir, tol)
    except ValueError:
        return False
    if np.any(w < lower - catol) or np.any(w > upper + catol):
        return False
    for a, b in ineq:
        if float(a @ w) > b + catol:
            return False
    tau = turnover_tau(ir)
    if tau is not None:
        one_way = 0.5 * float(np.abs(w - w0).sum())
        if one_way > tau + catol:
            return False
    return True


def _binding(universe: dict[str, Any], ir: dict[str, Any], w: np.ndarray, tol: dict[str, Any]) -> list[dict[str, Any]]:
    catol = float(tol["constraint_atol"])
    ids, _, w0 = vectors(universe)
    idx = asset_index(universe)
    out: list[dict[str, Any]] = []
    for c in ir.get("constraints") or []:
        typ = c["type"]
        if typ == "cash_floor":
            slack = float(w[idx["CASH"]] - c["lower"])
            if slack <= catol:
                out.append({"type": typ, "slack": max(0.0, slack)})
        elif typ == "single_name_cap":
            except_ids = set(c["except_asset_ids"])
            for aid, i in idx.items():
                if aid not in except_ids:
                    slack = float(c["upper"] - w[i])
                    if slack <= catol:
                        out.append({"type": typ, "asset_id": aid, "slack": max(0.0, slack)})
        elif typ == "box_bound":
            i = idx[c["asset_id"]]
            slacks = []
            if "lower" in c:
                slacks.append(float(w[i] - c["lower"]))
            if "upper" in c:
                slacks.append(float(c["upper"] - w[i]))
            slack = min(slacks) if slacks else 0.0
            if slack <= catol:
                item = {"type": typ, "asset_id": c["asset_id"], "slack": max(0.0, slack)}
                out.append(item)
        elif typ == "group_cap":
            total = 0.0
            for asset in universe["assets"]:
                if asset["group_id"] == c["group_id"]:
                    total += float(w[idx[asset["asset_id"]]])
            slack = float(c["upper"] - total)
            if slack <= catol:
                out.append({"type": typ, "group_id": c["group_id"], "slack": max(0.0, slack)})
        elif typ == "exclusion":
            slack = float(w[idx[c["asset_id"]]])
            if slack <= catol:
                out.append({"type": typ, "asset_id": c["asset_id"], "slack": max(0.0, slack)})
        elif typ == "exclusion_group":
            total = 0.0
            for asset in universe["assets"]:
                if asset["group_id"] == c["group_id"]:
                    total += float(w[idx[asset["asset_id"]]])
            if total <= catol:
                out.append({"type": typ, "group_id": c["group_id"], "slack": max(0.0, total)})
        elif typ == "one_way_turnover":
            one_way = 0.5 * float(np.abs(w - w0).sum())
            slack = float(c["upper"] - one_way)
            if slack <= catol:
                out.append({"type": typ, "slack": max(0.0, slack)})
    return out


def canonicalize(ir: dict[str, Any]) -> dict[str, Any]:
    """Apply the SPEC canonicalization rules. Does not invent constraints."""
    universe_id = ir["universe_id"]
    raw = list(ir.get("constraints") or [])

    exclusions = {}
    exclusion_groups = set()
    boxes: dict[str, dict[str, float]] = {}
    group_caps: dict[str, float] = {}
    cash_floors: list[float] = []
    turnovers: list[float] = []
    name_caps: list[dict[str, Any]] = []

    for c in raw:
        typ = c["type"]
        if typ == "exclusion":
            exclusions[c["asset_id"]] = True
        elif typ == "exclusion_group":
            exclusion_groups.add(c["group_id"])
        elif typ == "group_cap":
            if float(c["upper"]) == 0.0 or abs(float(c["upper"])) <= 0:
                exclusion_groups.add(c["group_id"])
            else:
                gid = c["group_id"]
                group_caps[gid] = min(group_caps.get(gid, 1.0), float(c["upper"]))
        elif typ == "box_bound":
            aid = c["asset_id"]
            entry = boxes.setdefault(aid, {})
            if "lower" in c:
                entry["lower"] = max(entry.get("lower", 0.0), float(c["lower"]))
            if "upper" in c:
                entry["upper"] = min(entry.get("upper", 1.0), float(c["upper"]))
        elif typ == "cash_floor":
            cash_floors.append(float(c["lower"]))
        elif typ == "one_way_turnover":
            turnovers.append(float(c["upper"]))
        elif typ == "single_name_cap":
            name_caps.append(
                {
                    "type": "single_name_cap",
                    "upper": float(c["upper"]),
                    "except_asset_ids": sorted(c["except_asset_ids"]),
                }
            )
        else:
            raise ValueError(f"unknown constraint type: {typ}")

    # Cash lower bound becomes cash_floor; exclusion beats a zero box.
    if "CASH" in boxes and "lower" in boxes["CASH"]:
        cash_floors.append(boxes["CASH"].pop("lower"))
        if not boxes["CASH"]:
            del boxes["CASH"]

    for aid in list(boxes):
        if aid in exclusions and boxes[aid].get("upper", 1.0) <= 0.0 and "lower" not in boxes[aid]:
            del boxes[aid]
        elif aid in exclusions:
            # Keep any non-redundant remainder; upper 0 is implied by exclusion.
            if boxes[aid].get("upper", 1.0) <= 0.0:
                boxes[aid].pop("upper", None)
            if not boxes[aid]:
                del boxes[aid]

    constraints: list[dict[str, Any]] = []
    if cash_floors:
        constraints.append({"type": "cash_floor", "lower": max(cash_floors)})
    constraints.extend(sorted(name_caps, key=lambda c: (c["upper"], tuple(c["except_asset_ids"]))))
    for aid in sorted(boxes):
        item = {"type": "box_bound", "asset_id": aid}
        item.update(boxes[aid])
        constraints.append(item)
    for gid in sorted(group_caps):
        if gid not in exclusion_groups:
            constraints.append({"type": "group_cap", "group_id": gid, "upper": group_caps[gid]})
    for aid in sorted(exclusions):
        constraints.append({"type": "exclusion", "asset_id": aid})
    for gid in sorted(exclusion_groups):
        constraints.append({"type": "exclusion_group", "group_id": gid})
    if turnovers:
        constraints.append({"type": "one_way_turnover", "upper": min(turnovers)})

    constraints.sort(
        key=lambda c: (
            TYPE_ORDER[c["type"]],
            c.get("asset_id") or c.get("group_id") or "",
        )
    )
    return {"schema_version": "1.0.0", "universe_id": universe_id, "constraints": constraints}


def weights_close(pred: dict[str, float], gold: dict[str, float], tol: dict[str, Any]) -> bool:
    keys = set(pred) | set(gold)
    diffs = [abs(float(pred.get(k, 0.0)) - float(gold.get(k, 0.0))) for k in keys]
    return max(diffs, default=0.0) <= float(tol["weight_atol"]) and sum(diffs) <= float(tol["weight_l1_atol"])
