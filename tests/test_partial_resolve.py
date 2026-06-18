"""
Tests for partial auto-solve functionality.
Tests the safety rule: a card can be moved to its foundation if both
opposite-color cards of the previous rank are already on foundations.
"""

from main import Card, GameState


class TestPartialResolve:
    """Test the partial_resolve() method and _is_safe_to_found() helper."""

    def _make_game(self):
        """Helper: create a fresh empty game."""
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_move_2h_when_both_black_aces_on_foundations(self):
        """2♥ can move if A♥ is on hearts foundation AND both A♣, A♠ are on theirs."""
        g = self._make_game()
        # Set up: A♥ on hearts foundation, both black aces on theirs
        g.foundations[0] = [Card("hearts", "A")]  # hearts foundation: A♥
        g.foundations[2] = [Card("clubs", "A")]  # clubs foundation: A♣
        g.foundations[3] = [Card("spades", "A")]  # spades foundation: A♠
        g.tableau[0] = [Card("hearts", "2")]  # 2♥ available in tableau

        moves = g.partial_resolve()
        assert len(moves) == 1
        assert moves[0] == {
            "source_type": "tableau",
            "source_idx": 0,
            "target_type": "foundation",
            "target_idx": 0,
        }
        assert len(g.foundations[0]) == 2  # A♥ + 2♥

    def test_cannot_move_2h_without_both_black_aces(self):
        """2♥ cannot move if only one black ace is on foundations."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[2] = [Card("clubs", "A")]  # only A♣, not A♠
        g.tableau[0] = [Card("hearts", "2")]

        moves = g.partial_resolve()
        assert len(moves) == 0

    def test_cannot_move_2h_without_same_suit_ace(self):
        """2♥ cannot move if A♥ is not on the foundation."""
        g = self._make_game()
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        # hearts foundation is empty, so A♥ is not there
        g.tableau[0] = [Card("hearts", "2")]

        moves = g.partial_resolve()
        assert len(moves) == 0

    def test_chain_reaction(self):
        """Moving 2♥ exposes 3♥, which can then also move in the same pass."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[2] = [Card("clubs", "A"), Card("clubs", "2")]
        g.foundations[3] = [Card("spades", "A"), Card("spades", "2")]
        # Only 2♥ is on top; another card is below it
        g.tableau[0] = [Card("diamonds", "5"), Card("hearts", "3"), Card("hearts", "2")]

        moves = g.partial_resolve()
        # 2♥ first (it's on top, safe because both black aces on foundations)
        # Then 3♥ becomes top and is safe (hearts has A+2, both black 2s on foundations)
        assert len(moves) == 2
        assert moves[0]["source_type"] == "tableau"
        assert moves[0]["target_idx"] == 0  # hearts foundation
        assert moves[1]["source_type"] == "tableau"
        assert moves[1]["target_idx"] == 0  # hearts foundation

    def test_free_cell_card_can_be_moved(self):
        """A card in a free cell can be safely moved."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        g.free_cells[0] = Card("hearts", "2")

        moves = g.partial_resolve()
        assert len(moves) == 1
        assert moves[0] == {
            "source_type": "freecell",
            "source_idx": 0,
            "target_type": "foundation",
            "target_idx": 0,
        }

    def test_ace_always_safe(self):
        """Aces can always be moved (no safety check needed)."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]

        moves = g.partial_resolve()
        assert len(moves) == 1
        assert g.foundations[0][0].rank == "A"

    def test_2_requires_opposite_color_aces(self):
        """2♥ needs both black aces on foundations, not just A♥."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        # No black aces on foundations — 2 is NOT safe
        g.tableau[0] = [Card("hearts", "2")]

        moves = g.partial_resolve()
        assert len(moves) == 0

    def test_2_safe_with_all_aces(self):
        """2♥ is safe when A♥ and both black aces are on foundations."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        g.tableau[0] = [Card("hearts", "2")]

        moves = g.partial_resolve()
        assert len(moves) == 1

    def test_3h_requires_both_black_2s(self):
        """3♥ requires A♥ on foundation AND both black 2s (2♣, 2♠) on theirs."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A"), Card("hearts", "2")]
        g.foundations[2] = [Card("clubs", "A"), Card("clubs", "2")]
        g.foundations[3] = [Card("spades", "A"), Card("spades", "2")]
        g.tableau[0] = [Card("hearts", "3")]

        moves = g.partial_resolve()
        assert len(moves) == 1
        assert moves[0]["target_idx"] == 0  # hearts

    def test_3h_blocked_without_both_black_2s(self):
        """3♥ cannot move if only one black 2 is on foundation."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A"), Card("hearts", "2")]
        g.foundations[2] = [Card("clubs", "A"), Card("clubs", "2")]
        # No 2♠ on spades foundation
        g.tableau[0] = [Card("hearts", "3")]

        moves = g.partial_resolve()
        assert len(moves) == 0

    def test_all_four_suits_work(self):
        """All four suits can be partially resolved."""
        g = self._make_game()
        # Put all aces on foundations
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[1] = [Card("diamonds", "A")]
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        # All 2s available — 2s are always safe (rank_idx=1)
        g.tableau[0] = [Card("hearts", "2")]
        g.tableau[1] = [Card("diamonds", "2")]
        g.tableau[2] = [Card("clubs", "2")]
        g.tableau[3] = [Card("spades", "2")]

        moves = g.partial_resolve()
        assert len(moves) == 4
        # All foundations should have 2 cards now
        for i in range(4):
            assert len(g.foundations[i]) == 2

    def test_partial_solve_does_not_complete_game(self):
        """Partial solve stops when no more safe moves exist."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        g.tableau[0] = [Card("hearts", "2")]
        # Many other cards remain
        g.tableau[1] = [Card("diamonds", "K"), Card("clubs", "Q")]

        moves = g.partial_resolve()
        assert len(moves) == 1  # only 2♥
        assert not g.is_win()

    def test_partial_solve_can_complete_game(self):
        """If all remaining moves are safe, partial solve completes the game."""
        g = self._make_game()
        # Fill each foundation up through queen (ranks A-Q, indices 0-11)
        for suit_idx, suit in enumerate(Card.SUITS):
            for rank in Card.RANKS[:12]:  # A through Q
                g.foundations[suit_idx].append(Card(suit, rank))
        # All four kings available
        g.tableau[0] = [Card("hearts", "K")]
        g.tableau[1] = [Card("diamonds", "K")]
        g.tableau[2] = [Card("clubs", "K")]
        g.tableau[3] = [Card("spades", "K")]

        moves = g.partial_resolve()
        assert len(moves) == 4
        assert g.is_win()

    def test_no_moves_available(self):
        """Returns empty list when nothing can be safely moved."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]
        g.tableau[1] = [Card("spades", "K")]

        moves = g.partial_resolve()
        assert moves == []

    def test_records_undo_history(self):
        """Each partial solve move is recorded in undo history."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        g.tableau[0] = [Card("hearts", "2")]
        g.tableau[1] = [Card("hearts", "3")]
        # 3 is NOT safe (black 2s not on foundations), so only 2♥ moves
        g.partial_resolve()
        assert g.can_undo()

    def test_empty_game_no_moves(self):
        """An empty board produces no moves."""
        g = self._make_game()
        moves = g.partial_resolve()
        assert moves == []

    def test_partial_solve_with_red_2_only_black_aces_needed(self):
        """Red 2s (hearts, diamonds) need both black aces."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[1] = [Card("diamonds", "A")]
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        g.tableau[0] = [Card("hearts", "2")]
        g.tableau[1] = [Card("diamonds", "2")]

        moves = g.partial_resolve()
        assert len(moves) == 2  # both red 2s can move

    def test_partial_solve_black_2s_need_red_aces(self):
        """Black 2s (clubs, spades) need both red aces."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[1] = [Card("diamonds", "A")]
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        g.tableau[0] = [Card("clubs", "2")]
        g.tableau[1] = [Card("spades", "2")]

        moves = g.partial_resolve()
        assert len(moves) == 2  # both black 2s can move


class TestCanPartialResolve:
    """Test the can_partial_resolve() method."""

    def _make_game(self):
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_returns_true_when_card_can_move(self):
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        g.tableau[0] = [Card("hearts", "2")]
        assert g.can_partial_resolve() is True

    def test_returns_false_when_no_cards_can_move(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]
        assert g.can_partial_resolve() is False

    def test_returns_false_when_won(self):
        g = self._make_game()
        for i, suit in enumerate(Card.SUITS):
            for rank in Card.RANKS:
                g.foundations[i].append(Card(suit, rank))
        assert g.is_win()
        assert g.can_partial_resolve() is False

    def test_returns_false_on_empty_board(self):
        g = self._make_game()
        assert g.can_partial_resolve() is False

    def test_returns_true_for_free_cell_card(self):
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        g.free_cells[2] = Card("hearts", "2")
        assert g.can_partial_resolve() is True
