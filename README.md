# FreeCell Solitaire Web App

A self-contained, visually polished FreeCell web application built with Python FastAPI backend and vanilla JavaScript frontend. No external runtime dependencies — all code bundled locally.

## Features

- **Full FreeCell gameplay** — Deal, move cards & stacks, build foundations
- **Double-click to auto-move** — Priority: foundation first, then free cell
- **Drag-and-drop** — Native HTML5 DnD with visual feedback across all zones
- **Stack move validation** — `(free_cells + 1) × 2^(empty_columns)`
- **Undo / Redo** — Full move history with Ctrl+Z / Ctrl+Y keyboard shortcuts
- **Reset** — Return to the initial dealt state
- **Auto-solve** — One-click dummy resolution when the game is trivially solvable
- **Win detection** — Automatic win notification modal
- **Card selection** — Click to select any card (free cell, foundation, tableau)
- **Zero build step** — Vanilla JS (ES6 modules), no npm required
- **74 backend + 76 frontend = 150 passing tests**
- **Programmatically testable** — RESTful JSON API for all game operations

## Quick Start

### Prerequisites

- Python 3.13+
- `uv`
- Node.js 20+ (for frontend tests only — not required for app runtime)

### Install & Run

```bash
# Install dependencies (with dev extras for testing)
uv sync --group dev

# Run the development server
make run
# or: uv run uvicorn main:app --reload

# Run all tests
make test

# Run backend tests only
make test-backend

# Run frontend tests only
make test-frontend
```

Open **http://localhost:8000** to play!

## Architecture

```
freecell/
├── main.py                          # FastAPI backend: game logic + API + static files
├── pyproject.toml                   # Python dependencies (uv), tool config
├── Makefile                         # Task shortcuts (run, test, lint, format)
├── AGENTS.md                        # Agent instructions
├── LICENSE                          # MIT
├── README.md                        # This file
├── .pre-commit-config.yaml          # Hooks: ruff, ty, pytest
├── .editorconfig                    # Editor consistency
├── .gitignore                       # Git ignore patterns
├── .python-version                  # Python 3.13
├── tests/                           # Backend tests (74 total)
│   ├── conftest.py                  # Shared fixtures
│   ├── test_game_logic.py           # 43 tests: game rules, selection, win
│   ├── test_api.py                  # 17 tests: API endpoints
│   ├── test_init.py                 # 2 tests: initialization
│   └── test_undo_redo.py            # 12 tests: undo/redo stack behavior
├── frontend/
│   ├── index.html                   # Entry point (green felt background)
│   └── js/
│       ├── app.js                   # Bootstrap, toolbar buttons, keyboard shortcuts
│       ├── state/
│       │   ├── gameState.js         # Singleton: API sync, dispatches state-changed
│       │   └── selectionState.js    # Singleton: card/stack selection tracking
│       ├── components/
│       │   ├── Card.js             # <game-card> — renders card, drag+drop, dblclick
│       │   ├── TableauColumn.js    # <tableau-column> — 8 cols, 56px stack offset
│       │   ├── FreeCell.js         # <free-cell> — 4 slots, 1 card max
│       │   ├── Foundation.js       # <game-foundation> — A→K by suit, suit hint
│       │   ├── Board.js            # <game-board> — layout: free cells, foundations, tableau
│       │   └── WinNotification.js  # <win-notification> — win modal
│       └── tests/                   # 76 frontend unit tests (node:test)
│           ├── card.test.js
│           ├── tableau.test.js
│           ├── dnd.test.js
│           ├── gameState.test.js
│           ├── integration.test.js
│           ├── setup.test.js
│           ├── dblclick.test.js
│           └── undo_redo.test.js
└── docs/
    └── ARCHITECTURE.md              # Detailed architecture & data models
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for detailed design documentation.

## Game Rules (Quick Reference)

- **Tableau**: Build down in alternating colors (e.g., ♣10 → ♥9)
- **Foundations**: Build up by same suit, Ace → King
- **Free Cells**: Hold any single card (max 4)
- **Stack Moves**: `max_cards = (free_cells_available + 1) × 2^(empty_tableau_columns)`

## Features in Detail

### Double-Click Auto-Move
Double-click any card to automatically move it:
1. **Try foundation** — if the card is the next needed for its suit
2. **Try free cell** — if any free cell is empty
3. **Do nothing** — if neither is valid

### Keyboard Shortcuts
- **Ctrl+Z** — Undo last move
- **Ctrl+Y** / **Ctrl+Shift+Z** — Redo last undone move

### Toolbar Buttons
- **New Game** — Deal a fresh shuffled game
- **Reset** — Return to the initial dealt state
- **Undo / Redo** — Navigate move history
- **Solve** — Auto-solve when the position is trivially solvable (disabled when not possible)

### Win Detection
When all 52 cards are on the foundations, a win modal automatically appears with a "Play Again" button.

## API Endpoints

All endpoints return JSON.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Serves frontend (static files) |
| POST | `/api/deal` | Deal new game, returns state |
| POST | `/api/move` | Make a move, returns state or 400 |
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

For stack moves, the backend validates using the **bottom card of the stack** (the card that touches the target).

### State Response

```json
{
  "freeCells": [null | Card, ...],       // 4 slots
  "foundations": [[Card], ...],           // 4 arrays (one per suit)
  "tableau": [[Card], ...],              // 8 arrays
  "activeSelection": ["hearts-A", ...],  // selected card IDs
  "canUndo": true,
  "canRedo": false,
  "win": false
}
```

## Development

```bash
# Backend tests
uv run pytest tests/ -v

