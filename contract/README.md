# AllocSpec v1 contract (frozen)

Status: **v1.0.0, frozen for implementation**.

This folder is the source of truth. If a later policy change conflicts with these files, update `SPEC.md` first, then bump `schema_version`. Do not fork a second contract elsewhere.

| File | Role |
| --- | --- |
| [SPEC.md](SPEC.md) | Language, IR, outcomes, implicit constraints, out of scope |
| [EVAL.md](EVAL.md) | Tolerances, scoring, public/hidden split, sealing |
| [tolerances.json](tolerances.json) | Numeric tolerances |
| [version.json](version.json) | Contract metadata |
| [defs.schema.json](defs.schema.json) | Shared types and issue codes |
| [universe.schema.json](universe.schema.json) | Fixture universe |
| [ir.schema.json](ir.schema.json) | Canonical constraint IR |
| [result.schema.json](result.schema.json) | Compiler/solver result |
| [case.schema.json](case.schema.json) | Gold test case |
| [reference_solve.py](reference_solve.py) | Normative numeric solver for a compiled IR |
| [validate_contract.py](validate_contract.py) | Schema + invariant checks over `examples/` |
| [examples/universe.v1.json](examples/universe.v1.json) | Frozen v1 fixture (`UNIV-ALLOC-V1`) |
| [examples/](examples/) | Human-written gold cases (not the full public/hidden sets) |
| [sealed/README.md](sealed/README.md) | Hidden-split seal rules (full hidden set not in this drop) |

Check the contract:

```bash
python contract/validate_contract.py
```

`jsonschema`, `numpy`, and `scipy` are required; they are installed with `pip install -e ".[dev]"`.
