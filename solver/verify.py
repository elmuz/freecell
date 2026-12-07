"""Replay a solver line through the real engine.

This is the boundary between the fast compact solver and the authority on
legality. The solver never decides that a line is valid; the engine does.
"""

from __future__ import annotations

from .state import Move


def replay(seed: int, line: list[Move]) -> bool:
    """Return True iff every move is accepted and the position is won."""
    import main  # noqa: PLC0415  (lazy: the solver package stays standalone)

    game = main.GameState()
    game.deal(seed)
    for move in line:
        if not game.move_card(*move):
            return False
    return game.is_win()


def first_illegal(seed: int, line: list[Move]) -> int | None:
    """Index of the first move the engine rejects, or None if all are legal."""
    import main  # noqa: PLC0415

    game = main.GameState()
    game.deal(seed)
    for index, move in enumerate(line):
        if not game.move_card(*move):
            return index
    return None
