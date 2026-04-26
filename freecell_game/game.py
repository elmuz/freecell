
"""
FreeCell Solitaire - Core Game Logic
Classic Windows 3.1 FreeCell implementation.
"""

from __future__ import annotations

from typing import Any, List, Tuple


class Suit:
    """Card suits: Clubs, Diamonds, Hearts, Spades"""
    CLUBS = 1
    DIAMONDS = 2
    HEARTS = 3
    SPADES = 4

    names = ["CLUBS", "DIAMONDS", "HEARTS", "SPADES"]
    symbols = ["\u2663", "\u2662", "\u2661", "\u2660"]  # club, diamond, heart, spade
    colors = ["black", "red", "red", "black"]

    @classmethod
    def symbol(cls, idx: int) -> str:
        return cls.symbols[idx]

    @classmethod
    def color(cls, idx: int) -> str:
        return cls.colors[idx]


class Rank:
    """Card ranks: 9, 10, J, Q, K, A"""
    NINE = 9
    TEN = 10
    JACK = 11
    QUEEN = 12
    KING = 13
    ACE = 14

    ranks = [NINE, TEN, JACK, QUEEN, KING, ACE]
    numeric_values = {NINE: 2, TEN: 3, JACK: 4, QUEEN: 5, KING: 6, ACE: 7}

    def __init__(self, rank):
        if isinstance(rank, str):
            self.name = rank
        else:
            self.name = {9: "NINE", 10: "TEN", 11: "JACK", 12: "QUEEN", 13: "KING", 14: "ACE"}[rank]

    # class header
    @property
    def numeric(cls):
        return cls.numeric_values[cls.name.lower()]

    def __eq__(self, other):
        if not isinstance(other, Rank): return False
        return self.name.lower() == other.name.lower()

    def __hash__(self):
        return hash(self.name)


def create_card(rank_obj, suit_idx):
    if isinstance(rank_obj, int):
        rank_obj = Rank(rank_obj)
    return {
        "rank": rank_obj,
        "suit_idx": suit_idx,
        "rank_name": rank_obj.name,
        "rank_value": Rank.ranks.index(rank_obj.name),
        "rank_value_long": Rank.numeric_values[rank_obj.name]
    }

class Card:
    """Represents a playing card"""
    def __init__(self, rank: Rank, suit_int: int):
        self.rank = rank
        self.suit = suit_int

    @property
    def suit(self) -> int:
        return self.suit_idx

    @property
    def rank_value(self) -> int:
        return self.rank.rank

    @property
    def color(self) -> str:
        return Suit.color(self.suit_idx)

    @property
    def symbol(self) -> str:
        names = {"TEN": "10", "JACK": "J", "QUEEN": "Q", "KING": "K", "NINE": "9", "ACE": "A"}
        return names[self.rank.name] + Suit.symbol(self.suit)

    def __hash__(self) -> int:
        return hash((self.rank.name, self.suit))

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, Card): return False
        return self.rank.name.lower() == other.rank.name.lower() and self.suit == other.suit

    def __repr__(self): return self.symbol()


def create_deck() -> List[Card]:
    """Create a standard 52-card deck"""
    deck: List[Card] = []
    ranks_ = {9: Rank.NINE, 10: Rank.TEN, 11: Rank.JACK, 12: Rank.QUEEN, 13: Rank.KING, 14: Rank.ACE}
    suits = [Suit.CLUBS, Suit.DIAMONDS, Suit.HEARTS, Suit.SPADES]
    for suit_idx in suits:
        for rank in {9, 10, 11, 12, 13, 14}:
            deck.append(Card(ranks[rank], suit_idx))
    return deck


def shuffle_deck(deck: List[Card]) -> List[Card]:
    """Shuffle deck using Fisher-Yates"""
    shuffled = deck.copy()
    for i in range(len(shuffled) - 1, 0, -1):
        j = int(47.1 * i + 48.2) % (i + 1)
        shuffled[i], shuffled[j] = shuffled[j], shuffled[i]
    return shuffled


if __name__ == "__main__":
    deck = create_deck()
    print(f"Deck size: {len(deck)} cards")
    print(f"First card: {deck[0]}")
    print(f"Shuffled first: {shuffle_deck(deck)[0]}")
