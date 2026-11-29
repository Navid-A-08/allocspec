"""Author public gold cases in the frozen case schema and fill solutions from reference_solve."""

from __future__ import annotations

import json
from pathlib import Path

from allocspec.paths import CONTRACT_DIR, PUBLIC_SPECS_DIR
from allocspec.reference import reference_solve
from allocspec.schema import validate_case_document
from allocspec.solver import canonicalize_ir
from allocspec.tolerances import load_tolerances
from allocspec.universe import load_universe

ROOT = Path(__file__).resolve().parents[1]

CASES: list[dict] = [
    {
        "spec_id": "pub-ok-maple-box-cash",
        "spec_text": "Hold MAPLE at most 8 percent. Cash floor 5 percent.",
        "notes": "Name upper bound plus a cash floor.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "cash_floor", "lower": 0.05},
            {"type": "box_bound", "asset_id": "MAPLE", "upper": 0.08},
        ],
    },
    {
        "spec_id": "pub-ok-exclude-dune",
        "spec_text": "Exclude Dune. Cash floor 5 percent.",
        "notes": "Group exclusion uses exclusion_group, not a zero cap.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "cash_floor", "lower": 0.05},
            {"type": "exclusion_group", "group_id": "dune"},
        ],
    },
    {
        "spec_id": "pub-ok-maple-floor-arbor",
        "spec_text": "MAPLE at least 5 percent. Cap Arbor at 40 percent.",
        "notes": "A name floor inside a looser group cap.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "box_bound", "asset_id": "MAPLE", "lower": 0.05},
            {"type": "group_cap", "group_id": "arbor", "upper": 0.4},
        ],
    },
    {
        "spec_id": "pub-ok-turnover-decimal",
        "spec_text": "One-way turnover at most 0.15",
        "notes": "A decimal already in [0, 1] is used as a fraction.",
        "outcome": "ok",
        "codes": [],
        "constraints": [{"type": "one_way_turnover", "upper": 0.15}],
    },
    {
        "spec_id": "pub-ok-name-cap-bps",
        "spec_text": "No more than 800 bps in any single name except CASH. Cash floor 10 percent.",
        "notes": "Basis-point units convert as X / 10000.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "cash_floor", "lower": 0.1},
            {"type": "single_name_cap", "upper": 0.08, "except_asset_ids": ["CASH"]},
        ],
    },
    {
        "spec_id": "pub-ok-heath-cap",
        "spec_text": "Cap Heath at 35 percent.",
        "notes": "Group cap by display name.",
        "outcome": "ok",
        "codes": [],
        "constraints": [{"type": "group_cap", "group_id": "heath", "upper": 0.35}],
    },
    {
        "spec_id": "pub-ok-exclude-nettle",
        "spec_text": "Exclude NETTLE.",
        "notes": "Single-asset exclusion.",
        "outcome": "ok",
        "codes": [],
        "constraints": [{"type": "exclusion", "asset_id": "NETTLE"}],
    },
    {
        "spec_id": "pub-ok-cedar-collar-cash",
        "spec_text": "Hold CEDAR between 2 and 9 percent. Cash floor 8 percent.",
        "notes": "Shared percent unit on a between-range, plus cash floor.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "cash_floor", "lower": 0.08},
            {"type": "box_bound", "asset_id": "CEDAR", "lower": 0.02, "upper": 0.09},
        ],
    },
    {
        "spec_id": "pub-ok-arbor-per-cent",
        "spec_text": "Cap Arbor at 30 per cent.",
        "notes": "Accepts the two-word spelling per cent.",
        "outcome": "ok",
        "codes": [],
        "constraints": [{"type": "group_cap", "group_id": "arbor", "upper": 0.3}],
    },
    {
        "spec_id": "pub-ok-exclude-display-names",
        "spec_text": "Exclude Ironwood and Quill. Cash floor 5 percent.",
        "notes": "Display names resolve to asset IDs.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "cash_floor", "lower": 0.05},
            {"type": "exclusion", "asset_id": "IRONWOOD"},
            {"type": "exclusion", "asset_id": "QUILL"},
        ],
    },
    {
        "spec_id": "pub-ok-name-cap-exclude-loom",
        "spec_text": "No more than 10 percent in any single name except CASH. Exclude Loom.",
        "notes": "Single-name cap with a group exclusion.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "single_name_cap", "upper": 0.1, "except_asset_ids": ["CASH"]},
            {"type": "exclusion_group", "group_id": "loom"},
        ],
    },
    {
        "spec_id": "pub-ok-willow-floor",
        "spec_text": "Hold WILLOW at least 1 percent.",
        "notes": "A small name floor on a mid-mu Arbor name.",
        "outcome": "ok",
        "codes": [],
        "constraints": [{"type": "box_bound", "asset_id": "WILLOW", "lower": 0.01}],
    },
    {
        "spec_id": "pub-ok-dune-id-cap",
        "spec_text": "Cap dune at 20 percent.",
        "notes": "Group cap by lowercase group_id.",
        "outcome": "ok",
        "codes": [],
        "constraints": [{"type": "group_cap", "group_id": "dune", "upper": 0.2}],
    },
    {
        "spec_id": "pub-ok-ember-upper",
        "spec_text": "EMBER at most 3 percent. Cash floor 5 percent.",
        "notes": "Name cap without the word Hold.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "cash_floor", "lower": 0.05},
            {"type": "box_bound", "asset_id": "EMBER", "upper": 0.03},
        ],
    },
    {
        "spec_id": "pub-ok-turnover-and-cash",
        "spec_text": "Cash floor 8 percent. One-way turnover at most 10 percent.",
        "notes": "Cash floor plus a turnover cap versus the current book.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "cash_floor", "lower": 0.08},
            {"type": "one_way_turnover", "upper": 0.1},
        ],
    },
    {
        "spec_id": "pub-ok-pebble-between",
        "spec_text": "Hold PEBBLE between 4 percent and 10 percent. Cap Dune at 40 percent.",
        "notes": "Name collar inside a group cap.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "box_bound", "asset_id": "PEBBLE", "lower": 0.04, "upper": 0.1},
            {"type": "group_cap", "group_id": "dune", "upper": 0.4},
        ],
    },
    {
        "spec_id": "pub-ok-cash-floor-12",
        "spec_text": "Set a cash floor of 12 percent.",
        "notes": "Cash-floor phrasing with 'set a'.",
        "outcome": "ok",
        "codes": [],
        "constraints": [{"type": "cash_floor", "lower": 0.12}],
    },
    {
        "spec_id": "pub-ok-maple-at-most",
        "spec_text": "MAPLE at most 15 percent.",
        "notes": "A lone name upper bound.",
        "outcome": "ok",
        "codes": [],
        "constraints": [{"type": "box_bound", "asset_id": "MAPLE", "upper": 0.15}],
    },
    {
        "spec_id": "pub-ok-exclude-thistle-sedge",
        "spec_text": "Exclude THISTLE and SEDGE. Cash floor 6 percent.",
        "notes": "Two Heath exclusions plus cash.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "cash_floor", "lower": 0.06},
            {"type": "exclusion", "asset_id": "SEDGE"},
            {"type": "exclusion", "asset_id": "THISTLE"},
        ],
    },
    {
        "spec_id": "pub-ok-loom-cap-cash",
        "spec_text": "Cap Loom at 15 percent. Cash floor 5 percent.",
        "notes": "The highest-mu name is in Loom, so the cap binds.",
        "outcome": "ok",
        "codes": [],
        "constraints": [
            {"type": "cash_floor", "lower": 0.05},
            {"type": "group_cap", "group_id": "loom", "upper": 0.15},
        ],
    },
    {
        "spec_id": "pub-ok-rowan-between",
        "spec_text": "Hold ROWAN between 1 and 6 percent.",
        "notes": "A between-range with a shared implied percent unit.",
        "outcome": "ok",
        "codes": [],
        "constraints": [{"type": "box_bound", "asset_id": "ROWAN", "lower": 0.01, "upper": 0.06}],
    },
    {
        "spec_id": "pub-amb-dont-change-much",
        "spec_text": "Don't change the book much.",
        "notes": "Turnover is restricted without a numeric cap.",
        "outcome": "ambiguous",
        "codes": ["ambiguous_missing_limit"],
    },
    {
        "spec_id": "pub-amb-about-arbor",
        "spec_text": "Cap Arbor at about 30 percent.",
        "notes": "A hedged quantity is not a precise limit.",
        "outcome": "ambiguous",
        "codes": ["ambiguous_missing_limit"],
    },
    {
        "spec_id": "pub-amb-around-cash",
        "spec_text": "Around 10 percent cash.",
        "notes": "A hedged cash instruction is not a precise floor.",
        "outcome": "ambiguous",
        "codes": ["ambiguous_missing_limit"],
    },
    {
        "spec_id": "pub-amb-meaningful-cash",
        "spec_text": "Keep a meaningful cash buffer.",
        "notes": "A qualitative cash buffer has no numeric floor.",
        "outcome": "ambiguous",
        "codes": ["ambiguous_missing_limit"],
    },
    {
        "spec_id": "pub-amb-stay-conservative",
        "spec_text": "Stay conservative.",
        "notes": "A qualitative risk stance is not a numeric constraint.",
        "outcome": "ambiguous",
        "codes": ["ambiguous_missing_limit"],
    },
    {
        "spec_id": "pub-inv-sharpe",
        "spec_text": "Maximize the Sharpe ratio.",
        "notes": "Custom objectives are outside the v1 subset.",
        "outcome": "invalid",
        "codes": ["invalid_unsupported_construct"],
    },
    {
        "spec_id": "pub-inv-leverage",
        "spec_text": "Use 2x leverage.",
        "notes": "Leverage is outside the v1 subset.",
        "outcome": "invalid",
        "codes": ["invalid_unsupported_construct"],
    },
    {
        "spec_id": "pub-inv-short-maple",
        "spec_text": "Short MAPLE.",
        "notes": "Short selling is outside the v1 subset.",
        "outcome": "invalid",
        "codes": ["invalid_unsupported_construct"],
    },
    {
        "spec_id": "pub-inv-heath-floor",
        "spec_text": "Hold at least 25 percent in Heath.",
        "notes": "Group floors are outside the v1 language.",
        "outcome": "invalid",
        "codes": ["invalid_unsupported_construct"],
    },
    {
        "spec_id": "pub-inv-round-trip",
        "spec_text": "Round-trip turnover at most 5 percent.",
        "notes": "Round-trip turnover is outside the v1 language.",
        "outcome": "invalid",
        "codes": ["invalid_unsupported_construct"],
    },
    {
        "spec_id": "pub-inv-unknown-hold",
        "spec_text": "Hold FOOBAR at least 5 percent.",
        "notes": "FOOBAR is not an asset in the universe.",
        "outcome": "invalid",
        "codes": ["invalid_unknown_asset"],
    },
    {
        "spec_id": "pub-inf-ochre-vs-loom",
        "spec_text": "Hold OCHRE at least 90 percent. Cap Loom at 20 percent.",
        "notes": "OCHRE is in Loom, so a 0.90 floor cannot meet a 0.20 group cap.",
        "outcome": "infeasible",
        "codes": ["infeasible_conflicting_constraints"],
        "constraints": [
            {"type": "box_bound", "asset_id": "OCHRE", "lower": 0.9},
            {"type": "group_cap", "group_id": "loom", "upper": 0.2},
        ],
    },
    {
        "spec_id": "pub-inf-cash-and-maple",
        "spec_text": "Cash floor 60 percent. Hold MAPLE at least 50 percent.",
        "notes": "A 0.60 cash floor and a 0.50 MAPLE floor exceed the budget.",
        "outcome": "infeasible",
        "codes": ["infeasible_conflicting_constraints"],
        "constraints": [
            {"type": "cash_floor", "lower": 0.6},
            {"type": "box_bound", "asset_id": "MAPLE", "lower": 0.5},
        ],
    },
    {
        "spec_id": "pub-inf-two-floors-arbor",
        "spec_text": "Hold MAPLE at least 50 percent. Hold ALDER at least 50 percent. Cap Arbor at 80 percent.",
        "notes": "Two Arbor name floors of 0.50 cannot satisfy an 0.80 Arbor cap.",
        "outcome": "infeasible",
        "codes": ["infeasible_conflicting_constraints"],
        "constraints": [
            {"type": "box_bound", "asset_id": "ALDER", "lower": 0.5},
            {"type": "box_bound", "asset_id": "MAPLE", "lower": 0.5},
            {"type": "group_cap", "group_id": "arbor", "upper": 0.8},
        ],
    },
    {
        "spec_id": "pub-inf-zero-turnover-divest",
        "spec_text": "One-way turnover at most 0 percent. Exclude MAPLE.",
        "notes": "MAPLE has a positive current weight, so a zero turnover bound cannot divest it.",
        "outcome": "infeasible",
        "codes": ["infeasible_conflicting_constraints"],
        "constraints": [
            {"type": "exclusion", "asset_id": "MAPLE"},
            {"type": "one_way_turnover", "upper": 0.0},
        ],
    },
]


