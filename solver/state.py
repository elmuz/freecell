"""Compact FreeCell state and rules for the solver.

This package is deliberately standalone: it does not import the FastAPI app.
The deal, move generation and state transitions are a compact re-implementation
of ``main.GameState``; ``tests/test_solver.py`` proves parity against the engine
on random positions, and every line the search returns is replayed through
``main.GameState.move_card`` before it is accepted.

Card encoding matches ``main.Card``:

    card = suit * 13 + rank      suits: hearts, diamonds, clubs, spades
                                 ranks: A, 2, ... K

A state is three tuples:

    tableau  8 columns, each bottom -> top
    free     4 slots, -1 for empty
    found    4 counters, one per suit (0..13 cards on that foundation)

Foundations can only grow, and cards never leave them, so a counter is enough.
"""

from __future__ import annotations

import random
from typing import NamedTuple

SUITS = ("hearts", "diamonds", "clubs", "spades")
RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
RED_SUITS = {0, 1}

Card = int
Column = tuple[int, ...]
Tableau = tuple[Column, ...]
Free = tuple[int, ...]
Found = tuple[int, ...]


class State(NamedTuple):
    tableau: Tableau
    free: Free
    found: Found


class Move(NamedTuple):
    """A move in the same shape ``main.GameState.move_card`` accepts."""

    source_type: str
    source_index: int
    target_type: str
    target_index: int
    num_cards: int


def suit_color(suit_index: int) -> int:
    """0 for red, 1 for black."""
    return 0 if suit_index in RED_SUITS else 1


