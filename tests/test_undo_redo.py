"""
Tests for undo/redo functionality.
"""

from main import Card, GameState


class TestUndoRedo:
    """Test undo/redo stack behavior in GameState."""

    def _make_game(self):
        """Helper: create a game with a known setup for undo testing."""
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_cannot_undo_on_fresh_game(self):
        g = self._make_game()
        assert not g.can_undo()
        assert not g.undo()

    def test_cannot_redo_on_fresh_game(self):
        g = self._make_game()
        assert not g.can_redo()
        assert not g.redo()

    def test_single_move_undo_restores_state(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        g.move_card("tableau", 0, "freecell", 0)
        # After move: free_cells[0] = hearts-A, tableau[0] = []
        assert g.free_cells[0] is not None
        assert g.free_cells[0].id == "hearts-A"
        assert len(g.tableau[0]) == 0
        # Undo
        assert g.undo()
        assert g.free_cells[0] is None
        assert len(g.tableau[0]) == 1
        assert g.tableau[0][0].id == "hearts-A"

    def test_undo_then_redo_restores_move(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        g.move_card("tableau", 0, "freecell", 0)
        g.undo()
        # Now redo
        assert g.redo()
        assert g.free_cells[0] is not None
        assert g.free_cells[0].id == "hearts-A"
        assert len(g.tableau[0]) == 0

    def test_multiple_undos(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A"), Card("clubs", "2")]
        # Move 1: clubs-2 (top card) to freecell
        g.move_card("tableau", 0, "freecell", 0)
        # Move 2: hearts-A (now top) to freecell
        g.move_card("tableau", 0, "freecell", 1)
        assert g.free_cells[0].id == "clubs-2"
        assert g.free_cells[1].id == "hearts-A"
        assert len(g.tableau[0]) == 0
        # Undo move 2
        g.undo()
        assert g.free_cells[1] is None
        assert len(g.tableau[0]) == 1
        assert g.tableau[0][0].id == "hearts-A"
        # Undo move 1
        g.undo()
        assert g.free_cells[0] is None
        assert len(g.tableau[0]) == 2

    def test_new_move_clears_redo_stack(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        g.move_card("tableau", 0, "freecell", 0)
        g.undo()
        assert g.can_redo()
        # Make a different move -- should clear redo stack
        g.move_card("tableau", 0, "freecell", 1)
        assert not g.can_redo()

    def test_deal_clears_history(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        g.move_card("tableau", 0, "freecell", 0)
        assert g.can_undo()
        g.deal()
        assert not g.can_undo()
        assert not g.can_redo()

    def test_undo_tableau_to_tableau_move(self):
        g = self._make_game()
        g.tableau[0] = [Card("clubs", "10")]
        g.tableau[1] = [Card("hearts", "9")]
        g.move_card("tableau", 1, "tableau", 0)
        assert len(g.tableau[0]) == 2
        assert len(g.tableau[1]) == 0
        g.undo()
        assert len(g.tableau[0]) == 1
        assert len(g.tableau[1]) == 1
        assert g.tableau[0][0].id == "clubs-10"
        assert g.tableau[1][0].id == "hearts-9"

    def test_undo_foundation_move(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        g.move_card("tableau", 0, "foundation", 0)
        assert len(g.foundations[0]) == 1
        g.undo()
        assert len(g.foundations[0]) == 0
        assert len(g.tableau[0]) == 1

    def test_undo_preserves_selection_state(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        g.select_card("hearts-A")
        assert g.is_selected("hearts-A")
        g.move_card("tableau", 0, "freecell", 0)
        # After move, selection may have changed
        g.undo()
        # After undo, the card is back in tableau
        assert len(g.tableau[0]) == 1

    def test_get_state_includes_undo_redo_flags(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        state = g.get_state()
        assert "canUndo" in state
        assert "canRedo" in state
        assert state["canUndo"] is False
        assert state["canRedo"] is False
        g.move_card("tableau", 0, "freecell", 0)
        state = g.get_state()
        assert state["canUndo"] is True
        assert state["canRedo"] is False
        g.undo()
        state = g.get_state()
        assert state["canUndo"] is False
        assert state["canRedo"] is True

    def test_undo_invalid_move_does_not_affect_history(self):
        """An invalid move should not push to history."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        # Try invalid move (hearts-A onto hearts-K, same color)
        g.tableau[1] = [Card("hearts", "K")]
        result = g.move_card("tableau", 0, "tableau", 1)
        assert not result
        # History should be empty since the move was rejected
        assert not g.can_undo()
