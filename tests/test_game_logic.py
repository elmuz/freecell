"""
Pytest tests for FreeCell game logic.
Tests each rule defined in GameState.move_card().
"""

from main import Card, GameState

# Fixtures are in conftest.py


# ----------------------
# Rule Tests
# ----------------------


class TestRule1FreeCellToTableau:
    """Rule 1: Free cell -> tableau: card must be opposite color and 1 rank lower."""

    def test_valid_move(self, game):
        game.free_cells[0] = Card("hearts", "9")
        game.tableau[0] = [Card("clubs", "10")]
        success = game.move_card("freecell", 0, "tableau", 0)
        assert success
        assert len(game.tableau[0]) == 2
        assert game.tableau[0][-1].id == "hearts-9"
        assert game.free_cells[0] is None

    def test_invalid_same_color(self, game):
        game.free_cells[0] = Card("hearts", "9")
        game.tableau[0] = [Card("hearts", "10")]
        success = game.move_card("freecell", 0, "tableau", 0)
        assert not success

    def test_invalid_rank_not_one_less(self, game):
        game.free_cells[0] = Card("hearts", "8")
        game.tableau[0] = [Card("clubs", "10")]
        success = game.move_card("freecell", 0, "tableau", 0)
        assert not success


class TestRule2FreeCellToFoundation:
    """Rule 2: Free cell -> foundation: card must match foundation suit, next rank."""

    def test_valid_ace_to_empty_foundation(self, game):
        game.free_cells[0] = Card("hearts", "A")
        success = game.move_card("freecell", 0, "foundation", 0)
        assert success
        assert len(game.foundations[0]) == 1
        assert game.foundations[0][0].rank == "A"

    def test_valid_next_rank(self, game):
        game.foundations[0] = [Card("hearts", "A")]
        game.free_cells[0] = Card("hearts", "2")
        success = game.move_card("freecell", 0, "foundation", 0)
        assert success
        assert game.foundations[0][-1].rank == "2"

    def test_invalid_wrong_suit(self, game):
        game.foundations[0] = [Card("hearts", "A")]
        game.free_cells[0] = Card("diamonds", "2")
        success = game.move_card("freecell", 0, "foundation", 0)
        assert not success

    def test_invalid_rank_not_next(self, game):
        game.foundations[0] = [Card("hearts", "A")]
        game.free_cells[0] = Card("hearts", "3")
        success = game.move_card("freecell", 0, "foundation", 0)
        assert not success


class TestRule3FreeCellToFreeCell:
    """Rule 3: Free cell -> free cell: not allowed (target must be empty)."""

    def test_valid_empty_target(self, game):
        game.free_cells[0] = Card("hearts", "A")
        success = game.move_card("freecell", 0, "freecell", 1)
        assert success
        assert game.free_cells[1].id == "hearts-A"

    def test_invalid_occupied_target(self, game):
        game.free_cells[0] = Card("hearts", "A")
        game.free_cells[1] = Card("diamonds", "K")
        success = game.move_card("freecell", 0, "freecell", 1)
        assert not success


class TestRule4TableauToFreeCell:
    """Rule 4: Tableau -> free cell: target must be empty."""

    def test_valid_move(self, game):
        game.tableau[0] = [Card("hearts", "A")]
        success = game.move_card("tableau", 0, "freecell", 0)
        assert success
        assert game.free_cells[0].id == "hearts-A"
        assert len(game.tableau[0]) == 0

    def test_invalid_occupied_target(self, game):
        game.tableau[0] = [Card("hearts", "A")]
        game.free_cells[0] = Card("diamonds", "K")
        success = game.move_card("tableau", 0, "freecell", 0)
        assert not success


