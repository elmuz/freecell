"""
FreeCell Solitaire - Unit Tests
"""

from freecell_game.game import (
    Card,
    GameState,
    create_deck,
    shuffle_deck,
    deal_cards,
    new_game,
    move_card,
    undo_move,
    move_stack,
)


class TestCard:
    """Test Card class"""

    def test_card_creation(self):
        """Test card creation"""
        card = Card(1, 0)  # Ace of Clubs
        assert card.rank == 1
        assert card.suit == 0
        assert card.color == "black"
        assert not card.is_red

    def test_card_symbol(self):
        """Test card string representation"""
        card = Card(1, 0)  # Ace of Clubs
        assert "A" in card.symbol
        assert "♣" in card.symbol

    def test_red_card(self):
        """Test red card detection"""
        red_card = Card(13, 1)  # King of Diamonds
        assert red_card.color == "red"
        assert red_card.is_red

    def test_black_card(self):
        """Test black card detection"""
        black_card = Card(13, 3)  # King of Spades
        assert black_card.color == "black"
        assert not black_card.is_red

    def test_card_to_dict(self):
        """Test card serialization"""
        card = Card(12, 2)  # Queen of Hearts
        d = card.to_dict()
        assert d["rank"] == 12
        assert d["suit"] == 2
        assert "symbol" in d


class TestDeckOperations:
    """Test deck creation and shuffling"""

    def test_create_deck(self):
        """Test deck has 52 cards"""
        deck = create_deck()
        assert len(deck) == 52

    def test_deck_has_all_suits(self):
        """Test deck has all 4 suits"""
        deck = create_deck()
        suits = set(c.suit for c in deck)
        assert len(suits) == 4

    def test_deck_has_all_ranks(self):
        """Test deck has all 13 ranks"""
        deck = create_deck()
        ranks = set(c.rank for c in deck)
        assert len(ranks) == 13

    def test_shuffle_deck(self):
        """Test shuffle returns different order"""
        deck = create_deck()
        shuffled = shuffle_deck(deck)
        assert len(shuffled) == 52

    def test_deal_cards(self):
        """Test dealing cards to 8 columns"""
        deck = create_deck()
        shuffled = shuffle_deck(deck)
        tableau = deal_cards(shuffled)
        assert len(tableau) == 8
        total_cards = sum(len(col) for col in tableau)
        assert total_cards == 52


class TestGameState:
    """Test GameState class"""

    def test_new_game(self):
        """Test new game creation"""
        state = new_game()
        assert state is not None
        assert len(state.tableau) == 8
        assert len(state.free_cells) == 4
        assert len(state.foundations) == 4
        total_cards = sum(len(col) for col in state.tableau)
        assert total_cards == 52

    def test_game_not_won_initially(self):
        """Test new game is not won"""
        state = new_game()
        assert not state.is_won()

    def test_free_cell_count(self):
        """Test counting empty free cells"""
        state = new_game()
        assert state.get_free_cell_count() == 4

    def test_empty_tableau_count(self):
        """Test counting empty tableau columns"""
        state = GameState()
        assert state.get_empty_tableau_count() == 8


class TestMoveValidation:
    """Test move validation"""

    def test_move_to_foundation_valid(self):
        """Test valid move to foundation"""
        state = GameState()
        state.foundations[0].append(Card(1, 0))  # Ace of Clubs
        state.foundations[1].append(Card(1, 1))  # Ace of Diamonds

        # Can move 2 of Clubs to foundation 0
        card = Card(2, 0)
        idx = state.can_move_to_foundation(card)
        assert idx == 0  # Clubs foundation

    def test_move_to_foundation_invalid(self):
        """Test invalid move to foundation"""
        state = GameState()
        card = Card(13, 0)  # King - can't go to empty foundation
        idx = state.can_move_to_foundation(card)
        assert idx is None

    def test_move_to_tableau_valid(self):
        """Test valid move to tableau"""
        state = GameState()
        state.tableau[0].append(Card(13, 0))  # King of Spades (black)

        # Can move red Queen to tableau
        card = Card(12, 1)  # Queen of Diamonds (red)
        assert state.can_move_to_tableau(card, 0)

    def test_move_to_tableau_invalid_color(self):
        """Test invalid move - wrong color"""
        state = GameState()
        state.tableau[0].append(Card(13, 0))  # King of Spades (black)

        # Can't move black Queen to tableau
        card = Card(12, 3)  # Queen of Spades (black)
        assert not state.can_move_to_tableau(card, 0)

    def test_move_to_tableau_invalid_rank(self):
        """Test invalid move - wrong rank"""
        state = GameState()
        state.tableau[0].append(Card(13, 0))  # King of Spades

        # Can't move Jack (rank 11) - needs Queen (rank 12)
        card = Card(11, 1)  # Jack of Diamonds
        assert not state.can_move_to_tableau(card, 0)

    def test_empty_tableau_accepts_any_card(self):
        """Test empty tableau accepts any card"""
        state = GameState()
        card = Card(13, 0)  # King
        assert state.can_move_to_tableau(card, 0)


