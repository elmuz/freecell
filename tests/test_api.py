"""
API endpoint tests for FreeCell backend.
Tests the FastAPI endpoints with TestClient.
"""


class TestDealEndpoint:
    def test_deal_returns_200(self, browser):
        resp = browser.deal()
        assert resp.status_code == 200

    def test_deal_returns_8_tableau_columns(self, browser):
        data = browser.deal().json()
        assert len(data["tableau"]) == 8

    def test_deal_distributes_52_cards(self, browser):
        data = browser.deal().json()
        total = sum(len(col) for col in data["tableau"])
        assert total == 52

    def test_deal_returns_4_free_cells(self, browser):
        data = browser.deal().json()
        assert len(data["freeCells"]) == 4
        assert all(c is None for c in data["freeCells"])

    def test_deal_returns_4_empty_foundations(self, browser):
        data = browser.deal().json()
        assert len(data["foundations"]) == 4
        assert all(len(f) == 0 for f in data["foundations"])


class TestMoveEndpoint:
    def test_valid_move_tableau_to_freecell(self, browser):
        browser.deal()
        state = browser.state().json()
        # Find first non-empty tableau column
        for i, col in enumerate(state["tableau"]):
            if col:
                resp = browser.move(
                    {
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    }
                )
                assert resp.status_code == 200
                break

    def test_invalid_move_from_empty_freecell(self, browser):
        browser.deal()
        resp = browser.move(
            {
                "source_type": "freecell",
                "source_idx": 0,
                "target_type": "freecell",
                "target_idx": 1,
            }
        )
        assert resp.status_code == 400

    def test_unknown_pile_type_is_a_validation_error(self, browser):
        browser.deal()
        resp = browser.move(
            {
                "source_type": "invalid",
                "source_idx": 0,
                "target_type": "tableau",
                "target_idx": 0,
            }
        )
        # 400 means "illegal move", 422 means "not a move at all". A pile type
        # the engine has never heard of is the second kind.
        assert resp.status_code == 422

    def test_out_of_range_index_is_a_validation_error(self, browser):
        browser.deal()
        resp = browser.move(
            {
                "source_type": "tableau",
                "source_idx": 99,
                "target_type": "freecell",
                "target_idx": 0,
            }
        )
        assert resp.status_code == 422


class TestStateEndpoint:
    def test_get_state(self, browser):
        browser.deal()
        resp = browser.state()
        assert resp.status_code == 200
        data = resp.json()
        assert "tableau" in data
        assert "freeCells" in data
        assert "foundations" in data


class TestCheckWinEndpoint:
    def test_not_win_on_new_game(self, browser):
        browser.deal()
        resp = browser.check_win()
        assert resp.json()["win"] is False

    def test_a_position_is_required(self, browser):
        # There is no server-side board to ask about: without a deal and an
        # action list there is nothing to replay, and that is a bad request.
        assert browser.check_win().status_code == 422


class TestResetEndpoint:
    def test_restart_returns_to_the_same_deal(self, browser):
        """Re-dealing the same seed is the reset; the server has nothing to reset."""
        browser.deal(4242)
        before = browser.state().json()
        for i, col in enumerate(before["tableau"]):
            if col:
                browser.move(
                    {
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    }
                )
                break
        resp = browser.reset()
        assert resp.status_code == 200
        after = resp.json()
        assert after["gameNumber"] == before["gameNumber"]
        assert after["tableau"] == before["tableau"]
        assert after["steps"] == []


class TestAutoResolveEndpoints:
    def test_can_auto_resolve_returns_false_on_fresh_deal(self, browser):
        """A fresh deal usually can't be auto-resolved (cards aren't in order)."""
        browser.deal()
        resp = browser.can_auto_resolve()
        assert resp.status_code == 200
        assert resp.json()["canAutoResolve"] is False

    def test_auto_resolve_fails_on_fresh_deal(self, browser):
        """Auto-resolve should fail on a fresh deal (no simple sequence)."""
        browser.deal()
        resp = browser.auto_resolve()
        assert resp.status_code == 400

    def test_can_partial_resolve_on_fresh_deal(self, browser):
        """After a fresh deal, can-partial-resolve and partial-resolve work."""
        browser.deal()
        resp = browser.can_partial_resolve()
        assert resp.status_code == 200
        assert isinstance(resp.json()["canPartialResolve"], bool)

    def test_partial_resolve_foundation_moves(self, browser):
        """Partial resolve should safely move aces to foundations."""
        browser.deal()
        resp = browser.partial_resolve()
        assert resp.status_code == 200
        data = resp.json()
        assert "partialResolveMoves" in data
        assert isinstance(data["partialResolveMoves"], list)


class TestSolvabilityStatusEndpoint:
    def test_solvability_status_on_fresh_deal(self, browser):
        """Solvability status on a fresh deal should not be deadlocked."""
        browser.deal()
        resp = browser.solvability_status()
        assert resp.status_code == 200
        data = resp.json()
        assert data["deadlocked"] is False
        assert "solvable" in data

    def test_solvability_path_endpoint(self, browser):
        """Solvability path endpoint should return hasPath and nodesExplored."""
        browser.deal()
        resp = browser.solvability_path()
        assert resp.status_code == 200
        data = resp.json()
        assert "hasPath" in data
        assert "nodesExplored" in data


class TestUndoRedoEndpoints:
    def test_undo_returns_200_after_move(self, browser):
        browser.deal()
        state = browser.state().json()
        for i, col in enumerate(state["tableau"]):
            if col:
                browser.move(
                    {
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    }
                )
                break
        resp = browser.undo()
        assert resp.status_code == 200

    def test_undo_returns_400_when_nothing_to_undo(self, browser):
        browser.deal()
        resp = browser.undo()
        assert resp.status_code == 400

    def test_redo_returns_200_after_undo(self, browser):
        browser.deal()
        state = browser.state().json()
        for i, col in enumerate(state["tableau"]):
            if col:
                browser.move(
                    {
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    }
                )
                break
        browser.undo()
        resp = browser.redo()
        assert resp.status_code == 200

    def test_redo_returns_400_when_nothing_to_redo(self, browser):
        browser.deal()
        resp = browser.redo()
        assert resp.status_code == 400

    def test_undo_restores_card_position(self, browser):
        browser.deal()
        state_before = browser.state().json()
        # Find first non-empty column and move its top card
        for i, col in enumerate(state_before["tableau"]):
            if col:
                browser.move(
                    {
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    }
                )
                break
        # Undo
        state_after_undo = browser.undo().json()
        # The card should be back in the tableau
        total_tableau = sum(len(c) for c in state_after_undo["tableau"])
        assert total_tableau == 52

    def test_undo_hands_back_the_undone_action(self, browser):
        """canUndo is the server's; the redo stack is the browser's."""
        browser.deal()
        state = browser.state().json()
        assert "canUndo" in state
        assert "canRedo" in state
        assert state["canUndo"] is False
        assert state["canRedo"] is False
        # Make a move
        for i, col in enumerate(state["tableau"]):
            if col:
                browser.move(
                    {
                        "source_type": "tableau",
                        "source_idx": i,
                        "target_type": "freecell",
                        "target_idx": 0,
                    }
                )
                break
        state = browser.state().json()
        assert state["canUndo"] is True
        assert state["canRedo"] is False
        # Undo returns the action it dropped, which is what the browser keeps
        # to offer a redo; the server itself holds no redo stack.
        undone = browser.undo().json()
        assert undone["canUndo"] is False
        assert undone["canRedo"] is False
        assert undone["undone"]["move"]["source_type"] == "tableau"
        assert browser.redo_stack and len(browser.redo_stack) == 1
