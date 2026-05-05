from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel
from typing import List, Optional
import random

app = FastAPI(title="FreeCell Web App")

# ----------------------
# Game Logic (in-memory)
# ----------------------

class Card:
    SUITS = ['hearts', 'diamonds', 'clubs', 'spades']
    RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
    
    def __init__(self, suit: str, rank: str):
        self.suit = suit
        self.rank = rank
        self.color = 'red' if suit in ('hearts', 'diamonds') else 'black'
        self.id = f"{suit}-{rank}"
    
    def to_dict(self):
        return {
            'id': self.id,
            'suit': self.suit,
            'rank': self.rank,
            'color': self.color,
            'isFaceUp': True
        }

class GameState:
    def __init__(self):
        self.free_cells: List[Optional[Card]] = [None, None, None, None]
        self.foundations: List[List[Card]] = [[], [], [], []]
        self.tableau: List[List[Card]] = [
            [], [], [],  # 3 columns
            [], [], [], [], []  # 5 columns (total 8)
        ]
        self.suit_to_foundation: dict = {}
    
    def deal(self):
        """Deal a new game: shuffle deck, distribute to 8 tableau columns."""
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
            'freeCells': [c.to_dict() if c else None for c in self.free_cells],
            'foundations': [[c.to_dict() for c in col] for col in self.foundations],
            'tableau': [[c.to_dict() for c in col] for col in self.tableau]
        }
    
    def move_card(self, source_type: str, source_idx: int, target_type: str, target_idx: int, num_cards: int = 1) -> bool:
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
        
        if source_type == 'freecell':
            if source_idx < 0 or source_idx >= 4 or not self.free_cells[source_idx]:
                return False
            source_card = self.free_cells[source_idx]
            source_cards = [source_card]
            
        elif source_type == 'tableau':
            if source_idx < 0 or source_idx >= 8 or not self.tableau[source_idx]:
                return False
            col = self.tableau[source_idx]
            if num_cards > len(col):
                return False
            source_cards = col[-num_cards:]  # Bottom to top of stack being moved
            source_card = source_cards[-1]  # TOP of the stack being moved (last card)
            
        elif source_type == 'foundation':
            if source_idx < 0 or source_idx >= 4 or not self.foundations[source_idx]:
                return False
            source_card = self.foundations[source_idx][-1]
            source_cards = [source_card]
            
        else:
            return False
        
        # Validate target and execute move
        if target_type == 'freecell':
            if target_idx < 0 or target_idx >= 4 or self.free_cells[target_idx]:
                return False  # Free cell must be empty
            if num_cards != 1:
                return False  # Can only move one card to free cell
            self.free_cells[target_idx] = source_card
            if source_type == 'tableau':
                self.tableau[source_idx] = self.tableau[source_idx][:-1]
            elif source_type == 'freecell':
                self.free_cells[source_idx] = None
            elif source_type == 'foundation':
                self.foundations[source_idx].pop()
            return True
            
        elif target_type == 'tableau':
            if target_idx < 0 or target_idx >= 8:
                return False
            target_col = self.tableau[target_idx]
            target_top = top_card(target_col)
            
            if not target_top:
                # Empty column: any card/stack can be placed (no color/rank check)
                pass
            else:
                # Check color and rank
                if source_card.color == target_top.color:
                    return False  # Must be opposite color
                if not is_one_less(source_card.rank, target_top.rank):
                    return False  # Must be exactly one rank lower
            
            # STACK MOVE VALIDATION: FreeCell rule for stack moves
            if num_cards > 1:
                # Count available free cells
                free_cell_count = sum(1 for c in self.free_cells if c is None)
                # Count empty tableau columns (excluding source and target)
                empty_col_count = sum(1 for i, col in enumerate(self.tableau) 
                                      if i != source_idx and i != target_idx and not col)
                
                # FreeCell rule: max cards you can move = (free_cells + 1) * 2^(empty_columns)
                max_cards = (free_cell_count + 1) * (2 ** empty_col_count)
                
                if num_cards > max_cards:
                    return False
            
            # Move cards
            if source_type == 'tableau':
                self.tableau[source_idx] = self.tableau[source_idx][:-num_cards]
            elif source_type == 'freecell':
                self.free_cells[source_idx] = None
            elif source_type == 'foundation':
                self.foundations[source_idx].pop()
            
            self.tableau[target_idx].extend(source_cards)
            return True
            
        elif target_type == 'foundation':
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
                if source_card.rank != 'A':
                    return False
            else:
                # Must be next rank (source is one more than top of foundation)
                if not is_one_more(source_card.rank, f_col[-1].rank):
                    return False
            
            # Move card
            if source_type == 'tableau':
                self.tableau[source_idx].pop()
            elif source_type == 'freecell':
                self.free_cells[source_idx] = None
            elif source_type == 'foundation':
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
    valid_types = {'freecell', 'tableau', 'foundation'}
    if req.source_type not in valid_types or req.target_type not in valid_types:
        raise HTTPException(400, "Invalid source/target type")
    
    success = game.move_card(
        req.source_type, req.source_idx,
        req.target_type, req.target_idx,
        req.num_cards
    )
    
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
