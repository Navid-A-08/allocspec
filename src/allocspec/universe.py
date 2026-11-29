"""Load the frozen UNIV-ALLOC-V1 fixture from the contract."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from allocspec.paths import UNIVERSE_PATH

CASH_ID = "CASH"


@dataclass(frozen=True)
class Asset:
    asset_id: str
    display_name: str
    group_id: str
    expected_return: float
    current_weight: float


@dataclass(frozen=True)
class Group:
    group_id: str
    display_name: str


@dataclass(frozen=True)
class Universe:
    raw: dict
    universe_id: str
    name: str
    groups: tuple[Group, ...]
    assets: tuple[Asset, ...]

    def asset_ids(self) -> list[str]:
        return [asset.asset_id for asset in self.assets]

    def get(self, asset_id: str) -> Asset:
        for asset in self.assets:
            if asset.asset_id == asset_id:
                return asset
        raise KeyError(asset_id)

    def is_asset(self, asset_id: str) -> bool:
        return any(asset.asset_id == asset_id for asset in self.assets)

    def is_group(self, group_id: str) -> bool:
        return any(group.group_id == group_id for group in self.groups)

    def members(self, group_id: str) -> list[str]:
        return [asset.asset_id for asset in self.assets if asset.group_id == group_id]

    def current_book(self) -> dict[str, float]:
        return {asset.asset_id: asset.current_weight for asset in self.assets}

    def expected_returns(self) -> dict[str, float]:
        return {asset.asset_id: asset.expected_return for asset in self.assets}


def load_universe(path: Optional[Path] = None) -> Universe:
    data = json.loads((path or UNIVERSE_PATH).read_text(encoding="utf-8"))
    groups = tuple(Group(group_id=row["group_id"], display_name=row["display_name"]) for row in data["groups"])
    assets = tuple(
        Asset(
            asset_id=row["asset_id"],
            display_name=row["display_name"],
            group_id=row["group_id"],
            expected_return=float(row["expected_return"]),
            current_weight=float(row["current_weight"]),
        )
        for row in data["assets"]
    )
    return Universe(
        raw=data,
        universe_id=data["universe_id"],
        name=data.get("name", data["universe_id"]),
        groups=groups,
        assets=assets,
    )


def name_entries(universe: Universe) -> list[tuple[str, str, str]]:
    """(normalized alias, kind, id) longest-first. kind is asset or group."""

    entries: list[tuple[str, str, str]] = []
    for asset in universe.assets:
        entries.append((_norm(asset.asset_id), "asset", asset.asset_id))
        entries.append((_norm(asset.display_name), "asset", asset.asset_id))
    for group in universe.groups:
        entries.append((_norm(group.group_id), "group", group.group_id))
        entries.append((_norm(group.display_name), "group", group.group_id))
    entries.sort(key=lambda item: len(item[0]), reverse=True)
    # Prefer asset over group when aliases collide (Cash / CASH vs group cash).
    # Longest first already; for equal length, asset wins by stable re-sort.
    entries.sort(key=lambda item: (-len(item[0]), 0 if item[1] == "asset" else 1))
    return entries


def _norm(text: str) -> str:
    return " ".join(text.lower().replace("_", " ").replace("-", " ").split())
