import os
import random
import threading
import time
import tomllib
from pathlib import Path
from typing import List, Optional, Tuple

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

import records
from records import RecordsDisabledError, RecordsUnavailableError

# ---------------------------------------------------------------------------
# Move descriptor: (source_type, source_idx, target_type, target_idx)
# Used by the DFS horizon search to represent legal moves without coupling
# to the full move_card signature.
# ---------------------------------------------------------------------------
MoveKey = Tuple[str, int, str, int]

# Engine tracing is off unless FREECELL_DEBUG is set.  The old unconditional
# prints made a 30-line wall of noise per move in the server log.
_DEBUG = bool(os.environ.get("FREECELL_DEBUG"))


def _debug(*args, **kwargs):
    if _DEBUG:
        print(*args, **kwargs)


def _app_version(path: Optional[Path] = None) -> str:
    """The release version, read from pyproject.toml: one source of truth.

    A stripped image without pyproject.toml reports ``0.0.0+unknown`` instead of
    a plausible-looking lie, because ``/api/health`` and ``X-App-Version`` exist
    precisely to answer "which build is serving this?".
    """
    source = path or Path(__file__).with_name("pyproject.toml")
    try:
        data = tomllib.loads(source.read_text(encoding="utf-8"))
        return str(data["project"]["version"])
    except (OSError, KeyError, TypeError, ValueError):
        return "0.0.0+unknown"


APP_VERSION = _app_version()


app = FastAPI(title="FreeCell Web App", docs_url=None, redoc_url=None, openapi_url=None)

# ----------------------
# Game Logic (in-memory)
# ----------------------


def move_capacity(
    free_cells: List[Optional["Card"]], tableau: List[List["Card"]], source_idx: int, target_idx: int
) -> int:
    """How many cards one stack move may carry, in the engine's own rule.

    Free cells and *spare* columns are the storage; the source and the
    destination are not storage. This used to be written twice - once here and
    once in ``suggest_move`` which forgot to exclude the destination - so a
    hint could ask for up to twice what ``move_card`` accepts.
    """
    free = sum(1 for card in free_cells if card is None)
    empty = sum(1 for i, col in enumerate(tableau) if not col and i != source_idx and i != target_idx)
    return (free + 1) * (2**empty)


class Card:
    SUITS = ["hearts", "diamonds", "clubs", "spades"]
    RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]

    def __init__(self, suit: str, rank: str):
        self.suit = suit
        self.rank = rank
        self.color = "red" if suit in ("hearts", "diamonds") else "black"
        self.id = f"{suit}-{rank}"

    def to_dict(self):
        return {
            "id": self.id,
            "suit": self.suit,
            "rank": self.rank,
            "color": self.color,
            "isFaceUp": True,
        }


