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
├── main.py                    # FastAPI backend: game logic + API + static files
├── pyproject.toml             # Python deps, tool config (ruff, pytest, coverage)
├── Makefile                   # Task shortcuts (run, test, lint, format)
├── AGENTS.md                  # Agent instructions
├── LICENSE                    # MIT
├── README.md                  # User-facing docs
├── .pre-commit-config.yaml    # Hooks: ruff, ty, pytest
├── .editorconfig              # Editor consistency
├── .gitignore                 # Git ignore patterns
├── .python-version            # Python 3.13
├── tests/                     # Backend tests (pytest)
│   ├── conftest.py            # Shared fixtures
│   ├── test_game_logic.py     # Game rules, selection, win detection
│   ├── test_api.py            # API endpoint tests
│   ├── test_init.py           # Initialization tests
│   └── test_undo_redo.py      # Undo/redo stack behavior tests
├── frontend/
│   ├── index.html             # Entry point, loads all JS modules
│   └── js/
│       ├── app.js             # Bootstrap: deal on load, New Game button
│       ├── state/
│       │   ├── gameState.js   # Singleton: API sync, dispatches state-changed
│       │   └── selectionState.js  # Singleton: card selection tracking
│       ├── components/
│       │   ├── Card.js        # <game-card> -- renders card, drag+drop, dblclick
│       │   ├── Board.js       # <game-board> -- layout
│       │   ├── FreeCell.js    # <free-cell> -- drop target for free cells
│       │   ├── Foundation.js  # <game-foundation> -- drop target for foundations
│       │   ├── TableauColumn.js   # <tableau-column> -- renders card stacks
│       │   └── WinNotification.js # <win-notification> -- win modal
│       └── tests/             # Frontend tests (node:test)
└── docs/
    └── ARCHITECTURE.md        # This file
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
### Card (Python Backend)
```python
class Card:
    suit: str    # 'hearts' | 'diamonds' | 'clubs' | 'spades'
    rank: str    # 'A' | '2' | ... | 'K'
    color: str   # 'red' | 'black' (derived from suit)
    id: str      # e.g., "hearts-A"
```

### GameState (Python Backend)
```python
class GameState:
    free_cells: List[Optional[Card]]  # 4 slots
    foundations: List[List[Card]]     # 4 arrays (one per suit)
    tableau: List[List[Card]]        # 8 arrays (tableau columns)
    suit_to_foundation: Dict[str, int]  # suit -> foundation index
    active_selection: Set[str]       # selected card IDs
```

### GameState (JavaScript Frontend Singleton)
```javascript
class GameState extends EventTarget {
    freeCells: (Card | null)[];  // 4 slots
    foundations: Card[][];        // 4 arrays (one per suit)
    tableau: Card[][];           // 8 arrays (tableau columns)
}
```

### SelectionState (JavaScript Frontend Singleton)
```javascript
class SelectionState extends EventTarget {
    sourceType: string | null;   // 'freecell' | 'tableau' | 'foundation'
    sourceIdx: number | null;
    cardIndex: number | null;
    numCards: number;
    cardIds: string[];
    isValid: boolean;
}
```

## Features Implemented

### Core Gameplay
- Deal 52-card deck into 8 tableau columns (4x7 + 4x6 cards)
- Drag-and-drop cards between tableau, free cells, foundations
- Stack moves with FreeCell rule: `(free_cells + 1) x 2^(empty_columns)`
- Win detection (all foundations complete)
- Card selection (exclusive mode, click to select)

