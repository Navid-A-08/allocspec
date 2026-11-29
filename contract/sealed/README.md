# Hidden-split seal

Status: **protocol frozen; hidden files not yet sealed.**

The first official hidden score cannot be run until a 25–30 case hidden set is written by hand, hashed, and listed in `manifest.json` here. Until then, implementers work only from `SPEC.md`, `EVAL.md`, the schemas, `UNIV-ALLOC-V1`, and `contract/examples/`.

When the hidden set is added:

- Do not open `specs/hidden/` to develop or tune the compiler.
- Record SHA-256 hashes in `manifest.json` before the first scoring run.
- Run the official score once, then do not retune against the same hidden set.

A hidden set is sealed under this protocol before the first official scoring run.
