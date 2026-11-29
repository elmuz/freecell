"""
The hint must be playable, and must use the engine's own stack-move rule.

`suggest_move` and `move_card` each computed how many cards a stack move may
carry. `move_card` excluded the source *and* the destination column from the
spare storage; `suggest_move` only excluded the source, so on a deal with an
empty destination column it suggested moves up to twice as long as the engine
accepts and the table simply refused them. `scripts/bench_hints.py` measured 59
of 300 deals affected before the fix.

Both now call `move_capacity`, so the rule cannot drift again.
"""

from main import Card, GameState, move_capacity


def _game_with_columns(**columns):
    game = GameState()
    game.tableau = [[] for _ in range(8)]
    for index, cards in columns.items():
        game.tableau[int(index[1:])] = cards
    game.suit_to_foundation = {suit: i for i, suit in enumerate(Card.SUITS)}
    return game


def test_capacity_excludes_the_source_and_the_destination_column():
    game = _game_with_columns(**{f"c{i}": [Card("clubs", "5")] for i in range(8)})
    game.tableau[0] = [Card("spades", "9"), Card("hearts", "8"), Card("spades", "7")]
    game.tableau[2] = []  # the destination: not spare storage
    game.free_cells = [Card("hearts", "2"), Card("spades", "3"), Card("clubs", "4"), None]

    # One free cell, no spare column: two cards at most - counting the empty
    # destination as spare (the old bug) would say four.
    assert move_capacity(game.free_cells, game.tableau, 0, 2) == 2

    # A genuine spare column doubles it.
    game.tableau[5] = []
    assert move_capacity(game.free_cells, game.tableau, 0, 2) == 4


def test_every_hint_is_a_move_the_engine_accepts():
    """The regression test: play 200 deals by hint and accept no refusals."""
    for seed in range(1, 201):
        game = GameState()
        game.deal(seed)
        for _ in range(80):
            if game.is_win():
                break
            hint = game.suggest_move()
            if hint is None:
                break
            move = (
                hint["source_type"],
                hint["source_idx"],
                hint["target_type"],
                hint["target_idx"],
                hint["num_cards"],
            )
            assert game.move_card(*move), f"seed {seed}: hint {move} was rejected by the engine"
            game.partial_resolve()