def color(card: Card) -> int:
    """0 for red, 1 for black."""
    return suit_color(card // 13)


def rank(card: Card) -> int:
    return card % 13


def suit(card: Card) -> int:
    return card // 13


def card_name(card: Card) -> str:
    return f"{RANKS[rank(card)]} of {SUITS[suit(card)]}"


def deal(seed: int) -> State:
    """Deal exactly like ``main.GameState.deal``.

    The engine shuffles ``Card`` objects; the solver shuffles integers. Python's
    ``shuffle`` consumes the same random sequence regardless of item type, and
    the round-robin is identical, so the layouts match. The parity test pins it.
    """
    deck = list(range(52))
    random.Random(seed).shuffle(deck)
    tableau = tuple(tuple(deck[i::8]) for i in range(8))
    return State(tableau, (-1, -1, -1, -1), (0, 0, 0, 0))


def is_win(state: State) -> bool:
    return sum(state.found) == 52


def canonical_key(state: State) -> tuple:
    """Position fingerprint invariant under free-cell and column permutations.

    Two positions that differ only by which free cell holds a card, or by the
    order of the tableau columns, are isomorphic for this game. Using the
    canonical key for the visited set explores one representative of each class.
    """
    return (tuple(sorted(state.tableau)), tuple(sorted(state.free)), state.found)


def _run_length(column: Column) -> int:
    """Length of the descending, alternating-colour run at the top."""
    n = 1
    while n < len(column):
        below, above = column[-n - 1], column[-n]
        if color(below) == color(above) or rank(below) != rank(above) + 1:
            break
        n += 1
    return n


def legal_moves(state: State) -> list[Move]:
    """All useful legal moves, up to isomorphism.

    Symmetries skipped on purpose:

    * free cells are interchangeable, so only the first empty one is offered;
    * empty columns are interchangeable, so only the first empty one is offered;
    * moving a whole column onto another empty column only renames columns;
    * free-cell -> free-cell is legal in the engine but pointless.

    The test suite compares the canonical child positions of these moves with
    every move ``move_card`` accepts, so this is complete up to isomorphism.
    """
    tableau, free, found = state
    free_slots = sum(1 for card in free if card < 0)
    empty_columns = sum(1 for column in tableau if not column)
    first_free = next((i for i, card in enumerate(free) if card < 0), None)
    first_empty_column = next((i for i, column in enumerate(tableau) if not column), None)
    moves: list[Move] = []

    # Cards that can go to their foundation right now.
    for i, column in enumerate(tableau):
        if column:
            card = column[-1]
            if rank(card) == found[suit(card)]:
                moves.append(Move("tableau", i, "foundation", suit(card), 1))
    for i, card in enumerate(free):
        if card >= 0 and rank(card) == found[suit(card)]:
            moves.append(Move("freecell", i, "foundation", suit(card), 1))

    for source_index, column in enumerate(tableau):
        if not column:
            continue
        run = _run_length(column)

        # Top card to a free cell.
        if first_free is not None:
            moves.append(Move("tableau", source_index, "freecell", first_free, 1))

        # Stack to another tableau column.
        for target_index, target in enumerate(tableau):
            if target_index == source_index:
                continue
            if target:
                top = target[-1]
                capacity = (free_slots + 1) * (2**empty_columns)
                # Only one prefix of the run can fit the target rank.
                for count in range(1, min(run, len(column)) + 1):
                    bottom = column[-count]
                    if color(bottom) != color(top) and rank(bottom) == rank(top) - 1:
                        if count <= capacity:
                            moves.append(Move("tableau", source_index, "tableau", target_index, count))
                        break
            elif target_index == first_empty_column:
                capacity = (free_slots + 1) * (2 ** max(0, empty_columns - 1))
                for count in range(1, min(run, len(column), capacity) + 1):
                    if count == len(column):
                        continue  # whole column to an empty column: a rename
                    moves.append(Move("tableau", source_index, "tableau", target_index, count))

    # Free cell card back to the tableau.
    for source_index, card in enumerate(free):
        if card < 0:
            continue
        for target_index, target in enumerate(tableau):
            if target:
                top = target[-1]
                if color(card) != color(top) and rank(card) == rank(top) - 1:
                    moves.append(Move("freecell", source_index, "tableau", target_index, 1))
            elif target_index == first_empty_column:
                moves.append(Move("freecell", source_index, "tableau", target_index, 1))

    return moves


def apply_move(state: State, move: Move) -> State:
    """Apply a move that ``legal_moves`` produced. No validation here."""
    tableau, free, found = state
    source_type, source_index, target_type, target_index, count = move
    tableau = list(tableau)
    free = list(free)
    found = list(found)

    if source_type == "tableau":
        source = tableau[source_index]
        cards = source[-count:]
        tableau[source_index] = source[:-count]
    else:
        cards = (free[source_index],)
        free[source_index] = -1

    if target_type == "foundation":
        found[suit(cards[0])] += 1
    elif target_type == "freecell":
        free[target_index] = cards[0]
    else:
        tableau[target_index] = tableau[target_index] + tuple(cards)

    return State(tuple(tableau), tuple(free), tuple(found))


def is_safe_foundation(card: Card, found: Found) -> bool:
    """Match ``main.GameState._is_safe_to_found`` exactly.

    A card of rank ``r`` is a tableau target for both opposite-colour cards of
    rank ``r - 1``. It is safe to move it home when those two cards are already
    on their foundations. An Ace has no previous rank, so it is always safe.
    The app is deliberately conservative for 2s: the opposite Aces must be home.
    """
    r = rank(card)
    if r == 0:
        return True
    for other in range(4):
        if suit_color(other) == suit_color(suit(card)):
            continue
        # Cards 0..r-1 of the other suit are home iff the counter is >= r.
        if found[other] < r:
            return False
    return True


def is_auto_foundation(card: Card, found: Found) -> bool:
    """Match ``main.GameState._is_auto_to_found`` exactly.

    Only Aces and Twos leave the table by themselves. The 3..King range is
    always the player's call, even when ``is_safe_foundation`` would allow it.
    """
    return rank(card) <= 1 and rank(card) == found[suit(card)]


def auto_play_safe(state: State) -> tuple[State, tuple[Move, ...]]:
    """Play the app's automatic foundation moves: free cells, then tableau.

    Matching ``main.GameState.partial_resolve`` matters for the cache: a line
    recorded by the solver must line up with the position the app produces
    after the same move. The cast is narrow on purpose (Aces and Twos only).
    """
    moves: list[Move] = []
    while True:
        found = state.found
        played = False

        for i, card in enumerate(state.free):
            if card >= 0 and is_auto_foundation(card, found):
                move = Move("freecell", i, "foundation", suit(card), 1)
                state = apply_move(state, move)
                moves.append(move)
                played = True
                break
        if played:
            continue

        for i, column in enumerate(state.tableau):
            if not column:
                continue
            card = column[-1]
            if is_auto_foundation(card, found):
                move = Move("tableau", i, "foundation", suit(card), 1)
                state = apply_move(state, move)
                moves.append(move)
                played = True
                break
        if not played:
            return state, tuple(moves)


def dummy_resolve(state: State) -> tuple[State, tuple[Move, ...]]:
    """Match ``main.GameState.dummy_resolve``: play every eligible card home.

    This is not the safety rule; it is the app's "no decisions remain" finish.
    It is only used when the whole remainder is forced.
    """
    moves: list[Move] = []
    while True:
        found = state.found
        played = False

        for i, card in enumerate(state.free):
            if card >= 0 and rank(card) == found[suit(card)]:
                move = Move("freecell", i, "foundation", suit(card), 1)
                state = apply_move(state, move)
                moves.append(move)
                played = True
                break
        if played:
            continue

        for i, column in enumerate(state.tableau):
            if not column:
                continue
            card = column[-1]
            if rank(card) == found[suit(card)]:
                move = Move("tableau", i, "foundation", suit(card), 1)
                state = apply_move(state, move)
                moves.append(move)
                played = True
                break
        if not played:
            return state, tuple(moves)


def can_dummy_resolve(state: State) -> bool:
    """Match ``main.GameState.can_dummy_resolve``: the rest is forced."""
    finished, _ = dummy_resolve(state)
    return is_win(finished)


def auto_play_app_cascade(state: State) -> tuple[State, tuple[Move, ...]]:
    """The exact cascade ``main._user_action`` applies after a user move.

    Safe foundation moves first, then the forced finish when no decisions
    remain. The search uses this so a cached line's prefixes are the same
    positions the app will produce.
    """
    state, safe = auto_play_safe(state)
    if can_dummy_resolve(state):
        state, forced = dummy_resolve(state)
        return state, (*safe, *forced)
    return state, safe


def from_engine(game) -> State:
    """Adapt a ``main.GameState`` instance (duck-typed) to a compact state."""
    card_to_int = {f"{s}-{r}": si * 13 + ri for si, s in enumerate(SUITS) for ri, r in enumerate(RANKS)}
    tableau = tuple(tuple(card_to_int[card.id] for card in column) for column in game.tableau)
    free = tuple(card_to_int[card.id] if card else -1 for card in game.free_cells)
    found = tuple(len(column) for column in game.foundations)
    return State(tableau, free, found)
