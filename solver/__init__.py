"""Standalone FreeCell solver.

The package is intentionally free of FastAPI and of ``main.py`` at import time.
It can be run from the repository as ``python -m solver ...`` and later imported
by the app; ``solver.verify`` is the only module that touches the engine, and it
does so lazily, for replay validation.
"""

from .cache import CachedSolution, SolutionCache
from .search import (
    SolveConfig,
    SolveResult,
    heuristic,
    solve,
    solve_best_first,
    solve_dfs,
    solve_portfolio,
    solve_restarts,
)
from .state import (
    Move,
    State,
    apply_move,
    auto_play_safe,
    canonical_key,
    card_name,
    deal,
    from_engine,
    is_safe_foundation,
    is_win,
    legal_moves,
)

__all__ = [
    "CachedSolution",
    "SolutionCache",
    "Move",
    "SolveConfig",
    "SolveResult",
    "State",
    "apply_move",
    "auto_play_safe",
    "canonical_key",
    "card_name",
    "deal",
    "from_engine",
    "heuristic",
    "is_safe_foundation",
    "is_win",
    "legal_moves",
    "solve",
    "solve_best_first",
    "solve_dfs",
    "solve_portfolio",
    "solve_restarts",
]
