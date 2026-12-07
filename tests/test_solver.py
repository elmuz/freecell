"""Tests for the standalone solver.

The parity tests are the important ones: the solver has its own compact rules,
so before a search result is trusted we prove that its move generator produces
exactly the same canonical child positions as ``main.GameState.move_card``.
"""

from __future__ import annotations

import random

import pytest

import main
from solver.search import SolveConfig, Strategy, solve
from solver.state import (
    State,
    apply_move,
    auto_play_safe,
    canonical_key,
    deal,
    from_engine,
    is_safe_foundation,
    is_win,
    legal_moves,
    rank,
    suit,
)
from solver.verify import replay


def to_engine(state: State) -> main.GameState:
    """Build an engine GameState from a compact state (tests only)."""
    game = main.GameState()

    def card(value: int) -> main.Card:
        return main.Card(main.Card.SUITS[suit(value)], main.Card.RANKS[rank(value)])

    game.tableau = [[card(value) for value in column] for column in state.tableau]
    game.free_cells = [card(value) if value >= 0 else None for value in state.free]
    game.foundations = [
        [card(suit_index * 13 + rank_index) for rank_index in range(state.found[suit_index])] for suit_index in range(4)
    ]
    game.suit_to_foundation = {name: index for index, name in enumerate(main.Card.SUITS)}
    game._history = []
    game._redo_stack = []
    game.last_moves = []
    return game


def engine_child_keys(state: State) -> set:
    """Every canonical child position main.move_card accepts, excluding no-ops."""
    game = to_engine(state)
    current = canonical_key(state)
    keys = set()

    def consider(source_type: str, source_index: int, target_type: str, target_index: int, count: int) -> None:
        clone = game._clone()
        if not clone.move_card(source_type, source_index, target_type, target_index, count):
            return
        key = canonical_key(from_engine(clone))
        if key != current:
            keys.add(key)

    for source_index, column in enumerate(state.tableau):
        for count in range(1, len(column) + 1):
            for target_index in range(8):
                consider("tableau", source_index, "tableau", target_index, count)
            for target_index in range(4):
                consider("tableau", source_index, "freecell", target_index, count)
                consider("tableau", source_index, "foundation", target_index, count)
    for source_index, card in enumerate(state.free):
        if card < 0:
            continue
        for target_index in range(8):
            consider("freecell", source_index, "tableau", target_index, 1)
        for target_index in range(4):
            consider("freecell", source_index, "freecell", target_index, 1)
            consider("freecell", source_index, "foundation", target_index, 1)
    return keys


def solver_child_keys(state: State) -> set:
    current = canonical_key(state)
    return {canonical_key(apply_move(state, move)) for move in legal_moves(state)} - {current}


def random_state(seed: int, steps: int) -> State:
    state = deal(seed)
    rng = random.Random(seed)
    for _ in range(steps):
        moves = legal_moves(state)
        if not moves:
            break
        state = apply_move(state, rng.choice(moves))
    return state


def test_deal_matches_engine_for_many_seeds():
    for seed in range(1, 101):
        game = main.GameState()
        game.deal(seed)
        assert from_engine(game) == deal(seed), f"seed {seed}"


@pytest.mark.parametrize("seed", range(1, 11))
@pytest.mark.parametrize("steps", [0, 3, 6, 9])
def test_move_generator_matches_engine_up_to_isomorphism(seed: int, steps: int):
    state = random_state(seed, steps)
    assert solver_child_keys(state) == engine_child_keys(state)


def test_every_generated_move_is_accepted_by_engine():
    for seed in range(1, 20):
        state = random_state(seed, 10)
        game = to_engine(state)
        for move in legal_moves(state):
            clone = game._clone()
            assert clone.move_card(*move), f"seed {seed} move {move}"


def test_safe_foundation_rule():
    # An Ace is always safe. A 2 needs both opposite-colour Aces home.
    assert is_safe_foundation(0, (0, 0, 0, 0))
    assert not is_safe_foundation(1, (0, 0, 0, 0))
    assert is_safe_foundation(1, (0, 0, 1, 1))
    # A red 3 needs both black 2s home.
    red_3 = 0 * 13 + 2
    assert not is_safe_foundation(red_3, (0, 0, 1, 2))
    assert is_safe_foundation(red_3, (0, 0, 2, 2))
    # A red 6 needs both black 5s home.
    red_6 = 0 * 13 + 5
    assert not is_safe_foundation(red_6, (0, 0, 4, 5))
    assert is_safe_foundation(red_6, (0, 0, 5, 5))


def test_auto_play_safe_moves_an_exposed_ace():
    state = State(
        tableau=((0,), (), (), (), (), (), (), ()),
        free=(-1, -1, -1, -1),
        found=(0, 0, 0, 0),
    )
    played, moves = auto_play_safe(state)
    assert moves == (("tableau", 0, "foundation", 0, 1),)
    assert played.found == (1, 0, 0, 0)


def test_deadlock_is_lost_without_search():
    # Kings everywhere: no foundation move (Kings need Queens home), no
    # tableau move (King on King needs a Queen), no free cell available.
    kings = [12, 25, 38, 51]
    state = State(
        tableau=tuple((kings[i % 4],) for i in range(8)),
        free=tuple(kings),
        found=(0, 0, 0, 0),
    )
    assert legal_moves(state) == []
    result = solve(state, SolveConfig(time_limit=1.0, max_nodes=1000))
    assert result.status == "lost"
    assert result.exhausted
    assert result.nodes == 0


