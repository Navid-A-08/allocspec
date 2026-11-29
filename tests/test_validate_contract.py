from __future__ import annotations

import runpy
from pathlib import Path

from allocspec.paths import CONTRACT_DIR
from allocspec.schema import validate_ir_document, validate_result_document
from allocspec.api import compile_policy
from allocspec.universe import Universe


def test_official_contract_validator_passes() -> None:
    namespace = runpy.run_path(str(CONTRACT_DIR / "validate_contract.py"))
    assert namespace["main"]() == 0


def test_compile_result_matches_frozen_schema(universe: Universe) -> None:
    result = compile_policy("Cash floor 5 percent.", universe, spec_id="pub-interactive")
    errors = validate_result_document(result.to_json_dict())
    assert errors == []
    assert result.ir is not None
    assert validate_ir_document(result.ir.to_json_dict()) == []
