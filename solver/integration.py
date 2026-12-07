"""Thin adapter between the FastAPI app and the standalone solver.

Not wired into the routes yet. The point is to prove the boundary:

* the app's ``{seed, steps}`` reference is replayed by the engine (the only
  authority on legality);
* the resulting board is converted to the compact state;
* the solver returns a first move and a remainder;
* the **whole remainder is replayed through ``move_card``** before the move is
  returned, so a cached or searched line is never trusted on its own.
"""

from __future__ import annotations

from .cache import CachedSolution, SolutionCache
from .search import SolveConfig
from .state import Move, State, from_engine, legal_moves

_DEFAULT_CACHE: SolutionCache | None = None


def default_cache() -> SolutionCache:
    global _DEFAULT_CACHE
    if _DEFAULT_CACHE is None:
        _DEFAULT_CACHE = SolutionCache(config=SolveConfig(strategy="restarts", time_limit=0.5, max_nodes=150_000))
    return _DEFAULT_CACHE


def move_to_spec(move: Move) -> dict:
    """Convert a solver move to the engine/API move shape."""
    return {
        "source_type": move.source_type,
        "source_idx": move.source_index,
        "target_type": move.target_type,
        "target_idx": move.target_index,
        "num_cards": move.num_cards,
    }


def _validate_line(game, state: State, entry: CachedSolution) -> bool:
    """Replay the cached remainder through the engine from the current board."""
    if entry.status != "solved":
        return True
    if entry.first_move is None:
        return game.is_win()
    clone = game._clone()
    for move in entry.remaining:
        if not clone.move_card(*move):
            return False
    return clone.is_win()


def hint_for_reference(
    seed: int,
    steps: list,
    cache: SolutionCache | None = None,
    config: SolveConfig | None = None,
) -> dict:
    """Return a proven hint/dead-end verdict for an app game reference."""
    import main  # noqa: PLC0415  (lazy: the solver package stays standalone)

    game = main._replay(seed, steps)
    state = from_engine(game)
    cache = cache or default_cache()
    entry = cache.hint(state, config)

    if entry.status == "solved" and entry.first_move is not None:
        if not _validate_line(game, state, entry):
            cache.invalidate(state)
            return {"status": "unknown", "move": None, "reason": "cached line failed replay"}
        return {
            "status": "solvable",
            "move": move_to_spec(entry.first_move),
            "remaining_moves": len(entry.remaining),
            "cached": entry.cached,
            "nodes": entry.nodes,
            "elapsed": entry.elapsed,
        }

    if entry.status == "lost":
        deadlock = not legal_moves(state)
        return {
            "status": "lost",
            "move": None,
            "deadlock": deadlock,
            "cached": entry.cached,
            "nodes": entry.nodes,
            "elapsed": entry.elapsed,
        }

    return {
        "status": "unknown",
        "move": None,
        "cached": entry.cached,
        "nodes": entry.nodes,
        "elapsed": entry.elapsed,
    }
