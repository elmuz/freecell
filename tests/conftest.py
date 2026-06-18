"""
Shared pytest fixtures for FreeCell backend tests.
"""

import pytest

from main import GameState


@pytest.fixture
def game():
    """Fresh game state with 8 empty tableau columns, 4 empty free cells, 4 empty foundations."""
    g = GameState()
    g.free_cells = [None, None, None, None]
    g.foundations = [[], [], [], []]
    g.tableau = [[], [], [], [], [], [], [], []]  # 8 columns
    g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
    return g


@pytest.fixture
def dealt_game():
    """Game with a fresh deal (52 cards distributed to tableau)."""
    g = GameState()
    g.deal()
    return g