class TestRule5TableauToTableau:
    """Rule 5: Tableau -> tableau: top card must be opposite color and 1 rank lower."""

    def test_valid_single_card(self, game):
        game.tableau[0] = [Card("clubs", "10")]
        game.tableau[1] = [Card("hearts", "9")]
        success = game.move_card("tableau", 1, "tableau", 0)
        assert success
        assert len(game.tableau[0]) == 2
        assert game.tableau[0][-1].id == "hearts-9"

    def test_valid_stack_move(self, game):
        game.tableau[0] = [
            Card("clubs", "10"),
            Card("hearts", "9"),
            Card("spades", "8"),
        ]
        game.tableau[1] = [Card("diamonds", "9")]
        success = game.move_card("tableau", 0, "tableau", 1, num_cards=1)
        assert success

    def test_invalid_same_color(self, game):
        game.tableau[0] = [Card("hearts", "9")]
        game.tableau[1] = [Card("diamonds", "8")]
        success = game.move_card("tableau", 0, "tableau", 1)
        assert not success

    def test_invalid_rank(self, game):
        game.tableau[0] = [Card("clubs", "10")]
        game.tableau[1] = [Card("hearts", "8")]
        success = game.move_card("tableau", 0, "tableau", 1)
        assert not success

    def test_empty_target_column(self, game):
        game.tableau[0] = [Card("clubs", "10")]
        success = game.move_card("tableau", 0, "tableau", 1)
        assert success

    def test_stack_move_valid(self, game):
        """Test stack [8♣, 7♥] (top=7♥) onto 9♦: valid (8==9-1, ♣ opposite ♦)."""
        game.tableau[0] = [
            Card("clubs", "8"),
            Card("hearts", "7"),
        ]  # Stack of 2, top=7♥
        game.tableau[1] = [Card("diamonds", "9")]  # Target: 9♦
        game.free_cells = [
            None,
            Card("diamonds", "A"),
            Card("diamonds", "2"),
            Card("diamonds", "3"),
        ]  # 1 free cell
        success = game.move_card("tableau", 0, "tableau", 1, num_cards=2)
        assert success

    def test_stack_consistency_valid_sequence(self, game):
        """Stack [10♣, 9♥, 8♠] (top=8♠) is valid: alternating colors, descending ranks."""
        game.tableau[0] = [
            Card("clubs", "10"),
            Card("hearts", "9"),
            Card("spades", "8"),
        ]  # 10♣ (bottom), 9♥, 8♠ (top)
        game.tableau[1] = [Card("diamonds", "J")]  # Target: J♦, bottom of stack (10♣) is opposite color and 10 == J-1
        # Stack sequence: 10♣ (black) →9♥ (red) →8♠ (black): alternating colors, ranks 10→9→8: descending
        game.free_cells = [None, None, None, None]  # 4 free cells, max stack (4+1)*2^0=5, so 3 cards is okay
        success = game.move_card("tableau", 0, "tableau", 1, num_cards=3)
        assert success
        assert len(game.tableau[1]) == 4  # original J♦ + 3 cards
        assert game.tableau[1][-1].id == "spades-8"  # top of stack is 8♠

    def test_stack_consistency_invalid_same_color(self, game):
        """Stack with consecutive same color cards is rejected."""
        game.tableau[0] = [
            Card("clubs", "10"),
            Card("clubs", "9"),  # same color as 10♣
            Card("spades", "8"),
        ]
        game.tableau[1] = [Card("diamonds", "J")]  # Target: J♦, 10♣ is opposite color, 10 == J-1
        success = game.move_card("tableau", 0, "tableau", 1, num_cards=3)
        assert not success  # 10♣ and 9♣ are same color

    def test_stack_consistency_invalid_rank(self, game):
        """Stack with non-descending rank is rejected."""
        game.tableau[0] = [
            Card("clubs", "10"),
            Card("hearts", "8"),  # rank 8 is not 9 (should be 9 to follow 10)
            Card("spades", "7"),
        ]
        game.tableau[1] = [Card("diamonds", "J")]  # Target: J♦, 10♣ is opposite, 10 == J-1
        success = game.move_card("tableau", 0, "tableau", 1, num_cards=3)
        assert not success  # 10♣ and 8♥ have rank difference >1


class TestRule6TableauToFoundation:
    """Rule 6: Tableau -> foundation: top card must match suit, next rank."""

    def test_valid_ace_to_empty(self, game):
        game.tableau[0] = [Card("hearts", "A")]
        success = game.move_card("tableau", 0, "foundation", 0)
        assert success
        assert game.foundations[0][-1].rank == "A"

    def test_valid_next_rank(self, game):
        game.foundations[0] = [Card("hearts", "A")]
        game.tableau[0] = [Card("hearts", "2")]
        success = game.move_card("tableau", 0, "foundation", 0)
        assert success


class TestRule7NoPullFromFoundations:
    """Rule 7+8: Cards cannot be pulled back from foundations.

    This is a core FreeCell rule — once a card is placed on a
    foundation, it must stay there.  Moves from foundations to
    tableau or free cells are always invalid.
    """

    def test_no_move_from_foundation_to_tableau(self, game):
        game.foundations[0] = [Card("hearts", "A"), Card("hearts", "2")]
        game.tableau[0] = [Card("clubs", "3")]
        success = game.move_card("foundation", 0, "tableau", 0)
        assert not success

    def test_no_move_from_foundation_to_freecell(self, game):
        game.foundations[0] = [Card("hearts", "A"), Card("hearts", "2")]
        success = game.move_card("foundation", 0, "freecell", 0)
        assert not success

    def test_no_move_from_foundation_to_foundation(self, game):
        game.foundations[0] = [Card("hearts", "A"), Card("hearts", "2")]
        success = game.move_card("foundation", 0, "foundation", 1)
        assert not success


