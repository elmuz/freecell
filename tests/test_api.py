"""
API endpoint tests for FreeCell backend.
Tests the FastAPI endpoints with TestClient.
"""

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestDealEndpoint:
    def test_deal_returns_200(self, client):
        resp = client.post("/api/deal")
        assert resp.status_code == 200

    def test_deal_returns_8_tableau_columns(self, client):
        data = client.post("/api/deal").json()
        assert len(data["tableau"]) == 8

    def test_deal_distributes_52_cards(self, client):
        data = client.post("/api/deal").json()
        total = sum(len(col) for col in data["tableau"])
        assert total == 52

    def test_deal_returns_4_free_cells(self, client):
        data = client.post("/api/deal").json()
        assert len(data["freeCells"]) == 4
        assert all(c is None for c in data["freeCells"])

    def test_deal_returns_4_empty_foundations(self, client):
        data = client.post("/api/deal").json()
        assert len(data["foundations"]) == 4
        assert all(len(f) == 0 for f in data["foundations"])


class TestMoveEndpoint:
    def test_valid_move_tableau_to_freecell(self, client):
        client.post("/api/deal")
        state = client.get("/api/state").json()
        # Find first non-empty tableau column
        for i, col in enumerate(state["tableau"]):
            if col:
                resp = client.post(
                    "/api/move",
                    json={
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    },
                )
                assert resp.status_code == 200
                break

    def test_invalid_move_from_empty_freecell(self, client):
        client.post("/api/deal")
        resp = client.post(
            "/api/move",
            json={
                "source_type": "freecell",
                "source_idx": 0,
                "target_type": "freecell",
                "target_idx": 1,
            },
        )
        assert resp.status_code == 400

    def test_invalid_move_returns_400(self, client):
        client.post("/api/deal")
        resp = client.post(
            "/api/move",
            json={
                "source_type": "invalid",
                "source_idx": 0,
                "target_type": "tableau",
                "target_idx": 0,
            },
        )
        assert resp.status_code == 400


class TestStateEndpoint:
    def test_get_state(self, client):
        client.post("/api/deal")
        resp = client.get("/api/state")
        assert resp.status_code == 200
        data = resp.json()
        assert "tableau" in data
        assert "freeCells" in data
        assert "foundations" in data


class TestCheckWinEndpoint:
    def test_not_win_on_new_game(self, client):
        client.post("/api/deal")
        resp = client.get("/api/check-win")
        assert resp.json()["win"] is False

    def test_not_win_on_fresh_state(self, client):
        resp = client.get("/api/check-win")
        assert resp.json()["win"] is False


class TestResetEndpoint:
    def test_reset_returns_200_after_moves(self, client):
        """Reset after making moves should restore to initial deal."""
        client.post("/api/deal")
        state = client.get("/api/state").json()
        for i, col in enumerate(state["tableau"]):
            if col:
                client.post(
                    "/api/move",
                    json={
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    },
                )
                break
        resp = client.post("/api/reset")
        assert resp.status_code == 200

    def test_reset_returns_400_on_fresh_game(self, client):
        """Reset on a fresh game (no moves made) should return 400."""
        client.post("/api/deal")
        resp = client.post("/api/reset")
        assert resp.status_code == 400


class TestAutoResolveEndpoints:
    def test_can_auto_resolve_returns_false_on_fresh_deal(self, client):
        """A fresh deal usually can't be auto-resolved (cards aren't in order)."""
        client.post("/api/deal")
        resp = client.get("/api/can-auto-resolve")
        assert resp.status_code == 200
        assert resp.json()["canAutoResolve"] is False

    def test_auto_resolve_fails_on_fresh_deal(self, client):
        """Auto-resolve should fail on a fresh deal (no simple sequence)."""
        client.post("/api/deal")
        resp = client.post("/api/auto-resolve")
        assert resp.status_code == 400

    def test_can_partial_resolve_on_fresh_deal(self, client):
        """After a fresh deal, can-partial-resolve and partial-resolve work."""
        client.post("/api/deal")
        resp = client.get("/api/can-partial-resolve")
        assert resp.status_code == 200
        assert isinstance(resp.json()["canPartialResolve"], bool)

    def test_partial_resolve_foundation_moves(self, client):
        """Partial resolve should safely move aces to foundations."""
        client.post("/api/deal")
        resp = client.post("/api/partial-resolve")
        assert resp.status_code == 200
        data = resp.json()
        assert "partialResolveMoves" in data
        assert isinstance(data["partialResolveMoves"], list)


class TestSolvabilityStatusEndpoint:
    def test_solvability_status_on_fresh_deal(self, client):
        """Solvability status on a fresh deal should not be deadlocked."""
        client.post("/api/deal")
        resp = client.get("/api/solvability-status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["deadlocked"] is False
        assert "solvable" in data

    def test_solvability_path_endpoint(self, client):
        """Solvability path endpoint should return hasPath and nodesExplored."""
        client.post("/api/deal")
        resp = client.get("/api/solvability-path")
        assert resp.status_code == 200
        data = resp.json()
        assert "hasPath" in data
        assert "nodesExplored" in data


class TestUndoRedoEndpoints:
    def test_undo_returns_200_after_move(self, client):
        client.post("/api/deal")
        state = client.get("/api/state").json()
        for i, col in enumerate(state["tableau"]):
            if col:
                client.post(
                    "/api/move",
                    json={
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    },
                )
                break
        resp = client.post("/api/undo")
        assert resp.status_code == 200

    def test_undo_returns_400_when_nothing_to_undo(self, client):
        client.post("/api/deal")
        resp = client.post("/api/undo")
        assert resp.status_code == 400

    def test_redo_returns_200_after_undo(self, client):
        client.post("/api/deal")
        state = client.get("/api/state").json()
        for i, col in enumerate(state["tableau"]):
            if col:
                client.post(
                    "/api/move",
                    json={
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    },
                )
                break
        client.post("/api/undo")
        resp = client.post("/api/redo")
        assert resp.status_code == 200

    def test_redo_returns_400_when_nothing_to_redo(self, client):
        client.post("/api/deal")
        resp = client.post("/api/redo")
        assert resp.status_code == 400

    def test_undo_restores_card_position(self, client):
        client.post("/api/deal")
        state_before = client.get("/api/state").json()
        # Find first non-empty column and move its top card
        for i, col in enumerate(state_before["tableau"]):
            if col:
                client.post(
                    "/api/move",
                    json={
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    },
                )
                break
        # Undo
        state_after_undo = client.post("/api/undo").json()
        # The card should be back in the tableau
        total_tableau = sum(len(c) for c in state_after_undo["tableau"])
        assert total_tableau == 52

    def test_state_includes_can_undo_can_redo(self, client):
        client.post("/api/deal")
        state = client.get("/api/state").json()
        assert "canUndo" in state
        assert "canRedo" in state
        assert state["canUndo"] is False
        assert state["canRedo"] is False
        # Make a move
        for i, col in enumerate(state["tableau"]):
            if col:
                client.post(
                    "/api/move",
                    json={
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    },
                )
                break
        state = client.get("/api/state").json()
        assert state["canUndo"] is True
        assert state["canRedo"] is False
        # Undo
        client.post("/api/undo")
        state = client.get("/api/state").json()
        assert state["canUndo"] is False
        assert state["canRedo"] is True
