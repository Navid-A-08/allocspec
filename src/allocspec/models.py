"""Pydantic models aligned with the frozen AllocSpec v1 contract."""

from __future__ import annotations

from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0.0"
Outcome = Literal["ok", "ambiguous", "invalid", "infeasible"]

ISSUE_CODES = (
    "ambiguous_bare_number",
    "ambiguous_missing_limit",
    "ambiguous_turnover_measure",
    "ambiguous_scope",
    "ambiguous_conflicting_reading",
    "ambiguous_other",
    "invalid_unsupported_construct",
    "invalid_unknown_asset",
    "invalid_unknown_group",
    "invalid_malformed",
    "invalid_out_of_subset",
    "invalid_bad_limit",
    "infeasible_conflicting_constraints",
)
IssueCode = Literal[
    "ambiguous_bare_number",
    "ambiguous_missing_limit",
    "ambiguous_turnover_measure",
    "ambiguous_scope",
    "ambiguous_conflicting_reading",
    "ambiguous_other",
    "invalid_unsupported_construct",
    "invalid_unknown_asset",
    "invalid_unknown_group",
    "invalid_malformed",
    "invalid_out_of_subset",
    "invalid_bad_limit",
    "infeasible_conflicting_constraints",
]


class Span(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: int
    end: int


class Issue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: IssueCode
    message: Optional[str] = None
    span: Optional[Span] = None


class CashFloor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["cash_floor"] = "cash_floor"
    lower: float


class SingleNameCap(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["single_name_cap"] = "single_name_cap"
    upper: float
    except_asset_ids: list[str]


class BoxBound(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["box_bound"] = "box_bound"
    asset_id: str
    lower: Optional[float] = None
    upper: Optional[float] = None


class GroupCap(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["group_cap"] = "group_cap"
    group_id: str
    upper: float


class Exclusion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["exclusion"] = "exclusion"
    asset_id: str


class ExclusionGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["exclusion_group"] = "exclusion_group"
    group_id: str


class OneWayTurnover(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["one_way_turnover"] = "one_way_turnover"
    upper: float


Constraint = Union[
    CashFloor, SingleNameCap, BoxBound, GroupCap, Exclusion, ExclusionGroup, OneWayTurnover
]


class ConstraintIR(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["1.0.0"] = SCHEMA_VERSION
    universe_id: str
    constraints: list[dict[str, Any]] = Field(default_factory=list)

    def to_json_dict(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True, mode="json")


class BindingConstraint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str
    slack: float
    asset_id: Optional[str] = None
    group_id: Optional[str] = None


class Solution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    weights: dict[str, float]
    objective_value: float
    binding_constraints: Optional[list[BindingConstraint]] = None


class CompileResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["1.0.0"] = SCHEMA_VERSION
    spec_id: str
    universe_id: str
    outcome: Outcome
    issues: list[Issue] = Field(default_factory=list)
    ir: Optional[ConstraintIR] = None
    solution: Optional[Solution] = None

    def to_json_dict(self) -> dict[str, Any]:
        data = self.model_dump(mode="json")
        for issue in data.get("issues") or []:
            for key in list(issue):
                if issue[key] is None:
                    del issue[key]
        sol = data.get("solution")
        if sol:
            for item in sol.get("binding_constraints") or []:
                for key in list(item):
                    if item[key] is None:
                        del item[key]
            if not sol.get("binding_constraints"):
                sol.pop("binding_constraints", None)
        return data
