"""Draft 2020-12 validation against the frozen contract schemas."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from allocspec.paths import CONTRACT_DIR

SCHEMA_FILES = [
    "defs.schema.json",
    "universe.schema.json",
    "ir.schema.json",
    "result.schema.json",
    "case.schema.json",
]


@lru_cache(maxsize=1)
def contract_registry() -> Registry:
    registry = Registry()
    for name in SCHEMA_FILES:
        schema = json.loads((CONTRACT_DIR / name).read_text(encoding="utf-8"))
        registry = registry.with_resource(
            name, Resource.from_contents(schema, default_specification=DRAFT202012)
        )
    return registry


def _validator(name: str) -> Draft202012Validator:
    schema = json.loads((CONTRACT_DIR / name).read_text(encoding="utf-8"))
    return Draft202012Validator(schema, registry=contract_registry())


def iter_schema_errors(document: dict[str, Any], schema_name: str) -> list[str]:
    errors = []
    for err in _validator(schema_name).iter_errors(document):
        path = list(err.path)
        errors.append(f"{path}: {err.message}" if path else err.message)
    return errors


def validate_ir_document(ir: dict[str, Any]) -> list[str]:
    return iter_schema_errors(ir, "ir.schema.json")


def validate_result_document(result: dict[str, Any]) -> list[str]:
    return iter_schema_errors(result, "result.schema.json")


def validate_case_document(case: dict[str, Any]) -> list[str]:
    return iter_schema_errors(case, "case.schema.json")