class TestRule9InvalidSources:
    """Rule 9: Cannot move from empty source or to invalid target."""

    def test_empty_freecell_source(self, game):
        success = game.move_card("freecell", 0, "tableau", 0)
        assert not success

    def test_empty_tableau_source(self, game):
        success = game.move_card("tableau", 0, "freecell", 0)
        assert not success

    def test_invalid_source_type(self, game):
        success = game.move_card("invalid", 0, "tableau", 0)
        assert not success

    def test_invalid_target_type(self, game):
        game.free_cells[0] = Card("hearts", "A")
        success = game.move_card("freecell", 0, "invalid", 0)
        assert not success


class TestDeal:
    def test_deal_creates_52_cards(self, game):
        game.deal()
        total_cards = sum(len(col) for col in game.tableau)
        assert total_cards == 52

    def test_deal_distributes_correctly(self, game):
        game.deal()
        for i in range(4):
            assert len(game.tableau[i]) == 7
        for i in range(4, 8):
            assert len(game.tableau[i]) == 6


class TestSelection:
    """Test selection tracking methods in GameState."""

    def setup_method(self):
        """Setup fresh game state for selection tests."""
        self.game = GameState()
        self.game.free_cells = [None, None, None, None]
        self.game.foundations = [[], [], [], []]
        self.game.tableau = [[], [], [], [], [], [], [], []]
        # Deal a game
        self.game.deal()

    def test_initial_selection_empty(self):
        """Selection set should be empty after initialization."""
        assert self.game.active_selection == set()

    def test_select_single_card(self):
        """Test selecting a single card (exclusive mode)."""
        # Find first card in tableau
        for col in self.game.tableau:
            if col:
                card_id = col[0].id
                self.game.select_card(card_id)
                assert len(self.game.active_selection) == 1, "Single card selected"
                assert card_id in self.game.active_selection
                break

    def test_select_single_card_exclusive(self):
        """Selecting a card clears all previous selections."""
        # Select two different cards
        card1 = None
        card2 = None
        for col in self.game.tableau[:4]:
            if col:
                card1 = col[0].id
                self.game.select_card(card1)
        for col in self.game.tableau[4:]:
            if col:
                card2 = col[0].id
                self.game.select_card(card2)

        assert len(self.game.active_selection) == 1, "Exclusive mode: only last card selected"

    def test_select_stack(self):
        """Test selecting a stack from tableau column."""
        # Find a column with 7 cards (standard deal)
        for i, col in enumerate(self.game.tableau):
            if len(col) >= 7:
                # Select from index 0 (one from bottom) to top
                self.game.select_stack(i, 0)
                assert len(self.game.active_selection) == 7, f"Stack of 7 selected from col {i}, card {col[0].id}"
                # Verify the correct cards are selected
                expected = set([col[0].id, col[1].id, col[2].id, col[3].id, col[4].id, col[5].id, col[6].id])
                assert self.game.active_selection == expected
                return  # Found one, exit

        raise AssertionError("No column with 7+ cards found in deal")

    def test_select_stack_partial(self):
        """Test selecting a stack from middle of column."""
        # Find a column with 7 cards, select from index 1 (second from bottom)
        for i, col in enumerate(self.game.tableau):
            if len(col) >= 7:
                # Select from index 1 (second from bottom) to top
                self.game.select_stack(i, 1)
                assert len(self.game.active_selection) == 6, f"Stack of 6 selected from col {i}"
                # Verify the correct cards are selected
                expected = set([col[1].id, col[2].id, col[3].id, col[4].id, col[5].id, col[6].id])
                assert self.game.active_selection == expected
                return  # Found one, exit

        raise AssertionError("No column with 7+ cards found in deal")

    def test_select_invalid_index(self):
        """select_stack returns False for invalid index."""
        for i, col in enumerate(self.game.tableau):
            if len(col) >= 2:
                result = self.game.select_stack(i, 10)
                assert not result, "select_stack should return False for out-of-range index"
                break

    def test_clear_selection(self):
        """Test clearing all selections."""
        # Select cards
        for i, col in enumerate(self.game.tableau):
            if col:
                self.game.select_stack(i, 0)
        # Clear
        self.game.clear_selection()
        assert len(self.game.active_selection) == 0, "All selections cleared"

    def test_pytest_selection_in_serialized_state(self):
        """Selection should be included in get_state()."""
        card = None
        for col in self.game.tableau:
            if col:
                card = col[0].id
                break

        # Select a card
        assert card is not None, "Expected at least one card in tableau"
        self.game.select_card(card)
        state = self.game.get_state()

        assert "activeSelection" in state, f"Unexpected keys: {list(state.keys())}"
        assert card in state["activeSelection"]

    def test_is_selected_method(self):
        """Test is_selected() method."""
        # Find first card
        for col in self.game.tableau:
            if col:
                card_id = col[0].id
                self.game.select_card(card_id)

                # Check selected
                assert self.game.is_selected(card_id)

                # Check unselected
                other_card = None
                for col2 in self.game.tableau:
                    if col2 and col2[0].id != card_id:
                        other_card = col2[0].id
                        break

                if other_card:
                    assert not self.game.is_selected(other_card)
                break

    def test_not_win_with_empty_foundations(self, game):
        assert not game.is_win()

    def test_win_with_complete_foundations(self, game):
        for i, suit in enumerate(["hearts", "diamonds", "clubs", "spades"]):
            for rank in [
                "A",
                "2",
                "3",
                "4",
                "5",
                "6",
                "7",
                "8",
                "9",
                "10",
                "J",
                "Q",
                "K",
            ]:
                game.foundations[i].append(Card(suit, rank))
        assert game.is_win()


