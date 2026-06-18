# AGENTS.md -- FreeCell Project Agent Instructions

## Project Overview

FreeCell Solitaire web app: FastAPI backend + vanilla JS frontend (custom elements, shadow DOM). No build step, no npm, no framework.

## Quick Start

```bash
# Install dependencies
uv sync --group dev

# Run dev server (serves frontend at http://localhost:8000)
uv run uvicorn main:app --reload

# Run all backend tests
uv run pytest tests/ -v

# Run all frontend tests
node --test frontend/js/tests/*.test.js

# Lint
uv run ruff check

# Format
uv run ruff format

# Pre-commit (lint + format + tests)
uv run pre-commit run --all-files
```

## Project Structure

```
freecell/
├── main.py                    # FastAPI backend: game logic + API + static files
├── pyproject.toml             # Python deps, tool config (ruff, pytest, coverage)
├── Makefile                   # Task shortcuts
├── .pre-commit-config.yaml    # Hooks: ruff, ty, pytest
├── .editorconfig              # Editor consistency
├── .python-version            # 3.13
├── AGENTS.md                  # This file
├── LICENSE                    # MIT
├── README.md                  # User-facing docs
├── docs/
│   └── ARCHITECTURE.md        # Detailed architecture
├── .agent/                    # Agent memory and context
├── tests/                     # Backend tests (74 total)
│   ├── conftest.py            # Shared fixtures
│   ├── test_game_logic.py     # 43 tests: game rules, selection, win detection
│   ├── test_api.py            # 17 tests: API endpoints
│   ├── test_init.py           # 2 tests: initialization
│   └── test_undo_redo.py      # 12 tests: undo/redo stack behavior
└── frontend/
    ├── index.html             # Entry point, loads all JS modules
    └── js/
        ├── app.js             # Bootstrap: deal, toolbar buttons, keyboard shortcuts, win check
        ├── state/
        │   ├── gameState.js   # Singleton: API sync, dispatches state-changed
        │   └── selectionState.js  # Singleton: card/stack selection tracking
        ├── components/
        │   ├── Card.js        # <game-card> -- renders card, drag+drop, dblclick
        │   ├── Board.js       # <game-board> -- layout: free cells, foundations, tableau
        │   ├── FreeCell.js    # <free-cell> -- drop target for free cells
        │   ├── Foundation.js  # <game-foundation> -- drop target for foundations
        │   ├── TableauColumn.js   # <tableau-column> -- renders card stacks
        │   └── WinNotification.js # <win-notification> -- win modal
        └── tests/             # Frontend tests (76 total, node:test, source-file static analysis)
            ├── card.test.js
            ├── tableau.test.js
            ├── dnd.test.js
            ├── gameState.test.js
            ├── integration.test.js
            ├── setup.test.js
            ├── dblclick.test.js
            └── undo_redo.test.js
```

## Architecture

### Backend (`main.py`)

Single file containing:
- `Card` class -- suit, rank, color, serialization
- `GameState` class -- free_cells (4), foundations (4), tableau (8), deal, move_card, is_win, undo/redo history, selection tracking, auto-resolve (dummy resolution)
- FastAPI endpoints: GET /, POST /api/deal, POST /api/move, GET /api/state, GET /api/check-win, POST /api/undo, POST /api/redo, POST /api/reset, GET /api/can-auto-resolve, POST /api/auto-resolve
- `app.mount("/", StaticFiles(directory="frontend", html=True))` serves the frontend

Game state is in-memory (single game instance). All move validation is server-side. `get_state()` returns `win`, `canUndo`, `canRedo`, and `activeSelection` in addition to the board.

### Frontend (Custom Elements)

**State:**
- `gameState` (singleton, extends EventTarget) -- syncs with backend via fetch, dispatches `state-changed`. Tracks `freeCells`, `foundations`, `tableau`, `canUndo`, `canRedo`, `win`.
- `selectionState` (singleton, extends EventTarget) -- tracks selected card/stack, dispatches `selection-changed`

**Component hierarchy:**
```
<game-board>
  ├── <free-cell> × 4
  │   └── <game-card drag-source="freecell" drag-index="N">
  ├── <game-foundation> × 4
  │   └── <game-card drag-source="foundation" drag-index="N">
  └── <tableau-column> × 8
      └── <game-card> × N  (no drag-source; TableauColumn overrides dragstart)
```

**Toolbar (in index.html):**
- New Game, Reset, Undo, Redo, Solve buttons + status message
- Keyboard shortcuts: Ctrl+Z (undo), Ctrl+Y / Ctrl+Shift+Z (redo)