### UI Features
- "New Game" button with status messages
- Green felt background (#1a7b1a)
- Card styling: 150x210px, rank/suit at (4px, 6px), red/black colors
- Tableau stack offset: 56px per card, z-index ordering
- Empty foundation suit hints (symbols)
- Double-click card -> auto-move to correct foundation (if valid)
- Win notification modal (shown automatically on win)

### Debug/Dev Features
- Debug logging in backend `move_card()` (kept intentionally for diagnosing issues)
- Debug logging in frontend `gameState.move()`
- `window.gameState` and `window.selectionState` exposed for console debugging

## Drag-and-Drop Architecture

**Three different mechanisms set drag data depending on container:**

### 1. FreeCell and Foundation (attribute-driven)
Set `drag-source` and `drag-index` attributes on `<game-card>`:
```html
<game-card drag-source="freecell" drag-index="0">
<game-card drag-source="foundation" drag-index="2">
```
Card.js reads these in `setupDrag()` and builds structured JSON automatically.

### 2. TableauColumn (event-driven override)
Does NOT set `drag-source` on `<game-card>`. After render, attaches a `dragstart` listener on each `<game-card>` element that overwrites the drag data with stack-aware JSON. This fires AFTER Card.js's inner shadow DOM handler, so it wins.

### Drag Data Formats
| Source | Format |
|--------|--------|
| Tableau | `{"source":"tableau","columnIndex":N,"cardIndex":M,"stackIds":["id1","id2"]}` |
| FreeCell | `{"source":"freecell","cellIndex":N}` |
| Foundation | `{"source":"foundation","foundationIndex":N}` |

### Event Flow
1. User starts drag on `.card` (inside Card.js shadow DOM)
2. Card.js `dragstart` fires -- sets initial data from `drag-source` attr (or plain card-id for tableau)
3. For tableau only: TableauColumn's post-render listener fires and overwrites with stack data
4. Drop target's `drop` handler parses JSON, calls `gameState.move()`
5. `gameState.move()` POSTs to `/api/move`, receives new state, dispatches `state-changed`
6. All components re-render on `state-changed`

### Critical Pitfall: Never call `preventDefault()` on mousedown
Doing so kills the native drag sequence. Use `click` event for tap/selection detection instead.

## State Management
- **Backend:** In-memory `GameState` object (single game instance)
- **Frontend:** Singleton `gameState` object in `js/state/gameState.js`
- **Sync:** Frontend calls API, receives full state, dispatches `state-changed` event
- **Components:** Listen to `state-changed`, re-render on change

## API Endpoints
All endpoints return JSON.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Serves frontend (static files) |
| POST | `/api/deal` | Deal new game, returns state |
| POST | `/api/move` | Make a move, returns updated state or 400 |
| GET | `/api/state` | Get current game state |
| GET | `/api/check-win` | Check if game is won |
| POST | `/api/undo` | Undo last move, returns state or 400 |
| POST | `/api/redo` | Redo last undone move, returns state or 400 |
| POST | `/api/reset` | Reset to initial dealt state, returns state or 400 |
| GET | `/api/can-auto-resolve` | Check if remaining game can be trivially solved |
| POST | `/api/auto-resolve` | Auto-move all cards to foundations, returns state |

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
- **Location:** `tests/`
- **Run:** `make test-backend`
- **Fixtures:** `tests/conftest.py`
- **Coverage:** 91% (target: 80%)

### Frontend Tests (node:test)
- **Location:** `frontend/js/tests/`
- **Run:** `make test-frontend`
- **Approach:** Source-file static analysis (read component files, assert on content)

## Build & Run Instructions

### Prerequisites
- Python 3.13+
- `uv`
- Node.js 20+ (for frontend tests only)

### Quick Start
```bash
# Install dependencies
uv sync --group dev

# Run backend (serves frontend at http://localhost:8000)
make run

# Run all tests
make test

# Pre-commit checks
make check
```

## Stack Notation Convention
We use `[X, Y, Z]` to denote a stack where **Z is the top (visible) card**:
- `[8, 7]` = 7 on top of 8
- `[K, Q, J]` = J on top, then Q, then K (bottom)

## Known Limitations
- Single game instance (in-memory, one game per server)
- No move counter or timer
- No persistent games (localStorage/IndexedDB)

## License
MIT