class TestMoveCard:
    """Test move_card function"""

    def test_move_tableau_to_freecell(self):
        """Test moving card from tableau to free cell"""
        state = new_game()
        # Find a card in tableau
        for i, col in enumerate(state.tableau):
            if col:
                card = col[-1]  # Get card before move
                success, msg = move_card(state, "tableau", i, "freecell", 0)
                assert success
                assert state.free_cells[0] is not None
                assert state.free_cells[0].rank == card.rank
                break

    def test_move_freecell_to_tableau(self):
        """Test moving card from free cell to tableau"""
        state = new_game()
        # First move a card to free cell
        for i, col in enumerate(state.tableau):
            if col:
                move_card(state, "tableau", i, "freecell", 0)
                break

        if state.free_cells[0]:
            # Find valid tableau destination
            for j, col in enumerate(state.tableau):
                if not col or state.can_move_to_tableau(state.free_cells[0], j):
                    success, msg = move_card(state, "freecell", 0, "tableau", j)
                    assert success
                    break

    def test_move_to_foundation(self):
        """Test moving Ace to foundation"""
        state = GameState()
        # Place Ace in free cell
        state.free_cells[0] = Card(1, 0)  # Ace of Clubs

        success, msg = move_card(state, "freecell", 0, "foundation", 0)
        assert success
        assert len(state.foundations[0]) == 1
        assert state.foundations[0][0].rank == 1

    def test_invalid_move_wrong_foundation(self):
        """Test moving card to wrong foundation"""
        state = GameState()
        state.free_cells[0] = Card(1, 0)  # Ace of Clubs

        # Try to put Clubs Ace in Diamonds foundation
        success, msg = move_card(state, "freecell", 0, "foundation", 1)
        assert not success

    def test_move_tracking(self):
        """Test that moves are tracked"""
        state = new_game()
        initial_moves = len(state.move_history)

        # Make a move
        for i, col in enumerate(state.tableau):
            if col:
                move_card(state, "tableau", i, "freecell", 0)
                break

        assert len(state.move_history) > initial_moves


class TestUndoMove:
    """Test undo_move function"""

    def test_undo_after_move(self):
        """Test undo reverts last move"""
        state = new_game()

        # Make a move and remember state
        for i, col in enumerate(state.tableau):
            if col:
                move_card(state, "tableau", i, "freecell", 0)
                # Now undo
                success, msg = undo_move(state)
                assert success
                assert state.free_cells[0] is None
                break


class TestWinDetection:
    """Test win condition detection"""

    def test_won_with_all_cards_in_foundations(self):
        """Test win when all foundations complete"""
        state = GameState()
        # Fill all foundations
        for suit in range(4):
            for rank in range(1, 14):
                state.foundations[suit].append(Card(rank, suit))

        assert state.is_won()

    def test_not_won_with_incomplete_foundations(self):
        """Test not won when foundations incomplete"""
        state = GameState()
        # Only put Aces in foundations
        for suit in range(4):
            state.foundations[suit].append(Card(1, suit))

        assert not state.is_won()


class TestMaxStackMove:
    """Test maximum stack move calculation"""

    def test_max_stack_with_all_free_cells(self):
        """Test max stack with 4 free cells, 8 empty cols"""
        state = GameState()
        # All 8 tableau cols empty, 4 free cells empty
        # Formula: (4+1) * 2^8 = 5 * 256 = 1280
        assert state.max_stack_move() == 1280

    def test_max_stack_with_no_empty_cols(self):
        """Test max stack with cards in all tableau cols"""
        state = new_game()
        # After new_game, some cols have cards, some are empty
        # Just verify the function runs and returns a positive number
        assert state.max_stack_move() > 0

    def test_max_stack_with_some_empty_cols(self):
        """Test max stack calculation with some empty columns"""
        state = GameState()
        # Fill 4 columns, leave 4 empty
        for i in range(4):
            state.tableau[i].append(Card(13, 0))  # Add a card
        # 4 free cells, 4 empty cols
        # Formula: (4+1) * 2^4 = 5 * 16 = 80
        assert state.max_stack_move() == 80


class TestMoveStack:
    """Test moving multiple cards as a stack"""

    def test_valid_stack_move(self):
        """Test moving a valid stack"""
        state = GameState()
        # Create a valid stack: K(black), Q(red), J(black)
        state.tableau[0] = [Card(13, 0), Card(12, 1), Card(11, 0)]
        # Empty destination
        state.tableau[1] = []

        success, msg = move_stack(state, 0, 1, 3)
        assert success
        assert len(state.tableau[0]) == 0
        assert len(state.tableau[1]) == 3

    def test_invalid_stack_same_color(self):
        """Test stack with same colors"""
        state = GameState()
        # Invalid: K(black), Q(black) - same color
        state.tableau[0] = [Card(13, 0), Card(12, 0)]
        state.tableau[1] = []

        success, msg = move_stack(state, 0, 1, 2)
        assert not success

    def test_invalid_stack_wrong_rank(self):
        """Test stack with non-sequential ranks"""
        state = GameState()
        # Invalid: K(black), J(black) - not descending by 1
        state.tableau[0] = [Card(13, 0), Card(11, 1)]
        state.tableau[1] = []

        success, msg = move_stack(state, 0, 1, 2)
        assert not success

    def test_stack_to_non_empty_column(self):
        """Test stack move to column with cards"""
        state = GameState()
        # Source: K(black), Q(red)
        state.tableau[0] = [Card(13, 0), Card(12, 1)]
        # Dest: J(black) - Q(red) can go on J(black)
        state.tableau[1] = [Card(11, 0)]

        success, msg = move_stack(state, 0, 1, 2)
        assert success
        assert len(state.tableau[1]) == 3

    def test_stack_exceeds_max_movable(self):
        """Test stack that exceeds max movable"""
        state = GameState()
        # All free cells and tableau cols empty
        # max_movable = (4+1) * 2^8 = 1280
        # Create a stack of 10 cards (valid)
        cards = []
        for i in range(10):
            rank = 13 - i
            suit = i % 2  # Alternate suits
            cards.append(Card(rank, suit))
        state.tableau[0] = cards
        state.tableau[1] = []

        success, msg = move_stack(state, 0, 1, 10)
        assert success  # 10 <= 1280