### Drag-and-Drop Architecture

**Critical pattern:** Drag data is set in TWO places depending on context:

1. **FreeCell and Foundation**: Set `drag-source` and `drag-index` attributes on `<game-card>`. Card.js's `setupDrag()` reads these and builds structured JSON drag data automatically.

2. **TableauColumn**: Does NOT set drag-source on `<game-card>`. Instead, after render it attaches a `dragstart` listener on each `<game-card>` that builds stack-aware drag data (`{source: 'tableau', columnIndex, cardIndex, stackIds}`). This overrides Card.js's default plain-text drag data.

**Drag data formats:**
| Source | Format |
|--------|--------|
| Tableau | `{"source":"tableau","columnIndex":N,"cardIndex":M,"stackIds":["id1","id2"]}` |
| FreeCell | `{"source":"freecell","cellIndex":N}` |
| Foundation | `{"source":"foundation","foundationIndex":N}` |

**Event flow:**
1. User starts drag on `.card` (inside Card.js shadow DOM)
2. Card.js `dragstart` fires -- sets initial data based on `drag-source` attr (or plain card-id for tableau)
3. For tableau only: TableauColumn's post-render listener fires and overwrites with stack data
4. Drop target's `drop` handler parses JSON, calls `gameState.move()`
5. `gameState.move()` POSTs to `/api/move`, receives new state, dispatches `state-changed`

### Key Conventions

- **Custom element names must contain a hyphen** (W3C requirement)
- **Shadow DOM**: All components use `{ mode: 'open' }`
- **State flow**: Backend is source of truth. Frontend calls API -> updates -> dispatches event -> components re-render
- **No framework**: Vanilla JS ES6 modules, no npm, no build step
- **Debug prints**: Backend `move_card()` has DEBUG print statements -- keep them, they help diagnose issues (user preference)
- **Selection**: `selectionState` tracks selection. Components call `selectionState.selectCard/selectStack/deselect`. No visual feedback is applied automatically -- components must listen to `selection-changed` event if they want to show it.

### Known Pitfalls

1. **Shadow DOM event propagation**: Events from inside shadow DOM bubble up to the shadow host but NOT to the parent document. Event listeners on the host element (like `<game-card>`) work; listeners on ancestors do NOT see events from inside shadow DOM children.

2. **Drag + click conflict**: Never call `e.preventDefault()` in `mousedown` handlers where you also want drag to work. It kills the native drag sequence. Use `click` event for tap/selection detection instead.

3. **Drag data overwrite order**: For tableau cards, both Card.js and TableauColumn.js attach `dragstart` listeners. Card.js's runs first (inside shadow DOM), then TableauColumn's (on the host element). TableauColumn's data wins because it fires second and overwrites `dataTransfer`.

4. **`render()` replaces innerHTML**: Every call to `this.shadowRoot.innerHTML = ...` destroys all child elements and their event listeners. Always re-attach listeners AFTER setting innerHTML. TableauColumn does this with `setTimeout(() => { ... }, 0)`.

5. **Never attach event listeners inside `render()` for the host element**: Listeners on the host (not inside shadow DOM) survive innerHTML replacement, so adding them in `render()` causes duplicates. Attach host-level listeners in `connectedCallback()` instead.

6. **`attributeChangedCallback` fires for observed attributes**: If you add `drag-source` and `drag-index` to `observedAttributes` in Card.js, the callback fires on render. Make sure the callback only calls `render()` and doesn't re-setup drag (drag is setup once in `connectedCallback`).

### Adding a New Component

1. Create `js/components/MyComponent.js` with custom element class
2. Import `gameState` from `../state/gameState.js`
3. In `connectedCallback`: listen to `state-changed`, call `this.render()`
4. In `render()`: set `this.shadowRoot.innerHTML`, then re-attach event listeners that target shadow DOM children
5. In `index.html`: add `<script type="module" src="../js/components/MyComponent.js"></script>` BEFORE `app.js`
6. Use the component in HTML or another component's template

### Adding a New API Endpoint

1. Add Pydantic model in `main.py` for request body (if needed)
2. Add endpoint function with `@app.post(...)` or `@app.get(...)`
3. Validate inputs, call `game.state.move_card(...)` or similar
4. Return `game.get_state()` on success, raise `HTTPException(400, ...)` on failure
5. Add tests in `tests/test_api.py`

### Testing Conventions

- Backend: pytest, fixtures in `conftest.py`, test classes grouped by feature
- Frontend: node:test, source-file static analysis (read component file, assert on content)
- Coverage target: 80% backend (currently ~91%)
- Run `make test` for all tests
