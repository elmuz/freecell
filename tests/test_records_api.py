"""The records endpoints: opt-in, verified, degradable, and never in the way.

The win check is stubbed in the acceptance tests (``_is_won``). Everything else
is real: the action list is replayed through ``move_card``, the row is written to
a temporary SQLite file, and the read endpoints go back through the same store.
A test-only trick is needed because a genuine 52-card win is a solver problem
(ROADMAP A4), not a unit-test fixture.
"""

from __future__ import annotations

import json
import sqlite3
import zlib
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

import main
import records
from main import app

SEED = 4242


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def records_on(tmp_path, monkeypatch):
    """Point FREECELL_DB at a throwaway database and drop the cached handle."""
    monkeypatch.setenv("FREECELL_DB", str(tmp_path / "records.db"))
    records.reset()
    yield tmp_path / "records.db"
    records.reset()


@pytest.fixture
def won(monkeypatch):
    """Treat any replayed position as won; the replay itself still runs."""
    monkeypatch.setattr(main, "_is_won", lambda game: True)


def legal_move(client, seed: int = SEED) -> dict:
    """One move the engine will accept from a fresh deal."""
    state = client.post("/api/deal", json={"seed": seed}).json()
    column = next(i for i, cards in enumerate(state["tableau"]) if cards)
    return {
        "source_type": "tableau",
        "source_idx": column,
        "target_type": "freecell",
        "target_idx": 0,
        "num_cards": 1,
    }


def submission(client, name: str = "Ada", *, seed: int = SEED, elapsed_ms: int = 90_000, **extra) -> dict:
    return {
        "name": name,
        "seed": seed,
        "steps": [{"move": legal_move(client, seed), "auto": []}],
        "elapsed_ms": elapsed_ms,
        **extra,
    }


class TestOptIn:
    def test_status_reports_disabled_by_default(self, client):
        assert client.get("/api/records/status").json() == {"enabled": False}

    def test_every_records_endpoint_is_a_clear_503_when_disabled(self, client, won):
        # A verified win, then the store says "off": the answer is about the
        # feature, not about the game.
        assert client.post("/api/results", json=submission(client)).status_code == 503
        assert client.post("/api/seed-history", json={"seed": SEED}).status_code == 503
        assert client.post("/api/players/lookup", json={"name": "Ada"}).status_code == 503
        assert client.get("/api/leaderboard/moves").status_code == 503

    def test_status_flips_with_the_environment(self, client, records_on):
        assert client.get("/api/records/status").json() == {"enabled": True}

    def test_game_endpoints_never_touch_an_unusable_database(self, client, tmp_path, monkeypatch):
        blocker = tmp_path / "blocker"
        blocker.write_text("not a directory")
        monkeypatch.setenv("FREECELL_DB", str(blocker / "records.db"))
        records.reset()

        deal = client.post("/api/deal", json={"seed": SEED})
        assert deal.status_code == 200
        ref = {"seed": deal.json()["seed"], "steps": []}
        moved = client.post("/api/move", json={**ref, "move": legal_move(client), "auto_play": True})
        assert moved.status_code == 200
        # ...while records refuse cleanly instead of surfacing a driver error.
        assert client.post("/api/seed-history", json={"seed": SEED}).status_code == 503