class GameState:
    def __init__(self):
        self.free_cells: List[Optional[Card]] = [None, None, None, None]
        self.foundations: List[List[Card]] = [[], [], [], []]
        self.tableau: List[List[Card]] = [[], [], [], [], [], [], [], []]
        self.suit_to_foundation: dict = {}
        self.active_selection: set = set()
        # Undo/redo history: each entry is a full state snapshot
        self._history: list = []
        self._redo_stack: list = []
        # Deal identity (Windows FreeCell "Game #"): the seed is the number.
        self.game_number: int = 0
        self.seed: int = 0
        # Moves performed by the most recent action, in order.  Each entry is
        # a dict: source_type, source_idx, target_type, target_idx, card_ids.
        self.last_moves: list = []

    def _snapshot(self) -> dict:
        """Return a deep copy of the current state for undo history."""
        return {
            "free_cells": [c for c in self.free_cells],
            "foundations": [list(col) for col in self.foundations],
            "tableau": [list(col) for col in self.tableau],
            "suit_to_foundation": dict(self.suit_to_foundation),
            "active_selection": set(self.active_selection),
        }

    def _restore(self, snapshot: dict):
        """Restore state from a snapshot."""
        self.free_cells = snapshot["free_cells"]
        self.foundations = snapshot["foundations"]
        self.tableau = snapshot["tableau"]
        self.suit_to_foundation = snapshot["suit_to_foundation"]
        self.active_selection = snapshot["active_selection"]

    def can_undo(self) -> bool:
        return len(self._history) > 0

    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0

    def undo(self) -> bool:
        """Undo the last move. Returns True if successful."""
        if not self._history:
            return False
        # Save current state to redo stack
        self._redo_stack.append(self._snapshot())
        # Restore previous state
        snapshot = self._history.pop()
        self._restore(snapshot)
        return True

    def redo(self) -> bool:
        """Redo the last undone move. Returns True if successful."""
        if not self._redo_stack:
            return False
        # Save current state to history
        self._history.append(self._snapshot())
        # Restore redo state
        snapshot = self._redo_stack.pop()
        self._restore(snapshot)
        return True

    def reset(self) -> bool:
        """Reset to the initial dealt state by undoing all moves."""
        if not self._history:
            return False
        # Restore the very first snapshot (initial deal)
        initial = self._history[0]
        self._restore(initial)
        # Clear history and redo stack
        self._history.clear()
        self._redo_stack.clear()
        return True

    def select_card(self, card_id: str) -> bool:
        """Select a single card by ID (exclusive mode)"""
        self.active_selection.clear()
        self.active_selection.add(card_id)
        return True

    def clear_selection(self):
        """Clear all selections"""
        self.active_selection.clear()

    def select_stack(self, column: int, start_index: int) -> bool:
        """
        Select stack from start_index to top of column.

        Args:
            column: The column index in tableau
            start_index: Index of card to start selection from (from bottom, index 0 is bottom)

        Returns:
            True if selection made, False otherwise
        """
        if start_index < 0 or start_index >= len(self.tableau[column]):
            return False
        if column < 0 or column >= len(self.tableau):
            return False

        self.active_selection.clear()
        col = self.tableau[column]
        for i in range(start_index, len(col)):
            self.active_selection.add(col[i].id)

        return True

    def clear_selection_on_move(self, card_ids_to_remove: list):
        """Remove specific card IDs from selection (called after valid move)"""
        for card_id in card_ids_to_remove:
            self.active_selection.discard(card_id)

    def deal(self, seed: Optional[int] = None):
        """Deal a new game.

        The seed doubles as the Windows-style "Game #": the same seed always
        produces the same layout, which makes deals shareable and replayable.
        """
        self.tableau = [[] for _ in range(8)]
        self.free_cells = [None, None, None, None]
        self.foundations = [[], [], [], []]
        self.suit_to_foundation = {}
        self._history = []
        self._redo_stack = []
        self.last_moves = []

        if seed is None:
            seed = random.randrange(1, 1_000_001)
        self.seed = int(seed)
        self.game_number = self.seed

        deck = []
        for suit in Card.SUITS:
            for rank in Card.RANKS:
                deck.append(Card(suit, rank))
        random.Random(self.seed).shuffle(deck)

        col = 0
        for card in deck:
            self.tableau[col].append(card)
            col = (col + 1) % 8

        self.foundations = [[], [], [], []]
        self.suit_to_foundation = {}
        for i, suit in enumerate(Card.SUITS):
            self.suit_to_foundation[suit] = i

    def is_selected(self, card_id: str) -> bool:
        """Check if a card by ID is currently selected"""
        return card_id in self.active_selection

    def _note_move(self, source_type, source_idx, target_type, target_idx, card_ids):
        """Record an executed mutation so the UI can animate it step by step."""
        self.last_moves.append(
            {
                "source_type": source_type,
                "source_idx": source_idx,
                "target_type": target_type,
                "target_idx": target_idx,
                "card_ids": list(card_ids),
            }
        )

    def collapse_history(self, mark: int):
        """Collapse every snapshot taken since *mark* into a single undo step.

        A user action can trigger several internal moves (the auto-play
        cascade).  The user expects one Ctrl+Z to undo the whole action, so the
        API marks the history length before the action and collapses the rest.
        """
        if mark < 0 or mark >= len(self._history):
            return
        if len(self._history) > mark + 1:
            self._history = self._history[:mark] + [self._history[mark]]
            self._redo_stack.clear()

    def get_state(self):
        """Return serializable game state."""
        return {
            "gameNumber": self.game_number,
            "seed": self.seed,
            "moveCount": len(self._history),
            "freeCells": [c.to_dict() if c else None for c in self.free_cells],
            "foundations": [[c.to_dict() for c in col] for col in self.foundations],
            "tableau": [[c.to_dict() for c in col] for col in self.tableau],
            "activeSelection": list(self.active_selection),
            "canUndo": self.can_undo(),
            "canRedo": self.can_redo(),
            "win": self.is_win(),
        }

    def move_card(
        self,
        source_type: str,
        source_idx: int,
        target_type: str,
        target_idx: int,
        num_cards: int = 1,
    ) -> bool:
        """
        Validate and execute a move.
        Rules:
        1. Free cell -> tableau: card must be opposite color and 1 rank lower than target top card
        2. Free cell -> foundation: card must match foundation suit, next rank in sequence
        3. Free cell -> free cell: not allowed (target must be empty)
        4. Tableau -> free cell: target must be empty
        5. Tableau -> tableau: top card must be opposite color and 1 rank lower than target
        6. Tableau -> foundation: top card must match foundation suit, next rank
        7. Foundation -> tableau: card must be opposite color and 1 rank lower than target
        8. Foundation -> free cell: target must be empty
        9. Cannot move from empty source or to invalid target
        STACK MOVE RULE: Max cards movable = (free_cells + 1) * 2^(empty_columns)
        """
        _debug(
            f"DEBUG move_card: source_type={source_type}, source_idx={source_idx}, "
            f"target_type={target_type}, target_idx={target_idx}, num_cards={num_cards}"
        )

        # Helper to get top card of a column
        def top_card(col):
            return col[-1] if col else None

        # Helper to check if rank is one less
        def is_one_less(rank1, rank2):
            """Return True if rank1 is exactly one less than rank2."""
            idx1 = Card.RANKS.index(rank1)
            idx2 = Card.RANKS.index(rank2)
            return idx1 == idx2 - 1

        # Helper to check if rank is one more
        def is_one_more(rank1, rank2):
            """Return True if rank1 is exactly one more than rank2."""
            idx1 = Card.RANKS.index(rank1)
            idx2 = Card.RANKS.index(rank2)
            return idx1 == idx2 + 1

        # Validate source
        source_card = None
        source_cards = []

        if source_type == "freecell":
            if source_idx < 0 or source_idx >= 4 or not self.free_cells[source_idx]:
                _debug(
                    f"DEBUG: freecell source validation failed: idx={source_idx}, cell={self.free_cells[source_idx] if 0 <= source_idx < 4 else 'out of range'}"
                )
                return False
            source_card = self.free_cells[source_idx]
            source_cards = [source_card]
            _debug(f"DEBUG: freecell source OK: card={source_card.id if source_card else None}")

        elif source_type == "tableau":
            if source_idx < 0 or source_idx >= 8 or not self.tableau[source_idx]:
                _debug(
                    f"DEBUG: tableau source validation failed: idx={source_idx}, col={self.tableau[source_idx] if 0 <= source_idx < 8 else 'out of range'}"
                )
                return False
            col = self.tableau[source_idx]
            if num_cards > len(col):
                _debug(f"DEBUG: num_cards > len(col): num_cards={num_cards}, len(col)={len(col)}")
                return False
            source_cards = col[-num_cards:]
            source_card = source_cards[0] if num_cards > 1 else source_cards[-1]
            _debug(
                f"DEBUG: tableau source OK: source_cards={[c.id for c in source_cards]}, "
                f"source_card={source_card.id if source_card else None} (checking this card against target)"
            )

        elif source_type == "foundation":
            # Rule: Cards cannot be pulled back from foundations.
            # This is a core FreeCell rule -- once a card is placed on a
            # foundation, it must stay there.
            _debug("DEBUG: foundation source rejected: cards cannot leave foundations")
            return False

        else:
            _debug(f"DEBUG: invalid source_type={source_type}")
            return False

        if source_card is None:
            _debug("DEBUG: source_card is None after source validation")
            return False
        if not source_cards:
            _debug("DEBUG: source_cards is empty after source validation")
            return False

        # Validate target and execute move.
        # We save the snapshot just before the first successful mutation.
        _snapshot_saved = False

        def _save_snapshot():
            nonlocal _snapshot_saved
            if not _snapshot_saved:
                self._history.append(self._snapshot())
                self._redo_stack.clear()
                _snapshot_saved = True

        # Validate target and execute move
        if target_type == "freecell":
            if target_idx < 0 or target_idx >= 4 or self.free_cells[target_idx]:
                _debug(
                    f"DEBUG: freecell target validation failed: idx={target_idx}, cell={self.free_cells[target_idx] if 0 <= target_idx < 4 else 'out of range'}"
                )
                return False  # Free cell must be empty
            if num_cards != 1:
                _debug(f"DEBUG: freecell target: num_cards != 1: num_cards={num_cards}")
                return False  # Can only move one card to free cell
            self._note_move(source_type, source_idx, "freecell", target_idx, [source_card.id])
            _save_snapshot()
            self.free_cells[target_idx] = source_card
            if source_type == "tableau":
                self.tableau[source_idx] = self.tableau[source_idx][:-1]
            elif source_type == "freecell":
                self.free_cells[source_idx] = None
            elif source_type == "foundation":
                self.foundations[source_idx].pop()
            return True

        elif target_type == "tableau":
            if target_idx < 0 or target_idx >= 8:
                _debug(f"DEBUG: tableau target validation failed: idx={target_idx}")
                return False
            target_col = self.tableau[target_idx]
            target_top = top_card(target_col)
            _debug(f"DEBUG: tableau target: target_top={target_top.id if target_top else None}")

            if not target_top:
                _debug("DEBUG: tableau target is empty, skip color/rank check")
                pass
            else:
                if source_card and source_card.color == target_top.color:
                    _debug(
                        f"DEBUG: color check failed: source={source_card.color if source_card else None}, target={target_top.color if target_top else None}"
                    )
                    return False
                if source_card and not is_one_less(source_card.rank, target_top.rank):
                    _debug(
                        f"DEBUG: rank check failed: source_rank={source_card.rank if source_card else None}, target_rank={target_top.rank if target_top else None}"
                    )
                    _debug(
                        f"DEBUG: is_one_less({source_card.rank if source_card else None}, {target_top.rank if target_top else None}) = {is_one_less(source_card.rank, target_top.rank) if source_card and target_top else 'N/A'}"
                    )
                    return False

            # STACK MOVE VALIDATION
            if num_cards > 1:
                for i in range(len(source_cards) - 1):
                    current_card = source_cards[i]
                    next_card = source_cards[i + 1]
                    if current_card is None or next_card is None:
                        _debug("DEBUG: stack consistency failed: found None in source_cards")
                        return False
                    if current_card.color == next_card.color:
                        _debug(
                            f"DEBUG: stack consistency failed: same color between {current_card.id} and {next_card.id}"
                        )
                        return False
                    if not is_one_less(next_card.rank, current_card.rank):
                        _debug(
                            f"DEBUG: stack consistency failed: rank mismatch between {next_card.id} (rank {next_card.rank}) and {current_card.id} (rank {current_card.rank})"
                        )
                        return False

                max_cards = move_capacity(self.free_cells, self.tableau, source_idx, target_idx)
                _debug(f"DEBUG: stack move validation: num_cards={num_cards}, max_cards={max_cards}")
                if num_cards > max_cards:
                    _debug(f"DEBUG: stack move failed: num_cards={num_cards} > max_cards={max_cards}")
                    return False

            self._note_move(
                source_type,
                source_idx,
                "tableau",
                target_idx,
                [c.id for c in source_cards if c is not None],
            )
            _save_snapshot()
            if source_type == "tableau":
                self.tableau[source_idx] = self.tableau[source_idx][:-num_cards]
            elif source_type == "freecell":
                self.free_cells[source_idx] = None
            elif source_type == "foundation":
                self.foundations[source_idx].pop()

            cards_to_move = [c for c in source_cards if c is not None]
            self.tableau[target_idx].extend(cards_to_move)
            return True

        elif target_type == "foundation":
            if target_idx < 0 or target_idx >= 4:
                return False
            f_col = self.foundations[target_idx]
            target_top = top_card(f_col)

            if num_cards != 1:
                return False

            expected_suit_idx = target_idx
            if source_card.suit != Card.SUITS[expected_suit_idx]:
                return False

            if not f_col:
                if source_card.rank != "A":
                    return False
            else:
                if not is_one_more(source_card.rank, f_col[-1].rank):
                    return False

            self._note_move(source_type, source_idx, "foundation", target_idx, [source_card.id])
            _save_snapshot()
            if source_type == "tableau":
                self.tableau[source_idx].pop()
            elif source_type == "freecell":
                self.free_cells[source_idx] = None
            elif source_type == "foundation":
                self.foundations[source_idx].pop()

            self.foundations[target_idx].append(source_card)
            return True

        return False

    def suggest_move(self) -> Optional[dict]:
        """Return one concrete, legal, sensible move for the Hint button.

        Priority: a safe foundation move, then a move that empties or shortens
        a column, then any tableau move, then parking a card in a free cell.
        """
        if self.is_win():
            return None

        foundation_ranks = self._get_foundation_top_ranks()

        # 1. Safe foundation move (free cells first, they are the cheapest).
        for cell_idx, card in enumerate(self.free_cells):
            if card and self._is_safe_to_found(card, foundation_ranks):
                return {
                    "source_type": "freecell",
                    "source_idx": cell_idx,
                    "target_type": "foundation",
                    "target_idx": self.suit_to_foundation[card.suit],
                    "num_cards": 1,
                    "card_ids": [card.id],
                    "reason": f"{card.rank} of {card.suit} can safely go home",
                }
        for col_idx, col in enumerate(self.tableau):
            if col and self._is_safe_to_found(col[-1], foundation_ranks):
                card = col[-1]
                return {
                    "source_type": "tableau",
                    "source_idx": col_idx,
                    "target_type": "foundation",
                    "target_idx": self.suit_to_foundation[card.suit],
                    "num_cards": 1,
                    "card_ids": [card.id],
                    "reason": f"{card.rank} of {card.suit} can safely go home",
                }

        def max_stack(col_idx: int, dst_idx: int) -> int:
            """Longest run at the top of a column that can move to *dst_idx*."""
            col = self.tableau[col_idx]
            if not col:
                return 0
            n = 1
            ranks = Card.RANKS
            while n < len(col):
                upper = col[-n]
                lower = col[-n - 1]
                if upper.color == lower.color:
                    break
                if ranks.index(upper.rank) != ranks.index(lower.rank) - 1:
                    break
                n += 1
            return min(n, move_capacity(self.free_cells, self.tableau, col_idx, dst_idx))

        # 2. Tableau -> tableau moves that expose a card or empty a column.
        best = None
        best_score = -1
        for src in range(8):
            col = self.tableau[src]
            if not col:
                continue
            for dst in range(8):
                if dst == src:
                    continue
                run = max_stack(src, dst)
                card = col[-run]
                target = self.tableau[dst]
                if target:
                    top = target[-1]
                    if card.color == top.color:
                        continue
                    if Card.RANKS.index(card.rank) != Card.RANKS.index(top.rank) - 1:
                        continue
                    score = run + (3 if len(col) == run else 0)
                else:
                    if run == len(col) and len(col) == 1:
                        continue
                    score = run + (5 if len(col) == run else 1)
                if score > best_score:
                    best_score = score
                    best = {
                        "source_type": "tableau",
                        "source_idx": src,
                        "target_type": "tableau",
                        "target_idx": dst,
                        "num_cards": run,
                        "card_ids": [c.id for c in col[-run:]],
                        "reason": f"move {card.rank} of {card.suit} to column {dst + 1}",
                    }
        if best:
            return best

        # 3. Park a tableau card in a free cell (prefer one covering an Ace).
        free_idx = next((i for i, c in enumerate(self.free_cells) if c is None), None)
        if free_idx is not None:
            for col_idx, col in enumerate(self.tableau):
                if not col:
                    continue
                card = col[-1]
                covers_ace = any(c.rank == "A" for c in col[:-1])
                if covers_ace:
                    return {
                        "source_type": "tableau",
                        "source_idx": col_idx,
                        "target_type": "freecell",
                        "target_idx": free_idx,
                        "num_cards": 1,
                        "card_ids": [card.id],
                        "reason": f"free the {card.rank} of {card.suit} to unblock an Ace",
                    }
            for col_idx, col in enumerate(self.tableau):
                if not col:
                    continue
                card = col[-1]
                return {
                    "source_type": "tableau",
                    "source_idx": col_idx,
                    "target_type": "freecell",
                    "target_idx": free_idx,
                    "num_cards": 1,
                    "card_ids": [card.id],
                    "reason": f"park {card.rank} of {card.suit} in a free cell",
                }

        # 4. Free cell -> tableau.
        for cell_idx, card in enumerate(self.free_cells):
            if not card:
                continue
            for dst in range(8):
                col = self.tableau[dst]
                if not col:
                    return {
                        "source_type": "freecell",
                        "source_idx": cell_idx,
                        "target_type": "tableau",
                        "target_idx": dst,
                        "num_cards": 1,
                        "card_ids": [card.id],
                        "reason": f"move {card.rank} of {card.suit} to column {dst + 1}",
                    }
                top = col[-1]
                if card.color != top.color and Card.RANKS.index(card.rank) == Card.RANKS.index(top.rank) - 1:
                    return {
                        "source_type": "freecell",
                        "source_idx": cell_idx,
                        "target_type": "tableau",
                        "target_idx": dst,
                        "num_cards": 1,
                        "card_ids": [card.id],
                        "reason": f"move {card.rank} of {card.suit} to column {dst + 1}",
                    }
        return None

    def _get_foundation_top_ranks(self) -> dict:
        """Return a dict mapping suit -> current top rank index (0-12), or -1 if empty."""
        result = {}
        for suit_idx, suit in enumerate(Card.SUITS):
            f = self.foundations[suit_idx]
            if not f:
                result[suit] = -1
            else:
                result[suit] = Card.RANKS.index(f[-1].rank)
        return result

    def _get_available_cards(self):
        """Return list of (card, source_type, source_idx) for all playable cards.
        Playable = top of a tableau column, or in a free cell.
        Also returns a dict tracking the top card index per tableau column."""
        available = []
        for cell_idx, card in enumerate(self.free_cells):
            if card is not None:
                available.append((card, "freecell", cell_idx))
        for col_idx, col in enumerate(self.tableau):
            if col:
                available.append((col[-1], "tableau", col_idx))
        return available

    def can_dummy_resolve(self) -> bool:
        """
        Determine if the remaining game can be solved without any real decisions.

        Algorithm:
        1. Look at all tableau top-cards and free cell cards.
        2. If any of them is the next card needed for its foundation, virtually move it.
        3. Moving a card from tableau exposes the card below it (which becomes available).
        4. Repeat until either all cards are on foundations (return True),
           or no card is currently movable to a foundation (return False).
        """
        # We need to simulate. Make working copies so we don't modify actual state.
        # Track tableau columns as lists (we only care about the top card).
        tableau_tops = []
        for col in self.tableau:
            # Store the mutable index of the current top card (last element).
            # We'll use an int index into the actual column list.
            if not col:
                tableau_tops.append(-1)  # empty, no card available
            else:
                tableau_tops.append(len(col) - 1)  # index of top card

        free_cells = list(self.free_cells)  # copy

        # Foundation top rank index per suit: -1 = empty (needs Ace)
        foundation_ranks = {}
        for suit_idx, suit in enumerate(Card.SUITS):
            f = self.foundations[suit_idx]
            foundation_ranks[suit] = Card.RANKS.index(f[-1].rank) if f else -1

        # Count total cards not on foundations
        total_on_foundations = sum(len(f) for f in self.foundations)
        total_cards = 52
        max_iterations = total_cards - total_on_foundations

        for _ in range(max_iterations):
            # Collect all currently available cards
            moved = False

            for cell_idx, card in enumerate(free_cells):
                if card is None:
                    continue
                suit = card.suit
                rank_idx = Card.RANKS.index(card.rank)
                next_needed = foundation_ranks[suit] + 1
                if rank_idx == next_needed:
                    # Move to foundation
                    foundation_ranks[suit] = rank_idx
                    free_cells[cell_idx] = None
                    moved = True
                    break

            if moved:
                continue

            for col_idx in range(8):
                top_idx = tableau_tops[col_idx]
                if top_idx < 0:
                    continue  # empty column
                card = self.tableau[col_idx][top_idx]
                suit = card.suit
                rank_idx = Card.RANKS.index(card.rank)
                next_needed = foundation_ranks[suit] + 1
                if rank_idx == next_needed:
                    # Move to foundation
                    foundation_ranks[suit] = rank_idx
                    tableau_tops[col_idx] = top_idx - 1  # expose next card below
                    moved = True
                    break

            if not moved:
                # No card can be moved to any foundation. Stuck.
                return False

        # All cards placed on foundations
        return True

    def dummy_resolve(self) -> list:
        """
        Perform the dummy resolution: move all cards to foundations.
        Returns a list of move dicts representing each move made.
        Each move dict has: source_type, source_idx, target_type, target_idx
        """
        moves = []

        while True:
            moved = False

            # Check free cells
            for cell_idx, card in enumerate(self.free_cells):
                if card is None:
                    continue
                foundation_idx = self.suit_to_foundation[card.suit]
                f = self.foundations[foundation_idx]
                next_rank_idx = len(f)  # 0 for Ace, 1 for 2, etc.
                if Card.RANKS.index(card.rank) == next_rank_idx:
                    # Execute the actual move (with history snapshot)
                    self.move_card("freecell", cell_idx, "foundation", foundation_idx)
                    moves.append(
                        {
                            "source_type": "freecell",
                            "source_idx": cell_idx,
                            "target_type": "foundation",
                            "target_idx": foundation_idx,
                        }
                    )
                    moved = True
                    break

            if moved:
                continue

            # Check tableau top cards
            for col_idx, col in enumerate(self.tableau):
                if not col:
                    continue
                card = col[-1]
                foundation_idx = self.suit_to_foundation[card.suit]
                f = self.foundations[foundation_idx]
                next_rank_idx = len(f)
                if Card.RANKS.index(card.rank) == next_rank_idx:
                    self.move_card("tableau", col_idx, "foundation", foundation_idx)
                    moves.append(
                        {
                            "source_type": "tableau",
                            "source_idx": col_idx,
                            "target_type": "foundation",
                            "target_idx": foundation_idx,
                        }
                    )
                    moved = True
                    break

            if not moved:
                break

        return moves

    def _opposite_colors(self, color: str) -> list:
        """Return the two suits of the opposite color."""
        if color == "red":
            return ["clubs", "spades"]
        else:
            return ["hearts", "diamonds"]

    def partial_resolve(self) -> list:
        """
        Automatic foundation cascade: only Aces and Twos go home by themselves.

        They are the cards a tableau stack never needs as a landing spot, so
        exposing one is never a decision. Every other card waits for the player
        to double-click, drag it to a foundation, or press Space.

        This is a "do until" loop: moving an Ace or Two can expose another one.

        Returns a list of move dicts: {source_type, source_idx, target_type, target_idx}
        """
        moves = []

        while True:
            moved = False
            foundation_ranks = self._get_foundation_top_ranks()

            # Check free cells
            for cell_idx, card in enumerate(self.free_cells):
                if card is None:
                    continue
                if self._is_auto_to_found(card, foundation_ranks):
                    foundation_idx = self.suit_to_foundation[card.suit]
                    self.move_card("freecell", cell_idx, "foundation", foundation_idx)
                    moves.append(
                        {
                            "source_type": "freecell",
                            "source_idx": cell_idx,
                            "target_type": "foundation",
                            "target_idx": foundation_idx,
                        }
                    )
                    moved = True
                    break

            if moved:
                continue

            # Check tableau top cards
            for col_idx, col in enumerate(self.tableau):
                if not col:
                    continue
                card = col[-1]
                if self._is_auto_to_found(card, foundation_ranks):
                    foundation_idx = self.suit_to_foundation[card.suit]
                    self.move_card("tableau", col_idx, "foundation", foundation_idx)
                    moves.append(
                        {
                            "source_type": "tableau",
                            "source_idx": col_idx,
                            "target_type": "foundation",
                            "target_idx": foundation_idx,
                        }
                    )
                    moved = True
                    break

            if not moved:
                break

        return moves

    def _is_auto_to_found(self, card: Card, foundation_ranks: dict) -> bool:
        """Whether a card is automatic, not merely safe.

        The auto-play cascade is deliberately narrow: Aces and Twos are never
        useful in a tableau combination, so they go home as soon as they are
        exposed. The 3..King range is always the player's call, even when the
        old safety rule would have allowed it.
        """
        if card.rank not in ("A", "2"):
            return False
        return foundation_ranks[card.suit] == Card.RANKS.index(card.rank) - 1

    def _is_safe_to_found(self, card: Card, foundation_ranks: dict) -> bool:
        """Check if a card is *safe* to move to its foundation (hint policy).

        This is broader than the auto-play cascade: it decides whether a
        foundation move is worth suggesting to the player. Conditions:
        1. The card must be the next rank needed for its suit
        2. Both opposite-color cards of the previous rank must already
           be on their foundations
        """
        suit = card.suit
        rank_idx = Card.RANKS.index(card.rank)

        # Condition 1: Normal foundation rule
        # The foundation for this suit must be at rank_idx - 1
        if foundation_ranks[suit] != rank_idx - 1:
            return False

        # Condition 2: Safety rule
        # Both opposite-color cards of the previous rank must be on foundations
        # (Aces with rank_idx 0 have no previous rank, so they're always safe)
        if rank_idx == 0:
            return True

        prev_rank_idx = rank_idx - 1
        opposite_suits = self._opposite_colors(card.color)
        for opp_suit in opposite_suits:
            if foundation_ranks[opp_suit] < prev_rank_idx:
                return False

        return True

    def can_partial_resolve(self) -> bool:
        """Check if at least one card would be auto-played to a foundation."""
        if self.is_win():
            return False
        foundation_ranks = self._get_foundation_top_ranks()

        # Check free cells
        for cell_idx, card in enumerate(self.free_cells):
            if card is not None and self._is_auto_to_found(card, foundation_ranks):
                return True

        # Check tableau top cards
        for col in self.tableau:
            if col and self._is_auto_to_found(col[-1], foundation_ranks):
                return True

        return False

    def solvability_status(self) -> dict:
        """
        Analyze the current position and return a solvability assessment.

        Returns a dict with:
        - deadlocked: bool — no legal moves at all
        - noLegalMoves: bool — no card can move anywhere
        - hasBuriedCards: bool — same-suit blocking detected
        - buriedCards: list — specific cards that are buried
        - freeCellsAvailable: int — number of empty free cells
        - emptyColumns: int — number of empty tableau columns
        - blockedCount: int — cards that can't move to foundation or tableau
        - message: str — human-readable assessment
        - solvable: str — 'yes' / 'no' / 'unknown'
        """
        if self.is_win():
            return {
                "deadlocked": False,
                "noLegalMoves": False,
                "hasBuriedCards": False,
                "buriedCards": [],
                "freeCellsAvailable": 0,
                "emptyColumns": 0,
                "blockedCount": 0,
                "message": "Game is won!",
                "solvable": "yes",
            }

        # Count available resources
        free_cells_available = sum(1 for c in self.free_cells if c is None)
        empty_cols = sum(1 for col in self.tableau if not col)

        # Check if any legal move exists
        has_legal_move = self._has_any_legal_move()

        # Check for buried same-suit cards
        buried_cards = self._find_buried_cards()

        # Count blocked cards (can't go to foundation, can't go to another tableau col)
        blocked_count = self._count_blocked_cards()

        # Determine status
        if not has_legal_move:
            return {
                "deadlocked": True,
                "noLegalMoves": True,
                "hasBuriedCards": len(buried_cards) > 0,
                "buriedCards": buried_cards,
                "freeCellsAvailable": free_cells_available,
                "emptyColumns": empty_cols,
                "blockedCount": blocked_count,
                "message": "No legal moves available — game is deadlocked",
                "solvable": "no",
            }

        if buried_cards:
            return {
                "deadlocked": False,
                "noLegalMoves": False,
                "hasBuriedCards": True,
                "buriedCards": buried_cards,
                "freeCellsAvailable": free_cells_available,
                "emptyColumns": empty_cols,
                "blockedCount": blocked_count,
                "message": "Same-suit cards blocking each other — may be unsolvable",
                "solvable": "likely_no",
            }

        # If partial resolve can make progress, position is likely fine
        if self.can_partial_resolve():
            return {
                "deadlocked": False,
                "noLegalMoves": False,
                "hasBuriedCards": False,
                "buriedCards": [],
                "freeCellsAvailable": free_cells_available,
                "emptyColumns": empty_cols,
                "blockedCount": blocked_count,
                "message": "Safe moves available — game is likely solvable",
                "solvable": "likely_yes",
            }

        # Fallback: run the DFS horizon search to see if a sequence of
        # legal moves exists.  This catches positions where cards can
        # be rearranged (e.g. free cell shuffling, tableau re-ordering)
        # to eventually make progress, even if no single card can be
        # safely moved to a foundation right now.
        path = self.has_solvability_path(max_depth=4, max_nodes=5000)
        if path["hasPath"]:
            return {
                "deadlocked": False,
                "noLegalMoves": False,
                "hasBuriedCards": False,
                "buriedCards": [],
                "freeCellsAvailable": free_cells_available,
                "emptyColumns": empty_cols,
                "blockedCount": blocked_count,
                "message": "Game appears still playable (found sequence of moves)",
                "solvable": "likely_yes",
                "pathSearch": path,
            }

        return {
            "deadlocked": False,
            "noLegalMoves": False,
            "hasBuriedCards": len(buried_cards) > 0,
            "buriedCards": buried_cards,
            "freeCellsAvailable": free_cells_available,
            "emptyColumns": empty_cols,
            "blockedCount": blocked_count,
            "message": "No move sequence found — game may be stuck",
            "solvable": "likely_no",
            "pathSearch": path,
        }

    def _has_any_legal_move(self) -> bool:
        """Check if any card can make any legal move (to foundation, tableau, or free cell).

        This is a cheap O(n) check that catches immediate deadlocks.
        """
        # Foundation top cards for quick lookup
        found_tops = self._get_foundation_top_ranks()

        # Check free cell cards
        freecell_cards = [c for c in self.free_cells if c is not None]

        # Check tableau top cards
        tableau_tops = []
        for col in self.tableau:
            if col:
                tableau_tops.append(col[-1])

        all_available = freecell_cards + tableau_tops
        if not all_available:
            return False  # No cards available at all

        # Check if any available card can go to any foundation
        for card in all_available:
            found_idx = self.suit_to_foundation[card.suit]
            if self._can_go_to_foundation(card, found_idx, found_tops):
                return True

        # Check if any available card can go to any tableau column
        for card in all_available:
            for col_idx, col in enumerate(self.tableau):
                if self._can_go_to_tableau(card, col):
                    return True

        # Check if any tableau card can go to a free cell
        free_cell_slots = [i for i, c in enumerate(self.free_cells) if c is None]
        if free_cell_slots and tableau_tops:
            return True  # Any tableau top card can go to a free cell

        return False

    def _can_go_to_foundation(self, card: Card, found_idx: int, found_tops: dict) -> bool:
        """Check if a card can legally move to its foundation."""
        f = self.foundations[found_idx]
        rank_idx = Card.RANKS.index(card.rank)
        if not f:
            return card.rank == "A"
        return rank_idx == Card.RANKS.index(f[-1].rank) + 1

    def _can_go_to_tableau(self, card: Card, target_col: list) -> bool:
        """Check if a card can legally move to a tableau column."""
        if not target_col:
            return True  # Any card can go to an empty column
        top = target_col[-1]
        if card.color == top.color:
            return False
        rank_idx = Card.RANKS.index(card.rank)
        top_idx = Card.RANKS.index(top.rank)
        return rank_idx == top_idx - 1

    def _find_buried_cards(self) -> list:
        """Find cards that are buried by same-suit higher cards in tableau columns.

        A burial is flagged only when progress has been made on all four
        foundations — this avoids false positives from the normal initial state
        where many cards are temporarily immobile.
        """
        # Don't bother checking until all foundations have at least an ace.
        # Before that point, cards being "buried" is normal and expected.
        if any(len(f) == 0 for f in self.foundations):
            return []

        buried = []
        for col in self.tableau:
            if len(col) < 2:
                continue
            for i in range(1, len(col)):
                card = col[i]  # potentially burying card
                found_idx = self.suit_to_foundation[card.suit]
                can_go_found = self._can_go_to_foundation(card, found_idx, self._get_foundation_top_ranks())
                can_go_tableau = any(
                    self._can_go_to_tableau(card, other_col)
                    for j, other_col in enumerate(self.tableau)
                    if j != self.tableau.index(col)
                )
                if can_go_found or can_go_tableau:
                    continue
                for j in range(i):
                    below = col[j]
                    if below.suit == card.suit:
                        card_rank_idx = Card.RANKS.index(card.rank)
                        below_rank_idx = Card.RANKS.index(below.rank)
                        if below_rank_idx < card_rank_idx:
                            if below.id not in buried:
                                buried.append(below.id)
        return buried

    def _count_blocked_cards(self) -> int:
        """Count cards that can't move to foundation AND can't move to any tableau column."""
        count = 0
        all_available = []

        # Free cell cards
        for c in self.free_cells:
            if c is not None:
                all_available.append(c)

        # Tableau top cards
        for col in self.tableau:
            if col:
                all_available.append(col[-1])

        for card in all_available:
            found_idx = self.suit_to_foundation[card.suit]
            can_go_foundation = self._can_go_to_foundation(card, found_idx, self._get_foundation_top_ranks())
            if can_go_foundation:
                continue
            can_go_tableau = False
            for col in self.tableau:
                if self._can_go_to_tableau(card, col):
                    can_go_tableau = True
                    break
            if not can_go_tableau:
                count += 1
        return count

    # ------------------------------------------------------------------
    # DFS Horizon Search
    #
    # Determines whether the current position is "still playable" by
    # searching for a sequence of N legal single-card moves (default 4).
    # The search is:
    #   - Depth-first with backtracking (undo at each step).
    #   - Bounded by a node budget to keep latency predictable.
    #   - Pruned with a visited-state table to avoid loops.
    #   - Pruned by skipping "reverse" moves that immediately undo
    #     the previous move (e.g. freecell 0 -> tableau 2 followed
    #     by tableau 2 -> freecell 0).
    #
    # The search runs on a deep clone of the real game state so the
    # player's undo history is never touched.  This is safe to call
    # at any time, including while the user is actively playing.
    #
    # Future improvements that slot in naturally here:
    #   - Memoization table keyed by (state_fingerprint, remaining_depth)
    #     so identical states are never re-explored across calls.
    #   - Move ordering (foundation moves first, then free-cell dumps,
    #     then tableau-to-tableau) to find success paths faster.
    #   - Incremental state hashing via Zobrist-like technique if the
    #     node count ever needs to grow significantly.
    # ------------------------------------------------------------------

    def _clone(self) -> "GameState":
        """Return a deep copy of this GameState.

        The clone has its own independent tableau, foundations,
        free cells, selection, and undo/redo history.  The undo
        history is empty in the clone because we only need it for
        DFS backtracking (move_card pushes, undo pops).
        """
        g = GameState()
        snap = self._snapshot()
        g._restore(snap)
        # Start with clean undo/redo so the search doesn't inherit
        # any history from the real game.
        g._history = []
        g._redo_stack = []
        return g

    def _state_key(self):
        """Return a hashable fingerprint of the current board layout.

        Used by the DFS visited set to avoid re-exploring the same
        position at the same search depth.  Includes free cells,
        foundations, and tableau columns — everything that matters
        for move legality.
        """
        fc = tuple(c.id if c else None for c in self.free_cells)
        fnd = tuple(tuple(c.id for c in col) for col in self.foundations)
        tab = tuple(tuple(c.id for c in col) for col in self.tableau)
        return (fc, fnd, tab)

    def _get_legal_moves(self) -> List[MoveKey]:
        """Enumerate every legal single-card move in the current position.

        This is a non-mutating scan — it only reads state and never
        calls move_card.  Returns a list of MoveKey tuples
        (src_type, src_idx, tgt_type, tgt_idx).

        NOTE: Stack moves (multi-card tableau-to-tableau) are NOT
        included.  The horizon search is a heuristic for whether the
        position is still playable, and single-card moves dominate
        the branching factor in practice.  Stack moves can be added
        later without changing the algorithm.
        """
        moves: List[MoveKey] = []
        ft = self._get_foundation_top_ranks()

        # From each tableau column top card
        for si, col in enumerate(self.tableau):
            if not col:
                continue
            card = col[-1]
            # To foundation
            fi = self.suit_to_foundation[card.suit]
            if self._can_go_to_foundation(card, fi, ft):
                moves.append(("tableau", si, "foundation", fi))
            # To empty free cell
            for ci, fc in enumerate(self.free_cells):
                if fc is None:
                    moves.append(("tableau", si, "freecell", ci))
            # To another tableau column (opposite color, one rank lower)
            for ti, tc in enumerate(self.tableau):
                if ti != si and self._can_go_to_tableau(card, tc):
                    moves.append(("tableau", si, "tableau", ti))

        # From each free cell
        for ci, card in enumerate(self.free_cells):
            if card is None:
                continue
            # To foundation
            fi = self.suit_to_foundation[card.suit]
            if self._can_go_to_foundation(card, fi, ft):
                moves.append(("freecell", ci, "foundation", fi))
            # To tableau
            for ti, tc in enumerate(self.tableau):
                if self._can_go_to_tableau(card, tc):
                    moves.append(("freecell", ci, "tableau", ti))

        return moves

    @staticmethod
    def _is_reverse_move(move_a: Optional[MoveKey], move_b: Optional[MoveKey]) -> bool:
        """Return True if *move_b* is the exact reverse of *move_a*.

        Example:  ('freecell', 0, 'tableau', 2)  and
                  ('tableau', 2, 'freecell', 0)  are reverses.

        This prevents the DFS from wasting time on pointless
        back-and-forth sequences (parking a card in a free cell
        and immediately pulling it back).
        """
        if move_a is None or move_b is None:
            return False
        return move_a[0] == move_b[2] and move_a[1] == move_b[3] and move_a[2] == move_b[0] and move_a[3] == move_b[1]

    def _dfs_search(
        self,
        depth: int,
        max_depth: int,
        max_nodes: int,
        visited: set,
        last_move: Optional[MoveKey],
        node_count: List[int],
    ) -> bool:
        """Recursive DFS horizon search.

        Args:
            depth: Current search depth (0 = root position).
            max_depth: Target number of moves to look ahead.
            max_nodes: Total node budget (stops search when exceeded).
            visited: Set of (state_key, depth) tuples already explored.
            last_move: The MoveKey taken to reach this depth (None at root).
            node_count: Mutable counter [n] so the budget is shared across
                        all recursive calls.

        Returns:
            True if a sequence of exactly *max_depth* legal moves exists
            starting from the current position.
        """
        node_count[0] += 1
        if node_count[0] > max_nodes:
            return False  # Exhausted exploration budget

        if depth >= max_depth:
            return True  # Found a sequence of the required length

        key = (self._state_key(), depth)
        if key in visited:
            return False  # Already explored this state at this depth
        visited.add(key)

        moves = self._get_legal_moves()
        for move in moves:
            # Prune: don't undo the previous move immediately
            if self._is_reverse_move(last_move, move):
                continue

            if self.move_card(*move):
                found = self._dfs_search(
                    depth + 1,
                    max_depth,
                    max_nodes,
                    visited,
                    move,
                    node_count,
                )
                self.undo()
                if found:
                    return True

        return False

    def has_solvability_path(
        self,
        max_depth: int = 4,
        max_nodes: int = 5000,
    ) -> dict:
        """Check whether the current position has a sequence of legal
        moves of length *max_depth*.

        The search runs on a deep clone so the real game is never
        modified.  Returns a dict with:

          hasPath       — True if at least one sequence was found.
          depth         — The *max_depth* that was searched.
          nodesExplored — How many states were visited (useful for
                          diagnostics and tuning).

        A result of ``hasPath=False`` means the search could not find
        *max_depth* consecutive legal moves within the node budget.
        It is NOT a proof of unsolvability — just a strong heuristic
        that the position may be stuck.

        Conversely, ``hasPath=True`` means there exists at least one
        way to make *max_depth* consecutive legal moves, which is a
        strong indicator the position is still playable.
        """
        if self.is_win():
            return {
                "hasPath": True,
                "depth": max_depth,
                "nodesExplored": 0,
            }

        # Quick early exit: if there are zero legal moves, no path exists.
        if not self._has_any_legal_move():
            return {
                "hasPath": False,
                "depth": max_depth,
                "nodesExplored": 0,
            }

        clone = self._clone()
        visited: set = set()
        node_count: List[int] = [0]

        has_path = clone._dfs_search(
            0,
            max_depth,
            max_nodes,
            visited,
            None,
            node_count,
        )

        return {
            "hasPath": has_path,
            "depth": max_depth,
            "nodesExplored": node_count[0],
        }

    def is_win(self) -> bool:
        """Check if all foundations have 13 cards (complete)."""
        return all(len(f) == 13 for f in self.foundations)


