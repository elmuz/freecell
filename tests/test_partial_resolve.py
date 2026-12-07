"""
Tests for the automatic foundation cascade.

Policy: only Aces and Twos are played automatically. Every other card is the
player's call, even when the older "safe move" rule would have allowed it.
"""

from main import Card, GameState


class TestPartialResolve:
    """Test the partial_resolve() method and _is_auto_to_found() helper."""

    def _make_game(self):
        """Helper: create a fresh empty game."""
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_ace_always_auto_plays(self):
        """An exposed Ace goes home without being asked."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]

        moves = g.partial_resolve()
        assert moves == [
            {
                "source_type": "tableau",
                "source_idx": 0,
                "target_type": "foundation",
                "target_idx": 0,
            }
        ]
        assert g.foundations[0][0].rank == "A"

    def test_2_auto_plays_once_its_ace_is_home(self):
        """A Two follows its own Ace; the opposite-colour Aces do not gate it."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.tableau[0] = [Card("hearts", "2")]

        moves = g.partial_resolve()
        assert len(moves) == 1
        assert moves[0]["target_idx"] == 0
        assert [c.rank for c in g.foundations[0]] == ["A", "2"]

    def test_2_waits_without_its_own_ace(self):
        """A Two cannot go home before the Ace of its suit."""
        g = self._make_game()
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        g.tableau[0] = [Card("hearts", "2")]

        assert g.partial_resolve() == []

    def test_exposing_an_ace_then_its_two_is_a_cascade(self):
        """Moving the Ace exposes the Two underneath it, in the same pass."""
        g = self._make_game()
        # Bottom -> top: the Two is under the Ace.
        g.tableau[0] = [Card("hearts", "2"), Card("hearts", "A")]

        moves = g.partial_resolve()
        assert [m["target_idx"] for m in moves] == [0, 0]
        assert [c.rank for c in g.foundations[0]] == ["A", "2"]

    def test_3_never_auto_plays_even_when_safe(self):
        """The old safety rule allowed 3s; automatic play no longer takes them."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A"), Card("hearts", "2")]
        g.foundations[2] = [Card("clubs", "A"), Card("clubs", "2")]
        g.foundations[3] = [Card("spades", "A"), Card("spades", "2")]
        g.tableau[0] = [Card("hearts", "3")]

        assert g.partial_resolve() == []
        assert [c.rank for c in g.foundations[0]] == ["A", "2"]

    def test_high_cards_never_auto_play(self):
        """A card that is the next foundation rank but not A/2 waits for a click."""
        g = self._make_game()
        for rank in Card.RANKS[:4]:  # A, 2, 3, 4
            g.foundations[0].append(Card("hearts", rank))
        g.tableau[0] = [Card("hearts", "5")]

        assert g.partial_resolve() == []
        assert len(g.foundations[0]) == 4

    def test_non_auto_card_in_a_free_cell_stays_put(self):
        """Free cells are a source too, but the same narrow policy applies."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A"), Card("hearts", "2"), Card("hearts", "3")]
        g.free_cells[0] = Card("hearts", "4")

        assert g.partial_resolve() == []
        assert g.free_cells[0].rank == "4"

    def test_ace_in_a_free_cell_is_auto_played(self):
        """An Ace parked in a free cell goes home too."""
        g = self._make_game()
        g.free_cells[2] = Card("hearts", "A")

        moves = g.partial_resolve()
        assert moves == [
            {
                "source_type": "freecell",
                "source_idx": 2,
                "target_type": "foundation",
                "target_idx": 0,
            }
        ]
        assert g.free_cells[2] is None
        assert g.foundations[0][0].rank == "A"

    def test_all_four_suits_auto_play(self):
        """All Aces and Twos are automatic, in any suit."""
        g = self._make_game()
        for i, suit in enumerate(Card.SUITS):
            g.tableau[i] = [Card(suit, "2"), Card(suit, "A")]

        moves = g.partial_resolve()
        assert len(moves) == 8
        for i in range(4):
            assert [c.rank for c in g.foundations[i]] == ["A", "2"]

    def test_records_undo_history(self):
        """Each automatic move is recorded so one undo still works."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]

        g.partial_resolve()
        assert g.can_undo()

    def test_empty_board_has_no_automatic_moves(self):
        g = self._make_game()
        assert g.partial_resolve() == []

    def test_auto_policy_ignores_opposite_colour_aces(self):
        """Only the suit's own Ace is required, which is what makes 2s useful."""
        g = self._make_game()
        g.foundations[1] = [Card("diamonds", "A")]
        g.tableau[0] = [Card("diamonds", "2")]

        moves = g.partial_resolve()
        assert len(moves) == 1
        assert [c.rank for c in g.foundations[1]] == ["A", "2"]


class TestSafeToFound:
    """The hint policy is still broader than the automatic-play policy."""

    def _make_game(self):
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_3_is_safe_but_not_automatic(self):
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A"), Card("hearts", "2")]
        g.foundations[2] = [Card("clubs", "A"), Card("clubs", "2")]
        g.foundations[3] = [Card("spades", "A"), Card("spades", "2")]
        ranks = g._get_foundation_top_ranks()
        card = Card("hearts", "3")

        assert g._is_safe_to_found(card, ranks) is True
        assert g._is_auto_to_found(card, ranks) is False


class TestCanPartialResolve:
    """Test the can_partial_resolve() method."""

    def _make_game(self):
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_returns_true_for_an_exposed_ace(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        assert g.can_partial_resolve() is True

    def test_returns_true_for_a_two_whose_ace_is_home(self):
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.tableau[0] = [Card("hearts", "2")]
        assert g.can_partial_resolve() is True

    def test_returns_false_for_a_safe_three(self):
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A"), Card("hearts", "2")]
        g.foundations[2] = [Card("clubs", "A"), Card("clubs", "2")]
        g.foundations[3] = [Card("spades", "A"), Card("spades", "2")]
        g.tableau[0] = [Card("hearts", "3")]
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

    def test_returns_true_for_a_two_in_a_free_cell(self):
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.free_cells[2] = Card("hearts", "2")
        assert g.can_partial_resolve() is True
