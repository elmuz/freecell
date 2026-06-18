"""
Tests for solvability detection.
Tests deadlock detection, buried cards, and blocked cards heuristics.
"""

from main import Card, GameState


class TestSolvabilityStatus:
    """Test the solvability_status() method."""

    def _make_game(self):
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_won_game(self):
        """A won game should report solvable=yes."""
        g = self._make_game()
        for i, suit in enumerate(Card.SUITS):
            for rank in Card.RANKS:
                g.foundations[i].append(Card(suit, rank))
        status = g.solvability_status()
        assert status["solvable"] == "yes"
        assert status["deadlocked"] is False

    def test_empty_board_is_deadlocked(self):
        """An empty board with no available moves is deadlocked."""
        g = self._make_game()
        status = g.solvability_status()
        assert status["deadlocked"] is True
        assert status["noLegalMoves"] is True
        assert status["solvable"] == "no"

    def test_immediate_deadlock_no_moves(self):
        """Position where no card can move at all."""
        g = self._make_game()
        # Put a single card that can't go anywhere
        g.tableau[0] = [Card("hearts", "5")]
        # No free cells can help (no empty tableau to move to, no foundation)
        # Actually, the card CAN go to empty tableau columns. Let me set up
        # a true deadlock: all tableau columns have incompatible cards.
        g.tableau[0] = [Card("hearts", "5")]
        for i in range(1, 8):
            g.tableau[i] = [Card("hearts", "6")]  # 5♥ can't go on 6♥ (same color)
        # Free cells are available, so 5♥ can go there. Fill them.
        g.free_cells = [Card("spades", "K"), Card("clubs", "K"), Card("diamonds", "K"), Card("spades", "Q")]
        # Now: 5♥ can't go on any 6♥ (same color), free cells full,
        # foundations empty but 5♥ is not an ace
        status = g.solvability_status()
        assert status["deadlocked"] is True
        assert status["noLegalMoves"] is True
        assert status["solvable"] == "no"

    def test_buried_cards_detected(self):
        """A lower card of same suit buried under a higher card is detected.
        Requires all foundations to have at least an ace (heuristic gate)."""
        g = self._make_game()
        # All foundations must have at least an ace for buried-card check to activate
        for i, suit in enumerate(Card.SUITS):
            g.foundations[i] = [Card(suit, "A")]
        # 5♥ on top of A♥ in a column, and 5♥ can't move (no 4 of any suit on tableau)
        g.tableau[0] = [Card("hearts", "A"), Card("hearts", "5")]
        g.free_cells = [Card("spades", "K"), Card("diamonds", "K"), Card("clubs", "K"), Card("spades", "Q")]
        # Fill other columns with cards that block 5♥ from moving
        g.tableau[1] = [Card("diamonds", "3")]
        for i in range(2, 8):
            g.tableau[i] = [Card("clubs", "4")]

        status = g.solvability_status()
        assert status["hasBuriedCards"] is True
        assert "hearts-A" in status["buriedCards"]

    def test_no_buried_cards_on_clean_column(self):
        """A column with alternating colors, no same-suit issues."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5"), Card("clubs", "4"), Card("spades", "3")]
        for i in range(1, 8):
            g.tableau[i] = [Card("diamonds", "K")]

        status = g.solvability_status()
        # The 5♣ is at bottom, 4♣ on top — but different suits so no burial
        assert status["hasBuriedCards"] is False

    def test_blocked_cards_with_no_resources(self):
        """More blocked cards than available free cells + empty columns."""
        g = self._make_game()
        g.free_cells = [Card("hearts", "K"), Card("diamonds", "K"), Card("clubs", "K"), Card("spades", "K")]
        # Each tableau column has a card that can't move anywhere
        # (next card is same color on each column)
        g.tableau[0] = [Card("hearts", "5")]
        g.tableau[1] = [Card("diamonds", "6")]
        g.tableau[2] = [Card("clubs", "5")]
        g.tableau[3] = [Card("spades", "6")]
        g.tableau[4] = [Card("hearts", "7")]
        g.tableau[5] = [Card("diamonds", "8")]
        g.tableau[6] = [Card("clubs", "7")]
        g.tableau[7] = [Card("spades", "8")]

        status = g.solvability_status()
        # Many cards can't move to foundation (not aces) and can't go to empty cols
        assert status["blockedCount"] > 0
        assert status["freeCellsAvailable"] == 0
        assert status["emptyColumns"] == 0

    def test_partial_resolve_available_means_likely_solvable(self):
        """If partial resolve can make moves, game is likely solvable."""
        g = self._make_game()
        g.foundations[0] = [Card("hearts", "A")]
        g.foundations[2] = [Card("clubs", "A")]
        g.foundations[3] = [Card("spades", "A")]
        g.tableau[0] = [Card("hearts", "2")]

        status = g.solvability_status()
        assert status["solvable"] == "likely_yes"

    def test_unknown_when_no_obvious_issues(self):
        """Normal mid-game position should be 'unknown' or 'likely_yes'."""
        g = self._make_game()
        g.deal()
        status = g.solvability_status()
        # A dealt game should never be deadlocked
        assert status["deadlocked"] is False
        assert status["noLegalMoves"] is False

    def test_free_cells_counted_correctly(self):
        """freeCellsAvailable should reflect actual empty slots."""
        g = self._make_game()
        g.free_cells = [Card("hearts", "A"), None, Card("spades", "K"), None]
        g.tableau[0] = [Card("diamonds", "3")]
        for i in range(1, 8):
            g.tableau[i] = [Card("clubs", "5")]

        status = g.solvability_status()
        assert status["freeCellsAvailable"] == 2

    def test_empty_columns_counted_correctly(self):
        """emptyColumns should reflect actual empty tableau columns."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]
        g.tableau[1] = [Card("clubs", "3")]
        # columns 2-7 are empty

        status = g.solvability_status()
        assert status["emptyColumns"] == 6


