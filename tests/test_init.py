"""Tests for GameState initialization and deal."""


def test_gamestate_initialization():
    from main import GameState

    g = GameState()
    assert len(g.tableau) == 8
    for col in g.tableau:
        assert len(col) == 0
    assert len(g.free_cells) == 4
    assert len(g.foundations) == 4


def test_gamestate_deal():
    from main import GameState

    g = GameState()
    g.deal()
    total = sum(len(col) for col in g.tableau)
    assert total == 52
    # Check distribution: first 4 columns have 7 cards, last 4 have 6
    for i in range(4):
        assert len(g.tableau[i]) == 7
    for i in range(4, 8):
        assert len(g.tableau[i]) == 6
