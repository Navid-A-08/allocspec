"""Local demo server serves the page and compiles offline."""

from __future__ import annotations

from fastapi.testclient import TestClient

from allocspec.server import create_app


def test_index_and_assets_are_local():
    client = TestClient(create_app())
    page = client.get("/")
    assert page.status_code == 200
    assert "AllocSpec" in page.text
    assert "A compiler for investment-policy language." in page.text
    assert "streamlit" not in page.text.lower()
    css = client.get("/static/styles.css")
    assert css.status_code == 200
    assert "Newsreader" in css.text
    assert "IBM Plex Sans" in css.text
    font = client.get("/static/fonts/newsreader-latin-600.woff2")
    assert font.status_code == 200
    assert font.content[:4] == b"wOF2"


def test_compile_endpoint_hides_weights_when_not_ok():
    client = TestClient(create_app())
    ok = client.post("/api/compile", json={"policy": "Cash floor 5 percent."})
    assert ok.status_code == 200
    payload = ok.json()
    assert payload["presentation"]["outcome"] == "ok"
    assert payload["presentation"]["weights"]
    assert payload["result"]["solution"] is not None

    ambiguous = client.post("/api/compile", json={"policy": "Cap Arbor at 20."})
    assert ambiguous.status_code == 200
    view = ambiguous.json()["presentation"]
    assert view["outcome"] == "ambiguous"
    assert view["weights"] is None
    assert ambiguous.json()["result"]["solution"] is None


def test_meta_exposes_official_examples_and_universe_without_mu_table():
    client = TestClient(create_app())
    meta = client.get("/api/meta").json()
    outcomes = {row["outcome"] for row in meta["examples"]}
    assert outcomes == {"ok", "ambiguous", "invalid", "infeasible"}
    assert len(meta["examples"]) == 12
    assert meta["universe"]["universe_id"] == "UNIV-ALLOC-V1"
    blob = str(meta["universe"])
    assert "expected_return" not in blob
    assert "current_weight" not in blob

def test_empty_state_hint_and_cash_is_shown_once():
    client = TestClient(create_app())
    page = client.get("/").text
    assert "Compile a policy, or choose an example, to see the outcome here." in page
    assert "is-empty" in page
    js = client.get("/static/app.js").text
    assert 'heading.textContent = isCash ? "CASH" : group.display_name' in js
    assert "if (!isCash)" in js
    assert "fictional equities plus CASH." in js
    css = client.get("/static/styles.css").text
    assert "white-space: nowrap" in css

