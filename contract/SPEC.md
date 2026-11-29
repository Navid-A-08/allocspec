# AllocSpec v1 specification

Frozen as contract **1.0.0** on 2026-11-29 (1405-09-08, Asia/Tehran). Breaking changes require a SPEC edit and a `schema_version` bump.

## What this is

AllocSpec compiles a restricted English allocation or investment-policy paragraph into a constraint intermediate representation (IR) and, when the IR is uniquely determined, into a solver result on a frozen fictional universe.

It is a compilation-and-verification project. It is not a trading system, not a backtest, not a source of investment advice, and not affiliated with any real firm, issuer, or client.

## v1 cuts (do not expand)

- Deterministic grammar or template baseline only. **No local 7B (or any LLM) path in v1.** The demo and the official score must run offline with no API key and no GPU.
- Restricted English, listed below. Unsupported constructs are `invalid`, never silently dropped or rewritten into a nearby cap.
- Fixture universe `UNIV-ALLOC-V1`: 24 fictional equities plus `CASH`, in-repo numbers only. No yfinance, no live market data, no real tickers, no real-firm branding.
- About 40 public and 25–30 hidden specs will be scored later under [EVAL.md](EVAL.md). This contract drop includes a few human-written gold examples only, enough to implement against.

## Inputs and outputs

The compiler takes `spec_text` (English) and the frozen universe. The current book is `current_weight` on that universe, not a separate file.

It returns a `result` object (see `result.schema.json`) whose `outcome` is exactly one of:

| Outcome | Meaning | IR | Solution |
| --- | --- | --- | --- |
| `ok` | Unique interpretation; feasible optimum found | required | required |
| `infeasible` | Unique interpretation; the feasible set is empty | required | must be `null` |
| `ambiguous` | The text does not determine a unique policy in this language | must be `null` | must be `null` |
| `invalid` | Out of the language, unknown name, malformed, or a bad limit | must be `null` | must be `null` |

Never invent a missing cap, never relax a constraint to obtain weights, and never emit a solution for a non-`ok` outcome. If a spec is both invalid and ambiguous, **`invalid` wins**. List every applicable issue code. For `ok`, `issues` must be empty.

## Implicit constraints (always on, not serialized)

These hold in every compile, are not written into the IR, and must not appear as gold constraints:

1. **Long-only:** `w_i >= 0` for every asset, including `CASH`.
2. **Fully invested:** `sum_i w_i = 1` (equities plus `CASH`).

## Restricted English (v1)

The language can express only the following policy-derived constraints, in addition to the implicit two:

1. **Box bounds** on a named asset: lower and/or upper weight. Official phrasing: `Hold MAPLE between 5 and 12 percent`, `MAPLE at most 8 percent`, `MAPLE at least 5 percent`.
2. **Group or sector caps** (upper only) on a named group. Official phrasing: `Cap Arbor at 30 percent`. **Group floors are out of v1** (`Hold at least 20 percent in Arbor` is `invalid_unsupported_construct`).
3. **Exclusions** of a named asset or of a whole group. Official phrasing: `Exclude NETTLE`, `Exclude Dune`. A group exclusion is an `exclusion_group`, which is equivalent to forcing every member to weight 0.
4. **Cash floor:** a lower bound on `CASH`. Official phrasing: `Cash floor 10 percent`. A cash floor alone, or a cash floor plus group caps, is not automatically infeasible: cash may exceed the floor, and leftover weight can sit in `CASH`.
5. **One-way turnover** versus the current book, including `CASH`:

   \[
   \frac{1}{2}\sum_i |w_i - w^{0}_i| \le \tau
   \]

   Official phrasing: `One-way turnover at most 15 percent`. In this language, the unqualified word `turnover` **means this one-way measure**. Two-way, round-trip, or total-variation turnover is `invalid_unsupported_construct`. A request to “not change the book much” with no number is `ambiguous_missing_limit`.

6. **Single-name cap** except `CASH` (a uniform box upper on every non-cash asset). Official phrasing: `No more than 8 percent in any single name except CASH`.

Names refer to `asset_id` or `group_id`, or to the corresponding `display_name`, matched case-insensitively. Vague labels that are not names in the universe (`growth names`, `risky ones`) are `ambiguous_scope`.

### Number words

After normalization, every cap, floor, box, and turnover limit is a fraction in `[0, 1]`.

