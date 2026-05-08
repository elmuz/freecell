# FreeCell Web App Architecture

## Overview
Self-contained FreeCell web application with Python FastAPI backend and vanilla JavaScript frontend. No runtime external requests; all dependencies are bundled locally.

## Tech Stack
### Backend
- Python 3.13+ (managed via uv)
- FastAPI: Serve static frontend files, game logic API (in-memory state, no database)
- Uvicorn: ASGI server

### Frontend
- Vanilla JavaScript (ES6+): Custom elements for components, no framework/build tool required
- CSS: Inline styles in JS components for encapsulation
- Node.js built-in `node:test`: For component testing (no npm required)
- All code is static, no external requests, no build step needed

## Project Structure
```
freecell/
├── main.py                          # FastAPI backend (in-memory game state)
├── pyproject.toml                   # Python dependencies (uv), tool config
├── README.md                         # Comprehensive documentation
├── CONTRIBUTING.md                   # Development guidelines
├── CODE_OF_CONDUCT.md                # Community standards
├── .pre-commit-config.yaml          # Hooks: ruff, ty, pytest
├── .gitignore                        # Git ignore patterns
├── tests/                            # Backend tests (pytest)
│   ├── test_game_logic.py           # 35 tests: game rules, API, win condition
│   ├── test_init.py                # Debug script
│   └── test_tableau_init.py       # Debug script
├── frontend/
│   ├── index.html                   # Entry point (green felt background)
│   └── js/
│       ├── app.js                   # App bootstrap, "New Game" button handler
│       ├── components/              # Custom elements (all contain hyphen)
│       │   ├── Card.js             # <game-card> — 80×120px, rank/suit top-left
│       │   ├── TableauColumn.js    # <tableau-column> — 8 cols, 30px stack offset
│       │   ├── FreeCell.js         # <free-cell> — 4 slots, 1 card max
│       │   ├── Foundation.js       # <game-foundation> — A→K by suit, suit hint
│       │   └── Board.js            # <game-board> — orchestrates layout
│       ├── state/
│       │   └── gameState.js       # Singleton state, API sync, window.gameState
│       └── tests/                  # 45 node:test frontend unit tests
│           ├── card.test.js        # Card component tests
│           ├── tableau.test.js    # Tableau stacking tests
│           ├── dnd.test.js        # Drag-and-drop tests
│           ├── gameState.test.js  # GameState tests
│           ├── integration.test.js # API integration tests
│           └── setup.test.js     # Test setup verification
└── docs/
    └── ARCHITECTURE.md            # This file
```

## Component Hierarchy
```
<game-board>
├── <free-cell> × 4        (freeCells in gameState)
├── <game-foundation> × 4  (foundations in gameState)
└── <tableau-column> × 8   (tableau in gameState)
    └── <game-card> × N     (cards in column, 30px offset)
```

## Data Models
### Card (JavaScript Object)
```javascript
/**
 * @typedef {Object} Card
 * @property {string} id - Unique ID (e.g., "hearts-A")
 * @property {string} suit - 'hearts' | 'diamonds' | 'clubs' | 'spades'
 * @property {string} rank - 'A' | '2' | ... | 'K'
 * @property {string} color - 'red' | 'black' (derived from suit)
 * @property {boolean} isFaceUp - Whether card is face up (always true in FreeCell)
 */
```

### GameState (Python Backend)
```python
class GameState:
    free_cells: List[Optional[Card]] = [None] * 4
    foundations: List[List[Card]] = [[], [], [], []]
    tableau: List[List[Card]] = [[]] * 8
    suit_to_foundation: Dict[str, int]  # suit -> foundation index
```

### GameState (JavaScript Frontend Singleton)
```javascript
class GameState extends EventTarget {
    freeCells: (Card | null)[];  // 4 slots
    foundations: Card[][];        // 4 arrays (one per suit)
    tableau: Card[][];           // 8 arrays (tableau columns)
}
```

## Features Implemented
### Core Gameplay
- ✅ Deal 52-card deck into 8 tableau columns (4×7 + 4×6 cards)
- ✅ Drag-and-drop cards between tableau, free cells, foundations
- ✅ Stack moves with FreeCell rule: `(free_cells + 1) × 2^(empty_columns)`
- ✅ Win detection (all foundations complete)

