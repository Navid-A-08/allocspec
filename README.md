# AllocSpec

AllocSpec compiles a restricted English allocation or investment-policy paragraph into a verified constraint IR and a solved portfolio on a fictional in-repo universe.

It is a compiler and a feasibility checker, not a trading system. It is not investment advice. The universe is fictional. There is no live market data, no real-firm branding, and no affiliation with any firm, exchange, or regulator.

v1 uses a deterministic grammar and template baseline only. There is no local LLM path in this version.

## Install and test

The project is meant to be used offline, from this tree:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/python contract/validate_contract.py
```

`pip install -e .` and `pytest` should pass offline. The tests cover parsing, invalid IR, infeasible policies, weight match within the frozen tolerances, every official `contract/examples/` case, and the public gold set under `specs/public/`.

## Demo

Compile one policy from the command line:

```bash
.venv/bin/allocspec compile --policy "Cash floor 5 percent."
.venv/bin/allocspec compile --policy "Hold MAPLE at least 80 percent. Cap Arbor at 10 percent."
.venv/bin/allocspec score
```

Or open the local page, type a policy or click an example, and read the outcome, constraints in English, weights, and binding constraints:

```bash
.venv/bin/python -m allocspec serve
```

The page is served at [http://127.0.0.1:8765](http://127.0.0.1:8765) and runs fully offline. `allocspec serve` is the same command. There is no Streamlit UI.

The frozen universe is `UNIV-ALLOC-V1`: 24 fictional equities plus `CASH`, with in-repo expected returns and a current book. Names such as MAPLE, OCHRE, and Arbor do not refer to real firms or funds.

On an `ok` compile you get a canonical IR, a fully invested long-only weight vector, the official expected-return objective, and any binding constraints. Ambiguous, invalid, or infeasible input returns that outcome explicitly. The compiler never invents a missing cap.

## What the language covers

v1 can express long-only fully invested weights (always implicit), box bounds on a named asset, group or sector caps, asset and group exclusions, a cash floor, a single-name cap (typically except `CASH`), and one-way turnover versus the current book.

Unqualified "turnover" means the one-way measure `0.5 * sum |w - w0|`. Group floors, two-way or round-trip turnover, leverage, shorts, and custom objectives are outside the subset and compile as `invalid`.

Numbers: `X%` / `X percent` / `X per cent` become `X/100`; `X bps` become `X/10000`. A decimal already in `[0, 1]` that clearly modifies a limit, such as `one-way turnover at most 0.15`, is used as-is. A bare number with no unit, such as `Cap Arbor at 20.`, is `ambiguous` — the compiler does not guess percent.

The IR schema, numeric tolerances, official examples, and public/hidden split protocol live in [`contract/`](contract/), which is the source of truth. The package imports `contract/reference_solve.py` for the official maximize-expected-return solve and quadratic tie-break. It does not invent a second numeric meaning.

## Documented failures and ambiguities

These eight official public cases are the core of the failure documentation. They are also in `contract/examples/`.

1. **Bare number** — `Cap Arbor at 20.` is `ambiguous` / `ambiguous_bare_number`. The compiler does not invent a 20 percent cap.
2. **Missing limit** — `Limit exposure to Loom.` is `ambiguous` / `ambiguous_missing_limit`.
3. **Vague scope** — `Put more weight in the growth names, at most 20 percent each.` is `ambiguous` / `ambiguous_scope`. "Growth names" is not a universe group.
4. **Unknown name** — `Exclude ZEPHYR.` is `invalid` / `invalid_unknown_asset`.
5. **Group floor** — `Hold at least 20 percent in Arbor.` is `invalid` / `invalid_unsupported_construct`. Group floors are out of v1.
6. **Two-way turnover** — `Two-way turnover at most 10 percent.` is `invalid` / `invalid_unsupported_construct`.
7. **Name floor above a group cap** — `Hold MAPLE at least 80 percent. Cap Arbor at 10 percent.` is `infeasible`. MAPLE is in Arbor, so the compiled IR has an empty feasible set.
8. **Excluded CASH with a cash floor** — `Exclude CASH. Cash floor 5 percent.` is `infeasible`. The IR is emitted; there is no feasible book.

If a spec is both invalid and ambiguous, invalid wins. A non-`ok` compile never returns a weight vector.

## Public and hidden split

Development tests use official examples under `contract/examples/` plus additional public gold under `specs/public/`. Together there are 48 public cases in the frozen case schema, with hand-written gold IRs. Solutions for `ok` cases are filled by the official reference solver and checked within `contract/tolerances.json`.

The hidden-split protocol is frozen in `contract/sealed/`. Hidden gold stays sealed until the first official scoring run. That hidden set has not been sealed yet, so there is no official hidden score and default `pytest` does not load hidden gold. After a sealed set exists, score it once and do not retune the grammar against it.

## License

MIT. See `LICENSE`.