def test_lost_position_with_legal_moves_exhausts():
    # No Aces at all, so the position can never be won; there are legal moves,
    # so the search has to exhaust the reachable space to prove it.
    red_5 = 0 * 13 + 4
    black_4 = 2 * 13 + 3
    state = State(
        tableau=((red_5,), (black_4,), (), (), (), (), (), ()),
        free=(-1, -1, -1, -1),
        found=(0, 0, 0, 0),
    )
    assert legal_moves(state)
    assert not is_win(state)
    result = solve(state, SolveConfig(strategy="dfs", time_limit=5.0, max_nodes=100_000))
    assert result.status == "lost"
    assert result.exhausted


@pytest.mark.parametrize("strategy", ["best_first", "restarts", "portfolio"])
def test_solve_seed_one_and_replay_through_engine(strategy: Strategy):
    result = solve(deal(1), SolveConfig(strategy=strategy, time_limit=2.0, max_nodes=250_000))
    assert result.status == "solved"
    assert result.line
    assert replay(1, result.line), f"{strategy} returned a line the engine rejects"
    assert result.first_move is not None


def test_solved_line_is_legal_move_by_move():
    result = solve(deal(3), SolveConfig(strategy="best_first", time_limit=2.0, max_nodes=200_000))
    assert result.status == "solved"
    from solver.verify import first_illegal

    assert first_illegal(3, result.line) is None
    assert replay(3, result.line)


def test_cache_serves_every_prefix_of_a_solved_line_for_free():
    from solver.cache import SolutionCache

    cache = SolutionCache(config=SolveConfig(strategy="restarts", time_limit=2.0, max_nodes=250_000))
    state = deal(1)
    first = cache.hint(state)
    assert first.status == "solved"
    line = list(first.remaining)
    assert line
    current = state
    for index, move in enumerate(line):
        entry = cache.hint(current)
        assert entry.cached, f"prefix {index} was not cached"
        assert entry.first_move == move
        current = apply_move(current, move)
    assert is_win(current)
    assert cache.hits >= len(line)


def test_cache_caches_a_lost_verdict():
    from solver.cache import SolutionCache

    kings = [12, 25, 38, 51]
    state = State(
        tableau=tuple((kings[i % 4],) for i in range(8)),
        free=tuple(kings),
        found=(0, 0, 0, 0),
    )
    cache = SolutionCache(config=SolveConfig(time_limit=1.0, max_nodes=1000))
    first = cache.hint(state)
    assert first.status == "lost"
    assert not first.cached
    second = cache.hint(state)
    assert second.status == "lost"
    assert second.cached
    assert cache.hits == 1


def test_cache_deviation_solves_or_proves_and_never_returns_a_bad_line():
    from solver.cache import SolutionCache

    cache = SolutionCache(config=SolveConfig(strategy="restarts", time_limit=2.0, max_nodes=250_000))
    state = deal(1)
    base = cache.hint(state)
    assert base.status == "solved"
    line = list(base.remaining)
    current = state
    for move in line[:10]:
        current = apply_move(current, move)

    next_move = line[10]
    alternatives = [move for move in legal_moves(current) if move != next_move]
    if not alternatives:
        pytest.skip("no alternative move at this prefix")
    deviated = apply_move(current, alternatives[0])
    result = cache.hint(deviated)
    assert result.status in {"solved", "lost", "unknown"}
    if result.status == "solved":
        end = deviated
        for move in result.remaining:
            end = apply_move(end, move)
        assert is_win(end)


def test_autoplay_cascade_matches_engine():
    from solver.state import auto_play_app_cascade

    for seed in range(1, 21):
        for steps in (0, 5, 10):
            state = random_state(seed, steps)
            engine = to_engine(state)
            engine.last_moves = []
            engine.partial_resolve()
            if engine.can_dummy_resolve():
                engine.dummy_resolve()
            expected = from_engine(engine)
            actual, _ = auto_play_app_cascade(state)
            assert actual == expected, f"seed {seed} steps {steps}"


def test_safe_foundation_matches_engine_rule():
    # The app requires both opposite-colour Aces home before a 2 is "safe".
    assert not is_safe_foundation(1, (0, 0, 0, 0))
    assert is_safe_foundation(1, (0, 0, 1, 1))
    red_3 = 0 * 13 + 2
    assert not is_safe_foundation(red_3, (0, 0, 1, 2))
    assert is_safe_foundation(red_3, (0, 0, 2, 2))


def test_integration_hint_for_fresh_deal_is_legal_and_cached():
    from solver.cache import SolutionCache
    from solver.integration import hint_for_reference
    from solver.search import SolveConfig as Cfg

    cache = SolutionCache(config=Cfg(strategy="restarts", time_limit=2.0, max_nodes=250_000))
    first = hint_for_reference(1, [], cache=cache)
    assert first["status"] == "solvable"
    assert first["move"] is not None
    game = main.GameState()
    game.deal(1)
    assert game.move_card(**first["move"])

    second = hint_for_reference(1, [], cache=cache)
    assert second["status"] == "solvable"
    assert second["cached"] is True
    assert second["move"] == first["move"]


def test_integration_midgame_line_replays_through_engine():
    from solver.cache import SolutionCache
    from solver.search import SolveConfig as Cfg

    cache = SolutionCache(config=Cfg(strategy="restarts", time_limit=2.0, max_nodes=250_000))
    game = main.GameState()
    game.deal(1)
    state = from_engine(game)
    entry = cache.hint(state)
    assert entry.status == "solved"
    line = list(entry.remaining)

    # Advance the real engine by ten moves, then ask the cache for the position.
    for move in line[:10]:
        assert game.move_card(*move)
    mid = from_engine(game)
    mid_entry = cache.hint(mid)
    assert mid_entry.status == "solved"
    clone = game._clone()
    for move in mid_entry.remaining:
        assert clone.move_card(*move)
    assert clone.is_win()