# Frontend tests
node --test frontend/js/tests/*.test.js

# Lint
uv run ruff check

# Format
uv run ruff format

# Pre-commit hooks (lint + format + tests)
uv run pre-commit run --all-files
```

### Pre-commit Hooks

- **Ruff** linter & formatter
- **ty** type checking (optional, allowed to fail)
- **Pytest** with coverage (≥80% required, currently ~91%)

## Drag-and-Drop Architecture

Three mechanisms set drag data depending on the source container:

| Source | Mechanism | Data Format |
|--------|-----------|-------------|
| Tableau | `dragstart` override in `TableauColumn` | `{"source":"tableau","columnIndex":N,"cardIndex":M,"stackIds":[...]}` |
| FreeCell | `drag-source`/`drag-index` attributes on `<game-card>` | `{"source":"freecell","cellIndex":N}` |
| Foundation | `drag-source`/`drag-index` attributes on `<game-card>` | `{"source":"foundation","foundationIndex":N}` |

**Event flow**: dragstart → dataTransfer → drop handler parses JSON → `gameState.move()` → POST `/api/move` → `state-changed` event → all components re-render.

## Visual Design

- **Card size**: 150×210px with 8px border-radius
- **Colors**: `#e00` for red suits, `#000` for black
- **Background**: Microsoft-style green felt (`#1a7b1a`)
- **Tableau offset**: 56px per card with CSS transition
- **Empty foundation**: Semi-transparent suit symbol hint (♥♦♣♠)

## Debug Features

- **Backend**: `move_card()` logs all validation steps
- **Frontend**: `gameState.move()` logs API calls
- **Console**: `window.gameState` and `window.selectionState` for interactive debugging

## Known Limitations

- Single game instance (in-memory, one game per server)
- No move counter or timer
- No persistent games (localStorage/IndexedDB)

## Roadmap (Future Ideas)

- [ ] Move counter & timer
- [ ] Persistent games (localStorage or IndexedDB)
- [ ] Game seed parameter (`/api/deal?seed=12345`)
- [ ] AI hint system (beyond dummy resolution)
- [ ] Keyboard shortcuts help overlay
- [ ] Celebration animation on win

## Stack Notation

We use `[X, Y, Z]` where **Z is the top (visible) card**:
- `[8, 7]` = 7 on top of 8
- `[K, Q, J]` = J on top, Q middle, K bottom

## License

MIT

## Acknowledgments

- Microsoft FreeCell for the classic design inspiration
- FreeCell solvers for stack move notation conventions
- FastAPI for the clean async API foundation