### UI Features
- ✅ "New Game" button with status messages
- ✅ Green felt background (#1a7b1a)
- ✅ Card styling: 80×120px, rank/suit at (4px, 6px), red/black colors
- ✅ Tableau stack offset: 30px per card, z-index ordering
- ✅ Empty foundation suit hints (♥♦♣♠ symbols)
- ✅ Double-click card → auto-move to correct foundation (if valid)

### Debug/Dev Features
- ✅ Debug logging in backend `move_card()` (toggleable)
- ✅ Debug logging in frontend `gameState.move()`
- ✅ `window.gameState` exposed for console debugging
- ✅ "New Game" button event listener with error handling

## Drag-and-Drop Approach
- Uses native HTML Drag and Drop API (no third-party libraries)
- **Drag data format:**
  - Single card: `JSON.stringify({ source: 'tableau', columnIndex: N, cardIndex: M })`
  - Stack: `JSON.stringify({ source: 'tableau', columnIndex: N, stackIds: [...] })`
  - Free cell: `JSON.stringify({ source: 'freecell', cellIndex: N })`
  - Foundation: `JSON.stringify({ source: 'foundation', foundationIndex: N })`
- **Drop targets:** FreeCell, Foundation, TableauColumn custom elements
- **Stack move validation:** Backend checks bottom card of stack against target

## State Management
- **Backend:** In-memory `GameState` object (single game instance)
- **Frontend:** Singleton `gameState` object in `js/state/gameState.js`
- **Sync:** Frontend calls API, receives full state, dispatches `'state-changed'` event
- **Components:** Listen to `'state-changed'`, re-render on change

## API Endpoints
All endpoints return JSON.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Serves `frontend/index.html` (static files) |
| POST | `/api/deal` | Deal new game, returns state |
| POST | `/api/move` | Make a move, returns updated state or 400 |
| GET | `/api/state` | Get current game state |
| GET | `/api/check-win` | Check if game is won |

### Move Request Body
```json
{
  "source_type": "tableau | freecell | foundation",
  "source_idx": 0,
  "target_type": "tableau | freecell | foundation",
  "target_idx": 1,
  "num_cards": 2
}
```

## Testing Strategy
### Backend Tests (pytest)
- **Location:** `tests/test_game_logic.py`
- **Count:** 35 tests
- **Coverage:** 91% (target: 80%)
- **Run:** `uv run pytest tests/test_game_logic.py -v`

### Frontend Tests (node:test)
- **Location:** `frontend/js/tests/*.test.js`
- **Count:** 45 tests
- **Run:** `node --test frontend/js/tests/*.test.js`

### Test Topics
- Card rendering (80×120px, rank/suit positioning, color contrast)
- Tableau stacking (30px offset, z-index ordering)
- Drag-and-drop data formats across all sources
- `gameState.move()` API integration
- Stack move validation (FreeCell rule)
- Win condition detection

## Build & Run Instructions
### Prerequisites
- Python 3.13+
- `uv` (or use `pip` with pyproject.toml)
- Node.js 20+ (for frontend tests only)

### Quick Start
```bash
# Install dependencies
uv sync --group dev

# Run backend (serves frontend at http://localhost:8000)
uv run uvicorn main:app --reload

# Run backend tests
uv run pytest tests/ -v

# Run frontend tests
node --test frontend/js/tests/*.test.js
```

### Pre-commit Checks
```bash
# Install hooks
uv run pre-commit install

# Run all hooks
uv run pre-commit run --all-files
```

## Stack Notation Convention
We use `[X, Y]` to denote a stack where **Y is the top (visible) card**, X below:
- `[8, 7]` = 7 on top of 8 (7 partially covers 8)
- `[K, Q, J]` = J on top, then Q, then K (bottom)

This matches FreeCell convention used in solver literature.

## Known Limitations
- Single game instance (in-memory, one game per server)
- No undo/redo history
- No move counter or timer
- No AI hints or solver integration
- No persistent games (localStorage/IndexedDB)

## Future Enhancements
- [ ] Move history & undo stack
- [ ] Keyboard shortcuts
- [ ] Move counter & timer
- [ ] Game seed parameter (`/api/deal?seed=12345`)
- [ ] Auto-move to foundations
- [ ] Win celebration animation
- [ ] AI hint system
