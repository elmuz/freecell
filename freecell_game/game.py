"""
FreeCell Solitaire - Core Game Logic
Implements classic FreeCell rules with proper move validation.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Card:
    """Represents a playing card"""

    rank: int  # 1=A, 2-10, 11=J, 12=Q, 13=K
    suit: int  # 0=Clubs, 1=Diamonds, 2=Hearts, 3=Spades

    def __repr__(self) -> str:
        rank_str = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"][
            self.rank - 1
        ]
        suit_str = ["♣", "♦", "♥", "♠"][self.suit]
        return f"{rank_str}{suit_str}"

    @property
    def color(self) -> str:
        """Return 'red' for Diamonds/Hearts, 'black' for Clubs/Spades"""
        return "red" if self.suit in (1, 2) else "black"

    @property
    def is_red(self) -> bool:
        return self.suit in (1, 2)

    @property
    def symbol(self) -> str:
        """Return string representation like 'A♣', 'K♦'"""
        rank_str = {1: "A", 11: "J", 12: "Q", 13: "K"}.get(self.rank, str(self.rank))
        suit_str = ["♣", "♦", "♥", "♠"][self.suit]
        return rank_str + suit_str

    def to_dict(self) -> dict:
        return {
            "rank": self.rank,
            "suit": self.suit,
            "symbol": repr(self),
            "color": self.color,
        }


@dataclass
class GameState:
    """Represents the complete state of a FreeCell game"""

    tableau: list[list[Card]] = field(default_factory=lambda: [[] for _ in range(8)])
    free_cells: list[Optional[Card]] = field(default_factory=lambda: [None] * 4)
    foundations: list[list[Card]] = field(
        default_factory=lambda: [[] for _ in range(4)]
    )
    move_history: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "tableau": [[c.to_dict() for c in col] for col in self.tableau],
            "free_cells": [c.to_dict() if c else None for c in self.free_cells],
            "foundations": [[c.to_dict() for c in f] for f in self.foundations],
            "move_count": len(self.move_history),
            "won": self.is_won(),
        }

    def is_won(self) -> bool:
        """Check if all cards are in foundations"""
        return all(len(f) == 13 for f in self.foundations)

    def can_move_to_foundation(self, card: Card) -> Optional[int]:
        """Check if card can be placed on a foundation. Returns foundation index or None."""
        # Actually, foundations are organized by suit: 0=Clubs, 1=Diamonds, 2=Hearts, 3=Spades
        # Card goes to foundation matching its suit
        target_foundation = self.foundations[card.suit]
        target_foundation = self.foundations[card.suit]
        expected_rank = len(target_foundation) + 1  # A=1, 2=2, etc.

        if card.rank == expected_rank:
            return card.suit
        return None

    def can_move_to_tableau(self, card: Card, col_idx: int) -> bool:
        """Check if card can be placed on the given tableau column"""
        col = self.tableau[col_idx]
        if not col:
            return True  # Empty column, any card can go
        top_card = col[-1]
        # Must alternate colors and be one rank lower
        return card.color != top_card.color and card.rank == top_card.rank - 1

    def get_free_cell_count(self) -> int:
        """Count empty free cells"""
        return sum(1 for c in self.free_cells if c is None)

    def get_empty_tableau_count(self) -> int:
        """Count empty tableau columns"""
        return sum(1 for col in self.tableau if not col)

    def max_stack_move(self) -> int:
        """Maximum number of cards that can be moved as a stack"""
        empty_cells = self.get_free_cell_count()
        empty_cols = self.get_empty_tableau_count()
        # Formula: (empty_cells + 1) * 2^empty_cols
        return (
            (empty_cells + 1) * (2**empty_cols) if empty_cols > 0 else (empty_cells + 1)
        )


def create_deck() -> list[Card]:
    """Create a standard 52-card deck"""
    return [Card(rank, suit) for suit in range(4) for rank in range(1, 14)]


def shuffle_deck(deck: list[Card]) -> list[Card]:
    """Return a shuffled copy of the deck"""
    shuffled = deck.copy()
    random.shuffle(shuffled)
    return shuffled


def deal_cards(deck: list[Card]) -> list[list[Card]]:
    """
    Deal cards to 8 tableau columns.
    First 4 columns get 7 cards, last 4 get 6 cards (total 52).
    """
    tableau = [[] for _ in range(8)]
    col = 0
    for card in deck:
        tableau[col].append(card)
        col = (col + 1) % 8
    return tableau


def new_game() -> GameState:
    """Start a new game with shuffled deck"""
    deck = create_deck()
    shuffled = shuffle_deck(deck)
    tableau = deal_cards(shuffled)
    return GameState(tableau=tableau)


def move_stack(
    state: GameState, from_col: int, to_col: int, num_cards: int
) -> tuple[bool, str]:
    """
    Move a stack of cards from one tableau column to another.

    In FreeCell, you can move multiple cards if you have enough free cells/empty columns.
    Formula: max_cards = (free_cells + 1) * 2^(empty_cols)

    This function:
    1. Validates the stack is valid (alternating colors, descending ranks)
    2. Checks if the move is allowed
    3. Performs the move
    """
    # Validate source column
    if not (0 <= from_col < 8) or len(state.tableau[from_col]) < num_cards:
        return False, "Invalid source column or not enough cards"

    # Get the stack
    stack_start = len(state.tableau[from_col]) - num_cards
    stack = state.tableau[from_col][stack_start:]

    # Validate stack (alternating colors, descending ranks)
    for i in range(len(stack) - 1):
        if (
            stack[i].color == stack[i + 1].color
            or stack[i].rank != stack[i + 1].rank + 1
        ):
            return False, "Invalid stack: must alternate colors and descend in rank"

    # Check if destination can accept the bottom card of stack
    bottom_card = stack[-1]
    dest_col = state.tableau[to_col]
    if dest_col:
        top_dest = dest_col[-1]
        if bottom_card.color == top_dest.color or bottom_card.rank != top_dest.rank + 1:
            return False, f"Cannot place {bottom_card} on {top_dest}"

    # Check if move is allowed (enough free cells/empty columns)
    max_movable = state.max_stack_move()
    if num_cards > max_movable:
        return (
            False,
            f"Can only move {max_movable} cards with current free cells/empty columns",
        )

    # Perform the move - pop from source, append to destination
    moved_cards = []
    for _ in range(num_cards):
        moved_cards.append(state.tableau[from_col].pop())

    # Cards were popped from top, so reverse to maintain order
    moved_cards.reverse()
    state.tableau[to_col].extend(moved_cards)

    state.move_history.append(
        {
            "from": ("tableau", from_col),
            "to": ("tableau", to_col),
            "cards": [repr(c) for c in moved_cards],
            "num_cards": num_cards,
        }
    )

    return True, f"Moved {num_cards} cards from column {from_col} to {to_col}"


def move_card(
    state: GameState, from_type: str, from_idx: int, to_type: str, to_idx: int
) -> tuple[bool, str]:
    """
    Attempt to move a card from one location to another.

    from_type/to_type: 'tableau', 'freecell', 'foundation'
    Returns: (success, message)
    """
    # Validate source and get the card
    card: Card | None = None
    if from_type == "tableau":
        if not (0 <= from_idx < 8) or not state.tableau[from_idx]:
            return False, "Invalid source tableau column"
        card = state.tableau[from_idx][-1]
    elif from_type == "freecell":
        if not (0 <= from_idx < 4) or state.free_cells[from_idx] is None:
            return False, "Invalid source free cell"
        card = state.free_cells[from_idx]
    elif from_type == "foundation":
        if not (0 <= from_idx < 4) or not state.foundations[from_idx]:
            return False, "Invalid source foundation"
        card = state.foundations[from_idx][-1]
    else:
        return False, "Invalid source type"

    if card is None:
        return False, "Could not get card from source"

    # Validate destination and perform move
    if to_type == "foundation":
        if not (0 <= to_idx < 4):
            return False, "Invalid foundation index"
        if card.suit != to_idx:
            return False, "Card must go to matching suit foundation"
        foundation = state.foundations[to_idx]
        expected_rank = len(foundation) + 1
        if card.rank != expected_rank:
            return False, f"Expected rank {expected_rank}, got {card.rank}"
        # Move card
        _remove_card(state, from_type, from_idx)
        foundation.append(card)
        state.move_history.append(
            {"from": (from_type, from_idx), "to": (to_type, to_idx), "card": repr(card)}
        )
        return True, f"Moved {card} to foundation"

    elif to_type == "tableau":
        if not (0 <= to_idx < 8):
            return False, "Invalid tableau column"
        col = state.tableau[to_idx]
        if col:
            top = col[-1]
            if card.color == top.color or card.rank != top.rank - 1:
                return False, f"Cannot place {card} on {top}"
        # Move card
        _remove_card(state, from_type, from_idx)
        col.append(card)
        state.move_history.append(
            {"from": (from_type, from_idx), "to": (to_type, to_idx), "card": repr(card)}
        )
        return True, f"Moved {card} to tableau column {to_idx}"

    elif to_type == "freecell":
        if not (0 <= to_idx < 4):
            return False, "Invalid free cell index"
        if state.free_cells[to_idx] is not None:
            return False, "Free cell already occupied"
        # Move card
        _remove_card(state, from_type, from_idx)
        state.free_cells[to_idx] = card
        state.move_history.append(
            {"from": (from_type, from_idx), "to": (to_type, to_idx), "card": repr(card)}
        )
        return True, f"Moved {card} to free cell {to_idx}"

    return False, "Invalid destination type"


def _remove_card(state: GameState, from_type: str, from_idx: int):
    """Remove a card from its source location"""
    if from_type == "tableau":
        state.tableau[from_idx].pop()
    elif from_type == "freecell":
        state.free_cells[from_idx] = None
    elif from_type == "foundation":
        state.foundations[from_idx].pop()


def undo_move(state: GameState) -> tuple[bool, str]:
    """Undo the last move"""
    if not state.move_history:
        return False, "No moves to undo"

    last_move = state.move_history.pop()
    from_type, from_idx = last_move["from"]
    to_type, to_idx = last_move["to"]
    card_symbol = last_move["card"]

    # Reverse the move
    if to_type == "foundation":
        state.foundations[to_idx].pop()
    elif to_type == "tableau":
        state.tableau[to_idx].pop()
    elif to_type == "freecell":
        state.free_cells[to_idx] = None

    # Restore card to original location
    # We need to find the card - for simplicity, recreate from symbol
    # In production, we'd store the actual card object
    card = _card_from_symbol(card_symbol)
    if from_type == "tableau":
        state.tableau[from_idx].append(card)
    elif from_type == "freecell":
        state.free_cells[from_idx] = card
    elif from_type == "foundation":
        state.foundations[from_idx].append(card)

    return True, f"Undid move of {card_symbol}"


def _card_from_symbol(symbol: str) -> Card:
    """Recreate a Card from its string representation"""
    rank_str = symbol[:-1]
    suit_str = symbol[-1]

    rank_map = {"A": 1, "J": 11, "Q": 12, "K": 13}
    rank = int(rank_str) if rank_str.isdigit() else rank_map[rank_str]

    suit_map = {"♣": 0, "♦": 1, "♥": 2, "♠": 3}
    suit = suit_map[suit_str]

    return Card(rank, suit)
