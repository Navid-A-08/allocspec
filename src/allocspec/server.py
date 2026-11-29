"""Local demo server: one designed page plus the compile API, fully offline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from allocspec.api import compile_policy
from allocspec.explain import present
from allocspec.paths import CONTRACT_EXAMPLES_DIR
from allocspec.universe import load_universe

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

EXAMPLE_LABELS = {
    "pub-ok-cash-floor": "Cash floor",
    "pub-ok-exclude-ember": "Exclude Ember",
    "pub-ok-arbor-cap-turnover": "Arbor cap and turnover",
    "pub-ok-combined-policy": "Combined policy",
    "pub-amb-bare-number": "Bare number",
    "pub-amb-missing-limit": "Missing limit",
    "pub-amb-vague-scope": "Vague scope",
    "pub-inv-group-floor": "Group floor",
    "pub-inv-two-way-turnover": "Two-way turnover",
    "pub-inv-unknown-asset": "Unknown name",
    "pub-inf-exclude-cash-with-floor": "Exclude cash with floor",
    "pub-inf-maple-vs-arbor-cap": "Name floor vs group cap",
}

EXAMPLE_ORDER = [
    "pub-ok-cash-floor",
    "pub-ok-exclude-ember",
    "pub-ok-arbor-cap-turnover",
    "pub-ok-combined-policy",
    "pub-amb-bare-number",
    "pub-amb-missing-limit",
    "pub-amb-vague-scope",
    "pub-inv-group-floor",
    "pub-inv-two-way-turnover",
    "pub-inv-unknown-asset",
    "pub-inf-exclude-cash-with-floor",
    "pub-inf-maple-vs-arbor-cap",
]

DISCLAIMER = (
    "Not investment advice and not a trading system. AllocSpec compiles a restricted "
    "policy language against a fictional in-repo universe. There is no affiliation with "
    "any firm, exchange, or regulator, and no live market data."
)


class CompileRequest(BaseModel):
    policy: str = Field(min_length=1)


def load_official_examples() -> list[dict]:
    by_id: dict[str, dict] = {}
    for path in CONTRACT_EXAMPLES_DIR.glob("case.*.json"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        spec_id = payload["spec_id"]
        by_id[spec_id] = {
            "spec_id": spec_id,
            "label": EXAMPLE_LABELS.get(spec_id, spec_id),
            "outcome": payload["gold"]["outcome"],
            "spec_text": payload["spec_text"],
        }
    examples = [by_id[spec_id] for spec_id in EXAMPLE_ORDER if spec_id in by_id]
    for spec_id, row in by_id.items():
        if spec_id not in EXAMPLE_ORDER:
            examples.append(row)
    return examples


def universe_panel() -> dict:
    universe = load_universe()
    groups = []
    for group in universe.groups:
        members = [
            {"asset_id": asset.asset_id, "display_name": asset.display_name}
            for asset in universe.assets
            if asset.group_id == group.group_id
        ]
        groups.append(
            {
                "group_id": group.group_id,
                "display_name": group.display_name,
                "members": members,
            }
        )
    return {
        "universe_id": universe.universe_id,
        "name": universe.name,
        "equity_count": sum(1 for asset in universe.assets if asset.asset_id != "CASH"),
        "groups": groups,
        "caption": (
            "Fictional names and groups used by the compiler. "
            "They are not real securities or funds."
        ),
    }


def create_app() -> FastAPI:
    app = FastAPI(title="AllocSpec", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/api/meta")
    def api_meta() -> dict:
        return {
            "examples": load_official_examples(),
            "universe": universe_panel(),
            "disclaimer": DISCLAIMER,
        }

    @app.post("/api/compile")
    def api_compile(body: CompileRequest) -> dict:
        text = body.policy.strip()
        if not text:
            raise HTTPException(status_code=400, detail="Provide a policy paragraph.")
        universe = load_universe()
        result = compile_policy(text, universe, spec_id="pub-interactive")
        return {
            "presentation": present(result, universe),
            "result": result.to_json_dict(),
        }

    @app.get("/")
    def index() -> FileResponse:
        page = STATIC_DIR / "index.html"
        if not page.is_file():
            raise HTTPException(status_code=500, detail="Demo page is missing.")
        return FileResponse(page)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()


def serve(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    import uvicorn

    print(f"AllocSpec local demo: http://{host}:{port}")
    print("Fully offline. Press Ctrl+C to stop.")
    uvicorn.run(app, host=host, port=port, log_level="info")


def main(host: Optional[str] = None, port: Optional[int] = None) -> None:
    serve(host=host or DEFAULT_HOST, port=port or DEFAULT_PORT)