# ---------------------------------------------------------------------------
# Stateless protocol
#
# The server keeps no game. Every request carries the deal's seed and the
# ordered list of user actions played so far; the engine replays them, applies
# the requested change and returns the resulting list. A client can forge the
# list but cannot forge a board: every replayed step goes through move_card(),
# so a position the engine would refuse to reach fails the replay.
#
# This is what makes one deployment safe for several people: two browsers, two
# tabs or two replicas never share a board, and a restart costs nothing.
# ---------------------------------------------------------------------------

MAX_ACTIONS = 400  # user actions per request; a full game needs well under 200
MAX_AUTO_STEPS = 60  # auto-play cascade recorded per user action
MAX_SEED = 999_999
MAX_BODY_BYTES = 512 * 1024
MAX_PATH_DEPTH = 12
MAX_PATH_NODES = 20_000

PILE_TYPES = {"freecell", "tableau", "foundation"}


class StrictModel(BaseModel):
    """Unknown fields are refused, so an outdated client fails loudly.

    Silently ignoring a board a client sent (the v1 shape) is worse than
    rejecting it: the player would lose their game and see a fresh deal.
    """

    model_config = ConfigDict(extra="forbid")


class MoveSpec(StrictModel):
    """One atomic move, as the engine records it."""

    source_type: str
    source_idx: int
    target_type: str
    target_idx: int
    num_cards: int = 1

    @field_validator("source_type", "target_type")
    @classmethod
    def _known_pile(cls, value: str) -> str:
        if value not in PILE_TYPES:
            raise ValueError(f"unknown pile type: {value!r}")
        return value

    @field_validator("source_idx", "target_idx")
    @classmethod
    def _pile_index(cls, value: int) -> int:
        if not 0 <= value <= 7:
            raise ValueError("pile index out of range")
        return value

    @field_validator("num_cards")
    @classmethod
    def _card_count(cls, value: int) -> int:
        if not 1 <= value <= 13:
            raise ValueError("num_cards out of range")
        return value