class TestSubmission:
    def test_stores_a_replayed_win_and_returns_rank(self, client, records_on, won):
        response = client.post("/api/results", json=submission(client))
        assert response.status_code == 200
        body = response.json()
        assert body["duplicate"] is False
        assert body["result"]["moves"] == 1
        assert body["result"]["seed"] == SEED
        assert body["player"]["name"] == "Ada"
        assert body["rank"] == 1

    def test_an_unwon_game_is_refused_by_the_real_engine(self, client, records_on):
        response = client.post("/api/results", json=submission(client))
        assert response.status_code == 400
        assert "does not win" in response.json()["detail"]

    def test_an_illegal_action_list_is_refused_even_when_won_is_stubbed(self, client, records_on, won):
        body = submission(client)
        body["steps"][0]["move"]["source_type"] = "foundation"
        body["steps"][0]["move"]["source_idx"] = 0
        response = client.post("/api/results", json=body)
        assert response.status_code == 400

    def test_a_repeated_submission_is_idempotent(self, client, records_on, won):
        first = client.post("/api/results", json=submission(client)).json()
        again = client.post("/api/results", json=submission(client)).json()
        assert again["duplicate"] is True
        assert again["result"]["id"] == first["result"]["id"]

    def test_name_is_normalised_and_case_insensitive(self, client, records_on, won):
        client.post("/api/results", json=submission(client, "Ada Lovelace"))
        second = client.post("/api/results", json=submission(client, "  ada   lovelace ")).json()
        assert second["player"]["name"] == "Ada Lovelace"
        assert second["duplicate"] is True  # same player, same seed, same line

    @pytest.mark.parametrize("bad", ["", "   ", "x" * 25, "Ada<script>"])
    def test_odd_names_are_a_validation_error(self, client, records_on, won, bad):
        assert client.post("/api/results", json=submission(client, bad)).status_code == 422

    def test_elapsed_time_is_bounded(self, client, records_on, won):
        too_slow = submission(client, elapsed_ms=records.MAX_ELAPSED_MS + 1)
        assert client.post("/api/results", json=too_slow).status_code == 422

    def test_telemetry_is_stored_but_not_a_claim(self, client, records_on, won):
        client.post("/api/results", json=submission(client, hints_used=3, undos=2))
        with closing(sqlite3.connect(records_on)) as conn:
            hints, undos, verified = conn.execute("SELECT hints_used, undos, time_verified FROM results").fetchone()
        assert (hints, undos, verified) == (3, 2, 0)

    def test_the_stored_action_list_replays_to_the_stored_moves(self, client, records_on, won):
        body = submission(client)
        client.post("/api/results", json=body)
        with closing(sqlite3.connect(records_on)) as conn:
            blob, moves = conn.execute("SELECT steps_blob, user_moves FROM results").fetchone()
        stored = json.loads(zlib.decompress(blob))
        assert stored == body["steps"]
        reader = records.Records(records_on)
        assert reader.seed_history(SEED)["best"]["moves"] == moves
        reader.close()

    def test_no_client_identity_is_stored(self, client, records_on, won):
        client.post("/api/results", json=submission(client))
        with closing(sqlite3.connect(records_on)) as conn:
            columns = {row[1] for row in conn.execute("PRAGMA table_info(results)")}
            player_columns = {row[1] for row in conn.execute("PRAGMA table_info(players)")}
        assert "ip" not in " ".join(columns | player_columns).lower()
        assert "user_agent" not in columns


class TestReading:
    def test_seed_history_counts_players_and_best_run(self, client, records_on, won):
        client.post("/api/results", json=submission(client, "Ada", seed=7))
        client.post("/api/results", json=submission(client, "Bob", seed=7))
        history = client.post("/api/seed-history", json={"seed": 7, "name": "bob"}).json()
        assert history["plays"] == 2
        assert history["players"] == 2
        assert history["best"]["moves"] == 1
        assert history["mine"] == {"games": 1, "bestMoves": 1, "bestTimeMs": 90_000}

    def test_leaderboards(self, client, records_on, won):
        client.post("/api/results", json=submission(client, "Ada", seed=11))
        client.post("/api/results", json=submission(client, "Bob", seed=12))
        moves = client.get("/api/leaderboard/moves").json()
        assert [row["player"] for row in moves["rows"]] == ["Ada", "Bob"]
        games = client.get("/api/leaderboard/games").json()
        assert games["rows"][0]["games"] == 1
        assert client.get("/api/leaderboard/nonsense").status_code == 404

    def test_player_lookup_and_unknown_name(self, client, records_on, won):
        client.post("/api/results", json=submission(client, "Ada", seed=11))
        found = client.post("/api/players/lookup", json={"name": "ADA"}).json()
        assert found["player"]["name"] == "Ada"
        assert found["games"] == 1
        assert client.post("/api/players/lookup", json={"name": "Nobody"}).status_code == 404


class TestResultRateLimit:
    def test_submissions_get_their_own_bucket(self, client, records_on, won, monkeypatch):
        monkeypatch.setattr(main, "RESULT_RATE_LIMIT", 1)
        monkeypatch.setattr(main, "_result_hits", {})
        assert client.post("/api/results", json=submission(client, "Ada", seed=21)).status_code == 200
        assert client.post("/api/results", json=submission(client, "Bob", seed=22)).status_code == 429
        # The move endpoint is on the general bucket and still works.
        assert client.post("/api/deal", json={"seed": 1}).status_code == 200
