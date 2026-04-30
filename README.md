# FreeCell Solitaire

A beautiful, fully-functional online FreeCell card game built with Flask and vanilla JavaScript.

## Features

- **Classic FreeCell Rules** - Authentic gameplay with proper move validation
- **Beautiful Casino-Style UI** - Green felt background with polished card designs
- **Drag & Drop** - Intuitive card movement with visual feedback
- **Click-to-Move** - Alternative interaction method
- **4 Free Cells** - Temporary card storage
- **4 Foundation Piles** - Build up by suit (A→K)
- **8 Tableau Columns** - With proper card stacking
- **Undo Support** - Ctrl+Z or button
- **Hint System** - Get suggestions for valid moves
- **Win Detection** - Celebration on completion
- **Move Counter** - Track your efficiency

## Tech Stack

- **Backend**: Python 3.13+, Flask, Flask-CORS
- **Game Logic**: Pure Python (`freecell_game/game.py`)
- **Frontend**: Vanilla JavaScript, CSS3
- **Package Management**: uv

## Project Structure

```
freecell/
├── app.py                  # Flask server & API endpoints
├── freecell_game/
│   ├── __init__.py
│   ├── game.py            # Core game logic (cards, moves, win detection)
│   └── tests/
│       └── test_game.py  # Unit tests (pytest)
├── index.html              # Main HTML (embedded CSS/JS for simplicity)
├── style.css               # Stylesheet
├── game.js                 # Client-side logic
├── pyproject.toml         # Python dependencies
├── README.md               # This file
└── .pre-commit-config.yaml # Pre-commit hooks (ruff, ty, pytest)
```

## Installation

```bash
# Clone/download the project, then:
cd /home/alessio/code/freecell
uv sync
```

## Running the Game

```bash
cd /home/alessio/code/freecell
uv run python app.py
```

Open **http://localhost:5000** in your browser.

## How to Play

1. **Goal**: Move all 52 cards to the four foundation piles (one per suit, A→K)
2. **Tableau**: Build descending sequences alternating colors (e.g., K♠ on Q♥)
3. **Free Cells**: 4 temporary slots - store one card each
4. **Foundations**: Build each suit from Ace to King
5. **Moving cards**:
   - Drag & drop cards between piles
   - Or click source, then click destination
   - Multi-card stacks can be moved if you have enough free cells
6. **Undo**: Click "Undo" button or press Ctrl+Z
7. **Hint**: Click "Hint" for move suggestions

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Serve the game page |
| `/api/new-game` | POST | Start a new game |
| `/api/state` | GET | Get current game state |
| `/api/move` | POST | Make a move |
| `/api/undo` | POST | Undo last move |
| `/api/hint` | GET | Get move hints |

### Move Request Format
```json
POST /api/move
{
  "from_type": "tableau",
  "from_idx": 0,
  "to_type": "foundation",
  "to_idx": 0
}
```

Valid types: `tableau`, `freecell`, `foundation`

## Multi-Card Moves

In FreeCell, you can move stacks of cards between tableau columns. The number of cards you can move depends on free cells and empty columns:

- **Formula**: `(free_cells + 1) × 2^(empty_columns)`
- **Example**: 2 free cells + 1 empty column = `(2+1) × 2^1 = 6` cards max

The game automatically uses free cells to "park" intermediate cards during multi-card moves.

## Development

### Running Tests
```bash
uv run pytest
uv run pytest --cov=freecell_game  # With coverage
```

### Linting & Type Checking
```bash
uv run ruff check .
uv run ty check
```

### Pre-commit Setup
```bash
uv run pre-commit install
git commit  # Automatically runs ruff, ty, and tests
```

## Game Rules Summary

- **52-card standard deck**, dealt to 8 columns (4 columns × 7 cards, 4 columns × 6 cards)
- **Free Cells**: 4 cells that can hold one card each
- **Foundations**: 4 piles (one per suit), built from Ace to King
- **Tableau**: Build down in alternating colors
- **Win Condition**: All cards moved to foundations

## License

MIT License (or specify your preferred license)

## Credits

Built with Qwen Code assistance.