class TestReset:
    """Test the reset() method."""

    def test_reset_with_history_restores_initial_state(self, game):
        """Reset after making a move should restore the initial dealt state."""
        game.deal()
        # Snapshot state after deal
        state_after_deal = game._snapshot()
        # Make a move
        game.move_card("tableau", 0, "freecell", 0)
        assert game.can_undo()
        # Reset
        result = game.reset()
        assert result is True
        assert not game.can_undo()
        assert not game.can_redo()
        # Verify state matches original deal
        assert game.free_cells == state_after_deal["free_cells"]

    def test_reset_without_history_returns_false(self, game):
        """Reset on a game with no history should return False."""
        result = game.reset()
        assert result is False


class TestFoundationTopRanks:
    """Test the _get_foundation_top_ranks() helper."""

    def test_all_empty_returns_minus_one(self, game):
        """When foundations are empty, all ranks should be -1."""
        ranks = game._get_foundation_top_ranks()
        assert ranks == {"hearts": -1, "diamonds": -1, "clubs": -1, "spades": -1}

    def test_partial_foundations(self, game):
        """Returns correct rank indices for partially filled foundations."""
        game.foundations[0] = [Card("hearts", "A"), Card("hearts", "2"), Card("hearts", "3")]
        game.foundations[1] = [Card("diamonds", "A")]
        game.foundations[2] = []
        game.foundations[3] = [Card("spades", "A"), Card("spades", "2")]
        ranks = game._get_foundation_top_ranks()
        assert ranks["hearts"] == 2  # 3 = index 2
        assert ranks["diamonds"] == 0  # A = index 0
        assert ranks["clubs"] == -1  # empty
        assert ranks["spades"] == 1  # 2 = index 1


class TestDummyResolve:
    """Test the can_dummy_resolve() and dummy_resolve() methods."""

    def _make_game(self):
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    def test_can_dummy_resolve_false_when_stuck(self, game):
        """A normal deal cannot be fully dummy-resolved."""
        game.deal()
        result = game.can_dummy_resolve()
        assert result is False

    def test_can_dummy_resolve_true_when_all_on_foundations(self, game):
        """A won game (all cards on foundations) passes dummy resolve."""
        game.deal()
        # Put all cards on foundations
        for i, suit in enumerate(["hearts", "diamonds", "clubs", "spades"]):
            for rank in ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]:
                game.foundations[i].append(Card(suit, rank))
        game.tableau = [[], [], [], [], [], [], [], []]
        game.free_cells = [None, None, None, None]
        assert game.can_dummy_resolve() is True

    def test_dummy_resolve_on_won_game_returns_empty(self, game):
        """Dummy resolve on a won game returns no moves."""
        for i, suit in enumerate(["hearts", "diamonds", "clubs", "spades"]):
            for rank in ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]:
                game.foundations[i].append(Card(suit, rank))
        moves = game.dummy_resolve()
        assert moves == []

    def test_dummy_resolve_moves_ace_from_free_cell(self, game):
        """Dummy resolve moves an Ace from a free cell to its foundation."""
        game.free_cells[0] = Card("hearts", "A")
        moves = game.dummy_resolve()
        assert len(moves) == 1
        assert moves[0]["source_type"] == "freecell"
        assert moves[0]["source_idx"] == 0
        assert moves[0]["target_type"] == "foundation"
        assert moves[0]["target_idx"] == 0


class TestClearSelectionOnMove:
    """Test the clear_selection_on_move() method."""

    def test_clears_specified_cards(self, game):
        """clear_selection_on_move removes specific card IDs from selection."""
        game.active_selection = {"hearts-A", "spades-K", "diamonds-5"}
        game.clear_selection_on_move(["hearts-A", "diamonds-5"])
        assert game.active_selection == {"spades-K"}

    def test_unknown_card_does_not_error(self, game):
        """Clearing a card that isn't selected should not error."""
        game.active_selection = {"hearts-A"}
        game.clear_selection_on_move(["spades-K"])
        assert game.active_selection == {"hearts-A"}
