"""
Pytest tests for FreeCell game logic.
Tests each rule defined in GameState.move_card().
"""
import pytest
from main import GameState, Card, HTTPException
from fastapi.testclient import TestClient
from main import app


# ----------------------
# Fixtures
# ----------------------

@pytest.fixture
def game():
    """Fresh game state."""
    g = GameState()
    g.free_cells = [None, None, None, None]
    g.foundations = [[], [], [], []]
    g.tableau = [[], [], [], [], [], [], [], [], []]  # 8 columns
    g.suit_to_foundation = {'hearts': 0, 'diamonds': 1, 'clubs': 2, 'spades': 3}
    return g


@pytest.fixture
def client():
    return TestClient(app)


# ----------------------
# Rule Tests
# ----------------------

class TestRule1_FreeCellToTableau:
    """Rule 1: Free cell -> tableau: card must be opposite color and 1 rank lower."""
    
    def test_valid_move(self, game):
        game.free_cells[0] = Card('hearts', '9')
        game.tableau[0] = [Card('clubs', '10')]
        success = game.move_card('freecell', 0, 'tableau', 0)
        assert success == True
        assert len(game.tableau[0]) == 2
        assert game.tableau[0][-1].id == 'hearts-9'
        assert game.free_cells[0] is None
    
    def test_invalid_same_color(self, game):
        game.free_cells[0] = Card('hearts', '9')
        game.tableau[0] = [Card('hearts', '10')]
        success = game.move_card('freecell', 0, 'tableau', 0)
        assert success == False
    
    def test_invalid_rank_not_one_less(self, game):
        game.free_cells[0] = Card('hearts', '8')
        game.tableau[0] = [Card('clubs', '10')]
        success = game.move_card('freecell', 0, 'tableau', 0)
        assert success == False


class TestRule2_FreeCellToFoundation:
    """Rule 2: Free cell -> foundation: card must match foundation suit, next rank."""
    
    def test_valid_ace_to_empty_foundation(self, game):
        game.free_cells[0] = Card('hearts', 'A')
        success = game.move_card('freecell', 0, 'foundation', 0)
        assert success == True
        assert len(game.foundations[0]) == 1
        assert game.foundations[0][0].rank == 'A'
    
    def test_valid_next_rank(self, game):
        game.foundations[0] = [Card('hearts', 'A')]
        game.free_cells[0] = Card('hearts', '2')
        success = game.move_card('freecell', 0, 'foundation', 0)
        assert success == True
        assert game.foundations[0][-1].rank == '2'
    
    def test_invalid_wrong_suit(self, game):
        game.foundations[0] = [Card('hearts', 'A')]
        game.free_cells[0] = Card('diamonds', '2')
        success = game.move_card('freecell', 0, 'foundation', 0)
        assert success == False
    
    def test_invalid_rank_not_next(self, game):
        game.foundations[0] = [Card('hearts', 'A')]
        game.free_cells[0] = Card('hearts', '3')
        success = game.move_card('freecell', 0, 'foundation', 0)
        assert success == False


class TestRule3_FreeCellToFreeCell:
    """Rule 3: Free cell -> free cell: not allowed (target must be empty)."""
    
    def test_valid_empty_target(self, game):
        game.free_cells[0] = Card('hearts', 'A')
        success = game.move_card('freecell', 0, 'freecell', 1)
        assert success == True
        assert game.free_cells[1].id == 'hearts-A'
    
    def test_invalid_occupied_target(self, game):
        game.free_cells[0] = Card('hearts', 'A')
        game.free_cells[1] = Card('diamonds', 'K')
        success = game.move_card('freecell', 0, 'freecell', 1)
        assert success == False


class TestRule4_TableauToFreeCell:
    """Rule 4: Tableau -> free cell: target must be empty."""
    
    def test_valid_move(self, game):
        game.tableau[0] = [Card('hearts', 'A')]
        success = game.move_card('tableau', 0, 'freecell', 0)
        assert success == True
        assert game.free_cells[0].id == 'hearts-A'
        assert len(game.tableau[0]) == 0
    
    def test_invalid_occupied_target(self, game):
        game.tableau[0] = [Card('hearts', 'A')]
        game.free_cells[0] = Card('diamonds', 'K')
        success = game.move_card('tableau', 0, 'freecell', 0)
        assert success == False


