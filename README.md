# FreeCell Solitaire Web App

A self-contained, visually polished FreeCell web application built with Python FastAPI backend and vanilla JavaScript frontend. No external runtime dependencies — all code bundled locally.

![FreeCell Screenshot](docs/screenshot.png) <!-- Add screenshot if desired -->

## Features

- **Full FreeCell gameplay** — Deal, move cards & stacks, build foundations
- **Double-click to foundation** — Double-click any card to auto-move it to its foundation (if valid)
- **"New Game" button** — Deal a fresh game instantly with status feedback
- **Smooth drag-and-drop** — Native HTML5 DnD with visual feedback
- **Stack move validation** — Follows FreeCell rules: `(free_cells + 1) × 2^(empty_columns)`
- **Responsive card layout** — 80×120px cards, 30px stack offset, clear suit colors
- **Zero build step** — Vanilla JS (ES6 modules), no npm required
- **Comprehensive tests** — 35 backend + 45 frontend = 80 passing tests
- **91% test coverage** — Backend exceeds 80% target
- **Programmatically testable** — RESTful JSON API for game state & moves

## Architecture

```
freecell/
├── main.py                          # FastAPI backend (in-memory game state)
├── pyproject.toml                   # Python dependencies (uv), tool config
├── README.md                         # This file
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
│       │   ├── Card.js             # <game-card> — 80×120px, rank/suit top-left, double-click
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
    └── ARCHITECTURE.md                 # Detailed architecture & data models
```

## Quick Start

### Prerequisites

- Python 3.13+
- `uv` (or use `pip` with the provided `pyproject.toml`)
- Node.js 20+ (for frontend tests only — not required for app runtime)

### Install & Run

```bash
# Install dependencies (with dev extras for testing)
uv sync --group dev

# Run the development server
uv run uvicorn main:app --reload
```

Open **http://localhost:8000** to play!

### Deal a New Game

Click the **"New Game" button** (toolbar) or send a POST to `/api/deal` to start a fresh game.

## Game Rules (Quick Reference)

- **Tableau**: Build down in alternating colors (e.g., ♣10 → ♥9)
- **Foundations**: Build up by same suit, Ace → King
- **Free Cells**: Hold any single card (max 4), can only hold one card each
- **Stack Moves**: Move sequences using available free cells & empty columns:
  ```
  max_cards = (free_cells_available + 1) × 2^(empty_tableau_columns)
  ```
  Example: 1 free cell + 1 empty column → `(1+1) × 2^1 = 4` cards movable as a stack.

## Features in Detail

### Double-Click to Foundation
Double-click any card to automatically move it to its correct foundation:
- **Ace** → empty foundation of matching suit
- **Rank N+1** → foundation of matching suit that has rank N on top
- **Invalid moves** (e.g., double-click 6♥ but 5♥ is still in play) → *nothing happens*

### "New Game" Button
- Located in the toolbar at the top
- Shows status: "Loading..." → "Game ready!" → "Dealing new game..."
- Disabled while dealing to prevent double-clicks
- Checks that `window.gameState` is loaded before allowing clicks

### Debug Logging
Both backend and frontend include debug logging:
- **Backend**: `main.py` logs all move parameters and validation checks
- **Frontend**: `gameState.js` logs API calls, `Card.js` logs double-clicks
- **Console**: Press F12 to see all logs

## API Endpoints

All endpoints return JSON. The frontend consumes these for persistence & multiplayer potential.

### `GET /`
Serves the static frontend (index.html + JS/CSS).

### `GET /api/state`
Returns current game state.

```json
{
  "freeCells": [null|Card, ...],      // 4 slots
  "foundations": [[Card], ...],        // 4 arrays
  "tableau": [[Card], ...]             // 8 arrays
}
```

### `POST /api/deal`
Deals a new shuffled game. Returns updated state.

### `POST /api/move`
Make a move. Body parameters:

```json
{
  "source_type": "tableau|freecell|foundation",
  "source_idx": 0,
  "target_type": "tableau|freecell|foundation",
  "target_idx": 1,
  "num_cards": 2
}
```

Returns `200 OK` with new state on success, `400 Bad Request` on invalid move.

**Note**: For stack moves, the backend validates using the **bottom card of the stack** (the card that touches the target), not the top card.

### `GET /api/check-win`
Checks if all foundations are complete (13 cards each).

