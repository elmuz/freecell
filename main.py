import random
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="FreeCell Web App")

# ----------------------
# Game Logic (in-memory)
# ----------------------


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
        self.tableau: List[List[Card]] = [
            [],
            [],
            [],  # 3 columns
            [],
            [],
            [],
            [],
            [],  # 5 columns (total 8)
        ]
        self.suit_to_foundation: dict = {}

    def deal(self):
        """Deal a new game: shuffle deck, distribute to 8 tableau columns."""
        # Clear existing state
        self.tableau = [[] for _ in range(8)]
        self.free_cells = [None, None, None, None]
        self.foundations = [[], [], [], []]
        self.suit_to_foundation = {}

        deck = []
        for suit in Card.SUITS:
            for rank in Card.RANKS:
                deck.append(Card(suit, rank))
        random.shuffle(deck)

        # Distribute: first 4 columns get 7 cards, last 4 get 6 cards (standard FreeCell)
        col = 0
        for card in deck:
            self.tableau[col].append(card)
            col = (col + 1) % 8

        # Reset foundations
        self.foundations = [[], [], [], []]
        self.suit_to_foundation = {}
        for i, suit in enumerate(Card.SUITS):
            self.suit_to_foundation[suit] = i

    def get_state(self):
        """Return serializable game state."""
        return {
            "freeCells": [c.to_dict() if c else None for c in self.free_cells],
            "foundations": [[c.to_dict() for c in col] for col in self.foundations],
            "tableau": [[c.to_dict() for c in col] for col in self.tableau],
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
        # Debug
        print(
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
                print(
                    f"DEBUG: freecell source validation failed: idx={source_idx}, cell={self.free_cells[source_idx] if 0 <= source_idx < 4 else 'out of range'}"
                )
                return False
            source_card = self.free_cells[source_idx]
            source_cards = [source_card]
            print(f"DEBUG: freecell source OK: card={source_card.id if source_card else None}")

        elif source_type == "tableau":
            if source_idx < 0 or source_idx >= 8 or not self.tableau[source_idx]:
                print(
                    f"DEBUG: tableau source validation failed: idx={source_idx}, col={self.tableau[source_idx] if 0 <= source_idx < 8 else 'out of range'}"
                )
                return False
            col = self.tableau[source_idx]
            if num_cards > len(col):
                print(f"DEBUG: num_cards > len(col): num_cards={num_cards}, len(col)={len(col)}")
                return False
            source_cards = col[-num_cards:]  # Bottom to top of stack being moved
            # For validation: use bottom of stack (first to touch target) if stack move
            # For single card: source_cards[0] == source_cards[-1], so this works for both
            source_card = source_cards[0] if num_cards > 1 else source_cards[-1]
            print(
                f"DEBUG: tableau source OK: source_cards={[c.id for c in source_cards]}, "
                f"source_card={source_card.id if source_card else None} (checking this card against target)"
            )

        elif source_type == "foundation":
            if source_idx < 0 or source_idx >= 4 or not self.foundations[source_idx]:
                print(f"DEBUG: foundation source validation failed: idx={source_idx}")
                return False
            source_card = self.foundations[source_idx][-1]
            source_cards = [source_card]
            print(f"DEBUG: foundation source OK: card={source_card.id if source_card else None}")

        else:
            print(f"DEBUG: invalid source_type={source_type}")
            return False

        # Ensure source_card is valid (should be guaranteed by source validation above)
        if source_card is None:
            print("DEBUG: source_card is None after source validation")
            return False
        if not source_cards:
            print("DEBUG: source_cards is empty after source validation")
            return False

        # Validate target and execute move
        if target_type == "freecell":
            if target_idx < 0 or target_idx >= 4 or self.free_cells[target_idx]:
                print(
                    f"DEBUG: freecell target validation failed: idx={target_idx}, cell={self.free_cells[target_idx] if 0 <= target_idx < 4 else 'out of range'}"
                )
                return False  # Free cell must be empty
            if num_cards != 1:
                print(f"DEBUG: freecell target: num_cards != 1: num_cards={num_cards}")
                return False  # Can only move one card to free cell
            print(f"DEBUG: freecell target OK, moving card {source_card.id}")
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
                print(f"DEBUG: tableau target validation failed: idx={target_idx}")
                return False
            target_col = self.tableau[target_idx]
            target_top = top_card(target_col)
            print(f"DEBUG: tableau target: target_top={target_top.id if target_top else None}")

            if not target_top:
                # Empty column: any card/stack can be placed (no color/rank check)
                print("DEBUG: tableau target is empty, skip color/rank check")
                pass
            else:
                # Check color and rank
                if source_card and source_card.color == target_top.color:
                    print(
                        f"DEBUG: color check failed: source={source_card.color if source_card else None}, target={target_top.color if target_top else None}"
                    )
                    return False  # Must be opposite color
                if source_card and not is_one_less(source_card.rank, target_top.rank):
                    print(
                        f"DEBUG: rank check failed: source_rank={source_card.rank if source_card else None}, target_rank={target_top.rank if target_top else None}"
                    )
                    print(
                        f"DEBUG: is_one_less({source_card.rank if source_card else None}, {target_top.rank if target_top else None}) = {is_one_less(source_card.rank, target_top.rank) if source_card and target_top else 'N/A'}"
                    )
                    return False  # Must be exactly one rank lower

            # STACK MOVE VALIDATION: FreeCell rule for stack moves
            if num_cards > 1:
                # Check that the entire stack is a valid alternating color, descending rank sequence
                for i in range(len(source_cards) - 1):
                    current_card = source_cards[i]
                    next_card = source_cards[i + 1]
                    # Ensure both cards are valid (should be guaranteed by source validation)
                    if current_card is None or next_card is None:
                        print("DEBUG: stack consistency failed: found None in source_cards")
                        return False
                    # Check color alternation
                    if current_card.color == next_card.color:
                        print(
                            f"DEBUG: stack consistency failed: same color between {current_card.id} and {next_card.id}"
                        )
                        return False
                    # Check rank descending (next_card rank should be one less than current_card rank)
                    if not is_one_less(next_card.rank, current_card.rank):
                        print(
                            f"DEBUG: stack consistency failed: rank mismatch between {next_card.id} (rank {next_card.rank}) and {current_card.id} (rank {current_card.rank})"
                        )
                        return False

                # Count available free cells
                free_cell_count = sum(1 for c in self.free_cells if c is None)
                # Count empty tableau columns (excluding source and target)
                empty_col_count = sum(
                    1 for i, col in enumerate(self.tableau) if i != source_idx and i != target_idx and not col
                )

                # FreeCell rule: max cards you can move = (free_cells + 1) * 2^(empty_columns)
                max_cards = (free_cell_count + 1) * (2**empty_col_count)
                print(
                    f"DEBUG: stack move validation: num_cards={num_cards}, free_cell_count={free_cell_count}, empty_col_count={empty_col_count}, max_cards={max_cards}"
                )

                if num_cards > max_cards:
                    print(f"DEBUG: stack move failed: num_cards={num_cards} > max_cards={max_cards}")
                    return False

            print(
                f"DEBUG: all checks passed, moving {num_cards} card(s) from {source_type} {source_idx} to tableau {target_idx}"
            )
            # Move cards
            if source_type == "tableau":
                self.tableau[source_idx] = self.tableau[source_idx][:-num_cards]
            elif source_type == "freecell":
                self.free_cells[source_idx] = None
            elif source_type == "foundation":
                self.foundations[source_idx].pop()

            # Ensure all cards in source_cards are valid before extending
            cards_to_move = [c for c in source_cards if c is not None]
            self.tableau[target_idx].extend(cards_to_move)
            return True

        elif target_type == "foundation":
            if target_idx < 0 or target_idx >= 4:
                return False
            f_col = self.foundations[target_idx]
            target_top = top_card(f_col)

            if num_cards != 1:
                return False  # Only single cards to foundation

            # Must match foundation suit
            expected_suit_idx = target_idx
            if source_card.suit != Card.SUITS[expected_suit_idx]:
                return False

            if not f_col:
                # Foundation empty: only Ace can be placed
                if source_card.rank != "A":
                    return False
            else:
                # Must be next rank (source is one more than top of foundation)
                if not is_one_more(source_card.rank, f_col[-1].rank):
                    return False

            # Move card
            if source_type == "tableau":
                self.tableau[source_idx].pop()
            elif source_type == "freecell":
                self.free_cells[source_idx] = None
            elif source_type == "foundation":
                self.foundations[source_idx].pop()

            self.foundations[target_idx].append(source_card)
            return True

        return False

    def is_win(self) -> bool:
        """Check if all foundations have 13 cards (complete)."""
        return all(len(f) == 13 for f in self.foundations)


# In-memory game state (single game instance)
game = GameState()


# ----------------------
# API Endpoints
# ----------------------


class MoveRequest(BaseModel):
    source_type: str  # 'freecell', 'tableau', 'foundation'
    source_idx: int
    target_type: str  # 'freecell', 'tableau', 'foundation'
    target_idx: int
    num_cards: int = 1  # For tableau stacks


@app.post("/api/deal")
async def deal_game():
    """Deal a new game."""
    game.deal()
    return game.get_state()


@app.post("/api/move")
async def make_move(req: MoveRequest):
    """Make a move. Returns new state if valid, error if invalid."""
    # Only allow moves from/to valid types
    valid_types = {"freecell", "tableau", "foundation"}
    if req.source_type not in valid_types or req.target_type not in valid_types:
        raise HTTPException(400, "Invalid source/target type")

    success = game.move_card(req.source_type, req.source_idx, req.target_type, req.target_idx, req.num_cards)

    if not success:
        raise HTTPException(400, "Invalid move")

    return game.get_state()


@app.get("/api/state")
async def get_state():
    """Get current game state."""
    return game.get_state()


@app.get("/api/check-win")
async def check_win():
    """Check if game is won."""
    return {"win": game.is_win()}


# Serve static frontend files from root
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