class TestRule5_TableauToTableau:
    """Rule 5: Tableau -> tableau: top card must be opposite color and 1 rank lower."""
    
    def test_valid_single_card(self, game):
        game.tableau[0] = [Card('clubs', '10')]
        game.tableau[1] = [Card('hearts', '9')]
        success = game.move_card('tableau', 1, 'tableau', 0)
        assert success == True
        assert len(game.tableau[0]) == 2
        assert game.tableau[0][-1].id == 'hearts-9'
    
    def test_valid_stack_move(self, game):
        game.tableau[0] = [Card('clubs', '10'), Card('hearts', '9'), Card('spades', '8')]
        game.tableau[1] = [Card('diamonds', '9')]
        success = game.move_card('tableau', 0, 'tableau', 1, num_cards=1)
        assert success == True
    
    def test_invalid_same_color(self, game):
        game.tableau[0] = [Card('hearts', '9')]
        game.tableau[1] = [Card('diamonds', '8')]
        success = game.move_card('tableau', 0, 'tableau', 1)
        assert success == False
    
    def test_invalid_rank(self, game):
        game.tableau[0] = [Card('clubs', '10')]
        game.tableau[1] = [Card('hearts', '8')]
        success = game.move_card('tableau', 0, 'tableau', 1)
        assert success == False
    
    def test_empty_target_column(self, game):
        game.tableau[0] = [Card('clubs', '10')]
        success = game.move_card('tableau', 0, 'tableau', 1)
        assert success == True

    def test_stack_move_valid(self, game):
        """Test stack [10♣, 9♥] (top=9♥) onto 10♠: valid (9==10-1, ♥ opposite ♠)."""
        game.tableau[0] = [Card('clubs', '10'), Card('hearts', '9')]  # Stack of 2, top=9♥
        game.tableau[1] = [Card('spades', '10')]  # Target: 10♠
        game.free_cells = [None, Card('diamonds', 'A'), Card('diamonds', '2'), Card('diamonds', '3')]  # 1 free cell
        success = game.move_card('tableau', 0, 'tableau', 1, num_cards=2)
        assert success == True


class TestRule6_TableauToFoundation:
    """Rule 6: Tableau -> foundation: top card must match suit, next rank."""
    
    def test_valid_ace_to_empty(self, game):
        game.tableau[0] = [Card('hearts', 'A')]
        success = game.move_card('tableau', 0, 'foundation', 0)
        assert success == True
        assert game.foundations[0][-1].rank == 'A'
    
    def test_valid_next_rank(self, game):
        game.foundations[0] = [Card('hearts', 'A')]
        game.tableau[0] = [Card('hearts', '2')]
        success = game.move_card('tableau', 0, 'foundation', 0)
        assert success == True


class TestRule7_FoundationToTableau:
    """Rule 7: Foundation -> tableau: card must be opposite color and 1 rank lower."""
    
    def test_valid_move(self, game):
        game.foundations[0] = [Card('hearts', 'A'), Card('hearts', '2')]
        game.tableau[0] = [Card('clubs', '3')]
        success = game.move_card('foundation', 0, 'tableau', 0)
        assert success == True
        assert game.tableau[0][-1].id == 'hearts-2'
    
    def test_invalid_same_color(self, game):
        game.foundations[0] = [Card('hearts', '2')]
        game.tableau[0] = [Card('diamonds', '3')]
        success = game.move_card('foundation', 0, 'tableau', 0)
        assert success == False


class TestRule8_FoundationToFreeCell:
    """Rule 8: Foundation -> free cell: target must be empty."""
    
    def test_valid_move(self, game):
        game.foundations[0] = [Card('hearts', 'A'), Card('hearts', '2')]
        success = game.move_card('foundation', 0, 'freecell', 0)
        assert success == True
        assert game.free_cells[0].id == 'hearts-2'
    
    def test_invalid_occupied_target(self, game):
        game.foundations[0] = [Card('hearts', '2')]
        game.free_cells[0] = Card('diamonds', 'K')
        success = game.move_card('foundation', 0, 'freecell', 0)
        assert success == False


class TestRule9_InvalidSources:
    """Rule 9: Cannot move from empty source or to invalid target."""
    
    def test_empty_freecell_source(self, game):
        success = game.move_card('freecell', 0, 'tableau', 0)
        assert success == False
    
    def test_empty_tableau_source(self, game):
        success = game.move_card('tableau', 0, 'freecell', 0)
        assert success == False
    
    def test_invalid_source_type(self, game):
        success = game.move_card('invalid', 0, 'tableau', 0)
        assert success == False
    
    def test_invalid_target_type(self, game):
        game.free_cells[0] = Card('hearts', 'A')
        success = game.move_card('freecell', 0, 'invalid', 0)
        assert success == False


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


class TestWinCondition:
    def test_not_win_with_empty_foundations(self, game):
        assert game.is_win() == False
    
    def test_win_with_complete_foundations(self, game):
        for i, suit in enumerate(['hearts', 'diamonds', 'clubs', 'spades']):
            for rank in ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']:
                game.foundations[i].append(Card(suit, rank))
        assert game.is_win() == True


class TestAPI:
    def test_deal_endpoint(self, client):
        resp = client.post('/api/deal')
        assert resp.status_code == 200
        data = resp.json()
        assert len(data['tableau']) == 8
        total_cards = sum(len(col) for col in data['tableau'])
        assert total_cards == 52
    
    def test_move_endpoint_valid(self, client):
        client.post('/api/deal')
        state = client.get('/api/state').json()
        for i, col in enumerate(state['tableau']):
            if col:
                resp = client.post('/api/move', json={
                    'source_type': 'tableau',
                    'source_idx': i,
                    'target_type': 'freecell',
                    'target_idx': 0
                })
                assert resp.status_code == 200
                break
    
    def test_move_endpoint_invalid(self, client):
        client.post('/api/deal')
        resp = client.post('/api/move', json={
            'source_type': 'freecell',
            'source_idx': 0,
            'target_type': 'freecell',
            'target_idx': 0
        })
        assert resp.status_code == 400
    
    def test_check_win_endpoint(self, client):
        resp = client.get('/api/check-win')
        assert resp.json()['win'] == False
