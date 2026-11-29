"""
The stateless protocol: no shared board, no trusted board, bounded request cost.

These are the properties the deployment depends on. They are asserted here and
nowhere else, because a regression in any of them is invisible to a single
player on a single tab: two people would silently play the same game, or a
crafted request would hand the engine a position it could never reach.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
from main import MAX_ACTIONS, MAX_BODY_BYTES, MAX_SEED, app

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def client():
    return TestClient(app)


def _state(client, ref):
    return client.post("/api/restore", json=ref).json()


def _first_freecell_move(state):
    column = next(i for i, col in enumerate(state["tableau"]) if col)
    return {
        "source_type": "tableau",
        "source_idx": column,
        "target_type": "freecell",
        "target_idx": 0,
        "num_cards": 1,
    }


# --------------------------------------------------------------- isolation


def test_two_clients_never_share_a_board(client):
    """The bug this whole protocol exists to remove."""
    alice = client.post("/api/deal", json={"seed": 111}).json()
    bob = client.post("/api/deal", json={"seed": 222}).json()
    assert alice["tableau"] != bob["tableau"]

    # Alice plays; Bob's position must not move, and neither must hers.
    alice_move = client.post(
        "/api/move",
        json={"seed": 111, "steps": [], "move": _first_freecell_move(alice), "auto_play": False},
    ).json()
    assert alice_move["freeCells"][0] is not None

    bob_state = _state(client, {"seed": 222, "steps": []})
    assert bob_state["tableau"] == bob["tableau"]
    assert bob_state["freeCells"] == [None, None, None, None]

    alice_state = client.post("/api/restore", json={"seed": 111, "steps": alice_move["steps"]}).json()
    assert alice_state["freeCells"][0]["id"] == alice_move["freeCells"][0]["id"]


def test_two_tabs_on_one_deal_are_independent(client):
    """Same seed, different action lists: two different positions."""
    start = client.post("/api/deal", json={"seed": 7}).json()
    move = _first_freecell_move(start)

    tab_a = client.post("/api/move", json={"seed": 7, "steps": [], "move": move, "auto_play": False}).json()
    tab_b = _state(client, {"seed": 7, "steps": []})

    assert tab_b["tableau"] == start["tableau"]
    assert len(tab_a["steps"]) == 1
    assert tab_b["steps"] == []


def test_the_same_reference_always_replays_to_the_same_state(client):
    start = client.post("/api/deal", json={"seed": 4242}).json()
    move = _first_freecell_move(start)
    played = client.post("/api/move", json={"seed": 4242, "steps": [], "move": move, "auto_play": False}).json()
    ref = {"seed": 4242, "steps": played["steps"]}

    first = _state(client, ref)
    second = _state(client, ref)
    assert first == second


# ------------------------------------------------------------------- replay


def test_a_forged_board_is_not_a_thing_you_can_send(client):
    """`/api/restore` used to accept any snapshot, including impossible ones."""
    response = client.post(
        "/api/restore",
        json={
            "freeCells": [None, None, None, None],
            "foundations": [[], [], [], []],
            "tableau": [[] for _ in range(8)],
            "gameNumber": 1,
            "seed": 1,
        },
    )
    assert response.status_code == 422


def test_a_step_the_engine_would_refuse_fails_the_replay(client):
    bad = {
        "seed": 5,
        "steps": [
            {
                "move": {"source_type": "tableau", "source_idx": 0, "target_type": "foundation", "target_idx": 3},
                "auto": [],
            }
        ],
    }
    assert client.post("/api/restore", json=bad).status_code == 400
    assert client.post("/api/move", json={**bad, "move": bad["steps"][0]["move"]}).status_code == 400


def test_a_recorded_cascade_replays_verbatim(client):
    """The cascade is stored, not recomputed: tuning it must not rewrite saves."""
    start = client.post("/api/deal", json={"seed": 3}).json()
    played = client.post(
        "/api/move",
        json={"seed": 3, "steps": [], "move": _first_freecell_move(start), "auto_play": True},
    ).json()
    steps = played["steps"]
    replayed = _state(client, {"seed": 3, "steps": steps})
    assert replayed["tableau"] == played["tableau"]
    assert replayed["foundations"] == played["foundations"]


# -------------------------------------------------------------------- caps


@pytest.mark.parametrize(
    "payload",
    [
        {"seed": -1, "steps": []},
        {"seed": MAX_SEED + 1, "steps": []},
        {
            "seed": 1,
            "steps": [{"move": {"source_type": "tableau", "source_idx": 0, "target_type": "tableau", "target_idx": 1}}]
            * (MAX_ACTIONS + 1),
        },
        {"seed": 1, "steps": [], "depth": 5000},
        {"seed": 1, "steps": [], "max_nodes": 10**9},
    ],
)
def test_request_bounds_are_enforced(client, payload):
    assert client.post("/api/solvability-path", json=payload).status_code == 422


def test_a_move_outside_the_board_is_a_validation_error(client):
    start = client.post("/api/deal", json={"seed": 1}).json()
    move = {**_first_freecell_move(start), "source_idx": 42}
    assert client.post("/api/move", json={"seed": 1, "steps": [], "move": move}).status_code == 422
    oversized = {**_first_freecell_move(start), "num_cards": 99}
    assert client.post("/api/move", json={"seed": 1, "steps": [], "move": oversized}).status_code == 422


def test_an_oversized_body_is_refused(client):
    response = client.post(
        "/api/restore",
        content=b"x" * (MAX_BODY_BYTES + 1024),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413


# ---------------------------------------------------------------- hardening


def test_rate_limit_returns_429_and_exempts_health(monkeypatch, client):
    monkeypatch.setattr(main, "RATE_LIMIT", 3)
    monkeypatch.setattr(main, "_hits", {})
    assert client.get("/api/health").status_code == 200
    codes = [client.post("/api/deal", json={"seed": 1}).status_code for _ in range(4)]
    assert codes[:3] == [200, 200, 200]
    assert codes[3] == 429
    # The container probe must never be throttled.
    assert client.get("/api/health").status_code == 200


def test_security_headers_are_sent_with_pages_and_api(client):
    for response in (client.get("/"), client.get("/api/health")):
        headers = response.headers
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"
        assert "frame-ancestors 'none'" in headers["content-security-policy"]
        assert headers["referrer-policy"] == "no-referrer"


def test_static_assets_and_pages_must_be_revalidated(client):
    """A stale page speaks the old protocol and every move comes back 422."""
    for path in ("/", "/js/core/store.js", "/js/core/api.js", "/css/app.css"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.headers["cache-control"] == "no-cache", path


def test_every_response_advertises_the_running_version(client):
    assert client.get("/api/health").headers["x-app-version"] == main.APP_VERSION
    assert client.get("/").headers["x-app-version"] == main.APP_VERSION


def test_a_v1_move_payload_is_a_validation_error(client):
    """The failure mode that made a stale tab report every move as illegal."""
    v1_move = {
        "source_type": "tableau",
        "source_idx": 0,
        "target_type": "freecell",
        "target_idx": 0,
        "num_cards": 1,
        "auto_play": True,
    }
    response = client.post("/api/move", json=v1_move)
    assert response.status_code == 422
    assert any(error["loc"] == ["body", "seed"] for error in response.json()["detail"])


def test_forwarded_for_is_only_believed_when_asked(monkeypatch, client):
    monkeypatch.setattr(main, "_hits", {})
    monkeypatch.setattr(main, "RATE_LIMIT", 1)

    spoofed = {"x-forwarded-for": "203.0.113.9"}
    assert client.post("/api/deal", json={"seed": 1}, headers=spoofed).status_code == 200
    # Untrusted: the header is ignored, so the same client is throttled.
    assert client.post("/api/deal", json={"seed": 1}, headers=spoofed).status_code == 429

    monkeypatch.setattr(main, "TRUST_PROXY", True)
    monkeypatch.setattr(main, "_hits", {})
    assert client.post("/api/deal", json={"seed": 1}, headers=spoofed).status_code == 200
    # Trusted, a different client address is a different bucket.
    assert client.post("/api/deal", json={"seed": 1}, headers={"x-forwarded-for": "203.0.113.10"}).status_code == 200


# ----------------------------------------------------------------- contract


def test_health_has_no_state_and_matches_the_project_version(client):
    body = client.get("/api/health").json()
    assert body == {"ok": True, "version": main.APP_VERSION}

    pyproject = (ROOT / "pyproject.toml").read_text()
    version = next(
        line.split("=", 1)[1].strip().strip('"') for line in pyproject.splitlines() if line.startswith("version = ")
    )
    assert main.APP_VERSION == version


def test_app_version_is_read_from_the_project_file(tmp_path):
    source = tmp_path / "pyproject.toml"
    source.write_text('[project]\nname = "freecell"\nversion = "9.9.9"\n')
    assert main._app_version(source) == "9.9.9"


def test_app_version_never_invents_a_release(tmp_path):
    """A stripped image must say "unknown", not a version it cannot back up."""
    assert main._app_version(tmp_path / "missing.toml") == "0.0.0+unknown"

    no_version = tmp_path / "no-version.toml"
    no_version.write_text('[project]\nname = "freecell"\n')
    assert main._app_version(no_version) == "0.0.0+unknown"

    broken = tmp_path / "broken.toml"
    broken.write_text("this is not toml [[[")
    assert main._app_version(broken) == "0.0.0+unknown"


def test_no_endpoint_keeps_a_game_between_requests():
    """No module-level board: grep the module for the thing we removed."""
    source = (ROOT / "main.py").read_text()
    tree = compile(source, "main.py", "exec")  # must stay importable
    assert tree is not None
    assert "\ngame = GameState()" not in source
    assert not hasattr(main, "game")
    assert "asyncio.Lock" not in source


def test_the_openapi_surface_is_not_exported(client):
    """`app` disables /docs, /redoc and /openapi.json on purpose."""
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, path


def test_deal_payload_is_json_serialisable_without_the_old_globals(client):
    body = client.post("/api/deal", json={"seed": 12}).json()
    assert json.loads(json.dumps(body))["steps"] == []
    assert body["canRedo"] is False
