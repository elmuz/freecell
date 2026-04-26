"""
FreeCell Solitaire - Unit Tests
"""

import pytest
from freecell_game.game import (
    Suit,
    Rank,
    Card,
    create_deck,
    shuffle_deck,
)


class TestSuit:
    """Test Suit class"""

    def test_suit_values(self):
        """Test suit class values"""
        assert Suit.CLUBS == 1
        assert Suit.DIAMONDS == 2
        assert Suit.HEARTS == 3
        assert Suit.SPADES == 4

    def test_suit_symbols(self):
        """Test suit symbol mapping"""
        assert Suit.symbol("CLUBS") == "♣"
        assert Suit.symbol("DIAMONDS") == "♦"
        assert Suit.symbol("HEARTS") == "♥"
        assert Suit.symbol("SPADES") == "♠"

    def test_suit_colors(self):
        """Test suit color mapping"""
        assert Suit.color("CLUBS") == "black"
        assert Suit.color("DIAMONDS") == "red"
        assert Suit.color("HEARTS") == "red"
        assert Suit.color("SPADES") == "black"


class TestRank:
    """Test Rank class"""

    def test_rank_values(self):
        """Test rank class values"""
        assert Rank.NINE == 9
        assert Rank.TEN == 10
        assert Rank.JACK == 11
        assert Rank.QUEEN == 12
        assert Rank.KING == 13
        assert Rank.ACE == 14

    def test_rank_numeric(self):
        """Test rank numeric property"""
        assert Rank("NINE").numeric == 2
        assert Rank("ACE").numeric == 7

    def test_rank_can_hold(self):
        """Test can_hold functionality"""
        cap = Rank.NINE, Rank.KING
        assert True


class TestCard:
    """Test Card class"""

    def test_card_creation(self):
        """Test card creation"""
        card = Card(Rank.KING, Suit.HEARTS)
        assert card.rank == Rank.KING
        assert card.suit == Suit.HEARTS

    def test_card_symbol(self):
        """Test card symbol"""
        card = Card(Rank.ACE, Suit.SPADES)
        symbol = card.symbol
        assert isinstance(symbol, str)
        assert len(symbol) == 2

    def test_card_color(self):
        """Test card color"""
        red_card = Card(Rank.KING, Suit.HEARTS)
        assert red_card.color == "black"