class Action(StrictModel):
    """One user action: the move plus the auto-play cascade it triggered."""

    move: MoveSpec
    auto: List[MoveSpec] = Field(default_factory=list, max_length=MAX_AUTO_STEPS)


class GameRef(StrictModel):
    """Everything needed to rebuild a position: the deal and what was played."""

    seed: int = Field(ge=0, le=MAX_SEED)
    steps: List[Action] = Field(default_factory=list, max_length=MAX_ACTIONS)


class DealRequest(StrictModel):
    seed: Optional[int] = Field(default=None, ge=0, le=MAX_SEED)


class MoveRequest(GameRef):
    move: MoveSpec
    auto_play: bool = True


class RedoRequest(GameRef):
    # Optional so a client that lost its redo stack gets a clear 400 instead of
    # a validation error: "nothing to redo" is an answer, not malformed input.
    action: Optional[Action] = None


class PathRequest(GameRef):
    depth: int = Field(default=4, ge=1, le=MAX_PATH_DEPTH)
    max_nodes: int = Field(default=5000, ge=1, le=MAX_PATH_NODES)


class ResultSubmission(StrictModel):
    """A finished game offered to the records store.

    The server recomputes ``moves`` from ``steps`` and re-plays the list, so the
    only thing this request *claims* is its name and its elapsed time. Time is
    stored unverified: the protocol is stateless, so the server never saw the
    game start.
    """

    name: str = Field(min_length=1, max_length=64)
    seed: int = Field(ge=0, le=MAX_SEED)
    steps: List[Action] = Field(min_length=1, max_length=MAX_ACTIONS)
    elapsed_ms: int = Field(ge=0, le=records.MAX_ELAPSED_MS)
    hints_used: Optional[int] = Field(default=None, ge=0, le=10_000)
    undos: Optional[int] = Field(default=None, ge=0, le=10_000)

    @field_validator("name")
    @classmethod
    def _known_name(cls, value: str) -> str:
        return records.normalise_name(value)