class TestHasAnyLegalMove:
    """Test the _has_any_legal_move() helper."""

    def _make_game(self):
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_ace_can_move_to_foundation(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        assert g._has_any_legal_move() is True

    def test_card_can_move_to_empty_tableau(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]
        # columns 1-7 are empty → card can move there
        assert g._has_any_legal_move() is True

    def test_tableau_card_can_move_to_free_cell(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]
        # empty free cells available
        assert g._has_any_legal_move() is True

    def test_no_moves_when_everything_blocked(self):
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]
        for i in range(1, 8):
            g.tableau[i] = [Card("hearts", "6")]  # same color, can't place
        g.free_cells = [Card("spades", "K"), Card("clubs", "K"), Card("diamonds", "K"), Card("spades", "Q")]
        # 5♥ can't go on any 6♥ (same color), free cells full,
        # foundation needs ace first
        assert g._has_any_legal_move() is False


class TestFindBuriedCards:
    """Test the _find_buried_cards() helper."""

    def _make_game(self):
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_same_suit_higher_on_lower(self):
        """5♥ on top of A♥ buries A♥ (with all foundations having aces)."""
        g = self._make_game()
        for i, suit in enumerate(Card.SUITS):
            g.foundations[i] = [Card(suit, "A")]
        g.tableau[0] = [Card("hearts", "A"), Card("hearts", "5")]
        g.free_cells = [Card("spades", "K"), Card("diamonds", "K"), Card("clubs", "K"), Card("spades", "Q")]
        g.tableau[1] = [Card("diamonds", "3")]
        for i in range(2, 8):
            g.tableau[i] = [Card("clubs", "4")]
        buried = g._find_buried_cards()
        assert "hearts-A" in buried

    def test_different_suits_not_buried(self):
        """5♣ on A♥ is fine — different suits."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A"), Card("clubs", "5")]
        buried = g._find_buried_cards()
        assert len(buried) == 0

    def test_multiple_buried(self):
        """Multiple buried cards in one column (with all foundations having aces)."""
        g = self._make_game()
        for i, suit in enumerate(Card.SUITS):
            g.foundations[i] = [Card(suit, "A")]
        g.tableau[0] = [Card("hearts", "2"), Card("hearts", "5"), Card("hearts", "K")]
        g.free_cells = [Card("spades", "Q"), Card("diamonds", "Q"), Card("clubs", "Q"), Card("spades", "J")]
        g.tableau[1] = [Card("diamonds", "3")]
        for i in range(2, 8):
            g.tableau[i] = [Card("clubs", "4")]
        buried = g._find_buried_cards()
        assert "hearts-2" in buried
        assert "hearts-5" in buried

    def test_single_card_not_buried(self):
        """A single card in a column has nothing buried."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]
        buried = g._find_buried_cards()
        assert len(buried) == 0


class TestCountBlockedCards:
    """Test the _count_blocked_cards() helper."""

    def _make_game(self):
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_all_cards_blocked(self):
        """Cards that can't go to foundation and can't go to any tableau."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "7")]
        g.tableau[1] = [Card("hearts", "8")]
        # Fill remaining columns with same-color cards so 7♥/8♥ can't move
        g.tableau[2] = [Card("diamonds", "9")]
        g.tableau[3] = [Card("diamonds", "10")]
        g.tableau[4] = [Card("hearts", "J")]
        g.tableau[5] = [Card("diamonds", "Q")]
        g.tableau[6] = [Card("hearts", "K")]
        g.tableau[7] = [Card("diamonds", "A")]
        # 7♥ can't go on any column (same color on hearts cols, wrong rank on diamonds)
        # 8♥ same situation
        # neither is an ace, so can't go to foundation
        # Free cells are empty so tableau cards can't escape there
        count = g._count_blocked_cards()
        # All cards except A♦ are blocked (can't go to foundation, can't go to tableau)
        # A♦ can go to foundation, so it's not blocked
        assert count == 7

    def test_unblocked_card_can_reach_foundation(self):
        """An ace is never blocked (can always go to foundation)."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]
        count = g._count_blocked_cards()
        assert count == 0

    def test_empty_board_no_blocked(self):
        g = self._make_game()
        count = g._count_blocked_cards()
        assert count == 0
