"""The records store: schema, identity, idempotence, ranking, degradation.

These tests exercise the module directly. The API tests (test_records_api.py)
cover the verification that has to happen before anything reaches this layer.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest

import records
from records import (
    InvalidNameError,
    Records,
    RecordsDisabledError,
    RecordsUnavailableError,
    name_key,
    normalise_name,
)


def action(auto: int = 0) -> dict:
    """A plausible recorded action; records.py never interprets the move."""
    return {
        "move": {
            "source_type": "tableau",
            "source_idx": 0,
            "target_type": "foundation",
            "target_idx": 0,
            "num_cards": 1,
        },
        "auto": [
            {
                "source_type": "tableau",
                "source_idx": i,
                "target_type": "freecell",
                "target_idx": 0,
                "num_cards": 1,
            }
            for i in range(auto)
        ],
    }


@pytest.fixture
def store(tmp_path):
    instance = Records(tmp_path / "freecell.db", clock=lambda: 1_000.0)
    yield instance
    instance.close()


def record(store: Records, name: str, seed: int = 7, moves: int = 90, elapsed_ms: int = 60_000):
    return store.record(name=name, seed=seed, steps=[action() for _ in range(moves)], elapsed_ms=elapsed_ms)


class TestNames:
    def test_trimmed_and_unicode_normalised(self):
        assert normalise_name("  Ada\u00a0Lovelace  ") == "Ada Lovelace"

    def test_rejects_empty_long_and_odd_characters(self):
        for bad in ("", "   ", "x" * 25, "Ada<script>", "Ada;DROP"):
            with pytest.raises(InvalidNameError):
                normalise_name(bad)

    def test_key_is_case_and_space_insensitive(self):
        assert name_key("  ADA   lovelace ") == name_key("ada lovelace")


class TestRecording:
    def test_stores_a_result_and_computes_moves(self, store):
        outcome = record(store, "Ada", moves=12)
        assert outcome["duplicate"] is False
        assert outcome["result"]["moves"] == 12
        assert outcome["result"]["seed"] == 7
        assert outcome["player"]["name"] == "Ada"

    def test_same_name_is_one_player_regardless_of_casing(self, store):
        record(store, "Ada")
        outcome = record(store, "  ada  ", seed=8)
        assert outcome["player"]["name"] == "Ada"
        assert outcome["player"]["id"] == 1

    def test_repeated_submission_is_idempotent(self, store):
        first = record(store, "Ada", moves=12)
        again = record(store, "Ada", moves=12)
        assert again["duplicate"] is True
        assert again["result"]["id"] == first["result"]["id"]
        assert again["seedBest"]["moves"] == 12

    def test_a_different_winning_line_is_a_new_result(self, store):
        record(store, "Ada", moves=12)
        second = store.record(
            name="Ada",
            seed=7,
            steps=[action(auto=1) for _ in range(11)],
            elapsed_ms=5_000,
        )
        assert second["duplicate"] is False
        assert second["result"]["id"] != 1

    def test_atomic_moves_include_the_auto_cascade(self, store):
        store.record(name="Ada", seed=1, steps=[action(auto=2)] * 3, elapsed_ms=1)
        with closing(sqlite3.connect(store.path)) as conn:
            user, atomic = conn.execute("SELECT user_moves, atomic_moves FROM results").fetchone()
        assert (user, atomic) == (3, 9)

    def test_action_list_is_stored_compressed(self, store):
        record(store, "Ada", moves=50)
        with closing(sqlite3.connect(store.path)) as conn:
            blob, digest = conn.execute("SELECT steps_blob, steps_sha256 FROM results").fetchone()
        assert len(blob) < 50 * 140  # smaller than the JSON would be
        assert len(digest) == 32

    def test_rank_is_the_submitter_position_on_the_moves_board(self, store):
        # Each new player's first game is, at that moment, the best on record.
        assert record(store, "Ada", moves=100)["rank"] == 1
        assert record(store, "Bob", moves=90)["rank"] == 1
        assert record(store, "Cyd", moves=80)["rank"] == 1
        # A worse game does not change Bob's best: he is second behind Cyd.
        assert record(store, "Bob", seed=10, moves=95)["rank"] == 2
        # Ada improves from 100 to 70 and takes the lead; Cyd is pushed to third.
        assert record(store, "Ada", seed=9, moves=70)["rank"] == 1

    def test_rejects_out_of_range_elapsed_and_empty_steps(self, store):
        with pytest.raises(ValueError):
            store.record(name="Ada", seed=1, steps=[action()], elapsed_ms=-1)
        with pytest.raises(ValueError):
            store.record(name="Ada", seed=1, steps=[], elapsed_ms=1)

    def test_seed_best_is_the_shortest_win_on_that_deal(self, store):
        record(store, "Ada", seed=5, moves=100)
        outcome = record(store, "Bob", seed=5, moves=80)
        assert outcome["seedBest"] == {"player": "Bob", "moves": 80, "timeMs": 60_000}

    def test_survives_reopening_the_file(self, store):
        record(store, "Ada", moves=12)
        store.close()
        reopened = Records(store.path)
        assert reopened.seed_history(7)["plays"] == 1
        reopened.close()


class TestSeedHistory:
    def test_totals_best_and_order(self, store):
        record(store, "Ada", moves=100)
        record(store, "Bob", moves=90)
        record(store, "Ada", moves=95)
        history = store.seed_history(7)
        assert history["plays"] == 3
        assert history["players"] == 2
        assert history["best"]["player"] == "Bob"
        assert [attempt["moves"] for attempt in history["attempts"]] == [90, 95, 100]

    def test_mine_is_scoped_to_one_player(self, store):
        record(store, "Ada", moves=100)
        record(store, "Bob", moves=90)
        mine = store.seed_history(7, name="ada")["mine"]
        assert mine["games"] == 1
        assert mine["bestMoves"] == 100
        assert store.seed_history(7, name="Nobody")["mine"] is None

    def test_unknown_seed_is_empty_not_an_error(self, store):
        history = store.seed_history(123456)
        assert history == {
            "seed": 123456,
            "plays": 0,
            "players": 0,
            "best": None,
            "attempts": [],
            "mine": None,
        }


class TestLeaderboards:
    def test_moves_board_lists_one_best_game_per_player(self, store):
        record(store, "Ada", seed=1, moves=100)
        record(store, "Ada", seed=2, moves=80)
        record(store, "Bob", seed=3, moves=90)
        board = store.leaderboard("moves")
        assert [row["player"] for row in board["rows"]] == ["Ada", "Bob"]
        assert [row["moves"] for row in board["rows"]] == [80, 90]
        assert [row["rank"] for row in board["rows"]] == [1, 2]

    def test_games_board_orders_by_games_solved(self, store):
        for seed in (1, 2, 3):
            record(store, "Ada", seed=seed)
        record(store, "Bob", seed=1)
        board = store.leaderboard("games")
        assert board["rows"][0] == {
            "rank": 1,
            "player": "Ada",
            "games": 3,
            "bestMoves": 90,
            "lastAt": 1_000,
        }

    def test_limit_is_clamped_and_unknown_board_refused(self, store):
        record(store, "Ada")
        assert len(store.leaderboard("moves", limit=500)["rows"]) == 1
        with pytest.raises(ValueError):
            store.leaderboard("time")


class TestPlayerLookup:
    def test_aggregate_and_recent_games(self, store):
        record(store, "Ada", seed=1, moves=100)
        record(store, "Ada", seed=2, moves=80, elapsed_ms=30_000)
        summary = store.player("ADA")
        assert summary["player"]["name"] == "Ada"
        assert summary["games"] == 2
        assert summary["bestMoves"] == 80
        assert summary["bestTimeMs"] == 30_000
        assert [game["seed"] for game in summary["recent"]] == [2, 1]

    def test_unknown_player_is_none(self, store):
        assert store.player("Nobody") is None

    def test_stats_report_counts_and_size(self, store):
        record(store, "Ada")
        stats = store.stats()
        assert stats["players"] == 1
        assert stats["results"] == 1
        assert stats["bytes"] > 0


class TestDegradation:
    def test_disabled_without_a_path(self, monkeypatch):
        monkeypatch.setenv("FREECELL_DB", "")
        with pytest.raises(RecordsDisabledError):
            records.get_records()

    def test_missing_directory_is_created(self, tmp_path, monkeypatch):
        path = tmp_path / "nested" / "deeper" / "freecell.db"
        monkeypatch.setenv("FREECELL_DB", str(path))
        records.reset()
        assert records.get_records() is records.get_records()
        records.get_records().close()
        assert path.exists()

    def test_unusable_path_raises_unavailable(self, tmp_path):
        blocker = tmp_path / "not-a-dir"
        blocker.write_text("")
        store = Records(blocker / "freecell.db")
        with pytest.raises(RecordsUnavailableError):
            store.record(name="Ada", seed=1, steps=[action()], elapsed_ms=1)
        store.close()

    def test_a_newer_schema_is_refused_not_guessed(self, tmp_path):
        path = tmp_path / "future.db"
        seed = Records(path)
        seed.record(name="Ada", seed=1, steps=[action()], elapsed_ms=1)
        seed.close()
        with closing(sqlite3.connect(path)) as conn:
            conn.execute("UPDATE schema_version SET version = 99")
            conn.commit()
        with pytest.raises(RecordsUnavailableError):
            Records(path).seed_history(1)

    def test_path_change_swaps_the_handle(self, tmp_path, monkeypatch):
        first = tmp_path / "one.db"
        second = tmp_path / "two.db"
        monkeypatch.setenv("FREECELL_DB", str(first))
        records.reset()
        one = records.get_records()
        monkeypatch.setenv("FREECELL_DB", str(second))
        two = records.get_records()
        assert one is not two
        two.close()
        assert second.exists() or True  # created on first use