class SeedQuery(StrictModel):
    seed: int = Field(ge=0, le=MAX_SEED)
    name: Optional[str] = None

    @field_validator("name")
    @classmethod
    def _optional_name(cls, value: Optional[str]) -> Optional[str]:
        return records.normalise_name(value) if value else None


class PlayerQuery(StrictModel):
    name: str = Field(min_length=1, max_length=64)

    @field_validator("name")
    @classmethod
    def _known_name(cls, value: str) -> str:
        return records.normalise_name(value)


def _spec(step: dict) -> MoveSpec:
    """Turn a recorded engine step into something the next request can replay.

    ``_note_move`` records the cards of a mutation but not ``num_cards``: a
    moved run is exactly its card list and every single-card move has one card,
    so the length is the count.
    """
    return MoveSpec(
        source_type=step["source_type"],
        source_idx=step["source_idx"],
        target_type=step["target_type"],
        target_idx=step["target_idx"],
        num_cards=len(step["card_ids"]),
    )


def _play(game: GameState, spec: MoveSpec) -> dict:
    """Apply one atomic move and return the step the engine recorded for it."""
    game.last_moves = []
    ok = game.move_card(spec.source_type, spec.source_idx, spec.target_type, spec.target_idx, spec.num_cards)
    steps = game.last_moves
    game.last_moves = []
    if not ok or len(steps) != 1:
        raise HTTPException(
            400,
            f"Illegal move {spec.source_type}:{spec.source_idx} -> {spec.target_type}:{spec.target_idx}",
        )
    return steps[0]