def main() -> None:
    universe = load_universe()
    ref = reference_solve()
    tol = load_tolerances()
    PUBLIC_SPECS_DIR.mkdir(parents=True, exist_ok=True)
    for existing in PUBLIC_SPECS_DIR.glob("case.*.json"):
        existing.unlink()
    written = 0
    for item in CASES:
        outcome = item["outcome"]
        ir = None
        solution = None
        if outcome in {"ok", "infeasible"}:
            ir = canonicalize_ir(
                {
                    "schema_version": "1.0.0",
                    "universe_id": universe.universe_id,
                    "constraints": item["constraints"],
                }
            )
            solved = ref.solve_ir(universe.raw, ir, tol)
            if outcome == "ok":
                if solved["status"] != "ok":
                    raise SystemExit(f"{item['spec_id']}: expected ok, solver={solved['status']}")
                solution = {
                    "weights": {k: float(v) for k, v in solved["weights"].items()},
                    "objective_value": float(solved["objective_value"]),
                }
                if solved.get("binding_constraints"):
                    solution["binding_constraints"] = solved["binding_constraints"]
            else:
                if solved["status"] != "infeasible":
                    raise SystemExit(f"{item['spec_id']}: expected infeasible, solver={solved['status']}")
        case = {
            "schema_version": "1.0.0",
            "spec_id": item["spec_id"],
            "split": "public",
            "language": "en",
            "spec_text": item["spec_text"],
            "universe_id": universe.universe_id,
            "hand_written_gold": True,
            "author": "Navid Abdollahzadeh",
            "notes": item["notes"],
            "gold": {
                "outcome": outcome,
                "required_issue_codes": item["codes"],
                "ir": ir,
                "solution": solution,
            },
        }
        errors = validate_case_document(case)
        if errors:
            raise SystemExit(f"{item['spec_id']} schema: {errors}")
        path = PUBLIC_SPECS_DIR / f"case.{item['spec_id']}.json"
        path.write_text(json.dumps(case, indent=2) + "\n", encoding="utf-8")
        written += 1
        print("wrote", path.name, outcome)
    print("written", written, "public cases to", PUBLIC_SPECS_DIR)


if __name__ == "__main__":
    main()
