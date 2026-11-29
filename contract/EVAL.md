# AllocSpec v1 evaluation protocol

Read with [SPEC.md](SPEC.md). Numeric limits live in [tolerances.json](tolerances.json). This file freezes how a result is scored and how the public/hidden split works.

## Official score (what is compared)

A predicted `result` is scored against a gold `case` on the same `spec_id` and `universe_id`.

1. **Outcome** must match exactly (`ok`, `infeasible`, `ambiguous`, or `invalid`).
2. **Required issue codes:** every code in gold `required_issue_codes` must appear in predicted `issues`. Extra predicted codes are allowed only if they belong to the same family as the outcome (`ambiguous_*` on `ambiguous`, `invalid_*` on `invalid`, `infeasible_*` on `infeasible`). For `ok`, both gold and predicted issue lists must be empty.
3. **IR** (canonical form in SPEC): required for `ok` and `infeasible`, and must match gold after canonicalization, with numeric equality within `ratio_atol`. Must be `null` for `ambiguous` and `invalid`.
4. **Weights and objective** (only for `ok`): every universe `asset_id` is present; each `|w - w_gold| <= weight_atol`; `sum |w - w_gold| <= weight_l1_atol`; `sum w` is within `budget_atol` of 1; all IR and implicit constraints hold within `constraint_atol`; `|objective_value - gold| <= objective_atol`. Predicted `solution` must be `null` when the outcome is not `ok`.
5. **Binding constraints** may be present on `ok` results for the demo. They are **not** part of the official score.

Issue messages and optional text spans are not scored.

`reference_solve.py` is the normative numeric check for a compiled IR. Any solver King uses must match it within the tolerances above. A predicted `ok` that violates constraints outside `constraint_atol` is a fail even if weights are close to gold.

An `infeasible` gold requires a certified empty feasible set (the reference solver reports infeasible). Do not return `infeasible` because the solver failed for other reasons.

## Public and hidden split

v1 uses about **40 public** specs and **25–30 hidden** specs, all hand-written gold (never model-written), all against `UNIV-ALLOC-V1`.

| Split | Role | Who may use it while building |
| --- | --- | --- |
| Public | Development, pytest, README examples, grammar iteration | Anyone implementing |
| Hidden | Official generalization score, scored once | Sealed until the first scoring run |

This contract drop does **not** contain the full sets. It contains a few public gold examples under `examples/` so the compiler can be built and tested immediately. The full public set and the sealed hidden set can be added later **without** a schema bump, provided they validate against `case.schema.json` and this protocol.

Intended later paths (not created as a second contract):

- `specs/public/`
- `specs/hidden/` (sealed)

### Sealing rules

1. When the hidden set is authored, each case file is hashed with SHA-256. A `manifest.json` lists `spec_id`, path, and `sha256`. The manifest and a short note go in [sealed/](sealed/).
2. Implementers must not open, echo, or copy hidden case files, and must not tune the grammar or templates against them, until the first scoring run is recorded.
3. **First scoring run:** a single, recorded event. An official script loads the sealed cases, runs the frozen deterministic compiler (no LLM), and writes a result file (for example `eval/hidden_score_v1.json`) with the compiler version, the manifest hash, the timestamp in Asia/Tehran, and per-case pass/fail plus aggregate counts by outcome.
4. After that run, the hidden labels may be discussed. The same hidden set must not be used for a second official score after further grammar changes. A later score needs a new hidden set and a new manifest.
5. Public cases may run in CI as often as needed.

Until the hidden files exist, there is no official hidden score. The examples in this folder are public and may be used freely.

## Coverage of the eventual sets (for whoever authors them)

Both splits must include `ok`, `ambiguous`, `invalid`, and `infeasible` cases. Public and hidden must not be close paraphrases of each other (same numbers and the same constraint set with only wording tweaks). Hidden should stress canonicalization, unit mixing (`percent` vs `bps` vs decimals), name display vs id, combined constraints, and adversarial underspecification.

Gold IR is written by a human and then checked with `reference_solve.py` plus `validate_contract.py`. Weights are not guessed.

## Definition of done for the v1 implementation

- `pip install -e .` (or the project's documented install) and pytest pass offline, including every `contract/examples/` case and any published public specs.
- A stranger can type a policy into a CLI or a small local UI and see the outcome, the issues or the canonical IR, and on `ok` the weights and binding constraints.
- The demo and the score use the deterministic compiler only.
- At least eight documented failures or ambiguities (from gold cases or the public set) are shown honestly in the README, including a bare number, a missing limit, a vague scope, an unknown name, a group floor, two-way turnover, a name lower bound that exceeds its group cap, and an excluded CASH with a cash floor.
- Licenses are clean; fixture names stay fictional; the README states that this is not a trading system and not investment advice.