def _apply_action(game: GameState, action: Action) -> None:
    _play(game, action.move)
    for step in action.auto:
        _play(game, step)


def _replay(seed: int, steps: List[Action]) -> GameState:
    """Rebuild a position from its deal and its action list."""
    game = GameState()
    game.deal(seed)
    game.last_moves = []
    for action in steps:
        _apply_action(game, action)
    return game


def _user_action(game: GameState, spec: MoveSpec, auto_play: bool) -> tuple[Action, list]:
    """Play a user move plus the cascade it triggers.

    The cascade is recorded verbatim in the action, so replaying the list later
    reproduces the same board even if ``partial_resolve`` is tuned in between.
    """
    primary = _play(game, spec)
    animation = [{**primary, "auto": False}]
    auto: List[MoveSpec] = []

    if auto_play:
        game.last_moves = []
        game.partial_resolve()
        if game.can_dummy_resolve():
            game.dummy_resolve()
        for step in game.last_moves:
            auto.append(_spec(step))
            animation.append({**step, "auto": True})
        game.last_moves = []

    return Action(move=spec, auto=auto), animation


def _payload(game: GameState, steps: List[Action], **extra) -> dict:
    """State plus the action list the client must send back next time."""
    payload = game.get_state()
    payload["moveCount"] = len(steps)
    payload["canUndo"] = len(steps) > 0
    payload["canRedo"] = False  # the redo stack lives in the browser
    payload["steps"] = [action.model_dump() for action in steps]
    payload.update(extra)
    return payload