```json
{ "win": false }
```

## Development

### Backend Tests (pytest)

```bash
# Run all backend tests
uv run pytest tests/ -v

# With coverage (target: 80%, current: 91%)
uv run pytest tests/ --cov=main --cov-report=term-missing
```

**35 tests** covering all 9 move rules, deal distribution, stack moves, and win detection.

### Frontend Tests (node:test)

```bash
# Run frontend component tests
node --test frontend/js/tests/setup.test.js frontend/js/tests/card.test.js frontend/js/tests/tableau.test.js frontend/js/tests/dnd.test.js frontend/js/tests/gameState.test.js frontend/js/tests/integration.test.js
```

**45 tests** validating:
- Card rendering (80×120px, rank/suit positioning, color contrast)
- Tableau stacking (30px offset, z-index ordering)
- Drag-and-drop data formats across all sources (tableau/freecell/foundation)
- `gameState.move()` API integration
- Double-click to foundation behavior

### Running All Tests

```bash
# Backend tests
uv run pytest tests/ -v

# Frontend tests
node --test frontend/js/tests/*.test.js

# Pre-commit hooks (ruff, pytest with coverage)
uv run pre-commit run --all-files
```

### Pre-commit Hooks

The repo uses `pre-commit` for quality checks:

```bash
# Install pre-commit hooks
uv run pre-commit install

# Run all hooks manually
uv run pre-commit run --all-files
```

Hooks include:
- **Ruff linter & formatter** (`ruff check --fix`, `ruff format --check`)
- **Type checking** with `ty` (optional, allowed to fail)
- **Pytest with coverage** (≥80% required, currently 91%)

## Stack Notation

We use `[X,Y,Z]` to denote a stack where **Z is the top (visible) card**, Y is middle, X is below:
- `[8,7]` = 7 on top of 8 (7 partially covers 8)
- `[K,Q,J]` = J on top, then Q, then K (bottom)
- For 3+ cards: `[10♦, 9♣, 8♥]` = 8♥ top (visible), 9♣ middle, 10♦ bottom
- For stack moves: stacking [X,Y,Z] on tableu means Z goes first to form sequence

This matches FreeCell convention used in solver literature.

## Visual Design

- **Card size**: 80×120px with 8px border-radius
- **Colors**: `#e00` for red suits, `#000` for black (explicit, not inherited)
- **Rank/suit**: Top-left, 4px/6px from edge, bold
- **Tableau offset**: 30px per card (smooth CSS transition `top 0.2s ease`)
- **Background**: Microsoft-style green felt (`#1a7b1a`)
- **Empty foundation**: Shows semi-transparent suit symbol hint (♥♦♣♠)
- **Toolbar**: Flexbox layout with "New Game" button and status message

## Known Behaviors & Quirks

- **Single game instance**: The backend keeps state in memory (one game per server). For a fresh game, click "New Game" or hit `/api/deal`.
- **No scoring or moves counter**: Pure gameplay focus (AI/scoring is planned for future versions).
- **No undo**: Each move commits immediately (add `history` array in `GameState` to enable).
- **F5 refresh**: Works correctly now (deal bug fixed). Use "New Game" button instead to avoid unnecessary page reloads.

## Roadmap (Future Ideas)

- [ ] Move history & undo stack
- [ ] Automatic win detection celebration animation
- [ ] Keyboard shortcuts (deal, undo, card selection)
- [ ] AI hint system (solver integration)
- [ ] Persistent games (localStorage or IndexedDB)
- [ ] Move counter & timer
- [ ] Game seed parameter (`/api/deal?seed=12345`)
- [x] Auto-move to foundations (double-click implemented)

## Project Structure Best Practices

- **Tests grouped**: Backend tests in `tests/`, frontend tests in `frontend/js/tests/`
- **Singleton pattern**: `gameState` is a single instance shared across all components
- **Custom elements**: All frontend components use hyphenated names (`game-card`, not `gamecard`)
- **No build step**: Vanilla JS with ES6 modules, no npm dependencies
- **API-first design**: All game logic in backend, frontend consumes JSON API
- **Event-driven UI**: Components listen to `'state-changed'` events to re-render

## License

This is a demonstration project. No license specified.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## Acknowledgments

- Microsoft FreeCell for the classic design inspiration
- FreeCell solvers for stack move notation conventions
- FastAPI for the clean async API foundation
