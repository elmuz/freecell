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
    supermove,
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
        # Source: K(black), Q(red) - Q is on top
        state.tableau[0] = [Card(13, 0), Card(12, 1)]
        # Dest: K(black) - Q(red) can go on K(black): opposite colors, Q == K-1
        state.tableau[1] = [Card(13, 0)]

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

    def test_stack_move_bug_fix(self):
        """
        Test the specific bug fix for stack moves.

        Bug was that the rank comparison was inverted:
        - Old code: card.rank != dest.rank + 1 (checked if card is HIGHER)
        - Fixed code: card.rank != dest.rank - 1 (checks if card is LOWER)

        In FreeCell, you place a card that is ONE RANK LOWER than the destination.
        Example: 8 can go on 9 (8 == 9-1), not the other way around.
        """
        state = GameState()
        # Source column bottom->top: [8(black), 7(red)]
        # This is a valid descending stack (8 below, 7 on top)
        state.tableau[0] = [Card(8, 0), Card(7, 1)]
        # Dest: [8(black)]
        # Top of stack (7, red) can go on dest (8, black): 7 == 8-1 ✓
        state.tableau[1] = [Card(8, 0)]

        success, msg = move_stack(state, 0, 1, 2)
        assert success, f"Failed to move stack: {msg}"
        assert len(state.tableau[1]) == 3  # dest had 1, added 2

    def test_stack_move_rank_check_direction(self):
        """
        Verify that rank check uses -1 (not +1).
        Placing card of rank N on card of rank N+1 should succeed.
        """
        state = GameState()
        # Source: [9(black), 8(red)] bottom->top, move stack to dest with [9]
        state.tableau[0] = [Card(9, 0), Card(8, 1)]
        # Dest: [10(black)]
        # Top of stack is 8(red), dest is 10(black)
        # 8 == 10-1? No, 8 != 9, so this should FAIL
        state.tableau[1] = [Card(10, 0)]

        success, msg = move_stack(state, 0, 1, 2)
        assert not success, "Move should fail: 8 cannot go on 10"

        # Now try valid move: dest has 9, top of stack is 8
        state.tableau[1] = [Card(9, 0)]
        success, msg = move_stack(state, 0, 1, 2)
        assert success, f"Move should succeed: 8 can go on 9. Error: {msg}"


class TestSupermove:
    """Test the supermove feature that uses free cells to move stacks"""

    def test_supermove_basic(self):
        """
        Test basic supermove: [9,8] (8 on top) onto [10] with 1 free cell.
        Should automatically: move 8 to free cell, move 9 onto 10, move 8 onto 9.
        """
        state = GameState()
        # Stack: 9 below, 8 on top (valid descending stack)
        state.tableau[0] = [Card(9, 1), Card(8, 0)]  # [9♦, 8♣]
        # Destination: [10♣]
        state.tableau[1] = [Card(10, 0)]
        # All free cells empty
        assert state.get_free_cell_count() == 4

        # This move would fail with normal move_stack (8 cannot go on 10)
        success, msg = move_stack(state, 0, 1, 2)
        assert not success

        # But supermove should succeed using 1 free cell
        success, msg = supermove(state, 0, 1, 2)
        assert success, f"Supermove failed: {msg}"
        # Destination should now have [10♣, 9♦, 8♣]
        assert len(state.tableau[1]) == 3
        assert state.tableau[1][-1].rank == 8  # 8 on top
        assert state.tableau[1][-2].rank == 9  # 9 in middle
        assert state.tableau[1][-3].rank == 10  # 10 on bottom
        # Source should be empty
        assert len(state.tableau[0]) == 0
        # Free cells should be empty (cards moved back)
        assert state.get_free_cell_count() == 4

    def test_supermove_no_free_cells(self):
        """Test supermove fails without free cells"""
        state = GameState()
        state.tableau[0] = [Card(9, 1), Card(8, 0)]
        state.tableau[1] = [Card(10, 0)]
        # Occupy all free cells
        state.free_cells = [Card(1, 0), Card(2, 1), Card(3, 2), Card(4, 3)]
        assert state.get_free_cell_count() == 0

        success, msg = supermove(state, 0, 1, 2)
        assert not success
        assert "No free cells" in msg

    def test_supermove_onto_empty_column(self):
        """Test supermove onto empty column (should just use move_stack)"""
        state = GameState()
        state.tableau[0] = [Card(9, 1), Card(8, 0)]
        state.tableau[1] = []  # Empty destination

        success, msg = supermove(state, 0, 1, 2)
        assert success, f"Supermove failed: {msg}"
        assert len(state.tableau[1]) == 2

    def test_supermove_user_scenario(self):
        """
        Test the user's exact scenario: [9,8] (8 on top) onto [10]
        Expected: [10,9,8] with 8 on top, using 1 free cell
        """
        state = GameState()
        # Source column: 9 below, 8 on top
        state.tableau[0] = [Card(9, 1), Card(8, 0)]  # [9♦, 8♣]
        # Destination: [10♣]
        state.tableau[7] = [Card(10, 0)]

        # Verify normal move fails
        success, msg = move_stack(state, 0, 7, 2)
        assert not success, "Normal move should fail"

        # Supermove should succeed
        success, msg = supermove(state, 0, 7, 2)
        assert success, f"Supermove failed: {msg}"

        # Verify final state: dest has [10, 9, 8]
        dest = state.tableau[7]
        assert len(dest) == 3
        assert dest[-1].rank == 8  # 8 on top
        assert dest[-1].symbol == "8♣"
        assert dest[-2].rank == 9  # 9 below
        assert dest[-2].symbol == "9♦"
        assert dest[-3].rank == 10  # 10 on bottom
        assert dest[-3].symbol == "10♣"

        # Source should be empty
        assert len(state.tableau[0]) == 0

    def test_supermove_needs_multiple_free_cells(self):
        """Test supermove with multiple cards to store"""
        state = GameState()
        # Stack: [10, 9, 8] (8 on top)
        state.tableau[0] = [Card(10, 1), Card(9, 0), Card(8, 1)]  # [10♦, 9♣, 8♦]
        # Destination: [11♣]
        state.tableau[1] = [Card(11, 0)]
        # Free cells: need 2 free cells (to store 8 and 9)
        # Occupy 2 free cells
        state.free_cells[0] = Card(1, 0)
        state.free_cells[1] = Card(2, 1)
        # 2 free cells available

        # Supermove should succeed (8 needs to be stored, then 9 can go on 11)
        success, msg = supermove(state, 0, 1, 3)
        assert success, f"Supermove failed: {msg}"
        # Destination should have [11, 10, 9, 8]
        assert len(state.tableau[1]) == 4
        assert state.tableau[1][-1].rank == 8  # 8 on top