# ----------------------
# API Endpoints
# ----------------------


@app.get("/api/health")
def health():
    """Liveness probe: no game state involved, safe for a container check."""
    return {"ok": True, "version": APP_VERSION}


@app.post("/api/deal")
def deal_game(req: Optional[DealRequest] = None):
    """Deal a new game, optionally from a reproducible seed / game number."""
    seed = req.seed if req and req.seed is not None else random.randint(1, MAX_SEED)
    game = GameState()
    game.deal(seed)
    return _payload(game, [], moves=[])


@app.post("/api/restore")
def restore(ref: GameRef):
    """Rebuild a saved position (session resume). Invalid lists are rejected."""
    game = _replay(ref.seed, ref.steps)
    return _payload(game, ref.steps)


@app.post("/api/move")
def make_move(req: MoveRequest):
    """Apply a move to the replayed position. Returns the new state and steps."""
    game = _replay(req.seed, req.steps)
    action, animation = _user_action(game, req.move, req.auto_play)
    steps = [*req.steps, action]
    return _payload(game, steps, moves=animation)


@app.post("/api/undo")
def undo_move(ref: GameRef):
    """Drop the last user action (and its cascade) and replay the rest."""
    if not ref.steps:
        raise HTTPException(400, "Nothing to undo")
    steps = ref.steps[:-1]
    game = _replay(ref.seed, steps)
    return _payload(game, steps, undone=ref.steps[-1].model_dump())


@app.post("/api/redo")
def redo_move(req: RedoRequest):
    """Re-apply an action the client undid, validated against the position."""
    if req.action is None:
        raise HTTPException(400, "Nothing to redo")
    game = _replay(req.seed, req.steps)
    _apply_action(game, req.action)
    steps = [*req.steps, req.action]
    return _payload(game, steps)


@app.post("/api/hint")
def hint(ref: GameRef):
    """Return one concrete recommended move, plus a human-readable reason."""
    game = _replay(ref.seed, ref.steps)
    move = game.suggest_move()
    if not move:
        return {"move": None, "message": "No legal moves left."}
    return {"move": move, "message": move.get("reason", "")}


@app.post("/api/check-win")
def check_win(ref: GameRef):
    """Check if the position is won."""
    return {"win": _replay(ref.seed, ref.steps).is_win()}


@app.post("/api/can-auto-resolve")
def can_auto_resolve(ref: GameRef):
    """Check if the remaining game can be finished without decisions."""
    game = _replay(ref.seed, ref.steps)
    if game.is_win():
        return {"canAutoResolve": False, "reason": "already_won"}
    return {"canAutoResolve": game.can_dummy_resolve()}


@app.post("/api/auto-resolve")
def auto_resolve(ref: GameRef):
    """Finish the game when no decisions remain. Recorded as one action."""
    game = _replay(ref.seed, ref.steps)
    if game.is_win():
        raise HTTPException(400, "Game already won")
    if not game.can_dummy_resolve():
        raise HTTPException(400, "Cannot auto-resolve: cards are blocked")

    game.last_moves = []
    game.dummy_resolve()
    recorded = game.last_moves
    game.last_moves = []
    if not recorded:
        raise HTTPException(400, "Cannot auto-resolve: nothing to move")

    action = Action(move=_spec(recorded[0]), auto=[_spec(step) for step in recorded[1:]])
    steps = [*ref.steps, action]
    animation = [{**recorded[0], "auto": False}, *[{**step, "auto": True} for step in recorded[1:]]]
    return _payload(game, steps, moves=animation, autoResolveMoves=animation)