| Written form | Value |
| --- | --- |
| `X%`, `X percent`, `X per cent` | `X / 100` |
| `X bps`, `X bp`, `X basis points` | `X / 10000` |
| A decimal already in `[0, 1]` that clearly modifies a limit (`one-way turnover at most 0.15`) | used as-is |

A bare number with no unit and no clear fraction context (`Cap Arbor at 20`) is `ambiguous_bare_number`. Do not guess percent. A normalized limit outside `[0, 1]`, or a single box whose lower exceeds its upper, is `invalid_bad_limit`.

## Constraint IR

See `ir.schema.json`. Policy-derived constraints are objects with a `type` of `cash_floor`, `single_name_cap`, `box_bound`, `group_cap`, `exclusion`, `exclusion_group`, or `one_way_turnover`.

### Canonical form (required for gold match)

1. Implicit constraints are omitted.
2. An asset exclusion is `exclusion`, not a box upper of 0. If both appear, keep `exclusion` and drop the redundant box.
3. A group exclusion is `exclusion_group`, not `group_cap` with upper 0.
4. A lower bound on `CASH` is `cash_floor`, not a `box_bound` on `CASH`. An upper bound on `CASH` remains a `box_bound`.
5. Multiple `box_bound` rows on the same asset merge (`max` of lowers, `min` of uppers). If the merged lower exceeds the merged upper, the compile is not `ok`: a single self-contradictory box is `invalid_bad_limit`; otherwise the case becomes `infeasible` once other constraints are applied.
6. Multiple `group_cap` rows on the same group keep the tightest (minimum) upper.
7. Multiple `cash_floor` rows keep the maximum lower.
8. Multiple `one_way_turnover` rows keep the tightest (minimum) upper.
9. `single_name_cap` is first-class (not exploded into many box rows). At most one such row in a canonical gold IR. If a tighter per-asset `box_bound` upper also exists, keep both; the solver applies the tighter bound.
10. Sort constraints by type in the order listed in (the type list above), then by `asset_id` or `group_id` lexicographically. Sort `except_asset_ids` lexicographically.
11. All numeric limits are JSON numbers as fractions, compared with `ratio_atol`.

`reference_solve.py` is the normative numeric meaning of a canonical IR on a universe.

## Objective and tie-break

v1 uses a single frozen objective: **maximize** `sum_i expected_return_i * w_i` using the in-repo `expected_return` values.

If the optimal face is not a singleton, minimize `sum_i w_i^2` among optimal solutions (solve the linear program first, then the quadratic tie-break subject to the same constraints and to staying within `objective_atol` of the optimal expected return). Gold `objective_value` is the expected-return value from the first stage, not the tie-break value.

Expected returns in `UNIV-ALLOC-V1` are unique, so the linear program is typically already unique. The tie-break is still required in the contract.

## Issue codes

Frozen in `defs.schema.json`. Use these codes, not free-text categories.

**Ambiguous:** `ambiguous_bare_number`, `ambiguous_missing_limit`, `ambiguous_turnover_measure`, `ambiguous_scope`, `ambiguous_conflicting_reading`, `ambiguous_other`.

**Invalid:** `invalid_unsupported_construct`, `invalid_unknown_asset`, `invalid_unknown_group`, `invalid_malformed`, `invalid_out_of_subset`, `invalid_bad_limit`.

**Infeasible:** `infeasible_conflicting_constraints`.

Issue `message` text is for humans and is not scored. Do not invent a numeric interpretation in the message (do not say “treated 20 as 20 percent” on a bare `20`).

## Out of v1

Short selling, leverage, margin, group floors, cardinality, tax lots, commissions or spreads other than the one-way turnover cap, two-way turnover, tracking error, factor tilts beyond group caps, custom objectives (minimum variance, maximum Sharpe, target return), any LLM or cloud model, live or third-party market data, real issuer names or tickers, fake client or firm affiliations, performance claims.

A request that needs one of these is `invalid_unsupported_construct` or `invalid_out_of_subset`, not a best-effort subset of the request.

## Suggested implementation layout (do not treat this folder as the product)

The compiler, the demo, and pytest live in `src/` and `tests/` beside this contract. This `contract/` folder stays the schema and protocol authority. `reference_solve.py` may be imported as the numeric reference; it is not an English parser.