@app.post("/api/can-partial-resolve")
def can_partial_resolve(ref: GameRef):
    """Check if at least one card can be safely moved to a foundation."""
    return {"canPartialResolve": _replay(ref.seed, ref.steps).can_partial_resolve()}


@app.post("/api/partial-resolve")
def partial_resolve(ref: GameRef):
    """Play every safe foundation move. Recorded as one action."""
    game = _replay(ref.seed, ref.steps)
    if game.is_win():
        raise HTTPException(400, "Game already won")

    game.last_moves = []
    game.partial_resolve()
    recorded = game.last_moves
    game.last_moves = []
    if not recorded:
        return _payload(game, ref.steps, moves=[], partialResolveMoves=[], partialResolveCount=0)

    action = Action(move=_spec(recorded[0]), auto=[_spec(step) for step in recorded[1:]])
    steps = [*ref.steps, action]
    animation = [{**recorded[0], "auto": False}, *[{**step, "auto": True} for step in recorded[1:]]]
    return _payload(
        game,
        steps,
        moves=animation,
        partialResolveMoves=animation,
        partialResolveCount=len(animation),
    )


@app.post("/api/solvability-status")
def solvability_status(ref: GameRef):
    """Analyze the replayed position and return a solvability assessment."""
    return _replay(ref.seed, ref.steps).solvability_status()


@app.post("/api/solvability-path")
def solvability_path(req: PathRequest):
    """Run a bounded horizon search from the replayed position.

    ``depth`` and ``max_nodes`` are clamped by the request model so a public
    caller cannot turn a hint into a CPU burn.
    """
    game = _replay(req.seed, req.steps)
    return game.has_solvability_path(max_depth=req.depth, max_nodes=req.max_nodes)


# ----------------------
# Records (optional, off unless FREECELL_DB points at a writable file)
#
# A record is not a game: the engine re-plays the submitted action list and only
# a position the rules call won is stored. The database is derived data, and no
# endpoint above may touch it.
# ----------------------


def _is_won(game: GameState) -> bool:
    """The engine's verdict, isolated so a test can stub only the verdict.

    The replay that validates the action list always runs: an acceptance test
    may claim a position is won without playing 52 cards, but it cannot smuggle
    an illegal move past ``move_card``.
    """
    return game.is_win()


def _with_records(action):
    """Run ``action(store)``, mapping "records are off/broken" to a clear 503."""
    try:
        store = records.get_records()
    except RecordsDisabledError as exc:
        raise HTTPException(503, "Records are disabled on this instance") from exc
    except RecordsUnavailableError as exc:
        _debug("records unavailable:", exc)
        raise HTTPException(503, "Records are unavailable right now") from exc
    try:
        return action(store)
    except RecordsUnavailableError as exc:
        _debug("records unavailable:", exc)
        raise HTTPException(503, "Records are unavailable right now") from exc


@app.get("/api/records/status")
def records_status():
    """Whether this instance records results. Never opens the database."""
    return {"enabled": records.enabled()}


@app.post("/api/results")
def submit_result(req: ResultSubmission):
    """Store a finished game. The replay decides whether it is one."""
    game = _replay(req.seed, req.steps)
    if not _is_won(game):
        raise HTTPException(400, "This action list does not win the game")
    steps = [action.model_dump() for action in req.steps]
    return _with_records(
        lambda store: store.record(
            name=req.name,
            seed=req.seed,
            steps=steps,
            elapsed_ms=req.elapsed_ms,
            hints_used=req.hints_used,
            undos=req.undos,
        )
    )


@app.post("/api/seed-history")
def seed_history(req: SeedQuery):
    """What has been recorded about one deal: totals, best run, your own."""
    return _with_records(lambda store: store.seed_history(req.seed, name=req.name))


@app.post("/api/players/lookup")
def player_lookup(req: PlayerQuery):
    """One player's aggregate and most recent games."""
    summary = _with_records(lambda store: store.player(req.name))
    if summary is None:
        raise HTTPException(404, "No records for that name yet")
    return summary


@app.get("/api/leaderboard/{board}")
def leaderboard(board: str, limit: int = 10):
    """One row per player: best game (moves) or games solved (games)."""
    if board not in records.BOARDS:
        raise HTTPException(404, f"Unknown board: {board}")
    return _with_records(lambda store: store.leaderboard(board, limit=limit))


# ---------------------------------------------------------------------------
# Hardening
#
# The app is deployed behind a reverse proxy on a LAN or on the internet, with
# no accounts of its own. What it can do without one: bound request cost, cap
# the body, refuse to be framed, and not leak a shared board (it has none).
# Authentication, TLS and per-user policy belong to the proxy in front.
# ---------------------------------------------------------------------------

RATE_LIMIT = int(os.environ.get("FREECELL_RATE_LIMIT", "240"))  # requests/minute per client
# Submissions are rarer than moves and cost a replay, so they get their own
# bucket: one player finishing 12 games in a minute is a bot, not a person.
RESULT_RATE_LIMIT = int(os.environ.get("FREECELL_RESULT_RATE", "12"))
TRUST_PROXY = bool(os.environ.get("FREECELL_TRUST_PROXY"))

CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
    "connect-src 'self'; font-src 'self'; media-src 'none'; object-src 'none'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)
# The app has no build step, so asset URLs are not content-hashed. Anything a
# browser caches heuristically (ETag + Last-Modified with no Cache-Control is
# enough for that) can then survive an upgrade and talk to a newer API with the
# older protocol: every move comes back 422. `no-cache` forces a revalidation,
# which the ETag answers with a 304 - a few hundred bytes, and no stale clients.
CACHE_HEADERS = {
    "Cache-Control": "no-cache",
}

SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
}

_hits: dict = {}
_hits_lock = threading.Lock()
_result_hits: dict = {}
_result_hits_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    """Client identity for rate limiting.

    ``X-Forwarded-For`` is only believed when FREECELL_TRUST_PROXY is set,
    because any client can send that header. Behind the proxy, set it.
    """
    if TRUST_PROXY:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _sliding_window(hits: dict, lock: threading.Lock, ip: str, limit: int) -> bool:
    """Sliding one-minute window per client. Cheap, in-process, no dependency."""
    now = time.monotonic()
    with lock:
        window = [t for t in hits.get(ip, ()) if now - t < 60.0]
        if len(window) >= limit:
            hits[ip] = window
            return False
        window.append(now)
        hits[ip] = window
        if len(hits) > 4096:  # keep the table bounded under address churn
            hits.pop(next(iter(hits)))
    return True


def _allow(ip: str) -> bool:
    if not RATE_LIMIT:
        return True
    return _sliding_window(_hits, _hits_lock, ip, RATE_LIMIT)


def _allow_result(ip: str) -> bool:
    if not RESULT_RATE_LIMIT:
        return True
    return _sliding_window(_result_hits, _result_hits_lock, ip, RESULT_RATE_LIMIT)


@app.middleware("http")
async def _guard(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.url.path != "/api/health":
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
            return JSONResponse({"detail": "request too large"}, status_code=413)
        limiter = _allow_result if request.url.path == "/api/results" else _allow
        if not limiter(_client_ip(request)):
            return JSONResponse({"detail": "too many requests"}, status_code=429, headers={"Retry-After": "5"})

    response = await call_next(request)
    for headers in (CACHE_HEADERS, SECURITY_HEADERS):
        for name, value in headers.items():
            response.headers.setdefault(name, value)
    # Lets `curl -I` answer "which version is actually serving this?".
    response.headers.setdefault("X-App-Version", APP_VERSION)
    https = request.url.scheme == "https" or (
        TRUST_PROXY and request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"
    )
    if https:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


# Serve static frontend files from root
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
